# U53.2: the sea's material, M_SeaWaves, on the wave grid round the camera (AElectroSea, "Sea", out to 512 m) and on
# the level's flat Water plane under it (1.4 m lower: past the grid, and in any crack between its rings; U55.7: at 60 cm
# the long waves' troughs, down to 1.16 m all together, showed it through as light patches near the camera).
# The waves: fourteen Gerstner waves, 0.35 to 65 m long, travelling south-west before the poyraz, each turned its own
# way (the short ones up to 80 degrees, the long ones within 30): short-crested, no repeating pattern, no normal map.
# Their steepness k A from 0.10 (the short wind ripples) to 0.03 (the long swell). The grid's vertices are lifted and
# shifted by the waves of 2.1 m and longer, each only where the grid's cells are fine enough for it (out to 12 to 24
# wavelengths); every pixel's normal comes from the slopes of all fourteen, each fading out where it would shrink
# under a pixel (from 100 to 200 wavelengths), and the slopes so lost go into the roughness (their variance, (k A)^2 / 2
# each): far off the sun's path widens and glitters instead of the sea turning to a mirror. The short waves (under
# 9 m) come and go in slow patches several hundred metres across (gusts of wind).
# The sky in the water (as in U50.2: not from Lumen, whose reflections on the 120 km plane came out dark): the sky
# light's capture in the reflected direction, never under the horizon, weighted by Fresnel (2 % looking down, all of
# it at a grazing angle), added as emission; the sun's glitter is the direct light's highlight. The body a deep
# blue-green. (Before U53: M_SeaSky9, three sliding wave normal maps on the flat plane.)
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/make_sea.py
import unreal

GAME = "/Game/Foliage"
NAME = "M_SeaWaves2"
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary

WAVES = """
float Lw[14] = {35.0, 60.0, 95.0, 140.0, 210.0, 310.0, 450.0, 650.0, 950.0, 1400.0, 2100.0, 3100.0, 4500.0, 6500.0};
float Dg[14] = {-70.0, 55.0, -35.0, 80.0, 10.0, -60.0, 35.0, -15.0, 50.0, -30.0, 20.0, -8.0, 28.0, -3.0};
"""
# per wave i: length L (cm), its number k, its speed w (deep water: w^2 = g k), its way D, its phase ph at P; its
# steepness k A: short wind ripples steep (0.10), the long swell gentle (0.03)
ONE = """
    float L = Lw[i]; float k = 6.28318 / L; float w = sqrt(981.0 * k);
    float an = radians(135.0 + Dg[i]); float2 D = float2(cos(an), sin(an));
    float ph = k * dot(D, P.xy) - w * Tm + i * 1.37;
    float ka = lerp(0.10, 0.03, saturate((L - 100.0) / 1500.0)) * Amp;
    float A0 = ka / k; float Q = 0.6 / (14.0 * max(ka, 1e-4));
"""
OFFSET = WAVES + """
float3 o = 0;
float d = length(P.xy - C.xy);
for (int i = 4; i < 14; i++) {""" + ONE + """
    float A = A0 * saturate(2.0 - d / (12.0 * L));
    o.xy += Q * A * D * cos(ph);
    o.z += A * sin(ph);
}
return o * saturate((50000.0 - d) / 10000.0);
"""
GUST = """
float gust = saturate(0.55 + 0.6 * sin(P.x / 21000.0 + 1.3 + Tm * 0.013) * sin(P.y / 29000.0 + 0.4 - Tm * 0.009)
                      + 0.25 * sin((P.x + P.y) / 9000.0 + Tm * 0.02));
"""
NORMAL = WAVES + """
float3 n = float3(0, 0, 1);
float d = length(P.xy - C.xy);""" + GUST + """
for (int i = 0; i < 14; i++) {""" + ONE + """
    float A = A0 * saturate(2.0 - d / (100.0 * L));
    if (L < 900.0) A *= gust;
    float c = cos(ph);
    n.x -= D.x * k * A * c;
    n.y -= D.y * k * A * c;
    n.z -= Q * k * A * sin(ph);
}
return normalize(n);
"""
# the slopes the normal has lost to the distance (each wave's k A faded out) go into the roughness, so the far sea
# keeps their glitter as a wider, softer sun path (the slopes' variance: (k A)^2 / 2 per wave)
ROUGH = WAVES + """
float d = length(P.xy - C.xy);""" + GUST + """
float v = 0;
for (int i = 0; i < 14; i++) {""" + ONE + """
    float g = (L < 900.0) ? gust : 1.0;
    float lost = 1.0 - saturate(2.0 - d / (100.0 * L));
    v += 0.5 * ka * ka * g * g * lost;
}
return sqrt(0.06 * 0.06 + 2.0 * v);
"""


def say(m):
    unreal.log_warning("make_sea: " + m)


def node(cls, x, y, **props):
    e = mel.create_material_expression(m, getattr(unreal, "MaterialExpression" + cls), x, y)
    for k, v in props.items():
        e.set_editor_property(k, v)
    return e


def const(v, x, y):
    return node("Constant", x, y, r=v)


def op(cls, a, b, x, y, ia="A", ib="B"):
    e = node(cls, x, y)
    mel.connect_material_expressions(a, "", e, ia)
    if b is not None:
        mel.connect_material_expressions(b, "", e, ib)
    return e


def custom(code, ins, x, y, out=unreal.CustomMaterialOutputType.CMOT_FLOAT3):
    cu = node("Custom", x, y, code=code, output_type=out)
    lst = []
    for nm, _ in ins:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", nm)
        lst.append(ci)
    cu.set_editor_property("inputs", lst)
    for nm, src in ins:
        mel.connect_material_expressions(src, "", cu, nm)
    return cu


path = f"{GAME}/{NAME}"
if eal.does_asset_exist(path):
    eal.delete_asset(path)
m = at.create_asset(NAME, GAME, unreal.Material, unreal.MaterialFactoryNew())
m.set_editor_property("tangent_space_normal", False)  # the normal is the world's

# the base position of the vertex or pixel (before the waves move it), the camera, the time, the waves' height
wp = node("WorldPosition", -1400, 0, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS)
cam = node("CameraPositionWS", -1400, 120)
tm = node("Time", -1400, 220)
amp = node("ScalarParameter", -1400, 320, parameter_name="Amp", default_value=1.0)
ins = [("P", wp), ("C", cam), ("Tm", tm), ("Amp", amp)]
mel.connect_material_property(custom(OFFSET, ins, -1000, 500), "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
nrm = custom(NORMAL, ins, -1000, 0)
mel.connect_material_property(nrm, "", unreal.MaterialProperty.MP_NORMAL)

# the sky in it: the reflected direction, never below the horizon
refl = node("ReflectionVectorWS", -450, -250)
mel.connect_material_expressions(nrm, "", refl, "CustomWorldNormal")
rxy = node("ComponentMask", -300, -300, r=True, g=True, b=False, a=False)
rz = node("ComponentMask", -300, -200, r=False, g=False, b=True, a=False)
mel.connect_material_expressions(refl, "", rxy, "")
mel.connect_material_expressions(refl, "", rz, "")
up = op("Max", rz, const(0.03, -300, -120), -150, -200)
dirn = node("Normalize", 50, -250)
mel.connect_material_expressions(op("AppendVector", rxy, up, -50, -250), "", dirn, "")
sky = node("SkyLightEnvMapSample", 200, -250)
mel.connect_material_expressions(dirn, "", sky, "Direction")
fres = node("Fresnel", 200, -100)
mel.connect_material_expressions(nrm, "", fres, "Normal")
mel.connect_material_expressions(const(5.0, 50, -60), "", fres, "ExponentIn")
mel.connect_material_expressions(const(0.02, 50, -20), "", fres, "BaseReflectFractionIn")
mel.connect_material_property(op("Multiply", sky, fres, 400, -200), "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)

base = node("Constant3Vector", 200, 100, constant=unreal.LinearColor(0.003, 0.014, 0.02, 1))
mel.connect_material_property(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
rough = custom(ROUGH, ins, -1000, 900, unreal.CustomMaterialOutputType.CMOT_FLOAT1)
mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
m.set_editor_property("used_with_nanite", True)  # (the Water plane; else the map check warns)
mel.recompile_material(m)
eal.save_loaded_asset(m)
say("material " + path)

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
water = next((a for a in eas.get_all_level_actors() if a.get_actor_label() == "Water"), None)
if not water:
    raise SystemExit("no Water actor (import_city.py)")
water.static_mesh_component.set_material(0, m)
loc = water.get_actor_location()
water.set_actor_location(unreal.Vector(loc.x, loc.y, 8.0 - 140.0), False, False)
for a in eas.get_all_level_actors():
    if a.get_actor_label() == "Sea":
        eas.destroy_actor(a)
sea = eas.spawn_actor_from_class(unreal.ElectroSea, unreal.Vector(0, 0, 8))
sea.set_actor_label("Sea")
sea.set_editor_property("material", m)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: the wave grid and the Water plane in " + NAME)
