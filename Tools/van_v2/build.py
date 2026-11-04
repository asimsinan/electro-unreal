# U52: the ELECTRO e-van v2, photorealistic, built by code in the order of the MCP-for-Blender photoreal guide
# (reference image -> layout and blockout -> models -> materials -> wear -> prints -> critique). The reference is a
# generated concept image of a mid-size electric panel van (silver body, dot-matrix front, glass and solar roof,
# black rear doors with a red light frame); the branding is ours (ELECTRO), the proportions those of a real e-van
# (5.40 m long, 2.02 m wide, 2.31 m high, 3.30 m wheelbase, 235/60 R17 tyres).
#
# Run (from electro-unreal/):
#   /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup \
#       --python Tools/van_v2/build.py -- [--shots front34,side,rear34,front,top,detail] [--res 1280] [--spp 128] [--save]
# Writes Import/van_v2/electro_van_v2.blend (--save) and Import/van_v2/renders/<shot>.png.
#
# Axes: +x is the front, +y the left (driver's) side, z up, ground at z = 0. Everything is in metres.
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix, Euler
from mathutils.bvhtree import BVHTree

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default):
    return argv[argv.index(name) + 1] if name in argv else default
SHOTS = arg("--shots", "front34").split(",")
RES = int(arg("--res", "1280"))
SPP = int(arg("--spp", "128"))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(ROOT, "Import", "van_v2")
os.makedirs(os.path.join(OUT, "renders"), exist_ok=True)
FONT_DIR = "/System/Library/Fonts/Supplemental"

for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
sc = bpy.context.scene
COL = {}
def coll(name):
    if name not in COL:
        c = bpy.data.collections.new(name); sc.collection.children.link(c); COL[name] = c
    return COL[name]
def link(o, cname="van"):
    coll(cname).objects.link(o); return o

# ---------------------------------------------------------------------------------------------------------------
# Shader node helper: small expressions on object-space coordinates, so that windows, seams, the grille and the
# solar roof are exact shapes on one smooth body instead of staircases of faces.
class NB:
    def __init__(s, mat):
        mat.use_nodes = True
        s.nt = mat.node_tree; s.N = s.nt.nodes; s.L = s.nt.links
        for n in list(s.N):
            if n.type != "OUTPUT_MATERIAL": s.N.remove(n)
        s.out = [n for n in s.N if n.type == "OUTPUT_MATERIAL"][0]
        tc = s.N.new("ShaderNodeTexCoord"); s.obj = tc.outputs["Object"]
        sep = s.N.new("ShaderNodeSeparateXYZ"); s.L.new(s.obj, sep.inputs[0])
        s.x, s.y, s.z = sep.outputs
        g = s.N.new("ShaderNodeNewGeometry"); s.geo = g
        sn = s.N.new("ShaderNodeSeparateXYZ"); s.L.new(g.outputs["Normal"], sn.inputs[0])
        s.nx, s.ny, s.nz = sn.outputs
    def _in(s, sock, v):
        if isinstance(v, (int, float)): sock.default_value = v
        elif isinstance(v, (tuple, list)): sock.default_value = v
        else: s.L.new(v, sock)
    def m(s, op, a, b=None, clamp=False):
        n = s.N.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
        s._in(n.inputs[0], a)
        if b is not None: s._in(n.inputs[1], b)
        return n.outputs[0]
    def add(s, a, b): return s.m("ADD", a, b)
    def sub(s, a, b): return s.m("SUBTRACT", a, b)
    def mul(s, a, b): return s.m("MULTIPLY", a, b)
    def mx(s, a, b): return s.m("MAXIMUM", a, b)
    def mn(s, a, b): return s.m("MINIMUM", a, b)
    def ab(s, a): return s.m("ABSOLUTE", a)
    def inv(s, a): return s.m("SUBTRACT", 1.0, a, clamp=True)
    def ss(s, e0, e1, v):  # smoothstep from e0 to e1 (e0 > e1 gives the falling edge)
        n = s.N.new("ShaderNodeMapRange"); n.interpolation_type = "SMOOTHSTEP"
        s._in(n.inputs["Value"], v)
        if e0 <= e1:
            n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = e0, e1
        else:
            n.inputs["From Min"].default_value, n.inputs["From Max"].default_value = e1, e0
            n.inputs["To Min"].default_value, n.inputs["To Max"].default_value = 1.0, 0.0
        return n.outputs[0]
    def inside(s, d, aa=0.002):  # mask of a signed distance below zero
        return s.ss(aa, -aa, d)
    def band(s, v, lo, hi, aa=0.003):
        return s.mul(s.ss(lo - aa, lo + aa, v), s.ss(hi + aa, hi - aa, v))
    def vec(s, a, b):
        n = s.N.new("ShaderNodeCombineXYZ"); s._in(n.inputs[0], a); s._in(n.inputs[1], b); return n.outputs[0]
    def vm(s, op, a, b=None, out=0):
        n = s.N.new("ShaderNodeVectorMath"); n.operation = op
        s._in(n.inputs[0], a)
        if b is not None: s._in(n.inputs[1], b)
        return n.outputs[out]
    def seg(s, p, a, b):  # distance from the 2D point p to the segment a-b
        ax, ay = a; bx, by = b
        pa = s.vm("SUBTRACT", p, (ax, ay, 0.0)); ba = (bx - ax, by - ay, 0.0)
        h = s.m("DIVIDE", s.vm("DOT_PRODUCT", pa, ba, out=1), ba[0] ** 2 + ba[1] ** 2, clamp=True)
        sc_ = s.N.new("ShaderNodeVectorMath"); sc_.operation = "SCALE"
        sc_.inputs[0].default_value = ba; s._in(sc_.inputs["Scale"], h)
        return s.vm("LENGTH", s.vm("SUBTRACT", pa, sc_.outputs[0]), out=1)
    def rbox(s, px, py, cx, cy, hx, hy, r):  # signed distance of a rounded rectangle
        qx = s.sub(s.sub(s.ab(s.sub(px, cx)), hx), -r)
        qy = s.sub(s.sub(s.ab(s.sub(py, cy)), hy), -r)
        out_ = s.m("SQRT", s.add(s.mul(s.mx(qx, 0.0), s.mx(qx, 0.0)), s.mul(s.mx(qy, 0.0), s.mx(qy, 0.0))))
        return s.sub(s.add(out_, s.mn(s.mx(qx, qy), 0.0)), r)
    def mixc(s, f, a, b):
        n = s.N.new("ShaderNodeMix"); n.data_type = "RGBA"; n.clamp_factor = True
        s._in([i for i in n.inputs if i.identifier == "Factor_Float"][0], f)
        for ident, v in (("A_Color", a), ("B_Color", b)):
            sock = [i for i in n.inputs if i.identifier == ident][0]
            if isinstance(v, (tuple, list)): sock.default_value = v if len(v) == 4 else (*v, 1.0)
            else: s.L.new(v, sock)
        return [o for o in n.outputs if o.identifier == "Result_Color"][0]
    def mixf(s, f, a, b):
        return s.add(a, s.mul(f, s.sub(b, a)))
    def mixs(s, f, a, b):
        n = s.N.new("ShaderNodeMixShader"); s._in(n.inputs[0], f); s.L.new(a, n.inputs[1]); s.L.new(b, n.inputs[2])
        return n.outputs[0]
    def noise(s, scale, detail=4.0, rough=0.55, vec=None, out="Fac"):
        n = s.N.new("ShaderNodeTexNoise"); n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail; n.inputs["Roughness"].default_value = rough
        s.L.new(vec if vec is not None else s.obj, n.inputs["Vector"])
        return n.outputs[out]
    def voronoi(s, scale, feature="F1", out="Distance", vec=None):
        n = s.N.new("ShaderNodeTexVoronoi"); n.feature = feature; n.inputs["Scale"].default_value = scale
        s.L.new(vec if vec is not None else s.obj, n.inputs["Vector"]); return n.outputs[out]
    def bsdf(s, color, metallic=0.0, rough=0.5, **kw):
        n = s.N.new("ShaderNodeBsdfPrincipled")
        s._in(n.inputs["Base Color"], color if not isinstance(color, tuple) or len(color) == 4 else (*color, 1.0))
        s._in(n.inputs["Metallic"], metallic); s._in(n.inputs["Roughness"], rough)
        names = {"coat": "Coat Weight", "coat_rough": "Coat Roughness", "film": "Thin Film Thickness",
                 "film_ior": "Thin Film IOR", "emit": "Emission Color", "emit_str": "Emission Strength",
                 "normal": "Normal", "trans": "Transmission Weight", "ior": "IOR", "spec": "Specular IOR Level",
                 "alpha": "Alpha", "thin": "Thin Wall"}
        for k, v in kw.items():
            sock = n.inputs[names[k]]
            if isinstance(v, tuple) and len(v) == 3: v = (*v, 1.0)
            s._in(sock, v)
        return n.outputs[0]
    def bump(s, h, strength=1.0, dist=0.002, normal=None):
        n = s.N.new("ShaderNodeBump"); n.inputs["Strength"].default_value = strength
        n.inputs["Distance"].default_value = dist; s._in(n.inputs["Height"], h)
        if normal is not None: s.L.new(normal, n.inputs["Normal"])
        return n.outputs[0]
    def output(s, sh):
        s.L.new(sh, s.out.inputs["Surface"])

def simple_mat(name, color, metallic=0.0, rough=0.5, **kw):
    m = bpy.data.materials.new(name); b = NB(m); b.output(b.bsdf(color, metallic, rough, **kw)); return m

# ---------------------------------------------------------------------------------------------------------------
# Step 2-3: layout and blockout, measured on the reference's side view (pixels to metres with the 5.30 m length):
# a one-box van whose windscreen (44 degrees) runs from 0.25 m behind the nose at 1.11 m up to 1.29 m behind it at
# 2.11 m, a short steep nose below it, a long 3.65 m wheelbase with 0.80 m overhangs and 0.74 m wheels, a round
# shoulder into the roof and a well rounded rear roof edge. The body is one closed lattice box whose vertices are
# mapped onto these surfaces; a subdivision surface rounds it.
def pchip(pts):
    xs = np.array([p[0] for p in pts], float); ys = np.array([p[1] for p in pts], float)
    h = np.diff(xs); d = np.diff(ys) / h; m = np.zeros_like(ys)
    for i in range(1, len(xs) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    m[0], m[-1] = d[0], d[-1]
    def f(x):
        i = int(np.clip(np.searchsorted(xs, x) - 1, 0, len(xs) - 2)); t = (x - xs[i]) / h[i]
        return ((2 * t**3 - 3 * t**2 + 1) * ys[i] + (t**3 - 2 * t**2 + t) * h[i] * m[i]
                + (-2 * t**3 + 3 * t**2) * ys[i + 1] + (t**3 - t**2) * h[i] * m[i + 1])
    return f

XR, XF = -2.68, 2.62                      # rear and front faces (5.30 m)
AXF, AXR, WR = 1.82, -1.83, 0.372         # axles (3.65 m wheelbase) and the tyre radius (245/60 R18)
ARCH = 0.445
WSB = (2.37, 1.11); WST = (1.33, 2.15)    # windscreen base and top in the side view
HALF = 0.99                               # half width of the body (1.98 m)
R_SH, R_RR = 0.20, 0.24                   # shoulder radius into the roof, rear roof edge radius
ZT0 = pchip([(XR, 2.35), (0.60, 2.36), (0.98, 2.34), (1.18, 2.28), WST, (1.85, 1.61), WSB,
             (2.50, 0.99), (XF, 0.84)])
def ZT(x):
    z = ZT0(x)
    if x < XR + R_RR:
        t = (XR + R_RR - x) / R_RR; z -= R_RR * (1 - math.sqrt(max(0.0, 1 - t * t)))
    return z
def zb(x):
    if x > 2.25: return 0.24 - 0.04 * min(1.0, (x - 2.25) / 0.30)
    if x < -2.35: return 0.24 + 0.10 * ((-2.35 - x) / 0.33) ** 2
    return 0.24
def hw(x, z):
    w = HALF
    rf = 0.19                                 # the nose rounds into the flanks in plan
    if x > XF - rf: w -= rf - math.sqrt(max(0.0, rf * rf - (x - (XF - rf)) ** 2))
    rr = 0.09
    if x < XR + rr: w -= rr - math.sqrt(max(0.0, rr * rr - (XR + rr - x) ** 2))
    if z > 1.10: w -= 0.11 * ((z - 1.10) / 1.20) ** 1.3      # tumblehome of the greenhouse
    zt = ZT(x)
    if z > zt - R_SH:                                          # the round shoulder into the roof
        t = min(1.0, (z - (zt - R_SH)) / R_SH); w -= R_SH * (1 - math.sqrt(max(0.0, 1 - t * t)))
    if z < 0.46: w -= 0.035 * ((0.46 - z) / 0.16)
    return w

def body_mesh():
    def clus(n, a):
        t = np.linspace(0, 1, n + 1); return (1 - a) * t + a * (0.5 - 0.5 * np.cos(np.pi * t))
    NU, NV, NW = 104, 32, 40
    us, vs, ws = clus(NU, 0.5), clus(NV, 0.62), clus(NW, 0.62)
    idx, verts, faces = {}, [], []
    def vid(i, j, k):
        if (i, j, k) not in idx:
            idx[(i, j, k)] = len(verts); verts.append((i, j, k))
        return idx[(i, j, k)]
    for i in (0, NU):
        for j in range(NV):
            for k in range(NW):
                faces.append([vid(i, j, k), vid(i, j + 1, k), vid(i, j + 1, k + 1), vid(i, j, k + 1)])
    for j in (0, NV):
        for i in range(NU):
            for k in range(NW):
                faces.append([vid(i, j, k), vid(i + 1, j, k), vid(i + 1, j, k + 1), vid(i, j, k + 1)])
    for k in (0, NW):
        for i in range(NU):
            for j in range(NV):
                faces.append([vid(i, j, k), vid(i + 1, j, k), vid(i + 1, j + 1, k), vid(i, j + 1, k)])
    co = []
    for (i, j, k) in verts:
        u, v, w = us[i], 2 * vs[j] - 1, ws[k]
        x = XR + (XF - XR) * u
        z = zb(x) + w * (ZT(x) - zb(x))
        y = v * hw(x, z)
        if x > XF - 0.40:                     # the front face: the bumper's shoulder under the dotted band, a
            f = ((x - (XF - 0.40)) / 0.40) ** 2   # convex face, a chin tucked under
            sh = min(1.0, max(0.0, (0.84 - z) / 0.06)); sh = sh * sh * (3 - 2 * sh)
            x += f * (0.035 * sh + 0.025 * math.exp(-((z - 0.55) / 0.18) ** 2)
                      - 0.08 * max(0.0, (0.36 - z) / 0.10) ** 2 - 0.05 * v ** 4)
        if x < XR + 0.30 and z < 0.68:        # the rear bumper stands proud of the doors
            x -= 0.035 * min(1.0, (0.68 - z) / 0.06) * ((XR + 0.30 - x) / 0.30) ** 2
        z += 0.025 * (1 - v * v) * w ** 12   # roof crown
        co.append((x, y, z))
    me = bpy.data.meshes.new("body")
    me.from_pydata(co, [], faces)
    bm = bmesh.new(); bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    return me

def arch_cutters():
    objs = []
    for ax in (AXF, AXR):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=128, radius1=ARCH, radius2=ARCH, depth=3.0)
        me = bpy.data.meshes.new("arch_cut"); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new("arch_cut", me); link(o, "cutters")
        o.location = (ax, 0, WR); o.rotation_euler = (math.pi / 2, 0, 0)
        o.hide_render = True; o.display_type = "WIRE"
        objs.append(o)
    return objs

# ---------------------------------------------------------------------------------------------------------------
# Step 4 (materials and wear) for the body: one shader, the parts as exact masks in object space. The colour
# blocking follows the reference: pearl silver body; a black greenhouse (cab glass and pillars) and a black band
# under a silver roof edge; a dark solar roof; a black dotted band with a light line under the windscreen; a black
# dotted glass rear with a red light frame; dark grey bumpers, sills and arches.
def body_material(bake=None):
    """The colour blocking measured on the reference (heights from its front view, 343 px per metre):
    windscreen base 1.14 m, dotted band down to 0.83 m with the light line at 0.93 m and a centre gap, the band
    wrapping round the nose to the door; corner slots 0.38-0.73 m with a light on their outer edge; plate 0.56 m;
    lower grille 0.23-0.33 m. Sides: black greenhouse and band, silver roof edge, dark sill and arches with a silver
    line, a dark rear corner column. Rear: black glass above 0.74 m with waves of blue dots, silver pillars."""
    mat = bpy.data.materials.new("van_body" if bake is None else "bake_" + bake); b = NB(mat)
    x, y, z = b.x, b.y, b.z
    ay = b.ab(y)
    side = b.ss(0.50, 0.70, b.ab(b.ny))
    top = b.ss(0.25, 0.40, b.nz)
    front = b.ss(0.30, 0.55, b.nx)
    rear = b.ss(-0.55, -0.75, b.nx)
    roof = b.ss(0.82, 0.92, b.nz)

    # panel seams in the side view (x, z) and on the rear (y, z)
    pxz = b.vec(x, z); pyz = b.vec(y, z)
    SIDE = [((0.60, 0.44), (0.60, 2.01)), ((0.60, 0.44), (1.37, 0.44)), ((1.37, 0.44), (1.47, 0.86)),
            ((1.47, 0.86), (1.47, 1.14)),
            ((-0.38, 0.44), (0.54, 0.44)), ((-0.38, 2.01), (0.54, 2.01)), ((-0.38, 0.44), (-0.38, 2.01)),
            ((0.54, 0.44), (0.54, 2.01))]
    REAR = [((0.0, 0.74), (0.0, 2.04))]
    def dmin(p, segs):
        d = None
        for a, c in segs:
            e = b.seg(p, a, c); d = e if d is None else b.mn(d, e)
        return d
    seam_side = b.mul(side, b.ss(0.0028, 0.0012, dmin(pxz, SIDE)))
    seam_rear = b.mul(rear, b.ss(0.0028, 0.0012, dmin(pyz, REAR)))
    seam = b.mx(seam_side, seam_rear)

    # glass
    d_ws = b.rbox(x, y, 1.855, 0.0, 0.50, 0.72, 0.12)
    ws_zone = b.mul(b.ss(0.25, 0.40, b.nz), b.ss(0.93, 0.86, b.nz))
    glass_ws = b.mul(ws_zone, b.inside(b.add(d_ws, 0.035)))
    frit_ws = b.mul(ws_zone, b.inside(d_ws))
    xline = b.sub(2.27, b.mul(1.04, b.sub(z, 1.11)))
    d_win = b.mx(b.mx(b.sub(0.68, x), b.sub(1.20, z)), b.mx(b.sub(z, 1.99), b.mul(b.sub(x, xline), 0.69)))
    glass_sd = b.mul(side, b.inside(b.add(d_win, 0.018)))
    glass = b.mx(glass_ws, glass_sd)
    # black greenhouse (cab from the B-pillar forward, above the belt) and the black band to the rear
    cab_black = b.mul(b.ss(0.585, 0.60, x), b.mul(b.ss(1.135, 1.15, z), b.ss(2.19, 2.17, z)))
    cab_black = b.mul(cab_black, b.ss(0.86, 0.80, b.nz))
    band = b.mul(b.ss(0.60, 0.70, b.ab(b.ny)), b.mul(b.band(z, 2.02, 2.18, 0.003), b.ss(-2.36, -2.34, x)))
    black = b.mx(b.mx(cab_black, band), frit_ws)
    # solar roof, and the roof front over the windscreen
    solar = b.mx(b.mul(roof, b.inside(b.rbox(x, y, -0.62, 0.0, 1.98, 0.76, 0.06))),
                 b.mul(top, b.mul(b.band(x, 0.98, 1.40, 0.004), b.ss(0.76, 0.70, ay))))

    # the dotted band: from the windscreen base down to 0.83 m in front, dipping at the corners into the slots'
    # tops, and along the nose's flanks to the door
    zl_side = b.add(0.90, b.mul(0.22, b.ss(2.42, 2.08, x)))
    zl = b.mixf(side, b.sub(0.83, b.mul(0.08, b.ss(0.55, 0.85, ay))), zl_side)
    nose = b.mul(b.ss(0.002, -0.002, b.sub(zl, z)), b.ss(1.135, 1.13, z))
    nose = b.mul(nose, b.mx(b.ss(2.06, 2.08, x), b.mul(b.inv(side), b.ss(2.30, 2.32, x))))
    nose = b.mul(nose, b.inv(glass_ws))
    # the rear plate recess
    plate_rec = b.mul(rear, b.inside(b.rbox(y, z, 0.0, 0.50, 0.33, 0.085, 0.02)))
    # dark grey: sills and arches, the front lip, the rear bumper, the rear corner columns
    clad_top = b.add(0.42, b.mul(0.32, b.ss(-2.35, -2.50, x)))
    clad_top = b.sub(clad_top, b.mul(0.20, b.ss(2.30, 2.45, x)))
    clad = b.ss(0.004, -0.004, b.sub(z, clad_top))
    front_low = b.add(0.20, b.mul(0.20, b.ss(0.62, 0.74, ay)))
    clad = b.mx(clad, b.mul(b.mul(front, b.ss(2.40, 2.45, x)), b.ss(0.004, -0.004, b.sub(z, front_low))))
    column = b.mul(b.ss(0.45, 0.6, b.ab(b.ny)), b.mul(b.ss(-2.40, -2.42, x), b.ss(2.03, 2.02, z)))
    clad = b.mx(clad, column)
    sill_line = b.mul(side, b.mul(b.band(z, 0.395, 0.412, 0.002), b.band(x, AXR + 0.55, AXF - 0.55, 0.01)))
    # rear: the black glass above the bumper inside the red frame, silver pillars outside it
    rear_glass = b.mul(rear, b.mul(b.mul(b.ss(0.735, 0.745, z), b.ss(2.075, 2.065, z)), b.ss(0.755, 0.745, ay)))

    # wear: a light road film low down and behind the wheels
    n1 = b.noise(3.0, 6.0, 0.6); n2 = b.noise(40.0, 3.0, 0.5)
    spray = b.mx(b.ss(0.95, 0.40, b.vm("LENGTH", b.vm("SUBTRACT", b.vec(x, z), (AXR - 0.35, 0.30, 0)), out=1)),
                 b.ss(0.85, 0.40, b.vm("LENGTH", b.vm("SUBTRACT", b.vec(x, z), (AXF - 0.40, 0.30, 0)), out=1)))
    dirt = b.mul(b.mx(b.ss(0.75, 0.28, z), b.mul(spray, 0.7)), b.add(0.15, b.mul(0.55, b.ss(0.35, 0.75, n1))))
    dirt = b.mul(b.mul(dirt, b.add(0.75, b.mul(0.5, n2))), 0.35)

    # holographic silver as in the reference: a bright neutral silver that, seen at an angle, runs through a
    # rainbow along the body (pink at the front, yellow-green on the sliding door, cyan and blue to violet at the
    # rear), the bands leaning a little; head-on it is nearly white
    lw = b.N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.5
    fac = lw.outputs["Facing"] if bake is None else 0.30
    hue = b.m("FRACT", b.add(b.add(0.95, b.mul(b.sub(2.6, x), 0.15)),
                            b.add(b.mul(z, -0.12), b.add(b.mul(fac, 0.20), b.mul(b.noise(0.5, 2.0, 0.4), 0.10)))))
    hsv = b.N.new("ShaderNodeCombineColor"); hsv.mode = "HSV"
    b._in(hsv.inputs[0], hue); b._in(hsv.inputs[1], b.add(0.12, b.mul(0.58, b.ss(0.04, 0.38, fac))))
    hsv.inputs[2].default_value = 0.97
    holo = b.add(b.add(0.60, b.mul(0.35, b.ss(0.04, 0.35, fac))), b.mul(0.20, b.sub(b.noise(0.8, 2.0, 0.5), 0.5)))
    pearl = b.mixc(holo, (0.88, 0.89, 0.91), hsv.outputs[0])
    paint_col = b.mixc(dirt, pearl, (0.32, 0.29, 0.25))
    paint_col = b.mixc(seam, paint_col, (0.03, 0.03, 0.03))
    seam_n = b.bump(b.mul(seam, -1.0), 1.0, 0.004)
    # the bumper's sculpting: two soft creases from the slots' inner edges down to the grille's ends
    crease = b.mx(b.seg(b.vec(ay, z), (0.70, 0.74), (0.60, 0.36)), b.mul(b.inv(front), 9.0))
    crease_h = b.mul(b.mul(b.ss(0.05, 0.0, crease), b.ss(2.45, 2.50, x)), 0.6)
    paint_n = b.bump(crease_h, 0.35, 0.012, normal=seam_n)
    # the bumper below the dotted band is a darker, more metallic silver than the flanks (the reference)
    bumper = b.mul(b.ss(2.38, 2.46, x), b.ss(0.84, 0.80, z))
    paint_col = b.mixc(b.mul(bumper, 0.8), paint_col, (0.62, 0.63, 0.65))
    paint = b.bsdf(paint_col, b.mixf(bumper, 0.45, 0.85), b.mixf(dirt, 0.15, 0.5), coat=b.mixf(dirt, 1.0, 0.3),
                   coat_rough=0.01, normal=paint_n)
    clad_n = b.bump(b.noise(900.0, 2.0, 0.5), 0.12, 0.001, normal=seam_n)
    clad_col = b.mixc(dirt, (0.12, 0.125, 0.13), (0.16, 0.15, 0.13))
    cladding = b.bsdf(clad_col, 0.25, b.mixf(dirt, 0.38, 0.6), coat=0.3, normal=clad_n)
    chrome = b.bsdf((0.85, 0.86, 0.88), 1.0, 0.12)
    # glass
    spots = b.ss(0.10, 0.03, b.voronoi(55.0))
    fr = b.N.new("ShaderNodeFresnel"); fr.inputs["IOR"].default_value = 1.52
    tr = b.N.new("ShaderNodeBsdfTransparent"); tr.inputs[0].default_value = (0.62, 0.66, 0.68, 1)
    tr2 = b.N.new("ShaderNodeBsdfTransparent"); tr2.inputs[0].default_value = (0.22, 0.24, 0.25, 1)
    tint = b.mixs(glass_sd, tr.outputs[0], tr2.outputs[0])
    gl = b.N.new("ShaderNodeBsdfGlossy"); b._in(gl.inputs["Roughness"], b.mixf(b.mul(spots, 0.3), 0.01, 0.12))
    glass_sh = b.mixs(b.add(fr.outputs[0], 0.05), tint, gl.outputs[0])
    black_gl = b.bsdf((0.006, 0.006, 0.007), 0.0, 0.05, coat=1.0, coat_rough=0.02)
    dark_panel = b.bsdf((0.025, 0.026, 0.028), 0.2, 0.25, coat=1.0, coat_rough=0.03)

    # the band's dots: grid on the slanted nose, a centre gap above the light line, larger towards the ends
    sp = 0.016
    hu = b.mixf(side, y, x)                                   # across: y on the nose, x on the flanks
    row = b.m("FLOOR", b.m("DIVIDE", z, sp * 0.866))
    gz = b.sub(b.m("FRACT", b.m("DIVIDE", z, sp * 0.866)), 0.5)
    gu = b.sub(b.m("FRACT", b.add(b.m("DIVIDE", hu, sp), b.mul(b.m("MODULO", row, 2.0), 0.5))), 0.5)
    rr = b.m("SQRT", b.add(b.mul(gu, gu), b.mul(gz, gz)))
    dot_r = b.add(0.05, b.mul(0.30, b.m("POWER", b.ss(0.05, 0.95, ay), 1.1)))
    dot_r = b.mx(dot_r, b.mul(side, 0.30))
    gap = b.mul(b.mul(b.inv(side), b.ss(0.20, 0.16, ay)), b.ss(0.94, 0.96, z))
    dots = b.mul(b.mul(nose, b.inv(gap)), b.ss(0.03, -0.03, b.sub(rr, dot_r)))
    dot_sh = b.bsdf((0.80, 0.82, 0.85), 1.0, 0.18, emit=(0.80, 0.90, 1.0), emit_str=b.mul(dots, 0.6))
    # the rear glass: rows of dots bent into waves, two blue glows high on the doors; plain glass below 1.0 m
    sp2 = 0.016
    wave = b.add(z, b.mul(0.16, b.m("COSINE", b.mul(b.sub(ay, 0.38), 4.6))))
    gz2 = b.sub(b.m("FRACT", b.m("DIVIDE", wave, sp2)), 0.5)
    gy2 = b.sub(b.m("FRACT", b.m("DIVIDE", b.add(y, b.mul(wave, 0.2)), sp2)), 0.5)
    rr2 = b.m("SQRT", b.add(b.mul(gy2, gy2), b.mul(gz2, gz2)))
    field = b.ss(0.42, 0.02, b.vm("LENGTH", b.vec(b.mul(b.sub(ay, 0.38), 1.6), b.mul(b.sub(z, 1.60), 0.85)), out=1))
    rdots = b.mul(b.mul(rear_glass, b.ss(0.98, 1.05, z)), b.ss(0.03, -0.03, b.sub(rr2, b.add(0.10, b.mul(0.28, field)))))
    rdot_sh = b.bsdf((0.45, 0.52, 0.60), 1.0, 0.25, emit=(0.25, 0.62, 1.0), emit_str=b.add(0.08, b.mul(field, 2.2)))
    # solar cells
    cs = 0.156
    cx = b.ab(b.sub(b.m("FRACT", b.m("DIVIDE", x, cs)), 0.5)); cy = b.ab(b.sub(b.m("FRACT", b.m("DIVIDE", y, cs)), 0.5))
    cell_gap = b.mx(b.ss(0.47, 0.49, cx), b.ss(0.47, 0.49, cy))
    bus = b.ss(0.012, 0.0, b.ab(b.sub(b.m("FRACT", b.m("DIVIDE", x, cs / 3)), 0.5)))
    sol_col = b.mixc(b.mx(cell_gap, b.mul(bus, 0.5)), (0.010, 0.014, 0.032), (0.40, 0.42, 0.46))
    solar_sh = b.bsdf(sol_col, 0.2, 0.25, coat=1.0, coat_rough=0.01)
    sh = b.mixs(clad, paint, cladding)
    sh = b.mixs(sill_line, sh, chrome)
    sh = b.mixs(black, sh, black_gl)
    sh = b.mixs(glass, sh, glass_sh)
    sh = b.mixs(nose, sh, dark_panel)
    sh = b.mixs(dots, sh, dot_sh)
    sh = b.mixs(rear_glass, sh, black_gl)
    sh = b.mixs(rdots, sh, rdot_sh)
    sh = b.mixs(solar, sh, solar_sh)

    sh = b.mixs(plate_rec, sh, dark_panel)
    if bake is not None:   # one channel of the same layering as an emission, for baking into a texture
        BK = (0.0, 0.0, 0.0)
        # in a game engine a metallic paint shows the street it mirrors: the bake keeps the paint mostly dielectric
        base = dict(color=paint_col, metal=b.mixf(bumper, 0.12, 0.55), rough=b.mixf(dirt, 0.22, 0.5), emit=BK)
        layers = [(clad, dict(color=clad_col, metal=0.25, rough=b.mixf(dirt, 0.38, 0.6), emit=BK)),
                  (sill_line, dict(color=(0.85, 0.86, 0.88), metal=1.0, rough=0.12, emit=BK)),
                  (black, dict(color=(0.006, 0.006, 0.007), metal=0.0, rough=0.05, emit=BK)),
                  (glass, dict(color=(0.02, 0.024, 0.028), metal=0.0, rough=0.03, emit=BK)),
                  (nose, dict(color=(0.025, 0.026, 0.028), metal=0.2, rough=0.25, emit=BK)),
                  (dots, dict(color=(0.80, 0.82, 0.85), metal=1.0, rough=0.18, emit=(0.48, 0.54, 0.60))),
                  (rear_glass, dict(color=(0.006, 0.006, 0.007), metal=0.0, rough=0.05, emit=BK)),
                  (rdots, dict(color=(0.45, 0.52, 0.60), metal=1.0, rough=0.25,
                               emit=b.mixc(b.add(0.08, b.mul(field, 2.2)), BK, (0.25, 0.62, 1.0)))),
                  (solar, dict(color=sol_col, metal=0.2, rough=0.25, emit=BK)),
                  (plate_rec, dict(color=(0.025, 0.026, 0.028), metal=0.2, rough=0.25, emit=BK))]
        colour = bake in ("color", "emit")
        v = base[bake]
        for m, P in layers:
            v = b.mixc(m, v, P[bake]) if colour else b.mixf(m, v, P[bake])
        em = b.N.new("ShaderNodeEmission"); b._in(em.inputs["Color"], v); em.inputs["Strength"].default_value = 1.0
        b.output(em.outputs[0])
        return mat
    inside = b.bsdf((0.035, 0.036, 0.038), 0.0, 0.7)
    sh = b.mixs(b.geo.outputs["Backfacing"], sh, inside)
    b.output(sh)
    return mat

def build_body():
    me = body_mesh()
    o = bpy.data.objects.new("van_body", me); link(o)
    o.data.materials.append(body_material())
    liner = simple_mat("wheel_liner", (0.02, 0.02, 0.02), 0.0, 0.9)
    sub = o.modifiers.new("subsurf", "SUBSURF"); sub.levels = 2; sub.render_levels = 2
    for c in arch_cutters():
        c.data.materials.append(liner)
        bo = o.modifiers.new("arch", "BOOLEAN"); bo.object = c; bo.operation = "DIFFERENCE"; bo.solver = "EXACT"
        bo.material_mode = "TRANSFER"
    return o

def front_recesses(body):
    """corner slots and the lower grille as recesses cut into the bumper (as in the reference), lined with a
    dark honeycomb mesh; placed on the body's surface found by raycasts before the cut"""
    mat = bpy.data.materials.new("bumper_mesh"); b = NB(mat)
    cell = b.voronoi(90.0, vec=b.vec(b.y, b.z))
    hole = b.ss(0.30, 0.22, cell)
    b.output(b.bsdf(b.mixc(hole, (0.03, 0.03, 0.034), (0.002, 0.002, 0.002)), 0.2, 0.4,
                    normal=b.bump(b.mul(hole, -1.0), 0.8, 0.004)))
    cuts = []
    def cutter(name, p, n, size, depth):
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); link(o, "cutters"); o.data.materials.append(mat)
        o.scale = (0.30, size[0], size[1])
        o.rotation_euler = (0, 0, math.atan2(n.y, n.x))
        o.location = p + n * (0.15 - depth)
        bv = o.modifiers.new("bevel", "BEVEL"); bv.width = min(size) * 0.25; bv.segments = 4
        bv.affect = "EDGES"
        o.hide_render = True; o.display_type = "WIRE"
        cuts.append(o)
    for side in (1, -1):
        p, n = surf((4, side * 0.835, 0.555), (-1, 0, 0))
        cutter("slot_cut", p, n, (0.15, 0.33), 0.045)
    p, n = surf((4, 0.0, 0.285), (-1, 0, 0))
    cutter("grille_cut", p, Vector((1, 0, 0)), (1.30, 0.11), 0.05)
    for c in cuts:
        bo = body.modifiers.new("recess", "BOOLEAN"); bo.object = c; bo.operation = "DIFFERENCE"
        bo.solver = "EXACT"; bo.material_mode = "TRANSFER"
    # horizontal slats across the grille opening
    slat = simple_mat("grille_slat", (0.02, 0.02, 0.022), 0.0, 0.35, coat=0.5)
    for zz in (0.255, 0.285, 0.315):
        q, m = surf((4, 0.0, zz), (-1, 0, 0))
        rounded_box("grille_slat", (0.012, 1.24, 0.008), q + Vector((-0.02, 0, 0)), mat=slat, levels=0)

# raycasts against the finished body, so that every part sits on the real surface
BVH = None
MISSES = []
def surf(origin, direction):
    hit, nrm, _, _ = BVH.ray_cast(Vector(origin), Vector(direction).normalized())
    if hit is None:
        MISSES.append(tuple(round(c, 2) for c in origin))
        return Vector(origin) * 0 + Vector((99, 99, -99)), Vector((0, 0, 1))
    return hit, nrm

def bvh_of(o):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg); me = ev.to_mesh()
    bm = bmesh.new(); bm.from_mesh(me); bm.transform(o.matrix_world)
    t = BVHTree.FromBMesh(bm); bm.free(); ev.to_mesh_clear(); return t

# ---------------------------------------------------------------------------------------------------------------
# Step 3 (models): wheels, arch flares, lights, mirrors, handles, wipers, the roof sensor, the interior.
def lathe(name, prof, steps=128, axis="Y"):
    """prof: [(radius, axial)] around the y axis; returns a mesh object"""
    bm = bmesh.new()
    vs = [bm.verts.new((r, a, 0.0)) for r, a in prof]
    es = [bm.edges.new((vs[i], vs[i + 1])) for i in range(len(vs) - 1)]
    bmesh.ops.spin(bm, geom=vs + es, axis=(0, 1, 0), cent=(0, 0, 0), angle=2 * math.pi, steps=steps, use_merge=True)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    return bpy.data.objects.new(name, me)

def tyre_material():
    mat = bpy.data.materials.new("tyre"); b = NB(mat)
    x, y, z = b.x, b.y, b.z
    r = b.m("SQRT", b.add(b.mul(x, x), b.mul(z, z)))
    ang = b.m("ARCTAN2", z, x)
    tread_zone = b.ss(0.335, 0.345, r)
    # tread: four circumferential grooves and angled sipes
    ay = b.ab(y)
    grooves = b.mx(b.band(ay, 0.020, 0.030, 0.002), b.band(ay, 0.068, 0.080, 0.002))
    sipes = b.ss(0.80, 0.95, b.m("SINE", b.add(b.mul(ang, 70.0), b.mul(y, 30.0))))
    sipes = b.mul(sipes, b.ss(0.098, 0.090, ay))
    h = b.mul(tread_zone, b.inv(b.mx(grooves, b.mul(sipes, 0.8))))
    # sidewall: a raised lettering ring band as a faint bump, dust towards the bottom
    wall_band = b.mul(b.inv(tread_zone), b.band(r, 0.27, 0.30, 0.004))
    lett = b.mul(wall_band, b.ss(0.6, 0.9, b.m("SINE", b.mul(ang, 90.0))))
    hn = b.bump(b.add(h, b.mul(lett, 0.3)), 0.6, 0.004)
    dust = b.mul(b.inv(tread_zone), b.add(0.25, b.mul(0.5, b.noise(30.0))))
    col = b.mixc(b.mul(dust, 0.35), (0.018, 0.018, 0.019), (0.12, 0.11, 0.10))
    b.output(b.bsdf(col, 0.0, b.mixf(tread_zone, 0.62, 0.8), normal=hn))
    return mat

def rim_material():
    mat = bpy.data.materials.new("rim"); b = NB(mat)
    x, z = b.x, b.z
    r = b.m("SQRT", b.add(b.mul(x, x), b.mul(z, z)))
    # two-tone aero face: machined silver outer ring, gloss black centre; brake dust near the edge
    ring = b.ss(0.203, 0.206, r)
    dust = b.mul(b.ss(0.12, 0.21, r), b.add(0.2, b.mul(0.6, b.noise(25.0))))
    col = b.mixc(ring, (0.012, 0.012, 0.014), (0.55, 0.56, 0.58))
    col = b.mixc(b.mul(dust, 0.45), col, (0.22, 0.19, 0.16))
    b.output(b.bsdf(col, b.mixf(ring, 0.3, 1.0), b.mixf(dust, 0.18, 0.5), coat=b.mixf(ring, 1.0, 0.0)))
    return mat

def wheel_template():
    # tyre: 235 mm wide, sidewall 141 mm, rim 17 in (radius 0.216 m)
    prof = []
    W2 = 0.1175
    for t in np.linspace(0, 1, 9):     # outer sidewall: bead -> shoulder
        a = W2 * (0.86 + 0.14 * math.sin(math.pi * t * 0.85))
        prof.append((0.216 + 0.120 * t, a))
    for t in np.linspace(0, 1, 9):     # shoulder round
        th = math.pi / 2 * t
        prof.append((0.336 + 0.021 * math.sin(th), W2 * 0.98 - 0.020 * (1 - math.cos(th)) - 0.0))
    for a in np.linspace(W2 * 0.78, -W2 * 0.78, 13):  # tread
        prof.append((0.357, a))
    prof += [(r, -a) for r, a in reversed(prof[:18])]
    prof = [(r, a) for r, a in prof]
    tyre = lathe("tyre", prof, 160)
    tyre.data.materials.append(tyre_material())
    # rim barrel and an aero face with five twisted openings
    rim = lathe("rim_barrel", [(0.205, -0.105), (0.214, -0.10), (0.216, -0.085), (0.205, -0.07), (0.205, 0.07),
                                (0.216, 0.085), (0.218, 0.096), (0.212, 0.100)], 128)
    rim.data.materials.append(simple_mat("rim_inner", (0.05, 0.05, 0.055), 1.0, 0.45))
    bm = bmesh.new()
    NR, NA = 26, 240
    grid = {}
    for i in range(NR + 1):
        rr = 0.045 + (0.214 - 0.045) * i / NR
        for j in range(NA):
            a = 2 * math.pi * j / NA
            dish = 0.090 - 0.030 * (1 - rr / 0.214) ** 1.5
            grid[(i, j)] = bm.verts.new((rr * math.cos(a), dish, rr * math.sin(a)))
    for i in range(NR):
        rr = 0.045 + (0.214 - 0.045) * (i + 0.5) / NR
        for j in range(NA):
            a = 2 * math.pi * (j + 0.5) / NA
            # ten openings between five pairs of slim spokes, slightly swept
            k = 2 * math.pi / 10
            ph = (a - 0.9 * (rr - 0.08)) % k / k
            if 0.072 < rr < 0.192 and 0.20 < ph < (0.86 if int((a - 0.9 * (rr - 0.08)) // k) % 2 else 0.80):
                continue
            bm.faces.new((grid[(i, j)], grid[(i + 1, j)], grid[(i + 1, (j + 1) % NA)], grid[(i, (j + 1) % NA)]))
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    me = bpy.data.meshes.new("rim_face"); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    face = bpy.data.objects.new("rim_face", me)
    so = face.modifiers.new("thick", "SOLIDIFY"); so.thickness = 0.012; so.offset = -1
    sub = face.modifiers.new("sub", "SUBSURF"); sub.levels = 1; sub.render_levels = 1
    face.data.materials.append(rim_material())
    cap = lathe("hub_cap", [(0.0, 0.093), (0.026, 0.0925), (0.034, 0.089), (0.036, 0.083)], 64)
    cap.data.materials.append(simple_mat("cap", (0.6, 0.62, 0.64), 1.0, 0.15))
    # brake: a rotor and a green caliper behind the openings
    rotor = lathe("rotor", [(0.07, 0.02), (0.165, 0.02), (0.165, 0.048), (0.07, 0.048)], 96)
    rmat = bpy.data.materials.new("rotor"); b = NB(rmat)
    rr = b.m("SQRT", b.add(b.mul(b.x, b.x), b.mul(b.z, b.z)))
    b.output(b.bsdf((0.30, 0.29, 0.28), 1.0, b.add(0.35, b.mul(0.3, b.noise(60.0))),
                    normal=b.bump(b.m("SINE", b.mul(rr, 900.0)), 0.05, 0.001)))
    rotor.data.materials.append(rmat)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    me = bpy.data.meshes.new("caliper"); bm.to_mesh(me); bm.free()
    cal = bpy.data.objects.new("caliper", me); cal.scale = (0.11, 0.05, 0.06); cal.location = (-0.10, 0.04, 0.10)
    cal.rotation_euler = (0, math.radians(-40), 0)
    cs = cal.modifiers.new("sub", "SUBSURF"); cs.levels = 2; cs.render_levels = 2
    cal.data.materials.append(simple_mat("caliper", (0.02, 0.33, 0.20), 0.0, 0.3, coat=1.0))
    parts = [tyre, rim, face, cap, rotor, cal]
    return parts

def place_wheels():
    tpl = wheel_template()
    for name, ax, side in (("fl", AXF, 1), ("fr", AXF, -1), ("rl", AXR, 1), ("rr", AXR, -1)):
        root = bpy.data.objects.new("wheel_" + name, None); link(root)
        root.location = (ax, side * 0.855, WR); root.scale = (WR / 0.357,) * 3
        root.rotation_euler = (0, 0, 0 if side > 0 else math.pi)
        for p in tpl:
            o = p.copy(); o.parent = root; link(o)
            if p.name == "caliper":   # the caliper stays at the rear of the disc on both sides
                o.location = (-0.10 * side, 0.04, 0.10)
    for p in tpl:
        bpy.data.objects.remove(p)

def arch_flares():
    mat = bpy.data.materials.new("flare"); b = NB(mat)
    b.output(b.bsdf((0.07, 0.072, 0.078), 0.0, 0.55, normal=b.bump(b.noise(700.0), 0.12, 0.001)))
    for ax in (AXF, AXR):
        for side in (1, -1):
            bm = bmesh.new()
            rings = []
            A = np.linspace(math.radians(-8), math.radians(188), 70)
            prof = [(ARCH - 0.005, -0.03), (ARCH + 0.010, 0.004), (ARCH + 0.060, 0.016), (ARCH + 0.105, 0.006),
                    (ARCH + 0.118, -0.03)]
            for a in A:
                ca, sa = math.cos(a), math.sin(a)
                zc = WR + sa * ARCH
                wy = hw(ax + ca * ARCH, max(zc, 0.3))
                rings.append([bm.verts.new((ax + ca * r, side * (wy + dy), WR + sa * r)) for r, dy in prof])
            for i in range(len(rings) - 1):
                for k in range(len(prof) - 1):
                    f = (rings[i][k], rings[i + 1][k], rings[i + 1][k + 1], rings[i][k + 1])
                    bm.faces.new(f if side > 0 else f[::-1])
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            me = bpy.data.meshes.new("flare"); bm.to_mesh(me); bm.free()
            for p in me.polygons: p.use_smooth = True
            o = bpy.data.objects.new("arch_flare", me); link(o); o.data.materials.append(mat)
            s = o.modifiers.new("sub", "SUBSURF"); s.levels = 1; s.render_levels = 2

def emissive(name, color, strength):
    m = bpy.data.materials.new(name); b = NB(m)
    b.output(b.bsdf(color, 0.0, 0.15, emit=color, emit_str=strength, coat=1.0)); return m

def tube(name, pts, radius, mat, cname="van"):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.bevel_depth = radius; cu.bevel_resolution = 4
    cu.use_fill_caps = True
    pts = [q for q in pts if q[2] > -50]          # points whose ray missed the body are dropped
    sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts): p.co = (*q, 1.0)
    o = bpy.data.objects.new(name, cu); link(o, cname); o.data.materials.append(mat); return o

def lights():
    white = emissive("led_white", (0.92, 0.96, 1.0), 22.0)
    red = emissive("led_red", (1.0, 0.03, 0.02), 10.0)
    # the light line across the dotted band at 0.93 m; at each end a lower line closes it into an eye
    bar = []
    for yy in np.linspace(-0.93, 0.93, 71):
        zz = 0.93 - 0.035 * (max(0.0, (abs(yy) - 0.76) / 0.17)) ** 2
        hit, n = surf((4, yy, zz), (-1, 0, 0)); bar.append(tuple(hit + n * 0.0075))
    tube("front_lightbar", bar, 0.0065, white)
    for side in (1, -1):
        eye = []
        for yy in np.linspace(0.62, 0.92, 16):
            zz = 0.875 + 0.02 * ((yy - 0.62) / 0.30) ** 2
            hit, n = surf((4, side * yy, zz), (-1, 0, 0)); eye.append(tuple(hit + n * 0.0075))
        tube("front_eye", eye, 0.0045, white)
        # the corner slots' lamps: a vertical line on each slot's outer edge
        col = []
        for zz in np.linspace(0.41, 0.70, 12):
            hit, n = surf((4, side * 0.895, zz), (-1, 0, 0)); col.append(tuple(hit + n * 0.010))
        tube("front_corner_lamp", col, 0.008, white)
        # the rear frame: a thin red line down each side of the glass, thicker as a tail lamp low down
        rc = []
        for zz in np.linspace(1.20, 2.05, 18):
            hit, n = surf((-4, side * 0.775, zz), (1, 0, 0)); rc.append(tuple(hit + n * 0.012))
        hit, n = surf((-4, side * 0.74, 2.08), (1, 0, 0)); rc.append(tuple(hit + n * 0.012))
        tube("rear_light", rc, 0.009, red)
        lamp = []
        for zz in np.linspace(0.78, 1.22, 10):
            hit, n = surf((-4, side * 0.775, zz), (1, 0, 0)); lamp.append(tuple(hit + n * 0.016))
        tube("rear_lamp", lamp, 0.017, red)
        hit, n = surf((-4, side * 0.70, 0.30), (1, 0, 0))
        tube("rear_reflector", [tuple(hit + n * 0.004 + Vector((0, -0.07, 0))), tuple(hit + n * 0.004 + Vector((0, 0.07, 0)))],
             0.008, emissive("reflector", (0.5, 0.02, 0.01), 0.3))
    top = []
    for yy in np.linspace(-0.74, 0.74, 40):
        hit, n = surf((-4, yy, 2.08), (1, 0, 0)); top.append(tuple(hit + n * 0.012))
    tube("rear_light_top", top, 0.009, red)

def rounded_box(name, size, loc, rot=(0, 0, 0), mat=None, levels=2, bevel=None):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new(name, me); link(o)
    o.scale = size; o.location = loc; o.rotation_euler = rot
    if bevel:
        bv = o.modifiers.new("bevel", "BEVEL"); bv.width = bevel; bv.segments = 3
    s = o.modifiers.new("sub", "SUBSURF"); s.levels = levels; s.render_levels = levels
    if mat: o.data.materials.append(mat)
    return o

def details():
    gloss_black = simple_mat("gloss_black", (0.01, 0.01, 0.012), 0.0, 0.12, coat=1.0)
    satin_black = simple_mat("satin_black", (0.02, 0.02, 0.022), 0.0, 0.45)
    mirror_mat = simple_mat("mirror_glass", (0.9, 0.9, 0.9), 1.0, 0.0)
    for side in (1, -1):
        # mirrors on the door's front top corner, on a short arm, a tall rounded black housing
        base, n = surf((1.56, side * 3, 1.22), (0, -side, 0))
        rounded_box("mirror_base", (0.10, 0.04, 0.06), base + n * 0.015, mat=gloss_black, levels=1, bevel=0.015)
        tip = Vector((base.x + 0.05, base.y + side * 0.17, 1.27))
        tube("mirror_arm", [tuple(base + n * 0.02), tuple(tip)], 0.014, gloss_black)
        rounded_box("mirror_housing", (0.08, 0.17, 0.25), (tip.x + 0.01, tip.y + side * 0.06, 1.31), mat=gloss_black,
                    levels=1, bevel=0.03)
        rounded_box("mirror_glass", (0.004, 0.145, 0.22), (tip.x - 0.032, tip.y + side * 0.06, 1.31), mat=mirror_mat,
                    levels=1, bevel=0.015)
        # vertical flush handles: the cab door near its rear edge, the sliding door near its front edge
        for (hx, hz_) in ((0.70, 1.02), (0.45, 1.02)):
            h, hn = surf((hx, side * 3, hz_), (0, -side, 0))
            rounded_box("door_handle", (0.04, 0.014, 0.15), h + hn * 0.004, mat=gloss_black, levels=1, bevel=0.012)
    # wipers parked along the base of the windscreen
    for yy, ln in ((0.32, 0.66), (-0.36, 0.58)):
        h, n = surf((2.28, yy, 4), (0, 0, -1))
        tube("wiper", [tuple(h + n * 0.012 + Vector((0, -ln / 2, 0))), tuple(h + n * 0.012 + Vector((0, ln / 2, 0.0)))],
             0.006, satin_black)
    # the sensor box on the roof's front edge: a black housing with a camera window facing forward
    h, n = surf((1.12, 0, 4), (0, 0, -1))
    lens = simple_mat("lens", (0.02, 0.03, 0.05), 0.0, 0.02, coat=1.0)
    rounded_box("roof_sensor", (0.30, 0.36, 0.15), h + Vector((0.06, 0, 0.045)), mat=gloss_black, levels=1, bevel=0.03)
    for yy in (0.07, -0.07):
        rounded_box("roof_camera", (0.012, 0.10, 0.07), h + Vector((0.212, yy, 0.05)), mat=lens, levels=1, bevel=0.015)
    h, n = surf((1.87, 3, 1.00), (0, -1, 0))
    rounded_box("charge_socket", (0.10, 0.012, 0.13), h + n * 0.004, mat=gloss_black, levels=1, bevel=0.012)
    for i, xx in enumerate((-0.10, 0.10, 0.30)):
        h, n = surf((xx, 3, 0.31), (0, -1, 0))
        rounded_box("sill_socket", (0.085, 0.010, 0.085), h + n * 0.004, mat=gloss_black, levels=1, bevel=0.008)
        rounded_box("sill_socket_ring", (0.045, 0.004, 0.045), h + n * 0.010,
                    mat=emissive("socket_led", (0.1, 1.0, 0.4), 3.0) if i == 1 else lens, levels=1, bevel=0.006)

def interior():
    trim = simple_mat("trim", (0.10, 0.10, 0.105), 0.0, 0.6)
    seat = bpy.data.materials.new("seat"); b = NB(seat)
    b.output(b.bsdf((0.28, 0.27, 0.26), 0.0, 0.75, normal=b.bump(b.noise(400.0), 0.2, 0.001)))
    rounded_box("dash", (0.50, 1.80, 0.26), (2.05, 0, 0.98), mat=trim, bevel=0.04)
    rounded_box("dash_screen", (0.02, 0.40, 0.15), (1.82, 0.12, 1.17), rot=(0, math.radians(-25), 0),
                mat=emissive("screen", (0.15, 0.55, 0.45), 1.5), levels=1)
    wh = lathe("steering", [(0.17, -0.016), (0.19, -0.016), (0.19, 0.016), (0.17, 0.016)], 64)
    link(wh); wh.location = (1.70, 0.50, 1.17); wh.rotation_euler = (0, math.radians(-58), math.radians(90))
    wh.data.materials.append(trim)
    for yy in (0.50, -0.50):
        rounded_box("seat_base", (0.50, 0.52, 0.16), (1.12, yy, 0.78), mat=seat, bevel=0.03)
        rounded_box("seat_back", (0.14, 0.50, 0.70), (0.84, yy, 1.18), rot=(0, math.radians(-12), 0), mat=seat,
                    bevel=0.04)
        rounded_box("headrest", (0.10, 0.26, 0.17), (0.78, yy, 1.62), mat=seat, bevel=0.03)
    lamp = bpy.data.objects.new("cab_light", bpy.data.lights.new("cab_light", "AREA")); link(lamp)
    lamp.data.size = 1.0; lamp.data.energy = 10.0; lamp.data.color = (1.0, 0.96, 0.9)
    lamp.location = (1.30, 0, 2.10); lamp.rotation_euler = (0, 0, 0)
    lamp.visible_camera = False; lamp.visible_glossy = False; lamp.visible_transmission = False
    rounded_box("bulkhead", (0.03, 2.3, 2.4), (0.55, 0, 1.20), mat=simple_mat("bulkhead", (0.10, 0.10, 0.105), 0.0, 0.6),
                levels=1)

# ---------------------------------------------------------------------------------------------------------------
# Step 5: printed matter. The livery is vinyl: text and the bolt badge as thin meshes laid on the real surface.
NAVY = (0.035, 0.05, 0.13); GREEN = (0.0, 0.42, 0.25)
def text_mesh(name, s, font, size, mat, extrude=0.0004, align="LEFT"):
    cu = bpy.data.curves.new(name, "FONT"); cu.body = s; cu.size = size; cu.extrude = extrude
    cu.font = bpy.data.fonts.load(os.path.join(FONT_DIR, font), check_existing=True); cu.align_x = align
    o = bpy.data.objects.new(name, cu); link(o); o.data.materials.append(mat); return o

def badge(name, radius, mat_bg, mat_fg):
    bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=64, radius=radius)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); link(o); o.data.materials.append(mat_bg)
    pts = [(0.10, 0.62), (-0.30, -0.06), (-0.02, -0.06), (-0.12, -0.62), (0.30, 0.10), (0.02, 0.10)]
    bm = bmesh.new(); vs = [bm.verts.new((px * radius, py * radius, 0.0006)) for px, py in pts]; bm.faces.new(vs)
    me = bpy.data.meshes.new(name + "_bolt"); bm.to_mesh(me); bm.free()
    b = bpy.data.objects.new(name + "_bolt", me); link(b); b.data.materials.append(mat_fg); b.parent = o
    return o

DECALS = []
def place_on(o, point, normal, rot):
    o.rotation_euler = rot; o.location = point + normal * 0.0012
    DECALS.append(o)

def wrap_decals(body):
    """every decal (and its children) as a mesh, its vertices pulled onto the body 1.2 mm proud"""
    dg = bpy.context.evaluated_depsgraph_get()
    todo = []
    for o in DECALS:
        todo.append(o); todo += list(o.children)
    for o in todo:
        if o.type == "FONT":
            me = bpy.data.meshes.new_from_object(o.evaluated_get(dg))
            m = bpy.data.objects.new(o.name, me); link(m); m.matrix_world = o.matrix_world.copy()
            m.parent = o.parent
            if o.parent: m.matrix_parent_inverse = o.matrix_parent_inverse.copy()
            bpy.data.objects.remove(o); o = m
        sw = o.modifiers.new("wrap", "SHRINKWRAP"); sw.target = body; sw.wrap_method = "NEAREST_SURFACEPOINT"
        sw.wrap_mode = "OUTSIDE_SURFACE"; sw.offset = 0.0012

def battery_icon(name, h, mat):
    """an outlined battery with a bolt, as one flat mesh in the XY plane, h high"""
    w, t = 1.9 * h, 0.12 * h
    bm = bmesh.new()
    def quad(x0, y0, x1, y1):
        bm.faces.new([bm.verts.new((x0, y0, 0)), bm.verts.new((x1, y0, 0)), bm.verts.new((x1, y1, 0)),
                      bm.verts.new((x0, y1, 0))])
    quad(-w / 2, -h / 2, w / 2, -h / 2 + t); quad(-w / 2, h / 2 - t, w / 2, h / 2)
    quad(-w / 2, -h / 2 + t, -w / 2 + t, h / 2 - t); quad(w / 2 - t, -h / 2 + t, w / 2, h / 2 - t)
    quad(w / 2, -0.18 * h, w / 2 + 0.14 * h, 0.18 * h)
    pts = [(0.10, 0.36), (-0.22, -0.04), (-0.02, -0.04), (-0.10, -0.36), (0.22, 0.06), (0.02, 0.06)]
    bm.faces.new([bm.verts.new((px * h, py * h, 0)) for px, py in pts])
    for x0 in (-0.62, -0.38):
        quad(x0 * h, -0.30 * h, (x0 + 0.17) * h, 0.30 * h)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); link(o); o.data.materials.append(mat); return o

def livery():
    navy = simple_mat("vinyl_navy", NAVY, 0.0, 0.35, coat=0.6)
    green = simple_mat("vinyl_green", GREEN, 0.0, 0.35, coat=0.6)
    white = simple_mat("vinyl_white", (0.85, 0.87, 0.88), 0.0, 0.35, coat=0.6)
    green_glow = emissive("glow_green", (0.10, 1.0, 0.40), 5.0)
    for side in (1, -1):
        rot = (math.pi / 2, 0, math.pi) if side > 0 else (math.pi / 2, 0, 0)
        # the name small and white on the black band above the sliding door, like the reference's
        h, n = surf((-0.10, side * 3, 2.10), (0, -side, 0))
        t = text_mesh("livery_band", "ELECTRO", "Arial Bold.ttf", 0.075, white, align="CENTER"); place_on(t, h, n, rot)
        # on the rear quarter: a battery with a bolt, %100 and ELEKTRİKLİ under it
        xq = -1.95
        h, n = surf((xq, side * 3, 1.78), (0, -side, 0))
        place_on(battery_icon("livery_battery", 0.16, navy), h, n, rot)
        h, n = surf((xq, side * 3, 1.52), (0, -side, 0))
        t = text_mesh("livery_pct", "%100", "Arial Black.ttf", 0.15, navy, align="CENTER"); place_on(t, h, n, rot)
        h, n = surf((xq, side * 3, 1.40), (0, -side, 0))
        t = text_mesh("livery_word", "ELEKTRİKLİ", "Arial Bold.ttf", 0.075, navy, align="CENTER"); place_on(t, h, n, rot)
    # the front: a small name over the light line; the rear: the glowing word low on the black glass
    h, n = surf((4, -0.42, 0.985), (-1, 0, 0))
    t = text_mesh("front_name", "ELECTRO", "Arial Bold.ttf", 0.036, white, align="CENTER")
    place_on(t, h, n, (math.pi / 2, 0, math.pi / 2))
    for yy in (0.07, -0.07):
        h, n = surf((-4, yy, 1.30), (1, 0, 0))
        rounded_box("rear_handle", (0.022, 0.035, 0.15), h + n * 0.012,
                    mat=simple_mat("rear_handle", (0.02, 0.02, 0.022), 0.0, 0.3, coat=1.0), levels=1, bevel=0.01)
    # printed on the solar roof, as in the reference's top view: the name and %100 ELEKTRİKLİ
    for txt, xx, size, font in (("ELECTRO", -0.35, 0.30, "Arial Bold.ttf"), ("%100 ELEKTRİKLİ", -0.35, 0.10, "Arial.ttf")):
        h, n = surf((xx, 0.0 if size > 0.2 else -0.0, 4), (0, 0, -1))
        t = text_mesh("roof_" + txt[:4], txt, font, size, white, align="CENTER")
        t.rotation_euler = (0, 0, math.pi)
        t.location = h + Vector((0.0, 0.06 if size > 0.2 else 0.22, 0.0015))
        DECALS.append(t)
    h, n = surf((-4, 0, 0.84), (1, 0, 0))
    t = text_mesh("rear_word", "ELEKTRİKLİ", "Arial Bold.ttf", 0.085, green_glow, align="CENTER")
    place_on(t, h, n, (math.pi / 2, 0, -math.pi / 2))

def plate(name, loc, normal, rot):
    pm = simple_mat("plate_white", (0.86, 0.87, 0.86), 0.0, 0.35, coat=0.5)
    blue = simple_mat("plate_blue", (0.01, 0.10, 0.45), 0.0, 0.35)
    ink = simple_mat("plate_ink", (0.01, 0.01, 0.01), 0.0, 0.4)
    root = bpy.data.objects.new(name, None); link(root)
    root.location = loc + normal * 0.012; root.rotation_euler = rot
    p = rounded_box(name + "_plate", (0.52, 0.11, 0.006), (0, 0, 0), mat=pm, levels=1, bevel=0.004); p.parent = root
    bb = rounded_box(name + "_band", (0.045, 0.104, 0.002), (-0.232, 0, 0.004), mat=blue, levels=0); bb.parent = root
    t = text_mesh(name + "_tr", "TR", "Arial Bold.ttf", 0.028, simple_mat("plate_tr", (0.9, 0.9, 0.9)), align="CENTER")
    t.parent = root; t.location = (-0.232, -0.040, 0.005)
    t = text_mesh(name + "_no", "34 ELC 026", "DIN Condensed Bold.ttf", 0.082, ink, align="CENTER")
    t.parent = root; t.location = (0.025, -0.030, 0.0035)

def plates():
    h, n = surf((4, 0, 0.57), (-1, 0, 0)); plate("plate_front", h, n, (math.pi / 2, 0, math.pi / 2))
    h, n = surf((-4, 0, 0.50), (1, 0, 0)); plate("plate_rear", h, n, (math.pi / 2, 0, -math.pi / 2))

# ---------------------------------------------------------------------------------------------------------------
# The yard: worn concrete with painted bays, warehouses with roller doors, a charger, a physical sky and sun.
def ground():
    me = bpy.data.meshes.new("ground")
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=60); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("ground", me); link(o, "yard")
    mat = bpy.data.materials.new("asphalt"); b = NB(mat)
    x, y = b.x, b.y
    # asphalt as in the reference: dark, with a pale aggregate, patches, oil and rubber, worn white lane paint
    big = b.noise(0.35, 6.0, 0.6); mid = b.noise(4.0, 8.0, 0.6); fine = b.noise(260.0, 2.0, 0.5)
    agg = b.ss(0.08, 0.02, b.voronoi(420.0))
    base = b.mixc(b.ss(0.3, 0.75, big), (0.060, 0.060, 0.062), (0.085, 0.084, 0.083))
    base = b.mixc(b.mul(b.ss(0.45, 0.7, mid), 0.4), base, (0.045, 0.045, 0.046))
    base = b.mixc(b.mul(agg, 0.5), base, (0.20, 0.20, 0.19))
    stain = b.mul(b.ss(0.62, 0.70, b.noise(1.6, 3.0, 0.5)), b.ss(1.6, 0.5, b.ab(y)))
    marks = b.mul(b.ss(0.55, 0.75, b.noise(1.0, 2.0, 0.5, vec=b.vec(b.mul(x, 0.08), b.mul(y, 3.0)))), 0.5)
    patch = b.mul(b.ss(0.55, 0.68, b.noise(0.6, 4.0, 0.6)), 0.5)
    base = b.mixc(patch, base, (0.11, 0.108, 0.105))
    base = b.mixc(b.mx(b.mul(stain, 0.7), b.mul(marks, 0.5)), base, (0.025, 0.025, 0.025))
    dash = b.ss(0.52, 0.48, b.m("FRACT", b.m("DIVIDE", x, 3.0)))
    lines = b.mx(b.mul(b.band(b.ab(y), 2.35, 2.47, 0.004), dash), b.band(y, -6.12, -6.0, 0.004))
    lines = b.mx(lines, b.mul(b.band(y, 6.0, 6.12, 0.004), dash))
    yellow = b.band(y, -9.0, -8.85, 0.004)
    wear = b.ss(0.30, 0.60, b.noise(9.0, 6.0, 0.7))
    base = b.mixc(b.mul(lines, wear), base, (0.75, 0.75, 0.72))
    base = b.mixc(b.mul(yellow, wear), base, (0.80, 0.60, 0.05))
    rough = b.mixf(b.mul(stain, 0.6), b.add(0.80, b.mul(0.12, fine)), 0.45)
    rough = b.mixf(b.mul(lines, wear), rough, 0.55)
    nrm = b.bump(b.add(b.mul(fine, 0.5), b.mul(agg, 0.5)), 0.45, 0.002)
    b.output(b.bsdf(base, 0.0, rough, normal=nrm))
    o.data.materials.append(mat)

def warehouse(name, loc, length, depth, height, rot_z, doors=5):
    clad = bpy.data.materials.new("cladding"); b = NB(clad)
    rib = b.m("SINE", b.mul(b.x, 2 * math.pi / 0.20))
    b.output(b.bsdf((0.56, 0.58, 0.60), 0.7, b.add(0.35, b.mul(0.2, b.noise(3.0))),
                    normal=b.bump(rib, 0.6, 0.012)))
    o = rounded_box(name, (length, depth, height), (0, 0, height / 2), mat=clad, levels=0)
    o.modifiers.clear()
    root = bpy.data.objects.new(name + "_root", None); link(root, "yard")
    for c in o.users_collection: c.objects.unlink(o)
    link(o, "yard"); o.parent = root
    door_m = bpy.data.materials.new("roller_door"); b = NB(door_m)
    slat = b.m("SINE", b.mul(b.z, 2 * math.pi / 0.09))
    b.output(b.bsdf((0.26, 0.28, 0.30), 0.6, 0.45, normal=b.bump(slat, 0.8, 0.008)))
    frame = simple_mat("door_frame", (0.80, 0.62, 0.05), 0.0, 0.5)
    bumper = simple_mat("dock_bumper", (0.02, 0.02, 0.02), 0.0, 0.8)
    glass_band = simple_mat("window_band", (0.05, 0.07, 0.09), 0.3, 0.08, coat=1.0)
    for i in range(doors):
        xx = -length / 2 + length * (i + 0.5) / doors
        d = rounded_box("roller", (3.2, 0.06, 3.6), (xx, -depth / 2 - 0.02, 1.8 + 1.0), mat=door_m, levels=0)
        d.modifiers.clear(); d.parent = root; [c.objects.unlink(d) for c in d.users_collection]; link(d, "yard")
        for dx in (-1.7, 1.7):
            f = rounded_box("door_post", (0.15, 0.12, 4.8), (xx + dx, -depth / 2 - 0.05, 2.4), mat=frame, levels=0)
            f.modifiers.clear(); f.parent = root; [c.objects.unlink(f) for c in f.users_collection]; link(f, "yard")
        for dx in (-1.25, 1.25):
            p = rounded_box("dock_pad", (0.25, 0.20, 0.40), (xx + dx, -depth / 2 - 0.12, 1.0), mat=bumper, levels=0)
            p.modifiers.clear(); p.parent = root; [c.objects.unlink(p) for c in p.users_collection]; link(p, "yard")
    dock = rounded_box("dock", (length, 1.6, 1.0), (0, -depth / 2 - 0.8, 0.5),
                       mat=simple_mat("dock_concrete", (0.45, 0.44, 0.42), 0.0, 0.85), levels=0)
    dock.modifiers.clear(); dock.parent = root; [c.objects.unlink(dock) for c in dock.users_collection]; link(dock, "yard")
    wb = rounded_box("window_band", (length - 2, 0.05, 1.0), (0, -depth / 2 - 0.03, height - 1.6), mat=glass_band,
                     levels=0)
    wb.modifiers.clear(); wb.parent = root; [c.objects.unlink(wb) for c in wb.users_collection]; link(wb, "yard")
    root.location = loc; root.rotation_euler = (0, 0, rot_z)

def charger(loc, rot_z):
    body = simple_mat("charger_body", (0.85, 0.86, 0.87), 0.0, 0.3, coat=1.0)
    root = bpy.data.objects.new("charger", None); link(root, "yard"); root.location = loc; root.rotation_euler = (0, 0, rot_z)
    parts = [rounded_box("charger_post", (0.32, 0.22, 1.75), (0, 0, 0.875), mat=body, bevel=0.03),
             rounded_box("charger_screen", (0.20, 0.01, 0.26), (0, -0.112, 1.30),
                         mat=emissive("charger_screen", (0.1, 0.6, 0.4), 2.0), levels=1),
             rounded_box("charger_band", (0.33, 0.23, 0.05), (0, 0, 1.60), mat=emissive("charger_led", (0.1, 1, 0.5), 6),
                         levels=1)]
    for p in parts:
        [c.objects.unlink(p) for c in p.users_collection]; link(p, "yard"); p.parent = root

SUN_EL, SUN_AZ = 34.0, 55.0   # the sun towards the front right of the van (+x, -y), mid-morning
def sky():
    w = bpy.data.worlds.new("sky"); sc.world = w; w.use_nodes = True; nt = w.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_WORLD": nt.nodes.remove(n)
    s = nt.nodes.new("ShaderNodeTexSky"); s.sky_type = "MULTIPLE_SCATTERING"
    s.sun_elevation = math.radians(SUN_EL); s.sun_rotation = math.radians(SUN_AZ); s.sun_disc = False
    s.altitude = 50; s.air_density = 1.0; s.aerosol_density = 1.6
    bg = nt.nodes.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 0.35
    # the sun as a lamp: the same direction, a 0.55 degree disc for real soft-edged shadows
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN")); link(sun, "yard")
    sun.data.energy = 4.2; sun.data.angle = math.radians(0.55); sun.data.color = (1.0, 0.95, 0.88)
    d = Vector((math.cos(math.radians(SUN_EL)) * math.cos(math.radians(SUN_AZ)),
                math.cos(math.radians(SUN_EL)) * math.sin(math.radians(SUN_AZ)), math.sin(math.radians(SUN_EL))))
    sun.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    nt.links.new(s.outputs[0], bg.inputs[0])
    nt.links.new(bg.outputs[0], [n for n in nt.nodes if n.type == "OUTPUT_WORLD"][0].inputs["Surface"])

def yard():
    ground()
    warehouse("warehouse_north", (2.0, 23.0, 0), 44, 18, 10, 0.0)
    warehouse("warehouse_west", (-26.0, -0.4, 0), 30, 16, 9, math.pi / 2, doors=4)
    warehouse("warehouse_south", (0.0, -26.0, 0), 44, 14, 8, math.pi)
    charger((-8.5, -5.0, 0), 0.0)
    charger((8.5, -5.0, 0), 0.0)
    sky()

# ---------------------------------------------------------------------------------------------------------------
def camera(name, loc, target, lens):
    cam = bpy.data.objects.get("cam") or bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
    sc.camera = cam; cam.data.lens = lens; cam.data.sensor_width = 36
    cam.location = loc; cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.use_dof = False

SHOT = {
    # the reference's four panels: front three-quarter, left side, front and rear, top
    "ref_34": ((4.6, 6.3, 1.05), (-0.25, 0.0, 1.08), 30),
    "ref_side": ((0.05, 8.8, 1.20), (0.05, 0.0, 1.08), 38),
    "ref_front": ((13.5, 0.0, 1.30), (0.0, 0.0, 1.15), 85),
    "ref_rear": ((-13.5, 0.0, 1.45), (0.0, 0.0, 1.20), 85),
    "ref_top": None,
    # the all-round sheet: straight views on long lenses, the four corners, one from above
    "s_front": ((13.5, 0.0, 1.30), (0.0, 0.0, 1.15), 85),
    "s_rear": ((-13.5, 0.0, 1.40), (0.0, 0.0, 1.15), 85),
    "s_left": ((0.0, 13.0, 1.20), (0.0, 0.0, 1.10), 60),
    "s_right": ((0.0, -13.0, 1.20), (0.0, 0.0, 1.10), 60),
    "s_fl": ((6.6, 6.4, 1.55), (0.0, 0.0, 1.05), 45),
    "s_fr": ((6.6, -6.4, 1.55), (0.0, 0.0, 1.05), 45),
    "s_rl": ((-6.6, 6.4, 1.75), (0.0, 0.0, 1.10), 45),
    "s_rr": ((-6.6, -6.4, 1.75), (0.0, 0.0, 1.10), 45),
    "s_high": ((6.0, -7.0, 5.2), (0.0, 0.0, 0.9), 40),
    "front34": ((6.4, -4.4, 1.25), (0.1, 0.2, 1.05), 38),
    "rear34": ((-6.4, -4.6, 1.55), (0, 0.1, 1.15), 38),
    "detail": ((3.9, 2.3, 1.10), (2.3, 0.5, 0.95), 45),
    "wheel": ((2.8, 2.3, 0.45), (1.82, 0.95, 0.37), 50),
}

def render_setup():
    sc.render.engine = "CYCLES"
    pr = bpy.context.preferences.addons["cycles"].preferences
    pr.compute_device_type = "METAL"; pr.get_devices()
    for d in pr.devices: d.use = d.type == "METAL"
    sc.cycles.device = "GPU"
    sc.cycles.samples = SPP; sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 10; sc.cycles.transparent_max_bounces = 16
    sc.render.resolution_x = RES; sc.render.resolution_y = int(RES * 9 / 16)
    sc.view_settings.view_transform = "AgX"
    try: sc.view_settings.look = "AgX - Punchy"
    except Exception: pass
    sc.view_settings.exposure = -0.15

# ---------------------------------------------------------------------------------------------------------------
# The game asset (--export): the van as Import/van_v2/electro_van_v2.glb for Unreal (import_van_v2.py). The body is
# one shader of exact masks, which Unreal cannot read, so it is baked into textures (colour, roughness and metal,
# normal, glow) on a lighter mesh; the glass is cut out as its own part; the other parts get plain materials. The
# meshes and slot names are the old van's: the body "electro_truck" and "wheel_fl/fr/rl/rr" in the van's frame,
# "trk_glass", "trk_tail" (the brake light), "trk_tyre", and "cab_nav" for the cab's navigation screen.
TEX = int(arg("--tex", "4096"))

def _rbox(px, py, cx, cy, hx, hy, r):
    qx, qy = abs(px - cx) - hx + r, abs(py - cy) - hy + r
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r

def _in_glass(co, n):
    x, y, z = co
    if 0.30 < n.z < 0.86 and _rbox(x, y, 1.855, 0.0, 0.50, 0.72, 0.12) + 0.035 < -0.004:
        return True
    xline = 2.27 - 1.04 * (z - 1.11)
    d = max(0.68 - x, 1.20 - z, z - 1.99, (x - xline) * 0.69)
    return abs(n.y) > 0.6 and d + 0.018 < -0.004

def _plain(mat):
    """a node-built material as one Principled BSDF with constants, which glTF carries"""
    look = {"tyre": ((0.02, 0.02, 0.022), 0.0, 0.8), "rim": ((0.015, 0.015, 0.017), 0.3, 0.2),
            "rotor": ((0.30, 0.29, 0.28), 1.0, 0.45), "flare": ((0.07, 0.072, 0.078), 0.0, 0.55),
            "seat": ((0.28, 0.27, 0.26), 0.0, 0.75), "bumper_mesh": ((0.01, 0.01, 0.012), 0.0, 0.4)}
    key = next((k for k in look if mat.name.startswith(k)), None)
    if key is None:
        return
    col, met, rough = look[key]
    nt = mat.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL": nt.nodes.remove(n)
    p = nt.nodes.new("ShaderNodeBsdfPrincipled")
    p.inputs["Base Color"].default_value = (*col, 1); p.inputs["Metallic"].default_value = met
    p.inputs["Roughness"].default_value = rough
    nt.links.new(p.outputs[0], [n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"][0].inputs["Surface"])

def _as_mesh(o):
    """the object as an evaluated mesh object in world space (curves, text, modifiers applied)"""
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    me.transform(o.matrix_world)
    m = bpy.data.objects.new(o.name + "_m", me); sc.collection.objects.link(m)
    return m

def _join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1: bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active; o.name = name; o.data.name = name
    return o

def export_game(body):
    pr = bpy.context.preferences.addons["cycles"].preferences
    pr.compute_device_type = "METAL"; pr.get_devices()
    for d in pr.devices: d.use = d.type == "METAL"
    sc.render.engine = "CYCLES"; sc.cycles.device = "GPU"; sc.cycles.samples = 4
    # 1. the body at one subdivision level, the arches and recesses cut, as a plain mesh
    body.modifiers["subsurf"].levels = 1
    bpy.context.view_layer.update()
    gb = _as_mesh(body); gb.name = "body_game"
    for i in range(len(gb.data.materials)):   # the shader slot keeps the masks for baking
        pass
    # 2. the glass faces apart (both windscreen and the cab door windows; the black frit hides their edge)
    bm = bmesh.new(); bm.from_mesh(gb.data); bm.faces.ensure_lookup_table()
    glass_idx = len(gb.data.materials)
    gmat = bpy.data.materials.new("trk_glass"); gmat.use_nodes = True
    gp = gmat.node_tree.nodes["Principled BSDF"]; gp.inputs["Base Color"].default_value = (0.02, 0.025, 0.03, 1)
    gp.inputs["Roughness"].default_value = 0.02; gp.inputs["Alpha"].default_value = 0.4
    gb.data.materials.append(gmat)
    ng = 0
    for f in bm.faces:
        if f.material_index == 0 and all(_in_glass(v.co, f.normal) for v in f.verts):
            f.material_index = glass_idx; ng += 1
    bm.to_mesh(gb.data); bm.free()
    print("EXPORT glass faces", ng, "of", len(gb.data.polygons))
    # 3. UVs and the bakes: one texture set for the painted faces
    bpy.ops.object.select_all(action="DESELECT"); gb.select_set(True); bpy.context.view_layer.objects.active = gb
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.002, area_weight=0.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    shader = gb.data.materials[0]
    imgs = {}
    def bake(channel, btype):
        img = bpy.data.images.new("van_" + channel, TEX, TEX, alpha=False, float_buffer=False)
        img.colorspace_settings.name = "sRGB" if channel in ("color", "emit") else "Non-Color"
        mat = shader if channel == "normal" else body_material(bake=channel)
        node = mat.node_tree.nodes.new("ShaderNodeTexImage"); node.image = img
        mat.node_tree.nodes.active = node
        gb.data.materials[0] = mat
        bpy.ops.object.bake(type=btype, margin=8, use_clear=True)
        mat.node_tree.nodes.remove(node)
        imgs[channel] = img
        print("EXPORT baked", channel)
    for ch in ("color", "rough", "metal", "emit"):
        bake(ch, "EMIT")
    bake("normal", "NORMAL")
    # roughness and metal into one glTF metallicRoughness image (G roughness, B metal)
    n = TEX * TEX * 4
    r = np.empty(n, np.float32); m_ = np.empty(n, np.float32)
    imgs["rough"].pixels.foreach_get(r); imgs["metal"].pixels.foreach_get(m_)
    orm = np.ones(n, np.float32); orm[1::4] = r[0::4]; orm[2::4] = m_[0::4]
    im = bpy.data.images.new("van_orm", TEX, TEX, alpha=False); im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(orm); imgs["orm"] = im
    for k, im in imgs.items():
        im.filepath_raw = os.path.join(OUT, "textures", f"van_{k}.png"); im.file_format = "PNG"
        os.makedirs(os.path.dirname(im.filepath_raw), exist_ok=True); im.save()
    # the body's game material: the baked set in one Principled BSDF
    bmat = bpy.data.materials.new("van_body_baked"); bmat.use_nodes = True; nt = bmat.node_tree
    pb = nt.nodes["Principled BSDF"]
    def tex(name):
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = imgs[name]; return t
    nt.links.new(tex("color").outputs[0], pb.inputs["Base Color"])
    sep = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(tex("orm").outputs[0], sep.inputs[0])
    nt.links.new(sep.outputs[1], pb.inputs["Roughness"]); nt.links.new(sep.outputs[2], pb.inputs["Metallic"])
    nm = nt.nodes.new("ShaderNodeNormalMap"); nt.links.new(tex("normal").outputs[0], nm.inputs["Color"])
    nt.links.new(nm.outputs[0], pb.inputs["Normal"])
    nt.links.new(tex("emit").outputs[0], pb.inputs["Emission Color"]); pb.inputs["Emission Strength"].default_value = 4.0
    pb.inputs["Coat Weight"].default_value = 0.0
    gb.data.materials[0] = bmat
    # 4. the other parts: plain materials, the slot names the game knows
    for mat in bpy.data.materials:
        if mat.node_tree: _plain(mat)
    rename = {"led_red": None, "screen": "cab_nav", "tyre": "trk_tyre"}
    for old, new in rename.items():
        if new and bpy.data.materials.get(old): bpy.data.materials[old].name = new
    tail = emissive("trk_tail", (1.0, 0.03, 0.02), 10.0)       # the thick tail lamps: Unreal's brake material
    for o in list(COL["van"].objects):
        if o.name.startswith("rear_lamp"): o.data.materials[0] = tail
    # the dash screen as a plane with 0..1 UVs, so the game's navigation picture fits it
    ds = bpy.data.objects.get("dash_screen")
    if ds:
        bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5, calc_uvs=True)
        me = bpy.data.meshes.new("cab_nav"); bm.to_mesh(me); bm.free()
        pl = bpy.data.objects.new("cab_nav_plane", me); link(pl)
        pl.matrix_world = ds.matrix_world @ Matrix.Rotation(math.pi / 2, 4, "Y")
        pl.scale = (0.30, 0.40, 1.0)  # 0.15 m x 0.40 m after the grid's 0.5 half size
        pl.location = ds.location + Vector((-0.012, 0, 0))
        pl.data.materials.append(bpy.data.materials["cab_nav"])
        bpy.data.objects.remove(ds)
    # 5. the wheels, each joined in the van's frame; the body and everything else joined into electro_truck
    wheels = []
    for nm_ in ("fl", "fr", "rl", "rr"):
        root = bpy.data.objects["wheel_" + nm_]; root.name = "hub_" + nm_   # the joined mesh takes the name
        for c in root.children:
            for md in c.modifiers:
                if md.type == "SUBSURF": md.levels = 0
        parts = [_as_mesh(c) for c in root.children]
        w = _join(parts, "wheel_" + nm_)
        dec = w.modifiers.new("lighter", "DECIMATE"); dec.ratio = 0.5
        bpy.context.view_layer.objects.active = w; bpy.ops.object.modifier_apply(modifier="lighter")
        wheels.append(w)
    skip = {"van_body", "body_game"}
    rest = [o for o in COL["van"].objects if o.type in {"MESH", "CURVE", "FONT"} and o.name not in skip
            and not (o.parent and o.parent.name.startswith("hub_"))]
    parts = [_as_mesh(o) for o in rest]
    for o in rest: o.hide_set(True)
    truck = _join([gb] + parts, "electro_truck")
    # 6. export the five meshes
    bpy.ops.object.select_all(action="DESELECT")
    for o in [truck] + wheels: o.select_set(True)
    path = os.path.join(OUT, "electro_van_v2.glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", use_selection=True, export_apply=True)
    print("EXPORT", path, "triangles",
          sum(len(p.vertices) - 2 for o in [truck] + wheels for p in o.data.polygons))

def main():
    global BVH
    body = build_body()
    bpy.context.view_layer.update()
    BVH = bvh_of(body)
    front_recesses(body)
    bpy.context.view_layer.update()
    BVH = bvh_of(body)
    place_wheels(); arch_flares(); lights(); details(); interior(); livery(); plates()
    if "--export" not in argv: yard()
    wrap_decals(body)
    if MISSES: print("MISSES", MISSES)
    if "--export" in argv:
        export_game(body)
        return
    render_setup()
    if "--save" in argv:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "electro_van_v2.blend"))
    for s in SHOTS:
        if s not in SHOT: continue
        if SHOT[s] is None:   # straight down, the front to the left as in the reference
            camera(s, (0, 2.9, 13.5), (0, 0, 0), 70)
            bpy.data.objects["cam"].rotation_euler = (math.radians(12), 0, math.pi)
        else:
            camera(s, *SHOT[s])
        sc.render.filepath = os.path.join(OUT, "renders", s + ".png")
        bpy.ops.render.render(write_still=True)
        print("SHOT", s)

main()
