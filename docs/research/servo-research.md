# Servo as an engine for Mako (research notes, 2026-12-20)

Gathered in conversation with the Human while weighing a reopening of D93 (Servo). Web sources were read on 2026-12-20; figures are as those sources gave them, and anything inferred is marked **unchecked**. Nothing here closes a decision.

## Why it came up

The Human's reasons: Servo is written in Rust, as Mako is, so it embeds as an ordinary Rust library; it runs on macOS, Linux and Windows; and many developers watch it while almost nothing general-purpose is built on it, so a developer-minded browser on Servo would be among the first.

## State of the engine

- **Releases:** monthly. v0.9.0 on 2026-12-11 (585 commits; Google Docs compatibility; Speedometer 3.1 up 55% on September's release) ([FOSSwire](https://fosswire.org/news/servo-09-release-delivers-585-commits-and-improved-webgpu-su)). v0.7.0 held September's 527 commits ([servo.org](https://servo.org/blog/2026/11/05/september-in-servo/)).
- **Embedding:** published to crates.io as a library from 0.1.0 (2026-04-13), with a long-term-support variant (**unchecked** here beyond secondary reports read in conversation).
- **Web Platform Tests score** (Servo's dashboard, as read by a community member): 65.3% → 67.6% from 2026-11-28 to 2026-12-12, sub-score 93.7% ([programming.dev](https://programming.dev/post/60721584)). One analysis had 62.4% in February 2026 ([webtransitions.org](https://webtransitions.org/servo-readiness/)). So about 5 points in ten months, slower than the 3.7 points a quarter that analysis measured for 2025, while commit counts grew. The test suite grows with the web, so the score chases a moving target.
- **A projection:** the same analysis says Servo completes about 22 web features a year at production quality while the "widely available" set grows by about 52, and at that pace plateaus near 80% by about 2037; parity would need about 44 full-time engineers ([webtransitions.org](https://webtransitions.org/servo-readiness/)). One group's model.
- **Funding:** under $8,000 a month in donations in June 2026, short of a $10,000 goal ([wpnews](https://wpnews.pro/news/servo-browser-engine-continues-making-much-progress-on-less-than-8k-monthly)).
- **Popularity:** `servo/servo` had 38,631 GitHub stars on 2026-11-24, about 3,750 forks; 67 contributors in the November report (secondary sources read in conversation).
- **Language:** mostly Rust (layout, style, rendering). JavaScript runs on SpiderMonkey, Firefox's C++ engine, through Rust bindings; media uses C libraries such as GStreamer.

## Size (measured on the Human's Mac, 2026-12-20, jobs 119–120)

| Build | Size |
|---|---|
| Mako, WebKit build (release app) | 30 MB; the program 32 MB |
| Servo v0.9.0 demo browser, macOS `Servo.app` | 262 MB: program 117 MB, bundled media libraries about 145 MB (GStreamer, FFmpeg twice at 31 MB each, MoltenVK) |
| Servo v0.9.0 demo browser, Linux | program 134 MB, not stripped (media from the system) |
| Mako, CEF build | 350 MB, a debug build (release not weighed) |

These are compiled release builds as published. A minimal test program pulling in the `servo` crate came to 15 MB, but it used too little of Servo to be meaningful. So a Servo build of Mako would carry an engine of about 117 MB on the Mac before any trimming, against none today.

## What's built on it

Servo's showcase lists browser UIs (Beaver Browser, Cuervo, Kumo, Moto, servoshell, Verso) and embedding kits for GTK, Qt and Slint ([servo.org/made-with](https://servo.org/made-with/)). None is a mature daily browser:
- **servoshell**, Servo's own demo browser (egui UI), maintained in Servo's repository and so always current; "very limited … largely for demo purposes" ([Phoronix](https://phoronix.com/news/Servo-0.3-Released)).
- **Verso**, built by a member of Servo's steering committee, archived 2025-10-08 because it couldn't keep pace with Servo's revisions "due to limited manpower and funding"; Apache-2.0/MIT ([GitHub](https://github.com/versotile-org/verso)). Funded by NLnet's NGI Zero Core.
- **Moto**, a servoshell fork exploring bookmarks, history, passwords, downloads and WebExtensions; says it "has not been tracking the latest upstream changes to Servoshell for quite some time" ([GitHub](https://github.com/moto-browser/moto)).
- **Servo GTK**, a GTK 4 widget by Ignacio Casal Quinteiro (Amazon) ([blog](https://blogs.gnome.org/nacho/?p=6845)); Mako's Linux side is GTK 3, so it doesn't drop in.

## Embedding routes close to Mako's stack (Rust, tao, several views)

| Project | State |
|---|---|
| `tauri-runtime-verso` (Tauri's official experiment) | Servo in a separate process; git-only; stalled since Verso's archiving ([Tauri blog](https://v2.tauri.app/blog/tauri-verso-integration/), [discussion](https://github.com/orgs/tauri-apps/discussions/15546)) |
| Airodonack's `tauri-runtime-servo` | 0.1.0, Linux X11 only; windows and menus through tao, several windows, child webviews; not yet pickers, context menus, `window.open`, drag and drop, macOS or Windows ([GitHub](https://github.com/Airodonack/tauri-runtime-servo)) |
| copse-dev's `tauri-runtime-servo` | experimental; patches Servo for gaps (reported in conversation) |
| legatus-ai's `tauri-runtime-servo` | Phase 0 scaffold; the Tauri runtime trait is about 130 methods ([GitHub](https://github.com/legatus-ai/tauri-runtime-servo)) |

None mentions content blocking, per-page stores or downloads, which Mako's trust model needs. One team reported a Servo contribution policy barring LLM-generated patches (**unchecked** at the source); the Human isn't concerned about sending fixes upstream.

## Blitz

The Dioxus team's "radically modular HTML/CSS rendering engine": Stylo, Taffy, Parley and Vello, no JavaScript, alpha releases ([GitHub](https://github.com/DioxusLabs/blitz)). It can't browse the web; it could one day draw script-free pages of Mako's own, such as the Markdown preview (**judgement**).

## Estimate (judgement, unchecked)

Reaching where the CEF build stood on 2026-12-20 (lanes, sections, drags, split, focus, stores in progress): about two to five weeks, after a two-to-three-day probe, if Servo's embedding interface allows Mako's per-page stores and draws into a tao window on macOS. Either failing would push it well past that.

## Questions for the probe

1. Can Servo's embedding interface give each secure page its own in-memory store, and the trusted pages one shared store?
2. Does Servo draw into a tao window on macOS?
3. How much of Mako's platform boundary (`src/wrapper/mod.md`) does the interface cover, function by function?
4. Can a request be refused per page (blocking), and a download be directed?
