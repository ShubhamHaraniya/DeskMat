"""Action types added in DeskMat 1.1.

  mouse         {"op": "click"|"double_click"|"right_click"|"middle_click"|"move"|"move_by"|"scroll"|"hscroll"
                 |"down"|"up", "x": 100, "y": 200, "amount": 3, "button": "left"}
  clipboard     {"op": "set", "text": "..."}         put text on the PC's clipboard
                {"op": "paste", "text": "..."}       put it there and press Ctrl+V
                {"op": "from_phone"}                 the phone's clipboard goes to the PC (the phone sends it)
                {"op": "to_phone"}                   the PC's clipboard goes to the phone
  audio_device  {"kind": "output"|"input", "device": "Headset"}  switch the default device (part of its name)
                {"kind": "output", "device": ""}                   empty = the next device in the list
  app_volume    {"app": "spotify.exe", "op": "up"|"down"|"set"|"mute"|"unmute"|"toggle_mute", "step": 5, "value": 50}
  brightness    {"op": "up"|"down"|"set", "step": 10, "value": 70}
  kbd_light     {"op": "up"|"down"|"set"|"off"|"cycle", "value": 0-3}   keyboard backlight (ASUS laptops)
  set_var       {"name": "scene", "op": "set"|"add"|"toggle"|"delete", "value": ...}
  if            {"if": {"var": "x", "is": "==", "value": 3} | {"app": "obs64.exe"} | {"title": "YouTube"},
                 "then": action, "else": action}
  stop_all      {}                                   stops every running press
"""
from __future__ import annotations

import fnmatch

from ..core.variables import check_name
from ..platform.base import APP_VOLUME_OPS, MOUSE_BUTTONS, MOUSE_OPS
from .registry import ActionContext, ActionError, register, run_nested

MAX_COORD = 100_000


def _int(action: dict, key: str, lo: int, hi: int, default=None) -> int | None:
    v = action.get(key, default)
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
        raise ActionError(f"'{key}' must be a number {lo}..{hi}")
    return int(v)


@register("mouse")
def mouse(action: dict, ctx: ActionContext):
    op = action.get("op", "click")
    if op not in MOUSE_OPS:
        raise ActionError(f"mouse 'op' must be one of {', '.join(MOUSE_OPS)}")
    button = action.get("button", "left")
    if button not in MOUSE_BUTTONS:
        raise ActionError("mouse 'button' must be left, right or middle")
    lo = -MAX_COORD if op == "move_by" else 0
    x = _int(action, "x", lo, MAX_COORD)
    y = _int(action, "y", lo, MAX_COORD)
    if op in ("move", "move_by") and (x is None or y is None):
        raise ActionError("mouse 'move' needs x and y")
    amount = _int(action, "amount", -100, 100, 3 if op in ("scroll", "hscroll") else 0)
    ctx.platform.mouse(op, x, y, amount, button)


@register("clipboard")
def clipboard(action: dict, ctx: ActionContext):
    op = action.get("op", "set")
    if op in ("set", "paste"):
        text = action.get("text")
        if not isinstance(text, str) or not text:
            raise ActionError("clipboard needs a non-empty 'text'")
        ctx.platform.clipboard_set(text[:100_000])
        if op == "paste":
            ctx.sleep(0.05)
            ctx.platform.hotkey(["ctrl", "v"])
        return None
    if op == "from_phone":
        text = ctx.data.get("clipboard")
        if not isinstance(text, str) or not text:
            raise ActionError("the phone's clipboard is empty")
        ctx.platform.clipboard_set(text[:100_000])
        return f"Copied to the PC ({len(text)} characters)"
    if op == "to_phone":
        text = ctx.platform.clipboard_get()
        if not text:
            raise ActionError("the PC's clipboard has no text")
        return {"clipboard": text[:100_000]}
    raise ActionError("clipboard 'op' must be set, paste, from_phone or to_phone")


@register("audio_device")
def audio_device(action: dict, ctx: ActionContext):
    kind = action.get("kind", "output")
    if kind not in ("output", "input"):
        raise ActionError("audio_device 'kind' must be output or input")
    wanted = str(action.get("device") or "").strip().lower()
    devices = ctx.platform.audio_devices(kind)
    if not devices:
        raise ActionError(f"no {'speakers' if kind == 'output' else 'microphones'} found")
    if wanted:
        match = [d for d in devices if wanted in d["name"].lower()]
        if not match:
            raise ActionError(f"no device called '{action.get('device')}'. Found: "
                              + ", ".join(d["name"] for d in devices))
        target = next((d for d in match if not d["default"]), match[0])
    else:                                       # the next one after the current default
        i = next((n for n, d in enumerate(devices) if d["default"]), -1)
        target = devices[(i + 1) % len(devices)]
    ctx.platform.set_audio_device(target["id"], kind)
    return target["name"]


@register("app_volume")
def app_volume(action: dict, ctx: ActionContext):
    app = action.get("app")
    if not isinstance(app, str) or not app.strip():
        raise ActionError("app_volume needs 'app', an exe name like \"spotify.exe\"")
    op = action.get("op", "up")
    if op not in APP_VOLUME_OPS:
        raise ActionError(f"app_volume 'op' must be one of {', '.join(APP_VOLUME_OPS)}")
    step = _int(action, "step", 1, 100, 5)
    value = _int(action, "value", 0, 100) if op == "set" else None
    if op == "set" and value is None:
        raise ActionError("app_volume 'set' needs a 'value' 0-100")
    return ctx.platform.app_volume(app.strip().lower(), op, step, value)


@register("brightness")
def brightness(action: dict, ctx: ActionContext):
    op = action.get("op", "up")
    if op not in ("up", "down", "set"):
        raise ActionError("brightness 'op' must be up, down or set")
    step = _int(action, "step", 1, 100, 10)
    value = _int(action, "value", 0, 100) if op == "set" else None
    if op == "set" and value is None:
        raise ActionError("brightness 'set' needs a 'value' 0-100")
    return ctx.platform.brightness(op, step, value)


KBD_OPS = ("up", "down", "set", "off", "cycle")
# The keyboard can't say its level, so DeskMat remembers the last one it set (Fn+F2/F3 on the laptop isn't seen).
KBD_LEVEL = {"level": 2}


def kbd_apply(platform, op: str, value: int | None = None) -> int:
    now = KBD_LEVEL["level"]
    new = {"up": min(3, now + 1), "down": max(0, now - 1), "off": 0, "cycle": (now + 1) % 4,
           "set": value if value is not None else now}[op]
    platform.kbd_light(new)
    KBD_LEVEL["level"] = new
    return new


@register("kbd_light")
def kbd_light(action: dict, ctx: ActionContext):
    op = action.get("op", "up")
    if op not in KBD_OPS:
        raise ActionError(f"kbd_light 'op' must be one of {', '.join(KBD_OPS)}")
    value = _int(action, "value", 0, 3) if op == "set" else None
    if op == "set" and value is None:
        raise ActionError("kbd_light 'set' needs a 'value' 0-3")
    return kbd_apply(ctx.platform, op, value)


# ---- variables and conditions ------------------------------------------------------------------
def _vars(ctx: ActionContext):
    if ctx.variables is None:
        raise ActionError("variables are not available here")
    return ctx.variables


@register("set_var")
def set_var(action: dict, ctx: ActionContext):
    try:
        name = check_name(action.get("name"))
    except ValueError as e:
        raise ActionError(str(e)) from e
    store = _vars(ctx)
    op = action.get("op", "set")
    value = action.get("value")
    try:
        if op == "set":
            store.set(name, "" if value is None else value)
        elif op == "add":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ActionError("set_var 'add' needs a number 'value'")
            cur = store.get(name, 0)
            if isinstance(cur, bool) or not isinstance(cur, (int, float)):
                try:
                    cur = float(cur)
                except (TypeError, ValueError):
                    cur = 0
            new = cur + value
            store.set(name, int(new) if float(new).is_integer() else new)
        elif op == "toggle":
            store.set(name, not bool(store.get(name, False)))
        elif op == "delete":
            store.delete(name)
        else:
            raise ActionError("set_var 'op' must be set, add, toggle or delete")
    except ValueError as e:
        raise ActionError(str(e)) from e
    return None


_OPS = ("==", "!=", ">", "<", ">=", "<=", "contains", "is_on", "is_off")


def _num(v):
    if isinstance(v, bool):
        return float(v)
    return float(v)


def condition_true(cond, ctx: ActionContext) -> bool:
    if not isinstance(cond, dict):
        raise ActionError("'if' must be an object such as {\"var\": \"x\", \"is\": \"==\", \"value\": 1}")
    if "var" in cond:
        name = cond["var"]
        op = cond.get("is", "==")
        if op not in _OPS:
            raise ActionError(f"condition 'is' must be one of {', '.join(_OPS)}")
        cur = _vars(ctx).get(str(name))
        want = cond.get("value")
        if op == "is_on":
            return bool(cur)
        if op == "is_off":
            return not cur
        if op == "contains":
            return str(want).lower() in str(cur if cur is not None else "").lower()
        if op in ("==", "!="):
            same = (str(cur) == str(want)) if not isinstance(cur, (int, float)) or isinstance(cur, bool) \
                else _try_eq(cur, want)
            return same if op == "==" else not same
        try:
            a, b = _num(cur if cur is not None else 0), _num(want)
        except (TypeError, ValueError):
            return False
        return {">": a > b, "<": a < b, ">=": a >= b, "<=": a <= b}[op]
    if "app" in cond:
        exe, _ = ctx.platform.foreground_window()
        want = str(cond["app"]).strip().lower()
        return bool(exe) and (exe == want or exe == want + ".exe")
    if "title" in cond:
        _, title = ctx.platform.foreground_window()
        pattern = str(cond["title"])
        if any(c in pattern for c in "*?["):
            return fnmatch.fnmatch(title.lower(), pattern.lower())
        return pattern.lower() in title.lower()
    raise ActionError("a condition needs 'var', 'app' or 'title'")


def _try_eq(cur, want) -> bool:
    try:
        return float(cur) == float(want)
    except (TypeError, ValueError):
        return str(cur) == str(want)


@register("if")
def if_action(action: dict, ctx: ActionContext):
    branch = action.get("then") if condition_true(action.get("if"), ctx) else action.get("else")
    if branch is None:
        return None
    if not isinstance(branch, dict) or branch.get("type") == "toggle":
        raise ActionError("'then' and 'else' must be actions (not toggles)")
    return run_nested(branch, ctx)


@register("stop_all")
def stop_all(action: dict, ctx: ActionContext):
    raise ActionError("'stop_all' is handled by the server")     # DeckServer intercepts it


# ---- phone-side types: the phone runs these itself, they never reach the PC ---------------------
def _phone_only(action: dict, ctx: ActionContext):
    raise ActionError(f"'{action['type']}' is handled by the phone")


for _t in ("timer", "stopwatch", "counter", "trackpad", "phone_settings"):
    register(_t)(_phone_only)
