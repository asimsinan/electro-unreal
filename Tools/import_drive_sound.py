# U62.4, U62.5: make_sounds.py's new loops into /Game/Sound, looping: the sea (soft, low: the water lapping at the quay)
# and the electric van's two (ev_motor, ev_road: AElectroFlyPawn::DriveSound plays them while driving). The shore's
# SeaSound actors quieter and heard nearer (full within 20 m, gone at 80 m; volume 0.35, was 0.7 within 40 m of 160 m).
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_drive_sound.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
at = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary
for name in ("sea", "ev_motor", "ev_road"):
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.destination_name = os.path.join(HERE, "Import", "sound", name + ".wav"), "/Game/Sound", name
    t.automated, t.save, t.replace_existing = True, True, True
    at.import_asset_tasks([t])
    s = unreal.load_asset(f"/Game/Sound/{name}")
    s.set_editor_property("looping", True)
    eal.save_loaded_asset(s)
    unreal.log_warning(f"import_drive_sound: /Game/Sound/{name} {s.get_editor_property('duration'):.1f} s")
att = unreal.load_asset("/Game/Sound/ATT_Sea")
st = att.get_editor_property("attenuation")
st.set_editor_property("attenuation_shape_extents", unreal.Vector(2000.0, 0, 0))
st.set_editor_property("falloff_distance", 6000.0)
att.set_editor_property("attenuation", st)
eal.save_loaded_asset(att)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
n = 0
for a in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors():
    if a.get_actor_label().startswith("SeaSound"):
        a.get_component_by_class(unreal.AudioComponent).set_editor_property("volume_multiplier", .35)
        n += 1
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
unreal.log_warning(f"import_drive_sound: {n} SeaSound actors at 0.35")
