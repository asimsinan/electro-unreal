# U50.2: the Istanbul city into the level (run inside the editor: UnrealEditor ElectroWorld.uproject -run=pythonscript
# -script=Tools/import_city.py). Reads Import/istanbul (written by ../electro-web/src/build_offline_city.py with
# UNREAL_OUT): the photographs (colour, DirectX normal, roughness) become the textures of one master material (photo x
# vertex colour, normal, roughness) and an instance of it per surface; every square's glTF becomes a static mesh placed
# at its centre; the props (trees, lamps, water tanks) go into one instanced actor (AElectroInstances); the sea is a
# plane at sea level. The test block and the flat ground of U50.1 are removed.
import json
import math
import os

import unreal

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "istanbul")
GAME = "/Game/City"
MV = "2"  # material version: a new set of names when the master changes (the old ones stay referenced until reassigned)
MAP = "/Game/Maps/Istanbul"
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
index = json.load(open(os.path.join(ROOT, "index.json")))


def say(msg):
    unreal.log_warning("import_city: " + msg)


def import_files(files, dest):
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        t.filename = f
        t.destination_path = dest
        t.automated = True
        t.save = True
        t.replace_existing = True
        tasks.append(t)
    at.import_asset_tasks(tasks)


# ---- textures
tex_dir = os.path.join(ROOT, "tex")
if not eal.does_asset_exist(GAME + "/Tex/asphalt_color"):
    import_files([os.path.join(tex_dir, f) for f in sorted(os.listdir(tex_dir)) if f.endswith(".jpg")], GAME + "/Tex")
for f in sorted(os.listdir(tex_dir)):
    name = f[:-4]
    t = unreal.load_asset(f"{GAME}/Tex/{name}")
    if not t:
        continue
    if name.endswith("_normal"):
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        t.set_editor_property("srgb", False)
    elif name.endswith("_rough"):
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        t.set_editor_property("srgb", False)
    eal.save_loaded_asset(t)
say("textures imported")

WHITE = unreal.load_asset("/Engine/EngineResources/WhiteSquareTexture")
FLAT = unreal.load_asset("/Engine/EngineMaterials/FlatNormal")


# ---- the master material: photo x vertex colour, normal, roughness (x RoughScale)
def master():
    m = at.create_asset("M_City" + MV, GAME, unreal.Material, unreal.MaterialFactoryNew())
    col = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -700, -300)
    col.set_editor_property("parameter_name", "Color")
    col.set_editor_property("texture", WHITE)
    vc = mel.create_material_expression(m, unreal.MaterialExpressionVertexColor, -700, -50)
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -350, -200)
    mel.connect_material_expressions(col, "RGB", mul, "A")
    mel.connect_material_expressions(vc, "", mul, "B")
    br = mel.create_material_expression(m, unreal.MaterialExpressionScalarParameter, -700, -450)
    br.set_editor_property("parameter_name", "Bright")
    br.set_editor_property("default_value", 1.0)
    mul2 = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -200, -250)
    mel.connect_material_expressions(mul, "", mul2, "A")
    mel.connect_material_expressions(br, "", mul2, "B")
    mel.connect_material_property(mul2, "", unreal.MaterialProperty.MP_BASE_COLOR)
    nrm = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -700, 150)
    nrm.set_editor_property("parameter_name", "Normal")
    nrm.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    nrm.set_editor_property("texture", FLAT)
    mel.connect_material_property(nrm, "RGB", unreal.MaterialProperty.MP_NORMAL)
    rough = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -700, 400)
    rough.set_editor_property("parameter_name", "Rough")
    rough.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    rough.set_editor_property("texture", WHITE)
    rs = mel.create_material_expression(m, unreal.MaterialExpressionScalarParameter, -700, 650)
    rs.set_editor_property("parameter_name", "RoughScale")
    rs.set_editor_property("default_value", 1.0)
    rmul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -350, 450)
    mel.connect_material_expressions(rough, "R", rmul, "A")
    mel.connect_material_expressions(rs, "", rmul, "B")
    mel.connect_material_property(rmul, "", unreal.MaterialProperty.MP_ROUGHNESS)
    m.set_editor_property("two_sided", False)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def water():
    m = at.create_asset("M_Water" + MV, GAME, unreal.Material, unreal.MaterialFactoryNew())
    c = mel.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, -500, -100)
    c.set_editor_property("constant", unreal.LinearColor(0.012, 0.035, 0.045, 1))
    mel.connect_material_property(c, "", unreal.MaterialProperty.MP_BASE_COLOR)
    r = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -500, 100)
    r.set_editor_property("r", 0.06)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


REMAT = not eal.does_asset_exist(GAME + "/M_City" + MV)  # this version built before: kept
M = master() if REMAT else unreal.load_asset(GAME + "/M_City" + MV)
MW = water() if REMAT else unreal.load_asset(GAME + "/M_Water" + MV)
say("materials built" if REMAT else "materials kept")

# one instance per surface: (colour, normal, roughness, roughness scale)
TEX = lambda n: unreal.load_asset(f"{GAME}/Tex/{n}")  # noqa: E731
SURF = {  # colour, normal, roughness, roughness scale, brightness (the photographs are lighter than the surfaces seen from afar)
    "asphalt": ("asphalt_color", "asphalt_normal", "asphalt_rough", 1.0, .3), "paving": ("paving_color", "paving_normal", "paving_rough", 1.0, .8),
    "cobble": ("cobble_color", "cobble_normal", "cobble_rough", 1.0, .85), "grass": ("grass_color", "grass_normal", "grass_rough", 1.0, 1.0),
    "terrain": ("terrain_color", "terrain_normal", "terrain_rough", 1.0, .8), "roof_tile": ("roof_tile_color", "roof_tile_normal", "roof_tile_rough", 1.0, .9),
    "roof_flat": ("roof_flat_color", "roof_flat_normal", "roof_flat_rough", 1.0, .75), "kerb": ("kerb_color", "kerb_normal", "kerb_rough", 1.0, .85),
    "facade_a": ("facade_a_color", "plaster_normal", "plaster_rough", 1.0, .9), "facade_b": ("facade_b_color", "plaster_normal", "plaster_rough", 1.0, .9),
    "facade_c": ("facade_c_color", "plaster_normal", "plaster_rough", 1.0, .9), "ground": ("ground_color", "plaster_normal", "plaster_rough", 1.0, .9),
    "shop_a": ("shop_a_color", "plaster_normal", "plaster_rough", .6, .9), "shop_b": ("shop_b_color", "plaster_normal", "plaster_rough", .6, .9),
    "shop_c": ("shop_c_color", "plaster_normal", "plaster_rough", .6, .9),
    "marking": (None, None, None, .55, .85), "solid": (None, None, None, .8, 1.0), "prop": (None, None, None, .85, 1.0),
}
MI = {}
for name, (c, n, r, rs, br) in SURF.items():
    path = f"{GAME}/MI{MV}/MI_{name}"
    if not REMAT and eal.does_asset_exist(path):
        MI[name] = unreal.load_asset(path)
        continue
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    mi = at.create_asset(f"MI_{name}", GAME + "/MI" + MV, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mi.set_editor_property("parent", M)
    if c:
        mel.set_material_instance_texture_parameter_value(mi, "Color", TEX(c))
    if n:
        mel.set_material_instance_texture_parameter_value(mi, "Normal", TEX(n))
    if r:
        mel.set_material_instance_texture_parameter_value(mi, "Rough", TEX(r))
    mel.set_material_instance_scalar_parameter_value(mi, "RoughScale", rs)
    mel.set_material_instance_scalar_parameter_value(mi, "Bright", br)
    eal.save_loaded_asset(mi)
    MI[name] = mi
say("material instances: %d" % len(MI))


# ---- meshes: the squares and the props
def assign(sm):
    mats = sm.get_editor_property("static_materials")
    for i, slot in enumerate(mats):
        key = str(slot.get_editor_property("material_slot_name"))
        if key in MI:
            sm.set_material(i, MI[key])
    eal.save_loaded_asset(sm)


sq_dir = os.path.join(ROOT, "squares")
files = [os.path.join(sq_dir, s["name"] + ".gltf") for s in index["squares"]
         if os.environ.get("REIMPORT") or not eal.does_asset_exist(f"{GAME}/Squares/{s['name']}/StaticMeshes/{s['name']}")]  # done before: kept
for i in range(0, len(files), 40):  # in batches: one import per square
    import_files(files[i:i + 40], GAME + "/Squares")
    say("squares imported: %d / %d" % (min(i + 40, len(files)), len(files)))
import_files([os.path.join(ROOT, p) for n, p in index["props"].items() if not eal.does_asset_exist(f"{GAME}/Props/{n}/StaticMeshes/{n}")], GAME + "/Props")


def mesh(folder, name):
    for p in (f"{folder}/{name}/StaticMeshes/{name}", f"{folder}/{name}"):
        a = unreal.load_asset(p)
        if isinstance(a, unreal.StaticMesh):
            return a
    return None


# ---- the level
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(MAP)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    if a.get_actor_label() in ("TestBlock", "Ground", "Water", "City", "Props") or a.get_actor_label().startswith("sq_"):
        eas.destroy_actor(a)
for a in eas.get_all_level_actors():  # sunny-day exposure (EV100 14.5-15.5; the sun is 75,000 lux)
    if isinstance(a, unreal.PostProcessVolume):
        pps = a.get_editor_property("settings")
        pps.set_editor_property("override_auto_exposure_min_brightness", True)
        pps.set_editor_property("auto_exposure_min_brightness", 14.5)
        pps.set_editor_property("override_auto_exposure_max_brightness", True)
        pps.set_editor_property("auto_exposure_max_brightness", 15.5)
        a.set_editor_property("settings", pps)
placed = 0
for s in index["squares"]:
    sm = mesh(GAME + "/Squares", s["name"])
    if not sm:
        continue
    assign(sm)
    act = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*s["ue"]))
    act.set_actor_label(s["name"])
    act.static_mesh_component.set_static_mesh(sm)
    act.set_folder_path("City")
    placed += 1
say("squares placed: %d" % placed)

sets = {}
for pname in index["props"]:
    sm = mesh(GAME + "/Props", pname)
    if sm:
        assign(sm)
        sets[pname] = (sm, [])
for s in index["squares"]:
    for p in s["props"]:
        if p["m"] in sets:
            sets[p["m"]][1].append(unreal.Transform(unreal.Vector(*p["t"]), unreal.Rotator(0, 0, p["yaw"]), unreal.Vector(p["s"], p["s"], p["s"])))
props = eas.spawn_actor_from_class(unreal.ElectroInstances, unreal.Vector(0, 0, 0))
props.set_actor_label("Props")
arr = []
for pname, (sm, ts) in sets.items():
    st = unreal.ElectroInstanceSet()
    st.set_editor_property("mesh", sm)
    st.set_editor_property("transforms", ts)
    arr.append(st)
props.set_editor_property("sets", arr)  # the actor rebuilds its instanced components (OnConstruction, BeginPlay)
say("props: %s" % {k: len(v[1]) for k, v in sets.items()})

sea = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(300000, 0, 8))  # 8 cm over sea level
sea.set_actor_label("Water")
sea.static_mesh_component.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Plane"))
sea.static_mesh_component.set_material(0, MW)
sea.set_actor_scale3d(unreal.Vector(1200, 1200, 1))  # 1.2 km x 1200 = 120 km square
# the player starts over Taksim (the depot), 60 m up, looking north-east along the Bosphorus
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(index["origin"]["lat"]))
tx, ty = (28.98508 - index["origin"]["lon"]) * KX, (41.03697 - index["origin"]["lat"]) * KY
for a in eas.get_all_level_actors():
    if isinstance(a, unreal.PlayerStart):
        a.set_actor_location(unreal.Vector(tx * 100, -ty * 100, 15000), False, False)
        a.set_actor_rotation(unreal.Rotator(0, 0, -30), False)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved; Taksim at %.0f, %.0f cm" % (tx * 100, -ty * 100))
