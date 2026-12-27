#!/bin/bash
# train.sh <instrumented build> <profile out>: run the synthetic game under qemu-aarch64
set -e
B=$1; T=/tmp/train; mkdir -p $T $2; export HOME=/tmp PPSSPP_BENCH=1
aarch64-linux-gnu-gcc-13 -w -O2 -shared -fPIC -o $T/stub.so /w/bench/stub.c
out=$(qemu-aarch64 -L / -E LD_PRELOAD=$T/stub.so $B/PPSSPPHeadless --graphics=gles --timeout=1200 /w/bench/psp/bench60.prx)
echo "$out"; grep -q "a133bench frames=60" <<<"$out"
rm -f $2/*glslang* $2/*SPIRV*   # not speed relevant, and once upset the compiler
echo "profiles: $(ls $2 | wc -l)"
