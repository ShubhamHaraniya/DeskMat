"""One DeskMat per data folder. A second start asks the first one to show its window, and the
installer uses the same channel to close a running DeskMat (DeskMat.exe --quit)."""
from __future__ import annotations

import ctypes
import hashlib
import threading
import time
from ctypes import wintypes
from pathlib import Path
from typing import Callable

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
for _name, _args in {
    "CreateMutexW": (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR),
    "OpenMutexW": (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR),
    "CreateEventW": (wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR),
    "OpenEventW": (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR),
}.items():
    getattr(k32, _name).argtypes = _args
    getattr(k32, _name).restype = wintypes.HANDLE
k32.SetEvent.argtypes = k32.CloseHandle.argtypes = (wintypes.HANDLE,)
k32.WaitForMultipleObjects.argtypes = (wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE), wintypes.BOOL, wintypes.DWORD)

ERROR_ALREADY_EXISTS = 183
SYNCHRONIZE = 0x00100000
EVENT_MODIFY_STATE = 0x0002
INFINITE = 0xFFFFFFFF


class Instance:
    def __init__(self, data_dir: Path):
        key = hashlib.sha256(str(Path(data_dir).resolve()).lower().encode()).hexdigest()[:16]
        self._name = f"Local\\DeskMat-{key}"          # Local = this Windows session only
        self._mutex = None
        self._events: list = []

    def acquire(self) -> bool:
        """False when another DeskMat already uses this data folder."""
        handle = k32.CreateMutexW(None, False, self._name)
        if not handle or ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            if handle:
                k32.CloseHandle(handle)
            return False
        self._mutex = handle
        self._events = [k32.CreateEventW(None, False, False, f"{self._name}-{e}") for e in ("open", "quit", "end")]
        return True

    def watch(self, on_open: Callable[[], None], on_quit: Callable[[], None]) -> None:
        handles = (wintypes.HANDLE * 3)(*self._events)

        def loop():
            while True:
                i = k32.WaitForMultipleObjects(3, handles, False, INFINITE)
                if i == 0:
                    on_open()
                elif i == 1:
                    on_quit()
                else:
                    return

        threading.Thread(target=loop, name="instance", daemon=True).start()

    def release(self) -> None:
        if self._mutex:
            k32.SetEvent(self._events[2])
            k32.CloseHandle(self._mutex)
            self._mutex = None

    # ---- called by the second process ----------------------------------------------------------
    def signal(self, what: str) -> bool:
        handle = k32.OpenEventW(EVENT_MODIFY_STATE, False, f"{self._name}-{what}")
        if not handle:
            return False
        if what == "open":      # lets the running DeskMat bring its window to the front
            ctypes.windll.user32.AllowSetForegroundWindow(0xFFFFFFFF)
        k32.SetEvent(handle)
        k32.CloseHandle(handle)
        return True

    def wait_gone(self, timeout: float = 15.0) -> bool:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            handle = k32.OpenMutexW(SYNCHRONIZE, False, self._name)
            if not handle:
                return True
            k32.CloseHandle(handle)
            time.sleep(0.1)
        return False
