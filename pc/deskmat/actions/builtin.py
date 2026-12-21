"""Built-in M1 action types.

  open_url   {"url": "https://..."}                       also ms-settings:, spotify:, mailto:
  open_path  {"path": "%USERPROFILE%\\Downloads"}          file or folder
  launch     {"path": "notepad.exe", "args": [], "cwd": null}
  media      {"op": "play_pause" | "next" | "prev" | "stop"}
  volume     {"op": "up"|"down", "step": 5} | {"op": "set", "value": 40}
             | {"op": "mute"|"unmute"|"toggle_mute"|"mic_mute"|"mic_unmute"|"mic_toggle_mute"}
  hotkey     {"keys": ["ctrl", "shift", "esc"], "hold": 0 (ms), "scancode": false (true for games)}
"""
from __future__ import annotations

import os
import re

from ..platform.base import MEDIA_OPS, VOLUME_OPS
from .registry import ActionContext, ActionError, register

_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:")


def _str(action: dict, key: str) -> str:
    v = action.get(key)
    if not isinstance(v, str) or not v.strip():
        raise ActionError(f"'{action['type']}' needs a non-empty '{key}'")
    return v.strip()


def _expand(path: str) -> str:
    return os.path.expanduser(os.path.expandvars(path))


@register("open_url")
def open_url(action: dict, ctx: ActionContext):
    url = _str(action, "url")
    if not _SCHEME.match(url) or url.lower().startswith("file:"):
        raise ActionError("url must start with a scheme such as https:// (use open_path for files)")
    ctx.platform.open_target(url)


@register("open_path")
def open_path(action: dict, ctx: ActionContext):
    path = _expand(_str(action, "path"))
    if not os.path.exists(path):
        raise ActionError(f"'{path}' does not exist")
    ctx.platform.open_target(path)


@register("launch")
def launch(action: dict, ctx: ActionContext):
    path = _expand(_str(action, "path"))
    args = action.get("args") or []
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise ActionError("'args' must be a list of strings")
    cwd = action.get("cwd")
    if cwd is not None:
        cwd = _expand(str(cwd))
        if not os.path.isdir(cwd):
            raise ActionError(f"cwd '{cwd}' is not a folder")
    ctx.platform.launch(path, [_expand(a) for a in args], cwd)


@register("media")
def media(action: dict, ctx: ActionContext):
    op = action.get("op")
    if op not in MEDIA_OPS:
        raise ActionError(f"media 'op' must be one of {', '.join(MEDIA_OPS)}")
    ctx.platform.media(op)


@register("volume")
def volume(action: dict, ctx: ActionContext):
    op = action.get("op")
    if op not in VOLUME_OPS:
        raise ActionError(f"volume 'op' must be one of {', '.join(VOLUME_OPS)}")
    step = action.get("step", 5)
    value = action.get("value")
    if not isinstance(step, int) or not 1 <= step <= 100:
        raise ActionError("volume 'step' must be an integer 1-100")
    if op == "set" and (not isinstance(value, int) or not 0 <= value <= 100):
        raise ActionError("volume 'set' needs an integer 'value' 0-100")
    return ctx.platform.volume(op, step=step, value=value)


@register("hotkey")
def hotkey(action: dict, ctx: ActionContext):
    keys = action.get("keys")
    if not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys):
        raise ActionError("the shortcut has no keys. Use something like ctrl+c")
    hold = action.get("hold", 0)
    if isinstance(hold, bool) or not isinstance(hold, (int, float)) or not 0 <= hold <= 2000:
        raise ActionError("hotkey 'hold' must be 0-2000 ms")
    scancode = action.get("scancode", False) is True
    if hold or scancode:
        ctx.platform.hotkey_ex(keys, int(hold), scancode)
    else:
        ctx.platform.hotkey(keys)
