# U50.2: the Istanbul city into the level (run inside the editor: UnrealEditor ElectroWorld.uproject -run=pythonscript
# -script=Tools/import_city.py). Reads Import/istanbul (written by ../electro-web/src/build_offline_city.py with
# UNREAL_OUT): the photographs (colour, DirectX normal, roughness) become the textures of one master material (photo x
# vertex colour, normal, roughness) and an instance of it per surface; every square's glTF becomes a static mesh placed
# at its centre; the props (trees, lamps, water tanks) go into one instanced actor (AElectroInstances); the sea is a
# plane at sea level. The test block and the flat ground of U50.1 are removed.
import json
from collections import defaultdict
import math
import os

import unreal

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "istanbul")
GAME = "/Game/City"
MV = "3"  # material version: a new set of names when the master changes (the old ones stay referenced until reassigned)
FV = "5"  # the façade master's version (its instances stay in MI<MV> and are moved to it)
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
_missing = [f for f in sorted(os.listdir(tex_dir)) if f.endswith(".jpg") and not eal.does_asset_exist(f"{GAME}/Tex/{f[:-4]}")]
if _missing:  # (all on the first run; later only new surfaces, U83.3's granite)
    import_files([os.path.join(tex_dir, f) for f in _missing], GAME + "/Tex")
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
    m.set_editor_property("used_with_nanite", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


FAC = os.path.join(os.path.dirname(ROOT), "facades")


def world_params():
    """The world's material parameters (MPC_World): Night, 0 by day to 1 at night (AElectroDayNight sets it)."""
    path = "/Game/MPC_World"
    if eal.does_asset_exist(path):
        return unreal.load_asset(path)
    mpc = at.create_asset("MPC_World", "/Game", unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
    p = unreal.CollectionScalarParameter()
    p.set_editor_property("parameter_name", "Night")
    p.set_editor_property("default_value", 0.0)
    mpc.set_editor_property("scalar_parameters", [p])
    eal.save_loaded_asset(mpc)
    return mpc


def facade_master():
    """The façades (U50.2b): parallax by the height map (windows set back in the wall), the building's tint on the wall
    only (mask G), glass glossy by the roughness map; UVScale for the photographed towers. At night about four windows
    in ten are lit (the glass, roughness under .12, by a hash of its 3 x 3.2 m cell), warm, a few cool."""
    m = at.create_asset("M_Facade" + FV, GAME, unreal.Material, unreal.MaterialFactoryNew())
    fa = lambda k: unreal.load_asset(f"{GAME}/Fac/facade_a_{k}")  # noqa: E731  (defaults of the samplers' own type: Metal
    # refuses a colour texture in a masks sampler, and the whole material falls back to the engine's grid)
    tc = mel.create_material_expression(m, unreal.MaterialExpressionTextureCoordinate, -1500, 0)
    sc = mel.create_material_expression(m, unreal.MaterialExpressionScalarParameter, -1500, 150)
    sc.set_editor_property("parameter_name", "UVScale")
    sc.set_editor_property("default_value", 1.0)
    uv = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -1300, 50)
    mel.connect_material_expressions(tc, "", uv, "A")
    mel.connect_material_expressions(sc, "", uv, "B")
    hm = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -1100, 250)
    hm.set_editor_property("parameter_name", "Mask0")
    hm.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    hm.set_editor_property("texture", fa("mask"))
    mel.connect_material_expressions(uv, "", hm, "UVs")
    bo = mel.create_material_expression(m, unreal.MaterialExpressionBumpOffset, -900, 50)
    bo.set_editor_property("height_ratio", 0.06)
    bo.set_editor_property("reference_plane", 1.0)
    mel.connect_material_expressions(uv, "", bo, "Coordinate")
    mel.connect_material_expressions(hm, "R", bo, "Height")

    def tex(name, x, y, default, sampler=None):
        e = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
        e.set_editor_property("parameter_name", name)
        e.set_editor_property("texture", default)
        if sampler:
            e.set_editor_property("sampler_type", sampler)
        mel.connect_material_expressions(bo, "", e, "UVs")
        return e

    col = tex("Color", -600, -300, fa("color"))
    msk = tex("Mask", -600, -50, fa("mask"), unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    nrm = tex("Normal", -600, 200, fa("normal"), unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    rgh = tex("Rough", -600, 450, fa("rough"), unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    vc = mel.create_material_expression(m, unreal.MaterialExpressionVertexColor, -600, -500)
    tinted = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -350, -450)
    mel.connect_material_expressions(col, "RGB", tinted, "A")
    mel.connect_material_expressions(vc, "", tinted, "B")
    lerp = mel.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -150, -350)
    mel.connect_material_expressions(col, "RGB", lerp, "A")
    mel.connect_material_expressions(tinted, "", lerp, "B")
    mel.connect_material_expressions(msk, "G", lerp, "Alpha")
    mel.connect_material_property(lerp, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(nrm, "RGB", unreal.MaterialProperty.MP_NORMAL)
    mel.connect_material_property(rgh, "R", unreal.MaterialProperty.MP_ROUGHNESS)
    wp = mel.create_material_expression(m, unreal.MaterialExpressionWorldPosition, -600, 700)
    night = mel.create_material_expression(m, unreal.MaterialExpressionCollectionParameter, -600, 850)
    night.set_editor_property("collection", world_params())
    night.set_editor_property("parameter_name", "Night")
    cu = mel.create_material_expression(m, unreal.MaterialExpressionCustom, -300, 750)
    cu.set_editor_property("code", "float3 c = floor(WP / float3(300, 300, 320)); float h = frac(sin(dot(c, float3(12.9898, 78.233, 37.719))) * 43758.5453);"
                           " return step(0.6, h) * step(R, 0.12) * Night * lerp(float3(1.0, 0.7, 0.4), float3(0.8, 0.88, 1.0), step(0.93, h)) * 8.0;")
    cu.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    ins = []
    for nm in ("WP", "R", "Night"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", nm)
        ins.append(ci)
    cu.set_editor_property("inputs", ins)
    mel.connect_material_expressions(wp, "", cu, "WP")
    mel.connect_material_expressions(rgh, "R", cu, "R")
    mel.connect_material_expressions(night, "", cu, "Night")
    mel.connect_material_property(cu, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    m.set_editor_property("used_with_nanite", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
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
if REMAT:  # the façade maps
    import_files([os.path.join(FAC, f) for f in sorted(os.listdir(FAC)) if f.endswith(".png")], GAME + "/Fac")
    for f in sorted(os.listdir(FAC)):
        t = unreal.load_asset(f"{GAME}/Fac/{f[:-4]}")
        if t and not f.endswith("_color.png"):
            t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP if f.endswith("_normal.png") else unreal.TextureCompressionSettings.TC_MASKS)
            t.set_editor_property("srgb", False)
            eal.save_loaded_asset(t)
# U79: façade maps added after this version's materials were built (the shops' atlas, shop_x_*): imported on their own
_new = [f for f in sorted(os.listdir(FAC)) if f.endswith(".png") and not eal.does_asset_exist(f"{GAME}/Fac/{f[:-4]}")]
if _new and not REMAT:
    import_files([os.path.join(FAC, f) for f in _new], GAME + "/Fac")
    for f in _new:
        t = unreal.load_asset(f"{GAME}/Fac/{f[:-4]}")
        if t and not f.endswith("_color.png"):
            t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP if f.endswith("_normal.png") else unreal.TextureCompressionSettings.TC_MASKS)
            t.set_editor_property("srgb", False)
        if t:
            t.set_editor_property("max_texture_size", 8192)
            eal.save_loaded_asset(t)
    say("new façade maps: %s" % ", ".join(_new))
MF = unreal.load_asset(GAME + "/M_Facade" + FV) if eal.does_asset_exist(GAME + "/M_Facade" + FV) else facade_master()
MW = water() if REMAT else unreal.load_asset(GAME + "/M_Water" + MV)
say("materials built" if REMAT else "materials kept")

# one instance per surface: (colour, normal, roughness, roughness scale)
TEX = lambda n: unreal.load_asset(f"{GAME}/Tex/{n}")  # noqa: E731
SURF = {  # colour, normal, roughness, roughness scale, brightness (the photographs are lighter than the surfaces seen from afar)
    "asphalt": ("asphalt_color", "asphalt_normal", "asphalt_rough", 1.0, .3), "paving": ("paving_color", "paving_normal", "paving_rough", 1.0, .8),
    "granite": ("granite_color", "granite_normal", "granite_rough", 1.0, 1.0),  # U83.3: İstiklal's (not import_megascans' MI_paving)
    "cobble": ("cobble_color", "cobble_normal", "cobble_rough", 1.0, .85), "grass": ("grass_color", "grass_normal", "grass_rough", 1.0, 1.0),
    "terrain": ("terrain_color", "terrain_normal", "terrain_rough", 1.0, .8), "roof_tile": ("roof_tile_color", "roof_tile_normal", "roof_tile_rough", 1.0, .9),
    "roof_flat": ("roof_flat_color", "roof_flat_normal", "roof_flat_rough", 1.0, .75), "kerb": ("kerb_color", "kerb_normal", "kerb_rough", 1.0, .85),
    "stone": ("plaster_color", "plaster_normal", "plaster_rough", 1.0, 1.05), "lead": (None, None, None, .45, 1.0),
    "far_wall": (None, None, None, .9, .85), "far_roof": (None, None, None, .9, .85), "far_ground": ("grass_color", "grass_normal", "grass_rough", 1.0, .7),
    "marking": (None, None, None, .55, .85), "solid": (None, None, None, .8, 1.0), "prop": (None, None, None, .85, 1.0),
}
FACADES = {"facade_a": 1.0, "facade_b": 1.0, "facade_c": 1.0, "facade_d": 1.0, "facade_e": 1.0, "facade_f": 1.0, "palace": 1.0,
           "shop_a": 1.0, "shop_b": 1.0, "shop_c": 1.0, "shop_d": 1.0, "shop_x": 1.0, "ground_a": 1.0, "ground_b": 1.0, "tower": .25, "office": .3}  # UV scale
MI = {}
for name, uvs in FACADES.items():
    path = f"{GAME}/MI{MV}/MI_{name}"
    if not REMAT and eal.does_asset_exist(path):
        MI[name] = unreal.load_asset(path)
        if MI[name].get_editor_property("parent") != MF:
            MI[name].set_editor_property("parent", MF)
            eal.save_loaded_asset(MI[name])
        continue
    mi = at.create_asset(f"MI_{name}", GAME + "/MI" + MV, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mi.set_editor_property("parent", MF)
    for prm, suffix in (("Color", "color"), ("Normal", "normal"), ("Rough", "rough"), ("Mask", "mask"), ("Mask0", "mask")):
        mel.set_material_instance_texture_parameter_value(mi, prm, unreal.load_asset(f"{GAME}/Fac/{name}_{suffix}"))
    mel.set_material_instance_scalar_parameter_value(mi, "UVScale", uvs)
    eal.save_loaded_asset(mi)
    MI[name] = mi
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
if eal.does_asset_exist(GAME + "/MI3/MI_plaster_kit"):  # the façade kit's painted plaster (make_kit_materials.py, U54.4)
    MI["plaster_kit"] = unreal.load_asset(GAME + "/MI3/MI_plaster_kit")
say("material instances: %d" % len(MI))
if os.environ.get("MATERIALS_ONLY"):  # the materials alone (the level untouched)
    raise SystemExit


# ---- meshes: the squares and the props
def assign(sm):
    mats = sm.get_editor_property("static_materials")
    for i, slot in enumerate(mats):
        key = str(slot.get_editor_property("material_slot_name"))
        if key in MI:
            sm.set_material(i, MI[key])
    # the Nanite fallback (which the collision is made from) at every triangle: the automatic one is coarse, and on the
    # hills the walking camera's ground trace found it metres under the drawn streets
    ns = sm.get_editor_property("nanite_settings")
    if ns.get_editor_property("fallback_target") != unreal.NaniteFallbackTarget.PERCENT_TRIANGLES:
        ns.set_editor_property("fallback_target", unreal.NaniteFallbackTarget.PERCENT_TRIANGLES)
        ns.set_editor_property("fallback_percent_triangles", 1.0)
        sm.set_editor_property("nanite_settings", ns)
    # sweeps (the camera's arm, the walking body) on the triangles too: the simple collision made on import is the
    # square's whole box, which the third-person camera started inside everywhere
    bs = sm.get_editor_property("body_setup")
    if bs and bs.get_editor_property("collision_trace_flag") != unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE:
        bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    eal.save_loaded_asset(sm)


import hashlib  # noqa: E402

DONE_FILE = os.path.join(ROOT, "imported.json")  # the content hash of every file imported so far: unchanged ones are skipped
DONE = json.load(open(DONE_FILE)) if os.path.exists(DONE_FILE) else {}


def digest(gltf):
    h = hashlib.md5(open(gltf, "rb").read())
    h.update(open(gltf[:-5] + ".bin", "rb").read())
    return h.hexdigest()


CHANGED = []  # (folder in the content, name) of the meshes imported in this run


def import_changed(folder, names, dest):
    todo, sums = [], {}
    for n in names:
        f = os.path.join(folder, n + ".gltf")
        sums[n] = digest(f)
        if os.environ.get("REIMPORT") or DONE.get(n) != sums[n] or not eal.does_asset_exist(f"{dest}/{n}/StaticMeshes/{n}"):
            todo.append(f)
            CHANGED.append((dest, n))
    for i in range(0, len(todo), 40):
        import_files(todo[i:i + 40], dest)
        say("imported %d / %d changed (%s)" % (min(i + 40, len(todo)), len(todo), os.path.basename(folder)))
    DONE.update(sums)
    json.dump(DONE, open(DONE_FILE, "w"))


sq_dir = os.path.join(ROOT, "squares")
names = [s["name"] for s in index["squares"]] + ["ter_" + s["name"] for s in index["squares"] if s.get("terrain")]  # buildings, ground
import_changed(sq_dir, names, GAME + "/Squares")
import_changed(os.path.join(ROOT, "far"), [f["name"] for f in index.get("far", [])], GAME + "/Far")
import_files([os.path.join(ROOT, p) for n, p in index["props"].items() if not eal.does_asset_exist(f"{GAME}/Props/{n}/StaticMeshes/{n}")], GAME + "/Props")


def mesh(folder, name):
    for p in (f"{folder}/{name}/StaticMeshes/{name}", f"{folder}/{name}"):
        a = unreal.load_asset(p)
        if isinstance(a, unreal.StaticMesh):
            return a
    return None


if os.environ.get("MESHES_ONLY"):  # the changed squares' meshes alone, in place (U53): the level's actors, the props,
    # the sea and the later scripts' changes untouched (the squares must be the same ones, at the same places)
    for folder, n in CHANGED:
        sm = mesh(folder, n)
        if sm:
            assign(sm)
    say("meshes only: %d changed, the level untouched" % len(CHANGED))
    if not os.environ.get("SYNC_LEVEL"):
        raise SystemExit
    # U55 (SYNC_LEVEL=1, with MESHES_ONLY): the detailed area grown or shrunk without rebuilding the level: the squares,
    # ground and far tiles not yet in it placed (as below), those gone removed; the props (lamps, water tanks, the trees
    # of import_foliage.py and make_trees_ue.py, by the same draw) and the street's clutter of import_street.py (roof,
    # wall and street furniture; the balconies, the kit and the cars are import_balconies.py's and import_vehicles.py's)
    # laid out again from the builder's files, on the meshes the level has now; the lanes and walks the game reads
    # (Content/Data/street.json) rewritten
    import zlib  # noqa: E402

    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(MAP)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    have = {a.get_actor_label(): a for a in eas.get_all_level_actors() if a.get_actor_label().startswith(("sq_", "ter_", "far_"))}
    want = {}
    for s in index["squares"]:
        want[s["name"]] = (GAME + "/Squares", s["ue"], "City")
        if s.get("terrain"):
            want["ter_" + s["name"]] = (GAME + "/Squares", s["ue"], "Ground")
    for f in index.get("far", []):
        want[f["name"]] = (GAME + "/Far", f["ue"], "Far")
    added = removed = 0
    for n, a in have.items():
        if n not in want:
            eas.destroy_actor(a)
            removed += 1
    for n, (folder, at_, group) in want.items():
        if n in have:
            continue
        sm = mesh(folder, n)
        if not sm:
            continue
        act = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*at_))
        act.set_actor_label(n)
        act.static_mesh_component.set_static_mesh(sm)
        act.set_folder_path(group)
        if group != "City":
            act.static_mesh_component.set_editor_property("affect_distance_field_lighting", False)
        added += 1
    say("squares: %d placed, %d removed" % (added, removed))
    actors = {a.get_actor_label(): a for a in eas.get_all_level_actors()}
    props = actors["Props"]
    by = defaultdict(list)
    for sq in index["squares"]:
        for p in sq["props"]:
            n, sc = p["m"], p["s"]
            if n.startswith("tree"):  # import_foliage.py's draw
                h = zlib.crc32(("%.0f,%.0f" % (p["t"][0], p["t"][1])).encode()) % 100
                n = "tree_plane" if h < 60 else "tree_pine" if h < 85 else "tree_cypress"
                sc = p["s"] * (0.8 if n == "tree_plane" else 0.9)
            by[n].append(unreal.Transform(unreal.Vector(*p["t"]), unreal.Rotator(0, 0, p["yaw"]), unreal.Vector(sc, sc, sc)))
    sets = []
    for st in props.get_editor_property("sets"):
        m = st.get_editor_property("mesh")
        key = m.get_name().removesuffix("_full") if m else ""
        ns_ = unreal.ElectroInstanceSet()
        ns_.set_editor_property("mesh", m)
        ns_.set_editor_property("transforms", by.get(key, st.get_editor_property("transforms")))
        sets.append(ns_)
    props.set_editor_property("sets", sets)
    say("props: %s" % {s.get_editor_property("mesh").get_name(): len(s.get_editor_property("transforms")) for s in sets})
    street = json.load(open(os.path.join(ROOT, "street.json")))
    os.makedirs(os.path.join(os.path.dirname(os.path.dirname(ROOT)), "Content", "Data"), exist_ok=True)
    json.dump({"lanes": street["lanes"], "walks": street["walks"]},
              open(os.path.join(os.path.dirname(os.path.dirname(ROOT)), "Content", "Data", "street.json"), "w"), separators=(",", ":"))

    def hh(i, salt):
        return zlib.crc32(f"{salt}:{i}".encode()) & 0xffffffff

    clutter = defaultdict(list)
    for i, (x, y, z, yaw, kind) in enumerate(street["roof"]):  # as import_street.py
        if kind == "dish":
            yaw = 70 + hh(i, "dish") % 16 - 8
        elif kind == "solar":
            yaw = 90 + hh(i, "solar") % 30 - 15
        clutter[kind].append(unreal.Transform(unreal.Vector(x, y, z), unreal.Rotator(0, 0, yaw), unreal.Vector(1, 1, 1)))
    for x, y, z, yaw, kind in street["wall"] + street["furniture"]:
        clutter[kind].append(unreal.Transform(unreal.Vector(x, y, z), unreal.Rotator(0, 0, yaw), unreal.Vector(1, 1, 1)))
    st_actor = actors["Street"]
    sets, done = [], []
    for st in st_actor.get_editor_property("sets"):
        m = st.get_editor_property("mesh")
        name = m.get_name() if m else ""
        if name in clutter and not name.startswith(("balcony_", "win_", "door_", "sign_")):
            ns_ = unreal.ElectroInstanceSet()
            for prop in ("mesh", "custom", "solid", "paint", "paint_slot", "overrides", "cull_distance"):
                ns_.set_editor_property(prop, st.get_editor_property(prop))
            ns_.set_editor_property("transforms", clutter[name])
            st, _ = ns_, done.append(name)
        sets.append(st)
    st_actor.set_editor_property("sets", sets)
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    say("level saved; street clutter laid out again: %s; not in the level: %s" % (
        {n: len(clutter[n]) for n in done}, [n for n in clutter if n not in done and not n.startswith(("balcony_", "win_", "door_", "sign_"))]))
    raise SystemExit
# ---- the level
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(MAP)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    if a.get_actor_label() in ("TestBlock", "Ground", "Water", "City", "Props") or a.get_actor_label().startswith(("sq_", "ter_", "far_")):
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
    for n in [s["name"]] + (["ter_" + s["name"]] if s.get("terrain") else []):
        sm = mesh(GAME + "/Squares", n)
        if not sm:
            continue
        assign(sm)
        act = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*s["ue"]))
        act.set_actor_label(n)
        act.static_mesh_component.set_static_mesh(sm)
        act.set_folder_path("City" if n == s["name"] else "Ground")
        if n != s["name"]:  # the ground: out of Lumen's scene (the sea's reflections found it black: no surface cache)
            act.static_mesh_component.set_editor_property("affect_distance_field_lighting", False)
        placed += 1
for f in index.get("far", []):  # the city's edge
    sm = mesh(GAME + "/Far", f["name"])
    if not sm:
        continue
    assign(sm)
    act = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*f["ue"]))
    act.set_actor_label(f["name"])
    act.static_mesh_component.set_static_mesh(sm)
    act.set_folder_path("Far")
    act.static_mesh_component.set_editor_property("affect_distance_field_lighting", False)  # 1.6 km tiles: as the ground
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
sea.set_actor_scale3d(unreal.Vector(120000, 120000, 1))  # the plane is 1 m: 120 km square
sea.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)  # nothing stands on the sea (the walk's ground traces found it under the city)
# the player starts on foot where the detailed city is busiest: İstiklal Avenue at Taksim, 15 m down from the tram's
# terminus (Import/street/tram.json), looking down the avenue towards Tünel (the walk lands on the nearest sidewalk)
TRAM = os.path.join(os.path.dirname(ROOT), "street", "tram.json")
tram = json.load(open(TRAM)) if os.path.exists(TRAM) else [[295913, 143454, 7936], [292000, 147400, 7900]]
end = tram[-1]
back = next((p for p in reversed(tram) if math.dist(p[:2], end[:2]) > 4000), tram[0])
d = (back[0] - end[0], back[1] - end[1])
dl = math.hypot(*d)
tx, ty = end[0] + d[0] / dl * 1500, end[1] + d[1] / dl * 1500  # cm
for a in eas.get_all_level_actors():
    if isinstance(a, unreal.PlayerStart):
        a.set_actor_location(unreal.Vector(tx, ty, end[2] + 1000), False, False)
        a.set_actor_rotation(unreal.Rotator(0, 0, math.degrees(math.atan2(d[1], d[0]))), False)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved; the start on İstiklal at %.0f, %.0f cm" % (tx, ty))
