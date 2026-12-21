"""The PC's settings, managed from a phone (its Settings > This PC).

Only phones allowed to "Press and edit" may use it. Messages:
  {"t": "pc.get", "id": N}                                   -> {"t": "pc", "id": N, "info": {...}}
  {"t": "pc.set", "id": N, "op": "settings", "values": {..}}  -> {"t": "pc", "id": N, "info": {...}}
     op: settings | autostart (enabled) | firewall | phone (device, name / role) | unpair (device)
         | approval (edit, approve)
On a problem the answer has "error" (text for people) and the info as it is now.
"""
from __future__ import annotations

import asyncio
import logging
import socket
from typing import TYPE_CHECKING

from . import __version__
from .core.config_store import ConfigError
from .server import firewall
from .server.approvals import ROLE_TEXT
from .tray import autostart

if TYPE_CHECKING:
    from .app import DeskMatApp

log = logging.getLogger(__name__)

# The PC settings a phone may change.
PHONE_SETTINGS = ("lan_enabled", "adb_reverse", "phone_edit", "approve_phone_edits", "trackpad", "update_check")


class PcAdmin:
    def __init__(self, app: "DeskMatApp"):
        self.app = app

    async def info(self, device_id: str) -> dict:
        app, srv = self.app, self.app.server
        loop = asyncio.get_running_loop()
        settings = app.config.server_settings()
        online = set(srv.clients.values())
        fw = None
        if firewall.supported() and app.lan_enabled:
            fw = await loop.run_in_executor(None, firewall.status, srv.port)
        auto = {"supported": autostart.is_supported(), "enabled": False}
        if auto["supported"]:
            auto["enabled"] = await loop.run_in_executor(None, autostart.is_enabled)
        return {
            "name": socket.gethostname(), "version": __version__,
            "settings": {k: settings.get(k) for k in PHONE_SETTINGS},
            "autostart": auto, "firewall": fw,
            "usb": app.adb.status if app.adb else "off",
            "phones": [{"id": d["id"], "name": d.get("name", ""), "role": d.get("role", "full"),
                        "lastSeen": d.get("lastSeen", 0), "online": d["id"] in online, "me": d["id"] == device_id}
                       for d in app.devices.list()],
            "roles": ROLE_TEXT,
            "approvals": srv.pending_edits.list(),
        }

    async def handle(self, device_id: str, data: dict) -> dict:
        """Carries out one pc.set; returns the reply's extra fields (error, if any)."""
        app = self.app
        loop = asyncio.get_running_loop()
        op = data.get("op")
        try:
            if op == "settings":
                values = data.get("values")
                if not isinstance(values, dict) or not values or not set(values) <= set(PHONE_SETTINGS):
                    raise ConfigError("those settings can't be changed from a phone")
                await app.apply_settings(values)
                log.info("Phone '%s' changed PC settings: %s", app.devices.name_of(device_id),
                         ", ".join(f"{k}={v}" for k, v in values.items()))
            elif op == "autostart":
                await loop.run_in_executor(None, autostart.set_enabled, data.get("enabled") is True)
            elif op == "firewall":
                # Windows shows its permission prompt on the PC; someone has to click Yes there.
                await loop.run_in_executor(None, firewall.allow, app.server.port)
            elif op == "phone":
                target = str(data.get("device", ""))
                if "role" in data:
                    if target == device_id and data["role"] != "full":
                        raise ConfigError("a phone can't take its own editing rights away; do that from another phone or the PC")
                    await loop.run_in_executor(None, app.devices.set_role, target, str(data["role"]))
                if "name" in data:
                    await loop.run_in_executor(None, app.devices.rename, target, str(data["name"]))
            elif op == "unpair":
                target = str(data.get("device", ""))
                if target == device_id:
                    raise ConfigError("to unpair this phone, use Unpair this phone at the bottom of Settings")
                await loop.run_in_executor(None, app.unpair, target)
            elif op == "approval":
                await app.server.decide_edit(str(data.get("edit", "")), data.get("approve") is True)
            else:
                raise ConfigError(f"unknown request '{op}'")
            return {}
        except KeyError:
            return {"error": "That phone or edit is gone. Pull down to refresh."}
        except (ConfigError, ValueError, OSError, RuntimeError) as e:
            return {"error": str(e)}
