# U50.2b: the MetaHumans' default garment (white T-shirt and shorts, the same on all) coloured per person until real
# clothes come: each MetaHuman's own garment instances (/Game/MetaHumans/<Name>/MH_<Name>/Clothing/MI_WI_DefaultGarment_*)
# get a top and a bottom from what people in Istanbul wear (the crowd's palette, ElectroStreet.cpp Vary: dark coats
# and jeans, greys, beige, navy, some colour), stepping through the palette in name order so that no two tops are the
# same (a hash gave four of fifteen the same mustard). Repeatable. A new assembly
# (make_metahumans.py, make_mh_variants.py) writes the instances again: run this after it.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/tint_mh_garments.py
import unreal

eal = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
TOPS = [(.02, .02, .025), (.05, .05, .06), (.12, .12, .13), (.3, .3, .3), (.55, .55, .53), (.03, .05, .12), (.06, .1, .25),
        (.35, .27, .17), (.5, .42, .3), (.18, .09, .05), (.28, .03, .03), (.05, .15, .08), (.6, .45, .1), (.7, .7, .68),
        (.15, .2, .3), (.4, .1, .2)]
BOTTOMS = [(.02, .02, .025), (.05, .05, .06), (.12, .12, .13), (.03, .05, .12), (.06, .1, .25), (.08, .12, .2),
           (.35, .27, .17), (.5, .42, .3), (.18, .09, .05), (.3, .3, .3)]


def say(m):
    unreal.log_warning("tint_mh_garments: " + m)


garments = []
for p in eal.list_assets("/Game/MetaHumans", recursive=True, include_folder=False):
    path = p.split(".")[0]
    if "/Clothing/" in path and path.rsplit("/", 1)[-1].startswith("MI_WI_DefaultGarment_"):
        garments.append(path)
names = sorted({g.split("/")[3] for g in garments})  # /Game/MetaHumans/<Name>/...
done = 0
for path in sorted(garments):
    name = path.split("/")[3]
    i = names.index(name)
    top = not path.endswith("_Short")
    c = unreal.LinearColor(*(TOPS[i * 7 % len(TOPS)] if top else BOTTOMS[i * 3 % len(BOTTOMS)]), 1.0)
    mi = unreal.load_asset(path)
    for prm in ("diffuse_color_1", "diffuse_color_2"):
        mel.set_material_instance_vector_parameter_value(mi, prm, c)
    mel.update_material_instance(mi)
    eal.save_loaded_asset(mi)
    say(f"{name} {'top' if top else 'bottom'} {c.r:.2f} {c.g:.2f} {c.b:.2f}")
    done += 1
say(f"{done} garments")
