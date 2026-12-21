"""Names the assistant knows, and how a misheard name is matched to one of them.

Most failures in real use started with speech recognition writing a name by sound: "Meesho" came out as "Miso",
"me show", "Mission"; a contact as "Vithan". So every name the assistant acts on is checked against this list
first: the built-in apps, the sites below (an Indian list first, then global ones), the windows and tabs that are
open, chat names seen in WhatsApp, and the words added in the Assistant settings.

A name is matched by its letters and by how it sounds (`sound_key`). A repair is used only when the name as heard
matches nothing; two close candidates make the assistant ask ("Did you mean Meesho or Myntra?") instead of guessing.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from urllib.parse import quote, quote_plus

# name, address, search address ({q} = the words, already escaped; None = search the site through Google),
# other names it is called by (spoken, short or misspelled), group
_SITES: list[tuple[str, str, str | None, tuple[str, ...], str]] = [
    # ---- shopping (India) ----
    ("Amazon", "https://www.amazon.in", "https://www.amazon.in/s?k={q}", ("amazon india", "amazone", "amazon.in"), "Shopping"),
    ("Flipkart", "https://www.flipkart.com", "https://www.flipkart.com/search?q={q}", ("flipcart", "flip kart", "flipkart.com"), "Shopping"),
    ("Meesho", "https://www.meesho.com", "https://www.meesho.com/search?q={q}", ("meesho.com", "misho", "meeshow", "mi sho"), "Shopping"),
    ("Myntra", "https://www.myntra.com", "https://www.myntra.com/{slug}?rawQuery={q}", ("myntra.com", "mintra", "mantra fashion"), "Shopping"),
    ("Ajio", "https://www.ajio.com", "https://www.ajio.com/search/?text={q}", ("ajio.com", "ajeo", "ajiyo"), "Shopping"),
    ("Nykaa", "https://www.nykaa.com", "https://www.nykaa.com/search/result/?q={q}", ("nykaa.com", "nyka", "naika", "nykaa fashion"), "Shopping"),
    ("Snapdeal", "https://www.snapdeal.com", "https://www.snapdeal.com/search?keyword={q}", ("snap deal",), "Shopping"),
    ("JioMart", "https://www.jiomart.com", "https://www.jiomart.com/search/{q}", ("jio mart",), "Shopping"),
    ("Croma", "https://www.croma.com", "https://www.croma.com/searchB?q={q}", ("chroma store",), "Shopping"),
    ("Tata CLiQ", "https://www.tatacliq.com", "https://www.tatacliq.com/search/?searchCategory=all&text={q}", ("tata cliq", "tata click"), "Shopping"),
    ("Reliance Digital", "https://www.reliancedigital.in", "https://www.reliancedigital.in/search?q={q}", (), "Shopping"),
    ("Decathlon", "https://www.decathlon.in", "https://www.decathlon.in/search?query={q}", ("decathlon india",), "Shopping"),
    ("Lenskart", "https://www.lenskart.com", "https://www.lenskart.com/search?q={q}", ("lens kart",), "Shopping"),
    ("FirstCry", "https://www.firstcry.com", "https://www.firstcry.com/search?q={q}", ("first cry",), "Shopping"),
    ("IndiaMART", "https://www.indiamart.com", "https://dir.indiamart.com/search.mp?ss={q}", ("india mart",), "Shopping"),
    ("Pepperfry", "https://www.pepperfry.com", None, ("pepper fry",), "Shopping"),
    # ---- groceries and food ----
    ("Blinkit", "https://blinkit.com", "https://blinkit.com/s/?q={q}", ("blink it", "grofers"), "Groceries and food"),
    ("Zepto", "https://www.zeptonow.com", "https://www.zeptonow.com/search?query={q}", ("zepto now",), "Groceries and food"),
    ("BigBasket", "https://www.bigbasket.com", "https://www.bigbasket.com/ps/?q={q}", ("big basket",), "Groceries and food"),
    ("Swiggy", "https://www.swiggy.com", None, ("swiggy instamart", "instamart"), "Groceries and food"),
    ("Zomato", "https://www.zomato.com", None, (), "Groceries and food"),
    # ---- travel ----
    ("IRCTC", "https://www.irctc.co.in", None, ("irctc train", "railway booking", "i r c t c"), "Travel"),
    ("MakeMyTrip", "https://www.makemytrip.com", None, ("make my trip", "mmt"), "Travel"),
    ("Goibibo", "https://www.goibibo.com", None, ("go ibibo",), "Travel"),
    ("Cleartrip", "https://www.cleartrip.com", None, ("clear trip",), "Travel"),
    ("ixigo", "https://www.ixigo.com", None, ("ixigo trains",), "Travel"),
    ("redBus", "https://www.redbus.in", None, ("red bus",), "Travel"),
    ("Ola", "https://www.olacabs.com", None, ("ola cabs",), "Travel"),
    ("Uber", "https://www.uber.com/in/en", None, (), "Travel"),
    # ---- money ----
    ("Paytm", "https://paytm.com", None, ("pay tm",), "Money"),
    ("PhonePe", "https://www.phonepe.com", None, ("phone pe", "phonepay"), "Money"),
    ("Groww", "https://groww.in", None, ("grow app",), "Money"),
    ("Zerodha Kite", "https://kite.zerodha.com", None, ("kite", "zerodha"), "Money"),
    ("CRED", "https://cred.club", None, (), "Money"),
    ("SBI Online", "https://www.onlinesbi.sbi", None, ("sbi", "state bank"), "Money"),
    ("HDFC NetBanking", "https://netbanking.hdfcbank.com", None, ("hdfc", "hdfc bank"), "Money"),
    ("ICICI Bank", "https://www.icicibank.com", None, ("icici",), "Money"),
    # ---- watch and listen ----
    ("JioHotstar", "https://www.hotstar.com", "https://www.hotstar.com/in/explore?search_query={q}", ("hotstar", "jio hotstar", "jio cinema", "jiocinema", "disney hotstar"), "Watch and listen"),
    ("SonyLIV", "https://www.sonyliv.com", None, ("sony liv", "sony live"), "Watch and listen"),
    ("ZEE5", "https://www.zee5.com", "https://www.zee5.com/search?q={q}", ("zee 5", "zee five"), "Watch and listen"),
    ("MX Player", "https://www.mxplayer.in", None, ("mx player",), "Watch and listen"),
    ("JioSaavn", "https://www.jiosaavn.com", "https://www.jiosaavn.com/search/{path}", ("saavn", "jio saavn", "saavan"), "Watch and listen"),
    ("Gaana", "https://gaana.com", "https://gaana.com/search/{path}", ("gana",), "Watch and listen"),
    ("Wynk Music", "https://wynk.in", None, ("wynk",), "Watch and listen"),
    ("Netflix", "https://www.netflix.com", "https://www.netflix.com/search?q={q}", (), "Watch and listen"),
    ("Prime Video", "https://www.primevideo.com", None, ("amazon prime", "prime"), "Watch and listen"),
    ("YouTube Music", "https://music.youtube.com", "https://music.youtube.com/search?q={q}", ("yt music",), "Watch and listen"),
    ("YouTube", "https://www.youtube.com", "https://www.youtube.com/results?search_query={q}", ("yt", "you tube"), "Watch and listen"),
    ("Spotify Web", "https://open.spotify.com", "https://open.spotify.com/search/{path}", (), "Watch and listen"),
    # ---- news ----
    ("Times of India", "https://timesofindia.indiatimes.com", None, ("toi",), "News"),
    ("NDTV", "https://www.ndtv.com", None, (), "News"),
    ("The Hindu", "https://www.thehindu.com", None, (), "News"),
    ("Hindustan Times", "https://www.hindustantimes.com", None, (), "News"),
    ("Indian Express", "https://indianexpress.com", None, (), "News"),
    ("Aaj Tak", "https://www.aajtak.in", None, ("aajtak",), "News"),
    ("Dainik Bhaskar", "https://www.bhaskar.com", None, ("bhaskar",), "News"),
    ("Divya Bhaskar", "https://www.divyabhaskar.co.in", None, (), "News"),
    ("Gujarat Samachar", "https://www.gujaratsamachar.com", None, (), "News"),
    ("Sandesh", "https://sandesh.com", None, (), "News"),
    ("Moneycontrol", "https://www.moneycontrol.com", None, ("money control",), "News"),
    ("Cricbuzz", "https://www.cricbuzz.com", None, ("cric buzz",), "News"),
    # ---- work, study and government ----
    ("Naukri", "https://www.naukri.com", None, ("naukri.com", "nokri"), "Work and study"),
    ("Internshala", "https://internshala.com", None, (), "Work and study"),
    ("Unstop", "https://unstop.com", None, (), "Work and study"),
    ("GeeksforGeeks", "https://www.geeksforgeeks.org", "https://www.geeksforgeeks.org/search/?gq={q}", ("gfg", "geeks for geeks"), "Work and study"),
    ("LeetCode", "https://leetcode.com", None, ("leet code",), "Work and study"),
    ("Coursera", "https://www.coursera.org", "https://www.coursera.org/search?query={q}", (), "Work and study"),
    ("NPTEL", "https://nptel.ac.in", None, (), "Work and study"),
    ("DigiLocker", "https://www.digilocker.gov.in", None, ("digi locker",), "Government"),
    ("UMANG", "https://web.umang.gov.in", None, (), "Government"),
    ("Aadhaar", "https://uidai.gov.in", None, ("uidai", "aadhar"), "Government"),
    ("Income Tax", "https://www.incometax.gov.in", None, ("income tax portal", "itr"), "Government"),
    ("EPFO", "https://www.epfindia.gov.in", None, ("pf", "epf"), "Government"),
    ("Parivahan", "https://parivahan.gov.in", None, (), "Government"),
    # ---- social ----
    ("WhatsApp Web", "https://web.whatsapp.com", None, (), "Social"),
    ("Instagram", "https://www.instagram.com", None, ("insta",), "Social"),
    ("Facebook", "https://www.facebook.com", None, ("fb",), "Social"),
    ("X", "https://x.com", "https://x.com/search?q={q}", ("twitter",), "Social"),
    ("ShareChat", "https://sharechat.com", None, ("share chat",), "Social"),
    ("Quora", "https://www.quora.com", "https://www.quora.com/search?q={q}", (), "Social"),
    ("Reddit", "https://www.reddit.com", "https://www.reddit.com/search/?q={q}", (), "Social"),
    ("Pinterest", "https://www.pinterest.com", "https://www.pinterest.com/search/pins/?q={q}", (), "Social"),
    ("Telegram Web", "https://web.telegram.org", None, (), "Social"),
    # ---- search and tools ----
    ("Google", "https://www.google.com", "https://www.google.com/search?q={q}", (), "Search"),
    ("Google Images", "https://images.google.com", "https://www.google.com/search?tbm=isch&q={q}", ("images",), "Search"),
    ("Google Maps", "https://www.google.com/maps", "https://www.google.com/maps/search/{q}", ("maps",), "Search"),
    ("Bing", "https://www.bing.com", "https://www.bing.com/search?q={q}", (), "Search"),
    ("Wikipedia", "https://www.wikipedia.org", "https://en.wikipedia.org/w/index.php?search={q}", ("wiki",), "Search"),
    ("GitHub", "https://github.com", "https://github.com/search?q={q}", ("git hub",), "Search"),
    ("Stack Overflow", "https://stackoverflow.com", "https://stackoverflow.com/search?q={q}", (), "Search"),
    ("LinkedIn", "https://www.linkedin.com", "https://www.linkedin.com/search/results/all/?keywords={q}", ("linked in",), "Search"),
    ("ChatGPT", "https://chatgpt.com", "https://chatgpt.com/?q={q}", ("chat gpt",), "Search"),
]


@dataclass
class Site:
    name: str
    url: str
    search: str | None
    aliases: tuple[str, ...]
    group: str

    @property
    def host(self) -> str:
        return re.sub(r"^https?://(?:www\.)?", "", self.url).split("/")[0]

    def search_url(self, words: str) -> str:
        if not self.search:
            return "https://www.google.com/search?q=" + quote_plus(f"{words} site:{self.host}")
        slug = re.sub(r"[^a-z0-9]+", "-", words.lower()).strip("-") or "search"
        return self.search.format(q=quote_plus(words), path=quote(words), slug=slug)


SITES: list[Site] = [Site(*row) for row in _SITES]


def site(name: str) -> Site | None:
    """A site by its name, another name for it, or its address ("Amazon", "amazon.in", "flipcart")."""
    n = _norm(name)
    if not n:
        return None
    for s in SITES:
        if n == _norm(s.name) or n in (_norm(a) for a in s.aliases) or n == _norm(s.host) or n == _norm(s.host.split(".")[0]):
            return s
    return None


def site_of_page(url: str, title: str = "") -> Site | None:
    """The site a page belongs to, from its address (best) or its title ("... | Flipkart.com", "- YouTube")."""
    host = re.sub(r"^(?:https?://)?(?:www\.|m\.)?", "", (url or "").lower()).split("/")[0]
    if host:
        for s in sorted(SITES, key=lambda s: -len(s.host)):        # music.youtube.com before youtube.com
            h = s.host.lower()
            if host == h or host.endswith("." + h) or (h.split(".")[0] == host.split(".")[0] and h.split(".")[0] not in ("google",)):
                return s
        if host.split(".")[0] == "google" or ".google." in host:
            return site("Google")
    t = (title or "").lower()
    # the site's own name is usually the title's last part ("linkedin - Google Search" is a Google page)
    parts = [p for p in re.split(r"\s+[-|\u2013\u2014]\s+|\s*\|\s*", t) if p.strip()]
    for chunk in ([parts[-1]] if len(parts) > 1 else []) + [t]:
        for s in sorted(SITES, key=lambda s: -len(s.name)):
            key = s.name.lower()
            if len(key) >= 4 and re.search(rf"(?:^|[\s.:|\-]){re.escape(key)}(?:\.com|\.in)?(?:$|[\s.:|\-])", chunk):
                return s
        if chunk.startswith("google") or chunk.endswith("google search"):
            return site("Google")
    return None


# ---- matching by sound ---------------------------------------------------------------------------------
def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def sound_key(s: str) -> str:
    """How a name sounds, roughly, in English letters: the consonants, with the usual spelling differences
    removed. "Meesho", "Miso" and "me show" all become "ms"; "Flipkart" and "flipcart" both "flpkrt"."""
    t = re.sub(r"[^a-z]", "", (s or "").lower())
    if not t:
        return ""
    for a, b in (("ph", "f"), ("sh", "s"), ("ch", "s"), ("tch", "s"), ("ck", "k"), ("qu", "k"), ("q", "k"),
                 ("x", "ks"), ("z", "s"), ("w", ""), ("gh", "g"), ("kh", "k"), ("th", "t"), ("dh", "d"),
                 ("bh", "b"), ("v", "b")):
        t = t.replace(a, b)
    t = re.sub(r"c(?=[eiy])", "s", t).replace("c", "k")
    head, rest = t[0], re.sub(r"[aeiouyh]", "", t[1:])
    key = head + rest                                     # the first sound stays, vowel or not ("Amazon" = "amsn")
    return re.sub(r"(.)\1+", r"\1", key)


def likeness(heard: str, name: str) -> float:
    """0..1: how likely `heard` is `name` misheard (letters, then sound)."""
    a, b = _norm(heard), _norm(name)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    letters = difflib.SequenceMatcher(None, a, b).ratio()
    ka, kb = sound_key(heard), sound_key(name)
    sound = 0.0
    if ka and kb:
        sound = 1.0 if ka == kb else difflib.SequenceMatcher(None, ka, kb).ratio() * 0.9
        if len(kb) <= 2:                                   # "ms": too short to stand on its own
            sound = min(sound, letters + 0.25)
    return max(letters, 0.55 * letters + 0.45 * sound)


@dataclass
class Match:
    name: str
    kind: str                     # "app", "site", "window", "contact", "word"
    score: float
    item: object = None
    others: list = field(default_factory=list)


def best_match(heard: str, entries: list[tuple[str, str, object]], at_least: float = 0.72,
               margin: float = 0.08) -> Match | None:
    """The entry `heard` most likely means: [(name, kind, item)]. None when nothing is close. When two different
    names are about as likely, `others` holds the runner-up so the caller can ask which one."""
    scored = []
    for name, kind, item in entries:
        s = likeness(heard, name)
        if s >= at_least - margin:
            scored.append((s, name, kind, item))
    if not scored:
        return None
    scored.sort(key=lambda x: -x[0])
    s, name, kind, item = scored[0]
    if s < at_least:
        return None
    seen, rivals = {_key(item, name)}, []
    for x in scored[1:]:
        k = _key(x[3], x[1])
        if k not in seen and s - x[0] < margin:
            seen.add(k)
            rivals.append(_label(x[3], x[1]))
    return Match(_label(item, name), kind, s, item, rivals[:2])


def suggest(heard: str, entries: list[tuple[str, str, object]], at_least: float = 0.66) -> str | None:
    """A name to offer back ("Did you mean Meesho?") when nothing matched well enough to act on. Only for a
    name of about the same length, said as one or two words ("tmk oc thing" is not "Settings")."""
    a = _norm(heard)
    if not a or len((heard or "").split()) > 2:
        return None
    m = best_match(heard, entries, at_least=at_least, margin=0.0)
    if not m:
        return None
    b = _norm(m.name)
    return m.name if 0.6 <= len(a) / max(1, len(b)) <= 1.6 else None


def _key(item, name: str):
    return _label(item, name).lower()


def _label(item, name: str) -> str:
    """The proper name of what matched: "Meesho", not the alias "meeshow" that matched."""
    return getattr(item, "name", None) or (item.get("name") if isinstance(item, dict) and item.get("name") else name)


def site_entries() -> list[tuple[str, str, object]]:
    out = []
    for s in SITES:
        out.append((s.name, "site", s))
        out.extend((a, "site", s) for a in s.aliases if len(_norm(a)) >= 3)
    return out


def hint_names(limit: int = 30) -> list[str]:
    """The site names worth giving speech recognition as hints, most used in India first."""
    first = ["WhatsApp", "YouTube", "Flipkart", "Amazon", "Meesho", "Myntra", "Swiggy", "Zomato", "Blinkit", "Zepto",
             "IRCTC", "Paytm", "PhonePe", "JioHotstar", "Instagram", "LinkedIn", "Naukri", "Ajio", "Nykaa",
             "MakeMyTrip", "BigBasket", "Spotify", "Gmail", "ChatGPT", "Chrome"]
    return first[:limit]


__all__ = ["SITES", "Site", "site", "site_of_page", "sound_key", "likeness", "best_match", "suggest", "Match", "site_entries",
           "hint_names"]
