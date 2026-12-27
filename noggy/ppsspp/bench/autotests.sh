#!/bin/bash
# autotests.sh <build dir> <out>  : run pspautotests one by one under qemu, list pass/fail  Keep P=1: parallel runs overwrite each other's files.
Q=/w/qemu/qemu-8.2.2/b/qemu-aarch64; export HOME=/tmp Q B=$1; cd /w/clean/pspautotests/tests
one() { r=$(timeout 25 $Q -E LD_PRELOAD=/w/bench/stub-arm.so $B/PPSSPPHeadless --timeout=15 -c "$1" 2>&1 | grep -c "passed!"); echo "$1 $r"; }
export -f one
find cpu hle threads gpu audio string sysmem rtc intr power display ctrl dmac font io loader umd utility video misc mstick kirk hash jpeg me modules malloc net libs -name '*.prx' | sort | xargs -P ${P:-1} -I{} bash -c 'one {}' | sort > $2
awk '{n++; p+=$2} END {print p" of "n" pass"}' $2
