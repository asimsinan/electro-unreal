# U50.2b: landmarks with no free model to download, built to their published dimensions in Blender (glTF, metres, x along
# the main axis, z up from the base):
#   bosphorus_bridge   the 15 Temmuz Şehitler (Bosphorus) Bridge: 1,560 m (side spans 231 and 255 m, main span 1,074 m),
#                      steel towers 165 m over the sea, a 33.4 m aerodynamic box deck about 64 m over the sea, the main
#                      cables and the bridge's inclined (zigzag) hangers; x from the European (Ortaköy) end
#   republic_monument  Taksim's Republic Monument (Pietro Canonica, 1928): an 11 m dark red marble block with an opening
#                      through it and bronze figure groups on both faces, on a stepped base; x east, the faces north and south
# Placement (Unreal) comes from OSM in import_landmarks.py. Sources: Wikipedia (Bosphorus Bridge, Republic Monument).
# Run: /Applications/Blender.app/Contents/MacOS/Blender -b --python Tools/make_landmarks.py
import math
import os

import bmesh
import bpy
from mathutils import Vector

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "landmarks")


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


class Model:
    def __init__(self, name, mats):
        self.name, self.bm = name, bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UV")
        self.mats = [bpy.data.materials.get(m) or bpy.data.materials.new(m) for m in mats]
        self.idx = {m: i for i, m in enumerate(mats)}

    def quad(self, pts, mat, uvs=None):
        vs = [self.bm.verts.new(p) for p in pts]
        f = self.bm.faces.new(vs)
        f.material_index = self.idx[mat]
        uvs = uvs or [(0, 0), (1, 0), (1, 1), (0, 1)][: len(pts)]
        for loop, uv in zip(f.loops, uvs):
            loop[self.uv].uv = uv

    def box(self, c0, c1, mat, uvscale=3.0):
        """An axis-aligned box from corner c0 to c1, uv in metres / uvscale."""
        (x0, y0, z0), (x1, y1, z1) = c0, c1
        P = lambda x, y, z: Vector((x, y, z))  # noqa: E731
        faces = [((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)), ((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)),
                 ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)), ((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)),
                 ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)), ((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1))]
        for f in faces:
            pts = [P(*v) for v in f]
            e1, e2 = (pts[1] - pts[0]).length, (pts[3] - pts[0]).length
            self.quad(pts, mat, [(0, 0), (e1 / uvscale, 0), (e1 / uvscale, e2 / uvscale), (0, e2 / uvscale)])

    def tube(self, a, b, r, mat, sides=8):
        a, b = Vector(a), Vector(b)
        d = (b - a).normalized()
        s = d.orthogonal().normalized()
        u = d.cross(s)
        ra = [a + (s * math.cos(2 * math.pi * k / sides) + u * math.sin(2 * math.pi * k / sides)) * r for k in range(sides)]
        rb = [p + (b - a) for p in ra]
        for k in range(sides):
            self.quad([ra[k], ra[(k + 1) % sides], rb[(k + 1) % sides], rb[k]], mat)

    def write(self):
        me = bpy.data.meshes.new(self.name)
        self.bm.normal_update()
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(self.name, me)
        bpy.context.scene.collection.objects.link(ob)
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        os.makedirs(OUT, exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, self.name + ".gltf"), export_format="GLTF_SEPARATE", use_selection=True,
                                  export_yup=True, export_texcoords=True, export_normals=True, export_materials="EXPORT",
                                  export_cameras=False, export_lights=False)
        print("LANDMARK", self.name, len(me.polygons), "faces")


def bridge(z_eu, z_as):
    """z_eu, z_as: the deck's height at the European and Asian ends (m over the sea)."""
    reset()
    m = Model("bosphorus_bridge", ["steel", "asphalt", "cable", "marking"])
    L, T1, T2 = 1560.0, 231.0, 1305.0
    deck = lambda x: z_eu + (z_as - z_eu) * x / L + 4.0 * math.sin(math.pi * x / L)  # noqa: E731  (a slight camber)
    W, D = 33.4, 3.0
    step = 12.0
    for i in range(int(L / step)):
        x0, x1 = i * step, min(L, (i + 1) * step)
        z0, z1 = deck(x0), deck(x1)
        # the box girder: top road, sloped sides (aerodynamic), bottom
        top = [Vector((x0, -W / 2, z0)), Vector((x1, -W / 2, z1)), Vector((x1, W / 2, z1)), Vector((x0, W / 2, z0))]
        m.quad(top, "asphalt", [(x0 / 6, 0), (x1 / 6, 0), (x1 / 6, W / 6), (x0 / 6, W / 6)])
        for sgn in (-1, 1):
            a0, a1 = Vector((x0, sgn * W / 2, z0)), Vector((x1, sgn * W / 2, z1))
            b0, b1 = Vector((x0, sgn * (W / 2 - 2.5), z0 - D)), Vector((x1, sgn * (W / 2 - 2.5), z1 - D))
            m.quad([a0, a1, b1, b0] if sgn < 0 else [a1, a0, b0, b1], "steel")
            m.box((x0, sgn * W / 2 - .15, z0), (x1, sgn * W / 2 + .15, z0 + 1.1), "steel")  # parapet
        m.quad([Vector((x0, W / 2 - 2.5, z0 - D)), Vector((x1, W / 2 - 2.5, z1 - D)), Vector((x1, -W / 2 + 2.5, z1 - D)), Vector((x0, -W / 2 + 2.5, z0 - D))], "steel")
        for lane in (-11.5, -7.7, 7.7, 11.5):  # dashed lane lines, a solid centre
            if i % 2 == 0:
                m.quad([Vector((x0, lane - .08, z0 + .02)), Vector((x0 + 6, lane - .08, z0 + .02 + (z1 - z0) / 2)), Vector((x0 + 6, lane + .08, z0 + .02 + (z1 - z0) / 2)), Vector((x0, lane + .08, z0 + .02))], "marking")
        m.quad([Vector((x0, -.6, z0 + .03)), Vector((x1, -.6, z1 + .03)), Vector((x1, .6, z1 + .03)), Vector((x0, .6, z0 + .03))], "steel")  # the median
    # the towers: two hollow steel legs either side of the deck, tapering, three portal beams
    H = 165.0
    for tx in (T1, T2):
        for sgn in (-1, 1):
            for k in range(11):
                z0, z1 = k * H / 11, (k + 1) * H / 11
                w0, w1 = 7.0 - 2.5 * k / 11, 7.0 - 2.5 * (k + 1) / 11
                yc = sgn * (W / 2 + 3.5)
                m.box((tx - w0 / 2, yc - 2.5, z0), (tx + w0 / 2, yc + 2.5, z1), "steel")
        for zb in (deck(tx) - 8, 110.0, H - 4):
            m.box((tx - 2.5, -W / 2 - 3.5, zb), (tx + 2.5, W / 2 + 3.5, zb + 5), "steel")
    # the main cables: parabolas between the tower tops, down to the anchorages in the side spans
    def cable_z(x):
        if x <= T1:
            return deck(0) + 2 + (H - deck(0) - 2) * (x / T1) ** 1.4
        if x >= T2:
            return deck(L) + 2 + (H - deck(L) - 2) * ((L - x) / (L - T2)) ** 1.4
        u = (x - T1) / (T2 - T1)
        low = deck((T1 + T2) / 2) + 3
        return low + (H - low) * (2 * u - 1) ** 2

    xs = [i * 6.0 for i in range(int(L / 6) + 1)]
    for sgn in (-1, 1):
        y = sgn * (W / 2 + 3.5)
        for a, b in zip(xs, xs[1:]):
            m.tube((a, y, cable_z(a)), (b, y, cable_z(b)), .45, "cable")
        # the inclined hangers, every 18 m, alternating (the Bosphorus Bridge's zigzag)
        for k, x in enumerate(range(int(T1) + 9, int(T2) - 8, 18)):
            x2 = x + (9 if k % 2 else -9)
            m.tube((x, y, cable_z(x)), (x2, sgn * W / 2, deck(x2) + .5), .07, "cable", sides=4)
    m.write()


def monument():
    reset()
    m = Model("republic_monument", ["marble", "bronze", "base"])
    for k, (w, d) in enumerate(((22.0, 18.0), (19.0, 15.0), (16.0, 12.0))):  # three steps
        m.box((-w / 2, -d / 2, k * .45), (w / 2, d / 2, (k + 1) * .45), "base")
    z = 1.35
    # the block: two piers and a lintel round the opening (east-west 9 m, north-south 4.5 m deep, 11 m high)
    m.box((-4.5, -2.25, z), (-1.9, 2.25, z + 11.0), "marble")
    m.box((1.9, -2.25, z), (4.5, 2.25, z + 11.0), "marble")
    m.box((-1.9, -2.25, z + 7.6), (1.9, 2.25, z + 11.0), "marble")
    m.box((-4.8, -2.55, z + 10.4), (4.8, 2.55, z + 11.2), "marble")  # the cornice
    m.box((-1.9, -2.25, z), (1.9, 2.25, z + .6), "marble")  # the sill of the opening
    # the bronze groups: figures (body, shoulders, head) on ledges before both faces and in the opening
    def figure(x, y, h, lean=0.0):
        m.tube((x, y, z + .6), (x + lean, y, z + .6 + h * .82), h * .11, "bronze", sides=8)
        m.tube((x + lean - h * .13, y, z + .6 + h * .78), (x + lean + h * .13, y, z + .6 + h * .78), h * .06, "bronze", sides=6)
        m.tube((x + lean, y, z + .6 + h * .84), (x + lean, y, z + .6 + h * .98), h * .065, "bronze", sides=8)

    for face in (-1, 1):
        y = face * 3.3
        m.box((-3.8, y - .8, z), (3.8, y + .8, z + .6), "marble")
        for x, h, ln in ((-2.6, 2.6, .1), (-1.3, 2.7, 0), (0.0, 3.1, 0), (1.3, 2.7, 0), (2.6, 2.5, -.1)):
            figure(x, y, h, ln)
    for x, h in ((-.8, 2.9), (.8, 2.9)):
        figure(x, 0.0, h)
    m.write()


import sys  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
bridge(float(args[0]) if args else 62.0, float(args[1]) if len(args) > 1 else 62.0)
monument()
