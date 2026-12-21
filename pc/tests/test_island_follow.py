"""Talking to DeskMat like a conversation: after a spoken answer it listens a few seconds for the next request
(no "Hey DeskMat"), a "Send it?" question can be answered "yes", and "stop" works without the wake word."""
import asyncio
import threading
import time

import numpy as np
import pytest

from deskmat import voice
from deskmat.island import IslandController



def blocks(*parts):
    def sound(seconds, loud):
        n = int(voice.RATE * seconds)
        t = np.arange(n) / voice.RATE
        if loud:
            return (0.12 * np.sin(2 * np.pi * 220 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))).astype("float32")
        return np.random.default_rng(1).normal(0, 0.0015, n).astype("float32")
    audio = np.concatenate([sound(s, loud) for s, loud in parts])
    return [audio[i:i + voice.BLOCK] for i in range(0, len(audio) - voice.BLOCK + 1, voice.BLOCK)]


class FakeStt:
    state, name, device, error = "ready", "small.en", "cpu", ""

    def __init__(self, text=""):
        self.text = text

    def transcribe(self, audio, quick=False):
        return self.text


class FakeVoice(voice.Voice):
    def _open(self):
        pass

    def _close(self):
        pass


class FakeAssistant:
    busy = False

    def __init__(self):
        self.asked, self.confirmed, self.stopped = [], [], 0

    async def ask(self, text, who="", ctx=None, source=""):
        self.asked.append((text, source))
        if text.startswith("send"):
            return {"ok": True, "say": "Send it?", "confirm": {"token": "t1", "text": "Send \u201Chi\u201D?"}, "acts": []}
        return {"ok": True, "say": "Done.", "acts": []}

    async def confirm(self, token, yes, who=""):
        self.confirmed.append((token, yes))
        return {"ok": True, "say": "Sent." if yes else "Cancelled.", "acts": []}

    def stop(self):
        self.stopped += 1
        return True


class FakeSpeaker:
    def __init__(self):
        self.talking = threading.Event()
        self.said, self.stops = [], 0

    def speak(self, text):
        self.said.append(text)

    def stop(self):
        self.stops += 1

    def wait_quiet(self, timeout=20.0):
        pass


@pytest.fixture
def island():
    c = IslandController.__new__(IslandController)
    c.settings = type("S", (), {"data": {"follow_up": True, "speak": "voice", "sounds": True, "glow": False}})()
    c.assistant = FakeAssistant()
    c.speaker = FakeSpeaker()
    c.glow = None
    c.voice = FakeVoice(stt=FakeStt())
    c.events = []
    c.push = c.events.append
    c.ctx = None
    c._rec = None
    c._turn = c._working = 0
    c._pending = None
    c._media_playing = lambda: False
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    c.loop = loop
    yield c
    loop.call_soon_threadsafe(loop.stop)


def wait_for(pred, secs=3.0):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.02)
    return False


def kinds(c):
    return [e["t"] for e in c.events]


def test_after_a_spoken_answer_it_listens_for_the_next_one(island):
    island.run_text("volume 30", source="wake")
    assert wait_for(lambda: island._rec is not None and getattr(island._rec, "follow", False))
    assert "follow" in kinds(island)                       # the answer stays; a small mic shows it listens
    rec = island._rec
    island.voice.stt.text = "and the brightness to 50"
    for b in blocks((0.7, False), (1.0, True), (1.2, False)):  # the person says the next thing (a bit faster than life)
        rec.feed(b)
        time.sleep(0.004)
    assert wait_for(lambda: ("and the brightness to 50", "voice") in island.assistant.asked)
    assert {"t": "listen", "sound": False, "hold": False, "follow": True} in island.events


def test_nothing_said_the_answer_just_closes(island):
    island.voice.start = lambda auto, preroll=None, wait=7.0: voice.Recording(auto, wait=0.5)   # a short wait
    island._after({"ok": True, "say": "Done."}, "voice")
    assert wait_for(lambda: island._rec is not None)
    for b in blocks((1.0, False)):
        island._rec.feed(b)
    assert wait_for(lambda: "follow_end" in kinds(island))
    assert island.assistant.asked == []


def test_typed_requests_dont_open_the_mic(island):
    island._after({"ok": True, "say": "Done."}, "island")
    time.sleep(0.4)
    assert island._rec is None


def test_a_send_question_is_answered_by_saying_yes(island):
    island.run_text("send hi to mum", source="voice")
    assert wait_for(lambda: island._rec is not None and getattr(island._rec, "follow", False))
    island.voice.stt.text = "Yes, send it."
    for b in blocks((0.7, False), (0.6, True), (1.2, False)):
        island._rec.feed(b)
    assert wait_for(lambda: island.assistant.confirmed == [("t1", True)])
    assert island.speaker.said[-1] == "Sent."


def test_the_wake_word_said_anyway_is_dropped(island):
    island._after({"ok": True, "say": "Done."}, "voice")
    assert wait_for(lambda: island._rec is not None)
    island.voice.stt.text = "Hey DeskMat, open YouTube"
    for b in blocks((0.7, False), (1.0, True), (1.2, False)):
        island._rec.feed(b)
    assert wait_for(lambda: ("open YouTube", "voice") in island.assistant.asked)


def test_stop_without_the_wake_word(island):
    island._working = 1
    assert island._is_busy()
    island._said_stop()
    assert island.assistant.stopped == 1 and island.speaker.stops == 1
    assert island.events[-1]["out"]["say"] == "Stopped."
    assert voice.STOP.match("Stop.") and voice.STOP.match("okay stop") and not voice.STOP.match("stop the music")


def test_a_newer_recording_takes_over():
    v = FakeVoice(stt=FakeStt("x"))
    first = v.start(auto=True, wait=6.0)
    second = v.start(auto=False)
    assert first.superseded and first.done.is_set() and v.finish(first) == "" and v._rec is second
    assert np is not None
