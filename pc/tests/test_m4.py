"""M4: macros, text, scripts, window/system actions, toggles, double tap, automatic profiles."""
import asyncio
import hashlib
import sys

import aiohttp
import pytest

from deskmat.actions import ActionRunner, registered_types
from deskmat.actions.advanced import toggle_branch
from deskmat.actions.registry import ActionError
from deskmat.core.config_store import ConfigStore, validate
from deskmat.core.defaults import default_config
from deskmat.platform.dryrun import DryRunPlatform
from deskmat.server import tls
from deskmat.server.app_server import DeckServer
from deskmat.server.auth import DeviceStore, PairingManager
from deskmat.server.live import TileStates, profile_for_app, toggle_tiles


def make():
    p = DryRunPlatform()
    return p, ActionRunner(p, workers=1)


def test_new_types_registered():
    assert {"multi", "delay", "text", "script", "window", "system", "toggle", "folder", "back",
            "profile"} <= set(registered_types())


# ---- multi ---------------------------------------------------------------------------------------
def test_multi_runs_steps_in_order_with_delay():
    p, r = make()
    res = r.run_sync({"type": "multi", "steps": [
        {"type": "hotkey", "keys": ["ctrl", "c"]},
        {"type": "delay", "ms": 50},
        {"type": "text", "text": "hi", "enter": True},
        {"type": "media", "op": "next"},
    ]})
    assert res.ok, res.error
    assert res.ms >= 50
    assert p.calls == [("hotkey", ("ctrl", "c")), ("type_text", "hi\n"), ("media", "next")]


def test_multi_stops_on_error_unless_told_not_to():
    p, r = make()
    steps = [{"type": "media", "op": "next"}, {"type": "media", "op": "nope"}, {"type": "media", "op": "prev"}]
    res = r.run_sync({"type": "multi", "steps": steps})
    assert not res.ok and res.error.startswith("step 2:")
    assert p.calls == [("media", "next")]
    p.calls.clear()
    res = r.run_sync({"type": "multi", "steps": steps, "stopOnError": False})
    assert not res.ok and "step 2" in res.error
    assert p.calls == [("media", "next"), ("media", "prev")]


def test_multi_limits():
    _, r = make()
    nested = {"type": "media", "op": "next"}
    for _ in range(6):
        nested = {"type": "multi", "steps": [nested]}
    assert "nested" in r.run_sync(nested).error
    assert not r.run_sync({"type": "multi", "steps": []}).ok
    assert not r.run_sync({"type": "multi", "steps": [{"type": "delay", "ms": 0}] * 51}).ok
    assert not r.run_sync({"type": "delay", "ms": 20_000}).ok


# ---- text / window / system ------------------------------------------------------------------------
def test_text_window_system_validation():
    p, r = make()
    assert not r.run_sync({"type": "text", "text": ""}).ok
    assert not r.run_sync({"type": "text", "text": "x" * 5001}).ok
    assert r.run_sync({"type": "window", "op": "minimize"}).ok
    assert r.run_sync({"type": "window", "op": "focus", "app": "spotify.exe"}).ok
    assert not r.run_sync({"type": "window", "op": "explode"}).ok
    assert r.run_sync({"type": "system", "op": "shutdown", "delay": 30}).ok
    assert not r.run_sync({"type": "system", "op": "format_c"}).ok
    assert not r.run_sync({"type": "system", "op": "restart", "delay": 9999}).ok
    assert ("window", "focus", "spotify.exe") in p.calls and ("system", "shutdown", 30) in p.calls


def test_window_focus_launches_when_not_running():
    p, r = make()
    p.window = lambda op, app: False  # nothing open
    res = r.run_sync({"type": "window", "op": "focus", "app": "spotify.exe", "launch": "spotify"})
    assert res.ok
    assert p.calls[-1][0] == "launch"
    assert "no window" in r.run_sync({"type": "window", "op": "close", "app": "spotify.exe"}).error


def test_phone_only_types_are_refused_on_pc():
    _, r = make()
    assert "phone" in r.run_sync({"type": "folder", "page": "x"}).error


# ---- scripts (really run) ------------------------------------------------------------------------------
def test_script_python_wait_returns_output():
    _, r = make()
    res = r.run_sync({"type": "script", "shell": "python", "code": "print(6*7)", "wait": True})
    assert res.ok, res.error
    assert res.value == {"exit": 0, "output": "42"}


def test_script_failure_and_timeout():
    _, r = make()
    res = r.run_sync({"type": "script", "shell": "python", "code": "import sys; print('bad'); sys.exit(3)",
                      "wait": True})
    assert not res.ok and "exit 3" in res.error and "bad" in res.error
    res = r.run_sync({"type": "script", "shell": "python", "code": "import time; time.sleep(5)",
                      "wait": True, "timeout": 1})
    assert not res.ok and "after 1 s" in res.error


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell and cmd are Windows shells")
def test_script_powershell_and_cmd_files(tmp_path):
    _, r = make()
    res = r.run_sync({"type": "script", "shell": "powershell", "code": "Write-Output (2+3)", "wait": True})
    assert res.ok and res.value["output"] == "5", res.error
    bat = tmp_path / "x.bat"
    bat.write_text("@echo off\r\necho from-bat\r\n")
    res = r.run_sync({"type": "script", "path": str(bat), "wait": True})
    assert res.ok and res.value["output"] == "from-bat", res.error


def test_script_validation(tmp_path):
    _, r = make()
    assert not r.run_sync({"type": "script"}).ok
    assert not r.run_sync({"type": "script", "shell": "bash", "code": "ls"}).ok
    assert not r.run_sync({"type": "script", "path": str(tmp_path / "missing.ps1")}).ok
    exe = tmp_path / "x.exe"
    exe.write_bytes(b"")
    assert "launch" in r.run_sync({"type": "script", "path": str(exe)}).error
    started = r.run_sync({"type": "script", "shell": "python", "code": "pass"})   # fire and forget
    assert started.ok and started.value is None


# ---- toggles -----------------------------------------------------------------------------------------
def test_toggle_branch():
    on = {"type": "media", "op": "play_pause"}
    assert toggle_branch({"type": "toggle", "on": on, "off": {"type": "media", "op": "stop"}}, False) == on
    assert toggle_branch({"type": "toggle", "sense": "mute"}, True) == {"type": "volume", "op": "unmute"}
    with pytest.raises(ActionError):
        toggle_branch({"type": "toggle", "on": on}, True)            # no 'off'
    with pytest.raises(ActionError):
        toggle_branch({"type": "toggle", "sense": "wifi"}, False)
    with pytest.raises(ActionError):
        toggle_branch({"type": "toggle", "on": {"type": "toggle"}}, False)


def test_tile_states_persist(tmp_path):
    s = TileStates(tmp_path / "states.json")
    assert s.get("a") is False
    assert s.set("a", True) and not s.set("a", True)
    s.set("b", False)
    again = TileStates(tmp_path / "states.json")
    assert again.snapshot() == {"a": True, "b": False}
    again.prune({"a"})
    assert TileStates(tmp_path / "states.json").snapshot() == {"a": True}


# ---- profiles and config -------------------------------------------------------------------------------
def two_profiles():
    cfg = default_config()
    work = {"id": "obs", "name": "Streaming", "apps": ["obs64.exe", "Streamlabs"],
            "pages": [{"id": "obsmain", "rows": 2, "cols": 2, "tiles": [
                {"id": "rec", "row": 0, "col": 0, "label": "Record",
                 "action": {"type": "toggle", "on": {"type": "hotkey", "keys": ["ctrl", "f9"]},
                            "off": {"type": "hotkey", "keys": ["ctrl", "f10"]}}},
                {"id": "spk", "row": 0, "col": 1, "label": "Mute", "confirm": False,
                 "action": {"type": "toggle", "sense": "mute"}},
                {"id": "dbl", "row": 1, "col": 0, "action": {"type": "media", "op": "next"},
                 "doubleAction": {"type": "media", "op": "prev"}},
            ]},
                {"id": "folder1", "rows": 1, "cols": 1, "folder": True, "tiles": []}]}
    cfg["profiles"].append(work)
    return cfg


def test_profile_for_app():
    cfg = two_profiles()
    assert profile_for_app(cfg, "obs64.exe") == "obs"
    assert profile_for_app(cfg, "OBS64.EXE".lower()) == "obs"
    assert profile_for_app(cfg, "streamlabs.exe") == "obs"     # ".exe" may be left out
    assert profile_for_app(cfg, "chrome.exe") is None
    assert profile_for_app(cfg, None) is None
    assert set(toggle_tiles(cfg)) == {"rec", "spk", "mute", "mic"}   # + the default deck's two


def test_m4_config_validation():
    cfg = two_profiles()
    assert validate(cfg) == []
    bad = two_profiles()
    bad["profiles"][1]["apps"] = "obs64.exe"
    bad["profiles"][1]["pages"][0]["tiles"][0]["confirm"] = "yes"
    bad["profiles"][1]["pages"][0]["tiles"][2]["doubleAction"] = "prev"
    bad["profiles"][1]["pages"][1]["folder"] = 1
    errors = " | ".join(validate(bad))
    for word in ("'apps'", "'confirm'", "'doubleAction'", "'folder'"):
        assert word in errors
    dup = two_profiles()
    dup["profiles"][1]["id"] = "default"
    assert any("used twice" in e for e in validate(dup))


# ---- over the wire --------------------------------------------------------------------------------------
@pytest.fixture
async def m4(tmp_path):
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    tls.ensure_certificate(cert, key)
    store = ConfigStore(tmp_path / "config.json")
    store.load()
    store.save(two_profiles())
    devices = DeviceStore(tmp_path / "devices.json")
    token = devices.add("phone-a-000001", "A")
    platform = DryRunPlatform()
    server = DeckServer(store, devices, PairingManager(), ActionRunner(platform, workers=2),
                        tls.server_ssl_context(cert, key), states=TileStates(tmp_path / "states.json"),
                        live_interval=0.1)
    await server.start("127.0.0.1", 0)
    pin = aiohttp.Fingerprint(hashlib.sha256(tls.cert_der(cert)).digest())
    async with aiohttp.ClientSession() as s:
        ws = await s.ws_connect(f"https://127.0.0.1:{server.port}/ws", ssl=pin)
        await ws.send_json({"t": "hello", "v": 1, "device": "phone-a-000001", "token": token,
                            "have": store.revision})
        assert (await ws.receive_json(timeout=5))["t"] == "welcome"
        assert (await ws.receive_json(timeout=5)) == {"t": "state", "tiles": {}}
        assert (await ws.receive_json(timeout=5))["t"] == "profile"
        yield {"ws": ws, "platform": platform, "server": server}
        await ws.close()
    await server.stop()


async def next_of(ws, t):
    while True:
        msg = await ws.receive_json(timeout=5)
        if msg["t"] == t:
            return msg


async def test_toggle_flips_and_broadcasts_state(m4):
    ws, p = m4["ws"], m4["platform"]
    await ws.send_json({"t": "press", "id": 1, "tile": "rec"})
    assert (await next_of(ws, "state"))["tiles"]["rec"] is True
    ack = await next_of(ws, "ack")
    assert ack["ok"] and ack["value"] == {"on": True}
    await ws.send_json({"t": "press", "id": 2, "tile": "rec"})
    assert (await next_of(ws, "state"))["tiles"]["rec"] is False
    assert [c for c in p.calls if c[0] == "hotkey"] == [("hotkey", ("ctrl", "f9")), ("hotkey", ("ctrl", "f10"))]


async def test_sensed_toggle_follows_real_state(m4):
    ws, p = m4["ws"], m4["platform"]
    p.senses["mute"] = True            # muted from the keyboard, not from the phone
    msg = await next_of(ws, "state")   # the live watcher notices within a few ticks
    assert msg["tiles"]["spk"] is True
    await ws.send_json({"t": "press", "id": 5, "tile": "spk"})
    ack = await next_of(ws, "ack")
    assert ack["ok"]
    assert ("volume", "unmute", 5, None) in p.calls   # it was muted, so the press unmutes


async def test_double_tap_runs_double_action(m4):
    ws, p = m4["ws"], m4["platform"]
    await ws.send_json({"t": "press", "id": 7, "tile": "dbl", "trigger": "double"})
    assert (await next_of(ws, "ack"))["ok"]
    await ws.send_json({"t": "press", "id": 8, "tile": "dbl"})
    assert (await next_of(ws, "ack"))["ok"]
    assert p.calls[-2:] == [("media", "prev"), ("media", "next")]


async def test_foreground_app_switches_profile(m4):
    ws, p = m4["ws"], m4["platform"]
    p.foreground = "obs64.exe"
    msg = await next_of(ws, "profile")
    assert msg == {"t": "profile", "id": "obs", "app": "obs64.exe"}
    p.foreground = "explorer.exe"      # the desktop/taskbar doesn't change anything
    await asyncio.sleep(0.4)
    p.foreground = "chrome.exe"
    msg = await next_of(ws, "profile")
    assert msg["id"] is None and msg["app"] == "chrome.exe"
