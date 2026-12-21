"""The interface every OS implementation provides."""
from __future__ import annotations

from abc import ABC, abstractmethod

MEDIA_OPS = ("play_pause", "play", "pause", "next", "prev", "stop")
VOLUME_OPS = ("up", "down", "set", "mute", "unmute", "toggle_mute", "mic_mute", "mic_unmute", "mic_toggle_mute")


class PlatformError(Exception):
    """An action could not be carried out; the message is shown on the phone."""


class Platform(ABC):
    name = "base"

    def thread_init(self) -> None:
        """Called once in each action worker thread (e.g. to initialise COM)."""

    @abstractmethod
    def open_target(self, target: str) -> None:
        """Open a URL, file or folder with its default handler."""

    @abstractmethod
    def launch(self, path: str, args: list[str], cwd: str | None) -> None:
        """Start a program."""

    @abstractmethod
    def media(self, op: str) -> None:
        """One of MEDIA_OPS."""

    @abstractmethod
    def volume(self, op: str, step: int = 5, value: int | None = None) -> int | None:
        """One of VOLUME_OPS. Returns the new master volume 0-100 when known."""

    @abstractmethod
    def hotkey(self, keys: list[str]) -> None:
        """Press keys together, e.g. ["ctrl", "shift", "esc"]."""

    # ---- M4. Defaults say "not supported" so a new OS module can add them one by one. -------
    def type_text(self, text: str) -> None:
        """Types text as if from a keyboard (any Unicode, newlines become Enter)."""
        raise PlatformError(f"Typing text is not supported on {self.name} yet")

    def window(self, op: str, app: str | None) -> bool:
        """One of WINDOW_OPS on the app's main window (exe name like "spotify.exe"), or on the
        foreground window when app is None. Returns False if no such window exists."""
        raise PlatformError(f"Window control is not supported on {self.name} yet")

    def system(self, op: str, delay: int = 0) -> None:
        """One of SYSTEM_OPS. delay = seconds before shutdown/restart."""
        raise PlatformError(f"System control is not supported on {self.name} yet")

    def sensed(self, name: str) -> bool | None:
        """Real on/off state of something, for toggles (one of SENSES); None = unknown."""
        return None

    def foreground_app(self) -> str | None:
        """Lower-case exe name of the app in front, e.g. "obs64.exe"; None = unknown."""
        return None

    def wait_for_modifiers(self) -> None:
        """Returns once Ctrl, Alt, Shift and Win are released (or after a moment)."""

    def script_flags(self) -> int:
        """subprocess creationflags that hide a script's console window."""
        return 0

    # ---- 1.1: mouse, clipboard, audio devices, app volume, brightness, now playing ------------
    def hotkey_ex(self, keys: list[str], hold_ms: int = 0, scancode: bool = False) -> None:
        """Like hotkey, holding the keys for hold_ms, optionally as hardware scan codes (games)."""
        self.hotkey(keys)

    def mouse(self, op: str, x: int | None = None, y: int | None = None, amount: int = 0,
              button: str = "left") -> None:
        """One of MOUSE_OPS. x/y: screen pixels for move/click at; amount: scroll notches or pixels."""
        raise PlatformError(f"Mouse control is not supported on {self.name} yet")

    def pointer(self, dx: int, dy: int, wheel: int = 0, hwheel: int = 0) -> None:
        """The trackpad: moves the pointer by dx/dy pixels and scrolls by wheel/hwheel (120 = one notch,
        positive = up / right)."""
        raise PlatformError(f"The trackpad is not supported on {self.name} yet")

    def clipboard_get(self) -> str:
        raise PlatformError(f"The clipboard is not supported on {self.name} yet")

    def clipboard_set(self, text: str) -> None:
        raise PlatformError(f"The clipboard is not supported on {self.name} yet")

    def audio_devices(self, kind: str = "output") -> list[dict]:
        """[{"id", "name", "default": bool}] for "output" (speakers) or "input" (microphones)."""
        raise PlatformError(f"Audio devices are not supported on {self.name} yet")

    def set_audio_device(self, device_id: str, kind: str = "output") -> None:
        raise PlatformError(f"Audio devices are not supported on {self.name} yet")

    def app_volume(self, app: str, op: str, step: int = 5, value: int | None = None) -> int | None:
        """One of VOLUME_OPS (without mic ops) for one app's sound, e.g. "spotify.exe". Returns 0-100."""
        raise PlatformError(f"Per-app volume is not supported on {self.name} yet")

    def get_app_volume(self, app: str) -> int | None:
        return None

    def get_volume(self, kind: str = "output") -> int | None:
        """Master volume (or microphone level) 0-100, None = unknown."""
        return None

    def set_level(self, kind: str, value: int) -> None:
        """Sets "output" or "input" level 0-100 (used by sliders)."""
        raise PlatformError(f"Volume control is not supported on {self.name} yet")

    def brightness(self, op: str, step: int = 10, value: int | None = None) -> int | None:
        """"up" / "down" / "set" for all screens that allow it. Returns the new level 0-100."""
        raise PlatformError(f"Screen brightness is not supported on {self.name} yet")

    def get_brightness(self) -> int | None:
        return None

    def kbd_light(self, level: int) -> int:
        """Sets the keyboard backlight, 0 (off) to 3 (brightest). Returns the level set."""
        raise PlatformError(f"The keyboard light can't be set on {self.name}")

    def has_kbd_light(self) -> bool:
        return False

    def bluetooth(self, on: bool | None = None) -> bool | None:
        """Switches Bluetooth on or off (None = only ask). Returns whether it is on; None = no Bluetooth
        or not supported."""
        return None

    def foreground_window(self) -> tuple[str | None, str]:
        """(exe name, window title) of the app in front. Store apps report their own exe."""
        return self.foreground_app(), ""

    def record_start(self) -> None:
        """Starts recording key presses for a macro (only while the user records, at most 60 s)."""
        raise PlatformError(f"Recording is not supported on {self.name} yet")

    def record_stop(self) -> list[tuple[float, str, bool, str]]:
        """Stops recording; returns (seconds, key name, down, typed character) events."""
        return []

    def now_playing(self) -> dict | None:
        """{"title", "artist", "album", "playing": bool, "app", "art": PNG/JPEG bytes or None}, or None."""
        return None


WINDOW_OPS = ("focus", "minimize", "maximize", "restore", "close", "toggle_maximize")
SYSTEM_OPS = ("lock", "sleep", "hibernate", "display_off", "shutdown", "restart", "logoff", "cancel_shutdown")
SENSES = ("mute", "mic_mute")
MOUSE_OPS = ("click", "double_click", "right_click", "middle_click", "move", "move_by", "scroll", "hscroll",
             "down", "up")
MOUSE_BUTTONS = ("left", "right", "middle")
APP_VOLUME_OPS = ("up", "down", "set", "mute", "unmute", "toggle_mute")
