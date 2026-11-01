# U50.3: the DC charger (make_charger.py: Import/charger/charger.glb) into /Game/Fleet/Charger in Unreal's materials (the
# body white car paint, the glass the vans', the screen and the light band glowing, brighter at night), a green paint
# for the charging bays, both set on the Fleet actor (AElectroFleet puts a unit and its bay at each of the plan's
# stations).
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_charger.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = "/Game/Fleet/Charger"
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
P = unreal.MaterialProperty
MPC = unreal.load_asset("/Game/MPC_World")

t = unreal.AssetImportTask()
t.filename, t.destination_path, t.automated, t.save, t.replace_existing = os.path.join(HERE, "Import", "charger", "charger.glb"), GAME, True, True, True
at.import_asset_tasks([t])


def material(name, rgb, rough, metal=0.0, glow=0.0, glow_night=0.0):
    path = f"{GAME}/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    m = at.create_asset(name, GAME, unreal.Material, unreal.MaterialFactoryNew())
    c = mel.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, -600, 0)
    c.set_editor_property("constant", unreal.LinearColor(*rgb, 1))
    mel.connect_material_property(c, "", P.MP_BASE_COLOR)
    for prop, v, y in ((P.MP_ROUGHNESS, rough, 150), (P.MP_METALLIC, metal, 300)):
        k = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -600, y)
        k.set_editor_property("r", v)
        mel.connect_material_property(k, "", prop)
    if glow or glow_night:  # emission in the scene's units: the day's exposure takes thousands to show
        n = mel.create_material_expression(m, unreal.MaterialExpressionCollectionParameter, -800, 450)
        n.set_editor_property("collection", MPC)
        n.set_editor_property("parameter_name", "Night")
        a = mel.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -500, 450)
        for pin, v in (("A", glow), ("B", glow_night)):
            k = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -700, 500)
            k.set_editor_property("r", v)
            mel.connect_material_expressions(k, "", a, pin)
        mel.connect_material_expressions(n, "", a, "Alpha")
        e = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -300, 450)
        mel.connect_material_expressions(c, "", e, "A")
        mel.connect_material_expressions(a, "", e, "B")
        mel.connect_material_property(e, "", P.MP_EMISSIVE_COLOR)
    m.set_editor_property("used_with_nanite", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)  # (the units are instances: without it the default material)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


MATS = {"ch_body": material("M_ChargerBody", (.78, .8, .82), .3),
        "ch_plinth": material("M_ChargerPlinth", (.35, .34, .32), .9),
        "ch_glass": material("M_ChargerGlass", (.006, .008, .01), .03),
        "ch_screen": material("M_ChargerScreen", (.12, .7, .55), .2, glow=600.0, glow_night=8.0),
        "ch_light": material("M_ChargerLight", (.08, .9, .4), .2, glow=1500.0, glow_night=20.0),
        "ch_trim": material("M_ChargerTrim", (.05, .055, .06), .5),
        "ch_cable": material("M_ChargerCable", (.02, .02, .022), .6),
        "ch_bollard": material("M_ChargerBollard", (.8, .5, .02), .45)}
bay = material("M_ChargerBay", (.05, .32, .14), .75)  # the bay's paint on the road
sm = next((unreal.load_asset(p.split(".")[0]) for p in eal.list_assets(GAME, recursive=True) if isinstance(unreal.load_asset(p.split(".")[0]), unreal.StaticMesh)), None)
if not sm:
    raise SystemExit("no charger mesh")
for i, slot in enumerate(sm.get_editor_property("static_materials")):
    m = MATS.get(str(slot.get_editor_property("material_slot_name")))
    if m:
        sm.set_material(i, m)
eal.save_loaded_asset(sm)

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
fleet = next((a for a in eas.get_all_level_actors() if a.get_actor_label() == "Fleet"), None)
if not fleet:
    raise SystemExit("no Fleet actor (import_fleet.py)")
fleet.set_editor_property("charger_mesh", sm)
fleet.set_editor_property("bay_material", bay)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
unreal.log_warning(f"import_charger: {sm.get_path_name()} on the Fleet, {sm.get_bounding_box().min} - {sm.get_bounding_box().max}")
