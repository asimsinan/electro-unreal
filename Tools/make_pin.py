# U51: the world's markers, as a driving game's: the pin (a round head 1.1 m across, its two faces showing the place's
# sign (make_ui_images.py's face_*.png: the material "pin_face"), a white rim round it ("pin_rim"), the body under it
# narrowing to a point ("pin_body", in the kind's colour), the point at the origin, the faces to +-x: AElectroFleet turns
# it about z and bobs it) and the ring on the ground at the next stop (an open cylinder 3.2 m across and 1 m high, its
# v from 0 at the foot to 1 at the top: "pin_ring" fades upwards). Written as Import/pin/pin.glb and ring.glb, metres.
# Run: Blender --background --factory-startup --python Tools/make_pin.py
import math
import os

import bmesh
import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "pin")
os.makedirs(OUT, exist_ok=True)


def mat(name, rgb):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*rgb, 1)
    return m


def export(objs, name):
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    bpy.context.object.name = name
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".glb"), export_format="GLB", export_apply=True)


# ---- the pin
bpy.ops.wm.read_factory_settings(use_empty=True)
FACE, RIM, BODY = mat("pin_face", (1, 1, 1)), mat("pin_rim", (1, 1, 1)), mat("pin_body", (.2, .5, .9))
R, T, ZC, N = 0.55, 0.14, 1.95, 64  # the head's radius, thickness, height of its middle, segments
me = bpy.data.meshes.new("pin")
bm = bmesh.new()
uv = bm.loops.layers.uv.new("UVMap")
ring = lambda x: [bm.verts.new((x, R * math.cos(2 * math.pi * k / N), ZC + R * math.sin(2 * math.pi * k / N))) for k in range(N)]
front, back = ring(T / 2), ring(-T / 2)
f = bm.faces.new(front)  # +x: seen from +x, +y is to the right: u = 0.5 + y
f.material_index = 0
for lp in f.loops:
    lp[uv].uv = (0.5 + lp.vert.co.y / (2 * R), 0.5 + (lp.vert.co.z - ZC) / (2 * R))
f = bm.faces.new(list(reversed(back)))  # -x: u = 0.5 - y
f.material_index = 0
for lp in f.loops:
    lp[uv].uv = (0.5 - lp.vert.co.y / (2 * R), 0.5 + (lp.vert.co.z - ZC) / (2 * R))
for k in range(N):  # the band round the head: the rim
    j = (k + 1) % N
    f = bm.faces.new((front[k], back[k], back[j], front[j]))
    f.material_index = 1
# the body: from the head's lower half down to the point, a flattened cone (as thick as the head)
tip = bm.verts.new((0, 0, 0))
low = [bm.verts.new((T / 2 * math.cos(a), 0.42 * math.sin(a), ZC - R * 0.62)) for a in (2 * math.pi * k / 24 for k in range(24))]
for k in range(24):
    f = bm.faces.new((low[k], low[(k + 1) % 24], tip))
    f.material_index = 2
f = bm.faces.new(list(reversed(low)))
f.material_index = 2
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
bm.to_mesh(me)
bm.free()
for m in (FACE, RIM, BODY):
    me.materials.append(m)
o = bpy.data.objects.new("pin", me)
bpy.context.scene.collection.objects.link(o)
for p in me.polygons:
    p.use_smooth = p.material_index != 0
export([o], "pin")

# ---- the ring on the ground
bpy.ops.wm.read_factory_settings(use_empty=True)
RING = mat("pin_ring", (1, .8, .1))
me = bpy.data.meshes.new("ring")
bm = bmesh.new()
uv = bm.loops.layers.uv.new("UVMap")
N, RR, H = 64, 1.6, 1.0
foot = [bm.verts.new((RR * math.cos(2 * math.pi * k / N), RR * math.sin(2 * math.pi * k / N), 0)) for k in range(N)]
head = [bm.verts.new((v.co.x, v.co.y, H)) for v in foot]
for k in range(N):
    j = (k + 1) % N
    f = bm.faces.new((foot[k], foot[j], head[j], head[k]))
    for lp, (u, v) in zip(f.loops, ((k / N, 0), ((k + 1) / N, 0), ((k + 1) / N, 1), (k / N, 1))):
        lp[uv].uv = (u, v)
bm.to_mesh(me)
bm.free()
me.materials.append(RING)
o = bpy.data.objects.new("ring", me)
bpy.context.scene.collection.objects.link(o)
export([o], "ring")
print("MAKE_PIN", sorted(os.listdir(OUT)))
