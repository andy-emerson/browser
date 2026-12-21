#!/bin/bash
# p2-hostblock.sh <block|open> <flip_s> <quit_s>: can a host the browser contacts by itself be
# blocked or unblocked while it runs? The probe on about:blank, fresh profile, no --proxy-server:
# the global preference `proxy` points at the refusing logproxy on 127.0.0.1:8888 (started here),
# with update.googleapis.com sent to refused port 9 by a PAC script while blocked; it flips once.
# Writes probe/out/p2-hostblock-<start>.log (probe), -proxy.log, -netlog.txt.
S=$1; F=$2; Q=$3
OUT=/home/claude/cef-probe/probe/out; RUN=/home/claude/cef-probe-run/hb
mkdir -p $RUN; rm -rf $RUN/root; : > $RUN/proxy.log
python3 -I /home/claude/cef-probe/probe/tools/logproxy.py 8888 $RUN/proxy.log & P=$!
sleep 1; cd /home/claude/cef-probe/target/debug
CMD=(./probe --url=about:blank --root=$RUN/root --proxy-plan=$S,$F --quit-after=$Q --log-net-log=$RUN/netlog-$S.json)
echo "# $(git -C /home/claude/cef-probe rev-parse --short HEAD) $(date -Is) ${CMD[*]}" > $OUT/p2-hostblock-$S.log
env -u HTTPS_PROXY -u HTTP_PROXY -u https_proxy -u http_proxy -u NO_PROXY -u no_proxy DISPLAY=:97 \
  timeout $((Q+40)) "${CMD[@]}" 2>&1 | grep -a 'proxy_plan\|shutdown done\|initialized' >> $OUT/p2-hostblock-$S.log
kill $P; cp $RUN/proxy.log $OUT/p2-hostblock-$S-proxy.log
python3 -I /home/claude/cef-probe/probe/tools/p2-netlog-updater.py $RUN/netlog-$S.json > $OUT/p2-hostblock-$S-netlog.txt
cat $OUT/p2-hostblock-$S.log $OUT/p2-hostblock-$S-proxy.log $OUT/p2-hostblock-$S-netlog.txt
