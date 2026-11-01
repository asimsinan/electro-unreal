# U50.2b: the player's MetaHuman fair-haired: its assembled groom materials (hair, its cards and helmet, the brows: every
# material instance under /Game/MetaHumans/Player with a "hairMelanin") set to golden fair (melanin 0.28, redness 0.3). The
# MetaHuman instance's own groom parameters are empty in 5.8 (make_player_mh.py's melanin did nothing). Run after every
# assembly of the player.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/tint_player_hair.py
import unreal

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
VALUES = {"hairMelanin": 0.28, "hairRedness": 0.3}  # (golden: 0.15 came out near white in the sun)
done = []
for p in eal.list_assets("/Game/MetaHumans/Player", recursive=True, include_folder=False):
    if str(eal.find_asset_data(p).asset_class_path.asset_name) != "MaterialInstanceConstant":
        continue
    mi = unreal.load_asset(p.split(".")[0])
    names = [str(n) for n in mel.get_scalar_parameter_names(mi)]
    if "hairMelanin" not in names:
        continue
    for k, v in VALUES.items():
        if k in names:
            mel.set_material_instance_scalar_parameter_value(mi, k, v)
    mel.update_material_instance(mi)
    eal.save_loaded_asset(mi)
    done.append(mi.get_name())
unreal.log_warning("tint_player_hair: %s" % done)
