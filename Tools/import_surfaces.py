# U53.3: the street surfaces of prep_surfaces.py (Import/megascans/surf) imported again over /Game/Megascans/Surf, after
# a change to them (the asphalt's painted lines taken out); the materials (MI_asphalt, MI_paving) already use them
# (import_megascans.py).
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_surfaces.py
import os

import unreal

SURF = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "megascans", "surf")
GAME = "/Game/Megascans/Surf"
eal = unreal.EditorAssetLibrary
tasks = []
for f in sorted(os.listdir(SURF)):
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.automated, t.save, t.replace_existing = os.path.join(SURF, f), GAME, True, True, True
    tasks.append(t)
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
for f in sorted(os.listdir(SURF)):
    name, kind = f[:-4], f[:-4].rsplit("_", 1)[1]
    tx = unreal.load_asset(f"{GAME}/{name}")
    if tx and kind != "color":
        tx.set_editor_property("srgb", False)
        tx.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP if kind == "normal" else unreal.TextureCompressionSettings.TC_MASKS)
        eal.save_loaded_asset(tx)
unreal.log_warning("import_surfaces: %d maps" % len(tasks))
