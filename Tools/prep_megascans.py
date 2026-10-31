# U50.2b: the Quixel Megascans items from the user's Fab library (downloaded by the Epic Games Launcher to its vault
# cache, FabLibrary/<Name>-<id>/), made ready for import_megascans.py, glTF in metres under Import/megascans:
#   bench, bin, planter   the scanned wooden bench (1.81 m, backless), trash can (0.6 m) and decorative metal planter
#                         (0.6 m): joined, their long side along y and their foot at the origin like Import/street's bench
#                         and bin (which they replace), the 4K maps at 2K
#   manhole_1..3          the three scanned manhole covers (their opacity cutting the round cover out): a flat square
#                         on the ground 0.8 m across (one scan is 2 m), colour, normal, roughness
#   graffiti_1..5         the five graffiti scans (4 x 2, 2 x 1, 1 x 1, 1 x 0.5 m) as their real size on a wall: a square
#                         standing in the yz plane 2 cm in front of it (+x, the side the wall's air conditioners face),
#                         colour with the opacity as alpha
#   bollards              four scanned metal bollards (1 m) in a row 4.5 m long along y, as Import/street's (replaced)
# The two small concrete planters (15 and 17 cm) are table planters, not used; the street curbs scan is one 1 m piece
# (the city draws its own kerbs). Megascans: free with Fab (Fab EULA).
# Run: /Applications/Blender.app/Contents/MacOS/Blender -b --python Tools/prep_megascans.py
import glob
import json
import math
import os

import bpy
import mathutils
import numpy as np

FAB = "/Users/Shared/UnrealEngine/Launcher/VaultCache/FabLibrary"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "megascans")
TMP = os.path.join(HERE, "Intermediate", "megascans")  # the made maps before the exporter copies them
SIZE = 2048
os.makedirs(OUT, exist_ok=True)
os.makedirs(TMP, exist_ok=True)


def one(pattern):
    hits = sorted(glob.glob(os.path.join(FAB, pattern), recursive=True))
    return hits[0] if hits else None


def export(name, fmt="JPEG"):
    for img in bpy.data.images:
        if img.size[0] > SIZE:
            img.scale(SIZE, max(1, int(img.size[1] * SIZE / img.size[0])))
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, name + ".gltf"), export_format="GLTF_SEPARATE", use_selection=True,
                              export_yup=True, export_image_format=fmt, export_jpeg_quality=88,
                              export_cameras=False, export_lights=False, export_animations=False)
    print("MEGASCANS", name, sum(len(o.data.polygons) for o in bpy.data.objects if o.type == "MESH"), "faces")


def prop(folder, name, turn, export_it=True):
    """Import the scan, join it, turn it (degrees about z) so its long side runs along y, its foot to the origin."""
    src = one(f"{folder}-*/gltf/high/*/*.gltf")
    if not src:
        print("MEGASCANS missing", folder)
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src)
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.parent = None
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    ob.data.transform(mathutils.Matrix.Rotation(math.radians(turn), 4, "Z"))
    pts = [mathutils.Vector(v.co) for v in ob.data.vertices]
    mn = [min(p[i] for p in pts) for i in range(3)]
    mx = [max(p[i] for p in pts) for i in range(3)]
    ob.data.transform(mathutils.Matrix.Translation((-(mn[0] + mx[0]) / 2, -(mn[1] + mx[1]) / 2, -mn[2])))
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            bpy.data.objects.remove(o)
    print("MEGASCANS", name, "size", [round(mx[i] - mn[i], 3) for i in range(3)])
    if export_it:
        export(name)


def pixels(path, size):
    img = bpy.data.images.load(path)
    if img.size[0] != size[0] or img.size[1] != size[1]:
        img.scale(*size)
    a = np.empty(size[0] * size[1] * 4, dtype=np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    return a.reshape(size[1], size[0], 4)


def image(name, rgba, colour=True):
    img = bpy.data.images.new(name, rgba.shape[1], rgba.shape[0], alpha=True)
    img.colorspace_settings.name = "sRGB" if colour else "Non-Color"
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = os.path.join(TMP, name + ".png")
    img.file_format = "PNG"
    img.save()
    return img


def sheet(name, folder, w, h, standing):
    """A w x h m square with the scan's colour and its opacity as alpha (masked), the normal and roughness when there."""
    root = one(f"{folder}/texture-set/high/*")
    if not root:
        print("MEGASCANS missing", folder)
        return
    m = lambda kind: one(f"{folder}/texture-set/high/*/*_{kind}.jpg")  # noqa: E731
    probe = bpy.data.images.load(m("BaseColor"))
    aspect = probe.size[1] / probe.size[0]
    bpy.data.images.remove(probe)
    size = (min(SIZE, 2048), max(1, int(min(SIZE, 2048) * aspect)))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    col = pixels(m("BaseColor"), size)
    col[..., 3] = pixels(m("Opacity"), size)[..., 0]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.blend_method = "CLIP"
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image(name + "_C", col)
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    if m("Normal"):
        nm = nt.nodes.new("ShaderNodeTexImage")
        nm.image = image(name + "_N", pixels(m("Normal"), size), False)
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(nm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    if m("Roughness"):  # the glTF exporter takes roughness from the green channel of a metallic-roughness image
        r = pixels(m("Roughness"), size)
        mr = np.stack([np.ones_like(r[..., 0]), r[..., 0], np.zeros_like(r[..., 0]), np.ones_like(r[..., 0])], -1)
        rt = nt.nodes.new("ShaderNodeTexImage")
        rt.image = image(name + "_R", mr, False)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(rt.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        bsdf.inputs["Metallic"].default_value = 0.0
    else:
        bsdf.inputs["Roughness"].default_value = .8
    if standing:  # in the yz plane, 2 cm out along +x, the foot at z 0
        verts = [(.02, -w / 2, 0), (.02, w / 2, 0), (.02, w / 2, h), (.02, -w / 2, h)]
    else:  # on the ground, 1.5 cm up
        verts = [(-w / 2, -h / 2, .015), (w / 2, -h / 2, .015), (w / 2, h / 2, .015), (-w / 2, h / 2, .015)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new()
    for li, (u, v) in zip(range(4), ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = (u, v)
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    export(name, "AUTO")  # PNG: the colour keeps its alpha
    path = os.path.join(OUT, name + ".gltf")
    g = json.load(open(path))
    for mt in g["materials"]:  # cut out at half opacity, not blended
        mt["alphaMode"], mt["alphaCutoff"] = "MASK", .5
    json.dump(g, open(path, "w"), indent=1)


def bollards():
    """Four scanned bollards in a row along y, 1.5 m apart (as Import/street's bollards, which they replace)."""
    prop("Metal_Bollard", "bollards", 0, export_it=False)
    ob = next(o for o in bpy.data.objects if o.type == "MESH")
    for dy in (-2.25, -.75, .75):
        c = ob.copy()
        c.data = ob.data
        c.location.y = dy
        bpy.context.scene.collection.objects.link(c)
    ob.location.y = 2.25
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.make_single_user(object=True, obdata=True)
    bpy.ops.object.join()
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    export("bollards")


prop("Wooden_Bench", "bench", 90)
prop("Trash_Can", "bin", 0)
prop("Decorative_Metal_Planter", "planter", 0)
bollards()
covers = sorted(os.path.basename(p) for p in glob.glob(os.path.join(FAB, "Metal_Manhole_Cover-*")))
for i, folder in enumerate(covers):  # the cover fills its scan: 0.8 m across, as Istanbul's (one scan is 2 m)
    sheet(f"manhole_{i + 1}", folder, .8, .8, False)
walls = sorted(os.path.basename(p) for p in glob.glob(os.path.join(FAB, "Graffiti*")))
for i, folder in enumerate(walls):
    meta = json.load(open(one(f"{folder}/texture-set/high/*/*.json")))
    area = next((x["value"] for x in meta.get("meta", []) if x.get("key") == "scanArea"), "1x1 m").replace(" m", "").split("x")
    sheet(f"graffiti_{i + 1}", folder, float(area[0]), float(area[1]), True)
