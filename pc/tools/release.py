"""For whoever publishes DeskMat: sets up and signs updates (see deskmat/core/updates.py).

Once, before the first public build:
    python tools/release.py init --repo owner/name --key C:\\safe\\place\\deskmat-update.key
For every release, after packaging/build.py:
    python tools/release.py sign --key C:\\safe\\place\\deskmat-update.key --setup ..\\dist\\DeskMat-1.0.0-Setup.exe
Then make a GitHub release and attach the setup program, update.json and update.json.sig.

Keep the key file private and backed up: with it, someone could publish an update that every
DeskMat accepts; without it, you can't publish updates any more.
"""
from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import json
import re
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]
CHANNEL = ROOT / "deskmat" / "update_channel.json"


def init(repo: str, key_path: Path, password: str) -> None:
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        sys.exit("--repo must look like owner/name")
    if key_path.exists():
        sys.exit(f"{key_path} already exists; not overwriting a key")
    if key_path.resolve().is_relative_to(ROOT.parent):
        sys.exit("Keep the key outside the project folder, so it can't be published by accident")
    key = Ed25519PrivateKey.generate()
    enc = ser.BestAvailableEncryption(password.encode()) if password else ser.NoEncryption()
    key_path.write_bytes(key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, enc))
    public = key.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    channel = {"repo": repo, "publicKey": base64.b64encode(public).decode()}
    CHANNEL.write_text(json.dumps(channel, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {key_path} (private, keep it safe) and {CHANNEL} (public, part of the source)")


def sign(key_path: Path, setup: Path, notes: str, password: str) -> None:
    m = re.fullmatch(r"DeskMat-(\d+\.\d+\.\d+)-Setup\.exe", setup.name)
    if not m:
        sys.exit("the setup program must be called DeskMat-x.y.z-Setup.exe")
    data = setup.read_bytes()
    try:
        key = ser.load_pem_private_key(key_path.read_bytes(), password.encode() if password else None)
    except (ValueError, TypeError):
        sys.exit("That password doesn't open the key")
    public = key.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)
    if base64.b64encode(public).decode() != json.loads(CHANNEL.read_text(encoding="utf-8"))["publicKey"]:
        sys.exit(f"This key doesn't belong to {CHANNEL.name}, so DeskMat would refuse the update")
    manifest = json.dumps({"version": m[1], "file": setup.name, "size": len(data),
                           "sha256": hashlib.sha256(data).hexdigest(), "notes": notes}, indent=2).encode()
    (setup.parent / "update.json").write_bytes(manifest)
    (setup.parent / "update.json.sig").write_bytes(base64.b64encode(key.sign(manifest)))
    print(f"Attach to the GitHub release: {setup.name}, update.json, update.json.sig")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init")
    i.add_argument("--repo", required=True)
    s = sub.add_parser("sign")
    s.add_argument("--setup", type=Path, required=True)
    s.add_argument("--notes", default="")
    for x in (i, s):
        x.add_argument("--key", type=Path, required=True)
    args = p.parse_args()
    if args.cmd == "init":
        pw = getpass.getpass("New password for the update key: ")
        if len(pw) < 6:
            sys.exit("Use at least 6 characters")
        if getpass.getpass("The same password again: ") != pw:
            sys.exit("The passwords are different. Nothing was made")
        init(args.repo, args.key, pw)
    else:
        pw = getpass.getpass("Password of the update key: ")
        sign(args.key, args.setup, args.notes, pw)
