"""Understanding anything: the planner.

The built-in commands only cover fixed phrasings. Everything else (and every built-in command that found
nothing) comes here: ONE call to the model, which gets what you said *and what's on your screen right now*
(every open window and browser tab, numbered, what's playing, what can be opened), and answers with a plan of
typed steps as JSON. DeskMat then checks the plan and carries the steps out itself.

A small model (Qwen3-VL 2B on a 4 GB GPU) gets a lot right but also makes the same few kinds of mistake, all seen
in real logs. So the plan is never trusted blindly; `review()` puts each of these right before anything runs:

* it copies a window number from the examples (switches to the wrong window)  -> the step must name its target too,
  and the number has to agree with the name;
* it does the opposite ("close the folder" -> opened Downloads)               -> open while you said close is a close;
* it invents values ("set a reminder" -> 1 hour)                             -> a time you didn't say is asked for;
* it types or presses keys, turns the screen off... unasked                  -> only what your words ask for runs;
* it adds a screen task to a plain switch ("...and open the video")            -> dropped unless you asked for one;
* it types the message before opening the chat ("send hi to X")              -> one task in the app that asks first;
* it says it did things it didn't ("Searching in WhatsApp" for a Google search) -> the answer comes from what
                                                                                  actually happened, not from the plan.
"""
from __future__ import annotations

import asyncio
import logging
import re
import time

from .places import best, score, words
from .tools import Plan

log = logging.getLogger(__name__)

DO = ("open", "switch", "close", "new_tab", "new_window", "search", "open_result", "back", "media", "volume",
      "brightness", "window", "close_tab", "click", "chat", "read", "timer", "cancel_timer", "wait", "power", "keys",
      "type", "say")
# Older step kinds the model may still write: mapped to the new ones in review()
OLD_KINDS = {"play_first": {"do": "open_result", "n": 1, "kind": "video"}, "open_first": {"do": "open_result", "n": 1}}
SCHEMA = {
    "type": "object",
    "properties": {
        "steps": {"type": "array", "minItems": 1, "maxItems": 3, "items": {"type": "object", "properties": {
            "do": {"type": "string", "enum": list(DO)},
            "ref": {"type": "string"}, "name": {"type": "string"}, "query": {"type": "string"},
            "site": {"type": "string"}, "op": {"type": "string"}, "level": {"type": "integer"},
            "n": {"type": "integer"}, "kind": {"type": "string", "enum": ["video", "short", "product", "link"]},
            "seconds": {"type": "integer"}, "text": {"type": "string"},
            "keys": {"type": "array", "items": {"type": "string"}}}, "required": ["do"]}},
    },
    "required": ["steps"],
}
# The fixed part of the prompt: short (a 2B model follows a short list far better than 1,400 tokens of rules), and
# the same on every call, so Ollama keeps it cached: only the window list and the request are new each time.
SYSTEM = """You turn a spoken request to a Windows PC into 1 to 3 steps. Speech may mishear names: match them to the list.
Steps:
open{name} an app, site or folder | switch{ref} to a window or tab from the list | close{ref or name}
new_tab{name} | new_window{name} | search{query,site} (no site said: the site in front)
open_result{n,kind} the n-th result on the page in front; kind: video, short, product or link
back (the browser's Back) | media{op: play,pause,next,prev} | volume{level or op: up,down,mute,unmute}
brightness{level or op: up,down} | window{op: maximize,minimize,fullscreen,exit_fullscreen}
click{name} a button, link or file on screen by its name | chat{op: open or send, name, text} in WhatsApp
read{op: describe,read,summary,explain,ask} the screen (ask: a question about it) | timer{seconds,text} | cancel_timer | wait{seconds}
power{op: lock,sleep} | keys{keys} | type{text} | say{text}: answer briefly, or ask what they mean
Only what was asked. Names and words come from the request or the list; never invent them.
Unclear or noise: one say step asking them to repeat. Live facts (weather, news, prices): search google.
Example list: w1 Chrome tab: Lofi beats - YouTube (in front, playing) | w2 WhatsApp window: WhatsApp
"pause it and open riya's chat" -> {"steps":[{"do":"media","op":"pause"},{"do":"chat","op":"open","name":"Riya"}]}
"play the second video, not a short" -> {"steps":[{"do":"open_result","n":2,"kind":"video"}]}
"go to whatsapp" -> {"steps":[{"do":"switch","ref":"w2"}]}
Answer with JSON {"steps":[...]}."""

# What the person's words have to contain before a step of this kind may run (the model once typed a goodnight
# poem into the window in front and turned the screen off for "I'm going to sleep, turn everything down").
ASKED = {
    "type": re.compile(r"\b(?:type|write|enter|input|fill|paste|dictate)\b", re.I),
    "keys": re.compile(r"\b(?:press|key|keys|shortcut|hotkey|ctrl|control|alt|shift|win|windows key|enter|esc|escape|"
                       r"new window|incognito)\b", re.I),
    "close": re.compile(r"\b(?:close|quit|exit|kill|shut|end|get rid of)\b", re.I),
    "lock": re.compile(r"\block\b", re.I),
    "sleep": re.compile(r"\b(?:sleep|hibernate)\b(?!.*\b(?:i'?m|i am|going to)\b)", re.I),
    "display_off": re.compile(r"\b(?:screen|display|monitor)\b.*\boff\b|\boff\b.*\b(?:screen|display|monitor)\b", re.I),
    "restart": re.compile(r"\b(?:restart|reboot)\b", re.I),
    "shutdown": re.compile(r"\b(?:shut ?down|power off|turn off (?:the |my )?(?:pc|computer|laptop))\b", re.I),
    "mic": re.compile(r"\b(?:mic|microphone)\b", re.I),
}
CLOSE_WORDS = re.compile(r"\b(?:close|quit|exit|kill|shut)\b", re.I)
OPEN_WORDS = re.compile(r"\b(?:open|launch|start|run|go to|show)\b", re.I)
MESSAGE = re.compile(r"\b(?:send|reply|message|text|tell)\b(?:.+\bto\b|.+\b(?:on|in) (?:whatsapp|telegram|teams|slack|"
                     r"discord|instagram|messenger|signal)\b|\s+\w+\s+(?:that|saying)\b)|\breply\b", re.I)
NOT_MESSAGE = re.compile(r"\b(?:screen|clipboard|the text on|read)\b", re.I)
# A sentence that says something was done: only true when a step did it
CLAIM = re.compile(r"\b(?:closed|opened|opening|playing|paused|skipped|muted|unmuted|switched|switching|launched|"
                   r"started|stopped|turned (?:on|off|up|down)|set (?:to|at|for)|searching|deleted|sent|sending|typed|"
                   r"clicked|minimi[sz](?:ed|ing)|maximi[sz](?:ed|ing)|activated|is now|has been|remind you|reminder (?:is )?set)\b|"
                   r"\b(?:i'?ll|i will|let me|i'?m going to) (?!be\b)", re.I)


def asked_for(kind: str, text: str) -> bool:
    """Whether the person's own words ask for this kind of step."""
    if kind == "sleep":
        if re.search(r"\b(?:i'?m|i am|we'?re|we are|i'?ll|i will)\s+(?:going (?:to )?|off to |about to )?(?:sleep|bed)\b", text, re.I):
            return False                                    # "I'm going to sleep": about the person, not the PC
        return bool(re.search(r"\b(?:sleep|hibernate)\b", text, re.I))
    rx = ASKED.get(kind)
    return bool(rx and rx.search(text))
# A screen task is only for doing something inside an app; these words say the person asked for one
IN_APP = re.compile(r"\b(?:click|tap|press|type|write|fill|send|reply|message|chat|select|choose|pick|tick|check|"
                    r"uncheck|enable|disable|subscribe|like|comment|post|sign ?in|log ?in|add|create|rename|delete|"
                    r"remove|download|upload|book|order|episode|turn on|turn off|dark mode|settings?|profile|"
                    r"menu|button|link|field|form|scroll|find|search (?:in|for)|look for|first|second|third|"
                    r"number|\d{2,})\b", re.I)
# ...or asks about what's on the screen (the screen task then looks and answers)
ABOUT_SCREEN = re.compile(r"^(?:what|where|which|who|how|is|are|does|do|did|can you see|tell me)\b.*\b(?:ask|asks|asking|"
                          r"say|says|saying|said|written|show|shows|shown|showing|mean|means|this|here|screen|page|"
                          r"message|mail|email|chat|button|error|wrong|open)\b", re.I)
# ...and a task that only repeats what another kind of step does
NOT_A_TASK = re.compile(r"^(?:open|play|start|show|go to|switch to|bring up|find)?\s*(?:the |this |that |a )?"
                        r"(?:video|site|website|page|tab|window|app|screen|it)\s*$|full ?screen|maximi[sz]e|minimi[sz]e|"
                        r"\b(?:pause|resume|unpause|mute|unmute|volume|brightness)\b", re.I)
# A screen task that is really another kind of step ("make YouTube screen full" -> full screen)
AS_STEP = (
    (re.compile(r"\bfull ?screen\b|\bscreen full\b", re.I), {"do": "window", "op": "fullscreen"}),
    (re.compile(r"\bmaximi[sz]e\b|\bfull size\b", re.I), {"do": "window", "op": "maximize"}),
    (re.compile(r"\bminimi[sz]e\b", re.I), {"do": "window", "op": "minimize"}),
    (re.compile(r"^(?:pause|stop)\b", re.I), {"do": "media", "op": "pause"}),
    (re.compile(r"^(?:play|resume|unpause)(?: (?:the |this )?(?:video|song|music))?$", re.I), {"do": "media", "op": "play"}),
)
# What the words have to be about before a volume, brightness or media step may run (it once turned the volume
# down for "it's too bright", set the VOLUME to 100 for "keep brightness at 100", and paused after playing).
SOUND = re.compile(r"\b(?:volume|sound|audio|loud|louder|quiet|quieter|soft|softer|hear|music|song|mute|unmute|speaker|"
                   r"speakers|noise|noisy|everything|all|video|movie|turn (?:it|this|that) (?:up|down))\b", re.I)
LIGHT = re.compile(r"\b(?:bright|brightness|brighter|dim|dimmer|dark|darker|screen|light|see|glare|eyes|everything|all)\b", re.I)
MEDIA_WORDS = {"pause": re.compile(r"\b(?:pause|paused|stop|post|hold|freeze|after)\b", re.I),
               "next": re.compile(r"\b(?:next|skip|another|forward)\b", re.I),
               "prev": re.compile(r"\b(?:prev|previous|back|before|last|earlier)\b", re.I)}
# ...and before a window is resized (it once maximised the Downloads folder it had only been asked to switch to)
WINDOW_WORDS = {
    "maximize": re.compile(r"\b(?:maximi[sz]e|max|maximum|big|bigger|full|large|larger|whole screen)\b", re.I),
    "minimize": re.compile(r"\b(?:minimi[sz]e|small|smaller|hide|down)\b", re.I),
    "fullscreen": re.compile(r"\b(?:full ?screen|full|whole screen|big|bigger)\b", re.I),
    "exit_fullscreen": re.compile(r"\b(?:exit|leave|smaller|small|normal|minimi[sz]e|not|out)\b", re.I),
    "restore": re.compile(r"\b(?:restore|normal|back|un ?minimi[sz]e|bring)\b", re.I),
}
# Words a search may have that the person didn't say (it searched "arijit singh concert" for "arijit singh ke
# gaane chalao", copying an example): other words in a search must come from the request.
SEARCH_EXTRA = {"song", "songs", "music", "video", "videos", "latest", "new", "official", "full", "movie", "live",
                "lyrics", "audio", "playlist", "episode", "the", "a", "of", "by", "and", "in", "on", "for", "to", "s"}
NUMBER = re.compile(r"\b(?:\d+(?:\.\d+)?|a|an|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|"
                    r"forty|fifty|sixty|half|quarter)\s*(?:-|\s)?(?:seconds?|secs?|minutes?|mins?|hours?|hrs?)\b", re.I)


def world_text(places: list[dict], front: int | None, playing: str, apps: list[str], folders: list[str],
               buttons: list[str], request: str = "") -> tuple[str, dict[str, dict]]:
    """What the model is shown of the screen, and the refs it may use: the window in front, what's playing, and
    the few windows and tabs that share words with the request. All 24 windows (plus 30 app names) were too much
    for the 2B model: it kept choosing the first tab in the list for unrelated requests."""
    refs: dict[str, dict] = {}
    said = {w for w in words(request) if len(w) > 2}

    def share(p):
        mine = {w for w in words(f"{p['name']} {p['app']}") if len(w) > 2}
        n = len(said & mine)
        if not n and said:                                # "Antiquity" for Antigravity: by sound
            from .names import likeness
            n = int(any(likeness(a, b) >= 0.65 for a in said for b in mine))
        return n
    keep = []
    for p in places:
        is_front = p["hwnd"] == front and (p["kind"] == "window" or p.get("selected"))
        if is_front or (playing and _is_playing(p, playing)) or share(p):
            keep.append(p)
    keep.sort(key=lambda p: (-(p["hwnd"] == front and (p["kind"] == "window" or bool(p.get("selected")))), -share(p)))
    if not request:                                        # (no request given: the first few, as before)
        keep = sorted(places, key=lambda p: (p["hwnd"] != front, p["kind"] != "tab"))
    lines = []
    for p in keep[:8]:
        ref = f"w{len(refs) + 1}"
        tags = []
        if p["hwnd"] == front and (p["kind"] == "window" or p.get("selected")):
            tags.append("in front")
        if playing and _is_playing(p, playing):
            tags.append("playing")
        refs[ref] = {**p, "tags": tags}
        kind = f"{p['app']} tab" if p["kind"] == "tab" else f"{p['app']} window"
        lines.append(f"{ref} {kind}: {p['name'][:70]}" + (f" ({', '.join(tags)})" if tags else ""))
    text = "Open windows and tabs that may matter:\n" + ("\n".join(lines) or "(none)")
    if playing:
        text += f"\nPlaying now: {playing[:80]}"
    return text, refs


def _is_playing(p: dict, playing: str) -> bool:
    if p["kind"] != "tab":
        return False
    w = [x for x in words(playing) if len(x) > 2][:4]
    return bool(w) and sum(x in p["name"].lower() for x in w) >= max(1, len(w) - 1)


# ---- reviewing a plan -----------------------------------------------------------------------------------------
def resolve(step: dict, refs: dict) -> dict | None:
    """The window or tab a step means: its ref, unless the name it gives clearly belongs to another one (a ref
    copied from the examples), or the name alone when there's no ref."""
    r = str(step.get("ref") or "").strip().lower()
    name = str(step.get("name") or "").strip()
    item = refs.get(r)
    if name:
        other, s = best(name, list(refs.values()))
        if item is None:
            return other if other is not None and s >= 0.6 else None
        mine = score(name, item)
        tagged = any(t.split()[-1] in name.lower() for t in item.get("tags", []))   # "the playing one"
        if other is not None and other is not item and s >= 0.75 and mine < 0.3 and not tagged:
            log.info("planner: %s doesn't fit %r; %r does", r, name, other.get("name"))
            return other
    if item is None and r and not name:
        other, s = best(r, list(refs.values()))           # a name written into ref
        return other if other is not None and s >= 0.6 else None
    return item


def _named_in(text: str, item: dict) -> bool:
    """Whether the request names this window or tab: its words, or a word that sounds like its app."""
    from .names import likeness
    said = [w for w in words(text) if len(w) > 2 and w not in ("close", "quit", "exit", "kill", "the", "this", "that",
                                                              "window", "app", "tab", "please")]
    if not said:
        return "this" in text.lower() or "it" in words(text)          # "close this", "close it": the one in front
    hay = f"{item.get('name', '')} {item.get('app', '')} {item.get('exe', '')}".lower()
    if any(w in hay for w in said):
        return True
    return any(likeness(w, item.get("app") or "") >= 0.8 for w in said)


def _same_target(a: dict, b: dict) -> bool:
    na, nb = words(str(a.get("name") or "")), words(str(b.get("name") or b.get("text") or ""))
    return bool(na and nb) and (set(nb) <= set(na) or set(na) <= set(nb))


def _grounded_seconds(text: str) -> bool:
    return bool(NUMBER.search(text))


_WORDS_N = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
            "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
            "half": 0.5, "quarter": 0.25}
_DURATION = re.compile(r"(\d+(?:\.\d+)?|a|an|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|twenty|thirty|"
                       r"forty|fifty|sixty|half(?: an?)?|quarter(?: of an?)?)\s*-?\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)\b",
                       re.I)


def durations_in(text: str) -> list[int]:
    """Each time the person said ("25 minute", "two minutes", "an hour"), in seconds."""
    out = []
    for n, unit in _DURATION.findall(text or ""):
        v = float(n) if n[0].isdigit() else _WORDS_N.get(n.split()[0].lower(), 1)
        u = unit.lower()
        out.append(int(round(v * (3600 if u.startswith("h") else 1 if u.startswith("s") else 60))))
    return [d for d in out if 0 < d <= 86400]


def seconds_in(text: str, guess: int = 0) -> int:
    """The time for a timer, from the person's words, not the model's (it once set 25 SECONDS for "a 25 minute
    focus timer"): the model's number when it is one of the times said (or all of them added up: "an hour and 10
    minutes"), else the only time said; 0 when none was said."""
    said = durations_in(text)
    if not said:
        return 0
    if guess and (guess in said or guess == sum(said)):
        return guess
    if len(said) == 1:
        return said[0]
    return said[-1] if not guess else min(said, key=lambda d: abs(d - guess))


def _grounded_words(query: str, text: str) -> str:
    """The search words that the request contains (spelled a little differently is fine)."""
    import difflib
    said = re.findall(r"[a-z0-9]+", text.lower())
    keep = []
    for w in query.split():
        k = re.sub(r"[^a-z0-9]", "", w.lower())
        if not k:
            continue                                  # "-", "|": not a word
        if k in SEARCH_EXTRA or k in said or any(difflib.SequenceMatcher(None, k, x).ratio() >= 0.8 for x in said):
            keep.append(w)
    return " ".join(keep).strip() if any(re.sub(r"[^a-z0-9]", "", w.lower()) not in SEARCH_EXTRA for w in keep) else ""


ORDINAL = re.compile(r"\b(?:first|1st|top|second|2nd|third|3rd|fourth|4th|fifth|5th|last|pehla|pehli|dusra|dusri|"
                     r"teesra|teesri|number \d+)\b", re.I)
RESULT_WORDS = re.compile(ORDINAL.pattern + r"|\b(?:any|one) of (?:them|these|those)\b", re.I)
PLAY = re.compile(r"\b(?:play|watch|listen|chalao|chala do|bajao|vagado)\b", re.I)


def _from_screen_task(s: dict, text: str, message: bool) -> tuple[dict | None, str]:
    """An old-style screen task as one of the skills, or None (a free-form task the PC doesn't do)."""
    task = str(s.get("task") or s.get("text") or "").strip()
    swap = next((dict(step) for rx, step in AS_STEP if rx.search(task)), None)
    if swap and not message:
        return {**swap, "ref": s.get("ref"), "name": s.get("name")}, swap["do"]
    if message:
        parsed = _chat_from_words(text)
        return (parsed, "chat") if parsed else (None, "")
    if ABOUT_SCREEN.search(text):                       # "what is mum asking me": a look at the screen, no clicks
        return {"do": "read", "op": "ask"}, "read"
    m = re.match(r"(?:open|show) (?:the )?chat (?:with|of) (.+)", task, re.I)
    if m:
        return {"do": "chat", "op": "open", "name": m.group(1).strip()}, "chat"
    m = re.match(r"(?:click|tap|press|select)(?: on)?(?: the)? (.+?)(?: button| link)?$", task, re.I)
    if m and IN_APP.search(text):
        return {"do": "click", "name": m.group(1).strip()}, "click"
    log.info("planner: dropped screen task %r (not one of the skills)", task)
    return None, ""


SEND_WORDS = re.compile(r"\b(?:send|message|msg|reply|text|tell|write|bhejo|bhej do|moklo|bolo)\b", re.I)


def _chat_from_words(text: str) -> dict | None:
    """The chat step the built-in phrasings find in the request itself ("send hi to riya", "message I'm late")."""
    from . import _keep_case, matcher
    for name, args in _keep_case(matcher.match(text), text) or []:
        if name == "chat" and args.get("op") in ("open", "send"):
            return {"do": "chat", "op": args["op"], "name": args.get("name", ""), "text": args.get("text", "")}
    return None


def _grounded_chat(s: dict, text: str) -> dict | None:
    """A chat step whose name and message come from the request: a message the person didn't say is never sent
    (the words are taken from the request, not from the model)."""
    op = str(s.get("op") or "open").lower()
    op = "send" if op in ("send", "message", "reply", "write") else "open"
    name = str(s.get("name") or "").strip()
    if name and not _grounded_words(name, text):
        name = ""
    if op == "open":
        if not name:
            log.info("planner: dropped chat (no name in the request)")
            return None
        return {"do": "chat", "op": "open", "name": name}
    parsed = _chat_from_words(text)
    if parsed and parsed["op"] == "send":
        return parsed
    if not SEND_WORDS.search(text):                       # "Post the video" (pause, misheard) is no message
        log.info("planner: dropped chat send (no send, message or reply in the request)")
        return None
    msg = str(s.get("text") or "").strip()
    if not msg or _grounded_words(msg, text) != msg:
        log.info("planner: dropped chat send (the message isn't in the request)")
        return None
    return {"do": "chat", "op": "send", "name": name, "text": msg}


def review(text: str, steps: list[dict], context: str = "", front: str = "") -> tuple[list[dict], str]:
    """Puts the small model's usual mistakes right (see the top of this file). Returns the steps to run and,
    when something has to be asked instead, the question."""
    """context: the requests just before ("in Amazon" after "search badminton shoes"); front: the site in front."""
    out: list[dict] = []
    message = bool(MESSAGE.search(text)) and not NOT_MESSAGE.search(text)
    said = f"{text} {context}"
    from .results import kind_of, ordinal
    for s in steps:
        do = str(s.get("do") or "").lower()
        if do in OLD_KINDS:
            s, do = {**s, **OLD_KINDS[do]}, OLD_KINDS[do]["do"]
        if do == "screen":                                  # the old free-form screen task: only what maps to a skill
            s, do = _from_screen_task(s, text, message)
            if s is None:
                continue
        if do not in DO:
            continue
        s = {**s, "do": do}
        op = str(s.get("op") or "").lower().replace("maximise", "maximize").replace("minimise", "minimize")
        if "op" in s:
            s["op"] = op
        if do == "open" and CLOSE_WORDS.search(text) and not OPEN_WORDS.search(text):
            s["do"] = do = "close"                          # "close the folder" planned as "open the folder"
        if do == "type" and message:
            continue                                        # the message goes into the chat by a screen task
        if do in ("type", "keys") and not asked_for(do, text):
            log.info("planner: dropped %s (not asked for)", do)
            continue
        if do == "power" and not asked_for(op, text):
            log.info("planner: dropped power %s (not asked for)", op)
            continue
        if do in ("close", "close_tab") or (do == "window" and op == "close"):
            if not asked_for("close", text):
                log.info("planner: dropped %s (not asked for)", do)
                continue
        if do in ("volume", "media") and op in ("mute", "unmute") and asked_for("mic", text):
            s["target"] = "microphone"
        if do == "volume" and op not in ("mute", "unmute") and not SOUND.search(text):
            if LIGHT.search(text):
                s["do"] = do = "brightness"                 # the model picked the wrong one of the two
            else:
                log.info("planner: dropped volume (the request isn't about sound)")
                continue
        if do == "brightness" and not LIGHT.search(text):
            log.info("planner: dropped brightness (the request isn't about the screen)")
            continue
        if do == "media" and op in MEDIA_WORDS and not MEDIA_WORDS[op].search(text):
            log.info("planner: dropped media %s (not asked for)", op)
            continue
        if do == "window" and op.replace(" ", "_") in WINDOW_WORDS and not WINDOW_WORDS[op.replace(" ", "_")].search(text):
            log.info("planner: dropped window %s (not asked for)", op)
            continue
        if do in ("search", "new_tab", "new_window"):
            key = "query" if do == "search" else "name"
            q = str(s.get(key) or s.get("query") or s.get("name") or s.get("text") or "")
            # a new tab or window takes words from THIS request only (it opened "Crucible - File Explorer" in a
            # tab for "let's start the launch video", from the request before)
            grounded = _grounded_words(q, said if do == "search" else text)
            if q and grounded != q:
                log.info("planner: search %r -> %r (words the person didn't say)", q, grounded)
                if not grounded:
                    continue
                s[key] = grounded
        if do == "search":
            site = str(s.get("site") or "").strip().lower()
            base = re.sub(r"^(?:www\.)?|\.(?:com|in|org|net|co\.in|co\.uk|tv)$", "", site).strip()   # "Amazon.in"
            if not base or (base not in said.lower() and base != front):
                s["site"] = front or "google"               # a site nobody named (it searched YouTube on Amazon)
            else:
                s["site"] = base
            q = re.sub(r"[^a-z0-9]", "", str(s.get("query") or "").lower())
            if q and q == re.sub(r"[^a-z0-9]", "", str(s.get("site") or "").lower()) and re.search(r"\bopen\b", text, re.I):
                s = {"do": "open", "name": str(s.get("query"))}   # "open Flipkart" became "search Flipkart on Flipkart"
                do = "open"
        if do == "open_result":
            asked_result = RESULT_WORDS.search(text) or (PLAY.search(text) and any(x.get("do") == "search" for x in out))
            if not asked_result:
                log.info("planner: dropped open_result (no result was asked for)")
                continue
            s["n"] = ordinal(text) if ORDINAL.search(text) else 1
            k = kind_of(re.sub(r"\b(?:not|no|don'?t)\b(?: (?:a|an|the|any))? [a-z]+", " ", text))
            s["kind"] = k or ("video" if PLAY.search(text) else None)
        if do == "back" and not re.search(r"\bback\b|previous page|pichhe|peeche|paachu|pachhu", text, re.I):
            log.info("planner: dropped back (not asked)")
            continue
        if do == "click":
            target = str(s.get("name") or s.get("text") or "").strip()
            if not target or not _grounded_words(target, said):
                log.info("planner: dropped click %r (not named in the request)", target)
                continue
            s["name"] = _grounded_words(target, said)
        if do == "chat":
            s = _grounded_chat(s, text)
            if s is None:
                continue
        if do == "read":
            op = str(s.get("op") or "").lower()
            s["op"] = op if op in ("describe", "read", "summary", "explain", "copy", "ask") else "describe"
            if s["op"] == "ask" and not ABOUT_SCREEN.search(text):
                s["op"] = "describe"
        if do == "timer":
            secs = seconds_in(text, int(s.get("seconds") or 0) if str(s.get("seconds") or "").isdigit() else 0)
            if not secs:
                return [], "For how long?"
            s["seconds"] = secs
        if do == "wait":
            s["seconds"] = max(1, min(60, int(s.get("seconds") or 0) or 1))
        if do == "open" and any(x["do"] == "switch" and _same_target(x, s) for x in out):
            continue                                        # switched to it already: opening it again makes a second one
        if s in out and do != "keys":
            continue                                        # the same step twice ("All back": 20 switches to one tab)
        if do in ("volume", "brightness") and any(x["do"] == do for x in out):
            continue                                        # "Dimmer. Brightness 50%": one change is enough
        out.append(s)
    if message and not any(s["do"] == "chat" for s in out):
        parsed = _chat_from_words(text)                     # the switch was planned, the sending wasn't
        if parsed:
            out.append(parsed)
    if any(s["do"] == "chat" for s in out):                 # the chat step goes to the app itself
        out = [s for s in out if s["do"] not in ("switch", "open", "type")]
    if message:                                             # one step does the sending: the first one
        first = next((i for i, s in enumerate(out) if s["do"] == "chat"), None)
        out = [s for i, s in enumerate(out) if s["do"] != "chat" or i == first]
    # Getting to the app comes before working in it (it once typed and clicked first, then switched).
    first_screen = next((i for i, s in enumerate(out) if s["do"] in ("click", "open_result")), None)
    if first_screen is not None:
        later = [s for s in out[first_screen:] if s["do"] in ("switch", "open")]
        if later:
            rest = [s for s in out[first_screen:] if s["do"] not in ("switch", "open")]
            out = out[:first_screen] + later[:1] + rest
    actions = [s for s in out if s["do"] != "say"]
    planned = any(str(s.get("do") or "").lower() not in ("say", "") for s in steps)
    if actions or planned:
        # Talk next to actions only repeats (or invents) them; and when every action it planned was dropped, its
        # "Done." is about nothing. A question back is kept.
        out = [s for s in out if s["do"] != "say" or str(s.get("text") or "").rstrip().endswith("?")]
    return out[:6], ""


class Planner:
    """Runs inside the Assistant (self.a)."""

    def __init__(self, assistant):
        self.a = assistant
        self._text = ""

    async def _world(self, request: str = "") -> tuple[str, dict]:
        a = self.a
        places: list[dict] = []
        playing = ""
        if a.desk is not None:
            try:
                places = await asyncio.wait_for(a.desk.places(), 2.5)
            except Exception as e:  # noqa: BLE001
                log.info("planner: no window list: %s", type(e).__name__ if not str(e) else e)
            try:
                playing = await asyncio.wait_for(a.desk.playing_title(), 2)
            except Exception:  # noqa: BLE001
                playing = ""
        from .tools import APPS
        apps = [x["name"] for x in APPS][:30]
        buttons = [t.get("label", "") for t in a.tools.buttons() if t.get("label")][:16]
        folders = ["Desktop", "Downloads", "Documents", "Pictures", "Music", "Videos", "This PC"]
        front = (a.tools.ctx or {}).get("hwnd")
        return world_text(places, front, playing, apps, folders, buttons, request)

    async def plan(self, text: str, note: str = "") -> tuple[dict, dict]:
        world, refs = await self._world(text)
        now = time.monotonic()
        recent = [f"\u201C{said}\u201D -> {reply[:80]}" for at, said, reply in self.a.recent[-2:] if now - at < 120]
        prompt = (f"{world}\n"
                  + (("Just before (only if this request follows on from it): " + " | ".join(recent) + "\n") if recent else "")
                  + f"\nThe user said: \u201C{text}\u201D"
                  + (f"\n(A built-in command found nothing: {note})" if note else "") + "\nJSON:")
        t0 = time.perf_counter()
        plan = await self.a.brain.ask(SYSTEM, prompt, None, SCHEMA, max_tokens=200)
        log.info("Plan for %r in %.1fs: %s", text[:80], time.perf_counter() - t0, plan)
        return plan if isinstance(plan, dict) else {}, refs

    async def run(self, text: str, who: str = "", note: str = "") -> dict:
        a = self.a
        self._text = text
        a.events({"t": "step", "text": "Thinking"})
        try:
            plan, refs = await self.plan(text, note)
        except Exception as e:  # noqa: BLE001 - AiUnavailable and friends
            return {"ok": False, "say": f"I couldn't work that out: {e}", "acts": [], "by": "ai"}
        raw = [s for s in (plan.get("steps") or []) if isinstance(s, dict)][:8]
        said = _tidy(str(plan.get("say") or ""))
        now = time.monotonic()
        context = " ".join(earlier for at, earlier, _ in a.recent[-2:] if now - at < 120)
        steps, question = review(text, raw, context, (a.tools.front_site() if getattr(a, "tools", None) else "") or "")
        if question:
            return {"ok": True, "say": question, "acts": [], "by": "ai"}
        if raw and not steps:
            # Everything it planned was dropped (not asked for, or done by another kind of step): its own
            # sentence ("Fullscreen mode is being activated") would now be untrue.
            log.info("planner: nothing left of %s for %r", raw, text[:80])
            return {"ok": False, "say": "I'm not sure what to do there. Could you say it another way?", "acts": [],
                    "by": "ai"}
        if all(s["do"] == "say" for s in steps):
            talk = " ".join(_tidy(str(s.get("text") or "")) for s in steps).strip() or said
            if not talk or _parrots(text, [talk]) or CLAIM.search(talk):
                return await self._chat(text)               # "hello, how are you?" given back as its own answer
            return {"ok": True, "say": talk, "acts": [], "by": "ai"}
        if who:                                             # a phone: nothing that drives this PC's screen
            if any(s["do"] in ("click", "chat", "type", "keys", "open_result") for s in steps):
                return {"ok": False, "say": "Doing things inside apps only works from the PC itself.", "acts": [],
                        "by": "ai"}
        closing = [st for st in steps if st["do"] in ("close", "close_tab") or (st["do"] == "window" and st.get("op") == "close")]
        if len(closing) >= 3:                               # "close everything except Chrome": ask first
            names = [resolve(st, refs) for st in closing]
            from .screen import _short_name
            listed = ", ".join(_short_name(n) for n in names if n)[:120]
            return {**a._ask_first(f"Close {len(closing)} windows ({listed})?" if listed else f"Close {len(closing)} windows?",
                                   Plan("", special="plan_steps", data={"steps": steps, "refs": refs, "said": said})),
                    "by": "ai"}
        return await self.execute(steps, refs, who, said)

    async def execute(self, steps: list[dict], refs: dict, who: str = "", said: str = "") -> dict:
        """Runs the reviewed steps in order; the answer says what actually happened."""
        a = self.a
        says, did, acts, failed, extra = [], [], [], [], {}
        gen = a._gen
        for step in steps:
            if a._gen != gen:                                       # "stop", Esc Esc, or a new request
                return {"ok": True, "say": "Stopped.", "did": did, "acts": acts, "by": "ai"}
            try:
                r = await self._step(step, refs, who)
            except Exception as e:  # noqa: BLE001
                log.exception("plan step %s", step)
                r = {"ok": False, "say": f"That step failed: {_why(e)}"}
            if r.get("confirm"):                                    # something to OK first: ask, stop here
                return {**r, "acts": acts + r.get("acts", []), "by": "ai"}
            acts.extend(r.get("acts", []))
            did.extend(r.get("did", []))
            extra.update({k: v for k, v in r.items() if k in ("card", "timer", "copy") and v})
            if r.get("ok") is False:
                failed.append(r.get("say") or "a step didn't work")
                break                                               # later steps depended on this one
            if r.get("say"):
                says.append(r["say"])
            if step["do"] != "wait":
                await asyncio.sleep(0.2)
        # The answer says what actually happened (the plan's own sentence was written before anything ran).
        if failed:
            done = [s for s in says if s][:2]
            final = " ".join([*done, failed[0]])
        else:
            final = " ".join(dict.fromkeys(s for s in says if s)) or said or "Done."
        return {"ok": not failed, "say": final[:400], "did": did, "acts": acts, "by": "ai", **extra}

    async def _chat(self, text: str) -> dict:
        a = self.a
        msgs = [{"role": "system", "content": "You are DeskMat, a friendly assistant on the person's Windows PC. Reply "
                 "in one or two short, natural sentences. Don't repeat their words back. Never say you did something "
                 "on the PC, and never make up facts like the weather, news or prices."},
                *[m for _, said, reply in getattr(a, "recent", [])[-2:]
                  for m in ({"role": "user", "content": said}, {"role": "assistant", "content": reply})],
                {"role": "user", "content": text}]
        try:
            reply = _tidy(await a.brain.chat(msgs, None, 100))
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "say": f"I couldn't answer that: {e}", "acts": [], "by": "ai"}
        if not reply or _parrots(text, [reply]):
            reply = "I'm here. What should I do?"
        return {"ok": True, "say": reply[:300], "acts": [], "by": "ai"}

    async def _step(self, s: dict, refs: dict, who: str) -> dict:
        a, t = self.a, self.a.tools
        do = s["do"]
        a.events({"t": "step", "text": _label(s)})
        if do == "say":
            return {"ok": True, "say": _tidy(str(s.get("text") or ""))}
        if do == "open":
            return await a._carry_out([t.t_open({"name": s.get("name") or s.get("text") or s.get("query") or ""})], who)
        if do == "switch":
            item = resolve(s, refs)
            if not item:
                return await a._go_to(str(s.get("name") or s.get("ref") or ""))
            return await self._bring(item)
        if do == "close":
            item = resolve(s, refs)
            if item and not _named_in(self._text, item):
                # the request doesn't name what the model chose ("close Antiquity" -> it chose Chrome): ask first
                from .screen import _short_name, _window_like
                wins = [r for r in refs.values() if r["kind"] == "window"]
                said = re.sub(r"^.*?\b(?:close|quit|exit|kill|shut)\b\s*", "", self._text, flags=re.I)
                w, how = _window_like(said, wins) if said else (None, 0.0)
                pick = w if w is not None and how >= 0.6 else item
                return a._ask_first(f"Close {_short_name(pick)}?",
                                    Plan("", special="close_hwnd", data={"hwnd": pick["hwnd"], "name": _short_name(pick)}))
            if item and item["kind"] == "window":
                return await self._close(item)
            if item and item["kind"] == "tab":
                await self._bring(item)
                return await a._carry_out([t.t_press_keys({"keys": ["ctrl", "w"]})], who)
            name = str(s.get("name") or "").strip()
            if not name:
                return {"ok": False, "say": "Which one should I close?"}
            return await a._special(t.t_close({"name": name}), who)
        if do == "new_tab":
            return await a._new_tab(str(s.get("name") or s.get("query") or s.get("text") or ""))
        if do == "new_window":
            return await a._new_window(str(s.get("name") or s.get("query") or s.get("text") or ""))
        if do == "search":
            return await a._carry_out([t.t_search({"query": s.get("query") or s.get("text") or s.get("name") or "",
                                                   "site": s.get("site") or "google"})], who)
        if do == "open_result":
            return await a._open_result(int(s.get("n") or 1), s.get("kind") or None, wait=True)
        if do == "back":
            return await a._carry_out([t.t_press_keys({"keys": ["alt", "left"]})], who)
        if do == "click":
            return await a._click(str(s.get("name") or ""))
        if do == "chat":
            return await a._chat(s.get("op") or "open", str(s.get("name") or ""), str(s.get("text") or ""), "")
        if do == "media":
            op = {"previous": "prev", "back": "prev", "resume": "play", "stop": "pause", "skip": "next",
                  "unpause": "play"}.get(str(s.get("op") or "play_pause").lower(), str(s.get("op") or "play_pause").lower())
            if op in ("mute", "unmute"):
                return await a._carry_out([t.t_mute({"target": s.get("target") or "speakers", "state": op})], who)
            return await a._carry_out([t.t_media({"op": op})], who)
        if do in ("volume", "brightness"):
            op = str(s.get("op") or "").lower()
            if do == "volume" and op in ("mute", "unmute"):
                return await a._carry_out([t.t_mute({"target": s.get("target") or "speakers", "state": op})], who)
            args = {"level": s["level"]} if isinstance(s.get("level"), (int, float)) else {"direction": "down" if op == "down" else "up"}
            fn = t.t_set_volume if do == "volume" else t.t_set_brightness
            return await a._carry_out([fn(args)], who)
        if do == "window":
            return await self._window(s, refs, who)
        if do == "close_tab":
            item = resolve(s, refs)
            if item:
                await self._bring(item)
            return await a._carry_out([t.t_press_keys({"keys": ["ctrl", "w"]})], who)
        if do == "keys":
            return await a._carry_out([t.t_press_keys({"keys": s.get("keys") or s.get("text") or ""})], who)
        if do == "type":
            return await a._carry_out([t.t_type_text({"text": s.get("text") or "", "enter": bool(s.get("enter"))})], who)
        if do == "read" and str(s.get("op") or "").lower() == "ask":
            if a.eyes is not None and a.vision and await a.eyes.ready():
                return await a.screen_agent.look(self._text or "What is on the screen?")
            return await a._special(Plan("", special="screen", data={"mode": "explain"}), who)
        if do == "read":
            op = str(s.get("op") or "summary").lower()
            return await a._special(Plan("", special="screen", data={"mode": op if op in ("read", "summary", "explain", "copy", "describe") else "describe"}), who)
        if do == "timer":
            secs = int(s.get("seconds") or 0)
            if secs <= 0:
                return {"ok": False, "say": "For how long?"}
            return await a._special(Plan("", special="timer_set", data={"seconds": max(1, min(86400, secs)),
                                                                        "label": str(s.get("text") or "Timer")[:60]}), who)
        if do == "cancel_timer":
            return await a._special(Plan("", special="timer_cancel", data={"label": ""}), who)
        if do == "wait":
            await asyncio.sleep(s["seconds"])
            return {"ok": True, "say": ""}
        if do == "power":
            return await a._carry_out([t.t_pc_power({"op": s.get("op") or "lock"})], who)
        return {"ok": False, "say": f"I can't do \u201C{do}\u201D."}

    async def _bring(self, item: dict) -> dict:
        a = self.a
        ok = await a.desk.go(item) if a.desk else False
        a.tools.ctx = {"app": item.get("app"), "title": item.get("name"), "hwnd": item.get("hwnd"), "exe": item.get("exe", "")}
        from .screen import _short_name
        name = _short_name(item)
        return {"ok": bool(ok), "say": f"Here's {name}." if ok else f"I couldn't bring {name} to the front.",
                "did": ["Switched."] if ok else [], "acts": [{"icon": "window", "text": name, "ok": bool(ok)}]}

    async def _close(self, item: dict) -> dict:
        from .screen import _short_name
        await self.a.desk.close(item["hwnd"])
        name = _short_name(item)
        return {"ok": True, "say": f"Closed {name}.", "did": ["Closed."], "acts": [{"icon": "window", "text": name, "ok": True}]}

    async def _window(self, s: dict, refs: dict, who: str) -> dict:
        a, t = self.a, self.a.tools
        op = str(s.get("op") or "focus").lower().replace(" ", "_")
        op = {"maximise": "maximize", "minimise": "minimize", "full_screen": "fullscreen", "front": "focus",
              "bring": "focus", "show": "focus", "exit_full_screen": "exit_fullscreen", "unfullscreen": "exit_fullscreen",
              "leave_fullscreen": "exit_fullscreen"}.get(op, op)
        item = resolve(s, refs)
        if item:
            if op == "close":
                if not _named_in(self._text, item):
                    from .screen import _short_name
                    return a._ask_first(f"Close {_short_name(item)}?", Plan("", special="close_hwnd",
                                        data={"hwnd": item["hwnd"], "name": _short_name(item)}))
                return await self._close(item)
            await self._bring(item)
            await asyncio.sleep(0.15)
        if op == "focus":
            return {"ok": bool(item), "say": "" if item else "Which window?", "acts": []}
        if op == "fullscreen":
            return await a._carry_out([t.t_fullscreen({})], who)
        if op == "exit_fullscreen":
            return await a._carry_out([Plan("Left full screen.", [{"type": "hotkey", "keys": ["esc"]}])], who)
        if op == "restore":
            return await a._carry_out([Plan("Restored.", [{"type": "window", "op": "restore"}])], who)
        return await a._carry_out([t.t_pc_window({"op": op})], who)


def _parrots(heard: str, said: list[str]) -> bool:
    """The answer is (nearly) the request itself, or there's no answer at all."""
    import difflib
    said = [x for x in said if x and x.strip() and x != "None"]
    if not said:
        return True
    h = re.sub(r"\W+", " ", heard.lower()).strip()
    return any(difflib.SequenceMatcher(None, h, re.sub(r"\W+", " ", x.lower()).strip()).ratio() > 0.9 for x in said)


def _tidy(text: str) -> str:
    """One or two short sentences, without the model's thinking, markdown, or the request quoted back at length."""
    t = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    t = re.sub(r"[*_`#]", "", t).strip()
    t = re.sub(r"(\b\w+\b)(?:[\s,]+\1\b){2,}", r"\1", t, flags=re.I)          # "Churi Churi Churi ..." -> "Churi"
    t = re.sub(r"\s*[\u2018'\"\u201C][^'\"\u2019\u201D]{40,}[\u2019'\"\u201D]", " that", t)   # long quotes of the request
    parts = re.split(r"(?<=[.!?])\s+", t)
    out = " ".join(parts[:2]).strip()
    return out[:220]


def _why(e: Exception) -> str:
    return str(e) or type(e).__name__


def _label(s: dict) -> str:
    do = s.get("do")
    what = s.get("name") or s.get("query") or s.get("task") or s.get("text") or s.get("op") or ""
    word = {"open": "Opening", "switch": "Switching", "close": "Closing", "new_tab": "New tab", "search": "Searching",
            "new_window": "New window", "open_result": "Opening the result", "back": "Back", "click": "Clicking", "chat": "Chat", "media": "Media", "volume": "Volume", "brightness": "Brightness", "window": "Window",
            "close_tab": "Closing tab", "keys": "Pressing keys", "type": "Typing", "screen": "Working in the app",
            "read": "Reading the screen", "timer": "Timer", "cancel_timer": "Timer", "wait": "Waiting", "power": "PC",
            "say": "Answering"}.get(do, "Working")
    return f"{word} {str(what)[:40]}".strip() if do not in ("switch", "say", "wait") else word


__all__ = ["Planner", "world_text", "SCHEMA", "SYSTEM", "review", "resolve"]
