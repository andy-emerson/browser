# M5: the Agent's record of the Mac sessions

## Mac session 2026-11-21 evening (debug app, build at session start)
- 180/181 sleep: PASS (wake trigger, both due, helper 8s, installed).
- 49: PASS. 50: not run (needs a real sign-in). 51: PASS for store and data folder (block-lists, content-rules, navigator.toml); ~/Library check not run (sandbox can't see it).
- 52: PASS (site-data gone, navigator.toml unchanged md5).
- 53: deferred (drags from Finder, with the drops section).
- 54, 55, 56: PASS (server log: no from=probe from the file: page; all three from the local page).
- 57: httpbin refuses redirects to internal names ("Forbidden redirect target"); local fallback PASS.
- 58: PASS.
- 59, 60, 61: PASS (own full-screen window, no notice; f typed, stays).
- 62: Esc ends it, pane/pair as before: PASS. The ⌘` part not run (the full-screen window is its own Space; ⌘` did nothing).
- 64: PASS ("refused: TypeError").
- 65, 66: not run (video site; green-button Space switching).
- 67: PASS (local and public PDF).
- 68: PASS alone (page-closed, neighbour selected) and paired (example.com left unpaired).
- 69: link and window.open open a row right after: PASS. **FAIL: "window.open in 10 seconds" opened a new row after 10 s** (expected refused, D96).
- Observation F2: twice, the first click on a page just after selecting its row did nothing (view-clicked logged, button not activated); the next click, same place, worked. Pointer had moved from the pane to the button and rested 0.6–0.8 s.
- 70: PASS (each opens an "Empty / Empty" row right after; field shows about:blank for both).
- F2 reproduced 4 times; every failing click was within ~4 px of an earlier click in that page, made before the page was hidden; the retry 1 px away worked. Hypothesis (unchecked): the guard's "same screen place teaches nothing" (A8) still holds the place from before the pointer left, so coming back to the same pixel learns nothing and the click is held. Probably both systems.
- 71: PASS. 72: both "no access: TypeError", no prompt (navigator.mediaDevices absent on the Mac).
- 73, 74 (46x113, resized 54x140): PASS. 75–77: done earlier (T23 pastes). 78: zsh PASS (shown within 2 s, 100000); bash 3.2 (no bracketed paste) took about 2 minutes to echo, then 100000; browser responsive throughout.
- 79, 80, 81, 82, 83, 84: PASS. 85, 86: not run.
- 87: PASS (Ticks 9→64 while hidden; terminal at 60).
- 88: pill New/Launcher, cursor in the bar's field: PASS. 89: PASS (via 68).
- 90: list opens/closes, button always there: PASS (not re-checked "No downloads yet" this run). The list scrolls once it overflows.
- 91: PASS (two GETs, Finished, reload not Stop, 100000 bytes, rw-------); quick double click: two rows, two files, both Finished.
- 94: PASS (Cancel right after Resume stays Cancelled, file stops at 9.6 MB; three Pause/Resume pairs each went on; one file, 20000000, Finished; three download-resumed lines, wry-name null).
- 97: PASS (Failed). 98: PASS ("named (1)", "_ (1).._escape.txt", é…(1).txt, all in Downloads).
- 99: PASS. 100: PASS (both Download Linked File, Download Image pixel (1).svg, plain-HTTP refused with the notice, Open Link in New Window opens Probe, hooked added true). 106: PASS (Copy Link, ⌘A/⌘V in the field, download then click opens Arrived as a row).
- F2 refined: also after the pointer comes back into the page from the bar's downloads list; moving within the page first always fixed it. Possibly a computer-use teleport effect (one move event on entry); needs a harness check before calling it a bug.
- 103, 104, 105: PASS (cookie shared, link kept, result reached the opener, row closed and opener selected; paired opener refused full screen "refused: TypeError").
- Tool limit: with a page dialog showing, full-screen clicks were refused by the computer-use tool ("could not verify which document"); background app_* tools work. 112 (resize with a prompt) not run for that reason.
- 109: PASS. 111: PASS. 113 (done with a confirm, not a prompt): clicks/scroll/typing on the dimmed page did nothing; the confirm survived a row change and took Esc: PASS. 114: PASS (headed 127.0.0.1).
- **115: FAIL (F4).** While a dialog waits in a hidden row, the shown row's page is drawn dimmed grey (no box), on every other row I selected; it stays usable (Tab, click on a link worked). The grey goes once the hidden dialog is answered. Back on the dialogs row the alert is there and takes Return.
- F3 (once): right after a click in a page, an immediate click on the address field didn't focus it; a second click did.
- F4 more: with a pair, a dialog in one half dims BOTH halves (the other page grey too, still usable). The dim goes when the dialog is answered or its page is closed.
- 129 (pair part): alert in one half stays when the other half is focused and reloaded: PASS (apart from F4's grey).
- 117: Alert 1→2→3 on OK: PASS. While the loop page loads the bar's button is Stop, so Reload can't be clicked; Stop leaves the alert (as 128 expects). Closing the row ended it, no crash. CPU not watched.
- 119: PASS (no box after reload or in a new row; trusted asked once; then no box either way).
- 120: PASS (box on 127.0.0.1:8000 and localhost:8001; port 8001 never got a sign-in).
- 121: PASS (me:wrong once, box back with "me" filled; right signs in; after the change one request with right, then changed). **F5:** the first request to /auth-strict carried `me:pw`, the password kept for realm "Test pages" on the same host, before any box: a kept password is sent to another realm on the same server (WebKit's own preemptive send, probably). To check on Linux and against T18's "for that server and realm".
- 101: PASS. 122: PASS (box each time, Cancel shows "Not signed in", trusted too; no keychain item for localhost, grep finds nothing). 123: PASS (one 401, image with no box, reload no box).
- 51 (Library part): no site data. ~/Library/WebKit holds ContentRuleLists from older builds (Nov 14–19: block-lists-1/2/3, untitled-request-policy; ~130 MB), none written today: leftovers the current sweep can't see (it sweeps its own store). F6, minor; the user may want them deleted.
- Mac shell: the browser's own terminal works as a shell on the Mac for these checks.
- 124: PASS (while the box showed keydown/keyup/mousemove didn't move; after Esc keyup 0; held Esc on a confirm added no keydown). 125: not run (⌘Tab needs a system-keys grant).
- 126: partly via 120 (typing an address while a sign-in box shows navigates and the box goes); Stop/Back variants not run.
- 127: alert + Reload: the alert goes and the page reloads at once: PASS. Other variants not run.
- 128: PASS (Stop leaves the alert over the page; button back to Reload; OK answers it).
- 167: greys by eye in dark mode (field frame, pane, list, panel, launcher): PASS; light mode not looked at.
- 170: no trust.toml: PASS. 174: PASS (filled after restart). 175: PASS (download finished across the flip).
- 177, 178: PASS (trusted: all loaded on 127.0.0.1; file: probe still refused). 179: by log, lists installed before the first update at launch.
- Own lists (second instance started from a browser terminal with command E's variables; data folder Browser/ub-check-data-own, log Browser/own.jsonl):
  - 182: PASS (both lists fetched, set 1, blocking 9, hiding 5).
  - 183, 184, 185, 186: PASS.
  - 187: PASS on requests (no request for ub-page-blocked or ub-docpop; ub-popup loads). Seen: for a blocked page the old page stays on screen with the old address in the field, and its pill is renamed "localhost": no error page. O7.
- 189: PASS.
- **190 / Q33 measurement: F8.** Flood page opened trusted, shield flipped after 3 s. After the flip (entry-stopped at t0): 12 more requests within 60 ms, then ONE REQUEST A SECOND, without end: still going at t0+47 s, and still going after the flood row was closed (closed at t0+31.6 s, requests at t0+47 s). The old trusted page keeps running, throttled to 1 Hz, after its view is gone. Command F at t0+~25 s gave 19.
- F8 continued: the 1-per-second requests stopped only when that browser quit.
- 191: PASS (printed "the kept block lists couldn't be loaded: the record names no rule list", lists fetched again, set 2, page blocked as 183).
- 192: PASS (each data folder kept its own lists: ads.html blocked at once with the usual folder, lists.html at once with the own folder).
- 188: not run.
- 193: PASS unscrolled (button still, scrollbar moved by the block, click "the grow button"); scrolled variant not done (one wheel tick scrolls too far to keep the button in view).
- 194: PASS (swap; still click nothing; still right-click no menu, though it selected the word "the" under the pointer, O9; after a pixel move "THE AD").
- 195: PASS while scrolled: pointer on a Line for 10 s with blocks added every 3 s, then on the bar for 10 s: the lines stayed still. The at-the-top part inconclusive (identical pink blocks).
- 196: item 1 (link) stays still: PASS, but only when the pointer reached it by a move inside the page; arriving straight from the bar it moved down. **Item 2 (button inside a web component): FAIL (F9), twice: it moved down by the block's height, the pointer resting on it.** Item 3 (plain text in main): moves down: PASS. Items 4, 5 not checked.
- F2 explained (likely): the first pointer event after the pointer enters a page from outside it (bar, pane, downloads list) isn't learned: a single teleported move from outside leaves the guard and the anchoring with nothing under the pointer, so the click is held and nothing is anchored. A hand entering makes many events, so this may be an automation-only effect; the harness can check it (one synthetic move from outside onto a button, then click).
- 197: pop-up part PASS (button exactly still, click lands); the opener part not redone (193 covers a normal page).
- 198: PASS (listed.html opens as a row, BLOCKED/BLOCKED/loaded; after closing the opener's row and reloading; after two flips and reload). 199: PASS (trusted opener's pop-up: all loaded).
- Seen: the usual data folder's navigator now holds many "Terminal" rows from earlier runs (each shows a fresh shell); expected by design, just clutter.
- 164: via the menu's Quit (⌘Q needs a system-keys grant): PASS (hop row saved as ?left=2, navigator-saved, no quit event, no crash report). The shell-process part not checked.
- Drops: 139 PASS (pixel.svg from Finder opens in the launcher's row). 145 file part PASS ("files: pixel.svg"). 146 file part PASS (nothing; logged Refuse(Dropped)). 147 PASS (page-drop-marked then navigation Refuse(Dropped), same address). 144 data link onto the field PASS (error page "This link was refused", logged drag-on-drop-target and Refuse(FromPage)); web, file, blob links not done (my drags of them didn't start).
- O10: after dragging from Finder, the first click on the address field (window inactive) only activates the window; the field doesn't take the keyboard until a second click.
- 153, 154, 155: PASS (refused at load; click-2; key-3; refused late, paste still key-3). Note against F1: a late clipboard write is refused on the Mac, but a late window.open is not.
- Not run this session: 50, 53, 62 (⌘` part), 65, 66, 85, 86, 112, 116, 125, 126 (Stop/Back), 127 (other variants), 131–138, 140–143, 144 (web/file/blob), 148–152, 156, 157, 159, 161–163, 165, 166, 168, 169, 171–173, 176, 188, 196 (items 4, 5), 200–202; the Mac dialog-cap measurement.

## Mac session 2026-11-22 morning (debug build of m5-macfix, ce98fc6 + 2e91a4a)
- Launch hang before: the rebuilt app waited on macOS's Desktop-folder prompt (sample: open() of debug.log); a Downloads-folder prompt likewise at the first download. Both allowed by the Human.
- 69 / F1: FIXED. "window.open in 10 seconds" -> "refused"; the window.open button still opens Arrived as a row.
- 115 / F4: FIXED. Alert in a hidden row: the shown row (Anchoring) not grey (arrange dimmed null), clicks work; back on Dialogs the alert is there, takes Return.
- 116 / F4: FIXED. Paired Dialogs+Copy: prompt grey only on its half; the other half took a click and typing; prompt answered "answered".
- 129 (pair part): PASS. Alert in Dialogs half stays while the Copy half is focused and reloaded (page-load logged). The first Reload click right after a click into the page was not taken (no page-load); the second was (F2-like, automation).
- 112: PASS for the box (centred, everything in view, wider/taller, narrower/shorter, unpaired). O11: the page under the dialog isn't redrawn at the new size until the dialog is answered (dark area beside the stale page); likely WebKit (the page's process waits on the dialog), not checked against Safari.
- 190 / F8: STILL FAILS. view-freed logged 0 times in the session (7 views built, rows closed). Tracker requests ~193/s until the flood row closed (t+10.6 s after the flip), then 3/s without end. The probe says no WKWebView is freed: something keeps them.
- 196 / F9: STILL FAILS. Item 2 (button in an open shadow root) moved down by the block, pointer reached by moves inside the page. Linux's integration test of the same passes.
- 95: PASS. Pause, Resume twice quickly: one download-resumed, Resume greyed, one entry, big (13).bin 20000000 bytes, Finished; no second file.

## 2026-11-22 12:40, debug build of m5-macfix 0076a86 (F8 fix 532ca43, F9 fix 0076a86); data and log now in ~/ub-check (no Desktop prompt)
- F8: STILL FAILS. Flood page, trust flip twice, row closed: 4 view-built, 0 view-freed; 3 req/s after close. heap: 4 WryWebView + 2 KVO-subclassed WryWebView alive (2 chrome + 4 content = none freed); 6 WryNavigationDelegate, 4 UntitledFrontDelegate, 4 UntitledFreedWatch alive. leaks: 4 unreachable cycles of _NSLocalEventObserver + block (the click monitors, which hold the view weakly; not the views). leaks --traceTree (conservative, so pointers may be weak): one view referenced from TaoWindow._lastLeftHit; another from WebKit::NavigationState via WTF::RunLoop. Files on the Mac: ~/ub-check/leaks.txt, trace.txt.
- F9: STILL FAILS with 0076a86: item 2 moved down by the block (pointer reached via the page, over the padding, onto the button); item 1 above stayed.
- 127: PASS (alert+Reload, alert+typed address, Back/alert/Forward/Back, confirm+Reload, prompt+Reload, logger sign-in+Reload: each dialog went and the page changed at once).
- 126: PASS (sign-in box: typed address opens Arrived; Stop keeps dialogs.html; Back goes back; no "Not signed in", no crash). Index-first variant not done (Back went to the page before).
- 135: PASS for prompt + close row (neighbour selected, no crash) and prompt + shield flips; the drop part not done.
- 136: no sign-in box anywhere. self-signed and expired badssl: nothing shown at all, the old page stays and the field goes back to it (same class as O7: a refused load leaves the old page, no message). client.badssl.com: the server's "400 No required SSL certificate was sent", no box.
- 138: PASS: window close with an alert quits at once (process gone, no crash report); kill -TERM with a confirm up: gone within 0.5 s, navigator-saved + quit logged. Exit status not seen (launched by open).
- 157: PASS (system picker; pixel.svg (113 bytes), file.bin (100000 bytes); cancel changed nothing).
- 162: PASS (prompt field ⌘A ⌘C ⌘V ⌘X ⌘Z; sign-in password ⌘C copied nothing: name field pasted the older clipboard).
- 172 (part): PASS: the error page stays over the page through two shield flips (row change not done).
- 173: PASS (from the page straight to the shield, click: flips at once, both ways).

## 2026-11-22 13:10, debug build of m5-macfix ce70dd1 (the right tarball at last)
- The 12:40 run was of a STALE tarball: device_commit_files sent the previous file (same size, no new code) when committed right after git archive. Requests 12 and 18 built old code; request 19 (re-sent, checked by grep) built ce70dd1. The debug binary then failed its signature (SIGKILL, Code Signature Invalid); fixed by copy+mv and `codesign -f -s -`.
- F8: FIXED. Trust flips: each replaced view logs view-dropped (retain_count 6, wry delegates null, front 2, navigator_holders 1) and view-freed 35-60 ms later. Closing the flood row: view-freed at once; the server's tracker requests stop at that second (none after).
- F9: FIXED. Trace: take on the padding (div#i2), then mousemove onto the button: chooses the button in the shadow root; on the insertion, adjust moved 162, scrolled 162 (sy 480 -> 642); item 2 stays at the same screen place, item 1 scrolls off.

## 2026-11-22 14:37, debug build of m5-macfix 102ecb1 (the ties; checked in the tarball before building; re-signed)
- 135: PASS both ways (prompt then close its row: view-dropped then view-freed, no crash; prompt then shield flip: box gone, no crash).
- Download across a drop: PASS. Slow download started, its row closed 2 s in (view-dropped with front 3, view-freed at once); the download went on and ended Finished, big (15).bin 20000000 bytes; no crash report. (The Downloads-folder prompt came again after re-signing; the Human allowed it.)
- 196: PASS (item 2 held; the inserted block above, item 2 at the same place).
- 190: PASS (two flips: each replaced view dropped and freed; closing the flood row frees its view and the server's requests stop in that second).

## 2026-11-22 15:0x, m5/merge 50852f8 on the Mac (request 25): plain and test-hooks builds with no warnings; cargo test all pass (lib 334 passed, 3 ignored; every other suite ok).

## 2026-11-22 16:55-17:05, debug build of 50852f8 (computer use, the Human away)
- 140: PASS (arrived.html, pixel.svg, test.pdf dragged together onto a launcher: arrived.html in the launcher's row, the two others each in a new row after it, in that order).
- 141: PASS (example.com text from TextEdit onto a launcher opens it in the launcher's row; hello world: the launcher stays, notice "Not an address. Type a web address, such as example.com").
- O12 (new, to check): one click on New right after the click that brought the window forward opened two launchers 50 ms apart (entry-opened e131 and e133 at 935.213 and 935.262). Not seen with a single click on an already active window (e125).
- 144: PASS for the web link (opens example.com in the row), the data link and the blob link ("This link was refused", the field holding the link's address; navigation Refuse(FromPage); drag-on-drop-target logged; no drop-via-wry). The file link's drag doesn't start (as on 2026-11-21): nothing dropped.
- 131: not run: the computer-use tool refuses pointer moves over the browser while a page dialog is up, so a drag can't be carried onto the shield. For the Human.

## 2026-11-22 evening: M5 part 2 T0, the favicon probe (requests 26, 27)
- Swift probe, local server on 127.0.0.1:8123, rule `{"url-filter":"icon-blocked"} block`.
- B2 (`WKWebView.startDownload(using:)`): both icons downloaded in both stores (non-persistent and a `forIdentifier` store); requests carried the view's cookie (`probe=untrusted`, `probe=trusted`); files written to the destination given.
- Control: the page's own `<img>` of the blocked icon never requested (naturalWidth 0); the allowed one fetched.
- B3 (hidden view, same non-persistent store and rule list, `loadHTMLString("<img src=…>", baseURL: page)`): blocked icon never requested; allowed one requested with the page's cookie; `takeSnapshot` returned a 16×16 image.
- WebKit didn't request the page's `<link rel=icon>` by itself.

## 2026-11-22 evening: the renamed build (requests 28–30)
- `m5/t27` at a33badb (T26 + T27 + review fixes + macOS Clippy fixes): plain and test-hooks builds, `cargo test` (all ok), `cargo clippy --all-targets` (no warnings) on macOS 26.3.1, rustc 1.96.0. (14260c0 had 5 macOS-only Clippy warnings; fixed in a33badb.)
- Mako.app (`org.makobrowser.mako`) and Mako Debug.app (`org.makobrowser.mako.debug`) made, ad-hoc signed, `codesign -v` ok. App menu: "About Mako", "Quit Mako", "Quit and Keep Windows"; menu bar title is the bundle's name.
- Smoke: Mako Debug with a fresh data folder, `MAKO_START_URL=https://example.com/`: block lists compiled and installed (135,422 rules), page loaded, title "Example Domain", clean exit.
- Background computer-use input (app_click/app_type) doesn't reach the window's web views; full-screen tools are needed for manual steps.

## 2026-11-22 evening: F6 (request 31–32)
- `~/Library/WebKit` held the old default stores: `untitled-browser` 85 MB, `local.untitled-browser.checklist` 43 MB, `local.untitled-browser.debug` 40 KB, plus the favicon probe's `probe`, `probe2`. Deleted on the Human's yes; `~/Library/WebKit` is 23 MB, none of it ours.

## 2026-11-22 evening: O7 on the Mac (requests 33–35), `m5/o7-f6` at a87e649
- Builds, `cargo test`, Clippy: clean.
- MAKO_START_URL checks with a fresh data folder: `https://no-such-host.invalid/` → error page "This site can't be reached / The site's server couldn't be found"; `http://127.0.0.1:59999/` → NSURLErrorDomain -1004, error page "Couldn't connect to the server".
- F10: `https://self-signed.badssl.com/` and `https://expired.badssl.com/` → "This page couldn't be loaded / A TLS error caused the secure connection to fail." (-1200), not "This connection isn't private".
- O13: `http://127.0.0.1:9/` → WebKit loads about:blank, no failure callback, nothing shown.

## 2026-11-22 night: the Human's in-person steps (merge build fdd276a+)
- 65 (video full screen): pass. F11: on entering full screen, the bar's area stays reserved (empty) until full screen is reached, then goes: two visible stages.
- 131 (file drop under an alert): pass; log `drag-on-dialog-shield`.
- 134 (Force Touch): unchecked, no Force Touch trackpad.
- 137 (NTLM): unchecked, no server.
- 201 (VoiceOver): not yet run.
- O12: not reproduced: each click on New opened one launcher (e143, e145, e147, about 1 s apart).
- 201 (VoiceOver, via System Settings): VoiceOver reads the bar as "You are currently on a group…"; the Back button isn't announced as a button by its name, and interacting (Ctrl-Opt-Shift-Down) did nothing. F12.
- The Human approved the sidebar icon for the rows-pane button (D180).

## 2026-11-22 night: Claude's steps on the merge build (computer use and scripts)
- 203 (old data folder): PASS. `untitled-browser` (2 rows) → `org.makobrowser.mako`, moved once (`data-folder-moved`), rows shown, no notice.
- 176: block lists compiled and installed in 9 s on the Mac mini (109,333 blocking, 24,338 hiding).
- 165: PASS (quit by AppleScript during the compile helper's run: no helper left; block-lists held no downloaded list).
- 200: PASS for TERM, INT, HUP after a page loaded (exit 0, saved, `quit` logged, title in the file); a TERM at once, before the handler is installed, exits 143 (the default action).
- 159: PASS by keys in Wikipedia's search field (⌘A, ⌘C, ⌘X, ⌘Z, ⇧⌘Z, ⌘V); the Edit menu lists Undo, Redo, Cut, Copy, Paste, Select All and macOS's own four; Select All from the menu works (the tool refuses clipboard items from the menu).
- 161: PASS. ⌘C copies a terminal selection; ⌘V waits at the prompt; a zero-width-space paste shows `echo hi` with no notice; ⌘A and ⌘Z do nothing visible.
- O16: after choosing Terminal in a launcher, nothing had the keyboard (the tool reported no focused element) until the terminal was clicked.
- Not doable by the tool: drags from other apps (TextEdit text drags didn't start with synthetic input): 53, 132, 142, 143, 148, 149, 152, 156. Left for the Human or later: 50 (real sign-in), 66, 85, 86, 125, 133, 150, 151, 163, 166, 168, 169 and 171 (both change with part 2's bar and rows), 188, 202.

## 2026-11-22 night: the Human's drag steps
- 156: PASS.
- 149, 148, 53 (text), 152: not run: TextEdit text drags didn't start for the Human.
- 143: web and data links PASS; blob as expected; O17: "a file link" dragged onto the launcher did nothing (expected the refusal page).
- 142: folder alone PASS (Refuse(Folder), launcher stays, notice). F15: folder + pixel.svg: the notice "This can't be opened here" is set and then cleared at once as pixel.svg loads (seq 38→39), so the folder's refusal isn't shown. Apps (Preview, Safari, Clock): Refuse(Folder) and the notice icon set; the Human saw "nothing happen" (the notice icon is easy to miss). No Back after a refused drop: the launcher never left (expected).
- 53: a link and pixel.svg dropped on the pane or a terminal: nothing happens.
- F14: clicking the right page's pill of a pair shows the left page's address in the bar.
- 132: not yet (dialogs.html mistyped as dialog.html: 404).
- 149 (with press-and-hold): PASS. 148: PASS ("Got: no files text: example.com"). 53: text onto a terminal: nothing happens. 152: PASS.
- 132: the alert shows well under a second, before a drag can be started; the page keeps loading (by design). First half not checkable by hand that way.
- 166: ⌘Q (AppleScript quit): one exit save after the page's own saves, no `quit` line: PASS. kill -TERM: saved, but `quit` logged twice, 1.2 s apart (O18). Window close: not run (osascript lacks assistive access).
- 85: PASS (exit in the only terminal: the empty view, no new terminal; New → Terminal works).
- 163 (launcher and pane, ⌘C/⌘V): no beep loop, no crash: PASS (full-screen part not run).
- 151 (part): right-click on the field shows WebKit's text menu, with macOS's Look Up, Translate, "Search with DuckDuckGo", Writing Tools, Services and Share (O19: system items in our field's menu; Safari's field shows a similar set).
- Note: the rows-drops-suite run on Linux was cut short by the Agent deleting /tmp/mako-it-* (22:26) and restarted.
- The Human, 23:02, preview build (rows + bar): the bar's new order and rows of three work. The join marker (one dashed box) doesn't show where in the row the page will land: an insertion line added to T1.
- F16: no divider on macOS: the code says "Not done on macOS" (a stub since M3); rows stay in equal shares. Being built (m5/macdivider).
- F16 fixed: m5/macdivider 5cbbdd6 builds clean (cargo test, Clippy) on the Mac; the Human: the ↔ cursor shows and dragging resizes ("it works").
- The Human, 00:04, preview of T1: reordering within a row fails moving right and into a pair's third place; the insertion line looks poor (wants a live preview); the two-tone outline only a little more visible; pills 2 and 3 have a ragged left border. Everything else confirmed.

## 2026-11-23 ~00:30: T1 round 2 preview on the Mac (request 48; m5/merge + m5/active c9449c8)
- Builds, cargo test, Clippy: clean (OutlineView, underPageBackgroundColor compiled first time).
- Adaptive outline: example.com in dark mode → grey 0.8 (light); Wikipedia (light) → 0.35 (dark), from the log's `outline` events.
- Live preview while dragging: joining a pair shows the row rearranged with the lifted pill; drop makes it real. Moving a page right within its row: works. Dropping into a pair's third place: works. Pill borders even in a row of three.

## 2026-11-23 ~00:40: m5/bugs e852842 on the Mac (request 49)
- Builds, cargo test, Clippy: clean.
- F10 fixed: self-signed, expired and wrong-host badssl.com pages each show "This connection isn't private / Refused: the site's certificate isn't valid".
- O18 not reproduced: a SIGTERM after a page loaded logs one "quit", exit 0. The earlier double came from the Agent's step-166 script (its "close" run was killed and the next run started at once).
- O17: engine behaviour on both systems (WebKit won't start a drag of a file: link out of an http page); manual-check step 143/144's expectation for the file link to be corrected.
- F11: no fix yet; the cause needs timing logs on the Mac (which full screen: the Human's step 65 was a video's own full screen).

## 2026-11-23 ~02:00: the merge with T1 (9e450d5) built on the Mac (request 54)
- Builds, cargo test, Clippy: clean. The Mac's screen then locked, so the on-screen checks (O16: typing into a new terminal without a click; the outline and pane on the merged build) wait for the Human. The running Mako Debug is an older build: quit and reopen it.

## 2026-11-23 ~02:45: m5/favicons on the Mac (requests 56, 58–61)
- First builds failed: a `Fetch` name clash (fixed by the writer: `IconFetch`), then a `&str`/`String` mismatch and a moved `address` (fixed by the Agent, 2 commits). Then clean: builds, cargo test, Clippy.
- B3 works on the Mac: untrusted runs of Wikipedia and GitHub each logged a `page-icon` (648 and 716 bytes, PNG); example.com none (placeholder). No icon files in the data folder.

## 2026-11-23 ~03:00: m5/favicons round 2 on the Mac (requests 63–65)
- 63: builds, cargo test, Clippy clean; then Mako crashed (exit 134) at the first page load: NSInvalidArgumentException '-[WKWebpagePreferences copyWithZone:]: unrecognized selector' in IconFetch::start (WKWebpagePreferences can't be copied). Fixed by the Agent: new preferences instead (ea…, pushed).
- 65: builds, cargo test, Clippy clean; then the run of Wikipedia stalled right after the load started (log stops at 10:01:49 UTC, `ipc-dropped`; no commit, MAKO_EXIT_AFTER_MS never fired), and the loop is stuck waiting on it. Cause unknown (the icon code runs only after a load ends; the screen was locked). The Human: Ctrl-C the loop and restart it; then run that Mako again by hand to see whether it hangs.
- Request 65's stall, by reading (the T8 round-2 reviewer, unchecked): no icon code runs before a load ends and nothing in it blocks the main thread, so the icon code is unlikely to be the cause; the locked screen (App Nap throttling the web process, and tao's timer the timed exit depends on) fits better. To tell on the Mac: rerun with the screen unlocked; if it stalls, `sample <pid>` during the stall.

## 2026-11-23 ~07:55: the merged build on the Mac (requests 66, 67)
- 66: builds and signs clean (all of the night's unbuilt macOS code: keys, favicons, find/zoom/print, Home, settings, menus); `cargo test` 429 passed, 1 failed (a settings test used /proc, absent on macOS); Clippy 1.96 three style warnings. Fixed; 67: builds, `cargo test` and Clippy clean.
- The Human, 08:11, on 67: favicons appear once a row's page is shown (example.com has none; launchers and terminals none): as designed. Drag and drop in the rows pane is wrong: moving left within a row never works; dropping into a row's first or second place mostly fails while the last place works; the new-row marker shows where a drop doesn't land (he had to go two rows lower); dragging out only works to the very bottom; the rows shift up mid-drag when the source row empties. The log shows failed drops sent no message at all (the pane's own drop logic). Under diagnosis; the Human asks whether to rebuild it from scratch.

## 2026-11-23 23:xx: request 73, the Agent's own checks (computer control, background)
- O16 (B83): PASS. After choosing Terminal in a launcher, typing reached the new terminal with no click.
- Help ▸ Keyboard Shortcuts: PASS once the find bar was not focused. Panel lists every menu command with its key, centred on the window.
- History ▸ Clear Browsing Data… (215): panel shows the three choices + Cancel/Clear. Cancelled (no data cleared — Human's profile).
- Settings (212): opens as a page in a new row. Home address set to en.wikipedia.org → stored as https://en.wikipedia.org/ → Home button opens it. Restored to empty ("New (the launcher)"). Default zoom, Downloads Choose…, Option as Meta, block lists shown; not changed.
- Bar order (211): sidebar, back, forward, reload, Home, + , field, shield, downloads. PASS.
- RETRACTED, not a bug (was: find bar steals focus from panels): with the find bar focused, a menu command that opens a panel (Clear Browsing Data, Keyboard Shortcuts) opens it and closes it within ~30 ms. debug.log: command → find-focus → popup open → popup-focus → find-focus → popup null. Find bar retakes focus, panel closes on blur. Not yet fixed.
- Keys via menu (209 partial): Window ▸ Previous Row selected the previous row; View ▸ Hide Rows / Show Rows work. PASS.
- Favicons (213): Wikipedia rows show the Wikipedia favicon; github row shows GitHub's. PASS (seen).
- Stopped at ~23:58: the Human began using the window (window-focused, + clicked, row selected), so the Agent stopped driving it.
- Not done by the Agent: 210 background opens (needs ⌘-click), 219 Option as Meta (terminal typing), 208 outline, 214 real sign-ins.
- Retraction: the full unfiltered log shows `window-focused false` ~25 ms after each panel opened, and every close followed one. The Agent's background-control tool makes the window key for an instant, then hands key back to the front app. Mako closes panels when its window loses key status, as designed. The find bar was coincidental: panels that opened while the window was already not key stayed open. No code change. Branch m5/findfocus deleted unused.

## 2026-11-24 00:16: request 75 (m5/merge 49c1453+docs + m5/fsfix2 42d8b9d, unmerged build), the Human
- "Looks good, works well" (drag and full screen as tried). Specific steps not itemised.
- Settings feels unfamiliar: its own viewer in a row, reachable only from a menu. Open design question raised (button? launcher? dialog?).

## 2026-11-24 00:51: request 76 (1886189, the merge of D77's amendment), the Human
- YouTube full screen (65): works as before; Esc leaves.
- F11 / B67 STILL SEEN: entering full screen first fills the screen less its top strip, then jumps to true full screen. The F11 fix (in code since the review fixes) does not remove it on the Mac. B67 stays open.
- 01:16 request 77 frames log (YouTube, e34): at state 1 and WillEnterFullScreen, view and WebKit's window already 3440x1440, window not yet in full-screen mode, contentLayoutRect 1408 tall, view top safe-area inset 32 pt; at DidEnterFullScreen (~0.5 s later) inset 0. Cause of B67: the view's top safe-area inset (menu bar) during the entry animation.

## 2026-11-24 morning (request 78's build, m5/f11 on 1886189)
- Request 78 (01:24 MST): both apps build; `cargo test` 508 passed, 0 failed, 3 ignored; Clippy passes.
- Step 65 / B67 (the Human): YouTube full screen in one stage, flush after Esc, the same on a second entry; main window apparently unmoved. Log: obscured_top 0 at every event of both entries; view_safe_top 32 until DidEnterFullScreen; main window frame (1120,433,1200,832) after each exit.
- Keyboard after refusal (the Agent, full-screen control, real key events):
  - Shown, focused page; button "in 1 second", then ⌘L and typing: the page stays the focused page (focus e18), so it is let in (Asked, Entered) as D77 allows. Not a refusal case.
  - Pair (fullscreen.html | github): button, click the other page (focus e5), ⌘L, "exam", 2 s, "ple": the page reports "refused: TypeError"; no full-screen event reached the browser (WebKit refused it itself before entry); nothing went full screen; the field stayed open and read "example". Step 64's expectation holds on this build.
  - Hidden page (button, then ⌃⇧Tab to the previous row, ⌘L, typing): the page never asked within the test (no full-screen event); the field read "example".
  - Observed, not diagnosed: twice a click on a pane row ~0.2 s after a click in the page was not received (no pane-message); a click on the other page of a pair 0.28 s after was. May be the tool's timing.

## 2026-11-24, midday: the Agent's run (full-screen control, the probe build of request 79)

Run by the Agent with synthetic clicks and keys while the Human was away. Results by step; "unchecked" where the tool couldn't do it.

| Step | Result |
|---|---|
| 59 | Pass: the page filled the screen in its own window; the main window unchanged. |
| 60 | Pass: keys and a click in the page left it full screen. |
| 61 | Pass: `f` typed in the field, still full screen. |
| 62 | Esc part passes: the pair and divider back as before, the window in the same place. The ⌘` part unchecked: the tool's ⌘` didn't switch windows (the full-screen window is on its own Space). |
| 64 | Pass (again): "refused: TypeError", nothing full screen. |
| 66 | Unchecked: needs switching between Spaces (the Human). |
| 150 | Partly: the error page (`localhost:8999`) sits in its half of the pair, and Tab then typing reached nothing visible. The full-screen part unchecked (Spaces). |
| 208 | Pass by the log and screen: focus follows each click (pages, terminal, launcher); the field shows the kind ("Terminal"); the pane marks the row. The outline's grey not judged by eye at the tool's resolution. |
| 209 | Pass: ⌘T, ⌘W, ⇧⌘T (reopened the closed row in its place), ⌘R, ⌘L, ⌘[, ⌘], ⇧⌘L, ⌃Tab, ⌃⇧Tab in a page; in a terminal ⌃Tab went to the shell (a tab typed) and ⌘L to the menus. |
| 210 | Pass: ⌘-click and middle-click each opened a row below, not shown, the current row kept; selecting one showed it loading then. |
| 212 | Pass: Home example.com (⇧⌘H went there); `javascript:x` refused with "Refused: a typed address can't run a script" and the old Home kept; Default zoom 150% gave a new page 1.5 (`view-zoom`); Downloads set to Desktop and a download landed there; all kept after Quit and reopen. Settings put back afterwards (Home empty, 100%, ~/Downloads). |
| 169 | Pass for look and place: the shield right of the field, before Downloads, the same with a page, a terminal and a `data:` page; hover: "Blocking: click to trust the web". The two clicks with a terminal focused unchecked. |
| 171 | Pass: the shield reloaded both pages of the shown pair at once (both views rebuilt); an unloaded row loaded only when selected; the terminal untouched. Blocking put back afterwards. |
| 168 | Partly: a prompt in dark mode is grey throughout (box, field, selection, buttons). Light mode, the sign-in box and the pressed buttons unchecked. |
| 219 | Pass: Option as Meta on, Option-B/F moved by word; off, Option-B/F typed ∫ƒ. |
| 220 | Pass (the morning's run, before the step was written). |
| 221 | Mako Debug isn't in Privacy & Security › Camera (the Human): Mako has never asked macOS. |

Not run (the Human): 50, 214 and 215 (real sign-ins), 66, 86, 105, 125 (⌘Tab), 132 and 133 (a Finder drag), 134 (Force Touch), and the unchecked parts above.

Seen, to look into (not yet judged bugs):
- `localhost:9/` (a port WebKit refuses) left the page at `about:blank` ("Empty") with no error page.
- After the error page replaced a page, its pill kept the old title with the detail "Empty".
- A download to the Desktop was named `file (20).bin` though the Desktop had no `file.bin` (the old folder, Downloads, may have had 19).
- Each page's zoom isn't kept over a relaunch (pages take the Default zoom at launch); by design as written (`ui.md`, `zooms` lives in memory), but unlike Chrome and Safari, which keep zoom per site.
- The tool reported "no app holds keyboard focus" after ⌘W, ⇧⌘T and pane clicks; the probe's log shows a page as first responder at the next press, so this looks like the tool's accessibility check, not the browser.
