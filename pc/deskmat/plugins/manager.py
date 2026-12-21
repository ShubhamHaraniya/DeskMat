"""Finds, loads and unloads plugins.

Plugins come from two folders: the ones shipped with DeskMat (plugins/bundled) and the user's own
(<data dir>/plugins). A plugin is Python code with the same rights as DeskMat itself, so nothing
runs until it is switched on: for a plugin that is off, its name and description are read from
the source text without executing it.

plugins.json remembers what is on, and each plugin's settings. It is separate from config.json
because settings can hold passwords, and config.json is sent to the phones.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import logging
import os
import re
import ssl
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..actions import registry
from ..core.secret import is_protected, protect, unprotect
from ..actions.registry import ActionContext, ActionError
from ..plugin import Plugin, PluginContext, PluginMetric, clean_fields
from ..vitals.sources import Metric, Source

log = logging.getLogger(__name__)


def _https_context() -> ssl.SSLContext:
    """Like Python 3.13: an intermediate certificate that Windows has stored is enough. Without it, some web
    sites that work in every browser fail with "unable to get issuer certificate"."""
    ctx = ssl.create_default_context()
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    return ctx


ssl._create_default_https_context = _https_context      # used by urllib, so by plugins too

BUNDLED = Path(__file__).parent / "bundled"


def _old_name_alias() -> None:
    """Plugins written for DeckPad Pro import deckpad.plugin: let them find DeskMat's."""
    from .. import plugin as api
    import deskmat
    sys.modules.setdefault("deckpad", deskmat)
    sys.modules.setdefault("deckpad.plugin", api)
ID_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
LOAD_TIMEOUT = 10.0

TEMPLATE = '''"""My first DeskMat plugin. Guide: docs/plugins.md"""
from deskmat.plugin import Plugin, PluginError, choice, number, switch, text

plugin = Plugin("{name}", description="Describe what it does here")


@plugin.action("hello", "Say hello", fields=[text("who", "Name", default="world", required=True)])
def hello(args, ctx):
    ctx.log.info("hello was pressed")
    return f"Hello, {{args['who']}}!"   # a returned string is shown on the phone


# Live value for gauge / bar / graph / number tiles:
# @plugin.metric("answer", "The answer", unit="", max=100, every=5)
# def answer(settings):
#     return 42
'''


@dataclass
class Entry:
    id: str
    path: Path
    bundled: bool
    name: str = ""
    description: str = ""
    version: str = ""
    author: str = ""
    error: str = ""
    usable: bool = True                 # False: the file can't be a plugin (bad name...)
    plugin: Plugin | None = None        # set while loaded
    types: list[str] = field(default_factory=list)


def peek(path: Path) -> dict:
    """Reads Plugin("Name", description="...") from the source without running it."""
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=path.name)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", getattr(node.func, "attr", "")) == "Plugin":
            info = {}
            if node.args and isinstance(node.args[0], ast.Constant):
                info["name"] = str(node.args[0].value)
            for kw in node.keywords:
                if kw.arg in ("name", "description", "version", "author") and isinstance(kw.value, ast.Constant):
                    info[kw.arg] = str(kw.value.value)
            return info
    raise ValueError("no Plugin(...) object in this file")


class PluginManager:
    def __init__(self, user_dir: Path, state_file: Path, bundled_dir: Path = BUNDLED):
        self.user_dir = Path(user_dir)
        self.state_file = Path(state_file)
        self.bundled_dir = Path(bundled_dir)
        self.on_change: Callable[[], None] | None = None   # called after actions were added or removed
        self._lock = threading.RLock()
        self._entries: dict[str, Entry] = {}
        self._enabled: set[str] = set()
        self._settings: dict[str, dict] = {}
        self._decrypted: dict[str, dict] = {}      # settings with secrets decrypted, until they change
        self.platform = None                       # set by the app: for plugin statuses
        self.variables = None
        self._read_state()

    # ---- saved state -----------------------------------------------------------------------
    def _read_state(self) -> None:
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
            self._enabled = {str(i) for i in data.get("enabled", [])}
            self._settings = {k: v for k, v in data.get("settings", {}).items() if isinstance(v, dict)}
        except FileNotFoundError:
            pass
        except (json.JSONDecodeError, AttributeError, TypeError, OSError) as e:
            log.error("plugins.json is damaged, all plugins are off: %s", e)

    def _write_state(self) -> None:
        tmp = self.state_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"enabled": sorted(self._enabled), "settings": self._settings},
                                  indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.state_file)

    # ---- finding and loading -----------------------------------------------------------------
    def reload(self) -> None:
        """(Re)scans both folders and loads every plugin that is switched on."""
        with self._lock:
            for e in self._entries.values():
                self._unload(e)
            self._entries = {}
            for folder, bundled in ((self.bundled_dir, True), (self.user_dir, False)):
                if not folder.is_dir():
                    continue
                for path in sorted(folder.glob("*.py")):
                    if path.name.startswith("_"):
                        continue
                    self._add(path, bundled)
            for e in self._entries.values():
                if e.id in self._enabled and e.usable:
                    self._load(e)
        self._changed()

    def _add(self, path: Path, bundled: bool) -> None:
        e = Entry(path.stem, path, bundled, name=path.stem)
        if not ID_RE.match(e.id):
            e.usable, e.error = False, "File name must be lower-case letters, digits and _ (for example my_plugin.py)"
        elif e.id in self._entries:
            e.id += " (yours)"
            e.usable, e.error = False, "A built-in plugin has the same file name. Rename your file."
        else:
            try:
                for k, v in peek(path).items():
                    setattr(e, k, v)
            except (SyntaxError, ValueError, OSError, UnicodeDecodeError) as err:
                e.usable, e.error = False, f"Cannot read it: {err}"
        self._entries[e.id] = e

    def _load(self, e: Entry) -> None:
        """Imports the file in a helper thread, so a plugin that hangs can't freeze DeskMat."""
        box: dict = {}

        _old_name_alias()

        def work():
            name = f"deskmat_plugin_{e.id}"
            try:
                spec = importlib.util.spec_from_file_location(name, e.path)
                module = importlib.util.module_from_spec(spec)
                sys.modules[name] = module
                # Compile the source directly: edits are picked up even within the .pyc time resolution.
                exec(compile(e.path.read_bytes(), str(e.path), "exec"), module.__dict__)  # noqa: S102
                found = [v for v in vars(module).values() if isinstance(v, Plugin)]
                if not found:
                    raise ValueError("no Plugin(...) object in this file")
                box["plugin"] = found[0]
            except BaseException as err:  # noqa: BLE001 - including SystemExit: a plugin must not stop the app
                sys.modules.pop(name, None)
                box["error"] = f"{type(err).__name__}: {err}"
                log.error("Plugin %s failed to load", e.id, exc_info=err)

        t = threading.Thread(target=work, name=f"load-{e.id}", daemon=True)
        t.start()
        t.join(LOAD_TIMEOUT)
        e.error = box.get("error", "")
        plugin = box.get("plugin")
        if plugin is None:
            e.error = e.error or f"Did not finish loading within {LOAD_TIMEOUT:.0f} s"
            return
        e.name, e.description = plugin.name, plugin.description
        e.version, e.author, e.plugin = plugin.version, plugin.author, plugin
        saved = self._settings.get(e.id, {})
        plain = [f.key for f in plugin.settings if f.kind == "secret" and saved.get(f.key)
                 and not is_protected(saved[f.key])]
        for key in plain:                       # saved by a version before 1.0
            saved[key] = protect(saved[key])
        if plain:
            self._write_state()
        for name, act in plugin.actions.items():
            type_name = f"{e.id}.{name}"
            registry.register(type_name)(self._handler(e.id, act))
            e.types.append(type_name)
        log.info("Plugin %s loaded (%d actions, %d live values)", e.id, len(plugin.actions), len(plugin.metrics))

    def _unload(self, e: Entry) -> None:
        self._decrypted.pop(e.id, None)
        for t in e.types:
            registry.unregister(t)
        e.types, e.plugin = [], None
        sys.modules.pop(f"deskmat_plugin_{e.id}", None)

    def _handler(self, plugin_id: str, act):
        plog = logging.getLogger(f"plugin.{plugin_id}")

        def handle(action: dict, ctx: ActionContext):
            args = clean_fields(act.fields, action)
            return act.fn(args, PluginContext(self.settings_of(plugin_id), plog, ctx,
                                              save=lambda k, v: self.save_setting(plugin_id, k, v)))
        return handle

    def status(self, source: str, args: dict):
        """Runs a plugin's @plugin.status for a live tile. source = "<plugin>.<status>"."""
        pid, _, name = source.partition(".")
        with self._lock:
            e = self._entries.get(pid)
            st = e.plugin.statuses.get(name) if e and e.plugin else None
        if st is None:
            return {"label": "plugin off", "sub": source}
        ctx = PluginContext(self.settings_of(pid), logging.getLogger(f"plugin.{pid}"), None,
                            save=lambda k, v: self.save_setting(pid, k, v), platform=self.platform,
                            variables=self.variables)
        try:
            return st.fn(clean_fields(st.fields, args if isinstance(args, dict) else {}), ctx)
        except ActionError as err:
            return {"label": "⚠", "sub": str(err)[:60]}

    def status_catalog(self) -> list[dict]:
        with self._lock:
            return [{"source": f"{e.id}.{st.name}", "label": st.label, "plugin": e.name, "hint": st.hint,
                     "every": st.every, "fields": [f.as_dict() for f in st.fields]}
                    for e in self._entries.values() if e.plugin for st in e.plugin.statuses.values()]

    def save_setting(self, plugin_id: str, key: str, value) -> None:
        """One setting, from the plugin itself (a token after signing in)."""
        with self._lock:
            e = self._entry(plugin_id)
            f = next((f for f in (e.plugin.settings if e.plugin else []) if f.key == key), None)
            if f is None:
                raise ActionError(f"the plugin has no setting '{key}'")
            saved = dict(self._settings.get(plugin_id, {}))
            saved[key] = protect(f.clean(value)) if f.kind == "secret" else f.clean(value)
            self._settings[plugin_id] = saved
            self._decrypted.pop(plugin_id, None)
            self._write_state()

    def _changed(self) -> None:
        if self.on_change:
            self.on_change()

    # ---- used by the companion -----------------------------------------------------------------
    def _entry(self, plugin_id: str) -> Entry:
        e = self._entries.get(plugin_id)
        if e is None:
            raise ActionError(f"there is no plugin '{plugin_id}'")
        return e

    def set_enabled(self, plugin_id: str, on: bool) -> None:
        with self._lock:
            e = self._entry(plugin_id)
            if on and not e.usable:
                raise ActionError(e.error)
            self._unload(e)
            e.error = ""
            if on:
                self._enabled.add(e.id)
                self._load(e)
            else:
                self._enabled.discard(e.id)
            self._write_state()
        self._changed()

    def settings_of(self, plugin_id: str) -> dict:
        with self._lock:
            e = self._entry(plugin_id)
            saved = self._settings.get(plugin_id, {})
            if not e.plugin:
                return dict(saved)
            cached = self._decrypted.get(plugin_id)
            if cached is not None:
                return dict(cached)
            values = clean_fields(e.plugin.settings, saved)
            for f in e.plugin.settings:
                if f.kind == "secret":
                    values[f.key] = unprotect(values[f.key])
            self._decrypted[plugin_id] = dict(values)     # Windows decrypts once, not on every reading
            return values

    def save_settings(self, plugin_id: str, values: dict) -> None:
        """Secret fields that are missing or null keep their saved value ("" clears them)."""
        with self._lock:
            e = self._entry(plugin_id)
            if e.plugin is None:
                raise ActionError("switch the plugin on first")
            saved = self._settings.get(plugin_id, {})
            merged = {}
            for f in e.plugin.settings:
                v = values.get(f.key)
                if f.kind == "secret" and v is None:
                    merged[f.key] = f.clean(saved.get(f.key))
                else:
                    merged[f.key] = protect(f.clean(v)) if f.kind == "secret" else f.clean(v)
            self._settings[plugin_id] = merged
            self._decrypted.pop(plugin_id, None)
            self._write_state()

    def infos(self) -> list[dict]:
        with self._lock:
            out = []
            for e in self._entries.values():
                fields, values = [], {}
                if e.plugin:
                    saved = self._settings.get(e.id, {})
                    for f in e.plugin.settings:
                        fields.append(f.as_dict())
                        if f.kind == "secret":
                            values[f.key] = bool(saved.get(f.key))      # only whether one is saved
                        else:
                            values[f.key] = saved.get(f.key, f.default)
                out.append({
                    "id": e.id, "name": e.name, "description": e.description, "version": e.version,
                    "author": e.author, "bundled": e.bundled, "file": str(e.path), "error": e.error,
                    "usable": e.usable, "enabled": e.id in self._enabled and e.usable, "loaded": e.plugin is not None,
                    "actions": [a.label for a in e.plugin.actions.values()] if e.plugin else [],
                    "metrics": [m.label for m in e.plugin.metrics.values()] if e.plugin else [],
                    "statuses": [st.label for st in e.plugin.statuses.values()] if e.plugin else [],
                    "settings": fields, "values": values,
                })
            return out

    def catalog(self) -> list[dict]:
        """The plugin actions an editor can offer, with their form fields."""
        with self._lock:
            return [
                {"type": f"{e.id}.{a.name}", "label": a.label, "plugin": e.name, "hint": a.hint,
                 "fields": [f.as_dict() for f in a.fields]}
                for e in self._entries.values() if e.plugin for a in e.plugin.actions.values()
            ]

    def metrics(self) -> list[tuple[str, str, PluginMetric]]:
        with self._lock:
            return [(e.id, e.name, m) for e in self._entries.values() if e.plugin
                    for m in e.plugin.metrics.values()]

    def create_from_template(self) -> Path:
        self.user_dir.mkdir(parents=True, exist_ok=True)
        n = 1
        while (path := self.user_dir / f"my_plugin{'' if n == 1 else f'_{n}'}.py").exists():
            n += 1
        path.write_text(TEMPLATE.format(name="My plugin" + ("" if n == 1 else f" {n}")), encoding="utf-8")
        self.reload()
        return path


class PluginSource(Source):
    """Plugin metrics as a vitals source. Values are measured in the background and cached, so a
    slow plugin (a network request, say) never delays CPU and GPU readings."""
    name = "plugins"

    def __init__(self, manager: PluginManager):
        self._m = manager
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="metric")
        self._values: dict[str, float] = {}
        self._due: dict[str, float] = {}
        self._busy: set[str] = set()
        self._failing: set[str] = set()

    def metrics(self) -> list[Metric]:
        return [Metric(f"{pid}.{m.name}", m.label, m.unit, m.max, pname) for pid, pname, m in self._m.metrics()]

    def read(self) -> dict[str, float]:
        now = time.monotonic()
        live = set()
        for pid, _, m in self._m.metrics():
            key = f"{pid}.{m.name}"
            live.add(key)
            if key not in self._busy and now >= self._due.get(key, 0):
                self._busy.add(key)
                self._due[key] = now + m.every
                self._pool.submit(self._measure, key, pid, m)
        return {k: v for k, v in list(self._values.items()) if k in live}

    def _measure(self, key: str, pid: str, m: PluginMetric) -> None:
        try:
            v = m.fn(self._m.settings_of(pid))
            if v is None:
                self._values.pop(key, None)
            else:
                self._values[key] = float(v)
            self._failing.discard(key)
        except Exception as e:  # noqa: BLE001
            self._values.pop(key, None)
            if key not in self._failing:     # log a broken metric once, not every second
                self._failing.add(key)
                logging.getLogger(f"plugin.{pid}").warning("live value '%s' failed: %s", m.name, e)
        finally:
            self._busy.discard(key)

    def close(self) -> None:
        self._values.clear()
        self._due.clear()

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
