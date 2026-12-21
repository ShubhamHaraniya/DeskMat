"""Encrypts saved passwords with Windows' own per-user key (DPAPI).

The result can only be read by the same Windows account on the same PC. Programs that run as that
account can still ask Windows to decrypt it; what this stops is a copied or synced plugins.json
giving the passwords away. On other systems the text is stored as it is (the file is private to
the user), until those get a keychain of their own.
"""
from __future__ import annotations

import base64
import logging
import sys

log = logging.getLogger(__name__)
PREFIX = "dpapi:"


def _dpapi(data: bytes, encrypt: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
    fn = crypt32.CryptProtectData if encrypt else crypt32.CryptUnprotectData
    ui_forbidden = 0x1
    if not fn(ctypes.byref(src), None, None, None, None, ui_forbidden, ctypes.byref(out)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel32.LocalFree(out.data)


def is_protected(value) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def protect(text: str) -> str:
    if not text or sys.platform != "win32":
        return text
    return PREFIX + base64.b64encode(_dpapi(text.encode("utf-8"), True)).decode("ascii")


def unprotect(value: str) -> str:
    if not is_protected(value):
        return value
    try:
        return _dpapi(base64.b64decode(value[len(PREFIX):]), False).decode("utf-8")
    except (OSError, ValueError, AttributeError) as e:
        log.error("A saved password can't be read (it was saved by another Windows account or PC). "
                  "Enter it again on the Plugins page. %s", e)
        return ""
