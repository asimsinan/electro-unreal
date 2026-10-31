#!/bin/zsh
# U50.5: the double-clickable macOS app (Shipping, cooked, in a pak) -> Dist/Mac/ElectroWorld.app, and a zip of it
# with CREDITS.md beside it for publishing (itch.io, GitHub Releases). Unsigned: macOS asks once (right click, Open).
# Run after the import scripts: zsh Tools/package_mac.sh
set -e
HERE=${0:a:h:h}
UE="/Users/Shared/Epic Games/UE_5.8/Engine"
OUT=$HERE/Dist
"$UE/Build/BatchFiles/RunUAT.sh" BuildCookRun -project="$HERE/ElectroWorld.uproject" -platform=Mac -clientconfig=Shipping \
  -build -cook -stage -pak -iostore -compressed -archive -archivedirectory="$OUT" -nop4 -utf8output -unattended
APP=$(ls -d "$OUT"/Mac/*.app | head -1)
cp "$HERE/CREDITS.md" "$OUT/Mac/"
(cd "$OUT/Mac" && ditto -c -k --keepParent "$(basename "$APP")" ElectroWorld-macOS.zip && zip -q ElectroWorld-macOS.zip CREDITS.md)
du -sh "$APP" "$OUT/Mac/ElectroWorld-macOS.zip"
