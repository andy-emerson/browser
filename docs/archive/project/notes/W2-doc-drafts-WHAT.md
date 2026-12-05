# W2 doc review: WHAT.md drafts (for the Human's approval)

Drafted 2026-12-04 from the code at `w2/t5-unvisited` 763cfc3. Each item is an edit to `docs/WHAT.md`. A change that only adds also removes or rewrites what it replaces.

1. **The UI's list (line ~35).** Replace "the panels over the page: the downloads panel, the find bar, the notice panel, …" with:
   > the panels over the page (the downloads panel, the find bar, the suggestion list under the address field, Linux's ☰ menu, Clear Browsing Data… and Keyboard Shortcuts), and the notice pane on the right.

2. **Launch (line ~72).** Replace "Every launch starts untrusted at the launcher" and "If reading a file left a notice, the Sidebar opens" with:
   > Every launch starts at the launcher, with nothing loaded … The trust switch starts as the At launch setting says: by default as it was at quit, and untrusted at a first launch or when the setting can't be read (D227). Notices found at launch open the notice pane once, without taking the keyboard.

3. **Layout (line ~73).** Add after "The panels lie over the page and never move it":
   > The notice pane floats over the right edge of the page area and never narrows the pages, with or without the Sidebar. Views over the pages stack, from the bottom up: the notice pane, page dialogs, the find bar, the downloads panel, the suggestion list, pop-ups. While the pane would cover the find bar, the bar sits beside it.

4. **Navigation bar (line ~77–79).** Replace "at its right the favorites star and the notice icon" with "at its right the favorites star". Replace the last two items with:
   > the shield, Downloads, and ☰ on Linux (the menu) or a gear on the Mac (Settings), each system's bar carrying only its own icon;
   > last, the bell, which opens and closes the notice pane and shows how many notices are open.

5. **Address field (line ~182).** Append:
   > Typed text is an address or a Brave search by D215's rules. A password before a host is refused, never searched. While typing, a list under the field shows the best matches from what's saved (history as recorded, favorites, open lanes), with the best one completed in the field. Accepting a completion opens the saved address exactly (D216). Nothing leaves the machine while typing.

6. **Notices (line ~192–199).** Rewrite the whole item:
   > **Notices** (D229). The bell at the bar's right end opens the notice pane, which floats over the page's right edge.
   > - Each notice is a line that expands to show its details and buttons.
   > - A notice that only needs acknowledging has a ✓ on its line. One that needs an answer (Trust now, Settings) shows its buttons when expanded.
   > - Sort switches between Newest first and Oldest first. Acknowledge All, greyed when there is nothing to acknowledge, clears every acknowledge-only notice.
   > - Identical notices merge into one with a count.
   > - A notice leaves when answered, acknowledged, or no longer true (no timers). The pane's messages are a closed set, and Rust acts only on notices still open.
   >
   > The kinds today:
   > - trust at launch couldn't be read;
   > - a page couldn't be opened, which stays until that page opens;
   > - refused addresses and refused navigations;
   > - a shell that ended with an error;
   > - an error page that couldn't be built.
   >
   > The Sidebar keeps its own notice for damaged files and failed saves.

7. **Trust (line ~206+).** Replace "The browser starts untrusted at every launch, and the switch is never stored" with:
   > The switch is kept over a restart and set at launch by the At launch setting (D227).

8. **Settings (line ~118–120).** Add At launch (as it was at quit, always untrusted, always trusted) to the settings list. Rewrite "How a value is kept":
   > Each value is read on its own, and a bad one falls back alone. `settings.toml` is version 2 (D230):
   > - An older file gets defaults for any missing keys and is saved at once.
   > - In a current file, a missing key is damage, reported like a bad value.
   > - A damaged file is set aside (`settings.toml.damaged-…`) before a new one is written.
   > - Every save writes a temporary file and renames it.

9. **Opening behind (line ~131).** Append:
   > The new lane goes first in the list (D217). It is named by the link's text until it loads (D218). Lanes can also be added without visiting, from a favorite or a History item dropped on the Open tab (D218).
   Change "after its page's lanes" to "first in the list".

10. **The Sidebar's pills.** An unloaded lane's second line is its site, or "Local file", with the full address on hover. After a click, no tooltip shows until the pointer moves.

11. **Files (line ~322).** Change "`settings.toml`, the settings (D180), version 1" to "version 2 (D230)". Add `trusted` to the `navigator.toml` description: it records the switch at quit, kept in version 5.

12. **Excluded from v1 (line ~764).** Remove "searching from the address field (D180)". D215 reopened it.

13. **Maps.** Built map: the node "Navigation bar: address field, notices" gains "search and suggestions (W2); notice pane (W2)". The intended map's W2 node ("Sidebar: where new lanes go, the queue, bookmarks", or as worded) is marked built once you rule W2 earned. Check that the built map stays a subset of the intended map.
