r"""Loading Qt where Python comes from Anaconda.

Qt 6 imports `icuuc.dll` and expects Windows' own (System32), whose functions have plain names (ucnv_close).
Anaconda's Python adds `anaconda3\Library\bin` to the DLL search path, and that folder has conda's ICU 73
`icuuc.dll`, whose functions are versioned (ucnv_close_73). Windows loads conda's, and Qt fails with "DLL load
failed while importing QtCore: The specified procedure could not be found" (found by comparing Qt's import table
with the DLLs on a real PC). Loading Windows' icuuc.dll by full path first makes Windows use it for Qt. Qt's own
C++ runtime is loaded first too, for Pythons that bring an older one.

    python -m deskmat.qtload            prints "OK" when the native island can start, else why not
"""
from __future__ import annotations

import importlib.util
import os
import sys

RUNTIME = ("vcruntime140_1.dll", "msvcp140.dll", "msvcp140_1.dll", "msvcp140_2.dll", "msvcp140_codecvt_ids.dll",
           "concrt140.dll")


def preload() -> list[str]:
    """Loads PySide6's own C++ runtime before anything else can load an older one. Returns what it loaded."""
    if sys.platform != "win32":
        return []
    import ctypes
    loaded = []
    system_icu = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "icuuc.dll")
    if os.path.isfile(system_icu):
        try:
            ctypes.WinDLL(system_icu)
            loaded.append("icuuc.dll (Windows)")
        except OSError:
            pass
    for pkg in ("shiboken6", "PySide6"):
        try:
            spec = importlib.util.find_spec(pkg)             # finds the folder without importing anything
        except (ImportError, ValueError):
            spec = None
        if not spec or not spec.submodule_search_locations:
            continue
        folder = list(spec.submodule_search_locations)[0]
        try:
            os.add_dll_directory(folder)
        except (OSError, AttributeError):
            pass
        for name in RUNTIME:
            path = os.path.join(folder, name)
            if name not in loaded and os.path.isfile(path):
                try:
                    ctypes.WinDLL(path)
                    loaded.append(name)
                except OSError:
                    pass
    return loaded


def check() -> str:
    """'' when Qt loads, else the reason."""
    preload()
    try:
        from PySide6 import QtCore, QtGui, QtSvg, QtWidgets  # noqa: F401
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}: {e}"
    return ""


if __name__ == "__main__":
    why = check()
    print("OK" if not why else why)
    sys.exit(0 if not why else 1)
