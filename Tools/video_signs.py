# U85.3: the signs read from Mapillary's photos (data/istiklal_signs.json, many from 2018-2019) checked against the
# yürütücü's walk from Taksim to Tünel (2026-11-13, U83): for each building with signs, the moment the walk passes it
# (its place along the avenue, from Tools/video_compare.py's landmarks and speeds, read backwards) and two frames before
# it (12 and 6 m ahead, where its ground floor is seen at a slant), the half of the frame on its side, enlarged twice,
# labelled with the signs expected. Writes Import/istiklal/video/signs720/v_<osm>.jpg and index.json for reading by eye.
# Run: python Tools/video_signs.py [video]     (Pillow; ffmpeg on the path)
import json
import math
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
video = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "istiklal", "video", "walk_720.mp4")
OUT = os.path.join(HERE, "Import", "istiklal", "video", "signs720")
os.makedirs(OUT, exist_ok=True)
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
# the avenue (OSM way 485070951, from Taksim to Tünel): points in metres east and north of (28.98, 41.03) at 41.032's scale
AV = json.load(open(os.path.join(HERE, "data", "istiklal_avenue.json")))
line, cum = AV["line"], AV["cum"]
K = math.cos(math.radians(41.032)) * 111320
# (video second, metres from Taksim) in the 1280 x 720 cut (Import/istiklal/video/walk_720.mp4, 24 min 14 s), the
# landmarks as video_compare.py's
ANCH = [(160, 62), (276, 190), (400, 387), (532, 590), (545, 604), (570, 654), (705, 827), (915, 827), (1210, 1241), (1235, 1258)]


def local(x, y):  # the builder's metres -> the avenue's frame
    lon, lat = x / KX + LON0, y / KY + LAT0
    return ((lon - 28.98) * K, (lat - 41.03) * 111320)


def along(p):
    best = (1e9, 0, 0, (0, 0))
    for i, (a, b) in enumerate(zip(line, line[1:])):
        L = math.dist(a, b)
        if L < 1e-6:
            continue
        t = max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L / L))
        q = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        d = math.dist(p, q)
        if d < best[0]:
            best = (d, cum[i] + t * L, i, ((b[0] - a[0]) / L, (b[1] - a[1]) / L))
    return best


def t_of(s):  # (the walk's second at s metres; the church's visit skipped)
    if s <= ANCH[0][1]:
        return ANCH[0][0] - (ANCH[0][1] - s) / 1.45
    for (t0, s0), (t1, s1) in zip(ANCH, ANCH[1:]):
        if s0 <= s <= s1 and s1 > s0:
            return t0 + (t1 - t0) * (s - s0) / (s1 - s0)
    return ANCH[-1][0]


font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 20)
signs = json.load(open(os.path.join(HERE, "data", "istiklal_signs.json")))
by = {}
for s in signs:
    by.setdefault(s["osm"], []).append(s)
index = []
for osm, ss in by.items():
    x, y = sum(s["x"] for s in ss) / len(ss), sum(s["y"] for s in ss) / len(ss)
    p = local(x, y)
    d, s_m, _, (ex, ey) = along(p)
    a = line[_]  # the side: the façade's offset from the line, crossed with the walk's direction (towards Tünel)
    cross = ex * (p[1] - a[1]) - ey * (p[0] - a[0])
    side = "left" if cross > 0 else "right"
    tiles = []
    for ahead in (12, 6):
        t = t_of(s_m - ahead)
        f = os.path.join(OUT, "f_%d_%d.jpg" % (osm, ahead))
        if not os.path.exists(f):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % t, "-i", video, "-frames:v", "1", f], check=True)
        im = Image.open(f).convert("RGB")
        w, h = im.size
        im = im.crop((0, 0, w // 2 + 40, h) if side == "left" else (w // 2 - 40, 0, w, h)).resize(((w // 2 + 40) * 2, h * 2))
        tiles.append((im, t))
    W = sum(t[0].width for t in tiles) + 10
    sheet = Image.new("RGB", (W, tiles[0][0].height + 40), (0, 0, 0))
    x0 = 0
    for im, t in tiles:
        sheet.paste(im, (x0, 40))
        ImageDraw.Draw(sheet).text((x0 + 6, 46), "%d:%02d" % (t // 60, t % 60), fill=(255, 255, 0), font=font)
        x0 += im.width + 10
    lab = "OSM %d, %s side, %.0f m from Taksim; expected: %s" % (osm, side, s_m, "; ".join(s["name"] or "(screen)" for s in ss))
    ImageDraw.Draw(sheet).text((6, 8), lab[:150], fill=(255, 255, 255), font=font)
    sheet.save(os.path.join(OUT, "v_%d.jpg" % osm), quality=88)
    index.append({"osm": osm, "side": side, "s": round(s_m), "off": round(d, 1), "names": [s["name"] for s in ss]})
json.dump(index, open(os.path.join(OUT, "index.json"), "w"), ensure_ascii=False, indent=0)
print("video sheets: %d buildings, %d signs" % (len(index), sum(len(i["names"]) for i in index)))
