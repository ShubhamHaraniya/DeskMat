"""Controls Home Assistant through its REST API: lights (Philips Hue and others), plugs, scenes, scripts."""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

from deskmat.plugin import Plugin, PluginError, multiline, secret, text

plugin = Plugin(
    "Home Assistant",
    description="Lights, plugs, scenes and scripts, plus one sensor as a live value.",
    author="DeskMat",
    settings=[
        text("url", "Address", default="http://homeassistant.local:8123"),
        secret("token", "Access token", hint="In Home Assistant: your profile > Security > Long-lived access tokens"),
        text("sensor", "Sensor for the live value", hint="For example sensor.living_room_temperature. Optional."),
    ],
)

ENTITY = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")


class SameHost(urllib.request.HTTPRedirectHandler):
    """Follows redirects only on the same server, so the token never ends up somewhere else."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if (old.scheme, old.netloc) != (new.scheme, new.netloc):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


opener = urllib.request.build_opener(SameHost)


def call(settings: dict, method: str, path: str, data: dict | None = None):
    if not settings["token"]:
        raise PluginError("enter the access token in the Home Assistant plugin's settings")
    base = settings["url"].strip().rstrip("/")
    if not base.lower().startswith(("http://", "https://")):
        raise PluginError("the Home Assistant address must start with http:// or https://")
    req = urllib.request.Request(
        f"{base}/api/{path}", method=method, data=None if data is None else json.dumps(data).encode(),
        headers={"Authorization": f"Bearer {settings['token']}", "Content-Type": "application/json"})
    try:
        with opener.open(req, timeout=8) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        why = {401: "the access token was refused", 404: "unknown entity or service", 400: "bad request"}
        raise PluginError(f"Home Assistant: {why.get(e.code, e.code)}") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise PluginError(f"cannot reach Home Assistant: {getattr(e, 'reason', e)}") from e


def entity_id(value: str) -> str:
    value = value.strip()
    if not ENTITY.match(value):
        raise PluginError(f"'{value}' is not an entity id like light.desk")
    return value


@plugin.action("toggle", "Home Assistant: toggle", fields=[
    text("entity", "Entity", default="light.desk", required=True, hint="Any light, switch, plug, fan...")])
def toggle(args, ctx):
    call(ctx.settings, "POST", "services/homeassistant/toggle", {"entity_id": entity_id(args["entity"])})


@plugin.action("service", "Home Assistant: run an action", fields=[
    text("service", "Action", default="light.turn_on", required=True, hint="Such as scene.turn_on or script.turn_on"),
    text("entity", "Entity", hint="Such as scene.movie_night. Optional."),
    multiline("data", "Extra data (JSON)", hint='Such as {"brightness_pct": 40}. Optional.')])
def service(args, ctx):
    domain, name = entity_id(args["service"]).split(".")
    try:
        data = json.loads(args["data"]) if args["data"].strip() else {}
    except ValueError as e:
        raise PluginError(f"the extra data is not valid JSON: {e}") from e
    if not isinstance(data, dict):
        raise PluginError("the extra data must be a JSON object")
    if args["entity"].strip():
        data["entity_id"] = entity_id(args["entity"])
    call(ctx.settings, "POST", f"services/{domain}/{name}", data)


@plugin.metric("sensor", "Home Assistant sensor", every=10)
def sensor(settings):
    if not settings["sensor"].strip() or not settings["token"]:
        return None
    state = call(settings, "GET", f"states/{entity_id(settings['sensor'])}").get("state")
    try:
        return float(state)
    except (TypeError, ValueError):
        return None      # "unavailable", "on"...
