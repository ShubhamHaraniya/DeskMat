"""The island: DeskMat's Ctrl+Space overlay on the PC, and everything voice.

    tap Ctrl+Space   the island opens to type in
    hold Ctrl+Space  talk; the words appear as you speak; let go to send
    the mic button   talk until you stop
    "Hey DeskMat"    when switched on, always listening for the phrase

The island itself is a small see-through window in a process of its own (`deskmat --island URL`, see window.py),
showing island.html from the companion server. This controller runs in DeskMat: it owns the shortcut, the
microphone and the assistant, and streams what the island should show as events.
"""
from __future__ import annotations

import asyncio
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)

HOLD_AFTER = 0.28            # seconds the shortcut must stay down to mean "talk" rather than "type"
FOLLOW_WAIT = 6.0            # after a spoken answer: seconds it listens for the next request (no "Hey DeskMat")
YES = __import__("re").compile(r"^\W*(?:yes|yeah|yep|yup|sure|ok(?:ay)?|do it|go ahead|confirm|send it|please do)\b", 2)
NO = __import__("re").compile(r"^\W*(?:no|nope|don'?t|cancel|stop|never ?mind|not now)\b", 2)
BROWSERS = ("Chrome", "Edge", "Firefox", "Brave", "Opera")


class IslandController:
    def __init__(self, app):
        from ..assistant.extras import History, Routines
        from ..assistant.settings import Settings, make_ai, make_brain, make_eyes
        self.app = app
        self.store = Path(app.paths.root)
        self.settings = Settings(self.store)
        self.assistant = app.server.assistant
        a = self.assistant
        a.ai = make_ai(self.settings)
        a.eyes = make_eyes(self.settings)
        a.brain = make_brain(self.settings)
        a.history = History(self.store / "assistant-history.jsonl")
        a.routines = Routines(self.store / "routines.json")
        a.events = self.push
        a.add_tile = self._add_tile
        a.context = self.context
        a.screen = self._read_screen if sys.platform == "win32" else None
        a.agent, a.vision = self.settings.data["agent"], self.settings.data["vision"]
        self.speaker = None
        self.glow = None
        if sys.platform == "win32":
            from ..platform.windows.desk import Desk
            from ..platform.windows.speech import Speaker
            from ..platform.windows.glow import Glow
            a.desk = Desk(lambda: self.island_hwnd)
            self.speaker = Speaker()
            self.glow = Glow()
        self._esc_at = 0.0
        self.loop: asyncio.AbstractEventLoop | None = None
        self.queues: set[asyncio.Queue] = set()
        self.ctx: dict | None = None             # the app in front when the island opened
        self.island_hwnd: int | None = None       # the island's own window (never "the app in front")
        self.voice = None
        self.hook = None
        self.proc: subprocess.Popen | None = None
        self._web = False                         # the native (Qt) island crashed: use the web one
        self._down_at = 0.0
        self._holding = False
        self._rec = None
        self._busy = threading.Lock()
        self._stopping = False
        self._working = 0                         # requests being worked on now
        self._turn = 0                            # bumps on every new request, key press or wake: old follow-ups end
        self._pending = None                      # the token of a "Send it?" question waiting for a yes or no

    # ---- start / stop -------------------------------------------------------------------------------
    def _warm(self) -> None:
        """Loads the planning model now (the first load can take a minute), so the first request is quick."""
        brain = self.assistant.brain
        local = getattr(brain, "local", None) if brain else None
        if local is not None and self.loop is not None and len(brain.models) == 1:
            self.loop.call_soon_threadsafe(lambda: self.loop.create_task(local.warm_up()))

    def _prefetch(self, hwnd: int | None = None) -> None:
        """Looked up while you talk or type, so the answer doesn't wait for them: the windows and tabs, and for the
        window in front its controls (also speech hints) and a screenshot for a screen task."""
        desk = self.assistant.desk
        if desk is not None and self.loop is not None:
            self.loop.call_soon_threadsafe(desk.prefetch, hwnd or (self.ctx or {}).get("hwnd"))

    def _hints(self) -> str:
        """Names worth hearing right now, for speech recognition: open tabs and windows, buttons, routines."""
        import re
        names: list[str] = []
        desk = self.assistant.desk
        # first the names in the window in front (its buttons, chats, tabs): what's on screen is what gets said,
        # often in English inside a Hindi or Gujarati sentence, and with an Indian accent
        if desk is not None and hasattr(desk, "labels"):
            names += labels_for_hints(desk.labels((self.ctx or {}).get("hwnd")), limit=15)
        try:                                            # your own DeskMat buttons and routines, before the rest
            names += [t.get("label", "") for t in self.assistant.tools.buttons()
                      if t.get("label") and t.get("label") not in names][:20]
        except Exception:  # noqa: BLE001
            pass
        names += [r["name"] for r in self.assistant.routines.list() if r["name"] not in names]
        from ..assistant.names import hint_names
        names += [n for n in hint_names(20) if n not in names]   # Meesho, Flipkart, Swiggy... said every day
        for p in (desk._places[1] if desk is not None else []):              # noqa: SLF001 - the cached list
            n = re.split(r"\s+[-\u2013|]\s+", p.get("name", ""))[0].strip()
            for part in (n, p.get("app", "")):
                # short names in Latin letters only: a long title in Hindi, as a hint, pulled English requests
                # towards Hindi and towards words that weren't said
                if part and len(part) < 32 and len(part.split()) <= 4 and re.fullmatch(r"[\w .&'+-]+", part, re.A) \
                        and part not in names:
                    names.append(part)
        seen: set[str] = set()
        names = [n for n in names if n and not (n.lower() in seen or seen.add(n.lower()))]
        return ", ".join(names)[:420]

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop
        self._warm()
        s = self.settings.data
        if sys.platform != "win32":
            return
        self._start_voice()
        if s["island"]:
            from .keyhook import KeyHook
            try:
                self.hook = KeyHook(s["hotkey"], self._key_down, self._key_up, self._escape)
                self.hook.start()
                log.info("Island ready: tap %s to type, hold it to talk", s["hotkey"].title())
            except Exception as e:  # noqa: BLE001
                log.warning("The island's shortcut isn't available: %s", e)
            self._spawn()

    def stop(self) -> None:
        self._stopping = True
        if self.hook:
            self.hook.stop()
        if self.voice:
            self.voice.close()
        if self.speaker:
            self.speaker.close()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def restart(self) -> None:
        """Settings changed (shortcut, voice, wake word): apply them."""
        from ..assistant.settings import make_ai, make_brain, make_eyes
        self.assistant.ai = make_ai(self.settings)
        self.assistant.eyes = make_eyes(self.settings)
        self.assistant.brain = make_brain(self.settings)
        self._warm()
        self.assistant.agent, self.assistant.vision = self.settings.data["agent"], self.settings.data["vision"]
        if sys.platform != "win32":
            return
        if self.hook:
            self.hook.stop()
            self.hook = None
        stt = None
        if self.voice:
            old = self.voice.stt
            from .. import voice as _v
            lang = self.settings.data.get("language", "en")
            if getattr(old, "name", "") == _v.model_for(self.settings.data["voice_model"], lang) \
                    and getattr(old, "languages", None) == _v.languages_for(lang) and getattr(old, "state", "") != "error":
                stt = old                         # same speech model: keep it loaded (no reload for a new name)
            self.voice.close()
            self.voice = None
        self._start_voice(stt)
        if self.settings.data["island"]:
            from .keyhook import KeyHook
            self.hook = KeyHook(self.settings.data["hotkey"], self._key_down, self._key_up, self._escape)
            self.hook.start()
            if not self.proc or self.proc.poll() is not None:
                self._spawn()
        elif self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def _start_voice(self, stt=None) -> None:
        from .. import voice
        ok, why = voice.available()
        if not ok:
            log.info("Voice is off: %s", why)
            return
        s = self.settings.data
        if stt is None:
            stt = voice.Whisper(s["voice_model"], self.store / "models", s.get("language", "en"))
        self.voice = voice.Voice(s["voice_model"], self.store / "models", s["mic"],
                                 on_level=self._level,
                                 on_partial=lambda text: self.push({"t": "partial", "text": text}), stt=stt)
        self.voice.stt.hints = self._hints
        self.voice.stt.vocab = voice.vocabulary(s.get("words", ""))
        if self.voice.stt.vocab:
            log.info("Voice: names it knows: %s", ", ".join(self.voice.stt.vocab))
        keep = self.store / "logs" / "voice" if s.get("keep_recordings") else None
        self.voice.keep = keep
        if keep:
            log.info("Voice: keeping recordings in %s", keep)
        self.voice.prepare()          # loads (and the first time downloads) the speech model in the background
        if s["wake_word"]:
            self.voice.wake = voice.WakeListener(self.voice, self._on_wake, s["mic"], on_stop=self._said_stop,
                                                 busy=self._is_busy, media=self._media_playing)
            self.voice.wake.keep = keep
            self.voice.wake.start()

    def _media_playing(self) -> bool:
        if sys.platform != "win32":
            return False
        try:
            from ..platform.windows.media import now_playing
            return bool((now_playing(False) or {}).get("playing"))
        except Exception:  # noqa: BLE001
            return False

    def _is_busy(self) -> bool:
        return bool(self._working or self.assistant.busy or (self.speaker and self.speaker.talking.is_set()))

    def _said_stop(self) -> bool:
        """"Stop" said without "Hey DeskMat" while it works or talks."""
        if self.speaker:
            self.speaker.stop()
        stopped = self.assistant.stop()
        self._turn += 1
        self.push({"t": "reply", "out": {"ok": True, "say": "Stopped.", "acts": []}, "quick": True})
        return stopped

    def _level(self, v: float) -> None:
        self.push({"t": "level", "v": round(v, 2)})
        if self.glow:
            self.glow.level(v)

    def _glow(self, on: bool) -> None:
        if not self.glow:
            return
        if on and self.settings.data["glow"]:
            self.glow.show()
        elif not on:
            self.glow.hide()

    def _spawn(self) -> None:
        """Starts the island's window process (and starts it again if it ever closes)."""
        url = f"http://127.0.0.1:{self.app.companion.port}/island.html#key={self.app.companion.key}"
        if getattr(sys, "frozen", False):
            cmd = [sys.executable, "--island", url]
            cwd = None
        else:
            exe = Path(sys.executable)
            quiet = exe.with_name("pythonw.exe")
            cmd = [str(quiet if quiet.is_file() else exe), "-m", "deskmat", "--island", url, "--data-dir", str(self.store)]
            cwd = str(Path(__file__).resolve().parents[2])
        env = dict(os.environ, DESKMAT_ISLAND_WEB="1") if self._web else None
        try:
            self.proc = subprocess.Popen(cmd, cwd=cwd, close_fds=True, env=env,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            log.warning("The island's window couldn't start: %s", e)
            return
        threading.Thread(target=self._watch, args=(self.proc,), name="island-watch", daemon=True).start()

    def _watch(self, proc: subprocess.Popen) -> None:
        started = time.monotonic()
        code = proc.wait()
        if self._stopping or proc is not self.proc:
            return
        log.warning("The island's window closed (code %s)", code)
        if time.monotonic() - started > 20:             # crashed after running a while: once more
            time.sleep(2)
            self._spawn()
        elif code != 0 and not self._web:
            # It died at once: Qt can't run here (a missing plugin, another program's DLLs). The web island
            # (pywebview) looks nearly the same and doesn't need Qt.
            log.warning("The native island didn't start; using the web island")
            self._web = True
            self._spawn()

    # ---- events to the island ---------------------------------------------------------------------
    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=400)
        self.queues.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.queues.discard(q)

    def push(self, event: dict) -> None:
        """From any thread."""
        if event.get("t") == "timer_done":
            self.app.notify(f"\u23F0 {event.get('label', 'Timer')} \u2014 time's up")
        if self.loop is None:
            return

        def put():
            for q in list(self.queues):
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                q.put_nowait(event)
        self.loop.call_soon_threadsafe(put)

    # ---- the app in front, and the screen ---------------------------------------------------------------
    def context(self) -> dict | None:
        if sys.platform != "win32":
            return None
        try:
            from ..platform.windows import screen
            return screen.context(self.island_hwnd)
        except Exception:  # noqa: BLE001
            return None

    async def _read_screen(self) -> dict:
        if not self.settings.data["screen_text"]:
            raise RuntimeError("reading the screen is switched off in DeskMat's Assistant settings")
        from ..platform.windows import screen
        ctx = self.ctx or self.context() or {}
        await asyncio.sleep(0.15)                       # the island hides from captures, but let it settle
        text = await asyncio.get_running_loop().run_in_executor(None, screen.read_text, ctx.get("hwnd"))
        return {"text": text, "app": ctx.get("app") or "your screen", "title": ctx.get("title", "")}

    def suggestions(self, ctx: dict | None) -> list[str]:
        app, title = (ctx or {}).get("app", ""), ((ctx or {}).get("title") or "").lower()
        if app in BROWSERS and any(w in title for w in ("youtube", "netflix", "hotstar", "prime video", "spotify")):
            out = ["Pause this", "Next", "Full screen", "Volume 30", "Summarise this"]
        elif app in BROWSERS:
            out = ["Summarise this", "New tab", "Close this tab", "Zoom in", "Volume 30"]
        elif app in ("Word", "Notepad", "VS Code", "Obsidian", "Notion", "Acrobat", "Outlook"):
            out = ["Summarise this", "Save", "Timer 25 minutes", "Volume 30"]
        else:
            out = ["Volume 30", "Summarise my screen", "Timer 5 minutes", "Open Downloads"]
        routines = [r["name"].title() for r in self.assistant.routines.list()][:2]
        return (routines + out)[:6]

    # ---- buttons by voice ---------------------------------------------------------------------------
    def _add_tile(self, tile: dict) -> str:
        from ..assistant.extras import place_tile
        cfg = self.app.config.get()
        page = place_tile(cfg, tile)
        self.app.config.save(cfg)
        asyncio.get_running_loop().create_task(self.app.server.broadcast_config())
        log.info("Assistant added the button %r to %s", tile.get("label"), page)
        return page

    # ---- the shortcut -----------------------------------------------------------------------------
    def _key_down(self) -> None:
        self._down_at = time.monotonic()
        self._turn += 1
        ctx = self.context()
        if ctx:                                   # None while the island itself has the keyboard: keep the last app
            self.ctx = ctx
        self._prefetch()
        if self.settings.data["hold_to_talk"]:
            threading.Timer(HOLD_AFTER, self._maybe_hold, args=(self._down_at,)).start()

    def _maybe_hold(self, stamp: float) -> None:
        if stamp != self._down_at or not self.hook or not self.hook._held:   # noqa: SLF001 - already let go: a tap
            return
        self._holding = True
        log.info("Island: shortcut held: listening (%s island window connected)", len(self.queues))
        self._start_listening(auto=False)

    def _key_up(self) -> None:
        if self._holding:
            self._holding = False
            rec, self._rec = self._rec, None
            threading.Thread(target=self._finish, args=(rec,), daemon=True).start()
            return
        if time.monotonic() - self._down_at < HOLD_AFTER + 0.05 or not self.settings.data["hold_to_talk"]:
            log.info("Island: shortcut tapped (%s island window connected)", len(self.queues))
            self.push({"t": "type", "ctx": _public(self.ctx), "sugs": self.suggestions(self.ctx)})

    def _escape(self) -> None:
        """Esc twice (within 0.6 s) stops whatever DeskMat is doing: a task, or talking."""
        now = time.monotonic()
        twice = now - self._esc_at < 0.6
        self._esc_at = 0.0 if twice else now
        if not twice:
            return
        if self.speaker:
            self.speaker.stop()
        if self.assistant.stop():
            log.info("Island: stopped by Esc Esc")
            self.push({"t": "reply", "out": {"ok": True, "say": "Stopped.", "acts": []}, "quick": True})

    def _speak(self, out: dict, source: str) -> None:
        mode = self.settings.data["speak"]
        if not self.speaker or out.get("hush") or mode == "off":
            if self.speaker and out.get("hush"):
                self.speaker.stop()
            return
        if mode == "always" or source in ("voice", "wake", "follow"):
            say = (out.get("confirm") or {}).get("text") or out.get("speak") or out.get("say") or ""
            self.speaker.speak(say)

    # ---- listening ----------------------------------------------------------------------------------
    def _voice_problem(self) -> str | None:
        if self.voice is None:
            from .. import voice
            return "Voice isn't available: " + (voice.available()[1] or "it's switched off")
        st = self.voice.status()
        if st["state"] == "loading":
            return "Voice is getting ready (the first time, it downloads the speech models, about 600 MB). Try again in a moment."
        if st["state"] == "error":
            return f"The speech model couldn't load: {st['error'][:160]}"
        return None

    def _start_listening(self, auto: bool, preroll: list | None = None, follow: bool = False) -> None:
        if self.speaker and not follow:
            self.speaker.stop()                  # you're talking: DeskMat goes quiet
        if not follow:
            self._turn += 1
        problem = self._voice_problem()
        if problem:
            if not follow:
                self.push({"t": "reply", "out": {"ok": False, "say": problem, "acts": []}})
            return
        try:
            self._rec = self.voice.start(auto=auto, preroll=preroll, wait=FOLLOW_WAIT if follow else 7.0)
        except Exception as e:  # noqa: BLE001 - no microphone, or it's in use
            if not follow:
                self.push({"t": "reply", "out": {"ok": False, "say": f"The microphone isn't available: {e}", "acts": []}})
            return
        rec = self._rec
        rec.follow = follow
        if follow:
            # the answer stays on screen; a small live mic on it shows it's listening for the next request
            self.push({"t": "follow"})
            threading.Thread(target=self._follow_speech, args=(rec,), daemon=True).start()
        else:
            self.push({"t": "listen", "sound": self.settings.data["sounds"], "hold": not auto})
            self._glow(True)
        if auto:
            threading.Thread(target=lambda: (rec.done.wait(20), self._finish(rec)), daemon=True).start()

    def _follow_speech(self, rec) -> None:
        """A follow-up: once you actually start talking, the island switches to listening."""
        while not rec.done.wait(0.05):
            if rec.heard_speech:
                self.push({"t": "listen", "sound": False, "hold": False, "follow": True})
                self._glow(True)
                return

    def _finish(self, rec) -> None:
        if rec is None:
            return
        follow = getattr(rec, "follow", False)
        if rec.superseded:                       # you pressed the key or said "Hey DeskMat": that one carries on
            return
        if follow and not rec.heard_speech:
            rec.blocks.clear()
            self.voice.finish(rec)
            self.push({"t": "follow_end"})        # nothing more was said: the answer closes as usual
            return
        self._glow(False)
        try:
            self.push({"t": "think"})
            text = self.voice.finish(rec)
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            say = (msg[0].upper() + msg[1:] + ".") if "getting ready" in msg else f"I couldn't understand that: {msg}"
            self.push({"t": "reply", "out": {"ok": False, "say": say, "acts": []}})
            return
        from .. import voice
        rest = voice.wake_rest(text)
        if rest is not None:                     # "Hey DeskMat, ..." said anyway: the name isn't part of the request
            text = rest
        if not text:
            if follow:
                self.push({"t": "close"})
                return
            self.push({"t": "reply", "out": {"ok": False, "say": "I didn't catch that. Hold the shortcut and talk.",
                                             "acts": []}, "quick": True})
            return
        if follow and voice.STOP.match(text) and not self._pending:
            self.push({"t": "close"})             # "stop" / "never mind" in a follow-up: done talking
            return
        token = self._pending
        if token and (YES.match(text) or NO.match(text)):
            self._pending = None
            yes = bool(YES.match(text))
            self.push({"t": "heard", "text": text})
            fut = asyncio.run_coroutine_threadsafe(self._answer(token, yes), self.loop)
            try:
                fut.result(timeout=300)
            except Exception as e:  # noqa: BLE001
                self.push({"t": "reply", "out": {"ok": False, "say": f"That didn't work: {e}", "acts": []}})
            return
        self.run_text(text, source="follow" if follow else "voice")

    async def _answer(self, token: str, yes: bool) -> None:
        out = await self.confirm(token, yes)
        self._speak(out, "voice")
        self._after(out, "voice")

    def _after(self, out: dict, source: str) -> None:
        """After an answer to something said out loud: listen a few seconds for the next request, so a
        conversation doesn't need "Hey DeskMat" every time (and a "Send it?" question can be answered yes/no)."""
        self._pending = (out.get("confirm") or {}).get("token")
        if source not in ("voice", "wake", "follow") or not self.settings.data.get("follow_up", True):
            return
        if self.voice is None or self._voice_problem() or out.get("hush") or out.get("say") == "Stopped.":
            return
        turn = self._turn

        def later():
            if self.speaker:
                self.speaker.wait_quiet(25)      # never listen to DeskMat's own voice
            time.sleep(0.2)
            if self._media_playing():
                return                           # music or a video would be heard as a request
            if turn != self._turn or self._rec is not None and not self._rec.done.is_set() or self._working:
                return                           # something newer started meanwhile
            self._start_listening(auto=True, follow=True)
        threading.Thread(target=later, name="follow-up", daemon=True).start()

    def mic(self) -> None:
        """The island's mic button."""
        self._prefetch()
        self._start_listening(auto=True)

    def send_now(self) -> None:
        """The listening capsule was clicked: done talking, send it."""
        rec = self._rec
        if rec is not None:
            rec.done.set()
            if not rec.auto:                     # a hold that lost its key-up: finish it here
                self._holding = False
                self._rec = None
                threading.Thread(target=self._finish, args=(rec,), daemon=True).start()

    def cancel(self) -> None:
        self._glow(False)
        if self.voice:
            self.voice.cancel()
        self._rec = None

    def _on_wake(self, rest: str) -> None:
        self._turn += 1
        self.ctx = self.context() or self.ctx
        self._prefetch()
        stt = self.voice.stt if self.voice else None
        if rest and stt is not None and getattr(stt, "multi", False) and getattr(stt, "accurate_loading", False):
            self.push({"t": "reply", "out": {"ok": False, "acts": [], "say": "The speech model for Indian languages is "
                                             "still getting ready (the first time it downloads about 480 MB). Try "
                                             "again in a minute, or type it."}})
            return
        if rest and len(rest.split()) >= 1:
            # "Hey DeskMat, open WhatsApp" in one breath: the quick model only had to spot the name, so the
            # whole phrase is heard again by the accurate model (with your names) before acting on it.
            wake = self.voice.wake if self.voice else None
            if wake is not None and getattr(wake, "rest_audio", None) is not None:
                try:                              # any language: told by the part after the name, heard whole
                    from .. import voice
                    again = voice.drop_name(self.voice.stt.transcribe(wake.audio, lang_from=wake.rest_audio))
                    if again:
                        rest = again
                except Exception as e:  # noqa: BLE001
                    log.info("hearing it again: %s", e)
            elif wake is not None and wake.audio is not None:
                try:
                    from .. import voice
                    again = voice.wake_rest(self.voice.stt.transcribe(wake.audio))
                    if again:
                        rest = again
                except Exception as e:  # noqa: BLE001
                    log.info("hearing it again: %s", e)
            self.push({"t": "heard", "text": rest})
            self.run_text(rest, source="wake")
        else:
            self._start_listening(auto=True)

    # ---- asking ---------------------------------------------------------------------------------------
    def run_text(self, text: str, source: str) -> None:
        """From a worker thread: ask the assistant and show the answer."""
        if self.loop is None:
            return
        self.push({"t": "heard", "text": text})
        fut = asyncio.run_coroutine_threadsafe(self.ask(text, source), self.loop)
        try:
            fut.result(timeout=300)
        except Exception as e:  # noqa: BLE001
            self.push({"t": "reply", "out": {"ok": False, "say": f"That didn't work: {e}", "acts": []}})

    async def ask(self, text: str, source: str = "island") -> dict:
        if source == "island":
            await asyncio.sleep(0.12)             # the island has just given the keyboard back to your app
        if self.speaker:
            self.speaker.stop()
        self._turn += 1
        self._working += 1
        if source != "island":                    # spoken: the window in front *now* (the last answer may have
            self.ctx = self.context() or self.ctx  # opened Amazon since the island opened over YouTube)
        try:
            out = await self.assistant.ask(text, "", ctx=self.ctx, source="voice" if source == "follow" else source)
        finally:
            self._working -= 1
        self.push({"t": "reply", "heard": text, "out": out})
        self._speak(out, source)
        self._after(out, source)
        return out

    async def confirm(self, token: str, yes: bool) -> dict:
        out = await self.assistant.confirm(token, yes, "")
        self.push({"t": "reply", "out": out})
        return out

    # ---- for the PC window's Assistant page ----------------------------------------------------------------
    async def state(self) -> dict:
        a = self.assistant
        try:
            ai = await asyncio.wait_for((a.brain or a.ai).status(), 4)
        except Exception as e:  # noqa: BLE001
            ai = {"ok": False, "error": str(e)}
        if self.voice:
            v = self.voice.status()
        else:
            from .. import voice
            ok, why = voice.available()
            v = {"ok": False, "state": "off" if ok else "missing", "error": why}
        from ..assistant.vision import CHOICES
        try:
            eyes = await asyncio.wait_for(a.eyes.status(), 6) if a.eyes else {"ok": False, "error": "Off."}
            if a.eyes and a.eyes.local:
                eyes["installed"] = await asyncio.wait_for(a.eyes.local.installed(), 6)
        except Exception as e:  # noqa: BLE001
            eyes = {"ok": False, "error": str(e)}
        eyes["choices"] = [{"model": m, "label": label} for m, label in CHOICES]
        return {"settings": self.settings.get(), "ai": ai, "voice": v, "vision": eyes, "timers": a.timers.list(),
                "routines": a.routines.list(), "history": a.history.list(40),
                "island": bool(self.proc and self.proc.poll() is None), "platform": sys.platform}


def labels_for_hints(elems: list[dict], limit: int = 20) -> list[str]:
    """Short names of the controls in a window ("Vidhan IITJ" from a chat list row "Vidhan IITJ, See you at 6,
    10:42 pm"), in Latin letters, for speech recognition to lean towards."""
    import re
    out: list[str] = []
    for e in elems or []:
        if e.get("role") == "text field" or e.get("password"):
            continue
        n = re.split(r"[,|\u2022\n]| - ", str(e.get("name") or ""))[0].strip()
        if 2 <= len(n) <= 32 and len(n.split()) <= 4 and re.fullmatch(r"[\w .&'+-]+", n, re.A) \
                and not n.isdigit() and n not in out:
            out.append(n)
        if len(out) >= limit:
            break
    return out


def _public(ctx: dict | None) -> dict | None:
    return {k: ctx[k] for k in ("app", "title") if ctx and ctx.get(k)} if ctx else None
