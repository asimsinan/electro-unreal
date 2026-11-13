# U82.2b: the readings of İstiklal's façades (Import/istiklal/refs/readings2_*.json and readings_*.json, by istiklal_refs.py's images and
# READING.md) into the city builder's corrections, data/kit_fixes.json: storeys ("n"), type, shops, colour, and U82.2a's
# fields (floor and ground floor height, window columns, trim, balcony, bay window, arched heads). Only visible
# buildings, only what was read; heights outside what a storey can be are dropped (a
# ground floor up to 9.5 m: İstiklal's shops often have a mezzanine). Merged into each building's entry
# (its other photo corrections stay), the buildings marked "istiklal" in data/kit_fixes_areas.json. Run it after
# mapillary_fixes.py (that one replaces its area's entries whole).
# Run: python Tools/istiklal_fixes.py
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "Import", "istiklal", "refs")
DST = os.path.join(HERE, "data", "kit_fixes.json")
AREAS = os.path.join(HERE, "data", "kit_fixes_areas.json")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")

fixes = json.load(open(DST))
areas = json.load(open(AREAS))
# two independent readings: the second (readings2_*, the instructions sharpened on window columns and arches) is
# taken; where both counted storeys and they differ by more than one, or both read a height and they differ by more
# than a metre, that value is dropped
first = {r["k"]: r for f in sorted(glob.glob(os.path.join(SRC, "readings_*.json"))) for r in json.load(open(f))}
rows = [r for f in sorted(glob.glob(os.path.join(SRC, "readings2_*.json"))) for r in json.load(open(f))]
n_disagree = 0
for r in rows:
    r0 = first.get(r.get("k"), {})
    if not r0.get("visible"):
        continue
    for k, tol in (("storeys", 1), ("floor_m", 1.0), ("ground_m", 1.0)):
        a, b = r.get(k), r0.get(k)
        if isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) > tol:
            r[k] = None
            n_disagree += 1
n_vis = n_fx = 0
dropped = []
for r in rows:
    if not r.get("visible") or not r.get("osm"):
        continue
    n_vis += 1
    fx = {}
    if isinstance(r.get("storeys"), int) and 1 <= r["storeys"] <= 12:
        fx["n"] = r["storeys"]
    if r.get("type") in ("apt", "lev", "wood", "modern"):
        fx["type"] = r["type"]
    if isinstance(r.get("shops"), bool):
        fx["shop"] = r["shops"]
    for k in ("colour", "trim"):
        if isinstance(r.get(k), str) and HEX.match(r[k]):
            fx[k] = r[k].lower()
    for k, key, lo, hi in (("floor_m", "floor", 2.8, 5.2), ("ground_m", "ground", 3.0, 9.5)):
        v = r.get(k)
        if isinstance(v, (int, float)):
            if lo <= v <= hi:
                fx[key] = round(float(v), 1)
            else:
                dropped.append((r["osm"], k, v))
    if isinstance(r.get("bays"), int) and 1 <= r["bays"] <= 20:
        fx["bays"] = r["bays"]
    if r.get("balcony") in ("none", "iron", "stone"):
        fx["balcony"] = r["balcony"]
    for k in ("cumba", "arch"):
        if isinstance(r.get(k), bool):
            fx[k] = r[k]
    if fx:
        fixes.setdefault(str(r["osm"]), {}).update(fx)
        areas[str(r["osm"])] = "istiklal"
        n_fx += 1
json.dump(dict(sorted(fixes.items())), open(DST, "w"), indent=0)
json.dump(dict(sorted(areas.items())), open(AREAS, "w"), indent=0)
print("İstiklal: %d readings, %d visible, %d buildings corrected; %d values dropped as the readings disagree; out of range: %s"
      % (len(rows), n_vis, n_fx, n_disagree, dropped or "none"))
