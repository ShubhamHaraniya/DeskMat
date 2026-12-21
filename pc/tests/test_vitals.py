"""M3: vitals sources, sampler, streaming, and widget validation."""
import asyncio
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import aiohttp
import pytest

from deskmat.actions import ActionRunner
from deskmat.core.config_store import ConfigStore, validate
from deskmat.core.defaults import default_config
from deskmat.platform.dryrun import DryRunPlatform
from deskmat.server import tls
from deskmat.server.app_server import DeckServer
from deskmat.server.auth import DeviceStore, PairingManager
from deskmat.vitals import FakeSource, LhmSource, PsutilSource, VitalsHub, VitalsSampler, parse_lhm
from deskmat.vitals.sources import Metric, Source


# ---- LibreHardwareMonitor parsing ---------------------------------------------------------------
def lhm_tree(new_format=True):
    def s(text, value, kind, sid):
        node = {"Text": text, "Value": value, "Children": []}
        if new_format:
            node.update({"Type": kind, "SensorId": sid})
        return node

    return {"Text": "Sensor", "Children": [{"Text": "LAPTOP", "Children": [
        {"Text": "AMD Ryzen 5 4600H", "ImageURL": "images_icon/cpu.png", "Children": [
            {"Text": "Clocks", "Children": [
                s("Bus Speed", "100,0 MHz", "Clock", "/amdcpu/0/clock/0"),
                s("Core #1", "3990,1 MHz", "Clock", "/amdcpu/0/clock/1"),
                s("Core #2", "1400,0 MHz", "Clock", "/amdcpu/0/clock/2"),
            ]},
            {"Text": "Temperatures", "Children": [
                s("Core (Tctl/Tdie)", "61.4 °C", "Temperature", "/amdcpu/0/temperature/2"),
                s("CCD1 (Tdie)", "58.0 °C", "Temperature", "/amdcpu/0/temperature/3"),
            ]},
            {"Text": "Powers", "Children": [
                s("Package", "14.2 W", "Power", "/amdcpu/0/power/0"),
            ]},
        ]},
        {"Text": "NVIDIA GeForce GTX 1650", "ImageURL": "images_icon/nvidia.png", "Children": [
            {"Text": "Temperatures", "Children": [s("GPU Core", "48.0 °C", "Temperature", "/gpu-nvidia/0/temperature/0")]},
        ]},
    ]}]}


@pytest.mark.parametrize("new_format", [True, False])
def test_parse_lhm_picks_cpu_sensors_only(new_format):
    v = parse_lhm(lhm_tree(new_format))
    assert v["cpu.temp"] == 61.4            # Tctl/Tdie preferred, GPU temperature ignored
    assert v["cpu.power"] == 14.2
    assert v["cpu.clock"] == pytest.approx((3990.1 + 1400.0) / 2)   # bus speed excluded, comma decimals


def test_parse_lhm_tolerates_junk():
    assert parse_lhm({}) == {}
    assert parse_lhm({"Children": [{"ImageURL": "cpu.png", "Children": [{"Text": "Temperatures",
                                    "Children": [{"Text": "x", "Value": "n/a"}]}]}]}) == {}


def test_lhm_source_over_http_and_backoff():
    body = json.dumps(lhm_tree()).encode()

    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        src = LhmSource(f"http://127.0.0.1:{httpd.server_port}/data.json")
        assert src.open()
        assert src.read()["cpu.temp"] == 61.4
        assert {m.key for m in src.metrics()} == {"cpu.temp", "cpu.power", "cpu.clock"}
    finally:
        httpd.shutdown()
        httpd.server_close()
    # Nothing listening: returns nothing, then waits RETRY seconds before trying again.
    src.url = f"http://127.0.0.1:{httpd.server_port}/data.json"
    assert src.read() == {}
    assert src._next_try > 0 and src.read() == {}
    assert not LhmSource("").open()


# ---- psutil on this machine ---------------------------------------------------------------------
def test_psutil_source_reads_real_values():
    src = PsutilSource()
    assert src.open()
    v = src.read()
    keys = {m.key for m in src.metrics()}
    for k in ("cpu.usage", "ram.usage", "ram.used", "uptime", "net.down", "disk.read"):
        assert k in v and k in keys, k
    assert 0 <= v["cpu.usage"] <= 100 and 0 < v["ram.usage"] <= 100
    assert any(k.startswith("disk.") and k.endswith(".usage") for k in v)


# ---- sampler ------------------------------------------------------------------------------------
class Broken(Source):
    name = "broken"

    def read(self):
        raise RuntimeError("boom")


class Missing(Source):
    name = "missing"

    def open(self):
        return False


class Partial(Source):
    name = "partial"

    def metrics(self):
        return [Metric("a", "A", "%", 100), Metric("b", "B", "%", 100)]

    def read(self):
        return {"a": 1.23456}


def test_sampler_survives_bad_sources_and_only_describes_present_values():
    s = VitalsSampler(lambda: [Broken(), Missing(), Partial(), FakeSource()])
    values, meta = s.sample()
    assert values["a"] == 1.23 and "b" not in values
    keys = [m["key"] for m in meta]
    assert "a" in keys and "b" not in keys and "cpu.usage" in keys
    assert {"key", "label", "unit", "max", "group"} <= set(meta[0])


class Flaky(Source):
    """Like a laptop GPU: the reading sometimes fails."""
    name = "flaky"

    def __init__(self):
        self.n = 0

    def metrics(self):
        return [Metric("g", "G", "%", 100)]

    def read(self):
        self.n += 1
        return {"g": 5.0} if self.n % 2 else {}


def test_metric_stays_described_after_a_missed_reading():
    s = VitalsSampler(lambda: [Flaky()])
    s.prepare()
    v1, m1 = s.sample()
    v2, m2 = s.sample()
    assert v1 == {"g": 5.0} and v2 == {}
    assert m1 == m2 and m2[0]["key"] == "g"


# ---- config -------------------------------------------------------------------------------------
def test_default_config_has_valid_vitals_page():
    cfg = default_config()
    assert validate(cfg) == []
    pages = cfg["profiles"][0]["pages"]
    vit = next(p for p in pages if p["id"] == "vitals")
    assert all("widget" in t for t in vit["tiles"])
    assert cfg["server"]["vitals_interval_ms"] == 1000


@pytest.mark.parametrize("widget", [
    {"type": "dial", "metric": "cpu.usage"},
    {"type": "gauge"},
    {"type": "gauge", "metric": ""},
    {"type": "gauge", "metric": "cpu.usage", "max": "100"},
    {"type": "gauge", "metric": "cpu.usage", "warn": True},
    "gauge",
])
def test_bad_widgets_rejected(widget):
    cfg = default_config()
    cfg["profiles"][0]["pages"][0]["tiles"][0]["widget"] = widget
    assert any("widget" in e for e in validate(cfg))


# ---- streaming ----------------------------------------------------------------------------------
class Counting(Source):
    name = "counting"

    def __init__(self):
        self.reads = 0

    def metrics(self):
        return [Metric("n", "N", "", 0)]

    def read(self):
        self.reads += 1
        return {"n": float(self.reads)}


@pytest.fixture
async def stream(tmp_path):
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    tls.ensure_certificate(cert, key)
    config = ConfigStore(tmp_path / "config.json")
    config.load()
    devices = DeviceStore(tmp_path / "devices.json")
    tokens = {d: devices.add(d, d) for d in ("phone-a-000001", "phone-b-000001")}
    counter = Counting()
    hub = VitalsHub(VitalsSampler(lambda: [counter]), interval=0.25)
    server = DeckServer(config, devices, PairingManager(), ActionRunner(DryRunPlatform(), workers=1),
                        tls.server_ssl_context(cert, key), vitals=hub)
    await server.start("127.0.0.1", 0)
    pin = aiohttp.Fingerprint(hashlib.sha256(tls.cert_der(cert)).digest())
    async with aiohttp.ClientSession() as s:
        async def open_ws(dev):
            ws = await s.ws_connect(f"https://127.0.0.1:{server.port}/ws", ssl=pin)
            await ws.send_json({"t": "hello", "v": 1, "device": dev, "token": tokens[dev],
                                "have": config.revision})
            assert (await ws.receive_json(timeout=5))["t"] == "welcome"
            return ws
        yield {"open": open_ws, "hub": hub, "counter": counter}
    await server.stop()


async def next_of(ws, t):
    while True:
        msg = await ws.receive_json(timeout=5)
        if msg["t"] == t:
            return msg


async def test_vitals_stream_only_while_subscribed(stream):
    hub, counter = stream["hub"], stream["counter"]
    a = await stream["open"]("phone-a-000001")
    await asyncio.sleep(0.6)
    assert counter.reads == 0                      # nobody asked: nothing measured

    await a.send_json({"t": "vitals.sub", "on": True})
    meta = await next_of(a, "vitals.meta")
    assert meta["metrics"] == [{"key": "n", "label": "N", "unit": "", "max": 0, "group": ""}]
    first = await next_of(a, "vitals")
    second = await next_of(a, "vitals")
    assert second["m"]["n"] > first["m"]["n"] and second["ts"] >= first["ts"]

    await a.send_json({"t": "vitals.sub", "on": False})
    await asyncio.sleep(0.6)
    stopped_at = counter.reads
    await asyncio.sleep(0.6)
    assert counter.reads == stopped_at             # sampling stopped
    assert not hub.subscribers
    await a.close()


async def test_vitals_two_phones_and_disconnect(stream):
    hub = stream["hub"]
    a = await stream["open"]("phone-a-000001")
    b = await stream["open"]("phone-b-000001")
    await a.send_json({"t": "vitals.sub", "on": True})
    await next_of(a, "vitals")
    await b.send_json({"t": "vitals.sub", "on": True})
    meta_b = await next_of(b, "vitals.meta")       # late subscriber gets the description at once
    assert meta_b["metrics"][0]["key"] == "n"
    await next_of(b, "vitals")
    assert len(hub.subscribers) == 2
    await a.close()
    await asyncio.sleep(0.3)
    assert len(hub.subscribers) == 1               # closed connection is unsubscribed
    await next_of(b, "vitals")                     # and b keeps receiving
    await b.close()
