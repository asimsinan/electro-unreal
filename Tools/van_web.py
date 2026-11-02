# U51: the improved vans (van_improve.py's .blend for each colour) for the web's pages (../electro-web/kafe/assets/cesium/
# truck_<colour>.glb, every city's cityplay.js): the same nodes (the body and the four wheels the page turns), the meshes
# Draco-compressed (Cesium decodes them), written to Import/van_web/ for copying over the web's.
# Run: Blender --background --factory-startup --python Tools/van_web.py
import os

import bpy

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "Import", "van_web")
os.makedirs(OUT, exist_ok=True)
for c in ("2c4ee0", "e8590c", "0e9f6e", "c2255c", "7048e8", "f59f00", "index"):
    name = "electro_truck" if c == "index" else f"truck_{c}"  # (index: the main scene's, kafe/assets/electro_truck.glb)
    src = os.path.join(HERE, "Import", "van", f"{name}.blend")
    if not os.path.exists(src):
        print("VAN_WEB missing", c)
        continue
    bpy.ops.wm.open_mainfile(filepath=src)
    # (the main scene's three.js page has no Draco decoder: its van stays uncompressed)
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, f"{name}.glb"), export_format="GLB", export_apply=True,
                              export_draco_mesh_compression_enable=c != "index", export_draco_mesh_compression_level=7)
    print("VAN_WEB", c, os.path.getsize(os.path.join(OUT, f"{name}.glb")) // 1024, "KB")
