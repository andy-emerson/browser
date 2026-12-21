# The CEF probe's program and tools (M5.5, 2026-11-24 to 25)

What's kept from the probe branch `probe/cef`, so its checks can be run again. The report is `docs/archive/project/reviews/cef-probe-report.md`; it is the evidence behind D187, and it records every result. The raw logs, screenshots and the migration slice the report quotes were not kept: the report states what they showed.

- `probe/`: the probe program, a minimal CEF window (`src/main.rs`, `src/mac.rs`, `src/bin/probe_helper.rs`), and `server.py`, the test pages. The tools run this program, so it's kept with them.
- `tools/`: the checks.
  - **`p8-run.sh` with `logproxy.py`, `p8-strace.py` and `netlog-hosts.py`:** what Chromium contacts on its own. The Human ruled on 2026-11-25 that blocking such contact counts as switching it off, **re-checked at every CEF update**; this is that re-check. `seeds/` holds the profile seeds it uses.
  - **`p10-run.js` with `p10-cdp.js`, `p10-diff.py` and `../p10.html`:** which video and audio formats play, compared with Chrome. Worth re-running at CEF updates (the probe's P10: no H.264, AAC, HEVC or Widevine in stock CEF).
  - `p2-hostblock.sh`, `p2-netlog-updater.py`: blocking a host the browser contacts by itself, and the update check.
  - `p3-sizes.sh`: the sizes of the stripped bundle. `p4-linux-build.sh`: the Linux build.
  - `p9-*.js`, `cdp.py`: navigation and new pages, driven over the DevTools protocol.
  - `ax.swift`, `drag.swift`, `mac-job.sh`, `mac-only`: driving the Mac.
  - `netlog-errors.py`: errors in a Chromium net log.

The scripts carry the paths of the machine they ran on (`/home/claude/cef-probe`, `probe/out/`). Before re-running one, point those at a checkout of this folder.
