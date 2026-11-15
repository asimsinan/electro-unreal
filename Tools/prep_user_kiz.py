# U77: the executor's own Maiden's Tower (given as ~/Desktop/kule/kiz_kulesi.glb on 2026-11-10, made by the executor: 24 parts, 35,406
# triangles, 21 textures, metres, the tower's shaft at the origin, the sea at z = 0) into one mesh for the landmarks'
# import: its parts joined (their 24 materials kept, textures alongside), the parents' scale applied, written as
# Import/landmarks/dl_user_kiz.gltf. import_landmarks.py places it on OpenStreetMap's tower and turns it so its beacon
# stands at OSM's lighthouse corner.
# U80: the same for the executor's Galata Tower (~/Desktop/galata/deliver/galata_kulesi.glb, 2026-11-11):
#   -- <glb> dl_user_galata
# U84: the executor's Republic Monument (~/Desktop/anıt/teslim/taksim_cumhuriyet_aniti.glb, 2026-11-14: 15 parts, 550,644
# triangles, 15 textures, metres, 11.0 m high, its foot at z = 0, the north soldier towards +y):
#   -- <glb> dl_user_anit
# Run: /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/prep_user_kiz.py [-- <glb> [<name>]]
import os
import sys

import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
SRC = ARGS[0] if ARGS else os.path.expanduser("~/Desktop/kule/kiz_kulesi.glb")
NAME = ARGS[1] if len(ARGS) > 1 else "dl_user_kiz"
OUT = os.path.join(HERE, "Import", "landmarks", NAME + ".gltf")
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
j.name = j.data.name = NAME
for o in list(bpy.context.scene.objects):
    if o is not j:
        bpy.data.objects.remove(o)
bpy.ops.export_scene.gltf(filepath=OUT, export_format="GLTF_SEPARATE", export_texture_dir=NAME + "_tex", use_selection=False,
                          export_apply=True)
print(f"prep_user_kiz ({NAME}): {len(j.data.polygons)} faces, {len(j.material_slots)} materials -> {OUT}")
