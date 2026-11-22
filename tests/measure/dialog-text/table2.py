#!/usr/bin/env python3
"""Tables of the fixed build's runs. Usage: table2.py OUTDIR LABEL [LABEL...]
stall  = longest main-loop gap from the signal until the dialog is drawn (+20 ms): the freeze
late   = longest gap after that, until quiet
lines  = dialog_lines()'s own time (ms), set = the buffer's set_text (ms)
A length is "under" when its worst stall is under 16 ms; the summary is the largest
length L such that every kind measured under LABEL is under at every length up to L."""
import json, statistics, sys
from pathlib import Path

out = Path(sys.argv[1])
KINDS = ["words", "long", "lines", "complex"]

def f(x):
    return "-" if x is None else (f"{x:.1f}" if x < 1000 else f"{x/1000:.1f} s")

def load(label):
    rows = {}
    for p in out.glob(f"{label}-*-*.jsonl"):
        _, kind, n = p.stem.split("-")
        for l in p.read_text().splitlines():
            r = json.loads(l)
            if r["phase"] != "show" or r["index"] < 1 or r["first_draw"] is None:
                continue
            fd = r["first_draw"] + 20
            gaps = [(a, b) for a, b in r["gaps"] if b > -0.5]
            m = dict(r["marks"])
            rows.setdefault((kind, int(n)), []).append(dict(
                stall=max([b - a for a, b in gaps if a < fd], default=0),
                late=max([b - a for a, b in gaps if a >= fd], default=0),
                lines=(m["brk_done"] - m["brk_start"]) if "brk_done" in m else None,
                set=(m["set_done"] - m["brk_done"]) if "set_done" in m else None))
    return rows

def timeouts(label):
    p = out / f"{label}-load.txt"
    bad = {}
    if p.exists():
        for l in p.read_text().splitlines():
            w = l.split()
            if len(w) >= 4 and w[0] == label and w[3] in ("TIMEOUT", "SKIPPED"):
                bad[(w[1], int(w[2]))] = w[3]
            elif len(w) >= 4 and w[0] == label and w[3] == "exit" and w[4] != "0":
                bad[(w[1], int(w[2]))] = "exit " + w[4]
    return bad

for label in sys.argv[2:]:
    rows, bad = load(label), timeouts(label)
    lengths = sorted({n for _, n in rows} | {n for _, n in bad})
    print(f"\n### {label}\n")
    # A prompt's field (no words in the view) has no breaking or buffer
    # times: those two columns are left out.
    view = any(x["lines"] is not None for v in rows.values() for x in v)
    if view:
        print("| kind | length | runs | stall median | stall worst | late worst | dialog_lines worst | set_text worst |")
        print("|---|---:|---:|---:|---:|---:|---:|---:|")
    else:
        print("| kind | length | runs | stall median | stall worst | late worst |")
        print("|---|---:|---:|---:|---:|---:|")
    ok_upto = {}
    for kind in KINDS:
        for n in lengths:
            v = rows.get((kind, n))
            if not v:
                if (kind, n) in bad:
                    print(f"| {kind} | {n:,} | 0 | {bad[(kind, n)]} | | |" + (" | |" if view else ""))
                continue
            s = [x["stall"] for x in v]
            mx = lambda k: max((x[k] for x in v if x[k] is not None), default=None)
            row = f"| {kind} | {n:,} | {len(v)} | {f(statistics.median(s))} | {f(max(s))} | {f(mx('late'))} |"
            print(row + (f" {f(mx('lines'))} | {f(mx('set'))} |" if view else ""))
    kinds = [k for k in KINDS if any(kk == k for kk, _ in rows)]
    best = None
    for n in lengths:
        if all(rows.get((k, n)) and max(x["stall"] for x in rows[(k, n)]) < 16 for k in kinds):
            best = n
        else:
            break
    worst_kind = {}
    for n in lengths:
        w = [(max(x["stall"] for x in rows[(k, n)]), k) for k in KINDS if rows.get((k, n))]
        if w:
            worst_kind[n] = max(w)
    print(f"\n{label}: largest total length with every kind measured having its worst stall under 16 ms at it and every shorter length: "
          f"{f'{best:,}' if best else 'none'}")
    print(f"{label}: worst stall at each length, and its kind: " +
          ", ".join(f"{n:,}: {f(w[0])} ({w[1]})" for n, w in worst_kind.items()))
