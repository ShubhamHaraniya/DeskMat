"""Built-in actions described the way plugins describe theirs (deskmat/plugin.py Field.as_dict), so the
phone's editor can show a form for them without knowing them in advance. Sent with the plugin actions
in the {"t": "actions"} message, under the group "DeskMat"."""
from __future__ import annotations

from ..plugin import choice, number, switch, text

GROUP = "DeskMat"


def _entry(type_: str, label: str, fields, hint: str = "") -> dict:
    return {"type": type_, "label": label, "plugin": GROUP, "hint": hint, "fields": [f.as_dict() for f in fields]}


def builtin_catalog() -> list[dict]:
    return [
        _entry("mouse", "Mouse", [
            choice("op", "Do", [("click", "Click"), ("double_click", "Double-click"), ("right_click", "Right-click"),
                                ("middle_click", "Middle click"), ("move", "Move to"), ("move_by", "Move by"),
                                ("scroll", "Scroll up/down"), ("hscroll", "Scroll left/right"),
                                ("down", "Hold the button down"), ("up", "Let the button go")]),
            number("x", "X (pixels from the left)", default=0, min=-100000, max=100000),
            number("y", "Y (pixels from the top)", default=0, min=-100000, max=100000),
            number("amount", "Scroll notches (minus = down/left)", default=3, min=-100, max=100),
            choice("button", "Button", [("left", "Left"), ("right", "Right"), ("middle", "Middle")]),
        ], "For a click where the pointer already is, leave X and Y at 0 and remove them in the PC window."),
        _entry("clipboard", "Clipboard", [
            choice("op", "Do", [("from_phone", "Send this phone's clipboard to the PC"),
                                ("to_phone", "Copy the PC's clipboard to this phone"),
                                ("set", "Put this text on the PC's clipboard"),
                                ("paste", "Paste this text on the PC")]),
            text("text", "Text (for the last two)"),
        ]),
        _entry("audio_device", "Speakers or microphone", [
            choice("kind", "Which", [("output", "Speakers / headphones"), ("input", "Microphone")]),
            text("device", "Switch to (part of its name)", hint="Empty = the next one in the list"),
        ]),
        _entry("app_volume", "One app's volume", [
            text("app", "App", default="spotify.exe", required=True, hint="Its exe name, as in Task Manager > Details"),
            choice("op", "Do", [("up", "Up"), ("down", "Down"), ("set", "Set to"), ("toggle_mute", "Mute on/off"),
                                ("mute", "Mute"), ("unmute", "Unmute")]),
            number("step", "Step", default=5, min=1, max=100),
            number("value", "Volume (for Set to)", default=50, min=0, max=100),
        ]),
        _entry("brightness", "Screen brightness", [
            choice("op", "Do", [("up", "Brighter"), ("down", "Darker"), ("set", "Set to")]),
            number("step", "Step", default=10, min=1, max=100),
            number("value", "Brightness (for Set to)", default=70, min=0, max=100),
        ], "Monitors need DDC/CI switched on in their own menu."),
        _entry("kbd_light", "Keyboard light", [
            choice("op", "Do", [("up", "Brighter"), ("down", "Dimmer"), ("cycle", "Next level"), ("off", "Off"),
                                ("set", "Set to")]),
            number("value", "Level (for Set to)", default=2, min=0, max=3),
        ], "The laptop keyboard's backlight, 0 (off) to 3. Works on ASUS laptops."),
        _entry("set_var", "Set a variable", [
            text("name", "Name", default="count", required=True),
            choice("op", "Do", [("set", "Set to"), ("add", "Add (a number)"), ("toggle", "Switch on/off"),
                                ("delete", "Forget it")]),
            text("value", "Value", default="1"),
        ], "Show it on a tile by writing {count} in its label."),
        _entry("stop_all", "Stop everything that runs", []),
        _entry("timer", "Timer (on this phone)", [
            number("seconds", "Seconds", default=300, min=1, max=86400),
            switch("vibrate", "Vibrate when done", default=True),
        ], "Tap to start or pause, hold to reset."),
        _entry("stopwatch", "Stopwatch (on this phone)", [], "Tap to start or pause, hold to reset."),
        _entry("counter", "Counter (on this phone)", [
            number("step", "Add per tap", default=1, min=-1000, max=1000),
        ], "Hold to reset."),
        _entry("trackpad", "Trackpad and keyboard (on this phone)", [],
               "Opens a trackpad that moves the pointer, clicks, scrolls and types on the PC."),
        _entry("phone_settings", "Phone Settings (on this phone)", [], "Opens DeskMat's Settings app on the phone."),
    ]
