# U81.4: İstiklal Avenue's landmarks, modelled in Blender on their OSM footprints (Import/istiklal/landmarks.json, by
# make_istiklal.py) from photographs (Import/landmarks/ref_istiklal: Wikimedia Commons, sources.json; Mapillary 2024):
#   narmanli   Narmanlı Han (1831-33, the former Russian embassy): three storeys of salmon plaster between white
#              pilasters, arched openings on the ground floor, a white cornice on dentils, green shutters
#   cicek      Çiçek Pasajı (Cité de Péra, 1876): four storeys of cream stone, a tall arched glazed entrance on the
#              avenue under its name, balconies with iron railings on the first floor, pilasters, a heavy cornice
#   antuan     Sent Antuan (St. Anthony of Padua, 1912): neo-Gothic red brick with cream stone bands, its front to the
#              avenue: a pointed portal, a rose window in the gable, turrets with pinnacles; lancet windows between
#              buttresses on its sides, a slate roof
#   galatasaray_gate  Galatasaray Lisesi's gate on the avenue: two stone pylons with lamps, the green iron gate under an
#              iron arch with the school's gilt crest; the railing along its grounds on a low stone wall
# Each written as Import/istiklal/lm_<name>.gltf: metres, x east, y north, z up from the footprint's lowest corner's
# ground (the gate: from its own ground), around the footprint's centroid; material slots named for import_istiklal.py.
# Run: /Applications/Blender.app/Contents/MacOS/Blender -b -P Tools/make_istiklal_landmarks.py [-- name ...]
import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(HERE, "Import", "istiklal")
LM = json.load(open(os.path.join(SRC, "landmarks.json")))
ONLY = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def lin(c):
    return tuple((v / 255) ** 2.2 for v in c)


# slot: colour (sRGB), metallic, roughness; import_istiklal.py makes the same slots in Unreal
MATS = {"plaster_salmon": ((222, 160, 120), 0, .85), "trim_white": ((236, 230, 216), 0, .7), "stone_cream": ((222, 208, 180), 0, .75),
        "glass_dark": ((18, 24, 30), 0, .08), "frame_dark": ((40, 34, 30), 0, .5), "shutter_green": ((48, 84, 60), 0, .6),
        "roof_grey": ((92, 92, 96), 0, .8), "iron_black": ((16, 16, 18), .6, .5), "iron_green": ((34, 70, 52), .5, .45),
        "gilt": ((212, 170, 86), 1.0, .3), "brick_red": ((150, 58, 40), 0, .9), "slate": ((58, 62, 70), 0, .6),
        "tile_teal": ((44, 128, 124), 0, .4), "wood_door": ((86, 46, 26), 0, .6), "lamp_glow": ((250, 240, 214), 0, .2),
        "sign_cicek": ((255, 255, 255), 0, .5)}


class Model:
    def __init__(self, name):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.name, self.bm = name, bmesh.new()
        self.mats, self.idx = [], {}
        self.uv = self.bm.loops.layers.uv.new("UV")

    def mat(self, m):
        if m not in self.idx:
            self.idx[m] = len(self.mats)
            mt = bpy.data.materials.get(m) or bpy.data.materials.new(m)
            mt.use_nodes = True
            bs = mt.node_tree.nodes["Principled BSDF"]
            col, metal, rough = MATS[m]
            bs.inputs["Base Color"].default_value = (*lin(col), 1)
            bs.inputs["Metallic"].default_value = metal
            bs.inputs["Roughness"].default_value = rough
            if m == "sign_cicek":
                tex = mt.node_tree.nodes.new("ShaderNodeTexImage")
                tex.image = bpy.data.images.load(os.path.join(SRC, "sign_cicek.png"))
                mt.node_tree.links.new(tex.outputs["Color"], bs.inputs["Base Color"])
            self.mats.append(mt)
        return self.idx[m]

    def face(self, pts, m, uvs=None, want=None):
        """A face; turned to face want (a direction) when given."""
        if want is not None:
            nx = ny = nz = 0.0
            for i in range(len(pts)):
                (x0, y0, z0), (x1, y1, z1) = pts[i], pts[(i + 1) % len(pts)]
                nx += (y0 - y1) * (z0 + z1)
                ny += (z0 - z1) * (x0 + x1)
                nz += (x0 - x1) * (y0 + y1)
            if nx * want[0] + ny * want[1] + nz * want[2] < 0:
                pts = pts[::-1]
                uvs = uvs[::-1] if uvs else None
        vs = [self.bm.verts.new(p) for p in pts]
        f = self.bm.faces.new(vs)
        f.material_index = self.mat(m)
        for i, lp in enumerate(f.loops):
            lp[self.uv].uv = uvs[i] if uvs else (0, 0)
        return f

    def poly_cap(self, ring, z, m, up=True):
        """A flat face over a (counter-clockwise) ring, triangulated by ear clipping (concave footprints)."""
        pts = [(x, y, z) for x, y in ring]
        f = self.face(pts, m, want=(0, 0, 1 if up else -1))
        bmesh.ops.triangulate(self.bm, faces=[f], quad_method="BEAUTY", ngon_method="EAR_CLIP")

    def obox(self, o, t, n, u0, u1, w0, w1, z0, z1, m):
        """A box in an edge's frame: o its start (x, y), t along, n outward (unit 2D), u along, w out, z up."""
        def P(u, w, z):
            return (o[0] + t[0] * u + n[0] * w, o[1] + t[1] * u + n[1] * w, z)
        a, b, c, d = P(u0, w0, z0), P(u1, w0, z0), P(u1, w1, z0), P(u0, w1, z0)
        A, B, C, D = P(u0, w0, z1), P(u1, w0, z1), P(u1, w1, z1), P(u0, w1, z1)
        ctr = [sum(p[k] for p in (a, C)) / 2 for k in range(3)]
        for q in ((d, c, C, D), (c, b, B, C), (a, d, D, A), (b, a, A, B), (A, B, C, D), (d, a, b, c)):
            fc = [sum(p[k] for p in q) / 4 - ctr[k] for k in range(3)]
            self.face(q, m, want=fc)

    def oquad(self, o, t, n, u0, u1, w, z0, z1, m, uvs=None):
        """A panel facing outward (n) at w out."""
        def P(u, z):
            return (o[0] + t[0] * u + n[0] * w, o[1] + t[1] * u + n[1] * w, z)
        self.face([P(u0, z0), P(u1, z0), P(u1, z1), P(u0, z1)], m, uvs, want=(n[0], n[1], 0))

    def arch_panel(self, o, t, n, uc, half, w, z0, zs, m, seg=10, pointed=False):
        """An opening's panel: a rectangle from z0 to zs (the springing), topped by a round (or pointed) arch."""
        pts2 = [(uc - half, z0), (uc + half, z0), (uc + half, zs)]
        for k in range(1, seg):
            a = math.pi * k / seg
            if pointed:  # two arcs of radius 2 x half from the far springing points
                if a < math.pi / 2:
                    th = math.acos(1 - (1 - math.cos(a)) * .5)
                    pts2.append((uc - half + 2 * half * math.cos(th) * 1, zs + 2 * half * math.sin(th) * .866))
                else:
                    th = math.acos(1 - (1 + math.cos(a)) * .5)
                    pts2.append((uc + half - 2 * half * math.cos(th), zs + 2 * half * math.sin(th) * .866))
            else:
                pts2.append((uc + half * math.cos(a), zs + half * math.sin(a)))
        pts2.append((uc - half, zs))
        pts = [(o[0] + t[0] * u + n[0] * w, o[1] + t[1] * u + n[1] * w, z) for u, z in pts2]
        f = self.face(pts, m, want=(n[0], n[1], 0))
        bmesh.ops.triangulate(self.bm, faces=[f], quad_method="BEAUTY", ngon_method="EAR_CLIP")

    def cyl(self, x, y, z0, z1, r0, r1, m, seg=12):
        for s in range(seg):
            a0, a1 = 2 * math.pi * s / seg, 2 * math.pi * (s + 1) / seg
            am = (a0 + a1) / 2
            q = [(x + r0 * math.cos(a0), y + r0 * math.sin(a0), z0), (x + r0 * math.cos(a1), y + r0 * math.sin(a1), z0),
                 (x + r1 * math.cos(a1), y + r1 * math.sin(a1), z1), (x + r1 * math.cos(a0), y + r1 * math.sin(a0), z1)]
            if r1 == 0:
                q = q[:3]
            self.face(q, m, want=(math.cos(am), math.sin(am), (r0 - r1) / max(z1 - z0, 1e-6)))
            if r1 > 0:
                self.face([(x, y, z1), (x + r1 * math.cos(a0), y + r1 * math.sin(a0), z1), (x + r1 * math.cos(a1), y + r1 * math.sin(a1), z1)], m, want=(0, 0, 1))

    def sphere(self, x, y, z, r, m, seg=10):
        for i in range(seg // 2):
            b0, b1 = -math.pi / 2 + math.pi * i / (seg // 2), -math.pi / 2 + math.pi * (i + 1) / (seg // 2)
            for s in range(seg):
                a0, a1 = 2 * math.pi * s / seg, 2 * math.pi * (s + 1) / seg
                q = [(x + r * math.cos(b) * math.cos(a), y + r * math.cos(b) * math.sin(a), z + r * math.sin(b)) for b, a in ((b0, a0), (b0, a1), (b1, a1), (b1, a0))]
                if i == 0:
                    q = [q[0], q[2], q[3]]
                elif i == seg // 2 - 1:
                    q = [q[0], q[1], q[2]]
                self.face(q, m, want=[sum(p[k] for p in q) / len(q) - (x, y, z)[k] for k in range(3)])

    def write(self):
        me = bpy.data.meshes.new(self.name)
        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=.0005)
        self.bm.normal_update()
        self.bm.to_mesh(me)
        for mt in self.mats:
            me.materials.append(mt)
        ob = bpy.data.objects.new(self.name, me)
        bpy.context.scene.collection.objects.link(ob)
        for p in me.polygons:
            p.use_smooth = False
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        bpy.ops.export_scene.gltf(filepath=os.path.join(SRC, self.name + ".gltf"), export_format="GLTF_SEPARATE", use_selection=True,
                                  export_apply=True, export_yup=True)
        print("WROTE", self.name, len(me.polygons), "faces")


def edges(ring):
    for i in range(len(ring)):
        a, b = Vector(ring[i]), Vector(ring[(i + 1) % len(ring)])
        L = (b - a).length
        if L < .05:
            continue
        t = (b - a) / L
        yield i, a, t, Vector((t.y, -t.x)), L  # n: outward for a counter-clockwise ring


def facade(md, ring, front, zr, H, floors, style):
    """A historic façade on every edge: wall, plinth, pilasters, string courses, windows (arched on the ground floor), cornice
    on dentils, attic; floors: storey heights from the ground floor up; style: materials and options."""
    wall, trim = style["wall"], style["trim"]
    g = floors[0]
    for i, a, t, n, L in edges(ring):
        zb = min(zr[i], zr[(i + 1) % len(ring)]) - 1.5
        zg = max(zr[i], zr[(i + 1) % len(ring)])  # the ground floor's floor on this side: the higher corner
        md.oquad(a, t, n, 0, L, 0, zb, H + .9, wall)
        md.obox(a, t, n, 0, L, 0, .12, zb, zg + .55, trim)  # the plinth
        md.obox(a, t, n, -.1, L + .1, 0, .55, H - .55, H, trim)  # the cornice
        md.obox(a, t, n, -.05, L + .05, 0, .3, H - .75, H - .55, trim)  # its bed
        for u in [x * .32 + .16 for x in range(int(L / .32))]:  # the dentils
            md.obox(a, t, n, u - .08, u + .08, .3, .42, H - .82, H - .6, trim)
        md.obox(a, t, n, 0, L, 0, .08, H + .75, H + .9, trim)  # the attic's coping
        if L < 3.5:
            continue
        nb = max(1, round(L / style["bay"]))
        bw = L / nb
        z = zg
        levels = [zg]
        for fh in floors:
            z += fh
            levels.append(z)
        for zl in levels[1:-1]:  # string courses between the storeys
            md.obox(a, t, n, 0, L, 0, .14, zl - .12, zl + .12, trim)
        for k in range(nb + 1):  # pilasters
            u = k * bw
            md.obox(a, t, n, max(u - .3, 0), min(u + .3, L), 0, .16, zg + g, H - .75, trim)
        main = style.get("entrance") and front[i]
        for k in range(nb):
            uc = (k + .5) * bw
            if main and k == nb // 2:  # the entrance: a tall arched opening through the ground floor and the next
                hw = min(bw * .38, 2.8)
                zs = zg + g + floors[1] * .55
                md.arch_panel(a, t, n, uc, hw + .25, .04, zg, zs, trim)
                md.arch_panel(a, t, n, uc, hw, .08, zg, zs, "glass_dark")
                for dx in (-hw * .5, 0, hw * .5):  # its glazing bars
                    md.obox(a, t, n, uc + dx - .04, uc + dx + .04, .08, .12, zg, zs + hw * .9, "frame_dark")
                if style.get("sign"):
                    md.oquad(a, t, n, uc - 3.2, uc + 3.2, .2, zs + hw + .5, zs + hw + 1.5, style["sign"], uvs=[(0, 0), (1, 0), (1, 1), (0, 1)])  # (Blender: v up)
                    md.obox(a, t, n, uc - 3.3, uc + 3.3, 0, .18, zs + hw + .4, zs + hw + 1.6, "frame_dark")
                continue
            # the ground floor: an arched shop opening
            hw = min(bw * .34, 1.8)
            zs = zg + g * .62
            md.arch_panel(a, t, n, uc, hw + .22, .03, zg + .55, zs, trim)
            md.arch_panel(a, t, n, uc, hw, .06, zg + .55, zs, "glass_dark")
            md.obox(a, t, n, uc - .03, uc + .03, .06, .09, zg + .55, zs + hw, "frame_dark")
            # the upper storeys' windows
            for fl, (zl, fh) in enumerate(zip(levels[1:], floors[1:])):
                ww, wh = min(bw * .36, 1.35), fh * .58
                z0 = zl + fh * .2
                if fl == 0 and style.get("balcony") and front[i] and k % 2 == 0:  # a balcony with an iron railing
                    md.obox(a, t, n, uc - ww, uc + ww, 0, .9, z0 - .2, z0, trim)
                    for u in [uc - ww + .05 + .11 * j for j in range(int(2 * ww / .11))]:
                        md.obox(a, t, n, u - .012, u + .012, .84, .87, z0, z0 + 1.0, "iron_black")
                    md.obox(a, t, n, uc - ww, uc + ww, .82, .89, z0 + .98, z0 + 1.04, "iron_black")
                    wh2, zw = wh + z0 - z0 + .25, z0
                else:
                    wh2, zw = wh, z0
                    md.obox(a, t, n, uc - ww / 2 - .12, uc + ww / 2 + .12, 0, .18, zw - .12, zw, trim)  # the sill
                md.oquad(a, t, n, uc - ww / 2, uc + ww / 2, .03, zw, zw + wh2, "glass_dark")
                for u0, u1 in ((uc - ww / 2 - .14, uc - ww / 2), (uc + ww / 2, uc + ww / 2 + .14)):  # the surround
                    md.obox(a, t, n, u0, u1, 0, .08, zw, zw + wh2, trim)
                md.obox(a, t, n, uc - ww / 2 - .14, uc + ww / 2 + .14, 0, .08, zw + wh2, zw + wh2 + .14, trim)
                md.obox(a, t, n, uc - .025, uc + .025, .03, .06, zw, zw + wh2, "frame_dark")  # the casement's middle
                if fl == 0:  # a cornice over the first upper storey's windows
                    md.obox(a, t, n, uc - ww / 2 - .3, uc + ww / 2 + .3, 0, .3, zw + wh2 + .14, zw + wh2 + .32, trim)
                if style.get("shutters"):
                    for u0, u1 in ((uc - ww / 2 - .14 - ww / 2, uc - ww / 2 - .14), (uc + ww / 2 + .14, uc + ww + .14)):
                        md.obox(a, t, n, u0, u1, 0, .05, zw, zw + wh2, style["shutters"])
    md.poly_cap(ring, H + .75, "roof_grey")


def narmanli():
    L = LM["narmanli"]
    md = Model("lm_narmanli")
    facade(md, L["ring"], L["front"], L["zr"], 15.6, [5.4, 4.6, 4.4], {"wall": "plaster_salmon", "trim": "trim_white", "bay": 4.2,
                                                                     "shutters": "shutter_green", "balcony": True, "entrance": True})
    md.write()


def cicek():
    L = LM["cicek"]
    md = Model("lm_cicek")
    facade(md, L["ring"], L["front"], L["zr"], 21.0, [5.6, 4.4, 4.2, 4.0], {"wall": "stone_cream", "trim": "trim_white", "bay": 3.6,
                                                                          "balcony": True, "entrance": True, "sign": "sign_cicek"})
    md.write()


def min_rect(ring):
    """The footprint's long axis (unit 2D) from its minimum-area bounding rectangle, and its extents along and across."""
    best = None
    for i, a, t, n, L in edges(ring):
        us = [Vector(p).dot(t) for p in ring]
        ws = [Vector(p).dot(Vector((-t.y, t.x))) for p in ring]
        area = (max(us) - min(us)) * (max(ws) - min(ws))
        if best is None or area < best[0]:
            best = (area, t, (min(us), max(us)), (min(ws), max(ws)))
    _, t, (u0, u1), (w0, w1) = best
    if u1 - u0 < w1 - w0:  # the long side as the axis
        t2 = Vector((-t.y, t.x))
        return t2, (w0, w1), (-u1, -u0)
    return t, (u0, u1), (w0, w1)


def antuan():
    L = LM["antuan"]
    md = Model("lm_antuan")
    ring = L["ring"]
    ax, (u0, u1), (w0, w1) = min_rect(ring)
    side = Vector((-ax.y, ax.x))
    # its front: the short side towards the avenue (make_istiklal: the avenue lies to the church's north-east and its
    # front faces İstiklal through the gate building)
    ist = Vector(L.get("to_avenue", (1.0, .6))).normalized()
    if ax.dot(ist) < 0:
        ax, (u0, u1), side, (w0, w1) = -ax, (-u1, -u0), -side, (-w1, -w0)
    W, Ln = w1 - w0, u1 - u0
    wc = (w0 + w1) / 2
    zf = 0.0  # the front's ground: the avenue side is the low side here? take the footprint's corners nearest the front
    fr = sorted(range(len(ring)), key=lambda i: -Vector(ring[i]).dot(ax))[:4]
    zf = max(L["zr"][i] for i in fr)
    zback = max(L["zr"])
    origin = ax * u0 + side * w0  # the back-right corner; the frame: t = ax (towards the front), n = -side (right)

    def P(u, w, z):
        q = ax * u + side * w
        return (q.x, q.y, z)
    eave, ridge = zf + 15.0, zf + 21.0
    # the nave's walls: the two long sides and the back, brick from below the ground to the eaves
    o = Vector((0, 0))
    for (pa, pb) in (((u0, w0), (u1, w0)), ((u1, w1), (u0, w1)), ((u0, w1), (u0, w0))):
        a = ax * pa[0] + side * pa[1]
        b = ax * pb[0] + side * pb[1]
        t = (b - a).normalized()
        n = Vector((t.y, -t.x))
        Lw = (b - a).length
        md.oquad(a, t, n, 0, Lw, 0, -1.5, eave, "brick_red")
        for zb in [zf + 1.2 + 1.6 * k for k in range(9)]:  # the cream stone bands
            md.obox(a, t, n, 0, Lw, 0, .04, zb, zb + .22, "stone_cream")
        md.obox(a, t, n, -.2, Lw + .2, 0, .35, eave - .4, eave, "stone_cream")  # the eaves' cornice
        if Lw > 20:  # buttresses and lancet windows between them
            nbay = max(3, round(Lw / 4.6))
            bw = Lw / nbay
            for k in range(nbay + 1):
                md.obox(a, t, n, k * bw - .35, k * bw + .35, 0, .7, -1.5, eave - 2.5, "brick_red")
                md.obox(a, t, n, k * bw - .4, k * bw + .4, 0, .75, eave - 2.6, eave - 2.3, "stone_cream")
            for k in range(nbay):
                uc = (k + .5) * bw
                md.arch_panel(a, t, n, uc, .95, .03, zf + 5.0, zf + 10.5, "stone_cream", pointed=True)
                md.arch_panel(a, t, n, uc, .75, .06, zf + 5.2, zf + 10.5, "glass_dark", pointed=True)
    # the roof: two slopes from the eaves to the ridge along the axis
    for s in (1, -1):
        we, wr = (w1 if s > 0 else w0) + .4 * s, wc
        q = [P(u0 - .3, we, eave), P(u1, we, eave), P(u1, wr, ridge), P(u0 - .3, wr, ridge)]
        up = side * s
        md.face(q, "slate", want=(up.x, up.y, 1.5))
    md.face([P(u0, w0, eave), P(u0, w1, eave), P(u0, wc, ridge)], "brick_red", want=(-ax.x, -ax.y, 0))  # the back gable
    # the front: a gable wall to 24 m, the portal, the rose window, two turrets with pinnacles
    a = ax * u1 + side * w1
    b = ax * u1 + side * w0
    t = (b - a).normalized()
    n = ax.copy()
    md.oquad(a, t, n, 0, W, 0, -1.5, eave, "brick_red")
    gtop = zf + 24.0
    md.face([P(u1, w1, eave), P(u1, w0, eave), P(u1, wc, gtop)], "brick_red", want=(ax.x, ax.y, 0))
    for zb in [zf + 1.2 + 1.6 * k for k in range(9)]:
        md.obox(a, t, n, 0, W, 0, .04, zb, zb + .22, "stone_cream")
    # the gable's coping and its turquoise band (the photograph: a tiled frieze under the gable's edge)
    for s in (0, 1):
        pa = Vector((0, eave)) if s == 0 else Vector((W, eave))
        pb = Vector((W / 2, gtop))
        steps = 40
        for k in range(steps):
            f0, f1 = k / steps, (k + 1) / steps
            u_a, z_a = pa.x + (pb.x - pa.x) * f0, pa.y + (pb.y - pa.y) * f0
            u_b = pa.x + (pb.x - pa.x) * f1
            md.obox(a, t, n, min(u_a, u_b), max(u_a, u_b), 0, .35, z_a - .2, z_a + .35, "stone_cream")
            md.obox(a, t, n, min(u_a, u_b), max(u_a, u_b), 0, .12, z_a - 1.0, z_a - .4, "tile_teal")
    md.obox(a, t, n, 0, W, 0, .3, eave - .3, eave + .1, "stone_cream")
    uc = W / 2
    md.arch_panel(a, t, n, uc, 2.6, .05, zf, zf + 5.2, "stone_cream", pointed=True)  # the portal
    md.arch_panel(a, t, n, uc, 2.0, .2, zf, zf + 5.0, "wood_door", pointed=True)
    md.obox(a, t, n, uc - 2.4, uc + 2.4, 0, .5, zf + 5.0, zf + 5.3, "stone_cream")
    md.face([P(u1 + .52, w1 - (uc - 2.9), zf + 6.9), P(u1 + .52, w1 - (uc + 2.9), zf + 6.9), P(u1 + .52, w1 - uc, zf + 10.2)], "stone_cream",
            want=(ax.x, ax.y, 0))  # the gablet over the portal
    for sx in (-1, 1):  # the side doors and their small rose windows
        us = uc + sx * W * .3
        md.arch_panel(a, t, n, us, 1.0, .05, zf, zf + 3.2, "stone_cream", pointed=True)
        md.arch_panel(a, t, n, us, .75, .12, zf, zf + 3.0, "wood_door", pointed=True)
        md.arch_panel(a, t, n, us, 1.2, .04, zf + 6.4, zf + 7.6, "stone_cream")
        md.arch_panel(a, t, n, us, 1.0, .07, zf + 6.4, zf + 7.6, "glass_dark")
    zr_ = zf + 13.6  # the rose window: a cream ring, dark glass, spokes
    for r, w_, m in ((3.1, .05, "stone_cream"), (2.6, .09, "glass_dark")):
        ctr = a + t * uc + n * w_
        pts = [(ctr.x + t.x * r * math.cos(2 * math.pi * k / 32), ctr.y + t.y * r * math.cos(2 * math.pi * k / 32), zr_ + r * math.sin(2 * math.pi * k / 32)) for k in range(32)]
        f = md.face(pts, m, want=(n.x, n.y, 0))
        bmesh.ops.triangulate(md.bm, faces=[f], quad_method="BEAUTY", ngon_method="EAR_CLIP")
    for k in range(12):
        an = 2 * math.pi * k / 12
        c1 = (uc + .5 * math.cos(an), zr_ + .5 * math.sin(an))
        c2 = (uc + 2.55 * math.cos(an), zr_ + 2.55 * math.sin(an))
        for f_ in range(6):
            ff = f_ / 6
            u_, z_ = c1[0] + (c2[0] - c1[0]) * ff, c1[1] + (c2[1] - c1[1]) * ff
            md.obox(a, t, n, u_ - .07, u_ + .07, .09, .15, z_ - .07, z_ + .07, "stone_cream")
    md.arch_panel(a, t, n, uc, .55, .14, zr_ - .5, zr_, "stone_cream")
    for sx in (0, W):  # the turrets at the front corners, with octagonal pinnacles
        q = a + t * sx
        cx, cy = q.x - n.x * .4, q.y - n.y * .4
        md.obox(Vector((cx, cy)), t, n, -.8, .8, -.8, .8, -1.5, gtop - 2.0, "brick_red")
        for zb in [zf + 1.2 + 1.6 * k for k in range(14)]:
            md.obox(Vector((cx, cy)), t, n, -.82, .82, -.82, .82, zb, zb + .22, "stone_cream")
        md.obox(Vector((cx, cy)), t, n, -.95, .95, -.95, .95, gtop - 2.0, gtop - 1.6, "stone_cream")
        md.cyl(cx, cy, gtop - 1.6, gtop + 1.2, .6, .6, "stone_cream", seg=8)
        md.cyl(cx, cy, gtop + 1.2, gtop + 4.5, .7, 0.0, "stone_cream", seg=8)
    md.cyl(*P(u1 + .2, wc, 0)[:2], gtop, gtop + 1.6, .12, .12, "stone_cream", seg=6)  # the cross on the gable
    q = P(u1 + .2, wc, 0)
    md.obox(Vector(q[:2]), t, n, -.5, .5, -.1, .1, gtop + 1.0, gtop + 1.2, "stone_cream")
    md.write()


def galatasaray_gate():
    G = LM["galatasaray_gate"]
    md = Model("lm_galatasaray_gate")
    ang = math.radians(G["axis"])
    t = Vector((math.cos(ang), math.sin(ang)))
    n = Vector((t.y, -t.x))
    o = Vector((0, 0))
    gw = 3.2  # half the gate's opening
    for s in (-1, 1):  # the pylons: stone, a cornice, a ball and a lamp
        uc = s * (gw + .9)
        md.obox(o, t, n, uc - .9, uc + .9, -.9, .9, -1.0, .6, "stone_cream")
        md.obox(o, t, n, uc - .75, uc + .75, -.75, .75, .6, 6.4, "stone_cream")
        for zb in (1.6, 2.6, 3.6, 4.6):  # rustication
            md.obox(o, t, n, uc - .78, uc + .78, -.78, .78, zb, zb + .12, "trim_white")
        md.obox(o, t, n, uc - .95, uc + .95, -.95, .95, 6.4, 6.8, "trim_white")
        md.obox(o, t, n, uc - .7, uc + .7, -.7, .7, 6.8, 7.3, "stone_cream")
        p = o + t * uc
        md.cyl(p.x, p.y, 7.3, 7.6, .35, .3, "iron_black", seg=10)
        md.sphere(p.x, p.y, 7.95, .4, "lamp_glow")
    # the gate: two leaves of green bars, a frieze of rings, the arch with the crest
    for k in range(int(2 * gw / .13)):
        u = -gw + .065 + k * .13
        md.obox(o, t, n, u - .018, u + .018, -.018, .018, .1, 4.6, "iron_green")
        md.obox(o, t, n, u - .03, u + .03, -.03, .03, 4.6, 4.85, "gilt")  # the spear heads
    for z in (.1, 1.0, 3.7, 4.5):
        md.obox(o, t, n, -gw, gw, -.04, .04, z, z + .08, "iron_green")
    md.obox(o, t, n, -.04, .04, -.05, .05, .1, 4.6, "iron_green")  # the leaves' meeting
    for k in range(14):  # the arch over the gate
        a0, a1 = math.pi * k / 14, math.pi * (k + 1) / 14
        u0, z0 = -gw * math.cos(a0), 4.9 + 1.6 * math.sin(a0)
        u1, z1 = -gw * math.cos(a1), 4.9 + 1.6 * math.sin(a1)
        md.obox(o, t, n, min(u0, u1), max(u0, u1) + .02, -.05, .05, min(z0, z1), max(z0, z1) + .1, "iron_green")
    md.obox(o, t, n, -gw, gw, -.05, .05, 4.85, 4.95, "iron_green")
    c = o
    for s in (1, -1):  # the crest: a gilt disc on both faces
        ctr = c + n * (.07 * s)
        pts = [(ctr.x + t.x * .55 * math.cos(2 * math.pi * k / 20), ctr.y + t.y * .55 * math.cos(2 * math.pi * k / 20), 5.75 + .55 * math.sin(2 * math.pi * k / 20)) for k in range(20)]
        f = md.face(pts, "gilt", want=(n.x * s, n.y * s, 0))
        bmesh.ops.triangulate(md.bm, faces=[f], quad_method="BEAUTY", ngon_method="EAR_CLIP")
    # the railing along the grounds: a low stone wall, posts every 3.5 m, green bars, outside the gate's pylons
    F = [Vector((x, y)) for x, y, _ in G["fence"]]
    Z = [z for _, _, z in G["fence"]]
    acc = 0.0
    for i in range(len(F) - 1):
        a, b = F[i], F[i + 1]
        L = (b - a).length
        if L < .05:
            continue
        tt = (b - a) / L
        nn = Vector((tt.y, -tt.x))
        mid = (a + b) / 2
        if abs(mid.dot(t)) < gw + 2.0 and abs(mid.dot(n)) < 4:  # the gate's span
            acc += L
            continue
        z0 = min(Z[i], Z[i + 1])
        md.obox(a, tt, nn, 0, L, -.3, .3, z0 - 1.0, max(Z[i], Z[i + 1]) + .8, "stone_cream")
        for k in range(int(L / .15)):
            u = .075 + k * .15
            zz = Z[i] + (Z[i + 1] - Z[i]) * u / L + .8
            md.obox(a, tt, nn, u - .013, u + .013, -.013, .013, zz, zz + 1.9, "iron_green")
            md.obox(a, tt, nn, u - .022, u + .022, -.022, .022, zz + 1.9, zz + 2.05, "gilt")
        for zz in (1.0, 2.5):
            md.obox(a, tt, nn, 0, L, -.03, .03, z0 + zz, z0 + zz + .05, "iron_green")
        acc += L
        if int((acc - L) / 3.5) != int(acc / 3.5):  # a post
            md.obox(b, tt, nn, -.3, .3, -.3, .3, z0 - 1.0, Z[i + 1] + 2.9, "stone_cream")
            md.obox(b, tt, nn, -.36, .36, -.36, .36, Z[i + 1] + 2.9, Z[i + 1] + 3.1, "trim_white")
    md.write()


for name, fn in (("narmanli", narmanli), ("cicek", cicek), ("antuan", antuan), ("galatasaray_gate", galatasaray_gate)):
    if not ONLY or name in ONLY:
        fn()
