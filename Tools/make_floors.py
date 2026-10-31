# U50.2b: the real share of storeys per neighbourhood for the buildings OpenStreetMap gives no height or storeys
# (95.6 % in the detailed city): İBB Açık Veri, "Mahalle Bazlı Bina Sayıları" (2017, from MAKS: buildings of 1-4, 5-9
# and 9-19 storeys per mahalle, İBB Open Data Licence), joined to OSM's mahalle boundaries (admin_level 8, their ilçe
# from admin_level 6) by name (Turkish capitals, "Mahallesi" dropped; else the closest name in the same ilçe, at least
# 0.75 alike; where the extract cut the ilçe, the name alone if only one mahalle in Istanbul has it).
# -> Import/floors/mahalle_floors.json: [{ilce, name, wkt, bins: [1-4, 5-9, 9-19]}]
# The city builder (build_offline_city.py, MAHALLE_FLOORS=<this file>) gives each such building its storeys from its
# mahalle's shares, the larger footprints the taller (rank by area, with some chance).
# Run inside electro-v2:
#   uv run --with osmium --with shapely python ../electro-unreal/Tools/make_floors.py data/istanbul/raw/Istanbul.osm.pbf
import csv
import difflib
import io
import json
import os
import re
import sys
import urllib.request

import osmium
from shapely.geometry import Polygon
from shapely.ops import unary_union

URL = ("https://data.ibb.gov.tr/dataset/be3582eb-09d7-42f8-84d3-b3817dc9ab0a/resource/cef193d5-0bd2-4e8d-8a69-275c50288875/download/"
       "2017-yl-mahalle-bazl-bina-saylar.csv")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "floors")
TR = str.maketrans("ıiöüşçğâîû", "IİÖÜŞÇĞAİU")


def norm(s):
    s = (s or "").translate(TR).upper().replace(" MAHALLESİ", "").replace(" MAH.", "")
    return re.sub(r"[^A-ZÇĞİÖŞÜ0-9]", "", s)


os.makedirs(OUT, exist_ok=True)
csv_path = os.path.join(OUT, "ibb_mahalle_bina_2017.csv")
if not os.path.exists(csv_path):
    urllib.request.urlretrieve(URL, csv_path)
rows = list(csv.reader(io.StringIO(open(csv_path, "rb").read().decode("cp1254")), delimiter=";"))[1:]
ibb = {(norm(r[0]), norm(r[1])): [int(r[6] or 0), int(r[7] or 0), int(r[8] or 0)] for r in rows}


class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.areas = []

    def area(self, a):
        t = a.tags
        if t.get("boundary") != "administrative" or t.get("admin_level") not in ("6", "8"):
            return
        polys = []
        for outer in a.outer_rings():
            try:
                ring = [(n.lon, n.lat) for n in outer]
                inner = [[(n.lon, n.lat) for n in r] for r in a.inner_rings(outer)]
            except osmium.InvalidLocationError:
                return
            if len(ring) >= 4:
                polys.append(Polygon(ring, inner).buffer(0))
        if polys:
            self.areas.append((t.get("admin_level"), t.get("name"), unary_union(polys)))


h = H()
h.apply_file(sys.argv[1], locations=True)
ilce = [(n, g) for lvl, n, g in h.areas if lvl == "6"]
out, fuzzy, missing = [], 0, []
for lvl, n, g in h.areas:
    if lvl != "8":
        continue
    c = g.representative_point()
    d = next((i for i, ig in ilce if ig.contains(c)), None)
    k = (norm(d), norm(n))
    bins = ibb.get(k)
    if bins is None and d is None:  # the ilçe's boundary cut by the extract: the name alone, where only one mahalle has it
        same = [key for key in ibb if key[1] == k[1]]
        if len(same) == 1:
            bins = ibb[same[0]]
    if bins is None:  # the closest name in the same ilçe
        same = [m for (i, m) in ibb if i == k[0]]
        best = difflib.get_close_matches(k[1], same, n=1, cutoff=.75)
        if best:
            bins, fuzzy = ibb[(k[0], best[0])], fuzzy + 1
    if bins is None or sum(bins) == 0:
        missing.append(f"{d}/{n}")
        continue
    out.append({"ilce": d, "name": n, "wkt": g.simplify(0.00005).wkt, "bins": bins})
json.dump(out, open(os.path.join(OUT, "mahalle_floors.json"), "w"))
print("FLOORS", len(out), "mahalle with İBB shares (", fuzzy, "by the closest name );", len(missing), "without:", missing[:8])
