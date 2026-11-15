# U57.1: the crowd's MetaHumans (the nearest 40 walkers, /Game/MetaHumans/Crowd/<Name>) walked with near white hair
# (yürütücü 2026-11-14: "Karakterlerin saçları hep beyaz"): as the player's (tint_player_hair.py), MetaHuman 5.8 leaves the
# instance's own groom parameters empty, so the assembled groom materials keep their default melanin. Each person's
# groom materials (hair, its cards and helmet, brows, beard, moustache: every material instance under their folder with
# a "hairMelanin") set to their hair colour as import_crowd.py's helmets from afar: Istanbul's mostly near black to
# dark brown (melanin 0.85-1.0), some brown (0.7), the two older men greying.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/tint_crowd_hair.py
import hashlib

import unreal

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
ROOT = "/Game/MetaHumans/Crowd"
TONES = [(1.0, .15), (.95, .2), (.9, .25), (.85, .3), (.7, .35)]  # (melanin, redness)
GREY = {"Walter1": (.45, .05), "Victor1": (.55, .08)}
done = {}
for folder in sorted({p[len(ROOT) + 1:].split("/")[0] for p in eal.list_assets(ROOT, recursive=True, include_folder=False)}):
    mel_v, red_v = GREY.get(folder) or TONES[hashlib.blake2b(folder.encode(), digest_size=2).digest()[0] % len(TONES)]
    n = 0
    for p in eal.list_assets(f"{ROOT}/{folder}", recursive=True, include_folder=False):
        if str(eal.find_asset_data(p).asset_class_path.asset_name) != "MaterialInstanceConstant":
            continue
        mi = unreal.load_asset(p.split(".")[0])
        names = [str(x) for x in mel.get_scalar_parameter_names(mi)]
        if "hairMelanin" not in names:
            continue
        before = mel.get_material_instance_scalar_parameter_value(mi, "hairMelanin")
        mel.set_material_instance_scalar_parameter_value(mi, "hairMelanin", mel_v)
        if "hairRedness" in names:
            mel.set_material_instance_scalar_parameter_value(mi, "hairRedness", red_v)
        mel.update_material_instance(mi)
        eal.save_loaded_asset(mi)
        n += 1
        if n == 1:
            unreal.log_warning("tint_crowd_hair: %s %s melanin %.2f -> %.2f" % (folder, mi.get_name(), before, mel_v))
    done[folder] = n
unreal.log_warning("tint_crowd_hair: %d people, %d materials: %s" % (len(done), sum(done.values()), done))
