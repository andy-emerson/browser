#!/bin/bash
# p8-run.sh <name> [switches...]: the probe on about:blank for 125 s (it quits itself in order,
# --quit-after=125), fresh profile (KEEP_ROOT=1 keeps the one from the run before), through the
# refusing proxy on 127.0.0.1:8888 (logproxy.py, started separately), under strace, with a net log.
# Writes probe/out/p8-<name>.log (first line: the exact command), -proxy.log, -direct.txt, -netlog.txt.
N=$1; shift
OUT=/home/claude/cef-probe/probe/out
RUN=/home/claude/cef-probe-run
[ -n "$KEEP_ROOT" ] || rm -rf $RUN/root; : > $RUN/proxy.log
cd /home/claude/cef-probe/target/debug
CMD=(./probe --url=about:blank --proxy-server=http://127.0.0.1:8888 --quit-after=125 --log-net-log=$RUN/netlog-$N.json "$@")
echo "# $(git -C /home/claude/cef-probe rev-parse --short HEAD) $(date -Is) KEEP_ROOT=${KEEP_ROOT:-} ${CMD[*]}" > $OUT/p8-$N.log
env -u HTTPS_PROXY -u HTTP_PROXY -u https_proxy -u http_proxy -u NO_PROXY -u no_proxy DISPLAY=:99 \
  strace -f -qq -s 128 -e trace=connect,sendto -e signal=none -o $RUN/p8-$N.strace "${CMD[@]}" >> $OUT/p8-$N.log 2>&1 &
S=$!
for i in $(seq 1 280); do kill -0 $S 2>/dev/null || break; sleep 0.5; done
pkill -f 'probe --url=about:blank'; sleep 1; pkill strace
cp $RUN/proxy.log $OUT/p8-$N-proxy.log
python3 -I /home/claude/cef-probe/probe/tools/p8-strace.py $RUN/p8-$N.strace > $OUT/p8-$N-direct.txt
python3 -I /home/claude/cef-probe/probe/tools/netlog-hosts.py $RUN/netlog-$N.json > $OUT/p8-$N-netlog.txt
echo "== $N $*"; cut -f2,3 $OUT/p8-$N-proxy.log | sed 's/?.*//' | sort | uniq -c; cat $OUT/p8-$N-direct.txt $OUT/p8-$N-netlog.txt; grep "shutdown done" $OUT/p8-$N.log
