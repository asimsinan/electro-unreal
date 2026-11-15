# U50.2b: the landmarks into the level (after import_city.py): the Bosphorus Bridge and the Republic Monument built by
# make_landmarks.py, placed by OSM (the bridge from its European end towards the Asian, the monument on its node); the
# Galata Tower, the Maiden's Tower and the four mosques on their OSM footprints (centre, the axis from the footprint's
# rectangle, the ground from the terrain grid; the city builder leaves OSM's own buildings there out).
# Materials: painted steel, the city's asphalt, cables, white paint; dark red marble, bronze (metallic), the base's stone.
import math
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LM = os.path.join(HERE, "Import", "landmarks")
GAME = "/Game/Landmarks"
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))


def ue(lon, lat, z=0.0):
    return unreal.Vector((lon - LON0) * KX * 100, -(lat - LAT0) * KY * 100, z * 100)


def say(m):
    unreal.log_warning("import_landmarks: " + m)


def import_files(files, dest):
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        t.filename, t.destination_path, t.automated, t.save, t.replace_existing = f, dest, True, True, True
        tasks.append(t)
    at.import_asset_tasks(tasks)


def solid_master():
    path = GAME + "/M_Solid"
    if eal.does_asset_exist(path):
        return unreal.load_asset(path)
    m = at.create_asset("M_Solid", GAME, unreal.Material, unreal.MaterialFactoryNew())
    for name, prop, default, y in (("Color", unreal.MaterialProperty.MP_BASE_COLOR, None, -200), ("Metallic", unreal.MaterialProperty.MP_METALLIC, 0.0, 50),
                                   ("Roughness", unreal.MaterialProperty.MP_ROUGHNESS, .5, 200)):
        if default is None:
            e = mel.create_material_expression(m, unreal.MaterialExpressionVectorParameter, -400, y)
            e.set_editor_property("parameter_name", name)
            e.set_editor_property("default_value", unreal.LinearColor(.5, .5, .5, 1))
        else:
            e = mel.create_material_expression(m, unreal.MaterialExpressionScalarParameter, -400, y)
            e.set_editor_property("parameter_name", name)
            e.set_editor_property("default_value", default)
        mel.connect_material_property(e, "", prop)
    m.set_editor_property("used_with_nanite", True)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


MS = solid_master()


def solid(name, rgb, metal, rough):
    path = f"{GAME}/MI/MI_{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    mi = at.create_asset(f"MI_{name}", GAME + "/MI", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mi.set_editor_property("parent", MS)
    mel.set_material_instance_vector_parameter_value(mi, "Color", unreal.LinearColor(*rgb, 1))
    mel.set_material_instance_scalar_parameter_value(mi, "Metallic", metal)
    mel.set_material_instance_scalar_parameter_value(mi, "Roughness", rough)
    eal.save_loaded_asset(mi)
    return mi


MATS = {"steel": solid("steel", (.62, .64, .66), .0, .45), "cable": solid("cable", (.22, .23, .24), .6, .45),
        "marking": solid("marking", (.85, .85, .82), 0, .6), "marble": solid("marble", (.32, .1, .08), 0, .3),
        "bronze": solid("bronze", (.36, .22, .12), 1.0, .38), "base": solid("base", (.62, .58, .52), 0, .7),
        "asphalt": unreal.load_asset("/Game/City/MI3/MI_asphalt") or unreal.load_asset("/Game/City/MI2/MI_asphalt"),
        "stone_galata": solid("stone_galata", (.40, .36, .31), 0, .85), "lead": solid("lead", (.30, .32, .34), .6, .5),
        "gold": solid("gold", (.8, .58, .25), 1.0, .3), "glass": solid("glass", (.02, .025, .03), 0, .08), "rail": solid("rail", (.12, .12, .12), .6, .5),
        "plaster_white": solid("plaster_white", (.8, .78, .74), 0, .8), "stone_base": solid("stone_base", (.42, .39, .35), 0, .9),
        "flag": solid("flag", (.7, .02, .02), 0, .7), "stone_mosque": solid("stone_mosque", (.64, .61, .55), 0, .8),
        "stone_ochre": solid("stone_ochre", (.62, .42, .30), 0, .85), "stone_dark": solid("stone_dark", (.05, .05, .05), 0, .9)}

NEW = ("galata", "kiz_kulesi", "ayasofya", "sultanahmet", "suleymaniye", "yeni_cami")
# the downloaded scans and models (prep_downloaded.py; CREDITS.md) stand in for our own where present
DL = {"galata": "dl_galata", "kiz_kulesi": "dl_kiz"}
# U77: the executor's own Maiden's Tower (Tools/prep_user_kiz.py) before the downloaded one
if os.path.exists(os.path.join(LM, "dl_user_kiz.gltf")):
    DL["kiz_kulesi"] = "dl_user_kiz"
if os.path.exists(os.path.join(LM, "dl_user_galata.gltf")):  # U80: and the executor's Galata Tower
    DL["galata"] = "dl_user_galata"
DL = {k: v for k, v in DL.items() if os.path.exists(os.path.join(LM, v + ".gltf"))}
NEW = NEW + tuple(DL.values())
# U84: the executor's Republic Monument (prep_user_kiz.py) in place of ours, where present
MONUMENT = "dl_user_anit" if os.path.exists(os.path.join(LM, "dl_user_anit.gltf")) else "republic_monument"
if MONUMENT != "republic_monument":
    NEW = NEW + (MONUMENT,)
import_files([os.path.join(LM, f + ".gltf") for f in ("bosphorus_bridge", "republic_monument") + NEW], GAME)


def mesh(name):
    for p in (f"{GAME}/{name}/StaticMeshes/{name}", f"{GAME}/{name}"):
        a = unreal.load_asset(p)
        if isinstance(a, unreal.StaticMesh):
            return a
    return None


for name in ("bosphorus_bridge", "republic_monument") + NEW:
    sm = mesh(name)
    if name in NEW:  # Nanite: the mosques' domes and minarets are thousands of faces, and there are four
        ns = sm.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", True)
        sm.set_editor_property("nanite_settings", ns)
    GALATA = {"Gvde": "stone_galata", "Kubbe": "lead", "Anten": "gold", "Parmaklk": "rail", "material_10": "glass"}  # the model's own names
    for i, slot in enumerate(sm.get_editor_property("static_materials")):
        k = str(slot.get_editor_property("material_slot_name"))
        k = GALATA.get(k, k) if name == "dl_galata" else k
        if MATS.get(k) and not name.startswith("dl_user_"):  # (U77, U80: the executor's models keep their own textured materials)
            sm.set_material(i, MATS[k])
    eal.save_loaded_asset(sm)

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    if a.get_actor_label() in ("BosphorusBridge", "RepublicMonument") or a.get_actor_label().startswith("LM_"):
        eas.destroy_actor(a)
# the bridge: OSM's carriageway from Ortaköy (29.02861, 41.05095) to Beylerbeyi (29.04005, 41.03996) moved 6 m north-
# east, onto the middle of the two approach viaducts (the city builder's ramps); its model runs +x
eu, asia = ue(29.0286663, 41.0509833), ue(29.0401063, 41.0399933)
yaw = math.degrees(math.atan2(asia.y - eu.y, asia.x - eu.x))
scale = math.hypot(asia.x - eu.x, asia.y - eu.y) / 100 / 1560.0  # the model's 1,560 m over OSM's length
br = eas.spawn_actor_from_class(unreal.StaticMeshActor, eu, unreal.Rotator(0, 0, yaw))
br.set_actor_label("BosphorusBridge")
br.static_mesh_component.set_static_mesh(mesh("bosphorus_bridge"))
br.set_actor_scale3d(unreal.Vector(scale, 1, 1))
# the monument on its OSM node in Taksim Square, on the square's paving (ground 79.3 m + .48 m)
mo = eas.spawn_actor_from_class(unreal.StaticMeshActor, ue(28.9851179, 41.036999, 79.3 + .48), unreal.Rotator(0, 0, 0))
mo.set_actor_label("RepublicMonument")
mo.static_mesh_component.set_static_mesh(mesh(MONUMENT))  # (U84: its north soldier to the north: x east, y north as ours)
# (x, y) m east and north of the origin (the OSM footprint's centre), ground m, the axis's angle from east (degrees,
# counter-clockwise), the model's origin moved along the axis (m: the courtyard's half depth behind the hall)
PLACES = {"galata": (2030.4, -2709.3, 50.0, 0.0, 0.0), "kiz_kulesi": (4538.8, -3215.5, 0.0, 0.0, 0.0),
          "dl_galata": (2030.4, -2709.3, 50.0, 0.0, 0.0),
          "dl_kiz": (4537.8, -3214.05, 0.0, 108.6, 0.0),  # turned so its tower stands where OSM has it, the house to its north
          # U77: its quay on OSM's islet (their overlap 0.88 against 0.72 turned by the beacon alone): turned 81 deg
          # clockwise, its tower 3.0 m east and 3.5 m north of OSM's (the model's layout is not OSM's); 1.8 m up: its
          # rocks end at -0.3 m and its quay's wall stands from -1.9 m, its own sea about 2 m under its zero (at 0 the
          # sea covered the rocks and the quay)
          "dl_user_kiz": (4539.1, -3214.5, 1.8, -81.0, 0.0),
          "dl_user_galata": (2030.4, -2709.3, 50.0, 0.0, 0.0),  # U80: on OSM's footprint as the others, its foot 0.6 m in the ground
          "ayasofya": (2513.4, -4610.5, 39.1, -33.0, 0.0), "sultanahmet": (2235.0, -4958.3, 37.4, -43.8, 27.0),
          "suleymaniye": (1159.3, -3753.9, 55.1, -47.8, 26.5), "yeni_cami": (1622.6, -3634.0, 9.4, -34.3, 0.0)}
# U80: the executor's Galata Tower is 68.5 m to its finial, about 6 m over the real one: at 91 % (executor 2026-11-11,
# "evet %91 e küçült"), scaled about its foot
SCALE = {"dl_user_galata": 0.91}
for name, (x, y, z, ang, shift) in PLACES.items():
    if name in DL or (name.startswith("dl_") and name not in DL.values()):
        continue  # our own model where a download stands in, and no download where there is none
    x, y = x + shift * math.cos(math.radians(ang)), y + shift * math.sin(math.radians(ang))
    a = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x * 100, -y * 100, z * 100), unreal.Rotator(0, 0, -ang))
    a.set_actor_label("LM_" + name)
    a.static_mesh_component.set_static_mesh(mesh(name))
    if name in SCALE:
        a.set_actor_scale3d(unreal.Vector(SCALE[name], SCALE[name], SCALE[name]))
    a.set_folder_path("Landmarks")
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("bridge yaw %.1f, length scale %.3f; monument (%s) placed; level saved" % (yaw, scale, MONUMENT))
