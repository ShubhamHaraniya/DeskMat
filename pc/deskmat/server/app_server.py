"""HTTPS + WebSocket server (one aiohttp app, TLS on one port).

REST
  GET  /api/info                     -> {"app","version","protocol","name","pairing"}
  POST /api/pair {code,deviceId,deviceName} -> {"token","name"}     (only while pairing is open)
WebSocket /ws  (see docs/protocol.md)
  first message must be {"t":"hello","v":1,"device":..,"token":..,"have":<revision or 0>}
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import base64
import binascii
import json
import logging
import re
import socket
import ssl
import sys
import threading
import time
from typing import Callable

from aiohttp import WSMsgType, web

from .. import PROTOCOL_VERSION, __version__
from ..actions import ActionRunner
from ..core.config_store import ConfigError, ConfigStore, ConflictError, checked
from ..core.icons import IconError, IconStore
from ..vitals import VitalsHub
from .approvals import PendingEdits, ROLE_TEXT, new_runnables, risky_in
from .auth import DeviceStore, PairingManager
from .history import History
from .live import TileStates, profile_for_app, toggle_tiles
from .live_tiles import SLIDER_CONTROLS, LiveTiles
from .remote_input import InputPipe, parse as parse_input
from .control import PcControl

log = logging.getLogger(__name__)

CLOSE_BAD_HELLO = 4000      # no hello, or not a hello: the phone simply tries again
CLOSE_UNAUTHORIZED = 4001   # wrong token: the phone must pair again
CLOSE_BAD_VERSION = 4002
CLOSE_REVOKED = 4003

_DEVICE_ID = re.compile(r"^[A-Za-z0-9_\-]{8,64}\Z")
MAX_PENDING = 16            # connections that haven't proved who they are yet
MAX_PENDING_PER_IP = 4      # ... from one address, so one device can't keep the real phone out
STOP_AFTER = 0.3            # a press running longer than this is stopped by pressing the tile again
MAX_CLIPBOARD = 100_000

# Windows shell processes: focusing them doesn't change the automatic profile.
SHELL_APPS = {"explorer.exe", "shellexperiencehost.exe", "searchhost.exe", "searchapp.exe",
              "startmenuexperiencehost.exe", "lockapp.exe", "pythonw.exe", "deskmat.exe"}


def client_view(cfg: dict) -> dict:
    """What the phone needs: everything except PC-only server settings."""
    return {k: v for k, v in cfg.items() if k != "server"}


class DeckServer:
    def __init__(
        self,
        config: ConfigStore,
        devices: DeviceStore,
        pairing: PairingManager,
        runner: ActionRunner,
        ssl_context: ssl.SSLContext | None,
        on_paired: Callable[[str], None] | None = None,
        watch_interval: float = 1.0,
        icons: IconStore | None = None,
        vitals: VitalsHub | None = None,
        states: TileStates | None = None,
        live_interval: float = 1.0,
        plugins=None,
        history: History | None = None,
        hosts: Callable[[], list[str]] | None = None,
        catalog: Callable[[], list[dict]] | None = None,
    ):
        self.plugins = plugins               # PluginManager, or None
        self._pending = 0
        self._pending_by_ip: dict[str, int] = {}
        self._wants_actions: set = set()     # phones that asked for the list of extra actions
        self.icons = icons
        self.states = states or TileStates(None)
        self.live_interval = live_interval
        self.auto_profile: str | None = None
        self.foreground: str | None = None
        self.foreground_title = ""
        self._live_task: asyncio.Task | None = None
        self._tiles_task: asyncio.Task | None = None
        self.vitals = vitals
        if vitals is not None:
            vitals.bind(lambda ws, msg: ws.send_json(msg))
        self.config = config
        self.devices = devices
        self.pairing = pairing
        self.runner = runner
        self.ssl_context = ssl_context
        self.on_paired = on_paired
        self.on_pending: Callable[[dict], None] | None = None     # an edit waits for approval (tray note)
        self.watch_interval = watch_interval
        self.clients: dict[web.WebSocketResponse, str] = {}
        self.loop: asyncio.AbstractEventLoop | None = None
        self._runner: web.AppRunner | None = None
        self._site: web.TCPSite | None = None
        self._watch_task: asyncio.Task | None = None
        self.port: int | None = None
        from ..assistant import Assistant
        self.assistant = Assistant(self._assistant_run, self._assistant_info, self._assistant_buttons)
        # clicking and typing inside apps by voice: from the PC, or a phone that may do everything
        self.assistant.may_drive = lambda who: not who or self.devices.role_of(who) == "full"
        self.history = history or History(None)
        self.pending_edits = PendingEdits()
        self.hosts = hosts or (lambda: ["127.0.0.1"])
        self.catalog = catalog
        self.live = LiveTiles(runner, icons, runner.variables, plugins)
        self._toggle_locks: dict[str, asyncio.Lock] = {}
        self._running: dict[str, tuple[threading.Event, float]] = {}   # tile id -> (cancel, started)
        self._slides: dict[str, int] = {}                              # tile id -> newest wanted value
        self.admin = None                                              # PcAdmin, set by the app
        self.control = PcControl(self)                                 # Control Center on the phone
        # The phone as trackpad and keyboard, on a thread of its own so nothing else can hold it up.
        self._input_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="input", initializer=runner.platform.thread_init)

        async def _input_call(fn, *args):
            return await asyncio.get_running_loop().run_in_executor(self._input_pool, fn, *args)
        self.input = InputPipe(runner.platform, _input_call)
        self._input_seen: set[str] = set()
        self._input_refused: set[str] = set()                          # phones told once why it doesn't work
        self._tasks: set[asyncio.Task] = set()
        self._sliding: set[str] = set()

    # ---- lifecycle -----------------------------------------------------------
    def build_app(self) -> web.Application:
        app = web.Application(client_max_size=64 * 1024)
        app.router.add_get("/api/info", self.handle_info)
        app.router.add_post("/api/pair", self.handle_pair)
        app.router.add_get("/ws", self.handle_ws)
        return app

    async def start(self, host: str, port: int) -> None:
        self.loop = asyncio.get_running_loop()
        self._runner = web.AppRunner(self.build_app(), access_log=None)
        await self._runner.setup()
        await self._listen(host, port)
        self._watch_task = asyncio.create_task(self._watch_config())
        self._live_task = asyncio.create_task(self._watch_live())
        self._tiles_task = asyncio.create_task(self._watch_tiles())
        if self.vitals:
            self.vitals.warm_up()

    async def _listen(self, host: str, port: int) -> None:
        # On Windows "reuse address" would let a second DeskMat share the port silently
        # instead of failing with a clear "already running" message.
        site = web.TCPSite(self._runner, host, port, ssl_context=self.ssl_context,
                           reuse_address=sys.platform != "win32")
        await site.start()
        self._site = site
        sockets = site._server.sockets if site._server else []  # noqa: SLF001
        self.port = sockets[0].getsockname()[1] if sockets else port
        log.info("Listening on %s://%s:%d", "https" if self.ssl_context else "http", host, self.port)

    async def rebind(self, host: str, port: int) -> None:
        """Moves to another address or port while running. Phones reconnect by themselves.
        Raises OSError when the new address can't be used; nothing is listening then."""
        if self._site:
            await self._site.stop()
            self._site = None
        for ws in list(self.clients):
            await ws.close(code=1001, message=b"server moved")
        await self._listen(host, port)

    async def stop(self) -> None:
        for t in (self._watch_task, self._live_task, self._tiles_task):
            if t:
                t.cancel()
        self.stop_all()
        if self.vitals:
            await self.vitals.stop()
        for ws in list(self.clients):
            await ws.close(code=1001, message=b"server stopping")
        if self._runner:
            await self._runner.cleanup()

    # ---- REST ------------------------------------------------------------------
    async def handle_info(self, request: web.Request) -> web.Response:
        return web.json_response({
            "app": "deskmat",
            "version": __version__,
            "protocol": PROTOCOL_VERSION,
            "name": socket.gethostname(),
            "pairing": self.pairing.is_open(),
        })

    async def handle_pair(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except (ValueError, RecursionError):
            body = None
        if not isinstance(body, dict):
            return web.json_response({"error": "bad_request"}, status=400)
        device_id = str(body.get("deviceId", ""))
        # Printable characters only: the name ends up in the log and in menus.
        name = "".join(c for c in str(body.get("deviceName", "")) if c.isprintable()).strip()[:64] or "Android phone"
        if not _DEVICE_ID.match(device_id):
            return web.json_response({"error": "bad_device_id"}, status=400)
        if not self.pairing.is_open():
            return web.json_response({"error": "pairing_closed"}, status=403)
        if not self.pairing.attempt(str(body.get("code", ""))):
            await asyncio.sleep(0.5)  # slows down guessing
            return web.json_response({"error": "wrong_code"}, status=403)
        token = self.devices.add(device_id, name)
        if self.on_paired:
            self.on_paired(name)
        return web.json_response({"token": token, "name": socket.gethostname()})

    # ---- WebSocket ---------------------------------------------------------------
    async def handle_ws(self, request: web.Request) -> web.WebSocketResponse:
        ip = request.remote or "?"
        if self._pending >= MAX_PENDING or self._pending_by_ip.get(ip, 0) >= MAX_PENDING_PER_IP:
            raise web.HTTPServiceUnavailable()
        # 8 MB: room for a 4 MB image upload in base64 (icon.put); normal messages are tiny.
        ws = web.WebSocketResponse(heartbeat=20, max_msg_size=8 * 1024 * 1024, compress=False)
        self._pending += 1
        self._pending_by_ip[ip] = self._pending_by_ip.get(ip, 0) + 1
        try:
            await ws.prepare(request)
            device_id = await self._authenticate(ws)
        finally:
            self._pending -= 1
            self._pending_by_ip[ip] -= 1
            if not self._pending_by_ip[ip]:
                del self._pending_by_ip[ip]
        if device_id is None:
            return ws

        self.clients[ws] = device_id
        name = self.devices.name_of(device_id)
        log.info("Device '%s' connected (%d online)", name, len(self.clients))
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    data = json.loads(msg.data)
                except (ValueError, RecursionError):
                    data = None
                if not isinstance(data, dict):
                    await ws.send_json({"t": "error", "code": "bad_json"})
                    continue
                try:
                    await self._dispatch(ws, device_id, data)
                except ConnectionResetError:
                    break
                except Exception:  # one odd message must not cut the phone off
                    log.exception("Could not handle a '%.40s' message", data.get("t"))
                    await ws.send_json({"t": "error", "code": "bad_message"})
        finally:
            self.clients.pop(ws, None)
            self._wants_actions.discard(ws)
            if self.vitals:
                self.vitals.unsubscribe(ws)
            log.info("Device '%s' disconnected", name)
        return ws

    async def _authenticate(self, ws: web.WebSocketResponse) -> str | None:
        try:
            msg = await ws.receive(timeout=5)
            hello = json.loads(msg.data) if msg.type == WSMsgType.TEXT else {}
        except (asyncio.TimeoutError, ValueError, TypeError, RecursionError):
            hello = {}
        if not isinstance(hello, dict) or hello.get("t") != "hello":
            # Not a reason to pair again (a slow network can delay the hello): 4000, not 4001.
            await ws.close(code=CLOSE_BAD_HELLO, message=b"expected hello")
            return None
        if hello.get("v") != PROTOCOL_VERSION:
            await ws.send_json({"t": "error", "code": "protocol_version", "server": PROTOCOL_VERSION})
            await ws.close(code=CLOSE_BAD_VERSION, message=b"protocol version mismatch")
            return None
        device_id = str(hello.get("device", ""))
        if not self.devices.verify(device_id, hello.get("token")):
            await ws.send_json({"t": "error", "code": "unauthorized"})
            await ws.close(code=CLOSE_UNAUTHORIZED, message=b"unauthorized")
            return None
        self.devices.touch(device_id)
        rev = self.config.revision
        same = hello.get("have") == rev
        await ws.send_json({
            "t": "welcome", "v": PROTOCOL_VERSION, "server": socket.gethostname(),
            "version": __version__, "revision": rev, "configSame": same,
            "hosts": self.hosts(), "role": self.devices.role_of(device_id),
        })
        if not same:
            await self._send_config(ws)
        await ws.send_json(self._state_msg())
        await ws.send_json(self._profile_msg())
        if self.live.values:
            await ws.send_json(self._tiles_msg())
        return device_id

    # ---- toggle states, automatic profiles, live tiles ---------------------------------------
    def _state_msg(self) -> dict:
        return {"t": "state", "tiles": self.states.snapshot()}

    def _profile_msg(self) -> dict:
        return {"t": "profile", "id": self.auto_profile, "app": self.foreground}

    def _tiles_msg(self) -> dict:
        return {"t": "tiles", "tiles": self.live.values}

    async def _broadcast(self, msg: dict) -> None:
        for ws in list(self.clients):
            try:
                await ws.send_json(msg)
            except (ConnectionResetError, RuntimeError):
                pass

    async def _toggle(self, tile: dict, action: dict, device_id: str, data: dict | None = None):
        """Runs a toggle: 'off' if it is on, else 'on'. With 'sense', the real state is read
        from the PC (e.g. whether the speakers are muted), so the tile is right even when
        the change was made elsewhere. One press at a time per tile, so quick taps can't race."""
        from ..actions.advanced import toggle_branch
        from ..actions.registry import ActionError, ActionResult

        tid, sense = tile["id"], action.get("sense")
        lock = self._toggle_locks.setdefault(tid, asyncio.Lock())
        async with lock:
            known = self.config.find_tile(tid) is not None     # the PC window's Test on an unsaved tile
            current = self.states.get(tid)
            if sense:
                real = await self.runner.call(self.runner.platform.sensed, sense)
                if real is not None:
                    current = real
            try:
                branch = toggle_branch(action, current)
            except ActionError as e:
                return ActionResult(False, 0.0, error=str(e))
            result = await self.runner.run(branch, device=device_id, data=data, tile=tid)
            if result.ok:
                new = not current
                if sense:
                    real = await self.runner.call(self.runner.platform.sensed, sense)
                    if real is not None:
                        new = real
                if known and self.states.set(tid, new):
                    await self._broadcast(self._state_msg())
                result.value = {"on": new}
            return result

    async def _watch_live(self) -> None:
        """While a phone is connected: follow the app in front (automatic profiles) and the real
        state of sensed toggles (mute changed with the keyboard shows up on the phone)."""
        tick = 0
        while True:
            await asyncio.sleep(self.live_interval)
            if not self.clients:
                continue
            tick += 1
            try:
                cfg = self.config.get()
                exe, title = await self.runner.call(self.runner.platform.foreground_window)
                # The desktop, taskbar and Start menu don't count: clicking them briefly
                # shouldn't flip the deck away from the app you were using.
                if exe and exe not in SHELL_APPS:
                    self.foreground, self.foreground_title = exe, title
                    prof = profile_for_app(cfg, exe, title)
                    if prof != self.auto_profile:
                        log.info("Foreground app %s -> profile %s", exe, prof or "(phone's own choice)")
                        self.auto_profile = prof
                        await self._broadcast(self._profile_msg())
                if tick % 2 == 0:
                    toggles = toggle_tiles(cfg)
                    self.states.prune(set(toggles))
                    senses = {a.get("sense") for a in toggles.values() if a.get("sense")}
                    changed = False
                    for sense in senses:
                        real = await self.runner.call(self.runner.platform.sensed, sense)
                        if real is None:
                            continue
                        for tid, a in toggles.items():
                            if a.get("sense") == sense and self.states.set(tid, real):
                                changed = True
                    if changed:
                        await self._broadcast(self._state_msg())
            except Exception:  # keep watching whatever happens
                log.exception("live watch failed")

    async def _watch_tiles(self) -> None:
        """Live tiles (song, variables, scripts, plugins, slider positions), on their own task so a
        slow script never delays automatic profiles."""
        while True:
            await asyncio.sleep(self.live_interval)
            if not self.clients:
                continue
            try:
                await self.refresh_tiles()
            except Exception:  # keep going whatever happens
                log.exception("live tiles failed")

    async def refresh_tiles(self) -> None:
        values = await self.live.compute(self.config.get())
        if self.live.changed(values):
            await self._broadcast(self._tiles_msg())

    async def _send_config(self, ws: web.WebSocketResponse) -> None:
        cfg = self.config.get()
        await ws.send_json({"t": "config", "revision": cfg["revision"], "config": client_view(cfg)})

    async def _dispatch(self, ws: web.WebSocketResponse, device_id: str, data: dict) -> None:
        t = data.get("t")
        if t == "ping":
            await ws.send_json({"t": "pong", "ts": data.get("ts")})
        elif t == "config.get":
            await self._send_config(ws)
        elif t == "press":
            # Each press runs on its own: a long macro must not hold up the next button (or the press
            # that stops it).
            self._spawn(self._press(ws, device_id, data))
        elif t == "slide":
            self._spawn(self._slide(ws, device_id, data))
        elif t in ("pointer", "keys"):
            await self._remote_input(ws, device_id, data)
        elif t in ("pc.get", "pc.set"):
            await self._pc_admin(ws, device_id, data)
        elif t == "ask":
            self._spawn(self._ask(ws, device_id, data))
        elif t in ("ctl.get", "ctl.do"):
            self._spawn(self._control(ws, device_id, data))
        elif t == "actions.get":
            self._wants_actions.add(ws)
            await ws.send_json(self._actions_msg())
        elif t == "config.put":
            await self._config_put(ws, device_id, data)
        elif t == "icon.put":
            await self._icon_put(ws, device_id, data)
        elif t == "icon.get":
            await self._icon_get(ws, data)
        elif t == "vitals.sub":
            if self.vitals is None:
                await ws.send_json({"t": "error", "code": "unsupported", "type": t})
            elif data.get("on", True):
                await self.vitals.subscribe(ws)
            else:
                self.vitals.unsubscribe(ws)
        elif t == "client.error":
            log.warning("Phone '%s' reports a problem with the %.20s: %.300s", self.devices.name_of(device_id),
                        str(data.get("what", "")), str(data.get("error", "")))
        elif t == "unpair":
            log.info("Phone '%s' unpaired itself", self.devices.name_of(device_id))
            self.devices.remove(device_id)
            await ws.close(code=1000, message=b"unpaired")
        else:
            await ws.send_json({"t": "error", "code": "unknown_type", "type": t})

    # ---- the assistant --------------------------------------------------------------------------
    async def _ask(self, ws: web.WebSocketResponse, device_id: str, data: dict) -> None:
        req_id = data.get("id")
        if self.devices.role_of(device_id) == "view":
            await ws.send_json({"t": "ask", "id": req_id, "ok": False,
                                "say": "This phone may only look (see Phones on the PC)"})
            return
        if isinstance(data.get("confirm"), str):
            out = await self.assistant.confirm(data["confirm"], bool(data.get("yes")), device_id)
        else:
            out = await self.assistant.ask(str(data.get("text", "")), device_id, source="phone")
        log.info("Assistant (%s, %s): %.80s -> %.120s", self.devices.name_of(device_id), out.get("by", "-"),
                 str(data.get("text", "") or "confirm"), out.get("say", ""))
        await ws.send_json({"t": "ask", "id": req_id, **out})

    async def _assistant_run(self, action: dict, who: str = "") -> tuple[bool, str | None]:
        if who:
            refusal = self._refusal(who, action)
            if refusal:
                return False, refusal
        result = await self.run_action({"id": "_assistant", "label": "Assistant"}, action, who)
        self.history.add(self.devices.name_of(who) if who else "PC window", "_assistant", "Assistant", "ask",
                         str(action.get("type", "?")), result.ok, result.ms, result.error)
        return result.ok, result.error

    def _assistant_buttons(self) -> list[dict]:
        cfg = self.config.get()
        prof = next((p for p in cfg.get("profiles", []) if p.get("id") == cfg.get("activeProfile")), None)
        profiles = ([prof] if prof else []) + [p for p in cfg.get("profiles", []) if p is not prof]
        return [t for p in profiles for page in p.get("pages", []) for t in page.get("tiles", [])]

    async def _assistant_info(self, kind: str) -> str:
        if kind == "now_playing":
            try:
                np = await self.live._now_playing()   # noqa: SLF001 - shares its cache
            except Exception:  # noqa: BLE001
                np = None
            if not np or np.get("label") in (None, "", "Unknown", "Nothing playing"):
                return "Nothing is playing."
            who = f" by {np['sub']}" if np.get("sub") else ""
            where = f" on {np['app']}" if np.get("app") else ""
            state = "Playing" if np.get("on") else "Paused:"
            return f"{state} {np['label']}{who}{where}."
        if kind == "status":
            if self.vitals is None:
                return "I can't read the PC's sensors here."
            values, _ = await asyncio.get_running_loop().run_in_executor(None, self.vitals.sampler.sample)
            parts = []
            for key, name, unit in (("cpu.usage", "CPU", "%"), ("cpu.temp", "CPU", "°C"), ("gpu.usage", "GPU", "%"),
                                    ("gpu.temp", "GPU", "°C"), ("ram.usage", "memory", "%")):
                if key in values:
                    parts.append(f"{name} {round(values[key])}{unit}")
            return ("The PC: " + ", ".join(parts) + ".") if parts else "I can't read the PC's sensors right now."
        if kind == "buttons":
            names = [t["label"] for t in self._assistant_buttons() if t.get("label") and t.get("action")]
            if not names:
                return "You have no buttons yet."
            more = f" and {len(names) - 12} more" if len(names) > 12 else ""
            return "Your buttons: " + ", ".join(names[:12]) + more + "."
        return ""

    # ---- presses ---------------------------------------------------------------------------------
    def _spawn(self, coro) -> None:
        task = asyncio.create_task(self._guarded(coro))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _guarded(self, coro) -> None:
        try:
            await coro
        except (ConnectionResetError, RuntimeError):
            pass                                  # the phone went away meanwhile
        except ValueError:                        # a malformed press
            pass
        except Exception:  # noqa: BLE001 - one odd press must not end anything else
            log.exception("A press failed")
    def _refusal(self, device_id: str, action: dict) -> str | None:
        role = self.devices.role_of(device_id)
        if role == "view":
            return "This phone may only look at the deck (see Phones on the PC)"
        if role == "safe":
            branches = [action.get("on"), action.get("off")] if action.get("type") == "toggle" else [action]
            if any(risky_in(b) for b in branches):
                return "This phone may not start programs, scripts or typing (see Phones on the PC)"
        return None

    async def _press(self, ws: web.WebSocketResponse, device_id: str, data: dict) -> None:
        req_id = data.get("id")
        tile = self.config.find_tile(str(data.get("tile", ""))) if isinstance(data.get("tile"), str) else None
        if tile is None:
            await ws.send_json({"t": "ack", "id": req_id, "ok": False, "error": "unknown tile"})
            return
        trigger = data.get("trigger", "press")
        if trigger not in ("press", "hold", "double", "prev", "next"):
            await ws.send_json({"t": "error", "code": "bad_message"})
            return
        if trigger in ("prev", "next"):
            # the previous / next buttons on a now-playing card
            if (tile.get("live") or {}).get("source") != "now_playing":
                await ws.send_json({"t": "ack", "id": req_id, "ok": False, "error": "not a now-playing button"})
                return
            action = {"type": "media", "op": trigger}
        else:
            action = {"hold": tile.get("holdAction"), "double": tile.get("doubleAction")}.get(trigger)
        action = action or tile.get("action")
        if not action:
            await ws.send_json({"t": "ack", "id": req_id, "ok": False, "error": "tile has no action"})
            return
        refusal = self._refusal(device_id, action) if isinstance(action, dict) else None
        if refusal:
            self.history.add(self.devices.name_of(device_id), tile["id"], tile.get("label") or tile["id"], trigger,
                             str(action.get("type", "?")), False, 0.0, refusal)
            await ws.send_json({"t": "ack", "id": req_id, "ok": False, "error": refusal})
            return
        extra = data.get("data") if isinstance(data.get("data"), dict) else {}
        clip = extra.get("clipboard")
        press_data = {"clipboard": clip[:MAX_CLIPBOARD]} if isinstance(clip, str) else {}
        result = await self.run_action(tile, action, device_id, press_data)
        log.debug("press %s/%s -> ok=%s %.1f ms", tile["id"], trigger, result.ok, result.ms)
        self.history.add(self.devices.name_of(device_id), tile["id"], tile.get("label") or tile["id"], trigger,
                         str(action.get("type", "?")) if isinstance(action, dict) else "?", result.ok, result.ms,
                         result.error)
        await ws.send_json({
            "t": "ack", "id": req_id, "ok": result.ok, "ms": round(result.ms, 2),
            "error": result.error, "value": result.value,
        })

    async def run_action(self, tile: dict, action: dict, device_id: str = "", data: dict | None = None):
        """Runs an action as if this tile had been pressed (also used by the companion's Test button).
        Pressing a tile whose last press is still running (a long macro, say) stops it instead."""
        from ..actions.registry import ActionResult

        if isinstance(action, dict) and action.get("type") == "stop_all":
            n = self.stop_all()
            return ActionResult(True, 0.0, value=f"Stopped {n}" if n else "Nothing was running")
        if isinstance(action, dict) and action.get("type") == "toggle":
            return await self._toggle(tile, action, device_id, data)
        tid = tile.get("id", "")
        running = self._running.get(tid)
        if running and time.monotonic() - running[1] > STOP_AFTER:
            running[0].set()
            return ActionResult(True, 0.0, value="Stopped")
        cancel = threading.Event()
        timeout = float(self.config.server_settings().get("action_timeout", 120))
        self._running[tid] = (cancel, time.monotonic())
        try:
            return await self.runner.run(action, device=device_id, cancel=cancel, timeout=timeout, data=data,
                                         tile=tid)
        finally:
            if self._running.get(tid, (None,))[0] is cancel:
                del self._running[tid]

    def stop_all(self) -> int:
        """Stops every press that is still running. Returns how many."""
        n = 0
        for cancel, _ in list(self._running.values()):
            if not cancel.is_set():
                cancel.set()
                n += 1
        return n

    async def press_from_pc(self, tile_id: str):
        """A tile's PC shortcut was pressed: runs its tap action. Returns (tile, result)."""
        tile = self.config.find_tile(tile_id)
        if tile is None or not tile.get("action"):
            return tile, None
        # Wait until Ctrl, Alt... are up again, or they would mix with keys the action presses.
        await self.runner.call(self.runner.platform.wait_for_modifiers)
        result = await self.run_action(tile, tile["action"], "pc")
        self.history.add("PC shortcut", tile_id, tile.get("label") or tile_id, "press",
                         str(tile["action"].get("type", "?")), result.ok, result.ms, result.error)
        return tile, result

    # ---- Control Center -------------------------------------------------------------------------------
    async def _control(self, ws, device_id: str, data: dict) -> None:
        extra = {}
        if data.get("t") == "ctl.do":
            extra = await self.control.do(device_id, self.devices.role_of(device_id), data)
            if extra.get("error"):
                log.warning("Control Center (%s): %s", data.get("op"), extra["error"])
        state = await self.control.state()
        await ws.send_json({"t": "ctl", "id": data.get("id"), "state": state, **extra})

    # ---- the PC's settings, from a phone -------------------------------------------------------------
    async def _pc_admin(self, ws, device_id: str, data: dict) -> None:
        req = data.get("id")
        if self.admin is None:
            await ws.send_json({"t": "pc", "id": req, "error": "This PC can't be managed from a phone", "info": None})
            return
        if self.devices.role_of(device_id) != "full":
            await ws.send_json({"t": "pc", "id": req, "info": None,
                                "error": "Only a phone allowed to press and edit can change the PC's settings"})
            return
        extra = await self.admin.handle(device_id, data) if data.get("t") == "pc.set" else {}
        try:
            info = await self.admin.info(device_id)
        except Exception as e:  # noqa: BLE001 - the answer must still come
            log.exception("PC info for a phone failed")
            info, extra = None, {"error": str(e)}
        try:
            await ws.send_json({"t": "pc", "id": req, "info": info, **extra})
        except (ConnectionResetError, RuntimeError):
            pass                       # e.g. this phone switched Wi-Fi off and its connection closed

    # ---- trackpad and keyboard -----------------------------------------------------------------------
    async def _remote_input(self, ws, device_id: str, data: dict) -> None:
        item = parse_input(data)
        if item is None:
            return                                  # many a second: a bad one is simply dropped
        role = self.devices.role_of(device_id)
        why = None
        if not self.config.server_settings().get("trackpad", True):
            why = "The trackpad is switched off in DeskMat's settings on the PC"
        elif role not in ("full", "press"):
            why = "This phone may not use the trackpad (see Phones in the DeskMat window on the PC)"
        if why:
            if device_id not in self._input_refused:      # say it once, not for every movement
                self._input_refused.add(device_id)
                await ws.send_json({"t": "notice", "text": why})
            return
        self._input_refused.discard(device_id)
        if device_id not in self._input_seen:
            self._input_seen.add(device_id)
            log.info("Phone '%s' uses the trackpad / keyboard", self.devices.name_of(device_id))
        self.input.push(item)

    # ---- sliders ---------------------------------------------------------------------------------------
    async def _slide(self, ws, device_id: str, data: dict) -> None:
        tile = self.config.find_tile(str(data.get("tile", "")))
        value = data.get("value")
        w = tile.get("widget") if tile else None
        if not (isinstance(w, dict) and w.get("type") == "slider" and w.get("control") in SLIDER_CONTROLS) \
                or isinstance(value, bool) or not isinstance(value, (int, float)):
            await ws.send_json({"t": "error", "code": "bad_message", "type": "slide"})
            return
        if self.devices.role_of(device_id) == "view":
            return
        tid = tile["id"]
        self._slides[tid] = max(0, min(100, round(value)))
        if tid in self._sliding:
            return                      # the running set picks up the newest value when it is done
        self._sliding.add(tid)
        try:
            while tid in self._slides:
                v = self._slides.pop(tid)
                try:
                    await self.runner.call(self._apply_slider, w, v)
                except Exception as e:  # noqa: BLE001
                    await ws.send_json({"t": "ack", "id": data.get("id"), "ok": False, "error": str(e)})
                    return
                self.live.values = {**self.live.values, tid: {**self.live.values.get(tid, {}), "value": v}}
            await self._broadcast(self._tiles_msg())
        finally:
            self._sliding.discard(tid)

    def _apply_slider(self, w: dict, v: int) -> None:
        p, control = self.runner.platform, w.get("control")
        if control == "volume":
            p.set_level("output", v)
        elif control == "mic":
            p.set_level("input", v)
        elif control == "app_volume":
            p.app_volume(str(w.get("app") or "").lower(), "set", 5, v)
        elif control == "brightness":
            p.brightness("set", 10, v)

    # ---- extra actions for the editors ---------------------------------------------------------------
    def _actions_msg(self) -> dict:
        extra = self.catalog() if self.catalog else []
        return {"t": "actions", "plugins": extra + (self.plugins.catalog() if self.plugins else [])}

    async def broadcast_actions(self) -> None:
        for ws in list(self._wants_actions):
            try:
                await ws.send_json(self._actions_msg())
            except (ConnectionResetError, RuntimeError):
                pass

    # ---- editing from phones ---------------------------------------------------------------------------
    async def _config_put(self, ws: web.WebSocketResponse, device_id: str, data: dict) -> None:
        """Saves a layout edited on the phone, then pushes it to every connected phone. An edit that adds
        something able to run programs or type waits for approval on the PC first."""
        req_id = data.get("id")
        loop = asyncio.get_running_loop()
        settings = self.config.server_settings()
        if not settings.get("phone_edit", True):
            await ws.send_json({"t": "config.result", "id": req_id, "ok": False, "code": "invalid",
                                "error": "Editing from phones is switched off in DeskMat's settings on the PC"})
            return
        if self.devices.role_of(device_id) != "full":
            await ws.send_json({"t": "config.result", "id": req_id, "ok": False, "code": "invalid",
                                "error": "This phone may not edit the deck (see Phones on the PC)"})
            return
        cfg, base, force = data.get("config"), data.get("base"), bool(data.get("force"))
        if settings.get("approve_phone_edits", True) and isinstance(cfg, dict):
            try:
                proposed = checked({**json.loads(json.dumps(cfg)), "server": settings})
            except (ConfigError, ValueError, TypeError) as e:
                await ws.send_json({"t": "config.result", "id": req_id, "ok": False, "code": "invalid",
                                    "error": str(e)})
                return
            if not force and base != self.config.revision:
                await ws.send_json({"t": "config.result", "id": req_id, "ok": False, "code": "conflict",
                                    "error": f"config changed on the PC (now revision {self.config.revision})",
                                    "revision": self.config.revision})
                return
            changes = new_runnables(self.config.get(), proposed)
            if changes:
                name = self.devices.name_of(device_id)
                item = self.pending_edits.add(device_id, name, cfg, self.config.revision, changes, ws, req_id)
                log.info("Edit from '%s' waits for approval on the PC: %s", name, "; ".join(changes[:5]))
                await ws.send_json({"t": "config.result", "id": req_id, "ok": False, "code": "pending",
                                    "error": "Waiting for approval on the PC, because it adds: "
                                             + "; ".join(changes[:3]) + ("…" if len(changes) > 3 else "")})
                if self.on_pending:
                    self.on_pending(item)
                return
            base, force = self.config.revision, True
        try:
            saved = await loop.run_in_executor(None, self.config.save_from_client, cfg, base, force)
        except ConflictError as e:
            await ws.send_json({"t": "config.result", "id": req_id, "ok": False, "code": "conflict",
                                "error": str(e), "revision": self.config.revision})
            return
        except ConfigError as e:
            await ws.send_json({"t": "config.result", "id": req_id, "ok": False, "code": "invalid", "error": str(e)})
            return
        log.info("Config saved from '%s' (revision %d)", self.devices.name_of(device_id), saved["revision"])
        await ws.send_json({"t": "config.result", "id": req_id, "ok": True, "revision": saved["revision"]})
        await self.broadcast_config()

    async def decide_edit(self, edit_id: str, approve: bool) -> dict:
        """Called from the PC window. Raises KeyError for an unknown edit, ConflictError when the deck
        changed since the phone sent it."""
        item = self.pending_edits.take(edit_id)
        if item is None:
            raise KeyError(edit_id)
        ws = item.get("_ws")
        if approve:
            loop = asyncio.get_running_loop()
            try:
                saved = await loop.run_in_executor(None, self.config.save_from_client, item["config"], item["base"],
                                                   False)
            except ConflictError:
                await self._notice(ws, "Your changes could not be saved: the deck was changed on the PC meanwhile")
                raise
            log.info("Approved the edit from '%s' (revision %d)", item["deviceName"], saved["revision"])
            await self.broadcast_config()
            await self._notice(ws, "The PC approved your changes")
            return saved
        log.info("Turned down the edit from '%s'", item["deviceName"])
        await self._notice(ws, "The PC turned down your changes")
        if ws in self.clients:
            await self._send_config(ws)
        return {}

    async def _notice(self, ws, text: str) -> None:
        if ws is not None and ws in self.clients:
            try:
                await ws.send_json({"t": "notice", "text": text})
            except (ConnectionResetError, RuntimeError):
                pass

    async def _icon_put(self, ws: web.WebSocketResponse, device_id: str, data: dict) -> None:
        req_id = data.get("id")
        if self.icons is None or not self.config.server_settings().get("phone_edit", True) \
                or self.devices.role_of(device_id) != "full":
            await ws.send_json({"t": "icon.saved", "id": req_id, "ok": False, "error": "uploads are switched off on the PC"})
            return
        try:
            raw = base64.b64decode(str(data.get("data", "")), validate=True)
            name = await asyncio.get_running_loop().run_in_executor(None, self.icons.put, raw)
        except (binascii.Error, ValueError, IconError) as e:
            await ws.send_json({"t": "icon.saved", "id": req_id, "ok": False, "error": str(e)})
            return
        await ws.send_json({"t": "icon.saved", "id": req_id, "ok": True, "icon": f"img:{name}"})

    async def _icon_get(self, ws: web.WebSocketResponse, data: dict) -> None:
        req_id, name = data.get("id"), str(data.get("name", ""))
        try:
            if self.icons is None:
                raise IconError("icons not supported")
            raw = await asyncio.get_running_loop().run_in_executor(None, self.icons.get, name)
        except IconError as e:
            await ws.send_json({"t": "icon", "id": req_id, "name": name, "ok": False, "error": str(e)})
            return
        await ws.send_json({"t": "icon", "id": req_id, "name": name, "ok": True,
                            "data": base64.b64encode(raw).decode("ascii")})

    async def broadcast_config(self) -> None:
        for ws in list(self.clients):
            try:
                await self._send_config(ws)
            except (ConnectionResetError, RuntimeError):
                pass

    async def _watch_config(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            await asyncio.sleep(self.watch_interval)
            try:
                changed = await loop.run_in_executor(None, self.config.reload_if_changed)
            except Exception:  # keep watching whatever happens
                log.exception("config watch failed")
                continue
            if changed:
                await self.broadcast_config()

    # ---- called from other threads (tray) ----------------------------------------
    def disconnect_device(self, device_id: str | None = None) -> None:
        """Closes connections of one device (or all when None). Thread-safe."""
        if not self.loop:
            return

        async def _close():
            for ws, dev in list(self.clients.items()):
                if device_id is None or dev == device_id:
                    await ws.close(code=CLOSE_REVOKED, message=b"device unpaired")

        asyncio.run_coroutine_threadsafe(_close(), self.loop)

    def push_actions_threadsafe(self) -> None:
        if self.loop:
            asyncio.run_coroutine_threadsafe(self.broadcast_actions(), self.loop)

    def push_config_threadsafe(self) -> None:
        if self.loop:
            asyncio.run_coroutine_threadsafe(self.broadcast_config(), self.loop)

    def push_tiles_threadsafe(self) -> None:
        """A variable changed: show it on the phones right away."""
        if self.loop and self.clients:
            asyncio.run_coroutine_threadsafe(self.refresh_tiles(), self.loop)

    def role_text(self, device_id: str) -> str:
        return ROLE_TEXT.get(self.devices.role_of(device_id), "")
