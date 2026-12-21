"""The island, native (Qt): `deskmat --island URL`.

One see-through, always-on-top window at the top centre of the screen, with real per-pixel transparency: the
capsule is drawn with smooth edges and a soft shadow, over frosted glass (a blurred picture of what's behind it,
taken while the island is still hidden). It morphs between states with a spring, and everything in it is drawn
natively: the listening wave, the light running round the rim while it works, the answer, the confirm, the timer.

It talks to DeskMat over the same local API as the web island did: a stream of events in, a few POSTs out.
"""
from __future__ import annotations

import json
import logging
import math
import os
import struct
import sys
import tempfile
import threading
import time
import urllib.request
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

from PySide6.QtCore import (QByteArray, QEasingCurve, QEvent, QObject, QPointF, QRect, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QBrush, QColor, QConicalGradient, QFont, QFontMetricsF, QGuiApplication, QImage,
                           QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QPixmap, QRadialGradient, QRegion)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)

from .icons import ICONS, TINT

log = logging.getLogger("deskmat.island")

W, H = 780, 640                   # the window (logical px): room for the biggest capsule and its shadow
TOP = 10                          # the capsule's distance from the top of the screen
SNAPSHOTS = Path.cwd().parent / "_island_shots"
KEYS = ("#0A84FF", "#30D158", "#FF453A", "#FFD60A")
WAVE = ((10, 132, 255), (142, 108, 247), (255, 79, 139), (255, 159, 10), (100, 210, 255))
SIZES = {"type": 640, "listen": 460, "think": 380, "scan": 380, "reply": 600, "ask": 500, "timer": 236}
HEIGHTS = {"listen": 78, "think": 48, "scan": 48, "timer": 40}
RADII = {"type": 28, "listen": 30, "think": 24, "scan": 24, "reply": 30, "ask": 30, "timer": 20}


def font(px: float, weight=QFont.Weight.Normal, display: bool = False) -> QFont:
    f = QFont()
    f.setFamilies(["Segoe UI Variable Display" if display else "Segoe UI Variable Text", "Segoe UI Variable",
                   "Segoe UI", "Inter", "Helvetica Neue", "Arial"])
    f.setPixelSize(round(px))
    f.setWeight(weight)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


def icon(name: str, color: str, size: int, dpr: float = 2.0) -> QPixmap:
    svg = ICONS.get(name) or ICONS["spark"]
    r = QSvgRenderer(QByteArray(svg.replace("currentColor", color).encode()))
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r.render(p)
    p.end()
    pm.setDevicePixelRatio(dpr)
    return pm


# ---- talking to DeskMat ------------------------------------------------------------------------------------
class Link(QObject):
    event = Signal(dict)

    def __init__(self, url: str):
        super().__init__()
        parts = urlsplit(url)
        self.base = f"{parts.scheme}://{parts.netloc}"
        self.key = parts.fragment.removeprefix("key=")

    def _req(self, path: str, body: dict | None = None) -> urllib.request.Request:
        data = json.dumps(body).encode() if body is not None else None
        return urllib.request.Request(self.base + path, data=data, method="POST" if data is not None else "GET",
                                      headers={"X-DeskMat-Key": self.key, "Content-Type": "application/json"})

    def post(self, path: str, body: dict | None = None, wait: bool = False):
        def go():
            try:
                with urllib.request.urlopen(self._req(path, body or {}), timeout=10) as r:
                    return json.loads(r.read() or b"{}")
            except Exception as e:  # noqa: BLE001
                log.info("post %s: %s", path, e)
                return {}
        if wait:
            return go()
        threading.Thread(target=go, daemon=True).start()
        return None

    def listen(self) -> None:
        def run():
            wait = 0.5
            while True:
                try:
                    with urllib.request.urlopen(self._req("/api/island/events"), timeout=40) as r:
                        log.info("connected to DeskMat")
                        wait = 0.5
                        for line in r:
                            line = line.strip()
                            if line:
                                try:
                                    self.event.emit(json.loads(line))
                                except ValueError:
                                    pass
                except Exception as e:  # noqa: BLE001
                    log.info("events: %s", e)
                time.sleep(wait)
                wait = min(wait * 2, 8)
        threading.Thread(target=run, name="island-events", daemon=True).start()


# ---- small living pieces -------------------------------------------------------------------------------------
class Keys(QWidget):
    """DeskMat's four keys: still, pressing in turn (working), or following your voice."""

    def __init__(self, mode: str = "still", small: bool = False):
        super().__init__()
        self.mode, self.small, self.level = mode, small, 0.0
        self._shown = [0.0, 0.0, 0.0, 0.0]          # each key's height, eased towards the voice level
        self.setFixedSize(QSize(26 if small else 34, 16 if small else 24))
        self._t0 = time.monotonic()
        if mode != "still":
            self._timer = QTimer(self, interval=16, timeout=self.update)
            self._timer.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bw = 4.0 if self.small else 5.0
        gap = 3.0 if self.small else 4.0
        t = time.monotonic() - self._t0
        for i, c in enumerate(KEYS):
            if self.mode == "press":
                ph = ((t / 1.1) - i * 0.13) % 1.0
                k = math.sin(ph / 0.5 * math.pi) if ph < 0.5 else 0.0
                h = 8 + 12 * k
                a = 0.6 + 0.4 * k
            elif self.mode == "level":
                # the middle keys a little taller, all eased: it follows the voice without twitching
                want = max(0.0, min(1.0, self.level * (0.8, 1.0, 0.95, 0.75)[i] * (0.9 + 0.1 * math.sin(t * 2.2 + i))))
                self._shown[i] += (want - self._shown[i]) * (0.35 if want > self._shown[i] else 0.12)
                h = (6 if self.small else 8) + self._shown[i] * (9 if self.small else 15)
                a = 1.0
            else:
                h, a = (6 if self.small else 8), 1.0
            x = i * (bw + gap)
            y = (self.height() - h) / 2
            col = QColor(c)
            if not self.small:                                     # a soft glow under each key
                g = QColor(col)
                g.setAlphaF(0.28 * a)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(g)
                p.drawRoundedRect(QRectF(x - 2, y - 2, bw + 4, h + 4), bw / 2 + 2, bw / 2 + 2)
            col.setAlphaF(a)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawRoundedRect(QRectF(x, y, bw, h), bw / 2, bw / 2)


class Shimmer(QWidget):
    """A line of text with light running through it (while it works)."""

    def __init__(self, text: str, px: float = 15):
        super().__init__()
        self.text, self.f = text, font(px)
        self.setMinimumHeight(24)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._t0 = time.monotonic()
        QTimer(self, interval=33, timeout=self.update).start()

    def natural(self) -> float:
        return QFontMetricsF(self.f).horizontalAdvance(self.text) + 4

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setFont(self.f)
        w = max(1.0, self.width())
        x = ((time.monotonic() - self._t0) / 1.6 % 1.0) * w * 2 - w * 0.5
        g = QLinearGradient(x - w * 0.5, 0, x + w * 0.5, 0)
        g.setColorAt(0, QColor(255, 255, 255, 110))
        g.setColorAt(0.5, QColor(255, 255, 255, 255))
        g.setColorAt(1, QColor(255, 255, 255, 110))
        p.setPen(QPen(QBrush(g), 1))
        text = QFontMetricsF(self.f).elidedText(self.text, Qt.TextElideMode.ElideRight, w)
        p.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)


class Wave(QWidget):
    """Five glowing ribbons that swell with your voice."""

    def __init__(self):
        super().__init__()
        self.amp, self.target = 0.24, 0.24
        self._t0 = time.monotonic()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        QTimer(self, interval=16, timeout=self._tick).start()

    def level(self, v: float) -> None:
        self.target = max(self.target, min(1.0, 0.24 + v * 1.1))

    def _tick(self):
        self.amp += (self.target - self.amp) * (0.10 if self.target > self.amp else 0.06)
        self.target = max(0.24, self.target * 0.96)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        w, h = self.width(), self.height()
        mid, t = h / 2, time.monotonic() - self._t0
        for k, (r, g, b) in enumerate(WAVE):
            freq, speed, phase = 1.1 + k * 0.38, 1.3 + k * 0.33, k * 1.7
            a = self.amp * (0.55 + 0.45 * math.sin(t * 1.1 + k * 2.1)) * h * 0.48
            line = QPainterPath()
            for i in range(0, int(w) + 1, 3):
                u = i / w
                env = math.sin(math.pi * u) ** 2
                y = mid + math.sin(u * math.pi * 2 * freq + t * speed + phase) * a * env
                if i == 0:
                    line.moveTo(i, y)
                else:
                    line.lineTo(i, y)
            fill = QPainterPath(line)
            fill.lineTo(w, mid)
            fill.lineTo(0, mid)
            fill.closeSubpath()
            fg = QLinearGradient(0, mid - a, 0, mid + a)
            fg.setColorAt(0, QColor(r, g, b, 70))
            fg.setColorAt(0.5, QColor(r, g, b, 8))
            fg.setColorAt(1, QColor(r, g, b, 70))
            p.fillPath(fill, fg)
            lg = QLinearGradient(0, 0, w, 0)
            lg.setColorAt(0, QColor(r, g, b, 0))
            lg.setColorAt(0.5, QColor(r, g, b, 120))
            lg.setColorAt(1, QColor(r, g, b, 0))
            p.strokePath(line, QPen(QBrush(lg), 5))                 # glow
            lg.setColorAt(0.5, QColor(r, g, b, 245))
            p.strokePath(line, QPen(QBrush(lg), 1.8))               # the ribbon


class Chip(QWidget):
    """A tinted rounded square with an icon in it."""

    def __init__(self, name: str, tint: str | None = None, size: int = 28, glyph: int = 15):
        super().__init__()
        self.tint = QColor(tint or TINT.get(name, "#8E8E93"))
        self.pm = icon(name, self.tint.name(), glyph)
        self.glyph = glyph
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(self.tint)
        bg.setAlphaF(0.18)
        p.setPen(QPen(QColor(self.tint.red(), self.tint.green(), self.tint.blue(), 60), 1))
        p.setBrush(bg)
        r = self.width() * 0.32
        p.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), r, r)
        o = (self.width() - self.glyph) / 2
        p.drawPixmap(QRectF(o, o, self.glyph, self.glyph).toRect(), self.pm)


class Level(QWidget):
    def __init__(self, value: float):
        super().__init__()
        self.value, self.shown = max(0.0, min(100.0, value)), 0.0
        self.setFixedSize(110, 6)
        self._a = QVariantAnimation(self, startValue=0.0, endValue=self.value, duration=700,
                                    easingCurve=QEasingCurve.Type.OutCubic)
        self._a.valueChanged.connect(self._set)
        QTimer.singleShot(220, self._a.start)

    def _set(self, v):
        self.shown = v
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 36))
        p.drawRoundedRect(QRectF(0, 0, self.width(), 6), 3, 3)
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0, QColor("#6FB6FF"))
        g.setColorAt(1, QColor("#FFFFFF"))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(0, 0, max(6.0, self.width() * self.shown / 100), 6), 3, 3)


class Panel(QFrame):
    """A pane of lighter glass inside the capsule (the list of what it did, a card)."""

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(255, 255, 255, 26), 1))
        p.setBrush(QColor(255, 255, 255, 17))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)


class Mic(QPushButton):
    def __init__(self):
        super().__init__()
        self.setFixedSize(38, 38)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Talk")
        self.pm = icon("mic", "#ffffff", 18)
        self.setStyleSheet("QPushButton { background: transparent; border: 0; }")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QLinearGradient(0, 0, self.width(), self.height())
        g.setColorAt(0, QColor(10, 132, 255, 170))
        g.setColorAt(0.55, QColor(142, 108, 247, 170))
        g.setColorAt(1, QColor(255, 79, 139, 160))
        p.setBrush(g)
        p.setPen(QPen(QColor(255, 255, 255, 70 if self.underMouse() else 50), 1))
        p.drawEllipse(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1))
        p.drawPixmap(QRect(10, 10, 18, 18), self.pm)


BTN = ("QPushButton {{ background: {bg}; color: {fg}; border: 1px solid {line}; border-radius: {r}px; padding: 0 16px; "
       "font-weight: 600; font-size: {fs}px; height: {h}px; }} QPushButton:hover {{ background: {hover}; }} "
       "QPushButton:pressed {{ padding-top: 1px; }}")


def button(text: str, kind: str = "glass", height: int = 32, fs: int = 13) -> QPushButton:
    b = QPushButton(text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFixedHeight(height)
    b.setFont(font(fs, QFont.Weight.DemiBold))
    styles = {
        "glass": dict(bg="rgba(255,255,255,0.12)", fg="#fff", line="rgba(255,255,255,0.10)", hover="rgba(255,255,255,0.20)"),
        "danger": dict(bg="qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #FF5A50, stop:1 #E8352B)", fg="#fff",
                       line="rgba(255,255,255,0.18)", hover="#FF6A60"),
        "accent": dict(bg="qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #2E96FF, stop:1 #0A6FE0)", fg="#fff",
                       line="rgba(255,255,255,0.18)", hover="#3AA0FF"),
    }
    b.setStyleSheet(BTN.format(r=height // 2, h=height, fs=fs, **styles[kind]))
    return b


def label(text: str, px: float, color: str = "#fff", weight=QFont.Weight.Normal, display=False, wrap=False) -> QLabel:
    lab = QLabel(text)
    lab.setFont(font(px, weight, display))
    lab.setStyleSheet(f"color: {color}; background: transparent;")
    lab.setWordWrap(wrap)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    return lab


# ---- the island ------------------------------------------------------------------------------------------------
class Island(QWidget):
    def __init__(self, link: Link):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle("DeskMat island")
        self.link = link
        self.state = "closed"
        self.cap = QRectF(W / 2 - 60, TOP, 120, 36)
        self.radius = 18.0
        self.backdrop: QImage | None = None
        self.content: QWidget | None = None
        self.rim = 0.0
        self.ctx: dict | None = None
        self.sugs: list[str] = []
        self.heard = ""
        self.holding = False
        self.sounds = True
        self.token = None
        self.timers: dict[str, dict] = {}
        self.prev_hwnd = 0
        self._anim: QVariantAnimation | None = None
        self._life = QTimer(self, singleShot=True, timeout=self.close_island)
        self._rim_timer = QTimer(self, interval=16, timeout=self._spin)
        self._chimes = _chimes()
        scr = QGuiApplication.primaryScreen().geometry()
        self.setGeometry(scr.x() + (scr.width() - W) // 2, scr.y(), W, H)
        link.event.connect(self.on_event)

    # ---- drawing the capsule ----
    def paintEvent(self, _):
        if self.state == "closed" and not self.isVisible():
            return
        p = QPainter(self)
        r, rad = self.cap, min(self.radius, self.cap.height() / 2)
        # The capsule (shadow, glass, tint, edges) is drawn once per size and reused: the voice wave, the keys
        # and the light round the rim redraw many times a second, and redrawing all of it each time made it stutter.
        key = (round(r.x(), 1), round(r.y(), 1), round(r.width(), 1), round(r.height(), 1), round(rad, 1),
               id(self.backdrop))
        if getattr(self, "_bg_key", None) != key:
            dpr = self.devicePixelRatioF()
            pm = QPixmap(int(W * dpr), int(H * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.GlobalColor.transparent)
            q = QPainter(pm)
            self._paint_capsule(q, r, rad)
            q.end()
            self._bg, self._bg_key = pm, key
        p.drawPixmap(0, 0, self._bg)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.state in ("think", "scan"):                            # the light running round the rim
            g = QConicalGradient(r.center(), -self.rim)
            for stop, c in ((0.0, QColor(10, 132, 255, 0)), (0.12, QColor(10, 132, 255, 0)), (0.26, QColor(10, 132, 255)),
                            (0.36, QColor(142, 108, 247)), (0.46, QColor(255, 79, 139)), (0.6, QColor(255, 159, 10, 0)),
                            (1.0, QColor(10, 132, 255, 0))):
                g.setColorAt(stop, c)
            p.setPen(QPen(QBrush(g), 1.8))
            p.drawRoundedRect(r.adjusted(0.9, 0.9, -0.9, -0.9), rad - 0.9, rad - 0.9)

    def _paint_capsule(self, p: QPainter, r: QRectF, rad: float) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # a soft shadow under it
        p.setPen(Qt.PenStyle.NoPen)
        for i in range(16, 0, -1):
            a = int(9 * (1 - i / 17) ** 1.6) + 1
            p.setBrush(QColor(0, 0, 0, a))
            p.drawRoundedRect(r.adjusted(-i * 0.9, -i * 0.4 + 6, i * 0.9, i * 1.3 + 6), rad + i, rad + i)
        path = QPainterPath()
        path.addRoundedRect(r, rad, rad)
        p.save()
        p.setClipPath(path)
        if self.backdrop is not None:                                  # frosted glass: the blurred screen
            p.drawImage(QRectF(0, 0, W, H), self.backdrop)
        else:
            p.fillRect(r, QColor(26, 26, 32))
        tint = QLinearGradient(0, r.top(), 0, r.bottom())
        tint.setColorAt(0, QColor(58, 58, 70, 140))
        tint.setColorAt(0.55, QColor(28, 28, 36, 168))
        tint.setColorAt(1, QColor(16, 16, 22, 190))
        p.fillRect(r, tint)
        sheen = QRadialGradient(QPointF(r.center().x(), r.top() - r.height() * 0.3), max(r.width(), 1) * 0.6)
        sheen.setColorAt(0, QColor(255, 255, 255, 36))
        sheen.setColorAt(1, QColor(255, 255, 255, 0))
        p.fillRect(r, sheen)
        p.restore()
        # hairline, and a brighter edge along the top
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 30), 1))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad - 0.5, rad - 0.5)
        top = QLinearGradient(0, r.top(), 0, r.top() + min(28.0, r.height() * 0.6))
        top.setColorAt(0, QColor(255, 255, 255, 70))
        top.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(QPen(QBrush(top), 1))
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad - 0.5, rad - 0.5)

    def _spin(self):
        self.rim = (self.rim + 2.6) % 360
        self.update()

    # ---- morphing ----
    def _target(self, state: str, width: float, height: float) -> QRectF:
        return QRectF((W - width) / 2, TOP, width, height)

    def _morph(self, rect: QRectF, radius: float, spring: bool = True) -> None:
        if self._anim:
            self._anim.stop()
        start, r0 = QRectF(self.cap), self.radius
        if abs(rect.width() - start.width()) < 2 and abs(rect.height() - start.height()) < 2:
            spring = False                                      # (almost) the same size: no bounce
        a = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=420 if spring else 240)
        curve = QEasingCurve(QEasingCurve.Type.OutBack if spring else QEasingCurve.Type.OutCubic)
        curve.setOvershoot(0.45)                                # a soft settle, not a bounce
        a.setEasingCurve(curve)
        # The click area is set once for the whole move (changing a window's shape every frame makes Windows
        # redraw all of it: that was the shaking), and tightened when it ends.
        self._mask(start.united(rect).adjusted(-8, -4, 8, 8))

        def step(t):
            t = float(t)
            self.cap = QRectF(start.x() + (rect.x() - start.x()) * t, start.y() + (rect.y() - start.y()) * t,
                              max(40.0, start.width() + (rect.width() - start.width()) * t),
                              max(30.0, start.height() + (rect.height() - start.height()) * t))
            self.radius = r0 + (radius - r0) * min(1.0, t)
            if self.content:
                self.content.setGeometry(self.cap.toAlignedRect())
            self.update()
        a.valueChanged.connect(step)
        a.finished.connect(self._settled)
        self._anim = a
        a.start()

    def _mask(self, around: QRectF | None = None) -> None:
        """Clicks only where the island is (the rest of the window lets them through)."""
        r = (around or self.cap).adjusted(-30, -10, 30, 40).toAlignedRect()
        if r != getattr(self, "_masked", None):
            self._masked = r
            self.setMask(QRegion(r))

    def _settled(self) -> None:
        self._mask()
        if (SNAPSHOTS.parent / "island-debug.txt").is_file():
            QTimer.singleShot(300, self._snapshot)

    def _snapshot(self) -> None:
        try:
            SNAPSHOTS.mkdir(exist_ok=True)
            shots = sorted(SNAPSHOTS.glob("*.png"))
            for old in shots[:-40]:
                old.unlink(missing_ok=True)
            n = int(shots[-1].stem.split("-")[0]) + 1 if shots else 1
            box = self.cap.adjusted(-40, -10, 40, 50).toAlignedRect()
            self.grab(box).save(str(SNAPSHOTS / f"{n:03d}-{self.state}.png"))   # the island itself (it's out of captures)
        except Exception as e:  # noqa: BLE001
            log.info("snapshot: %s", e)

    def _appear(self) -> None:
        """From hidden: take the glass (what's behind, blurred), then show."""
        if self.isVisible():
            return
        self.backdrop = self._capture()
        self.cap = QRectF(W / 2 - 60, TOP, 120, 36)
        self.radius = 18
        self.setWindowOpacity(0.0)
        self._mask()
        self.show()
        self.raise_()
        fade = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=160)
        fade.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))
        fade.start()
        self._fade = fade
        if sys.platform == "win32":
            QTimer.singleShot(0, self._topmost)

    def _capture(self) -> QImage | None:
        try:
            from PIL import Image, ImageEnhance, ImageFilter
            scr = QGuiApplication.primaryScreen()
            g = self.geometry()
            pm = scr.grabWindow(0, g.x(), g.y(), g.width(), g.height())
            img = pm.toImage().convertToFormat(QImage.Format.Format_RGB888)
            w, h = img.width(), img.height()
            raw = bytes(img.constBits())[: img.bytesPerLine() * h]
            pil = Image.frombuffer("RGB", (w, h), raw, "raw", "RGB", img.bytesPerLine(), 1)
            small = pil.resize((max(1, w // 6), max(1, h // 6)), Image.BILINEAR).filter(ImageFilter.GaussianBlur(4))
            small = ImageEnhance.Brightness(ImageEnhance.Color(small).enhance(1.7)).enhance(0.92)
            data = small.tobytes()
            q = QImage(data, small.width, small.height, small.width * 3, QImage.Format.Format_RGB888)
            return q.copy()
        except Exception as e:  # noqa: BLE001
            log.info("glass: %s", e)
            return None

    def _topmost(self) -> None:
        """Always on top, and never takes the keyboard by a click (only when you open it to type)."""
        import ctypes
        u = ctypes.windll.user32
        hwnd = int(self.winId())
        get = getattr(u, "GetWindowLongPtrW", u.GetWindowLongW)
        set_ = getattr(u, "SetWindowLongPtrW", u.SetWindowLongW)
        get.restype = ctypes.c_ssize_t
        ex = get(hwnd, -20)
        set_(hwnd, -20, ctypes.c_ssize_t(ex | 0x08000000 | 0x80))                   # WS_EX_NOACTIVATE | TOOLWINDOW
        u.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x1 | 0x2 | 0x10)                     # HWND_TOPMOST, no move/size/activate
        if not getattr(self, "_excluded", False):
            # Kept out of screenshots, so the vision model sees your screen, not DeskMat's capsule on top of it.
            self._excluded = bool(u.SetWindowDisplayAffinity(hwnd, 0x11))           # WDA_EXCLUDEFROMCAPTURE

    def _show(self, state: str, content: QWidget | None, width: float, height: float | None = None,
              focus: bool = False) -> None:
        if getattr(self, "_fade", None) and self.isVisible():        # closing, and asked again: come back
            self._fade.stop()
            self.setWindowOpacity(1.0)
        self._appear()
        self._life.stop()
        self._follow_off()
        self.state = state
        if state in ("think", "scan"):
            self._rim_timer.start()
        else:
            self._rim_timer.stop()
        old = self.content
        if old is not None:
            old.hide()
            old.deleteLater()
        self.content = content
        if height is None and content is not None:
            content.setFixedWidth(int(width))
            lay = content.layout()
            height = lay.totalHeightForWidth(int(width)) if lay and lay.hasHeightForWidth() else content.sizeHint().height()
            content.setMinimumWidth(0)
            content.setMaximumWidth(16777215)
        height = max(40, min(H - 60, int(height or 48)))
        target = self._target(state, width, height)
        if content is not None:
            content.setParent(self)
            content.setGeometry(self.cap.toAlignedRect())
            eff = QGraphicsOpacityEffect(content)
            eff.setOpacity(0.0)
            content.setGraphicsEffect(eff)
            content.show()
            fade = QVariantAnimation(content, startValue=0.0, endValue=1.0, duration=240)
            fade.valueChanged.connect(lambda v, e=eff: e.setOpacity(float(v)))
            fade.finished.connect(lambda c=content: c.setGraphicsEffect(None) if c is self.content else None)
            QTimer.singleShot(90, fade.start)
        self._morph(target, RADII.get(state, 24), spring=True)
        self.update()
        if focus:
            self._take_focus()

    # ---- listening for a follow-up, on top of the answer ----
    def _follow_on(self) -> None:
        self._follow_off()
        if self.state not in ("reply", "ask") or not self.isVisible():
            self.listen_face("Listening\u2026")                 # the answer had already gone: a small listening pill
            self._following_alone = True
            return
        self._following_alone = False
        self._life.stop()
        badge = QWidget(self)
        row = QHBoxLayout(badge)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(7)
        keys = Keys("level", small=True)
        row.addWidget(keys)
        row.addWidget(label("Listening", 11.5, "rgba(255,255,255,0.55)"))
        badge.adjustSize()
        badge.move(int(self.cap.right() - badge.width() - 20), int(self.cap.top() + 15))
        badge.show()
        badge.raise_()
        self._follow = (badge, keys)

    def _follow_off(self, closing: bool = False) -> None:
        f = getattr(self, "_follow", None)
        if f:
            f[0].hide()
            f[0].deleteLater()
            self._follow = None
            if closing and self.state == "reply" and not getattr(self, "_stay", False):
                self._life.start(2500)

    def close_island(self) -> None:
        self._follow_off()
        self._life.stop()
        self._rim_timer.stop()
        nxt = self._soonest()
        if nxt and self.state != "timer":
            self.timer_face(nxt["label"], max(1, int(nxt["ends"] - time.time())))
            return
        self.state = "closed"
        self._release()
        if self.content:
            self.content.hide()
            self.content.deleteLater()
            self.content = None
        self._morph(QRectF(W / 2 - 60, TOP, 120, 36), 18, spring=False)
        fade = QVariantAnimation(self, startValue=self.windowOpacity(), endValue=0.0, duration=200)
        fade.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))
        fade.finished.connect(lambda: self.hide() if self.state == "closed" else None)
        fade.start()
        self._fade = fade

    # ---- the keyboard: only while you type ----
    def _take_focus(self) -> None:
        if sys.platform == "win32":
            import ctypes
            u, k = ctypes.windll.user32, ctypes.windll.kernel32
            me_hwnd = int(self.winId())
            fg = u.GetForegroundWindow()
            if fg and fg != me_hwnd:
                self.prev_hwnd = fg
            other = u.GetWindowThreadProcessId(fg, None) if fg else 0
            me = k.GetCurrentThreadId()
            if other and other != me:
                u.AttachThreadInput(other, me, True)
            u.BringWindowToTop(me_hwnd)
            u.SetForegroundWindow(me_hwnd)
            if other and other != me:
                u.AttachThreadInput(other, me, False)
        self.activateWindow()
        QTimer.singleShot(40, lambda: self.input.setFocus() if getattr(self, "input", None) else None)

    def _release(self) -> None:
        if sys.platform == "win32" and self.prev_hwnd:
            import ctypes
            ctypes.windll.user32.SetForegroundWindow(self.prev_hwnd)
        self.prev_hwnd = 0

    def changeEvent(self, e):
        if e.type() == QEvent.Type.ActivationChange and not self.isActiveWindow() and self.state == "type":
            QTimer.singleShot(60, lambda: self.close_island() if self.state == "type" and not self.isActiveWindow() else None)
        super().changeEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape and self.state not in ("closed", "timer"):
            self.close_island()
            return
        super().keyPressEvent(e)

    def enterEvent(self, e):
        self._hover = True
        if self._life.isActive():
            self._life_left = self._life.remainingTime()
            self._life.stop()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False
        if self.state == "reply" and getattr(self, "_life_left", 0) and not getattr(self, "_stay", False):
            self._life.start(max(1500, self._life_left))
        super().leaveEvent(e)

    # ---- the faces --------------------------------------------------------------------------------------------
    def type_face(self) -> None:
        box = QWidget()
        col = QVBoxLayout(box)
        col.setContentsMargins(20, 12, 12, 14)
        col.setSpacing(11)
        row = QHBoxLayout()
        row.setSpacing(13)
        row.addWidget(Keys("still", small=True))
        self.input = QLineEdit()
        self.input.setPlaceholderText("Ask DeskMat\u2026")
        self.input.setFont(font(19.5, display=True))
        self.input.setMaxLength(500)
        self.input.setFixedHeight(44)
        self.input.setStyleSheet("QLineEdit { background: transparent; border: 0; color: #fff; "
                                 "selection-background-color: rgba(10,132,255,0.55); }")
        pal = self.input.palette()
        pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(255, 255, 255, 110))
        pal.setColor(QPalette.ColorRole.Text, QColor("#ffffff"))
        self.input.setPalette(pal)
        self.input.returnPressed.connect(self._submit)
        row.addWidget(self.input, 1)
        if self.ctx and self.ctx.get("app"):
            chip = QLabel(f"<b>{escape(self.ctx['app'])}</b>&nbsp; <span style='color:rgba(255,255,255,0.62)'>"
                          f"{escape((self.ctx.get('title') or '')[:28])}</span>")
            chip.setFont(font(12.5))
            chip.setFixedHeight(28)
            chip.setStyleSheet("QLabel { color: #fff; background: rgba(255,255,255,0.08); border: 1px solid "
                               "rgba(255,255,255,0.10); border-radius: 14px; padding: 0 11px; }")
            row.addWidget(chip)
        mic = Mic()
        mic.clicked.connect(self._mic)
        row.addWidget(mic)
        col.addLayout(row)
        if self.sugs:
            srow = QHBoxLayout()
            srow.setSpacing(8)
            for s in self.sugs[:6]:
                b = button(s, "glass", 30, 13)
                b.setStyleSheet(b.styleSheet().replace("font-weight: 600", "font-weight: 500").replace(
                    "color: #fff", "color: rgba(255,255,255,0.78)"))
                b.clicked.connect(lambda _=False, t=s: self._send(t))
                srow.addWidget(b)
            srow.addStretch(1)
            col.addLayout(srow)
        self._show("type", box, SIZES["type"], focus=True)

    def listen_face(self, text: str = "") -> None:
        self.wave = Wave()
        box = ListenBox(self.wave, lambda: self.link.post("/api/island/stop"))      # click: done talking, send it
        row = QHBoxLayout(box)
        row.setContentsMargins(22, 13, 22, 41)
        row.setSpacing(14)
        self.keys = Keys("level")
        row.addWidget(self.keys, 0, Qt.AlignmentFlag.AlignTop)
        self.words = label(text or "Listening\u2026", 15.5, "#fff" if text else "rgba(255,255,255,0.72)",
                           QFont.Weight.Medium, display=True)
        self.words.setMinimumWidth(10)
        self.words.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.words, 1, Qt.AlignmentFlag.AlignTop)
        row.addWidget(label("release to send" if self.holding else "click when done", 12, "rgba(255,255,255,0.45)"),
                      0, Qt.AlignmentFlag.AlignTop)
        self._show("listen", box, SIZES["listen"], HEIGHTS["listen"])

    def line_face(self, state: str, text: str, hint: str = "") -> None:
        if self.state in ("think", "scan") and getattr(self, "_line", None) is not None and self.content is not None:
            # Already working: only the words change, and the capsule eases to the new width if it needs to.
            # (Rebuilding it for every step made it jump several times a second.)
            sh, hl = self._line
            sh.text = text
            if hint and hl.text() != hint:
                hl.setText(hint)
            self.state = state
            hint_w = QFontMetricsF(hl.font()).horizontalAdvance(hl.text()) + 14 if hl.text() else 0
            width = max(300, min(560, 18 + 30 + 14 + sh.natural() + hint_w + 20 + 8))
            if width > self.cap.width() + 2:             # it only grows while working: no back-and-forth
                self._morph(self._target(state, width, self.cap.height()), RADII.get(state, 24), spring=False)
            sh.update()
            return
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(18, 0, 20, 0)
        row.setSpacing(14)
        row.addWidget(Keys("press"))
        sh = Shimmer(text)
        row.addWidget(sh, 1)
        hl = label(hint, 12, "rgba(255,255,255,0.45)")
        row.addWidget(hl)
        hint_w = QFontMetricsF(hl.font()).horizontalAdvance(hint) + 14 if hint else 0
        width = max(300, min(560, 18 + 30 + 14 + sh.natural() + hint_w + 20 + 8))
        self._show(state, box, width, HEIGHTS["think"])
        self._line = (sh, hl)

    def reply_face(self, out: dict, heard: str = "") -> None:
        if out.get("confirm"):
            return self.ask_face(out["confirm"])
        acts = out.get("acts") or []
        say = out.get("say") or ("Done." if out.get("ok") else "That didn\u2019t work.")
        if len(acts) >= 3 and all(a.get("ok") is not False for a in acts) and not out.get("card") and len(say) > 50:
            say = "All done."
        box = QWidget()
        col = QVBoxLayout(box)
        col.setContentsMargins(20, 17, 20, 16)
        col.setSpacing(12)
        if heard:
            hrow = QHBoxLayout()
            hrow.setSpacing(10)
            hrow.addWidget(Keys("still", small=True))
            h = label(heard, 12.5, "rgba(255,255,255,0.48)")
            h.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            hrow.addWidget(h, 1)
            col.addLayout(hrow)
        col.addWidget(label(say, 18, "#fff", QFont.Weight.DemiBold, display=True, wrap=True))
        if acts:
            panel = Panel()
            pl = QVBoxLayout(panel)
            pl.setContentsMargins(10, 2, 14, 2)
            pl.setSpacing(0)
            for i, a in enumerate(acts[:6]):
                if i:
                    line = QFrame()
                    line.setFixedHeight(1)
                    line.setStyleSheet("background: rgba(255,255,255,0.07);")
                    pl.addWidget(line)
                r = QHBoxLayout()
                r.setContentsMargins(0, 7, 0, 7)
                r.setSpacing(12)
                r.addWidget(Chip(a.get("icon") or "spark"))
                t = label(a.get("text", ""), 14, "#fff")
                t.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                r.addWidget(t, 1)
                if a.get("level") is not None:
                    r.addWidget(Level(float(a["level"])))
                ok = a.get("ok") is not False
                mark = QLabel()
                mark.setPixmap(icon("check" if ok else "cross", "#30D158" if ok else "#FF453A", 18))
                mark.setStyleSheet("background: transparent;")
                r.addWidget(mark)
                pl.addLayout(r)
            col.addWidget(panel)
        card = out.get("card")
        if card:
            panel = Panel()
            pl = QVBoxLayout(panel)
            pl.setContentsMargins(16, 12, 10, 12)
            if card.get("title"):
                pl.addWidget(label(card["title"], 12, "rgba(255,255,255,0.48)", QFont.Weight.DemiBold))
            body = QLabel(escape(card.get("body", "")).replace("\n", "<br>"))
            body.setFont(font(14))
            body.setWordWrap(True)
            body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            body.setStyleSheet("color: rgba(255,255,255,0.88); background: transparent;")
            if len(card.get("body", "")) > 380:
                sa = QScrollArea()
                sa.setWidget(body)
                sa.setWidgetResizable(True)
                sa.setFixedHeight(210)
                sa.setFrameShape(QFrame.Shape.NoFrame)
                sa.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; } "
                                 "QScrollBar:vertical { width: 8px; background: transparent; } "
                                 "QScrollBar::handle:vertical { background: rgba(255,255,255,0.22); border-radius: 4px; }"
                                 " QScrollBar::add-line, QScrollBar::sub-line { height: 0; }")
                pl.addWidget(sa)
            else:
                pl.addWidget(body)
            col.addWidget(panel)
        by = out.get("by")
        if by or out.get("copy") or card:
            foot = QHBoxLayout()
            foot.setSpacing(8)
            if by == "ai":
                spark = QLabel()
                spark.setPixmap(icon("spark", "#86868c", 12))
                spark.setStyleSheet("background: transparent;")
                foot.addWidget(spark)
                foot.addWidget(label("Answered by the AI", 12, "rgba(255,255,255,0.45)"))
            elif by:
                foot.addWidget(label(str(by).title(), 12, "rgba(255,255,255,0.45)"))
            foot.addStretch(1)
            if out.get("copy") or card:
                cp = button("Copy")
                cp.clicked.connect(lambda: (QGuiApplication.clipboard().setText((card or {}).get("body") or say),
                                            cp.setText("Copied")))
                foot.addWidget(cp)
            done = button("Done")
            done.clicked.connect(self.close_island)
            foot.addWidget(done)
            col.addLayout(foot)
        self._stay = bool(out.get("stay"))
        self._show("reply", box, SIZES["reply"])
        if not self._stay:
            self._life.start(12000 if card else 6000)
        if out.get("timer"):
            t = out["timer"]
            self.timers[t["id"]] = {"label": t.get("label", "Timer"), "ends": t["ends"]}

    def ask_face(self, confirm: dict) -> None:
        self.token = confirm.get("token")
        t = confirm.get("text") or "Are you sure?"
        low = t.lower()
        calm = low.startswith(("send", "click", "close"))
        word = ("Restart" if "restart" in low else "Shut down" if "shut" in low else "Sleep" if "sleep" in low
                else "Send" if low.startswith("send") else "Click" if low.startswith("click") else
                "Close" if low.startswith("close") else "Yes")
        detail = ("Unsaved work in open apps may be lost." if ("shut" in low or "restart" in low) else
                  "DeskMat asks before anything that sends, buys, deletes or posts." if low.startswith(("send", "click"))
                  else "Apps may ask to save first." if low.startswith("close") else "")
        glyph = ("lock" if "sleep" in low else "kbd" if low.startswith("send") else "cursor" if low.startswith("click")
                 else "window" if low.startswith("close") else "power")
        box = QWidget()
        col = QVBoxLayout(box)
        col.setContentsMargins(20, 18, 18, 16)
        col.setSpacing(15)
        q = QHBoxLayout()
        q.setSpacing(14)
        q.addWidget(Chip(glyph, "#0A84FF" if calm else "#FF453A", 42, 20))
        words = QVBoxLayout()
        words.setSpacing(2)
        words.addWidget(label(t, 17, "#fff", QFont.Weight.DemiBold, display=True, wrap=True))
        if detail:
            words.addWidget(label(detail, 13, "rgba(255,255,255,0.68)", wrap=True))
        q.addLayout(words, 1)
        col.addLayout(q)
        row = QHBoxLayout()
        row.setSpacing(8)
        no = button("Cancel", "glass", 40, 14)
        yes = button(word, "accent" if calm else "danger", 40, 14)
        no.clicked.connect(lambda: self._answer(False))
        yes.clicked.connect(lambda: self._answer(True))
        row.addWidget(no, 1)
        row.addWidget(yes, 1)
        col.addLayout(row)
        self._show("ask", box, SIZES["ask"])

    def timer_face(self, lab: str, seconds: int) -> None:
        box = TimerView(lab, seconds)
        box.clicked = lambda: self.reply_face({"say": f"{lab}: {box.left // 60} min {box.left % 60} s left.",
                                               "acts": [{"icon": "timer", "text": "Say \u201Ccancel the timer\u201D to stop it",
                                                         "ok": True}]})
        self._show("timer", box, SIZES["timer"], HEIGHTS["timer"])

    def _soonest(self) -> dict | None:
        now = time.time()
        live = [t for t in self.timers.values() if t["ends"] > now]
        return min(live, key=lambda t: t["ends"]) if live else None

    # ---- what you do here ----
    def _submit(self) -> None:
        text = self.input.text().strip()
        if text:
            self._send(text)

    def _send(self, text: str) -> None:
        self.heard = text
        self.line_face("think", "Working on it")
        self._release()
        self.link.post("/api/island/ask", {"text": text})

    def _mic(self) -> None:
        self._release()
        self.link.post("/api/island/mic")

    def _answer(self, yes: bool) -> None:
        self.line_face("think", "Working on it" if yes else "Cancelling")
        self.link.post("/api/island/confirm", {"token": self.token, "yes": yes})

    def _chime(self, up: bool) -> None:
        if not self.sounds or sys.platform != "win32" or not self._chimes:
            return
        try:
            import winsound
            winsound.PlaySound(self._chimes[0 if up else 1], winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception:  # noqa: BLE001
            pass

    # ---- DeskMat's events ----
    def on_event(self, e: dict) -> None:
        t = e.get("t")
        if t not in ("level", "partial", "ping"):
            log.info("event %s", t)
        try:
            if t == "type":
                self.ctx, self.sugs = e.get("ctx"), e.get("sugs") or []
                if self.state == "type":
                    self.close_island()
                else:
                    self.type_face()
            elif t == "listen":
                self._following_alone = False
                if e.get("sound", True):
                    self._chime(True)
                self.holding = bool(e.get("hold"))
                self.listen_face()
            elif t == "level" and self.state == "listen":
                self.keys.level = float(e.get("v", 0))
                self.wave.level(float(e.get("v", 0)))
            elif t == "level" and getattr(self, "_follow", None):
                self._follow[1].level = float(e.get("v", 0))
            elif t == "follow":
                self._follow_on()
            elif t == "follow_end":
                if getattr(self, "_following_alone", False) and self.state == "listen":
                    self._following_alone = False
                    self.close_island()
                else:
                    self._follow_off(closing=True)
            elif t == "partial" and self.state == "listen":
                text = e.get("text", "")
                if len(text) > 52:
                    text = "\u2026" + text[-50:].split(" ", 1)[-1]
                self.words.setText(text)
                self.words.setStyleSheet("color: #fff; background: transparent;")
            elif t == "think":
                if self.state == "listen":
                    self._chime(False)
                self.line_face("think", "Working on it")
            elif t == "heard":
                self.heard = e.get("text", "")
                if self.state != "think":
                    self.line_face("think", "Working on it")
            elif t == "scan":
                self.line_face("scan", "Reading your screen", (self.ctx or {}).get("app", ""))
            elif t == "step":
                if self.state not in ("listen", "type"):
                    self.line_face("think", e.get("text") or "Working on it", "Esc Esc stops")
            elif t == "reply":
                if self.state == "listen":
                    self._chime(False)
                self.reply_face(e.get("out") or {}, e.get("heard") or self.heard)
                self.heard = ""
            elif t == "timer":
                self.timers[e["id"]] = {"label": e.get("label", "Timer"), "ends": e["ends"]}
                if self.state == "closed":
                    self.timer_face(e.get("label", "Timer"), int(e.get("left") or e.get("seconds") or 60))
            elif t == "timer_cancel":
                self.timers.pop(e.get("id"), None)
                if self.state == "timer":
                    self.state = "closing"
                    self.close_island()
            elif t == "timer_done":
                self.timers.pop(e.get("id"), None)
                self._chime(True)
                QTimer.singleShot(400, lambda: self._chime(True))
                self.reply_face({"say": "\u23F0 " + ("Time\u2019s up." if e.get("label") == "Timer" else e.get("label", "")),
                                 "acts": [{"icon": "timer", "text": "Timer done", "ok": True}], "stay": True})
            elif t == "close":
                self.close_island()
        except Exception:  # noqa: BLE001
            log.exception("event %s", t)


class ListenBox(QWidget):
    """The listening face: your words on top, the wave along the bottom; a click sends what you said."""

    def __init__(self, wave: Wave, on_click):
        super().__init__()
        self.wave, self.on_click = wave, on_click
        wave.setParent(self)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def resizeEvent(self, e):
        self.wave.setGeometry(0, self.height() - 46, self.width(), 46)
        self.wave.lower()
        super().resizeEvent(e)

    def mousePressEvent(self, e):
        self.on_click()


class TimerView(QWidget):
    def __init__(self, lab: str, seconds: int):
        super().__init__()
        self.lab, self.total, self.left = lab, max(1, seconds), max(1, seconds)
        self.clicked = lambda: None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        QTimer(self, interval=1000, timeout=self._tick).start()

    def _tick(self):
        self.left = max(0, self.left - 1)
        self.update()

    def mousePressEvent(self, e):
        self.clicked()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(9, (self.height() - 24) / 2, 24, 24)
        p.setPen(QPen(QColor(255, 214, 10, 56), 3))
        p.drawEllipse(r)
        pen = QPen(QColor("#FFD60A"), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(r, 90 * 16, int(-360 * 16 * self.left / self.total))
        h, m, s = self.left // 3600, self.left % 3600 // 60, self.left % 60
        clock = f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
        p.setFont(font(16, QFont.Weight.DemiBold))
        p.setPen(QColor("#FFD60A"))
        p.drawText(QRectF(0, 0, self.width() - 14, self.height()), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, clock)
        p.setFont(font(13))
        p.setPen(QColor(255, 255, 255, 170))
        fm = QFontMetricsF(p.font())
        p.drawText(QRectF(42, 0, self.width() - 42 - 80, self.height()), Qt.AlignmentFlag.AlignVCenter,
                   fm.elidedText(self.lab, Qt.TextElideMode.ElideRight, self.width() - 122))


def _chimes() -> tuple[str, str] | None:
    """Two soft chimes (up: starts listening; down: stops), made once as small WAV files."""
    try:
        folder = Path(tempfile.gettempdir()) / "deskmat-chimes"
        folder.mkdir(exist_ok=True)
        out = []
        for name, notes in (("up", (660, 990)), ("down", (880, 587))):
            path = folder / f"{name}.wav"
            if not path.is_file():
                rate, frames = 44100, []
                total = int(rate * 0.34)
                for i in range(total):
                    t = i / rate
                    v = 0.0
                    for k, f in enumerate(notes):
                        start = k * 0.07
                        if t >= start:
                            tt = t - start
                            env = min(1.0, tt / 0.015) * math.exp(-tt / 0.07)
                            v += math.sin(2 * math.pi * f * tt) * env * 0.16
                    frames.append(struct.pack("<h", int(max(-1, min(1, v)) * 32767)))
                data = b"".join(frames)
                with open(path, "wb") as fh:
                    fh.write(b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " +
                             struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" +
                             struct.pack("<I", len(data)) + data)
            out.append(str(path))
        return out[0], out[1]
    except OSError:
        return None


def run(url: str) -> None:
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    link = Link(url)
    island = Island(link)
    log.info("Island window starting (native)")
    # Show once off-screen so the window exists (its handle goes to DeskMat), then hide until it's needed.
    island.setWindowOpacity(0.0)
    island.show()
    hwnd = int(island.winId())
    island.hide()
    hello = link.post("/api/island/hello", {"hwnd": hwnd}, wait=True) or {}
    island.sounds = hello.get("sounds", True) is not False
    log.info("Island window handle %s", hwnd)
    link.listen()
    app.exec()


__all__ = ["run", "Island", "Link"]
