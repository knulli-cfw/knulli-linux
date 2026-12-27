#!/bin/bash
# Builds the newer PPSSPP (1.20.4 with our changes) from our fork, for the TrimUI Smart Pro.
#   ./build-newest.sh [out_dir] [jobs]
# Needs docker (dockerd running), ARM64 emulation and internet access for the first run.
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd); O=$(realpath -m "${1:-$H/out-newest}"); J=${2:-3}; K=$H/newest
if [ ! -f "$K/clean/.complete" ]; then
  [ -d "$K/clean/.git" ] || git clone --depth 1 -b knulli-1.20.4 https://github.com/noggy35-eng/ppsspp.git "$K/clean"
  git -C "$K/clean" submodule update --init --depth 1 $(git -C "$K/clean" ls-tree -r HEAD | grep '^160000' | cut -f2 | grep -v 'macOS\|MoltenVK\|pspautotests\|oboe')
  touch "$K/clean/.complete"
fi
docker image inspect ppsspp-a133 >/dev/null 2>&1 || docker build --network host \
  --build-arg http_proxy="${http_proxy:-}" --build-arg https_proxy="${https_proxy:-}" -t ppsspp-a133 "$H/docker"
cp -r "$H"/bench "$H"/*.sh "$H"/*.txt "$H"/hide.map "$H"/toolchain.cmake "$K/"
sed -i 's/= v1.19.3 \]/= v1.20.4 ]/' "$K/finish.sh"
run() { docker run --rm -v "$K:/w" ppsspp-a133 "$@"; }
run rm -rf /w/work; mkdir -p "$K/work/src" "$O"
tar -C "$K/clean" --exclude=.git -cf - . | tar -C "$K/work/src" -xf -
for f in headless-bench-settings headless-newest-exit; do   # these only change the test program
  patch -d "$K/work/src" -p1 -N -s < "$H/patches/bench/$f.patch"
done
sed -i 's/"unknown"/"v1.20.4"/' "$K/work/src/git-version.cmake"
run env PROF=/w/work/prof /w/inner.sh /w/work/src /w/work/b pgogen "$J" PPSSPPHeadless
run bash /w/train.sh /w/work/b /w/work/prof
run env PROF=/w/work/prof /w/inner.sh /w/work/src /w/work/b pgolto "$J" PPSSPPSDL PPSSPPHeadless
run bash /w/finish.sh /w/work/b /w/work/out
# It looks for its data files next to itself.
rm -rf "$O/ppsspp-newest"; mkdir "$O/ppsspp-newest"; cp "$K/work/out/PPSSPP" "$O/ppsspp-newest/"
cp -r "$K/clean/assets" "$O/ppsspp-newest/"; rm -rf "$O/ppsspp-newest/assets/debugger"
echo "done: $O/ppsspp-newest"
