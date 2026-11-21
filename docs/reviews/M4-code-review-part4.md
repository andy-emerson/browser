# M4 code review, part 4: the macOS work after d41f8af (at m4/merge 52746a6)

Parts 1 to 3 are claude/reviews/M4-code-review-part1.md to part3.md. Same format: every loop and conditional in scope, then proposals. Nothing was changed, built or run; verdicts are by reading.

Scope: `git diff d41f8af 52746a6`. That is `src/wrapper/macos.md` (downloads: one resume at a time, resumed downloads ended by the front piece; the front piece's new calls; "Downloading from the link menu"; "Dialogs"), `src/wrapper/mod.md` (`focus`, `allowed` split from `judge`, the `judge_menu_downloads` call), `src/wrapper/linux.md` (`focus_dialog` stub), `src/main.md` (one match arm), and `Cargo.toml` (features). Older code was read only where a proposal touches it (`pause`, `interrupted`, `take_download`).

Sources read: `macos.md` lines 130–243, 550–575, 888–2970 at 52746a6, every line; the four other diffs; wry 0.57.1 `wkwebview/download.rs` and `class/wry_navigation_delegate.rs`, `wry_web_view_ui_delegate.rs`, `wry_download_delegate.rs`; objc2 0.6.5 `macros/extern_class.rs` (thread kind) and `top_level_traits.rs` (`mtm`); `/home/claude/m4/t13-results.txt` (steps 77 and 78).

Verdict key: **needed** (the purpose needs it and nothing simpler gives the same output); **merge** (with the row named); **could go**. "By type" means the check exists because the API returns an `Option`, though by reading it is never `None`.

---

## 1. Inventory

### 1a. Loops (26)

| # | Location | What it decides | Verdict |
|---|---|---|---|
| DL1 | 1051, end hook | oldest entry of this address, not paused, not resumed | needed; its `!r.resumed` part could become a property of the download (DX-P1) |
| DL2 | 1169, `resume` | the entry, not already resuming | merge with DL3 (DX-P3) |
| DL3 | 1174, `resume` | the same entry again, to mark it resuming | merge with DL2 (DX-P3) |
| DL4 | 1180, resume block | is the entry still waiting? | merge with DL6 (DX-P3) |
| DL5 | 1185, resume block | drop dead weak refs from `resumed` | could go (DX-P1) |
| DL6 | 1190, resume block | the same entry again, to take the new download | merge with DL4 (DX-P3) |
| DL7 | 1220, `is_resumed` | is this download in `resumed`? | could go (DX-P1) |
| DL8 | 1224, `resumed_ended` | take it out of `resumed` (and dead refs) | could go (DX-P1) |
| DL9 | 1227, `resumed_ended` | the entry of this download, not paused | needed |
| DL10 | 1900, `take_download_items` | each of the three Download/partner pairs | needed (one table, D142 option E) |
| DL11 | 1923, `item_with` | the menu item with this identifier (6 scans a menu) | needed; one scan would do but is not fewer loops |
| DL12 | 2207, `panel_of` | the view's panel among its subviews | needed |
| DL13 | 2309, `drawRect:` | the field that has the keyboard | needed |
| DL14 | 2626, `answer` | the fields' strings | needed |
| DL15 | 2678, `hold_gestures` | the page view's recognizers that are on | needed |
| DL16 | 2679, `hold_gestures` | turn each off | merge with DL17 (DX-P12) |
| DL17 | 2683–2684, `hold_gestures` | keep each, once (`any` over `held`) | needed (dedupe; see DX-P12) |
| DL18 | 2692, `release_gestures` | each held recognizer | needed |
| DL19 | 2693, `release_gestures` | is it still on the page's view? | needed |
| DL20 | 2796, `end_dialogs` | split the queue into ended and kept | needed |
| DL21 | 2874, `lay_out` | a text field per spec | needed |
| DL22 | 2899, `lay_out` | place each field | merge into one rows loop with the heading and words (DX-P10) |
| DL23 | 2913, `lay_out` | Tab ring of the fields | needed |
| DL24 | 2968, `is_sign_in` | Basic or Digest | needed |
| DL25 | 1423, `inner_for` (old, now also reached for `createWebView` and the five load calls by `respondsToSelector:`) | which wry delegate answers | needed |
| DL26 | 1438, `navigation_answering` (filter) | wry's navigation delegate answers this | needed |

`mod.md`, `linux.md`, `main.md`: no loops in the diff.

### 1b. Conditionals (87 rows)

Downloads (`macos.md` "Downloads")

| # | Location | What it decides | Verdict |
|---|---|---|---|
| DC1 | 1051 | end hook: `paused.is_none()` | needed (a paused one ends in wry's eyes) |
| DC2 | 1051 | end hook: `!r.resumed` | needed now; could be "wry can name it" (DX-P1) |
| DC3 | 1051 | let-else: no entry | needed |
| DC4 | 1069–1072, `end_state` | short plain response, or not ok → failed | needed (D128) |
| DC5 | 1169 | `resume`: `!r.resuming` | merge with DC6 into one phase (DX-P2) |
| DC6 | 1170 | `resume`: data present and non-empty (old) | merge with DC5 (DX-P2) |
| DC7 | 1173 | `resume`: the old download's view gone | needed |
| DC8 | 1174 | `resume`: `if let` to mark resuming (never `None`: just found) | merge with DL2 (DX-P3) |
| DC9 | 1181 | block: entry no longer waiting → cancel the new one | needed (P1 of part 2, one resume at a time) |
| DC10 | 1190 | block: `if let` the entry (never `None` after DC9) | merge with DC9 (DX-P3) |
| DC11 | 1185, 1220, 1224 | weak ref still loads / is this one | could go (DX-P1) |
| DC12 | 1227 | `resumed_ended`: not paused | needed (an interrupted resumed one waits for Resume) |
| DC13 | 1230 | `resumed_ended`: an entry was ended | needed |

The front piece (`macos.md` "In front of wry's delegates")

| # | Location | What it decides | Verdict |
|---|---|---|---|
| DC14 | 1557, 1571 | a resumed download's end is ours alone | needed; the test could be "wry can't name it" (DX-P1) |
| DC15 | 1561, 1575 | wry's download delegate known (old) | needed by type |
| DC16 | 1612 | prompt's default text or empty | needed by type |
| DC17 | 1624 | not Basic/Digest → default handling | needed (G28) |
| DC18 | 1628, 1629 | realm, proposed name, or empty | needed by type |
| DC19 | 1641, 1650, 1658, 1667, 1675 | wry's navigation delegate answers the call (5 rows) | needed: wry is `"0.57"` in `Cargo.toml`, not pinned to 0.57.1. With 0.57.1 the three at 1641, 1650, 1667 are never true (wry answers only commit and process end); the prose says so |
| DC20 | 1689–1691 | marked **and** type "other" → the menu's download | ruling (DX-P9) |
| DC21 | 1694, 1698 | wry's UI delegate present, else no window | needed by type (wry always sets one) |
| DC22 | 1705 | `downloadFromMenu:` sender present | needed by type (52746a6 took a nil sender on purpose) |

The link menu (`macos.md` "Downloading from the link menu")

| # | Location | What it decides | Verdict |
|---|---|---|---|
| DC23 | 1790 | `judge_menu_downloads`: front piece found | could go (DX-P7) |
| DC24 | 1825 | `Once`: hook wry's class once | needed |
| DC25 | 1836 | (logged) method added or kept | needed (not a branch: a log value) |
| DC26 | 1897 | menu opening clears the mark | ruling (DX-P9) |
| DC27 | 1901 | Download item present | needed |
| DC28 | 1902–1911 | front and partner → retarget, else remove | needed (a menu never shows an item that does nothing) |
| DC29 | 1927 | identifier matches | needed |
| DC30 | 1948 | partner present (always: set with the action) | needed by type |
| DC31 | 1950 | partner has an action | needed |
| DC32 | 1955 | action not sent → clear the mark | needed |
| DC33 | 2006 | the action has a request | needed by type |
| DC34 | 2008 | judge present (never absent for a content view) **or** refused | the "present" half could go (DX-P7); the refusal is needed (D20) |

Dialogs (`macos.md` "Dialogs")

| # | Location | What it decides | Verdict |
|---|---|---|---|
| DC35 | 2049 | heading: host, or "This page" | needed |
| DC36 | 2058–2059 | frame's origin and host | needed by type |
| DC37 | 2105 | `give`: four kinds | needed |
| DC38 | 2109–2110 | prompt: text or `null` | needed |
| DC39 | 2112, 2124 | sign-in: two fields, else rejected | needed |
| DC40 | 2159 | `cancellable` = not an alert | could go: a field that restates `reply`'s kind (DX-P12) |
| DC41 | 2164 | `answer`: reply still there (always) | needed by type (the `Drop` pattern) |
| DC42 | 2184 | `Drop`: reply still there | needed |
| DC43 | 2196 | `ask`: on the main thread | could go (DX-P6) |
| DC44 | 2197 | `ask`: panel showing, or a new one | needed |
| DC45 | 2303 | `drawRect:`: a dialog shown | needed |
| DC46 | 2309 | `drawRect:`: a field has the keyboard | needed |
| DC47 | 2340–2343 | `keyDown:`: Return/Enter, Esc, else nothing | needed |
| DC48 | 2349, 2352 | field command: new line → OK, cancel → Cancel | needed |
| DC49 | 2356 | field command: Tab/Backtab → redraw | could go: redraw for every passed-on command (DX-P12) |
| DC50 | 2497 | `push`: nothing shown → show | merge into one `settle` (DX-P4) |
| DC51 | 2499 | `push`: page has the keyboard | needed |
| DC52 | 2510 | `show_front`: on the main thread | could go (DX-P6) |
| DC53 | 2511–2513 | `show_front`: queue empty → return (never: every caller has a dialog queued) | merge into `settle` (DX-P4) |
| DC54 | 2518 | `show_front`: take the keyboard | needed |
| DC55 | 2534 | `centre`: a dialog shown | needed (resizes come without one) |
| DC56 | 2555 | `take_focus`: in a window | needed |
| DC57 | 2556–2559 | `take_focus`: keyboard already in the box | needed |
| DC58 | 2562–2571 | `take_focus`: first field, or the panel | needed (two arms that differ only in the responder; one call would do, same count) |
| DC59 | 2593 | `grey_selection`: field editor | needed by type |
| DC60 | 2624 | `answer`: a dialog shown | needed (a second event to a panel just answered) |
| DC61 | 2629 | `answer`: a dialog queued (always, when one is shown) | needed by type; goes with DX-P4 |
| DC62 | 2632 | `answer`: one shown meanwhile → done | merge into `settle` (DX-P4) |
| DC63 | 2635 | `answer`: more queued → show next | merge into `settle` (DX-P4) |
| DC64 | 2653 | `close`: still on its view | needed |
| DC65 | 2657 | `close`: had the keyboard, in a window | needed |
| DC66 | 2677 | `hold_gestures`: on a view | needed |
| DC67 | 2678 | recognizer is on | needed |
| DC68 | 2684 | not held already | needed |
| DC69 | 2694 | still on the page, **and** still off | the "still off" half could go (DX-P12) |
| DC70 | 2739 | `is_sign_in` | needed |
| DC71 | 2743 | `ends_with`: not a load's end, or a sign-in | needed; but `Gone` has three values for two behaviours (DX-P5) |
| DC72 | 2786–2787 | front ends: `shown.is_some() &&` front ends | the `shown.is_some()` half is what DC73 tests again (DX-P4) |
| DC73 | 2788–2789 | `if front_ends` then `if let` shown (never `None` after DC72) | merge with DC72 (DX-P4) |
| DC74 | 2800–2803 | queue empty → close; else nothing shown → show | merge into `settle` (DX-P4) |
| DC75 | 2814 | `end_dialogs_of`: view has a panel | needed |
| DC76 | 2826–2829 | `holds_focus` chain | needed |
| DC77 | 2842 | `focus_dialog`: view has a panel | needed (moves in DX-P8) |
| DC78 | 2870 | `lay_out`: words not empty | needed (no blank line for `alert("")`) |
| DC79 | 2871, 2882, 2885, 2894 | words present: width, height, add to height, place (4 rows) | three of four could go (DX-P10) |
| DC80 | 2877 | Cancel button only if cancellable | needed |
| DC81 | 2907 | place Cancel | needed |
| DC82 | 2912 | Tab ring only for two or more fields | could go; behaviour to check (DX-P11) |
| DC83 | 2939 | secure field or plain | needed |

`mod.md`, `linux.md`, `main.md`

| # | Location | What it decides | Verdict |
|---|---|---|---|
| DC84 | mod.md `focus` | a dialog took the keyboard, else the view | could move into the platform files (DX-P8) |
| DC85 | mod.md `build_content_view` | `#[cfg(target_os = "macos")]` judge for menu downloads | could go (DX-P7) |
| DC86 | mod.md `allowed` | the policy's decision (moved out of `judge`, unchanged) | needed |
| DC87 | main.md `Running::focus` | launcher → bar, else `wrapper::focus` | needed |

`linux.md`'s `focus_dialog` has no conditional (always `false`); it exists only for DC84.

Summary: 26 loops, 87 conditional rows. Needed as is: 17 loops, 58 rows. The rest fall into the twelve proposals below. None of the needed rows duplicates what WebKit or wry does: wry 0.57.1 answers none of the dialog calls, no challenge, no `createWebView` download, no menu, and no resumed download.

---

## 2. Proposals, ranked

Ranked by what each removes: state first, then merged paths, then tidying. Every macOS test is by hand on a Mac, since macOS isn't compiled here; "no Linux change" means `cargo test` and the scenarios don't see it.

### DX-P1. Hand wry only the downloads wry can name (follow wry's own precondition). Human to rule; Mac check.
- **Finding.** The front piece keeps a second list, `Downloads.resumed` (weak refs), plus `Running.resumed`, to know which downloads not to pass on to wry. The cause of the T13 abort (steps 77 and 78: "Option::unwrap on None in `download_did_finish`") is that wry 0.57.1 unwraps `download.originalRequest()`, then `.URL()`, then `.absoluteString()` (download.rs:95–96, 116–117). That chain being `Some` is exactly what wry needs. `follow` already walks the same chain (1005–1009).
- **Change.** One `fn wry_name(download: &WKDownload) -> Option<String>` (the chain), used by `follow` for `url`. In `download_finished` and `download_failed`: `if wry_name(download).is_none() { return downloads.resumed_ended(download, ok) }` instead of `is_resumed`. In the end hook, `wry_name(&r.download).is_some()` instead of `!r.resumed`. Delete `Downloads.resumed`, `Running.resumed`, `is_resumed`, and the two `retain`s and the `push` in `resume`'s block and `resumed_ended`.
- **Removes.** 1 shared list and 1 field of state; 4 loops (DL5, DL7, DL8, and the push bookkeeping); 1 conditional (DC11). Adds 1 function that `follow` shares.
- **Behaviour change.** None, if a resumed `WKDownload` is never nameable. T13 saw it unnameable twice (77, 78), which is the evidence for the premise, but which link of the chain was `None` is not known. Were a resumed download ever nameable, wry would hear its end and its end hook would pass it over (DC1 by `wry_name`), so it would never be reported finished: a stuck row, not an abort. Today's code can't abort on any download, and it can't leave that row stuck either. The change can't abort either, since it is wry's own precondition.
- **Test.** On a Mac: manual steps 77 and 78 (pause/resume, and a cut-off download resumed), each ending Finished with the browser still open, and a resumed download cancelled while it runs (shows Cancelled, no abort). No Linux change.
- **Ruling needed?** Yes. It rests on an engine fact seen twice, not documented.

### DX-P2. A download's phase as one value, not three fields. Small behaviour edge; Human to rule.
- **Finding.** `progress: Option<ProgressWatch>`, `paused: Option<NSData>` and `resuming: bool` encode three phases (running; paused with data; resuming), and allow combinations that never happen. Every test of them asks which phase: DC1 and DC12 (`paused.is_none()` = running), DC5 and DC6 (`!resuming` and data non-empty = can resume), `pause`'s `paused.is_none()`.
- **Change.** `enum Phase { Running(ProgressWatch), Paused(Retained<NSData>), Resuming }` in `Running`. `pause`: only from `Running`. `interrupted`: only from `Running`. `resume`: only from `Paused(data)` with data non-empty, which becomes `Resuming`. The block: only into a `Resuming` entry, which becomes `Running(watch)`. The end hook and `resumed_ended`: only `Running`.
- **Removes.** 2 fields; DC5 and DC6 become one match; impossible states.
- **Behaviour change.** One edge. Today `interrupted` acts on any entry of that download, a paused or resuming one too. If WebKit calls `download:didFailWithError:resumeData:` for a download we paused (the prose at 1024 assumes it does), today that sets `paused` again (with WebKit's data from that call, whichever of the two arrives last) and reports Paused a second time. If it does so after Resume has been pressed, it reports Paused while the resume is under way, and Running follows. With the change, only a running download is made paused by a cut connection, so neither repeat happens and the cancel block's data is the one kept. Nothing the user sees should differ, except a Paused flash that may happen today during a quick Resume. Whether WebKit calls `didFail` after `cancel:` with a block is unchecked.
- **Test.** On a Mac: steps 77 and 78; Pause then Resume at once; Pause, Resume, Cancel at once (Cancelled, no download left running).
- **Ruling needed?** Yes, for the edge; otherwise tidying.

### DX-P3. `resume` finds its entry once, and its block once. No behaviour change.
- **Finding.** `resume` finds the entry (DL2), sends `webView`, then finds it again to mark it (DL3, DC8). The block tests "still waiting" with `any` (DL4), then finds the same entry again (DL6, DC10). Nothing between the two lookups can remove the entry: `webView` and `setDelegate:` call nothing of ours.
- **Change.** In `resume`: one `borrow_mut().iter_mut().find(...)`; read the view from `r.download` inside it; set `resuming` before the borrow ends; return early, unmarked, if the view is gone. In the block: one `find(|r| r.id == id && r.resuming)`; with none, drop the borrow, cancel the new download, return. Otherwise set the delegate and take its place under that one borrow.
- **Removes.** 2 loops and 2 conditionals.
- **Behaviour change.** None. (With DX-P2 the tests read `Paused`/`Resuming` instead.)
- **Test.** As DX-P2.
- **Ruling needed?** No.

### DX-P4. One rule sets the panel right after any change (`settle`). No visible change; one documented order changes.
- **Finding.** Three places decide what the panel does next, each in its own way: `push` (DC50), `answer` (DC62, DC63, then `close`), `end_dialogs` (DC74). `show_front` also returns on an empty queue (DC53) that no caller can reach. `end_dialogs` tests "a dialog is shown" twice (DC72, DC73). All rest on one invariant: a box is shown only for the queue's front. Under it the three places are the same rule: **no dialog queued → the panel goes; one queued and none shown → show the front; otherwise nothing.**
- **Change.** `fn settle(&self, focus: bool)`: `match queue.front() { None => close(focus), Some(asked) if shown.is_none() => lay out and show it, _ => {} }`. This absorbs `show_front`. `push` = `push_back` + `settle(page has the keyboard)`. `end_dialogs`: `if front ends { if let Some(shown) = take() { take the box down } }`; partition; `settle(focused)`; drop the ended. `answer`: read `typed`, take the box down, `pop_front`, `settle(focused)`, then give the reply. In other words, `answer` keeps `end_dialogs`' order (set the panel right, then answer) instead of answering first and checking afterwards.
- **Removes.** About 6 conditionals (DC50, DC53, DC62, DC63, DC72's first half, DC74 become `settle`'s 2), `show_front` as a separate function, and the prose paragraph on a reply re-entering `answer` (1 rule replaces it: nothing is answered until the panel is right, in both paths).
- **Behaviour change.** In `answer` only: the next dialog is shown, or the panel removed and the keyboard given back to the page, before WebKit is answered rather than just after. Both happen in the same turn of the run loop, and WebKit sends the answer on to the page's process asynchronously, so no visible difference is expected. That the page sees its `focus` event in the same order is unchecked.
- **Test.** On a Mac, the dialog steps of `docs/manual-check.md`: two alerts in a row, a confirm that navigates (`if (confirm()) location = …`), a prompt then a sign-in queued, Reload while a dialog shows, and the keyboard back in the page after the last one.
- **Ruling needed?** The Human to confirm the order change (the prose states the current order).

### DX-P5. `Gone` has two kinds, not three. No behaviour change.
- **Finding.** `ends_with` treats `Gone::Started` and `Gone::Page` alike (`gone != Gone::Load || …`), and nothing else reads `Gone`.
- **Change.** `enum Gone { Load, Page }`: the start of a navigation passes `Page` ("the page is being left" is the page's end for its dialogs). Or pass the predicate itself: `end_dialogs_of(webview, |_| true)` and `|a| a.is_sign_in()`, deleting `Gone` and `ends_with`.
- **Removes.** 1 enum variant (or the enum, `ends_with` and DC71).
- **Behaviour change.** None.
- **Test.** The dialog-ending steps on a Mac.
- **Ruling needed?** No.

### DX-P6. Take the main-thread marker from the main-thread objects in hand. No behaviour change.
- **Finding.** `ask` (DC43) and `show_front` (DC52) test `MainThreadMarker::new()` and give up without one. `ask`'s `webview: &WKWebView` and `show_front`'s `self: &DialogPanel` are both `MainThreadOnly` (objc2 0.6.5: a defined class takes its superclass's thread kind, `extern_class.rs:294–296`, so `DialogPanel` is `MainThreadOnly` as an `NSView`), and `MainThreadOnly::mtm(&self)` gives the marker infallibly (`top_level_traits.rs:494`).
- **Change.** `let mtm = webview.mtm();` in `ask` and `self.mtm()` in `show_front` (or `settle`). Delete the prose sentence on a dialog "asked when there is no main thread … dropped at once".
- **Removes.** 2 conditionals and one stated case.
- **Behaviour change.** None. The case the guard covered can't arise once a `&WKWebView` exists.
- **Test.** A Mac build (that `mtm()` is in scope needs `objc2::MainThreadOnly` imported); the dialog steps.
- **Ruling needed?** No.

### DX-P7. Give the front piece its judge when it is made. No behaviour change; touches `mod.md`'s interface.
- **Finding.** The judge arrives after the build through `judge_menu_downloads` (a `cfg(macos)` call in shared code, DC85), is stored as `RefCell<Option<…>>`, found by `front_of` (DC23), and tested for presence at each use (DC34), which the prose says is never absent for a content view.
- **Change.** `build_content` takes the judge (`impl Fn(String) -> bool + 'static`) as it takes `_on_failed`. Linux names it `_judge`, as macOS names `_on_failed`. `front_delegates` stores it as `Box<dyn Fn(String) -> bool>`. Delete `judge_menu_downloads`, the `cfg` block in `build_content_view`, and its item in `mod.md`'s list.
- **Removes.** 1 public item, 1 `cfg` in shared code (D49), 2 conditionals, an `Option` of state.
- **Behaviour change.** None.
- **Test.** `cargo test` (`no_bridge` reads `build_content`; the closure is no bridge); on a Mac, a refused link chosen from the menu's Download Linked File (not downloaded; the bar says why).
- **Ruling needed?** No for the code. It changes the wrapper's item list, which the Human may want named. `on_close` (older) has the same shape and could follow, outside this scope.

### DX-P8. `focus` is the platform's, not a shared function that asks one. No behaviour change; touches `mod.md`'s interface.
- **Finding.** `mod.md`'s `focus` asks `focus_dialog` (DC84), which Linux answers with a constant `false` that exists only to be asked.
- **Change.** `wrapper::focus(view)` in each platform file: Linux `let _ = view.focus();`; macOS `if !take dialog focus { let _ = view.focus(); }` (DC77's let-else becomes the test). Delete `mod.md`'s `focus`, `focus_dialog` from the item list, and Linux's stub.
- **Removes.** 1 conditional, 1 stub function, 1 item.
- **Behaviour change.** None.
- **Test.** `cargo test` and the focus scenarios on Linux; on a Mac, a row selected again returns to its dialog.
- **Ruling needed?** No for the code; as DX-P7, the item list changes.

### DX-P9. The menu-download mark has three guards for one unchecked case. Human to rule.
- **Finding.** The mark is set when a Download item is chosen and consumed by the next new-window request (`replace(false)`, needed). Against a mark left behind (WebKit not asking for the window after all, unchecked), there are three further guards: clear it as any menu opens (DC26), take the request only if its type is "other" (DC20's second half), and clear it if the action wasn't sent (DC32). DC32 is the cause's own fix (nothing was asked, so nothing will come). DC20 and DC26 limit the damage of a failure nobody has seen.
- **Change.** Options: (a) keep all, as now; (b) drop DC26: a stale mark then lasts until the next new-window request instead of the next menu; (c) drop DC20's type test: a stale mark would then make the next clicked `target=_blank` link a download (judged) instead of a new row; (d) check on a Mac whether WebKit ever fails to ask after the partner's action. If it never does, drop both, leaving one rule: "the mark is the next new window's, and is cleared when it comes or when nothing was sent".
- **Removes.** Up to 2 conditionals and one documented edge.
- **Behaviour change.** (b) and (c) as said, only if a mark is ever left behind.
- **Test.** On a Mac: Download Linked File, Image and Media each download; then a `target=_blank` click opens a row; a menu closed without a choice changes nothing.
- **Ruling needed?** Yes.

### DX-P10. The box's rows are one list, placed by one loop. No behaviour change.
- **Finding.** `lay_out` treats the heading, the optional words and the fields as three cases of the same thing (a row of known height, separated by `GAP`). The words alone take four conditionals (DC79), and the fields a loop (DL22) plus a multiplied height.
- **Change.** `let rows: Vec<(&NSView, f64)> = [heading] + words (if any) + fields`. Height = `PADDING + Σ heights + GAP × (rows − 1) + PADDING + button + PADDING`. One loop places them from the top. The words keep their one test (DC78, whether there are any).
- **Removes.** 3 conditionals; the heading's separate placement; the `top` bookkeeping in three places.
- **Behaviour change.** None: the same frames. (Check by arithmetic: today height = `PADDING + heading + PADDING + button + PADDING + Σ (GAP + row)` over words and fields, which is the same sum.)
- **Test.** On a Mac: alert, confirm with and without text, prompt, sign-in, each laid out as now (the manual check's screenshots).
- **Ruling needed?** No.

### DX-P11. The Tab ring for one field too. Behaviour to check on a Mac.
- **Finding.** DC82 links the fields' `nextKeyView` only for two or more. For a prompt's single field, `nextKeyView` stays `nil`, and what Tab then does is AppKit's: the next valid key view, possibly none, possibly a view outside the box (unchecked). With the loop run for one field, the field is its own next view, and Tab stays in it, inside the dialog, as it does for a sign-in's two fields.
- **Change.** Drop `if fields.len() > 1`. The loop already does nothing for none.
- **Removes.** 1 conditional.
- **Behaviour change.** Possibly: Tab in a prompt stays in its field. If AppKit already does nothing there, there is no change.
- **Test.** On a Mac: Tab in a prompt, before and after.
- **Ruling needed?** Small; the Human to confirm Tab staying in the dialog is wanted (it matches the sign-in box).

### DX-P12. Small redundancies. No behaviour change unless said.
- **`Asked.cancellable`** (DC40) restates `reply`'s kind: make it `fn cancellable(&self) -> bool { !matches!(self.reply, Some(Reply::Alert(_))) }`, like `is_sign_in` beside it. Removes 1 field.
- **Field commands** (DC49): redraw for every command passed on to AppKit (`setNeedsDisplay` before `false`), not only Tab and Backtab. `hitTest:` already redraws at every hit test. Removes 1 conditional. Change: more redraws, none visible.
- **`release_gestures`** (DC69): drop `&& !recognizer.isEnabled()`. Turning on a recognizer that WebKit turned back on leaves it on. Removes 1 condition. That `setEnabled:YES` on an enabled recognizer is a no-op is unchecked.
- **`hold_gestures`** (DL16, DL17): one loop that turns each enabled recognizer off and keeps it if new. Removes 1 loop. Note: today's two loops don't hold the `held` borrow while `setEnabled:` runs. If `setEnabled:NO` makes WebKit's recognizer call back into something that reaches `hitTest:`, one loop would panic on the borrow. Unlikely, unchecked, and the reason to leave it if in doubt.
- **Test.** The dialog steps on a Mac.
- **Ruling needed?** No (the gesture items: the Human may prefer to leave them).

### Not proposals, for the record
- **DC19's three pass-ons** that wry 0.57.1 never takes (start, provisional failure, failure): kept, since `Cargo.toml` allows any wry 0.57.x and the lockfile only pins 0.57.1 for now. If the Human pins `wry = "=0.57.1"`, they could go (3 conditionals), and an upgrade review would add them back where needed.
- **`log_load`** (1739) is a diagnostic for T13's open "still loading after a download" finding. It has no conditional, and it can go once that cause is known.
- **`hold_gestures` in `DialogPanel::new`** looks redundant with the one in `hitTest:`, but only if AppKit always asks `hitTest:` before a recognizer sees a press or a trackpad gesture (unchecked). Kept.
- **`item_with`** scans the menu six times; one scan into a map is not fewer loops.
- **`take_focus`'s two `makeFirstResponder` arms** (DC58) could share one call; same number of conditionals.

## 3. What I did not check
- Nothing was built or run. macOS isn't compiled here; every row is by reading, and every Test line is a prediction for a Mac.
- By memory, unchecked: whether WebKit sends `didFailWithError:` after `cancel:` with a resume block (DX-P2); what AppKit's Tab does with a `nil` `nextKeyView` (DX-P11); that `setEnabled:YES` is a no-op when enabled (DX-P12); the order of AppKit's and WebKit's IPC for focus against a dialog's answer (DX-P4).
- Which link of wry's unwrap chain was `None` in T13 (DX-P1) is not known. T13's report names only `download_did_finish`.
- Code outside the diff (`pause`, `interrupted`, `take_download`, `on_close`, `inner_for`) was read only where a proposal touches it.

Evidence: ran `git diff d41f8af 52746a6` (stat and full) and read `macos.md` 130–243, 550–575 and 888–2970 at 52746a6, plus the `mod.md`/`linux.md`/`main.md`/`Cargo.toml` diffs; read wry 0.57.1 `wkwebview/download.rs` and its three delegate classes, objc2 0.6.5 `extern_class.rs:294–296` and `top_level_traits.rs:494`, `Cargo.lock` (wry 0.57.1) and `/home/claude/m4/t13-results.txt` lines 8–26. Nothing compiled, run, or modified in the repository.
