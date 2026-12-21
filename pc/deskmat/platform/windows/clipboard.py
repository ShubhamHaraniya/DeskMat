"""Text on the Windows clipboard (CF_UNICODETEXT) through user32/kernel32."""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

from ..base import PlatformError

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.OpenClipboard.argtypes = (wintypes.HWND,)
user32.GetClipboardData.argtypes = (wintypes.UINT,)
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = (wintypes.UINT, wintypes.HANDLE)
user32.SetClipboardData.restype = wintypes.HANDLE
kernel32.GlobalAlloc.argtypes = (wintypes.UINT, ctypes.c_size_t)
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = (wintypes.HGLOBAL,)
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = (wintypes.HGLOBAL,)
kernel32.GlobalFree.argtypes = (wintypes.HGLOBAL,)

CF_UNICODETEXT = 13
CF_BITMAP, CF_DIB, CF_HDROP, CF_DIBV5 = 2, 8, 15, 17
user32.IsClipboardFormatAvailable.argtypes = (wintypes.UINT,)
GMEM_MOVEABLE = 0x0002


def _open() -> None:
    # Another program may have the clipboard open for a moment.
    for _ in range(20):
        if user32.OpenClipboard(None):
            return
        time.sleep(0.025)
    raise PlatformError("the clipboard is busy (another program is using it)")


def get_text() -> str:
    _open()
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def set_text(text: str) -> None:
    data = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(data)
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
    if not handle:
        raise PlatformError("not enough memory for the clipboard")
    ptr = kernel32.GlobalLock(handle)
    ctypes.memmove(ptr, data, size)
    kernel32.GlobalUnlock(handle)
    _open()
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            raise PlatformError("Windows refused the clipboard text")
        # From here Windows owns the memory.
    finally:
        user32.CloseClipboard()


def holds_more_than_text() -> bool:
    """A picture or copied files on the clipboard: putting text there for a moment would lose them."""
    return any(user32.IsClipboardFormatAvailable(f) for f in (CF_BITMAP, CF_DIB, CF_DIBV5, CF_HDROP))


def clear() -> None:
    _open()
    try:
        user32.EmptyClipboard()
    finally:
        user32.CloseClipboard()
