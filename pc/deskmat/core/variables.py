"""Named values that buttons can set and test ("set_var" and "if" actions), and that tiles can show.

Values are text, numbers or true/false. They are saved in variables.json, so they survive a restart.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,39}$")
MAX_VARS = 500
MAX_TEXT = 1000


def check_name(name) -> str:
    if not isinstance(name, str) or not NAME_RE.match(name):
        raise ValueError("a variable name uses letters, digits and _, and starts with a letter")
    return name


def clean_value(v):
    if isinstance(v, bool) or v is None:
        return bool(v)
    if isinstance(v, (int, float)):
        return v
    return str(v)[:MAX_TEXT]


class Variables:
    def __init__(self, path: Path | None):
        self.path = Path(path) if path else None
        self._lock = threading.Lock()
        self._values: dict[str, object] = {}
        self.on_change: Callable[[], None] | None = None
        if self.path and self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    self._values = {k: clean_value(v) for k, v in raw.items() if isinstance(k, str) and NAME_RE.match(k)}
            except (OSError, ValueError) as e:
                log.warning("Ignoring unreadable %s: %s", self.path, e)

    def get(self, name: str, default=None):
        with self._lock:
            return self._values.get(name, default)

    def snapshot(self) -> dict:
        with self._lock:
            return dict(self._values)

    def set(self, name: str, value) -> bool:
        """Returns True when the value changed."""
        check_name(name)
        value = clean_value(value)
        with self._lock:
            if name in self._values and self._values[name] == value and type(self._values[name]) is type(value):
                return False
            if name not in self._values and len(self._values) >= MAX_VARS:
                raise ValueError(f"at most {MAX_VARS} variables")
            self._values[name] = value
            self._save()
        if self.on_change:
            self.on_change()
        return True

    def delete(self, name: str) -> None:
        with self._lock:
            if self._values.pop(name, None) is None:
                return
            self._save()
        if self.on_change:
            self.on_change()

    def _save(self) -> None:
        if not self.path:
            return
        tmp = self.path.with_suffix(".json.tmp")
        try:
            tmp.write_text(json.dumps(self._values, indent=1, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError as e:
            log.warning("Could not save variables: %s", e)


_PLACEHOLDER = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]{0,39})\}")


def fill(text: str, values: dict) -> str:
    """'Count: {count}' -> 'Count: 3'. Unknown names stay as they are."""
    def sub(m):
        v = values.get(m.group(1))
        if v is None:
            return m.group(0)
        if isinstance(v, bool):
            return "on" if v else "off"
        if isinstance(v, float) and v.is_integer():
            return str(int(v))
        return str(v)
    return _PLACEHOLDER.sub(sub, text)
