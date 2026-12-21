<div align="center">

<img src="docs/images/logo.png" width="96" alt="DeskMat logo">

# DeskMat

**Your Android phone becomes a Stream Deck for Windows, with a private AI assistant built in.**

[![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0A84FF?logo=windows11&logoColor=white)](#requirements)
[![Android 7+](https://img.shields.io/badge/Android-7.0%2B-30D158?logo=android&logoColor=white)](#requirements)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-FFD60A?logo=python&logoColor=black)](pc/)
[![Kotlin · Compose](https://img.shields.io/badge/Kotlin-Jetpack%20Compose-BF5AF2?logo=kotlin&logoColor=white)](android/)
[![Local AI](https://img.shields.io/badge/AI-Ollama%20%C2%B7%20Qwen3--VL-FF453A)](#the-assistant)
[![License: MIT](https://img.shields.io/badge/License-MIT-8E8E93)](LICENSE)

[Features](#features) · [Screenshots](#screenshots) · [Quick start](#quick-start) · [The assistant](#the-assistant) ·
[How it works](#how-it-works) · [Workflows](#workflows) · [Development](#development) · [Docs](#documentation)

<img src="docs/images/hero.png" alt="DeskMat on two phones: live PC stats, a clock, a music card and app buttons" width="100%">

</div>

---

DeskMat turns a spare (or your everyday) Android phone into a touch control deck for your Windows PC: buttons that
open apps and sites, sliders for volume and brightness, live widgets for CPU, GPU and music, and a control panel for
the whole machine. On the PC, press **Ctrl+Space** (or say **"Hey buddy"**) and a small island at the top of the
screen does what you ask: *"open YouTube and play the first video"*, *"message Rahul on WhatsApp"*,
*"close Antigravity"*, in English, Hindi, Gujarati or Hinglish.

Everything runs on your own PC and phone. **No account, no cloud, no telemetry.**

## Features

<table>
<tr>
<td width="50%" valign="top">

### 📱 A deck on your phone
- **Buttons** that open apps, sites, files and folders, press shortcuts, type text, control media, windows and power
- **Sliders** for volume, per-app volume, microphone and screen brightness
- **Live widgets**: CPU, GPU, RAM, disks, network and battery as rings, gauges, bars and graphs
- **Now playing** card and a music island, with cover art and controls
- **Multi-action macros** with waits, variables and *if … then … else*
- **Pages, folders, a dock** and profiles that switch with the app in front
- **Tap, hold and double tap** can each do something different
- **Control panel**: Wi-Fi, Bluetooth, mic, sound output, brightness, sleep, restart, shut down (hold to confirm)

</td>
<td width="50%" valign="top">

### 🎙️ An assistant on your PC
- **Ctrl+Space**: tap to type, hold to talk; or wake it with **"Hey DeskMat" / "Hey buddy"**
- **Over 20 skills** done directly: open, switch, close, search, play the first result, WhatsApp, media, timers, power…
- **Understands the screen** with Windows UI Automation and a vision model when it has to
- **Asks first** before anything that can't be undone
- **Speaks** English, Hindi, Gujarati and Hinglish (Whisper on your PC)
- **Private**: a 2B model in Ollama on a 4 GB GPU; a cloud key is optional

</td>
</tr>
<tr>
<td width="50%" valign="top">

### 🖥️ A Windows app to set it up
- A **live preview** of the phone, held upright or sideways
- **Drag, drop and resize** buttons; an iPhone-style inspector for everything else
- Change a button's **link or app in one field**
- **Pin it to the taskbar**: its own window and icon, a dark title bar
- **Plugins**: OBS, Spotify, Teams/Zoom/Discord mute, Philips Hue, Twitch, Home Assistant, web requests

</td>
<td width="50%" valign="top">

### 🔒 Safe by design
- **TLS everywhere**, certificate pinned at pairing; a 6-digit one-time code
- **Per-phone permissions**: press and edit, press only, no programs or scripts, look only
- **Risky edits wait** for your approval on the PC
- **History** of every press, and *Stop everything*
- Works over **USB** or your **own Wi-Fi** only

</td>
</tr>
</table>

## Screenshots

<table>
<tr>
<td align="center" width="25%"><img src="docs/images/phone-home.png" alt="Home page: PC stats, clock, music card and apps"><br><sub><b>Home</b> · live stats, clock, music</sub></td>
<td align="center" width="25%"><img src="docs/images/phone-more.png" alt="Second page: wide buttons, a volume slider, apps and a folder"><br><sub><b>More</b> · wide buttons, slider, folder</sub></td>
<td align="center" width="50%"><img src="docs/images/editor.png" alt="The Windows app: the deck preview and the button inspector"><br><sub><b>Windows app</b> · preview and inspector</sub></td>
</tr>
</table>

<p align="center"><img src="docs/images/assistant.png" alt="The assistant island: listening, the steps it took, and asking before sending a message" width="100%"></p>

<p align="center"><img src="docs/images/assistant-settings.png" alt="The Assistant page in the Windows app" width="80%"><br><sub>The Assistant page: island, voice, languages, the AI, routines and history</sub></p>

## Quick start

### For users

1. **Install on the PC.** Download `DeskMat-…-Setup.exe` from [Releases](../../releases/latest) and run it.
   (Windows may say *unknown publisher*: **More info → Run anyway**.)
2. **Install on the phone.** In the DeskMat window: **Phones → Install the app on the phone** (USB debugging), or
   install `DeskMat-….apk` yourself.
3. **Pair.** Click **Pair a phone**, open DeskMat on the phone and scan the QR code. Your deck appears.
4. **Optional: the AI.** Install [Ollama](https://ollama.com), then run `scripts\start-assistant.ps1` once.
   Press **Ctrl+Space** anywhere.

### From source (one script)

```powershell
git clone <this repo> DeskMat
cd DeskMat
powershell -ExecutionPolicy Bypass -File scripts\build-and-install.ps1
```

It builds both apps, installs them, puts the phone app on a connected phone, readies the AI and opens the window.
Needs [Python 3.12](https://www.python.org), [Android Studio](https://developer.android.com/studio) (for its SDK and Java)
and [Inno Setup 6](https://jrsoftware.org/isdl.php).

## The assistant

| You say or type | What happens |
|---|---|
| *open YouTube and play the first video* | Opens YouTube, picks the first real video (not a Short) by its link, clicks it |
| *search flipkart for running shoes* | Opens Flipkart's own search, not a Google search |
| *message Rahul on WhatsApp: running late* | Finds the chat, types the message, **asks** before sending |
| *close Antigravity* | Closes the window whose name sounds like it; asks if it isn't sure |
| *open ERP* | Opens your own DeskMat button called "IITJ ERP" |
| *open resume in the Downloads folder* | Opens the file in File Explorer |
| *volume 30* · *dim the screen* · *timer 10 minutes* | Done at once, no AI needed |
| *what's on my screen?* | Describes the screen with the vision model |

**Setup**

1. Install [Ollama](https://ollama.com).
2. Run `scripts\start-assistant.ps1`. Once, it downloads `qwen3-vl:2b-instruct` (about 2 GB) and tunes Ollama for a
   4 GB GPU (one model at a time, 8-bit context cache, flash attention).
3. Press **Ctrl+Space**. The speech model (Whisper *small*, about 480 MB) downloads the first time you talk.
4. Optional, in **DeskMat → Assistant**: switch on *"Hey DeskMat" / "Hey buddy"*, pick your languages, add names it
   should know, or add a cloud key (Groq, Gemini, OpenAI, OpenRouter) instead of the local model.

After that it starts with Windows on its own; run the script again only after Ollama was closed or a game took the GPU.

## How it works

```mermaid
flowchart LR
    subgraph Phone["📱 Android app · Kotlin, Jetpack Compose"]
        Deck[Deck · widgets · control panel]
    end
    subgraph PC["🖥️ DeskMat on Windows · Python asyncio"]
        Server[Phone server<br/>TLS WebSocket :8765]
        Actions[Actions and plugins]
        Vitals[Live PC data]
        Window[DeskMat window<br/>WebView2 · :8766 local only]
        Island[Island · Ctrl+Space<br/>Qt or WebView2]
        Assistant[Assistant]
    end
    Ollama[(Ollama<br/>Qwen3-VL 2B)]
    Deck <-- "USB (adb reverse) or Wi-Fi<br/>pinned TLS, per-phone token" --> Server
    Server --> Actions
    Vitals --> Server
    Window --> Actions
    Island --> Assistant
    Assistant --> Actions
    Assistant <--> Ollama
```

**The assistant's pipeline.** Each step is cheaper than the next, so most requests never reach the AI:

```mermaid
flowchart LR
    Voice["🎙️ Whisper<br/>base.en + small"] --> Text
    Keys["⌨️ Ctrl+Space"] --> Text
    Text[Request] --> Matcher["Rules<br/>(matcher)"]
    Matcher -- known --> Skills
    Matcher -- unknown --> Router["Small router prompt<br/>Qwen3-VL in Ollama"]
    Router -- "1 to 3 skill steps" --> Review["Grounding check<br/>names must be on screen or said"]
    Review --> Skills["Over 20 skills<br/>names list · results picking · UI Automation"]
    Skills --> Ask{"Can't be undone?"}
    Ask -- yes --> Confirm["Asks you first"]
    Ask -- no --> Done["✓ Island shows the steps"]
    Confirm --> Done
```

- **Names** (`assistant/names.py`): about 90 sites and apps, Indian ones first, matched by spelling *and* sound, so
  Whisper's "antiquity" still finds Antigravity.
- **Results** (`assistant/results.py`): picks the n-th result by its link: a YouTube video vs a Short, a Google
  result in the main column, a shop's product page.
- **Screen** (`assistant/screen.py`): Windows UI Automation for buttons, chats, tabs and the address bar; the vision
  model only to look or point, and every point is checked against the screen.
- **Safety** (`assistant/safety.py`): anything that sends, deletes, closes or powers off asks first, by the control's
  name rather than by what the model thinks it does.

## Workflows

### Daily use
DeskMat starts with Windows (tray icon by the clock). The phone finds the PC on Wi-Fi or over USB. **Ctrl+Space** or
*"Hey buddy"* for the assistant; click the tray icon (or the pinned taskbar icon) for the window.

### Change your deck
- **On the PC**: DeskMat window → **Deck**. Click a button to edit it; drag to move; pull the corner to resize.
- **On the phone**: long-press a button → **Edit Button**. The link or app is the first field.

### Build and install a new version
```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-and-install.ps1           # everything
powershell -ExecutionPolicy Bypass -File scripts\build-and-install.ps1 -NoPhone  # PC only
powershell -ExecutionPolicy Bypass -File scripts\build-and-install.ps1 -SkipBuild # install what's in dist\
```
Your deck, pairing and settings live in `%APPDATA%\DeskMat` and are never touched.

### Develop
```powershell
powershell -ExecutionPolicy Bypass -File scripts\run.ps1        # menu: run from source, phone, tests, build
powershell -ExecutionPolicy Bypass -File scripts\run.ps1 pc     # run the PC app from source
powershell -ExecutionPolicy Bypass -File scripts\run.ps1 test   # PC and Android tests
```

### Release
```powershell
powershell -ExecutionPolicy Bypass -File scripts\release\make-keys.ps1 -Repo owner/name   # once
powershell -ExecutionPolicy Bypass -File scripts\release\release.ps1 -Notes "What changed"
```
See [docs/development.md](docs/development.md) for signing and update channels.

## Scripts

| Script | What it does |
|---|---|
| `scripts\build-and-install.ps1` | Build both apps, install them, set up the AI, open the window |
| `scripts\start-assistant.ps1` | Ollama ready on the GPU (model downloaded once), DeskMat restarted · `-Source` · `-Check` |
| `scripts\run.ps1` | Developer menu: run from source, install on the phone, tests, build |
| `scripts\usb-connect.ps1` | Set up the USB tunnel by hand (DeskMat normally does it) |
| `scripts\tools\ai-check.ps1` | Check Whisper, the vision model, screen reading and the router on this PC |
| `scripts\tools\check-vision.ps1` | Check that the vision model really sees pictures |
| `scripts\tools\test-assistant.ps1` | Try the assistant in a terminal; batch of sample commands |
| `scripts\tools\test-skills.ps1` | Each skill asked for in words, checked on the real screen |
| `scripts\tools\voice-test.ps1` | Read 14 sentences; scores speech models on your voice |
| `scripts\tools\cleanup-models.ps1` | Lists speech and AI models, removes unused ones (asks first) |
| `scripts\tools\use-iphone-layout.ps1` | Switch your deck to the iPhone-style layout (saves the old one) |
| `scripts\release\*.ps1` | Signing keys and signed releases |

## Requirements

| | Minimum | Notes |
|---|---|---|
| **PC** | Windows 10 or 11, 64-bit | WebView2 (built into Windows 11) |
| **Phone** | Android 7.0 (API 24) | USB debugging or the same Wi-Fi |
| **AI (optional)** | 4 GB NVIDIA GPU recommended | Tested on an RTX 3050 Laptop (4 GB); runs on the CPU too, slower |
| **Build** | Python 3.12, Android Studio, Inno Setup 6 | Node.js 22 for the window's tests |

## Project structure

```
DeskMat/
├── android/                 Phone app (Kotlin, Jetpack Compose)
│   └── app/src/main/java/dev/deskmat/
│       ├── ui/deck/         Deck, widgets, music island, control panel
│       ├── ui/editor/       On-phone editor (button inspector, action editor)
│       └── data/            Connection (TLS WebSocket), models, storage
├── pc/                      PC app (Python)
│   ├── deskmat/
│   │   ├── server/          Phone server, pairing, discovery, USB
│   │   ├── actions/         What buttons do (apps, keys, media, windows, scripts…)
│   │   ├── assistant/       Matcher, router, skills, names, results, screen, safety
│   │   ├── voice/           Whisper, wake word
│   │   ├── island/          The Ctrl+Space island (Qt or WebView2)
│   │   ├── companion/       The DeskMat window (web UI + WebView2 host)
│   │   ├── platform/        Windows: UI Automation, windows, audio, keys
│   │   ├── plugins/         Bundled plugins (OBS, Spotify, Hue…)
│   │   └── vitals/          CPU, GPU, RAM, disks, network, battery
│   ├── tests/               pytest (Python) + node:test (window)
│   ├── tools/               Pretend phone, assistant eval, skill runner, release signing
│   └── packaging/           PyInstaller + Inno Setup
├── scripts/                 PowerShell: build, install, assistant, tools, release
├── design/                  Logo, prototypes and the art pipeline
└── docs/                    Protocol, configuration, plugins, development
```

## Development

```powershell
cd pc
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-dev.txt
python -m deskmat --no-tray --dry-run      # dry run: logs actions instead of doing them
python -m pytest -q                         # PC tests
ruff check deskmat tests tools packaging    # lint

cd ..\android
.\gradlew testDebugUnitTest                 # Android unit tests
.\gradlew installDebug                      # install on a plugged-in phone
```

`pc\tools\sim_phone.py` is a pretend phone for testing without one, and `pc\tools\eval_assistant.py` scores the
assistant on sample requests with your real model. GitHub Actions runs the Python, Node and Android tests on every push.

## Troubleshooting

| Problem | Fix |
|---|---|
| The phone can't connect over Wi-Fi | DeskMat → Phones → allow Wi-Fi (Windows asks once for the firewall); same network |
| The assistant says the AI isn't running | Run `scripts\start-assistant.ps1` |
| Replies are slow | A game or editor took the GPU: close it and run `scripts\start-assistant.ps1` |
| It mishears names | DeskMat → Assistant → *Names it should know* |
| Island says "Starting…" | It switches to the web island by itself; see `%APPDATA%\DeskMat\logs\island.log` |
| Anything else | Logs: `%APPDATA%\DeskMat\logs\deskmat.log` |

## Documentation

- [docs/protocol.md](docs/protocol.md): how the phone and the PC talk
- [docs/configuration.md](docs/configuration.md): every action and setting in `config.json`
- [docs/plugins.md](docs/plugins.md): write your own plugin in Python
- [docs/development.md](docs/development.md): building, signing and releasing
- [SECURITY.md](SECURITY.md): the security model

## Credits

Brand logos: [Simple Icons](https://simpleicons.org) (CC0; trademarks of their owners) · 3D icons:
[Microsoft Fluent Emoji](https://github.com/microsoft/fluentui-emoji) (MIT) · Symbols:
[Material Symbols](https://fonts.google.com/icons) (Apache 2.0) · Speech:
[faster-whisper](https://github.com/SYSTRAN/faster-whisper) · AI: [Ollama](https://ollama.com) with
[Qwen3-VL](https://github.com/QwenLM/Qwen3-VL).

## License

[MIT](LICENSE) © DeskMat contributors
