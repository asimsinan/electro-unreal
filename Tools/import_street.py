# U50.2b: the street's life into the level (after import_city.py, import_foliage.py, import_landmarks.py):
#   - the models of make_street.py (Nanite) with one master material: colour (or, for the car paint, a colour per car
#     from a palette of Istanbul's car colours by the instance's random number), metal, roughness, and light that
#     glows at night (MPC_World Night: head and tail lamps, the taxi's sign, the mosques floodlit)
#   - placed from Import/istanbul/street.json (the city builder): parked cars, roof and wall clutter, benches, bins,
#     bollards in one instanced actor ("Street"); the lanes and walks copied to Content/Data/street.json for the
#     moving traffic (AElectroTraffic) and the crowd (AElectroCrowd, Quaternius' characters, CC0)
#   - the boats (AElectroBoats): ferries between the piers, freighters through the Bosphorus, fishing boats, and the
#     Taksim-Tünel tram on İstiklal (Import/street/tram.json)
#   - the time of day (AElectroDayNight), the sounds (make_sounds.py): the city everywhere, the sea along the shore, the
#     ferry's horn
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_street.py
import json
import math
import os
import shutil
import struct
import zlib

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ST = os.path.join(HERE, "Import", "street")
GAME = "/Game/Street"
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
V = "1"  # material version
LON0, LAT0 = 28.95, 41.05
KY = 6371000 * math.pi / 180
KX = KY * math.cos(math.radians(LAT0))


def say(m):
    unreal.log_warning("import_street: " + m)


def ue(lon, lat, z=0.0):
    return unreal.Vector((lon - LON0) * KX * 100, -(lat - LAT0) * KY * 100, z * 100)


def import_files(files, dest, options=None):
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        t.filename, t.destination_path, t.automated, t.save, t.replace_existing = f, dest, True, True, True
        if options:
            t.options = options
        tasks.append(t)
    at.import_asset_tasks(tasks)


def png(path, rgb):
    """A one-row PNG (the car palette), written without a library."""
    raw = b"".join(b"\x00" + bytes(c for px in rgb for c in px) for _ in range(1))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)  # noqa: E731
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", len(rgb), 1, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


# ---- the car palette: Turkey's cars are mostly white, then grey, silver and black (16 entries, by share)
os.makedirs(os.path.join(ST, "tex"), exist_ok=True)
PAL = [(236, 236, 234)] * 5 + [(168, 172, 178)] * 3 + [(98, 102, 108)] * 2 + [(22, 24, 28)] * 3 + [(32, 50, 96), (150, 26, 24), (186, 172, 148)]
png(os.path.join(ST, "tex", "car_palette.png"), PAL)
import_files([os.path.join(ST, "tex", "car_palette.png")], GAME + "/Tex")
pal = unreal.load_asset(GAME + "/Tex/car_palette")
pal.set_editor_property("filter", unreal.TextureFilter.TF_NEAREST)
pal.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_VECTOR_DISPLACEMENTMAP)
pal.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
eal.save_loaded_asset(pal)
MPC = unreal.load_asset("/Game/MPC_World")


# ---- the master: Color or the palette (UsePalette), Metallic, Roughness; Emissive x (Day + Night x NightGlow)
def master(name, two_sided):
    path = f"{GAME}/{name}"
    if eal.does_asset_exist(path):
        return unreal.load_asset(path)
    m = at.create_asset(name, GAME, unreal.Material, unreal.MaterialFactoryNew())

    def param(cls, pname, x, y, default):
        e = mel.create_material_expression(m, cls, x, y)
        e.set_editor_property("parameter_name", pname)
        e.set_editor_property("default_value", default)
        return e

    col = param(unreal.MaterialExpressionVectorParameter, "Color", -900, -300, unreal.LinearColor(.5, .5, .5, 1))
    rnd = mel.create_material_expression(m, unreal.MaterialExpressionPerInstanceRandom, -1100, -100)
    half = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -1100, 0)
    half.set_editor_property("r", .5)
    uv = mel.create_material_expression(m, unreal.MaterialExpressionAppendVector, -950, -60)
    mel.connect_material_expressions(rnd, "", uv, "A")
    mel.connect_material_expressions(half, "", uv, "B")
    ps = mel.create_material_expression(m, unreal.MaterialExpressionTextureSample, -800, -100)
    ps.set_editor_property("texture", pal)
    mel.connect_material_expressions(uv, "", ps, "UVs")
    use = param(unreal.MaterialExpressionScalarParameter, "UsePalette", -800, 100, 0.0)
    lerp = mel.create_material_expression(m, unreal.MaterialExpressionLinearInterpolate, -500, -200)
    mel.connect_material_expressions(col, "", lerp, "A")
    mel.connect_material_expressions(ps, "RGB", lerp, "B")
    mel.connect_material_expressions(use, "", lerp, "Alpha")
    mel.connect_material_property(lerp, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(param(unreal.MaterialExpressionScalarParameter, "Metallic", -500, 50, 0.0), "", unreal.MaterialProperty.MP_METALLIC)
    mel.connect_material_property(param(unreal.MaterialExpressionScalarParameter, "Roughness", -500, 150, .5), "", unreal.MaterialProperty.MP_ROUGHNESS)
    emi = param(unreal.MaterialExpressionVectorParameter, "Emissive", -900, 300, unreal.LinearColor(0, 0, 0, 1))
    day = param(unreal.MaterialExpressionScalarParameter, "Day", -900, 450, 0.0)
    ng = param(unreal.MaterialExpressionScalarParameter, "NightGlow", -900, 550, 0.0)
    night = mel.create_material_expression(m, unreal.MaterialExpressionCollectionParameter, -900, 650)
    night.set_editor_property("collection", MPC)
    night.set_editor_property("parameter_name", "Night")
    nm = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -700, 600)
    mel.connect_material_expressions(night, "", nm, "A")
    mel.connect_material_expressions(ng, "", nm, "B")
    add = mel.create_material_expression(m, unreal.MaterialExpressionAdd, -550, 500)
    mel.connect_material_expressions(day, "", add, "A")
    mel.connect_material_expressions(nm, "", add, "B")
    em = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -400, 350)
    mel.connect_material_expressions(emi, "", em, "A")
    mel.connect_material_expressions(add, "", em, "B")
    mel.connect_material_property(em, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    m.set_editor_property("two_sided", two_sided)
    m.set_editor_property("used_with_nanite", True)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


M1, M2 = master("M_Street" + V, False), master("M_Street2S" + V, True)
WARM = (1.0, .78, .5)
# slot: colour, metallic, roughness, (emissive colour, by day, at night), two-sided, palette
SLOTS = {
    "paint": ((.5, .5, .5), .5, .32, None, False, True), "paint_taxi": ((.85, .58, .02), .3, .35, None, False, False),
    "glass": ((.015, .02, .025), 0, .05, None, False, False), "rubber": ((.02, .02, .02), 0, .9, None, False, False),
    "rim": ((.55, .56, .58), 1, .35, None, False, False), "under": ((.02, .02, .02), 0, 1, None, False, False),
    "lamp_front": ((.9, .9, .85), 0, .2, ((1, .95, .82), 0, 40), False, False), "lamp_rear": ((.4, .02, .02), 0, .3, ((1, .04, .02), .3, 25), False, False),
    "trim": ((.03, .03, .03), .3, .5, None, False, False), "plate": ((.85, .85, .85), 0, .5, None, False, False),
    "sign": ((.95, .9, .7), 0, .4, ((1, .9, .6), 0, 20), False, False), "bus_white": ((.8, .8, .78), .2, .4, None, False, False),
    "tram_red": ((.42, .03, .02), .1, .4, None, False, False),
    "dish": ((.75, .75, .74), .2, .5, None, True, False), "metal_grey": ((.45, .46, .48), .8, .5, None, True, False),
    "solar_frame": ((.6, .6, .62), .8, .4, None, False, False), "solar_glass": ((.02, .03, .08), 0, .08, None, False, False),
    "tank_white": ((.8, .8, .78), 0, .5, None, False, False), "brick": ((.35, .13, .08), 0, .9, None, False, False),
    "concrete": ((.5, .49, .47), 0, .9, None, False, False), "ac_body": ((.8, .8, .78), 0, .5, None, False, False),
    "dark_metal": ((.05, .05, .05), .6, .5, None, False, False), "ac_grille": ((.15, .15, .15), .3, .6, None, False, False),
    "wood": ((.3, .17, .08), 0, .7, None, False, False), "cast_iron": ((.03, .03, .035), .6, .6, None, False, False),
    "bin_green": ((.05, .15, .08), .4, .5, None, False, False),
    "hull_white": ((.82, .82, .8), 0, .5, None, False, False), "hull_band": ((.25, .03, .02), 0, .6, None, False, False),
    "hull_bottom": ((.15, .03, .02), 0, .7, None, False, False), "deck": ((.3, .22, .15), 0, .8, None, False, False),
    "funnel": ((.82, .82, .8), 0, .5, None, False, False), "funnel_top": ((.02, .02, .02), 0, .6, None, False, False),
    "buoy": ((.9, .3, .05), 0, .6, None, False, False), "rail": ((.8, .8, .8), .5, .4, None, False, False),
    "ship_hull": ((.08, .15, .3), 0, .6, None, False, False), "hatch": ((.35, .05, .04), 0, .6, None, False, False),
    "crane": ((.75, .6, .1), 0, .5, None, False, False), "funnel_ship": ((.7, .2, .05), 0, .5, None, False, False),
    "boat_hull": ((.85, .85, .8), 0, .5, None, False, False), "boat_band": ((.1, .3, .6), 0, .5, None, False, False),
    "boat_house": ((.85, .85, .8), 0, .5, None, False, False),
    # the balconies (U53.4): the slab's concrete and its tiled floor, the painted steel railing, the parapet's plaster,
    # the closing-in's aluminium
    "slab": ((.55, .53, .5), 0, .9, None, False, False), "slab_top": ((.42, .36, .3), 0, .7, None, False, False),
    "railing": ((.03, .03, .035), .5, .45, None, False, False), "parapet": ((.66, .62, .55), 0, .92, None, False, False),
    "alu": ((.7, .71, .73), .9, .35, None, False, False),
}
MI = {}
for slot, (rgb, metal, rough, glow, two, use_pal) in SLOTS.items():
    path = f"{GAME}/MI/MI_{slot}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    mi = at.create_asset(f"MI_{slot}", GAME + "/MI", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mi.set_editor_property("parent", M2 if two else M1)
    mel.set_material_instance_vector_parameter_value(mi, "Color", unreal.LinearColor(*rgb, 1))
    mel.set_material_instance_scalar_parameter_value(mi, "Metallic", metal)
    mel.set_material_instance_scalar_parameter_value(mi, "Roughness", rough)
    mel.set_material_instance_scalar_parameter_value(mi, "UsePalette", 1.0 if use_pal else 0.0)
    if glow:
        mel.set_material_instance_vector_parameter_value(mi, "Emissive", unreal.LinearColor(*glow[0], 1))
        mel.set_material_instance_scalar_parameter_value(mi, "Day", glow[1])
        mel.set_material_instance_scalar_parameter_value(mi, "NightGlow", glow[2])
    eal.save_loaded_asset(mi)
    MI[slot] = mi
say("materials: %d" % len(MI))

# the mosques and Galata floodlit at night: their stone glows a little, warm
STONE = {"stone_mosque": ((.64, .61, .55), .5), "stone_ochre": ((.62, .42, .30), .5), "stone_galata": ((.40, .36, .31), .6), "plaster_white": ((.8, .78, .74), .4)}
for name, (rgb, k) in STONE.items():
    mi = unreal.load_asset(f"/Game/Landmarks/MI/MI_{name}")
    if mi:
        mi.set_editor_property("parent", M1)
        mel.set_material_instance_vector_parameter_value(mi, "Color", unreal.LinearColor(*rgb, 1))
        mel.set_material_instance_scalar_parameter_value(mi, "Roughness", .85)
        mel.set_material_instance_vector_parameter_value(mi, "Emissive", unreal.LinearColor(*[c * w for c, w in zip(rgb, WARM)], 1))
        mel.set_material_instance_scalar_parameter_value(mi, "NightGlow", k)
        eal.save_loaded_asset(mi)

# the city's edge at night: its plain walls (vertex colour, no texture) get lit windows from the world position, about
# one in three of the 3 x 3 m cells, a window in the middle of each (M_FarNight; MI_far_wall moved onto it)
FN = GAME + "/M_FarNight" + V
if not eal.does_asset_exist(FN):
    m = at.create_asset("M_FarNight" + V, GAME, unreal.Material, unreal.MaterialFactoryNew())
    vc = mel.create_material_expression(m, unreal.MaterialExpressionVertexColor, -600, -200)
    k = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -600, -50)
    k.set_editor_property("r", .85)
    mul = mel.create_material_expression(m, unreal.MaterialExpressionMultiply, -350, -150)
    mel.connect_material_expressions(vc, "", mul, "A")
    mel.connect_material_expressions(k, "", mul, "B")
    mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_BASE_COLOR)
    r = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -350, 50)
    r.set_editor_property("r", .9)
    mel.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    wp = mel.create_material_expression(m, unreal.MaterialExpressionWorldPosition, -600, 200)
    nt = mel.create_material_expression(m, unreal.MaterialExpressionCollectionParameter, -600, 300)
    nt.set_editor_property("collection", MPC)
    nt.set_editor_property("parameter_name", "Night")
    cu = mel.create_material_expression(m, unreal.MaterialExpressionCustom, -300, 250)
    cu.set_editor_property("code", "float3 c = floor(WP / 300.0); float h = frac(sin(dot(c, float3(12.9898, 78.233, 37.719))) * 43758.5453);"
                           " float2 f = frac(float2(WP.x + WP.y, WP.z) / 300.0); float win = step(0.3, f.x) * step(f.x, 0.7) * step(0.35, f.y) * step(f.y, 0.75);"
                           " return step(0.66, h) * win * Night * float3(1.0, 0.72, 0.42) * 6.0;")
    cu.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    ins = []
    for nm in ("WP", "Night"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", nm)
        ins.append(ci)
    cu.set_editor_property("inputs", ins)
    mel.connect_material_expressions(wp, "", cu, "WP")
    mel.connect_material_expressions(nt, "", cu, "Night")
    mel.connect_material_property(cu, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    m.set_editor_property("used_with_nanite", True)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
fw = unreal.load_asset("/Game/City/MI3/MI_far_wall")
if fw:
    fw.set_editor_property("parent", unreal.load_asset(FN))
    eal.save_loaded_asset(fw)

# ---- the models
NAMES = ["sedan", "taxi", "hatch", "suv", "van", "bus", "tram", "dish", "solar", "antenna", "chimney", "ac_roof", "ac", "bench", "bin",
         "bollards", "ferry", "ship", "boat", "balcony_bar", "balcony_wall", "balcony_glass"]
import_files([os.path.join(ST, n + ".gltf") for n in NAMES], GAME)


def mesh(folder, name):
    for p in (f"{folder}/{name}/StaticMeshes/{name}", f"{folder}/{name}"):
        a = unreal.load_asset(p)
        if isinstance(a, unreal.StaticMesh):
            return a
    return None


SM = {}
for n in NAMES:
    sm = mesh(GAME, n)
    for i, slot in enumerate(sm.get_editor_property("static_materials")):
        k = str(slot.get_editor_property("material_slot_name"))
        if k in MI:
            sm.set_material(i, MI[k])
    ns = sm.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", n not in ("antenna",))  # thin wires stay plain meshes
    sm.set_editor_property("nanite_settings", ns)
    eal.save_loaded_asset(sm)
    SM[n] = sm
say("models: %d" % len(SM))

# ---- the people: Quaternius' characters (CC0, ../electro-web/3dmodels), four men and four women in everyday clothes,
# each joined into one skinned mesh with its walk by prep_people.py (Import/people/*.glb)
PEOPLE = os.path.join(HERE, "Import", "people")
bodies, walks = [], []
for f in sorted(os.listdir(PEOPLE)):
    if not f.endswith(".glb"):
        continue
    dest = "/Game/Pedestrians/" + f[:-4]
    if not eal.does_directory_exist(dest) or not eal.list_assets(dest):
        import_files([os.path.join(PEOPLE, f)], dest)
    sk, walk = None, None
    for p in eal.list_assets(dest, recursive=True):
        a = unreal.load_asset(p)
        if isinstance(a, unreal.SkeletalMesh):
            sk = a
        elif isinstance(a, unreal.AnimSequence):  # the walk, the only animation kept (named <file>_Anim)
            walk = a
    if sk and walk:
        bodies.append(sk)
        walks.append(walk)
say("people: %d bodies with a walk" % len(bodies))

# the left-overs of earlier imports: the four-part people (before prep_people.py) and the hard-hat workers
for old in ["/Game/People"] + [f"/Game/Pedestrians/{n}" for n in ("M_Worker", "F_Worker")]:
    if eal.does_directory_exist(old):
        eal.delete_directory(old)

# ---- the player's body (prep_people.py: Import/player/Player.glb) at fixed names for the walking camera (C++)
PL = os.path.join(HERE, "Import", "player", "Player.glb")
if os.path.exists(PL):
    if eal.does_directory_exist("/Game/Player"):
        eal.delete_directory("/Game/Player")
    import_files([PL], "/Game/Player/Import")
    found = {}
    for p in eal.list_assets("/Game/Player/Import", recursive=True):
        a = unreal.load_asset(p)
        if isinstance(a, unreal.SkeletalMesh):
            found["SK_Player"] = p
        elif isinstance(a, unreal.AnimSequence):
            for k in ("idle", "walk", "run"):
                if k in a.get_name().lower():
                    found["A_" + k.capitalize()] = p
    for name, p in found.items():
        eal.rename_asset(p.split(".")[0], "/Game/Player/" + name)
    say("player: %s" % sorted(found))

# ---- the loading screen's picture (Import/ui/loading.png: Beyoğlu and the Bosphorus at night from the game, 2,560 px)
LOADING = os.path.join(HERE, "Import", "ui", "loading.png")
if os.path.exists(LOADING):
    for old in ("/Game/UI/T_Loading", "/Game/UI/loading"):
        if eal.does_asset_exist(old):
            eal.delete_asset(old)
    import_files([LOADING], "/Game/UI")
    eal.rename_asset("/Game/UI/loading", "/Game/UI/T_Loading")
    tl = unreal.load_asset("/Game/UI/T_Loading")
    tl.set_editor_property("never_stream", True)
    tl.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
    eal.save_loaded_asset(tl)

# ---- the 2D map (make_map.py): /Game/Map/T_Map, whole (never streamed), clamped; its corners for the game
MAPD = os.path.join(HERE, "Import", "map")
if os.path.exists(os.path.join(MAPD, "istanbul_map.png")):
    for old in ("/Game/Map/T_Map", "/Game/Map/istanbul_map"):
        if eal.does_asset_exist(old):
            eal.delete_asset(old)
    import_files([os.path.join(MAPD, "istanbul_map.png")], "/Game/Map")
    eal.rename_asset("/Game/Map/istanbul_map", "/Game/Map/T_Map")
    tm = unreal.load_asset("/Game/Map/T_Map")
    tm.set_editor_property("never_stream", True)
    tm.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
    tm.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
    tm.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
    eal.save_loaded_asset(tm)
    os.makedirs(os.path.join(HERE, "Content", "Data"), exist_ok=True)
    shutil.copy(os.path.join(MAPD, "map.json"), os.path.join(HERE, "Content", "Data", "map.json"))
    say("map imported")

# ---- the level
CITY = os.path.join(HERE, "Import", "istanbul")
street = json.load(open(os.path.join(CITY, "street.json")))
os.makedirs(os.path.join(HERE, "Content", "Data"), exist_ok=True)  # the lanes and walks, read by the game at start
json.dump({"lanes": street["lanes"], "walks": street["walks"]}, open(os.path.join(HERE, "Content", "Data", "street.json"), "w"), separators=(",", ":"))
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
LABELS = ("Street", "Traffic", "Crowd", "Boats", "DayNight", "CitySound")
for a in eas.get_all_level_actors():
    if a.get_actor_label() in LABELS or a.get_actor_label().startswith("SeaSound"):
        eas.destroy_actor(a)


def h(i, salt):
    return zlib.crc32(f"{salt}:{i}".encode()) & 0xffffffff


sets = {}


def add(kind, x, y, z, yaw):
    sets.setdefault(kind, []).append(unreal.Transform(unreal.Vector(x, y, z), unreal.Rotator(0, 0, yaw), unreal.Vector(1, 1, 1)))


PARK = [("sedan", 36), ("hatch", 30), ("suv", 14), ("taxi", 8), ("van", 12)]  # parked: fewer taxis than on the move
for i, (x, y, z, yaw, _) in enumerate(street["parked"]):
    r = h(i, "park") % 100
    for kind, share in PARK:
        r -= share
        if r < 0:
            break
    add(kind, x, y, z, yaw)
for i, (x, y, z, yaw, kind) in enumerate(street["roof"]):
    if kind == "dish":  # towards Türksat (42° E): south-south-east, bearing about 160°
        yaw = 70 + h(i, "dish") % 16 - 8
    elif kind == "solar":  # the panels to the south
        yaw = 90 + h(i, "solar") % 30 - 15
    add(kind, x, y, z, yaw)
for x, y, z, yaw, kind in street["wall"] + street["furniture"]:
    add(kind, x, y, z, yaw)
st = eas.spawn_actor_from_class(unreal.ElectroInstances, unreal.Vector(0, 0, 0))
st.set_actor_label("Street")
arr = []
for kind, ts in sets.items():
    s = unreal.ElectroInstanceSet()
    s.set_editor_property("mesh", SM[kind])
    s.set_editor_property("transforms", ts)
    arr.append(s)
st.set_editor_property("cull_distance", 150000.0)
st.set_editor_property("sets", arr)
say("street: %s" % {k: len(v) for k, v in sets.items()})

tr = eas.spawn_actor_from_class(unreal.ElectroTraffic, unreal.Vector(0, 0, 0))
tr.set_actor_label("Traffic")
tr.set_editor_property("kinds", [SM[k] for k in ("sedan", "hatch", "suv", "taxi", "van", "bus")])
tr.set_editor_property("weights", [30.0, 24.0, 12.0, 18.0, 10.0, 4.0])  # Istanbul's streets: many taxis and dolmuş vans

cr = eas.spawn_actor_from_class(unreal.ElectroCrowd, unreal.Vector(0, 0, 0))
cr.set_actor_label("Crowd")
cr.set_editor_property("bodies", bodies)
cr.set_editor_property("walk_anims", walks)


# the boats: piers (lon, lat) a little off the quays, routes of Şehir Hatları; ferries' waterline 2.6 m over the keel
def wpt(lon, lat, z):
    return ue(lon, lat, z)


PIER = {"karakoy": (28.9765, 41.0215), "kadikoy": (29.0195, 40.9935), "eminonu": (28.9735, 41.0185), "uskudar": (29.0110, 41.0262),
        "besiktas": (29.0062, 41.0398), "kabatas": (28.9965, 41.0328)}
FERRY = [("karakoy", "kadikoy", [(28.990, 41.010)]), ("eminonu", "uskudar", [(28.992, 41.0215)]), ("besiktas", "uskudar", [(29.010, 41.034)]),
         ("kabatas", "kadikoy", [(29.003, 41.012)]), ("besiktas", "kadikoy", [(29.008, 41.025), (29.012, 41.006)])]
routes = []
for a_, b_, via in FERRY:
    r = unreal.ElectroBoatRoute()
    r.set_editor_property("mesh", SM["ferry"])
    r.set_editor_property("points", [wpt(*PIER[a_], -2.6)] + [wpt(lo, la, -2.6) for lo, la in via] + [wpt(*PIER[b_], -2.6)])
    r.set_editor_property("speed", 650.0)  # about 13 knots
    r.set_editor_property("dwell", 120.0)
    r.set_editor_property("count", 2)
    routes.append(r)
BOSPHORUS = [(29.000, 40.985), (28.999, 41.015), (29.004, 41.030), (29.018, 41.042), (29.034, 41.0455), (29.043, 41.060), (29.052, 41.075),
             (29.056, 41.090), (29.060, 41.110)]
for pts, cnt in ((BOSPHORUS, 2), (list(reversed(BOSPHORUS)), 2)):
    r = unreal.ElectroBoatRoute()
    r.set_editor_property("mesh", SM["ship"])
    r.set_editor_property("points", [wpt(lo, la, -7.5) for lo, la in pts])
    r.set_editor_property("speed", 450.0)
    r.set_editor_property("count", cnt)
    r.set_editor_property("shuttle", False)
    routes.append(r)
for lo, la in ((28.9790, 41.0228), (29.0275, 41.0475), (29.0300, 41.0485), (29.0145, 41.0300), (29.0410, 41.0610), (28.9718, 41.0200)):
    r = unreal.ElectroBoatRoute()  # fishing boats moored off the quays
    r.set_editor_property("mesh", SM["boat"])
    r.set_editor_property("points", [wpt(lo, la, -.5)])
    r.set_editor_property("speed", 0.0)
    routes.append(r)
tram = json.load(open(os.path.join(ST, "tram.json")))
r = unreal.ElectroBoatRoute()  # the Taksim-Tünel tram along İstiklal, 3 m/s, a minute at each end
r.set_editor_property("mesh", SM["tram"])
r.set_editor_property("points", [unreal.Vector(*p) for p in tram])
r.set_editor_property("speed", 300.0)
r.set_editor_property("dwell", 60.0)
r.set_editor_property("count", 2)
r.set_editor_property("rock", False)
r.set_editor_property("follow_z", True)
routes.append(r)
bo = eas.spawn_actor_from_class(unreal.ElectroBoats, unreal.Vector(0, 0, 0))
bo.set_actor_label("Boats")
bo.set_editor_property("routes", routes)

# ---- the sounds
SND = os.path.join(HERE, "Import", "sound")
import_files([os.path.join(SND, f + ".wav") for f in ("city", "sea", "horn")], "/Game/Sound")
snd = {n: unreal.load_asset(f"/Game/Sound/{n}") for n in ("city", "sea", "horn")}
for n in ("city", "sea"):
    snd[n].set_editor_property("looping", True)
    eal.save_loaded_asset(snd[n])


def attenuation(name, inner, falloff):
    path = f"/Game/Sound/{name}"
    if eal.does_asset_exist(path):
        eal.delete_asset(path)
    a = at.create_asset(name, "/Game/Sound", unreal.SoundAttenuation, unreal.SoundAttenuationFactory())
    s = a.get_editor_property("attenuation")
    s.set_editor_property("attenuation_shape_extents", unreal.Vector(inner, 0, 0))
    s.set_editor_property("falloff_distance", falloff)
    a.set_editor_property("attenuation", s)
    eal.save_loaded_asset(a)
    return a


snd["horn"].set_editor_property("attenuation_settings", attenuation("ATT_Horn", 30000.0, 300000.0))
eal.save_loaded_asset(snd["horn"])
bo.set_editor_property("horn", snd["horn"])
city = eas.spawn_actor_from_class(unreal.AmbientSound, unreal.Vector(0, 0, 0))
city.set_actor_label("CitySound")
ac = city.get_component_by_class(unreal.AudioComponent)
ac.set_editor_property("sound", snd["city"])
ac.set_editor_property("allow_spatialization", False)
ac.set_editor_property("volume_multiplier", .35)
sea_att = attenuation("ATT_Sea", 2000.0, 6000.0)  # the water heard on the shore only: full within 20 m, gone at 80 m (U62.4)
for i, p in enumerate(json.load(open(os.path.join(ST, "coast.json")))):  # make_coast.py: one place every 120 m of shore
    a = eas.spawn_actor_from_class(unreal.AmbientSound, unreal.Vector(*p))
    a.set_actor_label(f"SeaSound{i}")
    a.set_folder_path("Sound")
    c = a.get_component_by_class(unreal.AudioComponent)
    c.set_editor_property("sound", snd["sea"])
    c.set_editor_property("attenuation_settings", sea_att)
    c.set_editor_property("volume_multiplier", .35)

# ---- the time of day
dn = eas.spawn_actor_from_class(unreal.ElectroDayNight, unreal.Vector(0, 0, 0))
dn.set_actor_label("DayNight")
for a in eas.get_all_level_actors():
    if isinstance(a, unreal.DirectionalLight):
        dn.set_editor_property("sun", a)
    elif isinstance(a, unreal.SkyLight):
        dn.set_editor_property("sky", a)
    elif isinstance(a, unreal.PostProcessVolume):
        dn.set_editor_property("post", a)
    elif a.get_actor_label() == "Props":
        dn.set_editor_property("props", a)
dn.set_editor_property("params", MPC)
dn.set_editor_property("lamp_mesh", unreal.load_asset("/Game/City/Props/lamp/StaticMeshes/lamp") or unreal.load_asset("/Game/City/Props/lamp"))
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
say("level saved: %d routes, traffic, crowd, day and night, sounds" % len(routes))
