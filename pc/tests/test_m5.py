"""M5: plugins (loading, safety, settings, live values), bundled integrations, companion API, backups."""
import asyncio
import io
import json
import logging
import socket
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

import aiohttp
import pytest
from aiohttp import web
from PIL import Image

from deskmat.actions import ActionRunner
from deskmat.actions.registry import ActionError, registered_types
from deskmat.app import DeskMatApp
from deskmat.companion.server import KEY_HEADER
from deskmat.core.config_store import ConfigError, ConfigStore
from deskmat.core.defaults import default_config
from deskmat.platform.dryrun import DryRunPlatform
from deskmat.plugins import PluginManager, PluginSource

GOOD = '''
from pathlib import Path
from deskmat.plugin import Plugin, PluginError, choice, number, secret, switch, text
Path(__file__).with_suffix(".ran").write_text("x")
plugin = Plugin("Dice", description="Rolls", version="2.0", settings=[text("who", "Who", "Jo"), secret("pw", "Password")])

@plugin.action("roll", "Roll", fields=[number("sides", "Sides", default=6, min=2, max=100)])
def roll(args, ctx):
    ctx.run({"type": "media", "op": "next"})
    return f"{ctx.settings['who']} {args['sides']} {ctx.settings['pw']}"

@plugin.action("fail", "Fail")
def fail(args, ctx):
    raise PluginError("no luck")

@plugin.metric("last", "Last roll", unit="", max=6, every=0.25)
def last(settings):
    return 4
'''


@pytest.fixture
def manager(tmp_path):
    (tmp_path / "plugins").mkdir()
    m = PluginManager(tmp_path / "plugins", tmp_path / "plugins.json")
    yield m
    for i in m.infos():                       # the action registry is global
        if i["loaded"]:
            m.set_enabled(i["id"], False)


def info(m, pid):
    return next(i for i in m.infos() if i["id"] == pid)


def run(action):
    runner = ActionRunner(DryRunPlatform(), workers=1)
    try:
        return runner.run_sync(action), runner.platform.calls
    finally:
        runner.shutdown()


# ---- loading ------------------------------------------------------------------------------------
def test_plugin_code_only_runs_after_it_is_switched_on(manager):
    (manager.user_dir / "dice.py").write_text(GOOD, encoding="utf-8")
    manager.reload()
    i = info(manager, "dice")
    assert (i["name"], i["description"], i["version"]) == ("Dice", "Rolls", "2.0")
    assert not i["enabled"] and not (manager.user_dir / "dice.ran").exists()
    assert run({"type": "dice.roll"})[0].error == "unknown action type 'dice.roll'"

    manager.set_enabled("dice", True)
    assert (manager.user_dir / "dice.ran").exists()
    result, calls = run({"type": "dice.roll", "sides": 20})
    assert result.ok and result.value == "Jo 20 " and calls == [("media", "next")]
    assert run({"type": "dice.roll"})[0].value == "Jo 6 "                      # default
    assert "between" in run({"type": "dice.roll", "sides": 1})[0].error
    assert run({"type": "dice.fail"})[0].error == "no luck"
    assert run({"type": "multi", "steps": [{"type": "dice.fail"}]})[0].error == "step 1: no luck"

    again = PluginManager(manager.user_dir, manager.state_file)               # remembered after a restart
    assert info_enabled(again, manager)
    manager.set_enabled("dice", False)
    assert "dice.roll" not in registered_types()


def info_enabled(again, first):
    first._unload(first._entries["dice"])
    again.reload()
    ok = info(again, "dice")["loaded"]
    again._unload(again._entries["dice"])
    return ok


def test_secrets_stay_on_the_pc(manager):
    (manager.user_dir / "dice.py").write_text(GOOD, encoding="utf-8")
    manager.reload()
    manager.set_enabled("dice", True)
    manager.save_settings("dice", {"who": "Al", "pw": "hunter2"})
    assert info(manager, "dice")["values"] == {"who": "Al", "pw": True}
    assert "hunter2" not in json.dumps(manager.infos()) + json.dumps(manager.catalog())
    manager.save_settings("dice", {"who": "Bo"})                               # keeps the password
    assert run({"type": "dice.roll"})[0].value == "Bo 6 hunter2"
    manager.save_settings("dice", {"who": "Bo", "pw": ""})                     # clears it
    assert info(manager, "dice")["values"]["pw"] is False


def test_broken_plugins_are_reported_and_harmless(manager, monkeypatch):
    monkeypatch.setattr("deskmat.plugins.manager.LOAD_TIMEOUT", 0.3)
    head = "from deskmat.plugin import Plugin\nplugin = Plugin('X')\n"
    for name, src in {"syntax": "def (", "noplugin": "x = 1", "crash": head + "1/0", "exits": head + "raise SystemExit",
                      "hangs": head + "import time; time.sleep(3)", "Bad-Name": head, "obs": head}.items():
        (manager.user_dir / f"{name}.py").write_text(src, encoding="utf-8")
    manager.reload()
    assert "Cannot read" in info(manager, "syntax")["error"]
    assert "no Plugin" in info(manager, "noplugin")["error"]
    assert "lower-case" in info(manager, "Bad-Name")["error"]
    assert info(manager, "obs")["bundled"] and "same file name" in info(manager, "obs (yours)")["error"]
    with pytest.raises(ActionError):
        manager.set_enabled("syntax", True)
    for pid, text in (("crash", "ZeroDivisionError"), ("exits", "SystemExit"), ("hangs", "within")):
        manager.set_enabled(pid, True)
        assert text in info(manager, pid)["error"] and not info(manager, pid)["loaded"]


def test_editing_and_reloading_a_plugin(manager):
    path = manager.create_from_template()
    assert path.name == "my_plugin.py" and manager.create_from_template().name == "my_plugin_2.py"
    manager.set_enabled("my_plugin", True)
    assert run({"type": "my_plugin.hello"})[0].value == "Hello, world!"
    path.write_text(path.read_text(encoding="utf-8").replace("Hello,", "Howdy,"), encoding="utf-8")
    manager.reload()
    assert run({"type": "my_plugin.hello"})[0].value == "Howdy, world!"


def test_plugin_metrics_are_measured_in_the_background(manager):
    slow = GOOD.replace("    return 4", "    import time; time.sleep(0.3); return 4")
    (manager.user_dir / "dice.py").write_text(slow, encoding="utf-8")
    manager.reload()
    manager.set_enabled("dice", True)
    src = PluginSource(manager)
    start = time.perf_counter()
    assert src.read() == {}
    assert time.perf_counter() - start < 0.1
    time.sleep(0.5)
    assert src.read() == {"dice.last": 4.0}
    assert src.metrics()[0].as_dict() == {"key": "dice.last", "label": "Last roll", "unit": "", "max": 6.0, "group": "Dice"}
    manager.set_enabled("dice", False)
    assert src.read() == {} and src.metrics() == []


# ---- bundled integrations -----------------------------------------------------------------------
@pytest.fixture
def http_server():
    seen = []

    class H(BaseHTTPRequestHandler):
        def reply(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
            seen.append((self.command, self.path, body, dict(self.headers)))
            code = 500 if self.path == "/bad" else 401 if self.headers.get("Authorization") == "Bearer wrong" else 200
            self.send_response(code)
            self.end_headers()
            self.wfile.write(b'{"state": "21.5"}')
        do_GET = do_POST = do_PUT = reply

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}", seen
    srv.shutdown()


def test_web_request_plugin(manager, http_server):
    url, seen = http_server
    manager.reload()
    manager.set_enabled("http_request", True)
    a = {"type": "http_request.send", "url": url + "/hook", "method": "POST", "body": "{}", "headers": "X-A: 1",
         "show": True}
    assert run(a)[0].value == '{"state": "21.5"}'
    method, path, body, headers = seen[0]
    assert (method, path, body, headers["X-A"], headers["Content-Type"]) == ("POST", "/hook", "{}", "1", "application/json")
    assert "500" in run({**a, "url": url + "/bad"})[0].error
    assert "must start with" in run({**a, "url": "file:///C:/x"})[0].error


def test_home_assistant_plugin(manager, http_server):
    url, seen = http_server
    manager.reload()
    manager.set_enabled("home_assistant", True)
    toggle = {"type": "home_assistant.toggle", "entity": "light.desk"}
    assert "access token" in run(toggle)[0].error
    manager.save_settings("home_assistant", {"url": url + "/", "token": "tok", "sensor": "sensor.room"})
    assert run(toggle)[0].ok
    assert seen[0][:3] == ("POST", "/api/services/homeassistant/toggle", '{"entity_id": "light.desk"}')
    assert seen[0][3]["Authorization"] == "Bearer tok"
    assert run({"type": "home_assistant.service", "service": "light.turn_on", "entity": "light.desk",
                "data": '{"brightness_pct": 40}'})[0].ok
    assert json.loads(seen[1][2]) == {"brightness_pct": 40, "entity_id": "light.desk"}
    assert "entity id" in run({**toggle, "entity": "../x"})[0].error
    metric = manager.metrics()[0][2]
    assert metric.fn(manager.settings_of("home_assistant")) == 21.5
    manager.save_settings("home_assistant", {"url": url, "token": "wrong"})
    assert "refused" in run(toggle)[0].error


async def test_obs_plugin_against_a_simulated_obs(manager):
    """Speaks the obs-websocket 5 handshake with a password, as documented by the project."""
    from deskmat.plugins.bundled.obs import auth_string
    got = []

    async def obs(request):
        ws = web.WebSocketResponse(protocols=("obswebsocket.json",))
        await ws.prepare(request)
        await ws.send_json({"op": 0, "d": {"rpcVersion": 1, "authentication": {"challenge": "ch", "salt": "sa"}}})
        ident = await ws.receive_json()
        if ident["d"].get("authentication") != auth_string("pw", "sa", "ch"):
            await ws.close(code=4009)
            return ws
        await ws.send_json({"op": 2, "d": {"negotiatedRpcVersion": 1}})
        async for msg in ws:
            d = json.loads(msg.data)["d"]
            got.append((d["requestType"], d["requestData"]))
            ok = d["requestData"].get("sceneName") != "Nope"
            data = {"GetSceneItemId": {"sceneItemId": 7}, "GetSceneItemEnabled": {"sceneItemEnabled": True},
                    "ToggleRecord": {"outputActive": True}}.get(d["requestType"])
            await ws.send_json({"op": 7, "d": {"requestType": d["requestType"], "requestId": d["requestId"],
                                              "requestStatus": {"result": ok, "code": 100 if ok else 600,
                                                                **({} if ok else {"comment": "No source was found"})},
                                              **({"responseData": data} if data else {})}})
        return ws

    app = web.Application()
    app.router.add_get("/", obs)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]

    async def press(a):
        return (await asyncio.to_thread(run, a))[0]

    manager.reload()
    manager.set_enabled("obs", True)
    manager.save_settings("obs", {"host": "127.0.0.1", "port": port})
    assert "asks for a password" in (await press({"type": "obs.scene", "scene": "Game"})).error
    manager.save_settings("obs", {"host": "127.0.0.1", "port": port, "password": "nope"})
    assert "refused the password" in (await press({"type": "obs.scene", "scene": "Game"})).error
    manager.save_settings("obs", {"host": "127.0.0.1", "port": port, "password": "pw"})
    assert (await press({"type": "obs.scene", "scene": "Game"})).ok
    assert got == [("SetCurrentProgramScene", {"sceneName": "Game"})]
    assert (await press({"type": "obs.scene", "scene": "Nope"})).error == "OBS: No source was found"
    assert (await press({"type": "obs.record", "op": "ToggleRecord"})).value == "Recording"
    got.clear()
    assert (await press({"type": "obs.source", "scene": "Game", "source": "Cam"})).ok
    assert got[-1] == ("SetSceneItemEnabled", {"sceneName": "Game", "sceneItemId": 7, "sceneItemEnabled": False})
    await runner.cleanup()
    assert "cannot reach OBS" in (await press({"type": "obs.scene", "scene": "Game"})).error


# ---- companion window API -----------------------------------------------------------------------
def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
async def comp(tmp_path):
    cfg = default_config()
    cfg["server"].update(port=free_port(), adb_reverse=False, lhm_url="")
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    handlers = list(logging.getLogger().handlers)
    app = DeskMatApp(tmp_path, dry_run=True, open_browser=False)
    await asyncio.to_thread(app.start)
    base = f"http://127.0.0.1:{app.companion.port}"
    async with aiohttp.ClientSession(headers={KEY_HEADER: app.companion.key}) as s:
        async def api(method, path, expect=200, **kw):
            async with s.request(method, base + "/api/" + path, **kw) as r:
                body = await r.read()
                assert r.status == expect, body
                return json.loads(body) if r.content_type == "application/json" else body
        api.app, api.base, api.session = app, base, s
        yield api
    for i in app.plugins.infos():
        if i["loaded"]:
            app.plugins.set_enabled(i["id"], False)
    await asyncio.to_thread(app.stop)
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
        h.close()
    for h in handlers:
        root.addHandler(h)


async def test_companion_needs_the_key_and_the_right_host(comp):
    async with aiohttp.ClientSession() as s:
        async with s.get(comp.base + "/api/state") as r:
            assert r.status == 401
        async with s.get(comp.base + "/api/state", headers={KEY_HEADER: "é"}) as r:
            assert r.status == 401
        async with s.get(comp.base + "/", headers={"Host": "evil.example"}) as r:
            assert r.status == 403
        async with s.get(comp.base + "/api/../server.py") as r:
            assert r.status in (401, 404)
        async with s.get(comp.base + "/") as r:
            page = await r.text()
            assert r.status == 200 and comp.app.companion.key not in page
            assert "default-src 'none'" in r.headers["Content-Security-Policy"]


async def test_edit_save_and_conflict(comp):
    doc = await comp("GET", "config")
    assert "server" not in doc["config"]
    doc["config"]["profiles"][0]["pages"][0]["tiles"][0]["label"] = "From PC"
    saved = await comp("PUT", "config", json={"config": doc["config"], "base": doc["revision"]})
    assert saved["revision"] == doc["revision"] + 1
    assert comp.app.config.find_tile("prev")["label"] == "From PC"
    err = await comp("PUT", "config", 409, json={"config": doc["config"], "base": doc["revision"]})
    assert err["code"] == "conflict"
    await comp("PUT", "config", json={"config": doc["config"], "base": doc["revision"], "force": True})
    doc["config"]["profiles"] = []
    assert "profiles" in (await comp("PUT", "config", 400, json={"config": doc["config"], "force": True}))["error"]


async def test_test_button_and_icons(comp):
    r = await comp("POST", "test", json={"action": {"type": "volume", "op": "up"}})
    assert r["ok"] and ("volume", "up", 5, None) in comp.app.platform.calls
    r = await comp("POST", "test", json={"tile": "mute", "action": {"type": "toggle", "sense": "mute"}})
    assert r["value"] == {"on": True}
    assert (await comp("POST", "test", json={"action": {"type": "back"}}))["error"] == "'back' is handled by the phone"
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "red").save(buf, "PNG")
    name = (await comp("POST", "icons", data=buf.getvalue()))["icon"]
    assert (await comp("GET", "icons/" + name[4:])).startswith(b"\x89PNG")
    await comp("POST", "icons", 400, data=b"junk")
    v = await comp("GET", "vitals")
    assert any(m["key"] == "ram.usage" for m in v["metrics"])


async def test_pairing_and_phones(comp):
    r = await comp("POST", "pair")
    assert len(r["code"]) == 6 and r["seconds"] == 120 and (await comp("GET", "state"))["pairing"] > 100
    comp.app.devices.add("phone-000001", "Old phone")
    comp.app.pairing.cancel()
    st = await comp("GET", "state")
    assert st["pairing"] == 0 and st["phones"][0]["name"] == "Old phone" and not st["phones"][0]["online"]
    assert "tokenHash" not in st["phones"][0]
    await comp("DELETE", "phones/phone-000001")
    assert (await comp("GET", "state"))["phones"] == []


async def test_settings_apply_without_a_restart(comp):
    app, rev = comp.app, comp.app.config.revision
    old, new = app.port, free_port()
    s = await comp("PUT", "settings", json={"port": new, "vitals_interval_ms": 500})
    assert s["port"] == new and app.server.port == new and app.server.vitals.interval == 0.5
    assert app.config.revision == rev                                   # phones aren't bothered
    ssl_off = aiohttp.TCPConnector(ssl=False)
    async with aiohttp.ClientSession(connector=ssl_off) as s2:
        async with s2.get(f"https://127.0.0.1:{new}/api/info") as r:
            assert r.status == 200
        with pytest.raises(aiohttp.ClientConnectorError):
            await s2.get(f"https://127.0.0.1:{old}/api/info")
        with socket.socket() as busy:
            busy.bind(("127.0.0.1", 0))
            busy.listen()
            err = await comp("PUT", "settings", 400, json={"port": busy.getsockname()[1]})
            assert "old settings were kept" in err["error"]
        async with s2.get(f"https://127.0.0.1:{new}/api/info") as r:    # still reachable
            assert r.status == 200
    assert ConfigStore(app.paths.config).load()["server"]["port"] == new
    await comp("PUT", "settings", 400, json={"port": 80})
    await comp("PUT", "settings", 400, json={"lhm_url": "javascript:1"})


async def test_plugins_and_log_over_the_api(comp):
    r = await comp("POST", "plugins/new")
    assert any(p["id"] == "my_plugin" and not p["enabled"] for p in r["plugins"])
    await comp("PUT", "plugins/my_plugin", json={"enabled": True})
    assert (await comp("GET", "state"))["plugins"][0]["type"] == "my_plugin.hello"
    log = await comp("GET", "log")
    assert "Plugin my_plugin loaded" in log["text"]
    assert (await comp("POST", "test", json={"action": {"type": "my_plugin.hello"}}))["value"] == "Hello, world!"
    more = await comp("GET", f"log?pos={log['pos']}")
    assert "hello was pressed" in more["text"] and "my_plugin loaded" not in more["text"]
    assert (await comp("GET", "log?pos=99999999"))["restarted"]
    await comp("PUT", "plugins/nope", 400, json={"enabled": True})


# ---- backup --------------------------------------------------------------------------------------
async def test_backup_round_trip(comp):
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "blue").save(buf, "PNG")
    icon = (await comp("POST", "icons", data=buf.getvalue()))["icon"]
    cfg = comp.app.config.get()
    tile = cfg["profiles"][0]["pages"][0]["tiles"][0]
    tile.update(icon=icon, action={"type": "multi", "steps": [{"type": "script", "code": "x"}, {"type": "profile", "profile": "default"}]})
    comp.app.config.save(cfg)
    data = await comp("GET", "backup")
    names = zipfile.ZipFile(io.BytesIO(data)).namelist()
    assert names == ["deck.json", "icons/" + icon[4:]]
    assert b"adb_path" not in zipfile.ZipFile(io.BytesIO(data)).read("deck.json")

    d = await comp("POST", "backup/check", data=data)
    assert d["profiles"] == ["Default"] and d["scripts"] == 1 and d["icons"] == 1

    (comp.app.paths.icons / icon[4:]).unlink()
    await comp("POST", "backup/restore?mode=add", data=data)
    profiles = comp.app.config.get()["profiles"]
    assert [p["id"] for p in profiles] == ["default", "default_2"] and profiles[1]["name"] == "Default (imported)"
    t = profiles[1]["pages"][0]["tiles"][0]
    assert t["id"] == "prev_2" and t["action"]["steps"][1]["profile"] == "default_2"
    assert (comp.app.paths.icons / t["icon"][4:]).exists()

    await comp("POST", "backup/restore?mode=replace", data=data)
    assert len(comp.app.config.get()["profiles"]) == 1
    for bad in (b"junk", b""):
        assert "not a DeskMat backup" in (await comp("POST", "backup/check", 400, data=bad))["error"]


def test_damaged_backup_changes_nothing(tmp_path):
    from deskmat.companion import backup
    from deskmat.core.icons import IconStore
    store = ConfigStore(tmp_path / "config.json")
    store.load()
    icons = IconStore(tmp_path / "icons")
    for cfg in ({}, {"profiles": [1]}, {"profiles": [{"id": "a", "pages": []}], "activeProfile": "a"}):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("deck.json", json.dumps({"format": backup.FORMAT, "config": cfg}))
        for mode in ("add", "replace"):
            with pytest.raises(ConfigError):
                backup.restore(store, icons, out.getvalue(), mode)
    assert store.revision == 1
