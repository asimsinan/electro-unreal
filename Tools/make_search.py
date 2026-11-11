# U78: the map's search (the 2D map, S): the names one can look for in the map's square (Content/Data/map.json), from
# OpenStreetMap (ODbL 1.0) into Content/Data/search.json. Kinds, in the order the search prefers them at equal match:
#   0 semt       place = suburb, quarter, neighbourhood, village
#   1 simge      tourism = attraction / museum / viewpoint, historic = *, a named mosque, church or synagogue, a park
#   2 istasyon   railway = station / halt / tram_stop, a ferry terminal, a bus station
#   3 cadde      a named street: one entry for each stretch of it (its pieces within 350 m of one another), at the
#                point of the street nearest that stretch's middle
#   4 yer        a named shop, café, restaurant, bank, pharmacy, school, hospital, hotel and the like
# Each entry: [name, kind, x, y, sub, key]: x east and y south of 28.95 E, 41.05 N in cm (the game's world), sub the
# semt it lies in (the nearest place name within 2 km), key the name folded for the search (Turkish letters to plain
# Latin, lower case, punctuation as spaces): the game folds what is typed the same way.
# Run inside electro-v2: uv run --with osmium python ../electro-unreal/Tools/make_search.py data/istanbul/raw/Istanbul.osm.pbf
import json
import math
import os
import re
import sys
from collections import defaultdict

import osmium

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Content", "Data", "search.json")
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
M = json.load(open(os.path.join(HERE, "Content", "Data", "map.json")))
X0, Y0, SPAN = M["x0"] / 100, M["y0"] / 100, M["span"] / 100  # m


def xy(lon, lat):
    return (lon - LON0) * KX, -(lat - LAT0) * KY  # m east, m south


def inside(p):
    return X0 <= p[0] <= X0 + SPAN and Y0 <= p[1] <= Y0 + SPAN


FOLD = str.maketrans({"ı": "i", "İ": "i", "I": "i", "ş": "s", "Ş": "s", "ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g",
                      "ü": "u", "Ü": "u", "ö": "o", "Ö": "o", "â": "a", "Â": "a", "î": "i", "Î": "i", "û": "u", "Û": "u"})


def fold(s):
    return re.sub(r"\s+", " ", re.sub(r"[^0-9a-z]+", " ", s.translate(FOLD).lower())).strip()


PLACE = {"suburb", "quarter", "neighbourhood", "village", "town"}
SIGHT = {("tourism", "attraction"), ("tourism", "museum"), ("tourism", "viewpoint"), ("tourism", "gallery"),
         ("amenity", "place_of_worship"), ("leisure", "park"), ("amenity", "theatre"), ("amenity", "arts_centre")}
STATION = {("railway", "station"), ("railway", "halt"), ("railway", "tram_stop"), ("amenity", "ferry_terminal"),
           ("amenity", "bus_station"), ("public_transport", "station")}
PLACEISH = {"shop", "amenity", "tourism", "office", "craft", "healthcare", "leisure"}
STREET = {"motorway", "trunk", "primary", "secondary", "tertiary", "unclassified", "residential", "living_street",
          "pedestrian", "service", "footway", "steps", "path", "primary_link", "secondary_link", "tertiary_link", "trunk_link"}


def kind_of(t):
    if t.get("place") in PLACE:
        return 0
    if "historic" in t or any(t.get(k) == v for k, v in SIGHT):
        return 1
    if any(t.get(k) == v for k, v in STATION):
        return 2
    if any(k in t for k in PLACEISH):
        return 4
    return None


class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.points = []  # (name, kind, x, y)
        self.streets = defaultdict(list)  # name -> [(x, y), ...] its nodes

    def add(self, t, p):
        n = t.get("name:tr") or t.get("name")
        k = kind_of(t)
        if n and k is not None and inside(p):
            self.points.append((n.strip(), k, p[0], p[1]))

    def node(self, o):
        if o.tags:
            self.add(dict(o.tags), xy(o.location.lon, o.location.lat))

    def way(self, w):
        t = dict(w.tags)
        try:
            pts = [xy(n.lon, n.lat) for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        if not pts:
            return
        if t.get("highway") in STREET and t.get("name"):
            if any(inside(p) for p in pts):
                self.streets[t["name"].strip()].extend(pts)
            return
        if "building" in t and kind_of(t) is None:  # (a building with a name only: not looked for)
            return
        cx, cy = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        self.add(t, (cx, cy))


h = H()
h.apply_file(sys.argv[1], locations=True)
places = [(n, x, y) for n, k, x, y in h.points if k == 0]


def semt(x, y):
    best, bd = "", 2000.0
    for n, px, py in places:
        d = math.hypot(px - x, py - y)
        if d < bd:
            best, bd = n, d
    return best


out, seen = [], set()
for n, k, x, y in h.points:
    key = (fold(n), k, round(x / 60), round(y / 60))  # (the same name twice within about 60 m: once)
    if key in seen:
        continue
    seen.add(key)
    out.append([n, k, x, y])
for n, pts in h.streets.items():  # a street's stretches: its nodes within 350 m of one another
    groups = []
    for p in pts:
        for g in groups:
            if any(math.hypot(p[0] - q[0], p[1] - q[1]) < 350 for q in g[::4]):
                g.append(p)
                break
        else:
            groups.append([p])
    for g in groups:
        mx, my = sum(p[0] for p in g) / len(g), sum(p[1] for p in g) / len(g)
        q = min(g, key=lambda p: (p[0] - mx) ** 2 + (p[1] - my) ** 2)
        if inside(q):
            out.append([n, 3, q[0], q[1]])
rows = [[n, k, round(x * 100), round(y * 100), semt(x, y) if k else "", fold(n)] for n, k, x, y in out]
rows = [r for r in rows if r[5]]
json.dump({"kinds": ["semt", "simge", "istasyon", "cadde", "yer"], "rows": rows}, open(OUT, "w"), ensure_ascii=False, separators=(",", ":"))
count = defaultdict(int)
for r in rows:
    count[r[1]] += 1
print(f"make_search: {len(rows)} names ({', '.join(f'{k} {count[i]}' for i, k in enumerate(['semt', 'simge', 'istasyon', 'cadde', 'yer']))}),"
      f" {os.path.getsize(OUT) / 1e6:.1f} MB -> {OUT}")
