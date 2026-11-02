# U50.3b: the ELECTRO van made more real in Blender, from the web's own model (../electro-web/kafe/assets/cesium/
# truck_<colour>.glb: its domed glass cab, livery and wheels kept): every edge sharper than 30 degrees rounded off
# (bevel, 3 cm, four segments, the normals hardened and weighted: the flat panels stay flat, the edges catch the
# light as a made van's do), a light bar right across the front at the foot of the glass, slim headlamps low in
# the front panel's corners (a lit strip over two lenses, the indicator), wipers on the windscreen and door handles;
# at the back a rounded bumper with a step, upright lamp clusters, a third brake lamp, the doors' split, handles and
# hinges; on the box's sides the sliding door's edges and its rail's cover. The new
# parts take the model's own material slots (Unreal's materials go by those names, make_truck.py). Written as
# Import/van/truck_<colour>.glb for import_van.py; the .blend kept beside it for renders.
# Run: Blender --background --factory-startup --python Tools/van_improve.py -- <colour | index>
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(os.path.dirname(HERE), "electro-web", "kafe", "assets", "cesium")
OUT = os.path.join(HERE, "Import", "van")
colour = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "2c4ee0"
# "index": the web's main scene's van (kafe/assets/electro_truck.glb: the same body, its colour a mask and its lettering
# a layer per language, tinted on the page) written as Import/van/electro_truck.glb
NAME = "electro_truck" if colour == "index" else f"truck_{colour}"
SRC_FILE = os.path.join(os.path.dirname(SRC), "electro_truck.glb") if colour == "index" else os.path.join(SRC, f"truck_{colour}.glb")
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC_FILE)
body = bpy.data.objects["electro_truck"]
MAT = {m.name: m for m in bpy.data.materials}  # (the body's and the wheels': chrome is only on these)


def part(name, mat, size, loc, rot=(0, 0, 0), kind="box", radius=0.0, depth=0.0):
    """A box (size x y z) or a cylinder (radius, depth along x) in the body's own frame (metres; x forward, y left, z
    up, before its 1.25 scale), in one of its materials."""
    if kind == "box":
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        o = bpy.context.object
        o.scale = size
    else:
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth, rotation=(0, math.radians(90), 0))
        o = bpy.context.object
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    o.name = name
    o.location = loc
    o.rotation_euler = rot
    o.data.materials.clear()
    o.data.materials.append(MAT[mat])
    o.parent = body
    o.matrix_parent_inverse.identity()
    return o


# ---- the nose made again: the web model's front under the glass was slabs put together. Its faces there go (but the
# glass), and in their place one rounded piece: the front's upright corners 30 cm round, its top edge meeting the glass
# 10 cm round, the foot 6 cm, the wheel arch cut out; a bumper following its plan, a gloss panel with the badge, a light
# bar under the glass, slim headlamps, indicators, the plate
import bmesh

NX0, NX1, NZ0, NZ1, NY = 0.95, 2.49, 0.30, 1.068, 0.88
bm = bmesh.new()
bm.from_mesh(body.data)
keep = [i for i, m in enumerate(body.data.materials) if m.name in ("trk_glass", "trk_livery", "trk_livery_col")]  # (the cab door's logo stays)
gone = [f for f in bm.faces if f.material_index not in keep and f.calc_center_median().x > NX0 and f.calc_center_median().z < NZ1]
# the rear's thin tail bars, its indicators and plate, the bumper and the underbody's tail (the doors' livery and the
# box's paint stay)
names = [m.name for m in body.data.materials]
for f in bm.faces:
    c, m = f.calc_center_median(), names[f.material_index]
    if f in gone:
        continue
    if m == "trk_tail" or (m in ("trk_amber", "trk_plate") and c.x < -2.3) or (m in ("trk_plastic", "trk_chassis", "trk_gloss") and c.x < -2.0 and c.z < 0.62):
        gone.append(f)
bmesh.ops.delete(bm, geom=gone, context="FACES")
bm.to_mesh(body.data)
bm.free()


def rounded(name, mat, x0, x1, y, z0, z1, corner, top, foot, arch=True, back=False):
    """A box x0-x1, -y..y, z0-z1 in the body's frame, its front (back: rear) upright edges rounded by corner, the top
    edge there by top, the foot by foot; the front wheel's arch cut out."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x0 if v.co.x < 0 else x1
        v.co.y = -y if v.co.y < 0 else y
        v.co.z = z0 if v.co.z < 0 else z1
    front = (lambda e: all(v.co.x < x0 + 1e-4 for v in e.verts)) if back else (lambda e: all(v.co.x > x1 - 1e-4 for v in e.verts))
    upright = [e for e in bm.edges if front(e) and abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-4]
    bmesh.ops.bevel(bm, geom=upright, offset=corner, segments=10, profile=0.5, affect="EDGES", clamp_overlap=True)
    for width, zv in ((top, z1), (foot, z0)):
        if width <= 0:
            continue
        near = (lambda v: v.co.x < x0 + corner + 1e-3) if back else (lambda v: v.co.x > x1 - corner - 1e-3)
        edges = [e for e in bm.edges if all(abs(v.co.z - zv) < 1e-4 and near(v) for v in e.verts)]
        bmesh.ops.bevel(bm, geom=edges, offset=width, segments=6, profile=0.5, affect="EDGES", clamp_overlap=True)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(MAT[mat])
    if arch:
        bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.47, depth=2.4, location=(1.84, 0, 0.36), rotation=(math.radians(90), 0, 0))
        cyl = bpy.context.object
        m = o.modifiers.new("arch", "BOOLEAN")
        m.operation, m.object, m.solver = "DIFFERENCE", cyl, "EXACT"
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier="arch")
        bpy.data.objects.remove(cyl)
    o.parent = body
    o.matrix_parent_inverse.identity()
    return o


parts = [rounded("nose", "trk_paint", NX0, NX1, NY, 0.46, NZ1, 0.30, 0.10, 0.0),
         rounded("bumper", "trk_plastic", 1.95, NX1 + 0.025, NY + 0.012, NZ0, 0.47, 0.31, 0.03, 0.04)]
FX = NX1  # the nose's face
parts.append(part("panel", "trk_gloss", (0.02, 1.10, 0.36), (FX + 0.004, 0, 0.80)))
parts.append(part("bar_led", "trk_lamp", (0.012, 1.10, 0.018), (FX + 0.006, 0, 1.025)))
for s in (-1.0, 1.0):
    parts.append(part("lamp", "trk_lamp", (0.01, 0.30, 0.03), (FX + 0.016, s * 0.36, 0.93)))
    parts.append(part("lamp_lower", "trk_lamp", (0.01, 0.16, 0.014), (FX + 0.016, s * 0.44, 0.88)))
    parts.append(part("indicator", "trk_amber", (0.01, 0.05, 0.03), (FX + 0.016, s * 0.53, 0.93)))
    parts.append(part("wiper", "trk_gloss", (0.014, 0.50, 0.012), (2.492, s * 0.33, 1.115), rot=(math.radians(s * 4), 0, 0)))
    for hx in (1.02, 0.42):
        parts.append(part("handle", "trk_plastic", (0.16, 0.012, 0.028), (hx, s * 0.886, 1.22)))
parts.append(part("plate", "trk_plate", (0.006, 0.52, 0.11), (NX1 + 0.04, 0, 0.385)))

# ---- the rear: a bumper rounded at its corners with a step in the middle, upright lamp clusters in the corners (the
# tail lamp over the indicator over the reversing lamp over a reflector, the red turning round onto the side), a third
# brake lamp on top, the doors' split, handles and hinges, the plate and its lamp
RX = -2.452  # the rear face
parts.append(rounded("rear_bumper", "trk_plastic", RX - 0.075, -2.02, NY + 0.012, NZ0, 0.56, 0.12, 0.03, 0.04, arch=False, back=True))
parts.append(part("step", "trk_gloss", (0.11, 0.86, 0.025), (RX - 0.05, 0, 0.565)))
for s in (-1.0, 1.0):
    y = s * 0.80
    parts.append(part("tail_housing", "trk_gloss", (0.035, 0.15, 0.66), (RX - 0.012, y, 0.97)))
    parts.append(part("tail", "trk_tail", (0.012, 0.13, 0.25), (RX - 0.031, y, 1.155)))
    parts.append(part("tail_side", "trk_tail", (0.06, 0.012, 0.25), (RX + 0.03, s * (NY + 0.006), 1.155)))
    parts.append(part("tail_indicator", "trk_amber", (0.012, 0.13, 0.12), (RX - 0.031, y, 0.96)))
    parts.append(part("tail_reverse", "trk_plate", (0.012, 0.13, 0.09), (RX - 0.031, y, 0.84)))  # (clear, unlit: not reversing)
    parts.append(part("tail_reflector", "trk_tail", (0.012, 0.13, 0.05), (RX - 0.031, y, 0.70)))
    parts.append(part("door_handle", "trk_chrome", (0.02, 0.022, 0.16), (RX - 0.016, s * 0.06, 1.27)))
    for hz in (0.82, 1.52, 2.14):
        parts.append(part("hinge", "trk_gloss", (0.03, 0.05, 0.09), (RX - 0.012, s * 0.86, hz)))
    # the sliding door's edges (narrow dark gaps) and the cover of its rail along the back of the box
    for gx in (0.70, -0.62):
        parts.append(part("door_gap", "trk_gloss", (0.008, 0.006, 1.62), (gx, s * (NY + 0.012), 1.42)))
    parts.append(part("rail_cover", "trk_gloss", (1.36, 0.022, 0.035), (-1.30, s * (NY + 0.014), 2.05)))
parts.append(part("door_split", "trk_gloss", (0.006, 0.008, 1.72), (RX - 0.004, 0, 1.43)))
parts.append(part("brake_third", "trk_tail", (0.02, 0.36, 0.03), (RX - 0.012, 0, 2.31)))
parts.append(part("plate_rear", "trk_plate", (0.006, 0.52, 0.11), (RX - 0.082, 0, 0.43)))
parts.append(part("plate_lamp", "trk_lamp", (0.01, 0.08, 0.012), (RX - 0.085, 0, 0.495)))
# the badge: a disc on the panel showing the atlas's round logo (u 0.498-0.613, v 0.601-0.757)
bpy.ops.mesh.primitive_circle_add(vertices=48, radius=0.075, fill_type="NGON", location=(FX + 0.016, 0, 0.80), rotation=(0, math.radians(90), 0))
badge = bpy.context.object
bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)
badge.data.materials.append(MAT["trk_livery"])
uv = badge.data.uv_layers.get("UVMap") or badge.data.uv_layers.new(name="UVMap")  # (the body's layer's name: joined into it)
for loop in badge.data.loops:
    co = badge.data.vertices[loop.vertex_index].co
    # the logo's circle in the atlas: centre u 0.5555, v 0.679 (from the top), radius 0.0574 across and 0.078 down
    # (2048 x 1536); seen from the front +y is to the right; Blender's v runs up
    uv.data[loop.index].uv = (0.5555 + 0.0574 * co.y / 0.075, 1 - (0.679 - 0.078 * co.z / 0.075))
badge.parent = body
badge.matrix_parent_inverse.identity()
parts.append(badge)
if "trk_livery_col" in MAT:  # the main scene's: under the lettering its colour layer, the same disc a hair behind
    col = badge.copy()
    col.data = badge.data.copy()
    col.data.materials[0] = MAT["trk_livery_col"]
    col.location.x -= 0.001
    bpy.context.scene.collection.objects.link(col)
    parts.append(col)
for o in parts:  # the model's colour is its vertex colour times the material's: the new parts' white
    if "Color" not in o.data.color_attributes:
        col = o.data.color_attributes.new("Color", "BYTE_COLOR", "CORNER")
        for d in col.data:
            d.color = (1, 1, 1, 1)
    o.select_set(True)
bpy.context.view_layer.objects.active = body
body.select_set(True)
bpy.ops.object.join()
body = bpy.context.object

# every edge sharper than 30 degrees rounded, the normals hardened and weighted
bpy.ops.object.shade_smooth()
bev = body.modifiers.new("bevel", "BEVEL")
bev.limit_method = "ANGLE"
bev.angle_limit = math.radians(30)
bev.width = 0.024  # (3 cm after the 1.25 scale: the body's corners as a made van's)
bev.segments = 4
bev.harden_normals = True
bev.use_clamp_overlap = True
wn = body.modifiers.new("normals", "WEIGHTED_NORMAL")
wn.keep_sharp = True

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f"{NAME}.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, f"{NAME}.glb"), export_format="GLB", export_apply=True)
print("VAN_IMPROVE", colour, len(parts), "parts")
