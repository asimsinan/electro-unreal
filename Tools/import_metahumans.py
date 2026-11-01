# U50.2b: the MetaHumans built by make_metahumans.py (/Game/MetaHumans/<Name>/MH_<Name>/BP_MH_<Name>) onto the crowd:
# AElectroCrowd ("Crowd") puts them on the people nearest the camera, playing the MetaHuman skeleton's walk loop
# (MetaHuman Creator's own, /MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion). Only those in CROWD:
# faces and skin as people in Istanbul have (the presets Lorenzo, Walter, Victor, Orlando, Vivian, Celeste, and Jelena's
# variants with dark hair instead of her pink); MetaHumans built earlier stay out. The player's own (PLAYER, worn by
# AElectroFlyPawn) is not among them: nobody meets their double.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_metahumans.py
import unreal

eal = unreal.EditorAssetLibrary
PLAYER = "Player"
# off: in the default T-shirt and shorts all alike they looked worse than Quaternius' people in suits, hoodies, jeans
# and skirts, who are the crowd (the user, 2026-11-01: no clothes pack); only the player wears a MetaHuman
DRESSED = False
CROWD = {"Lorenzo", "Lorenzo2", "Walter", "Walter2", "Victor", "Victor2", "Orlando", "Orlando2", "Vivian", "Vivian2", "Celeste",
         "Celeste2", "Jelena2", "Jelena3"}
WALK = "/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Walk_Loop_F"


def say(m):
    unreal.log_warning("import_metahumans: " + m)


classes = []
for p in sorted(eal.list_assets("/Game/MetaHumans", recursive=True, include_folder=False)):
    name = p.split(".")[0].rsplit("/", 1)[-1]
    if DRESSED and name.startswith("BP_MH_") and name[6:] in CROWD - {PLAYER}:
        c = eal.load_blueprint_class(p.split(".")[0])
        if c:
            classes.append(c)
say("MetaHumans: %s" % [c.get_name() for c in classes])

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
crowd = next((a for a in eas.get_all_level_actors() if a.get_actor_label() == "Crowd"), None)
if not crowd:
    raise SystemExit("no Crowd actor (import_street.py)")
crowd.set_editor_property("meta_humans", classes)
crowd.set_editor_property("meta_human_walk", unreal.load_asset(WALK))
crowd.set_editor_property("near_count", max(len(classes), 12) if classes else 0)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: %d MetaHumans on the nearest people" % len(classes))
