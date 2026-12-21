"""Control Center on the phone: the PC's sound, screen, music and power, without making buttons for them.

  {"t": "ctl.get", "id": N}                         -> {"t": "ctl", "id": N, "state": {...}}
  {"t": "ctl.do", "id": N, "op": OP, ...}           -> {"t": "ctl", "id": N, "state": {...}, "error"?, "text"?}

OP: volume (value 0-100) | mute | mic | output (device) | brightness (value) | media (action: play_pause,
next, prev) | power (action: lock, sleep, display_off, restart, shutdown, cancel_shutdown) | tool (action:
screenshot, taskmgr, desktop) | clipboard | bluetooth (on)
State: volume, muted, mic_muted, brightness, outputs [{id, name, default}], np {title, artist, playing,
icon} or null, bluetooth (true / false / null = none).
"""
from __future__ import annotations

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor

from ..actions.extra import KBD_LEVEL, kbd_apply

log = logging.getLogger(__name__)

POWER = {"lock": 0, "sleep": 0, "display_off": 0, "restart": 10, "shutdown": 10, "cancel_shutdown": 0}
TOOLS = {"screenshot": ["win", "shift", "s"], "taskmgr": ["ctrl", "shift", "esc"], "desktop": ["win", "d"]}
MEDIA = ("play_pause", "next", "prev")
# What a phone set to "Press, but no programs or scripts" may still do with the power buttons.
SAFE_POWER = ("lock", "display_off", "cancel_shutdown")


class PcControl:
    def __init__(self, server):
        self.server = server
        self._bt: tuple[float, bool | None] = (0.0, None)
        self._bt_task: asyncio.Future | None = None
        self._bright: tuple[float, int | None] = (0.0, None)
        self._bright_task: asyncio.Future | None = None
        # Threads of its own: Control Center must answer at once, whatever buttons and live tiles are doing.
        self._noted: set[str] = set()
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="control",
                                        initializer=server.runner.platform.thread_init)

    @property
    def _p(self):
        return self.server.runner.platform

    def _note(self, what: str, why) -> None:
        """Logs once per kind of problem why Control Center can't show a level (the phone then shows it empty)."""
        text = f"{what}: {why.__class__.__name__ + ': ' if isinstance(why, Exception) else ''}{why}"
        if text not in self._noted:
            self._noted.add(text)
            log.info("Control Center can't read the %s", text)

    async def _call(self, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(self._pool, fn, *args)

    def _brightness(self) -> int | None:
        """Reading a laptop's brightness takes Windows a second or two: kept, and read again every 15 s."""
        stamp, value = self._bright
        if time.monotonic() - stamp > 15 and (self._bright_task is None or self._bright_task.done()):
            async def ask():
                try:
                    v = await self._call(self._p.get_brightness)
                except Exception as e:  # noqa: BLE001 - no brightness control on this PC
                    v = None
                    self._note("brightness", e)
                if v is None:
                    self._note("brightness", "no screen here reports its brightness")
                self._bright = (time.monotonic(), v)
            self._bright_task = asyncio.ensure_future(ask())
        return value

    def _bluetooth(self) -> bool | None:
        """The last known state; asks Windows again in the background when it is older than 20 s."""
        stamp, value = self._bt
        if time.monotonic() - stamp > 20 and (self._bt_task is None or self._bt_task.done()):
            async def ask():
                v = await asyncio.get_running_loop().run_in_executor(None, self._p.bluetooth, None)
                self._bt = (time.monotonic(), v)
            self._bt_task = asyncio.ensure_future(ask())
        return value

    async def state(self) -> dict:
        p = self._p
        out: dict = {"bluetooth": self._bluetooth(), "brightness": self._brightness()}
        for key, fn, args in (("volume", p.get_volume, ("output",)), ("muted", p.sensed, ("mute",)),
                              ("mic_muted", p.sensed, ("mic_mute",))):
            try:
                out[key] = await self._call(fn, *args)
            except Exception as e:  # noqa: BLE001 - one missing device must not hide the rest
                out[key] = None
                self._note(key, e)
            if out[key] is None:
                self._note(key, "Windows gave no value")
        # The keyboard light: its level as DeskMat last set it (None = this PC has none DeskMat can set).
        try:
            out["kbd"] = KBD_LEVEL["level"] if await self._call(p.has_kbd_light) else None
        except Exception:  # noqa: BLE001
            out["kbd"] = None
        try:
            out["outputs"] = await self._call(p.audio_devices, "output")
        except Exception:  # noqa: BLE001
            out["outputs"] = []
        try:
            np = await self.server.live._now_playing()   # noqa: SLF001 - shares its cover-art cache
            out["np"] = {"title": np.get("label", ""), "artist": np.get("sub", ""), "playing": bool(np.get("on")),
                         "app": np.get("app", ""),
                         "icon": np.get("icon")} if np and np.get("label") not in (None, "", "Unknown") else None
        except Exception:  # noqa: BLE001
            out["np"] = None
        return out

    async def do(self, device_id: str, role: str, data: dict) -> dict:
        """Carries out one ctl.do. Returns extra reply fields: error (text for people) or text."""
        if role == "view":
            return {"error": "This phone may only look (see Phones on the PC)"}
        p = self._p
        op = data.get("op")
        action = data.get("action")
        try:
            if op == "volume":
                await self._call(p.set_level, "output", _level(data.get("value")))
            elif op == "mute":
                await self._call(p.volume, "toggle_mute", 5, None)
            elif op == "mic":
                await self._call(p.volume, "mic_toggle_mute", 5, None)
            elif op == "output":
                await self._call(p.set_audio_device, str(data.get("device", "")), "output")
            elif op == "brightness":
                level = _level(data.get("value"))
                await self._call(p.brightness, "set", 10, level)
                self._bright = (time.monotonic(), level)
            elif op == "kbd_light":
                v = data.get("value")
                if isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 3:
                    await self._call(kbd_apply, p, "set", v)
                else:
                    await self._call(kbd_apply, p, "cycle", None)
            elif op == "media" and action in MEDIA:
                await self._call(p.media, action)
            elif op == "power" and action in POWER:
                if role == "safe" and action not in SAFE_POWER:
                    return {"error": "This phone may not restart or shut down the PC (see Phones on the PC)"}
                log.info("Phone '%s': %s", self.server.devices.name_of(device_id), action)
                await self._call(p.system, action, POWER[action])
            elif op == "tool" and action in TOOLS:
                await self._call(p.hotkey, TOOLS[action])
            elif op == "clipboard":
                return {"text": (await self._call(p.clipboard_get))[:100_000]}
            elif op == "bluetooth":
                v = await asyncio.get_running_loop().run_in_executor(None, p.bluetooth, data.get("on") is True)
                self._bt = (time.monotonic(), v)
                if v is None:
                    return {"error": "This PC has no Bluetooth that Windows lets apps switch"}
            else:
                return {"error": f"Unknown control '{op}'"}
        except Exception as e:  # noqa: BLE001 - shown on the phone
            return {"error": str(e) or e.__class__.__name__}
        return {}


def _level(v) -> int:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ValueError("the value must be a number 0-100")
    return max(0, min(100, round(v)))
