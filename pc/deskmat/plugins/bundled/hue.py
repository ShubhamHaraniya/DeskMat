"""Philips Hue lights, straight from the Hue Bridge on your network (no Home Assistant needed).

Setup, once: enter the bridge's address (the Hue app shows it under Settings > Bridges > i), press the
round button on the bridge, and within 30 seconds press a tile with "Hue: connect to the bridge".
"""
import json
import re
import socket
import urllib.error
import urllib.request

from deskmat.plugin import Plugin, PluginError, choice, number, secret, text

plugin = Plugin(
    "Philips Hue",
    description="Lights and rooms on/off, brightness and scenes, from the Hue Bridge.",
    author="DeskMat",
    settings=[
        text("bridge", "Bridge address", hint="For example 192.168.1.40"),
        secret("username", "Bridge key", hint="Filled in by 'Hue: connect to the bridge'"),
    ],
)

ADDRESS = re.compile(r"^[A-Za-z0-9.-]{1,80}$")
ID = re.compile(r"^[A-Za-z0-9-]{1,40}$")


def call(ctx, method: str, path: str, body=None, need_key=True):
    bridge = ctx.settings["bridge"].strip()
    if not ADDRESS.match(bridge):
        raise PluginError("enter the Hue Bridge's address in the plugin's settings")
    key = ctx.settings["username"]
    if need_key and not key:
        raise PluginError("press a tile with 'Hue: connect to the bridge' first")
    url = f"http://{bridge}/api" + (f"/{key}" if need_key else "") + path
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=5) as r:    # noqa: S310 - the bridge on this network
            data = json.loads(r.read() or b"null")
    except (urllib.error.URLError, OSError, ValueError, socket.timeout) as e:
        raise PluginError(f"can't reach the Hue Bridge: {getattr(e, 'reason', e)}") from e
    errors = [x["error"] for x in data if isinstance(x, dict) and "error" in x] if isinstance(data, list) else []
    if errors:
        raise PluginError(f"Hue: {errors[0].get('description', 'error')}")
    return data


def target(args) -> str:
    tid = args["id"].strip()
    if not ID.match(tid):
        raise PluginError("enter the number of the light or room (the plugin's 'Hue: list' shows them)")
    return f"/{'lights' if args['what'] == 'light' else 'groups'}/{tid}"


WHAT = [choice("what", "What", [("group", "A room or zone"), ("light", "One light")]),
        text("id", "Its number", default="1", hint="Press a tile with 'Hue: list my lights and rooms' to see them")]


@plugin.action("connect", "Hue: connect to the bridge", hint="Press the bridge's round button first.")
def connect(args, ctx):
    r = call(ctx, "POST", "", {"devicetype": "deskmat#pc"}, need_key=False)
    user = next((x["success"]["username"] for x in r if isinstance(x, dict) and "success" in x), None)
    if not user:
        raise PluginError("press the round button on the bridge, then this tile within 30 seconds")
    ctx.save_setting("username", user)
    return "Connected to the Hue Bridge"


@plugin.action("list", "Hue: list my lights and rooms")
def list_all(args, ctx):
    lights = call(ctx, "GET", "/lights") or {}
    groups = call(ctx, "GET", "/groups") or {}
    parts = [f"room {k}: {v.get('name')}" for k, v in groups.items()] + \
            [f"light {k}: {v.get('name')}" for k, v in lights.items()]
    ctx.log.info("Hue: %s", "; ".join(parts))
    return "; ".join(parts)[:900] or "no lights found"


@plugin.action("switch", "Hue: on / off", fields=WHAT + [
    choice("do", "Do", [("toggle", "Switch on/off"), ("on", "On"), ("off", "Off")])])
def switch(args, ctx):
    path = target(args)
    on = args["do"] == "on"
    if args["do"] == "toggle":
        info = call(ctx, "GET", path)
        state = info.get("state" if args["what"] == "light" else "action", {})
        on = not (info.get("state", {}).get("any_on") if args["what"] == "group" else state.get("on"))
    call(ctx, "PUT", path + ("/state" if args["what"] == "light" else "/action"), {"on": on})


@plugin.action("brightness", "Hue: brightness", fields=WHAT + [number("level", "Brightness %", default=60, min=1,
                                                                        max=100)])
def brightness(args, ctx):
    path = target(args)
    call(ctx, "PUT", path + ("/state" if args["what"] == "light" else "/action"),
         {"on": True, "bri": max(1, round(args["level"] * 254 / 100))})


@plugin.action("scene", "Hue: scene", fields=[text("room", "Room number", default="1"),
                                              text("scene", "Scene name", required=True)])
def scene(args, ctx):
    scenes = call(ctx, "GET", "/scenes") or {}
    want = args["scene"].strip().lower()
    match = [k for k, v in scenes.items() if str(v.get("name", "")).lower() == want
             and str(v.get("group", args["room"])) == args["room"].strip()]
    if not match:
        raise PluginError(f"no scene called '{args['scene']}' in room {args['room']}")
    call(ctx, "PUT", f"/groups/{args['room'].strip()}/action", {"scene": match[0]})


@plugin.status("light", "Hue: on or off", fields=WHAT, every=5)
def status(args, ctx):
    info = call(ctx, "GET", target(args))
    on = info.get("state", {}).get("any_on") if args["what"] == "group" else info.get("state", {}).get("on")
    return {"on": bool(on), "sub": "on" if on else "off"}
