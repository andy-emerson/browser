#!/bin/bash
# p3-sizes.sh: P3 on Linux. Release build, the runnable bundle as shipped, stripped, en-US only;
# installed and compressed sizes (MB = 10^6 bytes); a launch of the smallest one. Cleans up after.
set -e
export CEF_PATH=/home/claude/cef-dl/cef_linux_x86_64 CARGO_TARGET_DIR=/home/claude/cef-probe/target
W=/home/claude/cef-probe-run/p3; rm -rf $W; mkdir -p $W
mb() { awk '{printf "%.1f MB", $1/1e6}'; }
echo "distribution archive: $(stat -c %s /home/claude/cef-dl/cef_binary_156.0.31+*_linux64_minimal.tar.bz2 | mb)"
echo "distribution unpacked (one copy): $(du -sb $CEF_PATH | cut -f1 | mb)"
(cd /home/claude/cef-probe/probe && cargo build --release -j 2 2>&1 | tail -1)
R=$CARGO_TARGET_DIR/release
B=$W/probe; mkdir -p $B
cp -r $R/probe $R/libcef.so $R/libvk_swiftshader.so $R/libvulkan.so.1 $R/vk_swiftshader_icd.json $R/v8_context_snapshot.bin $R/icudtl.dat $R/*.pak $R/locales $B/
strip $B/probe
echo "probe binary (release, stripped): $(stat -c %s $B/probe | mb)"
echo "libcef.so as shipped: $(stat -c %s $B/libcef.so | mb)"
echo "bundle as shipped, installed: $(du -sb $B | cut -f1 | mb)"
strip --strip-unneeded $B/libcef.so
echo "libcef.so stripped: $(stat -c %s $B/libcef.so | mb)"
echo "bundle stripped, installed: $(du -sb $B | cut -f1 | mb)"
echo "  tar.gz: $(tar -C $W -cf - probe | gzip -6 | wc -c | mb)   tar.xz: $(tar -C $W -cf - probe | xz -6 -T1 | wc -c | mb)"
find $B/locales -type f ! -name 'en-US*' -delete
echo "bundle stripped, en-US only, installed: $(du -sb $B | cut -f1 | mb)"
echo "  tar.gz: $(tar -C $W -cf - probe | gzip -6 | wc -c | mb)   tar.xz: $(tar -C $W -cf - probe | xz -6 -T1 | wc -c | mb)"
cd $B
env -u HTTPS_PROXY -u HTTP_PROXY -u https_proxy -u http_proxy DISPLAY=:99 timeout 30 ./probe --root=$W/root --url='data:text/html,<h1>stripped bundle</h1>' --quit-after=6 > $W/run.log 2>&1 || true
echo "launch of the en-US stripped bundle: $(grep -E 'load_end|shutdown done' $W/run.log | tr '\n' ' ')"
rm -rf $W $R/libcef.so
