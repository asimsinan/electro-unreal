# U50.2b: the downloaded pair (prep_shoes.py: Import/shoe_sf/shoes.glb, shoe_l and shoe_r) into /Game/Player/ShoeSF with
# their own textured materials, Nanite on (45,000 triangles each, kept whole). AElectroFlyPawn wears them on the
# MetaHuman's feet, before make_shoe.py's simple pair.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_shoes.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = "/Game/Player/ShoeSF"
eal = unreal.EditorAssetLibrary
t = unreal.AssetImportTask()
t.filename, t.destination_path, t.automated, t.save, t.replace_existing = os.path.join(HERE, "Import", "shoe_sf", "shoes.glb"), GAME, True, True, True
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
for p in eal.list_assets(GAME, recursive=True, include_folder=False):
    a = unreal.load_asset(p.split(".")[0])
    if isinstance(a, unreal.StaticMesh):
        ns = a.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", True)
        a.set_editor_property("nanite_settings", ns)
        eal.save_loaded_asset(a)
        b = a.get_bounding_box()
        unreal.log_warning(f"import_shoes: {a.get_path_name()} {b.min} - {b.max}")
