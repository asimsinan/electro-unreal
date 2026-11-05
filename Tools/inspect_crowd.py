# U57: what the MetaHuman Crowd Sample (engine plugin MetaHumanCrowdContent) gives to vary: each assembled character's
# combined mesh (skeleton, LODs, materials and their parameters), the instances, the outfits' materials. Read only.
# Run (the plugin enabled for this run only):
#   UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/inspect_crowd.py -EnablePlugins=MetaHumanCrowdContent,MetaHumanCrowd -unattended
import json
import os

import unreal

ROOT = "/MetaHumanCrowdContent"
eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
out = {"characters": {}, "instances": [], "outfit_materials": {}}


def params(m):
    d = {}
    for kind, f in (("scalar", mel.get_scalar_parameter_names), ("vector", mel.get_vector_parameter_names),
                    ("texture", mel.get_texture_parameter_names)):
        try:
            d[kind] = [str(n) for n in f(m)]
        except Exception as e:  # noqa: BLE001
            d[kind] = "?" + str(e)[:60]
    chain, p = [], m
    while isinstance(p, unreal.MaterialInstance):
        p = p.get_editor_property("parent")
        chain.append(p.get_path_name() if p else None)
    d["parents"] = chain
    if isinstance(m, unreal.MaterialInstance):
        d["vector_values"] = {str(v.parameter_info.name): [round(v.parameter_value.r, 3), round(v.parameter_value.g, 3), round(v.parameter_value.b, 3)]
                              for v in m.get_editor_property("vector_parameter_values")}
    return d


unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous([ROOT], True)
assets = eal.list_assets(ROOT, recursive=True, include_folder=False)
unreal.log_warning("inspect_crowd: %d assets" % len(assets))
for a in assets:
    name = a.split(".")[0]
    if name.endswith("_CombinedSkelMesh"):
        m = unreal.load_asset(name)
        c = {"path": name}
        try:
            c["skeleton"] = m.get_editor_property("skeleton").get_path_name()
        except Exception as e:  # noqa: BLE001
            c["skeleton"] = "?" + str(e)[:60]
        try:
            c["lods"] = m.get_lod_num() if hasattr(m, "get_lod_num") else unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem).get_lod_count(m)
        except Exception as e:  # noqa: BLE001
            c["lods"] = "?" + str(e)[:60]
        b = m.get_bounds()
        c["bounds"] = [round(b.box_extent.x), round(b.box_extent.y), round(b.box_extent.z)]
        c["materials"] = []
        for sm in m.get_editor_property("materials"):
            mi = sm.get_editor_property("material_interface")
            c["materials"].append({"slot": str(sm.get_editor_property("material_slot_name")), "mi": mi.get_path_name() if mi else None,
                                   **(params(mi) if mi else {})})
        out["characters"][name.split("/")[-1]] = c
    elif "/Instances/MHI_" in name and len(out["instances"]) < 3:
        m = unreal.load_asset(name)
        props = [p for p in dir(m) if not p.startswith("_")][:80]
        out["instances"].append({"path": name, "class": m.get_class().get_name(), "props": props})
    elif "/Outfits/" in name and "/Materials/MI_" in name and len(out["outfit_materials"]) < 6:
        m = unreal.load_asset(name)
        out["outfit_materials"][name] = params(m)
p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Saved", "inspect_crowd.json")
json.dump(out, open(p, "w"), indent=1)
unreal.log_warning("inspect_crowd: %d characters -> %s" % (len(out["characters"]), p))
