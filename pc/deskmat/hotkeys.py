"""Global keyboard shortcuts on the PC: a tile with "pcHotkey": ["ctrl", "alt", "f1"] can also be
pressed from the keyboard, whatever program is in front.

Windows owns the shortcuts (RegisterHotKey), so DeskMat never watches what you type. A shortcut
that Windows or another program already uses can't be taken; the editor shows that.
"""
from __future__ import annotations

import logging
import sys
import threading
from typing import Callable

from .core.config_store import ConfigStore

log = logging.getLogger(__name__)

MODS = {"alt": 1, "lalt": 1, "ralt": 1, "ctrl": 2, "control": 2, "lctrl": 2, "rctrl": 2,
        "shift": 4, "lshift": 4, "rshift": 4, "win": 8, "lwin": 8, "rwin": 8}
PHONE_ONLY = {"folder", "back", "profile"}
WM_QUIT, WM_HOTKEY, WM_SYNC = 0x0012, 0x0312, 0x8001
MOD_NOREPEAT = 0x4000


def parse(keys) -> tuple[int, str]:
    """["ctrl", "alt", "k"] -> (3, "k"). Raises ValueError with a message for the editor."""
    if not isinstance(keys, list) or not all(isinstance(k, str) and k.strip() for k in keys):
        raise ValueError("not a keyboard shortcut")
    names = [k.strip().lower() for k in keys]
    mods, rest = 0, []
    for n in names:
        if n in MODS:
            mods |= MODS[n]
        else:
            rest.append(n)
    if len(rest) != 1:
        raise ValueError("use Ctrl, Alt or Win plus one other key")
    if not mods & 0b1011 and not (rest[0][0] == "f" and rest[0][1:].isdigit()):
        raise ValueError("add Ctrl, Alt or Win, or the key would stop working everywhere else")
    return mods, rest[0]


def wanted(cfg: dict) -> tuple[dict[tuple[int, str], str], dict[str, str]]:
    """({shortcut: tile id}, {tile id: problem}) for every tile in every profile."""
    found: dict[tuple[int, str], str] = {}
    errors: dict[str, str] = {}
    for p in cfg["profiles"]:
        for pg in p["pages"]:
            for t in pg.get("tiles", []):
                if not t.get("pcHotkey"):
                    continue
                if (t.get("action") or {}).get("type") in PHONE_ONLY | {None}:
                    continue
                try:
                    combo = parse(t["pcHotkey"])
                except ValueError as e:
                    errors[t["id"]] = str(e)
                    continue
                if combo in found:
                    errors[t["id"]] = "another button already has this shortcut"
                else:
                    found[combo] = t["id"]
    return found, errors


class HotkeyManager:
    """Registers the shortcuts on a thread of its own, because Windows delivers them there."""

    def __init__(self, config: ConfigStore, on_press: Callable[[str], None], enabled: bool = True):
        self.config = config
        self.on_press = on_press
        self.enabled = enabled and sys.platform == "win32"
        self.errors: dict[str, str] = {}
        self._active: dict[int, str] = {}
        self._combos: dict[tuple[int, str], str] | None = None
        self._thread: threading.Thread | None = None
        self._tid = 0

    def start(self) -> None:
        self.config.on_change = self.sync
        if not self.enabled:
            self.errors = wanted(self.config.get())[1]
            return
        ready = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(ready,), name="hotkeys", daemon=True)
        self._thread.start()
        ready.wait(5)

    def sync(self) -> None:
        """The config changed. Can be called from any thread."""
        if self._thread:
            self._post(WM_SYNC)
        else:
            self.errors = wanted(self.config.get())[1]

    def stop(self) -> None:
        if self._thread:
            self._post(WM_QUIT)
            self._thread.join(timeout=2)
            self._thread = None

    def _post(self, msg: int, wparam: int = 0) -> None:
        import ctypes
        ctypes.windll.user32.PostThreadMessageW(self._tid, msg, wparam, 0)

    def _run(self, ready: threading.Event) -> None:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        msg = wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)      # creates this thread's message queue
        self._tid = ctypes.windll.kernel32.GetCurrentThreadId()
        self._register(user32)
        ready.set()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            try:
                if msg.message == WM_HOTKEY:
                    tile = self._active.get(msg.wParam)
                    if tile:
                        self.on_press(tile)
                elif msg.message == WM_SYNC:
                    self._register(user32)
            except Exception:  # a bad config must not end the thread
                log.exception("Hotkeys failed")
        self._clear(user32)

    def _clear(self, user32) -> None:
        for i in self._active:
            user32.UnregisterHotKey(None, i)
        self._active = {}

    def _register(self, user32) -> None:
        import ctypes
        from .platform.windows.keys import VK
        combos, errors = wanted(self.config.get())
        if combos == self._combos and not self.errors and not errors:
            return
        self._clear(user32)
        for i, ((mods, key), tile) in enumerate(combos.items(), 1):
            if key not in VK:
                errors[tile] = f"unknown key '{key}'"
            elif user32.RegisterHotKey(None, i, mods | MOD_NOREPEAT, VK[key]):
                self._active[i] = tile
            else:
                err = ctypes.get_last_error()
                errors[tile] = "Windows or another program already uses this shortcut" if err == 1409 \
                    else f"Windows refused this shortcut (error {err})"
        self._combos, self.errors = combos, errors
        for tile, e in errors.items():
            log.warning("PC shortcut of button '%s': %s", tile, e)
        if self._active:
            log.info("%d PC shortcut(s) active", len(self._active))
