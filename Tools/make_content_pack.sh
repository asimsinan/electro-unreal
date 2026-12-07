#!/bin/zsh
# U89.3: the public content pack: what the scripts made from open data and may be given to anyone, as a tar split in
# parts under 2 GB (GitHub Releases' limit a file) -> Dist/pack/electro-icerik.tar.aa, .ab, ... and their SHA-256.
# Left out, each developer adds them with their own Epic account (README.md, step 4):
#   Content/MetaHumans, Content/CitySampleVehicles, Content/Megascans   Epic's and Fab's content
#   Content/City/Fac/{facade_b,facade_c,facade_d,ground_a,ground_b}_*   façade maps with Megascans plaster in them
#   Content/Foliage/Trees2                                              trees carrying the engine's own twigs
#   Content/Player/ShoeSF                                               a downloaded pair of shoes (licence not recorded)
# Unpack at the project's root: cat electro-icerik.tar.* | tar -x -C .
# Run: zsh Tools/make_content_pack.sh
set -e
HERE=${0:a:h:h}
OUT=$HERE/Dist/pack
rm -rf "$OUT"; mkdir -p "$OUT"
cd "$HERE"
KEEP=(Content/City Content/Maps Content/Landmarks Content/Istiklal Content/Street Content/Fleet Content/Pedestrians
      Content/Player Content/Foliage Content/Horizon Content/Map Content/Data Content/UI Content/Sound Content/MPC_World.uasset)
COPYFILE_DISABLE=1 tar -c --exclude '.DS_Store' --exclude 'Content/Foliage/Trees2' --exclude 'Content/Player/ShoeSF' \
  --exclude 'Content/City/Fac/facade_[bcd]_*' --exclude 'Content/City/Fac/ground_[ab]_*' -f - $KEEP \
  | split -b 1900m - "$OUT/electro-icerik.tar."
(cd "$OUT" && shasum -a 256 electro-icerik.tar.* > SHA256SUMS && du -sh . && ls -la)
