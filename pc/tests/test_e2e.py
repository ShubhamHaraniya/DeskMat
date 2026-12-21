"""Full round trip the way the phone does it: pin the cert, pair, connect, press."""
import hashlib
import json
import os
import time

import aiohttp
import pytest

from deskmat.actions import ActionRunner
from deskmat.core.config_store import ConfigStore
from deskmat.platform.dryrun import DryRunPlatform
from deskmat.server import tls
from deskmat.server.app_server import DeckServer
from deskmat.server.auth import DeviceStore, PairingManager


@pytest.fixture
async def env(tmp_path):
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    tls.ensure_certificate(cert, key)
    config = ConfigStore(tmp_path / "config.json")
    config.load()
    platform = DryRunPlatform()
    pairing = PairingManager()
    devices = DeviceStore(tmp_path / "devices.json")
    server = DeckServer(config, devices, pairing, ActionRunner(platform, workers=2),
                        tls.server_ssl_context(cert, key), watch_interval=0.1)
    await server.start("127.0.0.1", 0)
    pin = aiohttp.Fingerprint(hashlib.sha256(tls.cert_der(cert)).digest())
    async with aiohttp.ClientSession() as session:
        yield {"server": server, "platform": platform, "pairing": pairing, "pin": pin,
               "session": session, "base": f"https://127.0.0.1:{server.port}", "config": config,
               "tmp": tmp_path}
    await server.stop()


async def pair(env):
    code = env["pairing"].start()
    async with env["session"].post(f"{env['base']}/api/pair", ssl=env["pin"],
                                   json={"code": code, "deviceId": "test-device-01", "deviceName": "Test"}) as r:
        assert r.status == 200
        return (await r.json())["token"]


async def test_pinned_tls_rejects_wrong_fingerprint(env):
    wrong = aiohttp.Fingerprint(b"\x00" * 32)
    with pytest.raises(aiohttp.ServerFingerprintMismatch):
        async with env["session"].get(f"{env['base']}/api/info", ssl=wrong):
            pass


async def test_pairing_rules(env):
    s, base, pin = env["session"], env["base"], env["pin"]
    body = {"code": "123456", "deviceId": "test-device-01", "deviceName": "T"}
    async with s.post(f"{base}/api/pair", ssl=pin, json=body) as r:
        assert r.status == 403 and (await r.json())["error"] == "pairing_closed"
    code = env["pairing"].start()
    body["code"] = "000000" if code != "000000" else "111111"
    async with s.post(f"{base}/api/pair", ssl=pin, json=body) as r:
        assert (await r.json())["error"] == "wrong_code"
    body["code"], body["deviceId"] = code, "bad id!"
    async with s.post(f"{base}/api/pair", ssl=pin, json=body) as r:
        assert r.status == 400


async def test_full_flow(env):
    token = await pair(env)
    async with env["session"].ws_connect(f"{env['base']}/ws", ssl=env["pin"]) as ws:
        await ws.send_json({"t": "hello", "v": 1, "device": "test-device-01", "token": token, "have": 0})
        welcome = await ws.receive_json(timeout=5)
        assert welcome["t"] == "welcome" and welcome["configSame"] is False
        cfg = await ws.receive_json(timeout=5)
        assert cfg["t"] == "config" and "server" not in cfg["config"]
        assert await ws.receive_json(timeout=5) == {"t": "state", "tiles": {}}
        assert await ws.receive_json(timeout=5) == {"t": "profile", "id": None, "app": None}

        t0 = time.perf_counter()
        await ws.send_json({"t": "press", "id": 1, "tile": "play"})
        ack = await ws.receive_json(timeout=5)
        rtt = (time.perf_counter() - t0) * 1000
        assert ack == {"t": "ack", "id": 1, "ok": True, "ms": ack["ms"], "error": None, "value": None}
        assert rtt < 50, f"round trip {rtt:.1f} ms"

        await ws.send_json({"t": "press", "id": 2, "tile": "play", "trigger": "hold"})
        assert (await ws.receive_json(timeout=5))["ok"]
        await ws.send_json({"t": "press", "id": 3, "tile": "ghost"})
        assert (await ws.receive_json(timeout=5))["ok"] is False
        assert env["platform"].calls == [("media", "play_pause"), ("media", "stop")]

        # A hand edit of config.json is pushed to the phone.
        path = env["tmp"] / "config.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["profiles"][0]["pages"][0]["tiles"][0]["label"] = "Edited"
        path.write_text(json.dumps(data), encoding="utf-8")
        future = time.time() + 5
        os.utime(path, (future, future))
        pushed = await ws.receive_json(timeout=5)
        assert pushed["t"] == "config"
        assert pushed["config"]["profiles"][0]["pages"][0]["tiles"][0]["label"] == "Edited"


async def test_reconnect_with_cached_revision_skips_config(env):
    token = await pair(env)
    rev = env["config"].revision
    async with env["session"].ws_connect(f"{env['base']}/ws", ssl=env["pin"]) as ws:
        await ws.send_json({"t": "hello", "v": 1, "device": "test-device-01", "token": token, "have": rev})
        assert (await ws.receive_json(timeout=5))["configSame"] is True
        assert (await ws.receive_json(timeout=5))["t"] == "state"     # no config message
        assert (await ws.receive_json(timeout=5))["t"] == "profile"
        await ws.send_json({"t": "ping", "ts": 42})
        assert await ws.receive_json(timeout=5) == {"t": "pong", "ts": 42}


async def test_bad_token_and_revoke(env):
    token = await pair(env)
    async with env["session"].ws_connect(f"{env['base']}/ws", ssl=env["pin"]) as ws:
        await ws.send_json({"t": "hello", "v": 1, "device": "test-device-01", "token": "nope"})
        assert (await ws.receive_json(timeout=5))["code"] == "unauthorized"
        await ws.receive(timeout=5)
        assert ws.close_code == 4001

    async with env["session"].ws_connect(f"{env['base']}/ws", ssl=env["pin"]) as ws:
        await ws.send_json({"t": "hello", "v": 1, "device": "test-device-01", "token": token})
        for _ in range(4):  # welcome, config, state, profile
            await ws.receive_json(timeout=5)
        env["server"].devices.remove("test-device-01")
        env["server"].disconnect_device("test-device-01")
        msg = await ws.receive(timeout=5)
        assert msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.CLOSING)
        assert ws.close_code == 4003
