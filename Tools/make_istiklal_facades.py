# U82.1: İstiklal's façades from street photos (Mapillary, CC BY-SA 4.0), the pilot's ten buildings around Galatasaray, as
# textured skins over the city's walls: Import/istiklal/facades/facades.json (by the pilot's scripts: per building the
# skin's bottom-left and bottom-right corner seen from the avenue, in metres x east, y north; its bottom and top height;
# its texture) -> Import/istiklal/facades.gltf, one mesh, a primitive per building (material "fac_<OSM way>", the
# texture embedded), around make_istiklal.py's ORIGIN (Tünel) at height 0, for import_istiklal_facades.py.
# How the textures were made (scratch scripts, U82.1 note in PLAN.md): each photo resampled onto the street wall's plane
# with Mapillary's camera rotation (its positions are metres off, its rotations are not), photos of a sequence registered
# to each other (SIFT, scale and shift), a group placed by the façades' edges read on a ruler, per building the photos
# ranked by sharpness and agreement with the other sequences, the best one first and the rest filling its gaps.
# Run: [FACADES=facades_median] uv run --with numpy python Tools/make_istiklal_facades.py
import base64
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "Import", "istiklal", os.environ.get("FACADES", "facades"))  # (U85.2: FACADES=facades_median)
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
ORIGIN = (28.9747, 41.0288)  # make_istiklal.py's
OX, OY = (ORIGIN[0] - LON0) * KX, (ORIGIN[1] - LAT0) * KY

rows = json.load(open(os.path.join(SRC, "facades.json")))
blob, views, accs, prims, mats, images = bytearray(), [], [], [], [], []


def pad():
    while len(blob) % 4:
        blob.append(0)


def add(arr, comp, typ, target=None, minmax=False):
    data = np.asarray(arr, dtype=np.float32 if comp == 5126 else np.uint32)
    pad()
    views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes, **({"target": target} if target else {})})
    blob.extend(data.tobytes())
    acc = {"bufferView": len(views) - 1, "componentType": comp, "count": len(data), "type": typ}
    if minmax:
        acc["min"], acc["max"] = data.min(0).tolist(), data.max(0).tolist()
    accs.append(acc)
    return len(accs) - 1


for r in rows:
    (lx, ly), (rx, ry) = r["left"], r["right"]
    lx, ly, rx, ry = lx - OX, ly - OY, rx - OX, ry - OY
    z0, z1 = r["z0"], r["z1"]
    # the skin faces the avenue: seen from there, left to right, bottom to top
    pos = np.array([(lx, ly, z0), (rx, ry, z0), (rx, ry, z1), (lx, ly, z1)], float)
    ex, ey = rx - lx, ry - ly
    # the normal, (left to right) x up, points at the viewer; the winding bottom-left, bottom-right, top-right is
    # counter-clockwise seen from there (glTF's front)
    nrm = np.array([ey, -ex, 0.0]) / math.hypot(ex, ey)
    uv = [(0, 1), (1, 1), (1, 0), (0, 0)]
    idx = [0, 1, 2, 0, 2, 3]
    P = pos[:, [0, 2, 1]] * [1, 1, -1]
    N = np.tile(nrm, (4, 1))[:, [0, 2, 1]] * [1, 1, -1]
    prims.append({"attributes": {"POSITION": add(P, 5126, "VEC3", 34962, True), "NORMAL": add(N, 5126, "VEC3", 34962),
                                 "TEXCOORD_0": add(uv, 5126, "VEC2", 34962)}, "indices": add(idx, 5125, "SCALAR", 34963), "material": len(mats)})
    png = open(os.path.join(SRC, r["tex"]), "rb").read()
    pad()
    views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(png)})
    blob.extend(png)
    images.append({"bufferView": len(views) - 1, "mimeType": "image/png", "name": "fac_%d" % r["id"]})
    mats.append({"name": "fac_%d" % r["id"], "pbrMetallicRoughness": {"metallicFactor": 0.0, "roughnessFactor": .85,
                                                                       "baseColorTexture": {"index": len(images) - 1}}})
g = {"asset": {"version": "2.0", "generator": "electro make_istiklal_facades.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
     "nodes": [{"mesh": 0, "name": "facades"}], "meshes": [{"name": "facades", "primitives": prims}], "materials": mats,
     "accessors": accs, "bufferViews": views, "images": images, "textures": [{"source": i} for i in range(len(images))],
     "buffers": [{"byteLength": len(blob), "uri": "data:application/octet-stream;base64," + base64.b64encode(bytes(blob)).decode()}]}
json.dump(g, open(os.path.join(HERE, "Import", "istiklal", "facades.gltf"), "w"))
print("facades.gltf: %d buildings, %.1f MB" % (len(rows), len(blob) / 1e6))
