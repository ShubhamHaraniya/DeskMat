"""M6: hostile input, editing switch, encrypted secrets, PC shortcuts, single instance, signed updates."""
import base64
import hashlib
import io
import json
import sys
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from test_e2e import env, pair  # noqa: F401  (env is a fixture)
from test_m5 import comp, manager  # noqa: F401

from deskmat import hotkeys
from deskmat.actions import advanced
from deskmat.companion import backup
from deskmat.core import secret
from deskmat.core.config_store import ConfigError, ConfigStore
from deskmat.core.updates import UpdateError, Updater, parse_version
from deskmat.server import app_server

windows = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


# ---- hostile input --------------------------------------------------------------------------------
async def test_odd_pairing_requests_are_refused_cleanly(env):  # noqa: F811
    env["pairing"].start()
    for body in ("[]", "null", "nonsense", '"x"', "[" * 5000):
        async with env["session"].post(f"{env['base']}/api/pair", ssl=env["pin"], data=body) as r:
            assert r.status == 400, body[:20]
    async with env["session"].post(f"{env['base']}/api/pair", ssl=env["pin"],
                                   json={"code": "١٢٣٤٥٦", "deviceId": "test-device-01"}) as r:
        assert r.status == 403


async def test_device_name_cannot_fake_log_lines(env):  # noqa: F811
    code = env["pairing"].start()
    async with env["session"].post(f"{env['base']}/api/pair", ssl=env["pin"], json={
            "code": code, "deviceId": "test-device-01", "deviceName": "A\n2026 INFO fake\x1b[31m" + "x" * 500}) as r:
        assert r.status == 200
    name = env["server"].devices.list()[0]["name"]
    assert name.isprintable() and len(name) <= 64


async def connect(env):  # noqa: F811
    token = await pair(env)
    ws = await env["session"].ws_connect(f"{env['base']}/ws", ssl=env["pin"])
    await ws.send_json({"t": "hello", "v": 1, "device": "test-device-01", "token": token, "have": 0})
    for _ in range(4):
        await ws.receive_json(timeout=5)
    return ws


async def test_odd_messages_do_not_drop_the_connection(env):  # noqa: F811
    ws = await connect(env)
    for raw in ("[]", "1", "null", "{", "[" * 5000, '{"t":["x"]}', '{"t":"press","id":1,"tile":"play","trigger":[]}'):
        await ws.send_str(raw)
        assert (await ws.receive_json(timeout=5))["t"] == "error", raw[:20]
    for profiles in ("x", ["x"], [{"id": "a", "pages": ["x"]}],
                     [{"id": "a", "pages": [{"rows": 1, "cols": 1, "tiles": 5}]}]):
        await ws.send_json({"t": "config.put", "id": 2, "base": 1, "force": True, "config": {"profiles": profiles}})
        r = await ws.receive_json(timeout=5)
        assert r["t"] == "config.result" and r["code"] == "invalid", r
    await ws.send_json({"t": "ping", "ts": 5})
    assert await ws.receive_json(timeout=5) == {"t": "pong", "ts": 5}


async def test_first_message_must_be_a_real_hello(env):  # noqa: F811
    # Something that isn't a hello: 4000, so the phone just tries again (a slow network can do this).
    # A hello with a wrong token: 4001, the phone has to pair again.
    for raw, code in (("[]", 4000), ("null", 4000), ("[" * 5000, 4000), ('{"t":"ping"}', 4000),
                      ('{"t":"hello","v":1,"device":{},"token":[]}', 4001)):
        async with env["session"].ws_connect(f"{env['base']}/ws", ssl=env["pin"]) as ws:
            await ws.send_str(raw)
            while not ws.closed:
                await ws.receive(timeout=5)
            assert ws.close_code == code, raw[:20]


async def test_too_many_strangers_are_turned_away(env, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app_server, "MAX_PENDING", 2)
    open_ws = [await env["session"].ws_connect(f"{env['base']}/ws", ssl=env["pin"]) for _ in range(2)]
    async with env["session"].get(f"{env['base']}/ws", ssl=env["pin"]) as r:
        assert r.status == 503
    for ws in open_ws:
        await ws.close()


async def test_phone_editing_can_be_switched_off(env):  # noqa: F811
    ws = await connect(env)
    env["config"].save_server_settings({"phone_edit": False})
    before = env["config"].revision
    cfg = {k: v for k, v in env["config"].get().items() if k != "server"}
    await ws.send_json({"t": "config.put", "id": 1, "base": before, "force": True, "config": cfg})
    r = await ws.receive_json(timeout=5)
    assert not r["ok"] and "switched off" in r["error"] and env["config"].revision == before
    await ws.send_json({"t": "press", "id": 2, "tile": "play"})      # pressing still works
    assert (await ws.receive_json(timeout=5))["ok"]


@pytest.mark.parametrize("raw", ["[]", "5", '{"profiles": 5}', '{"schema": "x"}', '{"profiles": ["x"]}', '{"server": 5}'])
def test_odd_config_files_give_an_error_message(tmp_path, raw):
    (tmp_path / "config.json").write_text(raw)
    with pytest.raises(ConfigError):
        ConfigStore(tmp_path / "config.json").load()


def test_backup_bomb_is_refused(monkeypatch):
    monkeypatch.setattr(backup, "MAX_TOTAL", 1000)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("deck.json", json.dumps({"format": backup.FORMAT, "version": 1, "config": {}}))
        for i in range(3):
            z.writestr(f"icons/{i:020x}.png", b"\0" * 500)
    with pytest.raises(ConfigError, match="too large"):
        backup.read_backup(out.getvalue())


def test_packaged_app_does_not_run_itself_as_python(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    fake = tmp_path / "python.exe"
    fake.write_bytes(b"")                                      # like the Microsoft Store stub
    monkeypatch.setattr(advanced.shutil, "which", lambda n: str(fake))
    with pytest.raises(advanced.ActionError, match="python.org"):
        advanced.find_python()
    fake.write_bytes(b"x")
    assert advanced.find_python() == str(fake)


# ---- secrets --------------------------------------------------------------------------------------
@windows
def test_secrets_are_encrypted_at_rest(manager, tmp_path):  # noqa: F811
    manager.reload()
    manager.set_enabled("obs", True)
    manager.save_settings("obs", {"host": "h", "port": 1, "password": "tøp secret"})
    text = (tmp_path / "plugins.json").read_text(encoding="utf-8")
    assert "secret" not in text and secret.PREFIX in text
    assert manager.settings_of("obs")["password"] == "tøp secret"
    manager.save_settings("obs", {"host": "h", "port": 1, "password": None})       # null keeps it
    assert manager.settings_of("obs")["password"] == "tøp secret"
    manager.save_settings("obs", {"host": "h", "port": 1, "password": ""})         # "" clears it
    assert manager.settings_of("obs")["password"] == ""


@windows
def test_old_plain_secrets_are_upgraded(manager, tmp_path):  # noqa: F811
    state = {"enabled": ["obs"], "settings": {"obs": {"password": "old-pw"}}}
    (tmp_path / "plugins.json").write_text(json.dumps(state))
    manager._read_state()
    manager.reload()
    assert manager.settings_of("obs")["password"] == "old-pw"
    assert "old-pw" not in (tmp_path / "plugins.json").read_text()


@windows
def test_unreadable_secret_is_empty():
    assert secret.unprotect(secret.PREFIX + base64.b64encode(b"from another pc").decode()) == ""


# ---- PC shortcuts ------------------------------------------------------------------------------------
def test_shortcut_rules():
    assert hotkeys.parse(["ctrl", "alt", "K"]) == (3, "k")
    assert hotkeys.parse(["f13"]) == (0, "f13")
    for bad in (["k"], ["shift", "k"], ["ctrl"], ["ctrl", "a", "b"], [], "x", [1], ["f"]):
        with pytest.raises(ValueError):
            hotkeys.parse(bad)


def deck_with(**tiles):
    return {"profiles": [{"pages": [{"tiles": [{"id": k, "action": {"type": "media", "op": "next"}, **v}
                                               for k, v in tiles.items()]}]}]}


def test_shortcut_conflicts_and_phone_only_tiles():
    found, errors = hotkeys.wanted(deck_with(
        a={"pcHotkey": ["ctrl", "f1"]}, b={"pcHotkey": ["f1", "ctrl"]}, c={"pcHotkey": ["x"]},
        d={"pcHotkey": ["ctrl", "f2"], "action": {"type": "folder", "page": "p"}}, e={}))
    assert found == {(2, "f1"): "a"} and set(errors) == {"b", "c"}


@windows
def test_windows_delivers_shortcuts_and_follows_the_config(tmp_path):
    """Registers real (unusual) shortcuts. The press is simulated by the message Windows would send."""
    config = ConfigStore(tmp_path / "config.json")
    config.load()
    pressed, hit = [], threading.Event()
    m = hotkeys.HotkeyManager(config, lambda t: (pressed.append(t), hit.set()))
    other = hotkeys.HotkeyManager(config, lambda t: None)

    def give(tile, keys):
        cfg = config.get()
        next(t for t in cfg["profiles"][0]["pages"][0]["tiles"] if t["id"] == tile)["pcHotkey"] = keys
        config.save(cfg)

    give("play", ["ctrl", "alt", "shift", "f23"])
    m.start()
    try:
        assert m.errors == {} and list(m._active.values()) == ["play"]
        m._post(hotkeys.WM_HOTKEY, 1)
        assert hit.wait(3) and pressed == ["play"]
        other.start()                                        # a second program wants the same one
        assert "already uses" in other.errors["play"]
        other.stop()
        config.on_change = m.sync
        give("play", ["ctrl", "alt", "shift", "f22"])
        give("next", ["ctrl", "alt", "shift", "f21"])
        for _ in range(60):
            if len(m._active) == 2:
                break
            threading.Event().wait(0.05)
        assert sorted(m._active.values()) == ["next", "play"]
    finally:
        m.stop()


async def test_shortcut_runs_the_tile(comp, monkeypatch):  # noqa: F811
    app = comp.app
    await app._press_hotkey("play")
    assert app.platform.calls[-1] == ("media", "play_pause")
    n = len(app.platform.calls)
    asked = []
    monkeypatch.setattr("deskmat.app._ask", lambda text: asked.append(text) and False)
    await app._press_hotkey("shutdown")                     # "ask before running" also asks on the PC
    assert len(asked) == 1 and len(app.platform.calls) == n
    await app._press_hotkey("gone")


# ---- single instance ------------------------------------------------------------------------------------
@windows
def test_second_start_finds_the_first(tmp_path):
    from deskmat.platform.windows.instance import Instance
    first, second = Instance(tmp_path), Instance(tmp_path)
    assert not second.signal("open")
    assert first.acquire() and not second.acquire()
    assert Instance(tmp_path / "other").wait_gone(0.2)       # another data folder is independent
    got, opened, closed = [], threading.Event(), threading.Event()
    first.watch(lambda: (got.append("open"), opened.set()), lambda: (got.append("quit"), closed.set()))
    assert second.signal("open") and opened.wait(3)
    assert second.signal("quit") and closed.wait(3) and got == ["open", "quit"]
    assert not second.wait_gone(0.3)
    first.release()
    assert second.wait_gone(3) and second.acquire()
    second.release()


# ---- updates -----------------------------------------------------------------------------------------------
@pytest.fixture
def release(tmp_path):
    """A GitHub lookalike with one signed release. Tests change `files` to attack it."""
    key = Ed25519PrivateKey.generate()
    setup = b"MZ new version" * 100
    files = {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            base = f"http://127.0.0.1:{srv.server_port}"
            if self.path == "/repos/me/deck/releases/latest":
                assets = [{"name": n, "browser_download_url": f"{base}/dl/{n}"} for n in files]
                body = json.dumps({"assets": assets}).encode()
            else:
                body = files.get(self.path.removeprefix("/dl/"))
            self.send_response(200 if body is not None else 404)
            self.end_headers()
            self.wfile.write(body or b"")

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def publish(version="9.1.0", signer=key, name="DeskMat-9.1.0-Setup.exe"):
        m = json.dumps({"version": version, "file": name, "size": len(setup), "notes": "Better",
                        "sha256": hashlib.sha256(setup).hexdigest()}).encode()
        files.clear()
        files.update({name: setup, "update.json": m, "update.json.sig": base64.b64encode(signer.sign(m))})

    public = key.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    channel = tmp_path / "channel.json"
    channel.write_text(json.dumps({"repo": "me/deck", "publicKey": base64.b64encode(public).decode()}))
    publish()
    up = Updater(tmp_path / "updates", channel, f"http://127.0.0.1:{srv.server_port}", current="1.0.0")
    yield up, files, publish, setup
    srv.shutdown()


def test_signed_update_is_found_and_downloaded(release):
    up, files, publish, setup = release
    u = up.check()
    assert u.version == "9.1.0" and u.notes == "Better"
    assert up.download().read_bytes() == setup
    publish(version="1.0.0")
    assert up.check() is None and up.available is None
    publish(version="0.9.9")                                  # never goes back
    assert up.check() is None


def test_forged_updates_are_refused(release):
    up, files, publish, setup = release
    publish(signer=Ed25519PrivateKey.generate())
    with pytest.raises(UpdateError, match="not signed"):
        up.check()
    publish()
    files["update.json"] = files["update.json"].replace(b"9.1.0", b"9.9.9", 1)
    with pytest.raises(UpdateError, match="not signed"):
        up.check()
    publish(name="evil.exe.bat")
    with pytest.raises(UpdateError):
        up.check()
    publish()
    up.check()
    files["DeskMat-9.1.0-Setup.exe"] = b"XX" + setup[2:]    # swapped after the check
    with pytest.raises(UpdateError, match="damaged"):
        up.download()
    assert not up.folder.exists()
    del files["update.json.sig"]
    with pytest.raises(UpdateError):
        up.check()


def test_oversized_and_unencrypted_downloads_are_refused(release, monkeypatch):
    up, files, publish, setup = release
    files["update.json"] = b"x" * 200_000
    with pytest.raises(UpdateError, match="larger"):
        up.check()
    up.api = "https://api.github.com"                       # a real build never follows http
    with pytest.raises(UpdateError, match="unsafe"):
        up._get("http://127.0.0.1/update.json", 1000)


async def test_builds_without_a_channel_offer_no_updates(comp):  # noqa: F811
    assert parse_version("v1.10.0") > parse_version("1.9.9")
    if not comp.app.updater.supported:
        assert (await comp("GET", "state"))["update"] is None
        await comp("POST", "update/check", expect=400)


def test_release_tool_and_app_agree(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "tools"))
    import release as tool
    monkeypatch.setattr(tool, "CHANNEL", tmp_path / "channel.json")
    tool.init("me/deck", tmp_path / "k.pem", "pw")
    setup = tmp_path / "DeskMat-2.0.0-Setup.exe"
    setup.write_bytes(b"MZ")
    tool.sign(tmp_path / "k.pem", setup, "notes", "pw")
    up = Updater(tmp_path / "u", tmp_path / "channel.json")
    up._key.verify(base64.b64decode((tmp_path / "update.json.sig").read_bytes()),
                   (tmp_path / "update.json").read_bytes())
    with pytest.raises(SystemExit):
        tool.init("me/deck", tmp_path / "k.pem", "pw")           # never overwrites a key


async def test_install_phone_app_reports_problems(comp):  # noqa: F811
    await comp("POST", "phone-app", expect=400)                 # USB is off in this fixture


# ---- adb ---------------------------------------------------------------------------------------------
def test_adb_added_while_running_is_found(monkeypatch, tmp_path):
    from deskmat.server import usb
    real = usb.find_adb
    monkeypatch.setattr(usb, "find_adb", lambda path="": real(path) if (tmp_path / "adb.exe").exists() else None)
    monkeypatch.setattr(usb.AdbReverseWatcher, "_run", lambda self, *a, **k: "List of devices attached\nPHONE1\tdevice\n")
    w = usb.AdbReverseWatcher(8765, str(tmp_path), interval=0.05)       # a folder, not the file
    assert w.status == "adb not found" and "platform-tools" in w.install(tmp_path / "x.apk")
    w.start()
    try:
        (tmp_path / "adb.exe").write_bytes(b"")
        for _ in range(100):
            if w.devices:
                break
            threading.Event().wait(0.05)
        assert w.adb == str(tmp_path / "adb.exe") and w.devices == ["PHONE1"] and "active" in w.status
    finally:
        w.stop()


def test_adb_path_may_be_a_folder(tmp_path):
    from deskmat.server.usb import find_adb
    (tmp_path / "adb.exe").write_bytes(b"")
    assert find_adb(str(tmp_path)) == find_adb(str(tmp_path / "adb.exe")) == str(tmp_path / "adb.exe")


@windows
def test_slow_adb_start_is_not_cut_off(tmp_path):
    """Starting adb's service took 5.2 s on a real PC; a 5 s limit killed it every time."""
    from deskmat.server.usb import AdbReverseWatcher
    (tmp_path / "adb.bat").write_text("@ping -n 8 127.0.0.1 >nul\n@echo PHONE1\tdevice\n")
    w = AdbReverseWatcher(8765)
    w.adb = str(tmp_path / "adb.bat")
    assert w._run("devices").strip() == "PHONE1\tdevice"


def test_adb_failure_is_readable_and_recovers(monkeypatch):
    import subprocess

    from deskmat.server import usb
    working = threading.Event()

    def run(self, *args, **kw):
        if not working.is_set():
            raise subprocess.TimeoutExpired(["adb", *args], 60)
        return "PHONE1\tdevice\n"
    monkeypatch.setattr(usb.AdbReverseWatcher, "_run", run)
    w = usb.AdbReverseWatcher(8765, interval=0.02)
    w.adb, w.devices = "adb", ["PHONE1"]
    w.start()
    try:
        threading.Event().wait(0.3)
        assert "doesn't answer" in w.status and "Command" not in w.status and w.devices == []
        working.set()
        threading.Event().wait(0.5)
        assert w.devices == ["PHONE1"] and "active" in w.status
    finally:
        w.stop()
