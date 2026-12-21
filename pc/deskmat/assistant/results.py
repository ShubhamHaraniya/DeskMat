"""Picking a result on a results page: "open the first one", "play the second video", "the first Short",
"open the third product".

Each link comes with the address it goes to (Windows gives it for Chrome and Edge), and that address decides
what a link is. Names alone went wrong in real use: "open the first link" on Google opened "Accessibility help",
and "play the first video" on YouTube played a Short. So:

* YouTube   video = /watch?v=..., Short = /shorts/...; a channel, a playlist link or a filter chip is never a result
* Google    a result goes to another site (not google.*, not an ad redirect); menus and help links don't
* shops     a product page by each shop's own address pattern (Amazon /dp/, Flipkart /p/, Meesho /p/...)
* any other site: links that name the words that were searched, then long links in the page's main column

When a browser gives no addresses, the names are used, with the same rules where they can be told apart by name.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from .names import site_of_page

ORDINALS = {"first": 1, "1st": 1, "top": 1, "one": 1, "second": 2, "2nd": 2, "two": 2, "third": 3, "3rd": 3,
            "three": 3, "fourth": 4, "4th": 4, "four": 4, "fifth": 5, "5th": 5, "five": 5, "sixth": 6, "6th": 6,
            "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, "last": -1, "pehla": 1, "pehli": 1, "dusra": 2,
            "dusri": 2, "teesra": 3, "teesri": 3, "pahelo": 1, "pehlo": 1, "biju": 2, "bijo": 2, "trijo": 3}

# Links that are part of a site's frame, never a result (by name)
NAV = re.compile(
    r"^(?:accessibility (?:help|feedback|links)|skip to (?:main )?content|skip navigation|sign ?in|sign ?up|log ?in|"
    r"register|cart|account(?: & lists)?|orders|returns(?: & orders)?|menu|all|home|images|videos|shorts|news|"
    r"shopping|maps|books|flights|finance|forums|web|short videos|ai mode|more|tools|settings|filters?|sort(?: by)?|"
    r"next|previous|prev|deals|today'?s deals|customer service|sell|gift cards|prime|feedback|help|privacy|terms|"
    r"about this result|learn more|translate this page|cached|similar|sponsored|ad|ads|why this ad|see more|"
    r"view all|show more|people also ask|related searches|subscriptions|you|history|library|explore|trending|"
    r"guide|youtube home|search|clear|voice search|search by image|google apps|google account|notifications|"
    r"create|upload|download|share|save|report|go to channel|verified|channel|official artist channel|"
    r"become a seller|advertise|download app|more ?\.\.\.|wishlist|profile|bag|login|signup|categories|"
    r"electronics|fashion|home & furniture|appliances|beauty|toys|grocery|mobiles|women|men|kids|"
    r"women'?s footwear|men'?s footwear|footwear|travel|offers|coupons|\d+)$", re.I)

KIND_WORDS = {
    "short": re.compile(r"\bshorts?\b", re.I),
    "video": re.compile(r"\b(?:video|videos|song|songs|clip|movie|trailer|episode)\b", re.I),
    "product": re.compile(r"\b(?:product|products|item|items|listing|shoe|shoes|phone|dress|kurta|watch)\b", re.I),
}

# a shop's product page address
PRODUCT = {
    "Amazon": re.compile(r"/(?:dp|gp/product)/([A-Z0-9]{10})", re.I),
    "Flipkart": re.compile(r"/p/(itm[a-z0-9]+)|[?&]pid=([A-Z0-9]+)", re.I),
    "Meesho": re.compile(r"/p/([a-z0-9]+)", re.I),
    "Myntra": re.compile(r"/(\d{6,})/buy", re.I),
    "Ajio": re.compile(r"/p/([a-z0-9_]+)", re.I),
    "Nykaa": re.compile(r"/p/(\d+)", re.I),
    "Snapdeal": re.compile(r"/product/[^/]+/(\d+)", re.I),
    "JioMart": re.compile(r"/p/[^/]+/[^/]+/(\d+)", re.I),
    "Croma": re.compile(r"/p/(\d+)", re.I),
    "Tata CLiQ": re.compile(r"/p-(mp\d+)", re.I),
    "Reliance Digital": re.compile(r"/p/(\d+)", re.I),
    "Decathlon": re.compile(r"/p/(\d+)", re.I),
    "Lenskart": re.compile(r"/([a-z0-9-]+-\d{5,})\.html", re.I),
    "FirstCry": re.compile(r"/product-detail", re.I),
    "BigBasket": re.compile(r"/pd/(\d+)", re.I),
    "Blinkit": re.compile(r"/prn/[^/]+/prid/(\d+)", re.I),
    "Zepto": re.compile(r"/pn/[^/]+/pvid/([a-z0-9-]+)", re.I),
}
_PRICE = re.compile(r"(?:\u20B9|rs\.?\s?|inr\s?)\s?\d", re.I)


def ordinal(text: str) -> int:
    """1 for "first"/"top", 2 for "second"... -1 for "last"; 1 when none is said."""
    for w in re.findall(r"[a-z0-9]+", (text or "").lower()):
        if w in ORDINALS:
            return ORDINALS[w]
    m = re.search(r"\b(?:number|no\.?|#)\s*(\d{1,2})\b", text or "", re.I)
    return int(m.group(1)) if m else 1


def kind_of(text: str) -> str | None:
    """"short", "video", "product" or None, from the words of the request."""
    for kind in ("short", "video", "product"):
        if KIND_WORDS[kind].search(text or ""):
            return kind
    return None


def searched_words(url: str, title: str = "") -> list[str]:
    """The words that were searched, from the page's address (q=, k=, search_query=...) or its title."""
    q = ""
    try:
        u = urlparse(url if "://" in (url or "") else "https://" + (url or ""))
        params = parse_qs(u.query)
        for key in ("q", "k", "search_query", "query", "keyword", "text", "rawQuery", "ss", "keywords", "gq"):
            if params.get(key):
                q = params[key][0]
                break
        if not q and u.path.startswith("/search/"):
            q = u.path.split("/search/", 1)[1].replace("-", " ").replace("%20", " ")
    except Exception:  # noqa: BLE001
        q = ""
    if not q and title:
        q = re.split(r"\s+[-|:\u2013]\s+|\s*:\s+", title)[0]
        if re.search(r"amazon", title, re.I) and ":" in title:
            q = title.split(":", 1)[1]
    noise = {"buy", "online", "best", "price", "india", "the", "and", "for", "with", "shop", "results", "search",
             "google", "youtube", "amazon", "flipkart", "products", "all", "categories", "com"}
    return [w for w in re.findall(r"[a-z0-9]{3,}", q.lower()) if w not in noise]


def _host(url: str) -> str:
    return re.sub(r"^(?:https?://)?(?:www\.|m\.)?", "", (url or "").lower()).split("/")[0]


def _named(e: dict, words: list[str]) -> int:
    name = e["name"].lower()
    return sum(1 for w in words if w in name or (len(w) > 4 and w[:-1] in name))


def _dedupe(links: list[dict], key) -> list[dict]:
    """One link per video or product, in the place of its first link but with the longest name: a thumbnail
    link named "1 month ago" comes before the title link of the same video ("Playing 1 month ago.")."""
    first: dict = {}
    for e in links:
        k = key(e) or id(e)
        if k not in first or len(e.get("name", "")) > len(first[k][1].get("name", "")):
            first[k] = (first[k][0] if k in first else len(first), e)
    return [e for _, e in sorted(first.values(), key=lambda x: x[0])]


def candidates(links: list[dict], page_url: str, title: str, kind: str | None = None) -> list[dict]:
    """The results on the page, in reading order, of the kind asked for."""
    site = site_of_page(page_url, title)
    name = site.name if site else ""
    words = searched_words(page_url, title)
    named = [e for e in links if e.get("name") and not NAV.match(e["name"].strip())]
    have_urls = any(e.get("url") for e in links)

    if name in ("YouTube", "YouTube Music"):
        if have_urls:
            vid = lambda e: (re.search(r"[?&]v=([\w-]{6,})", e.get("url", "")) or [None, None])[1]   # noqa: E731
            short = lambda e: (re.search(r"/shorts/([\w-]{6,})", e.get("url", "")) or [None, None])[1]  # noqa: E731
            videos = _dedupe([e for e in named if vid(e) and "/shorts/" not in e["url"]], vid)
            shorts = _dedupe([e for e in named if short(e)], short)
        else:
            shorts = [e for e in named if re.search(r"play short|#shorts|\bshorts?\b", e["name"], re.I)]
            videos = [e for e in named if e not in shorts and len(e["name"]) >= 18
                      and re.search(r"\bviews?\b|\bminutes?\b|\bseconds?\b|\bhours?\b|\bby\b", e["name"], re.I)] \
                or [e for e in named if e not in shorts and len(e["name"]) >= 18]
        if kind == "short":
            return shorts
        return videos or ([] if kind == "video" else shorts)

    if name in ("Google", "Bing"):
        if have_urls:
            def external(e):
                h = _host(e.get("url", ""))
                return bool(h) and not re.search(r"(?:^|\.)(?:google\.[a-z.]+|gstatic\.com|googleadservices\.com|"
                                                 r"bing\.com|microsoft\.com|msn\.com|doubleclick\.net)$", h) \
                    and "/aclk" not in e["url"] and "/url?" not in e["url"][:40]
            res = _main_column([e for e in named if external(e) and len(e["name"]) >= 6])
            return _dedupe(res, lambda e: _host(e["url"]) + urlparse(e["url"]).path)
        return _main_column([e for e in named if re.search(r"https?://|www\.|\u203A", e["name"])])

    if name in PRODUCT:
        rx = PRODUCT[name]
        if have_urls:
            def pid(e):
                m = rx.search(e.get("url", ""))
                return next((g for g in m.groups() if g), m.group(0)) if m else None
            res = [e for e in named if rx.search(e.get("url", "")) and "/sspa/" not in e["url"]
                   and not re.match(r"sponsored\b", e["name"], re.I)]
            res = _dedupe(res, lambda e: pid(e) or e["url"])
            res = [e for e in res if len(e["name"]) >= 8] or res
            if res:
                return res
        res = [e for e in named if (_named(e, words) or _PRICE.search(e["name"])) and len(e["name"]) >= 15
               and not re.match(r"sponsored\b", e["name"], re.I)]
        strong = [e for e in res if _PRICE.search(e["name"]) or len(e["name"]) >= 25]   # a product, not a filter
        return strong or res

    # any other site: what names the searched words, else long links in the main column
    res = [e for e in named if _named(e, words) and len(e["name"]) >= 12] if words else []
    if not res:
        res = [e for e in named if len(e["name"]) >= 25 or _PRICE.search(e["name"])]
    return _main_column(res)


def _main_column(res: list[dict]) -> list[dict]:
    """Results of the main column, not a side panel (Google's knowledge panel sits right of the first result)."""
    if len(res) < 3:
        return res
    lefts = sorted(e["box"][0] for e in res)
    main = lefts[len(lefts) // 3]                       # most results start at about the same x
    return [e for e in res if e["box"][0] <= main + 120]


def pick(links: list[dict], page_url: str, title: str, n: int = 1, kind: str | None = None) -> dict | None:
    """The n-th result (1 = first, -1 = last) of that kind, or None."""
    res = candidates(links, page_url, title, kind)
    if not res:
        return None
    if n == -1:
        return res[-1]
    return res[n - 1] if 0 < n <= len(res) else None


def label(e: dict) -> str:
    """A short name for what was opened: the title without views, channel and duration."""
    name = re.split(r"\s+by\s+|\s+\d[\d.,]*[kmb]? views|,\s*\d|\s+-\s+play short|\s+https?://|\s+\u203A", e["name"], flags=re.I)[0]
    return name.strip(" -|,")[:70] or e["name"][:70]


__all__ = ["pick", "candidates", "ordinal", "kind_of", "searched_words", "label", "ORDINALS"]
