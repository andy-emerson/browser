# Handoff, 2026-11-26 evening: Mako M6 in progress

Read this, then `claude/reviews/M6-agent-decisions.md` (all rulings and calls, newest last), `claude/plans/M6-amendment-2026-11-26.md` (what's left), and the repo's AGENTS.md. Priorities from the Human: the deadline (pre-demo 6 Dec, demo mid-December); **Claude tokens are scarce, Grok's are not; standards unchanged.**

## How work runs now
- **Grok writes all code; Claude reviews.** Grok Build runs on the Human's linked laptop (Samantha's Intel MacBook Pro, macOS 15.7; the Claude desktop app links it to the session). The session's device shell is a **Linux sandbox** with only `~/browser` mounted at `~/mnt/browser`; Mac programs (git with the Human's GitHub login, gh, cargo, grok) run only through the **job loop**: two Terminal tabs run `bash ~/browser/.loop/loop.sh` (queue 1: `.loop/request` + `.loop/job-N.sh` → `.loop/result-N.log`) and `bash ~/browser/.loop/loop.sh grok` (queue 2: `request-grok`, `job-grok-N.sh`, `result-grok-N.log`). Write the job script, then the number into the request file. `.loop/` is git-ignored. Jobs end with an `osascript` notification.
- **`tools/grokjob.py`** (in the repo) runs one task: worktree on a new branch from `--base`, Grok edits only `--scope` files, the script runs cargo test + Clippy itself, retries twice, commits with the repo's identity, pushes, writes a JSON summary. Run with `PATH=~/.mako-work/bin-med:$PATH` (Grok at medium reasoning effort; `bin` = low). Briefs live in `~/browser/.loop/briefs/`. **Known flaw:** at Grok's turn cap the script deletes the worktree and the work is lost — give big tasks high `--max-turns` (150) or split them; fixing this is a todo.
- **Mac builds check only macOS + shared code;** Linux code (`src/wrapper/linux.md`) must be checked on Linux: the cloud workspace runs `cargo test`, Clippy and `tests/integration/run.py` scenarios (env: CARGO_TARGET_DIR=<scratchpad>/target-active CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=line-tables-only CARGO_BUILD_JOBS=2; each run in its own worktree).
- Per batch: Linux tests + one narrow fresh Claude review (≤300 words, diff only), then merge into `m6/merge` with `--no-ff` from the cloud (push works), check the tree equals the branch head, then delete branches **through the loop** (the cloud session can't delete on GitHub). Don't delete a branch another running job is based on.
- **Identity:** `browser`: author Andy Emerson <156483017+andy-emerson@users.noreply.github.com>, committer Claude <noreply@anthropic.com>, trailers `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` + `Claude-Session: …`. `mako-browser`: author = committer = Andy (noreply), no trailers. Grok is never credited. The laptop's git config is Samantha's: never use it; set identity per commit.

## State at hand-off
- `m6/merge` = `5f618aa` (T39 review fixes, T40 Clear History + Mac gear merged; build open on the laptop).
- Running/queued on the laptop (overnight, no Claude involvement):
  - queue 1, job 25: **T42** review follow-ups (Linux Settings close under chooser, `trusted`→keeps-site-data rename, blank-swap record ends on a refused load) → branch `m6/t42-review-followups`. Linux code edited blind: check on Linux.
  - queue 2, job 14: **T41a** Favorites sections, Rust model + `favorites.toml` v3 → `m6/t41a-favorites-sections-model` (based on `m6/t40c-clear-names`, kept on origin for that).
  - queue 2, job 15 (chained): **T41b** Favorites sections in the sidebar → `m6/t41b-…`, then **T43** drag onto Favorites tab + right-click lane menu + launcher shows every favorite → `m6/t43-…`. Stops if a step doesn't commit.
- Results: `~/mnt/browser/.loop/result-25.log`, `result-grok-14.log`, `result-grok-15.log`, and `…-summary.json` files.

## Next (morning)
1. Read the results; for each committed branch: Linux cargo test + Clippy + touched scenarios, one narrow review; fix rounds through Grok; merge in order T41a → T41b → T43, and T42.
2. Build on the laptop (job: `cd ~/browser/.loop/wt && git checkout --detach origin/m6/merge && cargo build` then launch `target/debug/mako-browser`; CARGO_TARGET_DIR=~/browser/.loop/target) and ask the Human to try Favorites sections, drag/right-click favoriting, the launcher.
3. M6's second review (full Linux suite in its own worktree, Mac compile, the changed Mac checks, a project-wide review), then the doc review (drafts for the Human, one doc at a time), then the Chromium plan (`claude/plans/chromium-mac.md`, to be rewritten: repo `mako-browser`, Grok writes).
4. Todos: grokjob keeps the worktree at the turn cap; D1 prose (main.md ~5817, linux.md ~70) in the doc pass; weak " x " history-filter test; T40b notes (the sidebar pushes twice after a clear; a scenario cites an old commit).
