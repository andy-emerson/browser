#!/usr/bin/env python3
"""Scope-violation keeps the worktree; a clean resume commits and pushes.

Builds a temporary repo with a local bare origin and a fake grok (and cargo)
on PATH. The first editor writes one in-scope file and one out-of-scope file.
The summary must be scope-violation, name the worktree, list the out-of-scope
file, and leave origin untouched. The resume editor restores the out-of-scope
file; that run must commit and push.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

GROKJOB = Path(__file__).resolve().parent / "grokjob.py"
BRANCH = "scope-keep"
BAD_SCOPE = "nope/*.txt"

VIOLATE = """\
import pathlib, sys
if "--continue" in sys.argv:
    sys.stderr.write("first grok was invoked with --continue\\n")
    raise SystemExit(2)
root = pathlib.Path.cwd()
(root / "keep.txt").write_text("keep\\nchanged\\n")
(root / "other.txt").write_text("other\\nchanged\\n")
sys.stdout.write('{"num_turns": 1, "usage": {"total_tokens": 4}}\\n')
"""

REPAIR = """\
import pathlib, sys
if "--continue" not in sys.argv:
    sys.stderr.write("resume grok missing --continue\\n")
    raise SystemExit(2)
root = pathlib.Path.cwd()
(root / "other.txt").write_text("other\\n")
sys.stdout.write('{"num_turns": 1, "usage": {"total_tokens": 2}}\\n')
"""

CARGO = """\
import sys
kind = sys.argv[1] if len(sys.argv) > 1 else ""
if kind == "test":
    sys.stdout.write("test result: ok. 1 passed; 0 failed; 0 ignored\\n")
    raise SystemExit(0)
if kind == "clippy":
    raise SystemExit(0)
sys.stderr.write("unexpected cargo %r\\n" % (sys.argv[1:],))
raise SystemExit(1)
"""


def expect(cond, detail):
    if not cond:
        raise SystemExit("FAIL: " + detail)


def run(cmd, cwd=None, env=None, check=True):
    proc = subprocess.run(
        cmd, cwd=cwd, env=env, text=True,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and proc.returncode != 0:
        raise SystemExit(
            "FAIL: %s -> %s\n%s%s" % (cmd, proc.returncode, proc.stdout, proc.stderr))
    return proc


def write_exe(path, source):
    path.write_text("#!%s\n%s" % (sys.executable, source))
    path.chmod(0o755)


def summary_of(proc, label):
    start = proc.stdout.find("{")
    if start < 0:
        raise SystemExit("FAIL: %s produced no JSON\n%s%s" % (label, proc.stdout, proc.stderr))
    try:
        return json.loads(proc.stdout[start:])
    except json.JSONDecodeError as exc:
        raise SystemExit("FAIL: %s JSON (%s)\n%s" % (label, exc, proc.stdout)) from exc


def job_cmd(repo, brief, message, resume=None):
    cmd = [
        sys.executable, str(GROKJOB),
        "--repo", str(repo),
        "--base", "main",
        "--branch", BRANCH,
        "--brief", str(brief),
        "--scope", "keep.txt",
        "--scope", BAD_SCOPE,
        "--message", str(message),
        "--max-turns", "3",
        "--retries", "0",
        "--timeout-min", "1",
        "--cargo-timeout-min", "1",
    ]
    if resume is not None:
        cmd += ["--resume-worktree", str(resume)]
    return cmd


def main():
    help_proc = run([sys.executable, str(GROKJOB), "--help"])
    help_text = help_proc.stdout
    expect("scope-violation" in help_text, "help does not mention scope-violation")
    expect("scope_unmatched" in help_text, "help does not mention scope_unmatched")
    expect("--resume-worktree" in help_text, "help does not mention --resume-worktree")
    header = GROKJOB.read_text().split('"""', 2)[1]
    expect("scope-violation" in header and "scope_unmatched" in header,
           "header comment does not describe scope-violation and scope_unmatched")

    env = os.environ.copy()
    env.update(
        GIT_AUTHOR_NAME="Scope Test",
        GIT_AUTHOR_EMAIL="scope-test@example.com",
        GIT_COMMITTER_NAME="Scope Test",
        GIT_COMMITTER_EMAIL="scope-test@example.com",
    )
    with tempfile.TemporaryDirectory(prefix="grokjob-scope-") as raw:
        root = Path(raw)
        origin = root / "origin.git"
        repo = root / "repo"
        bindir = root / "bin"
        bindir.mkdir()
        env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
        write_exe(bindir / "grok", VIOLATE)
        write_exe(bindir / "cargo", CARGO)
        run(["git", "init", "--bare", str(origin)], env=env)
        run(["git", "--git-dir", str(origin), "symbolic-ref", "HEAD", "refs/heads/main"], env=env)
        run(["git", "init", str(repo)], env=env)
        run(["git", "-C", str(repo), "symbolic-ref", "HEAD", "refs/heads/main"], env=env)
        (repo / "keep.txt").write_text("keep\n")
        (repo / "other.txt").write_text("other\n")
        run(["git", "-C", str(repo), "config", "user.email", "scope-test@example.com"], env=env)
        run(["git", "-C", str(repo), "config", "user.name", "Scope Test"], env=env)
        run(["git", "-C", str(repo), "config", "core.autocrlf", "false"], env=env)
        run(["git", "-C", str(repo), "add", "keep.txt", "other.txt"], env=env)
        run(["git", "-C", str(repo), "commit", "-m", "init"], env=env)
        run(["git", "-C", str(repo), "remote", "add", "origin", str(origin)], env=env)
        run(["git", "-C", str(repo), "push", "origin", "main"], env=env)
        brief = root / "brief.md"
        message = root / "message.txt"
        brief.write_text("Change keep.txt only.\n")
        message.write_text("Keep the in-scope line.\n")

        first = run(job_cmd(repo, brief, message), env=env, check=False)
        print("--- scope-violation ---")
        print(first.stdout, end="" if first.stdout.endswith("\n") else "\n")
        if first.stderr.strip():
            print("--- scope-violation stderr ---")
            print(first.stderr, end="" if first.stderr.endswith("\n") else "\n")
        violated = summary_of(first, "scope-violation")
        expect(first.returncode == 1, "scope-violation exit %s" % first.returncode)
        expect(violated["status"] == "scope-violation", json.dumps(violated))
        expect(violated["commit"] is None, "commit is %r" % violated["commit"])
        expect(violated["failures"] == ["out of scope: other.txt"], violated["failures"])
        expect(set(violated["files"]) == {"keep.txt", "other.txt"}, violated["files"])
        expect(violated.get("scope_unmatched") == [BAD_SCOPE], violated.get("scope_unmatched"))
        expect(violated.get("branch") == BRANCH, violated.get("branch"))
        wt = Path(violated["worktree"])
        expect(wt.is_dir(), "worktree missing: %s" % wt)
        expect((wt / "keep.txt").read_text() == "keep\nchanged\n", "in-scope edit missing")
        expect((wt / "other.txt").read_text() == "other\nchanged\n", "out-of-scope edit missing")
        local = run(["git", "-C", str(repo), "show-ref", "--verify", "refs/heads/" + BRANCH], env=env)
        expect(local.stdout.strip().endswith("refs/heads/" + BRANCH), local.stdout)
        remote = run(
            ["git", "--git-dir", str(origin), "show-ref", "--verify", "refs/heads/" + BRANCH],
            env=env, check=False)
        expect(remote.returncode != 0, "origin has %s after scope-violation:\n%s" % (BRANCH, remote.stdout))
        head = run(["git", "-C", str(wt), "rev-parse", "HEAD"], env=env).stdout.strip()
        base = run(["git", "-C", str(repo), "rev-parse", "origin/main"], env=env).stdout.strip()
        expect(head == base, "HEAD %s left base %s" % (head, base))

        write_exe(bindir / "grok", REPAIR)
        second = run(job_cmd(repo, brief, message, resume=wt), env=env, check=False)
        print("--- resume ---")
        print(second.stdout, end="" if second.stdout.endswith("\n") else "\n")
        if second.stderr.strip():
            print("--- resume stderr ---")
            print(second.stderr, end="" if second.stderr.endswith("\n") else "\n")
        resumed = summary_of(second, "resume")
        expect(second.returncode == 0, "resume exit %s\n%s" % (second.returncode, second.stderr))
        expect(resumed["status"] == "committed", json.dumps(resumed))
        expect(bool(resumed["commit"]), "missing commit")
        expect(wt.is_dir(), "resume removed the worktree")
        expect((wt / "other.txt").read_text() == "other\n", "out-of-scope file was not restored")
        expect((wt / "keep.txt").read_text() == "keep\nchanged\n", "in-scope edit was lost")
        expect(resumed.get("scope_unmatched") == [BAD_SCOPE], resumed.get("scope_unmatched"))
        names = run(
            ["git", "-C", str(wt), "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"],
            env=env).stdout.split()
        expect(names == ["keep.txt"], "committed files %s" % names)
        committed_other = run(["git", "-C", str(wt), "show", "HEAD:other.txt"], env=env).stdout
        expect(committed_other == "other\n", "pushed other.txt is %r" % committed_other)
        full = run(["git", "-C", str(wt), "rev-parse", "HEAD"], env=env).stdout.strip()
        pushed = run(
            ["git", "--git-dir", str(origin), "rev-parse", "refs/heads/" + BRANCH],
            env=env).stdout.strip()
        expect(full == pushed, "origin %s != worktree %s" % (pushed, full))
        expect(full != base, "resume did not create a commit")
    print("ok")


if __name__ == "__main__":
    main()
