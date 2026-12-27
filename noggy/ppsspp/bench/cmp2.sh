#!/bin/bash
# cmp.sh <variant>... : per-frame cost = (60-frame run - 4-frame run)/56, median of N runs
cd /w; for v in "$@"; do for i in 1 2 3; do for p in 4 60; do bash bench/run.sh /w/b/$v bench/psp2/bench$p.prx > /tmp/o.$p.$i; done; done
python3 - $v <<'P'
import re,sys,statistics as S
def rd(p,i):
    d={};ok=''
    for l in open(f'/tmp/o.{p}.{i}'):
        if l.startswith('a133'): ok=l.split('cpu')[1].strip()
        m=re.match(r'COUNT (\w+)\s+insn\s+(\d+) mem\s+(\d+) l1i_miss\s+(\d+) l1d_miss\s+(\d+) l2_miss\s+(\d+)',l)
        if m: d[m[1]]=[int(x) for x in m.groups()[1:]]
        if l.startswith('THREAD 0 '): d['main']=[int(l.split()[3])]
    return d,ok
r=[(rd(4,i),rd(60,i)) for i in (1,2,3)]
med=lambda k,j:S.median((b[0][k][j]-a[0][k][j])/56/1000 for a,b in r)
print(f"{sys.argv[1]:7s} per frame (k): exe insn {med('exe',0):7.0f} (emu thread {med('main',0):6.0f}) mem {med('exe',1):6.0f} L1I miss {med('exe',2):6.1f} L1D miss {med('exe',3):5.1f} L2 miss {med('exe',4):5.1f} | jit insn {med('jit',0):6.0f} | libs {med('libs',0):4.0f} | {r[0][1][1]}")
P
done
