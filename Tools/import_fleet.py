# U50.3: ELECTRO's plan into the level (after import_street.py): the plan's data (../electro-web/istanbul/
# istanbul120.json and .geo.json, copied to Content/Data, read by AElectroFleet at start), the web's electric vans in
# the vehicles' colours (../electro-web/kafe/assets/cesium/truck_<colour>.glb, the same models as the web's city play)
# and a material for the route ribbons (its colour per vehicle); then the AElectroFleet actor ("Fleet").
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_fleet.py
import os
import shutil

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(os.path.dirname(HERE), "electro-web")
GAME = "/Game/Fleet"
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
COLOURS = ["2c4ee0", "e8590c", "0e9f6e", "c2255c"]  # cityplay.js's COLORS for the four vehicles


def say(m):
    unreal.log_warning("import_fleet: " + m)


def import_files(files, dest):
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        t.filename, t.destination_path, t.automated, t.save, t.replace_existing = f, dest, True, True, True
        tasks.append(t)
    at.import_asset_tasks(tasks)


DATA = os.path.join(HERE, "Content", "Data")
os.makedirs(DATA, exist_ok=True)
for f in ("istanbul120.json", "istanbul120.geo.json"):
    shutil.copy(os.path.join(WEB, "istanbul", f), os.path.join(DATA, f))

trucks = []
for c in COLOURS:
    dest = f"{GAME}/truck_{c}"
    if not eal.does_directory_exist(dest) or not eal.list_assets(dest):
        import_files([os.path.join(WEB, "kafe", "assets", "cesium", f"truck_{c}.glb")], dest)
    sm = next((unreal.load_asset(p) for p in eal.list_assets(dest, recursive=True) if isinstance(unreal.load_asset(p), unreal.StaticMesh)), None)
    trucks.append(sm)
say("trucks: %s" % [t.get_name() if t else None for t in trucks])

# the route: paint on the street in the vehicle's colour, lit by the sun (an unlit colour is lost under the day's
# exposure), glowing a little at night (MPC_World Night)
path = GAME + "/M_RouteLit"
if not eal.does_asset_exist(path):
    m = at.create_asset("M_RouteLit", GAME, unreal.Material, unreal.MaterialFactoryNew())
    col = mel.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -700, 0)
    col.set_editor_property("parameter_name", "Color")
    col.set_editor_property("default_value", unreal.LinearColor(.2, .3, .9, 1))
    mel.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    rough = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -500, 150)
    rough.set_editor_property("r", .6)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    night = mel.create_material_expression(m, unreal.MaterialExpressionCollectionParameter, -700, 300)
    night.set_editor_property("collection", unreal.load_asset("/Game/MPC_World"))
    night.set_editor_property("parameter_name", "Night")
    k = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -700, 400)
    k.set_editor_property("r", 2.0)
    nk = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -500, 330)
    mel.connect_material_expressions(night, "", nk, "A")
    mel.connect_material_expressions(k, "", nk, "B")
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -300, 200)
    mel.connect_material_expressions(col, "", mul, "A")
    mel.connect_material_expressions(nk, "", mul, "B")
    mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    if a.get_actor_label() == "Fleet":
        eas.destroy_actor(a)
fl = eas.spawn_actor_from_class(unreal.ElectroFleet, unreal.Vector(0, 0, 0))
fl.set_actor_label("Fleet")
fl.set_editor_property("truck_meshes", [t for t in trucks if t])
fl.set_editor_property("route_material", unreal.load_asset(path))
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: the fleet")
