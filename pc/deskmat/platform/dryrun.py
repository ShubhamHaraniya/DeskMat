"""Logs actions instead of doing them. Start with --dry-run to test safely."""
from __future__ import annotations

import logging

from .base import Platform

log = logging.getLogger(__name__)


class DryRunPlatform(Platform):
    name = "dry-run"

    def __init__(self):
        self.calls: list[tuple] = []
        # Tests set these to simulate the PC's state.
        self.senses: dict[str, bool] = {}
        self.foreground: str | None = None
        self.title = ""
        self.clipboard = ""
        self.devices = {"output": [{"id": "spk", "name": "Speakers (Realtek)", "default": True},
                                   {"id": "hs", "name": "Headset (USB)", "default": False}],
                        "input": [{"id": "mic", "name": "Microphone (Realtek)", "default": True}]}
        self.levels = {"output": 50, "input": 80}
        self.app_levels: dict[str, int] = {}
        self.bright = 70
        self.playing: dict | None = None
        self.recording: list | None = None
        self.recorded = [(0.0, "ctrl", True, ""), (0.05, "c", True, "\x03"), (0.1, "ctrl", False, ""),
                         (0.6, "h", True, "h"), (0.65, "i", True, "i")]

    def _rec(self, *call) -> None:
        self.calls.append(call)
        log.info("[dry-run] %s", call)

    def open_target(self, target):
        self._rec("open_target", target)

    def launch(self, path, args, cwd):
        self._rec("launch", path, tuple(args), cwd)

    def media(self, op):
        self._rec("media", op)

    def volume(self, op, step=5, value=None):
        self._rec("volume", op, step, value)
        return None

    def hotkey(self, keys):
        self._rec("hotkey", tuple(keys))

    def type_text(self, text):
        self._rec("type_text", text)

    def window(self, op, app):
        self._rec("window", op, app)
        return True

    def system(self, op, delay=0):
        self._rec("system", op, delay)

    def sensed(self, name):
        return self.senses.get(name)

    def foreground_app(self):
        return self.foreground

    def hotkey_ex(self, keys, hold_ms=0, scancode=False):
        self._rec("hotkey", tuple(keys), hold_ms, scancode)

    def mouse(self, op, x=None, y=None, amount=0, button="left"):
        self._rec("mouse", op, x, y, amount, button)

    def pointer(self, dx, dy, wheel=0, hwheel=0):
        self.calls.append(("pointer", dx, dy, wheel, hwheel))     # many a second: not logged one by one

    def bluetooth(self, on=None):
        if on is not None:
            self._rec("bluetooth", on)
            self.bt = on
        return getattr(self, "bt", True)

    def clipboard_get(self):
        return self.clipboard

    def clipboard_set(self, text):
        self._rec("clipboard_set", text)
        self.clipboard = text

    def audio_devices(self, kind="output"):
        return [dict(d) for d in self.devices[kind]]

    def set_audio_device(self, device_id, kind="output"):
        self._rec("set_audio_device", device_id, kind)
        for d in self.devices[kind]:
            d["default"] = d["id"] == device_id

    def app_volume(self, app, op, step=5, value=None):
        self._rec("app_volume", app, op, step, value)
        cur = self.app_levels.get(app, 100)
        cur = {"up": min(100, cur + step), "down": max(0, cur - step), "set": value}.get(op, cur)
        self.app_levels[app] = cur
        return cur

    def get_app_volume(self, app):
        return self.app_levels.get(app)

    def get_volume(self, kind="output"):
        return self.levels[kind]

    def set_level(self, kind, value):
        self._rec("set_level", kind, value)
        self.levels[kind] = value

    def brightness(self, op, step=10, value=None):
        self._rec("brightness", op, step, value)
        self.bright = {"up": min(100, self.bright + step), "down": max(0, self.bright - step), "set": value}[op]
        return self.bright

    def get_brightness(self):
        return self.bright

    def kbd_light(self, level):
        self._rec("kbd_light", level)
        self.kbd = level
        return level

    def has_kbd_light(self):
        return True

    def foreground_window(self):
        return self.foreground, self.title

    def now_playing(self):
        return self.playing

    def record_start(self):
        self.recording = []

    def record_stop(self):
        self.recording = None
        return list(self.recorded)
