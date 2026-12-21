"""python -m deskmat [--no-tray] [--dry-run] [--pair] [--port N] [--data-dir DIR] [-v]"""
from __future__ import annotations

import argparse
import os
from pathlib import Path

from .core.paths import default_data_dir


def main() -> None:
    p = argparse.ArgumentParser(prog="deskmat", description="DeskMat PC companion")
    p.add_argument("--data-dir", type=Path, default=default_data_dir(),
                   help="where config.json, paired devices and keys live (default: %%APPDATA%%\\DeskMat)")
    p.add_argument("--port", type=int, default=None, help="override server.port from config.json")
    p.add_argument("--dry-run", action="store_true", help="log actions instead of performing them")
    p.add_argument("--no-tray", action="store_true", help="run in the console without a tray icon")
    p.add_argument("--pair", action="store_true", help="open the pairing page on start")
    p.add_argument("--no-browser", action="store_true",
                   help="do not open the pairing page in the browser (the code is still logged)")
    p.add_argument("--quit", action="store_true", help="close the DeskMat that is running and exit")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    p.add_argument("--island", metavar="URL", help=argparse.SUPPRESS)      # the island's window (started by DeskMat)
    p.add_argument("--window", metavar="URL", help=argparse.SUPPRESS)      # the DeskMat window (started by DeskMat)
    p.add_argument("--debug", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.window:
        import logging
        logs = a.data_dir / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=logs / "window.log", level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        try:
            from .companion.appwindow import run as run_window
            run_window(a.window, a.data_dir)
        except Exception:
            logging.getLogger("deskmat.window").exception("The DeskMat window failed")
            raise SystemExit(3)
        return
    if a.island:
        from .qtload import preload
        runtime = preload()                    # before anything else can load an older C++ runtime (Anaconda)
        import logging
        logs = a.data_dir / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=logs / "island.log", level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        try:
            if runtime:
                logging.getLogger("deskmat.island").info("Loaded Qt's own runtime: %s", ", ".join(runtime))
            try:
                if os.environ.get("DESKMAT_ISLAND_WEB"):            # the native one crashed before: see island/__init__
                    raise ImportError("the native island crashed before")
                from .island.qt import run as run_island          # native: real see-through, smooth edges
            except ImportError as e:
                logging.getLogger("deskmat.island").warning("Qt isn't installed (%s); using the web island", e)
                from .island.window import run as run_island
            run_island(a.island)
        except Exception:
            logging.getLogger("deskmat.island").exception("The island window failed")
            raise SystemExit(3)
        return

    from .app import run
    run(a.data_dir, a.dry_run, a.port, a.verbose, a.no_tray, a.pair, open_browser=not a.no_browser,
        quit_running=a.quit)


if __name__ == "__main__":
    main()
