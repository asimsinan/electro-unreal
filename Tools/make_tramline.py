# U50.2b: the Taksim-Tünel nostalgic tram's line from OpenStreetMap (railway=tram along İstiklal), its heights from the
# city's terrain grid plus the street's surface (.24 m), in Unreal cm -> Import/street/tram.json (one polyline from
# Tünel to Taksim). Run inside electro-v2:
#   uv run --with osmium --with shapely --with pillow --with numpy python ../electro-unreal/Tools/make_tramline.py \
#       data/istanbul/raw/Istanbul.osm.pbf ../electro-web/istanbul/offline
import json
import math
import os
import sys

import numpy as np
import osmium
from PIL import Image

LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
BOX = (28.972, 41.026, 28.988, 41.039)  # round İstiklal
m = json.load(open(os.path.join(sys.argv[2], "dem.json")))
a = np.asarray(Image.open(os.path.join(sys.argv[2], "dem.png")).convert("RGB"), dtype=np.float64)
DEM = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768


def elev(lon, lat):
    c, r = (lon - m["w"]) / m["step"], (m["n"] - lat) / m["step"]
    c0, r0 = int(c), int(r)
    fc, fr = c - c0, r - r0
    return (DEM[r0, c0] * (1 - fc) + DEM[r0, c0 + 1] * fc) * (1 - fr) + (DEM[r0 + 1, c0] * (1 - fc) + DEM[r0 + 1, c0 + 1] * fc) * fr


class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.ways = []

    def way(self, w):
        if w.tags.get("railway") != "tram":
            return
        try:
            pts = [(n.lon, n.lat) for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        if all(BOX[0] < p[0] < BOX[2] and BOX[1] < p[1] < BOX[3] for p in pts):
            self.ways.append(pts)


h = H()
h.apply_file(sys.argv[1], locations=True)
# the ways have gaps and passing loops: every point of them in order along the line from Tünel to Taksim, both tracks
# averaged over 40 m, one point every 20 m
TUNEL, TAKSIM = np.array([28.9744, 41.0283]), np.array([28.9850, 41.0367])
allp = np.array([p for w in h.ways for p in w])
sc = np.array([KX, KY])
axis = (TAKSIM - TUNEL) * sc
u = ((allp - TUNEL) * sc) @ axis / np.dot(axis, axis) * np.linalg.norm(axis)
order = np.argsort(u)
allp, u = allp[order], u[order]
pts = []
for d in np.arange(max(u[0], 0), u[-1], 20.0):
    sel = np.abs(u - d) < 20.0
    if sel.any():
        pts.append(tuple(allp[sel].mean(0)))
out = []
for (lo0, la0), (lo1, la1) in zip(pts, pts[1:]):
    d = math.hypot((lo1 - lo0) * KX, (la1 - la0) * KY)
    for k in range(max(1, int(d // 8))):
        f = k / max(1, int(d // 8))
        lo, la = lo0 + (lo1 - lo0) * f, la0 + (la1 - la0) * f
        out.append([round((lo - LON0) * KX * 100), round(-(la - LAT0) * KY * 100), round((elev(lo, la) + .24) * 100)])
lo, la = pts[-1]
out.append([round((lo - LON0) * KX * 100), round(-(la - LAT0) * KY * 100), round((elev(lo, la) + .24) * 100)])
dst = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "street", "tram.json")
json.dump(out, open(dst, "w"))
print("TRAM", len(h.ways), "ways,", len(out), "points,", round(sum(math.dist(p[:2], q[:2]) for p, q in zip(out, out[1:])) / 100), "m")
