"""DeskMat's AI check: runs every AI piece on THIS PC, the way the app runs it, and writes what happened.

    python -m deskmat.selftest [--mic] [--skip-voice] [--skip-vision]

Writes %APPDATA%\\DeskMat\\logs\\ai-check.txt (and the pictures it used, next to it), so a problem can be seen
instead of guessed:

1. the setup: Python, packages, Qt (the native island), screen size and DPI
2. Ollama: running, which models, whether the vision model loads on the GPU, how long a request takes
3. Whisper: both models load (on which device, how fast), and transcribe spoken test sentences (Windows' own
   voice, at a normal and a quiet level, and with room noise) -> word error rate and time
4. the vision model on a made-up window with known buttons: does it point inside the right button? (OpenSky's
   protocol, our real code)
5. reading: the model reads a made-up page and answers a question about it
6. your real screen: what the vision model is sent (saved as a picture, so you can see DeskMat's own island
   isn't in it) and its summary
7. understanding requests: the planner on a list of open windows and tabs, with the time each takes
8. (--mic) you say three sentences; the real recording path hears them

Nothing here clicks or types on your PC.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import re
import sys
import time
import traceback

from .core.paths import default_data_dir

DATA = default_data_dir()
OUT = DATA / "logs"
REPORT = OUT / "ai-check.txt"
LINES: list[str] = []


def say(text: str = "") -> None:
    print(text, flush=True)
    LINES.append(text)
    OUT.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(LINES) + "\n", encoding="utf-8")


def head(text: str) -> None:
    say()
    say(f"== {text} " + "=" * max(0, 70 - len(text)))


def section(fn):
    async def run(*a, **k):
        t = time.perf_counter()
        try:
            await fn(*a, **k)
        except Exception as e:  # noqa: BLE001 - the report carries on
            say(f"!! FAILED: {type(e).__name__}: {e}")
            say("   " + traceback.format_exc().strip().replace("\n", "\n   ")[-1500:])
        say(f"   ({time.perf_counter() - t:.1f}s)")
    return run


# ---- 1. setup ----------------------------------------------------------------------------------------------
@section
async def setup() -> None:
    head("1. Setup")
    say(f"Python {sys.version.split()[0]} at {sys.executable}")
    say(f"Windows {platform.version()}  machine {platform.machine()}")
    for mod in ("faster_whisper", "ctranslate2", "onnxruntime", "PySide6", "uiautomation", "PIL", "numpy",
                "sounddevice", "aiohttp", "comtypes"):
        try:
            m = __import__(mod)
            say(f"  {mod:15} {getattr(m, '__version__', 'ok')}")
        except Exception as e:  # noqa: BLE001
            say(f"  {mod:15} MISSING ({e})")
    try:
        import ctranslate2
        say(f"  CUDA devices seen by ctranslate2: {ctranslate2.get_cuda_device_count()}")
    except Exception as e:  # noqa: BLE001
        say(f"  ctranslate2 CUDA check: {e}")
    from .voice import _cuda_works
    say(f"  Whisper will use the GPU: {_cuda_works()}  (needs cuBLAS 12; else CPU int8)")
    from . import qtload
    try:
        say(f"  Qt runtime loaded first: {qtload.preload()}")
        err = qtload.check()
        say("  Native island (Qt): OK" if not err else f"  Native island (Qt): FAILS: {err}")
    except Exception as e:  # noqa: BLE001
        say(f"  Native island (Qt): FAILS: {e}")
    if sys.platform == "win32":
        import ctypes
        from .platform.windows import _dpi_aware, screen
        _dpi_aware()                                       # as the app does at start
        u = ctypes.windll.user32
        img = screen.grab(None)
        say(f"  Screen as captured: {img.width}x{img.height}; as Windows reports to DeskMat: "
            f"{u.GetSystemMetrics(0)}x{u.GetSystemMetrics(1)}  (must match, or clicks land in the wrong place)")


# ---- 2. Ollama ---------------------------------------------------------------------------------------------
@section
async def ollama(ctx: dict) -> None:
    head("2. Ollama")
    import aiohttp

    from .assistant.vision import DEFAULT_URL
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as c:
        async with c.get(f"{DEFAULT_URL}/api/version") as r:
            v = await r.json()
        async with c.get(f"{DEFAULT_URL}/api/tags") as r:
            tags = (await r.json()).get("models", [])
    say(f"Ollama {v.get('version')} at {DEFAULT_URL}")
    for m in tags:
        d = m.get("details", {})
        say(f"  {m['name']:28} {m.get('size', 0) / 1e9:.1f} GB  {d.get('parameter_size', '')} "
            f"{d.get('quantization_level', '')}")
    from .assistant.settings import Settings, make_brain, make_eyes
    s = Settings(DATA)
    eyes, brain = make_eyes(s), make_brain(s)
    ctx.update(eyes=eyes, brain=brain)
    say(f"Vision model DeskMat picks: {await eyes.name() if await eyes.ready() else 'NONE'}")
    say(f"Planner model DeskMat picks: {await brain.name() if await brain.ready() else 'NONE'}")
    local = eyes.local
    if local is None or not await eyes.ready():
        say("!! No vision model: install qwen3-vl:2b-instruct (ollama pull qwen3-vl:2b-instruct)")
        return
    t = time.perf_counter()
    await local.warm_up()
    say(f"Warm-up (load) took {time.perf_counter() - t:.1f}s")
    from .assistant import gpu
    say(f"Graphics card: {gpu.describe()}; context for every request: {gpu.CONTEXT} tokens")
    loaded = await local.loaded()
    for p in loaded:
        say(f"  loaded: {p}")
    if len(loaded) > 1:
        say("!! More than one model is loaded: on a 4 GB GPU they push each other onto the CPU")
    for p in loaded:
        if p.get("gpu", 100) < 100:
            say(f"!! Only {p['gpu']}% of {p['model']} is on the GPU (the rest runs on the CPU, several times slower). "
                "Close other GPU programs, or run scripts\\start-assistant.ps1 (one model at a time, smaller context memory).")
    t = time.perf_counter()
    out = await eyes.chat([{"role": "user", "content": "Reply with the single word: ready"}], None, 10)
    say(f"A tiny text request: {out.strip()!r} in {time.perf_counter() - t:.1f}s  timing {local.last}")
    if (local.last or {}).get("load_duration", 0) > 1e9:
        say("!! The model was loaded AGAIN for that request: something asks with different settings")


# ---- 3. Whisper --------------------------------------------------------------------------------------------
SENTENCES = [
    "open youtube and play arijit singh",
    "take me to the tab where chatgpt is open",
    "set the volume to forty percent",
    "summarize the current screen",
    "pause the music",
    "click the subscribe button",
    "search for weather in mumbai tomorrow",
    "show me where the settings button is",
]


def wer(ref: str, hyp: str) -> float:
    norm = {"40": "forty", "%": " percent", "summarise": "summarize", "chat gpt": "chatgpt", "you tube": "youtube"}
    def words(t):
        t = t.lower()
        for a, b in norm.items():
            t = t.replace(a, b)
        return re.findall(r"[a-z0-9']+", t)
    r, h = words(ref), words(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev = cur
    return d[len(h)] / max(1, len(r))


def speak_to_array(text: str):
    """Windows' own voice saying `text`, as 16 kHz float32 (what the microphone path gives Whisper)."""
    import tempfile
    import wave

    import comtypes.client
    import numpy as np
    comtypes.CoInitialize()
    path = os.path.join(tempfile.gettempdir(), "deskmat-say.wav")
    voice = comtypes.client.CreateObject("SAPI.SpVoice")
    stream = comtypes.client.CreateObject("SAPI.SpFileStream")
    try:
        fmt = comtypes.client.CreateObject("SAPI.SpAudioFormat")
        fmt.Type = 18                                       # 16 kHz 16-bit mono
        stream.Format = fmt
    except Exception:  # noqa: BLE001 - the default format, resampled below
        pass
    stream.Open(path, 3)
    voice.AudioOutputStream = stream
    voice.Rate = 1
    voice.Speak(text)
    stream.Close()
    with wave.open(path) as w:
        rate, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        a = np.frombuffer(w.readframes(n), dtype="<i2").astype("float32") / 32768
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    if rate != 16000:
        a = np.interp(np.arange(0, len(a), rate / 16000), np.arange(len(a)), a).astype("float32")
    return np.concatenate([np.zeros(8000, "float32"), a, np.zeros(8000, "float32")])


def as_app_hears(audio):
    """The level fix the app applies before Whisper (Voice.finish)."""
    import numpy as np
    peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
    if 0.0005 < peak < 0.5:
        audio = audio * min(8.0, 0.7 / peak)
    return audio


@section
async def whisper(ctx: dict) -> None:
    head("3. Whisper (speech to text)")
    import numpy as np

    from . import voice
    from .assistant.settings import Settings
    s = Settings(DATA).data
    folder = DATA / "models"
    stt = voice.Whisper(s.get("voice_model") or "small.en", folder)
    say(f"Voice model setting: {stt.name}; quick model {stt.QUICK}; models folder {folder}")
    t = time.perf_counter()
    stt._load_all()                     # the app's own loading, in the foreground
    say(f"Loaded in {time.perf_counter() - t:.1f}s: quick={'yes' if stt.quick else 'NO'} "
        f"main={'yes' if stt.model else 'NO'} device={stt.device} state={stt.state} {stt.error[:200]}")
    if stt.model is None:
        say(f"!! {stt.name} didn't load: commands would be heard by {stt.QUICK} only")
    ctx["stt"] = stt
    rng = np.random.default_rng(1)
    total = {"normal": [], "quiet": [], "noisy": []}
    times = []
    for text in SENTENCES:
        clip = speak_to_array(text)
        variants = {"normal": clip * 0.6, "quiet": clip * 0.04,
                    "noisy": clip * 0.5 + rng.normal(0, 0.02, len(clip)).astype("float32")}
        row = []
        for name, a in variants.items():
            t = time.perf_counter()
            heard = stt.transcribe(as_app_hears(a.astype("float32")))
            dt = time.perf_counter() - t
            times.append(dt)
            e = wer(text, heard)
            total[name].append(e)
            row.append(f"{name}: {heard!r} ({e:.0%}, {dt:.1f}s)")
        say(f"  \u201C{text}\u201D")
        for r in row:
            say(f"      {r}")
    for name, errs in total.items():
        say(f"Word error rate, {name}: {sum(errs) / len(errs):.0%}")
    say(f"Time per sentence: {sum(times) / len(times):.1f}s on average, {max(times):.1f}s at most")
    t = time.perf_counter()
    q = stt.transcribe(as_app_hears(speak_to_array("hey desk mat") * 0.6), quick=True)
    say(f"Wake phrase with the quick model: {q!r} -> wake word {'HEARD' if voice.wake_rest(q) is not None else 'MISSED'} "
        f"({time.perf_counter() - t:.1f}s)")


# ---- 4/5. the vision model on made-up screens --------------------------------------------------------------
def font(size: int):
    from PIL import ImageFont
    for f in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def fake_app():
    """A made-up app window, 1920x1080, with buttons whose places are known."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (1920, 1080), (243, 244, 246))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 1920, 64), fill=(32, 33, 36))
    d.text((24, 16), "Clipstream", font=font(26), fill="white")
    boxes = {}

    def button(name, box, fill, text, color="white", size=22):
        d.rounded_rectangle(box, 10, fill=fill)
        tw = d.textlength(text, font=font(size))
        d.text(((box[0] + box[2] - tw) / 2, (box[1] + box[3]) / 2 - size * 0.65), text, font=font(size), fill=color)
        boxes[name] = box
    d.rounded_rectangle((560, 12, 1280, 52), 20, fill=(255, 255, 255))
    d.text((590, 20), "Search videos", font=font(20), fill=(120, 120, 120))
    boxes["search box"] = (560, 12, 1280, 52)
    button("Upload button", (1560, 12, 1700, 52), (60, 64, 67), "Upload", size=20)
    button("Sign in button", (1730, 12, 1890, 52), (26, 115, 232), "Sign in", size=20)
    d.rectangle((0, 64, 300, 1080), fill=(255, 255, 255))
    for i, name in enumerate(["Home", "Trending", "Subscriptions", "Library", "History", "Settings"]):
        y = 100 + i * 64
        d.text((40, y), name, font=font(24), fill=(30, 30, 30))
        boxes[f"{name} item in the left menu"] = (20, y - 10, 280, y + 44)
    d.rectangle((360, 110, 1460, 730), fill=(20, 20, 20))
    d.polygon([(860, 360), (860, 480), (970, 420)], fill="white")
    d.text((360, 750), "Building a robot arm from scratch \u2014 part 3", font=font(34), fill=(15, 15, 15))
    d.text((360, 800), "Maker Lab \u00B7 1.2M views \u00B7 3 days ago", font=font(22), fill=(90, 90, 90))
    button("Subscribe button", (1180, 790, 1370, 840), (204, 0, 0), "Subscribe")
    button("Like button", (360, 860, 480, 906), (229, 229, 229), "\u2764 Like", (20, 20, 20))
    button("Share button", (500, 860, 620, 906), (229, 229, 229), "Share", (20, 20, 20))
    button("Download button", (640, 860, 820, 906), (229, 229, 229), "Download", (20, 20, 20))
    d.text((1520, 110), "Up next", font=font(26), fill=(15, 15, 15))
    for i, t in enumerate(["How servo motors work", "3D printing gears", "Arduino basics in 10 minutes"]):
        y = 160 + i * 130
        d.rectangle((1520, y, 1700, y + 100), fill=(90 + i * 40, 120, 160))
        cut = t.rfind(" ", 0, 18)
        d.text((1715, y + 10), t[:cut], font=font(18), fill=(20, 20, 20))
        d.text((1715, y + 36), t[cut + 1:], font=font(18), fill=(20, 20, 20))
    boxes["video \u201CHow servo motors work\u201D in Up next"] = (1520, 160, 1900, 260)
    return img, boxes


def fake_page():
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (1600, 1000), "white")
    d = ImageDraw.Draw(img)
    d.text((80, 60), "Invoice #4471 \u2014 Northwind Supplies", font=font(40), fill="black")
    rows = [("Item", "Qty", "Price"), ("Copper wire, 50 m", "3", "\u20B9 2,400"), ("Soldering station", "1", "\u20B9 6,950"),
            ("Heat-shrink kit", "2", "\u20B9 780")]
    for i, r in enumerate(rows):
        y = 180 + i * 60
        for x, cell in zip((80, 800, 1100), r, strict=True):
            d.text((x, y), cell, font=font(30), fill="black" if i else (90, 90, 90))
    d.text((80, 470), "Total due: \u20B9 10,130 by 15 January 2027", font=font(34), fill=(180, 0, 0))
    d.text((80, 540), "Questions? Write to billing@northwind.example", font=font(26), fill=(60, 60, 60))
    return img, "What is the total due, and by when?", ("10,130", "15 jan")


class _Shim:
    """Just enough of the Assistant for the screen agent to run on a picture instead of the real screen."""

    def __init__(self, eyes, img):
        from types import SimpleNamespace

        from PIL import Image
        self.eyes, self.context, self._gen, self.busy = eyes, None, 0, False
        self.tools = SimpleNamespace(ctx={})
        self.events = lambda e: None
        img = img if isinstance(img, Image.Image) else img

        async def observe(hwnd, whole_screen=False, ocr=True):
            return {"img": img, "box": (0, 0, img.width, img.height), "elems": [], "ocr": []}
        self.desk = SimpleNamespace(observe=observe)


@section
async def pointing(ctx: dict) -> None:
    head("4. Vision model: pointing at buttons (made-up window, known places)")
    eyes = ctx.get("eyes")
    if not eyes or not await eyes.ready():
        say("skipped: no vision model")
        return
    from PIL import ImageDraw

    from .assistant.agent import ScreenAgent
    img, boxes = fake_app()
    agent = ScreenAgent(_Shim(eyes, img))
    frame = await agent.frame()
    say(f"Picture sent: {frame['size'][0]}x{frame['size'][1]} JPEG, {len(frame['image']) * 3 // 4 // 1024} KB")
    mark = img.copy()
    d = ImageDraw.Draw(mark)
    hits, times = 0, []
    for name, box in boxes.items():
        target = name
        t = time.perf_counter()
        p = await agent.point(target, frame)
        dt = time.perf_counter() - t
        times.append(dt)
        ok = p is not None and box[0] - 6 <= p[0] <= box[2] + 6 and box[1] - 6 <= p[1] <= box[3] + 6
        hits += ok
        d.rectangle(box, outline=(0, 160, 0), width=3)
        if p:
            d.ellipse((p[0] - 9, p[1] - 9, p[0] + 9, p[1] + 9), outline=(255, 0, 255) if ok else (255, 0, 0), width=4)
        say(f"  {'HIT ' if ok else 'MISS'} {name:48} -> {p}  ({dt:.1f}s)")
    mark.save(OUT / "ai-check-pointing.png")
    say(f"Pointing: {hits}/{len(boxes)} inside the right control; {sum(times) / len(times):.1f}s each on average")
    say(f"(picture with the model's points: {OUT / 'ai-check-pointing.png'})")

    head("4b. Vision model: one step of a task on the same window")
    from .assistant import agent as ag
    msgs = [{"role": "system", "content": ag.INSTRUCTIONS + ag.JSON_RULES},
            {"role": "user", "content": "Subscribe to this channel.", "images": [frame["image"]]}]
    t = time.perf_counter()
    content = await eyes.chat(msgs, ag.FORMAT, 384)
    say(f"Reply in {time.perf_counter() - t:.1f}s: {content.strip()[:300]}")
    from .assistant.vision import parse_json
    steps = parse_json(content).get("steps") or []
    if steps and steps[0].get("action") == "click" and isinstance(steps[0].get("x"), int):
        px, py = ag.to_screen(frame["box"], steps[0]["x"], steps[0].get("y", 0))
        b = boxes["Subscribe button"]
        on = b[0] - 6 <= px <= b[2] + 6 and b[1] - 6 <= py <= b[3] + 6
        say(f"First click lands at {px},{py}: {'ON Subscribe' if on else 'NOT on Subscribe'}")
    else:
        say("!! No click step came back")

    head("4c. Question or task?")
    sorts = {"what is this video about": "question", "where is the settings button": "question",
             "subscribe to this channel": "task", "turn on dark mode": "task", "how do I download this video": "question",
             "open the history page": "task"}
    good = 0
    for text, want in sorts.items():
        got = parse_json(await eyes.chat([{"role": "system", "content": ag.SORTING_RULES},
                                          {"role": "user", "content": text}], ag.SORTING, 20)).get("kind")
        good += got == want
        say(f"  {'OK ' if got == want else 'BAD'} {text!r} -> {got}")
    say(f"Sorting: {good}/{len(sorts)}")


@section
async def reading(ctx: dict) -> None:
    head("5. Vision model: reading a page and answering")
    eyes = ctx.get("eyes")
    if not eyes or not await eyes.ready():
        say("skipped: no vision model")
        return
    from .assistant.agent import ScreenAgent
    img, question, want = fake_page()
    agent = ScreenAgent(_Shim(eyes, img))
    t = time.perf_counter()
    out = await agent.look(question)
    ans = out.get("say", "")
    ok = all(w.lower() in ans.lower().replace(" ", "").replace(",", ",") or w.lower() in ans.lower() for w in want)
    say(f"Q: {question}\nA: {ans!r}  ({time.perf_counter() - t:.1f}s) -> {'CORRECT' if ok else 'CHECK THIS'}")
    img2, _ = fake_app()
    agent = ScreenAgent(_Shim(eyes, img2))
    t = time.perf_counter()
    out = await agent.look("Summarise what's on my screen: what it is, and the main points, in 3 or 4 short bullet "
                           "points starting with \u2022.")
    say(f"Summary of the made-up video page ({time.perf_counter() - t:.1f}s):\n{out.get('say', '')}")


@section
async def real_screen(ctx: dict) -> None:
    head("6. Your real screen")
    eyes = ctx.get("eyes")
    if sys.platform != "win32" or not eyes or not await eyes.ready():
        say("skipped")
        return
    import base64
    from types import SimpleNamespace

    from .assistant.agent import ScreenAgent
    from .platform.windows import screen
    from .platform.windows.desk import Desk
    desk = Desk()
    shim = SimpleNamespace(eyes=eyes, desk=desk, context=lambda: screen.context(), _gen=0, busy=False,
                           tools=SimpleNamespace(ctx=screen.context() or {}), events=lambda e: None)
    agent = ScreenAgent(shim)
    say(f"Window in front: {screen.context()}")
    t = time.perf_counter()
    frame = await agent.frame(ocr=True)
    say(f"Captured in {time.perf_counter() - t:.1f}s: box {frame['box']}, sent as {frame['size']}, "
        f"{len(frame['elems'])} controls from Windows, {len(frame['ocr'])} lines of text by OCR")
    (OUT / "ai-check-screen.jpg").write_bytes(base64.b64decode(frame["image"]))
    say(f"(the exact picture the model gets: {OUT / 'ai-check-screen.jpg'})")
    say("OCR, first lines: " + " | ".join(t for t, _ in frame["ocr"][:12])[:400])
    t = time.perf_counter()
    out = await agent.look("Summarise what's on my screen: what it is, and the main points, in 3 or 4 short bullet "
                           "points starting with \u2022.", frame)
    say(f"Summary ({time.perf_counter() - t:.1f}s, {eyes.local.last if eyes.local else ''}):\n{out.get('say', '')}")


# ---- 7. the planner ----------------------------------------------------------------------------------------
PLACES = [
    {"hwnd": 11, "kind": "tab", "app": "Chrome", "name": "Taarak Mehta Ka Ooltah Chashmah - Ep 4123 - YouTube",
     "selected": True},
    {"hwnd": 11, "kind": "tab", "app": "Chrome", "name": "ChatGPT", "selected": False},
    {"hwnd": 11, "kind": "tab", "app": "Chrome", "name": "Inbox (3) - Gmail", "selected": False},
    {"hwnd": 22, "kind": "window", "app": "WhatsApp", "name": "WhatsApp"},
    {"hwnd": 33, "kind": "window", "app": "Visual Studio Code", "name": "main.py - DeskMat - Visual Studio Code"},
    {"hwnd": 44, "kind": "window", "app": "File Explorer", "name": "Downloads"},
]
PLANS = [
    ("take me where tmkoc is running", lambda s: s and s[0].get("do") == "switch" and s[0].get("ref") == "w1"),
    ("go back to chat gpt", lambda s: s and s[0].get("do") == "switch" and s[0].get("ref") == "w2"),
    ("check my mail", lambda s: s and s[0].get("do") == "switch" and s[0].get("ref") == "w3"),
    ("make whatsapp full screen", lambda s: s and any(x.get("do") == "window" for x in s)),
    ("open shubham's chat on whatsapp", lambda s: s and any(x.get("do") == "screen" for x in s)),
    ("play some lofi music on youtube", lambda s: s and any(x.get("do") in ("search", "open") for x in s)),
    ("close the downloads folder", lambda s: s and any(x.get("do") == "window" and x.get("op") == "close" for x in s)),
    ("what's the capital of australia", lambda s: s and s[0].get("do") == "say"),
]


@section
async def planner(ctx: dict) -> None:
    head("7. Understanding requests (the planner)")
    brain = ctx.get("brain")
    if not brain or not await brain.ready():
        say("skipped: no model")
        return
    from types import SimpleNamespace

    from .assistant.planner import Planner

    async def places():
        return PLACES

    async def playing():
        return "Taarak Mehta Ka Ooltah Chashmah - Ep 4123"
    shim = SimpleNamespace(brain=brain, recent=[], desk=SimpleNamespace(places=places, playing_title=playing),
                           tools=SimpleNamespace(buttons=lambda: [], ctx={"hwnd": 11}))
    p = Planner(shim)
    good, times = 0, []
    for text, check in PLANS:
        t = time.perf_counter()
        plan, _ = await p.plan(text)
        dt = time.perf_counter() - t
        times.append(dt)
        ok = bool(check([s for s in plan.get("steps") or [] if isinstance(s, dict)]))
        good += ok
        say(f"  {'OK ' if ok else 'BAD'} {text!r} ({dt:.1f}s): {json.dumps(plan, ensure_ascii=False)[:220]}")
    say(f"Planner: {good}/{len(PLANS)} right; {sum(times) / len(times):.1f}s on average, {max(times):.1f}s at most")


# ---- 8. the real microphone --------------------------------------------------------------------------------
@section
async def mic(ctx: dict) -> None:
    head("8. Your microphone (the app's real recording path)")
    from . import voice
    stt = ctx.get("stt")
    if stt is None:
        say("skipped: Whisper didn't load")
        return
    from .assistant.settings import Settings
    v = voice.Voice(stt=stt, mic=Settings(DATA).data.get("mic", ""))
    for text in ("open youtube and play arijit singh", "summarize the current screen", "set the volume to forty percent"):
        print(f"\n>>> After the beep, say: \u201C{text}\u201D", flush=True)
        time.sleep(1.0)
        try:
            import winsound
            winsound.Beep(880, 150)
        except Exception:  # noqa: BLE001
            pass
        t = time.perf_counter()
        rec = v.start(auto=True)
        rec.done.wait(voice.MAX_AUTO + 1)
        a = rec.audio()
        import numpy as np
        peak = float(np.max(np.abs(a))) if len(a) else 0
        heard = v.finish(rec)
        say(f"  said \u201C{text}\u201D -> heard {heard!r}  (WER {wer(text, heard):.0%}; {len(a) / 16000:.1f}s recorded, "
            f"peak {peak:.3f}, speech detected {rec.heard_speech}; {time.perf_counter() - t:.1f}s total)")


async def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mic", action="store_true")
    ap.add_argument("--skip-voice", action="store_true")
    ap.add_argument("--skip-vision", action="store_true")
    args = ap.parse_args(argv)
    say(f"DeskMat AI check \u2014 {time.strftime('%Y-%m-%d %H:%M:%S')}")
    ctx: dict = {}
    await setup()
    await ollama(ctx)
    if not args.skip_voice:
        await whisper(ctx)
    if not args.skip_vision:
        await pointing(ctx)
        await reading(ctx)
        await real_screen(ctx)
    await planner(ctx)
    if args.mic:
        await mic(ctx)
    say()
    say(f"Report: {REPORT}")


if __name__ == "__main__":
    asyncio.run(main())
