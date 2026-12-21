"""Pretends to be the phone, so you can test the PC side without Android.

  python tools/sim_phone.py pair --code 123456            # uses the running server's cert
  python tools/sim_phone.py list                           # shows tiles
  python tools/sim_phone.py press play [--hold]            # presses a tile, prints latency
  python tools/sim_phone.py bench play -n 50               # 50 presses, latency stats

It reads the certificate fingerprint from the data folder (like scanning the QR code) and
keeps its token in sim_phone.json next to this script.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

import aiohttp

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deskmat.core.paths import Paths, default_data_dir  # noqa: E402
from deskmat.server import tls  # noqa: E402

STATE = Path(__file__).with_name("sim_phone.json")
DEVICE_ID = "sim-phone-0001"


def pin_for(data_dir: Path) -> aiohttp.Fingerprint:
    return aiohttp.Fingerprint(hashlib.sha256(tls.cert_der(Paths(data_dir).cert)).digest())


async def do_pair(base, pin, code):
    async with aiohttp.ClientSession() as s:
        async with s.post(f"{base}/api/pair", ssl=pin,
                          json={"code": code, "deviceId": DEVICE_ID, "deviceName": "Simulated phone"}) as r:
            body = await r.json()
            if r.status != 200:
                raise SystemExit(f"pairing failed: {body}")
    STATE.write_text(json.dumps({"token": body["token"]}))
    print(f"Paired with {body['name']}. Token saved to {STATE.name}.")


async def session_ws(base, pin):
    if not STATE.exists():
        raise SystemExit("not paired yet: run `pair --code <code>` first")
    token = json.loads(STATE.read_text())["token"]
    s = aiohttp.ClientSession()
    ws = await s.ws_connect(f"{base}/ws", ssl=pin)
    await ws.send_json({"t": "hello", "v": 1, "device": DEVICE_ID, "token": token, "have": 0})
    welcome = await ws.receive_json(timeout=5)
    if welcome.get("t") != "welcome":
        raise SystemExit(f"rejected: {welcome}")
    cfg = await ws.receive_json(timeout=5)
    while (await ws.receive_json(timeout=5))["t"] != "profile":  # state, then profile end the handshake
        pass
    return s, ws, cfg["config"]


async def do_list(base, pin):
    s, ws, cfg = await session_ws(base, pin)
    for p in cfg["profiles"]:
        for pg in p["pages"]:
            print(f"[{p['id']}/{pg['id']}] {pg['rows']}x{pg['cols']}")
            for t in pg["tiles"]:
                what = t.get("action") or t.get("widget")
                print(f"   {t['id']:<12} {t.get('icon', '')} {t.get('label', ''):<16} {json.dumps(what)}")
    await ws.close()
    await s.close()


async def do_vitals(base, pin, seconds):
    """Subscribes like a phone showing a vitals page and prints what streams in."""
    s, ws, _ = await session_ws(base, pin)
    await ws.send_json({"t": "vitals.sub", "on": True})
    t0 = time.perf_counter()
    meta, gaps, last = {}, [], None
    while time.perf_counter() - t0 < seconds:
        msg = await ws.receive_json(timeout=15)
        if msg["t"] == "vitals.meta":
            meta = {m["key"]: m for m in msg["metrics"]}
            print(f"{len(meta)} metrics: " + ", ".join(k for k in meta if not k.startswith("cpu.core.")))
        elif msg["t"] == "vitals":
            now = time.perf_counter()
            if last:
                gaps.append((now - last) * 1000)
            last = now
            m = msg["m"]
            show = ["cpu.usage", "ram.usage", "gpu.usage", "gpu.temp", "cpu.temp", "net.down"]
            print("  ".join(f"{k}={m[k]}" for k in show if k in m))
    await ws.send_json({"t": "vitals.sub", "on": False})
    if gaps:
        print(f"{len(gaps) + 1} samples, interval median {statistics.median(gaps):.0f} ms, "
              f"max {max(gaps):.0f} ms")
    await ws.close()
    await s.close()


async def do_press(base, pin, tile, hold, n):
    s, ws, _ = await session_ws(base, pin)
    times = []
    for i in range(n):
        t0 = time.perf_counter()
        await ws.send_json({"t": "press", "id": i, "tile": tile, "trigger": "hold" if hold else "press"})
        ack = await ws.receive_json(timeout=10)
        times.append((time.perf_counter() - t0) * 1000)
        if n == 1 or not ack["ok"]:
            print(json.dumps(ack))
            if not ack["ok"]:
                break
    if n > 1:
        print(f"{len(times)} presses: median {statistics.median(times):.1f} ms, "
              f"p95 {sorted(times)[int(len(times) * 0.95) - 1]:.1f} ms, max {max(times):.1f} ms")
    else:
        print(f"round trip {times[0]:.1f} ms")
    await ws.close()
    await s.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data-dir", type=Path, default=default_data_dir())
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pair")
    p.add_argument("--code", required=True)
    sub.add_parser("list")
    p = sub.add_parser("press")
    p.add_argument("tile")
    p.add_argument("--hold", action="store_true")
    p = sub.add_parser("bench")
    p.add_argument("tile")
    p.add_argument("-n", type=int, default=50)
    p = sub.add_parser("vitals")
    p.add_argument("--seconds", type=float, default=6)
    a = ap.parse_args()

    base = f"https://{a.host}:{a.port}"
    pin = pin_for(a.data_dir)
    if a.cmd == "pair":
        asyncio.run(do_pair(base, pin, a.code))
    elif a.cmd == "list":
        asyncio.run(do_list(base, pin))
    elif a.cmd == "press":
        asyncio.run(do_press(base, pin, a.tile, a.hold, 1))
    elif a.cmd == "vitals":
        asyncio.run(do_vitals(base, pin, a.seconds))
    else:
        asyncio.run(do_press(base, pin, a.tile, False, a.n))


if __name__ == "__main__":
    main()
