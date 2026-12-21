"""Keeps `adb reverse tcp:PORT tcp:PORT` applied to every phone plugged in over USB.

With the reverse tunnel, the phone connects to its own 127.0.0.1:PORT and adb carries
the traffic over the cable to this PC. The watcher re-applies it whenever the phone is
re-plugged, the adb server restarts, or the PC wakes from sleep.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

log = logging.getLogger(__name__)

# The first command after a restart also starts adb's background service, which can take several seconds.
# Cutting that off kills the service too, and the next try would start from zero again.
ADB_TIMEOUT = 60.0
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW


PLATFORM_TOOLS_URL = "https://dl.google.com/android/repository/platform-tools-latest-windows.zip"
PLATFORM_TOOLS_LICENSE = "https://developer.android.com/studio/releases/platform-tools"
MAX_ZIP = 80 * 1024 * 1024
_extra_dirs: list[str] = []      # DeskMat's own copy of platform-tools, once downloaded


def use_tools_dir(folder: Path) -> None:
    if str(folder) not in _extra_dirs:
        _extra_dirs.append(str(folder))


def find_adb(configured: str = "") -> str | None:
    candidates = []
    if configured:
        candidates.append(configured)
    candidates += [str(Path(d) / "adb") for d in _extra_dirs]
    found = shutil.which("adb")
    if found:
        candidates.append(found)
    for env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(env):
            candidates.append(str(Path(os.environ[env]) / "platform-tools" / "adb"))
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA", "")
        candidates += [
            str(Path(local) / "Android" / "Sdk" / "platform-tools" / "adb.exe"),
            r"C:\platform-tools\adb.exe",
            r"C:\platform-tools\platform-tools\adb.exe",      # "Extract all" makes a folder in a folder
            r"C:\Android\platform-tools\adb.exe",
        ]
    for c in candidates:
        p = Path(c)
        for variant in (p, p.with_suffix(".exe"), p / "adb.exe", p / "adb"):     # a folder is fine too
            if variant.is_file():
                return str(variant)
    return None


class AdbReverseWatcher:
    def __init__(self, port: int, adb_path: str = "", interval: float = 3.0):
        self.port = port
        self.interval = interval
        self.adb_path = adb_path
        self.adb = find_adb(adb_path)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.devices: list[str] = []
        self.status = "adb not found" if not self.adb else "waiting for phone"

    def start(self) -> None:
        if not self.adb:
            log.warning("adb not found: USB needs Android platform-tools in C:\\platform-tools, "
                        "or the path to adb in Settings. Still looking.")
        else:
            log.info("Using adb at %s", self.adb)
        self._thread = threading.Thread(target=self._loop, name="adb-reverse", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self, *args: str, timeout: float = ADB_TIMEOUT) -> str:
        res = subprocess.run(
            [self.adb, *args],
            capture_output=True, text=True, timeout=timeout, creationflags=_NO_WINDOW,
        )
        return res.stdout + res.stderr

    def install(self, apk: Path) -> str:
        """Installs or updates the phone app on the plugged-in phone. Returns "" or what went wrong."""
        if not self.adb:
            return "adb was not found. Extract Android platform-tools to C:\\platform-tools, then try again in a few seconds"
        if len(self.devices) != 1:
            return "Plug in one phone with USB debugging on" if not self.devices else "Unplug all phones but one"
        try:
            out = self._run("-s", self.devices[0], "install", "-r", str(apk), timeout=180)
        except subprocess.TimeoutExpired:
            return "The phone didn't answer. Unlock it, allow the installation and try again"
        log.info("adb install: %s", out.strip()[-300:])
        if "Success" in out:
            return ""
        if "UPDATE_INCOMPATIBLE" in out:
            return "The DeskMat on the phone was built with another key. Uninstall it there, then try again and pair anew"
        if "VERSION_DOWNGRADE" in out:
            return "The phone already has a newer version"
        if "USER_RESTRICTED" in out:
            return "The phone refused. Switch on 'Install via USB' in its Developer options"
        return f"The phone refused: {out.strip()[-200:]}"

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.tick()
            except subprocess.TimeoutExpired:
                self._failed("adb doesn't answer. Unplug the phone and plug it in again, or restart the PC")
            except (subprocess.SubprocessError, OSError) as e:
                self._failed(f"adb error: {e}")
            self._stop.wait(self.interval)

    def _failed(self, status: str) -> None:
        if status != self.status:       # once, not every few seconds
            log.warning("%s", status)
        self.status = status
        self.devices = []

    def tick(self) -> None:
        if not self.adb:
            self.adb = find_adb(self.adb_path)
            if not self.adb:
                return
            log.info("Found adb at %s", self.adb)
            self.status = "waiting for phone"
        out = self._run("devices")
        serials = [ln.split("\t")[0] for ln in out.splitlines() if ln.endswith("\tdevice")]
        unauthorized = [ln.split("\t")[0] for ln in out.splitlines() if ln.endswith("\tunauthorized")]
        if unauthorized and not serials:
            self.status = "phone connected but USB debugging not allowed yet (check the phone)"
        rule = f"tcp:{self.port}"
        for serial in serials:
            current = self._run("-s", serial, "reverse", "--list")
            if rule not in current:
                result = self._run("-s", serial, "reverse", rule, rule)
                log.info("adb reverse %s on %s: %s", rule, serial, result.strip() or "ok")
        if serials != self.devices:
            log.info("USB phones: %s", ", ".join(serials) or "none")
        self.devices = serials
        if serials:
            self.status = f"USB tunnel active ({len(serials)} phone{'s' if len(serials) > 1 else ''})"
        elif not unauthorized:
            self.status = "waiting for phone"


# ---- getting adb, and pairing over Wi-Fi (Android 11+ "Wireless debugging") -----------------------
def download_platform_tools(dest: Path, fetch=None) -> str:
    """Downloads Google's Android SDK Platform-Tools for Windows into dest (only when the user asks for it
    in the PC window). Returns the path of adb. fetch(url, limit) -> bytes is for tests."""
    import io
    import shutil
    import zipfile
    data = (fetch or _fetch)(PLATFORM_TOOLS_URL, MAX_ZIP)
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise RuntimeError("the download is damaged, try again") from e
    total = sum(i.file_size for i in z.infolist())
    if total > 4 * MAX_ZIP or "platform-tools/adb.exe" not in z.namelist():
        raise RuntimeError("the download doesn't look like Android platform-tools")
    tmp = Path(str(dest) + ".part")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    for info in z.infolist():
        parts = Path(info.filename).parts
        if info.is_dir() or not parts or parts[0] != "platform-tools" or ".." in parts:
            continue
        target = tmp.joinpath(*parts[1:])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(z.read(info))
    shutil.rmtree(dest, ignore_errors=True)
    tmp.rename(dest)
    use_tools_dir(dest)
    return str(dest / "adb.exe")


def _fetch(url: str, limit: int) -> bytes:
    if sys.platform == "win32":
        curl = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
        if curl.is_file():
            r = subprocess.run([str(curl), "-q", "--silent", "--show-error", "--fail", "--location", "--proto", "=https",
                                "--max-filesize", str(limit), "--max-time", "600", "--url", url],
                               capture_output=True, timeout=620, creationflags=_NO_WINDOW)
            if r.returncode:
                raise RuntimeError(f"can't download from Google: {r.stderr.decode('utf-8', 'replace').strip()[:200]}")
            return r.stdout
    import urllib.request
    with urllib.request.urlopen(url, timeout=60) as resp:     # noqa: S310 - fixed https URL
        data = resp.read(limit + 1)
    if len(data) > limit:
        raise RuntimeError("the download is larger than expected")
    return data


_HOST_PORT = __import__("re").compile(r"^[A-Za-z0-9.:\[\]-]{3,80}:\d{2,5}$")


def wireless(adb: str | None, op: str, address: str, code: str = "") -> str:
    """op "pair": adb pair <ip:port> <6-digit code> (Wireless debugging > Pair device with pairing code);
    op "connect": adb connect <ip:port> (the address shown at the top of Wireless debugging).
    Returns adb's answer, or raises RuntimeError with a readable message."""
    if not adb:
        raise RuntimeError("adb was not found. Get it first (Phones > Set up USB)")
    address = address.strip()
    if not _HOST_PORT.match(address):
        raise RuntimeError("enter the address the phone shows, like 192.168.1.20:37099")
    if op == "pair":
        code = code.strip()
        if not (code.isdigit() and len(code) == 6):
            raise RuntimeError("the pairing code has 6 digits")
        args = ["pair", address, code]
    elif op == "connect":
        args = ["connect", address]
    else:
        raise RuntimeError("unknown step")
    try:
        r = subprocess.run([adb, *args], capture_output=True, text=True, timeout=30, creationflags=_NO_WINDOW)
    except subprocess.TimeoutExpired as e:
        raise RuntimeError("the phone didn't answer. Check that it is on the same Wi-Fi") from e
    out = (r.stdout + r.stderr).strip()
    ok = ("Successfully paired" in out) if op == "pair" else ("connected to" in out and "cannot" not in out)
    if not ok:
        raise RuntimeError(out[-200:] or "adb gave no answer")
    log.info("adb %s %s: %s", op, address, out[-200:])
    return out[-200:]
