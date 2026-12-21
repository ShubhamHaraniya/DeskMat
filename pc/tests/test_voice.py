"""Voice without a microphone: generated sound through the recording, the phrase cutter and the wake phrase."""
import numpy as np
import pytest

pytest.importorskip("numpy")
from deskmat import voice  # noqa: E402

RATE = voice.RATE


def sound(seconds, loud):
    n = int(RATE * seconds)
    t = np.arange(n) / RATE
    if loud:
        return (0.12 * np.sin(2 * np.pi * 220 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t))).astype("float32")
    return (np.random.default_rng(1).normal(0, 0.0015, n)).astype("float32")


def blocks(*parts):
    audio = np.concatenate([sound(s, loud) for s, loud in parts])
    return [audio[i:i + voice.BLOCK] for i in range(0, len(audio) - voice.BLOCK + 1, voice.BLOCK)]


def test_levels():
    assert voice.level(sound(0.03, False)) < 0.1 < 0.6 < voice.level(sound(0.03, True))


def test_tap_the_mic_ends_after_the_person_stops_talking(monkeypatch):
    levels = []
    rec = voice.Recording(auto=True, on_level=levels.append)
    for b in blocks((0.4, False), (1.2, True), (1.5, False)):
        rec.feed(b)
        if rec.done.is_set():
            break
    assert rec.done.is_set() and rec.heard_speech and levels
    assert 2.4 < len(rec.audio()) / RATE < 3.0            # stopped about 1 s after the voice did


def test_a_hold_keeps_recording_through_pauses():
    rec = voice.Recording(auto=False)
    for b in blocks((1, True), (2, False), (1, True)):
        rec.feed(b)
    assert not rec.done.is_set()


def test_phrase_cutter_finds_a_short_phrase_only():
    cut = voice.PhraseCutter()
    got = [p for b in blocks((1, False), (1.1, True), (1, False)) if (p := cut.feed(b)) is not None]
    assert len(got) == 1 and 1.0 < len(got[0]) / RATE < 1.8
    cut = voice.PhraseCutter()
    assert all(cut.feed(b) is None for b in blocks((1, False), (0.15, True), (1, False)))   # a click


def test_wake_phrase():
    assert voice.wake_rest("Hey DeskMat, volume 30.") == "volume 30"
    assert voice.wake_rest("hey desk mat") == ""
    assert voice.wake_rest("Hey Desk Mad play lofi on youtube") == "play lofi on youtube"
    assert voice.wake_rest("okay deskmat") == ""
    assert voice.wake_rest("I like my desk mat") is None
    assert voice.wake_rest("hey there") is None


def test_whisper_noise_is_ignored():
    assert voice.clean(" Thank you. ") == ""
    assert voice.clean("[BLANK_AUDIO]") == ""
    assert voice.clean(" Volume 30. ") == "Volume 30"


def test_finish_transcribes_what_was_recorded():
    class FakeSTT:
        state, name = "ready", "fake"

        def transcribe(self, audio, quick=False):
            return f"{len(audio) // RATE} seconds"
    v = voice.Voice(stt=FakeSTT())
    rec = voice.Recording(auto=False)
    for b in blocks((2, True)):
        rec.feed(b)
    v._rec = rec
    assert v.finish(rec) == "1 seconds" or v.finish(rec).endswith("seconds")


def test_the_start_chime_does_not_end_the_recording():
    rec = voice.Recording(auto=True)
    # chime (0.3 s loud) right at the start, then 1.5 s of quiet before the person speaks, then they speak
    for b in blocks((0.3, True), (1.5, False), (1.0, True), (0.3, False)):
        rec.feed(b)
    assert not rec.done.is_set() and rec.heard_speech


def test_wake_phrase_spellings():
    assert voice.wake_rest("Hey, Desmond.") == ""
    assert voice.wake_rest("Deskmate, open YouTube.") == "open YouTube"
    assert voice.wake_rest("hello desk mat what's playing") == "what's playing"
    assert voice.wake_rest("the desk mat is dirty") is None


def test_a_quiet_laptop_mic_still_counts_as_speech():
    """The 20 Dec log: a mic around -48 dB never passed the old fixed gate, so every command was 'not caught'."""
    quiet = [b * 0.08 for b in blocks((0.6, False), (1.2, True), (1.6, False))]     # voice about -45 dB
    assert voice.level(quiet[20]) < 0.3                       # below the old gate
    rec = voice.Recording(auto=True)
    for b in quiet:
        rec.feed(b)
        if rec.done.is_set():
            break
    assert rec.heard_speech and rec.done.is_set()


def test_words_right_after_the_wake_phrase_are_kept():
    pre = blocks((0.8, True))
    rec = voice.Recording(auto=True, preroll=pre, grace=0.2)
    assert len(rec.audio()) >= len(pre) * voice.BLOCK and rec.heard_speech
