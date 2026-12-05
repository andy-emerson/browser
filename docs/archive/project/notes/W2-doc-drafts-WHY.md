# W2 doc review: WHY.md drafts (for the Human's approval)

Drafted 2026-12-04 by the Agent from the rulings recorded in `claude/reviews/M6-agent-decisions.md`. Each entry below is a change to `docs/WHY.md`. Nothing is recorded until you approve.

## 1. D215, rewritten in place: what the address field treats as an address
- **Question:** What does the address field do with text that isn't an address?
- **Options:**
  - (a) nothing, as D180 had it;
  - (b) search with one fixed engine;
  - (c) search with an engine chosen in Settings.
- **Decision** (the Human, 2026-11-27 to 11-28; refined 2026-12-01, R3 to R5): (b), Brave Search, with no setting. Typed text is read in this order:
  1. **Text holding a password before a host** (`name:password@`) is refused, with or without a space, so a password never leaves the machine (D20).
  2. **Text with a space** is a search, even when it starts like a scheme (`HTTP: the definitive guide`).
  3. **A single name with a port and a path** (`nas:8080/admin`) is an address over `http://` (D78). A bare `name:port` (`nas:8080`, `chapter:12`) is a search.
  4. **`localhost`, IP addresses, anything with a scheme, and text with a dot** stay addresses. Other text with no dot and no scheme is a search.
  5. **Text with an `@` but no password** (`bob@nas`, `someone@example.com`) is a search.
- **Why:** Every browser searches from its address field. Brave Search has its own index and profiles no one. One engine needs no setting.
  - Refusing passwords even with a space follows the trust principle: a pasted secret never goes to a search engine. A search for that syntax is a rare loss.
  - "A space means search" removes a list of schemes that D215 never defined, and text with a space could never open as an address anyway.
  - Port-and-path keeps D78's local addresses without making `chapter:12` a web address. This follows Firefox, which visits a host followed by a path.
- **Rejected:**
  - For the overlap of a password and a space: letting the space win, which sends the password to Brave; and stripping the password before searching, which silently rewrites what was typed.
  - For names with ports: any `name:port` being an address, which turns `chapter:12` into a URL; and every single name being a search, which breaks D78.
- **Principles:** Familiarity, Minimalism, Trust.
- **Changes:** D180. Refines D78 for single names.
- **Reopen trigger:** Brave's results prove weak, its terms change, or real local addresses are refused often.

## 2. D218, one addition
Append to D218's Decision:
> A lane added from a link is named by the link's text until it loads. An unloaded lane's second line in the Sidebar shows its site, or "Local file", with the full address on hover (the Human, 2026-12-04; the full address as the second line was rejected as unfamiliar).

## 3. D227, rewritten in place: trust at launch
- **Decision:** adds to the existing text:
  - If the setting can't be read (a bad value, an unreadable file, or a missing line in a current-version file), Mako launches **untrusted** and posts a notice with **Trust now** and **Settings**.
  - A first launch with no settings file is untrusted with no notice.
- **Why (added):** a failure to read a choice lands on the safer side, under the new principle below.
- **Rejected:** falling back to "as it was at quit", which fails open.

## 4. New D229. Notices live in a notice pane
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
- **Principles:** Familiarity, Trust; no timers.
- **Intended uses, not built:** a developer feed behind the Develop toggle (W11); a summary of what blocking caught.
- **Reopen trigger:** the floating pane feels crowded beside the Sidebar.

## 5. New D230. Settings files carry a version, and migration fills only what's missing
- **Decision:** `settings.toml` is version 2. Reading an older version fills each **missing** key with its default and saves the file at once. Bad values stay as written and are reported as damage. In a current-version file, a missing key is damage and is reported one by one. Saves write a temporary file and rename it, so a failed save never loses the file.
- **Why:** A file that predates a setting is a cause to fix once (migration), not a case for every launch to guess at (the Human, 2026-12-04).
- **Rejected:** treating a missing line as unset for ever.

## 6. New principle, for you to close (already ruled 2026-12-01; this is its wording)
> **When Mako can't honour a saved choice, or changes one on its own, it takes the safer path, says so once in the notice pane, and offers one click to what you chose. Never a dialog.** Not at quit, where you are present and asked directly (D226).
- **Evidence:** D227 (trust at launch); D31 (a damaged lanes file set aside and said once); D230; the deferred Appearance notice.
- **Reopen trigger:** notices pile up at launch often enough to be noise.

## 7. Small records
- **Linux Settings window:** it takes Escape and ⌘/Ctrl+W, as GNOME dialogs do. Kept by the Human, 2026-12-04.
- **The menu button:** each system's bar carries only its own icon (☰ on Linux, the gear on the Mac), placed by Rust when the page is served. This follows the Human, 2026-12-04, and the no-unused-code rule.
- **Tooltips in the Sidebar:** after a click, no tooltip shows until the pointer moves, as browsers do. This fixed a late tooltip found by the full-screen scenario.
