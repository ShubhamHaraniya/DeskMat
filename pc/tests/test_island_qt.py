"""The native island builds every face without errors (offscreen; skipped where Qt isn't installed)."""
import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_every_face_builds_and_sizes_itself():
    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QApplication

    from deskmat.island import qt as Q
    app = QApplication.instance() or QApplication([])

    class FakeLink(Q.Link):
        sent = []

        def post(self, path, body=None, wait=False):
            self.sent.append((path, body))
            return {}

    link = FakeLink("http://127.0.0.1:1/island.html#key=k")
    isl = Q.Island(link)
    isl._capture = lambda: None

    def settle():
        loop = QEventLoop()
        QTimer.singleShot(600, loop.quit)
        loop.exec()

    isl.on_event({"t": "type", "ctx": {"app": "Chrome", "title": "YouTube"}, "sugs": ["Pause this"]})
    settle()
    assert isl.state == "type" and isl.cap.width() == 640
    isl.input.setText("volume 30")
    isl._submit()
    assert link.sent[-1] == ("/api/island/ask", {"text": "volume 30"}) and isl.state == "think"
    isl.on_event({"t": "listen", "hold": True})
    isl.on_event({"t": "level", "v": 0.7})
    isl.on_event({"t": "partial", "text": "take me to the tab where chatgpt is open please right now thanks"})
    settle()
    assert isl.state == "listen" and isl.words.text().startswith("\u2026")
    isl.on_event({"t": "step", "text": "Clicking Subscribe"})
    isl.on_event({"t": "reply", "heard": "close all the folders", "out": {
        "ok": True, "say": "Closed 3 folder windows.", "acts": [{"icon": "window", "text": "Resume", "ok": True},
                                                                {"icon": "volume", "text": "Volume", "level": 30, "ok": True}],
        "card": {"title": "Steps", "body": "1. a\n2. b"}, "by": "ai"}})
    settle()
    assert isl.state == "reply" and isl.cap.height() > 150
    isl.on_event({"t": "reply", "out": {"ok": True, "say": "Send?", "confirm": {"token": "x", "text": "Send \u201Cok\u201D?"}}})
    settle()
    assert isl.state == "ask"
    isl._answer(True)
    assert link.sent[-1] == ("/api/island/confirm", {"token": "x", "yes": True})
    isl.on_event({"t": "timer", "id": "t1", "label": "Tea", "ends": 9e12, "left": 300})
    isl.close_island()
    settle()
    assert isl.state == "timer"                  # a timer still running: the island shows it instead of hiding
    isl.on_event({"t": "timer_cancel", "id": "t1"})
    settle()
    assert isl.state == "closed"
    app.processEvents()
