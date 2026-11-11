# U81: İstiklal Avenue's details (Tools/make_istiklal.py -> Import/istiklal) into the level, after import_street.py:
# the tram's rails (one mesh), the landmarks (make_istiklal_landmarks.py, on their footprints), the tall lamps (instanced, their lanterns lit at night through the street's master
# material), the stops' signs (their faces keep the glTF's texture), and the tram's path moved onto its rails (the
# "Boats" actor's tram route). Run again after make_istiklal.py: the actors labelled IST_* are replaced.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_istiklal.py
import json
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "Import", "istiklal")
GAME = "/Game/Istiklal"
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary


def say(m):
    unreal.log_warning("import_istiklal: " + m)


P = json.load(open(os.path.join(SRC, "props.json")))
STOPS = [s[4] for s in P["stop"]]
LMS = [lm[3] for lm in P.get("landmark", []) if os.path.exists(os.path.join(SRC, lm[3] + ".gltf"))]  # U81.4 (make_istiklal_landmarks.py)
TRAM = ["tram34"] if os.path.exists(os.path.join(SRC, "tram34.glb")) else []  # U81.6: the executor's battery tram (make_tram34.py)
tasks = []
for n in ["rails", "lamp"] + STOPS + LMS + TRAM:
    t = unreal.AssetImportTask()
    t.filename = os.path.join(SRC, n + (".glb" if n in TRAM else ".gltf"))
    t.destination_path, t.automated, t.save, t.replace_existing = GAME, True, True, True
    tasks.append(t)
at.import_asset_tasks(tasks)
# U81.8: the tram's bell (Import/sound/tram_bell.wav: from Andy Mabbett's "Sydney tram 18 - 2016-02-14-2.ogg",
# Wikimedia Commons, CC BY-SA 4.0; the station's noise before it cut, a high-pass at 300 Hz, faded out), as the city's sounds
_bell = os.path.join(HERE, "Import", "sound", "tram_bell.wav")
if os.path.exists(_bell):
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.automated, t.save, t.replace_existing = _bell, "/Game/Sound", True, True, True
    at.import_asset_tasks([t])


def mesh(name):
    for p in (f"{GAME}/{name}/StaticMeshes/{name}", f"{GAME}/{name}"):
        a = unreal.load_asset(p)
        if isinstance(a, unreal.StaticMesh):
            return a
    return None


MASTER = unreal.load_asset("/Game/Street/M_Street1")  # import_street.py's: colour, metal, roughness, night glow
# slot: colour, metallic, roughness, (emissive, by day, at night)
SLOTS = {"rail_head": ((.62, .62, .6), 1.0, .28, None), "rail_groove": ((.025, .022, .02), 0, .9, None),
         "rail_guard": ((.32, .3, .28), .8, .5, None), "pole_grey": ((.2, .21, .22), .5, .45, None), "pole": ((.2, .21, .22), .5, .45, None),
         "lamp_glow": ((.9, .88, .8), 0, .2, ((1, .82, .55), 0, 30))}
# the landmarks' slots (make_istiklal_landmarks.py's MATS, sRGB 0-255 there): colour, metallic, roughness
for k, (c, metal, rough) in {"plaster_salmon": ((222, 160, 120), 0, .85), "trim_white": ((236, 230, 216), 0, .7), "stone_cream": ((222, 208, 180), 0, .75),
                             "glass_dark": ((18, 24, 30), 0, .08), "frame_dark": ((40, 34, 30), 0, .5), "shutter_green": ((48, 84, 60), 0, .6),
                             "roof_grey": ((92, 92, 96), 0, .8), "iron_black": ((16, 16, 18), .6, .5), "iron_green": ((34, 70, 52), .5, .45),
                             "gilt": ((212, 170, 86), 1.0, .3), "brick_red": ((150, 58, 40), 0, .9), "slate": ((58, 62, 70), 0, .6),
                             "tile_teal": ((44, 128, 124), 0, .4), "wood_door": ((86, 46, 26), 0, .6)}.items():
    SLOTS[k] = (tuple((v / 255) ** 2.2 for v in c), metal, rough, None)
MI = {}
for slot, (rgb, metal, rough, glow) in SLOTS.items():
    path = f"{GAME}/MI/MI_{slot}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    mi = at.create_asset(f"MI_{slot}", GAME + "/MI", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mi.set_editor_property("parent", MASTER)
    mel.set_material_instance_vector_parameter_value(mi, "Color", unreal.LinearColor(*rgb, 1))
    mel.set_material_instance_scalar_parameter_value(mi, "Metallic", metal)
    mel.set_material_instance_scalar_parameter_value(mi, "Roughness", rough)
    if glow:
        mel.set_material_instance_vector_parameter_value(mi, "Emissive", unreal.LinearColor(*glow[0], 1))
        mel.set_material_instance_scalar_parameter_value(mi, "Day", glow[1])
        mel.set_material_instance_scalar_parameter_value(mi, "NightGlow", glow[2])
    eal.save_loaded_asset(mi)
    MI[slot] = mi

SM = {}
for n in ["rails", "lamp"] + STOPS + LMS + TRAM:
    sm = mesh(n)
    for i, slot in enumerate(sm.get_editor_property("static_materials")):
        k = str(slot.get_editor_property("material_slot_name"))
        if k in MI:
            sm.set_material(i, MI[k])
    # U81.9: collision from the model's own faces, not the importer's one hull round the whole of it (the gate and its 50 m
    # railing as one hull covered İstiklal 8 m high: walkers were lifted onto it and stuck, "w tuşu çalışmıyor")
    bs = sm.get_editor_property("body_setup")
    if bs:
        bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    ns = sm.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", n not in TRAM)  # (the tram's glass is see-through: no Nanite)
    sm.set_editor_property("nanite_settings", ns)
    eal.save_loaded_asset(sm)
    SM[n] = sm
say("models: %s" % sorted(SM))

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    if a.get_actor_label().startswith("IST_"):
        eas.destroy_actor(a)
ox, oy = P["origin"]
r = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(ox, oy, 0), unreal.Rotator(0, 0, 0))
r.set_actor_label("IST_Rails")
r.static_mesh_component.set_static_mesh(SM["rails"])
r.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
r.set_folder_path("Istiklal")


def tf(x, y, z, yaw):
    return unreal.Transform(unreal.Vector(x, y, z), unreal.Rotator(0, 0, yaw), unreal.Vector(1, 1, 1))


props = eas.spawn_actor_from_class(unreal.ElectroInstances, unreal.Vector(0, 0, 0))
props.set_actor_label("IST_Props")
props.set_folder_path("Istiklal")
sets = []
s = unreal.ElectroInstanceSet()
s.set_editor_property("mesh", SM["lamp"])
s.set_editor_property("transforms", [tf(*L) for L in P["lamp"]])
sets.append(s)
for x, y, z, yaw, name, _ in P["stop"]:
    s = unreal.ElectroInstanceSet()
    s.set_editor_property("mesh", SM[name])
    s.set_editor_property("transforms", [tf(x, y, z, yaw)])
    sets.append(s)
for x, y, z, name in P.get("landmark", []):
    if name not in SM:
        continue
    lm = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x, y, z), unreal.Rotator(0, 0, 0))
    lm.set_actor_label("IST_" + name)
    lm.static_mesh_component.set_static_mesh(SM[name])
    lm.set_folder_path("Istiklal")
props.set_editor_property("cull_distance", 60000.0)
props.set_editor_property("sets", sets)

# the tram on its rails: the Boats actor's route whose mesh is the tram
moved = 0
for a in eas.get_all_level_actors():
    if a.get_actor_label() == "Boats":
        routes = list(a.get_editor_property("routes"))
        for rt in routes:
            m_ = rt.get_editor_property("mesh")
            if m_ and m_.get_name() in ("tram", "tram34"):
                rt.set_editor_property("points", [unreal.Vector(*p) for p in P["tram"]])
                if TRAM:
                    rt.set_editor_property("mesh", SM["tram34"])
                moved += 1
        a.set_editor_property("routes", routes)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("tram: %s" % (TRAM or "the old box"))
say("level saved: rails, %d lamps, %d stops (%s), landmarks %s, tram routes moved onto the rails: %d"
    % (len(P["lamp"]), len(P["stop"]), ", ".join(s[5] for s in P["stop"]), LMS, moved))
