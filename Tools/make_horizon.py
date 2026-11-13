# U50.2: the land beyond the city's edge, out to the horizon. The far tiles (build_offline_city.py) reach about 30 x 14 km;
# past them the sea plane ran to the sky everywhere: no Sarıyer and the Belgrad Forest to the north, no Ataşehir and
# Ümraniye to the east. This writes the ground of a 110 x 72 km box round the city, outside the far tiles' rectangle,
# from the same open elevation tiles (AWS Terrain Tiles, Terrarium; zoom 10, about 120 m a pixel), in 200 m cells:
# only land (a cell with a corner 1 m over the sea or more, the far tiles' rule), no buildings. Per vertex (linear) the
# land's colour, meadow to wood green, darker on steep slopes, and in alpha how built-up it is: much near the city,
# little far off and high up, a 3 km patchwork between (the material draws roofs and streets by it). The world's frame is build_offline_city.py's (LON0, LAT0; x east, y north, metres);
# glTF tiles of 20 km (x east, y up, z south, metres from the tile's centre) for import_horizon.py.
# Run: uv run --with numpy --with pillow python Tools/make_horizon.py [the terrain grid's folder]
import io
import json
import math
import struct
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "Import" / "horizon"
CACHE = OUT / "dem_cache"
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
W, S, E, N = 28.30, 40.73, 29.62, 41.38  # about 110 x 72 km
Z = 10
CELL, TILE = 200.0, 20000.0  # m
# the far tiles' rectangle (x0, x1, y0, y1 m): their own ground there. Their terrain grid's box (dem.json) in their
# 1.6 km tiles (build_offline_city.py's FT), else this coarse ground (120 m a pixel) lies over the shore's sea and a metre
# over the streets where the grid has grown (U55.7: Yeşilköy, Bakırköy). The grid's folder as the argument (the one the
# city was built with); without it the box of U55.7
HOLE = (-19200.0, 11200.0, -11200.0, 8000.0)
if len(sys.argv) > 1:
    _d = json.loads((Path(sys.argv[1]) / "dem.json").read_text())
    _e, _s = _d["w"] + _d["step"] * (_d["cols"] - 1), _d["n"] - _d["step"] * (_d["rows"] - 1)
    _x0, _x1 = (_d["w"] - 28.95) * KX, (_e - 28.95) * KX
    _y0, _y1 = (_s - 41.05) * KY, (_d["n"] - 41.05) * KY
    HOLE = (math.floor(_x0 / 1600) * 1600.0, math.ceil(_x1 / 1600) * 1600.0, math.floor(_y0 / 1600) * 1600.0, math.ceil(_y1 / 1600) * 1600.0)


def tile_xy(lon, lat):
    n, r = 2**Z, np.radians(lat)
    return (np.asarray(lon) + 180) / 360 * n, (1 - np.log(np.tan(r) + 1 / np.cos(r)) / np.pi) / 2 * n


def tile(tx, ty):
    f = CACHE / f"{Z}_{tx}_{ty}.png"
    if not f.exists():
        url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{tx}/{ty}.png"
        for k in range(6):
            try:
                with urllib.request.urlopen(url, timeout=60) as r:
                    b = r.read()
                break
            except OSError:
                time.sleep(2 + 3 * k)
        else:
            raise SystemExit(f"could not fetch {url}")
        CACHE.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b)
    a = np.asarray(Image.open(io.BytesIO(f.read_bytes())).convert("RGB"), dtype=np.float64)
    return a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768


x0, y0 = map(float, tile_xy(W, N))
x1, y1 = map(float, tile_xy(E, S))
TX, TY = range(int(x0), int(x1) + 1), range(int(y0), int(y1) + 1)
MOS = np.vstack([np.hstack([tile(tx, ty) for tx in TX]) for ty in TY])  # 256 px a tile


def elev(lon, lat):
    fx, fy = tile_xy(lon, lat)
    c, r = (fx - TX[0]) * 256 - .5, (fy - TY[0]) * 256 - .5
    c0 = np.clip(np.floor(c).astype(int), 0, MOS.shape[1] - 2)
    r0 = np.clip(np.floor(r).astype(int), 0, MOS.shape[0] - 2)
    a, b = np.clip(c - c0, 0, 1), np.clip(r - r0, 0, 1)
    return (MOS[r0, c0] * (1 - a) + MOS[r0, c0 + 1] * a) * (1 - b) + (MOS[r0 + 1, c0] * (1 - a) + MOS[r0 + 1, c0 + 1] * a) * b


def lonlat(x, y):
    return LON0 + x / KX, LAT0 + y / KY


def patch(x, y):
    """A smooth 0-1 field over a 3 km lattice (hashed corners, bilinear)."""
    gx, gy = x / 3000.0, y / 3000.0
    ix, iy = np.floor(gx).astype(np.int64), np.floor(gy).astype(np.int64)
    fx, fy = gx - ix, gy - iy

    def h(i, j):
        v = (i * 73856093) ^ (j * 19349663)
        return ((v * 2654435761) % 1000003) / 1000003.0

    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    return (h(ix, iy) * (1 - fx) + h(ix + 1, iy) * fx) * (1 - fy) + (h(ix, iy + 1) * (1 - fx) + h(ix + 1, iy + 1) * fx) * fy


def gltf(path, pos, nrm, col, idx):
    pos, nrm, col = pos.astype(np.float32), nrm.astype(np.float32), col.astype(np.float32)
    idx = idx.astype(np.uint32)
    blobs = [pos.tobytes(), nrm.tobytes(), col.tobytes(), idx.tobytes()]
    offs = np.cumsum([0] + [len(b) for b in blobs])
    bin_ = b"".join(blobs)
    path.with_suffix(".bin").write_bytes(bin_)
    views = [{"buffer": 0, "byteOffset": int(offs[i]), "byteLength": len(blobs[i]), "target": 34962 if i < 3 else 34963} for i in range(4)]
    acc = [{"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3", "min": pos.min(0).tolist(), "max": pos.max(0).tolist()},
           {"bufferView": 1, "componentType": 5126, "count": len(nrm), "type": "VEC3"},
           {"bufferView": 2, "componentType": 5126, "count": len(col), "type": "VEC4"},
           {"bufferView": 3, "componentType": 5125, "count": len(idx), "type": "SCALAR"}]
    doc = {"asset": {"version": "2.0", "generator": "electro make_horizon.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"mesh": 0, "name": path.stem}], "materials": [{"name": "horizon", "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": .95}}],
           "meshes": [{"name": path.stem, "primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "COLOR_0": 2}, "indices": 3, "material": 0}]}],
           "buffers": [{"uri": path.with_suffix(".bin").name, "byteLength": len(bin_)}], "bufferViews": views, "accessors": acc}
    path.write_text(json.dumps(doc))


OUT.mkdir(parents=True, exist_ok=True)
for old in OUT.glob("hz_*"):
    old.unlink()
X0, X1 = (W - LON0) * KX, (E - LON0) * KX
Y0, Y1 = (S - LAT0) * KY, (N - LAT0) * KY
index, tris = [], 0
for tx in range(int(math.floor(X0 / TILE)), int(math.ceil(X1 / TILE))):
    for ty in range(int(math.floor(Y0 / TILE)), int(math.ceil(Y1 / TILE))):
        g = np.arange(0, TILE + CELL / 2, CELL)
        X, Y = np.meshgrid(tx * TILE + g, ty * TILE + g)
        lon, lat = lonlat(X, Y)
        H = elev(lon, lat)
        n = len(g)
        zf = H.ravel()
        ids = []
        for r in range(n - 1):
            for c in range(n - 1):
                a = r * n + c
                mx, my = X[r, c] + CELL / 2, Y[r, c] + CELL / 2
                inside = HOLE[0] < mx < HOLE[1] and HOLE[2] < my < HOLE[3]
                if inside or not (W <= lon[r, c] <= E and S <= lat[r, c] <= N) or max(zf[a], zf[a + 1], zf[a + n], zf[a + n + 1]) < 1.0:
                    continue
                ids += [a, a + 1, a + n + 1, a, a + n + 1, a + n]  # counter-clockwise seen from above in the glTF frame
        if not ids:
            continue
        dzx, dzy = np.gradient(H, CELL, axis=1), np.gradient(H, CELL, axis=0)
        nrm_en = np.stack([-dzx.ravel(), -dzy.ravel(), np.ones(H.size)], 1)
        nrm_en /= np.linalg.norm(nrm_en, axis=1, keepdims=True)
        # colour: built-up near (within ~20 km), wood far and high, a patchwork between; steep slopes darker
        d = np.hypot(X, Y).ravel()
        green = np.clip((d - 14000) / 22000, 0, 1) * .7 + np.clip((zf - 120) / 150, 0, 1) * .4 + (patch(X, Y).ravel() - .5) * .6
        green = np.clip(green, 0, 1)[:, None]
        # rgb the land's own colour (meadow to wood, steep slopes darker), alpha how built-up (import_horizon.py's
        # material lays roofs and streets there)
        meadow, wood = np.array([.07, .09, .04]), np.array([.035, .06, .025])
        col = (meadow * (1 - green) + wood * green) * (.6 + .4 * nrm_en[:, 2:3])
        col = np.hstack([col, 1 - green])
        cx, cy = (tx + .5) * TILE, (ty + .5) * TILE
        # the glTF frame: x east, y up, z south; metres from the tile's centre
        pos = np.stack([X.ravel() - cx, zf, -(Y.ravel() - cy)], 1)
        nrm = np.stack([nrm_en[:, 0], nrm_en[:, 2], -nrm_en[:, 1]], 1)
        name = f"hz_{tx}_{ty}".replace("-", "m")
        gltf(OUT / f"{name}.gltf", pos, nrm, col, np.array(ids))
        index.append({"name": name, "ue": [cx * 100, -cy * 100, 0.0]})
        tris += len(ids) // 3
json.dump({"tiles": index, "source": f"AWS Terrain Tiles (Terrarium, zoom {Z})"}, open(OUT / "index.json", "w"))
print(f"make_horizon: {len(index)} tiles, {tris} triangles, {len(list(CACHE.glob('*.png')))} elevation tiles")
