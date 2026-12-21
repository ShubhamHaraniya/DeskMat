"""Icons and pictures for the concepts, embedded once as CSS classes or inline SVG."""
import base64
import json
import re
from pathlib import Path

HERE = Path(__file__).parent
SI = Path("/tmp/si/package")
FE = Path("/tmp/fe/package/assets")
MS = Path("/tmp/ms/package/rounded")
FONT_DIR = Path("/tmp/fonts2")

_brand_data = {d["slug"] if "slug" in d else d["title"].lower(): d for d in json.load(open(SI / "data/simple-icons.json"))}

EMOJI = {
    "mic": "1f399-fe0f", "headphones": "1f3a7", "camera": "1f4f8", "lock": "1f512", "laptop": "1f4bb", "alarm": "23f0",
    "bulb": "1f4a1", "fire": "1f525", "rocket": "1f680", "note": "1f3b5", "sparkles": "2728", "gear": "2699-fe0f",
    "game": "1f3ae", "hourglass": "23f3", "coffee": "2615", "desktop": "1f5a5-fe0f", "mute": "1f507", "speaker": "1f50a",
    "moon": "1f319", "folder": "1f4c1", "clapper": "1f3ac", "speech": "1f4ac", "keyboard": "2328-fe0f", "mouse": "1f5b1-fe0f",
    "red": "1f534", "shield": "1f6e1-fe0f", "clipboard": "1f4cb", "globe": "1f310", "phone": "1f4f1", "bolt": "26a1",
    "home": "1f3e0", "target": "1f3af", "skull": "1f480", "party": "1f389", "palette": "1f3a8", "tv": "1f4fa",
    "megaphone": "1f4e2", "floppy": "1f4be", "battery": "1f50b", "sun": "2600-fe0f", "star": "2b50", "chart": "1f4c8",
    "puzzle": "1f9e9", "bell": "1f514", "clock": "1f570-fe0f", "scroll": "1f4dc", "wrench": "1f527",
}

ART = ["cover1", "cover2", "cover3", "scene-camera", "scene-screen", "scene-brb", "game", "wall-spring", "wall-bloom",
       "wall-sunset", "wall-ocean", "wall-graphite", "wall-mint", "wall-nebula"]


def b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def assets_css() -> str:
    out = [".emo{display:block;background:center/contain no-repeat;flex:none}"]
    for k, code in EMOJI.items():
        out.append(f".e-{k}{{background-image:url(data:image/webp;base64,{b64(FE / f'{code}.webp')})}}")
    for a in ART:
        out.append(f".a-{a}{{background-image:url(data:image/webp;base64,{b64(HERE / 'art' / f'{a}.webp')})}}")
    out.append(".art{background-size:cover;background-position:center}")
    return "\n".join(out)


def emo(name: str, cls: str = "") -> str:
    assert name in EMOJI, name
    return f'<i class="emo e-{name} {cls}"></i>'


def brand(slug: str, cls: str = "") -> str:
    text = (SI / "icons" / f"{slug}.svg").read_text()
    d = re.search(r' d="([^"]+)"', text).group(1)
    return f'<svg class="bl {cls}" viewBox="0 0 24 24" aria-hidden="true"><path d="{d}"/></svg>'


def hexof(slug: str) -> str:
    for d in _brand_data.values():
        if d.get("slug") == slug or d["title"].lower().replace(" ", "") == slug:
            return "#" + d["hex"]
    raise KeyError(slug)


def _ms(name: str, fill: bool) -> str:
    f = MS / (f"{name}-fill.svg" if fill and (MS / f"{name}-fill.svg").exists() else f"{name}.svg")
    return " ".join(re.findall(r' d="([^"]+)"', f.read_text()))


def ms(name: str, fill: bool = False, cls: str = "") -> str:
    return f'<svg class="ms {cls}" viewBox="0 -960 960 960" aria-hidden="true"><path d="{_ms(name, fill)}"/></svg>'


FONTS = [
    ("Inter Tight Variable", "inter-tight-latin-wght-normal.woff2", "100 900"),
    ("Inter Variable", "inter-latin-wght-normal.woff2", "100 900"),
    ("Doto Variable", "doto-latin-wght-normal.woff2", "100 900"),
    ("Outfit Variable", "outfit-latin-wght-normal.woff2", "100 900"),
    ("Space Grotesk Variable", "space-grotesk-latin-wght-normal.woff2", "300 700"),
]


def fonts_css() -> str:
    return "\n".join(
        f"@font-face{{font-family:'{fam}';font-style:normal;font-display:swap;font-weight:{w};"
        f"src:url(data:font/woff2;base64,{b64(FONT_DIR / file)}) format('woff2')}}" for fam, file, w in FONTS)
