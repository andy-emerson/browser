#!/bin/bash
cd /home/claude/scratchpad/dialogtext
export DISPLAY=:57 DM_PORT=8795
for n in 50 100 200 0; do
  DM_N=$n python3 drive.py narrow W$n words,long,lines,complex 2000,10000,100000,1000000 2 alert 2 600
done
echo ALLDONE
