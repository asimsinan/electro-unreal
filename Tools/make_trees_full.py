# U53.6: our three trees with the scanned twigs, joined in Blender into one mesh each: the branches of make_trees.py
# (Import/foliage/<tree>_trunk.gltf) and, at each of its twig places (<tree>_twigs.json), a copy of one of the Procedural
# Vegetation Editor's twigs (Import/foliage/pve/*.fbx, export_pve_twigs.py): the broad-leaved ones on the plane tree,
# the needled ones on the pine and the cypress, picked at random, turned and sized as the places say. Their material
# slots keep the plugin's names (MI_LeafTree_01_Foliage, MI_Conifer_Foliage_01 ...) for make_trees_ue.py.
#   -> Import/foliage/<tree>_full.gltf (metres, z up; about 1 to 2 M triangles)
# Run: /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup --python Tools/make_trees_full.py
import json
import os
import random

import bpy
from mathutils import Matrix, Vector

FOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Import", "foliage")
TWIGS = {"tree_plane": [f"Leaf_Twig_0{i}" for i in range(1, 6)], "tree_pine": ["Conifer_Twig_01", "Conifer_Twig_02"],
         "tree_cypress": ["Conifer_Twig_01", "Conifer_Twig_02"]}


def twig_mesh(name):
    """The twig's mesh data in metres, its stem at the origin (the FBX's own frame), cached."""
    me = bpy.data.meshes.get("twig_" + name)
    if me:
        return me
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(FOL, "pve", name + ".fbx"))
    ob = next(o for o in bpy.data.objects if o not in before and o.type == "MESH")
    me = ob.data.copy()
    me.transform(ob.matrix_world)  # the FBX's unit scale and axes into the mesh
    me.name = "twig_" + name
    for i, m in enumerate(me.materials):  # one material per plugin name (each FBX brought its own copies)
        base = m.name.split(".")[0]
        if base not in bpy.data.materials or bpy.data.materials[base] is m:
            m.name = base
        me.materials[i] = bpy.data.materials[base]
    for o in [o for o in bpy.data.objects if o not in before]:
        bpy.data.objects.remove(o)
    return me


for tree, names in TWIGS.items():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(FOL, tree + "_trunk.gltf"))
    trunk = next(o for o in bpy.context.selected_objects if o.type == "MESH")
    meshes = [twig_mesh(n) for n in names]
    h = max(max(abs(v.co.z) for v in m.vertices) for m in meshes)
    rng = random.Random(tree)
    objs = []
    for x, y, z, zx, zy, zz, xx, xy, xz, s in json.load(open(os.path.join(FOL, tree + "_twigs.json"))):
        zb, xb = Vector((zx, -zy, zz)).normalized(), Vector((xx, -xy, xz)).normalized()  # back from Unreal's frame
        yb = zb.cross(xb)
        rot = Matrix((xb, yb, zb)).transposed().to_4x4()
        ob = bpy.data.objects.new("t", rng.choice(meshes))
        ob.matrix_world = Matrix.Translation((x, -y, z)) @ rot @ Matrix.Diagonal((s, s, s, 1))
        bpy.context.scene.collection.objects.link(ob)
        objs.append(ob)
    bpy.ops.object.select_all(action="DESELECT")
    for ob in objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.make_single_user(object=True, obdata=True)
    trunk.select_set(True)
    bpy.context.view_layer.objects.active = trunk
    bpy.ops.object.join()
    trunk.name = tree + "_full"
    trunk.data.name = tree + "_full"
    bpy.ops.object.select_all(action="DESELECT")
    trunk.select_set(True)
    bpy.ops.export_scene.gltf(filepath=os.path.join(FOL, tree + "_full.gltf"), export_format="GLTF_SEPARATE", use_selection=True,
                              export_yup=True, export_texcoords=True, export_normals=True, export_materials="EXPORT", export_image_format="NONE",
                              export_vertex_color="NONE", export_cameras=False, export_lights=False)
    print("FULL", tree, len(objs), "twigs,", len(trunk.data.polygons), "faces, twig height", round(h, 3), "m, materials",
          [m.name for m in trunk.data.materials])
