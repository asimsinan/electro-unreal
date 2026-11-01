# U50.2b: more people from the MetaHumans already built (make_metahumans.py: rigged, their textures downloaded): each
# copied to /Game/MetaHumans/Chars/MH_<Name><k> and changed the way MetaHuman Creator does it, by the user's
# instruction ("yüzlerde saçlarda vücut tipinde değişiklik"):
#   body   the parametric body's height (women 155-175 cm, men 165-192 cm); chest, waist, hip, fat and muscularity
#          -7 to +10 per cent
#   face   its landmarks scaled about their middle, wider or narrower (0.95-1.06) and longer or shorter (0.96-1.05);
#          when that leaves the character unbuildable its face rig is made again (Epic's cloud, joints only); the
#          downloaded textures stay
#   hair   another groom from MetaHuman Creator's library (by sex: the preset's own, Jelena's pink, goes), its melanin
#          black to dark brown as mostly in Turkey (0.55-0.95); a beard or a moustache
#          on every other man
# then assembled like the others (optimized, low) into /Game/MetaHumans/<Name><k>. Repeatable: the choices come from
# a hash of the name. In the editor (the assembly bakes textures on the GPU), which quits at the end.
# The editor is killed (memory) after two or three assemblies: one variant a run (Name@k) is safest.
# Run: MH_VARIANTS=Mateo@2 UnrealEditor ElectroWorld.uproject -ExecutePythonScript=Tools/make_mh_variants.py -RenderOffscreen
import hashlib
import os

import unreal

eal = unreal.EditorAssetLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()
sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
GROOMS = "/MetaHumanCharacter/Optional/Grooms/Bindings"
WOMEN = {"Ada", "Jelena", "Celeste", "Vivian", "Etta"}
HAIR_W = ["L_Straight", "L_StraightBangs", "M_BobBangs", "M_BobStraight", "M_BobMessy", "M_Layered", "M_SideSweptFringe",
          "S_LowPonytail", "S_Updo", "S_UpdoBuns", "S_Pixie", "L_MessyClumps", "S_BobLayered"]
HAIR_M = ["S_Casual", "S_Clean", "S_SlickBack", "S_BrushCut", "S_BuzzCut", "S_Messy", "S_SideSweptFringe", "S_RecedeMessy",
          "S_HairLoss", "S_CurlyFade", "S_SweptUp", "S_PulledBack"]
BEARD = ["Beard_S_Stubble", "Beard_M_Stubble", "Beard_S_Full", "Beard_L_Full", "Goatee_M_Pointed", "Beard_S_Uneven"]
MOUSTACHE = ["Mustache_S_Full", "Mustache_L_Full", "Mustache_M_Stubble", "Mustache_S_Horseshoe"]


def say(m):
    unreal.log_warning("make_mh_variants: " + m)


def rnd(name, salt, lo=0.0, hi=1.0):
    return lo + (hi - lo) * int(hashlib.md5(f"{name}:{salt}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF


def pick(name, salt, items):
    return items[int(rnd(name, salt) * len(items)) % len(items)]


def source(name):
    for p in (f"/Game/MetaHumans/Chars/MH_{name}", f"/Game/MetaHumans/Probe/MH_{name}"):
        if eal.does_asset_exist(p):
            return unreal.load_asset(p)
    return None


def groom(c, slot, folder, item):
    wi = unreal.load_asset(f"{GROOMS}/{folder}/WI_{item}")
    if not wi:
        say(f"no groom {folder}/WI_{item}")
        return None
    inst = c.internal_collection.default_instance
    for sd in list(inst.get_slot_selection_data()):  # the slot's earlier choice out
        if str(sd.selection.slot_name) == slot and hasattr(inst, "try_remove_slot_selection"):
            inst.try_remove_slot_selection(sd.selection)
    key = c.internal_collection.try_add_item_from_wardrobe_item(slot, wi)
    if key is None or not inst.try_add_slot_selection(unreal.MetaHumanPipelineSlotSelection(slot_name=slot, selected_item=key)):
        say(f"{slot}: {item} not selected")
        return None
    return key


def vary(c, name, woman):
    # body: height and, where present, the girths
    cons = {str(k.name).lower().replace(" ", "_"): k for k in sub.get_body_constraints(c)}
    say(f"{name}: body constraints {sorted(cons)}")
    if "height" in cons:
        cons["height"].is_active = True
        cons["height"].target_measurement = rnd(name, "height", 155, 175) if woman else rnd(name, "height", 165, 192)
    for g in ("chest", "waist", "hip", "fat", "muscularity"):  # (MetaHuman Creator's names, lowered)
        if g in cons:
            cons[g].is_active = True
            cons[g].target_measurement = cons[g].target_measurement * rnd(name, g, .93, 1.1) if cons[g].target_measurement else cons[g].target_measurement
    sub.set_body_constraints(c, list(cons.values()))
    sub.commit_body_state(c)
    # face: wider or narrower, longer or shorter about its middle
    lm = sub.get_face_landmarks(character=c)
    if lm:
        mid = unreal.Vector(sum(v.x for v in lm) / len(lm), sum(v.y for v in lm) / len(lm), sum(v.z for v in lm) / len(lm))
        sx, sz = rnd(name, "facew", .95, 1.06), rnd(name, "faceh", .96, 1.05)
        deltas = [unreal.Vector((v.x - mid.x) * (sx - 1), 0.0, (v.z - mid.z) * (sz - 1)) for v in lm]
        sub.translate_face_landmarks(character=c, landmark_indices=list(range(len(lm))), deltas=deltas)
        sub.commit_face_state(character=c)
    # hair, and a beard or a moustache on every other man
    hair = pick(name, "hair", HAIR_W if woman else HAIR_M)
    keys = {"Hair": groom(c, "Hair", "Hair", f"Hair_{hair}")}
    if not woman and rnd(name, "beard") < .5:
        b = pick(name, "beardkind", BEARD + MOUSTACHE)
        keys["Beard" if b.startswith(("Beard", "Goatee")) else "Mustache"] = groom(c, "Beard" if b.startswith(("Beard", "Goatee")) else "Mustache",
                                                                                   "Beards" if b.startswith(("Beard", "Goatee")) else "Mustaches", b)
    sub.assemble_for_preview(character=c)
    melanin = rnd(name, "melanin", .55, .95)
    for key in keys.values():
        if key is None:
            continue
        for prm in c.internal_collection.default_instance.get_instance_parameters(item_path=unreal.MetaHumanPaletteItemPath(item_key=key)):
            if prm.name == "Melanin":
                prm.set_float(value=melanin)
            elif "dye" in str(prm.name).lower():
                say(f"{name}: hair parameter {prm.name}")
    say(f"{name}: hair {hair}, melanin {melanin:.2f}, {[k for k in keys if keys[k]]}")


jobs = []
for part in os.environ.get("MH_VARIANTS", "Mateo:1").split(","):  # Name:n (variants 2..n+1) or Name@k (variant k)
    if "@" in part:
        src, _, k = part.strip().partition("@")
        jobs.append((src, int(k)))
        continue
    src, _, n = part.strip().partition(":")
    jobs += [(src, k) for k in range(2, 2 + int(n or 1))]
for src, k in jobs:
    name = f"{src}{k}"
    if eal.does_directory_exist(f"/Game/MetaHumans/{name}") and eal.list_assets(f"/Game/MetaHumans/{name}"):
        say(f"{name}: built before, kept")
        continue
    base = source(src)
    if not base:
        say(f"{name}: no source {src}")
        continue
    path = f"/Game/MetaHumans/Chars/MH_{name}"
    fresh = not eal.does_asset_exist(path)  # an earlier, interrupted run's copy is varied already
    c = at.duplicate_asset(f"MH_{name}", "/Game/MetaHumans/Chars", base) if fresh else unreal.load_asset(path)
    if not c or not sub.try_add_object_to_edit(c):
        say(f"{name}: cannot edit")
        continue
    try:
        if fresh:
            vary(c, name, src in WOMEN)
        if not sub.can_build_meta_human(c):  # the face changed: its rig again (the textures are kept)
            r = unreal.MetaHumanCharacterAutoRiggingRequestParams()
            r.blocking = True
            r.report_progress = False
            r.rig_type = unreal.MetaHumanRigType.JOINTS_ONLY
            sub.request_auto_rigging(c, r)
        eal.save_loaded_asset(c)
        if not sub.can_build_meta_human(c):
            say(f"{name}: not buildable (high-resolution textures: {c.get_editor_property('has_high_resolution_textures')})")
            continue
        b = unreal.MetaHumanCharacterEditorBuildParameters()
        b.pipeline_type = unreal.MetaHumanDefaultPipelineType.OPTIMIZED
        b.pipeline_quality = unreal.MetaHumanQualityLevel.LOW
        b.absolute_build_path = f"/Game/MetaHumans/{name}"
        b.common_folder_path = "/Game/MetaHumans/Common"
        b.enable_wardrobe_item_validation = False
        try:
            sub.build_meta_human(character=c, params=b)
        except RuntimeError as e:  # the face control rigs' link warnings come up as errors; the assembly succeeds
            say(f"{name}: assembled with warnings ({str(e)[:100]})")
        unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
        say(f"{name}: built")
    except Exception as e:  # one variant's trouble does not stop the others
        say(f"{name}: failed ({str(e)[:200]})")
    finally:
        if sub.is_object_added_for_editing(c):
            sub.remove_object_to_edit(c)
unreal.SystemLibrary.quit_editor()
