#!/bin/bash
# Puts the official Knulli system back.
. "${ROOT:-}/userdata/system/noggy/common.sh" || exit 1
echo "NoGGy undo, $(date)" > "$RESULT"
screen_start "Undoing NoGGy" "$RESULT"

if [ -f "$OVL" ] && is_noggy "$OVL"; then
    boot_rw || fail "could not write to the system partition."
    if [ -f "$SAVED" ]; then
        mv -f "$SAVED" "$OVL" || fail "could not restore the earlier saved changes."
    else
        rm -f "$OVL" || fail "could not remove the changes file."
    fi
else
    say "The NoGGy system files are not installed, so only the settings were checked."
fi

if [ -f "$STATE" ]; then
    theme="$(sed -n 's/^theme=//p' "$STATE")"
    updates="$(sed -n 's/^updates=//p' "$STATE")"
    # Leave the theme alone if a different one was picked since.
    [ "$(get_theme)" = "es-theme-noggy-xp" ] && set_theme "${theme:-es-theme-art-book-next}"
    knulli-settings-set updates.enabled "${updates:-1}"
    if grep -q '^telemetry=' "$STATE"; then
        telemetry="$(sed -n 's/^telemetry=//p' "$STATE")"
        knulli-settings-set system.telemetry "${telemetry:-1}"
    fi
    rm -f "$STATE"
fi
[ ! -d "$TUNED" ] || python3 "$KIT/choices.py" unreset "$CONF" "$DATA/system/configs" "$TUNED" || say "Note: could not bring back your old emulator settings."
[ ! -f "$CHOICES" ] || python3 "$KIT/choices.py" restore "$CONF" "$CHOICES" || say "Note: could not bring back your old emulator choices."
say "OK: official Knulli is back."
restart
