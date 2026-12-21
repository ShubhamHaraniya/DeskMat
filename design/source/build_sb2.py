"""Builds the Springboard v2 prototype: dist/prototype-springboard-v2.html."""
import assets
import build2
import c_spring2

build2.ROOTS["spring"] = ("sp-phone", "sp-win", "sb2", "sb2w")
build2.ROOT_OF["c_spring2"] = "spring"

SHELL = r"""
.pbar .hint { color: #77777f; font-size: 13.5px; }
@media (max-width: 900px) { .pbar .hint { display: none; } }
"""


def page():
    css = assets.fonts_css() + assets.assets_css() + build2.BASE + build2.scope(c_spring2.CSS, "spring") + build2.PAGE_CSS + SHELL
    js = c_spring2.data_js() + (build2.HERE / "ui.js").read_text() + (build2.HERE / "spring2.js").read_text() + """
document.querySelector('.pseg').addEventListener('click', (e) => {
  const b = e.target.closest('button'); if (!b) return;
  document.querySelectorAll('.pseg button').forEach((x) => x.classList.toggle('cur', x === b));
  document.querySelectorAll('.pstage .view').forEach((v) => { v.classList.toggle('show', v.classList.contains(b.dataset.v)); });
  document.querySelectorAll('.pstage .view.show .fit').forEach((f) => window.DMfit(f));
  document.querySelector('.pbar .hint').textContent = b.dataset.v === 'ph' ? 'Hold any icon, or tap the pencil, to edit' : 'Changes here show up on the phone right away';
});"""
    body = f"""<div class="pbar"><b>DeskMat</b><span class="sub">Springboard</span>
  <div class="pseg"><button class="cur" data-v="ph">Phone</button><button data-v="win">Windows</button></div><span class="hint">Hold any icon, or tap the pencil, to edit</span><span class="sp"></span>
  <a class="all" href="concepts.html">All five</a></div>
<div class="pstage"><div class="view ph show"><div class="fit" data-fill data-w="880" data-h="410" data-max="1.6">{c_spring2.phone()}</div></div>
  <div class="view win"><div class="fit" data-fill data-w="1280" data-h="800" data-max="1.2">{c_spring2.windows()}</div></div></div>"""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>DeskMat: Springboard</title><style>{css}</style></head>
<body>{body}<script>{js}</script></body></html>"""


if __name__ == "__main__":
    out = build2.DIST / "prototype-springboard-v2.html"
    out.write_text(page())
    print(out.name, out.stat().st_size)
