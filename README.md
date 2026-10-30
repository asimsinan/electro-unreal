# ELECTRO · Unreal Engine 5 pilotu (U29)

Girdiler, `electro-v2` deposundaki betiklerle üretildi:

- `fbx/` — web sahnesinin Blender modelleri (`docs/unreal/export_fbx.py`). 1 sahne birimi = 125 cm, +Z yukarı,
  kamyonun önü +X. Malzeme adları rol adı (`hub_*`, `trk_*`, `bld_*` …); köşe renklerinde fırınlanmış AO.
- `data/rc101_poses.json` — rc101 planının 16 kamyonu, t = −35 … 245 dk, 0,1 dk adımla konum (cm) ve yön (derece)
  (`docs/unreal/export_plan.js`; doğrulanmış plandan, web sahnesiyle aynı yollar).

Unreal projesi kurulumdan sonra bu klasörde açılacak (`ElectroPilot/`).
