import unreal
unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level("/Game/Maps/Istanbul")
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
for a in eas.get_all_level_actors():
    lab = a.get_actor_label()
    if "Water" in lab or "Sky" in lab or isinstance(a, unreal.SkyAtmosphere):
        info = [lab, type(a).__name__, str(a.get_actor_location()), str(a.get_actor_scale3d())]
        if isinstance(a, unreal.StaticMeshActor):
            c = a.static_mesh_component
            info += [c.static_mesh.get_name() if c.static_mesh else None, c.get_material(0).get_path_name() if c.get_material(0) else None,
                     c.get_editor_property("affect_distance_field_lighting")]
        unreal.log_warning("WINFO " + " | ".join(str(x) for x in info))
