# U50.2: the trees and the sea (run inside the editor after import_city.py: UnrealEditor ElectroWorld.uproject
# -run=pythonscript -script=Tools/import_foliage.py). Imports Import/foliage (make_foliage_tex.py, make_trees.py): the
# leaf, needle and scale cards masked with the two-sided foliage shading model, the bark photographs; the three trees
# with Nanite. The city's tree places (index.json) are shared by species from a hash of the place: 60 % plane tree,
# 25 % stone pine, 15 % cypress. The sea gets a material of its own: two wave normal maps sliding at two scales over
# world coordinates, glossy, deep blue-green.
import json
import os
import zlib

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOL = os.path.join(HERE, "Import", "foliage")
CITY = json.load(open(os.path.join(HERE, "Import", "istanbul", "index.json")))
GAME = "/Game/Foliage"
V = "1"  # material version
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary


def say(m):
    unreal.log_warning("import_foliage: " + m)


def import_files(files, dest):
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        t.filename, t.destination_path, t.automated, t.save, t.replace_existing = f, dest, True, True, True
        tasks.append(t)
    at.import_asset_tasks(tasks)


# ---- textures
tex = os.path.join(FOL, "tex")
import_files([os.path.join(tex, f) for f in sorted(os.listdir(tex)) if not eal.does_asset_exist(f"{GAME}/Tex/{os.path.splitext(f)[0]}")], GAME + "/Tex")
for f in os.listdir(tex):
    t = unreal.load_asset(f"{GAME}/Tex/{os.path.splitext(f)[0]}")
    if not t:
        continue
    n = os.path.splitext(f)[0]
    if n.endswith("_normal"):
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        t.set_editor_property("srgb", False)
    elif n.endswith("_rough"):
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        t.set_editor_property("srgb", False)
    eal.save_loaded_asset(t)
T = lambda n: unreal.load_asset(f"{GAME}/Tex/{n}")  # noqa: E731
say("textures")


def param_tex(m, name, x, y, tex, sampler=None):
    e = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
    e.set_editor_property("parameter_name", name)
    e.set_editor_property("texture", tex)
    if sampler:
        e.set_editor_property("sampler_type", sampler)
    return e


def new_material(name):
    path = f"{GAME}/{name}"
    if eal.does_asset_exist(path):
        return unreal.load_asset(path), False
    return at.create_asset(name, GAME, unreal.Material, unreal.MaterialFactoryNew()), True


# ---- leaves: masked, two-sided foliage (light through the leaves), colour x vertex colour (the crown's depth)
M_LEAF, fresh = new_material("M_Leaf" + V)
if fresh:
    m = M_LEAF
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    m.set_editor_property("two_sided", True)
    m.set_editor_property("opacity_mask_clip_value", 0.4)
    c = param_tex(m, "Leaf", -800, -200, T("leaf_broad_color"))
    vc = mel.create_material_expression(m, unreal.MaterialExpressionVertexColor, -800, 100)
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -450, -150)
    mel.connect_material_expressions(c, "RGB", mul, "A")
    mel.connect_material_expressions(vc, "", mul, "B")
    mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(c, "A", unreal.MaterialProperty.MP_OPACITY_MASK)
    sss = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -450, 150)  # light through: the leaf's colour, darker
    k = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -650, 250)
    k.set_editor_property("r", 0.45)
    mel.connect_material_expressions(mul, "", sss, "A")
    mel.connect_material_expressions(k, "", sss, "B")
    mel.connect_material_property(sss, "", unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    r = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -450, 350)
    r.set_editor_property("r", 0.65)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    m.set_editor_property("used_with_nanite", True)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)

# ---- bark: photograph, normal, roughness
M_BARK, fresh = new_material("M_Bark" + V)
if fresh:
    m = M_BARK
    c = param_tex(m, "Color", -700, -200, T("bark_plane_color"))
    mel.connect_material_property(c, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    n = param_tex(m, "Normal", -700, 100, T("bark_plane_normal"), unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mel.connect_material_property(n, "RGB", unreal.MaterialProperty.MP_NORMAL)
    r = param_tex(m, "Rough", -700, 400, T("bark_plane_rough"), unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    mel.connect_material_property(r, "R", unreal.MaterialProperty.MP_ROUGHNESS)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    m.set_editor_property("used_with_nanite", True)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)


def instance(name, parent, textures):
    path = f"{GAME}/MI{V}/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    mi = at.create_asset(name, f"{GAME}/MI{V}", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mi.set_editor_property("parent", parent)
    for p, t in textures.items():
        mel.set_material_instance_texture_parameter_value(mi, p, T(t))
    eal.save_loaded_asset(mi)
    return mi


MI = {"leaf_broad": instance("MI_leaf_broad", M_LEAF, {"Leaf": "leaf_broad_color"}),
      "leaf_pine": instance("MI_leaf_pine", M_LEAF, {"Leaf": "leaf_pine_color"}),
      "leaf_cypress": instance("MI_leaf_cypress", M_LEAF, {"Leaf": "leaf_cypress_color"}),
      "bark_plane": instance("MI_bark_plane", M_BARK, {"Color": "bark_plane_color", "Normal": "bark_plane_normal", "Rough": "bark_plane_rough"}),
      "bark_pine": instance("MI_bark_pine", M_BARK, {"Color": "bark_pine_color", "Normal": "bark_pine_normal", "Rough": "bark_pine_rough"})}
say("materials")

# ---- the sea: two wave normal maps sliding over world coordinates at two scales
M_SEA, fresh = new_material("M_Sea" + V + "c")  # c: stronger waves, a lighter body
if fresh:
    m = M_SEA
    base = mel.create_material_expression(m, unreal.MaterialExpressionConstant3Vector, -500, -300)
    base.set_editor_property("constant", unreal.LinearColor(0.012, 0.045, 0.055, 1))
    mel.connect_material_property(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
    wp = mel.create_material_expression(m, unreal.MaterialExpressionWorldPosition, -1500, 0)
    rg = mel.create_material_expression(m, unreal.MaterialExpressionComponentMask, -1300, 0)
    rg.set_editor_property("r", True)
    rg.set_editor_property("g", True)
    mel.connect_material_expressions(wp, "", rg, "")
    outs = []
    for k, (size, sx, sy) in enumerate(((1800.0, .012, .006), (6500.0, -.004, .007))):  # cm per tile, tiles per second
        dv = mel.create_material_expression(m, unreal.MaterialExpressionDivide, -1100, -150 + 300 * k)
        cst = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -1300, -100 + 300 * k)
        cst.set_editor_property("r", size)
        mel.connect_material_expressions(rg, "", dv, "A")
        mel.connect_material_expressions(cst, "", dv, "B")
        pn = mel.create_material_expression(m, unreal.MaterialExpressionPanner, -900, -150 + 300 * k)
        pn.set_editor_property("speed_x", sx)
        pn.set_editor_property("speed_y", sy)
        mel.connect_material_expressions(dv, "", pn, "Coordinate")
        ts = mel.create_material_expression(m, unreal.MaterialExpressionTextureSample, -700, -150 + 300 * k)
        ts.set_editor_property("texture", T("water_normal"))
        ts.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        mel.connect_material_expressions(pn, "", ts, "UVs")
        outs.append(ts)
    add = mel.create_material_expression(m, unreal.MaterialExpressionAdd, -450, 0)  # the two waves' slopes added, steeper
    mel.connect_material_expressions(outs[0], "RGB", add, "A")
    mel.connect_material_expressions(outs[1], "RGB", add, "B")
    xy = mel.create_material_expression(m, unreal.MaterialExpressionComponentMask, -300, 0)
    xy.set_editor_property("r", True)
    xy.set_editor_property("g", True)
    mel.connect_material_expressions(add, "", xy, "")
    st = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -150, 0)
    k = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -300, 150)
    k.set_editor_property("r", 1.6)
    mel.connect_material_expressions(xy, "", st, "A")
    mel.connect_material_expressions(k, "", st, "B")
    one = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -150, 150)
    one.set_editor_property("r", 1.0)
    ap = mel.create_material_expression(m, unreal.MaterialExpressionAppendVector, 0, 50)
    mel.connect_material_expressions(st, "", ap, "A")
    mel.connect_material_expressions(one, "", ap, "B")
    nz = mel.create_material_expression(m, unreal.MaterialExpressionNormalize, 150, 50)
    mel.connect_material_expressions(ap, "", nz, "")
    mel.connect_material_property(nz, "", unreal.MaterialProperty.MP_NORMAL)
    r = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -250, 300)
    r.set_editor_property("r", 0.03)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
say("sea material")

# ---- the trees, Nanite on
import_files([os.path.join(FOL, f + ".gltf") for f in ("tree_plane", "tree_pine", "tree_cypress") if not eal.does_asset_exist(f"{GAME}/Trees/{f}/StaticMeshes/{f}")], GAME + "/Trees")
TREES = {}
for n in ("tree_plane", "tree_pine", "tree_cypress"):
    sm = unreal.load_asset(f"{GAME}/Trees/{n}/StaticMeshes/{n}") or unreal.load_asset(f"{GAME}/Trees/{n}")
    for i, slot in enumerate(sm.get_editor_property("static_materials")):
        key = str(slot.get_editor_property("material_slot_name"))
        if key in MI:
            sm.set_material(i, MI[key])
    ns = sm.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", True)
    sm.set_editor_property("nanite_settings", ns)
    eal.save_loaded_asset(sm)
    TREES[n] = sm
say("trees: %s" % list(TREES))

# ---- the level: the props actor's tree sets replaced, the sea's material
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
props = next(a for a in eas.get_all_level_actors() if a.get_actor_label() == "Props")
sets = [s for s in props.get_editor_property("sets") if "tree" not in s.get_editor_property("mesh").get_name()]
by = {n: [] for n in TREES}
for sq in CITY["squares"]:
    for p in sq["props"]:
        if not p["m"].startswith("tree"):
            continue
        h = zlib.crc32(("%.0f,%.0f" % (p["t"][0], p["t"][1])).encode()) % 100
        n = "tree_plane" if h < 60 else "tree_pine" if h < 85 else "tree_cypress"
        s = p["s"] * (0.8 if n == "tree_plane" else 0.9)
        by[n].append(unreal.Transform(unreal.Vector(*p["t"]), unreal.Rotator(0, 0, p["yaw"]), unreal.Vector(s, s, s)))
for n, ts in by.items():
    st = unreal.ElectroInstanceSet()
    st.set_editor_property("mesh", TREES[n])
    st.set_editor_property("transforms", ts)
    sets.append(st)
props.set_editor_property("sets", sets)
for a in eas.get_all_level_actors():
    if a.get_actor_label() == "Water":  # 1.2 m over sea level: the terrain along the shore is a little high (a coarse grid)
        a.static_mesh_component.set_material(0, M_SEA)
        loc = a.get_actor_location()
        a.set_actor_location(unreal.Vector(loc.x, loc.y, 120), False, False)  # over the coarse grid's shore bumps
        a.set_actor_scale3d(unreal.Vector(120000, 120000, 1))  # the plane is 1 m: 120 km
        smc = a.static_mesh_component  # one 120 km plane: no distance field (its field is coarse: dark patches) and no shadow
        smc.set_editor_property("affect_distance_field_lighting", False)
        smc.set_editor_property("cast_shadow", False)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: %s" % {n: len(v) for n, v in by.items()})
