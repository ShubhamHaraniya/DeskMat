"""Builds the iPhone-style prototype of the whole DeskMat phone app: dist/prototype-ios.html."""
import base64
import json
from pathlib import Path

HERE = Path(__file__).parent
ART = Path("/home/claude/design2/art")
FONT = Path("/tmp/fonts2/inter-latin-wght-normal.woff2")


def b64(p):
    return base64.b64encode(Path(p).read_bytes()).decode()


def main():
    img = {p.stem: f"data:image/webp;base64,{b64(p)}" for p in sorted(ART.glob("*.webp"))
           if p.stem.startswith(("wall-", "cover"))}
    css = (f"@font-face{{font-family:'Inter Variable';font-weight:100 900;font-display:swap;"
           f"src:url(data:font/woff2;base64,{b64(FONT)}) format('woff2')}}\n" + (HERE / "ios.css").read_text())
    js = (f"const ICONS={(HERE / 'icons.json').read_text()};\nconst IMG={json.dumps(img)};\n" + (HERE / "ios.js").read_text())
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#000"><title>DeskMat: iPhone-style prototype</title>
<style>{css}</style></head><body><script>{js}</script></body></html>"""
    out = HERE / "dist" / "prototype-ios.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html)
    print(out, out.stat().st_size)


if __name__ == "__main__":
    main()
