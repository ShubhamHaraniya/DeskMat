# DeskMat protocol v1

Transport: TLS (self-signed certificate, pinned by SHA-256 fingerprint) on one port, default 8765.
Over USB the phone connects to `127.0.0.1:8765`, which `adb reverse` forwards to the PC.

## Pairing (HTTPS)

1. The PC opens a pairing window. It makes a 6-digit code that works once, for 120 s, and is
   cancelled after 5 wrong tries. The QR code holds:
   `{"app":"deskmat","v":1,"name":"PC-NAME","port":8765,"hosts":["127.0.0.1",...],"code":"123456","fp":"<sha256 hex>"}`
2. The phone sends `POST /api/pair` with body `{"code","deviceId","deviceName"}`.
   - `200 {"token","name"}`: the token is 256 bits, and the PC stores only its SHA-256.
   - `403 {"error":"pairing_closed" | "wrong_code"}`, `400 {"error":"bad_device_id"}`.
3. `GET /api/info` returns `{"app","version","protocol","name","pairing"}`. It needs no auth and is used for diagnostics.

## Live connection (WebSocket `/ws`)

All messages are JSON objects with a `t` (type) field.

| Direction | Message | Notes |
|---|---|---|
| phone → PC | `{"t":"hello","v":1,"device":ID,"token":TOKEN,"have":REV}` | Must be the first message, within 5 s. `have` is the revision of the phone's cached config (0 if none). |
| PC → phone | `{"t":"welcome","v":1,"server":NAME,"version":"1.2.0","revision":REV,"configSame":bool,"hosts":[...],"role":ROLE}` | `hosts`: the PC's addresses now (`127.0.0.1` plus its network addresses while Wi-Fi is allowed); the phone saves them, so a new address needs no new pairing. `role`: what this phone may do, `full` \| `press` \| `safe` \| `view` (set under Phones on the PC). |
| PC → phone | `{"t":"config","revision":REV,"config":{...}}` | Sent after welcome unless `configSame`, and again whenever config.json changes. |
| phone → PC | `{"t":"press","id":N,"tile":TILE_ID,"trigger":"press"\|"hold"\|"double","data":{"clipboard":TEXT}}` | `hold` runs the tile's `holdAction`, `double` its `doubleAction` (both fall back to `action`). A `toggle` action is resolved by the PC: it runs `off` when the tile is on, else `on`, then flips the state. Its ack carries `"value":{"on":bool}`. `data` is optional; the phone sends its clipboard with a `clipboard` `from_phone` action. Each press runs on its own; pressing a tile whose last press is still running (after 0.3 s) stops it. A phone whose role doesn't allow the action gets `ok:false` with the reason. |
| PC → phone | `{"t":"ack","id":N,"ok":bool,"ms":1.2,"error":null\|"msg","value":any}` | `ms` is the action's execution time on the PC. `value` `{"clipboard":TEXT}` (from `clipboard` `to_phone`) goes on the phone's clipboard. |
| phone → PC | `{"t":"slide","id":N,"tile":TILE_ID,"value":0-100}` | A slider widget moved. The PC applies only the newest value and then sends `tiles` with the new position. |
| PC → phone | `{"t":"tiles","tiles":{TILE_ID:{"label","sub","icon","bg","fg","on","value"}}}` | What live tiles show now (now playing, scripts, variables, plugin statuses, slider positions). Any field replaces the tile's own; `value` is a slider's 0-100. Sent after welcome and on every change, only while a phone is connected. |
| phone → PC | `{"t":"pointer","dx":F,"dy":F,"wy":F,"wx":F}` | Trackpad: moves the pointer by dx/dy PC pixels (relative) and scrolls by wheel units (120 = one notch, + = up / right). Fractions add up on the PC. No reply. Needs role full or press and the PC setting `trackpad`; otherwise the PC sends one `notice`. |
| phone → PC | `{"t":"pointer","button":"left"\|"right"\|"middle","op":"click"\|"double"\|"down"\|"up"}` | Trackpad buttons. Carried out in order with the moves. |
| phone → PC | `{"t":"keys","text":S}` / `{"t":"keys","key":K}` / `{"t":"keys","combo":[...]}` | Typing from the trackpad screen: text (`\n` = Enter, up to 500 characters), one key (backspace, delete, enter, tab, esc, space, arrows, home, end, pageup, pagedown, lwin) or a shortcut from a fixed list (ctrl+c/v/x/z/y/a, alt+tab, alt+f4, win+d, win+tab, ctrl+win+left/right). |
| phone → PC | `{"t":"pc.get","id":N}` / `{"t":"pc.set","id":N,"op":OP,...}` | The PC's own settings from a phone (role full only). OP: `settings` (`values`: lan_enabled, adb_reverse, phone_edit, approve_phone_edits, trackpad, update_check), `autostart` (`enabled`), `firewall`, `phone` (`device`, `name` and/or `role`; not its own role), `unpair` (`device`, not itself), `approval` (`edit`, `approve`). Answer: `{"t":"pc","id":N,"info":{name, version, settings, autostart, firewall, usb, phones, roles, approvals},"error"?}`. |
| phone → PC | `{"t":"ctl.get","id":N}` / `{"t":"ctl.do","id":N,"op":OP,...}` | Control Center. OP: `volume` / `brightness` (`value` 0-100), `mute`, `mic`, `output` (`device`), `media` (`action` play_pause/next/prev), `power` (`action` lock/display_off/sleep/restart/shutdown/cancel_shutdown; restart and shutdown wait 10 s), `tool` (`action` screenshot/taskmgr/desktop), `clipboard`, `bluetooth` (`on`). Answer `{"t":"ctl","id":N,"state":{volume, muted, mic_muted, brightness, outputs, np, bluetooth},"error"?,"text"?}`. |
| PC → phone | `{"t":"notice","text":"…"}` | A message for the person holding the phone (e.g. "The PC approved your changes"). |
| phone → PC | `{"t":"client.error","what":"config","error":"…"}` | The phone could not use something the PC sent (it keeps its last deck). Logged on the PC. |
| phone → PC | `{"t":"unpair"}` | The phone was unpaired by its user: the PC forgets it (its token stops working) and closes with 1000. |
| phone → PC | `{"t":"ping","ts":X}` / `{"t":"config.get"}` | Replies: `{"t":"pong","ts":X}` / a `config` message. |
| PC → phone | `{"t":"error","code":"unauthorized"\|"protocol_version"\|"bad_json"\|"unknown_type"\|"bad_message"}` | |
| phone → PC | `{"t":"config.put","id":N,"base":REV,"force":bool,"config":{...}}` | Saves the phone's edited layout. `base` is the revision the edit started from. The PC keeps its own `server` section. |
| PC → phone | `{"t":"config.result","id":N,"ok":true,"revision":REV}` | Then the new config is pushed to **every** connected phone. |
| PC → phone | `{"t":"config.result","id":N,"ok":false,"code":"conflict","revision":REV,"error":"…"}` | `config.json` changed since `base`. The phone offers Overwrite (`force:true`) or Discard. `code:"invalid"` means validation failed, editing from phones is switched off (`server.phone_edit: false`), or the phone's role is not `full`. Nothing was written. |
| PC → phone | `{"t":"config.result","id":N,"ok":false,"code":"pending","error":"…"}` | The edit adds or changes something that can run programs, scripts or typing, and `server.approve_phone_edits` is on (default): it waits in the PC window under Phones. The phone gets a `notice` when it is approved or turned down; after an approval every phone gets the new `config`. |
| phone → PC | `{"t":"icon.put","id":N,"data":BASE64}` | Uploads an image (max 4 MB). The PC re-encodes it to a PNG of at most 256 px. |
| PC → phone | `{"t":"icon.saved","id":N,"ok":true,"icon":"img:<20 hex>.png"}` | The name is the content hash. Put it in a tile's `icon`. |
| phone → PC | `{"t":"icon.get","id":N,"name":"<20 hex>.png"}` | The phone fetches icons it does not have cached. |
| PC → phone | `{"t":"icon","id":N,"name":…,"ok":bool,"data":BASE64}` | |
| phone → PC | `{"t":"vitals.sub","on":bool}` | Start or stop live vitals. The phone subscribes only while a page with live tiles (or the editor) is on screen, and unsubscribes 3 s after it leaves. The PC measures nothing while nobody is subscribed. |
| PC → phone | `{"t":"vitals.meta","metrics":[{"key","label","unit","max","group"}]}` | Sent on subscribe and whenever the list changes (e.g. LibreHardwareMonitor is started). `max` 0 = no natural maximum. |
| PC → phone | `{"t":"vitals","ts":MS,"m":{"cpu.usage":12.5,…}}` | One sample every `server.vitals_interval_ms` (default 1000). A missing key means "no reading this time". |
| PC → phone | `{"t":"state","tiles":{"mute":true,"rec":false}}` | On/off of every toggle tile. Sent after welcome (and `config`), and again to every phone whenever one changes: by a press, or when a sensed state (`mute`, `mic_mute`) changes on the PC (checked every 2 s while a phone is connected). Saved in `states.json`. |
| PC → phone | `{"t":"profile","id":PROFILE_ID\|null,"app":"obs64.exe"\|null}` | The profile whose `apps` lists the app in front on the PC, checked every second while a phone is connected. Sent after welcome and when the matching profile changes. `null` id = no profile claims the app: the phone goes back to the profile the user picked. The Windows shell (desktop, taskbar, Start) is ignored. |
| phone → PC | `{"t":"actions.get"}` | Asks which plugin actions exist. |
| PC → phone | `{"t":"actions","plugins":[{"type":"obs.scene","label","plugin","hint","fields":[{"key","label","kind","default",…}]}]}` | The answer, and again to every phone that asked whenever plugins change. `kind` is `text`, `multiline`, `number`, `choice` (with `options`) or `switch`. If an ack's `value` is a string, the phone shows it. |

Close codes: `4000` no proper hello in time (the phone simply tries again), `4001` wrong token, `4002` protocol version
mismatch, `4003` device unpaired on the PC. The phone asks to pair again only for 4001 and 4003.
At most 4 not-yet-signed-in connections per address are allowed at a time.
Both sides also send WebSocket-level pings (PC every 20 s, phone every 15 s) to detect dead links.

## Finding the PC on the Wi-Fi (UDP 8767)

When none of a paired PC's addresses answers, the phone broadcasts
`{"app":"deskmat","q":"where","fp":"<first 16 hex of the PC's certificate fingerprint>"}` to UDP port 8767 (after the first
round in which no address answered, then every third such round). Only the PC whose fingerprint starts with that answers, with
`{"app":"deskmat","fp":"<full fingerprint>","port":8765,"hosts":[...],"name":NAME}`. The phone checks the full fingerprint,
saves the addresses and connects as usual (the certificate is still checked, and the token still needed). The PC listens
only while "Connect over Wi-Fi" is on (the default), and answers nothing else.

## Config (config.json, schema 1)

```jsonc
{
  "schema": 1, "revision": 3,
  "server": { "port": 8765, "lan_enabled": true, "trackpad": true, "adb_reverse": true, "adb_path": "" },  // PC only
  "deck": {
    "haptics": true, "clickSound": false, "keepScreenOn": true, "fireOnDown": false,
    "tileRadius": 16,      // 0-64 dp
    "tileSpacing": 8,      // 0-48 dp
    "pagePadding": 8,      // 0-64 dp
    "iconScale": 0.40,     // 0.05-0.9, icon size as a fraction of the tile's short side
    "labelScale": 0.13,    // 0.04-0.4
    "tileAspect": 0.0,     // 0 = fill the screen, otherwise width/height of a cell (1 = square), max 4
    "showLabels": true,
    // A page with "dock": true (and "folder": true, 1 row, up to 8 columns) is the dock: shown under every page.
    "look": "springboard", // springboard (glossy icons, names under them, on a wallpaper) | classic (flat tiles)
    "wallpaper": "spring", // spring | bloom | sunset | ocean | mint | graphite | nebula | photo (kept on the phone) | none
    "theme": { "mode": "amoled",   // dark | amoled | light | dynamic (Android 12+) | custom
               "custom": { "background": "#0B1020", "tile": "#1C2541", "text": "#FFFFFF", "accent": "#5BC0BE" } }
  },
  "activeProfile": "default",
  "profiles": [{ "id": "default", "name": "Default", "pages": [
    { "id": "main", "name": "Main", "rows": 3, "cols": 5, "tiles": [
      { "id": "play", "row": 0, "col": 1, "rowSpan": 1, "colSpan": 1,
        "label": "Play/Pause", "icon": "⏯", "bg": "#37474F", "fg": "#FFFFFF",
        "action": { "type": "media", "op": "play_pause" },
        "holdAction": { "type": "media", "op": "stop" } }
    ]}
  ]}]
}
```

Tile style fields (all optional; `""` means "use the theme"):

| Field | Meaning |
|---|---|
| `icon` | Emoji or short text, `mi:<name>` (built-in Material icon, e.g. `mi:volume_up`), or `img:<hash>.png` (uploaded image, stored in `%APPDATA%\DeskMat\icons`) |
| `bg`, `bg2` | Background colour; with `bg2`, a top-to-bottom gradient |
| `fg` | Label and icon colour |
| `pressedBg` | Background while pressed |
| `border`, `borderWidth` | Border colour and width (0-8 dp) |
| `iconScale` | Overrides the deck's icon size for this tile |
| `labelPos` | `bottom`, `top`, `hidden`, or `only` (label only, large) |
| `bold` | Bold label |

Colours are `#RRGGBB` or `#AARRGGBB`. A config from the first versions (with `deck.background`) is upgraded automatically.

### Advanced tiles, pages and profiles

| Where | Field | Meaning |
|---|---|---|
| tile | `doubleAction` | Action for a double tap. Only tiles with one delay single taps (~300 ms) |
| tile | `confirm` | `true`: the phone asks before running the tap action |
| tile | `pcHotkey` | Keyboard shortcut on the PC for the tap action, e.g. `["ctrl","alt","f1"]`. Phones keep it unchanged |
| tile | `onLabel`, `onIcon`, `onBg` | A toggle tile's look while on. All empty = outlined in the theme accent |
| tile | `live` | What the PC keeps up to date on the tile: `{"source":"now_playing"}`, `{"source":"var","name":"count","format":"Count: {count}"}`, `{"source":"script","shell":"powershell","code":"…","every":10}` (prints a label, or JSON `{"label","sub","icon","bg","fg","on"}`), or `{"source":"<plugin>.<status>","args":{…},"every":5}`. `every` 1-3600 s. Any label may also contain `{variable}` |
| page | `folder` | `true`: not reachable by swiping; opened by a `folder` action |
| page | `portrait` | Its own layout with the phone upright: `{"rows":5,"cols":3,"place":{TILE_ID:[row,col,rowSpan,colSpan]}}`. Tiles not in `place` are not shown upright. Arranged in the PC window |
| profile | `apps` | Exe names, e.g. `["obs64.exe"]`. The deck switches to this profile while one is in front on the PC. Microsoft Store apps are reported by their own exe, not `applicationframehost.exe` |
| profile | `titles` | Window titles, `*` = anything, e.g. `["*YouTube*"]`. Like `apps`, for the window in front |

Action types `folder` (`page`), `back`, `profile` (`profile`), `timer` (`seconds`, `vibrate`), `stopwatch` and
`counter` (`step`) are carried out by the phone and never sent to the PC. Tap starts or pauses a timer or stopwatch
and adds a step to a counter; a long press resets it.
For the types the PC runs (`multi`, `delay`, `text`, `script`, `window`, `system`, `toggle`), see [configuration.md](configuration.md).
Inside the editor, `activeProfile` means the profile being edited. On save, the phone writes back the profile marked "opens first".

### Live-data tiles

```jsonc
{ "id": "cpu", "row": 0, "col": 0, "label": "CPU",
  "widget": { "type": "gauge",        // gauge | bar | graph | value (also slider and clock, below)
              "metric": "cpu.usage",
              "max": 100,             // optional full scale; default = the metric's natural max, else automatic
              "warn": 70, "crit": 90, // optional: amber / red from here; crit < warn means "low is bad"
              "color": "",            // optional normal colour, "" = theme accent
              "span": 60 },           // graph: seconds shown (10-120)
  "action": { "type": "hotkey", "keys": ["ctrl", "shift", "esc"] } }   // optional, as for any tile
```

Two widgets need no metric:

```jsonc
"widget": { "type": "slider", "control": "volume" }       // volume | mic | brightness | app_volume (+ "app": "spotify.exe")
"widget": { "type": "clock", "format": "HH:mm" }          // HH:mm | HH:mm:ss | h:mm a | EEE d MMM; the phone's own time
```

A slider is dragged on the phone (across a wide tile, up a tall one); see `slide` and `tiles` above.

Metric keys:

| Source | Keys |
|---|---|
| psutil (always) | `cpu.usage`, `cpu.core.N`, `ram.usage`, `ram.used`, `swap.usage`, `disk.read`, `disk.write`, `disk.<drive>.usage`, `disk.<drive>.free` (drive = `C`, `D`…), `net.down`, `net.up`, `uptime`, `battery.level`, `battery.plugged` |
| NVIDIA (NVML) | `gpu.usage`, `gpu.mem.usage`, `gpu.mem.used`, `gpu.temp`, `gpu.power`, `gpu.clock`, `gpu.fan`, `gpu.encoder` (second GPU: `gpu1.*`). A key the GPU doesn't support is left out. |
| LibreHardwareMonitor | `cpu.temp`, `cpu.power`, `cpu.clock`; for AMD and Intel GPUs also the `gpu.*` keys above (NVML wins for NVIDIA) |

Units: `%`, `°C`, `W`, `MHz`, `B` (bytes), `B/s`, `s` (seconds). The phone scales bytes to KB/MB/GB.

PC-only settings in `server`: `vitals_interval_ms` (250-10000, default 1000), `lhm_url`
(default `http://127.0.0.1:8085/data.json`; `""` turns it off), `approve_phone_edits` (default true: edits from phones that
add runnable actions wait for approval) and `action_timeout` (5-3600 s, default 120: a press that runs longer is stopped).
Network speeds leave out VPN and virtual adapters, and drives plugged in later are picked up.

Tile ids must be unique across the whole file. Built-in action types are listed in
`pc/deskmat/actions/builtin.py`.

## The PC window's local API

The window is a web page served on `http://127.0.0.1:8766` (or a free port if that one is taken). It is separate from the phone's
server and never listens on the network. Every `/api` call needs the header `X-DeskMat-Key`, a random key made at each start and
handed to the window in the URL fragment. Requests with another `Host` are refused, so a website can't reach it.
It is internal and can change between versions; the routes are in `pc/deskmat/companion/server.py`.
