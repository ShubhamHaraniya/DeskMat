"""Your voice, measured: you read a few sentences, and every speech model is scored on them.

    python -m deskmat.voicetest [--big] [--gpu] [--again]

1. Shows a sentence (English, Hinglish, Hindi, Gujarati); after the beep you say it, recorded the way DeskMat
   records commands. (--again: use the recordings from last time.)
2. Checks the sound itself: loudness, background noise, clipping, and whether the microphone only sends phone-
   quality sound (some Bluetooth headsets do), which no speech model hears well.
3. Each speech model writes every recording down (picking the language itself, as DeskMat does), the local AI
   turns Hindi or Gujarati into the English DeskMat acts on, and the result is scored by how many of the words
   that matter came through, and how fast:
     small.en (English only, as before), small (multilingual), and with --big medium and large-v3-turbo
     (about 1.5 GB each). --gpu uses the graphics card (installs NVIDIA's CUDA libraries for Python, ~1 GB, once).

Writes %APPDATA%\\DeskMat\\logs\\voice-test.txt and keeps the recordings in logs\\voice-test\\.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import wave

from .core.paths import default_data_dir

DATA = default_data_dir()
OUT = DATA / "logs"
CLIPS = OUT / "voice-test"
REPORT = OUT / "voice-test.txt"
LINES: list[str] = []

# (language, what to say, the words that must come through in the English DeskMat acts on)
SENTENCES = [
    ("en", "Open Shubham Haraniya's chat on WhatsApp", "open shubham haraniya chat whatsapp"),
    ("en", "Play Taarak Mehta Ka Ooltah Chashmah episode 3129 on YouTube", "play taarak mehta episode 3129 youtube"),
    ("en", "Minimize the YouTube window, not the whole Chrome", "minimize youtube window chrome"),
    ("en", "Set the volume to forty percent", "volume forty percent"),
    ("hinglish", "YouTube kholo aur Arijit Singh ka gaana chalao", "youtube arijit singh song play"),
    ("hinglish", "Shubham Haraniya ki chat WhatsApp pe kholo", "shubham haraniya chat whatsapp open"),
    ("hinglish", "Volume chalis percent kar do", "volume forty percent"),
    ("hinglish", "Ye video full screen kar do", "video full screen"),
    ("hi", "\u0938\u094D\u0915\u094D\u0930\u0940\u0928 \u092A\u0930 \u0915\u094D\u092F\u093E \u0939\u0948, "
     "\u092C\u0924\u093E\u0913", "screen what"),
    ("hi", "\u0935\u0940\u0921\u093F\u092F\u094B \u0930\u094B\u0915 \u0926\u094B", "pause video"),
    ("hi", "\u0924\u093E\u0930\u0915 \u092E\u0947\u0939\u0924\u093E \u0915\u093E \u0909\u0932\u094D\u091F\u093E "
     "\u091A\u0936\u094D\u092E\u093E \u091A\u0932\u093E\u0913", "play taarak mehta"),
    ("gu", "\u0AAF\u0AC1\u0A9F\u0ACD\u0AAF\u0AC1\u0AAC \u0A96\u0ACB\u0AB2\u0ACB", "open youtube"),
    ("gu", "\u0A85\u0AB5\u0ABE\u0A9C \u0A93\u0A9B\u0ACB \u0A95\u0AB0\u0ACB", "volume down"),
    ("gu", "\u0AB5\u0ACB\u0A9F\u0ACD\u0AB8\u0A8F\u0AAA \u0AAA\u0AB0 \u0AB6\u0AC1\u0AAD\u0AAE\u0AA8\u0ACB "
     "\u0A9A\u0AC7\u0A9F \u0A96\u0ACB\u0AB2\u0ACB", "open shubham chat whatsapp"),
]
ROMAN = {9: "screen par kya hai, batao", 10: "video rok do", 11: "Taarak Mehta Ka Ooltah Chashmah chalao",
         12: "YouTube kholo", 13: "avaaj ochho karo", 14: "WhatsApp par Shubham no chat kholo"}
LANG_NAMES = {"en": "English", "hinglish": "Hinglish", "hi": "Hindi", "gu": "Gujarati"}


def say(text: str = "") -> None:
    print(text, flush=True)
    LINES.append(text)
    OUT.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(LINES) + "\n", encoding="utf-8")


def words(t: str) -> list[str]:
    t = t.lower().replace("%", " percent").replace("40", "forty").replace("5", "five")
    t = t.replace("summarise", "summarize").replace("minimise", "minimize").replace("'s", "s")
    return re.findall(r"[a-z0-9]+", t)


def wer(ref: str, hyp: str) -> float:
    r, h = words(ref), words(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev = cur
    return d[len(h)] / max(1, len(r))


def save(path, audio) -> None:
    import numpy as np
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm.tobytes())


def load(path):
    import numpy as np
    with wave.open(str(path)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype("float32") / 32768


def sound_check(audio) -> dict:
    """Loudness, noise and bandwidth of one recording."""
    import numpy as np
    a = np.asarray(audio, dtype="float32")
    frames = a[: len(a) // 320 * 320].reshape(-1, 320)               # 20 ms
    rms = np.sqrt((frames ** 2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    noise, voice = float(np.percentile(db, 10)), float(np.percentile(db, 95))
    spec = np.abs(np.fft.rfft(a * np.hanning(len(a)))) ** 2
    f = np.fft.rfftfreq(len(a), 1 / 16000)
    high = float(spec[(f > 4000)].sum() / max(spec[(f > 300)].sum(), 1e-12))
    return {"secs": round(len(a) / 16000, 1), "peak": round(float(np.max(np.abs(a))), 3),
            "voice_db": round(voice, 1), "noise_db": round(noise, 1), "snr_db": round(voice - noise, 1),
            "clipped_pct": round(float((np.abs(a) > 0.98).mean() * 100), 2), "above_4khz": round(high, 4)}


def record() -> list[tuple[str, str, str, str]]:
    from . import voice
    from .assistant.settings import Settings
    s = Settings(DATA).data
    try:
        import sounddevice as sd
        dev = sd.query_devices(s.get("mic") or None, "input")
        say(f"Microphone: {dev['name']} (its own rate {int(dev['default_samplerate'])} Hz, "
            f"{dev['max_input_channels']} channel(s))")
    except Exception as e:  # noqa: BLE001
        say(f"Microphone: {e}")

    class NoStt:
        state, name = "ready", "none"

        def transcribe(self, audio, quick=False):
            return ""
    v = voice.Voice(stt=NoStt(), mic=s.get("mic", ""))
    CLIPS.mkdir(parents=True, exist_ok=True)
    out = []
    print("\nRead each sentence after the beep, the way you'd talk to DeskMat. It stops when you stop.\n", flush=True)
    for i, (lang, text, keys) in enumerate(SENTENCES, 1):
        roman = f"   ({ROMAN[i]})" if i in ROMAN else ""
        print(f"[{i}/{len(SENTENCES)}] ({LANG_NAMES[lang]})  {text}{roman}", flush=True)
        time.sleep(1.4)
        try:
            import winsound
            winsound.Beep(880, 120)
        except Exception:  # noqa: BLE001
            pass
        rec = v.start(auto=True)
        rec.done.wait(voice.MAX_AUTO + 1)
        v.finish(rec)
        audio = rec.audio()
        path = CLIPS / f"{i:02d}.wav"
        save(path, audio)
        out.append((str(path), lang, text, keys))
        print(f"      recorded {len(audio) / 16000:.1f}s{'' if rec.heard_speech else '  (no speech heard?)'}", flush=True)
    v.close()
    (CLIPS / "sentences.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    return out


def gpu_setup() -> bool:
    import subprocess
    say("Installing NVIDIA's CUDA libraries for Python (once)...")
    r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "nvidia-cublas-cu12", "nvidia-cudnn-cu12==9.*"],
                       capture_output=True, text=True)
    if r.returncode:
        say(f"  couldn't install: {r.stderr[-400:]}")
        return False
    from . import voice
    voice._CUDA = None                                         # noqa: SLF001 - check again
    ok = voice._cuda_works()                                   # noqa: SLF001
    say(f"  the GPU {'works' if ok else 'still does not work'} for speech")
    return ok


def found(keys: str, english: str) -> float:
    """How many of the words that matter came through (spelling a little off still counts)."""
    import difflib
    got = words(english)
    want = keys.split()
    hit = sum(1 for k in want if any(difflib.SequenceMatcher(None, k, g).ratio() >= 0.8 for g in got))
    return hit / max(1, len(want))


def main(argv=None) -> None:
    import asyncio

    import numpy as np
    ap = argparse.ArgumentParser()
    ap.add_argument("--big", action="store_true")
    ap.add_argument("--gpu", action="store_true")
    ap.add_argument("--again", action="store_true")
    args = ap.parse_args(argv)
    say(f"DeskMat voice test \u2014 {time.strftime('%Y-%m-%d %H:%M:%S')}")
    if args.again and (CLIPS / "sentences.json").is_file():
        clips = [tuple(x) for x in json.loads((CLIPS / "sentences.json").read_text(encoding="utf-8"))]
    else:
        clips = record()

    say("\n== The sound ==")
    audios = {c[0]: load(c[0]) for c in clips}
    checks = {p: sound_check(a) for p, a in audios.items()}
    for i, c in enumerate(clips, 1):
        k = checks[c[0]]
        say(f"  {i:02d} {k['secs']:4.1f}s  voice {k['voice_db']:6.1f} dB  noise {k['noise_db']:6.1f} dB  "
            f"(SNR {k['snr_db']:4.1f})  peak {k['peak']:.2f}  clipped {k['clipped_pct']}%  >4kHz {k['above_4khz']}")
    snr = float(np.median([k["snr_db"] for k in checks.values()]))
    hf = float(np.median([k["above_4khz"] for k in checks.values()]))
    say(f"Median SNR {snr:.0f} dB {'(good)' if snr >= 25 else '(noisy: a closer mic or a quieter room helps)'}; "
        f"sound above 4 kHz {hf:.4f} {'(full quality)' if hf > 0.002 else '(PHONE QUALITY: this mic sends 8 kHz sound)'}")
    if any(k["clipped_pct"] > 0.5 for k in checks.values()):
        say("Some recordings are clipped: the mic is set too loud (Windows Sound settings > Input > volume).")

    from faster_whisper import WhisperModel

    from . import voice
    from .assistant import INDIC_SCRIPT, TRANSLATE
    from .assistant.settings import Settings, make_brain
    st = Settings(DATA)
    brain = make_brain(st)
    loop = asyncio.new_event_loop()
    brain_ok = loop.run_until_complete(brain.ready())
    say(f"\nTranslating with: {loop.run_until_complete(brain.name()) if brain_ok else 'NO MODEL (Ollama not running?)'}")

    def english(text: str) -> str:
        if not INDIC_SCRIPT.search(text) or not brain_ok:
            return text
        out = loop.run_until_complete(brain.chat([{"role": "system", "content": TRANSLATE},
                                                  {"role": "user", "content": text}], None, 120))
        return (out or "").strip().splitlines()[0] if out and out.strip() else ""

    if args.gpu:
        gpu_setup()
    cuda = voice._cuda_works()                                 # noqa: SLF001
    folder = str(DATA / "models")
    vocab = voice.vocabulary(st.data.get("words", ""))
    say(f"Names it knows: {', '.join(vocab) or '(none)'}")
    hot = ", ".join(["DeskMat", *vocab])
    allowed = voice.languages_for("indian")
    configs = [("small.en (English only, before)", "small.en"), ("small (multilingual)", "small")]
    if args.big:
        configs += [("medium (multilingual)", "medium"), ("large-v3-turbo", "large-v3-turbo")]
    devices = [("cuda", "float16")] if cuda else [("cpu", "int8")]
    say("\n== The models ==")
    results = []
    for label, name in configs:
        for dev, ct in devices:
            if dev == "cpu" and name == "large-v3-turbo":
                say(f"\n{label}: skipped on the CPU (too slow to use; needs the graphics card: run with -Gpu)")
                continue
            try:
                t = time.perf_counter()
                m = WhisperModel(name, device=dev, compute_type=ct, download_root=folder, cpu_threads=4)
                load_s = time.perf_counter() - t
            except Exception as e:  # noqa: BLE001
                say(f"{label} on {dev}: couldn't load ({e})")
                continue
            by_lang: dict[str, list[float]] = {}
            secs = []
            say(f"\n{label} on {dev} (loaded in {load_s:.0f}s):")
            for p, lang, _text, keys in clips:
                a = audios[p]
                peak = float(np.max(np.abs(a))) if len(a) else 0
                if 0.0005 < peak < 0.5:
                    a = a * min(8.0, 0.7 / peak)
                t = time.perf_counter()
                use = "en"
                if not name.endswith(".en"):
                    _, _, probs = m.detect_language(a)
                    use = voice._pick(dict(probs), allowed)        # noqa: SLF001 - what DeskMat does
                segs, _ = m.transcribe(a, language=use, hotwords=hot, beam_size=5, vad_filter=False,
                                       condition_on_previous_text=False, without_timestamps=True, temperature=0.0)
                heard = voice.fix_names(voice.clean(" ".join(x.text for x in segs)), vocab)
                secs.append(time.perf_counter() - t)
                en = english(heard)
                score = found(keys, en)
                by_lang.setdefault(lang, []).append(score)
                say(f"   {score:4.0%} {secs[-1]:4.1f}s [{use}] {heard}" + (f"  =>  {en}" if en != heard else ""))
            parts = ", ".join(f"{LANG_NAMES[k]} {sum(v) / len(v):.0%}" for k, v in by_lang.items())
            allv = [x for v in by_lang.values() for x in v]
            results.append((sum(allv) / len(allv), sum(secs) / len(secs), f"{label} on {dev}", parts))
            say(f"   => understood {sum(allv) / len(allv):.0%} ({parts}); {sum(secs) / len(secs):.1f}s per sentence")
            del m
    say("\n== Summary (best first; % = the words that matter that came through) ==")
    for sc, sp, name, parts in sorted(results, key=lambda r: -r[0]):
        say(f"  {sc:5.0%}  {sp:4.1f}s  {name}   ({parts})")
    say(f"\nReport: {REPORT}")


if __name__ == "__main__":
    main()
