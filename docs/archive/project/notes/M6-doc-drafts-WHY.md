# WHY.md: M6's changes (draft 2, for the Human)

Draft, 2026-11-28, against `docs/WHY.md` at `1919e02`. It is built from the decisions log (`claude/reviews/M6-agent-decisions.md`) and replaces draft 1 (2026-11-24), which later rulings overtook. Numbers continue from D198. Each entry gives the ruling's time from the log. Wording follows WHAT: lane and Sidebar.

## Four things for you to rule

1. **A principle conflict (from draft 1's C9).** A page or lane can be made a favorite while untrusted, and `favorites.toml` is kept either way. The shield's one rule says that while untrusted, nothing outlives the page. **Recommended scope, to record as a principle:** "The shield governs what sites leave behind, not what the user chooses to keep." Starring is the user's act, as bookmarking in a private window is.
2. **A principle proposed from your Appearance ruling** (2026-11-25 11:31): "**The container decides.** Where one thing works inside another, the one it works inside decides how it looks: websites follow Mako's Appearance, not the system's." It rests on D209.
3. **The master switch's open question** (approved 2026-11-25 00:59, with one question left open). A member that doesn't follow the switch is either fixed at one form (as built) or has its own form for each side. I recommend recording the fixed form as decided, since it is built and nothing has asked for the other.
4. **Not recorded, since I can't find a ruling in the log:** the pill over an error page (draft 1's C14). The build shows the page under it. Do you keep that?

## A. New entries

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
- **Principles:** Familiarity. **Open beside it:** G31 (bookmarks); the scope in ruling 1 above.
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
- **Principles:** Familiarity. **Changes:** D198 (panel → window), D188.
- **Reopen trigger:** None.

### D207. The Sidebar's tabs: Open, History, Favorites
- **Decision** (the Human, 2026-11-25 10:58–11:04; N1, 2026-11-26 12:52): three tabs, alike in look and behaviour. History and Favorites are complete lists with a filter. Clicking an item opens it as a new lane in Open. History's foot has Clear History, with a confirmation in place.
- **Why:** One familiar place for what is open, what was visited and what was kept.
- **Principles:** Familiarity, Simplicity. **Changes:** D50 ("Show History" is built).
- **Reopen trigger:** History grows past what a filtered list serves.

### D208. Appearance
- **Decision** (the Human, 2026-11-25 10:43, 11:31; 2026-11-26 12:42): a setting with Light, Dark, or the system's (the default). It governs our pages, the windows' own parts, and the websites' colour scheme. Sites that read the scheme only at load change at their next load; Mako forces no reload. A notice on a forced system change is deferred.
- **Why:** The container decides (ruling 2 above).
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
- **Decision** (the Human, 2026-11-24 21:24): a lane is selected on press (Chrome's tabs). While dragging, the viewers preview the drop: live for running lanes, a placeholder card for the others, so a drag never starts a site.
- **Why:** Familiarity; and Security for the placeholder (no visit without a choice).
- **Reopen trigger:** None.

### D212. A refused port shows our error page
- **Question:** WebKit shows `about:blank` with no failure for a refused port (`localhost:9`).
- **Options:** (a) our own blocked-port list; (b) detect WebKit's swap to a blank page and show our error page over it; (c) leave it.
- **Decision** (the Human, 2026-11-24 22:40): (b). No list of our own (D122 kept).
- **Why:** The user sees why nothing loaded, and the engine keeps the only list.
- **Principles:** Familiarity; the engine's rules followed (D122).
- **Reopen trigger:** WebKit reports the refusal itself.

### D213. Chromium on a track of its own; the engine work leaves M6 (G32)
- **Question:** The CEF probe's verdict: should Mako move to Chromium, and what happens to M6's engine-bound tasks?
- **Decision** (the Human, 2026-11-25 13:39–16:24; 2026-11-27 22:19): stock CEF in the Alloy style, Mac first, in its own repo, `mako-browser`. Our own Chromium build is rejected. WebView2 goes. The dialogs refactor (D186), permission prompts (P1's ruling: ask every time untrusted, remember per site trusted) and saved passwords (G19) leave M6 for that track (its C4). `browser` keeps progressing on WebKit. `mako-browser` uses `browser` as its oracle: it reuses what fits, but isn't bound to it.
- **Why:** The probe met the judged criteria the Human weighed, and stock CEF follows Chromium's updates without our own build. The oracle avoids a shared crate's setup cost and a copy's drift, and WebKit work keeps moving.
- **Rejected:** our own Chromium build (an estimated 10–20% smaller, unmeasured, for a build at every update); a shared crate; a copy ported by hand; one repo with the engine chosen at build time.
- **Changes:** D49 (WebView2), D186 (moves). **Closes:** G32. **Reopens:** D1 for `mako-browser` only.
- **Reopen trigger:** The Chromium track can't catch up, or WebKit becomes the demo's engine for good.

## B. Amendments to existing entries
- **D39:** a lane keeps its split until a restart, not over it (D201). The split is evened when the lane's pages change.
- **D54:** replace the Decision with D201's launch: the launcher whenever nothing is selected, at launch and after the last lane closes.
- **D181:** the minimum size is 600 by 320 (D198). Rename it "The Sidebar's width".
- **D188 and D198:** Settings is a window (D206). An old file's settings page is dropped on reading (D200).
- **D166:** Changed by D202. **D118:** by D205. **D29, D31:** by D199 and D200. **D127:** by D210. **D50:** Show History is built (D207); a branching history stays open.
- **D48, D51:** reopened at M6's planning; moved to the Chromium track (D213).
- **The trust model's table** (level 1): "the rows pane", "the settings and error pages" → "the Sidebar", "the Settings window and the error page".
- **Every remaining "row" and "rows pane"** in WHY's prose → "lane" and "Sidebar" (D203), except in quotes and identifiers.

## C. Principles
- **Trust is a customizable master switch** (approved 2026-11-25 00:59). Record it with its evidence: D154, D167, D168, and M6's Trust settings. Ruling 3 above settles its open question.
- **Familiarity** gains evidence: D199, D201, D202, D203, D204, D205, D206, D207, D209, D211, D212.
- **Simplicity:** D199, D200, D207. **Security:** D201, D211. **The shield's one rule:** D201; ruling 1's scope.
- **Made against a principle:** none, unless ruling 1 is left unscoped.
