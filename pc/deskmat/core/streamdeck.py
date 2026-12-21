"""Imports an Elgato Stream Deck profile (.streamDeckProfile, exported from the Stream Deck app).

The file is a zip with one manifest.json per page. Their layout differs between Stream Deck versions, so
every manifest that holds buttons is read: either "Actions": {"col,row": {...}} directly, or inside
"Controllers": [{"Actions": {...}}]. Buttons DeskMat can do the same way are converted (websites, opening
programs and files, shortcuts, typed text, media keys, folders, OBS scenes); others keep their title and
picture and get a note, so you can choose an action for them.
"""
from __future__ import annotations

import io
import json
import posixpath
import re
import zipfile

from .icons import IconError, IconStore
from .keynames import NAME_OF_VK

MAX_MANIFEST = 4 * 1024 * 1024
MAX_PAGES = 100
SD = "com.elgato.streamdeck."
MEDIA = {0: ("media", "play_pause"), 1: ("media", "next"), 2: ("media", "prev"), 3: ("volume", "toggle_mute"),
         4: ("volume", "up"), 5: ("volume", "down")}
MODELS = {"20GAA9901": (3, 5), "20GAA9902": (2, 3), "20GAT9901": (4, 8), "20GBA9901": (3, 5), "20GAI9901": (2, 3),
          "20GBD9901": (2, 4), "20GBJ9901": (2, 4)}


class ImportError_(Exception):
    """Shown to the user."""


def _hotkey(settings: dict) -> dict | None:
    for hk in settings.get("Hotkeys") or []:
        if not isinstance(hk, dict):
            continue
        code = hk.get("VKeyCode", hk.get("NativeCode", -1))
        if not isinstance(code, int) or code < 0:
            continue
        key = NAME_OF_VK.get(code)
        if not key:
            continue
        keys = [m for m, k in (("ctrl", "KeyCtrl"), ("alt", "KeyOption"), ("shift", "KeyShift"), ("win", "KeyCmd"))
                if hk.get(k)]
        if key not in keys:
            keys.append(key)
        return {"type": "hotkey", "keys": keys}
    return None


def convert_action(a: dict, folders: dict[str, str]) -> tuple[dict | None, str]:
    """(DeskMat action or None, note). folders maps Stream Deck child-profile ids to page ids."""
    uuid = str(a.get("UUID", ""))
    s = a.get("Settings") if isinstance(a.get("Settings"), dict) else {}
    if uuid == SD + "system.website":
        url = str(s.get("path") or s.get("url") or "")
        if url and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url):
            url = "https://" + url
        return ({"type": "open_url", "url": url}, "") if url else (None, "website without an address")
    if uuid == SD + "system.open":
        path = str(s.get("path") or "").strip().strip('"')
        if not path:
            return None, "Open without a file"
        if path.lower().endswith((".exe", ".lnk", ".bat", ".cmd")):
            return {"type": "launch", "path": path}, ""
        return {"type": "open_path", "path": path}, ""
    if uuid in (SD + "system.hotkey", SD + "system.hotkeyswitch"):
        hk = _hotkey(s)
        return (hk, "") if hk else (None, "shortcut with keys DeskMat doesn't know")
    if uuid == SD + "system.text":
        txt = str(s.get("pastedText") or "")
        return ({"type": "text", "text": txt[:5000], "enter": bool(s.get("isSendingEnter"))}, "") if txt \
            else (None, "empty text")
    if uuid == SD + "system.multimedia":
        idx = s.get("actionIdx")
        if idx in MEDIA:
            t, op = MEDIA[idx]
            return {"type": t, "op": op}, ""
        return None, "media button"
    if uuid == SD + "profile.openchild":
        page = folders.get(str(s.get("ProfileUUID", "")).lower())
        return ({"type": "folder", "page": page}, "") if page else (None, "folder")
    if uuid == SD + "profile.backtoparent":
        return {"type": "back"}, ""
    if uuid == SD + "obs.scene" or (uuid.startswith(SD + "obsstudio") and "scene" in uuid):
        scene = s.get("sceneId") or s.get("sceneName") or s.get("scene")
        return ({"type": "obs.scene", "scene": str(scene)}, "") if scene else (None, "OBS scene")
    name = str(a.get("Name") or uuid.rsplit(".", 1)[-1] or "action")
    return None, f"not imported: {name}"


def _manifest_actions(m: dict) -> dict:
    acts = m.get("Actions")
    if isinstance(acts, dict):
        return acts
    for c in m.get("Controllers") or []:
        if isinstance(c, dict) and isinstance(c.get("Actions"), dict) and c.get("Type", "Keypad") == "Keypad":
            return c["Actions"]
    return {}


def _image(z: zipfile.ZipFile, base: str, action: dict, key: str, icons: IconStore) -> str:
    states = action.get("States") if isinstance(action.get("States"), list) else []
    state = action.get("State", 0) if isinstance(action.get("State"), int) else 0
    st = states[state] if 0 <= state < len(states) and isinstance(states[state], dict) else {}
    candidates = []
    if isinstance(st.get("Image"), str):
        candidates.append(posixpath.normpath(posixpath.join(base, st["Image"])))
    candidates += [posixpath.join(base, key, "CustomImages", f"state{state}.png"),
                   posixpath.join(base, key, "CustomImages", "state0.png")]
    names = set(z.namelist())
    for c in candidates:
        if c in names:
            try:
                return "img:" + icons.put(z.read(c))
            except (IconError, OSError):
                return ""
    return ""


def read_profile(data: bytes, icons: IconStore, name: str = "Stream Deck") -> dict:
    """A DeskMat profile (with pages) from a .streamDeckProfile file. Tile and page ids are only unique
    within the result; they are made unique when it is added to the deck."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise ImportError_("this is not a Stream Deck profile (.streamDeckProfile)") from e
    manifests = []
    for info in z.infolist():
        if posixpath.basename(info.filename).lower() == "manifest.json" and info.file_size <= MAX_MANIFEST:
            try:
                m = json.loads(z.read(info).decode("utf-8-sig"))
            except (ValueError, UnicodeDecodeError):
                continue
            if isinstance(m, dict):
                manifests.append((posixpath.dirname(info.filename), m))
    pages_src = [(base, m) for base, m in manifests if _manifest_actions(m)]
    if not pages_src:
        raise ImportError_("no buttons found in this Stream Deck profile")
    pages_src = pages_src[:MAX_PAGES]
    top = next((m for _, m in manifests if m.get("Name")), {})
    model = str((top.get("Device") or {}).get("Model", "")) if isinstance(top.get("Device"), dict) else ""
    rows_cols = MODELS.get(model)

    # Folder pages: a page whose folder name (a UUID) another button opens.
    folders: dict[str, str] = {}
    for i, (base, _) in enumerate(pages_src):
        uid = posixpath.basename(base).split(".")[0].lower()
        folders[uid] = f"sd_page_{i + 1}"
    opened = set()
    for _, m in pages_src:
        for a in _manifest_actions(m).values():
            if isinstance(a, dict) and a.get("UUID") == SD + "profile.openchild":
                opened.add(str((a.get("Settings") or {}).get("ProfileUUID", "")).lower())

    pages, n_tiles, skipped = [], 0, 0
    for i, (base, m) in enumerate(pages_src):
        acts = _manifest_actions(m)
        spots = []
        for key, a in acts.items():
            mm = re.match(r"^\s*(\d+)\s*,\s*(\d+)\s*$", str(key))
            if mm and isinstance(a, dict):
                spots.append((int(mm.group(1)), int(mm.group(2)), key, a))
        if not spots:
            continue
        rows = max(rows_cols[0] if rows_cols else 1, max(r for _, r, _, _ in spots) + 1)
        cols = max(rows_cols[1] if rows_cols else 1, max(c for c, _, _, _ in spots) + 1)
        rows, cols = min(rows, 12), min(cols, 12)
        tiles = []
        for col, row, key, a in spots:
            if row >= rows or col >= cols:
                continue
            action, note = convert_action(a, folders)
            states = a.get("States") if isinstance(a.get("States"), list) else []
            title = next((str(st.get("Title")) for st in states if isinstance(st, dict) and st.get("Title")), "")
            n_tiles += 1
            tile = {"id": f"sd{i + 1}_{row}_{col}", "row": row, "col": col, "rowSpan": 1, "colSpan": 1,
                    "label": (title or (note if not action else str(a.get("Name") or "")))[:40].replace("\n", " "),
                    "icon": _image(z, base, a, key, icons)}
            if action:
                tile["action"] = action
            else:
                skipped += 1
            tiles.append(tile)
        uid = posixpath.basename(base).split(".")[0].lower()
        pages.append({"id": f"sd_page_{i + 1}", "name": str(m.get("Name") or f"Page {len(pages) + 1}")[:40],
                      "rows": rows, "cols": cols, "tiles": tiles, **({"folder": True} if uid in opened else {})})
    if not pages:
        raise ImportError_("no buttons found in this Stream Deck profile")
    if all(p.get("folder") for p in pages):
        pages[0].pop("folder", None)
    pname = str(top.get("Name") or name)[:40]
    return {"id": "streamdeck", "name": pname, "pages": pages, "apps": [],
            "_stats": {"tiles": n_tiles, "notImported": skipped, "pages": len(pages)}}
