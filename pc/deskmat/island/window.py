"""The island's window: `deskmat --island URL`. A see-through, always-on-top, borderless browser view at the
top centre of the main screen, showing island.html. It never shows in the taskbar or Alt+Tab and never takes the
focus except while you type in it. The window is cut to the capsule's shape (SetWindowRgn): the browser view's
"transparent" background isn't really see-through on Windows, so nothing else may show around the capsule.

It runs as a process of its own because the browser view needs the main thread, which DeskMat's tray already has.
The page tells it how big to be (`place`) and when to hand the keyboard back (`release`).
"""
from __future__ import annotations

import ctypes
import logging
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger("deskmat.island")
TITLE = "DeskMat island"
TOP = 10                         # CSS pixels from the top of the screen
BACKDROP = (720, 640)            # CSS pixels of screen behind the island that its glass blurs
SNAPSHOTS = Path.cwd().parent / "_island_shots"
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW, WS_EX_APPWINDOW, WS_EX_TOPMOST, WS_EX_NOACTIVATE = 0x80, 0x40000, 0x8, 0x08000000
SW_HIDE, SW_SHOWNOACTIVATE = 0, 4
WDA_EXCLUDEFROMCAPTURE = 0x11
HWND_TOPMOST = -1
SWP_NOACTIVATE, SWP_SHOWWINDOW, SWP_NOMOVE, SWP_NOSIZE = 0x10, 0x40, 0x2, 0x1


class Bridge:
    """Called from the page's JavaScript (window.pywebview.api.*). Everything that isn't for the page starts with
    an underscore: pywebview hands every public attribute to the page, and walking the window object never ends."""

    def __init__(self):
        self._window = None
        self._hwnd = 0
        self._prev = 0                 # the window that had the keyboard before the island took it
        self._size = (0, 0)
        self._focused = False
        self._lock = threading.Lock()

    # -- helpers --
    def _u32(self):
        return ctypes.windll.user32

    def _find(self) -> int:
        if not self._hwnd:
            self._hwnd = self._u32().FindWindowW(None, TITLE) or 0
            if not self._hwnd:
                try:
                    self._hwnd = int(self._window.native.Handle.ToInt64())
                except Exception:  # noqa: BLE001 - WinForms objects belong to their own thread
                    self._hwnd = 0
            if self._hwnd:
                self._style()
                log.info("Island window handle %s", self._hwnd)
            else:
                log.warning("The island's window handle wasn't found")
        return self._hwnd

    def _style(self) -> None:
        u = self._u32()
        get = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW)
        set_ = getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
        get.restype = ctypes.c_ssize_t
        ex = get(wintypes.HWND(self._hwnd), GWL_EXSTYLE)
        set_(wintypes.HWND(self._hwnd), GWL_EXSTYLE, ctypes.c_ssize_t((ex | WS_EX_TOOLWINDOW | WS_EX_TOPMOST) & ~WS_EX_APPWINDOW))

    # -- for the page --
    def log(self, message: str) -> bool:
        """The page's own notes, in island.log."""
        log.info("page: %s", str(message)[:300])
        return True

    def hello(self) -> int:
        """The page is up: returns this window's handle, so DeskMat never mistakes it for 'the app in front'."""
        return self._find()

    def _backdrop(self, scale: float) -> dict | None:
        """Frosted glass: a blurred picture of the screen where the island is about to appear (taken while it's
        still hidden, so it never shows itself). The page lays it under the capsule's tint."""
        try:
            import base64
            import io

            from PIL import ImageEnhance, ImageFilter, ImageGrab
            u = self._u32()
            sw = u.GetSystemMetrics(0)
            bw, bh = int(BACKDROP[0] * scale), int(BACKDROP[1] * scale)
            x0 = max(0, (sw - bw) // 2)
            img = ImageGrab.grab(bbox=(x0, 0, x0 + bw, bh)).convert("RGB")
            small = img.resize((max(1, img.width // 6), max(1, img.height // 6)))
            small = small.filter(ImageFilter.GaussianBlur(5))
            small = ImageEnhance.Color(small).enhance(1.7)               # glass makes colours richer
            small = ImageEnhance.Brightness(small).enhance(0.92)
            buf = io.BytesIO()
            small.save(buf, "JPEG", quality=82)
            return {"url": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(),
                    "w": BACKDROP[0], "h": BACKDROP[1], "top": TOP}
        except Exception as e:  # noqa: BLE001 - the capsule's plain tint still looks right
            log.info("backdrop: %s", e)
            return None

    def place(self, width: float, height: float, focus: bool = False, radius: float = 24) -> dict:
        """Makes the window exactly the capsule: its size, top centre, cut to the capsule's rounded shape (so no
        rectangle shows around it, whatever the browser view does with transparency). Grows or shrinks in a few
        quick steps. Sizes from the page are CSS pixels; Windows wants real ones."""
        with self._lock:
            hwnd = self._find()
            if not hwnd:
                return {"ok": False}
            u, g = self._u32(), ctypes.windll.gdi32
            g.CreateRoundRectRgn.restype = ctypes.c_void_p
            u.SetWindowRgn.argtypes = (wintypes.HWND, ctypes.c_void_p, wintypes.BOOL)
            try:
                scale = u.GetDpiForWindow(wintypes.HWND(hwnd)) / 96.0 or 1.0
            except (AttributeError, OSError):
                scale = 1.0
            w, h = int(round(width * scale)), int(round(height * scale))
            r = int(round(radius * scale))
            backdrop = self._backdrop(scale) if self._size == (0, 0) else None     # hidden until now
            screen_w = u.GetSystemMetrics(0)
            y = int(round(TOP * scale))
            start = self._size if self._size != (0, 0) else (w, h)
            steps = 6 if start != (w, h) else 1
            for i in range(1, steps + 1):
                t = i / steps
                t = 1 - (1 - t) ** 3                                    # ease out
                cw = int(round(start[0] + (w - start[0]) * t))
                ch = int(round(start[1] + (h - start[1]) * t))
                cr = min(r, ch // 2)
                u.SetWindowPos(wintypes.HWND(hwnd), wintypes.HWND(HWND_TOPMOST), max(0, (screen_w - cw) // 2), y, cw, ch,
                               SWP_NOACTIVATE | SWP_SHOWWINDOW)
                rgn = g.CreateRoundRectRgn(0, 0, cw + 1, ch + 1, cr * 2, cr * 2)
                u.SetWindowRgn(wintypes.HWND(hwnd), rgn, True)          # Windows owns the region from here
                if i < steps:
                    time.sleep(0.016)
            if (w, h) != self._size:
                log.info("place %sx%s r=%s (scale %.2f)%s", w, h, r, scale, " + keyboard" if focus else "")
            self._size = (w, h)
            if focus:
                self._take_focus(hwnd)
            if SNAPSHOTS.parent.joinpath("island-debug.txt").is_file():
                threading.Thread(target=self._snapshot, args=(hwnd,), daemon=True).start()
            return {"ok": True, "backdrop": backdrop}

    def _snapshot(self, hwnd: int) -> None:
        """Debug: a picture of the island and what's around it, in <project>/_island_shots (only while the file
        island-debug.txt exists in the project folder)."""
        try:
            time.sleep(0.45)
            from PIL import ImageGrab
            r = wintypes.RECT()
            self._u32().GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r))
            box = (max(0, r.left - 80), max(0, r.top), r.right + 80, r.bottom + 60)
            SNAPSHOTS.mkdir(exist_ok=True)
            shots = sorted(SNAPSHOTS.glob("*.png"))
            for old in shots[:-40]:
                old.unlink(missing_ok=True)
            n = int(shots[-1].stem.split("-")[0]) + 1 if shots else 1
            ImageGrab.grab(bbox=box, all_screens=True).save(SNAPSHOTS / f"{n:03d}-{self._size[0]}x{self._size[1]}.png")
        except Exception as e:  # noqa: BLE001
            log.info("snapshot: %s", e)

    def _take_focus(self, hwnd: int) -> None:
        """Windows only gives the keyboard to the app you last used; joining its input for a moment is allowed."""
        u, k = self._u32(), ctypes.windll.kernel32
        fg = u.GetForegroundWindow()
        if fg and fg != hwnd:
            self._prev = fg
        other = u.GetWindowThreadProcessId(wintypes.HWND(fg), None) if fg else 0
        me = k.GetCurrentThreadId()
        if other and other != me:
            u.AttachThreadInput(other, me, True)
        u.BringWindowToTop(wintypes.HWND(hwnd))
        u.SetForegroundWindow(wintypes.HWND(hwnd))
        u.SetFocus(wintypes.HWND(hwnd))
        if other and other != me:
            u.AttachThreadInput(other, me, False)
        self._focused = True
        try:
            self._window.evaluate_js("window.dispatchEvent(new Event('island-focus'))")
        except Exception:  # noqa: BLE001
            pass

    def release(self) -> bool:
        """Gives the keyboard back to the app you were in (before a command presses keys there)."""
        if self._focused and self._prev:
            u = self._u32()
            u.SetForegroundWindow(wintypes.HWND(self._prev))
        self._focused = False
        return True

    def hide(self) -> bool:
        self.release()
        hwnd = self._find()
        if hwnd:
            self._u32().ShowWindow(wintypes.HWND(hwnd), SW_HIDE)
            self._size = (0, 0)
        else:
            self._window.hide()
        return True


def run(url: str) -> None:
    import webview
    bridge = Bridge()
    # Not created hidden: pywebview's transparency only works for windows shown at start. The page hides it at once.
    win = webview.create_window(
        TITLE, url, js_api=bridge, width=200, height=60, x=-400, y=-400, frameless=True, easy_drag=False,
        on_top=True, transparent=True, resizable=False, shadow=False, background_color="#000000",
        focus=True, min_size=(60, 30))
    bridge._window = win  # noqa: SLF001 - private, so pywebview doesn't hand it to the page
    win.events.loaded += lambda: bridge._find()          # noqa: SLF001
    log.info("Island window starting")
    webview.start(private_mode=True, debug="--debug" in sys.argv)
