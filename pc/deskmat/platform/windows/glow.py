"""The screen's edge glow while DeskMat listens: a soft, wavy band of colour around the whole screen that swells
with your voice and drifts round the edges, like the light of a smart speaker.

Four click-through, always-on-top strips along the edges (one full-screen layered window would mean copying 8 MB
per frame). Each frame is computed with numpy at half size and doubled; the glow is kept out of screenshots and
screen recordings.
"""
from __future__ import annotations

import ctypes
import logging
import math
import threading
import time
from ctypes import wintypes

log = logging.getLogger(__name__)

TITLE = "DeskMat glow"
FPS = 24
BAND = 110                     # how far the glow reaches into the screen, in real pixels (at 100 %)
# blue, violet, pink, orange: DeskMat's keys, warmer
COLOURS = [(10, 132, 255), (94, 92, 230), (191, 90, 242), (255, 55, 95), (255, 159, 10), (100, 210, 255)]


class BLEND(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class BMIH(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


class Glow:
    def __init__(self):
        self._want = False
        self._level = 0.0
        self._shown = 0.0              # 0..1 fade
        self._thread: threading.Thread | None = None
        self._wake = threading.Event()

    def show(self) -> None:
        self._want = True
        self._level = 0.0
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run, name="glow", daemon=True)
            self._thread.start()
        self._wake.set()

    def level(self, v: float) -> None:
        self._level = max(self._level * 0.6, min(1.0, float(v)))

    def hide(self) -> None:
        self._want = False

    # ---- drawing ----------------------------------------------------------------------------------------
    @staticmethod
    def _palette(np, pos):
        """Colour at positions 0..1 round the screen (cyclic)."""
        c = np.array(COLOURS + [COLOURS[0]], dtype=np.float32)
        x = (pos % 1.0) * (len(COLOURS))
        i = np.floor(x).astype(np.int32)
        f = (x - i)[..., None]
        f = f * f * (3 - 2 * f)                                    # smooth
        return c[i] * (1 - f) + c[i + 1] * f

    def _strip(self, np, x0: int, y0: int, w: int, h: int, sw: int, sh: int, band: int, t: float, lvl: float):
        """The glow for one strip of the screen (real-pixel box x0, y0, w, h), as premultiplied BGRA. Worked out
        for the whole screen at once, so the four strips join without seams: the distance to the nearest screen
        edge, and the colour and waves by the angle round the screen's centre. Computed at half size."""
        ys = y0 + np.arange(0, h, 2, dtype=np.float32)[:, None]
        xs = x0 + np.arange(0, w, 2, dtype=np.float32)[None, :]
        d = np.minimum(np.minimum(xs, sw - 1 - xs), np.minimum(ys, sh - 1 - ys))
        ang = (np.arctan2((ys - sh / 2) / sh, (xs - sw / 2) / sw) / (2 * math.pi)) % 1.0
        wave = np.sin(2 * math.pi * (ang * 5 - t * 0.35)) * 0.55 + np.sin(2 * math.pi * (ang * 11 + t * 0.6)) * 0.45
        thick = (0.16 + 0.30 * lvl) * (1 + 0.35 * wave) * band                     # reach of the glow, wavy
        taper = np.clip(1 - d / band, 0, 1) ** 2                                    # nothing left at the inner end
        alpha = np.exp(-d / np.maximum(thick, 1.0)) * (0.5 + 0.4 * lvl)
        alpha = np.clip((alpha + np.exp(-d / 5.0) * 0.45) * taper, 0, 1)            # and a crisp line on the edge
        rgb = self._palette(np, ang - t * 0.06) * alpha[..., None]                  # colours drift round
        out = np.empty(alpha.shape + (4,), dtype=np.uint8)
        out[..., 0] = rgb[..., 2]
        out[..., 1] = rgb[..., 1]
        out[..., 2] = rgb[..., 0]
        out[..., 3] = alpha * 255
        return np.ascontiguousarray(out.repeat(2, axis=0).repeat(2, axis=1)[:h, :w])

    def _run(self) -> None:
        try:
            import numpy as np
        except ImportError:
            log.info("The screen glow needs numpy")
            return
        user32, gdi32, kernel32 = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.kernel32
        try:
            user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            pass
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                          ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND,
                                          wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID)
        gdi_types(user32, gdi32)
        user32.SetWindowDisplayAffinity.argtypes = (wintypes.HWND, wintypes.DWORD)
        user32.PeekMessageW.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, ctypes.c_uint, ctypes.c_uint,
                                        ctypes.c_uint)
        sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
        try:
            scale = user32.GetDpiForSystem() / 96.0
        except (AttributeError, OSError):
            scale = 1.0
        band = int(BAND * scale)
        side_h = sh - 2 * band
        edges = [(0, 0, sw, band), (sw - band, band, band, side_h), (0, sh - band, sw, band), (0, band, band, side_h)]
        hinst = kernel32.GetModuleHandleW(None)
        ex = 0x80000 | 0x20 | 0x8 | 0x80 | 0x08000000
        wins = [user32.CreateWindowExW(ex, "Static", TITLE, 0x80000000, x, y, w, h, None, None, hinst, None)
                for x, y, w, h in edges]
        if not all(wins):
            log.warning("The screen glow's windows couldn't be made")
            return
        for h in wins:
            try:
                user32.SetWindowDisplayAffinity(h, 0x11)          # not in screenshots, recordings or the island's glass
            except OSError:
                pass
        screen = user32.GetDC(None)
        msg = wintypes.MSG()
        visible = False
        t0 = time.monotonic()
        lvl = 0.0
        while True:
            start = time.monotonic()
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):         # keep the windows responsive
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            target = 1.0 if self._want else 0.0
            self._shown += (target - self._shown) * (0.22 if target else 0.16)
            if not self._want and self._shown < 0.02:
                if visible:
                    for h in wins:
                        user32.ShowWindow(h, 0)
                    visible = False
                self._shown = 0.0
                self._wake.clear()
                self._wake.wait(30)
                if not self._want:
                    continue
                t0 = time.monotonic()
            lvl += (min(1.0, self._level) - lvl) * 0.3
            self._level *= 0.92
            t = time.monotonic() - t0
            for h, (x, y, w, hh) in zip(wins, edges, strict=True):
                img = self._strip(np, x, y, w, hh, sw, sh, band, t, lvl)
                self._paint(user32, gdi32, screen, h, img, x, y, int(255 * min(1.0, self._shown)))
            if not visible:
                for h in wins:
                    user32.ShowWindow(h, 4)                     # SW_SHOWNOACTIVATE
                    user32.SetWindowPos(h, wintypes.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)
                visible = True
            time.sleep(max(0.0, 1 / FPS - (time.monotonic() - start)))

    @staticmethod
    def _paint(user32, gdi32, screen, hwnd, img, x: int, y: int, alpha: int) -> None:
        h, w = img.shape[:2]
        bmi = BMIH(ctypes.sizeof(BMIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        hdc = gdi32.CreateCompatibleDC(screen)
        hbmp = gdi32.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        ctypes.memmove(bits, img.ctypes.data, img.nbytes)
        old = gdi32.SelectObject(hdc, hbmp)
        size, src, dst = wintypes.SIZE(w, h), wintypes.POINT(0, 0), wintypes.POINT(x, y)
        blend = BLEND(0, 0, max(0, min(255, alpha)), 1)
        user32.UpdateLayeredWindow(hwnd, screen, ctypes.byref(dst), ctypes.byref(size), hdc, ctypes.byref(src), 0,
                                   ctypes.byref(blend), 2)
        gdi32.SelectObject(hdc, old)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc)


def gdi_types(user32, gdi32) -> None:
    """64-bit handles: without these, ctypes cuts them to 32 bits ("int too long to convert")."""
    from ctypes import c_void_p, c_int, c_uint, POINTER
    gdi32.CreateCompatibleDC.argtypes = (wintypes.HDC,)
    gdi32.CreateCompatibleDC.restype = wintypes.HDC
    gdi32.CreateDIBSection.argtypes = (wintypes.HDC, c_void_p, c_uint, POINTER(c_void_p), wintypes.HANDLE, wintypes.DWORD)
    gdi32.CreateDIBSection.restype = wintypes.HBITMAP
    gdi32.SelectObject.argtypes = (wintypes.HDC, wintypes.HGDIOBJ)
    gdi32.SelectObject.restype = wintypes.HGDIOBJ
    gdi32.DeleteObject.argtypes = (wintypes.HGDIOBJ,)
    gdi32.DeleteDC.argtypes = (wintypes.HDC,)
    user32.GetDC.argtypes = (wintypes.HWND,)
    user32.GetDC.restype = wintypes.HDC
    user32.UpdateLayeredWindow.argtypes = (wintypes.HWND, wintypes.HDC, c_void_p, c_void_p, wintypes.HDC, c_void_p,
                                           wintypes.DWORD, c_void_p, wintypes.DWORD)
    user32.ShowWindow.argtypes = (wintypes.HWND, c_int)
    user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, c_int, c_int, c_int, c_int, c_uint)
