"""Tiles whose look follows something on the PC.

A tile can have
  "live": {"source": "now_playing"}                          song title, cover art, playing = on
  "live": {"source": "var", "name": "count", "format": "Count: {count}"}
  "live": {"source": "script", "shell": "powershell", "code": "...", "every": 10}
          the script prints a line (the label) or JSON {"label","sub","icon","bg","fg","on"}
  "live": {"source": "<plugin>.<status>", "args": {...}, "every": 5}   from a plugin's @plugin.status
and any label may contain {variable} placeholders. Slider widgets get their current position ("value").

The PC sends phones {"t": "tiles", "tiles": {tile id: {"label", "sub", "icon", "bg", "fg", "on", "value"}}}
whenever something changed. Nothing is measured while no phone is connected.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from typing import Any

from ..core.variables import fill

log = logging.getLogger(__name__)

FIELDS = ("label", "sub", "icon", "bg", "fg", "on", "value")
COLOR = re.compile(r"^#([0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$")
SLIDER_CONTROLS = ("volume", "mic", "app_volume", "brightness")
_HAS_VAR = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]{0,39}\}")


_APPS = (("spotify", "Spotify"), ("chrome", "Chrome"), ("msedge", "Edge"), ("firefox", "Firefox"), ("brave", "Brave"),
         ("opera", "Opera"), ("vlc", "VLC"), ("zunemusic", "Media Player"), ("zunevideo", "Films & TV"),
         ("windowsmediaplayer", "Media Player"), ("itunes", "iTunes"), ("applemusic", "Apple Music"), ("discord", "Discord"),
         ("youtube", "YouTube"), ("amazonmusic", "Amazon Music"), ("deezer", "Deezer"), ("tidal", "TIDAL"), ("netflix", "Netflix"))


def app_name(app_id: str) -> str:
    """'Spotify.exe', 'Chrome', 'Microsoft.ZuneMusic_8wekyb3d8bbwe' ... -> a name people know."""
    low = app_id.lower()
    for key, name in _APPS:
        if key in low:
            return name
    base = app_id.rsplit("\\", 1)[-1].removesuffix(".exe").removesuffix(".EXE")
    return base[:1].upper() + base[1:] if base and len(base) <= 30 and "_" not in base else ""


def clean(raw: Any) -> dict:
    """Keeps only fields of the right kind; text is cut to a sensible length."""
    if isinstance(raw, str):
        raw = {"label": raw}
    if not isinstance(raw, dict):
        return {}
    out: dict = {}
    for k in ("label", "sub"):
        if isinstance(raw.get(k), (str, int, float)) and not isinstance(raw.get(k), bool):
            out[k] = str(raw[k])[:120]
    if isinstance(raw.get("app"), str) and raw["app"].strip():
        out["app"] = raw["app"].strip()[:40]
    icon = raw.get("icon")
    if isinstance(icon, str) and len(icon) <= 120:
        out["icon"] = icon
    for k in ("bg", "fg"):
        if isinstance(raw.get(k), str) and COLOR.match(raw[k]):
            out[k] = raw[k]
    if isinstance(raw.get("on"), bool):
        out["on"] = raw["on"]
    v = raw.get("value")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        out["value"] = max(0, min(100, round(v)))
    return out


def _tiles(cfg: dict):
    for p in cfg.get("profiles", []):
        for pg in p.get("pages", []):
            yield from pg.get("tiles", [])


def parse_script_output(text: str) -> dict:
    text = (text or "").strip()
    if text.startswith("{"):
        try:
            return clean(json.loads(text))
        except ValueError:
            pass
    return clean({"label": text.splitlines()[-1] if text else ""})


class LiveTiles:
    BRIGHTNESS_EVERY = 5.0
    MEDIA_EVERY = 2.0

    def __init__(self, runner, icons=None, variables=None, plugins=None):
        self.runner = runner
        self.icons = icons
        self.variables = variables
        self.plugins = plugins
        self.values: dict[str, dict] = {}            # what the phones were last sent
        self._cache: dict[str, tuple[float, dict]] = {}   # tile id -> (next due, result)
        self._art: dict[str, str] = {}                # artwork hash -> icon name
        self._shared: dict[str, tuple[float, Any]] = {}   # e.g. "now_playing" -> (time, value)

    async def _shared_value(self, key: str, every: float, fn, *args):
        now = time.monotonic()
        hit = self._shared.get(key)
        if hit and now - hit[0] < every:
            return hit[1]
        try:
            value = await self.runner.call(fn, *args)
        except Exception as e:  # noqa: BLE001 - a reading failing must not stop the others
            log.debug("live value %s failed: %s", key, e)
            value = None
        self._shared[key] = (now, value)
        return value

    async def _now_playing(self) -> dict:
        np = await self._shared_value("now_playing", self.MEDIA_EVERY, self.runner.platform.now_playing)
        if not np:
            return {"label": "Nothing playing", "sub": "", "on": False}
        out = {"label": np.get("title") or "Unknown", "sub": np.get("artist") or "", "on": bool(np.get("playing"))}
        app = app_name(np.get("app") or "")
        if app:
            out["app"] = app
        art = np.get("art")
        if art and self.icons is not None:
            key = hashlib.sha256(art).hexdigest()
            name = self._art.get(key)
            if name is None:
                try:
                    name = await self.runner.call(self.icons.put, art)
                except Exception as e:  # noqa: BLE001
                    log.debug("cover art not usable: %s", e)
                    name = ""
                self._art[key] = name
                if len(self._art) > 200:
                    self._art.pop(next(iter(self._art)))
            if name:
                out["icon"] = f"img:{name}"
        return out

    async def _slider(self, w: dict) -> dict:
        control = w.get("control")
        p = self.runner.platform
        if control == "volume":
            v = await self._shared_value("vol.out", 1.0, p.get_volume, "output")
        elif control == "mic":
            v = await self._shared_value("vol.in", 1.0, p.get_volume, "input")
        elif control == "app_volume":
            app = str(w.get("app") or "").lower()
            v = await self._shared_value(f"app.{app}", 1.0, p.get_app_volume, app)
        elif control == "brightness":
            v = await self._shared_value("brightness", self.BRIGHTNESS_EVERY, p.get_brightness)
        else:
            v = None
        return {"value": v} if isinstance(v, (int, float)) else {}

    async def _due(self, tid: str, every: float, make) -> dict:
        now = time.monotonic()
        hit = self._cache.get(tid)
        if hit and now < hit[0]:
            return hit[1]
        try:
            result = await make()
        except Exception as e:  # noqa: BLE001
            log.debug("live tile %s failed: %s", tid, e)
            result = hit[1] if hit else {}
        self._cache[tid] = (now + every, result)
        return result

    async def _script(self, live: dict) -> dict:
        action = {"type": "script", "wait": True, "timeout": min(30, max(1, int(live.get("timeout", 10)))),
                  **{k: live[k] for k in ("shell", "code", "path", "cwd") if k in live}}
        r = await self.runner.run(action, device="live")
        if not r.ok:
            return {"label": "⚠", "sub": (r.error or "")[:60]}
        out = r.value.get("output", "") if isinstance(r.value, dict) else ""
        return parse_script_output(out)

    async def _plugin(self, source: str, live: dict) -> dict:
        if self.plugins is None:
            return {}
        r = await self.runner.call(self.plugins.status, source, live.get("args") or {})
        return clean(r)

    async def tile(self, t: dict, var_values: dict) -> dict:
        tid = t["id"]
        out: dict = {}
        w = t.get("widget")
        if isinstance(w, dict) and w.get("type") == "slider":
            out.update(await self._slider(w))
        live = t.get("live")
        if isinstance(live, dict):
            src = str(live.get("source", ""))
            every = max(1.0, min(3600.0, float(live.get("every", 5) or 5)))
            if src == "now_playing":
                out.update(await self._now_playing())
            elif src == "var":
                name = str(live.get("name", ""))
                fmt = str(live.get("format") or "{" + name + "}")
                v = var_values.get(name)
                out["label"] = fill(fmt, var_values)
                if isinstance(v, bool):
                    out["on"] = v
            elif src == "script":
                out.update(await self._due(tid, max(every, 2.0), lambda: self._script(live)))
            elif "." in src:
                out.update(await self._due(tid, every, lambda: self._plugin(src, live)))
        label = t.get("label")
        if "label" not in out and isinstance(label, str) and _HAS_VAR.search(label):
            out["label"] = fill(label, var_values)
        return clean(out)

    async def compute(self, cfg: dict) -> dict[str, dict]:
        var_values = self.variables.snapshot() if self.variables is not None else {}
        result = {}
        seen = set()
        for t in _tiles(cfg):
            seen.add(t["id"])
            if not (t.get("live") or (isinstance(t.get("widget"), dict) and t["widget"].get("type") == "slider")
                    or (isinstance(t.get("label"), str) and _HAS_VAR.search(t["label"]))):
                continue
            o = await self.tile(t, var_values)
            if o:
                result[t["id"]] = o
        for k in list(self._cache):
            if k not in seen:
                del self._cache[k]
        return result

    def changed(self, new: dict[str, dict]) -> bool:
        if new != self.values:
            self.values = new
            return True
        return False
