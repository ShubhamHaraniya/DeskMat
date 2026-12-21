"""Records key presses for a macro, through a low-level keyboard hook that exists only while the user
records in the PC window (at most LIMIT seconds). Keys still reach the app in front as usual."""
from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes

from ...core.keynames import NAME_OF_VK

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP, WM_QUIT = 0x0100, 0x0101, 0x0104, 0x0105, 0x0012
LLKHF_INJECTED = 0x10
LIMIT = 60.0


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD)
user32.SetWindowsHookExW.restype = wintypes.HHOOK
user32.CallNextHookEx.argtypes = (wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.UnhookWindowsHookEx.argtypes = (wintypes.HHOOK,)
user32.ToUnicode.argtypes = (wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_ubyte), wintypes.LPWSTR,
                             ctypes.c_int, wintypes.UINT)
user32.GetKeyState.argtypes = (ctypes.c_int,)
user32.PostThreadMessageW.argtypes = (wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


class Recorder:
    def __init__(self):
        self.events: list[tuple[float, str, bool, str]] = []
        self._thread: threading.Thread | None = None
        self._tid = 0
        self._t0 = 0.0
        self._shift = False

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _char(self, vk: int, scan: int) -> str:
        state = (ctypes.c_ubyte * 256)()
        if self._shift:
            state[0x10] = 0x80
        if user32.GetKeyState(0x14) & 1:      # Caps Lock
            state[0x14] = 0x01
        buf = ctypes.create_unicode_buffer(8)
        n = user32.ToUnicode(vk, scan, state, buf, 8, 0x4)    # 0x4: don't disturb dead keys
        return buf.value[:n] if n > 0 else ""

    def start(self) -> None:
        if self.running:
            return
        self.events = []
        ready = threading.Event()

        def run():
            self._tid = kernel32.GetCurrentThreadId()

            @HOOKPROC
            def proc(code, wparam, lparam):
                if code >= 0:
                    k = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    if not k.flags & LLKHF_INJECTED:          # not DeskMat's own key presses
                        down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
                        name = NAME_OF_VK.get(k.vkCode)
                        if k.vkCode in (0xA0, 0xA1, 0x10):
                            self._shift = down
                        if name and time.monotonic() - self._t0 < LIMIT:
                            ch = self._char(k.vkCode, k.scanCode) if down else ""
                            self.events.append((time.monotonic() - self._t0, name, down, ch))
                return user32.CallNextHookEx(None, code, wparam, lparam)

            hook = user32.SetWindowsHookExW(WH_KEYBOARD_LL, proc, None, 0)
            self._t0 = time.monotonic()
            ready.set()
            msg = wintypes.MSG()
            end = self._t0 + LIMIT
            while time.monotonic() < end:
                if user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                    if msg.message == WM_QUIT:
                        break
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
                else:
                    time.sleep(0.01)
            if hook:
                user32.UnhookWindowsHookEx(hook)

        self._thread = threading.Thread(target=run, name="recorder", daemon=True)
        self._thread.start()
        ready.wait(2)

    def stop(self) -> list[tuple[float, str, bool, str]]:
        if self._thread:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
            self._thread.join(2)
            self._thread = None
        return list(self.events)
