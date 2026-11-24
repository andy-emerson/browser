# M4 code review, part 3: `d41f8af..807f4f0` (macOS dialogs, D152; the resumed-download fix)

A fresh reviewer, given only the code, WHAT.md and M4's claim, 2026-11-18. Nothing was compiled or run on a Mac; findings are reasoned from the code, Apple's documented behaviour and the crate sources. The Agent checked 1, 2, 3 and 6 against the code and the Mac run.

| # | Finding | Severity | Kind | Agent's check |
|---|---|---|---|---|
| 1 | Cancel during Resume: WebKit's resume block still reports Running for a cancelled id, and the new download runs to the end unfollowed, listed "Running" for the rest of the run. Fix: when the entry is gone, cancel the new download and report nothing. | Medium | Broken | Confirmed by reading (`macos.md` ~1154–1169). |
| 2 | The typed text is read after the dialog is removed from the window; if AppKit doesn't save an open edit back, a prompt answers its default and a sign-in an empty password. Reading first costs nothing. | Low (was medium) | Risk | Not seen: on the Mac, prompt "other" and the sign-in both worked. |
| 3 | Page dialogs (alert, confirm, prompt) are never closed when their page goes (process ended, navigation away); only sign-in boxes are. A dead alert stays over the new page and queues the next. Whether WebKitGTK closes them isn't recorded. | Medium | Broken | Confirmed by reading (`end_sign_ins` keeps all but sign-ins). |
| 4 | Events still reach the page under the panel: file drops (the panel takes no drag types, so the `WKWebView` does, and D97 may open the file there), force-click and look-up gestures, accessibility actions. The docs list only pointer moves. | Medium | Broken | Plausible; not checked on a Mac. |
| 5 | The in-view dialog is invisible to VoiceOver (no dialog role, no announcement); for an alert or confirm the message is never read; the page's own tree stays usable underneath; Tab never reaches OK or Cancel. | Medium | Accessibility | Plausible; follows from drawing our own box (D152). |
| 6 | Manual check step expects no key-up under a box; Esc's release reaches the page after the box closes. | Low | Doc mismatch | Matches the Mac run (keyup 1). |
| 7 | The password field and pressed buttons probably still use the accent colour. | Low | Colour | Unchecked; T13 saw possibly blue-tinted selection. |
| 8 | NTLM and Negotiate sign-ins get no box on macOS (Basic and Digest only), unlike WebKitGTK (as far as the reviewer knows). | Low | Differs from the engine | Unchecked. |
| 9 | `mod.md` says the page sees no focus or blur; it does when a dialog appears in, and leaves, the focused page. | Low | Doc mismatch | — |
| 10 | WHY.md D152 says a password lasts until quit; the code keeps it until the view goes (a trust flip asks again). WHAT.md has no node for the macOS dialogs. | Low | Doc mismatch | — |
| 11 | `macos.md` understates what wry's UI delegate answers (it also creates web views, `windowWillClose:`); the conclusion holds. | Low | Doc mismatch | — |
| 12 | `navigation_answering` duplicates `inner_for`. | Low | Redundant | — |
| 13 | `hitTest:` asks for a redraw on every call (cursor updates, drags too). | Low | Wasteful | — |

Nothing found: each completion handler answered once apart from 1 and 3; no new retain cycles or leaks; all on the main thread; no timers or test hooks added; the resumed-download fix holds. No automated tests for the dialogs (they run only by hand on a Mac).
