#!/bin/bash
cd "$(dirname "$0")"  # the scripts and the measuring copy (instrument.py) are here
export DISPLAY=:57 DM_PORT=8795
L=1000,2000,5000,10000,20000,50000,100000,200000,500000,1000000,10000000
# Outlier cells again, 10 runs each.
DM_N=50 python3 drive.py rerun N50 lines 2000 10 alert 0 600
DM_N=200 python3 drive.py rerun N200 complex 5000 10 alert 0 600
DM_N=200 python3 drive.py rerun N200 long 50000,100000 10 alert 0 600
# Re-layout: window to 1000x700, 400x600 (the narrower box), 1400x900.
for n in 50 100 200; do
  DM_N=$n python3 drive.py resize R$n words,long,lines,complex 2000,10000,100000,1000000 2 alert 1 600
done
# The prompt's field: the default text is not broken (message empty).
DM_N=100 python3 drive.py prompt P100 words,long,complex 1000,2000,5000,10000 5 prompt 0 600
DM_N=0 python3 drive.py prompt P0 words,long,complex 1000,2000,5000,10000 5 prompt 0 600
# One pass with a CPU hog on one of the two cores.
yes > /dev/null & echo $! > hog.pid
for n in 50 100 200; do
  DM_N=$n python3 drive.py hog H$n words,long,lines,complex $L 5 alert 0 600
done
kill $(cat hog.pid)
echo ALLDONE
