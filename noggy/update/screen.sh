# Shows a script's progress on the console's screen. The script works the same without it.
SCREEN=""

# screen_start <title> <text file to follow>
screen_start() {
    [ -z "$NO_SCREEN" ] || return 0
    SCREEN_DONE="$(mktemp -u /tmp/noggy-done.XXXXXX)"
    python3 "$KIT/screen.py" "$1" "$2" "$SCREEN_DONE" >"$KIT/screen-log.txt" 2>&1 &
    SCREEN=$!
}

# screen_end <restart|back>: show the ending until a button is pressed or time runs out
screen_end() {
    [ -n "$SCREEN" ] || return 0
    echo "$1" > "$SCREEN_DONE"
    local i=0
    while kill -0 "$SCREEN" 2>/dev/null && [ $i -lt 320 ]; do sleep 1; i=$((i + 1)); done
    kill "$SCREEN" 2>/dev/null
    rm -f "$SCREEN_DONE"; SCREEN=""
}
