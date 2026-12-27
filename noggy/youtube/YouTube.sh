#!/bin/bash
# Watch YouTube with the console's own video player. Run from Ports.
export YT_HOME="${YT_HOME:-/userdata/system/noggy-youtube}"
cd "$YT_HOME" || exit 1
export HOME="${HOME:-/userdata/system}" PYTHONDONTWRITEBYTECODE=1
exec >"$YT_HOME/log.txt" 2>&1

# The screen saver only looks at buttons, so hold it off while the app is open.
resume() { killall -CONT idlewatcher 2>/dev/null; }
trap resume EXIT
killall -STOP idlewatcher 2>/dev/null

# The menu and the player take turns, so only one of them uses the screen.
# The menu exits with 10 when a video is ready to play.
while python3 app.py menu; [ $? -eq 10 ]; do
    python3 app.py play
done
