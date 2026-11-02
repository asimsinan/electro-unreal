# U50.3b: the ELECTRO van made more real in Blender, from the web's own model (../electro-web/kafe/assets/cesium/
# truck_<colour>.glb: its domed glass cab, livery and wheels kept): every edge sharper than 30 degrees rounded off
# (bevel, 3 cm, four segments, the normals hardened and weighted: the flat panels stay flat, the edges catch the
# light as a made van's do), a light bar right across the front at the foot of the glass, slim headlamps low in
# the front panel's corners (a lit strip over two lenses, the indicator), wipers on the windscreen and door handles;
# at the back a rounded bumper with a step, upright lamp clusters, a third brake lamp, the doors' split, handles and
# hinges; on the box's sides the sliding door's edges and its rail's cover. The new
# parts take the model's own material slots (Unreal's materials go by those names, make_truck.py). Written as
# Import/van/truck_<colour>.glb for import_van.py; the .blend kept beside it for renders.
# Run: Blender --background --factory-startup --python Tools/van_improve.py -- <colour | index>
import math
import os
import sys

import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# (the web's models as they were before U51 put these over them: kept in electro-web-backups)
SRC = os.path.join(os.path.dirname(HERE), "electro-web-backups", "truck_models_20261102", "cesium")
OUT = os.path.join(HERE, "Import", "van")
colour = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "2c4ee0"
# "index": the web's main scene's van (kafe/assets/electro_truck.glb: the same body, its colour a mask and its lettering
# a layer per language, tinted on the page) written as Import/van/electro_truck.glb
NAME = "electro_truck" if colour == "index" else f"truck_{colour}"
SRC_FILE = os.path.join(os.path.dirname(SRC), "electro_truck.glb") if colour == "index" else os.path.join(SRC, f"truck_{colour}.glb")
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC_FILE)
body = bpy.data.objects["electro_truck"]
# the livery made again without the site and the "routes planned" line (electro-v2's docs/blender/truck_livery.py,
# written to Import/livery/): its pixels over the model's own image
LIV = os.path.join(HERE, "Import", "livery", f"livery_{colour}.png")
if colour != "index" and os.path.exists(LIV) and f"livery_{colour}" in bpy.data.images:
    img, new = bpy.data.images[f"livery_{colour}"], bpy.data.images.load(LIV)
    img.pixels[:] = new.pixels[:]
    img.update()
    img.pack()
    bpy.data.images.remove(new)
MAT = {m.name: m for m in bpy.data.materials}  # (the body's and the wheels': chrome is only on these)


def part(name, mat, size, loc, rot=(0, 0, 0), kind="box", radius=0.0, depth=0.0):
    """A box (size x y z) or a cylinder (radius, depth along x) in the body's own frame (metres; x forward, y left, z
    up, before its 1.25 scale), in one of its materials."""
    if kind == "box":
        bpy.ops.mesh.primitive_cube_add(size=1.0)
        o = bpy.context.object
        o.scale = size
    else:
        bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=radius, depth=depth, rotation=(0, math.radians(90), 0))
        o = bpy.context.object
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    o.name = name
    o.location = loc
    o.rotation_euler = rot
    o.data.materials.clear()
    o.data.materials.append(MAT[mat])
    o.parent = body
    o.matrix_parent_inverse.identity()
    return o


# ---- the nose made again: the web model's front under the glass was slabs put together. Its faces there go (but the
# glass), and in their place one piece carrying the glass's dome on down: in plan it follows the glass's foot (its front
# x = 2.48 - 0.121 y² to |y| 0.68, the corners 20 cm round onto the sides), in profile it leaves the glass upright and
# curves back on as the glass does (22 cm a metre squared, 8 cm at the foot), the foot rounded 6 cm, the wheel arch cut
# out; under it a bumper following the same plan, its edges rounded; on the curved face, laid onto it, a gloss band the
# width of the front with rounded ends holding the slim headlamps and the indicators, a light bar under the glass, the
# badge, and on the bumper the plate and an intake. No flat slab stands on the curve.
import bmesh

NX0, NZ1, NY = 0.95, 1.068, 0.88
GZ, NZ0, BZ0, BZ1 = 1.056, 0.46, 0.30, 0.48  # the glass's foot; the nose's; the bumper's foot and top
names_ = [m.name for m in body.data.materials]
bm = bmesh.new()
bm.from_mesh(body.data)
# (the box's side is long triangles from the rear arch to the front one: cut at NX0, their front ends go with the rest)
paint = [f for f in bm.faces if names_[f.material_index] == "trk_paint"]
bmesh.ops.bisect_plane(bm, geom=paint + list({e for f in paint for e in f.edges}) + list({v for f in paint for v in f.verts}),
                       plane_co=(NX0, 0, 0), plane_no=(1, 0, 0))
keep = [i for i, m in enumerate(body.data.materials) if m.name in ("trk_glass", "trk_livery", "trk_livery_col")]  # (the cab door's logo stays,
gone = [f for f in bm.faces if f.calc_center_median().x > NX0 and f.calc_center_median().z < NZ1  # the front's flat one goes)
        and (f.material_index not in keep or (names_[f.material_index] != "trk_glass" and abs(f.calc_center_median().y) < 0.8))]
# the rear's thin tail bars, its indicators and plate, a small black box behind the cab doors' logos, the bumper and the underbody's tail (the doors' livery and the
# box's paint stay)
names = [m.name for m in body.data.materials]
for f in bm.faces:
    c, m = f.calc_center_median(), names[f.material_index]
    if f in gone:
        continue
    if m == "trk_gloss" and abs(c.y) > 0.9 and 1.9 < c.x < 2.2 and 1.25 < c.z < 1.55:
        gone.append(f)  # the web model's door mirror, a small black box on the pillar (a new one below)
        continue
    if (m in ("trk_gloss", "trk_plastic") and abs(c.y) > 0.84 and -2.42 < c.x < 0.74 and c.z > 0.95):
        gone.append(f)  # the box's sides: the sliding door's rail, frame and handle (dark strokes over the livery)
        continue
    if (m == "trk_gloss" and abs(c.y) > 0.87 and 0.88 < c.x < 1.05 and 0.87 < c.z < 0.90) or m == "trk_tail" or (m in ("trk_amber", "trk_plate") and c.x < -2.3) or (m in ("trk_plastic", "trk_chassis", "trk_gloss") and c.x < -2.0 and c.z < 0.62):
        gone.append(f)
# the old charging flap on the left side, a black square with "CCS · 104 kW" hard under the skirt: its gloss panel and its
# decal go (a body-coloured one below)
uvl = bm.loops.layers.uv.active
for f in bm.faces:
    c = f.calc_center_median()
    if f not in gone and c.y > 0.86 and 0.2 < c.x < 0.52 and 0.55 < c.z < 0.8 and names[f.material_index] in ("trk_gloss", "trk_livery", "trk_livery_col"):
        gone.append(f)
bmesh.ops.delete(bm, geom=gone, context="FACES")
# what lies flat in the box livery's own plane (|y| 0.8896: the sliding door's rail on the right) 4 mm out over it,
# else the two draw in turn (a shimmer in Unreal)
LY = 0.8896
for f in bm.faces:
    if names[f.material_index] not in ("trk_livery", "trk_livery_col") and all(abs(abs(v.co.y) - LY) < 0.0015 for v in f.verts) \
            and -2.35 < f.calc_center_median().x < 0.62:
        for v in f.verts:
            v.co.y = math.copysign(LY + 0.004, v.co.y)
bm.to_mesh(body.data)
bm.free()

# the glass's foot in plan, half of it: from the front's middle (y 0) round the corner and back along the side to NX0;
# each point with its outward normal and its distance along the outline (u)
HALF = [(2.48 - 0.121 * y * y, y) for y in (0.68 * i / 24 for i in range(25))]
HALF += [(2.224 + 0.2 * math.cos(a), 0.68 + 0.2 * math.sin(a)) for a in (math.pi / 2 * i / 12 for i in range(1, 13))]
# (the side 3 cm apart, the arch cut leaving no long faces; 2 mm in, under the old sill reaching in from behind)
HALF += [(2.224 + (NX0 - 2.224) * i / 42, NY - 0.002 * min(1.0, i / 3)) for i in range(1, 43)]
ARC = [0.0]
for (x0, y0), (x1, y1) in zip(HALF, HALF[1:]):
    ARC.append(ARC[-1] + math.hypot(x1 - x0, y1 - y0))


def plan(u):
    """The outline's point and outward normal (x, y) at u along it (u < 0: the right side)."""
    a, sg = abs(u), (1.0 if u >= 0 else -1.0)
    i = max(1, min(len(ARC) - 1, next((k for k, v in enumerate(ARC) if v >= a), len(ARC) - 1)))
    t = (a - ARC[i - 1]) / (ARC[i] - ARC[i - 1])
    (x0, y0), (x1, y1) = HALF[i - 1], HALF[i]
    ln = math.hypot(x1 - x0, y1 - y0)
    return (x0 + (x1 - x0) * t, sg * (y0 + (y1 - y0) * t)), ((y1 - y0) / ln, -sg * (x1 - x0) / ln)


def nose_off(z, nx):
    """How far the nose's face stands off the outline at height z where the outline faces nx forward."""
    if z > GZ:
        return -0.012  # (the lip tucked under the glass)
    w, s, r = max(nx, 0.0), GZ - z, 0.06
    foot = r - math.sqrt(max(0.0, r * r - max(0.0, r - (z - NZ0)) ** 2))
    return -w * (0.22 * s * s + foot)


def bumper_off(z, nx):
    w, t = max(nx, 0.0), (z - (BZ0 + BZ1) / 2) / ((BZ1 - BZ0) / 2)
    return -w * 0.22 * (GZ - NZ0) ** 2 + (0.012 + 0.03 * w) * max(0.0, 1 - abs(t) ** 4) ** 0.25


def surface(u, z, off):
    (x, y), (nx, ny) = plan(u)
    d = off(z, nx)
    return (x + nx * d, y + ny * d, z)


def normal(u, z, off, h=1e-3):
    """The curved face's outward normal at (u, z)."""
    from mathutils import Vector
    p = Vector(surface(u, z, off))
    du = Vector(surface(u + h, z, off)) - p
    dz = Vector(surface(u, z + h, off)) - p
    n = du.cross(dz).normalized()
    (_, _), (nx, ny) = plan(u)
    return n if n.x * nx + n.y * ny >= 0 else -n


def loft(name, mat, us, zs, off):
    """A closed piece: rings at the heights zs, each through the outline's points us (the ring closed by the straight
    line between its ends, the back), off its face's stand-off."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    rings = [[bm.verts.new(surface(u, z, off)) for u in us] for z in zs]
    for r0, r1 in zip(rings, rings[1:]):
        for i in range(len(us)):
            j = (i + 1) % len(us)
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    bm.faces.new(rings[0])
    bm.faces.new(list(reversed(rings[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(MAT[mat])
    o.parent = body
    o.matrix_parent_inverse.identity()
    return o


def arch(o):
    """The front wheels' arches cut out of o: on each side a well as deep as the wheel (|y| 0.56 out: the wheel is
    0.61-0.82), closed by its liner's back wall, not a tunnel through the nose (seen from aside, the tunnel's far
    end showed behind the wheel and it looked shifted); round the wheel's own centre (x 1.84, z 0.36, radius 0.36),
    9 cm clear of the tyre. The cutter in the body's frame like the pieces it cuts (made in the world's, it had cut at
    x 1.47 and 0.38 round: the body's 1.25 scale; the wheel's front half was under the nose and the bumper)."""
    for s in (-1.0, 1.0):
        bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.45, depth=0.64, location=(1.84, s * 0.88, 0.36), rotation=(math.radians(90), 0, 0))
        cyl = bpy.context.object
        cyl.parent = body
        cyl.matrix_parent_inverse.identity()
        cyl.data.materials.append(MAT["trk_plastic"])  # (the cut's faces black plastic: the wheel well's liner)
        m = o.modifiers.new("arch", "BOOLEAN")
        m.operation, m.object, m.solver = "DIFFERENCE", cyl, "EXACT"
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier="arch")
        bpy.data.objects.remove(cyl)
    return o


def rounded(name, mat, x0, x1, y, z0, z1, corner, top, foot, back=False):
    """A box x0-x1, -y..y, z0-z1 in the body's frame, its front (back: rear) upright edges rounded by corner, the top
    edge there by top, the foot by foot (the rear bumper's)."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x = x0 if v.co.x < 0 else x1
        v.co.y = -y if v.co.y < 0 else y
        v.co.z = z0 if v.co.z < 0 else z1
    front = (lambda e: all(v.co.x < x0 + 1e-4 for v in e.verts)) if back else (lambda e: all(v.co.x > x1 - 1e-4 for v in e.verts))
    upright = [e for e in bm.edges if front(e) and abs(e.verts[0].co.z - e.verts[1].co.z) > 1e-4]
    bmesh.ops.bevel(bm, geom=upright, offset=corner, segments=10, profile=0.5, affect="EDGES", clamp_overlap=True)
    for width, zv in ((top, z1), (foot, z0)):
        if width <= 0:
            continue
        near = (lambda v: v.co.x < x0 + corner + 1e-3) if back else (lambda v: v.co.x > x1 - corner - 1e-3)
        edges = [e for e in bm.edges if all(abs(v.co.z - zv) < 1e-4 and near(v) for v in e.verts)]
        bmesh.ops.bevel(bm, geom=edges, offset=width, segments=6, profile=0.5, affect="EDGES", clamp_overlap=True)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(MAT[mat])
    o.parent = body
    o.matrix_parent_inverse.identity()
    return o


def rrect(cu, cz, a, b, r, nu, nz, n=8):
    """A rounded rectangle's outline in (u, z): half width a, half height b, the corners r round, its straight edges in
    nu and nz pieces (the same for every ring of a piece: they lie on the curve, not across it)."""
    pts = []
    for su, sz, a0 in ((1, 1, 0), (-1, 1, 90), (-1, -1, 180), (1, -1, 270)):
        for k in range(n + 1):
            t = math.radians(a0 + 90 * k / n)
            pts.append((cu + su * (a - r) + r * math.cos(t), cz + sz * (b - r) + r * math.sin(t)))
        (u0, z0), m = pts[-1], (nu if a0 in (0, 180) else nz)  # on to the next corner's start
        t = math.radians(a0 + 90)
        su2, sz2 = {0: (-1, 1), 90: (-1, -1), 180: (1, -1), 270: (1, 1)}[a0]
        u1, z1 = cu + su2 * (a - r) + r * math.cos(t), cz + sz2 * (b - r) + r * math.sin(t)
        pts += [(u0 + (u1 - u0) * i / m, z0 + (z1 - z0) * i / m) for i in range(1, m)]
    return pts


def decal(name, mat, u0, u1, z0, z1, r, off, lift=0.004, thick=0.004, uv=None):
    """A thin piece laid on the curved face (off its stand-off): a rounded rectangle u0-u1 by z0-z1, its corners r
    round, lift above the face and thick; uv (u, z) -> texture place for the badge."""
    cu, cz, a, b = (u0 + u1) / 2, (z0 + z1) / 2, (u1 - u0) / 2, (z1 - z0) / 2
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    lay = bm.loops.layers.uv.new("UVMap") if uv else None

    def at(p, h):
        return bm.verts.new(surface(p[0], p[1], lambda z, nx: off(z, nx) + h))

    nu, nz = max(1, math.ceil((a - r) / 0.02)), max(1, math.ceil((b - r) / 0.02))
    loops = []  # rings inset to the middle, on top; the outer one again at the face, for the edge
    for k in range(5):
        f = 1 - 0.92 * k / 4
        loops.append([(p, at(p, lift + thick)) for p in rrect(cu, cz, a - b * (1 - f), b * f, r * f, nu, nz)])
    foot = [(p, at(p, lift)) for p, _ in loops[0]]
    faces = []
    for r0, r1 in [(foot, loops[0])] + list(zip(loops, loops[1:])):
        for i in range(len(r0)):
            j = (i + 1) % len(r0)
            faces.append(bm.faces.new((r0[i][1], r0[j][1], r1[j][1], r1[i][1])))
    mid = bm.faces.new([v for _, v in loops[-1]])
    faces += bmesh.ops.triangulate(bm, faces=[mid], quad_method="BEAUTY", ngon_method="BEAUTY")["faces"]  # (across the thin middle, not along the curve)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    where = {v: p for ring in loops + [foot] for p, v in ring}
    for fc in faces:  # (facing out: along the surface's normal where the face is)
        u, z = where[fc.verts[0]]
        if fc.normal.dot(normal(u, z, off)) < 0:
            fc.normal_flip()
    for fc in bm.faces:
        fc.smooth = True
    if uv:
        for fc in bm.faces:
            for lp in fc.loops:
                lp[lay].uv = uv(*where[lp.vert])
    bm.verts.index_update()
    vn = [None] * len(bm.verts)
    for v in bm.verts:
        vn[v.index] = tuple(normal(*where[v], off))
    bm.to_mesh(me)
    bm.free()
    me.normals_split_custom_set_from_vertices(vn)  # (the surface's own: it shades as the face under it, no creases)
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(MAT[mat])
    o.parent = body
    o.matrix_parent_inverse.identity()
    return o


U = ARC[-1]
ring = [-a for a in reversed(ARC[1:])] + ARC
zs = [GZ - (GZ - NZ0) * (k / 24) ** 0.8 for k in range(25)]  # (from the glass's foot: no lip folded under it)
UB = next(a for (x, _), a in zip(HALF, ARC) if x < 1.96)  # (the bumper back to x 1.95, as the old)
bring = [u for u in ring if abs(u) <= UB]
parts = [arch(loft("nose", "trk_paint", ring, zs, nose_off)),
         arch(loft("bumper", "trk_plastic", bring, [BZ1 - (BZ1 - BZ0) * k / 16 for k in range(17)], bumper_off))]
# the band: gloss black across the front and round its corners, its ends round; in it the headlamps (a lit strip over a
# lens) and the indicators at their outer ends; over it, under the glass, the light bar
parts.append(decal("band", "trk_gloss", -0.97, 0.97, 0.885, 0.985, 0.05, nose_off))
parts.append(decal("bar_led", "trk_lamp", -0.93, 0.93, 1.018, 1.032, 0.007, nose_off))
for s in (-1.0, 1.0):
    lo, hi = sorted((s * 0.56, s * 0.86))
    parts.append(decal("lamp", "trk_lamp", lo, hi, 0.93, 0.95, 0.01, nose_off, lift=0.009))
    lo, hi = sorted((s * 0.64, s * 0.82))
    parts.append(decal("lamp_lower", "trk_lamp", lo, hi, 0.905, 0.917, 0.006, nose_off, lift=0.009))
    lo, hi = sorted((s * 0.875, s * 0.94))
    parts.append(decal("indicator", "trk_amber", lo, hi, 0.91, 0.955, 0.012, nose_off, lift=0.009))
    parts.append(part("wiper", "trk_gloss", (0.014, 0.50, 0.012), (2.492, s * 0.33, 1.115), rot=(math.radians(s * 4), 0, 0)))
    parts.append(part("handle", "trk_plastic", (0.16, 0.012, 0.028), (1.02, s * 0.886, 1.22)))  # the cab door's (the box has no side door)
parts.append(decal("intake", "trk_gloss", -0.62, 0.62, 0.325, 0.35, 0.0125, bumper_off))
parts.append(decal("plate", "trk_plate", -0.26, 0.26, 0.36, 0.465, 0.012, bumper_off, lift=0.006))
# the badge: a disc on the face below the band showing the atlas's round logo: its circle centre u 0.5555, v 0.679 (from
# the top), radius 0.0574 across and 0.078 down (2048 x 1536); +u is to the right seen from the front, Blender's v up
BADGE_Z = 0.77
parts.append(decal("badge", "trk_livery", -0.075, 0.075, BADGE_Z - 0.075, BADGE_Z + 0.075, 0.075, nose_off, lift=0.005, thick=0.003,
                   uv=lambda u, z: (0.5555 + 0.0574 * u / 0.075, 1 - (0.679 - 0.078 * (z - BADGE_Z) / 0.075))))
if "trk_livery_col" in MAT:  # the main scene's: under the lettering its colour layer, the same disc a hair behind
    col = parts[-1].copy()
    col.data = parts[-1].data.copy()
    col.data.materials[0] = MAT["trk_livery_col"]
    col.location.x -= 0.001
    bpy.context.scene.collection.objects.link(col)
    parts.append(col)

# the charging flap: body-coloured, its corners 3 cm round, a thin dark seam round it, the brand's bolt disc on it (the
# cab doors' disc in the atlas: centre 667, 991 px, radius 45)
def slab(name, mat, cx, cz, a, b, r, y0, y1, uv=None):
    """A y-facing rounded slab on the left side: x cx +-a, z cz +-b, from y0 out to y1."""
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    lay = bm.loops.layers.uv.new("UVMap") if uv else None
    out = rrect(cx, cz, a, b, r, 4, 4)
    inner = [bm.verts.new((x, y0, z)) for x, z in out]
    outer = [bm.verts.new((x, y1, z)) for x, z in out]
    top = bm.faces.new(outer)
    bm.faces.new(list(reversed(inner)))
    for i in range(len(out)):
        j = (i + 1) % len(out)
        bm.faces.new((inner[i], inner[j], outer[j], outer[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if uv:
        for lp in top.loops:
            lp[lay].uv = uv(lp.vert.co.x, lp.vert.co.z)
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(MAT[mat])
    o.parent = body
    o.matrix_parent_inverse.identity()
    return o


FX_, FZ_ = 0.36, 0.64
parts.append(slab("flap_seam", "trk_gloss", FX_, FZ_, 0.088, 0.078, 0.032, 0.878, 0.8815))
parts.append(slab("flap", "trk_paint", FX_, FZ_, 0.084, 0.074, 0.028, 0.878, 0.884))
# (seen from the left, +x is to the left: the texture's u runs the other way)
disc = slab("flap_badge", "trk_livery", FX_, FZ_, 0.024, 0.024, 0.024, 0.88, 0.8848,
            uv=lambda x, z: ((667 - (x - FX_) / 0.024 * 45) / 2048, 1 - (991 - (z - FZ_) / 0.024 * 45) / 1536))
parts.append(disc)
if "trk_livery_col" in MAT:  # the main scene's: the colour layer under the lettering
    col = disc.copy()
    col.data = disc.data.copy()
    col.data.materials[0] = MAT["trk_livery_col"]
    col.location.y -= 0.0003
    bpy.context.scene.collection.objects.link(col)
    parts.append(col)

CURVED = list(parts)  # (the curved front and what lies on it: kept out of the body's bevel, below)
parts = [o for o in parts if o.name.startswith(("wiper", "handle", "flap"))]
CURVED = [o for o in CURVED if o not in parts]


# ---- the door mirrors, as a van's: on each side a base on the door's front corner under the window, two arms out to a
# tall housing (gloss black, every edge rounded 2.2 cm) standing 15 cm off the side; on its back the mirror glass
# (chrome) over a smaller wide-angle glass, a slim amber repeater along the housing's outer foot. Made round here and
# kept out of the body's bevel (it crumples small round pieces)
def rbox(name, mat, centre, size, round_):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x, v.co.y, v.co.z = v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=round_, segments=4, profile=0.5, affect="EDGES", clamp_overlap=True)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(MAT[mat])
    o.location = centre
    o.parent = body
    o.matrix_parent_inverse.identity()
    return o


def rod(name, mat, a, b, r):
    from mathutils import Vector
    a, b = Vector(a), Vector(b)
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=14, radius1=r, radius2=r * 0.85, depth=(b - a).length)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(MAT[mat])
    o.location = (a + b) / 2
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = (b - a).to_track_quat("Z", "Y")
    o.parent = body
    o.matrix_parent_inverse.identity()
    return o


MX, MY, MZ = 2.0, 1.065, 1.40  # the housing's middle (body frame; 1.25 bigger in the world)
for s in (-1.0, 1.0):
    CURVED.append(rbox("mirror_base", "trk_plastic", (2.06, s * 0.89, 1.25), (0.13, 0.025, 0.08), 0.01))
    CURVED.append(rod("mirror_arm", "trk_plastic", (2.06, s * 0.89, 1.29), (MX + 0.004, s * (MY - 0.06), MZ + 0.08), 0.011))
    CURVED.append(rod("mirror_arm", "trk_plastic", (2.07, s * 0.89, 1.22), (MX + 0.004, s * (MY - 0.06), MZ - 0.08), 0.011))
    CURVED.append(rbox("mirror_housing", "trk_gloss", (MX, s * MY, MZ), (0.075, 0.165, 0.25), 0.022))
    CURVED.append(rbox("mirror_glass", "trk_chrome", (MX - 0.036, s * MY, MZ + 0.035), (0.006, 0.138, 0.155), 0.004))
    CURVED.append(rbox("mirror_wide", "trk_chrome", (MX - 0.036, s * MY, MZ - 0.083), (0.006, 0.138, 0.055), 0.004))
    CURVED.append(rbox("mirror_repeater", "trk_amber", (MX + 0.02, s * (MY + 0.06), MZ - 0.11), (0.03, 0.05, 0.012), 0.004))

# ---- the rear: a bumper rounded at its corners with a step in the middle, upright lamp clusters in the corners (the
# tail lamp over the indicator over the reversing lamp over a reflector, the red turning round onto the side), a third
# brake lamp on top, the doors' split, handles and hinges, the plate and its lamp
RX = -2.452  # the rear face
parts.append(rounded("rear_bumper", "trk_plastic", RX - 0.075, -2.02, NY + 0.012, NZ0, 0.56, 0.12, 0.03, 0.04, back=True))
parts.append(part("step", "trk_gloss", (0.11, 0.86, 0.025), (RX - 0.05, 0, 0.565)))
for s in (-1.0, 1.0):
    y = s * 0.80
    parts.append(part("tail_housing", "trk_gloss", (0.035, 0.15, 0.66), (RX - 0.012, y, 0.97)))
    parts.append(part("tail", "trk_tail", (0.012, 0.13, 0.25), (RX - 0.031, y, 1.155)))
    parts.append(part("tail_side", "trk_tail", (0.06, 0.012, 0.25), (RX + 0.03, s * (NY + 0.006), 1.155)))
    parts.append(part("tail_indicator", "trk_amber", (0.012, 0.13, 0.12), (RX - 0.031, y, 0.96)))
    parts.append(part("tail_reverse", "trk_plate", (0.012, 0.13, 0.09), (RX - 0.031, y, 0.84)))  # (clear, unlit: not reversing)
    parts.append(part("tail_reflector", "trk_tail", (0.012, 0.13, 0.05), (RX - 0.031, y, 0.70)))
    parts.append(part("door_handle", "trk_chrome", (0.02, 0.022, 0.16), (RX - 0.016, s * 0.06, 1.27)))
    # the doors' hinges on the doors' own face, inside the box's rounded rear corner (at |y| 0.86 they stood off the
    # corner's curve: black blocks in the air, seen from behind), over the lamp clusters
    for hz in (1.52, 2.14):
        parts.append(part("hinge", "trk_gloss", (0.026, 0.045, 0.09), (RX - 0.01, s * 0.775, hz)))
    # (no sliding door's rail, frame or edges on the box: over the livery they read as meaningless black strokes)
parts.append(part("door_split", "trk_gloss", (0.006, 0.008, 1.72), (RX - 0.004, 0, 1.43)))
parts.append(part("brake_third", "trk_tail", (0.02, 0.36, 0.03), (RX - 0.012, 0, 2.31)))
parts.append(part("plate_rear", "trk_plate", (0.006, 0.52, 0.11), (RX - 0.082, 0, 0.43)))
parts.append(part("plate_lamp", "trk_lamp", (0.01, 0.08, 0.012), (RX - 0.085, 0, 0.495)))
for o in parts + CURVED:  # the model's colour is its vertex colour times the material's: the new parts' white
    if "Color" not in o.data.color_attributes:
        col = o.data.color_attributes.new("Color", "BYTE_COLOR", "CORNER")
        for d in col.data:
            d.color = (1, 1, 1, 1)


def join(objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = body
    body.select_set(True)
    bpy.ops.object.join()
    return bpy.context.object


# the cab doors' logos (the web model's, 1 cm off its side) laid onto the side
names_ = [m.name for m in body.data.materials]
bm = bmesh.new()
bm.from_mesh(body.data)
for f in bm.faces:
    c = f.calc_center_median()
    if names_[f.material_index] in ("trk_livery", "trk_livery_col") and abs(c.y) > 0.8 and 0.85 < c.x < 2.3 and c.z < NZ1:
        for v in f.verts:
            v.co.y = math.copysign(NY + 0.0015, v.co.y)
bm.to_mesh(body.data)
bm.free()
body = join(parts)

# every edge sharper than 30 degrees rounded, the normals hardened and weighted
bpy.ops.object.shade_smooth()
bev = body.modifiers.new("bevel", "BEVEL")
bev.limit_method = "ANGLE"
bev.angle_limit = math.radians(30)
bev.width = 0.024  # (3 cm after the 1.25 scale: the body's corners as a made van's)
bev.segments = 4
bev.harden_normals = True
bev.use_clamp_overlap = True
wn = body.modifiers.new("normals", "WEIGHTED_NORMAL")
wn.keep_sharp = True
bpy.context.view_layer.objects.active = body
for m in ("bevel", "normals"):
    bpy.ops.object.modifier_apply(modifier=m)
# the curved front joined after: smooth, but sharp where its faces meet at more than 40 degrees (the arch's cut, the
# pieces' edges)
for o in [o for o in CURVED if o.name.startswith(("nose", "bumper"))]:
    bm = bmesh.new()
    bm.from_mesh(o.data)
    if o.name.startswith("nose"):  # its lid under the glass goes: from the driver's seat it was a white floor at elbow height
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z > 0.99 and abs(f.calc_center_median().z - GZ) < 1e-3], context="FACES")
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        e.smooth = not (e.is_manifold and e.calc_face_angle(0.0) > math.radians(40)) and e.is_manifold
    bm.to_mesh(o.data)
    bm.free()
body = join(CURVED)

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, f"{NAME}.blend"))
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, f"{NAME}.glb"), export_format="GLB", export_apply=True)
print("VAN_IMPROVE", colour, len(parts), "parts")
