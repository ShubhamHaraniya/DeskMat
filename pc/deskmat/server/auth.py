"""Paired-device allow-list and one-time pairing codes."""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class DeviceStore:
    """devices.json holds only a hash of each device's token, never the token itself."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._devices: dict[str, dict] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self._devices = {d["id"]: d for d in data.get("devices", [])
                             if isinstance(d.get("tokenHash"), str)}
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            log.error("devices.json is damaged, starting with no paired devices: %s", e)
            self._devices = {}

    def _save(self) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"devices": list(self._devices.values())}, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def add(self, device_id: str, name: str, role: str = "full") -> str:
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        with self._lock:
            old = self._devices.get(device_id, {})
            self._devices[device_id] = {
                "id": device_id,
                "name": name[:64],
                "tokenHash": _hash_token(token),
                "created": now,
                "lastSeen": now,
                "role": old.get("role", role),      # pairing again keeps what the phone may do
            }
            self._save()
        log.info("Paired new device '%s' (%s)", name, device_id)
        return token

    def verify(self, device_id: str, token: str) -> bool:
        with self._lock:
            d = self._devices.get(device_id)
            if not d or not isinstance(token, str):
                return False
            return hmac.compare_digest(d["tokenHash"], _hash_token(token))

    def touch(self, device_id: str) -> None:
        with self._lock:
            if device_id in self._devices:
                self._devices[device_id]["lastSeen"] = int(time.time())
                self._save()

    def role_of(self, device_id: str) -> str:
        with self._lock:
            d = self._devices.get(device_id)
            return d.get("role", "full") if d else "view"

    def set_role(self, device_id: str, role: str) -> None:
        from .approvals import ROLES
        if role not in ROLES:
            raise ValueError(f"role must be one of {', '.join(ROLES)}")
        with self._lock:
            if device_id not in self._devices:
                raise KeyError(device_id)
            self._devices[device_id]["role"] = role
            self._save()

    def rename(self, device_id: str, name: str) -> None:
        name = "".join(c for c in str(name) if c.isprintable()).strip()[:64]
        if not name:
            raise ValueError("the name is empty")
        with self._lock:
            if device_id not in self._devices:
                raise KeyError(device_id)
            self._devices[device_id]["name"] = name
            self._save()

    def remove(self, device_id: str) -> bool:
        with self._lock:
            removed = self._devices.pop(device_id, None) is not None
            if removed:
                self._save()
            return removed

    def clear(self) -> None:
        with self._lock:
            self._devices.clear()
            self._save()

    def list(self) -> list[dict]:
        with self._lock:
            return [{"role": "full", **{k: v for k, v in d.items() if k != "tokenHash"}} for d in self._devices.values()]

    def name_of(self, device_id: str) -> str:
        with self._lock:
            d = self._devices.get(device_id)
            return d["name"] if d else device_id


class PairingManager:
    """A 6-digit code that is valid for `ttl` seconds, works once, and is
    cancelled after `max_attempts` wrong guesses."""

    def __init__(self, ttl: int = 120, max_attempts: int = 5, clock: Callable[[], float] = time.monotonic):
        self.ttl = ttl
        self.max_attempts = max_attempts
        self._clock = clock
        self._lock = threading.Lock()
        self._code: str | None = None
        self._expires = 0.0
        self._failures = 0

    def start(self) -> str:
        with self._lock:
            self._code = f"{secrets.randbelow(1_000_000):06d}"
            self._expires = self._clock() + self.ttl
            self._failures = 0
            return self._code

    def cancel(self) -> None:
        with self._lock:
            self._code = None

    def is_open(self) -> bool:
        with self._lock:
            return self._code is not None and self._clock() < self._expires

    def seconds_left(self) -> int:
        with self._lock:
            if self._code is None:
                return 0
            return max(0, int(self._expires - self._clock()))

    def attempt(self, code: str) -> bool:
        with self._lock:
            if self._code is None or self._clock() >= self._expires:
                self._code = None
                return False
            if isinstance(code, str) and hmac.compare_digest(self._code.encode(), code.strip().encode("utf-8", "replace")):
                self._code = None
                return True
            self._failures += 1
            if self._failures >= self.max_attempts:
                log.warning("Too many wrong pairing codes; pairing window closed")
                self._code = None
            return False
