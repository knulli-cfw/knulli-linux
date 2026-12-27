#!/bin/sh
# threads.sh [process name] [seconds]     (default: PPSSPP 5)
# Shows how busy each thread of a process is, how long it waited for the card,
# and how much was read, over a few seconds. Needs only /proc and busybox.
#   CPU%  share of ONE core (100 = that thread is using a whole core)
#   WAIT% ready to run but no core was free
#   DISK% waiting for the card (needs delay accounting in the kernel, else "-")
#   D%    how often the thread was seen in state D (stuck in a read) by sampling
#   SW/s  times per second it went to sleep, CORE the core it was last on
NAME=${1:-PPSSPP}
SECS=${2:-5}
case $SECS in ''|*[!0-9]*|0) echo "seconds must be a whole number above 0" >&2; exit 1;; esac

# Exact name first, then the same name with something after it (PPSSPPSDL). Busiest match wins.
PID=; BEST=-1
for pat in "$NAME" "$NAME*"; do
	for d in /proc/[0-9]*; do
		[ "${d#/proc/}" = "$$" ] && continue
		c=; read -r c 2>/dev/null < "$d/comm" || continue
		case $c in $pat) ;; *) continue;; esac
		s=; read -r s 2>/dev/null < "$d/stat" || continue
		set -- ${s##*) }
		t=$((${12} + ${13}))
		[ "$t" -gt "$BEST" ] && { BEST=$t; PID=${d#/proc/}; }
	done
	[ -n "$PID" ] && break
done
[ -n "$PID" ] || { echo "No process called $NAME is running" >&2; exit 1; }

TMP=$(mktemp -d /tmp/threads.XXXXXX) || exit 1
trap 'rm -rf "$TMP"' EXIT
trap 'exit 1' INT TERM PIPE
# This tool must not take time from the game it measures.
renice -n 19 -p $$ >/dev/null 2>&1

# One line per thread: tid user+sys blkio core run_ns wait_ns switches name
snap() {
	read -r up _ < /proc/uptime
	echo "T $up"
	while read -r k v _; do
		case $k in read_bytes:|rchar:) echo "I $k $v";; esac
	done 2>/dev/null < "/proc/$PID/io"
	while read -r k a b c e f _; do
		case $k in cpu*) echo "C $k $a $b $c $e $f";; esac
	done < /proc/stat
	for t in /proc/"$PID"/task/[0-9]*; do
		s=; read -r s 2>/dev/null < "$t/stat" || continue
		n=${s#*(}; n=${n%)*}
		set -- ${s##*) }
		cpu=$((${12} + ${13})); core=${37}; blk=${40:-0}
		r=0; w=0
		read -r r w _ 2>/dev/null < "$t/schedstat"
		sw=0
		while read -r k v _; do
			case $k in voluntary_ctxt_switches:) sw=$v;; esac
		done 2>/dev/null < "$t/status"
		echo "P ${t##*/} $cpu $blk $core ${r:-0} ${w:-0} $sw $n"
	done
}

snap > "$TMP/a"
# Sample thread states twice a second while waiting. Each round opens one file per thread, so don't do it more often.
i=0; N=$((SECS * 2))
step=0.5; sleep 0.5 2>/dev/null || { step=1; N=$SECS; }
while [ $i -lt $N ]; do
	for t in /proc/"$PID"/task/[0-9]*; do
		s=; read -r s 2>/dev/null < "$t/stat" || continue
		s=${s##*) }
		echo "S ${t##*/} ${s%% *}"
	done
	i=$((i + 1))
	sleep $step
done > "$TMP/s"
snap > "$TMP/b"
[ -d "/proc/$PID" ] || { echo "The process ended while measuring" >&2; exit 1; }

DA=0
[ -r /proc/sys/kernel/task_delayacct ] && read -r DA < /proc/sys/kernel/task_delayacct
[ -r /proc/sys/kernel/task_delayacct ] || DA=unknown
HZ=$(getconf CLK_TCK 2>/dev/null); [ -n "$HZ" ] || HZ=100

echo "$NAME, pid $PID"
awk -v hz="$HZ" -v da="$DA" -v out="$TMP/rows" '
BEGIN { n = 0; nc = 0 }
FNR == 1 { file++ }
$1 == "S" { seen[$2]++; if ($3 == "D") dstate[$2]++; next }
$1 == "T" { up[file] = $2; next }
$1 == "I" { io[file, $2] = $3; haveio = 1; next }
$1 == "C" { busy[file, $2] = $3 + $4 + $5; idle[file, $2] = $6; iow[file, $2] = $7; if (file == 2) cores[nc++] = $2; next }
$1 == "P" && file == 1 { cpu[$2] = $3; blk[$2] = $4; run[$2] = $6; wait[$2] = $7; sw[$2] = $8; next }
$1 == "P" {
	name = $9; for (i = 10; i <= NF; i++) name = name " " $i
	tid[n] = $2; nm[n] = name; core[n] = $5
	c[n] = $3 - cpu[$2]; b[n] = $4 - blk[$2]; r[n] = $6 - run[$2]; w[n] = $7 - wait[$2]; s[n] = $8 - sw[$2]
	if ($4 > 0) anyblk = 1
	if ($6 > 0) sched = 1
	n++
}
END {
	el = up[2] - up[1]; if (el <= 0) el = 1
	for (i = 0; i < n; i++) {
		# schedstat is exact, the tick counts are the fallback.
		p = sched ? r[i] / 1e7 / el : c[i] * 100 / hz / el
		wt = sched ? sprintf("%.1f", w[i] / 1e7 / el) : "-"
		dk = (anyblk || da == 1) ? sprintf("%.1f", b[i] * 100 / hz / el) : "-"
		ds = seen[tid[i]] ? dstate[tid[i]] * 100 / seen[tid[i]] : 0
		tot += p
		printf "%7.1f %6s %6s %5.0f %7.0f %4d %6d  %s\n", p, wt, dk, ds, s[i] / el, core[i], tid[i], nm[i] > out
	}
	printf "Measured %.1f s. All threads together: %.0f%% of one core\n", el, tot
	line = "Whole console, busy:"
	for (i = 0; i < nc; i++) {
		k = cores[i]; if (k == "cpu") continue
		bz = busy[2, k] - busy[1, k]; id = idle[2, k] - idle[1, k] + iow[2, k] - iow[1, k]
		if (bz + id > 0) line = line sprintf("  %s %.0f%%", k, bz * 100 / (bz + id))
	}
	print line
	if (haveio)
		printf "Read from card: %.2f MB (%.2f MB/s). Read by the program, cached or not: %.2f MB\n", (io[2, "read_bytes:"] - io[1, "read_bytes:"]) / 1048576, (io[2, "read_bytes:"] - io[1, "read_bytes:"]) / 1048576 / el, (io[2, "rchar:"] - io[1, "rchar:"]) / 1048576
	else
		print "Read from card: not available (run as root)"
}' "$TMP/a" "$TMP/b" "$TMP/s"
echo
echo "   CPU%  WAIT%  DISK%    D%    SW/s CORE    TID  THREAD"
sort -rn "$TMP/rows" | head -n 25
echo
echo "PPSSPP threads: EmuThread = game CPU + display lists, PPSSPP = OpenGL render thread, IO = card reads,"
echo "SAS/SDLAudio = sound, PoolW = helpers. Near 100% on one of the first two = that is the limit."
