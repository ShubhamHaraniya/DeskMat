"""Start with Windows, through the per-user Run key (no admin rights needed)."""
from __future__ import annotations

import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "DeskMat"


def launch_command() -> str:
    if getattr(sys, "frozen", False):  # the packaged app
        return f'"{sys.executable}"'
    exe = Path(sys.executable)
    pythonw = exe.with_name("pythonw.exe")
    launcher = Path(__file__).resolve().parents[2] / "deskmat_tray.pyw"
    return f'"{pythonw if pythonw.exists() else exe}" "{launcher}"'


def is_supported() -> bool:
    return sys.platform == "win32"


def is_enabled() -> bool:
    if not is_supported():
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, VALUE_NAME)
            return True
    except FileNotFoundError:
        return False


def refresh() -> None:
    """Autostart may still point to an earlier copy (from source, say): use the packaged app from now on."""
    if not is_supported() or not getattr(sys, "frozen", False) or not is_enabled():
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
        if winreg.QueryValueEx(k, VALUE_NAME)[0] != launch_command():
            set_enabled(True)


def set_enabled(enabled: bool) -> None:
    if not is_supported():
        raise RuntimeError("Autostart is only implemented for Windows so far")
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, VALUE_NAME)
            except FileNotFoundError:
                pass
