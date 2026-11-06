# U61.5 (after U52's import_van_v2.py): the ELECTRO van made from the reference sheet (electro-v2 docs/blender/van_build.py
# --projected --export: Import/van_v3/electro_van_v3.glb, its looks the sheet's own pixels baked) on the Fleet: imported
# under /Game/Fleet/van_v3 (the body electro_truck with its baked textures and its lamps' glow, the four wheels in the
# van's frame, each its own baked texture so its pattern turns with it), its windows in the old van's glass, the cab's
# navigation screen in M_CabNav; the Fleet's four vehicles all get it, with its own cab and the driver's eyes over its
# left seat. The older vans' assets stay; import_van_v2.py puts the U52 van back.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_van_v3.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = "/Game/Fleet/van_v3"
eal = unreal.EditorAssetLibrary


def say(m):
    unreal.log_warning("import_van_v3: " + m)


t = unreal.AssetImportTask()
t.filename = os.path.join(HERE, "Import", "van_v3", "electro_van_v3.glb")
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
    raise SystemExit("import_van_v3: the body or a wheel is missing")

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
    raise SystemExit("import_van_v3: no Fleet actor")
n = max(4, len(fleet.get_editor_property("truck_meshes")))
fleet.set_editor_property("truck_meshes", [truck] * n)
fleet.set_editor_property("wheel_meshes", wheels * n)
fleet.set_editor_property("own_cab", True)
fleet.set_editor_property("driver_eye", unreal.Vector(66.0, -45.0, 142.0))
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say(f"level saved: {n} vans on the new model")
