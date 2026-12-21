"""The phone as a trackpad and keyboard.

Phones send many small messages a second:
  {"t": "pointer", "dx": 3.5, "dy": -1, "wy": 0, "wx": 0}    move / scroll (wheel units, 120 = a notch)
  {"t": "pointer", "button": "left", "op": "click"}            click | double | down | up
  {"t": "keys", "text": "hello"}                               types text ("\\n" = Enter)
  {"t": "keys", "key": "backspace"}                            one key from KEYS
  {"t": "keys", "combo": ["ctrl", "c"]}                       a shortcut from COMBOS

Everything goes through one queue, so a click never overtakes the move before it. Moves that pile up
while Windows is busy are added together and sent as one, and the fractions of a pixel are kept for
the next move, so slow finger movements still move the pointer.
"""
from __future__ import annotations

import asyncio
import logging
import math
from collections import deque
from typing import Awaitable, Callable

log = logging.getLogger(__name__)

BUTTON_OPS = {"click": "click", "double": "double_click", "down": "down", "up": "up"}
BUTTONS = ("left", "right", "middle")
KEYS = ("backspace", "delete", "enter", "tab", "esc", "space", "left", "right", "up", "down",
        "home", "end", "pageup", "pagedown", "lwin")
COMBOS = {("ctrl", "c"), ("ctrl", "v"), ("ctrl", "x"), ("ctrl", "z"), ("ctrl", "y"), ("ctrl", "a"),
          ("alt", "tab"), ("alt", "f4"), ("lwin", "d"), ("lwin", "tab"), ("ctrl", "lwin", "left"),
          ("ctrl", "lwin", "right")}
MAX_MOVE = 4000          # pixels in one message
MAX_WHEEL = 2400         # wheel units in one message
MAX_TEXT = 500


def _num(v, limit: float) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return 0.0
    return max(-limit, min(limit, float(v)))


def parse(data: dict) -> tuple | None:
    """One message as a queue item, or None when it is not a valid one."""
    t = data.get("t")
    if t == "pointer":
        if "button" in data or "op" in data:
            button, op = data.get("button", "left"), data.get("op", "click")
            if button not in BUTTONS or op not in BUTTON_OPS:
                return None
            return ("button", button, BUTTON_OPS[op])
        move = (_num(data.get("dx"), MAX_MOVE), _num(data.get("dy"), MAX_MOVE),
                _num(data.get("wy"), MAX_WHEEL), _num(data.get("wx"), MAX_WHEEL))
        return ("move", *move) if any(move) else None
    if t == "keys":
        if isinstance(data.get("text"), str):
            text = data["text"][:MAX_TEXT]
            return ("text", text) if text else None
        if data.get("key") in KEYS:
            return ("key", data["key"])
        combo = data.get("combo")
        if isinstance(combo, list) and tuple(combo) in COMBOS:
            return ("combo", tuple(combo))
    return None


class InputPipe:
    """Carries trackpad and keyboard input out in order, on the action runner's quick thread."""

    def __init__(self, platform, call: Callable[..., Awaitable]):
        self.platform = platform
        self._call = call
        self._items: deque[list] = deque()
        self._task: asyncio.Task | None = None
        self._rest = [0.0, 0.0, 0.0, 0.0]     # fractions not sent yet: dx, dy, wheel, hwheel
        self._warned = False

    def push(self, item: tuple) -> None:
        if item[0] == "move" and self._items and self._items[-1][0] == "move":
            last = self._items[-1]                 # not sent yet: add to it
            for i in range(1, 5):
                last[i] += item[i]
        else:
            self._items.append(list(item))
        if len(self._items) > 200:                 # the PC can't keep up: drop the oldest
            self._items.popleft()
        if self._task is None or self._task.done():
            self._task = asyncio.get_running_loop().create_task(self._run())

    async def _run(self) -> None:
        while self._items:
            item = self._items.popleft()
            try:
                await self._do(item)
            except Exception as e:  # noqa: BLE001 - an admin window refusing input must not stop the rest
                if not self._warned:
                    self._warned = True
                    log.warning("Trackpad input was refused: %s", e)

    async def _do(self, item: list) -> None:
        kind = item[0]
        p = self.platform
        if kind == "move":
            whole = []
            for i in range(4):
                v = item[i + 1] + self._rest[i]
                w = math.trunc(v)
                self._rest[i] = v - w
                whole.append(w)
            dx, dy, wheel, hwheel = whole
            if dx or dy or wheel or hwheel:
                await self._call(p.pointer, dx, dy, wheel, hwheel)
        elif kind == "button":
            await self._call(p.mouse, item[2], None, None, 0, item[1])
        elif kind == "text":
            await self._call(p.type_text, item[1])
        elif kind == "key":
            await self._call(p.hotkey, [item[1]])
        elif kind == "combo":
            await self._call(p.hotkey, list(item[1]))

    async def drain(self) -> None:
        """Waits until everything pushed so far has been carried out (for tests)."""
        while self._task is not None and not self._task.done():
            await asyncio.sleep(0.005)
