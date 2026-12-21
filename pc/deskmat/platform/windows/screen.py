"""What's in front, and the text on it: the window in front (its app and title), and Windows' own offline
text recognition (Windows.Media.Ocr, the same engine as the Snipping Tool's "Copy all text")."""
from __future__ import annotations

import asyncio
import ctypes
import io
import logging
import re
from ctypes import wintypes

from . import winops

log = logging.getLogger(__name__)

NAMES = {"chrome.exe": "Chrome", "msedge.exe": "Edge", "firefox.exe": "Firefox", "brave.exe": "Brave",
         "opera.exe": "Opera", "code.exe": "VS Code", "cursor.exe": "Cursor", "explorer.exe": "File Explorer",
         "spotify.exe": "Spotify", "whatsapp.exe": "WhatsApp", "whatsapp.root.exe": "WhatsApp", "winword.exe": "Word", "excel.exe": "Excel",
         "powerpnt.exe": "PowerPoint", "outlook.exe": "Outlook", "olk.exe": "Outlook", "notepad.exe": "Notepad",
         "teams.exe": "Teams", "ms-teams.exe": "Teams", "discord.exe": "Discord", "slack.exe": "Slack",
         "vlc.exe": "VLC", "windowsterminal.exe": "Terminal", "pycharm64.exe": "PyCharm", "obsidian.exe": "Obsidian",
         "notion.exe": "Notion", "telegram.exe": "Telegram", "acrobat.exe": "Acrobat", "photoshop.exe": "Photoshop",
         "zoom.exe": "Zoom", "steam.exe": "Steam", "applicationframehost.exe": "Windows app"}
_BROWSER_TAIL = re.compile(r"\s+[-\u2013\u2014]\s+(?:Google Chrome|Microsoft\u200b? Edge|Mozilla Firefox|Brave|Opera)$")
SKIP = {"deskmat.exe", "python.exe", "pythonw.exe", "shellexperiencehost.exe", "searchhost.exe", "startmenuexperiencehost.exe"}


def context(skip_hwnd: int | None = None) -> dict | None:
    """{"app", "exe", "title", "hwnd"} of the window in front (not DeskMat's own island)."""
    hwnd = winops.user32.GetForegroundWindow()
    if not hwnd or hwnd == skip_hwnd:
        return None
    exe = (winops.exe_of_window(hwnd) or "").lower()
    if exe in SKIP and "island" in winops.window_title(hwnd).lower():
        return None
    title = _BROWSER_TAIL.sub("", winops.window_title(hwnd) or "").strip()
    if exe == "explorer.exe" and title in ("", "Program Manager"):
        return {"app": "Desktop", "exe": exe, "title": "", "hwnd": int(hwnd)}
    app = NAMES.get(exe) or (exe.removesuffix(".exe").replace("_", " ").title() if exe else "")
    return {"app": app, "exe": exe, "title": title[:160], "hwnd": int(hwnd)}


# ---- capture -------------------------------------------------------------------------------------------
class RECT(ctypes.Structure):
    _fields_ = [("left", wintypes.LONG), ("top", wintypes.LONG), ("right", wintypes.LONG), ("bottom", wintypes.LONG)]


def _window_box(hwnd: int) -> tuple[int, int, int, int] | None:
    """The window's box in real pixels (asks as a per-monitor DPI-aware thread)."""
    user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    old = None
    try:
        old = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))     # PER_MONITOR_AWARE_V2
    except (AttributeError, OSError):
        pass
    try:
        if user32.IsIconic(hwnd):
            return None
        r = RECT()
        if dwm.DwmGetWindowAttribute(wintypes.HWND(hwnd), 9, ctypes.byref(r), ctypes.sizeof(r)) != 0:  # frame bounds
            if not user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(r)):
                return None
        if r.right - r.left < 50 or r.bottom - r.top < 50:
            return None
        return r.left, r.top, r.right, r.bottom
    finally:
        if old:
            user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(old))


def grab(hwnd: int | None):
    from PIL import ImageGrab
    box = _window_box(hwnd) if hwnd else None
    try:
        return ImageGrab.grab(bbox=box, all_screens=True) if box else ImageGrab.grab()
    except OSError:
        return ImageGrab.grab()


# ---- OCR -----------------------------------------------------------------------------------------------
async def _ocr(png: bytes) -> str:
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(png)
    await writer.store_async()
    await writer.flush_async()
    writer.detach_stream()
    stream.seek(0)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("Windows has no text recognition for your language (Settings > Time & language)")
    result = await engine.recognize_async(bitmap)
    return "\n".join(line.text for line in result.lines)


async def _ocr_boxes(png: bytes) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Each line of text with its box (x, y, w, h) in the picture's pixels."""
    from winrt.windows.graphics.imaging import BitmapDecoder
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage.streams import DataWriter, InMemoryRandomAccessStream
    stream = InMemoryRandomAccessStream()
    writer = DataWriter(stream)
    writer.write_bytes(png)
    await writer.store_async()
    await writer.flush_async()
    writer.detach_stream()
    stream.seek(0)
    decoder = await BitmapDecoder.create_async(stream)
    bitmap = await decoder.get_software_bitmap_async()
    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        return []
    result = await engine.recognize_async(bitmap)
    out = []
    for line in result.lines:
        words = list(line.words)
        if not words:
            continue
        xs = [w.bounding_rect.x for w in words]
        ys = [w.bounding_rect.y for w in words]
        x2 = [w.bounding_rect.x + w.bounding_rect.width for w in words]
        y2 = [w.bounding_rect.y + w.bounding_rect.height for w in words]
        out.append((line.text, (min(xs), min(ys), max(x2) - min(xs), max(y2) - min(ys))))
        for w in words:                                # single words too, for "where is Settings"
            r = w.bounding_rect
            out.append((w.text, (r.x, r.y, r.width, r.height)))
    return out


def ocr_lines(hwnd: int | None, words: bool = False, img=None) -> list[tuple[str, tuple[int, int, int, int]]]:
    """Each line of text in the window (or on the screen) with its box in real screen pixels
    (left, top, right, bottom). words=True adds single words too."""
    box = _window_box(hwnd) if hwnd else None
    img = (img or grab(hwnd)).convert("RGB")
    ox, oy = (box[0], box[1]) if box else (0, 0)
    scale = 1.0
    if max(img.size) < 1400:
        scale = 2.0
        img = img.resize((img.width * 2, img.height * 2))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    from .media import _worker
    found = _worker().submit(asyncio.run, _ocr_boxes(buf.getvalue())).result(timeout=20)
    out = []
    for text, (x, y, w, h) in found:
        x, y, w, h = (v / scale for v in (x, y, w, h))
        out.append((text, (int(ox + x), int(oy + y), int(ox + x + w), int(oy + y + h))))
    if not words:                                # lines only: drop the single words that _ocr_boxes adds
        out = _lines_only(out)
    return out


def _lines_only(items):
    lines = [i for i in items if " " in i[0].strip()]
    singles = [i for i in items if " " not in i[0].strip()]
    keep = list(lines)
    for t, b in singles:                         # a one-word line ("Settings") is a line too, unless it's inside one
        inside = any(lb[0] <= b[0] + 2 and lb[2] >= b[2] - 2 and lb[1] <= b[1] + 2 and lb[3] >= b[3] - 2 for _, lb in lines)
        if not inside:
            keep.append((t, b))
    return keep


def find_text(hwnd: int | None, query: str) -> tuple[int, int, int, int] | None:
    """Where some text is on screen (left, top, right, bottom in real pixels), by OCR. None when it isn't there."""
    import difflib
    q = re.sub(r"\s+", " ", query.lower()).strip()
    best, best_s = None, 0.0
    for text, b in ocr_lines(hwnd, words=True):
        t = re.sub(r"\s+", " ", text.lower()).strip()
        if not t:
            continue
        if t == q:
            sc = 1.0
        elif q in t:
            sc = 0.8 - min(0.3, (len(t) - len(q)) / 150)
        else:
            # nearly all the words must be there: text that only looks a bit like it isn't clicked
            from ...assistant.places import score
            w = score(q, {"name": t})
            sc = max(difflib.SequenceMatcher(None, q, t).ratio() * 0.85 if len(q) >= 6 and w >= 0.75 else 0.0,
                     w * 0.8 if w >= 0.75 else 0.0)
        if sc > best_s:
            best, best_s = b, sc
    return best if best is not None and best_s >= 0.6 else None
def read_text(hwnd: int | None) -> str:
    """The text in the window (or the whole screen). Runs Windows' OCR on its own thread."""
    from PIL import Image
    img = grab(hwnd).convert("RGB")
    try:
        from winrt.windows.media.ocr import OcrEngine
        limit = int(OcrEngine.max_image_dimension)
    except Exception:  # noqa: BLE001
        limit = 2600
    if max(img.size) > limit:
        img.thumbnail((limit, limit), Image.LANCZOS)
    elif max(img.size) < 900:                       # small text reads better a little bigger
        img = img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    from .media import _worker
    text = _worker().submit(asyncio.run, _ocr(buf.getvalue())).result(timeout=20)
    return tidy(text)


ISLAND_WORDS = ("Reading your screen", "Working on it", "Ask DeskMat", "Esc Esc stops")


def tidy(text: str) -> str:
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in (text or "").splitlines()]
    return "\n".join(ln for ln in lines if len(ln) > 1 and not any(w in ln for w in ISLAND_WORDS))
