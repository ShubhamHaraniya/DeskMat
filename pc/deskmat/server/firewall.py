"""Windows Firewall rules that let phones on the same Wi-Fi reach DeskMat.

Windows blocks incoming connections to a new program until someone allows it, and a click on Cancel
in Windows' own prompt leaves a rule that blocks DeskMat for good. So DeskMat adds its own rules
(once, with the administrator prompt) that let in only devices on the local network:

  DeskMat-WiFi-<port>   TCP <port>   the deck connection
  DeskMat-Find          UDP 8767     phones finding this PC when its address changes
  DeskMat-App           the installed DeskMat.exe (replaces any rule that blocks it)
"""
from __future__ import annotations

import logging
import subprocess
import sys
import time

from .discovery import DISCOVERY_PORT as FIND_PORT

log = logging.getLogger(__name__)

_NO_WINDOW = 0x08000000      # CREATE_NO_WINDOW
_cache: dict[int, tuple[float, str]] = {}


def supported() -> bool:
    return sys.platform == "win32"


def _rule_name(port: int) -> str:
    return f"DeskMat-WiFi-{int(port)}"


def status(port: int, max_age: float = 60.0) -> str | None:
    """"ok" when the rule for this port is there, "missing" when not, None when unknown (not Windows)."""
    if not supported():
        return None
    now = time.monotonic()
    cached = _cache.get(port)
    if cached and now - cached[0] < max_age:
        return cached[1]
    try:
        r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={_rule_name(port)}"],
                           capture_output=True, timeout=10, creationflags=_NO_WINDOW)
        result = "ok" if r.returncode == 0 else "missing"
    except (OSError, subprocess.TimeoutExpired) as e:
        log.debug("Could not read the firewall rules: %s", e)
        return None
    _cache[port] = (now, result)
    return result


def peek(port: int) -> str | None:
    """The last known status, without asking Windows (for the window's frequent state polls)."""
    cached = _cache.get(port)
    return cached[1] if cached else None


def commands(port: int, exe: str | None) -> list[str]:
    """The netsh commands that add the rules (pure, for tests). [exe] = the installed DeskMat.exe."""
    base = "netsh advfirewall firewall"
    allow = "dir=in action=allow remoteip=localsubnet profile=any enable=yes"
    out = [
        f"{base} delete rule name={_rule_name(port)}",
        f"{base} add rule name={_rule_name(port)} {allow} protocol=TCP localport={int(port)}",
        f"{base} delete rule name=DeskMat-Find",
        f"{base} add rule name=DeskMat-Find {allow} protocol=UDP localport={FIND_PORT}",
    ]
    if exe:
        out += [
            f'{base} delete rule name=all dir=in program="{exe}"',    # also a "block" left by Cancel
            f'{base} add rule name=DeskMat-App {allow} program="{exe}"',
        ]
    return out


def allow(port: int) -> str | None:
    """Adds the rules; Windows asks for permission first. Returns the new status. Blocks until done."""
    if not supported():
        return None
    exe = sys.executable if getattr(sys, "frozen", False) else None
    line = " & ".join(commands(port, exe)).replace("'", "''")
    ps = f"Start-Process -FilePath cmd.exe -ArgumentList '/c {line}' -Verb RunAs -WindowStyle Hidden -Wait"
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
                           capture_output=True, timeout=180, creationflags=_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"Windows didn't run the firewall change ({e})") from e
    if r.returncode != 0:
        raise RuntimeError("The firewall wasn't changed. Click Yes when Windows asks for permission.")
    _cache.pop(port, None)
    return status(port)
