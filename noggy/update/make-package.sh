#!/bin/bash
# Builds the drag-and-drop update.
#   make-package.sh <release tree> <official release commit> <core folder> <version> <output.zip>
# <release tree>: a checkout of the official release with our commits applied on top.
# <core folder>: pcsx_rearmed_libretro.so, flycast-xtreme_libretro.so, PPSSPP and ppsspp-newest/ (PPSSPP and its
#   assets), built for ARM64.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); T=$(realpath "$1"); REL=$2; CORES=$(realpath "$3"); VER=$4; OUT=$(realpath -m "$5")
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
CG=package/system/knulli-configgen; ES=package/emulationstation/knulli-es-system
git -C "$T" archive "$REL" configs package | tar -x -C "$W" --one-top-level=official

menus() { # <tree> <out>
    mkdir -p "$2"
    (cd "$1" && python3 -I "$HERE/kconfig.py" configs/knulli-a133.board | sed 's/$/=y/' > "$2/.config"
     python3 -I $ES/knulli-es-system.py $ES/es_systems.yml $ES/es_features.yml "$2/t.h" "$2/k.h" package/knulli \
        $ES/locales/blacklisted-words.txt "$2/.config" "$2/es_systems.cfg" "$2/es_features.cfg" \
        $CG/configs/configgen-defaults.yml $CG/configs/configgen-defaults-a133.yml $ES/roms "$2/roms" a133 >/dev/null)
}
menus "$W/official" "$W/m0"; menus "$T" "$W/m1"

P=$W/pkg; K=$P/system/noggy; F=$K/files
mkdir -p "$P/roms/ports" "$P/themes" "$K/configgen" "$F/usr/lib/libretro" "$F/usr/share/emulationstation" "$F/usr/share/knulli/configgen" "$F/usr/share/knulli/sysconfigs"
cp "$HERE/Install NoGGy.sh" "$HERE/Undo NoGGy.sh" "$HERE/NoGGy Report.sh" "$P/roms/ports/"
cp "$HERE/common.sh" "$HERE/screen.sh" "$HERE/screen.py" "$HERE/choices.py" "$K/"; cp "$HERE/READ ME FIRST.txt" "$P/"
cp -r "$T/package/themes/es-theme-noggy-xp/theme" "$P/themes/es-theme-noggy-xp"
for c in pcsx_rearmed flycast-xtreme; do
    [ "$(od -An -tx1 -j18 -N1 "$CORES/${c}_libretro.so" | tr -d ' ')" = b7 ] || { echo "$c is not an ARM64 build"; exit 1; }
    cp "$CORES/${c}_libretro.so" "$F/usr/lib/libretro/"
done
for f in PPSSPP ppsspp-newest/PPSSPP; do
    [ "$(od -An -tx1 -j18 -N1 "$CORES/$f" | tr -d ' ')" = b7 ] || { echo "$f is not an ARM64 build"; exit 1; }
    install -D -m 755 "$CORES/$f" "$K/emulators/$f"
done
cp -r "$CORES/ppsspp-newest/assets" "$K/emulators/ppsspp-newest/"; cp "$HERE/threads.sh" "$K/"
cp "$W/m1/es_systems.cfg" "$W/m1/es_features.cfg" "$F/usr/share/emulationstation/"
cp "$T/$CG/configs/configgen-defaults-a133.yml" "$F/usr/share/knulli/configgen/configgen-defaults-arch.yml"
cp "$T/package/system/knulli-system/sysconfigs/a133/knulli.conf" "$F/usr/share/knulli/sysconfigs/"
cp -r "$T/board/allwinner/a133/fsoverlay/usr/share/knulli/configgen/scripts" "$F/usr/share/knulli/configgen/"
install -D -m 644 "$T/board/allwinner/a133/fsoverlay/etc/udev/rules.d/90-wifi-powersave.rules" "$F/etc/udev/rules.d/90-wifi-powersave.rules"
echo "$VER" > "$F/usr/share/knulli/noggy.version"

# Settings scripts we changed, and the official versions they replace.
sum() { sha256sum < "$1" | cut -d' ' -f1; }
git -C "$T" diff --name-only "$REL" HEAD -- $CG/configgen/configgen | while read -r f; do
    r=${f#$CG/configgen/configgen/}
    install -D -m 644 "$T/$f" "$K/configgen/$r"
    echo "$(sum "$W/official/$f") @CONFIGGEN@/$r" >> "$K/official.sha256"
done
echo "$(sum "$W/official/$CG/configs/configgen-defaults-a133.yml") usr/share/knulli/configgen/configgen-defaults-arch.yml" >> "$K/official.sha256"
for f in es_systems.cfg es_features.cfg; do echo "$(sum "$W/m0/$f") usr/share/emulationstation/$f"; done > "$K/expected.sha256"
(cd "$K" && find files configgen emulators threads.sh common.sh screen.sh screen.py choices.py official.sha256 expected.sha256 -type f | sort | tr '\n' '\0' | xargs -0 sha256sum) > "$W/s" && mv "$W/s" "$K/files.sha256"
chmod -R u=rwX,go=rX "$P"
rm -f "$OUT"; (cd "$P" && zip -qr -9 "$OUT" .)
mkdir -p "${KEEP:-$W/x}"; [ -z "${KEEP:-}" ] || cp -r "$W/m0" "$W/m1" "$P" "$KEEP/"
ls -l "$OUT"
