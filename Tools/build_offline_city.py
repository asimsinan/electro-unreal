# Istanbul's offline city (istanbul.html "offline" base, electro-v2 U34): our own 3D Tiles of the delivery area built from
# OpenStreetMap (ODbL 1.0), sharp up close where the aerial photo is a blur, served from this site with no tile service.
# Area: the customer box, a corridor along the plan's routes and the depot's surroundings. Content of each 400 m square:
#   roads      ribbons along the OSM lines, widths from the class or the lane count, asphalt with lane markings
#   pavements  the band round the roads, less the roads and the buildings, in paving
#   buildings  footprints raised to the OSM height or floor count (a default by type otherwise), a ground floor of shops
#              or windows and plastered upper floors with windows, tinted per building; flat roofs (tiles on houses)
#   green      parks, gardens, grass and woods, draped on the terrain, with trees (OSM tree points and scattered in parks)
# Heights come from the terrain grid of build_city_dem.py (the page builds its terrain from the same grid). Textures are
# drawn here and shared by all squares (tex/). Writes <out>/tileset.json, <out>/tiles/*.glb and <out>/tex/*.png.
# With UNREAL_OUT=<dir> it writes the desktop game's city instead (squares/, far/, props/, tex/, index.json, street.json):
# that is how this repository uses it, through Tools/build_city.sh (inputs from Tools/fetch_city_inputs.py).
# Source: written for the web scene (electro-web/src/build_offline_city.py); brought here unchanged but for the texture
# folder (U89.5).
import hashlib
import io
import json
import math
import os
import re
import struct
import sys
from collections import defaultdict
from pathlib import Path

import mapbox_earcut as earcut
import numpy as np
import osmium
from PIL import Image, ImageDraw, ImageFilter
from shapely import STRtree, affinity, box, prepare, unary_union
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import nearest_points

PBF, WEB = Path(sys.argv[1]), Path(sys.argv[2])
OUT = WEB / "offline"
CUSTOMER_BOX = (41.030, 28.975, 41.085, 29.040)  # as data/demo/cities.py (south, west, north, east)
TILE, CORRIDOR, DEPOT_R = 400.0, 150.0, 500.0  # m
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))


def xy(lon, lat):
    return (lon - LON0) * KX, (lat - LAT0) * KY


def ll(x, y):
    return LON0 + x / KX, LAT0 + y / KY


def h32(s):
    return int(hashlib.sha256(str(s).encode()).hexdigest()[:8], 16)


# ---------------------------------------------------------------- terrain (the grid of build_city_dem.py)
dem_meta = json.loads((OUT / "dem.json").read_text())
_a = np.asarray(Image.open(OUT / "dem.png").convert("RGB"), dtype=np.float64)
DEM = _a[..., 0] * 256 + _a[..., 1] + _a[..., 2] / 256 - 32768


def elev(lon, lat):
    c = (np.asarray(lon) - dem_meta["w"]) / dem_meta["step"]
    r = (dem_meta["n"] - np.asarray(lat)) / dem_meta["step"]
    c0 = np.clip(np.floor(c).astype(int), 0, dem_meta["cols"] - 2)
    r0 = np.clip(np.floor(r).astype(int), 0, dem_meta["rows"] - 2)
    fc, fr = np.clip(c - c0, 0, 1), np.clip(r - r0, 0, 1)
    top = DEM[r0, c0] * (1 - fc) + DEM[r0, c0 + 1] * fc
    bot = DEM[r0 + 1, c0] * (1 - fc) + DEM[r0 + 1, c0 + 1] * fc
    return top * (1 - fr) + bot * fr


def elev_xy(x, y):
    lon, lat = ll(np.asarray(x), np.asarray(y))
    return elev(lon, lat)


# ---------------------------------------------------------------- the area
def decode6(s):
    out, i, lat, lon = [], 0, 0, 0
    while i < len(s):
        for k in (0, 1):
            r, sh = 0, 0
            while True:
                b = ord(s[i]) - 63
                i += 1
                r |= (b & 31) << sh
                sh += 5
                if b < 32:
                    break
            d = ~(r >> 1) if r & 1 else r >> 1
            if k:
                lon += d
            else:
                lat += d
        out.append((lon / 1e6, lat / 1e6))
    return out


geo = json.loads((WEB / "istanbul120.geo.json").read_text())
data = json.loads((WEB / "istanbul120.json").read_text())
lines = [LineString([xy(*p) for p in decode6(g)]) for v in geo["full"] for g in v if g and len(decode6(g)) > 1]
depot = next(n for n in data["nodes"] if n["k"] == "d")
s_, w_, n_, e_ = CUSTOMER_BOX
# electro-v2 U55: the desktop world's detailed area grows district by district, by popularity (electro-unreal
# Tools/rank_districts.py); U55_PHASES=<n>: the first n phases' boxes (W, S, E, N) join it (the web's city unchanged)
U55_BOXES = [
    (28.958, 41.000, 28.986, 41.023),  # 1 the historic peninsula's core: Kapalıçarşı, Beyazıt, Sultanahmet, Eminönü, Süleymaniye
    (28.940, 41.000, 28.958, 41.020),  # 2 Laleli, Aksaray and Kumkapı's west (Kumkapı itself is in 1)
    (29.016, 40.976, 29.037, 40.998),  # 3 Kadıköy's market and Moda (800 m round each; the terrain grid south to 40.965)
    (28.964, 41.019, 28.988, 41.032),  # 4 Galata and Karaköy (800 m round each; before, only the routes' corridors)
    (28.940, 41.012, 28.959, 41.036),  # 5 Fatih Camii, Çarşamba, Balat and Fener (800 m round each, to the Golden Horn)
    (28.9235, 40.9948, 28.9425, 41.0092),  # 6 Samatya (800 m round its centre, to the Marmara shore)
    (28.8965, 40.9828, 28.9155, 40.9972),  # 7 Zeytinburnu (800 m round its centre)
    (28.8155, 40.9548, 28.8345, 40.9692),  # 8 Yeşilköy (800 m round its centre; the terrain grid south to 40.950)
    (28.8635, 40.9728, 28.8825, 40.9872),  # 9 Bakırköy (800 m round its centre)
    (29.0534, 40.9598, 29.0724, 40.9742),  # 10 Caddebostan (800 m round its centre, to the Marmara shore; the terrain grid east to 29.10)
    (29.0056, 41.0193, 29.0246, 41.0337),  # 11 Üsküdar (800 m round its centre)
    (29.0370, 41.0346, 29.0633, 41.0581),  # 12 Beylerbeyi and Çengelköy (from the palace to Çengelköy's quay)
    (28.9232, 41.0406, 28.9422, 41.0550),  # 13 Eyüp Sultan (800 m round its centre)
    (28.9444, 41.0359, 28.9634, 41.0503),  # 14 Hasköy (800 m round its centre)
    (28.9556, 41.0278, 28.9746, 41.0422),  # 15 Kasımpaşa (800 m round its centre)
    (29.0470, 41.0810, 29.0660, 41.1223),  # 16 Rumelihisarı, Emirgan and İstinye (the shore and its slopes; the terrain grid north to 41.125)
    (29.0300, 40.9600, 29.0534, 40.9800),  # 17 Fenerbahçe, Kalamış and Feneryolu (Bağdat Caddesi's west, to Caddebostan's box)
    (29.0724, 40.9505, 29.0990, 40.9700),  # 18 Suadiye and Bostancı (Bağdat Caddesi's east; the terrain grid south to 40.950, east to 29.10)
    (29.0080, 41.0880, 29.0320, 41.1180),  # 19 Maslak (its towers and Büyükdere Caddesi north of Levent)
    (29.0400, 41.1500, 29.0800, 41.1840),  # 20 Sarıyer's market and shore to Rumeli Kavağı's south (the terrain grid north to 41.185, U55.14)
    (29.0800, 40.8680, 29.1050, 40.8860),  # 21 Heybeliada (the grid south to 40.85, east to 29.14)
    (29.1000, 40.8520, 29.1380, 40.8800),  # 22 Büyükada's north half, its pier and market (the grid's south edge at 40.85)
]
U55_N = int(os.environ.get("U55_PHASES", "0")) if os.environ.get("UNREAL_OUT") else 0
AREA = unary_union(
    [box(*xy(w_, s_), *xy(e_, n_)), unary_union(lines).buffer(CORRIDOR), Point(xy(depot["lon"], depot["lat"])).buffer(DEPOT_R)]
    + [box(*xy(w, s), *xy(e, n)) for w, s, e, n in U55_BOXES[:U55_N]]
)
AX0, AY0, AX1, AY1 = AREA.bounds
SW, NE = ll(AX0 - 100, AY0 - 100), ll(AX1 + 100, AY1 + 100)  # (lon, lat) corners of the area, for reading

# ---------------------------------------------------------------- OSM
ROAD_W = {"motorway": 11.0, "trunk": 10.0, "primary": 9.0, "secondary": 8.0, "tertiary": 7.0, "unclassified": 6.0,
          "residential": 6.0, "living_street": 5.0, "service": 4.0, "pedestrian": 6.0}
for k in ("motorway", "trunk", "primary", "secondary", "tertiary"):
    ROAD_W[k + "_link"] = 6.5
GRANITE_WAYS = {485070951}
# U83.4: pedestrian squares (OSM areas) paved in the same granite: Taksim Meydanı (relation 4473230, paving_stones); the
# monument's four lawns (landuse=grass 492585963-66) stay green, cut out of it
PLAZA_IDS = {4473230}
# U83.5: İstiklal's own pedestrian area (way 485068606, the avenue wall to wall, 15,262 m2): the ribbon round its line left
# bare ground (the terrain's grass) between it and the buildings, as at 1,016 m from Taksim
PLAZA_WAYS = {485068606}
# U83.5: İstiklal's line (its 15 m granite band, level across at the line's own height) not drawn: across the avenue the
# ground falls up to 3 m (towards Cihangir) and its uphill edge sank 0.6 m under the terrain, the green strip at 1,016 m;
# its pedestrian area above (wall to wall) is draped on the ground in its place
DRAPED_WAYS = {485070951}
LIFT = {"motorway": .34, "trunk": .32, "primary": .30, "secondary": .28, "tertiary": .26}
WALK = {"primary", "secondary", "tertiary", "unclassified", "residential", "living_street", "pedestrian"}
# (U59: an ordered tuple, not a set: an area with two of these tags took whichever came first in the set's order, which
# Python's string hashing changes from run to run; parks and woods get trees, grass none: 837 trees came and went)
GREEN = (("leisure", "park"), ("leisure", "garden"), ("landuse", "grass"), ("landuse", "recreation_ground"),
         ("landuse", "village_green"), ("natural", "wood"), ("landuse", "forest"), ("natural", "scrub"), ("leisure", "pitch"),
         ("landuse", "cemetery"))


def num(v):
    m = re.match(r"\s*([0-9]+(?:[.,][0-9]+)?)", v or "")
    return float(m.group(1).replace(",", ".")) if m else None


def layer_of(t):
    """OSM's layer, signed (num() reads no sign): -1 below the ground."""
    m = re.match(r"\s*([+-]?[0-9]+)", t.get("layer") or "")
    return int(m.group(1)) if m else 0


def is_minaret(t):
    return t.get("building") == "minaret" or t.get("man_made") == "minaret" or t.get("tower:type") == "minaret"


class OSM(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.roads, self.buildings, self.green, self.trees, self.minarets = [], [], [], [], []
        self.plazas = []
        self.ist_area = []  # (U88.2: İstiklal's own area, PLAZA_WAYS)

    def inside(self, lon, lat):
        return SW[0] < lon < NE[0] and SW[1] < lat < NE[1]

    def node(self, n):
        if n.tags.get("natural") == "tree" and self.inside(n.location.lon, n.location.lat):
            self.trees.append(xy(n.location.lon, n.location.lat))
        if is_minaret(n.tags) and self.inside(n.location.lon, n.location.lat):
            self.minarets.append({"xy": xy(n.location.lon, n.location.lat), "r": 1.6, "height": num(n.tags.get("height"))})

    def way(self, w):
        hw = w.tags.get("highway")
        if hw not in ROAD_W or w.tags.get("tunnel") in ("yes", "building_passage") or w.tags.get("area") == "yes":
            return
        try:
            pts = [(n.lon, n.lat) for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        if not any(self.inside(*p) for p in pts):
            return
        lanes = num(w.tags.get("lanes"))
        oneway = w.tags.get("oneway") in ("yes", "1", "-1") or hw in ("motorway", "motorway_link")
        width = num(w.tags.get("width")) or (max(lanes, 1) * (3.4 if hw in ("motorway", "trunk") else 3.1) if lanes else ROAD_W[hw])
        self.roads.append({"id": w.id, "hw": hw, "w": min(max(width, 3.0), 24.0), "lanes": int(lanes or (1 if oneway else 2)),
                           "oneway": oneway, "bridge": w.tags.get("bridge") not in (None, "no"),
                           "layer": num(w.tags.get("layer")) or 0, "surface": w.tags.get("surface", ""),
                           "xy": [xy(*p) for p in pts]})

    def area(self, a):
        t = a.tags
        b = t.get("building")
        g = next(((k, v) for k, v in GREEN if t.get(k) == v), None)
        plaza = (a.orig_id() in PLAZA_IDS and not a.from_way()) or (a.orig_id() in PLAZA_WAYS and a.from_way())
        if not plaza and not b and not g and not is_minaret(t) and not t.get("building:part"):
            return
        try:
            polys = []
            for outer in a.outer_rings():
                o = [xy(n.lon, n.lat) for n in outer]
                holes = [[xy(n.lon, n.lat) for n in inner] for inner in a.inner_rings(outer)]
                if len(o) >= 4:
                    polys.append(Polygon(o, [h for h in holes if len(h) >= 4]))
        except osmium.InvalidLocationError:
            return
        if not polys:
            return
        shape = unary_union([p.buffer(0) for p in polys])
        if shape.is_empty or not shape.intersects(AREA):
            return
        if plaza:
            self.plazas.append(shape)
            if a.orig_id() in PLAZA_WAYS and a.from_way():
                self.ist_area.append(shape)
            return
        part = t.get("building:part")
        if part and part != "no" and not is_minaret(t):  # Simple 3D Buildings (U50.2b): a part with its own heights and roof
            self.buildings.append({"id": a.orig_id() + 10 ** 12, "type": t.get("building") or "part", "levels": num(t.get("building:levels")),
                                   "height": num(t.get("height")), "min_height": num(t.get("min_height")) or ((num(t.get("building:min_level")) or 0) * 3.0),
                                   "roof_shape": t.get("roof:shape"), "roof_height": num(t.get("roof:height")), "colour": t.get("building:colour"),
                                   "roof_colour": t.get("roof:colour"), "name": t.get("name") or "", "shape": shape, "part": True,
                                   "mosque": False, "shop": False, "under": t.get("location") == "underground", "layer": layer_of(t)})
            return
        if is_minaret(t):  # a minaret drawn as a small footprint: a tower of its own (U50.2b), not a building
            c = shape.centroid
            self.minarets.append({"xy": (c.x, c.y), "r": max(1.2, min(2.6, math.sqrt(shape.area / math.pi))), "height": num(t.get("height"))})
        elif b:
            lv, ht = num(t.get("building:levels")), num(t.get("height"))
            mosque = b == "mosque" or (t.get("amenity") == "place_of_worship" and t.get("religion") == "muslim")
            self.buildings.append({"id": a.orig_id(), "type": b, "levels": lv, "height": ht, "shape": shape, "mosque": mosque,
                                   "shop": bool(t.get("shop") or (t.get("amenity") and not mosque)), "name": t.get("name") or "",
                                   "colour": t.get("building:colour"), "roof_colour": t.get("roof:colour"), "roof_shape": t.get("roof:shape"),
                                   "roof_height": num(t.get("roof:height")), "min_height": num(t.get("min_height")),
                                   "under": t.get("location") == "underground", "layer": layer_of(t)})
        else:
            self.green.append({"kind": g[1], "shape": shape})


print("reading OSM ...", flush=True)
osm = OSM()
osm.apply_file(str(PBF), locations=True)
# known buildings OSM leaves short of what the city needs (the yürütücü, 2026-11-13: "taksim cumhuriyet anıtının yanında cami
# var ama sen onu cami olarak modellememişsin"). Taksim Camii (2021; Şefik Birkiye, Selim Dalaman): the prayer hall's walls
# 20.7 m, its main dome 24.5 m across, two minarets of 64.8 m (the architect's figures, timeturk.com; news give 61 m and
# 28 m). U83 (the yürütücü's walk from Taksim to Tünel, 2026-11-13, and Mapillary's point clouds round the mosque): OSM's
# outline is the whole complex, not the hall. The hall is about 25 x 34 m round OSM's 24 m circle (its axis 3.7 degrees
# east of north); the minarets stand just off its west corners, 38 m apart (four reconstructions agree within 3 m: their
# points over 45 m); half-size domes (13 m, OSM's two smaller circles) on lower wings north and south; the rest of the
# outline a 7 m stone terrace with rows of small domes (the porticoes), four domed turrets at the hall's corners. OSM's
# three circles (building:part) are left out. The Cumhuriyet Sanat Galerisi beside it: one storey (about 6.5 m; OSM gives
# none, the mahalle's shares had made it a tower), in the rough grey stone of the video's long wall along the square.
def _tk(u, v):  # metres across and along the hall's axis from the main dome's centre -> the builder's metres
    a = math.radians(3.7)
    dx, dy = u * math.cos(a) + v * math.sin(a), -u * math.sin(a) + v * math.cos(a)
    return xy(28.9842 + (dx - 13.0) / (111320 * math.cos(math.radians(41.037))), 41.0368 + (dy + 20.0) / 111320)


_TK_HALL = Polygon([_tk(u, v) for u, v in ((-12.5, -17), (12.5, -17), (12.5, 17), (-12.5, 17))])
_TK_WINGS = [Polygon([_tk(uc + du, vc + dv) for du, dv in ((-7.5, -6.5), (7.5, -6.5), (7.5, 6.5), (-7.5, 6.5))]) for uc, vc in ((1.4, 24.6), (1.4, -30.0))]
MOSQUE_FIX = {865322627: {"wall": 7.0, "no_dome": True}, 8653226271: {"wall": 20.7, "dome_d": 24.5},
              8653226272: {"wall": 12.0, "dome_d": 13.0}, 8653226273: {"wall": 12.0, "dome_d": 13.0}}
BUILDING_FIX = {112676073: {"levels": 1, "height": 6.5, "stone": (196, 192, 182, 255)}}
_tk_drop = {1088140589 + 10 ** 12, 1088140590 + 10 ** 12, 1088140591 + 10 ** 12}
osm.buildings = [b for b in osm.buildings if b["id"] not in _tk_drop]
for _b in osm.buildings:
    _b.update(BUILDING_FIX.get(_b["id"], {}))
    if _b["id"] == 865322627:
        _base = _b["shape"]
        _ring = _base.buffer(-3.0).exterior
        _keep = unary_union([_TK_HALL] + _TK_WINGS).buffer(2.0)
        _b["small_domes"] = [(p.x, p.y, 2.0) for p in (_ring.interpolate(d) for d in np.arange(0, _ring.length, 6.5)) if not _keep.contains(p)]
for _i, _shp in enumerate([_TK_HALL] + _TK_WINGS):
    osm.buildings.append({"id": 8653226271 + _i, "type": "mosque", "levels": None, "height": None, "shape": _shp, "mosque": True,
                          "shop": False, "name": "Taksim Camii", "colour": None, "roof_colour": None, "roof_shape": None,
                          "roof_height": None, "min_height": None, "under": False, "layer": 0,
                          "turrets": [_tk(u, v) for u in (-12.5, 12.5) for v in (-17, 17)] if _i == 0 else []})
osm.minarets += [{"xy": _tk(-11.3, -19.2), "r": 2.0, "height": 64.8}, {"xy": _tk(-11.3, 19.2), "r": 2.0, "height": 64.8}]
print(len(osm.roads), "roads,", len(osm.buildings), "buildings,", len(osm.green), "green areas,", len(osm.trees), "trees", flush=True)
# the landmarks the desktop world models itself (electro-unreal make_landmarks.py, U50.2b): OSM's buildings there are left
# out, in the detailed squares and the city's edge alike (lon, lat, radius m)
LANDMARK_SITES = [(28.974155, 41.025658, 14.0), (29.004167, 41.021111, 30.0), (28.980175, 41.008583, 48.0), (28.976814, 41.005410, 38.0),
                  (28.963965, 41.016047, 36.0), (28.969354, 41.017318, 26.0)]  # Galata, Kız Kulesi, Ayasofya, Sultanahmet, Süleymaniye, Yeni Cami
# the web's city with the same models (LANDMARKS=1, cityplay.js places them): the same sites left out, the bridge's ramps
LANDMARKS_ON = bool(os.environ.get("UNREAL_OUT") or os.environ.get("LANDMARKS"))
LANDMARK_AREA = unary_union([Point(*xy(lo, la)).buffer(r) for lo, la, r in LANDMARK_SITES]) if LANDMARKS_ON else Polygon()
# U81.4: İstiklal's landmarks modelled on their own footprints (electro-unreal make_istiklal_landmarks.py): Narmanlı Han,
# Çiçek Pasajı, Sent Antuan
LANDMARK_WAYS = {1125690996, 1091725307, 112619334} if LANDMARKS_ON else set()
osm.buildings = [b for b in osm.buildings if AREA.contains(b["shape"].representative_point())
                 and not LANDMARK_AREA.contains(b["shape"].representative_point()) and b["id"] not in LANDMARK_WAYS]
# U60: what is under the ground (metro stations, car parks, passages: location=underground) not built on it; a van's
# route went through Osmanbey's station in the middle of Halaskargazi Caddesi
_n = len(osm.buildings)
osm.buildings = [b for b in osm.buildings if not b.get("under")]
print(_n - len(osm.buildings), "underground buildings left out (U60)", flush=True)

# the storeys of the buildings OSM gives none for (95.6 % here), from the real shares of their mahalle: İBB Açık Veri,
# "Mahalle Bazlı Bina Sayıları" 2017 (MAKS: 1-4, 5-9, 9-19 storeys), joined by electro-unreal make_floors.py
# (MAHALLE_FLOORS=its json). Within a mahalle the buildings are ranked by footprint (70 %) and chance (30 %), and the
# shares handed out down the ranking: the larger the taller. Houses, sheds, garages, industry keep their own defaults.
MAHALLE_FLOORS = os.environ.get("MAHALLE_FLOORS")
LOW_TYPES = {"house", "detached", "semidetached_house", "bungalow", "hut", "shed", "garage", "garages", "kiosk", "industrial", "warehouse",
             "service", "roof", "construction", "mosque", "church", "greenhouse"}
STOREY_W = ({1: 1, 2: 3, 3: 4, 4: 4}, {5: 4, 6: 4, 7: 3, 8: 2, 9: 1}, {10: 5, 11: 4, 12: 4, 13: 3, 14: 2, 15: 2, 16: 1, 17: 1, 18: 1, 19: 1})


def _storeys_by_share(items, bins, salt):
    """items: [(key, footprint m2)]; returns {key: storeys} following the shares bins of 1-4, 5-9, 10-19."""
    if not items or sum(bins) <= 0:
        return {}
    areas = sorted(a for _, a in items)
    rank = {k: (np.searchsorted(areas, a) + .5) / len(areas) for k, a in items}
    score = sorted(items, key=lambda it: .7 * rank[it[0]] + .3 * (h32(f"{salt}:{it[0]}") % 1000) / 1000)
    cum = np.cumsum(bins) / sum(bins)
    out = {}
    for i, (k, _) in enumerate(score):
        f = (i + .5) / len(score)
        band = STOREY_W[int(np.searchsorted(cum, f))] if f < 1 else STOREY_W[2]
        j = h32(f"{salt}:{k}:s") % sum(band.values())
        for n_, w in band.items():
            j -= w
            if j < 0:
                out[k] = n_
                break
    return out


MAH = []
if MAHALLE_FLOORS and os.path.exists(MAHALLE_FLOORS):
    from shapely import wkt as _wkt
    from shapely.ops import transform as _transform
    for m_ in json.loads(Path(MAHALLE_FLOORS).read_text()):
        MAH.append((_transform(lambda lo, la, z=None: xy(lo, la), _wkt.loads(m_["wkt"])), m_["bins"], m_["name"]))
    MAH_TREE = STRtree([g for g, _, _ in MAH])
    groups = defaultdict(list)
    for b in osm.buildings:
        if b["height"] or b["levels"] or b.get("part") or b["type"] in LOW_TYPES or b.get("mosque"):
            continue
        hit = MAH_TREE.query(b["shape"].representative_point(), predicate="within")
        if len(hit):
            groups[int(hit[0])].append(b)
    given = 0
    for gi, bl in groups.items():
        picks = _storeys_by_share([(b["id"], b["shape"].area) for b in bl], MAH[gi][1], MAH[gi][2])
        for b in bl:
            if b["id"] in picks:
                b["levels"] = picks[b["id"]]
                given += 1
    print("storeys from İBB's mahalle shares:", given, "buildings in", len(groups), "mahalle", flush=True)
# U54.6: corrections per building read by eye from Mapillary's street photos (CC BY-SA 4.0) of the façade kit's trial box
# (KIT_FIXES=<json>: {OSM id: {"n": storeys, "type": apt | lev | wood | modern, "shop": bool, "colour": "#rrggbb"}}):
# the storeys counted to the roof replace OSM's or the mahalle's. U82.2a: on İstiklal also, where a photo shows them,
# "floor" and "ground" (a storey's and the ground floor's height, m), "bays" (the upper storeys' window columns across
# the avenue's wall), "trim" ("#rrggbb": cornices, hoods, sills), "balcony" (none | iron | stone: the first storey's),
# "cumba" (bool: a bay window) and "arch" (bool: arched window heads); what is missing stays as before
KIT_FIXES = {}
if os.environ.get("KIT_FIXES") and os.path.exists(os.environ["KIT_FIXES"]):
    KIT_FIXES = {int(k): v for k, v in json.loads(Path(os.environ["KIT_FIXES"]).read_text()).items()}
    _nf = 0
    for b in osm.buildings:
        if KIT_FIXES.get(b["id"], {}).get("n"):
            b["levels"], b["height"] = KIT_FIXES[b["id"]]["n"], None
            _nf += 1
    print("corrections from street photos:", len(KIT_FIXES), "buildings,", _nf, "storeys", flush=True)
_parts = [b for b in osm.buildings if b.get("part")]
if _parts:  # an outline covered by its parts (OSM's Simple 3D Buildings): the parts are drawn instead
    _pt = STRtree([b["shape"] for b in _parts])
    for b in osm.buildings:
        if not b.get("part"):
            cov = sum(_parts[i]["shape"].intersection(b["shape"]).area for i in _pt.query(b["shape"]))
            b["outline_only"] = cov > .4 * b["shape"].area
    print(len(_parts), "building parts,", sum(1 for b in osm.buildings if b.get("outline_only")), "outlines drawn as their parts", flush=True)
COLOURS = {"white": (240, 238, 232), "beige": (226, 210, 180), "cream": (238, 228, 200), "grey": (160, 160, 158), "gray": (160, 160, 158),
           "lightgrey": (200, 200, 198), "darkgrey": (90, 90, 92), "red": (170, 60, 50), "brown": (130, 90, 62), "yellow": (226, 196, 110),
           "orange": (210, 130, 70), "pink": (226, 176, 170), "blue": (90, 120, 170), "green": (100, 140, 100), "black": (40, 40, 40),
           "silver": (190, 192, 196), "tan": (210, 180, 140), "maroon": (120, 40, 40), "gold": (210, 170, 80)}


def osm_colour(c):
    if not c:
        return None
    c = c.strip().lower().replace(" ", "")
    if c.startswith("#") and len(c) in (4, 7):
        h = c[1:] if len(c) == 7 else "".join(ch * 2 for ch in c[1:])
        try:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            return None
    return COLOURS.get(c)
osm.green = [{**g, "shape": g["shape"].intersection(AREA)} for g in osm.green]


# ---------------------------------------------------------------- textures (U43: photographs, CC0 from ambientCG)
# The ground and roof materials are photographs (ambientCG, CC0: Asphalt023S, PavingStones111, PavingStones070, Grass001,
# RoofingTiles014A, Concrete034), the facades a plaster photograph (Plaster003, Plaster007) with the windows drawn on it
# as on Istanbul's apartment blocks: white frames, a roller-shutter box above, a stone sill, glass with the sky in it
# and curtains behind. The zips are kept in src/.acg_cache (not deployed); the textures written to tex/ as JPEG.
ACG = Path(os.environ.get("ACG_CACHE") or Path(__file__).resolve().parents[1] / "Import" / "in" / "acg")


def acg(asset, size=1024):
    import zipfile
    with zipfile.ZipFile(ACG / f"{asset}_1K-JPG.zip") as z:
        name = next(n for n in z.namelist() if n.endswith("_Color.jpg"))
        img = Image.open(io.BytesIO(z.read(name))).convert("RGB")
    return img.resize((size, size), Image.LANCZOS)


def textures():
    T = OUT / "tex"
    T.mkdir(parents=True, exist_ok=True)
    for old in T.glob("*.png"):
        old.unlink()
    for name, asset, gain in (("asphalt", "Asphalt023S", 0.82), ("paving", "PavingStones111", 1.0), ("cobble", "PavingStones070", 0.95),
                              ("grass", "Grass001", 1.0), ("roof_tile", "RoofingTiles014A", 1.0), ("roof_flat", "Concrete034", 1.3)):
        img = acg(asset)
        if gain != 1.0:
            img = Image.eval(img, lambda v, g=gain: int(v * g))
        img.save(T / f"{name}.jpg", quality=84)
    rng = np.random.default_rng(11)
    plaster = [acg("Plaster003", 512), acg("Plaster007", 512)]
    for k, img in enumerate(plaster):  # light and neutral, so that the vertex tint gives the colour
        a = np.asarray(img, dtype=np.float64)
        a = a / a.mean(axis=(0, 1)) * 238
        plaster[k] = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))

    def window(d, x0, y0, x1, y1, shutter=0.0, curtain=0.0, door=False):
        """A window (or balcony door) in pixels: shutter box above, white frame with a mullion, glass, curtain, sill."""
        d.rectangle([x0 - 8, y0 - 46, x1 + 8, y0 - 6], fill=(236, 236, 230))  # roller-shutter box
        d.line([x0 - 8, y0 - 6, x1 + 8, y0 - 6], fill=(190, 190, 184), width=3)
        d.rectangle([x0, y0, x1, y1], fill=(246, 246, 242))  # frame
        gx0, gy0, gx1, gy1 = x0 + 10, y0 + 10, x1 - 10, y1 - 10
        for y in range(gy0, gy1):  # glass: the sky reflected at the top, darker below
            f = (y - gy0) / max(gy1 - gy0, 1)
            d.line([gx0, y, gx1, y], fill=(int(150 - 85 * f), int(170 - 90 * f), int(186 - 88 * f)))
        if curtain:  # curtains behind the glass, light and warm
            cw = int((gx1 - gx0) * curtain / 2)
            d.rectangle([gx0, gy0, gx0 + cw, gy1], fill=(214, 204, 186))
            d.rectangle([gx1 - cw, gy0, gx1, gy1], fill=(206, 196, 178))
        if shutter:  # the roller shutter partly down
            sh = gy0 + int((gy1 - gy0) * shutter)
            d.rectangle([gx0, gy0, gx1, sh], fill=(212, 212, 206))
            for y in range(gy0, sh, 9):
                d.line([gx0, y, gx1, y], fill=(186, 186, 180))
        d.line([(x0 + x1) // 2, y0, (x0 + x1) // 2, y1], fill=(246, 246, 242), width=9)  # mullion
        if not door:
            d.rectangle([x0 - 16, y1, x1 + 16, y1 + 14], fill=(214, 208, 196))  # stone sill
            d.line([x0 - 16, y1 + 14, x1 + 16, y1 + 14], fill=(160, 154, 142), width=3)

    # upper floors: one window bay (3.0 m wide, a 3.0 m storey); a: window, b: balcony door, c: two narrow windows
    for name, kind in (("facade_a", "a"), ("facade_b", "b"), ("facade_c", "c")):
        img = plaster[0 if kind != "c" else 1].copy()
        d = ImageDraw.Draw(img)
        sh, cu = (rng.uniform(0, .5), rng.uniform(.2, .6))
        if kind == "a":
            window(d, 150, 150, 362, 400, shutter=sh, curtain=cu)
        elif kind == "b":
            window(d, 168, 120, 344, 500, shutter=sh * .4, curtain=cu, door=True)
            d.rectangle([140, 404, 372, 412], fill=(120, 124, 130))  # the balcony's rail, drawn (the 3D balcony is geometry)
        else:
            window(d, 92, 160, 232, 390, shutter=sh, curtain=cu)
            window(d, 280, 160, 420, 390, shutter=rng.uniform(0, .6), curtain=rng.uniform(.2, .6))
        d.rectangle([0, 500, 512, 512], fill=(206, 200, 188))  # floor band
        img.save(T / f"{name}.jpg", quality=86)
    # ground floor: shops (4.0 m bays, 3.6 m): a sign band in a colour, a glass front, a dark frame; and a plain ground floor
    for name, sign in (("shop_a", (164, 32, 38)), ("shop_b", (24, 66, 132)), ("shop_c", (34, 104, 64))):
        img = plaster[1].copy()
        d = ImageDraw.Draw(img)
        d.rectangle([0, 18, 512, 112], fill=sign)
        for k in range(int(rng.integers(5, 9))):  # lettering: light marks on the sign
            x = 60 + k * 50
            d.rectangle([x, 48, x + 32, 82], fill=(244, 240, 228))
        d.rectangle([24, 132, 488, 512], fill=(40, 44, 50))
        for y in range(144, 512):
            f = (y - 144) / 368
            d.line([36, y, 476, y], fill=(int(158 - 70 * f), int(172 - 70 * f), int(182 - 66 * f)))
        d.rectangle([250, 144, 262, 512], fill=(40, 44, 50))
        d.rectangle([300, 300, 460, 470], fill=(int(sign[0] * .5 + 100), int(sign[1] * .5 + 100), int(sign[2] * .5 + 100)))  # goods
        img.save(T / f"{name}.jpg", quality=86)
    img = plaster[1].copy()
    d = ImageDraw.Draw(img)
    d.rectangle([0, 456, 512, 512], fill=(150, 146, 136))  # stone plinth
    window(d, 170, 150, 342, 380, shutter=.3, curtain=.4)
    for x in range(178, 336, 22):
        d.line([x, 158, x, 372], fill=(54, 54, 58), width=4)  # window bars
    img.save(T / "ground.jpg", quality=86)


textures()
TEXV = {f.name: hashlib.md5(f.read_bytes()).hexdigest()[:8] for f in (OUT / "tex").glob("*.jpg")}  # ?v= on the URIs: cached for good

# ---------------------------------------------------------------- geometry, per 400 m square
MATS = {  # name: texture (None: vertex colour only)
    "asphalt": "asphalt.jpg", "paving": "paving.jpg", "cobble": "cobble.jpg", "grass": "grass.jpg", "roof_flat": "roof_flat.jpg",
    "roof_tile": "roof_tile.jpg", "facade_a": "facade_a.jpg", "facade_b": "facade_b.jpg", "facade_c": "facade_c.jpg",
    "shop_a": "shop_a.jpg", "shop_b": "shop_b.jpg", "shop_c": "shop_c.jpg", "ground": "ground.jpg", "kerb": "roof_flat.jpg",
    "marking": None, "solid": None, "prop": None,
    "c_wall": None, "c_roof": None, "c_road": None, "c_grass": None,  # the far version of a square (coarse()): colours only
    # U50.2b: the desktop world's façade styles, on the web drawn with the textures above
    "facade_d": "facade_a.jpg", "facade_e": "facade_c.jpg", "facade_f": "facade_b.jpg", "shop_d": "shop_a.jpg", "ground_a": "ground.jpg",
    "ground_b": "ground.jpg", "tower": "facade_c.jpg", "office": "facade_a.jpg", "stone": "ground.jpg", "lead": None, "palace": "facade_b.jpg",
    "plaster_kit": "ground.jpg",  # U54.4: the façade kit's painted plaster (its own Unreal material, M_PlasterKit)
    "shop_x": "shop_a.jpg",  # U79: the desktop world's shops by kind (one atlas, Unreal only)
    "granite": "paving.jpg",  # U83.3: İstiklal's own granite (the desktop world: not the sidewalks' scanned worn pavement)
}


class Mesh:
    def __init__(self):
        self.p, self.n, self.uv, self.c, self.i = [], [], [], [], []

    def tri(self, P, N, UV, C, idx):
        k = len(self.p)
        self.p += P
        self.n += N
        self.uv += UV
        self.c += C
        self.i += [k + j for j in idx]


tiles = defaultdict(lambda: defaultdict(Mesh))
key = lambda x, y: (int(math.floor(x / TILE)), int(math.floor(y / TILE)))  # noqa: E731


def ribbon(m, pts, hc, half, uw, vlen, col, lift, tilt=False):
    """A band of width 2 half along pts (x, y) at the centre heights hc (level across, or with tilt following the
    ground's cross slope: each edge as far over or under hc as the ground there is over or under the ground at pts), with
    mitred joints, u across (0..uw), v along (metres / vlen)."""
    pts, hc = np.asarray(pts, dtype=float), np.asarray(hc, dtype=float)
    seg = np.diff(pts, axis=0)
    L = np.linalg.norm(seg, axis=1)
    keep = np.concatenate([[True], L > .05])
    pts, hc = pts[keep], hc[keep]
    if len(pts) < 2:
        return
    seg = np.diff(pts, axis=0)
    L = np.linalg.norm(seg, axis=1)
    t = seg / L[:, None]
    nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
    off = np.zeros_like(pts)
    off[0], off[-1] = nrm[0], nrm[-1]
    for k in range(1, len(pts) - 1):
        mvec = nrm[k - 1] + nrm[k]
        ml = np.linalg.norm(mvec)
        if ml < 1e-6:
            off[k] = nrm[k]
            continue
        mvec /= ml
        off[k] = mvec / max(np.dot(mvec, nrm[k]), .5)
    left, right = pts + off * half, pts - off * half
    v = np.concatenate([[0], np.cumsum(L)]) / vlen
    hl = hr = hc + lift
    if tilt:  # U87.3: on a cross slope a level band sank under the ground at its uphill edge (0.6 m on İstiklal)
        gc = ground_h(pts)
        hl, hr = hc + lift + ground_h(left) - gc, hc + lift + ground_h(right) - gc
    P, UV = [], []
    for k in range(len(pts)):
        P += [(left[k, 0], left[k, 1], hl[k]), (right[k, 0], right[k, 1], hr[k])]
        UV += [(0.0, v[k]), (uw, v[k])]
    idx = []
    for k in range(len(pts) - 1):
        a = 2 * k
        idx += [a, a + 1, a + 2, a + 1, a + 3, a + 2]
    m.tri(P, [(0, 0, 1)] * len(P), UV, [col] * len(P), idx)


def densify(xy_list, step=10.0):
    out = [xy_list[0]]
    for a, b in zip(xy_list, xy_list[1:], strict=False):
        d = math.dist(a, b)
        n = max(1, int(d // step))
        out += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
    return out


def ground_h(arr):
    arr = np.asarray(arr, dtype=float)
    return elev_xy(arr[:, 0], arr[:, 1])


def upward(verts, tri):
    """earcut's winding follows the ring's; make every triangle counter-clockwise seen from above (facing up)."""
    t = np.asarray(tri, dtype=np.int64).reshape(-1, 3)
    if not len(t):
        return []
    a, b, c = verts[t[:, 0]], verts[t[:, 1]], verts[t[:, 2]]
    cw = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]) < 0
    t[cw] = t[cw][:, [0, 2, 1]]
    return t.flatten().tolist()


def flat_poly(m, poly, lift, scale, col, cell=14.0):
    """A polygon draped on the terrain: cut into cells so that it follows the ground, earcut per piece, uv = metres / scale."""
    x0, y0, x1, y1 = poly.bounds
    pieces = []
    for gx in np.arange(math.floor(x0 / cell) * cell, x1, cell):
        for gy in np.arange(math.floor(y0 / cell) * cell, y1, cell):
            c = box(gx, gy, gx + cell, gy + cell)
            if not poly.intersects(c):
                continue
            g = poly.intersection(c)
            pieces += [g] if isinstance(g, Polygon) else [q for q in getattr(g, "geoms", []) if isinstance(q, Polygon)]
    for q in pieces:
        if q.area < .2:
            continue
        rings = [np.asarray(q.exterior.coords)[:-1]] + [np.asarray(r.coords)[:-1] for r in q.interiors]
        verts = np.concatenate(rings)
        ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
        try:
            tri = upward(verts, earcut.triangulate_float64(verts, ends))
        except Exception:
            continue
        if len(tri) == 0:
            continue
        hz = ground_h(verts) + lift
        P = [(v[0], v[1], z) for v, z in zip(verts, hz, strict=True)]
        m.tri(P, [(0, 0, 1)] * len(P), [(v[0] / scale, v[1] / scale) for v in verts], [col] * len(P), list(tri))


# helpers for lines and boxes ----------------------------------------
def offset_line(pts, d):
    """The polyline pts (x, y) moved d m to its left (mitred)."""
    pts = np.asarray(pts, dtype=float)
    seg = np.diff(pts, axis=0)
    L = np.maximum(np.linalg.norm(seg, axis=1), 1e-9)
    t = seg / L[:, None]
    nrm = np.stack([-t[:, 1], t[:, 0]], axis=1)
    off = np.zeros_like(pts)
    off[0], off[-1] = nrm[0], nrm[-1]
    for k in range(1, len(pts) - 1):
        mvec = nrm[k - 1] + nrm[k]
        ml = np.linalg.norm(mvec)
        off[k] = nrm[k] if ml < 1e-6 else (mvec / ml) / max(np.dot(mvec / ml, nrm[k]), .5)
    return pts + off * d


def pieces(pts, hz, spans):
    """Sub-polylines of pts (with heights hz) between the distances of spans [(d0, d1), ...]."""
    pts, hz = np.asarray(pts, dtype=float), np.asarray(hz, dtype=float)
    cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    out = []
    for d0, d1 in spans:
        if d1 <= d0 or d0 >= cum[-1]:
            continue
        d1 = min(d1, cum[-1])
        ds = [d0] + [c for c in cum if d0 < c < d1] + [d1]
        out.append((np.stack([np.interp(ds, cum, pts[:, 0]), np.interp(ds, cum, pts[:, 1])], 1), np.interp(ds, cum, hz)))
    return out


def parapet(m, poly, z0, h, col, thick=.2):
    """A parapet wall round a flat roof: its outer face on the walls' line, its inner face thick in from it, its top."""
    outer = orient(Polygon(poly.exterior))
    inner = outer.buffer(-thick, join_style="mitre")
    if inner.is_empty or not isinstance(inner, Polygon) or inner.area < .3 * outer.area:
        return
    inner = orient(inner)
    z1 = z0 + h
    for ring, sgn in ((np.asarray(outer.exterior.coords), 1), (np.asarray(inner.exterior.coords), -1)):
        for a, bb in zip(ring[:-1], ring[1:], strict=True):
            L = math.dist(a, bb)
            if L < .05:
                continue
            tx, ty = (bb[0] - a[0]) / L, (bb[1] - a[1]) / L
            nrm = [(ty * sgn, -tx * sgn, 0)] * 4
            q = [(a[0], a[1], z0), (bb[0], bb[1], z0), (bb[0], bb[1], z1), (a[0], a[1], z1)]
            m.tri(q, nrm, [(0, 0)] * 4, [col] * 4, [0, 1, 2, 0, 2, 3] if sgn > 0 else [0, 2, 1, 0, 3, 2])
    rings = [np.asarray(outer.exterior.coords)[:-1], np.asarray(inner.exterior.coords)[:-1]]
    verts = np.concatenate(rings)
    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    top = upward(verts, earcut.triangulate_float64(verts, ends))
    m.tri([(v[0], v[1], z1) for v in verts], [(0, 0, 1)] * len(verts), [(0, 0)] * len(verts), [col] * len(verts), top)


def obox(m, c, t, w, depth, z0, z1, col, uvs=None):
    """A box standing on the wall: centre c (x, y) on the wall line, t the wall's direction, w wide along it, depth out
    of the wall (to its right of t: outward for a counter-clockwise ring), from z0 to z1. uvs: (u per m, v per m) for
    the textured sides, else plain."""
    t = np.asarray(t, dtype=float)
    o = np.array([t[1], -t[0]])  # outward
    c = np.asarray(c, dtype=float)
    a0, a1 = c - t * w / 2, c + t * w / 2
    b0, b1 = a0 + o * depth, a1 + o * depth
    faces = [((b0, b1), o), ((a0, b0), -t), ((b1, a1), t)]  # front, the two sides (the back is in the wall)
    for (p0, p1), nrm in faces:
        L = math.dist(p0, p1)
        U = (0.0, L * uvs[0]) if uvs else (0.0, 0.0)
        V = (1.0, 1 - (z1 - z0) * uvs[1]) if uvs else (0.0, 0.0)
        m.tri([(p0[0], p0[1], z0), (p1[0], p1[1], z0), (p1[0], p1[1], z1), (p0[0], p0[1], z1)], [(nrm[0], nrm[1], 0)] * 4,
              [(U[0], V[0]), (U[1], V[0]), (U[1], V[1]), (U[0], V[1])], [col] * 4, [0, 1, 2, 0, 2, 3])
    for z, nz in ((z1, 1), (z0, -1)):  # top and bottom
        q = [a0, b0, b1, a1] if nz > 0 else [a0, a1, b1, b0]  # counter-clockwise seen from outside
        m.tri([(v[0], v[1], z) for v in q], [(0, 0, nz)] * 4, [(0, 0)] * 4, [col] * 4, [0, 1, 2, 0, 2, 3])


WHITE = (255, 255, 255, 255)
route_lines = unary_union(lines)
ROUTE_KEEP = route_lines.buffer(5.5)  # no parked car here: the trucks drive these roads
NEAR_ROUTE = route_lines.buffer(60.0)  # facade detail (balconies, bay windows, awnings) only where the camera follows
for _g in (ROUTE_KEEP, NEAR_ROUTE, AREA):
    prepare(_g)
inst = defaultdict(list)  # instanced props per square: (x, y, z, turn, scale, prop name)
# the desktop world's street life (U50.2b), written to street.json with UNREAL_OUT: its own models (electro-unreal
# make_street.py) at these places. parked, roof, wall, furniture: (x, y, z, turn, kind); plain: (x, y, z, turn,
# [length m, the 4 m pattern's start m, 1 for ground_b]), the plain ground floors facing a street; lanes and walks: polylines.
UE_ON = bool(os.environ.get("UNREAL_OUT"))
STREET = {"parked": [], "roof": [], "wall": [], "furniture": [], "lanes": [], "walks": [], "plain": []}
SIDEWALKS = []  # the paved sidewalks drawn below: the walks keep to them (a dual carriageway's inner side is the road)

# the Bosphorus Bridge (the desktop world's model, electro-unreal make_landmarks.py: its deck 62 m over the sea at
# both ends, a 4 m camber): its own OSM way is not drawn (the model's asphalt is the road) but carries the lanes at the
# deck's height; the motorways within 600 m of its ends climb to the deck from the ground (a smooth ramp), with piers
# where they stand over 3 m above it. Only for the desktop world (the web's city has no bridge model).
BR_EU, BR_AS = np.array(xy(29.02861, 41.05095)), np.array(xy(29.04005, 41.03996))
BR_DECK, BR_RAMP = 62.0, 600.0
BR_ROADS = {"motorway", "motorway_link", "trunk", "trunk_link"}


def bridge_t(p):
    """Where p stands along the span (0 Europe, 1 Asia) and how far off its axis (m)."""
    ax = BR_AS - BR_EU
    t = float(np.dot(np.asarray(p) - BR_EU, ax) / np.dot(ax, ax))
    return t, float(np.linalg.norm(np.asarray(p) - (BR_EU + ax * min(max(t, 0.0), 1.0))))


def on_span(pts):
    """A way along the bridge itself: both its ends and its middle within 40 m of the span's axis, over 400 m long."""
    q = [pts[0], pts[len(pts) // 2], pts[-1]]
    return math.dist(pts[0], pts[-1]) > 400 and all(bridge_t(p)[1] < 40 for p in q)


def bridge_heights(r, pts, hz):
    """The surface's height for the desktop world near the bridge: the deck on the span, a ramp up to it nearby."""
    if not LANDMARKS_ON or r["hw"] not in BR_ROADS:
        return hz
    P = np.asarray(pts)
    if on_span(P):
        return np.array([BR_DECK + 4.0 * math.sin(math.pi * min(max(bridge_t(p)[0], 0.0), 1.0)) for p in P])
    d = np.minimum(np.linalg.norm(P - BR_EU, axis=1), np.linalg.norm(P - BR_AS, axis=1))
    w = np.clip(1.0 - d / BR_RAMP, 0.0, 1.0)
    w = w * w * (3 - 2 * w)  # smooth at both ends of the ramp
    return np.maximum(hz, hz + (BR_DECK - hz) * w)


# roads: photographed asphalt, white markings, zebra crossings at junctions ---------------------------
road_polys, node_use = [], defaultdict(set)
# U81.5: İstiklal's middle line: the walls facing it get its historic façades' detail (kit_wall)
_ist = [LineString(r["xy"]) for r in osm.roads if r["id"] in GRANITE_WAYS]
IST_LINE = unary_union(_ist) if _ist else None
for r in osm.roads:
    for q in r["xy"]:
        node_use[(round(q[0], 1), round(q[1], 1))].add(r["id"])
# U88.2 (yürütücü 2026-11-20: "sokak yolu ile cadde yolu örtüşmüyor"): the side streets end at İstiklal's area: their
# stone, sidewalks and markings ran on into the avenue over its granite (a slab 0.13 m up, setts beside the granite).
# Only what is drawn: the ways cut at the area's edge, the area granite wall to wall
# (its area is 6-13 m of a 15-20 m avenue in places, the rest granite since U87.5: cut within 10 m of its line too)
IST_AREA = unary_union(osm.ist_area + ([IST_LINE.buffer(10.0)] if IST_LINE is not None else [])) if UE_ON and osm.ist_area else None
if IST_AREA is not None:
    _cut, _n = [], 0
    for r in osm.roads:
        ln = LineString(r["xy"])
        if (r["id"] in DRAPED_WAYS or r["id"] in GRANITE_WAYS or r["bridge"] or not ln.intersects(IST_AREA)
                or r["hw"].removesuffix("_link") in ("motorway", "trunk", "primary", "secondary", "tertiary")):  # (the traffic's own streets kept)
            _cut.append(r)
            continue
        rest_ = ln.difference(IST_AREA)
        _n += 1
        for q in [rest_] if isinstance(rest_, LineString) else [g for g in getattr(rest_, "geoms", []) if isinstance(g, LineString)]:
            if q.length > 1.0:
                _cut.append({**r, "xy": [tuple(c) for c in q.coords]})
    print("U88.2: %d ways cut at İstiklal's area" % _n, flush=True)
    osm.roads = _cut
MAIN = {"motorway", "trunk", "primary", "secondary", "tertiary"}
STONE_SURF = {"sett", "cobblestone", "unhewn_cobblestone", "paving_stones", "paving_stones:30", "stone"}
for r in osm.roads:
    line = LineString(r["xy"])
    if not line.intersects(AREA.buffer(30)):
        continue
    pts = densify(r["xy"])
    hz = ground_h(np.asarray(pts))
    if r["bridge"]:  # a straight grade between the ends, over whatever is below
        L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.asarray(pts), axis=0), axis=1))])
        hz = hz[0] + (hz[-1] - hz[0]) * L / max(L[-1], 1e-6)
    hz = bridge_heights(r, pts, hz)
    span = LANDMARKS_ON and r["hw"] in BR_ROADS and on_span(np.asarray(pts))
    if LANDMARKS_ON and r["hw"] in BR_ROADS and not span:  # piers under the ramps, every 35 m where over 3 m up
        gz = ground_h(np.asarray(pts))
        cumd = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.asarray(pts), axis=0), axis=1))])
        for dd in np.arange(17.5, cumd[-1], 35.0):
            jj = min(int(np.searchsorted(cumd, dd)), len(pts) - 1)
            if hz[jj] - gz[jj] > 3.0 and jj > 0:
                tdir = np.asarray(pts[jj]) - np.asarray(pts[jj - 1])
                tdir = tdir / max(np.linalg.norm(tdir), 1e-6)
                c0 = np.asarray(pts[jj]) - np.array([tdir[1], -tdir[0]]) * .8
                obox(tiles[key(*pts[jj])]["solid"], c0, tdir, 2.2, 1.6, gz[jj] - 1.0, hz[jj] - .4, (176, 172, 164, 255))
    hw = r["hw"].removesuffix("_link")
    small = hw in ("service", "living_street", "pedestrian")
    # stone where the street is stone: pedestrian streets and OSM's surface (U53.3: setts and paving stones, about 1,500
    # streets in the city, were asphalt with lane markings)
    mat = "cobble" if hw in ("living_street", "pedestrian") or r.get("surface") in STONE_SURF else "asphalt"
    if r["id"] in GRANITE_WAYS:  # U81: İstiklal's granite slabs since its renovation (2022), not setts; U83.3: its own
        mat = "granite" if UE_ON else "paving"  # material (the yürütücü's walk: light grey and clean, no moss; the
        # sidewalks' scanned Worn Pavement had moss in its joints)
    lift = LIFT.get(hw, .22) + .02 * r["layer"]
    groups, cur, ck = [], [0], None
    for j in range(len(pts) - 1):
        a, b = pts[j], pts[j + 1]
        k = key((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        if ck is not None and k != ck:
            groups.append((ck, cur))
            cur = [j]
        ck = k
        cur.append(j + 1)
    groups.append((ck, cur))
    half = r["w"] / 2
    # U87.3: a road on the ground (not a bridge, its ramp or the span) follows the ground's cross slope
    tilt = not r["bridge"] and not span and bool(np.allclose(hz, ground_h(np.asarray(pts)), atol=.01))
    for k, g in [] if span or r["id"] in DRAPED_WAYS else groups:  # the span: the model's own deck
        if len(g) < 2:
            continue
        gp, gz = [pts[j] for j in g], hz[g]
        if mat == "paving":  # the sidewalks' slabs, at their scale (2.5 m a tile)
            ribbon(tiles[k][mat], gp, gz, half, r["w"] / 2.5, 2.5, WHITE, lift, tilt)
        elif mat == "granite":  # U83.3: the pavers about 30 x 15 cm as in the video (3 m a tile)
            ribbon(tiles[k][mat], gp, gz, half, r["w"] / 3.0, 3.0, WHITE, lift, tilt)
        elif mat == "cobble":  # stones at the squares' scale (2.2 m a tile), not the asphalt's 6 m (U53.3: setts 3 times too big)
            ribbon(tiles[k][mat], gp, gz, half, r["w"] / 2.2, 2.2, WHITE, lift, tilt)
        else:
            ribbon(tiles[k][mat], gp, gz, half, r["w"] / 6, 6.0, WHITE, lift, tilt)
        if small or r["w"] < 5 or mat != "asphalt":
            continue
        mk = tiles[k]["marking"]
        cum = float(np.sum(np.linalg.norm(np.diff(np.asarray(gp), axis=0), axis=1)))
        if r["oneway"] or r["lanes"] >= 4:  # lane lines dashed
            lanes = max(r["lanes"], 2)
            for li in range(1, lanes):
                d = -half + r["w"] * li / lanes
                ol = offset_line(gp, d)
                for sp, sz in pieces(ol, ground_h(ol) if tilt else gz, [(x, x + 3) for x in np.arange(0, cum, 9)]):
                    ribbon(mk, sp, sz, .06, 1, 1, WHITE, lift + .012)
        else:  # the centre line: dashed, solid on main roads
            spans = [(0, cum)] if hw in MAIN else [(x, x + 3) for x in np.arange(0, cum, 9)]
            for sp, sz in pieces(gp, gz, spans):
                ribbon(mk, sp, sz, .06, 1, 1, WHITE, lift + .012)
        if hw in MAIN:  # edge lines
            for d in (half - .3, -half + .3):
                ol = offset_line(gp, d)
                ribbon(mk, ol, ground_h(ol) if tilt else gz, .05, 1, 1, WHITE, lift + .012)
    road_polys.append({"poly": line.buffer(half, cap_style="flat", join_style="mitre", mitre_limit=2.0), "walk": hw in WALK, "w": r["w"],
                       "line": line, "service": small, "hw": hw, "oneway": r["oneway"], "lift": lift,
                       "bridge": r["bridge"], "lanes": r["lanes"], "osm_hw": r["hw"], "id": r["id"], "tilt": tilt})
    # zebra crossings: where this road meets another (a node it shares with two or more roads), across it, 2.5 m back
    if hw in WALK and r["w"] >= 5 and not small:
        P = np.asarray(r["xy"])
        for idx in range(len(P)):
            if len(node_use[(round(P[idx][0], 1), round(P[idx][1], 1))]) < 3:
                continue
            for step in (-1, 1):
                if not 0 <= idx + step < len(P):
                    continue
                dvec = P[idx + step] - P[idx]
                seg = np.linalg.norm(dvec)
                if seg < 9:
                    continue
                tdir = dvec / seg
                cpt = P[idx] + tdir * (half + 4.0)
                if not AREA.contains(Point(*cpt)):
                    continue
                nrm = np.array([-tdir[1], tdir[0]])
                zc = float(elev_xy(np.array([cpt[0]]), np.array([cpt[1]]))[0]) + lift + .014
                kk = key(*cpt)
                for sgn in np.arange(-half + .4, half - .3, 1.0):  # stripes 0.5 m wide, 3 m long, along the road
                    a0 = cpt + nrm * sgn - tdir * 1.5
                    a1 = cpt + nrm * (sgn + .5) - tdir * 1.5
                    b1, b0 = a1 + tdir * 3, a0 + tdir * 3
                    zq = ground_h(np.array([a0, a1, b1, b0])) + lift + .014 if tilt else [zc] * 4
                    tiles[kk]["marking"].tri([(a0[0], a0[1], zq[0]), (a1[0], a1[1], zq[1]), (b1[0], b1[1], zq[2]), (b0[0], b0[1], zq[3])],
                                             [(0, 0, 1)] * 4, [(0, 0)] * 4, [WHITE] * 4, list(upward(np.array([a0, a1, b1, b0]), [0, 1, 2, 0, 2, 3])))
# the trucks' carriageway: they keep 1.6 m right of the centre line (cityplay.js) and pull out 3.2 m to overtake, a body
# 2.2 m wide and 6.2 m long, so a narrow street (a one-way lane 3.1 m wide) or a dead end would have them on the
# pavement. Along the route lines where they run on a drawn road, the asphalt is widened to 3 m each side (3.5 m round
# each stop); the extra pieces count as road below (buildings trimmed back, no pavement, grass, tree or lamp on them).
all_roads = unary_union([r["poly"] for r in road_polys])
on_road = route_lines.intersection(all_roads.buffer(1.0))
stops_ = [Point(*c) for ln in lines for c in (ln.coords[0], ln.coords[-1])]
corr = unary_union([on_road.buffer(3.0)] + [q.buffer(3.5) for q in stops_ if all_roads.buffer(1.0).contains(q)])
extra = corr.difference(all_roads)
n_extra = 0
for piece in [extra] if isinstance(extra, Polygon) else getattr(extra, "geoms", []):
    if isinstance(piece, Polygon) and piece.area > .5:
        road_polys.append({"poly": piece, "walk": False, "w": 6.0, "line": LineString(piece.exterior.coords), "service": False, "hw": "route",
                           "oneway": False, "lift": .22, "extra": True})
        n_extra += 1
_body = on_road.buffer(2.7, cap_style="flat")
print(f"trucks' body corridor on road: {100 * _body.intersection(unary_union([r['poly'] for r in road_polys])).area / _body.area:.1f} %")
print("roads done;", n_extra, "pieces widen the trucks' streets,", round(extra.area), "m2", flush=True)

def hip_roof(m, corners, z, pitch=.55, eave=.35):
    """A hipped tile roof over the rectangle corners (4 x, y): the ridge along the long side, slopes of about 29 degrees,
    the eaves out by eave m."""
    c = corners.mean(axis=0)
    e0, e1 = corners[1] - corners[0], corners[2] - corners[1]
    u, v = (e0, e1) if np.linalg.norm(e0) >= np.linalg.norm(e1) else (e1, e0)
    L, W = np.linalg.norm(u) / 2 + eave, np.linalg.norm(v) / 2 + eave
    u, v = u / np.linalg.norm(u), v / np.linalg.norm(v)
    if u[0] * v[1] - u[1] * v[0] < 0:  # u, v right-handed: the faces below are counter-clockwise from outside
        v = -v
    h, r = min(W * pitch, 3.5), L - W
    A, B, C, D = c - u * L - v * W, c + u * L - v * W, c + u * L + v * W, c - u * L + v * W
    R0, R1 = c - u * r, c + u * r
    z0 = z - .25
    P = lambda q, zz: (q[0], q[1], zz)  # noqa: E731
    for quad, ax in (([A, B, R1, R0], u), ([C, D, R0, R1], u), ([B, C, R1], v), ([D, A, R0], v)):
        pts = [P(q, z0) for q in quad[:2]] + [P(q, z0 + h) for q in quad[2:]]
        a3 = np.subtract(pts[1], pts[0])
        b3 = np.subtract(pts[2], pts[0])
        nrm = np.cross(a3, b3)
        nrm = tuple(nrm / np.linalg.norm(nrm))
        uv = [(float(np.dot(np.asarray(q[:2]) - c, ax)) / 3, 0.0 if k < 2 else math.hypot(W, h) / 3) for k, q in enumerate(pts)]  # 3 m tiles
        idx = [0, 1, 2, 0, 2, 3] if len(pts) == 4 else [0, 1, 2]
        m.tri(pts, [nrm] * len(pts), uv, [WHITE] * len(pts), idx)


def revolve(m, cx, cy, z0, profile, col, seg=16):
    """A surface of revolution round (cx, cy) from z0: profile [(radius, height), ...] bottom to top; u round in 3 m, v up in 3 m."""
    rings = [[(cx + r * math.cos(2 * math.pi * k / seg), cy + r * math.sin(2 * math.pi * k / seg), z0 + z) for k in range(seg + 1)] for r, z in profile]
    for i in range(len(profile) - 1):
        (r0, h0), (r1, h1) = profile[i], profile[i + 1]
        dr, dz = r1 - r0, h1 - h0
        ln = math.hypot(dr, dz) or 1.0
        for k in range(seg):
            a0, a1 = 2 * math.pi * k / seg, 2 * math.pi * (k + 1) / seg
            nrm = [(math.cos(a) * dz / ln, math.sin(a) * dz / ln, -dr / ln) for a in (a0, a1, a1, a0)]
            q = [rings[i][k], rings[i][k + 1], rings[i + 1][k + 1], rings[i + 1][k]]
            uv = [(r * a / 3, z / 3) for (r, z), a in ((profile[i], a0), (profile[i], a1), (profile[i + 1], a1), (profile[i + 1], a0))]
            m.tri(q, nrm, uv, [col] * 4, [0, 1, 2, 0, 2, 3])


LEAD, STONE, GOLD = (150, 156, 162, 255), (238, 232, 218, 255), (214, 170, 72, 255)


def dome(m, cx, cy, z, R):
    """A mosque's dome: a drum, the half sphere in lead, the finial (alem)."""
    drum = .2 * R
    revolve(m["stone"], cx, cy, z, [(R, 0), (R, drum), (R * 1.04, drum), (R * 1.04, drum + .3)], STONE)
    revolve(m["lead"], cx, cy, z + drum + .3, [(R * math.cos(t), R * math.sin(t)) for t in np.linspace(0, math.pi / 2, 9)], LEAD)
    revolve(m["solid"], cx, cy, z + drum + .3 + R, [(.12, 0), (.12, 1.6), (.35, 1.9), (.0, 2.6)], GOLD, seg=8)


def minaret(m, cx, cy, z, H, r):
    """A minaret: square-ish base, the shaft, two balconies (şerefe) with parapets, the upper shaft, the lead cone, the finial."""
    b = min(8.0, H * .15)
    revolve(m["stone"], cx, cy, z, [(r * 1.45, 0), (r * 1.45, b), (r * 1.1, b + .8)], STONE, seg=8)  # the base, eight-sided
    p = []
    for k, f in enumerate((.6, .78)):
        zz = H * f
        p += [(r, zz - .6), (r + .9, zz - .1), (r + .9, zz + .25), (r + .85, zz + 1.2), (r + .7, zz + 1.2), (r + .7, zz + .3), (r * .92, zz + .3)]
    revolve(m["stone"], cx, cy, z, [(r * 1.1, b + .8)] + p + [(r * .85, H * .86)], STONE, seg=12)
    revolve(m["lead"], cx, cy, z + H * .86, [(r * 1.0, 0), (r * 1.0, .25), (0.05, H * .14)], LEAD, seg=12)
    revolve(m["solid"], cx, cy, z + H, [(.1, 0), (.1, 1.4), (.28, 1.7), (0, 2.3)], GOLD, seg=8)


# buildings ---------------------------------------------------------
PLASTER = [(241, 228, 204), (236, 214, 186), (229, 205, 176), (244, 238, 228), (226, 222, 214), (238, 220, 206),
           (219, 212, 196), (240, 232, 214), (214, 204, 190), (232, 212, 196), (226, 214, 222), (212, 222, 214)]
AWNING = [(150, 40, 40, 255), (38, 92, 64, 255), (36, 58, 112, 255), (190, 160, 110, 255), (120, 62, 36, 255)]
FLOOR, GROUND = 3.0, 3.6
PAVE = .48  # the sidewalks' top over the ground: about 15 cm over the carriageway
STEP_ON = bool(os.environ.get("UNREAL_OUT"))  # U58: the ground floor in steps along a sloping street (the desktop world)
STEP_MAX, FASCIA = 4.5, 1.2  # a building rises at most 4.5 m to its highest step; up to 1.2 m of fascia, under it a plinth
step_stat = {"walls": 0, "steps": 0, "lift": []}


def storeys(b):
    if b["height"]:
        return max(1, round((b["height"] - GROUND) / FLOOR) + 1)
    if b["levels"]:
        return max(1, int(b["levels"]))
    t = b["type"]
    if t in ("house", "detached", "semidetached_house", "bungalow", "hut", "shed", "garage", "garages", "kiosk"):
        return 1 if t in ("shed", "garage", "garages", "kiosk", "hut") else 2
    if t in ("industrial", "warehouse", "service", "roof", "construction"):
        return 2
    return 3 + h32(b["id"]) % 4  # Istanbul's usual 3-6 storeys where OSM says nothing


# buildings on the roads: where OSM's footprint and road line disagree (or a passage under a building is not tagged), the
# raised building stood on the carriageway. A building that a road's surface cuts into by more than 0.3 m is trimmed
# back to the road's edge (a building across a road splits in two); service roads, which often do pass under buildings
# into courtyards, do not trim.
TRIM = [r for r in road_polys if not r["service"]]
ttree = STRtree([r["poly"] for r in TRIM])
street = STRtree([r["poly"] for r in road_polys if not r["service"]])
road_all = STRtree([r["poly"] for r in road_polys])  # U58: every road, the pedestrian, living and service streets too
# U60: a building on a layer below the ground (layer < 0, no location) under a road or mostly under another building is
# below ground too: left out (the others, mostly on a slope, kept)
_road_geoms = [r["poly"] for r in road_polys if not r.get("bridge")]
_road_t = STRtree(_road_geoms)
_up = [b["shape"] for b in osm.buildings if (b.get("layer") or 0) >= 0]
_up_t = STRtree(_up)


def _below(b):
    if (b.get("layer") or 0) >= 0:
        return False
    sh = b["shape"]
    if any(_road_geoms[int(i)].intersection(sh).area > 1.0 for i in _road_t.query(sh, predicate="intersects")):
        return True
    return sum(_up[int(i)].intersection(sh).area for i in _up_t.query(sh, predicate="intersects")) > .5 * sh.area


_n = len(osm.buildings)
osm.buildings = [b for b in osm.buildings if not _below(b)]
print(_n - len(osm.buildings), "buildings below a road or another building left out (U60)", flush=True)


def surface(x, y):
    """U58: the top of the ground in front of a wall: a road's (level across it at its centre line's height, as ribbon()
    lays it; the route's extra pieces draped) or else the pavement's."""
    pt = Point(x, y)
    zs = []
    for i in road_all.query(pt, predicate="intersects"):
        r = road_polys[int(i)]
        if r.get("bridge"):
            continue
        if r.get("id") in DRAPED_WAYS:  # U87.2: İstiklal's area in granite, draped (its shop fronts stood on a band
            # level at its line's height: over the paving on its downhill side, a wall under the windows)
            zs.append(float(elev_xy(np.array([x]), np.array([y]))[0]) + .35)
            continue
        c = pt if r.get("extra") or r.get("tilt") else r["line"].interpolate(r["line"].project(pt))
        zs.append(float(elev_xy(np.array([c.x]), np.array([c.y]))[0]) + r["lift"])
    return max(zs) if zs else float(elev_xy(np.array([x]), np.array([y]))[0]) + PAVE - .03
# U54.3: the façade kit (make_street.py's win_*/door_* pieces), first in a trial box in Beşiktaş (the desktop world only;
# FACADE_KIT=0 turns it off): the residential buildings' upper walls plastered with real openings, a piece in each,
# the balcony bays' doors; a slab band (apartments) or a stone cornice (Levantine) at each storey; walls against a
# neighbour (a party wall) left blank. The openings must match make_street.py's pieces.
KIT_ON = UE_ON and os.environ.get("FACADE_KIT", "1") != "0"
# U54.5: the whole city (yürütücü 2026-11-05: "tüm istanbula uygula"); KIT_AREA=besiktas, the trial box alone
KIT_TRIAL = box(*xy(28.998, 41.040), *xy(29.012, 41.048))
KIT_BOX = KIT_TRIAL if os.environ.get("KIT_AREA") == "besiktas" else AREA
# Beyoğlu's Levantine core (Galata, Cihangir, İstiklal's side streets): its old share of stone façades kept, the photos'
# shares (Beşiktaş) elsewhere
LEV_CORE = box(*xy(28.970, 41.024), *xy(28.986, 41.038))
KIT_HOLES = {"win_apt": (.70, .90, 2.55), "win_aptw": (1.05, .90, 2.55), "door_apt": (.60, 0.0, 2.55), "win_lev": (.50, .60, 2.60), "door_lev": (.55, 0.0, 2.60)}
kit_shapes = [b["shape"] for b in osm.buildings if KIT_ON and b["shape"].intersects(KIT_BOX)]
kit_tree = STRtree(kit_shapes) if kit_shapes else None
kit_count = defaultdict(int)


# U54.4: the trial box's real shops for the signs (OSM nodes with a name: shop, office, craft, or a café, restaurant,
# pharmacy, bank and the like; ODbL); each goes on the sign over the nearest shop bay within 12 m (one sign each); the
# bays with no known shop get none (no made-up names)
SIGN_AMENITY = {"cafe", "restaurant", "fast_food", "pharmacy", "bank", "bar", "pub", "ice_cream", "dentist", "clinic", "bureau_de_change"}


KIND_AMENITY = SIGN_AMENITY | {"nightclub", "food_court", "post_office", "doctors", "hookah_lounge", "biergarten"}


class _Shops(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.p = []
        self.k = []  # U79: every shop's place and kind, with a name or not (for the shop fronts' insides)

    def node(self, nd):
        t = nd.tags
        kind = t.get("shop") or (t.get("amenity") if t.get("amenity") in KIND_AMENITY else None) or t.get("office") or t.get("craft")
        if not kind:
            return
        q = Point(*xy(nd.location.lon, nd.location.lat))
        if not KIT_BOX.contains(q):
            return
        self.k.append((q, kind))
        if "name" in t and ("shop" in t or t.get("amenity") in SIGN_AMENITY or "office" in t or "craft" in t):
            self.p.append((q, t["name"], t.get("shop") or t.get("amenity") or t.get("office") or t.get("craft")))


SHOPS_REAL = []
KIND_PTS = []
if KIT_ON:
    _h = _Shops()
    _h.apply_file(str(PBF))
    SHOPS_REAL = _h.p
    KIND_PTS = _h.k
# U82.3: İstiklal's shop signs read from street photos (electro-unreal Tools/istiklal_signs.py, ISTIKLAL_SIGNS=<json>: each
# sign's middle on its façade, its outward normal, size, height, name, colours and the shop's kind); their buildings get
# these signs instead of OSM's, no awnings, and the shop fronts under them the read kind
IST_SIGNS = json.loads(Path(os.environ["ISTIKLAL_SIGNS"]).read_text()) if UE_ON and os.environ.get("ISTIKLAL_SIGNS") else []
IST_SIGN_IDS = {s["osm"] for s in IST_SIGNS}
for _s in IST_SIGNS:
    if _s.get("kind"):
        KIND_PTS.append((Point(_s["x"], _s["y"]), _s["kind"]))
kind_tree = STRtree([p for p, _ in KIND_PTS]) if KIND_PTS else None
# U79: the shop fronts by kind (Unreal's shop_x atlas, electro-unreal Tools/make_facade_tex.py: 8 x 4 cells, two variants
# of each kind in this order); OSM's shop, amenity, office and craft values to them (None: not one of them)
SHOP_KINDS = ["market", "firin", "kafe", "restoran", "giyim", "eczane", "kuyumcu", "ofis", "kuafor", "telefon", "kitap", "kepenk"]
_CAT = {
    "market": "convenience supermarket greengrocer butcher alcohol deli kiosk tobacco variety_store general beverages nuts seafood "
              "dairy spices frozen_food farm water hardware doityourself houseware pet florist garden_centre department_store "
              "wholesale trade second_hand toys baby_goods kitchen agrarian coffee tea cheese health_food",
    "firin": "bakery confectionery pastry chocolate ice_cream",
    "kafe": "cafe bar pub nightclub hookah_lounge biergarten",
    "restoran": "restaurant fast_food food_court",
    "giyim": "clothes shoes boutique fabric tailor bag fashion_accessories leather sports gift fashion perfumery furniture "
             "interior_decoration carpet curtain bed antiques art outdoor textiles sewing souvenir shoemaker",
    "eczane": "pharmacy chemist cosmetics medical_supply optician dentist clinic doctors hearing_aids herbalist nutrition_supplements",
    "kuyumcu": "jewelry watches pawnbroker gold jeweller",
    "ofis": "bank estate_agent travel_agency company insurance bureau_de_change money_lender lawyer accountant copyshop ticket "
            "post_office government ngo it consulting architect notary financial telecommunication employment_agency "
            "association educational_institution newspaper advertising_agency",
    "kuafor": "hairdresser beauty barber tattoo massage",
    "telefon": "mobile_phone electronics computer appliance hifi video_games camera photo electrical",
    "kitap": "books stationery newsagent music musical_instrument",
}
SHOP_CAT = {v: k for k, vs in _CAT.items() for v in vs.split()}
SHOP_GENERIC = ["market", "market", "market", "giyim", "giyim", "kafe", "kafe", "restoran", "ofis", "telefon", "eczane", "kuafor", "firin"]
_bay_kinds = defaultdict(int)


def bay_kind(cpt, key):
    """U79: a 4 m shop bay's kind and variant: the OSM shop at it (within 12 m); else one of the kinds known within 150 m
    (the unknown fronts of a street of cafés are cafés too); else a generic mix; one in eight unknown fronts shuttered."""
    hk = h32(key)
    p = Point(*cpt)
    kind = None
    if kind_tree is not None:
        near = [int(i) for i in kind_tree.query(p.buffer(12.0))]
        if near:
            i = min(near, key=lambda j: KIND_PTS[j][0].distance(p))
            kind = SHOP_CAT.get(KIND_PTS[i][1])
            _bay_kinds["osm" if kind else "osm, other kind"] += 1
    if kind is None:
        if hk % 8 == 0:
            _bay_kinds["shut"] += 1
            return "kepenk", hk // 8 % 2
        around = [SHOP_CAT.get(KIND_PTS[int(i)][1]) for i in kind_tree.query(p.buffer(150.0))] if kind_tree is not None else []
        around = [c for c in around if c]
        kind = around[hk // 16 % len(around)] if around else SHOP_GENERIC[hk // 16 % len(SHOP_GENERIC)]
        _bay_kinds["near" if around else "generic"] += 1
    return kind, hk // 3 % 2

shop_tree = STRtree([p for p, _, _ in SHOPS_REAL]) if SHOPS_REAL else None
shop_used = {}  # shop index -> sign index in STREET["sign_names"]
STREET["sign_names"] = []
print("real shops for the signs:", len(SHOPS_REAL), "; shops by kind (U79):", len(KIND_PTS), flush=True)
for _s in IST_SIGNS:  # U82.3: "sign:<i>:<width>:<height>" (import_balconies.py scales the 3.6 x 0.68 m board to them)
    _z = float(elev_xy(np.array([_s["x"]]), np.array([_s["y"]]))[0]) + _s["z0"]
    STREET["wall"].append((_s["x"] + _s["nx"] * .02, _s["y"] + _s["ny"] * .02, _z, math.atan2(_s["ny"], _s["nx"]),
                           "sign:%d:%.2f:%.2f" % (len(STREET["sign_names"]), _s["w"], _s["h"])))
    STREET["sign_names"].append([_s["name"], _s.get("osm_kind") or "", _s["panel"], _s["ink"], _s["style"], round(_s["w"] / _s["h"], 3)])
if IST_SIGNS:
    print("İstiklal's signs from street photos (U82.3):", len(IST_SIGNS), "on", len(IST_SIGN_IDS), "buildings", flush=True)


def kit_wall(m, a, tdir, nrm, L, dist, zg, top, n, tint, kit, door_bays, party, hs, ist=False, fx=None):
    """The plastered upper wall from a, L long, with its openings, and the pieces in them (STREET wall entries).
    fx: the building's photo reading (U82.2a), on İstiklal's wall only: its storey height, window columns, trim colour,
    first-storey balconies, bay window and arched heads."""
    fx = fx or {}
    fl = float(fx.get("floor") or FLOOR)
    H = top - zg
    holes = []
    if fx.get("bays"):  # the photo's window columns, evenly across the wall; no balcony doors
        nb = max(1, min(int(fx["bays"]), int(L / 1.2)))
        bcs = [dist + L * (k + .5) / nb for k in range(nb)]
        door_bays = set()
    else:
        bcs = list(np.arange(math.ceil(dist / 3) * 3 + 1.5, dist + L - 1.5, 3.0))
    if not party and L >= 3.6:
        for f in range(1, n):
            h0 = (f - 1) * fl
            if h0 + 2.8 > H:
                continue
            for bc in bcs:
                door = round(bc, 1) in door_bays
                kind = ("door_" if door else "win_") + kit
                wide = kit == "apt" and not door and h32(f"{hs}:wide") % 10 < 4  # (U54.4) four buildings in ten
                hw, b0, b1 = KIT_HOLES["win_aptw" if wide else kind]
                sc = bc - dist
                holes.append(((sc - hw, h0 + max(b0, .02)), (sc + hw, h0 + b1)))
                if kind == "win_apt":  # roller shutters: up on most, a third or two thirds down on some; a grille on the
                    r = h32(f"{hs}:{f}:{bc:.1f}:sh") % 20  # first storey of a third of the buildings (U54.4, the photos)
                    grille = f == 1 and h32(f"{hs}:grille") % 3 == 0
                    kind = "win_aptw" if wide else "win_apt"
                    kind += "_g" if grille else "_s1" if r < 5 else ("_s2" if r < 8 and not wide else "")
                cpt = a + tdir * sc
                STREET["wall"].append((cpt[0], cpt[1], zg + h0, math.atan2(nrm[1], nrm[0]), kind))
                kit_count[kind] += 1
    ring = [(0.0, 0.0), (L, 0.0), (L, H), (0.0, H)]
    rings = [ring] + [[(x0, y0), (x0, y1), (x1, y1), (x1, y0)] for (x0, y0), (x1, y1) in holes]
    v2 = np.asarray([p for r in rings for p in r], dtype=np.float64)
    ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
    tri = upward(v2, earcut.triangulate_float64(v2, ends))
    P = [(a[0] + tdir[0] * sv, a[1] + tdir[1] * sv, zg + hv) for sv, hv in v2]
    # u in bays (a window's centre at u = k + 0.5), v in storeys (the floor at v = k, a sill at k + 0.3): the plaster's
    # material puts its rain streaks under the sills by them
    # U87.4: İstiklal's walls kept up (the yürütücü: "eskimsi püskümsü"): the colour's alpha scales the material's rain
    # streaks under the sills (M_PlasterKit), a quarter of the rest of the city's there
    ptint = (*tint[:3], 64) if ist else tint
    m["plaster_kit"].tri(P, [(nrm[0], nrm[1], 0)] * len(P), [((dist + sv) / 3, hv / 3) for sv, hv in v2], [ptint] * len(P), tri)
    if party:
        return
    mid = a + tdir * (L / 2)
    for f in range(1, n):  # at each storey's floor: the slab's edge, or a stone cornice
        zb = zg + (f - 1) * fl
        if kit == "apt":
            obox(m["solid"], mid, tdir, L, .03, zb - .18, zb, (206, 201, 191, 255))
        else:
            obox(m["solid"], mid, tdir, L, .10, zb - .25, zb, (228, 218, 198, 255))
    if kit == "lev":  # the main cornice under the parapet
        obox(m["solid"], mid, tdir, L, .18, top - .35, top, (228, 218, 198, 255))
    if ist and kit == "lev":  # U81.5: İstiklal's façades (the photos, 2024): a deep cornice on a bed and dentils, hoods and
        #   sills at the windows, small iron balconies on the first storey, a bay window (cumba) on a third of them
        cream, iron, glass = (232, 222, 202, 255), (24, 24, 26, 255), (30, 36, 44, 255)
        if fx.get("trim"):
            cream = tuple(int(fx["trim"][i:i + 2], 16) for i in (1, 3, 5)) + (255,)
        balc = fx.get("balcony")
        obox(m["solid"], mid, tdir, L + .2, .55, top - .55, top - .2, cream)
        obox(m["solid"], mid, tdir, L, .32, top - .8, top - .55, cream)
        for u in np.arange(.25, L - .15, .36):
            obox(m["solid"], a + tdir * u, tdir, .14, .4, top - .95, top - .8, cream)
        for k_, ((x0, y0), (x1, y1)) in enumerate(holes):
            c = a + tdir * ((x0 + x1) / 2)
            w = x1 - x0
            if fx.get("arch"):  # an arched head: a stepped arc of stones over the opening
                for j in range(7):
                    t_ = (j - 3) / 3.5
                    obox(m["solid"], c + tdir * (t_ * (w / 2 + .1)), tdir, w / 6 + .08, .2, zg + y1 + .02,
                         zg + y1 + .14 + .38 * math.sqrt(max(0.0, 1 - t_ * t_)), cream)
            else:
                obox(m["solid"], c, tdir, w + .44, .22, zg + y1 + .04, zg + y1 + .24, cream)  # the hood
            if y0 > .1:
                obox(m["solid"], c, tdir, w + .3, .14, zg + y0 - .12, zg + y0, cream)  # the sill
            first = y1 < fl and y0 > .1
            if first and (balc == "iron" or (balc is None and h32(f"{hs}:{k_}:balc") % 2 == 0)):  # a balconet
                z0 = zg + y0 - .02
                obox(m["solid"], c, tdir, w + .7, .62, z0 - .16, z0, cream)
                for bu in np.arange(-(w + .6) / 2, (w + .6) / 2 + .01, .12):
                    obox(m["solid"], c + tdir * bu, tdir, .025, .6, z0, z0 + .95, iron)
                obox(m["solid"], c, tdir, w + .66, .62, z0 + .92, z0 + .98, iron)
            elif first and balc == "stone":  # a stone balcony: its slab and a solid parapet
                z0 = zg + y0 - .02
                obox(m["solid"], c, tdir, w + .9, .8, z0 - .2, z0, cream)
                obox(m["solid"], c, tdir, w + .9, .8, z0, z0 + .9, cream)
        if L >= 9 and n >= 4 and (fx["cumba"] if "cumba" in fx else h32(f"{hs}:cumba") % 3 == 0):
            sc = min((((x0 + x1) / 2) for (x0, _), (x1, _) in holes), key=lambda v: abs(v - L / 2), default=L / 2)
            c = a + tdir * sc
            z0, z1 = zg + fl - .1, top - 1.0
            if z1 - z0 > 4:
                obox(m["solid"], c, tdir, 3.3, .95, z0 - .3, z0, cream)  # its corbel
                obox(m["solid"], c, tdir, 3.0, .9, z0, z1, tint)
                for f in range(1, n):
                    zf = zg + f * fl
                    if zf + 2.4 > z1:
                        break
                    obox(m["solid"], c, tdir, 2.3, .92, zf + .8, zf + 2.4, glass)
                obox(m["solid"], c, tdir, 3.2, .98, z1, z1 + .2, cream)


trimmed = 0
bshapes = []
mosques = []  # (footprint, wall height, ground) of every domed mosque: their minarets after the loop
for b in osm.buildings:
    if b.get("outline_only"):
        bshapes.append(b["shape"] if isinstance(b["shape"], Polygon) else b["shape"].convex_hull)
        continue
    shp = b["shape"]
    cut = [TRIM[i]["poly"] for i in ttree.query(shp, predicate="intersects")]
    if cut:
        inner = [c for c in cut if shp.intersection(c).area > .3 * shp.length * .02 and shp.buffer(-.3).intersects(c)]
        if inner:
            shp = shp.difference(unary_union(inner).buffer(.2))
            trimmed += 1
    polys = [q for q in ([shp] if isinstance(shp, Polygon) else list(getattr(shp, "geoms", []))) if isinstance(q, Polygon) and q.area > 8]
    n = storeys(b)
    fx = KIT_FIXES.get(b["id"], {})
    fl, gr = float(fx.get("floor") or FLOOR), float(fx.get("ground") or GROUND)  # U82.2a: the photo's storey heights
    height = b["height"] or (gr + (n - 1) * fl + .6)
    if b.get("mosque") and not b["height"] and not b["levels"]:  # a mosque's walls: about 11 m under the dome, not storeys
        n, height = 1, MOSQUE_FIX.get(b["id"], {}).get("wall", 11.0)
    hs = h32(b["id"])
    tint = PLASTER[hs % len(PLASTER)] + (255,)
    # façades (U50.2b): six residential styles (the timber house only up to three storeys), glass for towers, the
    # brick-and-concrete grid for big commercial blocks, stone for mosques; four shop fronts and two ground floors
    tall = height >= 40 or n >= 13
    office = not tall and n >= 5 and b["type"] in ("office", "commercial", "retail", "hotel", "university", "hospital", "public", "civic", "government")
    styles = ("facade_a", "facade_b", "facade_c", "facade_d", "facade_e") + (("facade_f",) if n <= 3 else ())
    shop = b["shop"] or (n >= 3 and hs % 5 < 3)
    if fx.get("shop") is not None:
        shop = bool(fx["shop"])
    palace = b["type"] == "palace" or "Saray" in b.get("name", "") or "Saray" in b.get("parent_name", "")
    if b.get("mosque"):
        upper = low = "stone"
        tint = (236, 230, 216, 255)
    elif b.get("stone"):  # U83: a plain stone wall (the Cumhuriyet Sanat Galerisi)
        upper = low = "stone"
        tint = b["stone"]
    elif palace:
        upper = low = "palace"
        tint = (242, 238, 228, 255)
    elif tall:
        upper = low = "tower"
    elif office:
        upper, low = "office", (("shop_a", "shop_b", "shop_c", "shop_d")[hs // 7 % 4] if not UE_ON else "shop_x") if shop else "office"
    else:
        upper = styles[hs % len(styles)]
        low = (("shop_a", "shop_b", "shop_c", "shop_d")[hs // 7 % 4] if not UE_ON else "shop_x") if shop else ("ground_a", "ground_b")[hs // 13 % 2]
    if KIT_ON and not fx.get("type") and upper in styles and n >= 2 and KIT_BOX.contains(b["shape"].centroid) \
            and not LEV_CORE.contains(b["shape"].centroid):
        # the trial box's types as its street photos show them (U54.6: of 145 typed façades 114 apartments, 16 modern,
        # 10 timber, 5 Levantine; the five styles in turn gave the Levantine one a fifth)
        r = hs // 17 % 100
        upper = ("facade_b" if r < 4 else "facade_f" if r < 10 and n <= 3 else "office" if r < 21 and n >= 4
                 else ("facade_a", "facade_c", "facade_d", "facade_e")[hs // 5 % 4])
    if fx.get("type") in ("apt", "lev", "wood", "modern") and not b.get("mosque") and not palace:  # the photo's type
        upper = {"apt": upper if upper in ("facade_a", "facade_c", "facade_d", "facade_e") else "facade_a", "lev": "facade_b",
                 "wood": "facade_f", "modern": "office"}[fx["type"]]
    if fx.get("colour"):
        tint = tuple(int(fx["colour"][i:i + 2], 16) for i in (1, 3, 5)) + (255,)
    kit = ("lev" if upper == "facade_b" else "apt") if KIT_ON and upper in ("facade_a", "facade_b", "facade_c", "facade_d", "facade_e") \
        and n >= 2 and KIT_BOX.contains(b["shape"].centroid) else None
    roof = "roof_tile" if n <= 6 and b["type"] in ("house", "detached", "semidetached_house", "apartments", "residential", "yes") and hs % 5 < 3 and not b.get("mosque") else "roof_flat"
    if osm_colour(b.get("colour")):  # OSM's building colour where mapped
        tint = osm_colour(b["colour"]) + (255,)
    shape_roof = (b.get("roof_shape") or "").lower()
    if shape_roof in ("hipped", "gabled", "half-hipped"):
        roof = "roof_tile"
    for poly in polys:
        if poly.area < 6:
            continue
        poly = orient(poly.simplify(.25), 1.0)  # outer ring counter-clockwise: walls face out
        bshapes.append(poly)
        c = poly.representative_point()
        m = tiles[key(c.x, c.y)]
        ext = np.asarray(poly.exterior.coords)
        zs_ = elev_xy(ext[:, 0], ext[:, 1])
        base = float(zs_.min()) - .4  # walls start .4 m under the footprint's lowest point
        g0 = base + .4  # the ground floor's level
        if not b.get("mosque"):  # U54.4: at the pavement of the street the building faces (the shops' doors on it), not
            # at its lowest corner: on a slope its uphill shop fronts were sunk a metre or two, and on the flat the 48 cm
            # pavement hid their foot; under it, on the downhill side, a plinth (the semi-basement's wall)
            sp = street.geometries[street.nearest(poly)]
            if poly.distance(sp) < 15:
                pa, _ = nearest_points(poly.exterior, sp)
                gf = float(elev_xy(np.array([pa.x]), np.array([pa.y]))[0]) + PAVE - .03
                g0 = min(max(g0, gf), float(zs_.max()) + PAVE)
        steps = {}  # U58: (ring, wall) -> [[from, to, level, first bay's level]] the ground floor's steps on a street wall
        if STEP_ON and not b.get("mosque") and not palace and not (b.get("min_height") or 0) > 0:
            # on a slope one level for the whole ground floor sank its uphill shops into the pavement: the street's or
            # pavement's height in each 4 m bay of a wall facing any road (pedestrian streets too) (the shop fronts' bays), bays within 30 cm of a step's first one in it;
            # the building rises to its highest step, the steps below it get a fascia over the shops and a plinth
            for ri, ring in enumerate([ext] + [np.asarray(r.coords) for r in poly.interiors]):
                dist = 0.0
                for ei, (a, bb) in enumerate(zip(ring[:-1], ring[1:], strict=True)):
                    L = math.dist(a, bb)
                    if L < .05:
                        continue
                    tdir = (np.asarray(bb) - np.asarray(a)) / L
                    nrm = np.array([tdir[1], -tdir[0]])
                    mid_ = (np.asarray(a) + np.asarray(bb)) / 2
                    if L >= 2 and any(road_all.query(Point(*(mid_ + nrm * d_)), predicate="intersects").size for d_ in (1.0, 3.0, 6.0)):
                        cuts = [dist] + list(np.arange(math.floor(dist / 4) * 4 + 4, dist + L - .3, 4.0)) + [dist + L]
                        cs = np.array([(c0 + c1) / 2 - dist for c0, c1 in zip(cuts, cuts[1:])])
                        lv = [surface(a[0] + tdir[0] * c_ + nrm[0] * .8, a[1] + tdir[1] * c_ + nrm[1] * .8) for c_ in cs]
                        runs = []
                        for c0, c1, z in zip(cuts, cuts[1:], lv):
                            if runs and abs(z - runs[-1][3]) < .3:
                                runs[-1][1], runs[-1][2] = c1, max(runs[-1][2], float(z))
                            else:
                                runs.append([c0, c1, float(z), float(z)])
                        steps[(ri, ei)] = runs
                    dist += L
            if steps:
                hi = max(r[2] for rs in steps.values() for r in rs)
                lift = min(max(0.0, hi - g0), STEP_MAX)
                step_stat["walls"] += len(steps)
                step_stat["steps"] += sum(len(rs) - 1 for rs in steps.values())
                if lift > .05:
                    step_stat["lift"].append(lift)
                g0 += lift
        top = g0 + height
        zg = g0 + min(gr, height)
        r_eq = math.sqrt(poly.area / math.pi)  # a roof shape (dome, onion, cone, pyramid) on the walls, its height off them
        roof_h = b.get("roof_height") or {"dome": r_eq, "onion": 1.5 * r_eq, "cone": 1.4 * r_eq, "pyramidal": .8 * r_eq}.get(shape_roof, 0.0)
        roof_h = min(roof_h, max(height - 1.0, 0.0))
        top -= roof_h
        if (b.get("min_height") or 0) > 0:  # a part standing on another: no ground floor, walls from min_height
            base = g0 + b["min_height"]
            zg = base
        near = n >= 3  # balconies, bay windows and awnings on every street (U50.2b; were near the routes only)
        style = hs // 11 % 4  # near the routes: 0, 1 balconies, 2 a bay window, 3 plain
        if UE_ON:  # the desktop world (U53.4): balconies on five buildings in eight (0, 1), a bay window on two (2), one plain
            style = (0, 1, 0, 1, 0, 2, 2, 3)[hs // 11 % 8]
        bkind = ("balcony_bar", "balcony_wall")[hs // 7 % 2]  # its balconies' kind; one in four closed in with glass
        for ri, ring in enumerate([ext] + [np.asarray(r.coords) for r in poly.interiors]):
            dist = 0.0
            for ei, (a, bb) in enumerate(zip(ring[:-1], ring[1:], strict=True)):
                L = math.dist(a, bb)
                if L < .05:
                    continue
                tdir = (np.asarray(bb) - np.asarray(a)) / L
                nx, ny = tdir[1], -tdir[0]  # outward for a counter-clockwise ring
                N = [(nx, ny, 0)] * 4
                runs = steps.get((ri, ei))
                _m0 = (np.asarray(a) + np.asarray(bb)) / 2  # U88.3: a wall facing İstiklal (as `ist` below)
                ist0 = UE_ON and IST_LINE is not None and IST_LINE.distance(Point(*_m0)) < 14 and \
                    IST_LINE.distance(Point(*(_m0 + np.array([nx, ny]) * 3))) < IST_LINE.distance(Point(*_m0))
                for s0, s1, lv, _ in runs or [(dist, dist + L, g0, g0)]:
                    # the ground floor band (shops or windows), bays of 4 m, from g0 (U58: from its step; one more than
                    # 1.2 m under the building's ground floor, the rest a plinth); v = 0 the image's top
                    lo_ = max(base, min(g0, zg)) if runs is None else min(max(base, lv, g0 - FASCIA), zg)
                    g_ = g0 if runs is None else lo_  # the band's own floor
                    zt_ = min(zg, lo_ + GROUND)  # U82.2a: a taller ground floor (a mezzanine over the shops) plastered above
                    p, q = np.asarray(a) + tdir * (s0 - dist), np.asarray(a) + tdir * (s1 - dist)
                    if lo_ > base + .02:  # the plinth under it, down to the walls' foot: concrete
                        m["kerb"].tri([(p[0], p[1], base), (q[0], q[1], base), (q[0], q[1], lo_), (p[0], p[1], lo_)], N,
                                      [(s0 / 2, base / 2), (s1 / 2, base / 2), (s1 / 2, lo_ / 2), (s0 / 2, lo_ / 2)],
                                      [(188, 184, 176, 255)] * 4, [0, 1, 2, 0, 2, 3])
                    if zt_ > lo_ + .1 and low == "shop_x":  # U79: bay by bay, each its kind's cell of the atlas
                        vb, vt = 1 - (lo_ - g_) / GROUND, 1 - (zt_ - g_) / GROUND
                        t = s0
                        while t < s1 - 1e-6:
                            k = math.floor(t / 4 + 1e-9)
                            t1 = min(s1, (k + 1) * 4.0)
                            if t1 - t > .01:
                                kind, var = bay_kind(np.asarray(a) + tdir * (k * 4 + 2 - dist), f"{hs}:{ri}:{ei}:{k}")
                                ci = SHOP_KINDS.index(kind) * 2 + var
                                cu, cv = ci % 8, ci // 8
                                u0, u1 = (cu + (t - 4 * k) / 4) / 8, (cu + (t1 - 4 * k) / 4) / 8
                                pa, pb = np.asarray(a) + tdir * (t - dist), np.asarray(a) + tdir * (t1 - dist)
                                m[low].tri([(pa[0], pa[1], lo_), (pb[0], pb[1], lo_), (pb[0], pb[1], zt_), (pa[0], pa[1], zt_)], N,
                                           [(u0, (cv + vb) / 4), (u1, (cv + vb) / 4), (u1, (cv + vt) / 4), (u0, (cv + vt) / 4)],
                                           [tint] * 4, [0, 1, 2, 0, 2, 3])
                            t = t1
                    elif zt_ > lo_ + .1 and ist0 and low in ("ground_a", "ground_b"):
                        # U88.3 (yürütücü 2026-11-20: "Taksim girişindeki binalar niye eski püskü"): on İstiklal a plain
                        # ground floor in the kit's clean plaster (its grime at a quarter), not the stained ground photograph;
                        # its door and windows are the plain floor's models (STREET["plain"])
                        m["plaster_kit"].tri([(p[0], p[1], lo_), (q[0], q[1], lo_), (q[0], q[1], zt_), (p[0], p[1], zt_)], N,
                                             [(s0 / 3, lo_ / 3), (s1 / 3, lo_ / 3), (s1 / 3, zt_ / 3), (s0 / 3, zt_ / 3)],
                                             [(*tint[:3], 64)] * 4, [0, 1, 2, 0, 2, 3])
                    elif zt_ > lo_ + .1:
                        vb, vt = 1 - (lo_ - g_) / GROUND, 1 - (zt_ - g_) / GROUND
                        m[low].tri([(p[0], p[1], lo_), (q[0], q[1], lo_), (q[0], q[1], zt_), (p[0], p[1], zt_)], N,
                                   [(s0 / 4, vb), (s1 / 4, vb), (s1 / 4, vt), (s0 / 4, vt)], [tint] * 4, [0, 1, 2, 0, 2, 3])
                    if zg > zt_ + .05:  # over a lower step's shops a plastered fascia up to the first floor
                        m["plaster_kit"].tri([(p[0], p[1], zt_), (q[0], q[1], zt_), (q[0], q[1], zg), (p[0], p[1], zg)], N,
                                             [(s0 / 3, zt_ / 3), (s1 / 3, zt_ / 3), (s1 / 3, zg / 3), (s0 / 3, zg / 3)],
                                             [tint] * 4, [0, 1, 2, 0, 2, 3])
                if top > zg + .1 and not kit:  # upper floors, bays of 3 m, storeys of 3 m (the kit's walls: below)
                    vt = 1 - (top - zg) / FLOOR
                    m[upper].tri([(a[0], a[1], zg), (bb[0], bb[1], zg), (bb[0], bb[1], top), (a[0], a[1], top)], N,
                                 [(dist / 3, 1), ((dist + L) / 3, 1), ((dist + L) / 3, vt), (dist / 3, vt)],
                                 [tint] * 4, [0, 1, 2, 0, 2, 3])
                mid = (np.asarray(a) + np.asarray(bb)) / 2
                facing = near and L >= 5 and street.query(Point(*(mid + np.array([nx, ny]) * 6)), predicate="intersects").size
                ist = IST_LINE is not None and IST_LINE.distance(Point(*mid)) < 14 and \
                    IST_LINE.distance(Point(*(mid + np.array([nx, ny]) * 3))) < IST_LINE.distance(Point(*mid))
                read = ist and bool({"bays", "balcony", "floor"} & set(fx))  # U82.2a: the photo decides the balconies
                if kit and top > zg + .1:
                    party = bool(kit_tree.query(Point(*(mid + np.array([nx, ny]) * .8)), predicate="intersects").size)
                    doors = set()
                    if facing and style in (0, 1):
                        bays_ = list(np.arange(math.ceil(dist / 3) * 3 + 1.5, dist + L - 1.5, 3.0))
                        doors = {round(bc, 1) for bc in bays_[style::2]}
                    kit_wall(m, np.asarray(a), tdir, (nx, ny), L, dist, zg, top, n, tint, kit, doors, party, hs, ist=ist,
                             fx=fx if ist else None)
                if UE_ON and facing and low in ("ground_a", "ground_b") and zg > base + 2:  # a plain ground floor on a street:
                    #   its foot, the middle of the wall, 2 cm out; its length, where its 4 m pattern starts (the door
                    #   and the windows) and which pattern, for the graffiti between them (import_megascans.py)
                    cpt = mid + np.array([nx, ny]) * .02
                    STREET["plain"].append((cpt[0], cpt[1], base, math.atan2(ny, nx), [round(L, 2), round(dist % 4, 2), int(low == "ground_b")]))
                if facing:
                    bays = [dist0 for dist0 in np.arange(math.ceil(dist / 3) * 3 + 1.5, dist + L - 1.5, 3.0)]  # bay centres
                    if style in (0, 1) and not read:  # balconies at every other bay of each upper floor: slab and a railing panel
                        for f in range(1, n):
                            z0 = zg + (f - 1) * fl
                            for bc in bays[style::2]:
                                cpt = np.asarray(a) + tdir * (bc - dist)
                                if UE_ON:  # the modelled balconies of make_street.py, instanced (import_street.py)
                                    glass = h32(f"{hs}:{f}:{bc:.1f}:g") % 4 == 0
                                    STREET["wall"].append((cpt[0], cpt[1], z0, math.atan2(ny, nx), "balcony_glass" if glass else bkind))
                                    continue
                                obox(m["solid"], cpt, tdir, 2.6, .95, z0 - .15, z0, (222, 218, 208, 255))
                                obox(m["solid"], cpt + np.array([nx, ny]) * .9, tdir, 2.6, .04, z0, z0 + 1.0, (74, 80, 90, 255))
                    elif style == 2 and n >= 4 and len(bays) >= 3 and not kit:  # a bay window (cumba): three bays wide, upper floors
                        cpt = np.asarray(a) + tdir * (bays[len(bays) // 2] - dist)
                        obox(m[upper], cpt, tdir, 8.4, .85, zg + .3, top - .6, tint, uvs=(1 / 3, 1 / FLOOR))
                    if UE_ON and not read:  # split air conditioners under the windows of the bays without a balcony (one in five)
                        free = bays if style >= 2 else bays[1 - style::2]
                        for f in range(1, n):
                            for bc in free:
                                if h32(f"{hs}:{f}:{bc:.1f}") % 5:
                                    continue
                                cpt = np.asarray(a) + tdir * (bc - dist + .7) + np.array([nx, ny]) * .2
                                STREET["wall"].append((cpt[0], cpt[1], zg + (f - 1) * fl + .35, math.atan2(ny, nx), "ac"))
                    if low.startswith("shop"):  # awnings over the shop bays
                        col = AWNING[hs % len(AWNING)]
                        for bc in np.arange(math.ceil(dist / 4) * 4 + 2, dist + L - 2, 4.0):
                            cpt = np.asarray(a) + tdir * (bc - dist)
                            p0, p1 = cpt - tdir * 1.6, cpt + tdir * 1.6
                            q0, q1 = p0 + np.array([nx, ny]) * 1.1, p1 + np.array([nx, ny]) * 1.1
                            st = zg  # the shop front's top: on a lower step (U58) under the fascia
                            for s0, s1, lv, _ in runs or ():
                                if s0 <= bc < s1:
                                    st = min(zg, min(max(base, lv, g0 - FASCIA), zg) + GROUND)
                            zt, zl = st - .2, st - .75
                            if UE_ON:  # (U54.4) over a known shop its sign with its real name; the awning lower
                                if shop_tree is not None and b["id"] not in IST_SIGN_IDS:
                                    near = [int(i) for i in shop_tree.query(Point(*cpt).buffer(12.0)) if int(i) not in shop_used]
                                    if near:
                                        i = min(near, key=lambda j: SHOPS_REAL[j][0].distance(Point(*cpt)))
                                        shop_used[i] = len(STREET["sign_names"])
                                        STREET["sign_names"].append([SHOPS_REAL[i][1], SHOPS_REAL[i][2]])
                                        spt = cpt + np.array([nx, ny]) * .01
                                        STREET["wall"].append((spt[0], spt[1], st - .80, math.atan2(ny, nx), f"sign:{shop_used[i]}"))
                                zt, zl = st - .95, st - 1.5
                                if h32(f"{hs}:{bc:.1f}:aw") % 3 == 0 or b["id"] in IST_SIGN_IDS:  # no awning on a third (none on U82.3's)
                                    continue
                            nz = np.array([nx * .45, ny * .45, 1.0]) / np.linalg.norm([nx * .45, ny * .45, 1.0])
                            m["solid"].tri([(p0[0], p0[1], zt), (q0[0], q0[1], zl), (q1[0], q1[1], zl), (p1[0], p1[1], zt)], [tuple(nz)] * 4,
                                           [(0, 0)] * 4, [col] * 4, [0, 1, 2, 0, 2, 3])
                            m["solid"].tri([(q0[0], q0[1], zl), (q1[0], q1[1], zl), (q1[0], q1[1], zl - .25), (q0[0], q0[1], zl - .25)],
                                           [(nx, ny, 0)] * 4, [(0, 0)] * 4, [col] * 4, [0, 1, 2, 0, 2, 3])
                dist += L
        rings = [ext[:-1]] + [np.asarray(r.coords)[:-1] for r in poly.interiors]
        verts = np.concatenate(rings)
        ends = np.cumsum([len(r) for r in rings]).astype(np.uint32)
        tri = upward(verts, earcut.triangulate_float64(verts, ends))
        rect = poly.minimum_rotated_rectangle
        hip = roof == "roof_tile" and poly.area > .85 * rect.area and isinstance(rect, Polygon)
        if b.get("mosque") and poly.area > 60 and isinstance(rect, Polygon):  # the dome over the prayer hall
            rc = np.asarray(rect.exterior.coords)[:4]
            side = min(math.dist(rc[0], rc[1]), math.dist(rc[1], rc[2]))
            cc = poly.centroid if poly.contains(poly.centroid) else poly.representative_point()
            if not MOSQUE_FIX.get(b["id"], {}).get("no_dome"):
                dome(m, cc.x, cc.y, top, MOSQUE_FIX[b["id"]]["dome_d"] / 2 if b["id"] in MOSQUE_FIX else min(side * .36, 16.0))
                mosques.append((poly, top - g0, g0))
            for sx, sy, sr in b.get("small_domes", []):  # U83: the porticoes' small domes on a mosque's terrace
                if poly.contains(Point(sx, sy)):
                    dome(m, sx, sy, top, sr)
            for tx, ty in b.get("turrets", []):  # U83: domed turrets at the hall's corners
                revolve(m["stone"], tx, ty, top - 2.0, [(2.3, 0), (2.3, 5.0), (2.6, 5.0), (2.6, 5.4)], STONE, seg=12)
                dome(m, tx, ty, top + 3.4, 2.0)
        rc = tuple(int(v * .9) for v in tint[:3]) + (255,)
        m["roof_flat"].tri([(v[0], v[1], top) for v in verts], [(0, 0, 1)] * len(verts), [(v[0] / 4, v[1] / 4) for v in verts],
                           [rc] * len(verts), list(tri))  # under a hipped roof it stays hidden
        if hip:
            hip_roof(m["roof_tile"], np.asarray(rect.exterior.coords)[:4], top)
        elif UE_ON and roof == "roof_flat" and n >= 2 and not b.get("mosque") and not shape_roof:
            parapet(m["solid"], poly, top, .95, tint)  # the desktop world (U53.5): a parapet round the flat roof
        if roof_h > .5 and shape_roof in ("dome", "onion", "cone", "pyramidal"):  # the part's own roof shape
            cc = poly.centroid if poly.contains(poly.centroid) else poly.representative_point()
            rcol = (osm_colour(b.get("roof_colour")) or (150, 156, 162)) + (255,)
            if shape_roof == "dome":
                prof = [(r_eq * math.cos(t), roof_h * math.sin(t)) for t in np.linspace(0, math.pi / 2, 9)]
            elif shape_roof == "onion":
                prof = [(r_eq * f, roof_h * z) for f, z in ((1, 0), (1.12, .15), (1.15, .3), (1.02, .48), (.7, .66), (.32, .82), (.12, .93), (0, 1))]
            else:
                prof = [(r_eq, 0), (0, roof_h)]
            revolve(m["lead"], cc.x, cc.y, top, prof, rcol, seg=4 if shape_roof == "pyramidal" else 16)
        if UE_ON and roof == "roof_flat" and poly.area > 40 and not b.get("mosque"):  # dishes, solar water heaters, antennas,
            inner = poly.buffer(-1.2)  # chimneys and condensers on the flat roofs, about one per 45 m2, up to 14
            if not inner.is_empty:
                x0_, y0_, x1_, y1_ = inner.bounds
                for kk2 in range(min(14, int(poly.area / 45) + 1)):
                    j = h32(f"{hs}:roof:{kk2}")
                    px, py = x0_ + (j % 1000) / 1000 * (x1_ - x0_), y0_ + (j // 1000 % 1000) / 1000 * (y1_ - y0_)
                    if inner.contains(Point(px, py)):
                        kind = ("dish", "dish", "dish", "solar", "solar", "antenna", "chimney", "ac_roof")[j // 1000000 % 8]
                        turn = math.radians(-35 + j % 30) if kind in ("dish", "solar") else (j % 360) * math.pi / 180  # to the south-south-east (Türksat)
                        STREET["roof"].append((px, py, top, turn, kind))
        if roof == "roof_flat" and n >= 3 and poly.area > 60:  # on the roof: a stair housing and water tanks
            hc = np.asarray(poly.representative_point().coords[0])
            if poly.buffer(-2.0).contains(Point(*hc)):
                obox(m["solid"], hc - np.array([1.25, 0]), np.array([0.0, 1.0]), 2.5, 2.5, top, top + 2.6, tint)
                for kk2 in range(1 + hs % 3):
                    tp = hc + np.array([1.2 + kk2 * 1.4, 1.0])
                    if poly.contains(Point(*tp)):
                        inst[key(*tp)].append((tp[0], tp[1], top, 0.0, 1.0, "tank"))
# minarets: the ones OpenStreetMap maps (nodes or small footprints), and one at a corner of a mosque of over 150 m² that
# has none within 40 m; the height from the tag, else 2.6 times the mosque's walls (25-60 m)
n_min = 0
mins = [mi for mi in osm.minarets if AREA.contains(Point(*mi["xy"]))]
for poly, wall, g0 in mosques:
    if poly.area > 150 and not any(poly.buffer(40).contains(Point(*mi["xy"])) for mi in mins):
        rc = np.asarray(poly.minimum_rotated_rectangle.exterior.coords)[:4]
        corner = rc[int(np.argmin(rc[:, 0] + rc[:, 1]))]
        cpt = np.asarray(poly.centroid.coords[0])
        pos = corner + (cpt - corner) / max(np.linalg.norm(cpt - corner), 1e-6) * 2.5
        mins.append({"xy": tuple(pos), "r": 1.5, "height": None, "wall": wall})
for mi in mins:
    x, y = mi["xy"]
    near = [w for poly, w, _ in mosques if poly.buffer(60).contains(Point(x, y))]
    H = mi["height"] or min(60.0, max(25.0, 2.6 * (mi.get("wall") or (near[0] if near else 14.0))))
    z = float(elev_xy(np.array([x]), np.array([y]))[0])
    minaret(tiles[key(x, y)], x, y, z, H, mi["r"])
    n_min += 1
if KIT_ON:
    print("façade kit (U54):", dict(kit_count), flush=True)
print("buildings done:", len(bshapes), "pieces;", trimmed, "trimmed back from roads;", len(mosques), "domes,", n_min, "minarets", flush=True)
if STEP_ON:
    _l = np.array(step_stat["lift"] or [0.0])
    print("ground floor steps (U58):", step_stat["walls"], "street walls,", step_stat["steps"], "steps;", len(step_stat["lift"]),
          "buildings raised, median", round(float(np.median(_l)), 2), "m, 90%", round(float(np.percentile(_l, 90)), 2), "m,",
          int((_l >= STEP_MAX - .01).sum()), "at the 4.5 m cap", flush=True)

# pavements with kerbs, courtyards, green, per square -------------------------------------
rtree = STRtree([r["poly"] for r in road_polys])
btree = STRtree(bshapes)
green_u = unary_union([g["shape"] for g in osm.green]) if osm.green else Polygon()
plaza_u = unary_union(osm.plazas).difference(green_u) if osm.plazas else Polygon()
plaza_b = plaza_u.buffer(.3)  # (U87.5: what touches a square)
keys = sorted({key(x, y) for x in np.arange(AX0, AX1 + TILE, TILE) for y in np.arange(AY0, AY1 + TILE, TILE)})
for k in keys:
    sq = box(k[0] * TILE, k[1] * TILE, (k[0] + 1) * TILE, (k[1] + 1) * TILE)
    if not sq.intersects(AREA):
        continue
    clip = sq.intersection(AREA)
    near = [road_polys[i] for i in rtree.query(sq.buffer(20)) if road_polys[i].get("id") not in DRAPED_WAYS]  # (U83.5: İstiklal's band, not drawn, no hole either)
    blds = [bshapes[i] for i in btree.query(sq.buffer(20))]
    bu = unary_union(blds) if blds else Polygon()
    roads_u = unary_union([r["poly"] for r in near]) if near else Polygon()
    for r in near:
        if r.get("extra"):
            part = r["poly"].intersection(clip)
            for g in [part] if isinstance(part, Polygon) else getattr(part, "geoms", []):
                if isinstance(g, Polygon) and g.area > .2:
                    flat_poly(tiles[k]["asphalt"], g, r["lift"], 6.0, WHITE, cell=20.0)
    walk = Polygon()
    if near:
        band = unary_union([r["line"].buffer(r["w"] / 2 + 2.6, cap_style="flat") for r in near if r["walk"]])
        walk = band.difference(roads_u).difference(bu).intersection(clip)
        if IST_AREA is not None:  # U88.2: no sidewalk on İstiklal's granite
            walk = walk.difference(IST_AREA)
        walk = unary_union([g for g in ([walk] if isinstance(walk, Polygon) else getattr(walk, "geoms", [])) if isinstance(g, Polygon)])
        for g in [walk] if isinstance(walk, Polygon) else getattr(walk, "geoms", []):
            if isinstance(g, Polygon) and g.area > 1:
                flat_poly(tiles[k]["paving"], g, PAVE, 2.5, WHITE, cell=20.0)
                if UE_ON:
                    SIDEWALKS.append(g)
        # kerbs: where a sidewalk meets the carriageway, a stone face from the road up to the sidewalk and its top edge
        kl = walk.boundary.intersection(roads_u.buffer(.08)) if not walk.is_empty else None
        for ln in [] if kl is None else ([kl] if isinstance(kl, LineString) else [q for q in getattr(kl, "geoms", []) if isinstance(q, LineString)]):
            c2 = np.asarray(ln.coords)
            if len(c2) < 2:
                continue
            zz = elev_xy(c2[:, 0], c2[:, 1])
            for (p0, z0), (p1, z1) in zip(zip(c2[:-1], zz[:-1], strict=True), zip(c2[1:], zz[1:], strict=True), strict=True):
                L = math.dist(p0, p1)
                if L < .05:
                    continue
                tiles[k]["kerb"].tri([(p0[0], p0[1], z0 + .2), (p1[0], p1[1], z1 + .2), (p1[0], p1[1], z1 + PAVE), (p0[0], p0[1], z0 + PAVE)],
                                     [(0, 0, 1)] * 4, [(0, 0), (L / 2, 0), (L / 2, .14), (0, .14)], [(200, 198, 192, 255)] * 4, [0, 1, 2, 0, 2, 3])
    # courtyards and gaps: what is left of the square (not road, sidewalk, building or green) in stone paving
    rest = clip.intersection(unary_union([bu.buffer(25.0), roads_u.buffer(30.0)])).difference(roads_u).difference(walk).difference(bu).difference(green_u).difference(plaza_u)  # near buildings and streets only
    for g in [rest] if isinstance(rest, Polygon) else getattr(rest, "geoms", []):
        if isinstance(g, Polygon) and g.area > 4:
            if UE_ON and g.intersects(plaza_b):
                # U87.5: a piece beside a granite square (İstiklal's area is 6-13 m of a 15-20 m avenue) in its granite at its
                # height: in cobble 5 cm higher, its open edge showed the terrain's grass as a line, and the avenue in patches
                flat_poly(tiles[k]["granite"], g, .35, 3.0, WHITE, cell=10.0)
                continue
            # (U83.5: 20 m pieces, not 28: on a slope the terrain rose up to 0.56 m over a 28 m piece, through its 0.4 m, and
            # its grass showed between İstiklal and its buildings; 0.29 m over 20 m)
            flat_poly(tiles[k]["cobble"], g, .4, 2.2, (226, 222, 214, 255), cell=20.0)
if not plaza_u.is_empty:  # U83.4: the squares in granite slabs (cobble where Unreal is off), over the ground, under the sidewalks
    for k in keys:
        sq = box(k[0] * TILE, k[1] * TILE, (k[0] + 1) * TILE, (k[1] + 1) * TILE)
        if not sq.intersects(plaza_u):
            continue
        near = [road_polys[i]["poly"] for i in rtree.query(sq) if road_polys[i].get("id") not in DRAPED_WAYS]
        blds = [bshapes[i] for i in btree.query(sq)]
        part = plaza_u.intersection(sq)
        if near:
            part = part.difference(unary_union(near))
        if blds:
            part = part.difference(unary_union(blds))
        for g in [part] if isinstance(part, Polygon) else getattr(part, "geoms", []):
            if isinstance(g, Polygon) and g.area > 1:
                flat_poly(tiles[k]["granite" if UE_ON else "paving"], g, .35, 3.0, WHITE, cell=10.0)  # (10 m: the terrain's own grid)
    print("plazas:", len(osm.plazas), "areas, %.0f m2 in granite" % plaza_u.area, flush=True)
print("pavements, kerbs and courtyards done", flush=True)
for g in osm.green:
    shp = g["shape"]
    for q in [shp] if isinstance(shp, Polygon) else [p for p in getattr(shp, "geoms", []) if isinstance(p, Polygon)]:
        for k in {key(x, y) for x in np.arange(q.bounds[0], q.bounds[2] + TILE, TILE) for y in np.arange(q.bounds[1], q.bounds[3] + TILE, TILE)}:
            part = q.intersection(box(k[0] * TILE, k[1] * TILE, (k[0] + 1) * TILE, (k[1] + 1) * TILE))
            over = [road_polys[i]["poly"] for i in rtree.query(part)]
            if over:  # a park's outline often runs over the street beside it
                part = part.difference(unary_union(over))
            for p in [part] if isinstance(part, Polygon) else [p for p in getattr(part, "geoms", []) if isinstance(p, Polygon)]:
                if p.area > 4:
                    flat_poly(tiles[k]["grass"], p, .3, 4.0, WHITE, cell=28.0)
        if g["kind"] in ("park", "garden", "wood", "forest", "cemetery", "recreation_ground", "village_green"):
            x0, y0, x1, y1 = q.bounds
            sp = 9.0 if g["kind"] in ("wood", "forest") else 14.0
            for gx in np.arange(x0, x1, sp):
                for gy in np.arange(y0, y1, sp):
                    j = h32(f"{gx:.0f},{gy:.0f}")
                    px, py = gx + (j % 100) / 100 * sp * .8, gy + (j // 100 % 100) / 100 * sp * .8
                    if q.contains(Point(px, py)):
                        osm.trees.append((px, py))
print("green done", flush=True)

# props, instanced: trees, parked cars, street lamps (and the water tanks above) --------------------
road_u = STRtree([r["poly"] for r in road_polys])
for t_i, (x, y) in enumerate(osm.trees):
    if not AREA.contains(Point(x, y)) or road_u.query(Point(x, y), predicate="intersects").size or btree.query(Point(x, y), predicate="intersects").size:
        continue
    j = h32(t_i * 7919 + int(x))
    z = float(elev_xy(np.array([x]), np.array([y]))[0]) + .3
    inst[key(x, y)].append((x, y, z, (j % 360) * math.pi / 180, .85 + (j % 97) / 97 * .5, f"tree{j % 3}"))
CAR_BAND = 2.2  # m of the carriageway a parked car takes from its kerb (City Sample's 2.0-2.2 m wide, its middle 1.05 m in)
LANE_W = 2.4  # m a moving lane needs at least


def street_layout(r):
    """U53.8 (yürütücü 2026-11-05: "arabalar hala birbirinin içinden geçiyor"): the kerbs a road parks along and its
    moving lanes' offsets from its centre line (negative: the right, the forward side), so that no lane runs through a
    parked car: where the width cannot hold both, a narrow two-way back street parks along its right kerb and its traffic
    goes one way; elsewhere the left kerb's parking goes first, then the right's; the lanes share what is left (forward
    on its right part, back on its left). Before, a 7 m street's lanes ran 0.7 m from its parked
    cars' middles and most of the moving cars drove through them."""
    half = r["w"] / 2
    parks = not (r["service"] or r.get("extra") or r["hw"] in ("motorway", "trunk", "primary"))
    sides = list((-1,) if r["oneway"] and r["w"] < 9 else (-1, 1)) if parks else []
    oneway = r["oneway"]
    per = max(1, r["lanes"]) if oneway else max(1, r["lanes"] // 2)
    n = per if oneway else 2 * per
    if parks and not oneway and per == 1 and r.get("osm_hw") in ("residential", "living_street", "unclassified") \
            and LANE_W <= r["w"] - CAR_BAND < 2 * LANE_W - 1e-6:
        # a back street too narrow for two lanes beside its parked cars (OSM's 6 m): parked along its right kerb, the
        # traffic one way in what is left, as on most of them
        oneway, sides, n = True, [-1], 1
    while sides and r["w"] - CAR_BAND * len(sides) < n * LANE_W - 1e-6:
        sides.pop()
    lo = -half + (CAR_BAND if -1 in sides else 0.0)
    hi = half - (CAR_BAND if 1 in sides else 0.0)
    if oneway:
        return sides, [(lo + (hi - lo) * (i + .5) / per, False) for i in range(per)]
    mid = (lo + hi) / 2
    return sides, [(mid - (mid - lo) * (i + .5) / per, False) for i in range(per)] + [(mid + (hi - mid) * (i + .5) / per, True) for i in range(per)]


PARKED = False  # U49: the boxy parked cars looked like toys (owner: "gerçekten uzak"); off until a proper car model
CARS = [("car_s", c) for c in range(7)] + [("car_h", c) for c in range(7)]
CAR_COLOURS = [(236, 236, 234), (238, 238, 236), (176, 180, 186), (92, 96, 102), (28, 30, 34), (34, 52, 96), (232, 196, 32)]  # white x2, silver, grey, black, blue, taxi
ncar = nlamp = 0
for r in road_polys:
    if r["service"] or r.get("extra") or r["hw"] in ("motorway", "trunk", "primary"):  # no parking on the arteries
        continue
    P = np.asarray(r["line"].coords)
    if len(P) < 2:
        continue
    total = float(np.sum(np.linalg.norm(np.diff(P, axis=0), axis=1)))
    if total < 30:
        continue
    half = r["w"] / 2
    seed = h32(r["line"].wkb_hex[:40])
    for side in street_layout(r)[0] if PARKED or UE_ON else ():  # parked cars along the kerbs that leave the lanes room (street_layout), 5.6 m slots, 10 m clear of the ends
        lane = offset_line(P, side * (half - 1.05))
        for k2, d in enumerate(np.arange(10, total - 10, 5.6)):
            j = h32(f"{seed}:{side}:{k2}")
            if j % 100 >= (60 if UE_ON else 45):
                continue
            (sp, _), = pieces(lane, np.zeros(len(lane)), [(d, d + .5)]) or [(None, None)]
            if sp is None:
                continue
            x, y = sp[0]
            pt = Point(x, y)
            if not AREA.contains(pt) or ROUTE_KEEP.contains(pt) or btree.query(pt, predicate="intersects").size:
                continue
            ang = math.atan2(sp[1][1] - sp[0][1], sp[1][0] - sp[0][0]) + (math.pi if side > 0 and not r["oneway"] else 0.0)  # with the traffic on its side
            z = float(elev_xy(np.array([x]), np.array([y]))[0]) + r["lift"]
            if UE_ON:
                STREET["parked"].append((x, y, z, ang, "car"))
            else:
                inst[key(x, y)].append((x, y, z, ang, 1.0, "%s%d" % CARS[j % len(CARS)]))
            ncar += 1
    if r["walk"] and r["w"] >= 5:  # street lamps on the sidewalk, every 30 m, sides in turn
        for k2, d in enumerate(np.arange(8, total - 8, 30.0)):
            side = 1 if k2 % 2 else -1
            lane = offset_line(P, side * (half + .8))
            (sp, _), = pieces(lane, np.zeros(len(lane)), [(d, d + .5)]) or [(None, None)]
            if sp is None:
                continue
            x, y = sp[0]
            pt = Point(x, y)
            if not AREA.contains(pt) or btree.query(pt, predicate="intersects").size or road_u.query(pt, predicate="intersects").size:
                continue
            ang = math.atan2(sp[1][1] - sp[0][1], sp[1][0] - sp[0][0]) + (math.pi / 2 if side < 0 else -math.pi / 2)  # the arm over the road
            z = float(elev_xy(np.array([x]), np.array([y]))[0]) + PAVE
            inst[key(x, y)].append((x, y, z, ang, 1.0, "lamp"))
            nlamp += 1
print("props done:", sum(map(len, inst.values())), "instances;", ncar, "parked cars,", nlamp, "lamps", flush=True)

# the desktop world's moving street life: traffic lanes (right-hand, one per direction or half the lanes each way), walks
# along both sidewalks and the pedestrian streets, benches and bins on the sidewalks; points only inside the area and
# off the buildings, heights on the drawn surfaces (the road's lift, the sidewalk's top), bridges graded as drawn.
SPEED = {"motorway": 22.0, "trunk": 19.0, "primary": 14.0, "secondary": 12.0, "tertiary": 11.0, "unclassified": 9.0, "residential": 8.0}


def _runs(pts, zs, ok):
    """The pieces of a polyline whose points pass ok, at least 30 m long."""
    out, cur = [], []
    for p_, z_, k_ in zip(pts, zs, ok, strict=True):
        if k_:
            cur.append((p_[0], p_[1], z_))
        else:
            if len(cur) > 1:
                out.append(cur)
            cur = []
    if len(cur) > 1:
        out.append(cur)
    return [c for c in out if sum(math.dist(a[:2], b[:2]) for a, b in zip(c, c[1:])) >= 30]


if UE_ON:
    SIDE = unary_union(SIDEWALKS).buffer(.3) if SIDEWALKS else Polygon()
    prepare(SIDE)
    for r in road_polys:
        if r.get("extra"):
            continue
        P = np.asarray(densify(list(r["line"].coords), 10.0))
        if len(P) < 2:
            continue
        hz = ground_h(P)
        if r.get("bridge"):
            Lc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
            hz = hz[0] + (hz[-1] - hz[0]) * Lc / max(Lc[-1], 1e-6)
        hz = bridge_heights({"hw": r["osm_hw"]}, P, hz)
        half = r["w"] / 2
        if not r["service"] and r["w"] >= 5:
            for off, back in street_layout(r)[1]:  # clear of the parked cars
                Q = offset_line(P, off)
                ok = [AREA.contains(Point(*q)) and not btree.query(Point(*q).buffer(1.0), predicate="intersects").size for q in Q]  # off the buildings
                qz = ground_h(Q) if r.get("tilt") else hz  # (U87.3: a tilted road's own height under the lane)
                for run in _runs(Q, qz + r["lift"] + .05, ok):
                    STREET["lanes"].append({"p": run[::-1] if back else run, "v": SPEED.get(r["hw"], 8.0)})
        if r["walk"]:
            ped = r["hw"] == "pedestrian"
            offs = (-half * .5, half * .5) if ped else (-(half + 1.3), half + 1.3)
            # U62.16: tested every 2 m (at 10 m a walk ran on across a junction's roadway between two pavements), kept
            # every 10 m (and each piece's ends)
            P2 = np.asarray(densify(P.tolist(), 2.0))
            _c = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))])
            _c2 = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P2, axis=0), axis=1))])
            hz2 = np.interp(_c2, _c, hz)
            for off in offs:
                Q = offset_line(P2, off)
                ok = [AREA.contains(Point(*q)) and not btree.query(Point(*q), predicate="intersects").size and (ped or SIDE.contains(Point(*q))) for q in Q]
                # (U87.3: the draped sidewalks, a tilted street and İstiklal's draped granite: the ground under each point)
                gq = ground_h(Q) if (r.get("tilt") or not ped or r.get("id") in DRAPED_WAYS) else hz2
                lq = .35 if r.get("id") in DRAPED_WAYS else (r["lift"] if ped else PAVE)
                for run in _runs(Q, gq + lq, ok):
                    run = run[::5] + ([run[-1]] if (len(run) - 1) % 5 else [])
                    STREET["walks"].append({"p": run, "d": 4 if ped else (2 if r["hw"] in ("primary", "secondary") else 1)})
            if not ped and r["w"] >= 6:  # a bench (back to the buildings) or a bin every 45 m, sides in turn
                total = float(np.sum(np.linalg.norm(np.diff(P, axis=0), axis=1)))
                for k2, d in enumerate(np.arange(20, total - 15, 45.0)):
                    side = 1 if k2 % 2 else -1
                    kind = ("bench", "bin", "bench", "bin", "bollards")[h32(f"{r['line'].wkb_hex[:24]}:{k2}") % 5]
                    lane = offset_line(P, side * (half + (1.9 if kind == "bench" else .45)))
                    (sp, _), = pieces(lane, np.zeros(len(lane)), [(d, d + .5)]) or [(None, None)]
                    if sp is None:
                        continue
                    x, y = sp[0]
                    pt = Point(x, y)
                    if not AREA.contains(pt) or btree.query(pt, predicate="intersects").size or road_u.query(pt, predicate="intersects").size:
                        continue
                    ang = math.atan2(sp[1][1] - sp[0][1], sp[1][0] - sp[0][0]) + (-math.pi / 2 if side > 0 else math.pi / 2)  # facing the road
                    STREET["furniture"].append((x, y, float(elev_xy(np.array([x]), np.array([y]))[0]) + PAVE, ang, kind))
    print("street life:", {k: len(v) for k, v in STREET.items()}, flush=True)


def shade(col, nrm, k=.28):
    """A vertex colour lit a little from above (the props have no texture): darker on the sides and underneath."""
    f = 1 - k * (1 - max(min(nrm[2], 1.0), -1.0)) / 2
    return tuple(int(c * f) for c in col[:3]) + (255,)


def add_box(m, x0, x1, y0, y1, z0, z1, col, top=None, sides=None):
    for q, nrm in (([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], (0, 0, 1)), ([(x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)], (0, 0, -1)),
                   ([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], (0, -1, 0)), ([(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], (0, 1, 0)),
                   ([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], (1, 0, 0)), ([(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], (-1, 0, 0))):
        c = top if (top and nrm[2] > 0) else sides[nrm] if sides and nrm in sides else col
        m.tri(q, [nrm] * 4, [(0, 0)] * 4, [shade(c, nrm)] * 4, [0, 1, 2, 0, 2, 3])


def add_cyl(m, cx, cy, z0, z1, r, col, seg=10, axis="z", r2=None):
    r2 = r if r2 is None else r2
    for k in range(seg):
        a0, a1 = 2 * math.pi * k / seg, 2 * math.pi * (k + 1) / seg
        if axis == "z":
            q = [(cx + r * math.cos(a0), cy + r * math.sin(a0), z0), (cx + r * math.cos(a1), cy + r * math.sin(a1), z0),
                 (cx + r2 * math.cos(a1), cy + r2 * math.sin(a1), z1), (cx + r2 * math.cos(a0), cy + r2 * math.sin(a0), z1)]
            nrm = (math.cos((a0 + a1) / 2), math.sin((a0 + a1) / 2), 0)
        else:  # along y (a wheel): centre (cx, z0) in x-z, from y = cy to y = z1
            q = [(cx + r * math.cos(a0), cy, z0 + r * math.sin(a0)), (cx + r * math.cos(a1), cy, z0 + r * math.sin(a1)),
                 (cx + r * math.cos(a1), z1, z0 + r * math.sin(a1)), (cx + r * math.cos(a0), z1, z0 + r * math.sin(a0))]
            nrm = (math.cos((a0 + a1) / 2), 0, math.sin((a0 + a1) / 2))
        m.tri(q, [nrm] * 4, [(0, 0)] * 4, [shade(col, nrm)] * 4, [0, 1, 2, 0, 2, 3])
    if axis == "z":  # top cap
        ring = [(cx + r2 * math.cos(2 * math.pi * k / seg), cy + r2 * math.sin(2 * math.pi * k / seg), z1) for k in range(seg)]
        m.tri(ring, [(0, 0, 1)] * seg, [(0, 0)] * seg, [shade(col, (0, 0, 1))] * seg, [x for k in range(1, seg - 1) for x in (0, k, k + 1)])


def car_mesh(style, colour):
    """A parked car, about 200 triangles, x forward, on the ground: body, glasshouse, wheels, lamps."""
    m = Mesh()
    col = CAR_COLOURS[colour]
    glass = (36, 44, 56)
    Lc = 4.5 if style == "s" else 4.1
    add_box(m, 0, Lc, -.88, .88, .32, .82, col)  # body
    add_box(m, .05, .55, -.86, .86, .28, .62, col, sides={(1, 0, 0): (40, 40, 44)})  # nose with a dark grille face
    c0, c1 = (1.25, 3.25) if style == "s" else (1.05, 3.85)
    add_box(m, c0, c1, -.78, .78, .82, 1.42, glass, top=col)  # glasshouse: glass round, the roof in the body's colour
    add_box(m, c0 + .25, c1 - .3, -.79, .79, 1.4, 1.44, col)
    for x in (.85, Lc - .85):
        for s2 in (-1, 1):
            add_cyl(m, Lc - x, s2 * .74, .33, s2 * .92, .33, (26, 26, 28), seg=8, axis="y")
    add_box(m, Lc - .02, Lc + .01, -.78, -.48, .62, .72, (240, 240, 228))  # headlamps (front is +x)
    add_box(m, Lc - .02, Lc + .01, .48, .78, .62, .72, (240, 240, 228))
    add_box(m, -.01, .02, -.8, -.5, .64, .74, (180, 30, 30))  # tail lamps
    add_box(m, -.01, .02, .5, .8, .64, .74, (180, 30, 30))
    m.p = [(x - Lc / 2, y, z) for x, y, z in m.p]  # centred on its middle
    return m


def lamp_mesh():
    m = Mesh()
    add_cyl(m, 0, 0, 0, 7.5, .09, (64, 68, 74), seg=8, r2=.06)  # pole
    add_box(m, 0, 1.6, -.04, .04, 7.3, 7.38, (64, 68, 74))  # arm, towards +x
    add_box(m, 1.3, 1.95, -.16, .16, 7.18, 7.3, (64, 68, 74), sides={(0, 0, -1): (250, 246, 224)})  # head, lit underside
    return m


def tank_mesh():
    m = Mesh()
    for dx in (-.5, .5):
        add_box(m, dx - .05, dx + .05, -.4, .4, 0, .4, (120, 120, 118))  # stand
    add_cyl(m, 0, 0, .4, 1.6, .55, (228, 228, 222), seg=12)
    return m


def tree_mesh(variant):
    """A street tree, about 400 triangles: a trunk and a crown of six jittered clumps in two greens."""
    rng = np.random.default_rng(variant + 5)
    greens = [((70, 104, 48), (92, 126, 60)), ((58, 92, 46), (78, 114, 56)), ((84, 112, 52), (104, 134, 64))][variant]
    m = Mesh()
    add_cyl(m, 0, 0, 0, 3.0, .2, (96, 76, 58), seg=6, r2=.14)
    for c in range(6):
        cx, cy, cz = rng.normal(0, .9), rng.normal(0, .9), 4.2 + rng.normal(0, .7)
        r = 1.5 + rng.uniform(0, .7)
        col = greens[c % 2]
        rings = []
        for rr, zz in ((0, 1), (.71, .71), (1, 0), (.71, -.71), (0, -1)):
            jit = 1 + rng.normal(0, .1, 8)
            rings.append([(cx + r * rr * jit[k] * math.cos(2 * math.pi * k / 8), cy + r * rr * jit[k] * math.sin(2 * math.pi * k / 8), cz + r * zz * .85)
                          for k in range(8)])
        for li in range(4):
            for k in range(8):
                quad = [rings[li][k], rings[li][(k + 1) % 8], rings[li + 1][(k + 1) % 8], rings[li + 1][k]]
                nrm = [tuple(np.array([q[0] - cx, q[1] - cy, q[2] - cz]) / (np.linalg.norm([q[0] - cx, q[1] - cy, q[2] - cz]) or 1)) for q in quad]
                m.tri(quad, nrm, [(0, 0)] * 4, [shade(col, nv, .45) for nv in nrm], [0, 2, 1, 0, 3, 2])
    return m


PROPS = {f"tree{v}": tree_mesh(v) for v in range(3)}
PROPS.update({f"car_{s2}{c}": car_mesh(s2, c) for s2 in ("s", "h") for c in range(7)})
PROPS["lamp"], PROPS["tank"] = lamp_mesh(), tank_mesh()


# ---------------------------------------------------------------- write: glb per square (external textures) and tileset
def ecef(lon, lat, h):
    a, e2 = 6378137.0, 6.69437999014e-3
    la, lo = np.radians(lat), np.radians(lon)
    n = a / np.sqrt(1 - e2 * np.sin(la) ** 2)
    return np.stack([(n + h) * np.cos(la) * np.cos(lo), (n + h) * np.cos(la) * np.sin(lo), (n * (1 - e2) + h) * np.sin(la)], -1)


def enu_frame(lon, lat):
    la, lo = math.radians(lat), math.radians(lon)
    e = np.array([-math.sin(lo), math.cos(lo), 0])
    n = np.array([-math.sin(la) * math.cos(lo), -math.sin(la) * math.sin(lo), math.cos(la)])
    u = np.array([math.cos(la) * math.cos(lo), math.cos(la) * math.sin(lo), math.sin(la)])
    return e, n, u


def linear(c):
    """Vertex colours are linear in glTF (textures are sRGB): the sRGB tints here are converted, alpha kept."""
    c = np.asarray(c, dtype=np.float64) / 255
    c[:, :3] = c[:, :3] ** 2.2
    return np.round(c * 255).astype(np.uint8)


Q = 1 / 50  # m per position step: 16-bit positions (KHR_mesh_quantization) reach +-655 m round a square's centre


def write_glb(path, meshes, trees, origin):
    """glTF y-up in the square's east-north-up frame (x east, y up, z south); the tile transform places it. Positions are
    16-bit (dequantised by the node's scale), normals 8-bit, indices 16-bit where they fit; trees are instanced."""
    lon0, lat0 = origin
    o = ecef(lon0, lat0, 0.0)
    e, n, u = enu_frame(lon0, lat0)
    bin_, views, accs, mats, images, texs, img_index = bytearray(), [], [], [], [], [], {}

    def add(arr, target, comp, typ, count, normalized=False, minmax=None, stride=None):
        nonlocal bin_
        while len(bin_) % 4:
            bin_ += b"\0"
        raw = np.ascontiguousarray(arr).tobytes()
        view = {"buffer": 0, "byteOffset": len(bin_), "byteLength": len(raw)}
        if target:
            view["target"] = target
        if stride:
            view["byteStride"] = stride
        views.append(view)
        bin_ += raw
        acc = {"bufferView": len(views) - 1, "componentType": comp, "count": int(count), "type": typ}
        if normalized:
            acc["normalized"] = True
        if minmax is not None:
            acc["min"], acc["max"] = minmax
        accs.append(acc)
        return len(accs) - 1

    def to_local(p_en_up):  # metres in the global plane (x, y) and height -> the square's glTF frame
        lon, lat = ll(p_en_up[:, 0], p_en_up[:, 1])
        w = ecef(lon, lat, p_en_up[:, 2]) - o
        return np.stack([w @ e, w @ u, -(w @ n)], 1)

    def primitive(m, name, quantise=True, loc=None):
        p = np.asarray(m.p, dtype=np.float64)
        loc = to_local(p) if loc is None else loc
        nv = np.asarray(m.n, dtype=np.float32)
        nrm = np.stack([nv[:, 0], nv[:, 2], -nv[:, 1]], 1)
        cnt = len(loc)
        if quantise:
            qp = np.zeros((cnt, 4), np.int16)
            qp[:, :3] = np.clip(np.round(loc / Q), -32767, 32767)
            pos = add(qp, 34962, 5122, "VEC3", cnt, minmax=(qp[:, :3].min(0).tolist(), qp[:, :3].max(0).tolist()), stride=8)
        else:
            pos = add(loc.astype(np.float32), 34962, 5126, "VEC3", cnt, minmax=(loc.min(0).tolist(), loc.max(0).tolist()))
        qn = np.zeros((cnt, 4), np.int8)
        qn[:, :3] = np.clip(np.round(nrm * 127), -127, 127)
        attrs = {"POSITION": pos, "NORMAL": add(qn, 34962, 5120, "VEC3", cnt, normalized=True, stride=4)}
        if any(c != WHITE for c in m.c):  # all white: no colour attribute (glTF's default)
            attrs["COLOR_0"] = add(linear(m.c), 34962, 5121, "VEC4", cnt, normalized=True)
        tex = MATS[name]
        mat = {"name": name, "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": .92}}
        if name in ("kerb", "solid"):
            mat["doubleSided"] = True
        if tex:
            attrs["TEXCOORD_0"] = add(np.asarray(m.uv, dtype=np.float32), 34962, 5126, "VEC2", cnt)
            if tex not in img_index:
                images.append({"uri": f"../tex/{tex}?v={TEXV[tex]}"})
                texs.append({"source": len(images) - 1, "sampler": 0})
                img_index[tex] = len(texs) - 1
            mat["pbrMetallicRoughness"]["baseColorTexture"] = {"index": img_index[tex]}
        mats.append(mat)
        idx = np.asarray(m.i, dtype=np.uint32)
        small = cnt < 65535
        ia = add(idx.astype(np.uint16 if small else np.uint32), 34963, 5123 if small else 5125, "SCALAR", len(idx))
        return {"attributes": attrs, "indices": ia, "material": len(mats) - 1}

    prims = [primitive(m, name) for name, m in meshes.items() if m.i]
    nodes, meshes_out = [], []
    if prims:
        meshes_out.append({"primitives": prims})
        nodes.append({"mesh": 0, "scale": [Q, Q, Q]})
    by_variant = defaultdict(list)
    for t in trees:
        by_variant[t[5]].append(t)
    for v, ts in by_variant.items():
        tm = PROPS[v]
        tp = np.asarray(tm.p, dtype=np.float64)
        tloc = np.stack([tp[:, 0], tp[:, 2], -tp[:, 1]], 1)  # metres, glTF y-up
        meshes_out.append({"primitives": [primitive(tm, "prop", quantise=False, loc=tloc)]})
        arr = np.asarray([t[:5] for t in ts], dtype=np.float64)
        tr = to_local(arr[:, :3]).astype(np.float32)
        ang = arr[:, 3]
        rot = np.stack([np.zeros_like(ang), np.sin(ang / 2), np.zeros_like(ang), np.cos(ang / 2)], 1).astype(np.float32)  # about y (up)
        sc = np.repeat(arr[:, 4:5], 3, axis=1).astype(np.float32)
        ext = {"attributes": {"TRANSLATION": add(tr, None, 5126, "VEC3", len(tr)), "ROTATION": add(rot, None, 5126, "VEC4", len(rot)),
                              "SCALE": add(sc, None, 5126, "VEC3", len(sc))}}
        nodes.append({"mesh": len(meshes_out) - 1, "extensions": {"EXT_mesh_gpu_instancing": ext}})
    if not nodes:
        return False
    used = ["KHR_mesh_quantization"] + (["EXT_mesh_gpu_instancing"] if by_variant else [])
    gl = {"asset": {"version": "2.0", "generator": "electro-web build_offline_city.py"}, "extensionsUsed": used, "extensionsRequired": used,
          "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": meshes_out, "materials": mats,
          "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(bin_)}],
          "samplers": [{"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497}]}
    if images:
        gl["images"], gl["textures"] = images, texs
    js = json.dumps(gl, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    while len(bin_) % 4:
        bin_ += b"\0"
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bin_)))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(bin_), 0x004E4942) + bytes(bin_))
    return True


(OUT / "tiles").mkdir(parents=True, exist_ok=True)
for old in (OUT / "tiles").glob("*.glb"):
    old.unlink()
children, total, tris = [], 0, 0
SHOW = 3000.0  # m: a square is drawn within about this distance (geometric error of its parent, below)
NEAR = 18.5  # geometric error of a square's far version: the detailed one replaces it within about 700 m (screen-space error 16)


def coarse(meshes):
    """The far version of a square: walls, roofs, roads and grass with their colours baked in (the photographs' average
    tones), without texture coordinates, pavements, kerbs, markings, balconies or props. About a sixth of the size."""
    groups = {"c_wall": [("facade_a", .84), ("facade_b", .84), ("facade_c", .84), ("facade_d", .84), ("facade_e", .84), ("facade_f", .84),
                         ("ground", .8), ("ground_a", .8), ("ground_b", .8), ("stone", .9), ("plaster_kit", .9), ("palace", .92), ("tower", (110, 124, 138)), ("office", (150, 128, 112)),
                         ("shop_a", (118, 116, 118)), ("shop_b", (118, 116, 118)), ("shop_c", (118, 116, 118)), ("shop_d", (118, 116, 118))],
              "c_roof": [("roof_flat", .78), ("roof_tile", (178, 92, 62)), ("lead", .9)], "c_road": [("asphalt", (96, 98, 102))], "c_grass": [("grass", (98, 132, 72))]}
    out = {}
    for name, parts in groups.items():
        m = Mesh()
        for src, col in parts:
            q = meshes.get(src)
            if not q or not q.i:
                continue
            cs = [(tuple(int(v * col) for v in c[:3]) + (255,)) for c in q.c] if isinstance(col, float) else [col + (255,)] * len(q.c)
            m.tri(q.p, q.n, [(0.0, 0.0)] * len(q.p), cs, q.i)
        if m.i:
            out[name] = m
    return out


def stamp(path):
    return hashlib.md5(path.read_bytes()).hexdigest()[:8]


far_total = 0
for k in sorted(set(tiles) | set(inst)):
    meshes = tiles[k]
    cx, cy = (k[0] + .5) * TILE, (k[1] + .5) * TILE
    lon0, lat0 = ll(cx, cy)
    name = f"{k[0]}_{k[1]}.glb"
    if not write_glb(OUT / "tiles" / name, meshes, inst[k], (lon0, lat0)):
        continue
    far = f"{k[0]}_{k[1]}_far.glb"
    has_far = write_glb(OUT / "tiles" / far, coarse(meshes), [], (lon0, lat0))
    if has_far:
        far_total += (OUT / "tiles" / far).stat().st_size
    zs = [z for m in meshes.values() for (_, _, z) in m.p] + [t[2] + 9 for t in inst[k]]
    tris += sum(len(m.i) // 3 for m in meshes.values())
    total += (OUT / "tiles" / name).stat().st_size
    w_, s_ = ll(k[0] * TILE - 30, k[1] * TILE - 30)
    e_, n_ = ll((k[0] + 1) * TILE + 30, (k[1] + 1) * TILE + 30)
    region = [math.radians(w_), math.radians(s_), math.radians(e_), math.radians(n_), min(zs) - 2, max(zs) + 2]
    e, n, u = enu_frame(lon0, lat0)
    o = ecef(lon0, lat0, 0.0)
    T = np.eye(4)
    T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = e, n, u, o
    detail = {"boundingVolume": {"region": region}, "geometricError": 0, "content": {"uri": f"tiles/{name}?v={stamp(OUT / 'tiles' / name)}"}}
    if has_far:  # far: the coarse version; near: the detailed one replaces it (shown until the detailed one has loaded)
        lod = {"boundingVolume": {"region": region}, "geometricError": NEAR, "refine": "REPLACE", "transform": T.flatten("F").tolist(),
               "content": {"uri": f"tiles/{far}?v={stamp(OUT / 'tiles' / far)}"}, "children": [detail]}
    else:
        lod = dict(detail, transform=T.flatten("F").tolist())
    children.append({"boundingVolume": {"region": region}, "geometricError": SHOW / 43, "refine": "ADD", "children": [lod]})
regions = np.array([c["boundingVolume"]["region"] for c in children])
root = {"boundingVolume": {"region": [regions[:, 0].min(), regions[:, 1].min(), regions[:, 2].max(), regions[:, 3].max(),
                                      regions[:, 4].min(), regions[:, 5].max()]}, "geometricError": 5000, "refine": "ADD",
        "children": children}
(OUT / "tileset.json").write_text(json.dumps({"asset": {"version": "1.1"}, "geometricError": 5000, "root": root}))
print(f"{len(children)} squares, {tris / 1e6:.2f} M triangles (and {sum(map(len, inst.values()))} instanced props), {total / 1e6:.1f} MB;"
      f" far versions {far_total / 1e6:.1f} MB")


# ---------------------------------------------------------------- Unreal (electro-v2 U50.2)
# With UNREAL_OUT=<dir> the same city is written for the desktop world (../electro-unreal): per square a plain glTF
# (float positions in metres round the square's centre, no extensions; x east, y up, z south, which the Unreal importer
# turns into X east, Y south, Z up, in cm) with the terrain under it as a mesh of its own material; the props' meshes
# once and their instances as a list; the photographs with their normal and roughness maps; index.json with each
# square's place in the world (Unreal cm, the origin at LON0, LAT0, sea level).
def _gltf(path, prims, name):
    """prims: [(material name, positions (n, 3) in glTF axes, normals, uvs, colours (n, 4) linear 0-1, indices)]."""
    blob, views, accs, meshes_p, mats = bytearray(), [], [], [], []

    def put(arr, comp, typ, target=None, minmax=False):
        nonlocal blob
        while len(blob) % 4:
            blob += b"\0"
        raw = np.ascontiguousarray(arr).tobytes()
        v = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw)}
        if target:
            v["target"] = target
        views.append(v)
        blob += raw
        a = {"bufferView": len(views) - 1, "componentType": comp, "count": int(len(arr)), "type": typ}
        if minmax:
            a["min"], a["max"] = arr.min(0).tolist(), arr.max(0).tolist()
        accs.append(a)
        return len(accs) - 1

    for mname, P, N, UV, C, I in prims:
        mats.append({"name": mname, "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": 0.9}})
        attrs = {"POSITION": put(P.astype(np.float32), 5126, "VEC3", 34962, True), "NORMAL": put(N.astype(np.float32), 5126, "VEC3", 34962),
                 "TEXCOORD_0": put(UV.astype(np.float32), 5126, "VEC2", 34962), "COLOR_0": put(C.astype(np.float32), 5126, "VEC4", 34962)}
        meshes_p.append({"attributes": attrs, "indices": put(I.astype(np.uint32), 5125, "SCALAR", 34963), "material": len(mats) - 1})
    g = {"asset": {"version": "2.0", "generator": "electro-web build_offline_city.py (U50.2)"}, "scene": 0, "scenes": [{"nodes": [0]}],
         "nodes": [{"mesh": 0, "name": name}], "meshes": [{"name": name, "primitives": meshes_p}], "materials": mats,
         "accessors": accs, "bufferViews": views, "buffers": [{"byteLength": len(blob), "uri": path.with_suffix(".bin").name}]}
    path.with_suffix(".bin").write_bytes(bytes(blob))
    path.write_text(json.dumps(g, separators=(",", ":")))


def _lin(cs):
    c = np.asarray(cs, dtype=np.float64)[:, :4] / 255.0
    c[:, :3] = np.where(c[:, :3] <= 0.04045, c[:, :3] / 12.92, ((c[:, :3] + 0.055) / 1.055) ** 2.4)
    return c


def _prim(m, mname, cx, cy):
    p = np.asarray(m.p, dtype=np.float64)
    n = np.asarray(m.n, dtype=np.float64)
    P = np.stack([p[:, 0] - cx, p[:, 2], -(p[:, 1] - cy)], 1)
    N = np.stack([n[:, 0], n[:, 2], -n[:, 1]], 1)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9)
    return (mname, P, N, np.asarray(m.uv, dtype=np.float64), _lin(m.c), np.asarray(m.i, dtype=np.int64))


def _terrain(k, cell=10.0):
    """The ground of a square: a grid on the terrain (cell m), uv in metres / 4."""
    x0, y0 = k[0] * TILE, k[1] * TILE
    g = np.arange(0, TILE + cell / 2, cell)
    X, Y = np.meshgrid(x0 + g, y0 + g)
    Z = elev_xy(X.ravel(), Y.ravel()).reshape(X.shape)
    m = Mesh()
    n = len(g)
    idx = []
    zf = Z.ravel()
    for r in range(n - 1):
        for c in range(n - 1):
            a = r * n + c
            if max(zf[a], zf[a + 1], zf[a + n], zf[a + n + 1]) < 1.0:  # the sea (and the coarse grid's shore): the sea plane covers it
                continue
            idx += [a, a + 1, a + n + 1, a, a + n + 1, a + n]
    dzx = np.gradient(Z, cell, axis=1)
    dzy = np.gradient(Z, cell, axis=0)
    nv = np.stack([-dzx.ravel(), -dzy.ravel(), np.ones(Z.size)], 1)
    nv /= np.linalg.norm(nv, axis=1, keepdims=True)
    m.tri([(x, y, z) for x, y, z in zip(X.ravel(), Y.ravel(), Z.ravel(), strict=True)], [tuple(v) for v in nv],
          [(x / 4, y / 4) for x, y in zip(X.ravel(), Y.ravel(), strict=True)], [WHITE] * Z.size, list(upward(np.stack([X.ravel(), Y.ravel()], 1), idx)))
    return m


UE = os.environ.get("UNREAL_OUT")
if UE:
    UOUT = Path(UE)
    (UOUT / "squares").mkdir(parents=True, exist_ok=True)
    (UOUT / "props").mkdir(parents=True, exist_ok=True)
    (UOUT / "tex").mkdir(parents=True, exist_ok=True)
    index = {"origin": {"lon": LON0, "lat": LAT0}, "tile_m": TILE, "squares": [], "props": {}}
    n_tris = 0
    for k in sorted(set(tiles) | set(inst)):
        cx, cy = (k[0] + .5) * TILE, (k[1] + .5) * TILE
        prims = [_prim(m, name, cx, cy) for name, m in tiles[k].items() if m.i]
        n_tris += sum(len(p[5]) // 3 for p in prims)
        name = f"sq_{k[0]}_{k[1]}".replace("-", "m")
        _gltf(UOUT / "squares" / f"{name}.gltf", prims, name)
        ter = _terrain(k)  # the ground, a mesh of its own (its distance field apart from the buildings')
        if ter.i:
            _gltf(UOUT / "squares" / f"ter_{name}.gltf", [_prim(ter, "terrain", cx, cy)], "ter_" + name)
            n_tris += len(ter.i) // 3
        props = [{"m": t[5], "t": [round(t[0] * 100, 1), round(-t[1] * 100, 1), round(t[2] * 100, 1)], "yaw": round(-math.degrees(t[3]), 1), "s": round(t[4], 3)}
                 for t in inst[k]]
        index["squares"].append({"name": name, "ue": [cx * 100, -cy * 100, 0.0], "props": props, "terrain": bool(ter.i)})
    for pname, pm in PROPS.items():
        if pname.startswith("car_"):
            continue
        _gltf(UOUT / "props" / f"{pname}.gltf", [_prim(pm, "prop", 0.0, 0.0)], pname)
        index["props"][pname] = f"props/{pname}.gltf"
    (UOUT / "index.json").write_text(json.dumps(index, separators=(",", ":")))
    ue_pt = lambda x, y, z: [round(x * 100), round(-y * 100), round(z * 100)]  # noqa: E731  (Unreal cm, y south)
    street = {k: [ue_pt(*t[:3]) + [round(-math.degrees(t[3]), 1), t[4]] for t in STREET[k]] for k in ("parked", "roof", "wall", "furniture", "plain")}
    street["lanes"] = [{"p": [c for q in ln["p"] for c in ue_pt(*q)], "v": ln["v"]} for ln in STREET["lanes"]]
    street["walks"] = [{"p": [c for q in w["p"] for c in ue_pt(*q)], "d": w["d"]} for w in STREET["walks"]]
    street["sign_names"] = STREET["sign_names"]  # U54.4: [name, OSM kind] of each "sign:<i>" entry (make_signs.py)
    (UOUT / "street.json").write_text(json.dumps(street, separators=(",", ":")))
    # the photographs: colour (ours for the façades and shops), normal (DirectX) and roughness
    import zipfile
    SRC = {"asphalt": "Asphalt023S", "paving": "PavingStones111", "granite": "PavingStones111", "cobble": "PavingStones070", "grass": "Grass001", "terrain": "Grass001",
           "roof_tile": "RoofingTiles014A", "roof_flat": "Concrete034", "kerb": "Concrete034", "plaster": "Plaster003"}
    for name, asset in SRC.items():
        with zipfile.ZipFile(ACG / f"{asset}_1K-JPG.zip") as z:
            for kind, suffix in (("color", "_Color.jpg"), ("normal", "_NormalDX.jpg"), ("rough", "_Roughness.jpg")):
                src = next((n for n in z.namelist() if n.endswith(suffix)), None)
                if src:
                    (UOUT / "tex" / f"{name}_{kind}.jpg").write_bytes(z.read(src))
    for f in ("facade_a", "facade_b", "facade_c", "shop_a", "shop_b", "shop_c", "ground"):
        (UOUT / "tex" / f"{f}_color.jpg").write_bytes((OUT / "tex" / f"{f}.jpg").read_bytes())
    print(f"unreal: {len(index['squares'])} squares, {n_tris / 1e6:.2f} M triangles, {sum(len(s['props']) for s in index['squares'])} props -> {UOUT}")
    print("shop fronts by kind (U79):", dict(_bay_kinds), flush=True)


# ---------------------------------------------------------------- Unreal: the city's edge (U50.2b)
# Beyond the detailed squares, as far as the terrain grid reaches (about 28 x 13 km, the Asian shore included): every
# OSM building as a plain prism (plaster tints, 40 % tile-red roofs, no texture) and the terrain in 30 m cells, in tiles
# of 1.6 km (Import/istanbul/far/). Away from the camera's usual places, so light geometry is enough.
if UE:
    _dm = json.loads((OUT / "dem.json").read_text())
    W_, N_ = _dm["w"], _dm["n"]
    E_, S_ = W_ + _dm["step"] * (_dm["cols"] - 1), N_ - _dm["step"] * (_dm["rows"] - 1)
    FX0, FY0 = xy(W_, S_)
    FX1, FY1 = xy(E_, N_)
    FT = 1600.0
    detail = {(k[0], k[1]) for k in set(tiles) | set(inst)}

    class Far(osmium.SimpleHandler):
        def __init__(self):
            super().__init__()
            self.b = []

        def area(self, a):
            t = a.tags
            if not t.get("building") or t.get("building:part") or t.get("location") == "underground":  # (U60)
                return
            try:
                ring = [xy(n.lon, n.lat) for n in next(iter(a.outer_rings()))]
            except (osmium.InvalidLocationError, StopIteration):
                return
            if len(ring) < 4:
                return
            cx_, cy_ = sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)
            if not (FX0 < cx_ < FX1 and FY0 < cy_ < FY1) or key(cx_, cy_) in detail or LANDMARK_AREA.contains(Point(cx_, cy_)):
                return
            lv, ht = num(t.get("building:levels")), num(t.get("height"))
            known = bool(ht or lv) or t.get("building") in LOW_TYPES
            self.b.append([ring, ht or (lv * 3.0 + 1.0 if lv else 3.6 + 3.0 * (2 + h32(a.orig_id()) % 4)), h32(a.orig_id()), known])

    far = Far()
    far.apply_file(str(PBF), locations=True)
    if MAH:  # the city's edge too: the unknown heights from the mahalle's shares
        fgroups = defaultdict(list)
        for i_, fb in enumerate(far.b):
            if fb[3]:
                continue
            ring_ = fb[0]
            cxy = Point(sum(p[0] for p in ring_) / len(ring_), sum(p[1] for p in ring_) / len(ring_))
            hit = MAH_TREE.query(cxy, predicate="within")
            if len(hit):
                fgroups[int(hit[0])].append((i_, abs(Polygon(ring_).area)))
        nf = 0
        for gi, items in fgroups.items():
            for i_, n_ in _storeys_by_share(items, MAH[gi][1], "far" + MAH[gi][2]).items():
                far.b[i_][1] = 3.6 + 3.0 * (n_ - 1) + 1.0
                nf += 1
        print("far storeys from İBB's mahalle shares:", nf, flush=True)
    ftiles = defaultdict(lambda: defaultdict(Mesh))
    for ring, ht, hs, _known in far.b:
        try:
            poly = orient(Polygon(ring).buffer(0).simplify(.6), 1.0)
        except Exception:
            continue
        if not isinstance(poly, Polygon) or poly.area < 12:
            continue
        ext = np.asarray(poly.exterior.coords)
        g = float(elev_xy(ext[:, 0], ext[:, 1]).min())
        top = g + ht
        tint = PLASTER[hs % len(PLASTER)] + (255,)
        fk = (int(math.floor(ext[0, 0] / FT)), int(math.floor(ext[0, 1] / FT)))
        m = ftiles[fk]
        for a, bb in zip(ext[:-1], ext[1:], strict=True):
            L = math.dist(a, bb)
            if L < .2:
                continue
            nx, ny = (bb[1] - a[1]) / L, -(bb[0] - a[0]) / L
            m["far_wall"].tri([(a[0], a[1], g - .5), (bb[0], bb[1], g - .5), (bb[0], bb[1], top), (a[0], a[1], top)], [(nx, ny, 0)] * 4,
                              [(0, 0)] * 4, [tint] * 4, [0, 1, 2, 0, 2, 3])
        verts = ext[:-1]
        try:
            tri = upward(verts, earcut.triangulate_float64(verts, np.array([len(verts)], dtype=np.uint32)))
        except Exception:
            continue
        rc = (176, 96, 66, 255) if hs % 5 < 2 and ht < 20 else tuple(int(v * .82) for v in tint[:3]) + (255,)
        m["far_roof"].tri([(v[0], v[1], top) for v in verts], [(0, 0, 1)] * len(verts), [(0, 0)] * len(verts), [rc] * len(verts), list(tri))
    # the far terrain: 30 m cells, not under the detailed squares and not under the sea
    cell = 30.0
    for fx in range(int(math.floor(FX0 / FT)), int(math.ceil(FX1 / FT))):
        for fy in range(int(math.floor(FY0 / FT)), int(math.ceil(FY1 / FT))):
            g_ = np.arange(0, FT + cell / 2, cell)
            X, Y = np.meshgrid(fx * FT + g_, fy * FT + g_)
            Z = elev_xy(X.ravel(), Y.ravel()).reshape(X.shape)
            n_ = len(g_)
            idx, zf = [], Z.ravel()
            for r in range(n_ - 1):
                for c in range(n_ - 1):
                    a = r * n_ + c
                    mx, my = X[r, c] + cell / 2, Y[r, c] + cell / 2
                    if key(mx, my) in detail or max(zf[a], zf[a + 1], zf[a + n_], zf[a + n_ + 1]) < 1.0:
                        continue
                    idx += [a, a + 1, a + n_ + 1, a, a + n_ + 1, a + n_]
            if not idx:
                continue
            dzx, dzy = np.gradient(Z, cell, axis=1), np.gradient(Z, cell, axis=0)
            nv = np.stack([-dzx.ravel(), -dzy.ravel(), np.ones(Z.size)], 1)
            nv /= np.linalg.norm(nv, axis=1, keepdims=True)
            ftiles[(fx, fy)]["far_ground"].tri([tuple(v) for v in zip(X.ravel(), Y.ravel(), Z.ravel(), strict=True)], [tuple(v) for v in nv],
                                               [(x / 8, y / 8) for x, y in zip(X.ravel(), Y.ravel(), strict=True)], [WHITE] * Z.size,
                                               list(upward(np.stack([X.ravel(), Y.ravel()], 1), idx)))
    (UOUT / "far").mkdir(parents=True, exist_ok=True)
    for old in (UOUT / "far").glob("*"):
        old.unlink()
    index["far"] = []
    ftris = 0
    for fk, meshes in sorted(ftiles.items()):
        cx, cy = (fk[0] + .5) * FT, (fk[1] + .5) * FT
        prims = [_prim(m, name, cx, cy) for name, m in meshes.items() if m.i]
        if not prims:
            continue
        name = f"far_{fk[0]}_{fk[1]}".replace("-", "m")
        _gltf(UOUT / "far" / f"{name}.gltf", prims, name)
        ftris += sum(len(p[5]) // 3 for p in prims)
        index["far"].append({"name": name, "ue": [cx * 100, -cy * 100, 0.0]})
    (UOUT / "index.json").write_text(json.dumps(index, separators=(",", ":")))
    print(f"unreal far: {len(far.b)} buildings, {len(index['far'])} tiles, {ftris / 1e6:.2f} M triangles", flush=True)
