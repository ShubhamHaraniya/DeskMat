"""Controls OBS Studio 28+ through its built-in WebSocket server (obs-websocket 5.x protocol).

Switch the server on in OBS: Tools > WebSocket Server Settings > Enable, then copy the password here.
Each press opens a short connection to OBS on this PC; nothing runs in the background.
"""
import asyncio
import base64
import hashlib

import aiohttp

from deskmat.plugin import Plugin, PluginError, choice, number, secret, text

plugin = Plugin(
    "OBS Studio",
    description="Scenes, streaming, recording, sources and mute in OBS 28 or newer.",
    author="DeskMat",
    settings=[
        text("host", "Address", default="127.0.0.1"),
        number("port", "Port", default=4455, min=1, max=65535),
        secret("password", "Password", hint="In OBS: Tools > WebSocket Server Settings > Show Connect Info"),
    ],
)


def auth_string(password: str, salt: str, challenge: str) -> str:
    """The answer obs-websocket expects, so the password itself is never sent."""
    secret_hash = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((secret_hash + challenge).encode()).digest()).decode()


async def _talk(settings: dict, requests) -> list[dict]:
    """Connects, then sends requests one by one. A request may be a function of the earlier answers."""
    timeout = aiohttp.ClientTimeout(total=8, sock_connect=3)
    url = f"ws://{settings['host']}:{int(settings['port'])}"
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.ws_connect(url, protocols=("obswebsocket.json",)) as ws:
            hello = (await ws.receive_json(timeout=3))["d"]
            identify = {"rpcVersion": 1, "eventSubscriptions": 0}
            auth = hello.get("authentication")
            if auth:
                if not settings["password"]:
                    raise PluginError("OBS asks for a password. Enter it in the OBS plugin's settings.")
                identify["authentication"] = auth_string(settings["password"], auth["salt"], auth["challenge"])
            await ws.send_json({"op": 1, "d": identify})
            reply = await ws.receive(timeout=3)
            if reply.type != aiohttp.WSMsgType.TEXT:
                raise PluginError("OBS refused the password" if ws.close_code == 4009 else "OBS closed the connection")
            answers: list[dict] = []
            for i, r in enumerate(requests):
                name, data = r(answers) if callable(r) else r
                await ws.send_json({"op": 6, "d": {"requestType": name, "requestId": str(i), "requestData": data}})
                while True:
                    msg = await ws.receive_json(timeout=5)
                    if msg.get("op") == 7 and msg["d"].get("requestId") == str(i):
                        break
                status = msg["d"]["requestStatus"]
                if not status["result"]:
                    raise PluginError(f"OBS: {status.get('comment') or name + ' failed'}")
                answers.append(msg["d"].get("responseData") or {})
            return answers


def obs(settings: dict, *requests) -> list[dict]:
    try:
        return asyncio.run(_talk(settings, requests))
    except (aiohttp.ClientError, OSError, asyncio.TimeoutError, TypeError, KeyError) as e:
        raise PluginError("cannot reach OBS. Is it running, with Tools > WebSocket Server Settings enabled?") from e


@plugin.action("scene", "OBS: switch scene", fields=[text("scene", "Scene name", required=True)])
def scene(args, ctx):
    obs(ctx.settings, ("SetCurrentProgramScene", {"sceneName": args["scene"]}))


@plugin.action("stream", "OBS: streaming", fields=[
    choice("op", "Do", [("ToggleStream", "Start / stop"), ("StartStream", "Start"), ("StopStream", "Stop")])])
def stream(args, ctx):
    r = obs(ctx.settings, (args["op"], {}))[0]
    if "outputActive" in r:
        return "Streaming" if r["outputActive"] else "Stream stopped"


@plugin.action("record", "OBS: recording", fields=[
    choice("op", "Do", [("ToggleRecord", "Start / stop"), ("StartRecord", "Start"), ("StopRecord", "Stop"),
                        ("ToggleRecordPause", "Pause / resume")])])
def record(args, ctx):
    r = obs(ctx.settings, (args["op"], {}))[0]
    if args["op"] == "ToggleRecord" and "outputActive" in r:
        return "Recording" if r["outputActive"] else "Recording stopped"


@plugin.action("mute", "OBS: mute an audio source", fields=[
    text("input", "Audio source name", default="Mic/Aux", required=True),
    choice("op", "Do", [("toggle", "Mute / unmute"), ("mute", "Mute"), ("unmute", "Unmute")])])
def mute(args, ctx):
    if args["op"] == "toggle":
        r = obs(ctx.settings, ("ToggleInputMute", {"inputName": args["input"]}))[0]
        return f"{args['input']} {'muted' if r.get('inputMuted') else 'on'}"
    obs(ctx.settings, ("SetInputMute", {"inputName": args["input"], "inputMuted": args["op"] == "mute"}))


@plugin.action("source", "OBS: show or hide a source", fields=[
    text("scene", "Scene name", required=True), text("source", "Source name", required=True),
    choice("op", "Do", [("toggle", "Show / hide"), ("show", "Show"), ("hide", "Hide")])])
def source(args, ctx):
    sc = args["scene"]

    def item(answers):
        return {"sceneName": sc, "sceneItemId": answers[0]["sceneItemId"]}

    steps = [("GetSceneItemId", {"sceneName": sc, "sourceName": args["source"]})]
    if args["op"] == "toggle":
        steps.append(lambda a: ("GetSceneItemEnabled", item(a)))
        steps.append(lambda a: ("SetSceneItemEnabled", {**item(a), "sceneItemEnabled": not a[1]["sceneItemEnabled"]}))
    else:
        steps.append(lambda a: ("SetSceneItemEnabled", {**item(a), "sceneItemEnabled": args["op"] == "show"}))
    obs(ctx.settings, *steps)


@plugin.action("extra", "OBS: virtual camera / replay", fields=[
    choice("op", "Do", [("ToggleVirtualCam", "Virtual camera on / off"), ("SaveReplayBuffer", "Save the replay"),
                        ("ToggleReplayBuffer", "Replay buffer on / off")])])
def extra(args, ctx):
    obs(ctx.settings, (args["op"], {}))


@plugin.metric("fps", "OBS frame rate", unit="fps", max=60, every=3)
def fps(settings):
    return obs(settings, ("GetStats", {}))[0].get("activeFps")


@plugin.metric("cpu", "OBS CPU use", unit="%", max=100, every=3)
def cpu(settings):
    return obs(settings, ("GetStats", {}))[0].get("cpuUsage")
