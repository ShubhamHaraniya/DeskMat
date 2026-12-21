"""What the assistant keeps and builds on: timers, routines, its history, buttons made by voice,
and the rows the island shows for each thing it did."""
from __future__ import annotations

import asyncio
import json
import logging
import re
import secrets
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlparse

log = logging.getLogger(__name__)


# ---- rows for the island: one per thing done ---------------------------------------------------
def chip(action: dict, say: str, ok: bool = True, error: str | None = None) -> dict:
    """{"icon", "text", "level"?, "ok"} for one action (icons match the island's set)."""
    t = action.get("type")
    op = action.get("op")
    out: dict = {"ok": ok}
    if t == "volume":
        mic = str(op or "").startswith("mic")
        out["icon"] = "volume"
        if op == "set" and isinstance(action.get("value"), int):
            out.update(text="Volume", level=action["value"])
        else:
            out["text"] = say.rstrip(".") or ("Microphone" if mic else "Volume")
    elif t == "brightness":
        out["icon"] = "sun"
        if op == "set" and isinstance(action.get("value"), int):
            out.update(text="Brightness", level=action["value"])
        else:
            out["text"] = say.rstrip(".") or "Brightness"
    elif t == "kbd_light":
        out["icon"] = "kbd"
        out["text"] = "Keyboard light off" if action.get("value") == 0 else f"Keyboard light {action.get('value', '')}".strip()
    elif t == "media":
        out.update(icon="play", text=say.rstrip(".") or "Media")
    elif t == "system":
        out.update(icon="lock" if op == "lock" else "power", text=say.rstrip(".") or "PC")
    elif t == "open_url":
        url = str(action.get("url", ""))
        host = urlparse(url).netloc.replace("www.", "") or url.split(":", 1)[0].capitalize()
        out.update(icon="search" if ("search" in url or "results" in url or ":search:" in url) else "open",
                   text=say.rstrip(".") if say else host)
    elif t == "open_path":
        out.update(icon="folder", text=say.rstrip(".") or Path(str(action.get("path", ""))).name)
    elif t in ("launch", "window"):
        out.update(icon="open", text=say.rstrip(".") or "App")
    elif t == "hotkey":
        out.update(icon="kbd", text=say.rstrip(".") or "+".join(action.get("keys", [])))
    elif t == "text":
        out.update(icon="kbd", text="Typed it")
    else:
        out.update(icon="spark", text=say.rstrip(".") or t or "Done")
    if not ok:
        out["text"] = error or out.get("text", "Didn't work")
        out.pop("level", None)
    return out


# ---- history --------------------------------------------------------------------------------------
class History:
    """The last commands, newest first, kept in a small file so 'do that again' survives a restart."""

    def __init__(self, path: Path | None, size: int = 60):
        self.path = path
        self.items: deque[dict] = deque(maxlen=size)
        if path and path.is_file():
            try:
                for line in path.read_text(encoding="utf-8").splitlines()[-size:]:
                    self.items.appendleft(json.loads(line))
            except (OSError, ValueError):
                log.warning("Assistant history could not be read; starting a new one")

    def add(self, text: str, out: dict, source: str = "") -> None:
        item = {"t": round(time.time()), "text": text[:300], "say": str(out.get("say", ""))[:300],
                "ok": bool(out.get("ok")), "by": out.get("by", ""), "from": source}
        self.items.appendleft(item)
        if self.path:
            try:
                with self.path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(item, ensure_ascii=False) + "\n")
                if self.path.stat().st_size > 200_000:          # keep the file small
                    self.path.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n"
                                                 for i in reversed(self.items)), encoding="utf-8")
            except OSError as e:
                log.debug("history: %s", e)

    def last_command(self) -> str | None:
        """The newest command that did something (not 'again' itself, not a question)."""
        for it in self.items:
            if it["ok"] and not AGAIN.match(it["text"].strip().lower()):
                return it["text"]
        return None

    def list(self, n: int = 30) -> list[dict]:
        return list(self.items)[:n]


AGAIN = re.compile(r"^(?:do (?:that|it) again|again|repeat(?: that| it| the last(?: one| command)?)?|one more time)$")


# ---- timers ---------------------------------------------------------------------------------------
class Timers:
    """Timers and reminders. `fire(timer)` is called on the event loop when one is done."""

    def __init__(self, fire):
        self.fire = fire
        self._items: dict[str, dict] = {}

    def add(self, seconds: int, label: str) -> dict:
        loop = asyncio.get_running_loop()
        tid = secrets.token_hex(4)
        item = {"id": tid, "label": label, "seconds": seconds, "ends": time.time() + seconds}
        item["_h"] = loop.call_later(seconds, self._done, tid)
        self._items[tid] = item
        return self.public(item)

    def _done(self, tid: str) -> None:
        item = self._items.pop(tid, None)
        if item:
            try:
                self.fire(self.public(item))
            except Exception:  # noqa: BLE001
                log.exception("timer")

    def cancel(self, which: str | None = None) -> list[dict]:
        gone = [i for k, i in self._items.items() if which in (None, k) or (which and which in i["label"].lower())]
        for i in gone:
            i["_h"].cancel()
            self._items.pop(i["id"], None)
        return [self.public(i) for i in gone]

    def list(self) -> list[dict]:
        return sorted((self.public(i) for i in self._items.values()), key=lambda i: i["left"])

    @staticmethod
    def public(i: dict) -> dict:
        return {"id": i["id"], "label": i["label"], "seconds": i["seconds"], "ends": i["ends"],
                "left": max(0, round(i["ends"] - time.time()))}


def duration(n: str | int | None, unit: str) -> int | None:
    try:
        v = float(n)
    except (TypeError, ValueError):
        return None
    u = (unit or "m").lower()
    mult = 3600 if u.startswith("h") else 1 if u.startswith("s") else 60
    secs = int(round(v * mult))
    return secs if 1 <= secs <= 24 * 3600 else None


def say_duration(secs: int) -> str:
    h, rest = divmod(int(secs), 3600)
    m, s = divmod(rest, 60)
    parts = [f"{h} hour{'s' if h != 1 else ''}" if h else "", f"{m} minute{'s' if m != 1 else ''}" if m else "",
             f"{s} second{'s' if s != 1 else ''}" if s and not h else ""]
    return " ".join(p for p in parts if p) or "0 seconds"


# ---- routines ------------------------------------------------------------------------------------
class Routines:
    """Named commands: "goodnight" -> "turn everything down and lock the pc". Kept in routines.json."""

    def __init__(self, path: Path | None):
        self.path = path
        self.items: dict[str, str] = {}
        if path and path.is_file():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                self.items = {str(k).lower(): str(v) for k, v in data.items() if str(k).strip() and str(v).strip()}
            except (OSError, ValueError):
                log.warning("routines.json could not be read")

    def _save(self) -> None:
        if self.path:
            self.path.write_text(json.dumps(self.items, ensure_ascii=False, indent=1), encoding="utf-8")

    def put(self, name: str, command: str) -> None:
        self.items[name.strip().lower()[:40]] = command.strip()[:400]
        self._save()

    def remove(self, name: str) -> bool:
        found = self.items.pop(name.strip().lower(), None) is not None
        if found:
            self._save()
        return found

    def get(self, name: str) -> str | None:
        n = re.sub(r"^(?:run |start |do |my |the )+|(?: routine| mode)$", "", name.strip().lower()).strip()
        return self.items.get(n)

    def list(self) -> list[dict]:
        return [{"name": k, "command": v} for k, v in sorted(self.items.items())]


_THIRD = {"opens": "open", "presses": "press", "plays": "play", "turns": "turn", "sets": "set", "locks": "lock",
          "mutes": "mute", "unmutes": "unmute", "searches": "search", "starts": "start", "launches": "launch",
          "shows": "show", "takes": "take", "pauses": "pause", "skips": "skip", "types": "type", "goes": "go",
          "puts": "put", "makes": "make", "switches": "switch", "closes": "close", "dims": "dim", "reads": "read",
          "shuts": "shut", "restarts": "restart", "sleeps": "sleep", "reduces": "reduce", "raises": "raise",
          "increases": "increase", "lowers": "lower", "minimises": "minimise", "minimizes": "minimize",
          "copies": "copy", "pastes": "paste", "saves": "save", "refreshes": "refresh", "runs": "run"}


def as_command(body: str) -> str:
    """'opens my project folder and plays lofi' -> 'open my project folder and play lofi'."""
    words = body.strip().rstrip(".").split()
    return " ".join(_THIRD.get(w.lower(), w) for w in words)


# ---- buttons made by voice ------------------------------------------------------------------------
EMOJI = {"volume": "🔊", "brightness": "☀️", "kbd_light": "⌨️", "media": "⏯️", "system": "🔒", "open_path": "📁",
         "hotkey": "⌨️", "text": "✍️", "launch": "🚀", "window": "🪟", "open_url": "🌐"}
BG = {"volume": "#0A84FF", "brightness": "#FF9F0A", "kbd_light": "#BF5AF2", "media": "#FF375F", "system": "#8E8E93",
      "open_path": "#FFD60A", "hotkey": "#5E5CE6", "text": "#64D2FF", "launch": "#30D158", "window": "#30D158",
      "open_url": "#0A84FF"}


def button_label(command: str, actions: list[dict], says: list[str]) -> str:
    if len(actions) == 1 and says and says[0]:
        s = re.sub(r"^(?:opened|searching|pressed|showing)\s+", "", says[0].rstrip("."), flags=re.I)
        s = re.sub(r"\s+for\s+", ": ", s)
        if len(s) <= 22:
            return s[:1].upper() + s[1:]
    words = re.sub(r"^(?:open|play|turn|set|press|search|start|launch|show)\s+(?:the |my )?", "", command, flags=re.I)
    return (words[:1].upper() + words[1:])[:22] or "New button"


def make_tile(label: str, actions: list[dict]) -> dict:
    first = actions[0].get("type", "")
    action = actions[0] if len(actions) == 1 else {"type": "multi", "steps": actions, "stopOnError": False}
    return {"id": "v_" + secrets.token_hex(4), "rowSpan": 1, "colSpan": 1, "label": label,
            "icon": EMOJI.get(first, "✨"), "bg": BG.get(first, "#5E5CE6"), "fg": "#FFFFFF", "action": action}


def place_tile(cfg: dict, tile: dict) -> str:
    """Puts the tile in the first free cell of the active profile's pages (a new page if all are full).
    Returns the page's name."""
    prof = next((p for p in cfg.get("profiles", []) if p.get("id") == cfg.get("activeProfile")), None) \
        or (cfg.get("profiles") or [None])[0]
    if prof is None:
        raise ValueError("there is no profile to add the button to")
    for page in prof.get("pages", []):
        if page.get("folder") or page.get("dock"):
            continue
        rows, cols = int(page.get("rows", 6)), int(page.get("cols", 4))
        used = set()
        for t in page.get("tiles", []):
            for r in range(t.get("row", 0), t.get("row", 0) + t.get("rowSpan", 1)):
                for c in range(t.get("col", 0), t.get("col", 0) + t.get("colSpan", 1)):
                    used.add((r, c))
        for r in range(rows):
            for c in range(cols):
                if (r, c) not in used:
                    page.setdefault("tiles", []).append({**tile, "row": r, "col": c})
                    return page.get("name") or "your home screen"
    n = sum(1 for p in prof.get("pages", []) if not p.get("folder") and not p.get("dock")) + 1
    prof.setdefault("pages", []).append({"id": "p_" + secrets.token_hex(3), "name": f"Page {n}", "rows": 6, "cols": 4,
                                         "tiles": [{**tile, "row": 0, "col": 0}]})
    return f"Page {n}"
