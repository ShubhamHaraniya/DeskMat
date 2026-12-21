"""Custom tile images uploaded from the phone (or dropped in by hand).

Every image is re-encoded as a PNG of at most 256x256 px, which also strips anything
unexpected inside the original file. Images are named by content hash, so uploading the
same picture twice stores it once. Tiles refer to them as "img:<name>".
"""
from __future__ import annotations

import hashlib
import io
import re
from pathlib import Path

from PIL import Image, UnidentifiedImageError

MAX_INPUT_BYTES = 4 * 1024 * 1024
MAX_SIDE = 256
NAME_RE = re.compile(r"^[0-9a-f]{20}\.png$")

Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse "decompression bomb" images


class IconError(Exception):
    pass


class IconStore:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def put(self, data: bytes) -> str:
        if not data:
            raise IconError("empty image")
        if len(data) > MAX_INPUT_BYTES:
            raise IconError("image is larger than 4 MB")
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.load()
                img = img.convert("RGBA")
                img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
                out = io.BytesIO()
                img.save(out, format="PNG", optimize=True)
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
            raise IconError(f"not a usable image: {e}") from e
        png = out.getvalue()
        name = hashlib.sha256(png).hexdigest()[:20] + ".png"
        path = self.folder / name
        if not path.exists():
            path.write_bytes(png)
        return name

    def get(self, name: str) -> bytes:
        if not isinstance(name, str) or not NAME_RE.match(name):
            raise IconError("bad icon name")
        path = self.folder / name
        if not path.is_file():
            raise IconError("not found")
        return path.read_bytes()

    def names(self) -> list[str]:
        return sorted(p.name for p in self.folder.glob("*.png") if NAME_RE.match(p.name))

    def unused(self, cfg: dict, keep: set[str] = frozenset()) -> list[str]:
        """Pictures no tile uses and no icon pack holds."""
        used = set(keep)
        for p in cfg.get("profiles", []):
            for pg in p.get("pages", []):
                for t in pg.get("tiles", []):
                    for k in ("icon", "onIcon"):
                        v = t.get(k)
                        if isinstance(v, str) and v.startswith("img:"):
                            used.add(v[4:])
        return [n for n in self.names() if n not in used]

    def remove(self, names: list[str]) -> int:
        n = 0
        for name in names:
            if NAME_RE.match(name):
                try:
                    (self.folder / name).unlink()
                    n += 1
                except OSError:
                    pass
        return n
