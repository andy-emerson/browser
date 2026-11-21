# WHY

## Principles

### The root

**Everything necessary to do one thing well:** all of the things, and only the things, needed to do it. For this browser, the one thing is running browser apps: apps that use the browser as their interface, whether they're served from the web or from the user's own machine.

Two principles come from the root:

- **Simplicity**, from "only the things". It applies to every feature.
- **Security**, from "all of the things". It applies wherever trusted meets untrusted, which is almost everywhere something comes from a third party.

### The trust model

Security can't be judged until what's trusted is stated. For this project:

- **Trusted:**
  - our own code (Rust, D2);
  - the engine the operating system supplies (D1, D49);
  - the packages on the trusted list: the dependencies in `code/Cargo.toml` (the latest added by D69 and D70), and xterm.js in `code/assets/terminal/vendor`. A package is trusted for its stable features; its experimental and deprecated features count as untrusted (D9, D20, D68);
  - the tools the tests run outside `Cargo.toml` (cargo-mutants, Xvfb, xdotool, tesseract, xclip and the like), as part of the user's own machine. [Human to rule: trust test tools this way, or record each as a decision like a package.]
  - the user, and their own machine, including the shell in the terminal.
- **Untrusted:** outside data, wherever it travels: web pages and what they carry, the contents of files, and program output.

**Three levels of trust for what the browser shows** (the Human, 2026-11-15, D106):

| Level | What | How it gets there | What it gets |
|---|---|---|---|
| 1. Built in | Our own interface: the bar, the pane, the terminal's page | Only by being ours, never by a toggle | What only our own views may do, such as talking to the browser |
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
| **Simplicity** | The root: only the things | Focusing on the one thing keeps the code small, with fewer bugs, and easier to build and maintain. | The Simplicity tree | Through Minimalism and Familiarity, and directly D3, D5, D13, D27, D28, D31, D52, D55, D57, D58, D61, D62, D63, D71, D72, D73, D74, D80, D81, D84, D85, D86, D91, D93, D94, D98, D103, D105, D106, D107, D108, D109, D110, D111, D115, D116, D117, D119, D120, D121, D124, D125, D129, D132, D134, D135, D137, D138, D140, D144, D146, D149, D150, D158 |
| **Security** | The root: all of the things | Keep the trusted from being corrupted by the untrusted. | The Security tree | Through Trust |
| **Minimalism** | Simplicity | Build less: nothing the project doesn't need, and nothing before the milestone that needs it. | Drop it, Defer it | D6, D15, D16, D18, D19, D20, D22, D36, D42, D43, D47, D49, D50, D51, D54, D59, D64, D65, D72, D75, D79, D80, D89, D104, D109, D118, D126, D130, D131, D142 |
| **Familiarity** | Simplicity | Do what people expect. Developers don't invent anything new, and users don't learn anything new. | Meet expectations | D12, D17, D20, D27, D30, D32, D35, D38, D39, D40, D41, D45, D53, D56, D66, D76, D77, D78, D83, D87, D88, D90, D94, D95, D96, D97, D98, D99, D100, D101, D102, D104, D105, D112, D113, D114, D118, D121, D122, D123, D126, D128, D131, D136, D139, D141, D142, D143, D144, D145, D158, D159, D160. Made against it: D42, D127 |
| **Trust** | Simplicity and Security | Rely on trusted parts to do their job, without rebuilding or second-guessing them. Where we must do the job ourselves, we're asking the user to trust our code instead, so we earn that trust and say plainly what remains. | Let it do its job, Leave it alone, Keep it apart, Harden it | D1, D2, D3, D7, D8, D9, D11, D12, D18, D19, D20, D21, D28, D30, D36, D44, D45, D46, D47, D48, D49, D50, D58, D60, D65, D66, D67, D68, D69, D70, D75, D76, D77, D82, D86, D87, D88, D93, D97, D102, D103, D106, D107, D110, D111, D158, D160. Made against it: D92 |

**Familiarity applied to the engine** (the Human, 2026-11-10): the engine's own behaviour is what people expect, because the browsers built on it behave that way. So it's where every feature starts. We depart from it only to optimize for the niche, which the engine isn't built for, or where it proves insufficient, and say why. Evidence: D20's list of what is left to WebKit, D45, D66, D76, D87, D95, D96, D99, D100, D101, D102. Made against it, for loaded pages: D97.

**Goals, not solutions** (proposed; the Human to rule): a design is judged by the goals it serves, not by how the code reaches them today. When something underneath changes, such as the engine, a different way to reach the same goal counts as reaching it, and nothing built is kept for its own sake. Comes from the Human's rule for the Servo spikes (2026-11-15). Evidence: D92, D93, and the spike plan's rule for judging results.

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
- **Decision:** B. The navigation bar holds the menu button, back, forward, reload/stop, and the address field. (A collapse button was dropped with D16.) The menu pane holds the page navigator (D37). [Human to rule: drop the macOS menu bar from this decision (this draft), or keep "On macOS, rarely used actions and their shortcuts also appear in the macOS menu bar" as intended design, under M5 and G16.]
- **Why:** One control and one place for everything that isn't navigation, instead of two of each. It also avoids drawing a dropdown menu over a content view, which A needs: either a native menu or another trusted view stacked on top. The cost is that actions take two clicks and opening the pane shifts the page sideways; keyboard shortcuts avoid both.
- **Strategy:** Optimize for the niche.
- **Principles:** One thing well, Simplicity.
- **Reopen trigger:** Not recorded.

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
  - **Full screen:** the page that is shown and focused may go full screen, each engine's way (D66, D77). Any other page's request is refused by the engine's own setting.
  - **Typed `file:` URLs open,** as WebKit opens them. Its default settings keep a file page from reading other files, and a file page counts as public to the local-network guard.
  - **Typed `data:` and `mailto:` URLs open,** as other browsers allow typed (the Human, 2026-11-10).
- **Why:** Over A, about 450 lines mostly repeated what WebKit refuses by itself, blanked PDFs (B11), and claimed more than they did (B19). Over C, it keeps the protections WebKit doesn't give: the local-network guard, whose WebKit setting is experimental, the typed-`javascript:` block, which other browsers keep too, and the credentials refusal, which costs a few lines and real sites rarely hit. Full screen is allowed because browser apps use it, and with the collapsible bar dropped (D16) it's how a page gets the whole window. In full screen nothing on screen is ours, so a page can draw a fake address bar; how that is met is D66's.
- **Strategy:** WebKit's refusals: Let it do its job. Public pages reaching local addresses, typed `javascript:` and credentials in URLs: Keep it apart. Full screen: see D66. Typed `file:` and links to local pages: Meet expectations.
- **Principles:** Trust, Familiarity, Minimalism.
- **Known risk:** A public name that points at a local address isn't caught (B4).
- **Known risk:** In full screen a page can draw a fake address bar (B20, D66).
- **Known risk:** A public frame inside a local app is judged as that app, so it can reach the local network (B1, G17; accepted for now by the Human, 2026-11-10).
- **Reopen trigger:** WebKit marks its local-network setting stable (then Let it do its job).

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
- **Reopen trigger:** v1 is complete.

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

### D34. Where the code lives
- **Question:** With no repository, where is the code kept?
- **Options:** A repository on a hosting service; the Human's computer; the Claude Project.
- **Decision:** In the Claude Project under `code/`. During a session the Agent keeps a git repository in its cloud workspace for diffs and review, and writes the code to the project after each earned task. For macOS checks the Agent sends the Human a zip at the end of a milestone.
- **Why:** There is no hosted repository, and the Human's computer is not to be used. The project lasts between chats. [Human to rule: the workspace repository at `/home/claude/browser` has kept its history across sessions since 2026-11-07, so "git history lasts only for a session" may no longer hold. Keep D34 as it is, reword it to name that repository, or reopen it under its trigger.] Costs: the project keeps no history, so git history lasts only for a session; each write resets cached context for the project's chats, so code is written in batches per earned task.
- **Strategy:** None: a constraint set by the Human.
- **Principles:** None.
- **Reopen trigger:** A repository is created.

### D35. Address field display
- **Question:** Which part of the address is emphasized in the address field?
- **Options:** The full host (`mail.example.com`), as Safari does; the registrable domain (`example.com`), as Chrome does.
- **Decision:** The registrable domain is emphasized and the rest of the URL de-emphasized, as Chrome does. When the user activates the field, it shows the whole URL as plain, editable text.
- **Why:** Emphasizing the registrable domain shows who controls the page, which is what a lookalike host tries to hide. Showing the whole URL on activation lets the user read and edit all of it. The cost is a dependency: the public suffix list, which defines registrable domains, must be bundled and updated with browser releases.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Reopen trigger:** Not recorded.

### D36. Pastes with line breaks are refused
- **Question:** Should a paste into the terminal ever run anything, and should a paste be changed instead of refused?
- **Options:** (A) Refuse any paste with a line break, or with hidden, look-alike or control characters. (B) Drop invisible characters and turn look-alike spaces into normal ones. (C) Show them as visible markers. (D) Join lines into one. Separately: bracketed paste, so a multi-line paste reaches the prompt without running.
- **Decision:** A. A paste never runs anything. Bracketed paste and changing pastes (B preferred over C) are future features.
- **Why:** A is the simplest path to a working vertical slice, and it holds in every shell, not only those that turn on bracketed paste. B and C would let more pastes through, but add rules about how text is changed. D changes meaning (heredocs, quoted text). Bracketed paste was built in M2 and removed for this decision.
- **Strategy:** Harden it. Bracketed paste: Defer it.
- **Principles:** Trust, Minimalism.
- **Changed by:** D83 (better pastes placed in M7).
- **Reopen trigger:** Bracketed paste is taken up; B and bracketed paste are reopened together.

### D37. Rows in the navigator
- **Question:** How does the navigator choose what's on screen, now that two pages can share it?
- **Options:** Not recorded in detail. The choice was between the last two entries clicked (D25, D29) and explicit rows of one or two pages.
- **Decision:** The navigator is a list of rows, each holding one or two pages (web pages or terminals), in the user's order. At most one row is selected and shown. With none selected, the empty view shows (D54). Left in the row is left on screen.
- **Why:** What's on screen is something the user arranged, not a side effect of click order, and a row says exactly which two pages go together.
- **Strategy:** Optimize for the niche.
- **Principles:** One thing well.
- **Replaces:** D25, and D29's "the last two clicked".
- **Reopen trigger:** [Human to rule: M3's review phase has passed; confirm it kept this decision, and set the new trigger. Draft: planning G23 (two chrome modes) or folders (M8), which change what a row shows.]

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
- **Decision:** It starts at 50/50 and can be dragged. It isn't saved, and resets when another row is selected or the browser restarts.
- **Why:** Dragging lets a narrow terminal sit beside a wide page. Not saving it keeps `navigator.toml` to what the user arranged on purpose.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Reopen trigger:** [Human to rule: M3's review phase has passed; confirm it kept this decision, and set the new trigger. Draft: the divider proves wrong in use, or G23 changes the split.]

### D40. Rearranging rows and pages
- **Question:** How does the user reorder rows, pair pages and unpair them?
- **Options:** Not recorded.
- **Decision:** A row's grip reorders rows. A page's pill dropped into a single-page row pairs on the side it lands. A pair's unpair button makes two rows, left first.
- **Why:** Dragging is how people expect to arrange such a list, and each gesture does one thing.
- **Strategy:** Meet expectations.
- **Principles:** Familiarity.
- **Reopen trigger:** The Human's macOS check: how pages leave a pair (dragging a pill out of its row, instead of the unpair button) is reopened then.

### D41. Closing a page
- **Question:** What does closing do, now that a row can hold two pages?
- **Options:** Close stops a page and keeps it listed, with delete removing it (D30); one close that removes the page.
- **Decision:** A pill's close button removes that page, and an empty row disappears. There is no "stopped but listed" state. Hidden pages keep running.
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
- **Decision:** New makes a terminal in a new row at the end, and selects it. It is how a terminal is reached from the empty view (D54). A page starts by typing an address.
- **Why:** One action, and the address field already starts a page.
- **Strategy:** Optimize for the niche.
- **Principles:** One thing well, Minimalism.
- **Replaces:** D29 and D32's "New" choices.
- **Reopen trigger:** The Human's macOS check: where new rows go (New at the top, a page opened from another page directly below its row) is reopened then.

### D44. The navigator file, version 2
- **Question:** How does `navigator.toml` record rows?
- **Options:** Not recorded.
- **Decision:** Version 2 has `[[row]]` blocks. Each holds an id, a folder, a `left` page and an optional `right` page (id, title, URL, kind). It holds no selection, focus or divider. Version-1 files are read as one row per entry.
- **Why:** The fewest fields that describe rows. Selection, focus and the divider are state, not arrangement.
- **Strategy:** Optimize for the niche. Only the trusted side writes: Keep it apart.
- **Principles:** One thing well, Trust.
- **Changes:** D31.
- **Changed by:** D79 (the id limit).
- **Reopen trigger:** [Human to rule: M3's review phase has passed; confirm it kept this decision, and set the new trigger. Draft: planning folders (M8) or the queue, which change what a row holds.]

### D45. Drags inside the pane
- **Question:** Can the pane accept drags, given that trusted views ignore drops (D7)?
- **Options:** No drags; drags that start inside the pane only.
- **Decision:** The pane accepts drags that start inside it. Drops from outside are still ignored.
- **Why:** Reordering and pairing need dragging, and a drag that starts inside the pane carries nothing from outside.
- **Strategy:** Outside drops: Keep it apart. Drags inside the pane: Meet expectations.
- **Principles:** Trust, Familiarity.
- **Changes:** D7, narrowed.
- **Reopen trigger:** Planning M7: drops onto the terminal, checked like pastes.

### D46. A site-data store per page, in memory
- **Question:** Where do pages keep cookies and site data?
- **Options:** (A) One shared persistent store (D26). (B) Every page its own store, in memory only.
- **Decision:** B. Every page has its own site-data store, in memory only. Pages share nothing, and nothing a page stores reaches the disk.
- **Why:** It is the strongest isolation, and it leaves nothing on disk to secure. The cost is that logins don't survive a restart or a closed page (D51) until the secrets manager (M6).
- **Strategy:** Keep it apart.
- **Principles:** Trust.
- **Replaces:** D10 and D26. D28 shrinks to the browser's own files.
- **Reopen trigger:** Planning M6. [Human to rule: confirm M3's review phase, the trigger's first half, kept this decision.]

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
- **Why:** The navigator now restores your rows at launch, which was the job D24 gave history. WebKit's back and forward already work, with nothing to build. B was the strongest option and would use TOML with parent links rather than a new format, but it isn't needed for the vertical slice.
- **Strategy:** Let it do its job (WebKit's history).
- **Principles:** Trust, Minimalism.
- **Replaces:** D24.
- **Reopen trigger:** A history feature is proposed that clearly benefits this browser's users.
- **Reopened:** by the Human, 2026-11-15, with the pane-as-tabs idea (G26).

### D51. Logins until M6
- **Question:** Until M6 is built, how does a user log in to pages that are isolated with in-memory stores (D46)?
- **Options:** Build M6's password handling now; rely on the operating system and WebKit, with the user's own password manager.
- **Decision:** The browser saves and fills no passwords. Users use their own password manager and paste into login forms. Each page logs in for itself, and logins don't survive a restart or a closed page. M6 holds the password work, with D48 as its design.
- **Why:** Neither WebKit nor the operating system saves or fills passwords for an embedding app, so relying on them means no password handling in the browser. That's the simplest and most secure state, with no secrets held by the browser. The cost is logging in again after every restart.
- **Strategy:** Defer it.
- **Principles:** Minimalism.
- **Reopen trigger:** Planning M6.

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
- **Options:** (1) A terminal at launch (D23), and an empty view only after the last page closes. (2) An empty view in both cases. (3) An empty view with the menu pane opened automatically. (4) The first saved row at launch.
- **Decision:** 2. One default: an empty view, at launch and whenever nothing is left to show. The address field is ready, with a hint; nothing is running; the menu pane stays closed unless the user opens it. A terminal is reached through the menu's New.
- **Why:** One state instead of case-by-case defaults, and the simplest secure one: nothing starts until the user chooses. Over 1, it avoids starting a shell nobody asked for. Over 3, the pane opens only when the user asks. Over 4, it doesn't start whatever row happens to be first.
- **Strategy:** Drop it (nothing starts unasked).
- **Principles:** Minimalism.
- **Replaces:** D23.
- **Reopen trigger:** Reaching a terminal from the empty view proves inconvenient in use (then consider opening the pane, or a direct way to start a terminal).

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
  - **The UI:** where the viewers are, how they look, and what the user controls: the navigation bar, the menu pane, the address field, the rows and their file, the layout, the messages from the bar and the pane, and the mark of a navigation the user started.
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
- **Accepted gap:** Before macOS 13 nothing reports full screen, so there is no backstop to the engine setting (B33).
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
- **Question:** WebKit grants a full-screen request made up to about a second and a half after a click or key in the page. Which pages may go full screen?
- **Options:** (A) Any page the engine allows. (B) Only the page that is shown and focused.
- **Decision:** B (from the Simplify T6 review). The engine's own setting refuses every other page (WebKitGTK's `enable-fullscreen`, WKWebView's element full screen), and a backstop takes out a request that slips past it.
- **Why:** A page out of sight, or the other page of a pair, could otherwise take the whole window from the page the user is looking at, just after the user moved on. The refusal is the engine's, so the page sees an ordinary error.
- **Strategy:** Let it do its job (the engine's setting).
- **Principles:** Trust, Familiarity.
- **Known gap:** Before macOS 13 there's no backstop (B33).
- **Reopen trigger:** The engine starts limiting full screen to the focused view itself.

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
- **Options:** (A) Any number that fits. (B) One to nine digits, no leading zero; a file whose highest ids leave no room for a new row's two ids is damaged, as D31 treats one.
- **Decision:** B (in the Simplify build, T7). [Human to rule: the plan records this ruling without saying who made it; confirm it.]
- **Why:** Every id fits a `u64` with one spelling, and a file the browser saves always reads again. A file the browser saves reaches the last id only after about a billion rows, an accepted limit.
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
- **Changes:** D18 (the queue in M8, permission prompts in M6), D36 (better pastes in M7), D47 (Markdown in M9). v1 is the version ready for public release and includes M7–M9 (the Human, 2026-11-11), so D18, D36 and D47 no longer call these features beyond v1.
- **Reopen trigger:** G23 (two chrome modes) changes what M5 holds.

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

### D88. A typed `file:` page reads its own folder and below
- **Question:** What may a page opened from a typed `file:` address load?
- **Options:** (A) Only the file itself. (B) Its own folder and everything below it. (C) Anything on the disk.
- **Decision:** B (the Human, 2026-11-14). On macOS the file is loaded with WebKit's own call for local files, which takes the folder the page may read. On Linux it reads what WebKitGTK allows a file page, which hasn't been checked against this rule.
- **Why:** A local page needs its own images, stylesheets and scripts, which usually sit beside it or below it. On macOS, wry's ordinary load did nothing for a `file:` address, so a typed file opened blank. C would let any local page read the user's whole disk.
- **Strategy:** Meet expectations (it's what browsers do with a local page).
- **Principles:** Familiarity, Trust.
- **Reopen trigger:** M9, which decides what local file pages may reach; or the Linux check shows WebKitGTK allows more or less.

### D89. M10 is not part of v1
- **Question:** Is M10 (what the window research doesn't fold into M4, and Windows) part of v1?
- **Options:** In v1; not in v1.
- **Decision:** Not in v1 (the Human, 2026-11-14). v1 is Working (M3) plus M4–M9. The niche milestones' plan (M7–M9) is written when M4–M6 are done.
- **Why:** v1 is the version ready for public release on macOS and Linux. Windows is a new platform, not a feature v1's users need.
- **Strategy:** Defer it.
- **Principles:** Minimalism.
- **Changes:** D83 (v1's extent).
- **Reopen trigger:** v1 is released.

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
- **Options:** Where: a new row after the opener, the other half of its row, a separate window. When: on a click only, or none until M5's banner.
- **Decision:** Follow the engine (the Human, 2026-11-14: "if it sucks then we will fix it in M5"). A pop-up opens only when the page asks during the user's click, WebKit's own rule. It shares the opener's logins, which WebKit needs to keep the two linked for sign-ins, and may close itself. Where it opens the engine leaves to the app: as a new row right after its opener, a row being our nearest thing to Safari's tab. [Human to rule: confirm the new row after the opener.]
- **Why:** Sign-ins are an app essential (D17); ads that open on their own stay blocked.
- **Principles:** Familiarity applied to the engine.
- **Changes:** D12 (M5's banner adds allowing the rest); D46 (a pop-up shares its opener's store).
- **Closes:** G2.
- **Changed by:** D105 (by how much is asked for; new pages wait unloaded).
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

### D105. Pop-ups, by how much is asked for
- **Question:** How does a pop-up open?
- **Options:** As D96 had it (every pop-up a loaded row); by how much the page asks for.
- **Decision** (the Human, 2026-11-15), only ever from a click:
  - **Dialogs** (alert, confirm, prompt, a sign-in box) show over the page that asked, never as a row.
  - **A new page that keeps its link to its opener** (a sign-in window) opens at once, as a new row after the opener, sharing its logins, so the sign-in isn't interrupted.
  - **Any other new page** becomes a new row that waits, unloaded, until the user clicks it.

  Built simple and easy to reverse, to judge in use.
- **Why:** A new address is a new row, but a process the page is in the middle of mustn't be broken. Browsers already cut a new page's link to its opener when it's opened from a link, so waiting loses those pages nothing.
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
- **Decision:** No (the Human, 2026-11-15). D105 covers every case: dialogs show over the page, a sign-in window opens at once, and any other new page is a row that waits, unloaded. Nothing is hidden from the user, so there's nothing for a banner to announce.
- **Why:** A banner was only needed while pop-ups could be refused or hidden.
- **Principles:** Minimalism, Simplicity.
- **Changes:** D12. The banner comes off M5.

### D110. The block-list converter: Brave's, taken into our code
- **Question:** What turns EasyList and EasyPrivacy into WebKit's content rules?
- **Options:** (A) Our own. (B) Brave's converter source (MPL-2.0), copied into our code, with the crash fixed and without `itertools`. (C) AdGuard's SafariConverterLib (Swift). (D) Older projects (abp2blocklist, Adios, ab2cb). (E) Brave's `adblock` crate as a package. T7 found two problems with E: it brings in a deprecated feature (`either`'s `use_std`, through `itertools`), and one malformed list line crashes the conversion (`content_blocking.rs:477`).
- **Decision:** B (the Human, 2026-11-15). The one-line fix is offered back to Brave, by the Human.
- **Why:** Nothing deprecated comes with it, and the crash is fixed at its cause (D86). It starts from code that already converts today's lists. Over A: less to write, and fewer quirks to rediscover. Over C: no Swift toolchain. Over E: the trust rule, which counts deprecated features as untrusted.
- **Principles:** Trust, Simplicity.
- **Changes:** D102, which named the crate.
- **Reopen trigger:** Brave's crate drops the deprecated dependency and fixes the crash, or the MPL files don't fit the project's license.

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
  - **A page goes when its window goes,** however it closes: by the user, or by the page itself (`window.close()`, as a sign-in window does after handing back its result). Its part of the row goes as if the user had closed it: a page alone in its row takes the row with it; a page in a pair leaves the other page, unpaired.
  - **A cancelled download's partial file** is left as WebKit leaves it, until decided otherwise.
- **Why:** Familiarity for M4–M6 (the Human): behave as browsers do, and as the engine does.
- **Principles:** Familiarity.
- **Changes:** D105 (what a self-closing pop-up leaves).

### D114. Dialogs follow the engine
- **Decision** (the Human, 2026-11-15): D105's "only ever from a click" is for new pages. Dialogs (alert, confirm, prompt, a sign-in box) show as WebKit shows them, with or without a click, as in every browser.
- **Why:** Nothing in the niche justifies differing from every other browser here.
- **Principles:** Familiarity applied to the engine.
- **Changes:** D105.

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
- **Options:** (A) An empty page with a Terminal button in the bar. (B) A small view of ours over the empty page. (C) A launcher: our own screen in the new row from which the user picks what to open, as Jupyter's launcher does.
- **Decision:** C (the Human, 2026-11-15). For M4 the launcher holds a Terminal button and takes dropped files, which open there (D97). It has no address field: the bar's address field already turns the row into the page typed. The cursor starts in the bar's address field, so typing needs no click. Nothing turns a page into a terminal: choosing makes that thing in the row. More choices (opening a file, other kinds) are for later milestones.
- **Why:** One place to start anything, familiar from Jupyter and new-tab pages, with no button in the bar that comes and goes. A file dropped on the launcher reaches the browser as a path through the native drop, never the page, so our own view needs no exception to the drop guard.
- **Principles:** Familiarity, Minimalism.
- **Changes:** D98.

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

### D125. The converter writes "any address" for a pattern that reduces to nothing
- **Decision:** A pattern that is empty once `*` and a trailing `^` are dropped (`^$image`, `*^`, `^*`) is written as "any address" (`^https?://`), as the converter already does for an empty pattern, instead of Brave's empty url-filter, which makes WebKit refuse the whole rule set (the Human, 2026-11-15). A known difference from Brave.
- **Why:** Keeps the filter's meaning (D86), and keeps blocking on.
- **Principles:** Simplicity.
- **Changes:** D110, D120.

### D126. New pages: the link decides, and a row opened in the background waits
- **Question:** Neither engine says, when a new page is created, whether it keeps its link to its opener, so D105's rule can't be built as written (T3's stop).
- **Decision** (the Human, 2026-11-15):
  - **A left click does what the link or page asks:** load in the same row, or open a new page as a new row, shown at once. A page opened by script (a sign-in window) is one of these.
  - **The user can choose instead,** from the right-click menu: open the link in a new row without going to it.
  - **Any new row the user isn't taken to waits, unloaded, until the user selects it,** however it came about: the user's choice, or a page opening one in the background.
- **Why:** The user decides how a link opens, as in every browser, and the page can still ask. A row the user didn't go to costs nothing until they do. Every page-opened window is created at once, so a sign-in window keeps its opener on both platforms without the engine having to say.
- **Principles:** Familiarity, Minimalism.
- **Changes:** D105.

### D127. Pointer anchoring: what's under the pointer stays still
- **Question:** Pages that load in parts move what the user is about to click, sometimes on purpose so the click lands on an ad. How is it stopped?
- **Options:** (A) WebKit's own scroll anchoring: experimental, so untrusted; on macOS reachable only through Apple's private interface; and it anchors to what WebKit picks, not to the pointer. (B) Our own: while the pointer is over an element, content added or resized above it scrolls the page by the same amount, so the element doesn't move on screen.
- **Decision:** B (the Human, 2026-11-15), built now, not deferred; the Human may make it a headline feature. It is a small script of ours run in every page in the engine's isolated world (WebKitGTK's script world, WebKit's content world on macOS): it reads the page's layout and scrolls, the page can't see or reach it, and it has no channel to the browser.
- **Why:** A general fix for "what you clicked isn't what you saw" on pages. Over A: nothing experimental or private, and it anchors to what the user is pointing at.
- **Principles:** Security, Familiarity (made against it: no browser does this yet).
- **Changes:** D7 (a narrow exception: our script in untrusted pages, isolated, with no bridge).
- **Changed by:** D158 (named pointer anchoring; held only over what you'd click, beside the engine's own scroll anchoring).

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

### D142. The link menu is the engine's
- **Decision** (the Human, 2026-11-15): on both systems the right-click menu is WebKit's own (Open Link, Open Link in New Window, Download Linked File, Copy Link…), except on macOS its download items, which are ours (D160). "Open Link in New Window" makes a new row and goes to it (D126). Opening a link in a row that waits unloaded is left for later, with the shortcuts' background-open clicks (G16).
- **Why:** Follow the engine; its menu already holds what's needed.
- **Principles:** Familiarity applied to the engine, Minimalism.
- **Changes:** D126 (the right-click choice).
- **Changed by:** D160.

### D143. Drops on the launcher, and files withheld from pages on Linux
- **Decisions** (the Human, 2026-11-15, and the standing rule "follow the engine, except for the niche"):
  - **Several files dropped on the launcher:** the first opens in the launcher's row; each of the others opens in a new row of its own, after it.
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
- **Decision** (the Human, 2026-11-15): a link dragged from a web page onto the launcher may not be a `file:`, `data:` or `blob:` address; it is refused (`blob:` added by the Human the same day). Drops from outside the browser (a file manager) and typed addresses are unaffected.
- **Why:** A page mustn't steer the user into opening their own files, or content it made, with a typed address's standing. Browsers strip `file:` links from a page's drags for the same reason.
- **Principles:** Security, Familiarity.
- **Changes:** D143.

### D148. Drops reach the dimmed half of a pair
- **Decision** (the Human, 2026-11-15): the dimming over the unfocused half of a pair lets drops through, so a drop on either half reaches that half and follows the same rules (D144, D147).
- **Why:** As in browsers' split views; the dimming shows focus, it isn't a wall (found by T4, B42).
- **Principles:** Familiarity.
- **Changes:** D144.

### D149. A page change that changes trust never unblocks an untrusted page
- **Question:** Going between an untrusted and a trusted site in the same row, when do the blocking rules switch? Found building T10: at the response, the old untrusted page is briefly unblocked; WebKitGTK can't stop the old page at the response without losing the new load, nor tell a page's navigation from a frame's when it starts.
- **Options:** (A) End the old page, set the rules, load the new page, before anything is requested, for every navigation. (A, narrowed) The same for typed addresses and saved rows; links, scripts, back/forward, redirects and form submissions switch when the new page commits. (B) Re-request a page that crosses trust levels. (C) Switch at the response. (D) A web-process extension to tell page from frame.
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
- **Decision** (the Human, 2026-11-16, 2026-11-17): Pages tied by an opener share one blocking setting: blocking is on unless every one of them is trusted. For every page change of every kind (typed, a saved row, a link, a script, back and forward, a redirect), blocking goes on at once and comes off only when the new page has arrived (its commit); no page is ended first and no blank page is loaded. No automatic retry: a trusted page whose first requests were blocked in that instant is fixed by Reload.
- **Why:** An untrusted page is never trusted, sign-in windows keep their opener, and one rule covers every page change on both systems. Rules of its own were the first ruling, but WebKitGTK applies the opener's rules to a page it opened whatever rule set that page is given (`blocklists-popups` at `m4/merge` 9417d2b). Sharing the opener's trust would unblock an ad page opened from a trusted site; cutting the tie breaks sign-in windows; ending a process would end the other page too. A blank page first was the second ruling; four review rounds each found another way its load could go wrong (a stray finish, a failure, Stop or Back, "Stay on Page", a late event from the stopped load), all from steering one extra load. The cost: a trusted page's first requests can be blocked in the instant between its commit and the browser hearing of it.
- **Principles:** Simplicity.
- **Changes:** D149.

### D152. Dialogs on macOS are drawn inside the page's view, as WebKitGTK does
- **Question:** On macOS, WebKit leaves alert, confirm, prompt and the HTTP sign-in box to the app, and wry draws none, so D114's "as WebKit shows them" shows nothing there (B49). WebKitGTK, on Linux, draws them itself inside the page's own view.
- **Options:** Show nothing (WebKit's macOS default); the system's standard dialog boxes (NSAlert), which block the whole browser and can show a hidden row's dialog over another page; a hidden row's dialog held until the row is shown; drawn inside the page's own view, as WebKitGTK does.
- **Decision** (the Human, 2026-11-16, 2026-11-17): On macOS the browser draws all four inside the page's own view, as WebKitGTK does on Linux: the dialog belongs to its page, and the rest of the browser stays usable. A sign-in password is kept in memory only until quit (G28).
- **Why:** D114 decided dialogs follow the engine; where the engine on macOS draws nothing, the engine's own behaviour on Linux is the one to follow, and it makes the two systems alike. A standard dialog box blocked every row and could appear over another site's page; showing nothing breaks pages silently. A password used once and dropped would be asked for at every protected request.
- **Principles:** Familiarity applied to the engine.
- **Changes:** D114.

### D153. One round of list checks at a time
- **Question:** A trigger (launch, waking, a page load) can come while a round of list checks is under way, for example while a changed list compiles (D137). Launch and waking ended a running compile and started again; a page load didn't (T11's stop).
- **Options:** Keep that difference; no trigger ends a round; every trigger ends it and starts again.
- **Decision** (the Human, 2026-11-16): One round at a time. A trigger that comes while a round is under way does nothing, whatever the trigger.
- **Why:** One rule, and every round finishes. Ending the round at every trigger could keep the new lists from ever taking over while the user browses. What it gives up: a compile that hung (never seen; a WebKit fault) keeps the last good set in force until the browser quits.
- **Principles:** Simplicity.
- **Changes:** D137, D150.

### D154. Trust is one switch for the open web
- **Question:** How blocking follows trust without a rule changing inside a living view. Per-page designs raced (four review rounds of D151's blank page) or blocked trusted pages (the measurement at `m4/merge` b0715ea: a typed trusted page after an untrusted one lost all its load-time listed requests in 20 of 20 trials, and after Reload in 19 of 20).
- **Options:** Trust per page (D107, D149, D151); trusted and untrusted rows in the pane, each view's trust fixed for its life; one switch for the whole open web.
- **Decision** (the Human, 2026-11-17): Trust is one switch for the whole open web (levels 2 and 3). Each web page's view takes its rules from the switch once, when it is made. Flipping the switch ends every web page: the pages on screen load again at once, and every other row waits unloaded until it is selected. The browser always starts untrusted. The shield changes only when the user clicks it, so it has no hold (D130, D140) and is never greyed (D121's rule that buttons don't appear or disappear). Our own views (level 1) and the local-network guard (D133) are unchanged. One change inside a living view is allowed (the Human, 2026-11-17, after T17's review): when a newer set of lists comes into force, it is swapped into every living untrusted view, the new set added before the old is removed, so blocking never lifts; a view opened before the first set (first launch) becomes blocked from its next request.
- **Why:** No trust change ever happens inside a living view, so the races and their machinery go; it is the same on all three systems, WebView2 included (G27). Rows by trust would be built on the same base, so the switch is built first and judged in use. Trust per page beat it on keeping a memory per site; rows by trust on that too, at two to three times the work and with a redirect question unchecked.
- **Principles:** Simplicity.
- **Reopen if:** In use, one switch is too coarse; rows by trust is then the next step.
- **Changes:** D107, D111, D130, D140, D149, D151; D103's swap "for the next page load" stands for living untrusted views.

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
- **Decision** (the Human, 2026-11-17): Today's layout only: the bar along the top and the pane of rows at the side. G23 is closed.
- **Why:** One version to build, test and explain.
- **Principles:** Simplicity, Minimalism.

### D158. Scroll anchoring, and pointer anchoring over what you'd click
- **Question:** D127 holds what's under the pointer still. Engines now have scroll anchoring of their own (Chrome 56, Firefox 66, Safari 27, per caniuse), which holds what you're reading. When the two disagree (content inserted between the line you read and a resting pointer), which wins?
- **Options:** (1) The pointer always wins. (2) The pointer wins only over something clickable. (3) The pointer wins only if it moved recently. (4) The engine's alone, with the click guard.
- **Decision** (the Human, 2026-11-18): 2. Every page keeps the engine's scroll anchoring, untouched. While the pointer rests on something clickable (a link, a button, a field, an element with a click handler), what's under it is held still: the engine's anchoring runs, and ours corrects whatever it leaves. Anywhere else, the engine's alone. One record, set when the pointer stops: the point and the element at it; if the element goes, the anchor is re-found from the point. D127's feature is named pointer anchoring.
- **Why:** Resting on a control suggests a click; on text, reading. The click guard (D135, D140) blocks any click after a change under the pointer, so a wrong guess costs comfort, never a misclick. Over 1: an idle pointer doesn't disturb reading. Over 3: no arbitrary time. Over 4: keeps the feature. The engine can't be told its anchor, and switching it off would change styles the page can see, so both run; the spec applies the engine's adjustment before any script reads layout, so ours measures after it.
- **Principles:** Familiarity (the engine's feature where it has one), Security, Simplicity.
- **Reopen trigger:** on either engine, a page scrolled from the top shows a double jump, the pointed element moves, or the next click fails after an insertion: fall back to pointer anchoring alone, as built in M4.
- **Changes:** D127; the code-review proposal CA-P4 (A replaced).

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
