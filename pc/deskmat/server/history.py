"""The last presses: who pressed what, when, and whether it worked (the History page)."""
from __future__ import annotations

import collections
import json
import logging
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)
KEEP = 500
FILE_MAX = 1_000_000


class History:
    def __init__(self, path: Path | None):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self._items: collections.deque = collections.deque(maxlen=KEEP)
        if self.path and self.path.exists():
            try:
                for line in self.path.read_text(encoding="utf-8").splitlines()[-KEEP:]:
                    item = json.loads(line)
                    if isinstance(item, dict):
                        self._items.append(item)
            except (OSError, ValueError) as e:
                log.warning("Ignoring unreadable %s: %s", self.path, e)

    def add(self, device: str, tile_id: str, label: str, trigger: str, action_type: str, ok: bool, ms: float,
            error: str | None) -> None:
        item = {"time": round(time.time(), 1), "device": device, "tile": tile_id, "label": label[:80],
                "trigger": trigger, "type": action_type, "ok": ok, "ms": round(ms, 1), "error": (error or "")[:300]}
        with self._lock:
            self._items.append(item)
            if not self.path:
                return
            try:
                if self.path.exists() and self.path.stat().st_size > FILE_MAX:
                    keep = [json.dumps(i, ensure_ascii=False) for i in self._items]
                    self.path.write_text("\n".join(keep) + "\n", encoding="utf-8")
                else:
                    with open(self.path, "a", encoding="utf-8") as f:
                        f.write(json.dumps(item, ensure_ascii=False) + "\n")
            except OSError as e:
                log.warning("Could not save the history: %s", e)

    def list(self, limit: int = KEEP) -> list[dict]:
        with self._lock:
            return list(self._items)[-limit:][::-1]

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            if self.path:
                try:
                    self.path.write_text("", encoding="utf-8")
                except OSError:
                    pass
