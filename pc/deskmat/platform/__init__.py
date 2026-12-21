"""Picks the OS-specific implementation. Linux and macOS get their own modules later;
until then they use the generic one, which supports launching apps and opening URLs."""
from __future__ import annotations

import sys

from .base import Platform


def get_platform(dry_run: bool = False) -> Platform:
    if dry_run:
        from .dryrun import DryRunPlatform
        return DryRunPlatform()
    if sys.platform == "win32":
        from .windows import WindowsPlatform
        return WindowsPlatform()
    from .generic import GenericPlatform
    return GenericPlatform()
