"""Spoken answers, with Windows' own voices (SAPI: offline, free, already installed).

speak() cuts off whatever is being said and says the new text; stop() goes quiet (when you start talking again).
"""
from __future__ import annotations

import logging
import queue
import re
import threading

log = logging.getLogger(__name__)
SVSF_ASYNC, SVSF_PURGE = 1, 2


class Speaker:
    def __init__(self, rate: int = 1):
        self.rate = rate
        self._q: queue.Queue = queue.Queue()
        self._thread: threading.Thread | None = None
        self.error: str | None = None
        self.talking = threading.Event()          # set while something is being said

    def _run(self) -> None:
        import comtypes
        import comtypes.client
        comtypes.CoInitialize()
        try:
            voice = comtypes.client.CreateObject("SAPI.SpVoice")
            voice.Rate = self.rate
            # a natural voice if there is one ("Microsoft Aria/Zira/David"), English first
            try:
                tokens = voice.GetVoices()
                names = [tokens.Item(i).GetDescription() for i in range(tokens.Count)]
                for want in ("Aria", "Jenny", "Zira", "Heera", "David"):
                    for i, n in enumerate(names):
                        if want in n:
                            voice.Voice = tokens.Item(i)
                            raise StopIteration
            except StopIteration:
                pass
        except Exception as e:  # noqa: BLE001
            self.error = str(e)
            log.warning("Spoken answers aren't available: %s", e)
            self.talking.clear()
            return
        while True:
            text = self._q.get()
            if text is None:
                return
            try:
                voice.Speak(text, SVSF_ASYNC | SVSF_PURGE)
                if text:
                    self.talking.set()
                    # until it's said (or something new comes): so listening for a follow-up waits for quiet
                    while self._q.empty() and not voice.WaitUntilDone(60):
                        pass
            except Exception as e:  # noqa: BLE001
                log.info("speak: %s", e)
            finally:
                if self._q.empty():
                    self.talking.clear()

    def _ensure(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run, name="speech", daemon=True)
            self._thread.start()

    def speak(self, text: str) -> None:
        text = clean(text)
        if not text:
            return
        self.talking.set()                        # from now: a follow-up must not listen to this
        self._ensure()
        self._q.put(text)

    def stop(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            self._q.put("")               # an empty purge-before-speak: silence

    def wait_quiet(self, timeout: float = 20.0) -> None:
        """Returns once nothing is being said (at most `timeout` seconds)."""
        import time
        end = time.monotonic() + timeout
        time.sleep(0.15)                          # what was just queued has started
        while self.talking.is_set() and time.monotonic() < end:
            time.sleep(0.05)

    def close(self) -> None:
        self._q.put(None)


def clean(text: str) -> str:
    """What's worth saying out loud: no emoji, symbols or long lists."""
    t = re.sub(r"[\u2600-\u27BF\U0001F000-\U0001FFFF\u2022\u00B7*_#`]", " ", text or "")
    t = re.sub(r"https?://\S+", "a link", t)
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) > 260:                       # read the start of long answers; the rest is on screen
        cut = t[:260].rsplit(". ", 1)[0]
        t = cut + "." if len(cut) > 60 else t[:260]
    return t
