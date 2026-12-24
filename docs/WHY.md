# WHY

## Principles

### The root

**Everything necessary to do one thing well:** all of the things, and only the things, needed to do it. For this browser, the one thing is building and running browser apps: apps that use the browser as their interface, whether they're served from the web or from the user's own machine (D284).

Two principles come from the root:

- **Simplicity**, from "only the things". It applies to every feature.
- **Security**, from "all of the things". It applies wherever trusted meets untrusted, which is almost everywhere something comes from a third party.

### The trust model

Security can't be judged until what's trusted is stated. For this project:

- **Trusted:**
  - our own code (Rust, D2);
  - the engine the operating system supplies (D1, D49);
  - the packages on the trusted list: the dependencies in `Cargo.toml` (the latest added by D253 and D268, for the table viewer's sort and filter: `sqlparser`, the filter's SQL; Arrow's kernels `arrow-ord`, `arrow-select`, `arrow-string` and `arrow-buffer`; and `flate2`, `brotli-decompressor`, `lz4_flex`, `snap` and `zstd`, the memory estimate's own decoders), and xterm.js and its add-ons in `assets/terminal/vendor`. A package is trusted for its stable features; its experimental and deprecated features count as untrusted (D9, D20, D68). A deprecated item a dependency uses inside its own code doesn't count against it (D191);
  - the tools the tests run outside `Cargo.toml` (cargo-mutants, Xvfb, xdotool, tesseract, xclip and the like), as part of the user's own machine. [Human to rule: trust test tools this way, or record each as a decision like a package.]
  - the user, and their own machine, including the shell in the terminal.
- **Untrusted:** outside data, wherever it travels: web pages and what they carry, the contents of files, and program output.

**Three levels of trust for what the browser shows** (the Human, 2026-11-15, D106):

| Level | What | How it gets there | What it gets |
|---|---|---|---|
| 1. Built in | Our own interface: the bar, the Sidebar, the launcher, the panels over the page, the settings and error pages, the terminal's page | Only by being ours, never by a toggle | What only our own views may do, such as talking to the browser. The one exception is two narrow handlers for our own scripts in a web page's isolated worlds (D184) |
| 2. Trusted | Sites the user trusts | Only the user's opt-in | Security relaxed for function, keeping the protections that guard it from untrusted content. Never level 1's powers |
| 3. Untrusted | Everything else, local apps included | The default | Every protection |

Nothing defaults to level 2; a new default comes only from evidence. Trust is one switch, so the user isn't faced with a pile of separate security settings.

Adding a package to the trusted list is a decision, recorded below. A package earns trust only if it can deliver the feature *and* deliver it securely.

Trust runs through dependencies (the Human, 2026-11-10). A package that depends on an untrusted package can't be trusted itself, so before a package is trusted, its dependencies are looked at: if we don't trust them, we don't trust the package. It follows that once a package is on the trusted list, its dependencies are trusted too, for their stable features. Their trust is the reason for the package's, not inherited from it.

### How a decision is made

Each decision answers two questions, one per tree:

- **Simplicity: what shape does the feature take?** Asked once per feature.
- **Security: how is each crossing protected?** Asked only for features that survive Drop it and Defer it, and then once for each place the feature makes trusted meet untrusted.

A decision's **strategy** is the pair of answers: one Simplicity strategy, and a Security strategy for each crossing. The terminal, for example:

| Part | Strategy |
|---|---|
| The feature | Optimize for the niche, built on xterm.js and portable-pty |
| Pastes coming in | Harden it (D36) |
| Drops coming in | Keep it apart (D45) |
| Program output going out | Let it do its job (xterm.js) |

Answer each question honestly. Reaching Harden it then means the need is real and nothing trusted can make the crossing safe. Harden it as far as possible, and record what can't be made safe as a named risk in `HOW.md`.

Where the platforms differ, a question can get a different answer on each platform. On macOS, for example, some of wry's hooks do nothing.

![Strategies: the Simplicity and Security decision trees](strategies.svg)

### Principles

| Principle | Comes from | What it means | Guides | Evidence |
|---|---|---|---|---|
| **Simplicity** | The root: only the things | Focusing on the one thing keeps the code small, with fewer bugs, and easier to build and maintain. | The Simplicity tree | Through Minimalism and Familiarity, and directly D3, D5, D13, D27, D28, D31, D52, D55, D57, D58, D61, D62, D63, D71, D72, D73, D74, D80, D81, D84, D85, D86, D91, D93, D94, D98, D103, D105, D106, D107, D108, D109, D110, D111, D115, D116, D117, D119, D120, D121, D124, D125, D129, D132, D134, D135, D137, D138, D140, D144, D146, D149, D150, D158, D163, D164, D166, D168, D173, D175, D179, D180, D181, D182, D185, D186, D188, D192, D193, D195, D236, D238, D243, D244 |
| **Security** | The root: all of the things | Keep the trusted from being corrupted by the untrusted. | The Security tree | Through Trust |
| **Minimalism** | Simplicity | Build less: nothing the project doesn't need, and nothing before the milestone that needs it. | Drop it, Defer it | D6, D15, D16, D18, D19, D20, D22, D36, D42, D43, D47, D49, D50, D51, D54, D59, D64, D65, D72, D75, D79, D80, D89, D104, D109, D118, D126, D130, D131, D142, D172, D181, D188, D233 |
| **Familiarity** | Simplicity | Do what people expect. Developers don't invent anything new, and users don't learn anything new. | Meet expectations | D12, D17, D20, D27, D30, D32, D35, D38, D39, D40, D41, D45, D53, D56, D66, D76, D77, D78, D83, D87, D88, D90, D94, D95, D96, D97, D98, D99, D100, D101, D102, D104, D105, D112, D113, D114, D118, D121, D122, D123, D126, D128, D131, D136, D139, D141, D142, D143, D144, D145, D158, D159, D160, D161, D164, D166, D167, D168, D169, D170, D171, D172, D174, D176, D177, D178, D179, D180, D183, D188, D190, D192, D193, D194, D198, D234, D235, D237, D239, D240, D241, D242, D243, D244, D245, D246, D247, D248. Made against it: D42, D127, D189, D199, D201, D202, D203, D204, D205, D206, D207, D209, D211, D212 |
| **Trust** | Simplicity and Security | Rely on trusted parts to do their job, without rebuilding or second-guessing them. Where we must do the job ourselves, we're asking the user to trust our code instead, so we earn that trust and say plainly what remains. | Let it do its job, Leave it alone, Keep it apart, Harden it | D1, D2, D3, D7, D8, D9, D11, D12, D18, D19, D20, D21, D28, D30, D36, D44, D45, D46, D47, D48, D49, D50, D58, D60, D65, D66, D67, D68, D69, D70, D75, D76, D77, D82, D86, D87, D88, D93, D97, D102, D103, D106, D107, D110, D111, D158, D160, D162, D167, D170, D182, D183, D191, D195, D233, D237, D241. Made against it: D92; D184 (an exception to D7, to be revisited after its test) |

**Familiarity applied to the engine** (the Human, 2026-11-10): the engine's own behaviour is what people expect, because the browsers built on it behave that way. So it's where every feature starts. We depart from it only to optimize for the niche, which the engine isn't built for, or where it proves insufficient, and say why. Evidence: D20's list of what is left to WebKit, D45, D66, D76, D87, D95, D96, D99, D100, D101, D102, D159, D174, D189, D197. Made against it, for loaded pages: D97; for our dialogs on Linux: D114 as changed (one rule on both systems, over WebKitGTK's own box).

**Goals, not solutions** (proposed; the Human to rule): a design is judged by the goals it serves, not by how the code reaches them today. When something underneath changes, such as the engine, a different way to reach the same goal counts as reaching it, and nothing built is kept for its own sake. Comes from the Human's rule for the Servo spikes (2026-11-15). Evidence: D92, D93, and the spike plan's rule for judging results.

**The Brave principle** (the Human, 2026-11-20; closed by the Human, 2026-11-23): **we implement the feature, not Brave.** A list rule is skipped only when WebKit can't run it or the browser doesn't need it, never because Brave skips it. Brave is a reference for the feature, not something to copy. Evidence: D110 (our own converter), D125 (as changed), D162 (redirect filters converted, not skipped), the Q6 and Q46 rulings (pop-up and `$domain=` rules converted), and the audit of every converter skip against WebKit (T21 part B).

**The colour rule** (the Human, 2026-11-19 and 2026-11-20; closed by the Human, 2026-11-23): **what we make is grey; what we use keeps its own colour.** The browser adds no colour of its own anywhere in its interface, and removes none from what it uses: a terminal program's output keeps its colours, and WebKit's own text selection and focus rings, and AppKit's own push buttons, are the engine's and the system's. Evidence: D130 (the shield), Q11 (the pane's greys), D165 (the logo), D176 (the outline), D188 (the ☰ menu drawn by us, not GTK's blue), and `tests/no_colour.rs` (every shipped page of ours). Open: AppKit's dialog buttons in the system's colour, accepted for now (2026-11-21), to be revisited near the end.

**The shield's one rule** (the Human, 2026-11-23, R1; closed by the Human, 2026-11-23): **everything tied to the shield follows one rule, for now.** Secure, nothing outlives the page's store: cookies, site data and sign-ins go at the first of its lane closing, quitting and a flip, and no visit is recorded. Trusted, they are kept. Each may later become an option the user sets. Evidence: D167, D168, D170, D182.

**Trust is a customizable master switch** (the Human, 2026-11-25 00:59; its open question closed by the Human, 2026-11-27 23:08): the trust switch owns no behaviour of its own. It switches a set of behaviours, its members, each with a safer form and a looser one: secure gives the safer, trusted the looser. The switch's two modes are **trusted** and **secure** (the Human, 2026-12-19); decisions recorded before then call the secure mode "untrusted", and the code's identifiers and some of the interface's words still do (`HOW.md`, Open work). Each member has a setting that follows the switch or fixes it at one form (one form, not a form for each side). A new behaviour with a safer and a looser form joins the set, following the switch. Evidence: D154, D167, D168, M6's Trust settings, D227 (trust at launch) and D215 (passwords in addresses). Reopen trigger: a behaviour that can't be stated as safer or looser.

**The shield governs what sites leave behind, not what the user chooses to keep** (the Human, 2026-11-27 23:08): a scope on the shield's one rule. Secure, nothing a site stores outlives the page; what the user keeps by their own act, such as a favorite, is kept either way, as a bookmark made in a private window is. Evidence: D204.

**The container decides** (the Human, 2026-11-25 11:31; recorded 2026-11-27 23:08): where one thing works inside another, the one it works inside decides how it looks. Websites follow Mako's Appearance, not the system's. Evidence: D208.

**A debug build may add logging, never behaviour** (the Human, 2026-11-28 09:00–09:07): a debug or test build differs from the release build only in what it records. It opens no port, takes no extra command, and loosens no check. Tests drive the app from outside, as a person would. It applies to both tracks, this repository and `mako-browser`. Evidence: the removal of the Chromium track's test-only remote debugging port (2026-11-28). **Scope** (the Human, 2026-11-28 09:15): it governs every build a person runs, debug or release. The `test-hooks` build (WHAT, "Test hooks") is outside it: it is never shipped or handed to anyone and exists only for the automated suite, which drives it with stand-in servers, exit timers and the pane's drag driver. Rejected: rewriting the suite to drive only from outside (weeks of work for no user-facing gain).

**Solve loudly** (the Human, 2026-12-09 07:52; merged at 21:19 with "Take the safer path, and say so once", 2026-12-01, worded 2026-12-04): when Mako must choose between refusing and guessing, it does neither silently. It says what doesn't fit and offers a one-click fix, or applies a safe fix and says so, with undo. Where it can't honour a saved choice, or changes one on its own, the safe fix is the safer path: it takes it, says so once in the right pane's Notices tab, and offers one click to what you chose. One notice per kind or per column, not per row; an answer applies to the whole column and is remembered. Never a dialog; not at quit, where you are present and asked directly (D226). **Scope:** user input and recoverable problems. Safety refusals stay: a boundary may ask instead of refusing (D260, D262), and is never loosened to avoid a word. Evidence: D227 (trust at launch); D31 (a damaged lanes file set aside and said once); D230; D267 (an older settings file's question); D260 and D262 (links that ask instead of being refused); D266 (a drop the shell can't be given is refused, and the terminal says why); D272 (a filter's value of another kind than its column is asked about, once a column, and the answer kept and said); D274 (a filter over the 16 KiB limit is refused in words); D279 (a JSON guess undone in one step, and a page that says why a file can't be a table); the deferred Appearance notice. The survey of where Mako refuses or guesses today is kept in the Project's research notes (`solve-loudly-survey.md`); its fixes are open work (`HOW.md`). Reopen trigger: notices pile up often enough to be noise.

**A lean core: heavy capabilities are optional parts, fetched the first time you use them** (the Human, 2026-12-01). No optional part is built yet. Evidence: D225 (full Pandoc, and drawing Mermaid diagrams, as optional parts later). Reopen trigger: an optional part is needed by most users.

Optimization isn't a principle. It's the one justified exception to Simplicity, and the root itself guides it: being better at the one thing. Evidence: D5, D11, D13, D31, D32, D37, D43, D44.

### Strategies

| Strategy | Tree | Reached when | Principle | How to use it |
|---|---|---|---|---|
| **Drop it** | Simplicity | Neither this kind of project nor its niche needs it. | Minimalism | Record it as left out, so it isn't asked again. |
| **Defer it** | Simplicity | It's needed, but not for this milestone. | Minimalism | Record it as a gate in `HOW.md`. The decision is reopened when that milestone is planned. |
| **Optimize for the niche** | Simplicity | It serves the niche. | One thing well | Find our own way to be better at it. We can still build on packages inside it. |
| **Meet expectations** | Simplicity | It's not the niche, and no trusted package does all of it. | Familiarity | Build it the way people expect it to work. We can still build on packages inside it. |
| **Let it do its job** | Both | A trusted package does all of it, and makes its crossings safe. | Trust | Use the package and its own settings. Don't wrap it, rebuild it or second-guess it. |
| **Leave it alone** | Security | Trusted doesn't meet untrusted. | Trust | Add no defences. |
| **Keep it apart** | Security | A crossing isn't needed. | Trust | Usually by not connecting them, or by choosing the setting that gives each its own (D46). Build a wall of our own only where neither works. |
| **Harden it** | Security | A crossing is needed, and no trusted package makes it safe. | Trust | Make it strict, small and tested. Record what can't be made safe as a named risk in `HOW.md`. |

## Decisions

"Not recorded" marks a field the source (the original README) does not give. The gaps are listed as open work in `HOW.md`.

Milestones are cited by the numbers HOW gives them since 2026-11-10 (HOW's "Earlier milestone numbers" maps the old ones). Each decision names its **Strategy**: the strategies from the schematic it uses, and for which part. A decision's **Why** may name a principle since retired (Default by trust, Lean on the platform, Isolation and others); its **Strategy** and **Principles** fields use the current ones.

### D1. Rendering engine (widened by D49)
- **Question:** Which browser engine?
- **Options:** The engine the operating system supplies; Chromium, bundled with the browser.
- **Decision:** The engine the operating system supplies: WKWebView (WebKit) on macOS, WebKitGTK on Linux, and WebView2 (Chromium-based) on Windows, which is designed for but not built (D49).
- **Why:** A bundled Chromium is large and has to be updated by us, manually and often. An engine the operating system supplies is patched by the system, so engine security fixes don't wait for our releases. That holds for WebView2 too, although it is Chromium.
- **Strategy:** Let it do its job.
- **Principles:** Trust.
- **Changed by:** D49, for Windows.
- **Reopen trigger:** Not recorded.
- **Reopened for study:** by M5.5 (D187, the Human, 2026-11-23). A probe of Chromium through CEF, as a second engine; D1 stands unless the Human rules otherwise after it.

### D2. Application language
- **Question:** What language is the browser's own code written in?
- **Options:** Not recorded.
- **Decision:** Rust.
- **Why:** Memory safety for the browser's own code.
- **Strategy:** None: our own code is trusted (the trust model).
- **Principles:** Trust.
- **Reopen trigger:** Not recorded.

### D3. Embedding libraries
- **Question:** How are the engine's views embedded, and the window managed?
- **Options:** wry and tao; direct Rust bindings to WKWebView and WebKitGTK, with separate window code per platform.
- **Decision:** wry for web views, tao for windows, menus and keyboard events.
- **Why:** One API over both platforms keeps a single codebase. wry provides most hooks the design needs: navigation, pop-ups, downloads, drag-and-drop, storage and per-view message bridges. Some needs, such as subresource blocking, likely require platform-specific code alongside it.
- **Strategy:** Let it do its job (wry and tao).
- **Principles:** Trust, Simplicity.
- **Reopen trigger:** The M1 checks of A1, A3 or A10 show that wry can't do what's needed without platform code that outweighs what it saves.

### D4. Platforms (replaced by D49)
- **Question:** Which operating systems are supported?
- **Options:** macOS, Linux, Windows.
- **Decision:** macOS as the primary platform, Linux from the same codebase, Windows not planned.
- **Why:** There's no practical WebKit for Windows, and the Windows system web view is Chromium-based.
- **Strategy:** Replaced; see its replacement.
- **Principles:** Replaced; see its replacement.
- **Reopen trigger:** Not recorded.

### D5. No tabs
- **Question:** How does the user hold several pages?
- **Options:** Tabs; a queue of unloaded links plus a two-slot split view; a two-slot split view alone.
- **Decision:** No tabs. The page navigator (D25) replaces them, with up to two entries on screen. The queue is a future feature (D18).
- **Why:** The navigator holds the places you return to and chooses what is on screen, which is the job tabs do. (An earlier reason, that only on-screen pages run, no longer holds: hidden entries keep running, D30.)
- **Strategy:** Optimize for the niche.
- **Principles:** One thing well, Simplicity.
- **Reopen trigger:** Not recorded.

### D6. No extensions
- **Question:** Does the browser support extensions?
- **Options:** Extensions; none.
- **Decision:** None.
- **Why:** Extensions are a major source of risk in mainstream browsers.
- **Strategy:** Drop it.
- **Principles:** Minimalism.
- **Reopen trigger:** Not recorded.

### D7. Views separated by trust (drops narrowed by D45)
- **Question:** How is web content kept away from trusted code?
- **Options:** Not recorded.
- **Decision:** Separate web views per trust level. Content views have no bridge to Rust. Trusted views load only bundled files, refuse navigation away from them and ignore dropped links and files. Rust validates every message from a trusted view.
- **Why:** No website has any path to the Rust side, the toolbar or the shell.
- **Strategy:** Keep it apart.
- **Principles:** Trust.
- **Reopen trigger:** Not recorded.
- **Changed by:** D127 (our anchoring script in untrusted pages, isolated, with no bridge); D184 (two narrow script-message handlers, in isolated worlds only, for our own scripts).

### D8. Address bar source
- **Question:** Where does the address field get its URL?
- **Options:** Not recorded.
- **Decision:** From the engine, displayed in the trusted chrome view, with the domain emphasized.
- **Why:** A page can't fake the address bar.
- **Strategy:** Keep it apart.
- **Principles:** Trust. Exception: D20 (full screen).
- **Exception:** A page in full screen (D20, D66), until it leaves full screen (Esc; on Linux also `f` or `F`; or the page's own exit).
- **Reopen trigger:** Not recorded.

### D9. Plain HTTP only to the local machine and network
- **Question:** Are plain `http://` pages allowed?
- **Options:** (A) HTTPS-only, except local addresses. (B) WebKit's HTTPS-by-default setting: try HTTPS first and fall back to HTTP. (C) Plain HTTP allowed, with no upgrade.
- **Decision:** A, widened. Plain HTTP is allowed to the local machine and the local network (the addresses D20 counts as local). Every public site needs HTTPS.
- **Why:** B rests on a WebKit feature marked experimental, which the trust model counts as untrusted. C is weaker than other browsers, which upgrade. The widening lets routers, printers and other devices, which usually serve plain HTTP, be opened; they can be reached only from inside the network, and D20 stops public pages reaching them.
- **Strategy:** Keep it apart.
- **Principles:** Trust.
- **Reopen trigger:** WebKit marks HTTPS-by-default stable (then B, Let it do its job).

### D10. Site data persists (replaced by D46)
- **Question:** Where are cookies and site data kept?
- **Options:** (A) In memory only, wiped when the browser closes. (B) Persisted between sessions.
- **Decision:** B. All content views share one store (D26); where it lives is D28. In-memory-only browsing is a future feature (D18).
- **Why:** Browser apps keep you signed in and keep state between sessions; wiping everything on close works against running them well. Made against Minimal attack surface: persisted site data is exposed on disk.
- **Strategy:** Replaced; see its replacement.
- **Principles:** Replaced; see its replacement.
- **Reopen trigger:** Not recorded.

### D11. Built-in terminal
- **Question:** Does the browser include a terminal, and how is pasting into it made safe?
- **Options:** No terminal; a real shell in a slot. For pastes: a preview before multi-line or suspicious pastes reach the shell; the shell's own bracketed paste, plus refusing pastes with hidden characters.
- **Decision:** The user's default shell, in its own trusted view, separated from content. A paste containing hidden, look-alike or control characters (zero-width characters, text-direction overrides, no-break and other look-alike spaces, any control character other than tab) is refused with a short message. Pastes with line breaks: D36.
- **Why:** Local browser apps are usually started from a shell, and documentation is easier to follow side by side. The view's isolation keeps websites away from the shell. No good-faith reason was found for hidden characters in a shell command.
- **Strategy:** Optimize for the niche. Pastes: Harden it (D36).
- **Principles:** One thing well, Trust.
- **Reopen trigger:** Not recorded.

### D12. Pop-up prompts
- **Question:** What happens when a page tries to open a new window?
- **Options:** Not recorded.
- **Decision:** It is blocked, and a banner under the navigation bar asks whether to allow it.
- **Why:** Not recorded.
- **Strategy:** Meet expectations (the banner, M5). WebKit refuses pop-ups without a click: Let it do its job.
- **Principles:** Familiarity, Trust.
- **Changed by:** D109 (no banner).

### D13. Minimal navigation bar and menu pane
- **Question:** What controls are always on screen, and where does everything else live?
- **Options:** (A) A pane toggle for the pane's lists, plus a separate menu button for other features. (B) One menu button that opens a pane holding everything that isn't navigation.
- **Decision:** B. The navigation bar holds the menu button, back, forward, reload/stop, and the address field. (A collapse button was dropped with D16.) The menu pane holds the page navigator (D37).
- **Why:** One control and one place for everything that isn't navigation, instead of two of each. It also avoids drawing a dropdown menu over a content view, which A needs: either a native menu or another trusted view stacked on top. The cost is that actions take two clicks and opening the pane shifts the page sideways; keyboard shortcuts avoid both.
- **Strategy:** Optimize for the niche.
- **Principles:** One thing well, Simplicity.
- **Reopen trigger:** Not recorded.
- **Changed by:** D171 (the bar's order), D180 (the lanes-pane button is "Rows", a sidebar icon, and opens the Sidebar; Linux's ☰ is a menu; macOS has a menu bar, which settles this entry's "[Human to rule]" on the macOS menu bar). The pane is called the Sidebar.

### D14. Collapsed pane fully hidden
- **Question:** What does the menu pane leave on screen when collapsed?
- **Options:** Not recorded.
- **Decision:** Nothing: no edge or strip.
- **Why:** Not recorded.
- **Strategy:** Optimize for the niche.
- **Principles:** Not recorded.
- **Reopen trigger:** Not recorded.

### D15. No sync or accounts in v1
- **Question:** Does v1 sync data or have accounts?
- **Options:** Not recorded.
- **Decision:** No.
- **Why:** Not recorded beyond the principles.
- **Strategy:** Defer it.
- **Principles:** Minimalism.
- **Reopen trigger:** Not recorded.

### D16. No collapsible navigation bar
- **Question:** How does a browser app get the whole window?
- **Options:** (A) A collapsible navigation bar that hides and slides back on hover or a shortcut (the old milestone M8). (B) No collapsible bar: the bar stays minimal, and a page that wants the whole screen uses full screen (D20).
- **Decision:** B. The collapsible bar is dropped, and the old M8 with it.
- **Why:** Pages already have full screen, so the bar needn't hide. Over A, there's less code, no slide-in animation to square with D57, and no hidden bar for a page to imitate outside full screen.
- **Strategy:** Drop it.
- **Principles:** Minimalism.
- **Reopen trigger:** None.

### D17. App essentials in v1
- **Question:** Which capabilities do browser apps need from the browser in v1?
- **Options:** File upload, file download, clipboard, drag and drop; each included or left out.
- **Decision:** All four are included.
- **Why:** Browser apps can't be run well without them.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Reopen trigger:** Not recorded.

### D18. Left out of v1
- **Question:** Which planned or possible features conflict with running browser apps well, or aren't necessary for it?
- **Options:** Keep or defer each of: the queue, in-memory-only site data, permission prompts (camera, microphone, notifications).
- **Decision:** All three are future features. In v1, pages' requests for camera, microphone and notifications are refused.
- **Why:** The queue serves reading later rather than running apps. In-memory-only data conflicts with apps keeping state (D10). Many apps will want these permissions, but handling them is too much for v1, whose job is a working browser; refusing those requests removes surface.
- **Strategy:** Defer it. Pages' camera, microphone and notification requests: Keep it apart.
- **Principles:** Minimalism, Trust.
- **Changed by:** D46 (in-memory site data is now the design, per page); D83 (the queue in M8, permission prompts in M6).
- **Known risk:** On macOS, camera and microphone requests are likely granted, not refused (B21).
- **Reopen trigger:** v1 is complete.
- **Changed by:** D218 (no queue; lanes added without visiting).

### D19. Cryptography deferred
- **Question:** Does v1 include cryptography of its own, such as encrypting stored data?
- **Options:** Design cryptography for v1; defer it.
- **Decision:** Deferred. A cryptography principle, to be written, gates the secrets manager. In v1 the browser does not encrypt what it stores; stored data relies on the operating system's disk encryption (FileVault, LUKS) where the user has it.
- **Why:** Not needed to run browser apps in v1, and the Human wants to set exactly how cryptography works before any is built.
- **Strategy:** Defer it. Stored data: Let it do its job (the operating system's disk encryption).
- **Principles:** Minimalism, Trust.
- **Reopen trigger:** Work begins on the secrets manager.

### D20. Request policy for content views
- **Question:** What do content views refuse beyond loading the page the user asked for, given what WebKit already refuses?
- **Options:** (A) Keep our full policy. (B) Cut what WebKit already refuses, and keep the rest. (C) Cut everything, including the local-network guard and the typed-`javascript:` block.
- **Decision:** B.
  - **Left to WebKit:** pages can't open `file:` or `data:` URLs, launch other apps, open pop-ups without a click, or load plain-HTTP parts on HTTPS pages.
  - **The local network:** a public page's own requests (images, scripts, fetches, frames, WebSockets) to the local machine or local network are refused. Going to a local page is allowed: a link, a redirect or a sign-in callback opens it as its own untrusted page. Local apps may reach the local network and public servers. The local addresses are `localhost`, loopback, the unspecified address, the private, link-local and carrier-grade NAT ranges (and IPv6 unique and link local, and IPv4-mapped forms of all of these), single-label names and the local suffixes (`.localhost`, `.local`, `.internal`, `.lan`, `.home.arpa`).
  - **Kept:** a typed `javascript:` URL is refused: a typed address never runs as code. A saved address is judged by the engine's hook only, so a `javascript:` URL hand-written into `navigator.toml` runs in its new, empty page; the browser never saves one, and the file is the user's own (the Human, 2026-11-10). URLs carrying credentials (`user:pass@host`) are refused: WebKit opens them, and they disguise where a link goes.
  - **Full screen:** the page that is shown and focused may go full screen, each engine's way (D66, D77). Any other page's request is refused by the browser when the page asks (D77).
  - **Typed `file:` URLs open,** as WebKit opens them. Its default settings keep a file page from reading other files, and a file page counts as public to the local-network guard.
  - **Typed `data:` and `mailto:` URLs open,** as other browsers allow typed (the Human, 2026-11-10).
- **Why:** Over A, about 450 lines mostly repeated what WebKit refuses by itself, blanked PDFs (B11), and claimed more than they did (B19). Over C, it keeps the protections WebKit doesn't give: the local-network guard, whose WebKit setting is experimental, the typed-`javascript:` block, which other browsers keep too, and the credentials refusal, which costs a few lines and real sites rarely hit. Full screen is allowed because browser apps use it, and with the collapsible bar dropped (D16) it's how a page gets the whole window. In full screen nothing on screen is ours, so a page can draw a fake address bar; how that is met is D66's.
- **Strategy:** WebKit's refusals: Let it do its job. Public pages reaching local addresses, typed `javascript:` and credentials in URLs: Keep it apart. Full screen: see D66. Typed `file:` and links to local pages: Meet expectations.
- **Principles:** Trust, Familiarity, Minimalism.
- **Known risk:** A public name that points at a local address isn't caught (B4).
- **Known risk:** In full screen a page can draw a fake address bar (B20, D66).
- **Known risk:** A public frame inside a local app is judged as that app, so it can reach the local network (B1, G17; accepted for now by the Human, 2026-11-10).
- **Reopen trigger:** WebKit marks its local-network setting stable (then Let it do its job).
- **Changed by:** D215 (a password typed before a host is a member of the trust switch: refused at its safer form, opened as a sign-in at its looser one); D262 (a web page's `file:` link is still refused by WebKit, but the user's own click on one asks, and Open opens it).

### D21. Page clipboard reads
- **Question:** May a page read the clipboard without the user pasting?
- **Options:** Never; on a user gesture; after asking.
- **Decision:** Never. Pages receive clipboard contents only when the user pastes.
- **Why:** What is on the clipboard is the user's. A page receives it only when the user pastes.
- **Strategy:** Keep it apart.
- **Principles:** Trust.
- **Reopen trigger:** v1 is complete.

### D22. No settings in v1
- **Question:** What does v1 let the user configure?
- **Options:** A settings section in the menu pane; none.
- **Decision:** None. Any setting must be approved case by case against the principles.
- **Why:** The menu pane holds only what is absolutely needed. An opinionated design means few settings.
- **Strategy:** Defer it.
- **Principles:** Minimalism.
- **Reopen trigger:** v1 is complete, or a setting is proposed (approved case by case, as before).
- **Changed by:** D180 (a few settings, each approved in its table: the Home address, the Downloads folder, the Default zoom, Option as Meta).

### D23. Launch view (replaced by D54)
- **Question:** What does the browser show when it opens with no page requested?
- **Options:** A blank page; a start page; the last active entries restored; the terminal.
- **Decision:** The terminal. Earlier pages are reactivated from History or the page navigator.
- **Why:** Local apps start from a shell, so it is often the first thing needed. It avoids designing a start page, and persistent history (D24) makes reactivating earlier pages easy without automatic restore.
- **Strategy:** Replaced; see its replacement.
- **Principles:** Replaced; see its replacement.
- **Reopen trigger:** Not recorded.

### D24. History persists (replaced by D50)
- **Question:** Does history persist between sessions?
- **Options:** Kept for the session only; persisted.
- **Decision:** Persisted. The browser stores it itself, in the format and place set by D28, not encrypted by the browser (D19).
- **Why:** With the terminal as the launch view (D23), history is how earlier pages are reactivated. Made against Minimal attack surface: history is exposed on disk.
- **Strategy:** Replaced; see its replacement.
- **Principles:** Replaced; see its replacement.
- **Reopen trigger:** Not recorded.

### D25. Page navigator and split view (replaced by D37)
- **Question:** How are pages chosen for the slots, and how is split view turned on?
- **Options:** A split-view control in the menu pane; activating entries in a page navigator.
- **Decision:** The menu pane holds a page navigator, a cross between a file navigator and a tab system: entries in folders, the terminal among them. Clicking an entry shows it; the split shows the last two clicked, and there is no separate split control. How entries are shown and made is D29; what happens to hidden entries is D30; managing folders is gate G15.
- **Why:** One place to choose what is on screen, and one less control. A list of places you return to suits browser apps, which are few and long-lived.
- **Strategy:** Replaced; see its replacement.
- **Principles:** Replaced; see its replacement.
- **Reopen trigger:** Not recorded.

### D26. One shared site-data store (replaced by D46)
- **Question:** Does each page entry get its own site data, including its own logins, or do all content views share one store?
- **Options:** (A) A store per entry. (B) One shared store. (C) A store per navigator folder.
- **Decision:** B.
- **Why:** It is WebKit's default: you sign in once, as in other browsers, pop-ups share their opener's logins automatically, and there is no macOS 14 minimum. Over A, it avoids signing in per entry, per-entry memory and store cleanup. Over C, it avoids tying storage to folders. It gives up two accounts on the same site at once, and closing an entry being a full refresh of its session (D27).
- **Strategy:** Replaced; see its replacement.
- **Principles:** Replaced; see its replacement.
- **Reopen trigger:** Not recorded.

### D27. Closing an entry does not refresh its session
- **Question:** With one shared store (D26), should closing an entry end its site's session the way closing a browser would?
- **Options:** (1) No: closing an entry is like closing a tab, and quitting is the full refresh. (2) Clear a site's session cookies and cache when its last entry closes. (3) A "fresh start" action on an entry.
- **Decision:** 1. Closing an entry ends that page's own state (its scripts, per-page storage and open connections); session cookies, the cache and background workers stay until the browser quits.
- **Why:** Simple, nothing to build, and familiar. Over 2, it avoids by-site clearing that cookies from other sites and background workers would make incomplete. Over 3, it adds no control to the pane. The cost: a site that gets stuck still needs the browser quit.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity, Simplicity.
- **Reopen trigger:** Not recorded.

### D28. Where data is stored, and in what format (site data changed by D46; history removed by D50)
- **Question:** Where does site data live, what storage do the trusted views get, and how does the browser store its own files (the navigator and history)?
- **Options:** Site data: (A) the platform defaults; (B) one folder we choose (impossible on macOS for WebKit's store). Trusted views: (A) a store never written to disk; (B) sharing the websites' store. Own files: JSON files; SQLite; an append-only log; a pure-Rust embedded database; real folders on disk with a file per entry; TOML files.
- **Decision:**
  - Site data: the platform defaults. WebKit's default store on macOS, in a location WebKit chooses; the user's data folder on Linux (`~/.local/share/<app>`).
  - Trusted views: a store never written to disk, provided A3 confirms this is possible on both platforms.
  - Own files: TOML, in the standard application folder (Application Support on macOS, `~/.local/share/<app>` on Linux). `navigator.toml` holds the folders and entries in the user's order; `history.toml` has a `[[visit]]` block appended per visit and is trimmed occasionally. Nothing is encrypted by the browser (D19).
- **Why:** Site data: nothing to build, and standard places that backups and cleanup tools know. Trusted views: they load only bundled files and have nothing to keep, and sharing a store with websites works against Isolation. Own files: TOML is readable and hand-editable, pure Rust, and keeps the user's order; appending visits means history is never rewritten. Over SQLite, it avoids a C library; over JSON, it is easier to read and edit; over real folders on disk, it avoids alphabetical order, filename limits, watching for outside changes and tying storage to the navigator's design.
- **Strategy:** Own files: Let it do its job (TOML in the standard folder). Trusted views' storage: Keep it apart.
- **Principles:** Trust, Simplicity.
- **Reopen trigger:** The M1 check of A3 fails (trusted views). History becomes noticeably slow to load (own files).

### D29. Showing and making entries (replaced by D37, D38 and D43)
- **Question:** Which entries are on screen, where does a typed URL go, and how is a new entry made?
- **Options:** Explicit activation controls; whichever entries were clicked last.
- **Decision:** What's shown is the entry clicked last; with the split, the last two clicked, so clicking a third replaces the older one. Typing a URL navigates the entry clicked last. A "New" item in the menu pane, or ⌘T, makes an empty entry at the top level of the navigator, shows it and puts the cursor in the address field.
- **Why:** One rule, no extra controls, and it works the way tabs do.
- **Strategy:** Replaced; see its replacement.
- **Principles:** Replaced; see its replacement.
- **Reopen trigger:** Not recorded.
- **Changed by:** D199 (sections replace folders).

### D30. Hidden entries keep running (closing changed by D41)
- **Question:** What happens to an entry when another is clicked in its place?
- **Options:** It unloads; it keeps running out of sight.
- **Decision:** It keeps running. Closing an entry stops it and keeps it in the navigator; deleting removes it from the navigator. Entries not opened since launch are not loaded until clicked.
- **Why:** Background tabs keep running, so chats and long jobs carry on. WebKit does this by default. A hidden page reaches nothing it couldn't reach while showing, so it raises no security question; its tracking is the site's own, and happens the same when showing. Memory use is a resource cost, not a security risk. (It was recorded as an open problem against Minimal attack surface; closed under the new principles.)
- **Strategy:** Let it do its job (WebKit). No crossing: Leave it alone.
- **Principles:** Familiarity, Trust.
- **Reopen trigger:** Memory use becomes a problem in use.

### D31. The navigator file's format (version 1; version 2 is D44)
- **Question:** What shape does `navigator.toml` take, and what happens if it can't be read?
- **Options:** For a damaged file: refuse to start; try to repair it; set it aside and start empty.
- **Decision:** A `version` number, then one `[[entry]]` block per entry with an id, title, URL, kind (`page` or `terminal`) and folder, in the user's order. A file that can't be read is renamed and kept beside the new one, the browser starts with an empty navigator, and it says so once.
- **Why:** The fewest fields that describe an entry; the version lets a later format be recognised and converted. Setting a damaged file aside loses nothing and the browser always starts, unlike refusing to start; repairing would guess at what the user meant.
- **Strategy:** Optimize for the niche.
- **Principles:** One thing well, Simplicity.
- **Changed by:** D79 (the id limit).
- **Reopen trigger:** Not recorded.
- **Changed by:** D199, D200 (a `folder` is read as a section; version 5).

### D32. Several terminals ("New" changed by D43)
- **Question:** Can the navigator hold more than one terminal entry?
- **Options:** Exactly one terminal; several, each with its own shell.
- **Decision:** Several. "New" offers a page or a terminal. If no terminal entry exists at launch, one is made, since the terminal is the launch view (D23).
- **Why:** Running local apps usually wants more than one shell, such as a server in one and commands in another, and terminal apps' own tabs make this familiar.
- **Strategy:** Optimize for the niche.
- **Principles:** One thing well, Familiarity.
- **Reopen trigger:** Not recorded.

### D33. Typing a URL while a terminal is current (replaced by D42)
- **Question:** D29 sends a typed URL to the entry clicked last, but a terminal can't navigate. What happens when that entry is a terminal?
- **Options:** Refuse; replace the terminal; make a new page entry.
- **Decision:** A new page entry is made and shown, as typing in a new tab would.
- **Why:** Nothing is lost and the result is what a user expects.
- **Strategy:** Replaced; see its replacement.
- **Principles:** Replaced; see its replacement.
- **Reopen trigger:** Not recorded.

### D34. Where the code and the documents live (rewritten)
- **Question:** Where are the code and the project's documents kept?
- **Options:** A repository on a hosting service; the Human's computer; the Claude Project.
- **Decision** (the Human, 2026-11-21): the GitHub repository `github.com/andy-emerson/browser` is the source of both the code and the documents (README.md at its root; WHAT, WHY, HOW, the plans, reviews and research under `docs/`). The Claude Project holds copies, kept in step, so each chat can read them; AGENTS.md stays the Project's own instructions. The Human is the author of every commit; Claude is its committer (`Claude <noreply@anthropic.com>`) and a co-author (a `Co-Authored-By` line) (the Human, 2026-11-22, option A: the author of record stays the Human, as AGENTS.md says; the commits pushed before then are left as they are). The history from before the repository was rewritten to say so, its old commit names mapped to the new in `docs/archive/commit-map.txt`.
- **Why:** The reopen trigger was met: a repository was created. A repository keeps history across sessions, which the Project can't, and gives the Mac a branch to fetch instead of a zip. The Human is the author of record of anything that leaves the conversation (AGENTS.md).
- **Strategy:** None: a constraint set by the Human.
- **Principles:** None.
- **Changes:** D34 as first recorded (the code in the Project under `code/`).
- **Reopen trigger:** Not recorded.

### D35. Address field display
- **Question:** Which part of the address is emphasized in the address field?
- **Options:** The full host (`mail.example.com`), as Safari does; the registrable domain (`example.com`), as Chrome does.
- **Decision:** The registrable domain is emphasized and the rest of the URL de-emphasized, as Chrome does. When the user activates the field, it shows the whole URL as plain, editable text.
- **Why:** Emphasizing the registrable domain shows who controls the page, which is what a lookalike host tries to hide. Showing the whole URL on activation lets the user read and edit all of it. The cost is a dependency: the public suffix list, which defines registrable domains, must be bundled and updated with browser releases.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Reopen trigger:** Not recorded.

### D36. Pastes into the terminal (rewritten; was "Pastes with line breaks are refused")
- **Question:** Should a paste into the terminal ever run anything, and should a paste be changed instead of refused?
- **Options:** As first recorded: (A) refuse a paste with a line break or with hidden, look-alike or control characters; (B) drop invisible characters and turn look-alike spaces into normal ones; (C) show them as markers; (D) join the lines. Separately: bracketed paste.
- **Decision** (the Human, 2026-11-20, reopened under Q16): a paste with line breaks is allowed. Where the shell has turned bracketed paste on, the paste is sent bracketed, so it waits at the prompt. Where it hasn't, the paste is sent as it is, and its lines run. Hidden, look-alike and control characters: B. They are removed, and look-alike spaces are made normal spaces; the paste isn't refused. Built in M5 (T23, moved from M7). A paste over 1 MiB is still refused, with a notice (VP-P8).
- **Why:** Refusing every multi-line paste got in the way of ordinary use, and bracketed paste, which every current shell offers, makes a multi-line paste safe where it is on. Where the shell has it off, the user has chosen that. B keeps the protection against characters the user can't see without refusing the paste. Bracketed paste also fixes zsh's slow paste of long lines (B37).
- **Strategy:** Harden it (characters); Meet expectations (bracketed paste, the shell's own).
- **Principles:** Familiarity, Security.
- **Changes:** D36 as first recorded (A); D83 (better pastes placed in M7).
- **Reopen trigger:** The race just after a shell turns bracketed paste off, in which the markers can reach a program, is ruled (open in HOW).

### D37. Lanes in the navigator
- **Question:** How does the navigator choose what's on screen, now that two pages can share it?
- **Options:** Not recorded in detail. The choice was between the last two entries clicked (D25, D29) and explicit lanes of one or two pages.
- **Decision:** The navigator is a list of lanes, each holding one or two pages (web pages or terminals), in the user's order. At most one lane is selected and shown. With none selected, the empty view shows (D54). Left in the lane is left on screen.
- **Why:** What's on screen is something the user arranged, not a side effect of click order, and a lane says exactly which two pages go together.
- **Strategy:** Optimize for the niche.
- **Principles:** One thing well.
- **Replaces:** D25, and D29's "the last two clicked".
- **Reopen trigger:** [Human to rule: M3's review phase has passed; confirm it kept this decision, and set the new trigger. Draft: planning G23 (two chrome modes) or folders (M8), which change what a lane shows.]
- **Changed by:** D177 (up to three pages per lane).

### D38. The focused view
- **Question:** In a split, which page do the keys, the address bar and back, forward and reload act on?
- **Options:** Not recorded.
- **Decision:** Whichever half was clicked last. The address bar shows its page, and a typed URL, back, forward and reload act on it. In the code it's one left/right flag, and a single page counts as both sides. It isn't saved.
- **Why:** One rule, and the one desktop split views use.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Replaces:** D29's focus rule.
- **Reopen trigger:** Planning keyboard shortcuts (M5). Until then there's no keyboard route from a page to the address field: the user clicks it (accepted at M3's review).

### D39. The divider
- **Question:** How is a split's width shared?
- **Options:** Fixed 50/50; draggable.
- **Decision:** It starts at 50/50 and can be dragged. It isn't saved, and resets when another lane is selected or the browser restarts.
- **Why:** Dragging lets a narrow terminal sit beside a wide page. Not saving it keeps `navigator.toml` to what the user arranged on purpose.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Reopen trigger:** [Human to rule: M3's review phase has passed; confirm it kept this decision, and set the new trigger. Draft: the divider proves wrong in use, or G23 changes the split.]
- **Changed by:** D177 (a divider between each pair of neighbours; one of three moves only its two neighbours).
- **Changed by:** D201: a lane keeps its split until a restart, not over it, and it is evened when its pages change.

### D40. Rearranging lanes and pages
- **Question:** How does the user reorder lanes, pair pages and unpair them?
- **Options:** Not recorded.
- **Decision:** A lane's grip reorders lanes. A page's pill dropped into a single-page lane pairs on the side it lands. A pair's unpair button makes two lanes, left first.
- **Why:** Dragging is how people expect to arrange such a list, and each gesture does one thing.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Reopen trigger:** Met (the Human's macOS check). **Replaced by** D178 and D179, and the mechanism by D185: there is no unpair button.

### D41. Closing a page
- **Question:** What does closing do, now that a lane can hold two pages?
- **Options:** Close stops a page and keeps it listed, with delete removing it (D30); one close that removes the page.
- **Decision:** A pill's close button removes that page, and an empty lane disappears. There is no "stopped but listed" state. Hidden pages keep running.
- **Why:** One action instead of two, and the same as closing a tab.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Replaces:** D30's closing and deleting.
- **Reopen trigger:** [Human to rule: M3's review phase has passed; confirm it kept this decision, and set the new trigger. Draft: users miss a stopped-but-listed page in use.]

### D42. A typed URL always navigates the focused page
- **Question:** Where does a typed URL go when the focused page is a terminal?
- **Options:** A new page (D33); the focused page, whatever it is.
- **Decision:** It always navigates the focused page. Over a terminal, the shell ends.
- **Why:** It's the simplest to build: one target, no special case. It is known to be wrong for the user, and accepted for now.
- **Strategy:** Defer it.
- **Principles:** Minimalism. Against Familiarity.
- **Replaces:** D33.
- **Reopen trigger:** [Human to rule: M3's review phase has passed; confirm it kept this decision, and set the new trigger. Draft: planning M5 (shortcuts, G23).]

### D43. New
- **Question:** What does New make, and where?
- **Options:** A page or a terminal (D32); a terminal only.
- **Decision:** New makes a terminal in a new lane at the end, and selects it. It is how a terminal is reached from the empty view (D54). A page starts by typing an address.
- **Why:** One action, and the address field already starts a page.
- **Strategy:** Optimize for the niche.
- **Principles:** One thing well, Minimalism.
- **Replaces:** D29 and D32's "New" choices.
- **Reopen trigger:** The Human's macOS check: where new lanes go (New at the top, a page opened from another page directly below its lane) is reopened then.
- **Changed by:** D217 (new lanes go at the top).

### D44. The navigator file, version 2
- **Question:** How does `navigator.toml` record lanes?
- **Options:** Not recorded.
- **Decision:** Version 2 has `[[row]]` blocks. Each holds an id, a folder, a `left` page and an optional `right` page (id, title, URL, kind). It holds no selection, focus or divider. Version-1 files are read as one lane per entry.
- **Why:** The fewest fields that describe lanes. Selection, focus and the divider are state, not arrangement.
- **Strategy:** Optimize for the niche. Only the trusted side writes: Keep it apart.
- **Principles:** One thing well, Trust.
- **Changes:** D31.
- **Changed by:** D79 (the id limit).
- **Reopen trigger:** [Human to rule: M3's review phase has passed; confirm it kept this decision, and set the new trigger. Draft: planning folders (M8) or the queue, which change what a lane holds.]

### D45. Drags inside the pane
- **Question:** Can the pane accept drags, given that trusted views ignore drops (D7)?
- **Options:** No drags; drags that start inside the pane only.
- **Decision:** The pane accepts drags that start inside it. Drops from outside are still ignored.
- **Why:** Reordering and pairing need dragging, and a drag that starts inside the pane carries nothing from outside.
- **Strategy:** Outside drops: Keep it apart. Drags inside the pane: Meet expectations.
- **Principles:** Trust, Familiarity.
- **Changes:** D7, narrowed.
- **Reopen trigger:** Planning M7: drops onto the terminal, checked like pastes.
- **Changed by:** D185. The pane's drags are its own pointer events, not the system's drag and drop, so the pane takes no drop of any kind. The rule "drops from outside are ignored" holds without a check. D221 (its reopen trigger: a terminal takes drops from outside, checked like pastes).

### D46. A site-data store per page, in memory
- **Question:** Where do pages keep cookies and site data?
- **Options:** (A) One shared persistent store (D26). (B) Every page its own store, in memory only.
- **Decision:** B. Every page has its own site-data store, in memory only. Pages share nothing, and nothing a page stores reaches the disk.
- **Why:** It is the strongest isolation, and it leaves nothing on disk to secure. The cost is that logins don't survive a restart or a closed page (D51) until the secrets manager (M6).
- **Strategy:** Keep it apart.
- **Principles:** Trust.
- **Replaces:** D10 and D26. D28 shrinks to the browser's own files.
- **Reopen trigger:** Planning M6 (passwords). The trigger's first half is settled by D167.
- **Changed by:** D167 (trusted pages share WebKit's saved store; untrusted pages keep this decision), D182 (an untrusted page's sign-ins go with its store).

### D47. Markdown display (future feature)
- **Question:** When the browser opens Markdown files, how are they shown?
- **Options:** (A) Parse the Markdown in Rust into HTML, with LaTeX converted to MathML, and show it in a view that runs no scripts. (B) Parse it in Rust and draw it with a native Rust renderer, with no web view.
- **Decision:** A. The user never sees or handles HTML. LaTeX is shown as MathML, which WebKit draws as real mathematics, with no JavaScript (KaTeX is not used).
- **Why:** A needs a parser crate and a LaTeX-to-MathML crate, and fits the existing view model as another kind of page. B needs a second interface toolkit inside the window, native math typesetting that barely exists in Rust, and a second rendering engine to secure.
- **Strategy:** Defer it. LaTeX as MathML: Let it do its job (the engine).
- **Principles:** Minimalism, Trust.
- **Changed by:** D83 (Markdown files placed in M9).
- **Reopen trigger:** The feature is taken up. What a local file page may reach is checked then (D20 opens typed `file:` URLs).

### D48. Secrets manager design
- **Question:** How does the browser keep and supply the secrets that isolated pages need, starting with passwords?
- **Options:** Where secrets are held: the operating system's keychain; a browser-encrypted store with its own master password; both. What is shared: passwords filled into each page's login form; sessions held by the browser and handed to pages.
- **Decision:** Passwords are held in the operating system's keychain, with no browser master password. A page's offer of a password to save is checked as data, never instructions. A password is filled only into a page whose engine-reported address matches where it was saved. Sharing sessions is not part of this first step.
- **Why:** The keychain already encrypts and unlocks with the user's login, so a master password would add a login without adding protection the keychain doesn't give. Filling by engine-reported address keeps lookalike sites from receiving passwords. Accepted limitation: on Linux, an unlocked keyring can usually be read by any program the user runs; on macOS, keychain items can be limited to the app.
- **Strategy:** Holding passwords: Let it do its job (the keychain). Saving and filling: Harden it.
- **Principles:** Trust.
- **Reopen trigger:** Planning M6.
- **Reopened** at M6's planning and moved to the Chromium track (D213).

### D49. Platforms
- **Question:** Which operating systems does the browser support?
- **Options:** macOS and Linux only; also build and test Windows; macOS and Linux built and tested, with Windows designed for but not built.
- **Decision:** Linux is built and tested by the Agent, macOS is built and tested by the Human, and Windows is designed for but not built or tested. Engine- and operating-system-specific code lives only behind the platform boundary (`src/wrapper/`), so a Windows module using WebView2 could be added without changing shared code. Code that differs by platform, meaning any `cfg` on the target's operating system or family (`target_os`, `unix`, `windows`), sits only there; one file there, `unix.md`, is compiled into the library as part of the viewer (D71). [Human to rule: whether tests may use one platform's facilities under such a `cfg` outside the wrapper, as `viewer.tests.md`'s master-handle tests do under `cfg(target_os = "linux")` (this draft allows it), or must move to the wrapper too.] No Windows compile check is run (no Windows target is installed), and the library doesn't compile for Windows today: the terminal's master side has only a Unix version (B32).
- **Why:** Neither the Agent nor the Human can run Windows. WebView2 is shipped and updated by Windows, so D1's reasons against bundling Chromium don't apply to it, and wry already supports it. Designing for it costs structure, not code. "Windows-ready" rests on a reviewer's judgement of the structure, never a compile or a run.
- **Strategy:** Windows: Defer it.
- **Principles:** Minimalism, Trust.
- **Replaces:** D4.
- **Known gap:** The library doesn't compile for Windows (B32).
- **Reopen trigger:** Someone can build and test on Windows.

### D50. History
- **Question:** Does the browser keep a history of its own, beyond WebKit's back and forward?
- **Options:** (A) A saved list of visited pages (`history.toml`), as D24 planned. (B) A branching history: a tree of visits stored as flat records that name their parent, so back and forward can offer branches. (C) Only WebKit's back and forward within each view.
- **Decision:** C. Back, forward and reload use WebKit's own per-view history. The browser saves no history, and the old M6 is removed. A more capable history, branching history included, is a future feature.
- **Why:** The navigator now restores your lanes at launch, which was the job D24 gave history. WebKit's back and forward already work, with nothing to build. B was the strongest option and would use TOML with parent links rather than a new format, but it isn't needed for the vertical slice.
- **Strategy:** Let it do its job (WebKit's history).
- **Principles:** Trust, Minimalism.
- **Replaces:** D24.
- **Reopen trigger:** A history feature is proposed that clearly benefits this browser's users.
- **Reopened:** by the Human, 2026-11-15, with the pane-as-tabs idea (G26).
- **Changed by:** D168 (the browser records trusted visits in `history.toml`; Show History and a branching history are still future features).
- **Changed by:** D207: Show History is built, as the Sidebar's History tab. A branching history stays open.

### D51. Logins until M6
- **Question:** Until M6 is built, how does a user log in to pages that are isolated with in-memory stores (D46)?
- **Options:** Build M6's password handling now; rely on the operating system and WebKit, with the user's own password manager.
- **Decision:** The browser saves and fills no passwords. Users use their own password manager and paste into login forms. Each page logs in for itself, and logins don't survive a restart or a closed page. M6 holds the password work, with D48 as its design.
- **Why:** Neither WebKit nor the operating system saves or fills passwords for an embedding app, so relying on them means no password handling in the browser. That's the simplest and most secure state, with no secrets held by the browser. The cost is logging in again after every restart.
- **Strategy:** Defer it.
- **Principles:** Minimalism.
- **Reopen trigger:** Planning M6.
- **Changed by:** D167 (trusted logins survive a restart, kept by WebKit's saved store; the browser still saves and fills no passwords).
- **Reopened** at M6's planning and moved to the Chromium track (D213).

### D52. Literate source (changed by D63)
- **Question:** Where do the explanations of the code live, and how are they reviewed?
- **Options:** (A) Comments in the code. (B) Literate Markdown, with each file's code blocks joined in order. (C) Literate Markdown with Knuth-style named chunks that can be reordered.
- **Decision:** B. Each Rust source file is written as a Markdown file. The explanations live in the Markdown beside the code they explain; the code blocks, joined in order, form the Rust file. Explanations are not copied into the generated code: it carries only machine markers naming each block's Markdown file and line, so errors can be traced back. A module's tests live in a matching `.tests.md` file, which the build always wraps in `#[cfg(test)]`, so tests can't reach the product. A `build.rs` generates the Rust files at build time; they aren't saved, and the Markdown is the only source. Vendored files and the Python test harness stay as they are, as do `build.rs`, the tangler (`tangle/tangle.rs`) and the two one-line crate roots in `src/roots/`. The conversion happens after the pre-M3 fixes and before M3's build, followed by a full test run.
- **Why:** The explanations become documentation, reviewed with the code in the review phase. Joining blocks in order is the simplest tangler, and Rust lets items appear in any order, so the Markdown can be arranged for the reader. Over C, it avoids a more complex tangler and harder reviews; code that seems to need another order can usually be rewritten so it doesn't. `build.rs` keeps `cargo run` one step on every platform.
- **Strategy:** None: a rule for our own code.
- **Principles:** Simplicity.
- **Reopen trigger:** Writing the Markdown shows code that must be presented in an order different from how it runs, and can't reasonably be rewritten (then add named chunks).

### D53. Ending a terminal
- **Question:** What does ending a terminal do to the programs it started, and what happens when its shell ends by itself?
- **Options:** (a) Any end of the shell ends every process in its session, with a follow-up kill. (b) Closing the entry ends the session, while a shell exiting by itself leaves detached jobs running. (c) Like a desktop terminal: programs attached to the terminal are asked to end tidily, and deliberately detached ones keep running. Separately: follow each platform's own terminal default for a shell that ends by itself, or one rule everywhere.
- **Decision:** (c), as one rule on every platform, stated as what the user experiences:
  - Closing a terminal ends everything attached to it, after giving each program a chance to tidy up. Programs the user deliberately detached keep running. That covers the close button, typing `exit`, quitting the browser, and its shell ending by itself.
  - Each platform delivers this with its own mechanism, behind the platform boundary (D49). macOS and Linux use the hangup signal; Windows (not built) uses the console's close event.
  - If the shell ended with an error, a one-line notice says so.
  - A terminal whose shell ended by itself isn't replaced automatically, so a broken shell can't cause an endless loop. New always works.
  - There is no follow-up kill and no grace timer.
- **Why:** What the user thinks happened is what happened, and nothing about it is surprising. Detached programs keep running, as on a desktop, and can be found and ended from another terminal. Platform defaults were rejected: there is no system setting to read, the platforms disagree, and the Linux default risks the loop. The hangup ends a shell the way it expects to be ended (history saved, jobs told), without depending on what is running in the foreground. It is also the least code.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Reopen trigger:** Designing how processes may outlive their terminal, or detached programs cause trouble in use. [Human to rule: confirm M3's review phase kept this decision.]

### D54. The empty view
- **Question:** What does the browser show at launch, and when the last page has closed?
- **Options:** (1) A terminal at launch (D23), and an empty view only after the last page closes. (2) An empty view in both cases. (3) An empty view with the menu pane opened automatically. (4) The first saved lane at launch.
- **Decision:** 2. One default: an empty view, at launch and whenever nothing is left to show. The address field is ready, with a hint; nothing is running; the menu pane stays closed unless the user opens it. A terminal is reached through the menu's New.
- **Why:** One state instead of case-by-case defaults, and the simplest secure one: nothing starts until the user chooses. Over 1, it avoids starting a shell nobody asked for. Over 3, the pane opens only when the user asks. Over 4, it doesn't start whatever lane happens to be first.
- **Strategy:** Drop it (nothing starts unasked).
- **Principles:** Minimalism.
- **Replaces:** D23.
- **Reopen trigger:** Reaching a terminal from the empty view proves inconvenient in use (then consider opening the pane, or a direct way to start a terminal).
- **Changed by:** D201: every launch starts at the launcher, untrusted, with nothing selected or loaded, and the launcher shows whenever nothing is selected.

### D55. The Working milestone
- **Question:** Which milestone is Working (G6)?
- **Options:** M2; M3; a later milestone.
- **Decision:** M3. The critical path is M1 → M2 → M3, and the remaining milestones are feature branches.
- **Why:** M3 completes the layout, navigator and storage model that passwords, pop-ups and folders build on.
- **Strategy:** None: a process decision.
- **Principles:** Simplicity.
- **Closes:** G6.
- **Reopen trigger:** [Human to rule: M3's review phase has passed; confirm it kept this decision, and set the new trigger. Draft: a milestone after M3 needs rework of M3's model.]

### D56. The unfocused view
- **Question:** How does a split show which view is focused (G18)?
- **Options:** Dim the unfocused view; gray it out; a border on the focused view.
- **Decision:** The unfocused view is dimmed. This is a provisional answer.
- **Why:** Dimming says "not active" without saying "disabled", which graying would.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Closes:** G18.
- **Reopen trigger:** [Human to rule: M3's review phase has passed; confirm it kept this decision, and set the new trigger. Draft: the macOS check, where dimming isn't built, or G23.]

### D57. No timers in our own code
- **Question:** May the browser's own code use timers: periodic saves, expiry windows, time limits, polling, or self-hiding notices?
- **Options:** Keep them where convenient; remove every one from the shipped browser.
- **Decision:** The shipped browser uses no timers in our own code, and waits only on events.
  - The navigator is saved by events (D58).
  - The user-navigation mark is cleared by the engine's events, not after 5 seconds.
  - Compiling the content rules waits for WebKit's answer, with no polling and no time limit.
  - Notices stay until the user's next action.
  
  Tests may use timers, and so may test-only hooks (D59). Vendored third-party code, such as xterm.js, is left alone.
- **Why:** Every timer is a guess about how long something takes, and a guess is a source of bugs. Third-party code is not ours to maintain.
- **Strategy:** None: a rule for our own code.
- **Principles:** Simplicity.
- **Accepted costs:** If WebKit never answers the content-rule compile, the launch waits forever.
- **Reopen trigger:** Any proposal to add a timer to our own code.

### D58. When the navigator is saved
- **Question:** With no save timer, when is `navigator.toml` written?
- **Options:** Only at user actions and quit; also when a navigation the user started commits, and on termination signals; also on every change a page makes.
- **Decision:** It is written right after a user action that changes it, when a navigation the user started commits, at quit, and on SIGTERM, SIGINT or SIGHUP, from the first line of `main` on Linux; on macOS from the moment the system's signal sources are registered, an instant later, a signal in between being ignored (the Human, 2026-11-10; nothing can need saving then). A page's own title or address change is held until the next save.
- **Why:** A page can't make the browser write. What the user did survives a logout or a kill. Only page-made changes since the last save are lost in a crash.
- **Strategy:** Keep it apart (a page can't make the browser write).
- **Principles:** Trust, Simplicity.
- **Reopen trigger:** Lost changes are noticed in use.

### D59. Test hooks only in test builds
- **Question:** Do the hooks the integration tests drive the browser through ship in the product?
- **Options:** Always present, read from the environment; only in builds with a Cargo feature.
- **Decision:** Only with the Cargo feature `test-hooks`. This covers the `UB_TEST_*`, `UB_EXIT_AFTER_MS` and `UB_START_URL` variables, their timers, and the terminal's `screen()` probe. The test suite builds with that feature. `UB_DATA_DIR` is a real setting.
- **Why:** The shipped browser carries no code that exists only for tests, and no way to drive it from outside.
- **Strategy:** Drop it (no test-only code in the product).
- **Principles:** Minimalism.
- **Changed by:** D75 (the fake capture devices, a test-only hook on Linux).
- **Reopen trigger:** None.
- **Scope** (the Human, 2026-11-17, M4 code review MN-P6): D59 covers state too: fields, flags and labels that only test hooks read are in the test build only, the `data-ub` labels where the pages' own ids and labels can stand in for them.
- **Applied under this scope** (the Human, 2026-12-19 11:54, M7's milestone code review, finding M3, option (a) over keeping them in every build): the table page's counters of its grown cell, which the scenarios read, exist only in the test-hooks build (`window.makoTally`, defined by that build's setup script for the table view; checked by `tests/test_hooks.rs`).

### D60. Content rules guard only the local network
- **Question:** What are WebKit's content rules, which block subresources, used for?
- **Options:** (A) Mirror the whole request policy, never looser. (B) Only the local-network guard (D20).
- **Decision:** B. The rules block public pages' requests to the local machine and local network, and nothing else.
- **Why:** The wider policy they mirrored is gone (D20). Content rules are WebKit's stable way to judge every subresource. Blocking every other scheme also blocked WebKit's own PDF viewer (B11).
- **Strategy:** Keep it apart.
- **Principles:** Trust.
- **Replaces:** content rules that mirrored the whole request policy, never looser than it (M1).
- **Reopen trigger:** WebKit marks its local-network setting stable (D20).

### D61. Guarding the literate source
- **Question:** How is a mistake in the Markdown sources (D52) caught?
- **Options:** (A) The tangler refuses every Markdown layout the project never uses, by lexical rules. (B) A real Markdown parser in the build. (C) The tangler keeps a few rules, and a test checks every real source against a real parser.
- **Decision:** C. The tangler refuses doc comments in code, code meant only for tests in a module, symlinked tests files, and near-miss `rust` labels. A test checks every real source with pulldown-cmark (a test-only dependency), under CommonMark and GFM. The code the parser shows as Rust must be exactly the code the tangler compiles, with no HTML. The rules guard against honest mistakes; deliberate evasion is a known limit, left to review.
- **Why:** The test catches any real mistake exactly, so lexical rules beyond these few only catch the same mistake earlier, at a large cost in code. A was built first and grew far past its worth. Over B, no parser is in the build.
- **Strategy:** None: a rule for our own code.
- **Principles:** Simplicity.
- **Reopen trigger:** A mistake reaches the build that the test missed.

### D62. The code in four parts
- **Question:** How is the browser's code organized?
- **Options:** (A) By module, as it grew: sixteen modules, with `main` holding 1,666 lines of wiring. (B) Four parts by job: main, the UI, the viewer and the wrapper. (C) Three parts, with main folded into the wrapper.
- **Decision:** B.
  - **Main:** the event loop that connects the user's actions, the UI and the viewers. It's the same on every platform.
  - **The UI:** where the viewers are, how they look, and what the user controls: the navigation bar, the menu pane, the address field, the lanes and their file, the layout, the messages from the bar and the pane, and the mark of a navigation the user started.
  - **The viewer:** what's inside each viewer. Pages: their rules (the local-network guard, the typed-address checks and the content rules). The terminal: the shell, the paste guard and the terminal page.
  - **The wrapper:** talking to wry and the engine on each platform: building views, and the platform code. It's one shared document, one per platform, and `unix.md`, which is compiled into the library as part of the viewer (D71).
  - Main, the UI and the viewer are one Markdown document each, and the wrapper four. The UI and the viewer each have a tests document beside them; main and the wrapper are tested by the integration suite.
- **Why:** Each part answers one question about the browser, and the code is found by its job rather than by its history. Over C, main is wiring that's the same everywhere, and the wrapper is platform code behind D49's boundary; merging them would mix the two.
- **Strategy:** None: a rule for our own code.
- **Principles:** Simplicity.
- **Changed by:** D71 (`unix.md`).
- **Reopen trigger:** A part's document grows too long to read straight through.

### D63. Literate style
- **Question:** What makes the literate source (D52) read as an explanation of the code, rather than code with notes?
- **Options:** (A) D52 as it stands. (B) Knuth-style named chunks, with a new tangler. (C) Every block a complete item, arranged in reading order.
- **Decision:** C.
  - Every code block is one complete item, or a few closely related items, such as two or three methods of one type that serve the same step, that read together under one reason. Blocks can therefore stand in any order, and each document puts them in reading order. The tangler joins them in that order, unchanged.
  - Functions that differ only by a value become one function taking that value.
  - A long function is split into named subfunctions, each its own block, even when it's called only once. The function then reads as a list of the steps it calls.
  - Each block is preceded by the reason it exists.
  - Each test says what it proves, and what breakage would make it fail.
  - The top-down account of how the parts fit together is in `WHAT.md`. Each document opens by naming its place there.
- **Why:** Rust lets items appear in any order, so complete-item blocks give reading order without B's tangler. Over A: at the time, `main` was about 70% code, and the tests about 85%, in blocks of up to 175 lines. Tests state their claim because they are the evidence for every claim.
- **Strategy:** None: a rule for our own code.
- **Principles:** Simplicity.
- **Changes:** D52.
- **Amended:** 2026-11-10 by the Human: blocks may group a few closely related items, and functions that differ only by a value are merged (merging one-method blocks took `impl` blocks from 122 to 82 and saved 42 code lines in all, measured).
- **Reopen trigger:** Code that can't be split into complete items and still read well.

### D64. The equivalence checker is retired
- **Question:** Is the equivalence checker kept?
- **Options:** Keep it; retire it.
- **Decision:** Retired, with its tests.
- **Why:** It was a one-time tool, proving that each Markdown file produced the Rust file it replaced (D52). The Simplify milestone reorders and rewrites code, which it can't follow; the tests are the evidence instead.
- **Strategy:** Drop it.
- **Principles:** Minimalism.
- **Closes:** B14.
- **Reopen trigger:** None.

### D65. The old site-data folder is deleted
- **Question:** What happens to the `site-data` folder that M2 left on disk, holding cookies from the shared store that D46 replaced?
- **Options:** Leave it; delete it at first launch.
- **Decision:** Deleted at first launch.
- **Why:** Nothing reads it. It's stale data, tracking cookies included. Whether logins should survive a restart is the secrets manager's question (M6), not this one.
- **Strategy:** Drop it.
- **Principles:** Minimalism, Trust.
- **Reopen trigger:** None.

### D66. Full screen follows each platform's engine
- **Question:** How does a page go full screen without our code working around the bar, the pane and the other pages?
- **Options:** (A) Stretch the page over the main window and hide everything else, ourselves, on every platform (built in Simplify). (B) Let WebKit make the main window full screen with everything left in it. (C) Move the page into a window of its own, alone, on every platform. (D) C, and also hide pages properly. (E) Follow each engine: on macOS, WebKit's own full-screen window; on Linux, WebKitGTK's own way, where the page's window (the main window) goes full screen and we show only the page.
- **Decision:** E (the Human, 2026-11-10, replacing C chosen earlier the same day). On macOS, WebKit moves the page into its own full-screen window and the main window is left alone. On Linux, the main window goes full screen showing only the page, and the bar, pane, divider and other pages come back when it leaves; nothing moves between windows. Leaving is each engine's own way (Esc, and on WebKitGTK also `f` or `F`, or the page's own exit). Only the shown, focused page may go full screen (D77). Our notice and exit button are dropped. While a page is full screen, the main window's layout leaves it alone.
- **Why:** Each engine's way is what users of that platform expect (Familiarity applied to the engine). C was built and tested on Linux: WebKitGTK drops its last picture when a view moves to another window and has no stable call to redraw or to move it without that, so the page came back blank unless its size changed, and every fix rested on behaviour nobody documents or on the deprecated reparent. Over A, macOS leans on WebKit instead of our code. Over B, our bar and pane don't stay on screen. Over D, hidden pages get throttled, which changes D30.
- **Strategy:** Let it do its job (macOS); Meet expectations, as the engine does it (Linux).
- **Principles:** Trust, Familiarity.
- **Known risk:** In full screen a page can draw a fake address bar, with no notice of ours (B20).
- **Known risk:** On Linux, typing `f` in a full-screen page's text field leaves full screen (B34).
- **Accepted gap:** Before macOS 13 nothing reports full screen, so nothing refuses an unfocused page's request (B33; macOS 13 is the minimum, D155).
- **Closes:** G21 (the window's design: can the split view keep its features while full screen and the like lean on the engine).
- **Reopen trigger:** WebKitGTK gains a stable way to move a view between windows without losing its picture; or the macOS check shows WebKit's own window conflicts with ours, or WebKit's way out proves insufficient; or WebKitGTK's `f`/`F` exit proves a problem in use.

### D67. Our views don't check who sent a message
- **Question:** Our three views (the bar, the pane and the terminal) drop any message that didn't come from the view's own page. Is that check kept?
- **Options:** (A) Keep it, and add a test hook that changes a view's address so it can be tested. (B) Remove it, and record here that there is no such check.
- **Decision:** B.
- **Why:** Only our own views take messages, each is locked to its own page, and none holds a frame from anywhere else, so trusted doesn't meet untrusted. On Linux, wry reports the page's address, not the frame's, so the check could never fail. Every message is still parsed, and malformed ones are dropped. Over A: test code to prove code that can't fire.
- **Strategy:** Leave it alone.
- **Principles:** Trust, Minimalism.
- **Reopen trigger:** Any of our views comes to hold a frame, load content that isn't ours, or take messages from a page that isn't ours; a content view gets a message handler; or wry starts reporting the sending frame's address. Then the sender check comes back.

### D68. The minimum WebKitGTK is 2.40
- **Question:** The Linux code ran scripts in a world of its own with `run_javascript_in_world`, which WebKitGTK deprecates. Is it kept?
- **Options:** (A) Keep the older minimum and the deprecated call. (B) Raise the minimum to WebKitGTK 2.40 and use `evaluate_javascript` (the `webkit2gtk` crate's `v2_40` feature).
- **Decision:** B (the Human, 2026-11-10).
- **Why:** Deprecated features count as untrusted (the trust model), and `evaluate_javascript` is the stable call that replaces it. 2.40 is the first version with it. The test machine runs 2.52.6.
- **Strategy:** Let it do its job (WebKitGTK's stable API).
- **Principles:** Trust.
- **Reopen trigger:** A Linux distribution the browser is meant to run on ships a WebKitGTK older than 2.40.

### D69. macOS termination signals use `dispatch2`
- **Question:** On macOS there is no GLib, so how does a termination signal reach the event loop, from the start of `main` (D58)?
- **Options:** (A) Dispatch signal sources through the `dispatch2` crate, added as a direct dependency; it is already compiled in through tao. (B) A signal handler of our own, with a self-pipe or a flag. (C) No early handling on macOS: a signal before the event loop ends the browser without a save.
- **Decision:** A (the Human, 2026-11-10). Each signal's action is set to ignored first thing in `main`, and a dispatch source per signal sends the quit event. A signal in the instant before libdispatch registers the sources is ignored (D58).
- **Why:** libdispatch serves signals from the kernel's own events, outside any signal handler, so nothing of ours runs in a handler and nothing polls. B is more unsafe code of our own doing what the system does. C breaks D58. `dispatch2` already runs in the browser through tao, so trusting it adds nothing new (trust runs through dependencies).
- **Strategy:** Let it do its job (libdispatch).
- **Principles:** Trust.
- **Reopen trigger:** The macOS check shows it doesn't compile or doesn't work, or tao stops depending on `dispatch2`.

### D70. Test-only packages: `syn`, `quote` and `memchr`
- **Question:** The checks of the source need to parse Rust and search the built binary. With which packages?
- **Options:** (A) Code of our own. (B) `syn` (Rust's own parser crate, for the complete-item check, D63), `quote` (to print parsed code back for `no_timers`), and `memchr` (fast search of the binary in `test_hooks`), as dev-dependencies only.
- **Decision:** B.
- **Why:** A parser or a fast search of our own would be more code than the checks it serves, and less trustworthy. All three are dev-dependencies, never in the browser or `build.rs`. `quote` and `memchr` are already in the tree through `syn` and `regex`.
- **Strategy:** Let it do its job.
- **Principles:** Trust, Simplicity.
- **Reopen trigger:** One of them is needed outside the tests.

### D71. The terminal's master side is in the wrapper, compiled into the library
- **Question:** The viewer's `Pty` is built on Unix-only code (the master side's handles, `#[cfg(unix)]`), but platform code belongs behind the wrapper's boundary (D49), and the wrapper belongs to the binary. Where does that code live?
- **Options:** (A) In `src/wrapper/unix.md`, compiled into the library as the viewer's submodule (`viewer::unix`, through `#[path]`). (B) Leave the items in `viewer.md` as separate top-level `#[cfg(unix)]` items, as after Simplify's T11–T14. Other options the step-B study listed aren't recorded here.
- **Decision:** A (the Human, 2026-11-10, step B's move 4).
- **Why:** The source of all platform code is then in one folder, so the rule "no platform code outside the wrapper" holds for the product code (D49). The library can't depend on the binary, so the file is compiled with the viewer, and its unit tests run with the viewer's, without a window. It cost seven code lines. B kept platform code in the viewer.
- **Strategy:** None: a rule for our own code.
- **Principles:** Simplicity.
- **Changes:** D62 (the wrapper's fourth document, compiled into the library).
- **Reopen trigger:** A Windows version of the master side is written, or a second piece of the library needs platform code.

### D72. The architecture study: steps A and B built, C and D not
- **Question:** The architecture study after Simplify offered four options, A to D, for removing duplication and making the code easier to test. Which are built?
- **Options:** The options are steps, each building on the last; the choice is where to stop: after A, after B, after C, or after D.
- **Decision:** A, then B (the Human, 2026-11-10). D is dropped. C is off the table (the Human, 2026-11-11). A leaves out the study's finding 6, to keep D58's guarantee. The duplication goes from `main`, not from the UI or the viewer. Step B's moves 1–3 (result types the library returns so that `main` can log and push) are kept at +44 lines, to be trimmed in the inefficiency pass.
- **Why:** D moves code around with no gain for the user and more for the developer to follow. A second study of C measured about +2 lines net, no new testability, and a new risk to D58's save. The study's own estimates for B were wrong (−80 to −100 estimated; +51 measured).
- **Strategy:** None: a rule for our own code.
- **Principles:** Simplicity, Minimalism.
- **Reopen trigger:** A third kind of view, or new per-page state, appears (then C is studied again).

### D73. Integration runs are isolated
- **Question:** The integration suite ran one run at a time under a global lock, with the test hostnames in the system's `/etc/hosts`. How are runs kept from disturbing each other?
- **Options:** (A) Keep the global lock. (B) Each run in its own network and mount namespaces, with its own `/etc/hosts`, its own artifacts, and builds under a build lock; two runs at once. Alongside it: `falsify.py` runs a task's deliberate breaks against a baseline in a worktree; unit tests run on 16 threads.
- **Decision:** B (approved by the Human, 2026-11-10).
- **Why:** Isolated runs need no setup of the machine's hosts file, can't see each other's servers or logs, and let two runs share the machine. The build lock keeps another run's build from landing between a build and its copy.
- **Strategy:** None: a rule for our own tests.
- **Principles:** Simplicity.
- **Reopen trigger:** A scenario needs state shared between runs, or two runs at once overload the machine (flakes such as B23, B27).

### D74. A caught mutant shows a check can fail
- **Question:** A check counts as evidence only once it has been shown to fail. Does mutation testing show that?
- **Options:** (A) Only a deliberate break by hand (`falsify.py`) shows it. (B) A mutant that cargo-mutants makes and a check catches shows it too. (C) Mutants only find gaps; they show nothing about a check.
- **Decision:** B (the Human, 2026-11-10). cargo-mutants runs on the tangled code (`tests/mutants.sh`): the library under its unit tests, or main and the Linux wrapper under chosen scenarios. It runs in the background and never holds up work. A missed mutant is a test gap, recorded in `HOW.md`, unless it is shown to be equivalent or unreachable.
- **Why:** A caught mutant is the product broken on purpose and the check failing, which is what a hand-made break shows, at no cost per check. C wastes that. Missed mutants found real gaps (B25, B26).
- **Strategy:** None: a rule for our own tests.
- **Principles:** Simplicity. [Human to rule: whether "every check is falsifiable" becomes a principle in this file, with this decision and D75 as evidence. It is today rule 27 of the proposed agreement changes (`claude/handoff-agreement-changes.md`), which isn't in the agreement itself.]
- **Reopen trigger:** A caught mutant is found that didn't exercise the check's claim.

### D75. Linux tests use the engine's fake camera and microphone
- **Question:** Without a camera or microphone, a page's request fails before any permission is asked, so a test of the refusal proves nothing. How are the refusals tested?
- **Options:** (A) Real devices on the test machine. (B) WebKitGTK's fake capture devices (`enable-mock-capture-devices`, a stable setting), only in test-hooks builds (D59). (C) No test; the Human checks by hand.
- **Decision:** B on Linux (the Human, 2026-11-10). macOS has no public setting for fake devices, so it has no pre-test; the Human tries the real devices at the macOS check.
- **Why:** With a device to ask for, a refusal is a permission decision, which is the claim. The setting is stable and exists only in test builds.
- **Strategy:** Drop it (no test-only code in the product, D59).
- **Principles:** Trust, Minimalism.
- **Reopen trigger:** WKWebView gains a stable fake-device setting.

### D76. Loading state follows the engine
- **Question:** How does the bar know a page is loading?
- **Options:** (A) Our own tracking, from the commit until the load finishes. (B) The engine's own answer: WebKitGTK's `is-loading`, WKWebView's `isLoading`.
- **Decision:** B (the Human, 2026-11-10, the study's finding 13). On macOS the property is followed with key-value observation, so loading shows from the load's start and clears when a load fails.
- **Why:** The engine knows when a load starts and ends; our tracking guessed, and on macOS it couldn't see a failed load (B9) or a load before its commit.
- **Strategy:** Let it do its job.
- **Principles:** Trust, Familiarity.
- **Reopen trigger:** The engine's answer proves wrong in use.

### D77. Only the shown, focused page may go full screen
- **Question:** WebKit grants a full-screen request made up to about a second and a half after a click or key in the page. Which pages may go full screen, and how is any other refused?
- **Options:** (A) Any page the engine allows. (B) Only the page that is shown and focused. For how B refuses (2026-11-23): keep the engine's own setting off for every other page, as first decided; on Linux only, turn the setting off per page; a script in the page's world; keep the setting on for every page and take a refused page straight out when it asks.
- **Decision:** B (from the Simplify T6 review). **Amended** (the Human, 2026-11-23 22:50 and 23:28): element full screen stays on in the engine for every page. Mako refuses a page that isn't the shown, focused page when it asks, by taking it straight out, on both systems. The page sees full screen begin and end, and nothing of the browser's changes. Neither engine has a public refusal before the page is in: WebKitGTK 2.52.6 emits `enter-fullscreen` after the page is full screen, and on macOS the request shows only as `fullscreenState` leaves 0. On macOS a brief flash is possible (unchecked).
- **Why:** A page out of sight, or another page of its lane, could otherwise take the whole window from the page the user is looking at, just after the user moved on. The engine's setting was the wrong place for the refusal: a page reads `document.fullscreenEnabled` as it loads, so one loaded while it wasn't focused read false and kept it, and YouTube offered no full screen once it had the focus (M5's Mac session, 2026-11-23). Over keeping D77 as it was: YouTube stays broken. Over the setting per page on Linux only: the bug returns on Linux. Over a script in the page's world: it works against the engine instead of following it.
- **Strategy:** Let it do its job (the engine's full screen); the refusal is ours.
- **Principles:** Trust, Familiarity.
- **Known gap:** Before macOS 13 nothing reports full screen, so nothing refuses an unfocused page's request (B33; macOS 13 is the minimum, D155).
- **Status:** merged (`1886189`, 2026-11-24); its checks are in `HOW.md`.
- **Reopen trigger:** The engine starts limiting full screen to the focused view itself, or gains a public way to refuse a request before the page is in.

### D78. A typed address without a scheme gets `http://` when its host is local
- **Question:** Which scheme does a typed address without one get?
- **Options:** (A) Always `https://`. (B) `http://` when the host is on the local machine or local network, `https://` otherwise.
- **Decision:** B (in the Simplify build, T2, under D9 and Familiarity).
- **Why:** Local apps, routers and printers usually serve plain HTTP, which D9 allows them; other browsers do the same for local addresses. Public sites still get HTTPS.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Reopen trigger:** WebKit's HTTPS-by-default becomes stable (D9).

### D79. Ids have at most nine digits
- **Question:** A navigator id is `e` and a number. How large may the number grow, and what if a file leaves no room for new ids (B12)?
- **Options:** (A) Any number that fits. (B) One to nine digits, no leading zero; a file whose highest ids leave no room for a new lane's two ids is damaged, as D31 treats one.
- **Decision:** B (in the Simplify build, T7). [Human to rule: the plan records this ruling without saying who made it; confirm it.]
- **Why:** Every id fits a `u64` with one spelling, and a file the browser saves always reads again. A file the browser saves reaches the last id only after about a billion lanes, an accepted limit.
- **Strategy:** Optimize for the niche.
- **Principles:** Minimalism.
- **Changes:** D31, D44.
- **Reopen trigger:** A real navigator nears the limit.

### D80. No line budget
- **Question:** Is the code held to a line count?
- **Options:** (A) A budget per feature or milestone. (B) No budget: every feature gets exactly the code it needs, and no more.
- **Decision:** B (the Human, 2026-11-10). Boilerplate is named before it is added. Inefficient code is code that could do the same job, as clearly, with less; a reviewer writes the shortest clear version and reports the difference.
- **Why:** A budget rewards cutting clarity, and estimates proved poor guides (Simplify's product code grew 15% against an estimated cut). The test of "the same job, as clearly, with less" can be applied to any piece of code.
- **Strategy:** None: a rule for our own code.
- **Principles:** Simplicity, Minimalism.
- **Reopen trigger:** None.

### D81. Problems only a Mac can show wait for the macOS check
- **Question:** The Agent can't build or run macOS (D49). How are macOS-only problems handled?
- **Options:** (A) Guess at fixes from reading the code. (B) Write down what to look for, and handle it at the Human's macOS check.
- **Decision:** B (the Human, 2026-11-10). The macOS code says what is unchecked, and `docs/manual-check.md`'s macOS section lists it.
- **Why:** A fix that can't be compiled or run is a guess, and a guess is a source of bugs.
- **Strategy:** Defer it.
- **Principles:** Simplicity.
- **Reopen trigger:** macOS can be built or run where the Agent works.

### D82. Outside drops onto the pane are refused twice
- **Question:** The pane refuses a drop from outside in two places: the platform's drag guard (`guard_drags`, Linux) and the pane page's own `dragover` (`dropEffect` `none` unless the drag started in the pane). Does one go?
- **Options:** (A) Keep both. (B) Keep only the drag guard. (C) Keep only the page's `dropEffect`.
- **Decision:** [Human to rule: A, B or C. Draft: A.]
- **Why:** On Linux the guard is the refusal, and the page's `dropEffect` is what the user sees (the cursor shows no drop). On macOS the guard does nothing, so the page's layer is the only one there. B loses that on macOS; C relies on page code for the refusal on Linux.
- **Strategy:** Keep it apart (D45).
- **Principles:** Trust.
- **Reopen trigger:** The macOS check shows the guard working there, or drags into the pane change (G20, folders).

### D83. The milestones after Simplify
- **Question:** In what order are the milestones after Working built?
- **Options:** (A) The earlier order: secrets manager, app essentials, history, pop-up prompts, collapsible bar, folders, shortcuts. (B) The features every browser has first (M4–M6), then the niche (M7–M9), each group split by the part of the code it touches most, with what the window research leaves and Windows in M10.
- **Decision:** B (the Human, 2026-11-10). HOW's "Earlier milestone numbers" maps the old numbers.
- **Why:** The everyday features are designed into the window together, so they don't each reshape it. Splitting by part keeps each milestone's review within one part (D62).
- **Strategy:** Meet expectations (everyday features first).
- **Principles:** Familiarity.
- **Changes:** D18 (the queue in M8, permission prompts in M6), D47 (Markdown in M9). v1 is the version ready for public release and includes M7–M9 (the Human, 2026-11-11), so D18 and D47 no longer call these features beyond v1.
- **Reopen trigger:** G23 (two chrome modes) changes what M5 holds.
- **Changed by:** D36 (better pastes built in M5, not M7); D177 and D179 (lanes of three and leaving a lane by dragging, built in M5, not M8); D186 (M6 opens with the refactor); D187 (M5.5, outside v1).

### D84. The unit tests run on Linux and macOS
- **Question:** The unit tests read Linux's `/proc` to check processes, threads and signal masks. How do they run on a Mac?
- **Options:** (A) Port each check so it runs on both platforms. (B) Mark the Linux-only checks and skip them on macOS.
- **Decision:** A (the Human, 2026-11-13). Processes are read with `ps` and `getsid`, threads and open files with `proc_pidinfo`, CPU time with `getrusage`. macOS's `ps` can't show signal masks, so they're read from the kernel's process record (`kinfo_proc`, through `sysctl`), with its size and process id checked first. A missing `setsid` command is replaced by a one-line Perl call.
- **Why:** Each check then proves the same thing on both platforms. B would leave the Mac's process handling untested, and the terminal's hang-up and detach rules (D53) are where the platforms differ most.
- **Strategy:** Meet expectations (one suite for every platform built).
- **Principles:** Simplicity.
- **Reopen trigger:** None.

### D85. Clippy is a check in the review phase
- **Question:** Where does Clippy, Rust's linter, fit in the process?
- **Options:** (A) An error check that fails a build. (B) Another check in the review phase's code review. (C) Not used.
- **Decision:** B (the Human, 2026-11-13). It helps find unused, redundant and inefficient code. Each suggestion is reviewed on its own: the Human rules on each fix to the browser's code; fixes to tests and the build are approved in advance.
- **Why:** Clippy is better at finding problems than at choosing fixes. Of its first suggestions for the browser's code, some were wrong for macOS and one was turned down for a better restructure. As an error check it would push those fixes in unreviewed.
- **Strategy:** None: a rule for the process.
- **Principles:** Simplicity.
- **Reopen trigger:** None.

### D86. Fix causes, not symptoms
- **Question:** When a bug is found, what does a fix have to do?
- **Options:** (A) Whatever stops the bug showing. (B) Remove its cause; a fix that only hides the bug is refused.
- **Decision:** B (the Human, 2026-11-14). Every bug fix and every code review asks "symptom or cause?". A bug in something already meant to work is fixed when found, not deferred as a feature: "Bug fixes are not future features. They fix what is already supposed to be working."
- **Why:** A symptom fix leaves the cause to come back elsewhere, and each one is code that guesses. The macOS full-screen crash showed it: the first fix (reporting full screen earlier) stopped one path, and the crash came back through a stale event; the cause was placing a view WebKit held, now asked at the moment of placing. A survey of the code then found the other places where a result was dropped or guarded without a reason, and each now has one in prose.
- **Strategy:** None: a rule for the process.
- **Principles:** Trust (we earn it where we do the job ourselves), Simplicity.
- **Reopen trigger:** None.

### D87. Full screen on macOS, as checked
- **Question:** On the Mac, Esc always leaves full screen, even when the page asks to keep it, and no notice is shown. Safari keeps it and shows a notice. Which way?
- **Options:** (A) Follow WebKit as embedded: Esc always leaves, no notice. (B) Follow Safari: let a page keep Esc, and draw our own notice.
- **Decision:** A (the Human, 2026-11-14 for Esc; 2026-11-15 for the notice, with no reopen trigger).
- **Why:** It's the engine's way, it costs no code, and Esc always leaving is the safer side: "they can still escape with the red and green buttons all windows have." B would add our own full-screen code back, which D66 removed.
- **Strategy:** Let it do its job.
- **Principles:** Familiarity applied to the engine, Trust.
- **Changes:** D66: its reopen trigger "WebKit's way out proves insufficient" was checked on macOS and isn't met.
- **Reopen trigger:** None (the Human).

### D88. A local page reads its own folder and below; its clicked links open a viewer's file anywhere
- **Question:** What may a page opened from a typed `file:` address load, and where may its links lead?
- **Options, what it loads:** (A) Only the file itself. (B) Its own folder and everything below it. (C) Anything on the disk.
- **Options, its links** (2026-12-04 and 05): the folder and below for every file; any local file; Markdown and table files anywhere and any other file only in the folder and below; local HTML pages reading only themselves (Chrome's model).
- **Decision:**
  - **What it loads: B** (the Human, 2026-11-14). On macOS the file is loaded with WebKit's own call for local files, which takes the folder the page may read. On Linux it reads what WebKitGTK allows a file page, which hasn't been checked against this rule. Reopened and kept (the Human, 2026-11-28 09:21, planning M12), with the network as for any page.
  - **Its links. Changed** (the Human, 2026-12-04 22:41: any local file; narrowed 2026-12-05 06:22, ruling (a)): a link the user clicks in the page's main frame to a **Markdown or table file** (`.md`; `.csv`, `.parquet` or `.pq`, `.arrow`, `.ipc` or `.feather`, in any letter case) opens wherever the file is, judged by its real path, in the Markdown viewer or the grid in the page's place, and is checked again when its lane opens, also after a restart (D231, D232). Any **other file outside the page's folder**: on macOS it is refused with a notice, "Only Markdown and table files open from outside this page's folder"; on Linux WebKitGTK opens it, as before, which is a known bug (`HOW.md`, B101). Inside the folder, nothing changed.
  - **Opened behind. Changed** (the Human, 2026-12-05 06:47; D126, D166): a middle-click or Ctrl/⌘-click on a local page's link opens behind exactly what a left click would open in its place, as a lane that waits (D218); before, a `file:` link opened behind was refused as D147's. A `file:` link opened behind whose path hides a slash in its encoding (`%2F` or `%5C`) is refused. On macOS a file that is neither Markdown nor a table opens behind only if it really lies in the page's folder or below (its path decoded and resolved, symbolic links followed), else it is refused with the notice above. Such a lane is made at the file's real path and marked (`link = "file"`); each time it loads, also after a restart, its address must still be the real path of a plain file, or nothing loads and the notice says its name now leads to another file. A link to the page's own folder, or to anything but a plain file, is refused.
  - **How macOS hears the click:** WebKit on macOS drops a link out of the page's folder before it asks the browser, so the anchoring script reports the user's own click on such a link (a trusted event, in the main frame, with no window named) through `makoGuard` in its isolated world (D184 as changed), and Rust judges it as a followed link. A click the page's script makes is never reported. Unchecked on a Mac (`wrapper/macos.md`, "A local page's links out of its folder").
  - **Unchanged:** a local page's scripts can't read files outside its folder; Mako never launches anything; a web page's links never open a local file; a Markdown page serves only images of its own folder and below.
- **Why:** A local page needs its own images, stylesheets and scripts, which usually sit beside it or below it. On macOS, wry's ordinary load did nothing for a `file:` address, so a typed file opened blank. C would let any local page read the user's whole disk. For the links, Familiarity for the viewers: a local page's link to a document or a data file opens it, as in other browsers, and the viewers run no scripts and read nothing but images, so the file opened can't reach further. The 22:41 version (any local file) was narrowed because a local page's script can steer the user's click (an address swapped as it is pressed, an invisible link over the whole page), and, with downloads not asking first (D94), a page could save an HTML file into Downloads and open it with one click, with read access to all of Downloads (the security review, 2026-12-05).
- **Rejected:** for what it loads, no network for file pages (local pages loading fonts or libraries from the web would break) and only the file itself (pages with images beside them would break). For the links: the folder only for every file (unfamiliar, and silent on the Mac, where WebKit drops the click with no word); any local file (the Downloads chain); local HTML pages reading only themselves (Chrome's model: it closes the chain but breaks saved pages' own images and styles; a later decision for HTML).
- **Strategy:** Meet expectations (it's what browsers do with a local page).
- **Principles:** Familiarity, Trust.
- **Changes:** D147 (a link opened behind is no longer one of its refusals).
- **Reopen trigger:** The Linux check (M12) shows WebKitGTK allows more or less; the Linux bug (B101) is closed; or HTML files get Chrome's model.
- **Changed by:** D262 ("a web page's links never open a local file" no longer holds: the user's own click on a web page's `file:` link asks, and Open opens it).

### D89. Windows is not part of v1
- **Question:** Is the milestone then numbered M10 (what the window research doesn't fold into M4, and Windows) part of v1? (Since 2026-12-19, M10 is another milestone: `HOW.md`, "Earlier milestone numbers".)
- **Options:** In v1; not in v1.
- **Decision:** Not in v1 (the Human, 2026-11-14). v1 is Working (M3) plus M4–M9. The niche milestones' plan (M7–M9) is written when M4–M6 are done.
- **Why:** v1 is the version ready for public release on macOS and Linux. Windows is a new platform, not a feature v1's users need.
- **Strategy:** Defer it.
- **Principles:** Minimalism.
- **Changes:** D83 (v1's extent).
- **Reopen trigger:** v1 is released.
- **Changed by** the Human, 2026-12-19: Windows is dropped from this repository's milestones; it comes through the Chromium (CEF) track (D213).

### D90. A local file's pill says "Local file"
- **Question:** A page's pill shows its host under the title, and "Empty" when it has none. A `file:` page has no host, so its pill said "Empty". What should it say?
- **Options:** "Empty"; the file's folder; "Local file".
- **Decision:** "Local file" (Claude, ruling delegated by the Human, 2026-11-15; the Human may change it).
- **Why:** "Empty" reads as a page with nothing loaded. "Local file" says where the page comes from in the same way the host does for a web page and "Terminal" for a terminal; the folder name would be unfamiliar text that changes from page to page.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Reopen trigger:** The Human changes it.

### D91. Tests wait on events where they can
- **Question:** The shipped browser has no timers (D57). May the tests and the test hooks use them?
- **Options:** (A) Freely. (B) Not at all. (C) Preferably not: wherever the same check can be made by waiting on an event, it is; a timer stays only where it is what the check tests, or where no event can do the job without weakening the check.
- **Decision:** C (the Human, 2026-11-15): a preference, not a requirement, and never at the expense of what a test checks.
- **Why:** Timers in the browser make it slow for users; timers in the tests make them slow and flaky for us. That costs less, but it's still a cost: a full run failed one check of 730 when the browser's test exit timer beat a wait.
- **Strategy:** None: a rule for the tests.
- **Principles:** Simplicity.
- **Changes:** D57's "Tests may use timers, and so may test-only hooks."
- **Reopen trigger:** None.

### D92. Servo's own code may be changed
- **Question:** Our rule is to leave third-party code alone. If Servo is measured or adopted (the D1 spikes), may we change its code?
- **Options:** Leave it alone; change it where a goal needs it.
- **Decision:** Change it where a goal needs it (the Human, 2026-11-15). Changes are carried as patches and each is listed.
- **Why:** Some goals, such as a page and Wasmtime sharing memory without a copy, can only be reached inside Servo's script code. Servo is young, and an embedder that can't change it inherits every gap.
- **Strategy:** Optimize for the niche.
- **Principles:** The root (one thing well), against Trust's "without rebuilding or second-guessing them": an exception for Servo.
- **Reopen trigger:** D1 is ruled without Servo.

### D93. The engine through v1
- **Question:** The Human reopened D1 for Servo (2026-11-15). Does the browser keep the system's WebKit, or move to another engine?
- **Options:** (1) Keep WebKit and close the question. (2) Switch to Servo now. (3) Both: Servo for the niche, WebKit for the web. (4) WebKit through v1, then look again. (5) Ladybird, by forking it.
- **Decision:** 4 (the Human, 2026-11-15). D1 stands through v1.
- **Why:** macOS WebKit already has most of the high-performance gains the research found (WebGPU, threads with the isolation headers, persistent storage), leaves cheap embedder choices that set us apart, and lets native engines be added beside it. Servo would first need months of work to reach that baseline (shared memory, storage, WebGPU), carries security debt for the open web, and its fixes would be ours to ship. Ladybird can't be embedded and accepts no outside code. Servo stays the path for gains only an engine change can give, and it's improving fast, so it's judged again once v1 is out.
- **Principles:** Trust, Simplicity; Goals, not solutions (proposed).
- **Evidence:** the Servo research pass, the HPC survey, the WebKit vs Servo comparison, the Ladybird survey and the built-in AI research (all 2026-11-15).
- **Reopen trigger:** v1 is released.
- **Reopened for study:** M5.5 (D187) probes Chromium through CEF before v1. It weighs a second engine against this decision, with criteria set in advance; D93 stands unless the Human rules otherwise after the probe.

### D94. Where downloads go
- **Question:** Where do downloads go, and how is one shown (G9)?
- **Options:** The system Downloads folder, with a notice; ask every time; a downloads list.
- **Decision:** The system Downloads folder, passed to WebKit explicitly (the Human, 2026-11-14). The bar's notice says when a download finished or why it failed. WebKit numbers clashing names and strips hostile ones.
- **Why:** It's what browsers do by default, with no new view.
- **Principles:** Familiarity, Simplicity.
- **Closes:** G9.
- **Changed by:** D104 (the downloads list).
- **Reopen trigger:** Users need past downloads listed.

### D95. A page writing to the clipboard
- **Question:** May a page change the clipboard (G13)?
- **Options:** Only during a click; never; ask.
- **Decision:** Follow the engine: only during a real click (the Human, 2026-11-14).
- **Why:** Copy buttons work as they do everywhere, with no code of ours.
- **Principles:** Familiarity applied to the engine.
- **Closes:** G13.
- **Reopen trigger:** Abuse is seen.

### D96. Pop-ups
- **Question:** Which pop-ups open, where, and with whose logins (G2)?
- **Options:** Where: a new lane after the opener, the other half of its lane, a separate window. When: on a click only, or none until M5's banner.
- **Decision:** Follow the engine (the Human, 2026-11-14: "if it sucks then we will fix it in M5"). A pop-up opens only when the page asks during the user's click, WebKit's own rule. It shares the opener's logins, which WebKit needs to keep the two linked for sign-ins, and may close itself. Where it opens the engine leaves to the app: as a new lane right after its opener, a lane being our nearest thing to Safari's tab. [Human to rule: confirm the new lane after the opener.]
- **Why:** Sign-ins are an app essential (D17); ads that open on their own stay blocked.
- **Principles:** Familiarity applied to the engine.
- **Changes:** D12 (M5's banner adds allowing the rest); D46 (a pop-up shares its opener's store).
- **Closes:** G2.
- **Changed by:** D105 (by how much is asked for; new pages wait unloaded); D183 (on macOS, a link opened behind needs a real press in its view first).
- **Reopen trigger:** In M5, if pop-ups opened by a click prove a nuisance.

### D97. Files dropped onto pages
- **Question:** What happens to a file dropped onto a page?
- **Options:** Follow the engine (a drop the page doesn't take replaces the page); a drop the page doesn't take does nothing; no drops.
- **Decision:** A file dropped onto an empty page opens there. Dropped onto a loaded page, it reaches the page only if the page accepts drops, and otherwise nothing happens (the Human, 2026-11-14). Our own views still ignore drops (D7, D45).
- **Why:** Drag-to-upload works, a stray drop never throws away a running app, and dropped files have an obvious home.
- **Principles:** Trust, Familiarity. Made against Familiarity applied to the engine, for loaded pages, where the engine replaces the page.
- **Reopen trigger:** Users expect a drop on a loaded page to open the file.

### D98. New opens an empty page
- **Question:** What does New open?
- **Options:** A terminal (today); an empty page that can become anything.
- **Decision:** An empty page, with the address field ready and a Terminal button (the Human, 2026-11-14). Typing an address loads a page there, the button makes it a terminal, and a dropped file opens there. Built in M4, though it is mostly UI: "Let's not postpone to M5 unless it needs something in M5."
- **Why:** Like a browser's new tab, and one entry point instead of a menu item per kind of view. Cost: a terminal takes one more click.
- **Principles:** Familiarity, Simplicity.
- **Changes:** D43 (New) and D42 (a typed address over a terminal).
- **Reopen trigger:** G23's chrome modes need a different entry point.

### D99. Dragging out of a page
- **Question:** What may be dragged out of a page?
- **Decision:** Follow the engine (the Human, 2026-11-14).
- **Why:** A drag out is the user's own action, and WebKit already decides what a page offers.
- **Principles:** Familiarity applied to the engine.

### D100. Uploads
- **Question:** How does a page's file input choose files?
- **Decision:** Follow the engine: the system's file picker, and only the chosen files reach the page (the Human, 2026-11-14).
- **Principles:** Familiarity applied to the engine.

### D101. Download progress, pause and resume
- **Question:** How much control does a download get?
- **Options:** A notice only; everything the engine supports; everything on both platforms, writing what an engine lacks ourselves.
- **Decision:** Everything the engine supports, in M4 (the Human, 2026-11-14). On macOS, WebKit gives progress, pause and resume; on Linux, WebKitGTK gives progress and cancel, and no resume as far as known (both to be confirmed in M4). Resume on Linux is a future feature, possibly v2: its cost is measured in M4 and recorded, not built.
- **Why:** The browsers people choose show progress and resume downloads. The engine's features cost little; our own would be new code to own.
- **Principles:** Familiarity applied to the engine.
- **Changes:** D94 (the notice shows progress, with pause and resume where the engine has them).
- **Reopen trigger:** The measurement shows Linux resume is cheap, or users ask for it.

### D102. Ad and tracker blocking
- **Question:** Does v1 block ads and trackers?
- **Options:** No; everything the engine's content rules support; that plus blocking of our own (running scripts in pages, as uBlock Origin and Brave do).
- **Decision:** Everything the engine supports, in M4 (the Human, 2026-11-14). WebKit's content rules (macOS) and content filters (WebKitGTK) block requests and hide page elements. What they can't do is measured in M4 and recorded, not built.
- **Why:** Seven of the 14 browsers in the research pass block by default, and it's the first thing privacy browsers' users name.
- **Principles:** Familiarity applied to the engine, Trust.
- **Changed by:** D107 (untrusted sites only), D110 (the converter).
- **Reopen trigger:** The measurement shows the missing part is cheap, or a common site's ads get through and users mind.

### D103. The block lists and how they stay current
- **Question:** Which lists does D102 use, who converts them to WebKit's format, and how do they stay current?
- **Options:** Lists: EasyList and EasyPrivacy; those plus AdGuard's or uBlock Origin's. Converter: Brave's `adblock` crate; our own; lists already converted by a third party. Updates: shipped with each release; fetched by the browser. First copy: inside the release; downloaded at first launch. Applying: at once in the background (eager); on the user's action (lazy). When to check: at events, gated by the lists' expiry; on a timer.
- **Decision** (the Human, 2026-11-15):
  - EasyList and EasyPrivacy, nothing more.
  - Brave's `adblock` crate converts them, inside the browser (its content-blocking feature). It goes through the trust rule as a new package.
  - The browser fetches them itself, with the system's own networking: downloaded at first launch, with no copy in our build.
  - It checks at launch and on waking from sleep, and only once the list's own expiry has passed ("Expires: 4 days" today). It asks the server whether the file changed, and downloads only if it did. No timer.
  - Eager: a new list is converted and compiled in the background, and swapped in for the next page load, so blocking never lapses.
- **Why:** Lists change daily, so they have to update themselves, or one of us would maintain them by hand, which is what leaning on WebKit avoids. EasyList is the base the other blockers build on. Brave's crate is maintained and already converts to Apple's format. The system's networking adds no package and is patched with the OS. The expiry is the list maintainers' own requested pace, and after the 2022 overload of EasyList's servers, it's the polite one.
- **Principles:** Trust, Simplicity.
- **Known risk:** A bad list update reaches users without our review, as with every blocker. Pages load unblocked at first launch until the first download is compiled. A Mac that never sleeps, with the browser never relaunched, keeps old lists until it does (M5's shield is meant to show this).
- **Reopen trigger:** EasyList's licence or service changes, or the measured blocking proves too weak.

### D104. The downloads list
- **Question:** Is there a list of downloads, and where?
- **Options:** None (as D94 was wrongly recorded: the Human's "no list" meant "not yet"); a list behind a button.
- **Decision:** A button that never hides opens this run's downloads, newest first, with progress and the engine's controls (the Human, 2026-11-15). It moves only with the layout, if G23 changes it. Kept in memory only, so quitting clears it.
- **Why:** Every browser has one. Kept in memory, it keeps D50 (no history).
- **Principles:** Familiarity, Minimalism.
- **Changes:** D94.
- **Changed by:** D172 (the list is a panel dropping from its button, over the page); D244 (the list is the right pane's Downloads tab, opened by the bell; the Downloads button is gone).

### D105. Pop-ups, by how much is asked for
- **Question:** How does a pop-up open?
- **Options:** As D96 had it (every pop-up a loaded lane); by how much the page asks for.
- **Decision** (the Human, 2026-11-15), only ever from a click:
  - **Dialogs** (alert, confirm, prompt, a sign-in box) show over the page that asked, never as a lane.
  - **A new page that keeps its link to its opener** (a sign-in window) opens at once, as a new lane after the opener, sharing its logins, so the sign-in isn't interrupted.
  - **Any other new page** becomes a new lane that waits, unloaded, until the user clicks it.

  Built simple and easy to reverse, to judge in use.
- **Why:** A new address is a new lane, but a process the page is in the middle of mustn't be broken. Browsers already cut a new page's link to its opener when it's opened from a link, so waiting loses those pages nothing.
- **Principles:** Familiarity, Simplicity.
- **Changes:** D96.
- **Reopen trigger:** Seen in use, it doesn't match what the Human means.

### D106. Three levels of trust, and a minimal toggle
- **Question:** How does a user relax security where it gets in the way, without facing many settings?
- **Options:** Separate per-feature settings; one trust switch with two levels; three levels, where the switch moves only between the lower two.
- **Decision:** Three levels, as the trust model now sets out (the Human, 2026-11-15). Our own interface is level 1, everything else level 3 by default, local apps included; the user's toggle moves a site between 3 and 2, and nothing can be toggled into level 1. M4 builds the toggle minimally: a shield beside the address field shows whether the focused page's site is trusted, and toggles it, by origin, remembered across restarts. In M4, level 2 only means "not blocked" (D107). The shield shows only this for now.
- **Why:** Security can get in the way of function; one switch avoids choice paralysis. The untouchable level 1 bounds the damage of trusting the wrong site.
- **Principles:** Security, Simplicity, Trust.
- **Changes:** the trust model (page content had one level).
- **Reopen trigger:** Something is moved to level 2 so often that it should be a default.

### D107. Blocking applies to untrusted sites only
- **Decision:** D102's blocking applies to level 3 only; a trusted site isn't blocked (the Human, 2026-11-15).
- **Why:** Blocking helps where there are ads, and is only overhead, or breakage, on a site the user trusts.
- **Principles:** Trust, Simplicity.
- **Changes:** D102.

### D108. One place for lifecycle triggers
- **Question:** Features that need checking at launch or on waking (the block lists first): each its own, or one place?
- **Decision:** One place in main announces launch and waking from sleep, and features register with it (the Human, 2026-11-15). Waking comes from the system (macOS's wake notification; logind on Linux, through `gio`). No timer.
- **Why:** Nothing gets left behind as features change, and every feature is equally current.
- **Principles:** Simplicity.

### D109. No pop-up banner
- **Question:** Does a blocked or waiting pop-up need a banner (D12)?
- **Decision:** No (the Human, 2026-11-15). D105 covers every case: dialogs show over the page, a sign-in window opens at once, and any other new page is a lane that waits, unloaded. Nothing is hidden from the user, so there's nothing for a banner to announce.
- **Why:** A banner was only needed while pop-ups could be refused or hidden.
- **Principles:** Minimalism, Simplicity.
- **Changes:** D12. The banner comes off M5.

### D110. The block-list converter (rewritten: our own)
- **Question:** What turns EasyList and EasyPrivacy into WebKit's content rules?
- **Options:** As first recorded: (A) our own; (B) Brave's converter source (MPL-2.0) copied into our code; (C) AdGuard's SafariConverterLib (Swift); (D) older projects; (E) Brave's `adblock` crate.
- **Decision** (the Human, 2026-11-21): A, our own, replacing the Brave code taken in under B. It is built (M5 T24) and written from the lists' documented syntax and WebKit's documented rule format, not from Brave's code, and `src/blocklist.md` is under the project's licence (D161). It keeps every recorded decision about what a filter becomes:
  - from M4: D117, D119, D120, D125 (as changed), D129, D134, D146, D156;
  - from M5: D162, D163;
  - the Human's rulings of 2026-11-19 and 20:
    - every exception naming documents is placed after the page blocks (Q5);
    - pop-up rules are converted through WebKit's pop-up type (Q6);
    - `$domain=` is an anchored top-page condition (Q46);
    - element hiding applies (T21 part A);
    - the skips that existed only because Brave skips them are converted where WebKit can (part B).

  The Agent's readings of the lists' syntax for the test writer (2026-11-21, by the Human's standing rules, vetoable) are in the rulings log.
- **Why:** Brave's code led the work astray more than once: rules were skipped because Brave skips them, not because WebKit can't run them (the Brave principle, below). EasyList and EasyPrivacy are written to be converted, and WebKit's rules are documented, so the converter needs only what WebKit and the two lists need. It also removes the one file under another licence. Over C: still no Swift toolchain.
- **Principles:** Simplicity, Trust; the Brave principle.
- **Changes:** D110 as first recorded (B); D102, which named Brave's crate.
- **Reopen trigger:** Not recorded.

### D111. The trust file
- **Question:** How are trusted sites kept (D106)?
- **Decision** (the Human, 2026-11-15, from the T9 test writer's proposals):
  - `trust.toml` beside `navigator.toml`: `version = 1` and `trusted = ["https://example.com", …]`, one origin each, written the URL standard's way (lower case, punycode host, default port left out).
  - An entry that is an origin written another way (capitals, a trailing slash, the default port, a Unicode host) or repeated is tidied quietly into the standard form. A file that isn't TOML, has an unknown version, or holds an entry that isn't an origin at all is damaged and set aside, as D31 does.
  - Only http and https pages have an origin, so only they get a shield.
  - No file until something is trusted: a missing file means nothing is trusted, which is the default.
  - The shield's click message names no site; the browser trusts the focused page's origin.
- **Why:** A small file of its own keeps trust apart from the navigator. Tidying forgives hand edits that are clearly meant; a file that can't be read as origins is set aside rather than guessed at. A bar that can't name a site can't be made to trust the wrong one.
- **Principles:** Security, Simplicity, Trust.

### D112. When the system has no Downloads folder
- **Question:** Where does a download go when the system names no Downloads folder, or names one that doesn't exist (D94)?
- **Options:** (A) As wry does: the folder the browser was started from. (B) Create `~/Downloads` and save there.
- **Decision:** B (the Human, 2026-11-15).
- **Why:** A download always lands where the user looks for downloads, as in other browsers; the starting folder is an accident of how the browser was launched.
- **Principles:** Familiarity.
- **Changes:** D94.

### D113. A page that closes itself, and a cancelled download's file
- **Decisions** (the Human, 2026-11-15):
  - **A page goes when its window goes,** however it closes: by the user, or by the page itself (`window.close()`, as a sign-in window does after handing back its result). Its part of the lane goes as if the user had closed it: a page alone in its lane takes the lane with it; a page in a pair leaves the other page, unpaired.
  - **A cancelled download's partial file** is left as WebKit leaves it, until decided otherwise.
- **Why:** Familiarity for M4–M6 (the Human): behave as browsers do, and as the engine does.
- **Principles:** Familiarity.
- **Changes:** D105 (what a self-closing pop-up leaves).

### D114. Dialogs follow the engine (changed on Linux)
- **Decision** (the Human, 2026-11-15): D105's "only ever from a click" is for new pages. Dialogs (alert, confirm, prompt, a sign-in box) show as WebKit shows them, with or without a click, as in every browser. **Changed** (the Human, 2026-11-19, Q20, provisional, built in M5): on Linux the browser draws them itself inside the page's view, as on macOS (D152), with GTK's standard widgets, because WebKitGTK gives a host no public way to take its own box down, so a navigation the user starts couldn't end the page's dialog (D159).
- **Why:** Nothing in the niche justifies differing from every other browser in when dialogs show. Where they are drawn: one rule on both systems, with no private names, over reaching WebKit's private widget (the probe that worked, kept only as a stopgap) or accepting the wait.
- **Principles:** Familiarity applied to the engine (when); Simplicity (one rule on both systems; made against Familiarity applied to the engine for who draws them).
- **Changes:** D105.
- **Changed by:** D186 (in M6 the dialogs become one page of ours on both systems).

### D115. Signing up for lifecycle checks is not a trigger
- **Decision** (the Human, 2026-11-15): A feature that registers a check with D108's place gets it run at the next trigger (launch or waking), never because it registered.
- **Why:** Registering adds to the list; only launch and waking run the list.
- **Principles:** Simplicity.
- **Changes:** D108.

### D116. Main gets unit tests of its own
- **Question:** Main's lifecycle registry (D108) is main's job, but D62 has main tested only by the integration suite. Where does it go?
- **Options:** (A) In main, with its own unit-test file, `src/main.tests.md`. (B) In the library, with main only wiring it to the system's wake signal. (C) In main, tested only by the suite.
- **Decision:** A (the Human, 2026-11-15). Code goes where its job is; main may have unit tests for pieces that can be tested on their own. The integration suite still tests main's wiring.
- **Why:** Over B, the code sits with what uses it. Over C, a mistake shows in the fast `cargo test` rather than only in the slow suite.
- **Principles:** Simplicity.
- **Changes:** D62 (main is no longer tested only by the suite).

### D117. The converter's `$badfilter` matches exactly
- **Question:** Brave's converter gives each filter a hashed identity in which `$domain=a.com` and `$domain=~a.com` collide, so a `$badfilter` of one cancels the other. Copy that, or match by exact identity?
- **Decision:** Exact identity, recorded as a known difference from Brave (the Human, 2026-11-15).
- **Why:** A filter cancels only the filter it names. Today's lists give the same rules either way.
- **Principles:** Simplicity.
- **Changes:** D110.

### D118. New opens a launcher
- **Question:** What does New open (D98)?
- **Options:** (A) An empty page with a Terminal button in the bar. (B) A small view of ours over the empty page. (C) A launcher: our own screen in the new lane from which the user picks what to open, as Jupyter's launcher does.
- **Decision:** C (the Human, 2026-11-15). For M4 the launcher holds a Terminal button and takes dropped files, which open there (D97). It has no address field: the bar's address field already turns the lane into the page typed. The cursor starts in the bar's address field, so typing needs no click. Nothing turns a page into a terminal: choosing makes that thing in the lane. More choices (opening a file, other kinds) are for later milestones.
- **Why:** One place to start anything, familiar from Jupyter and new-tab pages, with no button in the bar that comes and goes. A file dropped on the launcher reaches the browser as a path through the native drop, never the page, so our own view needs no exception to the drop guard.
- **Principles:** Familiarity, Minimalism.
- **Changes:** D98.
- **Changed by:** D205 (the launcher's cards).

### D119. The converter skips self-contradicting filters
- **Decision:** A filter that can match nothing (for example `$third-party,~third-party`) is skipped, a known difference from Brave, which turns it into a rule blocking every load (the Human, 2026-11-15).
- **Why:** Fix causes (D86): a filter that should match nothing mustn't block everything.
- **Principles:** Simplicity.
- **Changes:** D110.

### D120. A rule set WebKit refuses
- **Question:** WebKit compiles a rule set all or nothing, so one hostile line (a site name with regex characters, an empty `unless-domain`) or an empty list can switch blocking off.
- **Decision:** Both (the Human, 2026-11-15): (A) the converter skips filters whose site names WebKit can't compile, a known difference from Brave; (B) the browser keeps the last rule set WebKit accepted and uses a new one only once it compiles.
- **Why:** A fixes the cause known today; B keeps blocking on for causes not yet known.
- **Principles:** Security, Simplicity.
- **Changes:** D103, D110.

### D121. The shield never hides
- **Question:** D106 and D111 give a terminal, the launcher and our own views no shield. Does the shield hide there?
- **Decision:** No (the Human, 2026-11-15). The shield is always in the bar; with no site to trust it is greyed out and can't be clicked.
- **Why:** The Human's rule: buttons in our interface don't appear and disappear.
- **Principles:** Familiarity, Simplicity.
- **Changes:** D106, D111.

### D122. Clipboard writes follow the engine's user activation
- **Question:** T6 found that WebKit lets a page write to the clipboard during a key press too, not only a click (D95).
- **Options:** (A) Only during the user's own action, as the web standard defines it (user activation), following the engine. (B) A click or a key press. (C) Clicks only, with code of ours blocking the rest.
- **Decision:** A (the Human, 2026-11-15).
- **Why:** Follow the engine. The standard's list is the engine's, so no list of our own is needed.
- **Principles:** Familiarity applied to the engine.
- **Changes:** D95.

### D123. A download's name is always a plain file name
- **Question:** wry joins the site's suggested name to the Downloads folder, so a name of `..` saves the file in the folder above (found by T2).
- **Decision:** Every download is saved in the Downloads folder (the Human, 2026-11-15). A suggested name that isn't a plain file name (`.`, `..`, empty) is replaced by `download`, numbered as clashes are. The wry bug goes on the list of reports for third-party projects.
- **Why:** Where a download lands mustn't be up to the site.
- **Principles:** Security, Familiarity.
- **Changes:** D94.

### D124. One place for what sits in front of wry's delegates
- **Question:** On macOS wry is the web view's only delegate and keeps some of WebKit's calls to itself: a page closing itself (T3) and a download's progress, pause, resume and cancel (T2).
- **Decision:** One piece of our own macOS code sits in front of wry's delegate, handles those calls, and passes every other call on to wry (the Human, 2026-11-15). Everything we need to take from wry goes there.
- **Why:** One place to look, to verify on the Mac, and to drop when wry offers the calls itself.
- **Principles:** Simplicity.
- **Reopen trigger:** wry exposes these calls.

### D125. "Any address" for a filter with no pattern (rewritten)
- **Decision:** A pattern that is empty once `*` and a trailing `^` are dropped (`^$image`, `*^`, `^*`) is written as "any address", as for an empty pattern, instead of an empty url-filter, which makes WebKit refuse the whole rule set (the Human, 2026-11-15). **Changed** (the Human, 2026-11-22, option C): "any address" is `^wss?://` for the WebSocket type and `^https?://` for every other type, written as two rules when a filter names both.
- **Why:** Keeps the filter's meaning (D86) and keeps blocking on. C keeps a WebSocket filter from matching every web address and a web filter from missing WebSockets. A probe found WebKitGTK 2.52.6 applies rules to `blob:` loads and not to `data:` loads.
- **Principles:** Simplicity; the Brave principle.
- **Changes:** D110, D120.

### D126. New pages: the link decides, and a lane opened in the background waits
- **Question:** Neither engine says, when a new page is created, whether it keeps its link to its opener, so D105's rule can't be built as written (T3's stop).
- **Decision** (the Human, 2026-11-15):
  - **A left click does what the link or page asks:** load in the same lane, or open a new page as a new lane, shown at once. A page opened by script (a sign-in window) is one of these.
  - **The user can choose instead,** from the right-click menu: open the link in a new lane without going to it.
  - **Any new lane the user isn't taken to waits, unloaded, until the user selects it,** however it came about: the user's choice, or a page opening one in the background.
- **What a link opened behind opens** (the Human, 2026-12-05 06:47, D88 as changed): exactly what a left click would open in the page's place, a local page's `file:` link and a Markdown or table file included, judged by the same rules.
- **Why:** The user decides how a link opens, as in every browser, and the page can still ask. A lane the user didn't go to costs nothing until they do. Every page-opened window is created at once, so a sign-in window keeps its opener on both platforms without the engine having to say.
- **Principles:** Familiarity, Minimalism.
- **Changes:** D105.

### D127. Pointer anchoring: what's under the pointer stays still
- **Question:** Pages that load in parts move what the user is about to click, sometimes on purpose so the click lands on an ad. How is it stopped?
- **Options:** (A) WebKit's own scroll anchoring: experimental, so untrusted; on macOS reachable only through Apple's private interface; and it anchors to what WebKit picks, not to the pointer. (B) Our own: while the pointer is over an element, content added or resized above it scrolls the page by the same amount, so the element doesn't move on screen.
- **Decision:** B (the Human, 2026-11-15), built now, not deferred; the Human may make it a headline feature. It is a small script of ours run in every page in the engine's isolated world (WebKitGTK's script world, WebKit's content world on macOS): it reads the page's layout and scrolls, the page can't see or reach it, and it has no channel to the browser.
- **Why:** A general fix for "what you clicked isn't what you saw" on pages. Over A: nothing experimental or private, and it anchors to what the user is pointing at.
- **Principles:** Security, Familiarity (made against it: no browser does this yet).
- **Changes:** D7 (a narrow exception: our script in untrusted pages, isolated, with no bridge).
- **Changed by:** D158 (rewritten: held over what you'd click, beside our own scroll anchoring); D184 (the widget guard's channel, an exception to "no channel to the browser").
- **Changed by:** D210 (what's underneath a floating box is held).

### D128. An interrupted download
- **Question:** WebKitGTK reports a download whose connection was cut as finished, so the list showed "Finished, 20 KB of 100 KB" (found by T2).
- **Decision** (the Human, 2026-11-15): a download that ends with fewer bytes than the site promised is never shown finished. Where the engine can resume it (WebKit on macOS gives resume data) it shows as paused, with Resume; otherwise as failed.
- **Why:** "Finished" for half a file misleads; "cancelled" is what the user does.
- **Principles:** Familiarity.
- **Changes:** D101, D104.

### D129. The converter skips a filter with a NUL character
- **Decision:** A filter containing U+0000 anywhere is skipped, a known difference from Brave (the Human, 2026-11-15). WebKit cuts a pattern off at a NUL and refuses the whole rule set.
- **Why:** As D120: one hostile line mustn't switch blocking off.
- **Principles:** Security, Simplicity.
- **Changes:** D120.

### D130. The shield's look, and a click just after a change
- **Decisions** (the Human, 2026-11-15):
  - **No colour.** The shield is filled when blocking is on (the site is untrusted, the default) and empty when the site is trusted, as Brave's shield is lit when its protection is on. Greyed out when there's nothing to trust (D121).
  - **A click just after a change can't trust.** For 500 ms after any change to what the address field shows, the shield is greyed and a click can't trust the site. Untrusting is never held back, since it only adds protection.
  - **No timer of ours:** the browser compares the clock when the click arrives; the bar's stylesheet fades the shield back in over the same 500 ms, run by the engine.
- **Why:** What you clicked must be what you saw. A click about 200–300 ms after a change was already on its way before you could see it; 500 ms covers it with room to spare. A page that keeps changing its address can only stop itself being trusted.
- **Principles:** Security, Minimalism.
- **Changes:** D106, D111 (the click message still names no site).
- **Changed by:** D140 (only changes the user didn't make start the hold; the user's own clicks and typing don't).

### D131. Every button left of the address field; the shield inside it
- **Decision** (the Human, 2026-11-15): all of the bar's buttons sit left of the address field, none to its right. The shield sits inside the address field at its left end, next to the address it belongs to.
- **Why:** One side for every control; the shield inside the field ties it to the address. Brave puts its shield at the right, among its right-hand buttons; we have none there.
- **Principles:** Minimalism, Familiarity.
- **Changes:** D13 (the bar's layout), D106.
- **Replaced by:** D171.

### D132. Scroll anchoring: what stays still
- **Decision** (the Human, 2026-11-15), refining D127 by the rule "if the mouse isn't moving, neither is the thing it's on":
  - **Anything under the pointer counts,** clickable or not.
  - **In a scrolling panel,** the thing stays still on screen whichever scrolled: content changing above it inside the panel scrolls the panel; content changing above the panel scrolls the page.
  - **An embedded frame** is one thing on its page, so the frame stays still; what moves inside someone else's embedded page is left for later.
  - **The thing under the pointer removed:** open (the container-holding proposal was judged too complicated).
- **Principles:** Simplicity.
- **Changes:** D127.

### D133. The local-network guard stays
- **Question:** The guard (D60) covers what two EasyPrivacy filters do and much more. Is it overprotective; could EasyPrivacy make the call instead?
- **Decision:** Keep the guard (the Human, 2026-11-15). The two EasyPrivacy filters stay skipped (D120).
- **Why:** EasyPrivacy is a privacy list covering two addresses, missing until the lists download, lifted on trusted sites, and can change any day; the guard covers the whole local network. Browsers are moving the same way. Letting a trusted site reach the local network is an idea for when level 2 gains more powers.
- **Principles:** Security.

### D134. Nothing skipped from a list for a bad exception name
- **Decision** (the Human, 2026-11-15): a site name WebKit can't read in a filter's exception list (`unless-domain`, from `~name`) is dropped from that list and the filter is kept, so nothing is skipped from EasyPrivacy for it. In an "only on these sites" list (`if-domain`), D120 still skips the filter, since dropping a name there would widen it.
- **Why:** Nothing is skipped from the lists. For the two EasyPrivacy filters this restores, WebKit can't match `[::1]` or `[::]` anyway, so they behave as WebKit does with Brave's rules; Brave's own engine does exempt those addresses, so a page served from `[::1]` loading from `0.0.0.0` is blocked here and not in Brave, a case left as it is (the Human, 2026-11-15).
- **Principles:** Simplicity.
- **Changes:** D120.

### D135. A click lands only on what was under the still pointer
- **Decision** (the Human, 2026-11-15): the browser remembers what was under the pointer when it last moved. A click that lands on something different (the anchored thing was removed or replaced) is ignored; any movement of the pointer re-learns what's under it. No timer.
- **Why:** Defeats the swap of a button for an ad directly, with one rule, and costs at most one extra click after a legitimate change.
- **Principles:** Security, Simplicity.
- **Changes:** D127, D132.

### D136. Over-long download names are shortened
- **Decision** (the Human, 2026-11-15): a suggested name too long for the file system (over 255 bytes) keeps its extension; the part before it is shortened at a whole character and marked with "…", so the name fits.
- **Why:** As other browsers do; a blind crop can split a character or lose the extension.
- **Principles:** Familiarity.
- **Changes:** D123.

### D137. Block rules compile in a helper process
- **Question:** One very long or complex list line can make WebKit's rule compiler use gigabytes of memory, hang, or crash, and the compile runs inside the browser's own process (found reviewing T7).
- **Options:** (A) Skip lines over a fixed length. (B) Compile new rules in a short-lived helper process of the browser's own; if it crashes, runs out of memory or is refused, keep the last rules WebKit accepted (D120 B). (C) B, and then halve the list to find and skip the line at fault. (D) Report it to WebKit.
- **Decision:** B (the Human, 2026-11-15). Not reported to WebKit: a fix there is a class of fixes in new code, not a simple bug fix.
- **Why:** Nothing arbitrary and nothing skipped up front; any way WebKit's compile fails leaves the browser running with the rules it had. Real lists have no such lines (the longest today is 6,503 characters). C can follow if a real list ever triggers it.
- **Principles:** Security, Simplicity.
- **Changes:** D120.

### D138. Reading the steady clock is allowed
- **Question:** The shield's hold (D130) compares two moments. `tests/no_timers.rs` banned the steady clock (`Instant`, `Duration`, `elapsed`), so the hold used the wall clock, which jumps when the system sets its time.
- **Decision:** Reading the steady clock to compare two moments is allowed; anything that waits on a clock stays banned (the Human, 2026-11-15: "I never prohibited it").
- **Why:** D57 bans waiting, not knowing the time. The steady clock never jumps.
- **Principles:** Simplicity.
- **Changes:** D57's source check.

### D139. The easy wins go in M5
- **Decision** (the Human, 2026-11-15): find in page, zoom and printing, all WebKit's own, go in M5 with the keyboard shortcuts (G16), whose keys they need.
- **Why:** Most people expect them within a day of use; each is mostly wiring what WebKit already does. M5 had become small.
- **Principles:** Familiarity.
- **Changes:** G16 (to M5).

### D140. Scroll anchoring: when you're not doing anything, nothing moves
- **Decision** (the Human, 2026-11-15): the rule is the user's own activity. While the user does nothing, what's under the pointer doesn't move and a click can't land on something swapped in. Whatever the user does (moves the pointer, scrolls, types) is the user's, and it simply happens; the browser re-learns what's under the pointer afterwards. What a page does under a still pointer (inserting, resizing, swapping, wrapping, rewriting its document) never gets a click through. The anchor is set by the same trigger as hover, the pointer stopping, with no timer: what was under the pointer when it last stopped. Something swapped in afterwards, a frame included, wasn't there when it stopped. A page that has just loaded can't know where the pointer stopped, so its first pointer report stands in for the stop (the Human, 2026-11-15; the Agent's "a freshly loaded page stays strict" was dropped).
- **Why:** One rule instead of a list of cases.
- **Principles:** Simplicity, Security.
- **Changes:** D127, D132, D135.

### D141. Notices leave the address field
- **Decision** (the Human, 2026-11-15): the address field holds only the address. The browser's notices (a refused address, pop-up, download or paste) move out of it, shown the familiar way, for example a small icon by the address that explains on click, or an error page for a refused address. Built in M5.
- **Why:** "Addresses belong in the address bar." No other browser puts messages in place of the address.
- **Principles:** Familiarity.
- **Changes:** the notices of M1–M3 (WHAT.md, "Notices"), D130 (a notice no longer changes what the field shows).
- **Changed by:** D229 (notices live in a notice pane opened by a bell).

### D142. The link menu is the engine's
- **Decision** (the Human, 2026-11-15): on both systems the right-click menu is WebKit's own (Open Link, Open Link in New Window, Download Linked File, Copy Link…), except on macOS its download items, which are ours (D160). "Open Link in New Window" makes a new lane and goes to it (D126). Opening a link in a lane that waits unloaded is left for later, with the shortcuts' background-open clicks (G16).
- **Why:** Follow the engine; its menu already holds what's needed.
- **Principles:** Familiarity applied to the engine, Minimalism.
- **Changes:** D126 (the right-click choice).
- **Changed by:** D160.

### D143. Drops on the launcher, and files withheld from pages on Linux
- **Decisions** (the Human, 2026-11-15, and the standing rule "follow the engine, except for the niche"):
  - **Several files dropped on the launcher:** the first opens in the launcher's lane; each of the others opens in a new lane of its own, after it.
  - **A link or an address dropped on the launcher** opens there, as on an empty tab; **a folder** opens as WebKit shows it.
  - **On Linux, WebKitGTK never gives a web page a dropped file** (`DataTransfer::allowsFileAccess()` is false off Apple's platforms, deliberately; webkit.org/b/271957). Followed as the engine's; a page that takes drops gets dropped files on macOS only.
- **Principles:** Familiarity applied to the engine.
- **Changes:** D97, D118.

### D144. A drop on a page works only on a drop element
- **Question:** D97: a drop on a page works only where the page takes it. WebKit itself navigates a page to a link dropped elsewhere on it, and neither engine marks a navigation as made by a drop (T4's named stop).
- **Options:** (A) When our drop handling sees a drop on a page that the page didn't take, refuse that page's next navigation if it is to exactly the dropped address. (B) Accept WebKit's behaviour as a known gap.
- **Decision:** A (the Human, 2026-11-15), keeping D97: drag and drop on a viewer works only on a drop element; the launcher is one.
- **Why:** The Human's rule is explicit. Matching the exact dropped address refuses only that navigation, without guessing about others.
- **Principles:** Security, Simplicity.
- **Changes:** none; keeps D97 (an earlier draft of this entry followed the engine instead, against the rule).

### D145. When the lists outgrow WebKit's limit
- **Question:** WebKit refuses a rule set of more than 150,000 rules; today's lists give about 131,700. What does the user see if they outgrow it?
- **Options:** (A) Keep the last rule set WebKit accepted, silently. (B) The same, with a notice that the lists couldn't be updated. (C) Load as many rules as fit and drop the rest.
- **Decision:** B (the Human, 2026-11-15). The notice is shown the D141 way, not in the address field.
- **Why:** Protection stays on, and the user knows it's stale.
- **Principles:** Familiarity, Security.
- **Changes:** D120.

### D146. A separator in the middle of a filter means a separator
- **Decision** (the Human, 2026-11-15): `^` inside a pattern is written as WebKit's "any separator character" (anything but a letter, digit or `_-.%`), not as a literal caret, a known difference from Brave, whose converter keeps the caret so 73 EasyList and 306 EasyPrivacy filters never match. Reported to Brave.
- **Why:** What the lists mean; fixes the cause (D86).
- **Principles:** Simplicity.
- **Changes:** D110.

### D147. A page can't hand the launcher a local file
- **Decision** (the Human, 2026-11-15): a link dragged from a web page onto the launcher (or the bar, D194) may not be a `file:`, `data:` or `blob:` address; it is refused (`blob:` added by the Human the same day). Drops from outside the browser (a file manager) and typed addresses are unaffected.
- **Scope: drags only** (the Human, 2026-12-05 06:47). A link the user opens behind (D126, D166) is the user's own act, not the page handing a file: it opens behind what a click would open in place, under D88's rule for links. Until then a local page's `file:` link opened behind was refused as one of these. A `data:`, `blob:` or `javascript:` link opened behind is still refused.
- **Scope: the launcher and the bar** (the Human, 2026-12-11 21:01). A `file:` link dragged onto a terminal becomes its quoted path at the prompt (D221, D265): typed, never opened or run until the user presses Return.
- **Why:** A page mustn't steer the user into opening their own files, or content it made, with a typed address's standing. Browsers strip `file:` links from a page's drags for the same reason.
- **Principles:** Security, Familiarity.
- **Changes:** D143. **Changed by:** D88 (its scope, 2026-12-05).

### D148. Drops reach the dimmed half of a pair
- **Decision** (the Human, 2026-11-15): the dimming over the unfocused half of a pair lets drops through, so a drop on either half reaches that half and follows the same rules (D144, D147).
- **Why:** As in browsers' split views; the dimming shows focus, it isn't a wall (found by T4, B42).
- **Principles:** Familiarity.
- **Changes:** D144.

### D149. A page change that changes trust never unblocks an untrusted page
- **Question:** Going between an untrusted and a trusted site in the same lane, when do the blocking rules switch? Found building T10: at the response, the old untrusted page is briefly unblocked; WebKitGTK can't stop the old page at the response without losing the new load, nor tell a page's navigation from a frame's when it starts.
- **Options:** (A) End the old page, set the rules, load the new page, before anything is requested, for every navigation. (A, narrowed) The same for typed addresses and saved lanes; links, scripts, back/forward, redirects and form submissions switch when the new page commits. (B) Re-request a page that crosses trust levels. (C) Switch at the response. (D) A web-process extension to tell page from frame.
- **Decision:** A, narrowed (the Human, 2026-11-16): "I'd rather not trust a trusted site than trust an untrusted one, even for a couple of milliseconds." No automatic retry: if a trusted site reached by a link looks broken, the user reloads.
- **Why:** An untrusted page is never unblocked. A is impossible on WebKitGTK; B re-sends requests and breaks one-time links; C unblocks the old page; D puts new code where untrusted pages run, and Linux only. The browser can't know what the rules blocked, so a retry would mean a reload, which is the user's to make.
- **Principles:** Security, Simplicity.
- **Changes:** D107.

### D150. When the lists are checked
- **Decision** (the Human, 2026-11-16): a list whose header states an expiry is checked once that expiry has passed, taking the stated value as it is; a list with no readable expiry is checked at every trigger. The time of the last check is stored. Besides launch and waking (D108), every page load compares the clock with the lists' expiry; a request goes out only when a list has expired.
- **Why:** No code of ours bending a list's own expiry. The page-load glance closes the case of a browser running for days without sleep or relaunch, with no timer and no more network use than the expiry allows.
- **Principles:** Simplicity.
- **Changes:** D103, D108.

### D151. Pages tied by an opener share one blocking setting
- **Question:** A page opened from another page shares its opener's web process (Linux) and rule set (macOS), so it can keep its opener (D126). T10's blocking by trust (D149) ended the old page by ending its process, and set rules per page, which a shared process or rule set breaks (the M4 merge stop).
- **Options:** For a new page's blocking: rules of its own; its opener's trust; one setting for pages tied by an opener, on unless all are trusted; cut the tie to the opener. For ending the old page before the rules lift: ending its process; loading a blank page first; not ending it, and lifting the rules only once the new page has arrived.
- **Decision** (the Human, 2026-11-16, 2026-11-17): Pages tied by an opener share one blocking setting: blocking is on unless every one of them is trusted. For every page change of every kind (typed, a saved lane, a link, a script, back and forward, a redirect), blocking goes on at once and comes off only when the new page has arrived (its commit); no page is ended first and no blank page is loaded. No automatic retry: a trusted page whose first requests were blocked in that instant is fixed by Reload.
- **Why:** An untrusted page is never trusted, sign-in windows keep their opener, and one rule covers every page change on both systems. Rules of its own were the first ruling, but WebKitGTK applies the opener's rules to a page it opened whatever rule set that page is given (`blocklists-popups` at `m4/merge` 9417d2b). Sharing the opener's trust would unblock an ad page opened from a trusted site; cutting the tie breaks sign-in windows; ending a process would end the other page too. A blank page first was the second ruling; four review rounds each found another way its load could go wrong (a stray finish, a failure, Stop or Back, "Stay on Page", a late event from the stopped load), all from steering one extra load. The cost: a trusted page's first requests can be blocked in the instant between its commit and the browser hearing of it.
- **Principles:** Simplicity.
- **Changes:** D149.

### D152. Dialogs are drawn inside the page's view (rewritten)
- **Question:** On macOS, WebKit leaves alert, confirm, prompt and the HTTP sign-in box to the app, and wry draws none, so D114's "as WebKit shows them" shows nothing there (B49).
- **Options:** Show nothing (WebKit's macOS default); the system's standard dialog boxes (NSAlert), which block the whole browser and can show a hidden lane's dialog over another page; a hidden lane's dialog held until the lane is shown; drawn inside the page's own view, as WebKitGTK does.
- **Decision** (the Human, 2026-11-16, 2026-11-17): the browser draws all four inside the page's own view. The dialog belongs to its page, and the rest of the browser stays usable. Since Q20 (D114, changed) this is the rule on Linux too.
- **Sign-ins kept** (the Human, 2026-11-19, T18; 2026-11-21, F5; 2026-11-23, R1):
  - A name and password typed in a sign-in box are kept in memory, never written, and answer the next request for the same protection space with no box.
  - Trusted ones last until quit, in any trusted view, as Safari keeps one entered without "Remember". Clear cookies forgets them.
  - Untrusted ones last only as long as their page's store (D182).
  - Trusted and untrusted sign-ins are kept apart (Q24, the Agent's default, by D154's separation).
  - Within one view WebKit itself also sends a kept sign-in to the signed-in page's folder and below, whatever the realm. This is WebKit's own, and kept (F5, ruled B).
- **Why:** D114 decided dialogs follow the engine. Where the engine on macOS draws nothing, the engine's own behaviour on Linux is the one to follow, and it makes the two systems alike. A standard dialog box blocked every lane and could appear over another site's page, and showing nothing breaks pages silently. A password used once and dropped would be asked for at every protected request.
- **Principles:** Familiarity applied to the engine.
- **Changes:** D114.
- **Changed by:** D164 (the text's cap and breaks), D182 (untrusted sign-ins), D186 (one shared page in M6).

### D153. One round of list checks at a time
- **Question:** A trigger (launch, waking, a page load) can come while a round of list checks is under way, for example while a changed list compiles (D137). Launch and waking ended a running compile and started again; a page load didn't (T11's stop).
- **Options:** Keep that difference; no trigger ends a round; every trigger ends it and starts again.
- **Decision** (the Human, 2026-11-16): One round at a time. A trigger that comes while a round is under way does nothing, whatever the trigger.
- **Why:** One rule, and every round finishes. Ending the round at every trigger could keep the new lists from ever taking over while the user browses. What it gives up: a compile that hung (never seen; a WebKit fault) keeps the last good set in force until the browser quits.
- **Principles:** Simplicity.
- **Changes:** D137, D150.

### D154. Trust is one switch for the open web
- **Question:** How blocking follows trust without a rule changing inside a living view. Per-page designs raced (four review rounds of D151's blank page) or blocked trusted pages (the measurement at `m4/merge` b0715ea: a typed trusted page after an untrusted one lost all its load-time listed requests in 20 of 20 trials, and after Reload in 19 of 20).
- **Options:** Trust per page (D107, D149, D151); trusted and untrusted lanes in the pane, each view's trust fixed for its life; one switch for the whole open web.
- **Decision** (the Human, 2026-11-17): Trust is one switch for the whole open web (levels 2 and 3). Each web page's view takes its rules from the switch once, when it is made. Flipping the switch ends every web page: the pages on screen load again at once, and every other lane waits unloaded until it is selected. The browser always starts untrusted. The shield changes only when the user clicks it, so it has no hold (D130, D140) and is never greyed (D121's rule that buttons don't appear or disappear). Our own views (level 1) and the local-network guard (D133) are unchanged. One change inside a living view is allowed (the Human, 2026-11-17, after T17's review): when a newer set of lists comes into force, it is swapped into every living untrusted view, the new set added before the old is removed, so blocking never lifts; a view opened before the first set (first launch) becomes blocked from its next request.
- **Why:** No trust change ever happens inside a living view, so the races and their machinery go; it is the same on all three systems, WebView2 included (G27). Lanes by trust would be built on the same base, so the switch is built first and judged in use. Trust per page beat it on keeping a memory per site; lanes by trust on that too, at two to three times the work and with a redirect question unchecked.
- **Principles:** Simplicity.
- **Reopen if:** In use, one switch is too coarse; lanes by trust is then the next step.
- **Changes:** D107, D111, D130, D140, D149, D151; D103's swap "for the next page load" stands for living untrusted views.
- **Changed by:** D167 and D182 (what the switch governs besides blocking), D195 (a flip ends each page in the engine before its view is dropped).
- **Changed by:** D227 (trust at launch is a setting, defaulting to as it was at quit).

### D155. The minimum macOS is 13
- **Question:** Which macOS versions the browser supports; the code already needed 11.3 (`WKDownload`) and kept workarounds below 13 (the M4 code review, WR-P4).
- **Options:** 11.3 (today); 12.3; 13.
- **Decision** (the Human, 2026-11-17): macOS 13 (Ventura) at least.
- **Why:** It drops the one use of a setting wry calls private API (full screen below 12.3), three checks for features missing before 13, and the accepted gap B33. 13 is three years old; new browsers commonly support only recent versions.
- **Principles:** Simplicity.

### D156. A `$document` filter blocks the page itself
- **Question:** EasyList's `$document` filters (566 today, mostly scam and pop-under sites) convert, as Brave converts them, to a rule with an empty type list, which by D119's premise blocks everything those sites load except the page itself, the reverse of what the filter means (the M4 code review, CA-P1).
- **Options:** Keep Brave's conversion; skip them; write them for documents, placed so the first-party document exception doesn't undo them.
- **Decision** (the Human, 2026-11-17): They block the page itself: while untrusted, opening a listed site shows WebKit's blocked page. First, a probe of how WebKit reads an empty type list.
- **Why:** It does what the list's authors mean, and is the only option that keeps the user off those sites. Brave's conversion opens them half-broken; skipping them gives up 565 blocks.
- **Principles:** Follow the list's meaning (D110's converter fixes).
- **Reopen if:** The probe shows WebKit reads an empty type list as no type.

### D157. One layout
- **Question:** G23: two chrome modes (a familiar top bar with tabs, or the pane holding everything) switched by a menu button.
- **Options:** Two modes; today's layout only.
- **Decision** (the Human, 2026-11-17): Today's layout only: the bar along the top and the pane of lanes at the side. G23 is closed.
- **Why:** One version to build, test and explain.
- **Principles:** Simplicity, Minimalism.

### D158. Our own anchoring: pointer anchoring and scroll anchoring (rewritten)
- **Question:** D127 holds what's under the pointer still. Engines have scroll anchoring of their own, which holds what you're reading. When the two disagree, which wins, and whose scroll anchoring is it?
- **Options:** (1) The pointer always wins. (2) The pointer wins only over something clickable. (3) The pointer wins only if it moved recently. (4) The engine's alone, with the click guard. For the reading anchor: the engine's (as first decided, 2026-11-18) or our own.
- **Decision:** 2 (the Human, 2026-11-18), with our own scroll anchoring in place of the engine's (the Human, 2026-11-19 08:05, Q1). One script of ours keeps two anchors:
  - **The pointer.** With the pointer resting on something clickable, what's under it stays still.
  - **What you're reading.** Otherwise, the element you're reading stays still, chosen as the CSS scroll-anchoring spec chooses its anchor.

  No third-party code, and no check for the engine's own anchoring. Clickable is the list the Human narrowed (Q30, 2026-11-19, and round 3, 2026-11-21): links, buttons and fields, editable regions, `label`, `summary`, media with controls, interactive ARIA roles, a `tabindex` of 0 or more, and `onclick`. A pointer cursor alone doesn't count, and frames don't. WebKit has no `overflow-anchor`, so a page can't opt out (Q31, the Agent's default, accepted for now). D127's feature is named pointer anchoring.
- **Why:** Resting on a control suggests a click, and resting on text suggests reading. The click guard (D135, D140) blocks any click after a change under the pointer, so a wrong guess costs comfort, never a misclick. Our own scroll anchoring instead of the engine's: WebKitGTK has it only as an experimental feature, off by default, and WKWebView doesn't have it, so waiting for the engines would leave both systems without it.
- **Principles:** Familiarity (the spec's anchor choice), Security, Simplicity.
- **Reopen trigger** (the Agent's draft): a page that breaks because it can't opt out (Q31: "watch for pages that break"); the engines' own scroll anchoring becoming stable on both systems.
- **Changes:** D127; CA-P4.

### D159. When a dialog ends
- **Question:** A dialog on macOS (D152) can outlive what asked for it: an alert over a page the user has left, or a sign-in box for an abandoned load. When does each end?
- **Options for page dialogs (alert, confirm, prompt):** (A) when the new page commits or the page's process ends; (B) also when a navigation starts (Reload, Back, Forward, a typed address), but not when a load fails.
- **Decision** (the Human, 2026-11-18): B. Page dialogs end when a navigation starts in their view, when a new page commits, or when the page's process ends; a failed load leaves them. A sign-in box ends with its load: at the start of another navigation, a failure, the commit, or the process end. An ended dialog is answered as cancelled, once.
- **Why:** A page's dialog holds its web process, so under A a navigation the user starts could wait behind it and the browser look stuck (only cross-site loads, in a new process, would go ahead). Safari and Chrome close a page's dialogs when you navigate away. A page that stays (its load failed, or became a download) keeps its dialogs.
- **Principles:** Familiarity.
- **Changes:** D152.

### D160. Download from the link menu on macOS
- **Question:** On macOS, WebKit's own Download Linked File (and Download Image, Download Media) start a download announced only through a private call; nobody answers it, so WebKit cancels it and the item does nothing.
- **Options:** (A) answer the private call; (D) leave the dead item; (E) replace the items with our own using public API only (iCab's documented technique); (F) remove the items.
- **Decision** (the Human, 2026-11-18): E. Our items keep WebKit's titles and places. Choosing one triggers WebKit's own "Open … in New Window" item, so WebKit asks the public new-window call with the address; we start a download of it instead, judged by the request policy (D20) like a clicked link, and followed like any download. A download item without its partner is removed, so the menu never shows a dead item.
- **Why:** A works but rests on a call Apple may change without notice and the App Store refuses. D leaves an item users would think broken. F loses a familiar item. E uses public calls and documented labels only; if WebKit renames its items, ours don't appear and nothing breaks.
- **Principles:** Familiarity, Security (no private API; the request policy holds).
- **Reopen trigger:** Apple makes the call public, or the Mac check shows the menu's request isn't of type "other".
- **Changes:** D142.

### D161. The licence
- **Question:** Under what licence is the project published?
- **Options:** MIT alone; Apache-2.0 alone; MIT OR Apache-2.0 (Rust's own custom); MPL-2.0 throughout, to match the converter taken from Brave.
- **Decision** (the Human, 2026-11-21): MIT OR Apache-2.0, at the user's choice (`LICENSE`, `LICENSE-MIT`, `LICENSE-APACHE`; `Cargo.toml`'s `license`). Since our own converter replaced Brave's (D110, T24), every file is under it, and the MPL exception has gone from `LICENSE`.
- **Why:** It is the Rust ecosystem's usual pair, so the project's code fits with the packages it uses. Apache-2.0 adds a patent grant MIT lacks, and MIT stays for compatibility with GPL-2.0 projects. MPL-2.0 throughout was needed only for one file, which has been replaced.
- **Principles:** Familiarity.
- **Closes:** G25's licence. How a binary carries the licences of the packages it includes is still to check before release (HOW's open work).
- **Reopen trigger:** Not recorded.

### D162. A redirect filter
- **Question:** A `$redirect` filter tells an ad blocker to answer a request with a stand-in resource. WebKit's rules have no redirect. What becomes of such a filter?
- **Options:** (A) skip it, as Brave does; (B) build stand-ins; (C) convert a filter that isn't `$important` as a plain block, and skip an `$important` one.
- **Decision** (the Human, 2026-11-20): C.
- **Why:** A plain block does what the filter is for, less the stand-in. An `$important` redirect overrides an exception the list made because blocking broke the site, so blocking instead would break it again. Over A: A skipped rules WebKit can run (the Brave principle). Over B: stand-ins are a feature of their own.
- **Principles:** Simplicity; the Brave principle.
- **Reopen trigger:** A site broken by a redirect filter converted to a block.

### D163. The rules in separate lists
- **Question:** WebKit caps a compiled rule list at 150,000 rules, and a list's rules apply in order, so a page exception (`$document`) or `$generichide` must undo rules from both lists. How are the rules grouped?
- **Decision** (the Human, 2026-11-20): split them into separate lists, blocking and hiding at least, and more ways if that helps. A set of lists is installed and swept as one (the record names each list).
- **Why:** Two lists of about 135,000 rules each were close to the cap. Apart, each list's exceptions undo what they must within it, which fixes `$generichide` and page exceptions.
- **Principles:** Simplicity.
- **Reopen trigger:** A list near WebKit's cap.

### D164. A dialog's words
- **Question:** A page's dialog can hold any text. GTK's text view lays out each line in one piece of work, and one unbroken 2,000-character word froze the browser for 456 ms. How much is shown, and how is it broken?
- **Options:** cap lengths 1,000 to 10,000,000 measured; line lengths 50, 100, 200; breaks at exactly the line length, or after the last space or `/`.
- **Decision** (the Human, 2026-11-21): the total stays capped at 2,000 characters (as Chromium caps it on Windows and macOS), for a dialog's message, a sign-in's realm and a prompt's default text (Q34, Q38).
  - **Breaking.** Before the words go into the view, every stretch longer than 100 characters without a line break is broken after the last space or `/` within each 100. Only where there is neither is it broken at exactly 100, on a code point, as Chromium's `ElideRectangleString` breaks a long word.
  - **The breaks are only for showing:** they aren't counted in the cap, and never put in a prompt's default text.
  - **The evidence** is `docs/measurements/measurements-m5-dialog-text.md`. macOS is still to be measured, and the smaller of the two systems' figures sets the cap.
- **Why:** Breaking long stretches fixes the freeze at its cause. 2,000 is the largest total measured under a 16 ms frame on the checks made (one prose run in ten reached 18.7 ms). Breaking at spaces and `/` keeps words and paths whole, and a code-point break keeps to what Chromium does, with no Unicode library.
- **Principles:** Familiarity, Simplicity.
- **Reopen trigger:** The Mac's measurement; a dialog that freezes below the cap.

### D165. The name
- **Question:** What is the browser called?
- **Options:** Untitled Browser (the working name); Diktyo; Neko (taken by an open-source virtual browser); Kitsune (fox names read as Firefox's kin; a fashion brand); Mako.
- **Decision** (the Human, 2026-11-22): **Mako**, at makobrowser.org. The package, binary and command are `mako-browser` (the library crate is `mako`), because Linux already has a `mako` (the Wayland notification daemon, packaged as `mako` on Arch, Gentoo and Guix). The macOS apps are `Mako.app` and `Mako Debug.app`, with bundle identifiers `org.makobrowser.mako` and `org.makobrowser.mako.debug`. The data folders are `~/Library/Application Support/org.makobrowser.mako` on macOS (a plain `Mako` could be another product's, and APFS ignores case) and `~/.local/share/mako-browser` on Linux. The logo's first draft is the wordmark drawn as a shark, in one grey (#292929).
- **Why:** The Human's choice. Not checked: trademarks.
- **Principles:** The colour rule (the logo is grey).
- **Reopen trigger:** A trademark conflict; the domain unavailable.
- **Closes:** G29.

### D166. Keyboard shortcuts (G16)
- **Question:** Browsers and terminals each have a traditional set of keys, and they overlap. Which wins, and how do the other viewers (PDF, markdown, table, the launcher) fit?
- **Options:** Ctrl+Shift for browser commands in a terminal (rejected: browsers already give Ctrl+Shift keys their own meanings, so it trades one set of clashes for another); new keys of our own; the rule below.
- **Decision** (the Human, 2026-11-22):
  - A key that exists in one place only, or means the same in both, stays what it is and acts on the active viewer (find, zoom, copy, paste, print).
  - On a clash, the active viewer wins: our own viewers (the terminal now; the markdown and table viewers when built) over the browser.
  - The web and PDF viewers and the launcher use the browser's keys. A web page may take any key except the set browsers reserve for themselves (new, close, next and previous, reopen closed; the exact list per Chrome and Safari when built).
  - The terminal gets even the reserved keys while it is active (Ctrl+W deletes a word).
  - The Option key on macOS keeps the terminal's convention (it types characters; "Option as Meta" is a possible setting).
  - Middle-click and Ctrl/⌘-click on a link keep their browser meanings (open in the background; D126: such a lane waits until shown).
  - Because the same key can do different things in different viewers, the active viewer is made obvious: an outline on it, the bar showing its kind, the pane marking its lane or half, and a caret only in it (not dimming the others, not name strips). The design is mocked up, and built as soon as it is approved.
- **Why:** Familiarity: each viewer keeps its own users' habits; pages behave as in every browser.
- **Principles:** Familiarity, Simplicity.
- **Reopen trigger:** A new viewer whose conventions clash with the browser's reserved keys; users missing a keyboard route out of a terminal on Linux.
- **Closes:** G16.
- **As built (approved by the Human, 2026-11-23; follow the engine, Familiarity):**
  - **The reserved set** is Chromium's (`IsReservedCommandOrKey`: new, close, reopen closed, next and previous tab). Safari publishes none.
  - **Linux:** Back, Forward and Home are also the browser's before the page, because WebKitGTK's scrolling swallows them otherwise (Epiphany does the same). Escape is Stop only from a page. Commands map by physical key.
  - **The Mac:** wry hands every ⌘ key to the menus first, so a page can take none of Mako's command keys. Next and Previous lane are greyed in a terminal, so ⌃Tab reaches it.
  - **Reopen closed lane** keeps 10 user-closed web pages, in memory.
  - **Opening behind:** links opened behind go after the page's lane, in click order. Ctrl/⌘+Return on a focused link opens it behind (Chrome). What opens behind is what a left click would open in place (D126 and D88, as changed 2026-12-05).
  - **Full screen:** in a page's full screen, commands that change what's shown do nothing.
  - **Home's keys:** ⇧⌘H on the Mac (Safari), Alt+Home on Linux (Firefox).
- **Reopen trigger reached:** on Linux a terminal takes every key, Ctrl+Tab included, so there is no keyboard way out of a terminal (the Agent's question, 2026-11-23; G33 in HOW).
- **Changed by:** D202 (the way out of a terminal: Ctrl+Page Up/Down on Linux, ⇧⌘] and ⇧⌘[ on the Mac).
- **Changed by:** D239 (the Markdown page's keys: ⇧⌘P / Ctrl+Shift+P, ⌘S / Ctrl+S); D246 (Quit, Ctrl+Q on Linux, joins the reserved set).

### D167. What the trust switch keeps: cookies (G28)
- **Question:** Where do trusted pages keep cookies and site data, and when are an untrusted page's new cookies cleared?
- **Options:** Clear untrusted cookies when the lane closes; when the browser quits; when the lane is flipped to trusted; at the first of the three. Trusted: our own saved store, or WebKit's own saved store.
- **Decision** (the Human, 2026-11-22): untrusted pages keep D46's store in memory, and their new cookies go at the first of: the lane closes, the browser quits, or the lane is flipped to trusted. Trusted pages use WebKit's own saved website-data store (WebKit chooses its place and format: under `~/Library/WebKit` on macOS, a folder we name on Linux).
- **Why:** Untrusted mode will be read as close to private browsing, so nothing of it outlives the session. Trusted mode is for sites you keep, so their logins stay. WebKit already stores site data; we don't write our own.
- **Principles:** Trust, Familiarity.
- **Changes:** D46 (trusted pages now keep a saved store).
- **Reopen trigger:** The secrets manager (M6).
- **Changed by:** D182 (untrusted sign-ins go as cookies do).
- **As built (approved by the Human, 2026-11-23):**
  - **What goes:** an untrusted store lives until the last view on it goes, so a pop-up whose opener's lane has closed keeps it until its own lane closes. A running download keeps what it needs of the store until it ends.
  - **Where trusted data lives:** on Linux the trusted store is `web-data` in the data folder (wry's one folder, cookies as SQLite). On macOS it is WebKit's default store, because a store by identifier needs macOS 14 (D155).
  - **Sign-ins:** trusted pages share HTTP sign-ins for the session.
- **Closes:** G28, with D168 and D182.

### D168. History while trusted
- **Question:** G28 says history is recorded while trusted. In what format?
- **Options:** WebKit's own (there is none: WebKit keeps only each view's back and forward); TOML rewritten whole; TOML appended.
- **Decision** (the Human, 2026-11-22): a TOML file, one `[[visit]]` table appended per visit, recorded only for trusted pages; nothing is rewritten.
- **Why:** Same format as `navigator.toml`; appending keeps a growing history cheap (an appended array of tables is valid TOML).
- **Principles:** Simplicity, Familiarity.
- **Changes:** D50 (the browser now keeps a history, trusted pages only).
- **The file (approved by the Human, 2026-11-23).** It freezes a format.
  - **Layout:** `history.toml` begins with `version = 1`, then one `[[visit]]` table per visit: `url`, `title` (the first non-empty one), and `time`, a TOML date-time in UTC to the second.
  - **What is a visit:** only `http`, `https` and `file` pages are recorded. Fragments and `pushState` aren't visits; reloads and Back/Forward are. The switch at the commit decides.
  - **Writing it:** a visit is written at its first title, its view's end, its page's next commit or quit. Titles and addresses are bounded as the lanes bound them (the review's fix, 2026-11-23).
  - **Reading and clearing it:** the file is checked strictly at launch, and set aside if damaged. Clear history deletes it, and its damaged copies.
- **Closes:** G28, with D167.

### D169. Home
- **Question:** What does the Home button do, and what is home?
- **Decision** (the Human, 2026-11-22): Home turns the active viewer into home. Home defaults to the launcher, and can be set to any valid address in the menu (one of the settings).
- **Principles:** Familiarity.

### D170. Favicons
- **Question:** Where do pills' icons come from, and where are they kept?
- **Options (macOS):** (A) WebKit's private icon hook, as Safari; (B1) our own request; (B2) WebKit's public download call on the page's own view; (C) none.
- **Options (macOS), after the probe:** (B3) a hidden view per trust mode, sharing the page's store and block lists, loads a page holding only the icon as an image, and its snapshot is the icon.
- **Decision** (the Human, 2026-11-22): Linux uses WebKitGTK's favicon database. macOS: first B2, subject to a Mac probe that the block lists and trust apply to it. The probe (M5 part 2 T0, 2026-11-22, on the Human's Mac) found that WebKit's download call isn't judged by the view's block lists (a blocked icon was fetched; the same rule stopped the page's own image), though it carries the view's cookies, and that it always writes a file. Then B3 (the Human, 2026-11-22): in the probe the blocked icon was never asked for, the allowed one was asked for with the page's cookies, and the snapshot came back in memory. WebKit on macOS fetches no icon by itself, so the icon's address is read from the page's `<link rel=icon>`, else `/favicon.ico`. Trusted pages' icons are kept on disk; untrusted pages' icons in memory only, cleared with untrusted cookies, and never written to the trusted cache.
- **Why:** A: no private API (D160, D155, Q1). B2 escapes the block lists and writes to disk; B1 would rebuild the blocking ourselves; B3 is public, lets WebKit judge the icon as it judges the page's images (Trust), and keeps untrusted icons in memory, at the cost of one hidden view per trust mode. Untrusted icons on disk would be a history (G28) and a known tracking vector (favicon-cache supercookies, NDSS 2021).
- **Principles:** Familiarity, Trust.
- **As built (approved by the Human, 2026-11-23):**
  - **macOS:** one hidden view per page, not per trust mode, released after its snapshot, so each untrusted page keeps its own store (D167). The snapshot is drawn on the pane's background, since transparency would need a private setting (D160).
  - **Linux:** untrusted icons are kept in memory by pointing WebKitGTK's database at a folder that can't exist.
  - **Clearing:** Clear history also deletes the kept trusted icons, because they reveal visited sites (Chrome drops favicons with history).
  - **Known limit:** a trusted page opened offline loses its kept icon.
- **Changed by:** D280 (the Human, 2026-12-19: lanes show no page icons, and Mako fetches and keeps none; the icon sources and stores above are gone).

### D171. The bar's layout (changes D131)
- **Question:** Which side of the address field do the buttons go on?
- **Decision** (the Human, 2026-11-22, after the mockup): New, back, forward and reload stay left; the shield and Downloads sit right of the field, the shield first. The shield leaves the field.
- **Why:** Familiarity: every browser puts Downloads right of the address. The shield is the one trust switch (D154), not a setting of the address in the field, so inside the field it read as per-site; browser-wide toggles sit right of the address in other browsers.
- **Principles:** Familiarity.
- **Changes:** D131 (one side for every control; the shield inside the field).
- **As built (approved by the Human, 2026-11-23):** left to right, Lanes (the lanes-pane button, a sidebar icon), Back, Forward, Reload, Home, New, the field, the shield and Downloads; on Linux, the ☰ menu last. Home sits right after Reload (Chrome's place); D171 didn't place it. The keyboard's order is the order seen.
- **Changed by:** D244 (the Downloads button is gone; the bell, last, opens the right pane).

### D172. The downloads panel
- **Decision** (the Human, 2026-11-22, the mockup "Bar and downloads panel"): the list drops from its button as a small panel, about 380 px wide, over the page rather than pushing it down; each download shows its name, progress and Pause, Resume and Cancel (greyed when they don't apply). The button never goes away.
- **Principles:** Familiarity.
- **Changes:** D104's look.
- **Changed by:** D244 (the panel is replaced by the right pane's Downloads tab; a download starting opens nothing).

### D173. No system bus on Linux (G30)
- **Decision** (the Human, 2026-11-22): accepted as built: with no system bus, or once it's lost, the browser runs on with wake checks off; launch checks and page-load checks still keep the lists current.
- **Principles:** Simplicity.
- **Closes:** G30.

### D174. A refused or failed load shows an error page (O7)
- **Question:** When a load is refused (the block lists, a bad certificate) or fails, the old page stayed on screen with no message, and the address went back.
- **Decision** (the Human, 2026-11-22): show an error page, as for "This isn't an address", saying what happened, with the address kept in the field.
- **Principles:** Familiarity, No surprises.
- **As built (approved by the Human, 2026-11-23; follow the engine):**
  - A failed load's error page goes when the page under it commits, because WebKit's own page was replaced at commit. A refused address's error page stays (D190).
  - Back on an error page is decided at the press.
  - Reload retries a failed load. A known limit: it retries a failed form submission as a plain load.

### D175. Unused rule stores are swept on macOS too (F6)
- **Decision** (the Human, 2026-11-22): at launch, macOS removes content-rule stores the browser no longer uses (about 130 MB had piled up from old builds), as Linux does since T21. Changed the same day, after the build's review: the 130 MB was in WebKit's default stores under the old names (`~/Library/WebKit/untitled-browser`, `local.untitled-browser.checklist`, `.debug`), which Mako never writes to, since each data folder has its own store (`7e47bb5`), swept as on Linux. So no default-store sweep: the old folders were deleted by hand once, on the Human's Mac (2026-11-22, about 128 MB).
- **Principles:** Simplicity.

### D176. Showing the active viewer (part of D166)
- **Decision** (the Human, 2026-11-22, the mockup "Active viewer"): a grey outline around the active viewer; the bar's field shows the active viewer's kind (a terminal or page icon); the pane marks the active lane or half; a live caret only in the active viewer (the terminal's block hollow when not active). Not dimming the others; not name strips. Built first in M5 part 2.
- **Principles:** Familiarity, No surprises.
- **The outline's grey adapts** (the Human, 2026-11-23): dark on a light background, light on a dark one, from the background the engine reports (macOS `underPageBackgroundColor`; Linux the page's computed background). It isn't two-toned. The launcher's kind icon is a dashed empty square (the Human).
- **As built (approved by the Human, 2026-11-23):**
  - The outline is drawn on single-page lanes too.
  - The active pill is marked only in lanes of two or three.
  - The empty view and error pages show the globe.
  - A web page's kind icon is the globe, whatever the scheme.

### D177. Lanes of up to three pages (changes D37, D39, D40; moved from M8 to M5)
- **Question:** How many pages can a lane hold?
- **Options:** Two, as now; up to three; up to four, as Arc allows.
- **Decision** (the Human, 2026-11-22): up to three, built in M5 part 2, looking and working as lanes do now with three places instead of two. The lane's width starts in equal shares, with a divider between each pair of neighbours, reset as D39 says. `navigator.toml` goes to version 4 (version 3 is UB-P1's, with the launcher's kind), each lane's pages a list, and versions 1 to 3 are read and converted. How pages join, move and leave is D178 and D179.
- **Why:** Three fits the five viewers (a page, its docs and a terminal side by side) and, done now, the active viewer, the keys and M6's features are built for it once instead of reworked. More than three makes every page narrower than most sites' phone layout on a laptop.
- **Principles:** Familiarity; Optimization (being better at the one thing).

### D178. Reordering the pages in a lane
- **Question:** How does the user change a page's place within its lane?
- **Decision** (the Human, 2026-11-22; part of the original design, missing from D40): dragging a pill sideways within its lane moves it to the place where it's dropped. Built with D177.
- **Principles:** Familiarity.

### D179. Where a dragged pill goes (changes D40; closes M8's "leaving a pair by dragging")
- **Question:** When a pill is dragged out of its place, does it make a new lane or join another lane, and how does a page leave a lane?
- **Options:** (A) By where it's dropped, as a file tree does: onto a lane joins it, between lanes makes a new lane. (B) The divider dragged to the edge. (C) The unpair button splits off the clicked page. (D) A "Move to new row" menu item.
- **Decision** (the Human, 2026-11-22): A, with one rule. A dropped pill makes a new lane between the two lanes nearest the drop, unless both hold: the drop is inside a lane's inner area, not its top or bottom edge band, and that lane has room (fewer than three pages). Then it joins that lane at the place where it lands. A full lane therefore only ever offers above and below another page; the new lane goes in the nearer gap (the lower half of a lane means below it). The place within a lane is set by the pill the drop lands on: its left half before it, its right half after it. A page can still be moved within its own lane when the lane is full (D178). Out-of-range places are clamped, as lanes are. The page moved or joined takes the focus; a page leaving the selected lane leaves the lane selected, with the focus on the page now at its place, or the last. Dragging one of three dividers moves only its two neighbours. While dragging, a line in the gap shows a new lane, and a highlighted lane shows joining. The unpair button is removed. The lane's grip still moves a whole lane.
- **Why:** One gesture for everything a pill does (move within its lane, join a lane, leave as a new lane), told apart by where it lands, as file trees tell "into" from "between". One rule covers the full lane without a special case. The button did one thing badly (the Human: "I don't like what works") and dragging now does it.
- **Principles:** Familiarity, Simplicity.
- **Reopen trigger:** In use, the edge bands are too thin or too wide to hit reliably.
- **Changed by:** D185: how the drag is made, and where in a lane a page lands (the portion of the lane the pointer is in, not the half of a pill), with a moving placeholder in place of the line and the highlight. Its outcomes are unchanged.

### D180. Menus and settings (M5 part 2's named stop; the table "Mako menus and settings")
- **Question:** Which menus and items Mako has on each system, which settings, and where they are kept.
- **Decision** (the Human, 2026-11-22, the table's recommendations except where he said otherwise):
  - **Familiar to each system.** macOS: the menu bar only (as Safari), no menu button on the bar. Linux: no menu bar; a ☰ menu button at the right end of the bar holds what the Mac menu bar holds (as GNOME's apps, Firefox and Chrome there). The bar's lanes-pane button gets a sidebar icon on both systems, so Linux has one ☰.
  - **Menus (macOS):** Mako (About, Settings… ⌘,, Services, Hide/Hide Others/Show All, Quit, and macOS's own Quit and Keep Windows); File (New lane, Reopen closed lane, Open address, Close lane, Print…; Open file… later; no New window, Share or Save as yet); Edit (Undo, Redo, Cut, Copy, Paste, Paste and Match Style, Select All, Find…, Find Next/Previous, Use Selection for Find, and the items macOS adds itself); View (Sidebar, Downloads, Reload, Stop, Zoom In/Out/Actual Size, Enter Full Screen; Web Inspector later); History (Back, Forward, Home, Clear Browsing Data…; Show History later); Window (macOS's own items, plus Next lane and Previous lane, as Safari's tabs); Help (menu search, Keyboard Shortcuts).
  - **Every Mako command with a key has a menu item;** an item that doesn't apply to the active viewer is greyed. Later viewers add their own commands the same way. The shell's own keys aren't Mako's and get no items: a **Keyboard Shortcuts** window lists Mako's keys per viewer and the shell's common keys, marked as the shell's.
  - **Clear Browsing Data…** is one item with three choices, history, cookies and cache (as Chrome and Firefox; Safari clears all three in one), in place of separate clear items. Untrusted pages keep nothing on disk, so it clears what trusted pages kept.
  - **Settings:** Home address (D169), Downloads folder, Default zoom, Terminal: Option as Meta (macOS, off by default, D166), block lists' "Check for updates now" with when they last updated. Later: which block lists, the terminal's shell and font size, the secrets manager's own settings. None: light or dark (follows the system), searching from the field (Mako doesn't search), restoring lanes (always).
  - **Kept in** `settings.toml` in the data folder, beside `navigator.toml`.
  - **Bookmarks:** not dropped. How they'd live in the Sidebar is open: a new gate, moved to M6 (the Human, 2026-11-22); no Bookmarks menu until then.
- **Why:** Familiarity per system; one place to find every command and its key.
- **Principles:** Familiarity, Simplicity.
- **Settings and Keyboard Shortcuts as built:** see D188. Clear Browsing Data's semantics: see D188.
- **Changed by:** D215 (searching from the address field is no longer excluded).
- **Changed by:** D243 (Linux's ☰ menu is a short top level of submenus, with items hidden by the page's kind); D245 (the Mako menu's Quit is Mako's own item, "Quit Mako", which asks about unsaved edits); D246 (Linux gets Quit, Ctrl+Q, at the ☰ menu's foot); D239 (File's Download Markdown and View's Show Editor or Show Preview).

### D181. The Sidebar's width
- **Question:** With lanes of up to three pages, how wide is the Sidebar?
- **Options:** (A) wider and fixed, about 300 px; (B) resizable by dragging its edge, remembered; (C) 240 px with compact pills (favicon and short title).
- **Decision** (the Human, 2026-11-22): A, 300 px, fixed, for now.
- **Why:** The simplest change that gives a lane of three room; B is familiar (Safari, Edge, Arc) but adds a handle and a saved setting.
- **Principles:** Simplicity.
- **Reopen trigger:** A doesn't work as well as hoped in use; B is the next option.
- **As built (approved by the Human, 2026-11-23):** the window's minimum width goes from 480 to 500, so the content keeps its 200 px beside the 300 px pane.
- **Changed by:** D198 (the minimum width becomes 600 px, built in M6).
- **As built in M6:** the window's minimum size is 600 by 320 (D198).

### D182. Untrusted sign-ins go as cookies do (amends D167, D152)
- **Question:** T18 kept a sign-in typed in a sign-in box until quit, apart by trust (Q24). D167, written after it, clears untrusted state at the first of the lane closing, quitting and a flip. An untrusted sign-in was answered automatically in any later untrusted lane, after its lane closed and across a flip, which links sessions as a cookie does (M5's code review, R1).
- **Options:** (a) forget them at the first of lane close, quit and a flip, as D167 does for cookies; (b) keep "until quit" and record it as an exception to D167.
- **Decision** (the Human, 2026-11-23 20:28, R1): (a). Everything tied to the shield follows one rule for now, since each will become a user-set option.
  - **As built:** an untrusted sign-in is answered only on the store of the view that was asked (its own, and a page it opened), and goes when the last view on that store goes. That is per page, which is stricter than per lane.
  - **Unchecked on macOS:** whether WebKit frees the store at once.
- **Why:** Untrusted mode is read as close to private browsing (D167). A credential sent with no box is a link between sessions, so it must go when the cookies go.
- **Principles:** Trust; the shield's one rule.
- **Changes:** D152 (T18's "until quit" now holds for trusted sign-ins only), D167.
- **Reopen trigger:** The shield's settings are split into user-set options.

### D183. A link opened behind on macOS needs a real press (D96)
- **Question:** On macOS a page's script could fire a ⌘-click or middle-click on a link and open a background lane with no user action. WebKit publishes no "user initiated" for a navigation action (`_isUserInitiated` is private, D160), while Linux has `is_user_gesture()` (M5's code review, R2).
- **Options:** (a) record it as a known gap; (b) honour a background open only after a real press or key in that view since the last one, counting events, with no timer; (c) open behind only from native events Mako saw itself.
- **Decision** (the Human, 2026-11-23 20:28, R2): (b). As built:
  - The platform counts the presses and keys it sees in the view before the engine does. One that could open a link behind adds one, and any other sets the count to none.
  - A link the engine reports as opened behind spends one. The view's main-frame commit clears the count.
  - **The cap** (approved by the Human, 2026-11-23): the count is held to two, so two quick ⌘-clicks reported late both open, but a run of ⌘-clicks that open nothing leaves a page at most two opens.
  - **The fallback** (approved by the Human, 2026-11-23): a page-made ⌘-click that isn't honoured falls through to an ordinary navigation of the page, as on Linux.
- **Why:** D96: only the user opens a page. Counting the user's own presses is public and needs no timer (D57). A cap of two keeps what a page can spend small without refusing a real double click.
- **Stated limit:** a page that isn't replaced (a single-page app changing its address in place) keeps unspent presses until the next ordinary press or key.
- **Principles:** Security, Familiarity, Simplicity.
- **Changes:** D96.
- **Status:** built (`ad5626d`); its on-screen check on the Mac is open (`HOW.md`).

### D184. Our scripts' channel to the browser (an exception to D7 and D127)
- **Question:** The widget guard (Q37: a press held back before the engine sees it, against a page that rewrites itself with `document.open()`) needs the anchoring script to tell the browser whether a press would land on something new. Linux's outline grey needs to hear a page's colour scheme change. Both are messages from a content view, which D7 and D127 say has no channel to the browser. Nothing recorded this (M5's code review, R3).
- **Options:** A WHY entry recording the exception and its limits, with `no_bridge` naming the two handlers as the only ones allowed; remove the channels (losing the widget guard, Q37).
- **Decision** (the Human, 2026-11-23 20:34, R3): keep the channel, record it, test it, and revisit it after the test ("not test and forget"). As built:
  - **Two script-message handlers** (both on Linux; on macOS only `makoGuard`, below): `makoGuard`, for the anchoring script's world, and `makoBackground`, for a world of its own. Each is registered only in its isolated world, so the page's own scripts can't reach it.
  - **What they read:** on Linux, `makoGuard` reads a 0 or 1 and a place on the screen, and the address and text of the link under the pointer (D218); `makoBackground` reads nothing of the message, and re-reads the colour.
  - **macOS:** `makoBackground` isn't registered, and the widget guard isn't built. **Changed** (W6, for D88 as changed 2026-12-05): `makoGuard` is registered on macOS too, in the anchoring script's world only, and carries one message there: the user's own click on a local page's `file:` link out of its folder, `F`, a tab, `here`, `behind` or `refused`, a tab, and the address. Rust ignores it unless it comes from the main frame of a content view showing a `file:` page and names a `file:` address with no host, and judges the address itself, whatever the script said; the guard's other messages are ignored there. Two handler names stay the limit (D7, R3), so no third was added. Unchecked on a Mac (`wrapper/macos.md`, "A local page's links out of its folder").
  - **The check:** `tests/no_bridge.rs` fails on any other handler, and on either one outside an isolated world.
- **Why:** The widget guard closes a hole the script can't close from inside the page. The worst a forged message could do is hold presses back, and a page can't reach an isolated world in the first place.
- **Principles:** Security (the guard); made against Trust's Keep it apart (D7), as a narrow, tested exception.
- **Changes:** D7, D127.
- **Reopen trigger:** After its test (the Human's words): the review of the probe that a pop-up's messages don't reach its opener's guard (HOW), and the widget guard on macOS.
- **Changed by:** D262 (`makoGuard` carries one more message, on both systems: the user's click on a web page's `file:` link, `W` and its fields, which Rust takes only from a view showing an `http:` or `https:` page, against the page the browser has committed; on Linux, where the message doesn't name its frame, only if it names the page the view shows).

### D185. The pane's drag is the pointer's own (supersedes the HTML-drag designs)
- **Question:** The Sidebar's drag was built on HTML drag and drop, first with an insertion marker, then with a live preview, then rebuilt so that nothing moves up or down and the release does what's shown. On the Mac it proved fragile: a hidden 200×200 view at the window's corner took drags, and macOS draws its own drag image. Rebuilt, where in a lane does a page land, and how is its copy drawn?
- **Options:** Fix the HTML drag again; rebuild it on the pointer's own events. Where a page lands in a lane: the half of the pill under the pointer (D179's wording); the copy's leading edge past its neighbour's middle (about half a pill); the portion of the lane the copy's middle is in. The copy: unchanged, with the pointer deciding; fitted to the lane it is over.
- **Decision** (the Human, 2026-11-23 21:11): rebuild it on pointer events, with no HTML drag and drop, in literate.online's pattern: a floating copy, a placeholder that moves, and swaps by crossing, within and between lanes. D177's and D178's rules are unchanged, and every outcome of D179's is reachable; D179's wording changes as below (approved by the Human, 2026-11-23).
  - **Up and down:** the placeholder moves as the copy's middle crosses a lane's edge band (a quarter of its height, D179): the page leaves for a new lane in the gap, or joins the lane above or below if it has room. The thresholds that undo a move lie apart, so a still pointer never moves the placeholder again, and where a lone page joins depends on the way it comes (the lane below after about 11 px, the lane above after about 33 px).
  - **Sideways** (the Human, 2026-11-23 22:26): a page's place in a lane is the portion of the lane its copy's middle, the pointer's x, is in, one equal portion per place the lane would have with the page in it. Within a lane the place changes only 4 px past a boundary, so a still or wavering pointer doesn't flip it.
  - **The copy** (the Human, 2026-11-23 22:50): fitted to the lane it is over, as wide as its place there, and centred on the pointer.
  - **The Agent's (approved by the Human, 2026-11-23):**
    - the copy is held inside the list, so near the pane's edge it stops at the edge while the place still follows the pointer;
    - the list always keeps its scroll bar's room (`overflow-y: scroll`; WebKitGTK 2.52 accepts `scrollbar-gutter: stable` but keeps no room), so a scroll bar coming or going after a join never moves a page;
    - the drag doesn't end on blur, because focus moving between Mako's own views fires blur. A lost button is caught by the next move's button check, `pointercancel`, and lost pointer capture.
- **Why:** The system's drag brings the system's behaviour with it (the drag image, the drop targets of every view in the window), which the pane doesn't need. A drag inside one page needs only that page's pointer events, and the pane then takes no drop from outside at all (D45). The portion rule is one rule for moves within a lane and for joins, whatever the copy's width; over the leading edge past the neighbour's middle, which depended on the copy's width and changed where a page joining a pair lands. A copy fitted to its place shows where the page will land; over the pointer deciding with the copy unchanged, where the copy didn't show it. The scroll bar's room: a page that moves under a still pointer is a wrong drop, at the cost of an empty track with classic scroll bars.
- **Principles:** Simplicity, Familiarity (the floating copy and moving placeholder of list editors).
- **Changes:** the HTML-drag designs of 2026-11-22 and 23 (the Agent's decision log); D45; D179's wording.
- **Reopen trigger:** The empty scroll-bar track found ugly (then re-measure the lane after the join's redraw instead); D179's own: the edge bands too thin or too wide in use.

### D186. M6 opens with the refactor
- **Decision** (the Human, 2026-11-23 20:34; the dialogs part first ruled "now", 20:28): the refactor toward a thinner platform layer opens M6, losing no feature:
  - the page dialogs become one page of ours shared by both systems;
  - the dividers and the active viewer's outline are shared;
  - with the small moves that go with them.
- **Why:** Each of these is written twice today (GTK and AppKit), and the two copies drift. Done first in M6, M6's features are built on the shared versions.
- **Principles:** Simplicity.
- **Changes:** D83 (M6's order); D114 and D152 (who draws the dialogs).

### D187. M5.5: a probe of Chromium (CEF) as a second engine
- **Question:** Two WebKits that differ (WKWebView and WebKitGTK), with WebView2 to come, make each change two or three changes, and WebKit keeps lacking things Mako needs: favicons on macOS, a count in macOS's find, and downloads, dialogs and full screen done twice. Is Chromium through CEF, one engine on all three systems, worth its costs (size, our own security updates, macOS helper apps and notarization, Google's defaults)?
- **Decision** (the Human, 2026-11-23 20:42): approve the M5.5 plan (`docs/archive/plans/M5.5-draft.md`). It is a 1–2 day probe on a throwaway branch, on Linux and the Mac, answering P1–P8 with measurements.
  - **Pass:** it passes only if all of these hold: no private interfaces or patched CEF; at least five of seven pain points the same on both systems; blocking at request time; and at least half the platform code gone.
  - **Fail:** it fails if macOS packaging is unreliable, a Chromium update costs more than about a day, or Chromium makes contact that can't be turned off.
  - **Size and lines** are reported, not judged.
  - **After a pass:** only a pass plus the Human's go starts step 2 (parity, behind `src/wrapper/`, chosen at build time).
- **Why:** The trade may be even, and the criteria are set before the probe so its result isn't read through frustration.
- **Principles:** Goals, not solutions (proposed); Trust.
- **Changes:** D1, D49, D93 (reopened for study, not changed).
- **Reopen trigger:** The probe's report.

### D188. Settings, Keyboard Shortcuts and Clear Browsing Data as built
- **Question:** D180 decided the menus' items and the settings. Where do Settings…, Keyboard Shortcuts and Clear Browsing Data… show, in a one-window browser, and what does each clear?
- **Options:** a window of their own (Safari's Settings); a page in a lane (Chrome's and Firefox's settings tab); a panel over the page.
- **Decision** (the Agent, 2026-11-23, T9a and T9b, approved by the Human, 2026-11-23; Simplicity: one window; Familiarity: Chrome, Firefox):
  - **The settings page** shows in a lane of its own. There is at most one at a time, and it is never saved in `navigator.toml`, which stays at version 4.
  - **Keyboard Shortcuts and Clear Browsing Data…** are panels over the page: they are read and dismissed. A lane's page would be a new viewer kind saved in the navigator's format, which outlives the change.
  - **Linux's ☰ menu** is a trusted view of ours, not GTK's menu or popover, which would draw in the theme's blue and be out of the tests' reach. It used sections, not submenus, until D243 (a short top level of submenus).
  - **Clear Browsing Data…** starts with all three choices checked (Chrome), and Clear is greyed with none checked.
    - "Cookies" clears all site data, not the cache.
    - HSTS is never cleared, on either system, because macOS has no public type for it.
    - Clearing cookies also drops Mako's remembered trusted sign-ins.
    - Linux: WebKitGTK's own session copy of a sign-in lasts until quit, because there is no public call to clear it. Follow the engine: option C (B78). Rejected: (A) answer trusted sign-ins without WebKit's session copy, against the F5 ruling and unprobed; (B) end every trusted page and start a fresh saved store on Clear cookies.
  - **The settings file:**
    - a bad value falls back alone;
    - a damaged file is left until the first change, then set aside before being written;
    - a downloads folder missing at launch isn't damage;
    - a new default zoom leaves open pages at their level;
    - Option as Meta is kept on Linux but not shown or applied;
    - "Last updated" is the older of the two lists' last good checks;
    - Ctrl+, opens Settings on Linux;
    - the folder chooser is GTK's own, not the portal's, so tests can drive it.
- **Why:** One window, and the familiar form for each: a settings page, a panel for what is read and closed.
- **Principles:** Simplicity, Familiarity, Minimalism.
- **Changes:** D180.
- **Changed by:** D198 (Settings becomes a panel from a bar button, built in M6).
- **Changed by:** D206: Settings is a window of its own; an old file's settings page is dropped on reading (D200).
- **Changed by:** D243 (the ☰ menu's sections become submenus).

### D189. The find bar's count
- **Question:** Chrome, Firefox and Epiphany show "2 of 3". WebKitGTK's found-text gives a count only, and WebKit moves the page's selection itself, so a position we count can disagree with where the engine is (it did, in tests). macOS's find gives no count.
- **Options:** the count only; a script in the page that works out the current match's number (approximate).
- **Decision** (the Agent, 2026-11-23, T5, approved by the Human, 2026-11-23): the count only on Linux ("3 matches", "More than 1000 matches", "No matches"). On macOS, "No matches" or nothing. Both systems use Mako's own find bar, because macOS's own find bar for WKWebView is iOS-only or private (D160).
- **Why:** Follow the engine over Familiarity: a number the engine doesn't give could be wrong.
- **Principles:** Familiarity applied to the engine; made against Familiarity.
- **Reopen trigger:** M5.5's probe shows a count with a position on one engine for both systems.

### D190. The error page and the notice icon (T9's choices)
- **Question:** D141 moved notices out of the field, "the familiar way". Which way, for which notice?
- **Decision:**
  - **The look** (the Human, 2026-11-19, Q19; the Agent's recommendation): an error page in the view for a refused address, what browsers do. For the rest, an icon at the field's right end that explains on click, always present and greyed when there's no notice (the standing rule). Only the existing notices were moved: a blocked pop-up and a started download get none.
  - **The details** (the Agent's, under the 2026-11-19 go-ahead, approved by the Human, 2026-11-23; Q39):
    1. A refused address typed with nothing selected shows the error page with no lane made, and Back returns to the empty view.
    2. Reload and Forward are greyed on the error page.
    3. The error page lasts per page across lane changes and trust flips, and goes on Back, a new typed address, or the page's close.
    4. A partly refused launcher drop goes behind the icon, not an error page.
    5. Drops on the error page do nothing.
    6. A page's own refused navigation goes behind the icon.
    7. Dropped text that isn't an address goes behind the icon, naming none of it (Q40, confirmed by the Human 2026-11-20).
- **Why:** Addresses belong in the address bar (D141). An error page is what every browser shows for a refused address. A page's own text never reaches the field or our page.
- **Principles:** Familiarity, Security.
- **Changes:** D141.
- **Changed by:** D229 (the notice icon and its panel are replaced by the bell and the notice pane; a notice stays until answered, acknowledged or no longer true).

### D191. muda on the trusted list
- **Question:** Native menus on macOS (B40) need a menu library tao doesn't give.
- **Decision** (the Human, 2026-11-19 02:20): `muda` 0.21.2 (Tauri's, made for tao 0.37 and wry 0.57, Apache-2.0 OR MIT) is trusted, with no default features (its GTK backend is unused). The trust review (`m5/muda-trust-review.md`) found ten new macOS packages and no network use. The trust rule's scope: a deprecated item used inside a dependency's own code doesn't count against it. `javascriptcore-rs` 1.1.2, already in the tree through webkit2gtk, is named directly for the widget guard's messages (D184).
- **Why:** One familiar library for the menu bar, from the same project as tao and wry.
- **Principles:** Trust.

### D192. The launcher is a kind of its own (the Human, Q3; Q17; Q32)
- **Decision:**
  - **Its kind** (the Human, 2026-11-19 08:41, Q3, option 4): the launcher is its own kind of viewer, recorded as such in `navigator.toml`, like a terminal, not inferred from a missing address. "A launcher is a page with no address", not the converse.
  - **The file's version** (the Agent's default, by D31's own use of the version, ruled 2026-11-20 19:42): the format went to version 3 for it, so a page with no address in an old file is read as a launcher only in versions 1 and 2. Version 4 is D177's.
  - **Its pill** (the Human, 2026-11-20, Q17 (a)): it reads "New", with the detail "Launcher".
- **Why:** A pop-up saved before its first commit has no address too, and would otherwise come back a launcher. A kind word in the detail matches "Terminal" and "Local file" (D90).
- **Principles:** Simplicity, Familiarity.
- **Changes:** D118, D31's version history.

### D193. After a lane closes, a neighbour is selected (Q27)
- **Decision** (the Agent's default, by the Human's standing rules, 2026-11-20 19:42; approved by the Human, 2026-11-23): when the selected lane closes, the lane that takes its place is selected, or the last lane. When a page closes its own window (a sign-in window), its opener's lane is selected.
- **Why:** As tabs do; a self-closing pop-up's user came from its opener.
- **Principles:** Familiarity.
- **Closes:** B54.

### D194. Drops on the address field (Q10, Q13, Q14)
- **Decision:**
  - **What opens** (the Human, 2026-11-19 23:15, Q10): anything with an address dropped on the address field opens as if typed, files included, with the same checks (D20, D147).
  - **Where it counts** (the Human, 2026-11-20 14:40, Q13): a drop anywhere on the bar counts as one on the field, for now.
  - **macOS** (the Human, 2026-11-20 14:41, Q14): the bar's drop is native, as the launcher's is, and tells a page's `file:` link by the drag's source.
- **Why:** As browsers do with a link dropped on the address bar.
- **Principles:** Familiarity, Security (D147's refusals hold).
- **Reopen trigger:** After use (Q13: the whole bar as the target).

### D195. A flip ends each page in the engine first (Q23, Q33)
- **Question:** After a flip, the old page ran on for about 0.4 s after its view was dropped, until WebKit's process handled the close, so some of its listed requests reached the server under the old setting, against D154.
- **Decision** (the Agent, by the Human's standing rules, 2026-11-20 19:42: fix the leak, D154 and D86; the Mac's method by measurement; approved by the Human, 2026-11-23):
  - **Linux:** each page is ended in the engine before its view is dropped, by ending its web process. Then no request a page asks for after the flip reaches the server (`trust-switch-loads`).
  - **macOS:** no public call stops a page at once, so a page ends when its view is freed. Freeing the view needed the F8 fix (a retain cycle of ours through wry's delegate). Flipped views were freed within about 60 ms on the Mac (2026-11-22). How many requests leave in that moment isn't counted (Q33, open in HOW).
- **Why:** D154 says a flip sends nothing more under the old setting. Fixing the cause beats rewording the decision.
- **Principles:** Security, Trust.
- **Changes:** D154.

### D196. Folders aren't opened on macOS (Q26)
- **Decision** (the Agent's default under the 2026-11-19 go-ahead, approved by the Human, 2026-11-23): on macOS a folder, or a package (an app or a bundle), dropped on the launcher or the bar, or typed as a `file:` address, is refused before WebKit is asked, behind the notice icon. WebKit shows nothing for one, and the field stayed empty (B53).
- **Options:** (a) show the address asked for with nothing committed; (b) refuse with a notice; (c) draw our own listing.
- **Why:** (b) for now; a listing is a feature.
- **Principles:** Familiarity applied to the engine (WebKit shows nothing), Minimalism.
- **Changes:** D143 ("a folder opens as WebKit shows it" now holds on Linux only).

### D197. A dialog shown after a navigation starts stays (Q21)
- **Question:** D159 ends a page's dialogs when a navigation starts. What of one the page shows after that, before the new page commits?
- **Decision** (the Agent's default, reversed by evidence, approved by the Human, 2026-11-23): it is shown, as any dialog is. Ending each new dialog at once made a page that alerts in a loop spin both processes with nothing shown, and Reload still couldn't go. Each press of Reload ends one more.
- **Principles:** Familiarity applied to the engine.
- **Changes:** D159.

### D198. Settings on the bar, as a panel (G34; amends D181, D188)
- **Question:** Settings is a page in a lane of its own, reachable only from the menus (D188). On the Mac (request 75, 2026-11-24) the Human found it unfamiliar. Where should Settings live?
- **Options:** (a) keep Settings a page reachable from the menus only; (b) an entry in the launcher; (c) a dialog; (d) a bar button with a panel like the downloads panel (D172).
- **Decision** (the Human, 2026-11-24): (d). Settings is a bar button beside Downloads, opening a downloads-style panel, on both systems. ⌘, (Ctrl+, on Linux) and the menus' Settings… open the same panel. The window's minimum width becomes 600 px, replacing D181's 500 px. Both are built in M6.
- **Why:** A button on the bar with a panel is a familiar place and pattern, the same as Downloads beside it. It is reachable without the menus, and ⌘, and the menus open the same panel, so there is one Settings. Over (a): it is reachable without the menus. Over (b) and (c): the bar's panel is the place and pattern Mako already uses for Downloads.
- **Principles:** Familiarity.
- **Changes:** D181 (the minimum width), D188 (the settings page).
- **Reopen trigger:** The panel can't hold the settings without scrolling at 600 px.
- **Changed by:** D206: Settings is a window of its own, not a panel.

### D199. Sections in the Sidebar (G15)
- **Question:** How are lanes grouped? G15 asked about folders, and noted that grouping comes first.
- **Options:** (a) D31's per-lane `folder` field, with pairing only within a folder; (b) named, collapsible sections that a lane may or may not be in, moved by the existing drag; (c) wait for bookmarks (G31).
- **Decision** (the Human, 2026-11-24, M6's plan): (b). "+ Section" makes one; a section can be renamed, collapsed and deleted (its lanes stay, loose); lanes and pages move in and out by the same drag. "Folder" becomes "section".
- **Why:** It is the grouping Arc and Safari's tab groups use, and it adds no second way to move a lane. Over (a): pairing limited to a folder is what G15 wanted gone. Over (c): grouping was needed now.
- **Principles:** Familiarity, Simplicity. **Closes:** G15. **Changes:** D29, D31.
- **Reopen trigger:** In use, sections don't do the grouping that favorites or bookmarks would.

### D200. `navigator.toml` version 5
- **Question:** How are sections saved, with the rest that launch now keeps?
- **Options:** (a) D31's per-lane `folder` field; (b) a section record of its own, in a new version.
- **Decision** (2026-11-24, as built): (b). One ordered `[[item]]` list of loose lanes (`kind = "row"`) and sections (`kind = "section"`: `id`, `name`, `collapsed`, its lanes); `pane`; `tab`; `[window]`; and a web page's `zoom` when it isn't the default. Versions 1–4 are read and converted, and a non-empty `folder` becomes a section. Repeated ids are renewed in v5 and refused in v1–v4.
- **Why:** TOML can't interleave two arrays of tables, so one list is the only way to keep loose lanes and sections in order. Over (a): a field can't hold a section's name, its state, or an empty section.
- **Principles:** Simplicity; D31's versioning. **Changes:** D31, D44, D177.
- **Reopen trigger:** A field that is needed doesn't fit the item list.

### D201. Launch at the launcher (changes D54, D39)
- **Question:** What does a launch show?
- **Options:** (a) the empty view, as D54 had it; (b) everything as it was at quit, with the shown lane loading again; (c) the arrangement as it was, but nothing selected and nothing loaded, at the launcher.
- **Decision** (the Human, 2026-11-24 22:00–22:45 and 2026-11-25 00:35): (c). Every launch starts untrusted (D154) at the launcher, with no lane marked and nothing loaded. The lanes and sections (open or collapsed), each page's zoom, the Sidebar's state and tab, and the window's frame are as they were. The launcher shows whenever nothing is selected, after the last lane closes too. A lane keeps its divider split until a restart, not over it.
- **Why:** Nothing loads or reaches the network until the user chooses, and the user who quit trusted is not signed out by a surprise untrusted load (draft 1's C21). The arrangement the user made is kept. Over (b): a launch would load a page untrusted with no action of the user's. Over (a): the user's arrangement would be lost.
- **Principles:** The shield's one rule; Security; Familiarity (the arrangement kept). **Changes:** D54, D39 (kept until a restart).
- **Reopen trigger:** Users expect the last lane to come back loaded.
- **Confirmed** (the Human, 2026-12-07, at W5's review): the launcher shown at launch is this decision's design, not a fault.

### D202. The way out of a terminal (G33)
- **Question:** On Linux a terminal takes every key, so only a click left it (D166's reopen trigger). On the Mac, ⌃Tab reaches the terminal.
- **Options:** (a) leave it; (b) Ctrl+Page Up and Ctrl+Page Down as previous and next lane from anywhere on Linux; (c) a key that focuses the address field.
- **Decision** (the Human, 2026-11-24): (b). On the Mac (2026-11-25 10:48): ⇧⌘] and ⇧⌘[ as Next and Previous Lane, since ⌘ keys are the app's.
- **Why:** GNOME Terminal and Chrome use Ctrl+Page keys for tabs, and terminal programs rarely bind them. ⇧⌘] and ⇧⌘[ are Safari's. Over (c): it moves between lanes, which is what leaving is for.
- **Principles:** Familiarity. **Changes:** D166. **Closes:** G33.
- **Reopen trigger:** A terminal program the user relies on needs these keys.

### D203. "Lane" and "Sidebar"
- **Decision** (the Human, 2026-11-24; for the developer documents, 2026-11-27 17:29): "lane" replaces "row" and "Sidebar" replaces "rows pane" in everything the user sees and in the durable documents. The code keeps `Row`; a code rename is open work.
- **Why:** The Human's words; "Sidebar" is what Safari and Arc call it.
- **Principles:** Familiarity. **Reopen trigger:** None.

### D204. Favorites
- **Question:** How does a user keep a page or a lane to come back to, while bookmarks (G31) stay open?
- **Decision** (the Human, 2026-11-24, 2026-11-25 10:58–11:04, 2026-11-26 12:52–12:59): a favorite is a page or a whole lane. It is added by the star in the address field (⌘D, Ctrl+D), by Add Lane to Favorites (⇧⌘D, Ctrl+Shift+D), by right-clicking a lane, or by dragging a page or lane onto the Favorites tab. Favorites live in `favorites.toml` (version 3: loose or in sections, in `navigator.toml`'s shape; versions 1 and 2 read). Only `http`, `https` and `file` pages can be favorites. No star on a lane.
- **Why:** Every browser has favorites, and lanes are what Mako arranges, so a lane can be one too.
- **Principles:** Familiarity; the shield's one rule, scoped (the user's own keeping is not a site's). **Open beside it:** G31 (bookmarks).
- **Reopen trigger:** Bookmarks are designed (G31).

### D205. The launcher's cards (changes D118)
- **Decision** (the Human, 2026-11-24, 2026-11-26 12:59, 2026-11-27 21:53): JupyterLab-style cards under Start (Terminal) and Favorites. Every favorite is shown, in the list's order, with sections as headings; a lane favorite is one card. A card opens its page, or its lane's pages, in the launcher's place, checked as a typed address is. From the launcher shown when nothing is selected, a lane favorite opens as a new lane. Cards show the site's initial, not its icon (icons are kept only for open pages, D170).
- **Why:** JupyterLab's launcher is the model D118 named, and opening in place is what the launcher is for: choosing what the lane becomes.
- **Principles:** Familiarity. **Changes:** D118.
- **Reopen trigger:** A new kind outgrows the two headings.

### D206. Settings is a window of its own (changes D198)
- **Question:** D198 made Settings a panel from a bar button. On the Mac, the Human found the panel too small and unfamiliar.
- **Options:** (a) keep the panel; (b) a window of its own, as Safari's.
- **Decision** (the Human, 2026-11-25 01:05–01:09; the Mac's icon, 2026-11-26 12:59): (b). The settings are in groups. The bar's last button is a gear on the Mac, which opens Settings, and ☰ on Linux, which opens the menu holding Settings…. ⌘, and Ctrl+, open it too.
- **Why:** A Mac app's settings are a window of their own. On each system the button's icon matches what it does: the same layout, different icons.
- **Kept since** (the Human, 2026-12-04): Linux's Settings window takes Escape and Ctrl+W, as GNOME dialogs do. Each system's bar carries only its own icon (☰ on Linux, the gear on the Mac), placed by Rust when the page is served, so neither ships the other's unused icon.
- **Principles:** Familiarity. **Changes:** D198 (panel → window), D188.
- **Reopen trigger:** None.
- **Changed by:** D242 (the groups are in two tabs, General and Trust).

### D207. The Sidebar's tabs: Open, History, Favorites
- **Decision** (the Human, 2026-11-25 10:58–11:04; N1, 2026-11-26 12:52): three tabs, alike in look and behaviour. History and Favorites are complete lists with a filter. Clicking an item opens it as a new lane in Open. History's foot has Clear History, with a confirmation in place.
- **Why:** One familiar place for what is open, what was visited and what was kept.
- **Principles:** Familiarity, Simplicity. **Changes:** D50 ("Show History" is built).
- **Reopen trigger:** History grows past what a filtered list serves.

### D208. Appearance
- **Decision** (the Human, 2026-11-25 10:43, 11:31; 2026-11-26 12:42): a setting with Light, Dark, or the system's (the default). It governs our pages, the windows' own parts, and the websites' colour scheme. Sites that read the scheme only at load change at their next load; Mako forces no reload. A notice on a forced system change is deferred.
- **Why:** The container decides (principle).
- **Principles:** The container decides.
- **Reopen trigger:** A site's scheme can't be governed this way.

### D209. Safari's user agent on macOS
- **Question:** Gmail warns "browser no longer supported" because WKWebView's user agent lacks Safari's token.
- **Options:** (a) Safari's user agent with the installed Safari's version; (b) WKWebView's own; (c) a Mako token appended.
- **Decision** (the Human, 2026-11-25 14:45): (a). If the version can't be read, the view keeps WKWebView's own.
- **Why:** Sites serve WebKit browsers by Safari's token, and the engine is Safari's. Over (c): sites don't know a Mako token.
- **Principles:** Familiarity.
- **Reopen trigger:** A site blocks or misserves because the agent says Safari.

### D210. Pointer anchoring holds what's underneath floating boxes (changes D127)
- **Question:** On YouTube, the hover preview floating over the list was held, and the page jumped as cards were added.
- **Options:** (a) don't hold a floating box the page positions; hold what's underneath; (b) hold it as now.
- **Decision** (the Human, 2026-11-26 20:08): (a). As built, narrowed by review: a candidate in a fixed or absolutely placed box is skipped only when a clickable element lies beneath it, outside the box and not around it. Virtualised lists and absolutely placed app shells keep their anchoring.
- **Why:** What the user points at is the content, not a preview that floats over it.
- **Changes:** D127.
- **Reopen trigger:** A common site's floating control needs holding.

### D211. Selecting on press, and the drop preview (S3, S4)
- **Decision** (the Human, 2026-11-24 21:24): a lane is selected on press (Chrome's tabs). While dragging, the viewers preview the drop: live for running lanes, a placeholder card for the others, so a drag never starts a site. After a press in the Sidebar, no tooltip shows until the pointer moves, as browsers do (on Linux, where WebKitGTK's late answer to the pointer's arrival showed an unloaded pill's address after its lane had started; found by the full-screen scenario, W2).
- **Why:** Familiarity; and Security for the placeholder (no visit without a choice).
- **Reopen trigger:** None.

### D212. A refused port shows our error page
- **Question:** WebKit shows `about:blank` with no failure for a refused port (`localhost:9`).
- **Options:** (a) our own blocked-port list; (b) detect WebKit's swap to a blank page and show our error page over it; (c) leave it.
- **Decision** (the Human, 2026-11-24 22:40): (b). No list of our own (D122 kept).
- **Why:** The user sees why nothing loaded, and the engine keeps the only list.
- **Principles:** Familiarity; Trust (the engine's own list, D122).
- **Reopen trigger:** WebKit reports the refusal itself.

### D213. Chromium on a track of its own; the engine work leaves M6 (G32)
- **Question:** The CEF probe's verdict: should Mako move to Chromium, and what happens to M6's engine-bound tasks?
- **Decision** (the Human, 2026-11-25 13:39–16:24; 2026-11-27 22:19): stock CEF in the Alloy style, Mac first, in its own repo, `mako-browser`. Our own Chromium build is rejected. WebView2 goes. The dialogs refactor (D186), permission prompts (P1's ruling: ask every time untrusted, remember per site trusted) and saved passwords (G19) leave M6 for that track (its C4). `browser` keeps progressing on WebKit. `mako-browser` uses `browser` as its oracle: it reuses what fits, but isn't bound to it.
- **Why:** The probe met the judged criteria the Human weighed, and stock CEF follows Chromium's updates without our own build. The oracle avoids a shared crate's setup cost and a copy's drift, and WebKit work keeps moving.
- **Rejected:** our own Chromium build (an estimated 10–20% smaller, unmeasured, for a build at every update); a shared crate; a copy ported by hand; one repo with the engine chosen at build time.
- **Changes:** D49 (WebView2), D186 (moves). **Closes:** G32. **Reopens:** D1 for `mako-browser` only.
- **Reopen trigger:** The Chromium track can't catch up, or WebKit becomes the demo's engine for good.

### D214. The pill over an error page
- **Question:** When a page fails and our error page covers it, what does its pill show?
- **Options:** (a) the page under it (its title and host); (b) the failed address's host as the title, with the error page's heading as detail (Chrome's tab); (c) the error page's heading as the title.
- **Decision** (the Human, 2026-11-24 21:24; built in M6, T27): (b). The port shows only when it was named, never userinfo; there is no icon, since the page under may be another site's. The page's own pill returns when the error page goes. The Human will revisit it now that it is built (2026-11-27).
- **Why:** The pill names what failed, as Chrome's tab does, so the Sidebar doesn't show a page that isn't there.
- **Principles:** Familiarity; Security (no other site's icon or title beside the failed address).
- **Reopen trigger:** The Human's revisit, in use.

### D215. What the address field treats as an address (reopens D180's exclusion)
- **Question:** What does the address field do with text that isn't an address?
- **Options:**
  - (a) nothing, as D180 had it;
  - (b) search with one fixed engine;
  - (c) search with an engine chosen in Settings.
- **Decision** (the Human, 2026-11-27 to 11-28; refined 2026-12-01, R3 to R5, and 2026-12-04): (b), Brave Search, with no setting. What the field suggests is D216. Typed text is read in this order:
  1. **Text holding a password before a host** (`name:password@host`) is never searched. With no space it is a **member of the trust switch** (the Human, 2026-12-04, a1 and b1), with its own setting in Settings › Trust, "Passwords in addresses": Follow the trust switch (the default), Never open, or Always open. Changing it reloads no page. `settings.toml` is version 3 for it (D230).
     - **Safer form (untrusted, by default):** refused. The error page shows in the page's place, and a notice offers one click to Settings.
     - **Looser form (trusted):** the address loads **without** the name and password, which answer that site's first sign-in request once, kept or forgotten as a password typed in a site's sign-in box is (D182). The password never appears in the address field, the history, the lanes or a favorite.
     - **A notice each time it is sent** (the Human, 2026-12-04 22:36): "Sent your sign-in to <site> as <name>", naming the site as the address really names it, never the password. It is posted the moment the name and password are sent, so it is true whether or not the site accepts them, and even if the page closes.
     - Text with a space that holds a password is refused in both forms. A typed address with a user name but no password (`https://user@host`) is refused in both forms too.
  2. **Text with a space** is a search, even when it starts like a scheme (`HTTP: the definitive guide`).
  3. **A single name with a port and a path** (`nas:8080/`, `nas:8080/admin`) is an address over `http://` (D78). A bare `name:port` (`nas:8080`, `chapter:12`) is a search (the Human, 2026-12-04: as built).
  4. **`localhost`, IP addresses, anything with a scheme, and text with a dot** stay addresses. Other text with no dot and no scheme is a search.
  5. **Text with an `@` but no password** (`bob@nas`, `someone@example.com`) is a search: with no colon it holds no password in a form a browser would send (confirmed by the Human, 2026-12-04).
- **Why:** Every browser searches from its address field. Brave Search has its own index and profiles no one. One engine needs no setting.
  - A password before a host follows the trust switch, as its other members do. Chrome and Firefox open such addresses (Firefox warns first). Taking the password out of the address keeps it out of every saved record, and the switch still decides whether it is used at all (disguised addresses such as `www.mybank.com:login@evil.example`, plain `http://`, accidental pastes). The notice names the real site, as Firefox's warning does, without a dialog.
  - Refusing a password with a space in both forms follows the trust principle: a pasted secret never goes to a search engine. A search for that syntax is a rare loss.
  - "A space means search" removes a list of schemes that D215 never defined, and text with a space could never open as an address anyway.
  - Port-and-path keeps D78's local addresses without making `chapter:12` a web address. This follows Firefox, which visits a host followed by a path.
- **Rejected:**
  - For a password before a host: always refused (unfamiliar; breaks router and NAS admin pages); a standalone setting (the switch already has a pattern for this); loading the address as typed (the password shown and saved in plain text); stripping it from saved files afterwards (the engine's own history keeps it); a confirmation dialog (no dialogs).
  - For the overlap of a password and a space: letting the space win, which sends the password to Brave; and stripping the password before searching, which silently rewrites what was typed.
  - For names with ports: any `name:port` being an address (Chrome's rule), which turns `chapter:12` into a URL; known hosts from history only (a lookup the suggestion list already nearly does); and every single name being a search, which breaks D78.
- **Principles:** Familiarity, Minimalism, Trust; trust is a customizable master switch.
- **Changes:** D180. Refines D78 for single names, and D20 for a typed password, which is refused only at its safer form.
- **Reopen trigger:** Brave's results prove weak, its terms change, or real local addresses are refused often.

### D216. The address field filters what you've saved
- **Question:** How does the address field suggest what you might mean?
- **Options:** (a) a dropdown with inline completion; (b) a dropdown only; (c) inline completion only.
- **Decision** (the Human, 2026-11-28 08:27–08:45): (a). While the user types, a list under the field filters their saved pages (history, only what the trust settings record; favorites; open lanes), best fit at the top, with "Search Brave for …" last. The best fit is also completed inline in the field. ↑↓ move, Return opens, Escape or a click elsewhere closes it. The list exists only while typing: there is no menu button for it. Nothing leaves the machine. Suggestions from the search engine are deferred; if they come, they are a member of the trust switch, off while untrusted.
- **Why:** The field becomes a filter over what the user already keeps, which is what most typing is for. The list only while typing keeps the bar free of another control. Remote suggestions are deferred because Brave's API needs a paid key that would ship in the app.
- **Principles:** Familiarity; Minimalism; trust is a customizable master switch (for remote suggestions).
- **Reopen trigger:** A source for remote suggestions is confirmed.

### D217. New lanes go at the top (reopens D43's placement)
- **Question:** Where do new lanes go?
- **Options:** (a) after the last loose lane, as before; (b) right after the selected lane; (c) at the top.
- **Decision** (the Human, 2026-11-28 08:27): (c). A lane made by New, by an address typed with nothing selected, or from a favorite or history item goes first in the Open tab, loose. A page opened from a page still goes right after its opener.
- **Why:** The newest is the easiest to find, as Arc's new tabs on top. Over (b): the place would depend on what is selected. Over (a): new lanes land at the bottom of a long list.
- **Principles:** Familiarity (Arc). **Changes:** D43.
- **Reopen trigger:** In use, lanes at the top push the user's arranged lanes out of sight.

### D218. Lanes added without visiting; no queue (closes D18's future feature)
- **Question:** Is there a read-later queue?
- **Options:** (a) none; (b) a "Later" section in Favorites; (c) a Queue tab.
- **Decision** (the Human, 2026-11-28 08:27–08:39): (a), no designated queue. Instead, pages can be added to the Open tab without going to them, and a page doesn't load until its lane is selected: ⌘-click or middle-click on a link makes such a lane (it no longer loads in the background), as does dragging an item from History or Favorites into the Open tab. A drag's preview shows only pages already loaded, and placeholder cards for the rest (as built, D211). A lane added from a link is named by the link's text until it loads. An unloaded lane's second line in the Sidebar shows its site, or "Local file", with the full address on hover (the Human, 2026-12-04; the full address as the second line was rejected as unfamiliar).
- **Why:** Saving for later is the Open tab itself plus Favorites, with nothing loading until wanted, so nothing new to learn and nothing reaching the network unasked.
- **Principles:** Minimalism; Security (no load without the user's choice). **Changes:** D18, D83 (the queue in M8), the background open of a link (it no longer loads).
- **Reopen trigger:** Unloaded lanes pile up unread.

### D219. Favorites are what other browsers call bookmarks (closes G31)
- **Question:** How do bookmarks live in the Sidebar?
- **Options:** (a) Favorites are the bookmarks; (b) as (a), plus importing from other browsers; (c) a separate Bookmarks tab.
- **Decision** (the Human, 2026-11-28 08:39–08:45): (a). One feature, called Favorites. On the Chromium track, Favorites use Chromium's own infrastructure where CEF provides it, whatever Chromium calls it (whether CEF's Alloy style exposes Chrome's bookmarks is unchecked). Importing from other browsers, and exporting to them, are future features; an export has to flatten sections and lane favorites into a form other browsers read.
- **Why:** Two words for one feature. Over (c): two lists doing the same thing.
- **Principles:** Minimalism, Familiarity. **Closes:** G31.
- **Reopen trigger:** Users moving from another browser ask to import.

### D220. Developer tools, their own milestone (M13)
- **Question:** Which developer tools does Mako offer for web apps?
- **Options:** (a) none; (b) the engine's own tools behind a Develop menu, Safari's pattern; (c) tools of our own.
- **Decision** (the Human, 2026-11-28 09:05–09:15): (b) first, as its own milestone. A Develop menu, hidden until turned on in Settings, following each engine's familiar pattern; Inspect opens the engine's tools (Web Inspector on WebKit, DevTools on Chromium) for web pages only, never for Mako's own pages (D7). Then Mako's own additions: what a page has stored, shown against the trust switch; what the blocker stopped on it; per-lane "disable cache" and "offline". The tools may be done differently later; having them is enough now.
- **Why:** Mako runs web apps, and the people building them need the tools. The engines provide them, so the cost is a menu and a setting. Hidden by default, as Safari, so other users never meet them.
- **Principles:** Familiarity; Trust (our own pages stay closed to inspection).
- **Reopen trigger:** The engines' tools prove wrong for Mako's lanes.

### D221. Drops onto the terminal (G20)
- **Question:** Does a terminal accept dropped files and text?
- **Options:** (a) refuse them, as D45 has it; (b) accept them, checked like pastes.
- **Decision** (the Human, 2026-11-28 09:15): (b). A dropped file becomes its path, quoted for the shell; dropped text goes through the same paste check as a paste (D45's reopen trigger).
- **Why:** Every terminal accepts drops, and the paste check already guards what text may reach the shell.
- **Principles:** Familiarity; Security (the paste check). **Changes:** D45. **Closes:** G20.
- **Reopen trigger:** A drop finds a way past the paste check.
- **Changed by:** D265 (a dropped link is typed as one quoted word); D266 (a file or a link dropped on a shell Mako doesn't quote for is refused). As built (W1): a drop of only white space types nothing, and a name the shell can't be given exactly is refused, with the terminal's notice.

### D222. Middle-click into the terminal (G22)
- **Question:** On Linux, middle-click pastes the primary selection, which a page's script can fill without a click. What does a terminal do with it?
- **Options:** (a) run it through the paste check; (b) turn middle-click paste off in the terminal.
- **Decision** (the Human, 2026-11-28 09:18): (a). A middle-click paste into a terminal goes through the same paste check as any paste. Linux only; the Mac has no middle-click paste.
- **Why:** It keeps a familiar Linux habit, and the paste check already guards what reaches the shell. Over (b): safer, but surprising to Linux users.
- **Principles:** Familiarity; Security (the paste check). **Closes:** G22.
- **Reopen trigger:** A selection finds a way past the paste check.

### D223. Frames are judged by their own address (G17)
- **Question:** A public page framed inside a local app is judged as part of that app, so it borrows the app's local reach (B1). Should frames be judged by their own origin?
- **Options:** (a) each frame by its own address; (b) as now, as part of the page holding it.
- **Decision** (the Human, 2026-11-28 09:18): (a). A public page inside a local app gets only what a public page gets: the local-network guard and the trust rules apply to the frame's own address.
- **Why:** A frame is another site, and Chrome and Safari judge it so. Over (b): simpler, but a public frame borrows local access.
- **Principles:** Trust, Security, Familiarity. **Closes:** G17.
- **Reopen trigger:** A local app the user relies on needs a framed public page to reach its local services.

### D224. Remote automation: a hidden switch, off by default
- **Question:** Should the browser ever open the engine's remote debugging port, which lets a program outside it drive it?
- **Options:** (a) never; (b) only by a launch switch, as Chrome, Edge and Firefox; (c) a setting in the hidden Develop menu, off by default, as Safari's "Allow Remote Automation".
- **Decision** (the Human, 2026-11-28 09:00–09:28): (c), with the Develop menu (D220). Until then the port stays closed whatever the launch switches say (removed from the Chromium track's app, 2026-11-28).
- **Why:** Only developers automating the browser need it, and Safari's pattern keeps it out of everyone else's way. Over (b): a launch switch is how malware has opened Chrome's port to read cookies (Chrome stopped honouring it on the default profile in 2025, from the Agent's knowledge, unchecked here).
- **Principles:** Familiarity (Safari); Security; a debug build may add logging, never behaviour.
- **Reopen trigger:** None.

### D225. Markdown: GitHub's and comrak's forms; raw HTML cleaned to GitHub's list; links as local files; dollar maths (G35)
- **Question:** D47 decided how Markdown is shown (parsed in Rust to HTML, LaTeX as MathML, in a view that runs no scripts). Which Markdown, and what may a file contain or reach?
- **Options, the flavour:** (a) GitHub's (GFM); (b) plain CommonMark; (d) GFM plus extensions several tools share; (f) Pandoc's dialect as the base, with GitHub's additions; (e) a setting. Pandoc the program is not an option: it is a large Haskell program under the GPL, which a proprietary app can't bundle (the Agent's reading, not a lawyer's).
- **Decision** (the Human, 2026-11-28 10:29–10:35; narrowed 2026-12-01; raw HTML changed 2026-12-04):
  - **Flavour: GitHub's and comrak's forms** (narrowed from (f), 2026-12-01). The parser is comrak. Pipe tables, footnotes (inline ones too), `~~strike~~`, `~sub~` and `^super^` (a single tilde is subscript, as in Pandoc), task lists, definition lists, plain `::: name` blocks, heading ids (`{#id}`, else made from the text as GitHub makes them), bare web addresses as links, callouts (`> [!NOTE]`, shared with Obsidian), `$`/`$$` maths, Obsidian's wiki links (`[[note]]`, the `.md` file of that name in the file's folder or below) and front matter, shown as a small table. Whatever comrak doesn't parse shows as the plain text it was written as.
  - **The guard:** a broken or Pandoc-style `:::` fence never wraps the rest of the document; its lines show as plain text.
  - **Full Pandoc** comes later, as an optional part (a lean core).
  - **Raw HTML** (the Human, 2026-12-04): cleaned as GitHub cleans it. A short list of harmless tags and attributes is kept, cleaned in Rust before the page is built, and everything else is removed; scripts stay off, and an image or link inside it follows the viewer's folder and link rules (D231). The list is the built one, `src/markdown.md`'s "Raw HTML". Until 2026-12-04 it was (a), dropped whole.
  - **Mermaid** shows as code. Drawing it is an optional part, fetched the first time a document uses it (the Human, 2026-12-04; not built).
  - **Links and images: (a)**, as the local-file rule (D88): links to `.md` files open in the viewer and links to table files in the grid, wherever the file is (D231, D232), web links open as pages in a new lane at the top (D217), images load from the file's folder and below or from the web.
  - **Maths: (a)**, `$…$` inline and `$$…$$` for display, as MathML (D47).
- **Why:** comrak covers nearly all of the wider dialect in Rust for about 0.9 MB (`src/markdown.md`, "What it costs"). Pandoc's attribute divs, trailing-colon divs and simple or multiline tables would need a parser of our own (this decision's first reopen trigger), and Pandoc itself is GPL and large. Raw HTML follows GitHub, the largest single source of Markdown files, whose files use `<details>`, `<kbd>` and the like; cleaning it in Rust keeps D47's rule that a file can't run or embed anything. Over (e): a setting is more to learn and test for little gain.
- **Rejected:** writing our own pre-pass for Pandoc's forms; accepting the gaps unguarded, where a trailing-colon fence swallowed the document; dropping raw HTML whole (GitHub's files lose their collapsible sections and keys).
- **Left out:** tool plugins (Dataview, MkDocs tabs), `==highlight==`, citations as anything but text.
- **Principles:** Familiarity (GitHub); Trust (no scripts; raw HTML cleaned in our own code); a lean core; D88. **Changes:** D47 (taken up). **Closes:** G35.
- **Reopen trigger:** Pandoc as an optional part is built.

### D226. The Markdown editor: a toggle or a split, and files in and out by upload and download (G36)
- **Question:** Which files may the Markdown editor write, when does it save, and what if the file changes on disk while it is open?
- **Options:** which files: (a) only the opened file, plus New through the Save dialog; (b) any `.md` in its folder and below; (c) anywhere. When: (a) on ⌘S; (b) automatically; (c) automatically with a version history. Outside changes: (a) reload, or warn when there are unsaved edits; (b) ignore.
- **Decision** (the Human, 2026-11-28 10:43–10:49), none of the options as offered:
  - A Markdown page opens in one view with an Edit/Preview toggle, as GitHub's file view has. The two can be split into two pages side by side in the lane, the preview updating live as the editor changes.
  - Files come in by upload: from the computer (the file picker or a drop) or from a web page (a link to a `.md`). They go out by download, through the browser's downloads, under the original file's name (`notes.md`, or `notes (1).md` when that name is taken in the folder).
  - The editor never changes the original file. Saving is downloading. Mako writes nothing else.
  - Closing a lane or quitting with edits not downloaded asks first: Download, Discard or Cancel.
- **Why:** The editor stays a viewer's companion, not a file manager: Mako never writes where the user didn't point it, so there is no conflict with outside edits and nothing to lose by a bad save. The toggle is GitHub's familiar form; the split gives the live preview.
- **Principles:** Familiarity (GitHub's toggle); Trust (Mako writes only downloads); Minimalism.
- **Closes:** G36.
- **Reopen trigger:** Downloading to save proves too slow in use (many small edits to one file).
- **Built in W5** (the Human, 2026-12-07): D233–D241 settle the editor's design; a download with no downloads folder is listed as failed (the Human, 2026-12-05 09:25, L4); a new, empty document comes from the launcher's New Markdown card, titled "Untitled" and downloaded as `Untitled.md`.
- **Changed by:** D240 and D247 (Reload and leaving a page ask too, not only closing and quitting); D245 (quitting asks through Mako's own Quit; the Dock's Quit, logging out and a termination signal still can't ask, and lose unsaved edits); D281 (saving is Save As… through the system's save panel, no longer a download; the opened file is still never written).

### D227. Trust at launch: as it was at quit, by a setting (changes D154)
- **Question:** D154 starts every launch untrusted. The Human found it annoying. Should the switch be remembered?
- **Options:** (a) remember it as it was at quit; (b) a setting, "At launch: as it was at quit / always untrusted", defaulting to as it was at quit; (c) as before, always untrusted.
- **Decision** (the Human, 2026-11-28 10:43–10:49; refined 2026-12-01): (b).
  - A first launch, with no settings file, is untrusted, with no notice.
  - If the setting can't be read (a bad value, an unreadable file, or a missing line in a current-version file, D230), Mako launches **untrusted** and posts a notice with **Trust now** and **Settings** (D229).
- **Why:** Since D201 a launch loads nothing until the user chooses, so starting trusted no longer signs a page in on its own: the switch is just already on when the user chooses. The setting keeps "always untrusted" for someone who shares a computer, under the master-switch principle. A failure to read the choice lands on the safer side, under the principle that Mako takes the safer path when it can't honour a saved choice.
- **Rejected:** for a setting that can't be read, falling back to "as it was at quit", which fails open.
- **Principles:** Trust is a customizable master switch; Solve loudly (then "take the safer path, and say so once"); Familiarity (browsers keep their state). **Changes:** D154 ("the switch is never stored").
- **Reopen trigger:** A shared-computer user is surprised by a trusted launch.

### D228. The table viewer: files only, read with Apache Arrow (G37)
- **Question:** Where does the table viewer's reading run, and on what?
- **Options:** (a) GlueSQL with Arrow; (b) DuckDB embedded; (c) Polars, trimmed to the formats used, in Rust; (d) DuckDB compiled to WebAssembly in the page; (e) Arrow alone, with no SQL; (f) Arrow with a SQL subset of our own. DataFusion was ruled out earlier as too large (the Human, 2026-11-27).
- **Decision** (the Human, 2026-11-28 11:07: (c); **changed** 2026-12-01 19:20 to (e) for W6, with the SQL engine left to M7): the viewer opens files (CSV, Parquet, JSON lines, Arrow IPC), not databases, read in Rust with Apache Arrow's readers (arrow-csv, arrow-json, arrow-ipc, parquet). Rows go to the page only as it scrolls; the data stays in Rust. The SQL engine for the query bar (M7) is an optional part, chosen when M7 is planned. Arrow Flight SQL (W8) is dropped for now: databases are a later addition, as a client whose Arrow results become one more table in the same grid.
- **Why:** W6's first task measured Polars at 91.5 MB added to a release build (63.7 MB at its minimum) against the 30 MB line the Human set, a stop; Arrow's readers add 15.0 MB, with first screens in milliseconds (`tests/measure/polars.sh` on the branch `w6/t1-polars`, `36f40c8`, not merged). Over GlueSQL and DuckDB: both are embedded databases, which the Human didn't want. Over the WebAssembly engine: a large script in our own page, with the data passing through the page.
- **Rejected:** Polars in the core (its size); GlueSQL and DuckDB (embedded databases); DuckDB as WebAssembly in the page (the data through the page).
- **Principles:** a lean core; Trust (the data stays in Rust); One thing well; Minimalism (files only, databases later).
- **Closes:** G37. **Drops for now:** W8 and its gate G38.
- **Reopen trigger:** M7's planning, for the SQL engine; or the Human wants databases.
- **Changed by:** D253 (the query bar's engine is a SQL subset of our own in the core; a full engine is a later optional part).

### D229. Notices live in a notice pane
- **Question:** Where do notices go, how do several show, and how do they leave?
- **Decision** (the Human, 2026-12-01 to 12-04):
  - **The bell.** A bell at the bar's right end, with a count badge, opens and closes a notice pane on the right. Escape closes it too; a click on the page doesn't.
  - **The pane floats** over the page and never narrows it. The Sidebar may be open at the same time.
  - **At launch,** the pane opens by itself once when there are launch notices, without taking the keyboard.
  - **Notices.** Each is a collapsed line that expands when selected.
    - Notices that only need acknowledging show a ✓ on their line.
    - Notices that need an answer show their buttons only when expanded.
  - **The top of the pane** has two buttons:
    - **Sort**, which flips between "Newest first" and "Oldest first";
    - **Acknowledge All**, greyed out when nothing awaits acknowledgement. It never answers a notice that needs an answer.
  - **Identical notices merge into one** with a count.
  - **A notice leaves** only when it is answered, acknowledged, or no longer true. There are no timers.
  - Notice kinds, their actions and their conditions form a closed set in Rust, and only the pane can act on them.
- **Why:**
  - Seeing every open notice at once, before deciding any, avoids regretting an early choice (the Human's concern about several notices at launch).
  - The bell is familiar.
  - Floating keeps pages usable at any window width.
  - Merging repeats stops a page from flooding the pane without hiding anything unseen.
- **Rejected:**
  - one notice at a time;
  - the "‹ n of m ›" pager;
  - a notice panel under the bar;
  - "Clear All" that answers notices with defaults, rejected for risk;
  - a maximum count, which makes notices vanish unseen;
  - only one pane open at a time, which is unfamiliar and closes the Sidebar;
  - a pane that pushes pages, which squeezes them in small windows;
  - notices as a Settings tab, which hides the count and puts actions far from the page;
  - a pop-up alert that fades, which needs a timer.
- **Principles:** Familiarity, Trust; no timers (D57).
- **Intended uses, not built:** a developer feed behind the Develop toggle (M13); a summary of what blocking caught.
- **Changes:** D141, D190 (the notice icon and its panel).
- **Reopen trigger:** the floating pane feels crowded beside the Sidebar.
- **Changed by:** D244 (the notice pane is the right pane's Notices tab, beside Downloads; the bell opens it at the tab most relevant).

### D230. Settings files carry a version, and migration fills only what's missing
- **Question:** What does a settings file from before a setting existed mean, and how is it brought up to date?
- **Decision** (the Human, 2026-12-04):
  - `settings.toml` is version 3. Versions 1 and 2 are older: version 1 came before this rule, and version 2 before passwords in addresses (D215).
  - Reading an older version fills each **missing** key with its default and saves the file at once. Bad values stay as written and are reported as damage.
  - In a current-version file, a missing key is damage and is reported one by one.
  - Saves write a temporary file and rename it, so a failed save never loses the file.
- **Why:** A file that predates a setting is a cause to fix once (migration), not a case for every launch to guess at.
- **Rejected:** treating a missing line as unset for ever.
- **Principles:** Solve loudly (then "take the safer path, and say so once").
- **Reopen trigger:** None.
- **Changed by:** D252 (version 4); D267 (an older file's missing key is read by what its own version required, so filling is no longer always silent, and a file that asks is left as it is until a save).

### D231. The Markdown viewer's reach and its reader
- **Question:** What may a Markdown page load and open, from where may one be opened, and how are its files read without a stalled disk holding the browser?
- **Options, the reader** (the Human, 2026-12-01): (a) one reading thread per Markdown view; (b) a shared pool, with a worker counted stuck after 5 seconds; (c) a shared pool with a limit on its queue; (d) a worker per disk; (e) cancellable reads.
- **Decision:**
  - **Its own scheme.** A Markdown page is served on our own scheme (`mako-md://local/<path>`), never as a `file:` page. Rust answers each request after resolving the path, symbolic links included, and refuses anything outside the file's folder and below. Only the page and the folder's images are served. Files are opened, then checked by the opened file's real path.
  - **No scripts:** JavaScript is off in the view, and every answer carries a strict policy naming no script source.
  - **Caps:** the file at 4 MiB, an image at 32 MiB, and a page's images together at 64 MiB.
  - **From a Markdown page. Changed** (the Human, 2026-12-05 06:47): a link to another `.md` opens wherever the file is, judged by its real path, as a link to a table does (D232). Until then it was the file's own folder and below. A Markdown page runs no script, so nothing can steer the user's click.
  - **From a local web page:** a user's click in its main frame opens a `.md` wherever it is, judged (D88 as changed 2026-12-05). Until then it was the page's own folder and below.
  - **A lane made from a link** is checked again when it opens, and stays checked after a restart and when reopened (the Human, 2026-12-04: nothing changes over a restart). `navigator.toml` version 6 marks such a page (`link`); older files read with no marks. A page the user names (typed, dropped, picked) is unmarked. A lane made from a link to a table file is checked the same way, with the same marks (W6); one whose address can't be placed doesn't open.
  - **The reader: (a)**, one reading thread per Markdown view, so a stalled disk stalls only the page that reads it.
- **Why:** Isolating the cause over detecting it: it needs no number anyone picked, and no timer. A thread stuck on a dead mount stays until its read returns, which is stated as the cost (`src/wrapper/mod.md`, "One reader per view").
- **Rejected:** (b), a timer, and arbitrary; (c), arbitrary; (d), more code for little gain; (e), not possible on hung mounts; for a lane restored from a link, opening it as a typed address is (it changed over a restart); for a Markdown page's links, its own folder and below (unfamiliar, and the page can't steer a click).
- **Principles:** Trust; no timers (D57); D86 (fix causes).
- **Reopen trigger:** None.

### D232. Which files open as a table, and how
- **Question:** Which files open in the grid by themselves, and how does JSON get there?
- **Options:** not recorded beyond the one rejected below.
- **Decision** (the Human, 2026-12-04 08:01–08:09, option (c) of those put):
  - **CSV, Parquet and Arrow** (`.csv`; `.parquet` or `.pq`; `.arrow`, `.ipc` or `.feather`, in any letter case) open in the grid by every way in: a typed `file:` address, a drop on the launcher or the address field, the drop card's picker, the Table card's picker, and a local page's link (D88). The Table card's picker lists only these.
  - **JSON** is not opened as a table by itself: it opens as text, as WebKit shows it. **Open as Table** is in the View menu (Linux: the ☰ menu) and the right-click menu, enabled only on a local JSON page shown as text.
  - **Not remembered over a restart** (the Human, 2026-12-04 20:15): a JSON page opened as a table reopens as text. Rejected: a saved `view` field (a format change) and a marker in the address.
  - **From a Markdown page** (the Human, 2026-12-04 20:29): a link to a table file opens in the grid, wherever the table is, judged, as a local web page's does.
- **Why:** Most JSON isn't a table (only newline-delimited JSON is), and opening it in the grid showed an error where the browser used to show text.
- **Rejected:** JSON opening in the grid by itself, as W6's third task first built it.
- **Principles:** Familiarity (a JSON file looks as it does in other browsers).
- **Reopen trigger:** None.
- **Changed by:** D278 (a `.tsv` file opens by itself too, and the Table card lists it; a CSV whose header has semicolons and no comma is read with semicolons); D279 (JSON that is a list of records opens in the grid by itself, and a page switches either way).

### D233. The Markdown editor is a plain text area in a page of ours (W5, E1)
- **Question:** What does the Markdown editor edit in?
- **Options:** (a) a plain text area in a trusted page of our own. The other options put in W5's planning are not recorded here.
- **Decision** (the Human, 2026-12-04, E1): (a). Monospace, Tab inserts a tab, the engine's own undo, and dragging text within the editor allowed (the Human's small rulings). The page is a trusted view, as the terminal's is: bundled, with a message channel whose every message is read into a closed set before Rust acts on it (D7).
- **Why:** The text area is the engine's own control: typing, selection, undo, input methods and accessibility come with it, with no package added. A trusted page of ours keeps the file's text out of any web page.
- **Principles:** Trust (Let it do its job: the engine's control); Minimalism (no editor package); Security (the text in a level-1 view).
- **Reopen trigger:** syntax colours are wanted (left out of W5).

### D234. A split's preview redraws on every change, one render at a time (W5, E2)
- **Question:** When does the preview beside the editor redraw?
- **Options:** (a) on every change, with at most one render running and exactly one more for changes made during it, no timer. The other options put are not recorded here; a pause or debounce would need a timer, which D57 rules out.
- **Decision** (the Human, 2026-12-04, E2; kept for the split only, 2026-12-05): (a), in a split only. An unsplit preview renders when the user switches to it, never as the text changes. The engine's reload keeps the preview's scroll.
- **Why:** The preview keeps up as fast as rendering allows and never falls more than one render behind, with no number anyone picked. Live preview is what the split is for; an unsplit preview isn't seen while editing.
- **Principles:** no timers (D57); Familiarity (a live preview).
- **Reopen trigger:** rendering a large file makes typing lag.

### D235. The Markdown page's bar (W5, E3)
- **Question:** Where do a Markdown page's Edit · Preview, Split and Download controls go?
- **Options:** (a) a small bar at the top of the Markdown page. The other options put are not recorded here.
- **Decision** (the Human, 2026-12-04, E3): (a). Edit · Preview as one toggle, then Split and Download, in greys. In Preview the editor's page is cut to its bar over the rendered page.
- **Why:** GitHub's file view puts its Preview and Code toggle at the top of the file; the controls sit with the page they act on, not on the browser's bar.
- **Principles:** Familiarity (GitHub); the colour rule.
- **Reopen trigger:** None.
- **Changed by:** D281 (Download is now Save As…, through the system's save panel).

### D236. One set of edits per file, shared by every page showing it (W5, E4)
- **Question:** When two pages show the same file (a split's two halves, or the same file in two lanes), whose edits are they?
- **Options:** (a) one set of edits per file, held in Rust and shared by every page showing it. The other options put are not recorded here.
- **Decision** (the Human, 2026-12-05, E4): (a). The pages never talk to each other: each sends its edits to Rust, and Rust sends the others the text. A page made from a link has a text of its own, read through its own check, so a page the user named never fills a text a link's page then shows (the review of ed2961e). Proposed as a principle, "one state per file"; declined by the Human (2026-12-07): it is this design decision about a file's content, not a rule for everything a page shows.
- **Why:** One file is one document: two pages of it can't disagree, a download writes the one text, and the unsaved-edits question is asked once per file. Pages that don't talk keep D7's rule that a page reaches only the browser.
- **Principles:** Simplicity; Security (D7).
- **Reopen trigger:** two independent copies of one file are wanted, for example to compare.

### D237. A split is kept over a restart; unsaved edits are not (W5, E5)
- **Question:** What of a Markdown page's mode and edits outlives a restart?
- **Options:** (a) the layout kept, each half with its mode, and the edits lost (D226). The other options put are not recorded here.
- **Decision** (the Human, 2026-12-05, E5): (a). `navigator.toml` version 7 adds a page's `mode` (`edit`, `split-edit`, `split-preview`; none is Preview); version 6 files read with no modes. A new document isn't saved at all.
- **Why:** The arrangement is the user's and is kept, as lanes and sections are (D201). Edits kept by Mako would be a write Mako makes on its own, which D226 rules out: saving is downloading.
- **Principles:** Familiarity (the arrangement kept); Trust (Mako writes only downloads, D226).
- **Changes:** `navigator.toml` (version 7, after D231's version 6).
- **Reopen trigger:** users lose edits to a restart they didn't choose.

### D238. The split: the editor keeps the bar, the preview has none (W5, E6 and the split design)
- **Question:** In a split, which half has the bar, and what does each button do there?
- **Decision** (the Human, 2026-12-05 06:22–06:41, E6 settled by the split's design): the editor, on the left, keeps its bar, with Edit and Preview greyed, Split active (it unsplits, closing the preview and leaving the editor in Edit) and Download active. The preview, on the right, has no bar. Split is greyed when the lane already holds three pages (D177). Closing either half, or dragging it away, leaves the other in its own mode.
- **Why:** One bar per split, on the half that edits, so nothing is shown twice; the preview is read, not driven.
- **Principles:** Simplicity.
- **Reopen trigger:** None.

### D239. The editor's keys (W5, E7)
- **Question:** Which keys toggle Edit and Preview and download?
- **Decision** (the Human, 2026-12-05, E7, by D166): ⇧⌘P on the Mac and Ctrl+Shift+P on Linux toggle Edit and Preview (GitHub's key), as View's Show Editor or Show Preview. ⌘S and Ctrl+S download, as File's Download Markdown.
- **Why:** D166: a key that exists in one place keeps its meaning there. GitHub's toggle key is the one its users know, and Save's key is Download here, as saving is downloading (D226).
- **Principles:** Familiarity. **Changes:** D166 (two keys added for the Markdown viewer).
- **Reopen trigger:** None.
- **Changed by:** D281 (Download is now Save As…, through the system's save panel).

### D240. Reload with unsaved edits asks first (W5, E8)
- **Question:** What does Reload do to a Markdown page whose file has unsaved edits?
- **Options:** (a) ask, as closing does. The other options put are not recorded here.
- **Decision** (the Human, 2026-12-05, E8): (a). Reload asks whenever the file has unsaved edits, the last page showing it or not, since Discard drops the one text every page of the file edits (D236). Without edits, Reload renders the preview again from the text being edited, or reads the file.
- **Why:** Reload is where a browser user expects to lose a page's state, and an editor asks before losing a document's edits; asking meets both.
- **Principles:** Familiarity.
- **Reopen trigger:** None.

### D241. Edited with line feeds, downloaded with the file's own line endings (W5, E9)
- **Question:** A file of carriage-return line feeds: what does the editor hold, and what does a download write?
- **Options:** (a) edit with line feeds alone; download with the file's own line endings. The other options put are not recorded here. Holding the carriage returns in the editor isn't one: the engine's text area turns every carriage return and line feed into a line feed, so the page's copy and Rust's would differ at every line.
- **Decision** (the Human, 2026-12-05, E9): (a). A file read with `\r\n` lines is downloaded with them; one with none is downloaded with line feeds. What reading changed for good stays changed: a bad byte is U+FFFD, a lone carriage return a line feed, and a file of mixed endings comes back with `\r\n` throughout.
- **Why:** An unedited download of a Windows file is the same bytes again, and the editor works on the text as the engine holds it.
- **Principles:** Familiarity (editors keep a file's line endings); Trust (the engine's text area as it is).
- **Reopen trigger:** a file of mixed endings needs them kept.

### D242. Settings in tabs: General and Trust (W5 amendment)
- **Question:** The Settings window's groups had grown taller than the window. How are they arranged?
- **Decision** (the Human, 2026-12-05 09:25): a row of tabs at the window's top, showing one panel at a time. **General** holds the General group (Home address, Downloads folder, Default zoom, Appearance) and, on the Mac, the Terminal group (Option as Meta). **Trust** holds the Trust group (At launch and the members) and the Block lists group. An Extensions tab comes with the Extensions milestone, and Develop later (M13). As built: the window opens at General, and a notice's Settings button opens it at the tab its setting is on; the window is as tall as the taller panel, so choosing a tab never changes its size (the Agent's choice, not checked against any one app); the tab is never saved.
- **Why:** Tabs are the familiar form of an app's settings window (Safari's), and they leave room for the tabs to come.
- **Principles:** Familiarity.
- **Changes:** D206 (groups in one window become tabs); M6's T35, the Settings window's sections (its layout).
- **Reopen trigger:** a tab's panel needs to scroll at the window's size.
- **Changed by:** D250, D251 (General's Terminal group is on both systems: Shell, Font and Font size; Option as Meta stays the Mac's).

### D243. Linux's ☰ menu: a short top level of submenus (W5 amendment; reverses D188's "sections, not submenus")
- **Question:** With every command in it, Linux's ☰ menu of sections was taller than an 800 px window, so it scrolled under the bar, and it grew with every command. How should it be arranged?
- **Options:** (a) keep one menu of sections, every item one press away (Firefox's and Chrome's ☰ menus); (b) a short top level of submenus mirroring the Mac's menu bar, then Settings…; (c) hide what never applies to the page's kind and grey what doesn't apply now.
- **Decision** (the Human, 2026-12-05 09:25): (b) and (c). The top level is File, Edit, View, History, Window and Help, then Settings…, then Quit (D246). A submenu opens in place, in the same box, with a "‹ File" header row that goes back (GNOME's popover menus). An item that can never apply to the active viewer's kind is hidden, and one that applies but not now is greyed. The Mac's menu bar is unchanged, and greys only. **Done differently:** the plan had submenus slide in; as built nothing slides, because GTK's slide is an animation and the page has no timers (the Agent's choice; the Human, 2026-12-07: OK as built, to revisit).
- **Why:** The menu stays one screen tall at the window's minimum size and doesn't grow with each command; it mirrors the Mac's menus, so the two systems keep one arrangement; hiding by kind keeps a submenu to what can ever act there.
- **Rejected:** (a), for its height.
- **Principles:** Familiarity (GNOME's apps' main menu); Simplicity (one arrangement on both systems); no timers (D57).
- **Changes:** D188 (its "sections, not submenus"); D180 (Linux's menu).
- **Reopen trigger:** a submenu grows too tall for the minimum window.

### D244. The right pane: Notices and Downloads, one bell (W5 amendment)
- **Question:** The bar had a Downloads button with its panel and a bell with the notice pane. Should they stay apart?
- **Options:** (a) keep them apart, as before; (b) one pane on the right with two tabs, Notices and Downloads, opened by one button.
- **Decision** (the Human, 2026-12-05 10:31): (b). The pane floats over the page area's right edge as the notice pane did (D229), with tabs in the Sidebar's style. The bell is its one button: it counts open notices on its badge and draws the downloads under way as one thin progress track. A download starting opens nothing. As built: the bell opens the pane at Notices while any notice is open, else at the tab shown last; Show Downloads opens it at Downloads; a notice at launch at Notices; the last tab is kept in memory only.
- **Why:** One place on the right for what the browser has to tell, and one fewer button on the bar. A download that opens a pane by itself takes the user's eye from the page; the bell's track says it is under way.
- **Rejected:** (a).
- **Principles:** Simplicity; Familiarity (Safari's toolbar shows downloads' progress on its button).
- **Changes:** D104, D171 and D172 (the Downloads button and its panel); D229 (the notice pane becomes the right pane's Notices tab).
- **Reopen trigger:** users miss a download because nothing opened.

### D245. Quit asks about unsaved edits: Mako's own Quit on the Mac (W5 amendment)
- **Question:** The Mac's predefined Quit (AppKit's `terminate:`) ends the app with no word to the browser before its loop ends, so it can't ask about unsaved edits (D226). How does ⌘Q ask?
- **Options:** (a) keep AppKit's predefined Quit, losing edits at ⌘Q; (b) Mako's own Quit item in its place, running the same questions as closing the window.
- **Decision** (the Human, 2026-12-05 12:00): (b). ⌘Q and Quit Mako ask about each file with unsaved edits in turn, one question per file over a page showing it, as a Mac document app does when it quits; Cancel on any stops the quit. The item is titled "Quit Mako", as every Mac app's is (confirmed during the review, 2026-12-06/07). AppKit's quit from outside the menu bar (the Dock's Quit, logging out) and a termination signal still don't ask: the browser hears of them too late, and edits are lost there.
- **Why:** D226 says quitting with edits not downloaded asks first; only an item of Mako's own can.
- **Rejected:** (a), against D226.
- **Principles:** Familiarity (TextEdit's quit); D226.
- **Changes:** D180 (the Mako menu's Quit is Mako's own item).
- **Reopen trigger:** a public way to hear AppKit's terminate in time, so the Dock's Quit can ask too.

### D246. Quit on Linux: Ctrl+Q, at the foot of ☰ (W5 amendment)
- **Question:** Linux had no Quit item or key. Where does it go?
- **Decision** (the Human, 2026-12-05 12:00): Quit, Ctrl+Q, at the foot of the ☰ menu (D243), titled "Quit" as GNOME's apps title it (confirmed during the review). It asks as the Mac's does (D245). Ctrl+Q is reserved: a page can't take it, as in Firefox there.
- **Why:** GNOME's apps and Linux browsers have Quit at the foot of their main menu with Ctrl+Q; reserving it keeps a page from stopping the quit.
- **Principles:** Familiarity.
- **Changes:** D166 (Ctrl+Q added to the reserved set); D180 (Linux's menu).
- **Reopen trigger:** None.

### D247. Leaving a page with unsaved edits asks first (W5 amendment)
- **Question:** An address typed over a Markdown page with unsaved edits replaced it and lost them with no word. Should leaving ask?
- **Decision** (the Human, 2026-12-05 12:03, task 12; widened and refined during the review, 2026-12-06/07): leaving a page in its own place asks as closing it does, whenever the change would leave a text with unsaved edits shown by no page: an address typed or dropped in the bar, a suggestion chosen under the field (both confirmed during the review), Home, and a link in its preview to another Markdown file. A refused address asks nothing. Back and Forward never leave a Markdown page. **Cancel** gives the address field back with the text typed and the caret or selection exactly as it was at Return (the Human, 1c); a chosen suggestion's text comes back with the caret at its end. A Download that fails over a page whose view has since gone doesn't reopen the field (accepted).
- **Why:** Whatever loses the edits, the user is asked first, as a browser asks before a page with a leave handler is left.
- **Principles:** Familiarity; D226.
- **Changes:** D226 (leaving asks, not only closing and quitting).
- **Reopen trigger:** None.

### D248. The unsaved-edits question as built (W5)
- **Question:** What exactly is asked, and what do its answers do?
- **Decision** (W5 task 4; the rulings during the build and the review, 2026-12-06/07): the Mac's save question, as TextEdit asks it, with Download for Save: the file's name in the heading and, under it, what Discard does; **Download** (the default, Return), **Discard**, **Cancel** (Escape), in the page's dialog box. The heading wraps within the box, so a long name is shown whole (the Human's look, 2026-12-07). Download waits for its download and takes the step again; if it fails the step isn't taken. Discard drops the text, and every page of the file reads it again; on a never-saved new document it empties the text with nothing read, and the step goes on: a close closes it (confirmed), and Reload's Discard leaves it open in Edit, emptied. A text has unsaved edits while an edit has been applied since it was read or since the last download of it that succeeded; undoing every edit is more edits.
- **Why:** The familiar question for losing a document's edits; one question per file can say which file it means.
- **Principles:** Familiarity (TextEdit); D226.
- **Reopen trigger:** None.
- **Changed by:** D281 (Download is now Save As…, through the system's save panel).

### D249. Links in the terminal (W1)
- **Question:** Which links in a terminal open, how, and where?
- **Options:** (a) only links a program marks (OSC 8); (b) marked links and URLs found in the text, opened with ⌘-click (Mac) or Ctrl-click (Linux), in a new lane that is selected; (c) as (b), opening beside the terminal in a split.
- **Decision** (the Human, 2026-12-07): (b).
- **Why:** As Terminal.app, iTerm2 and GNOME Terminal do; a plain click still selects text. The link takes the path every typed address takes, so the trust switch, the local-file rules (D88) and every refusal apply unchanged. Over (a): most tools print plain URLs. Over (c): surprising, and a lane may already hold two pages.
- **Principles:** Familiarity; Security.
- **Reopen trigger:** a link opened this way reaches something a typed address can't.
- **Changed by:** D260 (a link that reaches what a page's link may not, a `file:` address or this machine or the local network, asks before it opens, so the typed rules no longer apply unchanged: they apply after the answer); D261 (hovering shows the link's real target).

### D250. The terminal's shell (W1)
- **Question:** Can the user choose the shell a terminal runs?
- **Options:** (a) a Shell setting, empty meaning the account's shell; (b) a shell and its arguments; (c) no setting.
- **Decision** (the Human, 2026-12-07): (a). A Shell field in Settings › General › Terminal; empty, the default, runs the account's shell. A path that isn't a runnable file falls back to the account's shell with a notice. The chosen shell starts as a login shell, as the account's does.
- **Why:** It covers people who use another shell, with nothing to learn. Over (b): argument quoting for little gain. Over (c): changing it for every terminal app with `chsh` is the only way, and W1's claim names shell settings.
- **Principles:** Familiarity.
- **Reopen trigger:** a shell needs arguments a login shell doesn't take.

### D251. The terminal's font (W1)
- **Question:** What of the terminal's font can the user set?
- **Options:** (a) the size, and a family chosen from the installed monospace fonts; (b) the size only; (c) the size, and a family typed by name.
- **Decision** (the Human, 2026-12-07): (a); (b) was the named fallback had listing fonts been slow to build.
- **Why:** What every terminal offers. Over (c): a typo silently falls back.
- **Principles:** Familiarity.
- **Reopen trigger:** None.

### D252. `settings.toml` version 4 (W1)
- **Decision** (W1, 2026-12-07, following D230): version 4 adds the terminal's shell (`shell`), font family (`terminal-font`) and font size (`terminal-font-size`), and while a question is open, the settings still to ask about (`ask`, D267). Versions 1–3 are read as D267 says.
- **Why:** D230's rule: a new setting comes with a new version, so a file's version says which keys it must hold.
- **Principles:** Solve loudly (then "take the safer path"); Familiarity.
- **Changes:** D230.
- **Reopen trigger:** None.
- **Changed by:** D267 (what an older file's missing key means, which this entry first held).

### D253. The table viewer's query engine: a SQL subset of our own (M7; reopens D228)
- **Question:** What runs the table viewer's queries?
- **Options:** (a) a subset of our own: the `sqlparser` crate and Arrow's compute kernels; (b) DataFusion, trimmed; (c) Polars, trimmed; (d) a full engine only as an optional part.
- **Measured** (2026-12-07, stripped release builds over 21.3 MB; `tests/measure/w7.sh` on `w7/t1-measure`): DataFusion 56 with only `sql`, +108.0 MB; Polars at its minimum, +63.7 MB (W6, D228); the subset's sort and filter with `sqlparser`, +7.75 MB (+12.12 MB had it used `arrow_cast::cast`, which it doesn't need). That was the task's probe (`tests/measure/w7_probe.rs`); the viewer as built (its estimate's decoders, saved queries) has not been measured again.
- **Decision** (the Human, 2026-12-07 21:17): (a) in the core. A full engine comes later as an optional part (Extensions); whether DataFusion or Polars is open (G42).
- **Why:** Only the subset fits the 30 MB line. The parser is real SQL grammar, so the subset can grow toward SELECT without being rewritten.
- **Rejected:** DataFusion and Polars in the core (their size).
- **Principles:** A lean core.
- **Reopen trigger:** the subset can't do what people need and no optional part offers it.
- **Its packages:** D268.

### D254. M7 is sort and filter (M7)
- **Decision** (the Human, 2026-12-07 21:17): M7 sorts from the column headers and filters from the query bar in SQL's WHERE syntax, kept small: comparisons (`=`, `!=`, `<`, `>`, `<=`, `>=`), AND, OR, NOT and parentheses, LIKE for contains, starts with and ends with, and IS NULL for empty cells. Not in M7: SELECT, joins, editing (Table editing, later) and keeping a query over a restart.
- **Why:** The spreadsheet basics first, within a week, each a step toward SQL.
- **Principles:** Minimalism.
- **Reopen trigger:** None.
- **As built:** `LIKE` is SQL's whole pattern (`%`, `_`, and `ESCAPE`), which covers contains, starts with and ends with; also `<>`, `NOT LIKE`, `IS NOT NULL` and an optional leading `WHERE`. Anything else is an error in words.
- **Changed by:** D269 (LIKE's case; `ILIKE` refused), D270 (LIKE on a column that isn't text), D271 (a column name's case), D272 (a value of another kind than its column), D273 (NaN and -0), D274 (a filter's length).

### D255. The query bar is the filter field (M7)
- **Question:** The query bar shows the selected cell's value. Does it keep that job?
- **Options:** (a) the bar becomes the filter field; (b) it shows the cell until clicked into; (c) a second field beside it.
- **Decision** (the Human, 2026-12-07 21:23): (a). In its place the grid shows values better: the selected cell's row and column are highlighted, and a long value is shown whole.
- **Why:** One job per control, and the bar is ready for fuller SQL.
- **Principles:** Simplicity.
- **Reopen trigger:** None.
- **Built as:** D275 (the row and column band) and D276 (the grown cell).

### D256. A table is sorted or filtered whole if it fits in memory (M7)
- **Decision** (the Human, 2026-12-07 21:23 and 21:29): before a sort or filter reads a table whole, its estimated size in memory is compared with the memory available at that moment; if it fits, it is read, and if not, the sort or filter is refused with a notice. There is no fixed cap.
- **As built** (M7 tasks 1 to 3; settled in build by the Agent under this decision): the estimate is an upper bound from what the file says about itself, never a sample that could fall short (CSV, TSV and NDJSON: rows and columns counted and bytes checked over the whole file; Parquet: its footer, and where that doesn't say, its pages' headers and dictionary pages; Arrow IPC: its batches' decoded sizes). A Parquet file it can't bound is refused, as Mako can't tell how much memory it would need. The read asks for 4.5 times its estimate; each sort and each filter then asks for 2.0 times its own. Every reservation is held in one pool for the process, shared by every table, and checked against the memory available less what is reserved, so two tables can't count the same memory.
- **Measured:** 4.5 was chosen at task 1 above the worst peak of its probe, 3.96 times the estimate, a probe that joined and copied the table. On the built code the worst whole-process peak over a read, a sort and a filter is 2.57 times the estimate, and a sort alone 1.12 times its own; 2.0 keeps 4.5's margin over 2.57 (1.75 × 1.12 = 1.96, rounded up). These are seven files on one Linux machine (`table.md`, "The whole table" and "Available memory"); the filter's estimate is reasoned, not measured, and nothing has been measured on a Mac.
- **Why:** No arbitrary limit, and no crash from a table that can't fit.
- **Reopen trigger:** a table that passed the check runs the browser out of memory.

### D257. A sort or filter isn't kept over a restart (M7)
- **Decision** (the Human, 2026-12-07): the page reopens on its file, unsorted and unfiltered, with an empty bar. Saved queries (D259) are kept; the query in the bar is not.
- **Reopen trigger:** None.

### D258. Every header sorts; several sorted headers make a multi-sort (M7)
- **Decision** (the Human, 2026-12-07 21:29): clicking a header cycles its column through ascending, descending and unsorted. Every sorted column applies at once, in the order its header was first clicked, so two sorted headers are a two-column sort. A sorted header shows its arrow and, when more than one is sorted, its number in that order. No modifier keys.
- **Why:** Every column has a header and every header can sort; nothing else to learn.
- **Principles:** Simplicity; Familiarity.
- **Reopen trigger:** None.

### D259. Saved queries (M7)
- **Decision** (the Human, 2026-12-07 21:23): a query in the bar can be saved under a name, suggested under the bar as one types, and run when chosen; saved queries are kept in `queries.toml`, read and saved as `favorites.toml` is. Their design (one list for every table or one per file; how they are named, chosen and removed) comes to the Human before they are built (M7 task 6).
- **Reopen trigger:** None.
- **Changed by:** D277 (the design: every filter that runs is saved, named by its text, in one list; nothing is saved under a name).

### D260. A terminal's link that reaches past a page asks first (W1)
- **Question:** A terminal's link takes a typed address's standing (D249), so a link a program prints, its target hidden behind OSC 8 text, can reach what a page's link may not: a `file:` page, or a request to this machine or the local network. Should such a link open, be refused, or ask?
- **Options:** (a) open it, as D249 has it; (b) give output links a page link's rules, refusing those; (c) ask before opening one, naming where it leads.
- **Decision** (the Human, 2026-12-08 20:12–20:20): (c). A link to a `file:` address, or to this machine or the local network, asks in the terminal, with Open and Dismiss, naming the address as it would open; Open opens it as D249 says. One question per terminal; nothing is remembered, so the next click asks again. Any other link opens at once.
- **Why:** The user decides, told where the link really leads. Over (a): an output line could open a local page with a typed address's standing, unseen. Over (b): it refuses links people use, such as `ls --hyperlink`'s and a local server's address.
- **Principles:** Solve loudly (asking instead of refusing, which the Human ruled it covers); Security.
- **Changes:** D249.
- **Reopen trigger:** None recorded.

### D261. A terminal link's hover shows its real target (W1)
- **Question:** An OSC 8 link's text and its target can differ. How does the user see where it leads before a click?
- **Options:** (A) hovering shows the target; (B) output links get a page link's rules; (C) accept it as it is.
- **Decision** (the Human, 2026-12-08 20:12–20:20): (A); (B)'s job went to D260's question. The hover shows the address that would open: the whole host however long, a password masked, hidden and bidi characters as their codes, the rest cut in the middle past 200 characters. A link that won't open shows "Won't open:" and why. The hover and the opening read one decision, so they can't disagree.
- **Why:** A link's text is the program's; its target is what opens. Browsers show the target on hover too.
- **Principles:** Familiarity; Security.
- **Reopen trigger:** None.

### D262. A web page's `file:` links ask (W1 amendment)
- **Question:** WebKit refuses a web page's link to a `file:` address with no word (D20). Should the user's click on one ask instead, and should other local navigations?
- **Options:** (a) only `file:` links the user clicks ask; (b) those and clicked links to this machine or the local network; (c) every local navigation a page makes (links, redirects, forms).
- **Decision** (the Human, 2026-12-08 20:38: before the demo; 20:51: (a)). The anchoring script reports the user's own click on a `file:` link in the top-level page through `makoGuard`, on both systems (D184 as changed); the browser asks in the right pane, naming the page's site and the file, with Open and Dismiss, and Open opens the address as typed. A page's links, redirects and forms to the local network open as before (D20). As built: a report is taken only against the page the browser has committed, and the question lasts while that page is shown; a link the typed checks refuse is refused with its notice and never asked about.
- **Why:** A refusal with no word left the user stuck; the question says where the link leads and lets them choose. Over (b) and (c): local-network navigations open today, so asking would add questions where there were none, and more to build before the demo.
- **Rejected for now:** (b) and (c).
- **Principles:** Solve loudly; Security (the click is the user's, judged in Rust; nothing opens without Open or a remembered answer, D263).
- **Changes:** D20 (a `file:` link left to WebKit); D88 ("a web page's links never open a local file"); D184 (`makoGuard`'s messages).
- **Reopen trigger:** After the demo: which local navigations ask, (b) or (c), reconsidered alongside the Chromium track's asking (the Human, 2026-12-08 20:51).

### D263. What an Open on a web page's `file:` link is remembered for (W1 amendment)
- **Question:** Is the answer to a page's `file:` link question remembered, and for what?
- **Options:** (a) nothing: every click asks; (b) remembered only while the switch is trusted, a flip to untrusted forgetting it. Within (b): (1a) per site, for any `file:` link from it; (1b) per site and exact file.
- **Decision** (the Human, 2026-12-08 20:25: (b); 2026-12-09 08:13: (1b)). While trusted, Open keeps the pair of the asking page's origin and the file's address, as the typed checks normalised it, in memory only. A click on that file from that site opens with no question, where the click would open it. Another file, or the same file from another site, asks. A flip to untrusted forgets every pair; untrusted, nothing is kept; a relaunch starts with none. A sandboxed page (origin `null`) is never remembered, and a click made by a key always asks.
- **Why:** Remembering is a looser form, so it follows the switch, and untrusted keeps nothing, as the shield's one rule says. Over (1a): one Open would let the site open any file it names (the design note from W1's review, 2026-12-08); per file, an answer vouches for that file alone.
- **Rejected:** (a), a question again for a file already allowed; (1a).
- **Principles:** Trust is a customizable master switch; the shield's one rule; Solve loudly (an answer is remembered).
- **Reopen trigger:** None recorded.

### D264. Modified clicks on a web page's `file:` link ask, and open behind (W1 amendment)
- **Question:** A plain click on a page's `file:` link asks (D262). What do a middle click, a ⌘- or Ctrl-click and ⌘- or Ctrl-Return do?
- **Options:** (a) ask too, and Open opens behind, as those clicks open any link (D166); (b) refuse them, as a page's `file:` link opened behind was.
- **Decision** (the Human, 2026-12-09 21:19, 1a): (a). Open makes a lane that waits behind the page's, named by the link's text (D218), and loads the address as typed when selected; a remembered file (D263) opens behind with no question. A click with another modifier (Shift, Alt; ⌘ on Linux; Ctrl+⌘ on the Mac) is not asked about, and WebKit refuses it.
- **Why:** A link opened behind opens what a click would (D166, D88 as changed). Refusing only the modified clicks while the plain one asked was inconsistent (W1's milestone code review).
- **Principles:** Familiarity; Solve loudly.
- **Reopen trigger:** None.

### D265. A link dropped on a terminal is typed as one quoted word (W1)
- **Question:** D221 makes a dropped file its quoted path, and dropped text goes through the paste check. What does a dropped link become?
- **Options:** (a) typed bare, as text, through the paste check; (b) quoted for the shell as one word, as a file's path is.
- **Decision** (the Human, 2026-12-08 19:20): (b). A link holding `;curl x|sh` or `$(…)` is one argument and runs nothing, even after Return. A local `file:` URL (no host, or `localhost`) is still its path.
- **Why:** Bare, the shell reads a link's `;`, `|` and `$(`, so a crafted link could run a command at Return; quoted, it is an argument.
- **Principles:** Security (Harden it); Familiarity.
- **Changes:** D221.
- **Reopen trigger:** None.

### D266. Drops refused for a shell Mako can't quote for (W1)
- **Question:** A dropped file or link is quoted for the terminal's shell (D221, D265). What of a shell whose quoting Mako doesn't know, such as tcsh and csh, which expand `!` even inside single quotes?
- **Options:** (a) refuse a file or a link dropped on it, saying why in the terminal, while text still goes through the paste check; (b) quote as for POSIX `sh`; (c) type it bare.
- **Decision** (2026-12-08, settled by the principle then named "Take the safer path, and say so once", now Solve loudly — no separate ruling needed; the Human, 2026-12-11 21:01: the rule covers it): (a). The shells Mako quotes for are known by the program's name: bash, zsh, ksh, ksh93 and mksh; fish; and sh, dash, ash, BusyBox, yash and posh, for which a name needing an escape is refused too. The shell judged is the one the terminal started, not one run inside it.
- **Why:** A wrong quoting could run part of a name; the review found tcsh unsafe under (b). Refusing with a reason is safe and says so; text needs no quoting.
- **Rejected:** (b), tcsh's `!`; (c), a name could run.
- **Principles:** Solve loudly (refuse rather than guess, and say why); Security.
- **Changes:** D221.
- **Reopen trigger:** a shell people use is refused often enough to be worth quoting for.

### D267. What an older settings file's missing key means (W1)
- **Question:** D230 fills every key an older `settings.toml` lacks with its default, silently. A key the older version itself required, missing, is damage, not age; filled silently, a damaged At launch would launch as it was at quit. What does a missing key mean in an older file?
- **Options:** (a) as D230: every key an older file lacks is its default, silently; (b) by the file's version: a key the version came before is its default, silently, and a key the version required is damage.
- **Decision** (the Human, 2026-12-07 23:41–23:44, and on W1's review, 2026-12-08): (b). What each version required is what Mako wrote in it: version 1 nothing; version 2 its seven keys and the members blocking, site data and history; version 3 those and passwords in addresses. At launch or a trust member so missing is a question: the setting holds its safe value (Always untrusted; the member's safer form), the right pane asks with the setting's two choices, and only an answer settles it, there or in Settings. Any other required key so missing is damage at its default, as in a current file. As built: a file that asks is left as it is, so the next launch asks again; once another change is saved, version 4 keeps the open questions in `ask`, so a save can't settle them silently; an `ask` that can't say which are open asks every trust setting.
- **Why:** The user, not a silent default, decides what a damaged file meant, and until then Mako takes the safer path. Over (a): a damaged older file could launch trusted with no word.
- **Rejected:** (a).
- **Principles:** Solve loudly (the safer path, said once, with the choice).
- **Changes:** D230, D252.
- **Reopen trigger:** None. Open beside it: a newer file read by an older Mako (`HOW.md`, G43).

### D268. M7's packages (M7)
- **Question:** M7's sort, filter and memory estimate call packages directly. Which, and on what standing in the trust model?
- **Options:** (a) the packages D253 named, and for the rest packages already in the tree through trusted ones, named in `Cargo.toml` at the versions and features already there; (b) each recorded as a decision of its own; (c) write the parts ourselves.
- **Decision:** (a). From D253 (the Human, 2026-12-07 21:17: "`sqlparser` and Arrow's compute kernels"): `sqlparser` 0.64 with its default features (std, and recursion protection, which brings `recursive`, `stacker` and `psm` into the tree), and Arrow's `arrow-ord`, `arrow-select`, `arrow-string` and `arrow-buffer` 60; of these only `sqlparser` and `arrow-string` are new to the tree. Settled in build by the Agent under the trust model ("trust runs through dependencies"): `flate2` (zlib-rs), `brotli-decompressor`, `lz4_flex`, `snap` and `zstd`, already in the tree through `parquet`'s codecs, used directly so the estimate can decompress a Parquet dictionary page to at most the size its header gives (Parquet's own decoders read a frame to its end before checking). `brotli` is a test-only dependency. The decoders confirmed by the Human, 2026-12-19, C libraries included: `zstd` wraps the C library libzstd (`zstd-sys`), as `parquet`'s own codec does, and may stay.
- **Why:** Nothing new is trusted for the decoders: they are what `parquet` already runs. Over (c): a decoder of our own would be untrusted code doing a trusted package's job. Unchecked: whether the packages new to the tree through `sqlparser` (`recursive`, `stacker`, `psm`) were looked at before being trusted.
- **Principles:** Trust; a lean core.
- **Reopen trigger:** a package here leaves `parquet`'s tree, or adds a feature M7 doesn't use.

### D269. LIKE matches case exactly; ILIKE isn't part of the filter (M7)
- **Question** (M7 task 4, question 1): does the filter's `LIKE` ignore case?
- **Options** (as the notes record them): (a) exact case, as standard SQL and Arrow's `like`, with no `ILIKE`; (b) case ignored.
- **Decision** (the Human, 2026-12-09 07:30): (a). `ILIKE` is an error: "ILIKE isn't part of a filter; LIKE matches case exactly".
- **Why:** SQL's own meaning, so a filter means what it will mean when the bar grows toward fuller SQL.
- **Principles:** Familiarity.
- **Reopen trigger:** None recorded.

### D270. LIKE on a column that isn't text is an error naming its kind (M7)
- **Question** (M7 task 4, question 3): what does `LIKE` do on a number, date or other column that isn't text?
- **Options** (as the notes record them): (a) an error naming the column's kind, as PostgreSQL gives; (b) match the column's text as the grid shows it.
- **Decision** (the Human, 2026-12-09 07:38): (a). "year is a number column; LIKE only works on text".
- **Why:** PostgreSQL's rule, said in words; over (b), a pattern on a number's shown text would depend on how the grid formats it.
- **Principles:** Familiarity; Solve loudly (the error says what to change).
- **Reopen trigger:** None recorded.

### D271. A column name ignores case unless it is quoted (M7)
- **Question** (M7 task 4, question 4): does a column name in the filter match its column whatever its case?
- **Options** (as the notes record them): (a) only as written; (b) SQL's rule: a bare name in any case, a name in double quotes only as written.
- **Decision** (the Human, 2026-12-09 07:30): (b). A bare name two columns answer to (differing only in case) is an error naming both and asking for double quotes. Text in double quotes is always a column's name, never a value.
- **Why:** SQL's rule, so a typed name finds its column, and quotes reach any name exactly.
- **Principles:** Familiarity.
- **Reopen trigger:** None recorded.

### D272. A filter's value of another kind than its column is asked about (M7)
- **Question** (M7 task 4, question 2): what does a value of another kind than its column mean: a bare number or `true`/`false` against a text column (`zip > 80000`), or a quoted number against a number column (`age = '5'`)?
- **Options:** (a) as written, the value read as the column's type, so `zip > 80000` compares text; (b) PostgreSQL's rule for literals; (c) neither: ask.
- **Decision** (the Human: (b) at 2026-12-09 07:30, taken back at 07:33; settled at 07:52 by the principle Solve loudly, approved then): (c). Nothing runs until the message line's question is answered, one question a column: Compare as numbers, or as true or false, or Compare as text (the value put in quotes); against a number column, Use the number (the quotes taken off). The answer applies to every later filter on that column for the page's life, kept in the page's reader and never saved, and is said each time with a Change button. A rewritten value comes back as the text that ran, which the field shows. A quoted value that isn't a number against a number column is the column type's error, not a question.
- **Why:** Either silent reading is a guess the user can't see: as text, `80000` compares in dictionary order. Over (b): PostgreSQL's rule is asymmetric between the two cases (the Human's objection, 2026-12-09).
- **Rejected:** (a), (b).
- **Principles:** Solve loudly.
- **Reopen trigger:** None recorded. Open beside it: offering to treat a column as text when its cells don't read as its type (the solve-loudly survey, `HOW.md`).

### D273. NaN and -0 compare and sort as SQL has them (M7)
- **Question:** Arrow's kernels order floating-point values by IEEE 754's total order: -0 below 0, a NaN with its sign bit set below every number, NaNs with different payloads unequal. Should the filter and sort follow them?
- **Options:** (a) Arrow's order as it is; (b) PostgreSQL's: -0 equal to 0, every NaN one value, equal to itself and above every number.
- **Decision** (settled in build by the Agent under Familiarity, after task 4's reviews, 2026-12-08 to 09): (b). Every NaN and -0 in a column a filter or sort compares, and in a filter's value, is made canonical first; a column is copied only when a value needs it, and a dictionary's copy is reserved in the table's memory pool before it is made. So `x = 0` keeps -0, `x >= 0` keeps NaN, and an ascending sort puts NaN after every number.
- **Why:** What SQL and a spreadsheet's users expect; under (a) a file written by numpy or pandas sorted its NaNs first, and `x = 0` missed -0.
- **Principles:** Familiarity.
- **Reopen trigger:** None.

### D274. A filter's only length limit is the 16 KiB of a page's message (M7)
- **Question:** `sqlparser` builds a run of N operators as a tree N deep, and Rust drops and prints such a tree recursively; a long `OR` run overflowed a thread's stack on the Mac. How long may a filter be?
- **Options:** (a) count the operators, keywords and parentheses before parsing, and refuse more than 2,000 in words; (b) bound the filter only by the 16 KiB every message from Mako's pages already has (`ui::MAX_MESSAGE_BYTES`), and make sure the deepest text within it fits each thread's stack; (c) parse on a thread with a larger stack.
- **Decision** (the Human, 2026-12-19, at M7's review): (b). Text longer than 16 KiB is refused before it is tokenized: "the filter is too long: at most 16 KiB". As built, only a saved query shows those words: a typed filter near the limit makes a page message over 16 KiB, which the grid drops unanswered (B133, open). A saved query is read the same way, so one over 16 KiB in a hand-edited `queries.toml` stays in the file and is greyed in the list with that reason, never parsed. `sqlparser`'s recursion protection (its default feature) stays, because printing an expression in an error recurses without it.
- **Why:** Over (a): 2,000 was a number the Agent chose in build (2026-12-10) and the Human never saw before it shipped; a user could meet it with no reason behind it beyond the stack, and the existing limit already bounds the text. Measured once, debug build: the worst 16 KiB text (a `+` chain, 8,191 levels) needs about 790 KiB on the reader's path and 782 KiB on main's, inside their 2 MiB and 8 MiB stacks (commit `7c3ebba`). Over (c): the depth would still grow with the text.
- **Rejected:** (a), the 2,000-part cap, built and removed; (c).
- **Principles:** Simplicity (one limit, already there); Solve loudly (refused in words, never a crash).
- **Reopen trigger:** someone needs a filter longer than 16 KiB, or a stack measurement on a Mac comes out over a thread's stack.

### D275. The grid's look for the selected cell (M7)
- **Question** (M7 task 5, the look): how are the selected cell's row and column shown, in what grey, and what does a click inside a grown cell do?
- **Options, the click:** (a) it selects the grid cell under it; (b) it selects the grown cell's text, as a click in the cell would.
- **Decision** (the Human, 2026-12-09 08:13): the row and column are banded on the Sidebar's subtle grey (`--chrome`), kept over a darker one, with the Sidebar's lines on all four sides of the band; (b): the grown cell is the cell, zoomed, so a click or drag in it selects its text and the keyboard stays with the grid.
- **Why:** The band finds the cell across the grid without shouting, in our greys (the colour rule); the grown cell behaves as the cell it shows.
- **Rejected:** (a).
- **Principles:** Familiarity; the colour rule.
- **Reopen trigger:** None recorded.

### D276. A long value grows from its cell (M7)
- **Question** (M7 task 5): D255 shows a long value whole. How?
- **Options:** (A) a box over the grid; (B) the row grows taller; (C) the cell grows in place (the "genie").
- **Decision** (the Human, 2026-12-09 21:19: (C), judged hands-on, not from screenshots; 2026-12-10 07:58: 1(b) and 2(b)): the selected cell that can't show its whole value grows from its own place, wider up to a measure and then taller, wrapped. 2(b): a value that fits keeps its top on its row and grows downward, moved only as far as it must to stay in the grid's visible area. 1(b): a value that still doesn't fit grows to the area's height, centred in the area, and scrolls inside. It grows and shrinks back in 160 ms, at once with reduced motion. Its widest is the smaller of a measure of 70 characters and 60% of the grid's data area, never narrower than its own cell, and never wider than the area. The 70 characters were the Agent's answer to the Human's Mac report (2026-12-09, item 1: a grown cell as wide as the view hid its row's band), confirmed by the Human, 2026-12-19. In a narrow view, such as a split, 70 characters still hid the band, and the Human chose a share of the area as well, the smaller of the two winning (2026-12-19); 60% is the Agent's starting value, open to the Human's hands-on judgement.
- **Why:** The value stays where the eye already is. Over (A): a box elsewhere loses the cell's place. Over (B): it moves every row below, and was the costliest and riskiest to build.
- **Rejected:** (A), (B); for the width, 70 characters alone (it fills a narrow view).
- **Principles:** Familiarity (a spreadsheet's cell shows its value in place).
- **Reopen trigger:** the Human's hands-on look finds 60% wrong.

### D277. Saved queries: every filter that runs, one list (M7)
- **Question** (M7 task 6, D259's named stop): one list for every table or one per file, and how is a query saved, named, chosen and removed?
- **Options, the list:** (a) one list for every table; (b) one per file; (c) one list, those that fit the table first. **Saving:** (a) the user saves one, starred and named; (b) every filter that runs successfully.
- **Decision** (the Human, 2026-12-09 21:35): (c), and saving (b). A query is saved when it runs, as the text that ran (after a "compare as" rewrite, the rewritten text), named by its text; a text is in the list once, and used again moves to the most recent. A refused, failed, asked or cancelled filter isn't saved. They are chosen from suggestions under the filter field as one types (Down and Up open them too), those whose columns this table has first, the rest greyed with why not, the most recent first in each. A × removes one at once, with Undo in the message line. `queries.toml` keeps each as its `name` and `text`, version 1, read and saved as `favorites.toml` is; the name is there for a later renaming. As built by the Agent: Shift+Delete removes the active suggestion, as an address bar's suggestion is removed; a query that doesn't fit runs too, and fails in words.
- **Why:** Nothing to manage: what ran is what can be run again, in the order it was used. One list carries a query to any table with the same columns; per file would lose it. Over saving by hand: a star and a name are steps the user would skip.
- **Rejected:** (a) and (b) for the list; saving by hand.
- **Principles:** Simplicity; Familiarity (the address field's suggestions).
- **Changes:** D259 (saved under a name).
- **Reopen trigger:** the list grows long enough that its suggestions stop helping.

### D278. Tab-separated and semicolon CSV files open as tables (M7 amendment)
- **Question:** A `.tsv` file didn't open (B102), and a CSV written with semicolons (as spreadsheets write it where the comma is the decimal mark) opened as one column. Should they open in the grid, before the demo?
- **Options:** (a) yes; (b) later.
- **Decision** (the Human, 2026-12-10 07:58): (a), into the demo. A `.tsv` opens by itself, by every way in, and the Table card lists it. A `.csv` is read with semicolons when its header line holds no comma outside quotes and at least one semicolon; else with commas (settled in build by the Agent: the header alone decides, so a later row can't change the separator). Decimal-comma values stay text. The status line names the format: `TSV`, or `CSV (semicolon)`.
- **Why:** Both are everyday table files; the header is where the separator shows.
- **Principles:** Familiarity.
- **Changes:** D232.
- **Reopen trigger:** a semicolon file whose header has a comma, or a decimal-comma column people want as numbers.

### D279. A JSON file opens as a table when it holds a list of records, and switches between table and text (M7 amendment)
- **Question** (the Human, 2026-12-19, putting JSON into M7): does a JSON file that is a list of records open in the grid by itself, can the user switch views, and in what order are its columns?
- **Options:** 1, opening: (a) by Mako's best guess, in the grid when the file is a list of records; (b) as text always, as D232 had it. 2, switching: (a) both ways, Open as Table from text and Open as Text from the grid; (b) one way only. 3, column order: (a) the order keys first appear, for an array and newline-delimited JSON alike; (b) by name.
- **Decision** (the Human, 2026-12-19: 1(a), 2(a), 3(a)): a JSON page opens by a guess made on the grid's reader thread, never the browser's. A file whose first characters, within its first 64 KB, are `[` then `{` opens in the grid; so does an object whose only top-level key holding a list of objects is the whole file (`{"data": [...]}`), found by a streamed scan, and the message line then says "Showing “data”, the list inside this file". Anything else, newline-delimited JSON included, opens as text. The View menu's item is Open as Table on JSON shown as text and Open as Text on a JSON grid; the right-click menu has Open as Table on the text, and Open as Text on the grid on Linux only (macOS's grid has no right-click item). The Table card's picker shows `.json` files; the card's words don't name JSON, as only some JSON opens as a table by itself.
  - Kept by the Human (2026-12-19), each closed until a feature request asks: the view chosen is not kept over a restart (a reopened JSON page is guessed again), and Open as Table on JSON that can't be a table shows the grid's "This file can't be shown as a table" page with its ways forward (Open as text, or a key's list).
- **Why:** A list of records is a table, and making the user ask each time is a step the browser can take for them; the switch undoes a wrong guess in one step. One column rule: the same records never show their columns in two orders. Over 1(b): D232's reason, that most JSON isn't a table, holds for the files the guess sends to text.
- **Rejected:** 1(b); 2(b); 3(b); keeping the view over a restart (a format change to `navigator.toml`).
- **Principles:** Simplicity (no step to see a table that is plainly one); Solve loudly (a guess undone in one step, and a page that says why a file can't be a table).
- **Changes:** D232.
- **Reopen trigger:** a user asks for the view to be kept over a restart, or the guess is wrong often enough to be noticed.

### D280. Lanes show no page icons, and Mako fetches and keeps none (M7 amendment; reopens D170)
- **Question** (the Human, 2026-12-19): the lanes have no room for a page's icon beside its title, and it reads well only without a split. Should the pills show icons, and should Mako fetch them?
- **Options:** (a) no icons in the lanes, and none fetched or kept: no hidden snapshot view on macOS, no WebKitGTK favicon database on Linux; (b) keep D170's icons as built. Other options put are not recorded here.
- **Decision** (the Human, 2026-12-19): (a). Icons that earlier versions kept (`web-data/icons` in the data folder) are deleted at launch and by Clear history (the Human: "Yes, delete the old saved icons"), without following a link; a failure is written to standard error.
- **Why:** With nothing showing icons, fetching them is work for nothing and a privacy leak: each is a request a site can see, and a kept icon is a record of visits (D170's own reason for clearing them). Over (b): the space isn't there.
- **Rejected:** (b).
- **Principles:** Simplicity; Trust.
- **Changes:** D170.
- **Reopen trigger:** a layout with room for icons.

### D281. A Markdown page saves by Save As…, through the system's save panel (M7 amendment; changes D226)
- **Question** (the Human, 2026-12-19): a Markdown page's Download saved silently into the downloads folder, so it looked as if nothing happened, and repeated saves piled up numbered copies. What should saving do?
- **Options:** (a) Save As…: the system's save panel, and Mako writes where the user chose; (b) keep Download and open the Downloads tab when it finishes; (c) keep Download and say "Downloaded as …" in the page's bar.
- **Decision** (the Human, 2026-12-19): (a). The bar's button, ⌘S (Ctrl+S on Linux) and the menu item are Save As…, which opens the system's save panel (AppKit's, as a sheet; GTK's, asking before it replaces a file) in the downloads folder Settings names, with the file's own name. Mako writes the text to a hidden file beside the choice and renames it over it, keeping the replaced file's permission bits, or else the original's. It refuses the file the page opened (the same canonical path, or the same file on the same device), saying so in the page's bar; Cancel writes nothing; a failed write is said in the bar. A written file marks the edits saved. The unsaved-edits question is Save As…, Discard, Cancel; the panel's Cancel or a refusal stops the close or quit. Saves are no longer downloads: they aren't in the Downloads tab. ⌘⇧S isn't added (Ctrl+Shift+S is the terminal's way-out key on Linux, D202).
- **Why:** The user sees where the file goes and names it, as every editor's Save As does; the opened file is still never written. Over (b) and (c): each says where the copy went after the fact, and the copies still pile up.
- **Rejected:** (b), (c).
- **Principles:** Familiarity (an editor's Save As); Trust (Mako writes only where the user chose).
- **Changes:** D226 (saving is downloading), D235, D239, D248.
- **Reopen trigger:** users want Save, over the opened file.
- **Changed by:** D285 (Save As… may replace the opened file, after the panel's warning).

### D282. A Developer tools switch, off by default (direction)
- **Question** (the Human, 2026-12-20): Mako's power-user tools (the terminal, the Markdown editor) sit beside viewers that serve everyone. How are they kept out of a general user's way?
- **Options:** (a) a paid Pro tier holding them; (b) everything visible to everyone, as now; (c) a "Developer tools" switch in Settings, off by default.
- **Decision** (the Human, 2026-12-20 14:08 and 14:54): (c), in direction. Behind the switch: the terminal, the Markdown editor (editing, the split preview, Save As…) and the planned local web server (D283). The Markdown and table viewers stay on for everyone. Not yet planned or built; its own decisions are open (`HOW.md`, G49–G51: the settings version, what switching off does to saved terminal lanes and unsaved edits, and whether table editing goes behind it).
- **Why:** The power-user tools are out of a general user's way without hiding the viewers that serve everyone. Over (a): a paid tier needs accounts, payments and code hidden from some users. Over (b): a general user meets tools they didn't ask for.
- **Rejected:** (a), (b).
- **Principles:** Simplicity.
- **Reopen trigger:** None recorded.

### D283. A built-in local web server, on `tiny_http` (direction)
- **Question** (the Human's idea, 2026-12-20): how does Mako preview a local web app that needs to be served over HTTP, and on what?
- **Options, the server:** (a) `tiny_http`; (b) `static-web-server`; (c) `hyper` or `axum`.
- **Decision** (the Human, 2026-12-20): a built-in server serving only a folder the user chose, at `http://127.0.0.1:<a random port>/`, off until asked, behind the Developer tools switch (D282), built on (a) `tiny_http`. Not yet planned or built, and not yet in `Cargo.toml`; its own decisions are open (`HOW.md`, G52–G54: how the folder is chosen, live reload, stopping when its lane closes).
- **Why:** (a) is small and thread-based, with no async runtime. Over (b) and (c): larger, and (c) brings an async runtime Mako doesn't otherwise need.
- **Rejected:** (b), (c).
- **Principles:** Simplicity; a lean core.
- **Reopen trigger:** None recorded.

### D284. The one thing is building and running browser apps (changes the root principle)
- **Question** (the Human, 2026-12-20 and 21): Mako grew from running browser apps into the tools for building them (a terminal, a Markdown editor, data tables, a planned local server). Does the root principle still say what Mako is for?
- **Options:** (a) "building and running browser apps"; (b) keep "running browser apps"; (c) a wider "the browser developers reach for".
- **Decision** (the Human, 2026-12-21): (a). The README opens with it.
- **Why:** It names what Mako already holds without claiming an audience it hasn't reached. Over (b): the terminal, editor and tables are tools for building, and "running" alone no longer covers them. Over (c): a bet about who uses Mako, not a statement of what it does.
- **Rejected:** (b), (c).
- **Principles:** Everything necessary to do one thing well (its own root).
- **Reopen trigger:** None recorded.

### D285. Save As… may replace the opened file, after the save panel's warning (changes D281)
- **Question** (the Human, 2026-12-21): D281's Save As… refuses the file the page opened, so an edited file can never be saved over its original. Was that intended?
- **Options:** (a) replace it after the system panel's usual "replace?" warning, as every other app does; (b) keep refusing it.
- **Decision** (the Human, 2026-12-21): (a). The intent of D281 was a warning before overwriting, not a refusal. Not yet built: B135 in `HOW.md`.
- **Why:** Familiarity: every editor saves over its file after a warning. Over (b): a user can't keep editing one file, and the refusal surprises them.
- **Rejected:** (b).
- **Principles:** Familiarity.
- **Changes:** D281 (the refusal of the opened file).
- **Reopen trigger:** None recorded.

### D286. The system engines through wry on all three systems (closes G48; changes D213)
- **Question** (the Human, 2026-12-20 to 23): Mako on WebKit, on Chromium (CEF), or on Servo, and how Windows comes.
- **Options:** (a) the system's own engine through wry everywhere: WebKit on macOS and Linux, WebView2 on Windows; (b) CEF in a second repository (D213's track); (c) Servo, as the engine or one the user opts into (G48).
- **Decision** (the Human, 2026-12-23 22:50): (a). Servo isn't reopened (D93 kept). The Chromium track ends; `mako-browser` is archived (2026-12-23). Windows is a WebView2 milestone in this repository.
- **Why:** The smallest app on every system (no engine shipped: Mako about 30 MB, CEF about 350 MB, Servo about 262 MB, measured on the Mac, 2026-12-20), engines the systems patch, and one codebase. Over (b): a second copy of the browser, whose last pass wasn't earned, and a large download. Over (c): no streaming video (no Media Source Extensions in Servo 0.8, November 2026), about two-thirds of the web platform tests, and the interest in it is mostly in embedding it.
- **Rejected:** (b), (c).
- **Principles:** Trust where it's earned; Simplicity.
- **Reopen trigger:** WebView2 can't give Windows what the design needs (a compile probe on Windows decides), or Servo ships streaming video and passes most of the web platform tests.

### D287. No branching history, no extensions, no optional parts, no live documents (drops M8, M9, M10; closes G42; changes D225)
- **Question** (the Human, 2026-12-23): which planned features the redesign keeps.
- **Options:** keep them; drop them.
- **Decision** (the Human, 2026-12-23 23:07): drop. Regular history stays. Viewers and editors are built as Mako wants them, without importing large libraries (Pandoc, Quarto, a full SQL engine).
- **Why:** None is what people expect of a browser, and the optional parts would bring large libraries and an approval process for them.
- **Principles:** Simplicity.
- **Reopen trigger:** None recorded.

### D288. One document viewer; each format declares its views
- **Question:** Separate Markdown, table and PDF viewers, or one?
- **Options:** (a) one viewer, each format turning on its views (Edit, Preview, Table), files arriving by Open File… or a drop; (b) separate viewers, as built.
- **Decision** (the Human, the direction of 2026-12-05; the approved set of 2026-12-24): (a). Built in a later milestone (R5a).
- **Why:** One thing for the user to learn; a new format is a row in a table, not a new viewer.
- **Principles:** Simplicity; Familiarity (VS Code's "open with" views).
- **Reopen trigger:** None recorded.

### D289. Developer tools one step away: the Develop menu (changes D282, D220, D283)
- **Question** (the Human, 2026-12-23 and 24): How do the developer tools stay available without being in a casual user's way?
- **Options:** (a) D282's Developer tools switch, which also hid the Markdown editor and the local server; (b) a Develop menu, hidden until one setting in Settings turns it on, holding the developer tools; (c) the tools always shown.
- **Decision** (the Human, 2026-12-24): (b).
  - The setting is one toggle (not the two-mode pair), off by default, placed by topic.
  - The menu holds Show Web Inspector, Show JavaScript Console, Show Page Source (web pages only, never Mako's views, D220), Empty Caches, Disable Caches, User Agent (the same list on every system: Safari for Mac, iPhone and iPad, Chrome, Edge, Firefox, and the default), Open Terminal (a new page, with a key), and later Start Local Server (D283).
  - Turning it off changes nothing about open terminals: a terminal is a page.
  - The terminal's settings (Shell, Font, Font size) show only while the menu is on.
  - The Markdown editor is for everyone.
- **Why:** Familiarity: Safari hides its Develop menu the same way, and a casual user meets no shell. Over (a): the editor is now the main feature, so it can't be hidden. Over (c): intimidating.
- **Rejected:** (a), (c).
- **Principles:** Familiarity; Simplicity.
- **Reopen trigger:** None recorded.

### D290. The start page and the File menu (changes D118, D205, D232)
- **Question** (the Human, 2026-12-24): What does a new page show once the terminal leaves it?
- **Options:** (a) the launcher's cards as now; (b) the familiar start page, a search box and the favorites, with New Document and Open File… in the File menu; (c) (b) plus a New Document link.
- **Decision** (the Human, 2026-12-24 11:41 and 11:47): (b). The search box behaves exactly as the address field (the same engine, suggestions kept on the machine until Return). Open File… has ⌘O / Ctrl+O. No cards.
- **Why:** Familiarity: Safari's Start Page and Chrome's New Tab page. With the terminal gone and the viewers merged, the cards were a row of one.
- **Rejected:** (a), (c).
- **Principles:** Familiarity.
- **Reopen trigger:** None recorded.

### D291. Two-mode settings: coupled toggles, for privacy and safety settings only
- **Question** (the Human, 2026-12-23): How does Settings show what the trust switch changes?
- **Options:** (a) as built: each member follows the switch or is fixed; (b) two toggles per member, Trusted and Secure, coupled so the impossible pair (trusted safer while secure looser) can't be set: moving one into it moves the other, visibly and announced; (c) named presets chosen from a list; (d) profiles.
- **Decision** (the Human, 2026-12-23 23:23–23:30; its scope 2026-12-24 11:47): (b), for privacy and safety settings only; every other setting is one toggle. Underneath, still one three-state value per member. Built in R4.
- **Why:** Each column simply is that mode. Over (c): presets switch settings, not data, so they look like separation between people and aren't. Over (d): Simplicity.
- **Rejected:** (c), (d).
- **Principles:** Trust you can tune; Secure; Simplicity.
- **Reopen trigger:** None recorded.

### D292. Save As over a link (closes G70; amends D285)
- **Question:** The opened file is a symbolic link; what does Save As replace?
- **Options:** (a) write through the link to its target; (b) replace the link with a plain file (the safe-save rename, as now); (c) refuse.
- **Decision** (the Human, 2026-12-24 11:20): (a). Hard links keep the old content after the rename: a known limit.
- **Why:** Familiarity: editors update the target and keep the link.
- **Rejected:** (b), (c).
- **Principles:** Familiarity.
- **Found with it:** B136 in `HOW.md`.
- **Reopen trigger:** None recorded.

### D293. The Mac's Web Inspector through private calls (an exception to D160 and D170)
- **Question:** Apple's public call only lets Safari's own Develop menu inspect an app's pages; opening the inspector from Mako needs `developerExtrasEnabled` and `_inspector`, both undocumented.
- **Options:** (a) the private calls, for the Develop menu's items only; (b) public only: the item marks the page inspectable and a notice says to use Safari › Develop; (c) the inspector items on Linux only.
- **Decision** (the Human, 2026-12-24 12:14): (a).
- **Why:** The only way the menu item does what its name says. wry uses the same calls, so the risk of Apple changing them is shared with every wry app.
- **Made against:** D160's and D170's "no private API". The exception covers the Develop menu's inspector items only.
- **Rejected:** (b), (c).
- **Principles:** Familiarity, against the rule; recorded as an exception.
- **Reopen trigger:** Apple changes or removes the calls, or a public way appears.

### D294. Page Source and Console on Linux
- **Question:** WebKitGTK's inspector can't be opened at a chosen tab.
- **Options:** (a) both open the inspector as it last was; (b) Page Source opens the page's source in a new lane, and Console opens the inspector; (c) both left out on Linux.
- **Decision** (the Human, 2026-12-24 12:08): (b).
- **Why:** Familiarity: Chrome and Epiphany show source in a new tab.
- **Rejected:** (a), (c).
- **Principles:** Familiarity.
- **Reopen trigger:** None recorded.

### D295. User Agent and Disable Caches last until quit
- **Question:** How long do the two Develop choices last, and over what?
- **Options:** (a) User Agent per page, Disable Caches for the whole browser, both until quit; (b) saved.
- **Decision** (the Human, 2026-12-24 12:08): (a). No file format changes.
- **Why:** Simplicity; trusted pages share one engine context on Linux, so "per lane" couldn't hold for caches.
- **Rejected:** (b).
- **Principles:** Simplicity.
- **Reopen trigger:** None recorded.

### D296. Search: Brave now, a paying engine later (closes G46)
- **Question:** Which default search engine, given revenue?
- **Options:** (a) Brave until a deal; then Startpage, or Brave if it offers one; (b) Google until a deal, then Startpage; (c) DuckDuckGo.
- **Decision** (the Human, 2026-12-21): (a).
- **Why:** Google doesn't pay small browsers; Startpage serves Google's results and pays small browsers; DuckDuckGo, Qwant and Ecosia rest mostly on Bing. Brave stays until the money is real, with no privacy cost meanwhile (`docs/research/revenue-research.md`).
- **Rejected:** (b), a default that tracks, against secure mode; (c).
- **Principles:** Trust; Secure.
- **Reopen trigger:** A deal is offered.
