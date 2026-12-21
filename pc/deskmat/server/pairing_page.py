"""Builds the pairing QR payload and a local HTML page that shows it.

The page is a plain file opened in your browser, so it needs no extra server.
QR payload (JSON):
  {"app":"deskmat","v":1,"name":"MY-PC","port":8765,
   "hosts":["127.0.0.1","192.168.1.20"],"code":"123456","fp":"<sha256 hex>"}
"""
from __future__ import annotations

import base64
import html
import io
import json
import socket
import time
from pathlib import Path

import qrcode

from .. import PROTOCOL_VERSION
from .tls import pretty_fingerprint


def lan_addresses() -> list[str]:
    addrs: list[str] = []
    # The "connect a UDP socket" trick finds the main outgoing interface; it sends nothing.
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        addrs.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in addrs:
                addrs.append(ip)
    except OSError:
        pass
    return [a for a in addrs if not a.startswith("127.") and not a.startswith("169.254.")]


def build_payload(port: int, code: str, fingerprint: str, lan_enabled: bool) -> dict:
    hosts = ["127.0.0.1"]
    if lan_enabled:
        hosts += lan_addresses()
    return {
        "app": "deskmat",
        "v": PROTOCOL_VERSION,
        "name": socket.gethostname(),
        "port": port,
        "hosts": hosts,
        "code": code,
        "fp": fingerprint,
    }


def qr_png_base64(text: str) -> str:
    img = qrcode.make(text, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def write_pairing_page(path: Path, payload: dict, seconds_valid: int) -> Path:
    text = json.dumps(payload, separators=(",", ":"))
    png = qr_png_base64(text)
    expires_ms = int((time.time() + seconds_valid) * 1000)
    hosts = ", ".join(payload["hosts"])
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Pair DeskMat</title>
<style>
 body{{font-family:Segoe UI,system-ui,sans-serif;background:#111;color:#eee;display:flex;
      justify-content:center;align-items:center;min-height:100vh;margin:0}}
 .card{{background:#1d1d1d;border-radius:16px;padding:32px 40px;text-align:center;max-width:460px}}
 img{{background:#fff;border-radius:12px;padding:8px;width:300px;height:300px}}
 .code{{font-size:44px;letter-spacing:8px;font-weight:700;margin:12px 0}}
 .muted{{color:#999;font-size:14px;line-height:1.5}}
 .exp{{color:#ffb74d}}
</style></head><body><div class="card">
<h2>Pair your phone</h2>
<p class="muted">Open DeskMat on the phone and tap <b>Scan QR code</b>.</p>
<img alt="Pairing QR code" src="data:image/png;base64,{png}">
<p class="muted">Or enter this code by hand:</p>
<div class="code">{html.escape(payload["code"])}</div>
<p class="muted">PC: <b>{html.escape(payload["name"])}</b> · port {payload["port"]} · hosts {html.escape(hosts)}<br>
Fingerprint: <code>{html.escape(pretty_fingerprint(payload["fp"]))}</code></p>
<p class="exp" id="exp"></p>
</div>
<script>
 const end = {expires_ms};
 function tick() {{
   const s = Math.max(0, Math.round((end - Date.now()) / 1000));
   document.getElementById('exp').textContent = s > 0
     ? 'Code expires in ' + s + ' s'
     : 'Code expired. Use "Pair a new phone" in the tray menu for a new one.';
   if (s === 0) document.querySelector('img').style.opacity = 0.15;
 }}
 tick(); setInterval(tick, 1000);
</script></body></html>"""
    path.write_text(page, encoding="utf-8")
    return path
