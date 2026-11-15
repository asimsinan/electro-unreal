# U85.3: the shops of İstiklal's façades that have no sign yet (Import/istiklal/refs/index.json less those in
# data/istiklal_signs.json) read from the yürütücü's walk (Import/istiklal/video/walk_720.mp4, 2026-11-13). For each façade
# two frames before the walk passes it (16 and 9 m ahead); the walk's camera put on the avenue's axis
# (data/istiklal_avenue.json) at that moment, 1.6 m up, looking along the avenue (HFOV degrees across), and the façade's
# front drawn on the frame: its two ends (yellow, the near one "0", the far one "1") from the pavement to 6 m, its ground
# floor's top at 3.5 m (a line). Readers write the signs between the ends as fractions of it (READING_VIDEO.md); the
# fractions become metres on the façade's own ruler (0 at A, its left end seen from the avenue) here, with --merge:
# Import/istiklal/refs_video/signs_video.json in istiklal_refs' reading format, which istiklal_signs.py takes for
# façades without a sign.
# Run: python Tools/video_facades.py [--only osm,osm] | --merge      (Pillow, NumPy; ffmpeg on the path)
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIDEO = os.path.join(HERE, "Import", "istiklal", "video", "walk_720.mp4")
OUT = os.path.join(HERE, "Import", "istiklal", "video", "facades720")
DST = os.path.join(HERE, "Import", "istiklal", "refs_video")
os.makedirs(OUT, exist_ok=True)
HFOV = float(os.environ.get("HFOV", "78"))
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
AV = json.load(open(os.path.join(HERE, "data", "istiklal_avenue.json")))
line, cum = np.array(AV["line"]), np.array(AV["cum"])
KL = math.cos(math.radians(41.032)) * 111320
# (a landmark at the frame's side edge is ~8 m ahead: 7 m aside at half of 78 degrees)
ANCH = [(160, 62), (276, 190), (400, 387), (532, 590), (545, 604), (570, 654), (705, 827), (915, 827), (1210, 1241), (1235, 1258)]  # (video second, m from Taksim)


def local(p):  # the builder's metres -> the avenue's frame (m east and north of 28.98, 41.03)
    return np.array([(p[0] / KX + LON0 - 28.98) * KL, (p[1] / KY + LAT0 - 41.03) * 111320])


def along(p):
    best = (1e9, 0.0)
    for i in range(len(line) - 1):
        a, b = line[i], line[i + 1]
        L = np.linalg.norm(b - a)
        if L < 1e-6:
            continue
        t = float(np.clip((p - a) @ (b - a) / L / L, 0, 1))
        d = np.linalg.norm(p - (a + t * (b - a)))
        if d < best[0]:
            best = (d, cum[i] + t * L)
    return best[1]


def at(s):
    s = float(np.clip(s, 0, cum[-1]))
    i = int(np.clip(np.searchsorted(cum, s) - 1, 0, len(cum) - 2))
    f = (s - cum[i]) / max(cum[i + 1] - cum[i], 1e-6)
    return line[i] + f * (line[i + 1] - line[i])


def t_of(s):
    if s <= ANCH[0][1]:
        return ANCH[0][0] - (ANCH[0][1] - s) / 1.45
    for (t0, s0), (t1, s1) in zip(ANCH, ANCH[1:]):
        if s0 <= s <= s1 and s1 > s0:
            return t0 + (t1 - t0) * (s - s0) / (s1 - s0)
    return ANCH[-1][0]


fac = json.load(open(os.path.join(HERE, "Import", "istiklal", "refs", "index.json")))
if "--merge" in sys.argv:  # the readings (check files) -> signs on the façades' rulers
    byk = {f["k"]: f for f in fac}
    meta = {m["osm"]: m for m in json.load(open(os.path.join(OUT, "index.json")))}
    rows = []
    for fn in sorted(os.listdir(OUT)):
        if fn.startswith("read_") and fn.endswith(".json"):
            rows += json.load(open(os.path.join(OUT, fn)))
    out = []
    for r in rows:
        m = meta.get(r.get("osm"))
        if not m:
            continue
        f = byk[m["k"]]
        signs = []
        for s in r.get("signs") or []:
            try:
                a, b = sorted((float(s["from"]), float(s["to"])))
            except (KeyError, TypeError, ValueError):
                continue
            # fractions from the near end (0) to the far end (1) -> metres from A
            ma, mb = (a * f["L"], b * f["L"]) if m["near"] == "A" else ((1 - b) * f["L"], (1 - a) * f["L"])
            z0 = {"ground": 2.7, "above": 4.0}.get(s.get("level"), 2.7)
            h = float(s.get("height_m") or .8)
            signs.append({"from": round(ma, 1), "to": round(mb, 1), "z0": z0, "z1": round(z0 + h, 2), "name": s.get("name", ""),
                          "style": s.get("style", "board"), "panel": s.get("panel"), "ink": s.get("ink"), "kind": s.get("kind")})
        out.append({"k": m["k"], "osm": r["osm"], "signs": signs if r.get("visible", True) else None})
    os.makedirs(DST, exist_ok=True)
    json.dump(out, open(os.path.join(DST, "signs_video.json"), "w"), ensure_ascii=False, indent=0)
    print("video readings: %d façades, %d signs -> refs_video/signs_video.json" % (len(out), sum(len(o["signs"] or []) for o in out)))
    sys.exit()

have = {s["osm"] for s in json.load(open(os.path.join(HERE, "data", "istiklal_signs.json")))}
only = set(map(int, sys.argv[sys.argv.index("--only") + 1].split(","))) if "--only" in sys.argv else None
font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 22)
index = []
for f in fac:
    if (f["osm"] in have and not only) or (only and f["osm"] not in only):
        continue
    A, B = local(f["A"]), local(f["B"])
    sA, sB = along(A), along(B)
    near, far = (A, B) if sA < sB else (B, A)
    s_near = min(sA, sB)
    tiles = []
    for ahead in (16, 9):
        sc = s_near - ahead
        if sc < 0:
            continue
        t = t_of(sc)
        C = at(sc)
        fwd = at(sc + 5) - at(sc - 5)
        fwd /= np.linalg.norm(fwd)
        right = np.array([fwd[1], -fwd[0]])
        fn = os.path.join(OUT, "f_%d_%d.jpg" % (f["osm"], ahead))
        if not os.path.exists(fn):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.2f" % t, "-i", VIDEO, "-frames:v", "1", fn], check=True)
        im = Image.open(fn).convert("RGB")
        W, H = im.size
        fpx = W / 2 / math.tan(math.radians(HFOV / 2))
        d = ImageDraw.Draw(im)

        def px(p, z):
            v = p - C
            x, y = v @ right, v @ fwd
            if y < .5:
                return None
            return (W / 2 + fpx * x / y, H / 2 - fpx * (z - 1.6) / y)

        for p, lab in ((near, "0"), (far, "1")):
            q0, q1 = px(p, 0.0), px(p, 6.0)
            if q0 and q1:
                d.line([q0, q1], fill=(255, 230, 0), width=4)
                d.text((q1[0] - 6, q1[1] - 26), lab, fill=(255, 230, 0), font=font)
        a3, b3 = px(near, 3.5), px(far, 3.5)
        if a3 and b3:
            d.line([a3, b3], fill=(255, 230, 0), width=2)
        tiles.append((im, t))
    if not tiles:
        continue
    sheet = Image.new("RGB", (sum(t[0].width for t in tiles) + 10 * (len(tiles) - 1), tiles[0][0].height + 40), (0, 0, 0))
    x0 = 0
    for im, t in tiles:
        sheet.paste(im, (x0, 40))
        ImageDraw.Draw(sheet).text((x0 + 6, 46), "%d:%02d" % (t // 60, t % 60), fill=(255, 255, 255), font=font)
        x0 += im.width + 10
    side = "left" if (np.array([-(at(s_near + 5) - at(s_near - 5))[1], (at(s_near + 5) - at(s_near - 5))[0]]) @ (near - at(s_near))) > 0 else "right"
    lab = "OSM %d (B%d), %s side, %.0f m from Taksim, front %.1f m long" % (f["osm"], f["k"], side, s_near, f["L"])
    ImageDraw.Draw(sheet).text((6, 8), lab, fill=(255, 255, 255), font=font)
    sheet.save(os.path.join(OUT, "v_%d.jpg" % f["osm"]), quality=88)
    index.append({"osm": f["osm"], "k": f["k"], "side": side, "s": round(s_near), "L": f["L"], "near": "A" if near is A else "B"})
if not only:
    json.dump(index, open(os.path.join(OUT, "index.json"), "w"), indent=0)
print("video façade sheets: %d (HFOV %.0f)" % (len(index), HFOV))
