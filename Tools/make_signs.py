# U54.4: shop signs for the ground floors, an atlas of 32 (2 x 16 cells of 1,024 x 192 px; a sign 3.6 x 0.68 m):
# Istanbul's small trades under made-up names (no real shop or brand; checked against the big chains), each on a painted panel in its trade's usual
# colours, the name in bold capitals, a second line or a symbol on some, a thin frame. Their meshes (sign_00 .. sign_31,
# make_street.py) show one cell each; at night the material lights them (make_kit_materials.py M_ShopSign).
#   -> Import/street/signs.png
# Run: uv run --with pillow python Tools/make_signs.py
import os
import random

from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "street", "signs.png")
CW, CH, COLS, ROWS = 1024, 192, 2, 16
F = "/System/Library/Fonts/Supplemental/"
FONTS = [F + "Arial Bold.ttf", F + "Impact.ttf", F + "Futura.ttc", F + "Arial Black.ttf", F + "Verdana Bold.ttf"]
# (name, second line, panel colour, letter colour)
SIGNS = [
    ("YILDIZ FIRIN", "EKMEK · PİDE · SİMİT", (196, 30, 36), (255, 236, 160)),
    ("ÖZ BEŞİKTAŞ KUAFÖR", "BAYAN · BAY", (20, 20, 24), (232, 196, 120)),
    ("DOĞA ECZANESİ", "", (250, 250, 250), (204, 20, 30)),
    ("LEZZET DÖNER", "TAVUK · ET · İSKENDER", (230, 120, 20), (255, 255, 255)),
    ("KARDEŞLER MARKET", "", (24, 92, 170), (255, 255, 255)),
    ("SEVİM PASTANESİ", "1968'DEN BERİ", (120, 40, 60), (250, 220, 200)),
    ("GÜVEN EMLAK", "SATILIK · KİRALIK", (240, 200, 30), (30, 30, 30)),
    ("ÇARŞI KIRTASİYE", "FOTOKOPİ · KİTAP", (40, 140, 70), (255, 255, 255)),
    ("KUYUMCU NURİ", "ALTIN · GÜMÜŞ", (14, 14, 14), (214, 178, 90)),
    ("TAZE MANAV", "MEYVE · SEBZE", (60, 150, 50), (255, 250, 220)),
    ("ER KASAP", "ŞARKÜTERİ", (150, 20, 24), (255, 255, 255)),
    ("ÇİÇEKÇİ GÜLİZAR", "", (250, 240, 245), (190, 40, 110)),
    ("BOĞAZ ÇAY OCAĞI", "", (110, 60, 30), (255, 230, 180)),
    ("NET OPTİK", "GÖZLÜK · LENS", (250, 250, 250), (20, 70, 140)),
    ("TEKEL BAYİ", "7/24 AÇIK", (200, 30, 40), (255, 255, 255)),
    ("HIZLI KURU TEMİZLEME", "", (30, 110, 180), (255, 255, 255)),
    ("USTA BERBER", "SAKAL · TIRAŞ", (230, 230, 230), (30, 30, 30)),
    ("ÇAĞRI İLETİŞİM", "TELEFON · AKSESUAR · TAMİR", (20, 60, 150), (255, 255, 255)),
    ("NALBUR HÜSEYİN", "HIRDAVAT · BOYA", (240, 160, 20), (30, 30, 30)),
    ("KARADENİZ PİDE", "LAHMACUN", (180, 60, 20), (255, 245, 210)),
    ("ANADOLU LOKANTASI", "EV YEMEKLERİ", (90, 120, 40), (255, 255, 240)),
    ("BÖREKÇİ HALİL", "", (250, 220, 120), (120, 30, 20)),
    ("ZÜCCACİYE PINAR", "", (60, 60, 70), (255, 255, 255)),
    ("TERZİ AHMET", "TADİLAT", (240, 235, 220), (40, 40, 40)),
    ("ŞİFA ECZANESİ", "", (250, 250, 250), (204, 20, 30)),
    ("SİMİTÇİ ŞÜKRÜ", "TAZE SİMİT · POĞAÇA", (190, 120, 40), (255, 255, 255)),
    ("ÇİĞ KÖFTECİ ALİ USTA", "", (20, 120, 50), (250, 230, 60)),
    ("BEŞİKTAŞ SİGORTA", "TRAFİK · KASKO", (16, 40, 90), (255, 255, 255)),
    ("TATLICI SAFA", "BAKLAVA · KÜNEFE", (110, 20, 40), (240, 200, 120)),
    ("KÖŞE KAHVE", "TÜRK KAHVESİ · ÇAY", (40, 30, 26), (250, 240, 225)),
    ("TOSTÇU MAHMUT", "AYRAN · TOST", (240, 190, 30), (150, 20, 20)),
    ("BİLGİ DERSHANESİ", "", (240, 240, 240), (20, 90, 160)),
]


def fit(draw, text, font_path, max_w, max_h):
    for size in range(150, 10, -4):
        f = ImageFont.truetype(font_path, size)
        x0, y0, x1, y1 = draw.textbbox((0, 0), text, font=f)
        if x1 - x0 <= max_w and y1 - y0 <= max_h:
            return f, x1 - x0, y1 - y0, y0
    return ImageFont.truetype(font_path, 12), 0, 0, 0


rng = random.Random(7)
atlas = Image.new("RGB", (CW * COLS, CH * ROWS), (40, 40, 40))
for i, (name, sub, panel, ink) in enumerate(SIGNS):
    cell = Image.new("RGB", (CW, CH), panel)
    d = ImageDraw.Draw(cell)
    d.rectangle([4, 4, CW - 5, CH - 5], outline=tuple(max(0, c - 40) for c in panel), width=8)  # the frame
    font = FONTS[rng.randrange(len(FONTS))]
    top = CH - 30 if not sub else int(CH * .66)
    left = 170 if "ECZANE" in name else 0  # room for the pharmacy's E
    f, w, h, y0 = fit(d, name, font, CW - 90 - left, top - 26)
    d.text((left + (CW - left - w) / 2, 18 + (top - 26 - h) / 2 - y0), name, font=f, fill=ink)
    if sub:
        f2, w2, h2, y02 = fit(d, sub, FONTS[0], CW - 220 - left, CH - top - 22)
        d.text((left + (CW - left - w2) / 2, top + (CH - top - 14 - h2) / 2 - y02), sub, font=f2, fill=ink)
    if "ECZANE" in name:  # the pharmacies' red E on white
        d.rectangle([24, 30, 150, 162], fill=(204, 20, 30))
        fe, we, he, ye = fit(d, "E", FONTS[0], 100, 110)
        d.text((87 - we / 2, 96 - he / 2 - ye), "E", font=fe, fill=(255, 255, 255))
    atlas.paste(cell, ((i % COLS) * CW, (i // COLS) * CH))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
atlas.save(OUT)
print("signs:", len(SIGNS), "->", OUT)
