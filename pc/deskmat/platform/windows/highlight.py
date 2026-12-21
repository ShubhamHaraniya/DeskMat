"""'Show me where': a glowing ring around something on screen, with a small label, that fades out by itself.

A click-through, always-on-top layered window (real per-pixel transparency through UpdateLayeredWindow), drawn
with Pillow. Coordinates are real screen pixels, as UI Automation gives them.
"""
from __future__ import annotations

import ctypes
import logging
import queue
import threading
import time
from ctypes import wintypes

log = logging.getLogger(__name__)

WS_EX = 0x80000 | 0x20 | 0x8 | 0x80 | 0x08000000      # layered, click-through, top-most, tool window, no-activate
WS_POPUP = 0x80000000
ULW_ALPHA = 2
PAD = 26
_q: queue.Queue = queue.Queue()
_thread: threading.Thread | None = None


class BLEND(ctypes.Structure):
    _fields_ = [("BlendOp", ctypes.c_ubyte), ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte), ("AlphaFormat", ctypes.c_ubyte)]


class BMIH(ctypes.Structure):
    _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]


def show(box: tuple[int, int, int, int], label: str = "", seconds: float = 4.0) -> None:
    """Rings box (left, top, right, bottom) for a few seconds. From any thread."""
    global _thread
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=_loop, name="highlight", daemon=True)
        _thread.start()
    _q.put((box, label, seconds))


def _picture(w: int, h: int, label: str):
    """The ring (drawn at twice the size and scaled down, for smooth edges), clear inside so the thing shows."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    k = 2
    lab_h = 34 if label else 0
    size = ((w + PAD * 2) * k, (h + PAD * 2 + lab_h) * k)
    r = min(14, (h + 8) // 2)
    inner = [(PAD - 4) * k, (PAD - 4) * k, (PAD + w + 4) * k, (PAD + h + 4) * k]
    glow = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle([v + (-6 if i < 2 else 6) * k for i, v in enumerate(inner)], (r + 8) * k,
                                           outline=(10, 132, 255, 150), width=8 * k)
    glow = glow.filter(ImageFilter.GaussianBlur(7 * k))
    hole = Image.new("L", size, 0)                               # nothing over the thing itself
    ImageDraw.Draw(hole).rounded_rectangle(inner, (r + 4) * k, fill=255)
    glow.putalpha(Image.composite(Image.new("L", size, 0), glow.getchannel("A"), hole))
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    img.alpha_composite(glow)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([v + (-3 if i < 2 else 3) * k for i, v in enumerate(inner)], (r + 7) * k,
                        outline=(10, 132, 255, 255), width=3 * k)
    d.rounded_rectangle(inner, (r + 4) * k, outline=(255, 255, 255, 230), width=2 * k)
    if label:
        try:
            font = ImageFont.truetype("segoeuib.ttf", 15 * k)
        except OSError:
            try:
                font = ImageFont.load_default(15 * k)
            except TypeError:                                    # Pillow < 10.1
                font = ImageFont.load_default()
        tw = int(d.textlength(label, font=font)) + 24 * k
        x0 = max(0, min((PAD + w // 2) * k - tw // 2, size[0] - tw))
        y0 = (PAD + h + 12) * k
        d.rounded_rectangle([x0, y0, x0 + tw, y0 + 26 * k], 13 * k, fill=(10, 132, 255, 255))
        d.text((x0 + 12 * k, y0 + 13 * k), label, font=font, fill=(255, 255, 255, 255), anchor="lm")
    return img.resize((size[0] // k, size[1] // k), Image.LANCZOS)


def _loop() -> None:
    user32, gdi32, kernel32 = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.kernel32
    try:
        user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass
    user32.CreateWindowExW.restype = wintypes.HWND
    user32.CreateWindowExW.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, ctypes.c_int,
                                      ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.HWND, wintypes.HMENU,
                                      wintypes.HINSTANCE, wintypes.LPVOID)
    gdi_types(user32, gdi32)
    hwnd = user32.CreateWindowExW(WS_EX, "Static", "DeskMat highlight", WS_POPUP, 0, 0, 10, 10, None, None,
                                  kernel32.GetModuleHandleW(None), None)
    if not hwnd:
        log.warning("The highlight window couldn't be made")
        return
    try:
        user32.SetWindowDisplayAffinity(hwnd, 0x11)     # not in screenshots: the vision model must not see the ring
    except (AttributeError, OSError):
        pass
    screen = user32.GetDC(None)

    def paint(img, x: int, y: int, alpha: int) -> None:
        w, h = img.size
        raw = _premultiply(img)
        bmi = BMIH(ctypes.sizeof(BMIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        hdc = gdi32.CreateCompatibleDC(screen)
        hbmp = gdi32.CreateDIBSection(screen, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        ctypes.memmove(bits, raw, len(raw))
        old = gdi32.SelectObject(hdc, hbmp)
        size = wintypes.SIZE(w, h)
        src = wintypes.POINT(0, 0)
        dst = wintypes.POINT(x, y)
        blend = BLEND(0, 0, alpha, 1)
        user32.UpdateLayeredWindow(hwnd, screen, ctypes.byref(dst), ctypes.byref(size), hdc, ctypes.byref(src), 0,
                                   ctypes.byref(blend), ULW_ALPHA)
        gdi32.SelectObject(hdc, old)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc)

    while True:
        box, label, seconds = _q.get()
        try:
            left, top, right, bottom = box
            img = _picture(max(1, right - left), max(1, bottom - top), label)
            x, y = left - PAD, top - PAD
            user32.ShowWindow(hwnd, 4)                  # SW_SHOWNOACTIVATE
            user32.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, 0, 0, 0x1 | 0x2 | 0x10)
            for a in (90, 170, 255):
                paint(img, x, y, a)
                time.sleep(0.03)
            end = time.monotonic() + seconds
            while time.monotonic() < end and _q.empty():
                time.sleep(0.05)
            if _q.empty():
                for a in (200, 140, 80, 30, 0):
                    paint(img, x, y, a)
                    time.sleep(0.035)
                user32.ShowWindow(hwnd, 0)
        except Exception:  # noqa: BLE001
            log.exception("highlight")


def _premultiply(img) -> bytes:
    """BGRA bytes with colour multiplied by alpha (what layered windows expect)."""
    from PIL import Image, ImageChops
    r, g, b, a = img.split()
    r, g, b = (ImageChops.multiply(c, a) for c in (r, g, b))
    return Image.merge("RGBA", (b, g, r, a)).tobytes()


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
