# W2 doc review: HOW.md, README.md and manual-check drafts (for the Human's approval)

Drafted 2026-12-04 from `w2/t5-unvisited` at 763cfc3.

## HOW.md
1. **The W2 row's status** becomes:
   > **Earned** (the Human, <date>). Linux: full suite at 763cfc3 4094 passed, 13 failed, every failure in three scenarios that pass alone twice (downloads-panel, reorder, address-suggest; flaky under load); unit tests 649 passed, Clippy clean with and without test-hooks. Mac: builds, tests and Clippy pass (12-04, Apple Silicon); hands-on Mac steps <done / pending>.

   The claim widens to name what W2 grew while in build:
   > the notice pane and bell (D229); settings v2 and its migration (D230); the address field's password, space and port-and-path rules (D215 as refined).
2. **Bugs** (rewritten, nothing only added):
   - flaky under load: `reorder`, `address-suggest`, `outside-drops` (drag controls, the iframe order), `downloads-panel` (full screen before the panel), `load-failures` (a bad certificate reported as cancelled), `drag-ends` (cancel), `terminal-ready-panel`;
   - `trust-switch-loads` failed in 2 of 3 W2 full runs on 12-01 and passed in every run after; cause unknown, recorded and watched;
   - macOS: a page dialog under the notice pane stays covered (it sits in the page's view; unchecked);
   - the `menu` icon bug is closed: each system's bar now carries only its own icon.
3. **Gates:** none open for W2.
4. **Process (proposed, already ruled):** the full suite runs before every milestone review, scheduled for when the Human is away.

## README.md
1. **The first bullet (the browser window)** gains:
   > The bell at the far right opens your notices, which stay until you deal with them, and merges repeats into one.
2. **Line 41** loses "Typing a search into the address field isn't built yet." The bullets gain:
   > **Search from the address field** with Brave Search. A list under the field suggests from your history, favorites and open lanes, and nothing you type leaves your machine until you press Return. A password typed or pasted with an address is never sent anywhere.
3. **The trust bullet** changes "which is how it starts every time" to:
   > It starts the way you left it, or always untrusted if you choose that in Settings.
4. **The lanes bullet** gains:
   > New lanes go at the top. Drop a favorite or a History item on the Open tab to add a lane without loading it. A link you open in the background waits, named by its text, until you select it.
5. **The "first seven stages" status line** becomes "eight stages", once W2 is earned.

## manual-check.md
Steps 6, 23, 24, 27, 28 and 84 describe the notice icon and panel. Rewrite them for the bell and the notice pane. Add steps for:
- a search from the field;
- the suggestion list and its completion;
- a password refused with a space;
- `nas:8080/admin` against `nas:8080`;
- a new lane going to the top;
- a History item dropped on Open;
- trust at launch: each setting, and a bad value giving the notice with Trust now;
- the notice pane: sort, Acknowledge All, a merged count, floating over the page with the Sidebar open, the find bar moving beside it, Escape;
- settings migration from a version-1 file.

The drafting is done once you approve this outline; the step text follows the document's table style.
