#!/usr/bin/env python3
"""How many of a page's load-time listed requests are blocked when the
trust switch is flipped to trusted: measured, not checked.

D154: flipping the switch ends every web page, and each page on screen
gets a new view, made with the rules of the new setting, before it asks
for anything. So a page reloaded by a flip to trusted should lose none of
its listed requests. (Under D151's per-page blocking, a typed trusted page
after an untrusted one lost all four in 20 of 20 trials, at b0715ea.)

Runs through the integration harness (tests/integration/run.py), on Linux,
in the harness's own display and network namespace. Usage:

    python3 tests/measure/commit_blocked.py [trials]

In one row, `trials` times (20 by default), the browser untrusted: a
/blocklist-page (other.test) is typed and settles, blocked; the switch is
flipped to trusted, and the page, on screen, loads again and settles. It
asks, as it loads, for the four listed resources (two of EasyList's, two
of EasyPrivacy's, BLOCK_RESOURCES in run.py). For each trial it counts how
many of the four never reached the server after the flip. Then the
switch is flipped back, and the page loads again, blocked, before the next
trial. Prints one JSON object: each trial's count, and how many trials had
each count.
"""
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "integration"))
import run as R  # noqa: E402

TRIALS = int(sys.argv[1]) if len(sys.argv) > 1 else 20
OUT = {}


def measure():
    R.reset_server_log()
    name = f"cb-{time.time_ns()}"
    R.write_lists(name)
    counts, untrusted = [], []

    def drive(st):
        if not (R.installed_after(0) and R.bar_ready()):
            return
        for i in range(TRIALS):
            tag = f"cbt{i}"
            _, u = R.blocklist_load(st, R.blocklist_page("other.test", tag), tag)
            if u is None:
                return
            untrusted.append(len(R.LISTED - u))
            f = R.flip(st, True)
            t = f and R.settled_after(tag, f["t"], "the page, loaded again by the flip, to settle")
            if t is None or not f:
                return
            counts.append(len(R.LISTED - t))
            back = R.flip(st, False)
            if not (back and R.settled_after(tag, back["t"], "the page, loaded again by the flip back, to settle")):
                return
    with R.RealListHosts():
        R.steps_run(None, drive, extra={"MAKO_TEST_LIST_BASE": R.list_base(name)})
    OUT.update({
        "trials": len(counts),
        "listed requests per page": len(R.LISTED),
        "blocked per trial, after the flip to trusted": counts,
        "trials by blocked count": {str(k): v for k, v in sorted(Counter(counts).items())},
        "control: blocked per trial while untrusted": untrusted,
    })
    R.check("measurement: every trial ran", len(counts) == TRIALS, len(counts))


R.SCENARIOS = {"commit-blocked": measure}
sys.argv = ["run.py", "commit-blocked"]
try:
    R.main()
finally:
    print(json.dumps(OUT))
