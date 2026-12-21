"""Which open window or tab a spoken description means ("the tab where ChatGPT is open", "tmkoc").

Plain Python, so it's tested on any system; the Windows side (platform/windows/uia.py) supplies the windows.
"""
from __future__ import annotations

import difflib
import re

_STOP = {"the", "a", "an", "my", "tab", "window", "app", "where", "is", "open", "opened", "running", "playing", "with",
         "that", "has", "which", "of", "on", "in", "page", "site", "website", "one", "thing", "go", "to", "back"}
ALIASES = {"tmkoc": "taarak mehta", "yt": "youtube", "gpt": "chatgpt", "vscode": "visual studio code",
           "insta": "instagram", "ig": "instagram", "fb": "facebook", "wa": "whatsapp"}


def words(text: str) -> list[str]:
    ws = [w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in _STOP]
    out = []
    for w in ws:
        out.extend(ALIASES[w].split() if w in ALIASES else [w])
    return out


# Words that say little about WHICH window is meant: they count for less, and alone they never pick one
# ("open first video" once switched to a folder called Videos).
GENERIC = {"first", "second", "third", "last", "new", "old", "video", "videos", "song", "songs", "music", "current",
           "profile", "chat", "folder", "file", "files", "screen", "latest", "home", "main", "this", "that", "now",
           "right", "here", "there", "just", "please", "all", "some", "any", "other", "next", "previous", "start",
           "play", "watch", "show", "get", "take", "me", "i", "you", "it", "and", "for", "from", "up", "down"}


def score(query: str, item: dict) -> float:
    """How well a spoken description fits a window or tab (0..1)."""
    q = words(query)
    if not q:
        return 0.0
    hay = f"{item.get('name', '')} {item.get('app', '')}".lower()
    hay_words = re.findall(r"[a-z0-9]+", hay)
    hits = total = 0.0
    special_hit = False
    for w in q:
        weight = 0.35 if w in GENERIC else 1.0
        total += weight
        if w in hay_words or (len(w) > 3 and w in hay):
            hit = 1.0
        elif hay_words and len(w) > 2 and max(difflib.SequenceMatcher(None, w, h).ratio() for h in hay_words) > 0.82:
            hit = 0.8
        else:
            hit = 0.0
        hits += hit * weight
        special_hit = special_hit or (hit and weight == 1.0)
    s = hits / total
    if not special_hit and any(w not in GENERIC for w in q):
        s = min(s, 0.45)                                # only the vague words fit: not this one
    if item.get("kind") == "tab":
        s += 0.05                                       # a tab is more specific than a whole window
    return min(1.0, s)


def best(query: str, items: list[dict]) -> tuple[dict | None, float]:
    scored = sorted(((score(query, i), i) for i in items), key=lambda x: -x[0])
    return (scored[0][1], scored[0][0]) if scored else (None, 0.0)




_UI_WORDS = re.compile(r"\b(?:the|a|an|button|link|tab|menu|option|field|box|icon|on|called|named)\b")


def find_element(elems: list[dict], query: str, roles: tuple[str, ...] = ()) -> dict | None:
    """The control that best matches a description ("the subscribe button", "search box"), or None.
    A name that merely looks a bit like the words is not enough (once "Pandas profile" clicked "Open Spider
    profile"): it's the exact name, the words inside the name, or nearly all of the words."""
    q = re.sub(r"\s+", " ", _UI_WORDS.sub(" ", (query or "").lower())).strip()
    if not q:
        return None
    best_e, best_s = None, 0.0
    for e in elems:
        if roles and e.get("role") not in roles:
            continue
        name = re.sub(r"\s+", " ", str(e.get("name") or "").lower()).strip()
        if not name:
            continue
        if name == q:
            s = 1.0
        elif q in name:
            s = 0.85 - min(0.25, (len(name) - len(q)) / 200)
        elif len(name) >= 4 and name in q:
            s = 0.7
        else:
            w = score(q, {"name": name})
            s = w * 0.8 if w >= 0.75 else 0.0
        if s > best_s:
            best_e, best_s = e, s
    return best_e if best_s >= 0.6 else None
