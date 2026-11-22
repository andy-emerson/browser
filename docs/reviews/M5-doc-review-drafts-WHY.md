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
- **Decision** (the Human, 2026-11-22): **Mako**, at makobrowser.org. The crate, package, command and bundle name are `mako-browser`, because Linux already has a `mako` (the Wayland notification daemon, packaged as `mako` on Arch, Gentoo and Guix). The logo's first draft is the wordmark drawn as a shark, in one grey (#292929).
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
