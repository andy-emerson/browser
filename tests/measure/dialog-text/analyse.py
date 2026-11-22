#!/usr/bin/env python3
"""Summarises drive.py's records. Usage: analyse.py OUTDIR LABEL [--detail]"""
import json, statistics, sys
from pathlib import Path

out = Path(sys.argv[1]); label = sys.argv[2]; detail = "--detail" in sys.argv

def mark(r, name):
    return next((v for n, v in r["marks"] if n == name), None)

def summary(r):
    gaps = [(a, b) for a, b in r["gaps"]]
    show = [b - a for a, b in gaps if b > -0.5]          # the gap holding the signal, and after it
    tear = [b - a for a, b in gaps if b <= -0.5]          # before the signal: last dialog's teardown, IPC
    holding = [(a, b) for a, b in gaps if a <= 0 <= b]
    pre = (0 - holding[0][0]) if holding else 0.0
    m = {k: mark(r, k) for k in ("msg_start", "msg_done", "cut_done", "copy_done", "pushed",
                                 "dmsg_start", "dmsg_done", "dcut_done")}
    d = lambda a, b: (m[b] - m[a]) if m[a] is not None and m[b] is not None else None
    return {
        "stall": max(show, default=0.0), "teardown": max(tear, default=0.0), "pre": pre,
        "frame": max([b - a for a, b in r["frame_gaps"] if b > -0.5], default=0.0),
        "msg": d("msg_start", "msg_done"), "cut": d("msg_done", "cut_done"), "copy": d("cut_done", "copy_done"),
        "dmsg": d("dmsg_start", "dmsg_done"), "dcut": d("dmsg_done", "dcut_done"),
        "handler": m["pushed"], "draw": r["first_draw"], "busy": r["quiet_from"],
        "over16": sum(1 for g in show if g > 16), "answer": r["answer_ms"], "phase": r["phase"],
        "size": r.get("size"), "view": r.get("view"),
        "centres": len(r["centres"]), "centre_max": max([c[1] for c in r["centres"]], default=0.0),
    }

def fmt(x):
    return "-" if x is None else (f"{x:.1f}" if x < 1000 else f"{x/1000:.2f}s")

files = sorted(out.glob(f"{label}-*-*.jsonl"), key=lambda p: (p.stem.split("-")[1], int(p.stem.split("-")[2])))
for f in files:
    _, kind, n = f.stem.split("-")
    recs = [json.loads(l) for l in f.read_text().splitlines() if l.strip()]
    shows = [summary(r) for r in recs if r["phase"] == "show" and r["index"] >= 1]
    others = [summary(r) for r in recs if r["phase"] != "show"]
    if not shows:
        print(f"{kind:8} {int(n):>9}  no measured dialog ({len(recs)} records)")
        continue
    def mw(key):
        v = [s[key] for s in shows if s[key] is not None]
        return (fmt(statistics.median(v)), fmt(max(v))) if v else ("-", "-")
    cols = ["stall", "frame", "pre", "msg", "cut", "copy", "handler", "draw", "busy", "teardown", "answer", "dmsg", "dcut"]
    print(f"{kind:8} {int(n):>9} runs={len(shows)} " + " ".join(f"{c}={'/'.join(mw(c))}" for c in cols))
    if detail:
        for s in shows:
            print("     ", {k: (round(v, 2) if isinstance(v, float) else v) for k, v in s.items()})
    for s in others:
        print(f"      {s['phase']} size={s['size']} view={s['view']} stall={fmt(s['stall'])} frame={fmt(s['frame'])}"
              f" busy={fmt(s['busy'])} over16={s['over16']} centres={s['centres']} centre_max={fmt(s['centre_max'])}")
