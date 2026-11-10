# U61.5 (after U52's import_van_v2.py): the ELECTRO van made from the reference sheet (electro-v2 docs/blender/van_build.py
# --projected --export: Import/van_v3/electro_van_v3.glb, its looks the sheet's own pixels baked) on the Fleet: imported
# under /Game/Fleet/van_v3 (the body electro_truck with its baked textures and its lamps' glow, the four wheels in the
# van's frame, each its own baked texture so its pattern turns with it), its windows in the old van's glass, the cab's
# navigation screen in M_CabNav; the Fleet's four vehicles all get it, with its own cab and the driver's eyes over its
# left seat. The older vans' assets stay; import_van_v2.py puts the U52 van back.
# U62: the body in its own material, M_VanLit (two-sided: the shell's inside a dark lining seen from the cab; its lamps'
# glow map lit by day as running lights, brighter at night, the red ones bright when braking, "Brake" set per van by
# AElectroFleet); the cab's slots in the cab's materials (U51's, and two more: the seats' light grey, the dash's
# ice-blue light line); the tyres the old van's rubber; the steering wheel (U51's) at its hub, 108, -45, 104 cm.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_van_v3.py
import json
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = "/Game/Fleet/van_v3"
eal = unreal.EditorAssetLibrary


def say(m):
    unreal.log_warning("import_van_v3: " + m)


# (U62.17: everything under GAME afresh, meshes, textures and materials: reimported over the old ones, the body mesh kept
# the 18 material slots of earlier exports beside its 3 new ones, its sections then in the wrong materials, the van black
# from outside; and a stale cab_room had been kept beside a new cab_room1)
n_old = 0
for path in eal.list_assets(GAME, recursive=True):
    if eal.delete_asset(path):
        n_old += 1
say(f"{n_old} old assets under {GAME} deleted")
t = unreal.AssetImportTask()
t.filename = os.path.join(HERE, "Import", "van_v3", "electro_van_v3.glb")
t.destination_path, t.automated, t.save, t.replace_existing = GAME, True, True, True
unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])

meshes = {}
for path in eal.list_assets(GAME, recursive=True):
    a = eal.load_asset(path)
    if isinstance(a, unreal.StaticMesh):
        meshes[a.get_name()] = a
say("meshes: " + ", ".join(sorted(meshes)))
truck = meshes.get("electro_truck")
wheels = [meshes.get(f"wheel_{w}") for w in ("fl", "fr", "rl", "rr")]
if not truck or not all(wheels):
    raise SystemExit("import_van_v3: the body or a wheel is missing")

at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
MPC = unreal.load_asset("/Game/MPC_World")
# U75: the cab's light by the day (AElectroDayNight): CabTint, the sun's colour on the cab's pictures (white at noon, warm
# and dimmer under a low sun); CabShade, 1 in the sun to 0.58 in a building's shade
if not any(str(p_.get_editor_property("parameter_name")) == "CabShade" for p_ in MPC.get_editor_property("scalar_parameters")):
    sp_ = unreal.CollectionScalarParameter()
    sp_.set_editor_property("parameter_name", "CabShade")
    sp_.set_editor_property("default_value", 1.0)
    MPC.set_editor_property("scalar_parameters", list(MPC.get_editor_property("scalar_parameters")) + [sp_])
    vp_ = unreal.CollectionVectorParameter()
    vp_.set_editor_property("parameter_name", "CabTint")
    vp_.set_editor_property("default_value", unreal.LinearColor(1, 1, 1, 1))
    MPC.set_editor_property("vector_parameters", list(MPC.get_editor_property("vector_parameters")) + [vp_])
    eal.save_loaded_asset(MPC)
P = unreal.MaterialProperty


class Mat:
    def __init__(self, name, folder):
        if eal.does_asset_exist(f"{folder}/{name}"):
            eal.delete_asset(f"{folder}/{name}")
        self.m = at.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
        self.y = 0

    def node(self, cls, **props):
        self.y += 120
        e = mel.create_material_expression(self.m, getattr(unreal, "MaterialExpression" + cls), -700, self.y)
        for k, v in props.items():
            e.set_editor_property(k, v)
        return e

    def const(self, v):
        return self.node("Constant", r=v)

    def rgb(self, r, g, b):
        return self.node("Constant3Vector", constant=unreal.LinearColor(r, g, b, 1))

    def op(self, cls, a, b, pa="", pb=""):
        e = self.node(cls)
        mel.connect_material_expressions(a, pa, e, "A")
        mel.connect_material_expressions(b, pb, e, "B")
        return e

    def night(self):
        return self.node("CollectionParameter", collection=MPC, parameter_name="Night")

    def day(self, e, pin=""):
        """U75: e (rgb) in the day's light on the cab: times CabTint and CabShade."""
        t = self.node("CollectionParameter", collection=MPC, parameter_name="CabTint")
        m = self.node("ComponentMask", r=True, g=True, b=True, a=False)
        mel.connect_material_expressions(t, "", m, "")
        sh = self.node("CollectionParameter", collection=MPC, parameter_name="CabShade")
        x = self.node("Multiply")
        mel.connect_material_expressions(e, pin, x, "A")
        mel.connect_material_expressions(self.op("Multiply", m, sh), "", x, "B")
        return x

    def lerp(self, a, b, alpha):
        e = self.node("LinearInterpolate")
        mel.connect_material_expressions(a, "", e, "A")
        mel.connect_material_expressions(b, "", e, "B")
        mel.connect_material_expressions(alpha, "", e, "Alpha")
        return e

    def out(self, e, prop, pin=""):
        mel.connect_material_property(e, pin, prop)

    def done(self):
        self.m.set_editor_property("used_with_nanite", True)
        mel.recompile_material(self.m)
        eal.save_loaded_asset(self.m)
        return self.m


tex = {}
for path in eal.list_assets(GAME, recursive=True):
    a = eal.load_asset(path)
    if isinstance(a, unreal.Texture2D):
        tex[a.get_name()] = a
say("textures: " + ", ".join(sorted(tex)))
# U69: the cab's pictures uncompressed in BC7 and always at full size: in the default BC1 (4 x 4 blocks of two colours)
# and streamed, the thin seals, the light lines and the wheel's edges came out in blocks ("pürüz")
for n_, t_ in tex.items():
    if n_.startswith("cab_"):
        t_.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_BC7)
        t_.set_editor_property("never_stream", True)
        t_.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_VEHICLE)
        eal.save_loaded_asset(t_)
say("cab textures: BC7, never streamed")
col_t = next(t for n, t in tex.items() if "van3_color" in n)
emit_t = next(t for n, t in tex.items() if "van3_emit" in n)
mt = Mat("M_VanLit", GAME)
# (U62.17: one-sided, its texture as it is: two-sided with the back a dark lining, the engine took the outside for the
# back in places, the body black with stepped patches seen from outside; the cab inside is covered by its own parts now)
c = mt.node("TextureSampleParameter2D", parameter_name="Color", texture=col_t)
e = mt.node("TextureSampleParameter2D", parameter_name="Emit", texture=emit_t)
mt.out(c, P.MP_BASE_COLOR, "RGB")
mt.out(mt.const(.45), P.MP_ROUGHNESS)
mt.out(mt.const(.4), P.MP_SPECULAR)
glow = mt.lerp(mt.node("ScalarParameter", parameter_name="DayGlow", default_value=220.0),
               mt.node("ScalarParameter", parameter_name="NightGlow", default_value=320.0), mt.night())
lit = mt.op("Multiply", e, glow, "RGB")
red = mt.op("Max", mt.op("Subtract", e, mt.op("Max", e, e, "G", "B"), "R"), mt.const(0.0))  # the red lamps: red over green and blue
brake = mt.op("Multiply", mt.op("Multiply", red, mt.node("ScalarParameter", parameter_name="Brake", default_value=0.0)),
              mt.rgb(3000.0, 40.0, 20.0))
mt.out(mt.op("Add", lit, brake), P.MP_EMISSIVE_COLOR)
M_LIT = mt.done()
mt = Mat("M_CabSeat", "/Game/Fleet/Cab")  # the sheet's light grey seats
mt.out(mt.rgb(.2, .19, .18), P.MP_BASE_COLOR)
mt.out(mt.const(.92), P.MP_ROUGHNESS)
M_SEAT = mt.done()
mt = Mat("M_CabGlow", "/Game/Fleet/Cab")  # the dash's light line: ice blue, softer at night
mt.out(mt.rgb(.1, .4, .8), P.MP_BASE_COLOR)
mt.out(mt.op("Multiply", mt.rgb(.25, .7, 1.0), mt.lerp(mt.const(60.0), mt.const(4.0), mt.night())), P.MP_EMISSIVE_COLOR)
M_GLOW = mt.done()
# U62.12: the cab from the cockpit picture (van_build.py: cab_room, the steering wheel): the picture's own colours, lit
# as the screens are by day (its tones keep to theirs: 400), dimmer at night (0.4) and a little by the scene; its alpha cuts the
# windows and the wheel's outline
cab_t = next((t for n, t in tex.items() if "cab_room" in n), None)
steer_t = next((t for n, t in tex.items() if "cab_steering" in n), None)
M_ROOM = MI_STEER = None
if cab_t:
    mt = Mat("M_CabRoom", "/Game/Fleet/Cab")
    mt.m.set_editor_property("two_sided", True)
    mt.m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mt.m.set_editor_property("opacity_mask_clip_value", .5)  # (U62.17: the soft alpha cut at its middle: smooth edges)
    c = mt.node("TextureSampleParameter2D", parameter_name="Tex", texture=cab_t)
    mt.out(mt.op("Multiply", c, mt.const(.25), "RGB"), P.MP_BASE_COLOR)
    mt.out(mt.const(.7), P.MP_ROUGHNESS)
    # (U62.17: the alpha as it is, a sharp edge: dithered, it let the light through in sparkles along the windows)
    dfn = None
    if dfn:
        dz = mt.node("MaterialFunctionCall")
        dz.set_editor_property("material_function", dfn)
        ok_ = mel.connect_material_expressions(c, "A", dz, "Alpha Threshold")
        mt.out(dz, P.MP_OPACITY_MASK)
        say(f"cab: dithered alpha ({'connected' if ok_ else 'not connected'})")
    else:
        mt.out(c, P.MP_OPACITY_MASK, "A")
    glow_r = mt.lerp(mt.node("ScalarParameter", parameter_name="DayGlow", default_value=1500.0),  # (U62: at 400 the cab was half the picture's brightness)
                     mt.node("ScalarParameter", parameter_name="NightGlow", default_value=3.2), mt.night())  # (U62: the night's exposure EV 4.5-6)
    mt.out(mt.day(mt.op("Multiply", c, glow_r, "RGB")), P.MP_EMISSIVE_COLOR)
    M_ROOM = mt.done()
    if steer_t:
        mi_path = "/Game/Fleet/Cab/MI_CabSteering"
        if eal.does_asset_exist(mi_path):
            eal.delete_asset(mi_path)
        MI_STEER = at.create_asset("MI_CabSteering", "/Game/Fleet/Cab", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        mel.set_material_instance_parent(MI_STEER, M_ROOM)
        mel.set_material_instance_texture_parameter_value(MI_STEER, "Tex", steer_t)
        eal.save_loaded_asset(MI_STEER)

by_slot = {"trk_glass": "/Game/Fleet/M_TruckGlass2", "trk_tail": "/Game/Fleet/M_TruckTail2",
           "trk_tyre": "/Game/Fleet/M_TruckRubber2", "cab_nav": "/Game/Fleet/Cab/M_CabNav",
           "cab_cluster": "/Game/Fleet/Cab/M_CabCluster", "cab_dash": "/Game/Fleet/Cab/M_CabDash", "cab_trim": "/Game/Fleet/Cab/M_CabMetal",
           "cab_floor": "/Game/Fleet/Cab/M_CabFloor", "cab_vent": "/Game/Fleet/Cab/M_CabVent",
           "cab_headliner": "/Game/Fleet/Cab/M_CabHeadliner", "cab_seat": M_SEAT.get_path_name(),
           "cab_glow": M_GLOW.get_path_name(), "trk_body": M_LIT.get_path_name()}
if M_ROOM:
    by_slot["cab_room"] = M_ROOM.get_path_name()
if MI_STEER:
    by_slot["cab_steering"] = MI_STEER.get_path_name()
# U62.17: the sides, the roof's lining and the seats' fabric, from the picture (cab_room.py), as the cab is lit
for k in ("cab_side_l", "cab_side_r", "cab_roof", "cab_fabric", "cab_look_l", "cab_look_r", "cab_look_u", "cab_look_ul", "cab_look_ur", "cab_ceiling"):
    t_ = tex.get(k) or next((t for n, t in tex.items() if n.startswith(k + ".") or n.startswith(k + "_")), None)
    if not (t_ and M_ROOM):
        say("no texture " + k)
        continue
    mi_path = f"/Game/Fleet/Cab/MI_{k}"
    if eal.does_asset_exist(mi_path):
        eal.delete_asset(mi_path)
    mi = at.create_asset(f"MI_{k}", "/Game/Fleet/Cab", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, M_ROOM)
    mel.set_material_instance_texture_parameter_value(mi, "Tex", t_)
    eal.save_loaded_asset(mi)
    by_slot[k] = mi.get_path_name()
# the cab's live mirrors: their picture ("Screen", the captures) lit 1500 by day, 24 at night (the night's exposure EV
# 4.5-6; U51's M_CabNav, 3, was for EV 1-3)
mt = Mat("M_CabScreen", "/Game/Fleet/Cab")
sc_ = mt.node("TextureSampleParameter2D", parameter_name="Screen", texture=unreal.load_asset("/Engine/EngineResources/Black"))
mt.out(mt.op("Multiply", sc_, mt.const(.15), "RGB"), P.MP_BASE_COLOR)
mt.out(mt.const(.15), P.MP_ROUGHNESS)
# (U63: the mirrors at the picture's own level, 1500 by day: at 400 they and the screens were a quarter of the cab
# round them, "panel bilgileri sönük")
# U75: the mirror screens as displays set in their frames: rounded corners (6 % of the height), a thin dark border
# and a faint light line along the glass's edge, the sky's light across the upper glass by day
cu_ = mt.node("Custom")
cu_.set_editor_property("code",
    "float2 h = float2(0.55, 1.0) * 0.5; float2 q = abs(UV - 0.5) * float2(0.55, 1.0); float r = 0.06;"
    " float d = length(max(q - (h - r), 0.0)) - r;"
    " float inside = saturate(-(d + 0.012) / 0.006);"
    " float rim = exp(-pow((d + 0.006) / 0.004, 2.0));"
    " float sky = saturate(1.0 - (UV.y + UV.x * 0.35) / 0.55) * 0.07 * (1.0 - Night);"
    " return (S * inside + rim * float3(0.10, 0.12, 0.15) + inside * sky * float3(0.75, 0.86, 1.0)) * L;")
cu_.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
ins_ = []
for nm_ in ("UV", "S", "L", "Night"):
    ci_ = unreal.CustomInput()
    ci_.set_editor_property("input_name", nm_)
    ins_.append(ci_)
cu_.set_editor_property("inputs", ins_)
mel.connect_material_expressions(mt.node("TextureCoordinate"), "", cu_, "UV")
mel.connect_material_expressions(sc_, "RGB", cu_, "S")
mel.connect_material_expressions(mt.lerp(mt.const(1500.0), mt.const(24.0), mt.night()), "", cu_, "L")
mel.connect_material_expressions(mt.night(), "", cu_, "Night")
mt.out(cu_, P.MP_EMISSIVE_COLOR)
M_SCREEN = mt.done()
# (U63: the instrument and navigation screens brighter than the cab round them, as a car's displays are: 2600 by day,
# 40 at night)
mt = Mat("M_CabDisplay", "/Game/Fleet/Cab")
sc_ = mt.node("TextureSampleParameter2D", parameter_name="Screen", texture=unreal.load_asset("/Engine/EngineResources/Black"))
mt.out(mt.op("Multiply", sc_, mt.const(.15), "RGB"), P.MP_BASE_COLOR)
mt.out(mt.const(.15), P.MP_ROUGHNESS)
mt.out(mt.op("Multiply", sc_, mt.lerp(mt.const(2600.0), mt.const(40.0), mt.night()), "RGB"), P.MP_EMISSIVE_COLOR)
M_DISPLAY = mt.done()
# U62.17: the cab's plain surfaces (what the picture does not show, seen looking round): its tones, lit as the picture is
mt = Mat("M_CabPlain", "/Game/Fleet/Cab")
mt.m.set_editor_property("two_sided", True)
tint = mt.node("VectorParameter", parameter_name="Tint", default_value=unreal.LinearColor(.05, .05, .05, 1))
mt.out(mt.op("Multiply", tint, mt.const(.25)), P.MP_BASE_COLOR)
mt.out(mt.const(.8), P.MP_ROUGHNESS)
mt.out(mt.day(mt.op("Multiply", tint, mt.lerp(mt.const(1500.0), mt.const(3.2), mt.night()))), P.MP_EMISSIVE_COLOR)
M_PLAIN = mt.done()


def lin(r, g, b):
    f = lambda v: (v / 255) / 12.92 if v / 255 <= .04045 else ((v / 255 + .055) / 1.055) ** 2.4  # noqa: E731
    return unreal.LinearColor(f(r), f(g), f(b), 1)


for k, c in (("door", (66, 63, 66)), ("wall", (93, 100, 112)), ("roof", (104, 106, 112)), ("seat", (61, 64, 74)),
             ("floor", (16, 20, 25)), ("panel", (52, 51, 54)), ("trim", (40, 40, 44)), ("light", (190, 150, 110)),
             ("head", (71, 68, 69)), ("rail", (62, 60, 62)), ("seal", (26, 26, 29)), ("pillar", (80, 80, 92))):
    mi_path = f"/Game/Fleet/Cab/MI_CabPlain_{k}"
    if eal.does_asset_exist(mi_path):
        eal.delete_asset(mi_path)
    mi = at.create_asset(f"MI_CabPlain_{k}", "/Game/Fleet/Cab", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, M_PLAIN)
    mel.set_material_instance_vector_parameter_value(mi, "Tint", lin(*c))
    eal.save_loaded_asset(mi)
    by_slot["cab_panel" if k == "panel" else f"cab_plain_{k}"] = mi.get_path_name()
# U62: the exterior mirror pods (slot trk_mirror) in the old glass look; M_Hidden for them from the driver's seat (the
# cab's pictures show their own mirrors: through the glass the pods had been a second, black one)
by_slot["trk_mirror"] = "/Game/Fleet/M_TruckGlass2"
mt = Mat("M_Hidden", "/Game/Fleet")
mt.m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
mt.out(mt.const(0.0), P.MP_OPACITY_MASK)
mt.done()
by_slot.update({"cab_leather": "/Game/Fleet/Cab/M_CabLeather",  # (U62.14: the wheel's sides and back)
                "cab_mirror_l": M_SCREEN.get_path_name(), "cab_mirror_r": M_SCREEN.get_path_name(),  # (U62.15: live)
                "cab_nav": M_DISPLAY.get_path_name(), "cab_cluster": M_DISPLAY.get_path_name()})
steer = meshes.get("electro_steering")
cab = meshes.get("electro_cab")  # (U62.17: the cab apart, put in only from the seat)
for sm in [truck] + wheels + ([steer] if steer else []) + ([cab] if cab else []):
    say(f"{sm.get_name()}: {len(sm.get_editor_property('static_materials'))} slots, Nanite {sm.get_editor_property('nanite_settings').enabled}")
    for i, slot in enumerate(sm.get_editor_property("static_materials")):
        say(f"{sm.get_name()} slot {i}: {slot.get_editor_property('material_slot_name')}")
        path = by_slot.get(str(slot.get_editor_property("material_slot_name")))
        if path:
            m = unreal.load_asset(path)
            if m:
                sm.set_material(i, m)
            else:
                say("no material " + path)
    eal.save_loaded_asset(sm)
b = truck.get_bounding_box()
say(f"body {b.min} - {b.max}")

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
fleet = next((a for a in eas.get_all_level_actors() if a.get_actor_label() == "Fleet"), None)
if not fleet:
    raise SystemExit("import_van_v3: no Fleet actor")
n = max(4, len(fleet.get_editor_property("truck_meshes")))
fleet.set_editor_property("truck_meshes", [truck] * n)
fleet.set_editor_property("wheel_meshes", wheels * n)
fleet.set_editor_property("own_cab", True)
cabj = os.path.join(HERE, "Import", "van_v3", "cab.json")
if steer and os.path.exists(cabj):  # (U62.12: the cab from the cockpit picture: its camera, its wheel, its screens' shapes)
    cj = json.load(open(cabj))
    fleet.set_editor_property("driver_eye", unreal.Vector(*cj["eye_cm"]))
    fleet.set_editor_property("cockpit_pitch", float(cj["pitch"]))
    fleet.set_editor_property("steering_mesh", steer)
    fleet.set_editor_property("cab_mesh", cab)
    fleet.set_editor_property("steering_at", unreal.Vector(*cj["hub_cm"]))
    fleet.set_editor_property("steering_tilt", float(cj["tilt"]))
    # (U62.26: the screens' pictures at their glass's proportions; how far the driver may turn the head, the pictures' reach)
    fleet.set_editor_property("cluster_size", unreal.IntPoint(*cj.get("cluster_px", [1272, 300])))
    fleet.set_editor_property("nav_size", unreal.IntPoint(*cj.get("nav_px", [1500, 500])))
    fleet.set_editor_property("cockpit_yaw_left", float(cj.get("yaw_left", 59)))
    fleet.set_editor_property("cockpit_yaw_right", float(cj.get("yaw_right", 36)))
    fleet.set_editor_property("mirror_cams", [unreal.Vector(*v) for v in cj.get("mirror_cams_cm", [])])
    fleet.set_editor_property("cockpit_pitch_min", [unreal.Vector2D(float(y), float(p)) for y, p in cj.get("pitch_min", [])])
    say(f"cab: eye {cj['eye_cm']}, wheel at {cj['hub_cm']} tilted {cj['tilt']}")
else:
    fleet.set_editor_property("driver_eye", unreal.Vector(66.0, -45.0, 142.0))
    fleet.set_editor_property("steering_at", unreal.Vector(108.0, -45.0, 104.0))
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say(f"level saved: {n} vans on the new model")
