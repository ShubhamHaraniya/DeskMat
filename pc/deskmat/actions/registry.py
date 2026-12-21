"""Action registry and runner.

An action is a JSON object with a "type", e.g. {"type": "media", "op": "next"}.
Handlers are registered by type, so plugins (deskmat/plugins) can add new ones.

Every run gets an ActionContext with a cancel flag and a deadline. Long actions (delays, macros,
scripts that wait) check it, so a press can be stopped by pressing the tile again, and nothing
runs longer than the time limit.
"""
from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from typing import Any, Callable

from ..platform.base import Platform, PlatformError

log = logging.getLogger(__name__)


class ActionError(Exception):
    """Bad action definition; the message is sent back to the phone."""


class Cancelled(ActionError):
    """The press was stopped (pressed again, or it ran out of time)."""


@dataclass
class ActionContext:
    platform: Platform
    device: str = ""
    depth: int = 0                       # how deeply nested (multi inside multi...)
    cancel: threading.Event = field(default_factory=threading.Event)
    deadline: float = float("inf")       # time.monotonic() value
    variables: Any = None                # core.variables.Variables, or None
    data: dict = field(default_factory=dict)   # extra data sent with the press (e.g. the phone's clipboard)
    tile: str = ""

    def check(self) -> None:
        """Raises Cancelled when the press was stopped or is out of time."""
        if self.cancel.is_set():
            raise Cancelled("stopped")
        if time.monotonic() > self.deadline:
            raise Cancelled("took too long and was stopped")

    def sleep(self, seconds: float) -> None:
        """Waits, but wakes up at once when the press is stopped."""
        end = min(time.monotonic() + max(0.0, seconds), self.deadline)
        while True:
            self.check()
            left = end - time.monotonic()
            if left <= 0:
                break
            self.cancel.wait(min(left, 0.1))
        self.check()

    def left(self) -> float:
        return self.deadline - time.monotonic()


Handler = Callable[[dict, ActionContext], Any]
_REGISTRY: dict[str, Handler] = {}
MAX_DEPTH = 4
DEFAULT_TIMEOUT = 120.0     # seconds one press may run at most (scripts, macros, plugins)
MAX_VALUE = 20_000          # characters of a value sent back to the phone


def dispatch(action: dict, ctx: ActionContext) -> Any:
    if not isinstance(action, dict) or "type" not in action:
        raise ActionError("action must be an object with a 'type'")
    handler = _REGISTRY.get(str(action["type"]))
    if handler is None:
        raise ActionError(f"unknown action type '{action['type']}'")
    ctx.check()
    return handler(action, ctx)


def run_nested(action: dict, ctx: ActionContext) -> Any:
    """Runs an action from inside another one (macros), on the same worker thread."""
    if ctx.depth >= MAX_DEPTH:
        raise ActionError(f"actions are nested more than {MAX_DEPTH} deep")
    return dispatch(action, replace(ctx, depth=ctx.depth + 1))


def register(type_name: str) -> Callable[[Handler], Handler]:
    def deco(fn: Handler) -> Handler:
        if type_name in _REGISTRY:
            raise ValueError(f"action type '{type_name}' is already registered")
        _REGISTRY[type_name] = fn
        return fn
    return deco


def unregister(type_name: str) -> None:
    _REGISTRY.pop(type_name, None)


def registered_types() -> list[str]:
    return sorted(_REGISTRY)


def _type_of(action: Any) -> str:
    return str(action.get("type"))[:80] if isinstance(action, dict) else "?"


def json_safe(value: Any) -> Any:
    """A value that can always be sent to the phone: plain JSON, else its text, cut to a sensible size."""
    if value is None:
        return None
    try:
        text = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError, RecursionError):
        if isinstance(value, (bytes, bytearray)):
            return f"({len(value)} bytes)"
        value = str(value)
        text = json.dumps(value, ensure_ascii=False)
    if len(text) > MAX_VALUE:
        return (value if isinstance(value, str) else text)[:MAX_VALUE] + "…"
    return value


@dataclass
class ActionResult:
    ok: bool
    ms: float
    error: str | None = None
    value: Any = None


class ActionRunner:
    """Runs actions on a small, pre-started thread pool so the network loop never blocks.

    Quick questions to the PC (which app is in front, is the speaker muted) go to a pool of their
    own, so a long macro can never hold up automatic profiles or toggle updates.
    """

    def __init__(self, platform: Platform, workers: int = 8, timeout: float = DEFAULT_TIMEOUT, variables=None):
        self.platform = platform
        self.timeout = timeout
        self.variables = variables
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="action",
                                        initializer=platform.thread_init)
        self._sys = ThreadPoolExecutor(max_workers=2, thread_name_prefix="platform",
                                       initializer=platform.thread_init)
        # Start the workers now, so the first button press does not pay thread start-up cost.
        for f in [self._pool.submit(time.sleep, 0) for _ in range(workers)]:
            f.result()

    def run_sync(self, action: dict, device: str = "", cancel: threading.Event | None = None,
                 timeout: float | None = None, data: dict | None = None, tile: str = "") -> ActionResult:
        start = time.perf_counter()
        ctx = ActionContext(self.platform, device, cancel=cancel or threading.Event(),
                            deadline=time.monotonic() + (timeout or self.timeout), variables=self.variables,
                            data=data or {}, tile=tile)
        try:
            value = dispatch(action, ctx)
            return ActionResult(True, (time.perf_counter() - start) * 1000, value=json_safe(value))
        except Cancelled as e:
            log.info("Action %s %s", _type_of(action), e)
            return ActionResult(False, (time.perf_counter() - start) * 1000, error=f"Stopped: {e}"
                                if str(e) != "stopped" else "Stopped")
        except (ActionError, PlatformError) as e:
            log.warning("Action %s failed: %s", _type_of(action), e)
            return ActionResult(False, (time.perf_counter() - start) * 1000, error=str(e))
        except Exception as e:  # a bug in a handler must not take the server down
            log.exception("Action %s crashed", _type_of(action))     # not its fields: they can be private
            return ActionResult(False, (time.perf_counter() - start) * 1000, error=f"internal error: {e}")

    async def run(self, action: dict, device: str = "", cancel: threading.Event | None = None,
                  timeout: float | None = None, data: dict | None = None, tile: str = "") -> ActionResult:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            self._pool, lambda: self.run_sync(action, device, cancel, timeout, data, tile))

    async def call(self, fn: Callable, *args) -> Any:
        """Runs a quick platform call on a thread of its own (they have COM set up on Windows)."""
        return await asyncio.get_running_loop().run_in_executor(self._sys, fn, *args)

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
        self._sys.shutdown(wait=False, cancel_futures=True)
