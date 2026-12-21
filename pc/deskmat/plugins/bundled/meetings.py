"""Mute, camera, raise hand, share and leave in Microsoft Teams, Zoom and Discord.

These apps don't offer an outside way to mute, so DeskMat brings the app to the front, presses its own
keyboard shortcut, and then returns to the window you were in. It uses each app's standard shortcut;
if you changed one in the app, change it here too ("Shortcut" field).
"""
from deskmat.plugin import Plugin, PluginError, choice, switch, text

APPS = {
    "teams": (["ms-teams.exe", "teams.exe"], "Microsoft Teams"),
    "zoom": (["zoom.exe"], "Zoom"),
    "discord": (["discord.exe"], "Discord"),
}
SHORTCUTS = {
    "mute": {"teams": "ctrl+shift+m", "zoom": "alt+a", "discord": "ctrl+shift+m"},
    "camera": {"teams": "ctrl+shift+o", "zoom": "alt+v"},
    "hand": {"teams": "ctrl+shift+k", "zoom": "alt+y"},
    "share": {"teams": "ctrl+shift+e", "zoom": "alt+s"},
    "leave": {"teams": "ctrl+shift+h", "zoom": "alt+q"},
    "deafen": {"discord": "ctrl+shift+d"},
}
APP_CHOICE = [("teams", "Microsoft Teams"), ("zoom", "Zoom"), ("discord", "Discord")]

plugin = Plugin("Meetings", description="Mute, camera, hand, share and leave in Teams, Zoom and Discord.",
                author="DeskMat")


def press(what: str, args, ctx):
    app = args["app"]
    keys = (args.get("keys") or "").strip() or SHORTCUTS[what].get(app)
    if not keys:
        raise PluginError(f"{APPS[app][1]} has no shortcut for this")
    back = ctx.platform.foreground_window()[0] if args.get("back", True) else None
    for exe in APPS[app][0]:
        try:
            ctx.run({"type": "window", "op": "focus", "app": exe})
            break
        except PluginError:
            continue
    else:
        raise PluginError(f"{APPS[app][1]} is not open")
    ctx.sleep(0.15)
    ctx.run({"type": "hotkey", "keys": [k.strip() for k in keys.split("+") if k.strip()], "hold": 30})
    if what == "leave" and app == "zoom":
        ctx.sleep(0.3)
        ctx.run({"type": "hotkey", "keys": ["enter"]})          # Zoom asks "Leave meeting?"
    if back and back not in APPS[app][0]:
        ctx.sleep(0.15)
        try:
            ctx.run({"type": "window", "op": "focus", "app": back})
        except PluginError:
            pass


def fields(apps=APP_CHOICE):
    return [choice("app", "App", apps), text("keys", "Shortcut", hint="Empty = the app's standard one"),
            switch("back", "Go back to the window I was in", default=True)]


@plugin.action("mute", "Meetings: mute / unmute", fields=fields())
def mute(args, ctx):
    press("mute", args, ctx)


@plugin.action("camera", "Meetings: camera on / off", fields=fields(APP_CHOICE[:2]))
def camera(args, ctx):
    press("camera", args, ctx)


@plugin.action("hand", "Meetings: raise / lower hand", fields=fields(APP_CHOICE[:2]))
def hand(args, ctx):
    press("hand", args, ctx)


@plugin.action("share", "Meetings: share screen", fields=fields(APP_CHOICE[:2]))
def share(args, ctx):
    press("share", args, ctx)


@plugin.action("leave", "Meetings: leave the call", fields=fields(APP_CHOICE[:2]))
def leave(args, ctx):
    press("leave", args, ctx)


@plugin.action("deafen", "Discord: deafen", fields=fields(APP_CHOICE[2:]))
def deafen(args, ctx):
    press("deafen", args, ctx)
