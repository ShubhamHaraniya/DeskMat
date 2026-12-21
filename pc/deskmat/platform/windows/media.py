"""The song or video playing on the PC, from Windows' media sessions (the same data the volume
overlay shows). Needs the winrt-Windows.Media.Control package; without it, nothing is reported."""
from __future__ import annotations

import asyncio
import logging

log = logging.getLogger(__name__)
MAX_ART = 2 * 1024 * 1024
_warned = False


async def _read(thumb) -> bytes | None:
    from winrt.windows.storage.streams import Buffer, InputStreamOptions
    stream = await thumb.open_read_async()
    size = int(stream.size)
    if not 0 < size <= MAX_ART:
        return None
    buf = Buffer(size)
    await stream.read_async(buf, size, InputStreamOptions.READ_AHEAD)
    return bytes(memoryview(buf))[:int(buf.length)]


async def _now_playing(with_art: bool) -> dict | None:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
    )
    mgr = await Manager.request_async()
    # The one that is playing wins; Windows' "current" session is often a paused tab or app.
    session = None
    try:
        for cand in mgr.get_sessions():
            pi = cand.get_playback_info()
            if pi is not None and pi.playback_status == Status.PLAYING:
                session = cand
                break
    except Exception as e:  # noqa: BLE001 - fall back to the current session
        log.debug("media sessions: %s", e)
    session = session or mgr.get_current_session()
    if session is None:
        return None
    props = await session.try_get_media_properties_async()
    if props is None:
        return None
    info = session.get_playback_info()
    art = None
    if with_art and props.thumbnail is not None:
        try:
            art = await _read(props.thumbnail)
        except Exception as e:  # noqa: BLE001 - artwork is a nice extra
            log.debug("No cover art: %s", e)
    app = session.source_app_user_model_id or ""
    return {"title": props.title or "", "artist": props.artist or "", "album": props.album_title or "",
            "playing": info is not None and info.playback_status == Status.PLAYING,
            "app": app.rsplit("!", 1)[0].rsplit("\\", 1)[-1], "art": art}


# Windows' media sessions are WinRT: they need a thread of their own that the COM set-up of DeskMat's other
# threads (single-threaded apartments) never touched, or every call fails. One thread, reused.
_pool = None
_last_error = ""


def _mta():
    """WinRT's async calls want the multi-threaded apartment."""
    try:
        import comtypes
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
    except Exception as e:  # noqa: BLE001
        log.debug("media thread: %s", e)


def _worker():
    global _pool
    if _pool is None:
        from concurrent.futures import ThreadPoolExecutor
        _pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="media", initializer=_mta)
    return _pool


def now_playing(with_art: bool = True) -> dict | None:
    global _warned, _last_error
    try:
        result = _worker().submit(asyncio.run, _now_playing(with_art)).result(timeout=8)
        _last_error = ""
        return result
    except ImportError:
        if not _warned:
            _warned = True
            log.info("winrt-Windows.Media.Control is not installed: no 'now playing' tiles")
        return None
    except Exception as e:  # noqa: BLE001 - no media session, Windows too old, ...
        text = f"{e.__class__.__name__}: {e}"
        if text != _last_error:         # once per new problem, so the log shows why nothing is playing
            _last_error = text
            log.info("Now playing unavailable: %s", text)
        return None


# ---- control: tell the playing app directly (more reliable than a media key, which Windows may send elsewhere)
_ACTIONS = {"play_pause": ("is_play_pause_toggle_enabled", "try_toggle_play_pause_async"),
            "play": ("is_play_enabled", "try_play_async"),
            "pause": ("is_pause_enabled", "try_pause_async"),
            "next": ("is_next_enabled", "try_skip_next_async"),
            "prev": ("is_previous_enabled", "try_skip_previous_async"),
            "stop": ("is_stop_enabled", "try_stop_async")}
_NAMES = {"next": "skipping ahead", "prev": "going back", "play_pause": "play/pause", "stop": "stopping",
          "play": "playing", "pause": "pausing"}


def _status(session, Status):
    try:
        pi = session.get_playback_info()
        return pi.playback_status if pi is not None else None
    except Exception:  # noqa: BLE001
        return None


async def _session(mgr, Status, op: str = "play_pause"):
    """The player the command is for, whichever window is in front: the one playing; else (to play again)
    the one that was paused, Windows' current one first."""
    sessions = list(mgr.get_sessions())
    playing = [s for s in sessions if _status(s, Status) == Status.PLAYING]
    if playing:
        return playing[0]
    current = mgr.get_current_session()
    if current is not None and _status(current, Status) == Status.PAUSED:
        return current
    paused = [s for s in sessions if _status(s, Status) == Status.PAUSED]
    if paused:
        return paused[0]
    return current


async def _control(op: str) -> dict:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as Manager,
        GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
    )
    mgr = await Manager.request_async()
    session = await _session(mgr, Status, op)
    if session is None:
        return {"status": "none"}
    state = _status(session, Status)
    # play/pause from anywhere: decide what the toggle means from what the player is doing
    if op == "play_pause":
        op = "pause" if state == Status.PLAYING else "play"
    if op == "pause" and state != Status.PLAYING:
        return {"status": "idle"}                       # nothing is playing: nothing to pause
    if op == "play" and state == Status.PLAYING:
        return {"status": "done", "how": "already"}
    flag, method = _ACTIONS[op]
    info = session.get_playback_info()
    controls = info.controls if info is not None else None
    app = (session.source_app_user_model_id or "").rsplit("!", 1)[0].rsplit("\\", 1)[-1]
    if op in ("play", "pause") and controls is not None and not getattr(controls, flag, True):
        flag, method = _ACTIONS["play_pause"]           # some players only offer the toggle
    if controls is not None and not getattr(controls, flag, True):
        # "previous" on a video with no previous one: start it again, like a music player does
        if op == "prev" and getattr(controls, "is_playback_position_enabled", False):
            if await session.try_change_playback_position_async(0):       # position in 100 ns ticks
                return {"status": "done", "how": "restarted"}
        title = ""
        try:
            props = await session.try_get_media_properties_async()
            title = (props.title or "") if props is not None else ""
        except Exception:  # noqa: BLE001
            pass
        return {"status": "refused", "app": app, "title": title,
                "why": f"{app_name(app)} doesn't allow {_NAMES[op]} here"}
    ok = await getattr(session, method)()
    return {"status": "done", "op": op} if ok else {"status": "refused", "app": app, "title": "",
                                                   "why": f"{app_name(app or 'The player')} didn't respond"}


def app_name(app: str) -> str:
    a = app.lower()
    for key, name in (("chrome", "Chrome"), ("msedge", "Edge"), ("firefox", "Firefox"), ("spotify", "Spotify"),
                      ("vlc", "VLC"), ("brave", "Brave"), ("music", "Media Player"), ("zune", "Media Player")):
        if key in a:
            return name
    return app.removesuffix(".exe") or "The player"


def control(op: str) -> dict:
    """{"status": "done"|"refused"|"none", ...}: "none" = no media session or no winrt (use a media key)."""
    if op not in _ACTIONS:
        return {"status": "none"}
    try:
        return _worker().submit(asyncio.run, _control(op)).result(timeout=6)
    except Exception as e:  # noqa: BLE001 - winrt missing, Windows too old, ...
        log.debug("media control fell back to a key: %s", e)
        return {"status": "none"}


BROWSERS = ("chrome", "msedge", "brave", "firefox", "opera", "vivaldi")
# YouTube's own shortcuts, for when the browser won't skip through Windows: Shift+N next, Shift+P previous.
_YT_KEYS = {"next": [0x10, 0x4E], "prev": [0x10, 0x50]}


def browser_fallback(op: str, app: str, title: str) -> bool:
    """Brings the browser window showing the video to the front, presses YouTube's shortcut, then goes back
    to the window you were in. False when no window shows that video (its tab isn't the one in front)."""
    import time

    from . import keys, winops
    if op not in _YT_KEYS or not title:
        return False
    exe = next((b for b in BROWSERS if b in app.lower()), None)
    if exe is None:
        return False
    want = title.casefold()[:30]
    target = next((h for h in winops.app_windows(exe) if want in winops.window_title(h).casefold()), None)
    if target is None:
        return False
    before = winops.user32.GetForegroundWindow()
    winops.bring_to_front(target)
    time.sleep(0.15)
    keys.press_combo(_YT_KEYS[op])
    if before and before != target:
        time.sleep(0.1)
        try:
            winops.bring_to_front(before)
        except Exception:  # noqa: BLE001 - staying on the video is fine
            pass
    return True
