#!/bin/bash
# run.sh <build dir> <prx> [sim] -> COUNT lines   (in container, /w)
Q=/w/qemu/qemu-8.2.2/b/qemu-aarch64; export HOME=/tmp PPSSPP_BENCH=1; b=$1; p=$2; sim=${3:-1}
export COUNT_OUT=/tmp/c.txt
timeout 900 $Q -plugin /w/bench/count.so,sim=$sim,top=${TOP:-0} -E LD_PRELOAD=/w/bench/stub-arm.so $b/PPSSPPHeadless --graphics=gles --timeout=800 $p 2>&1 | grep -v "numExt\|glCopyIm"
cat /tmp/c.txt
