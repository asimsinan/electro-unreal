# U55.7: the flat Water plane 1.4 m under the waves' mean (make_sea.py's level step alone, without rebuilding the material)
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/lower_water.py
import unreal

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
water = next(a for a in eas.get_all_level_actors() if a.get_actor_label() == "Water")
loc = water.get_actor_location()
water.set_actor_location(unreal.Vector(loc.x, loc.y, 8.0 - 140.0), False, False)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
unreal.log_warning("lower_water: the Water plane from %.0f to %.0f cm" % (loc.z, 8.0 - 140.0))
