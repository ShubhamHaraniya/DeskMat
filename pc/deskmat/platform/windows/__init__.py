"""Windows implementation."""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess

import comtypes

from ..base import Platform, PlatformError
from ..urls import browser_argv
from . import audio, bluetooth, brightness, clipboard, kbdlight, keys, media, winops

log = logging.getLogger(__name__)

DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200

_MEDIA_VK = {
    "play_pause": keys.VK["media_play_pause"],
    "play": keys.VK["media_play_pause"],
    "pause": keys.VK["media_play_pause"],
    "next": keys.VK["media_next"],
    "prev": keys.VK["media_prev"],
    "stop": keys.VK["media_stop"],
}


def _dpi_aware() -> None:
    """Mouse positions in real screen pixels, also on scaled (125 %, 150 %) displays."""
    import ctypes
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))   # per monitor v2
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass


def _handler_command(scheme: str) -> str | None:
    """The command Windows runs for a link of this kind: the user's choice of browser or app, if it has one."""
    import winreg
    progid = None
    try:
        key = rf"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\{scheme}\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            progid = winreg.QueryValueEx(k, "ProgId")[0]
    except OSError:
        progid = scheme              # e.g. spotify:, whatsapp:, ms-settings: register the scheme itself
    for root in (progid, scheme):
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{root}\shell\open\command") as k:
                cmd = winreg.QueryValueEx(k, "")[0]
                if cmd and cmd.strip():
                    return cmd
        except OSError:
            continue
    return None


def _url_argv(scheme: str, url: str) -> list[str]:
    cmd = _handler_command(scheme)
    if cmd:
        argv = browser_argv(cmd, url)
        if argv and os.path.isfile(argv[0]):
            return argv
    # No usable command (for example a handler that is a COM object): let rundll32 open it in its own process.
    return ["rundll32.exe", "url.dll,FileProtocolHandler", url]


class WindowsPlatform(Platform):
    name = "windows"

    def __init__(self):
        _dpi_aware()

    def thread_init(self) -> None:
        comtypes.CoInitialize()

    def open_target(self, target: str) -> None:
        # Links go straight to the browser (or app) with the address on its command line. Windows' own
        # "open" (os.startfile) hands the address over by COM, which needs a thread that pumps messages;
        # DeskMat's threads don't, so Chrome opened without the page.
        m = re.match(r"^([a-zA-Z][a-zA-Z0-9+.-]*):", target)
        if m and len(m.group(1)) > 1:           # "C:\..." is a drive, not a scheme
            argv = _url_argv(m.group(1).lower(), target)
            try:
                subprocess.Popen(argv, close_fds=True, creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP)
                return
            except OSError as e:
                log.info("Opening %s with %s failed (%s); asking Windows instead", target, argv[0], e)
        try:
            os.startfile(target)  # files and folders, and the fallback for links
        except OSError as e:
            raise PlatformError(f"Windows could not open '{target}': {e.strerror or e}") from e

    def launch(self, path: str, args: list[str], cwd: str | None) -> None:
        resolved = shutil.which(path) if not os.path.isabs(path) else (path if os.path.exists(path) else None)
        try:
            if resolved and resolved.lower().endswith((".exe", ".com", ".bat", ".cmd")):
                subprocess.Popen(
                    [resolved, *args], cwd=cwd or None, close_fds=True,
                    creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP,
                )
            else:
                # Shortcuts (.lnk), App Paths names like "chrome", documents, etc.
                os.startfile(path, arguments=subprocess.list2cmdline(args), cwd=cwd or None)
        except OSError as e:
            raise PlatformError(f"Could not start '{path}': {e.strerror or e}") from e

    def kbd_light(self, level: int) -> int:
        try:
            kbdlight.set_level(level)
        except OSError as e:
            raise PlatformError(f"Keyboard light: {e.strerror or e}") from e
        return level

    def has_kbd_light(self) -> bool:
        return kbdlight.available()

    def media(self, op: str) -> None:
        vk = _MEDIA_VK.get(op)
        if vk is None:
            raise PlatformError(f"Unknown media op '{op}'")
        # First the playing app itself (YouTube in Chrome, Spotify...); a media key only when there's no session.
        from . import media as _media
        r = _media.control(op)
        if r["status"] == "done":
            return
        if r["status"] == "idle":
            raise PlatformError("Nothing is playing right now.")
        if r["status"] == "refused":
            # YouTube in a browser with no next/previous for Windows: use YouTube's own shortcut instead.
            if _media.browser_fallback(op, r.get("app", ""), r.get("title", "")):
                return
            hint = " Switch to its tab first." if any(b in r.get("app", "").lower() for b in _media.BROWSERS) else ""
            raise PlatformError(r["why"] + "." + hint)
        keys.press_combo([vk])

    def volume(self, op: str, step: int = 5, value: int | None = None) -> int | None:
        try:
            if op == "up":
                return audio.change_volume(+abs(step))
            if op == "down":
                return audio.change_volume(-abs(step))
            if op == "set":
                if value is None:
                    raise PlatformError("volume 'set' needs a 'value' 0-100")
                return audio.set_volume(value)
            if op in ("mute", "unmute", "toggle_mute"):
                audio.set_mute({"mute": True, "unmute": False, "toggle_mute": None}[op])
                return audio.get_volume()
            if op in ("mic_mute", "mic_unmute", "mic_toggle_mute"):
                state = {"mic_mute": True, "mic_unmute": False, "mic_toggle_mute": None}[op]
                audio.set_mute(state, audio.E_CAPTURE)
                return None
        except comtypes.COMError as e:
            if op.startswith("mic"):
                raise PlatformError("No default microphone found") from e
            # No usable endpoint (rare): fall back to the media volume keys.
            log.warning("Core Audio failed (%s), using volume keys instead", e)
            fallback = {"up": "volume_up", "down": "volume_down", "toggle_mute": "volume_mute"}.get(op)
            if not fallback:
                raise PlatformError(f"Volume control failed: {e}") from e
            keys.press_combo([keys.VK[fallback]])
            return None
        raise PlatformError(f"Unknown volume op '{op}'")

    def hotkey(self, key_names: list[str]) -> None:
        if not key_names:
            raise PlatformError("hotkey needs at least one key")
        keys.press_combo([keys.vk_of(k) for k in key_names])

    def type_text(self, text: str) -> None:
        """Hindi, Gujarati, emoji... are pasted: typed as characters they come out wrong in some apps (an input
        method in the way, or an app that reads keys rather than characters). The clipboard is put back after."""
        if text.isascii() or clipboard.holds_more_than_text():
            keys.type_text(text)
            return
        import time
        try:
            old = clipboard.get_text()
        except PlatformError:
            keys.type_text(text)                   # the clipboard is busy: type it after all
            return
        clipboard.set_text(text)
        try:
            keys.press_combo([keys.VK["ctrl"], keys.vk_of("v")])
            time.sleep(0.3)                         # the app reads the clipboard after the key press
        finally:
            try:
                clipboard.set_text(old) if old else clipboard.clear()
            except PlatformError:
                pass

    def window(self, op: str, app: str | None) -> bool:
        return winops.window_op(op, app)

    def system(self, op: str, delay: int = 0) -> None:
        winops.system_op(op, delay)

    def bluetooth(self, on: bool | None = None) -> bool | None:
        return bluetooth.run(on)

    def sensed(self, name: str) -> bool | None:
        try:
            if name == "mute":
                return bool(audio.endpoint_volume(audio.E_RENDER).GetMute())
            if name == "mic_mute":
                return bool(audio.endpoint_volume(audio.E_CAPTURE).GetMute())
        except comtypes.COMError:
            return None  # no such device
        return None

    def foreground_app(self) -> str | None:
        return winops.foreground_app()

    def wait_for_modifiers(self) -> None:
        keys.wait_for_modifiers()

    def script_flags(self) -> int:
        return winops.CREATE_NO_WINDOW

    # ---- 1.1 --------------------------------------------------------------------------------------------
    def hotkey_ex(self, key_names: list[str], hold_ms: int = 0, scancode: bool = False) -> None:
        if not key_names:
            raise PlatformError("hotkey needs at least one key")
        keys.press_combo([keys.vk_of(k) for k in key_names], hold=max(keys.GAP, hold_ms / 1000), scancode=scancode)

    def mouse(self, op, x=None, y=None, amount=0, button="left") -> None:
        keys.mouse(op, x, y, amount, button)

    def pointer(self, dx: int, dy: int, wheel: int = 0, hwheel: int = 0) -> None:
        keys.pointer(dx, dy, wheel, hwheel)

    def clipboard_get(self) -> str:
        return clipboard.get_text()

    def clipboard_set(self, text: str) -> None:
        clipboard.set_text(text)

    def audio_devices(self, kind: str = "output") -> list[dict]:
        try:
            return audio.list_devices(audio.E_RENDER if kind == "output" else audio.E_CAPTURE)
        except comtypes.COMError as e:
            raise PlatformError(f"Windows could not list the audio devices: {e}") from e

    def set_audio_device(self, device_id: str, kind: str = "output") -> None:
        try:
            audio.set_default_device(device_id)
        except comtypes.COMError as e:
            raise PlatformError(f"Windows refused to switch the audio device: {e}") from e

    def _sessions(self, app: str) -> list:
        exe = app if app.endswith(".exe") else app + ".exe"
        try:
            return audio.app_sessions(exe, winops.exe_of_pid)
        except comtypes.COMError as e:
            raise PlatformError(f"Windows could not list the apps playing sound: {e}") from e

    def app_volume(self, app: str, op: str, step: int = 5, value: int | None = None) -> int | None:
        sessions = self._sessions(app)
        if not sessions:
            raise PlatformError(f"'{app}' is not playing any sound right now")
        level = None
        for v in sessions:
            cur = round(v.GetMasterVolume() * 100)
            if op in ("up", "down", "set"):
                new = {"up": cur + step, "down": cur - step, "set": value}[op]
                level = max(0, min(100, int(new)))
                v.SetMasterVolume(level / 100.0, None)
            else:
                muted = {"mute": True, "unmute": False, "toggle_mute": not v.GetMute()}[op]
                v.SetMute(muted, None)
                level = cur
        return level

    def get_app_volume(self, app: str) -> int | None:
        try:
            sessions = self._sessions(app)
        except PlatformError:
            return None
        return round(sessions[0].GetMasterVolume() * 100) if sessions else None

    def get_volume(self, kind: str = "output") -> int | None:
        try:
            return audio.get_level(audio.E_RENDER if kind == "output" else audio.E_CAPTURE)
        except comtypes.COMError:
            return None

    def set_level(self, kind: str, value: int) -> None:
        try:
            audio.set_volume(value, unmute=True, flow=audio.E_RENDER if kind == "output" else audio.E_CAPTURE)
        except comtypes.COMError as e:
            raise PlatformError("No default microphone found" if kind == "input" else f"Volume control failed: {e}") from e

    def brightness(self, op: str, step: int = 10, value: int | None = None) -> int | None:
        if op != "set":
            cur = brightness.get()
            if cur is None:
                raise PlatformError("No screen here lets DeskMat change its brightness. For a monitor, switch on "
                                    "DDC/CI in its own menu")
            value = cur + step if op == "up" else cur - step
        new = brightness.set_level(int(value))
        if new is None:
            raise PlatformError("No screen here lets DeskMat change its brightness. For a monitor, switch on "
                                "DDC/CI in its own menu")
        return new

    def get_brightness(self) -> int | None:
        return brightness.get()

    def foreground_window(self) -> tuple[str | None, str]:
        return winops.foreground_window()

    def now_playing(self) -> dict | None:
        return media.now_playing()

    def record_start(self) -> None:
        from .recorder import Recorder
        if not hasattr(self, "_recorder"):
            self._recorder = Recorder()
        self._recorder.start()

    def record_stop(self):
        rec = getattr(self, "_recorder", None)
        return rec.stop() if rec else []
