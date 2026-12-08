#!/bin/zsh
# U89.5: the whole city, from OpenStreetMap to the game's level.
#   1. the builder writes the squares' geometry and textures to Import/build_<tag>/       (about 1 h 20 min)
#   2. the squares that changed are copied into Import/istanbul/; signs and parked cars are made again
#   3. Unreal imports them into Content/ and the level                                    (about 5 h for all 1,051 squares)
# Before: Tools/fetch_city_inputs.py (the inputs) and Tools/make_floors.py (the storeys per mahalle).
# Run: Tools/build_city.sh <tag>          BUILD_ONLY=1 stops after step 1.
set -u
A=${0:A:h:h}
UE="/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor"
T=${1:?usage: Tools/build_city.sh <tag>}
O=$A/Import/build_$T; L=$A/Saved/runs/ue; mkdir -p $O $L $A/Import/istanbul
cd $A
echo "== $(date +%H:%M) build"
# PYTHONHASHSEED: the builder's choices must not depend on Python's per-run string hashing
PYTHONHASHSEED=1 U55_PHASES=22 ISTIKLAL_SIGNS=$A/data/istiklal_signs.json KIT_FIXES=$A/data/kit_fixes.json \
  MAHALLE_FLOORS=$A/Import/floors/mahalle_floors.json UNREAL_OUT=$O \
  uv run -q --with osmium --with shapely --with mapbox-earcut --with pillow --with numpy python Tools/build_offline_city.py \
  Import/in/osm/Istanbul_adalar.osm.pbf Import/in/web > $L/build.$T.log 2>&1 || { echo BUILD FAILED; tail -5 $L/build.$T.log; exit 1; }
grep -E '^unreal' $L/build.$T.log | cut -c1-200
[[ -n ${BUILD_ONLY:-} ]] && exit 0
echo "== $(date +%H:%M) changed squares"
cd $A/Import/istanbul; mkdir -p squares far props tex; : > $L/changed.$T.txt
for f in $(cd $O && ls squares/*.bin far/*.bin); do cmp -s $O/$f $f || echo $f >> $L/changed.$T.txt; done
echo "changed: $(grep -c ^squares $L/changed.$T.txt) squares, $(grep -c ^far $L/changed.$T.txt) far"
for r in $(cat $L/changed.$T.txt); do cp $O/$r $r; cp $O/${r%.bin}.gltf ${r%.bin}.gltf; done
cp $O/index.json index.json; cp $O/street.json street.json; cp -R $O/props/. props/; cp -R $O/tex/. tex/
cd $A && uv run -q --with pillow python Tools/make_signs.py && uv run -q --with numpy --with pillow --with shapely python Tools/park_cars.py
echo "== $(date +%H:%M) Unreal"
run() { local name=$1; shift; env "$@" "$UE" "$A/ElectroWorld.uproject" -run=pythonscript -script="$A/Tools/$name.py" -unattended -nosplash > $L/$name.$T.log 2>&1; echo "$name: $(grep -c 'LogPython: Error' $L/$name.$T.log) errors"; }
run make_kit_materials X=1
run import_city MESHES_ONLY=1 SYNC_LEVEL=1
run import_balconies X=1
run import_megascans X=1
run import_vehicles X=1
echo "BUILD_CITY DONE $(date +%H:%M)"
