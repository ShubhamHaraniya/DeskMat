"""Controls Spotify through its Web API: play, skip, like the song, volume, shuffle, a playlist, and shows
the current song on a tile.

Setup, once: make an app at https://developer.spotify.com/dashboard (any name), add the Redirect URI
http://127.0.0.1:8888/callback, tick "Web API", and copy its Client ID into this plugin's settings. Then
press a tile with "Spotify: sign in" and allow DeskMat in the browser. No password or secret is stored:
DeskMat keeps only a refresh token, encrypted with your Windows account.
Most controls need Spotify Premium (Spotify's rule); the current song works without it.
"""
import base64
import hashlib
import http.server
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

from deskmat.plugin import Plugin, PluginError, choice, number, secret, switch, text

REDIRECT = "http://127.0.0.1:8888/callback"
SCOPES = "user-read-playback-state user-modify-playback-state user-read-currently-playing user-library-modify"
API = "https://api.spotify.com/v1"
TOKEN_URL = "https://accounts.spotify.com/api/token"

plugin = Plugin(
    "Spotify",
    description="Play, skip, like, volume, shuffle and playlists, plus the current song on a tile.",
    author="DeskMat",
    settings=[
        text("client_id", "Client ID", hint="From your app at developer.spotify.com/dashboard. Its Redirect URI must "
                                            "be http://127.0.0.1:8888/callback"),
        secret("refresh_token", "Sign-in", hint="Filled in by the 'Spotify: sign in' action"),
    ],
)

_token = {"value": "", "until": 0.0}
_lock = threading.Lock()


def _post_form(url: str, form: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:   # noqa: S310 - fixed https URL
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:200]
        raise PluginError(f"Spotify refused the sign-in ({e.code}): {detail}") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise PluginError(f"can't reach Spotify: {getattr(e, 'reason', e)}") from e


def access_token(ctx) -> str:
    with _lock:
        if _token["value"] and time.time() < _token["until"] - 30:
            return _token["value"]
        cid, refresh = ctx.settings["client_id"].strip(), ctx.settings["refresh_token"]
        if not cid:
            raise PluginError("enter your Client ID in the Spotify plugin's settings")
        if not refresh:
            raise PluginError("press a tile with 'Spotify: sign in' first")
        r = _post_form(TOKEN_URL, {"grant_type": "refresh_token", "refresh_token": refresh, "client_id": cid})
        _token["value"], _token["until"] = r["access_token"], time.time() + float(r.get("expires_in", 3600))
        if r.get("refresh_token") and r["refresh_token"] != refresh:
            ctx.save_setting("refresh_token", r["refresh_token"])
        return _token["value"]


def api(ctx, method: str, path: str, body: dict | None = None):
    req = urllib.request.Request(API + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {access_token(ctx)}",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:    # noqa: S310 - fixed https URL
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        if e.code == 401:
            _token["until"] = 0
        why = {401: "the sign-in expired, press 'Spotify: sign in' again", 403: "this needs Spotify Premium",
               404: "no Spotify is playing anywhere. Start it on the PC or phone first", 429: "too many requests"}
        raise PluginError(f"Spotify: {why.get(e.code, e.code)}") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise PluginError(f"can't reach Spotify: {getattr(e, 'reason', e)}") from e


@plugin.action("login", "Spotify: sign in", hint="Opens the browser to allow DeskMat once.")
def login(args, ctx):
    cid = ctx.settings["client_id"].strip()
    if not cid:
        raise PluginError("enter your Client ID in the Spotify plugin's settings first")
    verifier = secrets.token_urlsafe(64)[:96]
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    got: dict = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if urllib.parse.urlsplit(self.path).path == "/callback" and q.get("state", [""])[0] == state:
                got["code"], got["error"] = q.get("code", [""])[0], q.get("error", [""])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = "DeskMat can now control Spotify. You can close this tab." if got.get("code") \
                else "Spotify didn't allow it. You can close this tab."
            self.wfile.write(f"<p style='font:18px sans-serif'>{msg}</p>".encode())

        def log_message(self, *a):
            pass

    try:
        server = http.server.HTTPServer(("127.0.0.1", 8888), Handler)
    except OSError as e:
        raise PluginError("port 8888 is in use by another program, so the sign-in can't finish") from e
    server.timeout = 0.5
    url = "https://accounts.spotify.com/authorize?" + urllib.parse.urlencode({
        "client_id": cid, "response_type": "code", "redirect_uri": REDIRECT, "scope": SCOPES, "state": state,
        "code_challenge_method": "S256", "code_challenge": challenge})
    webbrowser.open(url)
    try:
        end = time.monotonic() + 100
        while "code" not in got and time.monotonic() < end:
            server.handle_request()
            ctx.sleep(0)
    finally:
        server.server_close()
    if not got.get("code"):
        raise PluginError("the sign-in was cancelled" if got.get("error") else "the sign-in took too long")
    r = _post_form(TOKEN_URL, {"grant_type": "authorization_code", "code": got["code"], "redirect_uri": REDIRECT,
                               "client_id": cid, "code_verifier": verifier})
    ctx.save_setting("refresh_token", r["refresh_token"])
    _token["value"], _token["until"] = r["access_token"], time.time() + float(r.get("expires_in", 3600))
    return "Signed in to Spotify"


@plugin.action("play", "Spotify: play / pause / skip", fields=[
    choice("do", "Do", [("toggle", "Play / pause"), ("play", "Play"), ("pause", "Pause"), ("next", "Next"),
                        ("previous", "Previous")])])
def play(args, ctx):
    do = args["do"]
    if do == "toggle":
        state = api(ctx, "GET", "/me/player")
        do = "pause" if state and state.get("is_playing") else "play"
    method = "POST" if do in ("next", "previous") else "PUT"
    api(ctx, method, f"/me/player/{do}")


@plugin.action("like", "Spotify: like this song")
def like(args, ctx):
    now = api(ctx, "GET", "/me/player/currently-playing")
    item = (now or {}).get("item") or {}
    if not item.get("id"):
        raise PluginError("nothing is playing")
    api(ctx, "PUT", "/me/tracks?ids=" + item["id"])
    return f"♥ {item.get('name', '')}"


@plugin.action("volume", "Spotify: volume", fields=[number("volume", "Volume", default=50, min=0, max=100)])
def volume(args, ctx):
    api(ctx, "PUT", f"/me/player/volume?volume_percent={int(args['volume'])}")


@plugin.action("shuffle", "Spotify: shuffle", fields=[switch("on", "Shuffle on", default=True)])
def shuffle(args, ctx):
    api(ctx, "PUT", f"/me/player/shuffle?state={'true' if args['on'] else 'false'}")


@plugin.action("playlist", "Spotify: play a playlist or album", fields=[
    text("uri", "Link", required=True, hint="Share > Copy link, e.g. https://open.spotify.com/playlist/...")])
def playlist(args, ctx):
    link = args["uri"].strip()
    parts = urllib.parse.urlsplit(link).path.strip("/").split("/") if link.startswith("http") else link.split(":")[1:]
    parts = [p for p in parts if p and not p.startswith("intl-")]
    if len(parts) < 2 or parts[-2] not in ("playlist", "album", "artist"):
        raise PluginError("that is not a Spotify playlist, album or artist link")
    api(ctx, "PUT", "/me/player/play", {"context_uri": f"spotify:{parts[-2]}:{parts[-1]}"})


@plugin.status("song", "Spotify: current song", every=3)
def song(args, ctx):
    now = api(ctx, "GET", "/me/player/currently-playing")
    item = (now or {}).get("item") or {}
    if not item:
        return {"label": "Spotify", "sub": "nothing playing", "on": False}
    artists = ", ".join(a.get("name", "") for a in item.get("artists") or [])
    return {"label": item.get("name", ""), "sub": artists, "on": bool(now.get("is_playing"))}
