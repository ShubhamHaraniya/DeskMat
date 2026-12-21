"""Lets a paired phone find this PC on the Wi-Fi when its address has changed.

The phone broadcasts {"app": "deskmat", "q": "where", "fp": "<first 16 hex of the PC's fingerprint>"}
to UDP port DISCOVERY_PORT. Only the PC with that certificate answers, with its current addresses.
The answer holds nothing secret: the phone still checks the full certificate fingerprint when it
connects, and still needs its own token.

Runs only while "Allow Wi-Fi" is on.
"""
from __future__ import annotations

import asyncio
import json
import logging
import socket
from typing import Callable

log = logging.getLogger(__name__)

DISCOVERY_PORT = 8767
MAX_PACKET = 512


class _Protocol(asyncio.DatagramProtocol):
    def __init__(self, owner: "Discovery"):
        self.owner = owner
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr) -> None:
        if len(data) > MAX_PACKET:
            return
        try:
            msg = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return
        reply = self.owner.answer(msg)
        if reply is not None and self.transport is not None:
            self.transport.sendto(json.dumps(reply, separators=(",", ":")).encode("utf-8"), addr)


def answer(msg, fingerprint: str, port: int, hosts: list[str]) -> dict | None:
    if not isinstance(msg, dict) or msg.get("app") != "deskmat" or msg.get("q") != "where":
        return None
    fp = msg.get("fp")
    if not isinstance(fp, str) or len(fp) < 16 or not fingerprint.lower().startswith(fp.lower()):
        return None
    return {"app": "deskmat", "fp": fingerprint, "port": port, "hosts": hosts, "name": socket.gethostname()}


class Discovery:
    def __init__(self, fingerprint: str, port: Callable[[], int], hosts: Callable[[], list[str]],
                 udp_port: int = DISCOVERY_PORT):
        self.fingerprint = fingerprint
        self._port = port
        self._hosts = hosts
        self.udp_port = udp_port
        self._transport = None

    def answer(self, msg) -> dict | None:
        return answer(msg, self.fingerprint, self._port(), self._hosts())

    async def start(self) -> None:
        if self._transport:
            return
        loop = asyncio.get_running_loop()
        try:
            self._transport, _ = await loop.create_datagram_endpoint(
                lambda: _Protocol(self), local_addr=("0.0.0.0", self.udp_port), allow_broadcast=True)
            log.info("Phones can find this PC on the Wi-Fi (UDP %d)", self.udp_port)
        except OSError as e:
            log.warning("Wi-Fi discovery is off: UDP port %d can't be used (%s)", self.udp_port, e)

    def stop(self) -> None:
        if self._transport:
            self._transport.close()
            self._transport = None

    @property
    def running(self) -> bool:
        return self._transport is not None
