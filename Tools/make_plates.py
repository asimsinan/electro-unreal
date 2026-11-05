# U53.8: Turkish number plates for the City Sample cars (their own plates are Californian: "6GR037", "Unreal").
# The pack's plate holder is 2:1 (a US plate, 30 x 15 cm): Turkey's 150 x 300 mm plate for imported cars whose holder
# does not take the long 520 x 110 mm one fits it. White, a black rim, the blue TR band on the left (4 cm), two lines:
# the province code and the letters over the digits. The series as the regulation has them (99 X 9999, 99 XX 999,
# 99 XXX 99 ...; no Ç Ğ İ Ö Ş Ü, nor Q W X), Istanbul's 34 on most, the rest from the cities that drive there most;
# Istanbul's taxis 34 TAA 99 ... 34 TKZ 99 (the last row).
# An atlas of 8 x 8 plates, each 512 x 256 px (the top half of a pack tile, where its plate face is), and its normal map
# (raised letters and rim); M_PlateTR picks a cell per car (make_kit_materials.py; PerInstanceRandom).
#   -> Import/street/plates_tr.png, plates_tr_n.png
# Run: uv run --with pillow --with numpy python Tools/make_plates.py
import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "street")
CW, CH, COLS, ROWS = 512, 256, 8, 8
FONT = "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf"
LETTERS = "ABCDEFGHIJKLMNOPRSTUVYZ"  # the Turkish alphabet less Ç Ğ İ Ö Ş Ü, and Latin less Q W X
CODES = ["34"] * 40 + ["06", "35", "16", "41", "59", "54", "10", "07", "01", "42", "61", "55", "27", "77"]
rnd = random.Random(53_8)


def private():
    code = rnd.choice(CODES)
    n = rnd.choice((1, 2, 2, 3, 3, 3))
    letters = "".join(rnd.choice(LETTERS) for _ in range(n))
    digits = {1: 4, 2: rnd.choice((3, 4)), 3: rnd.choice((2, 3))}[n]
    lo = 10 ** (digits - 1) if digits > 2 else 10
    return code, letters, str(rnd.randrange(lo, 10 ** digits))


def taxi():
    return "34", "T" + rnd.choice("ABCDEFGHIJK") + rnd.choice(LETTERS), "%02d" % rnd.randrange(10, 100)


def fit(d, text, max_w, max_h):
    for size in range(200, 10, -2):
        f = ImageFont.truetype(FONT, size)
        x0, y0, x1, y1 = d.textbbox((0, 0), text, font=f)
        if x1 - x0 <= max_w and y1 - y0 <= max_h:
            return f, x1 - x0, y1 - y0, x0, y0
    raise ValueError(text)


def plate(code, letters, digits):
    """colour cell and height cell (0..1) of one plate"""
    col = Image.new("RGB", (CW, CH), (238, 238, 232))
    hgt = Image.new("L", (CW, CH), 0)
    dc, dh = ImageDraw.Draw(col), ImageDraw.Draw(hgt)
    m = 6  # the pressed rim
    dc.rounded_rectangle([m, m, CW - 1 - m, CH - 1 - m], radius=14, outline=(18, 18, 18), width=7)
    dh.rounded_rectangle([m, m, CW - 1 - m, CH - 1 - m], radius=14, outline=255, width=7)
    band = round(CW * 4 / 30)  # the 4 cm blue band
    dc.rounded_rectangle([m + 7, m + 7, m + 7 + band, CH - 1 - m - 7], radius=6, fill=(0, 51, 153))
    f, w, h, x0, y0 = fit(dc, "TR", band - 18, 60)
    dc.text((m + 7 + (band - w) / 2 - x0, CH - m - 22 - h - y0), "TR", font=f, fill=(255, 255, 255))
    left, right = m + 7 + band + 10, CW - m - 16
    for text, top, bot in ((f"{code} {letters}", m + 16, CH / 2 - 4), (digits, CH / 2 + 4, CH - m - 16)):
        f, w, h, x0, y0 = fit(dc, text, right - left, bot - top)
        xy = (left + (right - left - w) / 2 - x0, top + (bot - top - h) / 2 - y0)
        dc.text(xy, text, font=f, fill=(14, 14, 14))
        dh.text(xy, text, font=f, fill=255)
    # a little wear: grime towards the edges
    a = np.asarray(col, dtype=np.float32)
    yy, xx = np.mgrid[0:CH, 0:CW]
    edge = np.minimum.reduce([xx, yy, CW - 1 - xx, CH - 1 - yy]).astype(np.float32)
    dirt = np.clip(1 - edge / 40, 0, 1)[..., None] * .18
    noise = np.asarray(Image.effect_noise((CW, CH), 18).filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32)[..., None] / 255
    a = a * (1 - dirt) * (.94 + .06 * noise)
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), hgt.filter(ImageFilter.GaussianBlur(1.6))


cells = [private() for _ in range(COLS * (ROWS - 1))] + [taxi() for _ in range(COLS)]
C = Image.new("RGB", (CW * COLS, CH * ROWS))
Hm = Image.new("L", (CW * COLS, CH * ROWS))
for i, p in enumerate(cells):
    c, h = plate(*p)
    C.paste(c, ((i % COLS) * CW, (i // COLS) * CH))
    Hm.paste(h, ((i % COLS) * CW, (i // COLS) * CH))
C.save(os.path.join(OUT, "plates_tr.png"))
# the normal map from the height (DirectX: green down), 1.2 mm of relief
hgt = np.asarray(Hm, dtype=np.float32) / 255 * 3.0
gx = np.gradient(hgt, axis=1)
gy = np.gradient(hgt, axis=0)
n = np.dstack([-gx, gy, np.ones_like(hgt)])
n /= np.linalg.norm(n, axis=2, keepdims=True)
Image.fromarray(((n * .5 + .5) * 255).astype(np.uint8)).save(os.path.join(OUT, "plates_tr_n.png"))
print("plates:", len(cells), "e.g.", [" ".join(p) for p in cells[:4]], "taxi", " ".join(cells[-1]))
