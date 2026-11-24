# M4 code review: the proposals

Every proposal from parts 1 and 2 (`claude/reviews/M4-code-review-part1.md` and `-part2.md`), and nothing else. Each is renumbered with a prefix for its part, so it can be ruled on by ID. Nothing has been changed; verdicts are by reading. Rows marked "Human to rule" change behaviour; the rest claim no behaviour change. 46 proposals: 8 converter and anchoring (CA), 15 viewer, Unix layer and pane (VP), 8 ui and bar (UB), 8 main (MN), 7 wrappers (WR). The Ruling column is for your yes, no, or later.

## Index

| ID | Proposal | Ruling |
|---|---|---|
| CA-P1 | A `$document` filter is written as "every type" (566 live rules). Human to rule. | C: block the page (probe first) |
| CA-P2 | Refuse never-converted options at parse time. No output change. | Yes (no change) |
| CA-P3 | One rule for a site name that can't be written. Human to rule; 0 cases today. | B |
| CA-P4 | One anchor, set by one trigger. Human to rule (it touches D132's open case). | A: keep (follows hover) |
| CA-P5 | Small redundancies. No output change; no ruling needed beyond approval. | Yes (no change) |
| CA-P6 | Unchecked edge: the site name `*`. Probe first. | Note (probe) |
| CA-P7 | `canScroll` and the key table re-derive the engine. Noted; no change recommended. | Note, no change |
| CA-P8 | `pageScrolled` is a special case. Human's call; low. | B |
| VP-P1 | The close button is always shown | Yes (rule) |
| VP-P2 | No colour in the pane | Yes (rule) |
| VP-P3 | Remove the 13 `#[cfg(unix)]` in `unix.md` | Yes (no change) |
| VP-P4 | Loopback through the general rules | Yes (no change) |
| VP-P5 | One prefix for the host patterns | Yes (no change) |
| VP-PN19 | One order for the rows | Yes (bug) |
| VP-P6 | `wait`, `write_all` without dead branches | Yes (no change) |
| VP-P7 | The session's simpler rules | Yes (no change) |
| VP-P8 | One text limit, no ack limit | B |
| VP-P9 | One closed check in the reader | Yes (no change) |
| VP-P10 | Pane tidying | Yes (no change) |
| VP-P11 | Look-alike spaces by rule | Yes (no change) |
| VP-P12 | testlog: one macro arm, a loud failure | Yes (no change) |
| VP-P13 | `Pty::write` returns nothing | Yes (no change) |
| VP-P14 | The tests import `Duration` | Yes (no change) |
| UB-P1 | The bar's `empty_page` is the navigator's `is_launcher`. Human to rule (small behaviour change). | B (check first) |
| UB-P2 | One place bounds and refuses a typed address. No output change in use. | Yes (bug) |
| UB-P3 | A download message's id is checked once. No output change. | Yes (no change) |
| UB-P4 | IPv6 is decided by the host's type alone. No output change. | Yes (no change) |
| UB-P5 | `DownloadList::apply` as one match, without the duplicate-start check. No output change. | Yes (no change) |
| UB-P6 | Small redundancies in the layout. No output change in use. | Yes (no change) |
| UB-P7 | The bar's script: one vestige, two redundancies, one second `about:blank` rule. No ruling needed for the first three; the Human's call for the last. | A (about:blank shown when committed); rest approved |
| UB-P8 | The downloads list's buttons appear and disappear. Human to rule. | Yes (rule) |
| MN-P1 | Remove the round number and the helper's pid check: vestiges of the restart D153 replaced. No behaviour change. | Yes (no change) |
| MN-P2 | Remove the empty-content-page path left from before the launcher (D118). No behaviour change (main only); a ruling for the ui variant. | Yes (no change) |
| MN-P3 | Load the kept set whatever its record's count says (follow the engine). Human to rule; one check flips. | B |
| MN-P4 | Guards that are never false, without prose saying so (D86). No behaviour change. | Yes (no change) |
| MN-P5 | `lists_kept` deletes the downloaded lists itself. No behaviour change. | Yes (no change) |
| MN-P6 | State that only test hooks read, in the plain build (D59). Human to rule whether D59 covers state. | B |
| MN-P7 | Small simplifications. No behaviour change. | Yes (no change) |
| MN-P8 | Prose that no longer matches the code or the records (doc pass, not code). | Yes (no change) |
| WR-P1 | A resumed download that was cancelled meanwhile (macOS bug, reading only) | Yes (bug) |
| WR-P2 | A new page shares its opener's controller on macOS, as wry allows (Human to rule; probe on a Mac) | B (Mac check) |
| WR-P3 | `apply` is `add_to(rule_store)` (both; no output change) | Yes (no change) |
| WR-P4 | Record a minimum macOS and drop the private key (Human to rule) | C: macOS 13 |
| WR-P5 | Drop watching behind the boundary (no output change) | Yes (no change) |
| WR-P6 | Small redundancies (no output change) | Yes (no change) |
| WR-P7 | `CAN_CANCEL` is true everywhere (small; touches `ui.md`) | Yes (no change) |

## Converter and scroll anchoring (part 1)


Ranked by what they change in use, then by what they remove. Each says whether the Human must rule (it changes behaviour or a recorded decision) or whether it changes no output.

### CA-P1. A `$document` filter is written as "every type" (566 live rules). Human to rule.
- **Finding.** C97 (blocklist.md:1759) tests `FROM_ALL_TYPES`, so a filter for documents only passes `can_match`. Then `resource_types` writes `"resource-type":[]` (blocklist.md:1971–1972, 2007), as Brave does. D119's own premise is that in WebKit an empty `resource-type` means every type. So by that premise each such rule blocks **every** kind of load its pattern matches, and, because the last rule undoes every first-party document, it never blocks the top-level page, which is what `$document` means. The prose (blocklist.md:1750–1751) and the test `a_document_filter_still_converts` carve this out ("it names a type, so it isn't one of these"), but the reason D119 gives applies to it exactly.
- **Size today.** In Brave's rules for today's EasyList (`/home/claude/t7/lists/el.json`, and ours are the same by the full-list test), 566 rules have `"resource-type":[]`: 565 blocks (558 of them `||host^$document`, sites blocked as pages) and 1 exception (`@@||optout.networkadvertising.org^$document`, which by the same premise unblocks every load from that host). EasyPrivacy has none. D119's own cases occur 0 times today.
- **Options** (for the Human; my reasoning, not checked in WebKit): (A) keep Brave's; (B) skip document-only filters as D119 skips no-type ones: `can_match` tests `FROM_NETWORK_TYPES` instead of `FROM_ALL_TYPES` (a one-word change; removes the carve-out); (C) write them as `["document"]` and place them after the first-party document exception, so the top-level page really is blocked (new design).
- **Risk.** B drops 565 blocks of loads from scam/pop-under hosts (most likely also blocked by other filters; not counted). C is new behaviour to judge in use.
- **Test.** First verify the premise: compile one rule with `"resource-type":[]` in WebKitGTK and see whether it blocks an image (the D119 tests assume it; I found no probe of it). Then, for B, change `a_document_filter_still_converts` to expect no rule, and the full-list test's expected differences gain the 566.

### CA-P2. Refuse never-converted options at parse time. No output change.
- **Change.** In `parse_filter_options`, refuse `redirect`, `rewrite`, `redirect-rule`, `csp`, `removeparam`, `generichide`, `ghide` outright, as the file already does for actions and scriptlets ("Where Brave parsed something only for the conversion to refuse it ..., the parser refuses it instead", blocklist.md:68–70).
- **Removes.** Five option variants and `is_redirection`; `is_valid_param`; all of `validate_options` (L12, C34–C36); five of the six feature bits (only `BAD_FILTER` is left, so the features mask can be a `bool`); `modifier_option` in three structs; the apply arms (C42 part); the removeparam and generichide branches of `with_pattern` (C45 part, C47, C64, C65, C66 part, C69); four `is_*` methods and four checks in `network_rules` (C125–C128); four `Unconvertible` and eleven `NetworkFilterError` variants. Roughly 130 lines of code and their prose.
- **Why no output changes.** These filters are never converted. Their `$badfilter` identities carry an `IS_REDIRECT`/`IS_CSP`/`IS_REMOVEPARAM`/`GENERIC_HIDE` bit no convertible filter has, so they cancel nothing that converts, and nothing that converts cancels them.
- **Risk.** Less line-for-line likeness to Brave's parser, which helps when comparing with a later Brave version (D110's reopen trigger).
- **Test.** The `ONE_AT_A_TIME` rows for `$redirect`, `$csp`, `$removeparam`, `$generichide` (blocklist.tests.md:539–543) still give `[]`, and `tests/blocklists.sh` still passes with the same `DROPPED`/`SEPARATORS`/`TRIMMED`. Today's lists have 178 (EasyList) and 33 (EasyPrivacy) lines with these options, so the full-list run exercises it.
- **Related, D117 (Human to rule; 0 today).** The identity leaves out `$to=` and `$tag=`, as Brave's does, so `||x^$to=a.com,badfilter` cancels plain `||x^`. That is the kind of collision D117 removed ("a filter cancels only the filter it names"). Today's lists have no `$to=`, `$tag=` or `$badfilter` lines.

### CA-P3. One rule for a site name that can't be written. Human to rule; 0 cases today.
- **Finding.** Three treatments of an unusable site name: an unreadable "only on" name refuses the filter (D120); an unreadable exception name is dropped (D134); but a name IDNA refuses is **dropped** in cosmetic filters (C137, as Brave), widening the filter, and **refuses** the filter in network ones even as an exception (C116). Two consequences D120/D134's own reasoning argues against: `xn--zz.example##.ad` becomes a rule hiding `.ad` on every site (the test `ONE_AT_A_TIME` row at blocklist.tests.md:570 asserts this as Brave's), and `xn--zz.example#@#.ad`, an un-hide, becomes the same rule hiding `.ad` everywhere (my reading of blocklist.md:2140–2160; not run).
- **Change.** One test per name, "has a punycode form that WebKit reads": an exception name failing it is dropped, any other name refuses the filter. In `cosmetic_rule`, a refused "only on" name returns `Err` instead of being skipped; in `from_options`, a refused `~name` is dropped instead of `InvalidDomain`.
- **Removes.** A special case (two meanings of "can't be written"). Adds no conditional: it moves the IDNA failure into the existing D120/D134 test.
- **Size today.** None of the 8,460 distinct cosmetic site names in today's two lists is refused by IDNA 1.1.0 (I ran IDNA over them, scratch program since deleted). No network `$domain=` value is either: Brave panics on one, and its reference build of today's lists didn't.
- **Test.** Change the `xn--zz.example##.ad` row to `[]`; add `xn--zz.example#@#.ad` → `[]` and `||x^$domain=~<invalid>` → the rule without that name.

### CA-P4. One anchor, set by one trigger. Human to rule (it touches D132's open case).
- **Finding.** The script keeps two "what's under the pointer" records with different triggers. The click guard's `under` is learned only when the pointer is somewhere new on the screen (A8), which is D140's "set by the same trigger as hover, the pointer stopping". The anchoring's `held` is set on **every** `mouseover` (anchoring.js:299), including the engine's own after the page changed under a still pointer, which A8 exists to ignore. So when the page swaps or removes the held element under a still pointer, anchoring adopts whatever the engine reports next and then holds that still by scrolling the page. That is the page choosing the anchor while the user does nothing. During a user's scroll, `held` follows each engine report too.
- **Change.** In the top-level page, `take(el)` also holds `el` (with `if (el !== held)`, so a move within one element doesn't remeasure), and the anchoring's own `mouseover` and `mouseout` listeners (A54–A56) go. The click guard's `mouseout` (A11) already does `take(null)`.
- **Removes.** Two listeners, two conditionals, and a second definition of "under the pointer".
- **Behaviour change.** Only where the held element is removed or replaced under a still pointer (D132: open). Anchoring would let go and hold nothing until the pointer moves, instead of holding the page's replacement. "Insert on hover" still works: `learn` is a capture listener on the window registered first, so it runs before the page's own `mouseover`.
- **Test.** A new `/anchor` mode: swap the button under a still pointer, then insert 300 px above. Today the page scrolls 300 px (it holds the replacement). With P4 it doesn't scroll. The existing D127/D132/D135/D140 checks in `scenario_anchoring` should be unchanged.

### CA-P5. Small redundancies. No output change; no ruling needed beyond approval.
Converter: drop `|| filter.is_badfilter()` (C3); push cosmetic rules straight to `other_rules` (C7); drop `filter_index_end > 0 &&` (C20); drop `line.len() - suffix_start_index > 4 &&` (C92); drop the `scheme` call from `can_match` and let `url_filter`'s refuse (C98, prose at blocklist.md:1746–1751 updated); make `load_type`'s last arm the `FIRST_PARTY` one (C130); one error in `plain_selector` (C81). Anchoring: drop `moved !== 0` (A53); merge the two `if (topLevel)` blocks (A54, A57). Each is shown by `cargo test` (the one-at-a-time and together tests) and, for the converter, by `tests/blocklists.sh` giving the same rules. Risk: none found. Value: small.

### CA-P6. Unchecked edge: the site name `*`. Probe first.
An empty `$domain=` value (`$domain=`, `$domain=a.com|`, `$domain=~`) becomes `"*"` (the `ONE_AT_A_TIME` row at blocklist.tests.md:568 asserts `"if-domain":["*"]`, as Brave). `webkit_reads_site_name` accepts it, because its empty-name check runs before WebKit drops the leading `*`. I don't know whether WebKitGTK compiles `"*"` or what it matches. The cosmetic empty name (`~,##.ad`) is caught because it carries no `*`. Probe: compile a set with `"if-domain":["*"]` and with `"unless-domain":["*"]` in WebKitGTK. If either is refused, the D120 check should look at the name after the `*`. None in today's lists is known (not counted).

### CA-P7. `canScroll` and the key table re-derive the engine. Noted; no change recommended.
A12–A22 decide in advance whether a turn will scroll, from computed overflow, room left, and the page's lock. They are tested deliberately ("a wheel that scrolls nothing", "sideways over a panel that can't", "a wheel the page cancels"). Without a timer (D57), nothing else bounds an open turn when no scroll follows. They cover one variant of "the page scrolls itself just after the user's input" (a turn that scrolls nothing). The other variant stays open by D140's design: a page's wheel listener adding its own scroll to a real user scroll is retaken at scrollend. Known gaps of the list, by reasoning only: `overscroll-behavior`, scroll chaining into frames, scroll snapping. I found no simpler rule that keeps the protection, so I don't propose removing them. The Human may judge whether this partial cover is worth its list.

### CA-P8. `pageScrolled` is a special case. Human's call; low.
After a key that scrolls nothing, the code retakes at keyup **unless the page scrolled while the key was held** (A26, A29, A32). A page that **swaps** content under the pointer during typing is retaken anyway (D140 accepts that: typing is the user's). So the exception covers only the "scroll" form of the same move. It also fires on anchoring's own compensating scroll: an insertion above the held element during typing suppresses the keyup retake. Removing `pageScrolled` drops three conditionals and one state. It loosens the "key held through the page's scroll" check in `scenario_anchoring`, which would flip.

---


## Viewer, Unix layer, testlog and pane (part 1)


Ranked by what each fixes: standing-rule breaches and bugs first, then removals that cost nothing, then smaller tidying.

### VP-P1. The close button is always shown
(PS2). Change: delete `.close { opacity: 0; }` and `.pill:hover .close, .close:focus-visible { opacity: 1; }`. Removes: one hover rule. Risk: the pills look busier (a design call, but the rule is the Human's). Test: an integration step that reads the close button's computed opacity on a row the pointer isn't over (1, not 0); today it would read 0.

### VP-P2. No colour in the pane
(PS3). Change: greys for `--shown`, `--accent`, `--running`, `--notice-bg/-text`, in both schemes. Removes: four hues. Risk: the drop marker and selection need enough contrast in grey; the Human picks the values. Test: a source check that the pane's colour tokens have equal R, G and B (the same check could cover the bar and the terminal page, which also has amber notice tokens, terminal.html:8).

### VP-P3. Remove the 13 `#[cfg(unix)]` in `unix.md`
(UC1), and its paragraph at unix.md:12–13. Removes: 13 attributes that change nothing. Risk: none on Linux or macOS. When Windows comes, one cfg on `mod unix;` (viewer.md:1140). Test: `cargo test` and `cargo build` pass unchanged on Linux (and macOS, D84).

### VP-P4. Loopback through the general rules
(VC5, VC19). Change: delete the `localhost` pattern (viewer.md:398); in `is_local_network`, delete the `is_loopback` early return and add `ip.is_loopback() ||` to the IPv6 arm; drop "every loopback host" from the prose list. Removes: one rule pattern (four rules plus one `if-top-url` entry) and one early return. Risk: none found. Test: `the_rules_block_exactly_what_the_guard_refuses` and `local_network_in_every_form_is_local` pass unchanged (the grid has `localhost`, `LocalHost.:8443`, `[::1]`, `[0:0:0:0:0:0:0:1]`, `[::ffff:127.0.0.1]`). A mutant without the IPv6 `is_loopback` fails `[::1]`.

### VP-P5. One prefix for the host patterns
(VC15). Change: `const PREFIX: &str = r"^[a-z]+://([^/?#]*@)?";`, one `block` call per host, delete `ANY_SCHEME` and `AFTER_CREDENTIALS`. Removes: half the block rules (116 → 58) and one constant. Risk: WebKit must compile the optional group. It already compiles `(:[0-9]+)?`, which has the same shape, but this one is unchecked. Test: the grid test (model) passes unchanged. On WebKit, the integration guard scenarios (credentials before a local host among them) show it compiles and blocks.

### VP-PN19. One order for the rows
(bug). Change (cross-file, `ui.md`): keep rows grouped by folder with top level first, so a new top-level row goes after the last top-level row, not at the end. Then `draw` is one pass that writes a heading when the folder changes (PL4, PL5, PC29, PC30 go). Removes: the second order, a Map, a sort. Risk: the navigator file's row order changes for files that interleave folders (rows are rewritten grouped at the next save). Test: a `ui.md` unit test that `push` after folder rows keeps every top-level row before them; an integration drag in an interleaved file that today sends a no-op move.

### VP-P6. `wait`, `write_all` without dead branches
(UC9, UC10, UC20). Change: after the close check, `return Ok(PtyReady::Master { hung_up: fds[0].revents & (POLLHUP | POLLERR) != 0 })`; delete the `POLLNVAL` check; `ErrorKind::WouldBlock` only in `write_all`. The loop stays, for `EINTR`. Removes: two conditionals and an alternative, and the prose for them. Risk: an invalid descriptor would then report `EBADF` from the read or write rather than "the terminal's descriptor is invalid"; nothing reads the message. Test: the eleven master-handle tests (viewer.tests.md:2225–2380) pass unchanged.

### VP-P7. The session's simpler rules
(VC37, VC39). Change: `Ready` returns only the held output; delete the `focused` parameter (and `main.md`'s `focused` line); move `(_, None) => {}` above the paste arm, and drop the inner `if let`. Removes: two conditionals, a parameter, one line in main. Risk: relies on `terminal.html:98`'s own `term.focus()` taking effect while the view isn't yet focused (WebKit sets the document's focused element without the view having the keyboard). Unchecked on the engine. Test: an integration step that opens a terminal with New and types with no click (it must still reach the shell); the session unit test drops its `Focus` expectation.

### VP-P8. One text limit, no ack limit
(VC23, VC25). Change: `Input { data } | Paste { data } if data.len() > MAX_PASTE_BYTES => None`; delete the ack arm and `MAX_TERMINAL_INPUT_BYTES`. Removes: one constant, one arm, one alternative. Risk: typed text up to 1 MiB is accepted from our own page; it was never paste-guarded at any size. Test: `terminal_messages_are_a_closed_set_with_limits` and `acknowledgements_and_sizes_are_bounded` change their expectations; a session test that an ack of 4 GiB zeroes the count and the shell continues.

### VP-P9. One closed check in the reader
(VC50). Change: delete viewer.md:983–985. Removes: one conditional. Risk: one more read call after a close. Test: `output_pauses_until_acknowledged`, `closing_terminals_leaves_no_threads_files_or_cpu_behind` and the dropping tests pass unchanged.

### VP-P10. Pane tidying
(PC7, PC9, PC13, PC32, PS4). Change: delete `e.stopPropagation()` in `start`; delete `e.target instanceof Element &&`; `notice.textContent = state.notice`; give the line box `height: 2` and set the height unconditionally; rename the marker's `slot` class (say `half`) and delete the `[hidden]` rule. Removes: five conditionals or rules. Risk: low; the class rename touches the CSS, `target`, and any test that reads the marker's class. Test: the integration drag scenarios (reorder, pair, drop marker) pass unchanged.

### VP-P11. Look-alike spaces by rule
(VC31). Change: an arm `c if c.is_whitespace() && c != ' ' => HiddenCharacter(c)` before `is_hidden`, and delete the six space entries. Removes: six list entries. Risk: none. The set is the same (White_Space minus what earlier arms take). Test: `look_alike_spaces_and_separators_are_refused` passes unchanged.

### VP-P12. testlog: one macro arm, a loud failure
(TC6, TC3). Change: keep only the `tt` arm (it takes a variable too); `open(path).expect("UB_TEST_LOG can't be opened")`. Removes: one arm. Risk: a test build with a bad log path panics at its first event instead of running silently. Test: the full integration suite passes unchanged.

### VP-P13. `Pty::write` returns nothing
(VC51, VC52). Change: `pub fn write(&self, data: &[u8]) { let _ = self.input.send(data.to_vec()); }`, the writer loop `for data in rx { let _ = writer.write_all(&data); }`, and drop the session's two `let _ =`. Removes: one conditional, one error mapping. Risk: after a hangup the writer keeps failing each queued piece at once until the drop; that costs nothing. Test: the tests' `.unwrap()`s on `write` go; `closing_terminals_leaves_no_threads_files_or_cpu_behind` still passes.

### VP-P14. The tests import `Duration`
(VC43). Change: move `use std::time::Duration;` into `viewer.tests.md`. Removes: a test-only cfg in product source. Risk: none. Test: `cargo test` builds.


Questions for the Human, not proposals: VC18 (`popup` blocked to local hosts vs D20's "going to a local page is allowed"; `raw` vs its newer names); PC6 (does D121's rule reach the unpair button?); the `data-ub` attributes vs D59's reason; VC11/VC12 (`is_loopback` could become a name check, a `ui.md` change).


## ui and the bar (part 2)


Ranked by what they remove, then by risk. Each says whether the Human must rule.

### UB-P1. The bar's `empty_page` is the navigator's `is_launcher`. Human to rule (small behaviour change).
- **Finding.** `empty_page` (ui.md:1581) is `!terminal && !nothing_shown && url empty && !loading && !requested`, computed from the view. But `requested` is always true for every running web page: `open` sends launchers to `open_launcher` (main.md:1340), so `open_page` is only ever called with a non-empty address and calls `load_user`, which sets it (main.md:1394–1396, 1687); born pages get `requested: true` (main.md:1636). So the five terms come down to "the focused page has no running web view and is neither a terminal nor nothing", which is the launcher, or a web page whose view couldn't be built or isn't running yet.
- **Change.** `empty_page: self.rows.focused_page().is_some_and(Page::is_launcher)`. Remove `BarPage.requested` (ui.md:1548), `PageView.requested` (main.md:387, 401) and its three assignments (main.md:1390, 1636, 1687), and `open_page`'s `if !url.is_empty()` (main.md:1394), which is then always true.
- **Removes.** Four terms of a conjunction, a field in two structs, three assignments, one conditional in main; one definition of "the launcher" instead of two.
- **Behaviour change.** A web page with an address whose view isn't running (couldn't be built, or between ending and reloading on a trust flip, D154) no longer opens the address field and takes the keyboard as if it were the launcher. I did not check whether `push_bar` can run in that gap.
- **Risk.** A page opened by script with an empty URL would be a launcher in the navigator (UC1) but run as a web page. I did not check whether wry ever gives `take_born` an empty URL (it may give `about:blank`). Worth one look before ruling.
- **Test.** `the_empty_page_is_a_web_page_with_no_address_yet` (ui.tests.md:2840) changes: r4 (a page with an address) with `BarPage::default()` is no longer the empty page; a launcher row is. The launcher integration scenarios (cursor in the field after New) should pass unchanged.

### UB-P2. One place bounds and refuses a typed address. No output change in use.
- **Finding.** A typed address is checked three times for blank (index.html:282, ui.md:1261, ui.md:683) and twice for length (ui.md:1261, main.md:1662). Both length checks bound the **input**; neither bounds the URL kept. `typed` (ui.md:344–350) stores the normalized URL with no `MAX_URL` check, and normalizing can lengthen it (non-ASCII in a path is percent-encoded, up to three times the bytes; my reading of the url crate, not run). So ui.md:593's "a URL is kept to 8 KiB" doesn't hold for typed URLs (D86: the bound is on the wrong side).
- **Change.** Remove the `Navigate` arm of `parse` (ui.md:1261). In `user_address`, bound the normalized URL instead of the input (`.filter(|u| u.len() <= ui::MAX_URL)`), which covers typed and dropped alike.
- **Removes.** Two conditionals and a third copy of the blank check.
- **Risk.** A bar message with blank or oversized input would get "Not an address" instead of being dropped silently; the bar never sends either. The message itself is still held to 16 KiB.
- **Test.** The `parse` tests for an oversized or blank `navigate` move to a `user_address` test: an input that normalizes past 8 KiB is refused.

### UB-P3. A download message's id is checked once. No output change.
- **Change.** Remove the download arm of `parse` (ui.md:1262–1266). Main's `download_id` at use (main.md:830, 835, 864) is the check, and it already does nothing on a bad id. (Or the other way round: keep `parse`'s and make the message carry the number; that is more code.)
- **Removes.** One match arm with three patterns and a guard.
- **Risk.** None found; the main.md prose at 811–812 ("the message was checked when parsed") changes.
- **Test.** The `parse` tests for bad download ids become `download_id` tests; a `cancel-download` with id `"x"` still cancels nothing (the downloads integration scenario).

### UB-P4. IPv6 is decided by the host's type alone. No output change.
- **Finding.** `looks_like_host` accepts a typed host starting with `[` (UC43), and its `Host::Ipv6(_)` arm is "never true" (UC44). After a successful parse the two are the same fact: a typed host starts with `[` exactly when the parsed host is IPv6 (the `@` cut is the same in both, ui.md:798–805). `typed_host`'s bracket branch (UC47) exists only to compute labels and port for IPv6, which nothing then reads.
- **Change.** `match host { Host::Ipv6(_) => true, Host::Ipv4(_) => well_formed && …, Host::Domain(_) => well_formed && … }`; drop `typed_host.starts_with('[') ||`; drop `typed_host`'s `if`, keeping the `split(':')` branch.
- **Removes.** Two conditionals and an arm the prose has to explain away (ui.md:774–776).
- **Risk.** Low. My reading, not run.
- **Test.** `normalize_input("[::1]:3000")` (ui.tests.md:1456) and the other bracketed cases still pass; the mutation tests on `looks_like_host`, if any, lose a surviving mutant.

### UB-P5. `DownloadList::apply` as one match, without the duplicate-start check. No output change.
- **Change.** `match event { Started => { insert at 0; true } other => { find not ended …; apply other } }`. Drop the "already listed" check (UL21, UC81): both wrappers take a fresh number for every download.
- **Removes.** One `if`, one loop, one unreachable arm (UC80, UC81, UC83).
- **Risk.** If a wrapper ever reports `Started` twice, the list shows it twice; today neither can.
- **Test.** `downloads_are_listed_newest_first_and_stay_as_they_ended` loses its "started once" line (ui.tests.md:3998); the rest passes.

### UB-P6. Small redundancies in the layout. No output change in use.
Drop the NaN half of `ratio_at`'s guard (UC59; a NaN ratio is already laid out by `split_area`), and `drag_divider`'s "no pair" guard (UC71; with no pair there is no divider to drag, and a stray ratio is reset when a pair shows, UC69). Risk: none found; each was written for an input the wrapper doesn't give. Test: `ratio_at`'s NaN case and the "a single row has no divider" line (ui.tests.md:2802) change or go. Value: small.

### UB-P7. The bar's script: one vestige, two redundancies, one second `about:blank` rule. No ruling needed for the first three; the Human's call for the last.
- Drop `=== true` (BC12), the vestige of D121's `null` shield.
- Drop `state.terminal ||` from reload's `disabled` (BC9) and from `activate` (BC13).
- `about:blank`: `ViewNavigator::shown` blanks it before a commit (UC91), and the bar blanks it again when the field opens (BC13), also after a commit, so the display and the open field disagree for a committed `about:blank`. One rule in one place: drop the bar's, so the field always opens with what it displays. Whether a committed `about:blank` should show at all is the Human's (follow the engine: WebKit reports it).
- Test: the bar's integration checks of the field; a page that navigates to `about:blank`, then a click on the field.

### UB-P8. The downloads list's buttons appear and disappear. Human to rule.
- **Finding.** Each item's Pause, Resume and Cancel are hidden by state and by platform (BC21–BC23). The Human's rule recorded in D121 ("buttons in our interface don't appear and disappear") covers them as written; D121 itself was about the shield.
- **Options** (my reasoning): (A) keep; (B) disable instead of hide, by state; a control the platform never has (Pause and Resume on Linux) is simply never made, which is not appearing and disappearing; (C) B, with Pause and Resume as one button whose label changes, as Reload/Stop does (index.html:147).
- **Removes.** Under B, nothing; it changes `hidden` to `disabled`. Under C, one button per item.
- **Test.** The downloads scenario's checks for Cancel on a finished download change from "hidden" to "disabled".

### Not proposals, for the record
- **Colour** (2c): the amber notice and the blue focus ring. The notice moves in M5 (D141), so its colour may go with it; the focus ring is the Human's call under "no colour".
- **Version-1 files** (UL27, UL28, UC3, UC93) are kept by D44; if the Human drops reading them, UC3's filter becomes redundant with `check_ids`.
- **Pane ids** (UC65): form-checked though lookup already fails safe; D7's wording keeps it. Human's call.

---


## main (part 2)


Ranked by what they remove and how sure the finding is. None changes behaviour except where it says "Human to rule".

### MN-P1. Remove the round number and the helper's pid check: vestiges of the restart D153 replaced. No behaviour change.
- **Finding.** Under D153 a round starts only from `Idle` (MC146), and leaves `Downloading` only once every asked list has answered (MC156); `wrapper::fetch` answers once (`done: impl FnOnce`, wrapper/linux.md:1400–1404). So an answer from an older round can't arrive while a newer one is downloading, and no answer arrives outside `Downloading`. Likewise a `HelperEnded` comes only from the thread `start_helper` spawned for the helper of the `Compiling` stage, which nothing but `helper_ended` itself (and `Drop` at quit) ends. The round number and the pid comparison were added with "kill a hung helper at the next fetch" (cdabb39, T10 review 1), which D153 took away.
- **Change.** `list_fetched`: delete MC150/MC151; `let Stage::Downloading(answers) = &mut self.lists.stage else { return };` moves to the top and is the one guard. `helper_ended`: delete MC177; the `let Stage::Compiling(_, new) = … else { return }` (MC178) is the one guard (it must not `replace` first if the stage isn't `Compiling`: use `if !matches!(…, Stage::Compiling(..)) { return }` or a `match` on `&mut`). Delete `Lists::fetch` (main.md:2174, 2400, 2630–2631), its prose (2159–2160), and the `fetch` field of `ListsEvent::Fetched` (in `wrapper/mod.md`, outside this file). `HelperEnded`'s `pid` stays for the log.
- **Removes.** Three conditionals, one field, one event field, two paragraphs' worth of "told apart" prose.
- **Risk.** If a later design lets a trigger end a round again, the guard comes back with it. The `let … else` guards still make an out-of-stage event harmless.
- **Test.** `list-updates`, `list-updates-failures`, `list-updates-page-load`, `blocklists-hang`, `blocklists-failures` unchanged. A direct check of the claim: a test-hooks assertion (or a scratch `eprintln!`) in the removed branches never fires across the full suite.

### MN-P2. Remove the empty-content-page path left from before the launcher (D118). No behaviour change (main only); a ruling for the ui variant.
- **Finding.** Since 51bb463 (T5, D118), a web page with no address opens as the launcher, so `open_page` always has an address: MC72 is never false. Then every `PageView` has `requested == true` (set by `load_user` in `open_page`, and `true` in `take_born`, main.md:1636), so the field, its prose (main.md:387–388, 1679–1680, 1931–1932) and `page.requested = true` (1687) carry nothing. In `ui::bar`, `!page.requested` (ui.md:1581) is then decisive only for `BarPage::default()`, which already has an empty url.
- **Change (main only).** Delete MC72 (call `load_user` unconditionally), the `requested` field of `PageView`, and its two initialisers; in `push_bar`, `requested: true`.
- **Variant (Human to rule; touches ui.md).** Drop `BarPage::requested` and compute `empty_page` as "the focused page `is_launcher`" in `ui::bar`. One difference: a web page whose view failed to build (it has an address but no view) today gets `empty_page` (the bar opens its address field); with the variant it wouldn't. My reading, not run.
- **Removes.** One conditional, one field, about six lines of prose; with the variant, one more field and one term of `empty_page`.
- **Test.** `cargo test` (ui's bar tests, for the variant); suite scenarios for the launcher (`launcher*`), typed and saved pages, pop-ups; the `address` event's `empty_page` unchanged in each.

### MN-P3. Load the kept set whatever its record's count says (follow the engine). Human to rule; one check flips.
- **Finding.** MC120/MC121 refuse a kept set at launch when `installed.toml` records more than 150,000 rules. That number is ours, used only for the `blocklist-installed` log (main.md:2383, 3049). The set itself was compiled by WebKit, which refuses more than its limit, and its load from the store is WebKit's own answer (MC122). So the check refuses a set the engine would load, on a field that only a hand-edited file can make wrong. No decision asks for it (cdabb39, "the kept set's cap").
- **Change.** `let rules = kept.and_then(|k| match wrapper::load_content_rules(…) …)`; delete MC120, MC121 and the paragraph at main.md:2360–2362.
- **Removes.** Two conditionals and a special case.
- **Risk.** A damaged record loads its set and logs a wrong count. A damaged `set` number already fails the load (MC122), which is the case that matters.
- **Test.** `scenario_blocklists_limits`'s check "a kept set recorded over WebKit's 150,000 rules isn't used" (run.py:11459–11476) flips; it would become "a kept set loads from the store whatever its record's count".

### MN-P4. Guards that are never false, without prose saying so (D86). No behaviour change.
- **Remove:** MC51 (`dropped`'s launcher check), MC93 with ML10 (`arrange`'s `focus.filter(shown.contains)`), MC134 (`refresh_blocking`'s `ptr_eq`). Each row above says why it is never decisive.
- **`.expect` instead of a silent return:** MC107, MC110, MC111 (serde of derived state), MC169 (piped stdout). The file already does this at main.md:3169 and 3191.
- **Carry the parsed id (touches ui.md):** `ChromeMessage::{Cancel,Pause,Resume}Download` hold the `u64` `ui::parse` has already checked; MC25 and MC26 go, and MC27 stays only in the `download-cancel` step.
- **Removes.** Up to 9 conditionals.
- **Risk.** An `.expect` turns an impossible failure into a panic instead of a silent skip; that is the intent.
- **Test.** The full suite unchanged; for MC134, `blocklists` and `blocklists-orphan-popups` (the swap) unchanged.

### MN-P5. `lists_kept` deletes the downloaded lists itself. No behaviour change.
- **Finding.** Every `lists_kept` after files were written is preceded by `drop_list_files` (main.md:2788, 2828, 2960, 3003, 3032); the one that isn't (2758, nothing changed) has no files to delete, and `remove_file` of a missing file is ignored (`let _`).
- **Change.** `lists_kept` calls `self.lists.drop_list_files()`; delete the five calls and MC180.
- **Removes.** One conditional and five calls; one rule ("a round that keeps what is in force leaves no downloads") instead of five.
- **Risk.** None found. `lists_loaded`'s slot-empty return (3027) still needs its own call.
- **Test.** `blocklists-limits`' "the downloaded list files are deleted once their compile is done", `blocklists-failures`, `blocklists-hang`.

### MN-P6. State that only test hooks read, in the plain build (D59). Human to rule whether D59 covers state.
- **Finding.** `Browser::bar_ready`, `pane_ready`, `LauncherView::ready` and `ready_once`'s test (MC233) are read only by `log_ui_rects` (test-only) and used to time `chrome_nav` (test-only). `bar_seq` is "for the tests" (main.md:237). D59: "The shipped browser carries no code that exists only for tests."
- **Change.** Gate the three flags and `ready_once`'s body with `#[cfg(feature = "test-hooks")]`, as `Hooks` is, or move them into `Hooks`; `bar_seq` likewise if the Human counts it.
- **Removes.** One conditional and three fields from the plain build.
- **Risk.** More `cfg` in the state struct; `tests/test_hooks.rs` would have to keep passing.
- **Test.** `cargo test` (including `tests/test_hooks.rs`); the suite's `ui-rects` and chrome-nav checks.

### MN-P7. Small simplifications. No behaviour change.
- MC7 into MC6: one three-arm `match` in `Running::focus`.
- MC15 and MC232: one `Trigger::name()`.
- MC216: one `exit_now(browser)` for `run_live_step` and `Hooks::pass` (test-only).
- MC28 (unchecked): push the pane unconditionally, or not at all, on toggle; first check that a hidden pane runs the scripts it is sent (the pane scenarios would show it).

### MN-P8. Prose that no longer matches the code or the records (doc pass, not code).
- main.md:2805–2808 says a helper still running at quit "finishes on its own"; `Drop for Lists` kills it (main.md:2909–2920), as D153 says. The sentence is stale.
- main.md:2159–2160 (`fetch`, "an answer from an older round is told apart") goes with P1.
- main.md:3509, "a trusted view's elements", means our own views (level 1); after D154 "trusted" names the switch. "One of our own views" would not mislead.
- MC11: the `.` fallback for a missing data folder has no decision; the Human may want one.

---


## The wrappers (part 2)


Ranked by what each fixes: a bug first, then design that wry already covers, then removals that change no output, then tidying.

### WR-P1. A resumed download that was cancelled meanwhile (macOS bug, reading only)
- **Finding.** KC48: in `resume`'s completion block, `report(Running)` runs whether or not the entry is still there, and a new `WKDownload` with no entry is never cancelled.
- **Change.** In the block: `let Some(r) = … else { unsafe { new.cancel(None) }; return };`, and report `Running` inside.
- **Removes.** Nothing; fixes a row stuck "running", and a download no button can stop.
- **Risk.** None found. Cancelling the new download makes wry's end hook fire with no entry, which is already ignored (KC37).
- **Test.** No unit test here (macOS isn't compiled on Linux). A manual Mac step: pause a large download, press Resume and Cancel at once, and check that the row shows Cancelled and the file stops growing.

### WR-P2. A new page shares its opener's controller on macOS, as wry allows (Human to rule; probe on a Mac)
- **Finding.** KC1, KC13. wry 0.57.1 counts views per controller and, for a shared one, skips its own scripts and IPC handler and removes the handler only with the last view (wkwebview/mod.rs:112–131, 600–611, 692–703, 1489–1511). The prose's three reasons for a new controller (macos.md:149–158) are: the anchoring script would run twice (don't add it to a new page), wry would add none of its own (that is wry's design, and a content view has none), and the rules would be added twice (with the opener governing, `main.rs` adds none to a governed view).
- **Change.** In `build_content`, drop the two controller lines (keep the preferences copy) and add the anchoring script only when `opener` is `None`. Then `OPENER_GOVERNS` is true on both systems, so delete it and `main.md`'s `.filter(|_| wrapper::OPENER_GOVERNS)` (main.md:2464), and say once in `main.md` that a page opened from another is governed by its opener's store.
- **Removes.** Two message sends, one constant on each platform, one conditional in `main.md`, and the open macOS question behind manual step 117 (a pop-up of a closed opener), which becomes the Linux case by construction.
- **Risk.** (a) The guard's rules (`self.rules.apply`) are then added to the same controller once per view. Whether `addContentRuleList` of a list already added is harmless (my memory: WebKit keeps lists by identifier) is unchecked; P3 makes it a single `add_to` that a governed view could skip. (b) Building on WebKit's configuration unchanged apart from the preferences should keep the opener link at least as well as today (it is closer to WebKit's default), but that, like everything here, is unchecked on a Mac. (c) Whether a shared controller's anchoring script reaches the new page as it does the opener's is expected (one controller, every frame) and unchecked.
- **Test.** The Mac's manual pop-up steps (step 117, the pop-up and anchoring steps). Linux: the `blocklists-popups` and `blocklists-orphan-popups` scenarios unchanged after the `main.md` edit.

### WR-P3. `apply` is `add_to(rule_store)` (both; no output change)
- **Change.** In `main.md`'s `content_view`, `let store = wrapper::rule_store(&view)?; self.rules.add_to(&store);` and pass the store on to `store_for`. Delete `ContentRules::apply` on both platforms (linux.md:679–682, macos.md:372–375).
- **Removes.** Two functions and one error path, and the one place the guard took a different route from the lists.
- **Risk.** None found: on Linux `apply` already is exactly this (linux.md:680); on macOS `view.manager()` is what `rule_store` returns.
- **Test.** `cargo test`; the local-network guard scenarios and `blocklists-*` unchanged.

### WR-P4. Record a minimum macOS and drop the private key (Human to rule)
- **Finding.** KC22's else branch sets `fullScreenEnabled`, which wry itself labels private API. The file already needs macOS 11.3 (`WKDownload`), so the branch serves 11.3–12.2 only. KC23, KC25 and KC28 exist for macOS before 13 (B33's accepted gap). No decision states a minimum.
- **Change.** A decision: minimum macOS 12.3 (drops KC22's branch and its `respondsToSelector`), or 13 (also drops KC23, KC28, `FullScreenWatch::added` and KC25's test, and closes B33).
- **Removes.** One private-API use; with 13, four conditionals and an accepted gap.
- **Risk.** Macs older than the minimum can't run the browser. Below 11.3 they already can't.
- **Test.** A Mac build, and the manual full-screen steps.

### WR-P5. Drop watching behind the boundary (no output change)
- **Change.** Give `build_content` the navigator (`nav`), move `watch_drop` from `mod.md` into `macos.md` (its `build_content` adds the handler to the builder) and Linux's `watch_drops` call into `linux.md`'s `build_content`. Delete the `cfg` in `mod.md` (WC16), the macOS no-op `watch_drops`, and `mod.md:698`.
- **Removes.** The only target-OS `cfg` in shared code (D49), and one no-op item.
- **Risk.** `tests/no_bridge.rs` reads `build_content` and what it calls. A drag handler there should pass (it isn't a bridge), but this is unchecked.
- **Test.** `cargo test` (`no_bridge`); the Linux drop scenarios (D97, D144) unchanged.

### WR-P6. Small redundancies (no output change)
- **Full screen:** drop LC38's `enables_fullscreen() != on` (parity with macOS). Drop `document.fullscreenElement &&` from both exit scripts (LC40, KC29).
- **Names:** WC33's `.min(stem.len())`; WL2 as `floor_char_boundary` (check the Mac's toolchain); WC9 as an `Option` under the two `cfg`s.
- **Downloads:** LC46, decide by `asked.remove(&id)` alone (behaviour changes only in the race where a download fails for another reason after Cancel: it shows Cancelled, as the user asked). KC41, a paused state of its own. KC52, drop the self-test. LC49/KC55, one `plain_encoding(Option<&str>) -> bool` in `mod.md`.
- **Observer:** KC26, drop the weak reference and its `else`.
- **Test.** `cargo test` (the `fitted`/`numbered` unit tests); on Linux the `downloads` and `fullscreen-focus` scenarios unchanged; macOS by the Human.

### WR-P7. `CAN_CANCEL` is true everywhere (small; touches `ui.md`)
- **Change.** `CAN_CANCEL` is `true` on both systems, and WebView2 can cancel too (wry-study §2, Downloads). Delete it and `ui::DownloadsState::cancel` / `state`'s `cancel` parameter (ui.md:1708, 1778).
- **Removes.** One constant per platform, one field, one parameter.
- **Risk.** None found. `CAN_PAUSE` stays (Linux can't pause, D101).
- **Test.** The `ui.md` downloads-state unit tests change their expectations; the `downloads` scenario is unchanged.

WC26 (the last `directly_in`) is left to the Human: unreachable by reading, but it is the guarantee the prose states.

### Questions for the Human, not proposals
- **Q1 (D154 × D101, macOS).** After any flip of the switch, a paused or interrupted download can't be resumed: its view is gone (KC47). Resume stays offered and does nothing. Options: accept and document; show such rows as failed at a flip; resume through another living content view (that changes which site-data store the download continues in, D46).
- **Q2 (D20).** mod.md:657–660: a navigation WebKit reports with no request or URL is allowed by WebKit's default without `judge`. It is recorded, not decided.
- **Q3 (docs).** linux.md:963–968 says what the page cache used to be turned off for (a changelog sentence in a snapshot). mod.md:64–78's item list omits `watch_drops`.

