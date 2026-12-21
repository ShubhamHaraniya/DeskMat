"""The skill test on the real desktop: each skill is asked for in words, and the result is checked on the screen
through Windows (the browser's address, the window in front, the volume level), not by what the assistant says.

    python tools/skill_runner.py                    # every skill once
    python tools/skill_runner.py --repeat 10        # the pass bar: each skill 10 times out of 10
    python tools/skill_runner.py --only 1-9         # some of them
    python tools/skill_runner.py --contact "Mom"   # also opens a WhatsApp chat by name
    python tools/skill_runner.py --send-to "Your Name (You)"   # also sends a test message (Message yourself)

It uses Chrome, YouTube, Google, Meesho and Flipkart in your browser, and WhatsApp when asked. Volume and
brightness are put back at the end. Nothing is sent to anyone except with --send-to, and only to that chat.
Don't use the PC while it runs: it works on the window in front, like the island does.
Results: printed, and saved to %APPDATA%\\DeskMat\\logs\\skill-test.txt.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _ctx():
    from deskmat.platform.windows import screen
    return screen.context() or {}


async def _url(a) -> str:
    ctx = _ctx()
    return await a.desk.page_url(ctx.get("hwnd")) if ctx.get("hwnd") else ""


async def _chrome_windows(a) -> int:
    return sum(1 for p in await a.desk.places(fresh=0) if p["kind"] == "window" and p.get("app") == "Chrome")


def url_has(*parts):
    async def check(a, out, before):
        u = (await _url(a)).lower()
        ok = all(re.search(p, u) for p in parts)
        return ok, u
    return check


def url_lacks(part, *also):
    async def check(a, out, before):
        u = (await _url(a)).lower()
        return (part not in u and all(re.search(p, u) for p in also)), u
    return check


def app_is(name):
    async def check(a, out, before):
        c = _ctx()
        return name.lower() in f"{c.get('app', '')} {c.get('title', '')}".lower(), f"{c.get('app')} - {c.get('title')}"
    return check


def more_chrome_windows():
    async def check(a, out, before):
        n = await _chrome_windows(a)
        return n > before.get("chrome", 0), f"{before.get('chrome')} -> {n} Chrome windows"
    return check


def level(kind, value):
    async def check(a, out, before):
        p = a.platform
        got = p.get_volume("output") if kind == "volume" else p.get_brightness()
        return got is not None and abs(int(got) - value) <= 2, f"{kind} {got}"
    return check


def says(rx):
    async def check(a, out, before):
        text = f"{out.get('say', '')} {(out.get('card') or {}).get('body', '')}"
        return bool(re.search(rx, text, re.I)) and bool(out.get("ok", True)), text[:120]
    return check


def asks(rx):
    async def check(a, out, before):
        c = (out.get("confirm") or {}).get("text", "")
        return bool(re.search(rx, c, re.I)), c or out.get("say", "")
    return check


# (number, skill, what is said, check, wait seconds before checking)
STEPS = [
    (1, "Open a site", "open meesho", url_has(r"meesho\.com"), 4),
    (2, "Search the site in front", "search badminton shoes", url_has(r"meesho\.com/search"), 4),
    (3, "Open a product", "open the first product", url_has(r"meesho\.com/.+/p/"), 4),
    (4, "Back", "go back", url_has(r"meesho\.com/search"), 2),
    (5, "Open a site (misheard)", "open miso", url_has(r"meesho\.com"), 3),
    (6, "Did you mean", "open mission", asks(r"did you mean meesho"), 1),
    (7, "Open a site", "open flipkart", url_has(r"flipkart\.com"), 4),
    (8, "Search the site in front", "search badminton shoes", url_has(r"flipkart\.com/search"), 4),
    (9, "Open the second product", "open the second product", url_has(r"flipkart\.com/.*(?:/p/|pid=)"), 4),
    (10, "Search YouTube", "open youtube and search badminton shoes", url_has(r"youtube\.com/results"), 4),
    (11, "Play the first video", "play the first video", url_has(r"youtube\.com/watch"), 4),
    (12, "Back", "go back", url_has(r"youtube\.com/results"), 3),
    (13, "Play the first Short", "play the first short", url_has(r"youtube\.com/shorts/"), 4),
    (14, "Search Google", "search linkedin on google", url_has(r"google\.[a-z.]+/search"), 4),
    (15, "Open the first link", "open the first link", url_lacks("google.", r"linkedin\.com"), 4),
    (16, "New window", "open new chrome window", more_chrome_windows(), 2),
    (17, "Site in a new window", "open github in a new window", url_has(r"github\.com"), 4),
    (18, "Volume", "volume 30", level("volume", 30), 1),
    (19, "Brightness", "brightness 60", level("brightness", 60), 1),
    (20, "Describe the screen", "what's on the screen", says(r"\w{4,}.*\w{4,}"), 0),
    (21, "Open an app", "open whatsapp", app_is("whatsapp"), 3),
]


async def run(args) -> int:
    from deskmat.assistant.__main__ import build, restore, snapshot
    a = build(real=True)
    snap = await snapshot(a)
    steps = list(STEPS)
    if args.contact:
        steps.append((22, "Open a chat", f"open {args.contact} chat", says(re.escape(args.contact.split()[0])), 2))
    if args.send_to:
        steps.append((23, "Send a message (asks first)", f"send DeskMat test {time.strftime('%H:%M')} to {args.send_to}",
                      asks(r"^send \u201Cdeskmat test"), 1))
    only = set()
    for part in (args.only or "").split(","):
        if "-" in part:
            lo, hi = part.split("-")
            only |= set(range(int(lo), int(hi) + 1))
        elif part.strip():
            only.add(int(part))
    lines, total, passed = [], 0, 0
    per_skill: dict[int, list[bool]] = {}
    for round_ in range(1, args.repeat + 1):
        print(f"\n== Round {round_} of {args.repeat} ==")
        for n, skill, said, check, wait in steps:
            if only and n not in only:
                continue
            before = {"chrome": await _chrome_windows(a)}
            t0 = time.perf_counter()
            try:
                out = await a.ask(said, "", ctx=_ctx() or None, source="test")
            except Exception as e:  # noqa: BLE001
                out = {"ok": False, "say": f"CRASH {type(e).__name__}: {e}"}
            took = time.perf_counter() - t0
            await asyncio.sleep(wait)
            ok, seen = await check(a, out, before)
            if out.get("confirm"):
                yes = n == 23                       # only the message to the chat named with --send-to
                await a.confirm(out["confirm"]["token"], yes)
                if yes:
                    await asyncio.sleep(1.5)
            per_skill.setdefault(n, []).append(ok)
            total += 1
            passed += ok
            line = f"{'PASS' if ok else 'FAIL'}  {n:>2}  {skill:28}  {took:4.1f}s  \u201C{said}\u201D -> {seen}"
            print(line, flush=True)
            lines.append(line)
    await restore(a, snap)
    names = {m: s for m, s, *_ in steps}
    summary = [f"{n:>2}  {names[n]:28}  {sum(r)}/{len(r)}" for n, r in sorted(per_skill.items())]
    print("\nPer skill:\n" + "\n".join(summary) + f"\n\n{passed}/{total} passed")
    log = Path(os.environ.get("APPDATA", Path.home())) / "DeskMat" / "logs" / "skill-test.txt"
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("\n".join(lines + ["", "Per skill:", *summary, f"{passed}/{total} passed"]) + "\n", encoding="utf-8")
        print(f"Saved to {log}")
    except OSError:
        pass
    return 0 if passed == total else 1


def main() -> int:
    if sys.platform != "win32":
        print("The skill test runs on the Windows PC with DeskMat.")
        return 1
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--only", default="")
    ap.add_argument("--contact", default="", help="a WhatsApp chat name to open")
    ap.add_argument("--send-to", default="", help="the 'Message yourself' chat name, to test sending")
    args = ap.parse_args()
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
