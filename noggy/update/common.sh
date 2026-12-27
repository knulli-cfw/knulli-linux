# Shared by the install and undo scripts. ROOT is only set when testing.
ROOT="${ROOT:-}"
DATA="$ROOT/userdata"
KIT="$DATA/system/noggy"
RESULT="$KIT/result.txt"
STATE="$KIT/previous-settings"
CONF="$DATA/system/knulli.conf"
CHOICES="$KIT/previous-choices"
TUNED="$KIT/previous-emulator-settings"
BOOT="$ROOT/boot"
OVL="$BOOT/boot/overlay"
SAVED="$BOOT/boot/overlay.before-noggy"
MARK="usr/share/knulli/noggy.version"
ES="$DATA/system/configs/emulationstation/es_settings.cfg"
WORK="$(mktemp -d /tmp/noggy.XXXXXX)"
BASE="$WORK/base"
. "$KIT/screen.sh"

say()  { echo "$*" | tee -a "$RESULT"; }
fail() { say "FAILED: $*"; say "Nothing was changed. The console will not restart."; exit 1; }

cleanup() {
    mountpoint -q "$BASE" 2>/dev/null && umount "$BASE"
    mountpoint -q "$WORK/new" 2>/dev/null && umount "$WORK/new"
    mountpoint -q "$WORK/old" 2>/dev/null && umount "$WORK/old"
    rm -f "$OVL.new" 2>/dev/null
    sync
    [ -n "$BOOT_RW" ] && mount -o remount,ro "$BOOT" && BOOT_RW=
    rmdir "$BASE" "$WORK/new" "$WORK/old" 2>/dev/null
    rm -rf "$WORK/stage"; rmdir "$WORK" 2>/dev/null
}
# The card is tidied up before the ending is shown, so switching off then is safe.
trap 'cleanup; screen_end back' EXIT

# Opens the official system file, read-only. /overlay/base can't be used for this:
# on the A133 boards it is an empty folder once the console has started.
open_base() { mkdir -p "$BASE" && mount -t squashfs -o ro,loop "$BOOT/boot/knulli" "$BASE"; }

boot_rw() { mount -o remount,rw "$BOOT" || return 1; BOOT_RW=1; }

# True if the overlay file $1 was made by this kit. Exits if it can't be read.
is_noggy() {
    mkdir -p "$WORK/old"
    mount -o ro "$1" "$WORK/old" || fail "could not read the saved system changes in $1."
    [ -f "$WORK/old/$MARK" ]; local r=$?
    umount "$WORK/old"
    return $r
}

get_theme() { sed -n 's/.*name="ThemeSet" value="\([^"]*\)".*/\1/p' "$ES" 2>/dev/null | head -1; }

set_theme() {
    [ -f "$ES" ] || return 1
    cp "$ES" "$ES.noggy-tmp" || return 1
    if grep -q 'name="ThemeSet"' "$ES"; then
        sed -i "s|name=\"ThemeSet\" value=\"[^\"]*\"|name=\"ThemeSet\" value=\"$1\"|" "$ES.noggy-tmp"
    else
        sed -i "s|</config>|\t<string name=\"ThemeSet\" value=\"$1\" />\n</config>|" "$ES.noggy-tmp"
    fi
    grep -q "name=\"ThemeSet\" value=\"$1\"" "$ES.noggy-tmp" && mv "$ES.noggy-tmp" "$ES"
}

restart() { cleanup; screen_end restart; [ -n "$NO_REBOOT" ] || (sleep 1; reboot) & }
