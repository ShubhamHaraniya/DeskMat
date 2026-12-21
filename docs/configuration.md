# Editing config.json

You can set up everything in the DeskMat window or on the phone. This page is for people who prefer a text editor.

Open the file from the DeskMat window: **Settings → Open config.json**. Save it and the phone updates within about a second. If the file has a mistake,
DeskMat ignores the change and keeps the last good version. Style fields and live-data tiles are listed in [protocol.md](protocol.md).

## Example buttons

```jsonc
{ "id": "spotify", "row": 0, "col": 0, "label": "Spotify", "icon": "🎵", "bg": "#1DB954",
  "action": { "type": "launch", "path": "%APPDATA%\\Spotify\\Spotify.exe" } },
{ "id": "vol30", "row": 0, "col": 1, "label": "Vol 30%", "icon": "🔈", "bg": "#00695C",
  "action": { "type": "volume", "op": "set", "value": 30 } },
{ "id": "lock", "row": 0, "col": 2, "label": "Lock", "icon": "🔒", "bg": "#B71C1C",
  "action": { "type": "hotkey", "keys": ["win", "l"] } },
{ "id": "vscode", "row": 1, "col": 0, "colSpan": 2, "label": "Project", "icon": "💻", "bg": "#0D47A1",
  "action": { "type": "launch", "path": "code", "args": ["C:\\Projects\\deskmat"] } }
```

**Action types:**

| Type | Fields |
|---|---|
| `open_url` | `url`: `https://…`, `ms-settings:sound`, `spotify:`, `mailto:` |
| `open_path` | `path`: file or folder; `%VARS%` expanded |
| `launch` | `path` (exe, name on PATH, `.lnk`, App Paths name like `chrome`), `args` [list], `cwd` |
| `media` | `op`: `play_pause`, `next`, `prev`, `stop` |
| `volume` | `op`: `up` or `down` (+ `step`); `set` (+ `value` 0–100); `mute`, `unmute`, `toggle_mute`; `mic_mute`, `mic_unmute`, `mic_toggle_mute` |
| `hotkey` | `keys`: e.g. `["ctrl","shift","esc"]`. Key names include letters, digits, f1–f24, ctrl/shift/alt/win, arrows, home/end, pgup/pgdn, `media_*`, `volume_*`. `hold`: ms to keep the keys down (0–2000); `scancode`: true for games, remote desktop and virtual machines |
| `text` | `text` (up to 5000 characters), `enter`: true to press Enter afterwards |
| `multi` | `steps`: [actions] (max 50, nesting up to 4 deep), `stopOnError` (default true) |
| `delay` | `ms`: 0–10000 (inside a `multi`) |
| `toggle` | `sense`: `mute` / `mic_mute` (follows the real state), or `on` + `off`: the action a tap runs when off / when on |
| `window` | `op`: `focus`, `minimize`, `maximize`, `toggle_maximize`, `restore`, `close`; `app`: exe name (omit = window in front); `launch` (focus only): start this if not running |
| `script` | `shell`: `powershell` / `cmd` / `python` + `code`, **or** `path` to a .ps1/.bat/.cmd/.py; `cwd`; `wait` (default false) + `timeout` 1–120 s |
| `system` | `op`: `lock`, `display_off`, `sleep`, `hibernate`, `logoff`, `restart`, `shutdown`, `cancel_shutdown`; `delay` 0–600 s for restart/shutdown |
| `mouse` | `op`: `click`, `double_click`, `right_click`, `middle_click`, `move` (to `x`,`y`), `move_by`, `scroll`, `hscroll` (+ `amount`), `down`, `up`; `button`: left/right/middle |
| `clipboard` | `op`: `set` or `paste` (+ `text`), `from_phone` (this phone's clipboard to the PC), `to_phone` (the PC's clipboard to the phone) |
| `audio_device` | `kind`: `output` / `input`; `device`: part of its name, or empty for the next one |
| `app_volume` | `app`: exe name; `op`: `up`, `down` (+ `step`), `set` (+ `value`), `mute`, `unmute`, `toggle_mute` |
| `brightness` | `op`: `up`, `down` (+ `step`), `set` (+ `value`). Laptop screens, and monitors with DDC/CI |
| `set_var` | `name`; `op`: `set` (+ `value`), `add` (+ `value`), `toggle`, `delete` |
| `if` | `if`: `{"var":"x","is":"==","value":3}` (`is`: `==`, `!=`, `>`, `<`, `>=`, `<=`, `contains`, `is_on`, `is_off`), `{"app":"obs64.exe"}` or `{"title":"*YouTube*"}`; `then`, `else`: actions |
| `stop_all` | Stops every press that is still running |
| `folder` / `back` / `profile` | Run on the phone: `page` (a folder page's id) / nothing / `profile` (a profile's id) |
| `timer` / `stopwatch` / `counter` | Run on the phone: `seconds` + `vibrate` / nothing / `step`. Tap = start, pause or add; hold = reset |

Any tile can also have a `holdAction` (long press) and a `doubleAction` (double tap), and `"confirm": true` to ask before the tap action.
A toggle's "on" look: `onLabel`, `onIcon`, `onBg`. A page with `"folder": true` is a folder.
A profile's `"apps": ["obs64.exe"]` or `"titles": ["*YouTube*"]` switches the deck to it automatically.
A page's `portrait` gives it its own layout while the phone is upright, and a tile's `live` lets the PC update its
label, icon, colour or on/off look ([protocol.md](protocol.md) has both). A press that runs longer than
`server.action_timeout` (120 s) is stopped; pressing the tile again also stops it.

```jsonc
{ "id": "rec", "row": 0, "col": 0, "label": "Record", "icon": "⏺", "onLabel": "REC", "onBg": "#C62828",
  "action": { "type": "toggle",
              "on":  { "type": "hotkey", "keys": ["ctrl", "f9"] },
              "off": { "type": "hotkey", "keys": ["ctrl", "f10"] } } },
{ "id": "notes", "row": 0, "col": 1, "label": "Quick note", "icon": "🗒",
  "action": { "type": "multi", "steps": [
      { "type": "window", "op": "focus", "app": "notepad.exe", "launch": "notepad.exe" },
      { "type": "delay", "ms": 800 },
      { "type": "hotkey", "keys": ["ctrl", "end"] },
      { "type": "text", "text": "\n— note —\n" } ] } },
{ "id": "backup", "row": 0, "col": 2, "label": "Backup", "icon": "💾", "confirm": true,
  "action": { "type": "script", "shell": "powershell", "wait": true, "timeout": 60,
              "code": "robocopy $env:USERPROFILE\\Documents D:\\Backup /MIR /R:1 /W:1; if ($LASTEXITCODE -lt 8) { exit 0 }" } }
```

## Variables, conditions and live tiles

```jsonc
{ "id": "scene", "row": 1, "col": 0, "label": "Scene: {scene}",
  "action": { "type": "if", "if": { "var": "scene", "is": "==", "value": "game" },
              "then": { "type": "multi", "steps": [ { "type": "set_var", "name": "scene", "value": "chat" },
                                                     { "type": "hotkey", "keys": ["ctrl", "f2"] } ] },
              "else": { "type": "multi", "steps": [ { "type": "set_var", "name": "scene", "value": "game" },
                                                     { "type": "hotkey", "keys": ["ctrl", "f1"] } ] } } },
{ "id": "song", "row": 1, "col": 1, "colSpan": 2, "live": { "source": "now_playing" },
  "action": { "type": "media", "op": "play_pause" } },
{ "id": "vol", "row": 1, "col": 3, "widget": { "type": "slider", "control": "app_volume", "app": "spotify.exe" } },
{ "id": "ip", "row": 1, "col": 4, "label": "IP",
  "live": { "source": "script", "shell": "powershell", "every": 60,
            "code": "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object InterfaceAlias -like 'Wi-Fi*').IPAddress" } }
```

Variables are kept in `variables.json` and can also be changed in the DeskMat window (History → Variables).
The macro recorder in the window turns what you type into a `multi` action; it listens only while recording (60 s at most).
