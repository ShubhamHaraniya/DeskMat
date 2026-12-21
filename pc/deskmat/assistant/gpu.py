"""How much the graphics card can hold, so the AI fits on it.

On a 4 GB laptop GPU (an RTX 3050, say) one small model fits: Qwen3-VL 2B is 1.1 GB of weights plus a 0.8 GB
picture encoder, and its memory for a 4096-token conversation adds about 0.5 GB. A 4B model (3.3 GB) or two models
at once don't fit: Ollama then puts part of the model on the CPU, and every answer takes several times longer
(a plan took 17 s, a look at the screen over 90 s in the logs). So:

* every request to Ollama uses the same context size (CONTEXT): a different one makes Ollama load the model again,
  and leaving it to Ollama's own default (2048 on older versions) cut screen tasks off in the middle;
* the planner and the eyes use the same model, picked to fit (fits());
* speech recognition only goes on the GPU when there is room left beside the model (voice decides with free_mb()).
"""
from __future__ import annotations

import logging
import re
import time

log = logging.getLogger(__name__)

CONTEXT = 4096            # tokens: a screenshot (~1200) + Windows' list of controls (~800) + instructions and steps
KEEP_ALIVE = "60m"         # keep the model loaded between requests
_cache: tuple[float, int, int] | None = None


def memory() -> tuple[int, int]:
    """(total, free) MB of the first NVIDIA GPU, or (0, 0) when there's none (or no driver). Cached for 20 s."""
    global _cache
    now = time.monotonic()
    if _cache and now - _cache[0] < 20:
        return _cache[1], _cache[2]
    total = free = 0
    try:
        import pynvml
        pynvml.nvmlInit()
        try:
            h = pynvml.nvmlDeviceGetHandleByIndex(0)
            info = pynvml.nvmlDeviceGetMemoryInfo(h)
            total, free = int(info.total // 2**20), int(info.free // 2**20)
        finally:
            pynvml.nvmlShutdown()
    except Exception as e:  # noqa: BLE001 - no NVIDIA GPU, no driver, or no nvidia-ml-py
        log.debug("GPU memory: %s", e)
    _cache = (now, total, free)
    return total, free


def free_mb() -> int:
    return memory()[1]


def total_mb() -> int:
    return memory()[0]


def params_b(name: str) -> float | None:
    """The size in billions of parameters from a model's name ("qwen3-vl:2b-instruct" -> 2.0)."""
    m = re.search(r"[:\-_](\d+(?:\.\d+)?)b\b", name.lower())
    return float(m.group(1)) if m else None


def fits(name: str, size_bytes: int | None = None, total: int | None = None) -> bool:
    """Whether a model fits on this GPU with room for its context (no GPU: anything goes, it all runs on the CPU)."""
    total = total_mb() if total is None else total
    if total <= 0:
        return True
    if size_bytes:
        need = size_bytes / 2**20 + 700                 # weights + context memory + working space
        return need <= total * 0.9
    p = params_b(name)
    if p is None:
        return True
    limit = 2.5 if total < 6000 else 5 if total < 10000 else 9 if total < 14000 else 99
    return p <= limit


def describe() -> str:
    total, free = memory()
    return f"{total} MB GPU ({free} MB free)" if total else "no NVIDIA GPU found"


__all__ = ["CONTEXT", "KEEP_ALIVE", "memory", "free_mb", "total_mb", "fits", "params_b", "describe"]
