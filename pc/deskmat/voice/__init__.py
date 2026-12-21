"""Voice on the PC: the microphone, speech to text (Whisper, offline, on this PC) and "Hey DeskMat".

Three ways in, all ending in the same assistant:
  hold()/release()   hold the shortcut to talk; words appear while you speak
  listen()           tap the mic: records until you stop talking
  wake word          always listening (when switched on) for "Hey DeskMat"

Needs faster-whisper and sounddevice. Without them `available()` says why and nothing listens. The speech model
(140 MB for base.en) is downloaded once, the first time it's used, into DeskMat's folder.
"""
from __future__ import annotations

import logging
import os
import re
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

RATE = 16000
BLOCK = 480                       # 30 ms of audio per block
MAX_HOLD = 30.0                   # seconds a hold may record
MAX_AUTO = 12.0                   # seconds a tap-the-mic recording may run
SILENCE_END = 1.0                 # seconds of quiet that end a tap-the-mic recording
GRACE = 0.6                       # the first moments are ignored: the start chime, the click of the mouse
GATE_MIN, GATE_OVER = 0.10, 0.12  # speech: at least -51 dB, and about 5 dB over the room
MIN_SPEECH = 0.3                  # seconds of voice before it counts as talking (not a cough or a key)
# No example sentences as a prompt: a list of sample commands made Whisper lean towards those exact phrases and
# even produce them from unclear audio (OpenSky sends none for English either). Only names, as hotwords.
NAMES = "DeskMat"
_STOPW = (r"(?:stop(?: it| that| now| please| talking)?|cancel(?: it| that)?|never ?mind|enough|wait|hold on|"
          r"shut up|be quiet|quiet|pause that)")
# "stop", "Hey, stop it, stop it", "okay, cancel that": only stop words (said once or a few times)
STOP = re.compile(rf"^\W*(?:(?:ok(?:ay)?|hey|no|please)\W+)*{_STOPW}(?:\W+{_STOPW})*\W*$", re.I)
WAKE = re.compile(r"^\W*(?:hey|hay|hi|okay|ok|a)[\s,.!]*(?:desk|desc|disk|dusk|des)[\s-]?(?:mat|matt|mad|map|mats|met|mac)\b[\s,.!]*", re.I)


def available() -> tuple[bool, str]:
    try:
        import faster_whisper  # noqa: F401
        import numpy  # noqa: F401
        import sounddevice  # noqa: F401
    except ImportError as e:
        return False, f"voice needs {e.name} (pip install faster-whisper sounddevice)"
    except OSError as e:                          # PortAudio missing
        return False, f"the microphone library can't load: {e}"
    return True, ""


# ---- speech to text --------------------------------------------------------------------------------
_CUDA: bool | None = None


def _cuda_works() -> bool:
    """A CUDA GPU *and* the libraries Whisper needs on it (cuBLAS 12). Decided once."""
    global _CUDA
    if _CUDA is None:
        _CUDA = False
        try:
            _nvidia_dlls()
            import ctranslate2
            if ctranslate2.get_cuda_device_count() > 0:
                if sys.platform == "win32":
                    import ctypes
                    ctypes.WinDLL("cublas64_12.dll")          # raises when it isn't installed
                _CUDA = True
        except Exception as e:  # noqa: BLE001
            log.info("Voice: the GPU isn't used for speech (%s)", e)
    return _CUDA
def _ollama_on_gpu_mb() -> int | None:
    """How much of the graphics card Ollama's loaded models use now (MB), or None when it can't be asked."""
    import json
    import urllib.request
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=1.5) as r:
            data = json.loads(r.read().decode("utf-8"))
        return sum(int(m.get("size_vram") or 0) for m in data.get("models", [])) // 2**20
    except Exception:  # noqa: BLE001
        return None


def _gpu_has_room(small: bool = False) -> bool:
    """Whisper on the GPU only when the AI model keeps its place there: if it doesn't fit, Ollama moves part of
    the model to the CPU and every answer gets several times slower. The accurate model in 8-bit takes about 0.6 GB
    on the GPU and hears a request in well under a second there, against about 5 s on a laptop CPU (seen in the
    logs), so on a 4 GB card it goes on the GPU when the model (loaded now, or about 2.9 GB once it loads) leaves
    that much free."""
    try:
        from ..assistant.gpu import memory
        total, free = memory()
    except Exception:  # noqa: BLE001
        return True
    if not total:
        return True
    need = 250 if small else 700
    if total >= 8000:
        return free >= need
    loaded = _ollama_on_gpu_mb()
    if not loaded:                                  # the AI model isn't on the GPU yet: keep its room for it
        free -= 2900
    ok = free >= need
    if not ok:
        log.info("Voice: %s speech model on the CPU (%d MB of the GPU would be left; the AI model comes first)",
                 "the quick" if small else "the accurate", max(0, free))
    return ok


def _nvidia_dlls() -> None:
    """NVIDIA's CUDA libraries installed with pip (nvidia-cublas-cu12, nvidia-cudnn-cu12): let Windows find them."""
    if sys.platform != "win32":
        return
    import os
    import site
    for base in [*site.getsitepackages(), site.getusersitepackages()]:
        root = Path(base) / "nvidia"
        for sub in ("cublas", "cudnn", "cuda_runtime", "cuda_nvrtc"):
            d = root / sub / "bin"
            if d.is_dir():
                try:
                    os.add_dll_directory(str(d))
                    os.environ["PATH"] = str(d) + os.pathsep + os.environ.get("PATH", "")
                except OSError:
                    pass


def vocabulary(extra: str = "") -> list[str]:
    """Names Whisper should know: your own name (from your Windows account) and the words you added in the
    Assistant settings. An English model can't spell Indian names it never heard ("Subam Haraniya")."""
    words: list[str] = []
    try:
        me = Path.home().name
        if re.fullmatch(r"[A-Za-z][A-Za-z .'-]{2,40}", me) and me.lower() not in ("user", "admin", "owner", "pc"):
            words.append(me)
            if " " in me:
                words.append(me.split()[0])
    except Exception:  # noqa: BLE001
        pass
    for w in re.split(r"[,\n;]+", extra or ""):
        w = w.strip()
        if 1 < len(w) <= 60 and w not in words:
            words.append(w)
    return words


def fix_names(text: str, vocab: list[str]) -> str:
    """Puts known names back when Whisper wrote them by sound: "Open Subam Haraniya chat" -> "Open Shubham
    Haraniya chat". Only close matches (by letters) of 1-4 words are replaced."""
    import difflib
    if not text or not vocab:
        return text
    words = text.split()
    for name in sorted(vocab, key=len, reverse=True):
        target = re.sub(r"[^a-z]", "", name.lower())
        k = len(name.split())
        if len(target) < 5:
            continue
        if any(re.sub(r"[^a-z]", "", "".join(words[i:i + k]).lower()) == target for i in range(len(words) - k + 1)):
            continue            # already written right: a longer near-match would swallow the next word ("Hi")
        best = None
        for n in {max(1, k - 1), k, k + 1}:
            for i in range(0, len(words) - n + 1):
                cand = re.sub(r"[^a-z]", "", "".join(words[i:i + n]).lower())
                if not cand or cand == target:
                    continue
                r = difflib.SequenceMatcher(None, cand, target).ratio()
                if r >= 0.8 and cand[0] == target[0] or r >= 0.88:
                    if best is None or r > best[0]:
                        best = (r, i, n)
        if best:
            _, i, n = best
            tail = re.sub(r"^.*?([^\w']*)$", r"\1", words[i + n - 1])   # keep the punctuation after it
            words[i:i + n] = [name + tail]
    return " ".join(words)


# Indian languages Whisper knows (its codes). Odia isn't one of them.
INDIC = {"hi": "Hindi", "gu": "Gujarati", "mr": "Marathi", "bn": "Bengali", "ta": "Tamil", "te": "Telugu",
         "kn": "Kannada", "ml": "Malayalam", "pa": "Punjabi", "ur": "Urdu", "ne": "Nepali", "as": "Assamese",
         "sd": "Sindhi", "sa": "Sanskrit"}


def model_for(model: str, language: str) -> str:
    """The English-only models (".en") can't hear other languages: their multilingual twin is used instead."""
    if language != "en" and model.endswith(".en"):
        return model[:-3]
    return model


def languages_for(language: str) -> list[str]:
    """"en": English only; "indian": English and every Indian language (detected per request); a code: that one."""
    if language == "en":
        return ["en"]
    if language == "indian":
        # English, Hindi and Gujarati: with every Indian language allowed, short English requests were heard as
        # Telugu ("Open withamjet" for "Open WhatsApp")
        return ["en", "hi", "gu"]
    return [language] if language in INDIC else ["en", *INDIC]


class Whisper:
    """faster-whisper, loaded in the background. Two models: a fast one for the words shown while you talk and
    for hearing "Hey DeskMat", and the chosen one (more accurate) for what you finally said. GPU when Windows has
    the CUDA libraries, else CPU (int8)."""

    QUICK = "base.en"

    def __init__(self, model: str = "small.en", folder: Path | None = None, language: str = "en"):
        self.name = model_for(model, language)
        self.folder = folder
        self.languages = languages_for(language)
        self.multi = not self.name.endswith(".en")
        self.last_lang = "en"
        self.model = None             # the accurate one (once loaded)
        self.quick = None             # the fast one
        self.state = "idle"           # idle / loading / ready / error (ready = at least the fast one works)
        self.error = ""
        self.device = ""
        self._lock = threading.Lock()
        self._run = threading.Lock()
        self.hints = lambda: ""        # names worth hearing right now (set by the island)
        self.accurate_loading = False  # the chosen model is still loading (the first time: downloading)
        self.vocab: list[str] = vocabulary()   # your name and the words you added

    def load_async(self) -> None:
        if self.state in ("loading", "ready"):
            return
        self.state = "loading"
        threading.Thread(target=self._load_all, name="whisper-load", daemon=True).start()

    def _load_all(self) -> None:
        self.accurate_loading = self.name != self.QUICK
        quick = self._load(self.QUICK, small=True)
        if quick is not None:
            with self._lock:
                self.quick, self.state = quick, "ready"
        if self.name == self.QUICK:
            self.model = quick
        else:
            self.model = self._load(self.name)
        self.accurate_loading = False
        if self.quick is None and self.model is None:
            self.state = "error"
        elif self.quick is None:
            self.quick, self.state = self.model, "ready"

    def _load(self, name: str, small: bool = False):
        """CPU (int8) unless the GPU really works and has room. The GPU is tried only when CUDA's cuBLAS can be
        loaded: on a PC without it, a failed CUDA start left the second model hanging (seen on a real PC: small.en
        never loaded, so base.en, meant only for "Hey DeskMat" and the live words, heard every command). `small`:
        the quick model (about 100 MB on the GPU), which listens all the time for "Hey DeskMat"."""
        from faster_whisper import WhisperModel
        root = str(self.folder) if self.folder else None
        log.info("Voice: loading Whisper %s", name)
        tries = [("cuda", "int8_float16")] if _cuda_works() and _gpu_has_room(small) else []
        tries.append(("cpu", "int8"))
        for device, compute in tries:
            t = time.perf_counter()
            try:
                m = None
                for offline in (True, False):             # the copy already downloaded first: no network wait
                    try:
                        m = WhisperModel(name, device=device, compute_type=compute, download_root=root,
                                         cpu_threads=min(6, os.cpu_count() or 4), local_files_only=offline)
                        break
                    except Exception as e:  # noqa: BLE001
                        if not offline:
                            raise
                        log.info("Voice: %s isn't downloaded yet (%s); downloading it", name, type(e).__name__)
                if device == "cuda":            # the CUDA DLLs only fail on first use: try it now
                    import numpy as np
                    list(m.transcribe(np.zeros(RATE, dtype="float32"), language="en", beam_size=1)[0])
                self.device = device
                log.info("Voice: Whisper %s ready on the %s in %.1fs", name, device.upper(), time.perf_counter() - t)
                return m
            except Exception as e:  # noqa: BLE001 - no network for the first download, ...
                log.info("Voice: Whisper %s on %s failed: %s", name, device, e)
                self.error = str(e)
        return None

    def _language(self, m, audio) -> str:
        if len(self.languages) == 1:
            return self.languages[0]
        try:
            _, _, probs = m.detect_language(audio)
            probs = dict(probs)
        except Exception as e:  # noqa: BLE001 - an older faster-whisper
            log.info("language detection: %s", e)
            return "en" if "en" in self.languages else self.languages[0]
        lang = _pick(probs, self.languages)
        top = sorted(((v, k) for k, v in probs.items() if k in self.languages), reverse=True)[:3]
        log.info("Voice: language %s (%s)", lang, ", ".join(f"{k} {v:.2f}" for v, k in top))
        return lang

    def _to_cpu(self, m):
        global _CUDA
        _CUDA = False                                       # from now on, nothing new goes on the GPU
        name = self.QUICK if m is self.quick and m is not self.model else self.name
        cpu = self._load(name)
        if cpu is None:
            raise RuntimeError("the speech model couldn't move to the CPU")
        if m is self.model:
            self.model = cpu
        if m is self.quick:
            self.quick = cpu
        return cpu

    def _decode(self, m, audio, words: str, lang: str, kw: dict) -> list:
        try:
            # the names on screen right now (tabs, windows, apps, your buttons): Whisper leans towards them
            segs, _ = m.transcribe(audio, language=lang, hotwords=words or None, **kw)
        except TypeError:                                   # an older faster-whisper (no hotwords / fallback)
            old = {k: v for k, v in kw.items() if k not in ("compression_ratio_threshold", "log_prob_threshold")}
            segs, _ = m.transcribe(audio, language=lang, initial_prompt=words or None, **old)
        return list(segs)

    def verify_wake(self, audio) -> str:
        """The same phrase heard again WITHOUT being told the name first. Told "Hey DeskMat." first (which makes a
        real call far easier to hear), Whisper sometimes put the name in front of a TV show's dialogue: "Hi DeskMat.
        My mom's stuff is perfect..." So a long phrase only counts when the name is still there unprompted."""
        m = self.quick or self.model
        if m is None:
            return ""
        with self._run:
            segs, _ = m.transcribe(audio, language="en", beam_size=3, vad_filter=False, without_timestamps=True,
                                   condition_on_previous_text=False, temperature=0.0)
            return clean(" ".join(x.text for x in segs))

    def after_name(self, audio):
        """The sound after "Hey DeskMat" in a phrase that has both (word times from the quick model), so the
        command alone can be heard in any language. None when the name isn't found."""
        m = self.quick or self.model
        if m is None:
            return None
        with self._run:
            segs, _ = m.transcribe(audio, language="en", beam_size=1, word_timestamps=True, vad_filter=False,
                                   condition_on_previous_text=False, initial_prompt="Hey DeskMat. Hey buddy.")
            words = [w for seg in segs for w in (seg.words or [])]
        said = ""
        for i, w in enumerate(words):
            said += w.word
            if wake_rest(said) == "":
                # halfway between the name and the next word (word ends come out a little early)
                nxt = words[i + 1].start if i + 1 < len(words) else w.end + 0.15
                cut = int(min(len(audio), max(0.0, (w.end + max(nxt, w.end)) / 2) * RATE))
                return audio[cut:] if len(audio) - cut > RATE * 0.4 else None
        return None

    def wake(self, audio) -> str:
        """Listening for "Hey DeskMat" in a short phrase: the quick model, primed with the name (Whisper writes an
        unknown word many ways; told it first, it writes "Hey DeskMat" when that's what it hears), and a slightly
        wider search. Nothing comes back for sound Whisper itself thinks isn't speech."""
        m = self.quick or self.model
        if m is None:
            return ""
        with self._run:
            segs, _ = m.transcribe(audio, language="en", beam_size=3, vad_filter=False, without_timestamps=True,
                                   condition_on_previous_text=False, temperature=0.0, initial_prompt="Hey DeskMat. Hey buddy.")
            segs = list(segs)
        if segs and all(getattr(x, "no_speech_prob", 0) > 0.6 for x in segs):
            return ""
        return clean(" ".join(x.text for x in segs))

    def transcribe(self, audio, quick: bool = False, lang_from=None) -> str:
        """audio: float32 mono 16 kHz. quick = a partial result while the person is still talking, or the
        wake word: the fast model."""
        m = (self.quick or self.model) if quick else (self.model or self.quick)
        if not quick and self.model is None and self.multi and self.accurate_loading:
            # The quick model is English-only: it turned Hindi and Gujarati into English-sounding nonsense
            # ("Hello Suu Karate Ching") while the multilingual model was still downloading.
            raise RuntimeError("the speech model for Indian languages is still getting ready (the first time it "
                               "downloads about 480 MB). Try again in a minute, or type it")
        if m is None:
            raise RuntimeError("the speech model isn't ready yet" if self.state == "loading" else
                               f"the speech model couldn't load: {self.error}")
        hints = ""
        try:
            hints = self.hints() or ""
        except Exception:  # noqa: BLE001 - hints are a bonus
            pass
        # your names first (they matter most and are hardest to spell), then what's open on screen
        words = ", ".join([NAMES, *self.vocab, *([hints] if hints else [])])[:600]   # Whisper keeps ~224 tokens
        with self._run:
            t = time.perf_counter()
            lang = "en"
            if not quick and m is self.model and self.multi:
                lang = self._language(m, audio if lang_from is None else lang_from)
            self.last_lang = lang
            # A phrase that comes out as the same words over and over ("Churi Churi Churi ...") is decoded again a
            # little less greedily (Whisper's own fallback, on repetition only); before, the loop went to the AI.
            kw = dict(beam_size=1 if quick else 5, vad_filter=False, condition_on_previous_text=False,
                      without_timestamps=True, temperature=(0.0, 0.2, 0.4) if not quick else 0.0,
                      compression_ratio_threshold=2.2, log_prob_threshold=None)
            try:
                segs = self._decode(m, audio, words, lang, kw)
            except RuntimeError as e:
                if "cuda" not in str(e).lower() and "memory" not in str(e).lower():
                    raise
                # the GPU ran out of room (the AI model grew, a game started): this model moves to the CPU
                log.warning("Voice: the GPU couldn't hear this (%s); moving speech recognition to the CPU", e)
                m = self._to_cpu(m)
                segs = self._decode(m, audio, words, lang, kw)
            text = clean(" ".join(s.text for s in segs))
            if not quick:
                fixed = fix_names(text, self.vocab)
                if fixed != text:
                    log.info("Voice: names fixed: %r -> %r", text[:80], fixed[:80])
                    text = fixed
                used = "base.en (small.en not loaded yet)" if m is self.quick and self.model is None else self.name
                log.info("Voice: heard %r in %.1fs (%s, %s, %.1f s of sound)", text[:80], time.perf_counter() - t,
                         used, INDIC.get(lang, "English"), len(audio) / RATE)
            return text


_NAME_PREFIX = re.compile(
    r"^\W*(?:(?:hey|hi|ok(?:ay)?|\u0939\u0947|\u0939\u093E\u092F|\u0AB9\u0AC7|\u0AB9\u0ABE\u0AAF)\W+)?"
    r"(?:desk\s*ma[tdn]e?|budd?(?:y|ie|i)|\u092C\u0921\u0940|\u092C\u0921\u094D\u0921\u0940|\u0AAC\u0AA1\u0AC0|\u0921\u0947\u0938\u094D\u0915\s*\u092E[\u0948\u0947]\u091F|\u0921\u0947\u0938\u094D\u0915|"
    r"\u0AA1\u0AC7\u0AB8\u0ACD\u0A95\s*\u0AAE[\u0AC8\u0AC7]\u0A9F)\W*", re.I)


def drop_name(text: str) -> str:
    """"Hey DeskMat, ..." in whatever script Whisper wrote it: the request without the name."""
    rest = wake_rest(text)
    if rest is not None:
        return rest
    return _NAME_PREFIX.sub("", text or "", count=1).strip()


def _pick(probs: dict, allowed: list[str]) -> str:
    """The most likely allowed language. Hindi spoken with English words in it (Hinglish) often scores as English
    or Urdu first: it's Hindi when Hindi is close behind."""
    if len(allowed) == 1:
        return allowed[0]
    ok = {k: v for k, v in probs.items() if k in allowed}
    if not ok:
        return allowed[0]
    best = max(ok, key=ok.get)
    hi = ok.get("hi", 0.0) + (ok.get("ur", 0.0) if best != "ur" else 0.0)
    if best == "en" and "hi" in ok and hi >= 0.3:
        return "hi"
    if best == "ur" and ok.get("hi", 0.0) >= ok["ur"] * 0.4:
        return "hi"                                        # Hindi heard as Urdu: write it in Devanagari
    return best


def clean(text: str) -> str:
    t = re.sub(r"\s+", " ", text or "").strip()
    t = re.sub(r"^(?:\[.*?\]|\(.*?\))\s*", "", t)          # "[BLANK_AUDIO]", "(music)"
    if re.fullmatch(r"[\W_]*|(?:thank you|thanks for watching|you)[.!]?", t, re.I):
        return ""                                          # Whisper's favourite things to hear in silence
    return t.rstrip(".")


def level(block) -> float:
    """0..1 loudness of a block, for the four keys on the island."""
    import numpy as np
    rms = float(np.sqrt(np.mean(np.square(block)))) if len(block) else 0.0
    return max(0.0, min(1.0, (20 * np.log10(rms + 1e-6) + 55) / 40))      # -55 dB..-15 dB -> 0..1


# ---- recordings ------------------------------------------------------------------------------------------
class Recording:
    """One recording. Fed blocks of audio; `auto` ends it after the person stops talking."""

    def __init__(self, auto: bool, on_level: Callable[[float], None] | None = None, preroll: list | None = None,
                 grace: float | None = None, wait: float = 7.0):
        self.auto = auto
        self.wait = wait                                # seconds to wait for speech before giving up
        self.superseded = False
        self.grace = GRACE if grace is None else grace
        self.blocks: list = []
        self.started = time.monotonic()
        self.on_level = on_level or (lambda v: None)
        self.done = threading.Event()
        self.heard_speech = False
        self._voiced = 0.0
        self._quiet_for = 0.0
        self._floor = None
        self._last_level = 0.0
        self.peak = 0.0
        for b in preroll or []:                         # what was said right after "Hey DeskMat"
            self.feed(b)

    def feed(self, block) -> None:
        if self.done.is_set():
            return
        self.blocks.append(block.copy())
        self._t = getattr(self, "_t", 0.0) + len(block) / RATE      # seconds of sound so far (not the clock)
        v = level(block)
        # speech vs. quiet, against this mic's own noise floor (laptop mics can be very quiet)
        if self._floor is None or v < self._floor:
            self._floor = v
        else:
            self._floor = self._floor * 0.998 + v * 0.002
        now = time.monotonic()
        if now - self._last_level > 0.05:
            self._last_level = now
            self.on_level(max(0.0, min(1.0, (v - self._floor) / 0.28)))      # the wave shows your voice, not the room
        secs = len(block) / RATE
        if self._t < self.grace:                       # the chime and the click: not the person
            return
        self.peak = max(self.peak, v - self._floor)
        speaking = v > max(GATE_MIN, self._floor + GATE_OVER)
        if speaking:
            self._voiced += secs
            self._quiet_for = 0.0
            if self._voiced >= MIN_SPEECH:
                self.heard_speech = True
        else:
            self._quiet_for += secs
            if not self.heard_speech and self._quiet_for > 0.3:
                self._voiced = 0.0                     # a short noise: start counting again
        limit = MAX_AUTO if self.auto else MAX_HOLD
        if self._t > limit or (self.auto and self.heard_speech and self._quiet_for >= SILENCE_END) \
                or (self.auto and not self.heard_speech and self._t > self.wait):
            self.done.set()

    def audio(self):
        import numpy as np
        return np.concatenate(self.blocks).astype("float32") if self.blocks else np.zeros(0, dtype="float32")


KEEP = 150


def keep_clip(folder: Path, audio, text: str, kind: str, model: str = "") -> None:
    """Keeps what was said (only when "Keep recordings" is on): a WAV and a line in heard.jsonl, so mistakes can
    be checked against the real sound. The oldest go first, past 150."""
    import json
    import wave

    import numpy as np
    try:
        folder.mkdir(parents=True, exist_ok=True)
        name = time.strftime("%Y%m%d-%H%M%S") + f"-{kind}.wav"
        pcm = (np.clip(np.asarray(audio, dtype="float32"), -1, 1) * 32767).astype("<i2")
        with wave.open(str(folder / name), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(pcm.tobytes())
        with open(folder / "heard.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"file": name, "kind": kind, "heard": text, "model": model,
                                "secs": round(len(pcm) / RATE, 2),
                                "peak": round(float(np.max(np.abs(audio))) if len(audio) else 0.0, 3)}) + "\n")
        clips = sorted(folder.glob("*.wav"))
        for old in clips[:-KEEP]:
            old.unlink(missing_ok=True)
    except Exception as e:  # noqa: BLE001 - a bonus, never in the way
        log.info("keep_clip: %s", e)


class Voice:
    """The microphone and Whisper together. All callbacks come from worker threads.

    One microphone stream serves both the "Hey DeskMat" listener and the recordings, so when the wake phrase is
    heard the recording carries straight on from the same sound (two streams left a gap while the second one
    opened, and the first word of the command could fall into it)."""

    def __init__(self, model: str = "small.en", folder: Path | None = None, mic: str = "",
                 on_level: Callable[[float], None] | None = None, on_partial: Callable[[str], None] | None = None,
                 stt=None):
        self.stt = stt or Whisper(model, folder)
        self.mic = mic
        self.on_level = on_level or (lambda v: None)
        self.on_partial = on_partial or (lambda t: None)
        self._rec: Recording | None = None
        self._stream = None
        self._lock = threading.Lock()
        self.wake: WakeListener | None = None
        self.keep: Path | None = None          # a folder to keep recordings in (Settings > Keep recordings)

    # -- state --
    def status(self) -> dict:
        ok, why = available()
        if not ok:
            return {"ok": False, "state": "missing", "error": why}
        st = getattr(self.stt, "state", "ready")
        return {"ok": st == "ready", "state": st, "model": getattr(self.stt, "name", ""),
                "device": getattr(self.stt, "device", ""), "error": getattr(self.stt, "error", "")}

    def prepare(self) -> None:
        if hasattr(self.stt, "load_async"):
            self.stt.load_async()

    # -- recording --
    def _open(self) -> None:
        import sounddevice as sd
        if self._stream is not None:
            return
        device = self.mic or None
        self._stream = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", blocksize=BLOCK,
                                      device=device, callback=self._audio)
        self._stream.start()

    def _close(self, force: bool = False) -> None:
        if self.wake is not None and self.wake.running() and not force:
            return                             # the wake listener uses the same stream
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None

    def _audio(self, data, frames, t, status) -> None:
        block = data[:, 0]
        with self._lock:
            rec, wake = self._rec, self.wake
            if rec is not None and not rec.done.is_set():
                rec.feed(block)
            elif wake is not None:
                wake.push(block.copy())

    def start(self, auto: bool, preroll: list | None = None, wait: float = 7.0) -> Recording:
        """Starts listening (the wake-word listener pauses meanwhile). `preroll`: sound already heard (after
        "Hey DeskMat") that belongs to this recording."""
        with self._lock:
            if self.wake:
                self.wake.pause()
            old = self._rec
            if old is not None:                            # a newer recording takes over (e.g. you pressed the key)
                old.superseded = True
                old.done.set()
            if self.wake is not None:
                self.wake.pause()
                # what the wake listener has heard but not looked at yet continues the command, without a gap
                preroll = (preroll or []) + self.wake.drain()
            self._rec = Recording(auto, self.on_level, preroll, grace=0.2 if preroll is not None else None, wait=wait)
            try:
                self._open()
            except Exception:
                self._rec = None
                if self.wake:
                    self.wake.resume()
                raise
            rec = self._rec
        if not auto:
            threading.Thread(target=self._partials, args=(rec,), name="voice-partials", daemon=True).start()
        return rec

    def _partials(self, rec: Recording) -> None:
        """While the shortcut is held: the words so far, about once a second."""
        if getattr(self.stt, "languages", ["en"]) != ["en"]:
            return                     # the quick model is English-only: its guesses at Hindi would be nonsense
        shown = ""
        while not rec.done.wait(0.9):
            if getattr(self.stt, "state", "ready") != "ready" or time.monotonic() - rec.started < 0.8:
                continue
            try:
                text = self.stt.transcribe(rec.audio(), quick=True)
            except Exception:  # noqa: BLE001
                continue
            if text and text != shown and not rec.done.is_set():
                shown = text
                self.on_partial(text)

    def finish(self, rec: Recording | None = None) -> str:
        """Stops (if still recording) and returns what was said ("" for nothing)."""
        rec = rec or self._rec
        if rec is None:
            return ""
        rec.done.set()
        if rec.superseded:
            return ""
        with self._lock:
            if self._rec is rec:
                self._rec = None
                self._close()
                if self.wake:
                    self.wake.resume()
        audio = rec.audio()
        if len(audio) < RATE * 0.3:
            return ""
        if not rec.heard_speech and rec.peak < 0.06:        # really nothing louder than the room
            return ""
        import numpy as np
        peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
        if 0.0005 < peak < 0.5:                            # a quiet mic: bring the voice up for Whisper
            audio = audio * min(8.0, 0.7 / peak)
        text = self.stt.transcribe(audio)
        if self.keep is not None:
            keep_clip(self.keep, audio, text, "command", getattr(self.stt, "name", ""))
        return text

    def listen(self) -> str:
        """Tap the mic: records until the person stops talking, then returns the words."""
        rec = self.start(auto=True)
        rec.done.wait(MAX_AUTO + 1)
        return self.finish(rec)

    def cancel(self) -> None:
        rec = self._rec
        if rec:
            rec.blocks.clear()
            rec.heard_speech = False
            self.finish(rec)

    def close(self) -> None:
        if self.wake:
            self.wake.stop()
        self.cancel()
        self._close(force=True)


# ---- "Hey DeskMat" ----------------------------------------------------------------------------------------
class WakeListener:
    """Listens all the time, cuts the sound into spoken phrases, and runs Whisper only on short phrases (so a
    quiet room costs almost nothing). `on_wake(rest)` gets what was said after "Hey DeskMat" ("" = nothing yet)."""

    def __init__(self, voice: Voice, on_wake: Callable[[str], None], mic: str = "",
                 on_stop: Callable[[], bool] | None = None, busy: Callable[[], bool] | None = None,
                 media: Callable[[], bool] | None = None):
        """on_stop: called when "stop" (or "cancel", "wait"...) is said WITHOUT the wake word while DeskMat is
        busy (busy() is true: working on something, or talking)."""
        self.voice, self.on_wake, self.mic = voice, on_wake, mic
        self.on_stop, self.busy = on_stop, busy or (lambda: False)
        self.media = media or (lambda: False)          # something is playing: the mic may be hearing the speakers
        self._stop = threading.Event()
        self._paused = threading.Event()
        self._thread: threading.Thread | None = None
        import queue
        self._q: queue.Queue = queue.Queue(maxsize=400)
        self.preroll: list = []
        self.audio = None                       # the last phrase that had the wake word in it
        self.rest_audio = None                  # ...and the part of it after the name
        self.keep: Path | None = None

    def take_preroll(self) -> list:
        out, self.preroll = self.preroll, []
        return out

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="wake-word", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive() and not self._stop.is_set())

    def pause(self) -> None:
        self._paused.set()

    def resume(self) -> None:
        self._paused.clear()

    def push(self, block) -> None:
        """A block from the shared microphone stream."""
        import queue
        if self._paused.is_set():
            return
        try:
            self._q.put_nowait(block)
        except queue.Full:
            pass

    def drain(self) -> list:
        """What's been heard but not looked at yet (handed to a recording that's starting)."""
        import queue
        out = list(self.preroll)
        self.preroll = []
        while True:
            try:
                out.append(self._q.get_nowait())
            except queue.Empty:
                return out

    def _run(self) -> None:
        import queue

        import numpy as np
        q = self._q
        try:
            with self.voice._lock:              # noqa: SLF001 - the shared stream
                self.voice._open()              # noqa: SLF001
        except Exception as e:  # noqa: BLE001
            log.warning("Hey DeskMat can't listen: %s", e)
            return
        log.info("Listening for \u201CHey DeskMat\u201D and \u201CHey buddy\u201D")
        cutter = PhraseCutter()
        try:
            while not self._stop.is_set():
                try:
                    block = q.get(timeout=0.3)
                except queue.Empty:
                    continue
                if self._paused.is_set():
                    cutter.reset()
                    continue
                phrase = cutter.feed(block)
                if phrase is None:
                    continue
                if getattr(self.voice.stt, "state", "ready") != "ready":
                    continue
                audio = np.asarray(phrase, dtype="float32")
                peak = float(np.max(np.abs(audio))) if len(audio) else 0.0
                if 0.0005 < peak < 0.5:                    # a quiet mic: bring the voice up, as for commands
                    audio = audio * min(8.0, 0.7 / peak)
                try:
                    t0 = time.perf_counter()
                    text = (self.voice.stt.wake(audio) if hasattr(self.voice.stt, "wake")
                            else self.voice.stt.transcribe(audio, quick=True))
                except Exception:  # noqa: BLE001
                    continue
                rest = wake_rest(text)
                # every phrase it checks is in the log, so a missed "Hey DeskMat" shows what Whisper heard instead
                log.info("Wake check: %r -> %s (%.1fs of sound, %.2fs)", text[:60],
                         "wake" if rest is not None else "no", len(audio) / RATE, time.perf_counter() - t0)
                if rest is None and self.on_stop and STOP.match(text or "") and self.busy():
                    log.info("Heard \u201C%s\u201D: stopping", text)
                    self.on_stop()
                    continue
                if rest is not None and self._doubtful(rest, audio):
                    again = ""
                    try:
                        again = self.voice.stt.verify_wake(audio) if hasattr(self.voice.stt, "verify_wake") else text
                    except Exception as e:  # noqa: BLE001
                        log.info("verify_wake: %s", e)
                    if wake_rest(again) is None:
                        log.info("Wake check: not really \u201CHey DeskMat\u201D (heard unprompted: %r)", again[:60])
                        continue
                if rest is not None:
                    log.info("Heard the wake name (%r)%s", text[:30], f": {rest}" if rest else "")
                    if self.keep is not None:
                        keep_clip(self.keep, audio, text, "wake", "base.en")
                    self.audio = audio                     # the command may be in it: heard again, properly
                    self.rest_audio = None
                    if rest and getattr(self.voice.stt, "languages", ["en"]) != ["en"]:
                        try:                               # the command may not be English: cut the name off
                            self.rest_audio = self.voice.stt.after_name(audio)
                        except Exception as e:  # noqa: BLE001
                            log.info("after_name: %s", e)
                    self.on_wake(rest)
        finally:
            with self.voice._lock:                         # noqa: SLF001
                if self.voice._rec is None:                # noqa: SLF001
                    self.voice._close(force=True)          # noqa: SLF001


    def _doubtful(self, rest: str, audio) -> bool:
        """A wake phrase worth hearing again: a long sentence after the name, or anything while media plays."""
        try:
            playing = bool(self.media())
        except Exception:  # noqa: BLE001
            playing = False
        return playing or len(rest.split()) > 4 or len(audio) / RATE > 3.5


class PhraseCutter:
    """Cuts a stream of blocks into phrases: speech that starts and then stops. Only phrases of 0.4-4 s are
    returned (the wake phrase, maybe with a short command after it)."""

    def __init__(self):
        self.reset()
        self._floor = 0.2

    def reset(self) -> None:
        self.buf: list = []
        self.pre: list = []
        self.speaking = False
        self.quiet = 0.0
        self._lead = 0

    def feed(self, block):
        import numpy as np
        v = level(block)
        if not self.speaking:
            self._floor = self._floor * 0.98 + v * 0.02
        loud = v > max(GATE_MIN + 0.03, self._floor + GATE_OVER + 0.03)
        secs = len(block) / RATE
        if not self.speaking:
            self.pre = (self.pre + [block])[-8:]           # a quarter second before the voice starts
            if loud:
                self.speaking, self.buf, self.quiet = True, list(self.pre), 0.0
                self._lead = len(self.pre) - 1
            return None
        self.buf.append(block)
        self.quiet = 0.0 if loud else self.quiet + secs
        length = len(self.buf) * len(block) / RATE
        if self.quiet >= 0.45 or length > 6.0:
            buf, spoken = self.buf, length - self.quiet - self._lead * len(block) / RATE
            self.reset()
            if 0.3 <= spoken and length <= 6.0:
                return np.concatenate(buf)
        return None


_GREET = {"hey", "hay", "hi", "hello", "ok", "okay", "a", "yo", "hei", "oh", "uh", "um", "so", "hai", "he"}
# The second wake name: "Hey buddy", "heyy buddy", or just "Buddy, open YouTube". A common word, so it only counts
# right after a greeting, or as the first word of the phrase when it's said alone or followed by a pause/comma.
_BUDDY = {"buddy", "buddie", "budy", "buddi", "buddyy", "baddy", "buddhi"}


def _greeting(w: str) -> bool:
    return w in _GREET or bool(re.fullmatch(r"he+y+|ha+y+|hi+|hii+|yo+", w))
_NAME = {"deskmat", "deskmate", "deskmats", "deskmad", "deskmap", "deskman", "desmat", "desmond", "diskmat",
         "deskmatt", "deskmac", "desmet", "deskmet", "dskmat", "discmat"}


def wake_rest(text: str) -> str | None:
    """'Hey DeskMat, volume 30' -> 'volume 30'; 'hey deskmat' -> ''; anything else -> None.
    Whisper writes the name many ways ("Desk Mat", "Deskmate", "Desmond", "desk man"...), so the name is compared
    by its letters, spread over one to three words, after up to two words of greeting ("hey", "ok", "oh hey")."""
    import difflib
    words = re.findall(r"[a-z']+|\d+", (text or "").lower())
    if not words:
        return None

    def like(cand: str) -> float:
        if cand in _NAME:
            return 1.0
        return difflib.SequenceMatcher(None, cand, "deskmat").ratio() if 5 <= len(cand) <= 11 else 0.0
    raw = (text or "").split()
    for i in range(min(3, len(words))):              # "Hey buddy", "heyy buddy, open YouTube", "Buddy!"
        if words[i] not in _BUDDY:
            if not _greeting(words[i]):
                break
            continue
        greeted = i > 0 and all(_greeting(w) for w in words[:i])
        alone = len(words) == i + 1
        paused = len(raw) > i and raw[i].rstrip("'\"").endswith((",", ".", "!", "?"))
        if (i == 0 and (alone or paused)) or (greeted and (alone or paused or len(words) <= 8)):
            return " ".join(raw[i + 1:]).strip(" ,.!?") if len(raw) > i else ""
        break
    best = None
    for start in range(0, min(3, len(words))):
        odd = bool(start) and not _greeting(words[start - 1])   # "Hate DeskMat", "Paint DeskMat": "hey" misheard
        if odd and (start > 1 or len(words) > 8):
            break                                       # otherwise only greetings may come before the name
        for n in (1, 2, 3):
            if start + n > len(words):
                break
            score = like("".join(words[start:start + n]))
            greeted = start > 0
            need = 0.95 if odd else 0.7 if greeted else (0.8 if len(words) <= start + n + 6 else 0.9)
            if n == 3:
                need += 0.05                            # three words joined: be a little stricter
            if odd and start + n < len(words):
                raw = (text or "").split()
                if len(raw) < start + n or not raw[start + n - 1].endswith((",", ".", "!", "?")):
                    continue                            # "the desk mat is dirty": a sentence, not a call
            if score >= need and (best is None or score > best[0]):
                best = (score, start + n)
    if best is None:
        return None
    used = best[1]
    rest_words = (text or "").split()
    rest = " ".join(rest_words[used:]) if len(rest_words) >= used else ""
    return rest.strip(" ,.!?")
