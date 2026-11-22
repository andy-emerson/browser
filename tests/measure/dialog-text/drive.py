#!/usr/bin/env python3
"""Drives the instrumented browser: one launch per (kind, length), each a
warm-up dialog then RUNS measured ones. Usage:
  drive.py OUTDIR LABEL kinds lengths [runs] [how] [resize] [budget_s]
Writes OUTDIR/LABEL-<kind>-<n>.jsonl and OUTDIR/LABEL-load.txt."""
import os, signal, subprocess, sys, time, shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
BIN = HERE / "bin" / "untitled-browser"
out = Path(sys.argv[1]); label = sys.argv[2]
kinds = sys.argv[3].split(","); lengths = [int(x) for x in sys.argv[4].split(",")]
runs = int(sys.argv[5]) if len(sys.argv) > 5 else 5
how = sys.argv[6] if len(sys.argv) > 6 else "alert"
resize = sys.argv[7] if len(sys.argv) > 7 else "0"
budget = float(sys.argv[8]) if len(sys.argv) > 8 else 600
PORT = int(os.environ.get("DM_PORT", "8791"))
DISPLAY = os.environ["DISPLAY"]
out.mkdir(parents=True, exist_ok=True)
work = HERE / "work"; work.mkdir(exist_ok=True)

def load():
    return open("/proc/loadavg").read().split()[:3]

for kind in kinds:
    skip = False
    for n in lengths:
        if skip:
            line = f"{label} {kind} {n} SKIPPED (a shorter length ran out of time)"
            print(line, flush=True)
            open(out / f"{label}-load.txt", "a").write(line + "\n")
            continue
        rec = out / f"{label}-{kind}-{n}.jsonl"
        rec.unlink(missing_ok=True)
        home = work / f"home-{time.time_ns()}"; home.mkdir()
        (work / "run").mkdir(mode=0o700, exist_ok=True)
        env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "HOME": str(home), "DISPLAY": DISPLAY,
               "XDG_RUNTIME_DIR": str(work / "run"), "LANG": "C.UTF-8", "NO_AT_BRIDGE": "1",
               "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=" + str(work / "no-system-bus"),
               "UB_DATA_DIR": str(home / "data"),
               "UB_START_URL": f"http://127.0.0.1:{PORT}/p.html?kind={kind}&n={n}&runs={runs}&how={how}",
               "DM_N": os.environ.get("DM_N", "0"), "DM_OUT": str(rec), "DM_RUNS": str(runs + 1), "DM_RESIZE": resize}
        before = load(); t = time.time()
        proc = subprocess.Popen(["dbus-run-session", "--", str(BIN)], env=env, stdout=subprocess.DEVNULL,
                                stderr=open(work / "stderr.log", "a"), start_new_session=True)
        try:
            proc.wait(timeout=budget)
            status = f"exit {proc.returncode}"
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL); proc.wait()
            status = "TIMEOUT"
            skip = True
        after = load()
        line = f"{label} {kind} {n} {status} {time.time()-t:.1f}s load_before={before} load_after={after}"
        print(line, flush=True)
        with open(out / f"{label}-load.txt", "a") as f:
            f.write(line + "\n")
        shutil.rmtree(home, ignore_errors=True)
