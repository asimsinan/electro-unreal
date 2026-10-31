# U50.2b: landmarks with no free model to download, built to their published dimensions in Blender (glTF, metres, x along
# the main axis, z up from the base):
#   bosphorus_bridge   the 15 Temmuz Şehitler (Bosphorus) Bridge: 1,560 m (side spans 231 and 255 m, main span 1,074 m),
#                      steel towers 165 m over the sea, a 33.4 m aerodynamic box deck about 64 m over the sea, the main
#                      cables and the bridge's inclined (zigzag) hangers; x from the European (Ortaköy) end
#   republic_monument  Taksim's Republic Monument (Pietro Canonica, 1928): an 11 m dark red marble block with an opening
#                      through it and bronze figure groups on both faces, on a stepped base; x east, the faces north and south
#   galata             the Galata Tower: 16.45 m across at the base, 62.59 m to the cone's top (66.9 m with the finial),
#                      the gallery round its top storey at about 51.6 m, the conical lead roof; rubble stone
#   kiz_kulesi         the Maiden's Tower on its islet (OSM: islet 53 x 41 m; the house 18 x 9 m, 15 m; the tower 6.3 m
#                      square, 18 m, its lantern and lead cupola to about 27 m)
#   ayasofya, sultanahmet, suleymaniye, yeni_cami
#                      the classical mosques, from one generator: the prayer hall, the central dome on its windowed drum
#                      (Ayasofya 31 m across, 55.6 m high; Sultanahmet 23.5 m, 43 m; Süleymaniye 26.5 m, 53 m; Yeni Cami
#                      17.5 m, 36 m), half domes on the axis (and across it), corner domes, weight turrets, the arcaded
#                      courtyard with its small domes and the şadırvan, the minarets with their balconies (şerefe) and
#                      lead caps (Sultanahmet six, Süleymaniye two of 76 m and two of 56 m); x along the axis to the
#                      mihrab (Ayasofya: to the apse), centred on the OSM footprint's centre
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

    def lathe(self, cx, cy, z0, profile, mat, seg=24, a0=0.0, a1=2 * math.pi):
        """Revolve [(r, dz), ...] round the vertical through (cx, cy, z0), from angle a0 to a1 (a part: a half dome)."""
        full = abs(a1 - a0 - 2 * math.pi) < 1e-6
        n = seg if full else seg + 1
        ang = [a0 + (a1 - a0) * k / seg for k in range(n)]
        rings = [[Vector((cx + r * math.cos(t), cy + r * math.sin(t), z0 + z)) for t in ang] for r, z in profile]
        for r0, r1 in zip(rings, rings[1:]):
            for k in range(seg):
                k2 = (k + 1) % n
                self.quad([r0[k], r0[k2], r1[k2], r1[k]], mat, [(k / 4, 0), ((k + 1) / 4, 0), ((k + 1) / 4, 1), (k / 4, 1)])

    def obox(self, centre, yaw, half, z0, z1, mat):
        """A box turned by yaw round the vertical: centre (x, y), half sizes (along, across)."""
        c, s_ = math.cos(yaw), math.sin(yaw)
        P = lambda u, v, z: Vector((centre[0] + u * c - v * s_, centre[1] + u * s_ + v * c, z))  # noqa: E731
        hu, hv = half
        for q in ((P(-hu, -hv, z1), P(hu, -hv, z1), P(hu, hv, z1), P(-hu, hv, z1)), (P(-hu, -hv, z0), P(hu, -hv, z0), P(hu, -hv, z1), P(-hu, -hv, z1)),
                  (P(hu, hv, z0), P(-hu, hv, z0), P(-hu, hv, z1), P(hu, hv, z1)), (P(hu, -hv, z0), P(hu, hv, z0), P(hu, hv, z1), P(hu, -hv, z1)),
                  (P(-hu, hv, z0), P(-hu, -hv, z0), P(-hu, -hv, z1), P(-hu, hv, z1))):
            e1, e2 = (q[1] - q[0]).length, (q[3] - q[0]).length
            self.quad(list(q), mat, [(0, 0), (e1 / 3, 0), (e1 / 3, e2 / 3), (0, e2 / 3)])

    def window_ring(self, cx, cy, r, z0, z1, n, mat="glass", a0=0.0):
        """n dark window panes standing just outside a cylinder of radius r."""
        for k in range(n):
            t = a0 + 2 * math.pi * (k + .5) / n
            w = math.pi * r / n * .55
            c, tn = Vector((cx + (r + .05) * math.cos(t), cy + (r + .05) * math.sin(t), 0)), Vector((-math.sin(t), math.cos(t), 0))
            self.quad([c - tn * w + Vector((0, 0, z0)), c + tn * w + Vector((0, 0, z0)), c + tn * w + Vector((0, 0, z1)), c - tn * w + Vector((0, 0, z1))], mat)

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

    # the anchorages at both ends: a pier block under the deck's end, down into the ground, and the cables' housings
    # beside the road, where the main cables end
    for xa, xb in ((0.0, 20.0), (L - 20.0, L)):
        zd = min(deck(xa), deck(xb))
        m.box((xa, -W / 2 + 2.5, zd - 60), (xb, W / 2 - 2.5, zd - D), "steel")
        for y0, y1 in ((W / 2 + .5, W / 2 + 7.5), (-W / 2 - 7.5, -W / 2 - .5)):
            m.box((xa, y0, zd - 60), (xb, y1, zd + 4.5), "steel")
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


def dome(m, cx, cy, z, R, mat="lead", rise=.9, seg=32, finial=True, a0=0.0, a1=2 * math.pi):
    """A dome (a sphere's cap rising rise x R) springing at z; a crescent finial (alem) on top."""
    m.lathe(cx, cy, z, [(R * math.cos(t), R * rise * math.sin(t)) for t in [math.pi / 2 * k / 8 for k in range(9)]], mat, seg, a0, a1)
    if finial and a1 - a0 > 6:
        m.tube((cx, cy, z + R * rise), (cx, cy, z + R * rise + max(1.0, R * .18)), max(.08, R * .02), "gold", sides=6)


def minaret(m, x, y, z0, H, balconies, r=2.0, mat="stone_mosque"):
    """An Ottoman minaret: a square base, the fluted shaft (16 sides), balconies (şerefe) on corbels with railings, the
    pointed lead cap (a sixth of the height) and its finial."""
    m.obox((x, y), 0.0, (r + .4, r + .4), z0, z0 + H * .14, mat)
    m.lathe(x, y, z0 + H * .14, [(r + .4, 0), (r, 1.5)], mat, 16)
    cap0 = z0 + H * .82
    m.lathe(x, y, z0 + H * .14 + 1.5, [(r, 0), (r * .9, cap0 - z0 - H * .14 - 1.5)], mat, 16)
    for k in range(balconies):
        zb = z0 + H * (.52 + .26 * k / max(balconies - 1, 1)) if balconies > 1 else z0 + H * .7
        m.lathe(x, y, zb - 1.2, [(r * .92, 0), (r + 1.0, 1.0), (r + 1.0, 1.2)], mat, 16)  # the corbelled floor
        m.lathe(x, y, zb, [(r + 1.0, 0), (r + 1.0, 1.0)], "rail", 16)
    m.lathe(x, y, cap0, [(r * .95, 0), (r * 1.05, .4), (0.05, H * .16)], "lead", 16)
    m.tube((x, y, cap0 + H * .16), (x, y, cap0 + H * .16 + 2.2), .08, "gold", sides=6)


def mosque(name, hall_d, hall_w, dome_d, dome_top, semis, court_d, minarets, wall_h, mat="stone_mosque", z_base=0.0, buttress=False,
           apse=False):
    """semis: which sides of the central square have a half dome ('f' to the mihrab, 'b', 'l', 'r'); minarets:
    [(x, y, height, balconies)] in the hall's frame (x to the mihrab); court_d: the courtyard's depth behind the hall."""
    reset()
    m = Model(name, [mat, "lead", "glass", "gold", "rail", "marble", "stone_dark"])
    R = dome_d / 2
    zs = dome_top - R * .9  # the dome's springing
    zd = zs - max(4.0, R * .35)  # the drum's foot
    hd, hw = hall_d / 2, hall_w / 2
    m.box((-hd, -hw, z_base - 1.0), (hd, hw, wall_h), mat, uvscale=4.0)  # the hall's walls
    for z0_, z1_ in ((wall_h * .2, wall_h * .2 + 3.0), (wall_h * .55, wall_h * .55 + 3.2)):  # two rows of windows on every side
        for sgn in (-1, 1):
            for k in range(int(hall_d / 5)):
                x0 = -hd + 2.0 + k * 5.0
                m.quad([Vector((x0, sgn * (hw + .05), z0_)), Vector((x0 + 1.6, sgn * (hw + .05), z0_)), Vector((x0 + 1.6, sgn * (hw + .05), z1_)),
                        Vector((x0, sgn * (hw + .05), z1_))][:: -sgn], "glass")
    # the drum: from the walls' top to the dome's springing, square below (pendentives) and round above, windowed
    m.box((-R - 1.5, -R - 1.5, wall_h), (R + 1.5, R + 1.5, zd), mat)
    m.lathe(0, 0, zd, [(R + .6, 0), (R + .6, zs - zd)], mat, 32)
    m.window_ring(0, 0, R + .6, zd + (zs - zd) * .25, zd + (zs - zd) * .8, max(16, int(dome_d * 1.3)))
    dome(m, 0, 0, zs, R + .6)
    # the half domes: on the square's sides, springing lower, quarter spheres opening to the centre
    zh = zs - R * .45
    for side in semis:
        ax = {"f": (1, 0), "b": (-1, 0), "l": (0, 1), "r": (0, -1)}[side]
        cx, cy = ax[0] * R, ax[1] * R
        a_mid = math.atan2(ax[1], ax[0])
        m.box((cx - R * .6 * abs(ax[1]) - .1 * abs(ax[0]), cy - R * .6 * abs(ax[0]) - .1 * abs(ax[1]), wall_h), (cx + R * .6 * abs(ax[1]) + .1 * abs(ax[0]), cy + R * .6 * abs(ax[0]) + .1 * abs(ax[1]), zh), mat)
        dome(m, cx, cy, zh, R * .95, rise=.9, seg=24, finial=False, a0=a_mid - math.pi / 2, a1=a_mid + math.pi / 2)
        m.window_ring(cx, cy, R * .95, zh - 3.5, zh - .5, 9, a0=a_mid - math.pi / 2)
        if apse and side == "f":  # Ayasofya's apse below the eastern half dome
            m.lathe(cx + R * .9, cy, z_base, [(R * .45, 0), (R * .45, zh - R * .5 - z_base)], mat, 16, a_mid - math.pi / 2, a_mid + math.pi / 2)
            dome(m, cx + R * .9, cy, zh - R * .5, R * .45, seg=16, finial=False, a0=a_mid - math.pi / 2, a1=a_mid + math.pi / 2)
    # corner domes and the weight turrets at the central square's corners
    for sx in (-1, 1):
        for sy in (-1, 1):
            dome(m, sx * (hd - R * .38), sy * (hw - R * .38), wall_h + .5, R * .32, seg=16)
            m.lathe(sx * (R + 1.5), sy * (R + 1.5), wall_h, [(2.4, 0), (2.4, zs - wall_h + 1.0)], mat, 8)
            dome(m, sx * (R + 1.5), sy * (R + 1.5), zs + 1.0, 2.4, seg=8)
    if buttress:  # Ayasofya's great buttresses north and south
        for sy in (-1, 1):
            for bx in (-R * .7, R * .7):
                m.box((bx - 4.0, sy * hw, z_base - 1.0), (bx + 4.0, sy * (hw + 8.0), wall_h + 6.0), mat)
                m.box((bx - 4.0, sy * (hw + 8.0), z_base - 1.0), (bx + 4.0, sy * (hw + 12.0), wall_h - 4.0), mat)
    if court_d > 0:  # the courtyard behind the hall: arcade walls, a dome over every bay, marble paving, the şadırvan
        x0, x1 = -hd - court_d, -hd
        m.box((x0, -hw, z_base - 1.0), (x1, -hw + 1.5, wall_h * .45), mat)
        m.box((x0, hw - 1.5, z_base - 1.0), (x1, hw, wall_h * .45), mat)
        m.box((x0, -hw, z_base - 1.0), (x0 + 1.5, hw, wall_h * .45), mat)
        m.box((x0, -hw, z_base - .1), (x1, hw, z_base + .05), "marble")
        bay = 6.5
        for k in range(int(court_d / bay)):
            for sy in (-1, 1):
                dome(m, x0 + bay * (k + .5), sy * (hw - 4.0), wall_h * .45 - 1.0, 2.6, seg=12)
        for k in range(1, int(hall_w / bay) - 1):
            dome(m, x0 + 4.0, -hw + bay * (k + .5), wall_h * .45 - 1.0, 2.6, seg=12)
        m.box((x0 + 2.5, -hw + 6.5, z_base), (x1 - .5, hw - 6.5, wall_h * .45 - 1.6), "stone_dark")  # the arcade's shade (portico)
        sx_ = (x0 + x1) / 2
        m.lathe(sx_, 0, z_base, [(4.0, 0), (4.0, 3.5)], "marble", 8)
        dome(m, sx_, 0, 3.5 + z_base, 4.4, seg=16)
    for x, y, H, nb in minarets:
        minaret(m, x, y, z_base - 1.0, H, nb, mat=mat)
    m.write()


def galata():
    reset()
    m = Model("galata", ["stone_galata", "lead", "glass", "gold", "rail", "stone_dark"])
    m.lathe(0, 0, -2.0, [(8.6, 0), (8.25, 2.0), (7.95, 30.0), (7.7, 50.4)], "stone_galata", 40)  # the shaft, tapering
    for z0_, n in ((9.0, 4), (17.0, 5), (25.0, 5), (33.0, 6), (41.0, 6)):  # the shaft's few small windows
        m.window_ring(0, 0, 7.95, z0_, z0_ + 1.6, n, a0=z0_ / 7)
    m.lathe(0, 0, 50.4, [(7.7, 0), (8.9, .6), (8.9, 1.0), (7.6, 1.2)], "stone_galata", 40)  # the gallery's floor on corbels
    m.lathe(0, 0, 51.6, [(8.9, 0), (8.9, 1.1)], "rail", 40)
    m.lathe(0, 0, 51.6, [(7.2, 0), (7.2, 4.9)], "stone_galata", 40)  # the top storey: arched windows all round
    m.window_ring(0, 0, 7.2, 52.2, 55.9, 16)
    m.lathe(0, 0, 56.5, [(7.4, 0), (7.6, .5), (0.0, 6.09)], "lead", 40)  # the cone to 62.59 m
    m.tube((0, 0, 62.59), (0, 0, 66.9), .12, "gold", sides=8)
    m.lathe(0, 0, 62.4, [(.3, 0), (.35, .4), (0, .8)], "gold", 8)
    m.write()


def kiz_kulesi():
    """Local frame: x east, y north, the islet's centre at the origin, z from the sea."""
    reset()
    m = Model("kiz_kulesi", ["stone_base", "plaster_white", "lead", "glass", "gold", "rail", "flag"])
    rot = math.radians(7.9)
    pts = [(26.0 * math.cos(t) * (1 - .12 * math.cos(3 * t)), 20.0 * math.sin(t)) for t in [2 * math.pi * k / 20 for k in range(20)]]
    ring = [Vector((x * math.cos(rot) - y * math.sin(rot), x * math.sin(rot) + y * math.cos(rot), 0)) for x, y in pts]
    for a, b in zip(ring, ring[1:] + ring[:1]):  # the sea wall round the islet, 2.6 m, and its paved top
        m.quad([a + Vector((0, 0, -1.5)), b + Vector((0, 0, -1.5)), b + Vector((0, 0, 2.6)), a + Vector((0, 0, 2.6))][::-1], "stone_base")
    for a, b in zip(ring, ring[1:] + ring[:1]):
        m.quad([Vector((0, 0, 2.6)), a + Vector((0, 0, 2.6)), b + Vector((0, 0, 2.6))][::-1], "stone_base")
        m.quad([a + Vector((0, 0, 2.6)), b + Vector((0, 0, 2.6)), b + Vector((0, 0, 3.6)), a + Vector((0, 0, 3.6))][::-1], "rail")
    hx, hy = -5.2, 3.2  # the house: 18 x 9 m, two storeys, a hipped lead roof
    yaw = math.radians(99.1)
    m.obox((hx, hy), yaw, (9.1, 4.5), 2.6, 12.0, "plaster_white")
    m.obox((hx, hy), yaw, (9.3, 4.7), 12.0, 12.4, "stone_base")
    c, s_ = math.cos(yaw), math.sin(yaw)
    P = lambda u, v, z: Vector((hx + u * c - v * s_, hy + u * s_ + v * c, z))  # noqa: E731
    for q in ((P(-9.3, -4.7, 12.4), P(9.3, -4.7, 12.4), P(5.0, 0, 15.0), P(-5.0, 0, 15.0)), (P(9.3, 4.7, 12.4), P(-9.3, 4.7, 12.4), P(-5.0, 0, 15.0), P(5.0, 0, 15.0))):
        m.quad(list(q), "lead")
    m.quad([P(9.3, -4.7, 12.4), P(9.3, 4.7, 12.4), P(5.0, 0, 15.0)], "lead")
    m.quad([P(-9.3, 4.7, 12.4), P(-9.3, -4.7, 12.4), P(-5.0, 0, 15.0)], "lead")
    for k in range(6):
        for zz in (4.5, 8.5):
            for sv in (-1, 1):
                u = -7.5 + k * 3.0
                q = [P(u - .6, sv * 4.55, zz), P(u + .6, sv * 4.55, zz), P(u + .6, sv * 4.55, zz + 1.8), P(u - .6, sv * 4.55, zz + 1.8)]
                m.quad(q if sv < 0 else q[::-1], "glass")
    tx, ty = -3.0, -2.6  # the tower: 6.3 m square to 18 m, the octagonal lantern, the lead cupola
    m.obox((tx, ty), yaw, (3.15, 3.15), 2.6, 18.0, "plaster_white")
    m.obox((tx, ty), yaw, (3.4, 3.4), 18.0, 18.5, "stone_base")
    m.lathe(tx, ty, 18.5, [(2.6, 0), (2.6, 4.0)], "plaster_white", 8)
    m.window_ring(tx, ty, 2.6, 19.2, 22.0, 8)
    m.lathe(tx, ty, 22.5, [(2.9, 0), (3.0, .3), (2.2, 2.2), (.6, 4.2), (.0, 4.6)], "lead", 16)
    m.tube((tx, ty, 27.1), (tx, ty, 28.6), .08, "gold", sides=6)
    m.tube((8.0, -6.0, 2.6), (8.0, -6.0, 14.0), .1, "rail", sides=6)  # the flagpole and the flag
    m.box((8.05, -6.04, 11.4), (11.65, -5.96, 13.8), "flag")
    m.write()


import sys  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
bridge(float(args[0]) if args else 62.0, float(args[1]) if len(args) > 1 else 62.0)
monument()
galata()
kiz_kulesi()
# Ayasofya: 82 x 73 m, the axis to the apse (east-south-east); its four minarets at the corners, the buttresses N and S
mosque("ayasofya", 76.0, 70.0, 31.2, 55.6, "fb", 0.0, [(40.5, 37.0, 60.0, 1), (40.5, -37.0, 60.0, 1), (-40.5, 37.0, 60.0, 2), (-40.5, -37.0, 60.0, 2)],
       30.0, mat="stone_ochre", buttress=True, apse=True)
# Sultanahmet: the hall 58 x 64 m, four half domes, the courtyard as large, six minarets (four at the hall, two at the court)
mosque("sultanahmet", 58.0, 64.0, 23.5, 43.0, "fblr", 54.0, [(31.0, 34.0, 64.0, 3), (31.0, -34.0, 64.0, 3), (-31.0, 34.0, 64.0, 3), (-31.0, -34.0, 64.0, 3),
       (-83.0, 34.0, 56.0, 2), (-83.0, -34.0, 56.0, 2)], 22.0, mat="stone_mosque")
# Süleymaniye: the hall 59 x 58 m, half domes on the axis, two 76 m minarets at the courtyard's hall end, two 56 m at its far end
mosque("suleymaniye", 59.0, 58.0, 26.5, 53.0, "fb", 53.0, [(-31.0, 30.5, 76.0, 3), (-31.0, -30.5, 76.0, 3), (-82.0, 30.5, 56.0, 2), (-82.0, -30.5, 56.0, 2)],
       24.0, mat="stone_mosque")
# Yeni Cami: the hall 41 x 41 m, four half domes, the courtyard behind, two minarets of three balconies where they meet
mosque("yeni_cami", 41.0, 41.0, 17.5, 36.0, "fblr", 39.0, [(-22.0, 22.0, 56.0, 3), (-22.0, -22.0, 56.0, 3)], 17.0, mat="stone_mosque")
