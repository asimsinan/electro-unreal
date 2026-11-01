# U50.3b: the vans made more real in Blender (van_improve.py: Import/van/truck_<colour>.glb) over the web's ones in each
# colour's folder (/Game/Fleet/truck_<colour>/truck_<colour>/: the body electro_truck and its four wheels, the same names
# and paths, so the Fleet keeps them); then make_truck.py dresses them in Unreal's materials again.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_van.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COLOURS = ["2c4ee0", "e8590c", "0e9f6e", "c2255c"]
tasks = []
for c in COLOURS:
    t = unreal.AssetImportTask()
    t.filename = os.path.join(HERE, "Import", "van", f"truck_{c}.glb")
    t.destination_path, t.automated, t.save, t.replace_existing = f"/Game/Fleet/truck_{c}", True, True, True
    tasks.append(t)
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
for c in COLOURS:
    sm = unreal.load_asset(f"/Game/Fleet/truck_{c}/truck_{c}/StaticMeshes/electro_truck")
    b = sm.get_bounding_box() if sm else None
    unreal.log_warning(f"import_van: {c} body {'missing' if not sm else f'{b.min} - {b.max}'}")
