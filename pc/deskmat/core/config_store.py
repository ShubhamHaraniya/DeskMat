"""Loads, validates and saves config.json, and notices when you edit it by hand."""
from __future__ import annotations

import copy
import json
import logging
import os
import threading
from pathlib import Path
from typing import Callable

from .defaults import LOOKS, SCHEMA_VERSION, THEME_MODES, WALLPAPERS, WIDGET_TYPES, default_config, default_theme

log = logging.getLogger(__name__)


class ConfigError(Exception):
    pass


class ConflictError(ConfigError):
    """The config was changed elsewhere since the editor loaded it."""


# Field types exactly as the phone reads them (android .../data/model/Models.kt). A value of another
# type would make the phone refuse the whole deck, so the PC refuses it first, with a clear message.
_TILE_TYPES = {
    "label": str, "icon": str, "bg": str, "bg2": str, "fg": str, "pressedBg": str, "border": str, "labelPos": str,
    "onLabel": str, "onIcon": str, "onBg": str, "borderWidth": int, "bold": bool, "confirm": bool,
    "iconScale": (int, float),
}
_WIDGET_TYPES = {"type": str, "metric": str, "color": str, "span": int, "max": (int, float),
                 "warn": (int, float), "crit": (int, float), "control": str, "app": str, "format": str}
_PAGE_TYPES = {"id": str, "name": str, "folder": bool, "dock": bool}
_PROFILE_TYPES = {"id": str, "name": str}
_DECK_TYPES = {"haptics": bool, "clickSound": bool, "keepScreenOn": bool, "fireOnDown": bool, "showLabels": bool,
               "tileRadius": int, "tileSpacing": int, "pagePadding": int}
_DECK_REQUIRED = {"tileRadius", "tileSpacing", "pagePadding", "iconScale", "labelScale", "tileAspect"}
SLIDER_CONTROLS = ("volume", "mic", "app_volume", "brightness")
LIVE_SOURCES = ("now_playing", "var", "script")


def _type_ok(v, want) -> bool:
    if v is None:
        return False
    if want is int:
        return isinstance(v, int) and not isinstance(v, bool)
    if want == (int, float):
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return isinstance(v, want)


def _types(obj: dict, spec: dict, where: str, errors: list[str], nullable: tuple = ()) -> None:
    for key, want in spec.items():
        if key not in obj or (obj[key] is None and key in nullable):
            continue
        if not _type_ok(obj[key], want):
            kind = {str: "text", bool: "true or false", int: "a whole number"}.get(want, "a number")
            errors.append(f"{where}: '{key}' must be {kind}")


def _str_list(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _validate_live(live, tid: str, errors: list[str]) -> None:
    if not isinstance(live, dict) or not isinstance(live.get("source"), str):
        errors.append(f"tile '{tid}': 'live' needs a 'source' (now_playing, var, script or a plugin's)")
        return
    src = live["source"]
    if src not in LIVE_SOURCES and "." not in src:
        errors.append(f"tile '{tid}': live source '{src}' is unknown")
    if src == "var" and not (isinstance(live.get("name"), str) and live["name"]):
        errors.append(f"tile '{tid}': a live variable needs a 'name'")
    if src == "script" and not (live.get("code") or live.get("path")):
        errors.append(f"tile '{tid}': a live script needs 'code' or 'path'")
    every = live.get("every")
    if every is not None and (isinstance(every, bool) or not isinstance(every, (int, float)) or not 1 <= every <= 3600):
        errors.append(f"tile '{tid}': live 'every' must be 1-3600 seconds")


def _validate_portrait(pg: dict, pgid: str, tile_ids: set[str], errors: list[str]) -> None:
    po = pg.get("portrait")
    if po is None:
        return
    if not isinstance(po, dict):
        errors.append(f"page '{pgid}': 'portrait' must be an object")
        return
    rows, cols = po.get("rows"), po.get("cols")
    if not (_type_ok(rows, int) and _type_ok(cols, int) and 1 <= rows <= 12 and 1 <= cols <= 12):
        errors.append(f"page '{pgid}': portrait rows and cols must be integers 1..12")
        return
    place = po.get("place", {})
    if not isinstance(place, dict):
        errors.append(f"page '{pgid}': portrait 'place' must map tile ids to [row, col, rowSpan, colSpan]")
        return
    for tid, spot in place.items():
        if not (isinstance(spot, list) and len(spot) == 4 and all(_type_ok(x, int) for x in spot)):
            errors.append(f"page '{pgid}': portrait place of '{tid}' must be [row, col, rowSpan, colSpan]")
            continue
        r, c, rs, cs = spot
        if r < 0 or c < 0 or rs < 1 or cs < 1 or r + rs > rows or c + cs > cols:
            errors.append(f"page '{pgid}': tile '{tid}' does not fit in the portrait {rows}x{cols} grid")


def validate(cfg: dict) -> list[str]:
    """Returns a list of problems; an empty list means the config is usable."""
    errors: list[str] = []
    if not isinstance(cfg, dict):
        return ["config must be a JSON object"]
    profiles = cfg.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        return ["'profiles' must be a non-empty list"]
    seen_tiles: set[str] = set()
    profile_ids = set()
    page_ids: set[str] = set()
    for p in profiles:
        if not isinstance(p, dict):
            errors.append("every profile must be an object")
            continue
        pid = p.get("id")
        if not isinstance(pid, str) or not pid:
            errors.append("every profile needs a string 'id'")
            continue
        if pid in profile_ids:
            errors.append(f"profile id '{pid}' is used twice")
        profile_ids.add(pid)
        _types(p, _PROFILE_TYPES, f"profile '{pid}'", errors)
        apps = p.get("apps")
        if apps is not None and not _str_list(apps):
            errors.append(f"profile '{pid}': 'apps' must be a list of exe names like \"obs64.exe\"")
        titles = p.get("titles")
        if titles is not None and not _str_list(titles):
            errors.append(f"profile '{pid}': 'titles' must be a list of texts like \"*YouTube*\"")
        pages = p.get("pages")
        if not isinstance(pages, list) or not pages:
            errors.append(f"profile '{pid}': 'pages' must be a non-empty list")
            continue
        docks = [pg for pg in pages if isinstance(pg, dict) and pg.get("dock") is True]
        if len(docks) > 1:
            errors.append(f"profile '{pid}': only one page can be the dock")
        for pg in docks:
            if pg.get("rows") != 1 or not (_type_ok(pg.get("cols"), int) and 1 <= pg["cols"] <= 8) or pg.get("folder") is not True:
                errors.append(f"profile '{pid}': the dock page must have 1 row, 1..8 columns and \"folder\": true")
        for pg in pages:
            if not isinstance(pg, dict):
                errors.append(f"profile '{pid}': every page must be an object")
                continue
            pgid = pg.get("id", "?")
            if not isinstance(pg.get("id"), str) or not pg["id"]:
                errors.append(f"profile '{pid}': every page needs a string 'id'")
            elif pgid in page_ids:
                errors.append(f"page id '{pgid}' is used twice (ids must be unique)")
            page_ids.add(pgid if isinstance(pgid, str) else "?")
            _types(pg, _PAGE_TYPES, f"page '{pgid}'", errors)
            rows, cols = pg.get("rows"), pg.get("cols")
            if not (_type_ok(rows, int) and _type_ok(cols, int) and 1 <= rows <= 12 and 1 <= cols <= 12):
                errors.append(f"page '{pgid}': rows and cols must be integers 1..12")
                continue
            if not isinstance(pg.get("tiles", []), list):
                errors.append(f"page '{pgid}': 'tiles' must be a list")
                continue
            if "folder" in pg and not isinstance(pg["folder"], bool):
                errors.append(f"page '{pgid}': 'folder' must be true or false")
            for t in pg.get("tiles", []):
                if not isinstance(t, dict):
                    errors.append(f"page '{pgid}': every tile must be an object")
                    continue
                tid = t.get("id")
                if not isinstance(tid, str) or not tid:
                    errors.append(f"page '{pgid}': every tile needs a string 'id'")
                    continue
                if tid in seen_tiles:
                    errors.append(f"tile id '{tid}' is used twice (ids must be unique)")
                seen_tiles.add(tid)
                r, c = t.get("row"), t.get("col")
                rs, cs = t.get("rowSpan", 1), t.get("colSpan", 1)
                _types(t, _TILE_TYPES, f"tile '{tid}'", errors, nullable=("iconScale",))
                if not all(_type_ok(v, int) for v in (r, c, rs, cs)):
                    errors.append(f"tile '{tid}': row/col/rowSpan/colSpan must be integers")
                    continue
                if r < 0 or c < 0 or rs < 1 or cs < 1 or r + rs > rows or c + cs > cols:
                    errors.append(f"tile '{tid}' does not fit in the {rows}x{cols} grid")
                if "confirm" in t and not isinstance(t["confirm"], bool):
                    errors.append(f"tile '{tid}': 'confirm' must be true or false")
                for key in ("action", "holdAction", "doubleAction"):
                    a = t.get(key)
                    if a is not None and not (isinstance(a, dict) and isinstance(a.get("type"), str)):
                        errors.append(f"tile '{tid}': '{key}' must be an object with a 'type'")
                keys = t.get("pcHotkey")
                if keys is not None and not (isinstance(keys, list) and all(isinstance(k, str) for k in keys)):
                    errors.append(f"tile '{tid}': 'pcHotkey' must be a list of keys like [\"ctrl\", \"alt\", \"f1\"]")
                w = t.get("widget")
                if w is not None:
                    if not (isinstance(w, dict) and w.get("type") in WIDGET_TYPES):
                        errors.append(f"tile '{tid}': 'widget' needs a type ({', '.join(WIDGET_TYPES)})")
                    elif w["type"] == "slider":
                        if w.get("control") not in SLIDER_CONTROLS:
                            errors.append(f"tile '{tid}': a slider's 'control' must be one of "
                                          + ", ".join(SLIDER_CONTROLS))
                        elif w["control"] == "app_volume" and not (isinstance(w.get("app"), str) and w["app"].strip()):
                            errors.append(f"tile '{tid}': an app volume slider needs 'app', like \"spotify.exe\"")
                    elif w["type"] != "clock" and not (isinstance(w.get("metric"), str) and w["metric"]):
                        errors.append(f"tile '{tid}': a {w['type']} widget needs a metric")
                    if isinstance(w, dict):
                        _types(w, _WIDGET_TYPES, f"tile '{tid}' widget", errors, nullable=("max", "warn", "crit"))
                if "live" in t:
                    _validate_live(t["live"], tid, errors)
            if isinstance(pg.get("tiles"), list):
                _validate_portrait(pg, pgid, {t.get("id") for t in pg["tiles"] if isinstance(t, dict)}, errors)
    if cfg.get("activeProfile") not in profile_ids:
        errors.append("'activeProfile' must name one of the profiles")
    errors += _validate_deck(cfg.get("deck"))
    return errors


_DECK_RANGES = {
    "tileRadius": (0, 64), "tileSpacing": (0, 48), "pagePadding": (0, 64),
    "iconScale": (0.05, 0.9), "labelScale": (0.04, 0.4), "tileAspect": (0.0, 4.0),
}


def _validate_deck(deck) -> list[str]:
    if deck is None:
        return []
    if not isinstance(deck, dict):
        return ["'deck' must be an object"]
    errors = []
    for key, (lo, hi) in _DECK_RANGES.items():
        v = deck.get(key)
        if (v is None and key in _DECK_REQUIRED and key in deck) or (
                v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi)):
            errors.append(f"deck.{key} must be a number {lo}..{hi}")
    _types(deck, _DECK_TYPES, "deck", errors)
    if "look" in deck and deck["look"] not in LOOKS:
        errors.append(f"deck.look must be one of {', '.join(LOOKS)}")
    if "wallpaper" in deck and deck["wallpaper"] not in WALLPAPERS:
        errors.append(f"deck.wallpaper must be one of {', '.join(WALLPAPERS)}")
    theme = deck.get("theme")
    if theme is not None:
        if not isinstance(theme, dict) or theme.get("mode") not in THEME_MODES:
            errors.append(f"deck.theme.mode must be one of {', '.join(THEME_MODES)}")
        elif theme.get("custom") is not None:
            custom = theme["custom"]
            if not isinstance(custom, dict) or not all(isinstance(v, str) for v in custom.values()):
                errors.append("deck.theme.custom colours must be text like \"#1C2541\"")
    return errors


def validate_server(s: dict) -> list[str]:
    """Checks the PC-only settings. Used when they are changed from the companion window."""
    errors = []

    def whole(key, lo, hi):
        v = s.get(key)
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            errors.append(f"{key} must be a whole number {lo}..{hi}")

    whole("port", 1024, 65535)
    whole("vitals_interval_ms", 250, 10000)
    whole("action_timeout", 5, 3600)
    for key in ("lan_enabled", "adb_reverse", "phone_edit", "update_check", "approve_phone_edits", "trackpad"):
        if not isinstance(s.get(key), bool):
            errors.append(f"{key} must be true or false")
    for key in ("adb_path", "lhm_url"):
        if not isinstance(s.get(key), str):
            errors.append(f"{key} must be text")
    if isinstance(s.get("lhm_url"), str) and s["lhm_url"] and not s["lhm_url"].startswith(("http://", "https://")):
        errors.append("lhm_url must start with http://")
    return errors


def checked(raw: dict) -> dict:
    """A complete, valid config made from `raw`, or ConfigError. Whatever shape the data has: it can
    come from a hand edit, a phone or a backup file."""
    try:
        cfg = _merge_defaults(migrate(raw))
        errors = validate(cfg)
        cfg["revision"] = int(cfg["revision"])
    except (AttributeError, TypeError, ValueError, KeyError) as e:
        raise ConfigError(f"the config has the wrong structure ({e})") from e
    if errors:
        raise ConfigError("; ".join(errors[:10]))
    return cfg


def migrate(cfg: dict) -> dict:
    """Upgrades older config files. Schema 1 is the first, so nothing to do yet."""
    schema = cfg.get("schema", 1)
    if schema > SCHEMA_VERSION:
        raise ConfigError(f"config schema {schema} is newer than this app supports ({SCHEMA_VERSION})")
    cfg["schema"] = SCHEMA_VERSION
    return cfg


def _merge_defaults(cfg: dict) -> dict:
    """Fills in sections a hand-written config may leave out."""
    d = default_config()
    for section in ("server", "deck"):
        merged = dict(d[section])
        merged.update(cfg.get(section) or {})
        cfg[section] = merged
    deck = cfg["deck"]
    deck.pop("background", None)  # M1 field, replaced by the theme
    theme = dict(default_theme())
    if isinstance(deck.get("theme"), dict):
        theme.update(deck["theme"])
        custom = dict(default_theme()["custom"])
        custom.update(theme.get("custom") or {})
        theme["custom"] = custom
    deck["theme"] = theme
    cfg.setdefault("revision", 1)
    return cfg


class ConfigStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.RLock()
        self._config: dict | None = None
        self._mtime: float = 0.0
        self._tiles: dict[str, dict] = {}
        self.on_change: Callable[[], None] | None = None   # called with every new config; must not block

    # ---- reading -------------------------------------------------------------
    def load(self) -> dict:
        with self._lock:
            if not self.path.exists():
                log.info("No config found, writing defaults to %s", self.path)
                self._set(default_config())
                self._write()
                return self.get()
            self._mtime = self.path.stat().st_mtime
            cfg = self._read_file()
            self._set(cfg)
            return self.get()

    def _read_file(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (ValueError, RecursionError) as e:
            raise ConfigError(f"config.json is not valid JSON: {e}") from e
        return checked(raw)

    def get(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._config)

    @property
    def revision(self) -> int:
        with self._lock:
            return int(self._config["revision"])

    def find_tile(self, tile_id: str) -> dict | None:
        with self._lock:
            t = self._tiles.get(tile_id)
            return copy.deepcopy(t) if t else None

    def server_settings(self) -> dict:
        with self._lock:
            return dict(self._config["server"])

    # ---- writing -------------------------------------------------------------
    def save(self, cfg: dict) -> dict:
        cfg = checked(copy.deepcopy(cfg))
        with self._lock:
            cfg["revision"] = self.revision + 1 if self._config else 1
            self._set(cfg)
            self._write()
            return self.get()

    def save_from_client(self, client_cfg: dict, base_revision, force: bool = False) -> dict:
        """Saves a config edited on the phone. The phone never sees the PC-only "server"
        section, so the current one is kept. Refuses (ConflictError) when the config changed
        since the phone loaded it, unless force is set."""
        if not isinstance(client_cfg, dict):
            raise ConfigError("config must be a JSON object")
        with self._lock:
            if not force and base_revision != self.revision:
                raise ConflictError(f"config changed on the PC (now revision {self.revision})")
            cfg = copy.deepcopy(client_cfg)
            cfg["server"] = self.server_settings()
            return self.save(cfg)

    def save_server_settings(self, values: dict) -> dict:
        """Changes the PC-only settings. The revision stays the same: phones never see them."""
        with self._lock:
            merged = self.server_settings()
            merged.update({k: v for k, v in values.items() if k in merged})
            errors = validate_server(merged)
            if errors:
                raise ConfigError("; ".join(errors))
            self._config["server"] = merged
            self._write()
            return dict(merged)

    def reload_if_changed(self) -> bool:
        """Picks up hand edits. Returns True when a new config was loaded."""
        with self._lock:
            try:
                mtime = self.path.stat().st_mtime
            except FileNotFoundError:
                return False
            if mtime == self._mtime:
                return False
            self._mtime = mtime
            try:
                cfg = self._read_file()
            except ConfigError as e:
                log.error("Ignoring edited config.json (keeping the previous one): %s", e)
                return False
            old_rev = self.revision
            cfg["revision"] = max(int(cfg.get("revision", 0)), old_rev + 1)
            self._set(cfg)
            log.info("config.json changed on disk, now at revision %d", cfg["revision"])
            return True

    def _set(self, cfg: dict) -> None:
        self._config = cfg
        tiles = {}
        for p in cfg["profiles"]:
            for pg in p["pages"]:
                for t in pg.get("tiles", []):
                    tiles[t["id"]] = t
        self._tiles = tiles
        if self.on_change:
            self.on_change()

    def _write(self) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self._config, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)
        self._mtime = self.path.stat().st_mtime
