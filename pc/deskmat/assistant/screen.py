"""The assistant's screen abilities: switch to an open window or tab, open a new tab, look at what's in a window,
click and type in apps, and point at things. Used by the built-in commands and by the AI's step-by-step tasks.

The desktop helper (`desk`, see platform/windows/desk.py) does the Windows work; everything here decides what to
do, asks before anything that sends, buys, deletes or posts, and says what happened.
"""
from __future__ import annotations

import asyncio
import logging
import re
import secrets
import time
from urllib.parse import quote_plus

from .tools import Plan, as_url

log = logging.getLogger(__name__)

SURE = 0.74               # how well a description must fit to switch straight away
CLOSE_ENOUGH = 0.6        # ...or at least this, to switch and say which one it picked
from .safety import is_password, is_sensitive  # noqa: E402 - what is asked about first, in every language
_CLICK_TAIL = re.compile(r"\s+(?:in|on|of) (?:the |this |my )?(?:current |same )?(?:tab|page|window|screen|folder|app)$|"
                         r"\s+(?:button|link|option)$", re.I)
RESULT_TARGET = re.compile(r"^(?:the )?(?:first|second|third|fourth|fifth|last|top|1st|2nd|3rd) "
                           r"(?:link|result|site|website|video|short|product|item|one)s?\b", re.I)
VISUAL_TARGET = re.compile(r"\b(?:icon|picture|image|photo|thumbnail|logo|avatar|cross|x mark|arrow|gear|cog|"
                           r"three dots|dots|hamburger|heart|star|bell|plus)\b", re.I)
BROWSER_APPS = ("Chrome", "Edge", "Firefox", "Brave", "Opera", "Vivaldi", "Arc")
CHAT_APPS = ("WhatsApp", "Telegram", "Slack", "Discord", "Teams", "Outlook", "Signal", "Messenger", "Instagram")
CHATTY_FIELD = re.compile(r"\b(?:message|chat|reply|comment|post|tweet|email|mail|compose|write a)\b", re.I)
# A request that needs the screen tools at all (anything else gets the smaller tool list: small models do better)
SCREEN_ASK = re.compile(r"\b(?:click|tap|press|type|write|fill|send|reply|message|select|choose|pick|tick|check|uncheck|"
                        r"enable|disable|subscribe|like|comment|post|sign ?in|log ?in|add|create|rename|delete|remove|"
                        r"download|upload|book|order|for me|on (?:this|the) (?:page|screen|site|window|app)|"
                        r"button|link|menu|tab|field|form|setting|look|see|screen|where|switch|go to|find)\b", re.I)


def _short_name(item: dict) -> str:
    name = (item.get("name") or "").strip()
    name = re.sub(r"\s+[-\u2013|]\s+(?:YouTube|Google Chrome|Microsoft Edge|Brave|Mozilla Firefox)$", "", name)
    if item.get("kind") == "tab":
        return name[:50] or item.get("app", "the tab")
    app = item.get("app") or ""
    return app if not name or len(name) > 50 else (f"{name}" if app.lower() in name.lower() else f"{app}: {name}")[:60]


def describe(elems: list[dict], limit: int = 90) -> str:
    """The element list as the AI sees it: one line each, numbered."""
    lines = []
    for n, e in enumerate(elems[:limit], 1):
        val = f" = \u201C{e['value'][:30]}\u201D" if e.get("value") else ""
        # the app's own id is often English when the screen is in Hindi or Gujarati: a second way to match
        aid = f" (id: {e['auto_id']})" if e.get("auto_id") and not str(e["auto_id"]).isdigit() else ""
        pw = " (password)" if e.get("password") else ""
        lines.append(f"[{n}] {e['role']} \u201C{e['name'][:60]}\u201D{val}{aid}{pw}")
    return "\n".join(lines) if lines else "(nothing clickable found)"



class ScreenSkills:
    """Mixed into Assistant. Needs self.desk (or None), self.run, self.tools, self.events, self._pending."""

    desk = None
    _elems: list[dict] = []
    _elems_hwnd: int | None = None
    _via_ai = False

    def _hwnd(self) -> int | None:
        return (self.tools.ctx or {}).get("hwnd")

    def _app(self) -> str:
        return (self.tools.ctx or {}).get("app") or "this window"

    def _step(self, text: str) -> None:
        self.events({"t": "step", "text": text})

    def _ask_first(self, question: str, plan: Plan) -> dict:
        token = secrets.token_urlsafe(8)
        self._expire()
        self._pending[token] = (time.monotonic(), [plan], question)
        return {"ok": True, "say": question, "confirm": {"token": token, "text": question}}

    def _no_desk(self) -> dict:
        return {"say": "That only works on the PC with DeskMat running on Windows.", "ok": False}

    # ---- open: switch to it when it's already open ------------------------------------------------
    async def _switch_if_open(self, plan: Plan) -> dict | None:
        """For 'open X' and searches: use the tab or window that's already there. None = open it as usual."""
        if not self.desk:
            return None
        try:
            if plan.data.get("reuse"):
                site = plan.data["reuse"]
                item = await self.desk.find_open(site, "tab")
                if not item:
                    return None
                self._step(f"Using your {site} tab")
                await self.desk.go(item)
                await self._keys(["ctrl", "l"])
                ok, err = await self.run({"type": "text", "text": plan.data["url"], "enter": True}, "")
                if not ok:
                    return None
                return {"ok": True, "say": plan.say, "did": [plan.say],
                        "acts": [{"icon": "globe", "text": f"{site} \u00B7 same tab", "ok": True}]}
            name = plan.data.get("switch")
            if not name:
                return None
            item = await self.desk.find_open(name, plan.data.get("kind"))
            if not item:
                return None
            await self.desk.go(item)
            say = f"Switched to {name}." if item.get("kind") == "window" else f"Here's your {name} tab."
            return {"ok": True, "say": say, "did": [say],
                    "acts": [{"icon": "window", "text": _short_name(item), "ok": True}]}
        except Exception as e:  # noqa: BLE001 - fall back to opening it
            log.info("Assistant: couldn't check open windows: %s", e)
            return None

    async def _point_by_eye(self, target: str):
        """Not in Windows' list and not readable text (an icon, a picture): ask the vision model, if there is one."""
        eyes = getattr(self, "eyes", None)
        if eyes is None or not getattr(self, "vision", False) or not await eyes.ready():
            return None
        self._step(f"Looking for \u201C{target}\u201D")
        return await self.screen_agent.locate(target)

    async def _keys(self, keys: list[str]) -> None:
        await self.run({"type": "hotkey", "keys": keys}, "")

    # ---- go to a window or tab by what's in it ------------------------------------------------------------
    async def _go_to(self, description: str, failed: str | None = None, closest: bool = True, suggest: str = "") -> dict:
        """Switches to the window or tab a description fits. closest=False (a built-in command, with the AI there
        to ask): only a sure match is used; anything less goes to the AI, which sees every open window and tab
        ("open LinkedIn in a new Chrome window" once switched to a "New tab" as the "closest match")."""
        if not self.desk:
            return {"say": failed, "ok": False} if failed else self._no_desk()
        self._step("Looking through your windows")
        desc = description
        if re.fullmatch(r"(?:the )?(?:tab|window|one|video|song|music)?\s*(?:that'?s |which is |where )?"
                        r"(?:the )?(?:music|song|video|sound|audio)?\s*(?:is )?(?:playing|running|on)?", desc.lower().strip()):
            desc = await self.desk.playing_title() or desc          # "the tab that's playing"
        try:
            item, score, _ = await self.desk.find_place(desc)
        except Exception as e:  # noqa: BLE001 - a busy app kept Windows from answering
            log.info("Assistant: window list failed: %r", e)
            item, score = None, 0.0
            if failed is not None:
                return {"say": failed, "ok": False}
        if item and score >= SURE:
            await self.desk.go(item)
            return {"ok": True, "say": f"Here's {_short_name(item)}.", "did": ["Switched."],
                    "acts": [{"icon": "window", "text": _short_name(item), "ok": True}]}
        if failed is None:
            plan = self.tools.t_open({"name": description})
            if not plan.error and not plan.special and plan.actions:
                out = await self._carry_out([plan], "")
                if out.get("ok"):
                    return {**out, "say": f"It wasn't open, so I opened it. {out.get('say', '')}".strip()}
        if item and score >= CLOSE_ENOUGH and closest:
            await self.desk.go(item)
            return {"ok": True, "say": f"Closest match: {_short_name(item)}.", "did": ["Switched."],
                    "acts": [{"icon": "window", "text": _short_name(item), "ok": True}]}
        if suggest:                                  # "Open Mission": nothing by that name, but Meesho sounds like it
            return self._ask_first(f"I couldn't find \u201C{description}\u201D. Did you mean {suggest}?",
                                   self.tools.t_open({"name": suggest}))
        try:
            places = await self.desk.places()
        except Exception:  # noqa: BLE001
            places = []
        body = "\n".join("\u2022 " + _short_name(p) for p in places[:8])
        return {"say": failed or f"I couldn't find a window or tab with \u201C{description}\u201D.", "ok": False,
                "card": {"title": "Open right now", "body": body} if body else None}

    # ---- chats: "open riya chat", "send hi to riya", "message I'll be late" ---------------------------------
    async def _chat(self, op: str, name: str, text: str, app: str) -> dict:
        """Done directly with Windows' list of the chat app's controls, never by a model guessing where to click
        (it once clicked "Status" instead of the message box): the chat row by name (searching for it when it
        isn't in the list), then the message box by name. Sending always asks first, naming who it goes to."""
        if not self.desk:
            return self._no_desk()
        wanted = [app.title() if app.lower() not in ("whatsapp",) else "WhatsApp"] if app else list(CHAT_APPS)
        item = None
        for a in wanted:
            try:
                item = await self.desk.find_open(a, "window")
            except Exception:  # noqa: BLE001
                item = None
            if item:
                break
        acts: list[dict] = []
        if item:
            await self.desk.go(item)
            hwnd = item.get("hwnd")
            self.tools.ctx = {"app": item.get("app"), "title": item.get("name"), "hwnd": hwnd, "exe": item.get("exe", "")}
            acts.append({"icon": "window", "text": item.get("app") or wanted[0], "ok": True})
        else:
            opened = await self._carry_out([self.tools.t_open({"name": wanted[0]})], "")
            if not opened.get("ok"):
                return {"say": f"I couldn't open {wanted[0]}.", "ok": False}
            acts.extend(opened.get("acts", []))
            await asyncio.sleep(2.5)                     # the app's window has to be up before looking at it
            item = await self.desk.find_open(wanted[0], "window")
            hwnd = (item or {}).get("hwnd")
            if not hwnd:
                return {"say": f"{wanted[0]} didn't open in time. Try again in a moment.", "ok": False, "acts": acts}
        where = (item or {}).get("app") or wanted[0]
        await asyncio.sleep(0.3)
        label = ""
        if name:
            self._step(f"Finding {name}")
            cached = self.desk.labels(hwnd, max_age=8.0) if hasattr(self.desk, "labels") else None
            elems = cached or await self.desk.look(hwnd)        # read while you were talking, when it can be
            row, near = _chat_row(elems, name)
            if row is None and cached:
                elems = await self.desk.look(hwnd)
                row, near = _chat_row(elems, name)
            if row is None:
                # Typed with the keyboard, like a person: WhatsApp's boxes are web pages inside the app, and
                # setting their value through Windows changed nothing on screen (nothing was searched or sent).
                search = _search_box(elems)
                if search is not None:
                    self.desk.highlight(search["box"], "", 0.5)
                    await self.desk.click_at(search["box"])
                else:
                    await self._keys(["ctrl", "f"])
                await asyncio.sleep(0.3)
                await self._keys(["ctrl", "a"])
                await self.run({"type": "text", "text": name, "enter": False}, "")
                await asyncio.sleep(1.2)
                elems = await self.desk.look(hwnd)
                row, near2 = _chat_row([e for e in elems if e.get("role") != "text field"], name)
                near = near or near2
            if row is None:
                if near:
                    return {**self._ask_first(f"I couldn't find \u201C{name}\u201D in {where}. Did you mean {near}?",
                                              Plan("", special="chat", data={"op": op, "name": near, "text": text,
                                                                             "app": app})), "acts": acts}
                return {"say": f"I couldn't find \u201C{name}\u201D in {where}.", "ok": False, "acts": acts}
            label = _chat_label(row)
            self.desk.highlight(row["box"], "", 0.6)
            if not await self.desk.click(row):
                await self.desk.click_at(row["box"])
            acts.append({"icon": "chat", "text": label, "ok": True})
            await asyncio.sleep(0.8)
        if op in ("open", "search"):
            return {"ok": True, "say": f"Opened {label}." if label else f"Here's {where}.", "did": ["Opened the chat."],
                    "acts": acts}
        if not text:
            return {"say": "What should the message say?", "ok": False, "acts": acts}
        elems = await self.desk.look(hwnd)
        box = _message_box(elems)
        if box is None:
            try:
                box = await self.desk.field(hwnd, None)
            except Exception:  # noqa: BLE001
                box = None
        if box is None or _search_box([box]) is not None:
            return {"say": f"I couldn't find the message box in {where}. Is a chat open?", "ok": False, "acts": acts}
        if is_password(box):
            return {"say": "That's a password field: I never type into those.", "ok": False, "acts": acts}
        self._step("Writing the message")
        self.desk.highlight(box["box"], "", 0.6)
        await self.desk.click_at(box["box"])                # the keyboard goes to the message box
        await asyncio.sleep(0.25)
        ok, err = await self.run({"type": "text", "text": text, "enter": False}, "")
        if not ok:
            return {"say": err or "I couldn't type the message.", "ok": False, "acts": acts}
        acts.append({"icon": "kbd", "text": text[:60], "ok": True})
        to = f" to {label}" if label else " in the chat that's open"
        out = self._ask_first(f"Send \u201C{text[:80]}\u201D{to} on {where}?",
                              Plan("", special="chat_enter", data={"hwnd": hwnd, "box": box["box"], "to": label or where}))
        out["acts"] = acts
        return out

    async def _chat_enter(self, d: dict) -> dict:
        """After the yes: back to the chat, into the message box, Enter."""
        try:
            await self.desk.bring(d["hwnd"])
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(0.2)
        if d.get("box"):
            await self.desk.click_at(d["box"])
            await asyncio.sleep(0.1)
        await self._keys(["enter"])
        say = f"Sent to {d.get('to')}." if d.get("to") else "Sent."
        return {"ok": True, "say": say, "did": [say], "acts": [{"icon": "send", "text": say, "ok": True}]}

    # ---- new window ---------------------------------------------------------------------------------------
    async def _new_window(self, url: str = "") -> dict:
        """"Open Chrome in a new window", "open LinkedIn in a new Chrome window": Ctrl+N in the browser you use
        (it starts one when none is open), then the site, if one was named."""
        target = self._target(url) if url else ""
        hwnd = await self.desk.browser() if self.desk else None
        if hwnd:
            await self.desk.bring(hwnd)
            await self._keys(["ctrl", "n"])
            if target:
                await asyncio.sleep(0.5)                 # the new window has to be up before typing into it
                await self.run({"type": "text", "text": target, "enter": True}, "")
            say = "Opened it in a new window." if target else "New window."
            return {"ok": True, "say": say, "did": [say],
                    "acts": [{"icon": "window", "text": target or "New browser window", "ok": True}]}
        ok, err = await self.run({"type": "open_url", "url": target or "https://www.google.com"}, "")
        return {"ok": ok, "say": "Opened your browser." if ok else (err or "Couldn't open the browser.")}

    def _target(self, url: str) -> str:
        """A web address for a site, app or search words ("linkedin", "github.com", "arijit singh concert")."""
        if as_url(url):
            return as_url(url)
        app = self.tools.find_app(url)
        act = (app or {}).get("action") or {}
        return act.get("url", "") if act.get("type") == "open_url" else "https://www.google.com/search?q=" + quote_plus(url)

    # ---- new tab ----------------------------------------------------------------------------------------
    async def _new_tab(self, url: str) -> dict:
        target = self._target(url) if url else ""
        hwnd = await self.desk.browser() if self.desk else None
        if hwnd:
            await self.desk.bring(hwnd)
            await self._keys(["ctrl", "t"])
            if target:
                await asyncio.sleep(0.15)
                await self.run({"type": "text", "text": target, "enter": True}, "")
            return {"ok": True, "say": "New tab." if not target else "Opened it in a new tab.", "did": ["New tab."],
                    "acts": [{"icon": "globe", "text": target or "New tab", "ok": True}]}
        ok, err = await self.run({"type": "open_url", "url": target or "https://www.google.com"}, "")
        return {"ok": ok, "say": "Opened your browser." if ok else (err or "Couldn't open the browser.")}

    # ---- looking, clicking, typing ------------------------------------------------------------------------
    async def _look(self, want_picture: bool = False) -> dict:
        if not self.desk:
            return self._no_desk()
        hwnd = self._hwnd()
        if not hwnd:
            return {"say": "There's no window in front to look at.", "ok": False}
        self._step(f"Looking at {self._app()}")
        try:
            self._elems = await self.desk.look(hwnd)
        except Exception as e:  # noqa: BLE001
            return {"say": f"I couldn't look inside {self._app()}: {e}", "ok": False}
        self._elems_hwnd = hwnd
        title = (self.tools.ctx or {}).get("title", "")
        out = {"ok": True, "say": f"Window: {self._app()} \u2014 {title[:80]}\n{describe(self._elems)}"}
        if want_picture:
            pic = await self.desk.picture(hwnd, self._elems[:90])
            if pic:
                out["image"] = pic
        return out

    async def _element(self, target: str, roles: tuple[str, ...] = ()) -> dict | None:
        hwnd = self._hwnd()
        t = target.strip().lstrip("#[").rstrip("]")
        if t.isdigit() and self._elems and self._elems_hwnd == hwnd:
            n = int(t)
            return self._elems[n - 1] if 0 < n <= len(self._elems) else None
        if not hwnd:
            return None
        if roles:
            return await self.desk.field(hwnd, target)
        return await self.desk.find(hwnd, target)

    async def _click(self, target: str, elem: dict | None = None, approved: bool = False) -> dict:
        if not self.desk:
            return self._no_desk()
        target = _CLICK_TAIL.sub("", target.strip()).strip() or target
        if elem is None and RESULT_TARGET.match(target):     # "click the first link" = the first result
            from .results import kind_of, ordinal
            return await self._open_result(ordinal(target), kind_of(target))
        if elem is None and re.fullmatch(r"(?:the )?back(?: button| arrow)?", target, re.I) \
                and self._app() in BROWSER_APPS:
            await self._keys(["alt", "left"])                # a web page's Back: the browser's own
            return {"ok": True, "say": "Went back.", "did": ["Went back."], "acts": []}
        self._step(f"Finding \u201C{target}\u201D")
        box = None
        if elem is None:
            try:
                elem = await self._element(target)
            except Exception as e:  # noqa: BLE001
                log.info("Assistant: element search failed: %s", e)
                elem = None
        if elem is None and not approved:
            # said by sound ("tap into card" = Add to Cart): a control whose name sounds like it; a close one
            # is asked about, never clicked on a guess
            near, how = await self._sounds_like(target)
            if near is not None and how >= 0.74:
                elem = near
            elif near is not None and how >= 0.58:
                return self._ask_first(f"Click \u201C{near['name'][:50]}\u201D?",
                                       Plan("", special="click", data={"target": near["name"], "elem": near,
                                                                       "approved": True}))
        if elem is None:
            box = await self.desk.find_text(self._hwnd(), target)
            if box is None and (VISUAL_TARGET.search(target) or len(target.split()) <= 3):
                box = await self._point_by_eye(target)
                if box is not None and not await self._point_fits(box, target):
                    box = None
            if box is None:
                tile = self.tools.find_button(target)                  # one of their DeskMat buttons, then
                if tile:
                    return await self._carry_out([Plan(f"Pressed {tile['label']}.", [tile["action"]])], "")
                return {"say": f"I couldn't find \u201C{target}\u201D in {self._app()}.", "ok": False}
        name = (elem or {}).get("name") or target
        if not approved and is_sensitive(name):
            return self._ask_first(f"Click \u201C{name}\u201D in {self._app()}?",
                                   Plan("", special="click", data={"target": target, "elem": elem, "box": box,
                                                                   "approved": True}))
        self.desk.highlight((elem or {}).get("box") or box, "", 0.7)
        self._step(f"Clicking {name}")
        if elem is not None:
            ok = await self.desk.click(elem)
            if not ok and elem.get("box"):
                await self.desk.click_at(elem["box"])
                ok = True
        else:
            await self.desk.click_at(box)
            ok = True
        if ok and elem is not None and self._app() == "File Explorer" and elem.get("role") in ("list item", "item"):
            await asyncio.sleep(0.15)
            await self._keys(["enter"])                     # a file or folder: open it, not only select it
            return {"ok": True, "say": f"Opened {name}.", "did": [f"Opened {name}."],
                    "acts": [{"icon": "cursor", "text": name[:60], "ok": True}]}
        say = f"Clicked {name}." if ok else f"{name} didn't respond to a click."
        return {"ok": ok, "say": say, "did": [say] if ok else [],
                "acts": [{"icon": "cursor", "text": name[:60], "ok": ok}]}

    async def _open_item(self, name: str, folder: str = "") -> dict:
        """"Start the launch video in the Crucible folder", "open notes.txt": a file or folder inside the folder
        in front (or the folder named, opened first), found by its name and opened, not only selected."""
        from .names import likeness
        if not self.desk:
            return self._no_desk()
        if folder and folder.lower() not in ((self.tools.ctx or {}).get("title") or "").lower():
            opened = await self._carry_out([self.tools.t_open({"name": folder})], "")
            if not opened.get("ok"):
                return opened
            await asyncio.sleep(1.2)
            item = await self.desk.find_open(folder, "window")
            if item:
                self.tools.ctx = {"app": item.get("app"), "title": item.get("name"), "hwnd": item.get("hwnd"),
                                  "exe": item.get("exe", "")}
        if self._app() != "File Explorer":
            return {"say": "Open the folder first, then ask for the file.", "ok": False}
        self._step(f"Finding {name}")
        elems = await self.desk.look(self._hwnd())
        stem = lambda n: re.sub(r"\.[a-z0-9]{1,5}$", "", n.lower())   # noqa: E731 - "launch_video.mp4"
        said = [name, re.sub(r"\s+(?:video|file|song|document|pdf|photo|image|clip|folder)$", "", name, flags=re.I)]
        best, best_s = None, 0.0
        for e in elems:
            if e.get("role") not in ("list item", "item"):
                continue
            s = max(likeness(w, n) for w in said for n in (e.get("name", ""), stem(e.get("name", ""))))
            if s > best_s:
                best, best_s = e, s
        if best is None or best_s < 0.62:
            return {"say": f"I couldn't find \u201C{name}\u201D in this folder.", "ok": False}
        if best_s < 0.78:
            return self._ask_first(f"Open \u201C{best['name']}\u201D?",
                                   Plan("", special="click", data={"target": best["name"], "elem": best, "approved": True}))
        return await self._click(best["name"], best, approved=True)

    async def _sounds_like(self, target: str) -> tuple[dict | None, float]:
        """The control whose name is closest to the words said, by letters and by sound, and how close."""
        from .names import likeness
        hwnd = self._hwnd()
        if not hwnd:
            return None, 0.0
        try:
            elems = await self.desk.look(hwnd)
        except Exception:  # noqa: BLE001
            return None, 0.0
        best, best_s = None, 0.0
        for e in elems:
            name = str(e.get("name") or "")
            if not name or len(name) > 60 or e.get("role") == "text field":
                continue
            s = likeness(target, name)
            if s > best_s:
                best, best_s = e, s
        return best, best_s

    async def _point_fits(self, box, target: str) -> bool:
        """A point from the vision model is only used where it lands on something that could be the target: a
        control with a fitting name, or, for an icon or picture, anything at all."""
        from .names import likeness
        x, y = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
        try:
            elems = await self.desk.look(self._hwnd()) if self._hwnd() else []
        except Exception:  # noqa: BLE001
            elems = []
        under = [e for e in elems if e["box"][0] <= x <= e["box"][2] and e["box"][1] <= y <= e["box"][3]]
        if VISUAL_TARGET.search(target):
            return True
        if not under:
            log.info("Point for %r landed on nothing named; not clicking", target)
            return False
        fits = any(likeness(target, e.get("name", "")) >= 0.5 or target.lower() in e.get("name", "").lower()
                   for e in under)
        if not fits:
            log.info("Point for %r landed on %r; not clicking", target, [e.get("name") for e in under][:3])
        return fits

    async def _type_into(self, text: str, field: str, enter: bool, approved: bool = False, elem: dict | None = None) -> dict:
        if not self.desk:
            return self._no_desk()
        if elem is None:
            try:
                elem = await self._element(field, roles=("text field",)) if field else await self.desk.field(self._hwnd(), None) \
                    if self._hwnd() else None
            except Exception as e:  # noqa: BLE001
                log.info("Assistant: field search failed: %s", e)
                elem = None
        if field and elem is None:
            return {"say": f"I couldn't find a {field} in {self._app()}.", "ok": False}
        if is_password(elem):
            return {"say": "That's a password field: I never type into those. Please type it yourself.", "ok": False}
        chatty = self._app() in CHAT_APPS or CHATTY_FIELD.search(f"{field} {(elem or {}).get('name', '')}")
        if enter and chatty and self._via_ai and not approved:
            return self._ask_first(f"Send \u201C{text[:80]}\u201D in {self._app()}?",
                                   Plan("", special="type_into", data={"text": text, "field": field, "enter": True,
                                                                       "approved": True, "elem": elem}))
        where = (elem or {}).get("name") or field or "the text box"
        self._step(f"Typing in {where}")
        ok = False
        if elem is not None:
            self.desk.highlight(elem["box"], "", 0.6)
            ok = await self.desk.type_into(elem, text)
            if not ok:
                await self.desk.click(elem)
        if not ok:
            ok, err = await self.run({"type": "text", "text": text, "enter": False}, "")
            if not ok:
                return {"say": err or "I couldn't type there.", "ok": False}
        if enter:
            await self._keys(["enter"])
        say = "Typed it" + (" and pressed Enter." if enter else ".")
        return {"ok": True, "say": say, "did": [say], "acts": [{"icon": "kbd", "text": text[:60], "ok": True}]}

    async def _show_where(self, target: str) -> dict:
        if not self.desk:
            return self._no_desk()
        self._step(f"Looking for \u201C{target}\u201D")
        box = None
        try:
            elem = await self._element(target)
            box = elem["box"] if elem else None
        except Exception as e:  # noqa: BLE001
            log.info("Assistant: element search failed: %s", e)
        if box is None:
            box = await self.desk.find_text(self._hwnd(), target)
        if box is None:
            box = await self._point_by_eye(target)
        if box is None:
            return {"say": f"I couldn't see \u201C{target}\u201D in {self._app()}.", "ok": False}
        self.desk.highlight(box, target[:40], 5.0)
        return {"ok": True, "say": "There it is.", "did": ["Pointed it out."],
                "acts": [{"icon": "target", "text": target[:60], "ok": True}]}

    # ---- closing apps and folders by name -----------------------------------------------------------
    async def _close(self, name: str, every: bool, approved: bool = False) -> dict:
        if not self.desk:
            return self._no_desk()
        n = name.lower().strip()
        folders = re.search(r"\b(?:folders?|file explorers?|explorer(?: windows?)?)\b", n)
        try:
            wins = [p for p in await self.desk.places() if p["kind"] == "window"]
        except Exception as e:  # noqa: BLE001
            log.info("Assistant: window list failed: %r", e)
            return {"say": "Windows didn't answer just now (an app may be busy). Try again in a moment.", "ok": False}
        if folders:
            wins = [w for w in wins if w.get("exe") == "explorer.exe"]
            rest = re.sub(r"\b(?:folders?|file|explorers?|windows?|all|the|my)\b", " ", n).strip()
            if rest:                                         # "the resume folder": the one called Resume
                from .places import score
                named = [w for w in wins if score(rest, {"name": w["name"], "app": ""}) >= 0.6]
                wins = named or ([] if not every else wins)
            label = "folder" if not every or len(wins) == 1 else "folders"
        else:
            from .places import words
            want = words(n)
            every_win = wins
            wins = [w for w in wins if want and all(x in f"{w['name']} {w['app']} {w.get('exe', '')}".lower() for x in want)]
            label = wins[0]["app"] if wins else name
            if not wins and not approved:
                # said by sound ("close Antiquity" = Antigravity): a sure match is closed, a close one is asked
                # about; never another app (the AI once closed Chrome, with all its tabs, for "close Antiquity")
                w, how = _window_like(n, every_win)
                if w is not None and how >= 0.8:
                    wins, label = [w], w["app"]
                elif w is not None and how >= 0.6:
                    return self._ask_first(f"Close {_short_name(w)}?",
                                           Plan("", special="close_hwnd", data={"hwnd": w["hwnd"], "name": _short_name(w)}))
        if not wins:
            return {"say": f"There's no {name} open.", "ok": False}
        if not every:
            wins = wins[:1]
        if len(wins) > 2 and not approved:
            return self._ask_first(f"Close {len(wins)} {label} windows?", Plan("", special="close",
                                                                                 data={"name": name, "all": every, "approved": True}))
        for w in wins:
            await self.desk.close(w["hwnd"])
        say = f"Closed {len(wins)} {label} windows." if len(wins) > 1 else f"Closed {_short_name(wins[0])}."
        return {"ok": True, "say": say, "did": [say], "acts": [{"icon": "window", "text": _short_name(w), "ok": True}
                                                               for w in wins[:4]]}

    async def _close_tabs(self, approved: bool = False) -> dict:
        if not self.desk:
            return self._no_desk()
        hwnd = await self.desk.browser()
        if not hwnd:
            return {"say": "No browser is open.", "ok": False}
        if not approved:
            return self._ask_first("Close the browser window with all its tabs?",
                                   Plan("", special="close_tabs", data={"approved": True}))
        await self.desk.close(hwnd)
        return {"ok": True, "say": "Closed the browser window.", "did": ["Closed the browser."],
                "acts": [{"icon": "window", "text": "Browser window", "ok": True}]}

    async def _play_first(self, wait: bool = False) -> dict:
        """"Play the first video" (kept for the older call)."""
        return await self._open_result(1, "video", wait)

    async def _open_first(self) -> dict:
        """"Open the first result" (kept for the older call)."""
        return await self._open_result(1, None, False)

    async def _links(self, hwnd: int) -> list[dict]:
        if hasattr(self.desk, "links"):
            return await self.desk.links(hwnd)
        return [e for e in await self.desk.look(hwnd) if e.get("role") == "link"]

    async def _page_url(self, hwnd: int) -> str:
        if hasattr(self.desk, "page_url"):
            try:
                return await self.desk.page_url(hwnd) or ""
            except Exception:  # noqa: BLE001
                return ""
        return ""

    async def _open_result(self, n: int = 1, kind: str | None = None, wait: bool = False) -> dict:
        """"Open the first one", "play the second video", "the first Short", "open the third product": the n-th
        result of that kind on the results page in front, chosen by where each link goes (results.py), then
        checked: the page has to change."""
        from . import results
        if not self.desk:
            return self._no_desk()
        hwnd = self._hwnd()
        ctx = self.tools.ctx or {}
        title = ctx.get("title") or ""
        if kind in ("video", "short") and "youtube" not in title.lower():
            item = await self.desk.find_open("youtube", "tab")
            if not item:
                return {"say": "Search on YouTube first, then ask for the video.", "ok": False}
            await self.desk.go(item)
            hwnd, title = item["hwnd"], item.get("name") or "YouTube"
            self.tools.ctx = {"app": item.get("app"), "title": title, "hwnd": hwnd, "exe": item.get("exe", "")}
            await asyncio.sleep(0.4)
        if not hwnd:
            return {"say": "There's no page in front.", "ok": False}
        self._step("Finding the " + {"short": "Short", "video": "video", "product": "product"}.get(kind or "", "result"))
        url, pick = "", None
        for _ in range(4 if wait else 2):                    # a page that's still loading: look again
            url = await self._page_url(hwnd)
            pick = results.pick(await self._links(hwnd), url, title, n, kind)
            if pick:
                break
            await asyncio.sleep(1.0)
        nth = {1: "first", 2: "second", 3: "third", -1: "last"}.get(n, f"number {n}")
        if not pick:
            what = {"short": "Short", "video": "video", "product": "product"}.get(kind or "", "result")
            if url == "" and (ctx.get("app") or "") not in BROWSER_APPS and "youtube" not in title.lower():
                return {"say": "That works on a results page in your browser.", "ok": False}
            return {"say": f"I couldn't find a {nth} {what} on this page.", "ok": False}
        name = results.label(pick)
        self.desk.highlight(pick["box"], "", 0.7)
        ok = await self.desk.click(pick)
        if not ok:
            await self.desk.click_at(pick["box"])
        if url:                                              # check that it worked: the page changed
            await asyncio.sleep(1.2)
            if await self._page_url(hwnd) == url:
                await self.desk.click_at(pick["box"])
                await asyncio.sleep(1.2)
                if await self._page_url(hwnd) == url:
                    return {"say": f"I clicked \u201C{name}\u201D, but the page didn't change.", "ok": False,
                            "acts": [{"icon": "cursor", "text": name, "ok": False}]}
        playing = "youtube" in title.lower() and kind != "product"
        say = f"Playing {name}." if playing else f"Opened {name}."
        return {"ok": True, "say": say, "did": [say], "acts": [{"icon": "play" if playing else "cursor", "text": name, "ok": True}]}

    async def screen_special(self, k: str, d: dict) -> dict | None:
        """The screen specials, or None when k isn't one."""
        if k == "close":
            return await self._close(d["name"], d.get("all", False), d.get("approved", False))
        if k == "close_tabs":
            return await self._close_tabs(d.get("approved", False))
        if k == "play_first":
            return await self._play_first(d.get("wait", False))
        if k == "open_first":
            return await self._open_first()
        if k == "open_result":
            return await self._open_result(int(d.get("n") or 1), d.get("kind") or None, d.get("wait", False))
        if k == "go_to":
            brain = getattr(self, "_brain_ready", None)
            return await self._go_to(d["description"], d.get("failed"), closest=not (brain and await brain()),
                                     suggest=d.get("suggest", ""))
        if k == "new_tab":
            return await self._new_tab(d.get("url", ""))
        if k == "new_window":
            return await self._new_window(d.get("url", ""))
        if k == "chat":
            return await self._chat(d.get("op", "open"), d.get("name", ""), d.get("text", ""), d.get("app", ""))
        if k == "chat_enter":
            return await self._chat_enter(d)
        if k == "close_hwnd":
            await self.desk.close(d["hwnd"])
            return {"ok": True, "say": f"Closed {d.get('name') or 'it'}.", "did": ["Closed."],
                    "acts": [{"icon": "window", "text": d.get("name") or "", "ok": True}]}
        if k == "open_item":
            return await self._open_item(d.get("name", ""), d.get("folder", ""))
        if k == "look":
            return await self._look(d.get("picture", False))
        if k == "click":
            return await self._click(d["target"], d.get("elem"), d.get("approved", False)) if not d.get("box") else \
                await self._click_box(d)
        if k == "type_into":
            return await self._type_into(d["text"], d.get("field", ""), d.get("enter", False), d.get("approved", False),
                                         d.get("elem"))
        if k == "show_where":
            return await self._show_where(d["target"])
        return None

    async def _click_box(self, d: dict) -> dict:
        self.desk.highlight(d["box"], "", 0.7)
        await self.desk.click_at(d["box"])
        return {"ok": True, "say": f"Clicked {d['target']}.", "did": ["Clicked."],
                "acts": [{"icon": "cursor", "text": d["target"][:60], "ok": True}]}


# ---- chat lists -------------------------------------------------------------------------------------------
_ROW_ROLES = ("list item", "item", "button", "link", "option")


_ROW_NOISE = re.compile(r"^(?:\d{1,2}:\d{2}(?:\s*[ap]\.?m\.?)?|\d{1,2}/\d{1,2}/\d{2,4}|yesterday|today|monday|tuesday|"
                        r"wednesday|thursday|friday|saturday|sunday|delivered|read|sent|seen|typing\.*|online|"
                        r"unread(?: messages?)?|\d+ unread(?: messages?)?|muted|pinned|you|photo|video|voice message|"
                        r"sticker|gif|document|missed (?:voice|video) call|maybe|~)$", re.I)


def _row_parts(e: dict) -> list[str]:
    """The pieces of a chat row's name, without times and statuses: "7:09 am, Delivered, Multiverse, hi" ->
    ["Multiverse", "hi"]."""
    parts = [p.strip(" .-\u2022") for p in re.split(r",|\s{2,}|\n|\s+\u2022\s+", e.get("name") or "")]
    out = []
    for p in parts:
        p = re.sub(r"^(?:\d{1,2}:\d{2}\s*(?:[ap]\.?m\.?)?\s*)?(?:(?:delivered|read|sent|seen)\s*)?", "", p, flags=re.I).strip()
        if p and not _ROW_NOISE.match(p):
            out.append(p)
    return out


def _chat_label(e: dict) -> str:
    """The contact or group name of a chat row: "Riya Shah, Typing..., 10:30 pm" -> "Riya Shah"."""
    parts = _row_parts(e)
    return (parts[0] if parts else (e.get("name") or "")).strip()[:60]


def _chat_row(elems: list[dict], name: str) -> tuple[dict | None, str]:
    """The chat row for a name said aloud, and, when none is sure, the closest chat name to offer back."""
    from .names import likeness
    want = (name or "").strip().lower()
    best, best_s, near, near_s = None, 0.0, "", 0.0
    want = re.sub(r"^(?:that|the|this|my|a)\s+", "", want)        # "open that multiverse chat"
    for e in elems:
        if e.get("role") not in _ROW_ROLES:
            continue
        label = _chat_label(e)
        low = label.lower()
        if not low or len(low) > 60 or re.match(r"^(?:search|chats?|status|calls?|channels|communities|settings|"
                                                  r"archived|new chat|menu|filter|all|unread|favou?rites|groups)$", low):
            continue
        whole = " ".join(_row_parts(e)).lower()
        if low == want:
            s = 1.0
        elif want and (low.startswith(want + " ") or want in low.split()):
            s = 0.9
        elif want and len(want) >= 4 and re.search(rf"(?:^|\s){re.escape(want)}(?:\s|$)", whole):
            s = 0.8                                     # the name further along the row ("Delivered, Multiverse")
            label = next((p for p in _row_parts(e) if want in p.lower()), label)
        elif re.search(r"[^\x00-\x7f]", low + want):          # Hindi or Gujarati names: compare as written
            import difflib
            s = difflib.SequenceMatcher(None, low, want).ratio()
        else:
            s = max(likeness(want, label), max((likeness(want, w) for w in label.split()), default=0) - 0.05)
        if s > best_s:
            best, best_s = e, s
        if s > near_s:
            near, near_s = label, s
    if best is not None and best_s >= 0.78:
        return best, ""
    return None, near if near_s >= 0.55 else ""


def _search_box(elems: list[dict]) -> dict | None:
    for e in elems:
        if e.get("role") == "text field" and re.search(r"search", f"{e.get('name', '')} {e.get('auto_id', '')}", re.I):
            return e
    return None


def _message_box(elems: list[dict]) -> dict | None:
    """The box you type a message into ("Type a message", "Message Riya", "Write a message")."""
    fields = [e for e in elems if e.get("role") == "text field" and not e.get("password")
              and not re.search(r"search", f"{e.get('name', '')} {e.get('auto_id', '')}", re.I)]
    for e in fields:
        if re.search(r"type a message|message|write|compose|reply|chat input", f"{e.get('name', '')} {e.get('auto_id', '')}", re.I):
            return e
    return fields[-1] if fields else None             # the message box sits at the bottom


def _window_like(said: str, wins: list[dict]) -> tuple[dict | None, float]:
    """The window whose app or title sounds most like the words said, and how much."""
    from .names import likeness
    said = re.sub(r"^(?:the|my|this|that)\s+|\s+(?:app|window|application)$", "", said.strip(), flags=re.I)
    best, best_s = None, 0.0
    for w in wins:
        title = re.split(r"\s+[-|\u2013]\s+", w.get("name") or "")
        exe = re.sub(r"\.exe$", "", w.get("exe") or "", flags=re.I)
        s = max([likeness(said, w.get("app") or ""), likeness(said, exe)] + [likeness(said, t) for t in title if t])
        if s > best_s:
            best, best_s = w, s
    return best, best_s

