"""Icon packs: a .zip of pictures (PNG, JPEG, GIF, WebP, BMP, ICO) imported once, then offered in the
icon picker. Each picture is stored like an uploaded one (a PNG of at most 256 px, named by content)."""
from __future__ import annotations

import io
import json
import os
import re
import threading
import zipfile
from pathlib import Path

from .icons import MAX_INPUT_BYTES, IconError, IconStore

MAX_FILES = 2000
MAX_TOTAL = 256 * 1024 * 1024
IMAGE = re.compile(r"\.(png|jpe?g|gif|webp|bmp|ico)$", re.I)


class IconPacks:
    def __init__(self, path: Path, icons: IconStore):
        self.path = Path(path)
        self.icons = icons
        self._lock = threading.Lock()

    def _read(self) -> dict[str, list[dict]]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return {str(k): [i for i in v if isinstance(i, dict) and isinstance(i.get("icon"), str)]
                    for k, v in data.items() if isinstance(v, list)}
        except (OSError, ValueError, AttributeError):
            return {}

    def _write(self, packs: dict) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(packs, indent=1, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def list(self) -> dict[str, list[dict]]:
        with self._lock:
            return self._read()

    def all_names(self) -> set[str]:
        return {i["icon"][4:] for items in self.list().values() for i in items}

    def add(self, name: str, data: bytes) -> dict:
        """Imports a zip. Returns {"name", "added", "skipped"}."""
        name = re.sub(r"[^\w .()-]", "", str(name)).strip()[:60] or "Icon pack"
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile as e:
            raise IconError("this is not a .zip file") from e
        items, skipped, total = [], 0, 0
        for info in z.infolist():
            if info.is_dir() or not IMAGE.search(info.filename) or "__MACOSX" in info.filename:
                continue
            if len(items) >= MAX_FILES or info.file_size > MAX_INPUT_BYTES:
                skipped += 1
                continue
            total += info.file_size
            if total > MAX_TOTAL:
                raise IconError("the pictures in this pack are too large")
            try:
                stored = self.icons.put(z.read(info))
            except (IconError, OSError, RuntimeError, zipfile.BadZipFile):
                skipped += 1
                continue
            label = Path(info.filename).stem.replace("_", " ").replace("-", " ").strip()[:40]
            items.append({"icon": f"img:{stored}", "label": label})
        if not items:
            raise IconError("no usable pictures in this .zip (PNG, JPEG, GIF, WebP, BMP or ICO)")
        with self._lock:
            packs = self._read()
            base, n = name, 2
            while name in packs:
                name, n = f"{base} {n}", n + 1
            packs[name] = items
            self._write(packs)
        return {"name": name, "added": len(items), "skipped": skipped}

    def remove(self, name: str) -> None:
        with self._lock:
            packs = self._read()
            if packs.pop(name, None) is not None:
                self._write(packs)
