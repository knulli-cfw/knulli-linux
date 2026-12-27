#!/bin/bash
# finish.sh <build> <out>: strip, list needs, check them against the console, smoke test
set -e
B=$1 O=$2; mkdir -p $O; X=aarch64-linux-gnu-
${X}strip -s -o $O/PPSSPP $B/PPSSPPSDL; ${X}strip -s -o $O/PPSSPPHeadless $B/PPSSPPHeadless
{ echo "Libraries:"; ${X}readelf -d $O/PPSSPP | sed -n 's/.*NEEDED.*\[\(.*\)\]/  \1/p'
  echo "Symbol versions:"; ${X}readelf -V $O/PPSSPP | grep -o 'Name: [A-Za-z0-9_.]*' | sed 's/Name: /  /' | sort -uV; } > $O/needs.txt
max() { grep -o "^  $1_[0-9.]*" $O/needs.txt | sed "s/.*_//" | sort -V | tail -1; }
ok() { [ -z "$1" ] || [ "$(printf '%s\n' $1 $2 | sort -V | tail -1)" = $2 ] || { echo "TOO NEW: $3 $1 > console $2"; exit 1; }; }
ok "$(max GLIBC)" 2.40 GLIBC; ok "$(max GLIBCXX)" 3.4.32 GLIBCXX; ok "$(max CXXABI)" 1.3.14 CXXABI
# every GL call must exist in the console's PowerVR driver, and none may be exported by us
${X}nm -D --undefined-only $B/PPSSPPSDL | awk '{print $2}' | sed 's/@.*//' | grep '^e\?gl' | sort -u > /tmp/gl
miss=$(comm -23 /tmp/gl /w/console-gl-symbols.txt); [ -z "$miss" ] || { echo "GL functions missing on the console: $miss"; exit 1; }
! ${X}nm -D --defined-only $B/PPSSPPSDL | grep ' gl[A-Z]' || { echo "GL names leak out of the binary"; exit 1; }
[ "$(qemu-aarch64 -L / $O/PPSSPP --version)" = v1.19.3 ] || { echo "does not start"; exit 1; }
r=$(HOME=/tmp qemu-aarch64 -L / $O/PPSSPPHeadless --timeout=300 /w/bench/psp/bench4.prx); echo "$r"
grep -q "cpu=52e35ca5" <<<"$r" || { echo "test program gave a wrong result"; exit 1; }
