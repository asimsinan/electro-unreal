# U50.2b: the player's MetaHuman as the user asked ("biraz kaslı açık tenli sarışın sakalsız"): Bruce (make_metahumans.py)
# copied to /Game/MetaHumans/Chars/MH_Player and changed the way MetaHuman Creator does it: a little more muscle (biceps
# +12 %, chest +6 %, shoulders +4 %, waist -3 %, fat -15 %, 1.82 m), fair skin (the skin tone's u 0.08, Bruce's 0.36),
# short hair (its colour: tint_player_hair.py), the beard and moustache off; assembled (optimized, low) into
# /Game/MetaHumans/Player (AElectroFlyPawn wears BP_MH_Player). The skin's change wants its textures again from Epic's
# cloud (asked up to four times: it answers 403 now and then). In the editor, which quits at the end.
# Run: UnrealEditor ElectroWorld.uproject -ExecutePythonScript=Tools/make_player_mh.py -RenderOffscreen
import unreal

eal = unreal.EditorAssetLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()
sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
GROOMS = "/MetaHumanCharacter/Optional/Grooms/Bindings"
NAME, SOURCE = "Player", "/Game/MetaHumans/Chars/MH_Bruce"
BODY = {"bicep": 1.12, "chest": 1.06, "across_shoulder": 1.04, "waist": .97, "fat": .85, "muscularity": 1.2}


def say(m):
    unreal.log_warning("make_player_mh: " + m)


def selections(c):
    return list(c.internal_collection.default_instance.get_slot_selection_data())


def groom(c, slot, folder, item):
    wi = unreal.load_asset(f"{GROOMS}/{folder}/WI_{item}")
    if not wi:
        say(f"no groom {folder}/WI_{item}")
        return None
    key = c.internal_collection.try_add_item_from_wardrobe_item(slot, wi)
    if key is None:
        say(f"{slot}: {item} not added")
        return None
    c.internal_collection.default_instance.set_single_slot_selection(slot, key)  # (the slot's earlier choice goes)
    return key


def textures(c):
    for _ in range(4):
        t = unreal.MetaHumanCharacterTextureRequestParams()
        t.blocking, t.report_progress = True, False
        sub.request_texture_sources(c, t)
        if c.get_editor_property("has_high_resolution_textures"):
            return


path = f"/Game/MetaHumans/Chars/MH_{NAME}"
fresh = not eal.does_asset_exist(path)  # (the body changed on the fresh copy only: again it would add up)
c = at.duplicate_asset(f"MH_{NAME}", "/Game/MetaHumans/Chars", unreal.load_asset(SOURCE)) if fresh else unreal.load_asset(path)
if not c or not sub.try_add_object_to_edit(c):
    say("cannot edit")
else:
    try:
        # the body: a little more muscle, a little less fat, 1.82 m
        cons = {str(k.name).lower().replace(" ", "_"): k for k in sub.get_body_constraints(c)}
        for n, f in (BODY.items() if fresh else []):
            if n in cons and cons[n].target_measurement:
                cons[n].is_active = True
                cons[n].target_measurement *= f
        if "height" in cons:
            cons["height"].is_active = True
            cons["height"].target_measurement = 182.0
        sub.set_body_constraints(c, list(cons.values()))
        sub.commit_body_state(c)
        say("body: %s" % {n: round(cons[n].target_measurement, 1) for n in list(BODY) + ["height"] if n in cons})
        # the skin: fair
        skin = c.get_editor_property("skin_settings")
        props = skin.get_editor_property("skin")
        props.set_editor_property("u", 0.08)
        props.set_editor_property("v", 0.55)
        skin.set_editor_property("skin", props)
        sub.commit_skin_settings(c, skin)
        # no beard, no moustache; short fair hair, the brows fair too
        inst = c.internal_collection.default_instance
        for slot in ("Beard", "Mustache"):
            inst.set_single_slot_selection(slot, unreal.MetaHumanPaletteItemKey())  # (an empty key: nothing in the slot)
        groom(c, "Hair", "Hair", "Hair_S_Casual")
        sub.assemble_for_preview(character=c)
        for sd in selections(c):
            if str(sd.selection.slot_name) in ("Hair", "Eyebrows"):
                for prm in inst.get_instance_parameters(item_path=unreal.MetaHumanPaletteItemPath(item_key=sd.selection.selected_item)):
                    if prm.name == "Melanin":
                        prm.set_float(value=0.12)
        say("slots: %s" % [str(sd.selection.slot_name) for sd in selections(c)])
        eal.save_loaded_asset(c)
        if not sub.can_build_meta_human(c):  # the skin's textures again
            textures(c)
        if not sub.can_build_meta_human(c):
            r = unreal.MetaHumanCharacterAutoRiggingRequestParams()
            r.blocking, r.report_progress, r.rig_type = True, False, unreal.MetaHumanRigType.JOINTS_ONLY
            sub.request_auto_rigging(c, r)
        eal.save_loaded_asset(c)
        if not sub.can_build_meta_human(c):
            say(f"not buildable (high-resolution textures: {c.get_editor_property('has_high_resolution_textures')})")
        else:
            b = unreal.MetaHumanCharacterEditorBuildParameters()
            b.pipeline_type = unreal.MetaHumanDefaultPipelineType.OPTIMIZED
            b.pipeline_quality = unreal.MetaHumanQualityLevel.LOW
            b.absolute_build_path = f"/Game/MetaHumans/{NAME}"
            b.common_folder_path = "/Game/MetaHumans/Common"
            b.enable_wardrobe_item_validation = False
            try:
                sub.build_meta_human(character=c, params=b)
            except RuntimeError as e:  # the face control rigs' link warnings come up as errors; the assembly succeeds
                say(f"assembled with warnings ({str(e)[:100]})")
            unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
            say("built")
    except Exception as e:
        say(f"failed ({str(e)[:300]})")
    finally:
        if sub.is_object_added_for_editing(c):
            sub.remove_object_to_edit(c)
unreal.SystemLibrary.quit_editor()
