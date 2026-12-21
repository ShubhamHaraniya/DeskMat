"""DeskMat's own window (1.7.5): the command that starts it, and the fallback to the browser."""
import sys
from pathlib import Path

from deskmat.companion import window


def test_own_window_command_runs_deskmat_with_window(monkeypatch):
    monkeypatch.setattr(window.sys, "platform", "win32")
    monkeypatch.setattr(window.importlib.util, "find_spec", lambda name: object())
    cmd, cwd = window._command("http://127.0.0.1:8766/#key=k", Path("/data"))
    assert cmd[1:5] == ["-m", "deskmat", "--window", "http://127.0.0.1:8766/#key=k"]
    assert cmd[-2:] == ["--data-dir", str(Path("/data"))]
    assert cwd and Path(cwd, "deskmat").is_dir()


def test_frozen_runs_the_exe(monkeypatch):
    monkeypatch.setattr(window.sys, "platform", "win32")
    monkeypatch.setattr(window.importlib.util, "find_spec", lambda name: object())
    monkeypatch.setattr(window.sys, "frozen", True, raising=False)
    cmd, cwd = window._command("u", None)
    assert cmd == [sys.executable, "--window", "u"] and cwd is None


def test_without_pywebview_it_opens_the_browser(monkeypatch):
    opened = []
    monkeypatch.setattr(window, "_proc", None)
    monkeypatch.setattr(window, "_command", lambda url, d: None)
    monkeypatch.setattr(window, "_browser", opened.append)
    window.open_window("http://x/", None)
    assert opened == ["http://x/"]


def test_warm_up_waits_for_ollama_to_start(monkeypatch):
    """After signing in, DeskMat can start before Ollama: the warm-up tries again instead of giving up."""
    import asyncio
    from deskmat.assistant import vision
    from deskmat.assistant.llm import AiUnavailable
    v = vision.ScreenVision() if hasattr(vision, "ScreenVision") else None
    if v is None:
        cls = next(c for c in vars(vision).values() if isinstance(c, type) and hasattr(c, "warm_up") and hasattr(c, "pick"))
        v = cls.__new__(cls)
    calls = []

    async def pick():
        calls.append(1)
        raise AiUnavailable("Ollama isn't running")

    v.pick = pick
    asyncio.run(v.warm_up(tries=3, wait=0))
    assert len(calls) == 3
