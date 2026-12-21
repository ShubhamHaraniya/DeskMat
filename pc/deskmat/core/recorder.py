"""Turns recorded key presses into the steps of a "Several actions in a row" macro.

An event is (seconds since the start, key name, down: bool, typed character or "").
Typing without Ctrl, Alt or Win becomes "text" steps, other keys and combinations become "hotkey" steps,
and pauses longer than MIN_PAUSE become "delay" steps.
"""
from __future__ import annotations

MODIFIERS = {"ctrl": "ctrl", "lctrl": "ctrl", "rctrl": "ctrl", "control": "ctrl", "alt": "alt", "lalt": "alt",
             "ralt": "alt", "shift": "shift", "lshift": "shift", "rshift": "shift", "win": "win", "lwin": "win",
             "rwin": "win"}
MIN_PAUSE = 0.25
MAX_PAUSE = 10.0
MAX_STEPS = 50


def to_steps(events: list[tuple[float, str, bool, str]]) -> list[dict]:
    steps: list[dict] = []
    held: list[str] = []          # modifiers held, in the order pressed
    text = ""
    last_t = None

    def flush_text():
        nonlocal text
        if text:
            steps.append({"type": "text", "text": text})
            text = ""

    def pause(t):
        nonlocal last_t
        if last_t is not None and t - last_t >= MIN_PAUSE:
            flush_text()
            steps.append({"type": "delay", "ms": round(min(t - last_t, MAX_PAUSE) * 1000)})
        last_t = t

    for t, key, down, char in events:
        mod = MODIFIERS.get(key)
        if mod:
            if down and mod not in held:
                held.append(mod)
            elif not down and mod in held:
                held.remove(mod)
            continue
        if not down:
            continue
        pause(t)
        combo = [m for m in held if m != "shift"]
        if not combo and char and char.isprintable() or (not combo and key in ("enter", "tab") and char):
            text += "\n" if key == "enter" else ("\t" if key == "tab" else char)
            continue
        flush_text()
        keys = held + [key] if combo or not char else [key]
        if steps and steps[-1].get("type") == "hotkey" and steps[-1]["keys"] == keys and len(steps) >= MAX_STEPS:
            continue
        steps.append({"type": "hotkey", "keys": keys})
    flush_text()
    while steps and steps[-1]["type"] == "delay":
        steps.pop()
    return steps[:MAX_STEPS]
