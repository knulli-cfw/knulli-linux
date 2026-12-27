#!/bin/bash
# Rebuilds PPSSPP v1.19.3 for the TrimUI Smart Pro (Knulli, A133) from a clean clone.
#   ./build.sh [-p extra_patch_dir] [-o out_dir] [-v variant] [-j jobs]
# extra_patch_dir: *.patch files (-p1), applied in name order after the Batocera and Knulli ones.
# variant: stock | o2s | pgolto ... (see inner.sh). pgo* variants train under qemu first.
# Needs docker (dockerd running) and internet access for the first run.
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd)
P=""; O=$H/out; V=${DEFAULT_VARIANT:-pgolto}; J=3
while getopts p:o:v:j: a; do case $a in p) P=$(realpath "$OPTARG");; o) O=$(realpath -m "$OPTARG");; v) V=$OPTARG;; j) J=$OPTARG;; *) exit 2;; esac; done
REV=e49c0bd8836a8a8f678565357773386f1174d3f5   # tag v1.19.3
SUB="ffmpeg ext/armips ext/glslang ext/SPIRV-Cross ext/discord-rpc ext/rapidjson ext/miniupnp ext/zstd assets/debugger ext/cpu_features ext/rcheevos ext/naett ext/libchdr ext/libadrenotools ext/lua ext/OpenXR-SDK libretro/libretro-common"

if [ ! -f "$H/clean/.complete" ]; then
  [ -d "$H/clean/.git" ] || git clone --depth 1 -b v1.19.3 https://github.com/hrydgard/ppsspp.git "$H/clean"
  git -C "$H/clean" submodule update --init --depth 1 $SUB
  git -C "$H/clean/ext/armips" submodule update --init --depth 1
  touch "$H/clean/.complete"
fi
[ "$(git -C "$H/clean" rev-parse HEAD)" = $REV ] || { echo "clean/ is not v1.19.3"; exit 1; }
docker image inspect ppsspp-a133 >/dev/null 2>&1 || docker build --network host \
  --build-arg http_proxy="${http_proxy:-}" --build-arg https_proxy="${https_proxy:-}" -t ppsspp-a133 "$H/docker"

W=$H/work; docker run --rm -v "$H:/w" ppsspp-a133 rm -rf /w/work; mkdir -p "$W/src" "$O"
tar -C "$H/clean" --exclude=./.git --exclude=./pspautotests -cf - . | tar -C "$W/src" -xf -
cd "$W/src"
apply() { echo "patch: $1"; patch -p1 -E -t -N --no-backup-if-mismatch < "$1" || { echo "FAILED: $1"; exit 1; }; }
for f in "$H"/patches/base/*.patch; do apply "$f"; done
[ -z "$P" ] || for f in "$P"/*.patch; do [ -e "$f" ] || continue; apply "$f"; done
apply "$H/patches/bench/headless-bench-settings.patch"   # only changes the test program, and only with PPSSPP_BENCH=1
sed -i 's/"unknown"/"v1.19.3"/' git-version.cmake
cd "$H"

run() { docker run --rm -v "$H:/w" ppsspp-a133 "$@"; }
if [[ $V == pgo* ]]; then
  run env PROF=/w/work/prof /w/inner.sh /w/work/src /w/work/b pgogen "$J" PPSSPPHeadless
  run bash /w/train.sh /w/work/b /w/work/prof
fi
run env PROF=/w/work/prof /w/inner.sh /w/work/src /w/work/b "$V" "$J" PPSSPPSDL PPSSPPHeadless
run bash /w/finish.sh /w/work/b /w/work/out
cp -f "$W"/out/* "$O/"
echo "done: $O/PPSSPP"; cat "$O/needs.txt"
