# M6 review 2 (2d63421..8b7889b): cross-cutting findings

No security hole found. Every new pane message (`favorite-drop`, `command`, `list`-tagged section messages, `move-favorite.section`, `clear-history`) is closed-set, its ids go through `valid_id`, and Rust re-checks against what it holds. The launcher's `open-lane`/`remove-lane` need 2-3 starred-form URLs and must be in the list.

## Broken (edge cases)

1. **The lane menu can star the wrong lane.** `assets/chrome/pane.html` (lane menu click) sends `select {row}` and then `command toggle-lane-favorite`. The command names no row, and Rust acts on whatever `focus_at()` holds (`ui.md` `lane_target`). If the select doesn't take (`Chosen::Unknown`, for example because the chosen row closed itself or was merged between menu-open and click), main ignores it (`main.md:2032`) and the command toggles the lane that was selected before. Scenario: right-click lane B, B's only page closes itself, choose the item, and lane A gets starred. Fix: have `command` carry the row id and let Rust check it. Confidence: medium on the mechanism, low on how often it happens.

2. **The drop on the Favorites tab doesn't follow "the star's rule" as the prose claims.** `ui.md` `add_page_favorite` copies `star_target` but drops the bar's conditions (`ours`, meaning not a refused or error page, and a non-empty shown URL; `Ui::bar`, ~4302). A page dropped while it shows a refused-navigation error page is starred under its navigator address, which the star would refuse. The prose at `ui.md:2700` and `~7807` says "by the star's rule". Confidence: medium.

3. **The pane's drop highlight promises more than Rust does.** `pane.html` `starable()` checks only the kind. It lights the tab for pages that are already favorites, and for `about:`/`data:`/empty pages. Rust then returns `None` and nothing happens, with no feedback. Minor UX; confidence: high.

## Vestigial

4. **The v2 file struct still serializes.** `ui.md:7473` `FavoritesText`, which is now read-only for v2, still derives `Serialize` and has `skip_serializing_if`. Its name also reads as if it were the current format; `FavoritesTextV2` would say what it is. Confidence: high.

5. **The bar's shield default is defined in three places.** `index.html:171` (HTML attributes), the initial JS `state.shield`, and the `state.shield != null` guard. `state = next` replaces the state whole and Rust always sends `shield`, so the guard and the JS default overlap the HTML. Minor.

## Redundant

6. **The rule that turns a page into a (url, title) favorite is written three times.** `star_target` (~7769), the closure in `lane_pages` (~7828) and `add_page_favorite` (~7841) each repeat the kind check, `favorite_address` and the `titled` check. Finding 2 is one of those copies drifting already. One `page_favorite(&Page)` would serve all three. Confidence: high.

7. **The four Favorites section arms in main are copies of each other.** `main.md:2079-2122`: each one rebuilds the `PaneMessage` it just destructured, calls `favorites_section`, then either `favorites_changed` or `answer`. A single arm, `m @ (Rename|Delete|Collapse|Move)Section { list: Favorites, .. }`, would do the same.

8. **The Favorites filter is cleared twice for a new section.** The pane sends `filter ""` (`pane.html` newSection click), and main also calls `set_filter(Favorites, "")`. Harmless, but two owners for one rule.

9. **`favorite_drop` double-pushes.** It calls `favorites_changed()` (which pushes the pane) and then `answer(ended)` (which pushes again). Minor.

## False prose

10. **`ui.md:7039-7040` says the launcher shows only one-page favorites**, "each opening in the launcher's place". Now it shows every favorite and the sections, and a lane opens as a new lane. This is the section intro of "The favorites", which the batches didn't touch.

11. **`main.md:4308-4311` (launcher layout) is out of date.** It says "Favorites holds the starred pages, each a card that opens it in the launcher's place". It doesn't mention lane cards, the h3 section headings, or that `open-lane` goes to `open_lane`.

12. **`main.md:5745` says the favorites "change in five places".** The Favorites section messages (new, rename, delete, collapse, move: `favorites_section`, `Favorites::new_section`) also change and save the list, so that's six.

13. **`ui.md:1301-1302` has an ambiguous "It".** "It answers true whenever the section is there…" follows a sentence about all five methods, but means `move_section` only.

## Minor

14. **The launcher's empty message can sit beside section headings.** `launcher.html` `showFavorites` shows "No favorites yet" whenever `items` is empty, even when empty sections exist and their h3 headings are drawn under the message. The pane checks sections as well.

15. **A launcher's lane card leaves the launcher open.** `main.md` `handle_launcher` sends `open-lane` to `open_lane`, which builds a new lane, while a page card replaces the launcher (`dropped`). `Navigator::fill` exists to fill a launcher in place. This is documented, but inconsistent, and the Agent's choice is not flagged as a decision.

16. **`tools/grokjob.py:34-37` hard-codes one session's trailer.** `TRAILERS` carries a single `Claude-Session:` URL, so every commit the tool makes points at this session.

17. **The "trusted" rename is half done in prose.** Surrounding text in `linux.md` (~3559, "every trusted view") and `macos.md` (~6380, "an untrusted view's own") and `SignInHolder::Trusted` still speak of trust next to the renamed `keeps_site_data`. Cosmetic.
