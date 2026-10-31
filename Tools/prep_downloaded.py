# U50.2b: downloaded landmark models (Sketchfab, CC BY 4.0; the owner downloads them, see CREDITS.md) made ready for
# import_landmarks.py: every mesh joined into one, scaled to the real size, the pivot moved (the tower's axis or the
# islet's middle at the origin, the ground at z = 0), written as one glTF with its materials and textures to
# Import/landmarks/<name>.gltf.
#   dl_galata  "Galata Kulesi" by Bar0nline: the cone's top at 62.59 m (the model's 11,126 units: x 0.005625)
#   dl_kiz     "Maiden's Tower, Istanbul (night lit)" by Dimiter: the lantern's dome at about 23 m (x 3.9; the islet
#              then 42 m across, OSM's 41 m), its rocks' foot 2.2 m under the sea
# Run: /Applications/Blender.app/Contents/MacOS/Blender -b --python Tools/prep_downloaded.py -- <models folder>
import os
import sys

import bpy
from mathutils import Matrix, Vector

SRC = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.expanduser("~/Desktop/modeller")
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "landmarks")
JOBS = [("dl_galata", "galata_kulesi", .005625, "axis", 0.0), ("dl_kiz", "maidens_tower_istanbul_night_lit", 3.9, "middle", -2.2)]

for name, folder, scale, pivot, z_shift in JOBS:
    f = os.path.join(SRC, folder, "scene.gltf")
    if not os.path.exists(f):
        print("DOWNLOADED missing", f)
        continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=f)
    obs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for o in obs:  # the node transforms into the vertices
        o.data = o.data.copy()
        o.data.transform(o.matrix_world)
        o.parent = None
        o.matrix_world = Matrix.Identity(4)
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ps = [v.co for v in ob.data.vertices]
    if pivot == "axis":  # the tower's axis: the middle of its top (the cone)
        top = [p for p in ps if p.z > max(q.z for q in ps) * .8]
        c = Vector((sum(p.x for p in top) / len(top), sum(p.y for p in top) / len(top), 0.0))
    else:
        c = Vector(((min(p.x for p in ps) + max(p.x for p in ps)) / 2, (min(p.y for p in ps) + max(p.y for p in ps)) / 2, min(p.z for p in ps)))
    ob.data.transform(Matrix.Translation(-c))
    ob.data.transform(Matrix.Scale(scale, 4))
    ob.data.transform(Matrix.Translation(Vector((0, 0, z_shift))))
    ob.name = ob.data.name = name
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".gltf"), export_format="GLTF_SEPARATE", use_selection=True, export_yup=True,
                              export_texcoords=True, export_normals=True, export_materials="EXPORT", export_cameras=False, export_lights=False)
    zs = [v.co.z for v in ob.data.vertices]
    print("DOWNLOADED", name, len(ob.data.polygons), "faces, height %.1f m (from %.1f)" % (max(zs), min(zs)), [m.name for m in ob.data.materials])
