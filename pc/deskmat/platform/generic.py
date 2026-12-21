"""Cross-platform fallback used on Linux/macOS until their own modules land."""
from __future__ import annotations

import subprocess
import sys
import webbrowser

from .base import Platform, PlatformError


class GenericPlatform(Platform):
    name = sys.platform

    def open_target(self, target):
        if "://" in target:
            webbrowser.open(target)
            return
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, target], start_new_session=True)

    def launch(self, path, args, cwd):
        try:
            subprocess.Popen([path, *args], cwd=cwd or None, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as e:
            raise PlatformError(f"Could not start {path}: {e}") from e

    def media(self, op):
        raise PlatformError(f"Media keys are not supported on {self.name} yet")

    def volume(self, op, step=5, value=None):
        raise PlatformError(f"Volume control is not supported on {self.name} yet")

    def hotkey(self, keys):
        raise PlatformError(f"Hotkeys are not supported on {self.name} yet")
