#!/bin/bash
# The committed rule at the cap: 2,000 characters, every kind, 10 runs at
# normal load (C100), the prompt's field (CP100), and 10 runs with a CPU
# hog on one core (CH100), which this script starts and stops itself.
# Usage: run_ruled.sh OUTDIR (OUTDIR is taken from this folder).
cd "$(dirname "$0")"  # the scripts and the measuring copy (instrument.py) are here
export DISPLAY=:57 DM_PORT=8795
DM_N=100 python3 drive.py "$1" C100 words,long,lines,complex 2000 10 alert 0 600
DM_N=100 python3 drive.py "$1" CP100 words,long,lines,complex 2000 10 prompt 0 600
yes > /dev/null & hog=$!
DM_N=100 python3 drive.py "$1" CH100 words,long,lines,complex 2000 10 alert 0 600
kill "$hog"
