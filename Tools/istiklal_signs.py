# U82.3: İstiklal's shop signs, read by eye from the ground floors of istiklal_refs.py (ISTIKLAL_GROUND=1: g_<k>.jpg;
# READING_SIGNS.md; the readings in Import/istiklal/refs/signs_*.json) into data/istiklal_signs.json for the city
# builder (ISTIKLAL_SIGNS): each sign's middle on its façade's line (index.json's A, B, in the builder's metres), the
# façade's outward normal, its width, height and bottom over the pavement (at least 2.2 m), its name, colours, style and the shop's kind
# (an OSM shop value, for the shop fronts under it). Readings outside what a sign can be are dropped; the same name
# read twice on one building (two overlapping entries) kept once.
# Run: python Tools/istiklal_signs.py
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "Import", "istiklal", "refs")
DST = os.path.join(HERE, "data", "istiklal_signs.json")
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
KIND = {"clothes": "clothes", "shoes": "shoes", "cafe": "cafe", "restaurant": "restaurant", "fast_food": "fast_food",
        "bakery": "bakery", "phone": "mobile_phone", "jewelry": "jewelry", "bank": "bank", "books": "books",
        "pharmacy": "pharmacy", "cosmetics": "cosmetics", "optician": "optician", "music": "music", "souvenir": "souvenir"}

fac = {f["k"]: f for f in json.load(open(os.path.join(SRC, "index.json")))}
rows = [r for f in sorted(glob.glob(os.path.join(SRC, "signs_*.json"))) for r in json.load(open(f))]
# U85.1: the readings of photos from 2024 on (istiklal_refs.py MIN_YEAR=2024, refs_2024/) stand in for the older ones
# of the same façade (today's shops), where they saw its ground floor
NEW = [r for f in sorted(glob.glob(os.path.join(SRC + "_2024", "signs_*.json"))) for r in json.load(open(f))]
recent = {r["k"] for r in NEW if r.get("signs") is not None}
rows = [r for r in rows if r.get("k") not in recent] + [r for r in NEW if r.get("k") in recent]
# U85.3: the signs read from the yürütücü's walk (2026-11-13; Tools/video_facades.py --merge, refs_video/) for the façades
# no photo gave a sign
VID = os.path.join(SRC + "_video", "signs_video.json")
signed = {r["k"] for r in rows if r.get("signs")}
vid = [r for r in (json.load(open(VID)) if os.path.exists(VID) else []) if r.get("signs") and r["k"] not in signed]
rows += vid
out, dropped, n_seen, n_none = [], [], 0, 0
for r in rows:
    f = fac.get(r.get("k"))
    if f is None or r.get("signs") is None:
        n_none += 1
        continue
    n_seen += 1
    A, B, n = f["A"], f["B"], f["n"]
    e = [(B[0] - A[0]) / f["L"], (B[1] - A[1]) / f["L"]]
    kept = []
    for s in r["signs"]:
        try:
            a, b, z0, z1 = float(s["from"]), float(s["to"]), float(s["z0"]), float(s["z1"])
        except (KeyError, TypeError, ValueError):
            dropped.append((r["k"], s.get("name"), "numbers"))
            continue
        style = s.get("style") if s.get("style") in ("board", "letters", "screen") else "board"
        name = (s.get("name") or "").strip()
        w, h = b - a, z1 - z0
        if not (.5 <= w <= 20 and .2 <= h <= 4 and -.5 <= z0 <= 7 and -4 <= a and b <= f["L"] + 4) or (not name and style != "screen"):
            dropped.append((r["k"], name, "size %.1f x %.1f at %.1f" % (w, h, z0)))
            continue
        if any(k["name"] == name and min(b, k["b"]) - max(a, k["a"]) > .5 * min(w, k["b"] - k["a"]) for k in kept):
            continue
        panel = s.get("panel") if isinstance(s.get("panel"), str) and HEX.match(s["panel"]) else "#34363c"
        ink = s.get("ink") if isinstance(s.get("ink"), str) and HEX.match(s["ink"]) else "#ffffff"
        m = (a + b) / 2
        kept.append({"osm": f["osm"], "k": r["k"], "a": a, "b": b, "x": round(A[0] + e[0] * m, 2), "y": round(A[1] + e[1] * m, 2),
                     "nx": round(n[0], 4), "ny": round(n[1], 4), "w": round(w, 2), "h": round(h, 2), "z0": round(max(z0, 2.2), 2),  # (not over the shop windows)
                     "name": name, "style": style, "panel": panel.lower(), "ink": ink.lower(), "kind": KIND.get(s.get("kind")),
                     "osm_kind": KIND.get(s.get("kind"), "")})
    out += kept
for s in out:
    del s["a"], s["b"]
json.dump(out, open(DST, "w"), ensure_ascii=False, indent=0)
print("İstiklal signs: %d façades from 2024 on, %d from the video; %d façades read (%d not visible), %d signs on %d buildings; dropped %d: %s"
      % (len(recent), len(vid), n_seen, n_none, len(out), len({s["osm"] for s in out}), len(dropped), dropped[:8]))
