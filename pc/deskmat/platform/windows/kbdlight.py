"""Keyboard backlight on ASUS laptops, without administrator rights.

The keyboard's Aura lighting channel (USB HID, vendor 0x0B05, usage page 0xFF31) takes a feature report
5A BA C5 C4 <level 0-3>. Tested on a ROG Strix G513 (keyboard 0B05:1866). Fn+F2/F3 never reach Windows as keys
on these laptops, so this is the way to set the light. The keyboard can't report its level, so callers keep it.
"""
from __future__ import annotations

import ctypes
import logging
from ctypes import wintypes

log = logging.getLogger(__name__)

_INIT = bytes([0x5A, 0x41, 0x53, 0x55, 0x53, 0x20, 0x54, 0x65, 0x63, 0x68, 0x2E, 0x49, 0x6E, 0x63, 0x2E])  # "ASUS Tech.Inc."
_GENERIC_RW = 0xC0000000
_SHARE_RW = 3
_OPEN_EXISTING = 3
_INVALID = ctypes.c_void_p(-1).value


class _GUID(ctypes.Structure):
    _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]


class _IFACE(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("g", _GUID), ("flags", wintypes.DWORD), ("reserved", ctypes.c_void_p)]


class _CAPS(ctypes.Structure):
    _fields_ = [("Usage", ctypes.c_ushort), ("UsagePage", ctypes.c_ushort), ("InputLen", ctypes.c_ushort),
                ("OutputLen", ctypes.c_ushort), ("FeatureLen", ctypes.c_ushort), ("Reserved", ctypes.c_ushort * 17),
                ("rest", ctypes.c_ushort * 10)]


_found: tuple[str, int] | None = None
_searched = False
_inited = False


def _libs():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    hid = ctypes.WinDLL("hid", use_last_error=True)
    sa = ctypes.WinDLL("setupapi", use_last_error=True)
    k32.CreateFileW.restype = ctypes.c_void_p
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                wintypes.DWORD, ctypes.c_void_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    hid.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
    hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(_CAPS)]
    hid.HidD_SetFeature.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.ULONG]
    sa.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    sa.SetupDiGetClassDevsW.argtypes = [ctypes.POINTER(_GUID), ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD]
    sa.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(_GUID), wintypes.DWORD,
                                               ctypes.POINTER(_IFACE)]
    sa.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_IFACE), ctypes.c_void_p,
                                                    wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
    sa.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]
    return k32, hid, sa


def _find() -> tuple[str, int] | None:
    """The Aura channel's device path and feature-report length, or None when this PC has none."""
    k32, hid, sa = _libs()
    g = _GUID()
    hid.HidD_GetHidGuid(ctypes.byref(g))
    dev_set = sa.SetupDiGetClassDevsW(ctypes.byref(g), None, None, 0x12)   # present + interfaces
    if not dev_set or dev_set == _INVALID:
        return None
    try:
        i = 0
        while True:
            iface = _IFACE()
            iface.cbSize = ctypes.sizeof(_IFACE)
            if not sa.SetupDiEnumDeviceInterfaces(dev_set, None, ctypes.byref(g), i, ctypes.byref(iface)):
                return None
            i += 1
            need = wintypes.DWORD(0)
            sa.SetupDiGetDeviceInterfaceDetailW(dev_set, ctypes.byref(iface), None, 0, ctypes.byref(need), None)
            buf = ctypes.create_string_buffer(need.value)
            ctypes.c_uint32.from_buffer(buf).value = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            if not sa.SetupDiGetDeviceInterfaceDetailW(dev_set, ctypes.byref(iface), buf, need, ctypes.byref(need), None):
                continue
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            if "vid_0b05" not in path.lower():
                continue
            h = k32.CreateFileW(path, 0, _SHARE_RW, None, _OPEN_EXISTING, 0, None)
            if not h or h == _INVALID:
                continue
            try:
                pp = ctypes.c_void_p()
                if not hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
                    continue
                caps = _CAPS()
                hid.HidP_GetCaps(pp, ctypes.byref(caps))
                hid.HidD_FreePreparsedData(pp)
                if caps.UsagePage == 0xFF31 and caps.FeatureLen > 0:
                    return path, caps.FeatureLen
            finally:
                k32.CloseHandle(h)
    finally:
        sa.SetupDiDestroyDeviceInfoList(dev_set)


def _send(path: str, length: int, msg: bytes) -> None:
    k32, hid, _ = _libs()
    h = k32.CreateFileW(path, _GENERIC_RW, _SHARE_RW, None, _OPEN_EXISTING, 0, None)
    if not h or h == _INVALID:
        raise OSError(ctypes.get_last_error(), "cannot open the keyboard's lighting channel")
    try:
        buf = ctypes.create_string_buffer(msg.ljust(max(length, len(msg)), b"\0"), max(length, len(msg)))
        if not hid.HidD_SetFeature(h, buf, max(length, len(msg))):
            raise OSError(ctypes.get_last_error(), "the keyboard refused the light setting")
    finally:
        k32.CloseHandle(h)


def available() -> bool:
    global _found, _searched
    if not _searched:
        _searched = True
        try:
            _found = _find()
        except OSError as e:
            log.info("Keyboard light: %s", e)
            _found = None
        log.info("Keyboard light control: %s", "ASUS Aura channel found" if _found else "not available on this PC")
    return _found is not None


def set_level(level: int) -> None:
    """Keyboard backlight 0 (off) to 3 (brightest)."""
    global _inited, _found, _searched
    if not available():
        raise OSError("this PC's keyboard light can't be set by DeskMat")
    path, length = _found
    try:
        if not _inited:
            _send(path, length, _INIT)
            _inited = True
        _send(path, length, bytes([0x5A, 0xBA, 0xC5, 0xC4, max(0, min(3, level))]))
    except OSError:
        _found, _searched, _inited = None, False, False      # the keyboard may have been re-plugged: look again next time
        raise
