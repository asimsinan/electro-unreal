# U57: the people walking the streets as MetaHumans from the MetaHuman Crowd Sample (Epic's engine plugin
# MetaHumanCrowdContent, enabled in ElectroWorld.uproject; nothing of it copied into the project), instead of Quaternius'
# low-poly people (yürütücü 2026-11-05: "ana karakter dışındaki karakterler poly görünümünde ve çok dandik"; "karakterler
# türk insan yapısına uygun, farklı giysi, tipte, vücut tipinde olmalı"). Onto the level's Crowd (AElectroCrowd):
#   bodies and faces: the sample's assembled MetaHumans in BODIES (average, tall, short, heavyset; men and women), each
#     with its build for the clothes (0 man, 1 heavy man, 2 woman, 3 heavy woman: the clothes' four fits);
#   clothes: autumn's (no shorts): tops, bottoms, shoes, their Chaos cloth for each of the four fits; AElectroCrowd
#     draws them skinned on the body's pose (not simulated) and recolours them;
#   hair: MetaHuman Creator's grooms as cards (their LOD 2 card mesh, the atlas' textures) on the crowd's card
#     material: men's and women's styles as worn in Istanbul, and men's beards and moustaches;
#   the MetaHuman walk; the near people's MetaHuman swap (AElectroCrowd::Dress) off: they all are MetaHumans now.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_crowd.py
import os

import unreal

C = "/MetaHumanCrowdContent"
G = "/MetaHumanCharacter/Optional/Grooms/GroomAssets"
eal = unreal.EditorAssetLibrary
unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous([C, G], True)
# (name, build); BODIES_ONLY=a,b limits them (for choosing the faces)
BODIES = [("AverageMale_Head01", 0), ("AverageMale_Head02", 0), ("TallMale_Head01", 0), ("TallMale_Head02", 0),
          ("ShortMale_Head01", 0), ("ShortMale_Head02", 0), ("HeavysetMale_Head01", 1), ("HeavysetMale_Head02", 1),
          ("AverageFemale_Head01", 2), ("AverageFemale_Head02", 2), ("TallFemale_Head01", 2), ("TallFemale_Head02", 2),
          ("ShortFemale_Head01", 2), ("ShortFemale_Head02", 2), ("HeavysetFemale_Head01", 3), ("HeavysetFemale_Head02", 3)]
if os.environ.get("BODIES_ONLY"):
    keep = set(os.environ["BODIES_ONLY"].split(","))
    BODIES = [b for b in BODIES if b[0] in keep]
FITS = ["m_med_nrw", "m_med_ovw", "f_med_nrw", "f_med_ovw"]
TOPS = ["Hoodie", "Sweater", "TshirtLngSlv", "Customt", "TshirtTkPushCufSlv"]
BOTTOMS = ["Jeans", "Jeans_slm", "Cargopants", "Yogaful"]
SHOES = ["CasualSneakers", "Runningshoes", "Boots", "Loafers", "Oxfords", "Hightop"]
MEN = ["Hair_S_Casual", "Hair_S_Clean", "Hair_S_BrushCut", "Hair_S_SlickBack", "Hair_S_SideSweptFringe", "Hair_S_Messy",
       "Hair_S_RecedeMessy", "Hair_S_HairLoss", "Hair_M_SideSweptFringe"]
WOMEN = ["Hair_L_Straight", "Hair_L_StraightBangs", "Hair_M_BobStraight", "Hair_M_BobBangs", "Hair_M_Layered", "Hair_S_LowPonytail",
         "Hair_S_PulledBack", "Hair_S_Updo", "Hair_S_UpdoBuns", "Hair_S_BobLayered", "Hair_L_MessyClumps"]
FACIAL = ["Beards/Beard_S_Full", "Beards/Beard_S_Uneven", "Beards/Beard_M_MuttonChops", "Beards/Goatee_M_Pointed",
          "Mustaches/Mustache_S_Full", "Mustaches/Mustache_L_Full", "Mustaches/Mustache_S_Uneven"]
WALK = "/MetaHumanCharacter/Optional/Animation/UEFNAnimPreset/Locomotion/AS_MH_Neutral_Walk_Loop_F"


def say(m):
    unreal.log_warning("import_crowd: " + m)


ALL = [str(p) for p in eal.list_assets(C, recursive=True, include_folder=False)]  # (a sub-folder's own listing comes back empty)


def find(folder, start, end):
    for p in (q for q in ALL if q.lower().startswith(folder.lower() + "/")):
        n = str(p).split(".")[0].rsplit("/", 1)[-1]
        if n.lower().startswith(start.lower()) and n.lower().endswith(end.lower()):
            return unreal.load_asset(str(p).split(".")[0])
    return None


bodies, faces, builds = [], [], []
for name, build in BODIES:
    b = find(f"{C}/Characters/Assembled/{name}/Body", "SKM_MHC_", "_BodyMesh")
    f = find(f"{C}/Characters/Assembled/{name}/Face", "SKM_MHC_", "_FaceMesh")
    if b and f:
        bodies.append(b)
        faces.append(f)
        builds.append(build)
    else:
        say(f"{name}: missing body or face")


def clothes(kind, items):
    out = []
    for it in items:
        folder = f"{C}/Outfits/{kind}/OA_{it}"
        for fit in FITS:
            out.append(find(folder, "CA_", "_" + fit))  # its Chaos cloth for this fit
    say(f"{kind}: {sum(m is not None for m in out)} of {len(out)} fits")
    return out


cards, sex, attr, tang = [], [], [], []
for group, names, s in (("Hair", MEN, 0), ("Hair", WOMEN, 1)) + tuple((f.split("/")[0], [f.split("/")[1]], 2) for f in FACIAL):
    for n in names:
        m = unreal.load_asset(f"{G}/{group}/{n}/{n}_CardsMesh_Group0_LOD2")
        if not m:
            say(f"no cards for {n}")
            continue
        cards.append(m)
        sex.append(s)
        attr.append(unreal.load_asset(f"{G}/{group}/{n}/{n}_CardsAtlas_Attribute"))
        tang.append(unreal.load_asset(f"{G}/{group}/{n}/{n}_CardsAtlas_Tangent"))

# U57, our own people (make_crowd_mh.py: /Game/MetaHumans/Crowd/<Name>): each built MetaHuman's body, face, clothes (the
# skeletal meshes fitted to its body) and hair (its grooms' helmet mesh and helmet material: from afar), read off the
# actor itself; near the camera the actors themselves (AElectroCrowd swaps each walker into its own)
OWN = "/Game/MetaHumans/Crowd"
own = []  # (class, body, face, [clothes], [(helmet, material)], man, name)
if not os.environ.get("SAMPLE_PEOPLE"):
    import importlib.util
    spec = importlib.util.spec_from_file_location("mcm_people", os.path.join(os.path.dirname(os.path.abspath(__file__)), "make_crowd_mh.py"))
    src = open(spec.origin).read().split("TOPS_M = ")[0].split("PEOPLE = ")[1]
    PEOPLE = eval(src)  # (just the table: name -> (preset, man, ...))
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).new_level("/Temp/CrowdRead")
    eas0 = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for name, spec_ in PEOPLE.items():
        bp = f"{OWN}/{name}/MH_{name}/BP_MH_{name}"
        if not eal.does_asset_exist(bp):
            say(f"{name}: not built")
            continue
        cls = eal.load_blueprint_class(bp)
        a = eas0.spawn_actor_from_class(cls, unreal.Vector(0, 0, 0))
        body = face = None
        garments, hair = [], []
        for c in a.get_components_by_class(unreal.SkeletalMeshComponent):
            m = c.get_editor_property("skeletal_mesh_asset")
            if c.get_name() == "Body":
                body = m
            elif c.get_name() == "Face":
                face = m
            elif m:
                garments.append(m)
        for c in a.get_components_by_class(unreal.GroomComponent):
            g = c.get_editor_property("groom_asset")
            if not g:
                continue
            base = g.get_path_name().split(".")[0]  # (the helmet's name varies by groom: _Helmet_LOD5, _HelmetLOD5, _LOD5)
            helmet = next((m for m in (unreal.load_asset(base + s) for s in ("_Helmet_LOD5", "_HelmetLOD5", "_LOD5")
                                       if eal.does_asset_exist(base + s)) if m), None)
            mat = next((c.get_material(i) for i in range(c.get_num_materials()) if c.get_material(i) and "Helmet" in c.get_material(i).get_name()), None)
            if helmet:
                hair.append((helmet, mat))
        if body and face:
            own.append((cls, body, face, garments, hair, spec_[1], name))
            say(f"{name}: {len(garments)} garments, {len(hair)} grooms")
        a.destroy_actor()

# the hair from afar: the grooms' helmet materials draw nothing on a plain static mesh (they shade as hair, for the
# groom), so an opaque material of our own in each person's hair colour: Istanbul's mostly near black to brown, the
# older men greying
HAIR_COLOURS = [(.012, .009, .007), (.02, .013, .009), (.03, .019, .012), (.045, .028, .016)]
GREY = {"Walter1": (.07, .065, .06), "Victor1": (.05, .046, .042)}


def helmet_material():
    path = "/Game/MetaHumans/CrowdHair/M_HelmetHair"
    if eal.does_asset_exist(path):
        return unreal.load_asset(path)
    mel = unreal.MaterialEditingLibrary
    m = unreal.AssetToolsHelpers.get_asset_tools().create_asset("M_HelmetHair", "/Game/MetaHumans/CrowdHair", unreal.Material, unreal.MaterialFactoryNew())
    c = mel.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -400, 0)
    c.set_editor_property("parameter_name", "Color")
    mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    for prop, v, y in ((unreal.MaterialProperty.MP_ROUGHNESS, .65, 200), (unreal.MaterialProperty.MP_SPECULAR, .3, 300)):
        k = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -400, y)
        k.set_editor_property("r", v)
        mel.connect_material_property(k, "", prop)
    m.set_editor_property("used_with_skeletal_mesh", True)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


if own:
    import hashlib
    base = helmet_material()
    for o in own:
        name = o[6]
        col = GREY.get(name) or HAIR_COLOURS[hashlib.blake2b(name.encode(), digest_size=2).digest()[0] % len(HAIR_COLOURS)]
        path = f"/Game/MetaHumans/CrowdHair/MI_HelmetHair_{name}"
        mi = unreal.load_asset(path) if eal.does_asset_exist(path) else unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            f"MI_HelmetHair_{name}", "/Game/MetaHumans/CrowdHair", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        mi.set_editor_property("parent", base)
        unreal.MaterialEditingLibrary.set_material_instance_vector_parameter_value(mi, "Color", unreal.LinearColor(*col, 1))
        eal.save_loaded_asset(mi)
        o[4][:] = [(h, mi) for h, _ in o[4]]

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
crowd = next((a for a in eas.get_all_level_actors() if a.get_actor_label() == "Crowd"), None)
if not crowd:
    raise SystemExit("no Crowd actor (import_street.py)")
walk = unreal.load_asset(WALK)
crowd.set_editor_property("bodies", bodies)
crowd.set_editor_property("walk_anims", [walk] * len(bodies))
crowd.set_editor_property("faces", faces)
crowd.set_editor_property("body_build", builds)
crowd.set_editor_property("tops", clothes("Tops", TOPS))
crowd.set_editor_property("bottoms", clothes("Bottoms", BOTTOMS))
crowd.set_editor_property("shoes", clothes("Shoes", SHOES))
crowd.set_editor_property("hair_cards", cards)
crowd.set_editor_property("hair_sex", sex)
crowd.set_editor_property("hair_attribute", attr)
crowd.set_editor_property("hair_tangent", tang)
crowd.set_editor_property("hair_material", unreal.load_asset("/MetaHumanCrowd/Materials/MI_Hair_Cards_Actor"))
crowd.set_editor_property("hair_ref", [bodies[builds.index(0)] if 0 in builds else None, bodies[builds.index(2)] if 2 in builds else None])
crowd.set_editor_property("anim_speed", 150.0)  # (the MetaHuman walk loop's pace at rate 1, as MetaHumanAnimSpeed)
crowd.set_editor_property("meta_humans", [])
crowd.set_editor_property("near_count", 0)
if own:
    crowd.set_editor_property("bodies", [o[1] for o in own])
    crowd.set_editor_property("faces", [o[2] for o in own])
    crowd.set_editor_property("walk_anims", [walk] * len(own))
    crowd.set_editor_property("body_build", [0 if o[5] else 2 for o in own])
    crowd.set_editor_property("person_parts", [m for o in own for m in o[3]])
    crowd.set_editor_property("part_of", [i for i, o in enumerate(own) for _ in o[3]])
    crowd.set_editor_property("person_hair", [h for o in own for h, _ in o[4]])
    crowd.set_editor_property("person_hair_material", [mt for o in own for _, mt in o[4]])
    crowd.set_editor_property("hair_of", [i for i, o in enumerate(own) for _ in o[4]])
    crowd.set_editor_property("meta_humans", [o[0] for o in own])
    crowd.set_editor_property("meta_human_walk", walk)
    crowd.set_editor_property("near_count", int(os.environ.get("NEAR_COUNT", "40")))
    crowd.set_editor_property("near_radius", 4500.0)
    bodies = [o[1] for o in own]
if os.environ.get("CROWD_COUNT"):
    crowd.set_editor_property("count", int(os.environ["CROWD_COUNT"]))
if not os.environ.get("NO_SAVE"):
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: %d bodies (%d our own MetaHumans), %d hair and beard cards" % (len(bodies), len(own), len(cards)))
