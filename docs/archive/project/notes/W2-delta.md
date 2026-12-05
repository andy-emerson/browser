# W2 review: where it stands (2026-12-01, for the Human)

W2's work is all on branch `w2/t5-unvisited`, at `b8204d9`, pushed. **Recommendation: not ready to merge.** Rulings R3–R6 in `claude/reviews/open-rulings-2026-12-01.md` change the address field, so they come first. The doc drafts follow once those rulings are in.

## Evidence (Linux; the Mac waits for the desktop Mac)
- **Full scenario suite at `b8204d9`:** 4043 passed, 2 failed. The two failures:
  - `plain-http`: the D78-vs-D215 conflict (R3).
  - `menu`: also fails on `main`, since 74fdf5a (R9).
- **Unit tests:** 635 passed, 0 failed. Clippy clean, with and without `--features test-hooks`.
- **Watch item:** `trust-switch-loads` failed in 2 of 3 full runs on W2 and in 0 of 7 pre-W2 full runs. It also passed 32 targeted runs on both trees, including runs beside its full-suite neighbours. The only W2 change on its path is a synchronous save when trust is switched (D227). The cause is unknown; recorded as a bug to watch.
- **Reviews:** a fresh reviewer for each task, a whole-branch review, then three review rounds of fixes.

## Planned and done
- D215: search with Brave from the address field.
- D216: the list under the field, best fit first, with inline completion. Nothing is sent out while typing; the checks are on content views only (see below).
- D217: new lanes at the top.
- D218: lanes added without visiting, loading only when selected.
- D227: trust at launch is a setting, defaulting to as it was at quit; first launch untrusted.

## Planned and not done
- **The Mac steps.** These wait for the Mac.

## Done but not planned
- Unloaded pages show their full address as their second line. This includes lanes restored at launch and `file:` pages (R7).
- A lane opened from a link is named by the link's text, for SVG links too.
- On Linux, the Settings window takes Escape and Ctrl+W. The keyboard stays with Settings if the browser window loses focus.
- The suggestion list is served as a second path of `downloads.html`.
- Typed credentials are refused, never searched (D20, found in review). `bob@nas` is refused too (R5).
- 105 outdated checks in older scenarios were updated to D215, D217 and D227 (test-only).

## Done differently from the plan
- **Text with a space that starts with a known scheme** is refused, not searched (R4). The list of known schemes is the writer's reading of D215.
- **Single-label names with a port** (`nas:8080`) are searched. That follows D215 and breaks D78 (R3).
- **"Nothing sent out while typing"** is checked on content views' navigations and loads. It is not checked at the request level, because the browser logs no requests.

## Process finding
W2's tasks ran only the scenarios they touched, so 105 outdated checks went unseen until the full suite ran. Proposed: run the full suite before every milestone's review.
