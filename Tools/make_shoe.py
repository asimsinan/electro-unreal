# U50.2b: a pair of trainers for the player's MetaHuman (MetaHuman Creator's only garment leaves the feet bare): one shoe,
# worn on both feet (AElectroFlyPawn puts it on the foot bones). A dark upper, rounded, high at the heel and low at the
# toe, on a white rubber sole a little wider, a white stripe on each side. Its frame: x forward (the toe), z up, metres;
# the origin on the ground under the ankle (the heel 8 cm behind it, the toe 21 cm ahead). Written as Import/shoe/shoe.glb
# with the materials shoe_upper, shoe_sole (import_shoe.py dresses them in Unreal).
# Run: Blender --background --factory-startup --python Tools/make_shoe.py
import os

import bmesh
import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "shoe")
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)


def material(name, rgb, rough):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    return m


UPPER, SOLE = material("shoe_upper", (0.03, 0.03, 0.035), 0.8), material("shoe_sole", (0.85, 0.85, 0.82), 0.6)
X0, X1 = -0.08, 0.21  # heel, toe (m)


def block(name, mat, x0, x1, hw, z0, z1, cuts=0):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    if cuts:
        bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if abs(e.verts[0].co.x - e.verts[1].co.x) > 0.5], cuts=cuts, use_grid_fill=True)
    for v in bm.verts:
        v.co.x = x0 + (v.co.x + 0.5) * (x1 - x0)
        v.co.y *= 2 * hw
        v.co.z = z0 + (v.co.z + 0.5) * (z1 - z0)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


# the upper: a block cut along its length filling the sole's print, its top shaped as a trainer's: the collar high
# behind the ankle, falling over the laces to the toe box, the toe sloping down; its edges rounded
up = block("upper", UPPER, X0, X1, 0.056, 0.025, 0.115, cuts=8)
for v in up.data.vertices:
    f = (v.co.x - X0) / (X1 - X0)  # 0 at the heel, 1 at the toe
    if v.co.z > 0.06:
        if f < 0.35:
            top = 0.115
        elif f < 0.75:
            top = 0.115 + (0.068 - 0.115) * (f - 0.35) / 0.40
        else:
            top = 0.068 - 0.025 * (f - 0.75) / 0.25
        v.co.z = top
    if f > 0.8:
        v.co.y *= 1.0 - 0.9 * (f - 0.8)  # the toe narrowing
bev = up.modifiers.new("round", "BEVEL")
bev.width, bev.segments, bev.limit_method = 0.018, 4, "ANGLE"
# the sole: white rubber, a little wider and longer, its edges rounded
sole = block("sole", SOLE, X0 - 0.006, X1 + 0.008, 0.061, -0.004, 0.03)
bev = sole.modifiers.new("round", "BEVEL")
bev.width, bev.segments = 0.01, 3
# the stripes: a white flash on each side, flat on it
for side in (-1, 1):
    st = block(f"stripe{side}", SOLE, 0.0, 0.12, 0.0015, 0.04, 0.055)
    st.location.y = side * 0.0565
    st.rotation_euler.y = -0.3
for o in bpy.context.scene.collection.objects:
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
bpy.ops.object.convert(target="MESH")  # the modifiers applied
bpy.ops.object.join()
bpy.context.object.name = "shoe"
bpy.ops.object.shade_smooth()
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "shoe.glb"), export_format="GLB", export_apply=True)
print("MAKE_SHOE", len(bpy.context.object.data.polygons), "faces")
