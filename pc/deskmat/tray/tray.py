"""System tray icon and menu."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING

import pystray
from PIL import Image, ImageDraw

from ..companion.window import open_in_os as _open
from . import autostart

if TYPE_CHECKING:
    from ..app import DeskMatApp

log = logging.getLogger(__name__)


LOGO = Path(__file__).resolve().parents[1] / "companion" / "web" / "logo.png"


def make_icon_image(size: int = 64) -> Image.Image:
    """DeskMat's mark (the voice island with its four coloured bars), from the window's logo.png at any size."""
    try:
        with Image.open(LOGO) as im:
            return im.convert("RGBA").resize((size, size), Image.LANCZOS)
    except OSError:
        log.warning("logo.png is missing: using a plain mark")
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, size - 1, size - 1), radius=size // 4, fill=(99, 63, 230, 255))
    return img


class Tray:
    def __init__(self, app: "DeskMatApp"):
        self.app = app
        self.icon = pystray.Icon("DeskMat", make_icon_image(), "DeskMat", self._menu())

    def _menu(self) -> pystray.Menu:
        Item = pystray.MenuItem
        app = self.app

        def device_items():
            devices = app.devices.list()
            if not devices:
                yield Item("No paired phones", None, enabled=False)
                return
            for d in devices:
                yield Item(f"Unpair {d['name']}", self._unpair_cb(d["id"]))
            yield pystray.Menu.SEPARATOR
            yield Item("Unpair all", lambda: app.unpair(None))

        return pystray.Menu(
            Item(lambda _: f"DeskMat · {app.status_text()}", None, enabled=False),
            pystray.Menu.SEPARATOR,
            Item("Open DeskMat", lambda: app.open_companion(), default=True),
            Item("Pair a new phone…", lambda: app.show_pairing()),
            Item("Paired phones", pystray.Menu(device_items)),
            pystray.Menu.SEPARATOR,
            Item("Open data folder", lambda: _open(str(app.paths.root))),
            Item("Open log", lambda: _open(str(app.paths.logs / "deskmat.log"))),
            Item("Start with Windows", self._toggle_autostart,
                 checked=lambda _: autostart.is_enabled(), visible=autostart.is_supported()),
            pystray.Menu.SEPARATOR,
            Item("Quit", self._quit),
        )

    def _unpair_cb(self, device_id: str):
        return lambda: self.app.unpair(device_id)

    def _toggle_autostart(self, icon, item) -> None:
        try:
            autostart.set_enabled(not autostart.is_enabled())
        except OSError as e:
            log.error("Could not change autostart: %s", e)

    def _quit(self, icon, item) -> None:
        self.quit()

    def quit(self) -> None:
        self.app.stop()
        self.icon.stop()

    def notify(self, text: str) -> None:
        try:
            self.icon.notify(text, "DeskMat")
        except Exception:  # notifications are best-effort
            pass

    def run(self) -> None:
        self.icon.run()
