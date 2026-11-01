# U50.3: an electric vehicles' DC fast charger for the plan's stations (Open Charge Map's places, AElectroFleet puts one
# unit for each of a place's stations): a concrete plinth, a white body with rounded edges (1.9 m high, 72 cm wide),
# a dark glass front with a screen and a lit stripe, a lit band under a dark cap, and a holster on each side with its
# gun and a cable hanging in a loop to the foot; two yellow bollards before it. No maker's marks. Its frame: the front facing +x, up +z, metres, the
# origin on the ground under its middle. Written as Import/charger/charger.glb with the materials ch_plinth, ch_body,
# ch_glass, ch_screen, ch_light, ch_trim, ch_cable, ch_bollard (import_charger.py dresses them in Unreal).
# Run: Blender --background --factory-startup --python Tools/make_charger.py
import os

import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "charger")
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
MATS = {}


def mat(name, rgb, rough=0.5, metal=0.0, emit=0.0):
    if name not in MATS:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*rgb, 1)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        if emit:
            b.inputs["Emission Color"].default_value = (*rgb, 1)
            b.inputs["Emission Strength"].default_value = emit
        MATS[name] = m
    return MATS[name]


PARTS = []


def box(name, m, size, loc, bevel=0.0, seg=3):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    o = bpy.context.object
    o.name = name
    o.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if bevel:
        b = o.modifiers.new("round", "BEVEL")
        b.width, b.segments = bevel, seg
        b.limit_method = "ANGLE"
    o.data.materials.append(m)
    PARTS.append(o)
    return o


PLINTH = mat("ch_plinth", (0.42, 0.41, 0.39), 0.9)
BODY = mat("ch_body", (0.86, 0.87, 0.88), 0.3)
GLASS = mat("ch_glass", (0.01, 0.012, 0.015), 0.05)
SCREEN = mat("ch_screen", (0.15, 0.75, 0.6), 0.2, emit=2.0)
LIGHT = mat("ch_light", (0.1, 0.9, 0.45), 0.2, emit=4.0)
TRIM = mat("ch_trim", (0.06, 0.065, 0.07), 0.5)
CABLE = mat("ch_cable", (0.02, 0.02, 0.022), 0.6)

box("plinth", PLINTH, (0.6, 0.95, 0.12), (0, 0, 0.06), bevel=0.015)
box("body", BODY, (0.42, 0.72, 1.70), (0, 0, 0.12 + 0.85), bevel=0.05, seg=5)
box("front", GLASS, (0.012, 0.60, 1.25), (0.212, 0, 1.12), bevel=0.02)
box("screen", SCREEN, (0.006, 0.38, 0.24), (0.220, 0, 1.46), bevel=0.008)
box("stripe", LIGHT, (0.006, 0.022, 1.10), (0.220, -0.26, 1.08))
box("band", LIGHT, (0.43, 0.73, 0.035), (0, 0, 1.79), bevel=0.01)
box("cap", TRIM, (0.50, 0.80, 0.07), (0, 0, 1.845), bevel=0.025)
box("foot", TRIM, (0.43, 0.73, 0.08), (0, 0, 0.16), bevel=0.01)
for s in (-1.0, 1.0):
    y = s * 0.385
    box(f"holster{s}", TRIM, (0.16, 0.05, 0.22), (0.04, y, 1.02), bevel=0.012)
    box(f"gun{s}", TRIM, (0.07, 0.045, 0.16), (0.10, s * 0.405, 1.06), bevel=0.015)
    # the cable: from the gun's grip down in a loop near the ground and back into the body's foot
    cu = bpy.data.curves.new(f"cable{s}", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth, cu.bevel_resolution = 0.016, 3
    sp = cu.splines.new("BEZIER")
    pts = [(0.12, s * 0.43, 0.98), (0.30, s * 0.47, 0.55), (0.18, s * 0.46, 0.24), (0.0, s * 0.39, 0.30)]
    sp.bezier_points.add(len(pts) - 1)
    for bp, p in zip(sp.bezier_points, pts, strict=True):
        bp.co = p
        bp.handle_left_type = bp.handle_right_type = "AUTO"
    o = bpy.data.objects.new(f"cable{s}", cu)
    bpy.context.scene.collection.objects.link(o)
    cu.materials.append(CABLE)
    PARTS.append(o)

# two yellow bollards before it, as at the web's ELECTRO station (kafe: electro_hub), guarding it from the bumpers
BOLLARD = mat("ch_bollard", (0.85, 0.55, 0.03), 0.45)
for s in (-1.0, 1.0):
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.07, depth=1.0, location=(0.62, s * 0.52, 0.5))
    o = bpy.context.object
    o.data.materials.append(BOLLARD)
    PARTS.append(o)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=0.07, location=(0.62, s * 0.52, 1.0))
    o = bpy.context.object
    o.scale.z = 0.5
    o.data.materials.append(TRIM)
    PARTS.append(o)
for o in PARTS:
    o.select_set(True)
bpy.context.view_layer.objects.active = PARTS[0]
bpy.ops.object.convert(target="MESH")
bpy.ops.object.join()
bpy.context.object.name = "charger"
bpy.ops.object.shade_smooth()
wn = bpy.context.object.modifiers.new("normals", "WEIGHTED_NORMAL")
wn.keep_sharp = True
bpy.ops.object.convert(target="MESH")
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "charger.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "charger.glb"), export_format="GLB", export_apply=True)
print("MAKE_CHARGER", len(bpy.context.object.data.polygons), "faces")
