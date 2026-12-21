"""Builds the Windows app into ../dist: a portable zip and, when Inno Setup 6 is there, a setup program.

    pip install -r requirements-build.txt
    python packaging/build.py [--iscc "C:\\path\\ISCC.exe"]
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path

PC = Path(__file__).resolve().parents[1]
BUILD = PC / "packaging" / "build"
DIST = PC.parent / "dist"
sys.path.insert(0, str(PC))

from deskmat import __version__  # noqa: E402
from deskmat.tray.tray import make_icon_image  # noqa: E402

VERSION_INFO = """VSVersionInfo(ffi=FixedFileInfo(filevers={v}, prodvers={v}, mask=0x3f, flags=0x0, OS=0x40004,
  fileType=0x1, subtype=0x0, date=(0, 0)), kids=[
  StringFileInfo([StringTable('040904B0', [
    StringStruct('FileDescription', 'DeskMat'), StringStruct('ProductName', 'DeskMat'),
    StringStruct('FileVersion', '{s}'), StringStruct('ProductVersion', '{s}'),
    StringStruct('OriginalFilename', 'DeskMat.exe'), StringStruct('LegalCopyright', 'MIT License')])]),
  VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"""


def _names(requirements) -> list[str]:
    return [re.split(r"[<>=!~\[; (]", r.strip())[0] for r in requirements
            if r.strip() and not r.strip().startswith("#") and "extra ==" not in r]


def collect_licenses(out: Path) -> None:
    """The licences of the packages that end up inside the program."""
    out.mkdir(parents=True)
    shutil.copy(PC.parent / "LICENSE", out / "DeskMat.txt")
    python = Path(sys.base_prefix) / "LICENSE.txt"
    if python.is_file():
        shutil.copy(python, out / "Python.txt")
    todo = _names((PC / "requirements.txt").read_text().splitlines())
    seen = set()
    while todo:
        name = todo.pop().lower().replace("_", "-")
        if name in seen:
            continue
        seen.add(name)
        try:
            dist = metadata.distribution(name)
        except metadata.PackageNotFoundError:     # needed on other systems only
            continue
        todo += _names(dist.requires or [])
        files = [Path(dist.locate_file(f)) for f in dist.files or []
                 if re.search(r"licen[cs]e|copying|notice", f.name, re.I) and f.suffix not in (".py", ".pyc")]
        m = dist.metadata
        head = "\n".join([f"{m['Name']} {dist.version}", m.get("License-Expression") or m.get("License") or "",
                          m.get("Home-page") or "; ".join(m.get_all("Project-URL") or []), "", ""])
        body = "\n\n".join(f.read_text("utf-8", "replace") for f in files if f.is_file())
        (out / f"{name}.txt").write_text(head + body, encoding="utf-8")


def qt_fix_env() -> dict:
    """PyInstaller asks Qt for its plugins and libraries in helper processes. Under Anaconda's Python those fail with
    "DLL load failed while importing QtCore" (conda's icuuc.dll, see deskmat/qtload.py), and the build then leaves
    Qt's plugins out, so the installed app's island can't use Qt. A sitecustomize.py, for the build only, runs
    qtload.preload() first in every Python the build starts."""
    fix = BUILD / "qtfix"
    fix.mkdir(parents=True, exist_ok=True)
    (fix / "sitecustomize.py").write_text(
        "# Written by packaging/build.py, for the build only (see qt_fix_env there).\n"
        "try:\n"
        "    import sys\n"
        f"    sys.path.insert(0, {str(PC)!r})\n"
        "    from deskmat.qtload import preload\n"
        "    preload()\n"
        "    sys.path.remove(sys.path[0])\n"
        "except Exception:\n"
        "    pass\n", encoding="utf-8")
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(fix), env.get("PYTHONPATH", "")) if p)
    return env


def find_iscc(given: str | None) -> str | None:
    places = [given, shutil.which("ISCC")] + [
        str(Path(os.environ[v]) / sub / "Inno Setup 6" / "ISCC.exe")
        for v, sub in (("ProgramFiles(x86)", ""), ("ProgramFiles", ""), ("LOCALAPPDATA", "Programs"))
        if v in os.environ]
    return next((p for p in places if p and Path(p).is_file()), None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--iscc", help="path to Inno Setup's ISCC.exe")
    a = ap.parse_args()
    shutil.rmtree(BUILD, ignore_errors=True)
    BUILD.mkdir(parents=True)
    DIST.mkdir(exist_ok=True)
    make_icon_image(256).save(BUILD / "deskmat.ico", sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
    v = (*(int(x) for x in __version__.split(".")), 0)
    (BUILD / "version.txt").write_text(VERSION_INFO.format(v=v, s=__version__), encoding="utf-8")
    collect_licenses(BUILD / "licenses")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN",
                    "--distpath", str(BUILD / "app"), "--workpath", str(BUILD / "work"),
                    str(PC / "packaging" / "deskmat.spec")], check=True, cwd=PC, env=qt_fix_env())
    app = BUILD / "app" / "DeskMat"
    print("Built", shutil.make_archive(str(DIST / f"DeskMat-{__version__}-portable"), "zip", app.parent, app.name))
    iscc = find_iscc(a.iscc)
    if not iscc:
        print("Inno Setup 6 was not found, so no setup program was made. Get it from https://jrsoftware.org/isdl.php")
        return
    # Inno Setup can't handle very long paths, so it works in the temp folder.
    with tempfile.TemporaryDirectory(prefix="deskmat-") as tmp:
        stage = Path(tmp)
        shutil.copytree(app, stage / "app")
        shutil.copy(BUILD / "deskmat.ico", stage)
        shutil.copy(PC.parent / "LICENSE", stage / "LICENSE.txt")
        shutil.copy(PC / "packaging" / "deskmat.iss", stage)
        subprocess.run([iscc, "/Qp", f"/DAppVersion={__version__}", str(stage / "deskmat.iss")], check=True)
        setup = DIST / f"DeskMat-{__version__}-Setup.exe"
        shutil.copy(stage / "out" / setup.name, setup)
    print("Built", setup)


if __name__ == "__main__":
    main()
