#!/usr/bin/env python3
"""Final tables. Usage: table.py OUTDIR LABEL
stall  = longest main-loop gap from the signal until the dialog is drawn (+20 ms)
late   = longest gap after that, up to quiet (validation chunks, re-fits, or noise)
"""
import json, statistics, sys
from pathlib import Path

out = Path(sys.argv[1]); label = sys.argv[2]
rows = {}
for f in out.glob(f"{label}-*-*.jsonl"):
    _, kind, n = f.stem.split("-")
    for l in f.read_text().splitlines():
        r = json.loads(l)
        if r["phase"] != "show" or r["index"] < 1 or r["first_draw"] is None:
            continue
        fd = r["first_draw"] + 20
        gaps = [(a, b) for a, b in r["gaps"] if b > -0.5]
        early = max([b - a for a, b in gaps if a < fd], default=0)
        late = max([b - a for a, b in gaps if a >= fd], default=0)
        m = dict(r["marks"])
        holding = [a for a, b in gaps if a <= 0 <= b]
        rows.setdefault((kind, int(n)), []).append(
            dict(stall=early, late=late, pre=(-holding[0] if holding else 0),
                 msg=m["msg_done"] - m["msg_start"], cut=m["cut_done"] - m["msg_done"],
                 copy=m["copy_done"] - m["cut_done"]))

def f(x):
    return f"{x:.1f}" if x < 1000 else f"{x/1000:.1f} s"

print("kind     length    runs  stall med / worst    late worst   pre-signal worst  message() worst  cut worst(us)")
for kind in ["words", "long", "lines", "complex"]:
    best = None
    for (k, n) in sorted(x for x in rows if x[0] == kind):
        v = rows[(k, n)]
        s = [x["stall"] for x in v]
        print(f"{kind:8} {n:>9} {len(v):>5}  {f(statistics.median(s)):>8} / {f(max(s)):<8}  {f(max(x['late'] for x in v)):>9}"
              f"  {f(max(x['pre'] for x in v)):>12}  {f(max(x['msg'] for x in v)):>12}  {max(x['cut'] for x in v)*1000:>10.0f}")
        if max(s) < 16 and (best is None or best[1]):
            best = (n, True)
        elif max(s) >= 16 and best is not None:
            best = (best[0], False)
    print(f"  -> {kind}: longest length whose worst run stays under 16 ms with every shorter length also under: "
          f"{best[0] if best else 'none'}")
