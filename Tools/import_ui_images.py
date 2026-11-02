# U51: the HUD's pictures (make_ui_images.py: Import/ui/icon_*.png, mission_passed.png) into /Game/UI/Icons as the
# interface's textures (no mipmaps, no streaming: sharp at their size, there at once). The HUD loads them by name.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_ui_images.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "Import", "ui")
GAME = "/Game/UI/Icons"
at = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary
for f in sorted(os.listdir(SRC)):
    if not (f.startswith("icon_") or f == "mission_passed.png"):
        continue
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.automated, t.save, t.replace_existing = os.path.join(SRC, f), GAME, True, True, True
    t.destination_name = "T_" + os.path.splitext(f)[0]
    at.import_asset_tasks([t])
    tex = unreal.load_asset(f"{GAME}/T_{os.path.splitext(f)[0]}")
    tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_EDITOR_ICON)
    tex.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
    tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
    tex.set_editor_property("never_stream", True)
    eal.save_loaded_asset(tex)
    unreal.log_warning(f"import_ui_images: {tex.get_path_name()}")
