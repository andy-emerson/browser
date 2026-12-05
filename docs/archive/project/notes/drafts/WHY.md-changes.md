# WHY.md: M6's changes (draft for the Human)

Draft, 2026-11-24, from `m6/merge` at `81ada17`, the Agent's decisions log (`m6notes/d.md`) and the M6 plan. Nothing here is recorded yet. Part A is the Human's closed decisions, as new entries. Part B amends existing entries. Part C lists the Agent's own-reasoning calls from the build. They are **not** recorded as closed: each waits for the Human's ruling. Part D is the principles table's evidence.

Numbers continue from D198. Where the log gives no time for a ruling, the entry says only "2026-11-24".

Two points the sources don't settle, marked **[confirm — the Agent: P1 was approved ("I agree with your permission prompts recommendation", 2026-11-24 11:39); the v5 shape was delegated ("make the necessary edits"), so it is the Agent's call, listed for ruling]** where they come up:
- **P1:** what the Human ruled. The plan's recommendation is drafted here.
- **S1:** whether the Human approved the v5 shape as built, or only the plan's question. The log has the shape as the Agent's reasoning.

---

## A. New entries (closed by the Human)

### D199. Sections in the sidebar (G15)
- **Question:** How are lanes grouped? G15 asked how folders are made, renamed and deleted, and how pages move between them. It held that "how links are grouped comes first; folders may not be the answer", and that when grouping comes, lanes drag freely across it.
- **Options:** (a) folders as D31's `folder` field had them, with pairing only within a folder; (b) named, collapsible sections that a lane may or may not belong to, with the existing drag; (c) wait for bookmarks (G31) and group there.
- **Decision** (the Human, 2026-11-24, in M6's plan): (b). The sidebar holds loose lanes and sections. A section can be made, renamed, collapsed and deleted. Lanes move in and out of a section by the existing drag, unchanged, and pair across sections freely. "Folder" is renamed "section". Bookmarks wait until sections have been seen in use.
- **Why:** It is the grouping Arc and Safari's tab groups use, so it is familiar. It is built on the drag that exists, so there is no second way to move a lane. Over (a): a folder field that limits pairing is the restriction G15 wanted gone. Over (c): grouping is needed now, and bookmarks are still undecided.
- **Principles:** Familiarity, Simplicity.
- **Closes:** G15. **Changes:** D29's folders and D31's `folder` field (read from old files as sections, D200). Moves "folders" from M8 to M6.
- **Reopen trigger:** In use, sections don't do the grouping that bookmarks or favorites would (G31).

### D200. `navigator.toml` version 5 (S1)
- **Question:** How are sections saved, along with the state that the restart rule (D201) now keeps?
- **Options:** (a) reuse D31's per-row `folder` field; (b) a section record of its own in a new version.
- **Decision** (the Human, 2026-11-24 **[confirm: the shape below, or only the question]**): (b), as version 5. The file is one ordered `[[item]]` list, so the sidebar's order is kept. Each item is a loose lane (`kind = "row"`) or a section (`kind = "section"`, with `id`, `name`, `collapsed` and its lanes). The file also holds `selected`, `focused`, `pane` and `[window]`. Each lane holds its `dividers`, and each web page its `zoom` when that isn't the default. Versions 1–4 are read and converted, and a non-empty `folder` becomes a section. An old file's settings page (D188) is dropped on reading.
- **Why:** TOML can't interleave two arrays of tables, so a single list is the only way to keep loose lanes and sections in their order. One format change covers both sections and the restart rule. Over (a): a per-row field can't hold a section's name, its collapsed state or an empty section.
- **Principles:** Simplicity, Optimization (one thing well); D31's versioning.
- **Changes:** D31, D44 (selection, focus and dividers are now saved), D177 (version 4 is superseded), D188 ("stays at version 4").
- **Reopen trigger:** A field that is needed doesn't fit the item list.

### D201. Nothing changes over a restart but the pages reloading (changes D54, D39; closes S2)
- **Question:** What should a relaunch show? D54 opened on the empty view, D39 reset a split, zoom wasn't kept, and the pane, the selection, the focus and the window's frame were all lost.
- **Options:** (a) as before: the empty view, nothing selected, splits even, zoom reset; (b) everything as it was at quit, with the pages loading again; (c) some of it kept (the selection, say) and the rest reset.
- **Decision** (the Human, 2026-11-24): (b). After a relaunch the sidebar's lanes and sections (collapsed or open), the selection, the focus, each lane's split, the pane open or closed, the window's frame and each page's zoom are as they were at quit. The shown lane's pages load again, and every other lane waits unloaded until it is selected (D30). The empty view at launch now shows only when there is nothing to restore: no selection was saved, or the saved one is gone. A split is no longer reset when another lane is selected. It is evened only when the lane's pages change. A section's collapsed state is kept (S2).
- **Why:** Browsers and file navigators come back as they were left, so a reset is something the user has to learn. Over (c): one rule with no exceptions to remember.
- **Principles:** Familiarity.
- **Changes:** D54 (the empty view at launch), D39 (the split reset), D38 (the focus is saved), D44 (state is saved). (No WHY entry ruled zoom unsaved; that was `WHAT.md`'s wording only.)
- **Not changed:** the trust switch is still not saved (D154). See C21 for how the two meet.
- **Reopen trigger:** A restored state proves wrong in use (a lane that is costly to reload, say).

### D202. A keyboard way out of a terminal on Linux (G33)
- **Question:** On Linux a terminal takes every key, Ctrl+Tab included, so only a click leaves it (D166's reopen trigger).
- **Options:** (a) leave it as D166 has it; (b) reserve Ctrl+PageUp/PageDown as previous and next lane, even in a terminal; (c) a key that focuses the address field.
- **Decision** (the Human, 2026-11-24): (b). On Linux, Ctrl+Page Down and Ctrl+Page Up are Next and Previous lane from anywhere, a terminal included, and the view holding the keyboard never gets them.
- **Why:** GNOME Terminal uses these keys for its tabs, and Chrome uses them beside Ctrl+Tab. Shells and terminal programs rarely bind them. Over (c): it moves between lanes, which is what leaving is for, and it adds no new key to learn.
- **Principles:** Familiarity.
- **Changes:** D166 (one exception to "the terminal gets even the reserved keys").
- **Closes:** G33.
- **Reopen trigger:** A terminal program the user relies on needs Ctrl+PageUp/PageDown.

### D203. "Lane" for a row, and "Sidebar" for the pane
- **Question:** What does the user-facing text call a row and the pane?
- **Decision** (the Human, 2026-11-24): "lane" replaces "row" in everything the user sees, and the pane is named "Sidebar": New Lane, Close Lane, Next Lane, Show Sidebar and the rest. See C7 for the scope as built (the code keeps "row").
- **Why:** The Human's word. "Sidebar" is what Safari and Arc call it.
- **Principles:** Familiarity.
- **Reopen trigger:** None.

### D204. Favorites
- **Question:** How does a user keep a page to come back to, while bookmarks (G31) stay open?
- **Decision** (the Human, 2026-11-24, added to M6's plan): a favorites toggle on the bar keeps the shown page in a list of favorites. A favorite is a page, not a lane. The list is shown in the launcher (D205), and a favorite opens in the launcher's place. As built: a star in the address field, Ctrl+D or ⌘D, and `favorites.toml`. Those details are C8–C11.
- **Why:** Every browser has it, and it gives the launcher something to start besides a terminal.
- **Principles:** Familiarity.
- **Open beside it:** G31 (bookmarks). **[Human to rule: do favorites close G31, or does G31 stay open for bookmarks in the sidebar?]**
- **Reopen trigger:** Bookmarks are designed (G31).

### D205. The launcher as a grid of cards (changes D118)
- **Question:** What does the launcher show, now that it lists favorites as well as Terminal?
- **Decision** (the Human, 2026-11-24, added to M6's plan): a launcher redesigned on JupyterLab's model, with cards under headings: "Start" (Terminal) and "Favorites". What is built is in C18.
- **Why:** JupyterLab's launcher is the model D118 named. Cards under headings make room for more kinds later.
- **Principles:** Familiarity.
- **Changes:** D118 (the launcher's content).
- **Reopen trigger:** A new kind outgrows the two headings.

### D206. Permission prompts: what is remembered (P1)
- **Question:** When pages ask for the camera, the microphone or notifications, is the answer remembered, and in which trust mode?
- **Options:** (a) ask every time; (b) remember per site in trusted mode only; (c) remember in both modes.
- **Decision** (the Human, 2026-11-24) **[confirm the ruling; this draft assumes the plan's recommendation]:** ask every time while untrusted, and remember per site while trusted.
- **Why:** The shield's one rule: untrusted, nothing outlives the page. Trusted, things are kept.
- **Principles:** The shield's one rule; Security.
- **Gates:** M6's second half (permission prompts), after the CEF probe's verdict. Not built.
- **Reopen trigger:** The probe's verdict moves prompts to another engine.

### G19: deferred, not closed (for `HOW.md`, not WHY)
The agreement records a deferred decision in `HOW.md` as a gate, with a named stop. The Human deferred G19 (saved passwords) to M6's second half, after the CEF probe's verdict: WebKitGTK has no password store, and WKWebView's AutoFill isn't offered to apps like ours. No WHY entry is drafted. D48's and D51's reopen trigger, "Planning M6", is met. Their reopen notes should say they were reopened and deferred to the probe's verdict, 2026-11-24.

---

## B. Amendments to existing entries

**D38. The focused view.** In the Decision, replace "It isn't saved." with "It is saved (D201)." Add **Changed by:** D201.

**D39. The divider.** Replace the Decision with: "It starts at equal shares and can be dragged. A lane keeps its split when another lane is selected and over a restart, and the split is evened only when the lane's pages change (D201). A drag writes nothing to disk itself, and its split goes out with the next save (C5)." In the Why, replace "Not saving it keeps `navigator.toml` to what the user arranged on purpose." with "A split the user set is kept like the rest of their arrangement (D201)." Add **Changed by:** D201. Update D177's "reset as D39 says" to "kept, as D39 says".

**D44. The navigator file, version 2.** Add **Changed by:** D200 (version 5 saves the selection, the focus and the dividers).

**D54. The empty view.** Replace the Decision's first sentence with: "One default: the empty view whenever there is nothing to show. At launch, that is when no selection was saved or the saved one is gone (D201). Otherwise the saved lane is shown." Add a sentence (wording pending C4): "When the last lane the sidebar draws closes, the empty view shows, even if lanes remain inside collapsed sections." Add **Changed by:** D201. The Why still holds for the cases left: nothing starts unasked when there is nothing to restore.

**D181. The rows pane's width.** Rename it "The sidebar's width". Replace "As built (approved by the Human, 2026-11-23)" with: "**As built in M6:** the window's minimum width is 600 px (D198), and the minimum height is 320." Remove the 480→500 sentence, since that history is in the log. Keep "Changed by: D198".

**D188. Settings, Keyboard Shortcuts and Clear Browsing Data as built.** Replace the first bullet ("The settings page shows in a row of its own … stays at version 4.") with: "**Settings** is a panel from a bar button (D198). There is no settings page, and an old `navigator.toml`'s settings page is dropped on reading (D200)." The rest stands. In the Decision's lead, "a page in a row" becomes the rejected option it now is: add to **Options:** "rejected in M6 by D198: the page in a row."

**D198. Settings on the bar.** Add **As built (M6, `39b839a`):** "the gear sits left of Downloads; the panel is 400 px wide, under its button, over the page; the settings are as D180 lists them." The choices in C19 wait for the Human's ruling.

**D166.** Add **Changed by:** D202 (Ctrl+PageUp/PageDown on Linux).

**D118.** Add **Changed by:** D205.

**D29 / D31.** Add **Changed by:** D199 and D200 (`folder` read as a section).

**D48, D51.** Reopen trigger met. Add: "Reopened at M6's planning and deferred to the CEF probe's verdict (G19, the Human, 2026-11-24)."

---

## C. The Agent's own-reasoning calls, for the Human to rule on

None of these is recorded until the Human rules. Each one is from the log. "Rests on" is the log's own label.

| # | Call as built | Rests on | Ask |
|---|---|---|---|
| C1 | v5's single `[[item]]` list; repeated ids in a v5 file are renewed (the first keeps it), while v1–v4 still refuse them | The Agent's reasoning | Approve, or refuse repeats in v5 too |
| C2 | Deleting a section keeps its lanes, as loose lanes in its place, with no confirm | Familiarity (Arc, Safari) | Approve |
| C3 | Next/Previous lane, and a close choosing a neighbour, skip lanes in a collapsed section unless the selected lane is in it; if only collapsed lanes are left, the first lane | Familiarity | Approve |
| C4 | Closing the selected lane when only lanes in collapsed sections remain shows the empty view; D54 then reads "no lanes the sidebar draws" | Familiarity; the Agent's reasoning | Approve the wording change to D54 |
| C5 | A divider drag writes nothing to disk; its split goes out with the next save (quit or signal included) | No write per pixel; no timers (D57) | Approve |
| C6 | Ctrl+PageUp/PageDown are Linux only. The ☰ menu shows Ctrl+Tab, and the Keyboard Shortcuts window lists both. No Mac key | G33's scope; Familiarity | Approve, or ask for a Mac key (⇧⌘] / ⇧⌘[) as its own decision |
| C7 | "Lane" in user-visible text only; identifiers, message names, `navigator.toml` keys and the literate prose keep "row", and a code rename is open work | The Human's word; the Agent's scope | Approve the scope and the open-work item; rule whether `WHAT.md` says "lane" (see the WHAT draft) |
| C8 | The toggle is a star, not a heart | Familiarity (Chrome, Firefox, Edge) | Approve |
| C9 | **Principle conflict:** a page can be starred in untrusted mode, and `favorites.toml` is kept either way. Starring is the user's act, not the site's (as bookmarking in a private window is) | Familiarity vs the shield's one rule | Close the conflict with a scope, to be recorded as a principle (for example: "the shield governs what sites store, not what the user saves") |
| C10 | `favorites.toml` is its own file (version 1, `[[favorite]]` with `url`, `title`), not part of `navigator.toml` | The Agent's reasoning | Approve |
| C11 | Favorites as built: an address matches in standard form minus the fragment; only `http`, `https` and `file` pages can be starred (the star greyed elsewhere, D121); the title is the one at starring; the list keeps starring order; Ctrl+D/⌘D sits in History after Home, a page gets Ctrl+D first, a terminal always; launcher entries are buttons, so nothing opens from our view by a middle-click | Familiarity; D121; Security | Approve |
| C12 | **Held:** a refused port (`localhost:9`) shows `about:blank` with no failure. The fix `c278d40` (our own blocked-port list) is reverted (`9d09bd1`). Options: keep the list (against D122's "no list of our own"); detect WebKit's swap to `about:blank` and show an error page over it; leave it (B77) | Familiarity vs Trust | Choose one |
| C13 | A blank title clears the page's title, so the pill shows its detail line. Because WebKit blanks the title at each commit, a blank is checked by reading `document.title` in a script world of ours at the load's finish. The old title is held through a navigation only within one site (scheme, host, port), and a failed load settles the title. The script world was security-reviewed (`47b88ac`) | Familiarity; Security; no timers | Approve, including the new script of ours in content pages, which is a new use of an isolated world beside D184's two |
| C14 | **For the Human:** over an error page the pill shows the page under it. Options: the failed host as title (Chrome); the error page's heading with the host as detail; as now | Familiarity vs current design | Choose one |
| C15 | A download to a chosen folder is numbered against that folder only (wry's numbering against the system Downloads is undone). Known ambiguity: a site's own `notes (3).txt` can save as `notes.txt` | The Agent's reasoning | Approve with the ambiguity recorded |
| C16 | The sections UI: "+ Section" at the sidebar's foot makes "New Section" at the top, ready to rename; no menu item; rename by double-click or F2; ✕ deletes with no confirm; a drop on a collapsed header appends and stays collapsed; sections reorder by their header; a double-click toggles twice before renaming (no timer); a selected lane in a collapsed section is hidden (Arc keeps it visible) | Familiarity (Arc); no timers | Approve; rule the hidden-selected-lane case |
| C17 | Restore as built: the pane's state and the window's frame are kept in `navigator.toml`, with no file of their own; zoom is kept on the page; the new keys stay in version 5 (unreleased); the frame is read at each save and not while full screen, maximized or minimized; the window opens on the screen it overlaps most, clamped | Simplicity; D58 | Approve |
| C18 | The launcher as built: no address field (the bar takes typing); a favorite card shows the site's initial, not its favicon (icons live in memory only while their page is open, D170, and showing them would loosen the launcher's content policy); no drag to reorder | Familiarity; Security | Approve initials over favicons; rule on reordering |
| C19 | Settings as built: the gear sits left of Downloads; the gear toggles the panel, while Settings… and ⌘, only open it (Safari); the panel stays open while its folder chooser or dropdown is up; Escape discards a half-typed Home; an old settings page is dropped on reading, and an empty lane goes with it | Familiarity (Safari) | Approve |
| C20 | A bug older than M6 became an M6 task (T18: panels drawn cut short under about 500 px tall) instead of being recorded and left | Claims | Approve (process) |
| C21 | **For the Human (restore vs D154):** a relaunch loads the shown lane untrusted. That is a network request at launch with no action by the user, and a user who quit trusted gets a signed-out load until they flip | The restart rule vs D154 | Accept, or choose another (don't load the restored lane until it is clicked; save the switch) |
| C22 | The port fix reverted on its branch so the rest could merge, kept in history | The Human decides conflicts | Note only |

---

## D. Principles: evidence to add once the entries are approved

- **Familiarity:** D199, D201, D202, D203, D204, D205.
- **Simplicity:** D199, D200.
- **Optimization:** D200.
- **The shield's one rule:** D206. C9 is pending as a possible scope.
- **Made against a principle:** none of A. C9, C12 and C21 are the open conflicts.

---

## E. Added since this draft (to fold in at M6's doc review)

Rulings after 2026-11-24 evening supersede parts of A–C above: D54 (launch at the launcher, untrusted, nothing loaded, no lane marked; the launcher whenever nothing is selected), D39 (a lane keeps its split until a restart, not over it, so D201's "each lane's split" and C5 change), C4, C12, C14, C16, C18, C21 and the bar (☰ right-most on both systems, Settings directly on the Mac). Their entries are in `M6-agent-decisions.md`; this draft is redone from it at the review.

### New principle (approved by the Human, 2026-11-25 00:59): trust is a customizable master switch
The trust toggle owns no behaviour; it switches a set of behaviours, each with its own setting in Settings that links it to the toggle or fixes it. A new behaviour with a safer and a looser form joins the set, linked by default.
- **Evidence:** D167–D168 (what the toggle governs today); D154.
- **Gates:** a Trust section in Settings listing the set; every later trust-governed feature (permission prompts, saved passwords).
- **Reopen trigger:** a behaviour that can't be expressed as safer or looser.
- **Open within it:** whether an unlinked behaviour is fixed at one value or has its own trusted and untrusted values (the Agent recommends one fixed value).
