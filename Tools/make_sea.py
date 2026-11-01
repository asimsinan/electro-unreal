# U50.2: the sea's material, M_SeaSky, on the level's Water plane. The sky in the water does not come from Lumen any more:
# on a 120 km mirror its reflections came out dark, worst facing the sun (screen traces, the sky capture and the sun's
# disc ruled out, U50.2b). The material reads the sky itself: the sky light's capture of the atmosphere in the reflected
# direction (SkyLightEnvMapSample; SkyAtmosphereViewLuminance gave nothing outside a sky material; a wave turned down
# reflects the horizon, not the ground), weighted by Fresnel (2 % looking down, all of it at a grazing angle) and added as emission; the sun's glitter
# stays the direct light's highlight. Three wave normal maps slide over world coordinates (5 m ripples within about 100 m, 17 m, 62 m; each turned its own way), flatter
# far off (a calm mirror towards the horizon: the maps' repeating not seen). The body a deep blue-green.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/make_sea.py
import unreal

GAME = "/Game/Foliage"
NAME = "M_SeaSky9"
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary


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


path = f"{GAME}/{NAME}"
if eal.does_asset_exist(path):
    eal.delete_asset(path)
m = at.create_asset(NAME, GAME, unreal.Material, unreal.MaterialFactoryNew())

# the waves: three scales (cm a tile, tiles a second), their slopes added
wp = node("WorldPosition", -2400, 0)
xy = node("ComponentMask", -2200, 0, r=True, g=True, b=False, a=False)
mel.connect_material_expressions(wp, "", xy, "")
waves = []
# (sizes no multiple of each other and each layer turned its own way: 4.5, 18 and 65 m lined up into an 18 m grid)
for k, (size, turn, sx, sy) in enumerate(((530.0, .0, .05, .03), (1710.0, .13, .012, .006), (6170.0, .31, -.004, .007))):
    dv = op("Divide", xy, const(size, -2200, 200 + 250 * k), -2100, 150 + 250 * k)
    rot = node("Rotator", -1950, 150 + 250 * k, center_x=0.0, center_y=0.0, speed=1.0)  # (the angle is Time × Speed)
    mel.connect_material_expressions(dv, "", rot, "Coordinate")
    mel.connect_material_expressions(const(turn * 6.2832, -2100, 250 + 250 * k), "", rot, "Time")
    pn = node("Panner", -1800, 150 + 250 * k, speed_x=sx, speed_y=sy)
    mel.connect_material_expressions(rot, "", pn, "Coordinate")
    ts = node("TextureSample", -1600, 150 + 250 * k, texture=unreal.load_asset(f"{GAME}/Tex/water_normal"),
              sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mel.connect_material_expressions(pn, "", ts, "UVs")
    waves.append(ts)
# the ripples only near (full to 30 m, gone at 120 m): farther they make a grid
dnear = node("PixelDepth", -1600, -150)
rfade = node("Saturate", -1250, -150)
mel.connect_material_expressions(op("Divide", op("Subtract", dnear, const(3000.0, -1600, -60), -1450, -150), const(9000.0, -1450, -60), -1350, -150), "", rfade, "")
rw = op("Subtract", const(1.0, -1250, -60), rfade, -1150, -120)
s01 = op("Add", op("Multiply", waves[0], rw, -1450, 100), waves[1], -1350, 250)
s012 = op("Add", s01, waves[2], -1200, 300)
slope = node("ComponentMask", -1050, 300, r=True, g=True, b=False, a=False)
mel.connect_material_expressions(s012, "", slope, "")
# steeper near, calm far: 0.6 at the camera to 0.1 from 80 m on (1.6 made white and black blots at eye level; more
# far off showed the maps repeating)
depth = node("PixelDepth", -1350, 550)
far = op("Divide", depth, const(8000.0, -1350, 650), -1200, 550)
fs = node("Saturate", -1050, 550)
mel.connect_material_expressions(far, "", fs, "")
strength = node("LinearInterpolate", -900, 500)
mel.connect_material_expressions(const(0.6, -1050, 450), "", strength, "A")
mel.connect_material_expressions(const(0.1, -1050, 500), "", strength, "B")
mel.connect_material_expressions(fs, "", strength, "Alpha")
st = op("Multiply", slope, strength, -750, 350)
nrm = node("Normalize", -450, 350)
mel.connect_material_expressions(op("AppendVector", st, const(1.0, -750, 450), -600, 350), "", nrm, "")
mel.connect_material_property(nrm, "", unreal.MaterialProperty.MP_NORMAL)

# the sky in it: the reflected direction (the flat plane's tangent frame is the world's), never below the horizon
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

base = node("Constant3Vector", 200, 100, constant=unreal.LinearColor(0.006, 0.03, 0.04, 1))
mel.connect_material_property(base, "", unreal.MaterialProperty.MP_BASE_COLOR)
mel.connect_material_property(const(0.05, 200, 200), "", unreal.MaterialProperty.MP_ROUGHNESS)
m.set_editor_property("used_with_nanite", True)  # (else the map check warns)
mel.recompile_material(m)
eal.save_loaded_asset(m)
say("material " + path)

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
water = next((a for a in eas.get_all_level_actors() if a.get_actor_label() == "Water"), None)
if not water:
    raise SystemExit("no Water actor (import_city.py)")
water.static_mesh_component.set_material(0, m)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: the sea's material " + NAME)
