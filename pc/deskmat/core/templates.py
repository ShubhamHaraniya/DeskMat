"""Ready-made pages to add to a profile. Tile ids are made unique when a page is added (the PC window
copies the page with new ids), so the ids here only need to be unique within a page."""
from __future__ import annotations

from .defaults import dock_tiles, home_tiles, vitals_tiles


def _t(tid, row, col, label, icon, action=None, bg="", **extra):
    tile = {"id": tid, "row": row, "col": col, "rowSpan": 1, "colSpan": 1, "label": label, "icon": icon, "bg": bg}
    if action:
        tile["action"] = action
    tile.update(extra)
    return tile


def _keys(*k):
    return {"type": "hotkey", "keys": list(k)}


def _page(pid, name, rows, cols, tiles):
    for t in tiles:                        # unique across templates too
        if not t["id"].startswith(pid + "_"):
            t["id"] = f"{pid}_{t['id']}"
    return {"id": pid, "name": name, "rows": rows, "cols": cols, "tiles": tiles}


def templates() -> list[dict]:
    home = _page("t_home", "Home", 3, 8, home_tiles())
    dock = {**_page("t_dock", "Dock", 1, 6, dock_tiles()), "folder": True, "dock": True}
    media = _page("t_media", "Media", 3, 5, [
        _t("np", 0, 0, "Now playing", "mi:music_note", {"type": "media", "op": "play_pause"}, "#263238",
           colSpan=2, rowSpan=2, live={"source": "now_playing"}),
        _t("prev", 0, 2, "Prev", "mi:skip_previous", {"type": "media", "op": "prev"}, "#37474F"),
        _t("play", 0, 3, "Play/Pause", "mi:play_arrow", {"type": "media", "op": "play_pause"}, "#37474F"),
        _t("next", 0, 4, "Next", "mi:skip_next", {"type": "media", "op": "next"}, "#37474F"),
        {**_t("vol", 1, 2, "Volume", "", None, "#00695C", colSpan=3), "widget": {"type": "slider", "control": "volume"}},
        {**_t("mute", 2, 0, "Sound", "🔊", {"type": "toggle", "sense": "mute"}, "#00695C"),
         "onLabel": "Muted", "onIcon": "🔇", "onBg": "#B71C1C"},
        _t("out", 2, 1, "Output", "🎧", {"type": "audio_device", "kind": "output", "device": ""}, "#00695C"),
        _t("spotify", 2, 2, "Spotify", "🎵", {"type": "window", "op": "focus", "app": "spotify.exe",
                                              "launch": "spotify"}, "#1B5E20"),
        {**_t("spvol", 2, 3, "Spotify volume", "", None, "#1B5E20", colSpan=2),
         "widget": {"type": "slider", "control": "app_volume", "app": "spotify.exe"}},
    ])
    meetings = _page("t_meet", "Meetings", 2, 4, [
        {**_t("mic", 0, 0, "Mic", "🎙", {"type": "toggle", "sense": "mic_mute"}, "#00695C"),
         "onLabel": "Mic off", "onIcon": "🚫", "onBg": "#B71C1C"},
        _t("teams", 0, 1, "Teams mute", "mi:mic_off", {"type": "meetings.mute", "app": "teams"}, "#4B53BC"),
        _t("zoom", 0, 2, "Zoom mute", "mi:mic_off", {"type": "meetings.mute", "app": "zoom"}, "#2D8CFF"),
        _t("discord", 0, 3, "Discord mute", "mi:mic_off", {"type": "meetings.mute", "app": "discord"}, "#5865F2"),
        _t("cam", 1, 0, "Camera", "mi:videocam", {"type": "meetings.camera", "app": "teams"}, "#4B53BC"),
        _t("hand", 1, 1, "Raise hand", "✋", {"type": "meetings.hand", "app": "teams"}, "#4B53BC"),
        _t("leave", 1, 2, "Leave", "📞", {"type": "meetings.leave", "app": "teams"}, "#B71C1C", confirm=True),
        _t("screen", 1, 3, "Share", "🖥", {"type": "meetings.share", "app": "zoom"}, "#2D8CFF"),
    ])
    streaming = _page("t_stream", "Streaming", 3, 5, [
        _t("live", 0, 0, "Go live", "mi:live_tv", {"type": "obs.stream", "do": "toggle"}, "#B71C1C"),
        _t("rec", 0, 1, "Record", "mi:record_voice_over", {"type": "obs.record", "do": "toggle"}, "#C62828"),
        _t("s1", 0, 2, "Scene 1", "1️⃣", {"type": "obs.scene", "scene": "Scene"}, "#4527A0"),
        _t("s2", 0, 3, "Scene 2", "2️⃣", {"type": "obs.scene", "scene": "Scene 2"}, "#4527A0"),
        _t("brb", 0, 4, "Be right back", "☕", {"type": "obs.scene", "scene": "BRB"}, "#4527A0"),
        {**_t("mic", 1, 0, "Mic", "🎙", {"type": "toggle", "sense": "mic_mute"}, "#00695C"),
         "onLabel": "Mic off", "onIcon": "🚫", "onBg": "#B71C1C"},
        _t("marker", 1, 1, "Marker", "📍", {"type": "twitch.marker", "note": ""}, "#6441A5"),
        _t("clip", 1, 2, "Clip", "🎬", {"type": "twitch.clip"}, "#6441A5"),
        {**_t("fps", 1, 3, "OBS FPS", ""), "widget": {"type": "value", "metric": "obs.fps"}},
        {**_t("cpu", 1, 4, "OBS CPU", ""), "widget": {"type": "gauge", "metric": "obs.cpu", "warn": 60, "crit": 85}},
        _t("np", 2, 0, "Now playing", "mi:music_note", {"type": "media", "op": "play_pause"}, "#263238",
           colSpan=2, live={"source": "now_playing"}),
        {**_t("vol", 2, 2, "Volume", "", None, "#00695C", colSpan=3), "widget": {"type": "slider", "control": "volume"}},
    ])
    coding = _page("t_code", "Coding", 3, 4, [
        _t("palette", 0, 0, "Commands", "mi:terminal", _keys("ctrl", "shift", "p"), "#0D47A1"),
        _t("term", 0, 1, "Terminal", "mi:code", _keys("ctrl", "`"), "#0D47A1"),
        _t("run", 0, 2, "Run", "mi:play_arrow", _keys("f5"), "#1B5E20"),
        _t("stop", 0, 3, "Stop", "mi:stop", _keys("shift", "f5"), "#B71C1C"),
        _t("find", 1, 0, "Find in files", "mi:search", _keys("ctrl", "shift", "f"), "#37474F"),
        _t("format", 1, 1, "Format", "✨", _keys("shift", "alt", "f"), "#37474F"),
        _t("comment", 1, 2, "Comment", "💬", _keys("ctrl", "/"), "#37474F"),
        _t("save", 1, 3, "Save all", "mi:save", _keys("ctrl", "k", "s"), "#37474F"),
        _t("vscode", 2, 0, "VS Code", "💻", {"type": "window", "op": "focus", "app": "code.exe", "launch": "code"},
           "#0D47A1"),
        _t("git", 2, 1, "Git status", "🌿", {"type": "script", "shell": "cmd", "code": "git status", "wait": True},
           "#E65100"),
        _t("step", 2, 2, "Step over", "⤵", _keys("f10"), "#4E342E"),
        _t("into", 2, 3, "Step into", "⬇", _keys("f11"), "#4E342E"),
    ])
    browser = _page("t_web", "Browser", 2, 4, [
        _t("newtab", 0, 0, "New tab", "mi:add", _keys("ctrl", "t"), "#1565C0"),
        _t("reopen", 0, 1, "Reopen tab", "mi:undo", _keys("ctrl", "shift", "t"), "#1565C0"),
        _t("close", 0, 2, "Close tab", "mi:remove", _keys("ctrl", "w"), "#1565C0"),
        _t("reload", 0, 3, "Reload", "mi:refresh", _keys("f5"), "#1565C0"),
        _t("back", 1, 0, "Back", "mi:fast_rewind", _keys("alt", "left"), "#37474F"),
        _t("fwd", 1, 1, "Forward", "mi:fast_forward", _keys("alt", "right"), "#37474F"),
        _t("zin", 1, 2, "Zoom in", "mi:add", _keys("ctrl", "="), "#37474F"),
        _t("zout", 1, 3, "Zoom out", "mi:remove", _keys("ctrl", "-"), "#37474F"),
    ])
    tools = _page("t_tools", "Timers", 2, 3, [
        {**_t("clock", 0, 0, "", "", None, "#263238", colSpan=2), "widget": {"type": "clock", "format": "HH:mm"}},
        _t("pomodoro", 0, 2, "Focus 25 min", "🍅", {"type": "timer", "seconds": 1500, "vibrate": True}, "#B71C1C"),
        _t("tea", 1, 0, "5 min", "⏱", {"type": "timer", "seconds": 300, "vibrate": True}, "#E65100"),
        _t("watch", 1, 1, "Stopwatch", "⏱", {"type": "stopwatch"}, "#37474F"),
        _t("count", 1, 2, "Count", "➕", {"type": "counter", "step": 1}, "#1B5E20"),
    ])
    vitals = _page("t_vitals", "Vitals", 3, 4, vitals_tiles("t_v_"))
    return [
        {"id": "home", "name": "Home", "description": "Like a phone's home screen: now playing, PC stats, sound and "
                                                      "app logos", "page": home, "dock": dock},
        {"id": "media", "name": "Media", "description": "Now playing, volume slider, output device, Spotify",
         "page": media},
        {"id": "meetings", "name": "Meetings", "description": "Mute, camera, hand and leave in Teams, Zoom and Discord "
                                                              "(needs the Meetings plugin)", "page": meetings},
        {"id": "streaming", "name": "Streaming", "description": "OBS scenes, live and recording, Twitch markers "
                                                                "(needs the OBS and Twitch plugins)", "page": streaming},
        {"id": "coding", "name": "Coding", "description": "VS Code shortcuts, run and debug", "page": coding},
        {"id": "browser", "name": "Browser", "description": "Tabs, history and zoom", "page": browser},
        {"id": "timers", "name": "Clock and timers", "description": "A clock, a focus timer, stopwatch and counter "
                                                                    "(run on the phone)", "page": tools},
        {"id": "vitals", "name": "PC vitals", "description": "CPU, GPU, memory, disk, network", "page": vitals},
    ]
