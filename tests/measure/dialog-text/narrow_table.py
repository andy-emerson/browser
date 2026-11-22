#!/usr/bin/env python3
"""Narrow-box re-layout: for each kind/length, the worst main-loop gap after each re-fit
(page 300 wide, 200 wide, then 1000 wide again), over the measured shows. Usage: narrow_table.py OUTDIR LABEL..."""
import json, sys
from pathlib import Path
out = Path(sys.argv[1])
for label in sys.argv[2:]:
    print(f"\n### {label}\n\n| kind | length | shows | box width seen | worst gap, page 300 | page 200 | page 1000 | quiet after (s) |\n|---|---:|---:|---|---:|---:|---:|---:|")
    files = sorted(out.glob(f"{label}-*-*.jsonl"), key=lambda p: (["words","long","lines","complex"].index(p.stem.split("-")[1]), int(p.stem.split("-")[2])))
    for p in files:
        _, kind, n = p.stem.split("-")
        recs = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
        shows = sum(1 for r in recs if r["phase"] == "show" and r["index"] >= 1)
        worst = {}; views = set(); quiet = {}
        for r in recs:
            if r["phase"].startswith("resize"):
                g = max([b - a for a, b in r["gaps"] if b > -0.5], default=0.0)
                worst[r["phase"]] = max(worst.get(r["phase"], 0), g)
                views.add(r["view"][2]); quiet[r["phase"]] = max(quiet.get(r["phase"], 0), r["quiet_from"] - r["window_start"])
        f = lambda k: "-" if k not in worst else (f"{worst[k]:.1f}" if worst[k] < 1000 else f"{worst[k]/1000:.1f} s")
        print(f"| {kind} | {int(n):,} | {shows} | {sorted(views)} | {f('resize0')} | {f('resize1')} | {f('resize2')} | {max(quiet.values(), default=0)/1000:.2f} |")
