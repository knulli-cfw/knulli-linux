#!/bin/bash
# Raises the CPU limit while a game runs, then puts it back.
# Setting: <system>.cpuboost, or per game, in kHz. 0 = off.
# The kernel still slows the CPU down when it gets too hot.
# Args from the launcher: event system emulator core rom

CPUFREQ="${CPUFREQ:-/sys/devices/system/cpu/cpufreq}"
STATE="${STATE:-/var/run/cpuboost}"

restore() {
    [ -f "$STATE" ] || return 0
    while read -r file old; do
        [ -n "$old" ] && echo "$old" > "$file" 2>/dev/null
    done < "$STATE"
    rm -f "$STATE"
}

boost() {
    local system="$1" game="${2##*/}" target=""
    # chosen in the menus
    [ -n "$game" ] && target="$(knulli-settings-get "${system}[\"${game}\"].cpuboost" 2>/dev/null)"
    [ -z "$target" ] || [ "$target" = "auto" ] && target="$(knulli-settings-get "${system}.cpuboost" 2>/dev/null)"
    if [ -z "$target" ] || [ "$target" = "auto" ]; then
        # our default, unless a maximum speed was picked in the system settings
        [ -z "$(knulli-settings-get system.cpu.maxfreq 2>/dev/null)" ] || return 0
        target="$(knulli-settings-get-master "${system}.cpuboost" 2>/dev/null)"
    fi
    case "$target" in ''|0|*[!0-9]*) return 0 ;; esac

    local p f best cur
    for p in "$CPUFREQ"/policy*; do
        [ -w "$p/scaling_max_freq" ] || continue
        cur="$(cat "$p/scaling_max_freq")"
        best="$cur"
        # the fastest speed this chip offers, up to the target
        for f in $(cat "$p/scaling_available_frequencies" 2>/dev/null); do
            [ "$f" -le "$target" ] && [ "$f" -gt "$best" ] && best="$f"
        done
        [ "$best" = "$cur" ] && continue
        echo "$p/scaling_max_freq $cur" >> "$STATE"
        echo "$best" > "$p/scaling_max_freq" 2>/dev/null
    done
}

case "$1" in
    gameStart) restore; boost "$2" "$5" ;;
    gameStop)  restore ;;
esac
exit 0
