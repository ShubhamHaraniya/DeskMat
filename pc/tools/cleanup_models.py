"""Frees disk space the assistant doesn't use: speech models and AI models that are no longer needed, and old
DeskMat version packs. Shows everything first and deletes nothing without a yes for each item.

    python tools/cleanup_models.py            # asks about each unused item
    python tools/cleanup_models.py --list     # only shows what is there and what is in use
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from deskmat.assistant.settings import Settings  # noqa: E402
from deskmat.voice import Whisper, model_for  # noqa: E402

STORE = Path(os.environ.get("APPDATA", Path.home())) / "DeskMat"
ROOT = Path(__file__).resolve().parents[2]


def size_of(p: Path) -> int:
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())


def mb(n: int) -> str:
    return f"{n / 1e6:,.0f} MB" if n < 1e9 else f"{n / 1e9:.2f} GB"


def ask(question: str) -> bool:
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def whisper_models(listing: bool) -> int:
    s = Settings(STORE).data
    used = {Whisper.QUICK, model_for(s["voice_model"], s["language"])}
    folder = STORE / "models"
    freed = 0
    print(f"\nSpeech models in {folder} (in use: {', '.join(sorted(used))})")
    for d in sorted(folder.glob("models--Systran--faster-whisper-*")):
        name = d.name.split("faster-whisper-", 1)[1]
        n = size_of(d)
        mark = "in use" if name in used else "not used"
        print(f"  {name:16} {mb(n):>10}  {mark}")
        if name not in used and not listing and ask(f"  Delete the speech model {name} ({mb(n)})?"):
            shutil.rmtree(d, ignore_errors=True)
            freed += n
            print("    deleted")
    return freed


def ollama_models(listing: bool) -> None:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as r:
            tags = json.load(r).get("models", [])
    except Exception as e:  # noqa: BLE001
        print(f"\nOllama isn't answering ({e}); skipping AI models.")
        return
    s = Settings(STORE).data
    keep = {s.get("local_model") or "", s.get("vision_model") or "", "qwen3-vl:2b-instruct"} - {""}
    print(f"\nAI models in Ollama (DeskMat uses: {', '.join(sorted(keep))})")
    for m in tags:
        name, n = m.get("name", ""), int(m.get("size") or 0)
        used = name in keep
        print(f"  {name:28} {mb(n):>10}  {'in use' if used else 'not used by DeskMat'}")
        if not used and not listing and ask(f"  Remove {name} from Ollama ({mb(n)})? Other apps may use it."):
            subprocess.run(["ollama", "rm", name], check=False)


def old_packs(listing: bool) -> int:
    packs = sorted((ROOT / "_backup").glob("deskmat-*-redesign.tar.gz"), key=lambda p: p.stat().st_mtime, reverse=True)
    old = packs[3:]
    freed = 0
    print(f"\nVersion packs in _backup: {len(packs)} (the newest 3 are kept)")
    if old and not listing and ask(f"  Delete the {len(old)} older packs ({mb(sum(p.stat().st_size for p in old))})?"):
        for p in old:
            freed += p.stat().st_size
            p.unlink(missing_ok=True)
        print("    deleted")
    return freed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true", help="only show, delete nothing")
    a = ap.parse_args()
    freed = whisper_models(a.list) + old_packs(a.list)
    ollama_models(a.list)
    if not a.list:
        print(f"\nFreed {mb(freed)} (not counting Ollama).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
