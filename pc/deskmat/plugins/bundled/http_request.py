"""Calls a URL: webhooks, IFTTT, Node-RED, smart plugs, your own scripts..."""
import urllib.error
import urllib.parse
import urllib.request

from deskmat.plugin import Plugin, PluginError, choice, multiline, number, switch, text

plugin = Plugin("Web request", description="Calls a URL (webhooks, smart home, your own services).",
                author="DeskMat")


class SameHost(urllib.request.HTTPRedirectHandler):
    """Follows redirects only on the same server, so a key in a header never ends up somewhere else."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        old, new = urllib.parse.urlsplit(req.full_url), urllib.parse.urlsplit(newurl)
        if (old.scheme, old.netloc) != (new.scheme, new.netloc) and len(req.headers) > 1:
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


opener = urllib.request.build_opener(SameHost)


def parse_headers(lines: str) -> dict:
    headers = {}
    for line in lines.splitlines():
        if line.strip():
            name, sep, value = line.partition(":")
            if not sep or not name.strip():
                raise PluginError(f"header '{line.strip()}' should look like Name: value")
            headers[name.strip()] = value.strip()
    return headers


@plugin.action("send", "Web request", fields=[
    text("url", "Address", default="https://", required=True),
    choice("method", "Method", [(m, m) for m in ("GET", "POST", "PUT", "PATCH", "DELETE")]),
    multiline("body", "Body", hint="Sent as JSON unless you set a Content-Type header"),
    multiline("headers", "Headers", hint="One per line, for example Authorization: Bearer abc. "
                                         "Headers are part of the deck, so phones and backups contain them."),
    number("timeout", "Give up after (seconds)", default=10, min=1, max=30),
    switch("show", "Show the reply on the phone"),
])
def send(args, ctx):
    url = args["url"].strip()
    if not url.lower().startswith(("http://", "https://")):
        raise PluginError("the address must start with http:// or https://")
    headers = {"User-Agent": "DeskMat", **parse_headers(args["headers"])}
    data = args["body"].encode("utf-8") if args["body"] and args["method"] != "GET" else None
    if data and "content-type" not in {h.lower() for h in headers}:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=args["method"])
    try:
        with opener.open(req, timeout=args["timeout"]) as r:
            reply = r.read(4096).decode("utf-8", "replace").strip()
            status = r.status
    except urllib.error.HTTPError as e:
        raise PluginError(f"the server answered {e.code} {e.reason}") from e
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise PluginError(f"request failed: {getattr(e, 'reason', e)}") from e
    ctx.log.info("%s -> %s", args["method"], status)     # not the URL: it may contain a key
    return (reply[:200] or f"OK ({status})") if args["show"] else None
