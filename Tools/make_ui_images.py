# U51: the HUD's pictures (import_ui_images.py takes them into /Game/UI): the maps' icons, 128 px on a transparent
# ground: the charger (a green disc, a white bolt), the delivery point waiting (a blue pin with a parcel), being served
# (orange) and delivered (green with a tick), the depot (a navy rounded square with a warehouse), the van (a white
# top-down silhouette, the HUD tints it in the vehicle's colour); and the day's end title, "GÖREV TAMAMLANDI" in a heavy
# italic in gold over a dark outline, as a driving game's "mission passed" (as wide as the text).
# Run: uv run --with pillow python Tools/make_ui_images.py
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "ui")
os.makedirs(OUT, exist_ok=True)
S = 128
WHITE, NAVY = (255, 255, 255, 255), (24, 34, 72, 255)


def canvas():
    return Image.new("RGBA", (S * 4, S * 4), (0, 0, 0, 0))  # drawn at 4x, made small: smooth edges


def done(img, name):
    img.resize((S, S), Image.LANCZOS).save(os.path.join(OUT, f"icon_{name}.png"))


def bolt(d, cx, cy, h, fill):
    pts = [(0.58, 0), (0.12, 0.58), (0.44, 0.58), (0.34, 1), (0.86, 0.38), (0.52, 0.38)]
    d.polygon([(cx + (a - .49) * h, cy + (b - .5) * h) for a, b in pts], fill=fill)


def shadowed(img):  # a soft dark shadow under the icon: it reads on any map
    a = img.getchannel("A").filter(ImageFilter.GaussianBlur(10))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sh.putalpha(a.point(lambda v: v * 0.55))
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.alpha_composite(sh, (0, 8))
    out.alpha_composite(img)
    return out


# the charger
img = canvas()
d = ImageDraw.Draw(img)
d.ellipse([40, 40, 472, 472], fill=WHITE)
d.ellipse([64, 64, 448, 448], fill=(30, 170, 90, 255))
bolt(d, 256, 256, 270, WHITE)
done(shadowed(img), "charger")

# the delivery points: a pin, a parcel in it (or a tick, delivered)
for name, col, tick in (("customer", (50, 120, 230, 255), False), ("serving", (240, 130, 30, 255), False), ("delivered", (40, 160, 80, 255), True)):
    img = canvas()
    d = ImageDraw.Draw(img)
    d.ellipse([86, 36, 426, 376], fill=WHITE)
    d.polygon([(150, 300), (362, 300), (256, 486)], fill=WHITE)
    d.ellipse([108, 58, 404, 354], fill=col)
    d.polygon([(176, 300), (336, 300), (256, 446)], fill=col)
    if tick:
        d.line([(176, 210), (236, 268), (340, 150)], fill=WHITE, width=40, joint="curve")
    else:  # a parcel: a box with its tape
        d.rectangle([170, 140, 342, 290], fill=WHITE)
        d.rectangle([170, 140, 342, 176], fill=(225, 225, 225, 255))
        d.rectangle([240, 140, 272, 290], fill=col)
    done(shadowed(img), name)

# the depot: a navy rounded square, a warehouse in white (a roof, a wide door with its slats)
img = canvas()
d = ImageDraw.Draw(img)
d.rounded_rectangle([40, 40, 472, 472], 80, fill=WHITE)
d.rounded_rectangle([62, 62, 450, 450], 66, fill=NAVY)
d.polygon([(110, 230), (256, 130), (402, 230), (402, 390), (110, 390)], fill=WHITE)
d.rectangle([168, 260, 344, 390], fill=NAVY)
for y in range(280, 390, 30):
    d.rectangle([180, y, 332, y + 14], fill=WHITE)
done(shadowed(img), "depot")

# the van from above: white, its cab (the dome) darker grey, pointing up (the HUD turns and tints it)
img = canvas()
d = ImageDraw.Draw(img)
d.rounded_rectangle([156, 40, 356, 472], 60, fill=(20, 20, 24, 255))
d.rounded_rectangle([170, 54, 342, 458], 50, fill=WHITE)
d.rounded_rectangle([186, 70, 326, 180], 40, fill=(190, 190, 195, 255))
d.rectangle([186, 200, 326, 440], outline=(215, 215, 220, 255), width=8)
done(img, "van")

# the title: heavy italic, gold, a dark outline and a soft shadow; 1600 x 240
AV = "/System/Library/Fonts/Avenir Next.ttc"
f = ImageFont.truetype(AV, 170, index=9)  # Heavy Italic
text = "GÖREV TAMAMLANDI"
L, T, R, B = ImageDraw.Draw(Image.new("RGBA", (8, 8))).textbbox((0, 0), text, font=f, stroke_width=10)
W, H = R - L + 80, 260  # (the text's own width and a margin for the shadow)
img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.text((W / 2, H / 2 + 6), text, font=f, fill=(0, 0, 0, 255), anchor="mm", stroke_width=10, stroke_fill=(0, 0, 0, 255))
img = img.filter(ImageFilter.GaussianBlur(6))
d = ImageDraw.Draw(img)
d.text((W / 2, H / 2), text, font=f, fill=(234, 186, 58, 255), anchor="mm", stroke_width=5, stroke_fill=(30, 22, 6, 255))
img.save(os.path.join(OUT, "mission_passed.png"))
print("UI_IMAGES", sorted(os.listdir(OUT)))

# the 3D pins' faces (make_pin.py's head, both sides): a full disc in the kind's colour, a white rim, its sign in white;
# 256 px: charger (bolt), customer (parcel), serving (parcel), delivered (tick), depot (warehouse)
for name, col in (("charger", (30, 170, 90, 255)), ("customer", (50, 120, 230, 255)), ("serving", (240, 130, 30, 255)),
                  ("delivered", (40, 160, 80, 255)), ("depot", NAVY)):
    img = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([0, 0, 1023, 1023], fill=WHITE)
    d.ellipse([60, 60, 963, 963], fill=col)
    if name == "charger":
        bolt(d, 512, 512, 620, WHITE)
    elif name == "delivered":
        d.line([(300, 530), (450, 680), (730, 380)], fill=WHITE, width=95, joint="curve")
    elif name == "depot":
        d.polygon([(250, 470), (512, 270), (774, 470), (774, 760), (250, 760)], fill=WHITE)
        d.rectangle([355, 520, 669, 760], fill=col)
        for y in range(555, 760, 55):
            d.rectangle([380, y, 644, y + 26], fill=WHITE)
    else:
        d.rectangle([330, 330, 694, 694], fill=WHITE)
        d.rectangle([330, 330, 694, 410], fill=(225, 225, 225, 255))
        d.rectangle([475, 330, 549, 694], fill=col)
    img.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, f"face_{name}.png"))
print("PIN_FACES", sorted(f for f in os.listdir(OUT) if f.startswith("face_")))
