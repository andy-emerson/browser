#!/usr/bin/env python3
"""Falsification breaks for a task, in one run slot.

Usage: tests/integration/falsify.py BREAKS.json

BREAKS.json is a list of breaks, each
  {"file": "src/viewer.md", "old": "exact text", "new": "its replacement",
   "scenarios": ["local-network"], "fail": ["the check names that must fail"]}
with `file` relative to the repository. `old` must occur in it exactly once.

The breaks are applied in a temporary git worktree of HEAD (so committed
code only), never in this checkout, so a run.py running here meanwhile
builds the real source. Each build there holds run.py's build lock, and its
binaries are copied as run.py's are. The worktree is removed at the end.

It takes one of run.py's slots and its isolation once. First a baseline:
HEAD built, and every break's scenarios run once, with no break; every
named check must pass there. Then for each break in turn: applies it,
rebuilds, runs its scenarios, and restores the file (stopping if the
restore fails). A break is caught if a named check that passed in the
baseline fails under it. It prints one line per break, caught or not
caught (with why), and exits non-zero if any break is not caught.
"""
import json
import shutil
import signal
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run  # noqa: E402


def git(*args, cwd=run.ROOT):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)


def run_scenarios(names):
    """Runs the scenarios; returns every result per check name, and whether
    the builds passed."""
    built = all(ok for _, ok, _ in run.results)
    for n in names:
        print(f"== {n}")
        run.SCENARIOS[n]()
    got = defaultdict(list)
    for name, ok, _ in run.results:
        got[name].append(ok)
    return got, built


def main():
    breaks = json.loads(Path(sys.argv[1]).read_text())
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    tree = Path(tempfile.mkdtemp(prefix="ub-falsify-")) / "src"
    lines, procs = [], []
    try:
        r = git("worktree", "add", "--detach", str(tree), "HEAD")
        if r.returncode != 0:
            sys.exit(f"FAIL could not make the worktree: {r.stderr}")
        run.take_slot()
        run.isolate()
        procs = [run.start_display(), run.start_server()]
        run.build(tree)
        base, built = run_scenarios(sorted({n for b in breaks for n in b["scenarios"]}))
        if not built:
            sys.exit("FAIL the baseline (HEAD) did not build")
        for b in breaks:
            label = f"{b['file']}: {b['old'][:40]!r} -> {b['new'][:40]!r}"
            unproven = [c for c in b["fail"] if not base.get(c) or not all(base[c])]
            if unproven:
                lines.append(f"not caught (baseline: did not run or did not pass: {unproven})  {label}")
                continue
            path = tree / b["file"]
            text = path.read_text()
            if text.count(b["old"]) != 1:
                lines.append(f"not caught (old text found {text.count(b['old'])} times, not applied)  {label}")
                continue
            path.write_text(text.replace(b["old"], b["new"]))
            try:
                run.results.clear()
                run.build(tree)
                got, built = run_scenarios(b["scenarios"])
                failed = [c for c in b["fail"] if False in got.get(c, [])]
                if not built:
                    why = "a build failed"
                elif not failed:
                    why = f"every named check passed or did not run: {[(c, got.get(c, [])) for c in b['fail']]}"
                else:
                    why = None
                lines.append(("caught" if why is None else f"not caught ({why})") + f"  {label}")
            except Exception as e:
                lines.append(f"not caught (error: {e!r})  {label}")
            finally:
                if git("checkout", "--", b["file"], cwd=tree).returncode != 0 \
                        or git("diff", "--quiet", cwd=tree).returncode != 0:
                    sys.exit(f"FAIL could not restore {b['file']} in {tree}")
    finally:
        for p in procs:
            p.terminate()
        git("worktree", "remove", "--force", str(tree))
        shutil.rmtree(tree.parent, ignore_errors=True)
        shutil.rmtree(run.WORK, ignore_errors=True)
        print()
        for line in lines:
            print(line)
    sys.exit(0 if lines and len(lines) == len(breaks) and all(line.startswith("caught") for line in lines) else 1)


if __name__ == "__main__":
    main()
