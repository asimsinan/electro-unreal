# U81.6: the executor's battery tram (Import/tram34/tramvay34_bataryali.glb, modelled by the executor, 2026-11-11) made
# ready for the game: its 840 parts joined into one mesh (the materials and textures kept), the pivot at the middle of
# the car on the wheels' treads (the top of the rail), the length along +x (the way the "Boats" mover drives it) ->
# Import/istiklal/tram34.glb. Run: Blender -b -P Tools/make_tram34.py
import os

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "Import", "tram34", "tramvay34_bataryali.glb")
OUT = os.path.join(HERE, "Import", "istiklal", "tram34.glb")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
meshes = [o for o in bpy.data.objects if o.type == "MESH"]


def box(objs):
    lo, hi = Vector((1e9,) * 3), Vector((-1e9,) * 3)
    for o in objs:
        for v in o.data.vertices:
            w = o.matrix_world @ v.co
            lo, hi = Vector(map(min, lo, w)), Vector(map(max, hi, w))
    return lo, hi


wheels = [o for o in meshes if o.name.startswith("steel_wheel")]
wl, wh = box(wheels)
lo, hi = box(meshes)
tread = wl.z  # the treads' bottom: on the rail
ys = sorted({round((o.matrix_world @ sum((v.co for v in o.data.vertices), Vector()) / len(o.data.vertices)).y, 3) for o in wheels})
print(f"make_tram34: body x {lo.x:.3f}..{hi.x:.3f}, y {lo.y:.3f}..{hi.y:.3f}, z {lo.z:.3f}..{hi.z:.3f} m; wheels' tread at "
      f"z {tread:.3f}, their centres' y {ys}")
cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
for o in meshes:  # world transforms applied, parents dropped
    mw = o.matrix_world.copy()
    o.parent = None
    o.matrix_world = mw
for o in bpy.data.objects:
    if o.type != "MESH":
        bpy.data.objects.remove(o)
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
bpy.ops.object.join()
t = bpy.context.view_layer.objects.active
t.name = t.data.name = "tram34"
t.data.transform(__import__("mathutils").Matrix.Translation((-cx, -cy, -tread)))
print(f"make_tram34: one mesh, {len(t.data.polygons)} faces, {len(t.data.materials)} materials -> {OUT}")
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLB", use_selection=True, export_apply=True, export_yup=True)
