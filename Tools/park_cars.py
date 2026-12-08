# U53.8: the parked City Sample cars laid out along the kerbs (outside the editor: it needs the terrain and geometry).
# The city builder's slots (street.json "parked": a 5.6 m grid along each kerb, 60 % taken, for the old boxy cars)
# were too short for these cars (4.4-6.4 m long) and they stood in one another (yürütücü 2026-11-05: "araçlar birbirinin
# içinden geçiyor. Çok fazla parketmiş araç var"). Here each kerb's run of slots becomes a line along which cars stand
# nose to tail at their own lengths with 0.7-1.6 m between them, and empty stretches: about half the kerb taken (SHARE).
# A car that would touch another (at junctions, where two roads' kerbs meet) is left out. Each car stands on the
# terrain at both axles, pitched with the slope, its wheels on the road (the models' tyres reach 5-20 cm under their
# origin: "araç lastikleri yol içine giriyor"). None stands in a moving lane ("arabalar hala birbirinin içinden geçiyor").
#   in:  Import/istanbul/street.json, Import/street/car_bounds.json (import_vehicles.py), the terrain grid (dem.png)
#   out: Import/street/parked_cars.json: [model, colour, x, y, z (cm), yaw, pitch (degrees)]
# Run: uv run --with numpy --with pillow --with shapely python Tools/park_cars.py
import hashlib
import json
import math
import os
import sys

import numpy as np
from PIL import Image
from shapely import STRtree
from shapely.geometry import LineString, Polygon

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vehicle_kinds import PARKED  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHARE = float(os.environ.get("PARK_SHARE", ".5"))  # of each kerb's length
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
# (U55.14: the game's own build's grid, 40.85-41.185 N, where it is; the web's stops at the old area and the islands and
# Sarıyer fell outside it)
DEM_DIR = os.path.join(HERE, "Import", "in", "web", "offline")  # Tools/fetch_city_inputs.py
if not os.path.exists(os.path.join(DEM_DIR, "dem.json")):
    DEM_DIR = os.path.join(HERE, "Saved", "runs", "web", "offline")
if not os.path.exists(os.path.join(DEM_DIR, "dem.json")):
    DEM_DIR = os.path.join(HERE, "..", "electro-web", "istanbul", "offline")
meta = json.load(open(os.path.join(DEM_DIR, "dem.json")))
_a = np.asarray(Image.open(os.path.join(DEM_DIR, "dem.png")).convert("RGB"), dtype=np.float64)
DEM = _a[..., 0] * 256 + _a[..., 1] + _a[..., 2] / 256 - 32768


def ground(x, y):
    """the terrain (m) under a point in the level's centimetres (bilinear, as the city builder's)"""
    lon, lat = x / 100 / KX + LON0, LAT0 - y / 100 / KY
    c = (lon - meta["w"]) / meta["step"]
    r = (meta["n"] - lat) / meta["step"]
    c0, r0 = int(c), int(r)
    fc, fr = c - c0, r - r0
    q = DEM[r0:r0 + 2, c0:c0 + 2]
    return float(q[0, 0] * (1 - fc) * (1 - fr) + q[0, 1] * fc * (1 - fr) + q[1, 0] * (1 - fc) * fr + q[1, 1] * fc * fr)


def rnd(*k):
    # (not crc32: it is linear, and two draws differing only in their last word came out correlated)
    return int.from_bytes(hashlib.blake2b(":".join(map(str, k)).encode(), digest_size=4).digest(), "little") / 0xffffffff


street = json.load(open(os.path.join(HERE, "Import", "istanbul", "street.json")))
slots = street["parked"]
bounds = json.load(open(os.path.join(HERE, "Import", "street", "car_bounds.json")))
TOT = sum(w for _, _, w in PARKED)

# the runs: consecutive slots of one kerb (the builder writes them in order along it, 5.6 m apart, some left out)
runs, cur = [], [slots[0]]
for a, b in zip(slots, slots[1:]):
    turn = abs((b[3] - a[3] + 180) % 360 - 180)
    if math.dist(a[:2], b[:2]) <= 3 * 560 + 50 and turn < 25:
        cur.append(b)
    else:
        runs.append(cur)
        cur = [b]
runs.append(cur)

placed, boxes = [], []
for ri, run in enumerate(runs):
    P = np.array([s[:2] for s in run], dtype=np.float64)
    if len(P) == 1:  # a lone slot: its own 5.6 m
        f = np.array([math.cos(math.radians(run[0][3])), math.sin(math.radians(run[0][3]))])
        P = np.vstack([P[0], P[0] + f * 560])
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    arc = np.concatenate([[0], np.cumsum(seg)])
    total = arc[-1] + 560 * (len(run) > 1)  # the last slot's own length
    lift = [s[2] / 100 - ground(s[0], s[1]) for s in run]  # the road's height over the terrain at each slot

    def at(s):
        i = int(np.clip(np.searchsorted(arc, s) - 1, 0, len(seg) - 1))
        t = (s - arc[i]) / max(seg[i], 1e-6)
        if s > arc[-1]:  # past the last slot: on along the last segment
            return P[-1] + (P[-1] - P[-2]) / max(seg[-1], 1e-6) * (s - arc[-1]), lift[-1], run[-1][3]
        return P[i] + (P[i + 1] - P[i]) * t, lift[i] * (1 - t) + lift[min(i + 1, len(lift) - 1)] * t, run[i][3]

    s, k = rnd(ri, "start") * 300, 0
    while True:
        pick = rnd(ri, k, "kind") * TOT
        for n, c, w in PARKED:
            pick -= w
            if pick <= 0:
                break
        b = bounds[n]
        L = b[3] - b[0]
        gap = 70 + rnd(ri, k, "gap") * 90
        if s + L > total:
            break
        if rnd(ri, k, "take") < SHARE:
            c0, lf, yaw = at(s + L / 2)  # the car's middle on the kerb's line; heading with the traffic as the slot's
            f = np.array([math.cos(math.radians(yaw)), math.sin(math.radians(yaw))])
            sd = np.array([-f[1], f[0]])
            # the axles about a sixth of the length in from either end: the terrain under each
            ax = (L / 2 - L / 6)
            front, back = c0 + f * ax, c0 - f * ax
            zf, zb = ground(*front) + lf, ground(*back) + lf
            pitch = max(-12.0, min(12.0, math.degrees(math.atan2((zf - zb) * 100, 2 * ax))))  # (the terrain grid: 1 in 5 at most)
            mid_x = (b[0] + b[3]) / 2  # the model's origin is not at its middle
            loc = c0 - f * mid_x
            z = (zf + zb) / 2 * 100 - b[2] * math.cos(math.radians(pitch))
            hw = (b[4] - b[1]) / 2 - 12  # (the mirrors may pass)
            corners = [c0 + f * L / 2 + sd * hw, c0 - f * L / 2 + sd * hw, c0 - f * L / 2 - sd * hw, c0 + f * L / 2 - sd * hw]
            placed.append([n, c, float(loc[0]), float(loc[1]), round(z, 1), yaw, round(pitch, 2)])
            boxes.append(Polygon(corners).buffer(25))
        s += L + gap
        k += 1

# none in a moving lane's path (the city builder leaves the lanes room along their own road, street_layout; this is
# where another road's lanes pass, at junctions): a lane's line with a car's half width (1.1 m) either side
lane_zones = [LineString([(p[i], p[i + 1]) for i in range(0, len(p), 3)]).buffer(110, cap_style="flat")
              for p in (ln["p"] for ln in street["lanes"]) if len(p) >= 6]
lane_tree = STRtree(lane_zones)
in_lane = {i for i, bx in enumerate(boxes) if len(lane_tree.query(bx.buffer(-25), predicate="intersects"))}
# at junctions and where two roads' kerbs meet: the later of two touching cars goes
tree = STRtree(boxes)
drop = set(in_lane)
for i, bx in enumerate(boxes):
    if i in drop:
        continue
    for j in tree.query(bx, predicate="intersects"):
        if j > i and j not in drop:
            drop.add(int(j))
out = [p for i, p in enumerate(placed) if i not in drop]
json.dump(out, open(os.path.join(HERE, "Import", "street", "parked_cars.json"), "w"))
print(f"{len(slots)} slots in {len(runs)} kerbs -> {len(placed)} cars, {len(in_lane)} in a lane's path and {len(drop) - len(in_lane)} touching"
      f" another left out: {len(out)} parked")
