"""Regression tests for the assistant audit (Dec 2026): each one is a mistake seen in a real log or with the real
model (Qwen3-VL 2B), and the fix that stops it coming back. No model is needed: plans are given as the model
gave them."""
import asyncio

from deskmat.assistant import Assistant, matcher
from deskmat.assistant.lang import gloss, is_foreign, reorder
from deskmat.assistant.places import find_element, score
from deskmat.assistant.planner import resolve, review, seconds_in
from deskmat.assistant.tools import as_url

from test_screen_skills import FakeDesk as _FakeDesk


class FakeDesk(_FakeDesk):
    closed: list = []

    async def close(self, hwnd):
        self.closed.append(hwnd)


def go(c):
    return asyncio.run(c)


class Brain:
    """The planning model, giving the plans it gave in the logs."""

    def __init__(self, *plans):
        self.plans, self.prompts = list(plans), []

    async def ready(self):
        return True

    async def ask(self, system, text, image, schema, max_tokens=300):
        self.prompts.append(text)
        return self.plans.pop(0) if self.plans else {"steps": [], "say": ""}

    async def chat(self, msgs, fmt=None, max_tokens=120):
        return "Sure."


def make(*plans, desk=None):
    ran = []

    async def run(action, who=""):
        ran.append(action)
        return True, None

    async def info(kind):
        return "Playing a song."

    a = Assistant(run, info, lambda: [], desk=desk or FakeDesk(), events=lambda e: None)
    a.brain = Brain(*plans)
    return a, ran


# ---- words heard twice, sentence breaks read as web addresses ----------------------------------------------
def test_a_sentence_break_is_not_a_web_address():
    assert as_url("youtube. open youtube") is None and as_url("YouTube.OpenYouTube") is None
    assert as_url("the pcar. amen") is None and as_url("pcar.amen") is None
    assert as_url("github.com") == "https://github.com" and as_url("docs.python.org/3") == "https://docs.python.org/3"
    assert as_url("github dot com") == "https://github.com"
    assert matcher.match("Open YouTube. Open YouTube") == [("open", {"name": "youtube"})]


def test_repeats_and_the_accents_leading_i_are_taken_off():
    assert matcher.dedupe("Close media. Close media") == "Close media."
    assert matcher.dedupe("the Chetan Churi Churi Churi Churi Churi") == "the Chetan Churi"
    assert matcher.match("I'll make it fullscreen") == [("fullscreen", {})]
    assert matcher.match("I ask you to minimize the YouTube screen, not the whole Chrome") == [("press_keys", {"keys": ["esc"]})]
    assert matcher.match("I'll play with you") is None                      # talk stays talk


# ---- phrasings now answered without the AI ---------------------------------------------------------------
def test_new_built_in_phrasings():
    m = matcher.match
    assert m("what time is it")[0][0] == "clock" and m("what's the date today")[0][1] == {"what": "date"}
    assert m("what's the weather in pune") == [("search", {"query": "weather in pune", "site": "google"})]
    assert m("What is in the current screen?") == [("read_screen", {"mode": "describe"})]
    assert m("exit full screen") == [("press_keys", {"keys": ["esc"]})] == m("close full screen")
    assert m("open chrome in a new window") == [("new_window", {"url": ""})]
    assert m("Close reminder") == [("timer_cancel", {"label": ""})] == m("close timer")
    assert m("remind me to drink water") == [("timer_set", {"label": "drink water"})]       # asks how long
    assert m("it is way too bright, i can barely see") == [("set_brightness", {"direction": "down"})]
    assert m("i can barely hear anything") == [("set_volume", {"direction": "up"})]
    assert m("keep brightness at 100") == [("set_brightness", {"level": 100})]
    assert m("leave it here") == [("hush", {})]
    assert m("Turn off the screen please") == [("pc_power", {"op": "display_off"})]
    assert m("search arijit singh concert in a new tab") == [("new_tab", {"url": "arijit singh concert"})]
    assert m("open youtube and play diljit's latest song")[-1] == ("open_result", {"n": 1, "kind": "video", "wait": True})
    assert m("Open Subam Haraniya chat") == [("chat", {"op": "open", "name": "subam haraniya", "app": ""})]
    assert m("open chatgpt") == [("open", {"name": "chatgpt"})]               # not a chat with someone


def test_a_timer_without_a_time_asks_instead_of_guessing():
    a, ran = make()
    out = go(a.ask("set a reminder"))
    assert not out["ok"] and "how long" in out["say"].lower() and a.timers.list() == []


def test_a_message_keeps_its_capitals():
    a, ran = make()
    sent = []

    async def chat(op, name, text, app):
        sent.append((op, name, text))
        return {"ok": True, "say": "Done.", "acts": []}
    a._chat = chat
    go(a.ask("send Hi Riya to shubham haraniya"))
    assert sent == [("send", "shubham haraniya", "Hi Riya")]


# ---- the planner's usual mistakes, put right before anything runs ---------------------------------------------
def test_review_turns_open_into_close_when_close_was_said():
    steps, q = review("Close the original folder", [{"do": "open", "name": "Downloads"}])
    assert steps == [{"do": "close", "name": "Downloads"}] and not q


def test_review_drops_what_wasnt_asked_for():
    steps, _ = review("I'm going to sleep, turn everything down", [
        {"do": "volume", "level": 10}, {"do": "type", "text": "Goodnight"}, {"do": "power", "op": "sleep"},
        {"do": "power", "op": "display_off"}, {"do": "keys", "keys": ["alt", "f4"]}])
    assert [s["do"] for s in steps] == ["volume"]
    steps, _ = review("put the pc to sleep", [{"do": "power", "op": "sleep"}])
    assert steps == [{"do": "power", "op": "sleep"}]


def test_review_asks_for_a_time_it_wasnt_given_and_uses_the_time_that_was():
    assert review("Set a reminder", [{"do": "timer", "seconds": 3600, "text": "check the TMKOC movie"}]) == ([], "For how long?")
    steps, _ = review("start a 25 minute focus timer", [{"do": "timer", "seconds": 25}])
    assert steps[0]["seconds"] == 1500
    assert seconds_in("an hour and 10 minutes", 4200) == 4200 and seconds_in("remind me") == 0


def test_review_drops_a_screen_task_that_only_repeats_a_switch():
    steps, _ = review("Get back to that tab where the video is playing right now",
                      [{"do": "switch", "ref": "w23"}, {"do": "screen", "task": "open the video"}])
    assert steps == [{"do": "switch", "ref": "w23"}]
    steps, _ = review("I ask you to make YouTube screen full", [{"do": "screen", "task": "make YouTube screen full"}])
    assert steps[0]["do"] == "window" and steps[0]["op"] == "fullscreen"


def test_review_sends_a_message_with_one_task_after_opening_the_app():
    steps, _ = review("send Hi to shubham haraniya", [
        {"do": "type", "text": "Hi"}, {"do": "screen", "task": "open the chat with Shubham Haraniya"},
        {"do": "switch", "ref": "w3", "name": "WhatsApp"}])
    assert steps == [{"do": "chat", "op": "send", "name": "shubham haraniya", "text": "Hi"}]


def test_review_puts_volume_and_brightness_mixups_right():
    steps, _ = review("keep the brightness at 100", [{"do": "volume", "level": 100}])
    assert steps == [{"do": "brightness", "level": 100}]
    steps, _ = review("it is way too bright", [{"do": "volume", "op": "down"}, {"do": "brightness", "level": 50}])
    assert steps == [{"do": "brightness", "op": "down"}]                  # one change, the right one
    steps, _ = review("open the first video", [{"do": "play_first"}, {"do": "media", "op": "pause"}])
    assert steps == [{"do": "open_result", "n": 1, "kind": "video"}]
    steps, _ = review("switch to the downloads folder", [{"do": "switch", "name": "Downloads"},
                                                         {"do": "window", "op": "maximize"},
                                                         {"do": "open", "name": "Downloads"}])
    assert steps == [{"do": "switch", "name": "Downloads"}]


def test_review_keeps_searches_to_the_words_said():
    steps, _ = review("play arijit singh songs on youtube", [{"do": "search", "site": "youtube",
                                                              "query": "arijit singh concert"}])
    assert steps[0]["query"] == "arijit singh"
    steps, _ = review("lights", [{"do": "say", "text": "Done."}, {"do": "search", "query": "pasta recipes"}])
    assert steps == []


def test_a_ref_copied_from_the_examples_loses_to_the_name():
    refs = {"w1": {"kind": "window", "name": "WhatsApp", "app": "WhatsApp", "hwnd": 30, "tags": ["in front"]},
            "w2": {"kind": "tab", "name": "ChatGPT", "app": "Chrome", "hwnd": 10, "tags": []}}
    assert resolve({"ref": "w1", "name": "ChatGPT"}, refs)["name"] == "ChatGPT"
    assert resolve({"ref": "w2"}, refs)["name"] == "ChatGPT"
    assert resolve({"name": "chat gpt"}, refs)["name"] == "ChatGPT"


def test_the_answer_says_what_happened_not_what_the_model_planned():
    a, ran = make({"steps": [{"do": "search", "query": "Subam Haraniya chat", "site": "whatsapp"}],
                   "say": "Searching for Subam Haraniya chat in WhatsApp."})
    out = go(a.ask("look for subam haraniya chat in whatsapp somewhere"))
    assert "WhatsApp" not in out["say"] and out["say"].startswith("Searching Google")


def test_an_empty_plan_after_review_doesnt_claim_anything():
    a, ran = make({"steps": [{"do": "screen", "task": "make fullscreen"}], "say": "Fullscreen mode is being activated."})
    a.eyes = None
    out = go(a.ask("I'd like the thing done properly"))
    assert not ran and "activated" not in out["say"]


def test_closing_many_windows_asks_first():
    a, ran = make({"steps": [{"do": "close", "name": "WhatsApp"}, {"do": "close", "name": "VS Code"},
                             {"do": "close", "name": "ChatGPT"}], "say": "Closed them."})
    out = go(a.ask("close everything except chrome"))
    assert out.get("confirm") and a.desk.went == [] and "Close 3 windows" in out["say"]


def test_short_noise_is_asked_again_not_acted_on():
    a, ran = make({"steps": [{"do": "switch", "ref": "w1"}], "say": "Here."})
    for noise in ("First in", "Lame it here", "Web site"):
        out = go(a.ask(noise))
        assert not ran and "say it again" in out["say"]
    assert a.brain.prompts == []


def test_phones_cant_click_or_type_on_the_pc():
    a, ran = make()
    out = go(a.ask("click subscribe", who="phone1"))
    assert not out["ok"] and "PC itself" in out["say"] and a.desk.clicked == []
    a.may_drive = lambda who: True                                   # a phone allowed to do everything
    out = go(a.ask("click subscribe", who="phone1", ctx={"app": "Chrome", "title": "x", "hwnd": 10}))
    assert out["ok"]


def test_a_built_in_answer_beats_the_planner_only_talking():
    a, ran = make({"steps": [{"do": "say", "text": "Sorry, I didn't catch that. Could you say it again?"}], "say": "?"})
    out = go(a.ask("close the original folder"))
    assert "original folder" in out["say"]


# ---- matching windows and buttons ----------------------------------------------------------------------------
def test_vague_words_alone_dont_pick_a_window():
    assert score("first video", {"name": "Videos", "app": "File Explorer", "kind": "window"}) < 0.6
    assert score("chatgpt", {"name": "ChatGPT", "app": "Chrome", "kind": "tab"}) >= 0.74


def test_a_button_that_only_looks_a_bit_like_it_isnt_clicked():
    elems = [{"name": "Open Spider profile", "role": "button"}, {"name": "Subscribe", "role": "button"},
             {"name": "Shubham (Person 1)", "role": "button"}]
    assert find_element(elems, "Pandas profile") is None
    assert find_element(elems, "subscribe button")["name"] == "Subscribe"
    assert find_element(elems, "shubham")["name"].startswith("Shubham")


# ---- other languages -------------------------------------------------------------------------------------------
def test_hindi_gujarati_and_hinglish_by_the_word_list():
    assert reorder(gloss("\u0AAC\u0ACD\u0AB0\u0ABE\u0A87\u0A9F\u0AA8\u0AC7\u0AB8 \u0A93\u0A9B\u0AC0 \u0A95\u0AB0\u0ACB")) == "brightness down"
    assert reorder(gloss("youtube pe arijit singh ke gaane chalao")) == "play arijit singh songs on youtube"
    assert is_foreign("youtube pe gaane chalao") and not is_foreign("open youtube")
    a, ran = make()
    heard = []
    a.events = heard.append
    go(a.ask("\u0935\u094D\u0939\u093E\u091F\u094D\u0938\u090F\u092A \u092C\u0902\u0926 \u0915\u0930\u094B"))   # close WhatsApp
    assert {"t": "heard", "text": "close WhatsApp"} in heard and a.brain.prompts == []   # no model was needed


# ---- the vision agent ------------------------------------------------------------------------------------------
def test_the_agent_must_act_before_it_may_say_done():
    from deskmat.assistant.agent import FORMAT, FORMAT_FIRST, STEP_KINDS
    assert FORMAT_FIRST["properties"]["steps"]["minItems"] == 1 and "minItems" not in FORMAT["properties"]["steps"]
    click = next(k for k in STEP_KINDS if "click" in k["properties"]["action"]["enum"])
    assert {"x", "y"} <= set(click["required"])


def test_done_before_anything_was_done_is_not_success():
    from test_screen_skills import FakeEyes, _observing
    desk = _observing(FakeDesk())
    a, ran = make(desk=desk)
    a.eyes = FakeEyes(['{"answer": "Done", "steps": []}'], kind="task")
    a.vision = True
    out = go(a.screen_agent.run("open the chat with Shubham"))
    assert not out["ok"] and "couldn't" in out["say"]


# ---- fitting on a 4 GB GPU ---------------------------------------------------------------------------------------
def test_models_that_dont_fit_a_4gb_gpu_are_skipped():
    from deskmat.assistant.gpu import fits
    assert fits("qwen3-vl:2b-instruct", 1_930_000_000, total=4096)
    assert not fits("qwen3-vl:4b-instruct", 3_300_000_000, total=4096)
    assert not fits("qwen2.5:7b", None, total=4096) and fits("qwen2.5:7b", None, total=12000)
    assert fits("anything", None, total=0)                       # no NVIDIA GPU: it all runs on the CPU anyway


def test_every_ollama_request_uses_the_same_context():
    from deskmat.assistant import gpu, vision
    assert vision.OPTIONS["num_ctx"] == gpu.CONTEXT == 4096


def test_hindi_isnt_heard_by_the_english_model_while_the_indian_one_downloads():
    from deskmat.voice import Whisper
    w = Whisper("small.en", None, "indian")
    w.quick, w.model, w.state, w.accurate_loading = object(), None, "ready", True
    try:
        w.transcribe([0.0] * 16000)
    except RuntimeError as e:
        assert "getting ready" in str(e)
    else:
        raise AssertionError("should have said it isn't ready")


# ---- round 2: speed, speech and other languages ------------------------------------------------------------------
def test_a_task_is_done_from_the_list_of_controls_without_the_picture():
    from test_screen_skills import CTX, FakeEyes, _observing
    desk = _observing(FakeDesk())
    a, ran = make(desk=desk)
    eyes = FakeEyes([], kind="task")
    eyes.by_list = [{"answer": "", "steps": [{"action": "click", "id": 1, "effect": "none"}]},
                    {"answer": "Subscribed.", "steps": []}]
    a.eyes, a.vision, a.context = eyes, True, lambda: CTX
    out = go(a.screen_agent.run("subscribe to this channel"))
    assert desk.clicked == [(140, 115, "click")]                   # the middle of Windows' "Subscribe" button
    assert not getattr(desk, "observed", 0)                        # no screenshot was needed
    assert out["ok"] and out["say"] == "Subscribed."
    assert all(not m.get("images") for msgs, fmt, _ in eyes.seen for m in msgs)


def test_a_picture_task_goes_straight_to_the_picture():
    from test_screen_skills import CTX, FakeEyes, _observing
    desk = _observing(FakeDesk())
    a, ran = make(desk=desk)
    eyes = FakeEyes([{"answer": "", "steps": [{"action": "click", "x": 500, "y": 500, "effect": "none"}]},
                     {"answer": "Done.", "steps": []}], kind="task")
    a.eyes, a.vision, a.context = eyes, True, lambda: CTX
    go(a.screen_agent.run("click the gear icon"))
    assert desk.observed and not any((fmt or {}).get("title") == "controls" for _, fmt, _ in eyes.seen)


def test_never_types_into_a_password_field():
    from deskmat.assistant.safety import is_password
    assert is_password({"role": "text field", "name": "Password"}) and is_password({"password": True})
    assert is_password({"role": "text field", "name": "\u092A\u093E\u0938\u0935\u0930\u094D\u0921"})
    assert not is_password({"role": "text field", "name": "Type a message"})


def test_send_and_delete_are_recognised_in_hindi_and_gujarati():
    from deskmat.assistant.safety import is_sensitive
    for label in ("Send", "\u092D\u0947\u091C\u0947\u0902", "\u0AAE\u0ACB\u0A95\u0AB2\u0ACB", "\u0939\u091F\u093E\u090F\u0902", "bhej do"):
        assert is_sensitive(label), label
    assert not is_sensitive("Search") and not is_sensitive("\u0916\u094B\u091C\u0947\u0902")


def test_a_hindi_message_is_sent_as_said_not_translated():
    a, ran = make()
    sent = []

    async def chat(op, name, text, app):
        sent.append((op, name, text))
        return {"ok": True, "say": "Done.", "acts": []}
    a._chat = chat
    go(a.ask("send \u0928\u092E\u0938\u094D\u0924\u0947 to riya"))
    assert a.brain.prompts == [] and sent == [("send", "riya", "\u0928\u092E\u0938\u094D\u0924\u0947")]


def test_the_name_fixer_doesnt_eat_the_next_word():
    from deskmat.voice import fix_names
    v = ["Shubham Haraniya", "Shubham"]
    assert fix_names("Shubham Haraniya, High Message,", v) == "Shubham Haraniya, High Message,"
    assert fix_names("Open Subam Haraniya chat", v) == "Open Shubham Haraniya chat"


def test_searching_inside_whatsapp_isnt_a_google_search():
    assert matcher.match("search vidhan in whatsapp") == [("chat", {"op": "search", "name": "vidhan", "text": "", "app": "whatsapp"})]
    assert matcher.match("can you search a person's name in whatsapp?")[0][0] == "help_chat"
    assert matcher.match("search python in google") == [("search", {"query": "python", "site": "google"})]


def test_window_labels_become_speech_hints():
    from deskmat.island import labels_for_hints
    elems = [{"role": "list item", "name": "Vidhan IITJ, See you at 6, 10:42 pm"}, {"role": "button", "name": "Search"},
             {"role": "text field", "name": "Type a message"}, {"role": "button", "name": "\u092D\u0947\u091C\u0947\u0902"},
             {"role": "link", "name": "A very long link name that goes on and on and on"}]
    names = labels_for_hints(elems)
    assert "Vidhan IITJ" in names and "Search" in names and not any("long link" in n for n in names)


def test_a_vague_built_in_match_goes_to_the_ai_instead_of_the_closest_window():
    # "open LinkedIn in New Chrome window" switched to a "New tab" as the "closest match"
    desk = FakeDesk(items=[{"kind": "tab", "name": "New tab", "app": "Chrome", "hwnd": 10, "id": 1},
                           {"kind": "window", "name": "New tab - Google Chrome", "app": "Chrome", "hwnd": 10, "exe": "chrome.exe"}])
    a, ran = make({"steps": [{"do": "new_window", "name": "LinkedIn"}], "say": "Opening LinkedIn in a new window."},
                  desk=desk)
    out = go(a.ask("open linkdin in the chrome thing"))
    assert desk.went == [] or "Closest" not in out["say"]
    assert a.brain.prompts                                          # the AI decided, with the window list


def test_new_window_phrasings():
    m = matcher.match
    assert m("Open LinkedIn in New Chrome window") == [("new_window", {"url": "linkedin"})]
    assert m("open new chrome window") == [("new_window", {"url": ""})]
    assert m("Open GitHub in the new Chrome window, not in the same window") == [("new_window", {"url": "github"})]
    assert m("Start First Video") == [("open_result", {"n": 1, "kind": "video"})] == m("click on the first video")


def test_search_uses_the_site_in_front_and_open_first_result():
    from deskmat.assistant.tools import Tools
    t = Tools(lambda: [])
    t.ctx = {"app": "Chrome", "title": "Amazon.in : badminton shoes"}
    assert "amazon.in/s?k=badminton" in t.t_search({"query": "badminton shoes"}).actions[0]["url"]
    t.ctx = {"app": "Chrome", "title": "ChatGPT"}
    assert "google.com" in t.t_search({"query": "badminton shoes"}).actions[0]["url"]
    m = matcher.match
    assert m("search, badminton shoes for men") == [("search", {"query": "badminton shoes for men"})]
    assert m("Open First Site") == [("open_result", {"n": 1, "kind": None})] == m("open the first result")
    assert m("first site in the current screen") == [("open_result", {"n": 1, "kind": None})]
    # a follow-up may use words from the request before; a site nobody named becomes the one in front
    steps, _ = review("in Amazon", [{"do": "search", "query": "badminton shoes for men", "site": "Amazon"}],
                      context="search badminton shoes for men")
    assert steps and steps[0]["query"] == "badminton shoes for men"
    steps, _ = review("there is one like DKTown Sports, find it", [{"do": "search", "query": "DKTown Sports", "site": "youtube"}],
                      front="amazon")
    assert steps[0]["site"] == "amazon"


def test_logs_0300_amazon_search_back_and_shorts():
    # "In Amazon search, badminton shoes for men": the model wrote "Amazon.in" and added an open_first nobody asked for
    steps, _ = review("In Amazon search, badminton shoes for men",
                      [{"do": "search", "query": "badminton shoes for men", "site": "Amazon.in"}, {"do": "open_first"}],
                      front="youtube")
    assert steps == [{"do": "search", "query": "badminton shoes for men", "site": "amazon"}]
    # play_first stays when they said play
    steps, _ = review("open youtube and play coldplay's newest song",
                      [{"do": "search", "site": "youtube", "query": "coldplay newest song"}, {"do": "play_first"}])
    assert [s["do"] for s in steps] == ["search", "open_result"] and steps[1]["kind"] == "video"
    m = matcher.match
    for said in ("go back", "Go back", "press back", "back", "go back a page"):
        assert m(said) == [("press_keys", {"keys": ["alt", "left"]})], said
    assert m("go back to whatsapp") != [("press_keys", {"keys": ["alt", "left"]})]
    assert m("scroll down mode") == m("scroll down")


def test_hey_buddy_wakes_too():
    from deskmat import voice as v
    assert v.wake_rest("Hey buddy") == "" == v.wake_rest("Buddy.") == v.wake_rest("Hey, buddy.")
    assert v.wake_rest("Heyy buddy, open YouTube.") == "open YouTube"
    assert v.wake_rest("Buddy, volume 30") == "volume 30"
    assert v.wake_rest("ok buddy set a timer for 5 minutes") == "set a timer for 5 minutes"
    for talk in ("buddy is coming home tonight", "my buddy", "I told my buddy, it's fine",
                 "That's my buddy over there and he said hello to everyone"):
        assert v.wake_rest(talk) is None, talk
    assert v.wake_rest("Hey DeskMat, open YouTube") == "open YouTube"
    assert v.drop_name("हे बडी, यूट्यूब खोलो") == "यूट्यूब खोलो"
    assert matcher.match("hey buddy")[0][0] == "chat"


def test_logs_0310_flipkart_first_result_back_and_screen():
    from deskmat.assistant.results import pick
    from deskmat.assistant import _spoken
    links = [{"name": "Women's Footwear", "box": (0, 200, 100, 20), "url": ""},
             {"name": "Badminton Shoes", "box": (0, 260, 100, 20), "url": ""},
             {"name": "HUNDRED Infinity Pro Badminton Shoes For Men \u20B91,691", "box": (300, 300, 400, 40), "url": ""}]
    title = "Badminton Soos- Buy Products Online at Best Price in India - All Categories | Flipkart.com"
    assert pick(links, "", title)["name"].startswith("HUNDRED")
    m = matcher.match
    assert m("All back") == [("press_keys", {"keys": ["alt", "left"]})]
    assert m("Open the first source") == [("open_result", {"n": 1, "kind": None})] == m("open the first one")
    assert m("open the first tab")[0][0] != "open_result"
    assert m("What is on the screen?") == [("read_screen", {"mode": "describe"})]
    assert m("read the screen") == [("read_screen", {"mode": "read"})]
    steps, _ = review("Open Flipkart and pause this media here",
                      [{"do": "search", "query": "Flipkart", "site": "flipkart.com"}, {"do": "media", "op": "pause"}])
    assert steps == [{"do": "open", "name": "Flipkart"}, {"do": "media", "op": "pause"}]
    sw = {"do": "switch", "ref": "w1", "name": "ANDHA PYAAR"}
    assert review("all back", [dict(sw) for _ in range(20)])[0] == [sw]
    assert _spoken("\u2022 A YouTube video\n\u2022 Comments below") == "A YouTube video. Comments below."
