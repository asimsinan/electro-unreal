# U51: the two screens of the van's cab (make_cab.py puts them on its dashboard): the instrument screen behind the
# steering wheel (the gear, the battery, the range, the ELECTRO mark; no speed: the HUD's gauge shows the live one) and
# the navigation screen in the middle (a map in the night style with the route to the next delivery, the van's arrow
# and the distance). Written as Import/cab/cluster.png and Import/cab/nav.png.
# Run: uv run --with pillow python Tools/make_cab_screens.py
import math
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "cab")
os.makedirs(OUT, exist_ok=True)
AV = "/System/Library/Fonts/Avenir Next.ttc"


def font(index, size):
    return ImageFont.truetype(AV, size, index=index)  # 2 Demi Bold, 5 Medium, 9 Heavy Italic


BG, DIM, TEXT, GREEN, BLUE = (6, 9, 14), (60, 70, 86), (220, 228, 238), (46, 204, 113), (60, 140, 255)


def bolt(d, x, y, s, fill):
    pts = [(0.58, 0), (0.12, 0.58), (0.44, 0.58), (0.34, 1), (0.86, 0.38), (0.52, 0.38)]
    d.polygon([(x + a * s, y + b * s) for a, b in pts], fill=fill)


# ---- the instrument screen (1200 x 400: 0.30 x 0.10 m)
img = Image.new("RGB", (1200, 400), BG)
d = ImageDraw.Draw(img)
# the power arc on the left: a thin ring, the part in use green
cx, cy, r = 230, 210, 150
d.arc([cx - r, cy - r, cx + r, cy + r], 135, 405, fill=DIM, width=10)
d.arc([cx - r, cy - r, cx + r, cy + r], 135, 175, fill=GREEN, width=10)
d.text((cx, cy - 10), "D", font=font(2, 120), fill=TEXT, anchor="mm")
d.text((cx, cy + 82), "kW", font=font(5, 34), fill=DIM, anchor="mm")
# the middle: the mark and the time of day's message
bolt(d, 520, 70, 70, BLUE)
d.text((610, 105), "ELECTRO", font=font(9, 64), fill=TEXT, anchor="lm")
d.text((600, 210), "Hazır", font=font(2, 54), fill=GREEN, anchor="mm")
d.text((600, 290), "Sonraki teslimat 350 m", font=font(5, 36), fill=DIM, anchor="mm")
# the battery on the right: a bar and the range
x0, y0 = 880, 150
d.rounded_rectangle([x0, y0, x0 + 240, y0 + 80], 14, outline=TEXT, width=5)
d.rectangle([x0 + 240, y0 + 26, x0 + 252, y0 + 54], fill=TEXT)
d.rounded_rectangle([x0 + 12, y0 + 12, x0 + 12 + int(216 * 0.86), y0 + 68], 8, fill=GREEN)
d.text((x0 + 120, y0 + 130), "%86 · 214 km", font=font(2, 40), fill=TEXT, anchor="mm")
img.save(os.path.join(OUT, "cluster.png"))

# ---- the navigation screen (1000 x 620: 0.26 x 0.16 m): streets in a grid bent a little, a park and the sea, the route
img = Image.new("RGB", (1000, 620), (16, 22, 32))
d = ImageDraw.Draw(img)
d.polygon([(0, 470), (260, 430), (520, 520), (720, 620), (0, 620)], fill=(14, 34, 58))  # the sea
d.polygon([(640, 60), (860, 40), (900, 200), (700, 230)], fill=(22, 52, 36))  # a park
for k in range(-2, 12):  # the streets
    a = 60 + k * 95
    d.line([(a, 0), (a + 140, 620)], fill=(44, 54, 70), width=14 if k % 3 else 22)
    d.line([(0, a), (1000, a - 120)], fill=(44, 54, 70), width=14 if k % 2 else 22)
route = [(300, 560), (330, 420), (500, 390), (560, 250), (760, 220)]
d.line(route, fill=BLUE, width=22, joint="curve")
d.ellipse([742, 202, 778, 238], fill=(255, 255, 255))
d.ellipse([750, 210, 770, 230], fill=(230, 60, 60))
ax, ay = route[0]  # the van: an arrow pointing along the route
d.polygon([(ax, ay - 34), (ax + 24, ay + 22), (ax, ay + 10), (ax - 24, ay + 22)], fill=(255, 255, 255))
d.rounded_rectangle([20, 20, 490, 120], 18, fill=(10, 14, 20))
d.line([(58, 98), (58, 58), (96, 58)], fill=TEXT, width=9, joint="curve")  # the turn: up, then right
d.polygon([(92, 42), (116, 58), (92, 74)], fill=TEXT)
d.text((136, 70), "350 m  ·  Teslimat 26", font=font(2, 44), fill=TEXT, anchor="lm")
d.rounded_rectangle([700, 520, 980, 600], 18, fill=(10, 14, 20))
d.text((840, 560), "10:04 varış", font=font(5, 38), fill=TEXT, anchor="mm")
img = img.filter(ImageFilter.GaussianBlur(0.6))
img.save(os.path.join(OUT, "nav.png"))
print("CAB_SCREENS", OUT)
