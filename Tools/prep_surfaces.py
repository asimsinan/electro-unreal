# U50.2b: the street surfaces from Quixel Megascans scans in the user's Fab library (prep_megascans.py's FAB), for the
# city's own materials (import_megascans.py sets them on MI_asphalt and MI_paving): colour, normal (OpenGL's green
# turned for DirectX, as the city's master takes it) and roughness at 2,048 px, Import/megascans/surf/<surface>_*.jpg.
#   asphalt   Fine American Road (2 x 2 m scan), its painted lines taken out (U53.3): the American double yellow centre
#             line and the white edge lines ran along every road every 2 m (Turkish roads are marked in white, and the
#             city builder draws the markings itself); each band is covered by clean asphalt from 400 px aside,
#             blended over 16 px at its edges, the same in all three maps
#   paving    Worn Pavement (1 x 1 m, square sidewalk tiles)
# Run: uv run --with pillow --with numpy python Tools/prep_surfaces.py
from pathlib import Path

import numpy as np
from PIL import Image

FAB = Path("/Users/Shared/UnrealEngine/Launcher/VaultCache/FabLibrary")
OUT = Path(__file__).resolve().parents[1] / "Import" / "megascans" / "surf"
OUT.mkdir(parents=True, exist_ok=True)
SIZE = 2048
SURFACES = {"asphalt": "Fine_American_Road", "paving": "Worn_Pavement"}

LINES = ((70, 135), (945, 1090), (1915, 1980))  # px at 2,048: the scan's painted lines with their worn edges


def unline(a):
    a = a.astype(np.float64).copy()
    w = a.shape[1]
    for x0, x1 in LINES:
        dx = 400 if x1 + 400 < w - 20 else -400
        for x in range(x0 - 16, x1 + 16):
            t = min(1.0, (x - (x0 - 16)) / 16, ((x1 + 16) - x) / 16)
            a[:, x] = a[:, x] * (1 - t) + a[:, x + dx] * t
    return np.clip(a, 0, 255).astype(np.uint8)


for surface, scan in SURFACES.items():
    for kind, ms in (("color", "BaseColor"), ("normal", "Normal"), ("rough", "Roughness")):
        hits = sorted(FAB.glob(f"{scan}-*/texture-set/high/*/*_4K_{ms}.jpg"))
        if not hits:
            print("SURFACE missing", scan, ms)
            continue
        img = Image.open(hits[0]).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
        if surface == "asphalt":
            img = Image.fromarray(unline(np.asarray(img)))
        if kind == "normal":
            a = np.asarray(img).copy()
            a[..., 1] = 255 - a[..., 1]
            img = Image.fromarray(a)
        img.save(OUT / f"{surface}_{kind}.jpg", quality=90)
        print("SURFACE", surface, kind)
