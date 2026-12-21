"""Everyday commands, understood without any AI: instant, offline, free.

match("set volume to 30") -> [("set_volume", {"level": 30})]. "and" / "then" join several:
"pause and lock the pc" -> two calls. Anything it doesn't recognise returns None and goes to the AI.
"""
from __future__ import annotations

import difflib
import re

_FILLER = re.compile(r"^(?:hey |hi |ok |okay )?(?:(?:desk ?mat|buddy)[, ]*)?(?:please |can you |could you |would you |"
                     r"i want to |i want you to |just )*", re.I)
_NUM_WORDS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "twenty": 20, "thirty": 30,
              "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
              "half": 50, "full": 100, "max": 100, "maximum": 100}
_UP = r"(?:up|higher|louder|more|increase|raise|brighter)"
_DOWN = r"(?:down|lower|quieter|softer|less|decrease|reduce|dimmer|darker|dim)"


def _n(s: str | None) -> int | None:
    if s is None:
        return None
    s = s.strip().lower()
    if s.isdigit():
        return int(s)
    return _NUM_WORDS.get(s)


NUM = r"(\d{1,3}|zero|one|two|three|four|five|ten|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|half|full|max|maximum)"

# (pattern, builder) — the first pattern that matches the whole command wins.
_RULES: list[tuple[re.Pattern, callable]] = []


# Rules that take the whole sentence ("and" included) before it is split into parts.
_WHOLE: list[tuple[re.Pattern, callable]] = []


def whole(pattern: str):
    def deco(fn):
        _WHOLE.append((re.compile(r"^(?:" + pattern + r")$", re.I), fn))
        return fn
    return deco


def rule(pattern: str):
    def deco(fn):
        _RULES.append((re.compile(r"^(?:" + pattern + r")$", re.I), fn))
        return fn
    return deco


# ---- volume -------------------------------------------------------------------------------------
@rule(r"(?:set |turn |put |keep |make |change |bring |get )?(?:the )?(?:volume|sound)(?: level)? (?:to |at |on )?" + NUM + r"(?: ?%| percent)?")
def _vol_set(m):
    return [("set_volume", {"level": _n(m.group(1))})]


@rule(NUM + r"(?: ?%| percent)? volume")
def _vol_set2(m):
    return [("set_volume", {"level": _n(m.group(1))})]


@rule(r"(?:turn |make )?(?:the )?(?:volume|sound|it|music) (?:a bit |a little )?" + _UP + r"(?: a bit| a little)?|louder|volume " + _UP)
def _vol_up(m):
    return [("set_volume", {"direction": "up"})]


@rule(r"(?:turn |make )?(?:the )?(?:volume|sound|it|music) (?:a bit |a little )?" + _DOWN + r"(?: a bit| a little)?|quieter|softer|volume " + _DOWN)
def _vol_down(m):
    return [("set_volume", {"direction": "down"})]


@rule(r"(?:turn |make )?" + _UP + r" (?:the )?(?:volume|sound|music)(?: a bit| a little)?")
def _vol_up2(m):
    return [("set_volume", {"direction": "up"})]


@rule(r"(?:turn |make )?" + _DOWN + r" (?:the )?(?:volume|sound|music)(?: a bit| a little)?")
def _vol_down2(m):
    return [("set_volume", {"direction": "down"})]


@rule(r"(un)?mute(?: the)?(?: sound| speakers?| pc| volume| audio)?")
def _mute(m):
    return [("mute", {"target": "speakers", "state": "unmute" if m.group(1) else "mute"})]


@rule(r"(un)?mute (?:the |my )?(?:mic|microphone)|(?:mic|microphone) (on|off)|turn (on|off) (?:the |my )?(?:mic|microphone)")
def _mic(m):
    on = m.group(1) or m.group(2) == "on" or m.group(3) == "on"
    return [("mute", {"target": "microphone", "state": "unmute" if on else "mute"})]


# ---- screen and keyboard ------------------------------------------------------------------------
@rule(r"(?:set |turn |put |keep |make |change |bring |get )?(?:the )?(?:screen )?brightness (?:to |at |on )?" + NUM + r"(?: ?%| percent)?")
def _bright_set(m):
    return [("set_brightness", {"level": _n(m.group(1))})]


@rule(r"(?:turn |make )?(?:the )?(?:screen )?brightness (?:a bit |a little )?" + _UP + r"(?: a bit| a little)?|"
      r"(?:make )?(?:the )?screen brighter|brighter|increase (?:the )?brightness")
def _bright_up(m):
    return [("set_brightness", {"direction": "up"})]


@rule(r"(?:turn |make )?(?:the )?(?:screen )?brightness (?:a bit |a little )?" + _DOWN + r"(?: a bit| a little)?|"
      r"(?:make )?(?:the )?screen (?:dimmer|darker)|dimmer|darker|(?:reduce|lower|decrease) (?:the )?brightness|"
      r"dim (?:the |my )?(?:screen|display|brightness|monitor)(?: a bit| a little| down)?")
def _bright_down(m):
    return [("set_brightness", {"direction": "down"})]


KBD = r"(?:the )?keyboard(?: back)? ?(?:light|lights|backlight|lighting|brightness)"


@rule(r"(?:set |turn |put )?" + KBD + r" (?:to |at |on )?(?:level |brightness )?([0-3])|(?:set |turn )?" + KBD + r" (?:to )?(max|maximum|full)")
def _kbd_set(m):
    return [("keyboard_light", {"level": int(m.group(1)) if m.group(1) else 3})]


@rule(r"turn (on|off) " + KBD + r"|" + KBD + r" (on|off)")
def _kbd_onoff(m):
    on = (m.group(1) or m.group(2)) == "on"
    return [("keyboard_light", {"level": 2 if on else 0})]


@rule(r"(?:turn |make )?" + KBD + r" " + _UP + "|" + r"(?:increase|raise) " + KBD)
def _kbd_up(m):
    return [("keyboard_light", {"direction": "up"})]


@rule(r"(?:turn |make )?" + KBD + r" " + _DOWN + "|" + r"(?:reduce|lower|decrease|dim) " + KBD)
def _kbd_down(m):
    return [("keyboard_light", {"direction": "down"})]


@rule(r"(?:turn |make )?" + _UP + r" (?:the )?(?:screen )?brightness")
def _bri_up2(m):
    return [("set_brightness", {"direction": "up"})]


@rule(r"(?:turn |make )?" + _DOWN + r" (?:the )?(?:screen )?brightness")
def _bri_down2(m):
    return [("set_brightness", {"direction": "down"})]


@rule(r"(?:turn|dim|bring) everything (?:down|off|low)|everything (?:down|off)|(?:make it )?dark and quiet")
def _all_down(m):
    off = "off" in m.group(0)
    return [("set_volume", {"level": 0 if off else 10}), ("set_brightness", {"level": 0 if off else 10}),
            ("keyboard_light", {"level": 0})]


# ---- media --------------------------------------------------------------------------------------
@rule(r"(?:play |go (?:back )?to |go on to |move to )?(?:the )?next(?: song| track| one| video)?|skip(?: (?:this )?(?:song|track|video))?")
def _next(m):
    return [("media", {"op": "next"})]


@rule(r"(?:play )?(?:the )?previous(?: song| track| one| video)?|go back a (?:song|track|video)|last song|"
      r"(?:go back to |play )?the (?:song|track|video|one) before(?: this(?: one)?)?|go back(?: to the previous)?(?: song| track| video)")
def _prev(m):
    return [("media", {"op": "prev"})]


@rule(r"(pause|play|resume|stop|unpause|play ?pause|toggle)(?: (?:the )?(?:music|song|video|track|it|playback|spotify|youtube|media))?")
def _playpause(m):
    return [("media", {"op": _media_op(m.group(1))})]


def _media_op(word: str) -> str:
    w = word.lower().replace(" ", "")
    if w in ("pause", "stop"):
        return "pause"
    if w in ("play", "resume", "unpause", "continue", "start", "restart"):
        return "play"
    return "play_pause"


@rule(r"what(?:'s| is) (?:playing|this song|the song|on)|which song is (?:this|playing)|what song is (?:this|playing)")
def _np(m):
    return [("now_playing", {})]


# ---- the PC -------------------------------------------------------------------------------------
@rule(r"lock(?: (?:the|my))?(?: pc| computer| laptop| screen| windows)?")
def _lock(m):
    return [("pc_power", {"op": "lock"})]


@rule(r"(?:put )?(?:the |my )?(?:pc|computer|laptop) to sleep|sleep(?: (?:the |my )?(?:pc|computer|laptop))?|go to sleep")
def _sleep(m):
    return [("pc_power", {"op": "sleep"})]


@rule(r"(?:turn off|switch off) (?:the )?(?:screen|display|monitor)|(?:screen|display|monitor) off")
def _screen_off(m):
    return [("pc_power", {"op": "display_off"})]


@rule(r"(shut ?down|turn off|power off|restart|reboot)(?: (?:the |my )?(?:pc|computer|laptop))?(?: in " + NUM + r" ?(?:minutes?|mins?))?")
def _power(m):
    op = "restart" if m.group(1).lower() in ("restart", "reboot") else "shutdown"
    return [("pc_power", {"op": op, "delay_minutes": _n(m.group(2)) or 0})]


@rule(r"(?:cancel|stop|abort) (?:the )?(?:shut ?down|restart|reboot)|don't (?:shut ?down|restart)")
def _cancel(m):
    return [("pc_power", {"op": "cancel_shutdown"})]


@rule(r"(?:take a |take |grab a )?(?:screenshot|screen shot|snip|snipping tool)")
def _snip(m):
    return [("pc_tool", {"op": "screenshot"})]


@rule(r"(?:open |show |start )?(?:the )?task ?manager")
def _taskmgr(m):
    return [("pc_tool", {"op": "task_manager"})]


@rule(r"(?:show (?:me )?(?:the )?desktop|minimi[sz]e (?:everything|all(?: (?:the )?windows)?)|go to (?:the )?desktop|"
      r"(?:get rid of|hide|clear) (?:all )?(?:of )?(?:these|the|my|all) windows|hide everything|clear (?:the |my )?screen)")
def _desktop(m):
    return [("pc_tool", {"op": "show_desktop"})]


@rule(r"(?:how(?:'s| is) (?:the |my )?(?:pc|computer|laptop)(?: doing)?|pc status|system status|"
      r"how (?:hot|busy) is (?:the |my )?(?:pc|computer|laptop|cpu|gpu)|cpu (?:usage|temp(?:erature)?)|gpu (?:usage|temp(?:erature)?))")
def _status(m):
    return [("pc_status", {})]


@rule(r"(?:list|show|what are) (?:me )?(?:my |the )?buttons|what buttons (?:do i have|are there)|which buttons (?:do i have|are there)")
def _buttons(m):
    return [("list_buttons", {})]


# ---- typing, keys, opening, buttons --------------------------------------------------------------
@rule(r"type (.+?)( and (?:press )?enter)?")
def _type(m):
    return [("type_text", {"text": m.group(1).strip().strip('"\u201c\u201d'), "enter": bool(m.group(2))})]


@rule(r"press ((?:ctrl|control|alt|shift|win|windows)(?: ?\+ ?| )[a-z0-9]+(?:(?: ?\+ ?| )[a-z0-9]+)*)")
def _keys(m):
    return [("press_keys", {"keys": m.group(1)})]


@rule(r"(?:press|run|tap|click) (?:the |my )?(.+?)(?: button)?")
def _press(m):
    return [("press_button", {"name": m.group(1)})]


@rule(r"(?:play|put on|search(?: for)?|find|look up|look for|watch|listen to) (.+?) (?:on|in|from|using) (?:the )?(youtube music|yt music|youtube|spotify|google maps|maps|google images|images|amazon|flipkart|wikipedia|github|stack overflow|reddit|linkedin|netflix|chatgpt|bing|google)(?: app| website| site)?")
def _search_on(m):
    return [("search", {"query": m.group(1), "site": m.group(2)})]


@rule(r"(?:search|google|look up)(?: for)? (.+)")
def _search(m):
    q = re.sub(r"\s+(?:in|on|using) (?:the |my )?(?:chrome|google chrome|browser|edge|firefox)$", "", m.group(1))
    if q != m.group(1):
        return [("search", {"query": q, "site": "google"})]
    if m.group(0).startswith("google"):
        return [("search", {"query": m.group(1), "site": "google"})]
    return [("search", {"query": m.group(1)})]          # no site said: the site in front (Amazon, YouTube...), else Google


@rule(r"(?:(?:hey|hi|ok|okay) )?desk ?mat|(?:(?:he+y+|hi+|hello|yo) )?buddy|(?:hi|hello|hey|hii+|yo|good (?:morning|afternoon|evening))(?: there)?|thanks?(?: you)?|thank you|ok|okay|cool|"
      r"(?:(?:hi|hello|hey) )?how (?:are|r) (?:you|u)(?: doing)?(?: today)?(?: buddy| bro| deskmat| desk mat)?")
def _hello(m):
    return [("chat", {"text": m.group(0)})]


@rule(r"(?:open|launch|start|go to|show me|bring up|switch to) (?:the |my )?(.+?)(?: app| website| site)?")
def _open(m):
    return [("open", {"name": m.group(1)})]


# Words commands are made of; a mistyped one ("volumnnn", "opwn", "brigtness") is put right before matching.
VOCAB = ("open", "launch", "start", "close", "volume", "sound", "louder", "quieter", "mute", "unmute", "brightness",
         "brighter", "dimmer", "keyboard", "light", "backlight", "pause", "play", "resume", "next", "previous",
         "skip", "song", "track", "music", "lock", "sleep", "shutdown", "restart", "reboot", "cancel", "screenshot",
         "screen", "display", "monitor", "desktop", "minimise", "minimize", "task", "manager", "buttons", "button",
         "press", "turn", "increase", "decrease", "reduce", "raise", "lower", "folder", "percent", "computer",
         "laptop", "microphone", "playing", "status", "show", "switch")
_SHORT_OK = ("open", "play", "mute")     # short words are only fixed to these (so "look" never becomes "lock")


def _fix(word: str) -> str:
    w = re.sub(r"(.)\1{2,}", r"\1", word)          # "volumnnn" -> "volumn", "pleeease" -> "please"
    if w in VOCAB or len(w) < 4 or not w.isalpha():
        return w
    if len(w) == 4:
        close = [c for c in difflib.get_close_matches(w, _SHORT_OK, n=1, cutoff=0.75) if c[0] == w[0]]
    else:
        close = difflib.get_close_matches(w, VOCAB, n=1, cutoff=0.8 if len(w) > 5 else 0.75)
    return close[0] if close else w


def dedupe(text: str) -> str:
    """Speech recognition sometimes writes a phrase twice ("Open YouTube. Open YouTube", "Close media. Close
    media"): once is enough. Also words said three or more times in a row ("Churi Churi Churi")."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    parts = [p.strip() for p in re.split(r"(?<=[.!?,])\s+", t) if p.strip()]
    keep: list[str] = []
    for p in parts:
        key = re.sub(r"\W+", " ", p.lower()).strip()
        if keep and key == re.sub(r"\W+", " ", keep[-1].lower()).strip():
            continue
        keep.append(p)
    t = " ".join(keep)
    return re.sub(r"\b(\w+)(?:[\s,]+\1\b){2,}", r"\1", t, flags=re.I)


# What speech recognition often puts in front of a command (an accent's "I", or the way a request is asked):
# taken off only when a command verb follows, so "I'll play with you" is still talk.
_LEAD = re.compile(r"^(?:and |or |so |okay |ok |now |then |also )*(?:i (?:ask|asked|want|need|told) you(?: that| to)?,? |"
                   r"i'?d like you to |i (?:said |mean,? )|i'?ll |i will |i )?(?:can you |could you |would you |please )*",
                   re.I)
_VERBS = re.compile(r"^(?:open|close|play|pause|stop|resume|start|mute|unmute|set|turn|make|minimi[sz]e|maximi[sz]e|"
                    r"go|switch|take|bring|search|show|lock|skip|search|put|increase|decrease|reduce|raise|lower|"
                    r"click|type|press|scroll|exit|leave|cancel|remind|create|add|full ?screen|summari[sz]e|read|copy)\b",
                    re.I)


def normalise(text: str, fix: bool = True) -> str:
    t = dedupe(text).lower().replace("\u2019", "'")
    t = re.sub(r"[.!?]+$", "", t).strip()
    t = re.sub(r"\s+", " ", t)
    head, sep, rest = t.partition("type ")            # what to type is kept exactly as written
    if sep and not head.strip():
        return t
    if fix:
        t = " ".join(_fix(w) for w in t.split(" "))
    stripped = _FILLER.sub("", t).strip(" ,")
    stripped = re.sub(r"^(search|open|play|find|close|type|click)\s*[,:]\s*", r"\1 ", stripped)    # "search, shoes"
    stripped = re.sub(r"(?<=[a-z]),\s+(?=(?:light|lights|brightness|volume|screen|window|tab|video|song)\b)", " ",
                      stripped)                       # "turn off keyboard, light"
    lead = _LEAD.match(stripped)
    if lead and _VERBS.match(stripped[lead.end():]):
        stripped = stripped[lead.end():]
    stripped = re.sub(r"[ ,]+(?:please|pls|for me|now|right now)$", "", stripped)
    stripped = re.sub(r",? (?:so that|so|because|since) (?:i|we) (?:can|could|want|need|am|'m)\b.*$", "", stripped)
    return re.sub(r"\s+", " ", stripped or t)


def match(text: str) -> list[tuple[str, dict]] | None:
    """The tool calls for a command, or None when it isn't one the matcher knows (the AI takes it).
    The words as written are tried first; only if they match nothing are typos put right and tried again,
    so a search ("play arijit singh songs on spotify") keeps its words exactly."""
    exact = normalise(text, fix=False)
    found = _match(exact)
    if found is not None:
        return found
    fixed = normalise(text)
    return _match(fixed) if fixed != exact else None


def _match(t: str) -> list[tuple[str, dict]] | None:
    if not t:
        return None
    for pattern, build in _WHOLE:
        m = pattern.match(t)
        if m:
            found = build(m)
            if found is not None:          # a whole rule may decline ("close it" is the window in front)
                return found
    calls: list[tuple[str, dict]] = []
    # "type ..." takes the rest of the sentence as the text, "and" included
    parts = [t] if t.startswith("type ") else re.split(r"\s*(?:,|\band then\b|\bthen\b|\band\b)\s*", t)
    for part in parts:
        if not part:
            continue
        found = None
        for pattern, build in _RULES:
            m = pattern.match(part)
            if m:
                found = build(m)
                break
        if found is None:
            m = _CHATTER.match(part)
            if m:
                rest = re.sub(r"^(?:\W|so|then|now|just)+", "", part[m.end():]).strip()
                again = _match(rest) if rest and rest != part else None
                if again:
                    calls.extend(again)    # "so pause" -> "pause"
                    continue
                if not any(w in _ACTION_WORDS for w in part.split()):
                    continue               # "i'm going to sleep, ..." is talk, not a command
            return None            # one part it doesn't know: the AI handles the whole sentence
        calls.extend(found)
    return calls or None


_ACTION_WORDS = {"open", "pause", "play", "mute", "unmute", "lock", "turn", "set", "close", "start", "next", "skip",
                 "volume", "brightness", "keyboard", "shutdown", "restart", "search", "type", "press", "launch"}
# A part that only says what the person is up to; skipped when the rest of the sentence is a command.
_CHATTER = re.compile(r"^(?:i'?m|im|i am|i'll be|i will be|we'?re|ok(?:ay)?|so|well|alright|right|good ?night|"
                      r"night|bye|hmm+|ugh|oh|it'?s late)\b", re.I)


# ---- routines, buttons, timers, again (whole sentences) -------------------------------------------
_UNIT = r"(seconds?|secs?|minutes?|mins?|hours?|hrs?)"
_N = r"(\d+(?:\.\d+)?|a|an|one|two|three|four|five|ten|fifteen|twenty|thirty|forty|forty five|sixty|half an?)"
_NW = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "fifteen": 15, "twenty": 20,
       "thirty": 30, "forty": 40, "forty five": 45, "sixty": 60, "half a": 0.5, "half an": 0.5}


def _amount(s: str) -> float:
    s = s.strip().lower()
    return float(s) if re.match(r"^\d", s) else float(_NW.get(s, 1))


@whole(r"(?:create|make|add|save|set up|new)(?: a| the)?(?: new)? routine(?: called| named)? ['\"]?([a-z0-9][a-z0-9 ']{0,30}?)['\"]?"
       r"(?:,| that| which| to| where| so it|:| =)+ (?:it )?(.+)")
def _routine_new(m):
    return [("routine_create", {"name": m.group(1).strip(" '\""), "command": m.group(2)})]


@whole(r"(?:delete|remove|forget)(?: the| my)? routine(?: called| named)? (.+)")
def _routine_del(m):
    return [("routine_delete", {"name": m.group(1)})]


@whole(r"(?:list|show|what are)(?: me)?(?: all)?(?: my| the)? routines|which routines (?:do i have|are there)")
def _routine_list(m):
    return [("routine_list", {})]


@whole(r"(?:run|start|do)(?: the| my)? routine (.+)|(?:run|start)(?: my| the)? (.+?) (?:routine|mode)")
def _routine_run(m):
    return [("routine_run", {"name": (m.group(1) or m.group(2)).strip()})]


@whole(r"(?:add|make|create|put)(?: me)?(?: a| an| new)? (?:button|shortcut|tile)(?: on my (?:deck|phone|home screen))?"
       r" (that|which|to|so it|for) (.+)")
def _button(m):
    body = m.group(2).strip()
    if m.group(1) == "for" and not re.match(r"^(?:volume|brightness|keyboard|muting|mute|the timer)\b", body):
        body = "open " + body                    # "a button for youtube" -> "open youtube"
    return [("add_button", {"command": body})]


@whole(r"(?:set )?(?:a |an )?(?:timer|countdown)(?: for)? " + _N + r" ?" + _UNIT + r"(?: (?:for|called|named) (.+))?|"
       + _N + r" ?" + _UNIT + r" (?:timer|countdown)(?: (?:for|called|named) (.+))?")
def _timer(m):
    g = m.groups()
    n, unit, label = (g[0], g[1], g[2]) if g[0] else (g[3], g[4], g[5])
    return [("timer_set", {"amount": _amount(n), "unit": unit, "label": (label or "Timer").strip()})]


@whole(r"remind me (?:in|after) " + _N + r" ?" + _UNIT + r"(?: (?:to|that|about))? (.+)|"
       r"remind me (?:to |about )?(.+?) (?:in|after) " + _N + r" ?" + _UNIT)
def _remind(m):
    g = m.groups()
    n, unit, label = (g[0], g[1], g[2]) if g[0] else (g[4], g[5], g[3])
    return [("timer_set", {"amount": _amount(n), "unit": unit, "label": label.strip()[:60]})]


@whole(r"(?:cancel|stop|delete|clear|remove|close|end|dismiss|turn off|switch off|kill)(?: the| my| all| all the| that| this)?"
       r" (?:timers?|reminders?|countdowns?|alarms?)(?: for (.+))?")
def _timer_cancel(m):
    return [("timer_cancel", {"label": m.group(1) or ""})]


@whole(r"how (?:long|much time)(?: is| do i have)?(?: left)?(?: on (?:the|my) (?:timer|reminder))?|"
       r"(?:what|which|show|list)(?: my)? (?:timers|reminders)(?: are (?:running|set|left))?|time left")
def _timer_left(m):
    return [("timer_left", {})]


@whole(r"do (?:that|it) again|again|repeat(?: that| it| the last(?: one| command)?)?|one more time")
def _again(m):
    return [("again", {})]


@whole(r"what can you do|help|what do you do|how do (?:i|you) use (?:this|you)|commands")
def _help(m):
    return [("help", {})]


# ---- the screen and the app in front ----------------------------------------------------------------
@whole(r"what does (?:this|it|that)(?: page| window)? say|"
       r"read (?:this|that|it|my screen|the screen|this page|the page)(?: (?:out|to me|for me))*")
def _read(m):
    return [("read_screen", {"mode": "read"})]


@whole(r"(?:summari[sz]e|sum up|tl ?;? ?dr|give me (?:a|the) (?:summary|gist) of)(?: (?:this|that|it|(?:my|the|this) "
       r"(?:current )?(?:screen|page|window|document|article|tab|video|chat|email)|what'?s on (?:my |the )?screen))?|"
       r"what is this (?:page|article|document|video|screen) about")
def _summary(m):
    return [("read_screen", {"mode": "summary"})]


@whole(r"explain (?:this|that|what'?s on (?:my |the )?screen|(?:the |my |this )?(?:current )?(?:screen|page|window|image|"
       r"picture|photo))(?: to me)?")
def _explain(m):
    return [("read_screen", {"mode": "explain"})]


@whole(r"copy (?:the |all the )?(?:text|words) (?:on|from) (?:my |the |this )?(?:screen|page|window)")
def _copy_screen(m):
    return [("read_screen", {"mode": "copy"})]


_KEYS = {
    r"close (?:this |the )?tab": ["ctrl", "w"],
    r"(?:reopen|bring back|restore) (?:the )?(?:last |closed )?tab": ["ctrl", "shift", "t"],
    r"(?:refresh|reload)(?: (?:this|the))?(?: page| tab)?": ["f5"],
    r"(?:go |press |navigate |take me |all |oh |so )?back(?: a page| to the (?:previous|last) page)?|previous page|"
    r"go to the previous page":
        ["alt", "left"],
    r"(?:go )?forward(?: a page)?|next page": ["alt", "right"],
    r"zoom in": ["ctrl", "="],
    r"zoom out": ["ctrl", "-"],
    r"(?:reset zoom|actual size)": ["ctrl", "0"],
    r"copy (?:this|that|it)": ["ctrl", "c"],
    r"paste(?: it| that| this)?": ["ctrl", "v"],
    r"undo(?: that| it)?": ["ctrl", "z"],
    r"redo(?: that| it)?": ["ctrl", "y"],
    r"save(?: this| it| that)?(?: file)?": ["ctrl", "s"],
    r"select (?:all|everything)": ["ctrl", "a"],
    r"(?:switch (?:windows|apps)|alt tab)": ["alt", "tab"],
    r"find (?:on|in) (?:this )?page": ["ctrl", "f"],
}
for _pat, _k in _KEYS.items():
    whole(_pat)(lambda m, k=_k: [("press_keys", {"keys": k})])


@whole(r"(?:make (?:this|it) |go |)full ?screen(?: (?:this|it|the video))?|full ?screen mode")
def _fullscreen(m):
    return [("fullscreen", {})]


@whole(r"(?:close|quit|exit) (?:this|the current|the)(?: window| app| program)s?")
def _close_window(m):
    return [("pc_window", {"op": "close"})]


@whole(r"minimi[sz]e (?:this|it|the window|this window|the screen|the current (?:screen|window|app)|current window|"
       r"the app|this app)")
def _min(m):
    return [("pc_window", {"op": "minimize"})]


@whole(r"maximi[sz]e (?:this|it|the window|this window)|make (?:this|it|the window) (?:bigger|full size)")
def _max(m):
    return [("pc_window", {"op": "maximize"})]


@whole(r"(pause|play|resume|stop) (?:this|that|it)")
def _pause_this(m):
    return [("media", {"op": _media_op(m.group(1))})]


# "play the video", "start the video on my youtube", "if the video is paused, start it", "resume the song"
@whole(r"(?:(?:if|when) (?:the )?(?:video|song|music) is (?:currently |now )?\w+,? (?:then )?)?"
       r"(play|start|resume|unpause|continue|pause|stop|restart)(?: playing)? (?:the |my |this |it|that )?"
       r"(?:current |same )?(?:video|song|music|track|youtube|it)?(?: (?:the )?current (?:video|song))?"
       r"(?: on (?:my )?(?:youtube|spotify|chrome|youtube music))?(?: again| now)?")
def _play_video(m):
    return [("media", {"op": _media_op(m.group(1))})]


# "open youtube and search for lofi (and play one of them)"
@whole(r"(?:open|go to|on) (youtube music|youtube|spotify|google|amazon|wikipedia) and (?:search|look|find|look up|play)"
       r"(?: for| up)? (.+?)(,? and (?:play|start|open|watch) .*)?")
def _open_and_search(m):
    calls = [("search", {"query": m.group(2), "site": m.group(1)})]
    playing = m.group(0).split(" and ", 1)[1].startswith("play")          # "open youtube and play X"
    if (m.group(3) or playing) and m.group(1).lower() == "youtube":
        calls.append(("open_result", {"n": 1, "kind": "video", "wait": True}))   # "...and play any of them"
    return calls


@whole(r"(?:open|start|play|run|launch) (?:the |my )?(.+?) "
       r"(?:in|on|from|inside) (?:the |my |this )?(?:current |same )?(?:(.+?) )?folder")
def _open_item(m):
    """"start the launch video on the Crucible folder", "open notes in the current folder"."""
    name, folder = m.group(1).strip(), (m.group(2) or "").strip()
    if folder.lower() in ("this", "that", "current", "same", "open"):
        folder = ""
    return [("open_item", {"name": name, "folder": folder})]


@whole(r"post (?:the |this |my )?(?:video|song|music|youtube)|post it(?: now)?")
def _post_is_pause(m):
    """Whisper writes "pause the video" as "post the video"."""
    return [("media", {"op": "pause"})]


# ---- stopping, windows and tabs, clicking and typing ---------------------------------------------------
@whole(r"(?:cancel|never ?mind|forget (?:it|that|about it)|stop (?:it|that|talking|everything|now)|shut up|be quiet|quiet|"
       r"(?:that'?s )?enough|nothing|stop doing (?:it|that)|leave it(?: here| there| now| for now)?|let it be|no need)")
def _hush(m):
    return [("hush", {})]


@whole(r"scroll(?: the page| down the page| this)? (up|down)(?: a bit| a little(?: bit)?| more| mode| please)?|scroll to (?:the )?(top|bottom)"
       r"(?: of (?:the |this )?page)?|(?:go|jump) to (?:the )?(top|bottom)(?: of (?:the |this )?page)?|page (up|down)|"
       r"scroll(?: the page)?")
def _scroll(m):
    d = next((g for g in m.groups() if g), "down")
    return [("scroll", {"direction": d})]


@whole(r"(?:open |make |give me |start )?(?:a )?new (?:browser )?(?:tab|tip|tap)(?: (?:with|for|at|on|and (?:open|go to)) (.+))?|"
       r"(?:open|search|google|look up|search for|find) (.+?) in (?:a )?new (?:browser )?(?:tab|tip|tap)")
def _new_tab(m):
    return [("new_tab", {"url": (m.group(1) or m.group(2) or "").strip()})]


_NOT_A_PLACE = (r"(?!(?:the )?(?:desktop|sleep|bed|top|bottom|previous|next|last|home ?screen|settings|work)\b)"
                r"(?!.*\b(?:before|earlier|whatever|song|track)\b)")


@whole(r"(?:go|switch|jump|move|take me|bring me|get me|navigate|head|flip)(?: back)?(?: over)? to (?:the )?" + _NOT_A_PLACE +
       r"((?:tab|window|app|one|video|page|chat)\b.+|.+? (?:tab|window)|.*\bwhere\b.+)")
def _go_where(m):
    return [("go_to", {"description": m.group(1)})]


@whole(r"(?:go |switch |get |take me |bring me )?back to (?:the |my )?" + _NOT_A_PLACE + r"(.+?)(?: tab| window| app)?")
def _go_back_to(m):
    return [("go_to", {"description": m.group(1)})]


@whole(r"(?:get|take|bring) me (?:there |back )?(?:to )?where (.+)|(?:show|open|bring up|find)(?: me)? the (?:tab|window)"
       r"(?: where| with| that has| which has| for| that'?s playing| playing)? (.+)|where(?:'s| is) (?:my |the )?(.+?) "
       r"(?:tab|window|open|opened|running|playing)(?: right now| now)?")
def _go_find(m):
    return [("go_to", {"description": next(g for g in m.groups() if g)})]


@whole(r"(?:show|tell) me where (?:the |my |a )?(.+?)(?: button| link| option| icon| setting| menu| box| field)? (?:is|are)|"
       r"(?:show me |tell me )?where(?:'s| is| are| do i find| can i find) (?:the |my |a )?(.+?)"
       r"(?: button| link| option| icon| setting| menu| box| field)?(?: on (?:the |my |this )?(?:screen|page|window)| here)?|"
       r"(?:point (?:to|at)|highlight|show me) (?:the |my )?(.+?) (?:button|link|option|icon|setting|menu|box|field)(?: is)?|"
       r"(?:point (?:to|at)|highlight) (?:the |my )?(.+)")
def _show_where(m):
    return [("show_where", {"target": next(g for g in m.groups() if g)})]


@whole(r"(?:click|tap|hit|double click|select|choose)(?: on)? (?:the |my )?(.+?)(?: button| link| tab| option| icon| menu)?")
def _click(m):
    return [("click", {"target": m.group(1)})]


@whole(r"(?:type|write|enter|put|fill in) (.+?) (?:in|into|on) (?:the |my )?((?:[\w']+ ){0,3}?(?:box|field|bar|search|input|"
       r"area|chat|message box))(?: and (?:press )?(enter|send|search|submit|go))?")
def _type_into(m):
    return [("type_into", {"text": m.group(1).strip().strip('"\u201c\u201d'), "field": m.group(2), "enter": bool(m.group(3))})]


# ---- closing things (the AI used to guess these, and once closed the island itself) ----------------------
@whole(r"close (all|every)(?: of)?(?: the| my)? (?:tabs|tips|browser tabs)|close (?:the |my )?(?:whole )?browser(?: window)?")
def _close_tabs(m):
    return [("close_tabs", {})]


@whole(r"close (?:the |this |current |my )?(?:file|document|doc|editor|current one)")
def _close_file(m):
    return [("press_keys", {"keys": ["ctrl", "w"]})]


@whole(r"close (?:the )?(?:media|music|song|video|player)(?:\W+close (?:the )?(?:media|music|song|video|player))?")
def _close_media(m):
    return [("media", {"op": "pause"})]


@whole(r"close (all|every|both)?(?: of)?(?: the| my| this| these| that)? ?(.+?)(?: apps?| windows?| programs?)?")
def _close_app(m):
    name = re.sub(r"^(?:the|my|our|this|these|that|those|all|of|current)\s+", "", m.group(2).strip())
    if re.fullmatch(r"(?:this|it|that|one|window|app|program|this one|it now)", name):
        return [("pc_window", {"op": "close"})]
    if re.fullmatch(r"(?:our |current |that |this )?(?:tab|tap|tip)", name) or name in ("tab", "tabs"):
        return [("press_keys", {"keys": ["ctrl", "w"]})]
    return [("close", {"name": name, "all": bool(m.group(1)) or name.endswith("s") and name in _PLURAL})]


_PLURAL = {"folders", "explorers", "windows", "file explorers", "explorer windows", "folder windows"}


_ORD = (r"(?:first|1st|top|second|2nd|third|3rd|fourth|4th|fifth|5th|sixth|6th|last|pehla|pehli|dusra|dusri|"
        r"teesra|teesri)")
_NOT_RESULT = re.compile(r"^(?:of|tab|tabs|window|windows|app|apps|file|files|folder|folders|e?mails?|chats?|messages?|"
                         r"time|thing|step|page of|letter|word|line|paragraph|song in the playlist)$", re.I)


@whole(r"(?P<verb>play|start|open|watch|click(?: on)?|go to|visit|show(?: me)?|select|choose|tap(?: on)?|pick)"
       r"(?: the)?(?: very)? (?P<n>" + _ORD + r")(?: one)?(?: (?:youtube |search )?(?P<noun>[a-z]+))?(?P<rest>.*)|"
       r"(?P<verb2>play|start|open|watch) (?:any|one) (?:of )?(?:them|these|those|the (?:videos?|songs?|results?))(?: for me)?|"
       r"(?:the )?(?P<n2>" + _ORD + r") (?P<noun2>site|result|link|website|product|video|short) (?:on|in) (?:the |this )?"
       r"(?:current )?(?:screen|page)")
def _open_result(m):
    """"open the first one", "play the second video", "start the first short", "open the third product",
    "play the first video, not short", "open the first link linkedin.com", "play any of them"."""
    from .results import kind_of, ordinal
    noun = (m.group("noun") or m.group("noun2") or "").lower()
    if noun and _NOT_RESULT.match(noun):
        return None                                   # "open the first tab", "close the first window"...
    verb = (m.group("verb") or m.group("verb2") or "open").lower()
    rest = re.sub(r"\b(?:not|no|don'?t|never|instead of)\b(?: (?:a|an|the|any))? [a-z]+", " ", m.group(0))
    kind = kind_of(f"{noun} {rest}") if noun not in ("one", "result", "results", "link", "site", "website") else \
        kind_of(rest)
    if kind is None and verb in ("play", "watch") or m.group("verb2"):
        kind = "video"                                # "play the first one" means a video
    n = ordinal(m.group("n") or m.group("n2") or "first")
    return [("open_result", {"n": n, "kind": kind})]


# ---- answered here: the time, live facts, and a few phrasings the AI used to get wrong ------------------------
@whole(r"what(?:'s| is) the time(?: now)?|what time is it(?: now)?|time (?:now|please)|tell me the time|"
       r"what(?:'s| is) (?:the )?(?:date|day)(?: today)?|what(?:'s| is) today'?s date|which day is (?:it|today)")
def _clock(m):
    return [("clock", {"what": "date" if re.search(r"date|day", m.group(0)) else "time"})]


@whole(r"(?:what(?:'s| is) the |how(?:'s| is) the |show (?:me )?the |check the )?weather(?: like| forecast)?"
       r"(?: today| tomorrow| now| outside)?(?: (?:in|at|for) (.+))?")
def _weather(m):
    return [("search", {"query": "weather" + (f" in {m.group(1)}" if m.group(1) else ""), "site": "google"})]


@whole(r"what do you see|what can you see|describe (?:the |this )?(?:image|picture|photo|video)|"
       r"what(?:'s| is) (?:in|on) (?:the |my |this )?current (?:screen|page|window)|what(?:'s| is) (?:in|on) (?:the |my |this )?"
       r"(?:screen|page|window)|what am i (?:looking at|seeing|watching)|describe (?:the |my |this )?(?:current )?"
       r"(?:screen|page|window)|what(?:'s| is) happening on (?:the |my )?screen")
def _describe(m):
    return [("read_screen", {"mode": "describe"})]


@whole(r"(?:exit|leave|close|quit|get out of|come out of|turn off|stop|cancel) (?:the |this )?full ?screen(?: mode)?|"
       r"minimi[sz]e (?:the |this )?(?:youtube|video|player)(?: screen| player| video)?(?:\W+(?:and )?(?:not|don'?t|just).*)?|"
       r"(?:make (?:it|the video) )?(?:smaller|normal size)|un ?full ?screen")
def _exit_fullscreen(m):
    return [("press_keys", {"keys": ["esc"]})]


_BROWSER = r"(?:chrome|google chrome|edge|firefox|brave|browser)"


@whole(r"(?:open |start |make |give me )?(?:a )?new " + _BROWSER + r"? ?window(?: (?:of|in|on|for) (?:the )?" + _BROWSER + r")?"
       r"(?:,? not (?:a |the )?(?:new )?tab)?|(?:a )?new window,? not (?:a |the )?(?:new )?tab|"
       r"open (?:the |my )?" + _BROWSER + r" in (?:a )?new (?:" + _BROWSER + r" )?window|"
       r"(?:open|search|google|look up|go to|show) (.+?) in (?:a |the )?new (?:" + _BROWSER + r" )?window"
       r"(?:,? not (?:in )?(?:the )?same (?:window|tab))?")
def _new_window(m):
    return [("new_window", {"url": (m.group(1) or "").strip()})]


# Saying how it is rather than what to do: "I can barely hear it", "it's way too bright".
@whole(r".*\btoo (?:bright|glary)\b.*|.*\b(?:hurts|hurting) my eyes\b.*")
def _too_bright(m):
    return [("set_brightness", {"direction": "down"})]


@whole(r".*\btoo (?:dark|dim)\b.*")
def _too_dark(m):
    return [("set_brightness", {"direction": "up"})]


@whole(r".*\btoo (?:loud|noisy)\b.*")
def _too_loud(m):
    return [("set_volume", {"direction": "down"})]


@whole(r".*\b(?:can'?t|cannot|can not|can barely|could barely|can hardly|hardly|barely) hear\b.*|"
       r".*\b(?:it'?s |its |is )?too (?:quiet|soft|low)\b.*")
def _cant_hear(m):
    return [("set_volume", {"direction": "up"})]


@whole(r"(?:make|put|turn) (?:the |this |my )?(?:youtube |video |chrome )?(?:screen|video|window|it|youtube) "
       r"(?:in(?:to)? |to )?full(?: ?screen| mode)?(?: mode)?")
def _screen_full(m):
    return [("fullscreen", {})]


# Chats: "open riya chat", "send hi to riya on whatsapp" go straight to the chat app (no guessing by the AI)
_CHAT_APP = r"(?: (?:in|on) (whatsapp|telegram|teams|slack|discord|signal|messenger|instagram))?"


@whole(r"(?:open|show|go to|switch to|start)(?: the| my)? (?:chat (?:with|of) )?(.+?)(?:'?s)? chats?" + _CHAT_APP +
       r"|(?:open|show)(?: the| my)? chat (?:with|of) (.+?)" + _CHAT_APP)
def _chat_open(m):
    name, app = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
    if not name or re.fullmatch(r"(?:the|a|new|group|my|this|that|whatsapp|telegram|gpt|chatgpt)", name.strip()):
        return None
    return [("chat", {"op": "open", "name": name.strip(), "app": app or ""})]


@whole(r"(?:send|text|message|write)(?: a message)? ['\"]?(.+?)['\"]? to (.+?)" + _CHAT_APP +
       r"|(?:send|text|message|tell) (.+?)(?: that| saying)[ :,]+['\"]?(.+?)['\"]?" + _CHAT_APP)
def _chat_send(m):
    g = m.groups()
    msg, name, app = (g[0], g[1], g[2]) if g[0] else (g[4], g[3], g[5])
    if not msg or not name:
        return None
    if _NOT_A_NAME.match(name.strip()):
        # "Message I'll get back to you soon": "to you soon" is part of the message, not who it goes to
        body = re.sub(r"^(?:send|text|message|write)(?: a message)?\s+", "", m.group(0), flags=re.I)
        return [("chat", {"op": "send", "name": "", "text": body.strip(" '\""), "app": app or ""})]
    return [("chat", {"op": "send", "name": name.strip(), "text": msg.strip(), "app": app or ""})]


_NOT_A_NAME = re.compile(r"^(?:you|u|me|him|her|them|us|it|this|that|back|soon|know|everyone|everybody|all|"
                         r"do|go|be|get|see|meet|reach|say|tell|the|a)\b", re.I)


@whole(r"(?:send|type|write)(?: a)? message[ :,]+['\"]?(.+?)['\"]?|message[ :,]+['\"]?(.+?)['\"]?|"
       r"reply(?: with| saying)?[ :,]+['\"]?(.+?)['\"]?")
def _chat_to_open(m):
    """"message I'll be late", "reply ok": to the chat that's open."""
    text = next(g for g in m.groups() if g)
    text = re.sub(r"\s+(?:to|in|on) (?:this|the|that) (?:chat|conversation|group)$|\s+here$", "", text.strip(), flags=re.I)
    if len(text.split()) == 1 and text.lower() in ("him", "her", "them", "it"):
        return None
    return [("chat", {"op": "send", "name": "", "text": text.strip(), "app": ""})]


@whole(r"(.+?),? (?:chat|chats) (?:open|kholo|kholiye|kholo na|kar(?:o|ido) open)" + _CHAT_APP)
def _chat_open_said(m):
    """"Shubham Haraniya, chat open", "riya chat kholo" (said back to front)."""
    name = m.group(1).strip(" ,")
    if re.fullmatch(r"(?:the|a|new|group|my|this|that|whatsapp|telegram)", name, re.I):
        return None
    return [("chat", {"op": "open", "name": name, "app": m.group(2) or ""})]


@whole(r"(?:set|create|make|add|start)(?: a| an| the| me a)? (?:reminder|timer|alarm|countdown)|remind me(?: (?:to|about|that) (.+))?")
def _remind_when(m):
    label = m.group(1) or ("Timer" if re.search(r"timer|countdown", m.group(0)) else "Reminder")
    return [("timer_set", {"label": label.strip()[:60]})]      # no time said: it asks how long


@whole(r"(?:hi|hello|hey|hii+)(?: there| deskmat| desk mat| buddy)?,? how (?:are|r) (?:you|u)(?: doing)?(?: today)?"
       r"(?: buddy| bro| deskmat| desk mat)?")
def _how_are_you(m):
    return [("chat", {"text": "how are you"})]


_IN_APP = r"(whatsapp|telegram|teams|slack|discord|signal|messenger|instagram)"


@whole(r"(?:search|find|look for|look up|open)(?: for)?(?: a| the)? (?:person'?s?|persons|someone'?s?|somebody'?s?|"
       r"contact'?s?|anyone'?s?|people'?s?)(?: name| chat)?s? (?:in|on) (?:the )?" + _IN_APP + r"(?: app)?")
def _chat_how(m):
    return [("help_chat", {"app": m.group(1)})]                     # "can you search a person's name in WhatsApp?"


@whole(r"(?:search|find|look for|look up)(?: for)? (.+?) (?:in|on) (?:the |my )?" + _IN_APP + r"(?: app| chats?)?")
def _chat_search(m):
    return [("chat", {"op": "search", "name": m.group(1).strip(), "text": "", "app": m.group(2)})]




# The phrasings above are more specific than the general "close …" and "open …" rules: they go first.
_FIRST = (_open_item, _open_result, _chat_to_open, _chat_open_said, _chat_how, _chat_search, _how_are_you, _exit_fullscreen, _new_window, _describe, _clock, _weather, _too_bright, _too_dark, _too_loud, _cant_hear,
          _screen_full, _chat_open, _chat_send)
_WHOLE.sort(key=lambda rule: rule[1] not in _FIRST)
