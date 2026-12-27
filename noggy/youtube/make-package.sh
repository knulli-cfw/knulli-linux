#!/bin/bash
# Builds the YouTube download.   make-package.sh <output.zip>
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); OUT=$(realpath -m "$1"); W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
A=$W/system/noggy-youtube; mkdir -p "$A/wheels" "$W/roms/ports"
cp "$HERE/YouTube.sh" "$W/roms/ports/"; cp "$HERE/app.py" "$HERE/tube.py" "$A/"; cp "$HERE/YOUTUBE READ ME.txt" "$W/"
cp "$HERE/../../package/themes/es-theme-noggy-xp/theme/fonts/DejaVuSansCondensed.ttf" "$A/font.ttf"
pip download -q --no-deps --only-binary=:all: -d "$A/wheels" yt-dlp==2026.12.12 yt-dlp-ejs==0.9.0 certifi==2026.11.20 PySDL2==0.9.17
rm -f "$OUT"; (cd "$W" && zip -qr -9 "$OUT" .); ls -l "$OUT"
