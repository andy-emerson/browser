# Milestone plan: Chromium on the Mac (draft for the Human's approval)

**Milestone (proposed "C1"):** the Mac build of Mako runs on stock CEF (Alloy style) instead of WKWebView, for the demo's core: lanes and the sidebar (Open · History · Favorites), pages loading with Back/Forward/Reload, the terminal, and the Settings window with the trust toggle. Linux stays on WebKitGTK until a later milestone (B, Mac first).

**Checkpoint:** the pre-demo, 6 Dec. A rough core is enough; it sets direction. **Fallback:** the WebKit Mac build (`m6/merge`) stays buildable and is what's demoed if C1 isn't ready.

## Decisions

Closed (the Human, 2026-11-25):
- Go: Chromium, stock CEF, Alloy style; our own Chromium build rejected (size cut ~10–20%, estimated, for a build each update).
- Mac first; Linux later.
- WebView2 goes.
- Built on the Human's linked laptop; Grok may write or review self-contained tasks, accepted only on our evidence and review.

Deferred (named stops):
- **D3 — does tao stay?** CEF can own the window (the probe did); tao/muda may still carry the window and menus. Stop at task 2 if neither works cleanly.
- **Developer ID** — not needed for the Human's own laptop; needed before users download (and for passkeys). Stop before any build is given to anyone else.
- **Windows** — stays "designed for" on CEF, or dropped? Not gating C1.
- **The ping block's default** — block (recommended); needed before the demo.

Process departure, for the Human's yes: **M6's review (docs) waits until after 6 Dec.** M6's code is merged and its full suite ran (3950/1, a load flake); the review is mostly doc drafting, deferred to save budget.

## Tasks

| # | Claim | Evidence | Depends on |
|---|---|---|---|
| 0 | The laptop builds and runs the probe's CEF app | the build loop's log: built, signed ad hoc, the probe's readings pass | laptop linked |
| 1 | Mako's Mac wrapper is a CEF wrapper: the window, a lane's content view, our trusted pages (bar, sidebar) as views, placed and resized | compiles; unit tests pass; a launch screenshot shows the launcher, bar and sidebar | 0 |
| 2 | Pages load, with Back, Forward, Reload, the address and title in the bar; the bar and sidebar messages work as on WebKit | unit tests; a scripted launch log (load_end, title, back); the Human's check | 1 |
| 3 | The terminal lane works (our page and the pty, unchanged) | a launch log of a shell's output; the Human types a command | 1 |
| 4 | Settings window and the trust toggle: untrusted pages in an in-memory store, trusted in the on-disk one; the ping blocked | unit tests; a check that a cookie survives a restart only when trusted; the P8 capture | 2 |
| 5 | Mac menus and keys for the core (⌘T, ⌘W, ⌘L, ⇧⌘], ⌘,) | the Human's check | 2, D3 |
| 6 | The pre-demo build: the core list checked by the Human on the laptop | his check list, recorded | 2–5 |

Parallel, by Grok (separate branch, works on either engine): **M9's first slice — Markdown files** (D47: parsed in Rust, shown in a view that runs no scripts). Brief: `claude/plans/grok-markdown-brief.md`.

## What is not in C1

VoiceOver, two screens, downloads, find, printing, favorites' drag order, the popup, tables, Linux on CEF, packaging for others. The Linux integration suite keeps guarding the shared code (the UI model, our pages); the Mac has no automated suite (unit tests and the Human's checks only) — a stated gap.

## Estimate (judgement)

Core on the Mac, rough: 1½–3 weeks of work; the budget before 6 Dec is about one weekly allowance. Unchecked: CEF's Mac behaviour for menus, keys and focus beyond the probe.
