# CEF probe: report

**Status:** draft, 2026-11-25 (measurements 2026-11-24 to 25), for `docs/reviews/probe.md` in `mako-browser`. Developer document. Phase 2, a measured migration slice on Linux with its estimate, is the last section; it uses a newer oracle commit than the rest. The desk parts (P4's cadence, P7, P3b's counts, P8's documentation, the P10 page) were read from sources; the rest was measured on a CEF build, on Linux in the workspace and on the Human's Mac through the build loop. Every claim cites its source or its run; anything neither sourced nor measured is marked **unchecked**, and anything the Mac could not show without a permission or a person is marked **unconfirmed**.

**Inputs:**
- The oracle: `/home/claude/wt/m5-merge`, branch `m5/merge`, commit `faef99e`. Read only.
- CEF source: `github.com/chromiumembedded/cef` `master` at `f717092` (2026-11-24), which builds against Chromium `158.0.8127.0` (`CHROMIUM_BUILD_COMPATIBILITY.txt`). Header citations are `include/<file>:<line>` at that commit.
- CEF binary: `cef_binary_156.0.31+ge603d97+chromium-156.0.8078.100`, the minimal distribution. Linux: `linux64_minimal.tar.bz2` (SHA-1 `0adb813f…`), fetched on the Mac because the workspace's allowlist refuses `cef-builds.spotifycdn.com`. Mac: `macosarm64_minimal`, fetched by the `cef` crate's build script on the Mac.
- cef-rs: the `cef` crate `=156.7.0+156.0.31`, default features off (no `sandbox`). Versions from `https://index.crates.io/3/c/cef`; dates from `https://crates.io/api/v1/crates/cef/versions`.
- Systems: Linux x86_64 under Xvfb 1280×800, as root (so `no_sandbox`), with openbox for the full-screen check. Mac: macOS 26.3.1 arm64, rustc 1.96, a 3440×1440 display; the loop ran unattended, with no Screen Recording or Accessibility grant.
- The probe: branch `probe/cef`, `probe/` (`src/main.rs` 711 lines, `src/mac.rs` 77, `src/bin/probe_helper.rs` 14, by `wc -l`). Run outputs in `probe/out/` (Linux) and `probe/out/mac/` (Mac). Mac files without a request prefix are from request 4. Mac evidence not in the repository: the net logs and build logs of requests 13–15 and their unredacted proxy logs (deleted from the Mac by request 16, `probe/out/mac/request16-result.log`, after the redacted proxy and result logs were committed), and the result logs of requests 5–7 and 10, overwritten by later requests (their run folders were removed by request 13); claims resting only on those are marked so.
- Re-runnable tools: `tools/sections.py`, `tools/p7.py`, `tools/p10-run.js` (desk); `probe/server.py` (the test pages), `probe/tools/cdp.py` (a stdlib CDP client), `p9-cdp.js` (Playwright over CDP), `p8-run.sh` with `logproxy.py`, `p8-strace.py`, `netlog-errors.py` and `netlog-hosts.py` (P8), `p3-sizes.sh` (P3), `p9-goback.js`, `p10-diff.py`, `mac-job.sh` (the Mac half).

## Bottom line

CEF works as the engine on Linux for everything the probe tried, and on the Mac for most of it: a window loads pages, DevTools and test automation over the debugging protocol work, content blocking works per profile, and a patch update (156.0.30 → .31) cost two changed version lines and a few minutes of building, with no code changes (review and testing time not counted). The Mac exceptions: no screen capture was possible, so the window and the DevTools window were not seen (DevTools only as a loaded target); the drag out of a page is unconfirmed; saved profiles worked only with a test setting (the mock keychain); and blocking was shown in one run. Three things stand out between this and a go. First, macOS: shipping needs a paid Apple Developer ID, both for Gatekeeper and so that saved profiles do not ask for the Keychain after every update; none of that was tried. Second, privacy: on the Mac, a ping to Google carrying an identifier was not stopped by any setting tried, only by making its host name fail to resolve inside the browser (the request is still made and fails locally); the Human ruled (2026-11-25) that a block counts as turned off, since the outcome for the user is the same, on condition that every CEF update re-runs the privacy capture (P8) before it ships. Third, the codecs: CEF's standard builds play no H.264, AAC or HEVC video and have no Widevine, so some of the web's video will not play. Phase 2 ported a thin slice on Linux, in Alloy style. The browser's UI model compiles unchanged and its unit tests pass in the slice's build, and its bar and sidebar pages run on CEF unchanged; one bug was found and left open (the keyboard after the first click on a lane), and no check covers the release's Select in the sidebar. The migration estimate is an estimate, from a Linux slice only, with macOS behaviour not measured: in calendar days of this project's process, 17.3 days most likely (just under 2½ weeks), with a range of 8.4 to 37.4 days (about 1.2 to 5⅓ weeks), wider if its correlated parts go wrong together. A live block of a host the browser contacts on its own looks possible (Linux, one run each way, the component updater only). Also open: whether half of the platform code really goes depends on how "goes" is counted (36% leaves outright, 67% leaves the platform files); the update cost across milestones for a full browser; and Playwright's `newPage`, and `goBack` without turning off the back/forward cache.

## Verdict against the criteria set before the probe

Each criterion as written in the plan. **Met**: the evidence supports it as written. **Not met**: the evidence contradicts it. **Open**: not settled by the evidence, or settled only under a condition that is the Human's to accept.

| Criterion | Verdict | Why |
|---|---|---|
| Pass: P1, P2 work on both systems without private interfaces or patching CEF | **open** | P1 met on both. P2: a local, ad-hoc-signed .app runs, launched from a shell; no Developer ID signing, no notarization, no Finder launch of a downloaded copy. No private interface and no CEF patch anywhere. |
| Pass: P5, at least 5 of 7 pain points work the same on both | **met**, with 5 | Download, find, favicon, dialogs and full screen work on both. Profiles work on macOS only with `--use-mock-keychain`, a test setting (decision below), so it is not counted. The drag is unconfirmed on macOS. |
| Pass: P6, blocking at request time, per profile | **met** | One rule cancels a script in one request context and not the other, on both. |
| Pass: P7, at least half of the platform-specific code would go | **open** | A desk marking. 66.7% of the platform code (62.9% counting the 355 platform lines outside the four files) is marked "provided by CEF", but half of that is "→ shared": the platform code goes and its work moves into shared code. What disappears outright is about 36%. Whether "go" means leave the platform files or leave the code base is a decision below. |
| Pass: P9, DevTools and a CDP connection on both | **met** | DevTools opens and Playwright connects over CDP on both. Playwright's `newPage` fails on both; `goBack` needs the back/forward cache off (P9). |
| Fail: macOS packaging can't be made to work reliably | **open** | Not hit and not cleared: Gatekeeper rejects the ad-hoc build, nothing was launched from Finder, and the Keychain needs a stable identity. Settling it needs a Developer ID. |
| Fail: the update cost is more than about a day per Chromium release | **not hit** for what was measured | A patch update (CEF 156.0.30 → .31) and a milestone step (154 → 156) each built and launched once with no source change, in minutes of machine time. Only machine time and source changes were measured; review and test time, which the "about a day" also covers, were not, nor was a profile carried across versions. The probe touches a small part of CEF's API; a full browser's cost across milestones stays **open**. |
| Fail: P8 shows contact that can't be turned off | **not hit** (the Human's ruling, 2026-11-25: a block counts, re-checked at every CEF update) | Linux: every contact seen was silenced, three of them by redirecting to a refused port. macOS: an RLZ ping to `clients1.google.com/tools/pso/ping`, carrying RLZ codes and a machine identifier, was sent in six configurations of preferences and switches (one 125 s run each); a seventh, a resolver redirection, kept it on the machine. The Human ruled that a block counts as turned off, because the outcome for the user is the same, on condition that every CEF update re-runs this capture before it ships; a block can stop working silently if Chromium changes host or how it resolves, which the re-run catches. |

## Decisions for the Human, found by the probe

None of these is settled by the report.
- **The Keychain on macOS** (gates P2 and P5's sixth point): sign every build with one Developer ID so the Keychain grant sticks, or run with Chromium's `--use-mock-keychain` where no secrets are kept (cookies then encrypted with a fixed key). The probe used the mock keychain after request 9; it is a test setting.
- **What "go" means in P7** (gates P7's verdict): leave the platform files (66.7%) or leave our code (about 36%).
- **What counts as "can be turned off" in P8: closed by the Human, 2026-11-25.** A block (a resolver redirection, a PAC script, or the Linux redirections to a refused port) counts, because the outcome for the user is the same; every CEF update re-runs the P8 capture before it ships. The question as it stood: If only a preference or a switch counts, the macOS RLZ ping is contact that can't be turned off, as far as tried, and the line is hit; if a resolver redirection (`--host-resolver-rules`, which stopped it), a PAC script in the `proxy` preference (which, unlike the resolver switch, looks changeable while the browser runs: Phase 2, one run each way on Linux; on the Mac **unchecked**), a fix that depends on the host (a Mac without Google Chrome's RLZ state, a managed policy), or a custom CEF build without RLZ counts, it is not hit. The same question for Linux: three services were silenced by pointing their URLs at `127.0.0.1:9`, which Chromium refuses before connecting; there is no switch that turns them off. And the run length: 125 s (130 s for the earlier Linux runs) on `about:blank` only.
- **Playwright's `newPage` and `goBack`** (P9): accept opening pages through the app (or `/json/new`) and running with `--disable-back-forward-cache` for tests, or count them as gaps.
- **Alloy or Chrome style for the product**: closed for the probe (the Human chose Alloy, and nothing measured needed Chrome style), open for the product.
- **The content-blocking matcher**: our own or `adblock-rust` (P6).
- **The bridge from our pages to Rust** (Phase 2; gates every trusted page's port). The slice binds `window.ipc.postMessage` as a V8 function only in a main frame on `app://localhost`, and the browser side accepts a message only from a bar or pane client whose frame is on that origin. That keeps the pages unchanged. The alternatives are CEF's message router (`cefQuery`) with a shim, or a scheme taking POSTs, which changes the pages. D7 and D67 would need restating for CEF.
- **The test hooks or CDP** (Phase 2; gates the harness's port, row 14). CDP could replace the hooks that reach inside our views, but it needs a debugging port in test builds only, which D59 ("Test hooks only in test builds") and `tests/no_devtools.rs` (B52: no developer tools in a build users get) would have to cover. CDP's input also can't check where the keyboard goes.
- **The sidebar's scroll track** (Phase 2). Under CEF on Linux, `pane.html`'s `overflow-y: scroll` draws a classic track with arrows at all times. Keep it, or use `scrollbar-gutter: stable`, which Chromium honours and WebKitGTK ignored.
- **The user's proxy in a live block** (Phase 2; gates a live block setting). A PAC script in the `proxy` preference replaces the user's own proxy settings while it is in force. Fold them into the script, or accept that a block overrides them.

## Where the probe stands

| # | Linux | macOS | Against the criteria |
|---|---|---|---|
| P1 | works: window, page, screenshot | works: .app launched, page rendered (CDP screenshot); a screen capture is **unconfirmed** (no Screen Recording grant) | met; no private interface, no CEF patch |
| P2 | — | an .app with framework and five helpers, ad-hoc signed, `codesign --verify --deep --strict` valid; Gatekeeper rejects it (`spctl`); launched only from a shell; notarization **unchecked** (no Developer ID) | open |
| P3 | 384 MB installed (libcef stripped), 334 MB with en-US only; 110–158 MB compressed (`p3-linux-sizes.txt`) | 347 MB installed; 148 MB zip, 104 MB tar.xz | reported |
| P4 | clean build 54 s (`p4-linux-build.txt`); no second CEF binary reachable | patch update 156.0.30 → .31 and milestone step 154 → 156: two version lines each, no source change, each side built and launched once | not hit for the probe, counting machine time and source changes; developer review and test time not measured; a full browser across milestones open |
| P5 | 7 of 7 work | 5 work as on Linux; the saved profile works only with `--use-mock-keychain`; the drag is **unconfirmed** (no Accessibility grant) | met with 5 |
| P6 | works: one rule blocks in one context only | works (request 4) | met |
| P7 | desk: 66.7% marked provided by CEF, about 36% gone outright | same marking | open (what "go" means) |
| P8 | every contact seen was silenced on a fresh, seeded profile, three by redirection | the same contacts but the dictionary, plus an RLZ ping that no preference or switch tried stops; a resolver redirection keeps it local | open |
| P9 | DevTools opens in a window; CDP answers; Playwright connects and drives a page; `newPage` fails; `goBack` times out unless the back/forward cache is off | DevTools: a loaded `devtools://` target, the window itself **unconfirmed**; CDP and Playwright as on Linux but `goto` and `goBack` not tried | met |
| P10 | CEF 156: no H.264, AAC or HEVC; Clear Key refused for H.264+AAC, the only configuration tried; no Widevine | the same; Chrome 158 (two milestones newer) has all of them | reported |

## Building and running it: what it took (P1)

- **Pointing cef-rs at a local CEF.** `CEF_PATH` is the documented way (`cef-dll-sys` `build.rs`). It wants the layout the crate's own downloader makes, not the archive's: `Release/` and `Resources/` merged into one folder, with `include/`, `cmake/`, `libcef_dll/`, `CMakeLists.txt` and `CREDITS.html` beside them, and an `archive.json` naming the archive (`download-cef` 3.0.1, `extract_target_archive` and `check_archive_json`). With that, the build never downloads. On Linux the build copies the runtime files next to the binary; the binary needs `-Wl,-rpath,$ORIGIN` (`probe/build.rs`) to find `libcef.so`.
- **macOS.** The browser process loads the framework at run time (`library_loader::LibraryLoader`), installs an `NSApplication` subclass implementing `CefAppProtocol` (`probe/src/mac.rs`, 77 lines, after cef-rs's `cefsimple`), and needs a second binary for the helpers (`probe_helper`). cef-rs has a bundler (`bundle-cef-app`, `build_util::mac`); the probe builds the .app with a shell script instead (`mac-job.sh`), the same layout. So P7's open question is answered: cef-rs provides the protocol traits, and the subclass is ours, in a few dozen lines.
- **Alloy style throughout**, as the Human chose for the probe. Nothing in the probe needed Chrome style. One thing reaches Chrome style anyway: a CDP `Target.createTarget` (Playwright's `newPage`) opens a Chrome-style tabbed window with an omnibox inside the probe's process (`probe/out/p9-after-newpage.png`).

cef-rs and CEF behaviours found in the probe:

| What | Seen as | Fix in the probe |
|---|---|---|
| A new `RequestContext` is refused by `browser_view_create` until it has initialized | `browser_view_create` returns `None` | create the view in `OnRequestContextInitialized` |
| cef-rs's trait defaults return `Default::default()` (0 for an `int`), where CEF's C++ defaults are sometimes true | windows could not be resized, maximized or minimized; full screen kept 620×700 | implement `can_resize`, `can_maximize`, `can_minimize` |
| cef-rs's `ReturnValue::default()` is `RV_CANCEL` | read in the bindings, not seen failing | return `CONTINUE` explicitly |
| `CefStringList`'s `IntoIterator` yields nothing for the borrowed list CEF passes | `OnFaviconURLChange` gave `[]` while the C size was 1 | read it through `cef_string_list_size`/`_value` |
| `set_preference` with an empty `CefString` for `error` passes a null pointer and fails | every preference returned 0 | pass `CefString::from("")` |
| Hosting the DevTools popup in our own `CefWindow` | segfault in `~CefViewView` (`addr2line` on `libcef.so`) | let CEF make the window (`OnPopupBrowserViewCreated` returns false); our own window is **unchecked** beyond this |
| Killing the process (SIGTERM) | the newest cookie can be lost | an orderly close (`CloseBrowser(false)`, then `QuitMessageLoop`, `Shutdown`) keeps it |

The window title does not follow the page by itself (Alloy views); that is ours to set.

## P2: macOS packaging

From `probe/out/mac/request4-result.log` (Mac request 4, commit `3adbf2f`):
- `Probe.app/Contents/MacOS/probe`; `Contents/Frameworks/Chromium Embedded Framework.framework`; five helper apps `probe Helper`, `(GPU)`, `(Renderer)`, `(Plugin)`, `(Alerts)`, each with its own `Info.plist` (`LSUIElement`) and the `probe_helper` binary renamed.
- Signed ad hoc, inside out: the framework, each helper, then the app. `codesign --verify --deep --strict`: "valid on disk", "satisfies its Designated Requirement". `spctl --assess`: "rejected" — Gatekeeper refuses an ad-hoc signature, so users would need Developer ID signing and notarization. Notarization: **unchecked** (no paid Apple Developer account is known to the probe).
- Launched from the loop's shell, the app ran every reading. Chromium logs once per process "Signature validation of current process failed (-67030)", without effect seen.
- **The Keychain.** An on-disk profile keeps its cookie key in the login Keychain. An ad-hoc signature changes with every build, so after each rebuild macOS asks the user again for "Chromium Safe Storage", and the profile waits for the answer (P5). Packaging for users therefore needs one stable signing identity (Developer ID) for every build, including developers' builds that touch a real profile; the probe runs with `--use-mock-keychain` instead.
- No private interface and no patch to CEF.

Against the fail line ("can't be made to work reliably"): **open**. What exists is an ad-hoc-signed bundle launched from the loop's shell. Gatekeeper rejects it, a downloaded (quarantined) copy was not tried from Finder, and the Keychain behaviour above needs a stable identity. A Developer ID is what would settle it.

## P3: size

Linux (`probe/tools/p3-sizes.sh` → `probe/out/p3-linux-sizes.txt`; MB = 10⁶ bytes):

| | Installed | tar.gz | tar.xz |
|---|---:|---:|---:|
| Minimal distribution, as downloaded | 1,597 MB unpacked | 333 MB (`.tar.bz2`) | |
| Runnable bundle as shipped (`libcef.so` 1,481 MB, with debug info) | 1,587 MB | | |
| Bundle with `libcef.so` stripped (`strip --strip-unneeded`: 278 MB) | 384 MB | 158 MB | 118 MB |
| …and only the en-US locale | 334 MB | 145 MB | 110 MB |

The stripped, en-US bundle launched, loaded a page and shut down in order (the log's last line; also `probe/out/p3-stripped-bundle.png` from the first measurement). The bundle is the probe binary (0.5 MB stripped, release), `libcef.so`, SwiftShader and Vulkan loader, the `.pak` files, `icudtl.dat`, the V8 snapshot and `locales/`; `chrome-sandbox` left out (the probe runs without the sandbox, which a shipped app should not; the sandbox's cost is **unchecked**).

macOS (request 4, again in request 13 within 0.1 MB): `Probe.app` 346.5 MB installed, of which the framework 341.3 MB; `ditto` zip 148.4 MB; tar.xz 104.1 MB.

## P4: the cost of an update

CEF's own record first; the timed update after it.

**What CEF says it tracks.** From [chromiumembedded.github.io/cef/branches_and_building](https://chromiumembedded.github.io/cef/branches_and_building), also `docs/branches_and_building.md`:
- "CEF is currently tracking even-numbered Chromium milestone branches", with a new branch about every four weeks.
- Stable: "Every other Chromium milestone branch starting with M152", "broad security fixes for ~2 weeks after entering the stable channel".
- Extended: "Every fourth … starting with M152", "~8 weeks total".
- LTS: "Every 12th … starting with M160 (every sixth from M138-M150)", "platform-agnostic security fixes for ~9 months total".
- Within a branch the API is "frozen". Support starts at Chromium beta. Builds follow Chromium's announcements after a "likely" delay, with no fixed offset promised.
- The table on 2026-11-24: Beta 8127 (M158), Extended 8078 (M156), LTS 7871 (M150).

This follows Chrome's own move to a two-week cycle from M153 (stable 2026-09-08); Extended Stable stays at eight weeks ([chrome-two-week-release](https://developer.chrome.com/blog/chrome-two-week-release), [chrome-two-week-start](https://developer.chrome.com/blog/chrome-two-week-start?hl=en)). The repository has branches for M152 (7977), M154 (8037), M156 (8078) and M158 (8127). It has none for M153, M155 or M157 (`git ls-remote --heads`).

**Lag after Chrome stable.** The measure: the date of the first "Update to Chromium version X" commit on the CEF branch with X at or past Chrome's promoted version. These are commit dates. The builds index was unreachable, so the extra delay before a binary appears is **unchecked**.

| Milestone | Chrome stable (Linux) | First CEF update at or past it | Days |
|---|---|---|---:|
| M144 | 2026-01-13, .7559.59 ([mondoo](https://mondoo.com/vulnerability-intelligence/vulnerability/CHROME-2026-01-13)) | 2026-01-08, .59 | −5 |
| M146 | 2026-03-10, .7680.71 ([mondoo](https://mondoo.com/vulnerability-intelligence/vulnerability/CHROME-2026-03-10)) | 2026-03-22, .154 | 12 |
| M148 | 2026-05-05, .7778.96 ([mondoo](https://mondoo.com/vulnerability-intelligence/vulnerability/CHROME-2026-05-05)) | 2026-05-01, .96 | −4 |
| M150 | 2026-06-30, .7871.46 ([Chrome Releases 2026/06](https://chromereleases.googleblog.com/2026/06/)) | 2026-06-25, .46 | −5 |
| M152 | 2026-08-25, .7977.64 ([2026/08](https://chromereleases.googleblog.com/2026/08/)) | 2026-09-06, .83 | 12 |
| M154 | 2026-09-22, .8037.57 ([2026/09](https://chromereleases.googleblog.com/2026/09/)) | 2026-09-23, .58 | 1 |
| M156 | 2026-10-20, .8078.47 ([securityonline](https://securityonline.info/chrome-156-security-update/)) | 2026-10-22, .48 | 2 |
| M158 | 2026-11-17, .8127.36 ([smartscope](https://smartscope.blog/en/blog/chrome-158-stable-channel-update-158-0-8127-2026/)) | none by 2026-11-24 (last .18 on 11-06) | ≥7, open |

A negative number means CEF took the version before Chrome promoted it.

**Security point releases.** Counted as gaps between updates on each branch (`git log master..<branch> --grep='Update to Chromium version'`). Median gaps in days:

| Branch | Milestone | Median gap |
|---|---|---:|
| 7632 | M145 | 6 |
| 7680 | M146 | 7.5 |
| 7778 | M148 | 7.5 |
| 7922 | M151 | 6.5 |
| 7977 | M152 | 5 |
| 8037 | M154 | 6 |
| 8078 | M156 | 6.5 |
| 7559 | M144 (long-lived) | 14 |
| 7871 | M150 (LTS) | 13 |

So regular branches update about weekly, matching Chrome's weekly security releases; LTS about every two weeks. M156 took .109 on 11-23, the same day Chrome's Extended Stable went to .114 ([2026/11](https://chromereleases.googleblog.com/2026/11/)).

**cef-rs.** First crate version per milestone, against Chrome's stable date:

| Milestone | First crate version | Days after Chrome stable |
|---|---|---:|
| M144 | 2026-01-22 | +9 |
| M146 | 2026-03-24 | +14 |
| M150 | 2026-07-10 | +10 |
| M152 | 2026-09-07 | +13 |
| M154 | 2026-09-23 | +1 |
| M156 | 2026-10-23 | +3 |
| M158 | none by 2026-11-24 | — |

- M148 is irregular: crate `148.0.0` carries CEF metadata `147.0.10`. The first crate with `148.x` metadata is `148.2.0+148.0.8` on 05-25 (+20).
- M156 has nine crate versions in 27 days.
- The build metadata is the CEF version. How it maps to a Chromium patch version is **unchecked**.

**The timed update** (Mac, `probe/out/mac/request12-update.log` and `request13-result.log`). Each side is a copy of the probe with `cef` and `cef-dll-sys` pinned to one version (`cef` alone is not enough: its dependency on `cef-dll-sys` is a caret range, and cargo then builds the newest CEF on both sides), built in one target folder, bundled with that version's framework, signed, launched once with an in-memory window and asked its version over CDP.

| Step | Build | Launch |
|---|---|---|
| cef 156.6.0 (CEF 156.0.30) | 83 s, including the crate's download of a 144 MB archive (framework 340 MB) | Chrome/156.0.8078.96, page loaded, orderly shutdown |
| → cef 156.7.0 (CEF 156.0.31), a patch update | 36 s, no source change (distribution already on disk) | Chrome/156.0.8078.100, the same |
| cef 154.5.0 (CEF 154.0.34) | 72 s, including a 129 MB archive (framework 323 MB) | Chrome/154.0.8037.98, the same |
| → cef 156.7.0, a milestone step | 1 s (the 156.7.0 artefacts were still in the target folder from the step above), no source change | Chrome/156.0.8078.100, the same |

No crate exists for 157 or 158 (crates.io index, 2026-11-25), so 154 → 156 is the only milestone step available. Not measured: bundling and signing as part of the cost (about a minute of copying and `codesign` per Mac job); developers' review and test time, which the "about a day" line also covers; opening a profile written by one version with the next (each launch used a fresh in-memory profile, so profile migration across versions was never exercised); and a code base larger than the probe's. The probe uses a small part of CEF's API, so "no source change" says little about a full browser across milestones: **open**. Linux: a clean debug build of the probe took 53.7 s (`probe/tools/p4-linux-build.sh` → `probe/out/p4-linux-build.txt`: `cargo build -j 2` on 2 CPUs, crates already downloaded, including the copy of 1.6 GB of runtime files). The 72 s given earlier had no log and is withdrawn.

## P5: the pain points

Measured with `probe/server.py`'s pages (`p5.html`, `profile.html`) in the probe. The Mac column is one run each, in request 4 (`mac/request4-result.log`, `mac/p1.log`), except the profiles (requests 8–11) and the drag (requests 4, 5 and 14). Linux: under Xvfb, input by `xdotool`; Mac: input by CDP (`probe/tools/cdp.py`'s `click` sends `Input.dispatchMouseEvent`, which counts as a user gesture).

| Pain point | Linux | macOS | How measured |
|---|---|---|---|
| Download, pause, resume | works: paused at 34% (2,883,584 bytes), `is_paused=1`, no bytes for 3 s, resumed, completed; 8,388,608 bytes, content checked | works: paused at 32%, resumed, completed, content checked | `CefDownloadHandler` + `CefDownloadItemCallback::Pause/Resume`, a slow 8 MiB download; `p5.log`, `mac/p1.log` |
| Find with a match count | works: `count=7` for "needle", highlights drawn (`p5-start.png`) | works: `count=7` | `CefBrowserHost::Find` + `OnFindResult` |
| A page's favicon | works: 16×16 image from `DownloadImage` (`p5-wm.log`; `p5.log` predates the string-list workaround and shows `[]`) | works (`mac/p1.log`) | `OnFaviconURLChange` + `DownloadImage`; needs the string-list workaround above. The request hook sees favicon requests (`RT_FAVICON`) |
| Two profiles, saved and in memory | works: after an orderly quit, the saved context kept its cookie and `localStorage`, the in-memory one neither (`p5-profiles-quit*.log`). After a kill, `localStorage` survived and the newest cookie did not | works only with `--use-mock-keychain`: the same result, one window per launch (`mac/request11-*.log`); without it, the saved profile waits for the Keychain, see below | `CefRequestContext` with `cache_path` under `root_cache_path`, and empty; two launches |
| A JavaScript dialog by our handler | works: alert, confirm and prompt reached `OnJSDialog`; the page got `true` and `"from-probe"` | works, the same | `CefJSDialogHandler` |
| Full screen | works: `OnFullscreenModeChange(1)` → `CefWindow::SetFullscreen` → the window became 1280×800 (`p5-wm-fullscreen.png`, with a window manager); `exitFullscreen` returned it to 620×700. Escape does nothing: in Alloy style the key is ours to handle | works: 3440×1440 and back to 620×668 (`mac/request4-result.log:108-109`) | CDP or `xdotool` click on a button calling `requestFullscreen` |
| A drag out of a page | works: a link dragged from one window onto another window's drop zone; `OnDragEnter` saw the link and the page's `drop` handler got it (X11 XDND) | **unconfirmed**: the drag was posted with `CGEvent` and no drop was seen; the loop's process is not trusted for Accessibility (`AXIsProcessTrusted=false`, `mac/request14-result.log`), and macOS drops posted events from an untrusted process. Request 4's log says only that trust was not checked | `xdotool` mousedown/move/up; `probe/tools/drag.swift` |

**The saved profile on the Mac waits for the Keychain.** In request 4, the first build, both contexts loaded and the saved one kept `localStorage` across a kill (`mac/profiles2.log`). In request 5 the saved context still loaded in the first launch (`mac/request5-p1.log`) and stalled in the later ones; from request 6 on, every launch without the mock keychain left the saved context's page without a single request until quit (`ERR_ABORTED`), alone or beside the in-memory one, with distinct or identical URLs (`mac/request8-*.log`; the request 6 and 7 logs were overwritten on the Mac); the in-memory context always loaded. With `--use-mock-keychain` the saved context loaded, and a second launch saw the first one's cookie and `localStorage` (`mac/request9-keychain1.log`, `…2.log`); without it, in the same job, it stalled again (`…3.log`). The reading: Chromium encrypts an on-disk profile's cookies with a key in the login Keychain; each rebuild has a new ad-hoc signature, so macOS asks a person whether the new binary may read the item made by the first, and the profile waits for the answer. With a stable Developer ID signature the question should not recur after updates: **unchecked**. This also reached the Human: the Mac asked him again and again for access to "Chromium Safe Storage", and neither Allow, Always Allow nor Deny stopped it, since each rebuild is a new identity. From then on the probe passes `--use-mock-keychain` on macOS (in `OnBeforeCommandLineProcessing`, and in `mac-job.sh`), and the job kills any probe left running. For the app: a real build needs a stable signing identity (Developer ID) so that the Keychain grant sticks across updates, or the mock keychain where no secrets are stored (it leaves cookies encrypted with a fixed key); and `keychain_service_name` set to our own name rather than the default "Chromium Safe Storage". Request 11, with the mock keychain throughout: the saved context alone, launched twice with an orderly quit, showed the first launch's cookie and `localStorage` on the second; the in-memory context, twice, showed nothing; and two windows, one per context, both loaded. So the two-profiles point works on macOS only with the mock keychain or, unchecked, a stable signature; the verdict does not count it.

## P6: content blocking per profile

A one-rule matcher in the probe (`||localhost^$script`, EasyList syntax, host plus `$script`) runs in `CefResourceRequestHandler::OnBeforeResourceLoad`, returning `RV_CANCEL` on a match. The handler comes from a `CefRequestContextHandler::GetResourceRequestHandler` given only to the context that blocks, so blocking is per profile by construction. `p6.html` (served from 127.0.0.1) loads `ad.js` and `ad.png` from `localhost`.

- Linux (`probe/out/p6.log`): in the blocking context `ad.js` was cancelled (`blocked=true`) and the page saw `adRan=false`; in the other, `adRan=true`. The server saw `ad.js` once. `ad.png` loaded in both (the rule is `$script`).
- Mac (`probe/out/mac/p6.log`, request 4): the same, `adRan=false` and `adRan=true`.

The matcher options, for the Human: our own (the probe's is a few lines for one rule form; the oracle's compiled rules are WebKit JSON and would not carry over) or an existing one such as Brave's `adblock-rust` crate. Neither is evaluated here.

## P7: how much platform-specific code is left

**Method.**
- Each `##`/`###` section of `linux.md`, `macos.md` and `unix.md` is marked:
  - **CEF**: Chromium does it the same everywhere, behind one CEF API.
  - **glue**: thin code still needed, against CEF's API.
  - **ours**: unchanged.
  - **→ shared** (added to a mark): the platform code goes, but its work moves into shared code of ours.
- Prose counts non-blank lines outside code fences (headings included); code counts non-blank lines inside fences. `wc -l`: linux 4782, macos 7049, mod 2219, unix 185.
- The marks are a desk reading of the headers. The probe's glue is what tests them.

**Totals** (`python3 -I tools/p7.py`):

| | Prose | Code | Share of code |
|---|---:|---:|---:|
| Provided by CEF | 2701 | 3899 | **66.7%** |
| Glue | 1156 | 1424 | 24.4% |
| Still ours | 388 | 525 | 9.0% |
| Total | 4245 | 5848 | |
| of which → shared | 1179 | 1949 | 33.3% |

By file, in code lines (CEF / glue / ours): linux 1600 / 556 / 213, macos 2299 / 868 / 220, unix 0 / 0 / 92.

Two readings bracket the 66.7%:
1. The glue is written against CEF's API, and none of the headers used above has a per-OS variant. Then glue becomes one shared copy, and only the 9.0% stays platform-specific.
2. The → shared third stops being platform code either way. How small it gets is P3b's question.

**New platform code CEF requires.** On macOS: an `NSApplication` subclass implementing `CefAppProtocol` (`cef_application_mac.h:74`), the helper bundles and the framework layout (P2). cef-rs provides the protocols (`cef::application_mac`), not the subclass: the probe's is 77 lines with imports (`probe/src/mac.rs`), plus a 14-line helper binary. On Linux the probe needed nothing similar.

**Platform code outside the four files** (lines under `#[cfg(target_os…)]`, attribute line included):

| File | Lines | What | Verdict |
|---|---:|---|---|
| `main.md` | 4 | the data folder's name | ours |
| `mod.md` | 8 | choosing the platform | goes |
| `mod.tests.md` | 40 | guard-at-widget tests | ours, with the guard |
| `viewer.tests.md` | 158 | pty and signal-mask tests | ours (OS, not engine) |
| `ui.tests.md` | 11 | a folder-name test | ours (OS, not engine) |
| `linux.tests.md` | 67 prose, 134 code | GTK threading, menu downloads, dialog text, key chords | goes or becomes glue with its section |

**Three facts behind many marks:**
- **Alloy-only APIs.** `OnDragEnter` is "Only used with Alloy style" (`cef_drag_handler.h:60`), and so is `DoClose` (`cef_life_span_handler.h:170`). Every app uses the Chrome bootstrap, and each window or view picks Chrome or Alloy style (`cef_types_runtime.h:39-58`; `docs/architecture.md`). The Human chose Alloy for the probe; for the product the choice is still open.
- **No isolated-world API** in `include/` (grep for `isolated world`, `world_id`: none). The workaround would be CDP `Page.addScriptToEvaluateOnNewDocument` with `worldName`, through `ExecuteDevToolsMethod` (`cef_browser.h:649`). **Unchecked**.
- **No mouse events** on `CefViewDelegate` or `CefWindowDelegate`. `SendMouse*` (`cef_window.h:336-353`) only simulates.

`mod.md` is the shared wrapper, written against wry. It isn't marked here; it would be rewritten, not removed.

**Section table** (header:line at CEF `f717092`):

`src/wrapper/linux.md`

| Line | Section | P | C | Mark | Reason / CEF API |
|---:|---|---:|---:|---|---|
| 1 | Wrapper: Linux (WebKitGTK) | 33 | 16 | CEF | intro and GTK/WebKitGTK imports; none of it remains |
| 63 | The container | 12 | 23 | glue | CefWindow + CefPanel hold CefBrowserViews (views/cef_window.h, cef_panel.h) |
| 109 | The outline | 29 | 52 | glue | overlay panel: AddOverlayView (cef_window.h:274), SetBackgroundColor (cef_view.h:374); click-through unchecked |
| 208 | Placing a view | 9 | 11 | glue | CefView::SetBounds (cef_view.h:182) |
| 233 | Over the others | 13 | 8 | glue | overlay z-order (cef_window.h:268-271) |
| 263 | The divider | 34 | 61 | glue → shared | no mouse events on views; would be a small trusted BrowserView |
| 377 | Building a content view | 76 | 46 | glue | CreateBrowserView + CefClient; OnLoadError (cef_load_handler.h:110); anchoring script via CDP worldName (cef_browser.h:649), unchecked |
| 514 | Navigations | 30 | 46 | CEF | OnBeforeBrowse(user_gesture, is_redirect) (cef_request_handler.h:92), OnOpenURLFromTab (:117) |
| 596 | Downloading from the link menu | 57 | 94 | CEF | Chromium's menu downloads go to CefDownloadHandler (cef_download_handler.h:120); unchecked in a run |
| 775 | The saved store | 70 | 59 | CEF | CefRequestContext cache_path, empty = in memory (cef_types.h:543-557); DeleteCookies (cef_cookie.h:116); ClearHttpCache (cef_request_context.h:221) |
| 929 | Which view was clicked | 25 | 30 | glue | no click event; focus via OnGotFocus (cef_focus_handler.h:78), OnFocus (cef_view_delegate.h:131); enough? unchecked |
| 997 | The guard at the widget | 66 | 139 | ours | no pre-dispatch mouse hook for windowed browsers; whether still needed is unchecked |
| 1220 | Keeping the focus | 19 | 29 | glue | SetFocusable (cef_view.h:337); OnSetFocus can cancel (cef_focus_handler.h:70) |
| 1281 | Find, zoom and printing | 60 | 78 | CEF | Find/StopFinding (cef_browser.h:560,569); OnFindResult (cef_find_handler.h:60); SetZoomLevel (:482); Print (:537); selected text needs script or CDP |
| 1441 | The folder chooser | 16 | 43 | CEF | RunFileDialog(FILE_DIALOG_OPEN_FOLDER) (cef_browser.h:502; cef_types.h:2616) |
| 1506 | The keys | 64 | 96 | glue | OnPreKeyEvent/OnKeyEvent (cef_keyboard_handler.h:61,77); OnAccelerator (cef_window_delegate.h:225) |
| 1702 | Refusing drags from outside | 36 | 67 | CEF | OnDragEnter returns true to cancel (cef_drag_handler.h:64); Alloy only |
| 1811 | Watching drops on a page | 19 | 45 | CEF | CefDragData via OnDragEnter; Alloy only |
| 1880 | Taking drops on the launcher and the bar | 10 | 4 | glue | CefDragData (Alloy); how a trusted view takes it is unchecked |
| 1903 | Content rules | 25 | 0 | CEF → shared | no declarative rules; OnBeforeResourceLoad returns RV_CANCEL (cef_resource_request_handler.h:91); our matcher replaces it (P6) |
| 1932 | The compiled rules | 23 | 24 | CEF → shared | as Content rules |
| 2002 | The store | 19 | 79 | CEF → shared | as Content rules |
| 2123 | Compiling and loading | 31 | 94 | CEF → shared | as Content rules |
| 2278 | Hardening a content view | 18 | 19 | glue | CefLifeSpanHandler (DoClose Alloy only, :170-277; OnBeforeClose :293) |
| 2321 | A page closing its window | 10 | 4 | CEF | DoClose / OnBeforeClose (:277,:293) |
| 2343 | Full screen | 51 | 35 | glue | OnFullscreenModeChange (cef_display_handler.h:87), SetFullscreen (cef_window.h:174), ExitFullscreen (cef_browser.h:1066); focus-only refusal is ours, unchecked |
| 2445 | A view's background | 32 | 66 | glue | ExecuteJavaScript returns nothing (cef_frame.h:162); CDP Runtime.evaluate, unchecked |
| 2558 | Watching the address, history and loading | 29 | 30 | CEF | OnAddressChange/OnTitleChange (cef_display_handler.h:57,65); OnLoadingStateChange (cef_load_handler.h:64) |
| 2643 | A page's icon | 37 | 38 | CEF | OnFaviconURLChange (cef_display_handler.h:72) + DownloadImage (cef_browser.h:527); seen by the request hook? unchecked |
| 2737 | Downloads | 72 | 76 | CEF | CefDownloadHandler + Cancel/Pause/Resume (cef_download_handler.h:71-135) |
| 2919 | Dialogs | 60 | 7 | CEF → shared | default: Chrome's tab-modal dialogs (libcef/browser/javascript_dialog_manager.cc:154-176); keeping D152's box means shared code over CefJSDialogHandler (cef_jsdialog_handler.h:86,105) |
| 3001 | What is asked, and the answer | 104 | 189 | CEF → shared | as Dialogs; GetAuthCredentials (cef_request_handler.h:165) cancels by default, so the sign-in box stays ours, shared |
| 3357 | A view's dialogs | 39 | 103 | CEF → shared | as Dialogs |
| 3524 | The panel | 162 | 315 | CEF → shared | as Dialogs |
| 4098 | The box | 52 | 152 | CEF → shared | as Dialogs |
| 4349 | Downloading | 25 | 70 | glue | CefURLRequest (cef_urlrequest.h:57-190) or a Rust HTTP crate; not per platform |
| 4456 | Stopping a load | 2 | 3 | CEF | StopLoad (cef_browser.h:124) |
| 4466 | Ending a page at once | 26 | 6 | glue | CloseBrowser(true) (cef_browser.h:362); does the renderer stop at once? unchecked |
| 4507 | Waking the event loop | 21 | 24 | CEF | CEF's loop; CefPostDelayedTask (cef_task.h:144) |
| 4560 | Fake capture devices | 5 | 6 | CEF | Chromium's `--use-fake-device-for-media-stream`; switch name unchecked |
| 4576 | Freed views | 7 | 0 | CEF | OnBeforeClose |
| 4585 | Termination signals | 30 | 32 | ours | OS signals; CEF installs handlers unless disable_signal_handlers (cef_types.h:500-504); interaction unchecked |
| 4666 | Waking from sleep | 43 | 42 | ours | no power API in include/ |
| 4761 | The menu bar | 8 | 8 | CEF | nothing on Linux to keep |

`src/wrapper/macos.md` ("as Linux" rows cite the APIs above)

| Line | Section | P | C | Mark | Reason |
|---:|---|---:|---:|---|---|
| 1 | Wrapper: macOS (WKWebView) | 36 | 32 | CEF | intro and objc2 imports; gone |
| 80 | Small helpers | 18 | 41 | CEF | AppKit helpers for wry's views; gone |
| 159 | The container | 3 | 0 | glue | as Linux |
| 164 | The outline | 79 | 126 | glue | as Linux |
| 405 | A view's background | 13 | 16 | glue | as Linux |
| 439 | Placing a view | 3 | 1 | glue | as Linux |
| 448 | Over the others | 30 | 45 | glue | as Linux |
| 532 | The divider | 68 | 92 | glue → shared | as Linux |
| 734 | Building a content view | 90 | 66 | glue | as Linux |
| 909 | Which view was clicked | 27 | 51 | glue | as Linux |
| 1000 | Opened behind only after a press | 58 | 46 | CEF | OnBeforePopup target_disposition + user_gesture (cef_life_span_handler.h:100-106; cef_types.h:1258) |
| 1118 | The guard at the widget | 5 | 1 | ours | as Linux (not built on macOS) |
| 1129 | Keeping the focus | 5 | 3 | glue | as Linux |
| 1142 | Find, zoom and printing | 65 | 113 | CEF | as Linux |
| 1347 | The folder chooser | 15 | 40 | CEF | as Linux |
| 1408 | The keys | 8 | 4 | glue | as Linux |
| 1426 | Refusing drags from outside | 12 | 11 | CEF | as Linux (Alloy) |
| 1454 | Watching drops on a page | 35 | 20 | CEF | as Linux |
| 1515 | Taking drops on the launcher and the bar | 98 | 96 | glue | as Linux |
| 1750 | The saved store | 38 | 45 | CEF | as Linux |
| 1856 | Freed views | 8 | 26 | CEF | as Linux |
| 1899 | Content rules | 17 | 0 | CEF → shared | as Linux |
| 1918 | The compiled rules | 15 | 16 | CEF → shared | as Linux |
| 1965 | The store | 15 | 42 | CEF → shared | as Linux |
| 2034 | Compiling and loading | 26 | 43 | CEF → shared | as Linux |
| 2126 | Hardening a content view | 7 | 1 | glue | as Linux |
| 2139 | A page closing its window | 12 | 7 | CEF | as Linux |
| 2166 | Full screen | 217 | 223 | glue | as Linux; Chrome style transitions automatically (cef_display_handler.h:79-82) |
| 2654 | Watching the address, history and loading | 38 | 69 | CEF | as Linux |
| 2797 | A page's icon | 174 | 279 | CEF | Chromium fetches the favicon itself (OnFaviconURLChange) |
| 3305 | Downloads | 201 | 243 | CEF | as Linux |
| 3828 | In front of wry's delegates | 189 | 368 | CEF | exists only because wry owns the delegates (D124) |
| 4466 | What the engine says of a page's loads | 32 | 27 | CEF | OnLoadStart/End/Error (cef_load_handler.h:82,97,110) |
| 4534 | Downloading from the link menu | 170 | 92 | CEF | as Linux |
| 4837 | Dialogs | 23 | 7 | CEF → shared | as Linux |
| 4878 | What is asked, and the answer | 69 | 99 | CEF → shared | as Linux |
| 5097 | The panel | 316 | 501 | CEF → shared | as Linux |
| 6076 | The box | 20 | 67 | CEF → shared | as Linux |
| 6181 | The sign-in box | 61 | 58 | CEF → shared | GetAuthCredentials cancels by default |
| 6323 | Downloading | 25 | 142 | glue | as Linux |
| 6515 | Stopping a load | 2 | 3 | CEF | as Linux |
| 6525 | Ending a page at once | 40 | 2 | glue | as Linux |
| 6577 | Waking the event loop | 5 | 2 | CEF | as Linux |
| 6589 | Fake capture devices | 4 | 2 | CEF | Chromium's switch works on every system |
| 6600 | Termination signals | 41 | 40 | ours | as Linux |
| 6700 | Waking from sleep | 19 | 16 | ours | no power API |
| 6743 | The menu bar | 125 | 163 | ours | no menu-bar API in include/; cefclient uses its own `tests/cefclient/mac/English.lproj/MainMenu.xib` |

`src/wrapper/unix.md`

| Line | Section | P | C | Mark | Reason |
|---:|---|---:|---:|---|---|
| 1 | Unix: the terminal's master side | 59 | 92 | ours | the pty; nothing to do with the engine |

## P3b, in part: the oracle's counts

| Part | Prose | Code |
|---|---:|---:|
| Shared source (`lib`, `main`, `ui`, `viewer`, `blocklist`, `testlog`, `wrapper/mod`) | 6989 | 9024 |
| Shared unit tests (5 `*.tests.md`) | 4291 | 10681 |
| Platform source | 4245 | 5848 |
| Platform unit tests (`linux.tests.md`) | 67 | 134 |

Shared files, prose / code:

| File | Prose | Code |
|---|---:|---:|
| `main.md` | 2300 | 3568 |
| `ui.md` | 2062 | 2845 |
| `blocklist.md` | 765 | 1485 |
| `wrapper/mod.md` | 1224 | 666 |
| `viewer.md` | 555 | 422 |
| `testlog.md` | 50 | 34 |
| `lib.md` | 33 | 4 |

Non-literate files, in non-blank lines:
- `assets/`: chrome 2004, content 793, error 49, launcher 49, terminal 120 + 59. The xterm.js vendor folder is not counted.
- `build.rs` 44, `tangle/` 571, `examples/` 292.
- `tests/` 31768, of which `integration/run.py` is 24412 and `support/server.py` is 2857. Whether those are platform-specific is **unchecked**.

Some shared code is engine-specific and would change too: `mod.md` (wry's builders) and the WebKit content-rule JSON written in `viewer.md` and `blocklist.md`.

## P8: what Chromium contacts on its own

### From documentation and source

The capture below checks this table; its Status column is the desk reading.

Context: since M128 every app starts through the Chrome bootstrap (`docs/architecture.md`), so Chrome's browser-process services start whichever style a window uses.

| Service | Source and docs | Off by | Status |
|---|---|---|---|
| Component updater | Live: `g_browser_process->component_updater()` (`libcef/browser/component_updater_impl.cc:110-115`); API in `cef_component_updater.h:104-110` (commit `cb9bab3`, 2026-02-17). Default components not stated. | `--disable-component-update` (Chromium `chrome_switches.cc`). cefclient handles "Updates disabled" (API 15800), unchecked | expect contact |
| Safe Browsing | Needs a Google API key ([api_keys.md](https://chromium.googlesource.com/chromium/src/+/c40fd2ef2dec/docs/api_keys.md)); no key in CEF's source (grep) | pref `safebrowsing.enabled` via CefPreferenceManager; unchecked | expect none without a key; unchecked |
| Variations | Field-trial testing config off in official builds (`cef_preference.h:124-127`; `f4ecc23`, 2023-08-30). Seed fetch not stated | — | seed: **unchecked** |
| Metrics and crash | Crash upload needs a `ServerURL` ("default to empty", `cef_crash_util.h:61`). Windows crash/TPM metrics are disabled (`5fcb2d3`, `e885497`). UMA not mentioned | no ServerURL | crash: off; UMA: **unchecked** |
| Spell-check dictionaries | CEF uses Chrome's SpellcheckService (`browser_host_base.cc:1030-1040`). Chromium fetches missing dictionaries from `redirector.gvt1.com/edgedl/chrome/dict/` ([source](https://chromium.googlesource.com/chromium/src/+/80.0.3987.149/chrome/browser/spellchecker/spellcheck_hunspell_dictionary.cc)); macOS may use the system checker | `browser.enable_spellchecking` (`17c2ecd`) or empty `spellcheck.dictionaries`; unchecked | expect on Linux; unchecked |
| GCM | Patched off (`components_gcm_disable`, `d7ea7aa`, 2026-01-26), in branches from 7871 | — | none |
| Gaia ListAccounts | Off by default (`ff57d4e`, 2026-09-29) in 8078 and 8127; not in 8037 or older | — | none from M156 |
| Domain Reliability | Chromium switch only | `--disable-domain-reliability` | **unchecked** |
| Background networking | Chromium: "Disable several subsystems which run network requests in the background" | `--disable-background-networking` | coverage **unchecked** |
| Lens, Gemini | Disabled by CEF (`chrome_main_delegate_cef.cc:374-381`) | — | off |
| Translate, new-tab page | Nothing in CEF's source | — | **unchecked** |
| On-device AI models | Playwright's Chromium reports `downloadable` | — | CEF **unchecked** |
| Privacy Sandbox | Alloy: not initialized (`e65da8f`); Chrome style: nothing found | — | **unchecked** |
| Remote debugging | Off unless `remote_debugging_port` is set (`general_usage.md:549`) | leave unset | off |

Also to watch in the capture, from [Brave's list](https://support.brave.app/hc/en-us/articles/36223805247245-What-does-brave-remove-from-the-Chromium-engine): the network time tracker, the Google URL tracker, DNS prefetching, WebRTC log upload and address normalization.

Switches go in `CefApp::OnBeforeCommandLineProcessing` (or on the command line unless `command_line_args_disabled`, `cef_types.h:283`); preferences go through `CefPreferenceManager`.

### The capture (Linux)

**Method** (`probe/tools/p8-run.sh <name> [switches]`): the probe on `about:blank`, a fresh profile unless `KEEP_ROOT=1`, with `--proxy-server=http://127.0.0.1:8888`. The runs before `silent-125` lasted 130 s and ended with a kill, except `seeded-fresh2`, which ran 125 s and quit in order; the script now runs 125 s and the probe quits in order (`--quit-after=125`), as on the Mac, and writes the exact command as its log's first line. The proxy (`logproxy.py`) logs every request line and refuses it; with `--ignore-certificate-errors` it also ends TLS itself and logs the inner request line, so paths are seen; nothing is forwarded. `strace -f` of every process logs `connect()` (loopback included) and the names in DNS queries sent on sockets connected to port 53, to catch anything that does not use the proxy (`p8-strace.py`; an earlier version read names from any `sendto` and reported a false `pdate.googleapis.co`; the summaries were regenerated). The later runs also write Chromium's net log (`--log-net-log`), read by `netlog-hosts.py` and `netlog-errors.py`. Not covered: UDP other than DNS beyond what `connect()` shows, and contact after 125–130 s or from pages other than `about:blank`. Outputs: `probe/out/p8-<name>-proxy.log`, `-direct.txt`.

**At CEF's defaults** (runs `default`, `default-tls`, and `all` and `policy`, which changed nothing):

| Contact | What it is (from the path) | Silenced by | Checked in run |
|---|---|---|---|
| `clients2.google.com/time/1/current` | network time tracker | pref `network_time.network_time_queries_enabled` false (global) | `prefs` |
| `redirector.gvt1.com/edgedl/chrome/dict/en-us-10-2.bdic` | spell-check dictionary | pref `browser.enable_spellchecking` false (per context); only from the second launch, see below | `prefs-second` |
| `update.googleapis.com/service/update2/json`, every ~60 s | component updater | `--component-updater=url-source=http://127.0.0.1:9/` (sends it to a refused port). Not by `--disable-component-update`, nor the pref `component_updates.component_updates_enabled` | `combined` |
| `www.google.com/async/folae?…udm=50` | AI Mode eligibility (`AimEligibilityService`) | `--google-base-url=http://127.0.0.1:9/` (also moves every Google URL Chromium builds, e.g. the default search engine's) | `silent` |
| `www.gstatic.com/…/translate_ranker_model_20170329.pb.bin` | translate ranker model | `--translate-ranker-model-url=http://127.0.0.1:9/`. Not by the pref `translate.enabled` | `silent` |
| `safebrowsing.googleapis.com/v4/threatListUpdates:fetch` (in 2 of 4 default runs) | Safe Browsing list update, without an API key | pref `safebrowsing.enabled` false: not seen in the runs with it (a sometimes-event, so weakly checked) | `prefs*` |
| DNS for `dns.google`, 198 queries to 8.8.8.8, outside the proxy | Secure DNS's automatic upgrade probe | pref `dns_over_https.mode` "off" (global) | `prefs` |

Not seen in any run: the variations seed, UMA, crash upload, Domain Reliability, the Google URL tracker, GCM, Gaia.

**Silenced.** `--prefs-off` sets, through `CefPreferenceManager` in `OnContextInitialized` and `OnRequestContextInitialized`: globally `component_updates.component_updates_enabled`, `network_time.network_time_queries_enabled` (false) and `dns_over_https.mode` ("off"); per context `browser.enable_spellchecking`, `translate.enabled`, `safebrowsing.enabled` and `default_search_provider.enabled` (false). The last one also turns off the default search engine; which of the set each contact needs beyond the table is not separated.
- On a profile that already had them, with the three URL switches, the run `silent` saw nothing: no proxied request, no connect, no DNS.
- On a fresh profile (`silent-fresh`) the dictionary was still fetched once: the preferences are set after the spell checker starts.
- `--seed-prefs` writes spell check (off, and an empty dictionary list), translate and Safe Browsing preferences into the `Preferences` files of `Default` (the profile the Chrome bootstrap makes), `default` and `saved` before the first launch. Seeding only `default` and `saved` did not stop the fetch (`seeded-fresh`); seeding all three with the dictionary list did (`seeded-fresh2`: no proxied request and no connect in 125 s, then an orderly quit). Which of the two changes did it is not separated. Reproduced once by the script, with the command recorded (`p8-silent-125.log`, first line: `./probe --url=about:blank --proxy-server=http://127.0.0.1:8888 --quit-after=125 --log-net-log=… --ignore-certificate-errors --prefs-off --seed-prefs --component-updater=url-source=http://127.0.0.1:9/ --google-base-url=http://127.0.0.1:9/ --translate-ranker-model-url=http://127.0.0.1:9/`): no proxied request, no connect, only the refused port-9 requests in the net log, orderly shutdown. That is two runs of the final setting, one with its command recorded (`seeded-fresh2`'s log does not record its switches; its net log's refused port-9 requests, `p8-netlog-port9.txt`, show the component-updater and Google base URL switches in effect; the ranker switch is not evidenced); Safe Browsing, seen in 2 of 4 default runs, stays weakly checked.
- The redirected requests never connect: Chromium refuses port 9 itself (`ERR_UNSAFE_PORT` in the net log, `p8-netlog-port9.txt`), and `strace` shows no connect to it.
- The in-memory context was not captured.

### The capture (macOS)

The same proxy and net log on the Mac (`mac-job.sh`'s `p8`, `p8rlz` and `rlz2` sections), 125 s on `about:blank`, a fresh profile each run, with the mock keychain and the debugging port on; one run per configuration. Logs: `probe/out/mac/request13-*`, `request14-*`, `request15-*` (RLZ identifiers redacted). No `strace` on macOS, so contact outside the proxy is seen only as far as the net log records it.
- **Defaults** (request 13): the network time query, the component updater, the AI Mode eligibility check, the translate ranker and Safe Browsing, as on Linux; no dictionary fetch (macOS spell-checks with the system); and `clients1.google.com/tools/pso/ping?as=chrome&brand=…&events=C5S,C8S&rlz=…&id=…`, an RLZ ping with RLZ access-point codes and a machine identifier.
- **Where the values come from.** A fresh profile was used every time, so the brand, RLZ codes and identifier come from state outside the probe's profile: perhaps the RLZ store or brand file of the Google Chrome installed on that Mac. **Unchecked**; so is whether the ping happens at all on a Mac without Google Chrome.
- **What was tried**, each once, against the silencing set (`--prefs-off --seed-prefs` and the three URL switches): the set alone (request 13); plus `--disable-background-networking`; plus `--disable-extensions` (request 14); plus the default search engine off and home page `about:blank` seeded into `Default/Preferences` before the first launch; plus `--no-first-run`; plus `rlz_ping_delay` −1 seeded into `Local State` (request 15). The ping was sent in all six. Plus `--proxy-bypass-list=clients1.google.com` with `--host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1, EXCLUDE localhost"`: the request was still made, and failed on the machine (`ERR_NAME_NOT_RESOLVED` in the net log, nothing at the proxy). That is a redirection, not an off switch.
- **Timing.** The ping came 91.2–94.1 s after the proxy started (the probe launches about a second later) in all seven runs that sent it, so a 125 s run leaves about 30 s of headroom; a later second ping would not be seen.
- **The framework.** `mac-job.sh`'s `rlzstrings` section, logged in `request15-result.log`: `strings -n 6` of the framework contains `/tools/pso/ping`, `PingRlzServer` and the Local State preference `rlz_ping_delay`, and no string shaped like a switch name containing `rlz` (21 strings mention `rlz`; not listed). The Linux `libcef.so` has none of these strings (`probe/out/p8-linux-rlz-strings.txt`), which fits the ping not being seen on Linux.
- **Not tried**: a managed policy (a configuration profile or a plist under `/Library/Managed Preferences`), a Mac account without Google Chrome or its RLZ state, removing or blocking that state in `~/Library`, a CEF build without RLZ, and blocking the host outside Chromium (a firewall or `/etc/hosts`). The first three need the Human, and the probe was kept from touching anything outside `~/Desktop/Browser`.

**Against the fail line** ("contact that can't be turned off"): on Linux nothing seen lacks a way off, though three of the ways are redirections to a refused port rather than switches (a decision). On macOS no preference or switch tried stops the RLZ ping; a resolver redirection keeps it local. The line is **not hit**, by the Human's ruling above (a block counts, re-checked at every CEF update). On Linux, `--disable-component-update`, `--disable-background-networking`, `--disable-domain-reliability` and a Chromium policy file in `/etc/chromium/policies/managed/` changed nothing seen; that policy path is Linux's, and macOS takes policy from managed preferences instead, which was not tried.

## P9: the developer's tools

Linux (`probe/out/p9.log`, `p9-cdp.txt`) and Mac (`probe/out/mac/p1.log`, `request4-result.log`):

| | Linux | macOS |
|---|---|---|
| DevTools opens for a page (`ShowDevTools`) | works, in its own window (`p9-devtools-linux.png`) | works: `has_dev_tools=1`, a `devtools://` target loaded with the page's title; no screen capture (no grant), so the window itself is **unconfirmed** |
| Remote debugging (`remote_debugging_port`) | `/json/version`: Chrome/156.0.8078.100, protocol 1.3 | the same |
| Playwright `connectOverCDP` | connects (`version()` 156.0.8078.100), lists the pages, reads a title, `goto` and `evaluate` on an existing page | connects, lists the pages, reads a title, `evaluate` on an existing page (playwright-core 1.63.0 installed in the job's folder); `goto` not tried |
| Playwright `newPage` | fails ("Cannot read properties of undefined (reading '_page')"); CEF opened a Chrome-style tabbed window that Playwright did not attach to | fails the same way |
| Playwright `goBack` | times out waiting for `load` at defaults: the back navigation is restored from the back/forward cache, which fires no `load` (navigation type stays `navigate`). With `--disable-back-forward-cache` (which Playwright passes to the browsers it launches itself) it completes in 57 ms; `waitUntil: 'commit'` works either way (`p9-goback.txt`) | not tried |

DevTools docked inside our own window is not shown: hosting the DevTools popup in a `CefWindow` of ours crashed (see P1's table); CEF's own window works. A test harness that needs fresh pages would have the app open them (or use `/json/new`, which created a target here) rather than `newPage`: **unchecked** with Playwright.

## P10: the comparison page

`p10.html` is self-contained. A CSP of `default-src 'none'` with inline script and style only means it makes no external requests. It writes JSON into `<pre id="p10" data-done="true">` and `window.__P10_RESULT__`, with a summary table above. It reports:
- the user agent, `userAgentData`, and `getHighEntropyValues` including `fullVersionList`;
- MSE and `canPlayType` for 14 codec strings: H.264 (Baseline and High), AAC, VP8, VP9 (WebM and MP4), AV1 (MP4 and WebM), Opus (WebM and MP4), HEVC (`hvc1`, `hev1`), MP3 and FLAC;
- EME for Widevine and Clear Key (CENC, H.264 + AAC);
- the presence of 50 APIs, listed in the page's `PRESENCE` table;
- a few local answers: AI `availability()`, `gpu.requestAdapter()`, the speech voice count, and the keys of `window.chrome`.

Each check is time-limited to 4 s and records its failure; none throws.

**Sample: Playwright's Chromium, not CEF, not Chrome.** Command: `NODE_PATH=$(npm root -g) node tools/p10-run.js /home/claude/cef-probe/p10.html`, run 2026-11-24, headless `chromium.launch()`, `/opt/pw-browsers/chromium-1243/…/chrome`, `browser.version()` 153.0.8010.12. Full output: `p10-playwright-sample.json`. The page's only request was `file:///home/claude/cef-probe/p10.html`. That shows nothing about the browser's own traffic.

| Check | Result |
|---|---|
| User agent | `…HeadlessChrome/153.0.8010.12…` |
| fullVersionList | HeadlessChrome 153.0.8010.12; Not_A Brand 8.0.0.0; Chromium 153.0.8010.12 |
| Codecs | H.264, AAC, VP8, VP9, AV1, Opus, MP3, FLAC: MSE true, `probably`. HEVC: false, empty |
| EME | Clear Key granted. Widevine refused (`NotSupportedError: Unsupported keySystem or supportedConfigurations.`) |
| Present | WebUSB, WebHID, Serial, WebGPU (but `requestAdapter()` gave `null`), WebXR, Translator, LanguageDetector, Summarizer, LanguageModel, PaymentRequest, the credential, FedCM and WebAuthn APIs, DigitalCredential, Topics, Protected Audience, Private State Tokens, Storage Access, speech recognition and synthesis (0 voices), Push, Notification, Document PiP, File System Access, EyeDropper, PressureObserver, getScreenDetails, queryLocalFonts, Media Session, MediaKeys, VideoDecoder, WebTransport |
| Absent | `window.chrome`, Web Bluetooth, WebNN, Writer, Rewriter, Proofreader, Shared Storage, Attribution Reporting, Web Share, BarcodeDetector |
| AI availability | `downloadable` for LanguageDetector, Summarizer, LanguageModel. Translator: no answer within 4 s |

Presence alone overstates what works: WebGPU is present with no adapter, and speech synthesis with no voices.

### Results

`probe/tools/p10-diff.py A B` lists where two runs differ. Runs: CEF in the probe on Linux (`probe/out/p10-cef-linux.json`, `file://`) and on the Mac (`probe/out/mac/p10-cef-mac.json`); Chrome stable 158.0.8127.38 on the Mac with a temporary profile (`p10-chrome-mac.json`). Chrome stable on Linux: **unconfirmed** (not installed in the workspace; the Playwright Chromium sample above stands in, and it is not Chrome).

| Check | CEF 156 (Linux, Mac) | Chrome 158 (Mac) |
|---|---|---|
| Brands | Chromium 156, Not:A-Brand; no "Google Chrome" | Chromium, Google Chrome, Not.A/Brand |
| H.264, AAC (MSE and `canPlayType`) | no | yes |
| HEVC | no | yes |
| VP8, VP9, AV1, Opus, MP3, FLAC | yes | yes |
| Clear Key (CENC, H.264+AAC) | refused (no H.264/AAC to decrypt) | granted |
| Widevine | refused | granted |
| `window.chrome` | present: `app`, `csi`, `loadTimes` | present |
| Protected Audience (`joinAdInterestGroup`, `runAdAuction`) | present | absent (fresh profile) |
| AI APIs (`availability()`) | Translator, LanguageDetector `downloadable`; Summarizer, LanguageModel `unavailable` on Linux, `downloadable` on the Mac | the same, except Summarizer: no answer in 4 s |
| Speech voices | Linux 0, Mac 180 | 199 |

The comparison mixes two things: CEF 156 against Chrome 158 is also two milestones apart, so a difference may be the milestone rather than CEF (the brands and versions certainly are; the codecs and Widevine are not milestone features). So the gap a README must state: the CEF builds used here play no H.264, AAC or HEVC, and have no Widevine. Clear Key was refused, but it was tried only with H.264 and AAC, which these builds lack; Clear Key with VP9 or Opus is **unchecked**. These are properties of CEF's standard binaries (built without proprietary codecs); a build with them is ours to make and license: **unchecked**. Differences between CEF on Linux and on Mac are platform ones (platform strings, WebGPU adapter, Web Bluetooth, Web Share, BarcodeDetector present on the Mac only).

## What remains

| Question | What remains | Needs |
|---|---|---|
| P2 | Developer ID signing and notarization; a Finder launch of a downloaded (quarantined) copy; the Keychain under a stable identity | a paid Apple Developer account; the Human |
| P4 | the cost across milestones for a code base larger than the probe; bundling, signing, review and testing in the timing; a profile written by one version opened by the next | the browser itself; an on-disk profile kept across the update |
| P5 (Mac) | the drag out of a page | the Accessibility grant for the loop's Terminal |
| P7 | the probe's glue against the marks, section by section (P3b) | — |
| P8 | the RLZ ping on macOS: on a Mac account without Google Chrome, under a managed policy, in a CEF build without RLZ; longer runs and real pages; the in-memory context; which seeded preference closes the dictionary fetch | the Human (a second account, a policy profile); CEF's source for RLZ |
| P1, P9 (Mac) | screenshots of the window and of DevTools | the Screen Recording grant, or the Human looking |
| P3 | the sandbox's cost (`chrome-sandbox` on Linux) | — |
| Phase 2 | B-S1 (the keyboard after the first click on a lane); a check that covers the release's Select; the slice on macOS; the other trusted pages through the bridge; the harness's scenarios on CEF; a live PAC block's selectivity after a flip, in profile contexts, with the user's own proxy kept, and of the Mac's RLZ ping | the Mac loop; the Human |
| P10 | Chrome stable on Linux; Chrome 156 on the Mac, to separate milestone from CEF; Clear Key with VP9 or Opus | a Linux machine with Chrome; an older Chrome |

## Notes from the Human, 2026-11-24 (for planning, if the probe passes)

- The platform-code reduction (P7) is significant; the release pace (P4) is acceptable, a manual release per CEF update being fine (an automated one, a scheduled build on a new `cef` crate version, can come later).
- Chrome style or Alloy style: features only one style allows are judged case by case: keep the feature, or accept an equally good alternative.
- Point anchoring must be redesigned for CEF (no isolated world), and is judged solvable.
- The README of the Chromium browser leads with its browser-agnostic novelties: point anchoring, the rows pane as built, the trust toggle and the launcher; and states the gaps from Chrome (P10) and the lack of Safari and Firefox honestly.

## Phase 2: a migration slice

**Status:** measured 2026-11-25, on Linux only, in Alloy style. A thin slice of the browser was ported onto the probe's CEF setup, timed and counted, and its checks were re-run with kept logs after a fresh review. The slice's numbers come from runs. The migration estimate at the end is a **judgement**, anchored on those runs and on the oracle's own record; it is not computed.

**Inputs:**
- The oracle: `/home/claude/wt/oracle-slice`, commit `b67d7bb` (`origin/m6/merge`), used read-only. Line counts here are taken at that commit. P3b's were taken at `faef99e`, so these are larger; for example, `ui.md` has 3717 Rust code lines here and 2845 there.
- The slice: `slice/`, a second package beside `probe/`. It is built in the probe's target folder against the same CEF (`cef =156.7.0`, `/home/claude/cef-dl/cef_linux_x86_64`).
- Its tools, in `slice/tools/`: `run.sh` (launch), `cdp-check.py` (the CDP check), `cdp-runs.sh` (fresh launches with their logs kept), `mutant.sh` (a mutated build put through a check), `xdo-check.sh` (the real-mouse checks) and `count.py` (line counts). Outputs are in `slice/out/`.
- The time log: `slice/out/time.log`, the start and finish of each part in UTC.

### What the slice is

There is one Alloy-style Views window. It holds the oracle's bar page (`assets/chrome/index.html`) and sidebar page (`assets/chrome/pane.html`), and one content view per lane. The oracle's UI model drives it: `mako::ui`, `NavigatorFile`, `Ui::layout`, `Ui::bar` and `Ui::pane`, with the pane's and the bar's parsers. It reads and saves `navigator.toml`.

**Real-mouse checks** (`slice/tools/xdo-check.sh`; xdotool on Xvfb `:97` with openbox, the window activated; one run, `slice/out/xdo/`). After each step the script keeps a screenshot (`1-press.png` to `6-resize.png`), `navigator.toml` as saved, and the slice's log (`slice.log`). It writes its verdicts to `checks.txt`.
- A click on lane 2 logs `Press`, then `Select`, and shows lane 2's page: passes.
- After that first click, lane 2's page has the keyboard: **fails**. This is a bug, B-S1 below.
- A held drag of lane 3 to the top logs `MoveTo { at: 0 }`, and the file's order becomes gamma, alpha, beta: passes.
- ✕ on the second lane logs `Close` and `entry-stopped`, and the file no longer holds alpha: passes.
- New makes a launcher lane, and the bar is empty: passes.
- An address typed into the bar, then Enter, loads in the new lane and is saved: passes.
- A resize to 1000×600 re-arranges the views: passes.

**B-S1, a bug found, open.** On the first click on a lane whose view the press creates, no view ends up with the keyboard. A second click on the same lane gives it to the lane's page. This was seen by hand and by `xdo-check.sh`. Three fixes were tried and none helped, so none is kept: asking for focus again when the view's browser is created, and again when its page has loaded. The cause is not known. A guess, **unchecked**: focusing a view in an overlay that has just been shown is lost. The oracle relies on a new view taking the keyboard as it is built (`main.md`, "Messages from the pane").

**Not in the slice:** pairs, the terminal, dialogs, downloads, refusal pages, history, icons, trust, favorites, settings, the menu, full screen and the outline. Back, Forward, Reload and Stop are wired, but no check was run on them.

**How the model is reused.** The oracle's library crate cannot be a path dependency without building wry, tao, WebKitGTK and GTK: its `Cargo.toml` lists them unconditionally, even though the library uses none of them.
- So the slice's `build.rs` copies the oracle's `src/*.md` into `OUT_DIR` and runs the oracle's own tangler on them (`tangle/tangle.rs`, included by `#[path]`).
- `slice/src/mako.rs` includes the tangled `lib.rs`, as the oracle's `src/roots/lib.rs` does.
- "Unchanged" in this section means compiled from the oracle's own sources by its own tangler. No text was compared, and nothing was copied by hand.
- The oracle's unit tests of these modules pass in the slice's build, with no engine present. `cargo test --lib` gave 476 passed, 0 failed and 2 ignored, the 2 being the oracle's own ignores. That is all 478 `#[test]` in `ui.tests.md`, `viewer.tests.md` and `blocklist.tests.md` (`slice/out/unit-tests.log`, one run). They test the model, not CEF.

**How the pages talk to Rust (the bridge).** The pages call `window.ipc.postMessage(json)`, the name wry gives them, and the slice keeps the pages unchanged.
- **Serving.** The pages are served byte for byte (`include_bytes!` of the oracle's files) on `app://localhost`, by a scheme handler factory registered on the trusted views' own in-memory request context, with the oracle's CSP headers.
- **The renderer side.** `OnContextCreated` binds `window.ipc.postMessage`, read-only, as a V8 function. It is bound only in a main frame whose URL is on `app://localhost/`, and it sends the string to the browser process as a process message.
- **The browser side.** It accepts a message only from a bar or pane client whose frame is on that origin. Rust answers with `ExecuteJavaScript("window.mako.update(…)")`, as the oracle does with wry's `evaluate_script`.
- **Options it beat.** CEF's message router: cef-rs ships a Rust port (`cef::wrapper::message_router`, `window.cefQuery`), but it is request-and-response with its own state, and the pages would still need a shim injected to keep `window.ipc`. A custom scheme taking POSTs: the pages would change. Console messages: a hack.
- **Checked.** In every run of the CDP check, both content views (two) lack `window.ipc` and both of our pages have it.
- **Not run.** Whether a content view can load `app://localhost`. The content views' context has no handler for the scheme, so the load should fail there (**unchecked**).
- The design is a decision; see below.

**Lines.** These are non-blank lines, from `python3 -I slice/tools/count.py /home/claude/wt/oracle-slice` → `slice/out/counts.txt`. Oracle sources count Rust code lines inside fences.

| What | Compiled or served unchanged | New |
|---|---:|---:|
| `ui.md`, `viewer.md` less its content-rule writer, `wrapper/unix.md`, `lib.md` | 3717 + 425 + 92 + 4 | |
| …of which compiles, but is replaced or dead on CEF: `blocklist.md`, whose whole job is converting lists to WebKit's content-rule format, and `viewer.md`'s content-rule writer (3 lines name `url-filter`) | 1485, and part of `viewer.md`'s 425 | |
| `assets/chrome/index.html`, `pane.html` | 468 + 1312 | |
| `slice/src/main.rs`: header (`use` lines) | | 15 |
| glue (app, scheme, bridge, clients, window, event queue) | | 382 |
| model (state, `apply_for`, `arrange`, save) | | 128 |
| content (one view per lane) | | 32 |
| sidebar (`handle_pane`, `push_pane`) | | 70 |
| bar (`handle_bar`, `navigate_typed`, `push_bar`) | | 69 |
| `build.rs`, `mako.rs`, `Cargo.toml` | | 33 + 4 + 32 = 69 |

`main.rs` has 696 code lines.
- 117 of them occur verbatim among the code lines of the oracle's `main.md` and `wrapper/mod.md`, and 156 are braces alone (`count.py`).
- The sidebar carries the most, 46 of 70: `handle_pane` is the oracle's, less the test hooks and the keyboard's handover.
- The 299 lines of model, content, sidebar and bar stand in for about 835 code lines of `main.md` (its bar, pane, applying, arranging, telling, saving and opening sections), with most features left out. So that is not a like-for-like ratio.

**Time** (`slice/out/time.log`; an agent's wall-clock minutes, not a developer's):

| Part | Minutes | Note |
|---|---:|---|
| Setup: worktree, reading `ui.md`, `main.md` and the pages | 2.5 | a first survey came before it: its end is logged (as the setup's start), its start is not |
| Model hookup: `Cargo.toml`, `build.rs` tangling, the library | 2.3 | includes the first build, 98 s |
| Glue, sidebar, bar and content | 4.2, plus 2.0 not logged | written in one pass, so not separable by part. Includes three builds, the layout surprise and the launcher fix. The 2 minutes from 08:19:49 to 08:21:51 (reading CEF's views headers) are not in the log |
| The CDP check, first version | 1.5 | |
| Counting and the harness survey | 1.1 | |
| Unit tests in the slice | about 1.1 | the `cargo test` run, 66 s; logged in its commit only |
| The runtime host block (below) | 8.5 | the coordinator's request |
| The review's evidence: mutants, `xdo-check.sh`, B-S1's tries | not logged | commit `9f8451c` |

These minutes are the agent's alone, with the phase-1 probe as a template. The estimate does not scale from them.

**What assumed wry or WebKit**, in what the slice reused:
- **`ui.md`, 8 code lines.** `failure` maps WebKit's and NSURL's error domains and codes (`WebKitNetworkError` 302, `g-tls-error-quark` 2, `NSURLErrorDomain` −1200, and so on) to the error page's kinds. CEF reports `cef_errorcode_t` (`OnLoadError`), so these lines and their tests change. No other code line in `ui.md` or `viewer.md` names an engine, but prose and semantics do. For example, "WebKit blanks the title at every commit" shapes when main gives a blank title, and the slice treats every main-frame address change as a commit. Whether those semantics hold on CEF is **unchecked**.
- **`blocklist.md` and `viewer.md`'s rules** write WebKit's content-rule JSON, which nothing in CEF reads (P6, P7). See the table above.
- **The pages.**
  - `window.ipc.postMessage` is wry's name, kept by the bridge.
  - `-webkit-user-select` and `-webkit-user-drag` are prefixes Chromium also reads; the pane's drag worked.
  - Two workarounds for WebKitGTK in `index.html`, a self-drawn focus ring and `ISO_Left_Tab`, are harmless in Chromium as far as is known (**unchecked**).
  - `pane.html` uses `overflow-y: scroll` because WebKitGTK ignores `scrollbar-gutter`. Under CEF on Linux, the pane therefore shows a classic scroll track with arrows at all times (`slice/out/xdo/*.png`). The look is a decision; see below.
- **`pane-drag.js`**, a test hook not used by the slice, reaches `window.webkit.messageHandlers.ipc`, which is WebKit's.

**CEF behaviours found:**

| What | Seen as | Answer in the slice |
|---|---|---|
| A `CefWindow`'s root has a layout by default (`get_layout()` is `Some`, a fill layout), which overrides `SetBounds` on a child view | the content view covered the whole window, bar and pane included | every view is an overlay (`AddOverlayView` with `CEF_DOCKING_MODE_CUSTOM`), placed by the oracle's `ui::layout` rectangles through `CefOverlayController::SetBounds`, and laid out again from the window's `OnLayoutChanged` |
| A new lane's content view reports `about:blank` as its address | the bar showed `about:blank`, and the launcher's lane was given that address | address changes are ignored for a launcher lane |
| A new request context must be initialized before a view is made on it (P1) | — | the trusted views are made in its `OnRequestContextInitialized` |
| After the first click on a lane, no view has the keyboard (B-S1) | `document.hasFocus()` false in every view | open |
| CDP's mouse events don't move the keyboard as a real click does | with CDP's input, the pane kept the keyboard after the click, with the window activated or not | the keyboard is checked with the real mouse only (`xdo-check.sh`) |
| Window handles under X | `xdotool search --name slice` finds a 10×10 helper window, not the browser's. `run.sh` activates that one with `--sync`, which waits about 15 s before returning (15.38 s and 15.22 s in two timed launches, `slice/out/activation-timing.txt`); the browser's window ends up active all the same | the scripts after `run.sh` use the active window (`xdotool getactivewindow`); `run.sh`'s own activation still targets the helper, so it costs about 15 s per launch |

### The integration-style check over CDP

`slice/tools/cdp-check.py` drives the running slice through the debugging port, using `probe/tools/cdp.py`:
1. **A press on lane 2.** It sends CDP mouse events inside the pane's own page, at the second lane's row (`[data-mako="row e4"]`). Checked after the press alone, before the release: the bar's address shows `beta.html`. This is the oracle's S3 rule, that a lane is chosen as the button goes down. Checked after the release: beta's content view is `visible` and alpha's is `hidden`.
2. **A typed address.** It clicks the bar's field, then sends `Input.insertText` and Enter. Checked: that lane's own content view, by the same target id, navigates to `delta.html`, and the bar shows it.
3. **What runs.** Checked: the targets are exactly our two pages and the lanes run so far, no content view has `window.ipc`, and both of our pages have it.

**Runs** (`slice/tools/cdp-runs.sh 4 slice/out/cdp-runs`):
- Four fresh launches each passed all 9 checks. Each launch's log and check output are kept.
- The check itself took 0.31 to 0.67 s.
- `cdp-runs.sh`'s launch-to-ready was 17.5 to 18.6 s. That includes `run.sh`'s `--sync` activation of the helper window, about 15 s (above). Timed apart from it, ready (the bar's `ready`) came at 1.65 s and 1.60 s (`slice/out/activation-timing.txt`). The mutant launches took 2.6 to 2.7 s in all; why their activation did not wait is **unchecked**.

**Can it fail?**
- **The no-press mutant** (`slice/tools/mutant.sh no-press`: the pane's Press selects nothing) fails at the press step and exits 1 (`slice/out/mutant-no-press/`).
- **The no-select mutant** (the pane's Select ignored) passes every check (`slice/out/mutant-no-select/`). Its log confirms it ran: after Select, nothing is arranged. The press already selects. What the release's Select adds is the keyboard, and CDP's input can't show that (above).
- **The real-mouse check doesn't catch no-select either** (`CHECK=xdo slice/tools/mutant.sh no-select` → `slice/out/mutant-no-select-xdo/`). The mutant gets the same 9 passes and 1 failure as the unmutated slice. Its "Press then Select" step passes because the mutant still logs the Select message it received, which is what the step greps for; nothing is arranged after it. Its keyboard step fails, as the slice's does, because of B-S1.
- So no check in the slice covers the release's Select.

**What it would replace in `tests/integration/run.py`** (26,549 non-blank lines, 154 scenarios). Counts are occurrences by `grep -o`, definitions included, at `b67d7bb`:
- The ways the harness reaches inside our own views:
  - the test hooks' timed steps, sent as if from the bar or the pane (`.send(`: 167, not all of them sends of a hook, unchecked);
  - the rects hooks that ask a view where its elements are (`ui_rects(` 8, `bar_rects(` 48, `popup_rects(` 9: 62 calls and 3 definitions);
  - `pane-drag`, synthetic pointer events through `pane-drag.js` (23: 18 `pane_drag(`, one of them the definition, and 5 `"pane-drag"`).
  CDP reads and sends these from outside, and `main.md`'s test hooks, 432 code lines, would go.
- Some of the 511 `xdo(` (one of them the definition): the clicks and drags inside our views. CDP's input can't stand in where the keyboard matters (above). Drags across views or out of the window need the real mouse too.

It would not replace:
- the namespaces, Xvfb and the test server (`tests/support/server.py`, 2,945 lines by `wc -l`);
- the X-level waits (`XCONN`, 57);
- the screenshots;
- the browser's own test log. Its waits (`logged(` 588, `wait_for(` 116, `events(` 246) read what Rust decided: navigations, saves, refusals. `main.md` writes 116 `testlog::event!` and the wrappers 42.

Its cost here was 1.5 agent minutes for one scenario, on a CDP client that was already written. It needs a debugging port in test builds; see the decision below.

### Blocking a host while the browser runs

The question was whether a host that the browser contacts by itself can be blocked or unblocked while it runs, or only at launch. On Linux, for the component updater, **a live setting looks possible**: one run in each direction worked. Selectivity after a flip was not shown.
- **How.** The global preference `proxy` ("Local State", set through the global `CefPreferenceManager`; `can_set=1`) is set at run time to a PAC script (a `data:` URL, `pac_mandatory`). The script sends `update.googleapis.com` to a refused port, `127.0.0.1:9`, and every other host to the logging proxy. The network service logs `PROXY_CONFIG_CHANGED` at the moment of each call.
- **Runs** (`probe/tools/p2-hostblock.sh` and `p2-netlog-updater.py`; logs in `probe/out/p2-hostblock-*`; a fresh profile, no `--proxy-server`, one run each):
  - **Blocked from the start, then unblocked at 30 s.** The updater's requests at 0 s ended `ERR_PROXY_CONNECTION_FAILED` and never reached the proxy. Under the same PAC, the network-time and gstatic requests (1.5 s and 4.5 s) did reach it. After the flip, the updater's next request, at 60 s, reached the proxy.
  - **The reverse.** The 0 s request reached the proxy. The 60 s request, after the block at 30 s, ended `ERR_PROXY_CONNECTION_FAILED`.
- **Not shown.**
  - That other hosts still pass after a flip to the block: only the updater was watched across a flip, and the other services came at start only.
  - What the two `proxy config -> {}` lines at 0.0 s are. Each is a first configuration (no previous one) from its own net-log source, and only one source changed at each flip. My reading is that they are the profile request contexts' own configurations, which start direct and did not follow the global preference (**unchecked**). If so, a block set this way may not reach what pages in those contexts request.
- **What does not work, or was not found.**
  - `OnBeforeResourceLoad` does not see the browser's own requests. In P8's `default` run the proxy saw six hosts while the context's handler logged no request. CEF's header names only browsers, service workers and `CefURLRequest` as sources (`cef_request_context_handler.h:66-82`).
  - `--host-resolver-rules` is a switch read at start. No API in `include/` changes it at run time (by grep; not run).
- **Limits.**
  - While the PAC script is in force, it replaces the user's own proxy settings. Folding them in is a decision; see below.
  - On the Mac, request 13's RLZ ping went through the proxy, so the same block should reach it (**unchecked** on the Mac).
- **For the Human's ruling:** as far as one run each way shows on Linux, a block of the browser's own contact need not wait for a restart. It is not shown that a live block keeps everything else working.

### Migration estimate, per part of the browser

- **What was measured:** a Linux slice of the bar, the sidebar and one content view per lane, in Alloy style; the model and its unit tests in the slice's build; one CDP scenario; and phase 1's measurements of downloads, dialogs, full screen, blocking and packaging.
- **What was not:** any macOS behaviour of a migrated browser; the other trusted pages; the rest of the glue; the harness's scenarios on CEF; and B-S1's cause.
- **How the figures were made:** each low, likely and high is the Agent's judgement, in calendar days of this project's process: the same unit as the oracle's record (17.0 calendar days for the whole oracle), but not computed from its pace. Weeks are those days ÷ 7. Each is anchored on the evidence in its row, on the oracle's lines in scope, and on where the oracle's own time went (below). None is computed from lines divided by a pace.

**The oracle's record, as calibration.**
- From its first commit (2026-11-07 22:56) to `b67d7bb` (2026-11-24 23:11) is 17.0 days and 1,249 commits (`git log --oneline b67d7bb | wc -l`; first and last `%ad`).
- At `b67d7bb` it held 28,107 Rust code lines in `src/`, 33,928 non-blank lines in `tests/` and 3,996 in `assets/`, about 3,900 a day. That is a whole-project average, dominated by first writing. A port's work is of another kind, so the average is context, not a rate.
- Where the oracle's time actually went, from `docs/HOW.md` and `git log`:
  - **The Mac lagged each milestone by days.** M3 was earned on Linux 11-09 and Simplify 11-10; both went through the Mac's manual check 11-13 to 15. M4 was earned on Linux 11-19 and on the Mac 11-22. M5 was earned 11-24 with 14 Mac items carried unchecked. Mac work ran to request 78.
  - **Review rounds.** M5's code review had four reviewers and then two rounds of fixes.
  - **Harness flakes and races.** These are B27, B45 (load flakes at 4 workers) and B71. Two of the 4 failures in a full suite of 3,447 were races, fixed in the tests. Beside them is B88, not a flake: the harness's machine-bound defaults, and its deleting the browser's logs even on a failed run, so that a rare failure can't be diagnosed afterwards.

**The rows.** Every section of `main.md` and of `wrapper/mod.md` is in one row, by its heading. For `linux.md` and `macos.md`, P7's section tables give the mark; a section marked CEF goes with the row of its feature. Oracle code lines in scope are counted from the fences at `b67d7bb`. In days:

| # | Part (sections in scope) | Low | Likely | High | Evidence | Unmeasured |
|---|---|---:|---:|---:|---|---|
| 1 | UI model: `ui.md`, `viewer.md` less its rules | 0.2 | 0.5 | 1 | compiles unchanged in the slice; its 476 unit tests pass; 8 engine-specific code lines (`failure`) | WebKit-shaped semantics (title blanking, what counts as a commit, `ViewNavigator`) against CEF's callbacks |
| 2 | Sidebar and bar: the two pages; `main.md` "Messages from the bar" 138, "Messages from the pane" 73, "Telling the bar and the pane" 84 | 0.2 | 0.5 | 1 | both pages unchanged and working through the bridge; `handle_pane` 46 of 70 lines carried; press, drag, close, New, typed address and resize pass with the real mouse | B-S1, the keyboard after a click; no check covers the release's Select; the scroll track's look; `pane-drag.js` |
| 3 | The other trusted pages: downloads, find, popup, settings, launcher and error pages (978 lines); `main.md` "The popup" 114, "The settings" 190, "Find, zoom and printing" 148, "The launcher's messages" 33, "What is dropped on the launcher" 37, "The launcher" 19, "Refused addresses" 123, "The favorites" 42; wrappers' find, zoom, print and folder chooser (P7: CEF) | 0.3 | 0.7 | 1.5 | the bridge and scheme carry any bundled page (a list entry each); P7: CEF has find (P5: a match count works on both systems), zoom, print and `RunFileDialog` | none of these pages was run; drops on the launcher (CefDragData, Alloy only) |
| 4 | Wrappers into CEF glue: `mod.md` "The platform boundary" 0, "Views…" 15, "Trusted views" 159, "The bundled pages" 51, "Content views" 67, "Events" 58, "What the platforms report" 23, "View keys" 23, "Clicks" 8, "Placing views" 14, "The guard at the widget" 4, "Choosing the platform" 8; `main.md` "Arranging the views" 182, "The outline's grey" 70, "Dragging a divider" 8, "Events from a page's view" 175, "Building content views" 25, "Running views" 60, "Opening a page's view" 16, "A web page" 93, "New pages" 50 (pop-ups); P7's glue sections (1,424 lines at `faef99e`), icons included; `mod.tests.md` 261, `linux.tests.md` 137 | 1 | 2 | 5 | the slice's 382 glue lines cover the scheme, the bridge, trusted contexts, the window, overlay placement and the client handlers; P5: favicon with a workaround, pop-up handling in P7's marks | the outline and dividers (no mouse events on views), keys and accelerators, focus (B-S1), drops on the bar, the background colour, the click guard |
| 5 | `main.md`'s core: "Modules and imports" 19, "The program" 75, "The browser's state" 55, "Starting the browser" 214 (restore at launch), "Lifecycle triggers" 43, "The event loop" 105, "The browser's commands" 115, "Applying a change to the rows" 57, "Loading what the user asked for" 26, "Saving the navigator" 19; `main.tests.md` 232 | 0.5 | 1 | 2.5 | 3 lines name `wry::`; the rest calls the wrapper's API, shaped on wry's `WebView` and tao's loop; the slice's event queue, about 40 lines, stood in for the loop; 117 lines carried | which `WebView` calls (`evaluate_script` with callbacks, `can_go_back`) become asynchronous on CEF; start-up and restore |
| 6 | Trust and per-page stores: `main.md` "Trust" 19, "What trusted mode keeps" 21, "Clearing what trusted mode keeps" 22; `mod.md` "The saved store" 163, "The kept sign-ins" 82; the wrappers' saved-store sections (P7: CEF) | 0.3 | 0.7 | 1.5 | P5: a saved and an in-memory `CefRequestContext`, cookies and `localStorage` kept or not as expected (Linux; the Mac with the mock keychain) | a store per page (D46) as one request context each: cost and limits; the Keychain decision |
| 7 | Terminal: `main.md` "Terminal messages" 40, "A terminal" 39; `wrapper/unix.md`; `terminal.html` | 0.1 | 0.3 | 1 | the pty compiles and its tests pass in the slice; the scheme can serve xterm.js (three more entries) | xterm.js under Chromium; the paste guard; the keyboard in a terminal (B-S1's kind) |
| 8 | Block lists: `main.md` "Block lists" through "The compile helper" (692), `mod.md` "The block lists' size" 1 and "Checking a list again" 10, `blocklist.md` 1,485 and its tests 3,098; the wrappers' content-rule sections (P7: CEF → shared) | 0.5 | 1.5 | 3 | P6: a one-rule matcher in `OnBeforeResourceLoad`, per context, on both systems; everything `blocklist.md` writes is WebKit's format; the browser's own contact can be blocked live (above) | the matcher decision (ours or `adblock-rust`); the local-network guard's rules; speed on full lists |
| 9 | Dialogs: P7's "→ shared" dialog sections (most of 1,949 lines) | 0.3 | 0.7 | 1.5 | P5: `CefJSDialogHandler` answers alert, confirm and prompt with our values, on both systems | our box as a trusted view over a page; the sign-in box (`GetAuthCredentials`); ending a page's dialogs before a navigation (D159) |
| 10 | Downloads: `main.md` "The downloads panel" 48; the wrappers' download sections (P7: CEF) | 0.1 | 0.3 | 0.7 | P5: download, pause, resume and content checked on both systems; `ui::DownloadList`'s tests pass | the panel's page through the bridge; downloads from the link menu |
| 11 | Full screen: `main.md` "Full screen" 77; the wrappers' sections (`macos.md` 223) | 0.1 | 0.3 | 0.7 | P5: `OnFullscreenModeChange` → `CefWindow::SetFullscreen` and back, on both systems | Escape (ours in Alloy style); a lane not shown leaving full screen; the Mac's one-step fill (B67) |
| 12 | Point anchoring's redesign: `mod.md` "Keeping what's under the pointer still" 0 and the anchoring scripts the content views run (D158) | 0.5 | 1.5 | 3 | P7: no isolated-world API in CEF; the Human (2026-11-24): to be redesigned, judged solvable | CDP `addScriptToEvaluateOnNewDocument` with `worldName`, untried; the design itself |
| 13 | The OS lifecycle: the wrappers' "Termination signals", "Waking from sleep" and macOS's "The menu bar" (P7: ours, about 300 lines) | 0.1 | 0.3 | 1 | they don't touch the engine | CEF's own signal handlers (`disable_signal_handlers`); the menu bar beside CEF's `NSApplication` subclass |
| 14 | The integration harness: `run.py`, `tests/support/`, `main.md`'s test hooks ("Test hooks" through "The cookie probe", 432), the source checks (`no_bridge`, `no_devtools`, `test_hooks`) | 1 | 2.5 | 6 | the CDP check works and the no-press mutant fails it; it replaces about 250 call sites of the hooks and the hooks' code; the test log stays if the port keeps its events | how many of the 154 scenarios pass on CEF; CDP can't check the keyboard; scenarios on WebKit's events or processes; the record of flakes (B27, B45, B71, B88) |
| 15 | macOS behaviour parity: rows 2 to 14 made to work and checked on the Mac. The whole migration counts as one milestone's lag, done after the Linux work rather than alongside it, because that is how the record ran: each milestone was built and earned on Linux, then taken through the Human's Mac loop | 3 | 4 | 6 | the record: every recorded lag is 3 to 6 days (M3 4–6, Simplify 3–5, M4 3); phase 1 needed 16 Mac requests | every row's Mac half. The record gives no ceiling for the high: M1 and M2 never ran on a Mac, and M5 carried 14 Mac items unchecked |
| 16 | Mac packaging | 0.2 | 0.5 | 2 | P2: an ad-hoc-signed `.app` with five helpers runs from a shell | Developer ID signing, notarization, the Keychain under a stable identity and a Finder launch, all gated on a paid Apple Developer account (the Human) |

Not in any row:
- `macos.md`'s "In front of wry's delegates" and "Small helpers", and the platform intros, which go with wry (P7: CEF);
- `main.md`'s "Events" and "What wry's results mean here", which hold prose only;
- history and icons, which have no row of their own: their code is in `ui.md` (row 1) and in "Events from a page's view" (row 4).

**Totals.** These are sums of the rows above, in calendar days.

| | Low | Likely | High | Expected, PERT: Σ(a + 4m + b)/6 | Expected, triangular: Σ(a + m + b)/3 |
|---|---:|---:|---:|---:|---:|
| All 16 rows, days | 8.4 | 17.3 | 37.4 | 19.2 | 21.0 |
| …in weeks, rounded down | 1.2 | 2.4 | 5.3 | 2.7 | 3.0 |
| Linux only (rows 1–14), days | 5.2 | 12.8 | 29.4 | 14.3 | 15.8 |
| …in weeks, rounded down | 0.7 | 1.8 | 4.2 | 2.0 | 2.2 |

Caveats beside the total:
- **Correlation widens the range.** The rows are not independent. Glue, core, focus and the harness move together, and a CEF surprise in one usually costs in several. So the true spread is wider than a sum of independent rows would give, and the high figure is not a ceiling.
- **The Mac.** Row 15 takes the migration as one milestone's Mac lag, done after the Linux work, at the record's 3 to 6 days. Nothing migrated has run on a Mac, and the record gives no ceiling: M1 and M2 never ran there and M5 carried 14 items. Row 16, packaging, is gated on the Human's Apple account.
- **The harness.** Row 14 is the widest. No scenario of `run.py` has run on CEF, and the record shows flakes even on the engine it was written for.

A fresh reviewer's independent judgement, about 1, 2 and 5 to 6 weeks, lies close to these figures.

**Final range, the Agent's judgement:** low **8.4 days** (about 1.2 weeks), likely **17.3 days** (just under 2½ weeks), expected **19.2 to 21.0 days** (about 2.7 to 3 weeks), high **37.4 days** (about 5⅓ weeks), and wider than that if the correlated parts go wrong together. All are calendar days of this project's process. For comparison, the oracle itself took 17.0 days.

The estimate assumes:
- **Alloy style throughout.** Chrome style would change rows 4, 11 and 12, and is the Human's to choose for the product.
- **The decisions below,** not yet made.
- **The phase-1 decisions,** also not yet made: the Keychain and the matcher (P8's "turned off" is closed: a block counts, re-checked at every update).
- **No codec build** (P10).
- **No update cost across milestones** for this code base (P4).
