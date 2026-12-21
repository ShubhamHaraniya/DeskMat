"""Indian languages: the speech model picks the language, and a request in Hindi or Gujarati is understood in
English (answers stay in English)."""
import json

from deskmat import voice
from deskmat.assistant.settings import Settings

from test_screen_skills import FakeBrain, go, make


def test_models_and_languages():
    assert voice.model_for("small.en", "indian") == "small" and voice.model_for("small.en", "en") == "small.en"
    assert voice.model_for("large-v3-turbo", "indian") == "large-v3-turbo"
    assert voice.languages_for("en") == ["en"] and voice.languages_for("gu") == ["gu"]
    assert voice.languages_for("indian") == ["en", "hi", "gu"]          # Telugu was picked for English requests
    w = voice.Whisper("small.en", None, "indian")
    assert w.name == "small" and w.multi


def test_hinglish_counts_as_hindi():
    allowed = voice.languages_for("indian")
    assert voice._pick({"en": 0.55, "hi": 0.35, "fr": 0.05}, allowed) == "hi"     # Hindi close behind English
    assert voice._pick({"en": 0.92, "hi": 0.04}, allowed) == "en"
    assert voice._pick({"ur": 0.6, "hi": 0.3}, allowed) == "hi"                  # Hindi heard as Urdu
    assert voice._pick({"gu": 0.7, "hi": 0.2}, allowed) == "gu"
    assert voice._pick({"ja": 0.9, "en": 0.05}, allowed) == "en"                 # not a language you speak
    assert voice._pick({"en": 0.6, "hi": 0.4}, ["en"]) == "en"


def test_the_name_comes_off_in_any_script():
    assert voice.drop_name("Hey DeskMat, open YouTube") == "open YouTube"
    assert voice.drop_name("\u0939\u0947 \u0921\u0947\u0938\u094D\u0915\u092E\u0948\u091F, \u092F\u0942\u091F\u094D\u092F\u0942\u092C "
                           "\u0916\u094B\u0932\u094B") == "\u092F\u0942\u091F\u094D\u092F\u0942\u092C \u0916\u094B\u0932\u094B"
    assert voice.drop_name("\u0AB9\u0AC7 \u0AA1\u0AC7\u0AB8\u0ACD\u0A95 \u0AAE\u0AC7\u0A9F, \u0AAF\u0AC1\u0A9F\u0ACD\u0AAF\u0AC1\u0AAC") \
        == "\u0AAF\u0AC1\u0A9F\u0ACD\u0AAF\u0AC1\u0AAC"


class Translator(FakeBrain):
    def __init__(self, english):
        super().__init__([])
        self.english, self.asked = english, []

    async def chat(self, msgs, fmt=None, max_tokens=120):
        self.asked.append(msgs[-1]["content"])
        return self.english


def test_a_hindi_request_is_done_in_english():
    a, ran, events = make()
    a.brain = Translator("Set the volume to 40")
    out = go(a.ask("\u0935\u0949\u0932\u094D\u092F\u0942\u092E \u091A\u093E\u0932\u0940\u0938 \u092A\u0930\u0938\u0947\u0902\u091F "
                   "\u0915\u0930 \u0926\u094B"))
    assert a.brain.asked and out["ok"]
    assert any(r.get("type") == "volume" for r in ran)
    assert {"t": "heard", "text": "Set the volume to 40"} in events
    assert "(Set the volume to 40)" in json.dumps(list(a.history.items)[0], ensure_ascii=False)


def test_a_gujarati_request_too():
    a, ran, _ = make()
    a.brain = Translator("Turn the volume down")
    out = go(a.ask("\u0A85\u0AB5\u0ABE\u0A9C \u0A93\u0A9B\u0ACB \u0A95\u0AB0\u0ACB"))
    assert out["ok"] and any(r.get("type") == "volume" for r in ran)


def test_english_isnt_translated():
    a, ran, _ = make()
    a.brain = Translator("SHOULD NOT BE USED")
    go(a.ask("volume 30"))
    assert a.brain.asked == []


def test_everyone_gets_indian_languages(tmp_path):
    (tmp_path / "assistant.json").write_text(json.dumps({"voice_model": "small.en", "voice_v": 2, "language": "en"}))
    assert Settings(tmp_path).data["language"] == "indian"       # once, on upgrading
    s = Settings(tmp_path)
    s.update({"language": "en"})
    assert Settings(tmp_path).data["language"] == "en"            # and your choice after that stays
