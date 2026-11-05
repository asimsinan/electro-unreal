# U57: Istanbul's people as MetaHumans of our own (yürütücü 2026-11-05: "karakterler türk insan yapısına uygun, farklı
# giysi, tipte, vücut tipinde olmalı"; "bunlar zenci asyalı tipler avrupalı türk tipi yok"). From MetaHuman Creator's
# presets with European and Mediterranean faces, each person a copy with its own skin tone (fair olive to light brown),
# height and build (the body solved to the measures), and clothes and hair from the MetaHuman Crowd Sample's wardrobe
# (Epic's engine plugin MetaHumanCrowdContent; the grooms MetaHuman's own): a top, trousers and shoes fitted to the body at assembly (no skin through
# them), a hairstyle, for some men a beard or a moustache. Textures and the rig come from Epic's MetaHuman cloud (the
# user's account, signed in once in the editor), the assembly at low quality by the optimized pipeline into
# /Game/MetaHumans/Crowd/<Name> (the shared /Game/MetaHumans/Common), as make_metahumans.py. Nothing of it goes into git.
# It runs in the editor (the assembly bakes on the GPU), which quits at the end:
#   CROWD_ONLY=Lorenzo1 UnrealEditor ElectroWorld.uproject /Engine/Maps/Entry -ExecutePythonScript=Tools/make_crowd_mh.py
# (on the empty Entry map: opened on Istanbul the editor drew the city meanwhile and grew past 120 GB until killed)
import hashlib
import os

import unreal

PRESETS = "/MetaHumanCharacter/Optional/Presets"
CHARS = "/Game/MetaHumans/CrowdChars"
OUT = "/Game/MetaHumans/Crowd"
C = "/MetaHumanCrowdContent"
GROOMS = "/MetaHumanCharacter/Optional/Grooms/Bindings"  # (MetaHuman's own grooms: the crowd sample's are for its crowd pipeline only)
eal = unreal.EditorAssetLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()
sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous([C, "/MetaHumanCharacter/Optional"], True)

# name: (preset, man, height cm, fat, muscularity, skin u, skin v); skin: the preset's own tone moved within fair olive
# to light brown (u lighter-darker, v cooler-warmer; Lorenzo's own 0.40, 0.45)
PEOPLE = {
    "Lorenzo1": ("Lorenzo", True, 176, -.5, .3, .38, .47), "Lorenzo2": ("Lorenzo", True, 171, 1.4, -.3, .44, .5),
    "Mateo1": ("Mateo", True, 178, 0.0, .6, .36, .46), "Jorge1": ("Jorge", True, 170, 1.0, -.5, .42, .48),
    "Dominic1": ("Dominic", True, 183, -.3, .8, .33, .46), "Walter1": ("Walter", True, 172, .8, -.8, .3, .45),
    "Victor1": ("Victor", True, 168, 1.6, -.6, .4, .48), "Orlando1": ("Orlando", True, 180, .2, .2, .37, .47),
    "Mikel1": ("Mikel", True, 175, -.8, .4, .34, .46), "Mateo2": ("Mateo", True, 186, .5, 1.0, .41, .49),
    "Jelena1": ("Jelena", False, 163, -.3, -.5, .33, .46), "Jelena2": ("Jelena", False, 158, 1.3, -.8, .4, .48),
    "Celeste1": ("Celeste", False, 166, -.6, -.3, .36, .47), "Celeste2": ("Celeste", False, 161, .9, -.7, .42, .49),
    "Vivian1": ("Vivian", False, 160, 1.1, -1.0, .32, .45), "Ada1": ("Ada", False, 168, -.8, -.2, .35, .46),
    "Ada2": ("Ada", False, 155, .4, -.6, .39, .48), "Vivian2": ("Vivian", False, 164, -.2, -.6, .37, .47),
}
TOPS_M = ["Hoodie", "Sweater", "TshirtLngSlv", "Customt"]
TOPS_F = ["Sweater", "TshirtLngSlv", "Hoodie", "Customt"]
BOTTOMS_M = ["Jeans", "Jeans_slm", "Cargopants"]
BOTTOMS_F = ["Jeans_slm", "Jeans", "Yogaful"]
SHOES_M = ["CasualSneakers", "Runningshoes", "Boots", "Loafers", "Oxfords"]
SHOES_F = ["Boots", "CasualSneakers", "Loafers", "Hightop"]
HAIR_M = ["Hair_S_Casual", "Hair_S_Clean", "Hair_S_BrushCut", "Hair_S_SlickBack", "Hair_S_SideSweptFringe", "Hair_S_Messy",
          "Hair_S_RecedeMessy", "Hair_S_HairLoss"]
HAIR_F = ["Hair_L_Straight", "Hair_L_StraightBangs", "Hair_M_BobStraight", "Hair_M_BobBangs", "Hair_M_Layered", "Hair_S_LowPonytail",
          "Hair_S_PulledBack", "Hair_S_Updo", "Hair_S_UpdoBuns", "Hair_S_BobLayered"]
BEARD = ["Beard_M_Stubble", "Beard_S_Stubble", "Beard_S_Uneven", "Beard_S_Full"]
MUSTACHE = ["Mustache_S_Full", "Mustache_L_Full", "Mustache_M_Stubble"]


def say(m):
    unreal.log_warning("make_crowd_mh: " + m)


def pick(name, what, options):
    return options[int.from_bytes(hashlib.blake2b(f"{name}:{what}".encode(), digest_size=4).digest(), "little") % len(options)]


def wardrobe(path):
    a = unreal.load_asset(path)
    if not a:
        say(f"no wardrobe item {path}")
    return a


def select(c, slot, item, replace=True):
    """item into the character's wardrobe slot: replacing what the preset had there (its own hair, its default
    shirt and shorts), or added beside it (the second and third garments); None: the slot emptied"""
    col = c.get_editor_property("internal_collection")
    inst = col.get_editor_property("default_instance")
    if item is None:
        inst.set_single_slot_selection(slot, unreal.MetaHumanPaletteItemKey())
        return True
    key = col.try_add_item_from_wardrobe_item(slot, item)
    if not key:
        say(f"{c.get_name()}: {slot} would not take {item.get_name()}")
        return False
    if replace:
        inst.set_single_slot_selection(slot, key)
        return True
    s = unreal.MetaHumanPipelineSlotSelection()
    s.set_editor_property("slot_name", slot)
    s.set_editor_property("selected_item", key)
    return inst.try_add_slot_selection(s)


def dress(c, name, man):
    tops, bottoms, shoes = (TOPS_M, BOTTOMS_M, SHOES_M) if man else (TOPS_F, BOTTOMS_F, SHOES_F)
    worn = []
    for i, (kind, items) in enumerate((("Tops", tops), ("Bottoms", bottoms), ("Shoes", shoes))):
        it = pick(name, kind, items)
        w = wardrobe(f"{C}/Outfits/{kind}/OA_{it}/WI_OA_{it}")
        if w and select(c, "Outfits", w, replace=i == 0):
            worn.append(it)
    hair = pick(name, "hair", HAIR_M if man else HAIR_F)
    select(c, "Hair", wardrobe(f"{GROOMS}/Hair/WI_{hair}"))
    beard = mustache = None
    if man and pick(name, "facial", [0, 1, 2, 3]) < 2:
        fh = pick(name, "facial2", BEARD + MUSTACHE)
        beard, mustache = (wardrobe(f"{GROOMS}/Beards/WI_{fh}"), None) if fh.startswith("Beard") else (None, wardrobe(f"{GROOMS}/Mustaches/WI_{fh}"))
    select(c, "Beard", beard)
    select(c, "Mustache", mustache)
    return worn, hair


def textures(c):
    for _ in range(4):  # (the service answers 403 now and then; the next request gets them)
        t = unreal.MetaHumanCharacterTextureRequestParams()
        t.blocking = True
        t.report_progress = False
        sub.request_texture_sources(c, t)
        if c.get_editor_property("has_high_resolution_textures"):
            return


only = {n.strip() for n in os.environ.get("CROWD_ONLY", "").split(",") if n.strip()}
for name, (preset, man, height, fat, muscle, su, sv) in PEOPLE.items():
    if only and name not in only:
        continue
    path = f"{CHARS}/MH_{name}"
    fresh = not eal.does_asset_exist(path)
    c = at.duplicate_asset(f"MH_{name}", CHARS, unreal.load_asset(f"{PRESETS}/{preset}")) if fresh else unreal.load_asset(path)
    if not c or not sub.try_add_object_to_edit(c):
        say(f"{name}: cannot edit")
        continue
    try:
        if fresh:
            # the body to its measures: height, fat, muscularity (the rest follows)
            cons = sub.get_body_constraints(c)
            for k in cons:
                n = str(k.get_editor_property("name"))
                v = {"Height": height, "Fat": fat, "Muscularity": muscle}.get(n)
                if v is not None:
                    k.set_editor_property("target_measurement", float(v))
                    k.set_editor_property("is_active", True)
            sub.set_body_constraints(c, cons)
            sub.commit_body_state(c, sub.get_body_state(c)) if hasattr(sub, "get_body_state") else None
            skin = c.get_editor_property("skin_settings")
            sp = skin.get_editor_property("skin")
            sp.set_editor_property("u", su)
            sp.set_editor_property("v", sv)
            skin.set_editor_property("skin", sp)
            sub.commit_skin_settings(c, skin)
            say(f"{name}: from {preset}, {height} cm, fat {fat}, skin {su} {sv}")
        worn, hair = dress(c, name, man)  # (every run: the wardrobe is ours, replacing the preset's)
        eal.save_loaded_asset(c)
        say(f"{name}: wears {worn}, hair {hair}")
        if not sub.can_build_meta_human(c):
            textures(c)
            if not c.get_editor_property("has_high_resolution_textures"):
                say(f"{name}: the textures did not come; not rigged now")
                continue
        if not sub.can_build_meta_human(c):
            r = unreal.MetaHumanCharacterAutoRiggingRequestParams()
            r.blocking = True
            r.report_progress = False
            r.rig_type = unreal.MetaHumanRigType.JOINTS_ONLY
            sub.request_auto_rigging(c, r)
        eal.save_loaded_asset(c)
        if not sub.can_build_meta_human(c):
            say(f"{name}: not buildable")
            continue
        b = unreal.MetaHumanCharacterEditorBuildParameters()
        b.pipeline_type = unreal.MetaHumanDefaultPipelineType.OPTIMIZED
        b.pipeline_quality = unreal.MetaHumanQualityLevel.LOW
        b.absolute_build_path = f"{OUT}/{name}"
        b.common_folder_path = "/Game/MetaHumans/Common"  # (the one Bruce and the player were built with: its face rig compiled; a new one compiling took the editor past 120 GB and it was killed)
        b.enable_wardrobe_item_validation = False
        try:
            sub.build_meta_human(character=c, params=b)
        except RuntimeError as e:  # the face control rigs' link warnings come up as errors; the assembly itself succeeds
            say(f"{name}: assembled with warnings ({str(e)[:160]})")
        unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
        say(f"{name}: built")
    finally:
        if sub.is_object_added_for_editing(c):
            sub.remove_object_to_edit(c)
for p in eal.list_assets(OUT, recursive=True, include_folder=False):
    a = eal.find_asset_data(p)
    if a.asset_class_path.asset_name in ("Blueprint",):
        say(f"asset {p}")
if not os.environ.get("NO_QUIT"):
    unreal.SystemLibrary.quit_editor()
