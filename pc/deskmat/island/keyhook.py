"""The island's shortcut (Ctrl+Space by default), with press AND release.

It also reports Esc presses (without taking them from the app), so pressing Esc twice stops a running task.

A normal Windows hotkey only reports the press, and lets the held key auto-repeat into the app in front. A
low-level keyboard hook sees both, and swallows the shortcut's key while it's held, so holding Ctrl+Space to talk
never types spaces into your document. The hook only reads two keys' state per key event and hands everything
else to a worker thread (Windows drops hooks that are slow).
"""
from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable

log = logging.getLogger(__name__)

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_QUIT = 0x12
LLKHF_INJECTED = 0x10
VK = {"space": 0x20, "d": 0x44, "ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B}
MOD_VKS = {"ctrl": (0xA2, 0xA3, 0x11), "alt": (0xA4, 0xA5, 0x12), "shift": (0xA0, 0xA1, 0x10), "win": (0x5B, 0x5C)}


def parse(combo: str) -> tuple[frozenset[str], int]:
    parts = [p.strip().lower() for p in combo.split("+") if p.strip()]
    mods = frozenset(p for p in parts if p in MOD_VKS)
    keys = [p for p in parts if p not in MOD_VKS]
    if len(keys) != 1 or keys[0] not in VK or not mods:
        raise ValueError(f"unsupported shortcut {combo!r}")
    return mods, VK[keys[0]]


class KeyHook:
    """on_down() when the shortcut goes down, on_up() when its key (or a modifier) is let go."""

    def __init__(self, combo: str, on_down: Callable[[], None], on_up: Callable[[], None],
                 on_escape: Callable[[], None] | None = None):
        self.mods, self.key = parse(combo)
        self.on_down, self.on_up, self.on_escape = on_down, on_up, on_escape
        self._held = False
        self._tid = 0
        self._thread: threading.Thread | None = None
        self._events: queue.Queue = queue.Queue()
        self._worker = threading.Thread(target=self._deliver, name="island-keys", daemon=True)

    def start(self) -> None:
        ready = threading.Event()
        self._worker.start()
        self._thread = threading.Thread(target=self._run, args=(ready,), name="island-hook", daemon=True)
        self._thread.start()
        ready.wait(3)

    def stop(self) -> None:
        if self._tid:
            import ctypes
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        self._events.put(None)

    def _deliver(self) -> None:
        while True:
            ev = self._events.get()
            if ev is None:
                return
            try:
                if ev == "down" and "win" in self.mods:
                    # Windows opens Start when Win goes up with no other key seen; a harmless unassigned key stops it
                    import ctypes
                    ctypes.windll.user32.keybd_event(0xE8, 0, 0, 0)
                    ctypes.windll.user32.keybd_event(0xE8, 0, 2, 0)
                if ev == "esc":
                    if self.on_escape:
                        self.on_escape()
                    continue
                (self.on_down if ev == "down" else self.on_up)()
            except Exception:  # noqa: BLE001
                log.exception("island shortcut")

    def _run(self, ready: threading.Event) -> None:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        class KBD(ctypes.Structure):
            _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                        ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

        PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
        user32.CallNextHookEx.restype = ctypes.c_ssize_t
        user32.SetWindowsHookExW.argtypes = (ctypes.c_int, PROC, wintypes.HINSTANCE, wintypes.DWORD)
        user32.SetWindowsHookExW.restype = wintypes.HHOOK
        user32.GetAsyncKeyState.restype = ctypes.c_short
        # 64-bit handles: without these, ctypes cuts them to 32 bits and Windows refuses the hook (error 126)
        kernel32.GetModuleHandleW.restype = wintypes.HMODULE
        kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
        user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
        user32.GetMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT)
        mod_vks = [MOD_VKS[m] for m in self.mods]
        others = [vks for m, vks in MOD_VKS.items() if m not in self.mods]

        def down(vk):
            return user32.GetAsyncKeyState(vk) & 0x8000

        def hook(n, wparam, lparam):
            if n == 0:
                k = ctypes.cast(lparam, ctypes.POINTER(KBD)).contents
                if not k.flags & LLKHF_INJECTED:
                    pressed = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
                    if k.vkCode == 0x1B and pressed and self.on_escape:
                        self._events.put("esc")             # seen, never swallowed: Esc still works in your app
                    if k.vkCode == self.key:
                        if pressed:
                            if self._held:
                                return 1                    # auto-repeat while held: swallowed
                            if all(any(down(v) for v in vks) for vks in mod_vks) \
                                    and not any(any(down(v) for v in vks) for vks in others):
                                self._held = True
                                self._events.put("down")
                                return 1
                        elif self._held:
                            self._held = False
                            self._events.put("up")
                            return 1
                    elif self._held and not pressed and any(k.vkCode in vks for vks in mod_vks):
                        self._held = False                  # the modifier came up first
                        self._events.put("up")
            return user32.CallNextHookEx(None, n, wparam, lparam)

        self._proc = PROC(hook)                             # kept alive as long as the hook
        h = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not h:                                           # low-level hooks also accept no module at all
            h = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._proc, None, 0)
        self._tid = kernel32.GetCurrentThreadId()
        ready.set()
        if not h:
            log.warning("The island's shortcut couldn't be set up (error %s)", ctypes.get_last_error())
            return
        log.info("Island shortcut is on")
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        user32.UnhookWindowsHookEx(h)
