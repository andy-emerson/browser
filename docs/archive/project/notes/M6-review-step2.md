# M6 review, step 2: project-wide code review (verified)

Two fresh Claude reviewers over `origin/main..2d63421`; the Agent re-checked the findings marked ✔ against the code. Reports kept below verbatim.

## Reviewer A (UI model, our pages)

Scope: src/ui.md (the M6 sections), pane.html, pane-drag.js, settings.html, launcher.html, card.html, index.html. I read the diff and the sections it touches. I ran nothing. Every finding below was checked against the code.

## Broken

**1. A favorite dragged with a whitespace-only filter is refused, and nothing tells the user.** pane.html:1687 against ui.md:7810. Confidence: high.
- The pane decides whether the Favorites list is filtered with `filters.favorites.value.trim()`, so a filter of only spaces counts as no filter and the drag is allowed.
- Rust stores the filter untrimmed (`set_filter`, ui.md ~7826). `tab_asked` moves a favorite only when `self.favorites_filter.is_empty()`.
- `matches("   ", …)` matches every item, so the user sees the whole list in its real order.
- Scenario: the user types a space in the Favorites filter and drags a favorite to a new place. The pane sends `move-favorite`. Rust returns `Nothing`, and the answering state puts the list back. The drop fails with no notice.
- The two checks should agree: either both trim, or both test for an empty string.

**2. The launcher says "No favorites yet" when the user has favorites.** launcher.html:113-115 and :193, with ui.md:7443. Confidence: high.
- `Ui::launcher` sends `favorites.list()`, which holds only the one-page favorites.
- The empty note is shown whenever that list is empty.
- Scenario: the user's only favorites are whole lanes (Add Lane to Favorites). The launcher then says "No favorites yet. The star in the address field adds the page it shows." This is false, and the Favorites tab lists them.
- ui.md records the launcher's one-page-only rule as "the Agent's choice, flagged". The empty text was not updated to match that rule.

**3. The shield's label is "undefined" until Rust's first state arrives.** index.html:194 and :283, with the `render()` call at :466. Confidence: high. The effect is brief.
- `render()` now reads its label from `state.shield`, which comes from Rust.
- The page's starting `state` has no `shield` field, and `render()` runs once before `ready` is sent.
- So `aria-label` and `title` are set to the string "undefined" until the first `update`. Before M6 the page computed the label itself, so it always had words.
- A screen reader, or a tooltip opened during launch, shows "undefined".

## Vestigial

**4. `assets/chrome/icons/gear-a.svg` ships an icon nothing uses.** Confidence: high that it is unused; it is kept on purpose.
- It is the icon of the rejected Mac gear button. No page references it.
- index.html:111 and ui.md:3090 both say the alternative "is kept at commit de4266f". The commit already preserves it, so the file in the tree adds nothing.
- A test keeps it in place: tests/integration/run.py:28171 and `gear_kept`. Removing the file means removing that check too. That decision belongs to the Human.

I searched for leftovers of the replaced designs and found none:
- `kind-settings`, `state.settings` and the settings page in the bar are all removed from index.html.
- The `settings` page kind survives only as `ReadKind`. It is deliberately dropped on read (`without_settings`) and is documented.
- I found no old History page and no `Popup::Settings`.

## Redundant

**5. Duplicate CSS rules in pane.html.**
- `.row.item { padding-right: 2px; }` (:166) repeats the `padding-right: 2px` that `.row` (:85) already sets.
- `.row.item.several .pill { padding-left: 4px; border-color: var(--line); }` (:169) is identical to `.row.several .pill`, which already matches item rows.
- Both can go without changing anything drawn. Confidence: high.

## Minor / unchecked

**6. settings.html:199 uses `Element.checkVisibility()`, new in M6.**
- Older WebKit does not have it: before Safari 17.4, and WebKitGTK before about 2.44.
- On such an engine, Tab throws inside a keydown handler that has already called `preventDefault`. Tab then does nothing in the Settings window.
- Unchecked. The impact depends on the minimum WebKit version supported.

**7. One `seq` counter is shared by lane drops, tab choices and favorite drops.** pane.html:1504 and :1756, with `update`.
- Scenario: a tab is chosen while a drop is still unanswered. The drop's answer, whose `handled` is lower than the current `seq`, is held in `pending` until the tab's answer also arrives. Meanwhile the list stays busy.
- Rust answers every message, so the cost is only latency. Not a bug.

## Checked and consistent (no finding)

- `settings_size`: 580 px on the Mac, 508 on Linux. It matches the CSS: SETTINGS_PADDING 8, SETTINGS_HEADING 28, SETTINGS_ROW 44, SETTINGS_LISTS_ROW 56, in a border-box layout.
- Settings messages ↔ `SettingsMessage`, including `trust` member and link keys.
- `menu_height` and the claim of 27 items.
- Favorites: `toggle_lane`, `move_entry`, and the `favorites.toml` v2 and v1 parsing.
- `navigator.toml` v5: reading `tab` and `[window]` leniently, and ignoring the obsolete `selected`/`focused`/`dividers` keys.
- History items, the cache key, and `remove`.
- Pane messages ↔ `PaneMessage`, including `seq` through `Numbered`.
- The preview and `end-press` paths.
- The pane-drag.js harness: its section, edit and preview ops.

I did not verify the geometry of the drop rule (`crossing`, `target`, `inState`), the section drag, or the "select on press" behaviour beyond reading it.

## Reviewer B (main, wrappers, viewer)

Scope: the diff and the sections it touches. Where I could, I checked claims against the code and against tao 0.37.2 and muda 0.21.2 in ~/.cargo. Nothing was built or run.

## Broken / security

No broken behaviour or security hole was confirmed. These were hunted and found sound:
- **The new trusted views.** The card, the Settings page and the launcher's favorites render untrusted titles. No innerHTML or document.write appears in the card, settings, launcher or pane assets, and the state is sent as serde_json. The Settings view goes through `build_trusted_view` via `ViewHost`, so it keeps the bridge contract and refuses drops.
- **Live Trust settings.** `views_differ` ignores the blocking member while no lists are installed. `refresh_blocking` gates on `Maker::blocking()` (looser form gives None), so a living view never holds lists it shouldn't. `keeps()` drives the store, the icon watch and the Mac sign-in trust consistently.
- **Linux appearance.** Only tao's portal path emits `ThemeChanged` (event_loop.rs:976-981, dummy window id), and main matches it before the window-id arm. Mako's own `set_gtk_application_prefer_dark_theme` doesn't feed back, so `SYSTEM_DARK` is not corrupted by the user's choice.
- **Mac second keys.** muda maps `Code::Tab` to "\t" with a Control mask, so `hide_second_keys` (macos.md:7212) finds both ⌃Tab and ⌃⇧Tab.
- **X11 hand-back.** `Route::Now` presses are never remembered, and releases are tracked separately. `first.event()` doesn't re-propagate, so there is no loop.

## Vestigial

1. **main.md:5817-5818** says "Our own views (the bar, the pane, the downloads panel, the settings panel, …)". There is no settings panel any more. The old design is gone (no `Kind::Settings`, `SettingsView` or `Running::Settings` remain), but this list names it, and it leaves out the Settings window's page and the placeholder cards. Confidence: high.
2. **linux.md:70-71** says "Every view, trusted or content, is built into this one container." This is false now: the Settings page's view is built into the Settings window's vbox (`ViewWindow::build`, linux.md ~1585). mod.md:564 states the exception correctly. Confidence: high.
3. **`ui::KeyWindows::browser`** is written in main.md:1209 (`KeyEvent::Browser`) but never read outside tests. `settings_route` and `show_menus` only read `settings` and `chooser` (ui.md:2274, main.md `show_menus`). The field is dead state, or else routing was meant to consult it. Confidence: high that it's unread; whether it's harmless is unchecked on a Mac.

## Redundant

4. **The view's "trusted" flag is now "keeps site data", but keeps the old name.** `build_content_view(…, trusted)`, Mac `FrontDelegateIvars.trusted` and `watch_icon(view, trusted, …)` still say `trusted`. Main passes `kept` / `keeps()`, and mod.md (~1058) has to explain that "trust" means something else in these files. This is a naming gap that invites a future bug, not a defect now. Confidence: high.
5. **main.md:3501 `handle_settings` repeats `end_drag_here`'s logic inline**: `ui.end_drag_here()` plus the same `drag-ended-here` log with cause "elsewhere". It's deliberate, because it defers `apply_for`, but the log/end logic now exists in two places. Confidence: high. Low impact.

## Minor / unchecked risks

6. **The Linux Settings window can close while the modal chooser is up.** `close_settings` (main.md:3428) doesn't check `keys.chooser`. A WM close on the Settings window while the GTK chooser is up hides the Settings window, but the chooser stays, transient for a hidden window. On Linux `settings_route` ignores `keys`, so nothing guards this; only the Mac path has `Ignore`. Confidence: medium (whether the WM delivers delete-event under a GTK modal grab is unchecked).
7. **The blank-swap record outlives some loads.** It depends on every user load ending in a commit or a reported failure (ui.md "A page swapped for a blank one"). One case would leave `asked` standing: a user load that the engine's navigation hook silently refuses, with no load-failed. A later page-initiated `about:blank` would then show a false error page naming the old address. I found no reachable path (typed addresses pass `user_address` first, and refused redirects report 102/103). Confidence: low. Worth one test that a refused navigation clears `asked`.
8. **macos.md:1432 Settings `show`** computes the AppKit y from `screens.firstObject`, but the result isn't clamped. That's fine only because `ui::settings_frame` already clamps it. Unchecked on a Mac, as the prose says.
9. **macos.md:227 `user_agent()`** gives Safari's UA to every `Container` view, including our own trusted views. This is harmless and matches "every view in the browser window". The prose is accurate; noted only because "asks no site for anything" also holds for the bar, the pane and the rest.

## Count

0 broken or security findings, 3 vestigial, 2 redundant, 4 minor or unchecked.

## Verified by the Agent
A1, A2, A3, A6 (Tab), B1, B2, B3 re-checked in the code: hold. A6 is not a problem on the supported engines (WebKitGTK 2.52, macOS 15's Safari 18).
