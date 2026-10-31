# U50.2b: the pedestrians (Quaternius, Ultimate Modular Men and Women, CC0; ../electro-web/3dmodels) made one skinned
# mesh each: the model comes in four parts (body, legs, feet, head) on one skeleton, which Unreal imports as four
# skeletal meshes; joined here into one, with only the walk kept, written to Import/people/<M|F>_<name>.glb.
# Run: /Applications/Blender.app/Contents/MacOS/Blender -b --python Tools/prep_people.py
import os

import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(os.path.dirname(HERE), "electro-web", "3dmodels")
OUT = os.path.join(HERE, "Import", "people")
WHO = [("glTF", "Casual_2"), ("glTF", "Casual_Hoodie"), ("glTF", "Suit"), ("glTF", "Adventurer"), ("glTF", "Punk"), ("glTF-2", "Casual"),
       ("glTF-2", "Formal"), ("glTF-2", "Suit"), ("glTF-2", "Adventurer"), ("glTF-2", "Punk")]  # everyday clothes, no hard hats
os.makedirs(OUT, exist_ok=True)
for folder, name in WHO:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(SRC, folder, name + ".gltf"))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.join()
    body = bpy.context.view_layer.objects.active
    body.name = body.data.name = name
    for act in list(bpy.data.actions):  # the walk only
        if not act.name.lower().endswith("walk"):
            bpy.data.actions.remove(act)
    walk = next(iter(bpy.data.actions))
    arm.animation_data_create()
    arm.animation_data.action = walk
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    arm.select_set(True)
    dst = os.path.join(OUT, f"{'M' if folder == 'glTF' else 'F'}_{name}.glb")
    bpy.ops.export_scene.gltf(filepath=dst, export_format="GLB", use_selection=True, export_animations=True, export_animation_mode="ACTIONS",
                              export_skins=True, export_cameras=False, export_lights=False)
    print("PEOPLE", os.path.basename(dst), len(body.data.polygons), "faces, action", walk.name)

# the player's own body for walking in the third person (GTA-like): the hoodie man, joined, with his idle, walk and
# run -> Import/player/Player.glb
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(SRC, "glTF", "Casual_Hoodie.gltf"))
meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
arm = next(o for o in bpy.context.scene.objects if o.type == "ARMATURE")
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.join()
body = bpy.context.view_layer.objects.active
body.name = body.data.name = "Player"
for act in list(bpy.data.actions):
    if act.name not in ("Idle", "Walk", "Run"):
        bpy.data.actions.remove(act)
arm.animation_data_create()
arm.animation_data.action = bpy.data.actions["Idle"]
bpy.ops.object.select_all(action="DESELECT")
body.select_set(True)
arm.select_set(True)
os.makedirs(os.path.join(HERE, "Import", "player"), exist_ok=True)
bpy.ops.export_scene.gltf(filepath=os.path.join(HERE, "Import", "player", "Player.glb"), export_format="GLB", use_selection=True, export_animations=True,
                          export_animation_mode="ACTIONS", export_skins=True, export_cameras=False, export_lights=False)
print("PLAYER", len(body.data.polygons), "faces,", sorted(a.name for a in bpy.data.actions))
