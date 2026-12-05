# Milestone plan (draft for the Human): the CEF probe, in `mako-browser`

**Status:** draft, 2026-11-24. Replaces the approved M5.5 plan's step 1 (2026-11-23) in three ways, which need the Human's yes:
1. **Where:** the probe is the first work in the new private repo `andy-emerson/mako-browser`, not a branch of the current browser.
2. **What it serves:** a browser for web-app development, where Chromium is both the browsing engine and the test environment. So DevTools and the remote-debugging protocol are now probe questions (P9), and so is the gap between CEF and Chrome (P10).
3. **What follows a pass:** not step 2 (CEF as a second engine in the current browser), but planning `mako-browser` itself, with the current browser as its oracle.

Nothing here is built. The probe's code is throwaway, kept on a branch for reference.

## The claim

These questions are answered with measurements, on Linux and on the Human's Mac, from a minimal CEF window built with cef-rs (tauri-apps/cef-rs, Rust):

| # | Question | How it's answered |
|---|---|---|
| P1 | Does cef-rs build and run a window that loads a page, on Linux and macOS? | Built and launched on both; screenshots. |
| P2 | What does macOS packaging take: helper apps, the framework, signing, notarization? | Built, signed and launched as an .app on the Mac; the steps written down. Notarization needs a paid Apple Developer account: done if there is one, otherwise written down as unchecked. |
| P3 | How big is the app, in megabytes? | The .app and the Linux bundle measured: compressed, installed. |
| P3b | How many lines would we maintain? | An estimate from P7's marking, with the probe's own glue as evidence of what a section shrinks to; the oracle's count beside it. Reported, not judged. |
| P4 | What does one Chromium security update cost us? | The probe updated from one CEF release to the next, timed; CEF's release cadence from its own record. |
| P5 | Do the pain points go away? | One download with pause and resume; find with a match count; a page's favicon; two profiles, saved and in memory; a JavaScript dialog; full screen; a drag out of a page. Each works the same on both systems, or doesn't. |
| P6 | Can content blocking work, and be switched per page? | One EasyList rule blocks a request through CEF's request hook, and the same page in the other profile isn't blocked (the trust toggle's shape). The matcher options written down: our own, or an existing one such as Brave's adblock-rust (a decision for the Human). |
| P7 | How much platform-specific code is left? | Each platform-specific piece the oracle has marked: provided by CEF, glue only, or still ours. |
| P8 | Privacy defaults | What Chromium contacts on its own (component updates, safe browsing, metrics), with CEF's defaults, from a network capture on Linux; and what can be turned off. |
| **P9** | **Do the developer's tools work?** | Chrome DevTools opens on a page (docked or in its own window) on both systems; the remote-debugging protocol answers, and Playwright connects to the probe over CDP (`connectOverCDP`), opens a page and reads its title. |
| **P10** | **How far is CEF from Chrome?** | One test page run in the probe and in Chrome stable on each system, reporting: the Chromium version, the user agent, media codecs (`MediaSource.isTypeSupported` for H.264, AAC, VP9, AV1, Opus), DRM (EME), and a short list of Chrome-only APIs. The difference is listed. Reported, not judged: it is what the README must say honestly. |

## Pass and fail, set before the probe

The probe passes only if all of these hold:
- **P1, P2:** it works on both systems without private interfaces or patching CEF.
- **P5:** at least five of the seven pain points work the same on both systems.
- **P6:** blocking is possible at request time, per profile.
- **P7:** at least half of the platform-specific code would go.
- **P9:** DevTools and a CDP connection both work on both systems.

It fails if any of these happens:
- macOS packaging can't be made to work reliably;
- the update cost is more than about a day per Chromium release;
- P8 shows contact that can't be turned off.

Size (P3), lines (P3b) and the gap with Chrome (P10) are reported, not judged: the Human weighs them.

## Evidence

The probe report, `docs/reviews/probe.md` in `mako-browser`, with each answer and how it was measured, and the probe's branch kept. The report is a developer document; nothing written for users mentions the oracle.

## Tasks, in order

1. **Repo setup** (doc pass): AGENTS.md copied unchanged, CLAUDE.md pointing to it, the proprietary notice (done by the Human), a README stub.
2. **P1 on Linux:** cef-rs window, a page loaded. CEF's binaries are large (about 1 GB unpacked); the Linux workspace's disk is tight, so old worktrees and build folders of the current browser are cleared first (kept: `m5/merge` and its build).
3. **P5, P6, P8, P9, P10 on Linux,** as far as Linux answers them.
4. **P1, P2, P5, P9, P10 on the Mac,** through the same build loop as M5's (the Human launches; a few minutes of his time for P2's signing and P9's DevTools).
5. **P4:** the update, timed.
6. **P3, P3b, P7:** measured and marked.
7. **The report,** reviewed by a fresh reader against the measurements; then the Human's go or no-go.

About 1–2 days.

## Stops (the Human)

- A pass or fail criterion that can't be measured as written.
- Anything that would need a private interface or a patched CEF.
- The report: go or no-go, and, on go, planning `mako-browser` (its WHAT, WHY and HOW, with the core principles carried and the derived ones reconsidered).

## Not decided here

- The matcher for content blocking (P6 lists options).
- Which of Chromium's own features replace ours: PDF viewer, spellcheck, and more.
- How updates reach users.
- Windows.
- The new repo's stack and form (literate sources or not) beyond the probe.
