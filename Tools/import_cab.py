# U51: the van's cab (make_cab.py: Import/cab/cab.glb, steering.glb; make_cab_screens.py's images) into /Game/Fleet/Cab
# in Unreal's materials: the dashboard's soft black, the trims, the seats' fabric, the headliner, the floor's mat, the
# metal, the vents, the wheel's leather, and the two screens lit (their images as emission, brighter by day for the
# day's exposure; the instrument screen's picture a parameter, "Screen": drawn live by the pawn). AElectroFlyPawn::Cockpit puts them in the driven van.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_cab.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = "/Game/Fleet/Cab"
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
P = unreal.MaterialProperty
MPC = unreal.load_asset("/Game/MPC_World")


def imp(path, dest, name=None):
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.automated, t.save, t.replace_existing = path, dest, True, True, True
    if name:
        t.destination_name = name
    at.import_asset_tasks([t])


for f in ("cab.glb", "steering.glb"):
    imp(os.path.join(HERE, "Import", "cab", f), GAME)
for f in ("cluster", "nav"):
    imp(os.path.join(HERE, "Import", "cab", f + ".png"), GAME, "T_" + f)


def material(name, rgb, rough, metal=0.0, tex=None, glow=0.0, glow_night=0.0):
    path = f"{GAME}/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    m = at.create_asset(name, GAME, unreal.Material, unreal.MaterialFactoryNew())
    if tex:
        # a parameter "Screen": the pawn sets the instrument screen's live picture into it (its render target)
        c = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -800, 0)
        c.set_editor_property("parameter_name", "Screen")
        c.set_editor_property("texture", unreal.load_asset(f"{GAME}/{tex}"))
        k = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -800, -150)
        k.set_editor_property("r", 0.15)
        b = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -500, -100)
        mel.connect_material_expressions(c, "RGB", b, "A")
        mel.connect_material_expressions(k, "", b, "B")
        mel.connect_material_property(b, "", P.MP_BASE_COLOR)
        n = mel.create_material_expression(m, unreal.MaterialExpressionCollectionParameter, -900, 450)
        n.set_editor_property("collection", MPC)
        n.set_editor_property("parameter_name", "Night")
        a = mel.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -600, 450)
        for pin, v in (("A", glow), ("B", glow_night)):
            q = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -800, 500)
            q.set_editor_property("r", v)
            mel.connect_material_expressions(q, "", a, pin)
        mel.connect_material_expressions(n, "", a, "Alpha")
        e = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -300, 300)
        mel.connect_material_expressions(c, "RGB", e, "A")
        mel.connect_material_expressions(a, "", e, "B")
        mel.connect_material_property(e, "", P.MP_EMISSIVE_COLOR)
    else:
        c = mel.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, -600, 0)
        c.set_editor_property("constant", unreal.LinearColor(*rgb, 1))
        mel.connect_material_property(c, "", P.MP_BASE_COLOR)
    for prop, v, y in ((P.MP_ROUGHNESS, rough, 150), (P.MP_METALLIC, metal, 300)):
        k = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -600, y)
        k.set_editor_property("r", v)
        mel.connect_material_property(k, "", prop)
    m.set_editor_property("used_with_nanite", True)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


MATS = {"cab_dash": material("M_CabDash", (.022, .023, .026), .8),
        "cab_trim": material("M_CabTrim", (.09, .095, .10), .55),
        "cab_fabric": material("M_CabFabric", (.035, .038, .045), .95),
        "cab_headliner": material("M_CabHeadliner", (.42, .42, .40), .9),
        "cab_floor": material("M_CabFloor", (.02, .02, .02), .9),
        "cab_metal": material("M_CabMetal", (.7, .72, .75), .25, metal=1.0),
        "cab_vent": material("M_CabVent", (.008, .008, .009), .7),
        "cab_leather": material("M_CabLeather", (.03, .03, .032), .6),
        "cab_cluster": material("M_CabCluster", None, .15, tex="T_cluster", glow=400.0, glow_night=3.0),
        "cab_nav": material("M_CabNav", None, .15, tex="T_nav", glow=400.0, glow_night=3.0)}
for p in eal.list_assets(GAME, recursive=True):
    a = unreal.load_asset(p.split(".")[0])
    if isinstance(a, unreal.StaticMesh):
        for i, slot in enumerate(a.get_editor_property("static_materials")):
            m = MATS.get(str(slot.get_editor_property("material_slot_name")))
            if m:
                a.set_material(i, m)
        eal.save_loaded_asset(a)
        unreal.log_warning(f"import_cab: {a.get_path_name()} {a.get_bounding_box().min} - {a.get_bounding_box().max}")
