# WHY.md changes for the M5 review (draft, not recorded; for the Human's approval)

Drafted 2026-11-21 from the Human's rulings during M5 part 1. Each entry
is in WHY.md's form. Numbers continue from D160 and are provisional.
Nothing here is in WHY.md until the Human approves it at the review.

## Changed entries

### D34. Where the code and the documents live (rewritten)
- **Question:** Where are the code and the project's documents kept?
- **Options:** A repository on a hosting service; the Human's computer; the Claude Project.
- **Decision** (the Human, 2026-11-21): the GitHub repository `github.com/andy-emerson/browser` is the source of both the code and the documents (README.md at its root; WHAT, WHY, HOW, the plans, reviews and research under `docs/`). The Claude Project holds copies, kept in step, so each chat can read them; AGENTS.md stays the Project's own instructions. The Human is the author of every commit; Claude is its committer (`Claude <noreply@anthropic.com>`) and a co-author (a `Co-Authored-By` line) (the Human, 2026-11-22, option A: the author of record stays the Human, as AGENTS.md says; the commits pushed before then are left as they are). The history from before the repository was rewritten to say so, its old commit names mapped to the new in `docs/commit-map.txt`.
- **Why:** The reopen trigger was met: a repository was created. A repository keeps history across sessions, which the Project can't, and gives the Mac a branch to fetch instead of a zip. The Human is the author of record of anything that leaves the conversation (AGENTS.md).
- **Strategy:** None: a constraint set by the Human.
- **Principles:** None.
- **Changes:** D34 as first recorded (the code in the Project under `code/`).
- **Reopen trigger:** Not recorded.

### D36. Pastes into the terminal (rewritten; was "Pastes with line breaks are refused")
- **Question:** Should a paste into the terminal ever run anything, and should a paste be changed instead of refused?
- **Options:** As first recorded: (A) refuse a paste with a line break or with hidden, look-alike or control characters; (B) drop invisible characters and turn look-alike spaces into normal ones; (C) show them as markers; (D) join the lines. Separately: bracketed paste.
- **Decision** (the Human, 2026-11-20, reopened under Q16): a paste with line breaks is allowed. Where the shell has turned bracketed paste on, the paste is sent bracketed, so it waits at the prompt; where it hasn't, the paste is sent as it is, and its lines run. Hidden, look-alike and control characters: B, removed, and look-alike spaces made normal spaces; not refused. Built in M5 (moved from M7).
- **Why:** Refusing every multi-line paste got in the way of ordinary use, and bracketed paste, which every current shell offers, makes a multi-line paste safe where it is on. Where the shell has it off, the user has chosen that. B keeps the protection against characters the user can't see without refusing the paste. Bracketed paste also fixes zsh's slow paste of long lines (B37).
- **Strategy:** Harden it (characters); Meet expectations (bracketed paste, the shell's own).
- **Principles:** Familiarity, Security.
- **Changes:** D36 as first recorded (A); D83 (better pastes placed in M7).
- **Reopen trigger:** Not recorded.

### D110. The block-list converter (rewritten: our own)
- **Question:** What turns EasyList and EasyPrivacy into WebKit's content rules?
- **Options:** As first recorded: (A) our own; (B) Brave's converter source (MPL-2.0) copied into our code; (C) AdGuard's SafariConverterLib (Swift); (D) older projects; (E) Brave's `adblock` crate.
- **Decision** (the Human, 2026-11-21): A, our own, replacing the Brave code taken in under B. Until it is replaced, `src/blocklist.md` stays under MPL-2.0 (D161).
- **Why:** Brave's code led the work astray more than once: rules skipped because Brave skips them, not because WebKit can't run them (the Brave principle, below). EasyList and EasyPrivacy are written to be converted, and WebKit's rules are documented, so the converter needs only what WebKit and the two lists need. It also removes the one file under another licence. Over C: still no Swift toolchain.
- **Principles:** Simplicity, Trust; the Brave principle.
- **Changes:** D110 as first recorded (B).
- **Reopen trigger:** Not recorded.

## New entries

### D161. The licence
- **Question:** Under what licence is the project published?
- **Options:** MIT alone; Apache-2.0 alone; MIT OR Apache-2.0 (Rust's own custom); MPL-2.0 throughout, to match the converter taken from Brave.
- **Decision** (the Human, 2026-11-21): MIT OR Apache-2.0, at the user's choice (`LICENSE`, `LICENSE-MIT`, `LICENSE-APACHE`; `Cargo.toml`'s `license`). `src/blocklist.md`, from Brave's code, stays MPL-2.0 until our own converter replaces it (D110).
- **Why:** It is the Rust ecosystem's usual pair, so the project's code fits with the packages it uses. Apache-2.0 adds a patent grant MIT lacks; MIT stays for compatibility with GPL-2.0 projects. MPL-2.0 throughout was needed only for one file, which is being replaced.
- **Principles:** Familiarity.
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
- **Decision** (the Human, 2026-11-20): split them into separate lists, blocking and hiding at least, and more ways if that helps; a set of lists is installed and swept as one (the record names each list).
- **Why:** Two lists of about 135,000 rules each were close to the cap. Apart, each list's exceptions undo what they must within it, which fixes `$generichide` and page exceptions.
- **Principles:** Simplicity.
- **Reopen trigger:** A list near WebKit's cap.

### D164. A dialog's words on Linux
- **Question:** A page's dialog can hold any text. GTK's text view lays out each line in one piece of work, and one unbroken 2,000-character word froze the browser for 456 ms. How much is shown, and how is it broken?
- **Options:** cap lengths 1,000 to 10,000,000 measured; line lengths 50, 100, 200; breaks at exactly the line length, or after the last space or `/`.
- **Decision** (the Human, 2026-11-21): the total stays capped at 2,000 characters (as Chromium caps it on Windows and macOS). Before the words go into the view, every stretch longer than 100 characters without a line break is broken after the last space or `/` within each 100, and at exactly 100, on a code point, only where there is neither (as Chromium's `ElideRectangleString` breaks a long word). The breaks are only for showing: not counted in the cap, and never put in a prompt's default text. The evidence is `docs/measurements-m5-dialog-text.md`. macOS is still to be measured, and the smaller of the two systems' figures sets the cap.
- **Why:** Breaking long stretches fixes the freeze at its cause; 2,000 is the largest total measured under a 16 ms frame on the checks made (one prose run in ten reached 18.7 ms). Breaking at spaces and `/` keeps words and paths whole; a code-point break keeps to what Chromium does, with no Unicode library.
- **Principles:** Familiarity, Simplicity.
- **Reopen trigger:** The Mac's measurement; a dialog that freezes below the cap.

## New principles, proposed

### The Brave principle (the Human, 2026-11-20)
**We implement the feature, not Brave.** A list rule is skipped only when WebKit can't run it or the browser doesn't need it, never because Brave skips it. Brave is a reference for the feature, not something to copy. Evidence: D162 (redirect filters converted, not skipped), D110 (our own converter), the Q6 and Q46 rulings (pop-up and `$domain=` rules converted), the audit of every converter skip against WebKit.

### The colour rule (the Human, 2026-11-19 and 2026-11-20)
**What we make is grey; what we use keeps its own colour.** The browser adds no colour of its own anywhere in its interface, and removes none from what it uses: a terminal program's output keeps its colours, and WebKit's own text selection and focus rings, and AppKit's own push buttons, are the engine's and the system's. Evidence: D130 (the shield), Q11 (the pane's greys), the greys checks (manual check 167–168). Open: AppKit's dialog buttons in the system's colour, accepted for now (2026-11-21), to be revisited near the end.

### D165. The name
- **Question:** What is the browser called?
- **Options:** Untitled Browser (the working name); Diktyo; Neko (taken by an open-source virtual browser); Kitsune (fox names read as Firefox's kin; a fashion brand); Mako.
- **Decision** (the Human, 2026-11-22): **Mako**, at makobrowser.org. The package, binary and command are `mako-browser` (the library crate is `mako`), because Linux already has a `mako` (the Wayland notification daemon, packaged as `mako` on Arch, Gentoo and Guix). The macOS apps are `Mako.app` and `Mako Debug.app`, with bundle identifiers `org.makobrowser.mako` and `org.makobrowser.mako.debug`. The data folders are `~/Library/Application Support/org.makobrowser.mako` on macOS (a plain `Mako` could be another product's, and APFS ignores case) and `~/.local/share/mako-browser` on Linux. The logo's first draft is the wordmark drawn as a shark, in one grey (#292929).
- **Why:** The Human's choice. Not checked: trademarks.
- **Principles:** The colour rule (the logo is grey).
- **Reopen trigger:** A trademark conflict; the domain unavailable.

### D166. Keyboard shortcuts (G16)
- **Question:** Browsers and terminals each have a traditional set of keys, and they overlap. Which wins, and how do the other viewers (PDF, markdown, table, the launcher) fit?
- **Options:** Ctrl+Shift for browser commands in a terminal (rejected: browsers already give Ctrl+Shift keys their own meanings, so it trades one set of clashes for another); new keys of our own; the rule below.
- **Decision** (the Human, 2026-11-22):
  - A key that exists in one place only, or means the same in both, stays what it is and acts on the active viewer (find, zoom, copy, paste, print).
  - On a clash, the active viewer wins: our own viewers (the terminal now; the markdown and table viewers when built) over the browser.
  - The web and PDF viewers and the launcher use the browser's keys. A web page may take any key except the set browsers reserve for themselves (new, close, next and previous, reopen closed; the exact list per Chrome and Safari when built).
  - The terminal gets even the reserved keys while it is active (Ctrl+W deletes a word).
  - The Option key on macOS keeps the terminal's convention (it types characters; "Option as Meta" is a possible setting).
  - Middle-click and Ctrl/⌘-click on a link keep their browser meanings (open in the background; D126: such a row waits until shown).
  - Because the same key can do different things in different viewers, the active viewer is made obvious: an outline on it, the bar showing its kind, the pane marking its row or half, and a caret only in it (not dimming the others, not name strips). The design is mocked up, and built as soon as it is approved.
- **Why:** Familiarity: each viewer keeps its own users' habits; pages behave as in every browser.
- **Principles:** Familiarity, Simplicity.
- **Reopen trigger:** A new viewer whose conventions clash with the browser's reserved keys; users missing a keyboard route out of a terminal on Linux.

### D167. What the trust switch keeps: cookies (G28)
- **Question:** Where do trusted pages keep cookies and site data, and when are an untrusted page's new cookies cleared?
- **Options:** Clear untrusted cookies when the row closes; when the browser quits; when the row is flipped to trusted; at the first of the three. Trusted: our own saved store, or WebKit's own saved store.
- **Decision** (the Human, 2026-11-22): untrusted pages keep D46's store in memory, and their new cookies go at the first of: the row closes, the browser quits, or the row is flipped to trusted. Trusted pages use WebKit's own saved website-data store (WebKit chooses its place and format: under `~/Library/WebKit` on macOS, a folder we name on Linux).
- **Why:** Untrusted mode will be read as close to private browsing, so nothing of it outlives the session. Trusted mode is for sites you keep, so their logins stay. WebKit already stores site data; we don't write our own.
- **Principles:** Trust, Familiarity.
- **Changes:** D46 (trusted pages now keep a saved store).
- **Reopen trigger:** The secrets manager (M6).

### D168. History while trusted
- **Question:** G28 says history is recorded while trusted. In what format?
- **Options:** WebKit's own (there is none: WebKit keeps only each view's back and forward); TOML rewritten whole; TOML appended.
- **Decision** (the Human, 2026-11-22): a TOML file, one `[[visit]]` table appended per visit, recorded only for trusted pages; nothing is rewritten.
- **Why:** Same format as `navigator.toml`; appending keeps a growing history cheap (an appended array of tables is valid TOML).
- **Principles:** Simplicity, Familiarity.
- **Changes:** D50 (the browser now keeps a history, trusted pages only).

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

### D171. The bar's layout (changes D131)
- **Question:** Which side of the address field do the buttons go on?
- **Decision** (the Human, 2026-11-22, after the mockup): New, back, forward and reload stay left; the shield and Downloads sit right of the field, the shield first. The shield leaves the field.
- **Why:** Familiarity: every browser puts Downloads right of the address. The shield is the one trust switch (D154), not a setting of the address in the field, so inside the field it read as per-site; browser-wide toggles sit right of the address in other browsers.
- **Principles:** Familiarity.
- **Changes:** D131 (one side for every control; the shield inside the field).

### D172. The downloads panel
- **Decision** (the Human, 2026-11-22, the mockup "Bar and downloads panel"): the list drops from its button as a small panel, about 380 px wide, over the page rather than pushing it down; each download shows its name, progress and Pause, Resume and Cancel (greyed when they don't apply). The button never goes away.
- **Principles:** Familiarity.
- **Changes:** D104's look.

### D173. No system bus on Linux (G30)
- **Decision** (the Human, 2026-11-22): accepted as built: with no system bus, or once it's lost, the browser runs on with wake checks off; launch checks and page-load checks still keep the lists current.
- **Principles:** Simplicity.

### D174. A refused or failed load shows an error page (O7)
- **Question:** When a load is refused (the block lists, a bad certificate) or fails, the old page stayed on screen with no message, and the address went back.
- **Decision** (the Human, 2026-11-22): show an error page, as for "This isn't an address", saying what happened, with the address kept in the field.
- **Principles:** Familiarity, No surprises.

### D175. Unused rule stores are swept on macOS too (F6)
- **Decision** (the Human, 2026-11-22): at launch, macOS removes content-rule stores the browser no longer uses (about 130 MB had piled up from old builds), as Linux does since T21. Changed the same day, after the build's review: the 130 MB was in WebKit's default stores under the old names (`~/Library/WebKit/untitled-browser`, `local.untitled-browser.checklist`, `.debug`), which Mako never writes to, since each data folder has its own store (`7e47bb5`), swept as on Linux. So no default-store sweep: the old folders were deleted by hand once, on the Human's Mac (2026-11-22, about 128 MB).
- **Principles:** Simplicity.

### D176. Showing the active viewer (part of D166)
- **Decision** (the Human, 2026-11-22, the mockup "Active viewer"): a grey outline around the active viewer; the bar's field shows the active viewer's kind (a terminal or page icon); the pane marks the active row or half; a live caret only in the active viewer (the terminal's block hollow when not active). Not dimming the others; not name strips. Built first in M5 part 2.
- **Principles:** Familiarity, No surprises.

### D177. Rows of up to three pages (changes D37, D39, D40; moved from M8 to M5)
- **Question:** How many pages can a row hold?
- **Options:** Two, as now; up to three; up to four, as Arc allows.
- **Decision** (the Human, 2026-11-22): up to three, built in M5 part 2, looking and working as rows do now with three places instead of two. The row's width starts in equal shares, with a divider between each pair of neighbours, reset as D39 says. `navigator.toml` goes to version 4 (version 3 is UB-P1's, with the launcher's kind), each row's pages a list, and versions 1 to 3 are read and converted. How pages join, move and leave is D178 and D179.
- **Why:** Three fits the five viewers (a page, its docs and a terminal side by side) and, done now, the active viewer, the keys and M6's features are built for it once instead of reworked. More than three makes every page narrower than most sites' phone layout on a laptop.
- **Principles:** Familiarity; Optimization (being better at the one thing).

### D178. Reordering the pages in a row
- **Question:** How does the user change a page's place within its row?
- **Decision** (the Human, 2026-11-22; part of the original design, missing from D40): dragging a pill sideways within its row moves it to the place where it's dropped. Built with D177.
- **Principles:** Familiarity.

### D179. Where a dragged pill goes (changes D40; closes M8's "leaving a pair by dragging")
- **Question:** When a pill is dragged out of its place, does it make a new row or join another row, and how does a page leave a row?
- **Options:** (A) By where it's dropped, as a file tree does: onto a row joins it, between rows makes a new row. (B) The divider dragged to the edge. (C) The unpair button splits off the clicked page. (D) A "Move to new row" menu item.
- **Decision** (the Human, 2026-11-22): A, with one rule. A dropped pill makes a new row between the two rows nearest the drop, unless both hold: the drop is inside a row's inner area, not its top or bottom edge band, and that row has room (fewer than three pages). Then it joins that row at the place where it lands. A full row therefore only ever offers above and below another page; the new row goes in the nearer gap (the lower half of a row means below it). The place within a row is set by the pill the drop lands on: its left half before it, its right half after it. A page can still be moved within its own row when the row is full (D178). Out-of-range places are clamped, as rows are. The page moved or joined takes the focus; a page leaving the selected row leaves the row selected, with the focus on the page now at its place, or the last. Dragging one of three dividers moves only its two neighbours. While dragging, a line in the gap shows a new row, and a highlighted row shows joining. The unpair button is removed. The row's grip still moves a whole row.
- **Why:** One gesture for everything a pill does (move within its row, join a row, leave as a new row), told apart by where it lands, as file trees tell "into" from "between". One rule covers the full row without a special case. The button did one thing badly (the Human: "I don't like what works") and dragging now does it.
- **Principles:** Familiarity, Simplicity.
- **Reopen trigger:** In use, the edge bands are too thin or too wide to hit reliably.

### D180. Menus and settings (M5 part 2's named stop; the table "Mako menus and settings")
- **Question:** Which menus and items Mako has on each system, which settings, and where they are kept.
- **Decision** (the Human, 2026-11-22, the table's recommendations except where he said otherwise):
  - **Familiar to each system.** macOS: the menu bar only (as Safari), no menu button on the bar. Linux: no menu bar; a ☰ menu button at the right end of the bar holds what the Mac menu bar holds (as GNOME's apps, Firefox and Chrome there). The bar's rows-pane button gets a sidebar icon on both systems, so Linux has one ☰.
  - **Menus (macOS):** Mako (About, Settings… ⌘,, Services, Hide/Hide Others/Show All, Quit, and macOS's own Quit and Keep Windows); File (New row, Reopen closed row, Open address, Close row, Print…; Open file… later; no New window, Share or Save as yet); Edit (Undo, Redo, Cut, Copy, Paste, Paste and Match Style, Select All, Find…, Find Next/Previous, Use Selection for Find, and the items macOS adds itself); View (rows pane, Downloads, Reload, Stop, Zoom In/Out/Actual Size, Enter Full Screen; Web Inspector later); History (Back, Forward, Home, Clear Browsing Data…; Show History later); Window (macOS's own items, plus Next row and Previous row, as Safari's tabs); Help (menu search, Keyboard Shortcuts).
  - **Every Mako command with a key has a menu item;** an item that doesn't apply to the active viewer is greyed. Later viewers add their own commands the same way. The shell's own keys aren't Mako's and get no items: a **Keyboard Shortcuts** window lists Mako's keys per viewer and the shell's common keys, marked as the shell's.
  - **Clear Browsing Data…** is one item with three choices, history, cookies and cache (as Chrome and Firefox; Safari clears all three in one), in place of separate clear items. Untrusted pages keep nothing on disk, so it clears what trusted pages kept.
  - **Settings:** Home address (D169), Downloads folder, Default zoom, Terminal: Option as Meta (macOS, off by default, D166), block lists' "Check for updates now" with when they last updated. Later: which block lists, the terminal's shell and font size, the secrets manager's own settings. None: light or dark (follows the system), searching from the field (Mako doesn't search), restoring rows (always).
  - **Kept in** `settings.toml` in the data folder, beside `navigator.toml`.
  - **Bookmarks:** not dropped. How they'd live in the rows pane is open: a new gate, moved to M6 (the Human, 2026-11-22); no Bookmarks menu until then.
- **Why:** Familiarity per system; one place to find every command and its key.
- **Principles:** Familiarity, Simplicity.

### D181. The rows pane's width
- **Question:** With rows of up to three pages, how wide is the rows pane?
- **Options:** (A) wider and fixed, about 300 px; (B) resizable by dragging its edge, remembered; (C) 240 px with compact pills (favicon and short title).
- **Decision** (the Human, 2026-11-22): A, 300 px, fixed, for now.
- **Why:** The simplest change that gives a row of three room; B is familiar (Safari, Edge, Arc) but adds a handle and a saved setting.
- **Principles:** Simplicity.
- **Reopen trigger:** A doesn't work as well as hoped in use; B is the next option.
