"""Top-level windows, the foreground app, and power actions through user32/powrprof."""
from __future__ import annotations

import ctypes
import subprocess
from ctypes import wintypes

from ..base import PlatformError
from . import keys

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
powrprof = ctypes.WinDLL("powrprof", use_last_error=True)

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
user32.EnumWindows.argtypes = (WNDENUMPROC, wintypes.LPARAM)
user32.IsWindowVisible.argtypes = (wintypes.HWND,)
user32.GetWindow.argtypes = (wintypes.HWND, wintypes.UINT)
user32.GetWindow.restype = wintypes.HWND
user32.GetWindowTextLengthW.argtypes = (wintypes.HWND,)
user32.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
user32.GetForegroundWindow.restype = wintypes.HWND
user32.ShowWindow.argtypes = (wintypes.HWND, ctypes.c_int)
user32.IsIconic.argtypes = (wintypes.HWND,)
user32.IsZoomed.argtypes = (wintypes.HWND,)
user32.SetForegroundWindow.argtypes = (wintypes.HWND,)
user32.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                 ctypes.POINTER(wintypes.DWORD))
kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
powrprof.SetSuspendState.argtypes = (wintypes.BOOLEAN, wintypes.BOOLEAN, wintypes.BOOLEAN)

GW_OWNER = 4
SW_MAXIMIZE, SW_MINIMIZE, SW_RESTORE = 3, 6, 9
WM_CLOSE, WM_SYSCOMMAND = 0x0010, 0x0112
SC_MONITORPOWER = 0xF170
HWND_BROADCAST = 0xFFFF
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
CREATE_NO_WINDOW = 0x08000000


def exe_of_window(hwnd) -> str | None:
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return exe_of_pid(pid.value) if pid.value else None


def exe_of_pid(pid: int) -> str | None:
    if not pid:
        return None
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return None
    try:
        size = wintypes.DWORD(1024)
        buf = ctypes.create_unicode_buffer(size.value)
        if not kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return None
        return buf.value.rsplit("\\", 1)[-1].lower()
    finally:
        kernel32.CloseHandle(h)


user32.GetWindowTextW.argtypes = (wintypes.HWND, wintypes.LPWSTR, ctypes.c_int)
user32.EnumChildWindows.argtypes = (wintypes.HWND, WNDENUMPROC, wintypes.LPARAM)
STORE_HOST = "applicationframehost.exe"


def window_title(hwnd) -> str:
    n = user32.GetWindowTextLengthW(hwnd)
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value


def _store_app(hwnd) -> str | None:
    """Microsoft Store apps live inside ApplicationFrameHost; their own process owns a child window."""
    host_pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(host_pid))
    found: list[str] = []

    @WNDENUMPROC
    def cb(child, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(child, ctypes.byref(pid))
        if pid.value and pid.value != host_pid.value:
            exe = exe_of_window(child)
            if exe and exe != STORE_HOST:
                found.append(exe)
                return False
        return True

    user32.EnumChildWindows(hwnd, cb, 0)
    return found[0] if found else None


def foreground_window() -> tuple[str | None, str]:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None, ""
    exe = exe_of_window(hwnd)
    if exe == STORE_HOST:
        exe = _store_app(hwnd) or exe
    return exe, window_title(hwnd)


def foreground_app() -> str | None:
    return foreground_window()[0]


def app_windows(exe: str) -> list:
    """Visible, un-owned, titled top-level windows of the app, front-most first."""
    exe = exe.lower()
    if not exe.endswith(".exe"):
        exe += ".exe"
    found = []

    @WNDENUMPROC
    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, GW_OWNER) \
                and user32.GetWindowTextLengthW(hwnd) > 0:
            own = exe_of_window(hwnd)
            if own == exe or (own == STORE_HOST and _store_app(hwnd) == exe):
                found.append(hwnd)
        return True

    user32.EnumWindows(cb, 0)
    return found


def bring_to_front(hwnd) -> None:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    # Windows only lets the app that received the last input take the foreground. A zero-pixel
    # mouse move counts as input from us, without pressing anything in the app in front (a tapped
    # Alt would open its menu bar).
    keys.nudge()
    if user32.SetForegroundWindow(hwnd):
        return
    # Refused (the foreground lock): join the input of the window in front for a moment, which lets this
    # thread hand the foreground over; then, as a last resort, minimise and restore it.
    try:
        kernel32 = ctypes.windll.kernel32
        fg = user32.GetForegroundWindow()
        ours = kernel32.GetCurrentThreadId()
        theirs = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        joined = bool(theirs and theirs != ours and user32.AttachThreadInput(ours, theirs, True))
        try:
            user32.BringWindowToTop(hwnd)
            ok = user32.SetForegroundWindow(hwnd)
        finally:
            if joined:
                user32.AttachThreadInput(ours, theirs, False)
        if ok:
            return
        user32.ShowWindow(hwnd, 6)                      # SW_MINIMIZE
        user32.ShowWindow(hwnd, SW_RESTORE)
        if user32.GetForegroundWindow() == hwnd or user32.SetForegroundWindow(hwnd):
            return
    except Exception:  # noqa: BLE001
        pass
    raise PlatformError("Windows refused to bring the window to the front")


OWN_TITLES = ("DeskMat island", "DeskMat highlight", "DeskMat glow")


def _not_ours(hwnd):
    """The window in front, but never DeskMat's own island: the one under it instead (the island is on top
    while it answers, and "close this" once closed the island itself)."""
    for _ in range(40):
        if not hwnd:
            return None
        if window_title(hwnd) not in OWN_TITLES and user32.IsWindowVisible(hwnd):
            return hwnd
        hwnd = user32.GetWindow(hwnd, 2)          # GW_HWNDNEXT: the next window down
    return None


def window_op(op: str, app: str | None) -> bool:
    if app:
        wins = [w for w in app_windows(app) if window_title(w) not in OWN_TITLES]
        if not wins:
            return False
        hwnd = wins[0]
    else:
        hwnd = _not_ours(user32.GetForegroundWindow())
        if not hwnd:
            return False
    if op == "focus":
        bring_to_front(hwnd)
    elif op == "minimize":
        user32.ShowWindow(hwnd, SW_MINIMIZE)
    elif op == "maximize":
        user32.ShowWindow(hwnd, SW_MAXIMIZE)
    elif op == "restore":
        user32.ShowWindow(hwnd, SW_RESTORE)
    elif op == "toggle_maximize":
        user32.ShowWindow(hwnd, SW_RESTORE if user32.IsZoomed(hwnd) else SW_MAXIMIZE)
    elif op == "close":
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
    else:
        raise PlatformError(f"Unknown window op '{op}'")
    return True


def _system32(name: str) -> str:
    """The full path, so a file with the same name in another folder can't run instead."""
    import os
    path = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", name)
    return path if os.path.isfile(path) else name


def system_op(op: str, delay: int) -> None:
    delay = max(0, min(int(delay), 600))
    if op == "lock":
        if not user32.LockWorkStation():
            raise PlatformError("Could not lock the PC")
    elif op in ("sleep", "hibernate"):
        if not powrprof.SetSuspendState(op == "hibernate", False, False):
            raise PlatformError(f"Windows refused to {op}"
                                + (" (is hibernation turned on? `powercfg /hibernate on`)" if op == "hibernate" else ""))
    elif op == "display_off":
        # Post (not Send): sending to every window would wait for hung apps.
        user32.PostMessageW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2)
    elif op in ("shutdown", "restart", "logoff", "cancel_shutdown"):
        args = {"shutdown": ["/s", "/t", str(delay)], "restart": ["/r", "/t", str(delay)],
                "logoff": ["/l"], "cancel_shutdown": ["/a"]}[op]
        r = subprocess.run([_system32("shutdown.exe"), *args], capture_output=True, text=True,
                           creationflags=CREATE_NO_WINDOW, timeout=10)
        if r.returncode != 0:
            msg = (r.stderr or r.stdout).strip() or f"exit code {r.returncode}"
            raise PlatformError(f"shutdown {' '.join(args)} failed: {msg}")
    else:
        raise PlatformError(f"Unknown system op '{op}'")
