"""Screen brightness: external monitors over DDC/CI (dxva2), laptop screens through WMI."""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
from ctypes import wintypes

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
dxva2 = ctypes.WinDLL("dxva2", use_last_error=True)


class PHYSICAL_MONITOR(ctypes.Structure):
    _fields_ = [("handle", wintypes.HANDLE), ("description", wintypes.WCHAR * 128)]


MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                     wintypes.LPARAM)
user32.EnumDisplayMonitors.argtypes = (wintypes.HDC, ctypes.c_void_p, MONITORENUMPROC, wintypes.LPARAM)
dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR.argtypes = (wintypes.HMONITOR, ctypes.POINTER(wintypes.DWORD))
dxva2.GetPhysicalMonitorsFromHMONITOR.argtypes = (wintypes.HMONITOR, wintypes.DWORD, ctypes.POINTER(PHYSICAL_MONITOR))
dxva2.DestroyPhysicalMonitors.argtypes = (wintypes.DWORD, ctypes.POINTER(PHYSICAL_MONITOR))
dxva2.GetMonitorBrightness.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(wintypes.DWORD),
                                       ctypes.POINTER(wintypes.DWORD))
dxva2.SetMonitorBrightness.argtypes = (wintypes.HANDLE, wintypes.DWORD)
CREATE_NO_WINDOW = 0x08000000


def _physical_monitors() -> list:
    handles: list = []

    @MONITORENUMPROC
    def cb(hmon, hdc, rect, data):
        n = wintypes.DWORD()
        if dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(hmon, ctypes.byref(n)) and n.value:
            arr = (PHYSICAL_MONITOR * n.value)()
            if dxva2.GetPhysicalMonitorsFromHMONITOR(hmon, n.value, arr):
                handles.append(arr)
        return True

    user32.EnumDisplayMonitors(None, None, cb, 0)
    return handles


def _ddc(value: int | None) -> list[int]:
    """Reads (value None) or sets the brightness of every DDC/CI monitor; returns their levels 0-100."""
    levels = []
    for arr in _physical_monitors():
        try:
            for m in arr:
                lo, cur, hi = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
                if not dxva2.GetMonitorBrightness(m.handle, ctypes.byref(lo), ctypes.byref(cur), ctypes.byref(hi)):
                    continue           # the monitor doesn't allow it (DDC/CI off in its menu)
                span = max(1, hi.value - lo.value)
                if value is not None:
                    raw = lo.value + round(span * value / 100)
                    if dxva2.SetMonitorBrightness(m.handle, raw):
                        levels.append(value)
                else:
                    levels.append(round(100 * (cur.value - lo.value) / span))
        finally:
            dxva2.DestroyPhysicalMonitors(len(arr), arr)
    return levels


def _powershell() -> str:
    path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0",
                        "powershell.exe")
    return path if os.path.isfile(path) else "powershell.exe"


def _wmi(value: int | None) -> int | None:
    """The built-in screen of a laptop."""
    if value is None:
        cmd = "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop | " \
              "Select-Object -First 1).CurrentBrightness"
    else:
        cmd = ("Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop | "
               f"Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={int(value)}}} | "
               f"Out-Null; {int(value)}")
    try:
        r = subprocess.run([_powershell(), "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                           text=True, timeout=8, creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        return None
    out = r.stdout.strip()
    return int(out) if r.returncode == 0 and out.isdigit() else None


def get() -> int | None:
    levels = _ddc(None)
    if levels:
        return levels[0]
    return _wmi(None)


def set_level(value: int) -> int | None:
    value = max(0, min(100, int(value)))
    done = _ddc(value)
    laptop = _wmi(value)
    if not done and laptop is None:
        return None
    return value
