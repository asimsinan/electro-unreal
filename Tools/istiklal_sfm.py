# U82.4: İstiklal's façades measured in Mapillary's point clouds (the sfm_cluster of each photo istiklal_refs.py chose:
# OpenSfM reconstructions, points in metres east, north and up of the cluster's reference_lla; CC BY-SA 4.0, the token
# in ~/.config/electro/keys.env, MAPILLARY_TOKEN). The clusters are cached in Import/istiklal/sfm/ (git-ignored).
# For each façade of Import/istiklal/refs/index.json (A, B, its outward normal n, in the builder's metres):
#   - the points over its span (0..L along it, 2 to 30 m over the pavement) within 8 m of OSM's line; the wall is the
#     densest 0.5 m slice of their distance along n (balconies and signs stand out of it, few points get behind it);
#   - offset: that slice's distance from OSM's line (+ out towards the street);
#   - top: the 97th percentile of the points' height within 1.5 m of the wall, over the pavement (the cameras' height
#     less 1.5 m, from the cluster's shots within 25 m).
# A cluster's own georeference can be metres off as a whole (Mapillary's positions are, U82.1), so each cluster's 2D
# shift is fitted to its façades (least squares on offset = shift . n, over both sides of the avenue) and taken off: what
# stays is OSM's own error. The avenue's width (opposite façades) does not depend on the shift at all.
# Output: data/istiklal_sfm.json (per façade: raw and corrected offset, top, OSM's height, points, clusters) and a summary.
# Run: set -a; . ~/.config/electro/keys.env; set +a; python3 Tools/istiklal_sfm.py   (numpy)
import json
import math
import os
import urllib.request
import zlib

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REFS = os.path.join(HERE, "Import", "istiklal", "refs")
CACHE = os.path.join(HERE, "Import", "istiklal", "sfm")
DST = os.path.join(HERE, "data", "istiklal_sfm.json")
os.makedirs(CACHE, exist_ok=True)
TOKEN = os.environ.get("MAPILLARY_TOKEN", "")
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))


def get(url):
    for _ in range(3):
        try:
            return urllib.request.urlopen(url, timeout=60).read()
        except Exception as e:  # (a busy API: try again)
            err = e
    raise err


def rodrigues(r):
    r = np.asarray(r, float)
    a = np.linalg.norm(r)
    if a < 1e-12:
        return np.eye(3)
    k = r / a
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


fac = json.load(open(os.path.join(REFS, "index.json")))
photos = sorted({p for f in fac for p in f["photos"]})
idx_p = os.path.join(CACHE, "photos.json")
pc = json.load(open(idx_p)) if os.path.exists(idx_p) else {}
for i in photos:
    if i not in pc:
        d = json.loads(get(f"https://graph.mapillary.com/{i}?fields=sfm_cluster&access_token={TOKEN}"))
        pc[i] = d.get("sfm_cluster", {}).get("id") if d.get("sfm_cluster", {}).get("url") else None
        if pc[i] and not os.path.exists(os.path.join(CACHE, pc[i] + ".zz")):
            open(os.path.join(CACHE, pc[i] + ".zz"), "wb").write(get(d["sfm_cluster"]["url"]))
        json.dump(pc, open(idx_p, "w"))
clusters = sorted({c for c in pc.values() if c})
print("photos %d, with a cluster %d, clusters %d" % (len(photos), sum(1 for c in pc.values() if c), len(clusters)))

# every cluster's points and cameras in the builder's metres (x east, y north, z metres above sea)
P, C = {}, {}
for c in clusters:
    recs = json.loads(zlib.decompress(open(os.path.join(CACHE, c + ".zz"), "rb").read()))
    pts, cams = [], []
    for r in recs:
        ref = r["reference_lla"]
        kx = KY * math.cos(math.radians(ref["latitude"]))
        ox, oy = (ref["longitude"] - LON0) * KX, (ref["latitude"] - LAT0) * KY
        sx = KX / kx  # (east metres at the reference's latitude to the builder's x metres: ~1)
        for p in r["points"].values():
            e, n, u = p["coordinates"]
            pts.append((ox + e * sx, oy + n, ref["altitude"] + u))
        for s in r["shots"].values():
            R = rodrigues(s["rotation"])
            o = -R.T @ np.asarray(s["translation"], float)
            cams.append((ox + o[0] * sx, oy + o[1], ref["altitude"] + o[2]))
    P[c], C[c] = np.asarray(pts), np.asarray(cams)
print("points %d, cameras %d" % (sum(len(v) for v in P.values()), sum(len(v) for v in C.values())))

rows = []
for f in fac:
    A, B, n, L = np.asarray(f["A"]), np.asarray(f["B"]), np.asarray(f["n"]), f["L"]
    e = (B - A) / L
    mid = A + e * L / 2
    meas = []
    for c in sorted({pc.get(p) for p in f["photos"]} - {None}):
        cam = C[c][np.hypot(*(C[c][:, :2] - mid).T) < 25]
        if len(cam) < 2:
            continue
        g = float(np.median(cam[:, 2])) - 1.5
        q = P[c]
        rel = q[:, :2] - A
        s, d, h = rel @ e, rel @ n, q[:, 2] - g
        m = (s > .5) & (s < L - .5) & (np.abs(d) < 8) & (h > 2) & (h < 30)
        if m.sum() < 40:
            continue
        dd = d[m]
        bins = np.arange(-8, 8.01, .25)
        hist, _ = np.histogram(dd, bins)
        k = int(np.argmax(np.convolve(hist, [1, 1], "same")))
        near = np.abs(dd - bins[k]) < .5
        wall = float(np.median(dd[near]))
        top = np.abs(d - wall) < 1.5
        hh = h[(s > .5) & (s < L - .5) & top & (h > 2) & (h < 60)]
        meas.append({"cluster": c, "n": int(m.sum()), "wall": round(wall, 2), "top": round(float(np.percentile(hh, 97)), 1) if len(hh) >= 20 else None})
    if meas:
        best = max(meas, key=lambda x: x["n"])
        rows.append({"k": f["k"], "osm": f["osm"], "L": L, "H": f["H"], "n": list(n), "meas": meas, "wall": best["wall"],
                     "cluster": best["cluster"], "top": best["top"], "points": best["n"]})

# each cluster's shift, fitted on its façades (both sides of the avenue), then taken off
for c in clusters:
    rs = [r for r in rows if r["cluster"] == c]
    if len(rs) >= 4:
        N = np.array([r["n"] for r in rs])
        w = np.array([r["wall"] for r in rs])
        t, *_ = np.linalg.lstsq(N, w, rcond=None)
        cond = np.linalg.cond(N)
        for r in rs:
            r["shift"] = [round(float(t[0]), 2), round(float(t[1]), 2)] if cond < 10 else None
            r["osm_err"] = round(r["wall"] - float(np.dot(t, r["n"])), 2) if cond < 10 else None
for r in rows:
    r.setdefault("osm_err", None)
    del r["n"]
json.dump(rows, open(DST, "w"), ensure_ascii=False, indent=0)


def stats(v):
    v = np.abs(np.asarray([x for x in v if x is not None], float))
    return "n %d, median %.2f m, 90 %% %.2f m" % (len(v), np.median(v), np.percentile(v, 90)) if len(v) else "n 0"


print("façades measured %d of %d" % (len(rows), len(fac)))
print("offset from OSM, raw (|m|):", stats([r["wall"] for r in rows]))
print("offset from OSM, the cluster's shift taken off (|m|):", stats([r["osm_err"] for r in rows]))
dh = [r["top"] - r["H"] for r in rows if r["top"]]
print("top in the cloud minus the game's height: median %.1f m, |.| median %.1f m (n %d)"
      % (np.median(dh), np.median(np.abs(dh)), len(dh)) if dh else "no tops")
