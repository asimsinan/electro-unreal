# U89.2: is this checkout ready to open? Looks for the engine, Xcode and the content folders, and says which step of
# README.md brings what is missing. Reads only; changes nothing.
# Run: python3 Tools/check_setup.py   (exit code 1 when something the game cannot open without is missing)
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
UE = Path("/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor.app")

# (path under the project, needed to open the level?, what it is, README step)
CONTENT = [
    ("Content/Maps/Istanbul.umap", True, "harita", "3 (içerik paketi)"),
    ("Content/City", True, "şehir", "3 (içerik paketi)"),
    ("Content/Data/street.json", True, "sokak verisi", "3 (içerik paketi)"),
    ("Content/Data/search.json", True, "harita araması", "3 (içerik paketi)"),
    ("Content/Landmarks", False, "simge yapılar", "3 (içerik paketi)"),
    ("Content/Istiklal", False, "İstiklal Caddesi", "3 (içerik paketi)"),
    ("Content/Street", False, "sokak eşyaları ve trafik", "3 (içerik paketi)"),
    ("Content/Fleet", False, "ELECTRO kamyonetleri", "3 (içerik paketi)"),
    ("Content/Pedestrians", False, "yayalar", "3 (içerik paketi)"),
    ("Content/Sound", False, "sesler", "3 (içerik paketi)"),
    ("Content/UI", False, "arayüz", "3 (içerik paketi)"),
    ("Content/CitySampleVehicles", False, "arabalar (Epic, City Sample Vehicles)", "4 (Fab)"),
    ("Content/Megascans", False, "bank, çöp kutusu, rögar, duvar yazısı (Megascans)", "4 (Fab)"),
    ("Plugins/MetaHumanCrowdContent", False, "MetaHuman Crowd Sample eklentisi", "4 (Fab, bağlantı)"),
    ("Content/MetaHumans/Player", False, "oyuncunun MetaHuman bedeni", "4 (make_player_mh.py)"),
    ("Content/MetaHumans/Crowd", False, "kalabalığın MetaHuman'ları", "4 (make_crowd_mh.py)"),
    ("Content/Foliage/Trees2", False, "yapraklı ağaçlar", "4 (make_trees_ue.py)"),
]


def size(p: Path) -> str:
    if p.is_file():
        n = p.stat().st_size
    else:
        n = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB"


def main() -> int:
    bad = 0
    print("Araçlar")
    ok = UE.exists()
    print(f"  {'var ' if ok else 'YOK '} Unreal Engine 5.8  ({UE.parents[3]})")
    bad += not ok
    try:
        xc = subprocess.run(["xcodebuild", "-version"], capture_output=True, text=True, timeout=30, check=False)
        ok, what = xc.returncode == 0, (xc.stdout.splitlines() or ["?"])[0]
    except (OSError, subprocess.TimeoutExpired):
        ok, what = False, "bulunamadı"
    print(f"  {'var ' if ok else 'YOK '} Xcode  ({what})")
    bad += not ok
    for tool, why in (("uv", "hazırlık betikleri"), ("git", "depo")):
        print(f"  {'var ' if shutil.which(tool) else 'yok '} {tool}  ({why})")
    blender = Path("/Applications/Blender.app").exists()
    print(f"  {'var ' if blender else 'yok '} Blender  (yalnız bazı hazırlık betikleri)")
    free = shutil.disk_usage(HERE).free / 1e9
    print(f"  boş disk: {free:.0f} GB" + ("  (az: Unreal'in önbelleği 30–40 GB ister)" if free < 60 else ""))

    print("İçerik")
    for rel, needed, what, step in CONTENT:
        p = HERE / rel
        if p.exists():
            print(f"  var   {rel}  ({what}, {size(p)})")
        else:
            print(f"  {'YOK ' if needed else 'yok '}  {rel}  ({what}) -> README adım {step}")
            bad += needed
    print("Sonuç:", "açılmaya hazır." if not bad else f"{bad} zorunlu parça eksik (YOK ile işaretli).")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
