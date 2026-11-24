# HOW.md changes for the M4 doc review (draft; nothing recorded until the Human approves)

Depends on the Human's ruling on M4 (earned on Linux; macOS after the Mac run). Written as if ruled "earned on Linux, macOS pending the run"; adjust when ruled.

## Milestones table

- **M4 row, claim:** rewrite to what was built (the plan's claim no longer matches: trust is one switch, D154; pop-ups follow the engine, D126; New opens a launcher, D118): downloads to the Downloads folder with the Downloads button and list (D94, D101, D104, D128); the clipboard only during a click (D95); pop-ups as the link decides, dialogs as the engine draws them, on macOS inside the page's view (D126, D114, D152, D159); drops onto pages and out of them, uploads (D97, D99, D100); New opens the launcher (D118); one trust switch, untrusted at every launch (D154); ad and tracker blocking with self-updating EasyList and EasyPrivacy (D102, D103), checked at launch and waking (D108); pointer anchoring and the click guard (D127, D135, D140).
- **M4 row, evidence:** the milestone check in `claude/plans/M4.md`: T14 (Linux suite, `cargo test`, the source checks, a fresh review in four parts, Clippy reviewed), the macOS build and unit tests, and the manual check on the Mac.
- **M4 row, status:** "**Earned on Linux** (ruled by the Human, <date>; at `25a5faf`: suite 1,390/1,390, `cargo test` 261). macOS: built at `52746a6` with no warnings, `cargo test` 252; manual check run 2026-11-17 (T13) with the gaps below; the 2026-11-18 fixes and steps 111–112 still to run." (or "Earned" if the Human rules both.)
- **M5 row:** first task becomes: the M4 code review's approved proposals (parts 1–2, 40 ruled; part 4, 12 to rule), CA-P4 as D158 (pointer anchoring over clickable things, the engine's scroll anchoring elsewhere), the four Clippy fixes, and the mutation-testing gaps (about 20 tests, 4 tooling fixes; `claude/reviews/M4-mutation-testing.md`). Drop "(CA-P4 still to rule)". The rest of the row stands.

## Gates

- **G28:** unchanged; still to decide "when done" and the cookie store (reopens D46). Add: the sign-in password's lifetime (D152 says until quit; the code keeps it for the view) if the Human doesn't settle it in this review.
- **No system bus on Linux:** recorded as D161 if the Human accepts the behaviour; otherwise a gate before M5.

## Bugs and known risks

Remove (fixed and checked):
- **B49** (macOS dialogs): fixed by D152 (T16), run on the Mac in T13.

Add:
| # | Bug or risk | Found by |
|---|---|---|
| B52 | macOS: "Inspect Element" is in the plain build's right-click menu (developer extras on?). | T13 (2026-11-17) |
| B53 | macOS: a folder dropped on the launcher gives a blank page, and the address field stays empty. | T13 |
| B54 | macOS: after a row closes (including a page closing itself), no row is selected until one is clicked. | T13 |
| B55 | A launcher's pill says "Empty". | T13 |
| B56 | macOS: the bar's address field shows a blue focus ring; the dialog's password field and pressed buttons probably use the accent colour (no colour, a standing rule). | T13; code review part 3 |
| B57 | macOS, known limit: the Esc that closes a dialog sends its key-up to the page after the dialog has gone. | T13; review part 3 |
| B58 | macOS, known gap: pointer moves still reach the page under a dialog (WebKit's own tracking area). | T16 |
| B59 | macOS: VoiceOver can't see the in-view dialogs (no dialog role, the message isn't read), and Tab doesn't reach OK or Cancel. A design question (D152 gave up the system dialog's accessibility). | Code review part 3 |
| B60 | macOS, unchecked: NTLM and Negotiate sign-ins get no box (Basic and Digest only), unlike WebKitGTK. | Code review part 3 |
| B61 | Linux, by reading: WebKit's own Download Linked File calls WebKit's download directly, so it probably skips the request policy (D20). | macOS fixes (2026-11-18) |
| B62 | macOS, low: a page's own `window.open` racing the menu's Download item could have its request taken as the download (judged by D20 first). | Review of D160's code |
| B63 | macOS: a click within about a second of a link download may be ignored; cause unknown. | T13 (step 75) |
| B64 | macOS: a resumed download might be listed "Failed" if WebKit counts its bytes from a different start (not seen). | Review of `807f4f0` |
| B65 | macOS: step 79's `..` is saved as `named` (WebKit's suggested name), not `download` as on Linux; still a plain name inside Downloads (D123). The checklist's expectation is Linux's. | T13 |
| B66 | macOS, harmless: wry declares a failed download's resume data as non-optional and we may pass none; wry never reads it. | Review of `807f4f0` |

Amend:
- **B36** (a `file:` page's pill says "Empty"): T13 saw "Local file" for files; keep only if still seen on Linux, else remove.
- **B45** (flakes under load): add trust-switch's "the page on screen loads its address as the navigator holds it, trusted", seen failing under CPU load in the mutation run.
- **B40** (no menu bar on macOS): M5 (muda) fixes it; say so.

## Open work

Replace the stale "Wrapping up before the engine question" and `harness-events` items if they're done (to check with the Human), and add:
- The M5 first task's inputs (above).
- The manual check's macOS steps still to run (the 2026-11-18 fixes, 111–112), until done.
- D127's reopen trigger (engines now have scroll anchoring) is answered by D158; 116a observes what each engine does.

## Latest check results

Rewrite the table to M4's: Linux (Xvfb, WebKitGTK 2.52.6) at `52746a6`/`25a5faf`: `cargo build` plain and test-hooks no warnings; `cargo test` 261 passed (by name: no_timers 4, complete_items 2, no_bridge 2, tangle 22, test_hooks 2 plain and 2 hooks); full suite 1,390 passed, 0 failed; Clippy 4 distinct warnings, all ruled (fixes in M5). macOS 26.3.1, arm64 Mac mini: `52746a6` builds plain and test-hooks with no warnings, `cargo test` 252 passed; manual check 2026-11-17 (T13) results as recorded, the new steps not yet run. Mutation testing at `d41f8af`: library 761 caught / 107 missed, integration 119 / 33 (summary in `claude/reviews/M4-mutation-testing.md`). Remove the M1–Simplify rows (snapshot, not changelog), keeping only what's still the latest for anything M4 didn't re-run.
