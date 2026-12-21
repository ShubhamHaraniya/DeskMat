"""The AI on this PC: Ollama (https://ollama.com), free and offline.

Talks to Ollama's local HTTP API with tool calling. No key, nothing leaves the PC. When Ollama isn't installed or
has no suitable model, `status()` says what to do and the built-in commands keep working.
"""
from __future__ import annotations

import json
import re
import logging

import aiohttp

from .gpu import CONTEXT, KEEP_ALIVE

log = logging.getLogger(__name__)

DEFAULT_URL = "http://127.0.0.1:11434"
# Models with tool calling that fit a laptop GPU, best first. The first one installed is used.
PREFERRED = ("qwen3:4b", "qwen2.5:7b", "qwen2.5:3b", "llama3.2:3b", "qwen2.5:1.5b", "qwen3:1.7b", "llama3.2:1b", "qwen3", "qwen2.5", "llama3.2", "llama3.1",
             "mistral", "granite3.3", "phi4-mini")
SUGGESTED = "qwen2.5:1.5b"   # about 1 GB; small enough to sit on the laptop GPU next to voice later


_SENTENCE_END = re.compile(r"[.!?](?:\s|$)")


def _said_enough(text: str) -> bool:
    """Two sentences of plain talk (or one long one) is a whole answer for a command box."""
    t = text.strip()
    if not t or t[0] in "<{[`":                    # a tool call written as text: never cut it
        return False
    return len(_SENTENCE_END.findall(t + " ")) >= 2 or (len(_SENTENCE_END.findall(t + " ")) >= 1 and len(t) > 120)


class AiUnavailable(Exception):
    """Ollama is missing, stopped, or has no model; the message says what to do."""


class Ollama:
    def __init__(self, url: str = DEFAULT_URL, model: str = "", timeout: float = 60.0):
        self.url = url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._picked: str | None = None

    async def models(self) -> list[str]:
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4)) as s:
                async with s.get(self.url + "/api/tags") as r:
                    data = await r.json(content_type=None)
        except (aiohttp.ClientError, OSError, TimeoutError) as e:
            raise AiUnavailable("Ollama isn't running on this PC. Install it from ollama.com (free), then run: "
                                f"ollama pull {SUGGESTED}") from e
        return [m.get("name", "") for m in data.get("models", []) if isinstance(m, dict)]

    async def pick(self) -> str:
        if self.model:
            return self.model
        if self._picked:
            return self._picked
        names = await self.models()
        if not names:
            raise AiUnavailable(f"Ollama has no model yet. Run: ollama pull {SUGGESTED}")
        from .gpu import fits
        names = [n for n in names if fits(n)] or names       # a model too big for the GPU runs on the CPU: slow
        for want in PREFERRED:
            for n in names:
                if n == want or n.startswith(want + ":") or (":" not in want and n.split(":")[0] == want):
                    self._picked = n
                    log.info("Assistant uses the Ollama model %s", n)
                    return n
        self._picked = names[0]
        log.info("Assistant uses the Ollama model %s (not one known for tool calling)", names[0])
        return names[0]

    async def chat(self, messages: list[dict], tools: list[dict], max_tokens: int = 200, short: bool = True) -> dict:
        """One turn. Returns the assistant message: {"content": str, "tool_calls": [{"name", "arguments"}]}.

        Streams the answer: tool calls are collected as they come, and a plain spoken reply is cut after its
        first sentence or two, because small models keep talking long after they've answered."""
        model = await self.pick()
        body = {"model": model, "messages": messages, "tools": tools, "stream": True,
                "options": {"temperature": 0.1, "num_predict": max_tokens, "num_ctx": CONTEXT}, "keep_alive": KEEP_ALIVE}
        if model.startswith("qwen3"):
            body["think"] = False          # Qwen3 "thinks" first by default: slower, and no better at commands
        content, raw_calls = "", []
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.timeout)) as s:
                async with s.post(self.url + "/api/chat", json=body) as r:
                    async for line in r.content:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                        except ValueError:
                            continue
                        if "error" in data:
                            raise AiUnavailable(f"Ollama: {data['error']}")
                        msg = data.get("message") or {}
                        content += msg.get("content") or ""
                        raw_calls += msg.get("tool_calls") or []
                        if data.get("done"):
                            break
                        if short and not raw_calls and _said_enough(content):
                            break                  # closing the stream stops Ollama generating
        except TimeoutError as e:
            raise AiUnavailable(f"The AI ({model}) took over {self.timeout:.0f}s. In a terminal, 'ollama ps' shows "
                                "whether it runs on the GPU; 'ollama run " + model + " hi' tests it alone.") from e
        except (aiohttp.ClientError, OSError) as e:
            raise AiUnavailable("Ollama stopped answering. Is it still running?") from e
        calls = []
        for c in raw_calls:
            fn = c.get("function") or {}
            args = fn.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            calls.append({"name": fn.get("name", ""), "arguments": args if isinstance(args, dict) else {}})
        return {"content": content.strip(), "tool_calls": calls}

    async def warm_up(self) -> float:
        """Loads the model into memory now (the first load can take a while), so the first command is quick.
        Returns the seconds it took; raises AiUnavailable."""
        import time
        model = await self.pick()
        start = time.perf_counter()
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=180)) as s:
                async with s.post(self.url + "/api/chat", json={
                        "model": model, "messages": [{"role": "user", "content": "hi"}], "stream": False,
                        "options": {"num_predict": 1, "num_ctx": CONTEXT}, "keep_alive": KEEP_ALIVE}) as r:
                    raw = await r.text()
        except (aiohttp.ClientError, OSError, TimeoutError) as e:
            raise AiUnavailable(f"Loading {model} failed or took over 3 minutes.") from e
        try:
            data = json.loads(raw.strip().splitlines()[-1]) if raw.strip() else {}
        except ValueError:
            data = {}
        if isinstance(data, dict) and "error" in data:
            raise AiUnavailable(f"Ollama: {data['error']}")
        return time.perf_counter() - start

    async def status(self) -> dict:
        try:
            names = await self.models()
            model = await self.pick()
            return {"ok": True, "model": model, "models": names, "where": "this PC"}
        except AiUnavailable as e:
            return {"ok": False, "error": str(e)}


# ---- a cloud AI with your own key (OpenAI-compatible: Groq, OpenRouter, OpenAI, Gemini) ---------------
PRESETS = {
    "groq": ("Groq (free tier)", "https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1", "openai/gpt-4o-mini"),
    "openai": ("OpenAI", "https://api.openai.com/v1", "gpt-4o-mini"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.5-flash"),
}


def _to_openai(messages: list[dict]) -> list[dict]:
    """Ollama-style messages (tool results by name) -> OpenAI's (tool results by call id)."""
    out, waiting, n = [], [], 0
    for m in messages:
        role = m.get("role")
        if role == "assistant" and m.get("tool_calls"):
            calls = []
            for c in m["tool_calls"]:
                n += 1
                fn = c.get("function", {})
                calls.append({"id": f"call_{n}", "type": "function",
                              "function": {"name": fn.get("name", ""), "arguments": json.dumps(fn.get("arguments") or {})}})
            waiting = [c["id"] for c in calls]
            out.append({"role": "assistant", "content": m.get("content") or None, "tool_calls": calls})
        elif role == "tool":
            cid = waiting.pop(0) if waiting else f"call_{n}"
            out.append({"role": "tool", "tool_call_id": cid, "content": str(m.get("content", ""))})
        elif m.get("images"):          # pictures for a vision model: OpenAI's content parts
            parts = [{"type": "text", "text": str(m.get("content", ""))}]
            parts += [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + b}} for b in m["images"]]
            out.append({"role": role, "content": parts})
        else:
            out.append({"role": role, "content": m.get("content", "")})
    return out


# When a service retires the model asked for, the first of these it still has is used instead.
CLOUD_PREFERRED = ("gpt-oss-120b", "gpt-oss-20b", "gemini-2.5-flash", "gemini-flash", "flash", "gpt-4o-mini", "gpt-4.1-mini",
                   "llama", "qwen")


class CloudAI:
    """Any OpenAI-compatible chat API with your own key. Same interface as Ollama."""

    def __init__(self, base_url: str, key: str, model: str, timeout: float = 30.0, name: str = "Cloud AI"):
        self.url = base_url.rstrip("/")
        self.key, self.model, self.timeout, self.name = key, model, timeout, name

    async def pick(self) -> str:
        return self.model

    async def warm_up(self) -> float:
        return 0.0

    async def _other_model(self) -> str | None:
        """The model asked for is gone: pick one the service still has (once)."""
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as s:
                async with s.get(self.url + "/models", headers={"Authorization": f"Bearer {self.key}"}) as r:
                    data = await r.json(content_type=None)
        except (aiohttp.ClientError, OSError, TimeoutError, ValueError):
            return None
        ids = [str(m.get("id", "")) for m in (data.get("data") or []) if isinstance(m, dict)] if isinstance(data, dict) else []
        ids = [i.removeprefix("models/") for i in ids if i and not any(w in i for w in ("whisper", "tts", "guard", "embed", "vision"))]
        for want in CLOUD_PREFERRED:
            for i in ids:
                if want in i:
                    return i
        return ids[0] if ids else None

    async def chat(self, messages: list[dict], tools: list[dict], max_tokens: int = 200, short: bool = True) -> dict:
        try:
            return await self._chat(messages, tools, max_tokens)
        except AiUnavailable as e:
            if not re.search(r"model|not found|does not exist|decommission|404", str(e), re.I) or getattr(self, "_switched", False):
                raise
            self._switched = True
            other = await self._other_model()
            if not other or other == self.model:
                raise
            log.info("%s: %s is gone; using %s", self.name, self.model, other)
            self.model = other
            return await self._chat(messages, tools, max_tokens)

    async def _chat(self, messages: list[dict], tools: list[dict], max_tokens: int) -> dict:
        body = {"model": self.model, "messages": _to_openai(messages), "temperature": 0.1, "max_tokens": max_tokens}
        if "gpt-oss" in self.model:
            # gpt-oss thinks before it answers: keep that short, and leave it room so the answer isn't cut off
            body["reasoning_effort"] = "low"
            body["max_tokens"] = max(max_tokens, 1200)
        if tools:
            body["tools"] = tools
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=self.timeout)) as s:
                async with s.post(self.url + "/chat/completions", json=body,
                                  headers={"Authorization": f"Bearer {self.key}"}) as r:
                    data = await r.json(content_type=None)
                    status = r.status
        except TimeoutError as e:
            raise AiUnavailable(f"{self.name} took over {self.timeout:.0f}s.") from e
        except (aiohttp.ClientError, OSError) as e:
            raise AiUnavailable(f"{self.name} couldn't be reached. Is the PC online?") from e
        if status >= 400 or not isinstance(data, dict) or "choices" not in data:
            err = (data.get("error") or {}) if isinstance(data, dict) else {}
            msg = err.get("message") if isinstance(err, dict) else str(err)
            hint = " Check the key in DeskMat's Assistant settings." if status in (401, 403) else ""
            raise AiUnavailable(f"{self.name}: {msg or f'error {status}'}.{hint}")
        msg = (data["choices"][0] or {}).get("message") or {}
        calls = []
        for c in msg.get("tool_calls") or []:
            fn = c.get("function") or {}
            args = fn.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args or "{}")
                except ValueError:
                    args = {}
            calls.append({"name": fn.get("name", ""), "arguments": args if isinstance(args, dict) else {}})
        return {"content": (msg.get("content") or "").strip(), "tool_calls": calls}

    async def status(self) -> dict:
        if not self.key:
            return {"ok": False, "error": f"No key for {self.name} yet."}
        return {"ok": True, "model": self.model, "where": self.name}


class Chain:
    """The first AI that answers: the cloud one first when you set a key, then the one on this PC."""

    def __init__(self, *ais):
        self.ais = [a for a in ais if a is not None]

    @property
    def primary(self):
        return self.ais[0]

    async def pick(self) -> str:
        return await self.primary.pick()

    async def warm_up(self) -> float:
        took = 0.0
        for a in self.ais:
            try:
                took += await a.warm_up()
            except AiUnavailable:
                pass
        return took

    async def chat(self, messages, tools, max_tokens: int = 200, short: bool = True) -> dict:
        last = None
        for a in self.ais:
            try:
                return await a.chat(messages, tools, max_tokens=max_tokens, short=short)
            except AiUnavailable as e:
                log.info("AI fallback: %s", e)
                last = e
        raise last or AiUnavailable("No AI is set up.")

    async def status(self) -> dict:
        for a in self.ais:
            st = await a.status()
            if st.get("ok"):
                return st
        return await self.ais[-1].status()
