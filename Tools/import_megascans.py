# U50.2b: the Quixel Megascans items (Import/megascans, made by prep_megascans.py) into the city, after
# import_street.py:
#   - the street's benches, bins and bollard rows (the "Street" actor) become the scanned wooden bench, trash can and
#     metal bollards
#   - a scanned metal planter beside every other bench, 1.35 m along it, on one side
#   - manhole covers in the lanes, one every 55 m along each, three kinds, any turn
#   - graffiti on one in five of the plain (shopless) ground floors facing a street (the city builder's "plain"
#     walls): a tag (0.5-2 m) between the door and the windows; the 4 m murals fit no ground floor (not used)
# in one instanced actor ("Megascans"), drawn to 600 m; and the scanned plaster in the façades' maps (make_facade_tex.py),
# the scanned asphalt and pavement on the city's surfaces (prep_surfaces.py).
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_megascans.py
import hashlib
import json
import math
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "Import", "megascans")
GAME = "/Game/Megascans"
at = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary


def say(m):
    unreal.log_warning("import_megascans: " + m)


def h(i, salt):
    return int(hashlib.md5(f"{salt}{i}".encode()).hexdigest()[:8], 16)


NAMES = ["bench", "bin", "bollards", "planter", "manhole_1", "manhole_2", "manhole_3"] + [f"graffiti_{i}" for i in range(1, 6)]
tasks = []
for n in NAMES:
    if not eal.does_directory_exist(f"{GAME}/{n}") or not eal.list_assets(f"{GAME}/{n}"):
        t = unreal.AssetImportTask()
        t.filename, t.destination_path, t.automated, t.save, t.replace_existing = os.path.join(SRC, n + ".gltf"), f"{GAME}/{n}", True, True, True
        tasks.append(t)
at.import_asset_tasks(tasks)

mel = unreal.MaterialEditingLibrary


def sheet_master(name, with_relief):
    """The sheets' material: the colour with its alpha cutting the shape out (masked, two-sided); with_relief: the
    normal map and the roughness from a map's green channel, otherwise rough .8."""
    path = f"{GAME}/{name}"
    if eal.does_asset_exist(path):
        return unreal.load_asset(path)
    m = at.create_asset(name, GAME, unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    m.set_editor_property("two_sided", True)
    col = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -600, 0)
    col.set_editor_property("parameter_name", "Color")
    mel.connect_material_property(col, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(col, "A", unreal.MaterialProperty.MP_OPACITY_MASK)
    if with_relief:
        nm = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -600, 300)
        nm.set_editor_property("parameter_name", "Normal")
        nm.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL)
        nm.set_editor_property("texture", unreal.load_asset("/Engine/EngineMaterials/FlatNormal"))
        mel.connect_material_property(nm, "RGB", unreal.MaterialProperty.MP_NORMAL)
        r = mel.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -600, 600)
        r.set_editor_property("parameter_name", "Rough")
        # masks (the maps are TC_MASKS) and a linear default: Linear Color with the engine's sRGB default did not compile,
        # and the covers showed the default material
        r.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
        r.set_editor_property("texture", unreal.load_asset(f"{GAME}/manhole_1/manhole_1/Textures/manhole_1_R"))
        mel.connect_material_property(r, "G", unreal.MaterialProperty.MP_ROUGHNESS)
    else:
        k = mel.create_material_expression(m, unreal.MaterialExpressionConstant, -300, 300)
        k.set_editor_property("r", .8)
        mel.connect_material_property(k, "", unreal.MaterialProperty.MP_ROUGHNESS)
    m.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(m)
    eal.save_loaded_asset(m)
    return m


def texture(n, suffix, srgb, normal=False):
    t = unreal.load_asset(f"{GAME}/{n}/{n}/Textures/{n}_{suffix}")
    if t:
        t.set_editor_property("srgb", srgb)
        if normal:
            t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        elif not srgb:
            t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        eal.save_loaded_asset(t)
    return t


SHEETS = {"M_Graffiti": sheet_master("M_Graffiti", False), "M_Manhole": sheet_master("M_Manhole", True)}

# the façades' maps again (make_facade_tex.py: the walls' plaster from the scans), over the city's own (/Game/City/Fac:
# its façade instances keep pointing at them)
FAC = os.path.join(HERE, "Import", "facades")
tasks = []
for f in sorted(os.listdir(FAC)):
    if f.endswith(".png"):
        t = unreal.AssetImportTask()
        t.filename, t.destination_path, t.automated, t.save, t.replace_existing = os.path.join(FAC, f), "/Game/City/Fac", True, True, True
        tasks.append(t)
at.import_asset_tasks(tasks)
for f in sorted(os.listdir(FAC)):
    tx = unreal.load_asset(f"/Game/City/Fac/{f[:-4]}") if f.endswith(".png") else None
    if tx and not f.endswith("_color.png"):
        tx.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP if f.endswith("_normal.png") else unreal.TextureCompressionSettings.TC_MASKS)
        tx.set_editor_property("srgb", False)
        eal.save_loaded_asset(tx)
# the asphalt and the pavements (prep_surfaces.py) on the city's surface instances; their brightness: the scans are
# already the surfaces' own (the earlier photographs were lighter)
SURF = os.path.join(SRC, "surf")
tasks = []
for f in sorted(os.listdir(SURF)):
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.automated, t.save, t.replace_existing = os.path.join(SURF, f), GAME + "/Surf", True, True, True
    tasks.append(t)
at.import_asset_tasks(tasks)
for surface, bright in (("asphalt", 1.0), ("paving", .9)):
    mi = unreal.load_asset(f"/Game/City/MI3/MI_{surface}")
    if not mi:
        say("no MI_" + surface)
        continue
    for prm, kind in (("Color", "color"), ("Normal", "normal"), ("Rough", "rough")):
        tx = unreal.load_asset(f"{GAME}/Surf/{surface}_{kind}")
        if kind != "color":
            tx.set_editor_property("srgb", False)
            tx.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP if kind == "normal" else unreal.TextureCompressionSettings.TC_MASKS)
            eal.save_loaded_asset(tx)
        mel.set_material_instance_texture_parameter_value(mi, prm, tx)
    mel.set_material_instance_scalar_parameter_value(mi, "Bright", bright)
    eal.save_loaded_asset(mi)
say("façades and surfaces: the scans")
SM = {}
for n in NAMES:
    sm = next((a for a in (unreal.load_asset(p) for p in eal.list_assets(f"{GAME}/{n}", recursive=True)) if isinstance(a, unreal.StaticMesh)), None)
    if not sm:
        say("no mesh for " + n)
        continue
    ns = sm.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", n in ("bench", "bin", "bollards", "planter"))  # the flat sheets: two triangles, masked
    if n in ("bench", "bin", "bollards", "planter"):  # the collision from every triangle (the walking body)
        ns.set_editor_property("fallback_target", unreal.NaniteFallbackTarget.PERCENT_TRIANGLES)
        ns.set_editor_property("fallback_percent_triangles", 1.0)
    sm.set_editor_property("nanite_settings", ns)
    if n.startswith(("graffiti", "manhole")):  # the sheet's own instance of the masked material
        relief = n.startswith("manhole")
        mi_path = f"{GAME}/{n}/MI_{n}"
        mi = unreal.load_asset(mi_path) if eal.does_asset_exist(mi_path) else at.create_asset(
            f"MI_{n}", f"{GAME}/{n}", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        mi.set_editor_property("parent", SHEETS["M_Manhole" if relief else "M_Graffiti"])
        mel.set_material_instance_texture_parameter_value(mi, "Color", texture(n, "C", True))
        if relief:
            mel.set_material_instance_texture_parameter_value(mi, "Normal", texture(n, "N", False, True))
            mel.set_material_instance_texture_parameter_value(mi, "Rough", texture(n, "R", False))
        eal.save_loaded_asset(mi)
        sm.set_material(0, mi)
    bs = sm.get_editor_property("body_setup")
    if bs:
        bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
    eal.save_loaded_asset(sm)
    SM[n] = sm
say("meshes: %s" % sorted(SM))

street = json.load(open(os.path.join(HERE, "Import", "istanbul", "street.json")))
sets = {}


def add(kind, x, y, z, yaw):
    sets.setdefault(kind, []).append(unreal.Transform(unreal.Vector(x, y, z), unreal.Rotator(0, 0, yaw), unreal.Vector(1, 1, 1)))


# the planters beside the benches: a bench's length runs along its model's y, in the world (sin yaw, -cos yaw)
for i, (x, y, z, yaw, kind) in enumerate(street["furniture"]):
    if kind == "bench" and h(i, "planter") % 2 == 0:
        side = 1 if h(i, "side") % 2 else -1
        r = math.radians(yaw)
        add("planter", x + side * 135 * math.sin(r), y - side * 135 * math.cos(r), z, h(i, "pturn") % 360)
# the manholes along the lanes
for li, lane in enumerate(street["lanes"]):
    p = lane["p"]
    pts = [(p[k], p[k + 1], p[k + 2]) for k in range(0, len(p) - 2, 3)]
    gap, step = 2000 + h(li, "mh0") % 3500, 5500  # cm: the first after 20-55 m, then every 55 m
    for a, b in zip(pts, pts[1:]):
        seg = math.dist(a[:2], b[:2])
        while gap <= seg and seg > 0:
            f = gap / seg
            k = h(li * 1000 + int(gap), "mh")
            add(f"manhole_{k % 3 + 1}", a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f, k % 360)
            gap += step
        gap -= seg
# the graffiti on the plain ground floors facing a street (the city builder's "plain": the wall's foot, its middle 2 cm
# out, the way it faces; its length, where its 4 m pattern starts, which pattern), one wall in five: a tag between the
# door and the windows (make_facade_tex.py: ground_a's solid wall 1.46 m wide round 0.14 of the bay, ground_b's 2.66 m
# round its edge), 50-90 cm over the pavement in front of it
segs = {}  # the pavements' pieces in 10 m cells: the ground before a wall on a slope (the wall's foot is the building's
#            lowest)
for w in street["walks"]:
    p = w["p"]
    pts = [(p[k], p[k + 1], p[k + 2]) for k in range(0, len(p) - 2, 3)]
    for q0, q1 in zip(pts, pts[1:]):
        for c in {(int(q0[0] // 1000), int(q0[1] // 1000)), (int(q1[0] // 1000), int(q1[1] // 1000)),
                  (int((q0[0] + q1[0]) // 2000), int((q0[1] + q1[1]) // 2000))}:
            segs.setdefault(c, []).append((q0, q1))


def pavement(x, y):
    """The pavement's height nearest (x, y) within 6 m, on its pieces (not only their points)."""
    best, d2 = None, 600.0 ** 2
    cx, cy = int(x // 1000), int(y // 1000)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            for q0, q1 in segs.get((cx + i, cy + j), ()):
                vx, vy = q1[0] - q0[0], q1[1] - q0[1]
                ll = vx * vx + vy * vy
                f = 0.0 if ll == 0 else max(0.0, min(1.0, ((x - q0[0]) * vx + (y - q0[1]) * vy) / ll))
                px, py = q0[0] + f * vx, q0[1] + f * vy
                d = (px - x) ** 2 + (py - y) ** 2
                if d < d2:
                    best, d2 = q0[2] + f * (q1[2] - q0[2]), d
    return best


TAG = {"graffiti_3": 1.0, "graffiti_4": 1.0, "graffiti_5": 2.0}  # m wide
for i, (x, y, z, yaw, (L, start, plain_b)) in enumerate(street.get("plain", [])):
    if h(i, "graffiti") % 5:
        continue
    k = h(i, "gkind")
    gap, centre = (2.66, 0.0) if plain_b else (1.46, .14)
    kinds = [n for n, w in TAG.items() if w <= gap - .2]
    kind = kinds[k % len(kinds)]
    w = TAG[kind]
    spots = [s for s in (4 * (n + centre) - start for n in range(-1, int(L / 4) + 2)) if w / 2 + .1 <= s <= L - w / 2 - .1]
    if not spots:
        continue
    s = spots[(k >> 4) % len(spots)]
    r = math.radians(yaw)
    gx, gy = x + (s - L / 2) * 100 * math.sin(r), y - (s - L / 2) * 100 * math.cos(r)  # along the wall from its start
    g = pavement(gx + math.cos(r) * 120, gy + math.sin(r) * 120)
    add(kind, gx, gy, (g if g is not None and abs(g - z) < 500 else z) + 50 + (k >> 8) % 40, yaw)

eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
lev = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
lev.load_level("/Game/Maps/Istanbul")
swapped = 0
for a in eas.get_all_level_actors():
    if a.get_actor_label() == "Megascans":
        eas.destroy_actor(a)
    elif a.get_actor_label() == "Street":  # the benches and bins: the scans
        arr = []
        for s in a.get_editor_property("sets"):
            name = s.get_editor_property("mesh").get_name() if s.get_editor_property("mesh") else ""
            if name in ("bench", "bin", "bollards") and name in SM and s.get_editor_property("mesh") != SM[name]:
                s.set_editor_property("mesh", SM[name])
                swapped += len(s.get_editor_property("transforms"))
            elif name in ("bench", "bin", "bollards") and s.get_editor_property("mesh") == SM.get(name):
                swapped += len(s.get_editor_property("transforms"))
            arr.append(s)
        a.set_editor_property("sets", arr)
ms = eas.spawn_actor_from_class(unreal.ElectroInstances, unreal.Vector(0, 0, 0))
ms.set_actor_label("Megascans")
arr = []
for kind, ts in sets.items():
    if kind in SM:
        s = unreal.ElectroInstanceSet()
        s.set_editor_property("mesh", SM[kind])
        s.set_editor_property("transforms", ts)
        s.set_editor_property("solid", not kind.startswith(("graffiti", "manhole")))  # the sheets: no shadow, no collision
        if kind.startswith("graffiti"):  # stood 60 cm over the pavement in front, traced in play
            s.set_editor_property("ground_up", 60.0)
        arr.append(s)
ms.set_editor_property("cull_distance", 60000.0)
ms.set_editor_property("sets", arr)
lev.save_current_level()
say("level saved: %d benches, bins and bollard rows scanned; %s" % (swapped, {k: len(v) for k, v in sets.items()}))
