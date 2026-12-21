"""The assistant's eyes: a vision model that looks at a screenshot and says what to do next, as JSON.

Local first, like OpenSky: a small Qwen3-VL in Ollama (free, offline). With a cloud key from a service that has a
vision model (Gemini, OpenAI, OpenRouter), that one is used and the local one stands behind it. Groq has no public
vision model any more, so with Groq the local one does the looking.

Every answer is JSON in a fixed shape (Ollama's structured outputs, or the service's JSON mode): small models are
far more reliable that way than with tool calling.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time

import aiohttp

from .gpu import CONTEXT, KEEP_ALIVE, fits
from .llm import DEFAULT_URL, AiUnavailable

log = logging.getLogger(__name__)

SUGGESTED = "qwen3-vl:2b-instruct"          # 1.9 GB: sits on a 4 GB laptop GPU
KEEP = KEEP_ALIVE                            # keep the model loaded between requests
# Every request to the model uses exactly these settings: a different context size makes Ollama load the model
# all over again, and Ollama's own default (2048 tokens on older versions) cut screen tasks off half way.
OPTIONS = {"temperature": 0, "num_ctx": CONTEXT}
# Installed vision models, best first (the 4B is clearly better at screens; the 8B only on a big GPU)
PREFERRED = ("qwen3-vl:4b-instruct", "qwen3-vl:4b", "qwen3-vl:2b-instruct", "qwen3-vl:2b", "qwen3-vl:8b-instruct",
             "qwen3-vl:8b", "qwen3-vl", "qwen2.5vl:3b", "qwen2.5vl:7b", "qwen2.5vl", "gemma3:4b", "gemma3",
             "minicpm-v", "llava-phi3", "llava", "moondream")
CHOICES = (("qwen3-vl:2b-instruct", "Qwen3-VL 2B: fast, 1.9 GB (recommended for a 4 GB GPU)"),
           ("qwen3-vl:4b-instruct", "Qwen3-VL 4B: smarter, 3.3 GB (6 GB+ GPU)"),
           ("qwen3-vl:8b-instruct", "Qwen3-VL 8B: best, 6.1 GB (8 GB+ GPU)"))
CLOUD = {"gemini": "gemini-2.5-flash", "openai": "gpt-4o-mini", "openrouter": "openai/gpt-4o-mini", "groq": None}
_VISION_WORDS = ("vl", "vision", "llava", "moondream", "minicpm-v", "gemma3")


def parse_json(text: str) -> dict:
    """The first JSON object in a reply (models sometimes wrap it in ``` or add words around it)."""
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        obj = json.loads(t)
        return obj if isinstance(obj, dict) else {}
    except ValueError:
        pass
    depth, start = 0, -1
    for i, ch in enumerate(t):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0 and start >= 0:
                try:
                    obj = json.loads(t[start:i + 1])
                    return obj if isinstance(obj, dict) else {}
                except ValueError:
                    start = -1
    return {}


class LocalVision:
    """A vision model in Ollama."""

    def __init__(self, url: str = DEFAULT_URL, model: str = "", timeout: float = 120.0):
        self.url, self.model, self.timeout = url.rstrip("/"), model, timeout
        self.sizes: dict[str, int] = {}
        self._picked: str | None = None
        self._checked = 0.0
        self.where = "this PC"
        self.last: dict = {}

    async def _tags(self) -> list[str]:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4)) as s:
                async with s.get(self.url + "/api/tags") as r:
                    data = await r.json(content_type=None)
        except (aiohttp.ClientError, OSError, TimeoutError) as e:
            raise AiUnavailable("Ollama isn't running on this PC (ollama.com, free).") from e
        models = [m for m in data.get("models", []) if isinstance(m, dict)]
        self.sizes = {m.get("name", ""): int(m.get("size") or 0) for m in models}
        return [m.get("name", "") for m in models]

    def fitting(self, names: list[str]) -> list[str]:
        """The models that fit on this GPU (all of them when none does: better slow than nothing)."""
        ok = [n for n in names if fits(n, self.sizes.get(n))]
        if len(ok) < len(names):
            log.info("Too big for this GPU, not used: %s", ", ".join(n for n in names if n not in ok))
        return ok or sorted(names, key=lambda n: self.sizes.get(n) or 0)

    async def _can_see(self, name: str) -> bool:
        """Ollama says which models take pictures (newer versions); the name says it for older ones."""
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4)) as s:
                async with s.post(self.url + "/api/show", json={"model": name}) as r:
                    data = await r.json(content_type=None)
            caps = data.get("capabilities") if isinstance(data, dict) else None
            if isinstance(caps, list):
                return "vision" in caps
        except (aiohttp.ClientError, OSError, TimeoutError, ValueError):
            pass
        return any(w in name.lower() for w in _VISION_WORDS)

    async def installed(self) -> list[str]:
        out = []
        for n in await self._tags():
            if any(w in n.lower() for w in _VISION_WORDS) and await self._can_see(n):
                out.append(n)
        return out

    async def pick(self) -> str:
        if self.model:
            return self.model
        if self._picked and time.monotonic() - self._checked < 120:
            return self._picked
        names = await self.installed()
        self._checked = time.monotonic()
        if not names:
            self._picked = None
            raise AiUnavailable(f"No vision model yet. Install {SUGGESTED} from DeskMat's Assistant page "
                                f"(or run: ollama pull {SUGGESTED}).")
        names = self.fitting(names)
        for want in PREFERRED:
            for n in names:
                if n == want or n.startswith(want + ":") or (":" not in want and n.split(":")[0] == want):
                    if self._picked != n:
                        log.info("Screen tasks use the vision model %s", n)
                    self._picked = n
                    return n
        self._picked = names[0]
        return names[0]

    async def chat(self, messages: list[dict], fmt: dict | None = None, max_tokens: int = 384) -> str:
        """One reply, as OpenSky asks Qwen3-VL: temperature 0, no thinking, and no num_ctx of our own: a context
        size that differs from the one the model was loaded with makes Ollama load it all over again (that, and
        a warm-up with other settings, made a 2-second plan take 17)."""
        model = await self.pick()
        body = {"model": model, "stream": False, "messages": messages, "keep_alive": KEEP,
                "think": False, "options": {**OPTIONS, "num_predict": max_tokens}}
        if fmt is not None:
            body["format"] = fmt
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.timeout)) as s:
                async with s.post(self.url + "/api/chat", json=body) as r:
                    data = await r.json(content_type=None)
                    status = r.status
        except TimeoutError as e:
            raise AiUnavailable(f"{model} took over {self.timeout:.0f}s. It may still be loading, or running on the "
                                "CPU: in a terminal, 'ollama ps' shows which.") from e
        except (aiohttp.ClientError, OSError) as e:
            raise AiUnavailable("Ollama stopped answering. Is it still running?") from e
        if isinstance(data, dict) and data.get("error"):
            if "think" in str(data["error"]).lower():           # a model that can't be told not to think
                body.pop("think", None)
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.timeout)) as s:
                    async with s.post(self.url + "/api/chat", json=body) as r:
                        data = await r.json(content_type=None)
            if isinstance(data, dict) and data.get("error"):
                raise AiUnavailable(f"Ollama: {data['error']}")
        if status >= 400 and not isinstance(data, dict):
            raise AiUnavailable(f"Ollama returned {status}.")
        msg = (data or {}).get("message") or {}
        self.last = {k: data.get(k) for k in ("total_duration", "load_duration", "prompt_eval_count", "eval_count",
                                              "done_reason") if isinstance(data, dict)}
        return str(msg.get("content") or "")

    async def ask(self, system: str, text: str, image_b64: str | None, schema: dict, max_tokens: int = 300) -> dict:
        user = {"role": "user", "content": text}
        if image_b64:
            user["images"] = [image_b64]
        return parse_json(await self.chat([{"role": "system", "content": system}, user], schema, max_tokens))

    async def warm_up(self, tries: int = 12, wait: float = 10.0) -> None:
        """Loads the model now, with the same settings every request uses (so nothing reloads later).
        Right after signing in to Windows, DeskMat often starts before Ollama does: it tries again for about two
        minutes, so the first request after a restart is quick too."""
        for i in range(tries):
            try:
                model = await self.pick()
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=240)) as s:
                    async with s.post(self.url + "/api/chat", json={"model": model, "messages": [], "keep_alive": KEEP,
                                                                    "options": dict(OPTIONS)}) as r:
                        await r.read()
                log.info("%s is loaded", model)
                return
            except (AiUnavailable, aiohttp.ClientConnectorError) as e:
                if i == tries - 1:
                    log.info("warm up: %s", e)
                    return
                await asyncio.sleep(wait)              # Ollama is still starting
            except Exception as e:  # noqa: BLE001
                log.info("warm up: %s", e)
                return

    async def loaded(self) -> list[dict]:
        """What Ollama has in memory, and how much of it is on the GPU (Ollama's /api/ps)."""
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4)) as s:
                async with s.get(self.url + "/api/ps") as r:
                    data = await r.json(content_type=None)
            return [{"model": m.get("name"), "gpu": round(100 * (m.get("size_vram") or 0) / max(1, m.get("size") or 1)),
                     "size_gb": round((m.get("size") or 0) / 1e9, 2), "context": m.get("context_length")}
                    for m in data.get("models", [])]
        except Exception:  # noqa: BLE001
            return []

    async def status(self) -> dict:
        try:
            model = await self.pick()
            return {"ok": True, "model": model, "where": self.where}
        except AiUnavailable as e:
            try:
                await self._tags()
                ollama = True
            except AiUnavailable:
                ollama = False
            return {"ok": False, "error": str(e), "ollama": ollama, "suggest": SUGGESTED}

    async def pull(self, model: str):
        """Downloads a model in Ollama; yields {"status", "completed", "total"} as it goes."""
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, sock_read=600)) as s:
            async with s.post(self.url + "/api/pull", json={"model": model, "stream": True}) as r:
                async for line in r.content:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except ValueError:
                        continue
                    if data.get("error"):
                        raise AiUnavailable(f"Ollama: {data['error']}")
                    yield data
        self._picked, self._checked = None, 0.0


# The model that plans (text is enough; a vision model doubles as one, so only one model sits in memory).
# Best first; models that don't fit the GPU are skipped (gpu.fits), so on a 4 GB card the vision model that also
# does the looking (Qwen3-VL 2B) plans too, and nothing else is ever loaded beside it.
BRAIN = ("qwen3-vl:4b-instruct", "qwen3-vl:4b", "qwen3:4b", "qwen2.5:7b", "qwen3-vl:2b-instruct", "qwen3-vl:2b",
         "qwen2.5:3b", "llama3.2:3b", "qwen3:1.7b", "qwen2.5:1.5b", "llama3.2:1b")


class LocalBrain(LocalVision):
    """The planning model in Ollama: any good small model (a vision one counts, and is preferred when it's as
    good, so the same model plans and looks)."""

    async def installed(self) -> list[str]:
        return [n for n in await self._tags() if not any(w in n for w in ("embed", "whisper"))]

    async def pick(self) -> str:
        if self.model:
            return self.model
        if self._picked and time.monotonic() - self._checked < 120:
            return self._picked
        names = self.fitting(await self.installed())
        self._checked = time.monotonic()
        for want in BRAIN:
            for n in names:
                if n == want or n.startswith(want + ":") or (":" not in want and n.split(":")[0] == want):
                    if self._picked != n:
                        log.info("The planner uses %s", n)
                    self._picked = n
                    return n
        if names:
            self._picked = names[0]
            return names[0]
        raise AiUnavailable(f"Ollama has no model yet. Install {SUGGESTED} from DeskMat's Assistant page.")


class CloudVision:
    """A vision model behind an OpenAI-compatible API with your own key."""

    def __init__(self, base_url: str, key: str, model: str, name: str, timeout: float = 45.0):
        self.url, self.key, self.model, self.where, self.timeout = base_url.rstrip("/"), key, model, name, timeout

    async def pick(self) -> str:
        return self.model

    async def chat(self, messages: list[dict], fmt: dict | None = None, max_tokens: int = 384) -> str:
        """Ollama-style messages (images in "images") to an OpenAI-compatible service."""
        conv = []
        for m in messages:
            if m.get("images"):
                parts = [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b}} for b in m["images"]]
                conv.append({"role": m["role"], "content": parts + [{"type": "text", "text": m.get("content", "")}]})
            else:
                conv.append({"role": m["role"], "content": m.get("content", "")})
        body = {"model": self.model, "temperature": 0, "max_tokens": max_tokens, "messages": conv}
        if fmt is not None:
            body["response_format"] = {"type": "json_object"}
            conv[-1] = dict(conv[-1])
            note = "\n\nReply with one JSON object only, with these keys: " + ", ".join(fmt.get("properties", {}))
            if isinstance(conv[-1]["content"], list):
                conv[-1]["content"] = conv[-1]["content"] + [{"type": "text", "text": note}]
            else:
                conv[-1]["content"] += note
        if "gpt-oss" in self.model:
            body["reasoning_effort"] = "low"
            body["max_tokens"] = max(max_tokens, 1500)
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.timeout)) as s:
                async with s.post(self.url + "/chat/completions", json=body,
                                  headers={"Authorization": f"Bearer {self.key}"}) as r:
                    data = await r.json(content_type=None)
                    status = r.status
        except TimeoutError as e:
            raise AiUnavailable(f"{self.where} took over {self.timeout:.0f}s.") from e
        except (aiohttp.ClientError, OSError) as e:
            raise AiUnavailable(f"{self.where} couldn't be reached.") from e
        if status >= 400 or not isinstance(data, dict) or "choices" not in data:
            err = (data.get("error") or {}) if isinstance(data, dict) else {}
            raise AiUnavailable(f"{self.where}: {(err.get('message') if isinstance(err, dict) else err) or status}")
        return str(((data["choices"][0] or {}).get("message") or {}).get("content") or "")

    async def ask(self, system: str, text: str, image_b64: str | None, schema: dict, max_tokens: int = 300) -> dict:
        parts = [{"type": "text", "text": text + "\n\nAnswer with one JSON object only, with these keys: " +
                  ", ".join(schema.get("properties", {}))}]
        if image_b64:
            parts.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + image_b64}})
        body = {"model": self.model, "temperature": 0.1, "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": parts if image_b64 else parts[0]["text"]}]}
        if "gpt-oss" in self.model:                 # it thinks first: keep that short, and leave room for the answer
            body["reasoning_effort"] = "low"
            body["max_tokens"] = max(max_tokens, 1500)
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.timeout)) as s:
                async with s.post(self.url + "/chat/completions", json=body,
                                  headers={"Authorization": f"Bearer {self.key}"}) as r:
                    data = await r.json(content_type=None)
                    status = r.status
        except TimeoutError as e:
            raise AiUnavailable(f"{self.where} took over {self.timeout:.0f}s.") from e
        except (aiohttp.ClientError, OSError) as e:
            raise AiUnavailable(f"{self.where} couldn't be reached.") from e
        if status >= 400 or not isinstance(data, dict) or "choices" not in data:
            err = (data.get("error") or {}) if isinstance(data, dict) else {}
            raise AiUnavailable(f"{self.where}: {(err.get('message') if isinstance(err, dict) else err) or status}")
        return parse_json(((data["choices"][0] or {}).get("message") or {}).get("content") or "")

    async def status(self) -> dict:
        return {"ok": bool(self.key), "model": self.model, "where": self.where}


class Eyes:
    """The vision models to try, in order (cloud first when it has one, then this PC)."""

    def __init__(self, *models):
        self.models = [m for m in models if m is not None]
        self._ready: tuple[float, bool] = (0.0, False)

    @property
    def local(self) -> LocalVision | None:
        return next((m for m in self.models if isinstance(m, LocalVision)), None)

    async def ready(self) -> bool:
        """Whether any vision model can be used now (checked at most every 30 s)."""
        at, ok = self._ready
        if time.monotonic() - at < 30:
            return ok
        ok = False
        for m in self.models:
            st = await m.status()
            if st.get("ok"):
                ok = True
                break
        self._ready = (time.monotonic(), ok)
        return ok

    def forget(self) -> None:
        self._ready = (0.0, False)

    async def ask(self, system: str, text: str, image_b64: str | None, schema: dict, max_tokens: int = 300) -> dict:
        last = None
        for m in self.models:
            try:
                return await m.ask(system, text, image_b64, schema, max_tokens)
            except AiUnavailable as e:
                log.info("Vision fallback: %s", e)
                last = e
        raise last or AiUnavailable("No vision model is set up.")

    async def chat(self, messages: list[dict], fmt: dict | None = None, max_tokens: int = 384) -> str:
        last = None
        for m in self.models:
            try:
                return await m.chat(messages, fmt, max_tokens)
            except AiUnavailable as e:
                log.info("Vision fallback: %s", e)
                last = e
        raise last or AiUnavailable("No vision model is set up.")

    async def status(self) -> dict:
        for m in self.models:
            st = await m.status()
            if st.get("ok"):
                return st
        return await self.models[-1].status() if self.models else {"ok": False, "error": "Off."}

    async def name(self) -> str:
        for m in self.models:
            try:
                return f"{await m.pick()} ({m.where})"
            except AiUnavailable:
                continue
        return "the vision model"
