# U81: İstiklal Avenue's details beside the city (no city rebuild), from OpenStreetMap (ODbL 1.0) and the city's
# terrain grid, into Import/istiklal/ for import_istiklal.py:
#   rails.gltf     the Taksim-Tünel tram's (T2) every track: the line, the passing loop at Galatasaray, the turning
#                  tracks at Tünel and the depot's at Taksim; metre gauge (OSM: gauge=1000), grooved rails laid flush in
#                  the paving: the head (5.5 cm), the groove (4 cm), the guard lip (1.5 cm), a few cm over the street's
#                  surface (the city's road surface: the terrain plus its lift, as the builder draws it)
#   lamp.gltf      the avenue's tall grey poles (Mapillary 2024: about 8 m, beside the track), two lanterns on a cross arm
#   stop_<n>.gltf  a stop's sign on its pole, the stop's name on both faces (OSM's tram_stop nodes on T2)
#   props.json     where they stand: lamps every 30 m beside the track, sides in turn, clear of the buildings; the stops'
#                  signs; OSM's benches and bins within 10 m of the avenue; the tram's path along the main track
# The meshes are in metres, x east, y north, z up (written as glTF: x, z, -y), around ORIGIN (lon, lat) at height 0.
# Run inside electro-v2:
#   uv run --with osmium --with shapely --with pillow --with numpy python ../electro-unreal/Tools/make_istiklal.py \
#       data/istanbul/raw/Istanbul.osm.pbf ../electro-web/istanbul/offline
import base64
import json
import math
import os
import struct
import sys

import numpy as np
import osmium
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import LineString, Point, Polygon
from shapely.strtree import STRtree

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "istiklal")
os.makedirs(OUT, exist_ok=True)
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
ORIGIN = (28.9747, 41.0288)  # Tünel
OX, OY = (ORIGIN[0] - LON0) * KX, (ORIGIN[1] - LAT0) * KY
BOX = (28.970, 41.026, 28.990, 41.040)
ISTIKLAL = 485070951  # the pedestrian way, Taksim to Tünel, 1,300 m
CAMPUS = 24791058  # Galatasaray Lisesi's grounds (amenity=school)
# U81.4: the landmarks modelled by make_istiklal_landmarks.py (Blender) on their OSM footprints; the city builder leaves
# these ways out (build_offline_city.py, LANDMARK_WAYS)
LANDMARKS = {"narmanli": 1125690996, "cicek": 1091725307, "antuan": 112619334}
LIFT = {"motorway": .34, "trunk": .32, "primary": .30, "secondary": .28, "tertiary": .26}  # the builder's
GAUGE = 1.0

m = json.load(open(os.path.join(sys.argv[2], "dem.json")))
a = np.asarray(Image.open(os.path.join(sys.argv[2], "dem.png")).convert("RGB"), dtype=np.float64)
DEM = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768


def lonlat(x, y):
    return LON0 + (x + OX) / KX, LAT0 + (y + OY) / KY


def elev(x, y):
    lon, lat = lonlat(x, y)
    c, r = (lon - m["w"]) / m["step"], (m["n"] - lat) / m["step"]
    c0, r0 = int(c), int(r)
    fc, fr = c - c0, r - r0
    return (DEM[r0, c0] * (1 - fc) + DEM[r0, c0 + 1] * fc) * (1 - fr) + (DEM[r0 + 1, c0] * (1 - fc) + DEM[r0 + 1, c0 + 1] * fc) * fr


def loc(lon, lat):
    return (lon - LON0) * KX - OX, (lat - LAT0) * KY - OY


def inbox(lon, lat):
    return BOX[0] <= lon <= BOX[2] and BOX[1] <= lat <= BOX[3]


class H(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.tram, self.roads, self.buildings, self.stops, self.furn, self.gates = [], [], [], [], [], []
        self.ist, self.campus, self.bid = None, None, {}

    def node(self, o):
        t = o.tags
        if not inbox(o.location.lon, o.location.lat):
            return
        if t.get("railway") == "tram_stop":
            self.stops.append((t.get("name", ""), loc(o.location.lon, o.location.lat)))
        elif t.get("barrier") in ("gate", "entrance") or "entrance" in t:
            self.gates.append(loc(o.location.lon, o.location.lat))
        elif t.get("amenity") in ("bench", "waste_basket"):
            self.furn.append(("bench" if t.get("amenity") == "bench" else "bin", loc(o.location.lon, o.location.lat)))

    def way(self, w):
        t = w.tags
        try:
            pts = [(n.lon, n.lat) for n in w.nodes]
        except osmium.InvalidLocationError:
            return
        if not pts or not any(inbox(*p) for p in pts):
            return
        xy = [loc(*p) for p in pts]
        if t.get("railway") == "tram" and t.get("gauge") == "1000":
            self.tram.append((w.id, t.get("service", ""), xy))
        elif "highway" in t and len(xy) > 1:
            self.roads.append((t["highway"].removesuffix("_link"), int(t.get("layer", "0") or 0) if t.get("layer", "0").lstrip("-").isdigit() else 0, LineString(xy)))
            if w.id == ISTIKLAL:
                self.ist = LineString(xy)
        elif "building" in t and len(xy) > 3 and xy[0] == xy[-1]:
            p = Polygon(xy)
            if p.is_valid:
                self.buildings.append(p)
                self.bid[w.id] = p
        elif w.id == CAMPUS:
            self.campus = Polygon(xy)


h = H()
h.apply_file(sys.argv[1], locations=True)
IST = h.ist
tram = [(i, s, xy) for i, s, xy in h.tram if IST.distance(LineString(xy)) < 130]  # T2's, not Moda's (T3)
print("tracks:", len(tram), [i for i, _, _ in tram])
RT = STRtree([g for _, _, g in h.roads])
BT = STRtree(h.buildings)


def lift_at(x, y):
    """The street surface's lift over the terrain where (x, y) is: the nearest street's (the builder's LIFT)."""
    p = Point(x, y)
    i = RT.nearest(p)
    hw, layer, g = h.roads[i]
    if g.distance(p) > 12:
        return .22
    return LIFT.get(hw, .22) + .02 * layer


def chaikin(xy, n=3):
    p = np.asarray(xy, float)
    for _ in range(n):
        if len(p) < 3:
            break
        q = [p[0]]
        for a_, b_ in zip(p[:-1], p[1:]):
            q += [a_ * .75 + b_ * .25, a_ * .25 + b_ * .75]
        q.append(p[-1])
        p = np.asarray(q)
    return p


def densify(p, step):
    out = [p[0]]
    for a_, b_ in zip(p[:-1], p[1:]):
        n = max(1, int(np.linalg.norm(b_ - a_) // step))
        out += [a_ + (b_ - a_) * k / n for k in range(1, n + 1)]
    return np.asarray(out)


def normals2(p):
    d = np.gradient(p, axis=0)
    d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
    return np.stack([-d[:, 1], d[:, 0]], 1)  # left of the direction


class Mesh:
    def __init__(self):
        self.prims = {}  # material -> [pos, nrm, uv, idx]

    def p(self, mat):
        return self.prims.setdefault(mat, [[], [], [], []])

    def quad(self, mat, pts, nrm=None, uvs=None):
        pos, nr, uv, idx = self.p(mat)
        a_, b_, c_ = (np.asarray(pts[i], float) for i in range(3))
        n = nrm if nrm is not None else np.cross(b_ - a_, c_ - a_)
        n = n / max(np.linalg.norm(n), 1e-9)
        k = len(pos)
        for i, q in enumerate(pts):
            pos.append(tuple(q))
            nr.append(tuple(n))
            uv.append(uvs[i] if uvs else (0, 0))
        idx += [k, k + 1, k + 2] + ([k, k + 2, k + 3] if len(pts) == 4 else [])

    def strip(self, mat, left, right, zl, zr):
        """A strip along a line, from its left edge to its right, facing up."""
        pos, nr, uv, idx = self.p(mat)
        k = len(pos)
        for i in range(len(left)):
            pos += [(left[i][0], left[i][1], zl[i]), (right[i][0], right[i][1], zr[i])]
            nr += [(0, 0, 1), (0, 0, 1)]
            uv += [(0, i * .5), (1, i * .5)]
        for i in range(len(left) - 1):
            a0, b0, a1, b1 = k + 2 * i, k + 2 * i + 1, k + 2 * i + 2, k + 2 * i + 3
            idx += [a0, b0, b1, a0, b1, a1]  # counter-clockwise from above (left -> right -> on)

    def cyl(self, mat, x, y, z0, z1, r0, r1, seg=10, cap=True):
        for s in range(seg):
            t0, t1 = 2 * math.pi * s / seg, 2 * math.pi * (s + 1) / seg
            c0, s0, c1, s1 = math.cos(t0), math.sin(t0), math.cos(t1), math.sin(t1)
            self.quad(mat, [(x + r0 * c0, y + r0 * s0, z0), (x + r0 * c1, y + r0 * s1, z0), (x + r1 * c1, y + r1 * s1, z1), (x + r1 * c0, y + r1 * s0, z1)],
                      nrm=np.array([math.cos((t0 + t1) / 2), math.sin((t0 + t1) / 2), 0.0]))
            if cap:
                self.quad(mat, [(x, y, z1), (x + r1 * c0, y + r1 * s0, z1), (x + r1 * c1, y + r1 * s1, z1)], nrm=np.array([0, 0, 1.0]))
                self.quad(mat, [(x, y, z0), (x + r0 * c1, y + r0 * s1, z0), (x + r0 * c0, y + r0 * s0, z0)], nrm=np.array([0, 0, -1.0]))

    def box(self, mat, x0, x1, y0, y1, z0, z1, top=None, bottom=None):
        P = lambda i, j, k: (x1 if i else x0, y1 if j else y0, z1 if k else z0)  # noqa: E731
        faces = [((1, 0, 0), [P(1, 0, 0), P(1, 1, 0), P(1, 1, 1), P(1, 0, 1)]), ((-1, 0, 0), [P(0, 1, 0), P(0, 0, 0), P(0, 0, 1), P(0, 1, 1)]),
                 ((0, 1, 0), [P(1, 1, 0), P(0, 1, 0), P(0, 1, 1), P(1, 1, 1)]), ((0, -1, 0), [P(0, 0, 0), P(1, 0, 0), P(1, 0, 1), P(0, 0, 1)]),
                 ((0, 0, 1), [P(0, 0, 1), P(1, 0, 1), P(1, 1, 1), P(0, 1, 1)]), ((0, 0, -1), [P(0, 1, 0), P(1, 1, 0), P(1, 0, 0), P(0, 0, 0)])]
        for n, q in faces:
            mt = top if (n[2] == 1 and top) else bottom if (n[2] == -1 and bottom) else mat
            self.quad(mt, q, nrm=np.array(n, float))

    def write(self, name, textures=None):
        """glTF 2.0, one mesh, a primitive per material; positions x, z, -y (glTF's y up)."""
        textures = textures or {}
        blob, views, accs, prims, mats, images = bytearray(), [], [], [], [], []

        def add(arr, comp, typ, target=None, minmax=False):
            data = np.asarray(arr, dtype=np.float32 if comp == 5126 else np.uint32)
            while len(blob) % 4:
                blob.append(0)
            views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes, **({"target": target} if target else {})})
            blob.extend(data.tobytes())
            acc = {"bufferView": len(views) - 1, "componentType": comp, "count": len(data), "type": typ}
            if minmax:
                acc["min"], acc["max"] = data.min(0).tolist(), data.max(0).tolist()
            accs.append(acc)
            return len(accs) - 1

        for mi, (mat, (pos, nr, uv, idx)) in enumerate(self.prims.items()):
            P = np.asarray(pos, float)[:, [0, 2, 1]] * [1, 1, -1]
            N = np.asarray(nr, float)[:, [0, 2, 1]] * [1, 1, -1]
            prims.append({"attributes": {"POSITION": add(P, 5126, "VEC3", 34962, True), "NORMAL": add(N, 5126, "VEC3", 34962),
                                         "TEXCOORD_0": add(uv, 5126, "VEC2", 34962)}, "indices": add(idx, 5125, "SCALAR", 34963), "material": mi})
            mm = {"name": mat, "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": .6}}
            if mat in textures:
                png = open(textures[mat], "rb").read()
                while len(blob) % 4:
                    blob.append(0)
                views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(png)})
                blob.extend(png)
                images.append({"bufferView": len(views) - 1, "mimeType": "image/png", "name": mat})
                mm["pbrMetallicRoughness"]["baseColorTexture"] = {"index": len(images) - 1}
            mats.append(mm)
        g = {"asset": {"version": "2.0", "generator": "electro make_istiklal.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
             "nodes": [{"mesh": 0, "name": name}], "meshes": [{"name": name, "primitives": prims}], "materials": mats,
             "accessors": accs, "bufferViews": views,
             "buffers": [{"byteLength": len(blob), "uri": "data:application/octet-stream;base64," + base64.b64encode(bytes(blob)).decode()}]}
        if images:
            g["images"] = images
            g["textures"] = [{"source": i} for i in range(len(images))]
        json.dump(g, open(os.path.join(OUT, name + ".gltf"), "w"))


# ---- the street's real surface under the track (U81.10): the heights computed here (the terrain grid plus the city
# builder's lift) missed the paving in places (at Taksim and along the avenue the rails lay under it). The game traces
# the surface at every metre of the track (rail_samples.json -> -RailGround -> rail_ground.json, the city's squares
# only); when that is there, the rails, the tram's path and the stops stand on it
GROUND = os.path.join(OUT, "rail_ground.json")
_meas = np.asarray(json.load(open(GROUND)), float) if os.path.exists(GROUND) else None
if _meas is not None:
    _meas = _meas[_meas[:, 2] > -1e6]
    _mxy = np.c_[_meas[:, 0] / 100 - OX, -_meas[:, 1] / 100 - OY]


def surf(x, y):
    if _meas is not None:
        d = (_mxy[:, 0] - x) ** 2 + (_mxy[:, 1] - y) ** 2
        k = int(np.argmin(d))
        if d[k] < 3.0 ** 2:
            return _meas[k, 2] / 100
    return elev(x, y) + lift_at(x, y)


# ---- the rails: the head on the outer side, the groove and the guard lip inside
RAIL = [("rail_head", .500, .555, .025), ("rail_groove", .462, .500, .010), ("rail_guard", .447, .462, .022)]
rails = Mesh()
total = 0.0
_side_dz = []
samples = []
for wid, service, xy in tram:
    p = densify(chaikin(xy), 1.0)
    samples += [[round((q[0] + OX) * 100), round(-(q[1] + OY) * 100), round((elev(*q) + lift_at(*q)) * 100)] for q in p]
    total += float(np.sum(np.linalg.norm(np.diff(p, axis=0), axis=1)))
    n = normals2(p)
    z = np.array([surf(*q) for q in p])
    e0 = np.array([elev(*q) for q in p])
    for side in (1, -1):
        # U88.1: each rail on the ground at its own side (the measured surface is the track's middle; across the avenue the
        # ground falls up to 20 %, and the uphill rail, 0.1 m higher there, lay under the granite: one rail seen)
        zs = z + np.array([elev(*q) for q in p + n * side * .5]) - e0
        _side_dz += list(np.abs(zs - z))
        for mat, i0, i1, dz in RAIL:
            a0, a1 = (i0, i1) if side > 0 else (-i1, -i0)  # left of the direction: from the outer edge in, on the right mirrored
            rails.strip(mat, p + n * a1, p + n * a0, zs + dz, zs + dz)
rails.write("rails")
json.dump(samples, open(os.path.join(OUT, "rail_samples.json"), "w"))
if _meas is not None:
    _dz = [surf(x / 100 - OX, -y / 100 - OY) - z / 100 for x, y, z in samples]
    print("rails on the measured surface: %d of %d samples measured; the surface over the old heights: median %.2f m, max %.2f m"
          % (len(_meas), len(samples), float(np.median(_dz)), max(_dz)))
print("rails: %.0f m of track, %d ways; each rail off the middle's height: median %.3f m, max %.3f m"
      % (total, len(tram), float(np.median(_side_dz)), max(_side_dz)))

# ---- the main line, Tünel to Taksim: the tram's path and where the lamps and signs stand
MAIN = [322208182, 322208183, 4471924]  # Tünel's switch -> Galatasaray's loop -> Taksim
seg = {i: np.asarray(xy) for i, _, xy in tram}
line = [seg[MAIN[0]][::-1]] if np.linalg.norm(seg[MAIN[0]][0]) > np.linalg.norm(seg[MAIN[0]][-1]) else [seg[MAIN[0]]]
for i in MAIN[1:]:
    s = seg[i]
    if np.linalg.norm(s[-1] - line[-1][-1]) < np.linalg.norm(s[0] - line[-1][-1]):
        s = s[::-1]
    line.append(s[1:])
main = densify(chaikin(np.concatenate(line)), 1.0)
mainL = LineString(main)
print("main line: %.0f m" % mainL.length)
_cl = [LineString(densify(chaikin(xy), 1.0)) for _, _, xy in tram]  # the tram's path against the rails' own centrelines
_off = [min(c.distance(Point(*q)) for c in _cl) for q in densify(main, .5)]
print("tram path off the rails' centre: median %.3f m, max %.3f m" % (float(np.median(_off)), max(_off)))
props = {"origin": [round((OX) * 100), round(-OY * 100)], "lamp": [], "stop": [], "bench": [], "bin": [], "tram": []}
for q in densify(main, 4.0):
    props["tram"].append([round((q[0] + OX) * 100), round(-(q[1] + OY) * 100), round((surf(*q) + .025) * 100)])


def clear(x, y, r):
    pt = Point(x, y).buffer(r)
    return not len(BT.query(pt, predicate="intersects"))


def at_line(d, off):
    """(x, y, yaw degrees of the line's direction in Unreal) at distance d along the main line, off m to its left."""
    p = np.asarray(mainL.interpolate(d).coords[0])
    q = np.asarray(mainL.interpolate(min(d + 1, mainL.length)).coords[0])
    t = (q - p) / max(np.linalg.norm(q - p), 1e-9)
    x, y = p + np.array([-t[1], t[0]]) * off
    return x, y, -math.degrees(math.atan2(t[1], t[0]))


def ue(x, y, dz=0.0):
    return [round((x + OX) * 100), round(-(y + OY) * 100), round((surf(x, y) + dz) * 100)]


# the lamps: every 30 m, sides in turn, 2.6 m from the track's middle (the tram is 2.2 m wide), where the buildings leave
# room (the other side if not)
k = 0
for d in np.arange(15, mainL.length - 10, 30.0):
    for side in ((1, -1) if k % 2 == 0 else (-1, 1)):
        x, y, yaw = at_line(d, 2.6 * side)
        if clear(x, y, 1.0):
            props["lamp"].append(ue(x, y) + [round(yaw + (90 if side > 0 else -90), 1)])
            break
    k += 1

# the stops: one sign per name, beside the track on the side with more room
seen = {}
for name, (x, y) in h.stops:
    dd = mainL.distance(Point(x, y))
    if dd < 25 and (name not in seen or dd < seen[name][0]):
        seen[name] = (dd, mainL.project(Point(x, y)))
font = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
for si, (name, (_, d)) in enumerate(sorted(seen.items(), key=lambda kv: kv[1][1])):
    best = None
    for side in (1, -1):
        x, y, yaw = at_line(d, 2.4 * side)
        room = min(h.buildings[i].distance(Point(x, y)) for i in BT.query(Point(x, y).buffer(30))) if len(BT.query(Point(x, y).buffer(30))) else 30
        if best is None or room > best[0]:
            best = (room, x, y, yaw, side)
    _, x, y, yaw, side = best
    # the sign: 1024 x 640 px for 0.80 x 0.50 m; IETT's nostalgic tram's red band with T2, the name on cream
    im = Image.new("RGB", (1024, 640), (238, 230, 206))
    dr = ImageDraw.Draw(im)
    dr.rectangle([0, 0, 1024, 200], fill=(150, 22, 20))
    dr.rounded_rectangle([40, 40, 200, 160], 24, fill=(255, 255, 255))
    dr.text((120, 100), "T2", fill=(150, 22, 20), font=ImageFont.truetype(font, 84), anchor="mm")
    dr.text((240, 100), "Nostaljik Tramvay", fill=(255, 255, 255), font=ImageFont.truetype(font, 64), anchor="lm")
    size = 120
    while ImageFont.truetype(font, size).getlength(name) > 940:
        size -= 4
    dr.text((512, 380), name, fill=(40, 30, 25), font=ImageFont.truetype(font, size), anchor="mm")
    dr.text((512, 560), "Taksim – Tünel", fill=(120, 100, 80), font=ImageFont.truetype(font, 56), anchor="mm")
    tex = os.path.join(OUT, f"stop_{si}.png")
    im.save(tex)
    s = Mesh()
    s.cyl("pole", 0, 0, 0, 2.95, .045, .04, seg=10)
    W, Hh, z0 = .80, .50, 2.25
    s.box("pole", -.42, .42, -.03, .03, z0 - .02, z0 + Hh + .02)  # the frame behind
    s.quad("sign_face", [(-W / 2, -.032, z0), (W / 2, -.032, z0), (W / 2, -.032, z0 + Hh), (-W / 2, -.032, z0 + Hh)], nrm=np.array([0, -1.0, 0]),
           uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
    s.quad("sign_face", [(W / 2, .032, z0), (-W / 2, .032, z0), (-W / 2, .032, z0 + Hh), (W / 2, .032, z0 + Hh)], nrm=np.array([0, 1.0, 0]),
           uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
    s.write(f"stop_{si}", {"sign_face": tex})
    props["stop"].append(ue(x, y) + [round(yaw + 90, 1), f"stop_{si}", name])  # the faces towards the ends of the avenue
print("stops:", [n for n in sorted(seen, key=lambda n: seen[n][1])])

# the lamp: a grey pole tapering from 11 to 7 cm, 7.8 m, a 1.6 m cross arm, two lanterns hanging from it
lamp = Mesh()
lamp.cyl("pole_grey", 0, 0, 0, .5, .16, .13, seg=12)  # the base
lamp.cyl("pole_grey", 0, 0, .5, 7.8, .11, .07, seg=12)
lamp.box("pole_grey", -.8, .8, -.035, .035, 7.55, 7.62)
for sx in (-.75, .75):
    lamp.cyl("pole_grey", sx, 0, 7.30, 7.55, .03, .03, seg=6, cap=False)
    lamp.cyl("pole_grey", sx, 0, 7.12, 7.30, .22, .10, seg=12)  # the hood
    lamp.cyl("lamp_glow", sx, 0, 6.98, 7.12, .17, .2, seg=12)  # the lit glass, its bottom capped
lamp.write("lamp")

for kind, (x, y) in h.furn:
    if IST.distance(Point(x, y)) < 10 and clear(x, y, .4):
        c = np.asarray(IST.interpolate(IST.project(Point(x, y))).coords[0])  # facing the avenue's middle
        props[kind].append(ue(x, y) + [round(-math.degrees(math.atan2(c[1] - y, c[0] - x)), 1)])
json.dump(props, open(os.path.join(OUT, "props.json"), "w"), ensure_ascii=False)
print("props:", {k: len(v) for k, v in props.items() if isinstance(v, list)})
# the tram's path for import_street.py too (it read make_tramline.py's, averaged over both tracks: off the rails)
json.dump(props["tram"], open(os.path.join(HERE, "Import", "street", "tram.json"), "w"))

# ---- U81.4: the landmarks' footprints for make_istiklal_landmarks.py (Blender): each in its own frame (metres east and
# north of its centroid, z from its lowest corner's ground), each edge marked when it faces the avenue (its outward
# side towards it, within 14 m); Galatasaray Lisesi's gate and the railing along the avenue from its grounds' edge
LM = {}
for name, wid in LANDMARKS.items():
    poly = h.bid[wid].buffer(0)
    if poly.exterior.is_ccw is False:
        poly = Polygon(list(poly.exterior.coords)[::-1])
    c = poly.centroid
    ring = [(x - c.x, y - c.y) for x, y in list(poly.exterior.coords)[:-1]]
    z0 = min(elev(x, y) for x, y in poly.exterior.coords)
    front = []
    for i in range(len(ring)):
        (x0, y0), (x1, y1) = ring[i], ring[(i + 1) % len(ring)]
        mx, my = (x0 + x1) / 2 + c.x, (y0 + y1) / 2 + c.y
        nx, ny = y1 - y0, -(x1 - x0)  # outward for a counter-clockwise ring
        q = np.asarray(IST.interpolate(IST.project(Point(mx, my))).coords[0])
        front.append(bool(IST.distance(Point(mx, my)) < 14 and (q[0] - mx) * nx + (q[1] - my) * ny > 0))
    LM[name] = {"ring": [[round(x, 2), round(y, 2)] for x, y in ring], "front": front, "ground": round(z0, 2),
                "zr": [round(elev(x + c.x, y + c.y) - z0, 2) for x, y in ring],  # each corner's ground over the lowest
                "to_avenue": [round(v, 3) for v in (np.asarray(IST.interpolate(IST.project(c)).coords[0]) - [c.x, c.y])],
                "slope": round(max(elev(x, y) for x, y in poly.exterior.coords) - z0, 2)}
    props.setdefault("landmark", []).append([round((c.x + OX) * 100), round(-(c.y + OY) * 100), round(z0 * 100), "lm_" + name])
# the grounds' edge along the avenue: its pieces within 16 m of the avenue's middle line (its sidewalk between)
edge = h.campus.exterior
pts = [np.asarray(edge.interpolate(d).coords[0]) for d in np.arange(0, edge.length, 1.0)]
near = [IST.distance(Point(*p)) < 16 for p in pts]
runs, cur = [], []
for p, ok in zip(pts, near):
    if ok:
        cur.append(p)
    elif cur:
        runs.append(cur)
        cur = []
if cur:
    runs.append(cur)
run = max(runs, key=len)
run = np.asarray(run)
gates = [g for g in h.gates if LineString(run).distance(Point(*g)) < 4]
gx, gy = gates[0] if gates else tuple(run[len(run) // 2])
d = LineString(run).project(Point(gx, gy))
p0, p1 = np.asarray(LineString(run).interpolate(max(d - 1, 0)).coords[0]), np.asarray(LineString(run).interpolate(min(d + 1, LineString(run).length)).coords[0])
ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
gz = elev(gx, gy) + lift_at(gx, gy)
LM["galatasaray_gate"] = {"fence": [[round(x - gx, 2), round(y - gy, 2), round(elev(x, y) + lift_at(x, y) - gz, 2)] for x, y in run[::2]],
                          "axis": round(math.degrees(ang), 2), "ground": round(gz, 2), "gate_from_osm": bool(gates)}
props.setdefault("landmark", []).append([round((gx + OX) * 100), round(-(gy + OY) * 100), round(gz * 100), "lm_galatasaray_gate"])
json.dump(LM, open(os.path.join(OUT, "landmarks.json"), "w"), ensure_ascii=False)
json.dump(props, open(os.path.join(OUT, "props.json"), "w"), ensure_ascii=False)
print("landmarks:", {k: (len(v.get("ring", v.get("fence", []))), sum(v.get("front", []))) for k, v in LM.items()},
      "gate from OSM" if gates else "gate at the railing's middle", "railing %.0f m" % LineString(run).length)

# the passage's name over its entrance: gilt letters on dark green (1024 x 160 px for 6.4 x 1.0 m)
im = Image.new("RGB", (1024, 160), (22, 48, 36))
dr = ImageDraw.Draw(im)
dr.rectangle([6, 6, 1017, 153], outline=(196, 160, 82), width=5)
dr.text((512, 82), "ÇİÇEK PASAJI", fill=(214, 178, 96), font=ImageFont.truetype(font, 96), anchor="mm")
im.save(os.path.join(OUT, "sign_cicek.png"))
