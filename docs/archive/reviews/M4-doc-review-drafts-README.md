# README.md changes for the M4 doc review (draft; depends on the M4 ruling and WHAT.md's approval)

Readable by the person using the browser. Pitches only what WHAT.md shows as built.

## Status line
"**Status: early development. Nothing is ready to use yet.** The first five stages are built and pass their checks on Linux. On macOS they build and have been checked by hand, with the differences listed below." (If the Human rules M4 earned on Linux only: say the fifth stage's last Mac checks are still to run.)

## "What it does today": add
- **Downloads.** Files go to your Downloads folder. The Downloads button beside the address field lists this run's downloads, newest first, with their progress. On macOS a download can be paused, resumed and cancelled; on Linux, cancelled. A download cut off part way is never shown as finished.
- **Ads and trackers blocked.** EasyList and EasyPrivacy are downloaded the first time you start the browser, and kept up to date when they expire, checked at launch and when the computer wakes. Blocking starts once they're ready.
- **One switch to trust the web.** The shield in the address field: filled, the web is untrusted and ads and trackers are blocked (how it starts every time); clear, trusted, and nothing is blocked. Flipping it reloads the pages on screen; the others reload when you next show them.
- **What you're about to click stays put.** While your pointer rests on a page, content loading above doesn't move what's under it. And if what's under a still pointer changes, your next click doesn't go to it until you move the mouse.
- **Pop-ups and dialogs as you'd expect.** A link that opens a new window opens a new row. Alerts, prompts and sign-in boxes appear over the page that asked (on macOS too, inside the page), and the rest of the browser stays usable.
- **Drag and drop.** Drop a file on an empty page to open it; a page that takes files gets them; dragging out of a page works.
- **New opens a launcher:** type an address, or click Terminal.
- **Copying from a page** works only when you click something (a page can't write to your clipboard on its own). Uploads use your system's file picker.

## Change
- "Built-in terminals… as many as you like" → reached from the launcher.
- Remove "On macOS the page you aren't using isn't dimmed yet" if WHAT.md/T13 show it dimmed (to check: T13 step on dimming).
- Keep "There is no menu bar yet…" (B40; M5).
- Known differences on macOS: the right-click Download items are new and not yet checked by hand (until the Mac run); waking from sleep not yet checked.

## "What it values"
Unchanged unless WHY.md's principles change in this review.
