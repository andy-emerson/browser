#!/usr/bin/env python3
"""Falsification breaks for a task, in one run slot.

Usage: tests/integration/falsify.py BREAKS.json

BREAKS.json is a list of breaks, each
  {"file": "src/viewer.md", "old": "exact text", "new": "its replacement",
   "scenarios": ["local-network"], "fail": ["the check names that must fail"]}
with `file` relative to the repository. `old` must occur in it exactly once,
and the file must have no uncommitted changes (it is restored with
`git checkout`).

It takes one of run.py's slots and its isolation once, then for each break
in turn: applies it, rebuilds (copying the binaries, as run.py does), runs
the named scenarios, and restores the file. It prints one line per break:
caught (every named check ran and failed) or not caught, and exits non-zero
if any break is not caught. Builds run inside the slot here, as each break
needs its own.
"""
import json
import signal
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run  # noqa: E402


def git(*args):
    return subprocess.run(["git", *args], cwd=run.ROOT, capture_output=True, text=True)


def main():
    breaks = json.loads(Path(sys.argv[1]).read_text())
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    lines, procs = [], []
    try:
        run.take_slot()
        run.isolate()
        procs = [run.start_display(), run.start_server()]
        for b in breaks:
            path = run.ROOT / b["file"]
            label = f"{b['file']}: {b['old'][:40]!r} -> {b['new'][:40]!r}"
            if git("diff", "--quiet", "--", b["file"]).returncode != 0:
                lines.append(f"not caught (file has uncommitted changes, not applied)  {label}")
                continue
            text = path.read_text()
            if text.count(b["old"]) != 1:
                lines.append(f"not caught (old text found {text.count(b['old'])} times, not applied)  {label}")
                continue
            try:
                path.write_text(text.replace(b["old"], b["new"]))
                run.results.clear()
                run.build()
                built = all(ok for _, ok, _ in run.results)
                for n in b["scenarios"]:
                    print(f"== {n}")
                    run.SCENARIOS[n]()
                got = {name: ok for name, ok, _ in run.results}
                missing = [c for c in b["fail"] if c not in got]
                passed = [c for c in b["fail"] if got.get(c)]
                if not built:
                    why = "a build failed"
                elif missing:
                    why = f"checks not run: {missing}"
                elif passed:
                    why = f"checks passed: {passed}"
                else:
                    why = None
                lines.append(("caught" if why is None else f"not caught ({why})") + f"  {label}")
            except Exception as e:
                lines.append(f"not caught (error: {e!r})  {label}")
            finally:
                git("checkout", "--", b["file"])
    finally:
        for p in procs:
            p.terminate()
        shutil.rmtree(run.WORK, ignore_errors=True)
    print()
    for line in lines:
        print(line)
    sys.exit(0 if lines and all(line.startswith("caught") for line in lines) else 1)


if __name__ == "__main__":
    main()
