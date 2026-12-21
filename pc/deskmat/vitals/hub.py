"""Samples the vitals sources and streams them to phones that asked for them.

Nothing is measured while no phone is subscribed: the phone subscribes only while a page with
live tiles is on screen, so an idle deck costs the PC nothing (and doesn't keep a laptop GPU awake).
"""
from __future__ import annotations

import asyncio
import logging
import threading
import time
from typing import Any, Callable, Iterable

from .sources import LhmSource, Metric, NvmlSource, PsutilSource, Source

log = logging.getLogger(__name__)

MIN_INTERVAL = 0.25
MAX_INTERVAL = 10.0


def default_sources(lhm_url: str) -> list[Source]:
    return [PsutilSource(), NvmlSource(), LhmSource(lhm_url)]


class VitalsSampler:
    """Synchronous; one sample() call reads every source. Called from a worker thread."""

    def __init__(self, sources_factory: Callable[[], Iterable[Source]]):
        self._factory = sources_factory
        self._sources: list[Source] | None = None
        self._seen: set[str] = set()
        self._lock = threading.Lock()

    def _ensure_open(self) -> list[Source]:
        if self._sources is None:
            opened = []
            for s in self._factory():
                try:
                    if s.open():
                        opened.append(s)
                except Exception:
                    log.exception("vitals source %s failed to start", s.name)
            self._sources = opened
        return self._sources

    def prepare(self) -> None:
        """Opens the sources ahead of time (NVML and Windows counters take seconds to start)."""
        with self._lock:
            self._ensure_open()

    def sample(self) -> tuple[dict[str, float], list[dict]]:
        """Returns (values, metric descriptions). Descriptions may change as sources appear."""
        with self._lock:
            values: dict[str, float] = {}
            metrics: dict[str, Metric] = {}
            for s in self._ensure_open():
                try:
                    # The first source to report a key keeps it (NVML's GPU readings beat LHM's).
                    for k, v in s.read().items():
                        values.setdefault(k, v)
                    for m in s.metrics():
                        metrics.setdefault(m.key, m)
                except Exception:
                    log.exception("vitals source %s failed", s.name)
            # Describe metrics that have reported a value at least once. A reading that fails now
            # and then (a laptop GPU waking up) keeps its place instead of making the list flicker.
            self._seen.update(values)
            meta = [m.as_dict() for k, m in metrics.items() if k in self._seen]
            return {k: round(v, 2) for k, v in values.items()}, meta

    def close(self) -> None:
        with self._lock:
            for s in self._sources or []:
                s.close()
            self._sources = None
            self._seen.clear()


Sender = Callable[[Any, dict], Any]  # async (ws, message) -> None


class VitalsHub:
    """Lives on the server's event loop. Runs one sampling task while anyone is subscribed."""

    def __init__(self, sampler: VitalsSampler, interval: float = 1.0):
        self.sampler = sampler
        self.interval = min(max(interval, MIN_INTERVAL), MAX_INTERVAL)
        self.subscribers: set = set()
        self._send: Sender | None = None
        self._task: asyncio.Task | None = None
        self._meta: list[dict] = []
        self._meta_keys: tuple = ()
        self._last: dict | None = None

    def bind(self, send: Sender) -> None:
        self._send = send

    def warm_up(self) -> None:
        """Opens the sources in the background so the first sample doesn't keep the phone waiting."""
        loop = asyncio.get_running_loop()
        self._warm = loop.run_in_executor(None, self.sampler.prepare)

    async def subscribe(self, ws) -> None:
        self.subscribers.add(ws)
        if self._meta:
            await self._safe_send(ws, {"t": "vitals.meta", "metrics": self._meta})
        if self._last and time.time() * 1000 - self._last["ts"] < self.interval * 2000:
            await self._safe_send(ws, self._last)
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())

    def unsubscribe(self, ws) -> None:
        self.subscribers.discard(ws)

    async def stop(self) -> None:
        self.subscribers.clear()
        if self._task:
            self._task.cancel()
        await asyncio.get_running_loop().run_in_executor(None, self.sampler.close)

    async def _safe_send(self, ws, msg: dict) -> None:
        if self._send is None:
            return
        try:
            await self._send(ws, msg)
        except (ConnectionResetError, RuntimeError):
            self.subscribers.discard(ws)

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        log.info("Vitals streaming started")
        try:
            while self.subscribers:
                started = loop.time()
                values, meta = await loop.run_in_executor(None, self.sampler.sample)
                keys = tuple(m["key"] for m in meta)
                if keys != self._meta_keys:
                    self._meta, self._meta_keys = meta, keys
                    for ws in list(self.subscribers):
                        await self._safe_send(ws, {"t": "vitals.meta", "metrics": meta})
                msg = {"t": "vitals", "ts": int(time.time() * 1000), "m": values}
                self._last = msg
                for ws in list(self.subscribers):
                    await self._safe_send(ws, msg)
                await asyncio.sleep(max(0.05, self.interval - (loop.time() - started)))
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("vitals streaming failed")
        finally:
            log.info("Vitals streaming stopped")
