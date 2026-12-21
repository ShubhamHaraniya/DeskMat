"""What the 20 Dec evening log showed going wrong with words, and the fixes."""
import asyncio

import numpy as np

from deskmat import voice
from deskmat.assistant.planner import Planner, _parrots


def test_names_are_put_back():
    v = ["Shubham Haraniya", "Shubham", "Taarak Mehta Ka Ooltah Chashmah"]
    assert voice.fix_names("Open Subam Haraniya chat", v) == "Open Shubham Haraniya chat"
    assert voice.fix_names("Send hi to Shubam Haraniya.", v) == "Send hi to Shubham Haraniya."
    assert voice.fix_names("play Tarak Mehta ka Oolta Chashma on YouTube", v) == \
        "play Taarak Mehta Ka Ooltah Chashmah on YouTube"
    assert voice.fix_names("open whatsapp", v) == "open whatsapp"          # nothing like a name: left alone
    assert voice.fix_names("make it full screen", v) == "make it full screen"


def test_vocabulary_has_your_name_and_your_words(monkeypatch, tmp_path):
    home = tmp_path / "Shubham Haraniya"
    home.mkdir()
    monkeypatch.setattr(voice.Path, "home", staticmethod(lambda: home))
    assert voice.vocabulary("Arijit Singh, Pune\nTaarak Mehta") == \
        ["Shubham Haraniya", "Shubham", "Arijit Singh", "Pune", "Taarak Mehta"]


class FakeWake(voice.WakeListener):
    def _run(self):
        pass


def blocks(n, value):
    return [np.full(voice.BLOCK, value, dtype="float32") for _ in range(n)]


def test_one_stream_no_gap_between_the_wake_word_and_the_command():
    """Everything the mic hears after "Hey DeskMat" reaches the recording: what the wake listener hadn't looked
    at yet, and what comes next (two streams used to leave a gap while the second opened)."""
    v = voice.Voice(stt=object())
    v._open = lambda: None
    wake = FakeWake(v, lambda rest: None)
    v.wake = wake
    feed = lambda b: v._audio(b.reshape(-1, 1), len(b), None, None)  # noqa: E731
    for b in blocks(5, 0.1):                  # "open what..." heard while Whisper checked the wake phrase
        feed(b)
    rec = v.start(auto=False)
    for b in blocks(7, 0.2):                  # "...sApp", straight into the recording
        feed(b)
    audio = rec.audio()
    assert len(audio) == 12 * voice.BLOCK
    assert np.allclose(audio[:5 * voice.BLOCK], 0.1) and np.allclose(audio[5 * voice.BLOCK:], 0.2)
    assert wake._paused.is_set() and wake._q.empty()


def test_recordings_are_kept_only_when_asked(tmp_path):
    class Stt:
        name = "small.en"

        def transcribe(self, audio, quick=False):
            return "open whatsapp"
    v = voice.Voice(stt=Stt())
    v._open = v._close = lambda *a, **k: None
    t = np.arange(voice.RATE) / voice.RATE
    sound = np.concatenate([np.zeros(voice.RATE, "float32") + 0.001, (0.2 * np.sin(2 * np.pi * 220 * t)).astype("float32")])
    speech = [sound[i:i + voice.BLOCK] for i in range(0, len(sound) - voice.BLOCK + 1, voice.BLOCK)]
    rec = v.start(auto=False)
    for b in speech:
        rec.feed(b)
    assert v.finish(rec) == "open whatsapp" and not list(tmp_path.glob("*.wav"))
    v.keep = tmp_path
    rec = v.start(auto=False)
    for b in speech:
        rec.feed(b)
    v.finish(rec)
    assert len(list(tmp_path.glob("*-command.wav"))) == 1
    assert '"heard": "open whatsapp"' in (tmp_path / "heard.jsonl").read_text()


def test_small_talk_gets_a_reply_not_an_echo():
    assert _parrots("Hello, how are you buddy?", ["Hello, how are you buddy?"])
    assert not _parrots("open whatsapp", ["Opening WhatsApp."])

    class Brain:
        async def ready(self):
            return True

        async def ask(self, *a, **k):
            return {"steps": [{"do": "say", "text": "Hello, how are you buddy?"}], "say": "Hello, how are you buddy?"}

        async def chat(self, msgs, fmt=None, max_tokens=120):
            return "I'm good, thanks! What can I do for you?"

    class A:
        brain = Brain()
        recent = []
        _gen = 0
        events = staticmethod(lambda e: None)

    p = Planner(A())

    async def plan(text, note=""):
        return await A.brain.ask(), {}
    p.plan = plan
    out = asyncio.run(p.run("Hello, how are you buddy?"))
    assert out["say"] == "I'm good, thanks! What can I do for you?"
