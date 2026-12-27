#!/bin/bash
# Installs the NoGGy changes on top of an official Knulli system.
# They go into Knulli's own overlay file, so the official system file is never touched.
. "${ROOT:-}/userdata/system/noggy/common.sh" || exit 1
echo "NoGGy install, $(date)" > "$RESULT"
screen_start "Installing NoGGy $(cat "$KIT/files/$MARK" 2>/dev/null)" "$RESULT"

# 1. Is this the right console and the right Knulli version?
read -r BOARD < "$BOOT/boot/knulli.board"
[ "$BOARD" = "trimui-smart-pro" ] || fail "this is for the TrimUI Smart Pro, but this console says '$BOARD'."
open_base || fail "could not open the official system file."
VERSION="$(cat "$BASE/usr/share/knulli/knulli.version" 2>/dev/null)"
say "Knulli version: $VERSION"
case "$VERSION" in *2026/05/11*) ;; *) say "Note: this kit was made for the release of 2026/05/11. Checking the files anyway." ;; esac

say "[1/6] Right console."

# 2. Did every file arrive, and do the official files match the ones we started from?
(cd "$KIT" && sha256sum -c files.sha256 >/dev/null 2>&1) || fail "some files are missing or damaged. Copy the folders across again."
PY="$(cd "$BASE" && ls -d usr/lib/python3*/site-packages/configgen 2>/dev/null | head -1)"
[ -n "$PY" ] || fail "could not find Knulli's settings scripts."
DIFF="$KIT/differences"; rm -rf "$DIFF"
while read -r sum file; do
    real="${file/@CONFIGGEN@/$PY}"
    [ "$(sha256sum < "$BASE/$real" 2>/dev/null | cut -d' ' -f1)" = "$sum" ] && continue
    say "Different: $file"
    mkdir -p "$DIFF" && cp "$BASE/$real" "$DIFF/" 2>/dev/null
done < "$KIT/official.sha256"
while read -r sum file; do
    [ "$(sha256sum < "$BASE/$file" 2>/dev/null | cut -d' ' -f1)" = "$sum" ] || say "Note: $file is not the version we expected."
done < "$KIT/expected.sha256"
[ ! -d "$DIFF" ] || fail "this Knulli differs from the official release. Copies are in system/noggy/differences."

say "[2/6] All files arrived and match."

# 3. Will the new emulators load here?
for so in "$KIT"/files/usr/lib/libretro/*.so; do
    err="$(python3 -c 'import ctypes,sys; ctypes.CDLL(sys.argv[1])' "$so" 2>&1)" || { say "$err"; fail "$(basename "$so") can't load on this console."; }
done

# This one stays on the card. If it can't run, PSP games use the original.
rm -f "$KIT/emulators/unusable" "$KIT/emulators/ppsspp-newest/unusable"
[ "$("$KIT/emulators/PPSSPP" --version 2>&1 | tail -1)" = v1.19.3 ] || { touch "$KIT/emulators/unusable"; say "Note: the faster PSP emulator can't run here, so PSP games use the original one."; }
[ "$("$KIT/emulators/ppsspp-newest/PPSSPP" --version 2>&1 | tail -1)" = v1.20.4 ] || { touch "$KIT/emulators/ppsspp-newest/unusable"; say "Note: the newest PSP emulator can't run here, so it is not used."; }

say "[3/6] The new emulators can run here."

# 4. Lay out the new files with the right names, owners and permissions.
S="$WORK/stage"
mkdir -p "$S/$PY" || fail "out of memory."
cp -r "$KIT/files/." "$S/" && cp -r "$KIT/configgen/." "$S/$PY/" || fail "out of memory."
python3 -m compileall -q -s "$S" -p / --invalidation-mode checked-hash "$S/$PY" || fail "the settings scripts don't work with this Python version."
chown -R root:root "$S"
find "$S" -type d -exec chmod 755 {} +
find "$S" -type f -exec chmod 644 {} +
chmod 755 "$S"/usr/lib/libretro/*.so "$S"/usr/share/knulli/configgen/scripts/*.sh

say "[4/6] New files prepared."

# 5. Build the new overlay beside the old one, keeping anything already saved in it.
say "Copying to the system drive. This is the slowest part."
boot_rw || fail "could not write to the system partition."
mkdir -p "$WORK/new" "$WORK/old"
OLD_KB=0; NEED_BACKUP=
if [ -f "$OVL" ]; then
    is_noggy "$OVL" || NEED_BACKUP=1
    mount -o ro "$OVL" "$WORK/old" || fail "could not read the existing saved changes."
    OLD_KB=$(du -sk "$WORK/old" | cut -f1)
fi
NEW_KB=$(du -sk "$S" | cut -f1)
[ $((OLD_KB + NEW_KB)) -lt 184320 ] || fail "too many saved system changes to add more (they are kept in memory)."
SIZE_MB=$(((OLD_KB + NEW_KB) * 5 / 4 / 1024 + 16))
FREE_MB=$(df -Pk "$BOOT" | awk 'NR==2{print int($4/1024)}')
[ "$FREE_MB" -gt $((SIZE_MB + 20)) ] || fail "not enough space on the system partition ($FREE_MB MB free, $SIZE_MB MB needed)."
dd if=/dev/zero of="$OVL.new" bs=1M count=$SIZE_MB 2>/dev/null && mkfs.ext4 -q -F "$OVL.new" >/dev/null 2>&1 || fail "could not create the changes file."
mount -o rw "$OVL.new" "$WORK/new" || fail "could not open the changes file."
if mountpoint -q "$WORK/old"; then
    cp -a "$WORK/old/." "$WORK/new/" || fail "could not keep the existing saved changes."
    umount "$WORK/old"
fi
cp -a "$S/." "$WORK/new/" || fail "could not copy the new files."
sync
(cd "$S" && find . -type f -print0 | xargs -0 sha256sum) > "$WORK/stage.sums"
(cd "$WORK/new" && sha256sum -c "$WORK/stage.sums" >/dev/null 2>&1); ok=$?
rm -f "$WORK/stage.sums"
umount "$WORK/new" && [ $ok = 0 ] || fail "the copied files did not check out."

say "[5/6] Copied and checked."

# 6. Switch over. Until this point nothing has changed.
if [ -n "$NEED_BACKUP" ]; then
    mv "$OVL" "$SAVED" || fail "could not back up the existing saved changes."
elif [ ! -f "$OVL" ] && [ -f "$SAVED" ]; then
    mv "$SAVED" "$SAVED.old"   # left from before a Knulli update
fi
if ! mv "$OVL.new" "$OVL"; then
    [ -n "$NEED_BACKUP" ] && mv "$SAVED" "$OVL"
    fail "could not switch to the new files."
fi

say "[6/6] Switched on."

# 7. Theme and updates. The old choices are kept for the undo script.
if [ ! -f "$STATE" ]; then
    { echo "theme=$(get_theme)"; echo "updates=$(knulli-settings-get updates.enabled 2>/dev/null)"; } > "$STATE"
fi
# Added in 0.4, so an older install doesn't have it yet.
grep -q '^telemetry=' "$STATE" || echo "telemetry=$(knulli-settings-get system.telemetry 2>/dev/null)" >> "$STATE"
set_theme es-theme-noggy-xp || say "Note: could not pick the theme. Choose es-theme-noggy-xp in the menu."
knulli-settings-set updates.enabled 0 || say "Note: could not turn off update checks."
knulli-settings-set system.telemetry 0 || say "Note: could not turn off the usage report."

# Once only, so settings changed after this are kept by later versions.
if [ ! -f "$TUNED/done" ]; then
    old="$(python3 "$KIT/choices.py" reset "$CONF" "$KIT/files/usr/share/emulationstation/es_systems.cfg" "$DATA/system/configs" "$TUNED" 2>&1)" || say "Note: could not clear all your old emulator settings."
    say "$old"
fi

old="$(python3 "$KIT/choices.py" clear "$CONF" "$KIT/files/usr/share/emulationstation/es_systems.cfg" "$CHOICES" 2>&1)" || say "Note: could not check your saved emulator choices."
[ -z "$old" ] || { say "These used an emulator that is gone from the menus:"; say "$old"; }

say "OK: NoGGy $(cat "$KIT/files/$MARK") is installed."
restart
