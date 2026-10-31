# U50.1: the Istanbul level's sky and light (run inside the editor: UnrealEditor ElectroWorld.uproject -run=pythonscript
# -script=Tools/make_level.py). Physical sky (SkyAtmosphere) lit by the sun, a real-time sky light, height fog
# and an unbound post-process volume; Lumen lights everything (Config/DefaultEngine.ini). A flat ground until the
# city (U50.2) replaces it.
import unreal

MAP = "/Game/Maps/Istanbul"
les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
if unreal.EditorAssetLibrary.does_asset_exist(MAP):
    unreal.EditorAssetLibrary.delete_asset(MAP)
les.new_level(MAP)


def spawn(cls, loc=(0, 0, 0), rot=(0, 0, 0), label=None):
    a = eas.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(*rot))
    if label:
        a.set_actor_label(label)
    return a


sun = spawn(unreal.DirectionalLight, (0, 0, 1000), (0, -38, 135), "Sun")  # roll, pitch, yaw: a morning sun from the south-east
lc = sun.get_component_by_class(unreal.DirectionalLightComponent)
lc.set_editor_property("atmosphere_sun_light", True)
lc.set_editor_property("intensity", 75000.0)  # lux: a clear morning sun (physical units; the exposure below matches)
lc.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
spawn(unreal.SkyAtmosphere, label="Sky")
sky = spawn(unreal.SkyLight, (0, 0, 800), label="SkyLight")
sc = sky.get_component_by_class(unreal.SkyLightComponent)
sc.set_editor_property("real_time_capture", True)
sc.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
# the sky's lower half the sea's colour, not black: the waves send some of the sea's reflections downwards (U50.2b)
sc.set_editor_property("lower_hemisphere_is_black", False)
sc.set_editor_property("lower_hemisphere_color", unreal.LinearColor(0.03, 0.08, 0.1, 1))
fog = spawn(unreal.ExponentialHeightFog, label="Fog")
fc = fog.get_component_by_class(unreal.ExponentialHeightFogComponent)
fc.set_editor_property("fog_density", 0.004)
fc.set_editor_property("enable_volumetric_fog", True)
# no volumetric clouds (U50.2b): 10 ms of the GPU's frame on the M4 Pro (60 fps without them, 40 with); a clear sky
ppv = spawn(unreal.PostProcessVolume, label="PostProcess")
ppv.set_editor_property("unbound", True)
pps = ppv.get_editor_property("settings")  # daylight exposure, EV100 13.5-15 (sunny 16 rule): the eye adapts within it
pps.set_editor_property("override_auto_exposure_min_brightness", True)
pps.set_editor_property("auto_exposure_min_brightness", 13.5)
pps.set_editor_property("override_auto_exposure_max_brightness", True)
pps.set_editor_property("auto_exposure_max_brightness", 15.0)
ppv.set_editor_property("settings", pps)
ground = spawn(unreal.StaticMeshActor, (0, 0, 0), label="Ground")
smc = ground.get_component_by_class(unreal.StaticMeshComponent)
smc.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Plane"))
ground.set_actor_scale3d(unreal.Vector(4000, 4000, 1))  # 4 km square
cube = spawn(unreal.StaticMeshActor, (0, 0, 1500), label="TestBlock")
cube.get_component_by_class(unreal.StaticMeshComponent).set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Cube"))
cube.set_actor_scale3d(unreal.Vector(20, 20, 30))
spawn(unreal.PlayerStart, (-6000, -6000, 300), (0, 0, 45), "Start")
les.save_current_level()
unreal.log_warning("make_level: saved " + MAP)
