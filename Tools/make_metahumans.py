# U50.2b: MetaHumans for the street (the people nearest the camera) and the player, from MetaHuman Creator's presets
# that come with the engine (MetaHumanCharacter/Optional/Presets), headless: each preset copied to
# /Game/MetaHumans/Chars/MH_<Name>, its face rigged (joints only) and its textures downloaded by Epic's MetaHuman cloud
# (the user's Epic account, signed in once in the editor: the commandlet reuses the stored credentials), then
# assembled by the optimized pipeline at low quality into /Game/MetaHumans/<Name> (one shared Common folder).
# A character already rigged and textured is only assembled again.
# The assembly bakes textures on the GPU (texture graphs): it runs in the editor, not in a commandlet, and the editor
# quits at the end.
# Run: MH_NAMES=Ada,Bruce UnrealEditor ElectroWorld.uproject -ExecutePythonScript=Tools/make_metahumans.py
import os

import unreal

PRESETS = "/MetaHumanCharacter/Optional/Presets"
CHARS = "/Game/MetaHumans/Chars"
eal = unreal.EditorAssetLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()
sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)


def say(m):
    unreal.log_warning("make_metahumans: " + m)


def character(name):
    for path in (f"{CHARS}/MH_{name}", f"/Game/MetaHumans/Probe/MH_{name}"):  # (Probe: the one rigged in the editor)
        if eal.does_asset_exist(path):
            return unreal.load_asset(path)
    c = at.duplicate_asset(f"MH_{name}", CHARS, unreal.load_asset(f"{PRESETS}/{name}"))
    eal.save_loaded_asset(c)
    return c


def textures(c):
    # up to four times: the service answers 403 ("Eula Not Accepted") now and then, and the next request gets them (seen
    # in the editor too)
    for _ in range(4):
        t = unreal.MetaHumanCharacterTextureRequestParams()
        t.blocking = True
        t.report_progress = False
        sub.request_texture_sources(c, t)
        if c.get_editor_property("has_high_resolution_textures"):
            return


for name in [n.strip() for n in os.environ.get("MH_NAMES", "Ada").split(",") if n.strip()]:
    c = character(name)
    if not c or not sub.try_add_object_to_edit(c):
        say(f"{name}: cannot edit")
        continue
    try:
        if not sub.can_build_meta_human(c):  # the textures first: a rigged character (in the editor) needs only them
            textures(c)
            if not c.get_editor_property("has_high_resolution_textures"):
                say(f"{name}: the textures did not come (the cloud or the line); not rigged now")
                continue
        if not sub.can_build_meta_human(c):  # textured, not rigged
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
        except RuntimeError as e:  # the face control rigs' link warnings come up as errors; the assembly itself succeeds
            say(f"{name}: assembled with warnings ({str(e)[:120]})")
        unreal.EditorLoadingAndSavingUtils.save_dirty_packages(True, True)
        say(f"{name}: built")
    finally:
        if sub.is_object_added_for_editing(c):
            sub.remove_object_to_edit(c)
for p in eal.list_assets("/Game/MetaHumans", recursive=True, include_folder=False):
    a = eal.find_asset_data(p)
    if a.asset_class_path.asset_name in ("Blueprint", "SkeletalMesh"):
        say(f"asset {p} {a.asset_class_path.asset_name}")
unreal.SystemLibrary.quit_editor()
