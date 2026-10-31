# Small changes to the surface materials without importing again (U50.2): the city's master material is used with Nanite
# (the importer builds the squares as Nanite meshes; without the flag a packaged game would draw them grey).
import unreal

for path in ("/Game/City/M_City2", "/Game/City/M_Water2"):
    m = unreal.load_asset(path)
    if m:
        m.set_editor_property("used_with_nanite", True)
        m.set_editor_property("used_with_instanced_static_meshes", True)
        unreal.MaterialEditingLibrary.recompile_material(m)
        unreal.EditorAssetLibrary.save_loaded_asset(m)
        unreal.log_warning(f"tune: {path} nanite usage on")
