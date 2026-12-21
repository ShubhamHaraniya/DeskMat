"""Backup files: a .zip with the deck (deck.json) and the images its tiles use.

Left out on purpose: paired phones, keys, plugin settings (they can hold passwords) and this PC's
connection settings. So a backup can also be shared with someone else.
"""
from __future__ import annotations

import io
import json
import zipfile
from typing import Callable, Iterator

from ..core.config_store import ConfigError, ConfigStore
from ..core.icons import MAX_INPUT_BYTES, NAME_RE, IconError, IconStore

FORMAT = "deskmat-backup"
MAX_CONFIG = 8 * 1024 * 1024
MAX_ICONS = 2000
MAX_TOTAL = 128 * 1024 * 1024     # unpacked
ICON_KEYS = ("icon", "onIcon")
ACTION_KEYS = ("action", "holdAction", "doubleAction")


def _tiles(profiles: list) -> Iterator[dict]:
    for p in profiles:
        for pg in p.get("pages", []):
            yield from pg.get("tiles", [])


def _icons_used(profiles: list) -> set[str]:
    return {t[k][4:] for t in _tiles(profiles) for k in ICON_KEYS
            if isinstance(t.get(k), str) and t[k].startswith("img:")}


def walk_actions(action, visit: Callable[[dict], None]) -> None:
    """Calls visit for an action and everything nested in it."""
    if isinstance(action, dict):
        visit(action)
        for key in ("on", "off", "then", "else"):
            walk_actions(action.get(key), visit)
        steps = action.get("steps")
        for s in steps if isinstance(steps, list) else []:
            walk_actions(s, visit)


def make_backup(config: ConfigStore, icons: IconStore) -> bytes:
    cfg = {k: v for k, v in config.get().items() if k != "server"}
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("deck.json", json.dumps({"format": FORMAT, "version": 1, "config": cfg}, indent=2,
                                           ensure_ascii=False))
        for name in sorted(_icons_used(cfg["profiles"])):
            try:
                z.writestr(f"icons/{name}", icons.get(name))
            except IconError:
                pass  # the tile already shows a missing image
    return out.getvalue()


def read_backup(data: bytes) -> tuple[dict, dict[str, bytes]]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("deck.json")
            if info.file_size > MAX_CONFIG:
                raise ConfigError("the deck in this backup is too large")
            doc = json.loads(z.read(info).decode("utf-8"))
            if not isinstance(doc, dict) or doc.get("format") != FORMAT or not isinstance(doc.get("config"), dict):
                raise ConfigError("this is not a DeskMat backup")
            icons, total = {}, 0
            for i in z.infolist():
                name = i.filename[6:] if i.filename.startswith("icons/") else ""
                if NAME_RE.match(name) and i.file_size <= MAX_INPUT_BYTES and len(icons) < MAX_ICONS:
                    total += i.file_size
                    if total > MAX_TOTAL:
                        raise ConfigError("the pictures in this backup are too large")
                    icons[name] = z.read(i)
            return doc["config"], icons
    except (zipfile.BadZipFile, KeyError, ValueError, RuntimeError, NotImplementedError, EOFError) as e:
        raise ConfigError("this is not a DeskMat backup") from e


def describe(cfg: dict, icons: dict) -> dict:
    """What is inside, so the user can decide. Counts actions that run things on the PC."""
    counts: dict[str, int] = {}

    def visit(a):
        t = str(a.get("type"))
        counts[t] = counts.get(t, 0) + 1

    try:
        profiles = cfg["profiles"]
        for t in _tiles(profiles):
            for k in ACTION_KEYS:
                walk_actions(t.get(k), visit)
        links = 0
        from ..server.approvals import is_risky, walk
        for t in _tiles(profiles):
            for k in ACTION_KEYS:
                links += sum(1 for a in walk(t.get(k)) if a.get("type") == "open_url" and is_risky(a))
        live_scripts = sum(1 for t in _tiles(profiles)
                           if isinstance(t.get("live"), dict) and t["live"].get("source") == "script")
        return {
            "profiles": [str(p.get("name") or p.get("id")) for p in profiles],
            "tiles": sum(1 for _ in _tiles(profiles)), "icons": len(icons),
            "scripts": counts.get("script", 0) + live_scripts,
            "launches": counts.get("launch", 0) + counts.get("open_path", 0),
            "power": counts.get("system", 0), "typing": counts.get("text", 0) + counts.get("hotkey", 0)
            + counts.get("mouse", 0) + counts.get("clipboard", 0),
            "links": links, "shortcuts": sum(1 for t in _tiles(profiles) if t.get("pcHotkey")),
            "plugins": sorted({t.split(".")[0] for t in counts if "." in t}),
        }
    except (KeyError, TypeError, AttributeError) as e:
        raise ConfigError("the deck in this backup is damaged") from e


def _unique(wanted: str, taken: set[str]) -> str:
    name, n = wanted, 2
    while name in taken:
        name, n = f"{wanted}_{n}", n + 1
    taken.add(name)
    return name


def merge_profiles(current: dict, incoming: list[dict]) -> dict:
    """Adds profiles next to the existing ones, renaming ids that are already in use."""
    profile_ids = {p["id"] for p in current["profiles"]}
    tile_ids = {t["id"] for t in _tiles(current["profiles"])}
    page_ids = {pg["id"] for p in current["profiles"] for pg in p.get("pages", [])}
    names = {p.get("name") for p in current["profiles"]}
    renamed = {p["id"]: _unique(p["id"], profile_ids) for p in incoming}

    for p in incoming:
        p["id"] = renamed[p["id"]]
        if p.get("name") in names:
            p["name"] = f"{p['name']} (imported)"
        pages = {}                                   # page ids are unique across the whole deck too
        for pg in p.get("pages", []):
            pages[pg["id"]] = pg["id"] = _unique(pg["id"], page_ids)

        def fix(a, pages=pages):
            if a.get("type") == "profile" and a.get("profile") in renamed:
                a["profile"] = renamed[a["profile"]]
            if a.get("type") == "folder" and a.get("page") in pages:
                a["page"] = pages[a["page"]]

        for pg in p.get("pages", []):
            tiles = {}
            for t in pg.get("tiles", []):
                old = t["id"]
                t["id"] = tiles[old] = _unique(old, tile_ids)
                t.pop("pcHotkey", None)     # it would clash with the original's, or surprise you
                for k in ACTION_KEYS:
                    walk_actions(t.get(k), fix)
            po = pg.get("portrait")
            if isinstance(po, dict) and isinstance(po.get("place"), dict):
                po["place"] = {tiles.get(k, k): v for k, v in po["place"].items()}
    current["profiles"] += incoming
    return current


def restore(config: ConfigStore, icons: IconStore, data: bytes, mode: str) -> dict:
    """mode "replace" = the whole deck; "add" = only its profiles, next to the current ones."""
    cfg, images = read_backup(data)
    describe(cfg, images)  # raises when damaged
    # Images are re-encoded on the way in, so their (content-based) names can change.
    new_names = {}
    for name, raw in images.items():
        try:
            new_names[name] = icons.put(raw)
        except IconError:
            pass
    for t in _tiles(cfg["profiles"]):
        for k in ICON_KEYS:
            if isinstance(t.get(k), str) and t[k][4:] in new_names and t[k].startswith("img:"):
                t[k] = "img:" + new_names[t[k][4:]]
    try:
        if mode == "add":
            cfg = merge_profiles({k: v for k, v in config.get().items() if k != "server"}, cfg["profiles"])
        return config.save_from_client(cfg, None, force=True)
    except (KeyError, TypeError, AttributeError) as e:
        raise ConfigError("the deck in this backup is damaged") from e
