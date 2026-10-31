# U50.2b: the street surfaces from Quixel Megascans scans in the user's Fab library (prep_megascans.py's FAB), for the
# city's own materials (import_megascans.py sets them on MI_asphalt and MI_paving): colour, normal (OpenGL's green
# turned for DirectX, as the city's master takes it) and roughness at 2,048 px, Import/megascans/surf/<surface>_*.jpg.
#   asphalt   Fine American Road (2 x 2 m scan)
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

for surface, scan in SURFACES.items():
    for kind, ms in (("color", "BaseColor"), ("normal", "Normal"), ("rough", "Roughness")):
        hits = sorted(FAB.glob(f"{scan}-*/texture-set/high/*/*_4K_{ms}.jpg"))
        if not hits:
            print("SURFACE missing", scan, ms)
            continue
        img = Image.open(hits[0]).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
        if kind == "normal":
            a = np.asarray(img).copy()
            a[..., 1] = 255 - a[..., 1]
            img = Image.fromarray(a)
        img.save(OUT / f"{surface}_{kind}.jpg", quality=90)
        print("SURFACE", surface, kind)
