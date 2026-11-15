# U85.2: İstiklal's photo façades (U82.1's nine buildings round Galatasaray, Import/istiklal/facades/facades.json) from many
# photos each instead of one to three: the median of up to 24 photos (at most 4 a sequence) per pixel, so the people who
# walk past and the passing shadows drop out. Each photo is resampled onto the façade's plane with Mapillary's rotation
# (istiklal_refs.py's camera model; its positions are metres off), then registered to the best one (SIFT matches and a
# RANSAC homography on the plane: a plane maps to a plane), its exposure matched to the best one's (per channel gain on
# their overlap); a pixel takes the median of the photos that see it, where fewer than two do, the best one's.
# Writes Import/istiklal/facades_median/ (the same facades.json, its textures 3 cm a pixel), git-ignored like the photos;
# make_istiklal_facades.py reads it with FACADES=facades_median.
# Run: set -a; . ~/.config/electro/keys.env; set +a
#      uv run --with numpy --with opencv-python-headless python Tools/istiklal_median.py
import json
import math
import os
import shutil
import urllib.request
from datetime import datetime, timezone

import cv2
import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IST = os.path.join(HERE, "Import", "istiklal")
SRC, DST = os.path.join(IST, "facades"), os.path.join(IST, "facades_median")
IMG = os.path.join(IST, "refs", "img")
os.makedirs(DST, exist_ok=True)
TOKEN = os.environ.get("MAPILLARY_TOKEN", "")
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
PX, NMAX, PER_SEQ = .03, 40, 6


def xy(lo, la):
    return ((lo - LON0) * KX, (la - LAT0) * KY)


def rod(r):
    r = np.asarray(r, float)
    t = np.linalg.norm(r)
    k = r / t
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K


def project(m, X):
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
    W, H = m["width"], m["height"]
    s = max(W, H)
    return f * dd * x, f * dd * y, ok & (r2 < 1.5) & (np.abs(f * dd * x * s) < W / 2 - 2) & (np.abs(f * dd * y * s) < H / 2 - 2)


def fetch(i):
    f = os.path.join(IMG, i + ".jpg")
    if not os.path.exists(f):
        u = json.load(urllib.request.urlopen(f"https://graph.mapillary.com/{i}?fields=thumb_2048_url&access_token={TOKEN}", timeout=60))["thumb_2048_url"]
        open(f, "wb").write(urllib.request.urlopen(u, timeout=120).read())
    return f


def by_day(m):
    t = datetime.fromtimestamp(m["captured_at"] / 1000, timezone.utc)
    return 4 <= t.hour < (17 if 4 <= t.month <= 9 else 14)  # (UTC: 7 to 20 or 17 local)


meta = [m for m in json.load(open(os.path.join(IST, "refs", "meta.json"))) if m["camera_type"] == "perspective" and by_day(m)]
rows = json.load(open(os.path.join(SRC, "facades.json")))
sift = cv2.SIFT_create(4000)
report = []
for fc in rows:
    A, B = np.array(fc["left"]), np.array(fc["right"])
    L = float(np.linalg.norm(B - A))
    e = (B - A) / L
    n = np.array([e[1], -e[0]])  # left to right seen from the avenue: the avenue on the right-hand normal
    Hh = fc["z1"] - fc["z0"]
    U, V = np.meshgrid(np.arange(0, L, PX), np.arange(Hh, 0, -PX))
    X = np.stack([A[0] + U * e[0], A[1] + U * e[1], V], -1)
    probe = np.array([[*(A + e * L * u), Hh * v] for u in np.linspace(.05, .95, 8) for v in (.2, .5, .85)])
    cands = []
    for m in meta:
        C = np.array(xy(*m["computed_geometry"]["coordinates"]))
        d = (C - A) @ n
        if not 4 <= d <= 25 or not -30 <= (C - A) @ e <= L + 30:
            continue
        fwd = rod(m["computed_rotation"])[2, :2]
        cosv = -(fwd @ n) / max(np.linalg.norm(fwd), 1e-9)
        if cosv < .25:
            continue
        cov = project(m, probe)[2].mean()
        if cov < .4:
            continue
        cands.append((cov * math.sqrt(cosv) * min(1.0, 12 / d) * (.5 + (m.get("quality_score") or .5)), m))
    cands.sort(key=lambda t: -t[0])
    pick, per = [], {}
    for sc, m in cands:
        if per.get(m["sequence"], 0) >= PER_SEQ:
            continue
        per[m["sequence"]] = per.get(m["sequence"], 0) + 1
        pick.append(m)
        if len(pick) == NMAX:
            break
    stack, masks = [], []
    for m in pick:
        try:
            im = cv2.imread(fetch(m["id"]))
        except Exception:
            continue
        if im is None:
            continue
        Hi, Wi = im.shape[:2]
        x, y, ok = project(m, X)
        s = max(Wi, Hi)
        out = cv2.remap(im, (x * s + Wi / 2).astype(np.float32), (y * s + Hi / 2).astype(np.float32), cv2.INTER_LINEAR)
        stack.append(out)
        masks.append(ok)
    if not stack:
        continue
    # attempt 2: the reference is U82.1's own texture of the building (placed by the façade's edges read on a ruler), not the
    # best photo: Mapillary's positions put the photos metres off, some onto the neighbour
    pil = cv2.imread(os.path.join(SRC, fc["tex"]))
    ref = cv2.resize(pil, (X.shape[1], X.shape[0]), interpolation=cv2.INTER_CUBIC)
    rmask = np.ones(ref.shape[:2], bool)
    stack, masks = [ref] + stack, [rmask] + masks
    g0 = cv2.cvtColor(ref, cv2.COLOR_BGR2GRAY)
    k0, d0 = sift.detectAndCompute(g0, rmask.astype(np.uint8) * 255)
    reg, regm, kept = [ref.astype(np.float32)], [rmask], 1
    for im, mk in zip(stack[1:], masks[1:]):
        g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
        k1, d1 = sift.detectAndCompute(g, mk.astype(np.uint8) * 255)
        if d0 is None or d1 is None or len(k1) < 30:
            continue
        mt = [a for a, b in cv2.BFMatcher().knnMatch(d1, d0, k=2) if a.distance < .75 * b.distance] if len(k0) > 1 else []
        if len(mt) < 25:
            continue
        Hm, inl = cv2.findHomography(np.float32([k1[a.queryIdx].pt for a in mt]), np.float32([k0[a.trainIdx].pt for a in mt]), cv2.RANSAC, 4.0)
        if Hm is None or inl.sum() < 25:
            continue
        sx = math.hypot(Hm[0, 0], Hm[1, 0])
        if not .75 < sx < 1.33 or abs(Hm[2, 0]) > 1e-3 or abs(Hm[2, 1]) > 1e-3:
            continue
        w = cv2.warpPerspective(im, Hm, (ref.shape[1], ref.shape[0])).astype(np.float32)
        wm = cv2.warpPerspective(mk.astype(np.uint8), Hm, (ref.shape[1], ref.shape[0]), flags=cv2.INTER_NEAREST) > 0
        both = wm & rmask
        if both.sum() < 2000:
            continue
        gain = np.median(ref[both].astype(np.float32), 0) / np.maximum(np.median(w[both], 0), 1)
        reg.append(np.clip(w * np.clip(gain, .6, 1.6), 0, 255))
        regm.append(wm)
        kept += 1
    if kept >= 4:  # (the photos alone; the reference only where fewer than two see a pixel)
        reg, regm = reg[1:], regm[1:]
    S = np.stack(reg)
    M = np.stack(regm)
    Sn = np.where(M[..., None], S, np.nan)
    med = np.nanmedian(Sn, 0)
    cnt = M.sum(0)
    out = np.where((cnt >= 2)[..., None], med, np.where(rmask[..., None], ref, np.nan))
    hole = np.isnan(out[..., 0])
    out = np.nan_to_num(out, nan=0).astype(np.uint8)
    if hole.any():  # (where no photo sees it: filled from round it)
        out = cv2.inpaint(out, hole.astype(np.uint8) * 255, 5, cv2.INPAINT_TELEA)
    cv2.imwrite(os.path.join(DST, fc["tex"]), out)
    report.append((fc["id"], len(pick), kept, round(float((cnt >= 2).mean()), 2), round(float(hole.mean()), 3)))
    print("%d: %d photos, %d registered; 2+ photos over %.0f %%, holes %.1f %%" % (fc["id"], len(pick), kept, 100 * (cnt >= 2).mean(), 100 * hole.mean()), flush=True)
shutil.copy(os.path.join(SRC, "facades.json"), os.path.join(DST, "facades.json"))
print("median façades:", len(report), "of", len(rows))
