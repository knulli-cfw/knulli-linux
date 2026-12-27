#!/bin/bash
# Writes system/noggy/report.txt: what this console is running. Changes nothing.
# Only the settings named below are copied, so no Wi-Fi or account passwords.
ROOT="${ROOT:-}"; DATA="$ROOT/userdata"; KIT="$DATA/system/noggy"; OUT="$KIT/report.txt"
. "$KIT/screen.sh"
CPU="$ROOT/sys/devices/system/cpu/cpufreq"
mkdir -p "$(dirname "$OUT")"
{
    echo "NoGGy report, $(date)"
    echo "Knulli: $(cat "$ROOT/usr/share/knulli/knulli.version" 2>/dev/null)"
    echo "NoGGy: $(cat "$ROOT/usr/share/knulli/noggy.version" 2>/dev/null || echo not installed)"
    echo "Board: $(cat "$ROOT/boot/boot/knulli.board" 2>/dev/null)"
    echo; echo "== Processor"
    for p in "$CPU"/policy*; do
        echo "speeds offered: $(cat "$p/scaling_available_frequencies" 2>/dev/null)"
        echo "limit now: $(cat "$p/scaling_max_freq" 2>/dev/null)   mode: $(cat "$p/scaling_governor" 2>/dev/null)"
    done
    for t in "$ROOT"/sys/class/thermal/thermal_zone*; do echo "$(cat "$t/type" 2>/dev/null): $(cat "$t/temp" 2>/dev/null)"; done
    grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
    echo "chip limit: $(cat "$CPU"/policy0/cpuinfo_max_freq 2>/dev/null)"
    echo; echo "== One minute into the last game"
    cat "$KIT/last-game.txt" 2>/dev/null || echo "no reading yet: play a game for over a minute first"
    echo; echo "== PSP emulator, last game"
    cat "$KIT/psp-speed.txt" 2>/dev/null || echo "no PSP game yet"
    echo; echo "== Graphics chip"
    for g in "$ROOT"/sys/bus/platform/devices/*gpu*/scenectrl/command; do echo "switch: $g $(cat "$g" 2>/dev/null || echo missing)"; done
    cat "$ROOT/sys/kernel/debug/sunxi_gpu/dump" 2>/dev/null
    ls "$ROOT/sys/class/devfreq" 2>/dev/null | sed 's/^/devfreq: /'
    echo; echo "== Wi-Fi"
    iw dev wlan0 get power_save 2>&1
    iw dev wlan0 link 2>/dev/null | grep -E 'freq|signal|bitrate'
    echo "network method: $(cat "$ROOT/proc/sys/net/ipv4/tcp_congestion_control" 2>/dev/null)"
    echo; echo "== Running now"
    echo "on for $(cut -d. -f1 "$ROOT/proc/uptime" 2>/dev/null) seconds"
    echo "extra services: $(knulli-settings-get system.services 2>/dev/null)"
    echo "most memory (kB):"
    grep -H VmRSS "$ROOT"/proc/[0-9]*/status 2>/dev/null | while IFS=: read -r f _ kb; do echo "${kb% kB} $(cat "${f%status}comm" 2>/dev/null)"; done | sort -rn | head -12
    echo; echo "== Emulator settings picked in the menus"
    grep -E '^(global|dreamcast|naomi|naomi2|atomiswave|n64|psx|psp)(\[.*\])?\.(emulator|core|powermode|cpuboost|gpuboost|video|ratio|shaderset|audio_latency|flycast_|reicast_|parallel-n64-|pcsx_rearmed_|psp_)[A-Za-z0-9_-]*=|^system\.cpu\.' "$DATA/system/knulli.conf" 2>/dev/null
    echo; echo "== Flycast settings"
    awk '/^\[/{ok=!/^\[(achievements|network)\]/} ok' "$DATA/system/configs/flycast/emu.cfg" 2>/dev/null
} > "$OUT"
sync

# The short version for the screen.
SHOW="$KIT/report-short.txt"
{
    sed -n '2,/^limit now/p' "$OUT" | grep -v '^$'
    grep -E '^(cpu:|gpu held|Power save|no reading)' "$OUT"
    grep -E '\.(emulator|core|cpuboost|maxfreq)=' "$OUT"
    echo "OK: the full report is in system/noggy/report.txt"
} > "$SHOW"
screen_start "NoGGy Report" "$SHOW"
screen_end back
