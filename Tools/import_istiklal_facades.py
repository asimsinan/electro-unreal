# U82.1: the photo façades (Tools/make_istiklal_facades.py -> Import/istiklal/facades.gltf) into the level, after
# import_istiklal.py: one mesh, its materials the glTF's own (the importer makes them from the embedded textures), no
# collision (the city's walls behind keep theirs). Run again after make_istiklal_facades.py: the actor ISF_Facades is
# replaced (not IST_, so import_istiklal.py leaves it alone).
# Run: [REMOVE=1] UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_istiklal_facades.py
import json
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "Import", "istiklal")
GAME = "/Game/Istiklal/Facades"
at = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary


def say(m):
    unreal.log_warning("import_istiklal_facades: " + m)


t = unreal.AssetImportTask()
t.filename = os.path.join(SRC, "facades.gltf")
t.destination_path, t.automated, t.save, t.replace_existing = GAME, True, True, True
at.import_asset_tasks([t])
sm = None
for p in (f"{GAME}/facades/StaticMeshes/facades", f"{GAME}/facades", f"{GAME}/StaticMeshes/facades"):
    a = unreal.load_asset(p)
    if isinstance(a, unreal.StaticMesh):
        sm = a
        break
if sm is None:
    for p in eal.list_assets(GAME, recursive=True):
        a = unreal.load_asset(p)
        if isinstance(a, unreal.StaticMesh):
            sm = a
            break
say("mesh: %s, %d material slots" % (sm.get_path_name(), len(sm.get_editor_property("static_materials"))))
ns = sm.get_editor_property("nanite_settings")
ns.set_editor_property("enabled", False)
sm.set_editor_property("nanite_settings", ns)
eal.save_loaded_asset(sm)

P = json.load(open(os.path.join(SRC, "props.json")))
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    if a.get_actor_label().startswith("ISF_"):
        eas.destroy_actor(a)
if os.environ.get("REMOVE") == "1":  # (U85.2: the skins out again after a measurement)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    say("level saved: ISF_Facades removed")
    raise SystemExit
ox, oy = P["origin"]
f = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(ox, oy, 0), unreal.Rotator(0, 0, 0))
f.set_actor_label("ISF_Facades")
f.static_mesh_component.set_static_mesh(sm)
f.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
f.set_folder_path("Istiklal")
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: ISF_Facades at the origin (%d, %d)" % (ox, oy))
