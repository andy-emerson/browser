#!/usr/bin/env python3
"""One coding task in a fresh worktree: edit, check, commit, push, summarize.

A run that hits --max-turns or this script's timeout without committing reports
status turn-cap or timeout and keeps that worktree and local branch.
A scope-violation also keeps that worktree and local branch, commits nothing,
and pushes nothing. Its summary names the worktree and lists the out-of-scope
files. --resume-worktree continues any of these: the scope check runs again,
and a clean result commits and pushes as usual.
Resume compares HEAD to the base commit recorded
when the worktree was created, so a later move of origin/<base> is not a commit.

A --scope pattern that matches no tracked file and no file the editor changed
is named in the summary under scope_unmatched.

Known limits:
- After the editor's process group is killed, a grandchild that started its
  own session and still holds stdout can delay the run until it exits.
- A signal during cleanup or summary writing can end the run without a
  summary or leave a worktree.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
from pathlib import Path

ANDY = ("Andy Emerson", "156483017+andy-emerson@users.noreply.github.com")
CLAUDE = ("Claude", "noreply@anthropic.com")
IDENTITIES = {"browser": (ANDY, CLAUDE), "mako-browser": (ANDY, ANDY)}
COAUTHOR = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"
TEST_RESULT = re.compile(r"test result:.*?(\d+) passed; (\d+) failed; (\d+) ignored")
FAIL_KEYS = ("FAILED", "panicked", "error")
GROK_WORD = re.compile(r"\bgrok\b", re.IGNORECASE)
# Endings that leave no commit. The worktree and branch this run created are removed.
# turn-cap, timeout, and scope-violation are absent on purpose: those keep the
# worktree and local branch. Nothing is committed or pushed on those endings.
DISCARD = {"dry-run", "checks-failed", "no-changes", "grok-error"}
# SHA of the base commit this worktree was created from, inside its git dir.
BASE_FILE = "grokjob-base"
# Live editor process, so a signal can kill its group and keep its output.
ACTIVE = {"proc": None, "partial": ""}


class Fail(Exception):
    def __init__(self, status, failures):
        self.status = status
        self.failures = list(failures) if isinstance(failures, (list, tuple)) else [str(failures)]
        super().__init__(status)


def parse_args(argv=None):
    p = argparse.ArgumentParser(
        prog="python3 tools/grokjob.py",
        usage=("%(prog)s --repo PATH --base REF --branch NAME --brief FILE "
               "--scope GLOB [--scope GLOB ...] --message FILE "
               "[--identity browser|mako-browser] [--session-trailer URL] "
               "[--max-turns N] [--retries N] "
               "[--timeout-min N] [--cargo-timeout-min N] [--dry-run] "
               "[--resume-worktree PATH]"),
        description=(
            "Run one coding task in a fresh worktree and print a JSON summary. "
            "Statuses turn-cap, timeout, and scope-violation keep the worktree and "
            "local branch and do not commit or push. The summary names that worktree; "
            "a scope-violation also lists the out-of-scope files. "
            "--resume-worktree continues such a worktree: the scope check runs again, "
            "and a clean result commits and pushes as usual. "
            "A --scope pattern matching no tracked file and no changed file is "
            "reported as scope_unmatched."))
    add = p.add_argument
    add("--repo", required=True, type=Path)
    add("--base", required=True)
    add("--branch", required=True)
    add("--brief", required=True, type=Path)
    add("--scope", required=True, action="append", dest="scopes", metavar="GLOB",
        help=("Files the editor may change (repeatable). A pattern that matches no "
              "tracked file and no file the editor changed is listed in the summary "
              "as scope_unmatched"))
    add("--message", required=True, type=Path)
    add("--identity", choices=tuple(IDENTITIES), default="browser")
    add("--session-trailer", default="",
        help="Claude-Session trailer on a browser-identity commit. Omitted when empty")
    add("--max-turns", type=int, default=40)
    add("--retries", type=int, default=2)
    add("--timeout-min", type=int, default=45, help="Minutes before the editor run is killed")
    add("--cargo-timeout-min", type=int, default=30, help="Minutes before cargo test or clippy is killed")
    add("--dry-run", action="store_true")
    add("--resume-worktree", type=Path, metavar="PATH",
        help=("Run grok --continue in a worktree kept after turn-cap, timeout, or "
              "scope-violation, then check, commit, and push. A scope-violation "
              "resume is checked against --scope again"))
    return p.parse_args(argv)


def as_text(value):
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value


def kill_group(proc):
    """Kill a process started with start_new_session=True, and its children."""
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass


def on_term(_signum, _frame):
    kill_group(ACTIVE["proc"])
    raise KeyboardInterrupt


def run(cmd, cwd, env=None, timeout=None, new_session=False):
    merged = os.environ.copy() if env is None else dict(env)
    merged.setdefault("GIT_TERMINAL_PROMPT", "0")
    if cmd and cmd[0] == "git":
        merged["GIT_LITERAL_PATHSPECS"] = "1"
    if not new_session:
        return subprocess.run(
            cmd, cwd=str(cwd), env=merged, text=True, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    proc = subprocess.Popen(
        cmd, cwd=str(cwd), env=merged, text=True, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    ACTIVE["proc"] = proc
    try:
        try:
            out, err = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            kill_group(proc)
            out, err = proc.communicate()
            exc = subprocess.TimeoutExpired(cmd, timeout)
            exc.stdout, exc.stderr = out, err
            raise exc
        except KeyboardInterrupt:
            kill_group(proc)
            try:
                out, err = proc.communicate(timeout=5)
            except Exception:
                out, err = "", ""
            ACTIVE["partial"] = as_text(out)
            raise
    finally:
        if ACTIVE["proc"] is proc:
            ACTIVE["proc"] = None
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def must(cmd, cwd, env=None):
    proc = run(cmd, cwd, env)
    if proc.returncode == 0:
        return proc
    detail = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
    raise Fail("error", detail.splitlines() or [f"exit {proc.returncode}"])


def same_path(a, b):
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return os.path.normpath(str(a)) == os.path.normpath(str(b))


def worktrees(repo):
    current, rows = None, []
    for line in run(["git", "worktree", "list", "--porcelain"], repo).stdout.splitlines():
        if line.startswith("worktree "):
            if current:
                rows.append(current)
            current = [line[9:], None]
        elif current and line.startswith("branch "):
            current[1] = line[7:]
    if current:
        rows.append(current)
    return rows


def ref_exists(repo, ref):
    proc = run(["git", "show-ref", "--verify", "--quiet", ref], repo)
    if proc.returncode in (0, 1):
        return proc.returncode == 0
    detail = (proc.stderr or proc.stdout or "show-ref failed").strip()
    raise Fail("error", detail.splitlines() or ["show-ref failed"])


def canonical_branch(repo, branch):
    proc = must(["git", "check-ref-format", "--branch", branch], repo if repo.exists() else Path.cwd())
    normalized = proc.stdout.strip()
    if normalized != branch:
        raise Fail("error", [f"branch name {branch!r} is not canonical ({normalized!r})"])


def consider_stale(repo, wt, branch):
    """Refuse a path that holds another branch or a dirty tree. Never force-remove it."""
    ref = next((b for path, b in worktrees(repo) if same_path(path, wt)), None)
    if ref is not None and not wt.exists():
        run(["git", "worktree", "prune"], repo)
        return
    is_worktree = ref is not None or (wt / ".git").exists()
    if not is_worktree:
        if wt.exists():
            raise Fail("error", [f"{wt} exists and is not a worktree of {branch}"])
        return
    on_branch = ref == f"refs/heads/{branch}"
    status = run(["git", "status", "--porcelain"], wt)
    clean = status.returncode == 0 and status.stdout.strip() == ""
    if on_branch and clean:
        return
    held = ref[len("refs/heads/"):] if ref and ref.startswith("refs/heads/") else (ref or "a detached HEAD")
    if not on_branch:
        why = (f"{wt} is on {held}, not {branch}. "
               f"Those names share one worktree path, so this run will not remove it.")
    else:
        why = f"{wt} is on {branch} and has uncommitted changes. Refusing to remove a dirty worktree."
    raise Fail("error", [why])


def encoded_name(branch):
    """'/' becomes '__', then the first 8 hex digits of SHA-1(branch). a_/b and a/_b differ."""
    digest = hashlib.sha1(branch.encode("utf-8")).hexdigest()[:8]
    return f"{branch.replace('/', '__')}-{digest}"


def loop_name(branch):
    if "__" in branch:
        raise Fail("error", [f"branch {branch!r} contains '__'; '/' is encoded as '__'"])
    return encoded_name(branch)


def worktree_git_dir(wt):
    raw = must(["git", "rev-parse", "--absolute-git-dir"], wt).stdout.strip()
    return Path(raw)


def write_base(wt, sha):
    (worktree_git_dir(wt) / BASE_FILE).write_text(sha + "\n")


def read_base(wt, base):
    """Base commit this worktree started from, not the moving origin/<base>."""
    path = worktree_git_dir(wt) / BASE_FILE
    if path.is_file():
        sha = path.read_text().strip()
        if sha:
            return sha
    proc = run(["git", "merge-base", "HEAD", f"origin/{base}"], wt)
    if proc.returncode == 0 and proc.stdout.strip():
        sha = proc.stdout.strip()
        write_base(wt, sha)
        return sha
    parsed = run(["git", "rev-parse", f"origin/{base}"], wt)
    if parsed.returncode == 0 and parsed.stdout.strip():
        return parsed.stdout.strip()
    raise Fail("error", [f"cannot resolve base {base}"])


def setup_worktree(repo, base, branch):
    """Fetch origin. Fresh worktree at .loop/wt-<encoded-branch>, from origin/<base>."""
    canonical_branch(repo, branch)
    name, loop = loop_name(branch), repo / ".loop"
    wt = loop / f"wt-{name}"
    if not (repo / ".git").exists():
        raise Fail("error", [f"not a git repository: {repo}"])
    loop.mkdir(parents=True, exist_ok=True)
    must(["git", "fetch", "origin"], repo)
    consider_stale(repo, wt, branch)
    where = []
    if ref_exists(repo, f"refs/heads/{branch}"):
        where.append("local")
    if ref_exists(repo, f"refs/remotes/origin/{branch}"):
        where.append("origin")
    if where:
        raise Fail("branch-exists", [f"{branch} exists ({', '.join(where)})"])
    run(["git", "worktree", "prune"], repo)
    must(["git", "worktree", "add", "-b", branch, str(wt), f"origin/{base}"], repo)
    write_base(wt, must(["git", "rev-parse", "HEAD"], wt).stdout.strip())
    return name, loop, wt


def adopt_worktree(repo, wt, branch, base):
    """Reuse a worktree kept after turn-cap, timeout, or scope-violation. Never creates or removes it."""
    canonical_branch(repo, branch)
    name = loop_name(branch)
    loop = repo / ".loop"
    wt = Path(wt).expanduser().resolve()
    if not (repo / ".git").exists():
        raise Fail("error", [f"not a git repository: {repo}"])
    if not wt.is_dir():
        raise Fail("error", [f"resume worktree does not exist: {wt}"])
    ref = next((b for path, b in worktrees(repo) if same_path(path, wt)), None)
    if ref is None:
        raise Fail("error", [f"{wt} is not a worktree of {repo}"])
    if ref != f"refs/heads/{branch}":
        held = ref[len("refs/heads/"):] if ref and ref.startswith("refs/heads/") else (ref or "a detached HEAD")
        raise Fail("error", [f"{wt} is on {held}, not {branch}"])
    loop.mkdir(parents=True, exist_ok=True)
    # Pin the base before fetch. A missing file uses merge-base with the local
    # origin/<base>, which is still the commit this worktree was created from.
    if wt.exists() and not (worktree_git_dir(wt) / BASE_FILE).is_file():
        proc = run(["git", "merge-base", "HEAD", f"origin/{base}"], wt)
        if proc.returncode == 0 and proc.stdout.strip():
            write_base(wt, proc.stdout.strip())
    must(["git", "fetch", "origin"], repo)
    return name, loop, wt


def tip_differs(repo, wt, branch, base):
    """True when the branch or worktree HEAD is not the recorded base (Grok committed)."""
    where = wt if wt is not None and wt.exists() else repo
    if wt is not None and wt.exists():
        try:
            base_sha = read_base(wt, base)
        except Fail:
            return ref_exists(repo, f"refs/heads/{branch}")
    else:
        base_proc = run(["git", "rev-parse", f"origin/{base}"], where)
        if base_proc.returncode != 0:
            return ref_exists(repo, f"refs/heads/{branch}")
        base_sha = base_proc.stdout.strip()
    tips = []
    branch_proc = run(["git", "rev-parse", branch], repo)
    if branch_proc.returncode == 0:
        tips.append(branch_proc.stdout.strip())
    if wt is not None and wt.exists():
        head = run(["git", "rev-parse", "HEAD"], wt)
        if head.returncode == 0:
            tips.append(head.stdout.strip())
    return any(tip != base_sha for tip in tips)


def discard_created(repo, wt, branch):
    """Remove only the worktree and local branch this run created."""
    if wt is not None and (wt.exists() or any(same_path(path, wt) for path, _b in worktrees(repo))):
        proc = run(["git", "worktree", "remove", "--force", str(wt)], repo)
        if proc.returncode != 0 and wt.exists():
            raise RuntimeError((proc.stderr or "worktree remove failed").strip())
        if wt.exists() and (repo / ".loop").resolve() in wt.resolve().parents:
            shutil.rmtree(wt)
    run(["git", "worktree", "prune"], repo)
    if ref_exists(repo, f"refs/heads/{branch}"):
        proc = run(["git", "branch", "-D", branch], repo)
        if proc.returncode != 0:
            raise RuntimeError((proc.stderr or "branch -D failed").strip())


def footer(scopes):
    listed = "\n".join("- " + scope for scope in scopes)
    return ("\n\nEdit only files matching the scope globs:\n" + listed + "\n"
            "Never run git commit, git push, git checkout, or git reset. "
            "Run `cargo test` before finishing.\n")


def read_grok(text, acc):
    raw = (text or "").strip()
    data = None
    if raw:
        start, end = raw.find("{"), raw.rfind("}")
        chunk = raw if raw.startswith("{") else (raw[start:end + 1] if 0 <= start < end else "")
        try:
            data = json.loads(chunk) if chunk else None
        except json.JSONDecodeError:
            data = None
    if isinstance(data, dict) and isinstance(data.get("num_turns"), int):
        acc["turns"] = acc.get("turns", 0) + data["num_turns"]
    usage = data.get("usage") if isinstance(data, dict) else None
    if isinstance(usage, dict) and isinstance(usage.get("total_tokens"), int):
        acc["tokens"] = acc.get("tokens", 0) + usage["total_tokens"]
    return data


def hit_turn_cap(data):
    """True when Grok's JSON stopped for --max-turns."""
    if not isinstance(data, dict):
        return False
    if data.get("max_turns_reached") is True or data.get("type") == "max_turns_reached":
        return True
    return data.get("stopReason") == "max_turn_requests"


def stop_if_turn_cap(data, repo, wt, branch, base):
    """A turn cap with no commit keeps the tree. A commit is still grok-committed."""
    if not hit_turn_cap(data):
        return
    if tip_differs(repo, wt, branch, base):
        raise Fail("grok-committed", [
            f"HEAD of {branch} differs from the recorded base; keeping the branch and worktree"])
    raise Fail("turn-cap", [
        "grok hit --max-turns (max_turns_reached / stopReason max_turn_requests); committed nothing"])


def run_grok(wt, prompt, max_turns, out, acc, continue_, timeout_s):
    # -p takes the prompt on the command line. --prompt-file hangs headless here.
    cmd = ["grok", "-p", prompt, "--max-turns", str(max_turns), "--no-subagents",
           "--disable-web-search", "--always-approve", "--output-format", "json"]
    if continue_:
        cmd.insert(1, "--continue")
    try:
        proc = run(cmd, wt, timeout=timeout_s, new_session=True)
    except subprocess.TimeoutExpired as exc:
        text = as_text(exc.stdout)
        out.write_text(text)
        read_grok(text, acc)
        raise Fail("timeout", [f"grok timed out after {timeout_s // 60} min"])
    except KeyboardInterrupt:
        text = ACTIVE.get("partial") or ""
        out.write_text(text)
        read_grok(text, acc)
        raise
    out.write_text(proc.stdout or "")
    data = read_grok(proc.stdout, acc)
    # A turn cap is not a generic editor failure, even when the process exits non-zero.
    if hit_turn_cap(data) or proc.returncode == 0:
        return data
    lines = [str(data["message"])] if isinstance(data, dict) and data.get("message") else []
    lines += (proc.stderr or "").strip().splitlines()
    raise Fail("grok-error", (lines or [f"grok exited {proc.returncode}"])[-40:])


def changed_files(wt):
    # -uall lists every new file; plain porcelain collapses a new directory to "dir/".
    parts = must(["git", "status", "--porcelain", "-z", "-uall"], wt).stdout.split("\0")
    files, index = [], 0
    while index < len(parts):
        item = parts[index]
        index += 1
        if len(item) < 4:
            continue
        status, path = item[:2], item[3:]
        files.append(path)
        if "R" in status or "C" in status:  # old path, NUL, new path
            if index < len(parts) and parts[index]:
                files.append(parts[index])
            index += 1
    uniq = []
    for path in files:
        if path not in uniq:
            uniq.append(path)
    return uniq


def outside_scope(files, scopes):
    return [path for path in files if not any(fnmatch.fnmatch(path, glob) for glob in scopes)]


def tracked_files(wt):
    return [path for path in must(["git", "ls-files", "-z"], wt).stdout.split("\0") if path]


def scope_unmatched(tracked, changed, scopes):
    """Globs that match no tracked path and no path the editor changed."""
    unmatched = []
    for glob in scopes:
        if any(fnmatch.fnmatch(path, glob) for path in tracked):
            continue
        if any(fnmatch.fnmatch(path, glob) for path in changed):
            continue
        unmatched.append(glob)
    return unmatched


def note_unmatched(state, wt, scopes, changed=None):
    """Record scope_unmatched when a --scope pattern hits nothing we can see."""
    if wt is None or not Path(wt).exists():
        return
    try:
        tracked = tracked_files(wt)
        if changed is None:
            changed = changed_files(wt)
    except Fail:
        return
    unmatched = scope_unmatched(tracked, changed, scopes)
    if unmatched:
        state["scope_unmatched"] = unmatched
    else:
        state.pop("scope_unmatched", None)


def trim_failures(text, limit=40):
    """Lines containing FAILED, panicked, or error, plus the five lines after each."""
    lines, kept, seen = text.splitlines(), [], set()
    for index, line in enumerate(lines):
        if not any(key in line for key in FAIL_KEYS):
            continue
        for follow in range(index, min(index + 6, len(lines))):
            if follow not in seen:
                seen.add(follow)
                kept.append(lines[follow])
                if len(kept) >= limit:
                    return kept
    return kept


def run_checks(repo, wt, cargo_timeout):
    env = os.environ.copy()
    env["CARGO_TARGET_DIR"] = str((repo / ".loop" / "target").resolve())
    env["CARGO_TERM_COLOR"] = "never"
    minutes = cargo_timeout // 60
    try:
        test = run(["cargo", "test"], wt, env, timeout=cargo_timeout, new_session=True)
    except subprocess.TimeoutExpired:
        raise Fail("timeout", [f"cargo test timed out after {minutes} min"])
    try:
        clippy = run(["cargo", "clippy", "--all-targets", "--", "-D", "warnings"], wt, env,
                     timeout=cargo_timeout, new_session=True)
    except subprocess.TimeoutExpired:
        raise Fail("timeout", [f"cargo clippy timed out after {minutes} min"])
    chunks = [part.strip("\n") for part in (test.stdout, test.stderr, clippy.stdout, clippy.stderr)
              if part and part.strip("\n")]
    blob = "\n".join(chunks)
    passed = failed = ignored = 0
    for match in TEST_RESULT.finditer((test.stdout or "") + "\n" + (test.stderr or "")):
        passed += int(match.group(1))
        failed += int(match.group(2))
        ignored += int(match.group(3))
    lines = trim_failures(blob)
    ok = test.returncode == 0 and clippy.returncode == 0
    if not ok and not lines:
        lines = [ln for ln in blob.splitlines() if ln.strip()][-40:]
    return ok, {"passed": passed, "failed": failed, "ignored": ignored}, clippy.returncode == 0, lines


def diffstat(wt, committed=False):
    cmd = (["git", "show", "-1", "--format=", "--shortstat"] if committed
           else ["git", "diff", "--shortstat", "HEAD"])
    line = " ".join((run(cmd, wt).stdout or "").split())
    if committed:
        return line
    n = sum(1 for path in run(["git", "ls-files", "--others", "--exclude-standard"], wt).stdout.splitlines() if path)
    if n and line:
        return f"{line}; {n} untracked"
    return f"{n} untracked" if n else line


def mentions_grok(msg_file):
    return GROK_WORD.search(msg_file.read_text()) is not None


def stage(wt, files):
    # git add -A -- <old> fails after git mv or git rm: the old path is gone.
    # lexists: a re-pointed or dangling symlink still exists and must not be staged as a deletion.
    present = [path for path in files if os.path.lexists(os.fspath(wt / path))]
    missing = [path for path in files if not os.path.lexists(os.fspath(wt / path))]
    if present:
        must(["git", "add", "-A", "--"] + present, wt)
    if missing:
        must(["git", "rm", "--cached", "--ignore-unmatch", "-q", "--"] + missing, wt)


def commit_trailers(session):
    text = COAUTHOR
    session = (session or "").strip()
    if session:
        text += f"Claude-Session: {session}\n"
    return text


def commit_and_push(wt, loop, name, branch, base, files, msg_file, identity, state, session_trailer=""):
    # Names and emails come from the environment, never from git config.
    head = must(["git", "rev-parse", "HEAD"], wt).stdout.strip()
    base_sha = read_base(wt, base)
    current = must(["git", "rev-parse", "--abbrev-ref", "HEAD"], wt).stdout.strip()
    if head != base_sha or current != branch:
        raise Fail("grok-committed", [f"HEAD {head}", f"base {base_sha}", f"branch {current}"])
    author, committer = IDENTITIES[identity]
    env = os.environ.copy()
    env.update(GIT_AUTHOR_NAME=author[0], GIT_AUTHOR_EMAIL=author[1],
               GIT_COMMITTER_NAME=committer[0], GIT_COMMITTER_EMAIL=committer[1])
    system = "macOS" if platform.system() == "Darwin" else platform.system()
    tests = state["tests"]
    evidence = (f"Evidence: on {system} ({platform.machine()}), "
                f"cargo test {tests['passed']} passed, {tests['failed']} failed; "
                "clippy --all-targets -D warnings clean.")
    body = msg_file.read_text().rstrip() + "\n\n" + evidence + "\n"
    if identity == "browser":
        body += "\n" + commit_trailers(session_trailer)
    (loop / f"{name}-commit-msg.txt").write_text(body)
    stage(wt, files)
    must(["git", "commit", "-F", str(loop / f"{name}-commit-msg.txt")], wt, env)
    state["commit"] = must(["git", "rev-parse", "--short", "HEAD"], wt).stdout.strip()
    state["diffstat"] = diffstat(wt, True)
    emails = must(["git", "log", "-1", "--format=%ae%n%ce"], wt).stdout.splitlines()
    if emails != [author[1], committer[1]]:
        got = (emails + ["", ""])[:2]
        raise Fail("identity-wrong", [f"author {got[0]}", f"committer {got[1]}"])
    rev = [line for line in must(["git", "rev-list", f"{base_sha}..{branch}"], wt).stdout.splitlines() if line]
    if len(rev) != 1:
        raise Fail("grok-committed", [f"{len(rev)} commits on {base_sha}..{branch}"])
    proc = run(["git", "push", "-u", "origin", branch], wt)
    if proc.returncode != 0:
        raise Fail("error", (proc.stderr or proc.stdout or "push failed").strip().splitlines()[-40:])
    state["status"] = "committed"


def record_files(state, wt):
    if wt is None or not wt.exists():
        return
    try:
        state["files"], state["diffstat"] = changed_files(wt), diffstat(wt)
    except Fail:
        pass


def emit(summary, state, acc):
    for key in ("turns", "tokens"):
        if key in acc:
            state[key] = acc[key]
    text = json.dumps(state, indent=2) + "\n"
    if summary is None:
        sys.stdout.write(text)
        return
    if summary.parent.exists() or (summary.parent.parent / ".git").exists():
        summary.parent.mkdir(parents=True, exist_ok=True)
        summary.write_text(text)
    sys.stdout.write(text)


def main(argv=None):
    args = parse_args(argv)
    repo = args.repo.expanduser().resolve()
    # A branch that already contains '__' cannot have a collision-free .loop name.
    name = None if "__" in args.branch else encoded_name(args.branch)
    summary = None if name is None else repo / ".loop" / f"{name}-summary.json"
    state = {"status": "error", "branch": args.branch, "commit": None, "grok_runs": 0, "files": [],
             "diffstat": "", "tests": {"passed": 0, "failed": 0, "ignored": 0}, "clippy_ok": None,
             "failures": []}
    acc, wt, code, created, interrupted = {}, None, 1, False, False
    signal.signal(signal.SIGTERM, on_term)
    try:
        # Before fetch, worktree, or the editor, including on --dry-run.
        if mentions_grok(args.message):
            raise Fail("message-mentions-grok", ["message contains grok"])
        if args.resume_worktree is not None:
            name, loop, wt = adopt_worktree(repo, args.resume_worktree, args.branch, args.base)
        else:
            name, loop, wt = setup_worktree(repo, args.base, args.branch)
            created = True
        summary = loop / f"{name}-summary.json"
        if not args.dry_run:
            prompt = args.brief.read_text() + footer(args.scopes)
            (loop / f"{name}-prompt.md").write_text(prompt)
            state["grok_runs"] = 1
            data = run_grok(wt, prompt, args.max_turns, loop / f"{name}-grok-1.json", acc,
                            args.resume_worktree is not None, args.timeout_min * 60)
            stop_if_turn_cap(data, repo, wt, args.branch, args.base)
        retries, run_no = args.retries, state["grok_runs"]
        while True:
            files = changed_files(wt)
            state["files"], state["diffstat"] = files, diffstat(wt)
            note_unmatched(state, wt, args.scopes, files)
            bad = outside_scope(files, args.scopes)
            if bad:
                raise Fail("scope-violation", ["out of scope: " + path for path in bad])
            ok, tests, clippy_ok, failures = run_checks(repo, wt, args.cargo_timeout_min * 60)
            state["tests"], state["clippy_ok"] = tests, clippy_ok
            state["failures"] = [] if ok else failures
            files = changed_files(wt)
            state["files"], state["diffstat"] = files, diffstat(wt)
            note_unmatched(state, wt, args.scopes, files)
            bad = outside_scope(files, args.scopes)
            if bad:
                raise Fail("scope-violation", ["out of scope: " + path for path in bad])
            if ok:
                if args.dry_run:
                    state["status"] = "dry-run"
                else:
                    # A clean tree is no-changes only when HEAD and the branch are still ours.
                    # Grok's own commit leaves no porcelain, and no-changes would delete that branch.
                    head = must(["git", "rev-parse", "HEAD"], wt).stdout.strip()
                    base_sha = read_base(wt, args.base)
                    current = must(["git", "rev-parse", "--abbrev-ref", "HEAD"], wt).stdout.strip()
                    if head != base_sha or current != args.branch:
                        raise Fail("grok-committed",
                                   [f"HEAD {head}", f"base {base_sha}", f"branch {current}"])
                    if not files:
                        raise Fail("no-changes", ["no changes to commit"])
                    commit_and_push(wt, loop, name, args.branch, args.base, files, args.message,
                                    args.identity, state, args.session_trailer)
                break
            if args.dry_run or retries <= 0:
                raise Fail("checks-failed", failures)
            retries, run_no = retries - 1, run_no + 1
            state["grok_runs"] = run_no
            fix = "\n".join(failures) + "\n\nfix this; same rules\n"
            (loop / f"{name}-fix-{run_no}.txt").write_text(fix)
            data = run_grok(wt, fix, args.max_turns, loop / f"{name}-grok-{run_no}.json", acc, True,
                            args.timeout_min * 60)
            stop_if_turn_cap(data, repo, wt, args.branch, args.base)
        code = 0 if state["status"] in ("committed", "dry-run") else 1
    except Fail as exc:
        state["status"], state["failures"] = exc.status, exc.failures
        note_unmatched(state, wt, args.scopes)
        if exc.status in ("turn-cap", "timeout", "scope-violation") and wt is not None:
            state["worktree"] = str(wt.resolve())
            state["branch"] = args.branch
        if exc.status in ("grok-error", "timeout", "turn-cap", "scope-violation"):
            record_files(state, wt)
    except KeyboardInterrupt:
        interrupted = True
        state["status"], state["failures"] = "error", ["interrupted"]
        record_files(state, wt)
    except Exception as exc:  # noqa: BLE001
        state["status"], state["failures"] = "error", [str(exc)]
    # scope-violation stays (like turn-cap). A HEAD that already left the recorded
    # base is still reclassified as grok-committed, and the worktree is kept.
    keep_violation = created and state["status"] == "scope-violation"
    if keep_violation or (created and (interrupted or state["status"] in DISCARD)):
        if tip_differs(repo, wt, args.branch, args.base):
            state["status"] = "grok-committed"
            state["failures"] = list(state["failures"]) + [
                f"HEAD of {args.branch} differs from the recorded base; keeping the branch and worktree"]
        elif not keep_violation:
            try:
                discard_created(repo, wt, args.branch)
            except Exception as exc:  # noqa: BLE001
                state["failures"] = list(state["failures"]) + [f"cleanup: {exc}"]
    emit(summary, state, acc)
    return code


if __name__ == "__main__":
    sys.exit(main())
