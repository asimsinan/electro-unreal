# U52: the photorealistic van (Tools/van_v2/build.py --export: Import/van_v2/electro_van_v2.glb) on the Fleet: imported
# under /Game/Fleet/van_v2 (the body electro_truck with its baked textures, the four wheels in the van's frame), its glass,
# tail lamps and tyres in the old van's Unreal materials (the brake light works), the cab's navigation screen in
# M_CabNav; the Fleet's four vehicles all get it, with its own cab and the driver's eyes over its left seat. The old
# vans' assets stay; make_truck.py puts them back.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_van_v2.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = "/Game/Fleet/van_v2"
eal = unreal.EditorAssetLibrary


def say(m):
    unreal.log_warning("import_van_v2: " + m)


t = unreal.AssetImportTask()
t.filename = os.path.join(HERE, "Import", "van_v2", "electro_van_v2.glb")
t.destination_path, t.automated, t.save, t.replace_existing = GAME, True, True, True
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])

meshes = {}
for path in eal.list_assets(GAME, recursive=True):
    a = eal.load_asset(path)
    if isinstance(a, unreal.StaticMesh):
        meshes[a.get_name()] = a
say("meshes: " + ", ".join(sorted(meshes)))
truck = meshes.get("electro_truck")
wheels = [meshes.get(f"wheel_{w}") for w in ("fl", "fr", "rl", "rr")]
if not truck or not all(wheels):
    raise SystemExit("import_van_v2: the body or a wheel is missing")

by_slot = {"trk_glass": "/Game/Fleet/M_TruckGlass2", "trk_tail": "/Game/Fleet/M_TruckTail2",
           "trk_tyre": "/Game/Fleet/M_TruckRubber2", "cab_nav": "/Game/Fleet/Cab/M_CabNav"}
for sm in [truck] + wheels:
    for i, slot in enumerate(sm.get_editor_property("static_materials")):
        path = by_slot.get(str(slot.get_editor_property("material_slot_name")))
        if path:
            m = unreal.load_asset(path)
            if m:
                sm.set_material(i, m)
            else:
                say("no material " + path)
    eal.save_loaded_asset(sm)
b = truck.get_bounding_box()
say(f"body {b.min} - {b.max}")

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
fleet = next((a for a in eas.get_all_level_actors() if a.get_actor_label() == "Fleet"), None)
if not fleet:
    raise SystemExit("import_van_v2: no Fleet actor")
n = max(4, len(fleet.get_editor_property("truck_meshes")))
fleet.set_editor_property("truck_meshes", [truck] * n)
fleet.set_editor_property("wheel_meshes", wheels * n)
fleet.set_editor_property("own_cab", True)
fleet.set_editor_property("driver_eye", unreal.Vector(105.0, -50.0, 160.0))
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say(f"level saved: {n} vans on the new model")
