# U54.4: the façade kit's two materials.
#   M_PlasterKit (MI_plaster_kit, /Game/City/MI3): the kit's walls as smooth painted plaster: the building's colour
#     (vertex colour) over a low-contrast plaster grain (the plaster photograph's light, 0.93-1.03), patches tens of
#     metres across (0.92-1.05), the photograph's normal at a third of its strength, roughness 0.88; and rain streaks
#     under the sills: the walls' UVs count bays in u (a window's centre at u = k + 0.5) and storeys in v (the floor at
#     v = k, a sill at k + 0.3; build_offline_city.py kit_wall()), so each window drips a streak, strongest under its
#     sill, gone by the floor, broken up by the roughness photograph stretched down the wall.
#   M_WindowGlass (MI_window_glass, /Game/Street/MI; the kit's "glass_win"): the sky in the glass the sea's way (the sky
#     light's capture in the reflected direction, never under the horizon, by Fresnel from 4 %), a dim room behind by
#     day and at night (MPC_World Night) a warm light in two windows of five, chosen by the window's place.
# import_city.py and import_balconies.py set them by slot name when they exist.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/make_kit_materials.py
import unreal

at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
m = None


def say(s):
    unreal.log_warning("make_kit_materials: " + s)


def node(cls, x, y, **props):
    e = mel.create_material_expression(m, getattr(unreal, "MaterialExpression" + cls), x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def custom(code, ins, x, y, out=unreal.CustomMaterialOutputType.CMOT_FLOAT3):
    cu = node("Custom", x, y, code=code, output_type=out)
    lst = []
    for nm, _, _ in ins:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", nm)
        lst.append(ci)
    cu.set_editor_property("inputs", lst)
    for nm, src, pin in ins:
        mel.connect_material_expressions(src, pin, cu, nm)
    return cu


def tex(path, x, y, uv=None, sampler=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR):
    t = node("TextureSample", x, y, texture=unreal.load_asset(path), sampler_type=sampler)
    if uv is not None:
        mel.connect_material_expressions(uv, "", t, "UVs")
    return t


def fresh(path):
    folder, name = path.rsplit("/", 1)
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    return at.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())


def instance(path, parent):
    folder, name = path.rsplit("/", 1)
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    mi = at.create_asset(name, folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mi.set_editor_property("parent", parent)
    eal.save_loaded_asset(mi)
    return mi


# ---- the plaster
m = fresh("/Game/City/M_PlasterKit")
uv = node("TextureCoordinate", -1400, 0)
vc = node("VertexColor", -1400, -200)
grain = tex("/Game/City/Tex/plaster_color", -1100, 0, uv)
wp = node("WorldPosition", -1400, 300)
wxy = node("ComponentMask", -1250, 300, r=True, g=True, b=False, a=False)
mel.connect_material_expressions(wp, "", wxy, "")
big = node("Divide", -1150, 300)
mel.connect_material_expressions(wxy, "", big, "A")
mel.connect_material_expressions(node("Constant", -1250, 380, r=4000.0), "", big, "B")
mott = tex("/Game/City/Tex/plaster_color", -1000, 300, big)
stretch = node("Multiply", -1150, 550)
mel.connect_material_expressions(uv, "", stretch, "A")
mel.connect_material_expressions(node("Constant2Vector", -1300, 600, r=6.0, g=.35), "", stretch, "B")
streak = tex("/Game/City/Tex/plaster_rough", -1000, 550, stretch, unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
col = custom("""
float fu = frac(UV.x), fv = frac(UV.y);
float c = saturate(1.0 - abs(fu - 0.5) / 0.26); c = c * c * (3.0 - 2.0 * c);   // under a window's column
float below = fv < 0.3 ? fv / 0.3 : 0.0;                                        // from the sill down to the floor
float grime = c * below * (0.3 + 0.7 * Streak) * 0.42;
float detail = lerp(0.93, 1.03, Grain);
float patch = lerp(0.92, 1.05, Mott);
return Tint * detail * patch * (1.0 - grime);
""", [("Tint", vc, "RGB"), ("Grain", grain, "R"), ("Mott", mott, "G"), ("UV", uv, ""), ("Streak", streak, "R")], -600, 0)
mel.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
nrm = tex("/Game/City/Tex/plaster_normal", -1000, 800, uv, unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
flat = node("LinearInterpolate", -600, 800)
mel.connect_material_expressions(node("Constant3Vector", -800, 750, constant=unreal.LinearColor(0, 0, 1, 1)), "", flat, "A")
mel.connect_material_expressions(nrm, "RGB", flat, "B")
mel.connect_material_expressions(node("Constant", -800, 900, r=.33), "", flat, "Alpha")
mel.connect_material_property(flat, "", unreal.MaterialProperty.MP_NORMAL)
mel.connect_material_property(node("Constant", -600, 600, r=.88), "", unreal.MaterialProperty.MP_ROUGHNESS)
m.set_editor_property("used_with_nanite", True)
mel.recompile_material(m)
eal.save_loaded_asset(m)
instance("/Game/City/MI3/MI_plaster_kit", m)
say("M_PlasterKit, MI_plaster_kit")

# ---- the glass
m = fresh("/Game/Street/M_WindowGlass")
mel.connect_material_property(node("Constant3Vector", 0, -300, constant=unreal.LinearColor(.006, .007, .009, 1)), "", unreal.MaterialProperty.MP_BASE_COLOR)
mel.connect_material_property(node("Constant", 0, -200, r=.04), "", unreal.MaterialProperty.MP_ROUGHNESS)
refl = node("ReflectionVectorWS", -900, 0)
rxy = node("ComponentMask", -750, -50, r=True, g=True, b=False, a=False)
rz = node("ComponentMask", -750, 50, r=False, g=False, b=True, a=False)
mel.connect_material_expressions(refl, "", rxy, "")
mel.connect_material_expressions(refl, "", rz, "")
up = node("Max", -600, 50)
mel.connect_material_expressions(rz, "", up, "A")
mel.connect_material_expressions(node("Constant", -750, 120, r=.03), "", up, "B")
app = node("AppendVector", -450, 0)
mel.connect_material_expressions(rxy, "", app, "A")
mel.connect_material_expressions(up, "", app, "B")
dirn = node("Normalize", -300, 0)
mel.connect_material_expressions(app, "", dirn, "")
sky = node("SkyLightEnvMapSample", -150, 0)
mel.connect_material_expressions(dirn, "", sky, "Direction")
fres = node("Fresnel", -150, 150)
mel.connect_material_expressions(node("Constant", -300, 150, r=5.0), "", fres, "ExponentIn")
mel.connect_material_expressions(node("Constant", -300, 200, r=.04), "", fres, "BaseReflectFractionIn")
night = node("CollectionParameter", -450, 350, collection=unreal.load_asset("/Game/MPC_World"), parameter_name="Night")
gwp = node("WorldPosition", -450, 450)
glow = custom("""
float3 c = floor(WP / float3(150.0, 150.0, 300.0));
float h = frac(sin(dot(c, float3(12.9898, 78.233, 37.719))) * 43758.5453);
float3 room = lerp(float3(0.012, 0.010, 0.008), float3(0.03, 0.025, 0.02), h);        // a dim room by day
float3 lamp = (h > 0.6 ? 1.0 : 0.0) * Night * lerp(float3(1.0, 0.72, 0.42), float3(0.85, 0.9, 1.0), step(0.93, h)) * 6.0;
return Sky * Fres + room * (1.0 - Fres) + lamp;
""", [("Sky", sky, ""), ("Fres", fres, ""), ("Night", night, ""), ("WP", gwp, "")], 150, 100)
mel.connect_material_property(glow, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
m.set_editor_property("used_with_nanite", True)
m.set_editor_property("used_with_instanced_static_meshes", True)
mel.recompile_material(m)
eal.save_loaded_asset(m)
instance("/Game/Street/MI/MI_window_glass", m)
say("M_WindowGlass, MI_window_glass")

# ---- the shop signs (make_signs.py's atlas on sign_00 .. sign_31): the atlas' colour, a little gloss, lit at night
import os  # noqa: E402

atlas = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "street", "signs.png")
t = unreal.AssetImportTask()
t.filename, t.destination_path, t.automated, t.save, t.replace_existing = atlas, "/Game/Street/Signs", True, True, True
at.import_asset_tasks([t])
m = fresh("/Game/Street/M_ShopSign")
st = tex("/Game/Street/Signs/signs", -600, 0, node("TextureCoordinate", -800, 0))
mel.connect_material_property(st, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
mel.connect_material_property(node("Constant", -300, 150, r=.45), "", unreal.MaterialProperty.MP_ROUGHNESS)
night = node("CollectionParameter", -600, 300, collection=unreal.load_asset("/Game/MPC_World"), parameter_name="Night")
lit = custom("return Col * (0.04 + Night * 2.5);", [("Col", st, "RGB"), ("Night", night, "")], -300, 300)
mel.connect_material_property(lit, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
m.set_editor_property("used_with_nanite", True)
m.set_editor_property("used_with_instanced_static_meshes", True)
mel.recompile_material(m)
eal.save_loaded_asset(m)
instance("/Game/Street/MI/MI_shop_sign", m)
say("M_ShopSign, MI_shop_sign")
