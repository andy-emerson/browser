#!/usr/bin/env python3
"""How long converting and compiling the block lists takes, and how much
memory it needs (D102's measurement, docs/measurements/measurements-m4.md).

Runs the browser's own compile helper (src/main.md, "The compile helper",
D137) on the two lists, as the browser runs it, five times by default,
each into a fresh, empty store, and reports for each run the wall time
from start to exit, the helper's peak resident memory (from the kernel's
accounting of the reaped child, `wait4`), the size of the compiled
store, and the rule count of each rule list the helper compiled (the
blocking list and the hiding list, T21 part C), with its headroom under
WebKit's limit of 150,000 rules per list, then the medians. The system's load average before and after is
printed too: on a shared machine other work slows the runs, and the
numbers mean little without it.

Works on Linux and macOS with the standard library only. Usage, from the
repository, after a release build of the plain binary:

    cargo build --release
    python3 -I tests/measure/compile_time.py target/release/mako-browser \\
        EASYLIST.txt EASYPRIVACY.txt [RUNS]

On the Mac the same two commands, in Terminal, from the checkout; the lists
are the same files (copy them across, so both machines measure the same
lists). Prints one JSON object. The stores are made in a temporary folder
that is deleted.
"""
import json
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
import time

HELPER_ARG = "--compile-block-lists"
MAX_RULES = 150_000  # WebKit's limit, per rule list (src/main.md, MAX_RULES)


def peak_bytes(rusage):
    # ru_maxrss is in kilobytes on Linux and in bytes on macOS.
    return rusage.ru_maxrss if sys.platform == "darwin" else rusage.ru_maxrss * 1024


def one_run(binary, lists, store, n):
    start = time.monotonic()
    child = subprocess.Popen([binary, HELPER_ARG, store, f"measure-{n}", *lists],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
    out = child.stdout.read()
    _, status, rusage = os.wait4(child.pid, 0)
    child.returncode = os.waitstatus_to_exitcode(status)
    wall = time.monotonic() - start
    try:
        compiled = json.loads(out).get("compiled")
    except (ValueError, AttributeError):
        compiled = None
    # A helper from before the split answers one count for one list.
    compiled = compiled if isinstance(compiled, dict) else {"one list": compiled} if isinstance(compiled, int) else {}
    lists = {kind: {"rules": n, "headroom": MAX_RULES - n} for kind, n in compiled.items() if n is not None}
    return {"wall_s": round(wall, 3), "lists": lists, "peak_mib": round(peak_bytes(rusage) / 2**20, 1),
            "user_s": round(rusage.ru_utime, 3), "sys_s": round(rusage.ru_stime, 3),
            "exit": child.returncode, "answer": out.decode(errors="replace").strip()}


def main():
    if len(sys.argv) not in (4, 5):
        sys.exit(__doc__)
    binary, lists = sys.argv[1], sys.argv[2:4]
    runs = int(sys.argv[4]) if len(sys.argv) == 5 else 5
    load_before = [round(x, 2) for x in os.getloadavg()]
    scratch = tempfile.mkdtemp(prefix="compile-time-")
    try:
        results = []
        for n in range(1, runs + 1):
            store = os.path.join(scratch, f"store-{n}")
            os.mkdir(store)
            run = one_run(binary, lists, store, n)
            run["store_bytes"] = sum(os.path.getsize(os.path.join(store, f)) for f in os.listdir(store))
            results.append(run)
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    ok = all(r["exit"] == 0 and r["answer"].startswith('{"compiled"') for r in results)
    print(json.dumps({
        "platform": f"{platform.system()} {platform.release()} {platform.machine()}",
        "cpus": os.cpu_count(),
        "load_average_before": load_before,
        "load_average_after": [round(x, 2) for x in os.getloadavg()],
        "lists": {os.path.basename(p): os.path.getsize(p) for p in lists},
        "runs": results,
        "all_compiled": ok,
        "median_wall_s": round(statistics.median(r["wall_s"] for r in results), 3),
        "median_peak_mib": round(statistics.median(r["peak_mib"] for r in results), 1),
    }, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
