"""Try the assistant in a terminal, without the app or the phone.

    python -m deskmat.assistant            test mode: shows what it would do, does nothing
    python -m deskmat.assistant --real     really does it (volume, opening sites, keyboard light...)
    python -m deskmat.assistant "volume 30"   one command, then quit

Your buttons are read (read-only) from DeskMat's config.json, so "open <your button>" works too.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time

from . import Assistant
from .llm import Ollama
from ..core.paths import default_data_dir

DIM, BOLD, GREEN, YELLOW, RED, CYAN, END = "\033[2m", "\033[1m", "\033[32m", "\033[33m", "\033[31m", "\033[36m", "\033[0m"


def load_buttons() -> list[dict]:
    path = default_data_dir() / "config.json"
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    prof = next((p for p in cfg.get("profiles", []) if p.get("id") == cfg.get("activeProfile")), None)
    profiles = ([prof] if prof else []) + [p for p in cfg.get("profiles", []) if p is not prof]
    return [t for p in profiles for page in p.get("pages", []) for t in page.get("tiles", [])]


LOG: list[dict] = []          # the actions of the current command (batch mode reads it)
QUIET = {"on": False}
DEMO = {"on": False}           # real batch: hold back what would lock the PC or type into this window
HELD: list[dict] = []         # actions held back during the current command
HOLD_SYSTEM = ("lock", "sleep", "hibernate", "display_off", "logoff", "shutdown", "restart")


def build(real: bool) -> Assistant:
    buttons = load_buttons()
    platform = runner = None
    if real:
        from ..actions import ActionRunner
        from ..platform import get_platform
        platform = get_platform()
        runner = ActionRunner(platform, workers=2)

    async def run(action: dict, who: str = "") -> tuple[bool, str | None]:
        LOG.append(action)
        shown = json.dumps(action, ensure_ascii=False)
        if DEMO["on"] and ((action.get("type") == "system" and action.get("op") in HOLD_SYSTEM)
                           or action.get("type") == "text"):
            HELD.append(action)
            print(f"      {YELLOW}held back in the demo:{END} {CYAN}{shown}{END}")
            return True, None
        if not real:
            if not QUIET["on"]:
                print(f"   {DIM}would do:{END} {CYAN}{shown}{END}")
            return True, None
        result = await runner.run(action)
        if not QUIET["on"]:
            mark = f"{GREEN}done{END}" if result.ok else f"{RED}failed: {result.error}{END}"
            print(f"   {DIM}did:{END} {CYAN}{shown}{END}  {mark}")
        return result.ok, result.error

    async def info(kind: str) -> str:
        if kind == "buttons":
            names = [t.get("label") for t in buttons if t.get("label") and t.get("action")]
            return ("Your buttons: " + ", ".join(names[:40]) + ".") if names else "You have no buttons yet."
        if kind == "now_playing":
            if not real:
                return "(test mode: would say what's playing)"
            np = await runner.call(platform.now_playing)
            if not np or not np.get("title"):
                return "Nothing is playing."
            return f"Playing {np['title']}" + (f" by {np['artist']}" if np.get("artist") else "") + "."
        if kind == "status":
            try:
                import psutil
                return f"CPU {psutil.cpu_percent(interval=0.3):.0f}%, memory {psutil.virtual_memory().percent:.0f}% used."
            except Exception:  # noqa: BLE001
                return "(test mode: would say how busy the PC is)"
        return ""

    a = Assistant(run, info, lambda: buttons, Ollama())
    # The same models the island uses (the planner and the eyes, from the Assistant settings): this used to try
    # only the old tool-calling path with a different model, so a test could pass while the app went wrong.
    from ..core.paths import default_data_dir
    from .settings import Settings, make_ai, make_brain, make_eyes
    settings = Settings(default_data_dir())
    a.ai, a.brain, a.eyes = make_ai(settings), make_brain(settings), make_eyes(settings)
    a.agent, a.vision = settings.data["agent"], settings.data["vision"]
    if real and sys.platform == "win32":
        from ..platform.windows.desk import Desk
        a.desk = Desk()                    # really switches windows and tabs (and clicks only when asked)
    a.button_count = len(buttons)
    a.platform, a.runner = platform, runner
    return a


async def snapshot(a: Assistant) -> dict:
    """Volume, brightness, mute and keyboard light now, to put back after a real batch."""
    p, r = a.platform, a.runner
    snap = {}
    for key, fn in (("volume", lambda: p.get_volume("output")), ("brightness", p.get_brightness),
                    ("muted", lambda: p.sensed("mute")), ("mic_muted", lambda: p.sensed("mic_mute"))):
        try:
            snap[key] = await r.call(fn)
        except Exception:  # noqa: BLE001
            snap[key] = None
    from ..actions.extra import KBD_LEVEL
    snap["kbd"] = KBD_LEVEL["level"]
    return snap


async def restore(a: Assistant, snap: dict) -> None:
    p, r = a.platform, a.runner
    steps = []
    if snap.get("volume") is not None:
        steps.append(("volume", lambda: p.set_level("output", snap["volume"])))
    if snap.get("muted") is not None:
        steps.append(("mute", lambda: p.volume("mute" if snap["muted"] else "unmute")))
    if snap.get("mic_muted") is not None:
        steps.append(("microphone", lambda: p.volume("mic_mute" if snap["mic_muted"] else "mic_unmute")))
    if snap.get("brightness") is not None:
        steps.append(("brightness", lambda: p.brightness("set", value=snap["brightness"])))
    if p.has_kbd_light():
        from ..actions.extra import kbd_apply
        steps.append(("keyboard light", lambda: kbd_apply(p, "set", snap["kbd"])))
    done = []
    for name, fn in steps:
        try:
            await r.call(fn)
            done.append(name)
        except Exception as e:  # noqa: BLE001
            print(f"{YELLOW}Couldn't put the {name} back: {e}{END}")
    if done:
        print(f"{DIM}Put back: {', '.join(done)}.{END}")


async def handle(a: Assistant, text: str) -> None:
    start = time.perf_counter()
    out = await a.ask(text, "")
    while True:
        took = time.perf_counter() - start
        colour = GREEN if out.get("ok") else YELLOW
        print(f"   {colour}{out.get('say', '')}{END}  {DIM}({out.get('by', '-')}, {took:.1f}s){END}")
        q = out.get("confirm")
        if not q:
            return
        yes = input(f"   {BOLD}{q.get('text', 'Sure?')} [y/N] {END}").strip().lower() in ("y", "yes")
        start = time.perf_counter()
        out = await a.confirm(q["token"], yes, "")


def _verdict(expect: str, out: dict, actions: list[dict], asked: bool) -> bool:
    first = actions[0].get("type") if actions else None
    if expect == "confirm":
        return asked
    if expect == "say":
        return not actions and bool(out.get("say")) and out.get("ok", True)
    if expect in ("ai", "any"):
        return bool(out.get("ok")) and (bool(actions) or expect == "ai")
    if expect == "none":
        return not actions
    return first == expect and bool(out.get("ok"))


_BLOCK = re.compile(r"^(\s*\d+) (PASS |CHECK) \[[^\]]*\] (.+)$")


def read_report(path: str) -> list[dict]:
    """The blocks of a saved report: [{"text", "block", "failed"}] in order."""
    from pathlib import Path
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except OSError:
        return []
    blocks, cur = [], None
    for line in raw.splitlines():
        m = _BLOCK.match(line)
        if m:
            cur = {"num": m.group(1), "text": m.group(3), "lines": [line]}
            blocks.append(cur)
        elif cur is not None and line.startswith("      "):
            cur["lines"].append(line)
    for b in blocks:
        b["block"] = "\n".join(b["lines"])
        b["failed"] = (" CHECK [" in b["lines"][0] or "you: DIDN'T WORK" in b["block"]
                       or "you: nothing ran" in b["block"])
    return blocks


def merge_report(path: str, new_lines: list[str], head: str) -> str:
    """Puts re-run results in place of the old ones (by command), keeps the rest, and redoes the summary."""
    from pathlib import Path
    old = read_report(path)
    fresh = {}
    for ln in new_lines:
        m = _BLOCK.match(ln.splitlines()[0])
        if m:
            fresh[m.group(3)] = ln
    out = []
    for b in old:
        if b["text"] in fresh:
            ln = fresh.pop(b["text"])
            out.append(b["num"] + ln[len(_BLOCK.match(ln.splitlines()[0]).group(1)):])
        else:
            out.append(b["block"])
    out.extend(fresh.values())
    text = "\n".join(out)
    passed = sum(1 for ln in out if " PASS  [" in ln.splitlines()[0])
    worked, didnt = text.count("you: worked"), text.count("you: DIDN'T WORK")
    summary = f"{passed}/{len(out)} as expected." + (f"\nYou said: {worked} worked, {didnt} didn't." if worked + didnt else "")
    Path(path).write_text(head + "\n" + summary + "\n\n" + text + "\n", encoding="utf-8")
    return summary


async def batch(a: Assistant, report: str | None, pause: float = 0.0, ask_user: bool = False,
                only_failed: bool = False) -> None:
    from .samples import SAMPLES
    QUIET["on"] = True
    retest = False
    if only_failed:
        blocks = read_report(report or "")
        failed = [b["text"] for b in blocks if b["failed"]]
        if not blocks:
            print(f"{YELLOW}No earlier report to read ({report}). Run the full batch first.{END}")
            return
        if not failed:
            print(f"{GREEN}Nothing failed last time: all {len(blocks)} worked.{END}")
            return
        expect = dict(SAMPLES)
        SAMPLES = [(t, expect.get(t, "ai")) for t in failed]   # noqa: N806
        retest = True
        print(f"{BOLD}Re-running the {len(SAMPLES)} that failed last time:{END} " + ", ".join(failed) + "\n")
    real = a.runner is not None
    snap = None
    if real:
        DEMO["on"] = True
        snap = await snapshot(a)
        how = "then you say if it worked (y/n)" if ask_user else f"{pause:g}s apart"
        print(f"{RED}{BOLD}Real run:{END} each command really happens, {how}. Ctrl+C or q stops it.\n"
              f"{DIM}Held back: locking, sleep and typing. Shutdown/restart are answered No. "
              f"Volume, brightness and keyboard light are put back at the end.{END}\n")
    try:
        await _batch(a, SAMPLES, report, pause, real, ask_user, retest)
    except (KeyboardInterrupt, asyncio.CancelledError):
        print(f"\n{YELLOW}Stopped.{END}")
    finally:
        if snap is not None:
            await restore(a, snap)


async def _ask_user(prompt: str) -> str:
    return (await asyncio.to_thread(input, prompt)).strip()


async def _batch(a: Assistant, SAMPLES, report: str | None, pause: float, real: bool,  # noqa: N803
                 ask_user: bool = False, retest: bool = False) -> None:
    rows, lines = [], []
    answers = {"y": 0, "n": 0}
    total_start = time.perf_counter()
    try:
        for i, (text, expect) in enumerate(SAMPLES, 1):
            LOG.clear()
            HELD.clear()
            if real:
                print(f"{DIM}{i:2}/{len(SAMPLES)}{END} {BOLD}{text}{END}", flush=True)
            start = time.perf_counter()
            out = await a.ask(text, "")
            asked = bool(out.get("confirm"))
            if asked:                                          # always No: nothing risky runs in a batch
                out2 = await a.confirm(out["confirm"]["token"], False, "")
                out = {**out, "say": out.get("say", "") + " -> No: " + out2.get("say", "")}
            took = time.perf_counter() - start
            acts = list(LOG)
            ok = _verdict(expect, out, acts, asked)
            by = out.get("by", "built-in")
            what = "; ".join(json.dumps(x, ensure_ascii=False) for x in acts) or "-"
            mark = f"{GREEN}PASS{END}" if ok else f"{RED}CHECK{END}"
            if real:
                print(f"      {mark} {out.get('say', '')}  {DIM}({by}, {took:.1f}s){END}")
            else:
                print(f"{DIM}{i:2}{END} {mark} {BOLD}{text}{END}  {DIM}({by}, {took:.1f}s){END}")
                print(f"      {out.get('say', '')}")
            print(f"      {CYAN}{what}{END}")

            # ---- your verdict: did it really work on the PC? ----
            yours, note = "", ""
            nothing_ran = not acts and not out.get("ok")
            if ask_user and not asked and not HELD and not nothing_ran:
                while True:
                    got = (await _ask_user(f"      {BOLD}Did it work? [y/n, s = skip, q = stop]{END} ")).lower()
                    if got in ("y", "yes", "n", "no", "s", "skip", "q", "quit", ""):
                        break
                if got in ("q", "quit"):
                    rows.append((ok, by, took))
                    lines.append(_line(i, ok, by, took, text, expect, out, what, "", ""))
                    print(f"{YELLOW}Stopped at {i}.{END}")
                    return
                if got in ("y", "yes", ""):
                    yours = "worked"
                    answers["y"] += 1
                elif got in ("n", "no"):
                    yours = "DIDN'T WORK"
                    answers["n"] += 1
                    note = await _ask_user(f"      {DIM}What happened? (optional, Enter to skip){END} ")
                else:
                    yours = "skipped"
            elif ask_user:
                yours = "nothing ran" if nothing_ran else "not asked (held back or answered No)"
            rows.append((ok, by, took))
            lines.append(_line(i, ok, by, took, text, expect, out, what, yours, note))
            if pause and not ask_user and i < len(SAMPLES):
                await asyncio.sleep(pause)
    finally:
        passed = sum(r[0] for r in rows)
        ai = [r for r in rows if r[1] == "ai"]
        built = [r for r in rows if r[1] != "ai"]
        avg = lambda rs: sum(r[2] for r in rs) / len(rs) if rs else 0.0  # noqa: E731
        summary = (f"{passed}/{len(rows)} as expected.  Built-in: {len(built)} (avg {avg(built):.2f}s).  "
                   f"AI: {len(ai)} (avg {avg(ai):.1f}s, slowest {max((r[2] for r in ai), default=0):.1f}s).  "
                   f"Total {time.perf_counter() - total_start:.0f}s.")
        if ask_user:
            summary += f"\nYou said: {answers['y']} worked, {answers['n']} didn't."
        print(f"\n{BOLD}{summary}{END}")
        if ask_user and answers["n"]:
            print(f"{RED}Didn't work:{END}")
            for ln in lines:
                if "you: DIDN'T WORK" in ln:
                    print("  " + ln.splitlines()[0][9:].split("] ", 1)[-1])
        if report and lines:
            from pathlib import Path
            mode = "REAL" if a.runner else "test mode"
            head = f"DeskMat assistant test ({mode}) - {time.strftime('%Y-%m-%d %H:%M')} - AI: {(await (a.brain or a.ai).status()).get('model', 'off')}"
            if retest:
                total = merge_report(report, lines, head + f" - re-ran {len(lines)} that had failed")
                print(f"{DIM}Updated: {report}{END}\n{BOLD}Whole report now: {total}{END}")
            else:
                Path(report).write_text(head + "\n" + summary + "\n\n" + "\n".join(lines) + "\n", encoding="utf-8")
                print(f"{DIM}Saved: {report}{END}")


def _line(i, ok, by, took, text, expect, out, what, yours, note) -> str:
    s = (f"{i:2} {'PASS ' if ok else 'CHECK'} [{by}, {took:.1f}s] {text}\n"
         f"      expected: {expect}\n      said: {out.get('say', '')}\n      did: {what}")
    if yours:
        s += f"\n      you: {yours}" + (f" - {note}" if note else "")
    return s


async def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m deskmat.assistant", description="Try the DeskMat assistant.")
    ap.add_argument("--real", action="store_true", help="really do things on this PC (default: only show them)")
    ap.add_argument("--batch", action="store_true", help="run the 50 sample commands and report")
    ap.add_argument("--report", help="with --batch: save the results to this text file")
    ap.add_argument("--failed", action="store_true", help="with --batch --report: re-run only what failed in that report")
    ap.add_argument("--no-ask", action="store_true", help="with --real --batch: don't ask 'Did it work?' (uses --pause)")
    ap.add_argument("--pause", type=float, default=None, help="with --batch: seconds between commands "
                    "(default 3 with --real, 0 without)")
    ap.add_argument("text", nargs="*", help="one command to try, then quit")
    args = ap.parse_args()
    if sys.platform == "win32":
        import os
        os.system("")                      # turns on colours in the Windows terminal
    a = build(args.real)
    ai = await (a.brain or a.ai).status()
    mode = f"{RED}REAL mode: commands really run{END}" if args.real else f"{GREEN}Test mode: nothing really happens{END}"
    ai_line = f"AI: {ai['model']}" if ai.get("ok") else f"AI: off ({ai.get('error')})"
    print(f"{BOLD}DeskMat assistant{END}  {mode}\n{DIM}{ai_line}\nButtons found: {a.button_count}. "
          f"Type a command, or 'quit'.{END}\n")
    if ai.get("ok"):
        print(f"{DIM}Loading the AI model...{END}", end="", flush=True)
        try:
            start = time.perf_counter()
            local = getattr(a.brain, "local", None)
            if local is not None:
                await local.warm_up()
            print(f"\r{DIM}AI model loaded in {time.perf_counter() - start:.1f}s.{END}      ")
            start = time.perf_counter()
            plan, _ = await a.planner.plan("make it a bit quieter")
            print(f"{DIM}AI test plan in {time.perf_counter() - start:.1f}s: {plan}{END}\n")
        except Exception as e:  # noqa: BLE001
            print(f"\r{YELLOW}AI problem: {e}{END}\n")
    if args.batch:
        ask_user = args.real and not args.no_ask and args.pause is None
        await batch(a, args.report, args.pause if args.pause is not None else (3.0 if args.real else 0.0), ask_user,
                    args.failed)
        return
    if args.text:
        await handle(a, " ".join(args.text))
        return
    while True:
        try:
            text = input(f"{BOLD}> {END}").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if text.lower() in ("quit", "exit", "q"):
            return
        if text:
            await handle(a, text)


if __name__ == "__main__":
    asyncio.run(main())
