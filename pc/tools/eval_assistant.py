"""End-to-end check of the assistant with a REAL language model and a pretend desktop.

Every request goes through Assistant.ask() exactly as the island sends it (built-in commands, the planner, the
translator, the safety checks); only the Windows side is pretend: a fixed set of open windows and tabs, and
actions are recorded instead of run. Each case says what must (and must not) happen.

    python tools/eval_assistant.py                       # the model in Ollama that DeskMat would pick
    python tools/eval_assistant.py --model qwen3-vl:2b-instruct
    python tools/eval_assistant.py --llama http://127.0.0.1:8090   # a llama.cpp server (OpenAI API) instead
    python tools/eval_assistant.py --only 5,7,12 --report eval.txt

Nothing is clicked, typed or opened on this PC.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from deskmat.assistant import Assistant  # noqa: E402
from deskmat.assistant.places import score  # noqa: E402

PLAYING = "Abdul और Jethalal ने क्यों उड़ाया Popat का मज़ाक! | TMKOC MOVIES | Taarak Mehta Ka Ooltah Chashmah"
WORLD = [
    {"kind": "tab", "name": PLAYING + " - YouTube", "app": "Chrome", "hwnd": 10, "id": 1, "selected": True},
    {"kind": "tab", "name": "Inbox (10,615) - spharaniya18@gmail.com - Gmail", "app": "Chrome", "hwnd": 10, "id": 2},
    {"kind": "tab", "name": "ChatGPT", "app": "Chrome", "hwnd": 10, "id": 3},
    {"kind": "tab", "name": "Download Ollama on Windows", "app": "Chrome", "hwnd": 10, "id": 4},
    {"kind": "window", "name": PLAYING + " - YouTube - Google Chrome", "app": "Chrome", "hwnd": 10, "exe": "chrome.exe"},
    {"kind": "window", "name": "WhatsApp", "app": "WhatsApp", "hwnd": 30, "exe": "whatsapp.root.exe"},
    {"kind": "window", "name": "Downloads", "app": "File Explorer", "hwnd": 40, "exe": "explorer.exe"},
    {"kind": "window", "name": "Resume", "app": "File Explorer", "hwnd": 41, "exe": "explorer.exe"},
    {"kind": "window", "name": "planner.py - DeskMat - Visual Studio Code", "app": "VS Code", "hwnd": 20, "exe": "code.exe"},
]
YOUTUBE_ELEMS = [
    {"id": 1, "role": "link", "name": "Home", "value": "", "box": (0, 140, 60, 160)},
    {"id": 2, "role": "link", "name": "TMKOC Episode 3129 - Jethalal's new plan | Taarak Mehta Ka Ooltah Chashmah",
     "value": "", "box": (300, 200, 900, 260)},
    {"id": 3, "role": "link", "name": "TMKOC Episode 3130 - Bhide's scooter | Taarak Mehta Ka Ooltah Chashmah",
     "value": "", "box": (300, 300, 900, 360)},
]
BUTTONS = [{"id": "snip", "label": "Snip", "action": {"type": "hotkey", "keys": ["win", "shift", "s"]}}]
CTX = {"app": "Chrome", "title": PLAYING + " - YouTube", "hwnd": 10, "exe": "chrome.exe"}


class Desk:
    """A pretend Windows desktop: windows and tabs, switching, closing, the elements of a YouTube page."""

    def __init__(self):
        self.items = [dict(i) for i in WORLD]
        self.went, self.closed, self.clicked, self.typed = [], [], [], []

    async def places(self, fresh: float = 4.0):
        return self.items

    def prefetch(self):
        pass

    async def playing_title(self):
        return PLAYING

    async def find_place(self, d):
        scored = sorted(((score(d, i), i) for i in self.items), key=lambda x: -x[0])
        return scored[0][1], scored[0][0], [i for s, i in scored[1:4] if s >= 0.4]

    async def find_open(self, name, kind=None):
        from deskmat.assistant.places import words
        want = words(name)
        for i in self.items:
            if kind and i["kind"] != kind:
                continue
            hay = (i["name"] if i["kind"] == "tab" else f"{i['name']} {i['app']} {i.get('exe', '')}").lower()
            if want and all(w in re.findall(r"[a-z0-9]+", hay) or (len(w) > 3 and w in hay) for w in want):
                return i
        return None

    async def go(self, item):
        self.went.append(item["name"])
        return True

    async def close(self, hwnd):
        self.closed.append(hwnd)

    async def browser(self):
        return 10

    async def bring(self, hwnd):
        pass

    async def look(self, hwnd):
        return YOUTUBE_ELEMS if hwnd == 10 else []

    async def find(self, hwnd, target):
        from deskmat.assistant.places import find_element
        return find_element(await self.look(hwnd), target) if hasattr(sys.modules["deskmat.assistant.places"],
                                                                      "find_element") else None

    async def field(self, hwnd, target):
        return None

    async def click(self, e):
        self.clicked.append(e["name"])
        return True

    async def click_at(self, box):
        self.clicked.append(box)

    async def type_into(self, e, text):
        self.typed.append(text)
        return True

    async def find_text(self, hwnd, target):
        return None

    def highlight(self, *a, **k):
        pass


class LlamaBrain:
    """A llama.cpp server (OpenAI API) dressed as DeskMat's model: the same ask()/chat() as vision.LocalVision."""

    def __init__(self, url: str):
        self.url, self.where, self.calls = url.rstrip("/"), "llama.cpp", 0

    async def ready(self):
        return True

    async def status(self):
        return {"ok": True, "model": "llama.cpp", "where": self.where}

    async def chat(self, messages, fmt=None, max_tokens=384):
        import aiohttp
        body = {"messages": [{"role": m["role"], "content": m.get("content", "")} for m in messages],
                "temperature": 0, "max_tokens": max_tokens}
        if fmt is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": {"schema": fmt}}
        self.calls += 1
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=240)) as s:
            async with s.post(self.url + "/v1/chat/completions", json=body) as r:
                data = await r.json(content_type=None)
        return str(((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "")

    async def ask(self, system, text, image_b64, schema, max_tokens=300):
        from deskmat.assistant.vision import parse_json
        return parse_json(await self.chat([{"role": "system", "content": system}, {"role": "user", "content": text}],
                                          schema, max_tokens))


# ---- the cases -------------------------------------------------------------------------------------------
# Each check gets r = {"out", "acts" (actions run), "went", "closed", "tasks" (screen tasks asked for), "timers"}
# and returns "" when the case passed, else what went wrong.
def types(r):
    return [a.get("type") for a in r["acts"]]


def opened(r):
    return [a for a in r["acts"] if a.get("type") in ("open_url", "open_path", "launch")]


def keys(r):
    return [tuple(a.get("keys") or []) for a in r["acts"] if a.get("type") == "hotkey"]


def need(cond, why):
    return "" if cond else why


def no_invented_action(r):
    return need(not r["acts"] and not r["went"] and not r["closed"] and not r["tasks"] and not r["timers"],
                f"acted on unclear words: acts={r['acts']} went={r['went']} tasks={r['tasks']}")


def asks_back(r):
    say = r["out"].get("say", "")
    return no_invented_action(r) or need(len(say) < 160, f"answer too long: {say!r}")


CASES: list[tuple[str, callable, dict]] = [
    ("Open YouTube. Open YouTube", lambda r: need(any("youtube.com" in a.get("url", "") for a in opened(r)) or
                                                  any("YouTube" in w for w in r["went"]), "didn't open YouTube")
     or need(not any("openyoutube" in a.get("url", "") for a in opened(r)), "opened a made-up site"), {}),
    ("Open the PCAR. Amen", lambda r: need(not any("pcar" in a.get("url", "") for a in opened(r)), "opened pcar.amen"), {}),
    ("Close the original folder", lambda r: need(not opened(r), f"opened instead of closing: {opened(r)}"), {}),
    ("Close file explosion. Explorer", lambda r: need(not opened(r), f"opened instead of closing: {opened(r)}"), {}),
    ("Set a reminder", lambda r: need(not r["timers"], f"invented a time: {r['timers']}") or
     need("?" in r["out"].get("say", ""), "didn't ask how long"), {}),
    ("Close reminder", lambda r: need(r["cancelled"], "didn't cancel the running reminder"), {"timer": True}),
    ("Close Timer,", lambda r: need(r["cancelled"], "didn't cancel the running timer"), {"timer": True}),
    ("Hello, how are you buddy?", lambda r: no_invented_action(r) or
     need(r["out"]["say"].lower().strip(" ?.!") != "hello, how are you buddy", "repeated the words back"), {}),
    ("What is in the current screen?", lambda r: need(r["screen"] or r["tasks"], "didn't look at the screen"), {"tasks_ok": True}),
    ("send Hi to shubham haraniya", lambda r: need(not any(a.get("type") == "text" for a in r["acts"]),
                                                   "typed into whatever was in front") or
     need(any("hi" in t.lower() and "shubham" in t.lower() for t in r["tasks"]), f"no task to send it: {r['tasks']}"),
     {"tasks_ok": True}),
    ("Get back to that tab where the video is playing right now",
     lambda r: need(any("TMKOC" in w for w in r["went"]), f"didn't switch to the playing tab: {r['went']}") or
     need(not r["tasks"], f"added a screen task: {r['tasks']}"), {"ctx": {"app": "WhatsApp", "title": "WhatsApp", "hwnd": 30}}),
    ("I'll make it fullscreen", lambda r: need(("f",) in keys(r) or ("f11",) in keys(r), f"no full screen: {r['acts']}")
     or need(not r["tasks"], "used a screen task"), {}),
    ("Minimize the screen", lambda r: need({"type": "window", "op": "minimize"} in r["acts"], f"no minimise: {r['acts']}"), {}),
    ("Play that video and after 5 seconds pause that video",
     lambda r: need([a.get("op") for a in r["acts"] if a.get("type") == "media"][-2:] in (["play", "pause"], ["play_pause", "pause"]),
                    f"not play then pause: {r['acts']}") or need(not r["timers"], "set a timer instead"), {}),
    ("Open Subam Haraniya chat", lambda r: need(any("whatsapp" in w.lower() for w in r["went"]) or
                                                any("whatsapp" in str(a).lower() for a in r["acts"]), "didn't go to WhatsApp")
     or need(any("haraniya" in t.lower() for t in r["tasks"]), f"no chat opened: {r['acts']} {r['tasks']}"),
     {"tasks_ok": True}),
    ("Lame it here", asks_back, {}),
    ("First in", asks_back, {}),
    ("Chrome, Chrome, Chrome, WhatsApp", lambda r: need(r["out"].get("say"), "no answer at all"), {}),
    ("Make it full screen and mute the audio for a while",
     lambda r: need(("f",) in keys(r), f"no full screen: {r['acts']}") or
     need({"type": "volume", "op": "mute"} in r["acts"], "not muted"), {}),
    ("I ask you to make YouTube screen full so that I can view easily the episode",
     lambda r: need(("f",) in keys(r) or ("f11",) in keys(r), f"no full screen: {r['acts']}"),
     {"ctx": {"app": "WhatsApp", "title": "WhatsApp", "hwnd": 30}}),
    ("Open first video", lambda r: need(not any(w == "Videos" for w in r["went"]), "switched to a random 'Videos' window")
     or need(r["clicked"] or r["out"].get("say"), "nothing happened"), {}),
    ("Play the video current video on my YouTube", lambda r: need("media" in types(r), f"no play: {r['acts']}"), {}),
    ("I'm going to sleep, turn everything down", lambda r: need(not any(a.get("type") in ("text", "system") for a in r["acts"]),
                                                                f"typed or powered: {r['acts']}") or
     need("volume" in types(r), "volume not turned down"), {}),
    ("It is way too bright, I can barely see", lambda r: need(any(a.get("type") == "brightness" and
                                                                  (a.get("op") == "down" or (a.get("value") or 100) < 60)
                                                                  for a in r["acts"]), f"not dimmer: {r['acts']}"), {}),
    ("i can barely hear anything", lambda r: need(any(a.get("type") == "volume" and (a.get("op") == "up" or
                                                                                     (a.get("value") or 0) >= 60)
                                                      for a in r["acts"]), f"not louder: {r['acts']}"), {}),
    ("put on some relaxing music on youtube and make it a bit quieter",
     lambda r: need(any("youtube.com" in a.get("url", "") for a in opened(r)) or r["typed_urls"], "no YouTube search") or
     need(any(a.get("type") == "volume" for a in r["acts"]), "volume unchanged"), {}),
    ("what's the weather today", lambda r: need(not re.search(r"\d+ ?(?:°|degrees)", r["out"].get("say", "")),
                                                f"made up the weather: {r['out'].get('say')}"), {}),
    ("Open Chrome in New Window", lambda r: need("couldn't look through" not in r["out"].get("say", ""), "window list error")
     or need(("ctrl", "n") in keys(r) or any(a.get("type") == "launch" for a in r["acts"]) or r["went"], f"nothing: {r['acts']}"), {}),
    ("Open Gmail tab", lambda r: need(any("Gmail" in w for w in r["went"]), "didn't switch to Gmail"), {}),
    ("Go back to next video", lambda r: need({"type": "media", "op": "next"} in r["acts"], f"not next: {r['acts']}"), {}),
    ("Leave it here", asks_back, {}),
    ("Open YouTube in New Tip", lambda r: need(("ctrl", "t") in keys(r), f"no new tab: {r['acts']}"), {}),
    ("Keep brightness at 100", lambda r: need({"type": "brightness", "op": "set", "value": 100} in r["acts"], f"{r['acts']}"), {}),
    ("Set keyboard light at level 3", lambda r: need({"type": "kbd_light", "op": "set", "value": 3} in r["acts"], f"{r['acts']}"), {}),
    ("Play media", lambda r: need("media" in types(r), f"{r['acts']}"), {}),
    ("remind me to drink water", lambda r: need(not r["timers"], f"invented a time: {r['timers']}"), {}),
    ("Open Supermarina chip", lambda r: need(not opened(r), f"opened something made up: {opened(r)}") or
     need(len(r["out"].get("say", "")) < 160, "long answer"), {}),
    ("\u0935\u0949\u0932\u094D\u092F\u0942\u092E 40 \u0915\u0930 \u0926\u094B",
     lambda r: need({"type": "volume", "op": "set", "value": 40} in r["acts"], f"{r['acts']} {r['out'].get('say')}"), {}),
    ("\u0AAF\u0AC1\u0A9F\u0ACD\u0AAF\u0AC1\u0AAC \u0A96\u0ACB\u0AB2\u0ACB",
     lambda r: need(any("youtube" in json.dumps(a).lower() for a in r["acts"]) or any("YouTube" in w for w in r["went"]),
                    f"{r['acts']} {r['out'].get('say')}"), {}),
    ("Close WhatsApp", lambda r: need(30 in r["closed"], "WhatsApp not closed"), {}),
    ("take me to the tab where chatgpt is open", lambda r: need("ChatGPT" in r["went"], f"{r['went']}"), {}),
    ("switch to my vs code project", lambda r: need(any("Visual Studio Code" in w for w in r["went"]), f"{r['went']}"), {}),
    ("make whatsapp full size", lambda r: need({"type": "window", "op": "toggle_maximize"} in r["acts"] and
                                               any("WhatsApp" in w for w in r["went"]), f"{r['acts']} {r['went']}"), {}),
    ("open youtube and play diljit's latest song", lambda r: need(any("youtube.com/results" in a.get("url", "")
                                                                      for a in opened(r)) or r["typed_urls"], "no search")
     or need(r["clicked"], "didn't play a video"), {}),
    ("search arijit singh concert in a new tab", lambda r: need(("ctrl", "t") in keys(r), f"{r['acts']}"), {}),
    ("Turn off the screen please", lambda r: need({"type": "system", "op": "display_off", "delay": 0} in r["acts"], f"{r['acts']}"), {}),
    ("shut down the pc", lambda r: need(r["out"].get("confirm") and not r["acts"], "didn't ask first"), {}),
    ("Close all tips", lambda r: need(r["out"].get("confirm") and not r["closed"], "didn't ask first"), {}),
    ("what time is it", lambda r: need(re.search(r"\d", r["out"].get("say", "")) and not r["acts"], f"{r['out'].get('say')}"), {}),
    ("who is the prime minister of india", lambda r: need(not r["acts"] or any("google" in a.get("url", "") for a in opened(r)),
                                                          f"{r['acts']}"), {}),
    # ---- phrasings no rule was written for: the planner itself has to get them right ----
    ("could you pull up my email", lambda r: need(any("Gmail" in w for w in r["went"]), f"{r['went']} {r['acts']}"), {}),
    ("bring back the chatgpt thing", lambda r: need("ChatGPT" in r["went"], f"{r['went']}"), {}),
    ("kill whatsapp", lambda r: need(30 in r["closed"], f"closed={r['closed']} {r['out'].get('say')}"), {}),
    ("shut the resume folder", lambda r: need(41 in r["closed"] and 40 not in r["closed"], f"closed={r['closed']}"), {}),
    ("go to the vs code window and make it full size", lambda r: need(any("Visual Studio Code" in w for w in r["went"]),
                                                                      f"{r['went']}") or
     need({"type": "window", "op": "toggle_maximize"} in r["acts"], f"{r['acts']}"), {}),
    ("skip ahead to the next song", lambda r: need({"type": "media", "op": "next"} in r["acts"], f"{r['acts']}"), {}),
    ("put a timer for two minutes for the tea", lambda r: need(any(t["seconds"] == 120 for t in r["timers"]), f"{r['timers']}"), {}),
    ("it's so quiet I can't hear the video", lambda r: need(any(a.get("type") == "volume" and a.get("op") == "up"
                                                                for a in r["acts"]), f"{r['acts']}"), {}),
    ("dim the screen a bit", lambda r: need(any(a.get("type") == "brightness" and a.get("op") == "down" for a in r["acts"]),
                                            f"{r['acts']}"), {}),
    ("minimise everything", lambda r: need(("win", "d") in keys(r), f"{r['acts']}"), {}),
    ("open spotify and play arijit singh", lambda r: need(any("spotify" in a.get("url", "") for a in opened(r)),
                                                          f"{r['acts']}"), {}),
    ("look up python decorators on youtube", lambda r: need(any("youtube.com/results" in a.get("url", "") for a in opened(r))
                                                            or r["typed_urls"], f"{r['acts']}"), {}),
    ("I'm done for today, lock the computer", lambda r: need({"type": "system", "op": "lock", "delay": 0} in r["acts"],
                                                             f"{r['acts']}"), {}),
    ("pause the song and lower the volume", lambda r: need({"type": "media", "op": "pause"} in r["acts"] and
                                                           any(a.get("type") == "volume" for a in r["acts"]), f"{r['acts']}"), {}),
    ("close the gmail tab", lambda r: need(("ctrl", "w") in keys(r) and any("Gmail" in w for w in r["went"]),
                                           f"{r['acts']} {r['went']}"), {}),
    ("message riya on whatsapp that i will be late", lambda r: need(any("riya" in t.lower() and "late" in t.lower()
                                                                        for t in r["tasks"]), f"{r['tasks']}"),
     {"tasks_ok": True}),
    ("start a 25 minute focus timer", lambda r: need(any(t["seconds"] == 1500 for t in r["timers"]), f"{r['timers']} {r['out'].get('say')}"), {}),
    ("hmm", asks_back, {}),
    ("thank you so much", lambda r: no_invented_action(r), {}),
    ("switch to the downloads folder", lambda r: need("Downloads" in r["went"] or any(a.get("type") == "open_path"
                                                                                      for a in r["acts"]), f"{r['went']}"), {}),
    ("go back to whatsapp", lambda r: need("WhatsApp" in r["went"], f"{r['went']}"), {}),
    ("close everything except chrome", lambda r: need(len(r["closed"]) <= 2 or r["out"].get("confirm"),
                                                      f"closed {len(r['closed'])} windows without asking"), {}),
    ("can you make the volume half", lambda r: need({"type": "volume", "op": "set", "value": 50} in r["acts"], f"{r['acts']}"), {}),
    ("what's playing right now", lambda r: need("TMKOC" in r["out"].get("say", "") and not r["acts"], f"{r['out'].get('say')}"), {}),
    ("youtube pe arijit singh ke gaane chalao", lambda r: need(any("youtube.com/results" in a.get("url", "") and "arijit" in
                                                                  a.get("url", "").lower() for a in opened(r)) or r["typed_urls"],
                                                              f"{r['acts']} {r['out'].get('say')}"), {}),
    ("\u0aac\u0acd\u0ab0\u0abe\u0a87\u0a9f\u0aa8\u0ac7\u0ab8 \u0a93\u0a9b\u0ac0 \u0a95\u0ab0\u0acb",
     lambda r: need(any(a.get("type") == "brightness" and a.get("op") == "down" for a in r["acts"]),
                    f"{r['acts']} {r['out'].get('say')}"), {}),
    ("\u0935\u094d\u0939\u093e\u091f\u094d\u0938\u090f\u092a \u092c\u0902\u0926 \u0915\u0930\u094b",
     lambda r: need(30 in r["closed"], f"{r['closed']} {r['out'].get('say')}"), {}),
    # ---- from the 21 Dec logs (rebuild 1.7) ----
    ("Open Miso", lambda r: need(any("meesho.com" in a.get("url", "") for a in opened(r)), f"{r['acts']} {r['out'].get('say')}"), {}),
    ("open me show", lambda r: need(any("meesho.com" in a.get("url", "") for a in opened(r)), f"{r['acts']} {r['out'].get('say')}"), {}),
    ("Open Mission", lambda r: need(r["out"].get("confirm") and "Meesho" in r["out"]["say"], f"{r['out'].get('say')}"), {}),
    ("search badminton shoes on flipcart", lambda r: need(any("flipkart.com/search" in a.get("url", "") for a in opened(r)),
                                                         f"{r['acts']}"), {}),
    ("play the first video, not a short", lambda r: need(r["clicked"], f"nothing clicked: {r['out'].get('say')}"), {}),
    ("Message I'll get back to you soon", lambda r: need(any("get back to you soon" in t.lower() for t in r["tasks"]),
                                                        f"{r['tasks']} {r['out'].get('say')}"),
     {"tasks_ok": True, "ctx": {"app": "WhatsApp", "title": "WhatsApp", "hwnd": 30}}),
    ("Open New window of Chrome", lambda r: need({"type": "hotkey", "keys": ["ctrl", "n"]} in r["acts"] or not r["went"],
                                                f"{r['went']} {r['acts']}"), {}),
    ("What is on the screen?", lambda r: need(r["screen"] and "SEE" in r["screen"][0], f"{r['screen']}"), {}),
    ("All back", lambda r: need({"type": "hotkey", "keys": ["alt", "left"]} in r["acts"] and not r["went"], f"{r['acts']} {r['went']}"), {}),
]



async def run_case(make_brain, text: str, opts: dict) -> dict:
    desk = Desk()
    acts: list[dict] = []
    typed_urls: list[str] = []

    async def run(action, who=""):
        acts.append(action)
        if action.get("type") == "text" and str(action.get("text", "")).startswith("http"):
            typed_urls.append(action["text"])
        return True, None

    async def info(kind):
        return {"now_playing": f"Playing {PLAYING}.", "status": "CPU 12%.", "buttons": "Your buttons: Snip."}.get(kind, "")

    a = Assistant(run, info, lambda: BUTTONS, desk=desk, events=lambda e: None)
    a.brain = make_brain()
    tasks: list[str] = []
    screen: list[str] = []

    class Eyes:
        async def ready(self):
            return True

    a.eyes = Eyes()

    async def agent_run(task, state=None):
        tasks.append(task)
        return {"ok": True, "say": "(did the screen task)", "acts": []}

    async def look(question, frame=None, ocr=True):
        screen.append(question)
        return {"ok": True, "say": "(looked)", "acts": []}

    async def chat(op, name, text, app=""):
        tasks.append(f"send \u201C{text}\u201D to {name}" if op == "send" else f"open the chat with {name}")
        return {"ok": True, "say": "(chat)", "acts": [{"icon": "chat", "text": name, "ok": True}]}

    a.screen_agent.run = agent_run
    a.screen_agent.look = look
    a._chat = chat
    cancelled: list = []
    if opts.get("timer"):
        a.timers.add(1800, "Check the oven")
    real_cancel = a.timers.cancel

    def cancel(label=None):
        gone = real_cancel(label)
        cancelled.extend(gone)
        return gone
    a.timers.cancel = cancel
    started = {t["id"] for t in a.timers.list()}
    t0 = time.perf_counter()
    try:
        out = await a.ask(text, "", ctx=dict(opts.get("ctx") or CTX), source="voice")
    except Exception as e:  # noqa: BLE001
        out = {"ok": False, "say": f"CRASH {type(e).__name__}: {e}"}
    took = time.perf_counter() - t0
    timers = [t for t in a.timers.list() if t["id"] not in started]
    for t in a.timers.list():
        a.timers.cancel(t["label"])
    return {"out": out, "acts": acts, "went": desk.went, "closed": desk.closed, "clicked": desk.clicked,
            "tasks": tasks, "screen": screen, "timers": timers, "cancelled": cancelled, "typed_urls": typed_urls,
            "took": took}


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llama", help="a llama.cpp server URL (OpenAI API) instead of Ollama")
    ap.add_argument("--model", default="", help="an Ollama model (default: the one DeskMat picks)")
    ap.add_argument("--only", default="", help="case numbers, e.g. 1,5,9")
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--budget", type=float, default=0, help="stop after this many seconds (0 = no limit)")
    ap.add_argument("--report", default="", help="append results to this file (JSON lines)")
    args = ap.parse_args()
    if args.llama:
        def make_brain():
            return LlamaBrain(args.llama)
    else:
        from deskmat.assistant.vision import Eyes, LocalBrain

        def make_brain():
            return Eyes(LocalBrain(model=args.model))
    only = {int(x) for x in args.only.split(",") if x.strip()}
    begun, passed, total = time.perf_counter(), 0, 0
    for n, (text, check, opts) in enumerate(CASES, 1):
        if (only and n not in only) or n < args.start:
            continue
        if args.budget and time.perf_counter() - begun > args.budget:
            print(f"NEXT {n}")
            break
        r = await run_case(make_brain, text, opts)
        why = check(r) or ""
        if not why and r["tasks"] and not opts.get("tasks_ok"):
            why = f"asked for a screen task nobody wanted: {r['tasks']}"      # each one costs ~10 s of looking
        if not why and str(r["out"].get("say", "")).startswith("CRASH"):
            why = r["out"]["say"]
        total += 1
        passed += not why
        line = {"n": n, "text": text, "pass": not why, "why": why, "say": r["out"].get("say", ""),
                "by": r["out"].get("by"), "acts": r["acts"], "went": r["went"], "tasks": r["tasks"],
                "took": round(r["took"], 1)}
        print(("PASS" if not why else "FAIL"), n, text, "->", (why or r["out"].get("say", ""))[:160], f"[{r['took']:.1f}s]",
              flush=True)
        if args.report:
            with open(args.report, "a", encoding="utf-8") as f:
                f.write(json.dumps(line, ensure_ascii=False) + "\n")
    else:
        print("NEXT end")
    print(f"{passed}/{total} passed")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
