# U60: the city's two loops (make_sounds.py: Import/sound/city.wav, the far hum; city_busy.wav, the cars going by) into
# /Game/Sound, looping. The level's CitySound plays the hum; AElectroTraffic sets its loudness and plays city_busy as
# loud as the cars near the camera.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_city_sound.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
at = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary
for name in ("city", "city_busy"):
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.destination_name = os.path.join(HERE, "Import", "sound", name + ".wav"), "/Game/Sound", name
    t.automated, t.save, t.replace_existing = True, True, True
    at.import_asset_tasks([t])
    s = unreal.load_asset(f"/Game/Sound/{name}")
    s.set_editor_property("looping", True)
    eal.save_loaded_asset(s)
    unreal.log_warning(f"import_city_sound: /Game/Sound/{name} {s.get_editor_property('duration'):.1f} s")
