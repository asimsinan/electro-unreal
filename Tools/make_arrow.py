# U51: the driving guide's arrow (AElectroFleet::UpdateGuide lays a row of them on the road ahead of the van the player
# drives, along its route, in the route's colour): a chevron pointing +x, 1.1 m long and 1.7 m across, its arms 0.32 m
# wide, 6 cm thick, its tip and back edges bevelled a little; the slot "arrow". Written as Import/pin/arrow.glb, metres.
# Run: Blender --background --factory-startup --python Tools/make_arrow.py
import os

import bmesh
import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "pin")
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
m = bpy.data.materials.new("arrow")
me = bpy.data.meshes.new("arrow")
bm = bmesh.new()
OUTLINE = [(0.55, 0.0), (-0.25, -0.85), (-0.55, -0.85), (0.13, 0.0), (-0.55, 0.85), (-0.25, 0.85)]
base = [bm.verts.new((x, y, 0.0)) for x, y in OUTLINE]
bm.faces.new(base)
ext = bmesh.ops.extrude_face_region(bm, geom=bm.faces[:])
for v in [e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)]:
    v.co.z = 0.06
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(me)
bm.free()
me.materials.append(m)
o = bpy.data.objects.new("arrow", me)
bpy.context.scene.collection.objects.link(o)
mod = o.modifiers.new("bevel", "BEVEL")
mod.width, mod.segments = 0.015, 2
o.select_set(True)
bpy.context.view_layer.objects.active = o
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "arrow.glb"), export_format="GLB", export_apply=True)
print("MAKE_ARROW", os.path.getsize(os.path.join(OUT, "arrow.glb")))
