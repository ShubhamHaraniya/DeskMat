"""State the PC keeps for the phones: toggle tiles' on/off, and which profile fits the app in front."""
from __future__ import annotations

import json
import logging
import os
import threading
import fnmatch
from pathlib import Path
from typing import Iterator

log = logging.getLogger(__name__)


class TileStates:
    """On/off per toggle tile, saved so toggles survive a restart."""

    def __init__(self, path: Path | None):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self._states: dict[str, bool] = {}
        if self.path and self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self._states = {str(k): bool(v) for k, v in raw.items()} if isinstance(raw, dict) else {}
            except (OSError, ValueError) as e:
                log.warning("Ignoring unreadable %s: %s", self.path, e)

    def get(self, tile_id: str) -> bool:
        with self._lock:
            return self._states.get(tile_id, False)

    def set(self, tile_id: str, on: bool) -> bool:
        """Returns True if the state changed."""
        with self._lock:
            if self._states.get(tile_id, False) == bool(on) and tile_id in self._states:
                return False
            self._states[tile_id] = bool(on)
            self._save()
            return True

    def snapshot(self) -> dict[str, bool]:
        with self._lock:
            return dict(self._states)

    def prune(self, keep: set[str]) -> None:
        """Forgets tiles that are no longer toggles."""
        with self._lock:
            gone = set(self._states) - keep
            if gone:
                for k in gone:
                    del self._states[k]
                self._save()

    def _save(self) -> None:
        if not self.path:
            return
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(self._states, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as e:
            log.warning("Could not save toggle states: %s", e)


def iter_tiles(cfg: dict) -> Iterator[dict]:
    for p in cfg.get("profiles", []):
        for pg in p.get("pages", []):
            yield from pg.get("tiles", [])


def toggle_tiles(cfg: dict) -> dict[str, dict]:
    """tile id -> its toggle action, for every tile whose tap action is a toggle."""
    out = {}
    for t in iter_tiles(cfg):
        a = t.get("action")
        if isinstance(a, dict) and a.get("type") == "toggle":
            out[t["id"]] = a
    return out


def title_matches(pattern: str, title: str) -> bool:
    """"*YouTube*" style wildcards, or plain text that must appear in the title (case ignored)."""
    pattern, title = pattern.strip().lower(), (title or "").lower()
    if not pattern:
        return False
    if any(c in pattern for c in "*?["):
        return fnmatch.fnmatch(title, pattern)
    return pattern in title


def profile_for_app(cfg: dict, exe: str | None, title: str = "") -> str | None:
    """The first profile whose 'titles' match the window title, else the first that lists the app
    (e.g. "obs64.exe") in its 'apps', else None. A profile with both needs both to match."""
    if not exe and not title:
        return None
    exe = (exe or "").lower()
    by_title = by_app = None
    for p in cfg.get("profiles", []):
        apps = [a.strip().lower() for a in (p.get("apps") or []) if isinstance(a, str) and a.strip()]
        titles = [t for t in (p.get("titles") or []) if isinstance(t, str) and t.strip()]
        app_ok = bool(exe) and any(a == exe or a + ".exe" == exe for a in apps)
        if titles and any(title_matches(t, title) for t in titles) and (not apps or app_ok):
            by_title = by_title or p.get("id")
        elif app_ok and not titles:
            by_app = by_app or p.get("id")
    return by_title or by_app
