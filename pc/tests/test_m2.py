"""M2: saving layouts from the phone, edit conflicts, deck style validation, custom icons."""
import base64
import hashlib
import io
import json

import aiohttp
import pytest
from PIL import Image

from deskmat.actions import ActionRunner
from deskmat.core.config_store import ConfigError, ConfigStore, ConflictError, validate
from deskmat.core.defaults import default_config
from deskmat.core.icons import IconError, IconStore
from deskmat.platform.dryrun import DryRunPlatform
from deskmat.server import tls
from deskmat.server.app_server import DeckServer, client_view
from deskmat.server.auth import DeviceStore, PairingManager


def png_bytes(size=(600, 300), color=(255, 0, 0, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", size, color).save(buf, format="PNG")
    return buf.getvalue()


# ---- config store -------------------------------------------------------------------------
def test_m1_config_is_upgraded_with_style_defaults(tmp_path):
    cfg = default_config()
    cfg["deck"] = {"haptics": False, "background": "#000000", "tileRadius": 16, "tileSpacing": 8}
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    loaded = ConfigStore(tmp_path / "config.json").load()
    deck = loaded["deck"]
    assert deck["haptics"] is False
    assert "background" not in deck
    assert deck["iconScale"] == 0.40 and deck["theme"]["mode"] == "amoled"
    assert deck["theme"]["custom"]["accent"]


def test_partial_theme_keeps_custom_defaults(tmp_path):
    cfg = default_config()
    cfg["deck"]["theme"] = {"mode": "custom", "custom": {"accent": "#FF0000"}}
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    theme = ConfigStore(tmp_path / "config.json").load()["deck"]["theme"]
    assert theme["mode"] == "custom"
    assert theme["custom"]["accent"] == "#FF0000"
    assert theme["custom"]["background"]


@pytest.mark.parametrize("key,value", [("iconScale", 2.0), ("tileRadius", -1), ("tileAspect", "x"),
                                       ("labelScale", True)])
def test_deck_ranges_validated(key, value):
    cfg = default_config()
    cfg["deck"][key] = value
    assert any(key in e for e in validate(cfg))


def test_bad_theme_mode_rejected():
    cfg = default_config()
    cfg["deck"]["theme"]["mode"] = "neon"
    assert any("theme.mode" in e for e in validate(cfg))


def test_save_from_client_keeps_server_section_and_detects_conflicts(tmp_path):
    store = ConfigStore(tmp_path / "config.json")
    cfg = store.load()
    cfg["server"]["port"] = 9999
    store.save(cfg)
    rev = store.revision

    edited = client_view(store.get())
    edited["profiles"][0]["pages"][0]["tiles"][0]["label"] = "From phone"
    saved = store.save_from_client(edited, rev)
    assert saved["server"]["port"] == 9999
    assert saved["revision"] == rev + 1
    assert store.find_tile("prev")["label"] == "From phone"

    with pytest.raises(ConflictError):
        store.save_from_client(edited, rev)          # stale base revision
    assert store.save_from_client(edited, rev, force=True)["revision"] == rev + 2

    edited["activeProfile"] = "missing"
    with pytest.raises(ConfigError):
        store.save_from_client(edited, store.revision)


# ---- icons ----------------------------------------------------------------------------------
def test_icon_store_resizes_dedupes_and_rejects_junk(tmp_path):
    icons = IconStore(tmp_path)
    name = icons.put(png_bytes())
    assert name.endswith(".png") and len(name) == 24
    assert icons.put(png_bytes()) == name                     # same picture, same name
    with Image.open(io.BytesIO(icons.get(name))) as img:
        assert max(img.size) == 256
    with pytest.raises(IconError):
        icons.put(b"definitely not an image")
    for bad in ("../config.json", "ABC.png", "x" * 20 + ".png"):
        with pytest.raises(IconError):
            icons.get(bad)


# ---- over the wire ----------------------------------------------------------------------------
@pytest.fixture
async def conn(tmp_path):
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    tls.ensure_certificate(cert, key)
    config = ConfigStore(tmp_path / "config.json")
    config.load()
    devices = DeviceStore(tmp_path / "devices.json")
    token_a = devices.add("phone-a-000001", "A")
    token_b = devices.add("phone-b-000001", "B")
    server = DeckServer(config, devices, PairingManager(), ActionRunner(DryRunPlatform(), workers=1),
                        tls.server_ssl_context(cert, key), icons=IconStore(tmp_path / "icons"))
    await server.start("127.0.0.1", 0)
    pin = aiohttp.Fingerprint(hashlib.sha256(tls.cert_der(cert)).digest())
    url = f"https://127.0.0.1:{server.port}/ws"
    async with aiohttp.ClientSession() as s:
        async def open_ws(dev, token):
            ws = await s.ws_connect(url, ssl=pin)
            await ws.send_json({"t": "hello", "v": 1, "device": dev, "token": token, "have": 0})
            await ws.receive_json(timeout=5)
            cfg = await ws.receive_json(timeout=5)
            await ws.receive_json(timeout=5)  # state
            await ws.receive_json(timeout=5)  # profile
            return ws, cfg
        a, cfg_a = await open_ws("phone-a-000001", token_a)
        b, _ = await open_ws("phone-b-000001", token_b)
        yield {"a": a, "b": b, "cfg": cfg_a, "store": config}
        await a.close()
        await b.close()
    await server.stop()


async def test_config_put_saves_and_pushes_to_all_phones(conn):
    a, b, cfg = conn["a"], conn["b"], conn["cfg"]
    new = cfg["config"]
    new["deck"]["iconScale"] = 0.55
    new["profiles"][0]["pages"][0]["rows"] = 4
    await a.send_json({"t": "config.put", "id": 7, "base": cfg["revision"], "config": new})
    result = await a.receive_json(timeout=5)
    assert result == {"t": "config.result", "id": 7, "ok": True, "revision": cfg["revision"] + 1}
    for ws in (a, b):
        pushed = await ws.receive_json(timeout=5)
        assert pushed["t"] == "config" and pushed["config"]["deck"]["iconScale"] == 0.55
    assert conn["store"].get()["server"]["port"] == 8765


async def test_config_put_conflict_and_invalid(conn):
    a, cfg = conn["a"], conn["cfg"]
    await a.send_json({"t": "config.put", "id": 1, "base": cfg["revision"] - 1, "config": cfg["config"]})
    r = await a.receive_json(timeout=5)
    assert r["ok"] is False and r["code"] == "conflict" and r["revision"] == cfg["revision"]

    bad = cfg["config"]
    bad["profiles"][0]["pages"][0]["tiles"][0]["col"] = 40
    await a.send_json({"t": "config.put", "id": 2, "base": cfg["revision"], "config": bad})
    r = await a.receive_json(timeout=5)
    assert r["ok"] is False and r["code"] == "invalid" and "does not fit" in r["error"]


async def test_icon_upload_and_download(conn):
    a = conn["a"]
    await a.send_json({"t": "icon.put", "id": 3, "data": base64.b64encode(png_bytes()).decode()})
    saved = await a.receive_json(timeout=5)
    assert saved["ok"] and saved["icon"].startswith("img:")
    name = saved["icon"][4:]
    await a.send_json({"t": "icon.get", "id": 4, "name": name})
    got = await a.receive_json(timeout=5)
    assert got["ok"] and got["name"] == name
    with Image.open(io.BytesIO(base64.b64decode(got["data"]))) as img:
        assert img.format == "PNG"

    await a.send_json({"t": "icon.put", "id": 5, "data": "!!!not base64"})
    assert (await a.receive_json(timeout=5))["ok"] is False
    await a.send_json({"t": "icon.get", "id": 6, "name": "../devices.json"})
    assert (await a.receive_json(timeout=5))["ok"] is False
