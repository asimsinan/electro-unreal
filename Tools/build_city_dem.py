# A city's terrain in one file (istanbul.html offline base, U34): the open Terrarium elevation tiles (AWS Terrain Tiles;
# SRTM and others) at a zoom resampled to a regular lon/lat grid over a box, written as a Terrarium-encoded PNG
# (height = R*256 + G + B/256 - 32768 m, above sea level) with a JSON header. The page builds its Cesium terrain from it
# and the offline city geometry (build_offline_city.py) takes its heights from the same grid, so the two agree.
# Run (the game's grid; Tools/fetch_city_inputs.py does it):
#   uv run --with numpy --with pillow python Tools/build_city_dem.py Import/in/web/offline 28.74 40.85 29.14 41.185 13 0.00015
# Source: electro-web/src/build_city_dem.py (U89.5).
import io
import json
import math
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(sys.argv[1])
W, S, E, N = map(float, sys.argv[2:6])
Z, STEP = int(sys.argv[6]), float(sys.argv[7])


def tile_xy(lon, lat, z):
    n, r = 2**z, math.radians(lat)
    return (lon + 180) / 360 * n, (1 - math.log(math.tan(r) + 1 / math.cos(r)) / math.pi) / 2 * n


CACHE = Path(__file__).resolve().parents[1] / "Import" / "in" / "dem_cache"  # outside git


def tile(tx, ty):
    """One Terrarium tile, from the cache or the network (a few tries: the connection can drop)."""
    f = CACHE / f"{Z}_{tx}_{ty}.png"
    if f.exists():
        return f.read_bytes()
    url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{Z}/{tx}/{ty}.png"
    for k in range(6):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                b = r.read()
            CACHE.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b)
            return b
        except OSError as e:
            print("retry", tx, ty, e)
            time.sleep(2 + 3 * k)
    raise SystemExit(f"could not fetch {url}")


x0, y0 = tile_xy(W, N, Z)
x1, y1 = tile_xy(E, S, Z)
tx0, ty0, tx1, ty1 = int(x0), int(y0), int(x1), int(y1)
mosaic = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256), dtype=np.float32)
for ty in range(ty0, ty1 + 1):
    for tx in range(tx0, tx1 + 1):
        a = np.asarray(Image.open(io.BytesIO(tile(tx, ty))).convert("RGB"), dtype=np.float32)
        mosaic[(ty - ty0) * 256 : (ty - ty0 + 1) * 256, (tx - tx0) * 256 : (tx - tx0 + 1) * 256] = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
lons = np.arange(W, E + 1e-9, STEP)
lats = np.arange(N, S - 1e-9, -STEP)  # rows from north to south
LON, LAT = np.meshgrid(lons, lats)
fx, fy = tile_xy(LON, LAT, Z) if False else ((LON + 180) / 360 * 2**Z, (1 - np.log(np.tan(np.radians(LAT)) + 1 / np.cos(np.radians(LAT))) / np.pi) / 2 * 2**Z)
px, py = (fx - tx0) * 256, (fy - ty0) * 256
i0, j0 = np.floor(px).astype(int), np.floor(py).astype(int)
a, b = px - i0, py - j0
i1, j1 = np.minimum(i0 + 1, mosaic.shape[1] - 1), np.minimum(j0 + 1, mosaic.shape[0] - 1)
h = (mosaic[j0, i0] * (1 - a) + mosaic[j0, i1] * a) * (1 - b) + (mosaic[j1, i0] * (1 - a) + mosaic[j1, i1] * a) * b
v = np.clip(h + 32768, 0, 65535.996)
rgb = np.stack([np.floor(v / 256), np.floor(v) % 256, np.floor((v - np.floor(v)) * 256)], axis=-1).astype(np.uint8)
OUT.mkdir(parents=True, exist_ok=True)
Image.fromarray(rgb, "RGB").save(OUT / "dem.png", optimize=True)
(OUT / "dem.json").write_text(json.dumps({"w": W, "n": N, "step": STEP, "cols": len(lons), "rows": len(lats), "encoding": "terrarium",
                                          "source": f"AWS Terrain Tiles (Terrarium, zoom {Z}): SRTM, GMTED and others", "min": float(h.min()), "max": float(h.max())}))
print(len(lons), "x", len(lats), "heights", round(float(h.min())), "-", round(float(h.max())), "m;", (OUT / "dem.png").stat().st_size // 1024, "KB")