# U53.6: the city's trees with scanned leaves. make_trees.py grows our three species' branches and the places of their
# twigs; make_trees_full.py puts one of the Procedural Vegetation Editor's twigs (engine content, the plugin enabled;
# export_pve_twigs.py) at each place, broad-leaved on the plane tree, needled on the stone pine and the cypress, and
# joins each tree into one mesh (Import/foliage/<tree>_full.gltf). Here they become Nanite meshes
# (/Game/Foliage/Trees2/<tree>_full; foliage kept far off by Nanite's voxels) with our bark on the branches and the
# plugin's own materials on the twigs (by slot name), and take the place of the old card trees in the Props actor's
# tree sets (same places, same sizes).
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/make_trees_ue.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOL = os.path.join(HERE, "Import", "foliage")
GAME = "/Game/Foliage/Trees2"
PVE = "/ProceduralVegetationEditor/SampleAssets/StarterContent"
TREES = ("tree_plane", "tree_pine", "tree_cypress")
MATS = {"bark_plane": "/Game/Foliage/MI1/MI_bark_plane", "bark_pine": "/Game/Foliage/MI1/MI_bark_pine",
        "MI_LeafTree_01_Foliage": f"{PVE}/DeciduousTree_01/Materials/MI_LeafTree_01_Foliage",
        "MI_LeafTree_01_Bark": f"{PVE}/DeciduousTree_01/Materials/MI_LeafTree_01_Bark",
        "MI_Conifer_Foliage_01": f"{PVE}/ConiferTree_01/Materials/MI_Conifer_Foliage_01",
        "MI_Conifer_Bark_01": f"{PVE}/ConiferTree_01/Materials/MI_Conifer_Bark_01"}
at = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def say(m):
    unreal.log_warning("make_trees_ue: " + m)


tasks = []
for n in TREES:
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.automated, t.save, t.replace_existing = os.path.join(FOL, n + "_full.gltf"), GAME, True, True, True
    tasks.append(t)
if not os.environ.get("SKIP_IMPORT"):  # (the meshes as they are: only the level's sets)
    at.import_asset_tasks(tasks)

built = {}
for n in TREES:
    sm = next((a for a in (unreal.load_asset(p) for p in (f"{GAME}/{n}_full/StaticMeshes/{n}_full", f"{GAME}/{n}_full")) if isinstance(a, unreal.StaticMesh)), None)
    if not sm:
        raise SystemExit("make_trees_ue: no mesh " + n)
    for i, slot in enumerate(sm.get_editor_property("static_materials")):
        k = str(slot.get_editor_property("material_slot_name"))
        path = MATS.get(k) or next((v for key, v in MATS.items() if k.startswith(key)), None)
        if path:
            sm.set_material(i, unreal.load_asset(path))
        else:
            say(f"{n}: no material for slot {k}")
    ns = sm.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", True)
    ns.set_editor_property("shape_preservation", unreal.NaniteShapePreservation.VOXELIZE)  # foliage far off: Nanite's voxels
    sm.set_editor_property("nanite_settings", ns)
    eal.save_loaded_asset(sm)
    built[n] = sm
    say(f"{n}: {sm.get_num_triangles(0)} triangles, slots {[str(s.get_editor_property('material_slot_name')) for s in sm.get_editor_property('static_materials')]}")

les.load_level("/Game/Maps/Istanbul")
if eal.does_asset_exist("/Game/Test/TreeBuild"):
    eal.delete_asset("/Game/Test/TreeBuild")
props = next(a for a in eas.get_all_level_actors() if a.get_actor_label() == "Props")
sets, swapped = [], 0  # (new sets: the array's elements come out as copies)
for s in props.get_editor_property("sets"):
    m = s.get_editor_property("mesh")
    name = m.get_name().removesuffix("_full") if m else ""
    if name in built:
        ns_ = unreal.ElectroInstanceSet()
        ns_.set_editor_property("mesh", built[name])
        ns_.set_editor_property("transforms", s.get_editor_property("transforms"))
        s, swapped = ns_, swapped + 1
    sets.append(s)
props.set_editor_property("sets", sets)
check = [s.get_editor_property("mesh").get_name() for s in props.get_editor_property("sets")]
les.save_current_level()
say(f"level saved: {swapped} tree sets on the new meshes ({[c for c in check if 'tree' in c]})")
