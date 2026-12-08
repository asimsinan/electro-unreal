# ELECTRO · Istanbul (Unreal Engine 5.8)

[Türkçe](README.md) · **English**

A self-contained Istanbul you can walk and fly through, with a simulation of the ELECTRO electric delivery fleet in it.
The city is generated from OpenStreetMap data by scripts: 1,051 squares (400 m each), 39.77 million triangles; façades,
mosques, landmarks, traffic, pedestrians, ferries, the nostalgic tram, day and night. No Google or Cesium data is used.

![Looking at the Bosphorus from above Beşiktaş, 300 m](docs/img/kus.jpg)

> **Status (2026-12-07):** The guide was tried in a clean clone (on the same machine, with the engine installed): the
> clone, the content pack, the check, the build (25 s) and the game's first start (12 min) went through. Without the
> Epic content of step 4 the city, the landmarks, the tram rails and the shop windows show; cars and people do not.
> It has not been tried on another machine. The project plan and result notes are in `PLAN.md` of the `electro-v2`
> repository (in Turkish). How the city is built is described below, under "How we modelled Istanbul".

## What is in the repository, and what is not

| In the repository | Not in the repository |
|---|---|
| `Source/` the game's C++ code (8,937 lines) | `Content/` the game's content (16 GB); comes with steps 3 and 4 |
| `Tools/` the scripts that generate the content and import it into Unreal | `Import/` the scripts' intermediate output (9.1 GB); only needed to rebuild the city |
| `Config/` project settings | Epic's content (MetaHumans, City Sample vehicles, Megascans); their licences do not allow redistribution |
| `data/` façade corrections, sign and video points, the delivery plan | The builder's raw inputs (OpenStreetMap extract, terrain, textures; 220 MB); `Tools/fetch_city_inputs.py` downloads them |

## Requirements

- An Apple Silicon (M series) Mac. The project has only been tried on one machine: Apple M4 Pro, 48 GB of memory,
  macOS 27.2. Windows and Linux have not been tried.
- About 120 GB of free disk: the engine 60 GB, the project and content 20 GB, Unreal's cache 30–40 GB.
- **Unreal Engine 5.8** from the [Epic Games Launcher](https://store.epicgames.com/download), in its default place
  (`/Users/Shared/Epic Games/UE_5.8`). The scripts assume this path.
- **Xcode** (tried with 27.2); open it once and accept its licence. The C++ code is compiled on the first start.
- [uv](https://docs.astral.sh/uv/) for the scripts; [Blender](https://www.blender.org) (tried with 5.2) for some of
  the preparation scripts.
- A free Epic Games account (for step 4).

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/asimsinan/electro-unreal.git
```

### 2. Check the setup

```bash
cd electro-unreal && python3 Tools/check_setup.py
```

The script looks for the engine, Xcode and the content folders; it says what is missing and which step brings it. It
can be run again after every step. Its output is in Turkish: `var` means present, `yok` missing, `YOK` missing and
required.

### 3. Download the content pack

From the repository's [Releases](https://github.com/asimsinan/electro-unreal/releases) page download the two parts of
`electro-icerik.tar.*` (3.1 GB in total) and `SHA256SUMS`, verify them and unpack them into the repository's root:

```bash
shasum -a 256 -c SHA256SUMS
```

```bash
cat electro-icerik.tar.* | tar -x -C .
```

The pack brings the content that is generated from open data and can be redistributed: the city (`Content/City`), the
level (`Content/Maps`), the landmarks, İstiklal Caddesi, street furniture, the ELECTRO vans, pedestrians, sounds, the
interface and the data files the game reads (`Content/Data`). `Tools/make_content_pack.sh` builds the pack; what is
left out is listed at its top.

### 4. Add Epic's content with your own account

These are free, but Epic's licence does not let anyone else redistribute them. The table says what is missing without
each.

| Content | From | Then run | Missing without it |
|---|---|---|---|
| City Sample Vehicles | [Fab](https://www.fab.com), "Add to Project" → `Content/CitySampleVehicles` | `Tools/import_vehicles.py` | Parked and moving cars |
| Megascans, street furniture: Wooden Bench, Trash Can, Decorative Metal Planter, Metal Bollard, Metal Manhole Cover (3), Graffiti (2), Graffiti Tag (3) | Fab; download to the library with the Launcher | `Tools/prep_megascans.py`, `Tools/import_megascans.py` | Benches, bins, manhole covers, graffiti |
| Megascans, surfaces: Stucco Wall, Worn Painted Wall, Fresh Wall Plaster, Flaked Paint Wall, Fine American Road, Worn Pavement | Fab; download to the library with the Launcher | `Tools/make_facade_tex.py`, `Tools/prep_surfaces.py`, then `Tools/import_megascans.py` | The textures of three façade types and of plain ground floors; the asphalt and pavement scans |
| MetaHuman Crowd Sample (the crowd's clothes and hair; an engine plugin) | Fab, "Install to Engine"; then in the repository's root `mkdir -p Plugins && ln -s "/Users/Shared/Epic Games/UE_5.8/Engine/Plugins/Marketplace/MetaHumanCrowdSample_5.8" Plugins/MetaHumanCrowdContent` | `Tools/import_crowd.py` | The crowd's clothes and hair. The plugin is optional; the project builds without it |
| MetaHumans (the player and nearby pedestrians) | Sign in once with your Epic account in the editor | `Tools/make_metahumans.py`, `Tools/make_player_mh.py`, `Tools/make_crowd_mh.py` | The player's body and the realistic crowd |
| The trees' twigs (the engine's Procedural Vegetation Editor content) | Comes with the engine | `Tools/export_pve_twigs.py`, `Tools/make_trees_full.py`, `Tools/make_trees_ue.py` | Trees with leaves |

Each script says at its top what it does and how to run it. The common form for scripts that run in the editor:

```bash
"/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor" "$PWD/ElectroWorld.uproject" -run=pythonscript -script="$PWD/Tools/import_vehicles.py" -unattended -nosplash
```

### 5. Open the project

Double-click `ElectroWorld.uproject`. On the first start Unreal offers to compile the module ("Yes"); it then builds
the city's shaders and Nanite data into its own cache. **The first start takes 10–20 minutes** (12 min on the machine
it was tried on); later ones take a minute or two.

### 6. Play

The Play button in the editor, or without the editor:

```bash
"/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor" "$PWD/ElectroWorld.uproject" /Game/Maps/Istanbul -game -windowed -ResX=1920 -ResY=1080
```

## Keys

H shows the current list in the game.

| Key | What it does |
|---|---|
| W A S D, mouse | Move and look |
| F | Walk / fly |
| C | Change the point of view |
| Left Shift | Go faster |
| Mouse wheel, + / − | Movement speed |
| [ / ] | Look sensitivity |
| V | Bird's-eye view |
| M | Map (S while it is open: search) |
| T / G | Clock forward / back |
| P | Let time run |
| N | Day / night |
| Space | Start / stop the fleet simulation |
| . / , | Simulation speed |
| R | Restart the simulation |
| Tab | Follow the next van |
| E | Get in the van |
| K | Drive (arrow keys or W A S D) |
| B | Front view |
| Esc | Quit / back |

## How we modelled Istanbul

The city was not modelled by hand: it was generated from open data by scripts. Running the same scripts again builds
the city again. All images were taken inside the game with no retouching (shot at 3,200 × 1,800, scaled down to 1,600
pixels). The blue pins in the aerial views and the blue strip on the road are the ELECTRO fleet's map markers.

### In short

| | |
|---|---|
| Area | The Historic Peninsula, Beyoğlu, Beşiktaş, both shores of the Bosphorus (up to Sarıyer), Kadıköy–Bostancı, Bakırköy–Yeşilköy, Heybeliada and Büyükada |
| Detailed city | 1,051 squares (400 × 400 m each), 39.77 million triangles |
| Far city | 320,102 buildings, 328 large tiles, 5.38 million triangles |
| Buildings | 93,645 OpenStreetMap buildings; 578 domes, 442 minarets |
| Roads | 77,304 OpenStreetMap ways |
| Street furniture | 234,262 pieces (including 36,369 street lamps), 63,393 parked cars |
| Signs | 6,476 shop names, each in its real place |

### 1. Data: everything from open sources

| For | Source |
|---|---|
| Building footprints, roads, parks, the coast, the tram line, shop names | OpenStreetMap |
| Terrain height (slopes, hills, the coast) | Terrain Tiles (SRTM and similar open elevation data) |
| Storeys per neighbourhood | İBB Open Data Portal (2017) |
| Storeys and façade type of single buildings; İstiklal's façade textures and signs | Mapillary street photographs |
| Ground, plaster, roof and paving textures | ambientCG (CC0) and Megascans scans |

The full list of licences is in [`CREDITS.md`](CREDITS.md).

### 2. Terrain

Under the city lies a height grid. Every building, road and tree takes its height from it; that is why Istanbul's
slopes are where they should be. On sloping streets the ground floor steps along the street: 37,700 buildings were
raised, by a median of 0.51 m.

![Üsküdar from the Bosphorus](docs/img/uskudar_kus.jpg)
*Üsküdar from the Bosphorus: the city climbs from the shore to the hills.*

### 3. Buildings

Each building is raised from its OpenStreetMap footprint. Its height comes from three sources, in order of trust:

1. **Street photographs.** The storeys and façade type of 8,518 buildings were read from Mapillary photographs.
2. **The height or storey count in OpenStreetMap**, where it is given.
3. **The neighbourhood's distribution.** From İBB's data, 73,869 buildings in 234 neighbourhoods get a storey count
   that matches how many buildings of each height their neighbourhood has.

Façades are not flat pictures. The builder divides each wall into 3 m bays and storeys, and puts a real-sized piece
from a **façade kit** in each bay: a recessed window, a marble sill, a shutter box, a balcony with its railing, a bay
window, a door, a shop front. The kit has six residential types: the concrete apartment block (with open or closed
balconies), Beyoğlu's arched Levantine stone façade, one with balcony doors, one with paired narrow windows, a modern
one with ribbon windows, and the painted wooden Ottoman house. The whole city has 3.39 million wall pieces.

![Sultanahmet Square](docs/img/sultanahmet.jpg)
*The Sultanahmet Mosque from Sultanahmet Square.*

Roofs change with the type too: pitched tiles in the old quarters, flat roofs with parapets on apartment blocks, with
water tanks on top.

### 4. Roads and street life

Roads are built round the OpenStreetMap lines, with a width from the road's class and lane count. Main roads have
asphalt and lane markings, the narrow streets of the old quarters cobbles, pedestrian areas granite. The pavement is
the band left between the road and the buildings.

Everything that fills the streets is placed by rules:

- **Parked cars** in the free places along the kerb: 63,393 of 118,849 places, those that do not block a lane. Their
  colours follow the distribution in Türkiye (mostly white, grey and black; taxis yellow), with Turkish plates.
- **Shop signs** with the names of 17,664 real shops from OpenStreetMap, on the ground floor of their own building.
- **Trees** of three kinds: plane, stone pine and cypress, at OpenStreetMap's 5,288 tree points and inside parks.
- Street lamps, benches, bins, manhole covers, air conditioners and graffiti.

![Bağdat Caddesi](docs/img/bagdat_cadde.jpg)
*Bağdat Caddesi, Suadiye.*

### 5. Landmarks

Buildings with no free model were built in Blender by scripts, from their published dimensions:

- **The 15 July Martyrs Bridge:** 1,560 m; main span 1,074 m, towers 165 m above the sea.
- **The classical mosques** from one generator: Hagia Sophia (dome 31 m wide, 55.6 m high), Sultanahmet (six
  minarets), Süleymaniye, the New Mosque. Dome, half domes, arcaded courtyard, fountain and balconied minarets to
  measure.
- **The Republic Monument at Taksim**, **Galata Tower** and **the Maiden's Tower**.

Their places and directions come from the OpenStreetMap footprints. The city's other 578 domes and 442 minarets are
added by the builder to the buildings tagged as mosques.

![The Historic Peninsula from the Marmara](docs/img/sultanahmet_kus.jpg)
*Sultanahmet and Hagia Sophia, from the Marmara side at 220 m.*

![The 15 July Martyrs Bridge](docs/img/kopru_kus.jpg)
*The 15 July Martyrs Bridge, from off Ortaköy.*

![The Maiden's Tower](docs/img/kiz_kus.jpg)
*The Maiden's Tower, from 45 m above.*

### 6. One street up close: İstiklal

İstiklal Caddesi is where the method was taken furthest. Along 1,300 m from Tünel to Taksim:

- Each façade's number of window columns, storey height and colour were read from that building's photographs.
- The façade textures were made from the **median** of up to 24 street photographs per façade, so passers-by and
  shadows disappear by themselves.
- 159 signs on 113 buildings were read from the photographs.
- The street is paved in granite from wall to wall; the nostalgic tram's 1,930 m of rail is set into the paving.
- The result was compared side by side, at 17 points, with a video walked along the whole street.

![İstiklal, pedestrians](docs/img/istiklal.jpg)
*İstiklal Caddesi: pedestrians, the tram rails and signs read from photographs.*

![İstiklal Caddesi](docs/img/vid_0298.jpg)
*İstiklal Caddesi, 298 m from Taksim.*

![Taksim Square and the Republic Monument](docs/img/anit_gb.jpg)
*Taksim Square, the Republic Monument.*

### 7. Sea, sky and motion

- **The sea** is a real wave surface nearby (Gerstner waves) and scrolling wave textures far away; ferries cross the
  Bosphorus.
- **The sky and light** are physical: the sun moves with the clock; at night the street lamps and windows light up.
- **Traffic** follows the road lanes; **pedestrians** walk on the pavements. Those near the camera are MetaHumans.
- **The ELECTRO fleet** moves through the city by the clock of the validated delivery plan; the vans can be followed
  and driven.

![Galata and Karaköy at night](docs/img/galata_kus_gece.jpg)
*Galata and Karaköy at 21:00.*

### 8. The far city

The Istanbul outside the 1,051 detailed squares is drawn with 320,102 simplified buildings. The horizon is never
empty, while the detailed city stays in full detail where the player goes.

### Quarter by quarter

![The Golden Horn, Galata Bridge and Süleymaniye](docs/img/halic_kus.jpg)
*The Golden Horn: from above Karaköy towards the Historic Peninsula.*

![Galata and Karaköy](docs/img/galata_kus.jpg)
*Galata and Karaköy, from the Golden Horn side.*

![Eminönü](docs/img/eminonu.jpg)
*Eminönü, towards the New Mosque.*

![Dolmabahçe Caddesi](docs/img/dolmabahce_cadde.jpg)
*Dolmabahçe Caddesi; the blue strip is a van's route.*

![Kadıköy and Moda](docs/img/kadikoy_kus.jpg)
*Kadıköy and Moda, from 250 m.*

![The Bosphorus](docs/img/bogaz.jpg)
*The Bosphorus and the bridge, from off Ortaköy at sea level.*

![The Maiden's Tower from the sea](docs/img/kiz.jpg)
*The Maiden's Tower, from the sea.*

![Büyükada](docs/img/buyukada_tepe.jpg)
*Büyükada: the pine wood on the island's hill and the houses on the shore.*

### Limits

- Buildings have no interiors; behind the shop windows there is an interior view that gives a sense of depth.
- Where no photograph was read, the façade type and colour are chosen by the quarter's character; single buildings
  can differ from the real ones.
- What is missing or wrong in OpenStreetMap is missing or wrong in the model.

The views can be shot again with one command (the list is the `VIEWS` table in `Tools/city_shots.py`):

```bash
uv run --with pillow --with numpy python Tools/city_shots.py belge kus
```

## Rebuilding the city

Not needed to play; the content pack brings the built city. To change the city, or to rebuild it from today's
OpenStreetMap:

```bash
uv run --with osmium --with numpy --with pillow python Tools/fetch_city_inputs.py
```

```bash
uv run --with osmium --with shapely python Tools/make_floors.py Import/in/osm/Istanbul_adalar.osm.pbf
```

```bash
Tools/build_city.sh deneme
```

1. **Inputs** (`fetch_city_inputs.py`, 220 MB): BBBike's Istanbul OpenStreetMap extract is merged with the Princes'
   Islands from Overpass; the terrain grid is built from AWS Terrain Tiles; 16 ambientCG texture sets are downloaded.
   `make_floors.py` joins İBB's storey counts per neighbourhood to OpenStreetMap's neighbourhood boundaries.
2. **The builder** (`Tools/build_offline_city.py`) writes the geometry of the 1,051 squares, the textures and the
   street data to `Import/build_<name>/`. It takes 1 hour 20 minutes on the machine it was tried on. `BUILD_ONLY=1`
   stops here.
3. **Preparation and import:** the squares that changed are copied into `Import/istanbul`, the signs and parked cars
   are made again (`make_signs.py`, `park_cars.py`), and Unreal writes them into `Content/` and the level
   (`import_city.py` and others). About 5 hours for all squares.

The OpenStreetMap that is downloaded is today's data; the published city was built from the extract of 2026-10-30
(the islands 2026-11-20). A rebuilt city is therefore not identical to the published one. The landmarks, İstiklal,
the rails and the like are produced by separate preparation scripts (`Tools/make_*.py`, `Tools/prep_*.py`); each says
at its top how to run it.

`fbx/` and `data/rc101_poses.json` remain from the first pilot (U29): the web scene's Blender models and the positions
of the 16 trucks of the rc101 plan.

## Licences and sources

Third-party data and content are listed in `CREDITS.md`. The city's geometry is © OpenStreetMap contributors
(ODbL 1.0).
