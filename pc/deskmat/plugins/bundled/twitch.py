"""Twitch: stream markers, clips, ads, chat messages and the stream title, plus viewers on a tile.

Setup, once: make an application at https://dev.twitch.tv/console/apps (category "Other", client type
"Public", any OAuth Redirect URL such as http://localhost), copy its Client ID into this plugin's
settings, then press a tile with "Twitch: sign in" and enter the code Twitch shows. DeskMat keeps only
the sign-in tokens, encrypted with your Windows account.
"""
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

from deskmat.plugin import Plugin, PluginError, choice, secret, text

SCOPES = "channel:manage:broadcast clips:edit channel:edit:commercial user:write:chat channel:read:subscriptions"
HELIX = "https://api.twitch.tv/helix"

plugin = Plugin(
    "Twitch",
    description="Markers, clips, ads, chat messages and title, plus viewers as a live value.",
    author="DeskMat",
    settings=[
        text("client_id", "Client ID", hint="From your app at dev.twitch.tv/console/apps (client type Public)"),
        secret("refresh_token", "Sign-in", hint="Filled in by 'Twitch: sign in'"),
    ],
)

_tok = {"access": "", "until": 0.0, "user": ""}
_lock = threading.Lock()


def _post(url: str, form: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:   # noqa: S310 - fixed https URL
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read()) | {"_status": e.code}
        except ValueError:
            raise PluginError(f"Twitch refused ({e.code})") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise PluginError(f"can't reach Twitch: {getattr(e, 'reason', e)}") from e


def token(ctx) -> str:
    with _lock:
        if _tok["access"] and time.time() < _tok["until"] - 60:
            return _tok["access"]
        cid, refresh = ctx.settings["client_id"].strip(), ctx.settings["refresh_token"]
        if not cid:
            raise PluginError("enter your Client ID in the Twitch plugin's settings")
        if not refresh:
            raise PluginError("press a tile with 'Twitch: sign in' first")
        r = _post("https://id.twitch.tv/oauth2/token", {"grant_type": "refresh_token", "refresh_token": refresh,
                                                        "client_id": cid})
        if "access_token" not in r:
            raise PluginError("the Twitch sign-in expired, press 'Twitch: sign in' again")
        _tok["access"], _tok["until"] = r["access_token"], time.time() + float(r.get("expires_in", 3600))
        if r.get("refresh_token") and r["refresh_token"] != refresh:
            ctx.save_setting("refresh_token", r["refresh_token"])
        return _tok["access"]


def helix(ctx, method: str, path: str, body: dict | None = None):
    req = urllib.request.Request(HELIX + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {token(ctx)}",
                                          "Client-Id": ctx.settings["client_id"].strip(),
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:    # noqa: S310 - fixed https URL
            raw = r.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        if e.code == 401:
            _tok["until"] = 0
        try:
            msg = json.loads(e.read()).get("message", "")
        except ValueError:
            msg = ""
        raise PluginError(f"Twitch: {msg or e.code}") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise PluginError(f"can't reach Twitch: {getattr(e, 'reason', e)}") from e


def me(ctx) -> str:
    if not _tok["user"]:
        users = helix(ctx, "GET", "/users").get("data") or []
        if not users:
            raise PluginError("Twitch didn't say who you are")
        _tok["user"] = users[0]["id"]
    return _tok["user"]


@plugin.action("login", "Twitch: sign in", hint="Opens Twitch in the browser; enter the code it shows.")
def login(args, ctx):
    cid = ctx.settings["client_id"].strip()
    if not cid:
        raise PluginError("enter your Client ID in the Twitch plugin's settings first")
    d = _post("https://id.twitch.tv/oauth2/device", {"client_id": cid, "scopes": SCOPES})
    if "device_code" not in d:
        raise PluginError(f"Twitch refused: {d.get('message', 'check the Client ID (client type must be Public)')}")
    webbrowser.open(d["verification_uri"])
    end, interval = time.monotonic() + min(110, float(d.get("expires_in", 1800))), float(d.get("interval", 5))
    while time.monotonic() < end:
        ctx.sleep(interval)
        r = _post("https://id.twitch.tv/oauth2/token", {
            "client_id": cid, "scopes": SCOPES, "device_code": d["device_code"],
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
        if "access_token" in r:
            ctx.save_setting("refresh_token", r["refresh_token"])
            _tok.update(access=r["access_token"], until=time.time() + float(r.get("expires_in", 3600)), user="")
            return "Signed in to Twitch"
        if r.get("message") not in ("authorization_pending", "slow_down"):
            raise PluginError(f"Twitch sign-in: {r.get('message', 'refused')}")
    raise PluginError(f"the sign-in took too long. Code: {d.get('user_code', '')}")


@plugin.action("marker", "Twitch: stream marker", fields=[text("note", "Note")])
def marker(args, ctx):
    helix(ctx, "POST", "/streams/markers", {"user_id": me(ctx), "description": args["note"][:140]})
    return "Marker set"


@plugin.action("clip", "Twitch: make a clip")
def clip(args, ctx):
    r = helix(ctx, "POST", f"/clips?broadcaster_id={me(ctx)}")
    data = (r.get("data") or [{}])[0]
    return f"Clip: https://clips.twitch.tv/{data.get('id', '')}" if data.get("id") else "Clip made"


@plugin.action("ad", "Twitch: run an ad", fields=[choice("length", "Length", [(str(n), f"{n} s") for n in
                                                                            (30, 60, 90, 120, 150, 180)])])
def ad(args, ctx):
    helix(ctx, "POST", "/channels/commercial", {"broadcaster_id": me(ctx), "length": int(args["length"])})


@plugin.action("chat", "Twitch: chat message", fields=[text("message", "Message", required=True)])
def chat(args, ctx):
    uid = me(ctx)
    helix(ctx, "POST", "/chat/messages", {"broadcaster_id": uid, "sender_id": uid, "message": args["message"][:500]})


@plugin.action("title", "Twitch: stream title", fields=[text("title", "Title", required=True)])
def title(args, ctx):
    helix(ctx, "PATCH", f"/channels?broadcaster_id={me(ctx)}", {"title": args["title"][:140]})


@plugin.status("viewers", "Twitch: live and viewers", every=30)
def viewers(args, ctx):
    data = helix(ctx, "GET", f"/streams?user_id={me(ctx)}").get("data") or []
    if not data:
        return {"label": "Offline", "on": False}
    return {"label": f"{data[0].get('viewer_count', 0)} viewers", "sub": "Live", "on": True}
