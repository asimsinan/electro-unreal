# U53.4, U54.3, U54.4: the balconies, the façade kit's pieces (win_*, door_*) and the shop signs (sign_*) into the level without importing the whole street again (import_street.py would also rebuild
# the traffic, the crowd and the boats, and undo import_megascans.py and import_metahumans.py): make_street.py's three
# balcony models into /Game/Street with their materials on the street's master (M_Street1: slab, its tiled top, the
# steel railing, the parapet's plaster, aluminium; the glass is the street's), and their places from the city builder's
# street.json ("wall" entries named balcony_*) as sets of the "Street" actor, in place of any balconies it had.
# import_street.py knows them too (NAMES, SLOTS), for a full rebuild.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_balconies.py
import json
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ST = os.path.join(HERE, "Import", "street")
GAME = "/Game/Street"
KINDS = ("balcony_bar", "balcony_wall", "balcony_glass", "win_apt", "win_apt_s1", "win_apt_s2", "win_apt_g", "win_aptw", "win_aptw_s1",
         "win_aptw_g", "door_apt", "win_lev", "door_lev") + ("sign_board",)
# slot: colour, metallic, roughness, two-sided (the openings' reveals and the room behind are seen from inside the box)
SLOTS = {"slab": ((.55, .53, .5), 0, .9, False), "slab_top": ((.42, .36, .3), 0, .7, False), "railing": ((.03, .03, .035), .5, .45, False),
         "parapet": ((.66, .62, .55), 0, .92, False), "alu": ((.7, .71, .73), .9, .35, False),
         "reveal": ((.62, .59, .54), 0, .92, True), "interior": ((.02, .018, .016), 0, .9, True), "upvc": ((.82, .82, .8), 0, .35, False),
         "shutter_box": ((.78, .78, .76), 0, .4, False), "shutter": ((.62, .62, .6), .2, .45, False), "shutter_line": ((.35, .35, .34), 0, .6, False),
         "marble": ((.78, .76, .72), 0, .25, False), "glass_win": ((.01, .013, .016), 0, .04, False),
         "stone_trim": ((.66, .6, .5), 0, .85, False), "timber_frame": ((.75, .72, .64), 0, .55, False), "shutter_wood": ((.06, .14, .09), 0, .6, False),
         "sign_frame": ((.08, .08, .085), .6, .5, False)}
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary


def say(m):
    unreal.log_warning("import_balconies: " + m)


tasks = []
for n in KINDS:
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.automated, t.save, t.replace_existing = os.path.join(ST, n + ".gltf"), GAME, True, True, True
    tasks.append(t)
at.import_asset_tasks(tasks)

M1, M2 = unreal.load_asset(GAME + "/M_Street1"), unreal.load_asset(GAME + "/M_Street2S1")
MI = {"glass": unreal.load_asset(GAME + "/MI/MI_glass")}
for slot, (rgb, metal, rough, two) in SLOTS.items():
    path = f"{GAME}/MI/MI_{slot}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    mi = at.create_asset(f"MI_{slot}", GAME + "/MI", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mi.set_editor_property("parent", M2 if two else M1)
    mel.set_material_instance_vector_parameter_value(mi, "Color", unreal.LinearColor(*rgb, 1))
    mel.set_material_instance_scalar_parameter_value(mi, "Metallic", metal)
    mel.set_material_instance_scalar_parameter_value(mi, "Roughness", rough)
    eal.save_loaded_asset(mi)
    MI[slot] = mi

if eal.does_asset_exist(GAME + "/MI/MI_window_glass"):  # the kit's windows: the sky in the glass (make_kit_materials.py)
    MI["glass_win"] = unreal.load_asset(GAME + "/MI/MI_window_glass")
if eal.does_asset_exist(GAME + "/MI/MI_shop_sign"):  # the signs' atlas, lit at night (make_kit_materials.py)
    MI["shop_sign"] = unreal.load_asset(GAME + "/MI/MI_shop_sign")
SM = {}
for n in KINDS:
    sm = next((a for a in (unreal.load_asset(p) for p in (f"{GAME}/{n}/StaticMeshes/{n}", f"{GAME}/{n}")) if isinstance(a, unreal.StaticMesh)), None)
    if not sm:
        raise SystemExit("import_balconies: no mesh " + n)
    for i, slot in enumerate(sm.get_editor_property("static_materials")):
        k = str(slot.get_editor_property("material_slot_name"))
        if MI.get(k):
            sm.set_material(i, MI[k])
    ns = sm.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", True)
    sm.set_editor_property("nanite_settings", ns)
    eal.save_loaded_asset(sm)
    SM[n] = sm

street = json.load(open(os.path.join(HERE, "Import", "istanbul", "street.json")))
ts = {n: [] for n in KINDS}
custom = []  # the signs' atlas cells (make_signs.py), one per sign_board transform
for x, y, z, yaw, kind in street["wall"]:
    if kind.startswith("sign:"):  # "sign:<cell>" or (U82.3, read from photos) "sign:<cell>:<width m>:<height m>"
        f = kind[5:].split(":")
        sc = unreal.Vector(1, float(f[1]) / 3.6, float(f[2]) / .68) if len(f) == 3 else unreal.Vector(1, 1, 1)
        ts["sign_board"].append(unreal.Transform(unreal.Vector(x, y, z), unreal.Rotator(0, 0, yaw), sc))
        custom.append(float(f[0]))
    elif kind in ts:
        ts[kind].append(unreal.Transform(unreal.Vector(x, y, z), unreal.Rotator(0, 0, yaw), unreal.Vector(1, 1, 1)))

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
st = next((a for a in eas.get_all_level_actors() if a.get_actor_label() == "Street"), None)
if not st:
    raise SystemExit("import_balconies: no Street actor (import_street.py)")
sets = [s for s in st.get_editor_property("sets") if not (s.get_editor_property("mesh") and (s.get_editor_property("mesh").get_name() in KINDS
                                                                                              or s.get_editor_property("mesh").get_name().startswith("sign_")))]
for n in KINDS:
    s = unreal.ElectroInstanceSet()
    s.set_editor_property("mesh", SM[n])
    s.set_editor_property("transforms", ts[n])
    if n == "sign_board":
        s.set_editor_property("custom", custom)
        s.set_editor_property("solid", False)
    sets.append(s)
st.set_editor_property("sets", sets)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: " + ", ".join(f"{n} {len(ts[n])}" for n in KINDS))
