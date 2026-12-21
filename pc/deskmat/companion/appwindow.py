"""The DeskMat window as a program of its own (python -m deskmat --window URL, started by DeskMat).

It used to open in Edge's app mode, so Windows saw it as Edge: Edge's icon on the taskbar, and pinning it
pinned Edge. Here it runs in DeskMat's own process (WebView2 through pywebview) under DeskMat's own taskbar
identity, so the taskbar shows DeskMat's logo and a pinned DeskMat starts DeskMat (which opens this window).
"""
from __future__ import annotations

import ctypes
import logging
import sys
from pathlib import Path

log = logging.getLogger(__name__)

#: DeskMat's taskbar identity. The installer's Start menu shortcut carries the same one, so the window,
#: the shortcut and a pinned icon are one taskbar button.
APP_ID = "DeskMat.DeskMat"
TITLE = "DeskMat"


def set_app_id() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
    except (AttributeError, OSError) as e:
        log.info("No taskbar identity: %s", e)


def _dark_title_bar(hwnd: int) -> None:
    """The title bar in dark, like the page (Windows 10 2004 and newer; older ones ignore it)."""
    try:
        on = ctypes.c_int(1)
        for attr in (20, 19):                      # DWMWA_USE_IMMERSIVE_DARK_MODE, and its number before 20H1
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(on), ctypes.sizeof(on)) == 0:
                break
    except (AttributeError, OSError):
        pass


def run(url: str, data_dir: Path) -> None:
    set_app_id()
    import webview
    win = webview.create_window(TITLE, url, width=1320, height=860, min_size=(900, 600),
                                background_color="#0B0D14", text_select=True)

    def shown() -> None:
        try:
            _dark_title_bar(int(win.native.Handle.ToInt64()))
        except Exception as e:  # noqa: BLE001 - only the look
            log.info("Dark title bar: %s", e)

    win.events.shown += shown
    storage = data_dir / "window"
    storage.mkdir(parents=True, exist_ok=True)
    log.info("Window starting")
    # Not private: the page keeps small choices (the preview held upright, the last page) between openings.
    webview.start(private_mode=False, storage_path=str(storage), debug="--debug" in sys.argv)
