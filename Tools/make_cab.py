# U51: the van's cab seen from the driver's seat (AElectroFlyPawn::Cockpit): a dashboard in soft black following the
# windscreen's foot in plan, its crest a hand's breadth under the glass, air vents in its rear face; on it the slim
# instrument screen before the driver and the navigation screen in the middle (make_cab_screens.py's images); the
# steering column; two seats (cushion, backrest, headrest) in dark fabric, a console between them with the gear knob,
# door panels with armrests, the floor's mat, the bulkhead to the load box behind the seats, the headliner and two sun
# visors. In the van's own frame (van_improve.py's: x forward, y left, z up; the 1.25 of its body node applied, so
# metres as in the game), written as Import/cab/cab.glb; the steering wheel apart (Import/cab/steering.glb: a three-
# spoke wheel, 38 cm, its axis along z through the origin; the pawn tilts and turns it).
# Run: Blender --background --factory-startup --python Tools/make_cab.py
import math
import os

import bmesh
import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "cab")
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
K = 1.25  # the van's body node's scale: the numbers below are in its model's units
MATS = {}


def mat(name, rgb, rough=0.6, metal=0.0, image=None):
    if name not in MATS:
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*rgb, 1)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        if image:
            t = m.node_tree.nodes.new("ShaderNodeTexImage")
            t.image = bpy.data.images.load(os.path.join(OUT, image))
            m.node_tree.links.new(t.outputs["Color"], b.inputs["Base Color"])
            m.node_tree.links.new(t.outputs["Color"], b.inputs["Emission Color"])
            b.inputs["Emission Strength"].default_value = 1.0
        MATS[name] = m
    return MATS[name]


DASH = mat("cab_dash", (0.022, 0.023, 0.026), 0.8)
TRIM = mat("cab_trim", (0.09, 0.095, 0.10), 0.55)
FABRIC = mat("cab_fabric", (0.035, 0.038, 0.045), 0.95)
LINER = mat("cab_headliner", (0.42, 0.42, 0.40), 0.9)
FLOOR = mat("cab_floor", (0.02, 0.02, 0.02), 0.9)
METAL = mat("cab_metal", (0.7, 0.72, 0.75), 0.25, 1.0)
VENT = mat("cab_vent", (0.008, 0.008, 0.009), 0.7)
CLUSTER = mat("cab_cluster", (1, 1, 1), 0.15, image="cluster.png")
NAV = mat("cab_nav", (1, 1, 1), 0.15, image="nav.png")
PARTS = []


def obj(name, me, m):
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(m)
    PARTS.append(o)
    return o


def box(name, m, x0, x1, y0, y1, z0, z1, bevel=0.012, tilt=0.0):
    """A box x0-x1, y0-y1, z0-z1 (model units), its edges rounded by bevel, leaning back by tilt degrees about its foot."""
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2))
    o = bpy.context.object
    o.name = name
    o.scale = (x1 - x0, y1 - y0, z1 - z0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if tilt:
        for v in o.data.vertices:  # (about the foot's back edge)
            dz = v.co.z + (z1 - z0) / 2
            v.co.x -= dz * math.tan(math.radians(tilt))
    if bevel:
        b = o.modifiers.new("round", "BEVEL")
        b.width, b.segments, b.limit_method = bevel, 3, "ANGLE"
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier="round")
    o.data.materials.append(m)
    PARTS.append(o)
    return o


def glass_x(y):
    """The windscreen's foot in plan (van_improve.py's: the front 2.48 - 0.121 y², the corners 20 cm round)."""
    a = abs(y)
    if a <= 0.68:
        return 2.48 - 0.121 * y * y
    return 2.224 + math.sqrt(max(0.0, 0.04 - (min(a, 0.88) - 0.68) ** 2))


# ---- the dashboard: a profile (back from the glass, height) carried across the cab, its front along the glass's foot
PROFILE = [(0.04, 1.045), (0.16, 1.075), (0.30, 1.10), (0.40, 1.095), (0.47, 1.06), (0.49, 1.00), (0.48, 0.93),
           (0.42, 0.84), (0.34, 0.70), (0.30, 0.64), (0.04, 0.64)]
YS = [-0.84 + 1.68 * i / 40 for i in range(41)]
me = bpy.data.meshes.new("dash")
bm = bmesh.new()
rings = [[bm.verts.new((min(glass_x(y), 2.44) - dx, y, z)) for dx, z in PROFILE] for y in YS]
for r0, r1 in zip(rings, rings[1:]):
    for i in range(len(PROFILE)):
        j = (i + 1) % len(PROFILE)
        bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
bm.faces.new(rings[0])
bm.faces.new(list(reversed(rings[-1])))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
for f in bm.faces:
    f.smooth = True
bm.to_mesh(me)
bm.free()
obj("dash", me, DASH)
# air vents in its rear face: two before the driver, two in the middle, one before the passenger
for yc in (0.62, 0.10, -0.10, -0.62, 0.30):
    x = glass_x(yc) - 0.488
    box("vent", VENT, x - 0.01, x + 0.004, yc - 0.07, yc + 0.07, 0.965, 0.995, bevel=0.004)

# ---- the screens: thin slabs standing on the dashboard, their tops leaning forward, their faces up to the driver's eyes
def screen(name, m, xc, yc, zc, w, h, lean):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    c, s = math.cos(math.radians(lean)), math.sin(math.radians(lean))

    def at(u, v, t):  # u across (to the right seen from the seat: -y), v up the screen, t its thickness (forward)
        return bm.verts.new((xc + t * c + v * s, yc - u, zc + v * c - t * s))  # (the top forward: the face up to the eyes)
    face = [at(-w / 2, -h / 2, 0), at(w / 2, -h / 2, 0), at(w / 2, h / 2, 0), at(-w / 2, h / 2, 0)]
    back = [at(-w / 2, -h / 2, 0.012), at(w / 2, -h / 2, 0.012), at(w / 2, h / 2, 0.012), at(-w / 2, h / 2, 0.012)]
    f = bm.faces.new(face)
    for lp, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
        lp[uvl].uv = uv
    rest = [bm.faces.new(list(reversed(back)))]
    for i in range(4):
        j = (i + 1) % 4
        rest.append(bm.faces.new((face[j], face[i], back[i], back[j])))
    bm.normal_update()
    if f.normal.x > 0:  # (the face to the driver: backwards)
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = obj(name, me, m)
    o.data.materials.append(DASH)  # the rim and the back
    for p in o.data.polygons:
        p.material_index = 0 if abs(p.normal.x + c) < 0.2 and p.normal.x < 0 and p.area > 0.5 * w * h else 1
    return o


screen("cluster", CLUSTER, 1.99, 0.36, 1.155, 0.30, 0.10, 18)
screen("nav", NAV, 2.0, 0.0, 1.20, 0.26, 0.16, 14)
box("nav_foot", DASH, 2.01, 2.07, -0.04, 0.04, 1.08, 1.13)
# the steering column: from the dashboard's underside to the wheel's hub (the pawn puts the wheel at 2.22, 0.45, 1.58 m)
HUB = (2.22 / K, 0.45 / K, 1.58 / K)
bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=0.045, depth=1.0)
col = bpy.context.object
a, b = (HUB[0] + 0.04, HUB[1], HUB[2] - 0.02), (2.02, HUB[1], 0.93)
d = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
L = math.sqrt(sum(v * v for v in d))
col.scale = (1, 1, L)
col.location = tuple((p + q) / 2 for p, q in zip(a, b))
col.rotation_euler = (0, math.atan2(d[0], d[2]), 0)
col.data.materials.append(DASH)
PARTS.append(col)

# ---- seats: the driver's (left, y 0.36) and the passenger's, each a cushion, a backrest leaning back 14 degrees, a
# headrest; the console between them with the gear knob
for yc in (0.36, -0.34):
    box("cushion", FABRIC, 1.10, 1.56, yc - 0.24, yc + 0.24, 0.80, 0.93, bevel=0.035)
    box("bolster", FABRIC, 1.10, 1.52, yc - 0.27, yc - 0.20, 0.86, 0.97, bevel=0.025)
    box("bolster", FABRIC, 1.10, 1.52, yc + 0.20, yc + 0.27, 0.86, 0.97, bevel=0.025)
    box("backrest", FABRIC, 1.02, 1.14, yc - 0.25, yc + 0.25, 0.92, 1.60, bevel=0.04, tilt=14)
    box("headrest", FABRIC, 0.88, 0.98, yc - 0.13, yc + 0.13, 1.66, 1.84, bevel=0.035, tilt=14)
    box("seat_base", TRIM, 1.14, 1.52, yc - 0.20, yc + 0.20, 0.62, 0.80, bevel=0.01)
box("console", TRIM, 1.30, 1.98, -0.12, 0.12, 0.62, 0.86, bevel=0.03)
box("console_top", DASH, 1.30, 1.98, -0.11, 0.11, 0.86, 0.875, bevel=0.005)
bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.035, depth=0.05, location=(1.82, 0, 0.90))
knob = bpy.context.object
knob.data.materials.append(METAL)
PARTS.append(knob)
# ---- door panels with armrests, the floor's mat, the bulkhead, the headliner and the sun visors
for s in (-1.0, 1.0):
    box("door_panel", TRIM, 0.90, 2.05, s * 0.855 - 0.012, s * 0.855 + 0.012, 0.62, 1.05, bevel=0.006)
    box("armrest", DASH, 1.30, 1.80, s * 0.80 - 0.04, s * 0.80 + 0.04, 0.88, 0.93, bevel=0.015)
    box("door_pull", METAL, 1.55, 1.70, s * 0.835 - 0.008, s * 0.835 + 0.008, 0.98, 1.0, bevel=0.004)
    box("visor", LINER, 1.56, 1.74, s * 0.42 - 0.28, s * 0.42 + 0.28, 2.17, 2.205, bevel=0.012)
box("floor", FLOOR, 0.82, 2.30, -0.85, 0.85, 0.60, 0.62, bevel=0)
box("bulkhead", TRIM, 0.78, 0.81, -0.86, 0.86, 0.60, 2.30, bevel=0)
box("headliner", LINER, 0.80, 1.60, -0.84, 0.84, 2.28, 2.30, bevel=0.01)

# ---- one object in the game's metres, its origin the van's
for o in PARTS:
    if not o.data.uv_layers:  # (a layer on every part: else the join drops the screens' one)
        o.data.uv_layers.new(name="UVMap")
    o.select_set(True)
bpy.context.view_layer.objects.active = PARTS[0]
bpy.ops.object.join()
cab = bpy.context.object
cab.name = "cab"
cab.scale = (K, K, K)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "cab.glb"), export_format="GLB", export_apply=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "cab.blend"))

# ---- the steering wheel: a rim (38 cm), three spokes (to 3, 6 and 9 o'clock seen from the seat: +-y and -x), a hub
# with a silver ring; its axis z, in metres
bpy.ops.wm.read_factory_settings(use_empty=True)
MATS.clear()
DASH = mat("cab_dash", (0.022, 0.023, 0.026), 0.8)
METAL = mat("cab_metal", (0.7, 0.72, 0.75), 0.25, 1.0)
LEATHER = mat("cab_leather", (0.03, 0.03, 0.032), 0.6)
PARTS = []
bpy.ops.mesh.primitive_torus_add(major_radius=0.19, minor_radius=0.017, major_segments=64, minor_segments=16)
rim = bpy.context.object
rim.data.materials.append(LEATHER)
PARTS.append(rim)
bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.055, depth=0.05, location=(0, 0, 0.012))
hub = bpy.context.object
hub.data.materials.append(DASH)
PARTS.append(hub)
bpy.ops.mesh.primitive_torus_add(major_radius=0.045, minor_radius=0.004, major_segments=48, minor_segments=8, location=(0, 0, 0.038))
ring = bpy.context.object
ring.data.materials.append(METAL)
PARTS.append(ring)
for ang in (90, 270, 180):  # +y, -y, -x
    t = math.radians(ang)
    dx, dy = math.cos(t), math.sin(t)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(dx * 0.12, dy * 0.12, 0.0))
    sp = bpy.context.object
    sp.scale = (0.14, 0.03, 0.012)
    sp.rotation_euler = (0, 0, t)
    sp.data.materials.append(DASH)
    PARTS.append(sp)
for o in PARTS:
    o.select_set(True)
bpy.context.view_layer.objects.active = rim
bpy.ops.object.convert(target="MESH")
bpy.ops.object.join()
bpy.context.object.name = "steering"
bpy.ops.object.shade_smooth()
bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "steering.glb"), export_format="GLB", export_apply=True)
print("MAKE_CAB", os.path.join(OUT, "cab.glb"))
