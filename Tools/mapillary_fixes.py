# U54.6, U54.7: the readers' notes on the street photos (Import/mapillary[/<area>]/readings_*.json, one per reader, by
# mapillary_refs.py's cells) into the city builder's corrections, data/kit_fixes.json (KIT_FIXES: {OSM id: {"n": storeys,
# "type": apt | lev | wood | modern, "shop": bool, "colour": "#rrggbb"}}). Only what a photo shows clearly: a cell whose
# building is not visible gives nothing but its shop fronts where they were seen; cells that share one photo and got the very same reading are taken as the
# reader having read one building for all of them (the marker between two façades) and give nothing either. An area's
# fixes replace that area's earlier ones; the others' stay.
# Run: python Tools/mapillary_fixes.py [area]     (besiktas, the default, or taksim)
import glob
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AREA = sys.argv[1] if len(sys.argv) > 1 else "besiktas"
SRC = os.path.join(HERE, "Import", "mapillary", *(() if AREA == "besiktas" else (AREA,)))
DST = os.environ.get("KIT_FIXES_OUT") or os.path.join(HERE, "data", "kit_fixes.json")

index = {c["cell"]: c for c in json.load(open(os.path.join(SRC, "index.json")))}
readings = [r for f in sorted(glob.glob(os.path.join(SRC, "readings_*.json"))) for r in json.load(open(f))]
seen = [r for r in readings if r.get("visible")]


def key(r):
    return (r.get("storeys"), r.get("type"), r.get("shops"), (r.get("colour") or "").lower())


by_photo = defaultdict(list)
for r in seen:
    by_photo[index[r["cell"]]["photo"]].append(r)
doubt = set()
for rs in by_photo.values():
    same = defaultdict(list)
    for r in rs:
        same[key(r)].append(r["cell"])
    for cells in same.values():
        if len(cells) > 1:
            doubt.update(cells)
fixes = {}
for r in seen:
    if r["cell"] in doubt:
        continue
    fx = {}
    if isinstance(r.get("storeys"), int) and 1 <= r["storeys"] <= 30:
        fx["n"] = r["storeys"]
    if r.get("type") in ("apt", "lev", "wood", "modern"):
        fx["type"] = r["type"]
    if isinstance(r.get("shops"), bool):
        fx["shop"] = r["shops"]
    c = r.get("colour")
    if isinstance(c, str) and len(c) == 7 and c.startswith("#"):
        fx["colour"] = c.lower()
    if fx:
        fixes[str(index[r["cell"]]["osm"])] = fx
for r in readings:  # a façade hidden but its shop fronts seen (under trees, behind a bus): the shops alone
    if not r.get("visible") and isinstance(r.get("shops"), bool) and str(index[r["cell"]]["osm"]) not in fixes:
        fixes[str(index[r["cell"]]["osm"])] = {"shop": r["shops"]}

old = json.load(open(DST)) if os.path.exists(DST) else {}
areas = json.load(open(DST.replace(".json", "_areas.json"))) if os.path.exists(DST.replace(".json", "_areas.json")) else {}
for k in [k for k, a in areas.items() if a == AREA]:
    old.pop(k, None)
for k in [k for k in old if k not in areas]:  # (the first run's, Beşiktaş, written before the areas were kept)
    areas[k] = "besiktas"
for k in fixes:
    areas[k] = AREA
old.update(fixes)
json.dump(dict(sorted(old.items())), open(DST, "w"), indent=0)
json.dump(dict(sorted(areas.items())), open(DST.replace(".json", "_areas.json"), "w"), indent=0)
types = defaultdict(int)
for f in fixes.values():
    types[f.get("type", "-")] += 1
print(f"{AREA}: {len(readings)} readings, {len(seen)} visible, {len(doubt)} in doubt (one photo, one reading) -> {len(fixes)} buildings,"
      f" {sum('n' in f for f in fixes.values())} with storeys; types {dict(types)}; {len(old)} in all")
