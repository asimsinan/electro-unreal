# U50.3b: renders a van .blend (van_improve.py's) from five angles into renders/<tag>_<view>.png beside it: Eevee, a sun, a sky
# Run: Blender --background Import/van/truck_<colour>.blend --python Tools/van_render.py -- <tag>
import bpy, sys, math, os
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
tag = args[0] if args else "v"
D = os.path.dirname(bpy.data.filepath)
os.makedirs(os.path.join(D, "renders"), exist_ok=True)
sc = bpy.context.scene
sc.render.engine = "BLENDER_EEVEE" if "BLENDER_EEVEE" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE_NEXT"
sc.render.resolution_x, sc.render.resolution_y = 1280, 720
w = bpy.data.worlds.new("sky") if not sc.world else sc.world
sc.world = w
w.use_nodes = True
bg = w.node_tree.nodes.get("Background")
bg.inputs[0].default_value = (0.55, 0.65, 0.8, 1)
bg.inputs[1].default_value = 0.8
if not bpy.data.objects.get("Sun"):
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sc.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50), 0, math.radians(30))
    sun.data.energy = 4
if not bpy.data.objects.get("Ground"):
    bpy.ops.mesh.primitive_plane_add(size=40)
    g = bpy.context.object
    g.name = "Ground"
    m = bpy.data.materials.new("ground")
    m.use_nodes = True
    m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.25, 0.25, 0.24, 1)
    g.data.materials.append(m)
cam = bpy.data.objects.get("Cam") or bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
if cam.name not in sc.collection.objects:
    sc.collection.objects.link(cam)
sc.camera = cam
cam.data.lens = 40
VIEWS = {"close": (4.6, -3.0, 1.5), "front34": (7.5, -5.0, 2.0), "side": (0.0, -9.5, 1.6), "rear34": (-7.5, -5.0, 2.2), "front": (9.0, 0.0, 1.6)}
for name, (x, y, z) in VIEWS.items():
    cam.location = (x, y, z)
    d = (0 - x, 0 - y, 1.3 - z)
    cam.rotation_euler = (math.atan2(math.hypot(d[0], d[1]), -d[2]), 0, math.atan2(d[1], d[0]) - math.pi / 2)
    sc.render.filepath = os.path.join(D, "renders", f"{tag}_{name}.png")
    bpy.ops.render.render(write_still=True)
print("RENDERED", tag)
