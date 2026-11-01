# U50.2b: the player's trainers (make_shoe.py: Import/shoe/shoe.glb) into /Game/Player/Shoe, dressed in Unreal's
# materials: the upper dark fabric, the sole white rubber. AElectroFlyPawn wears it on the MetaHuman's feet.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_shoe.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = "/Game/Player/Shoe"
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary

t = unreal.AssetImportTask()
t.filename, t.destination_path, t.automated, t.save, t.replace_existing = os.path.join(HERE, "Import", "shoe", "shoe.glb"), GAME, True, True, True
at.import_asset_tasks([t])


def material(name, rgb, rough):
    path = f"{GAME}/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    m = at.create_asset(name, GAME, unreal.Material, unreal.MaterialFactoryNew())
    c = mel.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, -400, 0)
    c.set_editor_property("constant", unreal.LinearColor(*rgb, 1))
    mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    r = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -400, 200)
    r.set_editor_property("r", rough)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    m.set_editor_property("used_with_nanite", True)  # (else the map check warns)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


MATS = {"shoe_upper": material("M_ShoeUpper", (.025, .025, .03), .85), "shoe_sole": material("M_ShoeSole", (.8, .8, .77), .6)}
sm = next((unreal.load_asset(p) for p in eal.list_assets(GAME, recursive=True) if isinstance(unreal.load_asset(p), unreal.StaticMesh)), None)
if not sm:
    raise SystemExit("no shoe mesh")
for i, slot in enumerate(sm.get_editor_property("static_materials")):
    m = MATS.get(str(slot.get_editor_property("material_slot_name")))
    if m:
        sm.set_material(i, m)
eal.save_loaded_asset(sm)
unreal.log_warning(f"import_shoe: {sm.get_path_name()} {sm.get_bounding_box().min} - {sm.get_bounding_box().max}")
