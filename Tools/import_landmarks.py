# U50.2b: the landmarks into the level (after import_city.py): the Bosphorus Bridge and the Republic Monument built by
# make_landmarks.py, placed by OSM (the bridge from its European end towards the Asian, the monument on its node); and any
# downloaded model in Import/landmarks/downloaded/<name>.(glb|gltf|fbx) listed in PLACES below.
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
        "asphalt": unreal.load_asset("/Game/City/MI3/MI_asphalt") or unreal.load_asset("/Game/City/MI2/MI_asphalt")}

import_files([os.path.join(LM, f) for f in ("bosphorus_bridge.gltf", "republic_monument.gltf")], GAME)


def mesh(name):
    for p in (f"{GAME}/{name}/StaticMeshes/{name}", f"{GAME}/{name}"):
        a = unreal.load_asset(p)
        if isinstance(a, unreal.StaticMesh):
            return a
    return None


for name in ("bosphorus_bridge", "republic_monument"):
    sm = mesh(name)
    for i, slot in enumerate(sm.get_editor_property("static_materials")):
        k = str(slot.get_editor_property("material_slot_name"))
        if MATS.get(k):
            sm.set_material(i, MATS[k])
    eal.save_loaded_asset(sm)

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    if a.get_actor_label() in ("BosphorusBridge", "RepublicMonument"):
        eas.destroy_actor(a)
# the bridge: OSM's carriageway from Ortaköy (29.02861, 41.05095) to Beylerbeyi (29.04005, 41.03996); its model runs +x
eu, asia = ue(29.02861, 41.05095), ue(29.04005, 41.03996)
yaw = math.degrees(math.atan2(asia.y - eu.y, asia.x - eu.x))
scale = math.hypot(asia.x - eu.x, asia.y - eu.y) / 100 / 1560.0  # the model's 1,560 m over OSM's length
br = eas.spawn_actor_from_class(unreal.StaticMeshActor, eu, unreal.Rotator(0, 0, yaw))
br.set_actor_label("BosphorusBridge")
br.static_mesh_component.set_static_mesh(mesh("bosphorus_bridge"))
br.set_actor_scale3d(unreal.Vector(scale, 1, 1))
# the monument on its OSM node in Taksim Square, on the square's paving (ground 79.3 m + .48 m)
mo = eas.spawn_actor_from_class(unreal.StaticMeshActor, ue(28.9851179, 41.036999, 79.3 + .48), unreal.Rotator(0, 0, 0))
mo.set_actor_label("RepublicMonument")
mo.static_mesh_component.set_static_mesh(mesh("republic_monument"))
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("bridge yaw %.1f, length scale %.3f; monument placed; level saved" % (yaw, scale))
