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
import math
import os
import zlib

import unreal

CSV = "/Game/CitySampleVehicles"
GAME = "/Game/Street/Cars"
OLD = ("sedan", "hatch", "suv", "taxi", "van")  # make_street.py's parked cars
CULL = float(os.environ.get("CAR_CULL", "60000"))  # cm: no car drawn further away (65,000 parked over 1.5 km: 10 ms a frame)


def mesh(n):
    kind = "Van" if n in ("01", "09") else "Bus" if n == "10" else "Truck" if n == "04" else "Car"
    folder = {"Van": "Van", "Bus": "Bus", "Truck": "Truck", "Car": "Car"}[kind]
    return unreal.load_asset(f"{CSV}/vehicle{n}_{folder}/Mesh/SM_veh{kind}_vehicle{n}_LOD")


# linear BaseColor (the pack's own grey is 0.2-0.3)
COLOURS = {"white": (.78, .78, .76), "silver": (.42, .43, .44), "grey": (.11, .11, .115), "black": (.012, .012, .013),
           "blue": (.02, .05, .17), "red": (.32, .02, .02), "beige": (.38, .31, .22), "taxi": (.75, .5, .0), "bus": (.7, .7, .68)}
SHARE = {"white": 42, "silver": 14, "grey": 16, "black": 14, "blue": 5, "red": 5, "beige": 4}
ACCENT = ("blue", "red", "beige")
# model: (share of the private cars, a body: car / van / bus)
CARS = {"02": 22, "03": 14, "05": 22, "06": 10, "12": 10, "13": 10}  # (vehicle07 has no whole-car mesh)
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


def nanite(sm):
    ns = sm.get_editor_property("nanite_settings")
    if not ns.get_editor_property("enabled"):
        ns.set_editor_property("enabled", True)
        sm.set_editor_property("nanite_settings", ns)
        if not unreal.EditorAssetLibrary.save_loaded_asset(sm, False):
            say("could not save " + sm.get_path_name())
    if not sm.get_editor_property("nanite_settings").get_editor_property("enabled"):
        say("Nanite did not take on " + sm.get_name())


# the kinds: (model, colour, weight); each private model in white, silver or grey, black and one accent colour
def kinds(taxi, vans, bus):
    out = []
    for i, (n, w) in enumerate(CARS.items()):
        cols = ("white", "silver" if i % 2 else "grey", "black", ACCENT[i % 3])
        tot = sum(SHARE[c] for c in cols)
        out += [(n, c, w * SHARE[c] / tot) for c in cols]
    out += [("03", "taxi", taxi), ("01", "white", vans * .65), ("09", "white", vans * .35), ("04", "white", vans * .25)]
    if bus:
        out.append(("10", "bus", bus))
    return out


TRAFFIC = kinds(taxi=22.0, vans=12.0, bus=4.0)  # Istanbul's streets: many taxis and vans (the private cars' shares add to 88)
PARKED = kinds(taxi=7.0, vans=12.0, bus=0.0)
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

# the parked cars' rears (the slot's start, along the kerb) from whatever stands there now
rears, keep = [], []
for s in st.get_editor_property("sets"):
    m = s.get_editor_property("mesh")
    if m and (m.get_name() in OLD or m.get_path_name().startswith(CSV)):
        x0 = min(m.get_bounding_box().min.x, 0.0)
        for t in s.get_editor_property("transforms"):
            yaw = t.rotation.rotator().yaw
            f = unreal.Vector(math.cos(math.radians(yaw)), math.sin(math.radians(yaw)), 0)
            rears.append((t.translation + f * x0, yaw))
    else:
        keep.append(s)
rears.sort(key=lambda r: (round(r[0].x), round(r[0].y)))
tot = sum(w for _, _, w in PARKED)
by = {}
for i, (p, yaw) in enumerate(rears):
    pick = (zlib.crc32(f"park:{i}".encode()) & 0xffffff) / 0xffffff * tot
    for n, c, w in PARKED:
        pick -= w
        if pick <= 0:
            break
    sm = mesh(n)
    f = unreal.Vector(math.cos(math.radians(yaw)), math.sin(math.radians(yaw)), 0)
    loc = p - f * min(sm.get_bounding_box().min.x, 0.0)
    by.setdefault((n, c), []).append(unreal.Transform(loc, unreal.Rotator(0, 0, yaw), unreal.Vector(1, 1, 1)))
for (n, c), ts in by.items():
    s = unreal.ElectroInstanceSet()
    s.set_editor_property("mesh", mesh(n))
    s.set_editor_property("transforms", ts)
    if MI.get((n, c)):
        s.set_editor_property("paint", MI[(n, c)])
        s.set_editor_property("paint_slot", "veh_carPaint")
    s.set_editor_property("overrides", OVERRIDES)
    s.set_editor_property("cull_distance", CULL)
    keep.append(s)
st.set_editor_property("sets", keep)

tr.set_editor_property("kinds", [mesh(n) for n, _, _ in TRAFFIC])
tr.set_editor_property("paints", [MI.get((n, c)) for n, c, _ in TRAFFIC])
tr.set_editor_property("weights", [float(w) for _, _, w in TRAFFIC])
tr.set_editor_property("overrides", OVERRIDES)
tr.set_editor_property("cull_distance", CULL)
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: %d parked in %d kinds, traffic %d kinds" % (len(rears), len(by), len(TRAFFIC)))
