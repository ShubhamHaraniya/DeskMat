"""M4 action types.

  multi    {"steps": [action, ...], "stopOnError": true}     run actions one after another
  delay    {"ms": 250}                                          pause inside a multi (max 10 s)
  text     {"text": "Hello", "enter": false}                    type text into the focused app
  script   {"shell": "powershell"|"cmd"|"python", "code": "..."}  or  {"path": "C:\\x.ps1"}
           + "wait": false (default: start and return) | true (wait up to "timeout" s, report output)
  window   {"op": "focus"|"minimize"|"maximize"|"restore"|"toggle_maximize"|"close",
            "app": "spotify.exe" (omit = the window in front),
            "launch": "spotify" (focus only: start it when it isn't running)}
  system   {"op": "lock"|"sleep"|"hibernate"|"display_off"|"shutdown"|"restart"|"logoff"|"cancel_shutdown",
            "delay": 10 (seconds, shutdown/restart)}
  toggle   {"on": action, "off": action, "sense": "mute"|"mic_mute"}   (run by the server; it keeps state)
  folder / back / profile                                      handled on the phone, never sent here
"""
from __future__ import annotations

import re

import os
import shutil
import subprocess
import sys
import threading
import tempfile
import time

from ..platform.base import SENSES, SYSTEM_OPS, WINDOW_OPS, PlatformError
from .builtin import _expand
from .registry import ActionContext, ActionError, Cancelled, register, run_nested

MAX_STEPS = 50
OUTPUT_TAIL = 400


@register("multi")
def multi(action: dict, ctx: ActionContext):
    steps = action.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ActionError("multi needs 'steps', a list of actions")
    if len(steps) > MAX_STEPS:
        raise ActionError(f"multi allows at most {MAX_STEPS} steps")
    stop = action.get("stopOnError", True)
    errors = []
    for i, step in enumerate(steps, 1):
        ctx.check()
        try:
            run_nested(step, ctx)
        except Cancelled:
            raise
        except ActionError as e:
            if stop:
                raise ActionError(f"step {i}: {e}") from e
            errors.append(f"step {i}: {e}")
        except Exception as e:  # PlatformError and friends
            if stop:
                raise ActionError(f"step {i}: {e}") from e
            errors.append(f"step {i}: {e}")
    if errors:
        raise ActionError("; ".join(errors))


@register("delay")
def delay(action: dict, ctx: ActionContext):
    ms = action.get("ms")
    if isinstance(ms, bool) or not isinstance(ms, (int, float)) or not 0 <= ms <= 10_000:
        raise ActionError("delay needs 'ms', a number 0-10000")
    ctx.sleep(ms / 1000)


@register("text")
def text(action: dict, ctx: ActionContext):
    t = action.get("text")
    if not isinstance(t, str) or not t:
        raise ActionError("text needs a non-empty 'text'")
    if len(t) > 5000:
        raise ActionError("text is limited to 5000 characters")
    ctx.platform.type_text(t + ("\n" if action.get("enter") else ""))


def _system_exe(name: str) -> str:
    """Full path, so a file with the same name in some current folder can't take its place."""
    root = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
    for p in (os.path.join(root, name), os.path.join(root, "WindowsPowerShell", "v1.0", name)):
        if os.path.isfile(p):
            return p
    return name


def find_python() -> str:
    """The Python for script actions. The packaged app isn't a Python itself, so it looks for one."""
    if not getattr(sys, "frozen", False):
        return sys.executable
    for name in ("python", "python3", "py"):
        p = shutil.which(name)
        # Windows has a fake python.exe that only opens the Store; it is an empty file.
        if p and os.path.getsize(p) > 0:
            return p
    raise ActionError("Python scripts need Python on this PC. Get it from python.org and tick 'Add to PATH'")


def _script_command(action: dict) -> list[str]:
    path, code = action.get("path"), action.get("code")
    if path:
        p = _expand(str(path))
        if not os.path.isfile(p):
            raise ActionError(f"script '{p}' does not exist")
        ext = os.path.splitext(p)[1].lower()
        if ext == ".ps1":
            return [_system_exe("powershell.exe"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", p]
        if ext in (".bat", ".cmd"):
            return [_system_exe("cmd.exe"), "/d", "/c", p]
        if ext in (".py", ".pyw"):
            return [find_python(), p]
        raise ActionError("script 'path' must be a .ps1, .bat, .cmd or .py file (use launch for programs)")
    if not isinstance(code, str) or not code.strip():
        raise ActionError("script needs 'code' or 'path'")
    shell = action.get("shell", "powershell")
    if shell == "powershell":
        return [_system_exe("powershell.exe"), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command",
                code]
    if shell == "cmd":
        lines = [ln.rstrip() for ln in code.splitlines() if ln.strip()]
        if len(lines) == 1:
            return [_system_exe("cmd.exe"), "/d", "/c", lines[0]]
        # Several lines run as a batch file, so blocks such as if (...) ( ... ) keep working.
        fd, tmp = tempfile.mkstemp(suffix=".cmd", prefix="deskmat-")
        with os.fdopen(fd, "w", encoding="utf-8", newline="\r\n") as f:
            f.write("@echo off\nchcp 65001 >nul\n" + "\n".join(lines) + "\n")
        return [_system_exe("cmd.exe"), "/d", "/c", tmp]
    if shell == "python":
        return [find_python(), "-c", code]
    raise ActionError("script 'shell' must be powershell, cmd or python")


def _remove_temp(cmd: list[str]) -> None:
    last = cmd[-1] if cmd else ""
    if os.path.basename(last).startswith("deskmat-") and last.endswith(".cmd") \
            and os.path.dirname(last) == tempfile.gettempdir():
        try:
            os.remove(last)
        except OSError:
            pass


def kill_tree(proc: subprocess.Popen) -> None:
    """Stops a script and every program it started."""
    try:
        import psutil
        for child in psutil.Process(proc.pid).children(recursive=True):
            try:
                child.kill()
            except psutil.Error:
                pass
    except Exception:  # noqa: BLE001 - psutil missing or the process already gone
        pass
    try:
        proc.kill()
    except OSError:
        pass


@register("script")
def script(action: dict, ctx: ActionContext):
    cmd = _script_command(action)
    cwd = action.get("cwd")
    cwd = _expand(str(cwd)) if cwd else None
    if cwd and not os.path.isdir(cwd):
        raise ActionError(f"cwd '{cwd}' is not a folder")
    flags = ctx.platform.script_flags()
    if not action.get("wait"):
        try:
            subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True)
        except OSError as e:
            raise ActionError(f"could not start the script: {e}") from e
        return None
    timeout = action.get("timeout", 30)
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 1 <= timeout <= 120:
        raise ActionError("script 'timeout' must be 1-120 seconds")
    try:
        proc = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, creationflags=flags)
    except OSError as e:
        raise ActionError(f"could not start the script: {e}") from e
    chunks: list[bytes] = []
    reader = threading.Thread(target=lambda: chunks.append(proc.stdout.read()), daemon=True)
    reader.start()
    end = time.monotonic() + timeout
    try:
        while proc.poll() is None:
            if time.monotonic() > end:
                kill_tree(proc)
                raise ActionError(f"script still running after {timeout} s (stopped)")
            ctx.check()
            ctx.cancel.wait(0.05)
    except Cancelled:
        kill_tree(proc)
        raise
    reader.join(2)
    _remove_temp(cmd)
    out = b"".join(chunks).decode("utf-8", "replace").strip()
    tail = out[-OUTPUT_TAIL:]
    if proc.returncode != 0:
        raise ActionError(f"script failed (exit {proc.returncode})" + (f": {tail}" if tail else ""))
    return {"exit": 0, "output": tail}


@register("window")
def window(action: dict, ctx: ActionContext):
    op = action.get("op")
    if op not in WINDOW_OPS:
        raise ActionError(f"window 'op' must be one of {', '.join(WINDOW_OPS)}")
    app = action.get("app")
    if app is not None and (not isinstance(app, str) or not app.strip()):
        raise ActionError("window 'app' must be an exe name like \"spotify.exe\"")
    app = app.strip() if app else None
    if ctx.platform.window(op, app):
        return None
    launch = action.get("launch")
    if op == "focus" and isinstance(launch, str) and launch.strip():
        try:
            run_nested({"type": "launch", "path": launch}, ctx)
        except (ActionError, PlatformError):
            # Store apps (Spotify, WhatsApp…) aren't on the PATH, but most open through their link
            # type: "spotify" -> spotify:. Only for a bare name, never for a path.
            name = launch.strip().lower().removesuffix(".exe")
            if not re.fullmatch(r"[a-z][a-z0-9-]{1,30}", name):
                raise
            try:
                ctx.platform.open_target(name + ":")
            except Exception as e:  # noqa: BLE001 - say what the user can do, not Windows' text
                raise ActionError(f"Couldn't start {launch.strip()}. Is it installed? Open it once by hand, "
                                  f"or set the button to start the program's .exe.") from e
        return None
    raise ActionError(f"no window of '{app}' is open" if app else "no window is in front")


@register("system")
def system(action: dict, ctx: ActionContext):
    op = action.get("op")
    if op not in SYSTEM_OPS:
        raise ActionError(f"system 'op' must be one of {', '.join(SYSTEM_OPS)}")
    d = action.get("delay", 0)
    if isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= 600:
        raise ActionError("system 'delay' must be 0-600 seconds")
    ctx.platform.system(op, d)


# ---- toggles ---------------------------------------------------------------------------------
_SENSE_DEFAULTS = {
    "mute": ({"type": "volume", "op": "mute"}, {"type": "volume", "op": "unmute"}),
    "mic_mute": ({"type": "volume", "op": "mic_mute"}, {"type": "volume", "op": "mic_unmute"}),
}


def toggle_branch(action: dict, currently_on: bool) -> dict:
    """The action a toggle runs when pressed: 'off' when it is on, else 'on'."""
    sense = action.get("sense")
    if sense is not None and sense not in SENSES:
        raise ActionError(f"toggle 'sense' must be one of {', '.join(SENSES)}")
    key = "off" if currently_on else "on"
    branch = action.get(key)
    if branch is None and sense:
        branch = _SENSE_DEFAULTS[sense][1 if currently_on else 0]
    if not isinstance(branch, dict) or "type" not in branch:
        raise ActionError(f"toggle needs an '{key}' action")
    if branch.get("type") == "toggle":
        raise ActionError("a toggle cannot contain another toggle")
    return branch


@register("toggle")
def toggle(action: dict, ctx: ActionContext):
    raise ActionError("a toggle only works as a tile's own action, not inside a multi")


# ---- handled on the phone ------------------------------------------------------------------
def _phone_only(action: dict, ctx: ActionContext):
    raise ActionError(f"'{action['type']}' is handled by the phone")


for _t in ("folder", "back", "profile"):
    register(_t)(_phone_only)
