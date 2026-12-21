"""Builds the concepts page and the prototypes into dist/ as self-contained HTML files:
fonts and icons are embedded, so they work offline."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).parent
SRC = ROOT / "src"
DIST = ROOT / "dist"
SVG = Path("/tmp/ms/package/rounded")

FONT_DIR = Path("/tmp/fonts/package/files")
# (family, file, weight): Latin subsets from Fontsource (SIL Open Font License), embedded so the pages work offline.
FONTS = [
    ("Figtree Variable", "figtree-latin-wght-normal.woff2", "300 900"),
    ("Plus Jakarta Sans Variable", "plus-jakarta-sans-latin-wght-normal.woff2", "200 800"),
    ("Bricolage Grotesque Variable", "bricolage-grotesque-latin-wght-normal.woff2", "200 800"),
    ("Geist Variable", "geist-latin-wght-normal.woff2", "100 900"),
    ("IBM Plex Sans Condensed", "ibm-plex-sans-condensed-latin-400-normal.woff2", "400"),
    ("IBM Plex Sans Condensed", "ibm-plex-sans-condensed-latin-500-normal.woff2", "500"),
    ("IBM Plex Sans Condensed", "ibm-plex-sans-condensed-latin-600-normal.woff2", "600 700"),
]


def font_css() -> str:
    import base64
    out = []
    for fam, file, wght in FONTS:
        b64 = base64.b64encode((FONT_DIR / file).read_bytes()).decode()
        out.append(f"@font-face{{font-family:'{fam}';font-style:normal;font-display:swap;font-weight:{wght};"
                   f"src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    return "\n".join(out)

CONCEPTS = [
    dict(id="felt", name="Felt", nav="rail", dot="#0f766e",
         tag="The desk mat itself: teal felt, white keycaps that really move, one amber key.",
         why=["Comes straight from the DeskMat logo, so the app and its icon belong together",
              "Keys travel down 3 px and lift again: pressing feels physical",
              "Switched-on buttons light up amber, the one warm colour in the app",
              "Windows app: felt sidebar with icons and names, calm light workspace"],
         good="Anyone who wants the phone to feel like a real piece of desk hardware.",
         colors=[("#0c3936", "Felt"), ("#f4f8f7", "Keycap"), ("#fbbf24", "Lit key"), ("#0f766e", "Teal"), ("#11403b", "Ink")],
         font="Figtree", ff="'Figtree Variable'"),
    dict(id="console", name="Console", nav="top", dot="#3ddc84",
         tag="Studio hardware: anodised graphite, a status light on every key, faders with real caps.",
         why=["Every button has an LED: green when on, red for the microphone",
              "Sliders look and feel like mixing-desk faders",
              "Numbers glow like a hardware display; nothing else does",
              "Windows app: tabs across the top, like units in a rack"],
         good="Streamers, musicians and podcasters who already sit in front of audio gear.",
         colors=[("#1c1f22", "Graphite"), ("#41464d", "Key"), ("#3ddc84", "LED on"), ("#ff5a4f", "LED live"), ("#ffb020", "Display")],
         font="IBM Plex Sans Condensed", ff="'IBM Plex Sans Condensed'"),
    dict(id="porcelain", name="Porcelain", nav="sidebar", dot="#2f5bea",
         tag="Bright, calm and glazed: white keys, a coloured chip per kind of button, cobalt actions.",
         why=["Colour says what a button is: violet media, coral system, blue apps, green live data",
              "Switched-on buttons turn ink-black, so the state reads from across the room",
              "The most familiar layout: closest to Windows 11 and Android settings",
              "Windows app: light sidebar, the deck centred, the editor always open on the right"],
         good="Everyday use on a desk in daylight, and people new to stream decks.",
         colors=[("#eceff5", "Mist"), ("#ffffff", "Key"), ("#2f5bea", "Cobalt"), ("#0e1525", "Ink"), ("#e5484d", "Coral")],
         font="Plus Jakarta Sans", ff="'Plus Jakarta Sans Variable'"),
    dict(id="bento", name="Bento", nav="sidebar", dot="#7c5cff",
         tag="Colour blocks by job: every kind of button has its own bold colour, names in big type.",
         why=["Find a button by colour before you read it",
              "Big names placed like labels on a box, icons in the corner",
              "Wide and tall buttons become the anchors of the page",
              "Windows app: deep plum, cards with generous corners"],
         good="Big decks with many pages, where finding a button fast matters most.",
         colors=[("#17122a", "Plum"), ("#7c5cff", "Media"), ("#ff6e5a", "System"), ("#38bdf8", "Apps"), ("#ffc53d", "Live"), ("#2dd4a7", "Stream")],
         font="Bricolage Grotesque", ff="'Bricolage Grotesque Variable'"),
    dict(id="glass", name="Midnight Glass", nav="dock", dot="#a78bfa",
         tag="Made for a screen that is always on: frosted tiles over a slow aurora, light only where it counts.",
         why=["Mostly black pixels: easy on an OLED screen that stays on all day",
              "Switched-on buttons glow in a cyan-to-violet gradient",
              "Frosted glass panels for menus, so the deck stays visible behind them",
              "Windows app: a floating dock instead of a sidebar"],
         good="A phone that sits next to the monitor all day, in a dim room.",
         colors=[("#060918", "Night"), ("#67e8f9", "Cyan"), ("#a78bfa", "Violet"), ("#fb7185", "Rose"), ("#eef2ff", "Ink")],
         font="Geist", ff="'Geist Variable'"),
]
PROTOTYPES = ["felt", "porcelain"]


def icon_names(js: str) -> list[str]:
    names = set(re.findall(r"'([a-z0-9_]+)'", js)) | set(re.findall(r'"([a-z0-9_]+)"', js))
    return sorted(n for n in names if (SVG / f"{n}.svg").exists())


def path_of(name: str) -> str:
    text = (SVG / f"{name}.svg").read_text()
    return " ".join(re.findall(r' d="([^"]+)"', text))


def icons_js(names) -> str:
    data = {n: [path_of(n), path_of(n + "-fill") if (SVG / f"{n}-fill.svg").exists() else path_of(n)] for n in names}
    return "const ICONS=" + json.dumps(data, separators=(",", ":")) + ";"


def head(title: str) -> str:
    css = font_css() + (SRC / "base.css").read_text() + (SRC / "themes.css").read_text() + (SRC / "pages.css").read_text()
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#f3f4f6">
<title>{title}</title>
<style>{css}</style></head>"""


def scripts(extra_js: str) -> str:
    js = (SRC / "engine.js").read_text() + (SRC / "shell.js").read_text() + extra_js
    return f"<script>{icons_js(icon_names(js))}\n{js}</script>"


def concepts_page() -> str:
    jump = "".join(f'<a href="#{c["id"]}"><i style="background:{c["dot"]}"></i>{c["name"]}</a>' for c in CONCEPTS)
    sections = []
    for i, c in enumerate(CONCEPTS, 1):
        sw = "".join(f'<span><i style="background:{h}"></i>{n}</span>' for h, n in c["colors"])
        why = "".join(f"<li>{w}</li>" for w in c["why"])
        try_link = (f'<a class="try" href="prototype-{c["id"]}.html">Open the working prototype</a>'
                    if c["id"] in PROTOTYPES else "")
        sections.append(f"""
<section class="concept" id="{c['id']}">
  <div class="about"><h2>{i}. {c['name']}</h2><p class="tag">{c['tag']}</p>
    <h3>What makes it different</h3><ul>{why}</ul>
    <h3>Best for</h3><p style="margin:0;color:#343a44">{c['good']}</p>
    <h3>Colours</h3><div class="sw">{sw}</div>
    <h3>Type</h3><div class="type" style="font-family:{c['ff']},system-ui">{c['font']}</div>
    {try_link}</div>
  <div class="shots">
    <div><p class="cap">Phone, held sideways. Tap, drag the volume, swipe to the next page.</p><div class="fbox" data-c="{c['id']}" data-v="phone" data-nav="{c['nav']}"></div></div>
    <div><p class="cap">Windows app. Click a button to edit it; the menu on the left works.</p><div class="fbox" data-c="{c['id']}" data-v="windows" data-nav="{c['nav']}"></div></div>
  </div>
</section>""")
    boot = """
document.querySelectorAll('.fbox[data-c]').forEach((b) => {
  const io = new IntersectionObserver((es) => { if (es[0].isIntersecting) { io.disconnect();
    DeskMatFrame(b, { theme: b.dataset.c, view: b.dataset.v, nav: b.dataset.nav, maxScale: 1 }); } }, { rootMargin: '400px' });
  io.observe(b);
});"""
    return head("DeskMat: five design directions") + f"""
<body>
<header class="top"><div><h1>Five directions for DeskMat</h1>
  <p>The same deck and the same Windows app, five ways. Every preview is live: press the buttons, drag the sliders, open the menus.
  Felt and Porcelain also have a full prototype with settings, editing and an upright phone layout.</p></div>
  <nav class="jump">{jump}</nav></header>
{''.join(sections)}
<footer class="pick"><b>Pick one</b> (or say what to take from another), and the whole app, phone and Windows, gets redesigned in that style.
Icons in every direction are Google's Material Symbols Rounded, filled when a button is pressed or on.</footer>
{scripts(boot)}
</body></html>"""


def prototype_page(cid: str) -> str:
    c = next(x for x in CONCEPTS if x["id"] == cid)
    other = next(x for x in PROTOTYPES if x != cid)
    boot = f"""
const THEME = '{cid}', NAV = '{c['nav']}';
const BAR_ICONS = ['mobile', 'desktop_windows', 'crop_16_9', 'crop_9_16'];
const st = {{ view: 'phone', upright: false }};
const stage = document.querySelector('.stage');
const ico = (n) => `<svg viewBox="0 -960 960 960"><path d="${{ICONS[n][0]}}"/></svg>`;
function draw() {{
  document.querySelectorAll('[data-view]').forEach((b) => b.classList.toggle('cur', b.dataset.view === st.view));
  document.querySelectorAll('[data-up]').forEach((b) => b.classList.toggle('cur', (b.dataset.up === '1') === st.upright));
  document.querySelector('.orient').style.display = st.view === 'phone' ? '' : 'none';
  const small = innerWidth < 700;
  stage.className = 'stage' + (small ? ' bleed' : '');
  stage.innerHTML = '';
  if (small) {{
    const root = document.createElement('div');
    stage.appendChild(root);
    new DeskMatDeck(root, {{ theme: THEME, nav: NAV, view: st.view, upright: st.view === 'phone' && innerHeight > innerWidth }});
  }} else {{
    const box = document.createElement('div');
    box.className = 'fbox'; box.setAttribute('data-fill', '');
    stage.appendChild(box);
    DeskMatFrame(box, {{ theme: THEME, nav: NAV, view: st.view, upright: st.upright, maxScale: 1.25 }});
  }}
}}
document.querySelector('.pbar').addEventListener('click', (e) => {{
  const b = e.target.closest('button'); if (!b) return;
  if (b.dataset.view) st.view = b.dataset.view;
  if (b.dataset.up) st.upright = b.dataset.up === '1';
  draw();
}});
document.querySelectorAll('[data-ic]').forEach((s) => {{ s.outerHTML = ico(s.dataset.ic); }});
let w = innerWidth, h = innerHeight;
addEventListener('resize', () => {{ if ((innerWidth < 700) !== (w < 700) || (innerWidth < 700 && (innerHeight > innerWidth) !== (h > w))) draw(); w = innerWidth; h = innerHeight; }});
draw();"""
    return head(f"DeskMat prototype: {c['name']}") + f"""
<body><div class="proto">
<div class="pbar"><b>DeskMat</b><span class="sub">{c['name']} prototype</span>
  <div class="pseg"><button data-view="phone"><i data-ic="mobile"></i>Phone</button><button data-view="windows"><i data-ic="desktop_windows"></i>Windows</button></div>
  <div class="pseg orient"><button data-up="0" aria-label="Sideways"><i data-ic="crop_16_9"></i></button><button data-up="1" aria-label="Upright"><i data-ic="crop_9_16"></i></button></div>
  <span class="sp"></span><a href="prototype-{other}.html">{next(x for x in CONCEPTS if x['id'] == other)['name']}</a><a class="all" href="concepts.html">All five</a></div>
<div class="stage"></div></div>
{scripts(boot)}
</body></html>"""


if __name__ == "__main__":
    DIST.mkdir(exist_ok=True)
    (DIST / "concepts.html").write_text(concepts_page())
    for cid in PROTOTYPES:
        (DIST / f"prototype-{cid}.html").write_text(prototype_page(cid))
    for f in sorted(DIST.iterdir()):
        print(f.name, f.stat().st_size)
