# Manual check: M3 Rows, split view and page isolation

Run this on each platform before M3 can be called earned. The automated checks in `tests/integration/run.py` cover the Linux steps. This check is for what a person has to see or do, and for macOS, where the automated checks don't run. M3 changes several M2 behaviours: launch, New, close, and the stores. Where `manual-check-M2.md` disagrees with this file, this file wins.

## Setup

Set up as for M1 (`docs/manual-check-M1.md`). Before starting, remove `navigator.toml` and any old `site-data` folder from the browser's data folder. That folder is Application Support/untitled-browser on macOS and `~/.local/share/untitled-browser` on Linux.

## Steps

| # | Do | Expect |
|---|---|---|
| 1 | Start the browser. | The empty view: nothing below the bar, the address field ready, with the hint "Type an address, or click New in the menu". No shell is running: `pgrep -l -P <browser pid>` shows none. |
| 2 | Open the menu and click New. | A terminal opens in a new row at the end of the list, selected, with your usual shell. |
| 3 | Type `example.com` in the address field while the terminal is shown. | The terminal's shell ends, and the page opens in its place, in the same row (D42). |
| 4 | Click New, then type `example.org` in the new terminal's row. Now drag the `example.org` pill onto the right half of the `example.com` row. | The two pages pair in one row, `example.org` on the right. The other row disappears. Both pages show side by side, 50/50. |
| 5 | Click the left page, then the right page. | The page clicked last is focused: the address bar shows its address, and the other page is dimmed. |
| 6 | Click into a text field on the left page and type. Then press Tab six times and type again. | All the text goes to the left page. Tab never moves the keyboard to the right page, the bar or the pane. |
| 7 | With the right page focused, press Back, Forward and Reload in the bar. | Each acts on the right page only. Reload doesn't crash the browser (B16). |
| 8 | Open a slow page in one half and press Stop while it's loading. | The load stops. The address field never shows the stopped address, even briefly (B17). |
| 9 | Drag the divider between the two pages left and right, including well over each page. | Both pages resize with the pointer, and neither gets narrower than its minimum. Dragging with the right mouse button does nothing. |
| 10 | Select another row, then select this one again. | The divider is back at 50/50. |
| 11 | Hover a pill. | Its close button appears. A running page shows a dot. |
| 12 | Drag a row by its grip above another row. | The rows swap order. |
| 13 | Click a pair's unpair button. | It becomes two rows, left page first. |
| 14 | Sign in to a site in one page. Open the same site in another page. | The second page isn't signed in: each page has its own store (D46). |
| 15 | Quit and restart. | The rows, sides and order are as you left them. Nothing is selected and nothing runs (D54). No page is signed in any more. The data folder holds only `navigator.toml` and `content-rules`. |
| 16 | Close pages until nothing is left. | The empty view, as in step 1. |
| 17 | Drag text or a file from another app onto the bar, the pane and a terminal. | Nothing reaches them: no navigation, no text, no message. The source app doesn't report a move. |
| 18 | Leave a page with a changing title or a running timer in a row that isn't selected, for a minute. | It keeps running out of sight (D30). |

## macOS only

These were written from reading the code. None of it has been built on a Mac.

- **Build.** `cargo build` and `cargo test` compile and pass. The tests read `/proc`, so some may fail on a Mac; note which.
- **Clicks.** A click in each view of a pair is reported for the right view (step 5). The click monitor is new macOS code, and so is its coordinate check.
- **Focus lock.** It isn't done on macOS (`set_focusable` does nothing), so Tab or a page's own `window.focus()` may move the keys to the other view. Note what happens in step 6.
- **Dimming.** It isn't done on macOS (`dim` does nothing), so expect no dimming in step 5.
- **Divider.** It isn't done on macOS (a no-op), so expect step 9 to do nothing.
- **Drag guard.** It isn't done on macOS (`guard_drags` does nothing), so B15 is still open there. Note what reaches the bar, the pane and a terminal in step 17. Also check that drags inside the pane work (step 12), given wry's handler.
- **Per-page stores.** Check step 14 and the sign-in part of step 15. They depend on wry giving each incognito view its own non-persistent store.
- **Stop.** B18: after a page has committed, Stop may leave the bar showing Stop until the next load. Note it in step 8.
- **The Servette site.** Load the Human's Servette site, a static server with a strict policy (URL to come). Check that it loads and works, in a single row and in a pair.

## Notes

- M1 and M2 macOS checks are also outstanding: `manual-check-M1.md`, and the macOS section of `manual-check-M2.md`.
