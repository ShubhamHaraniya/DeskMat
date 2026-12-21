"""Builds the concepts page and the prototypes (self-contained HTML: fonts, icons and pictures embedded)."""
import sys
from pathlib import Path

import assets
import c_keylight

HERE = Path(__file__).parent
DIST = HERE / "dist"
CONCEPTS = [c_keylight]
for mod in ("c_springboard", "c_glyph", "c_fluent", "c_prism"):
    try:
        CONCEPTS.append(__import__(mod))
    except ModuleNotFoundError:
        pass

BASE = r"""
* { box-sizing: border-box; }
html, body { margin: 0; }
.fit { position: relative; width: 100%; }
.fit > .scr { position: absolute; left: 50%; top: 0; transform-origin: top center; overflow: hidden; }
.scr { position: relative; -webkit-font-smoothing: antialiased; user-select: none; -webkit-tap-highlight-color: transparent; }
.scr input { user-select: text; }
.scr button:focus-visible { outline: 2px solid #0a84ff; outline-offset: 2px; }
.scr h2, .scr h3, .scr p { margin: 0; }
.phone-frame { border-radius: 52px; }
.toast { position: absolute; z-index: 50; left: 50%; bottom: 18px; transform: translate(-50%, 20px); opacity: 0; pointer-events: none; padding: 10px 16px; border-radius: 14px;
  background: rgba(20,20,24,.92); color: #fff; font: 500 13.5px/1.3 'Inter Variable', system-ui, sans-serif; box-shadow: 0 16px 40px -12px rgba(0,0,0,.6); transition: .25s; white-space: nowrap; backdrop-filter: blur(12px); }
.toast.show { opacity: 1; transform: translate(-50%, 0); }
@media (prefers-reduced-motion: reduce) { .scr *, .scr *::before, .scr *::after { animation: none !important; transition: none !important; } }
"""


ROOTS = {"keylight": ("kl-phone", "kl-win"), "spring": ("sp-phone", "sp-win"), "glyph": ("gp", "gw"),
         "fluent": ("fp", "fw"), "prism": ("pp", "pw")}
ROOT_OF = {"c_keylight": "keylight", "c_springboard": "spring", "c_glyph": "glyph", "c_fluent": "fluent", "c_prism": "prism"}


def scope(css: str, root: str) -> str:
    """Prefixes every selector with the concept's root class, so concepts can't restyle each other."""
    import re
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, i, n = [], 0, len(css)
    own = ROOTS[root]
    while i < n:
        j = css.find("{", i)
        if j < 0:
            out.append(css[i:]); break
        head = css[i:j].strip()
        if head.startswith("@keyframes") or head.startswith("@font-face"):
            depth, k = 0, j
            while k < n:
                depth += css[k] == "{"
                depth -= css[k] == "}"
                k += 1
                if depth == 0:
                    break
            out.append(css[i:k]); i = k; continue
        k = css.find("}", j)
        sels = []
        for sel in head.split(","):
            sel = sel.strip()
            if not sel:
                continue
            if sel.startswith(f".{root}") or sel.startswith(f":where(.{root})"):
                sels.append(sel)
            elif any(sel.startswith(f".{r}") and (len(sel) == len(r) + 1 or not (sel[len(r) + 1].isalnum() or sel[len(r) + 1] in "-_")) for r in own):
                sels.append(f".{root}" + sel)
            else:
                sels.append(f".{root} " + sel)
        out.append(", ".join(sels) + " " + css[j:k + 1] + "\n")
        i = k + 1
    return "".join(out)


def page(title, body, extra_css="", extra_js=""):
    css = assets.fonts_css() + assets.assets_css() + BASE + "".join(scope(c.CSS, ROOT_OF[c.__name__]) for c in CONCEPTS) + extra_css
    js = (HERE / "ui.js").read_text() + extra_js
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{title}</title><style>{css}</style></head>
<body>{body}<script>{js}</script></body></html>"""


def test_page():
    parts = []
    for c in CONCEPTS:
        parts.append(f'<h2 style="font:600 20px system-ui;margin:30px">{c.NAME}</h2>'
                     f'<div class="fit" data-w="880" data-h="410">{c.phone()}</div><div style="height:30px"></div>'
                     f'<div class="fit" data-w="1280" data-h="800">{c.windows()}</div>')
    return page("test", '<div style="max-width:1300px;margin:auto;padding:20px;background:#e9eaee">' + "".join(parts) + "</div>")


PAGE_CSS = r"""
body { background: #f0f0f2; color: #141417; font: 15px/1.55 'Inter Variable', 'Segoe UI Variable', system-ui, sans-serif; -webkit-font-smoothing: antialiased; }
.hdr { max-width: 1320px; margin: 0 auto; padding: 64px 32px 8px; }
.hdr h1 { font: 750 clamp(34px, 5vw, 60px)/1 'Inter Tight Variable', system-ui, sans-serif; letter-spacing: -.035em; margin: 0; }
.hdr p { max-width: 64ch; color: #55555f; margin: 16px 0 0; }
.toc { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 22px; }
.toc a { text-decoration: none; color: inherit; padding: 9px 16px; border-radius: 999px; background: #fff; box-shadow: 0 0 0 1px #e2e2e7; font-weight: 600; font-size: 14px; }
.toc a span { color: #8a8a94; font-weight: 500; margin-left: 6px; }
.cpt { max-width: 1320px; margin: 0 auto; padding: 56px 32px 24px; }
.cpt-h { display: grid; grid-template-columns: auto 1fr auto; gap: 8px 22px; align-items: end; margin-bottom: 22px; }
.cpt-h .no { font: 750 64px/0.9 'Inter Tight Variable', system-ui; color: #d4d4da; }
.cpt-h h2 { margin: 0; font: 750 36px/1.05 'Inter Tight Variable', system-ui; letter-spacing: -.025em; }
.cpt-h h2 small { display: block; font: 500 14px/1.4 'Inter Variable', system-ui; color: #77777f; letter-spacing: 0; margin-top: 4px; }
.cpt-h .open { justify-self: end; text-decoration: none; padding: 12px 20px; border-radius: 14px; background: #141417; color: #fff; font-weight: 650; font-size: 14.5px; white-space: nowrap; }
.cpt-h ul { grid-column: 2 / -1; margin: 0; padding: 0; list-style: none; display: flex; flex-wrap: wrap; gap: 6px 22px; color: #44444d; font-size: 14.5px; }
.cpt-h ul li::before { content: ""; display: inline-block; width: 6px; height: 6px; border-radius: 50%; background: #b5b5be; margin: 0 9px 2px 0; }
.shot { margin: 14px 0 0; } .shot .cap { font-size: 13px; color: #77777f; margin: 0 0 10px; }
.shot .fit > .scr { box-shadow: 0 40px 80px -40px rgba(20,20,30,.45), 0 0 0 1px rgba(0,0,0,.06); }
.shot.ph .fit > .scr { border-radius: 40px; box-shadow: 0 0 0 10px #0d0d0f, 0 0 0 11px #2a2a2e, 0 40px 80px -40px rgba(20,20,30,.6); }
.shot.win .fit > .scr { border-radius: 12px; }
.pickme { max-width: 1320px; margin: 40px auto 0; padding: 40px 32px 80px; border-top: 1px solid #dedee3; color: #55555f; font-size: 15px; }
.pickme b { color: #141417; }
@media (max-width: 800px) { .hdr { padding-top: 36px; } .cpt { padding: 40px 16px 16px; } .cpt-h { grid-template-columns: 1fr; } .cpt-h .no { display: none; } .cpt-h ul { grid-column: 1; } .cpt-h .open { justify-self: start; } }
/* prototype shell */
.pbar { position: fixed; left: 0; right: 0; top: 0; height: 58px; z-index: 10; display: flex; align-items: center; gap: 12px; padding: 0 18px; background: rgba(255,255,255,.85); backdrop-filter: blur(20px); border-bottom: 1px solid #e2e2e7; }
.pbar b { font: 700 16px 'Inter Tight Variable', system-ui; } .pbar .sub { color: #77777f; font-size: 14px; }
.pseg { display: flex; padding: 3px; border-radius: 11px; background: #ececf0; } .pseg button { font: inherit; font-size: 13.5px; font-weight: 650; border: 0; background: none; padding: 7px 16px; border-radius: 8px; color: #6a6a74; cursor: pointer; }
.pseg button.cur { background: #fff; color: #141417; box-shadow: 0 1px 3px rgba(0,0,0,.14); }
.pbar .sp { flex: 1; } .pbar a { color: #55555f; text-decoration: none; font-weight: 600; font-size: 14px; }
.pstage { position: fixed; left: 0; right: 0; top: 58px; bottom: 0; padding: 24px; }
.pstage .fit { height: 100%; } .pstage .view { display: none; height: 100%; } .pstage .view.show { display: block; }
.pstage .ph .fit > .scr { border-radius: 40px; box-shadow: 0 0 0 10px #0d0d0f, 0 0 0 11px #2a2a2e, 0 40px 80px -40px rgba(20,20,30,.6); }
.pstage .win .fit > .scr { border-radius: 12px; box-shadow: 0 40px 80px -40px rgba(20,20,30,.45), 0 0 0 1px rgba(0,0,0,.08); }
@media (max-width: 700px) and (orientation: portrait) { .pstage .view.ph::after { content: "Turn your phone sideways for the full-size deck"; position: absolute; left: 0; right: 0; bottom: 18%; text-align: center; color: #77777f; font-size: 14px; } }
@media (max-height: 500px) { .pbar { height: 44px; } .pstage { top: 44px; padding: 14px; } }
@media (max-width: 700px) { .pbar .sub, .pbar a.all { display: none; } .pstage { padding: 12px 8px; } .pstage .ph .fit > .scr { border-radius: 24px; box-shadow: 0 0 0 6px #0d0d0f; } }
"""

COPY = {
    "c_keylight": ("After Elgato Stream Deck +", ["Every key is a little screen: album art, camera scenes, brand logos, 3D icons",
                   "Touch strip for volume, mic and lights", "Windows: Elgato-style action library, drag onto a key"]),
    "c_springboard": ("After iPhone and Mac", ["Glossy app icons and a dock", "Widgets for music, PC stats and focus",
                      "Windows: frosted sidebar, settings grouped like iPhone Settings"]),
    "c_glyph": ("After Nothing OS", ["Black, white and one red", "Dot-matrix numbers, a spinning record for music",
                "Round keys flash a light ring when pressed"]),
    "c_fluent": ("After Windows 11", ["Quick Settings tiles, media flyout and sliders", "Microsoft's Fluent 3D icons",
                 "Windows: looks like the Windows 11 Settings app"]),
    "c_prism": ("Colour gradient icons", ["Light, floating cards", "Glowing gradient icons with depth",
                "A card fills with its colour when switched on"]),
}
PROTOS = {"c_keylight": "prototype-keylight.html", "c_springboard": "prototype-springboard.html"}


def concepts_page():
    toc = "".join(f'<a href="#{c.__name__}">{c.NAME}<span>{COPY[c.__name__][0].replace("After ", "")}</span></a>' for c in CONCEPTS)
    secs = []
    for i, c in enumerate(CONCEPTS, 1):
        ref, bullets = COPY[c.__name__]
        link = f'<a class="open" href="{PROTOS[c.__name__]}">Open working prototype</a>' if c.__name__ in PROTOS else "<span></span>"
        secs.append(f"""<section class="cpt" id="{c.__name__}"><div class="cpt-h"><span class="no">{i}</span><h2>{c.NAME}<small>{ref}</small></h2>{link}
  <ul>{"".join(f"<li>{b}</li>" for b in bullets)}</ul></div>
  <div class="shot ph"><p class="cap">Phone, held sideways. Everything works: tap, toggle, drag sliders, play music.</p><div class="fit" data-w="880" data-h="410" data-max="1">{c.phone()}</div></div>
  <div class="shot win"><p class="cap">Windows app. Click a button on the deck to edit it.</p><div class="fit" data-w="1280" data-h="800" data-max="1">{c.windows()}</div></div></section>""")
    body = f"""<header class="hdr"><h1>Five new directions for DeskMat</h1>
  <p>Each one follows a different app you named, with its own layout on the phone and in Windows. Buttons use real brand logos,
  Microsoft's Fluent 3D icons, album art and camera scenes. All previews are live.</p><nav class="toc">{toc}</nav></header>
{"".join(secs)}
<footer class="pickme"><b>Pick one</b>, or combine (for example “Keylight keys with the Fluent Windows app”), and the whole app, phone and Windows, gets redesigned in that style.</footer>"""
    return page("DeskMat: five new directions", body, PAGE_CSS)


def proto_page(mod):
    c = next(x for x in CONCEPTS if x.__name__ == mod)
    other = next(m for m in PROTOS if m != mod)
    oc = next(x for x in CONCEPTS if x.__name__ == other)
    body = f"""<div class="pbar"><b>DeskMat</b><span class="sub">{c.NAME} prototype</span>
  <div class="pseg"><button class="cur" data-v="ph">Phone</button><button data-v="win">Windows</button></div><span class="sp"></span>
  <a href="{PROTOS[other]}">{oc.NAME}</a><a class="all" href="concepts.html">All five</a></div>
<div class="pstage"><div class="view ph show"><div class="fit" data-fill data-w="880" data-h="410" data-max="1.6">{c.phone(True)}</div></div>
  <div class="view win"><div class="fit" data-fill data-w="1280" data-h="800" data-max="1.2">{c.windows("all")}</div></div></div>"""
    js = """
document.querySelector('.pseg').addEventListener('click', (e) => {
  const b = e.target.closest('button'); if (!b) return;
  document.querySelectorAll('.pseg button').forEach((x) => x.classList.toggle('cur', x === b));
  document.querySelectorAll('.pstage .view').forEach((v) => { v.classList.toggle('show', v.classList.contains(b.dataset.v)); });
  document.querySelectorAll('.pstage .view.show .fit').forEach((f) => window.DMfit(f));
});"""
    return page(f"DeskMat prototype: {c.NAME}", body, PAGE_CSS, js)


if __name__ == "__main__":
    DIST.mkdir(exist_ok=True)
    if "test" not in sys.argv:
        (DIST / "concepts.html").write_text(concepts_page())
        for m, f in PROTOS.items():
            (DIST / f).write_text(proto_page(m))
        for f in sorted(DIST.glob("*.html")):
            print(f.name, f.stat().st_size)
    if "test" in sys.argv:
        (DIST / "test.html").write_text(test_page())
        print("test", (DIST / "test.html").stat().st_size)
