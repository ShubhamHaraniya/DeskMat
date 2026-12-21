"""The assistant: built-in commands, confirmations, and the AI loop (with a fake AI)."""
import asyncio

from deskmat.assistant import Assistant
from deskmat.assistant.llm import AiUnavailable


class FakeAI:
    def __init__(self, turns):
        self.turns = list(turns)
        self.seen = []

    async def chat(self, messages, tools, **kw):
        self.seen.append(messages[-1])
        if not self.turns:
            return {"content": "Done.", "tool_calls": []}
        return self.turns.pop(0)

    async def status(self):
        return {"ok": True}


class NoAI:
    async def chat(self, messages, tools, **kw):
        raise AiUnavailable("Ollama isn't running on this PC.")


BUTTONS = [{"id": "snip", "label": "Snip", "action": {"type": "hotkey", "keys": ["win", "shift", "s"]}},
           {"id": "gh", "label": "GitHub", "action": {"type": "open_url", "url": "https://github.com"}}]


def make(ai=None):
    ran = []

    async def run(action, who=""):
        ran.append(action)
        return True, None

    async def info(kind):
        return {"now_playing": "Playing Song by Band.", "status": "The PC: CPU 5%.", "buttons": "Your buttons: Snip."}[kind]

    return Assistant(run, info, lambda: BUTTONS, ai or NoAI()), ran


def go(coro):
    return asyncio.run(coro)


def test_builtin_commands_run_without_ai():
    a, ran = make()
    out = go(a.ask("Hey DeskMat, set volume to 30"))
    assert out["ok"] and out["by"] == "built-in" and ran == [{"type": "volume", "op": "set", "value": 30}]
    out = go(a.ask("pause and lock the pc"))
    assert [r["type"] for r in ran[1:]] == ["media", "system"] and "Locked" in out["say"]


def test_open_finds_buttons_apps_and_sites():
    a, ran = make()
    go(a.ask("open github"))                      # the person's own button wins
    assert ran[-1] == {"type": "open_url", "url": "https://github.com"}
    go(a.ask("open linkedin"))                    # from the ready-made list
    assert ran[-1]["url"].startswith("https://www.linkedin.com")
    go(a.ask("go to example.org"))
    assert ran[-1] == {"type": "open_url", "url": "https://example.org"}
    out = go(a.ask("open nothinglikethis"))
    assert "couldn't find" in out["say"]


def test_shutdown_asks_first_and_runs_only_after_yes():
    a, ran = make()
    out = go(a.ask("shut down in 5 minutes"))
    assert out["confirm"] and not ran
    assert go(a.confirm("wrong", True))["say"].startswith("That question has expired")
    done = go(a.confirm(out["confirm"]["token"], True))
    assert ran == [{"type": "system", "op": "shutdown", "delay": 300}] and done["ok"]
    out = go(a.ask("restart"))
    assert go(a.confirm(out["confirm"]["token"], False))["say"] == "Cancelled." and len(ran) == 1


def test_answers_questions():
    a, _ = make()
    assert go(a.ask("what's playing"))["say"] == "Playing Song by Band."
    assert "CPU" in go(a.ask("how busy is the pc"))["say"]


def test_ai_handles_what_the_matcher_doesnt():
    ai = FakeAI([
        {"content": "", "tool_calls": [{"name": "open", "arguments": {"name": "YouTube"}},
                                       {"name": "set_volume", "arguments": {"level": 20}}]},
        {"content": "Opened YouTube at 20% volume.", "tool_calls": []},
    ])
    a, ran = make(ai)
    out = go(a.ask("put on youtube and make it quiet, like 20"))
    assert out["by"] == "ai" and out["say"] == "Opened YouTube at 20% volume."
    assert ran == [{"type": "open_url", "url": "https://www.youtube.com"}, {"type": "volume", "op": "set", "value": 20}]


def test_ai_stops_to_ask_before_risky_steps():
    ai = FakeAI([{"content": "", "tool_calls": [{"name": "pc_power", "arguments": {"op": "shutdown"}}]}])
    a, ran = make(ai)
    out = go(a.ask("power the machine down for the night"))
    assert out["confirm"] and not ran


def test_without_ai_it_says_what_to_install():
    a, ran = make()
    out = go(a.ask("make the pc feel cosy for the evening"))
    assert not out["ok"] and "Ollama" in out["say"] and not ran


def test_typos_and_word_order():
    from deskmat.assistant import matcher
    assert matcher.match("turn down volumnnn") == [("set_volume", {"direction": "down"})]
    assert matcher.match("opwn chrome") == [("open", {"name": "chrome"})]
    assert matcher.match("brigtness 40") == [("set_brightness", {"level": 40})]
    assert matcher.match("turn up the brightness") == [("set_brightness", {"direction": "up"})]
    assert matcher.match("look at this") is None                       # never "lock"
    assert matcher.match("type hellooo world")[0][1]["text"] == "hellooo world"   # typed text stays as written


def test_opens_folders(tmp_path, monkeypatch):
    from deskmat.assistant.tools import Tools
    (tmp_path / "Desktop" / "Project" / "DeskMat").mkdir(parents=True)
    (tmp_path / "Downloads").mkdir()
    (tmp_path / "Music").mkdir()
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("OneDrive", raising=False)
    t = Tools(lambda: [])
    path = lambda n: (t.plan("open", {"name": n}).actions or [{}])[0].get("path")  # noqa: E731
    assert path("project folder in desktop") == str(tmp_path / "Desktop" / "Project")
    assert path("projct folder on the desktop") == str(tmp_path / "Desktop" / "Project")
    assert path("deskmat folder") == str(tmp_path / "Desktop" / "Project" / "DeskMat")
    assert path("downloads") == str(tmp_path / "Downloads")
    assert path("music folder") == str(tmp_path / "Music")
    assert path("music") is None                                        # an app, not the folder
    assert t.plan("open", {"name": "xyz folder"}).say == "I couldn't find a folder called xyz."


def test_search_greetings_and_this_pc():
    a, ran = make()
    go(a.ask("play arijit singh songs on spotify"))
    assert ran[-1] == {"type": "open_url", "url": "spotify:search:arijit%20singh%20songs"}
    go(a.ask("play lofi in youtube music"))
    assert ran[-1]["url"] == "https://music.youtube.com/search?q=lofi"
    go(a.ask("search for python asyncio"))
    assert ran[-1]["url"] == "https://www.google.com/search?q=python+asyncio"
    n = len(ran)
    assert go(a.ask("Hey DeskMat"))["say"].startswith("Hi!") and len(ran) == n
    go(a.ask("open this pc"))
    assert ran[-1]["args"] == ["shell:MyComputerFolder"]


def test_plain_talk_is_cut_short():
    from deskmat.assistant.llm import _said_enough
    assert not _said_enough("Hello! How can")
    assert _said_enough("Hello! How can I assist you today? I can")
    assert not _said_enough('<tool_call>{"name": "open"}. More.')


def test_built_in_samples_do_what_they_should(tmp_path, monkeypatch):
    """The 50 batch samples: every one the matcher handles must give the expected action."""
    from deskmat.assistant import __main__ as cli
    from deskmat.assistant.samples import SAMPLES
    (tmp_path / "Desktop" / "Project" / "DeskMat").mkdir(parents=True)
    (tmp_path / "Downloads").mkdir()
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.delenv("OneDrive", raising=False)
    assert len(SAMPLES) == 50
    a, ran = make()
    for text, expect in SAMPLES:
        if expect == "ai":
            continue
        ran.clear()
        out = go(a.ask(text))
        asked = bool(out.get("confirm"))
        assert cli._verdict(expect, out, list(ran), asked), (text, out, ran)


def test_a_failed_action_is_reported_as_failed():
    async def run(action, who=""):
        return False, "Volume control is not supported"

    async def info(kind):
        return ""

    out = go(Assistant(run, info, lambda: [], NoAI()).ask("volume 30"))
    assert not out["ok"] and "not supported" in out["say"]


def test_ai_writing_the_action_as_text_still_does_it():
    a, ran = make(FakeAI([{"content": "media prev", "tool_calls": []}]))
    out = go(a.ask("take me back to whatever was on before"))
    assert ran == [{"type": "media", "op": "prev"}] and out["ok"]
    a, ran = make(FakeAI([{"content": '{"name": "set_volume", "arguments": {"level": 15}}', "tool_calls": []}]))
    go(a.ask("i want it soft"))
    assert ran == [{"type": "volume", "op": "set", "value": 15}]


def test_ai_that_only_promises_is_sent_back_once():
    ai = FakeAI([{"content": "I'll adjust the volume to a comfortable level.", "tool_calls": []},
                 {"content": "", "tool_calls": [{"name": "set_volume", "arguments": {"direction": "up"}}]},
                 {"content": "Louder now.", "tool_calls": []}])
    a, ran = make(ai)
    out = go(a.ask("the music is hard to make out"))
    assert ran and ran[0]["op"] == "up" and out["say"] == "Louder now."
    a, ran = make(FakeAI([{"content": "I'll do that.", "tool_calls": []}, {"content": "Done.", "tool_calls": []}]))
    out = go(a.ask("sort out my evening"))
    assert not ran and not out["ok"]


def test_more_built_in_phrasings():
    from deskmat.assistant import matcher
    assert matcher.match("go back to the song before this one") == [("media", {"op": "prev"})]
    assert matcher.match("get rid of all these windows") == [("pc_tool", {"op": "show_desktop"})]
    calls = matcher.match("i'm going to sleep, turn everything down")
    assert calls is None or ("keyboard_light", {"level": 0}) in calls
    assert ("keyboard_light", {"level": 0}) in matcher.match("turn everything down")


def test_ai_may_not_type_or_switch_things_nobody_asked_for():
    ai = FakeAI([{"content": "", "tool_calls": [
        {"name": "set_brightness", "arguments": {"level": 0}},
        {"name": "mute", "arguments": {"target": "microphone", "state": "mute"}},
        {"name": "type_text", "arguments": {"text": "Goodnight, sleep tight."}},
        {"name": "pc_power", "arguments": {"op": "display_off"}}]},
        {"content": "Dimmed the screen.", "tool_calls": []}])
    a, ran = make(ai)
    go(a.ask("feeling sleepy now, make the room cosy"))
    assert ran == [{"type": "brightness", "op": "set", "value": 0}]
    ai = FakeAI([{"content": "", "tool_calls": [{"name": "type_text", "arguments": {"text": "hi team"}}]},
                 {"content": "Typed.", "tool_calls": []}])
    a, ran = make(ai)
    go(a.ask("write hi team for me"))
    assert ran and ran[0]["type"] == "text"


def test_talk_before_a_command_is_skipped():
    from deskmat.assistant import matcher
    calls = matcher.match("i'm going to sleep, turn everything down")
    assert ("keyboard_light", {"level": 0}) in calls and ("set_volume", {"level": 10}) in calls
    assert matcher.match("i'm going to sleep") is None
