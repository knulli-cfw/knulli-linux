#!/bin/bash
# While a game runs: raises the CPU limit and holds the graphics chip at its normal
# top speed. Puts both back afterwards.
# Settings, per system or per game:
#   <system>.cpuboost  in kHz, 0 = off
#   <system>.gpuboost  1 = on, 0 = off
# The kernel still slows the CPU down when it gets too hot.
# Args from the launcher: event system emulator core rom

CPUFREQ="${CPUFREQ:-/sys/devices/system/cpu/cpufreq}"
# The PowerVR driver's own switch: 1 holds the top speed of its table, 0 is automatic.
GPUCTL="${GPUCTL:-/sys/bus/platform/devices/*gpu*/scenectrl/command}"
GPUINFO="${GPUINFO:-/sys/kernel/debug/sunxi_gpu/dump}"
THERMAL="${THERMAL:-/sys/class/thermal}"
STATE="${STATE:-/var/run/cpuboost}"
KIT="${KIT:-/userdata/system/noggy}"
PSPINI="${PSPINI:-/userdata/system/configs/ppsspp/PSP/SYSTEM/ppsspp.ini}"

restore() {
    [ -f "$STATE" ] || return 0
    while read -r file old; do
        [ -n "$old" ] && echo "$old" > "$file" 2>/dev/null
    done < "$STATE"
    rm -f "$STATE"
}

picked() { # <system> <game> <setting>: what was chosen in the menus, if anything
    local v=""
    [ -n "$2" ] && v="$(knulli-settings-get "$1[\"$2\"].$3" 2>/dev/null)"
    [ -z "$v" ] || [ "$v" = "auto" ] && v="$(knulli-settings-get "$1.$3" 2>/dev/null)"
    [ "$v" = "auto" ] || echo "$v"
}

boost_cpu() {
    local target p f best cur
    target="$(picked "$1" "$2" cpuboost)"
    if [ -z "$target" ]; then
        # our default, unless a maximum speed was picked in the system settings
        [ -z "$(knulli-settings-get system.cpu.maxfreq 2>/dev/null)" ] || return 0
        target="$(knulli-settings-get-master "$1.cpuboost" 2>/dev/null)"
    fi
    case "$target" in ''|0|*[!0-9]*) return 0 ;; esac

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

boost_gpu() {
    local want f
    want="$(picked "$1" "$2" gpuboost)"
    [ -n "$want" ] || want="$(knulli-settings-get-master "$1.gpuboost" 2>/dev/null)"
    [ "$want" = 1 ] || return 0
    for f in $GPUCTL; do
        [ -w "$f" ] || continue
        echo "$f 0" >> "$STATE"
        echo 1 > "$f" 2>/dev/null
    done
}

# One reading a minute into the game, for NoGGy Report. Overwritten by the next game.
reading() { # <system> <emulator> <core>
    local p t
    sleep "${WAIT:-60}"
    {
        echo "$1, $2 $3, $(date)"
        for p in "$CPUFREQ"/policy*; do
            echo "cpu: now $(cat "$p/scaling_cur_freq" 2>/dev/null), limit $(cat "$p/scaling_max_freq" 2>/dev/null), chip limit $(cat "$p/cpuinfo_max_freq" 2>/dev/null), $(cat "$p/scaling_governor" 2>/dev/null)"
        done
        for p in $GPUCTL; do echo "gpu held at top speed: $(cat "$p" 2>/dev/null || echo 'no switch')"; done
        tr -s '\n' ' ' < "$GPUINFO" 2>/dev/null; echo
        for t in "$THERMAL"/thermal_zone*; do echo "$(cat "$t/type" 2>/dev/null): $(cat "$t/temp" 2>/dev/null)"; done
        for t in "$THERMAL"/cooling_device*; do echo "slowed for heat, $(cat "$t/type" 2>/dev/null): $(cat "$t/cur_state" 2>/dev/null) of $(cat "$t/max_state" 2>/dev/null)"; done
        grep MemAvailable /proc/meminfo
    } > "$KIT/last-game.txt"
    [ "$2" = ppsspp ] && [ -f "$KIT/threads.sh" ] && psp_log
}

# What limits a PSP game: a 5 second look at each part of the emulator, twice a minute for an hour.
psp_log() {
    local i=0
    grep -E '^(CPUCore|CPUSpeed|CPUSpeedAutoMin|FrameSkip|InternalResolution) ' "$PSPINI" > "$KIT/psp-speed.txt" 2>/dev/null
    while [ $i -lt 120 ]; do
        echo "== $(date +%T)  $(cat "$CPUFREQ"/policy0/scaling_cur_freq 2>/dev/null) kHz, $(cat "$THERMAL"/thermal_zone0/temp 2>/dev/null)"
        sh "$KIT/threads.sh" PPSSPP 5 2>&1 | grep -E '^(Measured|Whole|Read|  *CPU%|  *[0-9.]+ .*(Emu|PPSSPP|IO|SAS|Audio))' | head -9
        i=$((i + 1)); sleep "${PSPWAIT:-25}"
    done >> "$KIT/psp-speed.txt"
}

stop_reading() {
    [ -f "$STATE.reading" ] || return 0
    kill "$(cat "$STATE.reading")" 2>/dev/null
    rm -f "$STATE.reading"
}

case "$1" in
    gameStart)
        stop_reading; restore
        boost_cpu "$2" "${5##*/}"
        boost_gpu "$2" "${5##*/}"
        if [ -d "$KIT" ] && [ "$2" != ports ]; then
            reading "$2" "$3" "$4" </dev/null >/dev/null 2>&1 &
            echo $! > "$STATE.reading"
        fi ;;
    gameStop) stop_reading; restore ;;
esac
exit 0
