# U50.2b: a downloaded pair of shoes (a glTF from Sketchfab, two meshes, one each foot) made ready for the player's feet:
# each turned to the game's frame (the toe along +x, up +z; its local frame has the length along y and up along z, the toe
# at the lower end), its foot found from the toe's tip (it leans to the big toe's side: +y, the left in Blender's
# frame, on a right shoe), the sole set on the ground and the origin under the ankle (8 cm in front of the heel); its
# triangles all kept (cutting them tore the texture's seams: Nanite carries them in Unreal). Written as Import/shoe_sf/shoes.glb with the meshes shoe_l and shoe_r (import_shoe.py).
# Run: Blender --background --factory-startup --python Tools/prep_shoes.py -- <shoes.glb>
import math
import os
import sys

import bpy
import mathutils

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[sys.argv.index("--") + 1]
OUT = os.path.join(HERE, "Import", "shoe_sf")
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
named = {}
for o in meshes:
    o.parent = None
    me = o.data
    vs = [v.co.copy() for v in me.vertices]
    # the toe: the lower end along y
    ys = sorted(v.y for v in vs)
    y0, y1 = ys[0], ys[-1]
    span = y1 - y0
    top = lambda lo, hi: max((v.z for v in vs if lo <= v.y <= hi), default=0.0)  # noqa: E731
    toe_at_plus = top(y1 - 0.15 * span, y1) < top(y0, y0 + 0.15 * span)
    turn = mathutils.Matrix.Rotation(-math.pi / 2 if toe_at_plus else math.pi / 2, 4, "Z")  # the toe to +x
    me.transform(turn)
    vs = [v.co.copy() for v in me.vertices]
    x0 = min(v.x for v in vs)
    z0 = min(v.z for v in vs)
    yc = (min(v.y for v in vs) + max(v.y for v in vs)) / 2
    me.transform(mathutils.Matrix.Translation((-(x0 + 0.08), -yc, -z0 - 0.003)))  # the origin under the ankle, the sole down
    vs = [v.co for v in me.vertices]
    x1 = max(v.x for v in vs)
    tip = [v.y for v in vs if v.x > x1 - 0.02]
    side = "r" if sum(tip) / len(tip) > 0 else "l"  # the tip leans to the big toe: +y on a right shoe
    if side in named:
        side = "l" if side == "r" else "r"
    o.matrix_world = mathutils.Matrix.Identity(4)
    o.name = me.name = f"shoe_{side}"
    named[side] = o
for o in bpy.data.objects:
    if o.type != "MESH":
        bpy.data.objects.remove(o)
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "shoes.glb"), export_format="GLB", export_apply=True)
print("PREP_SHOES", {k: [round(v, 3) for v in o.dimensions] for k, o in named.items()})
