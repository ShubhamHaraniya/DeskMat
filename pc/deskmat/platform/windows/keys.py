"""Keyboard input through the Win32 SendInput API (no extra packages)."""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

from ..base import PlatformError

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
MAPVK_VK_TO_VSC = 0
ULONG_PTR = ctypes.c_size_t


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTUNION(ctypes.Union):
    # MOUSEINPUT is the largest member; it must be here so sizeof(INPUT) matches Windows.
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTUNION)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT

from ...core.keynames import EXTENDED, VK  # noqa: E402  (the key table is shared with the importers)


def vk_of(name: str) -> int:
    key = name.strip().lower()
    if key not in VK:
        raise PlatformError(f"Unknown key '{name}'")
    return VK[key]


KEYEVENTF_SCANCODE = 0x0008
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
GAP = 0.012     # seconds between pressing and releasing: some apps miss keys that are up again at once


def _key_input(vk: int, up: bool, scancode: bool = False) -> INPUT:
    flags = KEYEVENTF_KEYUP if up else 0
    if vk in EXTENDED:
        flags |= KEYEVENTF_EXTENDEDKEY
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    if scancode and scan:
        # Games read the hardware scan code, not the virtual key.
        return INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags | KEYEVENTF_SCANCODE,
                                                        time=0, dwExtraInfo=0))
    return INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0))


def press_combo(vks: list[int], hold: float = GAP, scancode: bool = False) -> None:
    """Press all keys in order, wait a moment, then release them in reverse order."""
    _send([_key_input(vk, False, scancode) for vk in vks])
    try:
        if hold > 0:
            time.sleep(hold)
    finally:
        _send([_key_input(vk, True, scancode) for vk in reversed(vks)])


def nudge() -> None:
    """A mouse 'move' by zero pixels: counts as input from DeskMat (so Windows lets it bring a window
    to the front) without pressing anything in the app that is in front."""
    _send([INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=0, dy=0, mouseData=0, dwFlags=MOUSEEVENTF_MOVE,
                                                  time=0, dwExtraInfo=0))])


def wait_for_modifiers(timeout: float = 1.5) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end and any(user32.GetAsyncKeyState(VK[m]) & 0x8000
                                         for m in ("ctrl", "alt", "shift", "lwin", "rwin")):
        time.sleep(0.01)


KEYEVENTF_UNICODE = 0x0004


def _unicode_input(unit: int, up: bool) -> INPUT:
    flags = KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0)
    return INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=0, wScan=unit, dwFlags=flags, time=0, dwExtraInfo=0))


def type_text(text: str) -> None:
    """Types any Unicode text into the focused window. Newlines press Enter, tabs press Tab.
    Works regardless of the keyboard layout because characters are sent, not keys."""
    events: list[INPUT] = []
    for ch in text.replace("\r\n", "\n").replace("\r", "\n"):
        if ch == "\n":
            events += [_key_input(VK["enter"], False), _key_input(VK["enter"], True)]
        elif ch == "\t":
            events += [_key_input(VK["tab"], False), _key_input(VK["tab"], True)]
        else:
            data = ch.encode("utf-16-le")  # characters outside the BMP become two units
            for i in range(0, len(data), 2):
                unit = int.from_bytes(data[i:i + 2], "little")
                events += [_unicode_input(unit, False), _unicode_input(unit, True)]
    for i in range(0, len(events), 200):  # keep each SendInput call small
        _send(events[i:i + 200])


# ---- mouse ------------------------------------------------------------------------------------------
_BUTTONS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL, WHEEL_DELTA = 0x0800, 0x1000, 120
user32.SetCursorPos.argtypes = (ctypes.c_int, ctypes.c_int)
user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)


def _mouse_input(flags: int, data: int = 0) -> INPUT:
    return INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=0, dy=0, mouseData=ctypes.c_ulong(data & 0xFFFFFFFF).value,
                                                  dwFlags=flags, time=0, dwExtraInfo=0))


def mouse(op: str, x: int | None, y: int | None, amount: int, button: str) -> None:
    if op == "move_by":
        p = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        user32.SetCursorPos(p.x + int(x or 0), p.y + int(y or 0))
        return
    if x is not None and y is not None:
        user32.SetCursorPos(int(x), int(y))
    if op == "move":
        return
    if op in ("scroll", "hscroll"):
        # Positive amount = up (scroll) or right (hscroll), in notches.
        _send([_mouse_input(MOUSEEVENTF_WHEEL if op == "scroll" else MOUSEEVENTF_HWHEEL, int(amount) * WHEEL_DELTA)])
        return
    btn = {"right_click": "right", "middle_click": "middle"}.get(op, button)
    down, up = _BUTTONS[btn]
    if op == "down":
        _send([_mouse_input(down)])
    elif op == "up":
        _send([_mouse_input(up)])
    else:
        clicks = 2 if op == "double_click" else 1
        for _ in range(clicks):
            _send([_mouse_input(down), _mouse_input(up)])
            if clicks == 2:
                time.sleep(0.03)


def pointer(dx: int, dy: int, wheel: int = 0, hwheel: int = 0) -> None:
    """Moves the pointer by dx/dy (relative, like a real mouse, so Windows' pointer speed applies)
    and scrolls by wheel/hwheel in wheel units (120 = one notch; smaller steps scroll smoothly)."""
    events = []
    if dx or dy:
        events.append(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(dx=int(dx), dy=int(dy), mouseData=0,
                                                         dwFlags=MOUSEEVENTF_MOVE, time=0, dwExtraInfo=0)))
    if wheel:
        events.append(_mouse_input(MOUSEEVENTF_WHEEL, int(wheel)))
    if hwheel:
        events.append(_mouse_input(MOUSEEVENTF_HWHEEL, int(hwheel)))
    _send(events)


def _send(events: list[INPUT]) -> None:
    if not events:
        return
    arr = (INPUT * len(events))(*events)
    sent = user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))
    if sent != len(events):
        err = ctypes.get_last_error()
        raise PlatformError(f"SendInput was blocked (error {err}). "
                            "Windows blocks input into apps running as administrator "
                            "unless DeskMat also runs as administrator.")
