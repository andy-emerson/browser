# Brief for Grok Build: a capability probe (run on the Human's Mac laptop)

You are helping build Mako, a Rust web browser (private repo `andy-emerson/browser`). This is a short probe of what you can do on this laptop. Each step has a check; report honestly, including what failed or what you could not do. Your report is a claim and will be checked against the repository.

Do the steps in order. If a step fails, record why and continue with the next one that doesn't depend on it.

1. **Commands.** Run and record the output of: `sw_vers`, `uname -m`, `sysctl -n hw.ncpu hw.memsize`, `df -h ~`, `xcode-select -p`, `rustc --version`, `cargo --version`, `git --version`, `gh auth status`.
2. **The repository.** Clone `andy-emerson/browser` into `~/Mako/browser` and check out `m6/merge`. Record `git log -1 --format='%H %s'`.
3. **A Mac build.** In that clone: `cargo build`, then `cargo test 2>&1 | tail -40`, then `cargo clippy --all-targets 2>&1 | tail -20`. Record the times (`time`), the test totals and any errors exactly. Do not change any code to make them pass.
4. **A long job.** Start `cargo build --release` in the background, keep working on step 5 while it runs, then come back and record its result. Say how you tracked it.
5. **Reading the project's style.** Read `src/lib.md` and `src/wrapper/mod.md`. In at most ten lines, say how the code is organised (literate Markdown tangled into Rust, and where tangling happens), and name one rule the code follows that you found by reading.
6. **Git, the house way.** Create the branch `grok/probe` from `m6/merge`. Add one file, `probe/grok-report.md`, holding your full report (every step's output). Commit it with the author `Andy Emerson <156483017+andy-emerson@users.noreply.github.com>` (use no other email anywhere), a subject that states what is now true, and a last line `Evidence: <what you ran and what it showed>`. Push the branch. Never push to `m6/merge` or `main`.
7. **Limits.** At the end of the report, answer plainly: How long can you keep working in one session? Can you run while the Human is away? Can you see the screen or take a screenshot of an app you launched (try: launch `target/debug/mako-browser`, take a screenshot with `screencapture -x ~/Mako/shot.png`, quit it)? What did you need the Human for?

Report to the Human: the branch and commit, a short summary, and anything you could not do.
