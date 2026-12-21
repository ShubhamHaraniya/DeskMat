"""Serves the companion window to this PC only.

Whoever can call this API can put scripts on the deck and run them, so:
  * it listens on 127.0.0.1 only, on its own port, never on the network;
  * every /api call needs a random key that is made at start-up. The tray passes it to the window
    in the URL's #fragment, which browsers never send anywhere, and the page returns it in a
    header. A web site you visit can't read the key, and can't set that header on our address;
  * requests whose Host isn't our own address are refused (stops DNS rebinding).
"""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import secrets
import socket
from pathlib import Path
from typing import TYPE_CHECKING

from aiohttp import web

from .. import __version__
from ..actions.registry import ActionError
from ..core.config_store import ConfigError, ConflictError
from ..core.icons import IconError
from ..core import recorder, streamdeck, templates
from ..core.paths import bundled_apk
from ..core.updates import UpdateError, installed_by_setup
from ..server.app_server import client_view
from ..actions.catalog import builtin_catalog
from ..server import firewall, usb
from ..server.approvals import ROLE_TEXT
from ..server.pairing_page import build_payload, qr_png_base64
from ..tray import autostart
from . import backup
from .window import open_in_os

if TYPE_CHECKING:
    from ..app import DeskMatApp

log = logging.getLogger(__name__)

WEB = Path(__file__).parent / "web"
DEFAULT_PORT = 8766
KEY_HEADER = "X-DeskMat-Key"
LOG_TAIL = 256 * 1024
# Windows can have wrong MIME types in its registry, so they are spelled out here.
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
         ".svg": "image/svg+xml", ".webp": "image/webp"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; "
       "img-src 'self' blob: data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class CompanionServer:
    def __init__(self, app: "DeskMatApp"):
        self.app = app
        self.key = secrets.token_urlsafe(32)
        self.port: int | None = None
        self._runner: web.AppRunner | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/#key={self.key}"

    async def start(self, port: int = DEFAULT_PORT) -> None:
        self._runner = web.AppRunner(self.build_app(), access_log=None)
        await self._runner.setup()
        for p in dict.fromkeys((port, 0)):      # taken? then any free port
            try:
                site = web.TCPSite(self._runner, "127.0.0.1", p, reuse_address=False)
                await site.start()
                break
            except OSError:
                if p == 0:
                    raise
        self.port = site._server.sockets[0].getsockname()[1]  # noqa: SLF001
        log.info("Companion window ready on 127.0.0.1:%d", self.port)

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()

    # ---- plumbing ------------------------------------------------------------------------------
    def build_app(self) -> web.Application:
        a = web.Application(middlewares=[self._guard], client_max_size=32 * 1024 * 1024)
        r = a.router
        r.add_get("/", self.page)
        r.add_get("/{name:[a-z_]+\\.(?:js|css|json|svg|webp)}", self.page)
        r.add_get("/e3d/{name:e3d_[a-f0-9_]+\\.webp}", self.emoji3d)
        r.add_get("/api/state", self.state)
        r.add_get("/api/config", self.config_get)
        r.add_put("/api/config", self.config_put)
        r.add_get("/api/vitals", self.vitals)
        r.add_post("/api/test", self.test)
        r.add_post("/api/ask", self.ask)
        r.add_get("/island.html", self.island_page)
        r.add_get("/api/island/events", self.island_events)
        r.add_post("/api/island/hello", self.island_hello)
        r.add_post("/api/island/ask", self.island_ask)
        r.add_post("/api/island/confirm", self.island_confirm)
        r.add_post("/api/island/mic", self.island_mic)
        r.add_post("/api/island/cancel", self.island_cancel)
        r.add_post("/api/island/stop", self.island_stop)
        r.add_get("/api/assistant", self.assistant_get)
        r.add_put("/api/assistant/settings", self.assistant_settings)
        r.add_put("/api/assistant/key", self.assistant_key)
        r.add_put("/api/assistant/routines", self.assistant_routine_put)
        r.add_delete("/api/assistant/routines/{name}", self.assistant_routine_delete)
        r.add_post("/api/assistant/timers/cancel", self.assistant_timers_cancel)
        r.add_post("/api/assistant/pull", self.assistant_pull)
        r.add_get("/api/ai", self.ai_status)
        r.add_post("/api/icons", self.icon_put)
        r.add_get("/api/icons/{name}", self.icon_get)
        r.add_post("/api/pair", self.pair)
        r.add_delete("/api/pair", self.pair_cancel)
        r.add_delete("/api/phones/{id}", self.unpair)
        r.add_post("/api/phone-app", self.phone_app)
        r.add_put("/api/settings", self.settings_put)
        r.add_post("/api/update/check", self.update_check)
        r.add_post("/api/update/install", self.update_install)
        r.add_put("/api/autostart", self.autostart_put)
        r.add_get("/api/log", self.log_get)
        r.add_post("/api/open", self.open)
        r.add_get("/api/plugins", self.plugins_get)
        r.add_post("/api/plugins/reload", self.plugins_reload)
        r.add_post("/api/plugins/new", self.plugins_new)
        r.add_put("/api/plugins/{id}", self.plugin_put)
        r.add_put("/api/phones/{id}", self.phone_put)
        r.add_get("/api/history", self.history_get)
        r.add_delete("/api/history", self.history_clear)
        r.add_get("/api/approvals", self.approvals_get)
        r.add_post("/api/approvals/{id}", self.approval_decide)
        r.add_get("/api/catalog", self.catalog_get)
        r.add_get("/api/audio-devices", self.audio_devices)
        r.add_get("/api/variables", self.variables_get)
        r.add_put("/api/variables/{name}", self.variable_put)
        r.add_delete("/api/variables/{name}", self.variable_delete)
        r.add_get("/api/templates", self.templates_get)
        r.add_get("/api/icon-packs", self.packs_get)
        r.add_post("/api/icon-packs", self.packs_add)
        r.add_delete("/api/icon-packs/{name}", self.packs_delete)
        r.add_get("/api/icons-unused", self.icons_unused)
        r.add_post("/api/icons-unused/remove", self.icons_remove_unused)
        r.add_post("/api/streamdeck", self.streamdeck_import)
        r.add_post("/api/record/start", self.record_start)
        r.add_post("/api/record/stop", self.record_stop)
        r.add_post("/api/adb/download", self.adb_download)
        r.add_post("/api/adb/wireless", self.adb_wireless)
        r.add_post("/api/firewall", self.firewall_allow)
        r.add_post("/api/stop-all", self.stop_all)
        r.add_get("/api/backup", self.backup_get)
        r.add_post("/api/backup/check", self.backup_check)
        r.add_post("/api/backup/restore", self.backup_restore)
        return a

    @web.middleware
    async def _guard(self, request: web.Request, handler):
        if request.host not in (f"127.0.0.1:{self.port}", f"localhost:{self.port}"):
            return web.json_response({"error": "wrong host"}, status=403)
        if request.path.startswith("/api/"):
            given = request.headers.get(KEY_HEADER, "")
            if not hmac.compare_digest(given.encode("utf-8", "replace"), self.key.encode()):
                return web.json_response({"error": "key"}, status=401)
        try:
            response = await handler(request)
        except ConflictError as e:
            response = web.json_response({"error": str(e), "code": "conflict"}, status=409)
        except (ActionError, ConfigError, IconError, UpdateError, streamdeck.ImportError_, RuntimeError) as e:
            response = web.json_response({"error": str(e)}, status=400)
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as e:
            log.warning("Bad companion request %s: %r", request.path, e)
            response = web.json_response({"error": "bad request"}, status=400)
        if getattr(response, "prepared", False):        # a stream (the island's events): already sent
            return response
        response.headers.update({
            "Cache-Control": "no-store", "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer", "Cross-Origin-Resource-Policy": "same-origin",
        })
        return response

    async def _work(self, fn, *args):
        """Disk and subprocess work goes to a thread; this loop also serves button presses."""
        return await asyncio.get_running_loop().run_in_executor(None, fn, *args)

    async def page(self, request: web.Request) -> web.Response:
        path = WEB / (request.match_info.get("name") or "index.html")   # the route allows no slashes or ".."
        if not path.is_file():
            raise web.HTTPNotFound()
        text = path.suffix != ".webp"
        return web.Response(body=await self._work(path.read_bytes), content_type=TYPES[path.suffix],
                            charset="utf-8" if text else None,
                            headers=None if text else {"Cache-Control": "max-age=86400"})

    async def emoji3d(self, request: web.Request) -> web.Response:
        """A 3D emoji (Microsoft Fluent Emoji, MIT) for the Springboard look."""
        path = WEB / "e3d" / request.match_info["name"]   # the route allows only e3d_<hex>.webp
        if not path.is_file():
            raise web.HTTPNotFound()
        return web.Response(body=await self._work(path.read_bytes), content_type="image/webp",
                            headers={"Cache-Control": "max-age=604800"})

    # ---- state -----------------------------------------------------------------------------------
    async def state(self, request: web.Request) -> web.Response:
        app, srv = self.app, self.app.server
        online = set(srv.clients.values())
        if not srv.clients:            # no phone keeps them current: measure for the preview
            try:
                srv.live.values = await srv.live.compute(app.config.get())
            except Exception:  # noqa: BLE001 - the preview can do without
                log.debug("live tiles for the preview failed", exc_info=True)
        return web.json_response({
            "version": __version__, "pc": socket.gethostname(), "port": srv.port,
            "dryRun": app.platform.name == "dry-run",
            "phones": [{**d, "online": d["id"] in online} for d in app.devices.list()],
            "usb": app.adb.status if app.adb else "off",
            "revision": app.config.revision, "tileStates": srv.states.snapshot(),
            "foreground": srv.foreground, "autoProfile": srv.auto_profile,
            "pairing": app.pairing.seconds_left(),
            "autostart": {"supported": autostart.is_supported(), "enabled": autostart.is_enabled()},
            "settings": app.config.server_settings(),
            "plugins": app.plugins.catalog(), "hotkeyErrors": dict(app.hotkeys.errors),
            "phoneApp": bundled_apk() is not None, "update": self._update_info(),
            "approvals": srv.pending_edits.list(), "roles": ROLE_TEXT, "title": srv.foreground_title,
            "tiles": srv.live.values,
            "adb": app.adb.adb if app.adb else usb.find_adb(app.config.server_settings().get("adb_path", "")),
            "discovery": app.discovery.running, "running": len(srv._running),   # noqa: SLF001
            "migrated": bool(app.migrated),
            "firewall": self._firewall(),
        })

    def _firewall(self) -> str | None:
        """Whether Windows lets phones in over Wi-Fi; checked in the background now and then."""
        app = self.app
        if not (firewall.supported() and app.lan_enabled):
            return None
        port = app.server.port
        task = getattr(self, "_fw_task", None)
        if task is None or task.done():
            self._fw_task = asyncio.get_running_loop().run_in_executor(None, firewall.status, port)
        return firewall.peek(port)

    async def firewall_allow(self, request: web.Request) -> web.Response:
        try:
            result = await self._work(firewall.allow, self.app.server.port)
        except RuntimeError as e:
            raise ConfigError(str(e)) from e
        log.info("Firewall rules for Wi-Fi: %s", result)
        return web.json_response({"firewall": result})

    def _update_info(self) -> dict | None:
        up = self.app.updater
        if not up.supported:
            return None
        u = up.available
        return {"canInstall": installed_by_setup(), "page": f"https://github.com/{up.repo}/releases",
                "available": {"version": u.version, "notes": u.notes} if u else None}

    async def update_check(self, request: web.Request) -> web.Response:
        await self._work(self.app.updater.check)
        return web.json_response(self._update_info())

    async def update_install(self, request: web.Request) -> web.Response:
        await self._work(self.app.install_update)
        return web.json_response({})

    async def phone_app(self, request: web.Request) -> web.Response:
        problem = await self._work(self.app.install_phone_app)
        if problem:
            raise ActionError(problem)
        return web.json_response({})

    async def vitals(self, request: web.Request) -> web.Response:
        values, metrics = await self._work(self.app.server.vitals.sampler.sample)
        return web.json_response({"values": values, "metrics": metrics})

    # ---- deck ------------------------------------------------------------------------------------
    async def config_get(self, request: web.Request) -> web.Response:
        cfg = self.app.config.get()
        return web.json_response({"revision": cfg["revision"], "config": client_view(cfg)})

    async def config_put(self, request: web.Request) -> web.Response:
        body = await request.json()
        saved = await self._work(self.app.config.save_from_client, body["config"], body.get("base"),
                                 body.get("force") is True)
        log.info("Deck saved from the companion window (revision %d)", saved["revision"])
        await self.app.server.broadcast_config()
        return web.json_response({"revision": saved["revision"]})

    async def test(self, request: web.Request) -> web.Response:
        """Runs an action from the editor, saved or not. "delay" leaves time to click another window."""
        body = await request.json()
        await asyncio.sleep(min(max(float(body.get("delay") or 0), 0), 10))
        r = await self.app.server.run_action({"id": str(body.get("tile") or "_test")}, body["action"])
        return web.json_response({"ok": r.ok, "ms": round(r.ms, 1), "error": r.error, "value": r.value},
                                 dumps=lambda o: json.dumps(o, default=str))

    async def ask(self, request: web.Request) -> web.Response:
        """The assistant, from the PC window: {"text"} or {"confirm": token, "yes": bool}."""
        body = await request.json()
        a = self.app.server.assistant
        if isinstance(body.get("confirm"), str):
            out = await a.confirm(body["confirm"], bool(body.get("yes")))
        else:
            out = await a.ask(str(body.get("text", "")), source="window")
        return web.json_response(out)

    # ---- the island (Ctrl+Space overlay) and the Assistant page -------------------------------------------
    async def island_events(self, request: web.Request) -> web.StreamResponse:
        """What the island should show, one JSON object per line, for as long as it's connected."""
        island = self.app.island
        resp = web.StreamResponse(headers={"Content-Type": "application/x-ndjson", "Cache-Control": "no-store",
                                           "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff"})
        await resp.prepare(request)
        q = island.subscribe()
        try:
            await resp.write(b'{"t":"hello"}\n')
            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), 15)
                except TimeoutError:
                    ev = {"t": "ping"}
                await resp.write((json.dumps(ev, default=str) + "\n").encode())
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        finally:
            island.unsubscribe(q)
        return resp

    async def island_page(self, request: web.Request) -> web.Response:
        body = await self._work((WEB / "island.html").read_bytes)
        return web.Response(body=body, content_type="text/html", charset="utf-8")

    async def island_hello(self, request: web.Request) -> web.Response:
        body = await request.json()
        hwnd = body.get("hwnd")
        self.app.island.island_hwnd = int(hwnd) if isinstance(hwnd, int) and hwnd > 0 else None
        s = self.app.island.settings.data
        return web.json_response({"hotkey": s["hotkey"], "sounds": s["sounds"]})

    async def island_ask(self, request: web.Request) -> web.Response:
        body = await request.json()
        return web.json_response(await self.app.island.ask(str(body.get("text", ""))[:500], "island"))

    async def island_confirm(self, request: web.Request) -> web.Response:
        body = await request.json()
        return web.json_response(await self.app.island.confirm(str(body.get("token", "")), bool(body.get("yes"))))

    async def island_mic(self, request: web.Request) -> web.Response:
        await self._work(self.app.island.mic)
        return web.json_response({})

    async def island_stop(self, request: web.Request) -> web.Response:
        await self._work(self.app.island.send_now)
        return web.json_response({})

    async def island_cancel(self, request: web.Request) -> web.Response:
        await self._work(self.app.island.cancel)
        return web.json_response({})

    async def assistant_get(self, request: web.Request) -> web.Response:
        return web.json_response(await self.app.island.state(), dumps=lambda o: json.dumps(o, default=str))

    async def assistant_settings(self, request: web.Request) -> web.Response:
        body = await request.json()
        island = self.app.island
        new = await self._work(island.settings.update, body if isinstance(body, dict) else {})
        await self._work(island.restart)
        return web.json_response(new)

    async def assistant_key(self, request: web.Request) -> web.Response:
        body = await request.json()
        island = self.app.island
        await self._work(island.settings.set_key, str(body.get("key", ""))[:400])
        await self._work(island.restart)
        return web.json_response(island.settings.get())

    async def assistant_routine_put(self, request: web.Request) -> web.Response:
        body = await request.json()
        name, cmd = str(body.get("name", "")).strip(), str(body.get("command", "")).strip()
        if not name or not cmd:
            raise ValueError("a routine needs a name and a command")
        old = str(body.get("old", "")).strip()
        if old and old.lower() != name.lower():
            self.app.island.assistant.routines.remove(old)
        self.app.island.assistant.routines.put(name, cmd)
        return web.json_response(self.app.island.assistant.routines.list())

    async def assistant_routine_delete(self, request: web.Request) -> web.Response:
        self.app.island.assistant.routines.remove(request.match_info["name"])
        return web.json_response(self.app.island.assistant.routines.list())

    async def assistant_timers_cancel(self, request: web.Request) -> web.Response:
        body = await request.json()
        for t in self.app.island.assistant.timers.cancel(body.get("id") or None):
            self.app.island.push({"t": "timer_cancel", "id": t["id"]})
        return web.json_response(self.app.island.assistant.timers.list())

    async def assistant_pull(self, request: web.Request) -> web.StreamResponse:
        """Installs a vision model in Ollama: {"model"}; streams its progress, one JSON object per line."""
        from ..assistant.llm import AiUnavailable
        from ..assistant.vision import CHOICES, LocalVision
        body = await request.json()
        model = str(body.get("model", "")).strip()
        if model not in {m for m, _ in CHOICES}:
            raise ValueError("unknown model")
        resp = web.StreamResponse(headers={"Content-Type": "application/x-ndjson", "Cache-Control": "no-store",
                                           "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff"})
        await resp.prepare(request)
        local = LocalVision()
        try:
            async for p in local.pull(model):
                await resp.write((json.dumps({k: p.get(k) for k in ("status", "completed", "total")}) + "\n").encode())
            await resp.write(b'{"status":"done"}\n')
            eyes = self.app.island.assistant.eyes
            if eyes is not None:
                eyes.forget()
                if eyes.local:
                    eyes.local._picked = None
        except (AiUnavailable, OSError) as e:
            await resp.write((json.dumps({"status": "error", "error": str(e)}) + "\n").encode())
        except (ConnectionResetError, asyncio.CancelledError):
            pass
        return resp

    async def ai_status(self, request: web.Request) -> web.Response:
        return web.json_response(await self.app.server.assistant.ai.status())

    async def icon_put(self, request: web.Request) -> web.Response:
        name = await self._work(self.app.server.icons.put, await request.read())
        return web.json_response({"icon": f"img:{name}"})

    async def icon_get(self, request: web.Request) -> web.Response:
        raw = await self._work(self.app.server.icons.get, request.match_info["name"])
        return web.Response(body=raw, content_type="image/png")

    # ---- phones ------------------------------------------------------------------------------------
    async def pair(self, request: web.Request) -> web.Response:
        app = self.app
        code = app.pairing.start()
        payload = build_payload(app.server.port, code, app.fingerprint, app.lan_enabled)
        png = await self._work(qr_png_base64, json.dumps(payload, separators=(",", ":")))
        log.info("Pairing started from the companion window")
        return web.json_response({"code": code, "qr": png, "seconds": app.pairing.ttl, "hosts": payload["hosts"],
                                  "port": payload["port"], "fingerprint": app.fingerprint})

    async def pair_cancel(self, request: web.Request) -> web.Response:
        self.app.pairing.cancel()
        return web.json_response({})

    async def unpair(self, request: web.Request) -> web.Response:
        await self._work(self.app.unpair, request.match_info["id"])
        return web.json_response({})

    # ---- settings ------------------------------------------------------------------------------------
    async def settings_put(self, request: web.Request) -> web.Response:
        return web.json_response(await self.app.apply_settings(await request.json()))

    async def autostart_put(self, request: web.Request) -> web.Response:
        try:
            autostart.set_enabled((await request.json())["enabled"] is True)
        except (OSError, RuntimeError) as e:
            raise ConfigError(f"could not change autostart: {e}") from e
        return web.json_response({"enabled": autostart.is_enabled()})

    async def open(self, request: web.Request) -> web.Response:
        paths = self.app.paths
        targets = {"data": paths.root, "config": paths.config, "log": paths.logs / "deskmat.log",
                   "plugins": paths.plugins}
        await self._work(open_in_os, str(targets[(await request.json())["what"]]))
        return web.json_response({})

    async def log_get(self, request: web.Request) -> web.Response:
        """New log text since byte position `pos` (the last part of the file without one)."""
        pos = request.query.get("pos", "")
        text, end, restarted = await self._work(self._read_log, int(pos) if pos.isdigit() else None)
        return web.json_response({"text": text, "pos": end, "restarted": restarted})

    def _read_log(self, pos: int | None) -> tuple[str, int, bool]:
        try:
            with open(self.app.paths.logs / "deskmat.log", "rb") as f:
                size = f.seek(0, 2)
                restarted = pos is None or pos > size      # the log was rotated
                if restarted:
                    pos = max(0, size - LOG_TAIL)
                f.seek(pos)
                data = f.read(LOG_TAIL)
        except FileNotFoundError:
            return "", 0, True
        if restarted and pos > 0:                           # don't start in the middle of a line
            cut = data.find(b"\n") + 1
            data, pos = data[cut:], pos + cut
        end = data.rfind(b"\n") + 1                         # leave a half-written line for next time
        return data[:end].decode("utf-8", "replace"), pos + end, restarted

    # ---- plugins -------------------------------------------------------------------------------------
    async def plugins_get(self, request: web.Request) -> web.Response:
        return web.json_response({"plugins": self.app.plugins.infos(), "folder": str(self.app.paths.plugins)})

    async def plugins_reload(self, request: web.Request) -> web.Response:
        await self._work(self.app.plugins.reload)
        return await self.plugins_get(request)

    async def plugins_new(self, request: web.Request) -> web.Response:
        path = await self._work(self.app.plugins.create_from_template)
        log.info("Created plugin file %s", path)
        return await self.plugins_get(request)

    async def plugin_put(self, request: web.Request) -> web.Response:
        body, pid = await request.json(), request.match_info["id"]
        if "enabled" in body:
            await self._work(self.app.plugins.set_enabled, pid, body["enabled"] is True)
        if "settings" in body:
            await self._work(self.app.plugins.save_settings, pid, body["settings"])
        return await self.plugins_get(request)

    # ---- backup --------------------------------------------------------------------------------------
    async def backup_get(self, request: web.Request) -> web.Response:
        data = await self._work(backup.make_backup, self.app.config, self.app.server.icons)
        return web.Response(body=data, content_type="application/zip")

    async def backup_check(self, request: web.Request) -> web.Response:
        cfg, icons = await self._work(backup.read_backup, await request.read())
        return web.json_response(backup.describe(cfg, icons))

    async def backup_restore(self, request: web.Request) -> web.Response:
        mode = request.query.get("mode", "add")
        if mode not in ("add", "replace"):
            raise ConfigError("mode must be add or replace")
        saved = await self._work(backup.restore, self.app.config, self.app.server.icons, await request.read(), mode)
        log.info("Backup restored (%s), now at revision %d", mode, saved["revision"])
        await self.app.server.broadcast_config()
        return web.json_response({"revision": saved["revision"]})

    # ---- 1.1: phones, history, approvals -------------------------------------------------------------
    async def phone_put(self, request: web.Request) -> web.Response:
        body, pid = await request.json(), request.match_info["id"]
        if "role" in body:
            await self._work(self.app.devices.set_role, pid, str(body["role"]))
        if "name" in body:
            await self._work(self.app.devices.rename, pid, body["name"])
        return web.json_response({})

    async def history_get(self, request: web.Request) -> web.Response:
        return web.json_response({"items": self.app.server.history.list()})

    async def history_clear(self, request: web.Request) -> web.Response:
        await self._work(self.app.server.history.clear)
        return web.json_response({})

    async def approvals_get(self, request: web.Request) -> web.Response:
        return web.json_response({"items": self.app.server.pending_edits.list()})

    async def approval_decide(self, request: web.Request) -> web.Response:
        body = await request.json()
        try:
            saved = await self.app.server.decide_edit(request.match_info["id"], body.get("approve") is True)
        except KeyError as e:
            raise ConfigError("that edit is no longer waiting (the phone sent a newer one, or it was decided)") from e
        return web.json_response({"revision": saved.get("revision")})

    async def stop_all(self, request: web.Request) -> web.Response:
        return web.json_response({"stopped": self.app.server.stop_all()})

    # ---- 1.1: editor helpers --------------------------------------------------------------------------
    async def catalog_get(self, request: web.Request) -> web.Response:
        return web.json_response({"actions": builtin_catalog(), "statuses": self.app.plugins.status_catalog()})

    async def audio_devices(self, request: web.Request) -> web.Response:
        kind = request.query.get("kind", "output")
        if kind not in ("output", "input"):
            raise ConfigError("kind must be output or input")
        try:
            devices = await self.app.runner.call(self.app.platform.audio_devices, kind)
        except Exception as e:  # noqa: BLE001 - shown in the editor as "no list"
            return web.json_response({"devices": [], "error": str(e)})
        return web.json_response({"devices": devices})

    async def variables_get(self, request: web.Request) -> web.Response:
        return web.json_response({"variables": self.app.variables.snapshot()})

    async def variable_put(self, request: web.Request) -> web.Response:
        try:
            await self._work(self.app.variables.set, request.match_info["name"], (await request.json()).get("value"))
        except ValueError as e:
            raise ConfigError(str(e)) from e
        return web.json_response({})

    async def variable_delete(self, request: web.Request) -> web.Response:
        await self._work(self.app.variables.delete, request.match_info["name"])
        return web.json_response({})

    async def templates_get(self, request: web.Request) -> web.Response:
        return web.json_response({"templates": templates.templates()})

    async def packs_get(self, request: web.Request) -> web.Response:
        return web.json_response({"packs": self.app.icon_packs.list()})

    async def packs_add(self, request: web.Request) -> web.Response:
        name = request.query.get("name", "Icon pack")
        result = await self._work(self.app.icon_packs.add, name, await request.read())
        log.info("Icon pack '%s' imported (%d pictures)", result["name"], result["added"])
        return web.json_response(result)

    async def packs_delete(self, request: web.Request) -> web.Response:
        await self._work(self.app.icon_packs.remove, request.match_info["name"])
        return web.json_response({})

    def _unused(self) -> list[str]:
        return self.app.icons.unused(self.app.config.get(), self.app.icon_packs.all_names())

    async def icons_unused(self, request: web.Request) -> web.Response:
        return web.json_response({"count": len(await self._work(self._unused))})

    async def icons_remove_unused(self, request: web.Request) -> web.Response:
        n = await self._work(lambda: self.app.icons.remove(self._unused()))
        log.info("Deleted %d unused pictures", n)
        return web.json_response({"removed": n})

    async def streamdeck_import(self, request: web.Request) -> web.Response:
        data = await request.read()

        def work():
            prof = streamdeck.read_profile(data, self.app.icons)
            stats = prof.pop("_stats")
            cur = {k: v for k, v in self.app.config.get().items() if k != "server"}
            merged = backup.merge_profiles(cur, [prof])
            saved = self.app.config.save_from_client(merged, None, force=True)
            return stats, saved
        stats, saved = await self._work(work)
        log.info("Stream Deck profile imported: %s", stats)
        await self.app.server.broadcast_config()
        return web.json_response({**stats, "revision": saved["revision"]})

    async def record_start(self, request: web.Request) -> web.Response:
        await self.app.runner.call(self.app.platform.record_start)
        log.info("Recording a macro (keys are read until you press Stop, at most 60 s)")
        return web.json_response({})

    async def record_stop(self, request: web.Request) -> web.Response:
        events = await self.app.runner.call(self.app.platform.record_stop)
        steps = recorder.to_steps(events)
        log.info("Macro recorded: %d steps", len(steps))
        return web.json_response({"steps": steps})

    # ---- 1.1: USB and wireless setup ------------------------------------------------------------------
    async def adb_download(self, request: web.Request) -> web.Response:
        path = await self._work(usb.download_platform_tools, self.app.paths.tools)
        log.info("Android platform-tools downloaded to %s", path)
        if self.app.adb:
            self.app.adb.adb = None             # found again on the next check, a few seconds from now
        return web.json_response({"adb": path})

    async def adb_wireless(self, request: web.Request) -> web.Response:
        body = await request.json()
        adb = self.app.adb.adb if self.app.adb else usb.find_adb(self.app.config.server_settings().get("adb_path", ""))
        out = await self._work(usb.wireless, adb, str(body.get("op", "")), str(body.get("address", "")),
                               str(body.get("code", "")))
        return web.json_response({"result": out})
