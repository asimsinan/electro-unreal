# U53.7: Epic's City Sample Vehicles (Fab, free; Content/CitySampleVehicles, git-ignored: their licence is for Unreal
# products only, never the web) in place of make_street.py's boxy cars, parked and moving. Each model's whole car with
# its wheels and glass (SM_veh*_<model>_LOD: three levels of detail, not Nanite: thousands of them, instanced), in
# Istanbul's colours: a paint instance per model and colour (its own paint's parent, the BaseColor set; the pack's
# "Paint Variation" off, which takes the colour from a lookup by the vehicle's own data: black on our instances) in
# /Game/Street/Cars, on the slot veh_carPaint (ElectroInstanceSet.Paint, AElectroTraffic.Paints). Their glass is
# translucent (windows, lamp lenses): made opaque here (dark windows, tinted lenses, the pack's M_Veh_Opaque), so the
# whole car is Nanite (turned on in the meshes): 65,000 parked cars translucent and not Nanite cost 300 ms a frame. Turkey's cars are
# mostly white, then grey, silver and black; the taxis yellow. Their origin is at the middle (ours was at the rear):
# AElectroTraffic reads where the rear is from the bounds; the parked ones are moved here.
# The level's "Street" actor keeps its places for the parked cars (whatever model stood there before: its rear stays);
# the "Traffic" actor gets the new kinds. Nothing else is touched (import_street.py would rebuild everything).
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_vehicles.py
import json
import os

import unreal

CSV = "/Game/CitySampleVehicles"
GAME = "/Game/Street/Cars"
OLD = ("sedan", "hatch", "suv", "taxi", "van")  # make_street.py's parked cars
CULL = float(os.environ.get("CAR_CULL", "60000"))  # cm: no car drawn further away (65,000 parked over 1.5 km: 10 ms a frame)


def mesh(n):
    kind = body(n)
    return unreal.load_asset(f"{CSV}/vehicle{n}_{kind}/Mesh/SM_veh{kind}_vehicle{n}_LOD")


import sys  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vehicle_kinds import ACCENT, CARS, COLOURS, PARKED, SHARE, TRAFFIC, body  # noqa: E402,F401

mel = unreal.MaterialEditingLibrary
at = unreal.AssetToolsHelpers.get_asset_tools()


def say(m):
    unreal.log_warning("import_vehicles: " + m)


def paint(n, colour):
    sm = mesh(n)
    base = next((m.get_editor_property("material_interface") for m in sm.get_editor_property("static_materials")
                 if str(m.get_editor_property("material_slot_name")) == "veh_carPaint"), None)
    if not base:
        return None
    name = f"MI_car{n}_{colour}"
    mi = unreal.load_asset(f"{GAME}/{name}") if unreal.EditorAssetLibrary.does_asset_exist(f"{GAME}/{name}") else \
        at.create_asset(name, GAME, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, base)
    r, g, b = COLOURS[colour]
    mel.set_material_instance_vector_parameter_value(mi, "BaseColor", unreal.LinearColor(r, g, b, 0))
    mel.set_material_instance_static_switch_parameter_value(mi, "Paint Variation", False)
    unreal.EditorAssetLibrary.save_loaded_asset(mi)
    return mi


# the glass, opaque: slot -> (name, tint)
GLASS = {"veh_window": ("win", (.012, .013, .015)), "veh_windshield": ("win", (.012, .013, .015)),
         "veh_glass": ("lens", (.35, .35, .36)), "veh_glass_inner": ("lens", (.35, .35, .36)),
         "veh_glass_red": ("red", (.22, .005, .005)), "veh_glass_red_inner": ("red", (.22, .005, .005)),
         "veh_glass_amber": ("amber", (.4, .13, .0)), "veh_glass_amber_inner": ("amber", (.4, .13, .0))}


def opaque(name, tint):
    path = f"{GAME}/MI_glass_{name}"
    mi = unreal.load_asset(path) if unreal.EditorAssetLibrary.does_asset_exist(path) else \
        at.create_asset(f"MI_glass_{name}", GAME, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, unreal.load_asset(CSV + "/Material/MI/MI_Veh_GlassDarkOpaque"))
    mel.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(*tint, 0))
    unreal.EditorAssetLibrary.save_loaded_asset(mi)
    return mi


OPAQUE = {}
for slot, (name, tint) in GLASS.items():
    OPAQUE[slot] = OPAQUE.get(name) or opaque(name, tint)
    OPAQUE[name] = OPAQUE[slot]
OVERRIDES = {unreal.Name(k): v for k, v in OPAQUE.items() if k in GLASS}

# U53.8: Turkish number plates (make_plates.py's atlas: 56 plates, the last row of 8 Istanbul's taxis) in place of the
# pack's Californian ones, on the slot veh_licensePlate: M_PlateTR finds the plate face in the pack's UVs (each plate
# in a UDIM tile of its own, its face the tile's top half) and puts a plate of the atlas there, one per car
# (PerInstanceRandom); the instance MI_plate_taxi takes the taxis' row.
PLATE_SLOT = "veh_licensePlate"
IMPORT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "street")


def plate_textures():
    out = {}
    for f, normal in (("plates_tr", False), ("plates_tr_n", True)):
        t = unreal.AssetImportTask()
        t.filename, t.destination_path, t.automated, t.save, t.replace_existing = os.path.join(IMPORT, f + ".png"), GAME, True, True, True
        at.import_asset_tasks([t])
        tx = unreal.load_asset(f"{GAME}/{f}")
        if normal:
            tx.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
            tx.set_editor_property("srgb", False)
        unreal.EditorAssetLibrary.save_loaded_asset(tx)
        out[f] = tx
    return out


def plate_material():
    tx = plate_textures()
    path = f"{GAME}/M_PlateTR"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    m = at.create_asset("M_PlateTR", GAME, unreal.Material, unreal.MaterialFactoryNew())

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

    uv = node("TextureCoordinate", -1200, 0)
    rnd = node("PerInstanceRandom", -1200, 150)
    taxi = node("ScalarParameter", -1200, 250, parameter_name="Taxi", default_value=0.0)
    cell = custom("""
float2 L = frac(UV);
float i = Taxi > 0.5 ? 56.0 + min(floor(R * 8.0), 7.0) : min(floor(R * 56.0), 55.0);
float col = fmod(i, 8.0), row = floor(i / 8.0);
return float3((col + L.x) / 8.0, (row + saturate(L.y * 2.0)) / 8.0, L.y < 0.5 ? 1.0 : 0.0);
""", [("UV", uv, ""), ("R", rnd, ""), ("Taxi", taxi, "")], -950, 0)
    auv = node("ComponentMask", -700, 0, r=True, g=True, b=False, a=False)
    mel.connect_material_expressions(cell, "", auv, "")
    face = node("ComponentMask", -700, 200, r=False, g=False, b=True, a=False)
    mel.connect_material_expressions(cell, "", face, "")
    c = node("TextureSample", -500, -100, texture=tx["plates_tr"], sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    mel.connect_material_expressions(auv, "", c, "UVs")
    n = node("TextureSample", -500, 250, texture=tx["plates_tr_n"], sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
    mel.connect_material_expressions(auv, "", n, "UVs")
    col = node("LinearInterpolate", -200, -100)  # the plate's back and edges (the tile's lower half): painted steel
    mel.connect_material_expressions(node("Constant3Vector", -400, -250, constant=unreal.LinearColor(.18, .18, .18, 1)), "", col, "A")
    mel.connect_material_expressions(c, "RGB", col, "B")
    mel.connect_material_expressions(face, "", col, "Alpha")
    mel.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    nr = node("LinearInterpolate", -200, 250)
    mel.connect_material_expressions(node("Constant3Vector", -400, 400, constant=unreal.LinearColor(0, 0, 1, 1)), "", nr, "A")
    mel.connect_material_expressions(n, "RGB", nr, "B")
    mel.connect_material_expressions(face, "", nr, "Alpha")
    mel.connect_material_property(nr, "", unreal.MaterialProperty.MP_NORMAL)
    mel.connect_material_property(node("Constant", -200, 450, r=.38), "", unreal.MaterialProperty.MP_ROUGHNESS)
    m.set_editor_property("used_with_nanite", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(m)
    unreal.EditorAssetLibrary.save_loaded_asset(m)
    mis = {}
    for name, tv in (("MI_plate_tr", 0.0), ("MI_plate_taxi", 1.0)):
        mp = f"{GAME}/{name}"
        mi = unreal.load_asset(mp) if unreal.EditorAssetLibrary.does_asset_exist(mp) else \
            at.create_asset(name, GAME, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        mel.set_material_instance_parent(mi, m)
        mel.set_material_instance_scalar_parameter_value(mi, "Taxi", tv)
        unreal.EditorAssetLibrary.save_loaded_asset(mi)
        mis[name] = mi
    return mis


PLATES = plate_material()
PLATE = {False: PLATES["MI_plate_tr"], True: PLATES["MI_plate_taxi"]}


def nanite(sm):
    ns = sm.get_editor_property("nanite_settings")
    if not ns.get_editor_property("enabled"):
        ns.set_editor_property("enabled", True)
        sm.set_editor_property("nanite_settings", ns)
        if not unreal.EditorAssetLibrary.save_loaded_asset(sm, False):
            say("could not save " + sm.get_path_name())
    if not sm.get_editor_property("nanite_settings").get_editor_property("enabled"):
        say("Nanite did not take on " + sm.get_name())


MI = {(n, c): paint(n, c) for n, c, _ in TRAFFIC + PARKED}
for n in {n for n, _, _ in TRAFFIC + PARKED}:
    nanite(mesh(n))
say("paints: %d, Nanite on %d models" % (len(MI), len({n for n, _, _ in TRAFFIC + PARKED})))

unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
actors = {a.get_actor_label(): a for a in eas.get_all_level_actors()}
st, tr = actors.get("Street"), actors.get("Traffic")
if not st or not tr:
    raise SystemExit("import_vehicles: no Street or Traffic actor (import_street.py)")

# U53.8: the parked cars as park_cars.py lays them out (along the kerbs at their own lengths, about half the kerb, on the
# slope); it needs the models' bounds, written here (run this, then park_cars.py, then this again on a first run)
BOUNDS = os.path.join(IMPORT, "car_bounds.json")
json.dump({n: [*(lambda b: (b.min.x, b.min.y, b.min.z, b.max.x, b.max.y, b.max.z))(mesh(n).get_bounding_box())]
           for n in {n for n, _, _ in TRAFFIC + PARKED}}, open(BOUNDS, "w"), indent=1)
LAYOUT = os.path.join(IMPORT, "parked_cars.json")
if not os.path.exists(LAYOUT):
    raise SystemExit("import_vehicles: no " + LAYOUT + " (Tools/park_cars.py)")
keep = [s for s in st.get_editor_property("sets") if not (s.get_editor_property("mesh") and (
    s.get_editor_property("mesh").get_name() in OLD or s.get_editor_property("mesh").get_path_name().startswith(CSV)))]
parked = json.load(open(LAYOUT))
by = {}
for n, c, x, y, z, yaw, pitch in parked:
    by.setdefault((n, c), []).append(unreal.Transform(unreal.Vector(x, y, z), unreal.Rotator(0, pitch, yaw), unreal.Vector(1, 1, 1)))
for (n, c), ts in by.items():
    s = unreal.ElectroInstanceSet()
    s.set_editor_property("mesh", mesh(n))
    s.set_editor_property("transforms", ts)
    if MI.get((n, c)):
        s.set_editor_property("paint", MI[(n, c)])
        s.set_editor_property("paint_slot", "veh_carPaint")
    s.set_editor_property("overrides", {**OVERRIDES, unreal.Name(PLATE_SLOT): PLATE[c == "taxi"]})
    s.set_editor_property("cull_distance", CULL)
    keep.append(s)
st.set_editor_property("sets", keep)

tr.set_editor_property("kinds", [mesh(n) for n, _, _ in TRAFFIC])
tr.set_editor_property("paints", [MI.get((n, c)) for n, c, _ in TRAFFIC])
tr.set_editor_property("weights", [float(w) for _, _, w in TRAFFIC])
tr.set_editor_property("overrides", OVERRIDES)
tr.set_editor_property("plates", [PLATE[c == "taxi"] for _, c, _ in TRAFFIC])
tr.set_editor_property("plate_slot", PLATE_SLOT)
tr.set_editor_property("cull_distance", CULL)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: %d parked in %d kinds, traffic %d kinds" % (len(parked), len(by), len(TRAFFIC)))
