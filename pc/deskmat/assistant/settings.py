"""The assistant's settings (assistant.json) and the cloud AI key, which is kept encrypted for this Windows user
(DPAPI: only you, on this PC, can read it back)."""
from __future__ import annotations

import base64
import copy
import json
import logging
import sys
from pathlib import Path

log = logging.getLogger(__name__)

DEFAULTS = {
    "island": True,                 # the Ctrl+Space overlay
    "hotkey": "ctrl+space",
    "hold_to_talk": True,
    "wake_word": False,             # "Hey DeskMat", listening all the time
    "voice_model": "small.en",      # base.en (fastest) / small.en (recommended) / medium.en (most accurate)
    "voice_v": 3,
    "language": "indian",           # "en" English only / "indian" English + Indian languages / one code ("hi", "gu"...)
    "mic": "",                      # "" = Windows' default microphone
    "words": "",                    # names and words speech recognition should know, comma-separated
    "keep_recordings": False,       # keep what you say (WAV, last 150) in logs\voice, to check mistakes
    "screen_text": True,            # may read the screen when asked ("summarise this")
    "ai": "local",                  # "local" (Ollama) or "cloud" (your key)
    "local_model": "",              # "" = the best one installed
    "cloud": {"preset": "groq", "base_url": "", "model": ""},
    "sounds": True,                 # a soft chime when it starts and stops listening
    "glow": True,                   # a soft wavy glow round the screen's edges while it listens
    "follow_up": True,              # after answering a spoken request, listen a few seconds for the next one
    "speak": "voice",               # say answers out loud: "voice" (when you asked by voice), "always", "off"
    "agent": True,                  # may click and type in apps when you ask it to do something for you
    "vision": True,                 # do screen tasks by looking, with a vision model (Qwen3-VL in Ollama, or the cloud)
    "vision_model": "",             # "" = the best one installed
}
VOICE_MODELS = ("tiny.en", "base.en", "small.en", "medium.en", "small", "medium", "large-v3-turbo")
LANGUAGES = ("en", "indian", "hi", "gu", "mr", "bn", "ta", "te", "kn", "ml", "pa", "ur", "ne", "as", "sd", "sa")
HOTKEYS = ("ctrl+space", "win+alt+d", "alt+space", "ctrl+alt+space")


class Settings:
    def __init__(self, store: Path | None):
        self.path = Path(store) / "assistant.json" if store else None
        self.key_path = Path(store) / "assistant-key.bin" if store else None
        self.data = copy.deepcopy(DEFAULTS)
        if self.path and self.path.is_file():
            try:
                saved = json.loads(self.path.read_text(encoding="utf-8"))
                if saved.get("voice_v", 1) < 2:          # 1.3 chose base.en for everyone: small.en hears much better
                    saved["voice_model"], saved["voice_v"] = "small.en", 2
                if saved.get("voice_v", 1) < 3:          # 1.4: Indian languages as well as English
                    saved["language"], saved["voice_v"] = "indian", 3
                self.data = merged(saved)
            except (OSError, ValueError):
                log.warning("assistant.json could not be read; using the defaults")

    def get(self) -> dict:
        out = copy.deepcopy(self.data)
        out["has_key"] = self.has_key()
        return out

    def update(self, values: dict) -> dict:
        self.data = merged({**self.data, **{k: v for k, v in values.items() if k in DEFAULTS}})
        if self.path:
            self.path.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
        return self.get()

    # ---- the key ----
    def has_key(self) -> bool:
        return bool(self.key_path and self.key_path.is_file() and self.key_path.stat().st_size > 0)

    def set_key(self, key: str) -> None:
        if not self.key_path:
            raise ValueError("no place to keep the key")
        key = key.strip()
        if not key:
            if self.key_path.exists():
                self.key_path.write_bytes(b"")
            return
        self.key_path.write_bytes(protect(key.encode("utf-8")))

    def key(self) -> str:
        if not self.has_key():
            return ""
        try:
            return unprotect(self.key_path.read_bytes()).decode("utf-8")
        except Exception as e:  # noqa: BLE001 - another user's file, or a copy from another PC
            log.warning("The cloud AI key can't be read on this PC (%s); enter it again", e)
            return ""


def merged(saved: dict) -> dict:
    out = copy.deepcopy(DEFAULTS)
    for k, v in saved.items():
        if k not in DEFAULTS:
            continue
        if k == "cloud" and isinstance(v, dict):
            out["cloud"].update({kk: str(vv)[:200] for kk, vv in v.items() if kk in DEFAULTS["cloud"]})
        elif isinstance(DEFAULTS[k], bool):
            out[k] = bool(v)
        elif isinstance(DEFAULTS[k], str):
            out[k] = str(v)[:600 if k == "words" else 120]
        elif isinstance(DEFAULTS[k], int):
            out[k] = int(v) if isinstance(v, (int, float)) else DEFAULTS[k]
    if out["voice_model"] not in VOICE_MODELS:
        out["voice_model"] = DEFAULTS["voice_model"]
    if out["language"] not in LANGUAGES:
        out["language"] = DEFAULTS["language"]
    if out["hotkey"] not in HOTKEYS:
        out["hotkey"] = DEFAULTS["hotkey"]
    if out["ai"] not in ("local", "cloud"):
        out["ai"] = "local"
    if out["speak"] not in ("voice", "always", "off"):
        out["speak"] = "voice"
    return out


# ---- DPAPI ----------------------------------------------------------------------------------------
def protect(raw: bytes) -> bytes:
    if sys.platform != "win32":
        return b"plain:" + base64.b64encode(raw)       # tests and other systems: not encrypted
    return b"dpapi:" + _crypt(raw, protect=True)


def unprotect(blob: bytes) -> bytes:
    if blob.startswith(b"plain:"):
        return base64.b64decode(blob[6:])
    if blob.startswith(b"dpapi:"):
        return _crypt(blob[6:], protect=False)
    raise ValueError("unknown key format")


def _crypt(data: bytes, protect: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    if not fn(ctypes.byref(src), None, None, None, None, 0x1, ctypes.byref(out)):   # 0x1: no UI
        raise OSError(kernel32.GetLastError() or "DPAPI failed")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(out.pbData)


def make_brain(settings: Settings):
    """The model that plans: the cloud one when you set a key (then this PC's), else the best one in Ollama."""
    from .llm import PRESETS
    from .vision import CloudVision, Eyes, LocalBrain
    s = settings.data
    local = LocalBrain(model=s.get("local_model") or "")
    if s["ai"] == "cloud":
        key = settings.key()
        preset = PRESETS.get(s["cloud"].get("preset", ""))
        base = s["cloud"].get("base_url") or (preset[1] if preset else "")
        model = s["cloud"].get("model") or (preset[2] if preset else "")
        if key and base and model:
            return Eyes(CloudVision(base, key, model, preset[0] if preset else "Cloud AI", timeout=30), local)
    return Eyes(local)


def make_eyes(settings: Settings):
    """The vision models for screen tasks: the cloud one when the service you use has one, then this PC's."""
    from .llm import PRESETS
    from .vision import CLOUD, CloudVision, Eyes, LocalVision
    s = settings.data
    local = LocalVision(model=s.get("vision_model") or "")
    if s["ai"] == "cloud":
        key = settings.key()
        name = s["cloud"].get("preset", "")
        preset = PRESETS.get(name)
        model = CLOUD.get(name)
        if key and preset and model:
            return Eyes(CloudVision(preset[1], key, model, preset[0]), local)
    return Eyes(local)


def make_ai(settings: Settings):
    """The AI to use: the cloud one (with the local one behind it) when a key is set, else the local one."""
    from .llm import PRESETS, Chain, CloudAI, Ollama
    s = settings.data
    local = Ollama(model=s.get("local_model") or "")
    if s["ai"] == "cloud":
        key = settings.key()
        preset = PRESETS.get(s["cloud"].get("preset", ""), None)
        base = s["cloud"].get("base_url") or (preset[1] if preset else "")
        model = s["cloud"].get("model") or (preset[2] if preset else "")
        if key and base and model:
            return Chain(CloudAI(base, key, model, name=preset[0] if preset else "Cloud AI"), local)
    return local
