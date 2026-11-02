# U51: the world's markers (make_pin.py: Import/pin/pin.glb, ring.glb; make_arrow.py: arrow.glb; make_ui_images.py's
# face_*.png) into /Game/UI/Pins
# in their materials: the face (its picture a parameter, "Face", lit), the rim white, the body in the kind's colour
# ("Color", lit), both brighter by day for the day's exposure; the ring see-through, added to what is behind it, in
# "Color", fading out upwards, both sides; the driving guide's arrow lit in "Color" (unlit, see-through), "Glow" its
# pulse and "Fade" how much shows. AElectroFleet puts a pin over each place, the ring at the driven van's next stop and
# the arrows on the road ahead of it.
# Run: UnrealEditor ElectroWorld.uproject -run=pythonscript -script=Tools/import_pins.py
import os

import unreal

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = "/Game/UI/Pins"
at = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
P = unreal.MaterialProperty
MPC = unreal.load_asset("/Game/MPC_World")


def imp(path, name=None):
    t = unreal.AssetImportTask()
    t.filename, t.destination_path, t.automated, t.save, t.replace_existing = path, GAME, True, True, True
    if name:
        t.destination_name = name
    at.import_asset_tasks([t])


for f in ("pin.glb", "ring.glb", "arrow.glb"):
    imp(os.path.join(HERE, "Import", "pin", f))
for f in sorted(os.listdir(os.path.join(HERE, "Import", "ui"))):
    if f.startswith("face_"):
        imp(os.path.join(HERE, "Import", "ui", f), "T_" + os.path.splitext(f)[0])
        tex = unreal.load_asset(f"{GAME}/T_{os.path.splitext(f)[0]}")
        tex.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
        tex.set_editor_property("never_stream", True)
        eal.save_loaded_asset(tex)


class Mat:
    def __init__(self, name):
        path = f"{GAME}/{name}"
        if eal.does_asset_exist(path):
            eal.delete_asset(path)
        self.m = at.create_asset(name, GAME, unreal.Material, unreal.MaterialFactoryNew())
        self.y = 0

    def node(self, cls, **props):
        self.y += 120
        e = mel.create_material_expression(self.m, getattr(unreal, "MaterialExpression" + cls), -700, self.y)
        for k, v in props.items():
            e.set_editor_property(k, v)
        return e

    def const(self, v):
        return self.node("Constant", r=v)

    def op(self, cls, a, b, pa="", pb=""):
        e = self.node(cls)
        mel.connect_material_expressions(a, pa, e, "A")
        mel.connect_material_expressions(b, pb, e, "B")
        return e

    def glow(self, day, night):  # by day bright (the exposure), at night soft
        lerp = self.node("LinearInterpolate")
        mel.connect_material_expressions(self.const(day), "", lerp, "A")
        mel.connect_material_expressions(self.const(night), "", lerp, "B")
        mel.connect_material_expressions(self.node("CollectionParameter", collection=MPC, parameter_name="Night"), "", lerp, "Alpha")
        return lerp

    def done(self):
        mel.recompile_material(self.m)
        eal.save_loaded_asset(self.m)
        return self.m


mt = Mat("M_PinFace")
tex = mt.node("TextureSampleParameter2D", parameter_name="Face", texture=unreal.load_asset(f"{GAME}/T_face_charger"))
mel.connect_material_property(mt.op("Multiply", tex, mt.const(.25), "RGB"), "", P.MP_BASE_COLOR)
mel.connect_material_property(mt.op("Multiply", tex, mt.glow(90.0, 2.0), "RGB"), "", P.MP_EMISSIVE_COLOR)
mel.connect_material_property(mt.const(.3), "", P.MP_ROUGHNESS)
M_FACE = mt.done()
mt = Mat("M_PinRim")
mel.connect_material_property(mt.node("Constant3Vector", constant=unreal.LinearColor(.9, .9, .9, 1)), "", P.MP_BASE_COLOR)
mel.connect_material_property(mt.op("Multiply", mt.node("Constant3Vector", constant=unreal.LinearColor(1, 1, 1, 1)), mt.glow(70.0, 1.5)), "", P.MP_EMISSIVE_COLOR)
M_RIM = mt.done()
mt = Mat("M_PinBody")
col = mt.node("VectorParameter", parameter_name="Color", default_value=unreal.LinearColor(.1, .5, .9, 1))
mel.connect_material_property(col, "", P.MP_BASE_COLOR)
mel.connect_material_property(mt.op("Multiply", col, mt.glow(60.0, 1.5)), "", P.MP_EMISSIVE_COLOR)
mel.connect_material_property(mt.const(.25), "", P.MP_ROUGHNESS)
M_BODY = mt.done()
mt = Mat("M_PinRing")  # see-through, added, unlit, both sides; strongest at the foot
mt.m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
mt.m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
mt.m.set_editor_property("two_sided", True)
col = mt.node("VectorParameter", parameter_name="Color", default_value=unreal.LinearColor(1, .75, .1, 1))
uv = mt.node("TextureCoordinate")
v = mt.node("ComponentMask", r=False, g=True, b=False, a=False)
mel.connect_material_expressions(uv, "", v, "")
fade = mt.op("Power", mt.op("Subtract", mt.const(1.0), v), mt.const(1.6))
mel.connect_material_property(mt.op("Multiply", mt.op("Multiply", col, fade), mt.glow(40.0, 1.2)), "", P.MP_EMISSIVE_COLOR)
M_RING = mt.done()
mt = Mat("M_GuideArrow")  # see-through, unlit: lit by its colour, pulsing ("Glow"), fading off ("Fade")
mt.m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
mt.m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
col = mt.node("VectorParameter", parameter_name="Color", default_value=unreal.LinearColor(.1, .4, 1, 1))
pulse = mt.node("ScalarParameter", parameter_name="Glow", default_value=1.0)
fade = mt.node("ScalarParameter", parameter_name="Fade", default_value=1.0)
mel.connect_material_property(mt.op("Multiply", mt.op("Multiply", col, pulse), mt.glow(220.0, 4.0)), "", P.MP_EMISSIVE_COLOR)
mel.connect_material_property(mt.op("Multiply", fade, mt.const(.95)), "", P.MP_OPACITY)
M_ARROW = mt.done()
for name, slots in (("pin", {"pin_face": M_FACE, "pin_rim": M_RIM, "pin_body": M_BODY}), ("ring", {"pin_ring": M_RING}),
                    ("arrow", {"arrow": M_ARROW})):
    sm = unreal.load_asset(f"{GAME}/{name}/StaticMeshes/{name}") or unreal.load_asset(f"{GAME}/{name}")
    ns = sm.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", False)  # (small, moving; the ring and the arrows see-through)
    sm.set_editor_property("nanite_settings", ns)
    for i, slot in enumerate(sm.get_editor_property("static_materials")):
        m = slots.get(str(slot.get_editor_property("material_slot_name")))
        if m:
            sm.set_material(i, m)
    eal.save_loaded_asset(sm)
    unreal.log_warning(f"import_pins: {sm.get_path_name()} {sm.get_bounding_box().min} - {sm.get_bounding_box().max}")
