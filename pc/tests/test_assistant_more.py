"""The assistant's newer abilities: timers, routines, buttons by voice, the screen, again, the app in front."""
import asyncio
import json

from deskmat.assistant import Assistant
from deskmat.assistant.extras import place_tile
from deskmat.assistant.llm import AiUnavailable, _to_openai
from deskmat.assistant.settings import Settings, make_ai


class NoAI:
    async def chat(self, *a, **k):
        raise AiUnavailable("off")


class Summariser:
    async def chat(self, messages, tools, **kw):
        assert not tools and "Summarise" in messages[0]["content"]
        return {"content": "\u2022 Demo on Monday at 11.\n\u2022 Installer fix pending.", "tool_calls": []}


def build(tmp_path, ai=None, **kw):
    ran, events, tiles = [], [], []

    async def run(action, who=""):
        ran.append(action)
        return True, None

    async def info(kind):
        return "info"

    def add_tile(tile):
        tiles.append(tile)
        return "Home"
    a = Assistant(run, info, lambda: [], ai or NoAI(), store=tmp_path, events=events.append, add_tile=add_tile, **kw)
    return a, ran, events, tiles


def test_timers_set_list_cancel_and_fire(tmp_path):
    async def go():
        a, ran, events, _ = build(tmp_path)
        out = await a.ask("remind me in 10 minutes to take the tea out")
        assert out["timer"]["label"] == "take the tea out" and out["timer"]["seconds"] == 600
        assert out["acts"][0]["icon"] == "timer" and events[-1]["t"] == "timer"
        assert "take the tea out: 10 minutes left" in (await a.ask("how long left"))["say"]
        assert (await a.ask("cancel the timer"))["say"].startswith("Cancelled")
        assert (await a.ask("how long left"))["say"] == "There's no timer running."
        t = a.timers.add(1, "Tea")
        a.timers._items[t["id"]]["_h"].cancel()
        a.timers._done(t["id"])
        assert events[-1]["t"] == "timer_done" and events[-1]["label"] == "Tea"
    asyncio.run(go())


def test_routines_create_run_list_delete(tmp_path):
    async def go():
        a, ran, _, _ = build(tmp_path)
        out = await a.ask("create a routine called goodnight that turns everything down and locks the pc")
        assert out["ok"] and "goodnight" in out["say"]
        assert json.loads((tmp_path / "routines.json").read_text())["goodnight"] == "turn everything down and lock the pc"
        ran.clear()
        out = await a.ask("goodnight")
        assert [x["type"] for x in ran] == ["volume", "brightness", "kbd_light", "system"] and out["by"] == "routine"
        assert "1 routine" in (await a.ask("list my routines"))["say"]
        assert (await a.ask("delete routine goodnight"))["ok"]
        assert (await a.ask("run routine goodnight"))["ok"] is False
    asyncio.run(go())


def test_buttons_by_voice(tmp_path):
    async def go():
        a, ran, _, tiles = build(tmp_path)
        out = await a.ask("add a button for youtube")
        assert out["ok"] and tiles[-1]["label"] == "YouTube" and tiles[-1]["action"]["type"] == "open_url" and not ran
        out = await a.ask("make a button that sets volume to 20 and turns off the keyboard light")
        assert tiles[-1]["action"]["type"] == "multi" and len(tiles[-1]["action"]["steps"]) == 2
        out = await a.ask("add a button that shuts down the pc")
        assert not out["ok"] and "question" in out["say"]
    asyncio.run(go())


def test_place_tile_fills_the_first_gap_of_a_real_config():
    from deskmat.core import defaults
    from deskmat.core.config_store import checked
    cfg = defaults.default_config()
    name = place_tile(cfg, {"id": "v_x", "rowSpan": 1, "colSpan": 1, "label": "YouTube", "icon": "🌐", "bg": "#0A84FF",
                            "fg": "#FFFFFF", "action": {"type": "open_url", "url": "https://www.youtube.com"}})
    assert name
    checked(cfg)                                    # still a valid config


def test_screen_read_copy_and_summary(tmp_path):
    async def screen():
        return {"text": "Sprint review. Demo on Monday at 11. Installer fix pending.", "app": "Notepad"}

    async def go():
        a, ran, events, _ = build(tmp_path, ai=Summariser(), screen=screen)
        out = await a.ask("read my screen")
        assert out["card"]["title"] == "Notepad \u00b7 text" and out["copy"] and events[-1] == {"t": "scan"}
        out = await a.ask("summarise this")
        assert out["card"]["body"].startswith("\u2022 Demo") and out["by"] == "ai"
        out = await a.ask("copy the text on my screen")
        assert ran[-1]["type"] == "clipboard" and "Sprint review" in ran[-1]["text"]
    asyncio.run(go())


def test_again_and_the_app_in_front(tmp_path):
    async def go():
        a, ran, _, _ = build(tmp_path, context=lambda: {"app": "Chrome", "title": "Lofi - YouTube"})
        out = await a.ask("volume 30")
        assert out["ctx"]["app"] == "Chrome"
        ran.clear()
        await a.ask("do that again")
        assert ran == [{"type": "volume", "op": "set", "value": 30}]
        await a.ask("full screen")
        assert ran[-1] == {"type": "hotkey", "keys": ["f"]}           # YouTube's own full-screen key
        await a.ask("full screen", ctx={"app": "Word", "title": "Report"})
        assert ran[-1] == {"type": "hotkey", "keys": ["f11"]}
        await a.ask("close this tab")
        assert ran[-1] == {"type": "hotkey", "keys": ["ctrl", "w"]}
        assert a.history.list()[0]["text"] == "close this tab"
    asyncio.run(go())


def test_cloud_messages_and_key(tmp_path):
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"},
            {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "mute", "arguments": {"state": "mute"}}},
                                                                {"function": {"name": "media", "arguments": {"op": "next"}}}]},
            {"role": "tool", "tool_name": "mute", "content": "Muted."}, {"role": "tool", "tool_name": "media", "content": "Next."}]
    out = _to_openai(msgs)
    assert out[2]["tool_calls"][1]["id"] == "call_2" and out[4]["tool_call_id"] == "call_2"
    assert json.loads(out[2]["tool_calls"][0]["function"]["arguments"]) == {"state": "mute"}
    s = Settings(tmp_path)
    s.set_key("gsk_secret")
    assert s.has_key() and s.key() == "gsk_secret" and Settings(tmp_path).key() == "gsk_secret"
    s.update({"ai": "cloud", "cloud": {"preset": "groq"}, "voice_model": "nonsense"})
    assert s.get()["voice_model"] == "small.en" and s.get()["has_key"]
    ai = make_ai(s)
    assert type(ai).__name__ == "Chain" and ai.primary.model
    s.update({"ai": "local"})
    assert type(make_ai(s)).__name__ == "Ollama"


def test_phrases_from_real_use():
    from deskmat.assistant import matcher
    assert matcher.match("Open YouTube and search a existing song and play any of them") == [
        ("search", {"query": "a existing song", "site": "youtube"}), ("open_result", {"n": 1, "kind": "video", "wait": True})]
    for said in ("Play the video current video on my YouTube", "If video is currently post, start the video",
                 "start the video", "resume the song"):
        assert matcher.match(said) == [("media", {"op": "play"})], said
    assert matcher.match("play arijit singh songs on spotify")[0][0] == "search"
    assert matcher.match("restart the computer")[0][0] == "pc_power"
    assert matcher.match("close the window") == [("pc_window", {"op": "close"})]
