# U77: the executor's own Maiden's Tower (given as ~/Desktop/kule/kiz_kulesi.glb on 2026-11-10, made by the executor: 24 parts, 35,406
# triangles, 21 textures, metres, the tower's shaft at the origin, the sea at z = 0) into one mesh for the landmarks'
# import: its parts joined (their 24 materials kept, textures alongside), the parents' scale applied, written as
# Import/landmarks/dl_user_kiz.gltf. import_landmarks.py places it on OpenStreetMap's tower and turns it so its beacon
# stands at OSM's lighthouse corner.
# Run: /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/prep_user_kiz.py [-- <glb>]
import os
import sys

import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.expanduser("~/Desktop/kule/kiz_kulesi.glb")
OUT = os.path.join(HERE, "Import", "landmarks", "dl_user_kiz.gltf")
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
for o in meshes:  # (each part's world transform into its vertices: the parent empty's 1.05 scale)
    mw = o.matrix_world.copy()
    o.parent = None
    o.matrix_world = mw
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
bpy.ops.object.join()
j = bpy.context.view_layer.objects.active
j.name = j.data.name = "dl_user_kiz"
for o in list(bpy.context.scene.objects):
    if o is not j:
        bpy.data.objects.remove(o)
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLTF_SEPARATE", export_texture_dir="dl_user_kiz_tex", use_selection=False,
                          export_apply=True)
print(f"prep_user_kiz: {len(j.data.polygons)} faces, {len(j.material_slots)} materials -> {OUT}")
