"""Generates the pictures the concepts use: album covers, camera scenes, game art and wallpapers.
All original (made here from shapes and gradients), so they can ship with the app."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).parent / "art"
OUT.mkdir(exist_ok=True)


def lin(w, h, c1, c2, angle=0.0):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    a = np.deg2rad(angle)
    t = (x / w) * np.cos(a) + (y / h) * np.sin(a)
    t = (t - t.min()) / (t.max() - t.min())
    c1, c2 = np.array(c1, np.float32), np.array(c2, np.float32)
    img = c1[None, None, :] * (1 - t[..., None]) + c2[None, None, :] * t[..., None]
    return Image.fromarray(img.clip(0, 255).astype(np.uint8), "RGB")


def blobs(img, spots, blur):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for (x, y, r, col) in spots:
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    out = img.convert("RGBA")
    out.alpha_composite(layer)
    return out.convert("RGB")


def grain(img, amount=10):
    a = np.asarray(img).astype(np.int16)
    n = np.random.default_rng(3).normal(0, amount, a.shape[:2])[..., None]
    return Image.fromarray((a + n).clip(0, 255).astype(np.uint8))


def save(img, name, q=84):
    img.save(OUT / f"{name}.webp", "WEBP", quality=q, method=6)


S = 384
# --- album covers -------------------------------------------------------------------------------
c = lin(S, S, (255, 94, 58), (88, 28, 135), 60)
c = blobs(c, [(90, 300, 120, (255, 200, 80, 200)), (300, 80, 110, (40, 10, 90, 220))], 50)
d = ImageDraw.Draw(c)
for i in range(9):  # sun stripes
    y = 150 + i * 16
    d.rectangle([0, y, S, y + 5 + i], fill=(30, 8, 60))
d.ellipse([112, 40, 272, 200], fill=(255, 214, 120))
c = grain(c, 7)
d = ImageDraw.Draw(c)
for i in range(9):
    y = 150 + i * 17
    d.rectangle([60, y, 324, y + 3 + i // 2], fill=(40, 10, 70))
save(c, "cover1")

c = lin(S, S, (20, 184, 166), (12, 36, 97), 120)
c = blobs(c, [(280, 120, 140, (125, 211, 252, 170)), (80, 320, 120, (16, 185, 129, 160))], 60)
d = ImageDraw.Draw(c)
for r in range(40, 200, 18):
    d.ellipse([S / 2 - r, S / 2 - r, S / 2 + r, S / 2 + r], outline=(255, 255, 255, 90), width=2)
c = grain(c, 6)
save(c, "cover2")

c = lin(S, S, (236, 72, 153), (30, 27, 75), 100)
c = blobs(c, [(300, 300, 150, (99, 102, 241, 200)), (70, 60, 100, (251, 146, 60, 180))], 55)
d = ImageDraw.Draw(c)
d.polygon([(192, 70), (320, 300), (64, 300)], outline=(255, 255, 255), width=6)
d.polygon([(192, 130), (275, 280), (109, 280)], fill=(255, 255, 255))
c = grain(c, 8)
save(c, "cover3")

# --- camera scenes (for OBS scene keys) ----------------------------------------------------------
W, H = 480, 300
cam = lin(W, H, (64, 44, 38), (24, 20, 28), 90)
cam = blobs(cam, [(380, 70, 90, (255, 170, 90, 150)), (90, 60, 60, (120, 160, 255, 90))], 40)  # lamp + window
d = ImageDraw.Draw(cam)
d.rectangle([0, 240, W, H], fill=(36, 28, 26))  # desk
d.rectangle([40, 70, 140, 150], fill=(52, 40, 36))  # shelf
person = Image.new("RGBA", (W, H), (0, 0, 0, 0))
pd = ImageDraw.Draw(person)
pd.ellipse([196, 60, 286, 160], fill=(214, 160, 130))  # head
pd.ellipse([150, 160, 330, 340], fill=(32, 78, 120))  # shoulders
pd.rectangle([224, 150, 258, 175], fill=(200, 146, 118))  # neck
pd.pieslice([190, 48, 292, 140], 180, 360, fill=(46, 30, 24))  # hair
person = person.filter(ImageFilter.GaussianBlur(1.2))
cam = cam.convert("RGBA"); cam.alpha_composite(person); cam = grain(cam.convert("RGB"), 6)
save(cam, "scene-camera")

scr = lin(W, H, (24, 26, 34), (14, 15, 20), 90)
d = ImageDraw.Draw(scr)
d.rounded_rectangle([24, 22, 456, 278], 10, fill=(30, 33, 42))
d.rectangle([24, 22, 456, 46], fill=(40, 44, 56))
for i, (x, wdt, col) in enumerate([(60, 120, (125, 211, 252)), (80, 200, (196, 181, 253)), (80, 150, (134, 239, 172)), (100, 220, (253, 186, 116)),
                                    (100, 90, (125, 211, 252)), (80, 170, (226, 232, 240)), (60, 60, (196, 181, 253)), (80, 240, (134, 239, 172))]):
    d.rounded_rectangle([x, 66 + i * 24, x + wdt, 76 + i * 24], 4, fill=col)
d.rectangle([40, 66, 46, 250], fill=(52, 56, 70))
save(grain(scr, 4), "scene-screen")

brb = lin(W, H, (124, 58, 237), (236, 72, 153), 20)
brb = blobs(brb, [(100, 240, 140, (251, 191, 36, 150)), (400, 60, 120, (56, 189, 248, 140))], 60)
save(grain(brb, 7), "scene-brb")

# --- game art (Steam key) -----------------------------------------------------------------------
g = lin(W, H, (255, 158, 102), (76, 29, 149), 90)
d = ImageDraw.Draw(g)
d.ellipse([300, 70, 400, 170], fill=(255, 230, 170))
for k, (col, base) in enumerate([((120, 52, 110), 190), ((74, 30, 90), 220), ((36, 16, 52), 255)]):
    pts = [(0, H)] + [(x, base - 60 * abs(np.sin(x / (70 + 25 * k) + k))) for x in range(0, W + 20, 20)] + [(W, H)]
    d.polygon(pts, fill=col)
save(grain(g, 6), "game")

# --- wallpapers ------------------------------------------------------------------------------------
WW, WH = 1200, 560
wp = lin(WW, WH, (15, 23, 70), (88, 28, 135), 30)
wp = blobs(wp, [(200, 480, 330, (14, 165, 233, 200)), (950, 120, 300, (244, 114, 182, 190)), (700, 520, 260, (251, 146, 60, 170)),
               (420, 80, 220, (99, 102, 241, 200))], 120)
save(grain(wp, 4), "wall-spring", 80)

bl = lin(WW, WH, (16, 22, 38), (10, 12, 20), 90)
layer = Image.new("RGBA", (WW, WH), (0, 0, 0, 0))
ld = ImageDraw.Draw(layer)
for i, col in enumerate([(0, 120, 212, 170), (64, 196, 255, 150), (120, 90, 255, 140), (0, 90, 200, 160)]):
    ld.ellipse([700 + i * 40 - 420, 300 - 380 + i * 60, 700 + i * 40 + 420, 300 + 380 + i * 60], fill=col)
layer = layer.filter(ImageFilter.GaussianBlur(110))
bl = bl.convert("RGBA"); bl.alpha_composite(layer)
save(grain(bl.convert("RGB"), 3), "wall-bloom", 80)

print(sorted(p.name for p in OUT.iterdir()))

# --- more wallpapers (Springboard picker) ------------------------------------------------------------
def wall(name, base1, base2, spots, blur=120, angle=30):
    w = lin(WW, WH, base1, base2, angle)
    w = blobs(w, spots, blur)
    save(grain(w, 4), name, 80)


wall("wall-sunset", (255, 138, 76), (120, 40, 140), [(250, 120, 300, (255, 210, 120, 200)), (1000, 450, 320, (236, 72, 153, 190)), (650, 300, 220, (255, 120, 80, 150))])
wall("wall-ocean", (8, 90, 120), (10, 30, 80), [(200, 100, 300, (45, 212, 191, 190)), (1000, 480, 330, (59, 130, 246, 190)), (700, 80, 200, (125, 211, 252, 140))])
wall("wall-graphite", (28, 28, 34), (12, 12, 16), [(250, 450, 330, (80, 70, 140, 150)), (1000, 100, 280, (40, 90, 110, 140))], 140)
wall("wall-mint", (220, 250, 238), (190, 225, 255), [(250, 120, 300, (167, 243, 208, 220)), (1000, 450, 320, (196, 181, 253, 200)), (650, 500, 220, (253, 230, 138, 170))], 130)
wall("wall-nebula", (20, 10, 40), (5, 5, 15), [(300, 380, 300, (147, 51, 234, 190)), (950, 150, 280, (219, 39, 119, 170)), (650, 280, 150, (56, 189, 248, 130))], 130)
print("walls done")
