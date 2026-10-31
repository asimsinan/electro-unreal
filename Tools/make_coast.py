# U50.2b: the shoreline for the sea's sound: land cells of the city's terrain grid (over 0.5 m) next to a sea cell (at
# or under 0), thinned to one every 120 m, in Unreal cm at 2 m over the sea -> Import/street/coast.json. The waves are
# heard only within about 160 m of these (import_street.py).
# Run inside electro-v2:
#   uv run --with pillow --with numpy python ../electro-unreal/Tools/make_coast.py ../electro-web/istanbul/offline
import json
import math
import os
import sys

import numpy as np
from PIL import Image

LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))
BOX = (28.93, 40.975, 29.085, 41.11)  # Golden Horn, the historic peninsula, the Bosphorus to Bebek, Üsküdar and Kadıköy
m = json.load(open(os.path.join(sys.argv[1], "dem.json")))
a = np.asarray(Image.open(os.path.join(sys.argv[1], "dem.png")).convert("RGB"), dtype=np.float64)
D = a[..., 0] * 256 + a[..., 1] + a[..., 2] / 256 - 32768
land, sea = D > .5, D <= 0.0
edge = land & (np.roll(sea, 1, 0) | np.roll(sea, -1, 0) | np.roll(sea, 1, 1) | np.roll(sea, -1, 1))
rows, cols = np.nonzero(edge)
pts = []
for r, c in zip(rows, cols):
    lon, lat = m["w"] + c * m["step"], m["n"] - r * m["step"]
    if BOX[0] < lon < BOX[2] and BOX[1] < lat < BOX[3]:
        pts.append(((lon - LON0) * KX, (lat - LAT0) * KY))
keep = []
grid = {}
for x, y in pts:  # one per 120 m cell
    k = (int(x // 120), int(y // 120))
    if k not in grid:
        grid[k] = (x, y)
        keep.append([round(x * 100), round(-y * 100), 200])
dst = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "street", "coast.json")
json.dump(keep, open(dst, "w"))
print("COAST", len(pts), "edge cells,", len(keep), "sound places")
