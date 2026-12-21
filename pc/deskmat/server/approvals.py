"""Which buttons can run things on the PC, phone permissions, and edits that wait for the PC's OK.

A phone that edits the deck decides what its buttons do on this PC. Changing a media or volume button
is harmless, but a new script, program or typed text is not, so such an edit waits until someone
approves it in the PC window (Settings: "Ask on the PC before a phone's edit can run new things").
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from typing import Iterator

# Actions that only change sound, windows or the phone's own view: a phone may add them freely.
HARMLESS = {"media", "volume", "app_volume", "audio_device", "brightness", "kbd_light", "window", "folder", "back", "profile",
            "timer", "stopwatch", "counter", "trackpad", "phone_settings", "delay", "toggle", "multi", "if", "set_var", "stop_all"}
ROLES = ("full", "press", "safe", "view")
ROLE_TEXT = {"full": "Press and edit", "press": "Press only", "safe": "Press, but no programs or scripts",
             "view": "Look only"}
ACTION_KEYS = ("action", "holdAction", "doubleAction")


def walk(action) -> Iterator[dict]:
    """The action and everything nested in it (macro steps, toggle and if branches)."""
    if isinstance(action, dict):
        yield action
        for key in ("on", "off", "then", "else"):
            yield from walk(action.get(key))
        steps = action.get("steps")
        for s in steps if isinstance(steps, list) else []:
            yield from walk(s)


def is_risky(a: dict) -> bool:
    t = str(a.get("type", ""))
    if t in HARMLESS:
        return False
    if t == "open_url":
        url = str(a.get("url", "")).lower()
        return not url.startswith(("http://", "https://", "ms-settings:", "mailto:"))
    return True


def risky_in(action) -> list[dict]:
    return [a for a in walk(action) if is_risky(a)]


def _tiles(cfg: dict) -> Iterator[dict]:
    for p in cfg.get("profiles", []) or []:
        for pg in p.get("pages", []) or []:
            yield from pg.get("tiles", []) or []


def runnable_items(cfg: dict) -> dict[str, str]:
    """canonical JSON -> a short description, for every risky action and live script in the deck."""
    out: dict[str, str] = {}
    for t in _tiles(cfg):
        name = t.get("label") or t.get("id", "?")
        for key in ACTION_KEYS:
            for a in risky_in(t.get(key)):
                out[json.dumps(a, sort_keys=True, ensure_ascii=False)] = f"{name}: {describe(a)}"
        live = t.get("live")
        if isinstance(live, dict) and live.get("source") == "script":
            out[json.dumps({"live": live}, sort_keys=True, ensure_ascii=False)] = f"{name}: live value from a script"
    return out


def describe(a: dict) -> str:
    t = a.get("type")
    if t == "script":
        what = a.get("path") or (str(a.get("code", "")).strip().splitlines() or [""])[0]
        return f"script ({a.get('shell', 'file') if not a.get('path') else 'file'}) {what[:80]}"
    if t in ("launch", "open_path"):
        return f"{'start' if t == 'launch' else 'open'} {a.get('path', '')}"
    if t == "text":
        return f"type “{str(a.get('text', ''))[:60]}”"
    if t == "hotkey":
        return "keys " + "+".join(a.get("keys") or [])
    if t == "system":
        return f"power: {a.get('op')}"
    if t == "open_url":
        return f"open {a.get('url', '')}"
    return str(t)


def new_runnables(old: dict, new: dict) -> list[str]:
    before = runnable_items(old)
    return sorted(v for k, v in runnable_items(new).items() if k not in before)


class PendingEdits:
    """Edits from phones that wait for approval on the PC (only the newest one per phone is kept)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._items: dict[str, dict] = {}

    def add(self, device: str, device_name: str, config: dict, base, changes: list[str], ws=None,
            req_id=None) -> dict:
        item = {"id": uuid.uuid4().hex[:12], "device": device, "deviceName": device_name, "config": config,
                "base": base, "changes": changes, "time": int(time.time()), "_ws": ws, "_req": req_id}
        with self._lock:
            for k, v in list(self._items.items()):
                if v["device"] == device:
                    del self._items[k]
            self._items[item["id"]] = item
        return item

    def take(self, edit_id: str) -> dict | None:
        with self._lock:
            return self._items.pop(edit_id, None)

    def list(self) -> list[dict]:
        with self._lock:
            return [{k: v for k, v in i.items() if not k.startswith("_") and k != "config"}
                    for i in self._items.values()]
