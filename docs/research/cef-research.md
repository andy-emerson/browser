# CEF research for Mako's Chromium track (draft for the Human, 2026-12-19)

Read-only research. Nothing in either repository was changed.
The rule it applies (the Human, 2026-12-19): the WebKit build (`browser`, the oracle) decides what the user sees and can do; CEF decides how it is built. Where CEF has its own mechanism, use it if the user's outcome is the same (Familiarity). Windows comes through the CEF build.

**Sources and limits.**
- Oracle: `browser` `main` at `100d853` (fetched): `docs/WHAT.md`, `HOW.md`, `WHY.md` (principles, D186, D187, D213, D219), `tangle/tangle.rs`, `build.rs`, `tests/complete_items.rs`. Archive: `docs/archive/project/reviews/cef-probe-report.md` (the M5.5 probe), `notes/C1.md`, `C2a.md`, `C2b.md`, `C3.md`. Local draft `/home/claude/drafts/c3a-lessons.md`.
- CEF build: `mako-browser` `origin/c3a2/t1-stores` at `384bd49` (fetched): `src/main.rs` (4,202 lines), `src/mac.rs` (1,093), `src/ui.rs` (2,440), `src/navigator.rs` (2,977), `src/viewer.rs`, `src/bin/mako_helper.rs`, `tools/bundle.sh`, `Cargo.toml`.
- CEF API facts: the doc comments in `cef-dll-sys 156.7.0+156.0.31` (`src/bindings/x86_64_apple_darwin.rs`, generated from CEF 156's headers; cited below as **[h: function]**) and `cef 156.7.0` (`src/sandbox.rs`, the `wrap_*!` macros).
- **Not read:** the Project doc `claude/plans/CEF-native-instructions.md`. This session has no Projects tool, and no copy is on disk. Its claim that multi-view forces Alloy is checked in §4 against the header, not against the review.
- **Unchecked** marks a claim from reading alone, with no run behind it. No CEF code was run for this report.

Legend for §2: **N** native (CEF does it); **N+UI** CEF's mechanism, Mako's own UI around it; **M** Mako builds it; **X** not possible with stock CEF; **Δ** Chromium's expected behaviour differs from the oracle (see §7).

---

## 1–2. Feature inventory, and the CEF-native way for each

### Window, lanes, Sidebar, sections

| Feature (oracle) | D | CEF mechanism | Mako still builds | Mark |
|---|---|---|---|---|
| One window: bar, Sidebar, page area; min 600×320 | D13, D198 | CEF Views `CefWindow` + `BoxLayout`, `Panel`s (the C1/C2 code already does this, CD1) | layout arithmetic (`ui::arrange`) | N+UI |
| Lanes of 1–3 pages side by side, dividers, kept until restart | D37–D39, D177 | one Alloy `CefBrowserView` per page in a box panel; dividers: today an AppKit drag loop (`mac.rs::track_divider`); a Views `Panel` with mouse events is the portable route (unchecked whether Views panels get drag events from cef-rs) | divider logic | N+UI |
| Active viewer, grey outline, hollow cursor | D176 | `CefWindow::add_overlay_view` **[h: add_overlay_view]** with a 2 px `Panel` per edge, in place of `mac.rs`'s `OutlineBand` NSViews | outline grey (`ui::outline_grey`) | N+UI |
| Sidebar 300 px, Open/History/Favorites tabs, pills, icons | D181, D203, D170, D90, D192 | our `app://` page in an in-memory context, message router (CD2) | the page (copied byte-for-byte, CD4) | M |
| Sections, drags on pointer events, select on press, drop preview, placeholder cards | D178, D179, D185, D199, D211 | none (our page) | all | M |
| New at top, lanes added without visiting, Home | D118, D217, D218, D169 | none | all | M |
| Hidden pages keep running | D30 | Views: a hidden `BrowserView` keeps its renderer | — | N |
| Closing a page, `window.close()` closes its lane | D41, D113, D193 | `CefLifeSpanHandler::do_close` (Alloy only **[h: do_close]**) / `on_before_close` | the flip/close bookkeeping (c3a lessons) | N+UI |
| Launch at the launcher, frame and Sidebar restored | D54, D201, D227 | none | `navigator.toml` | M |
| Window title follows the page | — | `on_title_change` → `CefWindow::set_title` (Alloy doesn't do it itself, probe line 80) | one call | N+UI |

### Navigation, address field, search, launcher, error pages

| Feature | D | CEF mechanism | Mako builds | Mark |
|---|---|---|---|---|
| Bar: Back/Forward/Reload-Stop/Home/New, kind icon, star, shield, menu or gear, bell | D171, D229 | `CefBrowserHost` go_back/reload/stop; `on_loading_state_change` | the bar page | N+UI |
| Address field: engine's URL, registrable domain emphasised, never page text | D35, D141 | `on_address_change` | `ui::display` (psl) | N+UI |
| Typed address: scheme rules, `javascript:` refused, credentials rules, Brave search, suggestions with inline completion, nothing sent while typing | D78, D215, D216 | none: Chromium's omnibox is Chrome-style UI and not reachable from an Alloy view | all (oracle `ui.md` rules) | M |
| Launcher: Terminal, New Markdown, drop card, Table, favorites cards | D118, D192, D205, D232 | file picker: `CefBrowserHost::run_file_dialog` | the page | N+UI |
| Error pages: refused address, refused drop, load failures by kind; Reload retries | D141, D174, D190, D212 | `on_load_error`; `on_certificate_error` (return 0 cancels: no Chrome interstitial **[h: on_certificate_error]**). Chromium's own net error pages are on by default under the Chrome bootstrap, Alloy style included ([cef-announce](https://groups.google.com/g/cef-announce/c/s1WaovAopFo)) | Mako's page for refusals; for engine failures **Δ** Chromium's page or Mako's (§7 Q5) | N or M |
| Full screen: only the shown and focused page; Esc leaves | D66, D77 | `on_fullscreen_mode_change`: with Alloy the client calls `CefWindow::set_fullscreen`; Chrome style does it itself **[h: on_fullscreen_mode_change]**; Esc is ours in Alloy, via `exit_fullscreen` from `on_pre_key_event` **[h: exit_fullscreen]** | hide bar and Sidebar; the refusal | N+UI |
| User agent: Safari's on macOS | D209 | CEF's own UA (Chrome/156) | nothing; **Δ** Chromium's UA is the familiar one here | N |

### Trust switch and its members

| Feature | D | CEF mechanism | Mako builds | Mark |
|---|---|---|---|---|
| One switch: untrusted (level 3) or trusted (level 2); fixed for a view's life | D106, D154 | a `CefRequestContext` given at view creation | switch, shield | N+UI |
| A flip ends every web page; on-screen pages reload; pop-ups go with their opener | D154, D195 | close the browser; the forced end that works is dropping the last `BrowserView` ref (c3a lessons, `29ed215`); `close_browser(1)` closes the whole window (`0734c93`) | flip list, generations (exists in `main.rs`) | N+UI |
| **Site data**: untrusted, a store per page in memory, shared with pages it opens; trusted, one store on disk | D46, D126, D167 | `request_context_create_context` with empty `cache_path` = in memory (c3a lessons); pop-ups default to the opener's client and context **[h: on_before_popup]**; trusted store on disk waits for signing (CD6: Keychain) | context-per-page bookkeeping | N |
| **Blocking**: EasyList + EasyPrivacy while untrusted, kept current | D102, D103, D107, D150, D153 | `CefResourceRequestHandler::on_before_resource_load`, per request (probe P6: works); matcher `adblock-rust` (CD5, closed). Element hiding needs CSS put into the page: no CEF API; an isolated world through in-process DevTools (below) | list updates, the engine's rebuild, cosmetic injection | N+UI |
| **History** recorded only while trusted | D168, D207 | CEF exposes no history service (no history struct in the 156 bindings' list of `_cef_*_t`) | `history.toml` as in oracle | M |
| **Passwords in addresses** | D215 | `get_auth_credentials` answers the first challenge **[h: get_auth_credentials]** | the rule | N+UI |
| Kept sign-ins: trusted until quit, untrusted with the store | D152, D182 | `get_auth_credentials` (return 0 cancels **[h]**); `clear_http_auth_credentials` on the context | the box, the cache | N+UI |
| Clear Browsing Data: history, cookies and site data, cache | D180, D188 | `CefCookieManager`, `clear_http_cache`, `clear_http_auth_credentials` on the context; "every kind WebKit keeps" (IndexedDB, service workers) has no single CEF call. In-process DevTools `Storage.clearDataForOrigin` is the likely route (unchecked) | the panel | N+UI |
| Trust at launch setting; member settings | D227, D230 | none | Settings | M |

### Stores (files)

| Feature | D | CEF | Mako | Mark |
|---|---|---|---|---|
| `navigator.toml` v7, `settings.toml` v4, `history.toml`, `favorites.toml` v3; damaged files set aside; atomic writes; own data folder (CD3) | D28, D31, D44, D230, D252, D267 | none | all; reuse the oracle's readers | M |
| Trusted store `web-data` | D167 | CEF profile folder under `root_cache_path` | — | N |

### Local files, Markdown viewer and editor

| Feature | D | CEF mechanism | Mako builds | Mark |
|---|---|---|---|---|
| Typed `file:` address; `.md` → viewer, CSV/Parquet/Arrow → grid, JSON as text; folders refused | D232, D196 | `on_before_browse` decides | the rules | N+UI |
| Local pages' links: Markdown and table files anywhere; other files only in the page's folder (macOS) | D88 | `on_before_browse` has `user_gesture` and the frame, so a user's click is known without a script report **[h: on_before_browse args in main.rs]**. This may remove the oracle's `makoGuard` click report (unchecked) | the rules | N+UI |
| Web pages' `file:` links ask in the right pane | D262–D264, G44 | Chromium refuses them, as WebKit does. Whether `on_before_browse` or `on_open_urlfrom_tab` sees the refused click is unchecked | question, notice | M (unchecked) |
| Markdown viewer on `mako-md://`, JS off, strict CSP, own reader thread, caps | D47, D225, D231 | `CefSchemeHandlerFactory` registered per request context (the `app://` lesson: a scheme resolves only in a context that registered it); `BrowserSettings.javascript = disabled`; CSP header from the handler | comrak and math-core rendering, the reach rules (oracle `markdown.md`, reusable as is) | N+UI |
| Editor: modes, split, Rust-held text, Download, unsaved-edits question, New Markdown | D226, D233–D241, D245–D248 | trusted page + router | all (oracle `editor.md`) | M |

### Table viewer

| Feature | D | CEF | Mako | Mark |
|---|---|---|---|---|
| Grid, Arrow readers on their own thread, only on-screen rows sent, inert text | D228, D232 | trusted page + router | all (oracle `table.md`, `grid.md`) | M |
| Sort, filter, saved queries (W7, planned) | W7 | none | all | M |

### Terminal

| Feature | D | CEF | Mako | Mark |
|---|---|---|---|---|
| Shell in a PTY, xterm.js, Shell/Font settings | D11, D250, D251 | trusted page + router | portable-pty (it has a Windows ConPTY back end; unchecked here) | M |
| Paste guard, bracketed paste, middle-click primary selection (Linux) | D36, D222 | none | all | M |
| Drops: quoted path, link word, text through the paste check | D221, D265, D266 | `CefDragHandler::on_drag_enter` gives `CefDragData` with file names **[h: on_drag_enter]**, but there is no drop callback for windowed views: Mako must remember the data at enter and act on our page's own `drop` event (unchecked design; the probe left "how a trusted view takes it" unchecked, probe row 1880) | the pairing | N+UI (unchecked) |
| Links: OSC 8 and URLs, ⌘/Ctrl-click, hover target, asking for file/local | D249, D260, D261 | none | all | M |
| Closing hangs up | D53 | none | `unix.md`; Windows: ConPTY close (unchecked) | M |

### Notices, downloads, dialogs

| Feature | D | CEF mechanism | Mako builds | Mark |
|---|---|---|---|---|
| Right pane: Notices and Downloads, the bell | D229, D244 | an overlay view (`add_overlay_view`) over the page area | the page | N+UI |
| Downloads: folder, names, numbering, list, pause/resume/cancel, interrupted ≠ finished | D94, D101, D104, D112, D123, D128, D136, D172 | `CefDownloadHandler`: `on_before_download` sets the path; with no handler Alloy cancels, Chrome style shows its own UI **[h: get_download_handler, on_before_download]**; `on_download_updated` gives progress and a callback with cancel/pause/resume; Save Link As is the engine's (the oracle's macOS link-menu workaround, D160, goes) | name rules, list | N+UI |
| JS dialogs: alert/confirm/prompt, leave-page, drawn in the page's view, only that page held, 2,000-char cap, ended by navigation | D114, D152, D159, D164, D186 | `on_jsdialog` and `on_before_unload_dialog`: return 1 and call the callback when our dialog closes **[h: on_jsdialog, on_before_unload_dialog]**. Today's code keeps CEF's own leave question and learns of its close through DevTools (`watch_questions`, `question_closed`, `Page.javascriptDialogClosed`). Drawing our own dialog (D186: one page of ours) makes Mako the one that knows, and that DevTools path could be removed | the dialog page as an overlay over its page | N+UI |
| Sign-in box | D152 | `get_auth_credentials` | the box | N+UI |
| Uploads: the system picker, only chosen files | D100 | `CefDialogHandler` default = native picker **[h: on_file_dialog]** | — | N |
| Permissions: camera, mic, location, notifications | C4 (D213: ask every time untrusted, remember per site trusted) | `on_show_permission_prompt`, `on_request_media_access_permission`; Alloy's default is ignore or deny, Chrome style's is Chrome's prompt **[h]** | prompt UI, per-site memory | N+UI |
| Saved passwords (G19 → C4) | D48 | **no password-manager or autofill API** in the 156 bindings' struct list | all, plus Keychain / Credential Manager / libsecret | M |

### Favorites and history

| Feature | D | CEF | Mako | Mark |
|---|---|---|---|---|
| Favorites: page or lane, sections, star, drag to tab, `favorites.toml` | D204, D219 | **no bookmarks API** in the 156 bindings (D219's "use Chromium's own where CEF provides it" finds nothing to use) | all | M |
| History tab: filter, by day, Clear History | D207 | none | all | M |

### Settings, keys, menus

| Feature | D | CEF | Mako | Mark |
|---|---|---|---|---|
| Settings window: tabs General and Trust; Terminal group | D180, D188, D206, D242 | a second `CefWindow` holding our page | page | N+UI |
| Keys: ⌘ Safari letters on the Mac; Ctrl Chrome/Firefox letters on Linux (and Windows); the reserved set first | D166 | `CefWindow::set_accelerator` with `high_priority`; `CefBrowserView::set_prefer_accelerators` **[h]**; `CefKeyboardHandler::on_pre_key_event` | table | N+UI |
| A terminal gets every key | D202 | `on_pre_key_event` per view | rule | N+UI |
| macOS menu bar (Mako's own Quit) | D180, D245 | none in Views: an AppKit `NSMenu` (exists in `mac.rs`) | Mac code | M |
| Linux ☰ menu with submenus | D243 | none needed: the oracle's own page works on Linux and **Windows** alike | page | M |
| Right-click menu: the engine's | — | `CefContextMenuHandler`; Chromium's default menu (Alloy's is smaller than Chrome's; unchecked) | strip Inspect on our pages (exists) | N |

### Find, zoom, print, clipboard, drag and drop

| Feature | D | CEF | Mako | Mark |
|---|---|---|---|---|
| Find bar with count | D139, D189 | `CefBrowserHost::find` + `on_find_result(count, activeMatchOrdinal)` **[h]**; probe: `count=7` on both systems | bar page; **Δ** Chrome shows "3/7" where the oracle shows "7 matches" | N+UI |
| Zoom: Chrome's levels, per page, saved | D139 | `set_zoom_level` **[h]**. Chromium keys zoom by host within a profile (unchecked in CEF 156); untrusted pages each have their own context, so per-site there is per-page, but trusted pages would share zoom per host | **Δ** §7 Q6 | N |
| Print: system dialog | D139 | `CefBrowserHost::print`; Chrome style has print preview (forum report of crashes in Alloy before 125, [briskbard](https://www.briskbard.com/forum/viewtopic.php?p=9789)) | — | N |
| Clipboard during user action | D95, D122 | engine's | — | N |
| Dragging out | D99 | engine's | — | N |
| Drops on pages: only on elements that take them | D97, D144 | engine's; refuse with `on_drag_enter` (Alloy only, probe row 1702) | — | N |
| Drops on bar and launcher | D194, D118, D147 | `on_drag_enter` data + our page's `drop` (as the terminal) | pairing, the source check D147 (unchecked how to tell our own page is the source) | N+UI (unchecked) |
| Pane takes no drops from outside | D45 | `on_drag_enter` returns 1 | — | N |

### Anchoring, click guard, privacy guarantees

| Feature | D | CEF mechanism | Mako builds | Mark |
|---|---|---|---|---|
| Pointer anchoring, scroll anchoring, click guard, widget guard | D127, D132, D135, D140, D158, D184, D210 | CEF has no isolated-world API. In-process DevTools (`send_dev_tools_message`, not a port) can do it: `Page.addScriptToEvaluateOnNewDocument` with `worldName` "creates an isolated world with the given name" in every frame ([Page.pdl](https://chromium.googlesource.com/devtools/devtools-frontend/+/HEAD/node_modules/devtools-protocol/pdl/domains/Page.pdl)); **`worldName` is marked experimental**. The channel back would be `Runtime.addBinding` limited to that world (unchecked). Chromium has `overflow-anchor` scroll anchoring of its own, so the oracle's own scroll anchoring may be redundant (**Δ**) | script (oracle `anchoring.js`) | N+UI (experimental) |
| No bridge in content views | D7, D184 | the message router is installed in the renderer only for our own frames (`mako_helper.rs::own_frame`) | the check (`no_bridge` equivalent) | N |
| Local-network guard: a public page's requests to the machine or LAN refused; going there by navigation allowed | D9, D20, D60, D133, D223 | Chromium's **Local Network Access**: answer deny to `LOCAL_NETWORK` and `LOOPBACK_NETWORK` (permission types in 156 **[h: cef_permission_request_types_t]**; CD7 closed (b)). LNA covers subresources, `fetch()` and subframe navigations, not main-frame navigations ([I2S](https://groups.google.com/a/chromium.org/g/blink-dev/c/cwu_RUmBpzY)); shipped M142; split permissions M145 ([I2S split](https://groups.google.com/a/chromium.org/g/blink-dev/c/Zl3P6NHhMBw)). **Δ**: judged by resolved address space (fixes B4); local→loopback is also restricted; cross-origin iframes are blocked unless delegated (fixes B1); denied automatically in non-secure top-level contexts ([guide](https://developer.chrome.com/docs/modern-web-guidance/guides/security/local-network-access)); WebSockets were deferred in the I2S (whether 156 covers them is unchecked) | the C3a task-3 test (not yet run) | N (Δ) |
| Public sites need HTTPS; plain HTTP only to local | D9 | `on_before_browse`; Chromium's own HTTPS-First mode is a Chrome-style interstitial (unchecked in Alloy) | the rule | N+UI (Δ) |
| No timers in our code | D57, D138 | CEF's `post_delayed_task` exists and is the trap (C2b fix10 used it and was rejected) | check | M |
| A debug build adds logging, never behaviour; no remote-debugging port | 2026-11-28 principle | `on_before_command_line_processing` removes the switches (exists) | — | N |
| Google contact silenced (RLZ ping blocked on the Mac) | P8 ruling | `CefPreferenceManager` prefs, resolver rules; re-capture at every CEF update | the capture | N+UI |
| Lifecycle triggers: launch, wake | D108, D173 | none | per platform: NSWorkspace, logind, Windows `WM_POWERBROADCAST` | M |
| Block lists fetched with a session sharing nothing with pages | D137 | `CefURLRequest` in a context of its own: one code path on all three systems, replacing libsoup and Foundation | — | N |

### Planned

| Feature | D | CEF | Mark |
|---|---|---|---|
| Developer tools: Develop menu, Inspect for web pages only | D220, W11 | `show_dev_tools` (opens in its own browser **[h]**; DevTools pop-ups are Chrome style only, [cef-announce](https://groups.google.com/g/cef-announce/c/s1WaovAopFo)) | N |
| Extensions (Mako's optional parts: helper programs from a built-in catalogue, X1–X3) | Extensions | engine-agnostic: no CEF part. Chrome's extension API works only in Chrome style, and the Alloy one is gone ([cef-announce](https://groups.google.com/g/cef-announce/c/s1WaovAopFo)), which doesn't matter since D6 excludes browser add-ons | M |
| Branching history | W9 | `get_navigation_entries` reads only | M |

---

## 3. What CEF offers that Mako could use but doesn't

Value and cost are the Agent's judgement, except where a source is cited.

| Candidate | Mechanism | Value | Cost |
|---|---|---|---|
| Find count with position ("3/7") | `on_find_result` | Mac gets a count (WebKit had none) | none: already in the API |
| Real pause/resume on every system | `CefDownloadItemCallback` | WebKitGTK had no resume | low |
| Spell check | Chromium's SpellcheckService; `replace_misspelling`, `add_word_to_dictionary`; context-menu suggestions | familiar in forms and the editor | on Linux and Windows the dictionaries download from Google (probe P8: `redirector.gvt1.com`); the Mac uses the system's |
| PDF viewer | Chromium's PDF extension (the print handler's doc names a "PDF extension print button" **[h: on_print_start]**) | PDFs open in place | whether it works in Alloy style in 156 is **unchecked**; a one-hour probe |
| Print preview | Chrome style | familiar | Chrome style only, or unchecked in Alloy |
| DevTools | `show_dev_tools` | W11 for free | a Chrome-style pop-up window; D220's "never for Mako's pages" is a check of ours |
| Zoom bubble, status bubble | `chrome_zoom_bubble`, `chrome_status_bubble` settings | link hover URL in the corner is familiar | Chrome style only **[h]** |
| "Page unresponsive" dialog | `on_render_process_unresponsive` | a way out of a hung page | Chrome style draws it; in Alloy Mako draws it (Terminate is a callback) **[h]** |
| Media | Chromium | VP8/9, AV1, Opus work | **X**: no H.264, AAC, HEVC or Widevine in stock CEF (probe P10); needs our own Chromium build, which D213 rejected. The README must say so |
| Overlays | `add_overlay_view` | outline, right pane, panels and dialogs without AppKit | removes most of `mac.rs`'s NSView work (unchecked how much) |
| `CefURLRequest` | own context | one block-list fetcher on all systems | low |
| Preferences | `CefPreferenceManager` | silencing Google contact, spell check on/off | prefs change between Chromium versions |
| Hang and crash recovery | `on_render_process_terminated` | a "this page crashed, Reload" page | low |
| Chromium's error pages | default | familiar, localized | see §7 Q5 |

---

## 4. The architecture question: Alloy or Chrome style

**What the header says** (CEF 156 `cef_runtime_style_t`, the same text in [126's docs](https://cef-builds.spotifycdn.com/docs/126.2/cef__types__runtime_8h.html)):
- "Alloy style Windows with the Views framework can host only Alloy style BrowserViews but Chrome style Windows can host both style BrowserViews."
- "A Chrome style Window can host at most one Chrome style BrowserView but potentially multiple Alloy style BrowserViews."
- Styles can be mixed at runtime, per window and per browser. The Alloy *bootstrap* is gone. Every app runs the Chrome bootstrap and picks a style per window or view ([cef-announce](https://groups.google.com/g/cef-announce/c/s1WaovAopFo)).

**Verdict:** the prior review's claim holds in the form "a window that shows two or more pages at once must make all but at most one of them Alloy". A lane of two or three Chrome-style pages in one window isn't possible.

| Option | What it gives | What it costs | Portability |
|---|---|---|---|
| **A. Alloy everywhere (today)** | every page behaves alike; `do_close`, `on_drag_enter` refusal (Alloy only, probe), windowless possible; nothing of Chrome's UI to hide | Mako draws prompts, downloads UI (already planned), full-screen handling, unresponsive dialog; no Chrome extensions (not wanted, D6); print preview and PDF unchecked | Views on macOS, Windows, Linux X11. Wayland: CEF issue #2804 still open, ANGLE's Wayland merge (May 2026) is the last blocker but not yet in CEF ([Phoronix](https://phoronix.com/news/angle-merges-wayland)) |
| B. Chrome-style window, one Chrome-style page (a lane of one), Alloy for the rest | Chrome's prompts, downloads bubble, print preview for that one page | two behaviours side by side: a page acts differently when its lane gains a second page, and moving it between styles means recreating the browser (losing its state; unchecked) | same |
| C. One Chrome-style top-level window per page, laid out as child windows over Mako's window | every page Chrome style | not one window any more (D13); stacking, focus and moving native windows per platform (macOS `addChildWindow`, Windows owned windows); the C2b fix10 lesson (native re-hosting, private class lookups) shows the risk | worst: three platform layers |
| D. Chrome style with Chrome's own tab strip | Chrome itself | tabs (D5 excludes) and Chrome's toolbar | — |

**Recommendation (the Agent's reasoning, on Simplicity and Familiarity at the user's level):** A. What Chrome style adds is UI that Mako replaces anyway (prompts, downloads, find, the omnibox). Mixing styles would make one page behave two ways. Familiarity here means Chromium's *page* behaviour, and that is the same in both styles.

**Process model and sandbox (macOS).**
- **Processes:** a browser process plus helpers. The bundle has five helper apps: `Mako Helper`, `(GPU)`, `(Renderer)`, `(Plugin)`, `(Alerts)` (`tools/bundle.sh`). Chromium spawns a renderer per site ([General usage](https://chromiumembedded.github.io/cef/general_usage)). Per-page in-memory contexts add no processes of their own (unchecked).
- **Sandbox today: off.** `Settings.no_sandbox = 1`, and `cef` is built with `default-features = false`, which drops `sandbox` (`Cargo.toml`, `main.rs::main`). cef-rs's `Sandbox` loads `libcef_sandbox.dylib` from the framework and calls `cef_sandbox_initialize` in each helper (`cef/src/sandbox.rs`). Turning it on is a helper change plus a bundle with that dylib. Under the trust model (untrusted pages, every protection) the sandbox off is a gap the README should state until it is on (unchecked: what it breaks).
- **Signing:** ad hoc today; Gatekeeper rejects it (probe P2). Developer ID, hardened runtime with the entitlements CEF's helpers need, and notarization all wait on W10 (unchecked which entitlements). The Keychain needs a stable identity (CD6, `--use-mock-keychain` today).
- **Windows:** cef-rs ships `x86_64_pc_windows_msvc` bindings and `build_util/win`. The main exe can also serve as the sub-process exe. The sandbox there links `cef_sandbox.lib` (unchecked with cef-rs).
- **Linux:** bindings ship; the sandbox needs user namespaces or the setuid `chrome-sandbox` (probe P3, cost unmeasured).

---

## 5. Literate rewrite: the oracle's tangler

**How it works** (`tangle/tangle.rs`, 610 lines, std only; `build.rs` 48 lines):
- Every `src/**/*.md` becomes `tangled/**/*.rs`. Line N of the output is line N of the Markdown, so compiler errors point at the `.md`.
- Only fences opened at column 0 with the info string exactly `rust` are code. Near-misses (`Rust`, `rust,ignore`) are errors.
- `x.tests.md` becomes `#[cfg(test)] mod tests` in `x.rs`. Test code anywhere else is refused.
- Doc comments and `cfg_attr` are refused in code.
- `.rs` files under `src/` are left alone. Crate roots are stubs in `src/roots/` that `include!` the tangled file.
- Checks beside it: `tests/complete_items.rs` (each block parses with `syn` as whole items, D63), `tests/commonmark_agreement.rs` (pulldown-cmark sees the same Rust).

**Reusable as is: yes, with packaging only.** It takes `package_root` and the fixed folders `src` and `tangled`.
- Copy `tangle/tangle.rs`, `build.rs` and the two tests.
- Add `[[bin]]` entries pointing at `src/roots/*.rs` for `mako-browser` and `mako_helper`.
- `ENFORCED` in `complete_items.rs` lists files by name, so it is per repo.
- License: the oracle is MIT OR Apache-2.0, and `mako-browser` says Proprietary. Same author, but say so in the copy.

**cef-rs specifics that shape the literate style:**

| Fact | Effect | Proposed convention |
|---|---|---|
| A handler is one `wrap_client!`/`wrap_life_span_handler!`… invocation. The macro emits the struct, `new`, `Clone`, `Rc` and the whole `Impl*` trait at once (read in the bindings), so its methods can't be split across blocks | D63's "one block, one item" makes each handler one block; today's `MakoLifeSpan` is about 95 lines, the window delegate about 165 | each macro method is a one-line call into a named free function, each with its own block and reason; the macro block reads as a table of contents |
| Callbacks have long signatures (`on_before_popup` has 13 `Option<&mut …>` arguments) | noise in prose | `_`-prefix unused arguments; the prose names only those used |
| cef-rs trait defaults return `Default::default()`, which is 0 where C++'s default is sometimes true (probe: windows couldn't resize) | silent behaviour loss | every delegate block states each default it overrides, with the header line |
| `unsafe`: 3 in `main.rs`, 91 in `mac.rs` (objc2) | the Mac code is where unsafe lives | `wrapper/macos.md` holds all of it, each `unsafe` with its invariant in prose, as the oracle's `macos.md` does |
| Thread-locals and statics stand for state (`BROWSERS`, `PARKED`, `ENDED`, `APP`) | hard to read in pieces | one `Session` document that owns the state and its invariants |
| Doc comments are refused | today's `///` and `//!` become prose | mechanical |
| The renderer side lives in the helper binary | a separate crate root | `src/helper.md` |

---

## 6. Proposed milestone outline for a rebuilt Chromium track

The order follows dependencies. Sizes are **judgement**, in the oracle's two-day units, and unchecked. The milestone names are new (R for "rebuilt"); the Human names them.

**Worth keeping from `mako-browser`, as knowledge or as code:**
- `main.rs`:
  - `register_app_scheme`, `serve_app`, `bundled` and the scheme factory (the `app://` per-context rule);
  - `ChromeQueries` (router handler; queries only from our own main frames);
  - `MakoLifeSpan::on_before_popup` / `on_after_created` / `do_close` (the born-generation rule for pop-ups);
  - `end_web_pages`, `end_page_view`, `park`, `drop_parked`, `end_view`, `end_popup` (the forced end that works);
  - `make_page_view`, `store_ready`, `take_waiting`, `log_store` (contexts created asynchronously);
  - `MakoApp::on_before_command_line_processing` (no debugging port);
  - `main` (loader, `execute_process`, settings).
- `mac.rs`: `setup_application` (the `CefAppProtocol` NSApplication), `command_letter` and `lane_step` (key routing), `track_divider`.
- `bin/mako_helper.rs`: the renderer router and `own_frame`.
- `tools/bundle.sh`.
- `tools/*_check.py`: the outside-driven checks and the `MAKO_TEST_STEPS` FIFO idea.
- `/home/claude/drafts/c3a-lessons.md` as the CEF lifecycle record.
- **Not worth keeping:** the pure modules `ui.rs` and `navigator.rs`. They are trimmed copies of the oracle (v5 without later versions). The oracle's own literate `ui.md`, `markdown.md`, `editor.md`, `table.md`, `grid.md` and `blocklist.md` tests are the better source. Also not worth keeping: the DevTools question tracking (replaced by own dialogs) and the NSView outline bands (replaced by overlays).

| # | Milestone | Claim | Evidence idea | Size (judgement) |
|---|---|---|---|---|
| R0 | Literate skeleton | the tangler, roots, both binaries and the bundle build; a window opens and quits in order on macOS | `cargo test` (tangle, complete items); launch log | 1 |
| R1 | Shell and platform boundary | one Alloy Views window with the bar page; `wrapper/macos.md` holds every `unsafe`; the same code builds for Windows and Linux (compiles, not run) | Mac launch log; cross-compile check (`cargo check --target x86_64-pc-windows-msvc`, unchecked if feasible without the SDK) | 1 |
| R2 | Lanes and Sidebar | the oracle's navigator model (`ui.md`, v7 files), the Sidebar page, lanes of three, dividers, sections, drags, outline as overlays | oracle unit tests re-tangled; the existing GUI checks re-pointed | 3 |
| R3 | Trust and stores | contexts per page and shared; flip; LNA deny; HTTPS rule | `stores_check.py`; an LNA test page (public→local refused, navigation allowed) | 2 |
| R4 | Blocking | `adblock-rust` in `on_before_resource_load`; lists fetched with `CefURLRequest`; cosmetic hiding through an isolated world | a request blocked in one context only; list update round | 2 |
| R5 | Downloads, dialogs, prompts | download handler + pane; own JS, leave and sign-in dialogs as an overlay page (D186); permission prompts (C4 rule) | scripted dialogs; downloads paused and resumed | 3 |
| R6 | Everyday | find, zoom, print, keys, menus (Mac menu bar; ☰ page elsewhere), Settings window, error pages, full screen, favicons | checks per feature; the Human's look | 3 |
| R7 | Anchoring and click guard | `anchoring.js` in a named world through in-process DevTools; widget guard | the oracle's anchoring scenarios ported | 2 (risk: `worldName` experimental) |
| R8 | Terminal | xterm.js page, portable-pty, paste guard, drops (enter data + page drop), links | oracle unit tests; bash/zsh checks | 2 |
| R9 | Local files, Markdown, editor, tables | `mako-md` scheme per context; oracle modules re-tangled | oracle tests; GUI checks | 3 |
| R10 | Favorites, history, address field and search | oracle's W2 and M6 | oracle tests | 2 |
| R11 | Windows | the same app on Windows: packaging, ConPTY, wake, keys, ☰ menu | a Windows run (needs a machine; neither the Agent nor the Human runs Windows today, D49) | 3+ |
| R12 | Signing and sandbox | Developer ID, notarization, sandbox on, real Keychain | Gatekeeper accepts; a Finder launch | 1 (needs W10's account) |

Total about 28 units, judgement only. The C1–C3a record (several fix rounds per task) suggests treating these as lower bounds.

---

## 7. Decisions for the Human

Each recommendation is the Agent's reasoning unless a principle is named. The user's view is a model of someone absent.

### Q1. Runtime style for pages
| Option | User | Developer |
|---|---|---|
| **(a) Alloy everywhere** | every page alike; Mako's own prompts and downloads | all known; most callbacks |
| (b) Chrome style for a lane of one | Chrome's UI for some pages only | two paths, recreating browsers |
| (c) A window per page | Chrome everywhere | not one window; native stacking per platform |

**Recommend (a)** (§4). Gates R1–R6.

### Q2. Rewrite in the literate paradigm now, or port incrementally
| Option | User | Developer |
|---|---|---|
| **(a) Rebuild from scratch (R0–R12), re-tangling the oracle's pure modules and porting CEF knowledge from `mako-browser`** | nothing usable until R3 or so | one source of truth for pure code; CEF code written with the lessons known |
| (b) Convert `mako-browser`'s files to `.md` as they are | the same app sooner | a 4,202-line `main.rs` with thread-local state becomes one long document; the trimmed `ui.rs` keeps diverging from the oracle |
| (c) Stay plain Rust | — | against D52/D63 for the oracle only |

**Recommend (a).** The pure code already exists in literate form in the oracle, and the CEF-specific code is the small part. Gates R0.

### Q3. Where shared pure code lives
| Option | User | Developer |
|---|---|---|
| **(a) Copy the oracle's `.md` modules, with a re-runnable check that names each difference (as CD4's look check does)** | — | drift caught; no shared build |
| (b) A shared crate (D213 rejected it) | — | setup cost; WebKit and CEF releases tied |
| (c) Copy by hand, no check | — | silent drift |

**Recommend (a)**, extending CD4's principle from the Sidebar to every copied module. Gates R2, R9, R10.

### Q4. Local-network guard semantics (LNA versus the oracle)
LNA is judged by the resolved address. It also restricts local→loopback, blocks undelegated cross-origin frames, and auto-denies in plain-HTTP top-level pages. The oracle judges by form, lets a local app reach anything local, and B1 lets a public frame in a local app reach the LAN.

| Option | User | Developer |
|---|---|---|
| **(a) LNA, deny both permissions (CD7 as closed), accept its differences** | stronger (B1 and B4 closed); a LAN app reaching `localhost`, or a plain-HTTP local app reaching the LAN, is refused where the oracle allowed it | no code; the differences recorded |
| (b) LNA plus Mako's own grant for local→local and local→loopback | the oracle's reach for local apps | a per-request rule in `on_show_permission_prompt` |
| (c) Mako's own check in the request handler (CD7 option a) | the oracle's exact rule | a matcher of ours; LNA's address-based check lost |

**Recommend (a)**, with (b) the fallback if a real local app breaks. It follows Familiarity and the Human's 2026-12-19 rule. WebSocket coverage in 156 must be tested first. Gates R3.

### Q5. Error pages for engine failures
| Option | User | Developer |
|---|---|---|
| (a) Chromium's own net error pages (on by default) | familiar Chromium pages, localized | none; they differ in look from Mako's refusal page |
| **(b) Mako's own page for every case** (the oracle) | one look, greys | `on_load_error` → load our page |
| (c) Chromium's for failures, Mako's for refusals | two looks | little |

**Recommend (b).** The colour rule and D141 ("nothing on it comes from a page") already decide it. Chromium's pages count as engine output under Familiarity, but they carry colour and the dino game. Gates R6.

### Q6. Zoom: per page (oracle) or per site (Chromium)
| Option | User | Developer |
|---|---|---|
| (a) Per site, Chromium's | familiar to Chrome users; under untrusted contexts it is per page anyway | no code; `navigator.toml`'s per-page zoom changes meaning when trusted |
| **(b) Per page, as the oracle** | predictable in a lane of two pages from one site | needs CEF's per-browser zoom, unchecked whether 156 keys it by host |

**Recommend (b)** if a one-hour probe shows `set_zoom_level` stays per browser in a shared context; otherwise put (a) to the Human again. Gates R6.

### Q7. Isolated-world scripts through DevTools' experimental `worldName`
The trust model counts a package's experimental features as untrusted.

| Option | User | Developer |
|---|---|---|
| **(a) Use it, recorded as an exception with a reopen trigger (its removal or change in a CEF update; checked at every update with P8's capture)** | anchoring and the click guard as in the oracle | in-process DevTools only, no port |
| (b) Main-world script | — | the page can see and defeat it: against D184 |
| (c) Drop anchoring on the Chromium track | loses a headline feature (the README leads with it, the Human 2026-11-24) | none |

**Recommend (a).** Gates R7, and cosmetic blocking in R4.

### Q8. Sandbox
| Option | User | Developer |
|---|---|---|
| **(a) On from R0 on macOS (helpers call `cef_sandbox_initialize`)** | untrusted pages get Chromium's process sandbox | a bundle change; the checks re-run under it |
| (b) Off until signing (R12) | weaker until then; the README says so | nothing now |

**Recommend (a)**, from the Security tree: every protection for level 3. Unchecked whether ad-hoc signing allows it. If it doesn't, that is a stop and (b) follows. Gates R0.

### Q9. Media codecs gap
Stock CEF has no H.264, AAC, HEVC or Widevine (probe P10). Our own Chromium build was rejected (D213).

| Option | User | Developer |
|---|---|---|
| **(a) Accept and state it in the README** | some video sites won't play | none |
| (b) Reopen D213 for a proprietary-codec build | plays | a build per update; licensing |

**Recommend (a)** for now, with D213's reopen trigger widened to name it. Gates the README only.

### Q10. HTTPS for public sites
| Option | User | Developer |
|---|---|---|
| **(a) Keep the oracle's refusal (D9)** in `on_before_browse` | the same | small |
| (b) Chromium's HTTPS-First with its interstitial | familiar Chrome warning, can proceed | Chrome-style UI, unchecked in Alloy |

**Recommend (a).** D9 is a guarantee, not a look. Gates R3.
