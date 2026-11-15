# U82.1, U85.2: Mapillary's photos against the game from the same place (city_shots.py's ist_foto_* views: the photo's
# id and horizontal field of view in their labels). The game's 90-degree frame is cropped to the photo's field of view
# and aspect; the mean colour difference (0-255, RGB) of the game against the photo, the whole frame and its upper two
# thirds (the façades, fewer people). One row per view: photo | game <tag a> | game <tag b>; written as
# Saved/Shots/photo_vs_game_<a>_<b>.jpg, the numbers printed. (It replaces the trial's scratch script pvg2.py.)
# Run: set -a; . ~/.config/electro/keys.env; set +a; uv run --with pillow --with numpy python Tools/photo_vs_game.py <a> <b>
import json
import math
import os
import re
import sys
import urllib.request

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "Tools"))
from city_shots import VIEWS  # noqa: E402

SH = os.path.join(HERE, "Saved", "Shots")
IMG = os.path.join(HERE, "Import", "istiklal", "refs", "img")
TOKEN = os.environ.get("MAPILLARY_TOKEN", "")
tags = sys.argv[1:3]
font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 24)
rows, rep = [], {}
for v, view in VIEWS.items():
    m = re.search(r"Mapillary (\d+) .*yatay açı ([\d.]+)", view[5])
    if not v.startswith("ist_foto_") or not m:
        continue
    pid, hfov = m.group(1), float(m.group(2))
    f = os.path.join(IMG, pid + ".jpg")
    if not os.path.exists(f):
        u = json.load(urllib.request.urlopen(f"https://graph.mapillary.com/{pid}?fields=thumb_2048_url&access_token={TOKEN}", timeout=60))["thumb_2048_url"]
        open(f, "wb").write(urllib.request.urlopen(u, timeout=120).read())
    ph = Image.open(f).convert("RGB")
    W, H = ph.size
    ph = ph.resize((800, int(800 * H / W)))
    k2 = math.tan(math.radians(hfov / 2)) / math.tan(math.radians(45))
    tiles, rep[v] = [ph], {}
    for tag in tags:
        g = Image.open(os.path.join(SH, tag, v + ".png")).convert("RGB")
        gw, gh = g.size
        cw = gw * k2
        ch = cw * H / W
        g = g.crop((int((gw - cw) / 2), int((gh - ch) / 2), int((gw + cw) / 2), int((gh + ch) / 2))).resize(ph.size)
        a, b = np.asarray(g, float), np.asarray(ph, float)
        up = slice(0, a.shape[0] * 2 // 3)
        rep[v][tag] = (round(float(np.abs(a - b).mean()), 1), round(float(np.abs(a[up] - b[up]).mean()), 1))
        tiles.append(g)
    row = Image.new("RGB", (len(tiles) * 810, ph.height + 40), (25, 25, 25))
    for i, (t, lab) in enumerate(zip(tiles, ["Mapillary " + pid] + ["%s  fark %.1f" % (t, rep[v][t][0]) for t in tags])):
        row.paste(t, (i * 810, 40))
        ImageDraw.Draw(row).text((i * 810 + 6, 6), lab, fill=(255, 255, 255), font=font)
    rows.append(row)
    print(v, rep[v])
out = Image.new("RGB", (rows[0].width, sum(r.height for r in rows)), (25, 25, 25))
y = 0
for r in rows:
    out.paste(r, (0, y))
    y += r.height
out.save(os.path.join(SH, "photo_vs_game_%s.jpg" % "_".join(tags)), quality=82)
for t in tags:
    print("%s: mean %.1f, upper two thirds %.1f" % (t, np.mean([r[t][0] for r in rep.values()]), np.mean([r[t][1] for r in rep.values()])))
