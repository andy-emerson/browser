# Block lists: EasyList and EasyPrivacy as WebKit's content rules

This Source Code Form is subject to the terms of the Mozilla Public License,
v. 2.0. If a copy of the MPL was not distributed with this file, You can
obtain one at https://mozilla.org/MPL/2.0/.

This is part of the viewer (`WHAT.md`, "The four parts"; `viewer.md`, "The
block lists' content rules"): it turns the text of EasyList and EasyPrivacy
into the JSON rules WebKit's content blockers read, the same format as the
local-network guard's rules. WebKit then does the blocking (D102). `convert`
is the whole interface: lists in, two lists of rules out (blocking and
hiding, compiled apart), which serialize to that JSON.
The browser fetches the lists, and compiles and applies the rules, elsewhere
(D103, D107).

## Where this comes from

This file is Brave's converter, taken into our code (D110). Brave's
`adblock` crate converts lists to Apple's content-blocking format already,
but as a package it brings in a deprecated feature (through `itertools`),
and one malformed list line crashes its conversion.

- **Origin:** adblock-rust by Brave (https://github.com/brave/adblock-rust),
  version 0.13.5, commit f3f72f8471a92eb3b1d50ed29f282e4e36a79b35, under the
  MPL 2.0. Its authors, as its `Cargo.toml` names them, are Anton Lazarev
  and Andrius Aucinas. Its source files carry no notice of their own; the
  crate's licence file is the MPL's text.
- **What was taken:** the conversion (`src/content_blocking.rs`), the list
  handling it is called from (`FilterSet::into_content_blocking`,
  `parse_filters`, `parse_filter` and `detect_filter_type` in
  `src/lists.rs`), and as much of the filter parsers as the conversion uses:
  `src/filters/network.rs` (`NetworkFilter::parse`, its masks, `get_id`),
  `src/filters/abstract_network.rs` (the options) and
  `src/filters/cosmetic.rs` (`CosmeticFilter::parse` and the hostnames
  before its `##`). Brave's matching engine, its storage format and
  everything else is left out.
- **Built as Brave's crate is built without its default features**, with
  `content-blocking` on, as the probe that showed the crash built it: CSS
  selectors aren't validated, and full regular-expression filters (`/.../`)
  aren't parsed. With the feature on, Brave's conversion refuses them
  instead, so Brave skips them either way; ours rewrites them (below).

What we changed, and why:

- **The crash** (`content_blocking.rs:477`). Brave writes each `$domain=`
  value as punycode with `idna::domain_to_ascii(..).unwrap()`, on the
  assumption that the filter's parsing already checked it. It didn't: the
  parser only hashes those values. So a value IDNA refuses panicked. Here
  such a name is one that can't be written, as below: an "only on" name
  makes the filter unconvertible, and an exception name is dropped.
  `from_options` below has the fix.
- **No crates beyond the standard library, `serde` and `idna`.** Brave's
  `itertools` (one `partition_map`), `regex` (escaping, finding a
  separator, one character class), `memchr` (finding bytes), `bitflags` (the
  masks) are replaced by standard-library code doing the same, and the
  error messages `thiserror` wrote are dropped, since nothing reads them.
  `idna` is the version already in our tree through `url`.
- **Exact filter identities instead of hashes.** Brave finds the filter a
  `$badfilter` cancels by a 64-bit hash of its parts (seahash and FxHash,
  two more crates). Here the identity is the parts themselves, so two
  different filters can never collide; see below for where that gives a
  different result from Brave's.
- **Deterministic output.** Brave keeps a rule's resource types in a
  `HashSet`, so their order changes from run to run. Here they're a sorted
  set, so the same lists always give the same JSON.
- **Only what the conversion uses.** No debug mode (the conversion needs the
  original line, so it is always kept), no hosts-file format, no parse
  options, no list metadata, no tokens, no redirect resources or scriptlet
  arguments (a scriptlet is never converted), and no rule fields or types
  that no filter converts to. Where Brave parsed something only for the
  conversion to refuse it (an action, a scriptlet, and the network options
  `$rewrite`, `$redirect-rule`, `$csp` and `$removeparam`, and
  `$redirect` on an exception or with `$important`), the parser refuses
  it instead. Where Brave
  unwrapped a search that can't fail, the code returns an error instead.
- **A second crash** (Brave's `url_filter`, its `unreachable!("Invalid
  scheme information")`), found in review. Parsing can leave a filter with
  no scheme (`|ws://$~websocket`), which Brave assumed it never did. Here
  that filter is unconvertible (`NoScheme`) and skipped; `scheme` below has
  the fix. Nothing here uses `unreachable!`, `unwrap` or `expect`.
- **`$badfilter` identity differs from Brave's.** Brave hashes a filter's
  allowed `$domain=` sites and then its negated ones into one hash with
  nothing between, so `||x^$domain=a.com` and `||x^$domain=~a.com` have
  the same identity, and a `$badfilter` of either cancels both (and
  likewise `$domain=b.com|a.com` and `$domain=a.com|~b.com`, when the hashes
  sort that way). Ours compares the parts, so a `$badfilter` cancels only
  the filter it repeats. This changes which rules some lists give; today's
  EasyList and EasyPrivacy give the same rules either way (D117).
- **Filters that can match nothing are skipped** (D119). A filter for
  neither party (`$third-party,~third-party`), or with every type a request
  can have negated, never matches in Brave's engine, but Brave's converter
  writes a rule for it with an empty `load-type` or `resource-type`, which
  in WebKit means every one: a rule blocking every load its pattern
  matches. Here such a filter is unconvertible (`NoParty`, `NoRequestType`),
  as is one with no scheme. `can_match` below has the check.
- **Filters with a site name WebKit can't read are skipped** (D120). WebKit
  compiles a rule set all or nothing, and reads each `if-domain` and
  `unless-domain` name as part of a regular expression (see
  `webkit_reads_site_name`). Brave writes names such as `a^b.com`,
  `esports.|gg`, `(x.com`, `a[z-a.com` and an empty one (from `~,##.ad`),
  and one such
  line makes WebKit refuse the whole set, switching blocking off. Here that
  filter is unconvertible (`SiteNameWebKitCantRead`), except for an
  exception name (`~name`, which Brave writes in `unless-domain`, ours in
  `unless-top-url`): that name is dropped and the filter kept (D134), with
  no exceptions if none is left. Such a name can't be a real host name, so Brave's own engine would
  never match it to a page either: dropping it gives what Brave's engine
  does. (WebKit itself reads some such names as patterns that do match
  real hosts, `*a(b)c.com` matching `abc.com`; `[` names it never
  matches.) So EasyPrivacy's `||0.0.0.0^` and `||[::]^` filters convert
  without `~[::1]` and `~[::]`. A filter left with nothing usable once they
  are dropped is still refused. A `#@#` filter has no `~` names (the parser
  refuses `~name#@#` as a double negation); a name of its own that WebKit
  can't read excepts nothing (it can't be a real host).
- **A site name IDNA refuses is one that can't be written** (CA-P3 of the
  M4 review, ruled B). It is treated as one WebKit can't read, above: an
  "only on" name refuses the filter, an exception name is dropped, and a
  `#@#` filter's excepts nothing. Brave drops it from a cosmetic filter,
  which widens the filter (`xn--zz.example##.ad` hides `.ad` on every
  site, and so does the un-hide `xn--zz.example#@#.ad`), and panics on one
  in a network filter (the crash above). None of today's lists has one.
- **A filter for the page itself blocks the page** (D156). `$document`
  means the page: `||host^$document` keeps the user off that site. Brave
  writes it with an empty type list, which WebKit reads as every type, and
  the first-party document exception then undoes it for the page, so it
  blocks everything the site loads except the page, the reverse of what it
  means. Here it is written for documents and placed after that exception
  (565 blocks and 1 exception in today's EasyList); see `convert` and
  `for_page`.
- **Element hiding hides on the page itself** (M5). Brave puts every
  hiding rule before the first-party document exception, which matches the
  page's own load, so on it WebKit dropped them all, and hid nothing on the
  page the user goes to until the page loaded something else. Here hiding
  is in a rule list of its own (below), which that exception isn't in;
  the page exceptions still undo it on their pages; see `convert`.
- **Two rule lists, one for blocking and one for hiding** (T21 part C,
  the Human, 2026-11-20). Brave writes one list. Within one list an
  exception (`ignore-previous-rules`) undoes every earlier rule that
  matched, blocks and hiding alike, so an exception for every load of a
  site's pages, which a page exception and `$generichide` mean, would
  also have undone that site's blocks (`$generichide`) or couldn't be
  written at all. Here `convert` gives two lists, `blocking` and
  `hiding`, which the browser compiles and applies apart: WebKit applies
  each list's exceptions within that list only (probed earlier with
  WebKitGTK 2.52.6: hiding compiled as its own list, with a
  `$generichide` exception matching every load of the site, kept the
  generic hiding off after the page's loads, and the network list still
  blocked). See `convert` and `on_its_pages`.
- **A filter for pop-ups blocks the pop-up** (Q6). Brave's engine refuses
  `$popup` (an option its parser doesn't know), and with it
  `$document,popup`. Here `$popup` is WebKit's own `popup` type, so
  `||host^$popup` keeps a page from opening a window there with
  `window.open` (a link that opens a new window, `target=_blank`, isn't
  stopped: WebKit's type doesn't cover it, reproduced in Q6's review) and
  `$document,popup` blocks the page both ways, as the list writes it. A
  pop-up exception (`@@...$popup`) goes after every pop-up block (2,977
  `$popup` filters in today's EasyList, 42 of them exceptions and 7
  `$document,popup`; none in EasyPrivacy); see `convert`, `for_page` and
  `resource_types`. A negated `$~popup` refuses the filter. A pop-up
  filter's sites (`$popup,domain=`) are the opener's: the top page, as
  every filter's sites are (below).
- **A hiding exception undoes the hiding it names** (the converter-skips
  audit, part B). Brave writes `site#@#selector` as a hiding rule of its
  own, "hide everywhere but on site", which does nothing where a generic
  filter hides that selector (305 of EasyList's 340 on 20 Nov 2026) and
  hides it on every other site where none does (the other 35). Here it has
  no rule: its sites are taken out of the hiding filters of its selector,
  in every list given; see `cosmetic_rule`.
- **`$match-case` and `$to=`** (the converter-skips audit, part B; none
  in today's lists). Brave refuses both. Here `$match-case` sets WebKit's
  `url-filter-is-case-sensitive` and keeps the pattern's case, and
  `$to=name` writes the request's host into the rule's expression; see
  `to_filters`.
- **`$xmlhttprequest` is WebKit's `fetch`** (the converter-skips audit,
  part B). Brave writes it as `raw`, which also covers WebSockets, beacons
  and pings (95 of EasyList's filters and 167 of EasyPrivacy's, 20 Nov
  2026); WebKitGTK 2.52 and Safari 16.0 both have `fetch`, exactly XHR and
  `fetch()`; see `CbResourceType`.
- **A named type less a negated one is the named type** (round 3 of
  part B's review). `$image,~script` is images in Adblock Plus and
  uBlock Origin, which the lists are written for: with a type named, the
  negated ones only take away from it. Brave's parser widens any filter
  with a negated type to every type but the negated ones, so it blocked
  frames, stylesheets and every other type but scripts. Adblock Plus
  reads the options in order, so there `$~script,image` is every type but
  scripts; here order is ignored, as uBlock Origin is understood to read
  them (unchecked). Here a named type keeps the filter to the
  types named, less those negated (none of the 135 filters with a negated
  type in either list of 20 Nov 2026 names one beside it, nor in those of
  15 Nov); see `with_pattern`.
- **`$~document` is every type but the page** (the converter-skips
  audit, part B). Brave refuses it (1 filter of EasyPrivacy, 20 Nov 2026);
  here its types are written out; see `resource_types`.
- **An important block isn't undone by an exception** (the converter-skips
  audit, part B). Brave converts `$important` as if absent, so an exception
  matching the same load undid the block (4 such filters convert, in
  EasyPrivacy of 20 Nov 2026). Here the important blocks come after the
  exceptions; see `convert`.
- **A full regular expression is rewritten into WebKit's subset** (the
  converter-skips audit, part B). Brave refuses every `/.../` filter (30 in
  today's lists, 4 of them for pop-ups). Here it is rewritten, as one or
  more expressions, when it can be: 21 of the 30, to 136 rules; the nine
  with `.{100,}` (100 `.` in a row once written out) are refused, as
  WebKit takes over a minute to compile each. See "Full regular
  expressions".
- **Types Brave writes no name for** (the converter-skips audit, part B).
  Brave's converter drops `$ping` (`$beacon`), `$other` and `$websocket`
  beside other types, and refuses a filter with only those (of 20 Nov
  2026, EasyList has one with only `$ping` and one with only `$websocket`,
  EasyPrivacy 56 and 4, and `$other` is beside other types in 2 and 3);
  WebKit names them `other`, `other` and `websocket`; see `CbResourceType`
  and `resource_types`.
- **A filter's sites are the top page's host** (Q46). Brave writes a
  filter's sites (`$domain=`, `site##`) as `if-domain` and
  `unless-domain`, which WebKit matches against a `scheme://name` written
  anywhere in the top page's address, its query and fragment included, so
  a page could claim another site's exceptions, and escape its `~`
  blocks, by naming it in its own address. Here they are conditions on
  the top page's host (`if-top-url`, `unless-top-url`), as Q6 first wrote
  them for pop-ups; a hiding filter's site includes its subdomains, as the
  list means it (Brave wrote the exact host). An entity (`google.*`), which
  Brave drops or refuses in a hiding filter and writes as a name WebKit
  matches nothing for in a network filter, is written as its name
  followed by at least one more label, among either kind of name.
  A name that can't be a host (the empty name, or one with a `*` that isn't
  an entity's) is dropped from the names as written, and refuses a filter
  left with none; among the exceptions the empty name is dropped and one
  with such a `*` refuses the filter; see `top_sites`.
- **An empty expression means any address** (D125). Some patterns of
  wildcards and separators come out as an empty `url-filter` once the
  parser drops a leading and a trailing `*` and the conversion a trailing
  `^` (`^$image`, `*^`, `^*`). Brave writes that empty expression, which
  WebKit refuses, and with it the whole set. Here, when the expression
  comes out empty, it is written as "any address" for the filter's schemes
  (`^https?://` for HTTP and HTTPS), as a filter with no pattern already
  is; see `url_filter`. Patterns that leave anything behind keep Brave's
  expression (`|^` gives `^`, `^|` and `*^|` give `$`, `**^` gives `.*`).
- **A separator in the middle is a separator** (D146). In a pattern, `^`
  means any character but a letter, a digit or `_ - . %`. Brave drops a
  trailing `^`, as here, but writes one in the middle as a literal caret,
  `\^`, which no address has, so those filters never match (73 of
  EasyList's rules and 306 of EasyPrivacy's today). Here it is the
  character class `[^a-zA-Z0-9_.%-]`; see `url_filter_part`.
- **A filter with a NUL is skipped** (D129). WebKit cuts a pattern off at
  a NUL (U+0000) and refuses the whole rule set; Brave writes the NUL into
  the rule. Here a line with a NUL anywhere is skipped; see `parse_filter`.
- **A page's generic hiding can be switched off** (the converter-skips
  audit, part B; T21 part C). Brave refuses `@@||site^$generichide` (and
  `$ghide`), 167 filters of EasyList on 20 Nov 2026. Here it is an
  exception in the hiding list for every load whose top page is on the
  site, after the generic hiding and before the site's own; see
  `convert`, `network_rules` and `on_its_pages`.
- **A page exception means every load of its page** (T21 part C). In the
  list's syntax `@@||site^$document` turns off every filter on that
  site's pages. Written for documents only, as Brave writes it, it undid
  the rules on its page's own load and nothing after: WebKit adds a
  list's hiding again with each load the page makes, and the page's own
  requests were still blocked. Here each exception that names documents
  also has a rule for every load whose top page it names, in both lists
  (`on_its_pages`). What is left, stated:
  - in the blocking list that rule comes before the blocks marked
    `$important` (no exception undoes them, as the audit's part B
    ruled), and before the page blocks, so a frame on the excepted page
    from a site with a page block (`$document`) is still blocked; its rule
    for the page's own load still undoes the page block of the page
    itself;
  - its pages are top pages: a frame the exception names on another site's
    page is excepted on the frame's own load only, as before (WebKit's
    `if-frame-url` isn't on macOS 13);
  - an exception whose pattern and sites can't be one condition on the top
    page (a pattern with `$domain=`, `$to=` or `$match-case`), or whose
    rule for every load can't be written (`@@||^$document`), keeps its
    rule for the page's own load only, with this limit (`OwnLoad`); none
    in today's lists, which `tests/blocklists.sh` counts.
- **A redirect filter is its plain block** (T21 part C, option C, the
  Human, 2026-11-20). `$redirect=name` blocks a request and serves a
  stand-in resource in its place; WebKitGTK can't serve one (see
  `NeverConverted`), and Brave refuses the filter. Here a block with it is
  converted as the plain block, with its other options: what it blocks is
  blocked, with no stand-in (23 such filters in EasyPrivacy of 20 Nov
  2026). One marked `$important` is still refused (6 today): it overrides
  an exception the list made because blocking broke the site, and the
  stand-in is what keeps the site working, so without it blocking would
  break the site again. An exception with it is refused too: it turns off
  only the stand-in, and as a plain exception it would undo the block.
  `$redirect-rule=` stays refused: it redirects only what another filter
  blocks, and blocks nothing itself, so it adds nothing here (none
  today). See `parse_filter_options` and `with_pattern`.
- **Our layout:** the code is in literate blocks, and Brave's doc comments,
  which the tangler refuses, are prose or plain comments.

The rules are compared with Brave's in `blocklist.tests.md`: filters of each
kind, and the whole of today's lists (`tests/blocklists.sh`).

This file stays under the MPL, and so does `tangled/blocklist.rs`, its
tangled form: the MPL applies file by file, so the rest of the browser keeps
its own licence. That is why the converter is a module of its own.

## The code

The notice the MPL asks for is in the code too, so that the tangled file
carries it. Serde writes the JSON; the rest is the standard library and
IDNA.

```rust
// This Source Code Form is subject to the terms of the Mozilla Public
// License, v. 2.0. If a copy of the MPL was not distributed with this
// file, You can obtain one at https://mozilla.org/MPL/2.0/.
//
// Taken from Brave's adblock-rust 0.13.5
// (https://github.com/brave/adblock-rust, commit f3f72f8), and changed:
// src/blocklist.md, "Where this comes from", says what and why.
use serde::Serialize;
use std::borrow::Cow;
use std::collections::{BTreeSet, HashMap, HashSet};
use std::ops::{BitAnd, BitAndAssign, BitOr, BitOrAssign, Not};
```

## Converting lists

`convert` parses every line of every list, in order, and converts each
filter it can into one or more of WebKit's rules. A line that isn't a
filter, or a filter WebKit's rules can't express, is skipped (Brave's
`FilterSet::into_content_blocking`).

A `$badfilter` filter cancels every filter that is the same apart from the
`$badfilter`, and is never converted itself. A hiding exception (`#@#`) is
never converted itself either: it takes its sites out of the hiding
filters of its selector, in every list (`hiding_exceptions`,
`cosmetic_rule`).

The rules go in two lists (`RuleLists`), which the browser compiles and
applies apart (T21 part C): `blocking`, the network rules, and `hiding`,
element hiding and the exceptions that undo it. WebKit applies the rules
of a list in order, and an `ignore-previous-rules` rule (an exception,
`@@`) undoes only the rules before it in its own list. So each exception
goes after what it undoes, in the list of what it undoes, and an exception
for hiding can match every load of a page without undoing the page's
blocks. The rules come in this order, each group in list order.

The blocking list:

1. the blocking network rules;
2. the exceptions, among them each page exception's rule for every load
   of its pages (`on_its_pages`), then the blocks marked `$important`,
   which the exceptions then can't undo (the converter-skips audit, part
   B: WebKit's rules have no priority, only order; probed with WebKitGTK
   2.52.6, the audit's L1, a block, then an exception, then the same
   block, blocked); Brave converts them as if the option were absent;
3. the first-party document exception, when any network filter but a
   `$generichide` one converts (`ignore_previous_fp_documents`): by
   default a list's filters don't block the page the user goes to, only
   what it loads, and WebKit's rules have no other way to say that;
4. the page blocks: a filter for the page itself (`$document`,
   `for_page`) is the one kind that does block the page the user goes to
   (D156), EasyList's scam and pop-under sites, `||host^$document`, so it
   comes after the exception above, which would otherwise undo it;
   `$document,popup` is one of them (Q6);
5. the exceptions that name documents (`@@...$document`,
   `@@...$document,subdocument`, `@@...$all`: `undoes_pages`), their rule
   for the page's own load, after the page blocks they undo (Q5, ruled
   2026-11-19), and the pop-up exceptions (`@@...$popup`, any exception
   rule for pop-ups), after every pop-up block, the page blocks' among
   them (Q5: an exception goes after what it undoes). A pop-up block that
   isn't a page block (`$popup`) is among the blocking rules of 1: the
   first-party document exception is for documents, so it can't undo it.
   A page or pop-up block marked `$important` comes last, after the
   exceptions of 5 (none in today's lists).
   A pop-up exception after a `$document,popup` block undoes only its
   pop-up half: the window opens, and its page is still blocked by the
   document half, as the list says (the exception names pop-ups, not the
   page).

The hiding list, written only when some hiding filter converts (a list of
nothing but exceptions would do nothing):

1. the generic hiding (no names as written);
2. the `$generichide` exceptions, each for every load whose top page is on
   its site (`network_rules`), which undo the generic hiding there; WebKit
   then leaves out the list's sheet of generic hiding too
   (`ContentExtensionsBackend.cpp` adds it only if no
   `ignore-previous-rules` rule of that list matched);
3. the hiding for named sites, which those exceptions leave (the
   converter-skips audit, part B);
4. the exceptions that name documents, each its rule for its page's own
   load, for documents only (`document_only`: as in the blocking list but
   for its other types, so that a frame they name is excepted on its load,
   and an exception that names scripts too, `@@||b.example^$document,script`,
   doesn't undo the hiding of every page that loads a script from
   b.example), and its rule for every load of its pages, which undo all the
   hiding there.

Hiding is in no list with the first-party document exception, which would
undo it on the page the user goes to: on a load an `ignore-previous-rules`
rule matches, WebKit drops every earlier action of its list, hiding among
them. Brave puts hiding before the exceptions, in one list, so a page hid
nothing on its own load, only once it loaded something else (M5, probed
below). Nor is a network exception that matches the page's own load
(`@@||site^$subdocument`) in the hiding list: in the list's syntax only a
page exception undoes hiding.

Probed with WebKitGTK 2.52.6 (M5), with a page that loads nothing, and
again after it loads an image, all in one list as it then was: hiding
before the first-party document exception hid nothing on the page until
the image loaded (each load a page makes adds the hiding its rules give);
after it, a generic hide and a
site's hid at once, on the page and in a frame from another site, and a
page exception after them still undid them on its page's load. Probed with
WebKitGTK 2.52.6 (M5's T2): a block for
documents placed after the exception failed the page's load ("The URL was
blocked by a content blocker") and sent no request; placed before it, it
blocked nothing. D156 names only the blocks; the exceptions' place is this
file's reading of the rule above, which Q5 rules. `for_popups` says whether
a rule is for pop-ups. Q6's probe (WebKitGTK 2.52) showed a `["popup"]`
block stopping a `window.open` pop-up to its address and leaving a direct
visit alone. Where a pop-up exception goes was probed in Q6's reviews
(below: after the page blocks, it opens the window, and a `$document`
half still blocks its page).

```rust
fn for_popups(rule: &CbRule) -> bool {
    rule.trigger.resource_type.as_ref().is_some_and(|types| types.contains(&CbResourceType::Popup))
}
```

The two rule lists, each compiled by WebKit as a list of its own:
`blocking`, the network rules, and `hiding`, element hiding and the
exceptions that undo it. Either can be empty: a list of filters of one
kind gives rules of that kind only.

```rust
pub struct RuleLists {
    pub blocking: Vec<CbRule>,
    pub hiding: Vec<CbRule>,
}
```

```rust
pub fn convert(lists: &[&str]) -> RuleLists {
    let mut network_filters = vec![];
    let mut cosmetic_filters = vec![];
    for list in lists {
        for line in list.lines() {
            match parse_filter(line) {
                Some(ParsedLine::Network(f)) => network_filters.push(f),
                Some(ParsedLine::Cosmetic(f)) => cosmetic_filters.push(f),
                None => (),
            }
        }
    }

    let bad_filter_ids: HashSet<FilterId> =
        network_filters.iter().filter(|f| f.badfilter).map(NetworkFilter::get_id).collect();

    let mut ignore_previous_rules = vec![];
    let mut other_rules = vec![];
    let mut page_blocks = vec![];
    let mut page_exceptions = vec![];
    let mut generic_hide_exceptions = vec![];
    let mut hiding_page_exceptions = vec![];
    let mut important_blocks = vec![];
    let mut important_page_blocks = vec![];
    let mut any_network_used = false;

    for filter in &network_filters {
        if bad_filter_ids.contains(&filter.get_id()) {
            continue;
        }
        if let Ok(rules) = network_rules(filter) {
            if filter.mask.contains(NetworkFilterMask::GENERIC_HIDE) {
                generic_hide_exceptions.extend(rules);
                continue;
            }
            any_network_used = true;
            if undoes_pages(filter) {
                hiding_page_exceptions.extend(rules.iter().filter_map(document_only));
                match on_its_pages(filter) {
                    Ok(rule) => {
                        ignore_previous_rules.push(rule.clone());
                        hiding_page_exceptions.push(rule);
                    }
                    // Its pages can't be one condition on the top page: the
                    // exception keeps its rules for its page's own load, as
                    // before the split (blocklist.md's limits; none today).
                    Err(OwnLoad::ToOrCase | OwnLoad::SitesAndPattern) => (),
                    // Its own load's rules converted and its pages' rule
                    // can't be written (`||^`: no site): kept as above rather
                    // than refused, since refused it would undo nothing at
                    // all. tests/blocklists.sh counts them against the list's
                    // text (none today).
                    Err(OwnLoad::Unwritable(_)) => (),
                }
            }
            for cb_rule in rules {
                let exception = cb_rule.action.typ == CbType::IgnorePreviousRules;
                if !exception && filter.mask.contains(NetworkFilterMask::IS_IMPORTANT) {
                    if for_page(filter) || for_popups(&cb_rule) {
                        important_page_blocks.push(cb_rule);
                    } else {
                        important_blocks.push(cb_rule);
                    }
                    continue;
                }
                match (exception, for_page(filter) || (exception && (undoes_pages(filter) || for_popups(&cb_rule)))) {
                    (true, false) => ignore_previous_rules.push(cb_rule),
                    (false, false) => other_rules.push(cb_rule),
                    (false, true) => page_blocks.push(cb_rule),
                    (true, true) => page_exceptions.push(cb_rule),
                }
            }
        }
    }

    let mut blocking = other_rules;
    blocking.extend(ignore_previous_rules);
    blocking.extend(important_blocks);
    if any_network_used {
        blocking.push(ignore_previous_fp_documents());
    }
    blocking.extend(page_blocks);
    blocking.extend(page_exceptions);
    blocking.extend(important_page_blocks);

    let excepted = hiding_exceptions(&cosmetic_filters);
    let mut hiding = vec![];
    let mut site_hiding = vec![];
    for filter in cosmetic_filters.iter().filter(|f| !f.unhide) {
        let names = excepted.get(filter.selector).map_or(&[][..], Vec::as_slice);
        if let Ok(cb_rule) = cosmetic_rule(filter, names) {
            if cb_rule.trigger.if_top_url.is_some() {
                site_hiding.push(cb_rule);
            } else {
                hiding.push(cb_rule);
            }
        }
    }
    if !hiding.is_empty() || !site_hiding.is_empty() {
        hiding.extend(generic_hide_exceptions);
        hiding.extend(site_hiding);
        hiding.extend(hiding_page_exceptions);
    }
    RuleLists { blocking, hiding }
}
```

## Reading a line

A line is trimmed, and an empty one skipped. Then it is a network filter
(which requests to block), a cosmetic one (which page elements to hide), or
neither (Brave's `parse_filter`). A filter that doesn't parse is skipped.
So is a line with a NUL (U+0000) anywhere (D129): WebKit cuts a pattern off
at a NUL and refuses the whole rule set, so wherever it would end up, in an
expression, a site name or a selector, the filter can't be a rule.

```rust
enum ParsedLine<'a> {
    Network(NetworkFilter<'a>),
    Cosmetic(CosmeticFilter<'a>),
}

fn parse_filter(line: &str) -> Option<ParsedLine<'_>> {
    let filter = line.trim();

    if filter.is_empty() || filter.contains('\0') {
        return None;
    }

    match detect_filter_type(filter) {
        FilterType::Network => NetworkFilter::parse(filter).ok().map(ParsedLine::Network),
        FilterType::Cosmetic => CosmeticFilter::parse(filter).ok().map(ParsedLine::Cosmetic),
        FilterType::NotSupported => None,
    }
}
```

Which kind a line is, is judged before it is parsed (Brave's
`detect_filter_type`). Comments (`!`, a `#` and a space), a list's header
(`[Adblock ...]`) and one-character lines are none. A line starting with
`|` or `@@|` is a network filter. A line with a second `#` within four bytes
after its first is cosmetic. AdGuard's `$$` filters are none. Anything else
is a network filter.

```rust
#[derive(Debug, PartialEq)]
enum FilterType {
    Network,
    Cosmetic,
    NotSupported,
}

fn detect_filter_type(filter: &str) -> FilterType {
    if filter.len() == 1
        || filter.starts_with('!')
        || (filter.starts_with('#') && filter[1..].starts_with(char::is_whitespace))
        || filter.starts_with("[Adblock")
    {
        return FilterType::NotSupported;
    }

    if filter.starts_with('|') || filter.starts_with("@@|") {
        return FilterType::Network;
    }

    if let Some(sharp_index) = filter.find('#') {
        let after_sharp_index = sharp_index + 1;
        if filter.as_bytes()[after_sharp_index..(after_sharp_index + 4).min(filter.len())].contains(&b'#') {
            return FilterType::Cosmetic;
        }
    }

    if filter.contains("$$") {
        return FilterType::NotSupported;
    }

    FilterType::Network
}
```

## Network filters

A network filter is a pattern for request URLs, with options after a `$`:
the kinds of request, first or third party, the pages it applies on, and
so on.

### The masks

Brave keeps a filter's meaning as bits in two masks, with `bitflags`. Here
there is one mask, a plain `u32` with the few operations the parser uses,
which mean what they mean in `bitflags` (below). Brave's second mask, of
features, held `$badfilter` and the options the parser here refuses; what
is left of it is one `bool`.

The mask holds the kinds of request a filter applies to (`FROM_*` types),
its schemes, its party, its HTTP methods, and the kind of pattern it is.
`FROM_NETWORK_TYPES` is every type a filter that names none is for;
`FROM_ALL_TYPES`
adds the top-level document and the pop-up (`FROM_POPUP`, ours: Brave has
no such bit), which only an explicit option, or a plain `||host^` filter,
blocks. `GENERIC_HIDE` (ours) marks a `$generichide` exception, so that a
`$badfilter` of one cancels only it, and `MATCH_CASE` (Brave's) a
filter matched with its case. Brave's `IS_COMPLETE_REGEX` is left out: a
full regular expression is kept as its rewritten expressions.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
struct NetworkFilterMask(u32);

impl NetworkFilterMask {
    const FROM_IMAGE: Self = Self(1);
    const FROM_MEDIA: Self = Self(1 << 1);
    const FROM_OBJECT: Self = Self(1 << 2);
    const FROM_OTHER: Self = Self(1 << 3);
    const FROM_PING: Self = Self(1 << 4);
    const FROM_SCRIPT: Self = Self(1 << 5);
    const FROM_STYLESHEET: Self = Self(1 << 6);
    const FROM_SUBDOCUMENT: Self = Self(1 << 7);
    const FROM_WEBSOCKET: Self = Self(1 << 8);
    const FROM_XMLHTTPREQUEST: Self = Self(1 << 9);
    const FROM_FONT: Self = Self(1 << 10);
    const FROM_POPUP: Self = Self(1 << 14);
    const GENERIC_HIDE: Self = Self(1 << 15);
    const MATCH_CASE: Self = Self(1 << 23);
    const FROM_HTTP: Self = Self(1 << 11);
    const FROM_HTTPS: Self = Self(1 << 12);
    const IS_IMPORTANT: Self = Self(1 << 13);
    const THIRD_PARTY: Self = Self(1 << 16);
    const FIRST_PARTY: Self = Self(1 << 17);
    const FROM_DOCUMENT: Self = Self(1 << 29);

    const IS_REGEX: Self = Self(1 << 18);
    const IS_LEFT_ANCHOR: Self = Self(1 << 19);
    const IS_RIGHT_ANCHOR: Self = Self(1 << 20);
    const IS_HOSTNAME_ANCHOR: Self = Self(1 << 21);
    const IS_EXCEPTION: Self = Self(1 << 22);
    const IS_HOSTNAME_REGEX: Self = Self(1 << 28);

    const FROM_GET: Self = Self(1 << 26);
    const FROM_HEAD: Self = Self(1 << 27);
    const FROM_POST: Self = Self(1 << 30);

    const FROM_ANY_METHODS: Self = Self(Self::FROM_GET.0 | Self::FROM_HEAD.0 | Self::FROM_POST.0);

    const FROM_NETWORK_TYPES: Self = Self(
        Self::FROM_FONT.0
            | Self::FROM_IMAGE.0
            | Self::FROM_MEDIA.0
            | Self::FROM_OBJECT.0
            | Self::FROM_OTHER.0
            | Self::FROM_PING.0
            | Self::FROM_SCRIPT.0
            | Self::FROM_STYLESHEET.0
            | Self::FROM_SUBDOCUMENT.0
            | Self::FROM_WEBSOCKET.0
            | Self::FROM_XMLHTTPREQUEST.0,
    );

    const FROM_ALL_TYPES: Self = Self(Self::FROM_NETWORK_TYPES.0 | Self::FROM_DOCUMENT.0 | Self::FROM_POPUP.0);

    const NONE: Self = Self(0);
}

```

The operations the parser uses, as in `bitflags`: whether the mask has
all of another's bits (`contains`), any of them (`intersects`) or none at
all (`is_empty`), and setting or clearing some (`set`).

```rust
impl NetworkFilterMask {
    fn contains(self, other: Self) -> bool {
        self.0 & other.0 == other.0
    }

    fn intersects(self, other: Self) -> bool {
        self.0 & other.0 != 0
    }

    fn is_empty(self) -> bool {
        self.0 == 0
    }

    fn set(&mut self, other: Self, on: bool) {
        if on {
            self.0 |= other.0;
        } else {
            self.0 &= !other.0;
        }
    }
}
```

And `|`, `&` and `!` on whole masks. (`!` also sets the bits no flag uses;
every `!` here is `&`-ed with a mask that has none of them, so the result
is the same.)

```rust
impl BitOr for NetworkFilterMask {
    type Output = Self;
    fn bitor(self, other: Self) -> Self {
        Self(self.0 | other.0)
    }
}
```

```rust
impl BitOrAssign for NetworkFilterMask {
    fn bitor_assign(&mut self, other: Self) {
        self.0 |= other.0;
    }
}
```

```rust
impl BitAnd for NetworkFilterMask {
    type Output = Self;
    fn bitand(self, other: Self) -> Self {
        Self(self.0 & other.0)
    }
}
```

```rust
impl BitAndAssign for NetworkFilterMask {
    fn bitand_assign(&mut self, other: Self) {
        self.0 &= other.0;
    }
}
```

```rust
impl Not for NetworkFilterMask {
    type Output = Self;
    fn not(self) -> Self {
        Self(!self.0)
    }
}
```

### Why a network filter doesn't parse

Each reason a network filter is refused while parsing (Brave's
`NetworkFilterError`, less the reasons that came from the parts left out,
plus `NeverConverted`, an option Brave parsed only for its conversion to
refuse). They're only told apart for whoever reads the code: any of them
skips the filter.

```rust
#[derive(Debug, PartialEq)]
enum NetworkFilterError {
    NegatedBadFilter,
    NegatedImportant,
    NegatedOptionMatchCase,
    NegatedTag,
    NegatedPopup,
    NegatedAll,
    // `$rewrite`, `$redirect-rule`, `$csp`, `$removeparam`, and
    // `$redirect` negated, on an exception or with `$important` (a
    // `$redirect` block is its plain block, `with_pattern`): WebKit's
    // `redirect` and `modify-headers` actions parse, but run only for a
    // rule list granted active actions
    // (`activeContentRuleListActionPatterns`, which only Safari's
    // web-extension SPI sets; WebKitGTK has no API for it: probed, a
    // redirect and a response CSP had no effect). And a negated
    // `$generichide`, which means nothing.
    NeverConverted,
    // `$generichide` (`$ghide`) that isn't an exception, or names a type:
    // it means nothing.
    GenericHideMisused,
    UnrecognisedOption,
    FullRegexUnsupported,
    PunycodeError,
    NoSupportedDomains,
}
```

### The written form

First the line is split into its parts as written (Brave's
`AbstractNetworkFilter`): whether it is an exception (`@@`), its pattern
with any anchors (`||` for a domain, `|` for the start or end of the URL),
and its options, after the last `$`.

```rust
#[derive(Clone, Copy)]
enum NetworkFilterLeftAnchor {
    // `||`: the start of a domain or subdomain.
    DoublePipe,
    // `|`: the exact start of the URL.
    SinglePipe,
}

#[derive(Clone, Copy)]
enum NetworkFilterRightAnchor {
    // `|`: the exact end of the URL.
    SinglePipe,
}

struct NetworkFilterPattern {
    left_anchor: Option<NetworkFilterLeftAnchor>,
    start: usize,
    end: usize,
    right_anchor: Option<NetworkFilterRightAnchor>,
}

struct AbstractNetworkFilter<'a> {
    exception: bool,
    pattern: NetworkFilterPattern,
    options: Option<Vec<NetworkFilterOption<'a>>>,
}
```

The split, as Brave does it. Every index it slices at is just after an
ASCII character it found, so every slice is on a character boundary.

```rust
impl AbstractNetworkFilter<'_> {
    fn parse(line: &str) -> Result<AbstractNetworkFilter<'_>, NetworkFilterError> {
        let mut filter_index_start: usize = 0;
        let mut filter_index_end: usize = line.len();

        let mut exception = false;
        if line.starts_with("@@") {
            filter_index_start += 2;
            exception = true;
        }

        let mut options = None;
        if let Some(options_index) = line.rfind('$') {
            filter_index_end = options_index;
            let raw_options = &line[filter_index_end + 1..];
            options = Some(parse_filter_options(raw_options)?);
        }

        let left_anchor = if line[filter_index_start..].starts_with("||") {
            filter_index_start += 2;
            Some(NetworkFilterLeftAnchor::DoublePipe)
        } else if line[filter_index_start..].starts_with('|') {
            filter_index_start += 1;
            Some(NetworkFilterLeftAnchor::SinglePipe)
        } else {
            None
        };

        let right_anchor = if filter_index_end > filter_index_start && line[..filter_index_end].ends_with('|')
        {
            filter_index_end -= 1;
            Some(NetworkFilterRightAnchor::SinglePipe)
        } else {
            None
        };

        Ok(AbstractNetworkFilter {
            exception,
            pattern: NetworkFilterPattern { left_anchor, start: filter_index_start, end: filter_index_end, right_anchor },
            options,
        })
    }
}
```

### The options

Each option a network filter may have (Brave's `NetworkFilterOption`). A
`bool` is `true` for the option as written and `false` for it negated with
`~`. A `$tag` is kept only as present: its value matters to nothing here.

```rust
#[derive(Clone, Copy)]
enum HttpMethod {
    Get,
    Head,
    Post,
}

enum NetworkFilterOption<'a> {
    Domain(Vec<(bool, &'a str)>),
    To(Vec<(bool, &'a str)>),
    Badfilter,
    Important,
    MatchCase,
    ThirdParty(bool),
    FirstParty(bool),
    Tag,
    GenericHide,
    Redirect,
    Document,
    NotDocument,
    Popup,
    Image(bool),
    Media(bool),
    Object(bool),
    Other(bool),
    Ping(bool),
    Script(bool),
    Stylesheet(bool),
    Subdocument(bool),
    XmlHttpRequest(bool),
    Websocket(bool),
    Font(bool),
    All,
    Method(Vec<(bool, HttpMethod)>),
}
```

The values of `$domain=` and `$to=` are domains separated by `|`, each
possibly negated with `~`. Regular expressions (`/.../`) among them are
dropped, and none left refuses the filter (Brave's
`parse_pipe_delimited_domains`). The domains aren't checked here; this is
what Brave's conversion wrongly assumed (see `from_options`).

```rust
fn parse_pipe_delimited_domains(value: &str) -> Result<Vec<(bool, &str)>, NetworkFilterError> {
    let domains: Vec<(bool, &str)> = value
        .split('|')
        .map(|domain| match domain.strip_prefix('~') {
            Some(negated_domain) => (false, negated_domain),
            None => (true, domain),
        })
        .filter(|(_, d)| !(d.starts_with('/') && d.ends_with('/')))
        .collect();
    if domains.is_empty() {
        return Err(NetworkFilterError::NoSupportedDomains);
    }
    Ok(domains)
}
```

The options are separated by commas, each `name` or `name=value`, possibly
negated with `~` (Brave's `parse_filter_options`). Several names are
aliases, as in uBlock Origin. An option that is unknown, or negated where
negation means nothing, refuses the whole filter. So does an option that
changes a response rather than blocks it (`$rewrite`, `$redirect-rule`,
`$csp`, `$removeparam`): WebKitGTK can't apply them
(see `NeverConverted`: the actions parse and match, and WebKit declines to
run them for a list the embedder hasn't granted active actions, which
WebKitGTK can't grant; the converter-skips audit's L1 and C1 probes), and
Brave parsed them only for its conversion to refuse them. Their `$badfilter` forms are refused with
them, which changes nothing: Brave's identity for each carried a bit no
convertible filter has, so it never cancelled one that converts.
`$generichide` (`$ghide`), which Brave refused too, is ours (the
converter-skips audit, part B): see `network_rules`. So is `$redirect=`
(T21 part C): a block with it is the plain block, the stand-in left out;
`with_pattern` refuses it on an exception or with `$important` ("A
redirect filter is its plain block", above), and a negated one, which
means nothing.

```rust
fn parse_filter_options(raw_options: &str) -> Result<Vec<NetworkFilterOption<'_>>, NetworkFilterError> {
    let mut result = vec![];

    for raw_option in raw_options.split(',') {
        let negation = raw_option.starts_with('~');
        let maybe_negated_option = raw_option.trim_start_matches('~');

        let (option, value) = maybe_negated_option.split_once('=').unwrap_or((maybe_negated_option, ""));

        result.push(match (option, negation) {
            ("domain", _) | ("from", _) => NetworkFilterOption::Domain(parse_pipe_delimited_domains(value)?),
            ("to", _) => NetworkFilterOption::To(parse_pipe_delimited_domains(value)?),
            ("badfilter", true) => return Err(NetworkFilterError::NegatedBadFilter),
            ("badfilter", false) => NetworkFilterOption::Badfilter,
            ("important", true) => return Err(NetworkFilterError::NegatedImportant),
            ("important", false) => NetworkFilterOption::Important,
            ("match-case", true) => return Err(NetworkFilterError::NegatedOptionMatchCase),
            ("match-case", false) => NetworkFilterOption::MatchCase,
            ("third-party", negated) | ("3p", negated) => NetworkFilterOption::ThirdParty(!negated),
            ("first-party", negated) | ("1p", negated) => NetworkFilterOption::FirstParty(!negated),
            ("tag", true) => return Err(NetworkFilterError::NegatedTag),
            ("tag", false) => NetworkFilterOption::Tag,
            ("redirect", false) => NetworkFilterOption::Redirect,
            ("redirect" | "rewrite" | "redirect-rule" | "csp" | "removeparam", _)
            | ("generichide" | "ghide", true) => {
                return Err(NetworkFilterError::NeverConverted);
            }
            ("generichide" | "ghide", false) => NetworkFilterOption::GenericHide,
            ("document", true) | ("doc", true) => NetworkFilterOption::NotDocument,
            ("document", false) | ("doc", false) => NetworkFilterOption::Document,
            ("popup", true) => return Err(NetworkFilterError::NegatedPopup),
            ("popup", false) => NetworkFilterOption::Popup,
            ("image", negated) => NetworkFilterOption::Image(!negated),
            ("media", negated) => NetworkFilterOption::Media(!negated),
            ("object", negated) | ("object-subrequest", negated) => NetworkFilterOption::Object(!negated),
            ("other", negated) => NetworkFilterOption::Other(!negated),
            ("ping", negated) | ("beacon", negated) => NetworkFilterOption::Ping(!negated),
            ("script", negated) => NetworkFilterOption::Script(!negated),
            ("stylesheet", negated) | ("css", negated) => NetworkFilterOption::Stylesheet(!negated),
            ("subdocument", negated) | ("frame", negated) => NetworkFilterOption::Subdocument(!negated),
            ("xmlhttprequest", negated) | ("xhr", negated) => NetworkFilterOption::XmlHttpRequest(!negated),
            ("websocket", negated) => NetworkFilterOption::Websocket(!negated),
            ("font", negated) => NetworkFilterOption::Font(!negated),
            ("all", true) => return Err(NetworkFilterError::NegatedAll),
            ("all", false) => NetworkFilterOption::All,
            ("method", true) => return Err(NetworkFilterError::UnrecognisedOption),
            ("method", false) => NetworkFilterOption::Method(parse_methods(value)?),
            (_, _) => return Err(NetworkFilterError::UnrecognisedOption),
        });
    }
    Ok(result)
}
```

`$method=` takes `|`-separated HTTP methods, each possibly negated. Methods
other than GET, HEAD and POST are ignored, and none left refuses the filter.
The method itself isn't written into the rule, so the filter applies to
every method: WebKitGTK 2.52's `request-method` matches the method of the
page's own navigation, not the request's (the audit's L3: `"get"` blocked
a POST `fetch()`), and Safari 16.0 has none. Whether to keep it so, or skip
such a filter, is the Human's to rule (one filter in EasyPrivacy of 20 Nov
2026).

```rust
fn parse_methods(value: &str) -> Result<Vec<(bool, HttpMethod)>, NetworkFilterError> {
    let methods: Vec<(bool, HttpMethod)> = value
        .split('|')
        .filter_map(|method| {
            let (enabled, name) = match method.strip_prefix('~') {
                Some(negated) => (false, negated),
                None => (true, method),
            };
            if name.eq_ignore_ascii_case("get") {
                Some((enabled, HttpMethod::Get))
            } else if name.eq_ignore_ascii_case("head") {
                Some((enabled, HttpMethod::Head))
            } else if name.eq_ignore_ascii_case("post") {
                Some((enabled, HttpMethod::Post))
            } else {
                None
            }
        })
        .collect();
    if methods.is_empty() {
        return Err(NetworkFilterError::UnrecognisedOption);
    }
    Ok(methods)
}
```

### The filter

A parsed network filter: its mask, whether it is a `$badfilter`, the part
of its pattern after any hostname (`filter`), the hostname of a `||`
filter, written as punycode, the pages it applies or doesn't apply on
(`$domain=`), the sites of its `$to=` (the request's host: see
`to_filters`), the line
it was parsed from, which the conversion reads again, whether its
options name documents (`$document`, `$all`; ours, Q5: see
`undoes_pages`), whether they negate documents (`$~document`, ours: for
the filter's identity), whether `$~document` is its only kind of type,
every type but the page (no type named beside it; ours: see
`resource_types`), whether they negate a kind WebKit's `other` type holds
(`$~ping`, `$~other`, ours: see `resource_types`), whether it has
`$redirect=` (ours: for its identity), and, for a full regular expression (`/.../`), the
expressions it is rewritten as (ours: see `regex_expressions`; its
`filter` is then the expression as written, for its identity).

Brave keeps the domains as sorted hashes; here they are the domains
themselves, sorted and without repeats, which compare the same way.

```rust
struct NetworkFilter<'a> {
    mask: NetworkFilterMask,
    badfilter: bool,
    filter: Option<Cow<'a, str>>,
    opt_domains: Option<Vec<&'a str>>,
    opt_not_domains: Option<Vec<&'a str>>,
    opt_to: Option<Vec<(bool, &'a str)>>,
    hostname: Option<Cow<'a, str>>,
    raw_line: &'a str,
    names_documents: bool,
    negates_document: bool,
    every_type_but_page: bool,
    negates_other: bool,
    redirect: bool,
    regex: Option<Vec<String>>,
}
```

What a filter is, apart from whether it is a `$badfilter` (Brave's
`get_id`, which hashes the same parts, and, ours, whether it negates
documents, which Brave's mask doesn't keep, and whether it has
`$redirect=`, which Brave's features mask keeps as a bit, with that mask
less `$badfilter` and `$redirect`, which here is always empty, and the
value of a response option, which here never parses or, for
`$redirect=`, Brave doesn't hash either). So a `$badfilter` of a redirect
filter cancels it and not the plain filter without the option. A `$badfilter` cancels the filters with
its identity, itself among them.

```rust
#[derive(PartialEq, Eq, Hash)]
struct FilterId<'a> {
    mask: NetworkFilterMask,
    negates_document: bool,
    redirect: bool,
    opt_to: Option<Vec<(bool, &'a str)>>,
    opt_domains: Option<Vec<&'a str>>,
    opt_not_domains: Option<Vec<&'a str>>,
    filter: Option<Cow<'a, str>>,
    hostname: Option<Cow<'a, str>>,
}

impl<'a> NetworkFilter<'a> {
    fn get_id(&self) -> FilterId<'a> {
        FilterId {
            mask: self.mask,
            negates_document: self.negates_document,
            redirect: self.redirect,
            opt_to: self.opt_to.clone(),
            opt_domains: self.opt_domains.clone(),
            opt_not_domains: self.opt_not_domains.clone(),
            filter: self.filter.clone(),
            hostname: self.hostname.clone(),
        }
    }
}
```

`$domain=` values go to the domains a filter applies on, or, negated, to
those it doesn't. A later `$domain=` replaces an earlier one's half only
where it has domains of that kind, as Brave does (Brave's
`hash_pipe_delimited_domains`).

```rust
fn sort_pipe_delimited_domains<'a>(
    domains: Vec<(bool, &'a str)>,
    opt_domains: &mut Option<Vec<&'a str>>,
    opt_not_domains: &mut Option<Vec<&'a str>>,
) {
    let mut opt_domains_array = vec![];
    let mut opt_not_domains_array = vec![];

    for (enabled, domain) in domains {
        if !enabled {
            opt_not_domains_array.push(domain);
        } else {
            opt_domains_array.push(domain);
        }
    }

    if !opt_domains_array.is_empty() {
        opt_domains_array.sort_unstable();
        opt_domains_array.dedup();
        *opt_domains = Some(opt_domains_array);
    }
    if !opt_not_domains_array.is_empty() {
        opt_not_domains_array.sort_unstable();
        opt_not_domains_array.dedup();
        *opt_not_domains = Some(opt_not_domains_array);
    }
}
```

A pattern is a "regex" in Brave's sense when it has a wildcard (`*`) or a
separator (`^`). Patterns are lowercased, ASCII only, and the hostname of a
`||` filter is written as punycode.

```rust
fn check_is_regex(filter: &str) -> bool {
    filter.contains('*') || filter.contains('^')
}

fn cow_ascii_lowercase(s: &str) -> Cow<'_, str> {
    if s.bytes().any(|byte| byte.is_ascii_uppercase()) {
        Cow::Owned(s.to_ascii_lowercase())
    } else {
        Cow::Borrowed(s)
    }
}

fn decode_hostname(host: &[u8]) -> Result<Cow<'_, str>, NetworkFilterError> {
    idna::domain_to_ascii_cow(host, idna::AsciiDenyList::EMPTY).map_err(|_| NetworkFilterError::PunycodeError)
}
```

### Parsing a network filter

The options become the masks, the pattern its parts, and the combinations
that make no sense refuse the filter (Brave's `NetworkFilter::parse`, in
three pieces here: the options, the pattern, and the rest).

```rust
impl<'a> NetworkFilter<'a> {
    fn parse(line: &'a str) -> Result<Self, NetworkFilterError> {
        let AbstractNetworkFilter { exception, pattern, options: written } = AbstractNetworkFilter::parse(line)?;
        let mut options = ParsedOptions::default();
        if exception {
            options.mask.set(NetworkFilterMask::IS_EXCEPTION, true);
        }
        if let Some(written) = written {
            for option in written {
                options.apply(option);
            }
        }
        Self::with_pattern(line, &pattern, options)
    }
}
```

What the options say, gathered: the mask so far and whether it is a
`$badfilter`, whether it has `$redirect=`, the content types and methods named positively and
negatively, which are applied once all are read, the domains, the
`$to=` names, and whether `$match-case` was given (the pattern then keeps
its case, below).

```rust
struct ParsedOptions<'a> {
    mask: NetworkFilterMask,
    badfilter: bool,
    cpt_mask_positive: NetworkFilterMask,
    cpt_mask_negative: NetworkFilterMask,
    method_mask_positive: NetworkFilterMask,
    method_mask_negative: NetworkFilterMask,
    opt_domains: Option<Vec<&'a str>>,
    opt_not_domains: Option<Vec<&'a str>>,
    opt_to: Option<Vec<(bool, &'a str)>>,
    match_case: bool,
    redirect: bool,
}
```

Before any option, a filter applies to both parties and both schemes.

```rust
impl Default for ParsedOptions<'_> {
    fn default() -> Self {
        ParsedOptions {
            mask: NetworkFilterMask::THIRD_PARTY
                | NetworkFilterMask::FIRST_PARTY
                | NetworkFilterMask::FROM_HTTPS
                | NetworkFilterMask::FROM_HTTP,
            badfilter: false,
            cpt_mask_positive: NetworkFilterMask::NONE,
            cpt_mask_negative: NetworkFilterMask::NONE,
            method_mask_positive: NetworkFilterMask::NONE,
            method_mask_negative: NetworkFilterMask::NONE,
            opt_domains: None,
            opt_not_domains: None,
            opt_to: None,
            match_case: false,
            redirect: false,
        }
    }
}
```

Each option, applied (the body of Brave's loop over the options).

```rust
impl<'a> ParsedOptions<'a> {
    fn apply(&mut self, option: NetworkFilterOption<'a>) {
        use NetworkFilterMask as M;
        use NetworkFilterOption as O;
        match option {
            O::Domain(domains) => sort_pipe_delimited_domains(domains, &mut self.opt_domains, &mut self.opt_not_domains),
            O::To(mut names) => {
                names.sort_unstable();
                names.dedup();
                self.opt_to = Some(names);
            }
            O::Badfilter => self.badfilter = true,
            O::Important => self.mask.set(M::IS_IMPORTANT, true),
            O::MatchCase => self.match_case = true,
            O::ThirdParty(false) | O::FirstParty(true) => self.mask.set(M::THIRD_PARTY, false),
            O::ThirdParty(true) | O::FirstParty(false) => self.mask.set(M::FIRST_PARTY, false),
            O::Tag => (),
            O::GenericHide => self.mask.set(M::GENERIC_HIDE, true),
            O::Redirect => self.redirect = true,
            O::Document => self.cpt_mask_positive.set(M::FROM_DOCUMENT, true),
            O::NotDocument => self.cpt_mask_negative.set(M::FROM_DOCUMENT, true),
            O::Popup => self.cpt_mask_positive.set(M::FROM_POPUP, true),
            O::Image(enabled) => self.content_type(M::FROM_IMAGE, enabled),
            O::Media(enabled) => self.content_type(M::FROM_MEDIA, enabled),
            O::Object(enabled) => self.content_type(M::FROM_OBJECT, enabled),
            O::Other(enabled) => self.content_type(M::FROM_OTHER, enabled),
            O::Ping(enabled) => self.content_type(M::FROM_PING, enabled),
            O::Script(enabled) => self.content_type(M::FROM_SCRIPT, enabled),
            O::Stylesheet(enabled) => self.content_type(M::FROM_STYLESHEET, enabled),
            O::Subdocument(enabled) => self.content_type(M::FROM_SUBDOCUMENT, enabled),
            O::XmlHttpRequest(enabled) => self.content_type(M::FROM_XMLHTTPREQUEST, enabled),
            O::Websocket(enabled) => self.content_type(M::FROM_WEBSOCKET, enabled),
            O::Font(enabled) => self.content_type(M::FROM_FONT, enabled),
            O::All => self.content_type(M::FROM_ALL_TYPES, true),
            O::Method(methods) => {
                for (enabled, method) in methods {
                    let bit = match method {
                        HttpMethod::Get => M::FROM_GET,
                        HttpMethod::Head => M::FROM_HEAD,
                        HttpMethod::Post => M::FROM_POST,
                    };
                    if enabled {
                        self.method_mask_positive.set(bit, true);
                    } else {
                        self.method_mask_negative.set(bit, true);
                    }
                }
            }
        }
    }

    fn content_type(&mut self, bit: NetworkFilterMask, enabled: bool) {
        if enabled {
            self.cpt_mask_positive.set(bit, true);
        } else {
            self.cpt_mask_negative.set(bit, true);
        }
    }
}
```

The pattern and the rest, once the options are read. First the content
types: with a type named, the filter is for the types named less those
negated (`$image,~script` is images); with none, for every type a request
can have but the top-level document, less those negated (`$~script`). That
is how Adblock Plus and uBlock Origin, which the lists are written for,
read them; Brave's parser instead widens any filter with a negated type to
every type (`$image,~script` is all but scripts; ours).

Then the pattern. A `||` filter's hostname runs up to its first `/`, `*` or
`^` (a `*` there makes the hostname itself a pattern); a lone `^` after it
is the end of the hostname. Leading and trailing wildcards are dropped, and
a pattern that is only a scheme becomes the scheme's bits. A full regular
expression is rewritten into WebKit's subset (`regex_expressions`), or
refused if it can't be; Brave without its full-regex feature refuses them
all. `$match-case` keeps the pattern's case (a hostname is still
lowercased) and marks the filter `MATCH_CASE`, for a full regular
expression too.

```rust
impl<'a> NetworkFilter<'a> {
    fn with_pattern(
        line: &'a str,
        written: &NetworkFilterPattern,
        options: ParsedOptions<'a>,
    ) -> Result<Self, NetworkFilterError> {
        use NetworkFilterMask as M;
        let ParsedOptions {
            mut mask,
            badfilter,
            cpt_mask_positive,
            cpt_mask_negative,
            method_mask_positive,
            method_mask_negative,
            opt_domains,
            opt_not_domains,
            opt_to,
            match_case,
            redirect,
        } = options;

        mask |= cpt_mask_positive;

        if (cpt_mask_positive & M::FROM_ALL_TYPES).is_empty() {
            mask |= M::FROM_NETWORK_TYPES;
        }

        match written.left_anchor {
            Some(NetworkFilterLeftAnchor::DoublePipe) => mask.set(M::IS_HOSTNAME_ANCHOR, true),
            Some(NetworkFilterLeftAnchor::SinglePipe) => mask.set(M::IS_LEFT_ANCHOR, true),
            None => (),
        }

        let mut end_url_anchor = false;
        if let Some(NetworkFilterRightAnchor::SinglePipe) = written.right_anchor {
            mask.set(M::IS_RIGHT_ANCHOR, true);
            end_url_anchor = true;
        }

        let pattern = &line[written.start..written.end];

        let is_regex = check_is_regex(pattern);
        mask.set(M::IS_REGEX, is_regex);

        if mask.contains(M::GENERIC_HIDE)
            && (!mask.contains(M::IS_EXCEPTION) || !cpt_mask_positive.is_empty() || !cpt_mask_negative.is_empty())
        {
            return Err(NetworkFilterError::GenericHideMisused);
        }

        if redirect && mask.intersects(M::IS_IMPORTANT | M::IS_EXCEPTION) {
            return Err(NetworkFilterError::NeverConverted);
        }

        let regex = if pattern.starts_with('/') && pattern.ends_with('/') && pattern.len() > 1 {
            Some(regex_expressions(&pattern[1..pattern.len() - 1]).ok_or(NetworkFilterError::FullRegexUnsupported)?)
        } else {
            None
        };
        if match_case {
            mask.set(M::MATCH_CASE, true);
        }

        let (mut filter_index_start, mut filter_index_end) = (0, pattern.len());
        let mut hostname: Option<&'a str> = None;

        if let Some(NetworkFilterLeftAnchor::DoublePipe) = written.left_anchor {
            if is_regex {
                if let Some(first_separator_start) = pattern.find(['/', '^', '*']) {
                    if pattern[first_separator_start..].starts_with('*') {
                        mask.set(M::IS_HOSTNAME_REGEX, true);
                    }

                    hostname = Some(&pattern[..first_separator_start]);
                    filter_index_start = first_separator_start;

                    if filter_index_end - filter_index_start == 1 && pattern[filter_index_start..].starts_with('^') {
                        mask.set(M::IS_REGEX, false);
                        filter_index_start = filter_index_end;
                        mask.set(M::IS_RIGHT_ANCHOR, true);
                    } else {
                        mask.set(M::IS_LEFT_ANCHOR, true);
                        mask.set(M::IS_REGEX, check_is_regex(&pattern[filter_index_start..filter_index_end]));
                    }
                }
            } else if let Some(slash_index) = pattern.find('/') {
                hostname = Some(&pattern[..slash_index]);
                filter_index_start += slash_index;
                mask.set(M::IS_LEFT_ANCHOR, true);
            } else {
                hostname = Some(pattern);
                filter_index_start = filter_index_end;
            }
        }

        if filter_index_end > filter_index_start && pattern.ends_with('*') {
            filter_index_end -= 1;
        }

        if filter_index_end > filter_index_start && pattern[filter_index_start..].starts_with('*') {
            mask.set(M::IS_LEFT_ANCHOR, false);
            filter_index_start += 1;
        }

        if mask.contains(M::IS_LEFT_ANCHOR) {
            let rest = &pattern[filter_index_start..];
            let length = filter_index_end - filter_index_start;
            let scheme = if length == 5 && rest.starts_with("ws://") {
                Some((M::FROM_WEBSOCKET, M::FROM_HTTP | M::FROM_HTTPS))
            } else if length == 7 && rest.starts_with("http://") {
                Some((M::FROM_HTTP, M::FROM_HTTPS))
            } else if length == 8 && rest.starts_with("https://") {
                Some((M::FROM_HTTPS, M::FROM_HTTP))
            } else if length == 8 && rest.starts_with("http*://") {
                Some((M::FROM_HTTPS | M::FROM_HTTP, M::NONE))
            } else {
                None
            };
            if let Some((on, off)) = scheme {
                mask.set(on, true);
                mask.set(off, false);
                mask.set(M::IS_LEFT_ANCHOR, false);
                filter_index_start = filter_index_end;
            }
        }

        let filter = if filter_index_end > filter_index_start {
            let filter_str = &pattern[filter_index_start..filter_index_end];
            mask.set(M::IS_REGEX, check_is_regex(filter_str));
            Some(if match_case { Cow::Borrowed(filter_str) } else { cow_ascii_lowercase(filter_str) })
        } else {
            None
        };

        let hostname = hostname.map(|h| decode_hostname(h.as_bytes())).transpose()?;
        let (filter, hostname) = if regex.is_some() { (Some(Cow::Borrowed(pattern)), None) } else { (filter, hostname) };

        // Brave's note: uBlock Origin blocks the document `https://example.com`
        // itself for `||example.com`, `||example.com/`, `example.com` and
        // `https://example.com`, by checking the URL after the match. Brave
        // applies that only to filters of the form `||example.com^`.
        if (cpt_mask_positive & M::FROM_ALL_TYPES).is_empty()
            && (cpt_mask_negative & M::FROM_ALL_TYPES).is_empty()
            && mask.contains(M::IS_HOSTNAME_ANCHOR)
            && mask.contains(M::IS_RIGHT_ANCHOR)
            && !end_url_anchor
        {
            mask |= M::FROM_ALL_TYPES;
        }

        mask &= !cpt_mask_negative;

        if !method_mask_positive.is_empty() || !method_mask_negative.is_empty() {
            mask |= method_mask_positive;
            if (method_mask_negative & M::FROM_ANY_METHODS) != M::NONE
                && (method_mask_positive & M::FROM_ANY_METHODS).is_empty()
            {
                mask |= M::FROM_ANY_METHODS;
            }
            mask &= !method_mask_negative;
        }

        Ok(NetworkFilter {
            mask,
            badfilter,
            filter,
            opt_domains,
            opt_not_domains,
            opt_to,
            hostname,
            raw_line: line,
            names_documents: cpt_mask_positive.contains(M::FROM_DOCUMENT),
            negates_document: cpt_mask_negative.contains(M::FROM_DOCUMENT),
            every_type_but_page: cpt_mask_negative.contains(M::FROM_DOCUMENT)
                && (cpt_mask_positive & M::FROM_ALL_TYPES).is_empty(),
            negates_other: cpt_mask_negative.intersects(M::FROM_PING | M::FROM_OTHER),
            redirect,
            regex,
        })
    }
}
```

### Full regular expressions

A filter `/regex/` is a JavaScript regular expression for the address,
read without regard to case. Brave built without its full-regex feature
refuses them (the converter-skips audit, part B: 19 of EasyList's and 7 of
EasyPrivacy's on 20 Nov 2026, and 4 more for pop-ups). WebKit's rules take
a subset of regular expressions: characters, escapes, `.`, classes
(`[...]`, `[^...]`), groups, `?`, `*` and `+`, `^` at the start and `$` at
the end (`ContentExtensions::URLFilterParser`; WebKitGTK 2.52.6 refused
`a{2}` and `a|b`, probed), and none of `|`, counted repeats, `\d`, `\w`,
lookaround. So the expression is rewritten into that subset, as one or more
expressions whose matches together are the original's:

- `\d`, `\w`, `\D`, `\W` are the classes they name (inside a class too,
  for `\d` and `\w`); `\/` and the like are the character, escaped if
  WebKit gives it a meaning;
- a counted repeat (`{n}`, `{n,}`, `{n,m}`) is its atom n times, then
  `?`'d up to m, or `+` for no upper bound; a lazy one (`*?`) is the same,
  since only whether it matches counts;
- each `|` gives an expression per branch, and several groups every
  combination; a group with one branch left and no repeat is written in
  place, so a branch that ends the expression can end with `$`
  (`\.(php|j$)`); a repeated group of one branch stays a group (or the
  atom, if it is one); a repeated group with branches is spelled out for a
  bounded repeat.

What it can't rewrite refuses the filter (`FullRegexUnsupported`):
lookaround and other `(?` groups but `(?:`, back references, word
boundaries and other escapes, a repeated group with branches and no bound,
`^` or `$` anywhere but the start and end, a class WebKit would refuse or
read otherwise (`regex_class`, below), a counted repeat over
`MAX_REPEAT` (50), and more than `MAX_EXPRESSIONS` (64) expressions. The
repeat bound is what keeps the nine `/(https?:\/\/)104\.154\..{100,}/`
filters out: written out, each has 100 `.` in a row after an unanchored
start, and probed with WebKitGTK 2.52.6 (`…/scratchpad/lists-b/regex/`),
compiling 40 such took 0.03 s, 60 took 2.8 s, 100 over 90 s (the audit:
over 60 s each); the longest counted repeat of the others is 45. Each
expression is checked against the original on addresses, by the tests and,
for every one the lists give, by `tests/blocklists.sh`
(`tests/blocklists_regexes.py`, on sampled addresses), which also compiles
each with WebKit, with every other expression of the rules
(`tests/blocklists_webkit.py`).

```rust
const MAX_REPEAT: usize = 50;
const MAX_EXPRESSIONS: usize = 64;

enum RegexNode {
    // One character, class or `.`, as WebKit's subset writes it.
    Atom(String),
    // A group's branches.
    Group(Vec<Vec<RegexItem>>),
    Start,
    End,
}

struct RegexItem {
    node: RegexNode,
    min: usize,
    max: Option<usize>,
}

// The anchors while expressions are built: only where they end up is
// known then.
const START: char = '\u{1}';
const END: char = '\u{2}';

fn regex_expressions(source: &str) -> Option<Vec<String>> {
    if !source.is_ascii() {
        return None;
    }
    let chars: Vec<char> = source.chars().collect();
    let mut at = 0;
    let branches = regex_branches(&chars, &mut at)?;
    if at != chars.len() {
        return None;
    }
    let mut out: Vec<String> = vec![];
    for branch in &branches {
        for e in expand_sequence(branch)? {
            if !out.contains(&e) {
                out.push(e);
            }
        }
        if out.len() > MAX_EXPRESSIONS {
            return None;
        }
    }
    out.into_iter()
        .map(|e| {
            let body = e.strip_prefix(START).unwrap_or(&e);
            let body = body.strip_suffix(END).unwrap_or(body);
            if body.is_empty() || body.contains([START, END]) {
                return None;
            }
            let start = if e.starts_with(START) { "^" } else { "" };
            let end = if e.ends_with(END) { "$" } else { "" };
            Some(format!("{start}{body}{end}"))
        })
        .collect()
}
```

Reading: branches until a `)` or the end, each a sequence of items, each
an atom with its repeat.

```rust
fn regex_branches(p: &[char], at: &mut usize) -> Option<Vec<Vec<RegexItem>>> {
    let mut branches = vec![vec![]];
    while *at < p.len() && p[*at] != ')' {
        if p[*at] == '|' {
            *at += 1;
            branches.push(vec![]);
            continue;
        }
        let node = regex_atom(p, at)?;
        let (min, max) = regex_repeat(p, at)?;
        if matches!(node, RegexNode::Start | RegexNode::End) && (min, max) != (1, Some(1)) {
            return None;
        }
        branches.last_mut()?.push(RegexItem { node, min, max });
    }
    Some(branches)
}

fn regex_atom(p: &[char], at: &mut usize) -> Option<RegexNode> {
    let c = p[*at];
    *at += 1;
    Some(match c {
        '(' => {
            if p.get(*at) == Some(&'?') {
                if p.get(*at + 1) != Some(&':') {
                    return None;
                }
                *at += 2;
            }
            let branches = regex_branches(p, at)?;
            if p.get(*at) != Some(&')') {
                return None;
            }
            *at += 1;
            RegexNode::Group(branches)
        }
        '[' => RegexNode::Atom(regex_class(p, at)?),
        '\\' => {
            let e = *p.get(*at)?;
            *at += 1;
            RegexNode::Atom(match e {
                'd' => "[0-9]".into(),
                'D' => "[^0-9]".into(),
                'w' => "[a-zA-Z0-9_]".into(),
                'W' => "[^a-zA-Z0-9_]".into(),
                e if e.is_ascii_alphanumeric() => return None,
                e => regex_char(e),
            })
        }
        '.' => RegexNode::Atom(".".into()),
        '^' => RegexNode::Start,
        '$' => RegexNode::End,
        '*' | '+' | '?' | '{' | '|' | ')' => return None,
        c => RegexNode::Atom(regex_char(c)),
    })
}
```

A character as WebKit's subset writes it: escaped if it has a meaning
there.

```rust
fn regex_char(c: char) -> String {
    if ".*+?()[]{}|^$\\".contains(c) { format!("\\{c}") } else { c.to_string() }
}
```

A class, from after its `[`: its characters as written, `\d` and `\w` as
their ranges, other escapes of punctuation kept. Refused: a range with
`\d` or `\w` at either end (`[\d-x]`, `[a-\d]`: in JavaScript the `-` is
then a character, and written out it would be a range, reversed for
`[a-\d]`, which WebKit refuses, or wider for `[%-\w]`, which is `%`, `-`
and the word characters, not `%` to `a`), a reversed range (`[z-a]`,
which WebKit refuses: one such rule and it refuses the whole set), and an
empty class, `[]`, which in JavaScript matches nothing (so `x[]a]` never
matches; read as a `]` in a class, it would), or `[^]`, any character.

```rust
fn regex_class(p: &[char], at: &mut usize) -> Option<String> {
    let mut class = String::from("[");
    if p.get(*at) == Some(&'^') {
        class.push('^');
        *at += 1;
    }
    if p.get(*at) == Some(&']') {
        return None;
    }
    // One member: a character (as written, and the one it is, for a
    // range's ends) or a shorthand (`None`).
    let member = |at: &mut usize| -> Option<(String, Option<char>)> {
        let c = *p.get(*at)?;
        *at += 1;
        Some(match c {
            '\\' => {
                let e = *p.get(*at)?;
                *at += 1;
                match e {
                    'd' => ("0-9".into(), None),
                    'w' => ("a-zA-Z0-9_".into(), None),
                    e if e.is_ascii_alphanumeric() => return None,
                    '/' | '.' | ',' | ':' | '@' | '_' | '=' | '&' | '%' | '#' | '~' | '!' | '?' | '*' | '+' => (e.to_string(), Some(e)),
                    e => (format!("\\{e}"), Some(e)),
                }
            }
            '[' => ("\\[".into(), Some('[')),
            c => (c.to_string(), Some(c)),
        })
    };
    loop {
        if *p.get(*at)? == ']' {
            *at += 1;
            break;
        }
        let (written, low) = member(at)?;
        class.push_str(&written);
        if p.get(*at) == Some(&'-') && p.get(*at + 1).is_some_and(|&c| c != ']') {
            *at += 1;
            let (written, high) = member(at)?;
            match (low, high) {
                (Some(low), Some(high)) if low <= high => {
                    class.push('-');
                    class.push_str(&written);
                }
                _ => return None,
            }
        }
    }
    class.push(']');
    Some(class)
}
```

A repeat after an atom: none (once), `?`, `*`, `+`, `{n}`, `{n,}`,
`{n,m}`, each possibly lazy (`?` after it).

```rust
fn regex_repeat(p: &[char], at: &mut usize) -> Option<(usize, Option<usize>)> {
    let repeat = match p.get(*at) {
        Some('?') => (0, Some(1)),
        Some('*') => (0, None),
        Some('+') => (1, None),
        Some('{') => {
            let close = p[*at..].iter().position(|&c| c == '}')? + *at;
            let inside: String = p[*at + 1..close].iter().collect();
            let (lo, hi) = match inside.split_once(',') {
                Some((lo, "")) => (lo.parse().ok()?, None),
                Some((lo, hi)) => (lo.parse().ok()?, Some(hi.parse().ok()?)),
                None => {
                    let n = inside.parse().ok()?;
                    (n, Some(n))
                }
            };
            if hi.is_some_and(|hi| hi < lo) {
                return None;
            }
            *at = close;
            (lo, hi)
        }
        _ => return Some((1, Some(1))),
    };
    *at += 1;
    if p.get(*at) == Some(&'?') {
        *at += 1;
    }
    Some(repeat)
}
```

Writing out: a sequence is every combination of its items' forms.

```rust
fn expand_sequence(items: &[RegexItem]) -> Option<Vec<String>> {
    let mut out = vec![String::new()];
    for item in items {
        let forms = expand_item(item)?;
        out = out.iter().flat_map(|head| forms.iter().map(move |f| format!("{head}{f}"))).collect();
        if out.len() > MAX_EXPRESSIONS {
            return None;
        }
    }
    Some(out)
}

fn expand_item(item: &RegexItem) -> Option<Vec<String>> {
    if item.min > MAX_REPEAT || item.max.is_some_and(|m| m > MAX_REPEAT) {
        return None;
    }
    let (inline, atom) = match &item.node {
        RegexNode::Start => return Some(vec![START.to_string()]),
        RegexNode::End => return Some(vec![END.to_string()]),
        RegexNode::Atom(a) => (a.clone(), a.clone()),
        RegexNode::Group(branches) => {
            let mut forms: Vec<String> = vec![];
            for branch in branches {
                for f in expand_sequence(branch)? {
                    if !forms.contains(&f) {
                        forms.push(f);
                    }
                }
            }
            if (item.min, item.max) == (1, Some(1)) {
                return Some(forms);
            }
            if forms.iter().any(|f| f.contains([START, END])) {
                return None;
            }
            match forms.as_slice() {
                [one] if one.is_empty() => return Some(vec![String::new()]),
                [one] if is_one_atom(one) => (one.clone(), one.clone()),
                [one] => (one.clone(), format!("({one})")),
                _ => {
                    let max = item.max?;
                    let mut out = vec![];
                    for count in item.min..=max {
                        let mut these = vec![String::new()];
                        for _ in 0..count {
                            these = these.iter().flat_map(|h| forms.iter().map(move |f| format!("{h}{f}"))).collect();
                            if these.len() > MAX_EXPRESSIONS {
                                return None;
                            }
                        }
                        out.extend(these);
                    }
                    return Some(out);
                }
            }
        }
    };
    Some(vec![match item.max {
        None if item.min == 0 => format!("{atom}*"),
        None => format!("{}{atom}+", inline.repeat(item.min - 1)),
        Some(max) => format!("{}{}", inline.repeat(item.min), format!("{atom}?").repeat(max - item.min)),
    }])
}
```

Whether a written form is one atom (a character, an escaped one, `.`, or
one class), which a repeat can follow without a group. A repeated group of
one branch is written in place where it must match, and as a group where
it may (`(ab){2}(cd)?` is `abab(cd)?`).

```rust
fn is_one_atom(form: &str) -> bool {
    let n = form.len();
    if n == 1 || (n == 2 && form.starts_with('\\')) {
        return true;
    }
    let Some(inner) = form.strip_prefix('[').and_then(|f| f.strip_suffix(']')) else { return false };
    let mut escaped = false;
    for c in inner.chars() {
        if c == ']' && !escaped {
            return false;
        }
        escaped = c == '\\' && !escaped;
    }
    true
}
```

## Cosmetic filters

A cosmetic filter hides page elements: `sites##selector` hides what the CSS
selector matches on those sites (on every site if none are named), and
`sites#@#selector` undoes that. Other cosmetic syntaxes (AdGuard's `#%#` and
`#$#`, scriptlets `##+js(...)`, actions such as `:style(...)` and
`:remove()`, HTML filtering `##^`) can't be WebKit rules (`css-display-none`
is WebKit's only page action, in WebKitGTK 2.52.6 and Safari 16.0, and its
rules don't see a page's HTML), and they aren't needed either: D102 takes
what the engine does and rejected blocking of our own (scripts), which they
would need. So they are refused here; Brave refuses most of them in its
conversion instead, with the same result. Procedural selectors written
`#?#` (`:has-text()`, `:-abp-properties()`, `:xpath()`) are passed to
WebKit as selectors, and WebKit skips those its CSS can't parse, one rule
at a time (a plain `:has()` it reads).

A parsed cosmetic filter: whether it is an exception, the line it was
parsed from and where its first `#` is, from which the conversion reads its
sites again, and its selector, as written (Brave built without
`css-validation` doesn't check it).

```rust
struct CosmeticFilter<'a> {
    unhide: bool,
    raw_line: &'a str,
    sharp_index: usize,
    selector: &'a str,
}
```

Why a cosmetic filter doesn't parse (Brave's `CosmeticFilterError`, less
the reasons from parts left out, plus the two Brave found only in its
conversion: an action, and a scriptlet).

```rust
#[derive(Debug, PartialEq)]
enum CosmeticFilterError {
    PunycodeError,
    UnsupportedSyntax,
    MissingSharp,
    GenericUnhide,
    DoubleNegation,
    EmptyRule,
    HtmlFilteringUnsupported,
    LocationModifiersUnsupported,
    ActionRulesUnsupported,
    ScriptletInjectionsUnsupported,
}
```

The sites before the `##` are separated by commas. Each may be negated with
`~`; one ending in `.*` is an entity (`google.*`, every public suffix), and
one starting with `/` is AdGuard's regular expression (Brave's
`CosmeticFilterLocationType` and `locations_before_sharp`). The conversion
reads them with this too.

```rust
enum CosmeticFilterLocationType {
    Entity,
    NotEntity,
    Hostname,
    NotHostname,
    Unsupported,
}

fn locations_before_sharp(line: &str, sharp_index: usize) -> impl Iterator<Item = (CosmeticFilterLocationType, &str)> {
    line[0..sharp_index].split(',').filter_map(|part| {
        if part.is_empty() {
            return None;
        }
        let negation = part.starts_with('~');
        let entity = part.ends_with(".*");
        let start = if negation { 1 } else { 0 };
        let end = if entity { part.len() - 2 } else { part.len() };
        let location = &part[start..end];
        if location.starts_with('/') {
            return Some((CosmeticFilterLocationType::Unsupported, part));
        }
        Some(match (negation, entity) {
            (true, true) => (CosmeticFilterLocationType::NotEntity, location),
            (true, false) => (CosmeticFilterLocationType::NotHostname, location),
            (false, true) => (CosmeticFilterLocationType::Entity, location),
            (false, false) => (CosmeticFilterLocationType::Hostname, location),
        })
    })
}
```

When parsing, the sites are checked, and only whether any is negated is
kept (Brave's `parse_before_sharp`, which kept their hashes). uBlock
Origin's `[...]` modifiers are refused. A site that isn't ASCII must have a
punycode form, or the filter is refused. Sites that are all AdGuard's
regular expressions refuse it too.

```rust
fn parse_before_sharp(line: &str, sharp_index: usize) -> Result<bool, CosmeticFilterError> {
    if line.starts_with('[') {
        return Err(CosmeticFilterError::LocationModifiersUnsupported);
    }

    let mut any_supported = false;
    let mut any_unsupported = false;
    let mut any_negated = false;
    for (location_type, location) in locations_before_sharp(line, sharp_index) {
        if !location.is_ascii() {
            match idna::domain_to_ascii(location) {
                Ok(x) if !x.is_empty() => (),
                _ => return Err(CosmeticFilterError::PunycodeError),
            }
        }
        match location_type {
            CosmeticFilterLocationType::NotEntity | CosmeticFilterLocationType::NotHostname => {
                any_negated = true;
                any_supported = true;
            }
            CosmeticFilterLocationType::Entity | CosmeticFilterLocationType::Hostname => any_supported = true,
            CosmeticFilterLocationType::Unsupported => any_unsupported = true,
        }
    }
    if any_unsupported && !any_supported {
        return Err(CosmeticFilterError::UnsupportedSyntax);
    }

    Ok(any_negated)
}
```

The part after the `##` is a plain selector only if it has no action:
HTML filtering (`^`), ABP's `{ ... }` style or `remove: true`, uBlock
Origin's `:style(...)`, `:remove-attr(...)`, `:remove-class(...)` and
`:remove()`. Brave parsed each of these into an action, or refused it as
malformed; its conversion refuses every action, so here they are all
refused, for the one reason (Brave's `parse_after_sharp_nonscript`).

```rust
fn plain_selector(after_sharp: &str) -> Result<&str, CosmeticFilterError> {
    if after_sharp.starts_with('^') {
        return Err(CosmeticFilterError::HtmlFilteringUnsupported);
    }
    if after_sharp.ends_with('}') {
        return Err(CosmeticFilterError::ActionRulesUnsupported);
    }
    if [":style(", ":remove-attr(", ":remove-class("].iter().any(|token| after_sharp.contains(token))
        || after_sharp.ends_with(":remove()")
    {
        return Err(CosmeticFilterError::ActionRulesUnsupported);
    }
    Ok(after_sharp)
}
```

Parsing a cosmetic filter (Brave's `CosmeticFilter::parse`). Between the two
`#` there may be `@` (an exception), then `?` (ABP's extended syntax, which
without selector checking changes nothing); AdGuard's `%` and `$` are
refused, as is anything else. A generic exception (`#@#` with no sites)
would undo hiding everywhere, so it is refused, and so is an exception with
negated sites, a double negation.

```rust
impl<'a> CosmeticFilter<'a> {
    fn parse(line: &'a str) -> Result<Self, CosmeticFilterError> {
        let Some(sharp_index) = line.find('#') else {
            return Err(CosmeticFilterError::MissingSharp);
        };
        let after_sharp_index = sharp_index + 1;

        let Some(second_sharp_index) = line[after_sharp_index..].find('#').map(|i| i + after_sharp_index) else {
            return Err(CosmeticFilterError::UnsupportedSyntax);
        };

        let mut unhide = false;
        let mut between_sharps = &line[after_sharp_index..second_sharp_index];
        if between_sharps.starts_with('@') {
            if sharp_index == 0 {
                return Err(CosmeticFilterError::GenericUnhide);
            }
            unhide = true;
            between_sharps = &between_sharps[1..];
        }
        if between_sharps.starts_with('%') || between_sharps.starts_with('$') {
            return Err(CosmeticFilterError::UnsupportedSyntax);
        }
        if between_sharps.starts_with('?') {
            between_sharps = &between_sharps[1..];
        }
        if !between_sharps.is_empty() {
            return Err(CosmeticFilterError::UnsupportedSyntax);
        }

        let suffix_start_index = second_sharp_index + 1;

        let any_negated = if sharp_index > 0 { parse_before_sharp(line, sharp_index)? } else { false };

        let after_sharp = line[suffix_start_index..].trim();
        if after_sharp.is_empty() {
            return Err(CosmeticFilterError::EmptyRule);
        }

        if line[suffix_start_index..].starts_with("+js(") && line.ends_with(')') {
            return Err(CosmeticFilterError::ScriptletInjectionsUnsupported);
        }
        let selector = plain_selector(after_sharp)?;

        if any_negated && unhide {
            return Err(CosmeticFilterError::DoubleNegation);
        }

        Ok(CosmeticFilter { unhide, raw_line: line, sharp_index, selector })
    }
}
```

## WebKit's rules

The rules in WebKit's content-blocker format, as Serde writes them (Brave's
`CbRule` and its parts). A rule is a trigger and an action.

```rust
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct CbRule {
    pub action: CbAction,
    pub trigger: CbTrigger,
}
```

The action: its type, and for hiding, the CSS selector of what to hide.

```rust
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct CbAction {
    #[serde(rename = "type")]
    pub typ: CbType,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub selector: Option<String>,
}
```

The three action types a filter becomes: block the load, hide elements
(`css-display-none`), or undo the rules before it that matched
(`ignore-previous-rules`). WebKit has others (`block-cookies`,
`make-https`) that no filter converts to.

```rust
#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum CbType {
    Block,
    CssDisplayNone,
    IgnorePreviousRules,
}
```

The load types: a rule for first-party loads applies only to loads from the
page's own scheme, domain and port; one for third-party loads only to
loads from another domain.

```rust
#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum CbLoadType {
    FirstParty,
    ThirdParty,
}
```

The resource types a filter converts to (a frame is a `document`, and so
is the page itself). They are declared in
alphabetical order of their names, which is the order a sorted set keeps
them in, so every rule's `resource-type` array is sorted. `popup` is a
window a page opens with `window.open`, checked before WebKit asks for
the window (Q6). A link that opens a new window (`target=_blank`) isn't
one: a `["popup"]` block doesn't stop it (reproduced in Q6's review).
`other` is WebKit's loads of no other type, pings and CSP reports
(`readResourceType` in WebKitGTK 2.52.6 and Safari 16.0); a `sendBeacon`
and an `<a ping>` are typed so in both (`toResourceType`: Beacon and Ping
are Other), so `$ping` (`$beacon`) is `other`, as are favicons and
manifests (the converter-skips audit, part B; Brave writes no type for
it), and `$other` is `other` too. `websocket` is a WebSocket's
handshake, `$websocket` (in both versions; Brave writes no type for it
either). `fetch` is an XHR or a `fetch()` (in both: `toResourceType` gives
Fetch for a raw load made by XHR or Fetch), `$xmlhttprequest`; Brave writes
`raw`, which is Fetch, WebSocket, Other and Ping together, so an `$xhr`
filter blocked the pattern's WebSockets, beacons and pings too (the
converter-skips audit, part B; its L1 probe: `fetch` blocked a `fetch()`
and an XHR). `svg-document` is an SVG file loaded as a resource (as by
`<use href>`), which no option of the list's syntax names: only a filter
that negates documents and names no type (`$~document`, every type but
the page) is for it.
WebKit's `raw` isn't produced by any filter.

```rust
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum CbResourceType {
    Document,
    Fetch,
    Font,
    Image,
    Media,
    Other,
    Popup,
    Script,
    StyleSheet,
    SvgDocument,
    Websocket,
}
```

The trigger: a regular expression for the URL, the top pages a rule
applies or doesn't apply on (expressions over the top page's address that
read only its host: `top_sites`), its resource types (all when absent) and
its load types (all when empty), and whether the `url-filter` is matched
with its case (`$match-case`; WebKit's default reads it without). WebKit's
other fields (`if-domain` and `unless-domain`, which read a site anywhere
in the top page's address, Q46; `top-url-filter-is-case-sensitive`,
`if-frame-url`) aren't produced by any filter.

```rust
#[derive(Clone, Debug, Default, PartialEq, Serialize)]
#[serde(rename_all = "kebab-case")]
pub struct CbTrigger {
    pub url_filter: String,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub url_filter_is_case_sensitive: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub if_top_url: Option<Vec<String>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub unless_top_url: Option<Vec<String>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub resource_type: Option<BTreeSet<CbResourceType>>,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub load_type: Vec<CbLoadType>,
}
```

WebKit refuses a rule that isn't all ASCII.

```rust
impl CbRule {
    fn is_ascii(&self) -> bool {
        self.action.selector.iter().all(|s| s.is_ascii())
            && self.trigger.url_filter.is_ascii()
            && self.trigger.if_top_url.iter().flatten().all(|d| d.is_ascii())
            && self.trigger.unless_top_url.iter().flatten().all(|d| d.is_ascii())
    }
}
```

The rule after every other network rule of the blocking list when any
network filter converts, but for the page blocks and their exceptions (see
`convert`): an exception for every first-party document.

```rust
fn ignore_previous_fp_documents() -> CbRule {
    CbRule {
        trigger: CbTrigger {
            url_filter: String::from(".*"),
            resource_type: Some(BTreeSet::from([CbResourceType::Document])),
            load_type: vec![CbLoadType::FirstParty],
            ..CbTrigger::default()
        },
        action: CbAction { typ: CbType::IgnorePreviousRules, selector: None },
    }
}
```

### Why a filter isn't converted

Each reason a parsed filter can't be one of WebKit's rules (Brave's
`CbRuleCreationFailure`, less the reasons that come only from parts left
out, plus `NoScheme`, a fixed crash, and the filters this file skips
where Brave doesn't: `NoParty` and `NoRequestType`
(D119) and `SiteNameWebKitCantRead` (D120). As with parsing, any of them
skips the filter.

```rust
#[derive(Debug, PartialEq)]
enum Unconvertible {
    // Sites and exceptions together: WebKit's rules take one condition, and
    // its expressions can't take a name away.
    UnlessAndIfDomainTogetherUnsupported,
    // Only content types WebKit has no name for (`$object`).
    NoSupportedNetworkOptions,
    // Only AdGuard's regular expressions as sites (an entity, `google.*`,
    // is written as a site: see `top_sites`).
    CosmeticEntitiesUnsupported,
    RuleContainsNonAscii,
    // `$from=` and `$domain=` regular expressions; `$to=` with a `~` name,
    // a `|` start anchor or a full regular expression.
    FromNotSupported,
    // `$to=` naming no site a `||host` filter's host is under or over:
    // it matches no request.
    ToNowhere,
    // A filter for no scheme (`|ws://$~websocket`). Brave panicked here too.
    NoScheme,
    // A filter for neither party (`$third-party,~third-party`), D119.
    NoParty,
    // A filter for no type of request (every type negated), D119.
    NoRequestType,
    // A site name that can't be written: one WebKit can't read as written
    // (`a^b.com`, an empty one), D120, or one IDNA refuses (where Brave
    // panicked on a `$domain=` value).
    SiteNameWebKitCantRead,
    // Sites that can't be written as the top page's host: only names that
    // can't be hosts (empty, or with a `*` that isn't an entity's), or
    // among the exceptions a name with such a `*` (Q6, Q46).
    SiteNotHost,
    // A hiding filter whose every site a hiding exception (`#@#`) of its
    // selector covers: it hides nowhere.
    ExceptedEverywhere,
    // A `$generichide` exception for third parties only: the page it is
    // for is the first party's.
    GenericHideThirdParty,
}
```

### What WebKit can compile, and what can match

WebKit compiles a rule set all or nothing: one rule it refuses, and it
refuses them all, which would switch blocking off. The check below was
made for `if-domain` and `unless-domain`, which Brave writes and which
WebKit reads as below. Ours writes a filter's names as top-page
expressions now (Q46, `top_sites`), escaping them itself, but a name the
check refuses still can't be a real host, so the check, and what D120 and
D134 do with such a name, stay. WebKitGTK 2.52.6 turns
each `if-domain` and `unless-domain` name into a regular expression
(`ContentExtensionParser.cpp`, `getDomainList`): it refuses an empty name
and one that isn't lowercase ASCII, drops a leading `*` (meaning
subdomains too), escapes `\ { } . ? * $`, and compiles the rest with its
own regular-expression subset. Its escape table lists `[` twice and `]`
never, so a `[` is escaped twice, to `\\[`: the second backslash escapes
the first, and the `[` stays live, opening a class that WebKit's own
trailing `[:/]` closes. So `^`, `|`, `(`, `)`, `+` and `[` in a name are
read as syntax, not as the name: `^` and `|` it never accepts, and the
others it refuses, or reads as something else (`a+b.com` matches
`aab.com`; `a[b.com` is a class), depending on where they are. A real site
name has none of them. So a name is kept only if it is non-empty,
lowercase ASCII and free of those six; checking only what fails to compile
would mean rebuilding WebKit's regular-expression parser, and would keep
names WebKit misreads. A `]` with no `[` is literal. Compiled with
WebKitGTK 2.52.6, every other printable ASCII character but capitals was
accepted at the start, middle and end of a name, with and without the
leading `*`; that check, one character at a time, missed `[`, which fails
only when followed by what makes a bad class (`a[z-a.com`).

The name `*` alone, which an empty `$domain=` value gives (`$domain=`,
`$domain=a.com|`), passes this check though WebKit drops the `*` and is
left with an empty name. It needs no check of its own: probed with
WebKitGTK 2.52.6 (M5's T2), a set with `"if-domain":["*"]` and one with
`"unless-domain":["*"]` both compiled, and on the probe's pages (served as
`localhost` and as `127.0.0.1`) the first applied nowhere and the second
excepted nothing.

```rust
fn webkit_reads_site_name(name: &str) -> bool {
    !name.is_empty()
        && name.bytes().all(|b| b.is_ascii() && !b.is_ascii_uppercase() && !b"^|()+[".contains(&b))
}
```

A network filter can contradict itself so that it matches no request: one
for neither party, for no type of request, or for no scheme (D119). Brave's
engine never matches it, but in WebKit's rules an empty party or type list
means every one, so it would block every load its pattern matches. It is
unconvertible. (A filter for no scheme is refused by `url_filter`, which
every filter that gets this far reaches. A filter for documents only names
a type, so it isn't one of these; see `for_page`.)

```rust
fn can_match(v: &NetworkFilter) -> Result<(), Unconvertible> {
    use NetworkFilterMask as M;
    if !v.mask.intersects(M::THIRD_PARTY | M::FIRST_PARTY) {
        return Err(Unconvertible::NoParty);
    }
    if !v.mask.intersects(M::FROM_ALL_TYPES) {
        return Err(Unconvertible::NoRequestType);
    }
    Ok(())
}
```

A filter for the page itself is one whose only type is the top-level
document (`$document`, with no other type; D156). Brave writes it with an
empty type list, which in WebKit means every type: it would block every
load its pattern matches but the page, which the first-party document
exception undoes, the reverse of what the filter means. Probed with
WebKitGTK 2.52.6 (M5's T2): an empty type list blocked an image as well as
the page. Here it is written for documents, and `convert` places it after
that exception. `$document,popup` is one too (Q6): written for documents
and pop-ups, both blocked as written. A `$document` filter with another
type (`$document,script`) is left as Brave writes it, for the other type.

```rust
fn for_page(v: &NetworkFilter) -> bool {
    use NetworkFilterMask as M;
    let types = v.mask & M::FROM_ALL_TYPES;
    types.contains(M::FROM_DOCUMENT) && (types & !(M::FROM_DOCUMENT | M::FROM_POPUP)).is_empty()
}
```

An exception that names documents, alone or with other types
(`@@...$document,subdocument`, `@@...$document,script`, `@@...$all`),
undoes the page blocks of its pages (Q5, ruled 2026-11-19: every exception
that names documents goes after the page blocks, so it undoes them). Brave
writes the document half of `$document` with another type as nothing (it
has no type for the page; `$document,subdocument` is written for frames,
which in WebKit are documents too, and placed with the other exceptions,
before the page blocks), so the exception undid no page block. Here it is
written for documents too, from any party, and `convert` places it with
the page exceptions. It is one whose options name documents as written
(`names_documents`): a plain `@@||host^` is given every type by the parser,
the page's among them (Brave's reading of uBlock Origin's `||host^`), but
names none, and stays with the other exceptions. EasyList of 20 Nov 2026 has three such exceptions
beside its one `$document` exception, all `$document,subdocument`. (A
block for documents and another type is left as Brave writes it, D156.)

```rust
fn undoes_pages(v: &NetworkFilter) -> bool {
    v.names_documents && v.mask.contains(NetworkFilterMask::IS_EXCEPTION)
}
```

`document_only` is an exception's rule as the hiding list takes it: a
rule for documents (one naming them, or every type, `$all`) for documents
only, and none for a rule of other types. In the list's syntax a page
exception undoes hiding on its page, and nothing else does (`convert`).

```rust
fn document_only(rule: &CbRule) -> Option<CbRule> {
    let documents = rule.trigger.resource_type.as_ref().is_none_or(|types| types.contains(&CbResourceType::Document));
    documents.then(|| {
        let mut rule = rule.clone();
        rule.trigger.resource_type = Some(BTreeSet::from([CbResourceType::Document]));
        rule
    })
}
```

An exception for a page (`$document`, `$generichide`) means its page:
every filter it undoes is off on that page, for everything the page
loads, not only for the page's own load. WebKit judges each load by its
own address, so an exception for the page's address matches the page's
load and nothing after it, and WebKit adds a list's hiding again on every
load the page makes (`ContentExtensionsBackend.cpp`,
`maybeAddContentExtensionSheet`). `on_its_pages` is the exception that
means the page: an `ignore-previous-rules` rule for every load
(`url-filter` `.*`, any type, any party) whose top page the filter
names (T21 part C). Its top pages are:

- for `||host^` alone, the host and its subdomains, as a filter's sites
  are written (`top_sites`, Q46), so that only that site's pages match;
- for any other pattern, the filter's own expressions, matched against
  the top page's address (`if-top-url` reads a whole address, as
  `url-filter` does);
- for no pattern (`@@$generichide,domain=a.com`), the filter's sites,
  or with none, its schemes' every address.

When there is no such rule, `on_its_pages` says why (`OwnLoad`), and the
filter keeps only its rules for the page's own load, as before the split
(`convert`, and for `$generichide`, `network_rules`):

- `ToOrCase`: `$to=` (the request's host) or `$match-case` (the top
  page's address is read without case) can't be a condition on the top
  page;
- `SitesAndPattern`: a pattern with sites can't be one condition (WebKit
  takes one of `if-top-url` and `unless-top-url`, and a rule's
  `url-filter` is the load's own address);
- `Unwritable`: the rule can't be written, with the reason
  (`Unconvertible`), for a filter whose own load's rules can: `@@||^$document`,
  whose host is empty and names no site, is the one form found. A page
  exception like that is kept to its page's own load rather than refused,
  since refused it would undo nothing at all; a `$generichide` one is
  refused (`network_rules`), as it was.

None of today's lists has one of any kind: the full-list check
(`tests/blocklists.sh`) counts each against the list's text. Placed in a
list with blocks, a rule for every load would undo them on every load of
the page too; that is what a page exception means, and the reason
`$generichide`'s goes in the hiding list only (`convert`).

```rust
#[derive(Debug, PartialEq)]
enum OwnLoad {
    ToOrCase,
    SitesAndPattern,
    Unwritable(Unconvertible),
}
```

```rust
fn on_its_pages(v: &NetworkFilter) -> Result<CbRule, OwnLoad> {
    use NetworkFilterMask as M;
    if v.opt_to.is_some() || v.mask.contains(M::MATCH_CASE) {
        return Err(OwnLoad::ToOrCase);
    }
    let (if_domain, unless_domain) = from_options(v).map_err(OwnLoad::Unwritable)?;
    let sites = if_domain.is_some() || unless_domain.is_some();
    let any_page = v.regex.is_none() && v.filter.is_none() && v.hostname.is_none();
    let top = |names: &Option<Vec<String>>, as_written| top_sites(names, as_written, &[]).map_err(OwnLoad::Unwritable);
    let (if_top_url, unless_top_url) = match (&v.regex, &v.filter, &v.hostname) {
        _ if any_page && sites => (top(&if_domain, true)?, top(&unless_domain, false)?),
        _ if sites => return Err(OwnLoad::SitesAndPattern),
        (None, None, Some(host)) if v.mask.contains(M::IS_RIGHT_ANCHOR) && !v.mask.contains(M::IS_HOSTNAME_REGEX) => {
            (top(&Some(vec![host.to_string()]), true)?, None)
        }
        (Some(expressions), _, _) => (Some(expressions.clone()), None),
        _ => (Some(vec![url_filter(v).map_err(OwnLoad::Unwritable)?]), None),
    };
    let rule = CbRule {
        action: CbAction { typ: CbType::IgnorePreviousRules, selector: None },
        trigger: CbTrigger { url_filter: ".*".to_string(), if_top_url, unless_top_url, ..CbTrigger::default() },
    };
    if !rule.is_ascii() {
        return Err(OwnLoad::Unwritable(Unconvertible::RuleContainsNonAscii));
    }
    Ok(rule)
}
```

### Network filters as rules

A network filter's pattern becomes the URL's regular expression (Brave's
`TryFrom<NetworkFilter> for CbRuleEquivalent`). A trailing `^` is dropped,
the expression's special characters are escaped, and `*` becomes `.*`
(Brave did these three with regular expressions). A `^` anywhere else is a
separator: any character but a letter, a digit or `_ - . %` (it can't be
the end of the address there, since more pattern follows). Brave escaped
it to a literal caret, which no address has, so those filters never
matched; here it is that character class (D146), which WebKit's
regular-expression subset accepts (an inverted class of ASCII ranges and
characters). A `||` hostname matches the host or any subdomain, after any
scheme.

```rust
fn escape_special_chars(s: &str) -> String {
    let mut escaped = String::with_capacity(s.len());
    for c in s.chars() {
        if ".+?^${}()|[]\\".contains(c) {
            escaped.push('\\');
        }
        escaped.push(c);
    }
    escaped
}

const SEPARATOR: &str = "[^a-zA-Z0-9_.%-]";

fn url_filter_part(part: &str) -> String {
    let part = part.strip_suffix('^').unwrap_or(part);
    part.split('^').map(|piece| escape_special_chars(piece).replace('*', ".*")).collect::<Vec<_>>().join(SEPARATOR)
}
```

The schemes a filter applies to: HTTP and HTTPS, one of them, or
WebSockets. A filter can be left with none: `|ws://` sets the WebSocket
bit, which is both a scheme and a content type, and clears the other two,
and `$~websocket` then clears it as a type. Such a filter matches no URL.
Brave's `url_filter` assumed every filter had a scheme and reached
`unreachable!` on it (found in review); here it is unconvertible, and
skipped, for every pattern.

```rust
#[derive(Clone, Copy)]
enum Scheme {
    HttpAndHttps,
    Http,
    Https,
    WebSocket,
}

fn scheme(v: &NetworkFilter) -> Result<Scheme, Unconvertible> {
    use NetworkFilterMask as M;
    if v.mask.contains(M::FROM_HTTP | M::FROM_HTTPS) {
        Ok(Scheme::HttpAndHttps)
    } else if v.mask.contains(M::FROM_HTTP) {
        Ok(Scheme::Http)
    } else if v.mask.contains(M::FROM_HTTPS) {
        Ok(Scheme::Https)
    } else if v.mask.contains(M::FROM_WEBSOCKET) {
        Ok(Scheme::WebSocket)
    } else {
        Err(Unconvertible::NoScheme)
    }
}
```

The URL filter, from the pattern, the hostname, the anchors and the
schemes. Only a pattern with neither a hostname nor a start anchor writes
its scheme into the expression; a hostname's expression already matches
any scheme. A filter with no pattern matches any address of its schemes
(`any_address`). So does a filter whose expression comes out empty
(`^$image`, `*^`, `^*`): Brave writes the empty expression, which WebKit
refuses, and with it the whole rule set; here, only when it is empty, it
is "any address" too (D125).

```rust
fn url_filter(v: &NetworkFilter) -> Result<String, Unconvertible> {
    use NetworkFilterMask as M;
    let scheme = scheme(v)?;
    Ok(match (&v.filter, &v.hostname) {
        (Some(part), Some(hostname)) => {
            let mut url_filter = format!("^[^:]+:(//)?([^/]+\\.)?{}", escape_special_chars(hostname));
            if v.mask.contains(M::IS_HOSTNAME_REGEX) {
                url_filter += ".*";
            }
            url_filter += &url_filter_part(part);
            if v.mask.contains(M::IS_RIGHT_ANCHOR) {
                url_filter += "$";
            }
            url_filter
        }
        (Some(part), None) => {
            let with_fixed_wildcards = url_filter_part(part);
            let mut url_filter = if v.mask.contains(M::IS_LEFT_ANCHOR) {
                format!("^{with_fixed_wildcards}")
            } else {
                let scheme_part = match scheme {
                    Scheme::HttpAndHttps => "",
                    Scheme::Http => "^http://.*",
                    Scheme::Https => "^https://.*",
                    Scheme::WebSocket => "^wss?://.*",
                };
                format!("{scheme_part}{with_fixed_wildcards}")
            };
            if v.mask.contains(M::IS_RIGHT_ANCHOR) {
                url_filter += "$";
            }
            url_filter
        }
        (None, Some(hostname)) => format!("^[^:]+:(//)?([^/]+\\.)?{}", escape_special_chars(hostname)),
        (None, None) => String::new(),
    })
    .map(|url_filter| if url_filter.is_empty() { any_address(scheme).to_string() } else { url_filter })
}
```

Any address of a filter's schemes.

```rust
fn any_address(scheme: Scheme) -> &'static str {
    match scheme {
        Scheme::HttpAndHttps => "^https?://",
        Scheme::Http => "^http://",
        Scheme::Https => "^https://",
        Scheme::WebSocket => "^wss?://",
    }
}
```

A rule's sites, the names it applies on and those it doesn't, either or
both absent (`from_options` gives them; `top_sites` writes them).

```rust
type Domains = (Option<Vec<String>>, Option<Vec<String>>);
```

The sites of `$domain=`, read again from the line, as Brave does: the
first `domain=` after the first `$`, up to the next comma. Negated ones are
the exceptions (`unless-top-url`), the others the names as written
(`if-top-url`), each lowercased, as
punycode, with `*` first for subdomains. Regular expressions are dropped,
and a list of nothing but them refuses the filter. Both kinds together
can't be a WebKit rule. An exception WebKit can't read as a site name is
dropped (D134), before those checks, so a filter left with nothing usable
is still refused. Such a name can't be a real host, so Brave's engine
would never match it either, and dropping it gives what that engine does;
if no exception is left the rule has none. An "only on" name WebKit can't
read refuses the filter (D120), since dropping it would widen the
filter.

The fix for Brave's crash is here: Brave unwrapped the punycode form,
assuming parsing had checked the domain, and parsing doesn't. A name with
no punycode form (CA-P3, ruled B) is one that can't be written, as one
WebKit can't read is: an exception is dropped and an "only on" name
refuses the filter, rather than this one name refusing it either way.

```rust
fn from_options(v: &NetworkFilter) -> Result<Domains, Unconvertible> {
    if v.opt_domains.is_none() && v.opt_not_domains.is_none() {
        return Ok((None, None));
    }
    let mut if_domain = vec![];
    let mut unless_domain = vec![];

    let Some(dollar) = v.raw_line.find('$') else {
        return Err(Unconvertible::FromNotSupported);
    };
    let opts = &v.raw_line[dollar + 1..];
    let Some(domain_start_index) = opts.find("domain=") else {
        return Err(Unconvertible::FromNotSupported);
    };
    let domains_start = &opts[domain_start_index + "domain=".len()..];
    let domains = match domains_start.find(',') {
        Some(comma) => &domains_start[..comma],
        None => domains_start,
    };

    let mut any_invalid = false;
    for domain in domains.split('|') {
        let (collection, domain) = match domain.strip_prefix('~') {
            Some(domain_stripped) => (&mut unless_domain, domain_stripped),
            None => (&mut if_domain, domain),
        };

        if domain.starts_with('/') {
            any_invalid = true;
            continue;
        }

        let lowercase = domain.to_lowercase();
        let normalized_domain = if lowercase.is_ascii() { Some(lowercase) } else { idna::domain_to_ascii(&lowercase).ok() };

        collection.push(normalized_domain.map(|d| format!("*{d}")).filter(|name| webkit_reads_site_name(name)));
    }

    let unless_domain: Vec<String> = unless_domain.into_iter().flatten().collect();
    if any_invalid && if_domain.is_empty() && unless_domain.is_empty() {
        return Err(Unconvertible::FromNotSupported);
    }
    let if_domain: Vec<String> =
        if_domain.into_iter().collect::<Option<_>>().ok_or(Unconvertible::SiteNameWebKitCantRead)?;

    let non_empty = |v: Vec<String>| if v.is_empty() { None } else { Some(v) };
    Ok((non_empty(if_domain), non_empty(unless_domain)))
}
```

The resource types: none named means all of them, so the rule has no
`resource-type`. Types WebKit has no name for are dropped, and a filter
with only those is refused (`$object`: WebKitGTK 2.52.6 and Safari 16.0
have no object or plugin type in `readResourceType`, and the audit's K
probe saw `"object"` refused; today two `@@...$object,domain=` exceptions
of EasyList). A
filter that negates documents (`$~document`: every type but the page
itself; Brave refuses it, the converter-skips audit, part B) has its
types written out, frames among them, since no `resource-type` would be
the page too, and WebKit's `svg-document` among them (no option names it).
Beside a type it names (`$image,~document`), `$~document` adds nothing:
the filter is for the types named, and `svg-document` would widen it
(a filter is never widened, D134).
`$ping` and `$other` are `other` and `$websocket` is `websocket` (see
`CbResourceType`). So a filter that negates either (`$~ping`, `$~other`)
leaves `other` out of its types: WebKit's `other` holds both, and a rule
for it would block what the filter excludes (EasyPrivacy's
`||yandex.*/clck/$~ping`: its pings), and a filter is never widened
(D134); one left with no type is refused (`$ping,~other`: pings, which
WebKit's `other` can't hold without the rest). A filter for the page itself is for documents
(`for_page`, D156); Brave gives it an empty list. So is an exception that
names documents among other types (`undoes_pages`, Q5). A `$popup` filter is for
pop-ups (Q6), with any other types it names; Brave's engine refuses it.

```rust
fn resource_types(v: &NetworkFilter) -> Result<Option<BTreeSet<CbResourceType>>, Unconvertible> {
    use NetworkFilterMask as M;
    if v.mask.contains(M::FROM_NETWORK_TYPES) && !v.every_type_but_page {
        return Ok(None);
    }
    let mut types = BTreeSet::new();
    let mut any_unsupported = false;
    for (flag, target) in [
        (M::FROM_IMAGE, Some(CbResourceType::Image)),
        (M::FROM_MEDIA, Some(CbResourceType::Media)),
        (M::FROM_OBJECT, None),
        (M::FROM_OTHER, Some(CbResourceType::Other)),
        (M::FROM_PING, Some(CbResourceType::Other)),
        (M::FROM_SCRIPT, Some(CbResourceType::Script)),
        (M::FROM_STYLESHEET, Some(CbResourceType::StyleSheet)),
        (M::FROM_SUBDOCUMENT, Some(CbResourceType::Document)),
        (M::FROM_WEBSOCKET, Some(CbResourceType::Websocket)),
        (M::FROM_XMLHTTPREQUEST, Some(CbResourceType::Fetch)),
        (M::FROM_FONT, Some(CbResourceType::Font)),
        (M::FROM_POPUP, Some(CbResourceType::Popup)),
    ] {
        if v.mask.contains(flag) {
            match target {
                Some(t) => {
                    types.insert(t);
                }
                None => any_unsupported = true,
            }
        }
    }
    if v.every_type_but_page {
        types.insert(CbResourceType::SvgDocument);
    }
    if v.negates_other {
        types.remove(&CbResourceType::Other);
    }
    if (any_unsupported || v.negates_other) && types.is_empty() {
        return Err(Unconvertible::NoSupportedNetworkOptions);
    }
    if for_page(v) || undoes_pages(v) {
        types.insert(CbResourceType::Document);
    }
    Ok(Some(types))
}
```

A network filter as rules. Options that have no WebKit rule refuse it,
and so does a filter that can match nothing.
An exception undoes; anything else blocks. A
filter for frames among other types and no party is split in two, as Brave
splits it: a rule for the other types, and one for frames from third
parties only, so that a page's own frames aren't blocked. A filter for the
page itself (`$document,popup`) isn't split: its document is the page,
which is blocked from any party; nor is an exception that names documents
(Q5), which undoes a page block from any party.

A `$generichide` exception (`@@||site^$generichide`, the converter-skips
audit, part B) means: on the site's pages, no generic hiding (filters
without names as written), and the site's own still applies. Brave
refuses it. Here it is one rule, for every load whose top page its pattern
and sites name (`on_its_pages`, T21 part C), which `convert` places in the
hiding list after the generic hiding and before the rest: on each load of
the page it undoes the rules before it, so the generic hiding, and WebKit
leaves out the list's sheet of generic hiding too, while the site's own
hiding, after it, stays (probed with WebKitGTK 2.52.6: the audit's H4, and
`…/scratchpad/lists-b/probe/` G1 and G2, for the page's own load; and the
split's earlier probe, for every load). The blocking list hasn't got it,
so it undoes no block. A third-party-only one is refused: the page it is
for is the first party's. Where its pages can't be one condition
(`on_its_pages` gives none), it is an exception for the documents of its
pattern (and its sites) from the first party, as before the split: on the
page's own load only, so the generic hiding comes back once the page loads
anything (probed, the same G1); for first-party documents, so a frame from
another site, which the list's syntax would judge by its own address, isn't
excepted by it.

```rust
fn network_rules(v: &NetworkFilter) -> Result<Vec<CbRule>, Unconvertible> {
    use NetworkFilterMask as M;
    can_match(v)?;

    let load_type = if v.mask.contains(M::THIRD_PARTY | M::FIRST_PARTY) {
        vec![]
    } else if v.mask.contains(M::THIRD_PARTY) {
        vec![CbLoadType::ThirdParty]
    } else {
        vec![CbLoadType::FirstParty]
    };

    let url_filters = match &v.regex {
        Some(expressions) => {
            scheme(v)?;
            expressions.clone()
        }
        None => vec![url_filter(v)?],
    };

    let url_filters = match &v.opt_to {
        Some(names) => to_filters(v, names, url_filters)?,
        None => url_filters,
    };
    let url_filter_is_case_sensitive = v.mask.contains(M::MATCH_CASE);

    let (if_domain, unless_domain) = from_options(v)?;
    if if_domain.is_some() && unless_domain.is_some() {
        return Err(Unconvertible::UnlessAndIfDomainTogetherUnsupported);
    }

    let typ = if v.mask.contains(M::IS_EXCEPTION) { CbType::IgnorePreviousRules } else { CbType::Block };
    let action = CbAction { typ, selector: None };

    let if_top_url = top_sites(&if_domain, true, &[])?;
    let unless_top_url = top_sites(&unless_domain, false, &[])?;

    if v.mask.contains(M::GENERIC_HIDE) {
        if !v.mask.contains(M::FIRST_PARTY) {
            return Err(Unconvertible::GenericHideThirdParty);
        }
        match on_its_pages(v) {
            Ok(rule) => return Ok(vec![rule]),
            Err(OwnLoad::Unwritable(e)) => return Err(e),
            Err(OwnLoad::ToOrCase | OwnLoad::SitesAndPattern) => (),
        }
        let rule = |url_filter| CbRule {
            action: action.clone(),
            trigger: CbTrigger {
                url_filter,
                url_filter_is_case_sensitive,
                if_top_url: if_top_url.clone(),
                unless_top_url: unless_top_url.clone(),
                resource_type: Some(BTreeSet::from([CbResourceType::Document])),
                load_type: vec![CbLoadType::FirstParty],
            },
        };
        return Ok(url_filters.into_iter().map(rule).collect());
    }

    let resource_type = resource_types(v)?;

    let mut rules = vec![];
    for url_filter in url_filters {
        let single_rule = CbRule {
            action: action.clone(),
            trigger: CbTrigger {
                url_filter,
                url_filter_is_case_sensitive,
                if_top_url: if_top_url.clone(),
                unless_top_url: unless_top_url.clone(),
                resource_type: resource_type.clone(),
                load_type: load_type.clone(),
            },
        };
        if !single_rule.is_ascii() {
            return Err(Unconvertible::RuleContainsNonAscii);
        }
        rules.extend(frame_split(v, single_rule));
    }
    Ok(rules)
}
```

`$to=name` (the converter-skips audit, part B) means the request is to
that site: its host is the name or a subdomain of it. Brave refuses it.
A rule has one `url-filter`, so each name is written into it
(`to_filters`), one or two expressions per name:

- a filter with no `||` host: the filter's scheme, any user part, the
  name's host (`host_part`, an entity too), a trailing dot or not, a port
  or not, then `/`, `?` or `#` and anything before the pattern, and also
  the pattern straight after the port if it starts with one of those, or
  with a separator (`^ads^`), which is then that `/`, `?` or `#` (the
  first character after the host and port is one of them); with
  no pattern, the address ends there or goes on with one of them. A
  pattern found inside the host part isn't matched (the one thing the
  list's syntax means that this misses);
- a `||host` filter: the name is a condition on its host. If the name
  covers the host (`covers`), the expressions are as without `$to=`; if the
  host covers the name, they are for the name's host instead; otherwise
  the filter matches nothing (`ToNowhere`).

Refused (`FromNotSupported`): a `~name`, which needs "a host that isn't
this one" (expressible only label by label, as `host_parts` does for
hiding; not written here), a pattern anchored at the start (`|https://...`),
whose own text names the host, and a full regular expression, whose match
can be anywhere. None of today's lists has a `$to=` filter.

```rust
fn to_filters(v: &NetworkFilter, names: &[(bool, &str)], url_filters: Vec<String>) -> Result<Vec<String>, Unconvertible> {
    use NetworkFilterMask as M;
    if names.iter().any(|(on, _)| !on) || v.regex.is_some() || (v.hostname.is_none() && v.mask.contains(M::IS_LEFT_ANCHOR)) {
        return Err(Unconvertible::FromNotSupported);
    }
    let mut out: Vec<String> = vec![];
    let mut push = |e: String| {
        if !out.contains(&e) {
            out.push(e);
        }
    };
    for (_, name) in names {
        let lower = name.to_lowercase();
        let name = if lower.is_ascii() { Some(lower) } else { idna::domain_to_ascii(&lower).ok() };
        let name = name.filter(|n| webkit_reads_site_name(n)).ok_or(Unconvertible::SiteNameWebKitCantRead)?;
        match &v.hostname {
            Some(host) => {
                if covers(&name, host) {
                    url_filters.iter().cloned().for_each(&mut push);
                } else if covers(host, &name) {
                    let theirs = format!("^[^:]+:(//)?([^/]+\\.)?{}", escape_special_chars(host));
                    let mine = format!("^[^:]+:(//)?([^/]+\\.)?{}", escape_special_chars(&name));
                    url_filters.iter().filter_map(|f| f.strip_prefix(&theirs)).map(|rest| format!("{mine}{rest}")).for_each(&mut push);
                }
            }
            None => {
                let scheme = match scheme(v)? {
                    Scheme::HttpAndHttps => "https?",
                    Scheme::Http => "http",
                    Scheme::Https => "https",
                    Scheme::WebSocket => "wss?",
                };
                let start = format!("^{scheme}://([^/?#]*@)?{}\\.?(:[0-9]*)?", host_part(&name));
                match &v.filter {
                    None => {
                        push(format!("{start}[/?#]"));
                        push(format!("{start}$"));
                    }
                    Some(part) => {
                        let mut pattern = url_filter_part(part);
                        if v.mask.contains(M::IS_RIGHT_ANCHOR) {
                            pattern += "$";
                        }
                        push(format!("{start}[/?#].*{pattern}"));
                        if pattern.starts_with(['/', '#']) || pattern.starts_with("\\?") {
                            push(format!("{start}{pattern}"));
                        } else if let Some(rest) = pattern.strip_prefix(SEPARATOR) {
                            push(format!("{start}[/?#]{rest}"));
                        }
                    }
                }
            }
        }
    }
    if out.is_empty() {
        return Err(Unconvertible::ToNowhere);
    }
    Ok(out)
}
```

A rule for frames among other types and no party, split in two (see
`network_rules`); any other rule, as it is.

```rust
fn frame_split(v: &NetworkFilter, single_rule: CbRule) -> Vec<CbRule> {
    if let Some(resource_types) = &single_rule.trigger.resource_type {
        if resource_types.len() > 1
            && resource_types.contains(&CbResourceType::Document)
            && single_rule.trigger.load_type.is_empty()
            && !for_page(v)
            && !undoes_pages(v)
        {
            let mut non_doc_types = resource_types.clone();
            non_doc_types.remove(&CbResourceType::Document);
            let non_doc_rule = CbRule {
                trigger: CbTrigger { resource_type: Some(non_doc_types), ..single_rule.trigger.clone() },
                ..single_rule.clone()
            };
            let just_doc_rule = CbRule {
                trigger: CbTrigger {
                    resource_type: Some(BTreeSet::from([CbResourceType::Document])),
                    load_type: vec![CbLoadType::ThirdParty],
                    ..single_rule.trigger
                },
                ..single_rule
            };
            return vec![non_doc_rule, just_doc_rule];
        }
    }
    vec![single_rule]
}
```

A rule's sites, the top pages it applies on (`if-top-url`, for names as
written) or doesn't (`unless-top-url`, for `~` names). WebKit's
`if-domain` and `unless-domain` match a `scheme://name` written anywhere
in the top page's address, its query and fragment included (WebKitGTK
2.52.6's `getDomainList` writes `[a-z][a-z+.-]*:\/\/([^/]*\.)*name[:/]`, with
no anchor), so a page whose own address named another site
(`?to=http://b.test/`, `#http://b.test/`, or after `history.replaceState`)
got that site's blocks and its exceptions, and escaped its `~` blocks (Q46,
reproduced in Q6's reviews and in the `blocklists-sites` scenario).
`if-top-url` and `unless-top-url` are expressions over the top page's
address, so they are written here to read only its host: `blob:` or not
(a `blob:` page's address is that of the page that made it, after
`blob:`, and its site is that page's: before, a `blob:` page a.test made
lost a.test's rules, which `if-domain` had kept), the scheme, a user part
or not (anything up to an `@` before the first `/`, `?` or `#`), then the
name itself or a subdomain of it (a host part has no `@`), a trailing dot
or not (`a.test.` is the same host), a port or not, then a path, query or
fragment, or the end. Probed with WebKitGTK 2.52.6 (M5's second review,
`…/scratchpad/m5lists/r2/pd_top3.py`), on sixteen pages, for
`if-top-url` and `unless-top-url`: these expressions match each page as
its own site, among them `u@a.test` and `u:p@sub.a.test:81` (a.test's),
`x.a.test:pw@b.test` and `a.test:1@b.test` (b.test's: the expressions
before read the user part as the host and a port, so a page on b.test
could claim a.test's rules by going to such an address), `a.test.`, and
`blob:` pages made by a.test's page and by b.test's. The unit tests check
the same, and more, by what the expressions match ("What the expressions
match", `blocklist.tests.md`). A site includes its subdomains, as the list means it, for
hiding filters too (Brave wrote a hiding filter's names for the exact host
only).

Which page that is: WebKit's top page, for every type, as `if-domain` was
(WebKitGTK 2.52.6 compiles `if-domain` as a top-page condition). The list
means the page a request is made from, which for a frame's request is the
frame's page, and a hiding filter applies in a frame whose own address it
names. WebKit can't express that: probed with WebKitGTK 2.52.6 (M5),
`if-frame-url` matched a request made from a frame of another site by that
frame's address, but not one made from a frame the page writes itself
(`about:blank`, where list engines judge by the page, and where ad code
runs), nor a frame's own load (WebKit reads the frame's address before it
loads), and on a page's or frame's load, which is where hiding rules
apply, it read the address of the page before; macOS 13's WebKit has no
`unless-frame-url`. So a frame's requests and hiding are judged by the top
page.

The pop-up rules (Q6) came first: a pop-up filter's sites are the opener's,
which is the top page. Probed with WebKitGTK 2.52 (Q6's second round), a
pop-up rule with `"if-domain":["*b.test"]` blocked a pop-up opened from a
page on a.test whose own address had `?to=https://b.test:8769/…` in its
query, and didn't once that was gone (with or without the first-party
document exception). The same probe: `if-top-url` naming the opener
blocked, and naming only the pop-up's site didn't; `unless-top-url` the
reverse; an exception with `if-top-url` undid the block only for the
opener; with `"load-type"` beside it, the party still applied. And here
(M5, WebKitGTK 2.52.6): a script block with `if-domain` for a.test applied
on b.test's page whose address had `?to=http://a.test/`, had
`#http://a.test/`, or had `?v=http://a.test/` put in by
`history.replaceState`, and `unless-domain` didn't on those pages; with
`if-top-url` and `unless-top-url` each of those pages was b.test's, and
a.test's own page a.test's.

WebKit's expressions have no `|` (it refused `([:/?#]|$)`), so each name
gives two expressions, one ending in a path, query or fragment and one at
the end. The names are those `from_options` gives (lowercase,
punycode for one that isn't ASCII, those WebKit can't read already dropped
or refused), less the `*` it puts first, or those `cosmetic_rule` gives. An
IP address is a name like any other (`1.2.3.4` matches `x.1.2.3.4` too,
which no address has). No list filter names a port; one that did
(`domain=a.test:8080`) would match only that port's page.

An entity (`google.*`: the site under any public suffix, and its
subdomains; the converter-skips audit, part B) is written as the name
followed by at least one more label (`google\.[^/:?#@][^/:?#@]*` for the host,
after any subdomain). That approximates the public suffix, which only the
suffix list knows, and a pattern for every suffix in it would be thousands
of expressions per name: it matches every host the entity means, and also
the name followed by labels that aren't a public suffix (google.example.com,
or `accounts.google.com.signin.x.test`), which the entity doesn't mean.
Probed with WebKitGTK 2.52.6 (the audit's H5: such an `if-top-url` hid on
its page). Brave refuses a hiding filter whose sites are all entities (259
of EasyList's on 20 Nov 2026), and drops the entity beside others (68 more);
WebKit's own `if-domain` reading matched nothing for it (`*google.*` is a
literal `*`). One filter of today's EasyPrivacy has an entity, among twenty
names as written: `||1.1.1.1/dns-query$xmlhttprequest,domain=...|wayfair.*`.
An exception under an entity (`google.*##.ad` with `google.de#@#.ad`) is
not taken out of it (none in today's lists).

The empty name (`$domain=`, `$domain=a.com|`) can't be written as a host,
nor can a name with a `*` elsewhere. Among the names as written each is
dropped, as WebKit's reading of it matched nothing (`*` alone, probed in
M5's T2, applied nowhere), and a filter left with none is refused
(`SiteNotHost`), since no condition would apply it everywhere. Among the
`~` names the empty one is dropped, as WebKit's own reading excepted
nothing for it, and another with a `*` refuses the filter, since dropping
it would apply the filter where the list excepts it.

A trigger can have only one of `if-domain`, `unless-domain`, `if-top-url`
and `unless-top-url` (WebKit refused two: "A trigger cannot have more than
one condition"), so names of both kinds are refused (`network_rules`,
`cosmetic_rule`): its expressions can't take a subdomain out of a site
(`$domain=a.com|~b.a.com`). None of today's lists has such a filter.

A name as written can have hosts under it excepted (`except`: the names
of a hiding exception, `#@#`, of the filter's selector, that are
subdomains of it; `cosmetic_rule` gives them, and drops a name an
exception covers). The exception can't be an `unless-top-url` beside the
`if-top-url`, and WebKit's expressions can't say "not" (no lookahead), so
the name is written as the hosts it still covers (`host_parts`): the name
itself, then any subdomain whose label before the name isn't one an
exception starts with (`labels_but`), then, for each label that is one,
the same again under it, unless that label is the whole exception (its
host and subdomains are all excepted). Each is a host part of its own
expression. EasyList of 20 Nov 2026 has one such pair, `yahoo.com##.ads`
with `gemini.yahoo.com#@#.ads`: 13 host parts, 26 expressions.

```rust
fn top_sites(
    names: &Option<Vec<String>>,
    as_written: bool,
    except: &[String],
) -> Result<Option<Vec<String>>, Unconvertible> {
    let Some(names) = names else { return Ok(None) };
    let mut expressions = vec![];
    for name in names {
        let host = name.strip_prefix('*').unwrap_or(name);
        let entity = host.strip_suffix(".*").filter(|base| !base.is_empty() && !base.contains('*'));
        if host.contains('*') && entity.is_none() && !as_written {
            return Err(Unconvertible::SiteNotHost);
        }
        if host.is_empty() || (host.contains('*') && entity.is_none()) {
            continue;
        }
        let under: Vec<&str> = except
            .iter()
            .filter_map(|e| e.strip_suffix(host).and_then(|e| e.strip_suffix('.')).filter(|e| !e.is_empty()))
            .collect();
        let parts = match entity {
            Some(_) => vec![host_part(host)],
            None => host_parts(host, &under),
        };
        for part in parts {
            let start = format!("^(blob:)?[a-z][a-z0-9+.-]*://([^/?#]*@)?{part}\\.?(:[0-9]*)?");
            expressions.push(format!("{start}[/?#]"));
            expressions.push(format!("{start}$"));
        }
    }
    if expressions.is_empty() && as_written {
        return Err(Unconvertible::SiteNotHost);
    }
    Ok(if expressions.is_empty() { None } else { Some(expressions) })
}
```

A name's host part: the name or a subdomain of it, for an entity
(`google.*`) the name followed by at least one more label.

```rust
fn host_part(name: &str) -> String {
    match name.strip_suffix(".*") {
        Some(base) => format!("([^/:?#@]*\\.)?{}\\.[^/:?#@][^/:?#@]*", escape_special_chars(base)),
        None => format!("([^/:?#@]*\\.)?{}", escape_special_chars(name)),
    }
}
```

The host parts for a name with the hosts `under` it excepted, each given
as its labels before the name (`x` for x.a.test under a.test). With none,
the name and its subdomains, as one part.

```rust
fn host_parts(host: &str, under: &[&str]) -> Vec<String> {
    if under.is_empty() {
        return vec![host_part(host)];
    }
    let host = escape_special_chars(host);
    let tails: Vec<Vec<&str>> = under.iter().map(|u| u.rsplit('.').collect()).collect();
    let mut parts = vec![];
    hosts_left(&host, &tails, &mut parts);
    parts
}

fn hosts_left(name: &str, tails: &[Vec<&str>], parts: &mut Vec<String>) {
    parts.push(name.to_string());
    let next: BTreeSet<&str> = tails.iter().filter_map(|t| t.first().copied()).collect();
    for label in labels_but(&next) {
        parts.push(format!("([^/:?#@]*\\.)?{label}\\.{name}"));
    }
    for label in next {
        let deeper: Vec<Vec<&str>> = tails.iter().filter(|t| t.first() == Some(&label)).map(|t| t[1..].to_vec()).collect();
        if deeper.iter().all(|t| !t.is_empty()) {
            hosts_left(&format!("{}\\.{name}", escape_special_chars(label)), &deeper, parts);
        }
    }
}
```

The labels that aren't any of `words`, as expressions without `|`: walking
the words a character at a time, a label that stops where no word does, or
goes on with a character no word has there (then anything), or follows a
word's character and goes on the same way. A label is one or more
characters, none of them a dot or what ends a host.

```rust
fn labels_but(words: &BTreeSet<&str>) -> Vec<String> {
    let mut out = vec![];
    labels_from(String::new(), &words.iter().copied().collect::<Vec<_>>(), &mut out);
    out
}

fn labels_from(prefix: String, rests: &[&str], out: &mut Vec<String>) {
    if !prefix.is_empty() && !rests.contains(&"") {
        out.push(prefix.clone());
    }
    let next: BTreeSet<char> = rests.iter().filter_map(|w| w.chars().next()).collect();
    let class: String =
        next.iter().map(|&c| if "\\]^-[".contains(c) { format!("\\{c}") } else { c.to_string() }).collect();
    out.push(format!("{prefix}[^{class}./:?#@][^./:?#@]*"));
    for c in next {
        let deeper: Vec<&str> = rests.iter().filter_map(|w| w.strip_prefix(c)).collect();
        labels_from(format!("{prefix}{}", escape_special_chars(&c.to_string())), &deeper, out);
    }
}
```

### Cosmetic filters as rules

A cosmetic filter becomes a `css-display-none` rule for its selector, on
any URL (Brave's `TryFrom<CosmeticFilter> for CbRule`). Its sites are read
again from the line and written as punycode. An entity (`google.*`) is
written as its name under any suffix (`top_sites`). AdGuard's regular
expressions can't be WebKit sites, so a filter with only those is
refused, and so is a filter with a site name that can't be written, one
IDNA refuses or WebKit can't read (D120), except that such an exception
(`~name`) is dropped instead (D134): it can't be a real host, so Brave's
engine would never match it either. (Brave drops a site IDNA refuses,
exception or not, which leaves a rule that had only such sites applying
everywhere.) It is dropped before
the check for nothing usable, so a filter left with only AdGuard's regular
expressions is still refused. A
selector WebKit can't parse
needs no check here: WebKit skips that one rule and keeps the rest
(`ContentExtensionParser.cpp`, `loadAction`). The sites are written
by `top_sites`, as a network filter's are (Q46).

A hiding exception (`sites#@#selector`) has no rule of its own (the
converter-skips audit, part B). In the list's syntax it means "don't hide
this selector on these sites": it undoes the hiding filters of the same
selector there, in whichever list they are. Brave wrote it as a hiding rule
of its own, hidden everywhere but there, which did nothing where a generic
filter of that selector hides everywhere (305 of EasyList's 340 on 20 Nov
2026: probed, WebKitGTK 2.52.6, the element stayed hidden on the excepted
site) and hid the selector on every other site where none did (the other
35: probed, hidden on a site no filter names). Here its sites are taken
out of each hiding filter of its selector (`excepted`, from
`hiding_exceptions`): a filter with no names as written (generic, or only
`~` names) has them as exceptions too, after its own, in `unless-top-url`;
a name as written that an exception covers (the name, or a subdomain of
it) is dropped, and a filter left with none is refused
(`ExceptedEverywhere`); an exception for a subdomain of a name as written
is taken out of that name's expressions (`top_sites`). Probed with
WebKitGTK 2.52.6 (the converter's own output for a list of such pairs,
`…/scratchpad/lists-b/probe/`): each hid where the list hides and not
where its exception is.

```rust
fn hiding_exceptions<'a>(filters: &[CosmeticFilter<'a>]) -> HashMap<&'a str, Vec<String>> {
    let mut excepted: HashMap<&'a str, Vec<String>> = HashMap::new();
    for filter in filters.iter().filter(|f| f.unhide) {
        let names = excepted.entry(filter.selector).or_default();
        for (location_type, location) in locations_before_sharp(filter.raw_line, filter.sharp_index) {
            let name = idna::domain_to_ascii(location).ok().filter(|name| webkit_reads_site_name(name));
            let name = match location_type {
                CosmeticFilterLocationType::Hostname => name,
                CosmeticFilterLocationType::Entity => name.map(|name| format!("{name}.*")),
                _ => None,
            };
            if let Some(name) = name.filter(|name| !names.contains(name)) {
                names.push(name);
            }
        }
    }
    excepted
}
```

A hide's name is covered by an exception's if it is that name or a
subdomain of it; by an entity's (`google.*`) if it is the same entity, or
a host that is the entity's name followed by at least one more label, or a
subdomain of one (as the entity's expressions read it, `top_sites`).

```rust
fn covers(exception: &str, name: &str) -> bool {
    if let Some(base) = exception.strip_suffix(".*") {
        let mut rest = Some(name);
        while let Some(host) = rest {
            if host.strip_prefix(base).and_then(|r| r.strip_prefix('.')).is_some_and(|r| !r.is_empty() && r != "*") {
                return true;
            }
            rest = host.split_once('.').map(|(_, r)| r);
        }
        return name == exception;
    }
    name == exception || name.strip_suffix(exception).is_some_and(|rest| rest.ends_with('.'))
}
```

A hiding filter (not an exception) as a rule, less the sites its
selector's exceptions take out (`excepted`).

```rust
fn cosmetic_rule(v: &CosmeticFilter, excepted: &[String]) -> Result<CbRule, Unconvertible> {
    use CosmeticFilterLocationType as LocationType;

    let mut hostnames_vec = vec![];
    let mut not_hostnames_vec = vec![];
    let mut any_unsupported = false;

    for (location_type, location) in locations_before_sharp(v.raw_line, v.sharp_index) {
        let written = || idna::domain_to_ascii(location).ok().filter(|name| webkit_reads_site_name(name));
        match location_type {
            LocationType::Unsupported => any_unsupported = true,
            LocationType::Hostname => hostnames_vec.push(written()),
            LocationType::NotHostname => not_hostnames_vec.push(written()),
            LocationType::Entity => hostnames_vec.push(written().map(|name| format!("{name}.*"))),
            LocationType::NotEntity => not_hostnames_vec.push(written().map(|name| format!("{name}.*"))),
        }
    }

    let not_hostnames_vec: Vec<String> = not_hostnames_vec.into_iter().flatten().collect();
    if any_unsupported && hostnames_vec.is_empty() && not_hostnames_vec.is_empty() {
        return Err(Unconvertible::CosmeticEntitiesUnsupported);
    }
    let hostnames_vec: Vec<String> =
        hostnames_vec.into_iter().collect::<Option<_>>().ok_or(Unconvertible::SiteNameWebKitCantRead)?;

    let non_empty = |v: Vec<String>| if v.is_empty() { None } else { Some(v) };
    let hostnames_vec = non_empty(hostnames_vec);
    let not_hostnames_vec = non_empty(not_hostnames_vec);

    if hostnames_vec.is_some() && not_hostnames_vec.is_some() {
        return Err(Unconvertible::UnlessAndIfDomainTogetherUnsupported);
    }

    let (if_domain, unless_domain) = match hostnames_vec {
        Some(names) => {
            let kept: Vec<String> = names.into_iter().filter(|n| !excepted.iter().any(|e| covers(e, n))).collect();
            if kept.is_empty() {
                return Err(Unconvertible::ExceptedEverywhere);
            }
            (Some(kept), None)
        }
        None => {
            let mut unless = not_hostnames_vec.unwrap_or_default();
            for name in excepted {
                if !unless.contains(name) {
                    unless.push(name.clone());
                }
            }
            (None, non_empty(unless))
        }
    };

    let rule = CbRule {
        action: CbAction { typ: CbType::CssDisplayNone, selector: Some(v.selector.to_string()) },
        trigger: CbTrigger {
            url_filter: ".*".to_string(),
            if_top_url: top_sites(&if_domain, true, excepted)?,
            unless_top_url: top_sites(&unless_domain, false, &[])?,
            ..Default::default()
        },
    };

    if !rule.is_ascii() {
        return Err(Unconvertible::RuleContainsNonAscii);
    }

    Ok(rule)
}
```
