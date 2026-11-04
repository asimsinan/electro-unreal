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
# Step 2-3: layout and blockout. The body is one closed lattice box whose vertices are mapped onto the van's
# surfaces: a height profile along x (roof, windscreen, bonnet), a plan taper at the front, tumblehome above
# the belt line. A subdivision surface rounds it; the lattice spacing near the edges sets the corner radii.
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

XR, XF = -2.70, 2.70                      # rear and front faces
AXF, AXR, WR = 1.70, -1.60, 0.357         # axles and the tyre radius (235/60 R17)
ARCH = 0.425
ZT = pchip([(-2.70, 2.28), (0.90, 2.31), (1.12, 2.29), (1.34, 2.17), (1.74, 1.73), (2.08, 1.28),
            (2.22, 1.18), (2.46, 1.10), (2.70, 1.00)])
def zb(x):
    r = max(0.0, (abs(x) - 2.40) / 0.30)
    return 0.26 + 0.07 * r * r
def hw(x, z):
    w = 1.01
    if x > 2.20: w -= 0.12 * ((x - 2.20) / 0.50) ** 2
    if x < -2.55: w -= 0.015 * ((-2.55 - x) / 0.15) ** 2
    if z > 1.15: w -= 0.085 * ((z - 1.15) / 1.16) ** 1.5
    if z < 0.45: w -= 0.025 * ((0.45 - z) / 0.19)
    return w

def body_mesh():
    def clus(n, a):
        t = np.linspace(0, 1, n + 1); return (1 - a) * t + a * (0.5 - 0.5 * np.cos(np.pi * t))
    NU, NV, NW = 80, 28, 30
    us, vs, ws = clus(NU, 0.55), clus(NV, 0.62), clus(NW, 0.62)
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
        if x > 2.15: x -= 0.10 * v * v * ((x - 2.15) / 0.55) ** 2           # the nose rounds off in plan
        if x > 2.55 and z < 0.62: x += 0.035 * min(1.0, (0.62 - z) / 0.10)  # the bumper stands proud
        if x < -2.60: x += 0.02 * v * v                                     # a slight wrap at the rear
        z += 0.03 * (1 - v * v) * w ** 10                                   # roof and bonnet crown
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
# Step 4 (materials and wear) for the body: one shader, the parts as exact masks in object space.
def body_material():
    mat = bpy.data.materials.new("van_body"); b = NB(mat)
    x, y, z = b.x, b.y, b.z
    ay = b.ab(y)
    side = b.ss(0.55, 0.75, b.ab(b.ny))
    top = b.ss(0.25, 0.40, b.nz)
    front = b.ss(0.55, 0.75, b.nx)
    rear = b.ss(-0.55, -0.75, b.nx)
    roof = b.ss(0.85, 0.95, b.nz)

    # panel seams: segments in the side view (x, z), the rear view (y, z) and on the left flank only
    pxz = b.vec(x, z); pyz = b.vec(y, z)
    SIDE = [((1.00, 0.33), (1.00, 2.22)), ((1.00, 0.33), (1.16, 0.33)), ((1.00, 2.22), (1.27, 2.22)),
            ((2.10, 1.21), (1.29, 2.19)), ((2.12, 0.84), (2.10, 1.21)),
            ((-0.42, 0.33), (0.94, 0.33)), ((-0.42, 2.20), (0.94, 2.20)), ((-0.42, 0.33), (-0.42, 2.20)),
            ((0.94, 0.33), (0.94, 2.20)), ((-2.46, 1.63), (-0.42, 1.63)), ((-2.52, 0.50), (-2.52, 2.14))]
    REAR = [((-0.935, 0.44), (0.935, 0.44)), ((-0.935, 2.19), (0.935, 2.19)), ((-0.935, 0.44), (-0.935, 2.19)),
            ((0.935, 0.44), (0.935, 2.19)), ((0.0, 0.44), (0.0, 2.19))]
    LEFT = [((2.27, 0.84), (2.47, 0.84)), ((2.27, 0.99), (2.47, 0.99)), ((2.27, 0.84), (2.27, 0.99)),
            ((2.47, 0.84), (2.47, 0.99))]
    def dmin(p, segs):
        d = None
        for a, c in segs:
            e = b.seg(p, a, c); d = e if d is None else b.mn(d, e)
        return d
    seam_side = b.mul(side, b.ss(0.0028, 0.0012, dmin(pxz, SIDE)))
    seam_left = b.mul(b.mul(side, b.ss(-0.1, 0.1, y)), b.ss(0.0026, 0.0010, dmin(pxz, LEFT)))
    seam_rear = b.mul(rear, b.ss(0.0028, 0.0012, dmin(pyz, REAR)))
    seam = b.mx(b.mx(seam_side, seam_left), seam_rear)

    # glass: the windscreen (on the raked face), the cab door windows (on the flanks); each with a black frit band
    d_ws = b.rbox(x, y, 1.64, 0.0, 0.43, 0.83, 0.10)
    ws_zone = b.mul(top, b.ss(0.97, 0.90, b.nz))       # not the roof itself
    d_win = b.mx(b.mx(b.sub(1.07, x), b.sub(1.28, z)), b.mx(b.sub(z, 2.15),
                 b.mul(b.add(b.sub(x, 1.95), b.mul(0.893, b.sub(z, 1.30))), 0.746)))
    glass_ws = b.mul(ws_zone, b.inside(b.add(d_ws, 0.045)))
    frit_ws = b.mul(ws_zone, b.inside(d_ws))
    glass_sd = b.mul(side, b.inside(b.add(d_win, 0.022)))
    frit_sd = b.mul(side, b.inside(d_win))
    glass = b.mx(glass_ws, glass_sd)
    frit = b.mx(frit_ws, frit_sd)

    # the dot-matrix front panel, the black rear door glass, the solar roof, the lower cladding
    d_gr = b.rbox(y, z, 0.0, 0.725, 0.80, 0.175, 0.07)
    grille = b.mul(front, b.inside(d_gr))
    d_rg = b.rbox(ay, z, 0.475, 1.52, 0.395, 0.60, 0.05)
    rear_glass = b.mul(rear, b.inside(d_rg))
    d_sol = b.rbox(x, y, -0.72, 0.0, 1.70, 0.78, 0.04)
    solar = b.mul(roof, b.inside(d_sol))
    clad_top = b.add(0.50, b.mul(0.06, b.ss(2.30, 2.62, b.ab(x))))
    clad = b.ss(0.004, -0.004, b.sub(z, clad_top))

    # wear: a road film that thickens towards the sills and behind the wheels; never strong on a fleet van
    n1 = b.noise(3.0, 6.0, 0.6); n2 = b.noise(40.0, 3.0, 0.5)
    spray = b.mx(b.ss(0.95, 0.40, b.vm("LENGTH", b.vm("SUBTRACT", b.vec(x, z), (AXR - 0.35, 0.30, 0)), out=1)),
                 b.ss(0.85, 0.40, b.vm("LENGTH", b.vm("SUBTRACT", b.vec(x, z), (AXF - 0.40, 0.30, 0)), out=1)))
    dirt = b.mul(b.mx(b.ss(0.95, 0.30, z), b.mul(spray, 0.8)), b.add(0.15, b.mul(0.55, b.ss(0.35, 0.75, n1))))
    dirt = b.mul(dirt, b.add(0.75, b.mul(0.5, n2)))
    dirt = b.mul(dirt, 0.55)

    paint_col = b.mixc(dirt, (0.66, 0.67, 0.68), (0.32, 0.29, 0.25))
    paint_col = b.mixc(seam, paint_col, (0.03, 0.03, 0.03))
    seam_n = b.bump(b.mul(seam, -1.0), 1.0, 0.004)
    paint = b.bsdf(paint_col, 1.0, b.mixf(dirt, 0.24, 0.6), coat=b.mixf(dirt, 1.0, 0.3), coat_rough=0.03,
                   film=230.0, film_ior=1.30, normal=seam_n)
    clad_n = b.bump(b.noise(900.0, 2.0, 0.5), 0.15, 0.001, normal=seam_n)
    cladding = b.bsdf(b.mixc(dirt, (0.045, 0.047, 0.05), (0.13, 0.12, 0.10)), 0.0,
                      b.mixf(dirt, 0.58, 0.75), normal=clad_n)
    # glass: thin, so a fresnel mix of a tinted see-through and a sharp reflection; light water spots
    spots = b.ss(0.10, 0.03, b.voronoi(55.0))
    fr = b.N.new("ShaderNodeFresnel"); fr.inputs["IOR"].default_value = 1.52
    tr = b.N.new("ShaderNodeBsdfTransparent"); tr.inputs[0].default_value = (0.42, 0.46, 0.46, 1)
    gl = b.N.new("ShaderNodeBsdfGlossy"); b._in(gl.inputs["Roughness"], b.mixf(b.mul(spots, 0.3), 0.01, 0.12))
    glass_sh = b.mixs(b.add(fr.outputs[0], 0.04), tr.outputs[0], gl.outputs[0])
    black_gl = b.bsdf((0.004, 0.004, 0.005), 0.0, 0.04, coat=1.0, coat_rough=0.02)
    # dots: a grid of round LEDs on the front panel, bigger towards the edges (like the reference)
    sp = 0.013
    gy = b.sub(b.m("FRACT", b.m("DIVIDE", y, sp)), 0.5); gz = b.sub(b.m("FRACT", b.m("DIVIDE", z, sp)), 0.5)
    rr = b.m("SQRT", b.add(b.mul(gy, gy), b.mul(gz, gz)))
    edge = b.ss(-0.12, -0.0, d_gr)
    dot_r = b.add(0.05, b.mul(0.30, b.mx(b.mul(edge, edge), b.mul(b.ss(0.30, 0.80, ay), b.ss(0.30, 0.80, ay)))))
    dots = b.mul(grille, b.ss(0.03, -0.03, b.sub(rr, dot_r)))
    dot_sh = b.bsdf((0.75, 0.78, 0.80), 1.0, 0.2, emit=(0.85, 0.92, 1.0), emit_str=b.mul(dots, 0.6))
    # the rear glass: black with a faint dot field
    rdots = b.mul(rear_glass, b.ss(0.03, -0.03, b.sub(rr, b.add(0.10, b.mul(0.18, b.ss(-0.3, 0.0, d_rg))))))
    # solar cells: dark blue under a coat, silver lines between cells, fine busbars
    cs = 0.156
    cx = b.ab(b.sub(b.m("FRACT", b.m("DIVIDE", x, cs)), 0.5)); cy = b.ab(b.sub(b.m("FRACT", b.m("DIVIDE", y, cs)), 0.5))
    cell_gap = b.mx(b.ss(0.47, 0.49, cx), b.ss(0.47, 0.49, cy))
    bus = b.ss(0.012, 0.0, b.ab(b.sub(b.m("FRACT", b.m("DIVIDE", x, cs / 3)), 0.5)))
    sol_col = b.mixc(b.mx(cell_gap, b.mul(bus, 0.5)), (0.012, 0.018, 0.045), (0.55, 0.57, 0.60))
    solar_sh = b.bsdf(sol_col, 0.2, 0.25, coat=1.0, coat_rough=0.01)

    sh = b.mixs(clad, paint, cladding)
    sh = b.mixs(frit, sh, black_gl)
    sh = b.mixs(glass, sh, glass_sh)
    sh = b.mixs(grille, sh, black_gl)
    sh = b.mixs(dots, sh, dot_sh)
    sh = b.mixs(rear_glass, sh, black_gl)
    sh = b.mixs(b.mul(rdots, 0.8), sh, b.bsdf((0.25, 0.27, 0.30), 1.0, 0.3))
    sh = b.mixs(solar, sh, solar_sh)
    # seen from inside through the glass, the shell is a dark grey trim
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
    ring = b.ss(0.185, 0.19, r)
    dust = b.mul(b.ss(0.12, 0.21, r), b.add(0.2, b.mul(0.6, b.noise(25.0))))
    col = b.mixc(ring, (0.02, 0.021, 0.023), (0.62, 0.63, 0.65))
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
        prof.append((WR, a))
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
            # five openings, swept by the radius (a turbine look)
            ph = (a - 1.6 * (rr - 0.09)) % (2 * math.pi / 5) / (2 * math.pi / 5)
            if 0.085 < rr < 0.180 and 0.18 < ph < 0.70:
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
        root.location = (ax, side * 0.885, WR)
        root.rotation_euler = (0, 0, 0 if side > 0 else math.pi)
        for p in tpl:
            o = p.copy(); o.parent = root; link(o)
            if p.name == "caliper":   # the caliper stays at the rear of the disc on both sides
                o.location = (-0.10 * side, 0.04, 0.10)
    for p in tpl:
        bpy.data.objects.remove(p)

def arch_flares():
    mat = bpy.data.materials.new("flare"); b = NB(mat)
    b.output(b.bsdf((0.035, 0.036, 0.04), 0.0, 0.62, normal=b.bump(b.noise(700.0), 0.12, 0.001)))
    for ax in (AXF, AXR):
        for side in (1, -1):
            bm = bmesh.new()
            rings = []
            A = np.linspace(math.radians(-8), math.radians(188), 70)
            prof = [(ARCH - 0.005, -0.03), (ARCH + 0.008, 0.002), (ARCH + 0.045, 0.012), (ARCH + 0.075, 0.004),
                    (ARCH + 0.085, -0.03)]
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
    white = emissive("led_white", (0.92, 0.96, 1.0), 18.0)
    amber = emissive("led_amber", (1.0, 0.45, 0.05), 0.0)
    red = emissive("led_red", (1.0, 0.03, 0.02), 9.0)
    # the front light bar under the bonnet edge and the vertical corner lamps
    bar = []
    for yy in np.linspace(-0.86, 0.86, 41):
        hit, n = surf((4, yy, 0.955), (-1, 0, 0)); bar.append(tuple(hit + n * 0.006))
    tube("front_lightbar", bar, 0.008, white)
    for side in (1, -1):
        col = []
        for zz in np.linspace(0.50, 0.86, 12):
            hit, n = surf((4, side * 0.83, zz), (-1, 0, 0)); col.append(tuple(hit + n * 0.007))
        tube("front_corner_lamp", col, 0.011, white)
        # the rear frame: vertical bars on the corners and a bar along the top, around the doors
        rc = []
        for zz in np.linspace(0.58, 2.15, 30):
            hit, n = surf((-4, side * 0.965, zz), (1, 0, 0)); rc.append(tuple(hit + n * 0.007))
        tube("rear_light", rc, 0.013, red)
    top = []
    for yy in np.linspace(-0.95, 0.95, 40):
        hit, n = surf((-4, yy, 2.215), (1, 0, 0)); top.append(tuple(hit + n * 0.007))
    tube("rear_light_top", top, 0.009, red)
    # side markers (amber, off) at the front corners
    for side in (1, -1):
        hit, n = surf((2.55, side * 3, 0.70), (0, -side, 0))
        tube("side_marker", [tuple(hit + n * 0.004 + Vector((-0.04, 0, 0))), tuple(hit + n * 0.004 + Vector((0.04, 0, 0)))],
             0.008, amber)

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
        base, n = surf((1.98, side * 3, 1.33), (0, -side, 0))
        rounded_box("mirror_base", (0.10, 0.05, 0.07), base + n * 0.02, mat=satin_black)
        tip = Vector((base.x + 0.03, side * 1.215, 1.42))
        tube("mirror_arm", [tuple(base + n * 0.03), tuple(tip)], 0.012, satin_black)
        tube("mirror_arm2", [tuple(base + n * 0.03 + Vector((0, 0, -0.03))), tuple(tip + Vector((0, 0, -0.10)))],
             0.010, satin_black)
        hz = rounded_box("mirror_housing", (0.075, 0.20, 0.31), (tip.x, side * 1.27, 1.43), mat=gloss_black,
                         levels=1, bevel=0.025)
        rounded_box("mirror_glass", (0.004, 0.172, 0.28), (tip.x - 0.039, side * 1.27, 1.43), mat=mirror_mat,
                    levels=1, bevel=0.012)
        # flush handles: front door and the sliding door
        for (hx, hz_) in ((1.12, 1.10), (0.85, 1.08)):
            h, hn = surf((hx, side * 3, hz_), (0, -side, 0))
            rounded_box("door_handle", (0.17, 0.012, 0.035), h + hn * 0.004, mat=gloss_black)
    # wipers parked along the base of the windscreen
    for yy, ln in ((0.30, 0.62), (-0.36, 0.55)):
        h, n = surf((2.06, yy, 4), (0, 0, -1))
        tube("wiper", [tuple(h + n * 0.01 + Vector((0, -ln / 2, 0))), tuple(h + n * 0.01 + Vector((0, ln / 2, 0.0)))],
             0.006, satin_black)
    # the roof sensor pod above the windscreen (camera and lidar), black with a glass front
    h, n = surf((1.05, 0, 4), (0, 0, -1))
    lens = simple_mat("lens", (0.02, 0.03, 0.05), 0.0, 0.02, coat=1.0)
    rounded_box("roof_sensor", (0.34, 0.40, 0.055), h + Vector((0, 0, 0.022)), mat=gloss_black, levels=1, bevel=0.02)
    rounded_box("roof_camera", (0.012, 0.26, 0.032), h + Vector((0.166, 0, 0.028)), mat=lens, levels=1, bevel=0.006)
    lid = lathe("roof_lidar", [(0.0, 0.0), (0.062, 0.0), (0.066, 0.004), (0.066, 0.080), (0.060, 0.086), (0.0, 0.086)], 64)
    link(lid); lid.rotation_euler = (math.pi / 2, 0, 0); lid.location = h + Vector((-0.02, 0, 0.045))
    lid.data.materials.append(gloss_black)
    band = lathe("roof_lidar_window", [(0.0675, 0.030), (0.0675, 0.062)], 64)
    link(band); band.rotation_euler = (math.pi / 2, 0, 0); band.location = lid.location; band.data.materials.append(lens)
    # charging socket lid outline sits in the body shader (left front); a small bolt marks it below
    # roof rails along the solar roof
    for side in (1, -1):
        h, n = surf((-0.7, side * 0.86, 4), (0, 0, -1))
        rounded_box("roof_rail", (3.40, 0.025, 0.018), (-0.72, side * 0.86, h.z + 0.008), mat=satin_black, levels=1)

def interior():
    trim = simple_mat("trim", (0.03, 0.03, 0.032), 0.0, 0.6)
    seat = bpy.data.materials.new("seat"); b = NB(seat)
    b.output(b.bsdf((0.05, 0.05, 0.055), 0.0, 0.8, normal=b.bump(b.noise(400.0), 0.2, 0.001)))
    rounded_box("dash", (0.42, 1.85, 0.30), (1.90, 0, 1.08), mat=trim, bevel=0.04)
    rounded_box("dash_screen", (0.02, 0.36, 0.14), (1.72, 0.18, 1.30), rot=(0, math.radians(-20), 0),
                mat=emissive("screen", (0.15, 0.55, 0.45), 1.5), levels=1)
    wh = lathe("steering", [(0.17, -0.016), (0.19, -0.016), (0.19, 0.016), (0.17, 0.016)], 64)
    link(wh); wh.location = (1.62, 0.48, 1.30); wh.rotation_euler = (0, math.radians(-62), math.radians(90))
    wh.data.materials.append(trim)
    for yy in (0.48, -0.48):
        rounded_box("seat_base", (0.50, 0.52, 0.16), (1.20, yy, 0.82), mat=seat, bevel=0.03)
        rounded_box("seat_back", (0.14, 0.50, 0.70), (0.92, yy, 1.22), rot=(0, math.radians(-12), 0), mat=seat,
                    bevel=0.04)
        rounded_box("headrest", (0.10, 0.26, 0.17), (0.86, yy, 1.66), mat=seat, bevel=0.03)
    rounded_box("bulkhead", (0.03, 1.98, 2.06), (0.70, 0, 1.30), mat=simple_mat("bulkhead", (0.25, 0.26, 0.27), 0.6, 0.5),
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

def livery():
    navy = simple_mat("vinyl_navy", NAVY, 0.0, 0.35, coat=0.6)
    green = simple_mat("vinyl_green", GREEN, 0.0, 0.35, coat=0.6)
    white = simple_mat("vinyl_white", (0.85, 0.87, 0.88), 0.0, 0.35, coat=0.6)
    green_glow = emissive("glow_green", (0.10, 1.0, 0.45), 4.0)
    for side in (1, -1):
        # the name on the cargo side, the badge before it; a small line under it
        rot = (math.pi / 2, 0, math.pi) if side > 0 else (math.pi / 2, 0, 0)
        xs = -1.05
        h, n = surf((xs, side * 3, 1.86), (0, -side, 0))
        t = text_mesh("livery_name", "ELECTRO", "Arial Bold Italic.ttf", 0.25, navy, align="CENTER")
        place_on(t, h, n, rot)
        h, n = surf((xs + side * 0.0 + (0.86 if side > 0 else -0.86), side * 3, 1.95), (0, -side, 0))
        bg = badge("livery_badge", 0.12, green, white); place_on(bg, h, n, rot)
        h, n = surf((xs, side * 3, 1.72), (0, -side, 0))
        t = text_mesh("livery_line", "%100 elektrikli teslimat", "Arial.ttf", 0.075, navy, align="CENTER")
        place_on(t, h, n, rot)
        h, n = surf((1.55, side * 3, 0.98), (0, -side, 0))
        t = text_mesh("livery_door", "ELECTRO", "Arial Bold Italic.ttf", 0.075, navy, align="CENTER")
        place_on(t, h, n, rot)
    # charging socket mark on the left lid
    h, n = surf((2.37, 3, 0.915), (0, -1, 0))
    bg = badge("charge_badge", 0.035, green, white); place_on(bg, h, n, (math.pi / 2, 0, math.pi))
    # front: the badge in the dot panel; rear: the glowing word on the black glass and the name above the bumper
    h, n = surf((4, 0, 0.73), (-1, 0, 0))
    bg = badge("front_badge", 0.075, green, white); place_on(bg, h, n, (math.pi / 2, 0, math.pi / 2))
    h, n = surf((-4, -0.475, 1.12), (1, 0, 0))
    t = text_mesh("rear_word", "ELEKTRİKLİ", "Arial Bold.ttf", 0.085, green_glow, align="CENTER")
    place_on(t, h, n, (math.pi / 2, 0, -math.pi / 2))
    h, n = surf((-4, 0.475, 1.12), (1, 0, 0))
    t = text_mesh("rear_name", "ELECTRO", "Arial Bold Italic.ttf", 0.085, green_glow, align="CENTER")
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
    h, n = surf((4, 0, 0.36), (-1, 0, 0)); plate("plate_front", h, n, (math.pi / 2, 0, math.pi / 2))
    h, n = surf((-4, 0, 0.33), (1, 0, 0)); plate("plate_rear", h, n, (math.pi / 2, 0, -math.pi / 2))

# ---------------------------------------------------------------------------------------------------------------
# The yard: worn concrete with painted bays, warehouses with roller doors, a charger, a physical sky and sun.
def ground():
    me = bpy.data.meshes.new("ground")
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=60); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new("ground", me); link(o, "yard")
    mat = bpy.data.materials.new("concrete"); b = NB(mat)
    x, y = b.x, b.y
    big = b.noise(0.35, 6.0, 0.6); mid = b.noise(4.0, 8.0, 0.6); fine = b.noise(180.0, 2.0, 0.5)
    base = b.mixc(b.ss(0.3, 0.75, big), (0.40, 0.39, 0.37), (0.50, 0.49, 0.46))
    base = b.mixc(b.mul(b.ss(0.45, 0.7, mid), 0.35), base, (0.30, 0.29, 0.27))
    # slab joints every 6 m, oil drips under the parked vans, tyre marks along x
    jx = b.ab(b.sub(b.m("FRACT", b.m("DIVIDE", x, 6.0)), 0.5)); jy = b.ab(b.sub(b.m("FRACT", b.m("DIVIDE", y, 6.0)), 0.5))
    joint = b.mx(b.ss(0.4985, 0.4995, jx), b.ss(0.4985, 0.4995, jy))
    stain = b.mul(b.ss(0.62, 0.70, b.noise(1.6, 3.0, 0.5)), b.ss(1.6, 0.5, b.ab(y)))
    marks = b.mul(b.ss(0.55, 0.75, b.noise(1.0, 2.0, 0.5, vec=b.vec(b.mul(x, 0.08), b.mul(y, 3.0)))), 0.5)
    patch = b.mul(b.ss(0.55, 0.68, b.noise(0.6, 4.0, 0.6)), 0.45)
    arcs = b.mul(b.ss(0.92, 0.99, b.m("SINE", b.mul(b.vm("LENGTH", b.vec(b.sub(x, 9.0), b.sub(y, -9.0)), out=1), 9.0))),
                 b.mul(b.ss(0.5, 0.7, b.noise(2.0, 2.0, 0.5)), 0.5))
    base = b.mixc(patch, base, (0.27, 0.265, 0.25))
    base = b.mixc(b.mx(b.mx(b.mul(stain, 0.6), b.mul(marks, 0.4)), arcs), base, (0.16, 0.155, 0.15))
    base = b.mixc(joint, base, (0.10, 0.10, 0.10))
    # painted bay lines (white) and a yellow walkway edge, worn by the tyres
    lines = b.mx(b.band(b.ab(b.sub(y, 0.0)), 1.55, 1.65, 0.004), b.band(x, -4.3, -4.2, 0.004))
    lines = b.mul(lines, b.ss(-6.0, -5.5, y))
    yellow = b.band(y, 5.0, 5.15, 0.004)
    wear = b.ss(0.35, 0.65, b.noise(9.0, 6.0, 0.7))
    base = b.mixc(b.mul(lines, wear), base, (0.78, 0.78, 0.74))
    base = b.mixc(b.mul(yellow, wear), base, (0.80, 0.60, 0.05))
    rough = b.mixf(b.mul(stain, 0.6), b.add(0.72, b.mul(0.15, fine)), 0.35)
    nrm = b.bump(b.add(b.mul(fine, 0.6), b.mul(joint, -1.0)), 0.35, 0.003)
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

SUN_EL, SUN_AZ = 32.0, -40.0   # the sun towards the front right of the van (+x, -y), mid-morning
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
    warehouse("warehouse_west", (-26.0, -2.0, 0), 30, 16, 9, math.pi / 2, doors=4)
    warehouse("warehouse_south", (0.0, -26.0, 0), 44, 14, 8, math.pi)
    charger((-3.7, 2.95, 0), 0.0)
    sky()

# ---------------------------------------------------------------------------------------------------------------
def camera(name, loc, target, lens):
    cam = bpy.data.objects.get("cam") or bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    if cam.name not in sc.collection.objects: sc.collection.objects.link(cam)
    sc.camera = cam; cam.data.lens = lens; cam.data.sensor_width = 36
    cam.location = loc; cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.use_dof = False

SHOT = {
    "front34": ((6.4, -4.4, 1.25), (0.1, 0.2, 1.05), 38),
    "front34l": ((6.4, 4.4, 1.25), (0.1, -0.2, 1.05), 38),
    "side": ((0.2, 9.5, 1.20), (0.2, 0, 1.05), 40),
    "front": ((8.5, 0.0, 1.20), (0, 0, 1.10), 45),
    "rear34": ((-6.4, -4.6, 1.55), (0, 0.1, 1.15), 38),
    "top": ((4.5, -6.5, 8.5), (0, 0, 0.9), 35),
    "detail": ((3.6, -2.2, 0.95), (2.3, -0.7, 0.85), 45),
    "cab": ((3.9, -2.4, 1.85), (1.8, 0.0, 1.45), 35),
    "wheel": ((2.6, -2.2, 0.45), (1.70, -0.95, 0.36), 50),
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
    try: sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception: pass
    sc.view_settings.exposure = -0.7

def main():
    global BVH
    body = build_body()
    bpy.context.view_layer.update()
    BVH = bvh_of(body)
    place_wheels(); arch_flares(); lights(); details(); interior(); livery(); plates(); yard()
    wrap_decals(body)
    if MISSES: print("MISSES", MISSES)
    render_setup()
    if "--save" in argv:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "electro_van_v2.blend"))
    for s in SHOTS:
        if s not in SHOT: continue
        camera(s, *SHOT[s])
        sc.render.filepath = os.path.join(OUT, "renders", s + ".png")
        bpy.ops.render.render(write_still=True)
        print("SHOT", s)

main()
