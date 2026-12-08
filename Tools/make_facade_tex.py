# U50.2b: Istanbul's façades for the desktop world, drawn with depth. Per style four 1024 px maps of one bay (upper floors:
# 3 m wide, one 3 m storey; shops and ground floors: 4 m wide, 3.6 m):
#   <style>_color   colour (sRGB)
#   <style>_normal  normal, DirectX (from the height below and, on the wall, the plaster photograph's)
#   <style>_rough   roughness (glass .05, frames .4, plaster .9)
#   <style>_mask    R height (1 = the wall's face, lower = set back: window reveals, glass), G where the building's own
#                   plaster colour (the vertex tint) applies
# The Unreal material offsets the texture by the height (parallax), so windows sit in the wall and the glass reflects.
# Styles: a apartment (roller-shutter box, white uPVC), b Levantine Beyoğlu (arched, stone surround, cornice, wooden
# shutters), c balcony door, d paired narrow windows, e modern ribbon window, f Ottoman timber house (painted boards);
# shops a-d (a plain fascia for the sign boards, glass front, roller-shutter box); ground a (entrance door), b (barred window). And from
# ambientCG photographs (CC0): tower (glass curtain wall), office (brick and concrete grid). The walls' plaster: Quixel
# Megascans scans (Fab): stucco (b), worn paint (c), fresh plaster (d), flaked paint (the ground floors); the others
# ambientCG's plaster, e concrete.
# Run: uv run --with pillow --with numpy python Tools/make_facade_tex.py [shop_x]
import io
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parents[1] / "Import" / "facades"
OUT.mkdir(parents=True, exist_ok=True)
ACG = Path(__file__).resolve().parents[1] / "Import" / "in" / "acg"  # Tools/fetch_city_inputs.py fills it
MS = Path("/Users/Shared/UnrealEngine/Launcher/VaultCache/FabLibrary")
S = 1024
rng = np.random.default_rng(5)
FONT = "/System/Library/Fonts/Helvetica.ttc"


def acg(asset, kind, size=S):
    """An ambientCG photograph's map (Color, NormalDX, Roughness), or with "MS:<Name>" a Quixel Megascans scan's from
    the user's Fab library (prep_megascans.py's FAB; its normal is OpenGL's: green turned for DirectX)."""
    if asset.startswith("MS:"):
        ms = {"Color": "BaseColor", "NormalDX": "Normal", "Roughness": "Roughness"}[kind]
        path = sorted(MS.glob(f"{asset[3:]}-*/texture-set/high/*/*_4K_{ms}.jpg"))[0]
        a = np.asarray(Image.open(path).convert("RGB").resize((size, size), Image.LANCZOS), dtype=np.float64) / 255
        if kind == "NormalDX":
            a[..., 1] = 1 - a[..., 1]
        return a
    with zipfile.ZipFile(ACG / f"{asset}_1K-JPG.zip") as z:
        name = next(n for n in z.namelist() if n.endswith(f"_{kind}.jpg"))
        img = Image.open(io.BytesIO(z.read(name))).convert("RGB")
    return np.asarray(img.resize((size, size), Image.LANCZOS), dtype=np.float64) / 255


class Bay:
    def __init__(self, wall="Plaster003"):
        c = acg(wall, "Color")
        lum = c.mean(axis=2, keepdims=True)
        self.col = np.clip(lum / lum.mean() * .9, 0, 1).repeat(3, axis=2)  # neutral, light: the vertex tint colours it
        self.wall_n = acg(wall, "NormalDX")
        self.wall_r = acg(wall, "Roughness")[..., 0]
        self.h = np.ones((S, S))
        self.r = self.wall_r * .3 + .65
        self.tint = np.ones((S, S))
        self.yy, self.xx = np.mgrid[0:S, 0:S]

    def put(self, mask, col=None, h=None, r=None, tint=None):
        if col is not None:
            self.col[mask] = col
        if h is not None:
            self.h[mask] = h
        if r is not None:
            self.r[mask] = r
        if tint is not None:
            self.tint[mask] = tint

    def rect(self, x0, y0, x1, y1):
        return (self.xx >= x0) & (self.xx < x1) & (self.yy >= y0) & (self.yy < y1)

    def arch(self, x0, y0, x1, y1):  # a rectangle with a semicircular top
        cx, r = (x0 + x1) / 2, (x1 - x0) / 2
        return self.rect(x0, y0 + r, x1, y1) | (((self.xx - cx) ** 2 + (self.yy - (y0 + r)) ** 2 <= r * r) & (self.yy < y0 + r))

    def window(self, x0, y0, x1, y1, frame=(.93, .93, .91), f=26, arched=False, mullions=1, curtain=None, transom=False):
        shape = self.arch if arched else self.rect
        self.put(shape(x0, y0, x1, y1), col=frame, h=.62, r=.4, tint=0)  # the frame, set back in the opening
        inner = shape(x0 + f, y0 + f, x1 - f, y1 - f)
        glass = np.array([.045, .06, .075])
        self.put(inner, col=glass, h=.5, r=.05, tint=0)
        if curtain is not None:  # light curtains behind the glass at the sides
            cw = int((x1 - x0) * rng.uniform(.12, .22))
            for cx0, cx1 in ((x0 + f, x0 + f + cw), (x1 - f - cw, x1 - f)):
                self.put(inner & self.rect(cx0, y0, cx1, y1), col=np.array(curtain) * .55, r=.07)
        for k in range(1, mullions + 1):
            mx = x0 + (x1 - x0) * k / (mullions + 1)
            self.put(inner & self.rect(mx - f * .4, y0, mx + f * .4, y1), col=frame, h=.62, r=.4)
        if transom:
            ty = y0 + (y1 - y0) * .28
            self.put(inner & self.rect(x0, ty - f * .4, x1, ty + f * .4), col=frame, h=.62, r=.4)

    def sill(self, x0, x1, y, col=(.82, .8, .76)):
        self.put(self.rect(x0 - 22, y, x1 + 22, y + 22), col=col, h=1.0, r=.75, tint=0)
        self.put(self.rect(x0 - 22, y + 22, x1 + 22, y + 26), col=np.array(col) * .7, h=.97, tint=0)

    def shutter_box(self, x0, x1, y):  # the uPVC roller-shutter box over the window
        self.put(self.rect(x0 - 10, y - 74, x1 + 10, y - 2), col=(.9, .9, .88), h=.98, r=.5, tint=0)
        self.put(self.rect(x0 - 10, y - 8, x1 + 10, y - 2), col=(.7, .7, .68), h=.96, tint=0)

    def band(self, y0, y1, h=1.0, col=None):  # a floor band or cornice across the bay
        m = self.rect(0, y0, S, y1)
        self.put(m, h=h)
        if col is not None:
            self.put(m, col=col, tint=0)

    def write(self, name):
        hb = np.asarray(Image.fromarray((self.h * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.6)), dtype=np.float64) / 255
        k = 1024 / 300 * 15 / 100 * 6  # slope scale: 1 height unit is about 15 cm, a pixel 3 mm (exaggerated a little)
        gx = (np.roll(hb, -1, 1) - np.roll(hb, 1, 1)) / 2 * k * 40
        gy = (np.roll(hb, -1, 0) - np.roll(hb, 1, 0)) / 2 * k * 40
        n = np.stack([-gx, gy, np.ones_like(hb)], -1)  # DirectX: y down
        wall = (self.tint > .5)[..., None]
        wn = self.wall_n * 2 - 1
        n = np.where(wall, n + np.concatenate([wn[..., :2], np.zeros_like(wn[..., :1])], -1) * .8, n)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        Image.fromarray((np.clip(self.col, 0, 1) * 255).astype(np.uint8)).save(OUT / f"{name}_color.png")
        Image.fromarray(((n * .5 + .5) * 255).astype(np.uint8)).save(OUT / f"{name}_normal.png")
        Image.fromarray((np.clip(self.r, 0, 1) * 255).astype(np.uint8)).save(OUT / f"{name}_rough.png")
        mask = np.stack([hb, self.tint, np.zeros_like(hb)], -1)
        Image.fromarray((mask * 255).astype(np.uint8)).save(OUT / f"{name}_mask.png")


CURTAINS = [(.86, .82, .72), (.8, .78, .74), (.88, .86, .8), (.72, .66, .58)]


def facade_a():  # the post-war apartment: shutter box, white uPVC, stone sill, floor slab band
    b = Bay()
    b.band(980, 1024, 1.0, (.86, .85, .82))
    b.window(300, 250, 724, 760, mullions=1, curtain=CURTAINS[0])
    b.shutter_box(300, 724, 250)
    b.sill(300, 724, 760)
    b.write("facade_a")


def facade_b():  # Levantine Beyoğlu: tall arched window, stone surround, cornice, green wooden shutters folded back
    b = Bay("MS:Stucco_Wall")
    b.band(0, 60, 1.0, (.83, .8, .74))
    b.band(60, 74, .94, (.7, .67, .62))
    b.put(b.arch(330, 150, 694, 840), col=(.8, .77, .71), h=1.0, r=.8, tint=0)  # stone surround
    b.window(360, 180, 664, 820, frame=(.42, .3, .22), f=22, arched=True, mullions=1, curtain=CURTAINS[3], transom=True)
    for x0, x1 in ((236, 326), (698, 788)):  # shutters: slats
        b.put(b.rect(x0, 300, x1, 820), col=(.2, .33, .24), h=.97, r=.6, tint=0)
        for y in range(300, 820, 22):
            b.put(b.rect(x0 + 8, y, x1 - 8, y + 6), col=(.14, .24, .17), h=.93)
    b.sill(330, 694, 840, (.78, .75, .69))
    b.band(960, 1024, .99, (.8, .77, .71))
    b.write("facade_b")


def facade_c():  # a French balcony door with a railing drawn, and a shutter box
    b = Bay("MS:Worn_Painted_Wall")
    b.band(980, 1024, 1.0, (.84, .83, .8))
    b.window(330, 180, 694, 975, mullions=1, curtain=CURTAINS[1], transom=True)
    b.shutter_box(330, 694, 180)
    for x in range(330, 694, 26):  # the railing in front, dark iron
        b.put(b.rect(x, 640, x + 8, 975), col=(.12, .12, .13), h=1.0, r=.5, tint=0)
    b.put(b.rect(310, 630, 714, 646), col=(.12, .12, .13), h=1.0, r=.5, tint=0)
    b.write("facade_c")


def facade_d():  # two narrow windows
    b = Bay("MS:Fresh_Wall_Plaster")
    b.band(978, 1024, 1.0, (.86, .85, .82))
    for x0 in (170, 590):
        b.window(x0, 260, x0 + 264, 760, mullions=0, curtain=CURTAINS[2])
        b.shutter_box(x0, x0 + 264, 260)
        b.sill(x0, x0 + 264, 760)
    b.write("facade_d")


def facade_e():  # modern: a ribbon window with dark aluminium frames, a concrete band
    b = Bay("Concrete034")
    b.band(0, 220, 1.0)
    b.window(-40, 240, 1064, 800, frame=(.18, .19, .2), f=18, mullions=2, curtain=CURTAINS[1])
    b.band(800, 1024, 1.0)
    b.band(800, 820, .98, (.5, .5, .5))
    b.write("facade_e")


def facade_f():  # the Ottoman timber house: painted boards, a wooden-framed window, shutters
    b = Bay()
    b.col[:] = b.col.mean()  # painted boards: smooth, the vertex tint gives the paint
    for y in range(0, S, 64):  # boards: a shadow line at each lap
        b.put(b.rect(0, y, S, y + 7), col=(.62, .62, .62), h=.9)
    b.put(b.rect(320, 230, 704, 790), col=(.88, .86, .8), h=1.0, r=.7, tint=0)  # the window's board surround
    b.window(350, 260, 674, 760, frame=(.86, .84, .78), f=24, mullions=1, curtain=CURTAINS[0], transom=True)
    b.write("facade_f")


def facade_palace():  # Dolmabahçe-like: white marble, pilasters at the sides, an arched window under a pediment, a dentil cornice
    b = Bay("Plaster007")
    b.col[:] = b.col * .15 + .83  # nearly white stone
    marble = (.93, .92, .88)
    for x0, x1 in ((0, 70), (954, 1024)):  # pilasters with a capital
        b.put(b.rect(x0, 0, x1, S), col=marble, h=1.0, r=.55, tint=0)
        b.put(b.rect(x0, 0, x1, S), h=1.0)
        for x in range(x0 + 12, x1 - 6, 16):  # fluting
            b.put(b.rect(x, 120, x + 5, 980), h=.95)
        b.put(b.rect(x0 - 6 if x0 else 0, 90, x1 + 6, 130), col=(.88, .86, .8), h=1.0, tint=0)
    b.put(b.rect(0, 0, S, 60), col=(.9, .89, .85), h=1.0, r=.6, tint=0)  # cornice with dentils
    for x in range(0, S, 36):
        b.put(b.rect(x, 60, x + 20, 84), col=(.86, .84, .78), h=.98, tint=0)
    b.put(b.rect(300, 140, 724, 200), col=(.9, .88, .83), h=1.0, r=.6, tint=0)  # the pediment's ledge
    tri = (np.abs(b.xx - 512) * .28 + 140 - b.yy > 0) & (b.yy > 100) & (b.yy <= 140)
    b.put(tri, col=(.9, .88, .83), h=1.0, tint=0)
    b.put(b.arch(330, 230, 694, 860), col=marble, h=1.0, r=.55, tint=0)  # carved surround
    b.window(360, 260, 664, 840, frame=(.85, .82, .74), f=20, arched=True, mullions=1, curtain=CURTAINS[0], transom=True)
    b.sill(330, 694, 860, (.86, .84, .78))
    b.write("palace")


SHOPS = [("shop_a", "BAKKAL", (.62, .1, .12)), ("shop_b", "ECZANE", (.08, .42, .2)), ("shop_c", "FIRIN · PASTANE", (.1, .2, .45)),
         ("shop_d", "KAFE", (.18, .16, .15))]


def shop(name, text, sign):
    b = Bay()
    # the fascia (U54.4): a plain painted steel panel; the sign itself is a board of its own in front of it
    # (make_signs.py, make_street.py sign_*), so the shops' signs differ instead of repeating four words
    b.put(b.rect(0, 40, S, 250), col=tuple(.35 * c + .12 for c in sign), h=1.0, r=.45, tint=0)
    b.put(b.rect(0, 262, S, 330), col=(.62, .63, .65), h=.99, r=.4, tint=0)  # the roller-shutter box, steel
    b.window(30, 335, 994, 1024, frame=(.25, .26, .28), f=20, mullions=1, transom=False)  # the glass front
    for y in (520, 700, 880):  # shelves with goods behind the glass, dim (the shop's inside)
        b.put(b.rect(60, y, 560, y + 12), col=(.16, .15, .14), r=.06)
        x = 70
        while x < 550:
            w = int(rng.integers(18, 46))
            hh = int(rng.integers(40, 120))
            c = rng.uniform(.1, .32, 3) * np.array(sign) / max(sign) + .05
            b.put(b.rect(x, y - hh, x + w, y), col=c, r=.06)
            x += w + int(rng.integers(4, 14))
    b.put(b.rect(600, 380, 900, 1024), col=(.08, .09, .1), h=.48, r=.05, tint=0)  # the door's glass, darker
    b.write(name)


# U79: the shops by kind, in one atlas (shop_x: 8 x 4 cells of 1024, 24 used, the city builder picks each 4 m bay's cell by the
# shop there): the glass front of shop() with the inside of that kind of shop behind it (make_shop_interiors.py,
# rendered in Blender), two variants each, and the closed roller shutter twice. The inside is not tinted, set back
# (height .5) and not as smooth as glass (roughness .22: M_Facade lights the glass of four windows in ten at night)
SHOP_KINDS = ["market", "firin", "kafe", "restoran", "giyim", "eczane", "kuyumcu", "ofis", "kuafor", "telefon", "kitap", "kepenk"]
FASCIA = {"market": ((.62, .1, .12), (.1, .3, .6)), "firin": ((.45, .25, .1), (.6, .45, .2)), "kafe": ((.1, .25, .18), (.15, .12, .1)),
          "restoran": ((.4, .08, .08), (.3, .2, .1)), "giyim": ((.08, .08, .08), (.85, .85, .82)), "eczane": ((.85, .85, .85), (.1, .5, .25)),
          "kuyumcu": ((.1, .08, .06), (.5, .4, .2)), "ofis": ((.1, .2, .45), (.6, .1, .1)), "kuafor": ((.15, .15, .15), (.6, .2, .4)),
          "telefon": ((.1, .3, .7), (.9, .4, .1)), "kitap": ((.2, .15, .1), (.15, .3, .2)), "kepenk": ((.3, .3, .3), (.5, .2, .15))}
INT = OUT / "interiors"


def shop_cell(kind, v):
    b = Bay()
    sign = FASCIA[kind][v]
    b.put(b.rect(0, 40, S, 250), col=tuple(.35 * c + .12 for c in sign), h=1.0, r=.45, tint=0)
    b.put(b.rect(0, 262, S, 330), col=(.62, .63, .65), h=.99, r=.4, tint=0)  # the roller-shutter box
    x0, y0, x1, y1, f = 30, 335, 994, 1024, 20
    b.put(b.rect(x0, y0, x1, y1), col=(.25, .26, .28), h=.62, r=.4, tint=0)  # the frame
    inner = b.rect(x0 + f, y0 + f, x1 - f, y1 - f)
    if kind == "kepenk":  # the shutter down: steel slats, a little rust and dirt, its bottom bar and lock
        slat = ((b.yy - y0) % 26 < 3)
        base = np.array([.5, .51, .52]) * (.85 + .15 * rng.random()) if v == 0 else np.array([.42, .36, .3])
        b.put(inner, col=base, h=.66, r=.45)
        b.put(inner & slat, col=base * .55, h=.6)
        dirt = (b.yy > 800) & inner
        b.col[dirt] *= (1 - (b.yy[dirt] - 800) / 2000)[:, None]
        b.put(b.rect(x0 + f, y1 - f - 40, x1 - f, y1 - f), col=base * .7, h=.7)
        b.put(b.rect(490, y1 - f - 34, 534, y1 - f - 8), col=(.15, .15, .15), h=.72)
        b.write(f"shopx_{kind}_{v}")
        return
    im = Image.open(INT / f"{kind}_{v}.png").convert("RGB").resize((x1 - x0 - 2 * f, y1 - y0 - 2 * f), Image.LANCZOS)
    a = np.asarray(im, dtype=np.float64) / 255
    gy = np.linspace(1, 0, a.shape[0])[:, None, None]
    a = a * .82 + .14 * gy ** 3 * np.array([.75, .85, 1.0])  # behind the glass: a little darker, the sky's sheen at the top
    sl = (slice(y0 + f, y1 - f), slice(x0 + f, x1 - f))
    b.col[sl] = a
    b.h[sl], b.r[sl], b.tint[sl] = .5, .22, 0
    b.put(inner & b.rect(503, y0, 521, y1), col=(.25, .26, .28), h=.62, r=.4)  # the mullion
    for dx0, dx1 in ((600, 616), (884, 900)):  # the door's frame and its push bar
        b.put(inner & b.rect(dx0, 380, dx1, y1), col=(.25, .26, .28), h=.62, r=.4)
    b.put(b.rect(600, 380, 900, 396), col=(.25, .26, .28), h=.62, r=.4)
    b.put(b.rect(640, 640, 860, 652), col=(.75, .75, .76), h=.66, r=.3)
    b.write(f"shopx_{kind}_{v}")


def shop_atlas():
    cells = [(k, v) for k in SHOP_KINDS for v in (0, 1)]
    for k, v in cells:
        shop_cell(k, v)
    for part in ("color", "normal", "rough", "mask"):
        ims = [Image.open(OUT / f"shopx_{k}_{v}_{part}.png") for k, v in cells]
        at = Image.new(ims[0].mode, (8 * S, 4 * S))  # (a power of two each way: Unreal makes no mips otherwise)
        for i, im in enumerate(ims):
            at.paste(im, ((i % 8) * S, (i // 8) * S))
        at.save(OUT / f"shop_x_{part}.png")
    for p in OUT.glob("shopx_*.png"):
        p.unlink()


def ground_a():  # the apartment entrance: a recessed door with a glass panel, a stone frame, the plinth
    b = Bay("MS:Flaked_Paint_Wall")
    b.put(b.rect(0, 900, S, S), col=(.55, .53, .5), h=1.0, r=.8, tint=0)  # stone plinth
    b.put(b.rect(330, 260, 694, 900), col=(.78, .75, .7), h=1.0, r=.75, tint=0)
    b.put(b.rect(370, 300, 654, 900), col=(.3, .22, .16), h=.35, r=.5, tint=0)  # the door, set back
    b.put(b.rect(420, 360, 604, 620), col=(.05, .06, .07), h=.33, r=.05)
    b.window(760, 380, 980, 760, mullions=0, curtain=CURTAINS[0])
    b.write("ground_a")


def ground_b():  # a ground-floor flat: a barred window, the plinth
    b = Bay("MS:Flaked_Paint_Wall")
    b.put(b.rect(0, 900, S, S), col=(.55, .53, .5), h=1.0, r=.8, tint=0)
    b.window(340, 330, 684, 760, mullions=1, curtain=CURTAINS[1])
    for x in range(350, 684, 40):
        b.put(b.rect(x, 330, x + 9, 760), col=(.1, .1, .11), h=1.0, r=.5, tint=0)
    b.sill(340, 684, 760)
    b.write("ground_b")


def photo(name, asset):  # a photographed façade as it is: no parallax (flat height), no tint
    for kind, suffix in (("color", "Color"), ("normal", "NormalDX"), ("rough", "Roughness")):
        Image.fromarray((acg(asset, suffix) * 255).astype(np.uint8)).save(OUT / f"{name}_{kind}.png")
    Image.fromarray(np.stack([np.full((S, S), 128), np.zeros((S, S)), np.zeros((S, S))], -1).astype(np.uint8)).save(OUT / f"{name}_mask.png")


if sys.argv[1:] == ["shop_x"]:  # (U79: the shops' atlas alone, the other maps as they are)
    shop_atlas()
else:
    facade_a()
    facade_b()
    facade_c()
    facade_d()
    facade_e()
    facade_f()
    facade_palace()
    for n, t, c in SHOPS:
        shop(n, t, c)
    ground_a()
    ground_b()
    photo("tower", "Facade005")
    photo("office", "Facade020A")
    print(sorted({p.name.rsplit("_", 1)[0] for p in OUT.glob("*_color.png")}))
    shop_atlas()
