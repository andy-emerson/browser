# M6 amendment, 2026-11-26 (the Human, 12:52)

M6's review found it not yet earned. Rather than close it, M6 returns to building with the review's fixes and three small features, then a second review. Grok writes every code task; a fresh Claude reviewer checks each; the Agent re-runs the evidence and merges.

## Fixes (from `claude/reviews/M6-review-step2.md`)

| # | Claim | Evidence |
|---|---|---|
| F1 | A favorites drag with a whitespace-only filter is treated the same in the sidebar and in Rust | a unit test with a filter of spaces; a scenario |
| F2 | The launcher never says "No favorites yet" while favorites exist (per the Human's ruling on what it lists) | a scenario with only lane favorites |
| F3 | The shield's label is real words before Rust's first state | a check of the bar's first label |
| F4 | `KeyWindows::browser` removed, or read where routing needs it | cargo test; Mac compile |
| F5 | Duplicate sidebar CSS removed; nothing drawn changes | the pane's screenshot scenarios unchanged |
| F6 | Linux: closing Settings while its folder chooser is up leaves no stranded chooser | a scenario, or a stated limit if the window manager can't deliver it |
| F7 | The view's `trusted` flag renamed to what it means (keeps site data) | cargo test; Mac compile |
| F8 | A refused navigation clears the blank-swap record | a test |
| D1 | (doc pass, the Agent) main.md 5817 and linux.md 70 describe today's views | the doc review |

## Features

| # | Claim | Evidence |
|---|---|---|
| N1 | The History tab has a **Clear** button at the sidebar's foot, where Open has "+ Section"; it clears history only, after a confirmation | unit test; scenario (confirm, cancel, cleared list and file) |
| N2 | The Favorites tab has **"+ Section"**: named, collapsible sections of favorites, made, renamed, deleted and dragged as Open's are; saved in `favorites.toml` (version 3, older versions read) | unit tests (format round trip, v1/v2 read); scenarios |
| N3 | Favoriting by drag and by right-click (the Human, 12:57): **dragging a pill or a lane onto the Favorites tab** adds the page or the whole lane, by what is dragged; **right-clicking a lane** offers Add Lane to Favorites (the sidebar's first context menu) | scenarios: a pill dropped on the tab adds the page, a lane adds the lane; the context menu by mouse and by keyboard/VoiceOver |
| N4 | On the Mac the bar's last button is a gear (`gear-a.svg`), named and tooltipped as before; Linux keeps ☰ | the bar's scenarios (Linux unchanged); Mac check |

## Open for the Human

- **N2 format: closed** (the Human, 12:57): `favorites.toml` v3 takes `navigator.toml` v5's section shape.
- **N3: closed** (above).
- **F2: closed** (the Human, 12:59): the launcher shows every favorite, the same list, order and sections as the Favorites tab; a lane favorite is one card showing its pages, opening the whole lane; the empty note only when there are none, naming both ways to add one; × removes either kind.
- **The gear: closed** (the Human, 12:59): the Mac's bar button is a gear (it opens only Settings); Linux keeps ☰ (it opens a menu). Same layout, the icon matching what the button does; amends the 24 Nov ruling "the bar the same on both systems". Task N4 below.

## Then

The second review: steps 1–3 again (full Linux suite, Mac compile, the changed Mac checks), a fresh project-wide code review, then the doc review.
