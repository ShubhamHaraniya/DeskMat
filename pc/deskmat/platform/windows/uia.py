"""What's on screen, through Windows' accessibility system (UI Automation): the open windows, a browser's tabs,
and the buttons, links and fields inside the window in front, with their names and places. Used to switch to
"the tab where ChatGPT is open", to click or type in apps, and to show where something is.

Every call runs on one worker thread (UI Automation objects belong to the thread that made them, and that thread
is DPI-aware so positions are real pixels).
"""
from __future__ import annotations

import ctypes
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes

log = logging.getLogger(__name__)
_pool: ThreadPoolExecutor | None = None
_cache: dict[int, object] = {}          # element id -> uiautomation Control (worker thread only)
_next = [1]

BROWSERS = {"chrome.exe": "Chrome", "msedge.exe": "Edge", "brave.exe": "Brave", "firefox.exe": "Firefox",
            "opera.exe": "Opera", "vivaldi.exe": "Vivaldi"}
# What can be clicked or typed into, and what we call it
ROLES = {"ButtonControl": "button", "HyperlinkControl": "link", "MenuItemControl": "menu item", "TabItemControl": "tab",
         "EditControl": "text field", "ComboBoxControl": "dropdown", "CheckBoxControl": "checkbox",
         "RadioButtonControl": "option", "ListItemControl": "list item", "TreeItemControl": "item",
         "SplitButtonControl": "button", "MenuBarControl": None, "DocumentControl": None}


def _init() -> None:
    import uiautomation as auto
    auto.Logger.SetLogFile("")              # it would otherwise write @AutomationLog.txt into the current folder
    auto.InitializeUIAutomationInCurrentThread()
    try:
        ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        pass


def run(fn, *args, timeout: float = 8.0):
    """Runs fn on the UI Automation thread and returns its result.

    A call into an app that hangs (a busy or frozen window) used to hold the one worker thread for good, so every
    later request failed with an empty "I couldn't look through your windows: ". Now a call that takes too long
    leaves that thread behind and the next call gets a fresh one."""
    global _pool
    from concurrent.futures import TimeoutError as FutureTimeout
    if _pool is None:
        _pool = ThreadPoolExecutor(1, thread_name_prefix="uia", initializer=_init)
    pool = _pool
    try:
        return pool.submit(fn, *args).result(timeout=timeout)
    except FutureTimeout:
        log.warning("UI Automation: %s took over %.0fs; starting a fresh worker", getattr(fn, "__name__", fn), timeout)
        if _pool is pool:
            _pool = None
            _cache.clear()                              # elements belong to the stuck thread
            pool.shutdown(wait=False, cancel_futures=True)
        raise TimeoutError(f"Windows took over {timeout:.0f}s to answer (an app may be busy)") from None


# ---- windows ---------------------------------------------------------------------------------------------
def _visible_windows() -> list[int]:
    user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    out: list[int] = []
    proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindowTextLengthW(hwnd) == 0:
            return True
        ex = user32.GetWindowLongW(hwnd, -20)
        if ex & 0x80:                                   # tool windows (the island, tray popups)
            return True
        cloaked = ctypes.c_int(0)
        dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
        if cloaked.value:                               # on another desktop, or a suspended Store app
            return True
        out.append(int(hwnd))
        return True
    user32.EnumWindows(proc(cb), 0)
    return out


def windows() -> list[dict]:
    from . import winops
    from .screen import NAMES
    out = []
    for h in _visible_windows():
        exe = (winops.exe_of_window(h) or "").lower()
        title = winops.window_title(h) or ""
        if exe in ("explorer.exe",) and title in ("Program Manager", ""):
            continue
        hosts = ("textinputhost.exe", "shellexperiencehost.exe", "searchhost.exe", "applicationframehost.exe")
        if exe in hosts and not title:
            continue
        out.append({"hwnd": h, "exe": exe, "title": title, "app": NAMES.get(exe) or exe.removesuffix(".exe").title()})
    return out


# ---- fast queries: one cross-process call that returns every match with its properties cached -------------
P_NAME, P_TYPE, P_RECT, P_OFFSCREEN, P_ENABLED, P_HELP, P_AUTOID, P_VALUE, P_SELECTED = (
    30005, 30003, 30001, 30022, 30010, 30013, 30011, 30045, 30079)
P_ISPASSWORD = 30019
T_TABITEM = 50019
CLICKABLE = {50000: "button", 50005: "link", 50011: "menu item", 50019: "tab", 50004: "text field",
             50003: "dropdown", 50002: "checkbox", 50013: "option", 50007: "list item", 50024: "item",
             50031: "button"}


def _ia():
    import uiautomation as auto
    return auto.uiautomation._AutomationClient.instance().IUIAutomation


def _find(hwnd: int, types: list[int], props: list[int]):
    """Every element of these control types in the window, with `props` cached: [(element, {prop: value})]."""
    ia = _ia()
    root = ia.ElementFromHandle(hwnd)
    if not root:
        return []
    cond = None
    for t in types:
        c = ia.CreatePropertyCondition(P_TYPE, t)
        cond = c if cond is None else ia.CreateOrCondition(cond, c)
    cache = ia.CreateCacheRequest()
    for pid in set(props) | {P_TYPE}:
        cache.AddProperty(pid)
    arr = root.FindAllBuildCache(4, cond, cache)               # 4 = TreeScope_Descendants
    out = []
    for i in range(arr.Length if arr else 0):
        el = arr.GetElement(i)
        vals = {}
        for pid in props:
            try:
                vals[pid] = el.GetCachedPropertyValue(pid)
            except Exception:  # noqa: BLE001
                vals[pid] = None
        try:
            vals[P_TYPE] = el.GetCachedPropertyValue(P_TYPE)
        except Exception:  # noqa: BLE001
            vals[P_TYPE] = None
        out.append((el, vals))
    return out


def _control(el):
    import uiautomation as auto
    return auto.Control.CreateControlFromElement(el)


def tabs(hwnd: int) -> list[dict]:
    """The tabs of a browser window: [{"name", "selected", "id"}] (one quick query, not a walk)."""
    out = []
    for el, v in _find(hwnd, [T_TABITEM], [P_NAME, P_SELECTED]):
        name = (v.get(P_NAME) or "").strip()
        if name:
            out.append({"name": name, "selected": bool(v.get(P_SELECTED)), "id": _keep(el), "hwnd": hwnd})
    return out


def _keep(node) -> int:
    i = _next[0]
    _next[0] += 1
    _cache[i] = node
    if len(_cache) > 3000:                               # forget the oldest
        for k in sorted(_cache)[:1500]:
            _cache.pop(k, None)
    return i


def everything() -> list[dict]:
    """Every window, and for browsers every tab: what "go to …" can find."""
    items = []
    start = time.monotonic()
    for w in windows():
        if w["exe"] in BROWSERS and time.monotonic() - start < 2.5:
            try:
                for t in tabs(w["hwnd"]):
                    items.append({"kind": "tab", "name": _clean_tab(t["name"]), "app": w["app"], "hwnd": w["hwnd"],
                                  "id": t["id"], "selected": t["selected"]})
            except Exception as e:  # noqa: BLE001
                log.info("tabs of %s: %s", w["app"], e)
        items.append({"kind": "window", "name": w["title"], "app": w["app"], "hwnd": w["hwnd"], "exe": w["exe"]})
    return items


def _clean_tab(name: str) -> str:
    return re.sub(r"\s*[-\u2013]\s*(?:Memory usage|Audio playing|This tab is playing audio).*$", "", name).strip()


# ---- finding by description: see assistant/places.py (plain Python, tested everywhere) ----------------------
from ...assistant.places import best, find_element, score, words  # noqa: E402,F401


# ---- acting --------------------------------------------------------------------------------------------
def bring(hwnd: int) -> None:
    from . import winops
    user32 = ctypes.windll.user32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)                      # SW_RESTORE
    winops.bring_to_front(hwnd)


def _node(i: int):
    el = _cache.get(i)
    if el is None:
        return None
    if hasattr(el, "ControlTypeName"):
        return el
    try:
        return _control(el)
    except Exception:  # noqa: BLE001
        return None


def select_tab(tab_id: int) -> bool:
    node = _node(tab_id)
    if node is None:
        return False
    for how in ("select", "invoke", "default", "click"):
        try:
            if how == "select":
                ok = node.GetSelectionItemPattern().Select()
            elif how == "invoke":
                ok = node.GetInvokePattern().Invoke()
            elif how == "default":
                ok = node.GetLegacyIAccessiblePattern().DoDefaultAction()
            else:
                node.Click(simulateMove=False)
                ok = True
            if ok is not False:
                return True
        except Exception:  # noqa: BLE001 - try the next way
            continue
    return False


def go(item: dict) -> bool:
    """Brings a window (and its tab) to the front."""
    bring(item["hwnd"])
    time.sleep(0.12)
    if item.get("kind") == "tab" and not item.get("selected"):
        return select_tab(item["id"])
    return True


def foreground_browser() -> int | None:
    """The browser window you used last (the one in front, or else the top-most one)."""
    for w in windows():                                 # EnumWindows lists top-most first
        if w["exe"] in BROWSERS:
            return w["hwnd"]
    return None


# ---- the elements of a window (for clicking, typing and "show me where") ---------------------------------------
def elements(hwnd: int, limit: int = 160) -> list[dict]:
    """The named things you can click or type into, in reading order: [{"id", "role", "name", "value", "box"}].
    One query to the app for all of them (walking the tree node by node took seconds in Chrome)."""
    from .screen import _window_box
    win = _window_box(hwnd)
    out = []
    props = [P_NAME, P_RECT, P_OFFSCREEN, P_HELP, P_AUTOID, P_VALUE, P_ENABLED, P_ISPASSWORD]
    for el, v in _find(hwnd, list(CLICKABLE), props):
        try:
            if v.get(P_OFFSCREEN) or v.get(P_ENABLED) is False:
                continue
            r = v.get(P_RECT)
            if r is None:
                continue
            x0, y0, w, h = (int(r[0]), int(r[1]), int(r[2]), int(r[3])) if not hasattr(r, "left") else \
                (r.left, r.top, r.right - r.left, r.bottom - r.top)
            if w < 4 or h < 4:
                continue
            box = (x0, y0, x0 + w, y0 + h)
            if win and (box[2] < win[0] or box[0] > win[2] or box[3] < win[1] or box[1] > win[3]):
                continue
            role = CLICKABLE.get(v.get(P_TYPE), "item")
            name = re.sub(r"\s+", " ", str(v.get(P_NAME) or "")).strip()[:80]
            value = str(v.get(P_VALUE) or "")[:60] if role in ("text field", "dropdown") else ""
            if not name and role == "text field":
                name = str(v.get(P_HELP) or v.get(P_AUTOID) or "")[:60]
            if not name and role != "text field":
                continue
            item = {"id": _keep(el), "role": role, "name": name, "value": value, "box": box}
            if v.get(P_ISPASSWORD):
                item["password"], item["value"] = True, ""          # never read back, never typed into
            auto_id = str(v.get(P_AUTOID) or "")
            if auto_id and auto_id != name and len(auto_id) <= 40:
                item["auto_id"] = auto_id                           # often English even when the screen isn't
            out.append(item)
        except Exception:  # noqa: BLE001
            continue
        if len(out) >= limit:
            break
    out.sort(key=lambda e: (e["box"][1] // 24, e["box"][0]))
    return out


def links(hwnd: int, limit: int = 400) -> list[dict]:
    """The links in a window that are on screen, with the address each one goes to (Chrome and Edge give it as
    the link's value): [{"id", "role": "link", "name", "url", "box"}], in reading order. A results page is picked
    from these: the address tells a video from a Short, a product from a menu, a result from "Accessibility help"."""
    from .screen import _window_box
    win = _window_box(hwnd)
    out = []
    for el, v in _find(hwnd, [50005], [P_NAME, P_RECT, P_OFFSCREEN, P_VALUE]):
        try:
            if v.get(P_OFFSCREEN):
                continue
            r = v.get(P_RECT)
            if r is None:
                continue
            x0, y0, w, h = (int(r[0]), int(r[1]), int(r[2]), int(r[3])) if not hasattr(r, "left") else \
                (r.left, r.top, r.right - r.left, r.bottom - r.top)
            if w < 4 or h < 4:
                continue
            box = (x0, y0, x0 + w, y0 + h)
            if win and (box[2] < win[0] or box[0] > win[2] or box[3] < win[1] or box[1] > win[3]):
                continue
            out.append({"id": _keep(el), "role": "link", "name": re.sub(r"\s+", " ", str(v.get(P_NAME) or "")).strip()[:160],
                        "url": str(v.get(P_VALUE) or "")[:300], "box": box})
        except Exception:  # noqa: BLE001
            continue
        if len(out) >= limit:
            break
    out.sort(key=lambda e: (e["box"][1] // 16, e["box"][0]))
    return out


def page_url(hwnd: int) -> str:
    """The address in the browser's address bar ("" when it isn't a browser, or it can't be read)."""
    try:
        for _, v in _find(hwnd, [50004], [P_NAME, P_VALUE]):
            name = str(v.get(P_NAME) or "").lower()
            if "address" in name or "search or enter" in name or "url" in name:
                return str(v.get(P_VALUE) or "")
    except Exception:  # noqa: BLE001
        pass
    return ""


def find(hwnd: int, query: str, roles: tuple[str, ...] = ()) -> dict | None:
    """The element that best matches a description ("the subscribe button", "search box")."""
    return find_element(elements(hwnd, limit=400), query, roles)


def field(hwnd: int, query: str | None) -> dict | None:
    """A text field: the one described, else the one with the keyboard, else the first one."""
    if query:
        e = find(hwnd, query, roles=("text field", "dropdown"))
        if e:
            return e
    import uiautomation as auto
    try:
        focused = auto.GetFocusedControl()
        if focused is not None and focused.ControlTypeName in ("EditControl", "ComboBoxControl", "DocumentControl"):
            r = focused.BoundingRectangle
            item = {"id": _keep(focused), "role": "text field", "name": focused.Name or "", "value": "",
                    "box": (r.left, r.top, r.right, r.bottom)}
            try:
                if focused.Element.GetCurrentPropertyValue(P_ISPASSWORD):
                    item["password"] = True
            except Exception:  # noqa: BLE001
                pass
            return item
    except Exception:  # noqa: BLE001
        pass
    els = [e for e in elements(hwnd) if e["role"] == "text field"]
    return els[0] if els else None


def click(elem_id: int) -> bool:
    node = _node(elem_id)
    if node is None:
        return False
    kind = node.ControlTypeName
    tries = ("invoke", "select", "toggle", "default", "click")
    if kind in ("EditControl", "ComboBoxControl"):
        tries = ("focus", "click")
    for how in tries:
        try:
            if how == "invoke":
                ok = node.GetInvokePattern().Invoke()
            elif how == "select":
                ok = node.GetSelectionItemPattern().Select()
            elif how == "toggle":
                ok = node.GetTogglePattern().Toggle()
            elif how == "default":
                ok = node.GetLegacyIAccessiblePattern().DoDefaultAction()
            elif how == "focus":
                ok = node.SetFocus()
            else:
                node.Click(simulateMove=False)
                ok = True
            if ok is not False:
                return True
        except Exception:  # noqa: BLE001
            continue
    return False


def type_into(elem_id: int, text: str) -> bool:
    node = _node(elem_id)
    if node is None:
        return False
    try:
        node.SetFocus()
    except Exception:  # noqa: BLE001
        pass
    try:
        p = node.GetValuePattern()
        if p is not None and not p.IsReadOnly:
            p.SetValue(text)
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        node.GetLegacyIAccessiblePattern().SetValue(text)
        return True
    except Exception:  # noqa: BLE001
        return False


def click_point(x: int, y: int, kind: str = "click") -> None:
    import uiautomation as auto
    if kind == "right_click":
        auto.RightClick(int(x), int(y), waitTime=0.05)
    elif kind == "double_click":
        auto.Click(int(x), int(y), waitTime=0.0)
        auto.Click(int(x), int(y), waitTime=0.05)            # within the double-click time
    else:
        auto.Click(int(x), int(y), waitTime=0.05)


def wheel(box, direction: str, notches: int | None = None) -> None:
    """Scrolls the middle of a box with the mouse wheel, then puts the pointer back where it was."""
    user32 = ctypes.windll.user32
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    x, y = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    user32.SetCursorPos(x, y)
    n = notches or {"up": 5, "down": 5, "top": 40, "bottom": 40}.get(direction, 5)
    notches = n if direction in ("up", "top") else -n
    for _ in range(abs(notches)):
        user32.mouse_event(0x0800, 0, 0, 120 if notches > 0 else -120, 0)        # MOUSEEVENTF_WHEEL
        time.sleep(0.012)
    time.sleep(0.05)
    user32.SetCursorPos(pt.x, pt.y)


def close_window(hwnd: int) -> None:
    ctypes.windll.user32.PostMessageW(wintypes.HWND(hwnd), 0x0010, 0, 0)        # WM_CLOSE: the app may ask to save


def click_at(x: int, y: int) -> None:
    import uiautomation as auto
    auto.Click(int(x), int(y), waitTime=0.05)


def box_of(elem_id: int) -> tuple[int, int, int, int] | None:
    node = _node(elem_id)
    if node is None:
        return None
    try:
        r = node.BoundingRectangle
        return r.left, r.top, r.right, r.bottom
    except Exception:  # noqa: BLE001
        return None
