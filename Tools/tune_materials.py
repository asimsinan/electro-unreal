# Small changes to the surface materials without importing again: Bright and RoughScale of an instance (U50.2).
import unreal

mel = unreal.MaterialEditingLibrary
for name, bright in (("asphalt", 0.3), ("terrain", 0.8)):
    mi = unreal.load_asset(f"/Game/City/MI2/MI_{name}")
    mel.set_material_instance_scalar_parameter_value(mi, "Bright", bright)
    unreal.EditorAssetLibrary.save_loaded_asset(mi)
    unreal.log_warning(f"tune: {name} bright {bright}")
