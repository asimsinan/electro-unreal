# U54.4: the shop signs' atlas, the real shops of the trial box: Import/istanbul/street.json "sign_names" (the city builder:
# OpenStreetMap's named shops, cafés, pharmacies, banks ..., ODbL; each on the sign over its own shop front). One cell
# per shop, 512 x 96 px (a board 3.6 x 0.68 m), 8 a row: the name in capitals (Turkish casing), bold, on a panel in its
# kind's usual colours; pharmacies with their red E. Plain lettering only: no logos, chains included by name alone.
# The one board mesh (make_street.py sign_board) picks its cell by the instance's custom value (make_kit_materials.py
# M_ShopSign; import_balconies.py sets it).
#   -> Import/street/signs.png, signs.json (the atlas' layout)
# Run: uv run --with pillow python Tools/make_signs.py
import json
import math
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "street")
CW0, CH0, MAXW, MAXH = 512, 96, 8192, 16384  # a cell at full size; the atlas at most 8192 x 16384 (U54.5: the whole
# city's shops, about 3,000: the cells shrink in steps until they all fit)
F = "/System/Library/Fonts/Supplemental/"
BOLD = F + "Arial Bold.ttf"
# kind: (panel, letters)
COLOURS = {
    "pharmacy": ((250, 250, 250), (204, 20, 30)), "bank": ((18, 40, 92), (255, 255, 255)), "bureau_de_change": ((18, 40, 92), (255, 215, 90)),
    "cafe": ((70, 44, 30), (250, 236, 214)), "ice_cream": ((250, 236, 214), (120, 40, 60)),
    "restaurant": ((128, 22, 26), (255, 246, 230)), "fast_food": ((214, 92, 18), (255, 255, 255)),
    "bar": ((14, 14, 16), (220, 180, 90)), "pub": ((14, 14, 16), (220, 180, 90)),
    "bakery": ((120, 40, 40), (255, 232, 190)), "confectionery": ((110, 20, 50), (255, 228, 200)), "pastry": ((110, 20, 50), (255, 228, 200)),
    "supermarket": ((24, 92, 170), (255, 255, 255)), "convenience": ((30, 120, 60), (255, 255, 255)), "greengrocer": ((60, 150, 50), (255, 250, 220)),
    "butcher": ((150, 20, 24), (255, 255, 255)), "clothes": ((20, 20, 22), (255, 255, 255)), "shoes": ((20, 20, 22), (255, 255, 255)),
    "mobile_phone": ((20, 60, 150), (255, 255, 255)), "electronics": ((20, 60, 150), (255, 255, 255)),
    "hairdresser": ((24, 24, 28), (236, 190, 200)), "beauty": ((24, 24, 28), (236, 190, 200)), "jewelry": ((14, 14, 14), (214, 178, 90)),
    "optician": ((250, 250, 250), (20, 70, 140)), "books": ((40, 70, 50), (250, 240, 220)), "stationery": ((40, 140, 70), (255, 255, 255)),
    "florist": ((250, 240, 245), (170, 30, 100)), "dentist": ((250, 250, 250), (30, 110, 160)), "clinic": ((250, 250, 250), (30, 110, 160)),
}
DEFAULT = ((52, 54, 60), (255, 255, 255))


def tr_upper(s):
    return s.replace("i", "İ").replace("ı", "I").upper()


def fit(draw, text, max_w, max_h):
    for size in range(84, 8, -2):
        f = ImageFont.truetype(BOLD, size)
        x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=f)
        if x1 - x0 <= max_w and y1 - y0 <= max_h:
            return f, x1 - x0, y1 - y0, y0
    return ImageFont.truetype(BOLD, 8), 0, 0, 0


names = json.load(open(os.path.join(HERE, "Import", "istanbul", "street.json"))).get("sign_names", [])
k = 1.0
while True:
    CW, CH = int(CW0 * k) // 4 * 4, int(CH0 * k) // 4 * 4
    W = min(MAXW, 1 << math.ceil(math.log2(CW * max(1, min(len(names), 16)))))
    COLS = W // CW
    rows = max(1, math.ceil(len(names) / COLS))
    if rows * CH <= MAXH:
        break
    k *= .9
H = 1 << max(9, math.ceil(math.log2(rows * CH)))
atlas = Image.new("RGB", (W, H), (52, 54, 60))
for i, (name, kind) in enumerate(names):
    panel, ink = COLOURS.get(kind, DEFAULT)
    cell = Image.new("RGB", (CW0, CH0), panel)
    d = ImageDraw.Draw(cell)
    d.rectangle([2, 2, CW0 - 3, CH0 - 3], outline=tuple(max(0, c - 45) for c in panel), width=4)
    left = 0
    if kind == "pharmacy":
        d.rectangle([10, 12, 82, 84], fill=(204, 20, 30))
        fe, we, he, ye = fit(d, "E", 60, 62)
        d.text((46 - we / 2, 48 - he / 2 - ye), "E", font=fe, fill=(255, 255, 255))
        left = 90
    text = tr_upper(name)
    f, w, h, y0 = fit(d, text, CW0 - 36 - left, CH0 - 26)
    d.text((left + (CW0 - left - w) / 2, (CH0 - h) / 2 - y0), text, font=f, fill=ink)
    if (CW, CH) != (CW0, CH0):
        cell = cell.resize((CW, CH), Image.LANCZOS)
    atlas.paste(cell, ((i % COLS) * CW, (i // COLS) * CH))
atlas.save(os.path.join(OUT, "signs.png"))
json.dump({"cols": COLS, "cell_w": CW, "cell_h": CH, "width": W, "height": H, "count": len(names)}, open(os.path.join(OUT, "signs.json"), "w"))
print("signs:", len(names), "atlas", W, "x", H, "cell", CW, "x", CH)
