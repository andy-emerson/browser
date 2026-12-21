#!/bin/bash
# p4-linux-build.sh: a clean debug build of the probe in a fresh target folder (crates already
# downloaded), then a rebuild after touching main.rs; times both; deletes the folder.
export CEF_PATH=/home/claude/cef-dl/cef_linux_x86_64 CARGO_TARGET_DIR=/home/claude/cef-probe-run/target-clean
rm -rf $CARGO_TARGET_DIR
cd /home/claude/cef-probe/probe
echo "commit $(git rev-parse --short HEAD), $(date -Is), $(nproc) CPUs, cargo build -j 2"
s=$(date +%s.%N); cargo build -j 2 2>&1 | tail -1; echo "clean build: $(echo "$(date +%s.%N) - $s" | bc | cut -c1-5) s"
touch src/main.rs
s=$(date +%s.%N); cargo build -j 2 2>&1 | tail -1; echo "after touching main.rs: $(echo "$(date +%s.%N) - $s" | bc | cut -c1-5) s"
rm -rf $CARGO_TARGET_DIR
