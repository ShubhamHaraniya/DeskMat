"""The DeskMat assistant: say or type what you want, and the PC does it.

Built-in commands are matched first (instant, offline, free). Anything else goes to the AI running on this PC
(Ollama), which can only use DeskMat's own tools. Steps that can't be undone ask first.
"""
from __future__ import annotations

import asyncio
import contextvars
import logging
import json
import re
import secrets
import time

from . import matcher
from .llm import AiUnavailable, Ollama
from .screen import SCREEN_ASK, ScreenSkills
from .tools import SPECS, Plan, Tools

log = logging.getLogger(__name__)

SYSTEM = (
    "You are DeskMat, a voice and text assistant that controls the user's Windows PC. "
    "Do what they ask by calling the tools; you can call several in a row. Never invent buttons or apps: "
    "use 'open' with the name they said. To play or find something on YouTube, Spotify or the web, use 'search'. "
    "Never claim something is playing unless a tool did it. Only type text or press keys when the person asks you to. If something isn't possible with the tools, say so briefly. "
    "After the tools ran, answer in one short sentence (under 15 words), plain English, no lists."
)
SCREEN_SYSTEM = (
    " To do something inside an app or web page: call look to see the numbered buttons and fields, then click or "
    "type_into using those numbers, then look again to check it worked. Keep going step by step until the task is "
    "done. To get to an app or tab that's already open, use go_to. Never send, buy, delete or post anything the "
    "person didn't ask for."
)
MAX_ROUNDS = 4
MAX_SCREEN_ROUNDS = 12
SCREEN_TOOLS = {"go_to", "new_tab", "look", "click", "type_into", "scroll", "show_where"}
# Commands that don't name anything: they mean the same whatever is open, so they never need the planner.
SIMPLE = {"set_volume", "mute", "set_brightness", "keyboard_light", "media", "timer_set", "timer_cancel", "timer_left",
          "pc_power", "pc_tool", "read_screen", "routine_create", "routine_run", "routine_delete", "routine_list",
          "again", "help", "hush", "scroll", "chat", "now_playing", "pc_status", "list_buttons", "press_keys",
          "fullscreen", "pc_window", "add_button", "clock", "new_window", "help_chat"}
# What drives this PC's screen directly (clicking, typing, closing windows): only from the PC itself, or a phone
# allowed to do everything (see may_drive).
DESK_WRITE = {"click", "type_into", "close", "close_tabs", "play_first", "open_first", "open_result", "chat_enter", "open_item", "close_hwnd", "agent_resume", "new_tab", "new_window", "chat",
              "plan_steps"}
# Words that make a short request a request at all. One to three words with none of these, no app and nothing
# that's open ("First in", "Lame it here", "Web site": speech recognition's guesses at noise) are asked again
# instead of being turned into an action by the planner.
KNOWN = set("""open close play pause stop resume start mute unmute set turn make minimise minimize maximise maximize go
switch take bring search show lock skip put increase decrease reduce raise lower click tap type press scroll exit
leave cancel remind create add read copy summarise summarize explain find look send reply message call tell help
what who why when where how which can could would will is are do does did please hi hello hey thanks thank yes no
ok okay alright right fine cool great nice good morning evening night bye louder quieter brighter dimmer volume
sound audio mic microphone brightness screen display light keyboard music song songs video videos tab tabs window
windows app apps folder folders file timer reminder alarm shutdown restart reboot sleep full fullscreen new next
previous back again routine button buttons playing time date weather status desktop downloads documents chrome
browser youtube spotify whatsapp google settings wifi bluetooth zoom save undo redo refresh reload want need like
soft loud quiet bright dark dim low high up down more less too bit""".split())
FOLLOW_FOR = 180          # seconds a conversation stays fresh for follow-ups ("more", "and the brightness?")
STOP_WORDS = re.compile(r"^(?:stop|stop it|stop that|stop now|cancel|cancel it|never ?mind|forget it|enough|halt|abort|"
                        r"stop doing (?:it|that)|stop everything)$", re.I)
MORE = re.compile(r"^(?:(?:a )?(?:bit|little|lot|tad) more|more|even more|keep going|more please|bit more|"
                  r"(?:a )?(?:bit|little) (?:louder|brighter|higher))$", re.I)
LESS = re.compile(r"^(?:less|(?:a )?(?:bit|little|lot|tad) less|too much|that'?s too (?:much|loud|bright|high)|"
                  r"(?:a )?(?:bit|little) (?:quieter|dimmer|lower))$", re.I)

# Worked examples: small models copy what they're shown far better than what they're told.
# What the AI may only do when the person's own words ask for it (it once "typed" a goodnight poem into the
# window in front, and turned the screen off, for "I'm going to sleep, turn everything down").
_ASKED_FOR = {
    "type_text": re.compile(r"\b(?:type|write|enter|input|fill|paste)\b", re.I),
    "press_keys": re.compile(r"\b(?:press|key|keys|shortcut|hotkey|ctrl|control|alt|shift|win|windows key|enter|esc)\b", re.I),
    "display_off": re.compile(r"\b(?:screen|display|monitor)\b", re.I),
    "mic": re.compile(r"\b(?:mic|microphone)\b", re.I),
}


def _not_asked(name: str, args: dict, text: str) -> str | None:
    """Why the AI may not make this call for this request, or None when it may."""
    if name in ("type_text", "press_keys") and not _ASKED_FOR[name].search(text):
        return "the person didn't ask to " + ("type anything" if name == "type_text" else "press keys")
    if name == "pc_power" and str(args.get("op")) == "display_off" and not _ASKED_FOR["display_off"].search(text):
        return "the person didn't ask to turn the screen off"
    if name == "pc_window" and str(args.get("op")) == "close" and not re.search(r"\b(?:close|quit|exit|kill)\b", text, re.I):
        return "the person didn't ask to close anything"
    if name == "mute" and str(args.get("target", "")).startswith("mic") and not _ASKED_FOR["mic"].search(text):
        return "the person didn't mention the microphone"
    return None


def _call(name, **args):
    return {"function": {"name": name, "arguments": args}}


EXAMPLES = [
    {"role": "user", "content": "it's too loud"},
    {"role": "assistant", "content": "", "tool_calls": [_call("set_volume", direction="down")]},
    {"role": "tool", "tool_name": "set_volume", "content": "Quieter."},
    {"role": "assistant", "content": "Turned it down."},
    {"role": "user", "content": "I'm heading out, mute everything and dim the screen"},
    {"role": "assistant", "content": "", "tool_calls": [_call("mute", target="speakers", state="mute"),
                                                       _call("set_brightness", level=10)]},
    {"role": "tool", "tool_name": "mute", "content": "Sound muted."},
    {"role": "tool", "tool_name": "set_brightness", "content": "Brightness 10%."},
    {"role": "assistant", "content": "Muted and dimmed."},
    {"role": "user", "content": "skip this one"},
    {"role": "assistant", "content": "", "tool_calls": [_call("media", op="next")]},
    {"role": "tool", "tool_name": "media", "content": "Next track."},
    {"role": "assistant", "content": "Skipped."},
]
# A reply that says something happened ("Closed.", "All folders closed", "Opened Downloads") when no tool ran.
# Indian scripts (Devanagari to Malayalam) and Urdu: a request in another language, understood in English
INDIC_SCRIPT = re.compile(r"[\u0900-\u0D7F\u0600-\u06FF]")
TRANSLATE = ("Translate what the person said into one short English request to a PC assistant. They may mix English "
             "with Hindi, Gujarati or another Indian language. Keep names of people, apps, websites, shows, songs and "
             "places, written in English letters; leave out the assistant's own name, DeskMat (\u0935\u094D\u0939\u093E\u091F\u094D\u0938\u090F\u092A -> "
             "WhatsApp, \u092F\u0942\u091F\u094D\u092F\u0942\u092C -> YouTube). Keep numbers. A message to send or "
             "text to type is NOT translated: keep it exactly as said, in its own language and script, inside double "
             "quotes. Reply with only the English, nothing else.")
_CLAIM = re.compile(r"\b(?:closed|opened|playing|paused|skipped|muted|unmuted|switched|launched|started|stopped|"
                    r"turned (?:on|off|up|down)|set (?:to|at)|searching|done|deleted|sent|typed|clicked)\b", re.I)
_PROMISE = re.compile(r"\b(?:i'?ll|i will|let me|i'?m going to|i am going to|adjust|turning|setting|opening)\b", re.I)
_DEPTH = contextvars.ContextVar("assistant_depth", default=0)   # per request (requests can overlap: "stop")
CONFIRM_FOR = 60          # seconds an unanswered question stays open


HELP = ("I can change volume, brightness and the keyboard light; play, pause and skip; open apps, sites and "
        "folders, or switch to the tab you mean (\u201Cthe tab where ChatGPT is open\u201D); click and type in apps; "
        "show you where things are; read or summarise your screen; set timers; run routines; and add buttons to "
        "your phone. Say \u201Cstop\u201D or press Esc twice to stop me.")


class Assistant(ScreenSkills):
    """ask(text) -> {"say", "ok", "did", "acts", "card"?, "confirm"?, "timer"?, "by"}.

    `run(action, who)` carries out one DeskMat action and returns (ok, error); `info(kind)` answers
    "now_playing", "status" and "buttons" in a sentence. The rest is optional:
      context() -> {"app", "exe", "title"} of the window in front
      screen()  -> the text on the screen (async; Windows' own OCR)
      add_tile(tile) -> the page it went on
      events(event) -> pushes timer and status events to the island and the phone
      store     -> a folder for history and routines
      desk      -> the desktop helper: windows, tabs, clicking and typing (Windows only)
    """

    def __init__(self, run, info, buttons, ai: Ollama | None = None, *, context=None, screen=None, add_tile=None,
                 events=None, store=None, desk=None):
        from pathlib import Path

        from .extras import History, Routines, Timers
        self.run = run
        self.info = info
        self.tools = Tools(buttons)
        self.ai = ai or Ollama()
        self.context, self.screen, self.add_tile = context, screen, add_tile
        self.events = events or (lambda e: None)
        store = Path(store) if store else None
        self.history = History(store / "assistant-history.jsonl" if store else None)
        self.routines = Routines(store / "routines.json" if store else None)
        self.timers = Timers(self._timer_done)
        self._pending: dict[str, tuple[float, list[Plan], str]] = {}
        self.desk = desk
        self.agent = True                     # may click and type in apps for the person
        self.vision = True                    # do those tasks by looking, with a vision model, when there is one
        self.eyes = None                      # the vision models (vision.Eyes), set by the island
        self.brain = None                     # the planning model (vision.Eyes of LocalBrain / CloudVision)
        from .agent import ScreenAgent
        from .planner import Planner
        self.screen_agent = ScreenAgent(self)
        self.planner = Planner(self)
        self._gen = 0                         # goes up on "stop": running tasks see it and stop
        self.busy = False
        self.recent: list[tuple[float, str, str]] = []      # (when, what they said, what we said)
        self._last_calls: list[tuple[str, dict]] = []
        self._last_at = 0.0
        self.may_drive = lambda who: not who          # phones may not click and type on the PC (the server widens it)

    def stop(self) -> bool:
        """Stops a task that's running (the AI's steps). True if something was running."""
        self._gen += 1
        was = self.busy
        self.busy = False
        return was

    # ---- asking --------------------------------------------------------------------------------
    async def ask(self, text: str, who: str = "", ctx: dict | None = None, source: str = "") -> dict:
        """`who` = the phone's device id ("" = this PC); its role limits what may run. `ctx` = the app that was
        in front when the person asked (the island passes the one from before it took the focus)."""
        text = matcher.dedupe((text or "").strip()[:500])
        if not text:
            return {"ok": False, "say": "Say or type what you want the PC to do.", "acts": []}
        said = text
        from .lang import is_foreign
        if _DEPTH.get() == 0 and is_foreign(text) and matcher.match(text) is None:
            # (an English command with a message in Hindi, "send नमस्ते to riya", is left as it is: the message
            # must go as said, not as "Hello")
            from .lang import gloss, reorder
            rough = reorder(gloss(text))
            # Every word known and it's an everyday command ("व्हाट्सएप बंद करो" -> "close WhatsApp"): no model needed
            english = rough if not INDIC_SCRIPT.search(rough) and matcher.match(rough) else await self._english(text)
            if english:
                log.info("Understood %r as %r", text[:80], english[:80])
                self.events({"t": "heard", "text": english})
                text = english
        bare = matcher.normalise(text, fix=False).strip(" .!")
        if _DEPTH.get() == 0 and self.busy:
            self.stop()                                      # a new request replaces a task that's still running
            if STOP_WORDS.match(bare):
                out = {"ok": True, "say": "Stopped.", "did": ["Stopped."], "acts": [], "by": "built-in"}
                self.history.add(text, out, source)
                return out
        top = _DEPTH.get() == 0
        depth = _DEPTH.set(_DEPTH.get() + 1)
        try:
            if ctx is None and self.context:
                try:
                    ctx = self.context()
                except Exception:  # noqa: BLE001 - the app in front is a nice extra
                    ctx = None
            self.tools.ctx = ctx
            t0 = time.perf_counter()
            out = await self._ask(text, who, ctx)
            if top:                                         # every request's time in the log: a slow step shows
                log.info("Request %r took %.1fs (%s, %s): %s", text[:60], time.perf_counter() - t0,
                         out.get("by", "?"), "ok" if out.get("ok") else "failed", str(out.get("say", ""))[:100])
        finally:
            _DEPTH.reset(depth)
        out.setdefault("acts", [])
        out.setdefault("did", [])
        if ctx and top:
            out["ctx"] = {k: ctx.get(k) for k in ("app", "title") if ctx.get(k)}
        if top:
            self.history.add(said if said == text else f"{said} ({text})", out, source)
            now = time.monotonic()
            self.recent = [r for r in self.recent if now - r[0] < FOLLOW_FOR][-4:] + [(now, text, out.get("say", ""))]
        return out

    async def _ask(self, text: str, who: str, ctx: dict | None) -> dict:
        routine = self.routines.get(text)
        if routine and _DEPTH.get() <= 3:
            out = await self.ask(routine, who, ctx)
            out["say"] = (out.get("say") or "").strip()
            out["by"] = "routine"
            return out
        calls = self._follow_up(text)
        if calls is None:
            calls = _keep_case(matcher.match(text), text)
        if calls is not None:
            self._via_ai = False
            if _DEPTH.get() == 1:
                self._last_calls, self._last_at = calls, time.monotonic()
            out = await self._carry_out([self.tools.plan(n, a) for n, a in calls], who)
            out.setdefault("by", "built-in")
            # A command about something by name that found nothing (often a misheard name): the planner tries
            # again, with the list of what's actually open.
            if not out.get("ok") and not out.get("confirm") and _DEPTH.get() == 1 \
                    and not all(n in SIMPLE for n, _ in calls) and await self._brain_ready():
                again = await self.planner.run(text, who, note=out.get("say", ""))
                if again.get("acts") or again.get("confirm") or again.get("card"):
                    return again
                return out                  # the planner only talked: the built-in answer says what's true
            return out
        if _DEPTH.get() == 1 and self._unclear(text):
            log.info("Assistant: %r isn't clear enough to act on", text[:80])
            return {"ok": False, "say": "Sorry, I didn't catch that. Could you say it again?", "acts": [], "by": "built-in"}
        if await self._brain_ready():
            return await self.planner.run(text, who)
        return await self._ask_ai(text, who, ctx)

    def _unclear(self, text: str) -> bool:
        """One to three words with no command word, no app and nothing that's open in them: noise heard as words."""
        from .lang import is_foreign
        if is_foreign(text):
            return False
        toks = re.findall(r"[a-z]+", text.lower())
        if not toks or len(toks) > 3 or "?" in text:
            return False
        if any(t in KNOWN for t in toks):
            return False
        from .tools import APPS
        vague = {"web", "app", "apps", "the", "and", "for", "online", "site", "sites", "desktop", "store", "home", "new",
                 "free", "my", "on", "in", "of", "to", "it", "is", "at"}
        from .names import SITES
        names = {w for x in APPS for w in re.findall(r"[a-z]+", x["name"].lower())} - vague
        names |= {n.lower() for x in SITES for n in (x.name, *x.aliases) if re.fullmatch(r"[A-Za-z]{4,}", n)}  # Meesho
        names |= {w for r in self.routines.list() for w in re.findall(r"[a-z]+", r["name"].lower())}
        try:
            names |= {w for t in self.tools.buttons() for w in re.findall(r"[a-z]+", str(t.get("label", "")).lower())}
        except Exception:  # noqa: BLE001
            pass
        if self.desk is not None:
            cached = getattr(self.desk, "_places", (0, []))
            items = cached[1] if isinstance(cached, tuple) else []
            names |= {w for p in items for w in re.findall(r"[a-z]{3,}", f"{p.get('name', '')} {p.get('app', '')}".lower())}
        return not any(t in names - vague for t in toks if len(t) > 2)

    async def _english(self, text: str) -> str:
        """A request in Hindi, Gujarati or Hinglish as English, by the model that plans, with worked examples and a
        word-by-word gloss beside it (on its own, the 2B model left words untranslated: "Brightness ઓછી કરો")."""
        from .lang import EXAMPLES, gloss, reorder
        rough = gloss(text)
        shots = [m for src, en in EXAMPLES for m in ({"role": "user", "content": src}, {"role": "assistant", "content": en})]
        ask = text + (f"\n(Word by word: {rough})" if rough and rough != text else "")
        msgs = [{"role": "system", "content": TRANSLATE}, *shots, {"role": "user", "content": ask}]
        out = ""
        try:
            if await self._brain_ready():
                out = await self.brain.chat(msgs, None, 80)
            elif self.ai is not None:
                out = (await self.ai.chat(msgs, [], max_tokens=80, short=True)).get("content", "")
        except Exception as e:  # noqa: BLE001
            log.info("translating %r: %s", text[:60], e)
        lines = re.sub(r"<think>.*?</think>", "", out or "", flags=re.S).strip().strip('"\u201C\u201D').splitlines()
        out = re.sub(r"^\(?word by word:?\)?\s*", "", lines[0].strip(), flags=re.I) if lines else ""
        if out and not INDIC_SCRIPT.search(_unquoted(out)):        # Hindi inside quotes is the message itself
            return out[:300]
        if rough and not INDIC_SCRIPT.search(rough):
            log.info("Translation fell back to the word-by-word gloss: %r", rough)
            return reorder(rough)[:300]                  # every word known: better than nothing
        return ""

    async def _brain_ready(self) -> bool:
        try:
            return self.brain is not None and await self.brain.ready()
        except Exception:  # noqa: BLE001
            return False

    def _follow_up(self, text: str) -> list[tuple[str, dict]] | None:
        """"more" / "less" right after a step up or down: the same again, or the other way."""
        if time.monotonic() - self._last_at > FOLLOW_FOR or not self._last_calls:
            return None
        t = matcher.normalise(text, fix=False).strip(" .!")
        steps = [(n, a) for n, a in self._last_calls if a.get("direction") in ("up", "down")]
        if not steps or len(steps) != len(self._last_calls):
            return None
        if MORE.match(t):
            return steps
        if LESS.match(t):
            return [(n, {**a, "direction": "down" if a["direction"] == "up" else "up"}) for n, a in steps]
        return None

    async def confirm(self, token: str, yes: bool, who: str = "") -> dict:
        self._expire()
        item = self._pending.pop(str(token), None)
        if item is None:
            return {"ok": False, "say": "That question has expired. Ask again.", "acts": []}
        if not yes:
            return {"ok": True, "say": "Cancelled.", "did": [], "acts": []}
        _, plans, _ = item
        return await self._carry_out(plans, who, confirmed=True)

    # ---- running plans -----------------------------------------------------------------------
    async def _carry_out(self, plans: list[Plan], who: str = "", confirmed: bool = False) -> dict:
        from .extras import chip
        says, did, acts, failed = [], [], [], False
        extra: dict = {}
        for i, plan in enumerate(plans):
            if plan.error:
                says.append(plan.say)
                continue
            if plan.confirm and not (confirmed and i == 0):     # only the step they said yes to is approved
                token = secrets.token_urlsafe(8)
                self._expire()
                self._pending[token] = (time.monotonic(), plans[i:], plan.confirm)
                done = " ".join(says)
                return {"ok": True, "say": (done + " " if done else "") + plan.confirm, "did": did, "acts": acts,
                        "confirm": {"token": token, "text": plan.confirm}}
            if plan.special:
                if plan.special in ("now_playing", "status", "buttons"):
                    says.append(await self.info(plan.special))
                    continue
                r = await self._special(plan, who)
                says.append(r.get("say", ""))
                acts.extend(r.get("acts", []))
                did.extend(r.get("did", []))
                failed = failed or r.get("ok") is False
                extra.update({k: v for k, v in r.items() if k in ("card", "timer", "copy", "by", "confirm", "hush", "image")
                              and v is not None})
                if "confirm" in r:
                    return {"ok": True, "say": " ".join(s for s in says if s), "did": did, "acts": acts, **extra}
                continue
            if plan.data.get("switch") or plan.data.get("reuse"):
                done = await self._switch_if_open(plan)
                if done is not None:
                    says.append(done["say"])
                    did.extend(done.get("did", []))
                    acts.extend(done.get("acts", []))
                    continue
            ok, error = True, None
            for action in plan.actions:
                ok, error = await self.run(action, who)
                acts.append(chip(action, plan.say if len(plan.actions) == 1 else "", ok, error))
                if not ok:
                    break
            if ok:
                says.append(plan.say)
                did.append(plan.say)
            else:
                failed = True
                says.append(error or "That didn't work.")
        ok = not failed and (bool(did) or any(p.special for p in plans) or not any(p.error for p in plans))
        return {"ok": ok, "say": " ".join(s for s in says if s) or "Done.", "did": did, "acts": acts, **extra}

    async def _special(self, plan: Plan, who: str) -> dict:
        """The commands the assistant answers itself: timers, the screen, routines, buttons, again, help."""
        from .extras import AGAIN, Routines, as_command, button_label, make_tile, say_duration  # noqa: F401
        k, d = plan.special, plan.data
        if k in DESK_WRITE and not self.may_drive(who):
            return {"say": "Clicking, typing and closing windows only work from the PC itself.", "ok": False}
        if k == "timer_set":
            t = self.timers.add(d["seconds"], d["label"])
            self.events({"t": "timer", **t})
            end = time.strftime("%H:%M", time.localtime(t["ends"]))
            what = "Reminder" if d["label"] != "Timer" else "Timer"
            return {"say": f"{what} set for {say_duration(d['seconds'])}.", "timer": t, "did": [f"{what} set."],
                    "acts": [{"icon": "timer", "text": f"{d['label']} · ends at {end}", "ok": True}]}
        if k == "timer_cancel":
            gone = self.timers.cancel(d.get("label") or None)
            for t in gone:
                self.events({"t": "timer_cancel", "id": t["id"]})
            if not gone:
                return {"say": "There's no timer running."}
            return {"say": "Cancelled " + (f"the {gone[0]['label'].lower()} timer." if len(gone) == 1 else f"{len(gone)} timers."),
                    "did": ["Timer cancelled."]}
        if k == "timer_left":
            items = self.timers.list()
            if not items:
                return {"say": "There's no timer running."}
            return {"say": " ".join(f"{t['label']}: {say_duration(t['left'])} left." for t in items[:3])}
        if k == "screen":
            return await self._screen(d["mode"])
        if k == "routine_create":
            cmd = as_command(d["command"])
            self.routines.put(d["name"], cmd)
            known = matcher.match(cmd) is not None
            note = "" if known else " Parts of it will go to the AI."
            return {"say": f"Saved. Say \u201C{d['name']}\u201D to run it.{note}", "did": ["Routine saved."],
                    "card": {"title": f"Routine \u00B7 {d['name']}", "body": cmd}}
        if k == "routine_run":
            cmd = self.routines.get(d["name"])
            if not cmd:
                names = ", ".join(r["name"] for r in self.routines.list()) or "none yet"
                return {"say": f"There's no routine called {d['name']}. Your routines: {names}.", "ok": False}
            out = await self.ask(cmd, who)
            return {**out, "by": "routine"}
        if k == "routine_delete":
            ok = self.routines.remove(d["name"])
            return {"say": f"Deleted the {d['name']} routine." if ok else f"There's no routine called {d['name']}.",
                    "ok": ok}
        if k == "routine_list":
            items = self.routines.list()
            if not items:
                return {"say": "No routines yet. Try \u201Ccreate a routine called goodnight that turns everything down\u201D."}
            return {"say": f"You have {len(items)} routine{'s' if len(items) != 1 else ''}.",
                    "card": {"title": "Routines", "body": "\n".join(f"\u2022 {r['name']}: {r['command']}" for r in items)}}
        if k == "add_button":
            return await self._add_button(as_command(d["command"]), d.get("label") or "")
        if k == "again":
            last = self.history.last_command()
            if not last:
                return {"say": "There's nothing to do again yet."}
            out = await self.ask(last, who)
            return {**out, "say": (out.get("say") or "Done.")}
        if k == "help":
            return {"say": HELP}
        if k == "agent_resume":
            return await self.screen_agent.resume(d)
        if k == "plan_steps":                       # a plan that had to be OK'd first (closing several windows)
            return await self.planner.execute(d["steps"], d["refs"], who, d.get("said", ""))
        if k == "hush":
            ran = self.stop()
            return {"say": "Stopped." if ran else "Okay.", "hush": True}
        done = await self.screen_special(k, d)
        if done is not None:
            return done
        return {"say": "I can't do that yet.", "ok": False}

    async def _add_button(self, command: str, label: str) -> dict:
        from .extras import button_label, make_tile
        calls = matcher.match(command)
        if not calls:
            return {"say": f"I couldn't turn \u201C{command}\u201D into a button. Try a command I know, like "
                           "\u201Copen YouTube\u201D or \u201Cvolume 30\u201D.", "ok": False}
        plans = [self.tools.plan(n, a) for n, a in calls]
        actions, says = [], []
        for p in plans:
            if p.error or p.special or p.confirm or not p.actions:
                why = p.say if p.error else "that needs a question first, so it can't be a one-tap button" if p.confirm \
                    else "that isn't something a button can do"
                return {"say": f"I couldn't make that button: {why}", "ok": False}
            actions.extend(p.actions)
            says.append(p.say)
        if not self.add_tile:
            return {"say": "Buttons can only be added while DeskMat is running.", "ok": False}
        tile = make_tile(label or button_label(command, actions, says), actions)
        try:
            page = self.add_tile(tile)
        except Exception as e:  # noqa: BLE001 - config refused it
            return {"say": f"I couldn't add the button: {e}", "ok": False}
        return {"say": f"Added \u201C{tile['label']}\u201D to {page}.", "did": ["Button added."],
                "acts": [{"icon": "spark", "text": f"{tile['icon']} {tile['label']} \u00B7 {page}", "ok": True}]}

    QUESTIONS = {
        # Asked what's on the screen, the model is told to LOOK: with bullet points and 80 lines of screen text
        # beside the picture, the 2B model only retold the words (tested: it then missed a house, a tree, a sun).
        "describe": "Describe what you SEE on this screen in 3 or 4 short sentences. Start with the main picture or "
                    "video: who or what is in it, what is happening. Then say which app or website it is. Don't "
                    "read out lists of text.",
        "summary": "Summarise what's on my screen: what it is, and the main points, in 3 or 4 short bullet points "
                   "starting with \u2022.",
        "explain": "Explain what's on my screen simply, in up to 4 short sentences.",
    }

    async def _screen(self, mode: str) -> dict:
        if mode in self.QUESTIONS and self.desk is not None and self.vision and self.eyes is not None \
                and await self.eyes.ready():
            # The vision model looks at the screen itself (with the OCR text alongside for small print), as in
            # OpenSky; the text-only way below misses everything that isn't text and drops the layout.
            self.events({"t": "scan"})
            try:
                out = await self.screen_agent.look(self.QUESTIONS[mode], ocr=mode != "describe")
            except Exception as e:  # noqa: BLE001
                log.info("look failed, reading the text instead: %s", e)
            else:
                if out.get("ok"):
                    where = (self.tools.ctx or {}).get("app") or "Your screen"
                    title = f"{where} \u00B7 " + {"summary": "summary", "describe": "what's on screen"}.get(mode, "explained")
                    head = {"summary": "Here's the gist.", "describe": "Here's what I see."}.get(mode, "Here's what it means.")
                    log.info("Screen %s: %s", mode, out["say"][:300].replace("\n", " / "))
                    return {"ok": True, "say": head, "card": {"title": title, "body": out["say"][:1500]}, "copy": True,
                            "by": "ai", "acts": out.get("acts", []), "speak": _spoken(out["say"])}
        if not self.screen:
            return {"say": "Reading the screen only works on Windows with DeskMat running.", "ok": False}
        self.events({"t": "scan"})
        try:
            got = await self.screen()
        except Exception as e:  # noqa: BLE001 - OCR missing or Windows refused
            return {"say": f"I couldn't read the screen: {e}", "ok": False}
        text = (got.get("text") if isinstance(got, dict) else str(got or "")).strip()
        where = (got.get("app") if isinstance(got, dict) else "") or "your screen"
        if not text:
            return {"say": "I couldn't find any text on the screen.", "ok": False}
        if mode == "copy":
            ok, err = await self.run({"type": "clipboard", "op": "set", "text": text}, "")
            return {"say": "Copied the text on your screen." if ok else (err or "Couldn't copy it."), "ok": ok,
                    "acts": [{"icon": "kbd", "text": f"{len(text.split())} words copied", "ok": ok}]}
        if mode == "read":
            return {"say": f"Here's the text in {where}.", "card": {"title": f"{where} \u00B7 text", "body": text[:2500]},
                    "copy": True}
        task = ("Summarise the text below in at most 4 short bullet points (start each with \u2022). Plain English."
                if mode == "summary" else
                "Explain the text below simply, in at most 4 short sentences.")
        system = ("You read text captured from the user's screen. " + task +
                  " No preamble. If the text is just menus or buttons, say what the window is.")
        try:
            if await self._brain_ready():
                got = await self.brain.ask(system, text[:6000] + "\n\nAnswer as JSON {\"answer\": ...}.", None,
                                           {"type": "object", "properties": {"answer": {"type": "string"}},
                                            "required": ["answer"]}, max_tokens=360)
                body = re.sub(r"<think>.*?</think>", "", str(got.get("answer") or ""), flags=re.S).strip()[:1500]
            else:
                reply = await self.ai.chat([{"role": "system", "content": system},
                                            {"role": "user", "content": text[:6000]}], [], max_tokens=320, short=False)
                body = re.sub(r"<think>.*?</think>", "", reply.get("content", ""), flags=re.S).strip()[:1500]
        except AiUnavailable as e:
            return {"say": f"I read the screen, but the AI isn't available to summarise it: {e}",
                    "card": {"title": f"{where} \u00B7 text", "body": text[:2500]}, "copy": True, "ok": False}
        head = "Here's the gist." if mode == "summary" else "Here's what it means."
        log.info("Screen %s (from the text): %s", mode, body[:300].replace("\n", " / "))
        return {"say": head, "card": {"title": f"{where} \u00B7 {'summary' if mode == 'summary' else 'explained'}",
                                      "body": body}, "copy": True, "by": "ai", "speak": _spoken(body)}

    def _timer_done(self, t: dict) -> None:
        self.events({"t": "timer_done", **t})

    def _expire(self) -> None:
        now = time.monotonic()
        for k in [k for k, (at, _, _) in self._pending.items() if now - at > CONFIRM_FOR]:
            del self._pending[k]

    def _screen_wanted(self, text: str) -> bool:
        return bool(self.desk and self.agent and SCREEN_ASK.search(text))

    def _context_messages(self) -> list[dict]:
        """The last few exchanges (a few minutes), so "and the brightness?" or "the other one" make sense."""
        now = time.monotonic()
        out: list[dict] = []
        for at, said, reply in self.recent[-3:]:
            if now - at < FOLLOW_FOR and reply:
                out += [{"role": "user", "content": said}, {"role": "assistant", "content": reply}]
        return out

    async def _ask_ai(self, text: str, who: str = "", ctx: dict | None = None) -> dict:
        screen = self._screen_wanted(text) and not who          # clicking and typing: from this PC only
        system = SYSTEM + (SCREEN_SYSTEM if screen else "")
        if ctx and ctx.get("app"):
            system += f" The app in front is {ctx['app']}" + (f", showing \u201C{ctx['title'][:80]}\u201D." if ctx.get("title") else ".")
        names = [r["name"] for r in self.routines.list()][:12]
        if names:
            system += " The person's routines: " + ", ".join(names) + "."
        specs = SPECS if screen else [s for s in SPECS if s["function"]["name"] not in SCREEN_TOOLS]
        messages = [{"role": "system", "content": system}, *EXAMPLES, *self._context_messages(),
                    {"role": "user", "content": text}]
        did: list[str] = []
        acts: list[dict] = []
        extra: dict = {}
        nudged = False
        gen = self._gen
        self.busy, self._via_ai = True, True
        rounds = MAX_SCREEN_ROUNDS if screen else MAX_ROUNDS
        try:
            for _ in range(rounds):
                if self._gen != gen:
                    return {"ok": True, "say": "Stopped.", "did": did, "acts": acts, "by": "ai"}
                if did:
                    self.events({"t": "step", "text": "Thinking"})
                reply = await self.ai.chat(messages, specs, max_tokens=320 if screen else 200)
                if self._gen != gen:
                    return {"ok": True, "say": "Stopped.", "did": did, "acts": acts, "by": "ai"}
                if not reply["tool_calls"]:
                    content = _short(reply["content"])
                    if not did:
                        # It wrote the action as text ("media prev", "open task manager"): do that.
                        raw = re.sub(r"<think>.*?</think>", "", reply["content"] or "", flags=re.S)
                        calls = [c for c in (_as_command(raw) or []) if not _not_asked(c[0], c[1], text)]
                        if calls:
                            out = await self._carry_out([self.tools.plan(n, a) for n, a in calls], who)
                            return {**out, "by": "ai"}
                        # It promised ("I'll adjust the volume") but did nothing: send it back once.
                        if not nudged and _PROMISE.search(content or ""):
                            nudged = True
                            messages.append({"role": "assistant", "content": reply["content"]})
                            messages.append({"role": "user", "content": "You didn't call any tool, so nothing "
                                             "happened. Call the tools now to do it."})
                            continue
                    if not did and (nudged or not content.strip(" .!")):
                        return {"ok": False, "say": "I couldn't work out what to do there.", "did": did, "acts": acts,
                                "by": "ai"}
                    pretend = not did and (_PROMISE.search(content) or _CLAIM.search(content))
                    if pretend:
                        log.info("Assistant: the AI said %r without doing anything", content)
                    say = "I couldn't work out what to do there." if pretend else content
                    return {"ok": not pretend, "say": say or " ".join(did) or "Done.",
                            "did": did, "acts": acts, "by": "ai", **extra}
                messages.append({"role": "assistant", "content": reply["content"],
                                 "tool_calls": [{"function": {"name": c["name"], "arguments": c["arguments"]}}
                                                for c in reply["tool_calls"]]})
                picture = None
                for call in reply["tool_calls"]:
                    if self._gen != gen:
                        return {"ok": True, "say": "Stopped.", "did": did, "acts": acts, "by": "ai"}
                    why = _not_asked(call["name"], call["arguments"], text)
                    if why:
                        log.info("Assistant: skipped %s (%s)", call["name"], why)
                        messages.append({"role": "tool", "tool_name": call["name"], "content": f"Not done: {why}."})
                        continue
                    if call["name"] == "look":
                        result = await self._look(want_picture=False)
                        picture = result.pop("image", None) or picture
                    else:
                        plan = self.tools.plan(call["name"], call["arguments"])
                        result = await self._carry_out([plan], who)
                    if result.get("confirm"):
                        # Ask the person before anything that can't be undone; nothing more runs meanwhile.
                        return {**result, "did": did + result.get("did", []), "acts": acts + result.get("acts", []),
                                "by": "ai"}
                    did.extend(result.get("did", []))
                    acts.extend(result.get("acts", []))
                    extra.update({k: v for k, v in result.items() if k in ("card", "timer", "copy")})
                    messages.append({"role": "tool", "tool_name": call["name"], "content": result["say"]})
                if picture:
                    messages.append({"role": "user", "content": "This is the window now; the numbers match the list.",
                                     "images": [picture]})
                if screen and did:
                    await asyncio.sleep(0.35)                  # let the app catch up before the next look
            return {"ok": True, "say": " ".join(did[-2:]) or "Done.", "did": did, "acts": acts, "by": "ai", **extra}
        except AiUnavailable as e:
            hint = "I didn't understand that as a built-in command, and the AI isn't available: " + str(e)
            return {"ok": False, "say": hint, "did": did, "acts": acts, "by": "ai"}
        finally:
            if self._gen == gen:
                self.busy = False
            self._via_ai = False


def _unquoted(text: str) -> str:
    return re.sub(r"[\"\u201C][^\"\u201D]*[\"\u201D]", "", text or "")


def _keep_case(calls: list[tuple[str, dict]] | None, said: str) -> list[tuple[str, dict]] | None:
    """The matcher works in lower case; a message or text to type keeps the case it was said in ("Hi Riya")."""
    if not calls:
        return calls
    out = []
    for name, args in calls:
        for key in ("text", "name"):
            if name in ("chat", "type_into", "type_text") and args.get(key):
                m = re.search(re.escape(args[key]).replace(r"\ ", r"\s+"), said, re.I)
                if m:
                    args = {**args, key: m.group(0)}
        out.append((name, args))
    return out


_TOOLISH = re.compile(r"^\s*(?:<tool_call>\s*)?(\{.*\})\s*(?:</tool_call>)?\s*$", re.S)


def _as_command(text: str) -> list[tuple[str, dict]] | None:
    """A reply that is really an action written as text: JSON {"name", "arguments"}, "media prev", or a command."""
    t = (text or "").strip().strip("`").strip()
    if not t or len(t) > 160:
        return None
    m = _TOOLISH.match(t)
    if m:
        try:
            obj = json.loads(m.group(1))
            name, args = obj.get("name"), obj.get("arguments") or obj.get("parameters") or {}
            if isinstance(name, str) and isinstance(args, dict):
                return [(name, args)]
        except ValueError:
            pass
    words = t.rstrip(".").split()
    if len(words) == 2 and words[0] == "media" and words[1] in ("next", "prev", "previous", "play_pause", "stop", "pause", "play"):
        op = {"previous": "prev", "pause": "play_pause", "play": "play_pause"}.get(words[1], words[1])
        return [("media", {"op": op})]
    if len(words) <= 8 and not t.endswith("?"):
        return matcher.match(t.rstrip("."))
    return None


def _short(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()     # qwen3's thinking, if any
    text = re.sub(r"[*_`#]", "", text)
    return text[:300]


__all__ = ["Assistant", "AiUnavailable", "Ollama"]


def _spoken(body: str, limit: int = 420) -> str:
    """What's said aloud for a summary heard by voice: the summary itself (bullets as sentences), not just
    "Here's the gist." (the card shows it in full)."""
    lines = [re.sub(r"^[\s\u2022*\-\d.)]+", "", x).strip() for x in (body or "").splitlines()]
    text = " ".join(x if x.endswith((".", "!", "?")) else x + "." for x in lines if x)
    if len(text) > limit:
        cut = text[:limit].rsplit(". ", 1)[0]
        text = cut + "." if cut else text[:limit]
    return text

