# U50.3: the ELECTRO vans made realistic in Unreal's own materials (the web's glTF ones are flat PBR): the body's white
# and the vehicle's colour in car paint (clear coat over the base), the livery under the same clear coat, the glass dark
# and mirror-smooth, chrome, rubber, the roof's solar cells; the headlamps glowing at night (MPC_World Night), the
# tail lamps a little at night and bright braking ("Brake", set per van by AElectroFleet), the indicators amber. Each
# colour's meshes (import_fleet.py: the body and its four wheels, the wheels apart) get them, and the Fleet actor its
# wheels (AElectroFleet turns them as the van goes, the front ones with the steering).
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/make_truck.py
import os

import unreal

GAME = "/Game/Fleet"
V = "2"  # the materials' version
COLOURS = ["2c4ee0", "e8590c", "0e9f6e", "c2255c"]  # import_fleet.py's, cityplay.js's
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
MPC = unreal.load_asset("/Game/MPC_World")
P = unreal.MaterialProperty


def say(m):
    unreal.log_warning("make_truck: " + m)


def linear(hexc):
    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    return unreal.LinearColor(ch(int(hexc[0:2], 16)), ch(int(hexc[2:4], 16)), ch(int(hexc[4:6], 16)), 1)


class Mat:
    def __init__(self, name):
        path = f"{GAME}/{name}{V}"
        if eal.does_asset_exist(path):
            eal.delete_asset(path)
        self.m = at.create_asset(name + V, GAME, unreal.Material, unreal.MaterialFactoryNew())
        self.y = 0

    def node(self, cls, **props):
        self.y += 120
        e = mel.create_material_expression(self.m, getattr(unreal, "MaterialExpression" + cls), -600, self.y)
        for k, v in props.items():
            e.set_editor_property(k, v)
        return e

    def const(self, v):
        return self.node("Constant", r=v)

    def rgb(self, r, g, b):
        return self.node("Constant3Vector", constant=unreal.LinearColor(r, g, b, 1))

    def out(self, e, prop, pin=""):
        mel.connect_material_property(e, pin, prop)

    def mul(self, a, b):
        e = self.node("Multiply")
        mel.connect_material_expressions(a, "", e, "A")
        mel.connect_material_expressions(b, "", e, "B")
        return e

    def add(self, a, b):
        e = self.node("Add")
        mel.connect_material_expressions(a, "", e, "A")
        mel.connect_material_expressions(b, "", e, "B")
        return e

    def night(self):
        return self.node("CollectionParameter", collection=MPC, parameter_name="Night")

    def done(self):
        self.m.set_editor_property("used_with_nanite", True)  # (else the map check warns)
        mel.recompile_material(self.m)
        eal.save_loaded_asset(self.m)
        return self.m


def clear_coat(mt, rough, metal=0.0):
    # (the clear coat and its roughness left at the shading model's defaults, 1 and 0.1: Python does not reach those pins)
    mt.m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_CLEAR_COAT)
    mt.out(mt.const(metal), P.MP_METALLIC)
    mt.out(mt.const(rough), P.MP_ROUGHNESS)


# car paint: the colour under a clear coat, a little metallic flake
mt = Mat("M_TruckPaint")
mt.out(mt.node("VectorParameter", parameter_name="Color", default_value=unreal.LinearColor(.8, .82, .84, 1)), P.MP_BASE_COLOR)
clear_coat(mt, .35, metal=.15)
M_PAINT = mt.done()
mt = Mat("M_TruckLivery")  # the glTF's livery is alpha-blended over the body: where it is clear, the body's white
tex = mt.node("TextureSampleParameter2D", parameter_name="Livery", texture=unreal.load_asset("/Engine/EngineResources/WhiteSquareTexture"))
mix = mt.node("LinearInterpolate")
mel.connect_material_expressions(mt.node("VectorParameter", parameter_name="Body", default_value=unreal.LinearColor(.78, .8, .82, 1)), "", mix, "A")
mel.connect_material_expressions(tex, "RGB", mix, "B")
mel.connect_material_expressions(tex, "A", mix, "Alpha")
mt.out(mix, P.MP_BASE_COLOR)
clear_coat(mt, .35, metal=.15)  # (as the paint it lies on: else its white reads as a lighter board)
M_LIVERY = mt.done()
mt = Mat("M_TruckGlass")  # dark, mirror-smooth: the street and the sky in it
mt.out(mt.rgb(.006, .008, .01), P.MP_BASE_COLOR)
mt.out(mt.const(.02), P.MP_ROUGHNESS)
mt.out(mt.const(1.0), P.MP_SPECULAR)
M_GLASS = mt.done()
mt = Mat("M_TruckChrome")
mt.out(mt.rgb(.9, .9, .92), P.MP_BASE_COLOR)
mt.out(mt.const(1.0), P.MP_METALLIC)
mt.out(mt.const(.12), P.MP_ROUGHNESS)
M_CHROME = mt.done()
mt = Mat("M_TruckMetal")  # brushed steel and aluminium
mt.out(mt.rgb(.55, .57, .6), P.MP_BASE_COLOR)
mt.out(mt.const(1.0), P.MP_METALLIC)
mt.out(mt.const(.35), P.MP_ROUGHNESS)
M_METAL = mt.done()
mt = Mat("M_TruckRubber")
mt.out(mt.rgb(.018, .018, .02), P.MP_BASE_COLOR)
mt.out(mt.const(.88), P.MP_ROUGHNESS)
M_RUBBER = mt.done()
mt = Mat("M_TruckSolar")  # the roof's cells: deep blue glass
mt.out(mt.rgb(.006, .012, .045), P.MP_BASE_COLOR)
mt.out(mt.const(.4), P.MP_METALLIC)
mt.out(mt.const(.08), P.MP_ROUGHNESS)
M_SOLAR = mt.done()
# the lamps: emission in the scene's units (the day's exposure, EV 15, takes thousands to show)
mt = Mat("M_TruckLamp")  # headlamps: dim by day, bright at night
mt.out(mt.rgb(.85, .85, .82), P.MP_BASE_COLOR)
mt.out(mt.const(.1), P.MP_ROUGHNESS)
mt.out(mt.mul(mt.rgb(1.0, .95, .85), mt.add(mt.const(30.0), mt.mul(mt.night(), mt.const(400.0)))), P.MP_EMISSIVE_COLOR)
M_LAMP = mt.done()
mt = Mat("M_TruckTail")  # tail lamps: a glow at night, bright when braking
mt.out(mt.rgb(.5, .01, .01), P.MP_BASE_COLOR)
mt.out(mt.const(.15), P.MP_ROUGHNESS)
brake = mt.node("ScalarParameter", parameter_name="Brake", default_value=0.0)
mt.out(mt.mul(mt.rgb(1.0, .02, .01), mt.add(mt.mul(mt.night(), mt.const(60.0)), mt.mul(brake, mt.const(3000.0)))), P.MP_EMISSIVE_COLOR)
M_TAIL = mt.done()
mt = Mat("M_TruckAmber")
mt.out(mt.rgb(.9, .3, .01), P.MP_BASE_COLOR)
mt.out(mt.const(.15), P.MP_ROUGHNESS)
mt.out(mt.mul(mt.rgb(1.0, .35, .02), mt.mul(mt.night(), mt.const(20.0))), P.MP_EMISSIVE_COLOR)
M_AMBER = mt.done()
mt = Mat("M_TruckPlastic")  # the bumpers, the arches' liners, the handles: dark satin plastic
mt.out(mt.rgb(.025, .026, .028), P.MP_BASE_COLOR)
mt.out(mt.const(.55), P.MP_ROUGHNESS)
M_PLASTIC = mt.done()
mt = Mat("M_TruckChassis")  # under the body: black, rough
mt.out(mt.rgb(.012, .012, .013), P.MP_BASE_COLOR)
mt.out(mt.const(.8), P.MP_ROUGHNESS)
M_CHASSIS = mt.done()
mt = Mat("M_TruckGloss")  # the front's band, the trims: piano black under a clear coat
mt.out(mt.rgb(.006, .006, .007), P.MP_BASE_COLOR)
clear_coat(mt, .08)
M_GLOSS = mt.done()
mt = Mat("M_TruckPlate")  # the plates and the reversing lamps' lenses: white, a little rough
mt.out(mt.rgb(.8, .8, .78), P.MP_BASE_COLOR)
mt.out(mt.const(.35), P.MP_ROUGHNESS)
M_PLATE = mt.done()
say("materials")


def instance(name, parent, folder, vectors=None, textures=None):
    path = f"{folder}/{name}"
    mi = unreal.load_asset(path) if eal.does_asset_exist(path) else at.create_asset(name, folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mi.set_editor_property("parent", parent)
    for k, v in (vectors or {}).items():
        mel.set_material_instance_vector_parameter_value(mi, k, v)
    for k, v in (textures or {}).items():
        mel.set_material_instance_texture_parameter_value(mi, k, v)
    mel.update_material_instance(mi)
    eal.save_loaded_asset(mi)
    return mi


wheels = []
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for c in COLOURS:
    base = f"{GAME}/truck_{c}/truck_{c}"
    # the livery from its image (Import/livery/, electro-v2's truck_livery.py): the glTF's reimport keeps the old texture
    png = os.path.join(HERE, "Import", "livery", f"livery_{c}.png")
    if os.path.exists(png):
        t = unreal.AssetImportTask()
        t.filename, t.destination_path, t.destination_name = png, f"{base}/Textures", f"livery_{c}"
        t.automated, t.save, t.replace_existing = True, True, True
        at.import_asset_tasks([t])
    paint = instance(f"MI_paint_{c}", M_PAINT, base, {"Color": unreal.LinearColor(.78, .8, .82, 1)})
    accent = instance(f"MI_accent_{c}", M_PAINT, base, {"Color": linear(c)})
    livery = instance(f"MI_livery_{c}", M_LIVERY, base, textures={"Livery": unreal.load_asset(f"{base}/Textures/livery_{c}")})
    by_slot = {"trk_paint": paint, "trk_accent": accent, "trk_livery": livery, "trk_glass": M_GLASS, "trk_chrome": M_CHROME, "trk_metal": M_METAL,
               "trk_tyre": M_RUBBER, "trk_plastic": M_PLASTIC, "trk_chassis": M_CHASSIS, "trk_gloss": M_GLOSS, "trk_plate": M_PLATE, "trk_solar": M_SOLAR, "trk_lamp": M_LAMP, "trk_tail": M_TAIL, "trk_amber": M_AMBER}
    for n in ("electro_truck", "wheel_fl", "wheel_fr", "wheel_rl", "wheel_rr"):
        sm = unreal.load_asset(f"{base}/StaticMeshes/{n}")
        for i, slot in enumerate(sm.get_editor_property("static_materials")):
            m = by_slot.get(str(slot.get_editor_property("material_slot_name")))
            if m:
                sm.set_material(i, m)
        eal.save_loaded_asset(sm)
        if n.startswith("wheel"):
            wheels.append(sm)
say("meshes: %d wheels" % len(wheels))

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
fleet = next((a for a in eas.get_all_level_actors() if a.get_actor_label() == "Fleet"), None)
if not fleet:
    raise SystemExit("no Fleet actor (import_fleet.py)")
fleet.set_editor_property("truck_meshes", [unreal.load_asset(f"{GAME}/truck_{c}/truck_{c}/StaticMeshes/electro_truck") for c in COLOURS])
fleet.set_editor_property("wheel_meshes", wheels)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: the vans' bodies and %d wheels on the Fleet" % len(wheels))
