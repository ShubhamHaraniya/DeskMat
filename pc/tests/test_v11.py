"""DeskMat 1.1: fixes from the review and the new features, PC side."""
import asyncio
import hashlib
import io
import json
import socket
import sys
import threading
import time
import zipfile

import aiohttp
import pytest
from PIL import Image
from test_m5 import comp  # noqa: F401  (fixture)

from deskmat.actions import ActionRunner, registered_types
from deskmat.actions.advanced import _script_command
from deskmat.actions.catalog import builtin_catalog
from deskmat.actions.registry import json_safe
from deskmat.companion import backup
from deskmat.core import paths, recorder, streamdeck, templates
from deskmat.core.config_store import ConfigError, ConfigStore, checked
from deskmat.core.defaults import default_config
from deskmat.core.icon_packs import IconPacks
from deskmat.core.icons import IconStore
from deskmat.core.variables import Variables, fill
from deskmat.platform.dryrun import DryRunPlatform
from deskmat.server import approvals, discovery, tls, usb
from deskmat.server.app_server import DeckServer
from deskmat.server.auth import DeviceStore, PairingManager
from deskmat.server.history import History
from deskmat.server.live import profile_for_app
from deskmat.server.live_tiles import parse_script_output
from deskmat.vitals.sources import parse_lhm

PY = sys.executable


def make(tmp_path=None):
    p = DryRunPlatform()
    v = Variables(tmp_path / "vars.json" if tmp_path else None)
    return p, ActionRunner(p, workers=2, variables=v), v


# ---- new actions ----------------------------------------------------------------------------------
def test_new_action_types_are_registered():
    assert {"mouse", "clipboard", "audio_device", "app_volume", "brightness", "set_var", "if", "stop_all",
            "timer", "stopwatch", "counter"} <= set(registered_types())


def test_mouse_clipboard_audio_brightness():
    p, r, _ = make()
    assert r.run_sync({"type": "mouse", "op": "click", "x": 10, "y": 20}).ok
    assert r.run_sync({"type": "mouse", "op": "scroll", "amount": -2}).ok
    assert not r.run_sync({"type": "mouse", "op": "move"}).ok                       # needs x and y
    assert not r.run_sync({"type": "mouse", "op": "fly"}).ok
    assert ("mouse", "click", 10, 20, 0, "left") in p.calls and ("mouse", "scroll", None, None, -2, "left") in p.calls

    assert r.run_sync({"type": "clipboard", "op": "paste", "text": "hi"}).ok
    assert p.calls[-2:] == [("clipboard_set", "hi"), ("hotkey", ("ctrl", "v"))]
    res = r.run_sync({"type": "clipboard", "op": "from_phone"}, data={"clipboard": "from phone"})
    assert res.ok and p.clipboard == "from phone"
    assert r.run_sync({"type": "clipboard", "op": "to_phone"}).value == {"clipboard": "from phone"}
    assert not r.run_sync({"type": "clipboard", "op": "from_phone"}).ok               # phone sent nothing

    res = r.run_sync({"type": "audio_device", "kind": "output", "device": ""})       # the next one
    assert res.ok and res.value == "Headset (USB)" and p.devices["output"][1]["default"]
    assert r.run_sync({"type": "audio_device", "device": "speak"}).value == "Speakers (Realtek)"
    assert "Found:" in r.run_sync({"type": "audio_device", "device": "tv"}).error

    assert r.run_sync({"type": "app_volume", "app": "Spotify.exe", "op": "set", "value": 30}).value == 30
    assert r.run_sync({"type": "app_volume", "app": "spotify.exe", "op": "down", "step": 10}).value == 20
    assert not r.run_sync({"type": "app_volume", "app": "", "op": "up"}).ok
    assert r.run_sync({"type": "brightness", "op": "down", "step": 20}).value == 50
    assert not r.run_sync({"type": "brightness", "op": "set"}).ok


def test_hotkey_hold_and_scan_codes():
    p, r, _ = make()
    assert r.run_sync({"type": "hotkey", "keys": ["w"], "hold": 500, "scancode": True}).ok
    assert p.calls[-1] == ("hotkey", ("w",), 500, True)
    assert r.run_sync({"type": "hotkey", "keys": ["a"]}).ok and p.calls[-1] == ("hotkey", ("a",))
    assert not r.run_sync({"type": "hotkey", "keys": ["a"], "hold": 9999}).ok


def test_variables_and_conditions(tmp_path):
    p, r, v = make(tmp_path)
    assert r.run_sync({"type": "set_var", "name": "count", "op": "add", "value": 2}).ok
    assert r.run_sync({"type": "set_var", "name": "count", "op": "add", "value": 1.5}).ok
    assert v.get("count") == 3.5
    assert r.run_sync({"type": "set_var", "name": "live", "op": "toggle"}).ok and v.get("live") is True
    assert not r.run_sync({"type": "set_var", "name": "1bad", "value": 1}).ok
    assert Variables(tmp_path / "vars.json").get("count") == 3.5                     # saved
    then, other = {"type": "media", "op": "next"}, {"type": "media", "op": "prev"}
    for cond, want in (({"var": "count", "is": ">", "value": 3}, "next"), ({"var": "count", "is": "==", "value": "3.5"},
                       "next"), ({"var": "live", "is": "is_off"}, "prev"), ({"var": "nope", "is": "<", "value": 1}, "next")):
        p.calls.clear()
        assert r.run_sync({"type": "if", "if": cond, "then": then, "else": other}).ok
        assert p.calls == [("media", want)], cond
    p.foreground, p.title = "obs64.exe", "OBS 30 - Scenes"
    assert r.run_sync({"type": "if", "if": {"app": "obs64"}, "then": then}).ok and p.calls[-1] == ("media", "next")
    assert r.run_sync({"type": "if", "if": {"title": "*scenes"}, "then": other}).ok and p.calls[-1] == ("media", "prev")
    assert not r.run_sync({"type": "if", "if": {"nothing": 1}, "then": then}).ok
    assert fill("Count: {count}, {live}, {missing}", v.snapshot()) == "Count: 3.5, on, {missing}"


def test_values_sent_to_the_phone_are_always_json():
    assert json_safe(b"\x00\x01") == "(2 bytes)"
    assert json_safe({"a": object()}).startswith("{'a': <object")
    assert len(json_safe("x" * 50_000)) <= 20_001
    assert json_safe({"ok": [1, 2]}) == {"ok": [1, 2]}


def test_macros_can_be_stopped_and_time_out():
    p, r, _ = make()
    cancel = threading.Event()
    threading.Timer(0.2, cancel.set).start()
    t0 = time.monotonic()
    res = r.run_sync({"type": "multi", "steps": [{"type": "delay", "ms": 10000}, {"type": "media", "op": "next"}]},
                     cancel=cancel)
    assert not res.ok and res.error == "Stopped" and time.monotonic() - t0 < 2 and p.calls == []
    res = r.run_sync({"type": "delay", "ms": 5000}, timeout=0.2)
    assert not res.ok and "took too long" in res.error


def test_a_waiting_script_and_its_children_are_stopped(tmp_path):
    _, r, _ = make()
    script = tmp_path / "slow.py"
    script.write_text("import subprocess, sys, time\nsubprocess.Popen([sys.executable, '-c', 'import time; "
                      "time.sleep(30)'])\ntime.sleep(30)\n", encoding="utf-8")
    cancel = threading.Event()
    threading.Timer(0.5, cancel.set).start()
    t0 = time.monotonic()
    res = r.run_sync({"type": "script", "path": str(script), "wait": True, "timeout": 60}, cancel=cancel)
    assert res.error == "Stopped" and time.monotonic() - t0 < 5
    res = r.run_sync({"type": "script", "shell": "python", "code": "print('done')", "wait": True})
    assert res.ok and res.value["output"] == "done"


def test_multi_line_cmd_runs_as_a_batch_file():
    cmd = _script_command({"shell": "cmd", "code": "if 1==1 (\n  echo yes\n)"})
    assert cmd[-1].endswith(".cmd") and "if 1==1 (" in open(cmd[-1], encoding="utf-8").read()
    assert _script_command({"shell": "cmd", "code": "echo one"})[-1] == "echo one"


def test_catalog_describes_new_actions_like_plugins():
    cat = builtin_catalog()
    types = {c["type"] for c in cat}
    assert {"mouse", "clipboard", "app_volume", "timer"} <= types and all(c["plugin"] == "DeskMat" for c in cat)
    assert all({"key", "label", "kind"} <= set(f) for c in cat for f in c["fields"])


# ---- config checks match the phone ------------------------------------------------------------------
@pytest.mark.parametrize("change, message", [
    (lambda c: c["profiles"][0]["pages"][0].pop("id"), "needs a string 'id'"),
    (lambda c: c["profiles"][0]["pages"][1].update(id="main"), "page id 'main' is used twice"),
    (lambda c: c["profiles"][0]["pages"][0]["tiles"][0].update(label=5), "'label' must be text"),
    (lambda c: c["profiles"][0]["pages"][0]["tiles"][0].update(borderWidth=1.5), "'borderWidth' must be a whole"),
    (lambda c: c["profiles"][0]["pages"][0]["tiles"][0].update(bold="yes"), "'bold' must be true or false"),
    (lambda c: c["profiles"][0]["pages"][0]["tiles"][0].update(widget={"type": "slider", "control": "fan"}), "control"),
    (lambda c: c["profiles"][0]["pages"][0]["tiles"][0].update(live={"source": "var"}), "needs a 'name'"),
    (lambda c: c["profiles"][0].update(titles="YouTube"), "'titles' must be a list"),
    (lambda c: c["profiles"][0]["pages"][0].update(portrait={"rows": 2, "cols": 2, "place": {"prev": [1, 1, 2, 1]}}),
     "does not fit in the portrait"),
    (lambda c: c["deck"].update(tileRadius=3.5), "deck: 'tileRadius' must be a whole"),
])
def test_configs_the_phone_cannot_read_are_refused(change, message):
    cfg = default_config()
    change(cfg)
    with pytest.raises(ConfigError, match=message):
        checked(cfg)


def test_new_fields_are_accepted():
    cfg = default_config()
    t = cfg["profiles"][0]["pages"][0]["tiles"]
    t[0]["live"] = {"source": "now_playing"}
    t[1]["widget"] = {"type": "slider", "control": "app_volume", "app": "spotify.exe"}
    t[2]["widget"] = {"type": "clock", "format": "HH:mm"}
    t[3]["iconScale"] = None
    cfg["profiles"][0]["titles"] = ["*YouTube*"]
    cfg["profiles"][0]["pages"][0]["portrait"] = {"rows": 5, "cols": 3, "place": {"prev": [0, 0, 1, 1]}}
    checked(cfg)
    for tpl in templates.templates():                         # every template is a valid page
        cfg["profiles"][0]["pages"].append(tpl["page"])
    checked(cfg)


def test_profiles_follow_window_titles():
    cfg = {"profiles": [{"id": "yt", "titles": ["*YouTube*"]}, {"id": "obs", "apps": ["obs64.exe"]},
                        {"id": "chrome_meet", "apps": ["chrome.exe"], "titles": ["Meet -"]},
                        {"id": "store", "apps": ["calculatorapp.exe"]}]}
    assert profile_for_app(cfg, "firefox.exe", "Lofi - YouTube — Mozilla Firefox") == "yt"
    assert profile_for_app(cfg, "obs64.exe", "OBS") == "obs"
    assert profile_for_app(cfg, "chrome.exe", "Meet - abc-defg") == "chrome_meet"
    assert profile_for_app(cfg, "chrome.exe", "Gmail") is None
    assert profile_for_app(cfg, "calculatorapp.exe", "Calculator") == "store"


def test_lhm_reads_amd_and_intel_graphics():
    data = {"Children": [{"Text": "PC", "Children": [
        {"Text": "Radeon", "HardwareId": "/gpu-amd/0", "Children": [
            {"Text": "Load", "Children": [{"Text": "GPU Core", "Value": "37 %", "Type": "Load"}]},
            {"Text": "Temps", "Children": [{"Text": "GPU Core", "Value": "55.0 °C", "Type": "Temperature"}]},
            {"Text": "Data", "Children": [{"Text": "GPU Memory Used", "Value": "2048 MB", "Type": "SmallData"}]}]},
        {"Text": "NVIDIA", "HardwareId": "/gpu-nvidia/0", "Children": [
            {"Text": "Load", "Children": [{"Text": "GPU Core", "Value": "99 %", "Type": "Load"}]}]}]}]}
    v = parse_lhm(data)
    assert v == {"gpu.usage": 37.0, "gpu.temp": 55.0, "gpu.mem.used": 2048 * 1024 * 1024}


# ---- backups, packs, Stream Deck, recorder, templates --------------------------------------------------
def test_backup_import_renames_pages_and_folder_buttons():
    cur = {k: v for k, v in default_config().items() if k != "server"}
    incoming = json.loads(json.dumps(default_config()["profiles"]))
    merged = backup.merge_profiles(cur, incoming)
    checked({**merged, "server": default_config()["server"]})
    new = merged["profiles"][1]
    assert {pg["id"] for pg in new["pages"]}.isdisjoint({pg["id"] for pg in merged["profiles"][0]["pages"]})
    power_btn = next(t for pg in new["pages"] for t in pg["tiles"] if t["action"].get("type") == "folder")
    assert power_btn["action"]["page"] in {pg["id"] for pg in new["pages"]}


def test_backup_warning_counts_everything_that_runs():
    cfg = default_config()
    d = backup.describe(cfg, {})
    assert d["power"] >= 4 and d["typing"] >= 3 and d["launches"] >= 3 and d["links"] == 0   # ms-settings: is safe
    cfg["profiles"][0]["pages"][0]["tiles"][0]["live"] = {"source": "script", "code": "x"}
    cfg["profiles"][0]["pages"][0]["tiles"][1]["action"] = {"type": "open_url", "url": "search-ms:query=x"}
    d = backup.describe(cfg, {})
    assert d["scripts"] == 1 and d["links"] == 1


def png(color="red"):
    buf = io.BytesIO()
    Image.new("RGB", (30, 30), color).save(buf, "PNG")
    return buf.getvalue()


def test_icon_packs_and_unused_pictures(tmp_path):
    icons = IconStore(tmp_path / "icons")
    packs = IconPacks(tmp_path / "packs.json", icons)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("pack/play_icon.png", png("red"))
        z.writestr("pack/stop.png", png("blue"))
        z.writestr("readme.txt", "hi")
        z.writestr("__MACOSX/._x.png", b"junk")
    r = packs.add("My pack", buf.getvalue())
    assert r == {"name": "My pack", "added": 2, "skipped": 0}
    assert [i["label"] for i in packs.list()["My pack"]] == ["play icon", "stop"]
    assert packs.add("My pack", buf.getvalue())["name"] == "My pack 2"
    lone = icons.put(png("green"))
    cfg = default_config()
    assert icons.unused(cfg, packs.all_names()) == [lone]
    assert icons.remove([lone]) == 1 and icons.unused(cfg, packs.all_names()) == []
    with pytest.raises(Exception, match="not a .zip"):
        packs.add("x", b"nope")


def streamdeck_file():
    buf = io.BytesIO()
    main = {"Name": "Main", "Device": {"Model": "20GAA9901"}, "Actions": {
        "0,0": {"UUID": "com.elgato.streamdeck.system.website", "Settings": {"path": "github.com"},
                "States": [{"Title": "GitHub", "Image": "Images/gh.png"}], "State": 0},
        "1,0": {"UUID": "com.elgato.streamdeck.system.hotkey", "Settings": {"Hotkeys": [
            {"KeyCtrl": True, "KeyShift": True, "VKeyCode": 0x1B}]}, "States": [{"Title": "Task Mgr"}]},
        "2,0": {"UUID": "com.elgato.streamdeck.system.multimedia", "Settings": {"actionIdx": 1}, "States": [{}]},
        "3,0": {"UUID": "com.elgato.streamdeck.profile.openchild",
                "Settings": {"ProfileUUID": "CHILD-1"}, "States": [{"Title": "More"}]},
        "4,2": {"UUID": "com.elgato.streamdeck.system.text", "Settings": {"pastedText": "hello", "isSendingEnter": True},
                "States": [{}]},
        "0,1": {"UUID": "com.voicemod.toggle", "Name": "Voicemod", "States": [{"Title": ""}]},
    }}
    child = {"Name": "More", "Controllers": [{"Type": "Keypad", "Actions": {
        "0,0": {"UUID": "com.elgato.streamdeck.profile.backtoparent", "States": [{}]},
        "1,0": {"UUID": "com.elgato.streamdeck.system.open", "Settings": {"path": "C:\\\\Tools\\\\app.exe"},
                "States": [{"Title": "App"}]}}}]}
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Profile.sdProfile/manifest.json", json.dumps(main))
        z.writestr("Profile.sdProfile/Images/gh.png", png())
        z.writestr("Profile.sdProfile/Profiles/CHILD-1.sdProfile/manifest.json", json.dumps(child))
    return buf.getvalue()


def test_stream_deck_profile_import(tmp_path):
    prof = streamdeck.read_profile(streamdeck_file(), IconStore(tmp_path / "icons"))
    stats = prof.pop("_stats")
    assert stats == {"tiles": 8, "notImported": 1, "pages": 2}
    main, child = prof["pages"]
    assert (main["rows"], main["cols"]) == (3, 5) and child.get("folder") is True
    by = {t["label"]: t for t in main["tiles"]}
    assert by["GitHub"]["action"] == {"type": "open_url", "url": "https://github.com"} and by["GitHub"]["icon"]
    assert by["Task Mgr"]["action"] == {"type": "hotkey", "keys": ["ctrl", "shift", "esc"]}
    assert by["More"]["action"] == {"type": "folder", "page": child["id"]}
    assert "not imported: Voicemod" in [t["label"] for t in main["tiles"]]
    cur = {k: v for k, v in default_config().items() if k != "server"}
    checked({**backup.merge_profiles(cur, [prof]), "server": default_config()["server"]})
    with pytest.raises(streamdeck.ImportError_):
        streamdeck.read_profile(b"junk", IconStore(tmp_path / "icons"))


def test_recorded_keys_become_macro_steps():
    ev = [(0, "win", True, ""), (0.05, "r", True, "r"), (0.12, "win", False, ""), (0.9, "n", True, "n"),
          (1.0, "shift", True, ""), (1.05, "t", True, "T"), (1.06, "shift", False, ""), (1.1, "enter", True, "\r"),
          (1.5, "ctrl", True, ""), (1.55, "s", True, "\x13"), (1.6, "ctrl", False, "")]
    assert recorder.to_steps(ev) == [{"type": "hotkey", "keys": ["win", "r"]}, {"type": "delay", "ms": 850},
                                     {"type": "text", "text": "nT\n"}, {"type": "delay", "ms": 450},
                                     {"type": "hotkey", "keys": ["ctrl", "s"]}]


# ---- first start, adb ---------------------------------------------------------------------------------
def test_deck_comes_over_from_deckpad_pro(tmp_path):
    old, new = tmp_path / "DeckPadPro", tmp_path / "DeskMat"
    (old / "icons").mkdir(parents=True)
    (old / "config.json").write_text("{}", encoding="utf-8")
    (old / "icons" / "a.png").write_bytes(b"x")
    (old / "devices.json").write_text("{}", encoding="utf-8")
    assert paths.migrate_from_deckpad(new) == ["config.json", "icons"]
    assert (new / "icons" / "a.png").exists() and not (new / "devices.json").exists()
    assert paths.migrate_from_deckpad(new) == []                    # only once


def test_old_plugins_still_import_deckpad(tmp_path):
    from deskmat.plugins.manager import PluginManager
    (tmp_path / "plugins").mkdir()
    (tmp_path / "plugins" / "old.py").write_text(
        'from deckpad.plugin import Plugin\nplugin = Plugin("Old")\n@plugin.action("hi", "Hi")\n'
        'def hi(args, ctx):\n    return "hi"\n', encoding="utf-8")
    m = PluginManager(tmp_path / "plugins", tmp_path / "p.json")
    m.reload()
    m.set_enabled("old", True)
    try:
        assert ActionRunner(DryRunPlatform(), workers=1).run_sync({"type": "old.hi"}).value == "hi"
    finally:
        m.set_enabled("old", False)


def test_platform_tools_download_and_wireless_checks(tmp_path, monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("platform-tools/adb.exe", b"MZ")
        z.writestr("platform-tools/AdbWinApi.dll", b"x")
        z.writestr("platform-tools/../evil.txt", b"x")
    adb = usb.download_platform_tools(tmp_path / "pt", fetch=lambda url, limit: buf.getvalue())
    assert adb.endswith("adb.exe") and (tmp_path / "pt" / "AdbWinApi.dll").exists()
    assert not (tmp_path / "evil.txt").exists()
    with pytest.raises(RuntimeError, match="doesn't look like"):
        usb.download_platform_tools(tmp_path / "pt2", fetch=lambda u, n: _zip({"x.txt": b"1"}))
    with pytest.raises(RuntimeError, match="6 digits"):
        usb.wireless("adb", "pair", "192.168.1.2:37000", "12")
    with pytest.raises(RuntimeError, match="address"):
        usb.wireless("adb", "connect", "not an address")
    with pytest.raises(RuntimeError, match="not found"):
        usb.wireless(None, "connect", "192.168.1.2:5555")


def _zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for k, v in files.items():
            z.writestr(k, v)
    return buf.getvalue()


def test_discovery_answers_only_its_own_fingerprint():
    fp = "ab" * 32
    ans = discovery.answer({"app": "deskmat", "q": "where", "fp": fp[:16]}, fp, 8765, ["127.0.0.1", "10.0.0.5"])
    assert ans["hosts"] == ["127.0.0.1", "10.0.0.5"] and ans["fp"] == fp
    assert discovery.answer({"app": "deskmat", "q": "where", "fp": "cd" * 8}, fp, 8765, []) is None
    assert discovery.answer({"app": "deskmat", "q": "where", "fp": "ab"}, fp, 8765, []) is None
    assert discovery.answer([], fp, 8765, []) is None


async def test_discovery_over_udp():
    fp = "ef" * 32
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    free = s.getsockname()[1]
    s.close()
    d = discovery.Discovery(fp, lambda: 8765, lambda: ["127.0.0.1"], udp_port=free)
    await d.start()
    try:
        loop = asyncio.get_running_loop()
        got = loop.create_future()

        class P(asyncio.DatagramProtocol):
            def datagram_received(self, data, addr):
                got.set_result(json.loads(data))
        t, _ = await loop.create_datagram_endpoint(P, remote_addr=("127.0.0.1", free))
        t.sendto(json.dumps({"app": "deskmat", "q": "where", "fp": fp[:16]}).encode())
        assert (await asyncio.wait_for(got, 3))["port"] == 8765
        t.close()
    finally:
        d.stop()


def test_live_script_output():
    assert parse_script_output("line 1\nRunning") == {"label": "Running"}
    assert parse_script_output('{"label": "Up", "on": true, "bg": "#00FF00", "value": 150, "icon": 5}') == \
        {"label": "Up", "on": True, "bg": "#00FF00", "value": 100}


def test_risky_actions():
    assert approvals.risky_in({"type": "multi", "steps": [{"type": "media", "op": "next"},
                                                         {"type": "text", "text": "x"}]}) == [{"type": "text", "text": "x"}]
    assert not approvals.risky_in({"type": "open_url", "url": "https://x.org"})
    assert approvals.risky_in({"type": "open_url", "url": "ms-msdt:/id x"})
    assert approvals.risky_in({"type": "if", "if": {"var": "a"}, "then": {"type": "script", "code": "x"}})


# ---- the server: stopping, permissions, approvals, sliders, live tiles, history --------------------------
@pytest.fixture
async def srv(tmp_path):
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    tls.ensure_certificate(cert, key)
    config = ConfigStore(tmp_path / "config.json")
    cfg = default_config()
    tiles = cfg["profiles"][0]["pages"][0]["tiles"]
    tiles[0]["action"] = {"type": "multi", "steps": [{"type": "delay", "ms": 5000}, {"type": "media", "op": "next"}]}
    tiles[1]["widget"] = {"type": "slider", "control": "volume"}
    tiles[2]["live"] = {"source": "var", "name": "count", "format": "Count {count}"}
    tiles[3]["live"] = {"source": "now_playing"}
    tiles[4]["label"] = "Vol {count}"
    tiles[7]["action"] = {"type": "clipboard", "op": "from_phone"}
    tiles[8]["action"] = {"type": "stop_all"}
    tiles[9]["action"] = {"type": "script", "shell": "python", "code": "print(1)", "wait": True}
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    config.load()
    p, runner, variables = make(tmp_path)
    devices = DeviceStore(tmp_path / "devices.json")
    icons = IconStore(tmp_path / "icons")
    server = DeckServer(config, devices, PairingManager(), runner, tls.server_ssl_context(cert, key),
                        watch_interval=0.1, live_interval=0.1, icons=icons, history=History(tmp_path / "h.jsonl"),
                        hosts=lambda: ["127.0.0.1", "10.1.2.3"], catalog=builtin_catalog)
    await server.start("127.0.0.1", 0)
    pin = aiohttp.Fingerprint(hashlib.sha256(tls.cert_der(cert)).digest())
    async with aiohttp.ClientSession() as session:
        async def connect(device="phone-000001", role="full"):
            token = devices.add(device, "Phone " + device[-1])
            devices.set_role(device, role)
            ws = await session.ws_connect(f"https://127.0.0.1:{server.port}/ws", ssl=pin)
            await ws.send_json({"t": "hello", "v": 1, "device": device, "token": token, "have": 0})
            welcome = await ws.receive_json(timeout=5)
            for _ in range(3):
                await ws.receive_json(timeout=5)
            return ws, welcome

        async def until(ws, t, timeout=5):
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                msg = await ws.receive_json(timeout=end - time.monotonic())
                if msg["t"] == t:
                    return msg
            raise AssertionError(f"no {t}")
        yield {"server": server, "platform": p, "connect": connect, "until": until, "vars": variables,
               "config": config, "devices": devices, "session": session, "pin": pin}
    await server.stop()


async def test_welcome_tells_addresses_and_role(srv):
    _, welcome = await srv["connect"](role="press")
    assert welcome["hosts"] == ["127.0.0.1", "10.1.2.3"] and welcome["role"] == "press"


async def test_pressing_a_running_tile_again_stops_it(srv):
    ws, _ = await srv["connect"]()
    await ws.send_json({"t": "press", "id": 1, "tile": "prev"})
    await asyncio.sleep(0.5)
    t0 = time.monotonic()
    await ws.send_json({"t": "press", "id": 2, "tile": "prev"})
    acks = {}
    while len(acks) < 2:
        m = await srv["until"](ws, "ack")
        acks[m["id"]] = m
    assert acks[2]["ok"] and acks[2]["value"] == "Stopped"
    assert not acks[1]["ok"] and acks[1]["error"] == "Stopped" and time.monotonic() - t0 < 2
    assert srv["platform"].calls == []
    # stop_all stops whatever runs
    await ws.send_json({"t": "press", "id": 3, "tile": "prev"})
    await asyncio.sleep(0.3)
    await ws.send_json({"t": "press", "id": 4, "tile": "youtube"})
    got = {}
    while len(got) < 2:
        m = await srv["until"](ws, "ack")
        got[m["id"]] = m
    assert got[4]["value"] == "Stopped 1" and got[3]["error"] == "Stopped"


async def test_roles_limit_what_a_phone_may_do(srv):
    ws, _ = await srv["connect"]("phone-000002", "view")
    await ws.send_json({"t": "press", "id": 1, "tile": "play"})
    assert "only look" in (await srv["until"](ws, "ack"))["error"]
    ws2, _ = await srv["connect"]("phone-000003", "safe")
    await ws2.send_json({"t": "press", "id": 1, "tile": "play"})
    assert (await srv["until"](ws2, "ack"))["ok"]
    await ws2.send_json({"t": "press", "id": 2, "tile": "notepad"})          # launch
    assert "may not start programs" in (await srv["until"](ws2, "ack"))["error"]
    await ws2.send_json({"t": "config.put", "id": 3, "base": 1, "force": True, "config": {}})
    assert "may not edit" in (await srv["until"](ws2, "config.result"))["error"]
    hist = srv["server"].history.list()
    assert hist[0]["device"] == "Phone 3" and hist[0]["label"] == "Notepad" and not hist[0]["ok"]


async def test_edits_that_add_programs_wait_for_approval(srv):
    ws, _ = await srv["connect"]()
    server, config = srv["server"], srv["config"]
    config.save_server_settings({"approve_phone_edits": True})          # off by default since 1.2
    cfg = {k: v for k, v in config.get().items() if k != "server"}
    cfg["profiles"][0]["pages"][0]["tiles"][5]["label"] = "Renamed"          # harmless: saved at once
    await ws.send_json({"t": "config.put", "id": 1, "base": config.revision, "config": cfg})
    assert (await srv["until"](ws, "config.result"))["ok"]
    cfg = {k: v for k, v in config.get().items() if k != "server"}
    cfg["profiles"][0]["pages"][0]["tiles"][5]["action"] = {"type": "script", "shell": "cmd", "code": "del *"}
    before = config.revision
    await ws.send_json({"t": "config.put", "id": 2, "base": before, "config": cfg})
    r = await srv["until"](ws, "config.result")
    assert r["code"] == "pending" and "script" in r["error"] and config.revision == before
    [item] = server.pending_edits.list()
    assert item["deviceName"] == "Phone 1" and "config" not in item
    await server.decide_edit(item["id"], True)
    assert (await srv["until"](ws, "notice"))["text"] == "The PC approved your changes"
    assert config.find_tile(cfg["profiles"][0]["pages"][0]["tiles"][5]["id"])["action"]["type"] == "script"
    cfg["profiles"][0]["pages"][0]["tiles"][6]["action"] = {"type": "text", "text": "x"}
    await ws.send_json({"t": "config.put", "id": 3, "base": config.revision, "config": cfg})
    assert (await srv["until"](ws, "config.result"))["code"] == "pending"
    await server.decide_edit(server.pending_edits.list()[0]["id"], False)
    assert "turned down" in (await srv["until"](ws, "notice"))["text"]
    with pytest.raises(KeyError):
        await server.decide_edit("nope", True)


async def test_clipboard_from_the_phone_and_odd_messages(srv):
    ws, _ = await srv["connect"]()
    await ws.send_json({"t": "press", "id": 1, "tile": "google", "data": {"clipboard": "phone text"}})
    assert (await srv["until"](ws, "ack"))["ok"] and srv["platform"].clipboard == "phone text"
    await ws.send_json({"t": "client.error", "what": "config", "error": "bad"})
    await ws.send_json({"t": "ping", "ts": 1})
    assert (await srv["until"](ws, "pong"))["ts"] == 1


async def test_sliders_and_live_tiles(srv):
    ws, _ = await srv["connect"]()
    srv["vars"].set("count", 7)
    srv["platform"].playing = {"title": "Song", "artist": "Band", "playing": True, "art": png("purple")}
    tiles = (await srv["until"](ws, "tiles"))["tiles"]
    while tiles.get("vol_down", {}).get("label") != "Song":
        tiles = (await srv["until"](ws, "tiles"))["tiles"]
    assert tiles["play"] == {"value": 50}
    assert tiles["next"]["label"] == "Count 7" and tiles["vol_up"]["label"] == "Vol 7"
    assert tiles["vol_down"]["sub"] == "Band" and tiles["vol_down"]["on"] and tiles["vol_down"]["icon"].startswith("img:")
    for v in (10, 20, 33):
        await ws.send_json({"t": "slide", "tile": "play", "value": v})
    while True:
        tiles = (await srv["until"](ws, "tiles"))["tiles"]
        if tiles["play"]["value"] == 33:
            break
    assert srv["platform"].levels["output"] == 33
    await ws.send_json({"t": "slide", "tile": "prev", "value": 5})          # not a slider
    assert (await srv["until"](ws, "error"))["code"] == "bad_message"


async def test_phone_can_unpair_itself(srv):
    ws, _ = await srv["connect"]("phone-000009")
    await ws.send_json({"t": "unpair"})
    while not ws.closed:
        await ws.receive(timeout=5)
    assert all(d["id"] != "phone-000009" for d in srv["devices"].list())


async def test_one_address_cannot_block_all_new_connections(srv, monkeypatch):
    from deskmat.server import app_server
    monkeypatch.setattr(app_server, "MAX_PENDING_PER_IP", 2)
    url = f"https://127.0.0.1:{srv['server'].port}/ws"
    held = [await srv["session"].ws_connect(url, ssl=srv["pin"]) for _ in range(2)]
    async with srv["session"].get(url, ssl=srv["pin"]) as r:
        assert r.status == 503
    for w in held:
        await w.close()


async def test_quick_toggle_presses_stay_in_step(srv):
    ws, _ = await srv["connect"]()
    cfg = srv["config"].get()
    cfg["profiles"][0]["pages"][0]["tiles"][5]["action"] = {"type": "toggle", "on": {"type": "media", "op": "next"},
                                                            "off": {"type": "media", "op": "prev"}}
    srv["config"].save(cfg)
    for i in range(6):
        await ws.send_json({"t": "press", "id": i, "tile": "mute"})
    ons = []
    for _ in range(6):
        ons.append((await srv["until"](ws, "ack"))["value"]["on"])
    assert sorted(ons) == [False, False, False, True, True, True]
    assert srv["platform"].calls.count(("media", "next")) == 3 and srv["platform"].calls.count(("media", "prev")) == 3


# ---- the PC window ----------------------------------------------------------------------------------------
async def test_companion_new_pages(comp):  # noqa: F811
    cat = await comp("GET", "catalog")
    assert any(a["type"] == "mouse" for a in cat["actions"])
    assert len((await comp("GET", "templates"))["templates"]) == 8
    await comp("PUT", "variables/count", json={"value": 3})
    assert (await comp("GET", "variables"))["variables"] == {"count": 3}
    await comp("PUT", "variables/9bad", 400, json={"value": 3})
    await comp("DELETE", "variables/count")
    await comp("POST", "record/start")
    assert (await comp("POST", "record/stop"))["steps"] == [{"type": "hotkey", "keys": ["ctrl", "c"]},
                                                           {"type": "delay", "ms": 550}, {"type": "text", "text": "hi"}]
    r = await comp("POST", "streamdeck", data=streamdeck_file())
    assert r["tiles"] == 8 and len(comp.app.config.get()["profiles"]) == 2
    pack = _zip({"a.png": png("orange"), "b.png": png("cyan")})
    assert (await comp("POST", "icon-packs?name=Mine", data=pack))["added"] == 2
    assert list((await comp("GET", "icon-packs"))["packs"]) == ["Mine"]
    await comp("DELETE", "icon-packs/Mine")
    assert (await comp("GET", "icons-unused"))["count"] >= 2
    assert (await comp("POST", "icons-unused/remove"))["removed"] >= 2
    state = await comp("GET", "state")
    assert state["approvals"] == [] and "full" in state["roles"] and state["migrated"] is False
    assert (await comp("GET", "history"))["items"] == []
    assert (await comp("POST", "stop-all"))["stopped"] == 0
    token = comp.app.devices.add("phone-123456", "P")
    await comp("PUT", "phones/phone-123456", json={"role": "safe", "name": "Kitchen tablet"})
    assert comp.app.devices.list()[0]["role"] == "safe" and comp.app.devices.list()[0]["name"] == "Kitchen tablet"
    await comp("PUT", "phones/phone-123456", 400, json={"role": "boss"})
    assert token
    assert (await comp("GET", "audio-devices?kind=output"))["devices"][0]["name"] == "Speakers (Realtek)"


def test_springboard_home_and_dock_are_valid():
    from deskmat.core.config_store import validate
    from deskmat.core.defaults import default_config
    from deskmat.core.templates import templates
    cfg = default_config()
    home = next(t for t in templates() if t["id"] == "home")
    cfg["profiles"][0]["pages"] = [home["page"], *cfg["profiles"][0]["pages"], home["dock"]]
    assert validate(cfg) == []
    bad = json.loads(json.dumps(cfg))
    bad["profiles"][0]["pages"][-1]["rows"] = 2
    assert any("dock" in e for e in validate(bad))
    two = json.loads(json.dumps(cfg))
    extra = json.loads(json.dumps(home["dock"]))
    extra["id"] = "dock2"
    for t in extra["tiles"]:
        t["id"] += "_2"
    two["profiles"][0]["pages"].append(extra)
    assert any("only one page can be the dock" in e for e in validate(two))


# ---- 1.2: trackpad, Wi-Fi by default, firewall -----------------------------------------------------
def test_trackpad_messages_are_checked():
    from deskmat.server.remote_input import parse
    assert parse({"t": "pointer", "dx": 3.5, "dy": -2}) == ("move", 3.5, -2.0, 0.0, 0.0)
    assert parse({"t": "pointer", "dx": 1e9, "dy": float("nan")}) == ("move", 4000.0, 0.0, 0.0, 0.0)
    assert parse({"t": "pointer", "dx": 0, "dy": 0}) is None
    assert parse({"t": "pointer", "dx": True}) is None
    assert parse({"t": "pointer", "button": "right", "op": "click"}) == ("button", "right", "click")
    assert parse({"t": "pointer", "op": "double"}) == ("button", "left", "double_click")
    assert parse({"t": "pointer", "button": "x", "op": "click"}) is None
    assert parse({"t": "keys", "text": "héllo\n"}) == ("text", "héllo\n")
    assert parse({"t": "keys", "key": "backspace"}) == ("key", "backspace")
    assert parse({"t": "keys", "key": "f13"}) is None
    assert parse({"t": "keys", "combo": ["ctrl", "c"]}) == ("combo", ("ctrl", "c"))
    assert parse({"t": "keys", "combo": ["ctrl", "alt", "delete"]}) is None


async def test_trackpad_keeps_order_and_fractions():
    from deskmat.server.remote_input import InputPipe
    p = DryRunPlatform()

    async def call(fn, *args):
        await asyncio.sleep(0)
        return fn(*args)
    pipe = InputPipe(p, call)
    for _ in range(4):
        pipe.push(("move", 0.5, 0.25, 0.0, -30.0))       # added together while waiting
    pipe.push(("button", "left", "click"))
    pipe.push(("move", 0.5, 0.0, 0.0, 0.0))
    await pipe.drain()
    moves = [c for c in p.calls if c[0] == "pointer"]
    assert sum(c[1] for c in moves) == 2 and sum(c[2] for c in moves) == 1 and sum(c[4] for c in moves) == -120
    kinds = [c[0] for c in p.calls]
    assert kinds.index("mouse") > kinds.index("pointer")     # the click comes after the move before it
    assert p.calls[kinds.index("mouse")][1] == "click"


async def test_trackpad_needs_the_setting_and_a_role(srv):
    ws, _ = await srv["connect"]()
    await ws.send_json({"t": "pointer", "dx": 10, "dy": 5})
    await ws.send_json({"t": "pointer", "button": "left", "op": "click"})
    await ws.send_json({"t": "keys", "text": "hi"})
    await ws.send_json({"t": "keys", "key": "enter"})
    await srv["server"].input.drain()
    await asyncio.sleep(0.2)
    calls = [c for c in srv["platform"].calls if c[0] in ("pointer", "mouse", "type_text", "hotkey")]
    assert [c[0] for c in calls] == ["pointer", "mouse", "type_text", "hotkey"]
    assert calls[0][1:3] == (10, 5)

    view, _ = await srv["connect"]("phone-000002", role="view")
    srv["platform"].calls.clear()
    await view.send_json({"t": "pointer", "dx": 10, "dy": 5})
    assert "trackpad" in (await srv["until"](view, "notice"))["text"]
    srv["config"].save_server_settings({"trackpad": False})
    await ws.send_json({"t": "pointer", "dx": 10, "dy": 5})
    assert "switched off" in (await srv["until"](ws, "notice"))["text"]
    await asyncio.sleep(0.2)
    assert not [c for c in srv["platform"].calls if c[0] == "pointer"]


def test_wifi_is_on_by_default_and_switched_on_once(tmp_path):
    from deskmat.app import DeskMatApp
    from deskmat.core.defaults import default_config
    cfg = default_config()
    cfg["server"]["lan_enabled"] = False                    # saved by 1.1
    (tmp_path / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    app = DeskMatApp(tmp_path, dry_run=True, open_browser=False)
    assert app.lan_enabled and app.config.server_settings()["trackpad"] is True
    app.config.save_server_settings({"lan_enabled": False})  # switched off again: stays off
    assert not DeskMatApp(tmp_path, dry_run=True, open_browser=False).lan_enabled
    assert default_config()["server"]["lan_enabled"] is True


def test_firewall_rules_only_let_the_local_network_in():
    from deskmat.server import firewall
    lines = firewall.commands(8765, r"C:\Users\A B\AppData\Local\Programs\DeskMat\DeskMat.exe")
    adds = [x for x in lines if " add rule " in x]
    assert len(adds) == 3 and all("remoteip=localsubnet" in x and "action=allow" in x for x in adds)
    assert any("protocol=TCP localport=8765" in x for x in adds) and any("protocol=UDP localport=8767" in x for x in adds)
    assert 'program="C:\\Users\\A B\\AppData\\Local\\Programs\\DeskMat\\DeskMat.exe"' in lines[-1]
    assert len(firewall.commands(8765, None)) == 4
    if not firewall.supported():
        assert firewall.status(8765) is None and firewall.allow(8765) is None


def test_trackpad_tile_is_a_phone_action():
    assert "trackpad" in {e["type"] for e in builtin_catalog()}
    from deskmat.core.defaults import dock_tiles
    assert {"type": "trackpad"} in [t["action"] for t in dock_tiles()]


def test_store_apps_open_through_their_link_and_trackpad_needs_no_ok():
    from deskmat.actions.registry import ActionContext, dispatch
    from deskmat.platform.base import PlatformError
    p = DryRunPlatform()
    p.window = lambda op, app: False

    def no_exe(path, args, cwd):
        raise PlatformError(f"Could not start '{path}': The system cannot find the file specified")
    p.launch = no_exe
    ctx = ActionContext(platform=p)
    dispatch({"type": "window", "op": "focus", "app": "spotify.exe", "launch": "spotify"}, ctx)
    assert ("open_target", "spotify:") in p.calls
    with pytest.raises(Exception):
        dispatch({"type": "window", "op": "focus", "app": "x.exe", "launch": r"C:\Apps\x.exe"}, ctx)
    assert not approvals.risky_in({"type": "trackpad"})


async def test_phone_manages_the_pc(srv):
    from deskmat.pc_admin import PcAdmin

    class FakeApp:
        def __init__(self):
            self.config, self.server, self.devices = srv["config"], srv["server"], srv["devices"]
            self.lan_enabled, self.adb, self.applied = True, None, []

        async def apply_settings(self, values):
            self.applied.append(values)
            return self.config.save_server_settings(values)

        def unpair(self, device_id):
            self.devices.remove(device_id)

    fake = FakeApp()
    srv["server"].admin = PcAdmin(fake)
    ws, _ = await srv["connect"]()
    other, _ = await srv["connect"]("phone-000002", role="press")
    await ws.send_json({"t": "pc.get", "id": 7})
    r = await srv["until"](ws, "pc")
    assert r["id"] == 7 and r["info"]["settings"]["trackpad"] is True
    assert {p["id"] for p in r["info"]["phones"]} == {"phone-000001", "phone-000002"}
    assert [p["me"] for p in r["info"]["phones"] if p["id"] == "phone-000001"] == [True]
    await ws.send_json({"t": "pc.set", "id": 8, "op": "settings", "values": {"trackpad": False}})
    r = await srv["until"](ws, "pc")
    assert "error" not in r and r["info"]["settings"]["trackpad"] is False
    await ws.send_json({"t": "pc.set", "id": 9, "op": "settings", "values": {"port": 1}})
    assert "can't be changed" in (await srv["until"](ws, "pc"))["error"]
    await ws.send_json({"t": "pc.set", "id": 10, "op": "phone", "device": "phone-000001", "role": "view"})
    assert "own" in (await srv["until"](ws, "pc"))["error"]
    await ws.send_json({"t": "pc.set", "id": 11, "op": "phone", "device": "phone-000002", "name": "Tablet", "role": "view"})
    r = await srv["until"](ws, "pc")
    assert [(p["name"], p["role"]) for p in r["info"]["phones"] if p["id"] == "phone-000002"] == [("Tablet", "view")]
    await other.send_json({"t": "pc.get", "id": 1})
    assert "Only a phone" in (await srv["until"](other, "pc"))["error"]


async def test_control_center(srv):
    ws, _ = await srv["connect"]()
    p = srv["platform"]
    await ws.send_json({"t": "ctl.get", "id": 1})
    r = await srv["until"](ws, "ctl")
    assert r["id"] == 1 and r["state"]["volume"] == 50 and len(r["state"]["outputs"]) == 2
    await ws.send_json({"t": "ctl.do", "id": 2, "op": "volume", "value": 30})
    r = await srv["until"](ws, "ctl")
    assert r["state"]["volume"] == 30 and "error" not in r
    await ws.send_json({"t": "ctl.do", "id": 3, "op": "power", "action": "shutdown"})
    await srv["until"](ws, "ctl")
    assert ("system", "shutdown", 10) in p.calls
    await ws.send_json({"t": "ctl.do", "id": 4, "op": "bluetooth", "on": False})
    r = await srv["until"](ws, "ctl")
    assert r["state"]["bluetooth"] is False
    await ws.send_json({"t": "ctl.do", "id": 5, "op": "power", "action": "format_disk"})
    assert "Unknown" in (await srv["until"](ws, "ctl"))["error"]
    safe, _ = await srv["connect"]("phone-000002", role="safe")
    await safe.send_json({"t": "ctl.do", "id": 6, "op": "power", "action": "restart"})
    assert "may not" in (await srv["until"](safe, "ctl"))["error"]
    view, _ = await srv["connect"]("phone-000003", role="view")
    await view.send_json({"t": "ctl.do", "id": 7, "op": "mute"})
    assert "only look" in (await srv["until"](view, "ctl"))["error"]


def test_iphone_layout_is_valid_and_phone_settings_is_phone_only():
    import json as _json
    from pathlib import Path as _Path
    from deskmat.core import config_store as _cs
    from deskmat.core.defaults import default_config as _dc
    from deskmat.actions.catalog import builtin_catalog
    layout = _Path(__file__).resolve().parents[2] / "design" / "iphone-layout.json"
    cfg = _dc()
    cfg["profiles"][0]["pages"] = _json.loads(layout.read_text(encoding="utf-8"))
    assert _cs.validate(cfg) == []
    assert any(e["type"] == "phone_settings" for e in builtin_catalog())


def test_links_go_to_the_browser_with_the_address():
    from deskmat.platform.urls import browser_argv
    chrome = r'"C:\Program Files\Google\Chrome\Application\chrome.exe" --single-argument %1'
    assert browser_argv(chrome, "https://www.linkedin.com") == [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--single-argument", "https://www.linkedin.com"]
    firefox = r'"C:\Program Files\Mozilla Firefox\firefox.exe" -osint -url "%1"'
    assert browser_argv(firefox, "https://x.com/a?b=1&c=2")[-1] == "https://x.com/a?b=1&c=2"
    spotify = r'"C:\Users\r\AppData\Roaming\Spotify\Spotify.exe" --protocol-uri=%1'
    assert browser_argv(spotify, "spotify:")[-1] == "--protocol-uri=spotify:"
    bare = r'"C:\Apps\thing.exe"'
    assert browser_argv(bare, "thing://x") == [r"C:\Apps\thing.exe", "thing://x"]
    assert browser_argv(r'"C:\a.exe" %1 %*', "https://a") == [r"C:\a.exe", "https://a"]


def test_keyboard_light_steps_and_control_center():
    import asyncio
    from deskmat.actions.extra import KBD_LEVEL, kbd_apply
    from deskmat.actions.catalog import builtin_catalog
    from deskmat.platform.dryrun import DryRunPlatform
    p = DryRunPlatform()
    assert any(e["type"] == "kbd_light" for e in builtin_catalog())
    KBD_LEVEL["level"] = 2
    assert kbd_apply(p, "up") == 3 and kbd_apply(p, "up") == 3
    assert kbd_apply(p, "down") == 2 and kbd_apply(p, "off") == 0 and kbd_apply(p, "cycle") == 1
    assert kbd_apply(p, "set", 3) == 3 and p.kbd == 3
