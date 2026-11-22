#!/bin/bash
# The record's spot figures at 2,000 characters, 5 runs each: before the
# fix (DM_N=0: nothing broken; label base, one long word) and after it
# (DM_N=100; label S100, one long word and prose; and T100, the same once
# the one-minute load average is under 0.6).
# Usage: run_spot.sh OUTDIR (OUTDIR is taken from this folder).
cd "$(dirname "$0")"  # the scripts and the measuring copy (instrument.py) are here
export DISPLAY=:57 DM_PORT=8795
DM_N=0 python3 drive.py "$1" base long 2000 5 alert 0 600
DM_N=100 python3 drive.py "$1" S100 long,words 2000 5 alert 0 600
until awk '{exit !($1 < 0.6)}' /proc/loadavg; do sleep 5; done
DM_N=100 python3 drive.py "$1" T100 long,words 2000 5 alert 0 600
