# U50.2: the foliage and water textures, drawn here (no download): a plane tree's leaf cluster, a stone pine's needle
# tufts, a cypress's scale-leaf sprays (colour with alpha: the cards are masked), and a tileable wave normal map for the
# sea. The bark is ambientCG's (CC0), copied from the city builder's cache. Writes Import/foliage/tex/.
# Run: uv run --with pillow --with numpy python Tools/make_foliage_tex.py
import math
import shutil
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "Import" / "foliage" / "tex"
OUT.mkdir(parents=True, exist_ok=True)
ACG = Path(__file__).resolve().parents[1] / "Import" / "in" / "acg"  # Tools/fetch_city_inputs.py fills it
S = 1024
rng = np.random.default_rng(7)


def green(base, spread=18):
    return tuple(int(np.clip(c + rng.normal(0, spread), 0, 255)) for c in base) + (255,)


def plane_leaf(d, cx, cy, r, ang, col):
    """A plane-tree leaf: five pointed lobes, a stalk and veins."""
    pts = []
    for k in range(60):
        t = 2 * math.pi * k / 60
        lobe = 0.62 + 0.38 * abs(math.cos(2.5 * (t - math.pi / 2))) ** 0.6  # five lobes
        rr = r * lobe * (0.82 if math.sin(t) > 0.75 else 1.0)
        pts.append((cx + rr * math.cos(t + ang), cy + rr * math.sin(t + ang)))
    d.polygon(pts, fill=col)
    dark = tuple(int(c * .72) for c in col[:3]) + (255,)
    for k in (-2, -1, 0, 1, 2):  # veins from the base
        t = ang + math.pi / 2 + k * 0.55
        d.line([(cx, cy), (cx - r * .85 * math.cos(t), cy - r * .85 * math.sin(t))], fill=dark, width=max(1, int(r / 14)))


def broad():
    img = Image.new("RGBA", (S, S), (60, 90, 40, 0))
    d = ImageDraw.Draw(img)
    for _ in range(170):  # leaves over a twig cluster, darker ones first (behind)
        cx, cy = rng.uniform(.12, .88) * S, rng.uniform(.1, .9) * S
        if (cx / S - .5) ** 2 + (cy / S - .5) ** 2 > .17:
            continue
        r = rng.uniform(.045, .075) * S
        shade = rng.uniform(.86, 1.06)
        plane_leaf(d, cx, cy, r, rng.uniform(0, 2 * math.pi), green((int(74 * shade), int(104 * shade), int(42 * shade)), 7))
    d.line([(S * .5, S * .98), (S * .5, S * .55)], fill=(92, 74, 56, 255), width=7)  # the twig
    img.save(OUT / "leaf_broad_color.png")


def needles(path, base, spread, length, n_tufts, width):
    img = Image.new("RGBA", (S, S), base + (0,))
    d = ImageDraw.Draw(img)
    for _ in range(n_tufts):  # tufts of needles radiating from a point
        cx, cy = rng.uniform(.15, .85) * S, rng.uniform(.15, .85) * S
        if (cx / S - .5) ** 2 + (cy / S - .5) ** 2 > .15:
            continue
        for _ in range(55):
            a = rng.uniform(0, 2 * math.pi)
            ln = length * S * rng.uniform(.6, 1.0)
            col = green(base, spread)
            d.line([(cx, cy), (cx + ln * math.cos(a), cy + ln * math.sin(a))], fill=col, width=width)
    img.save(path)


def cypress():
    img = Image.new("RGBA", (S, S), (40, 62, 36, 0))
    d = ImageDraw.Draw(img)
    for _ in range(3200):  # flat sprays of tiny overlapping scales
        cx, cy = rng.uniform(.08, .92) * S, rng.uniform(.05, .95) * S
        if abs(cx / S - .5) > .42 - .25 * abs(cy / S - .5):
            continue
        r = rng.uniform(7, 15)
        d.ellipse([cx - r, cy - r * 1.8, cx + r, cy + r * 1.8], fill=green((40, 64, 34), 8))
    img = img.filter(ImageFilter.GaussianBlur(.6))
    img.save(OUT / "leaf_cypress_color.png")


def water_normal():
    """Tileable: a sum of sine waves with whole numbers of periods across the tile, as heights; normal = gradient."""
    x = np.linspace(0, 2 * np.pi, S, endpoint=False)
    X, Y = np.meshgrid(x, x)
    h = np.zeros((S, S))
    for _ in range(48):
        kx, ky = rng.integers(-14, 15), rng.integers(-14, 15)
        if kx == 0 and ky == 0:
            continue
        amp = 1.0 / (kx * kx + ky * ky) ** .75
        h += amp * np.sin(kx * X + ky * Y + rng.uniform(0, 2 * np.pi))
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * S / 40
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * S / 40
    n = np.stack([-gx, gy, np.ones_like(h)], -1)  # DirectX: green down
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    Image.fromarray(((n * .5 + .5) * 255).astype(np.uint8)).save(OUT / "water_normal.png")


broad()
needles(OUT / "leaf_pine_color.png", (52, 84, 40), 14, .11, 120, 2)
cypress()
water_normal()
for name, asset in (("bark_plane", "Bark012"), ("bark_pine", "Bark007")):
    with zipfile.ZipFile(ACG / f"{asset}_1K-JPG.zip") as z:
        for kind, suffix in (("color", "_Color.jpg"), ("normal", "_NormalDX.jpg"), ("rough", "_Roughness.jpg")):
            src = next(n for n in z.namelist() if n.endswith(suffix))
            (OUT / f"{name}_{kind}.jpg").write_bytes(z.read(src))
print(sorted(p.name for p in OUT.iterdir()))
