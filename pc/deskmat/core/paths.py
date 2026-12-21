"""Where DeskMat keeps its files (config, paired devices, TLS keys, logs)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "DeskMat"


def default_data_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / APP_NAME


OLD_APP_NAME = "DeckPadPro"
MIGRATE = ("config.json", "icons", "plugins", "plugins.json", "states.json", "variables.json")


def migrate_from_deckpad(new_root: Path, old_root: Path | None = None) -> list[str]:
    """First start of DeskMat on a PC that had DeckPad Pro: brings the deck, pictures, plugins and their
    settings over. Paired phones and keys are not copied: the phone app is a new one and pairs again.
    Returns what was copied (nothing when DeskMat already has data, or there was no DeckPad Pro)."""
    import shutil
    new_root = Path(new_root)
    old_root = Path(old_root) if old_root else new_root.with_name(OLD_APP_NAME)
    if new_root.exists() or not (old_root / "config.json").is_file():
        return []
    new_root.mkdir(parents=True)
    copied = []
    for name in MIGRATE:
        src = old_root / name
        try:
            if src.is_dir():
                shutil.copytree(src, new_root / name)
            elif src.is_file():
                shutil.copy2(src, new_root / name)
            else:
                continue
            copied.append(name)
        except OSError:
            pass
    return copied


class Paths:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.config = self.root / "config.json"
        self.devices = self.root / "devices.json"
        self.tls_dir = self.root / "tls"
        self.cert = self.tls_dir / "cert.pem"
        self.key = self.tls_dir / "key.pem"
        self.logs = self.root / "logs"
        self.pairing_page = self.root / "pairing.html"
        self.icons = self.root / "icons"
        self.states = self.root / "states.json"
        self.plugins = self.root / "plugins"
        self.plugin_state = self.root / "plugins.json"
        self.variables = self.root / "variables.json"
        self.history = self.root / "history.jsonl"
        self.icon_packs = self.root / "icon_packs.json"
        self.tools = self.root / "platform-tools"      # adb, downloaded on request

    def ensure(self) -> "Paths":
        for d in (self.root, self.tls_dir, self.logs, self.icons, self.plugins):
            d.mkdir(parents=True, exist_ok=True)
        return self


_apk_cache: tuple[float, Path | None] = (0.0, None)


def bundled_apk() -> Path | None:
    """The phone app that came with this DeskMat: next to the packaged program, or in dist/ of the source.
    Looked up at most once a minute (the PC window asks every two seconds)."""
    import time
    global _apk_cache
    if time.monotonic() - _apk_cache[0] < 60 and _apk_cache[0]:
        return _apk_cache[1]
    root = Path(__file__).resolve().parents[2]
    found = sorted([*(root / "phone").glob("*.apk"), *(root.parent / "dist").glob("DeskMat-*.apk")],
                   key=lambda p: p.stat().st_mtime)
    _apk_cache = (time.monotonic(), found[-1] if found else None)
    return _apk_cache[1]
