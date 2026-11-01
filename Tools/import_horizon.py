# U50.2: the land to the horizon (make_horizon.py's glTF tiles, Import/horizon) into the level: imported into
# /Game/Horizon, one material for all (the vertex colour, rough), each tile an actor "hz_*" in the Horizon folder at its
# place (index.json), out of the distance fields, casting no shadow (like the far tiles) and with no collision. Repeatable: the tiles are
# imported again and the actors placed again.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_horizon.py
import json
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "Import", "horizon")
GAME = "/Game/Horizon"
at = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary


def say(m):
    unreal.log_warning("import_horizon: " + m)


index = json.load(open(os.path.join(SRC, "index.json")))
tasks = []
for t in index["tiles"]:
    task = unreal.AssetImportTask()
    task.filename, task.destination_path, task.automated, task.save, task.replace_existing = os.path.join(SRC, t["name"] + ".gltf"), GAME, True, True, True
    tasks.append(task)
at.import_asset_tasks(tasks)

# the material: the vertex colour's land, and where its alpha says built-up a city seen from afar as the far tiles show
# it: plaster-light buildings, some with tile-red roofs, in about 40 m patches over green ground (two noises over world
# coordinates; red, grey and dark streets averaged into a desert brown)
path = f"{GAME}/M_Horizon2"
if eal.does_asset_exist(path):
    eal.delete_asset(path)
m = at.create_asset("M_Horizon2", GAME, unreal.Material, unreal.MaterialFactoryNew())


def node(cls, x, y, **props):
    e = mel.create_material_expression(m, getattr(unreal, "MaterialExpression" + cls), x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def lerp(a, b, t, x, y):
    e = node("LinearInterpolate", x, y)
    mel.connect_material_expressions(a, "", e, "A")
    mel.connect_material_expressions(b, "", e, "B")
    mel.connect_material_expressions(t, "", e, "Alpha")
    return e


vc = node("VertexColor", -900, 0)
wp = node("WorldPosition", -1300, 300)
blocks = node("Noise", -1100, 250, scale=1.0 / 4000.0, quality=1, levels=2, output_min=0.0, output_max=1.0)  # ~40 m patches
mel.connect_material_expressions(wp, "", blocks, "Position")
tiles = node("Noise", -1100, 450, scale=1.0 / 9000.0, quality=1, levels=1, output_min=0.0, output_max=1.0)
mel.connect_material_expressions(wp, "", tiles, "Position")
grey = node("Constant3Vector", -900, 200, constant=unreal.LinearColor(.20, .19, .17, 1))
red = node("Constant3Vector", -900, 300, constant=unreal.LinearColor(.22, .09, .05, 1))
street = node("Constant3Vector", -900, 400, constant=unreal.LinearColor(.07, .09, .04, 1))
few = node("Power", -800, 450)  # red on about a third of them
mel.connect_material_expressions(tiles, "", few, "Base")
mel.connect_material_expressions(node("Constant", -900, 520, r=2.5), "", few, "Exp")
roofs = lerp(grey, red, few, -700, 250)
city = lerp(street, roofs, blocks, -500, 300)
mix = node("LinearInterpolate", -300, 100)  # (the vertex colour's own output is its rgb; alpha is its "A")
mel.connect_material_expressions(vc, "", mix, "A")
mel.connect_material_expressions(city, "", mix, "B")
cap = node("Multiply", -400, 200)  # (at most 60 % built: some green left)
mel.connect_material_expressions(vc, "A", cap, "A")
mel.connect_material_expressions(node("Constant", -500, 250, r=.6), "", cap, "B")
mel.connect_material_expressions(cap, "", mix, "Alpha")
mel.connect_material_property(mix, "", unreal.MaterialProperty.MP_BASE_COLOR)
mel.connect_material_property(node("Constant", -300, 250, r=.95), "", unreal.MaterialProperty.MP_ROUGHNESS)
m.set_editor_property("used_with_nanite", True)  # (the tiles come in as Nanite: without it the map check warns, a packaged game drops them)
mel.recompile_material(m)
eal.save_loaded_asset(m)

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    if a.get_actor_label().startswith("hz_"):
        eas.destroy_actor(a)
placed = 0
for t in index["tiles"]:
    sm = None
    for p in (f"{GAME}/{t['name']}/StaticMeshes/{t['name']}", f"{GAME}/{t['name']}"):
        a = unreal.load_asset(p)
        if isinstance(a, unreal.StaticMesh):
            sm = a
            break
    if not sm:
        say("no mesh " + t["name"])
        continue
    sm.set_material(0, m)
    eal.save_loaded_asset(sm)
    act = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*t["ue"]))
    act.set_actor_label(t["name"])
    act.set_folder_path("Horizon")
    c = act.static_mesh_component
    c.set_static_mesh(sm)
    c.set_editor_property("affect_distance_field_lighting", False)
    c.set_editor_property("cast_shadow", False)
    # no collision: the import gave each 20 km tile a box round it, which took in Taksim too: the walking player
    # started inside it and was pushed out under the world, the camera's arm shrank to nothing in it
    c.set_collision_profile_name("NoCollision")
    c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    placed += 1
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say(f"level saved: {placed} horizon tiles")
