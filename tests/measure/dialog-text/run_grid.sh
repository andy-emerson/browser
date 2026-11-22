#!/bin/bash
# The grid: each N, every kind, every length, five runs. Usage: run_grid.sh OUTDIR PREFIX
cd "$(dirname "$0")"  # the scripts and the measuring copy (instrument.py) are here
export DISPLAY=:57 DM_PORT=8795
for n in 50 100 200; do
  DM_N=$n python3 drive.py "$1" "$2$n" words,long,lines,complex 1000,2000,5000,10000,20000,50000,100000,200000,500000,1000000,10000000 5 alert 0 600
done
