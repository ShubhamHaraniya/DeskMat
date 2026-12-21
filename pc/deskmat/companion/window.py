"""Opens the companion as a window of its own, and files with their default program."""
from __future__ import annotations

import importlib.util
import logging
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

log = logging.getLogger(__name__)

_proc: subprocess.Popen | None = None
_lock = threading.Lock()


def open_in_os(path: str) -> None:
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


def _edge() -> str | None:
    for base in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        root = os.environ.get(base)
        if root:
            exe = Path(root) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if exe.is_file():
                return str(exe)
    return None


def _browser(url: str) -> None:
    """Edge ships with Windows and can show a page without tabs and address bar. Anywhere else,
    or without Edge, the default browser opens a normal tab."""
    edge = _edge() if sys.platform == "win32" else None
    if edge:
        try:
            subprocess.Popen([edge, f"--app={url}", "--window-size=1320,860"], close_fds=True)
            return
        except OSError as e:
            log.warning("Could not open Edge: %s", e)
    webbrowser.open(url)


def _command(url: str, data_dir: Path | None) -> tuple[list[str], str | None] | None:
    """How to start DeskMat's own window (companion/appwindow.py), or None where it can't run."""
    if sys.platform != "win32" or importlib.util.find_spec("webview") is None:
        return None
    if getattr(sys, "frozen", False):
        return [sys.executable, "--window", url], None
    exe = Path(sys.executable)
    quiet = exe.with_name("pythonw.exe")
    cmd = [str(quiet if quiet.is_file() else exe), "-m", "deskmat", "--window", url]
    if data_dir:
        cmd += ["--data-dir", str(data_dir)]
    return cmd, str(Path(__file__).resolve().parents[2])


def _raise(pid: int) -> bool:
    """Brings the window of the running window process to the front."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        found: list[int] = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def each(hwnd, _):
            owner = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
            if owner.value == pid and user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
                found.append(hwnd)
                return False
            return True

        user32.EnumWindows(each, 0)
        if not found:
            return False
        from ..platform.windows.winops import bring_to_front
        bring_to_front(found[0])
        return True
    except Exception as e:  # noqa: BLE001
        log.info("Couldn't bring the window to the front: %s", e)
        return False


def _watch(proc: subprocess.Popen, url: str) -> None:
    """If DeskMat's own window can't start (no WebView2, say), the page opens in Edge as before."""
    try:
        code = proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        return
    if code != 0:
        log.warning("DeskMat's window didn't start (code %s); opening it in Edge", code)
        _browser(url)


def open_window(url: str, data_dir: Path | None = None) -> None:
    """Opens the DeskMat window: DeskMat's own window (its own taskbar button and icon), or brings it to
    the front when it is open already. Where that can't run, Edge's app mode or the default browser."""
    global _proc
    with _lock:
        if _proc is not None and _proc.poll() is None:
            if "pair=1" not in url and _raise(_proc.pid):
                return
            _proc.terminate()                    # to open on the pairing card (or it has no window): start it again
        how = _command(url, data_dir)
        if how:
            cmd, cwd = how
            try:
                _proc = subprocess.Popen(cmd, cwd=cwd, close_fds=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                threading.Thread(target=_watch, args=(_proc, url), name="window-watch", daemon=True).start()
                return
            except OSError as e:
                log.warning("DeskMat's window couldn't start: %s", e)
    _browser(url)


def close_window() -> None:
    """Closes DeskMat's window with DeskMat (it can't work without it)."""
    with _lock:
        if _proc is not None and _proc.poll() is None:
            _proc.terminate()
