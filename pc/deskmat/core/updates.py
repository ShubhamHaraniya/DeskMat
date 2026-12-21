"""Updates from GitHub releases, signed by whoever publishes DeskMat.

A build can update itself only if it was made with deskmat/update_channel.json, which names the
repository and the publisher's public key (tools/release.py writes it). A release carries
update.json (version, file, size, SHA-256) and update.json.sig, an Ed25519 signature over it. So
neither GitHub nor anyone on the network can slip in another program: without the publisher's
private key the signature doesn't match, and nothing is run.

DeskMat contacts GitHub only when you press "Check now" or switch on automatic checks.
"""
from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import re
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .. import __version__

log = logging.getLogger(__name__)

CHANNEL_FILE = Path(__file__).resolve().parent.parent / "update_channel.json"
MAX_SETUP = 300 * 1024 * 1024
FILE_RE = re.compile(r"^[A-Za-z0-9._-]{1,80}\.exe$")


class UpdateError(Exception):
    """The message is shown in the window."""


def parse_version(text: str) -> tuple[int, ...]:
    m = re.fullmatch(r"v?(\d{1,5})\.(\d{1,5})\.(\d{1,5})", str(text))
    if not m:
        raise UpdateError(f"'{text}' is not a version number")
    return tuple(int(x) for x in m.groups())


@dataclass(frozen=True)
class Update:
    version: str
    notes: str
    file: str
    url: str
    size: int
    sha256: str
    page: str


class Updater:
    def __init__(self, folder: Path, channel_file: Path = CHANNEL_FILE, api: str = "https://api.github.com",
                 current: str = __version__):
        self.folder = Path(folder)
        self.api = api
        self.current = current
        self.available: Update | None = None
        self.repo, self._key = None, None
        try:
            c = json.loads(Path(channel_file).read_text(encoding="utf-8"))
            if not re.fullmatch(r"[\w.-]+/[\w.-]+", c["repo"]):
                raise ValueError("bad repo")
            self._key = Ed25519PublicKey.from_public_bytes(base64.b64decode(c["publicKey"]))
            self.repo = c["repo"]
        except FileNotFoundError:
            pass
        except (ValueError, KeyError, TypeError) as e:
            log.error("update_channel.json is damaged, updates are off: %s", e)

    @property
    def supported(self) -> bool:
        return self.repo is not None

    def _get(self, url: str, limit: int) -> bytes:
        if not url.startswith(("https://", self.api)):
            raise UpdateError("the release has an unsafe download address")
        curl = _windows_curl()
        if curl:
            return self._curl(curl, url, limit)
        req = urllib.request.Request(url, headers={"User-Agent": "DeskMat", "Accept": "*/*"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read(limit + 1)
        except (OSError, ValueError) as e:
            raise UpdateError(f"can't reach GitHub: {getattr(e, 'reason', e)}") from e
        if len(data) > limit:
            raise UpdateError("the download is larger than expected")
        return data

    def _curl(self, curl: str, url: str, limit: int) -> bytes:
        """Windows' own downloader. It checks certificates like Windows does; Python only knows the root
        certificates that happen to be stored on this PC already, which is not always enough for GitHub."""
        protocols = "=https" if self.api.startswith("https://") else "=http"
        try:
            r = subprocess.run(
                [curl, "-q", "--silent", "--show-error", "--fail", "--location", "--max-redirs", "5",
                 "--proto", protocols, "--proto-redir", protocols, "--connect-timeout", "20", "--max-time", "900",
                 "--speed-limit", "1000", "--speed-time", "30", "--max-filesize", str(limit),
                 "--user-agent", "DeskMat", "--url", url],
                capture_output=True, timeout=920, creationflags=0x08000000)     # CREATE_NO_WINDOW
        except (OSError, subprocess.SubprocessError) as e:
            raise UpdateError(f"can't reach GitHub: {e}") from e
        if r.returncode == 63 or len(r.stdout) > limit:
            raise UpdateError("the download is larger than expected")
        if r.returncode:
            raise UpdateError(f"can't reach GitHub: {r.stderr.decode('utf-8', 'replace').strip()[:200]}")
        return r.stdout

    def check(self) -> Update | None:
        """The newer version, if there is one. Raises UpdateError when the release isn't trustworthy."""
        if not self.supported:
            raise UpdateError("this build has no update source")
        try:
            rel = json.loads(self._get(f"{self.api}/repos/{self.repo}/releases/latest", 2_000_000))
            assets = {a["name"]: a["browser_download_url"] for a in rel["assets"]}
            manifest = self._get(assets["update.json"], 100_000)
            signature = base64.b64decode(self._get(assets["update.json.sig"], 1000))
            self._key.verify(signature, manifest)
            m = json.loads(manifest)
            file = m["file"]
            if not FILE_RE.match(file) or not 0 < int(m["size"]) <= MAX_SETUP:
                raise UpdateError("the release is damaged")
            found = Update(m["version"], str(m.get("notes", ""))[:4000], file, assets[file], int(m["size"]),
                           str(m["sha256"]).lower(), f"https://github.com/{self.repo}/releases/latest")
        except InvalidSignature as e:
            raise UpdateError("the release is not signed by DeskMat's publisher, so it was ignored") from e
        except (KeyError, ValueError, TypeError) as e:
            raise UpdateError("the latest release has no update for this app") from e
        self.available = found if parse_version(found.version) > parse_version(self.current) else None
        return self.available

    def download(self) -> Path:
        u = self.available
        if u is None:
            raise UpdateError("there is no update to install")
        data = self._get(u.url, u.size)
        if len(data) != u.size or hashlib.sha256(data).hexdigest() != u.sha256:
            raise UpdateError("the download is damaged, so it was not installed")
        self.folder.mkdir(parents=True, exist_ok=True)
        for old in self.folder.glob("*.exe"):
            old.unlink(missing_ok=True)
        path = self.folder / u.file
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        os.replace(tmp, path)
        return path


def _windows_curl() -> str | None:
    if sys.platform != "win32":
        return None
    path = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
    return str(path) if path.is_file() else None


def installed_by_setup() -> bool:
    """False for the portable zip and when running from source: those are updated by hand."""
    return bool(getattr(sys, "frozen", False)) and Path(sys.executable).with_name("unins000.exe").is_file()


def run_setup(path: Path) -> None:
    """The setup closes this DeskMat, replaces it and starts the new one."""
    subprocess.Popen([str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RESTARTAPP",
                      f"/DIR={Path(sys.executable).parent}"], close_fds=True)
