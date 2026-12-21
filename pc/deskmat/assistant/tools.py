"""What the assistant can do.

One tool per thing a person asks for. The built-in matcher and the AI both end up here, so a command does the
same whichever of them understood it. A tool doesn't run anything itself: it returns a Plan (DeskMat actions
plus a short sentence), and the Assistant runs it, asking first when it can't be undone.
"""
from __future__ import annotations

import difflib
import json
import os
from urllib.parse import quote, quote_plus
import re
from dataclasses import dataclass, field
from pathlib import Path
import logging

from . import names

log = logging.getLogger(__name__)

APPS: list[dict] = json.loads((Path(__file__).parent / "apps.json").read_text(encoding="utf-8"))
DOMAIN = re.compile(r"^(?:https?://)?([a-z0-9-]+(?:\.[a-z0-9-]+)+)(/\S*)?$", re.I)
# Endings a spoken web address really has. Anything else after a dot is a sentence ending: speech recognition
# wrote "Open YouTube. Open YouTube" and "Open the PCAR. Amen", which once opened youtube.openyoutube and pcar.amen.
TLDS = set("com org net io in co ai dev app me tv edu gov info xyz gg ly to so sh fm be de fr jp it es ca au nz ch nl "
           "se no ru cn br mx kr uk us eu tech site online store blog news page cloud live ac biz pro shop art games "
           "studio design email link wiki one top club work".split())


def as_url(name: str) -> str | None:
    """A web address said or typed ("github.com", "docs.python.org/3", "github dot com"), else None."""
    t = re.sub(r"\s+dot\s+", ".", (name or "").strip(), flags=re.I)
    if not t or re.search(r"\.\s", t) or " " in t.strip():
        return None
    m = DOMAIN.match(t)
    if not m:
        return None
    host = m.group(1).lower()
    tld = host.rsplit(".", 1)[-1]
    if tld not in TLDS and not t.lower().startswith(("http://", "https://", "www.")):
        return None
    return t if t.lower().startswith("http") else "https://" + t


@dataclass
class Plan:
    say: str                                  # what to tell the person when it's done
    actions: list[dict] = field(default_factory=list)
    confirm: str | None = None                # set = ask this question first (it can't be undone)
    special: str | None = None                # done by the Assistant itself: "now_playing", "timer_set", "screen"...
    error: bool = False
    data: dict = field(default_factory=dict)  # what a special needs


def _num(v, lo, hi, default=None):
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, n))


def _keys(raw) -> list[str]:
    if isinstance(raw, list):
        parts = raw
    else:
        parts = re.split(r"\s*\+\s*|\s+", str(raw or "").strip())
    names = {"control": "ctrl", "windows": "win", "window": "win", "escape": "esc", "return": "enter",
             "delete": "del", "option": "alt", "cmd": "win", "command": "win", "super": "win"}
    return [names.get(p.lower(), p.lower()) for p in parts if p]


# ---- the tools, as the AI sees them (JSON schema, OpenAI / Ollama style) ---------------------------
def _fn(name, description, props=None, required=None):
    return {"type": "function", "function": {
        "name": name, "description": description,
        "parameters": {"type": "object", "properties": props or {}, "required": required or []}}}


SPECS = [
    _fn("set_volume", "Change the PC's speaker volume.", {
        "level": {"type": "integer", "description": "0-100, to set an exact level"},
        "direction": {"type": "string", "enum": ["up", "down"], "description": "a step louder or quieter"}}),
    _fn("mute", "Mute or unmute the speakers or the microphone.", {
        "target": {"type": "string", "enum": ["speakers", "microphone"]},
        "state": {"type": "string", "enum": ["mute", "unmute", "toggle"]}}, ["target"]),
    _fn("set_brightness", "Change the screen brightness.", {
        "level": {"type": "integer", "description": "0-100"},
        "direction": {"type": "string", "enum": ["up", "down"]}}),
    _fn("keyboard_light", "Change the laptop keyboard's backlight (levels 0-3).", {
        "level": {"type": "integer", "description": "0 = off, 3 = brightest"},
        "direction": {"type": "string", "enum": ["up", "down"]}}),
    _fn("media", "Control music or video playing on the PC (works whatever window is in front).", {
        "op": {"type": "string", "enum": ["play", "pause", "play_pause", "next", "prev", "stop"]}}, ["op"]),
    _fn("open", "Open an app, a website, a folder or one of the person's DeskMat buttons by name, e.g. 'YouTube', "
        "'VS Code', 'github.com', 'Downloads folder', 'project folder on the desktop'.",
        {"name": {"type": "string"}}, ["name"]),
    _fn("search", "Search or play something on a site: YouTube, YouTube Music, Spotify, Google, Amazon, "
        "Wikipedia, GitHub, Maps. Use this for 'play X on YouTube' or 'search X'.", {
        "query": {"type": "string"},
        "site": {"type": "string", "description": "youtube, youtube music, spotify, google, ... (default google)"}},
        ["query"]),
    _fn("press_button", "Press one of the person's DeskMat buttons by its name.", {"name": {"type": "string"}}, ["name"]),
    _fn("press_keys", "Press a key combination on the PC, e.g. ['ctrl','shift','esc'].", {
        "keys": {"type": "array", "items": {"type": "string"}}}, ["keys"]),
    _fn("type_text", "Type text into the app in front on the PC.", {
        "text": {"type": "string"}, "enter": {"type": "boolean", "description": "press Enter afterwards"}}, ["text"]),
    _fn("pc_power", "Lock, sleep, restart or shut down the PC, or turn the screen off.", {
        "op": {"type": "string", "enum": ["lock", "sleep", "display_off", "restart", "shutdown", "cancel_shutdown"]},
        "delay_minutes": {"type": "integer", "description": "for restart or shutdown"}}, ["op"]),
    _fn("pc_tool", "Take a screenshot, open Task Manager or show the desktop.", {
        "op": {"type": "string", "enum": ["screenshot", "task_manager", "show_desktop"]}}, ["op"]),
    _fn("pc_window", "Close, minimise or maximise the window in front.", {
        "op": {"type": "string", "enum": ["close", "minimize", "maximize"]}}, ["op"]),
    _fn("timer_set", "Set a timer or a reminder.", {
        "minutes": {"type": "number"}, "label": {"type": "string", "description": "what it's for"}}, ["minutes"]),
    _fn("read_screen", "Read the text on the person's screen: show it, summarise it, explain it, or copy it.", {
        "mode": {"type": "string", "enum": ["read", "summary", "explain", "copy"]}}, ["mode"]),
    _fn("routine_run", "Run one of the person's saved routines by name.", {"name": {"type": "string"}}, ["name"]),
    _fn("go_to", "Switch to a window or browser tab that is already open, found by what's in it: "
        "'the tab where ChatGPT is open', 'the YouTube video', 'my VS Code project', 'WhatsApp'.",
        {"description": {"type": "string"}}, ["description"]),
    _fn("new_tab", "Open a new tab in the browser (optionally at a website).", {"url": {"type": "string"}}),
    _fn("look", "See the buttons, links and text fields in the window in front, numbered. Use before click or "
        "type_into when you don't know what's there."),
    _fn("click", "Click a button, link, tab or menu item in the window in front, by its name or by its number "
        "from 'look'.", {"target": {"type": "string"}}, ["target"]),
    _fn("type_into", "Type text into a text field in the window in front (the one named, or the one with the "
        "cursor), optionally pressing Enter.", {
        "text": {"type": "string"}, "field": {"type": "string", "description": "the field's name or number"},
        "enter": {"type": "boolean"}}, ["text"]),
    _fn("scroll", "Scroll the window in front.", {"direction": {"type": "string", "enum": ["up", "down", "top", "bottom"]}},
        ["direction"]),
    _fn("close", "Close an app, a folder window or several of them, by name: 'WhatsApp', 'the Downloads folder', "
        "'all the folders'. (For the window in front use pc_window.)",
        {"name": {"type": "string"}, "all": {"type": "boolean", "description": "every matching window"}}, ["name"]),
    _fn("play_first", "Play the first video in the search results on the page in front (YouTube)."),
    _fn("show_where", "Point at something on screen with a highlight, when the person asks where something is.",
        {"target": {"type": "string"}}, ["target"]),
    _fn("now_playing", "Say what is playing on the PC."),
    _fn("pc_status", "Say how busy the PC is: CPU, GPU, memory, temperatures."),
    _fn("list_buttons", "List the person's DeskMat buttons."),
]

SPEAKER = {"mute": "mute", "unmute": "unmute", "toggle": "toggle_mute"}
MIC = {"mute": "mic_mute", "unmute": "mic_unmute", "toggle": "mic_toggle_mute"}
POWER_SAY = {"lock": "Locked the PC.", "sleep": "Putting the PC to sleep.", "display_off": "Screen off.",
             "restart": "Restarting the PC", "shutdown": "Shutting the PC down", "cancel_shutdown": "Shutdown cancelled."}
TOOL = {"screenshot": (["win", "shift", "s"], "Snipping a screenshot."),
        "task_manager": (["ctrl", "shift", "esc"], "Opened Task Manager."),
        "show_desktop": (["win", "d"], "Showing the desktop.")}


class Tools:
    """Turns a tool call into a Plan. `buttons()` gives the person's deck buttons (label, action)."""

    def __init__(self, buttons):
        self.buttons = buttons
        self.ctx: dict | None = None          # the app in front: {"app", "exe", "title"}

    def plan(self, name: str, args: dict | None) -> Plan:
        a = args if isinstance(args, dict) else {}
        fn = getattr(self, "t_" + str(name), None)
        if fn is None:
            return Plan(f"I can't do '{name}'.", error=True)
        return fn(a)

    # ---- sound, screen, light ------------------------------------------------------------------
    def t_set_volume(self, a):
        level = _num(a.get("level"), 0, 100)
        if level is not None:
            return Plan(f"Volume {level}%.", [{"type": "volume", "op": "set", "value": level}])
        down = str(a.get("direction", "up")).lower() == "down"
        return Plan("Quieter." if down else "Louder.", [{"type": "volume", "op": "down" if down else "up", "step": 10}])

    def t_mute(self, a):
        mic = str(a.get("target", "speakers")).lower().startswith("mic")
        state = str(a.get("state", "toggle")).lower()
        state = state if state in SPEAKER else "toggle"
        op = (MIC if mic else SPEAKER)[state]
        what = "Microphone" if mic else "Sound"
        say = {"mute": f"{what} muted.", "unmute": f"{what} on.", "toggle": f"{what} switched."}[state]
        return Plan(say, [{"type": "volume", "op": op}])

    def t_set_brightness(self, a):
        level = _num(a.get("level"), 0, 100)
        if level is not None:
            return Plan(f"Brightness {level}%.", [{"type": "brightness", "op": "set", "value": level}])
        down = str(a.get("direction", "up")).lower() == "down"
        return Plan("Dimmer." if down else "Brighter.", [{"type": "brightness", "op": "down" if down else "up", "step": 10}])

    def t_keyboard_light(self, a):
        level = _num(a.get("level"), 0, 3)
        if level is not None:
            return Plan("Keyboard light off." if level == 0 else f"Keyboard light {level}.",
                        [{"type": "kbd_light", "op": "set", "value": level}])
        down = str(a.get("direction", "up")).lower() == "down"
        return Plan("Keyboard light dimmer." if down else "Keyboard light brighter.",
                    [{"type": "kbd_light", "op": "down" if down else "up"}])

    def t_media(self, a):
        op = str(a.get("op", "play_pause"))
        if op not in ("play_pause", "play", "pause", "next", "prev", "stop"):
            op = "play_pause"
        say = {"play_pause": "Play/pause.", "play": "Playing.", "pause": "Paused.", "next": "Next track.",
               "prev": "Previous track.", "stop": "Stopped."}[op]
        return Plan(say, [{"type": "media", "op": op}])

    # ---- opening things --------------------------------------------------------------------------
    def find_button(self, name: str) -> dict | None:
        want = _clean(name)
        if not want:
            return None
        tiles = [t for t in self.buttons() if t.get("label") and isinstance(t.get("action"), dict)
                 and t["action"].get("type") not in ("folder", "back", "profile")]
        by = {_clean(t["label"]): t for t in tiles}
        if want in by:
            return by[want]
        close = difflib.get_close_matches(want, list(by), n=1, cutoff=0.82)
        if close:
            return by[close[0]]
        # part of the name, or the name with a word around it ("ERP" or "ERP portal" for "IITJ ERP"): only when
        # exactly one button fits
        filler = {"portal", "site", "website", "page", "link", "app", "button", "open", "login", "web"}
        said = set(want.split()) - filler
        fits = [t for key, t in by.items() if said and said <= set(key.split())]
        if len(fits) == 1:
            return fits[0]
        if fits:
            return None
        # "IIT Jodhpur ERP" for "IITJ ERP": half or more of the button's words were said (one button only)
        def near(a, b):
            return a == b or (min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)))   # "iit" ~ "iitj"
        share = []
        for key, t in by.items():
            words = {w for w in key.split() if len(w) >= 3} - filler
            hit = {w for w in words if any(near(w, x) for x in said)}
            extra = {x for x in said if not any(near(w, x) for w in words)}
            if len(words) >= 2 and len(hit) * 2 >= len(words) and len(hit) > len(extra):
                share.append(t)
        return share[0] if len(share) == 1 else None

    @staticmethod
    def find_app(name: str) -> dict | None:
        want = _clean(name)
        if not want:
            return None
        by = {_clean(x["name"]): x for x in APPS}
        if want in by:
            return by[want]
        for key, x in by.items():                 # "google drive" for "drive", "vs code" for "code"
            if want == key.replace(" web", "") or key.startswith(want + " "):
                return x
        close = difflib.get_close_matches(want, list(by), n=1, cutoff=0.84)
        return by[close[0]] if close else None

    def t_open(self, a):
        name = str(a.get("name", "")).strip()
        if _clean(name) in ("this pc", "my computer", "computer", "this computer", "my pc"):
            return Plan("Opened This PC.", [{"type": "launch", "path": "explorer.exe", "args": ["shell:MyComputerFolder"]}])
        folder = find_folder(name)
        if folder:
            return Plan(f"Opened {folder.name or folder}.", [{"type": "open_path", "path": str(folder)}])
        tile = self.find_button(name)
        if tile:
            return Plan(f"Opened {tile['label']}.", [tile["action"]], data={"switch": tile["label"], "kind": _kind(tile["action"])})
        app = self.find_app(name)
        if app:
            return Plan(f"Opened {app['name']}.", [app["action"]],
                        data={"switch": app["name"].replace(" web", ""), "kind": _kind(app["action"])})
        known = names.site(name)
        if known:                                      # Meesho, IRCTC, Hotstar... (the Indian list first)
            return Plan(f"Opened {known.name}.", [{"type": "open_url", "url": known.url}],
                        data={"switch": known.host.split(".")[0], "kind": "tab"})
        url = as_url(name)
        if url:
            host = DOMAIN.match(url.split("://", 1)[1]).group(1)
            site = host.split(".")[-2]
            return Plan(f"Opened {host}.", [{"type": "open_url", "url": url}], data={"switch": site, "kind": "tab"})
        if FOLDER_WORDS.search(name):
            what = re.sub(r"\s+", " ", FOLDER_WORDS.sub("", name)).strip() or name
            return Plan(f"I couldn't find a folder called {what}.", error=True)
        if (self.ctx or {}).get("app") == "File Explorer" and not names.site(name):
            # a file or folder in the folder in front ("open launch video")
            return Plan("", special="open_item", data={"name": name, "folder": ""})
        # A name heard by sound ("Miso", "me show" = Meesho): repaired only when it is clearly one app or site
        tiles = [(t["label"], "button", t) for t in self.buttons() if t.get("label") and isinstance(t.get("action"), dict)
                 and t["action"].get("type") not in ("folder", "back", "profile")]
        entries = tiles + [(x["name"], "app", x) for x in APPS] + names.site_entries()
        fix = names.best_match(name, entries, at_least=0.8)
        if fix and not fix.others:
            log.info("Assistant: %r taken as %r (%.2f)", name, fix.name, fix.score)
            if fix.kind == "button":                     # one of your own DeskMat buttons, said by sound
                t = fix.item
                return Plan(f"Opened {t['label']}.", [t["action"]], data={"switch": t["label"], "kind": _kind(t["action"])})
            return self.t_open({"name": fix.name})
        # Not an app, site or folder: maybe a window or tab that's open ("switch to tmkoc")
        guess = names.suggest(name, entries)
        return Plan("", special="go_to", data={"description": name, "suggest": guess or "",
                                               "failed": f"I couldn't find {name} among your apps, sites, folders or open windows."})

    def t_clock(self, a):
        import time as _t
        if a.get("what") == "date":
            return Plan(_t.strftime("It's %A, %d %B %Y.").replace(" 0", " "))
        return Plan(_t.strftime("It's %I:%M %p.").replace("It's 0", "It's "))

    def t_help_chat(self, a):
        app = str(a.get("app") or "WhatsApp")
        app = "WhatsApp" if app.lower() == "whatsapp" else app.title()
        return Plan(f"Yes. Say the name: \u201Csearch Riya in {app}\u201D, \u201Copen Riya chat\u201D, or "
                    "\u201Csend hi to Riya\u201D (I ask before sending).")

    def t_new_window(self, a):
        return Plan("", special="new_window", data={"url": str(a.get("url") or a.get("name") or "").strip()})

    def t_chat(self, a):
        if a.get("op") in ("open", "send", "search"):  # a chat in WhatsApp, Telegram...
            return Plan("", special="chat", data={"op": a["op"], "name": str(a.get("name", ""))[:80],
                                                  "text": str(a.get("text", ""))[:500], "app": str(a.get("app") or "")})
        t = str(a.get("text", "")).lower()
        if t.startswith(("thank", "ok", "cool")):
            return Plan("Anytime.")
        if "how" in t:
            return Plan("I'm good, thanks! What can I do for you?")
        return Plan("Hi! Tell me what to do, like \u201Cvolume 30\u201D or \u201Cplay lofi on YouTube\u201D.")

    def t_search(self, a):
        query = str(a.get("query", "")).strip()
        if not query:
            return Plan("What should I search for?", error=True)
        asked = str(a.get("site") or "").strip()
        site = _clean(asked or self.front_site() or "google")
        if site in ("spotify", "maps", "google maps", "images", "google images") or not asked and site == "spotify":
            name, url = SEARCH[site]                        # the Spotify app, Maps and Images have their own way
            full = url.format(q=quote_plus(query) if "spotify:" not in url else quote(query))
        else:
            where = names.site(site)
            if where is None:                          # "flipcart": the site it sounds like, if it can be searched
                fix = names.best_match(site, [x for x in names.site_entries() if x[2].search], at_least=0.86)
                where = fix.item if fix else names.site("Google")
            name, full = where.name, where.search_url(query)
        data = {"reuse": name, "url": full} if full.startswith("http") else {}
        return Plan(f"Searching {name} for {query}.", [{"type": "open_url", "url": full}], data=data)

    def front_site(self) -> str | None:
        """The site of the tab in front, when it's one that can be searched (Amazon, YouTube, Flipkart...):
        "search badminton shoes" on Amazon means on Amazon, not on Google."""
        ctx = self.ctx or {}
        title = ctx.get("title") or ""
        if not title:
            return None
        found = names.site_of_page(ctx.get("url") or "", title)
        if found is None or not found.search or found.group == "Search" and found.name not in (
                "YouTube", "Wikipedia", "GitHub", "Stack Overflow", "LinkedIn"):
            return None                                # Google, ChatGPT...: "search X" there means Google
        return found.name.lower()

    def t_open_item(self, a):
        return Plan("", special="open_item", data={"name": str(a.get("name") or "").strip(),
                                                   "folder": str(a.get("folder") or "").strip()})

    def t_open_first(self, a):
        return self.t_open_result({"n": 1})

    def t_open_result(self, a):
        """"open the first one", "play the second video", "the first short"."""
        kind = a.get("kind") if a.get("kind") in ("video", "short", "product") else None
        try:
            n = int(a.get("n") or 1)
        except (TypeError, ValueError):
            n = 1
        return Plan("", special="open_result", data={"n": n if n == -1 or 1 <= n <= 20 else 1, "kind": kind,
                                                      "wait": bool(a.get("wait"))})

    def t_press_button(self, a):
        tile = self.find_button(str(a.get("name", "")))
        if not tile:            # not one of their DeskMat buttons: a button on screen, then
            return Plan("", special="click", data={"target": str(a.get("name", "")).strip()})
        return Plan(f"Pressed {tile['label']}.", [tile["action"]])

    def t_press_keys(self, a):
        keys = _keys(a.get("keys"))
        if not keys or len(keys) > 6:
            return Plan("Which keys?", error=True)
        return Plan("Pressed " + "+".join(k.capitalize() if len(k) > 1 else k.upper() for k in keys) + ".",
                    [{"type": "hotkey", "keys": keys}])

    def t_type_text(self, a):
        text = str(a.get("text", ""))
        if not text.strip():
            return Plan("What should I type?", error=True)
        return Plan("Typed it.", [{"type": "text", "text": text[:2000], "enter": bool(a.get("enter"))}])

    # ---- the PC ------------------------------------------------------------------------------------
    def t_pc_power(self, a):
        op = str(a.get("op", "lock"))
        if op not in POWER_SAY:
            return Plan("I can lock, sleep, restart or shut down the PC.", error=True)
        minutes = _num(a.get("delay_minutes"), 0, 10, 0) if op in ("restart", "shutdown") else 0
        delay = max(10, minutes * 60) if op in ("restart", "shutdown") else 0
        action = {"type": "system", "op": op, "delay": delay}
        if op in ("restart", "shutdown"):
            when = f"in {minutes} minute{'s' if minutes != 1 else ''}" if minutes else "in 10 seconds"
            word = "Restart" if op == "restart" else "Shut down"
            return Plan(f"{POWER_SAY[op]} {when}. Say cancel shutdown to stop it.", [action],
                        confirm=f"{word} the PC {when}?")
        if op == "sleep":
            return Plan(POWER_SAY[op], [action], confirm="Put the PC to sleep?")
        return Plan(POWER_SAY[op], [action])

    def t_pc_tool(self, a):
        keys, say = TOOL.get(str(a.get("op")), TOOL["screenshot"])
        return Plan(say, [{"type": "hotkey", "keys": keys}])

    def t_pc_window(self, a):
        op = {"close": "close", "minimize": "minimize", "minimise": "minimize", "maximize": "toggle_maximize",
              "maximise": "toggle_maximize"}.get(str(a.get("op", "")).lower())
        if not op:
            return Plan("I can close, minimise or maximise the window in front.", error=True)
        what = (self.ctx or {}).get("app") or "the window"
        say = {"close": f"Closed {what}.", "minimize": f"Minimised {what}.", "toggle_maximize": f"Resized {what}."}[op]
        return Plan(say, [{"type": "window", "op": op}])

    def t_fullscreen(self, a):
        title = ((self.ctx or {}).get("title") or "").lower()
        video = any(w in title for w in ("youtube", "netflix", "prime video", "hotstar", "twitch", "vimeo"))
        return Plan("Full screen.", [{"type": "hotkey", "keys": ["f"] if video else ["f11"]}])

    # ---- done by the Assistant itself (it keeps the state) ------------------------------------------
    def t_timer_set(self, a):
        from .extras import duration
        secs = duration(a.get("amount", a.get("minutes")), str(a.get("unit") or "minutes"))
        if not secs:
            what = "reminder" if str(a.get("label") or "").lower() not in ("", "timer") else "timer"
            return Plan(f"For how long should I set the {what}?", error=True)
        label = str(a.get("label") or "Timer").strip()[:60] or "Timer"
        return Plan("", special="timer_set", data={"seconds": secs, "label": label})

    def t_timer_cancel(self, a):
        return Plan("", special="timer_cancel", data={"label": str(a.get("label") or "").strip().lower()})

    def t_timer_left(self, a):
        return Plan("", special="timer_left")

    def t_read_screen(self, a):
        mode = str(a.get("mode") or "read").lower()
        return Plan("", special="screen", data={"mode": mode if mode in ("read", "summary", "explain", "copy") else "read"})

    def t_routine_create(self, a):
        name, cmd = str(a.get("name", "")).strip(), str(a.get("command", "")).strip()
        if not name or not cmd:
            return Plan("Say the routine's name and what it should do.", error=True)
        return Plan("", special="routine_create", data={"name": name, "command": cmd})

    def t_routine_run(self, a):
        return Plan("", special="routine_run", data={"name": str(a.get("name", "")).strip()})

    def t_routine_delete(self, a):
        return Plan("", special="routine_delete", data={"name": str(a.get("name", "")).strip()})

    def t_routine_list(self, a):
        return Plan("", special="routine_list")

    def t_add_button(self, a):
        cmd = str(a.get("command", "")).strip()
        if not cmd:
            return Plan("What should the button do?", error=True)
        return Plan("", special="add_button", data={"command": cmd, "label": str(a.get("label") or "").strip()})

    # ---- the screen: windows, tabs, clicking and typing (done by the Assistant with the desktop helper) -----
    def t_go_to(self, a):
        d = str(a.get("description") or a.get("name") or "").strip()
        if not d:
            return Plan("Where should I go?", error=True)
        return Plan("", special="go_to", data={"description": d})

    def t_new_tab(self, a):
        url = str(a.get("url") or "").strip()
        return Plan("", special="new_tab", data={"url": as_url(url) or url})

    def t_look(self, a):
        return Plan("", special="look")

    def t_click(self, a):
        t = str(a.get("target") or a.get("name") or "").strip()
        if not t:
            return Plan("What should I click?", error=True)
        return Plan("", special="click", data={"target": t})

    def t_type_into(self, a):
        text = str(a.get("text", ""))
        if not text.strip():
            return Plan("What should I type?", error=True)
        return Plan("", special="type_into", data={"text": text[:2000], "field": str(a.get("field") or "").strip(),
                                                   "enter": bool(a.get("enter"))})

    def t_scroll(self, a):
        d = str(a.get("direction", "down")).lower()
        key = {"up": "pageup", "down": "pagedown", "top": "home", "bottom": "end"}.get(d, "pagedown")
        return Plan("Scrolled.", [{"type": "hotkey", "keys": [key]}])

    def t_show_where(self, a):
        t = str(a.get("target") or "").strip()
        if not t:
            return Plan("What should I point at?", error=True)
        return Plan("", special="show_where", data={"target": t})

    def t_close(self, a):
        name = str(a.get("name", "")).strip()
        if not name:
            return Plan("What should I close?", error=True)
        return Plan("", special="close", data={"name": name, "all": bool(a.get("all"))})

    def t_close_tabs(self, a):
        return Plan("", special="close_tabs")

    def t_play_first(self, a):
        return self.t_open_result({"n": a.get("n") or 1, "kind": a.get("kind") or "video", "wait": a.get("wait")})

    def t_hush(self, a):
        return Plan("", special="hush")

    def t_again(self, a):
        return Plan("", special="again")

    def t_help(self, a):
        return Plan("", special="help")

    def t_now_playing(self, a):
        return Plan("", special="now_playing")

    def t_pc_status(self, a):
        return Plan("", special="status")

    def t_list_buttons(self, a):
        return Plan("", special="buttons")


def _kind(action: dict) -> str | None:
    """What an open action opens: a website (look for its tab) or an app (look for its window)."""
    t = action.get("type")
    if t == "open_url":
        return "tab" if str(action.get("url", "")).startswith("http") else None
    return "window" if t in ("launch", "window") else None


def _clean(s: str) -> str:
    s = re.sub(r"[^a-z0-9.+ ]", " ", str(s).lower())
    s = re.sub(r"\b(the|my|app|button|website|site|please)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


# ---- folders ------------------------------------------------------------------------------------
FOLDER_WORDS = re.compile(r"\b(?:folders?|directory|dir)\b", re.I)
_PLACE = re.compile(r"^(.*?)\s+(?:in|on|inside|from|under)\s+(?:the |my )?([a-z ]+?)$", re.I)
_ROOT_NAMES = {"desktop": "Desktop", "documents": "Documents", "docs": "Documents", "my documents": "Documents",
               "downloads": "Downloads", "download": "Downloads", "pictures": "Pictures", "photos": "Pictures",
               "music": "Music", "videos": "Videos", "home": "", "user folder": "", "my folder": ""}


_BARE_OK = ("desktop", "documents", "docs", "my documents", "downloads", "download")   # "open music" is an app


def _roots() -> dict[str, list[Path]]:
    """Where the usual folders are (OneDrive can move Desktop and Documents)."""
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    onedrive = [Path(p) for p in (os.environ.get("OneDrive"), os.environ.get("OneDriveConsumer")) if p]
    out: dict[str, list[Path]] = {}
    for key, sub in _ROOT_NAMES.items():
        cands = [home / sub] + [o / sub for o in onedrive if sub in ("Desktop", "Documents", "Pictures")]
        out[key] = [c for c in cands if c.is_dir()]
    return out


def _subfolders(root: Path, depth: int = 2) -> list[Path]:
    found, level = [], [root]
    for _ in range(depth):
        nxt = []
        for d in level:
            try:
                kids = [k for k in d.iterdir() if k.is_dir() and not k.name.startswith((".", "$"))]
            except OSError:
                continue
            found.extend(kids)
            nxt.extend(kids[:60])
        level = nxt
    return found


def find_folder(text: str) -> Path | None:
    """'downloads', 'project folder on the desktop', 'deskmat folder' -> the folder, or None."""
    t = re.sub(r"\s+", " ", (text or "").lower().replace("\u2019", "'")).strip(" .")
    wants_folder = bool(FOLDER_WORDS.search(t))
    t = re.sub(r"^(?:the|my) ", "", FOLDER_WORDS.sub("", t)).strip()
    t = re.sub(r"\s+", " ", t)
    if not t:
        return None
    roots = _roots()
    if t in roots and roots[t] and (wants_folder or t in _BARE_OK):   # "downloads", "the music folder"
        return roots[t][0]
    where = None
    m = _PLACE.match(t)
    if m and m.group(2).strip() in roots:
        t, where = m.group(1).strip(), m.group(2).strip()
        t = re.sub(r"^(?:the|my) ", "", t)
    if not wants_folder and not where:
        return None                                   # "open spotify" is an app, not a folder
    search = roots.get(where, []) if where else roots["desktop"] + roots["documents"] + roots["downloads"] + roots["home"]
    names: dict[str, Path] = {}
    for root in search:
        for d in _subfolders(root, 1 if root in roots["home"] and not where else 2):
            names.setdefault(d.name.lower(), d)
    if t in names:
        return names[t]
    close = difflib.get_close_matches(t, list(names), n=1, cutoff=0.8)
    return names[close[0]] if close else None


# ---- searching on sites ---------------------------------------------------------------------------
# Longer names first, so "youtube music" wins over "youtube".
SEARCH = {
    "youtube music": ("YouTube Music", "https://music.youtube.com/search?q={q}"),
    "yt music": ("YouTube Music", "https://music.youtube.com/search?q={q}"),
    "youtube": ("YouTube", "https://www.youtube.com/results?search_query={q}"),
    "spotify": ("Spotify", "spotify:search:{q}"),
    "google maps": ("Google Maps", "https://www.google.com/maps/search/{q}"),
    "maps": ("Google Maps", "https://www.google.com/maps/search/{q}"),
    "google images": ("Google Images", "https://www.google.com/search?tbm=isch&q={q}"),
    "images": ("Google Images", "https://www.google.com/search?tbm=isch&q={q}"),
    "amazon": ("Amazon", "https://www.amazon.in/s?k={q}"),
    "flipkart": ("Flipkart", "https://www.flipkart.com/search?q={q}"),
    "wikipedia": ("Wikipedia", "https://en.wikipedia.org/w/index.php?search={q}"),
    "github": ("GitHub", "https://github.com/search?q={q}"),
    "stack overflow": ("Stack Overflow", "https://stackoverflow.com/search?q={q}"),
    "reddit": ("Reddit", "https://www.reddit.com/search/?q={q}"),
    "linkedin": ("LinkedIn", "https://www.linkedin.com/search/results/all/?keywords={q}"),
    "netflix": ("Netflix", "https://www.netflix.com/search?q={q}"),
    "chatgpt": ("ChatGPT", "https://chatgpt.com/?q={q}"),
    "bing": ("Bing", "https://www.bing.com/search?q={q}"),
    "google": ("Google", "https://www.google.com/search?q={q}"),
}
