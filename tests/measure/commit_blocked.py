#!/usr/bin/env python3
"""How many of a typed trusted page's first listed requests are blocked in
the instant of its commit: D151's accepted cost, measured, not checked.

D151: for every page change, blocking goes on at once and comes off only
when the new page has committed, and the browser hears of the commit a
moment after WebKit makes it. A trusted page's first requests, made in that
moment, can be blocked; Reload fixes it. This measures how many.

Runs through the integration harness (tests/integration/run.py), on Linux,
in the harness's own display and network namespace. Usage:

    python3 tests/measure/commit_blocked.py [trials]

In one view, `trials` times (20 by default): an untrusted /blocklist-page
(public.test) is typed and settles; then a trusted one (other.test) is
typed and settles. That page asks, as it loads, for the four listed
resources (two of EasyList's, two of EasyPrivacy's, BLOCK_RESOURCES in
run.py). For each trial it counts how many of the four never reached the
server: blocked in the instant of its commit, since nothing else blocks a
trusted page. Then the bar's Reload, which D151 names as the fix, and the
same count for the reloaded page. Prints one JSON object: each trial's
counts, and how many trials had each count.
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
    data = R.WORK / f"commit-blocked-{time.time_ns()}"
    data.mkdir()
    (data / "trust.toml").write_text(f'version = 1\ntrusted = ["{R.OTHER_ORIGIN}"]\n')
    counts, reloaded = [], []

    def drive(st):
        if not (R.installed_after(0) and R.bar_ready()):
            return
        for i in range(TRIALS):
            _, u = R.blocklist_load(st, R.blocklist_page("public.test", f"cbu{i}"), f"cbu{i}")
            _, t = R.blocklist_load(st, R.blocklist_page("other.test", f"cbt{i}"), f"cbt{i}")
            if u is None or t is None:
                return
            counts.append(len(R.LISTED - t))
            again = R.handled(st, "bar", {"type": "reload"})
            if not again or not R.wait_server(lambda p, i=i: p == f"/report/blocklist-settled?tag=cbt{i}",
                                              "the reloaded page to settle", after=again["t"]):
                return
            got = {e["path"] for e in R.server_log() if e["t"] >= again["t"]}
            reached = {n for n, p in R.BLOCK_RESOURCES.items() if f"{p}?tag=cbt{i}" in got}
            reloaded.append(len(R.LISTED - reached))
    with R.RealListHosts():
        R.steps_run(None, drive, data_dir=data, extra={"UB_TEST_LIST_BASE": R.list_base(name)})
    OUT.update({
        "trials": len(counts),
        "listed requests per page": len(R.LISTED),
        "blocked per trial": counts,
        "trials by blocked count": {str(k): v for k, v in sorted(Counter(counts).items())},
        "blocked per trial after Reload": reloaded,
        "trials by blocked count after Reload": {str(k): v for k, v in sorted(Counter(reloaded).items())},
    })
    R.check("measurement: every trial ran", len(counts) == TRIALS, len(counts))


R.SCENARIOS = {"commit-blocked": measure}
sys.argv = ["run.py", "commit-blocked"]
try:
    R.main()
finally:
    print(json.dumps(OUT))
