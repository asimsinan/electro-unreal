# U82.2b: İstiklal's façades, Tünel to Taksim, for reading by eye into data/kit_fixes.json (build_offline_city.py's
# KIT_FIXES, U82.2a's fields: storeys, window columns, storey and ground floor heights, trim, balconies, bay window,
# arched heads). For every OSM building with a wall along the avenue (within 13 m of it, parallel within 25 degrees,
# 3 m or longer) its façade: the span of those walls, facing the avenue. Mapillary's flat photos of the avenue (CC BY-SA
# 4.0; the token in ~/.config/electro/keys.env, MAPILLARY_TOKEN), taken by day, 4 to 25 m in front of the façade and
# within 40 m of its ends along the avenue, looking at it within 78 degrees of square-on: each
# scored by how much of the façade it holds, how square-on it looks at it and how close; the best two from different
# sequences. Each is resampled onto the façade's plane (U82.1: Mapillary's rotations are good, its positions metres
# off, so the façade's edges, drawn in red, may be a few metres out and its scale some 15 % off), with a ruler in metres;
# the two side by side, labelled with the building's number, OSM id, length and OSM's shops: Import/istiklal/refs/
# b_<k>.jpg, index.json (git-ignored, like the photos).
# U85.1: MIN_YEAR=<year> (see OUT).
# U82.3: ISTIKLAL_GROUND=1 writes the ground floors instead (g_<k>.jpg, 0.5 m under the foot to 7 m up, 2 cm a pixel,
# the photos one above the other), for reading the shops' signs.
# Run inside electro-v2:
#   set -a; . ~/.config/electro/keys.env; set +a
#   uv run --with osmium --with shapely --with numpy --with opencv-python-headless python \
#     ../electro-unreal/Tools/istiklal_refs.py data/istanbul/raw/Istanbul.osm.pbf
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np
import osmium
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "istiklal", "refs")
# U85.1: MIN_YEAR=2024 takes only photos from that year on (today's shops) and writes into refs_<year>/ (the photos'
# metadata shared with refs/; the façades' numbers k are the same, from OSM)
MIN_YEAR = int(os.environ.get("MIN_YEAR", "0"))
META = os.path.join(OUT, "meta.json")
if MIN_YEAR:
    OUT = OUT + "_%d" % MIN_YEAR
os.makedirs(os.path.join(OUT, "img"), exist_ok=True)
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
TOKEN = os.environ.get("MAPILLARY_TOKEN", "")
FIELDS = "id,camera_type,captured_at,computed_compass_angle,computed_geometry,computed_rotation,camera_parameters,width,height,sequence,quality_score"


def xy(lo, la):
    return ((lo - LON0) * KX, (la - LAT0) * KY)


class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.ist, self.b, self.n = [], [], []

    def node(self, o):
        t = dict(o.tags)
        if 28.972 < o.location.lon < 28.988 and 41.026 < o.location.lat < 41.038 and ("name" in t or "shop" in t):
            self.n.append((xy(o.location.lon, o.location.lat), {k: t[k] for k in ("name", "shop", "amenity") if k in t}))

    def way(self, w):
        t = dict(w.tags)
        try:
            p = [(n.lon, n.lat) for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        if not p or not (28.972 < p[0][0] < 28.988 and 41.026 < p[0][1] < 41.038):
            return
        if t.get("name") == "İstiklal Caddesi" and "highway" in t:
            self.ist.append([xy(*q) for q in p])
        if "building" in t and len(p) > 3 and p[0] == p[-1]:
            self.b.append((w.id, [xy(*q) for q in p], {k: t[k] for k in ("name", "building", "building:levels", "height") if k in t}))


h = H()
h.apply_file(sys.argv[1], locations=True)
ist = unary_union([LineString(q) for q in h.ist])
print("avenue: %d ways, %.0f m; %d buildings near" % (len(h.ist), ist.length, len(h.b)), flush=True)

# the façades: per building the walls along the avenue, their span, the normal towards the avenue
facs = []
for bid, pts, tags in h.b:
    poly = Polygon(pts)
    if not poly.is_valid or poly.distance(ist) > 13:
        continue
    walls = []
    for a, b in zip(pts, pts[1:]):
        e = LineString([a, b])
        if e.length < 1.0 or e.distance(ist) > 13:
            continue
        m = e.interpolate(.5, normalized=True)
        s = ist.project(m)
        p0, p1 = ist.interpolate(max(s - 3, 0)), ist.interpolate(min(s + 3, ist.length))
        ang = math.atan2(b[1] - a[1], b[0] - a[0]) - math.atan2(p1.y - p0.y, p1.x - p0.x)
        if abs(math.sin(ang)) > math.sin(math.radians(25)):
            continue
        walls.append((a, b))
    if not walls or sum(math.dist(a, b) for a, b in walls) < 3:
        continue
    P = np.array([q for w in walls for q in w])
    c = P.mean(0)
    _, _, vt = np.linalg.svd(P - c)
    e = vt[0]
    nrm = np.array([-e[1], e[0]])
    near = ist.interpolate(ist.project(Point(*c)))
    if (np.array([near.x, near.y]) - c) @ nrm < 0:
        nrm = -nrm
    off = max((q - c) @ nrm for q in P)  # the wall's outermost line
    c = c + nrm * off
    us = [(q - c) @ e for q in P]
    A, B = c + e * min(us), c + e * max(us)
    if (B - A) @ np.array([-nrm[1], nrm[0]]) < 0:  # left to right seen from the avenue (looking along -nrm)
        A, B = B, A
    L = float(np.linalg.norm(B - A))
    lv = tags.get("building:levels")
    try:
        Hh = float(tags["height"]) if "height" in tags else (3.6 + 3.2 * (float(lv) - 1) + .6 if lv else 20.0)
    except ValueError:
        Hh = 20.0
    shops = [t for q, t in h.n if poly.buffer(1.5).contains(Point(*q))]
    facs.append({"osm": bid, "A": A.tolist(), "B": B.tolist(), "n": nrm.tolist(), "L": round(L, 1), "H": round(min(max(Hh, 8.0), 40.0), 1),
                 "s": round(ist.project(Point(*((A + B) / 2))), 1), "tags": tags, "shops": shops[:4]})
facs.sort(key=lambda f: f["s"])
print("façades:", len(facs), flush=True)

# the photos' metadata, in tiles over the avenue (cached)
mf = META
if os.path.exists(mf):
    meta = json.load(open(mf))
else:
    lo0, la0, lo1, la1 = (v for v in ist.buffer(30).bounds)
    lo0, lo1 = lo0 / KX + LON0, lo1 / KX + LON0
    la0, la1 = la0 / KY + LAT0, la1 / KY + LAT0
    seen, meta = set(), []
    for lo in np.arange(lo0, lo1, .002):
        for la in np.arange(la0, la1, .002):
            q = urllib.parse.urlencode({"access_token": TOKEN, "fields": FIELDS, "limit": 2000,
                                        "bbox": "%.6f,%.6f,%.6f,%.6f" % (lo, la, min(lo + .002, lo1), min(la + .002, la1))})
            for _ in range(3):
                try:
                    d = json.load(urllib.request.urlopen("https://graph.mapillary.com/images?" + q, timeout=120))["data"]
                    break
                except Exception:
                    time.sleep(5)
            else:
                d = []
            for m in d:
                if m["id"] not in seen and m.get("computed_rotation") and m.get("computed_geometry"):
                    seen.add(m["id"])
                    meta.append(m)
    json.dump(meta, open(mf, "w"))
corr = ist.buffer(25)
meta = [m for m in meta if m["camera_type"] == "perspective" and corr.contains(Point(*xy(*m["computed_geometry"]["coordinates"])))]


def by_day(m):
    t = datetime.fromtimestamp(m["captured_at"] / 1000, timezone.utc) + timedelta(hours=3)
    return 7 <= t.hour < (20 if 4 <= t.month <= 9 else 17)


meta = [m for m in meta if by_day(m) and datetime.fromtimestamp(m["captured_at"] / 1000, timezone.utc).year >= MIN_YEAR]
print("photos: %d flat, by day, on the avenue" % len(meta), flush=True)


def rod(r):
    r = np.asarray(r, float)
    t = np.linalg.norm(r)
    k = r / t
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K


def project(m, X):
    """World points (x, y, z over the façade's foot; the camera 2 m up) to the photo's pixels (thumb, s px wide)."""
    f, k1, k2 = m["camera_parameters"]
    R = rod(m["computed_rotation"])
    C = np.array([*xy(*m["computed_geometry"]["coordinates"]), 2.0])
    Xc = (X - C) @ R.T
    z = Xc[..., 2]
    ok = z > .5
    z = np.where(ok, z, 1)
    x, y = Xc[..., 0] / z, Xc[..., 1] / z
    r2 = x * x + y * y
    dd = 1 + k1 * r2 + k2 * r2 * r2
    W, Hh = m["width"], m["height"]
    s = max(W, Hh)
    return f * dd * x, f * dd * y, ok & (r2 < 1.0) & (np.abs(f * dd * x * s) < W / 2 - 2) & (np.abs(f * dd * y * s) < Hh / 2 - 2)


chosen = []
for k, fc in enumerate(facs):
    A, B, nrm = np.array(fc["A"]), np.array(fc["B"]), np.array(fc["n"])
    us = np.linspace(.05, .95, 12)
    pts = np.array([[*(A + (B - A) * u), z] for z in (fc["H"] * .2, fc["H"] * .6, fc["H"] * .9) for u in us])
    cands = []
    for m in meta:
        C = np.array(xy(*m["computed_geometry"]["coordinates"]))
        d = (C - A) @ nrm
        if not 4 <= d <= 25 or not -40 <= (C - A) @ ((B - A) / fc["L"]) <= fc["L"] + 40:
            continue
        R = rod(m["computed_rotation"])
        fwd = R[2, :2]  # the camera's z axis in the world
        cosv = -(fwd @ nrm) / max(np.linalg.norm(fwd), 1e-9)
        if cosv < .2:
            continue
        _, _, ok = project(m, pts)
        cov = ok.mean()
        if cov < .5:
            continue
        yr = datetime.fromtimestamp(m["captured_at"] / 1000, timezone.utc).year
        sc = cov * math.sqrt(cosv) * min(1.0, 12 / d) * (.5 + (m.get("quality_score") or .5)) * (1.15 if yr >= 2022 else 1.0)
        cands.append((sc, m))
    cands.sort(key=lambda t: -t[0])
    pick, seqs = [], set()
    for sc, m in cands:
        if m["sequence"] in seqs:
            continue
        pick.append(m)
        seqs.add(m["sequence"])
        if len(pick) == 2:
            break
    fc["k"], fc["photos"] = k, [m["id"] for m in pick]
    chosen.append((fc, pick))
print("façades with a photo: %d of %d (two: %d)" % (sum(1 for _, p in chosen if p), len(chosen), sum(1 for _, p in chosen if len(p) == 2)), flush=True)


def fetch(i):
    f = os.path.join(OUT, "img", i + ".jpg")
    if not os.path.exists(f):
        u = json.load(urllib.request.urlopen(f"https://graph.mapillary.com/{i}?fields=thumb_2048_url&access_token={TOKEN}", timeout=60))["thumb_2048_url"]
        open(f, "wb").write(urllib.request.urlopen(u, timeout=120).read())
    return f


GROUND = os.environ.get("ISTIKLAL_GROUND") == "1"


def rectify(m, fc):
    """The photo on the façade's plane: u from 3 m left of its left edge to 3 m past its right, height from 0.5 m under
    its foot to 4 m over OSM's height (or 30 m), at most 1,100 px wide; with a ruler and the edges in red."""
    im = cv2.imread(fetch(m["id"]))
    Hi, Wi = im.shape[:2]
    A, B = np.array(fc["A"]), np.array(fc["B"])
    e = (B - A) / fc["L"]
    top = 7.0 if GROUND else max(fc["H"] + 4, 14.0)
    u0, u1, v0, v1 = -3.0, fc["L"] + 3, -.5, top
    px = max(.02, (u1 - u0) / 1400) if GROUND else max(.04, (u1 - u0) / 1100)
    U, V = np.meshgrid(np.arange(u0, u1, px), np.arange(v1, v0, -px))
    X = np.stack([A[0] + U * e[0], A[1] + U * e[1], V], -1)
    x, y, ok = project(m, X)
    s = max(Wi, Hi)
    mx = (x * s + Wi / 2).astype(np.float32)
    my = (y * s + Hi / 2).astype(np.float32)
    out = cv2.remap(im, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    out[~ok] = (60, 60, 60)
    Ho, Wo = out.shape[:2]
    for um in range(int(math.ceil(u0)), int(u1) + 1):
        i = int((um - u0) / px)
        L_ = 22 if um % 5 == 0 else 9
        cv2.line(out, (i, Ho - 1), (i, Ho - 1 - L_), (255, 255, 255), 2)
        if um % 5 == 0:
            cv2.putText(out, str(um), (i + 3, Ho - 26), cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 2)
    for vm in range(0, int(v1) + 1):
        j = int((v1 - vm) / px)
        L_ = 22 if vm % 5 == 0 else 9
        cv2.line(out, (0, j), (L_, j), (0, 255, 255), 2)
        if vm % 5 == 0:
            cv2.putText(out, str(vm), (26, j + 6), cv2.FONT_HERSHEY_SIMPLEX, .55, (0, 255, 255), 2)
    for uu in (0.0, fc["L"]):
        i = int((uu - u0) / px)
        cv2.line(out, (i, 0), (i, Ho - 1), (0, 0, 255), 2)
    yr = datetime.fromtimestamp(m["captured_at"] / 1000, timezone.utc).year
    cv2.putText(out, "%s (%d)" % (m["id"], yr), (40, 24), cv2.FONT_HERSHEY_SIMPLEX, .6, (255, 255, 255), 2)
    return out


index = []
for fc, pick in chosen:
    if not pick:
        continue
    ims = [rectify(m, fc) for m in pick]
    if GROUND:  # one above the other
        Wm = max(i.shape[1] for i in ims)
        body = np.vstack([cv2.copyMakeBorder(i, 0, 12, 0, Wm - i.shape[1], cv2.BORDER_CONSTANT, value=(0, 0, 0)) for i in ims])
    else:
        Hm = max(i.shape[0] for i in ims)
        ims = [cv2.copyMakeBorder(i, 0, Hm - i.shape[0], 0, 12, cv2.BORDER_CONSTANT, value=(0, 0, 0)) for i in ims]
        body = np.hstack(ims)
    shops = ", ".join(s.get("name") or s.get("shop") or s.get("amenity") or "" for s in fc["shops"]) or "-"
    label = "B%d  OSM %d  %.1f m long  OSM levels %s  shops: %s" % (fc["k"], fc["osm"], fc["L"], fc["tags"].get("building:levels", "-"), shops)
    head = np.zeros((40, body.shape[1], 3), np.uint8)
    cv2.putText(head, label[:140], (8, 28), cv2.FONT_HERSHEY_SIMPLEX, .75, (255, 255, 255), 2)
    cv2.imwrite(os.path.join(OUT, ("g_%d.jpg" if GROUND else "b_%d.jpg") % fc["k"]), np.vstack([head, body]), [cv2.IMWRITE_JPEG_QUALITY, 85])
    index.append({k_: fc[k_] for k_ in ("k", "osm", "L", "H", "s", "A", "B", "n", "tags", "shops", "photos")})
if not GROUND or MIN_YEAR:
    json.dump(index, open(os.path.join(OUT, "index.json"), "w"), ensure_ascii=False, indent=0)
print("written: %d façades, %d photos" % (len(index), sum(len(i["photos"]) for i in index)), flush=True)
