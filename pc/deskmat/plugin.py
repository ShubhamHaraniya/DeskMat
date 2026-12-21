"""The plugin API. A plugin is one Python file that creates a `plugin` object:

    from deskmat.plugin import Plugin, number

    plugin = Plugin("Dice", description="Roll dice from your deck")

    @plugin.action("roll", "Roll dice", fields=[number("sides", "Sides", default=6, min=2, max=100)])
    def roll(args, ctx):
        return f"Rolled {random.randint(1, args['sides'])}"     # shown on the phone

In dice.py that action gets the type "dice.roll". Full guide: docs/plugins.md.
"""
from __future__ import annotations

import logging
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Sequence

from .actions.registry import ActionContext, ActionError, Cancelled, run_nested  # noqa: F401

__all__ = ["Plugin", "PluginContext", "PluginError", "Field", "text", "multiline", "secret", "number",
           "choice", "switch", "Cancelled"]

PluginError = ActionError  # raise PluginError("message") and the phone shows the message


@dataclass(frozen=True)
class Field:
    """One input in the action's form (or in the plugin's settings)."""
    key: str
    label: str
    kind: str                       # text | multiline | secret | number | choice | switch
    default: Any = ""
    hint: str = ""
    required: bool = False
    min: float | None = None
    max: float | None = None
    options: tuple[tuple[str, str], ...] = ()

    def as_dict(self) -> dict:
        d = {k: v for k, v in asdict(self).items() if v not in (None, "", ()) or k == "default"}
        if self.options:
            d["options"] = [list(o) for o in self.options]
        return d

    def clean(self, value: Any) -> Any:
        """Checks a value from the config; missing values become the default."""
        if value is None:
            value = self.default
        if self.kind == "switch":
            if not isinstance(value, bool):
                raise PluginError(f"'{self.label}' must be on or off")
            return value
        if self.kind == "number":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise PluginError(f"'{self.label}' must be a number")
            if (self.min is not None and value < self.min) or (self.max is not None and value > self.max):
                raise PluginError(f"'{self.label}' must be between {self.min} and {self.max}")
            return value
        if not isinstance(value, str):
            raise PluginError(f"'{self.label}' must be text")
        if self.kind == "choice" and value not in [o[0] for o in self.options]:
            raise PluginError(f"'{self.label}' must be one of {', '.join(o[0] for o in self.options)}")
        if self.required and not value.strip():
            raise PluginError(f"'{self.label}' is empty")
        return value


def text(key: str, label: str, default: str = "", hint: str = "", required: bool = False) -> Field:
    return Field(key, label, "text", default, hint, required)


def multiline(key: str, label: str, default: str = "", hint: str = "", required: bool = False) -> Field:
    return Field(key, label, "multiline", default, hint, required)


def secret(key: str, label: str, hint: str = "") -> Field:
    """A password or token. For plugin settings only: it stays on the PC and is never shown again."""
    return Field(key, label, "secret", "", hint)


def number(key: str, label: str, default: float = 0, min: float | None = None, max: float | None = None,
           hint: str = "") -> Field:
    return Field(key, label, "number", default, hint, False, min, max)


def choice(key: str, label: str, options: Sequence[tuple[str, str]], default: str | None = None,
           hint: str = "") -> Field:
    """options: [("value", "Shown text"), ...]"""
    opts = tuple((str(a), str(b)) for a, b in options)
    return Field(key, label, "choice", opts[0][0] if default is None else default, hint, options=opts)


def switch(key: str, label: str, default: bool = False, hint: str = "") -> Field:
    return Field(key, label, "switch", default, hint)


def clean_fields(fields: Sequence[Field], values: dict) -> dict:
    return {f.key: f.clean(values.get(f.key)) for f in fields}


class PluginContext:
    """What an action handler gets besides its arguments."""

    def __init__(self, settings: dict, log: logging.Logger, action_ctx: ActionContext | None,
                 save: Callable[[str, Any], None] | None = None, platform=None, variables=None):
        self.settings = settings                 # the plugin's settings, filled in with defaults
        self.log = log                           # shows up in the companion's Log page
        self.device = action_ctx.device if action_ctx else ""     # id of the phone that pressed the tile
        self.platform = action_ctx.platform if action_ctx else platform  # hotkey(), type_text(), ... (platform/base.py)
        self.variables = action_ctx.variables if action_ctx else variables   # .get(name) / .set(name, value)
        self._action_ctx = action_ctx
        self._save = save

    def run(self, action: dict) -> Any:
        """Runs any other action, e.g. ctx.run({"type": "media", "op": "next"})."""
        if self._action_ctx is None:
            raise PluginError("actions can only be run from a button press")
        return run_nested(action, self._action_ctx)

    def save_setting(self, key: str, value: Any) -> None:
        """Changes one of the plugin's own settings and saves it (secret ones encrypted), e.g. a token
        received after signing in."""
        if self._save is None:
            raise PluginError("settings can't be saved here")
        self._save(key, value)
        self.settings[key] = value

    def sleep(self, seconds: float) -> None:
        """Waits, but stops at once when the press is stopped."""
        if self._action_ctx is not None:
            self._action_ctx.sleep(seconds)
        else:
            import time
            time.sleep(seconds)


@dataclass
class PluginAction:
    name: str
    label: str
    fields: list[Field]
    fn: Callable[[dict, PluginContext], Any]
    hint: str = ""


@dataclass
class PluginMetric:
    name: str
    label: str
    unit: str
    max: float
    every: float
    fn: Callable[[dict], float | None]


@dataclass
class PluginStatus:
    name: str
    label: str
    fields: list[Field]
    every: float
    fn: Callable[[dict, "PluginContext"], Any]
    hint: str = ""


@dataclass
class Plugin:
    name: str
    description: str = ""
    version: str = "1.0"
    author: str = ""
    settings: Sequence[Field] = ()
    actions: dict[str, PluginAction] = field(default_factory=dict, init=False)
    metrics: dict[str, PluginMetric] = field(default_factory=dict, init=False)
    statuses: dict[str, PluginStatus] = field(default_factory=dict, init=False)

    def action(self, name: str, label: str, fields: Sequence[Field] = (), hint: str = ""):
        """Adds an action. The function gets (args, ctx); a returned string is shown on the phone."""
        _check_name(name)
        if any(f.kind == "secret" for f in fields):
            raise ValueError("secret fields belong in the plugin's settings: action fields are sent to the phone")
        if "type" in [f.key for f in fields]:
            raise ValueError("a field cannot be called 'type'")

        def deco(fn):
            if name in self.actions:
                raise ValueError(f"action '{name}' is defined twice")
            self.actions[name] = PluginAction(name, label, list(fields), fn, hint)
            return fn
        return deco

    def metric(self, name: str, label: str, unit: str = "", max: float = 0.0, every: float = 2.0):
        """Adds a live value for gauge/bar/graph/number tiles. The function gets the plugin's
        settings and returns a number (or None for "no value"); it runs every `every` seconds."""
        _check_name(name)

        def deco(fn):
            if name in self.metrics:
                raise ValueError(f"metric '{name}' is defined twice")
            self.metrics[name] = PluginMetric(name, label, unit, float(max), builtin_max(0.25, float(every)), fn)
            return fn
        return deco


    def status(self, name: str, label: str, fields: Sequence[Field] = (), every: float = 5.0, hint: str = ""):
        """Adds a live tile state: the function gets (args, ctx) and returns a label (str) or a dict with
        any of "label", "sub", "icon", "bg", "fg", "on". A tile uses it with
        "live": {"source": "<plugin>.<name>", "args": {...}}; it runs every `every` seconds."""
        _check_name(name)
        if any(f.kind == "secret" for f in fields):
            raise ValueError("secret fields belong in the plugin's settings")

        def deco(fn):
            if name in self.statuses:
                raise ValueError(f"status '{name}' is defined twice")
            self.statuses[name] = PluginStatus(name, label, list(fields), builtin_max(1.0, float(every)), fn, hint)
            return fn
        return deco


builtin_max = max  # `max` is also an argument name above


def _check_name(name: str) -> None:
    if not isinstance(name, str) or not name.replace("_", "").isalnum() or not name.isascii() or len(name) > 40:
        raise ValueError(f"bad name {name!r}: use letters, digits and _")
