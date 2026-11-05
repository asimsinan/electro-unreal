# U55: Istanbul's districts outside the desktop world's detailed area, ranked by popularity, for detailed modelling with
# street-photo corrections (yürütücü 2026-11-05: "Eksik olan semtleri popülerlik sırasına göre mapilarry düzeltmeleriyle
# birlikte detaylı modelleme yapalım önce bir sıra oluştur göster"). Popularity from OpenStreetMap (ODbL) within 800 m
# of each district's centre: sights (tourism=attraction|museum|viewpoint|gallery, historic=*) x 3, hotels x 1, places
# to eat and drink x 1, named shops x 0.5; and the street photos Mapillary has there (one query, at most 2,000: whether
# corrections are possible). How much of each circle the detailed area already covers (Import/istanbul/index.json) and
# whether the terrain grid reaches it (dem.json) are given beside.
# Run inside electro-v2:
#   set -a; . ~/.config/electro/keys.env; set +a
#   uv run --with osmium --with shapely python ../electro-unreal/Tools/rank_districts.py data/istanbul/raw/Istanbul.osm.pbf
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

import osmium
from shapely import STRtree
from shapely.geometry import Point, box
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = 800.0
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
# the candidates: Istanbul's well-known districts and quarters (centre: the main square, pier or street)
CANDIDATES = [
    ("Sultanahmet", 28.9768, 41.0058), ("Eminönü", 28.9727, 41.0170), ("Kapalıçarşı ve Beyazıt", 28.9670, 41.0105),
    ("Süleymaniye", 28.9640, 41.0160), ("Karaköy", 28.9765, 41.0225), ("Galata", 28.9742, 41.0258),
    ("Kumkapı", 28.9640, 41.0035), ("Laleli ve Aksaray", 28.9530, 41.0095), ("Fatih Camii ve Çarşamba", 28.9495, 41.0195),
    ("Balat ve Fener", 28.9495, 41.0295), ("Eyüp Sultan", 28.9340, 41.0475), ("Kasımpaşa", 28.9660, 41.0380),
    ("Hasköy", 28.9510, 41.0420), ("Kadıköy çarşı", 29.0255, 40.9905), ("Moda", 29.0275, 40.9835),
    ("Üsküdar", 29.0150, 41.0265), ("Kuzguncuk", 29.0320, 41.0360), ("Beylerbeyi", 29.0455, 41.0445),
    ("Çengelköy", 29.0510, 41.0510), ("Arnavutköy", 29.0395, 41.0680), ("Bebek", 29.0435, 41.0770),
    ("Rumelihisarı", 29.0565, 41.0850), ("Emirgan", 29.0555, 41.1065), ("İstinye", 29.0565, 41.1140),
    ("Kurtuluş ve Feriköy", 28.9830, 41.0560), ("Bakırköy", 28.8730, 40.9800), ("Yeşilköy", 28.8250, 40.9620),
    ("Zeytinburnu", 28.9060, 40.9900), ("Samatya", 28.9330, 41.0020), ("Caddebostan", 29.0660, 40.9650),
]
SIGHT = {"attraction", "museum", "viewpoint", "gallery"}
EAT = {"restaurant", "cafe", "bar", "pub", "fast_food", "ice_cream"}


def xy(lon, lat):
    return (lon - LON0) * KX, (LAT0 - lat) * KY


class Pois(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.p = []  # (x, y, weight, kind)

    def add(self, t, lon, lat):
        w, k = 0.0, None
        if t.get("tourism") in SIGHT or "historic" in t:
            w, k = 3.0, "sight"
        elif t.get("tourism") in ("hotel", "hostel", "guest_house"):
            w, k = 1.0, "hotel"
        elif t.get("amenity") in EAT:
            w, k = 1.0, "eat"
        elif "shop" in t and "name" in t:
            w, k = .5, "shop"
        if w:
            self.p.append((*xy(lon, lat), w, k))

    def node(self, n):
        if n.tags:
            self.add(n.tags, n.location.lon, n.location.lat)

    def way(self, w):
        if not w.tags or not ("tourism" in w.tags or "historic" in w.tags):
            return
        try:
            pts = [(n.lon, n.lat) for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        self.add(w.tags, sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def photos(lon, lat):
    tok = os.environ.get("MAPILLARY_TOKEN")
    if not tok:
        return None
    d = .004
    q = urllib.parse.urlencode({"access_token": tok, "fields": "id", "bbox": f"{lon - d},{lat - d},{lon + d},{lat + d}", "limit": 2000})
    for _ in range(3):
        try:
            return len(json.load(urllib.request.urlopen("https://graph.mapillary.com/images?" + q, timeout=90))["data"])
        except (urllib.error.URLError, TimeoutError):
            pass
    return None


h = Pois()
h.apply_file(sys.argv[1], locations=True)
tree = STRtree([Point(x, y) for x, y, _, _ in h.p])
index = json.load(open(os.path.join(HERE, "Import", "istanbul", "index.json")))
T = index["tile_m"]
done = unary_union([box(s["ue"][0] / 100 - T / 2, s["ue"][1] / 100 - T / 2, s["ue"][0] / 100 + T / 2, s["ue"][1] / 100 + T / 2)
                    for s in index["squares"]])
dem = json.load(open(os.path.join(HERE, "..", "electro-web", "istanbul", "offline", "dem.json")))
dem_e, dem_s = dem["w"] + dem["cols"] * dem["step"], dem["n"] - dem["rows"] * dem["step"]
rows = []
for name, lon, lat in CANDIDATES:
    c = Point(*xy(lon, lat)).buffer(R)
    cnt = {"sight": 0, "hotel": 0, "eat": 0, "shop": 0}
    score = 0.0
    for i in tree.query(c, predicate="contains"):
        _, _, w, k = h.p[i]
        cnt[k] += 1
        score += w
    covered = c.intersection(done).area / c.area
    in_dem = dem["w"] <= lon - .012 and lon + .012 <= dem_e and dem_s <= lat - .009 and lat + .009 <= dem["n"]
    rows.append({"name": name, "lon": lon, "lat": lat, "score": round(score), **cnt, "covered": round(covered, 2),
                 "terrain": in_dem, "photos": photos(lon, lat)})
rows.sort(key=lambda r: -r["score"])
json.dump(rows, open(os.path.join(HERE, "data", "districts.json"), "w"), indent=1, ensure_ascii=False)
for i, r in enumerate(rows, 1):
    print(f"{i:2d} {r['name']:26s} {r['score']:5d}  sight {r['sight']:4d} hotel {r['hotel']:4d} eat {r['eat']:4d} shop {r['shop']:4d}"
          f"  covered {r['covered']:.0%}  terrain {'yes' if r['terrain'] else 'NO '}  photos {r['photos']}")
