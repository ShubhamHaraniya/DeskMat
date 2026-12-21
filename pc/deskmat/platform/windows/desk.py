"""The assistant's hands and eyes on the desktop: find open windows and tabs, switch to them, look at what's in a
window, click and type, and point at things. Every method is async; the work happens on the UI Automation
thread (uia.run) so the event loop never waits on a slow app."""
from __future__ import annotations

import asyncio
import base64
import io
import logging
import re
import time

from . import uia

log = logging.getLogger(__name__)
SWITCH_SURE = 0.74        # how well a description must fit before "go to …" switches without asking


async def _on_uia(fn, *args, timeout: float = 10.0):
    return await asyncio.get_running_loop().run_in_executor(None, lambda: uia.run(fn, *args, timeout=timeout))


async def _in_thread(fn, *args):
    return await asyncio.get_running_loop().run_in_executor(None, fn, *args)


class Desk:
    def __init__(self, skip_hwnd=lambda: None):
        self.skip_hwnd = skip_hwnd          # the island's own window
        self._places: tuple[float, list[dict]] = (0.0, [])
        self._labels: tuple[float, int | None, list[dict]] = (0.0, None, [])
        self._seen: tuple[float, int | None, dict | None] = (0.0, None, None)
        self._busy = False

    # ---- windows and tabs ------------------------------------------------------------------------
    async def places(self, fresh: float = 4.0) -> list[dict]:
        """Every window and browser tab, at most `fresh` seconds old (it's looked up again when older)."""
        at, items = self._places
        if time.monotonic() - at > fresh:
            skip = self.skip_hwnd()
            got = await _on_uia(uia.everything, timeout=6)
            items = [i for i in got if i["hwnd"] != skip and "deskmat" not in i["name"].lower()]
            self._places = (time.monotonic(), items)
        return items

    def prefetch(self, hwnd: int | None = None) -> None:
        """Looks things up now, in the background, while you're still talking or typing: the windows and tabs,
        and for the window in front its controls (their names also help speech recognition) and a screenshot,
        so a screen task can start at once (about half a second sooner)."""
        if self._busy:
            return
        self._busy = True

        async def go():
            try:
                await self.places(fresh=1.0)
                if hwnd:
                    elems = await self.look(hwnd)
                    self._labels = (time.monotonic(), hwnd, elems)
                    self._seen = (time.monotonic(), hwnd, await self.observe(hwnd, elems=elems, ocr=False))
            except Exception as e:  # noqa: BLE001
                log.info("prefetch: %s", e)
            finally:
                self._busy = False
        try:
            asyncio.get_running_loop().create_task(go())
        except RuntimeError:
            self._busy = False

    def labels(self, hwnd: int | None, max_age: float = 30.0) -> list[dict]:
        """The controls of that window as last looked up (for speech hints), if recent."""
        at, h, elems = self._labels
        return elems if h == hwnd and hwnd and time.monotonic() - at < max_age else []

    def recent_view(self, hwnd: int | None, max_age: float = 6.0) -> dict | None:
        """The screenshot and controls taken while you were talking, if they're of this window and fresh."""
        at, h, seen = self._seen
        if seen is None or not hwnd or h != hwnd or time.monotonic() - at > max_age:
            return None
        self._seen = (0.0, None, None)                 # used once: the next look is a new one
        return seen

    async def find_place(self, description: str) -> tuple[dict | None, float, list[dict]]:
        """The window or tab that best fits a description ("where ChatGPT is open", "tmkoc"), its score, and
        the next best ones (to offer when it isn't sure)."""
        items = await self.places()
        scored = sorted(((uia.score(description, i), i) for i in items), key=lambda x: -x[0])
        if not scored:
            return None, 0.0, []
        top, s = scored[0][1], scored[0][0]
        others = [i for sc, i in scored[1:4] if sc >= 0.4]
        return top, s, others

    async def find_open(self, name: str, kind: str | None = None) -> dict | None:
        """An already open tab or window of an app or site ("YouTube", "Chrome", "VS Code"), else None.
        kind "tab" = a website (only tabs count), "window" = an app (only its windows count)."""
        want = uia.words(name)
        if not want:
            return None
        items = [i for i in await self.places() if kind is None or i["kind"] == kind]
        key = " ".join(want)
        best = None
        for i in items:
            hay = (i["name"] if i["kind"] == "tab" else f"{i['name']} {i['app']}").lower()
            hay_words = re.findall(r"[a-z0-9]+", hay)
            if not all(w in hay_words or (len(w) > 3 and w in hay) for w in want):
                continue
            # A tab whose page is that site beats a window that merely mentions it
            rank = 2 if i["kind"] == "tab" and (i["name"].lower().endswith(key) or key in i["name"].lower()) else 1
            if i["kind"] == "window" and i.get("exe", "").removesuffix(".exe") in want:
                rank = 3                                   # "open chrome" and Chrome is open
            if i.get("selected"):
                rank += 0.5
            if best is None or rank > best[0]:
                best = (rank, i)
        return best[1] if best else None

    async def go(self, item: dict) -> bool:
        return bool(await _on_uia(uia.go, item))

    async def close(self, hwnd: int) -> None:
        await _on_uia(uia.close_window, hwnd)

    async def browser(self) -> int | None:
        return await _on_uia(uia.foreground_browser)

    async def bring(self, hwnd: int) -> None:
        await _on_uia(uia.bring, hwnd)
        await asyncio.sleep(0.12)

    # ---- inside a window -------------------------------------------------------------------------
    async def look(self, hwnd: int) -> list[dict]:
        return await _on_uia(uia.elements, hwnd, timeout=12)

    async def links(self, hwnd: int) -> list[dict]:
        return await _on_uia(uia.links, hwnd, timeout=8)

    async def page_url(self, hwnd: int) -> str:
        try:
            return await _on_uia(uia.page_url, hwnd, timeout=3)
        except Exception:  # noqa: BLE001
            return ""

    async def find(self, hwnd: int, target: str) -> dict | None:
        return await _on_uia(uia.find, hwnd, target, timeout=12)

    async def field(self, hwnd: int, target: str | None) -> dict | None:
        return await _on_uia(uia.field, hwnd, target, timeout=12)

    async def click(self, elem: dict) -> bool:
        return bool(await _on_uia(uia.click, elem["id"]))

    async def type_into(self, elem: dict, text: str) -> bool:
        return bool(await _on_uia(uia.type_into, elem["id"], text))

    async def click_at(self, box) -> None:
        x0, y0, x1, y1 = box
        await _on_uia(uia.click_at, (x0 + x1) // 2, (y0 + y1) // 2)

    async def playing_title(self) -> str:
        from .media import now_playing
        try:
            info = await _in_thread(now_playing, False)
        except Exception:  # noqa: BLE001
            return ""
        return (info or {}).get("title") or ""

    async def find_text(self, hwnd: int | None, target: str) -> tuple[int, int, int, int] | None:
        from .screen import find_text
        try:
            return await _in_thread(find_text, hwnd, target)
        except Exception as e:  # noqa: BLE001 - no OCR
            log.info("OCR search failed: %s", e)
            return None

    def highlight(self, box, label: str = "", seconds: float = 4.0) -> None:
        from . import highlight
        try:
            highlight.show(tuple(int(v) for v in box), label, seconds)
        except Exception as e:  # noqa: BLE001
            log.info("highlight failed: %s", e)

    async def observe(self, hwnd: int | None, whole_screen: bool = False, ocr: bool = True,
                      elems: list[dict] | None = None) -> dict:
        """What the vision model sees: one screenshot (the whole main screen, or just the window), Windows' own
        list of what's clickable in the window in front, and (optionally) its text lines by OCR, all in real
        screen pixels. DeskMat's own island, ring and glow are kept out of the picture."""
        from . import screen
        if whole_screen:
            img = await _in_thread(screen.grab, None)
            box = (0, 0, img.width, img.height)
        else:
            box = screen._window_box(hwnd) if hwnd else None
            img = await _in_thread(screen.grab, hwnd)
            if box is None or img.size != (box[2] - box[0], box[3] - box[1]):
                # minimised, or a monitor layout where the window's picture can't be cut out exactly: the whole
                # main screen, where positions are certain
                img = await _in_thread(screen.grab, None)
                box = (0, 0, img.width, img.height)
        if elems is None and hwnd:
            elems = []
            try:
                elems = await self.look(hwnd)
            except Exception as e:  # noqa: BLE001
                log.info("observe: no element list: %s", e)
        lines = []
        if ocr:
            try:
                lines = await _in_thread(screen.ocr_lines, None if whole_screen else hwnd, False, img.copy())
            except Exception as e:  # noqa: BLE001 - no OCR language installed
                log.info("observe: no OCR: %s", e)
        return {"img": img, "box": box, "elems": elems or [], "ocr": lines}

    async def wheel(self, box, direction: str, notches: int | None = None) -> None:
        await _on_uia(uia.wheel, box, direction, notches)

    async def click_point(self, x: int, y: int, kind: str = "click") -> None:
        await _on_uia(uia.click_point, x, y, kind)

    async def picture(self, hwnd: int, elems: list[dict]) -> str | None:
        """A screenshot of the window with each element's number drawn on it (for a vision model), as base64 JPEG."""
        return await _in_thread(_marked_picture, hwnd, elems)


def _marked_picture(hwnd: int, elems: list[dict]) -> str | None:
    from PIL import ImageDraw

    from .screen import _window_box, grab
    try:
        box = _window_box(hwnd)
        img = grab(hwnd).convert("RGB")
    except Exception:  # noqa: BLE001
        return None
    ox, oy = (box[0], box[1]) if box else (0, 0)
    d = ImageDraw.Draw(img)
    for n, e in enumerate(elems, 1):
        x0, y0, x1, y1 = e["box"]
        x0, y0, x1, y1 = x0 - ox, y0 - oy, x1 - ox, y1 - oy
        d.rectangle([x0, y0, x1, y1], outline=(255, 45, 85), width=2)
        tag = str(n)
        d.rectangle([x0, y0, x0 + 7 * len(tag) + 6, y0 + 14], fill=(255, 45, 85))
        d.text((x0 + 3, y0 + 1), tag, fill=(255, 255, 255))
    if max(img.size) > 1280:
        img.thumbnail((1280, 1280))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=78)
    return base64.b64encode(buf.getvalue()).decode()


from ...assistant.screen import describe  # noqa: E402,F401  (kept here for callers)


__all__ = ["Desk", "describe", "SWITCH_SURE"]
