"""Switching to open windows and tabs, new tabs, clicking and typing, "show me where", follow-ups and stopping —
with a fake desktop (the real one is Windows UI Automation)."""
import asyncio
import json

from deskmat.assistant import Assistant, matcher
from deskmat.assistant.places import best, score

from test_assistant import BUTTONS, FakeAI, NoAI, go

TABS = [
    {"kind": "tab", "name": "Taarak Mehta Ka Ooltah Chashmah Ep 4123 - YouTube", "app": "Chrome", "hwnd": 10, "id": 1},
    {"kind": "tab", "name": "ChatGPT", "app": "Chrome", "hwnd": 10, "id": 2, "selected": True},
    {"kind": "window", "name": "Taarak Mehta Ka Ooltah Chashmah Ep 4123 - YouTube", "app": "Chrome", "hwnd": 10,
     "exe": "chrome.exe"},
    {"kind": "window", "name": "main.py - DeskMat - Visual Studio Code", "app": "VS Code", "hwnd": 20, "exe": "code.exe"},
    {"kind": "window", "name": "WhatsApp", "app": "WhatsApp", "hwnd": 30, "exe": "whatsapp.exe"},
]
ELEMS = [
    {"id": 101, "role": "button", "name": "Subscribe", "value": "", "box": (100, 100, 180, 130)},
    {"id": 102, "role": "text field", "name": "Type a message", "value": "", "box": (10, 500, 600, 530)},
    {"id": 103, "role": "button", "name": "Send", "value": "", "box": (610, 500, 640, 530)},
    {"id": 104, "role": "link", "name": "Settings", "value": "", "box": (10, 10, 80, 30)},
]


class FakeDesk:
    def __init__(self, items=TABS, elems=ELEMS):
        self.items, self.elems = items, elems
        self.went, self.clicked, self.typed, self.lit, self.brought = [], [], [], [], []

    async def places(self):
        return self.items

    async def find_place(self, d):
        scored = sorted(((score(d, i), i) for i in self.items), key=lambda x: -x[0])
        return scored[0][1], scored[0][0], []

    async def go(self, item):
        self.went.append(item)
        return True

    async def browser(self):
        return 10

    async def bring(self, hwnd):
        self.brought.append(hwnd)

    async def look(self, hwnd):
        return self.elems

    async def find(self, hwnd, target):
        t = target.lower()
        return next((e for e in self.elems if t in e["name"].lower()), None)

    async def field(self, hwnd, target):
        fields = [e for e in self.elems if e["role"] == "text field"]
        if target:
            return next((e for e in fields if target.lower().split()[0] in e["name"].lower()), None)
        return fields[0] if fields else None

    async def click(self, e):
        self.clicked.append(e["name"])
        return True

    async def click_at(self, box):
        self.clicked.append(box)

    async def type_into(self, e, text):
        self.typed.append((e["name"], text))
        return True

    async def find_text(self, hwnd, target):
        return (1, 2, 3, 4) if target == "agree to terms" else None

    async def playing_title(self):
        return "Taarak Mehta Ka Ooltah Chashmah Ep 4123"

    def highlight(self, box, label="", seconds=4.0):
        self.lit.append((box, label))

    async def picture(self, hwnd, elems):
        return "BASE64"


async def _fake_find_open(self, name, kind=None):
    import re

    from deskmat.assistant.places import words
    want = words(name)
    for i in self.items:
        if kind and i["kind"] != kind:
            continue
        hay = (i["name"] if i["kind"] == "tab" else f"{i['name']} {i['app']}").lower()
        if want and all(w in re.findall(r"[a-z0-9]+", hay) for w in want):
            return i
    return None


FakeDesk.find_open = _fake_find_open


def make(ai=None, desk=None):
    ran = []

    async def run(action, who=""):
        ran.append(action)
        return True, None

    async def info(kind):
        return "ok"

    events = []
    a = Assistant(run, info, lambda: BUTTONS, ai or NoAI(), desk=desk or FakeDesk(), events=events.append)
    a.events = events.append
    return a, ran, events


CTX = {"app": "WhatsApp", "title": "Mum", "hwnd": 30}


# ---- matching descriptions --------------------------------------------------------------------------
def test_descriptions_find_the_right_window_or_tab():
    assert best("the tab where chatgpt is open", TABS)[0]["name"] == "ChatGPT"
    assert best("where tmkoc is running", TABS)[0]["id"] == 1
    assert best("my deskmat code", TABS)[0]["app"] == "VS Code"
    assert best("spotify", TABS)[1] < 0.5


# ---- the matcher -------------------------------------------------------------------------------------
def test_matcher_understands_the_new_commands():
    m = matcher.match
    assert m("go to the tab where chatgpt is open") == [("go_to", {"description": "tab where chatgpt is open"})]
    assert m("get me there where chatgpt open") == [("go_to", {"description": "chatgpt open"})]
    assert m("take me back to tmkoc") == [("go_to", {"description": "tmkoc"})]
    assert m("switch to the youtube tab") == [("go_to", {"description": "youtube tab"})]
    assert m("where is tmkoc running") == [("go_to", {"description": "tmkoc"})]
    assert m("open new tab") == [("new_tab", {"url": ""})]
    assert m("open github in a new tab") == [("new_tab", {"url": "github"})]
    assert m("click the subscribe button") == [("click", {"target": "subscribe"})]
    assert m("type hello there in the search box and press enter") == [
        ("type_into", {"text": "hello there", "field": "search box", "enter": True})]
    assert m("show me where the settings button is") == [("show_where", {"target": "settings"})]
    assert m("where is the settings button") == [("show_where", {"target": "settings"})]
    assert m("scroll down") == [("scroll", {"direction": "down"})]
    assert m("go to the top of the page") == [("scroll", {"direction": "top"})]
    assert m("never mind") == [("hush", {})]
    # play / pause mean what they say, from any window
    assert m("pause") == [("media", {"op": "pause"})] and m("resume the music") == [("media", {"op": "play"})]
    assert m("play pause") == [("media", {"op": "play_pause"})]
    # these stay what they were
    assert m("go to sleep") == [("pc_power", {"op": "sleep"})]
    assert m("go back to the previous song") == [("media", {"op": "prev"})]
    assert m("select all") == [("press_keys", {"keys": ["ctrl", "a"]})]
    assert m("type hello in hindi") == [("type_text", {"text": "hello in hindi", "enter": False})]


# ---- open switches instead of opening again ------------------------------------------------------------
def test_open_switches_to_what_is_already_open():
    a, ran, _ = make()
    out = go(a.ask("open whatsapp"))
    assert a.desk.went and a.desk.went[-1]["app"] == "WhatsApp" and ran == [] and out["ok"]
    out = go(a.ask("open youtube"))
    assert a.desk.went[-1]["kind"] == "tab" and ran == [] and "YouTube" in out["say"]
    out = go(a.ask("open spotify"))                 # not open: opens it
    assert ran and ran[-1]["type"] in ("open_url", "launch", "window")


def test_search_reuses_the_sites_tab():
    a, ran, _ = make()
    go(a.ask("play lofi on youtube"))
    assert a.desk.went[-1]["id"] == 1
    assert ran[0] == {"type": "hotkey", "keys": ["ctrl", "l"]}
    assert ran[1]["type"] == "text" and "youtube.com/results" in ran[1]["text"] and ran[1]["enter"]


def test_go_to_by_description_and_by_whats_playing():
    a, ran, _ = make()
    out = go(a.ask("take me to the tab where chatgpt is open"))
    assert a.desk.went[-1]["name"] == "ChatGPT" and out["ok"]
    out = go(a.ask("switch to tmkoc"))              # not an app: the open tab with it
    assert a.desk.went[-1]["id"] == 1 and out["ok"]
    out = go(a.ask("go to the tab that's playing"))
    assert "Taarak" in a.desk.went[-1]["name"]
    out = go(a.ask("switch to the photoshop window"))
    assert not out["ok"] and out["card"]["title"] == "Open right now"


def test_new_tab_goes_to_the_browser_first():
    a, ran, _ = make()
    go(a.ask("open a new tab"))
    assert a.desk.brought == [10] and ran == [{"type": "hotkey", "keys": ["ctrl", "t"]}]
    go(a.ask("open github.com in a new tab"))
    assert ran[-1] == {"type": "text", "text": "https://github.com", "enter": True}


# ---- clicking, typing, pointing -----------------------------------------------------------------------
def test_click_type_and_show_where():
    a, ran, events = make()
    out = go(a.ask("click subscribe", ctx=CTX))
    assert a.desk.clicked == ["Subscribe"] and out["ok"] and any(e["t"] == "step" for e in events)
    out = go(a.ask("type hi mum in the message box and press enter", ctx=CTX))
    assert a.desk.typed == [("Type a message", "hi mum")] and ran[-1] == {"type": "hotkey", "keys": ["enter"]}
    out = go(a.ask("show me where the settings button is", ctx=CTX))
    assert a.desk.lit[-1] == ((10, 10, 80, 30), "settings") and out["ok"]
    out = go(a.ask("click agree to terms", ctx=CTX))       # not in the accessibility tree: found by OCR
    assert a.desk.clicked[-1] == (1, 2, 3, 4)
    out = go(a.ask("click the purple elephant", ctx=CTX))
    assert not out["ok"] and "couldn't find" in out["say"]


def test_sensitive_clicks_ask_first():
    a, ran, _ = make()
    out = go(a.ask("click send", ctx=CTX))
    assert out["confirm"] and a.desk.clicked == []
    out = go(a.confirm(out["confirm"]["token"], True))
    assert a.desk.clicked == ["Send"] and out["ok"]


def test_a_reply_goes_into_the_open_chat_and_asks_before_sending():
    a, ran, events = make()
    out = go(a.ask("reply ok to this chat", ctx=CTX))
    # written into the message box (found by its name), then it asks; Enter only after the yes
    assert out["confirm"] and out["confirm"]["text"].startswith("Send \u201Cok\u201D")
    assert {"type": "text", "text": "ok", "enter": False} in ran and {"type": "hotkey", "keys": ["enter"]} not in ran
    out = go(a.confirm(out["confirm"]["token"], True))
    assert ran[-1] == {"type": "hotkey", "keys": ["enter"]} and out["ok"]


def test_screen_tools_only_when_the_request_needs_them():
    seen = []

    class SpyAI(FakeAI):
        async def chat(self, messages, tools, **kw):
            seen.append({t["function"]["name"] for t in tools})
            return await super().chat(messages, tools, **kw)
    a, _, _ = make(SpyAI([{"content": "Sure.", "tool_calls": []}]))
    go(a.ask("make it cosy in here tonight"))
    go(a.ask("subscribe to this channel for me", ctx=CTX))
    assert "click" not in seen[0] and "click" in seen[1]


# ---- follow-ups and stopping ---------------------------------------------------------------------------
def test_more_and_less_follow_up():
    a, ran, _ = make()
    go(a.ask("volume up"))
    go(a.ask("more"))
    go(a.ask("a bit less"))
    assert [r["op"] for r in ran] == ["up", "up", "down"]


def test_stop_ends_a_running_task():
    class SlowAI:
        async def chat(self, messages, tools, **kw):
            await asyncio.sleep(0.2)
            return {"content": "", "tool_calls": [{"name": "look", "arguments": {}}]}

    a, _, _ = make(SlowAI())

    async def scene():
        task = asyncio.create_task(a.ask("check every setting for me", ctx=CTX))
        await asyncio.sleep(0.05)
        stopped = await a.ask("stop")
        return stopped, await task
    stopped, out = go(scene())
    assert stopped["say"] == "Stopped." and out["say"] == "Stopped." and not a.busy


def test_follow_up_context_reaches_the_ai():
    ai = FakeAI([{"content": "Sure.", "tool_calls": []}, {"content": "Done.", "tool_calls": []}])
    a, _, _ = make(ai)
    go(a.ask("make it cosy in here"))
    seen = []

    class Spy(FakeAI):
        async def chat(self, messages, tools, **kw):
            seen.extend(messages)
            return {"content": "Ok.", "tool_calls": []}
    a.ai = Spy([])
    go(a.ask("and the other one too"))
    assert any(m.get("content") == "make it cosy in here" for m in seen)


def test_spoken_text_is_cleaned_up():
    import importlib.util
    import pathlib
    path = pathlib.Path(__file__).parents[1] / "deskmat" / "platform" / "windows" / "speech.py"
    spec = importlib.util.spec_from_file_location("speech_only", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.clean("\u2705 Done \u2022 see https://x.com/a") == "Done see a link"
    assert len(mod.clean("word. " * 100)) <= 262


# ---- from the log of 20 Dec: what the small AI got wrong -------------------------------------------------
def test_phrases_from_the_log_are_built_in_now():
    m = matcher.match
    assert m("Play media") == [("media", {"op": "play"})]
    assert m("Close all tips") == [("close_tabs", {})]
    assert m("Close the original folder") == [("close", {"name": "original folder", "all": False})]
    assert m("Close all the folders") == [("close", {"name": "folders", "all": True})]
    assert m("Close current file") == [("press_keys", {"keys": ["ctrl", "w"]})]
    assert m("Close media. Close media") == [("media", {"op": "pause"})]
    assert m("Go back to next video") == [("media", {"op": "next"})]
    assert m("Set keyboard light at level 3") == [("keyboard_light", {"level": 3})]
    assert m("Start any of the video") == [("open_result", {"n": 1, "kind": "video"})]
    assert m("close it") == [("pc_window", {"op": "close"})]


FOLDERS = TABS + [
    {"kind": "window", "name": "Resume", "app": "File Explorer", "hwnd": 41, "exe": "explorer.exe"},
    {"kind": "window", "name": "Downloads", "app": "File Explorer", "hwnd": 42, "exe": "explorer.exe"},
    {"kind": "window", "name": "Original", "app": "File Explorer", "hwnd": 43, "exe": "explorer.exe"},
]


def test_closing_folders_and_apps_by_name():
    desk = FakeDesk(FOLDERS)
    closed = []

    async def close(hwnd):
        closed.append(hwnd)
    desk.close = close
    a, _, _ = make(desk=desk)
    out = go(a.ask("close the resume folder"))
    assert closed == [41] and out["ok"]
    out = go(a.ask("close all the folders"))            # three of them: asks first
    assert out["confirm"] and closed == [41]
    go(a.confirm(out["confirm"]["token"], True))
    assert closed == [41, 41, 42, 43]
    out = go(a.ask("close whatsapp"))
    assert closed[-1] == 30
    out = go(a.ask("close photoshop"))
    assert not out["ok"]


def test_the_ai_saying_it_did_something_it_didnt():
    a, _, _ = make(FakeAI([{"content": "All folders closed.", "tool_calls": []}]))
    out = go(a.ask("make the folders go away somehow"))
    assert not out["ok"] and "couldn't" in out["say"]


# ---- the screen agent: looks, picks a numbered box, acts, checks ------------------------------------------------
class FakeBrain:
    """The planning model: answers each request with the next plan, and keeps what it was shown."""

    def __init__(self, plans, ok=True):
        self.plans, self.ok, self.prompts = list(plans), ok, []

    async def ready(self):
        return self.ok

    async def ask(self, system, text, image, schema, max_tokens=300):
        self.prompts.append(text)
        return self.plans.pop(0) if self.plans else {"steps": [{"do": "say", "text": "Okay."}], "say": "Okay."}


def screen_plan(task):
    return {"steps": [{"do": "screen", "task": task}], "say": ""}


class FakeEyes:
    """A vision model that answers like Qwen3-VL does in OpenSky's protocol: the sort, then JSON steps in 0-1000
    coordinates, or "[x,y]" for pointing. Keeps every request so tests can check what reached it."""

    def __init__(self, answers, ok=True, kind="task"):
        self.answers, self.ok, self.kind, self.seen = list(answers), ok, kind, []

    async def ready(self):
        return self.ok

    async def name(self):
        return "qwen3-vl:2b-instruct (this PC)"

    async def chat(self, messages, fmt=None, max_tokens=384):
        self.seen.append((messages, fmt, max_tokens))
        if fmt is not None and "kind" in fmt.get("properties", {}):
            return '{"kind": "%s"}' % self.kind
        if fmt is not None and fmt.get("title") == "controls":
            if getattr(self, "by_list", None):              # answers for the controls-first round, when given
                nxt = self.by_list.pop(0)
                return nxt if isinstance(nxt, str) else json.dumps(nxt)
            return '{"answer": "", "steps": [{"action": "look"}]}'      # these tests are about the picture
        if self.answers:
            nxt = self.answers.pop(0)
            return nxt if isinstance(nxt, str) else json.dumps(nxt)
        return '{"answer": "Done", "steps": []}'

    async def ask(self, system, text, image, schema, max_tokens=300):
        return {}


SCREEN = (0, 0, 1000, 800)


def _observing(desk, ocr=()):
    from PIL import Image

    async def observe(hwnd, whole_screen=False, ocr_on=True, **kw):
        desk.observed = getattr(desk, "observed", 0) + 1
        return {"img": Image.new("RGB", (2000, 1600), (30, 30, 30)), "box": SCREEN, "elems": desk.elems,
                "ocr": list(ocr)}

    async def wheel(box, d, n=None):
        desk.wheeled = (d, n)

    async def click_point(x, y, kind="click"):
        desk.clicked.append((x, y, kind))
    desk.observe, desk.wheel, desk.click_point = observe, wheel, click_point
    return desk


def test_what_reaches_the_vision_model():
    from deskmat.assistant.agent import encode, hints, marker, to_screen
    from PIL import Image
    b64, size = encode(Image.new("RGB", (2560, 1600)))
    assert max(size) == 1440 and size == (1440, 900)            # OpenSky's size; nothing drawn on it
    h = hints(ELEMS, SCREEN)
    assert h.startswith("Untrusted screen data only") and '["button", "Subscribe", 140, 144]' in h
    assert to_screen(SCREEN, 500, 500) == (500, 400)
    assert marker("[412, 87]") == (412, 87) and marker("[(10,20)]") == (10, 20) and marker("nothing") is None
    assert marker('{"bbox_2d": [100, 100, 200, 300]}') == (150, 200)


def test_agent_does_a_task_by_looking():
    eyes = FakeEyes([
        {"answer": "", "steps": [{"action": "click", "x": 320, "y": 640, "effect": "none"},
                                 {"action": "type", "text": "on my way", "effect": "none"},
                                 {"action": "press", "text": "enter", "effect": "send"}]},
        {"answer": "Replied \u201Con my way\u201D to Mum.", "steps": []},
    ])
    desk = _observing(FakeDesk())
    a, ran, events = make(desk=desk)
    a.eyes = eyes
    a.tools.ctx = CTX
    out = go(a.screen_agent.run("reply on my way to this chat"))
    # the click ran (it changes the screen, so the rest waits for a new look) ...
    assert desk.clicked == [(320, 512, "click")]
    msgs, fmt, _ = eyes.seen[2]                    # [0] is the question/task sort, [1] the controls-first round
    assert fmt["required"] == ["answer", "steps"]
    assert any(m.get("role") == "system" and "Coordinates are normalized to 1000" in m["content"] for m in msgs)
    assert out["ok"] and "Replied" in out["say"] and out["by"] == "ai"


def test_agent_asks_before_sending_and_then_carries_on():
    eyes = FakeEyes([
        {"answer": "", "steps": [{"action": "type", "text": "on my way", "effect": "none"},
                                 {"action": "press", "text": "enter", "effect": "send"}]},
        {"answer": "Sent.", "steps": []},
    ])
    desk = _observing(FakeDesk())
    a, ran, events = make(desk=desk)
    a.eyes = eyes
    a.tools.ctx = CTX
    out = go(a.screen_agent.run("reply on my way to this chat"))
    assert ran == [{"type": "text", "text": "on my way", "enter": False}]   # typed; the send waits for an OK
    assert out["confirm"]
    out = go(a.confirm(out["confirm"]["token"], True))
    assert ran[-1] == {"type": "hotkey", "keys": ["enter"]} and out["ok"] and out["say"] == "Sent."


def test_only_the_newest_screenshot_stays_in_the_conversation():
    eyes = FakeEyes([
        {"answer": "", "steps": [{"action": "scroll", "dy": 600, "effect": "none"}]},
        {"answer": "", "steps": [{"action": "click", "x": 100, "y": 100, "effect": "none"}]},
        {"answer": "Subscribed.", "steps": []},
    ])
    desk = _observing(FakeDesk())
    a, _, _ = make(desk=desk)
    a.eyes = eyes
    a.tools.ctx = CTX
    out = go(a.screen_agent.run("subscribe to this channel for me"))
    last_msgs = eyes.seen[-1][0]
    assert sum(1 for m in last_msgs if m.get("images")) == 1
    assert desk.wheeled == ("down", 5) and desk.clicked[-1] == (100, 80, "click") and out["say"] == "Subscribed."


def test_agent_stops_when_repeating_and_falls_back_without_eyes():
    same = {"answer": "", "steps": [{"action": "click", "x": 500, "y": 500, "effect": "none"}]}
    eyes = FakeEyes([same, same, same])
    a, _, _ = make(desk=_observing(FakeDesk()))
    a.eyes = eyes
    a.tools.ctx = CTX
    out = go(a.screen_agent.run("change the settings for me"))
    assert "can't tell if it's finished" in out["say"] and len(a.desk.clicked) == 1
    # no vision model: the old way (Windows' names only, with the text AI)
    ai = FakeAI([{"content": "Sure.", "tool_calls": []}])
    a, _, _ = make(ai, desk=_observing(FakeDesk()))
    a.eyes = FakeEyes([], ok=False)
    go(a.ask("subscribe to this channel for me", ctx=CTX))
    assert ai.seen


def test_questions_about_the_screen_get_a_look_not_clicks():
    eyes = FakeEyes(["It's a WhatsApp chat with Mum; she asks if you're coming."], kind="question")
    desk = _observing(FakeDesk(), ocr=[("Mum: are you coming?", (20, 300, 300, 320))])
    a, _, _ = make(desk=desk)
    a.eyes, a.brain = eyes, FakeBrain([screen_plan("what is mum asking")])
    out = go(a.ask("what is mum asking me", ctx=CTX))
    msgs, fmt, _ = eyes.seen[-1]
    assert fmt is None and msgs[-1]["images"] and "Mum: are you coming?" in msgs[-1]["content"]
    assert out["ok"] and "Mum" in out["say"] and desk.clicked == []


def test_summarise_uses_the_vision_model_with_the_screenshot():
    eyes = FakeEyes(["\u2022 A YouTube video page\n\u2022 Taarak Mehta episode 4123 is playing\n\u2022 1.2M views"])
    desk = _observing(FakeDesk(), ocr=[("Taarak Mehta Ka Ooltah Chashmah Ep 4123", (10, 10, 300, 30))])
    a, _, _ = make(desk=desk)
    a.eyes = eyes
    out = go(a.ask("summarise the current screen", ctx=CTX))
    msgs, fmt, _ = eyes.seen[-1]
    assert msgs[-1]["images"] and "Summarise" in msgs[-1]["content"] and "Taarak Mehta" in msgs[-1]["content"]
    assert out["card"]["body"].startswith("\u2022 A YouTube") and len(out["card"]["body"]) > 60


def test_click_and_show_where_point_with_the_vision_model():
    eyes = FakeEyes(["[100, 100]", "[250,500]"])
    desk = _observing(FakeDesk())
    a, _, _ = make(desk=desk)
    a.eyes = eyes
    out = go(a.ask("click the gear icon", ctx=CTX))
    assert out["ok"] and desk.clicked[-1] == (92, 72, 108, 88)          # a small box round (100, 80)
    msgs, fmt, maxt = eyes.seen[0]
    assert fmt is None and maxt == 80 and "Point to the center of the gear" in msgs[0]["content"]
    out = go(a.ask("where is the purple elephant", ctx=CTX))
    assert out["ok"] and desk.lit[-1][0] == (242, 392, 258, 408)


def test_vision_json_is_read_even_when_wrapped():
    from deskmat.assistant.vision import parse_json
    assert parse_json('```json\n{"action": "done"}\n```') == {"action": "done"}
    assert parse_json('Sure! {"action": "click", "mark": 3} hope that helps') == {"action": "click", "mark": 3}
    assert parse_json("no json") == {}


# ---- the planner: any phrasing, with the list of what's open -------------------------------------------------
PLAYING = "Taarak Mehta Ka Ooltah Chashmah Ep 4123"


def _planning(plans):
    desk = FakeDesk()

    async def playing_title():
        return PLAYING
    desk.playing_title = playing_title
    a, ran, events = make(desk=desk)
    a.brain = FakeBrain(plans)
    return a, ran, desk


def test_misheard_requests_land_on_whats_open():
    # "take me where the target is running" (TMKOC, misheard): the model sees the tab list, with what's playing
    a, ran, desk = _planning([{"steps": [{"do": "switch", "ref": "w2"}], "say": "Here's TMKOC."}])
    out = go(a.ask("I won't take where the target is running", ctx=CTX))
    prompt = a.brain.prompts[0]
    assert "Taarak Mehta" in prompt and "(playing)" in prompt and "WhatsApp" in prompt
    assert "w1 WhatsApp window: WhatsApp (in front)" in prompt              # the window in front comes first
    assert out["ok"] and desk.went[-1]["kind"] == "tab" and "Taarak" in desk.went[-1]["name"]


def test_a_plan_with_several_steps_runs_in_order():
    a, ran, desk = _planning([{"steps": [
        {"do": "switch", "ref": "w1"}, {"do": "window", "ref": "w1", "op": "maximize"},
        {"do": "volume", "level": 30}, {"do": "media", "op": "pause"}], "say": "WhatsApp is big; volume 30; paused."}])
    out = go(a.ask("make maximum scan in whatsapp and turn it down and stop the video", ctx=CTX))
    # the answer says what actually ran, not the sentence the model wrote before anything ran
    assert out["ok"] and "Volume 30%" in out["say"] and "Paused" in out["say"] and "big" not in out["say"]
    assert {"type": "window", "op": "toggle_maximize"} in ran and {"type": "volume", "op": "set", "value": 30} in ran
    assert {"type": "media", "op": "pause"} in ran


def test_a_name_that_finds_nothing_goes_to_the_planner():
    a, ran, desk = _planning([{"steps": [{"do": "switch", "ref": "w2"}], "say": "Here's TMKOC."}])
    out = go(a.ask("switch to tmk oc thing", ctx=CTX))
    assert a.brain.prompts and "built-in command found nothing" in a.brain.prompts[0] and out["ok"]


def test_simple_commands_never_wait_for_the_planner():
    a, ran, desk = _planning([])
    go(a.ask("volume 30"))
    go(a.ask("pause"))
    assert a.brain.prompts == [] and [r["type"] for r in ran] == ["volume", "media"]


def test_a_new_request_stops_a_running_task():
    class SlowEyes(FakeEyes):
        async def chat(self, messages, fmt=None, max_tokens=384):
            await asyncio.sleep(0.2)
            if fmt is not None and "kind" in fmt.get("properties", {}):
                return '{"kind": "task"}'
            return '{"answer": "", "steps": [{"action": "wait", "effect": "none"}]}'
    a, ran, desk = _planning([{"steps": [{"do": "volume", "level": 20}], "say": "Volume 20."}])
    _observing(desk)
    a.eyes = SlowEyes([])
    a.tools.ctx = CTX

    async def scene():
        first = asyncio.create_task(a.screen_agent.run("go through all the settings for me"))
        await asyncio.sleep(0.1)
        second = await a.ask("volume 20")
        return await first, second
    first, second = go(scene())
    assert first["say"] == "Stopped." and second["ok"]
