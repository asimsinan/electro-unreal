# U89.5: the city builder's inputs, into Import/in/ (outside git). Each step is skipped when its output is there.
#   osm/Istanbul_adalar.osm.pbf  OpenStreetMap (ODbL): BBBike's Istanbul extract, which ends at 40.896 N, merged with the
#                                Princes' Islands from Overpass
#   web/offline/dem.json, .png   the terrain grid (AWS Terrain Tiles), by Tools/build_city_dem.py
#   web/istanbul120*.json        the delivery plan's customers and routes (data/plan/, from electro-v2)
#   acg/*.zip                    16 ambientCG texture sets (CC0)
# Today's OpenStreetMap is not the snapshot the published city was built from (2026-10-30, islands 2026-11-20): a
# rebuild gives today's Istanbul, not the same bytes.
# Run: uv run --with osmium --with numpy --with pillow python Tools/fetch_city_inputs.py   (about 220 MB of downloads)
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
IN = HERE / "Import" / "in"
UA = {"User-Agent": "city-builder/1.0"}
BBBIKE = "https://download.bbbike.org/osm/bbbike/Istanbul/Istanbul.osm.pbf"
OVERPASS = "https://overpass-api.de/api/interpreter"
ISLANDS = "[out:xml][timeout:300];(nwr(40.84,29.05,40.90,29.14););(._;>;);out meta;"
DEM_BOX = ["28.74", "40.85", "29.14", "41.185", "13", "0.00015"]  # west south east north zoom step
ACG = ["Asphalt023S", "Bark007", "Bark012", "Concrete034", "Facade001", "Facade005", "Facade018A", "Facade020A", "Grass001",
       "PaintedWood005", "PavingStones070", "PavingStones111", "Plaster003", "Plaster007", "RoofingTiles014A", "Wood049"]


def get(url, dest, data=None):
    print("downloading", dest.relative_to(HERE))
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=UA), timeout=900) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    tmp.rename(dest)


def main():
    pbf = IN / "osm" / "Istanbul_adalar.osm.pbf"
    if not pbf.exists():
        import osmium

        base, isl = IN / "osm" / "Istanbul.osm.pbf", IN / "osm" / "adalar.osm"
        if not base.exists():
            get(BBBIKE, base)
        if not isl.exists():
            get(OVERPASS, isl, urllib.parse.urlencode({"data": ISLANDS}).encode())
        mr = osmium.MergeInputReader()
        mr.add_file(str(base))
        mr.add_file(str(isl))
        w = osmium.SimpleWriter(str(pbf), overwrite=True)
        mr.apply(w, idx="flex_mem", simplify=True)
        w.close()
    for name in ("istanbul120.geo.json", "istanbul120.json"):
        (IN / "web").mkdir(parents=True, exist_ok=True)
        shutil.copy(HERE / "data" / "plan" / name, IN / "web" / name)
    if not (IN / "web" / "offline" / "dem.png").exists():
        (IN / "web" / "offline").mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, str(HERE / "Tools" / "build_city_dem.py"), str(IN / "web" / "offline"), *DEM_BOX], check=True)
    for a in ACG:
        z = IN / "acg" / f"{a}_1K-JPG.zip"
        if not z.exists():
            get(f"https://ambientcg.com/get?file={a}_1K-JPG.zip", z)
    for p in sorted(IN.rglob("*")):
        if p.is_file() and p.parent.name != "dem_cache" and "tiles" not in p.parts and "tex" not in p.parts:
            print(f"  {p.stat().st_size / 1e6:8.1f} MB  {p.relative_to(HERE)}")


if __name__ == "__main__":
    main()
