# U50.2b: the street's life, modelled in Blender to real dimensions and written as glTF (metres, x forward, z up from
# the ground; Import/street/<name>.gltf). Material slots are named for the Unreal import (import_street.py):
#   vehicles   sedan (4.5 m), hatch (4.1 m), suv (4.6 m), taxi (the sedan in Istanbul's yellow with its roof sign),
#              van (a 5 m panel van, the dolmuş), bus (a 12 m city bus), tram (Taksim-Tünel's red and cream tram, 10 m)
#              bodies lofted from cross-sections along the car (beltline, roof line, tumblehome, wheel arches), glass
#              where the cabin is, tyres and rims, lamps (lit at night)
#   roofs      dish (an 80 cm satellite dish towards Türksat), solar (a solar water heater: two panels and its tank),
#              antenna (a TV mast with a yagi), chimney, ac_roof (a condenser), ac (a split unit's outdoor box, on walls)
#   signs      sign_00 .. sign_31, shop signs from make_signs.py's atlas (U54.4)
#   balconies  balcony_bar (a steel railing), balcony_wall (a plastered parapet), balcony_glass (closed in with glass)
#              on a 2.6 m slab (U53.4)
#   furniture  bench (wooden slats on cast iron), bin (a steel litter bin), bollards (four black posts)
#   boats      ferry (Şehir Hatları's vapur, 70 m: white hull and decks, the funnel, the wheelhouse), ship (a 140 m
#              freighter going up or down the Bosphorus), boat (an 8 m fishing boat)
# Run: /Applications/Blender.app/Contents/MacOS/Blender -b --python Tools/make_street.py
import math
import os

import bmesh
import bpy
from mathutils import Vector

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "street")


class Model:
    def __init__(self, name):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.name, self.bm = name, bmesh.new()
        self.uv = self.bm.loops.layers.uv.new("UV")
        self.mats, self.idx = [], {}

    def mat(self, m):
        if m not in self.idx:
            self.idx[m] = len(self.mats)
            self.mats.append(bpy.data.materials.get(m) or bpy.data.materials.new(m))
        return self.idx[m]

    def poly(self, pts, m):
        """A face from points (counter-clockwise seen from outside), uv by box projection in metres."""
        vs = [self.bm.verts.new(Vector(p)) for p in pts]
        try:
            f = self.bm.faces.new(vs)
        except ValueError:
            return None
        f.material_index = self.mat(m)
        f.normal_update()
        n = f.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        a, b = [(1, 2), (0, 2), (0, 1)][ax]
        for loop in f.loops:
            loop[self.uv].uv = (loop.vert.co[a], loop.vert.co[b])
        return f

    def box(self, c0, c1, m, top=None):
        (x0, y0, z0), (x1, y1, z1) = c0, c1
        self.poly([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], top or m)
        self.poly([(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)], m)
        self.poly([(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], m)
        self.poly([(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)], m)
        self.poly([(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], m)
        self.poly([(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)], m)

    def obox(self, centre, axes, half, m):
        """An oriented box: centre, three unit axes, half sizes."""
        c, (u, v, w) = Vector(centre), [Vector(a) for a in axes]
        hu, hv, hw = half
        P = lambda i, j, k: c + u * hu * i + v * hv * j + w * hw * k  # noqa: E731
        for q in ((P(-1, -1, 1), P(1, -1, 1), P(1, 1, 1), P(-1, 1, 1)), (P(-1, 1, -1), P(1, 1, -1), P(1, -1, -1), P(-1, -1, -1)),
                  (P(-1, -1, -1), P(1, -1, -1), P(1, -1, 1), P(-1, -1, 1)), (P(1, 1, -1), P(-1, 1, -1), P(-1, 1, 1), P(1, 1, 1)),
                  (P(1, -1, -1), P(1, 1, -1), P(1, 1, 1), P(1, -1, 1)), (P(-1, 1, -1), P(-1, -1, -1), P(-1, -1, 1), P(-1, 1, 1))):
            self.poly(q, m)

    def cyl(self, a, b, r, m, sides=12, caps=True, cap_m=None, r2=None):
        """A cylinder (a cone with r2) from a to b."""
        a, b = Vector(a), Vector(b)
        d = (b - a).normalized()
        s = d.orthogonal().normalized()
        u = d.cross(s)
        r2 = r if r2 is None else r2
        ring = lambda c, rr: [c + (s * math.cos(2 * math.pi * k / sides) + u * math.sin(2 * math.pi * k / sides)) * rr for k in range(sides)]  # noqa: E731
        ra, rb = ring(a, r), ring(b, r2)
        for k in range(sides):
            self.poly([ra[k], ra[(k + 1) % sides], rb[(k + 1) % sides], rb[k]], m)
        if caps:
            self.poly(list(reversed(ra)), cap_m or m)
            if r2 > 1e-4:
                self.poly(rb, cap_m or m)

    def lathe(self, cx, cy, z0, profile, m, sides=24):
        """Revolve [(r, dz), ...] round the vertical through (cx, cy, z0)."""
        rings = [[(cx + r * math.cos(2 * math.pi * k / sides), cy + r * math.sin(2 * math.pi * k / sides), z0 + z) for k in range(sides)] for r, z in profile]
        for r0, r1 in zip(rings, rings[1:]):
            for k in range(sides):
                self.poly([r0[k], r0[(k + 1) % sides], r1[(k + 1) % sides], r1[k]], m)

    def loft(self, sections, mat_of):
        """Rings (lists of points, same count) along the body; mat_of(i, k) names the material of the face between ring
        i and i + 1 at edge k; both ends closed."""
        n = len(sections[0])
        for i in range(len(sections) - 1):
            A, B = sections[i], sections[i + 1]
            for k in range(n):
                self.poly([A[k], A[(k + 1) % n], B[(k + 1) % n], B[k]], mat_of(i, k))
        self.poly(sections[0], mat_of(-1, -1))
        self.poly(list(reversed(sections[-1])), mat_of(-2, -2))

    def write(self):
        me = bpy.data.meshes.new(self.name)
        # welded, then every closed piece (more than three faces) turned outwards; single panes keep their winding
        bmesh.ops.remove_doubles(self.bm, verts=self.bm.verts, dist=1e-5)
        seen = set()
        for f0 in self.bm.faces:
            if f0.index in seen or f0 in seen:
                continue
            island, todo = [], [f0]
            seen.add(f0)
            while todo:
                f = todo.pop()
                island.append(f)
                for e in f.edges:
                    for g in e.link_faces:
                        if g not in seen:
                            seen.add(g)
                            todo.append(g)
            if len(island) > 3:
                bmesh.ops.recalc_face_normals(self.bm, faces=island)
        self.bm.normal_update()
        self.bm.to_mesh(me)
        self.bm.free()
        for m in self.mats:
            me.materials.append(m)
        ob = bpy.data.objects.new(self.name, me)
        bpy.context.scene.collection.objects.link(ob)
        me.shade_smooth()  # smooth over the bodies' curves, sharp at their creases (over 35°)
        me.set_sharp_from_angle(angle=math.radians(35))
        bpy.ops.object.select_all(action="DESELECT")
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        os.makedirs(OUT, exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, self.name + ".gltf"), export_format="GLTF_SEPARATE", use_selection=True,
                                  export_yup=True, export_texcoords=True, export_normals=True, export_materials="EXPORT",
                                  export_cameras=False, export_lights=False)
        print("STREET", self.name, len(me.polygons), "faces")


# ---------------------------------------------------------------- vehicles
def interp(table, x):
    """Piecewise linear through [(x, y), ...]."""
    if x <= table[0][0]:
        return table[0][1]
    for (x0, y0), (x1, y1) in zip(table, table[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / max(x1 - x0, 1e-9)
    return table[-1][1]


def car(name, L, W, belt, roof, wheels, r_wheel, glass_x, paint="paint", step=.08, pillars=(), clear=.2, sign=False):
    """belt and roof: [(x, z)] along the car from the rear (x = 0) to the nose (x = L); roof None outside the cabin is
    the belt; wheels: their x; glass_x: (x0, x1) of the side windows; pillars: x ranges painted inside them."""
    m = Model(name)
    hw = W / 2
    xs = [0.0] + [min(L, k * step) for k in range(1, int(L / step) + 1)]
    if xs[-1] < L:
        xs.append(L)
    secs, zr_list = [], []
    for x in xs:
        end = min(x, L - x)
        w = hw * (1 - .1 * max(0, 1 - end / .45) ** 2)  # rounded at the ends
        zb = interp(belt, x)
        zr = max(zb + .02, interp(roof, x))
        z0 = clear
        for wx in wheels:  # the wheel arches
            dx = abs(x - wx)
            if dx < r_wheel + .08:
                z0 = max(z0, r_wheel + math.sqrt((r_wheel + .08) ** 2 - dx ** 2))
        z0 = min(z0, zb - .1)
        top_w = w * (.78 if zr > zb + .1 else .94)
        bot = z0 + min(.15, (zb - z0) / 3)
        ring = [(x, -w * .93, z0), (x, w * .93, z0), (x, w, bot), (x, w, zb - .06), (x, w * .97, zb), (x, top_w, zr), (x, -top_w, zr),
                (x, -w * .97, zb), (x, -w, zb - .06), (x, -w, bot)]
        secs.append(ring)
        zr_list.append(zr)

    def mat_of(i, k):
        if i < 0:
            return paint
        x = (xs[i] + xs[i + 1]) / 2
        slope = abs(zr_list[i + 1] - zr_list[i]) / max(xs[i + 1] - xs[i], 1e-6)
        cabin = zr_list[i] > interp(belt, xs[i]) + .1 and zr_list[i + 1] > interp(belt, xs[i + 1]) + .1
        if k in (4, 6) and cabin and glass_x[0] <= x <= glass_x[1] and not any(a <= x <= b for a, b in pillars):
            return "glass"  # the side windows
        if k == 5 and cabin and slope > .45:
            return "glass"  # the windscreen and the rear window
        if k == 0:
            return "under"
        return paint

    m.loft(secs, mat_of)
    # tyres and rims (the rims a little in from the body's side), lamps, grille, plates, mirrors
    for wx in wheels:
        for sgn in (-1, 1):
            y0, y1 = sgn * (hw - .24), sgn * (hw - .02)
            m.cyl((wx, y0, r_wheel), (wx, y1, r_wheel), r_wheel, "rubber", sides=16, cap_m="rubber")
            m.cyl((wx, y1, r_wheel), (wx, y1 + sgn * .012, r_wheel), r_wheel * .62, "rim", sides=12)
    zl = interp(belt, L) - .12
    for sgn in (-1, 1):
        m.box((L - .04, sgn * hw * .62 - .17, zl - .07), (L + .01, sgn * hw * .62 + .17, zl + .07), "lamp_front")
        zt = interp(belt, 0) - .1
        m.box((-.01, sgn * hw * .66 - .16, zt - .08), (.04, sgn * hw * .66 + .16, zt + .06), "lamp_rear")
        xm = glass_x[1] - .05  # the door mirrors
        m.box((xm - .1, sgn * (hw - .02), interp(belt, xm) + .03), (xm + .02, sgn * (hw + .14), interp(belt, xm) + .14), paint)
    m.box((L - .03, -hw * .4, zl - .22), (L + .015, hw * .4, zl - .02), "trim")  # grille
    m.box((L - .02, -.26, clear + .2), (L + .02, .26, clear + .31), "plate")
    m.box((-.02, -.26, clear + .38), (.02, .26, clear + .49), "plate")
    if sign:  # the taxi's roof sign, lit at night
        zt = max(z for _, z in roof)
        xc = (glass_x[0] + glass_x[1]) / 2
        m.box((xc - .18, -.33, zt), (xc + .18, .33, zt + .2), "sign")
    m.write()


SEDAN_BELT = [(0, .9), (.6, .95), (3.3, .92), (4.5, .78)]
car("sedan", 4.5, 1.78, SEDAN_BELT, [(.9, 0), (.95, .98), (1.55, 1.42), (2.65, 1.44), (3.25, .98), (3.3, 0)], (.85, 3.55), .31, (1.05, 3.15),
    pillars=((2.0, 2.12),))
car("taxi", 4.5, 1.78, SEDAN_BELT, [(.9, 0), (.95, .98), (1.55, 1.42), (2.65, 1.44), (3.25, .98), (3.3, 0)], (.85, 3.55), .31, (1.05, 3.15),
    paint="paint_taxi", pillars=((2.0, 2.12),), sign=True)
car("hatch", 4.1, 1.74, [(0, .98), (.5, .97), (2.95, .92), (4.1, .78)], [(0, 0), (.05, 1.0), (.4, 1.44), (2.25, 1.47), (2.9, .95), (2.95, 0)],
    (.72, 3.3), .31, (.35, 2.8), pillars=((1.55, 1.67),))
car("suv", 4.6, 1.86, [(0, 1.08), (.4, 1.08), (3.4, 1.02), (4.6, .92)], [(0, 0), (.05, 1.1), (.3, 1.68), (2.8, 1.7), (3.45, 1.1), (3.5, 0)],
    (.85, 3.65), .36, (.25, 3.35), pillars=((1.75, 1.88), (.95, 1.05)), clear=.24)
car("van", 5.0, 1.9, [(0, 1.1), (4.3, 1.08), (5.0, .95)], [(0, 1.95), (3.9, 1.98), (4.45, 1.12), (4.5, 0)], (.9, 4.1), .33, (1.6, 4.35),
    pillars=((2.9, 3.0),), clear=.22)
car("bus", 12.0, 2.55, [(0, 1.15), (12.0, 1.1)], [(0, 3.05), (11.85, 3.05), (12.0, 2.6)], (2.6, 8.6), .5, (.4, 11.9), paint="bus_white",
    pillars=tuple((x, x + .12) for x in (1.9, 3.55, 5.2, 6.85, 8.5, 10.15)), clear=.32, step=.15)
car("tram", 10.0, 2.2, [(0, 1.25), (10.0, 1.25)], [(0, 3.0), (10.0, 3.0)], (3.0, 7.0), .4, (.5, 9.5), paint="tram_red",
    pillars=tuple((x, x + .14) for x in (1.6, 2.7, 3.8, 4.9, 6.0, 7.1, 8.2)), clear=.35, step=.15)

# ---------------------------------------------------------------- roofs and walls
m = Model("dish")  # 80 cm offset dish on a wall mount, facing +x (south-south-east by the placement), 35° up
c = Vector((.25, 0, .95))
axis = Vector((math.cos(math.radians(35)), 0, math.sin(math.radians(35))))
s_ = Vector((0, 1, 0))
u_ = axis.cross(s_)
rings = []
for rr, dd in ((0, -.09), (.15, -.075), (.28, -.04), (.4, 0)):  # the paraboloid, concave towards +axis
    rings.append([c + axis * dd + (s_ * math.cos(2 * math.pi * k / 20) + u_ * math.sin(2 * math.pi * k / 20) * 1.1) * rr for k in range(20)])
for r0, r1 in zip(rings, rings[1:]):
    for k in range(20):
        m.poly([r0[k], r0[(k + 1) % 20], r1[(k + 1) % 20], r1[k]], "dish")
        m.poly([r1[k], r1[(k + 1) % 20], r0[(k + 1) % 20], r0[k]], "dish")
m.cyl(c + axis * .02 - u_ * .38, c + axis * .42, .012, "metal_grey", sides=6)  # the LNB arm
lnb = c + axis * .42
m.box((lnb.x - .04, -.03, lnb.z - .04), (lnb.x + .04, .03, lnb.z + .04), "metal_grey")
m.cyl((0, 0, 0), (0, 0, .95), .03, "metal_grey", sides=8)
m.cyl((0, 0, .9), c - axis * .08, .025, "metal_grey", sides=6)
m.box((-.2, -.2, 0), (.2, .2, .03), "metal_grey")
m.write()

m = Model("solar")  # a thermosiphon solar water heater: two 1 x 2 m panels at 40°, the 150 l tank over them
tilt = math.radians(40)
for yc in (-.55, .55):
    p0 = Vector((-.8, yc, .25))
    up = Vector((-math.cos(tilt), 0, math.sin(tilt)))  # the panels rise towards -x (facing +x, the sun)
    m.obox(p0 + up * 1.0 + Vector((.8, 0, 0)), (up, (0, 1, 0), up.cross(Vector((0, 1, 0)))), (1.0, .5, .04), "solar_frame")
    q = p0 + up * 1.0 + Vector((.8, 0, 0)) + up.cross(Vector((0, 1, 0))) * -.045
    m.obox(q, (up, (0, 1, 0), up.cross(Vector((0, 1, 0)))), (.96, .47, .005), "solar_glass")
top_ = Vector((.8, 0, .25)) + Vector((-math.cos(tilt), 0, math.sin(tilt))) * 2.0
m.cyl((top_.x - .25, -1.05, top_.z + .3), (top_.x - .25, 1.05, top_.z + .3), .29, "tank_white", sides=16)
for yy in (-.9, 0, .9):  # the frame's legs
    m.box((.75, yy - .03, 0), (.85, yy + .03, .3), "metal_grey")
    m.box((top_.x - .35, yy - .03, 0), (top_.x - .25, yy + .03, top_.z + .05), "metal_grey")
m.write()

m = Model("antenna")  # a 3 m mast and a UHF yagi (boom with eight elements)
m.cyl((0, 0, 0), (0, 0, 3.0), .02, "metal_grey", sides=6)
m.cyl((-.8, 0, 2.8), (.8, 0, 2.8), .012, "metal_grey", sides=4, caps=False)
for k in range(8):
    x = -.75 + k * .21
    m.cyl((x, -.22 + k * .015, 2.8), (x, .22 - k * .015, 2.8), .005, "metal_grey", sides=4, caps=False)
for a_ in (0, 2.1, 4.2):  # guy wires to the roof
    m.cyl((0, 0, 2.2), (1.2 * math.cos(a_), 1.2 * math.sin(a_), 0), .004, "metal_grey", sides=3, caps=False)
m.write()

m = Model("chimney")  # brick, a concrete cap on four posts
m.box((-.3, -.3, 0), (.3, .3, 1.1), "brick")
m.box((-.38, -.38, 1.1), (.38, .38, 1.16), "concrete")
for sx in (-.25, .25):
    for sy in (-.25, .25):
        m.box((sx - .04, sy - .04, 1.16), (sx + .04, sy + .04, 1.36), "concrete")
m.box((-.42, -.42, 1.36), (.42, .42, 1.42), "concrete")
m.write()

m = Model("ac_roof")  # a VRF condenser: a grey box with its fan on top
m.box((-.45, -.6, .1), (.45, .6, 1.2), "ac_body")
m.cyl((0, 0, 1.2), (0, 0, 1.24), .38, "dark_metal", sides=20)
for sx in (-.35, .35):
    m.box((sx - .04, -.55, 0), (sx + .04, .55, .1), "metal_grey")
m.write()

m = Model("ac")  # a split unit's outdoor box on its brackets, its fan facing +x (out of the wall at x = 0)
m.box((.05, -.4, 0), (.33, .4, .55), "ac_body")
m.cyl((.33, -.08, .28), (.335, -.08, .28), .2, "dark_metal", sides=20)
m.box((.33, .16, .05), (.335, .37, .5), "ac_grille")
for sy in (-.3, .3):
    m.box((0, sy - .015, -.05), (.36, sy + .015, -.01), "metal_grey")
m.cyl((.05, .35, .4), (0, .35, .4), .012, "trim", sides=6)  # the pipes into the wall
m.write()

# ---------------------------------------------------------------- the façade kit (U54.2)
# Pieces set into the window openings the city builder cuts in the plastered walls (its KIT_HOLES must match): x out
# of the wall's face (x = 0), into the wall below 0; y along the wall; z up from the storey's floor (3 m storeys).
#   win_apt      a 1960s-90s apartment's window: opening 1.40 x 1.65 m from 0.90 m, its reveal 18 cm deep, the
#                roller-shutter box at its head (20 cm), a white uPVC frame of two sashes, the glass 13 cm in, a marble
#                sill 5 cm out; win_apt_s1, win_apt_s2: its shutter a third and two thirds down
#   win_aptw     (U54.4) its wide version, 2.10 m, three sashes; win_aptw_s1 its shutter part down; win_apt_g,
#                win_aptw_g with a wrought-iron grille on the wall (the lower storeys of the photos)
#   door_apt     the balcony door: opening 1.20 x 2.55 m from the floor, a uPVC door with a lower panel and a side light
#   win_lev      a Beyoğlu Levantine window: opening 1.00 x 2.00 m from 0.60 m, 25 cm reveal, a stone surround 15 cm
#                wide and 5 cm out, a cornice cap over it, a stone sill, a painted timber window of two casements with
#                three glazing bars each, louvred timber shutters open on the wall either side
#   door_lev     its balcony door: opening 1.10 x 2.60 m, the same surround and shutters
APT_WIN, APT_DOOR = (.70, .90, 2.55), (.60, 0.0, 2.55)  # half width, bottom, top of the opening
APT_WIDE = (1.05, .90, 2.55)  # U54.4: the wide three-sash window of the photos
LEV_WIN, LEV_DOOR = (.50, .60, 2.60), (.55, 0.0, 2.60)


def reveal(m, hw, z0, z1, d, mat="reveal"):
    """The opening's four inner faces, d deep (the wall's thickness seen through the opening)."""
    m.poly([(0, -hw, z0), (-d, -hw, z0), (-d, -hw, z1), (0, -hw, z1)], mat)
    m.poly([(0, hw, z1), (-d, hw, z1), (-d, hw, z0), (0, hw, z0)], mat)
    m.poly([(0, -hw, z1), (-d, -hw, z1), (-d, hw, z1), (0, hw, z1)], mat)
    m.poly([(0, hw, z0), (-d, hw, z0), (-d, -hw, z0), (0, -hw, z0)], mat)
    m.poly([(-d, -hw, z0), (-d, hw, z0), (-d, hw, z1), (-d, -hw, z1)], "interior")  # the room behind, dark


def frame(m, x, hw, z0, z1, w, mat, mullions=(), bars=()):
    """A window frame in the plane x: its outer members w wide, vertical mullions at y, horizontal bars at z."""
    t = .06
    m.box((x - t, -hw, z0), (x, hw, z0 + w), mat)
    m.box((x - t, -hw, z1 - w), (x, hw, z1), mat)
    m.box((x - t, -hw, z0), (x, -hw + w, z1), mat)
    m.box((x - t, hw - w, z0), (x, hw, z1), mat)
    for y in mullions:
        m.box((x - t, y - w / 2, z0), (x, y + w / 2, z1), mat)
    for z in bars:
        m.box((x - t + .01, -hw, z - w / 3), (x - .01, hw, z + w / 3), mat)
    m.poly([(x - t / 2, -hw, z0), (x - t / 2, hw, z0), (x - t / 2, hw, z1), (x - t / 2, -hw, z1)], "glass_win")


def apt_window(name, shut, wide=False, grille=False):
    m = Model(name)
    hw, z0, z1 = APT_WIDE if wide else APT_WIN
    zb = z1 - .2  # the shutter box's underside
    reveal(m, hw, z0, z1, .18)
    m.box((-.18, -hw, zb), (-.02, hw, z1), "shutter_box")
    frame(m, -.10, hw, z0, zb, .065, "upvc", mullions=(-hw / 3, hw / 3) if wide else (0.0,))
    if shut > 0:  # the roller shutter let down: horizontal slats in front of the glass
        zs = zb - shut * (zb - z0)
        m.box((-.05, -hw + .02, zs), (-.03, hw - .02, zb), "shutter")
        for z in [zs + k * .045 for k in range(int((zb - zs) / .045))]:
            m.box((-.03, -hw + .02, z), (-.025, hw - .02, z + .01), "shutter_line")
    m.box((-.18, -hw - .08, z0 - .04), (.05, hw + .08, z0), "marble")  # the sill
    if grille:  # a wrought-iron grille on the wall's face: square bars every 12 cm, two flat ties, a frame
        for y in [-hw + .06 + k * .12 for k in range(int((2 * hw - .06) / .12) + 1)]:
            m.box((.02, y - .009, z0 + .02), (.038, y + .009, zb), "railing")
        for z in (z0 + .02, z0 + (zb - z0) * .5, zb - .03):
            m.box((.015, -hw - .02, z), (.04, hw + .02, z + .03), "railing")
        for y in (-hw - .02, hw - .01):
            m.box((0, y, z0), (.04, y + .03, zb + .02), "railing")
    m.write()


apt_window("win_apt", 0)
apt_window("win_apt_s1", .33)
apt_window("win_apt_s2", .66)
apt_window("win_apt_g", 0, grille=True)
apt_window("win_aptw", 0, wide=True)
apt_window("win_aptw_s1", .4, wide=True)
apt_window("win_aptw_g", 0, wide=True, grille=True)

m = Model("door_apt")
hw, z0, z1 = APT_DOOR
zb = z1 - .2
reveal(m, hw, z0, z1, .18)
m.box((-.18, -hw, zb), (-.02, hw, z1), "shutter_box")
frame(m, -.10, hw, z0 + .02, zb, .065, "upvc", mullions=(.1,), bars=(.9,))
m.box((-.105, -hw + .065, z0 + .02), (-.095, .07, .9), "upvc")  # the door's lower panel
m.box((-.18, -hw, z0), (.03, hw, z0 + .02), "marble")  # the threshold
m.write()


def lev_opening(name, hw, z0, z1, door):
    m = Model(name)
    reveal(m, hw, z0, z1, .25)
    s = .15  # the stone surround: jambs and lintel 5 cm proud of the wall
    m.box((0, -hw - s, z0), (.05, -hw, z1 + s), "stone_trim")
    m.box((0, hw, z0), (.05, hw + s, z1 + s), "stone_trim")
    m.box((0, -hw - s, z1), (.05, hw + s, z1 + s), "stone_trim")
    m.box((0, -hw - s - .1, z1 + s), (.14, hw + s + .1, z1 + s + .1), "stone_trim")  # the cornice cap
    m.box((0, -hw - s - .05, z1 + s + .1), (.1, hw + s + .05, z1 + s + .14), "stone_trim")
    if not door:
        m.box((-.25, -hw - .05, z0 - .08), (.08, hw + .05, z0), "stone_trim")  # the sill
        for sy in (-1, 1):  # its corbels
            m.box((0, sy * (hw - .05) - .05, z0 - .25), (.06, sy * (hw - .05) + .05, z0 - .08), "stone_trim")
    else:
        m.box((-.25, -hw, z0), (.03, hw, z0 + .02), "stone_trim")
    frame(m, -.14, hw, z0 + (.02 if door else 0), z1, .055, "timber_frame", mullions=(0.0,),
          bars=[z0 + (z1 - z0) * k / 4 for k in (1, 2, 3)] if not door else [z0 + .95, z0 + 1.6, z0 + 2.15])
    if door:
        m.box((-.145, -hw + .055, z0 + .02), (-.135, hw - .055, z0 + .9), "timber_frame")
    for sy in (-1, 1):  # louvred shutters open flat on the wall, each the half opening's width
        y0, y1 = (hw + s, hw + s + hw) if sy > 0 else (-hw - s - hw, -hw - s)
        m.box((.05, y0, z0), (.08, y1, z1), "shutter_wood")
        for z in [z0 + .1 + k * .07 for k in range(int((z1 - z0 - .2) / .07))]:
            m.box((.08, y0 + .04, z), (.095, y1 - .04, z + .025), "shutter_wood")
    m.write()


lev_opening("win_lev", *LEV_WIN, door=False)
lev_opening("door_lev", *LEV_DOOR, door=True)

# ---------------------------------------------------------------- shop signs (U54.4)
# sign_00 .. sign_31: a sign board 3.6 x 0.68 m, 7 cm deep, on the shop front's head (x out of the wall, z up from its
# bottom); its face shows one cell of the atlas of make_signs.py (2 x 16 cells, row 0 at the image's top)
for i in range(32):
    m = Model(f"sign_{i:02d}")
    m.box((0, -1.8, 0), (.07, 1.8, .68), "sign_frame")
    f = m.poly([(.071, -1.78, .02), (.071, 1.78, .02), (.071, 1.78, .66), (.071, -1.78, .66)], "shop_sign")
    c, r = i % 2, i // 2
    u0, u1 = c / 2, (c + 1) / 2
    v0, v1 = 1 - (r + 1) / 16, 1 - r / 16  # Blender's v from the bottom
    for loop in f.loops:
        y, z = loop.vert.co.y, loop.vert.co.z
        loop[m.uv].uv = (u0 if y < 0 else u1, v0 if z < .3 else v1)
    m.write()

# ---------------------------------------------------------------- balconies (U53.4)
# An Istanbul apartment's balcony on a 3 m bay: the slab 2.6 m along the wall, 1.1 m out, 16 cm thick with a drip edge,
# its top at z = 0 (the floor's level); x out of the wall at x = 0. Three kinds:
#   balcony_bar     a painted steel railing: posts, top and bottom rails, square balusters every 12 cm, 1.05 m high
#   balcony_wall    a plastered parapet 1 m high with its coping (the 1970s-80s apartments)
#   balcony_glass   the parapet and over it aluminium-framed glass to the slab above (a balcony closed in by its owner)
BW, BD = 1.3, 1.1  # half its length, its depth


def side(sy, inset):
    """The y range of a side piece inset from the end sy (-1 or 1)."""
    return (BW - inset, BW) if sy > 0 else (-BW, -BW + inset)


def balcony_slab(m):
    m.box((0, -BW, -.16), (BD, BW, 0), "slab", top="slab_top")
    m.box((BD - .05, -BW, -.2), (BD, BW, -.16), "slab")  # the drip edge


def parapet(m, h=1.0):
    m.box((BD - .1, -BW, 0), (BD, BW, h), "parapet")
    m.box((BD - .13, -BW - .02, h), (BD + .02, BW + .02, h + .05), "slab")  # the coping
    for sy in (-1, 1):
        y0, y1 = side(sy, .1)
        m.box((0, y0, 0), (BD - .1, y1, h), "parapet")
        y0, y1 = side(sy, .13)
        m.box((0, y0 - (0 if sy > 0 else .02), h), (BD - .13, y1 + (.02 if sy > 0 else 0), h + .05), "slab")


m = Model("balcony_bar")
balcony_slab(m)
for sx, sy in ((BD - .03, -BW + .03), (BD - .03, BW - .03), (.03, -BW + .03), (.03, BW - .03)):  # posts
    m.box((sx - .025, sy - .025, 0), (sx + .025, sy + .025, 1.05), "railing")
m.box((BD - .055, -BW, 1.0), (BD, BW, 1.05), "railing")  # top rails
m.box((BD - .045, -BW, .08), (BD - .015, BW, .11), "railing")  # bottom rails
for sy in (-1, 1):
    y0, y1 = side(sy, .055)
    m.box((0, y0, 1.0), (BD, y1, 1.05), "railing")
    y0, y1 = side(sy, .045)
    m.box((0, y0, .08), (BD, y1, .11), "railing")
for k in range(int(2 * BW / .12)):  # balusters along the front and the sides
    yy = -BW + .06 + k * .12
    m.box((BD - .038, yy - .008, .11), (BD - .022, yy + .008, 1.0), "railing")
for sy in (-1, 1):
    for k in range(int(BD / .12)):
        xx = .06 + k * .12
        m.box((xx - .008, sy * (BW - .03) - .008, .11), (xx + .008, sy * (BW - .03) + .008, 1.0), "railing")
m.write()

m = Model("balcony_wall")
balcony_slab(m)
parapet(m)
m.write()

m = Model("balcony_glass")
balcony_slab(m)
parapet(m, .9)
TOP = 2.84  # the slab above (a 3 m storey, its 16 cm slab)
for k in range(5):  # mullions across the front, the side frames
    yy = -BW + .03 + k * (2 * BW - .06) / 4
    m.box((BD - .09, yy - .025, .95), (BD - .04, yy + .025, TOP), "alu")
for sy in (-1, 1):
    for xx in (.03, BD / 2):
        m.box((xx - .025, sy * (BW - .05) - .025, .95), (xx + .025, sy * (BW - .05) + .025, TOP), "alu")
m.box((BD - .09, -BW, .95), (BD - .04, BW, 1.0), "alu")  # sill and head
m.box((BD - .09, -BW, TOP - .06), (BD - .04, BW, TOP), "alu")
m.box((BD - .08, -BW + .03, 1.0), (BD - .07, BW - .03, TOP - .06), "glass")  # the panes
for sy in (-1, 1):
    m.box((.03, sy * (BW - .05) - .005, 1.0), (BD - .09, sy * (BW - .05) + .005, TOP - .06), "glass")
m.write()

# ---------------------------------------------------------------- furniture
m = Model("bench")  # 1.8 m, five wooden slats on two cast-iron ends, facing +x
for k, (x0, z0) in enumerate(((.0, .45), (.13, .45), (.26, .45), (-.06, .6), (-.08, .75))):
    if k < 3:
        m.box((x0 - .2, -.9, z0 - .03), (x0 - .1, .9, z0), "wood")
    else:
        m.obox((x0 - .17, 0, z0), ((0, 0, 1), (0, 1, 0), (1, 0, 0)), (.05, .9, .015), "wood")
for sy in (-.75, .75):
    m.box((-.25, sy - .03, 0), (.2, sy + .03, .42), "cast_iron")
    m.box((-.28, sy - .03, .42), (-.2, sy + .03, .82), "cast_iron")
m.write()

m = Model("bin")  # a steel litter bin on a post
m.box((-.03, -.03, 0), (.03, .03, .55), "dark_metal")
m.cyl((0, .06, .45), (0, .06, 1.0), .2, "bin_green", sides=14)
m.cyl((0, .06, 1.0), (0, .06, 1.04), .21, "dark_metal", sides=14)
m.write()

m = Model("bollards")  # four black iron posts along the kerb (+y), 1.5 m apart
for k in range(4):
    yy = -2.25 + k * 1.5
    m.cyl((0, yy, 0), (0, yy, .8), .065, "cast_iron", sides=10, r2=.055)
    m.lathe(0, yy, .8, [(.06, 0), (.07, .03), (.05, .07), (0, .1)], "cast_iron", sides=10)
m.write()

# ---------------------------------------------------------------- boats


def hull(m, L, B, D, draft, bow_rake, mat_top, mat_band, mat_bottom, step=2.0):
    """A ship's hull lofted from sections along x (stern 0 to bow L): beam B, depth D over the keel; the waterline at
    draft, a band of mat_band from the waterline .6 m up; bluff stern, fine bow."""
    xs = [k * step for k in range(int(L / step) + 1)]
    secs, zs = [], []
    for x in xs:
        f = x / L
        wb = B / 2 * (1 - max(0, (f - .7) / .3) ** 1.7 * .97) * (1 - max(0, (.08 - f) / .08) ** 2 * .25)
        keel = draft * .0 + max(0, (f - .9) / .1) * draft * .5
        xo = x + max(0, (f - .9) / .1) * bow_rake  # the stem raked forward at the deck
        ring = [(x, -wb * .55, keel), (x, wb * .55, keel), (x, wb * .95, draft * .5), (x, wb, draft), (x, wb, draft + .6), (xo, wb * 1.02, D),
                (xo, -wb * 1.02, D), (x, -wb, draft + .6), (x, -wb, draft), (x, -wb * .95, draft * .5)]
        secs.append(ring)

    def mat_of(i, k):
        if i < 0:
            return mat_top
        return {0: mat_bottom, 1: mat_bottom, 2: mat_bottom, 3: mat_band, 4: mat_top, 5: "deck", 6: mat_top, 7: mat_band, 8: mat_bottom, 9: mat_bottom}[k]

    m.loft(secs, mat_of)
    return xs


def windows(m, x0, x1, y, z0, z1, n, mat="glass"):
    """A row of window panes on the side y (facing ±y)."""
    sgn = 1 if y > 0 else -1
    w = (x1 - x0) / n
    for k in range(n):
        a, b = x0 + k * w + w * .15, x0 + (k + 1) * w - w * .15
        if sgn > 0:
            m.poly([(b, y, z0), (a, y, z0), (a, y, z1), (b, y, z1)], mat)
        else:
            m.poly([(a, y, z0), (b, y, z0), (b, y, z1), (a, y, z1)], mat)


m = Model("ferry")  # Şehir Hatları's vapur: 70 m, 14 m wide, two passenger decks, the wheelhouse, a funnel amidships
L, B = 70.0, 13.5
hull(m, L, B, 4.6, 2.6, 1.5, "hull_white", "hull_band", "hull_bottom")
for zl, zh, x0, x1, inset in ((4.6, 7.4, 4.0, 62.0, .4), (7.4, 10.0, 9.0, 57.0, 1.0)):  # main and upper deck houses
    m.box((x0, -B / 2 + inset, zl), (x1, B / 2 - inset, zh), "hull_white", top="deck")
    for sgn in (-1, 1):
        windows(m, x0 + 1, x1 - 1, sgn * (B / 2 - inset + .01), zl + 1.0, zh - .6, int((x1 - x0) / 2.2))
m.box((44.0, -3.0, 10.0), (51.0, 3.0, 12.6), "hull_white", top="deck")  # the wheelhouse forward
for sgn in (-1, 1):
    windows(m, 44.3, 50.7, sgn * 3.01, 10.9, 12.2, 4)
m.poly([(51.01, -2.8, 10.9), (51.01, 2.8, 10.9), (51.01, 2.8, 12.2), (51.01, -2.8, 12.2)], "glass")
m.cyl((30.0, 0, 10.0), (30.0, 0, 16.0), 1.5, "funnel", sides=16)  # the funnel: its colour, a black top band
m.cyl((30.0, 0, 16.0), (30.0, 0, 17.2), 1.5, "funnel_top", sides=16)
m.cyl((20.0, 0, 12.6), (20.0, 0, 18.0), .12, "metal_grey", sides=6)  # masts
m.cyl((55.0, 0, 7.4), (55.0, 0, 14.0), .12, "metal_grey", sides=6)
for x in range(8, 62, 6):  # life buoys on the rails
    for sgn in (-1, 1):
        m.cyl((x, sgn * (B / 2 - .38), 6.0), (x, sgn * (B / 2 - .3), 6.0), .38, "buoy", sides=10)
for sgn in (-1, 1):  # rails round the upper deck
    m.box((8.5, sgn * (B / 2 - 1.05), 10.0), (57.5, sgn * (B / 2 - .95), 11.0), "rail")
m.write()

m = Model("ship")  # a 140 m general cargo ship: superstructure aft, cranes, hatch covers
L, B = 140.0, 21.0
hull(m, L, B, 12.0, 7.5, 6.0, "ship_hull", "hull_band", "hull_bottom", step=4.0)
m.box((6.0, -B / 2 + .5, 12.0), (20.0, B / 2 - .5, 26.0), "hull_white", top="deck")
for sgn in (-1, 1):
    for zz in (15.0, 18.0, 21.0, 24.0):
        windows(m, 7.0, 19.0, sgn * (B / 2 - .49), zz, zz + 1.2, 6)
m.poly([(20.01, -8, 23.5), (20.01, 8, 23.5), (20.01, 8, 25.3), (20.01, -8, 25.3)], "glass")
m.box((8.0, -2.5, 26.0), (12.0, 2.5, 31.0), "funnel_ship")
for k in range(5):  # hatch covers and cranes
    x0 = 28 + k * 21
    m.box((x0, -B / 2 + 2.5, 12.0), (x0 + 16, B / 2 - 2.5, 13.6), "hatch")
    if k < 4:
        m.cyl((x0 + 18.5, 0, 12.0), (x0 + 18.5, 0, 24.0), .9, "crane", sides=8)
        m.cyl((x0 + 18.5, 0, 22.0), (x0 + 6, 0, 16.0), .35, "crane", sides=6)
m.write()

m = Model("boat")  # an 8 m wooden fishing boat (balıkçı teknesi), a small wheelhouse
hull(m, 8.0, 2.6, 1.3, .5, .6, "boat_hull", "boat_band", "hull_bottom", step=.5)
m.box((1.6, -.8, 1.3), (3.2, .8, 2.9), "boat_house", top="boat_band")
for sgn in (-1, 1):
    windows(m, 1.7, 3.1, sgn * .81, 2.1, 2.7, 2)
m.cyl((5.0, 0, 1.3), (5.0, 0, 4.5), .06, "wood", sides=6)
m.write()
