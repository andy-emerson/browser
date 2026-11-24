# Review: the block-list converter and scroll anchoring (after M4)

Reviewer pass, truth-seeking. No edits, no commits. Everything below is a
claim for the Human to rule on; each says what it rests on.

Sources read:
- `m4/t11:src/blocklist.md` (2,169 lines; commit 10d57aa), `m4/t11:src/blocklist.tests.md` (833 lines).
- `m4/merge:assets/content/anchoring.js` (315 lines; commit f7ef6da).
- `/home/claude/WHY.md` D110, D117, D119, D120, D125, D127, D129, D132, D134, D135, D140, D146; `/home/claude/WHAT.md` (no M4 text on either part yet).
- Brave's adblock 0.13.5 from the cargo cache (`~/.cargo/registry/src/index.crates.io-*/adblock-0.13.5/src/`: `content_blocking.rs`, `lists.rs`, `filters/network.rs`, `filters/abstract_network.rs`, `filters/cosmetic.rs`). I checked "Brave" verdicts below against that source, function by function.
- Today's lists as the T7 copy holds them (`/home/claude/t7/lists/`, EasyList version 202611152135) and Brave's rules for them (`el.json`, `ep.json`), for counts.

Verdict key: **needed** (the purpose needs it and nothing simpler gives about the same output); **could be simpler**; **remove**. Justification: **Brave** (reproduces 0.13.5, checked against its source), **WebKit** (a WebKit limit), **Dnn**, or **none**.

---

## 1. `src/blocklist.md`

### 1a. Loops (31)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| L1 | blocklist.md:183 | each list | needed | Brave (`into_content_blocking`) |
| L2 | blocklist.md:184 | each line | needed | Brave |
| L3 | blocklist.md:194 | collect `$badfilter` identities | needed | Brave, D117 (no `$badfilter` line in today's lists, so it changes nothing today) |
| L4 | blocklist.md:200 | each network filter | needed | Brave |
| L5 | blocklist.md:206 | each rule of a filter (one, or two when split) | needed | Brave |
| L6 | blocklist.md:215 | each cosmetic filter | needed | Brave |
| L7 | blocklist.md:294 | a second `#` within 4 bytes | needed | Brave (`detect_filter_type`) |
| L8 | blocklist.md:682–689 | split `$domain=` values, drop regexes | needed | Brave |
| L9 | blocklist.md:703 | `$removeparam` name characters | could be simpler (goes with P2) | Brave |
| L10 | blocklist.md:716 | each option | needed | Brave |
| L11 | blocklist.md:794–811 | `$method=` values | needed (identity only: methods convert as if absent) | Brave |
| L12 | blocklist.md:828 | `validate_options` | could be simpler (goes entirely with P2) | Brave |
| L13 | blocklist.md:920 | sort `$domain=` into allowed / negated | needed (read only by the `$badfilter` identity and the "has domains" test) | Brave, D117 |
| L14 | blocklist.md:947 | `*` or `^` in pattern | needed | Brave |
| L15 | blocklist.md:951 | any capital (to avoid a copy) | needed (trivial) | Brave |
| L16 | blocklist.md:979 | apply each option | needed | Brave |
| L17 | blocklist.md:1086 | apply each method | needed (identity only) | Brave |
| L18 | blocklist.md:1397 | cosmetic sites before `#` | needed | Brave |
| L19 | blocklist.md:1434 | check each cosmetic site | needed | Brave |
| L20 | blocklist.md:1473 | the three action tokens | needed | Brave (`parse_after_sharp_nonscript`) |
| L21 | blocklist.md:1650–1653 | rule all ASCII | needed (selector and url-filter parts; see C94) | Brave, WebKit |
| L22 | blocklist.md:1742 | site-name bytes WebKit reads | needed | D120 |
| L23 | blocklist.md:1783 | escape regex specials | needed | Brave (its regex replace, done by hand) |
| L24 | blocklist.md:1796 | split at `^`, join with separator class | needed | D146 |
| L25 | blocklist.md:1935 | each `$domain=` value, re-read from the line | needed | Brave |
| L26 | blocklist.md:1956 | drop unreadable exception names | needed | D134 |
| L27 | blocklist.md:1960 | refuse unreadable "only on" names | needed | D120 |
| L28 | blocklist.md:1982–2003 | type bits to WebKit types | needed | Brave |
| L29 | blocklist.md:2123 | cosmetic sites again | needed | Brave |
| L30 | blocklist.md:2139 | drop unreadable cosmetic exception names | needed | D134 |
| L31 | blocklist.md:2143 | refuse unreadable cosmetic names | needed | D120 |

No loop could be replaced by something loop-free with about the same output. Two loops (L9, L12) exist only for options that are never converted (P2).

### 1b. Conditionals (144 decision points; match tables of pure aliases counted as one row)

**convert, parse_filter, detect_filter_type**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| C1 | blocklist.md:185–189 | network / cosmetic / neither | needed | Brave |
| C2 | blocklist.md:194 | is a `$badfilter` | needed | Brave, D117 |
| C3 | blocklist.md:201 | `bad_filter_ids.contains(id) \|\| is_badfilter()` | **could be simpler**: the second half is never decisive. `get_id` clears `BAD_FILTER` (blocklist.md:892), so every `$badfilter`'s own identity is in the set and the first half already skips it | Brave (same redundancy upstream, lists.rs:333) |
| C4 | blocklist.md:204 | converted or not | needed | Brave |
| C5 | blocklist.md:207–210 | exceptions go last | needed | Brave (WebKit's `ignore-previous-rules` only undoes earlier rules) |
| C6 | blocklist.md:216 | cosmetic converted or not | needed | Brave |
| C7 | blocklist.md:217–220 | cosmetic: exception or other | **remove**: `cosmetic_rule` only ever writes `CssDisplayNone` (blocklist.md:2159), so the `IgnorePreviousRules` arm never runs. Push straight to `other_rules` | Brave (vestigial upstream too) |
| C8 | blocklist.md:226 | add first-party document exception | needed | Brave |
| C9 | blocklist.md:252 | empty line | needed | Brave |
| C10 | blocklist.md:252 | NUL anywhere | needed | D129 |
| C11 | blocklist.md:256–260 | dispatch by kind | needed | Brave |
| C12 | blocklist.md:280–283 | comment, header, one char (4 conditions) | needed | Brave |
| C13 | blocklist.md:288 | `\|` or `@@\|` start | needed | Brave |
| C14 | blocklist.md:292–296 | `##`-like within 4 bytes | needed | Brave |
| C15 | blocklist.md:299 | AdGuard `$$` | needed | Brave |
| C16 | blocklist.md:330 | `set(on)` | needed | Brave (`bitflags` semantics) |

**Network parsing**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| C17 | blocklist.md:558 | `@@` exception | needed | Brave |
| C18 | blocklist.md:564 | options after last `$` | needed | Brave |
| C19 | blocklist.md:570–578 | `\|\|` / `\|` left anchor | needed | Brave |
| C20 | blocklist.md:580–582 | right anchor; `filter_index_end > 0 &&` | **could be simpler**: implied by `end > start` (start ≥ 0) | Brave (same upstream) |
| C21 | blocklist.md:684 | `~` domain | needed | Brave |
| C22 | blocklist.md:688 | drop `/regex/` domains | needed | Brave |
| C23 | blocklist.md:690 | none left | needed | Brave |
| C24 | blocklist.md:703 | plain `$removeparam` name | could be simpler (P2) | Brave |
| C25 | blocklist.md:717 | negated option | needed | Brave |
| C26 | blocklist.md:720 | `name=value` | needed | Brave |
| C27 | blocklist.md:722–782 | option table, 52 arms (names, aliases, refused negations) | needed, except the 9 arms for `redirect`/`rewrite`/`redirect-rule`/`csp`/`removeparam`/`generichide`/`ghide`, which exist only to be refused later (P2) | Brave |
| C28 | blocklist.md:740, 747 | empty redirect value | could be simpler (P2) | Brave |
| C29 | blocklist.md:752 | `$csp` value or none | could be simpler (P2) | Brave |
| C30 | blocklist.md:755, 758 | empty / non-plain removeparam | could be simpler (P2) | Brave |
| C31 | blocklist.md:797 | `~method` | needed (identity only) | Brave |
| C32 | blocklist.md:801–809 | GET / HEAD / POST else ignored | needed (identity only) | Brave |
| C33 | blocklist.md:812 | no method left | needed | Brave |
| C34 | blocklist.md:829–836 | csp / content type / modifier | could be simpler (P2) | Brave |
| C35 | blocklist.md:838 | csp with content types | could be simpler (P2) | Brave |
| C36 | blocklist.md:841 | more than one modifier | could be simpler (P2) | Brave |
| C37 | blocklist.md:921 | allowed vs negated domain | needed | Brave, D117 |
| C38 | blocklist.md:928, 933 | later `$domain=` replaces a half only if it has that kind | needed (identity) | Brave, D117 |
| C39 | blocklist.md:951 | lowercase only if a capital | needed (trivial) | Brave |
| C40 | blocklist.md:974 | exception bit | needed | Brave |
| C41 | blocklist.md:977 | has options | needed | Brave |
| C42 | blocklist.md:1044–1099 | apply option, 28 arms | needed, except the `Redirect`, `RedirectRule`, `Removeparam`, `Csp`, `Generichide` arms (P2) | Brave |
| C43 | blocklist.md:1092 | method on / off | needed (identity) | Brave |
| C44 | blocklist.md:1103 | type on / off | needed | Brave |
| C45 | blocklist.md:1150 | negated type implies all network types (not for removeparam) | needed; the `!IS_REMOVEPARAM` half goes with P2 | Brave |
| C46 | blocklist.md:1153 | no positive type means all network types | needed | Brave |
| C47 | blocklist.md:1154 | removeparam defaults | could be simpler (P2) | Brave |
| C48 | blocklist.md:1161–1165 | anchor bits | needed | Brave |
| C49 | blocklist.md:1168 | end anchor | needed | Brave |
| C50 | blocklist.md:1178 | full regex refused | needed | Brave (built without `full-regex-handling`) |
| C51 | blocklist.md:1180 | `$match-case` refused | needed | Brave |
| C52 | blocklist.md:1187 | `\|\|` hostname split | needed | Brave |
| C53 | blocklist.md:1188 | pattern has `*`/`^` | needed | Brave |
| C54 | blocklist.md:1189 | first separator | needed | Brave |
| C55 | blocklist.md:1190 | `*` makes the hostname a pattern | needed | Brave |
| C56 | blocklist.md:1197 | only `^` left | needed | Brave |
| C57 | blocklist.md:1206 | first `/` | needed | Brave |
| C58 | blocklist.md:1216 | trailing `*` | needed | Brave |
| C59 | blocklist.md:1220 | leading `*` | needed | Brave |
| C60 | blocklist.md:1225 | scheme-only pattern | needed | Brave |
| C61 | blocklist.md:1228–1238 | `ws://`, `http://`, `https://`, `http*://` | needed | Brave (one table instead of Brave's four branches; same result) |
| C62 | blocklist.md:1239 | apply the scheme | needed | Brave |
| C63 | blocklist.md:1247 | pattern left | needed | Brave |
| C64 | blocklist.md:1257 | `$generichide` without `@@` | could be simpler (P2) | Brave |
| C65 | blocklist.md:1261 | removeparam with `@@` | could be simpler (P2) | Brave |
| C66 | blocklist.md:1269–1274 | `\|\|host^` also blocks documents (6 conditions) | needed; the removeparam condition goes with P2 | Brave |
| C67 | blocklist.md:1281 | any method | needed (identity) | Brave |
| C68 | blocklist.md:1283–1284 | only negated methods | needed (identity) | Brave |
| C69 | blocklist.md:1291 | method with generichide | could be simpler (P2) | Brave |

**Cosmetic parsing**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| C70 | blocklist.md:1398 | empty site | needed | Brave |
| C71 | blocklist.md:1401–1404 | `~` and `.*` | needed | Brave |
| C72 | blocklist.md:1406 | AdGuard regex site | needed | Brave |
| C73 | blocklist.md:1409–1414 | four location kinds | needed | Brave |
| C74 | blocklist.md:1427 | `[...]` modifiers | needed | Brave |
| C75 | blocklist.md:1435–1439 | non-ASCII site needs punycode | needed | Brave |
| C76 | blocklist.md:1441–1448 | negated / supported / unsupported | needed | Brave |
| C77 | blocklist.md:1450 | only unsupported sites | needed | Brave |
| C78 | blocklist.md:1467 | HTML filtering | needed | Brave |
| C79 | blocklist.md:1470 | ends `}` | needed | Brave (every Brave outcome for `}` is an action or an error; both refuse) |
| C80 | blocklist.md:1474 | action token | needed | Brave |
| C81 | blocklist.md:1475–1479 | choose `ActionRulesUnsupported` vs `InvalidActionSpecifier` | **could be simpler**: chooses between two error names nothing reads (only `DoubleNegation` is read, in a test). One `Err` would do | none (ours; Brave had two paths because it built the action) |
| C82 | blocklist.md:1482 | `:remove()` | needed | Brave |
| C83 | blocklist.md:1499 | first `#` | needed | Brave |
| C84 | blocklist.md:1504 | second `#` | needed | Brave |
| C85 | blocklist.md:1510 | `#@#` | needed | Brave |
| C86 | blocklist.md:1511 | generic unhide refused | needed | Brave |
| C87 | blocklist.md:1517 | AdGuard `%` / `$` | needed | Brave |
| C88 | blocklist.md:1520 | `#?#` | needed | Brave |
| C89 | blocklist.md:1523 | anything else between `#`s | needed | Brave |
| C90 | blocklist.md:1529 | has sites | needed | Brave |
| C91 | blocklist.md:1532 | empty selector | needed | Brave |
| C92 | blocklist.md:1536 | scriptlet `+js(...)`; `line.len() - suffix_start_index > 4` | **could be simpler**: implied by `starts_with("+js(") && ends_with(')')` | Brave (same upstream) |
| C93 | blocklist.md:1541 | double negation | needed | Brave |

**Conversion**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| C94 | blocklist.md:1650–1653 | all ASCII | needed for selector and url-filter; the two domain parts are never decisive (names are ASCII by then: lowercased ASCII or IDNA output) | Brave, WebKit |
| C95 | blocklist.md:1741–1742 | site name WebKit reads | needed; `b.is_ascii()` and `!b.is_ascii_uppercase()` are never decisive for the converter's inputs (IDNA lowercases: checked, `A.COM` → `a.com`; `from_options` lowercases first). They still matter for `readable_by_webkit` in the tests, on Brave's rules. Note: the empty-name check doesn't see through the `*` prefix network names carry (see P6) | D120 |
| C96 | blocklist.md:1756 | no party | needed | D119 |
| C97 | blocklist.md:1759 | no type: tests `FROM_ALL_TYPES`, so a document-only filter passes and becomes `"resource-type":[]` | needed as built, but see **P1** | D119 |
| C98 | blocklist.md:1762 | no scheme | **could be simpler**: duplicated. `url_filter` calls `scheme(v)?` again (blocklist.md:1845) right after; one of the two is never decisive | D110 (the second crash), D119 |
| C99 | blocklist.md:1784 | regex special char | needed | Brave |
| C100 | blocklist.md:1795 | drop trailing `^` | needed | Brave |
| C101 | blocklist.md:1819–1829 | which schemes, else `NoScheme` | needed | Brave; the `else` is the crash fix (D110 review) |
| C102 | blocklist.md:1846 | pattern × hostname, 4 arms | needed | Brave |
| C103 | blocklist.md:1849 | hostname pattern `.*` | needed | Brave |
| C104 | blocklist.md:1853 | end anchor `$` | needed | Brave |
| C105 | blocklist.md:1860 | start anchor | needed | Brave |
| C106 | blocklist.md:1863–1868 | scheme prefix | needed | Brave |
| C107 | blocklist.md:1871 | end anchor `$` | needed | Brave |
| C108 | blocklist.md:1879 | empty expression means any address | needed; good: one rule covers Brave's "no pattern" arm and D125's case | D125 |
| C109 | blocklist.md:1887–1892 | any address per scheme | needed | Brave |
| C110 | blocklist.md:1915 | no `$domain=` | needed | Brave |
| C111 | blocklist.md:1921 | no `$`: unreachable (domains imply parsed options, so a `$`) | needed only by the file's own "no `unwrap`" rule (blocklist.md:70–76), not by a decision | none (style rule) |
| C112 | blocklist.md:1925 | no `domain=` text (reachable: `$from=`) | needed | Brave |
| C113 | blocklist.md:1929 | up to next comma | needed | Brave |
| C114 | blocklist.md:1936 | `~` goes to unless | needed | Brave |
| C115 | blocklist.md:1941 | regex domain | needed | Brave |
| C116 | blocklist.md:1947–1950 | ASCII as is, else punycode, refusing on failure | needed | Brave; the refusal is the D110 crash fix (but see P3) |
| C117 | blocklist.md:1956 | drop unreadable exceptions | needed | D134 |
| C118 | blocklist.md:1957 | nothing usable left | needed; placed after C117 on purpose | Brave, D134 |
| C119 | blocklist.md:1960 | unreadable "only on" | needed | D120 |
| C120 | blocklist.md:1964 | empty list to none | needed | Brave, WebKit (refuses an empty list) |
| C121 | blocklist.md:1977 | every network type, so no `resource-type` | needed | Brave |
| C122 | blocklist.md:1995 | flag set | needed | Brave |
| C123 | blocklist.md:1996 | WebKit has a name for it | needed | Brave |
| C124 | blocklist.md:2004 | only unnamed types | needed | Brave |
| C125–C128 | blocklist.md:2021–2032 | redirect / generichide / csp / removeparam refused | could be simpler (P2: refused at parse, these four go) | Brave |
| C129 | blocklist.md:2033 | can match | needed | D119 |
| C130 | blocklist.md:2035–2043 | load type; the final `else vec![]` | **could be simpler**: unreachable since `can_match` refuses a filter for no party | Brave (reachable upstream, where it gave "all parties") |
| C131 | blocklist.md:2047 | `$to=` | needed | Brave |
| C132 | blocklist.md:2052 | if and unless together | needed | Brave, WebKit |
| C133 | blocklist.md:2056 | exception or block | needed | Brave |
| C134 | blocklist.md:2062 | all ASCII | needed | Brave, WebKit |
| C135 | blocklist.md:2066–2069 | split frames from other types | needed | Brave |
| C136 | blocklist.md:2124–2136 | location kind | needed | Brave |
| C137 | blocklist.md:2127, 2132 | `if let Ok(encoded)`: a site IDNA refuses is dropped | needed as Brave, but inconsistent with D120/D134; see **P3** | Brave |
| C138 | blocklist.md:2139 | drop unreadable exceptions | needed | D134 |
| C139 | blocklist.md:2140 | nothing usable left | needed | Brave, D134 |
| C140 | blocklist.md:2143 | unreadable names refuse | needed | D120 |
| C141 | blocklist.md:2147 | empty to none | needed | Brave |
| C142 | blocklist.md:2151 | both kinds | needed | Brave, WebKit |
| C143 | blocklist.md:2155 | `#@#` swaps if/unless | needed | Brave |
| C144 | blocklist.md:2163 | all ASCII | needed | Brave, WebKit |

**Conditionals that are ours** (not Brave's): C10 (D129), C95 (D120), C96–C98 (D119), C101's `else` (D110 crash fix), C108 (D125), C116's refusal (D110), C117–C119 (D134, D120), C138–C140 (D134, D120): all backed by a recorded decision. Ours and not required by either: C81 (error-name choice) and C111 (a style rule). No conditional was found that skips entries because another list duplicates them.

**Redundant or vestigial**, no output change: C3 (second half), C7, C20 (first condition), C92 (first condition), C94 (domain parts), C95 (two of its parts), C98 (duplicate), C130 (last arm).

---

## 2. `assets/content/anchoring.js`

Model the review was asked to check against (the Human, D140): the anchor is set when the pointer stops (the same trigger as hover); a freshly loaded page's first pointer report stands in for the stop; when you're not doing anything, the page doesn't move.

### 2a. Loops (11)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| AL1 | anchoring.js:51 | the links/buttons/forms around the element | needed | D140 (wrapping) |
| AL2 | anchoring.js:117–121 | can a wheel/key turn scroll an element around the target | needed as built (see P7) | D140 |
| AL3 | anchoring.js:194 | same links as when learned | needed | D140 |
| AL4 | anchoring.js:221 | register press listeners | needed (setup) | D135 |
| AL5 | anchoring.js:222 | register click listeners | needed (setup) | D135 |
| AL6 | anchoring.js:239–244 | scrolling ancestors of the held element | needed | D132 (panels) |
| AL7 | anchoring.js:252 | measure each place | needed | D132 |
| AL8 | anchoring.js:265–266 | every earlier sibling of the element and of each ancestor | needed: the exact set whose size can push it; nothing simpler covers the same. Cost: on a long list it watches every item above, rebuilt on every mutation batch | D127 |
| AL9 | anchoring.js:268 | unobserve what's no longer before it | needed | ResizeObserver's first call per element |
| AL10 | anchoring.js:269 | observe what's new | needed | same |
| AL11 | anchoring.js:287–291 | scroll each scroller, innermost first | needed | D132 |

### 2b. Conditionals (57)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| A1 | anchoring.js:11 | top-level page | needed | D127/D132 (anchoring in the top page only) |
| A2 | anchoring.js:36 | run again after `document.open()` | needed | D140 (rewriting its document) |
| A3 | anchoring.js:38 | frame or rewritten page starts away | needed | D140 ("a frame included") |
| A4 | anchoring.js:51 | `closest` / `parentElement` | needed | D140 |
| A5 | anchoring.js:58–59 | is a frame element (4 types) | needed | D132, D140 |
| A6 | anchoring.js:80 | retake only once a place is known and the pointer is here | needed | D140 |
| A7 | anchoring.js:83 | a turn ends unless its scroll is running | needed | D140 |
| A8 | anchoring.js:88 | same screen place teaches nothing | needed: this is "set when the pointer stops", telling the engine's own events after a page change from a real move | D140 |
| A9 | anchoring.js:93 | into a frame: this document is away | needed | D132, D140 |
| A10 | anchoring.js:94 | away: learn only the place | needed | D140 |
| A11 | anchoring.js:100 | pointer leaves the document | needed; duplicated by A56 (P4) | D135 |
| A12–A18 | anchoring.js:109–124 | `room`, `scrollsOn` (auto/scroll/overlay), `pageLocked` (root/body, hidden/clip), `canScroll` element and page tests | needed as built; a list re-deriving the engine's own "will this scroll" (P7) | D140 ("a wheel turn that scrolls nothing teaches nothing") |
| A19 | anchoring.js:128–129 | the nine scrolling keys | needed as built (P7) | D140 |
| A20 | anchoring.js:130–131 | in a field (Space also on button/summary) | needed: without it an arrow in a field opens a turn no scroll closes, and a later page scroll would count as the user's | D140 |
| A21 | anchoring.js:138 | trusted | needed | D140 |
| A22 | anchoring.js:140 | turn can't scroll anything | needed as built (P7) | D140 |
| A23 | anchoring.js:144 | the once-listener sees only its own event | needed (if the page stopped propagation, the next event of that type removes it) | none needed beyond correctness |
| A24 | anchoring.js:145–146 | page cancelled the turn | needed | D140 |
| A25 | anchoring.js:153 | trusted key | needed | D140 |
| A26 | anchoring.js:154 | first keydown resets `pageScrolled` | needed with A32 | D140 |
| A27 | anchoring.js:157–158 | scrolling key or not | needed | D140 |
| A28 | anchoring.js:161 | trusted, and a key we saw go down | needed | D140 |
| A29 | anchoring.js:163 | retake at keyup unless a turn or the page scrolled | needed as built; the `!pageScrolled` half is a special case (P8) | D140 (code comment, not D140's text) |
| A30 | anchoring.js:166 | turn without scroll yet | needed | D140 |
| A31 | anchoring.js:167–168 | turn reached the window, else ended | needed | D140 |
| A32 | anchoring.js:170 | a scroll while a key is held and no turn | needed as built (P8). Note: it is also set by anchoring's own compensating `scrollBy`, so an insertion during typing suppresses the keyup retake too | D140 (code comment) |
| A33 | anchoring.js:173 | scrollend without a turn | needed | D140 |
| A34 | anchoring.js:174 | retake after the user's scroll | needed | D140 |
| A35 | anchoring.js:183–187 | spend activation, or none to spend | needed | D135 (no activation for a stopped press) |
| A36 | anchoring.js:192 | nothing learned, or it's gone | needed | D135, D140 |
| A37 | anchoring.js:194 | same links | needed | D140 |
| A38 | anchoring.js:210 | trusted press | needed | D135 |
| A39 | anchoring.js:211 | a press (down) records whether it landed | needed | D135 |
| A40 | anchoring.js:215 | press on something else | needed | D135 |
| A41 | anchoring.js:218 | keyboard click or page's own event left alone | needed | D140 (typing is the user's), D135 |
| A42 | anchoring.js:219 | click only after a press that landed, on it or its holder | needed | D135 |
| A43 | anchoring.js:235 | scrolls for anchoring (auto/scroll/hidden/overlay) | needed; differs from A13 on purpose (`hidden` can be scrolled by script, not by the wheel) | D132 |
| A44 | anchoring.js:239 | stop at body/root | needed | D132 |
| A45 | anchoring.js:240 | ancestor scrolls | needed | D132 |
| A46 | anchoring.js:248–250 | element or page offset | needed | D132 |
| A47 | anchoring.js:252 | held or nothing | needed | D127 |
| A48 | anchoring.js:268 | no longer wanted | needed | as AL9 |
| A49 | anchoring.js:269 | newly wanted | needed | as AL10 |
| A50 | anchoring.js:282 | nothing held | needed | D127 |
| A51 | anchoring.js:283–286 | held element removed: let go | needed; D132 leaves "removed" open, and this is the choice made | D132 (open) |
| A52 | anchoring.js:288 | child or scroller gone (re-parenting) | needed | D132 |
| A53 | anchoring.js:290 | `moved !== 0` | **could be simpler**: a `scrollBy` of 0 changes nothing | none |
| A54 | anchoring.js:295 | top-level block | could be simpler: merge with A57 | none |
| A55 | anchoring.js:299 | target is an Element | could be simpler (I believe a mouseover target is always an Element; unchecked) | none |
| A56 | anchoring.js:302 | pointer leaves the page | **could be simpler**: the same test as A11 for the same event (P4) | D127 |
| A57 | anchoring.js:314 | top-level observer | could be simpler: merge with A54 | none |

---

## 3. Proposals, ranked

Ranked by what they change in use, then by what they remove. Each says whether the Human must rule (it changes behaviour or a recorded decision) or whether it changes no output.

### P1. A `$document` filter is written as "every type" (566 live rules). Human to rule.
- **Finding.** C97 (blocklist.md:1759) tests `FROM_ALL_TYPES`, so a filter for documents only passes `can_match`. Then `resource_types` writes `"resource-type":[]` (blocklist.md:1971–1972, 2007), as Brave does. D119's own premise is that in WebKit an empty `resource-type` means every type. So by that premise each such rule blocks **every** kind of load its pattern matches, and, because the last rule undoes every first-party document, it never blocks the top-level page, which is what `$document` means. The prose (blocklist.md:1750–1751) and the test `a_document_filter_still_converts` carve this out ("it names a type, so it isn't one of these"), but the reason D119 gives applies to it exactly.
- **Size today.** In Brave's rules for today's EasyList (`/home/claude/t7/lists/el.json`, and ours are the same by the full-list test), 566 rules have `"resource-type":[]`: 565 blocks (558 of them `||host^$document`, sites blocked as pages) and 1 exception (`@@||optout.networkadvertising.org^$document`, which by the same premise unblocks every load from that host). EasyPrivacy has none. D119's own cases occur 0 times today.
- **Options** (for the Human; my reasoning, not checked in WebKit): (A) keep Brave's; (B) skip document-only filters as D119 skips no-type ones: `can_match` tests `FROM_NETWORK_TYPES` instead of `FROM_ALL_TYPES` (a one-word change; removes the carve-out); (C) write them as `["document"]` and place them after the first-party document exception, so the top-level page really is blocked (new design).
- **Risk.** B drops 565 blocks of loads from scam/pop-under hosts (most likely also blocked by other filters; not counted). C is new behaviour to judge in use.
- **Test.** First verify the premise: compile one rule with `"resource-type":[]` in WebKitGTK and see whether it blocks an image (the D119 tests assume it; I found no probe of it). Then, for B, change `a_document_filter_still_converts` to expect no rule, and the full-list test's expected differences gain the 566.

### P2. Refuse never-converted options at parse time. No output change.
- **Change.** In `parse_filter_options`, refuse `redirect`, `rewrite`, `redirect-rule`, `csp`, `removeparam`, `generichide`, `ghide` outright, as the file already does for actions and scriptlets ("Where Brave parsed something only for the conversion to refuse it ..., the parser refuses it instead", blocklist.md:68–70).
- **Removes.** Five option variants and `is_redirection`; `is_valid_param`; all of `validate_options` (L12, C34–C36); five of the six feature bits (only `BAD_FILTER` is left, so the features mask can be a `bool`); `modifier_option` in three structs; the apply arms (C42 part); the removeparam and generichide branches of `with_pattern` (C45 part, C47, C64, C65, C66 part, C69); four `is_*` methods and four checks in `network_rules` (C125–C128); four `Unconvertible` and eleven `NetworkFilterError` variants. Roughly 130 lines of code and their prose.
- **Why no output changes.** These filters are never converted. Their `$badfilter` identities carry an `IS_REDIRECT`/`IS_CSP`/`IS_REMOVEPARAM`/`GENERIC_HIDE` bit no convertible filter has, so they cancel nothing that converts, and nothing that converts cancels them.
- **Risk.** Less line-for-line likeness to Brave's parser, which helps when comparing with a later Brave version (D110's reopen trigger).
- **Test.** The `ONE_AT_A_TIME` rows for `$redirect`, `$csp`, `$removeparam`, `$generichide` (blocklist.tests.md:539–543) still give `[]`, and `tests/blocklists.sh` still passes with the same `DROPPED`/`SEPARATORS`/`TRIMMED`. Today's lists have 178 (EasyList) and 33 (EasyPrivacy) lines with these options, so the full-list run exercises it.
- **Related, D117 (Human to rule; 0 today).** The identity leaves out `$to=` and `$tag=`, as Brave's does, so `||x^$to=a.com,badfilter` cancels plain `||x^`. That is the kind of collision D117 removed ("a filter cancels only the filter it names"). Today's lists have no `$to=`, `$tag=` or `$badfilter` lines.

### P3. One rule for a site name that can't be written. Human to rule; 0 cases today.
- **Finding.** Three treatments of an unusable site name: an unreadable "only on" name refuses the filter (D120); an unreadable exception name is dropped (D134); but a name IDNA refuses is **dropped** in cosmetic filters (C137, as Brave), widening the filter, and **refuses** the filter in network ones even as an exception (C116). Two consequences D120/D134's own reasoning argues against: `xn--zz.example##.ad` becomes a rule hiding `.ad` on every site (the test `ONE_AT_A_TIME` row at blocklist.tests.md:570 asserts this as Brave's), and `xn--zz.example#@#.ad`, an un-hide, becomes the same rule hiding `.ad` everywhere (my reading of blocklist.md:2140–2160; not run).
- **Change.** One test per name, "has a punycode form that WebKit reads": an exception name failing it is dropped, any other name refuses the filter. In `cosmetic_rule`, a refused "only on" name returns `Err` instead of being skipped; in `from_options`, a refused `~name` is dropped instead of `InvalidDomain`.
- **Removes.** A special case (two meanings of "can't be written"). Adds no conditional: it moves the IDNA failure into the existing D120/D134 test.
- **Size today.** None of the 8,460 distinct cosmetic site names in today's two lists is refused by IDNA 1.1.0 (I ran IDNA over them, scratch program since deleted). No network `$domain=` value is either: Brave panics on one, and its reference build of today's lists didn't.
- **Test.** Change the `xn--zz.example##.ad` row to `[]`; add `xn--zz.example#@#.ad` → `[]` and `||x^$domain=~<invalid>` → the rule without that name.

### P4. One anchor, set by one trigger. Human to rule (it touches D132's open case).
- **Finding.** The script keeps two "what's under the pointer" records with different triggers. The click guard's `under` is learned only when the pointer is somewhere new on the screen (A8), which is D140's "set by the same trigger as hover, the pointer stopping". The anchoring's `held` is set on **every** `mouseover` (anchoring.js:299), including the engine's own after the page changed under a still pointer, which A8 exists to ignore. So when the page swaps or removes the held element under a still pointer, anchoring adopts whatever the engine reports next and then holds that still by scrolling the page. That is the page choosing the anchor while the user does nothing. During a user's scroll, `held` follows each engine report too.
- **Change.** In the top-level page, `take(el)` also holds `el` (with `if (el !== held)`, so a move within one element doesn't remeasure), and the anchoring's own `mouseover` and `mouseout` listeners (A54–A56) go. The click guard's `mouseout` (A11) already does `take(null)`.
- **Removes.** Two listeners, two conditionals, and a second definition of "under the pointer".
- **Behaviour change.** Only where the held element is removed or replaced under a still pointer (D132: open). Anchoring would let go and hold nothing until the pointer moves, instead of holding the page's replacement. "Insert on hover" still works: `learn` is a capture listener on the window registered first, so it runs before the page's own `mouseover`.
- **Test.** A new `/anchor` mode: swap the button under a still pointer, then insert 300 px above. Today the page scrolls 300 px (it holds the replacement). With P4 it doesn't scroll. The existing D127/D132/D135/D140 checks in `scenario_anchoring` should be unchanged.

### P5. Small redundancies. No output change; no ruling needed beyond approval.
Converter: drop `|| filter.is_badfilter()` (C3); push cosmetic rules straight to `other_rules` (C7); drop `filter_index_end > 0 &&` (C20); drop `line.len() - suffix_start_index > 4 &&` (C92); drop the `scheme` call from `can_match` and let `url_filter`'s refuse (C98, prose at blocklist.md:1746–1751 updated); make `load_type`'s last arm the `FIRST_PARTY` one (C130); one error in `plain_selector` (C81). Anchoring: drop `moved !== 0` (A53); merge the two `if (topLevel)` blocks (A54, A57). Each is shown by `cargo test` (the one-at-a-time and together tests) and, for the converter, by `tests/blocklists.sh` giving the same rules. Risk: none found. Value: small.

### P6. Unchecked edge: the site name `*`. Probe first.
An empty `$domain=` value (`$domain=`, `$domain=a.com|`, `$domain=~`) becomes `"*"` (the `ONE_AT_A_TIME` row at blocklist.tests.md:568 asserts `"if-domain":["*"]`, as Brave). `webkit_reads_site_name` accepts it, because its empty-name check runs before WebKit drops the leading `*`. I don't know whether WebKitGTK compiles `"*"` or what it matches. The cosmetic empty name (`~,##.ad`) is caught because it carries no `*`. Probe: compile a set with `"if-domain":["*"]` and with `"unless-domain":["*"]` in WebKitGTK. If either is refused, the D120 check should look at the name after the `*`. None in today's lists is known (not counted).

### P7. `canScroll` and the key table re-derive the engine. Noted; no change recommended.
A12–A22 decide in advance whether a turn will scroll, from computed overflow, room left, and the page's lock. They are tested deliberately ("a wheel that scrolls nothing", "sideways over a panel that can't", "a wheel the page cancels"). Without a timer (D57), nothing else bounds an open turn when no scroll follows. They cover one variant of "the page scrolls itself just after the user's input" (a turn that scrolls nothing). The other variant stays open by D140's design: a page's wheel listener adding its own scroll to a real user scroll is retaken at scrollend. Known gaps of the list, by reasoning only: `overscroll-behavior`, scroll chaining into frames, scroll snapping. I found no simpler rule that keeps the protection, so I don't propose removing them. The Human may judge whether this partial cover is worth its list.

### P8. `pageScrolled` is a special case. Human's call; low.
After a key that scrolls nothing, the code retakes at keyup **unless the page scrolled while the key was held** (A26, A29, A32). A page that **swaps** content under the pointer during typing is retaken anyway (D140 accepts that: typing is the user's). So the exception covers only the "scroll" form of the same move. It also fires on anchoring's own compensating scroll: an insertion above the held element during typing suppresses the keyup retake. Removing `pageScrolled` drops three conditionals and one state. It loosens the "key held through the page's scroll" check in `scenario_anchoring`, which would flip.

---

## 4. Other observations (outside the tables)

- `tests/integration/run.py` on `m4/merge`, the anchoring header comment (around line 9995): "a page or frame loaded under a still pointer takes the first thing the engine reports there". The code (anchoring.js:31, 38) and D140 start a frame away, and the frame swap checks expect strictness. The comment is wrong for frames (a doc fix).
- `$badfilter`, D117's whole subject: today's EasyList and EasyPrivacy contain no `$badfilter` line, so L3, C2, C3, C37, C38 and the identity change nothing today. They remain justified (Brave, D117).
- `$method` and `$important` affect only the `$badfilter` identity. A `$method=post` filter blocks every method in WebKit, as in Brave. EasyPrivacy has 1 `$method=` and 10 `$important` lines.

## 5. What I did not check

- I ran nothing in the repo: no `cargo test`, no suite, no `tests/blocklists.sh`. The P2/P5 "no output change" claims are reasoned from the code, not run.
- WebKit's reading of `"resource-type":[]` (P1) and of the name `"*"` (P6): no WebKit source or probe here. P1 rests on D119's recorded premise.
- That the first-party document exception undoes a top-level navigation to a `$document` site (P1). This is my reading of WebKit's load type, unverified.
- `xn--zz.example#@#.ad` becoming a generic hide (P3) is my reading of the code, not a run.
- macOS (WKWebView): whether `scrollend` fires, and anchoring's behaviour there. The suite's comment says WebKitGTK fires `scrollend`.
- Prose accuracy beyond the passages cited; `viewer.md`'s use of the rules; the rest of `blocklist.tests.md`'s helpers (`normalized`, `trim_exceptions`) beyond reading them.
- Whether a `mouseover` target can ever be a non-Element (A55).
# Review: viewer, the terminal's master side, lib, testlog and the pane (after M4)

Reviewer pass, truth-seeking. No edits, no commits, nothing built or run.
Everything below is a claim for the Human to rule on; each says what it rests on.

Sources read (all from `m4/merge`):
- In scope, in full: `src/viewer.md` (1,142 lines), `src/wrapper/unix.md` (205), `src/lib.md` (47), `src/testlog.md` (120), `assets/chrome/pane.html` (275).
- For reference: `src/viewer.tests.md` (the tests named below), and only the caller passages of `src/ui.md` (pane state, `move_row`, `pair`, `push`, `looks_like_host`), `src/main.md` (`Running::focus`, `handle_terminal`, `open_terminal`, `spawn_shell`, `push_pane`, `resized`, stale events), `src/wrapper/mod.md` (Unix-only note), `assets/terminal/terminal.html` (lines 76–101).
- `filedescriptor-0.8.3/src/unix.rs` from the cargo cache (`poll_impl`, both the Linux `poll` and the macOS `select` versions).
- `/home/claude/WHY.md`: D7, D9, D11, D20, D36, D40, D45, D53, D57, D59, D60, D67, D71, D82, D86, D90, D97, D121, D130, D133, D138, D141, D143, D144, D148; `/home/claude/WHAT.md` (navigator, addresses, terminal); `/home/claude/HOW.md` (G15).

Verdict key: **needed** (the purpose needs it, and nothing simpler gives about the same output); **could be simpler**; **remove**. Justification: **Dnn** / **Gnn**, **engine** (a WebKit fact), **OS** (a kernel or POSIX fact), **API** (a type or contract of a crate we use), or **none**.

Standing rules checked in every file: no timers (D57): **none found** in any of the five files (the reader waits on a condition variable, the handles on `poll` with no timeout, the pane on events). Buttons never appear or disappear: **one breach, one question** (pane). No colour in the UI: **breach** (pane). Addresses in the address bar: **no breach** (the pill's detail is a host, D90). Follow the engine: see C18, P-rows. Fix causes (D86): see the folder-order bug (PN19).

---

## 1. `src/viewer.md`

### 1a. Loops (10)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| VL1 | viewer.md:163 | any local suffix ends the name | needed | D20 (five suffixes) |
| VL2 | viewer.md:279–282 | two block rules per host pattern | needed (but see VC15: one prefix would do) | engine: no alternation, so one rule per host |
| VL3 | viewer.md:283 | one `if-top-url` pattern per host | needed | engine (no alternation) |
| VL4 | viewer.md:366 | a pattern per local suffix | needed | D20; shares `LOCAL_SUFFIXES` with `is_local_network` |
| VL5 | viewer.md:367 | fixed patterns to strings | needed (trivial) | — |
| VL6 | viewer.md:567 | each pasted character | needed | D11, D36 |
| VL7 | viewer.md:972 | reader: read until end, error or close | needed | D53 |
| VL8 | viewer.md:980 | wait while over the limit and not closed | needed | API (a `Condvar` wait must loop: spurious wake-ups); D57 (waits on an event) |
| VL9 | viewer.md:1001 | writer: each queued input | needed | — |
| VL10 | viewer.md:1112 | control characters to spaces in a notice | needed | WHAT.md "one-line notice" (D53) |

No loop could be replaced by something loop-free with about the same output.

### 1b. Conditionals (59 rows)

**Checking a navigation, which hosts are local**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| VC1 | viewer.md:83 | unparseable → refuse | needed | D20 |
| VC2 | viewer.md:86 | typed `javascript:` → refuse | needed | D20 |
| VC3 | viewer.md:89 | username **or** password → refuse | needed (both halves: `https://:pw@h` has only a password) | D20 |
| VC4 | viewer.md:92 | plain `http:` to a non-local host → refuse | needed. `is_some_and`: an `http:` URL always has a host (WHATWG special scheme), so the `None` side never decides; it is Option handling, not a special case | D9 |
| VC5 | viewer.md:157–159 | early return for `is_loopback` | **could be simpler**. Decisive only for `[::1]`: `localhost` has no dot (VC7), `127.0.0.1` is `ip.is_loopback()` (VC8), `[::ffff:127.0.0.1]` goes through the mapped recursion (VC10). `ip.is_loopback() ||` in the IPv6 arm gives the same answer for every host (P4) | none (for the early return) |
| VC6 | viewer.md:160–180 | by host kind | needed | API (`url::Host`) |
| VC7 | viewer.md:163 | no dot, or a local suffix | needed | D20 |
| VC8 | viewer.md:167–171 | IPv4: loopback, private, link-local, unspecified, carrier-grade NAT | needed. CGN by hand: `Ipv4Addr::is_shared` is unstable | D20 |
| VC9 | viewer.md:175–177 | IPv6: unspecified, unique local, link local | needed | D20 |
| VC10 | viewer.md:178 | IPv4-mapped → judge the IPv4 | needed | D20 |
| VC11 | viewer.md:206–210 | `is_loopback` by host kind | **could be simpler** (cross-file). Its only other caller, `ui.md:782` (`looks_like_host`), reads the result only in its `Domain` arm, so the IPv4 and IPv6 arms decide nothing there; in `is_local_network` only `[::1]` is decisive (VC5). Narrowing it to the name is a `ui.md` and test change, so it is listed, not proposed | none (for the IP arms) |
| VC12 | viewer.md:209 | `[::ffff:127.0.0.1]` counts as loopback | **could be simpler**: never decisive for either caller (same reasons as VC11) | none |
| VC13 | viewer.md:221 | key: trailing dot off, lowercase | needed | prose: a trailing dot can't slip past |

**The local-network guard's content rules**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| VC14 | viewer.md:254 | `expect` on serializing | needed (never fires) | API |
| VC15 | viewer.md:280–281, 324, 332 | each host matched twice: after the scheme, and after credentials | **could be simpler**: one prefix `^[a-z]+://([^/?#]*@)?` says both. WebKit's subset already compiles a quantified group holding a quantified class: every pattern here ends in `(:[0-9]+)?`. That makes 58 block rules instead of 116 (29 host patterns) and removes a constant (P5) | engine (credentials in a subresource URL) for the purpose; none for the duplication |
| VC16 | viewer.md:284–287 | the local-app exception, last | needed | D20 (local apps reach the network); engine (order is how an exception is written) |
| VC17 | viewer.md:296–303 | two rules per pattern: subresources, child-frame documents | needed: a `load-context` applies to the whole trigger, so one rule with both would miss subresources of the top frame | engine, D20 |
| VC18 | viewer.md:312–315 | which load types are blocked | needed, with two **questions**. (a) `popup`: if WebKit runs content rules for a new window (I believe it does: that's what the type exists for; unchecked), a public page's pop-up to a local host is blocked, while D20 says "going to a local page is allowed: a link, a redirect, a script or a form opens it". The grid test models only `image` and `document`, so this is untested. (b) `raw` may be WebKit's old name for `fetch` + `websocket` + `other` + `ping` (unchecked for WebKitGTK 2.40), so four entries might duplicate it. Neither is proposed until checked | engine, D20 |
| VC19 | viewer.md:398 | pattern `localhost\.?(:[0-9]+)?/` | **remove**: the single-label pattern on the next line, `[^./:@\[]+\.?(:[0-9]+)?/`, matches `localhost` and every port and trailing-dot form of it, and `is_local_network` covers it the same way (no dot) (P4) | none |
| VC20 | viewer.md:399–422 | the other fixed patterns, ranges split | needed | engine (no alternation, no counted repeats); D20 |

**The terminal's messages and the paste guard**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| VC21 | viewer.md:468 | closed set, no unknown fields | needed | D7 |
| VC22 | viewer.md:509 | message too large, or malformed → drop | needed | D7 |
| VC23 | viewer.md:511 | typed text over 64 KiB → drop | **could be simpler**: a limit of its own with no stated purpose beyond D7's "not oversized", which VC22 already enforces. It doesn't protect the paste guard (typed text skips it at any size). One text limit, `MAX_PASTE_BYTES`, for both (P8) | none (for a second limit) |
| VC24 | viewer.md:512 | paste over 1 MiB → drop | needed: agrees with the page's own limit (`ubLimits.maxPaste`) | D7 |
| VC25 | viewer.md:513 | ack over `MAX_PASTE_BYTES` → drop | **remove**. `ack` already saturates (VC47), so any ack of at least the count in flight (at most `MAX_IN_FLIGHT` + 16 KiB) zeroes it. Dropping a larger one changes nothing except that the count isn't zeroed, and the bound is tied to the paste limit, which has nothing to do with acks. `u32` bounds it already (P8) | none |
| VC26 | viewer.md:514 | size 1–1000 by 1–500 | needed for zero (a terminal of no size). The upper bounds are ours and no decision records them; they are reasonable (they keep a page bug from asking programs for huge screens) | D7 |
| VC27 | viewer.md:569 | tab allowed first | needed | D11 |
| VC28 | viewer.md:570 | line breaks → `LineBreak` | needed | D36 |
| VC29 | viewer.md:571 | other control characters | needed | D11 |
| VC30 | viewer.md:572 | hidden characters | needed | D11 |
| VC31 | viewer.md:644–677 | `is_hidden`, 33 hand-kept entries | **could be simpler**, in part. The six space entries (`00A0`, `1680`, `2000–200A`, `202F`, `205F`, `3000`) are exactly Unicode White_Space minus what earlier arms already catch (tab, line breaks, controls) and the plain space, so one rule, `c.is_whitespace()` (std), says them (P11). The rest has no std rule (std exposes no general category) and no new package may be added, so the list is needed | D11 |
| VC32 | viewer.md:605–615 | a message per refusal | needed | D11 |

**The session**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| VC33 | viewer.md:721–726 | each `ToPage` as the page's call | needed | — |
| VC34 | viewer.md:723 | `window.ub &&` before `focus()` | needed: `main.md:356` sends it whenever a terminal is focused, which can be before its page has loaded | engine (a script can run before the page defines `ub`) |
| VC35 | viewer.md:748 | by message and whether there is a shell | needed | D53 |
| VC36 | viewer.md:750 | no empty write at ready | could be simpler, a little: without it the page gets `write('')`, draws nothing and acks 0. It is deliberate and tested (`a_session_holds_output_until_its_page_is_ready`), so not proposed | none |
| VC37 | viewer.md:751 | focus the terminal at ready if focused | **remove** (cross-file): `terminal.html:98` calls `term.focus()` itself, unconditionally, right after sending `ready`, so the page has already done what this asks. Removing it also removes the `focused` parameter and `main.md`'s `focused` computation (P7) | none |
| VC38 | viewer.md:753 | paste: guard first | needed | D36, D11 |
| VC39 | viewer.md:755 | paste with no shell: answer, write nothing | **could be simpler**: place `(_, None) => {}` before the paste arm, and the session drops everything but `ready` when it has no shell, one rule instead of two. The page then isn't told "accepted" for a paste that went nowhere (P7) | none |
| VC40 | viewer.md:762 | no shell: drop | needed: a session without a shell lives until its `PtyExited` is handled, so a failed start ends like any other | D53 (main.md:1472–1475) |
| VC41 | viewer.md:765–769 | input, resize, ack to the shell | needed | — |
| VC42 | viewer.md:775–781 | hold output until ready | needed | — |

**The shell in its pseudo-terminal**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| VC43 | viewer.md:829 | `#[cfg(test)] use Duration` | **could be simpler**: an import in product source that exists only for the tests; `viewer.tests.md` can import it itself (P14) | none |
| VC44 | viewer.md:888–891 | `?` before the shell starts | needed | API (portable-pty) |
| VC45 | viewer.md:909–916 | default shell or given program | needed | D59 (test shell), tests |
| VC46 | viewer.md:919 | start in home if there is one | needed | OS |
| VC47 | viewer.md:933–936 | wait's status or error | needed | API |
| VC48 | viewer.md:974 | after a read, stop if closed | needed for the stated guarantee "no output once closed": it is what catches a read that raced the close. (Main also drops output for a gone view as a stale event, main.md:672, so the guarantee itself is a choice) | D53 |
| VC49 | viewer.md:980 | wait while over the limit and not closed | needed | flow control; D57 |
| VC50 | viewer.md:983 | after the wait, stop if closed | **remove**: redundant with VC48. The next read either sees the close (`wait` checks it first) and returns 0, or reads data and VC48 stops it (P9) | none |
| VC51 | viewer.md:1002 | writer: stop at the first failed write | could be simpler: its only effect is that `Pty::write` then returns an error, which every product caller discards (`let _ =`, viewer.md:756, 766); the writer ends at the drop anyway (P13) | none |
| VC52 | viewer.md:1026 | `write` fails once the writer stopped | goes with VC51 | none |
| VC53 | viewer.md:1030 | a failed resize ignored | needed; reason in prose | — |
| VC54 | viewer.md:1036 | ack saturates | needed (the one rule once VC25 goes) | — |
| VC55 | viewer.md:1057 | drop: skip the mark if poisoned | needed | API (`Mutex` poisoning); reason in prose |
| VC56 | viewer.md:1106 | clean exit, no notice | needed | D53 |
| VC57 | viewer.md:1107–1110 | a sentence per end | needed | D53 |
| VC58 | viewer.md:1112 | control character → space | needed | one-line notice (D53) |
| VC59 | viewer.md:1123–1126 | signal or exit code | needed | API (portable-pty `ExitStatus`) |

(Some rows are arms of one `match`, kept apart because they are judged apart.)

---

## 2. `src/wrapper/unix.md`

### 2a. Loops (3)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| UL1 | unix.md:124 | `wait`: retry | needed **only** for a wait interrupted by a signal; the "neither ready, wait again" path is unreachable (UC9) | OS (EINTR; tested by `a_wait_interrupted_by_a_signal_waits_again`) |
| UL2 | unix.md:170 | `read`: wait again when ready but nothing to read | needed | OS (readiness can be spurious) |
| UL3 | unix.md:189 | `write_all` until all is written | needed | OS (partial writes) |

### 2b. Conditionals (20)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| UC1 | unix.md:32–45, 54, 62, 75, 93, 121, 167 | 13 × `#[cfg(unix)]` | **remove**. They change nothing: `viewer.md:1141` (`use unix::*`) and `Pty`'s fields use these items with no cfg, so off Unix the library fails to compile whatever these say, and `wrapper/mod.md:52–53` records that neither crate compiles for Windows. When a Windows master side is written (D71's reopen trigger), one cfg on `mod unix;` is the place (P3) | none |
| UC2 | unix.md:95 | master with no descriptor → error | needed | API (`as_raw_fd` returns `Option`) |
| UC3 | unix.md:101 | `fcntl` failed | needed | OS (tested) |
| UC4 | unix.md:105, 108, 110 | `?` on socket pair, dup | needed | OS |
| UC5 | unix.md:127 | poll failed | needed | OS |
| UC6 | unix.md:128–131 | filedescriptor's error to `io::Error` | needed | API |
| UC7 | unix.md:132 | interrupted → wait again | needed | OS (tested) |
| UC8 | unix.md:137 | closed first | needed | D53 (a busy shell can't hold off the close) |
| UC9 | unix.md:144 | master reported nothing → wait again | **remove**: unreachable. With no timeout, `poll` returns only when some descriptor has `revents`, and filedescriptor's macOS `select` does too (each set bit becomes `POLLIN`/`POLLOUT`/`POLLERR`; checked in 0.8.3's source). When `fds[1]` has none, `fds[0]` has some (P6) | none |
| UC10 | unix.md:141 | `POLLNVAL` → error | **remove**: the handle's descriptor is an owned `File`, so it is open while the handle exists; if it ever were invalid, the read or write that follows fails with `EBADF`, which is returned anyway (UC16, UC20). macOS's `select` never reports it. No test reaches it (P6) | none |
| UC11 | unix.md:145 | hung up = `POLLHUP` or `POLLERR` | needed | OS |
| UC12 | unix.md:172 | read after close → end | needed | D53 |
| UC13 | unix.md:176 | data | needed | — |
| UC14 | unix.md:177 | `EIO` → end | needed | OS (Linux master once the terminal is closed; tested) |
| UC15 | unix.md:178–182 | would block: end if hung up, else wait again | needed: without it a level-triggered hangup spins. For a real Linux master `EIO` comes first, so it is reached only on other descriptors (tested with a socket); macOS unchecked | OS |
| UC16 | unix.md:183 | other read error | needed | tested |
| UC17 | unix.md:191 | write after close → error | needed | D53 |
| UC18 | unix.md:192 | write on hung-up master → error | needed: a hung-up master still accepts writes (`writing_to_a_terminal_nobody_has_open_fails`) | OS |
| UC19 | unix.md:196 | wrote 0 → `WriteZero` | needed: unreachable on a terminal, but without it a 0 would spin; it is `std`'s own `write_all` rule | API (`Write::write_all` contract) |
| UC20 | unix.md:198 | interrupted or would block → retry | **could be simpler**: drop `Interrupted`. The file's own argument (unix.md:158–161) is that a non-blocking descriptor never sleeps, so there is no `EINTR`; the read doesn't retry it, and the write needn't (P6) | OS (WouldBlock only) |

---

## 3. `src/lib.md`

No loops, no conditionals. Two module declarations, both needed. Its prose ("so the library is Unix-only for now") supports UC1. Fine.

---

## 4. `src/testlog.md`

### 4a. Loops: none.

### 4b. Conditionals (7)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| TC1 | testlog.md:23, 37, 42 | two `file()`s and an import, by feature | needed | D59 |
| TC2 | testlog.md:46 | variable unset → off | needed | D59 |
| TC3 | testlog.md:47 | file can't be opened → silently off | **could be simpler, louder**: only a test build reads it, and a harness that names an unwritable log then sees no events and waits until its own timeouts, so the cause shows as a symptom (D86). `expect` costs no lines (P12) | none (prose gives a reason, no decision) |
| TC4 | testlog.md:75 | no file → return | needed: it is how `write` gets the file | — |
| TC5 | testlog.md:78 | write error ignored | needed; reason in prose | — |
| TC6 | testlog.md:108–117 | two macro arms: a variable, or inline | **could be simpler**: `json!(x)` on a variable already calls `to_value`. The first arm only swaps a panic for `null` on a failure the two types it logs (`PaneState`, the downloads state, both derived `Serialize` with string keys) can't have, in a test build (P12) | none |
| TC7 | testlog.md:109, 114 | build the detail only when on | needed | D59 (cost when off) |

---

## 5. `assets/chrome/pane.html`

### 5a. Loops (8)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| PL1 | pane.html:195 | the row under the pointer, by id | needed: the DOM can be older than `latest` during a drag | engine (WebKit loses a drag whose element is removed) |
| PL2 | pane.html:200 | the dragged row, by id | needed | same |
| PL3 | pane.html:209 | the dragged page's row | needed | same |
| PL4 | pane.html:240–243 | group rows by folder | **could be simpler** (cross-file, goes with PN19): if `ui.md` kept rows in display order, `draw` is one pass that writes a heading when the folder changes | none |
| PL5 | pane.html:245 | top level first | goes with PL4 | none |
| PL6 | pane.html:246 | each folder | needed | — |
| PL7 | pane.html:253 | each row of a folder | needed | — |
| PL8 | pane.html:270 | cancel three drag events | needed (a three-item list) | D7, D82; engine |

### 5b. Conditionals (34 in the script, 4 in the stylesheet)

**Script**

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| PC1 | pane.html:88 | a button's click doesn't select its row | needed | D40 (each gesture does one thing) |
| PC2 | pane.html:110 | a dot while running | needed (state, not a button); but see PS3 (green) | WHAT.md (D30) |
| PC3 | pane.html:117 | title, else detail | needed (a pill always has a name). Side effect: an untitled pill shows its host twice, on both lines | — |
| PC4 | pane.html:137 | selected class | needed | — |
| PC5 | pane.html:138 | `aria-current` | needed | accessibility |
| PC6 | pane.html:147 | pair: second pill and an unpair button | needed for the pill. **Question** on the button: by the rule D121 records ("buttons in our interface don't appear and disappear"), an unpair button present on every row and disabled on a single-page row would follow it as the shield does. Human to rule whether the rule reaches row contents | D40 |
| PC7 | pane.html:159 | `stopPropagation` at dragstart | **remove**: no ancestor of a grip or a pill listens for `dragstart` (the only listeners are on them), so it stops nothing (P10) | none |
| PC8 | pane.html:170–171 | no box → hide the marker | needed | — |
| PC9 | pane.html:174 | the line gets its height from CSS, the slot from the box | **could be simpler**: give the line box `height: 2` in `target` and drop the ternary and `#marker.line`'s height (P10) | none |
| PC10 | pane.html:179 | `if (drag)` in `end` | needed: `end` runs at both `drop` and `dragend` | — |
| PC11 | pane.html:181 | redraw what waited | needed | engine (as PL1) |
| PC12 | pane.html:192 | nothing started here → no target | needed | D45, D82 |
| PC13 | pane.html:192 | `e.target instanceof Element` | **remove**: the listeners are on `#list`, so the target is always an element inside it (P10) | none |
| PC14 | pane.html:193 | `el &&` before the row lookup | needed (the pointer can be between rows) | — |
| PC15 | pane.html:196 | row not in `latest` | needed | engine (as PL1) |
| PC16 | pane.html:199 | a row or a page | needed | D40 |
| PC17 | pane.html:201 | dragged row gone, or another folder | needed. The comment says moving stays in its folder "by this page's own choice"; G15 ("moving pages between them") is the record, and a cross-folder index would be regrouped by `draw` anyway | G15 |
| PC18 | pane.html:202 | top or bottom half | needed | D40 |
| PC19 | pane.html:204 | index after removal | needed (matches `move_row`) | — |
| PC20 | pane.html:205 | no move → no marker | needed, but **wrong when folders interleave** (PN19) | D82 (what the user sees is what happens) |
| PC21 | pane.html:206 | line above or below | needed | — |
| PC22 | pane.html:210 | page: gone, own row, a pair, another folder | needed so the marker never promises a drop Rust refuses; it repeats `ui.md:452`'s three refusals in the page, a second copy of one rule that could drift | G15, D40 |
| PC23 | pane.html:212 | which side | needed | D40 |
| PC24 | pane.html:213 | half's left edge | needed | — |
| PC25 | pane.html:220 | drop effect | needed | D82 |
| PC26 | pane.html:221 | `t &&` twice | needed | — |
| PC27 | pane.html:226 | send only a real target | needed | D45 |
| PC28 | pane.html:231 | leaving the pane, by position | needed | engine (WebKit gives `dragleave` no `relatedTarget`; comment says so) |
| PC29 | pane.html:241 | start a folder's list | goes with PL4 | — |
| PC30 | pane.html:245 | sort comparator | goes with PL4 | — |
| PC31 | pane.html:247 | top level has no heading | needed | — |
| PC32 | pane.html:255 | `state.notice \|\| ""` | **remove**: `notice` is always a string (`ui.md:1388`) (P10) | none |
| PC33 | pane.html:256 | notice hidden when empty | needed (a notice, not a button) | — |
| PC34 | pane.html:262 | during a drag, wait | needed | engine (as PL1) |

**Stylesheet** (state-dependent rules count as conditionals)

| # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|
| PS1 | pane.html:11 | dark scheme | needed | Familiarity (the system's look) |
| PS2 | pane.html:44–45 | close button invisible until hover or keyboard focus | **remove**: a button that appears on hover breaks the standing rule (D121: "buttons in our interface don't appear and disappear") (P1) | none (against the rule) |
| PS3 | pane.html:8–9, 13–14, 39, 51–53 | blue selection (`--shown`), blue drop marker (`--accent`), green running dot (`--running`), amber notice (`--notice-*`) | **change**: colour in the UI, against the standing rule (D130 states it for the shield). Shape and greys can carry each: a filled grey dot, a dark line, a grey selection (P2) | none (against the rule) |
| PS4 | pane.html:54 | `[hidden] { display: none !important }` | **could be simpler**: needed today only because the marker's class `slot` (pane.html:52, 172) collides with the pills' `.slot { display: flex }` (pane.html:38), which would otherwise beat the browser's own `[hidden]` rule. Rename the marker's class and the rule goes (P10) | none (works around our own name clash) |

### 5c. Not loops or conditionals, but against a record

- **PN19, a bug (D86: fixed when found).** `ui.md:358` (`push`) appends a new top-level row after any folder rows, so the list can be `[A (top), B (folder f), N (top)]`, while `draw` shows `A, N, f: B`. Dragging A onto N's top half shows a line above N and sends `move A to 1`. Rust makes `[B, A, N]`, which shows as `A, N, f: B`, so nothing visibly moves. The cause is that there are two orders, the list's and the screen's. It happens only with folders, which today come only from a hand-written `navigator.toml` (G15). Reasoned from the code, not run.
- **`data-ub` attributes** (pane.html:59, 63, 109, 113, 121, 136, 141, 150) exist for the integration tests to find elements, and ship in the plain build. D59's decision lists specific hooks and doesn't name them, but its reason is "the shipped browser carries no code that exists only for tests". This is a question for the Human, not a finding.

---

## PROPOSALS, ranked

Ranked by what each fixes: standing-rule breaches and bugs first, then removals that cost nothing, then smaller tidying.

1. **P1. The close button is always shown** (PS2). Change: delete `.close { opacity: 0; }` and `.pill:hover .close, .close:focus-visible { opacity: 1; }`. Removes: one hover rule. Risk: the pills look busier (a design call, but the rule is the Human's). Test: an integration step that reads the close button's computed opacity on a row the pointer isn't over (1, not 0); today it would read 0.
2. **P2. No colour in the pane** (PS3). Change: greys for `--shown`, `--accent`, `--running`, `--notice-bg/-text`, in both schemes. Removes: four hues. Risk: the drop marker and selection need enough contrast in grey; the Human picks the values. Test: a source check that the pane's colour tokens have equal R, G and B (the same check could cover the bar and the terminal page, which also has amber notice tokens, terminal.html:8).
3. **P3. Remove the 13 `#[cfg(unix)]` in `unix.md`** (UC1), and its paragraph at unix.md:12–13. Removes: 13 attributes that change nothing. Risk: none on Linux or macOS. When Windows comes, one cfg on `mod unix;` (viewer.md:1140). Test: `cargo test` and `cargo build` pass unchanged on Linux (and macOS, D84).
4. **P4. Loopback through the general rules** (VC5, VC19). Change: delete the `localhost` pattern (viewer.md:398); in `is_local_network`, delete the `is_loopback` early return and add `ip.is_loopback() ||` to the IPv6 arm; drop "every loopback host" from the prose list. Removes: one rule pattern (four rules plus one `if-top-url` entry) and one early return. Risk: none found. Test: `the_rules_block_exactly_what_the_guard_refuses` and `local_network_in_every_form_is_local` pass unchanged (the grid has `localhost`, `LocalHost.:8443`, `[::1]`, `[0:0:0:0:0:0:0:1]`, `[::ffff:127.0.0.1]`). A mutant without the IPv6 `is_loopback` fails `[::1]`.
5. **P5. One prefix for the host patterns** (VC15). Change: `const PREFIX: &str = r"^[a-z]+://([^/?#]*@)?";`, one `block` call per host, delete `ANY_SCHEME` and `AFTER_CREDENTIALS`. Removes: half the block rules (116 → 58) and one constant. Risk: WebKit must compile the optional group. It already compiles `(:[0-9]+)?`, which has the same shape, but this one is unchecked. Test: the grid test (model) passes unchanged. On WebKit, the integration guard scenarios (credentials before a local host among them) show it compiles and blocks.
6. **PN19. One order for the rows** (bug). Change (cross-file, `ui.md`): keep rows grouped by folder with top level first, so a new top-level row goes after the last top-level row, not at the end. Then `draw` is one pass that writes a heading when the folder changes (PL4, PL5, PC29, PC30 go). Removes: the second order, a Map, a sort. Risk: the navigator file's row order changes for files that interleave folders (rows are rewritten grouped at the next save). Test: a `ui.md` unit test that `push` after folder rows keeps every top-level row before them; an integration drag in an interleaved file that today sends a no-op move.
7. **P6. `wait`, `write_all` without dead branches** (UC9, UC10, UC20). Change: after the close check, `return Ok(PtyReady::Master { hung_up: fds[0].revents & (POLLHUP | POLLERR) != 0 })`; delete the `POLLNVAL` check; `ErrorKind::WouldBlock` only in `write_all`. The loop stays, for `EINTR`. Removes: two conditionals and an alternative, and the prose for them. Risk: an invalid descriptor would then report `EBADF` from the read or write rather than "the terminal's descriptor is invalid"; nothing reads the message. Test: the eleven master-handle tests (viewer.tests.md:2225–2380) pass unchanged.
8. **P7. The session's simpler rules** (VC37, VC39). Change: `Ready` returns only the held output; delete the `focused` parameter (and `main.md`'s `focused` line); move `(_, None) => {}` above the paste arm, and drop the inner `if let`. Removes: two conditionals, a parameter, one line in main. Risk: relies on `terminal.html:98`'s own `term.focus()` taking effect while the view isn't yet focused (WebKit sets the document's focused element without the view having the keyboard). Unchecked on the engine. Test: an integration step that opens a terminal with New and types with no click (it must still reach the shell); the session unit test drops its `Focus` expectation.
9. **P8. One text limit, no ack limit** (VC23, VC25). Change: `Input { data } | Paste { data } if data.len() > MAX_PASTE_BYTES => None`; delete the ack arm and `MAX_TERMINAL_INPUT_BYTES`. Removes: one constant, one arm, one alternative. Risk: typed text up to 1 MiB is accepted from our own page; it was never paste-guarded at any size. Test: `terminal_messages_are_a_closed_set_with_limits` and `acknowledgements_and_sizes_are_bounded` change their expectations; a session test that an ack of 4 GiB zeroes the count and the shell continues.
10. **P9. One closed check in the reader** (VC50). Change: delete viewer.md:983–985. Removes: one conditional. Risk: one more read call after a close. Test: `output_pauses_until_acknowledged`, `closing_terminals_leaves_no_threads_files_or_cpu_behind` and the dropping tests pass unchanged.
11. **P10. Pane tidying** (PC7, PC9, PC13, PC32, PS4). Change: delete `e.stopPropagation()` in `start`; delete `e.target instanceof Element &&`; `notice.textContent = state.notice`; give the line box `height: 2` and set the height unconditionally; rename the marker's `slot` class (say `half`) and delete the `[hidden]` rule. Removes: five conditionals or rules. Risk: low; the class rename touches the CSS, `target`, and any test that reads the marker's class. Test: the integration drag scenarios (reorder, pair, drop marker) pass unchanged.
12. **P11. Look-alike spaces by rule** (VC31). Change: an arm `c if c.is_whitespace() && c != ' ' => HiddenCharacter(c)` before `is_hidden`, and delete the six space entries. Removes: six list entries. Risk: none. The set is the same (White_Space minus what earlier arms take). Test: `look_alike_spaces_and_separators_are_refused` passes unchanged.
13. **P12. testlog: one macro arm, a loud failure** (TC6, TC3). Change: keep only the `tt` arm (it takes a variable too); `open(path).expect("UB_TEST_LOG can't be opened")`. Removes: one arm. Risk: a test build with a bad log path panics at its first event instead of running silently. Test: the full integration suite passes unchanged.
14. **P13. `Pty::write` returns nothing** (VC51, VC52). Change: `pub fn write(&self, data: &[u8]) { let _ = self.input.send(data.to_vec()); }`, the writer loop `for data in rx { let _ = writer.write_all(&data); }`, and drop the session's two `let _ =`. Removes: one conditional, one error mapping. Risk: after a hangup the writer keeps failing each queued piece at once until the drop; that costs nothing. Test: the tests' `.unwrap()`s on `write` go; `closing_terminals_leaves_no_threads_files_or_cpu_behind` still passes.
15. **P14. The tests import `Duration`** (VC43). Change: move `use std::time::Duration;` into `viewer.tests.md`. Removes: a test-only cfg in product source. Risk: none. Test: `cargo test` builds.

Questions for the Human, not proposals: VC18 (`popup` blocked to local hosts vs D20's "going to a local page is allowed"; `raw` vs its newer names); PC6 (does D121's rule reach the unpair button?); the `data-ub` attributes vs D59's reason; VC11/VC12 (`is_loopback` could become a name check, a `ui.md` change).

## What I did not check

- Nothing was built or run: no `cargo test`, no integration suite, no mutants. Each "test would show" is a prediction.
- Engine behaviour behind P5 (the optional group compiles), P7 (focus before the view is focused), VC18 (`popup` and `raw`), and `dragend` after `drop` in WebKitGTK are unchecked. macOS is unchecked throughout (UC15 on a macOS master in particular).
- PN19 is reasoned from `ui.md`'s `push`/`move_row` and the pane's `draw`/`target`, not reproduced.
- `ui.md`, `main.md`, `wrapper/mod.md` and `terminal.html` were read only at the callers named above, not reviewed.

# Clippy (m4/merge f7ef6da, --all-targets --features test-hooks)
Three distinct warnings, no errors (log: /home/claude/m4/clippy-merge.log):
- blocklist.md:1914 — very complex type (`type_complexity`).
- main.md:2150 — `map_or` can be simplified (`unnecessary_map_or`).
- blocklist.tests.md:708 — very complex type (test code).
To re-run after the T10/T11/T12 merge.

# Appendix: every row that isn't plainly "needed"

All the loop and conditional tables above, concatenated, with every row whose verdict is just "needed" removed (130 of the rows remain). Row numbers and locations are as in the tables above.

## A. Rows with a change in view (58)

Verdicts other than "needed": could be simpler, remove, or tied to a proposal.

| File | # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|---|
| src/blocklist.md | L9 | blocklist.md:703 | `$removeparam` name characters | could be simpler (goes with P2) | Brave |
| src/blocklist.md | L12 | blocklist.md:828 | `validate_options` | could be simpler (goes entirely with P2) | Brave |
| src/blocklist.md | C3 | blocklist.md:201 | `bad_filter_ids.contains(id) \|\| is_badfilter()` | **could be simpler**: the second half is never decisive. `get_id` clears `BAD_FILTER` (blocklist.md:892), so every `$badfilter`'s own identity is in the set and the first half already skips it | Brave (same redundancy upstream, lists.rs:333) |
| src/blocklist.md | C7 | blocklist.md:217–220 | cosmetic: exception or other | **remove**: `cosmetic_rule` only ever writes `CssDisplayNone` (blocklist.md:2159), so the `IgnorePreviousRules` arm never runs. Push straight to `other_rules` | Brave (vestigial upstream too) |
| src/blocklist.md | C20 | blocklist.md:580–582 | right anchor; `filter_index_end > 0 &&` | **could be simpler**: implied by `end > start` (start ≥ 0) | Brave (same upstream) |
| src/blocklist.md | C24 | blocklist.md:703 | plain `$removeparam` name | could be simpler (P2) | Brave |
| src/blocklist.md | C28 | blocklist.md:740, 747 | empty redirect value | could be simpler (P2) | Brave |
| src/blocklist.md | C29 | blocklist.md:752 | `$csp` value or none | could be simpler (P2) | Brave |
| src/blocklist.md | C30 | blocklist.md:755, 758 | empty / non-plain removeparam | could be simpler (P2) | Brave |
| src/blocklist.md | C34 | blocklist.md:829–836 | csp / content type / modifier | could be simpler (P2) | Brave |
| src/blocklist.md | C35 | blocklist.md:838 | csp with content types | could be simpler (P2) | Brave |
| src/blocklist.md | C36 | blocklist.md:841 | more than one modifier | could be simpler (P2) | Brave |
| src/blocklist.md | C47 | blocklist.md:1154 | removeparam defaults | could be simpler (P2) | Brave |
| src/blocklist.md | C64 | blocklist.md:1257 | `$generichide` without `@@` | could be simpler (P2) | Brave |
| src/blocklist.md | C65 | blocklist.md:1261 | removeparam with `@@` | could be simpler (P2) | Brave |
| src/blocklist.md | C69 | blocklist.md:1291 | method with generichide | could be simpler (P2) | Brave |
| src/blocklist.md | C81 | blocklist.md:1475–1479 | choose `ActionRulesUnsupported` vs `InvalidActionSpecifier` | **could be simpler**: chooses between two error names nothing reads (only `DoubleNegation` is read, in a test). One `Err` would do | none (ours; Brave had two paths because it built the action) |
| src/blocklist.md | C92 | blocklist.md:1536 | scriptlet `+js(...)`; `line.len() - suffix_start_index > 4` | **could be simpler**: implied by `starts_with("+js(") && ends_with(')')` | Brave (same upstream) |
| src/blocklist.md | C98 | blocklist.md:1762 | no scheme | **could be simpler**: duplicated. `url_filter` calls `scheme(v)?` again (blocklist.md:1845) right after; one of the two is never decisive | D110 (the second crash), D119 |
| src/blocklist.md | C125–C128 | blocklist.md:2021–2032 | redirect / generichide / csp / removeparam refused | could be simpler (P2: refused at parse, these four go) | Brave |
| src/blocklist.md | C130 | blocklist.md:2035–2043 | load type; the final `else vec![]` | **could be simpler**: unreachable since `can_match` refuses a filter for no party | Brave (reachable upstream, where it gave "all parties") |
| assets/content/anchoring.js | A53 | anchoring.js:290 | `moved !== 0` | **could be simpler**: a `scrollBy` of 0 changes nothing | none |
| assets/content/anchoring.js | A54 | anchoring.js:295 | top-level block | could be simpler: merge with A57 | none |
| assets/content/anchoring.js | A55 | anchoring.js:299 | target is an Element | could be simpler (I believe a mouseover target is always an Element; unchecked) | none |
| assets/content/anchoring.js | A56 | anchoring.js:302 | pointer leaves the page | **could be simpler**: the same test as A11 for the same event (P4) | D127 |
| assets/content/anchoring.js | A57 | anchoring.js:314 | top-level observer | could be simpler: merge with A54 | none |
| src/viewer.md | VC5 | viewer.md:157–159 | early return for `is_loopback` | **could be simpler**. Decisive only for `[::1]`: `localhost` has no dot (VC7), `127.0.0.1` is `ip.is_loopback()` (VC8), `[::ffff:127.0.0.1]` goes through the mapped recursion (VC10). `ip.is_loopback() |  ` in the IPv6 arm gives the same answer for every host (P4) none (for the early return) |
| src/viewer.md | VC11 | viewer.md:206–210 | `is_loopback` by host kind | **could be simpler** (cross-file). Its only other caller, `ui.md:782` (`looks_like_host`), reads the result only in its `Domain` arm, so the IPv4 and IPv6 arms decide nothing there; in `is_local_network` only `[::1]` is decisive (VC5). Narrowing it to the name is a `ui.md` and test change, so it is listed, not proposed | none (for the IP arms) |
| src/viewer.md | VC12 | viewer.md:209 | `[::ffff:127.0.0.1]` counts as loopback | **could be simpler**: never decisive for either caller (same reasons as VC11) | none |
| src/viewer.md | VC15 | viewer.md:280–281, 324, 332 | each host matched twice: after the scheme, and after credentials | **could be simpler**: one prefix `^[a-z]+://([^/?#]*@)?` says both. WebKit's subset already compiles a quantified group holding a quantified class: every pattern here ends in `(:[0-9]+)?`. That makes 58 block rules instead of 116 (29 host patterns) and removes a constant (P5) | engine (credentials in a subresource URL) for the purpose; none for the duplication |
| src/viewer.md | VC19 | viewer.md:398 | pattern `localhost\.?(:[0-9]+)?/` | **remove**: the single-label pattern on the next line, `[^./:@\[]+\.?(:[0-9]+)?/`, matches `localhost` and every port and trailing-dot form of it, and `is_local_network` covers it the same way (no dot) (P4) | none |
| src/viewer.md | VC23 | viewer.md:511 | typed text over 64 KiB → drop | **could be simpler**: a limit of its own with no stated purpose beyond D7's "not oversized", which VC22 already enforces. It doesn't protect the paste guard (typed text skips it at any size). One text limit, `MAX_PASTE_BYTES`, for both (P8) | none (for a second limit) |
| src/viewer.md | VC25 | viewer.md:513 | ack over `MAX_PASTE_BYTES` → drop | **remove**. `ack` already saturates (VC47), so any ack of at least the count in flight (at most `MAX_IN_FLIGHT` + 16 KiB) zeroes it. Dropping a larger one changes nothing except that the count isn't zeroed, and the bound is tied to the paste limit, which has nothing to do with acks. `u32` bounds it already (P8) | none |
| src/viewer.md | VC31 | viewer.md:644–677 | `is_hidden`, 33 hand-kept entries | **could be simpler**, in part. The six space entries (`00A0`, `1680`, `2000–200A`, `202F`, `205F`, `3000`) are exactly Unicode White_Space minus what earlier arms already catch (tab, line breaks, controls) and the plain space, so one rule, `c.is_whitespace()` (std), says them (P11). The rest has no std rule (std exposes no general category) and no new package may be added, so the list is needed | D11 |
| src/viewer.md | VC36 | viewer.md:750 | no empty write at ready | could be simpler, a little: without it the page gets `write('')`, draws nothing and acks 0. It is deliberate and tested (`a_session_holds_output_until_its_page_is_ready`), so not proposed | none |
| src/viewer.md | VC37 | viewer.md:751 | focus the terminal at ready if focused | **remove** (cross-file): `terminal.html:98` calls `term.focus()` itself, unconditionally, right after sending `ready`, so the page has already done what this asks. Removing it also removes the `focused` parameter and `main.md`'s `focused` computation (P7) | none |
| src/viewer.md | VC39 | viewer.md:755 | paste with no shell: answer, write nothing | **could be simpler**: place `(_, None) => {}` before the paste arm, and the session drops everything but `ready` when it has no shell, one rule instead of two. The page then isn't told "accepted" for a paste that went nowhere (P7) | none |
| src/viewer.md | VC43 | viewer.md:829 | `#[cfg(test)] use Duration` | **could be simpler**: an import in product source that exists only for the tests; `viewer.tests.md` can import it itself (P14) | none |
| src/viewer.md | VC50 | viewer.md:983 | after the wait, stop if closed | **remove**: redundant with VC48. The next read either sees the close (`wait` checks it first) and returns 0, or reads data and VC48 stops it (P9) | none |
| src/viewer.md | VC51 | viewer.md:1002 | writer: stop at the first failed write | could be simpler: its only effect is that `Pty::write` then returns an error, which every product caller discards (`let _ =`, viewer.md:756, 766); the writer ends at the drop anyway (P13) | none |
| src/viewer.md | VC52 | viewer.md:1026 | `write` fails once the writer stopped | goes with VC51 | none |
| src/wrapper/unix.md | UC1 | unix.md:32–45, 54, 62, 75, 93, 121, 167 | 13 × `#[cfg(unix)]` | **remove**. They change nothing: `viewer.md:1141` (`use unix::*`) and `Pty`'s fields use these items with no cfg, so off Unix the library fails to compile whatever these say, and `wrapper/mod.md:52–53` records that neither crate compiles for Windows. When a Windows master side is written (D71's reopen trigger), one cfg on `mod unix;` is the place (P3) | none |
| src/wrapper/unix.md | UC9 | unix.md:144 | master reported nothing → wait again | **remove**: unreachable. With no timeout, `poll` returns only when some descriptor has `revents`, and filedescriptor's macOS `select` does too (each set bit becomes `POLLIN`/`POLLOUT`/`POLLERR`; checked in 0.8.3's source). When `fds[1]` has none, `fds[0]` has some (P6) | none |
| src/wrapper/unix.md | UC10 | unix.md:141 | `POLLNVAL` → error | **remove**: the handle's descriptor is an owned `File`, so it is open while the handle exists; if it ever were invalid, the read or write that follows fails with `EBADF`, which is returned anyway (UC16, UC20). macOS's `select` never reports it. No test reaches it (P6) | none |
| src/wrapper/unix.md | UC20 | unix.md:198 | interrupted or would block → retry | **could be simpler**: drop `Interrupted`. The file's own argument (unix.md:158–161) is that a non-blocking descriptor never sleeps, so there is no `EINTR`; the read doesn't retry it, and the write needn't (P6) | OS (WouldBlock only) |
| src/testlog.md | TC3 | testlog.md:47 | file can't be opened → silently off | **could be simpler, louder**: only a test build reads it, and a harness that names an unwritable log then sees no events and waits until its own timeouts, so the cause shows as a symptom (D86). `expect` costs no lines (P12) | none (prose gives a reason, no decision) |
| src/testlog.md | TC6 | testlog.md:108–117 | two macro arms: a variable, or inline | **could be simpler**: `json!(x)` on a variable already calls `to_value`. The first arm only swaps a panic for `null` on a failure the two types it logs (`PaneState`, the downloads state, both derived `Serialize` with string keys) can't have, in a test build (P12) | none |
| assets/chrome/pane.html | PL4 | pane.html:240–243 | group rows by folder | **could be simpler** (cross-file, goes with PN19): if `ui.md` kept rows in display order, `draw` is one pass that writes a heading when the folder changes | none |
| assets/chrome/pane.html | PL5 | pane.html:245 | top level first | goes with PL4 | none |
| assets/chrome/pane.html | PC7 | pane.html:159 | `stopPropagation` at dragstart | **remove**: no ancestor of a grip or a pill listens for `dragstart` (the only listeners are on them), so it stops nothing (P10) | none |
| assets/chrome/pane.html | PC9 | pane.html:174 | the line gets its height from CSS, the slot from the box | **could be simpler**: give the line box `height: 2` in `target` and drop the ternary and `#marker.line`'s height (P10) | none |
| assets/chrome/pane.html | PC13 | pane.html:192 | `e.target instanceof Element` | **remove**: the listeners are on `#list`, so the target is always an element inside it (P10) | none |
| assets/chrome/pane.html | PC29 | pane.html:241 | start a folder's list | goes with PL4 | — |
| assets/chrome/pane.html | PC30 | pane.html:245 | sort comparator | goes with PL4 | — |
| assets/chrome/pane.html | PC32 | pane.html:255 | `state.notice \|\| ""` | **remove**: `notice` is always a string (`ui.md:1388`) (P10) | none |
| assets/chrome/pane.html | PS2 | pane.html:44–45 | close button invisible until hover or keyboard focus | **remove**: a button that appears on hover breaks the standing rule (D121: "buttons in our interface don't appear and disappear") (P1) | none (against the rule) |
| assets/chrome/pane.html | PS3 | pane.html:8–9, 13–14, 39, 51–53 | blue selection (`--shown`), blue drop marker (`--accent`), green running dot (`--running`), amber notice (`--notice-*`) | **change**: colour in the UI, against the standing rule (D130 states it for the shield). Shape and greys can carry each: a filled grey dot, a dark line, a grey selection (P2) | none (against the rule) |
| assets/chrome/pane.html | PS4 | pane.html:54 | `[hidden] { display: none !important }` | **could be simpler**: needed today only because the marker's class `slot` (pane.html:52, 172) collides with the pills' `.slot { display: flex }` (pane.html:38), which would otherwise beat the browser's own `[hidden]` rule. Rename the marker's class and the rule goes (P10) | none (works around our own name clash) |

## B. Needed, with a qualification (72)

The verdict is "needed", but with a note: a reason given in place, a dependency on a proposal, a cost, or an edge.

| File | # | Location | Purpose | Verdict | Justification |
|---|---|---|---|---|---|
| src/blocklist.md | L11 | blocklist.md:794–811 | `$method=` values | needed (identity only: methods convert as if absent) | Brave |
| src/blocklist.md | L13 | blocklist.md:920 | sort `$domain=` into allowed / negated | needed (read only by the `$badfilter` identity and the "has domains" test) | Brave, D117 |
| src/blocklist.md | L15 | blocklist.md:951 | any capital (to avoid a copy) | needed (trivial) | Brave |
| src/blocklist.md | L17 | blocklist.md:1086 | apply each method | needed (identity only) | Brave |
| src/blocklist.md | L21 | blocklist.md:1650–1653 | rule all ASCII | needed (selector and url-filter parts; see C94) | Brave, WebKit |
| src/blocklist.md | C27 | blocklist.md:722–782 | option table, 52 arms (names, aliases, refused negations) | needed, except the 9 arms for `redirect`/`rewrite`/`redirect-rule`/`csp`/`removeparam`/`generichide`/`ghide`, which exist only to be refused later (P2) | Brave |
| src/blocklist.md | C31 | blocklist.md:797 | `~method` | needed (identity only) | Brave |
| src/blocklist.md | C32 | blocklist.md:801–809 | GET / HEAD / POST else ignored | needed (identity only) | Brave |
| src/blocklist.md | C38 | blocklist.md:928, 933 | later `$domain=` replaces a half only if it has that kind | needed (identity) | Brave, D117 |
| src/blocklist.md | C39 | blocklist.md:951 | lowercase only if a capital | needed (trivial) | Brave |
| src/blocklist.md | C42 | blocklist.md:1044–1099 | apply option, 28 arms | needed, except the `Redirect`, `RedirectRule`, `Removeparam`, `Csp`, `Generichide` arms (P2) | Brave |
| src/blocklist.md | C43 | blocklist.md:1092 | method on / off | needed (identity) | Brave |
| src/blocklist.md | C45 | blocklist.md:1150 | negated type implies all network types (not for removeparam) | needed; the `!IS_REMOVEPARAM` half goes with P2 | Brave |
| src/blocklist.md | C66 | blocklist.md:1269–1274 | `\|\|host^` also blocks documents (6 conditions) | needed; the removeparam condition goes with P2 | Brave |
| src/blocklist.md | C67 | blocklist.md:1281 | any method | needed (identity) | Brave |
| src/blocklist.md | C68 | blocklist.md:1283–1284 | only negated methods | needed (identity) | Brave |
| src/blocklist.md | C94 | blocklist.md:1650–1653 | all ASCII | needed for selector and url-filter; the two domain parts are never decisive (names are ASCII by then: lowercased ASCII or IDNA output) | Brave, WebKit |
| src/blocklist.md | C95 | blocklist.md:1741–1742 | site name WebKit reads | needed; `b.is_ascii()` and `!b.is_ascii_uppercase()` are never decisive for the converter's inputs (IDNA lowercases: checked, `A.COM` → `a.com`; `from_options` lowercases first). They still matter for `readable_by_webkit` in the tests, on Brave's rules. Note: the empty-name check doesn't see through the `*` prefix network names carry (see P6) | D120 |
| src/blocklist.md | C97 | blocklist.md:1759 | no type: tests `FROM_ALL_TYPES`, so a document-only filter passes and becomes `"resource-type":[]` | needed as built, but see **P1** | D119 |
| src/blocklist.md | C108 | blocklist.md:1879 | empty expression means any address | needed; good: one rule covers Brave's "no pattern" arm and D125's case | D125 |
| src/blocklist.md | C111 | blocklist.md:1921 | no `$`: unreachable (domains imply parsed options, so a `$`) | needed only by the file's own "no `unwrap`" rule (blocklist.md:70–76), not by a decision | none (style rule) |
| src/blocklist.md | C118 | blocklist.md:1957 | nothing usable left | needed; placed after C117 on purpose | Brave, D134 |
| src/blocklist.md | C137 | blocklist.md:2127, 2132 | `if let Ok(encoded)`: a site IDNA refuses is dropped | needed as Brave, but inconsistent with D120/D134; see **P3** | Brave |
| assets/content/anchoring.js | AL2 | anchoring.js:117–121 | can a wheel/key turn scroll an element around the target | needed as built (see P7) | D140 |
| assets/content/anchoring.js | AL4 | anchoring.js:221 | register press listeners | needed (setup) | D135 |
| assets/content/anchoring.js | AL5 | anchoring.js:222 | register click listeners | needed (setup) | D135 |
| assets/content/anchoring.js | AL8 | anchoring.js:265–266 | every earlier sibling of the element and of each ancestor | needed: the exact set whose size can push it; nothing simpler covers the same. Cost: on a long list it watches every item above, rebuilt on every mutation batch | D127 |
| assets/content/anchoring.js | A8 | anchoring.js:88 | same screen place teaches nothing | needed: this is "set when the pointer stops", telling the engine's own events after a page change from a real move | D140 |
| assets/content/anchoring.js | A11 | anchoring.js:100 | pointer leaves the document | needed; duplicated by A56 (P4) | D135 |
| assets/content/anchoring.js | A12–A18 | anchoring.js:109–124 | `room`, `scrollsOn` (auto/scroll/overlay), `pageLocked` (root/body, hidden/clip), `canScroll` element and page tests | needed as built; a list re-deriving the engine's own "will this scroll" (P7) | D140 ("a wheel turn that scrolls nothing teaches nothing") |
| assets/content/anchoring.js | A19 | anchoring.js:128–129 | the nine scrolling keys | needed as built (P7) | D140 |
| assets/content/anchoring.js | A20 | anchoring.js:130–131 | in a field (Space also on button/summary) | needed: without it an arrow in a field opens a turn no scroll closes, and a later page scroll would count as the user's | D140 |
| assets/content/anchoring.js | A22 | anchoring.js:140 | turn can't scroll anything | needed as built (P7) | D140 |
| assets/content/anchoring.js | A23 | anchoring.js:144 | the once-listener sees only its own event | needed (if the page stopped propagation, the next event of that type removes it) | none needed beyond correctness |
| assets/content/anchoring.js | A26 | anchoring.js:154 | first keydown resets `pageScrolled` | needed with A32 | D140 |
| assets/content/anchoring.js | A29 | anchoring.js:163 | retake at keyup unless a turn or the page scrolled | needed as built; the `!pageScrolled` half is a special case (P8) | D140 (code comment, not D140's text) |
| assets/content/anchoring.js | A32 | anchoring.js:170 | a scroll while a key is held and no turn | needed as built (P8). Note: it is also set by anchoring's own compensating `scrollBy`, so an insertion during typing suppresses the keyup retake too | D140 (code comment) |
| assets/content/anchoring.js | A43 | anchoring.js:235 | scrolls for anchoring (auto/scroll/hidden/overlay) | needed; differs from A13 on purpose (`hidden` can be scrolled by script, not by the wheel) | D132 |
| assets/content/anchoring.js | A51 | anchoring.js:283–286 | held element removed: let go | needed; D132 leaves "removed" open, and this is the choice made | D132 (open) |
| src/viewer.md | VL2 | viewer.md:279–282 | two block rules per host pattern | needed (but see VC15: one prefix would do) | engine: no alternation, so one rule per host |
| src/viewer.md | VL5 | viewer.md:367 | fixed patterns to strings | needed (trivial) | — |
| src/viewer.md | VC3 | viewer.md:89 | username **or** password → refuse | needed (both halves: `https://:pw@h` has only a password) | D20 |
| src/viewer.md | VC4 | viewer.md:92 | plain `http:` to a non-local host → refuse | needed. `is_some_and`: an `http:` URL always has a host (WHATWG special scheme), so the `None` side never decides; it is Option handling, not a special case | D9 |
| src/viewer.md | VC8 | viewer.md:167–171 | IPv4: loopback, private, link-local, unspecified, carrier-grade NAT | needed. CGN by hand: `Ipv4Addr::is_shared` is unstable | D20 |
| src/viewer.md | VC14 | viewer.md:254 | `expect` on serializing | needed (never fires) | API |
| src/viewer.md | VC17 | viewer.md:296–303 | two rules per pattern: subresources, child-frame documents | needed: a `load-context` applies to the whole trigger, so one rule with both would miss subresources of the top frame | engine, D20 |
| src/viewer.md | VC18 | viewer.md:312–315 | which load types are blocked | needed, with two **questions**. (a) `popup`: if WebKit runs content rules for a new window (I believe it does: that's what the type exists for; unchecked), a public page's pop-up to a local host is blocked, while D20 says "going to a local page is allowed: a link, a redirect, a script or a form opens it". The grid test models only `image` and `document`, so this is untested. (b) `raw` may be WebKit's old name for `fetch` + `websocket` + `other` + `ping` (unchecked for WebKitGTK 2.40), so four entries might duplicate it. Neither is proposed until checked | engine, D20 |
| src/viewer.md | VC24 | viewer.md:512 | paste over 1 MiB → drop | needed: agrees with the page's own limit (`ubLimits.maxPaste`) | D7 |
| src/viewer.md | VC26 | viewer.md:514 | size 1–1000 by 1–500 | needed for zero (a terminal of no size). The upper bounds are ours and no decision records them; they are reasonable (they keep a page bug from asking programs for huge screens) | D7 |
| src/viewer.md | VC34 | viewer.md:723 | `window.ub &&` before `focus()` | needed: `main.md:356` sends it whenever a terminal is focused, which can be before its page has loaded | engine (a script can run before the page defines `ub`) |
| src/viewer.md | VC40 | viewer.md:762 | no shell: drop | needed: a session without a shell lives until its `PtyExited` is handled, so a failed start ends like any other | D53 (main.md:1472–1475) |
| src/viewer.md | VC48 | viewer.md:974 | after a read, stop if closed | needed for the stated guarantee "no output once closed": it is what catches a read that raced the close. (Main also drops output for a gone view as a stale event, main.md:672, so the guarantee itself is a choice) | D53 |
| src/viewer.md | VC53 | viewer.md:1030 | a failed resize ignored | needed; reason in prose | — |
| src/viewer.md | VC54 | viewer.md:1036 | ack saturates | needed (the one rule once VC25 goes) | — |
| src/wrapper/unix.md | UL1 | unix.md:124 | `wait`: retry | needed **only** for a wait interrupted by a signal; the "neither ready, wait again" path is unreachable (UC9) | OS (EINTR; tested by `a_wait_interrupted_by_a_signal_waits_again`) |
| src/wrapper/unix.md | UC15 | unix.md:178–182 | would block: end if hung up, else wait again | needed: without it a level-triggered hangup spins. For a real Linux master `EIO` comes first, so it is reached only on other descriptors (tested with a socket); macOS unchecked | OS |
| src/wrapper/unix.md | UC18 | unix.md:192 | write on hung-up master → error | needed: a hung-up master still accepts writes (`writing_to_a_terminal_nobody_has_open_fails`) | OS |
| src/wrapper/unix.md | UC19 | unix.md:196 | wrote 0 → `WriteZero` | needed: unreachable on a terminal, but without it a 0 would spin; it is `std`'s own `write_all` rule | API (`Write::write_all` contract) |
| src/testlog.md | TC4 | testlog.md:75 | no file → return | needed: it is how `write` gets the file | — |
| src/testlog.md | TC5 | testlog.md:78 | write error ignored | needed; reason in prose | — |
| assets/chrome/pane.html | PL1 | pane.html:195 | the row under the pointer, by id | needed: the DOM can be older than `latest` during a drag | engine (WebKit loses a drag whose element is removed) |
| assets/chrome/pane.html | PL8 | pane.html:270 | cancel three drag events | needed (a three-item list) | D7, D82; engine |
| assets/chrome/pane.html | PC2 | pane.html:110 | a dot while running | needed (state, not a button); but see PS3 (green) | WHAT.md (D30) |
| assets/chrome/pane.html | PC3 | pane.html:117 | title, else detail | needed (a pill always has a name). Side effect: an untitled pill shows its host twice, on both lines | — |
| assets/chrome/pane.html | PC6 | pane.html:147 | pair: second pill and an unpair button | needed for the pill. **Question** on the button: by the rule D121 records ("buttons in our interface don't appear and disappear"), an unpair button present on every row and disabled on a single-page row would follow it as the shield does. Human to rule whether the rule reaches row contents | D40 |
| assets/chrome/pane.html | PC10 | pane.html:179 | `if (drag)` in `end` | needed: `end` runs at both `drop` and `dragend` | — |
| assets/chrome/pane.html | PC14 | pane.html:193 | `el &&` before the row lookup | needed (the pointer can be between rows) | — |
| assets/chrome/pane.html | PC17 | pane.html:201 | dragged row gone, or another folder | needed. The comment says moving stays in its folder "by this page's own choice"; G15 ("moving pages between them") is the record, and a cross-folder index would be regrouped by `draw` anyway | G15 |
| assets/chrome/pane.html | PC19 | pane.html:204 | index after removal | needed (matches `move_row`) | — |
| assets/chrome/pane.html | PC20 | pane.html:205 | no move → no marker | needed, but **wrong when folders interleave** (PN19) | D82 (what the user sees is what happens) |
| assets/chrome/pane.html | PC22 | pane.html:210 | page: gone, own row, a pair, another folder | needed so the marker never promises a drop Rust refuses; it repeats `ui.md:452`'s three refusals in the page, a second copy of one rule that could drift | G15, D40 |
| assets/chrome/pane.html | PC33 | pane.html:256 | notice hidden when empty | needed (a notice, not a button) | — |
