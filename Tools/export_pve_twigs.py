# U53.6: the Procedural Vegetation Editor's twigs (engine content: Leaf_Twig_01-05, Conifer_Twig_01-02) written as FBX
# to Import/foliage/pve/ for make_trees_full.py, which places them on our trees in Blender; their materials stay the
# plugin's and are set again by slot name on import (make_trees_ue.py). The plugin must be enabled.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/export_pve_twigs.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "foliage", "pve")
PVE = "/ProceduralVegetationEditor/SampleAssets/StarterContent"
os.makedirs(OUT, exist_ok=True)
names = [f"{PVE}/DeciduousTree_01/Instances/Leaf_Twig_0{i}" for i in range(1, 6)] + [f"{PVE}/ConiferTree_01/Instances/Conifer_Twig_0{i}" for i in (1, 2)]
for n in names:
    sm = unreal.load_asset(n)
    t = unreal.AssetExportTask()
    t.object, t.filename = sm, os.path.join(OUT, sm.get_name() + ".fbx")
    t.automated, t.prompt, t.replace_identical = True, False, True
    t.exporter = unreal.StaticMeshExporterFBX()
    ok = unreal.Exporter.run_asset_export_task(t)
    unreal.log_warning(f"export_pve_twigs: {sm.get_name()} {ok}")
