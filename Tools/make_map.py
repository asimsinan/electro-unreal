# U50.4: the 2D map (a minimap in a corner and a full-screen map, GTA-like), drawn from OpenStreetMap: the sea from the
# terrain grid (at or under 0 m), parks and woods, every building, the roads by class (motorways and trunks orange,
# primary and secondary yellow, the rest grey), the tram line, the landmarks' names (Roboto Bold, Apache 2.0). 8,192 px square over 28.90-29.10 E,
# 40.97-41.12 N (about 2.05 m a pixel) -> Import/map/istanbul_map.png and map.json (its corners in Unreal cm).
# Run inside electro-v2:
#   uv run --with osmium --with pillow --with numpy python ../electro-unreal/Tools/make_map.py \
#       data/istanbul/raw/Istanbul.osm.pbf ../electro-web/istanbul/offline
import json
import math
import os
import sys

import numpy as np
import osmium
from PIL import Image, ImageDraw, ImageFont

LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
W, S, E, N = 28.90, 40.97, 29.10, 41.12
SIZE = 8192
X0, Y1 = (W - LON0) * KX, (N - LAT0) * KY  # metres east and north of the origin: the image's top-left corner
SPAN = max((E - W) * KX, (N - S) * KY)  # the square's side (m)
PX = SIZE / SPAN  # pixels a metre
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "map")
LAND, SEA, PARK, BLDG = (46, 50, 55), (34, 64, 96), (44, 74, 48), (70, 74, 81)
ROAD = {"motorway": ((222, 160, 60), 14), "trunk": ((222, 160, 60), 12), "primary": ((214, 196, 110), 10), "secondary": ((214, 196, 110), 8),
        "tertiary": ((168, 170, 172), 7), "unclassified": ((140, 142, 145), 5), "residential": ((140, 142, 145), 5),
        "living_street": ((120, 122, 125), 4), "pedestrian": ((150, 136, 120), 5), "service": ((105, 108, 112), 3)}
GREEN = {("leisure", "park"), ("leisure", "garden"), ("landuse", "grass"), ("natural", "wood"), ("landuse", "forest"), ("landuse", "cemetery"),
         ("leisure", "pitch"), ("landuse", "recreation_ground"), ("natural", "scrub")}


def px(lon, lat):
    return (((lon - LON0) * KX - X0) * PX, (Y1 - (lat - LAT0) * KY) * PX)


# the land and the sea from the terrain grid (each pixel's height, bilinear)
dm = json.load(open(os.path.join(sys.argv[2], "dem.json")))
a = np.asarray(Image.open(os.path.join(sys.argv[2], "dem.png")).convert("RGB"), dtype=np.float64)
DEM = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
j, i = np.mgrid[0:SIZE, 0:SIZE].astype(np.float64) + .5
lon = LON0 + (X0 + i / PX) / KX
lat = LAT0 + (Y1 - j / PX) / KY
c, r = (lon - dm["w"]) / dm["step"], (dm["n"] - lat) / dm["step"]
c0, r0 = np.clip(c.astype(int), 0, dm["cols"] - 2), np.clip(r.astype(int), 0, dm["rows"] - 2)
fc, fr = np.clip(c - c0, 0, 1), np.clip(r - r0, 0, 1)
z = (DEM[r0, c0] * (1 - fc) + DEM[r0, c0 + 1] * fc) * (1 - fr) + (DEM[r0 + 1, c0] * (1 - fc) + DEM[r0 + 1, c0 + 1] * fc) * fr
img = np.where((z > 0.0)[..., None], np.array(LAND, np.uint8), np.array(SEA, np.uint8)).astype(np.uint8)
im = Image.fromarray(img, "RGB")
d = ImageDraw.Draw(im)
del j, i, lon, lat, c, r, c0, r0, fc, fr, z, img


class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.green, self.bldg, self.roads, self.tram = [], [], [], []

    def inside(self, pts):
        return any(W < p[0] < E and S < p[1] < N for p in pts)

    def way(self, w):
        hw = w.tags.get("highway")
        rail = w.tags.get("railway")
        if hw not in ROAD and rail not in ("tram", "rail", "subway", "light_rail"):
            return
        if w.tags.get("area") == "yes":
            return
        try:
            pts = [(n.lon, n.lat) for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        if self.inside(pts):
            if hw in ROAD:
                self.roads.append((hw, w.tags.get("tunnel") in ("yes", "building_passage"), [px(*p) for p in pts]))
            elif rail == "tram":
                self.tram.append([px(*p) for p in pts])

    def area(self, ar):
        t = ar.tags
        green = any(t.get(k) == v for k, v in GREEN)
        if not green and not t.get("building"):
            return
        try:
            ring = [(n.lon, n.lat) for n in next(iter(ar.outer_rings()))]
        except (osmium.InvalidLocationError, StopIteration):
            return
        if len(ring) < 3 or not self.inside(ring):
            return
        (self.green if green else self.bldg).append([px(*p) for p in ring])


h = H()
h.apply_file(sys.argv[1], locations=True)
for g in h.green:
    d.polygon(g, fill=PARK)
for b in h.bldg:
    d.polygon(b, fill=BLDG)
order = ["service", "living_street", "pedestrian", "residential", "unclassified", "tertiary", "secondary", "primary", "trunk", "motorway"]
for cls in order:  # the minor roads first, the major ones over them; tunnels dimmer and thin
    col, wd = ROAD[cls]
    for hw, tunnel, pts in h.roads:
        if hw == cls and len(pts) > 1:
            d.line(pts, fill=tuple(int(v * .55) for v in col) if tunnel else col, width=max(2, wd // 2) if tunnel else wd, joint="curve")
for pts in h.tram:
    d.line(pts, fill=(200, 60, 60), width=3)
# the landmarks' names
# Roboto Bold (Apache 2.0) as the engine ships it: a font free to draw into a published map
font = ImageFont.truetype("/Users/Shared/Epic Games/UE_5.8/Engine/Content/Slate/Fonts/Roboto-Bold.ttf", 42)
NAMES = [("Galata Kulesi", 28.97416, 41.02566), ("Kız Kulesi", 29.00417, 41.02111), ("Ayasofya", 28.98018, 41.00858), ("Sultanahmet", 28.97681, 41.00541),
         ("Süleymaniye", 28.96397, 41.01605), ("Yeni Cami", 28.96935, 41.01732), ("Taksim", 28.98508, 41.03697), ("Boğaziçi Köprüsü", 29.0343, 41.0455),
         ("Beşiktaş", 29.0062, 41.0430), ("Üsküdar", 29.0150, 41.0250), ("Kadıköy", 29.0270, 40.9910), ("Eminönü", 28.9720, 41.0170),
         ("Karaköy", 28.9770, 41.0240), ("Şişli", 28.9870, 41.0600), ("Ortaköy", 29.0260, 41.0480), ("Fatih", 28.9500, 41.0190)]
for name, lo, la in NAMES:
    x, y = px(lo, la)
    d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=(250, 250, 250), outline=(20, 20, 20), width=3)
    d.text((x + 16, y - 24), name, fill=(250, 250, 250), font=font, stroke_width=4, stroke_fill=(15, 15, 18))
os.makedirs(OUT, exist_ok=True)
im.save(os.path.join(OUT, "istanbul_map.png"), optimize=True)
corner = {"x0": X0 * 100, "y0": -Y1 * 100, "span": SPAN * 100}  # Unreal cm: the image's top-left (x east, y south) and side
json.dump(corner, open(os.path.join(OUT, "map.json"), "w"))
print("MAP", len(h.bldg), "buildings,", len(h.roads), "roads,", len(h.green), "green;", round(SPAN), "m square,", corner)
