# M4 code review, part 2: ui and the bar, main, the wrappers (at m4/merge d41f8af)

Part 1 is claude/reviews/M4-code-review-part1.md. Same format: every loop and conditional, then proposals. Nothing was changed or run; verdicts are by reading.

# Review: the UI module, the bar and the launcher (after M4)

Reviewer pass, truth-seeking. No edits, no commits. Everything below is a
claim for the Human to rule on; each says what it rests on.

Sources read (all at `d41f8af`, `git show d41f8af:<path>`):
- `src/ui.md` (2,316 lines), every line.
- `assets/chrome/index.html` (the bar, 297 lines), every line.
- `assets/launcher/launcher.html` (49 lines), every line.
- For reference: `src/ui.tests.md` (the bar-state, trust, downloads, navigator-fixture and typed-input tests); `src/main.md` where it calls `ui` (`open`, `open_page`, `take_born`, `push_bar`, `focused_view`, `handle_chrome`, `user_address`, `drag_divider`); `src/viewer.md` `check`; the download `follow` functions in `src/wrapper/linux.md` and `src/wrapper/macos.md`.
- `/home/claude/WHY.md` D7, D8, D9, D14, D31, D35, D38, D39, D42, D44, D54, D57, D58, D79 (by reference), D86, D90, D101, D104, D106, D111, D118, D121, D123, D126, D130, D131, D141, D143, D144, D147, D154.

Verdict key: **needed** (the purpose needs it and nothing simpler gives about the same output); **could be simpler**; **remove**. Justification: **Dnn**, **engine** (a WebKit or wry fact), **OS**, **serde/url/Rust** (a library or language fact the code must meet), or **none**.

Per-page-trust leftovers (D154): `ui.md` has none. The only `trust` code is `ChromeMessage::ToggleTrust {}` (no fields), `ChromeState.trusted: bool`, and `Ui::bar`'s `trusted` parameter; the `Clock` reads only the wall clock. One leftover is in the bar's script (BC12).

---

## 1. `src/ui.md`

### 1a. Loops (29)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| UL1 | ui.md:240–246 | highest valid id, so new ids never repeat | needed | D79, B12 |
| UL2 | ui.md:274 | find a page by id | needed | ids (ui.md:80–85) |
| UL3 | ui.md:279 | the shown row's page ids (≤2) | needed (trivial) | D37 |
| UL4 | ui.md:409–413 | each further dropped URL gets its own row | needed | D143 |
| UL5 | ui.md:551 | the id's digits are all digits | needed | D79 |
| UL6 | ui.md:570 | a row's place by id | needed | ids |
| UL7 | ui.md:574 | the row holding a page | needed | ids |
| UL8 | ui.md:621 | cut the title to 200 characters | needed | bound on page data (ui.md:82) |
| UL9 | ui.md:632 | find a page by id, mutably | needed | ids |
| UL10 | ui.md:683 | whitespace inside typed text | needed | not an address (Familiarity) |
| UL11 | ui.md:710 | three refused schemes on a page's drag | needed | D147 |
| UL12 | ui.md:752 | `AT_SCHEMES` membership | needed (see UC40) | Familiarity |
| UL13 | ui.md:755 | scheme characters | needed | url (scheme syntax) |
| UL14 | ui.md:782–783 | split host into labels; any malformed label | needed | Familiarity |
| UL15 | ui.md:787 | IPv4 typed as four numbers | needed | url (it reads `42` as an IPv4) |
| UL16 | ui.md:792 | some letter in a multi-label name | needed | url (same) |
| UL17 | ui.md:885 | find the parsed host in the URL's text | needed | D35, D8 |
| UL18 | ui.md:1285 | every pane id has the id form | needed (see UC65) | D7 |
| UL19 | ui.md:1512 | the split's identity (row + shown pages) | needed | D39 |
| UL20 | ui.md:1614–1625 | every row to the pane | needed | D37 |
| UL21 | ui.md:1737 | is this download already listed? | **remove** (with UC81) | none: both wrappers number downloads from a counter |
| UL22 | ui.md:1744 | find the download, not ended | needed | D101, D128 |
| UL23 | ui.md:1792 | download id digits | needed | D7 |
| UL24 | ui.md:1809 | NUL in a file name | needed | D123 |
| UL25 | ui.md:1810 | separator in a file name | needed | D123 |
| UL26 | ui.md:2013, 2027, 2109 | every id read is valid and once | needed | D31, D44, D79 |
| UL27 | ui.md:2019–2026 | version-1 entries to rows | needed | D44 ("version-1 files are read") |
| UL28 | ui.md:2029–2031 | version-1 rows get fresh ids | needed | D44 |
| UL29 | ui.md:180, 184 | `pages`, `ids` (chains of ≤3) | needed | one place for "both halves" |

No loop could be replaced by something loop-free with about the same output. One loop (UL21) guards a case our own wrappers never produce.

### 1b. Conditionals (104 rows)

**Pages, rows, the navigator**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| UC1 | ui.md:150 | launcher = web page with no address | needed | D118 |
| UC2 | ui.md:167 | omit `right` when single | needed | D44 |
| UC3 | ui.md:243 | count only valid ids | needed: version-1 rows reach `from_rows` with row id `""` (ui.md:2024), and `id[1..]` would panic | D44, D79 |
| UC4 | ui.md:244 | `parse::<u64>().ok()` | needed (never `None` after UC3; trivial) | Rust |
| UC5 | ui.md:246 | no ids: start at 1 | needed | ids |
| UC6 | ui.md:268 | no focus: no page | needed | D54 |
| UC7 | ui.md:278 | selected row's index | needed (trivial; `focus_at` would do the same) | D54 |
| UC8 | ui.md:294–297 | select only a known row | needed | ui.md:85 |
| UC9 | ui.md:302 | click with nothing selected | needed | D54 |
| UC10 | ui.md:335–341 | Terminal only from the launcher | needed | D118 |
| UC11 | ui.md:345 | typed with nothing selected: new row | needed | D54, D42 |
| UC12 | ui.md:403 | drop with no URL | needed | D143 |
| UC13 | ui.md:404–407 | drop only on the launcher | needed | D143, D144 |
| UC14 | ui.md:427 | move an unknown row | needed | ui.md:85 |
| UC15 | ui.md:429 | clamp the place | needed | D40 |
| UC16 | ui.md:449 | pair unknown page/row | needed | ui.md:85 |
| UC17 | ui.md:450 | refuse same row, into a pair, across folders | needed | D40, G15 |
| UC18 | ui.md:455 | target shifts up if the old row went before it | needed | Rust (indices) |
| UC19 | ui.md:456–459 | which side the page goes | needed | D40 |
| UC20 | ui.md:460 | selection follows the pairing | needed | D38, D40 |
| UC21 | ui.md:468 | unpair unknown row | needed | ui.md:85 |
| UC22 | ui.md:469 | unpair a single row | needed | D40 |
| UC23 | ui.md:487 | close unknown page | needed | ui.md:85 |
| UC24 | ui.md:495–499 | take right / take left of a pair / remove a single row | needed | D41 |
| UC25 | ui.md:517 | selected row gone: nothing selected | needed | D41, D54 |
| UC26 | ui.md:518 | single row focused Left | needed | D38 |
| UC27 | ui.md:523 | no selection: no focus | needed | D54 |
| UC28 | ui.md:534–537 | `half` | needed | D38 |
| UC29 | ui.md:550–551 | id form: `e`, 1–9 digits, no leading zero (4 terms) | needed | D79, D44 |
| UC30 | ui.md:578 | is this row selected | needed | D40 |
| UC31 | ui.md:612 | URL kept only if non-empty, ≤ 8 KiB, changed | needed | bound; launcher invariant (UC1); pane refresh |
| UC32 | ui.md:623 | title kept only if non-empty, changed | needed | bound; pane refresh |

**The address field**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| UC33 | ui.md:683 | empty, or whitespace inside | needed | Familiarity (no search, v1) |
| UC34 | ui.md:686 | with a scheme: parse as is | needed | D20 (policy decides schemes) |
| UC35 | ui.md:689–690 | no parse / no host | needed | url |
| UC36 | ui.md:691 | looks like an address | needed | url (generous IPv4) |
| UC37 | ui.md:694 | local → `http://`, else `https://` | needed | D9 |
| UC38 | ui.md:710 | page drag may not hand `file:`/`data:`/`blob:` | needed | D147 |
| UC39 | ui.md:749 | no colon: no scheme | needed | url |
| UC40 | ui.md:750–752 | `user:pass@host` read as credentials, not as scheme `user:` (3 terms, a list of 9) | needed: without it `user:pass@host` parses as a non-special URL with no credentials, `viewer::check` allows it (viewer.md:82–96), and it goes to the engine with no notice; with it the user gets the Credentials notice. The list is the only way to tell `mailto:a@b.c` apart. Minor: `file` and `blob` look never decisive (`file://` is caught by the `//` term; a `blob:https://…` authority ends at its first `/`) | Familiarity, D20 |
| UC41 | ui.md:753–756 | scheme form, not followed by a digit | needed | Familiarity (`localhost:3000`) |
| UC42 | ui.md:783 | no empty label, none starting/ending `-` | needed | Familiarity |
| UC43 | ui.md:784 | bracketed IPv6 passes | **could be simpler** (P4): it says the same as the `Host::Ipv6` arm would | url |
| UC44 | ui.md:788 | `Host::Ipv6(_) => false`, "never true" (ui.md:775–776) | **could be simpler** (P4) | Rust (exhaustive match) |
| UC45 | ui.md:787, 790–792 | IPv4 four numbers; loopback, single label with port, multi-label with a letter | needed | D9 (intranet names with a port), Familiarity |
| UC46 | ui.md:810 | host after the last `@` | needed | D8 (lookalike credentials) |
| UC47 | ui.md:811–815 | bracketed host cut at `]` | **could be simpler** (P4): its result is used only for IPv6, which UC44 can decide alone | url |
| UC48 | ui.md:812, 814 | `split().next().unwrap_or("")` | needed (never taken; Rust) | Rust |
| UC49 | ui.md:858–860 | no parse / no host / host not in text: all de-emphasized | needed | D35, D8 (safe failure) |
| UC50 | ui.md:881–885 | no `://`; authority end; after `@`; host found | needed | D35, D8 |
| UC51 | ui.md:903 | trailing dot left out of the emphasis | needed | D35 |
| UC52 | ui.md:905–907 | name → registrable domain, else whole host | needed | D35 |

**The layout**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| UC53 | ui.md:1020–1021 | lay out at least the minimum | needed | OS (X11 min size is a hint) |
| UC54 | ui.md:1023 | pane width if open | needed | D14 |
| UC55 | ui.md:1025–1032 | none / single / split | needed | D37, D54 |
| UC56 | ui.md:1033 | pane rect only if open | needed | D14 |
| UC57 | ui.md:1061 | taller bar with downloads, at most half | needed | D104 |
| UC58 | ui.md:1112–1116 | too narrow: equal split; else clamp | needed | Rust (`u32::clamp` panics if min > max) |
| UC59 | ui.md:1136 | too narrow → 0.5; NaN → 0.5 | narrow half needed (Rust: `f64::clamp` panics if min > max); **NaN half could be simpler**: the wrapper's pointer x is never NaN, and a NaN ratio is already laid out by UC58 | Rust; NaN: none |
| UC60 | ui.md:1141 | clamp to what the minimums allow | needed | D39 |

**Messages**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| UC61 | ui.md:1189, 1214, 1233 | tag, kebab case, unknown fields refused | needed | D7, serde |
| UC62 | ui.md:1259, 1278, 1295 | `parse_within` first | needed | D7 |
| UC63 | ui.md:1261 | `navigate` dropped if > 8 KiB or blank | **remove** (P2): main's `user_address` already refuses input > `MAX_URL` (main.md:1662), `normalize_input` already refuses blank (ui.md:683), and the bar never sends blank (index.html:282) | none (a third copy) |
| UC64 | ui.md:1262–1266 | download message dropped unless its id is `d<n>` | **remove** (P3): main checks the same id again with `download_id` and does nothing on `None` (main.md:830, 835, 864) | none (a second copy) |
| UC65 | ui.md:1279–1285 | every pane id has the id form | needed (D7), though not decisive: an unknown id already changes nothing (ui.md:85). Human's call whether D7 asks for form checks where lookup already fails safe | D7 |
| UC66 | ui.md:1314, 1317, 1318 | size, JSON, object with a string `type` | needed | D7, serde (internally tagged enums accept arrays) |
| UC67 | ui.md:1418–1423 | refusal reason → sentence | needed (a table) | D20, D9 |

**The UI's state and the bar's state**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| UC68 | ui.md:1467 | pane opens if there is a notice | needed | D31 (it says so) |
| UC69 | ui.md:1513 | what's shown changed: split back to 50/50 | needed | D39 |
| UC70 | ui.md:1517–1521 | content by number shown | needed | D37 |
| UC71 | ui.md:1527 | a drag with no pair moves nothing | **could be simpler** (P6): main places the divider only for a pair, and a ratio set on a single row is reset by UC69 when a pair is shown | none |
| UC72 | ui.md:1531 | report whether it moved | needed | arrange only on change |
| UC73 | ui.md:1578–1579 | `terminal`, `nothing_shown` | needed | D42, D54 (the bar's hints) |
| UC74 | ui.md:1581 | `empty_page`: 5 terms over the bar page | **could be simpler** (P1): it re-derives `Page::is_launcher` from the view; its `requested` term is always true for every running web page | D118 |
| UC75 | ui.md:1593 | unchanged and no notice: not sent | needed (also keeps the bar from re-opening the launcher's field after Escape, index.html:255) | D57 (notices), D118 |
| UC76 | ui.md:1604–1610 | pane detail: Terminal / Local file / host / Empty / Empty | needed (the `Ok`-no-host and `Err` arms say the same; trivial) | D90 |
| UC77 | ui.md:1621 | row selected | needed | D37 |
| UC78 | ui.md:1623 | right page if any | needed | D37 |

**Downloads**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| UC79 | ui.md:1678 | which states are an end | needed | D101 |
| UC80 | ui.md:1736 | `Started` handled apart | **could be simpler** (P5): one `match` | none |
| UC81 | ui.md:1737 | a second `Started` for the same id | **remove** (P5): `follow` takes a fresh number every time on both systems (wrapper/linux.md:1295–1298, wrapper/macos.md:977–982) | none (our own wrapper) |
| UC82 | ui.md:1744 | unknown or ended: no change | needed: one place for late events from both wrappers (Linux guards finished-after-failed itself, wrapper/linux.md:1320; macOS progress is a KVO observer, wrapper/macos.md:1146, which I did not check stops at the end) | D101, D128 |
| UC83 | ui.md:1747 | `Started => {}` arm, unreachable | **could be simpler** (P5) | Rust (exhaustive) |
| UC84 | ui.md:1749 | path with no last part | needed (types; "never given") | Rust |
| UC85 | ui.md:1758 | did anything change | needed | push only on change |
| UC86 | ui.md:1791–1793 | download id form; `parse().ok()` (never fails at ≤19 digits) | needed | D7 |
| UC87 | ui.md:1806–1810 | plain file name (5 terms) | needed | D123 |

**The user's navigation**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| UC88 | ui.md:1880 | the user's mark, or the first commit | needed | D58 |
| UC89 | ui.md:1917–1920 | refuse once, the dropped address only | needed | D144 |
| UC90 | ui.md:1926 | standard form, or as is | needed | url |
| UC91 | ui.md:1942–1943 | before any commit; `about:blank` shows empty | needed (engine: a new view reports `about:blank` before its first load; my reading of the test at ui.tests.md:2986–2995, not checked in the engine). See BC13 | engine |
| UC92 | ui.md:1946 | engine URL only when same origin and not loading | needed | D8 (pushState) |

**The file and the clock**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| UC93 | ui.md:2004–2008 | version 1 / 2 / other | needed | D31, D44 |
| UC94 | ui.md:2004, 2012, 2013, 2018, 2027 | `?` on TOML and id errors | needed | D31 |
| UC95 | ui.md:2110 | bad or repeated id | needed | D31, ids |
| UC96 | ui.md:2134 | no room for a new row's ids | needed | D79, B12 |
| UC97 | ui.md:2186 | saving off: no folder | needed | D31 |
| UC98 | ui.md:2187–2191 | no file / unreadable / damaged / good | needed | D31 |
| UC99 | ui.md:2209–2221 | moved aside or not | needed | D31 |
| UC100 | ui.md:2246–2249 | saving off; text unchanged | needed | D31, D58 |
| UC101 | ui.md:2250–2259 | written or failed; failure notice once a run | needed | D57 (notices), D58 |
| UC102 | ui.md:2277 | remove the temporary file on failure | needed | OS |
| UC103 | ui.md:2285–2288 | `?` chain | needed | OS |
| UC104 | ui.md:2309, 2313 | clock before 1970 gives 0 | needed | OS (`SystemTime` can precede the epoch) |

`expect`s (ui.md:408, 524, 1987) are invariants, not choices; not counted.

---

## 2. `assets/chrome/index.html` (the bar) and `assets/launcher/launcher.html`

### 2a. Loops (4)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| BL1 | index.html:128–132 | binary search for the longest cut that fits | needed as built. A CSS-only version (`text-overflow` per run, `flex: none` on the domain) could cut the end; cutting `before` from its start needs `direction: rtl`, which moves the trailing `.` of `https://mail.` under bidi. Not worth changing | D35 (the domain is never cut) |
| BL2 | index.html:223 | each download | needed | D104 |
| BL3 | index.html:290 | `dragover`, `drop` ignored | needed (trivial) | D7 |
| LL1 | launcher.html:44 | the same, capture phase | needed (trivial) | D7, D118 |

### 2b. Conditionals (32 in the bar's script, 1 group in its stylesheet; the launcher has none)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| BC1 | index.html:118 | which hint: terminal / nothing shown / none | needed | D42, D54 |
| BC2 | index.html:119–121 | a hint replaces the address (3 ternaries, one rule) | needed | D42, D54 |
| BC3 | index.html:122 | nothing to fit: hint, field open, fits | needed | D35 |
| BC4 | index.html:125 | whole, or cut from start/end | needed | D35 |
| BC5 | index.html:131 | binary search step | needed | BL1 |
| BC6 | index.html:136 | cut `before` only if still too long | needed | D35 (order of cutting) |
| BC7 | index.html:142 | placeholder hint with nothing shown | needed | D54 |
| BC8 | index.html:144–145 | back/forward disabled | needed | engine (`can_go_back`) |
| BC9 | index.html:146 | reload disabled: `state.terminal \|\| (!url && !loading)` | **could be simpler** (P7): a terminal's state always has `url: ""` and `loading: false` (main passes `BarPage::default()` for anything not a web page, main.md:1941–1951), so the second half already covers it | none |
| BC10 | index.html:147, 150–151 | Stop or Reload label and icon | needed | Familiarity |
| BC11 | index.html:155, 158 | shield label and test name by the switch | needed | D154, D130 (filled/empty) |
| BC12 | index.html:153 | `state.trusted === true` | **remove** (P7): vestige of D121's greyed shield, when `trusted` could be `null` (ui.tests.md:3884–3888 says so). It is a `bool` now and the test asserts a JSON boolean | none since D154 |
| BC13 | index.html:164 | field opens empty for a terminal or `about:blank` | **could be simpler** (P7): the terminal half is redundant as BC9; the `about:blank` half is a second `about:blank` rule beside UC91, and they disagree after a commit: the display shows `about:blank`, the field opens empty | none (second copy of UC91) |
| BC14 | index.html:170 | deactivate when already closed | needed (harmless either way) | — |
| BC15 | index.html:177 | B / KB / MB | needed | D101 |
| BC16 | index.html:197 | a download's row made once | needed (a remade button loses the click) | engine (DOM) |
| BC17 | index.html:225 | set a property only if it differs | **could be simpler** (low, unverified): BC16 is what keeps the click; setting `hidden` or `title` to the same value is a no-op | none recorded |
| BC18 | index.html:226–227 | "Starting…" until named; no path, no title | needed | D101 |
| BC19 | index.html:228 | "x of y" when the total is known | needed | D101 |
| BC20 | index.html:229 | state label; paused shows progress | needed | D101 |
| BC21 | index.html:230 | Pause shown only while running, on macOS | **against the standing rule** (P8): buttons appear and disappear | rule of D121 |
| BC22 | index.html:231 | Resume shown only while paused, on macOS | **against the standing rule** (P8) | rule of D121 |
| BC23 | index.html:232 | Cancel shown only while running or paused | **against the standing rule** (P8) | rule of D121 |
| BC24 | index.html:233 | move a row only if out of place | needed | BC16 |
| BC25 | index.html:235 | "No downloads yet" | needed (text, not a button) | D104 |
| BC26 | index.html:248 | show a notice | needed for now; it shows inside the address field (index.html:61, 88), against "addresses belong in the address bar". D141 moves it, built in M5: scheduled, not new | D57, D141 |
| BC27 | index.html:255–256 | launcher opens the field; else close it unless typing | needed | D118 |
| BC28 | index.html:273 | Stop or Reload | needed | Familiarity |
| BC29 | index.html:277 | Enter or Space on the display | needed | `role="button"` keyboard |
| BC30 | index.html:279, 284 | Enter navigates, Escape closes | needed | Familiarity |
| BC31 | index.html:282 | blank input not sent | needed (keep this one; P2 removes Rust's copy) | Familiarity |
| BC32 | index.html:288 | blur closes the field, except on the launcher | needed | D118 |
| BCS | index.html:25–27, 35, 47–49, 55, 64 | `:hover:not(:disabled)`, `:disabled`, `[aria-expanded]` ×2, `[aria-pressed]`, `:focus`, `:last-child`, `[hidden]` | needed (standard state styling) | Familiarity |

### 2c. Not loops or conditionals, but against a standing rule

- **Colour.** The notice is amber: `--notice-bg: #fff4e5; --notice-text: #7a4a00` and dark `#3a2c12` / `#ffd59a` (index.html:10, 16). The address input's focus ring is blue: `border-color: #2457c5; box-shadow … rgba(36, 87, 197, 0.25)` (index.html:48). Everything else in the bar and the launcher is grey. D130 records "no colour" for the shield; the Human's standing rule is for the whole UI.
- **Timers (D57).** None in either page; no CSS transition or animation is left from D130's fade.
- **Engine.** Nothing in either page re-does the engine's job.

---

## 3. Proposals, ranked

Ranked by what they remove, then by risk. Each says whether the Human must rule.

### P1. The bar's `empty_page` is the navigator's `is_launcher`. Human to rule (small behaviour change).
- **Finding.** `empty_page` (ui.md:1581) is `!terminal && !nothing_shown && url empty && !loading && !requested`, computed from the view. But `requested` is always true for every running web page: `open` sends launchers to `open_launcher` (main.md:1340), so `open_page` is only ever called with a non-empty address and calls `load_user`, which sets it (main.md:1394–1396, 1687); born pages get `requested: true` (main.md:1636). So the five terms come down to "the focused page has no running web view and is neither a terminal nor nothing", which is the launcher, or a web page whose view couldn't be built or isn't running yet.
- **Change.** `empty_page: self.rows.focused_page().is_some_and(Page::is_launcher)`. Remove `BarPage.requested` (ui.md:1548), `PageView.requested` (main.md:387, 401) and its three assignments (main.md:1390, 1636, 1687), and `open_page`'s `if !url.is_empty()` (main.md:1394), which is then always true.
- **Removes.** Four terms of a conjunction, a field in two structs, three assignments, one conditional in main; one definition of "the launcher" instead of two.
- **Behaviour change.** A web page with an address whose view isn't running (couldn't be built, or between ending and reloading on a trust flip, D154) no longer opens the address field and takes the keyboard as if it were the launcher. I did not check whether `push_bar` can run in that gap.
- **Risk.** A page opened by script with an empty URL would be a launcher in the navigator (UC1) but run as a web page. I did not check whether wry ever gives `take_born` an empty URL (it may give `about:blank`). Worth one look before ruling.
- **Test.** `the_empty_page_is_a_web_page_with_no_address_yet` (ui.tests.md:2840) changes: r4 (a page with an address) with `BarPage::default()` is no longer the empty page; a launcher row is. The launcher integration scenarios (cursor in the field after New) should pass unchanged.

### P2. One place bounds and refuses a typed address. No output change in use.
- **Finding.** A typed address is checked three times for blank (index.html:282, ui.md:1261, ui.md:683) and twice for length (ui.md:1261, main.md:1662). Both length checks bound the **input**; neither bounds the URL kept. `typed` (ui.md:344–350) stores the normalized URL with no `MAX_URL` check, and normalizing can lengthen it (non-ASCII in a path is percent-encoded, up to three times the bytes; my reading of the url crate, not run). So ui.md:593's "a URL is kept to 8 KiB" doesn't hold for typed URLs (D86: the bound is on the wrong side).
- **Change.** Remove the `Navigate` arm of `parse` (ui.md:1261). In `user_address`, bound the normalized URL instead of the input (`.filter(|u| u.len() <= ui::MAX_URL)`), which covers typed and dropped alike.
- **Removes.** Two conditionals and a third copy of the blank check.
- **Risk.** A bar message with blank or oversized input would get "Not an address" instead of being dropped silently; the bar never sends either. The message itself is still held to 16 KiB.
- **Test.** The `parse` tests for an oversized or blank `navigate` move to a `user_address` test: an input that normalizes past 8 KiB is refused.

### P3. A download message's id is checked once. No output change.
- **Change.** Remove the download arm of `parse` (ui.md:1262–1266). Main's `download_id` at use (main.md:830, 835, 864) is the check, and it already does nothing on a bad id. (Or the other way round: keep `parse`'s and make the message carry the number; that is more code.)
- **Removes.** One match arm with three patterns and a guard.
- **Risk.** None found; the main.md prose at 811–812 ("the message was checked when parsed") changes.
- **Test.** The `parse` tests for bad download ids become `download_id` tests; a `cancel-download` with id `"x"` still cancels nothing (the downloads integration scenario).

### P4. IPv6 is decided by the host's type alone. No output change.
- **Finding.** `looks_like_host` accepts a typed host starting with `[` (UC43), and its `Host::Ipv6(_)` arm is "never true" (UC44). After a successful parse the two are the same fact: a typed host starts with `[` exactly when the parsed host is IPv6 (the `@` cut is the same in both, ui.md:798–805). `typed_host`'s bracket branch (UC47) exists only to compute labels and port for IPv6, which nothing then reads.
- **Change.** `match host { Host::Ipv6(_) => true, Host::Ipv4(_) => well_formed && …, Host::Domain(_) => well_formed && … }`; drop `typed_host.starts_with('[') ||`; drop `typed_host`'s `if`, keeping the `split(':')` branch.
- **Removes.** Two conditionals and an arm the prose has to explain away (ui.md:774–776).
- **Risk.** Low. My reading, not run.
- **Test.** `normalize_input("[::1]:3000")` (ui.tests.md:1456) and the other bracketed cases still pass; the mutation tests on `looks_like_host`, if any, lose a surviving mutant.

### P5. `DownloadList::apply` as one match, without the duplicate-start check. No output change.
- **Change.** `match event { Started => { insert at 0; true } other => { find not ended …; apply other } }`. Drop the "already listed" check (UL21, UC81): both wrappers take a fresh number for every download.
- **Removes.** One `if`, one loop, one unreachable arm (UC80, UC81, UC83).
- **Risk.** If a wrapper ever reports `Started` twice, the list shows it twice; today neither can.
- **Test.** `downloads_are_listed_newest_first_and_stay_as_they_ended` loses its "started once" line (ui.tests.md:3998); the rest passes.

### P6. Small redundancies in the layout. No output change in use.
Drop the NaN half of `ratio_at`'s guard (UC59; a NaN ratio is already laid out by `split_area`), and `drag_divider`'s "no pair" guard (UC71; with no pair there is no divider to drag, and a stray ratio is reset when a pair shows, UC69). Risk: none found; each was written for an input the wrapper doesn't give. Test: `ratio_at`'s NaN case and the "a single row has no divider" line (ui.tests.md:2802) change or go. Value: small.

### P7. The bar's script: one vestige, two redundancies, one second `about:blank` rule. No ruling needed for the first three; the Human's call for the last.
- Drop `=== true` (BC12), the vestige of D121's `null` shield.
- Drop `state.terminal ||` from reload's `disabled` (BC9) and from `activate` (BC13).
- `about:blank`: `ViewNavigator::shown` blanks it before a commit (UC91), and the bar blanks it again when the field opens (BC13), also after a commit, so the display and the open field disagree for a committed `about:blank`. One rule in one place: drop the bar's, so the field always opens with what it displays. Whether a committed `about:blank` should show at all is the Human's (follow the engine: WebKit reports it).
- Test: the bar's integration checks of the field; a page that navigates to `about:blank`, then a click on the field.

### P8. The downloads list's buttons appear and disappear. Human to rule.
- **Finding.** Each item's Pause, Resume and Cancel are hidden by state and by platform (BC21–BC23). The Human's rule recorded in D121 ("buttons in our interface don't appear and disappear") covers them as written; D121 itself was about the shield.
- **Options** (my reasoning): (A) keep; (B) disable instead of hide, by state; a control the platform never has (Pause and Resume on Linux) is simply never made, which is not appearing and disappearing; (C) B, with Pause and Resume as one button whose label changes, as Reload/Stop does (index.html:147).
- **Removes.** Under B, nothing; it changes `hidden` to `disabled`. Under C, one button per item.
- **Test.** The downloads scenario's checks for Cancel on a finished download change from "hidden" to "disabled".

### Not proposals, for the record
- **Colour** (2c): the amber notice and the blue focus ring. The notice moves in M5 (D141), so its colour may go with it; the focus ring is the Human's call under "no colour".
- **Version-1 files** (UL27, UL28, UC3, UC93) are kept by D44; if the Human drops reading them, UC3's filter becomes redundant with `check_ids`.
- **Pane ids** (UC65): form-checked though lookup already fails safe; D7's wording keeps it. Human's call.

---

## 4. What I did not check

- I ran nothing: no `cargo test`, no integration scenarios, no mutation run. Every "no output change" is my reading of the code.
- P1: whether `push_bar` can run while a selected web page has no running view (D154's flip, a view that failed), and whether wry ever gives a born page an empty URL.
- P2: the exact growth of a normalized URL in the `url` crate.
- UC82: whether macOS's progress observer can report after a download's end.
- UC91: that a new WebKit view reports `about:blank` before its first load, on both systems.
- `main.md` beyond the call sites named; `pane.html` (part 1 covered it); `terminal.html`.
- `WHAT.md`: not compared (stale on blocking and trust, as the brief says).

# Review: main (after M4), part 2 of the project-wide code review

Reviewer pass, truth-seeking. No edits, no commits. Everything below is a
claim for the Human to rule on; each says what it rests on.

Sources read:
- `d41f8af:src/main.md` (3,768 lines), all of it; `d41f8af:src/main.tests.md` (254 lines).
- To check "never false" and "engine" verdicts: `d41f8af:src/ui.md` (`is_launcher`, `focused_page`/`focus_at`, `shown`, `Ui::bar`, `BarPage`, `download_id` and `parse`, `Navigator::dropped`, `choose_terminal`), `d41f8af:src/wrapper/{mod,linux,macos}.md` (`build_launcher`, `ContentRules`/`RuleStore`/`OPENER_GOVERNS`, `fetch`, `load_content_rules_later`), `d41f8af:src/testlog.md` (the `event!` macro), `d41f8af:tests/integration/run.py` (scenario names and the kept-cap check).
- `/home/claude/WHY.md` D57, D59, D65, D86, D103, D108, D120, D137, D145, D147, D150, D153, D154.
- `git log -S` on `d41f8af` for the origin of three suspects (cited where used).

Line numbers are those of `main.md` at `d41f8af`.

Verdict key: **needed** (the purpose needs it, and nothing simpler gives about the same output); **could be simpler**; **remove**. Justification: **Dnn**; **engine** (a WebKit, wry or tao fact, with where it is recorded); **OS**; **test-only** (under `#[cfg(feature = "test-hooks")]`, or only reached through a hook or the test log, which a plain build compiles to `if false`: `testlog.md`, `event!`); **none**.

"Never false" below means: I traced every way the value can arise and found none that takes the other branch. Such a guard that only binds a value (`let Some(x) = … else`) is **needed** (the alternative is a panic); one that binds nothing and is never decisive is **remove**.

---

## 1. Loops (51)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| ML1 | main.md:650 | `announce`: run each registered check | needed | D108 |
| ML2 | main.md:1042 | which side of the shown row was clicked | needed | D38 |
| ML3 | main.md:1202 | each item dropped on the launcher | needed | D143, D147 |
| ML4 | main.md:1256 | each answer the terminal session gives | needed | the session returns a list (`viewer.md`) |
| ML5 | main.md:1296–1299 | stop the views of pages that are gone | needed | D41 |
| ML6 | main.md:1301 | open a view for each shown page without one | needed | D30 (views follow rows) |
| ML7 | main.md:1548 | split the test shell's command line | needed | test-only (`test_shell` is `None` in a plain build) |
| ML8 | main.md:1622 | give each born view its row | needed | D126 |
| ML9 | main.md:1737 | is the full-screen page shown | needed | D20 |
| ML10 | main.md:1747 | is the focused page shown | **remove** (goes with MC93) | none |
| ML11 | main.md:1748 | which page of a pair is dimmed | needed | D56 |
| ML12 | main.md:1799 | place every running view | needed | D30, D38 |
| ML13 | main.md:1803 | that view's place among the shown (≤ 2) | needed | D30 |
| ML14 | main.md:1889 | full screen on or off in each content view | needed | D20; engine (the setting is per view, `wrapper::allow_full_screen`) |
| ML15 | main.md:1755 | running ids for the `arrange` event | needed | test-only (log) |
| ML16 | main.md:2086–2090 | end every web page at a flip | needed | D154 |
| ML17 | main.md:2315 | each list's check from `checks.toml` | needed | D150 (the check outlives a relaunch) |
| ML18 | main.md:2324–2328 | write each list's check | needed | D150 |
| ML19 | main.md:2414 | delete every other set's folder of texts | needed: a failed `save_kept` (main.md:3038) advances the set number in memory only, so more than one leftover folder is possible | none named; follows from keeping texts per set (crash safety, D137) |
| ML20 | main.md:2495 | swap the new set into every living store | needed | D154 |
| ML21 | main.md:2539 | which lists are due | needed | D150 |
| ML22 | main.md:2541 | names for the `blocklist-update` event | needed | test-only (log) |
| ML23 | main.md:2567–2582 | header lines, then the `Expires:` words | needed | D150 ("taking the stated value as it is") |
| ML24 | main.md:2633 | each list Asked or NotAsked (`due.contains`, nested) | needed | D153 (one round holds every list's answer) |
| ML25 | main.md:2636 | ask about each due list | needed | D103 |
| ML26 | main.md:2707 | has every asked list answered | needed | D103 |
| ML27 | main.md:2746–2753 | collect the failures | needed | D103 (reported) |
| ML28 | main.md:2754 | did any list change | needed | D103 |
| ML29 | main.md:2770 | the helper's file for each list | needed | D103 (the other's text in force) |
| ML30 | main.md:2865, 2869 | read the helper's output, capped; drain the rest | needed | OS (a full pipe blocks the helper) |
| ML31 | main.md:2872–2874 | `waitid` again after `EINTR` | needed | OS (`EINTR`); not a timer or poll: each try blocks |
| ML32 | main.md:2932 | delete each downloaded list | needed | D137 (a failed set's files mustn't be read later) |
| ML33 | main.md:3069 | merge new checks over old | needed | D150 |
| ML34 | main.md:3072 | move or copy each list's text into the new folder | needed | D103 |
| ML35 | main.md:3159 | read each list file in the helper | needed | D137 |
| ML36 | main.md:3183 | `&String` to `&str` for the converter | needed (trivial; the converter's signature) | none needed |
| ML37 | main.md:3214, 3227, 3242 | does any list hold the hook's mark (×3) | needed | test-only |
| ML38 | main.md:3228 | park forever (the hang hook) | needed | test-only; `park` can wake spuriously, so the loop |
| ML39 | main.md:3318 | run each due script step | needed | test-only (D59 allows its clock) |
| ML40 | main.md:3326 | earliest deadline | needed | test-only |
| ML41 | main.md:3393 | split due and later steps | needed | test-only |
| ML42 | main.md:3399 | next step's time | needed | test-only |
| ML43 | main.md:3449 | every list index for `blocklists-fetch` | needed | test-only |
| ML44 | main.md:3480 | each line of the steps FIFO | needed | test-only |
| ML45 | main.md:3524 | JS: each element (`log_rects`) | needed | test-only |
| ML46 | main.md:3545 | JS: each element (`RECTS`) | needed | test-only |
| ML47 | main.md:3579 | each shown launcher to ask | needed | test-only |
| ML48 | main.md:3591 | ask each view | needed | test-only |
| ML49 | main.md:3596 | shift each element into window coordinates | needed | test-only |
| ML50 | main.md:3680 | register a test check per name | needed | test-only (in a plain build it runs over `""`, filtered out) |
| ML51 | main.md:3758 | cookie names per view | needed | test-only |

No loop could be replaced by something loop-free with about the same output. One (ML10) goes with a conditional that is never decisive. The loops over `LIST_NAMES` run over two items; ML24–ML28 make three passes where one would do, but each says one thing, and merging them would not remove a conditional.

---

## 2. Conditionals (236 rows)

Pure dispatch tables (one arm per message or event, each calling a handler) are one row. `testlog::event!` is itself an `if testlog::enabled()` (testlog.md), not counted per call.

### 2a. The program, events, state, starting (main.md:133–691)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| MC1 | main.md:134 | started as the compile helper | needed | D137 |
| MC2 | main.md:152 | the hooks said exit | needed; never true in a plain build (`Hooks::pass` is always `Wait`, main.md:3356) | test-only path |
| MC3 | main.md:155 | a wake goes to the lifecycle, not `handle_event` | needed | D108 |
| MC4 | main.md:157 | the event ended the browser | needed | none needed (the loop's exit) |
| MC5 | main.md:349–363 | `gen` / `view` by kind (2 matches) | needed | enum dispatch |
| MC6 | main.md:366–373 | the launcher gives the keyboard to the bar | needed | D118 |
| MC7 | main.md:374 | a terminal is also told to focus xterm | **could be simpler**: fold into MC6 as a third arm (one match, no `if let`) | engine (the page having the keyboard doesn't put it in the terminal, main.md:340–343) |
| MC8 | main.md:479 | log a damaged navigator file | needed | test-only (log) |
| MC9 | main.md:482 | the notice, if the file was set aside | needed | the navigator file's design (`ui.md`) |
| MC10 | main.md:541 | `UB_DATA_DIR` | needed | D59 ("a real setting") |
| MC11 | main.md:544 | no platform data folder: use `.` | needed (some answer is), but **the fallback is no decision's** | none: OS (`dirs::data_dir` is `None` without a home); `.` is a guess. Human may rule (exit as at main.md:587, or keep) |
| MC12 | main.md:561–565 | `site-data` missing / a folder / anything else | needed | D65 |
| MC13 | main.md:566–569 | deleted, or reported | needed | D65 |
| MC14 | main.md:579–589 | the guard's rules compiled, or exit | needed | D60 |
| MC15 | main.md:675–678 | trigger to its name | **could be simpler**: the same match is at main.md:3682; one `Trigger::name` | none needed |

### 2b. The event loop and the bar's and pane's messages (main.md:714–1131)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| MC16 | main.md:715–738 | dispatch by event | needed | — |
| MC17 | main.md:732 | live steps | needed | test-only |
| MC18 | main.md:734 | a view's event only if its view is current | needed | engine: events from a dropped view may still be queued (main.md:190–196) |
| MC19 | main.md:743 | the page has a view with the key's generation | needed | as MC18 |
| MC20 | main.md:744 | log a stale event | needed | test-only (log) |
| MC21 | main.md:763 | layout logging | needed | test-only |
| MC22 | main.md:770–772 | no bounds for a view in WebKit's own full-screen window | needed | engine (macOS, `wrapper/macos.md`); test-only (log) |
| MC23 | main.md:791 | the view's bounds | needed | test-only (log); wry never errs here (main.md:198–204) |
| MC24 | main.md:819–845 | dispatch the bar's messages | needed | — |
| MC25 | main.md:830 | Pause: the id's number | **could be simpler**: never false: `ui::parse` already drops a Pause, Resume or Cancel whose id fails `download_id` (ui.md:1262–1263) | none (re-checks someone else's check) |
| MC26 | main.md:836 | Resume: the same | **could be simpler**, as MC25 | none |
| MC27 | main.md:864 | Cancel: the same | needed as long as the `download-cancel` test step (main.md:3445) passes raw text; never false for the bar's message | as MC25 |
| MC28 | main.md:852 | push the pane only when it opens | **could be simpler (unchecked)**: the pane is pushed on every change while closed too (`apply`, `committed`, `Title`, `save`), and `PaneState` has no open flag, so the push on opening resends the same state, unless a hidden pane runs no script, which nothing records | none |
| MC29 | main.md:879 | push the downloads only if the list changed | needed | the list's own answer (`ui.md`) |
| MC30 | main.md:898–904 | a typed address the policy refuses goes no further | needed | D7/D60 policy; "an address the policy refuses never reaches a page" |
| MC31 | main.md:906 | a web page with a view loads it, anything else gets a new view | needed | D42, D118 |
| MC32 | main.md:928 | Back/Forward/Reload with no web page focused | needed | the bar's message carries no page; only the navigator knows |
| MC33 | main.md:934 | Stop, the same | needed | as MC32 |
| MC34 | main.md:958 | every pane message but Ready clears the notices | needed | the user acting (main.md:947–951) |
| MC35 | main.md:962–977 | dispatch the pane's messages | needed | — |
| MC36 | main.md:978 | apply only a change | needed. Note: an action that changes nothing clears the pane's notice in `ui` (MC34) but doesn't push it; whether the pane hides it itself I didn't check | the navigator's answer |
| MC37 | main.md:999–1023 | dispatch a view's events | needed | — |
| MC38 | main.md:1014 | push the pane only if the title changed | needed | the navigator's answer |
| MC39 | main.md:1019 | a refusal shows only for the focused page | needed | the bar shows the focused page |
| MC40 | main.md:1042–1046 | left / right / not shown | needed (the `None` arm: a click queued before the row changed) | D38 |
| MC41 | main.md:1055 | a shell that ended in an error says so | needed | D41, D53 |
| MC42 | main.md:1066 | close only a known page | needed | the navigator's answer |
| MC43 | main.md:1093 | commit or finish | needed | D58, D150 |
| MC44 | main.md:1104 | save on the user's commit | needed | D58 |
| MC45 | main.md:1107 | push the pane if the address changed | needed | the navigator's answer |
| MC46 | main.md:1126 | only a web page has an address | needed (binds; never false: `UrlChanged` and a finish come only from content views) | — |
| MC47 | main.md:1128 | no address before the first commit; push only on change | needed | engine (`wrapper::current_url` is empty before the first commit; saving it would erase the page's address) |

### 2c. Launcher, drops, terminal (main.md:1151–1271)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| MC48 | main.md:1152 | the view is a launcher | needed (binds `l`; never false: only a launcher's view sends its messages, with its key, and `is_current` passed) | — |
| MC49 | main.md:1153–1165 | Ready or Terminal | needed | D118 |
| MC50 | main.md:1160 | the navigator accepts the choice | needed | the navigator's own refusal (ui.md:334–341) |
| MC51 | main.md:1196–1198 | drops only on a launcher | **remove**: never decisive. Only `build_launcher` gives a view the `Dropped` sender (wrapper/mod.md:469–477), with that view's key; `is_current` has confirmed the key is the running view, which `open_launcher` inserted as `Running::Launcher`. `Navigator::dropped` refuses a non-launcher anyway (ui.md:404–407) | none (a second copy of two others' checks) |
| MC52 | main.md:1203 | a `file:`/`data:`/`blob:` dragged from a page | needed | D147 |
| MC53 | main.md:1204–1208 | refuse it, log, next | needed | D147 |
| MC54 | main.md:1206, 1212 | keep only the first notice (×2) | needed | prose rule (main.md:1189–1190) |
| MC55 | main.md:1209–1214 | an address, or why not | needed | D143 |
| MC56 | main.md:1216 | something was left to open | needed | the navigator's answer |
| MC57 | main.md:1220 | say why something was left out | needed | D143 |
| MC58 | main.md:1245–1253 | log the terminal's messages | needed | test-only (log) |
| MC59 | main.md:1254 | is the terminal focused | needed | the paste check needs it (`viewer.md`) |
| MC60 | main.md:1255 | the view is a terminal | needed (binds; never false, as MC48) | — |
| MC61 | main.md:1257–1261 | log the paste answers | needed | test-only (log) |
| MC62 | main.md:1267 | the view is a terminal | needed (binds; never false) | — |
| MC63 | main.md:1268 | the session has something to show | needed | the session's answer |

### 2d. Applying, opening, new pages, loading (main.md:1295–1690)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| MC64 | main.md:1296 | the page is gone | needed | D41 |
| MC65 | main.md:1302 | shown, no view, and it failed to open | needed | — |
| MC66 | main.md:1309 | the failure notice | needed | — |
| MC67 | main.md:1314 | log `entry-stopped` except for a launcher | needed | test-only (log); D118's prose |
| MC68 | main.md:1317 | the stopped page was full screen | needed | D20 (B30) |
| MC69 | main.md:1336 | the page exists | needed (binds; never false: `apply` passes shown ids) | — |
| MC70 | main.md:1339–1343 | launcher / web page / terminal | needed | D118 |
| MC71 | main.md:1381 | the content view was built | needed | D60 (no view without the guard) |
| MC72 | main.md:1394 | load only if the page has an address | **remove**: never false since D118 (51bb463): `open` sends a web page with no address to `open_launcher` (MC70; `is_launcher` is `Kind::Page && url.is_empty()`, ui.md:149), so `open_page` always gets one. See P2 | none (vestige of the empty content page before the launcher) |
| MC73 | main.md:1417–1423 | `build_content_view` failed | needed | — |
| MC74 | main.md:1426 | the guard's rules didn't apply | needed | D60 |
| MC75 | main.md:1430–1436 | no rule store for the view | needed | engine (`rule_store` fails without a user content manager, wrapper/linux.md:704) |
| MC76 | main.md:1471 | full screen only for `may_full_screen`'s page | needed | D20 |
| MC77 | main.md:1493–1499 | the launcher view failed | needed | — |
| MC78 | main.md:1524–1530 | the terminal view failed | needed | — |
| MC79 | main.md:1548 | a test shell named | needed | test-only |
| MC80 | main.md:1556–1564 | the shell started, or ends its terminal | needed | D41 |
| MC81 | main.md:1593–1596 | the new page's view failed: deny | needed | D126 |
| MC82 | main.md:1623–1627 | the opener has gone: drop the born view | needed | D126 |
| MC83 | main.md:1662 | not longer than a URL may be | needed for drops (typed text is already capped by `ui::parse`, main.md:1654–1656) | — |
| MC84 | main.md:1662 | it is an address | needed | — |
| MC85 | main.md:1664 | the policy refuses it | needed | the request policy (`viewer.md`) |
| MC86 | main.md:1685 | the page has a web view | needed (binds; never false: callers checked or just inserted it) | — |
| MC87 | main.md:1705 | the focused page's id | needed | — |
| MC88 | main.md:1709–1712 | focused, running, and a web page | needed | — |

### 2e. Arranging, full screen, telling the bar and the pane, saving, trust (main.md:1736–2091)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| MC89 | main.md:1737 | a shown page is full screen in the main window | needed | D20; engine (`FULL_SCREEN_OWN_WINDOW`: macOS moves it to a window of its own) |
| MC90 | main.md:1737 | (the same filter) the page is shown | needed (a row selected while a page is full screen) | D20 |
| MC91 | main.md:1748 | in a pair, the unfocused page is dimmed | needed | D56 |
| MC92 | main.md:1749–1750 | dimmed place / id | needed | plumbing of MC91 |
| MC93 | main.md:1747 | the focused page is shown | **remove**: never decisive. `focused_page` is a page of the selected row (ui.md:267–271, 522–525) and `shown` is the selected row's pages (ui.md:277–280) | none |
| MC94 | main.md:1759–1760 | a focused view, not in WebKit's own full-screen window | needed | engine (macOS: WebKit holds the view; asked now, D86's full-screen case) |
| MC95 | main.md:1787–1795 | the pane placed or hidden | needed | — |
| MC96 | main.md:1800 | skip a view WebKit holds in its own window | needed | engine (macOS) |
| MC97 | main.md:1803–1806 | in its place, or off-screen left | needed | D30 |
| MC98 | main.md:1807 | only the focused view takes the keyboard | needed | D38 |
| MC99 | main.md:1841 | rearrange only if the split moved | needed | D39 |
| MC100 | main.md:1883 | the full-screen page's view | needed (binds; never false: `stop` clears `full_screen` with the view) | — |
| MC101 | main.md:1890 | only web pages have full screen | needed | D20 |
| MC102 | main.md:1891 | on for the focused page and the one full screen now | needed | D20; engine (turning it off there keeps the page from leaving, main.md:1865–1866) |
| MC103 | main.md:1909–1921 | entered or left | needed | D20 |
| MC104 | main.md:1915 | leaving clears only the page recorded | needed (on macOS a second page can enter while the first is in WebKit's window, MC102; then the first's `Left` mustn't clear it). Unchecked in the suite | D20 |
| MC105 | main.md:1941 | the focused web page's state, if any | needed | — |
| MC106 | main.md:1951 | the UI says the state is unchanged | needed | the UI's answer (ui.md, `Ui::bar`) |
| MC107 | main.md:1954 | the state didn't serialize | **could be simpler**: `serde_json::to_string` of a derived struct of strings and bools can't fail; `.expect`, as main.md:3169 and 3191 do. Today a failure would leave `bar_seq` and `last_bar` advanced for a state never sent | none |
| MC108 | main.md:1960 | `trusted` / `untrusted` | needed | test-only (log) |
| MC109 | main.md:1980–1981 | a callback for `bar-updated` | needed | test-only (D59) |
| MC110 | main.md:2000 | the downloads' state serialized | **could be simpler**, as MC107 | none |
| MC111 | main.md:2015 | the pane's state serialized | **could be simpler**, as MC107 | none |
| MC112 | main.md:2036–2047 | unchanged / written / failed | needed | D58 |
| MC113 | main.md:2042 | the first failure's notice | needed | the file's answer (`ui.md`) |
| MC114 | main.md:2087 | only web pages end at a flip | needed | D154 ("our own views are unchanged") |

`toggle_trust` itself (main.md:2081–2092) has no other conditional, and `take_born` before the stop is needed by D154: a born view was made with the old switch. I found **no conditional left over from per-page trust** (D107, D149, D151) in main: no hold, no grey, no trust per page or per commit, no trust in `ViewNavigator` or `PageView`. Every remaining use of the switch is `Maker::blocking` (MC126), `refresh_blocking`'s early return (MC132), the bar's shield (main.md:1951) and its log (MC108).

### 2f. Block lists (main.md:2310–3098)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| MC115 | main.md:2311–2314 | `checks.toml` missing or unreadable: no checks | needed | D150 (download afresh) |
| MC116 | main.md:2315 | a check counts only with its text | needed | D103 (compile with the other's text) |
| MC117 | main.md:2327 | write only lists with a check | needed | — |
| MC118 | main.md:2347–2350 | `UB_TEST_LIST_BASE` | needed | test-only |
| MC119 | main.md:2376 | `installed.toml` readable | needed | — |
| MC120 | main.md:2377 | the record's rule count ≤ `MAX_RULES` | **remove** (P3) | none: added by T10 review 1 (cdabb39, "the kept set's cap"); no decision asks for it |
| MC121 | main.md:2378–2380 | report a record over the cap | **remove** (P3) | none |
| MC122 | main.md:2381–2390 | the kept set loads, or not | needed | D120 B |
| MC123 | main.md:2391–2394 | checks only with a set in force | needed | D150 |
| MC124 | main.md:2413 | the folder is readable | needed (none at a first launch) | — |
| MC125 | main.md:2416 | a `lists-` folder other than the kept set's | needed | as ML19 |
| MC126 | main.md:2432 | trusted views get no lists | needed | D154 |
| MC127 | main.md:2464 | the opener's store governs | needed | engine: WebKitGTK governs a related view by its opener's manager (wrapper/linux.md:661–670, scenarios `blocklists-popups`, `blocklists-orphan-popups`); `false` on macOS |
| MC128 | main.md:2465 | the opener's store is still alive | needed | — |
| MC129 | main.md:2466 | return the opener's store | needed | as MC127 |
| MC130 | main.md:2469 | the view's own manager (`?`) | needed | engine (MC75) |
| MC131 | main.md:2471 | add the lists only if there are any | needed | D103 (none before the first set), D154 (none while trusted) |
| MC132 | main.md:2494 | no swap while trusted | needed (its other case, no set at all, is never decisive: the only caller has just set one) | D154 |
| MC133 | main.md:2496 | drop a store no view holds | needed | — |
| MC134 | main.md:2498 | the store already has the new set | **remove**: never decisive. `refresh_blocking` has one caller (main.md:3044), right after `installed` is set to a new `Rc` (3041), with no store made in between; each store is in `stores` once (pushed only when made, main.md:2475; an opener's store is returned without a push) | none |
| MC135 | main.md:2500 | take the old set off, if the store had one | needed | D154 (a view made before the first set has none) |
| MC136 | main.md:2539 | due by `list_due` | needed | D150 |
| MC137 | main.md:2542 | `asked` empty if nothing was asked | needed | test-only (log) |
| MC138 | main.md:2553–2556 | expired, or no readable expiry: due | needed | D150 |
| MC139 | main.md:2569 | header lines only | needed | D150 (tested: `a_lists_expiry_is_read_from_its_header_as_stated`) |
| MC140 | main.md:2571 | a `! key: value` line (`?` ×2) | needed | D150 |
| MC141 | main.md:2572 | the key is `Expires` | needed | D150 |
| MC142 | main.md:2576 | a number (`?` ×2) | needed | D150 |
| MC143 | main.md:2577–2581 | day(s) / hour(s) / anything else | needed | D150 (EasyList's units, as stated) |
| MC144 | main.md:2578–2579 | `checked_mul` | needed | a header can't overflow the expiry |
| MC145 | main.md:2608 | `UB_TEST_LISTS_CLOCK` | needed | test-only |
| MC146 | main.md:2627 | nothing due, or a round under way | needed | D153 |
| MC147 | main.md:2633 | Asked or NotAsked | needed | D153 |
| MC148 | main.md:2637 | validators if a text is in force | needed | D103 (conditional request) |
| MC149 | main.md:2653–2657 | dispatch the lists' events | needed | — |
| MC150 | main.md:2677 | `fetch != self.lists.fetch` | **remove** (P1): never decisive under D153 | none: vestige of the restart D153 replaced ("kill a hung helper at the next fetch", cdabb39) |
| MC151 | main.md:2677 | `!matches!(stage, Downloading)` | **remove** (P1): never decisive; MC155 is the one check needed | as MC150 |
| MC152 | main.md:2681–2700 | failed / 304 / changed | needed | D103 |
| MC153 | main.md:2683–2689 | a 304 for a list with no text in force | needed: only a server answering 304 to an unconditional request reaches it (external input) | D120 B (use only what is whole) |
| MC154 | main.md:2701 | a 304 restarts the expiry, kept at once | needed | D150 |
| MC155 | main.md:2705 | the round is downloading | needed (binds; with P1 it is the one guard) | D153 |
| MC156 | main.md:2707 | every asked list has answered | needed | D103 |
| MC157 | main.md:2722 | a set in force to write the checks beside | needed (binds; never false: a 304 is used only with a check, which only a kept set gives) | — |
| MC158 | main.md:2723 | the checks couldn't be written | needed | reported (D86's rule: no result dropped without a reason) |
| MC159 | main.md:2749–2752 | the failures | needed | D103 |
| MC160 | main.md:2754 | nothing changed: no compile | needed | D103 |
| MC161 | main.md:2755 | nothing failed either: end quietly | needed | — |
| MC162 | main.md:2762 | report failures beside a change | needed | D103 |
| MC163 | main.md:2771–2783 | changed / text in force / neither | needed | D103 |
| MC164 | main.md:2774, 2782 | keep the first error (`and_then`, `and`) | needed | — |
| MC165 | main.md:2785–2791 | written: start the helper, or kept | needed | D120 B |
| MC166 | main.md:2813 | the next set's number | needed | crash safety (`set_id`) |
| MC167 | main.md:2815 | the program's own path | needed | D137 |
| MC168 | main.md:2825–2831 | the helper started | needed | D137 |
| MC169 | main.md:2864 | the helper's stdout | **could be simpler**: never false (`Stdio::piped()`, main.md:2822); `.expect` | none |
| MC170 | main.md:2866 | output unreadable or over the cap | needed | D137 (a misbehaving helper) |
| MC171 | main.md:2872–2873 | `waitid` failed with `EINTR` | needed | OS |
| MC172 | main.md:2875, 2892 | a poisoned lock is still used (×2) | needed | quit mustn't fail on a panicked thread |
| MC173 | main.md:2876 | the browser already reaped it | needed | race with `Helper::end` at quit |
| MC174 | main.md:2893 | kill only an unreaped helper | needed | OS (pid reuse) |
| MC175 | main.md:2911–2918 | at quit: end a compile, delete files | needed | D137, D153 ("until the browser quits, which ends the helper") |
| MC176 | main.md:2950 | code or signal | needed | test-only (log), and the crash message |
| MC177 | main.md:2952–2954 | the helper is this round's (`h.pid == pid`) | **remove** (P1): never decisive under D153 | none: vestige of the hung helper ended at the next fetch (cdabb39) |
| MC178 | main.md:2955 | the round is compiling | needed (binds; with P1 the one guard) | D153 |
| MC179 | main.md:2957–2958 | status 0 and a readable answer | needed | D137 |
| MC180 | main.md:2959–2961 | delete the files unless compiled | **could be simpler** (P5) | — |
| MC181 | main.md:2962–2968 | crashed / empty / too many / refused / compiled | needed | D137, D120, D145 |
| MC182 | main.md:3000–3006 | the load started | needed | D120 B |
| MC183 | main.md:3025 | the round is loading | needed (binds; never false) | D153 |
| MC184 | main.md:3026–3028 | WebKit's answer is in the slot | needed (binds; never false: `Loaded` is sent after the slot is filled, by an `FnOnce`; the slot exists because `ContentRules` isn't `Send`) | — |
| MC185 | main.md:3029–3035 | loaded or refused | needed | D120 B |
| MC186 | main.md:3038 | `installed.toml` not written: report | needed | — |
| MC187 | main.md:3045 | forget the old set only once the file names the new | needed | crash safety (prose, main.md:3018–3020) |
| MC188 | main.md:3069 | new check, else the old | needed | D150 |
| MC189 | main.md:3072–3076 | move / copy / no text | needed | D103 |
| MC190 | main.md:3079–3087 | the folder whole, or none | needed | — |
| MC191 | main.md:3094–3097 | `?` ×3 | needed | — |

### 2g. The compile helper (main.md:3149–3248)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| MC192 | main.md:3151 | the first argument is `HELPER_ARG` (`?`: none is the browser) | needed | D137 |
| MC193 | main.md:3154–3157 | store and identifier given | needed | D137 |
| MC194 | main.md:3160–3166 | each list readable | needed | D137 |
| MC195 | main.md:3185 | no rules: nothing to WebKit | needed | D120 |
| MC196 | main.md:3188 | over `MAX_RULES` | needed | D145 |
| MC197 | main.md:3193–3196 | WebKit accepted or refused | needed | D120 B |
| MC198 | main.md:3213–3214 | crash hook: set, non-empty, found | needed | test-only |
| MC199 | main.md:3226–3227 | hang hook: the same | needed | test-only |
| MC200 | main.md:3241–3242 | refuse hook: the same | needed | test-only |

### 2h. Test hooks (main.md:3305–3767), all test-only unless said

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| MC201 | main.md:3306 | `UB_START_URL` | needed | test-only |
| MC202 | main.md:3310–3313 | `UB_EXIT_AFTER_MS` parsed | needed | test-only |
| MC203 | main.md:3321 | the exit time has passed | needed | test-only (D59) |
| MC204 | main.md:3326–3332 | wake at a deadline, or wait | needed | test-only; engine (tao's GTK loop ignores the deadline, `wrapper::wake_at`) |
| MC205 | main.md:3384–3387 | the script parses | needed | test-only |
| MC206 | main.md:3393 | a step is due | needed | test-only |
| MC207 | main.md:3432–3456 | dispatch by target | needed | test-only |
| MC208 | main.md:3434, 3439 | the message parses (×2) | needed | test-only |
| MC209 | main.md:3443–3447 | a string message, or `""` (×5) | needed | test-only |
| MC210 | main.md:3451 | a number, or 0 | needed | test-only |
| MC211 | main.md:3476 | `UB_TEST_STEPS` set | needed | test-only |
| MC212 | main.md:3479 | the FIFO opens | needed | test-only |
| MC213 | main.md:3480 | stop at a read error | needed | test-only |
| MC214 | main.md:3481 | a valid step | needed | test-only |
| MC215 | main.md:3482 | the loop has ended | needed | test-only |
| MC216 | main.md:3499 | `exit` | **could be simpler**: its body (save, log `exit`) repeats `Hooks::pass`'s (main.md:3321–3324); one function | test-only |
| MC217 | main.md:3522 | the bar also lists buttons | needed | test-only (D131's check) |
| MC218 | main.md:3526–3528 | JS: seen; `data-ub` or `button#id` | needed | test-only |
| MC219 | main.md:3546–3548 | JS: seen | needed | test-only |
| MC220 | main.md:3573 | ask the bar only once ready | needed | test-only; engine (wry drops a callback sent before commit, main.md:3559–3561) |
| MC221 | main.md:3576 | the pane: open and ready | needed | test-only; as MC220 |
| MC222 | main.md:3580 | a launcher with a place | needed | test-only |
| MC223 | main.md:3581 | the launcher is ready | needed | test-only; as MC220 |
| MC224 | main.md:3586 | nothing to ask: log at once | needed | test-only |
| MC225 | main.md:3595 | the lock | needed | test-only |
| MC226 | main.md:3597 | the item has a rect | needed | test-only |
| MC227 | main.md:3605 | the last view has answered | needed | test-only |
| MC228 | main.md:3624–3625 | the focused page is a terminal (×2) | needed | test-only |
| MC229 | main.md:3627–3646 | paste / type / screen | needed | test-only |
| MC230 | main.md:3657–3661 | `UB_TEST_SHELL` | needed | test-only |
| MC231 | main.md:3680 | skip empty names | needed | test-only |
| MC232 | main.md:3682–3685 | trigger name | **could be simpler**: the same match as MC15 | test-only |
| MC233 | main.md:3709 | `ready_once`: the first Ready | **could be simpler** (P6): in a plain build it sets a flag nothing reads and calls a `chrome_nav` that does nothing | test-only in effect, but in the plain build (D59) |
| MC234 | main.md:3719 | `UB_TEST_CHROME_NAV` | needed | test-only |
| MC235 | main.md:3738 | `UB_TEST_MOCK_CAPTURE` | needed | test-only (D75) |
| MC236 | main.md:3756 | the probe is set and the page runs | needed | test-only |

(A few rows hold two adjacent decisions of one purpose, marked "×2" or a line range, as part 1 counted alias tables.)

### Summary of verdicts

- **remove (9 rows):** MC51, MC72, MC93 (with ML10), MC120, MC121, MC134, and MC150, MC151, MC177 as one change (P1). None is required by a decision or the engine.
- **could be simpler (13):** MC7, MC15, MC25, MC26, MC28 (unchecked), MC107, MC110, MC111, MC169, MC180, MC216, MC232, MC233.
- **flagged for a ruling, no decision behind it:** MC11 (the `.` fallback).
- Everything else **needed**, with its justification above. Test-only rows are about 60.

Against the standing rules: **D57** no timer found outside test hooks; the only loops that wait (ML31 `waitid`, ML38 `park`) block on an event. **D86** the never-false guards above (P4) are the kind D86's survey was meant to catch: each guards a case that can't happen, without prose saying so. **Follow the engine**: MC120 is the one place that second-guesses an engine answer (the store's load) with a number of ours.

---

## 3. PROPOSALS, ranked

Ranked by what they remove and how sure the finding is. None changes behaviour except where it says "Human to rule".

### P1. Remove the round number and the helper's pid check: vestiges of the restart D153 replaced. No behaviour change.
- **Finding.** Under D153 a round starts only from `Idle` (MC146), and leaves `Downloading` only once every asked list has answered (MC156); `wrapper::fetch` answers once (`done: impl FnOnce`, wrapper/linux.md:1400–1404). So an answer from an older round can't arrive while a newer one is downloading, and no answer arrives outside `Downloading`. Likewise a `HelperEnded` comes only from the thread `start_helper` spawned for the helper of the `Compiling` stage, which nothing but `helper_ended` itself (and `Drop` at quit) ends. The round number and the pid comparison were added with "kill a hung helper at the next fetch" (cdabb39, T10 review 1), which D153 took away.
- **Change.** `list_fetched`: delete MC150/MC151; `let Stage::Downloading(answers) = &mut self.lists.stage else { return };` moves to the top and is the one guard. `helper_ended`: delete MC177; the `let Stage::Compiling(_, new) = … else { return }` (MC178) is the one guard (it must not `replace` first if the stage isn't `Compiling`: use `if !matches!(…, Stage::Compiling(..)) { return }` or a `match` on `&mut`). Delete `Lists::fetch` (main.md:2174, 2400, 2630–2631), its prose (2159–2160), and the `fetch` field of `ListsEvent::Fetched` (in `wrapper/mod.md`, outside this file). `HelperEnded`'s `pid` stays for the log.
- **Removes.** Three conditionals, one field, one event field, two paragraphs' worth of "told apart" prose.
- **Risk.** If a later design lets a trigger end a round again, the guard comes back with it. The `let … else` guards still make an out-of-stage event harmless.
- **Test.** `list-updates`, `list-updates-failures`, `list-updates-page-load`, `blocklists-hang`, `blocklists-failures` unchanged. A direct check of the claim: a test-hooks assertion (or a scratch `eprintln!`) in the removed branches never fires across the full suite.

### P2. Remove the empty-content-page path left from before the launcher (D118). No behaviour change (main only); a ruling for the ui variant.
- **Finding.** Since 51bb463 (T5, D118), a web page with no address opens as the launcher, so `open_page` always has an address: MC72 is never false. Then every `PageView` has `requested == true` (set by `load_user` in `open_page`, and `true` in `take_born`, main.md:1636), so the field, its prose (main.md:387–388, 1679–1680, 1931–1932) and `page.requested = true` (1687) carry nothing. In `ui::bar`, `!page.requested` (ui.md:1581) is then decisive only for `BarPage::default()`, which already has an empty url.
- **Change (main only).** Delete MC72 (call `load_user` unconditionally), the `requested` field of `PageView`, and its two initialisers; in `push_bar`, `requested: true`.
- **Variant (Human to rule; touches ui.md).** Drop `BarPage::requested` and compute `empty_page` as "the focused page `is_launcher`" in `ui::bar`. One difference: a web page whose view failed to build (it has an address but no view) today gets `empty_page` (the bar opens its address field); with the variant it wouldn't. My reading, not run.
- **Removes.** One conditional, one field, about six lines of prose; with the variant, one more field and one term of `empty_page`.
- **Test.** `cargo test` (ui's bar tests, for the variant); suite scenarios for the launcher (`launcher*`), typed and saved pages, pop-ups; the `address` event's `empty_page` unchanged in each.

### P3. Load the kept set whatever its record's count says (follow the engine). Human to rule; one check flips.
- **Finding.** MC120/MC121 refuse a kept set at launch when `installed.toml` records more than 150,000 rules. That number is ours, used only for the `blocklist-installed` log (main.md:2383, 3049). The set itself was compiled by WebKit, which refuses more than its limit, and its load from the store is WebKit's own answer (MC122). So the check refuses a set the engine would load, on a field that only a hand-edited file can make wrong. No decision asks for it (cdabb39, "the kept set's cap").
- **Change.** `let rules = kept.and_then(|k| match wrapper::load_content_rules(…) …)`; delete MC120, MC121 and the paragraph at main.md:2360–2362.
- **Removes.** Two conditionals and a special case.
- **Risk.** A damaged record loads its set and logs a wrong count. A damaged `set` number already fails the load (MC122), which is the case that matters.
- **Test.** `scenario_blocklists_limits`'s check "a kept set recorded over WebKit's 150,000 rules isn't used" (run.py:11459–11476) flips; it would become "a kept set loads from the store whatever its record's count".

### P4. Guards that are never false, without prose saying so (D86). No behaviour change.
- **Remove:** MC51 (`dropped`'s launcher check), MC93 with ML10 (`arrange`'s `focus.filter(shown.contains)`), MC134 (`refresh_blocking`'s `ptr_eq`). Each row above says why it is never decisive.
- **`.expect` instead of a silent return:** MC107, MC110, MC111 (serde of derived state), MC169 (piped stdout). The file already does this at main.md:3169 and 3191.
- **Carry the parsed id (touches ui.md):** `ChromeMessage::{Cancel,Pause,Resume}Download` hold the `u64` `ui::parse` has already checked; MC25 and MC26 go, and MC27 stays only in the `download-cancel` step.
- **Removes.** Up to 9 conditionals.
- **Risk.** An `.expect` turns an impossible failure into a panic instead of a silent skip; that is the intent.
- **Test.** The full suite unchanged; for MC134, `blocklists` and `blocklists-orphan-popups` (the swap) unchanged.

### P5. `lists_kept` deletes the downloaded lists itself. No behaviour change.
- **Finding.** Every `lists_kept` after files were written is preceded by `drop_list_files` (main.md:2788, 2828, 2960, 3003, 3032); the one that isn't (2758, nothing changed) has no files to delete, and `remove_file` of a missing file is ignored (`let _`).
- **Change.** `lists_kept` calls `self.lists.drop_list_files()`; delete the five calls and MC180.
- **Removes.** One conditional and five calls; one rule ("a round that keeps what is in force leaves no downloads") instead of five.
- **Risk.** None found. `lists_loaded`'s slot-empty return (3027) still needs its own call.
- **Test.** `blocklists-limits`' "the downloaded list files are deleted once their compile is done", `blocklists-failures`, `blocklists-hang`.

### P6. State that only test hooks read, in the plain build (D59). Human to rule whether D59 covers state.
- **Finding.** `Browser::bar_ready`, `pane_ready`, `LauncherView::ready` and `ready_once`'s test (MC233) are read only by `log_ui_rects` (test-only) and used to time `chrome_nav` (test-only). `bar_seq` is "for the tests" (main.md:237). D59: "The shipped browser carries no code that exists only for tests."
- **Change.** Gate the three flags and `ready_once`'s body with `#[cfg(feature = "test-hooks")]`, as `Hooks` is, or move them into `Hooks`; `bar_seq` likewise if the Human counts it.
- **Removes.** One conditional and three fields from the plain build.
- **Risk.** More `cfg` in the state struct; `tests/test_hooks.rs` would have to keep passing.
- **Test.** `cargo test` (including `tests/test_hooks.rs`); the suite's `ui-rects` and chrome-nav checks.

### P7. Small simplifications. No behaviour change.
- MC7 into MC6: one three-arm `match` in `Running::focus`.
- MC15 and MC232: one `Trigger::name()`.
- MC216: one `exit_now(browser)` for `run_live_step` and `Hooks::pass` (test-only).
- MC28 (unchecked): push the pane unconditionally, or not at all, on toggle; first check that a hidden pane runs the scripts it is sent (the pane scenarios would show it).

### P8. Prose that no longer matches the code or the records (doc pass, not code).
- main.md:2805–2808 says a helper still running at quit "finishes on its own"; `Drop for Lists` kills it (main.md:2909–2920), as D153 says. The sentence is stale.
- main.md:2159–2160 (`fetch`, "an answer from an older round is told apart") goes with P1.
- main.md:3509, "a trusted view's elements", means our own views (level 1); after D154 "trusted" names the switch. "One of our own views" would not mislead.
- MC11: the `.` fallback for a missing data folder has no decision; the Human may want one.

---

## 4. What I did not check

- I ran nothing: no `cargo test`, no suite. Every "never false" is reasoned from the code at `d41f8af` and the files cited, not shown by a run; P1's and P4's test lines say how to show it.
- `wrapper/*.md` beyond the items cited: whether `ListsEvent`/`HelperEnded` have other senders I didn't see (I read the event definitions' prose and the fetch and load functions only), and macOS's `fetch` (I read Linux's; its `done` type I didn't check).
- MC28: whether a hidden pane (WebKitGTK, `set_visible(false)`) runs scripts sent to it.
- MC104: the macOS case that makes the `Left` guard decisive is my reading; I didn't find a scenario for it.
- MC36: whether the pane hides its own notice when an action changes nothing.
- Applying the guard's rules to a pop-up's own manager on Linux, where its opener's manager governs (main.md:1426): harmless by my reading, not checked.
- Stale compiled sets in WebKit's store after a failed `save_kept` (only text folders are cleaned at launch, ML19): outside the loop/conditional brief; not checked.
- `WHAT.md`: not compared (the brief says it is stale on blocking and trust).

# Review: the wrapper's platform code (after M4), part 2

Reviewer pass, truth-seeking. No edits, no commits. Everything below is a
claim for the Human to rule on; each says what it rests on.

Sources read:
- `d41f8af:src/wrapper/mod.md` (1,214 lines), `d41f8af:src/wrapper/linux.md` (1,733), `d41f8af:src/wrapper/macos.md` (1,773), whole.
- `d41f8af:src/main.md` and `d41f8af:src/ui.md` only at the callers named below (`content_view`, `blocking`, `Store`, `store_for`, `refresh_blocking`; `plain_file_name`, `DownloadsState`).
- `/home/claude/WHY.md` D124, D133, D137, D151, D152, D153, D154 and the principles; `/home/claude/HOW.md` B33; `/home/claude/m4/wry-study.md`.
- wry 0.57.1 from the cargo cache (`~/.cargo/registry/src/index.crates.io-*/wry-0.57.1/src/`): `webkitgtk/mod.rs` (`add_to_container` 690–728, `set_bounds` 976–998, settings 440–460, `connect_close` 474) and `wkwebview/mod.rs` (`CONTROLLER_REF_COUNT` 112–131, `shares_controller` 600–611, init scripts 692–703, full-screen preference 418–429, `Drop` 1489–1511). "wry source" below means these lines, read.

Verdict key, as in part 1: **needed** (the purpose needs it and nothing simpler gives about the same output); **could be simpler**; **remove**. Justification: **engine** (a WebKitGTK or WKWebView fact, named), **OS**, **wry** (wry 0.57.1's own behaviour, read in source), **Dnn**, **test-hooks** (the brief's rule that test hooks exist only under the feature), or **none**. "Defensive" means the branch is never taken by my reading of the callers and the engine, but costs nothing and guards an API that returns an `Option`/`Result`; I call those needed unless something simpler exists.

What D154 removed is gone from the code: no blank page, no block group, no commit or response tracking, no hold, no page-cache switch, in either platform file. The one remnant is prose (linux.md:963–968, the page cache "was turned off only so that…", a changelog sentence; see Q3).

---

## 1. `src/wrapper/mod.md`

### 1a. Loops (3)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| WL1 | mod.md:834 | number a download's name until it is free | needed | wry (its own numbering, redone for the folder wry didn't look in); D112 |
| WL2 | mod.md:873–875 | step back to a character boundary | could be simpler: `let end = stem.floor_char_boundary(MAX_NAME - fixed - ext.len());` (stable on the rustc 1.97 here, checked by compiling a one-liner; the Mac's toolchain unchecked) | D136 |
| WL3 | mod.md:499 | test hook: listen for three drag events | needed | test-hooks (D118's evidence) |

### 1b. Conditionals (40 rows)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| WC1 | mod.md:104–112 | compile one platform module | needed | D49 |
| WC2 | mod.md:389 | a setup script, if given | needed (terminal; launcher in test builds) | D7 (terminal's paste limit), test-hooks |
| WC3 | mod.md:399–402 | trusted view: only its own page; log a refusal | needed | D7 |
| WC4 | mod.md:406–409 | launcher takes drops natively, others get wry's handler | needed | D118, D143 |
| WC5 | mod.md:408 | `page != PANE_PAGE`: the pane lets inside drags through | needed | D45 (spike T1) |
| WC6 | mod.md:410 | `?` on build | needed | wry error reaches main |
| WC7 | mod.md:438–444 | valid message sent, invalid logged and dropped | needed | D7, D67 |
| WC8 | mod.md:441 | `let _ =` on send | needed (fails only after the loop ends) | none |
| WC9 | mod.md:477 | `.filter(\|s\| !s.is_empty())`: no script in a plain build | could be simpler: `launcher_test_hooks()` returns `Option<String>` under its two `cfg`s, and the filter goes | test-hooks |
| WC10 | mod.md:478, 521 | `?` on the trusted build | needed | — |
| WC11 | mod.md:496–503 | launcher test hook only in a test build | needed | test-hooks (`tests/test_hooks.rs`) |
| WC12 | mod.md:538–541 | terminal test hook only in a test build | needed | test-hooks |
| WC13 | mod.md:582 | request's host is `localhost` | needed (defence in depth, and keeps one origin for `TERMINAL_CSP`) | D7 |
| WC14 | mod.md:583–586 | bundled file on our host → 200, else 404 with `default-src 'none'` | needed | D7 |
| WC15 | mod.md:621–632 | the closed list of bundled files (7 arms + none) | needed (a list is the purpose) | D7 |
| WC16 | mod.md:690–691 | `#[cfg(target_os = "macos")]` drag handler in shared code | **could be simpler**: the only target-OS `cfg` in the shared document. Platform code belongs behind the boundary (D49, mod.md:12–16). Move `watch_drop` into `macos.md` and give `build_content` the navigator (P5) | D49 (against it), wry (macOS sees drops only through its handler) |
| WC17 | mod.md:694 | `?` on the platform build | needed | — |
| WC18 | mod.md:721 | only a drop, not enter/over/leave | needed | wry (`DragDropEvent`) |
| WC19 | mod.md:722 | first path as a `file:` URL, if it makes one | needed | wry (paths only), D144 |
| WC20 | mod.md:789–790 | wry's folder: `dirs`, else the working folder | needed (to know where wry put it) | wry |
| WC21 | mod.md:791 | Downloads folder: the set one if it exists, else `~/Downloads`, else refuse | needed | D112 |
| WC22 | mod.md:792 | wry's path is a plain name directly in wry's folder | needed | D123 |
| WC23 | mod.md:793 | name too long | needed | D136; engine (WebKitGTK's `.wkdownload` suffix) |
| WC24 | mod.md:794 | rewrite if not plain, too long, or not the Downloads folder | needed (one rule, three reasons) | D112, D123, D136 |
| WC25 | mod.md:795 | `download` when no plain name | needed | D123 |
| WC26 | mod.md:797 | last check: the path is a plain name in the folder | **could be simpler**: never false by reading. The kept branch already passed `directly_in` against the same folder (WC22, WC24's third test); the rewritten branch is `folder.join(fitted(plain))`, and `fitted` of a plain name is plain (no separator, not `.`/`..`, not empty; checked against `ui.md:1804`). It is a belt, which the prose (mod.md:780–784) states as the guarantee. Human's call | D123 |
| WC27 | mod.md:806 | `directly_in`: plain file name | needed | D123 |
| WC28 | mod.md:807 | `directly_in`: exactly `folder/name` as text | needed | D123 |
| WC29 | mod.md:816–817 | no home, or can't make `~/Downloads` → none | needed | D112 |
| WC30 | mod.md:831 | split at the first dot, or none | needed | wry (numbers before the first dot) |
| WC31 | mod.md:863 | fits → as it is | needed | D136 |
| WC32 | mod.md:868–871 | keep the extension unless it starts the name or leaves no room | needed | D136 |
| WC33 | mod.md:872 | `.min(stem.len())` | **could be simpler**: never decisive. `whole.len()` is always `name.len() + suffix.len()`, so reaching here means the room `MAX_NAME − fixed − ext` is less than `stem.len()` in both arms (arithmetic, not run) | D136 |
| WC34 | mod.md:900–901 | `Started` is the commit; only then ask the navigator | needed | wry (`Started` is the commit on both) |
| WC35 | mod.md:919–922 | the dropped address, once | needed | D144 |
| WC36 | mod.md:925–931 | allow, or refuse and tell the bar | needed | D20 |
| WC37 | mod.md:1156 | `let _ =` on send | needed | none |
| WC38 | mod.md:1211 | `let _ =` on `set_bounds` | needed (wry never errs there; checked in wry source, `set_bounds` returns `Ok(())`) | wry |
| WC39 | mod.md:1110 | `.expect` the script is UTF-8 | needed (a compile-time asset) | — |
| WC40 | mod.md:592 | `.expect` the response builds | needed | — |

---

## 2. `src/wrapper/linux.md`

### 2a. Loops (5)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| LL1 | linux.md:528 | a drop's addresses as strings | needed | D143 |
| LL2 | linux.md:879–884 | wait for WebKit's answer, one GLib iteration at a time | needed | D57, D60; engine (the callback comes from an iteration) |
| LL3 | linux.md:1465–1474 | read the body piece by piece (`read_body` calls itself) | needed: a whole-body read (`send_and_read_async`) would hold the whole body before any cap | D103 |
| LL4 | linux.md:1525–1534 | re-arm an early timeout (`arm` calls itself) | needed | test-hooks; engine (GLib counts whole ms; tao's GTK loop ignores `WaitUntil`, wry-study §2) |
| LL5 | linux.md:1610 | the three signals | needed | D58 |

### 2b. Conditionals (68 rows)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| LC1 | linux.md:120 | paint the dimming if set | needed | D56, D148 |
| LC2 | linux.md:137 | redraw only when the rectangle changed | needed (spares a redraw of both views at every layout pass) | none (cost) |
| LC3 | linux.md:156 | the view's parent is the `Fixed` | needed (defensive: always true, wry `put`s the view in the `Fixed` it is built in, `add_to_container`) | wry |
| LC4 | linux.md:199 | only while button 1 is held | needed | D39 |
| LC5 | linux.md:202 | the container has a GDK window | needed (not before it is realized) | engine (GTK) |
| LC6 | linux.md:239 | the strip has a GDK window at realize | needed (defensive) | engine (GTK) |
| LC7 | linux.md:258 | no rectangle → hide | needed | D39 |
| LC8 | linux.md:325–328 | a new page built on its opener's view | needed | D126; wry (needs the related view) |
| LC9 | linux.md:329 | `?` on build | needed | — |
| LC10 | linux.md:330 | follow downloads only for a view with its own context | needed | engine (a related view shares its opener's context; a second watch reports twice) |
| LC11 | linux.md:364 | no user content manager → error | needed (defensive) | wry (`InitScriptError`) |
| LC12 | linux.md:407–411 | remember the focused view; forget it when it is turned off | needed | D38 |
| LC13 | linux.md:437 | stop the window's focus move while the focused page holds the keyboard | needed (`held.is_some()` keeps `None == None` from stopping it) | D38 |
| LC14 | linux.md:478 | the drag started outside this view | needed | D45 (spike T1) |
| LC15 | linux.md:486 | only a view that takes drops looks for a target | needed | D118, D143 |
| LC16 | linux.md:493 | motion: inside drag → WebKit | needed | D45 |
| LC17 | linux.md:496–501 | motion: copy if takeable, else refuse | needed | D7, D143 |
| LC18 | linux.md:506 | drop: inside drag → WebKit | needed | D45 |
| LC19 | linux.md:509–519 | drop: ask for data, or refuse | needed | D7, D143 |
| LC20 | linux.md:512 | the source is one of our views | needed | D147 |
| LC21 | linux.md:522 | only the launcher takes data | needed | D118 |
| LC22 | linux.md:524 | only the data this handler asked for | needed | engine (WebKit's own handler would pass it to the page) |
| LC23 | linux.md:529 | addresses, else the text | needed | D143 |
| LC24 | linux.md:530–533 | succeeded if it carried anything; hand it on | needed | D143 |
| LC25 | linux.md:566–572 | first `uri-list` address, else `_NETSCAPE_URL`'s first line unless a `uri-list` came | needed | D144; engine (what WebKit loads) |
| LC26 | linux.md:573 | no empty address | needed | D144 |
| LC27 | linux.md:574–579 | data after the drop → mark now; before → keep | needed | engine (data can come either side of the drop) |
| LC28 | linux.md:583 | a drag from the view itself is left alone | needed | engine (WebKit loads nothing for it) |
| LC29 | linux.md:586–591 | the kept data is this drag's → mark; else wait | needed | engine (as LC27) |
| LC30 | linux.md:754–756 | `?` on the folder and two `CString`s | needed | — |
| LC31 | linux.md:760–779 | compile or load | needed (one `start` for both) | — |
| LC32 | linux.md:831–839 | error, no filter, or the filter | needed (the middle arm is the API's "can't happen", recorded in prose) | engine (WebKitGTK API) |
| LC33 | linux.md:877 | `?` if the operation can't start | needed | — |
| LC34 | linux.md:880 | the outcome has come | needed | D57 |
| LC35 | linux.md:911–916 | `forget`: the `CString`s make, else nothing | needed (defensive) | — |
| LC36 | linux.md:942 | free the error if any | needed | engine (GError ownership) |
| LC37 | linux.md:1033 | the view has settings | needed (defensive) | — |
| LC38 | linux.md:1034 | set full screen only when it differs | **could be simpler**: macOS sets it unconditionally (KC22); WebKitGTK's `webkit_settings_set_*` setters return early when the value is unchanged (my memory of `WebKitSettings.cpp`, not checked here). Parity without a reason | none |
| LC39 | linux.md:1083–1086 | not allowed → take it out, keep the window | needed | D20, D77; engine (the setting reaches the web process late) |
| LC40 | linux.md:1106 | JS `document.fullscreenElement &&` | **could be simpler**: `exitFullscreen()` with nothing full screen returns a rejected promise, which the `.catch` already swallows (HTML standard, by memory) | none |
| LC41 | linux.md:1139 | the view has a back-forward list | needed (defensive) | — |
| LC42 | linux.md:1163 | no address yet → empty | needed | — |
| LC43 | linux.md:1213 | download allowed only in the folder | needed | D94, D112, D123 |
| LC44 | linux.md:1258 | the view has a context | needed (defensive) | — |
| LC45 | linux.md:1301 | the destination URI has a local path | needed | engine (`created-destination` gives a URI) |
| LC46 | linux.md:1313–1315 | cancelled only if the error says so **and** the user asked | **could be simpler**: `asked.borrow_mut().remove(&id)` alone decides. Only `cancel` puts an id in the set, and wry's refusal never does. As written, the short-circuit leaves the id in the set for ever when a download fails for another reason after Cancel was pressed (a leak of one `u64`, reading only) | D101 |
| LC47 | linux.md:1320 | `finished` after `failed` reports nothing | needed | engine (WebKit sends `finished` after `failed`) |
| LC48 | linux.md:1321–1322 | short of the promised length → failed | needed | D128; engine (a cut connection is reported finished) |
| LC49 | linux.md:1334–1337 | promised: a length, `> 0`, no encoding but `identity` | needed. The encoding rule is written again in macos.md:1336–1339 (KC55) | D128; engine (0 is "not said") |
| LC50 | linux.md:1358 | cancel only a running download | needed | — |
| LC51 | linux.md:1406–1409 | a message can be made from the URL | needed | — |
| LC52 | linux.md:1410 | the message has request headers | needed (defensive) | — |
| LC53 | linux.md:1411, 1414 | send each validator the server gave | needed | D103 |
| LC54 | linux.md:1422 | a redirect not to HTTPS → cancel | needed | D103 |
| LC55 | linux.md:1431–1446 | insecure first (it shows as an error), error, 304, not 200, 200 | needed | D103 |
| LC56 | linux.md:1440 | a header, if present | needed | D103 |
| LC57 | linux.md:1465–1473 | piece: error, end, or more; over the cap → fail | needed | D103 |
| LC58 | linux.md:1526 | a superseded timeout does nothing | needed | test-hooks; D57 |
| LC59 | linux.md:1529–1533 | early → re-arm, else disarm | needed | test-hooks; engine (GLib ms rounding) |
| LC60 | linux.md:1536 | same deadline already armed → nothing | needed (main calls it every pass) | test-hooks |
| LC61 | linux.md:1517, 1551 | `cfg(feature = "test-hooks")` | needed | test-hooks |
| LC62 | linux.md:1553 | the view has settings | needed (defensive) | — |
| LC63 | linux.md:1614–1617 | quit now, or remember | needed | D58 |
| LC64 | linux.md:1632 | a signal came before `on` | needed | D58 |
| LC65 | linux.md:1693–1699 | no system bus → say so, run on | needed | D108 |
| LC66 | linux.md:1709 | `PrepareForSleep(false)` only | needed | D108 |
| LC67 | linux.md:1725 | the bus answered → tell `listening` | needed | D108, D57 |
| LC68 | linux.md:614–616 | `take_drops` is the builder unchanged | needed (the boundary's item; macOS's does work) | D49 |

---

## 3. `src/wrapper/macos.md`

### 3a. Loops (14)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| KL1 | macos.md:327 | dropped paths as `file:` URLs | needed | wry (paths only); D143 |
| KL2 | macos.md:495–500 | wait for WebKit's answer, one run-loop turn at a time | needed | D57, D60 |
| KL3 | macos.md:756 | observe four KVO keys | needed | engine (no single change event) |
| KL4 | macos.md:785 | unobserve the four keys | needed | engine (KVO) |
| KL5 | macos.md:1006 | the oldest running download of this address not yet placed | needed | wry (asks for the path once, by address) |
| KL6 | macos.md:1017 | the oldest running, unpaused download of this address | needed | wry (end hook names only the address) |
| KL7 | macos.md:1048 | cancel: find by id | needed (a `Vec` because KL5/KL6 need oldest-first) | — |
| KL8 | macos.md:1058 | pause: find by id, unpaused | needed | — |
| KL9 | macos.md:1066 | pause's data: find by id | needed | — |
| KL10 | macos.md:1090 | interrupted: find by object | needed | D128 |
| KL11 | macos.md:1105 | resume: find by id | needed | — |
| KL12 | macos.md:1115 | resumed: find by id | needed (but see KC48, a bug) | — |
| KL13 | macos.md:1292–1295 | which of wry's delegates answers | needed | D124 |
| KL14 | macos.md:1697 | the three signals | needed | D58 |

### 3b. Conditionals (75 rows)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| KC1 | macos.md:172–185 | a new page: own preferences, and a new, empty user content controller | preferences **needed** (D20/D77: full screen per page; engine claim unchecked on a Mac). The controller **could be simpler**: wry 0.57.1 already shares an opener's controller safely (`CONTROLLER_REF_COUNT`: it skips its init scripts and IPC handler for a shared controller and removes the handler only with the last view; wry source). Each reason the prose gives (macos.md:149–158) is then met another way (P2) | D126; wry |
| KC2 | macos.md:186 | `?` on build | needed | — |
| KC3 | macos.md:188 | `?` on the anchoring script | needed | D127 |
| KC4 | macos.md:217 | on the main thread, else error | needed | engine (`WKContentWorld` is main-thread) |
| KC5 | macos.md:250–256 | view gone → remove the monitor once | needed | OS (a local monitor lives until removed) |
| KC6 | macos.md:252 | remove only once | needed | OS |
| KC7 | macos.md:263–266 | the press is inside the view's bounds | needed | D38 |
| KC8 | macos.md:267 | in a window, the view's window, and inside | needed (`!is_null` keeps a view in no window from matching a windowless event) | D38 |
| KC9 | macos.md:325 | only a drop | needed | wry |
| KC10 | macos.md:327 | paths that make `file:` URLs | needed | — |
| KC11 | macos.md:328 | hand on only if any | needed | D143 |
| KC12 | macos.md:373 | `apply` always `Ok` | needed for the shared signature, but see P3 (`apply` is `add_to(rule_store)` on both) | — |
| KC13 | macos.md:388 | `OPENER_GOVERNS = false` | **could be simpler**: true, as on Linux, once the new page shares its opener's controller (P2). Then the constant is the same everywhere and goes | D154; engine (unchecked on a Mac, manual step 117) |
| KC14 | macos.md:398 | `rule_store` always `Ok` | needed (shared signature) | — |
| KC15 | macos.md:411–412 | main thread; a default store | needed | engine |
| KC16 | macos.md:418–424 | list, error, or neither | needed | engine |
| KC17 | macos.md:440 | `done` only the first time | needed (the block is `Fn`) | engine (called once) |
| KC18 | macos.md:445–452 | compile or look up | needed | — |
| KC19 | macos.md:491 | `?` if it can't start | needed | — |
| KC20 | macos.md:496 | the outcome has come | needed | D57 |
| KC21 | macos.md:519 | no store → nothing to forget | needed | — |
| KC22 | macos.md:593–600 | public setter on macOS 12.3+, else the `fullScreenEnabled` key | needed for 11.3–12.2 only (the file already needs 11.3 for `WKDownload`). **The else branch is private API**: wry's own comment calls `fullScreenEnabled` "a private KVC key" (wkwebview/mod.rs:427). By the trust model a package's non-stable features are untrusted (WHY "The trust model"). No decision records a minimum macOS. P4 | OS; against the trust model |
| KC23 | macos.md:644–646 | no `fullscreenState` (before 13) → no | needed | OS; B33 |
| KC24 | macos.md:648 | any state but 0 is WebKit's | needed | engine |
| KC25 | macos.md:662 | remove only an observer that was added | needed | OS (KVO raises otherwise) |
| KC26 | macos.md:684 | `weak.load() else return` | could be simpler: never fails while KVO can call it. The observer's ivars hold the same view strongly (macos.md:699), and the watch holds the observer | none |
| KC27 | macos.md:686–697 | entering, not allowed → out; entering → `Entered`; back to 0 → `Left` | needed | D20, D77; engine (state values, macos.md:604–614) |
| KC28 | macos.md:702–712 | observe only if the property exists | needed. Same test as KC23 | OS; B33 |
| KC29 | macos.md:728 | JS `document.fullscreenElement &&` | could be simpler (as LC40) | none |
| KC30 | macos.md:845 | no URL yet → empty | needed | wry (`url()` panics; checked in wry source, `url_from_webview` unwraps) |
| KC31 | macos.md:859 | a `file:` URL with a local path | needed | D88; engine (`loadRequest` doesn't load files) |
| KC32 | macos.md:860–862 | its folder as UTF-8, else wry | needed. Edge: `file:///` has no parent and goes to wry, which loads nothing for `file:` (reading; unchecked). APFS names are UTF-8, so the `to_str` failure is unreachable | D88 |
| KC33 | macos.md:863 | the URL parses as an `NSURL`, else wry | needed (defensive) | — |
| KC34 | macos.md:1003 | refuse a download outside the folder | needed | D112, D123 |
| KC35 | macos.md:1006 | predicate: same address, not yet placed | needed | wry |
| KC36 | macos.md:1010 | report the path if a followed download got it | needed (defensive) | — |
| KC37 | macos.md:1017 | predicate: same address, not paused; none → ignore | needed (passes over a paused or cancelled one) | wry |
| KC38 | macos.md:1021–1024 | short of a plain length → failed | needed | D128 |
| KC39 | macos.md:1048 | cancel a followed download only | needed | — |
| KC40 | macos.md:1058 | pause one that isn't paused | needed | — |
| KC41 | macos.md:1060, 1087, 1106 | an empty `NSData` stands for "paused, no data yet"; `length() > 0` tests tell it apart | could be simpler: a state of its own (`paused: Option<Option<Retained<NSData>>>`, or an enum) says it outright. Two of the three length tests go. Low | — |
| KC42 | macos.md:1065 | WebKit gave resume data | needed | engine (known risk, macos.md:909–910) |
| KC43 | macos.md:1066 | still followed when the data comes | needed | — |
| KC44 | macos.md:1087 | interrupted with resume data → paused | needed | D128 |
| KC45 | macos.md:1090 | a followed download | needed | — |
| KC46 | macos.md:1105–1106 | resume a paused one with data | needed | D101 |
| KC47 | macos.md:1109 | its view still exists | needed (engine: resume goes through a view). **Question Q1**: since D154 a flip of the switch ends every web page, so every paused download is unresumable after any flip, while Resume is still offered and does nothing | engine; D154 |
| KC48 | macos.md:1115–1120 | the resumed download takes its entry's place | **bug (reading only)**: `report(Running)` is outside the `if let`. A download cancelled while its resume is in flight is reported Running again, and the new `WKDownload` runs unfollowed (no entry, so Cancel can't reach it and wry's end hook finds nothing). P1 | — |
| KC49 | macos.md:1144 | total only if known and plain | needed | D128 |
| KC50 | macos.md:1145 | received, 0 if negative | needed | — |
| KC51 | macos.md:1295 | the delegate that answers | needed | D124 |
| KC52 | macos.md:1311 | keep wry's download delegate unless it is the front itself | could be simpler: the self-test is never decisive. No path sets the front as a download's delegate before `take_download` (resume sets it directly, macos.md:1113). The `if let` is needed (wry may give none, and the one kept serves every download) | D124 |
| KC53 | macos.md:1329 | a response | needed (defensive: a navigation response always has one) | — |
| KC54 | macos.md:1330–1333 | an HTTP response | needed | engine (`blob:`/`data:` downloads) |
| KC55 | macos.md:1336–1339 | no encoding, empty, or `identity` | needed; **redundant with LC49**: one rule written twice. P6 | D128 |
| KC56 | macos.md:1366, 1374 | pass the download on to wry's navigation delegate | needed (defensive: wry always sets one) | D124 |
| KC57 | macos.md:1384 | pass the failure on to wry's download delegate | needed | D124 |
| KC58 | macos.md:1391 | call `on_close` once given | needed | D113 |
| KC59 | macos.md:1399 | own methods, or wry's | needed | D124; engine (asked once at set) |
| KC60 | macos.md:1405 | forward, or none | needed | D124 |
| KC61 | macos.md:561 | the view has a front piece | needed (defensive: every content view gets one in `build_content`) | D124 |
| KC62 | macos.md:1441 | the URL parses | needed | — |
| KC63 | macos.md:1446, 1449 | each validator the server gave | needed | D103 |
| KC64 | macos.md:1496–1497 | lock; the first reason wins | needed | — |
| KC65 | macos.md:1524–1530 | only an HTTPS redirect is followed | needed | D103 |
| KC66 | macos.md:1535–1536 | lock; `done` once | needed | — |
| KC67 | macos.md:1538–1546 | failed, error, 200, 304, nothing | needed | D103 |
| KC68 | macos.md:1564–1574 | 200 or 304, else none | needed | D103 |
| KC69 | macos.md:1575–1583 | allow, or fail and cancel | needed | D103 |
| KC70 | macos.md:1588 | lock | needed | — |
| KC71 | macos.md:1589–1594 | over the cap → fail and cancel | needed | D103 |
| KC72 | macos.md:1619, 1630 | `cfg(feature = "test-hooks")` | needed | test-hooks |
| KC73 | macos.md:1700 | lock (poisoned only after a panic) | needed | — |
| KC74 | macos.md:1701–1704 | quit now, or remember | needed | D58 |
| KC75 | macos.md:1722–1725 | lock; a signal came before `on` | needed | D58 |

### 3c. Parity (Linux and macOS differ)

With a reason (fine): the container, dimming, divider, focus and drag guard (macOS not done, each said so); the click report (a press monitor vs GTK's press signal: wry's view class); `wait` (GLib iteration vs run loop); fetch (libsoup vs `NSURLSession`; Linux cancels after `restarted`, macOS refuses before following; Linux checks the cap after appending a piece of at most 64 KiB, macOS before); downloads (Linux follows the context, macOS the front piece, D124); termination (GLib sources vs dispatch, D69); wake (logind vs NSWorkspace).

Without a reason:
- **The opener rule** (`OPENER_GOVERNS` true/false, KC1, KC13). Linux shares the opener's rules because the engine does; macOS gives the new page a controller of its own, against what wry already handles. P2.
- **Setting full screen** (LC38 checks first, KC22 doesn't).
- **The plain-encoding rule** written twice (LC49, KC55).
- **Drop watching** half in shared code (WC16): Linux in `linux.md` (`watch_drops`), macOS in `mod.md` (`watch_drop`) with a no-op `watch_drops` in `macos.md`.

---

## 4. Proposals, ranked

Ranked by what each fixes: a bug first, then design that wry already covers, then removals that change no output, then tidying.

### P1. A resumed download that was cancelled meanwhile (macOS bug, reading only)
- **Finding.** KC48: in `resume`'s completion block, `report(Running)` runs whether or not the entry is still there, and a new `WKDownload` with no entry is never cancelled.
- **Change.** In the block: `let Some(r) = … else { unsafe { new.cancel(None) }; return };`, and report `Running` inside.
- **Removes.** Nothing; fixes a row stuck "running", and a download no button can stop.
- **Risk.** None found. Cancelling the new download makes wry's end hook fire with no entry, which is already ignored (KC37).
- **Test.** No unit test here (macOS isn't compiled on Linux). A manual Mac step: pause a large download, press Resume and Cancel at once, and check that the row shows Cancelled and the file stops growing.

### P2. A new page shares its opener's controller on macOS, as wry allows (Human to rule; probe on a Mac)
- **Finding.** KC1, KC13. wry 0.57.1 counts views per controller and, for a shared one, skips its own scripts and IPC handler and removes the handler only with the last view (wkwebview/mod.rs:112–131, 600–611, 692–703, 1489–1511). The prose's three reasons for a new controller (macos.md:149–158) are: the anchoring script would run twice (don't add it to a new page), wry would add none of its own (that is wry's design, and a content view has none), and the rules would be added twice (with the opener governing, `main.rs` adds none to a governed view).
- **Change.** In `build_content`, drop the two controller lines (keep the preferences copy) and add the anchoring script only when `opener` is `None`. Then `OPENER_GOVERNS` is true on both systems, so delete it and `main.md`'s `.filter(|_| wrapper::OPENER_GOVERNS)` (main.md:2464), and say once in `main.md` that a page opened from another is governed by its opener's store.
- **Removes.** Two message sends, one constant on each platform, one conditional in `main.md`, and the open macOS question behind manual step 117 (a pop-up of a closed opener), which becomes the Linux case by construction.
- **Risk.** (a) The guard's rules (`self.rules.apply`) are then added to the same controller once per view. Whether `addContentRuleList` of a list already added is harmless (my memory: WebKit keeps lists by identifier) is unchecked; P3 makes it a single `add_to` that a governed view could skip. (b) Building on WebKit's configuration unchanged apart from the preferences should keep the opener link at least as well as today (it is closer to WebKit's default), but that, like everything here, is unchecked on a Mac. (c) Whether a shared controller's anchoring script reaches the new page as it does the opener's is expected (one controller, every frame) and unchecked.
- **Test.** The Mac's manual pop-up steps (step 117, the pop-up and anchoring steps). Linux: the `blocklists-popups` and `blocklists-orphan-popups` scenarios unchanged after the `main.md` edit.

### P3. `apply` is `add_to(rule_store)` (both; no output change)
- **Change.** In `main.md`'s `content_view`, `let store = wrapper::rule_store(&view)?; self.rules.add_to(&store);` and pass the store on to `store_for`. Delete `ContentRules::apply` on both platforms (linux.md:679–682, macos.md:372–375).
- **Removes.** Two functions and one error path, and the one place the guard took a different route from the lists.
- **Risk.** None found: on Linux `apply` already is exactly this (linux.md:680); on macOS `view.manager()` is what `rule_store` returns.
- **Test.** `cargo test`; the local-network guard scenarios and `blocklists-*` unchanged.

### P4. Record a minimum macOS and drop the private key (Human to rule)
- **Finding.** KC22's else branch sets `fullScreenEnabled`, which wry itself labels private API. The file already needs macOS 11.3 (`WKDownload`), so the branch serves 11.3–12.2 only. KC23, KC25 and KC28 exist for macOS before 13 (B33's accepted gap). No decision states a minimum.
- **Change.** A decision: minimum macOS 12.3 (drops KC22's branch and its `respondsToSelector`), or 13 (also drops KC23, KC28, `FullScreenWatch::added` and KC25's test, and closes B33).
- **Removes.** One private-API use; with 13, four conditionals and an accepted gap.
- **Risk.** Macs older than the minimum can't run the browser. Below 11.3 they already can't.
- **Test.** A Mac build, and the manual full-screen steps.

### P5. Drop watching behind the boundary (no output change)
- **Change.** Give `build_content` the navigator (`nav`), move `watch_drop` from `mod.md` into `macos.md` (its `build_content` adds the handler to the builder) and Linux's `watch_drops` call into `linux.md`'s `build_content`. Delete the `cfg` in `mod.md` (WC16), the macOS no-op `watch_drops`, and `mod.md:698`.
- **Removes.** The only target-OS `cfg` in shared code (D49), and one no-op item.
- **Risk.** `tests/no_bridge.rs` reads `build_content` and what it calls. A drag handler there should pass (it isn't a bridge), but this is unchecked.
- **Test.** `cargo test` (`no_bridge`); the Linux drop scenarios (D97, D144) unchanged.

### P6. Small redundancies (no output change)
- **Full screen:** drop LC38's `enables_fullscreen() != on` (parity with macOS). Drop `document.fullscreenElement &&` from both exit scripts (LC40, KC29).
- **Names:** WC33's `.min(stem.len())`; WL2 as `floor_char_boundary` (check the Mac's toolchain); WC9 as an `Option` under the two `cfg`s.
- **Downloads:** LC46, decide by `asked.remove(&id)` alone (behaviour changes only in the race where a download fails for another reason after Cancel: it shows Cancelled, as the user asked). KC41, a paused state of its own. KC52, drop the self-test. LC49/KC55, one `plain_encoding(Option<&str>) -> bool` in `mod.md`.
- **Observer:** KC26, drop the weak reference and its `else`.
- **Test.** `cargo test` (the `fitted`/`numbered` unit tests); on Linux the `downloads` and `fullscreen-focus` scenarios unchanged; macOS by the Human.

### P7. `CAN_CANCEL` is true everywhere (small; touches `ui.md`)
- **Change.** `CAN_CANCEL` is `true` on both systems, and WebView2 can cancel too (wry-study §2, Downloads). Delete it and `ui::DownloadsState::cancel` / `state`'s `cancel` parameter (ui.md:1708, 1778).
- **Removes.** One constant per platform, one field, one parameter.
- **Risk.** None found. `CAN_PAUSE` stays (Linux can't pause, D101).
- **Test.** The `ui.md` downloads-state unit tests change their expectations; the `downloads` scenario is unchanged.

WC26 (the last `directly_in`) is left to the Human: unreachable by reading, but it is the guarantee the prose states.

### Questions for the Human, not proposals
- **Q1 (D154 × D101, macOS).** After any flip of the switch, a paused or interrupted download can't be resumed: its view is gone (KC47). Resume stays offered and does nothing. Options: accept and document; show such rows as failed at a flip; resume through another living content view (that changes which site-data store the download continues in, D46).
- **Q2 (D20).** mod.md:657–660: a navigation WebKit reports with no request or URL is allowed by WebKit's default without `judge`. It is recorded, not decided.
- **Q3 (docs).** linux.md:963–968 says what the page cache used to be turned off for (a changelog sentence in a snapshot). mod.md:64–78's item list omits `watch_drops`.

## 5. What I did not check

- Nothing was built or run: no `cargo test`, no suite, no mutants. Each "Test" line is a prediction. macOS isn't compiled here; every macOS row is by reading.
- By memory, unchecked: that WebKitGTK's settings setters return early when unchanged (LC38); that `exitFullscreen()` rejects with nothing full screen (LC40/KC29); that adding the same `WKContentRuleList` twice is harmless (P2); that a navigation response always has a response (KC53).
- P1's bug and WC26/WC33's "never decisive" are reasoned, not reproduced.
- `main.md`, `ui.md` and `unix.md` were read only at the callers named; `assets/content/anchoring.js` (part 1) not again.
- The wry facts cited were read in wry 0.57.1's source; tao was not re-read (I took the wry study's tao findings as given).

# Appendix: every row that isn't plainly "needed"

All the tables above concatenated, with every plainly "needed" row removed (149 remain).

## A. Rows with a change in view (57)

| File | # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|---|
| src/ui.md | UL21 | ui.md:1737 | is this download already listed? | **remove** (with UC81) | none: both wrappers number downloads from a counter |
| src/ui.md | UC43 | ui.md:784 | bracketed IPv6 passes | **could be simpler** (P4): it says the same as the `Host::Ipv6` arm would | url |
| src/ui.md | UC44 | ui.md:788 | `Host::Ipv6(_) => false`, "never true" (ui.md:775–776) | **could be simpler** (P4) | Rust (exhaustive match) |
| src/ui.md | UC47 | ui.md:811–815 | bracketed host cut at `]` | **could be simpler** (P4): its result is used only for IPv6, which UC44 can decide alone | url |
| src/ui.md | UC59 | ui.md:1136 | too narrow → 0.5; NaN → 0.5 | narrow half needed (Rust: `f64::clamp` panics if min > max); **NaN half could be simpler**: the wrapper's pointer x is never NaN, and a NaN ratio is already laid out by UC58 | Rust; NaN: none |
| src/ui.md | UC63 | ui.md:1261 | `navigate` dropped if > 8 KiB or blank | **remove** (P2): main's `user_address` already refuses input > `MAX_URL` (main.md:1662), `normalize_input` already refuses blank (ui.md:683), and the bar never sends blank (index.html:282) | none (a third copy) |
| src/ui.md | UC64 | ui.md:1262–1266 | download message dropped unless its id is `d<n>` | **remove** (P3): main checks the same id again with `download_id` and does nothing on `None` (main.md:830, 835, 864) | none (a second copy) |
| src/ui.md | UC71 | ui.md:1527 | a drag with no pair moves nothing | **could be simpler** (P6): main places the divider only for a pair, and a ratio set on a single row is reset by UC69 when a pair is shown | none |
| src/ui.md | UC74 | ui.md:1581 | `empty_page`: 5 terms over the bar page | **could be simpler** (P1): it re-derives `Page::is_launcher` from the view; its `requested` term is always true for every running web page | D118 |
| src/ui.md | UC80 | ui.md:1736 | `Started` handled apart | **could be simpler** (P5): one `match` | none |
| src/ui.md | UC81 | ui.md:1737 | a second `Started` for the same id | **remove** (P5): `follow` takes a fresh number every time on both systems (wrapper/linux.md:1295–1298, wrapper/macos.md:977–982) | none (our own wrapper) |
| src/ui.md | UC83 | ui.md:1747 | `Started => {}` arm, unreachable | **could be simpler** (P5) | Rust (exhaustive) |
| assets/chrome/index.html | BC9 | index.html:146 | reload disabled: `state.terminal \|\| (!url && !loading)` | **could be simpler** (P7): a terminal's state always has `url: ""` and `loading: false` (main passes `BarPage::default()` for anything not a web page, main.md:1941–1951), so the second half already covers it | none |
| assets/chrome/index.html | BC12 | index.html:153 | `state.trusted === true` | **remove** (P7): vestige of D121's greyed shield, when `trusted` could be `null` (ui.tests.md:3884–3888 says so). It is a `bool` now and the test asserts a JSON boolean | none since D154 |
| assets/chrome/index.html | BC13 | index.html:164 | field opens empty for a terminal or `about:blank` | **could be simpler** (P7): the terminal half is redundant as BC9; the `about:blank` half is a second `about:blank` rule beside UC91, and they disagree after a commit: the display shows `about:blank`, the field opens empty | none (second copy of UC91) |
| assets/chrome/index.html | BC17 | index.html:225 | set a property only if it differs | **could be simpler** (low, unverified): BC16 is what keeps the click; setting `hidden` or `title` to the same value is a no-op | none recorded |
| assets/chrome/index.html | BC21 | index.html:230 | Pause shown only while running, on macOS | **against the standing rule** (P8): buttons appear and disappear | rule of D121 |
| assets/chrome/index.html | BC22 | index.html:231 | Resume shown only while paused, on macOS | **against the standing rule** (P8) | rule of D121 |
| assets/chrome/index.html | BC23 | index.html:232 | Cancel shown only while running or paused | **against the standing rule** (P8) | rule of D121 |
| 1. Loops (51) | ML10 | main.md:1747 | is the focused page shown | **remove** (goes with MC93) | none |
| 2. Conditionals (236 rows) | MC7 | main.md:374 | a terminal is also told to focus xterm | **could be simpler**: fold into MC6 as a third arm (one match, no `if let`) | engine (the page having the keyboard doesn't put it in the terminal, main.md:340–343) |
| 2. Conditionals (236 rows) | MC15 | main.md:675–678 | trigger to its name | **could be simpler**: the same match is at main.md:3682; one `Trigger::name` | none needed |
| 2. Conditionals (236 rows) | MC25 | main.md:830 | Pause: the id's number | **could be simpler**: never false: `ui::parse` already drops a Pause, Resume or Cancel whose id fails `download_id` (ui.md:1262–1263) | none (re-checks someone else's check) |
| 2. Conditionals (236 rows) | MC26 | main.md:836 | Resume: the same | **could be simpler**, as MC25 | none |
| 2. Conditionals (236 rows) | MC28 | main.md:852 | push the pane only when it opens | **could be simpler (unchecked)**: the pane is pushed on every change while closed too (`apply`, `committed`, `Title`, `save`), and `PaneState` has no open flag, so the push on opening resends the same state, unless a hidden pane runs no script, which nothing records | none |
| 2. Conditionals (236 rows) | MC51 | main.md:1196–1198 | drops only on a launcher | **remove**: never decisive. Only `build_launcher` gives a view the `Dropped` sender (wrapper/mod.md:469–477), with that view's key; `is_current` has confirmed the key is the running view, which `open_launcher` inserted as `Running::Launcher`. `Navigator::dropped` refuses a non-launcher anyway (ui.md:404–407) | none (a second copy of two others' checks) |
| 2. Conditionals (236 rows) | MC72 | main.md:1394 | load only if the page has an address | **remove**: never false since D118 (51bb463): `open` sends a web page with no address to `open_launcher` (MC70; `is_launcher` is `Kind::Page && url.is_empty()`, ui.md:149), so `open_page` always gets one. See P2 | none (vestige of the empty content page before the launcher) |
| 2. Conditionals (236 rows) | MC93 | main.md:1747 | the focused page is shown | **remove**: never decisive. `focused_page` is a page of the selected row (ui.md:267–271, 522–525) and `shown` is the selected row's pages (ui.md:277–280) | none |
| 2. Conditionals (236 rows) | MC107 | main.md:1954 | the state didn't serialize | **could be simpler**: `serde_json::to_string` of a derived struct of strings and bools can't fail; `.expect`, as main.md:3169 and 3191 do. Today a failure would leave `bar_seq` and `last_bar` advanced for a state never sent | none |
| 2. Conditionals (236 rows) | MC110 | main.md:2000 | the downloads' state serialized | **could be simpler**, as MC107 | none |
| 2. Conditionals (236 rows) | MC111 | main.md:2015 | the pane's state serialized | **could be simpler**, as MC107 | none |
| 2. Conditionals (236 rows) | MC120 | main.md:2377 | the record's rule count ≤ `MAX_RULES` | **remove** (P3) | none: added by T10 review 1 (cdabb39, "the kept set's cap"); no decision asks for it |
| 2. Conditionals (236 rows) | MC121 | main.md:2378–2380 | report a record over the cap | **remove** (P3) | none |
| 2. Conditionals (236 rows) | MC134 | main.md:2498 | the store already has the new set | **remove**: never decisive. `refresh_blocking` has one caller (main.md:3044), right after `installed` is set to a new `Rc` (3041), with no store made in between; each store is in `stores` once (pushed only when made, main.md:2475; an opener's store is returned without a push) | none |
| 2. Conditionals (236 rows) | MC150 | main.md:2677 | `fetch != self.lists.fetch` | **remove** (P1): never decisive under D153 | none: vestige of the restart D153 replaced ("kill a hung helper at the next fetch", cdabb39) |
| 2. Conditionals (236 rows) | MC151 | main.md:2677 | `!matches!(stage, Downloading)` | **remove** (P1): never decisive; MC155 is the one check needed | as MC150 |
| 2. Conditionals (236 rows) | MC169 | main.md:2864 | the helper's stdout | **could be simpler**: never false (`Stdio::piped()`, main.md:2822); `.expect` | none |
| 2. Conditionals (236 rows) | MC177 | main.md:2952–2954 | the helper is this round's (`h.pid == pid`) | **remove** (P1): never decisive under D153 | none: vestige of the hung helper ended at the next fetch (cdabb39) |
| 2. Conditionals (236 rows) | MC180 | main.md:2959–2961 | delete the files unless compiled | **could be simpler** (P5) | — |
| 2. Conditionals (236 rows) | MC216 | main.md:3499 | `exit` | **could be simpler**: its body (save, log `exit`) repeats `Hooks::pass`'s (main.md:3321–3324); one function | test-only |
| 2. Conditionals (236 rows) | MC232 | main.md:3682–3685 | trigger name | **could be simpler**: the same match as MC15 | test-only |
| 2. Conditionals (236 rows) | MC233 | main.md:3709 | `ready_once`: the first Ready | **could be simpler** (P6): in a plain build it sets a flag nothing reads and calls a `chrome_nav` that does nothing | test-only in effect, but in the plain build (D59) |
| src/wrapper/mod.md | WL2 | mod.md:873–875 | step back to a character boundary | could be simpler: `let end = stem.floor_char_boundary(MAX_NAME - fixed - ext.len());` (stable on the rustc 1.97 here, checked by compiling a one-liner; the Mac's toolchain unchecked) | D136 |
| src/wrapper/mod.md | WC9 | mod.md:477 | `.filter(\|s\| !s.is_empty())`: no script in a plain build | could be simpler: `launcher_test_hooks()` returns `Option<String>` under its two `cfg`s, and the filter goes | test-hooks |
| src/wrapper/mod.md | WC16 | mod.md:690–691 | `#[cfg(target_os = "macos")]` drag handler in shared code | **could be simpler**: the only target-OS `cfg` in the shared document. Platform code belongs behind the boundary (D49, mod.md:12–16). Move `watch_drop` into `macos.md` and give `build_content` the navigator (P5) | D49 (against it), wry (macOS sees drops only through its handler) |
| src/wrapper/mod.md | WC26 | mod.md:797 | last check: the path is a plain name in the folder | **could be simpler**: never false by reading. The kept branch already passed `directly_in` against the same folder (WC22, WC24's third test); the rewritten branch is `folder.join(fitted(plain))`, and `fitted` of a plain name is plain (no separator, not `.`/`..`, not empty; checked against `ui.md:1804`). It is a belt, which the prose (mod.md:780–784) states as the guarantee. Human's call | D123 |
| src/wrapper/mod.md | WC33 | mod.md:872 | `.min(stem.len())` | **could be simpler**: never decisive. `whole.len()` is always `name.len() + suffix.len()`, so reaching here means the room `MAX_NAME − fixed − ext` is less than `stem.len()` in both arms (arithmetic, not run) | D136 |
| src/wrapper/linux.md | LC38 | linux.md:1034 | set full screen only when it differs | **could be simpler**: macOS sets it unconditionally (KC22); WebKitGTK's `webkit_settings_set_*` setters return early when the value is unchanged (my memory of `WebKitSettings.cpp`, not checked here). Parity without a reason | none |
| src/wrapper/linux.md | LC40 | linux.md:1106 | JS `document.fullscreenElement &&` | **could be simpler**: `exitFullscreen()` with nothing full screen returns a rejected promise, which the `.catch` already swallows (HTML standard, by memory) | none |
| src/wrapper/linux.md | LC46 | linux.md:1313–1315 | cancelled only if the error says so **and** the user asked | **could be simpler**: `asked.borrow_mut().remove(&id)` alone decides. Only `cancel` puts an id in the set, and wry's refusal never does. As written, the short-circuit leaves the id in the set for ever when a download fails for another reason after Cancel was pressed (a leak of one `u64`, reading only) | D101 |
| src/wrapper/macos.md | KC1 | macos.md:172–185 | a new page: own preferences, and a new, empty user content controller | preferences **needed** (D20/D77: full screen per page; engine claim unchecked on a Mac). The controller **could be simpler**: wry 0.57.1 already shares an opener's controller safely (`CONTROLLER_REF_COUNT`: it skips its init scripts and IPC handler for a shared controller and removes the handler only with the last view; wry source). Each reason the prose gives (macos.md:149–158) is then met another way (P2) | D126; wry |
| src/wrapper/macos.md | KC13 | macos.md:388 | `OPENER_GOVERNS = false` | **could be simpler**: true, as on Linux, once the new page shares its opener's controller (P2). Then the constant is the same everywhere and goes | D154; engine (unchecked on a Mac, manual step 117) |
| src/wrapper/macos.md | KC26 | macos.md:684 | `weak.load() else return` | could be simpler: never fails while KVO can call it. The observer's ivars hold the same view strongly (macos.md:699), and the watch holds the observer | none |
| src/wrapper/macos.md | KC29 | macos.md:728 | JS `document.fullscreenElement &&` | could be simpler (as LC40) | none |
| src/wrapper/macos.md | KC41 | macos.md:1060, 1087, 1106 | an empty `NSData` stands for "paused, no data yet"; `length() > 0` tests tell it apart | could be simpler: a state of its own (`paused: Option<Option<Retained<NSData>>>`, or an enum) says it outright. Two of the three length tests go. Low | — |
| src/wrapper/macos.md | KC48 | macos.md:1115–1120 | the resumed download takes its entry's place | **bug (reading only)**: `report(Running)` is outside the `if let`. A download cancelled while its resume is in flight is reported Running again, and the new `WKDownload` runs unfollowed (no entry, so Cancel can't reach it and wry's end hook finds nothing). P1 | — |
| src/wrapper/macos.md | KC52 | macos.md:1311 | keep wry's download delegate unless it is the front itself | could be simpler: the self-test is never decisive. No path sets the front as a download's delegate before `take_download` (resume sets it directly, macos.md:1113). The `if let` is needed (wry may give none, and the one kept serves every download) | D124 |

## B. Needed, with a qualification (92)

| File | # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|---|
| src/ui.md | UL3 | ui.md:279 | the shown row's page ids (≤2) | needed (trivial) | D37 |
| src/ui.md | UL12 | ui.md:752 | `AT_SCHEMES` membership | needed (see UC40) | Familiarity |
| src/ui.md | UL18 | ui.md:1285 | every pane id has the id form | needed (see UC65) | D7 |
| src/ui.md | UC3 | ui.md:243 | count only valid ids | needed: version-1 rows reach `from_rows` with row id `""` (ui.md:2024), and `id[1..]` would panic | D44, D79 |
| src/ui.md | UC4 | ui.md:244 | `parse::<u64>().ok()` | needed (never `None` after UC3; trivial) | Rust |
| src/ui.md | UC7 | ui.md:278 | selected row's index | needed (trivial; `focus_at` would do the same) | D54 |
| src/ui.md | UC40 | ui.md:750–752 | `user:pass@host` read as credentials, not as scheme `user:` (3 terms, a list of 9) | needed: without it `user:pass@host` parses as a non-special URL with no credentials, `viewer::check` allows it (viewer.md:82–96), and it goes to the engine with no notice; with it the user gets the Credentials notice. The list is the only way to tell `mailto:a@b.c` apart. Minor: `file` and `blob` look never decisive (`file://` is caught by the `//` term; a `blob:https://…` authority ends at its first `/`) | Familiarity, D20 |
| src/ui.md | UC48 | ui.md:812, 814 | `split().next().unwrap_or("")` | needed (never taken; Rust) | Rust |
| src/ui.md | UC65 | ui.md:1279–1285 | every pane id has the id form | needed (D7), though not decisive: an unknown id already changes nothing (ui.md:85). Human's call whether D7 asks for form checks where lookup already fails safe | D7 |
| src/ui.md | UC67 | ui.md:1418–1423 | refusal reason → sentence | needed (a table) | D20, D9 |
| src/ui.md | UC75 | ui.md:1593 | unchanged and no notice: not sent | needed (also keeps the bar from re-opening the launcher's field after Escape, index.html:255) | D57 (notices), D118 |
| src/ui.md | UC76 | ui.md:1604–1610 | pane detail: Terminal / Local file / host / Empty / Empty | needed (the `Ok`-no-host and `Err` arms say the same; trivial) | D90 |
| src/ui.md | UC82 | ui.md:1744 | unknown or ended: no change | needed: one place for late events from both wrappers (Linux guards finished-after-failed itself, wrapper/linux.md:1320; macOS progress is a KVO observer, wrapper/macos.md:1146, which I did not check stops at the end) | D101, D128 |
| src/ui.md | UC84 | ui.md:1749 | path with no last part | needed (types; "never given") | Rust |
| src/ui.md | UC91 | ui.md:1942–1943 | before any commit; `about:blank` shows empty | needed (engine: a new view reports `about:blank` before its first load; my reading of the test at ui.tests.md:2986–2995, not checked in the engine). See BC13 | engine |
| assets/chrome/index.html | BL1 | index.html:128–132 | binary search for the longest cut that fits | needed as built. A CSS-only version (`text-overflow` per run, `flex: none` on the domain) could cut the end; cutting `before` from its start needs `direction: rtl`, which moves the trailing `.` of `https://mail.` under bidi. Not worth changing | D35 (the domain is never cut) |
| assets/chrome/index.html | BL3 | index.html:290 | `dragover`, `drop` ignored | needed (trivial) | D7 |
| assets/chrome/index.html | LL1 | launcher.html:44 | the same, capture phase | needed (trivial) | D7, D118 |
| assets/chrome/index.html | BC14 | index.html:170 | deactivate when already closed | needed (harmless either way) | — |
| assets/chrome/index.html | BC16 | index.html:197 | a download's row made once | needed (a remade button loses the click) | engine (DOM) |
| assets/chrome/index.html | BC25 | index.html:235 | "No downloads yet" | needed (text, not a button) | D104 |
| assets/chrome/index.html | BC26 | index.html:248 | show a notice | needed for now; it shows inside the address field (index.html:61, 88), against "addresses belong in the address bar". D141 moves it, built in M5: scheduled, not new | D57, D141 |
| assets/chrome/index.html | BC31 | index.html:282 | blank input not sent | needed (keep this one; P2 removes Rust's copy) | Familiarity |
| assets/chrome/index.html | BCS | index.html:25–27, 35, 47–49, 55, 64 | `:hover:not(:disabled)`, `:disabled`, `[aria-expanded]` ×2, `[aria-pressed]`, `:focus`, `:last-child`, `[hidden]` | needed (standard state styling) | Familiarity |
| 1. Loops (51) | ML19 | main.md:2414 | delete every other set's folder of texts | needed: a failed `save_kept` (main.md:3038) advances the set number in memory only, so more than one leftover folder is possible | none named; follows from keeping texts per set (crash safety, D137) |
| 1. Loops (51) | ML36 | main.md:3183 | `&String` to `&str` for the converter | needed (trivial; the converter's signature) | none needed |
| 2. Conditionals (236 rows) | MC2 | main.md:152 | the hooks said exit | needed; never true in a plain build (`Hooks::pass` is always `Wait`, main.md:3356) | test-only path |
| 2. Conditionals (236 rows) | MC11 | main.md:544 | no platform data folder: use `.` | needed (some answer is), but **the fallback is no decision's** | none: OS (`dirs::data_dir` is `None` without a home); `.` is a guess. Human may rule (exit as at main.md:587, or keep) |
| 2. Conditionals (236 rows) | MC27 | main.md:864 | Cancel: the same | needed as long as the `download-cancel` test step (main.md:3445) passes raw text; never false for the bar's message | as MC25 |
| 2. Conditionals (236 rows) | MC36 | main.md:978 | apply only a change | needed. Note: an action that changes nothing clears the pane's notice in `ui` (MC34) but doesn't push it; whether the pane hides it itself I didn't check | the navigator's answer |
| 2. Conditionals (236 rows) | MC40 | main.md:1042–1046 | left / right / not shown | needed (the `None` arm: a click queued before the row changed) | D38 |
| 2. Conditionals (236 rows) | MC46 | main.md:1126 | only a web page has an address | needed (binds; never false: `UrlChanged` and a finish come only from content views) | — |
| 2. Conditionals (236 rows) | MC48 | main.md:1152 | the view is a launcher | needed (binds `l`; never false: only a launcher's view sends its messages, with its key, and `is_current` passed) | — |
| 2. Conditionals (236 rows) | MC60 | main.md:1255 | the view is a terminal | needed (binds; never false, as MC48) | — |
| 2. Conditionals (236 rows) | MC62 | main.md:1267 | the view is a terminal | needed (binds; never false) | — |
| 2. Conditionals (236 rows) | MC69 | main.md:1336 | the page exists | needed (binds; never false: `apply` passes shown ids) | — |
| 2. Conditionals (236 rows) | MC83 | main.md:1662 | not longer than a URL may be | needed for drops (typed text is already capped by `ui::parse`, main.md:1654–1656) | — |
| 2. Conditionals (236 rows) | MC86 | main.md:1685 | the page has a web view | needed (binds; never false: callers checked or just inserted it) | — |
| 2. Conditionals (236 rows) | MC90 | main.md:1737 | (the same filter) the page is shown | needed (a row selected while a page is full screen) | D20 |
| 2. Conditionals (236 rows) | MC100 | main.md:1883 | the full-screen page's view | needed (binds; never false: `stop` clears `full_screen` with the view) | — |
| 2. Conditionals (236 rows) | MC104 | main.md:1915 | leaving clears only the page recorded | needed (on macOS a second page can enter while the first is in WebKit's window, MC102; then the first's `Left` mustn't clear it). Unchecked in the suite | D20 |
| 2. Conditionals (236 rows) | MC124 | main.md:2413 | the folder is readable | needed (none at a first launch) | — |
| 2. Conditionals (236 rows) | MC132 | main.md:2494 | no swap while trusted | needed (its other case, no set at all, is never decisive: the only caller has just set one) | D154 |
| 2. Conditionals (236 rows) | MC153 | main.md:2683–2689 | a 304 for a list with no text in force | needed: only a server answering 304 to an unconditional request reaches it (external input) | D120 B (use only what is whole) |
| 2. Conditionals (236 rows) | MC155 | main.md:2705 | the round is downloading | needed (binds; with P1 it is the one guard) | D153 |
| 2. Conditionals (236 rows) | MC157 | main.md:2722 | a set in force to write the checks beside | needed (binds; never false: a 304 is used only with a check, which only a kept set gives) | — |
| 2. Conditionals (236 rows) | MC178 | main.md:2955 | the round is compiling | needed (binds; with P1 the one guard) | D153 |
| 2. Conditionals (236 rows) | MC183 | main.md:3025 | the round is loading | needed (binds; never false) | D153 |
| 2. Conditionals (236 rows) | MC184 | main.md:3026–3028 | WebKit's answer is in the slot | needed (binds; never false: `Loaded` is sent after the slot is filled, by an `FnOnce`; the slot exists because `ContentRules` isn't `Send`) | — |
| src/wrapper/mod.md | WC2 | mod.md:389 | a setup script, if given | needed (terminal; launcher in test builds) | D7 (terminal's paste limit), test-hooks |
| src/wrapper/mod.md | WC8 | mod.md:441 | `let _ =` on send | needed (fails only after the loop ends) | none |
| src/wrapper/mod.md | WC13 | mod.md:582 | request's host is `localhost` | needed (defence in depth, and keeps one origin for `TERMINAL_CSP`) | D7 |
| src/wrapper/mod.md | WC15 | mod.md:621–632 | the closed list of bundled files (7 arms + none) | needed (a list is the purpose) | D7 |
| src/wrapper/mod.md | WC20 | mod.md:789–790 | wry's folder: `dirs`, else the working folder | needed (to know where wry put it) | wry |
| src/wrapper/mod.md | WC24 | mod.md:794 | rewrite if not plain, too long, or not the Downloads folder | needed (one rule, three reasons) | D112, D123, D136 |
| src/wrapper/mod.md | WC38 | mod.md:1211 | `let _ =` on `set_bounds` | needed (wry never errs there; checked in wry source, `set_bounds` returns `Ok(())`) | wry |
| src/wrapper/mod.md | WC39 | mod.md:1110 | `.expect` the script is UTF-8 | needed (a compile-time asset) | — |
| src/wrapper/linux.md | LL3 | linux.md:1465–1474 | read the body piece by piece (`read_body` calls itself) | needed: a whole-body read (`send_and_read_async`) would hold the whole body before any cap | D103 |
| src/wrapper/linux.md | LC2 | linux.md:137 | redraw only when the rectangle changed | needed (spares a redraw of both views at every layout pass) | none (cost) |
| src/wrapper/linux.md | LC3 | linux.md:156 | the view's parent is the `Fixed` | needed (defensive: always true, wry `put`s the view in the `Fixed` it is built in, `add_to_container`) | wry |
| src/wrapper/linux.md | LC5 | linux.md:202 | the container has a GDK window | needed (not before it is realized) | engine (GTK) |
| src/wrapper/linux.md | LC6 | linux.md:239 | the strip has a GDK window at realize | needed (defensive) | engine (GTK) |
| src/wrapper/linux.md | LC11 | linux.md:364 | no user content manager → error | needed (defensive) | wry (`InitScriptError`) |
| src/wrapper/linux.md | LC13 | linux.md:437 | stop the window's focus move while the focused page holds the keyboard | needed (`held.is_some()` keeps `None == None` from stopping it) | D38 |
| src/wrapper/linux.md | LC31 | linux.md:760–779 | compile or load | needed (one `start` for both) | — |
| src/wrapper/linux.md | LC32 | linux.md:831–839 | error, no filter, or the filter | needed (the middle arm is the API's "can't happen", recorded in prose) | engine (WebKitGTK API) |
| src/wrapper/linux.md | LC35 | linux.md:911–916 | `forget`: the `CString`s make, else nothing | needed (defensive) | — |
| src/wrapper/linux.md | LC37 | linux.md:1033 | the view has settings | needed (defensive) | — |
| src/wrapper/linux.md | LC41 | linux.md:1139 | the view has a back-forward list | needed (defensive) | — |
| src/wrapper/linux.md | LC44 | linux.md:1258 | the view has a context | needed (defensive) | — |
| src/wrapper/linux.md | LC49 | linux.md:1334–1337 | promised: a length, `> 0`, no encoding but `identity` | needed. The encoding rule is written again in macos.md:1336–1339 (KC55) | D128; engine (0 is "not said") |
| src/wrapper/linux.md | LC52 | linux.md:1410 | the message has request headers | needed (defensive) | — |
| src/wrapper/linux.md | LC60 | linux.md:1536 | same deadline already armed → nothing | needed (main calls it every pass) | test-hooks |
| src/wrapper/linux.md | LC62 | linux.md:1553 | the view has settings | needed (defensive) | — |
| src/wrapper/linux.md | LC68 | linux.md:614–616 | `take_drops` is the builder unchanged | needed (the boundary's item; macOS's does work) | D49 |
| src/wrapper/macos.md | KL7 | macos.md:1048 | cancel: find by id | needed (a `Vec` because KL5/KL6 need oldest-first) | — |
| src/wrapper/macos.md | KL12 | macos.md:1115 | resumed: find by id | needed (but see KC48, a bug) | — |
| src/wrapper/macos.md | KC8 | macos.md:267 | in a window, the view's window, and inside | needed (`!is_null` keeps a view in no window from matching a windowless event) | D38 |
| src/wrapper/macos.md | KC12 | macos.md:373 | `apply` always `Ok` | needed for the shared signature, but see P3 (`apply` is `add_to(rule_store)` on both) | — |
| src/wrapper/macos.md | KC14 | macos.md:398 | `rule_store` always `Ok` | needed (shared signature) | — |
| src/wrapper/macos.md | KC17 | macos.md:440 | `done` only the first time | needed (the block is `Fn`) | engine (called once) |
| src/wrapper/macos.md | KC22 | macos.md:593–600 | public setter on macOS 12.3+, else the `fullScreenEnabled` key | needed for 11.3–12.2 only (the file already needs 11.3 for `WKDownload`). **The else branch is private API**: wry's own comment calls `fullScreenEnabled` "a private KVC key" (wkwebview/mod.rs:427). By the trust model a package's non-stable features are untrusted (WHY "The trust model"). No decision records a minimum macOS. P4 | OS; against the trust model |
| src/wrapper/macos.md | KC28 | macos.md:702–712 | observe only if the property exists | needed. Same test as KC23 | OS; B33 |
| src/wrapper/macos.md | KC32 | macos.md:860–862 | its folder as UTF-8, else wry | needed. Edge: `file:///` has no parent and goes to wry, which loads nothing for `file:` (reading; unchecked). APFS names are UTF-8, so the `to_str` failure is unreachable | D88 |
| src/wrapper/macos.md | KC33 | macos.md:863 | the URL parses as an `NSURL`, else wry | needed (defensive) | — |
| src/wrapper/macos.md | KC36 | macos.md:1010 | report the path if a followed download got it | needed (defensive) | — |
| src/wrapper/macos.md | KC37 | macos.md:1017 | predicate: same address, not paused; none → ignore | needed (passes over a paused or cancelled one) | wry |
| src/wrapper/macos.md | KC47 | macos.md:1109 | its view still exists | needed (engine: resume goes through a view). **Question Q1**: since D154 a flip of the switch ends every web page, so every paused download is unresumable after any flip, while Resume is still offered and does nothing | engine; D154 |
| src/wrapper/macos.md | KC53 | macos.md:1329 | a response | needed (defensive: a navigation response always has one) | — |
| src/wrapper/macos.md | KC55 | macos.md:1336–1339 | no encoding, empty, or `identity` | needed; **redundant with LC49**: one rule written twice. P6 | D128 |
| src/wrapper/macos.md | KC56 | macos.md:1366, 1374 | pass the download on to wry's navigation delegate | needed (defensive: wry always sets one) | D124 |
| src/wrapper/macos.md | KC61 | macos.md:561 | the view has a front piece | needed (defensive: every content view gets one in `build_content`) | D124 |
