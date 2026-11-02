# U51: the HUD's sounds (make_ui_sounds.py: Import/ui/sound_*.wav) into /Game/UI/Sounds as S_<name>. The HUD plays
# them by name (the hand-over's chime: S_delivered).
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_ui_sounds.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "Import", "ui")
at = unreal.AssetToolsHelpers.get_asset_tools()
for f in sorted(os.listdir(SRC)):
    if not (f.startswith("sound_") and f.endswith(".wav")):
        continue
    t = unreal.AssetImportTask()
    name = "S_" + os.path.splitext(f)[0][len("sound_"):]
    t.filename, t.destination_path, t.destination_name = os.path.join(SRC, f), "/Game/UI/Sounds", name
    t.automated, t.save, t.replace_existing = True, True, True
    at.import_asset_tasks([t])
    unreal.log_warning(f"import_ui_sounds: /Game/UI/Sounds/{name} {unreal.load_asset('/Game/UI/Sounds/' + name)}")
