# PyInstaller recipe, normally run by packaging/build.py
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

PC = Path(SPECPATH).parent
PKG = PC / "deskmat"
BUILD = PC / "packaging" / "build"

# Plugins are loaded from source and may import anything from Python's standard library, so all of
# it is included, not only what DeskMat uses itself.
SKIP = {"antigravity", "this", "idlelib", "tkinter", "turtle", "turtledemo", "test", "lib2to3", "ensurepip", "venv",
        "pydoc_data", "curses", "distutils", "msilib",
        "ossaudiodev", "syslog", "spwd", "nis", "crypt", "grp", "pwd", "pty", "tty", "termios", "fcntl", "resource",
        "readline", "posix"}
hidden = [m for m in sys.stdlib_module_names if m not in SKIP and not m.startswith("_")]
for m in ("asyncio", "collections", "concurrent", "ctypes", "email", "encodings", "html", "http", "importlib",
          "json", "logging", "multiprocessing", "sqlite3", "unittest", "urllib", "wsgiref", "xml", "xmlrpc", "zoneinfo"):
    hidden += collect_submodules(m, filter=lambda n: ".test" not in n)
hidden += collect_submodules("deskmat") + collect_submodules("aiohttp") + ["pystray._win32", "comtypes.stream"]
try:                                   # "now playing" tiles (Windows media sessions); optional
    import winrt  # noqa: F401
    hidden += collect_submodules("winrt")
except ImportError:
    print("winrt is not installed: the build will have no 'now playing' tiles")

binaries = []
datas = []
# The island (pywebview), voice (faster-whisper, its VAD model, ctranslate2, PortAudio) and screen reading.
for pkg in ("webview", "faster_whisper", "_sounddevice_data", "onnxruntime"):
    try:
        datas += collect_data_files(pkg)
        binaries += collect_dynamic_libs(pkg)
        hidden += collect_submodules(pkg) if pkg in ("webview", "faster_whisper") else []
    except Exception as e:  # noqa: BLE001 - optional: the build still works without voice
        print(f"{pkg} is not installed: {e}")
for pkg in ("ctranslate2", "tokenizers", "uiautomation"):
    try:
        binaries += collect_dynamic_libs(pkg)
        datas += collect_data_files(pkg)
    except Exception as e:  # noqa: BLE001
        print(f"{pkg} is not installed: {e}")
hidden += ["PySide6.QtSvg", "PySide6.QtWidgets", "uiautomation", "sounddevice", "clr", "clr_loader", "pythonnet", "proxy_tools", "bottle"]

datas += [(str(PKG / "companion" / "web"), "deskmat/companion/web"),
         (str(PKG / "plugins" / "bundled" / "*.py"), "deskmat/plugins/bundled"),
         (str(PKG / "assistant" / "apps.json"), "deskmat/assistant"),
         (str(BUILD / "licenses"), "licenses")]
if (PKG / "update_channel.json").is_file():
    datas.append((str(PKG / "update_channel.json"), "deskmat"))
for apk in sorted((PC.parent / "dist").glob("DeskMat-*.apk"))[-1:]:
    datas.append((str(apk), "phone"))

a = Analysis([str(PC / "deskmat_tray.pyw")], pathex=[str(PC)], datas=datas, binaries=binaries, hiddenimports=hidden,
             excludes=["tkinter", "idlelib", "turtle", "turtledemo", "test", "lib2to3", "ensurepip", "venv"] + ["pytest", "PIL.ImageTk",
                       "torch", "tensorflow", "matplotlib", "scipy", "pandas"], noarchive=False)
exe = EXE(PYZ(a.pure), a.scripts, [], exclude_binaries=True, name="DeskMat", console=False, upx=False,
          icon=str(BUILD / "deskmat.ico"), version=str(BUILD / "version.txt"))
COLLECT(exe, a.binaries, a.datas, name="DeskMat", upx=False)
