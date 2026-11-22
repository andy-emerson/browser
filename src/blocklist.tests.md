# Block lists: tests

The tests of the block-list converter (`blocklist.md`). They are the body of
the `tests` module inside `blocklist`, so `super::*` is the converter. Unlike
`blocklist.md`, this file is ours, not Brave's: it holds no code taken from
adblock-rust, only filters and the rules Brave's converter writes for them.

```rust
use super::*;
use serde_json::Value;
```

## Comparing with Brave's rules

What Brave's converter writes is the reference: the converter was taken from
adblock-rust 0.13.5 so that it would write the same rules. The expected rules
below were written by that crate (built with its default features off and
`content-blocking` on, as the earlier probe of T7 ran it), converting each
filter on its own.

Brave keeps each rule's resource types in a `HashSet`, so the order of its
`resource-type` array changes from run to run; ours are kept sorted.
`normalized` sorts every `resource-type` array, so the comparison ignores
that order and nothing else. The order of the rules themselves is compared:
WebKit applies rules in order, so it is part of what they mean.

```rust
fn normalized(v: Value) -> Value {
    match v {
        Value::Array(a) => Value::Array(a.into_iter().map(normalized).collect()),
        Value::Object(o) => Value::Object(
            o.into_iter()
                .map(|(k, x)| match (k.as_str(), x) {
                    ("resource-type", Value::Array(mut types)) => {
                        types.sort_by(|a, b| a.as_str().cmp(&b.as_str()));
                        (k, Value::Array(types))
                    }
                    (_, x) => (k, normalized(x)),
                })
                .collect(),
        ),
        other => other,
    }
}
```

`ours` converts some lists with our converter and gives its rules as JSON,
the blocking list's and then the hiding list's, one after the other
(`joined`), the order the tests below compare them in. It also checks that our own `resource-type` arrays are already sorted, so
that the same lists always give the same JSON, byte for byte.

```rust
fn joined(lists: RuleLists) -> Vec<CbRule> {
    let mut rules = lists.blocking;
    rules.extend(lists.hiding);
    rules
}

fn ours(lists: &[&str]) -> Value {
    let v = serde_json::to_value(joined(convert(lists))).expect("rules serialize");
    assert_eq!(v, normalized(v.clone()), "our resource-type arrays are sorted, for {lists:?}");
    v
}
```

`same_as_brave` fails, naming the filters, if ours aren't the rules Brave
writes for them (`brave`, as JSON).

```rust
fn same_as_brave(lists: &[&str], brave: &str) {
    let brave = expected(brave);
    assert_eq!(ours(lists), brave, "rules for {lists:?}");
}
```

One difference from Brave's rules runs through them all, so it is made to
the reference here rather than written out in each (Q46). Brave writes a
rule's sites as `if-domain` and `unless-domain`, and WebKit reads those as
a `scheme://name` anywhere in the top page's address, its query and
fragment included; ours writes them as conditions on the top page's host
(`if-top-url`, `unless-top-url`; see "A filter's sites are the top page's
host", below). `as_top_sites` rewrites Brave's names so: for each name,
less a leading `*`, the two expressions `top` writes (`entity` writes, for
an entity, `google.*`: "A site under any suffix"); an "only on" name that
can't be a host (the empty name an empty `$domain=` gives, or one with a
`*` that isn't an entity) is dropped, and a rule left with none is dropped
too, as ours refuses its filter; among the exceptions, an empty name is
dropped and one with another `*` drops the rule. It gives `None` for a
rule it drops.
These copies of the expressions' shape (`top_expressions`, and `top`
below) say only what ours writes; whether that shape matches the right
pages is tested apart, on addresses, by "What the expressions match".
`expected` reads rules written as Brave writes them (the reference, or a
test's own) and rewrites their sites so. A second difference runs through
them all too: Brave writes `$xmlhttprequest` as WebKit's `raw` (fetches,
WebSockets, beacons and pings together), and ours as `fetch` (see "Types
Brave writes no name for"); `brave_fetch` renames each `raw`, and gives
how many it renamed.

```rust
fn top_expressions(name: &str) -> Vec<Value> {
    let (name, any_suffix) = match name.strip_suffix(".*") {
        Some(base) => (base, "\\.[^/:?#@][^/:?#@]*"),
        None => (name, ""),
    };
    let mut host = String::new();
    for c in name.chars() {
        if ".+?^${}()|[]\\".contains(c) {
            host.push('\\');
        }
        host.push(c);
    }
    let start = format!("^(blob:)?[a-z][a-z0-9+.-]*://([^/?#]*@)?([^/:?#@]*\\.)?{host}{any_suffix}\\.?(:[0-9]*)?");
    vec![Value::String(format!("{start}[/?#]")), Value::String(format!("{start}$"))]
}

fn writable(name: &str) -> bool {
    !name.is_empty() && name.strip_suffix(".*").unwrap_or(name).chars().all(|c| c != '*') && name != ".*"
}

fn as_top_sites(mut rule: Value) -> Option<Value> {
    let trigger = rule["trigger"].as_object_mut()?;
    for (key, top_key, as_written) in [("if-domain", "if-top-url", true), ("unless-domain", "unless-top-url", false)] {
        let Some(Value::Array(names)) = trigger.remove(key) else { continue };
        let names: Vec<&str> = names.iter().filter_map(Value::as_str).map(|n| n.strip_prefix('*').unwrap_or(n)).collect();
        if !as_written && names.iter().any(|n| !n.is_empty() && !writable(n)) {
            return None;
        }
        let hosts: Vec<&str> = names.into_iter().filter(|n| writable(n)).collect();
        if hosts.is_empty() {
            if as_written {
                return None;
            }
            continue;
        }
        trigger.insert(top_key.to_string(), Value::Array(hosts.into_iter().flat_map(top_expressions).collect()));
    }
    Some(rule)
}

fn expected(rules: &str) -> Value {
    let mut v: Value = serde_json::from_str(rules).expect("expected rules are JSON");
    brave_fetch(&mut v);
    match normalized(v) {
        Value::Array(a) => Value::Array(a.into_iter().filter_map(as_top_sites).collect()),
        other => other,
    }
}

fn brave_fetch(rules: &mut Value) -> usize {
    let mut renamed = 0;
    for rule in rules.as_array_mut().into_iter().flatten() {
        if let Some(Value::Array(types)) = rule["trigger"].get_mut("resource-type") {
            for t in types.iter_mut().filter(|t| *t == "raw") {
                *t = Value::String("fetch".into());
                renamed += 1;
            }
        }
    }
    renamed
}
```

## The crash Brave's converter has

Brave's converter panics on a `$domain=` value that isn't ASCII and that
IDNA can't turn into a domain (`content_blocking.rs:477` unwraps the
result). One such line in a downloaded list would crash the conversion,
and with it the browser. Ours must skip that one filter and go on. The line
here is the one that showed the crash: its domain holds U+FFFD, the
replacement character, which IDNA refuses.

This fails if the conversion panics, or if the filter is converted to any
rule at all, the first-party document exception included: that exception
is added only when some network filter converts.

```rust
#[test]
fn a_domain_that_isnt_a_domain_skips_its_filter() {
    let rules = joined(convert(&["||ads.example^$domain=a\u{FFFD}.com"]));
    assert!(rules.is_empty(), "the filter is skipped: {rules:?}");
}
```

The skip is of that one filter only. A good filter beside it converts as it
does alone, so this fails if the bad line stops the rest of its list from
converting.

```rust
#[test]
fn the_filters_beside_it_still_convert() {
    let with_bad = ours(&["||ads.example^$domain=a\u{FFFD}.com\n||ads.example^\nnews.example##.ad"]);
    assert_eq!(with_bad, ours(&["||ads.example^\nnews.example##.ad"]));
    assert_eq!(with_bad.as_array().map(Vec::len), Some(3), "two rules and the document exception: {with_bad}");
}
```

## A filter left with no scheme

A second crash, found in review, which Brave's converter has too.
`|ws://` sets the WebSocket bit, which is both a scheme and a content type,
and clears HTTP and HTTPS; `$~websocket` then clears the WebSocket bit as a
type, leaving the filter no scheme at all. Brave's `url_filter` reaches its
`unreachable!` there. Such a filter matches nothing, so ours must skip it.

This fails if any of these lines panics, or converts to any rule.

```rust
#[test]
fn a_filter_with_no_scheme_is_skipped_not_a_panic() {
    for filter in ["|ws://$~websocket", "|ws://*$~websocket", "@@|ws://$~websocket", "|ws://$~websocket,image"] {
        let rules = joined(convert(&[filter]));
        assert!(rules.is_empty(), "{filter} is skipped: {rules:?}");
    }
}
```

The filters beside one still convert, so this fails if the skip stops its
list.

```rust
#[test]
fn the_filters_beside_a_filter_with_no_scheme_still_convert() {
    assert_eq!(ours(&["|ws://$~websocket\n||ads.example^"]), ours(&["||ads.example^"]));
}
```

## A filter that is only its anchors

A filter whose pattern is nothing but its anchors (`||`, `||$third-party`,
`|$script`) leaves the right anchor's `|` and the left anchor's at the same
place. The parser takes a trailing `|` as a right anchor only when it
comes after the pattern's start; were it taken here too, the pattern's end
would come before its start and the slice would panic: one malformed line
in a downloaded list would crash the conversion, which is a reason the
converter was taken in (D110). Brave reads each as a filter for any
address, and so does ours. This fails if any of them panics, or converts
to other rules than Brave's.

```rust
#[test]
fn a_filter_of_only_anchors_converts_as_brave_does() {
    let any_host = r#"{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?"TAIL}}"#;
    for (filter, rule) in [
        ("||", any_host.replace("TAIL", "")),
        ("||$third-party", any_host.replace("TAIL", r#","load-type":["third-party"]"#)),
        (
            "|$script",
            r#"{"action":{"type":"block"},"trigger":{"url-filter":"^https?://","resource-type":["script"]}}"#.to_string(),
        ),
    ] {
        same_as_brave(&[filter], &format!("[{rule},{FP_DOCUMENTS}]"));
    }
}
```

## Filters that can match nothing

A filter can contradict itself: `$third-party,~third-party` applies to
neither party, and negating every type a request can have leaves it none.
Brave's engine never matches such a filter, but its converter writes a rule
for it, and in WebKit's rules an empty `load-type` or `resource-type` means
every one, so the rule blocks every load its pattern matches. Ours skips
them (D119), a known difference from Brave. (A filter left with no scheme,
above, is the third kind.)

This fails if any of these converts to any rule.

```rust
#[test]
fn a_filter_that_can_match_nothing_is_skipped() {
    let filters = [
        "||x^$third-party,~third-party",
        "||x^$1p,3p",
        "@@||x^$first-party,~first-party",
        "||x^$~image,~media,~object,~other,~ping,~script,~stylesheet,~subdocument,~websocket,~xhr,~font",
        "||x^$image,~image",
    ];
    let converted: Vec<&str> = filters.into_iter().filter(|f| !joined(convert(&[f])).is_empty()).collect();
    assert!(converted.is_empty(), "these should be skipped but convert: {converted:?}");
}
```

A filter that names only the top-level document still matches something,
so it isn't one of these: it converts, as the next section says.

## Types Brave writes no name for

Brave's converter writes no type for `$ping` (`$beacon`), `$other`,
`$websocket` and `$object`: it drops them beside other types, and refuses a
filter with only those. WebKit names all but `$object` (WebKitGTK 2.52.6
and Safari 16.0's `readResourceType`): `$ping` is its `other` (Other, Ping
and CSP reports; a `sendBeacon` is typed Other in both, the audit's L2),
and so is `$other`, and `$websocket` is its `websocket`. `$xmlhttprequest`
(`$xhr`) is its `fetch` (an XHR or a `fetch()`, typed Fetch in both),
where Brave writes `raw` (Fetch, WebSocket, Other and Ping together), too
broad: the rename runs through all of Brave's rules, so `expected` makes it
to the reference.
Ours writes those names, and so a negated type's "every other type"
(`$~stylesheet`) includes them too, but for `other` beside a negated
`$ping` or `$other`: WebKit's `other` is both, so it can't be one without
the other, and a rule for it would block what the filter leaves alone
(EasyPrivacy's `||yandex.*/clck/$~ping` would block the pings), so the
type list leaves it out (D134: a filter is never widened). `$~document` is every type but the
page itself (Brave refuses it): its types written out, WebKit's
`svg-document` (an SVG file loaded as a resource, as by `<use href>`) and
frames among them
(WebKit's `document`, for frames from other sites, as for any filter for
frames), since a rule with no `resource-type` would be for the page too.
Beside a type it names (`$image,~document`), `$~document` takes nothing
more: the filter is for that type, and `svg-document` would widen it.
So it is for any negated type: with a type named, the filter is for the
types named less the negated ones (`$image,~script` is images), as Adblock
Plus and uBlock Origin read it, where Brave widens it to every type but
the negated one. A filter left with only `$object`, or with `$ping` or
`$other` beside the other negated, has no type WebKit can write, and is
refused. This fails if any of these gives other rules than shown, or if
the last three convert.

```rust
fn typed(url: &str, types: &str) -> String {
    format!(r#"{{"action":{{"type":"block"}},"trigger":{{"url-filter":"{url}","resource-type":[{types}]}}}}"#)
}

fn frames_3p(url: &str) -> String {
    format!(r#"{{"action":{{"type":"block"}},"trigger":{{"url-filter":"{url}","resource-type":["document"],"load-type":["third-party"]}}}}"#)
}

#[test]
fn types_brave_writes_no_name_for() {
    let ads = r"^[^:]+:(//)?([^/]+\\.)?ads\\.example";
    for (filter, rules) in [
        ("||ads.example^$ping", vec![typed(ads, r#""other""#)]),
        ("||ads.example^$beacon", vec![typed(ads, r#""other""#)]),
        ("||ads.example^$ping,image", vec![typed(ads, r#""image","other""#)]),
        ("||ads.example^$xhr", vec![typed(ads, r#""fetch""#)]),
        ("||ads.example^$xmlhttprequest,script", vec![typed(ads, r#""fetch","script""#)]),
        ("||ads.example^$websocket", vec![typed(ads, r#""websocket""#)]),
        ("||ads.example^$websocket,script", vec![typed(ads, r#""script","websocket""#)]),
        ("-ad-manager/$~stylesheet", vec![typed("-ad-manager/", r#""fetch","font","image","media","other","script","websocket""#), frames_3p("-ad-manager/")]),
        ("-banner-$~script,~image", vec![typed("-banner-", r#""fetch","font","media","other","style-sheet","websocket""#), frames_3p("-banner-")]),
        ("||ads.example^$image,~script", vec![typed(ads, r#""image""#)]),
        ("||ads.example^$script,~ping", vec![typed(ads, r#""script""#)]),
        ("||ads.example^$script,font,~font", vec![typed(ads, r#""script""#)]),
        ("||ads.example^$~websocket", vec![typed(ads, r#""fetch","font","image","media","other","script","style-sheet""#), frames_3p(ads)]),
        ("||ads.example^$other", vec![typed(ads, r#""other""#)]),
        ("||ads.example^$other,image", vec![typed(ads, r#""image","other""#)]),
        ("||ads.example^$~ping", vec![typed(ads, r#""fetch","font","image","media","script","style-sheet","websocket""#), frames_3p(ads)]),
        ("||ads.example^$~other", vec![typed(ads, r#""fetch","font","image","media","script","style-sheet","websocket""#), frames_3p(ads)]),
        ("||ads.example^$~beacon,image", vec![typed(ads, r#""image""#)]),
        ("||ads.example^$~ping,~other", vec![typed(ads, r#""fetch","font","image","media","script","style-sheet","websocket""#), frames_3p(ads)]),
        ("/webtracking/*$~document,~subdocument", vec![typed("/webtracking/", r#""fetch","font","image","media","other","script","style-sheet","svg-document","websocket""#)]),
        ("||ads.example^$~document", vec![typed(ads, r#""fetch","font","image","media","other","script","style-sheet","svg-document","websocket""#), frames_3p(ads)]),
        ("||ads.example^$image,~document", vec![typed(ads, r#""image""#)]),
        ("||ads.example^$~doc,script,font", vec![typed(ads, r#""font","script""#)]),
        (
            "||ads.example^$~doc,third-party",
            vec![format!(r#"{{"action":{{"type":"block"}},"trigger":{{"url-filter":"{ads}","resource-type":["document","fetch","font","image","media","other","script","style-sheet","svg-document","websocket"],"load-type":["third-party"]}}}}"#)],
        ),
    ] {
        let rules: Value = serde_json::from_str(&format!("[{},{FP_DOCUMENTS}]", rules.join(","))).expect("JSON");
        assert_eq!(ours(&[filter]), normalized(rules), "rules for {filter}");
    }
    for filter in ["||ads.example^$ping,~other", "||ads.example^$other,~beacon", "||ads.example^$object,~image"] {
        assert_eq!(ours(&[filter]), serde_json::json!([]), "{filter} is refused");
    }
}
```

## A filter for the page itself

`$document` means the page itself: `||host^$document` keeps the user off
that site (EasyList's scam and pop-under sites, 565 such blocks today).
Brave writes it with an empty type list, which in WebKit means every type,
so it blocks everything the site loads except the page, and the
first-party document exception at the end undoes it for the page. Ours
writes it for documents, `"resource-type":["document"]`, placed after that
exception, so that the page itself is blocked: while untrusted, opening a
listed site shows WebKit's blocked page (D156), a known difference from
Brave.

Probed with WebKitGTK 2.52.6's own compiler and a web view (T2 of M5, a
rule for one path, served locally): `"resource-type":[]` alone blocked an
image and the page; followed by the first-party document exception, it
blocked the image and not the page (Brave's conversion); a
`["document"]` block after the exception blocked the page ("The URL was
blocked by a content blocker", no request reached the server) and not an
image at the same address; the same block before the exception blocked
nothing. So the place is what makes it work.

This fails if a `$document` filter gives an empty type list (every load
but the page), a type other than `document`, or a rule anywhere but after
the first-party document exception (which would undo it).

```rust
#[test]
fn a_document_filter_blocks_the_page_itself() {
    same_as_brave(
        &["||ads.example^$document"],
        &format!(r#"[{FP_DOCUMENTS},{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","resource-type":["document"]}}}}]"#),
    );
}
```

The same holds with the option's other spelling and with the options that
only narrow it: `$doc`; `$document,~third-party` (kept as
`"load-type":["first-party"]`); and `$document,domain=x.com` (kept as
`"if-domain":["*x.com"]`). What WebKit then blocks with these narrowed
forms is not probed: it judges party and site against the page being
loaded, so the first probably blocks the page wherever the user comes
from, and the second probably only a page on x.com itself. This test checks
the rules written, not what WebKit does with them. Each
is converted on its own. This fails if any of them isn't a page block
(written for documents and placed after the first-party document
exception), or if its party or sites are lost.

```rust
#[test]
fn a_narrowed_document_filter_still_blocks_the_page() {
    let block = |extra: &str| {
        format!(r#"[{FP_DOCUMENTS},{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example"{extra}}}}}]"#)
    };
    let doc = r#","resource-type":["document"]"#;
    for (filter, rules) in [
        ("||ads.example^$doc", block(doc)),
        ("||ads.example^$document,~third-party", block(&format!(r#"{doc},"load-type":["first-party"]"#))),
        ("||ads.example^$document,domain=x.com", block(&format!(r#","if-domain":["*x.com"]{doc}"#))),
    ] {
        same_as_brave(&[filter], &rules);
    }
}
```

Among other filters it still comes after the exception: blocking network
rules, the exceptions, the first-party document exception, then the page
blocks, in list order, all in the blocking list, with element hiding in
the hiding list after it. This fails if a page block is written in list
order among the other blocks, or if the other rules move.

```rust
#[test]
fn page_blocks_come_after_the_document_exception() {
    let block = |host: &str, types: &str| {
        format!(r#"{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?{host}\\.example"{types}}}}}"#)
    };
    let doc = r#","resource-type":["document"]"#;
    let rules = format!(
        r#"[{},{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?c\\.example"}}}},{FP_DOCUMENTS},{},{},{{"action":{{"type":"css-display-none","selector":".ad"}},"trigger":{{"url-filter":".*"}}}}]"#,
        block("b", ""),
        block("a", doc),
        block("d", doc),
    );
    assert_eq!(
        ours(&["||a.example^$document\n||b.example^\n##.ad\n@@||c.example^\n||d.example^$document"]),
        expected(&rules),
    );
}
```

A `$document` exception (`@@`; EasyList has one today,
`@@||optout.networkadvertising.org^$document`) is the same kind of filter
and is written the same way, for documents, after the first-party document
exception and after the page blocks, so that it undoes a page block of its
own site, as an exception undoes the blocks before it. (This placement is
the test writer's reading of D156 and of the rule that exceptions follow
what they undo; D156 itself names only the blocks.) It also means its
page: the blocks of everything the page loads are off, so it has a second
rule, for every load whose top page is on its site (`on_its_pages`),
among the other exceptions, before the blocks marked `$important`, which
no exception undoes, and before the page blocks, so that it is its rule
for the page's own load that undoes those. This fails if the exception
gives an empty type list, which in WebKit would undo every rule for every
load from its site, is placed before the page block it undoes, or loses
its rule for its pages' loads.

```rust
#[test]
fn a_document_exception_undoes_a_page_block() {
    let rule = |typ: &str| {
        format!(r#"{{"action":{{"type":"{typ}"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","resource-type":["document"]}}}}"#)
    };
    let pages = format!(r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":".*","if-top-url":{}}}}}"#, top("ads.example"));
    same_as_brave(
        &["@@||ads.example^$document\n||ads.example^$document"],
        &format!("[{pages},{FP_DOCUMENTS},{},{}]", rule("block"), rule("ignore-previous-rules")),
    );
}
```

Every exception that names documents goes there too, so that it undoes
the page blocks before it (Q5, ruled 2026-11-19: an exception goes after
what it undoes): one for documents and frames (`$document,subdocument`,
three in today's EasyList), for documents and another type
(`$document,script`), or for every type (`$all`). Each is written for
documents too, from any party, as a page exception is: it isn't split as a
filter for frames is, since its document is the page. (A block for
documents and another type is left as Brave writes it, D156.) Each has
its rule for every load of its pages too, among the other exceptions
(`on_its_pages`), and both go in the hiding list as well, after the
hiding, which they undo on their pages, as a page exception does: there
its rule for its page's own load is for documents only, since the hiding
is undone on the page, not on every page that loads its other types. This
fails if any of them comes before a page block, loses the document type
or its other types in the blocking list, keeps them in the hiding list, is
split, or is missing from either list.

```rust
#[test]
fn every_exception_naming_documents_comes_after_the_page_blocks() {
    let rule = |typ: &str, host: &str, types: &str| {
        format!(r#"{{"action":{{"type":"{typ}"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?{host}\\.example"{types}}}}}"#)
    };
    let pages = |host: &str| {
        format!(r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":".*","if-top-url":{}}}}}"#, top(&format!("{host}.example")))
    };
    let doc = r#","resource-type":["document"]"#;
    let exceptions = [
        rule("ignore-previous-rules", "a", doc),
        rule("ignore-previous-rules", "b", r#","resource-type":["document","script"]"#),
        rule("ignore-previous-rules", "c", ""),
    ];
    let hiding = [
        rule("ignore-previous-rules", "a", doc),
        rule("ignore-previous-rules", "b", doc),
        rule("ignore-previous-rules", "c", doc),
    ];
    let rules = format!(
        r#"[{},{},{},{FP_DOCUMENTS},{},{},{},{},{},{},{{"action":{{"type":"css-display-none","selector":".ad"}},"trigger":{{"url-filter":".*"}}}},{},{},{},{},{},{}]"#,
        pages("a"),
        pages("b"),
        pages("c"),
        rule("block", "a", doc),
        rule("block", "b", doc),
        rule("block", "c", doc),
        exceptions[0],
        exceptions[1],
        exceptions[2],
        hiding[0],
        pages("a"),
        hiding[1],
        pages("b"),
        hiding[2],
        pages("c"),
    );
    assert_eq!(
        ours(&["@@||a.example^$document,subdocument\n@@||b.example^$document,script\n@@||c.example^$all\n||a.example^$document\n||b.example^$document\n||c.example^$document\n##.ad"]),
        expected(&rules),
    );
}
```

In the hiding list, an exception naming documents and another type has
its document rule only: `@@||b.example^$document,script` undoes the hiding
on b.example's pages, and a script exception there would undo the hiding
of every page that loads a script from b.example. Its rule for its page's
own load and its rule for every load of its pages are there; nothing for
scripts is, though the blocking list keeps its script exception. This
fails if the hiding list has a rule of the exception for another type, or
lacks its document rule.

```rust
#[test]
fn the_hiding_list_has_only_an_exceptions_document_rule() {
    let lists = convert(&["@@||b.example^$document,script", "##.ad"]);
    let own = |r: &&CbRule| r.action.typ == CbType::IgnorePreviousRules && r.trigger.url_filter != ".*";
    let types = |rules: &[CbRule]| -> Vec<Option<BTreeSet<CbResourceType>>> {
        rules.iter().filter(own).map(|r| r.trigger.resource_type.clone()).collect()
    };
    assert_eq!(types(&lists.hiding), vec![Some(BTreeSet::from([CbResourceType::Document]))], "the hiding list: {:?}", lists.hiding);
    assert!(lists.hiding.iter().any(|r| r.trigger.url_filter == ".*" && r.trigger.if_top_url.is_some()), "the hiding list lacks the rule for every load of its pages: {:?}", lists.hiding);
    assert!(
        types(&lists.blocking).contains(&Some(BTreeSet::from([CbResourceType::Document, CbResourceType::Script]))),
        "the blocking list keeps the exception's script type: {:?}",
        lists.blocking
    );
}
```

## A filter for pop-ups

`$popup` means a pop-up: `||host^$popup` keeps a page from opening a
window at that address with `window.open` (EasyList has 2,977 such filters
today; a link opening a new window, `target=_blank`, isn't one WebKit's
type stops). Brave's
engine refuses the option, and so did ours; WebKit has a type for it,
`"popup"`, so ours now writes the filter as written, for pop-ups (Q6, a
known difference from Brave). Probed with WebKitGTK 2.52 (Q6's probe): a
`["popup"]` block stopped a `window.open` pop-up to its address before
WebKit asked for a window, and left a direct visit to the same address
alone. A pop-up block goes with the other blocks: the first-party document
exception is for documents only, so it can't undo it. This fails if
`$popup` is refused, written for other types too, or placed after that
exception.

```rust
#[test]
fn a_popup_filter_blocks_the_popup() {
    let block = |extra: &str| {
        format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","resource-type":["popup"]{extra}}}}},{FP_DOCUMENTS}]"#)
    };
    for (filter, rules) in [
        ("||ads.example^$popup", block("")),
        ("||ads.example^$popup,third-party", block(r#","load-type":["third-party"]"#)),
    ] {
        assert_eq!(ours(&[filter]), expected(&rules), "rules for {filter}");
    }
}
```

`$document,popup` (seven such filters in EasyList today, for scam sites)
means both: the page, as D156 writes `$document`, and a pop-up. Brave's
engine refuses it, as it refuses `$popup`. Ours writes one rule for both
types, `["document","popup"]`, placed with the page blocks, after the
first-party document exception, which would otherwise undo it for the
page. It isn't split as a filter for frames is: its document is the page,
from any party. This fails if it is refused, split, written without either
type, or placed before that exception.

```rust
#[test]
fn a_document_popup_filter_blocks_the_page_and_the_popup() {
    let rules = format!(
        r#"[{FP_DOCUMENTS},{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","resource-type":["document","popup"]}}}}]"#
    );
    assert_eq!(ours(&["||ads.example^$document,popup"]), expected(&rules));
}
```

A `$popup` exception (`@@`; EasyList has 42 today, such as
`@@||accounts.google.com^$popup`) is written for pop-ups too, and goes
where it undoes every pop-up block: after the page blocks, since a
`$document,popup` block is one of them (Q5: an exception goes after what
it undoes). It is for pop-ups only, so it undoes nothing for any other
load: after a `$document,popup` block, the window opens and its page is
still blocked by the document half, as the list says. Among other
filters: the `$popup` block, the first-party document exception, the `$document,popup` page block, then the exception. This fails
if the exception is refused, written for other types, or placed before
either block.

```rust
#[test]
fn a_popup_exception_comes_after_every_popup_block() {
    let rule = |typ: &str, types: &str| {
        format!(r#"{{"action":{{"type":"{typ}"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","resource-type":[{types}]}}}}"#)
    };
    let rules = format!(
        "[{},{FP_DOCUMENTS},{},{}]",
        rule("block", r#""popup""#),
        rule("block", r#""document","popup""#),
        rule("ignore-previous-rules", r#""popup""#),
    );
    assert_eq!(
        ours(&["@@||ads.example^$popup\n||ads.example^$popup\n||ads.example^$document,popup"]),
        expected(&rules),
    );
}
```

A `$popup` filter for frames too (EasyList's `/earn.php?z=$popup,subdocument`)
is split as any filter for frames among other types is: a rule for the
pop-up, from any party, and one for frames from third parties only. A
negated `$~popup` means nothing (a pop-up is never one of the types a
negated type implies) and refuses the filter. This
fails if the frame rule loses its party, or if `$~popup` converts.

```rust
#[test]
fn a_popup_filter_for_frames_splits_and_a_negated_popup_is_refused() {
    let rules = format!(
        r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"/earn\\.php\\?z=","resource-type":["popup"]}}}},{{"action":{{"type":"block"}},"trigger":{{"url-filter":"/earn\\.php\\?z=","resource-type":["document"],"load-type":["third-party"]}}}},{FP_DOCUMENTS}]"#
    );
    assert_eq!(ours(&["/earn.php?z=$popup,subdocument"]), expected(&rules));
    assert_eq!(ours(&["||ads.example^$~popup"]), serde_json::json!([]));
}
```

### A pop-up filter's sites are the opener's

`$popup,domain=news.example` means pop-ups opened from a page on
news.example (or a subdomain). WebKit's `if-domain` and `unless-domain`
match a `scheme://name` written anywhere in the top page's address, its
query and fragment included, not only its host: written so, the filter
would also block a pop-up from any page whose address names news.example
(say, `?to=http://news.example/`), an exception would undo too much, and a
`~` name would narrow the block (Q6's reviews, reproduced; the first-party
document exception makes no difference). WebKit's top-page condition matches only the opener (Q6's
second probe, WebKitGTK 2.52, with the exception present: `if-top-url`
naming the opener blocked and naming only the target didn't;
`unless-top-url` the reverse; an exception with `if-top-url` undid only
for the opener). So ours writes a pop-up rule's sites as `if-top-url`
(names as written) or `unless-top-url` (negated names): for each name two
expressions over the top page's address, the host being the name or a
subdomain, followed by a port, path, query or fragment, or by the end
(WebKit's expressions have no `|`, and refused the one-expression form
`([:/?#]|$)`). `top` writes them for a name. This fails if a pop-up rule
keeps `if-domain` or `unless-domain`, if its names don't become these
expressions, or if the filter's party is lost.

```rust
fn top(name: &str) -> String {
    let host = name.replace('.', r"\\.");
    let start = format!(r"^(blob:)?[a-z][a-z0-9+.-]*://([^/?#]*@)?([^/:?#@]*\\.)?{host}\\.?(:[0-9]*)?");
    format!(r#"["{start}[/?#]","{start}$"]"#)
}

fn popup_rule(typ: &str, extra: &str) -> String {
    format!(r#"{{"action":{{"type":"{typ}"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","resource-type":["popup"]{extra}}}}}"#)
}

#[test]
fn a_popup_filters_sites_are_the_openers() {
    let news = top("news.example");
    let blog = top("blog.example");
    let both = format!("{},{}", &news[..news.len() - 1], &blog[1..]);
    for (filter, rules) in [
        ("||ads.example^$popup,domain=news.example", format!(r#"[{},{FP_DOCUMENTS}]"#, popup_rule("block", &format!(r#","if-top-url":{news}"#)))),
        ("||ads.example^$popup,domain=News.Example|blog.example", format!(r#"[{},{FP_DOCUMENTS}]"#, popup_rule("block", &format!(r#","if-top-url":{both}"#)))),
        ("||ads.example^$popup,domain=~news.example", format!(r#"[{},{FP_DOCUMENTS}]"#, popup_rule("block", &format!(r#","unless-top-url":{news}"#)))),
        ("||ads.example^$popup,third-party,domain=news.example", format!(r#"[{},{FP_DOCUMENTS}]"#, popup_rule("block", &format!(r#","if-top-url":{news},"load-type":["third-party"]"#)))),
        ("||ads.example^$popup,domain=bücher.example", format!(r#"[{},{FP_DOCUMENTS}]"#, popup_rule("block", &format!(r#","if-top-url":{}"#, top("xn--bcher-kva.example"))))),
        ("@@||ads.example^$popup,domain=news.example", format!(r#"[{FP_DOCUMENTS},{}]"#, popup_rule("ignore-previous-rules", &format!(r#","if-top-url":{news}"#)))),
    ] {
        assert_eq!(ours(&[filter]), expected(&rules), "rules for {filter}");
    }
}
```

A filter for pop-ups and other types with sites is one rule: every rule's
sites are the top page's now (Q46, "A filter's sites are the top page's
host", below), so the pop-up's opener and the other types' page are the
same condition, and `$document,popup,domain=x` is one page block for both
types, after the first-party document exception. Names that can't be a
host are as for any filter (D120, D134): an "only on" name WebKit can't
read refuses the filter, an exception name is dropped. An entity
(`google.*`, any suffix) is written as one too ("A site under any
suffix", below). Names of both kinds together refuse it, as for any filter: WebKit refuses
`if-top-url` with `unless-top-url` too. This fails if any of these is
split, keeps `if-domain`, or converts where it shouldn't.

```rust
#[test]
fn a_popup_filter_with_other_types_is_one_rule() {
    let x = top("x.example");
    let rule = |types: &str| {
        format!(r#"{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","if-top-url":{x},"resource-type":[{types}]}}}}"#)
    };
    let rules = format!(r#"[{},{FP_DOCUMENTS}]"#, rule(r#""popup","script""#));
    assert_eq!(ours(&["||ads.example^$popup,script,domain=x.example"]), expected(&rules));
    let rules = format!(r#"[{FP_DOCUMENTS},{}]"#, rule(r#""document","popup""#));
    assert_eq!(ours(&["||ads.example^$document,popup,domain=x.example"]), expected(&rules));
    let rules = format!(r#"[{},{FP_DOCUMENTS}]"#, popup_rule("block", &format!(r#","if-top-url":{}"#, entity("google"))));
    assert_eq!(ours(&["||ads.example^$popup,domain=google.*"]), expected(&rules));
    for filter in [
        "||ads.example^$popup,domain=a.example|~b.a.example",
        "||ads.example^$popup,domain=a^b.example",
    ] {
        assert_eq!(ours(&[filter]), serde_json::json!([]), "rules for {filter}");
    }
    let rules = format!(r#"[{},{FP_DOCUMENTS}]"#, popup_rule("block", &format!(r#","if-top-url":{x}"#)));
    assert_eq!(ours(&["||ads.example^$popup,domain=x.example|~a^b"]), expected(&rules));
}
```

## A filter's sites are the top page's host

A filter's sites (`$domain=news.example`, `news.example##.ad`, and their
`~` exceptions) mean, in the list's syntax, the page the filter is on: a
request is judged by the page it is made from, a hiding filter by the
page it hides on, and a site includes its subdomains ("`example.com##.ad`
already applies on `news.example.com`", Adblock Plus's guide). Brave
writes them as `if-domain` and `unless-domain`, and WebKit reads those as
expressions over the top page's address that match a `scheme://name`
written anywhere in it, its query and fragment included (Q46; WebKitGTK
2.52.6's `getDomainList` writes `[a-z][a-z+.-]*:\/\/([^/]*\.)*name[:/]`
with no anchor). So a page whose own address named another site
(`?to=http://b.test/`, `#http://b.test/`, or after `history.replaceState`)
got that site's `$domain=` blocks and its exceptions, and escaped its `~`
blocks (reproduced in Q6's reviews, and again here: the
`blocklists-sites` scenario). Ours writes every rule's sites as the
anchored condition the pop-up rules use (Q6 round 2): `if-top-url` for the
names as written and `unless-top-url` for the `~` names, two expressions
per name (`top`). A hiding filter's names are written for subdomains too,
as the list means them (Brave wrote `if-domain` without the `*`, the exact
host only). Which page that is, is WebKit's top page for every type, as
`if-domain` was: for a request a frame makes, the list means the frame's
page, and WebKit's frame condition (`if-frame-url`) would match it for a
frame from another site, but not for a frame a page writes itself
(`about:blank`, where list engines judge by the page; probed, WebKitGTK
2.52.6), nor for a frame's own load or a hiding rule (it reads the frame's
previous page there), and macOS 13's WebKit has no `unless-frame-url`. So
a frame's request is judged by the top page, a known difference from the
list WebKit can't avoid. An "only on" name that can't be a host (the
empty name of `$domain=` or `$domain=a.com|`) is dropped, since WebKit's
reading matched nothing for it; with none left the filter is refused
(`SiteNotHost`). Among the exceptions an empty name is dropped (WebKit's
reading excepted nothing for it). An entity (`google.*`) is a site under
any suffix, written as such ("A site under any suffix", below), as names
as written and as exceptions. This fails if any of these gives other rules
than shown, or keeps `if-domain` or `unless-domain`.

```rust
#[test]
fn a_filters_sites_are_the_top_pages_host() {
    let block = |cond: &str| {
        format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example"{cond}}}}},{FP_DOCUMENTS}]"#)
    };
    let hide = |cond: &str| format!(r#"[{{"action":{{"type":"css-display-none","selector":".ad"}},"trigger":{{"url-filter":".*"{cond}}}}}]"#);
    let news = top("news.example");
    let both = format!("{},{}", &news[..news.len() - 1], &top("blog.example")[1..]);
    for (filter, rules) in [
        ("||ads.example^$domain=news.example", block(&format!(r#","if-top-url":{news}"#))),
        ("||ads.example^$domain=news.example|blog.example", block(&format!(r#","if-top-url":{both}"#))),
        ("||ads.example^$domain=~news.example", block(&format!(r#","unless-top-url":{news}"#))),
        (
            "||ads.example^$domain=news.example|google.*",
            block(&format!(r#","if-top-url":{},{}"#, &news[..news.len() - 1], &entity("google")[1..])),
        ),
        ("||ads.example^$domain=news.example|", block(&format!(r#","if-top-url":{news}"#))),
        ("||ads.example^$domain=~news.example|~", block(&format!(r#","unless-top-url":{news}"#))),
        ("news.example##.ad", hide(&format!(r#","if-top-url":{news}"#))),
        ("news.example,blog.example##.ad", hide(&format!(r#","if-top-url":{both}"#))),
        ("~news.example##.ad", hide(&format!(r#","unless-top-url":{news}"#))),
        ("news.example#@#.ad", "[]".to_string()),
        ("||ads.example^$domain=", "[]".to_string()),
        ("||ads.example^$domain=google.*", block(&format!(r#","if-top-url":{}"#, entity("google")))),
        ("||ads.example^$domain=~google.*", block(&format!(r#","unless-top-url":{}"#, entity("google")))),
        ("google.*##.ad", hide(&format!(r#","if-top-url":{}"#, entity("google")))),
        ("~google.*##.ad", hide(&format!(r#","unless-top-url":{}"#, entity("google")))),
        ("news.example,google.*##.ad", hide(&format!(r#","if-top-url":{},{}"#, &news[..news.len() - 1], &entity("google")[1..]))),
    ] {
        let rules: Value = serde_json::from_str(&rules).expect("JSON");
        assert_eq!(ours(&[filter]), normalized(rules), "rules for {filter}");
    }
}
```

An exception names its sites the same way, so it undoes a block only on
the pages it names, wherever their address names another; and a filter's
names of both kinds (`$domain=a.com|~b.a.com`: on a.com but not on its
b subdomain) are still refused, as WebKit takes one condition per trigger
and its expressions can't subtract a name (none of today's lists has
one). This fails if the exception keeps `if-domain`, or if a filter with
names of both kinds converts.

```rust
#[test]
fn an_exceptions_sites_are_the_top_pages_host_and_both_kinds_are_refused() {
    let news = top("news.example");
    let rules = format!(
        r#"[{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?cdn\\.example","if-top-url":{news},"resource-type":["script"]}}}},{FP_DOCUMENTS}]"#
    );
    assert_eq!(ours(&["@@||cdn.example^$script,domain=news.example"]), normalized(serde_json::from_str(&rules).expect("JSON")));
    for filter in ["||ads.example^$domain=a.example|~b.a.example", "a.example,~b.a.example##.ad"] {
        assert_eq!(ours(&[filter]), serde_json::json!([]), "rules for {filter}");
    }
}
```

### What the expressions match

The expressions `top_sites` writes are checked here by what they match,
not by their shape: each is run against a table of top-page addresses by
a small matcher of the regular-expression subset they use (written here,
apart from WebKit and from the converter), and the answer is compared with
the page's site as the `url` crate parses the address. A page is on a
site if its host, less a trailing dot, is the name or ends in `.` and the
name; a `blob:` page's site is that of the origin inside it (the page that
made it). The table holds the addresses the reviews probed with WebKitGTK
2.52.6 (Q6, Q46, M5's second review): a user part (`u@a.test`,
`u:p@sub.a.test:81`, and `x.a.test:pw@b.test` and `a.test:1@b.test`,
which are b.test's pages), another site's address in the query or the
fragment (as `history.replaceState` writes one too), a port, a trailing
dot, `blob:` pages, and names that only start or end like the name. The
same pages, probed with WebKit (`…/scratchpad/m5lists/r2/pd_top3.py`): the
expressions before this review matched `x.a.test:pw@b.test` and
`a.test:1@b.test` as a.test's, and missed `u@a.test`, `u:p@sub.a.test:81`,
`a.test.` and a `blob:` page made by a.test's page; these match each of the
sixteen as its site, for `if-top-url` and `unless-top-url`. This fails if
an expression matches a page not on its site, or misses one that is.

The matcher: `^` at the start, `$` at the end, literal and escaped
characters, `.`, classes (`[...]`, `[^...]`, with ranges), groups, and
`?`, `*` and `+` after any of them; it answers whether the expression matches the
start of the address (the whole of it with `$`), lowercased, as WebKit's
top-page conditions aren't case sensitive.

```rust
#[derive(Debug)]
enum Atom {
    Any,
    Char(char),
    Class(bool, Vec<(char, char)>),
    Group(Vec<(Atom, char)>),
}

fn parse_expression(p: &[char], i: &mut usize) -> Vec<(Atom, char)> {
    let mut seq = vec![];
    while *i < p.len() && p[*i] != ')' {
        let atom = match p[*i] {
            '\\' => {
                *i += 1;
                Atom::Char(p[*i])
            }
            '(' => {
                *i += 1;
                let inner = parse_expression(p, i);
                Atom::Group(inner)
            }
            '[' => {
                *i += 1;
                let negated = p[*i] == '^';
                if negated {
                    *i += 1;
                }
                let mut ranges = vec![];
                while p[*i] != ']' {
                    let lo = if p[*i] == '\\' {
                        *i += 1;
                        p[*i]
                    } else {
                        p[*i]
                    };
                    if p[*i + 1] == '-' && p[*i + 2] != ']' {
                        ranges.push((lo, p[*i + 2]));
                        *i += 3;
                    } else {
                        ranges.push((lo, lo));
                        *i += 1;
                    }
                }
                Atom::Class(negated, ranges)
            }
            '.' => Atom::Any,
            c => Atom::Char(c),
        };
        *i += 1;
        let rep = match p.get(*i) {
            Some(&q) if q == '?' || q == '*' || q == '+' => {
                *i += 1;
                q
            }
            _ => '1',
        };
        seq.push((atom, rep));
    }
    seq
}

fn match_atom(atom: &Atom, s: &[char], at: usize, k: &dyn Fn(usize) -> bool) -> bool {
    match atom {
        Atom::Any => at < s.len() && k(at + 1),
        Atom::Char(c) => s.get(at) == Some(c) && k(at + 1),
        Atom::Class(negated, ranges) => {
            s.get(at).is_some_and(|c| ranges.iter().any(|&(lo, hi)| lo <= *c && *c <= hi) != *negated) && k(at + 1)
        }
        Atom::Group(seq) => match_seq(seq, s, at, k),
    }
}

fn match_seq(seq: &[(Atom, char)], s: &[char], at: usize, k: &dyn Fn(usize) -> bool) -> bool {
    let Some(((atom, rep), rest)) = seq.split_first() else { return k(at) };
    let then = |j: usize| match_seq(rest, s, j, k);
    match rep {
        '?' => match_atom(atom, s, at, &then) || then(at),
        '*' => {
            fn star(atom: &Atom, s: &[char], at: usize, then: &dyn Fn(usize) -> bool) -> bool {
                match_atom(atom, s, at, &|j| j > at && star(atom, s, j, then)) || then(at)
            }
            star(atom, s, at, &then)
        }
        '+' => {
            fn plus(atom: &Atom, s: &[char], at: usize, then: &dyn Fn(usize) -> bool) -> bool {
                match_atom(atom, s, at, &|j| then(j) || (j > at && plus(atom, s, j, then)))
            }
            plus(atom, s, at, &then)
        }
        _ => match_atom(atom, s, at, &then),
    }
}

fn matches_top(expression: &str, address: &str) -> bool {
    let p: Vec<char> = expression.strip_prefix('^').expect("anchored at the start").chars().collect();
    let (p, to_end) = match p.split_last() {
        Some((&'$', rest)) if rest.last() != Some(&'\\') => (rest.to_vec(), true),
        _ => (p, false),
    };
    let mut i = 0;
    let seq = parse_expression(&p, &mut i);
    assert_eq!(i, p.len(), "the whole of {expression} is read");
    let s: Vec<char> = address.to_lowercase().chars().collect();
    match_seq(&seq, &s, 0, &|j| !to_end || j == s.len())
}

fn on_site(address: &str, name: &str) -> bool {
    let url = url::Url::parse(address).expect("a valid address");
    let host = match url.origin() {
        url::Origin::Tuple(_, host, _) => host.to_string(),
        url::Origin::Opaque(_) => return false,
    };
    let host = host.strip_suffix('.').unwrap_or(&host);
    host == name || host.ends_with(&format!(".{name}"))
}

const TOP_PAGES: &[&str] = &[
    "http://a.test/",
    "https://a.test",
    "http://sub.a.test:8080/x",
    "http://b.test/",
    "http://x.a.test:pw@b.test/script",
    "http://a.test:1@b.test/",
    "http://a.test@b.test/",
    "http://u@a.test/",
    "http://u:p@sub.a.test:81/x",
    "http://b.test/script?to=http://a.test/",
    "http://b.test/script?v=http://a.test/",
    "http://b.test/script#http://a.test/",
    "http://b.test/?u@a.test/",
    "http://b.test/#@a.test",
    "http://a.test./x",
    "http://a.test.:8080/",
    "blob:http://a.test/0f2c",
    "blob:http://b.test/0f2c",
    "http://a.test.b.test/",
    "http://xa.test/",
    "http://a.testx/",
    "http://A.TEST/",
];

#[test]
fn the_expressions_match_the_top_pages_site() {
    for name in ["a.test", "sub.a.test"] {
        let Ok(Some(expressions)) = top_sites(&Some(vec![format!("*{name}")]), true, &[]) else {
            panic!("{name} gives expressions");
        };
        let wrong: Vec<&str> = TOP_PAGES
            .iter()
            .filter(|page| expressions.iter().any(|e| matches_top(e, page)) != on_site(page, name))
            .copied()
            .collect();
        assert!(wrong.is_empty(), "for {name}, these are matched as its pages and aren't, or the reverse: {wrong:?}");
    }
}
```

The matcher itself is checked on a few expressions, so that a matcher
that matched everything, or nothing, can't pass the test above.

```rust
#[test]
fn the_matcher_reads_the_subset() {
    assert!(matches_top("^a(b)?c$", "ac") && matches_top("^a(b)?c$", "abc") && !matches_top("^a(b)?c$", "abbc"));
    assert!(matches_top("^[^/:]*x", "abcx") && !matches_top("^[^/:]*x", "a/x"));
    assert!(matches_top("^a\\.b", "a.b/c") && !matches_top("^a\\.b", "axb"));
    assert!(matches_top("^[a-c]*$", "abc") && !matches_top("^[a-c]*$", "abd"));
    assert!(matches_top("^a.c$", "abc") && !matches_top("^a.c$", "ac"));
    assert!(matches_top("^ab+c$", "abbc") && !matches_top("^ab+c$", "ac"));
    assert!(matches_url("b+c$", "xabbc") && !matches_url("^b+c", "xabbc"));
}
```

## Full regular expressions

A filter `/regex/` is a regular expression for the address (JavaScript's,
read without regard to case). Brave built without its full-regex feature
refuses them (26 in today's lists, and 4 more for pop-ups); WebKit's
subset has no `|`, no counted repeats (`{n,m}`) and no `\d` or `\w`. Ours
rewrites one into that subset: `\d` and `\w` (and `\D`, `\W`) become
classes, `\/` a `/`, a counted repeat its atom repeated (then `?` for each
optional one, or `+` for no upper bound), and each `|` one expression per
branch (several groups, every combination), so one filter can be several
rules. A group of one branch is written in place, so a branch that ends
the pattern can end with `$` (`\.(php|j$)`). What it can't rewrite it
refuses: lookaround, back references, word boundaries and other escapes,
a repeated group with branches, an anchor not at the start or end, a
class with a range WebKit refuses or that would mean something else (a
`\d` or `\w` at either end: `[a-\d]` would become the reversed `a-0`, and
`[%-\w]` the range `%-a`; a reversed range, `[z-a]`), an empty class
(`[]`, which in JavaScript matches nothing, so `x[]a]` never matches, and
`[^]`, any character), more
than 64 expressions, and a counted repeat over 50 (the nine
`/(https?:\/\/)104\.154\..{100,}/` and the like: probed with WebKitGTK
2.52.6, an unanchored pattern with 40 `.` in a row compiled in 0.03 s, 60
in 2.8 s, 100 in over 90 s, the audit's over 60 s). This fails if any of
these gives other expressions than shown, or converts where it shouldn't.

```rust
#[test]
fn a_full_regular_expression_is_rewritten_into_webkits_subset() {
    for (filter, filters) in [
        (r"/banner[0-9]+\.gif/$image", vec![r"banner[0-9]+\.gif"]),
        (r"/^https?:\/\/[a-z]+\.example\/ad/", vec![r"^https?://[a-z]+\.example/ad"]),
        (r"/^https?:\/\/x\.(a|bc)\//$script", vec![r"^https?://x\.a/", r"^https?://x\.bc/"]),
        (r"/(a|b)-(c|d)/", vec!["a-c", "a-d", "b-c", "b-d"]),
        (r"/(a|b|a)c/", vec!["ac", "bc"]),
        (r"/\/[0-9a-f]{3}\/x\.js/", vec![r"/[0-9a-f][0-9a-f][0-9a-f]/x\.js"]),
        (r"/\d{2,3}x/", vec!["[0-9][0-9][0-9]?x"]),
        (r"/\w{2,}y\W/", vec!["[a-zA-Z0-9_][a-zA-Z0-9_]+y[^a-zA-Z0-9_]"]),
        (r"/z\D{0,}/", vec!["z[^0-9]*"]),
        (r"/\.(php|j$)/$script", vec![r"\.php", r"\.j$"]),
        (r"/(\d){1,3}\./", vec![r"[0-9][0-9]?[0-9]?\."]),
        (r"/(ab){2}(cd)?e/", vec!["abab(cd)?e"]),
        (r"/x(?:y|z)/", vec!["xy", "xz"]),
        (r"/a\-b\?c\*/", vec![r"a-b\?c\*"]),
        (r"/[-a-z_]{2}@[\w.]/", vec!["[-a-z_][-a-z_]@[a-zA-Z0-9_.]"]),
        (r"/[\w-][a-a][!-\/]/", vec!["[a-zA-Z0-9_-][a-a][!-/]"]),
        (r"/AbC*?/", vec!["AbC*"]),
        (r"/^about:blank.*/$popup", vec!["^about:blank.*"]),
    ] {
        let rules = ours(&[filter]);
        let got: Vec<&str> = rules
            .as_array()
            .expect("rules")
            .iter()
            .filter(|r| r["action"]["type"] == "block")
            .filter_map(|r| r["trigger"]["url-filter"].as_str())
            .collect();
        assert_eq!(got, filters, "expressions for {filter}");
    }
    for filter in [
        r"/(https?:\/\/)104\.154\..{100,}/",
        r"/a{51}/",
        r"/a(?=b)/",
        r"/(a)\1/",
        r"/a\bb/",
        r"/\sa/",
        r"/(a|b)*c/",
        r"/a^b/",
        r"/a$b/",
        r"/[\d-x]/",
        r"/[a-\d]x/",
        r"/[%-\w]x/",
        r"/[z-a]x/",
        r"/x[]a]/",
        r"/x[^]a/",
        r"/a{2/",
        r"/(a|b)(c|d)(e|f)(g|h)(i|j)(k|l)(m|n)/",
    ] {
        assert_eq!(ours(&[filter]), serde_json::json!([]), "rules for {filter}");
    }
}
```

What the expressions match is checked against the expression they came
from, on addresses, by the matcher of "What the expressions match"
(extended here with `.`, `+` and a search anywhere in the address, as
WebKit's are read when not anchored), for EasyList's expressions of 20 Nov
2026 with branches, counted repeats and a `$` in a group. The answer for
each address is written by hand from the original. Every converted one
of the lists given is checked too, on addresses sampled from it and from
its expressions, by `tests/blocklists.sh` (`tests/blocklists_regexes.py`,
with the rules the full-list test writes: "The current lists"). This fails
if a rule matches an address its filter doesn't, or misses one it does.

```rust
fn matches_url(expression: &str, address: &str) -> bool {
    let anchored = expression.starts_with('^');
    let body = expression.strip_prefix('^').unwrap_or(expression);
    let p: Vec<char> = body.chars().collect();
    let (p, to_end) = match p.split_last() {
        Some((&'$', rest)) if rest.last() != Some(&'\\') => (rest.to_vec(), true),
        _ => (p, false),
    };
    let mut i = 0;
    let seq = parse_expression(&p, &mut i);
    assert_eq!(i, p.len(), "the whole of {expression} is read");
    let s: Vec<char> = address.to_lowercase().chars().collect();
    let starts = if anchored { 0..1 } else { 0..s.len() + 1 };
    starts.into_iter().any(|at| match_seq(&seq, &s, at, &|j| !to_end || j == s.len()))
}

#[test]
fn a_rewritten_regular_expression_matches_what_it_came_from() {
    for (filter, addresses) in [
        (
            r"/^https?:\/\/[a-z]{10,}\.(cfd|click|xyz)\/\d{6,}\/\d{6,}\/[a-z]$/$media",
            vec![
                ("https://abcdefghij.cfd/123456/1234567/a", true),
                ("http://abcdefghijklm.xyz/1234567/123456/z", true),
                ("https://abcdefghi.cfd/123456/123456/a", false),
                ("https://abcdefghij.top/123456/123456/a", false),
                ("https://abcdefghij.cfd/12345/123456/a", false),
                ("https://abcdefghij.cfd/123456/123456/ab", false),
                ("https://abcdefghij.click/123456/123456/q", true),
            ],
        ),
        (
            r"/^https?:\/\/.*\/[a-z0-9A-Z_]{2,15}\.(php|jx|j$)/$script",
            vec![
                ("https://x.test/ab.php?q", true),
                ("https://x.test/abcdefghijklmno.jx", true),
                ("https://x.test/ab.j", true),
                ("https://x.test/ab.js", false),
                ("https://x.test/a.php", false),
                ("https://x.test/abcdefghijklmnop.php", false),
                ("https://x.test/a/abcdefghijklmno.php", true),
            ],
        ),
        (
            r"/^https?:\/\/(35|104)\.(\d){1,3}\.(\d){1,3}\.(\d){1,3}\//$popup",
            vec![
                ("http://35.1.22.255/x", true),
                ("https://104.0.0.1/", true),
                ("https://105.0.0.1/", false),
                ("https://35.1.2222.3/", false),
                ("https://35.1.2/", false),
            ],
        ),
        (
            r"/(https?:\/\/)\w{30,}\.me\/\w{30,}\./$script",
            vec![
                (&*format!("https://{}.me/{}.js", "a".repeat(30), "b".repeat(30)), true),
                (&*format!("https://{}.me/{}.js", "a".repeat(29), "b".repeat(30)), false),
                (&*format!("https://x.test/?u=http://{}.me/{}.", "a".repeat(31), "b".repeat(40)), true),
            ],
        ),
    ] {
        let rules = ours(&[filter]);
        let expressions: Vec<&str> =
            rules.as_array().expect("rules").iter().filter_map(|r| r["trigger"]["url-filter"].as_str()).filter(|e| *e != ".*").collect();
        assert!(!expressions.is_empty(), "{filter} converts");
        for (address, on) in addresses {
            assert_eq!(expressions.iter().any(|e| matches_url(e, address)), on, "{filter} on {address}");
        }
    }
}
```

## An important filter isn't undone by an exception

`$important` means: block even where an exception (`@@`) would allow it.
WebKit's rules have no priority, only order, so ours places a block marked
`$important` after the exceptions, which then can't undo it, and before the
first-party document exception, which still keeps it off the page the user
goes to, as for any block (probed with WebKitGTK 2.52.6, the audit's L1: a
block, then an exception, then the same block, blocked). Brave converts it
as if the option were absent, so the exception undid it. An exception
marked `$important` is an exception. This fails if any of these gives other
rules than shown, or out of that order.

```rust
#[test]
fn an_important_filter_comes_after_the_exceptions() {
    let rule = |typ: &str, host: &str, extra: &str| {
        format!(r#"{{"action":{{"type":"{typ}"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?{host}\\.example"{extra}}}}}"#)
    };
    for (list, rules) in [
        (
            "@@||ads.example^\n||ads.example^$important\n||other.example^",
            vec![rule("block", "other", ""), rule("ignore-previous-rules", "ads", ""), rule("block", "ads", ""), FP_DOCUMENTS.to_string()],
        ),
        (
            "||ads.example^$important,script,subdocument\n@@||ads.example^",
            vec![
                rule("ignore-previous-rules", "ads", ""),
                rule("block", "ads", r#","resource-type":["script"]"#),
                rule("block", "ads", r#","resource-type":["document"],"load-type":["third-party"]"#),
                FP_DOCUMENTS.to_string(),
            ],
        ),
        ("@@||ads.example^$important\n||ads.example^", vec![rule("block", "ads", ""), rule("ignore-previous-rules", "ads", ""), FP_DOCUMENTS.to_string()]),
    ] {
        let rules: Value = serde_json::from_str(&format!("[{}]", rules.join(","))).expect("JSON");
        assert_eq!(ours(&[list]), normalized(rules), "rules for {list}");
    }
}
```

## Case, and the request's host

`$match-case` means the pattern is matched with its case; WebKit's
`url-filter-is-case-sensitive` says so (WebKitGTK 2.52.6, the audit's L1:
blocked `/AdX.txt`, not `/adx.txt`; Safari 16.0 has it too). Brave refuses
it without its full-regex feature. Ours keeps the pattern's case (a
hostname is lowercased, as any is) and sets that field, for a full
regular expression too. This fails if any of these gives other rules than
shown.

```rust
#[test]
fn match_case_keeps_the_patterns_case() {
    let case = |url: &str| {
        format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"{url}","url-filter-is-case-sensitive":true}}}},{FP_DOCUMENTS}]"#)
    };
    for (filter, rules) in [
        ("/AdX.txt$match-case", case(r"/AdX\\.txt")),
        ("||Ads.Example/Path$match-case", case(r"^[^:]+:(//)?([^/]+\\.)?ads\\.example/Path")),
        ("/^https?:\\/\\/[A-Z]+\\//$match-case", case(r"^https?://[A-Z]+/")),
    ] {
        assert_eq!(ours(&[filter]), normalized(serde_json::from_str(&rules).expect("JSON")), "rules for {filter}");
    }
    let cased = NetworkFilter::parse("/AdX$match-case").ok().map(|f| f.get_id());
    let plain = NetworkFilter::parse("/adx").ok().map(|f| f.get_id());
    assert!(cased.is_some() && cased != plain, "a $match-case filter is another filter for $badfilter");
}
```

`$to=name` means the request is to that site (its host the name or a
subdomain of it). Brave refuses it. A rule has one `url-filter`, so ours
writes, for each name, the filter's pattern after an address of that host:
the scheme, any user part, the host, a port, then a `/`, `?` or `#` and
anything before the pattern (or the pattern right there, if it starts with
one of those, or with a separator, which is then that character:
`^ads^$to=cdn.example` matches `https://cdn.example/ads`), or the end, for
a filter with no pattern. A pattern found
inside the host part isn't matched, the one thing the list's syntax means
that this misses. For a `||host` filter, the name is a condition on its
host: if the name covers the host the rule is as without `$to=`; if the
host covers the name, the rule is for the name's host; otherwise the
filter matches nothing. A `~name` (not to that site), a `|`-anchored
pattern and a full regular expression with `$to=` are refused (none in
today's lists). This fails if a rule matches a request it shouldn't, or
misses one it should, or any of these gives other rules than shown.

```rust
#[test]
fn to_restricts_the_requests_host() {
    let urls = |filter: &str| -> Vec<String> {
        ours(&[filter])
            .as_array()
            .expect("rules")
            .iter()
            .filter(|r| r["action"]["type"] == "block")
            .filter_map(|r| r["trigger"]["url-filter"].as_str().map(String::from))
            .collect()
    };
    for (filter, requests) in [
        (
            "/ads/*$to=cdn.example",
            vec![
                ("https://cdn.example/ads/x", true),
                ("http://a.cdn.example:81/x/ads/", true),
                ("https://u@cdn.example/p?q=/ads/", true),
                ("https://cdn.example.evil/ads/", false),
                ("https://x.test/ads/?h=cdn.example", false),
                ("https://xcdn.example/ads/", false),
            ],
        ),
        (
            "*$script,to=a.example|b.example",
            vec![("https://a.example", true), ("https://b.example/x.js", true), ("https://c.example/x.js", false)],
        ),
        (
            "^ads^$to=cdn.example",
            vec![
                ("https://cdn.example/ads", true),
                ("https://cdn.example/x/ads", true),
                ("https://cdn.example:8080/ads/x", true),
                ("https://cdn.example/?ads", true),
                ("https://cdn.example/xads", false),
                ("https://x.test/ads?h=cdn.example", false),
            ],
        ),
        ("||sub.cdn.example^$to=cdn.example", vec![("https://sub.cdn.example/x", true), ("https://cdn.example/x", false)]),
        ("||cdn.example^$to=x.cdn.example", vec![("https://x.cdn.example/x", true), ("https://y.cdn.example/x", false)]),
    ] {
        let expressions = urls(filter);
        assert!(!expressions.is_empty(), "{filter} converts");
        for (address, on) in requests {
            assert_eq!(expressions.iter().any(|e| matches_url(e, address)), on, "{filter} on {address}");
        }
    }
    assert_eq!(urls("/ads/*$to=cdn.example").len(), 2);
    assert_eq!(urls("||sub.cdn.example^$to=cdn.example"), urls("||sub.cdn.example^"));
    for filter in ["||cdn.example^$to=other.example", "/ads/*$to=~cdn.example", "|https://cdn.example/$to=cdn.example", "/a[0-9]/$to=cdn.example"] {
        assert_eq!(ours(&[filter]), serde_json::json!([]), "rules for {filter}");
    }
}
```

## A page's generic hiding switched off

`@@||site^$generichide` (or `$ghide`) means: on that site's pages, the
generic hiding filters (no names as written: `##sel`, `~x##sel`) don't
apply, and the site's own ones still do (Adblock Plus's and uBlock Origin's
meaning; AdGuard's names the generic ones so). Brave refuses it. Ours
writes it in the hiding list only, as an exception for every load whose
top page is on the site (`ignore-previous-rules`, `url-filter` `.*`, the
site as the top page's host: `on_its_pages`), placed after the generic
hiding rules and before the site's own: on each load the page makes it
undoes the generic hiding, and WebKit leaves out the list's sheet of
generic hiding, while the site's own hiding, after it, stays. It is in no
list with blocks, so it undoes none (T21 part C). With no pattern, its
sites are the condition; with a pattern and sites, which can't be one
condition, it falls back to an exception for the site's own page loads
(for documents from the first party), which holds only until the page
loads something. A list with no hiding has no hiding list, so the
exception alone gives nothing. A non-exception `$generichide` means
nothing and is refused, as is one with a type. A `$badfilter` of it
cancels it, not the plain exception. This fails if any of these gives
other rules than shown, or out of that order.

```rust
#[test]
fn a_generichide_exception_undoes_the_generic_hiding_of_its_pages() {
    let pages = |cond: &str| format!(r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":".*"{cond}}}}}"#);
    let hide = |sel: &str, cond: &str| {
        format!(r#"{{"action":{{"type":"css-display-none","selector":"{sel}"}},"trigger":{{"url-filter":".*"{cond}}}}}"#)
    };
    let block = r#"{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example"}}"#;
    let news = format!(r#","if-top-url":{}"#, top("news.example"));
    let blog = format!(r#","unless-top-url":{}"#, top("blog.example"));
    let gh = pages(&news);
    let own_load = format!(
        r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?news\\.example","if-top-url":{},"resource-type":["document"],"load-type":["first-party"]}}}}"#,
        top("a.example")
    );
    let plain = r#"{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?news\\.example"}}"#;
    let g = hide(".g", "");
    for (list, rules) in [
        ("@@||news.example^$generichide".to_string(), vec![]),
        ("##.g\n@@||news.example^$generichide".to_string(), vec![g.clone(), gh.clone()]),
        ("##.g\n@@||news.example^$ghide".to_string(), vec![g.clone(), gh.clone()]),
        (
            "news.example##.s\n##.g\n@@||news.example^$generichide\n~blog.example##.c\n||ads.example^".to_string(),
            vec![block.to_string(), FP_DOCUMENTS.to_string(), g.clone(), hide(".c", &blog), gh.clone(), hide(".s", &news)],
        ),
        ("##.g\n@@$generichide,domain=news.example".to_string(), vec![g.clone(), gh.clone()]),
        ("##.g\n@@||news.example^$generichide,domain=a.example".to_string(), vec![g.clone(), own_load]),
        ("##.g\n||news.example^$generichide".to_string(), vec![g.clone()]),
        ("##.g\n@@||news.example^$generichide,script".to_string(), vec![g.clone()]),
        ("##.g\n@@||news.example^$generichide\n@@||news.example^$generichide,badfilter".to_string(), vec![g.clone()]),
        (
            "@@||news.example^\n@@||news.example^$generichide,badfilter".to_string(),
            vec![plain.to_string(), FP_DOCUMENTS.to_string()],
        ),
    ] {
        let rules: Value = serde_json::from_str(&format!("[{}]", rules.join(","))).expect("JSON");
        assert_eq!(ours(&[&list]), normalized(rules), "rules for {list}");
    }
}
```

The rule for a page's loads names its pages as the filter's pattern does
(`on_its_pages`): a pattern with a path is the filter's own expression,
read against the top page's address; `||host^` is the host as the top
page's host (so `host.evil.example` isn't on it), and so is
`@@$document,domain=` with no pattern. A pattern with sites, a `$to=` or
a `$match-case` can't be one condition on the top page, and gives none,
with that reason (`OwnLoad`); so does `@@||^$document`, whose empty host
names no site, for which the rule can't be written. This fails if any of
these gives another condition, or one where none can be written, or the
wrong reason.

```rust
#[test]
fn a_page_exception_names_its_pages_as_its_pattern_does() {
    let pages = |filter: &str| {
        let f = NetworkFilter::parse(filter).expect("parses");
        on_its_pages(&f).map(|r| serde_json::to_value(r).expect("serializes"))
    };
    let rule = |cond: String| Ok(normalized(serde_json::from_str(&format!(r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":".*"{cond}}}}}"#)).expect("JSON")));
    assert_eq!(pages("@@||news.example^$document"), rule(format!(r#","if-top-url":{}"#, top("news.example"))));
    assert_eq!(
        pages("@@||news.example/a/*$document"),
        rule(r#","if-top-url":["^[^:]+:(//)?([^/]+\\.)?news\\.example/a/"]"#.to_string())
    );
    assert_eq!(
        pages("@@||music.amazon.$generichide"),
        rule(r#","if-top-url":["^[^:]+:(//)?([^/]+\\.)?music\\.amazon\\."]"#.to_string())
    );
    assert_eq!(pages("@@$document,domain=news.example"), rule(format!(r#","if-top-url":{}"#, top("news.example"))));
    assert_eq!(pages("@@$document,domain=~news.example"), rule(format!(r#","unless-top-url":{}"#, top("news.example"))));
    assert_eq!(pages("@@||news.example^$document,domain=a.example"), Err(OwnLoad::SitesAndPattern));
    assert_eq!(pages("@@||news.example^$document,match-case"), Err(OwnLoad::ToOrCase));
    assert_eq!(pages("@@/ads/*$document,to=cdn.example"), Err(OwnLoad::ToOrCase));
    assert_eq!(pages("@@||^$document"), Err(OwnLoad::Unwritable(Unconvertible::SiteNotHost)));
}
```

An exception naming documents whose rule for its pages' loads can't be
written, for any of `OwnLoad`'s reasons, keeps its rules for its page's
own load, as before the split, and isn't refused: they are in the
blocking list, and no rule for every load (`.*` for any type; the rule
that spares the page the user goes to is for documents) is written. This
fails if such a filter is refused (its own-load rules missing), or if a
rule for every load is written for it.

```rust
#[test]
fn a_page_exception_whose_pages_cant_be_named_keeps_its_own_load_rules() {
    for filter in ["@@||news.example^$document,domain=a.example", "@@||news.example^$document,match-case", "@@||^$document"] {
        let f = NetworkFilter::parse(filter).expect("parses");
        let own = network_rules(&f).expect("its own load's rules convert");
        let lists = convert(&[filter]);
        let json = |r: &CbRule| serde_json::to_value(r).expect("serializes");
        let blocking: Vec<Value> = lists.blocking.iter().map(json).collect();
        assert!(own.iter().all(|r| blocking.contains(&json(r))), "the blocking list for {filter} lacks its own load's rules {own:?}: {blocking:?}");
        let every_load: Vec<&CbRule> = lists
            .blocking
            .iter()
            .chain(&lists.hiding)
            .filter(|r| r.trigger.url_filter == ".*" && r.trigger.resource_type.is_none())
            .collect();
        assert!(every_load.is_empty(), "a rule for every load of {filter}'s pages: {every_load:?}");
    }
}
```

The lists are two: blocking (the network rules) and hiding (element
hiding and the exceptions that undo it), compiled by WebKit apart, so
that an exception in one undoes nothing in the other. This fails if a
hiding rule is in the blocking list or a block in the hiding list, if a
`$generichide` exception is in the blocking list, where it would undo the
site's blocks on every load, or if a hiding list of nothing but
exceptions is written.

```rust
#[test]
fn blocks_and_hiding_are_in_lists_of_their_own() {
    let lists = convert(&["||ads.example^\n##.ad\n@@||news.example^$generichide\n@@||ok.example^$document"]);
    assert!(lists.blocking.iter().all(|r| r.action.typ != CbType::CssDisplayNone), "{:?}", lists.blocking);
    assert!(lists.hiding.iter().all(|r| r.action.typ != CbType::Block), "{:?}", lists.hiding);
    assert_eq!(lists.blocking.iter().filter(|r| r.action.typ == CbType::Block).count(), 1);
    assert_eq!(lists.hiding.iter().filter(|r| r.action.typ == CbType::CssDisplayNone).count(), 1);
    let news = top_sites(&Some(vec!["news.example".into()]), true, &[]).expect("expressions");
    assert!(lists.blocking.iter().all(|r| r.trigger.if_top_url != news), "{:?}", lists.blocking);
    assert!(lists.hiding.iter().any(|r| r.trigger.if_top_url == news));
    assert!(convert(&["||ads.example^\n@@||news.example^$generichide\n@@||ok.example^$document"]).hiding.is_empty());
    assert!(convert(&["##.ad"]).blocking.is_empty());
}
```

## A redirect filter

`$redirect=` (uBlock Origin's) blocks a request and serves a stand-in
resource in its place (`noopjs`, a 1x1 GIF). WebKitGTK can't serve one
(its `redirect` action runs only for a list granted active actions, which
it can't grant), so such a filter is written as the plain block it also is,
with its other options (option C, the Human, 2026-11-20): what it blocks is
blocked, with no stand-in. Brave refuses it. Not when it is `$important`:
that overrides an exception the list made because blocking broke the site,
and the stand-in is what keeps the site working; without it, blocking
would break the site again, so it stays refused. Nor an exception
(`@@...$redirect=`), which in the list's syntax turns off only the
stand-in, not the block, so as a plain exception it would undo blocks it
doesn't mean to. `$redirect-rule=` redirects only what another filter
blocks, and blocks nothing itself: for us it adds nothing, and is refused.
A `$badfilter` of a redirect filter cancels it, not the plain filter
without the option (Brave's identity carries the option too). This fails
if a redirect filter isn't its plain block, or if any of the others gives a
rule.

```rust
#[test]
fn a_redirect_filter_is_its_plain_block() {
    for (redirect, plain) in [
        ("||x.example^$redirect=noopjs,script", "||x.example^$script"),
        ("||x.example/a.js$script,redirect=noop.js,domain=a.example", "||x.example/a.js$script,domain=a.example"),
        ("/ub-ad.gif$image,redirect=1x1.gif", "/ub-ad.gif$image"),
    ] {
        assert_eq!(ours(&[redirect]), ours(&[plain]), "rules for {redirect}");
        assert!(!joined(convert(&[plain])).is_empty());
    }
    for refused in [
        "||x.example^$important,redirect=noopjs,script",
        "@@||x.example^$redirect=noopjs,script",
        "||x.example^$redirect-rule=noopjs,script",
        "||x.example^$~redirect,script",
    ] {
        assert_eq!(ours(&[refused]), serde_json::json!([]), "rules for {refused}");
    }
    assert_eq!(
        ours(&["||x.example^$script,redirect=noopjs\n||x.example^$script,redirect=noopjs,badfilter\n||y.example^$script"]),
        ours(&["||y.example^$script"])
    );
    assert_eq!(
        ours(&["||x.example^$script\n||x.example^$script,redirect=noopjs,badfilter"]),
        ours(&["||x.example^$script"])
    );
}
```

## A site under any suffix

A site written `name.*` (an entity: `google.*`, `amazon.*`) means `name`
under any public suffix, and its subdomains: google.com, www.google.co.uk.
Brave refuses a filter whose sites are only entities (259 of EasyList's
hiding filters on 20 Nov 2026) and drops the entity beside others (68 more,
and one network filter of EasyPrivacy); ours writes it as top-page
expressions (`entity` writes them for a name): the host is `name` and at
least one more label, or a subdomain of that. That is an approximation of
the public suffix, which only the suffix list knows: it matches every host
the entity means, and also `name.` followed by labels that aren't a
public suffix (`google.example.com`, `accounts.google.com.x.test`), which
the entity doesn't mean. The expressions are checked by what they match.
This fails if they miss a page on `google` under a suffix, or match one
that isn't `google.` followed by more labels.

```rust
fn entity(name: &str) -> String {
    let host = name.replace('.', r"\\.");
    let start = format!(r"^(blob:)?[a-z][a-z0-9+.-]*://([^/?#]*@)?([^/:?#@]*\\.)?{host}\\.[^/:?#@][^/:?#@]*\\.?(:[0-9]*)?");
    format!(r#"["{start}[/?#]","{start}$"]"#)
}

#[test]
fn an_entity_is_its_name_under_any_suffix() {
    let rules = ours(&["google.*##.ad"]);
    let expressions: Vec<&str> =
        rules[0]["trigger"]["if-top-url"].as_array().expect("if-top-url").iter().filter_map(Value::as_str).collect();
    for (page, on) in [
        ("https://google.com/", true),
        ("https://www.google.co.uk/search?q=a", true),
        ("http://google.de:8080", true),
        ("http://u@maps.google.com.au/x", true),
        ("http://google.com./", true),
        ("blob:https://google.fr/1", true),
        ("https://google.example.com/", true),
        ("https://googlex.com/", false),
        ("https://xgoogle.com/", false),
        ("https://google/", false),
        ("https://a.test/?u=https://google.com/", false),
        ("https://google.com@a.test/", false),
        ("https://a.test/#google.com", false),
    ] {
        assert_eq!(expressions.iter().any(|e| matches_top(e, page)), on, "{page}");
    }
}
```

## A hiding exception undoes the hiding it names

`sites#@#selector` means: on those sites (and their subdomains), don't
hide what the hiding filters of that selector hide. Brave writes it as a
hiding rule of its own, "hide everywhere but there", which does nothing
where a generic filter of that selector already hides everywhere (305 of
EasyList's 340 on 20 Nov 2026), and hides the selector on every other site
where only some sites' filters hide it, or none (the other 35), hiding the
list never asked for. Ours writes no rule for it, and takes its sites out
of the hiding filters of the same selector, in any list given and in any
order: a filter without names as written (generic, or only `~` names) gets
them as exceptions (`unless-top-url`) beside its own; a filter's name as
written that an exception covers (the name, or a subdomain of it) is
dropped, and a filter left with none hides nowhere, so it has no rule. A
selector is the same if it is written the same. This fails if any of these
gives other rules than shown.

```rust
#[test]
fn a_hiding_exception_folds_into_the_hiding_it_undoes() {
    let hide = |sel: &str, cond: &str| {
        format!(r#"{{"action":{{"type":"css-display-none","selector":"{sel}"}},"trigger":{{"url-filter":".*"{cond}}}}}"#)
    };
    let sites = |names: &[&str]| {
        let all: Vec<String> = names.iter().map(|n| top(n)).map(|t| t[1..t.len() - 1].to_string()).collect();
        format!("[{}]", all.join(","))
    };
    let unless = |names: &[&str]| format!(r#","unless-top-url":{}"#, sites(names));
    let only = |names: &[&str]| format!(r#","if-top-url":{}"#, sites(names));
    for (lists, rules) in [
        (vec!["##.ad\nnews.example#@#.ad"], vec![hide(".ad", &unless(&["news.example"]))]),
        (vec!["news.example#@#.ad\n##.ad"], vec![hide(".ad", &unless(&["news.example"]))]),
        (vec!["##.ad", "news.example#@#.ad"], vec![hide(".ad", &unless(&["news.example"]))]),
        (vec!["news.example#@#.ad"], vec![]),
        (vec!["##.ad\nnews.example#@#.ads"], vec![hide(".ad", "")]),
        (vec!["~blog.example##.ad\nnews.example#@#.ad"], vec![hide(".ad", &unless(&["blog.example", "news.example"]))]),
        (
            vec!["##.ad\na.example,b.example#@#.ad\nb.example#@#.ad\nc.example#@?#.ad"],
            vec![hide(".ad", &unless(&["a.example", "b.example", "c.example"]))],
        ),
        (vec!["news.example,blog.example##.ad\nnews.example#@#.ad"], vec![hide(".ad", &only(&["blog.example"]))]),
        (vec!["sub.news.example##.ad\nnews.example#@#.ad"], vec![]),
        (
            vec!["##.ad\nnews.example##.ad\nnews.example#@#.ad\n###top"],
            vec![hide(".ad", &unless(&["news.example"])), hide("#top", "")],
        ),
    ] {
        let rules: Value = serde_json::from_str(&format!("[{}]", rules.join(","))).expect("JSON");
        assert_eq!(ours(&lists), normalized(rules), "rules for {lists:?}");
    }
}
```

An exception for a subdomain of a filter's name (`a.test##.ad` with
`x.a.test#@#.ad`) means: hide on a.test and its subdomains, but not on
x.a.test or its subdomains. A rule takes one condition, so the exception
can't be a `unless-top-url` beside the filter's `if-top-url`; nor can the
expressions say "not" (WebKit's subset has no lookahead). So the name is
written as the hosts it still covers, each an expression: the name itself,
and a subdomain whose label before the name is any but the excepted one
(a shorter label, a longer one, or one that differs at a character), and
so on down, label by label, for a deeper exception. (EasyList of 20 Nov
2026 has one such pair: `yahoo.com##.ads` with `gemini.yahoo.com#@#.ads`.)
The expressions are checked by what they match, with the matcher above.
This fails if the rule hides on an excepted page, or doesn't on one of the
filter's others.

```rust
const EXCEPT_PAGES: &[&str] = &[
    "http://a.test/", "https://sub.a.test/x", "http://x.a.test/", "http://x.a.test.:81/", "http://w.x.a.test/",
    "http://xx.a.test/", "http://x1.a.test/", "http://ax.a.test/", "http://y.a.test/", "http://y.x.a.test/",
    "http://gemini.a.test/", "http://gemin.a.test/", "http://geminis.a.test/", "http://gemxni.a.test/",
    "http://g.y.a.test/", "http://h.g.y.a.test/", "http://g.z.a.test/", "http://z.g.y.a.test/", "http://y.g.a.test/",
    "http://a-b.a.test/", "http://a-.a.test/", "http://u@x.a.test/", "http://x.a.test@b.test/", "http://b.test/",
    "http://xa.test/", "blob:http://x.a.test/1", "blob:http://y.a.test/1",
];

#[test]
fn a_hiding_exception_under_a_filters_site_excepts_only_it() {
    for excepted in [&["x.a.test"][..], &["x.a.test", "gemini.a.test", "g.y.a.test", "a-.a.test"][..]] {
        let list = format!("a.test##.ad\n{}#@#.ad", excepted.join(","));
        let rules = ours(&[&list]);
        let expressions: Vec<&str> = rules[0]["trigger"]["if-top-url"]
            .as_array()
            .unwrap_or_else(|| panic!("{list}: one hiding rule with if-top-url, got {rules}"))
            .iter()
            .filter_map(Value::as_str)
            .collect();
        assert_eq!(rules.as_array().map(Vec::len), Some(1), "{list}: one rule");
        let wrong: Vec<&str> = EXCEPT_PAGES
            .iter()
            .filter(|page| {
                let hides = on_site(page, "a.test") && !excepted.iter().any(|e| on_site(page, e));
                expressions.iter().any(|e| matches_top(e, page)) != hides
            })
            .copied()
            .collect();
        assert!(wrong.is_empty(), "{list}: these pages are hidden on and shouldn't be, or the reverse: {wrong:?}");
    }
}
```

## A separator in the middle of a pattern

In a filter, `^` is a separator: any character but a letter, a digit or
`_ - . %`, or the end of the address. Brave writes a trailing `^` as
nothing (the end of what the pattern says), and that is kept. But it writes
a `^` in the middle as a literal caret, `\^`, which no address has, so those
filters never match. Ours writes it as the separator it means, the
character class `[^a-zA-Z0-9_.%-]` (D146), a known difference from Brave.
(In the middle, a separator can't be the end of the address, since more of
the pattern follows.)

`matches` says whether the first rule a filter converts to matches an
address, by its `url-filter` as a regular expression.

```rust
fn matches(filter: &str, address: &str) -> bool {
    let rules = joined(convert(&[filter]));
    let url_filter = &rules.first().unwrap_or_else(|| panic!("{filter} converts")).trigger.url_filter;
    regex::Regex::new(url_filter).unwrap_or_else(|e| panic!("{url_filter}: {e}")).is_match(address)
}
```

A separator in the middle matches a `/`, and not a letter. This fails if
`||other.test^*/ub-ads/` misses an image under `/x/ub-ads/`, or if
`||a.com^b` matches the host `a.comb`.

```rust
#[test]
fn a_separator_in_the_middle_matches_a_separator() {
    assert!(matches("||other.test^*/ub-ads/", "https://other.test/x/ub-ads/a.png"));
    assert!(matches("||a.com^b", "https://a.com/b"));
    assert!(!matches("||a.com^b", "https://a.comb/"));
}
```

The rest of the rule is Brave's. This fails if the separator is written
any other way, or a trailing `^` stops being dropped.

```rust
#[test]
fn a_separator_in_the_middle_is_a_character_class() {
    same_as_brave(
        &["||ads.example^*/track?^"],
        &format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-].*/track\\?"}}}},{FP_DOCUMENTS}]"#),
    );
}
```

## A pattern that reduces to nothing

Some patterns made only of wildcards (`*`) and separators (`^`) come out
as an empty expression: the parser drops a leading and a trailing `*`, and
the conversion a trailing `^`. Such a filter matches any address. Brave
writes it as an empty `url-filter`, which WebKit refuses, and with it the
whole rule set. Ours writes "any address", `^https?://`, as it already does
for a filter with no pattern at all (D125), a known difference from Brave;
the rest of each rule is Brave's.

This fails if any of these gives an empty `url-filter`, or anything but
Brave's rules with "any address" in it.

```rust
#[test]
fn a_pattern_that_reduces_to_nothing_means_any_address() {
    for (filter, rules) in [
        ("^$image", r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https?://","resource-type":["image"]}},FP]"#),
        ("*^", r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https?://"}},FP]"#),
        ("^*", r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https?://"}},FP]"#),
        ("@@^$image", r#"[{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^https?://","resource-type":["image"]}},FP]"#),
    ] {
        same_as_brave(&[filter], &rules.replace("FP", FP_DOCUMENTS));
    }
}
```

Only an empty expression changes. Patterns that leave an anchor or a
wildcard behind keep Brave's expression: `|^` gives `^`, `^|` and `*^|`
give `$`, and `**^` gives `.*`, each matching any address already. This
fails if "any address" replaces more than the empty expression.

```rust
#[test]
fn a_pattern_that_leaves_something_keeps_brave_expression() {
    for (filter, url_filter) in [("|^", "^"), ("^|", "$"), ("*^|", "$"), ("**^", ".*")] {
        let brave = format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"{url_filter}"}}}},{FP_DOCUMENTS}]"#);
        same_as_brave(&[filter], &brave);
    }
}
```

## The parser's edges

Three edges of Brave's parser that the tests above don't reach, each
compared with what Brave writes (mutation testing, M5 T14, found them
untested).

A line is cosmetic when a second `#` comes within the four bytes after its
first (`detect_filter_type`). `#abc#` has it as the fourth byte: cosmetic,
and not one that parses, so nothing. `ab#cdef#g` has it as the fifth: a
network filter. This fails if the window is shorter or longer than four
bytes.

```rust
#[test]
fn a_second_sharp_within_four_bytes_makes_a_line_cosmetic() {
    same_as_brave(&["#abc#"], "[]");
    same_as_brave(
        &["ab#cdef#g"],
        &format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"ab#cdef#g"}}}},{FP_DOCUMENTS}]"#),
    );
}
```

A pattern between slashes is a regular expression, which isn't supported,
so the filter is dropped; but a pattern that is one slash (`/$image`, found
in M4's mutation testing) starts and ends with that same slash and is no regular expression:
it blocks any address with a slash. This fails if a pattern of one slash
is taken for a regular expression.

```rust
#[test]
fn a_pattern_of_one_slash_is_no_regular_expression() {
    for (filter, action) in [("/$image", "block"), ("@@/$image", "ignore-previous-rules")] {
        let rule = format!(r#"{{"action":{{"type":"{action}"}},"trigger":{{"url-filter":"/","resource-type":["image"]}}}}"#);
        same_as_brave(&[filter], &format!("[{rule},{FP_DOCUMENTS}]"));
    }
}
```

A pattern that is one `*` is nothing once the parser drops its trailing
`*`, and then it has no leading `*` left to drop: a start anchor before it
(`|*`) stays part of what the filter is, though, with no pattern, it
changes no rule. A `$badfilter` cancels only a filter that is the same
apart from it, so `|*$image,badfilter` doesn't cancel `*$image`, as in
Brave. This fails if the parser drops a leading `*` from an empty pattern,
which takes the anchor away.

```rust
#[test]
fn an_anchored_star_is_not_the_same_filter_as_a_star() {
    same_as_brave(
        &["*$image\n|*$image,badfilter"],
        &format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^https?://","resource-type":["image"]}}}},{FP_DOCUMENTS}]"#),
    );
    same_as_brave(&["*$image\n*$image,badfilter"], "[]");
}
```

The parser's check before it drops a trailing `*` (`filter_index_end >
filter_index_start && pattern.ends_with('*')`) has no such edge: a
pattern that ends with `*` is a regular expression (`check_is_regex`),
so after `||` its start is its first separator's place, before its end,
and with no `||` its start is 0 and its length at least 1. Its end is
always after its start there, so `>=` would change nothing, and no test
can tell them apart (a mutant that survives, M5 T19).

The first-party document exception every list with a network rule ends
with, as Brave writes it.

```rust
const FP_DOCUMENTS: &str = r#"{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}"#;
```

## A NUL character

WebKit cuts a pattern off at a NUL (U+0000), and refuses the whole rule
set. A filter with a NUL anywhere is skipped (D129), a known difference
from Brave. This fails if any of these converts to any rule: a NUL in a
pattern, in a cosmetic filter's site, and in a `$domain=` value.

```rust
#[test]
fn a_filter_with_a_nul_is_skipped() {
    let filters = ["||a\u{0}b^", "a\u{0}b.com##.ad", "||x^$domain=a\u{0}b.com"];
    let converted: Vec<&str> = filters.into_iter().filter(|f| !joined(convert(&[f])).is_empty()).collect();
    assert!(converted.is_empty(), "these should be skipped but convert: {converted:?}");
}
```

The skip is of that filter only: this fails if a NUL line stops the good
filters beside it from converting.

```rust
#[test]
fn the_filters_beside_a_nul_still_convert() {
    assert_eq!(
        ours(&["||a\u{0}b^\na\u{0}b.com##.ad\n||x^$domain=a\u{0}b.com\n||ads.example^\nnews.example##.ad"]),
        ours(&["||ads.example^\nnews.example##.ad"])
    );
}
```

## Site names WebKit can't read

WebKit compiles a rule set all or nothing, so one rule it refuses switches
off all blocking. It reads each `if-domain` and `unless-domain` name as part
of a regular expression: it refuses an empty name, and escapes `\ { } . ?
* $` before compiling, so `^`, `|`, `(`, `)` and `+` in a name are
regular-expression syntax (WebKitGTK 2.52.6, `ContentExtensionParser.cpp`,
`getDomainList`). Its escape table lists `[` twice and `]` never, so a `[`
is escaped twice, to `\\[`: the second backslash escapes the first, and
the `[` stays live, opening a class that WebKit's own trailing
`[:/]` closes. So `[` is syntax too, refused (`a[z-a.com`) or misread
(`a[b.com`). Ours skips a filter with
such a site name (D120), a known difference from Brave, which writes it
and makes WebKit refuse the whole set. These are the lines a reviewer found
WebKitGTK refusing, and the same characters in other places.

This fails if any of them converts to any rule.

```rust
#[test]
fn a_filter_with_a_site_name_webkit_cant_read_is_skipped() {
    let filters = [
        "a^b.com##.ad",
        "(x.com##.ad",
        "esports.|gg##.ad",
        "||x^$domain=a^b",
        "||x^$domain=(a",
        "x.com,a)b.com##.ad",
        "a+b.com##.ad",
        "||x^$domain=a(b)c.com",
    ];
    let converted: Vec<&str> = filters.into_iter().filter(|f| !joined(convert(&[f])).is_empty()).collect();
    assert!(converted.is_empty(), "these should be skipped but convert: {converted:?}");
}
```

A `[` in a site name, found in review: each of these lines alone makes
WebKitGTK 2.52.6 refuse the whole set, or (the last two) compiles into a
name that matches something else. A Unicode name is checked as the
punycode it is written as (`é[a.com` is `xn--[a-9ia.com`). This fails if
any of them converts to any rule.

```rust
#[test]
fn a_filter_with_a_bracket_in_a_site_name_is_skipped() {
    let filters = [
        "a[z-a.com##.ad",
        "||x^$domain=a[z-a.com",
        "@@||x^$domain=a[z-a.com",
        "x.com,a[b-a.com##.ad",
        "é[a.com##.ad",
        "ÉCOLE[a=com##.ad",
        "a[b.com##.ad",
        "a.com[##.ad",
    ];
    let converted: Vec<&str> = filters.into_iter().filter(|f| !joined(convert(&[f])).is_empty()).collect();
    assert!(converted.is_empty(), "these should be skipped but convert: {converted:?}");
}
```

Characters WebKit escapes, or reads as themselves, are kept, so this fails
if the check refuses more than it must: `a]b.com` (a `]` with no `[` is
literal) and `a_b.com` convert as Brave's do.

```rust
#[test]
fn site_names_webkit_reads_as_written_still_convert() {
    same_as_brave(
        &["a]b.com##.ad"],
        r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","if-domain":["a]b.com"]}}]"#,
    );
    same_as_brave(
        &["||x^$domain=a_b.com"],
        r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x","if-domain":["*a_b.com"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#,
    );
}
```

## Exception names WebKit can't read

In a filter's exceptions (`~name`, which Brave writes in `unless-domain`
and ours in `unless-top-url`), a name
WebKit can't read is dropped and the filter kept (D134). Such a name can't
be a real host name, so Brave's own engine would never match it to a page
either: dropping it gives what Brave's engine does, without making WebKit
refuse the set. (WebKit itself would read some of these as patterns that
match real hosts, `*a(b)c.com` matching `abc.com`; the `[` names, such as
`[::1]`, it never matches.) EasyPrivacy's `||0.0.0.0^` and
`||[::]^` filters are the case today: their `~[::1]` and `~[::]` go, and
the rest of each rule is Brave's. If no exception is left, the rule has no
`unless-domain` at all, since WebKit refuses an empty list. Once dropped,
a name no longer makes "only on" and "except on" sites a combination WebKit
can't express, so `x.com,~a^b.com` is simply "only on `x.com`".

This fails if any of these gives other rules than shown.

```rust
#[test]
fn an_exception_name_webkit_cant_read_is_dropped() {
    let block_x = r#"{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x"}}"#;
    let cases: [(&str, String); 8] = [
        (
            "||0.0.0.0^$third-party,domain=~0.0.0.0|~127.0.0.1|~[::1]|~[::]|~local|~localhost",
            format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?0\\.0\\.0\\.0","unless-domain":["*0.0.0.0","*127.0.0.1","*local","*localhost"],"load-type":["third-party"]}}}},{FP_DOCUMENTS}]"#),
        ),
        (
            "~a^b.com,~x.com##.ad",
            r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","unless-domain":["x.com"]}}]"#.to_string(),
        ),
        ("||x^$domain=~a^b", format!("[{block_x},{FP_DOCUMENTS}]")),
        ("||x^$domain=~a[z-a.com|~(b", format!("[{block_x},{FP_DOCUMENTS}]")),
        ("~a^b.com##.ad", r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*"}}]"#.to_string()),
        ("~,##.ad", r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*"}}]"#.to_string()),
        (
            "x.com,~a^b.com##.ad",
            r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","if-domain":["x.com"]}}]"#.to_string(),
        ),
        (
            "||x^$domain=y.com|~a^b",
            format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x","if-domain":["*y.com"]}}}},{FP_DOCUMENTS}]"#),
        ),
    ];
    let differ: Vec<&str> = cases
        .iter()
        .filter(|(filter, rules)| ours(&[filter]) != expected(rules))
        .map(|(filter, _)| *filter)
        .collect();
    assert!(differ.is_empty(), "these give other rules than shown: {differ:?}");
}
```

A filter left with nothing usable once those names are dropped is still
refused, as it would be without them: one whose other exceptions are all
regular expressions (`$domain=~/re/`), or, for hiding, all AdGuard's
regular expressions (`~/re/`). An entity (`~entity.*`) is usable now ("A
site under any suffix"): the filter keeps it. This fails if one of the
first two converts (dropping the bad name must not turn it into a rule for
every site), or the third doesn't keep its entity.

```rust
#[test]
fn a_filter_left_with_nothing_usable_is_refused() {
    let filters = ["||x^$domain=~/re/|~a^b", "~/re/,~a^b.com##.ad"];
    let converted: Vec<&str> = filters.into_iter().filter(|f| !joined(convert(&[f])).is_empty()).collect();
    assert!(converted.is_empty(), "these should be skipped but convert: {converted:?}");
    let rules = format!(r#"[{{"action":{{"type":"css-display-none","selector":".ad"}},"trigger":{{"url-filter":".*","unless-top-url":{}}}}}]"#, entity("entity"));
    assert_eq!(ours(&["~entity.*,~a^b.com##.ad"]), normalized(serde_json::from_str(&rules).expect("JSON")));
}
```

A `#@#` filter never has `~` names: the parser refuses `~name#@#`, a
double negation. So dropping never applies to a `#@#` filter. This fails if
the parser starts accepting one.

```rust
#[test]
fn an_exception_filter_with_a_negated_site_is_refused() {
    assert_eq!(CosmeticFilter::parse("~x.com#@#.ad").err(), Some(CosmeticFilterError::DoubleNegation));
    assert_eq!(CosmeticFilter::parse("x.com,~a^b.com#@#.ad").err(), Some(CosmeticFilterError::DoubleNegation));
    assert!(joined(convert(&["~a^b.com#@#.ad"])).is_empty());
}
```

Only exceptions are forgiven. An unreadable name a filter applies only on
still skips it (D120). A `#@#` exception filter has no rule of its own
(see "A hiding exception undoes the hiding it names"), and a name of its
that WebKit can't read excepts nothing: it can't be a real host. This
fails if any of these converts, or if the unreadable name of a `#@#`
filter is written as an exception, or stops its other name being one.

```rust
#[test]
fn an_unreadable_name_that_isnt_an_exception_still_skips() {
    let filters = ["a^b.com##.ad", "||x^$domain=a^b|c.com", "a[b.com#@#.ad", "a^b.com,x.com#@#.ad"];
    let converted: Vec<&str> = filters.into_iter().filter(|f| !joined(convert(&[f])).is_empty()).collect();
    assert!(converted.is_empty(), "these should be skipped but convert: {converted:?}");
    let rules = format!(r#"[{{"action":{{"type":"css-display-none","selector":".ad"}},"trigger":{{"url-filter":".*","unless-top-url":{}}}}}]"#, top("x.com"));
    assert_eq!(ours(&["##.ad\na^b.com,x.com#@#.ad"]), normalized(serde_json::from_str(&rules).expect("JSON")));
}
```

## Site names IDNA refuses

A site name IDNA refuses (`xn--zz.example`, a punycode label that decodes
to nothing valid; `a\u{FFFD}.com`, a replacement character) can't be
written either, and is treated as any name WebKit can't read: an "only on"
name refuses its filter (D120), an exception name is dropped (D134), in
network and cosmetic filters alike (CA-P3, ruled B). Brave drops it from a
cosmetic filter, which widens the filter (`xn--zz.example##.ad` hides
`.ad` on every site, and so does the un-hide `xn--zz.example#@#.ad`), and
panics on one in a network filter (the crash above). None of today's
lists has such a name.

An "only on" name IDNA refuses refuses the filter, and a `#@#` filter has
no rule of its own (its name IDNA refuses excepts nothing). This fails if
any of these converts to any rule, the generic hide Brave writes for the
`#@#` filters included.

```rust
#[test]
fn an_only_on_name_idna_refuses_skips_its_filter() {
    let filters = [
        "xn--zz.example##.ad",
        "x.com,xn--zz.example##.ad",
        "xn--zz.example#@#.ad",
        "x.com,xn--zz.example#@#.ad",
        "||x^$domain=a\u{FFFD}.com",
        "||x^$domain=y.com|a\u{FFFD}.com",
    ];
    let converted: Vec<&str> = filters.into_iter().filter(|f| !joined(convert(&[f])).is_empty()).collect();
    assert!(converted.is_empty(), "these should be skipped but convert: {converted:?}");
}
```

An exception name IDNA refuses is dropped and the filter kept, as one WebKit
can't read is (above). This fails if any of these gives other rules than
shown.

```rust
#[test]
fn an_exception_name_idna_refuses_is_dropped() {
    let block_x = r#"{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x"}}"#;
    let cases: [(&str, String); 4] = [
        ("||x^$domain=~a\u{FFFD}.com", format!("[{block_x},{FP_DOCUMENTS}]")),
        (
            "||x^$domain=y.com|~a\u{FFFD}.com",
            format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x","if-domain":["*y.com"]}}}},{FP_DOCUMENTS}]"#),
        ),
        ("~xn--zz.example##.ad", r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*"}}]"#.to_string()),
        (
            "x.com,~xn--zz.example##.ad",
            r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","if-domain":["x.com"]}}]"#.to_string(),
        ),
    ];
    let differ: Vec<(&str, Value)> = cases
        .iter()
        .map(|(filter, _)| (*filter, ours(&[filter])))
        .zip(cases.iter())
        .filter(|((_, got), (_, rules))| *got != expected(rules))
        .map(|(got, _)| got)
        .collect();
    assert!(differ.is_empty(), "these give other rules than shown: {differ:?}");
}
```

## Filters, one at a time

Each filter here is converted on its own and compared with what Brave's
0.13.5 writes for it. They cover the kinds of filter in EasyList and
EasyPrivacy, and the kinds the converter skips:

- **Blocking** filters: a domain anchor (`||`), a path, one with a `#` in
  its path and no anchor (`/ad#x`: a network filter, not element hiding,
  since no second `#` follows within four characters), a start anchor (`|`), an end anchor, wildcards
  and trailing separators (`*`, `^`), and capitals. (A separator in the
  middle is ours, not Brave's: see below.)
- **Exceptions** (`@@`), which become `ignore-previous-rules`.
- **Party:** `$third-party`, `$~third-party` and `$1p`, `$3p`.
- **Domains:** `$domain=` with one or more domains, negated ones, both kinds
  together (which WebKit can't express, so skipped), a Unicode domain
  (written as punycode), an empty one, a repeated option, a malformed one
  Brave passes through unchanged (`a..b`), and a regular expression
  (skipped).
- **Types:** `$script`, `$image`, `$stylesheet`, `$font`, `$media`, `$xhr`,
  negated types (which split into a rule for the other types and a
  third-party document rule), a type with a negated one (`$image,~script`:
  Brave widens it to every type but the negated one; ours is the type
  named, see "Types Brave writes no name for"),
  `$subdocument` and `$frame`, `$all`, and the types Brave has no name
  for (`$object`; skipped; `$ping`, `$other` and `$websocket` are ours,
  see the same). (`$document` is ours, not Brave's: see "A filter for the page
  itself"; so is `$popup`, which Brave refuses: see "A filter for
  pop-ups".)
- (`$redirect=` is ours too, as a plain block: see "A redirect filter".)
- (**Regular-expression filters**, `/.../`, which Brave built without its
  full-regex feature skips, are ours now: see "Full regular
  expressions".)
- **Options Brave doesn't convert:** `$redirect-rule`, `$csp`, `$removeparam`,
  `$generichide`, `$elemhide`, `$badfilter` on its own; and
  `$important` (on its own: its place among other rules is ours, see "An
  important filter isn't undone by an exception") and `$method`, which
  convert as if absent, unless no method
  it names is one Brave knows (`$method=put`), which refuses the filter.
- **Element hiding** (`##`): generic and per site, several sites, negated
  sites, a Unicode site, a site that is AdGuard's
  regular expression beside a usable one (`/re/,example.com`: converted for
  the usable one), several selectors, a
  selector that isn't ASCII (skipped), and the extended `#?#` syntax. (A
  site IDNA refuses is ours, not Brave's: see "Site names IDNA refuses";
  so is an exception, `#@#`: see "A hiding exception undoes the hiding it
  names".)
- **Cosmetic filters Brave doesn't convert:** scriptlets (`+js`), actions (`:style`, `:remove()`), HTML filtering
  (`##^`).

Each fails if our rules for that filter differ from Brave's in anything but
the order of a `resource-type` array.

```rust
const ONE_AT_A_TIME: &[(&str, &str)] = &[
    (r#"||ads.example.com^"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example\\.com"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example.com/banner/*.gif"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example\\.com/banner/.*\\.gif"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"/banner/ad-"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"/banner/ad-"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"&ad_type="#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"&ad_type="}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"|https://track.example/"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https://track\\.example/"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"|http://ads.example/pixel|"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^http://ads\\.example/pixel$"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"@@||ads.example.com/allowed^"#, r#"[{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example\\.com/allowed"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"@@||cdn.example^$script,domain=news.example"#, r#"[{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?cdn\\.example","if-domain":["*news.example"],"resource-type":["script"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||tracker.example^$third-party"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?tracker\\.example","load-type":["third-party"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||tracker.example^$~third-party"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?tracker\\.example","load-type":["first-party"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||tracker.example^$1p"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?tracker\\.example","load-type":["first-party"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example^$domain=news.example|blog.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","if-domain":["*news.example","*blog.example"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example^$domain=~news.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","unless-domain":["*news.example"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example^$domain=news.example|~blog.example"#, r#"[]"#),
    (r#"||ads.example^$domain=Bücher.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","if-domain":["*xn--bcher-kva.example"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||bücher.example^"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?xn--bcher-kva\\.example"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example/script.js$script"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example/script\\.js","resource-type":["script"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example/pic$image"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example/pic","resource-type":["image"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"&subaffid=%$subdocument,third-party"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"&subaffid=%","resource-type":["document"],"load-type":["third-party"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example^$xmlhttprequest,font,media,stylesheet"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","resource-type":["font","media","raw","style-sheet"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example^$object"#, r#"[]"#),
    (r#"||ads.example^$all"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example^$important"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example^$redirect-rule=noopjs"#, r#"[]"#),
    (r#"||ads.example^$csp=script-src 'none'"#, r#"[]"#),
    (r#"||ads.example^$removeparam=utm_source"#, r#"[]"#),
    (r#"||ads.example^$generichide"#, r#"[]"#),
    (r#"||ads.example^$method=post"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"/ad-*.js^$script"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"/ad-.*\\.js","resource-type":["script"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"ws://ads.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"ws://ads\\.example"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example^$domain=/news\.example/"#, r#"[]"#),
    (r#"##.ad-banner"#, r#"[{"action":{"type":"css-display-none","selector":".ad-banner"},"trigger":{"url-filter":".*"}}]"#),
    (r#"###ad-top"#, r##"[{"action":{"type":"css-display-none","selector":"#ad-top"},"trigger":{"url-filter":".*"}}]"##),
    (r#"##div[id^="ad-"]"#, r#"[{"action":{"type":"css-display-none","selector":"div[id^=\"ad-\"]"},"trigger":{"url-filter":".*"}}]"#),
    (r#"news.example##.sidebar-ad"#, r#"[{"action":{"type":"css-display-none","selector":".sidebar-ad"},"trigger":{"url-filter":".*","if-domain":["news.example"]}}]"#),
    (r#"news.example,blog.example##.promo"#, r#"[{"action":{"type":"css-display-none","selector":".promo"},"trigger":{"url-filter":".*","if-domain":["news.example","blog.example"]}}]"#),
    (r#"~news.example##.sponsored"#, r#"[{"action":{"type":"css-display-none","selector":".sponsored"},"trigger":{"url-filter":".*","unless-domain":["news.example"]}}]"#),
    (r#"bücher.example##.ad"#, r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","if-domain":["xn--bcher-kva.example"]}}]"#),
    (r#"news.example##+js(set-constant, ads, false)"#, r#"[]"#),
    (r#"news.example##.ad:style(display: none)"#, r#"[]"#),
    (r#"news.example##.ad:remove()"#, r#"[]"#),
    (r#"news.example#?#.ad:-abp-has(.sponsor)"#, r#"[{"action":{"type":"css-display-none","selector":".ad:-abp-has(.sponsor)"},"trigger":{"url-filter":".*","if-domain":["news.example"]}}]"#),
    (r#"news.example##.ad:has-text(Sponsored)"#, r#"[{"action":{"type":"css-display-none","selector":".ad:has-text(Sponsored)"},"trigger":{"url-filter":".*","if-domain":["news.example"]}}]"#),
    (r#"news.example##^script:has-text(ad)"#, r#"[]"#),
    (r#"||ads.example^$badfilter"#, r#"[]"#),
    (r#"||a.example^$domain=x.example,domain=y.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?a\\.example","if-domain":["*x.example"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example^$domain=a..b"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","if-domain":["*a..b"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"|ws://"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^wss?://"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"|http://"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^http://"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"|https://"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https://"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"|http*://"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https?://"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"*$third-party,domain=example.com"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https?://","if-domain":["*example.com"],"load-type":["third-party"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||example.com^$script,third-party,domain=~a.example|~b.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?example\\.com","unless-domain":["*a.example","*b.example"],"resource-type":["script"],"load-type":["third-party"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"example.com##.ad,.ads"#, r#"[{"action":{"type":"css-display-none","selector":".ad,.ads"},"trigger":{"url-filter":".*","if-domain":["example.com"]}}]"#),
    (r#"##.ünicode"#, r#"[]"#),
    (r#"@@||example.com^$elemhide"#, r#"[]"#),
    (r#"||example.com^$3p,image"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?example\\.com","resource-type":["image"],"load-type":["third-party"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||Example.COM/Path^"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?example\\.com/path"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example/$script,subdocument"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example/","resource-type":["script"]}},{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example/","resource-type":["document"],"load-type":["third-party"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example^$frame,third-party"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example","resource-type":["document"],"load-type":["third-party"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"||ads.example^$method=put"#, r#"[]"#),
    (r#"/ad#x$image"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"/ad#x","resource-type":["image"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#),
    (r#"/re/,example.com##.ad"#, r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","if-domain":["example.com"]}}]"#),
];
```

```rust
#[test]
fn each_kind_of_filter_converts_as_brave_does() {
    for (filter, brave) in ONE_AT_A_TIME {
        same_as_brave(&[filter], brave);
    }
}
```

## Filters together

Some of what the converter does is about a list as a whole. Each of these
lists was converted by Brave's 0.13.5 as one list.

A `$badfilter` cancels the filter it repeats, and itself: this fails if
`||ads.example^` survives, or if `||other.example^` is lost with it.

```rust
#[test]
fn a_badfilter_cancels_its_filter() {
    same_as_brave(
        &["||ads.example^\n||ads.example^$badfilter\n||other.example^"],
        r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?other\\.example"}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#,
    );
}
```

Here ours differs from Brave's on purpose. Brave's identity is a hash fed
the allowed `$domain=` sites and then the negated ones, with nothing
between, so a filter for `a.com` and one for everywhere but `a.com` hash
the same, and a `$badfilter` of either cancels both. Brave's 0.13.5
converts each of these two lists to no rules at all. Ours compares the
parts, so a `$badfilter` cancels only the filter it really repeats, and the
first filter of each list survives, with the rules Brave writes for it
alone. This fails if the identity starts confusing allowed and negated
sites. Whether to keep this difference is the Human's to rule.

```rust
#[test]
fn a_badfilter_for_negated_sites_doesnt_cancel_allowed_ones() {
    same_as_brave(
        &["||x^$domain=a.com\n||x^$domain=~a.com,badfilter"],
        r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x","if-domain":["*a.com"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#,
    );
    same_as_brave(
        &["||x^$domain=b.com|a.com\n||x^$domain=a.com|~b.com,badfilter"],
        r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x","if-domain":["*b.com","*a.com"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}]"#,
    );
}
```

The order: blocking network rules first, in list order, then every
`ignore-previous-rules` rule, so that an exception undoes the blocks
before it, then the first-party document exception, then element hiding.
Brave puts element hiding before the exceptions, and so before the
first-party document exception, which matches every page's own load: on
it, WebKit drops every earlier action, hiding among them, and leaves out
the list's sheet of generic hiding (`ContentExtensionsBackend.cpp`, which
adds that sheet only if no `ignore-previous-rules` rule matched). So a
page hid nothing on its own load; only a later load the page made (an
image, a script) added the hiding. Probed with WebKitGTK 2.52.6 (M5, a
page that loads nothing, and the same page after it loads an image):
with Brave's order, neither the generic hide nor a site's hid anything on
the page until the image loaded; with hiding after the exception, both
hid at once, on the page and in a frame from another site, and a page
exception (`@@...$document`) after them still undid them on its page, on
its load. (Placed after the exceptions, the hiding isn't undone by a
network exception that matches the page's own load, such as
`@@||site^$subdocument`: in the list's syntax only a page exception undoes
hiding.) A known difference from Brave. This fails if any rule is out of
that order.

```rust
#[test]
fn exceptions_come_after_the_rules_they_undo() {
    let rules = format!(
        r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example"}}}},{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?b\\.example","resource-type":["image"]}}}},{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example/ok"}}}},{FP_DOCUMENTS},{{"action":{{"type":"css-display-none","selector":".ad"}},"trigger":{{"url-filter":".*","unless-domain":["news.example"]}}}}]"#
    );
    assert_eq!(
        ours(&["@@||ads.example/ok^\n||ads.example^\nnews.example#@#.ad\n##.ad\n||b.example^$image"]),
        expected(&rules),
    );
}
```

A page exception is in the hiding list too, after element hiding, so that
it undoes the hiding on its page as it undoes a page block (in the list's
syntax, `@@||site^$document` turns off every filter on that site's pages,
hiding among them): its rule for the page's own load, and its rule for
every load whose top page is on its site, since WebKit adds a list's hiding
again with each load the page makes. This fails if the hiding comes after
it, or either rule is missing from the hiding list.

```rust
#[test]
fn a_page_exception_comes_after_element_hiding() {
    let exception = r#"{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?news\\.example","resource-type":["document"]}}"#;
    let pages = format!(r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":".*","if-top-url":{}}}}}"#, top("news.example"));
    let rules = format!(
        r#"[{pages},{FP_DOCUMENTS},{exception},{{"action":{{"type":"css-display-none","selector":".ad"}},"trigger":{{"url-filter":".*"}}}},{exception},{pages}]"#
    );
    assert_eq!(ours(&["@@||news.example^$document\n##.ad"]), expected(&rules));
}
```

The first-party document exception is added only when a network filter
converts. A list of element hiding alone has none, so this fails if it is
added anyway.

```rust
#[test]
fn element_hiding_alone_has_no_document_exception() {
    same_as_brave(
        &["##.only-cosmetic\nnews.example##.x"],
        r#"[{"action":{"type":"css-display-none","selector":".only-cosmetic"},"trigger":{"url-filter":".*"}},{"action":{"type":"css-display-none","selector":".x"},"trigger":{"url-filter":".*","if-domain":["news.example"]}}]"#,
    );
}
```

## The current lists

The whole of today's EasyList and EasyPrivacy must convert to the same rules
as Brave's 0.13.5 writes for them, in the same order, less the rules of
filters with an "only on" site name WebKit can't read, which ours skips
(D120), and with exception names WebKit can't read dropped from
`unless-domain` (D134). `readable_by_webkit` and `trim_exceptions` do that
to Brave's rules, and `brave_separators` writes each literal caret in
Brave's expressions as the separator class ours writes (D146).
`brave_fetch` renames Brave's `raw` as `fetch`, as ours writes
`$xmlhttprequest` (Brave writes `raw` for nothing else, so the comparison
below checks that each renamed rule is ours). `brave_unhide` folds Brave's
rules for hiding exceptions (`#@#`) into the hiding they undo, as ours
does. `brave_hiding` moves Brave's element
hiding to after its first-party document exception, where ours is (M5: before it, the hiding did nothing
on a page's own load). `brave_documents` moves each of Brave's blocks for the page itself (an
empty type list, `$document`) to the end, after the first-party document
exception, written for documents, as ours writes it (D156), and
`brave_page_exceptions` moves the exceptions naming documents after them
(Q5): EasyList of 20 Nov 2026 has 556 such blocks and 4 such exceptions
(one `$document`, three `$document,subdocument`), EasyPrivacy none.
Brave's engine refuses every `$popup` filter, and ours converts them (Q6),
so `our_popups` takes the rules of those filters out of ours before the
comparison: each such filter's rules, as it converts on its own, are taken
out once each, wherever they are. On 20 Nov 2026, 2,973 of EasyList's
2,977 `$popup` filters convert, to 2,974 rules
(`/earn.php?z=$popup,subdocument` is split, as a filter for frames is), 54
of them with the opener's sites (`$popup,domain=`; two more such filters
are regular expressions, which don't convert); EasyPrivacy has none. Where
ours puts them is checked by the tests of "A filter for pop-ups", not here.
Today nothing is dropped, and two rules are trimmed: EasyPrivacy's
`||0.0.0.0^` and `||[::]^` filters lose `~[::1]` and `~[::]`, which
WebKit reads as classes. The other filters of the known differences (D117,
D119, D125, D129) occur in neither list. The two lists and Brave's rules
for them are about 17 MB, too big to commit, so this test is ignored by
`cargo test` and run by `tests/blocklists.sh`, which puts the lists and
Brave's rules in `tests/blocklists/` (git-ignored) and runs it. Each list is
converted on its own, as the reference was, and then both together, as the
browser converts them (`convert` of the two), against Brave's rules for
the two as one list (`combined`, the lists one after the other), so that
what one list's filters do to the other's is compared too: a hiding
exception (`#@#`) of one list takes its sites out of the other's hiding
of its selector (none does on 20 Nov 2026: no selector of EasyList's 340
exceptions is hidden by EasyPrivacy, which has none of its own). The
counts from the text are then the two lists' text read as one.

Each change made to Brave's rules before the comparison is counted, and
the count checked against what the list's own text says it should be
(`from_text`, below), so that a check doing too much, which would change
the same rules on both sides and still compare equal, fails here. The
expectations are read from the lists the test is given, so the test
follows the lists as they change, as the browser does: it is not pinned to
one day's lists. The text is read by its own simple reader, not by the
converter or by the checks it tests, so that the two can't be wrong
together.

This fails if the folder is missing (naming the script), if the number of
Brave's rules with a separator in the middle isn't the number of ours with
the separator class, if the number of Brave's page blocks and page
exceptions isn't the number of `$document` filters the text has, if the
number of our pop-up filters converted, of the rules taken out for them
and of those with the opener's sites isn't what the text's pop-up filters
give (or one of those rules isn't in ours, or a pop-up rule is left), if
the names on the rules dropped or trimmed from Brave's for either list
aren't the unreadable names the text has (naming both sets), or if any
rule of either list differs, naming the first one that does. It also fails
if a list converts to few rules, so a fixture that isn't really a list
can't pass.

### What the text says

`from_text` reads a list's lines as they are written. A network filter's
line is split at its last `$` into its pattern and its options, and an
exception's `@@` is taken off; a cosmetic filter's sites are what comes
before its first `#`. It knows the names of the options for types, and
of the options for party. A site name is unreadable to WebKit if,
lowercased, it is empty or has a `^`, `|`, `(`, `)`, `+` or `[` in it, or
anything but ASCII (written here again, apart from
`webkit_reads_site_name`, so that a change to that one is caught). It
gives:

- `documents`: the `$document` blocks (`$document` or `$doc` named, not
  negated, and no other type named), and the exceptions naming documents
  (`$document`, `$doc` or `$all` named, not negated, with any other types
  but pop-ups);
- `popups`: the pop-up filters (`popup` named) that convert, which is
  every one but a full regular expression (`/.../`), a `$badfilter`, and
  one with sites of both kinds (`a.com|~b.a.com`);
  the rules they give, one each, and two for one with frames
  (`subdocument`, `frame`) but no party, as a filter for frames is split;
  and those of their rules with the opener's sites, those of each with
  `domain=` names;
- `separators`: the rules Brave writes with a `^` in the middle of a
  pattern (one that isn't its last character, once the anchors, the
  wildcards at either end and one trailing `^` are taken off), for the
  network filters Brave converts: not pop-ups (it refuses them), not those
  with an option it refuses (`$redirect`, `$csp`, `$generichide`, `$to`
  and the like), not those only for types WebKit has no name for; two
  rules for one with frames among other types and no party, which is
  split;
- `sites_dropped`: the network filters but pop-ups (which Brave refuses)
  whose "only on" names are all ones that can't be a host (empty, or with a
  `*` that isn't an entity's `name.*`) or with such a `*` among their `~`
  names, whose rules ours refuses (Q46);
- `case_and_to`: the filters with `$match-case` or `$to=`, but full
  regular expressions, `$~document` ones, those with an option both
  converters refuse but `$to=`, and those with a `~` name in `$to=` (none in
  today's lists);
- `negated_documents`: the filters with `$~document` (`$~doc`), but
  pop-ups and those with an option both converters refuse; one rule each,
  or two for one with frames among its types and no party, which the
  counts of rules don't check (ours against ours);
- `redirects`: the blocks with `$redirect=` (not exceptions, not a
  `$badfilter`, not full regular expressions), (those not marked
  `$important`, which ours converts as plain blocks, those marked
  `$important`, which it refuses);
- `important`: the blocks marked `$important`, but pop-ups, pages and
  those with an option both converters refuse (`$redirect` and the like);
- `regexes`: the full regular expressions (`/.../`), but a `$badfilter`,
  (those ours converts, those it refuses: a counted repeat over 50, `{51`
  and up);
- `new_types`: the network filters, but those both converters refuse
  (pop-ups, `$~document`, `$generichide`, `$redirect` and the like), whose types, as
  ours reads them (those named; every network type if one is negated or
  none is a network type, less the negated ones), include one ours writes
  and Brave doesn't (`NEW_TYPES`), (those with only such types and those
  without, which Brave names; `$object`, which neither names, is left
  out);
- `entity_hides`: the hiding filters (not exceptions) with an entity among
  their sites, (those with nothing else, which Brave refuses, those with
  hosts too, whose entities Brave drops);
- `unreadable_only_on`: the "only on" names that are unreadable: a
  network filter's `domain=` names without `~` and a hiding filter's sites
  without `~`, as Brave's rules write them in `if-domain` (`*` first for a
  network filter's);
- `unreadable_exceptions`: likewise the names Brave writes in
  `unless-domain`: the `~` names, without the `~`;
- `generic_hides`: the `$generichide` (`$ghide`) exceptions, but a
  `$badfilter` and a full regular expression; each gives one rule;
- `own_loads`: of the exceptions naming documents (as `documents`
  counts them), those whose pages can't be one condition, which keep
  their rules for their page's own load only (`OwnLoad`): (those with
  `$to=` or `$match-case`, those with sites and a pattern, those whose
  pattern is `||^`, a host that names no site);
- `unhides`: the hiding exceptions (`#@#`, `#@?#`) Brave writes a rule
  for (a plain selector, ASCII, with a site that isn't an entity or
  AdGuard's regular expression), each one's sites and selector; and
  `under_a_site`: the hiding filters with a name as written that one of
  their selector's exceptions is a subdomain of.

```rust
const TYPE_OPTIONS: &[&str] = &[
    "script", "image", "stylesheet", "css", "object", "object-subrequest", "xmlhttprequest", "xhr",
    "subdocument", "frame", "ping", "beacon", "websocket", "font", "media", "other", "popup", "all",
    "document", "doc",
];

// The type options (canonical names) ours writes a WebKit type for and
// Brave doesn't (see "Types Brave writes no name for").
const NEW_TYPES: &[&str] = &["ping", "websocket", "other"];

const PARTY_OPTIONS: &[&str] = &["third-party", "3p", "first-party", "1p", "strict3p", "strict1p"];

#[derive(Debug, Default, PartialEq)]
struct FromText {
    case_and_to: usize,
    negated_documents: usize,
    redirects: (usize, usize),
    important: usize,
    regexes: (usize, usize),
    new_types: (usize, usize),
    generic_hides: usize,
    entity_hides: (usize, usize),
    unhides: Vec<(Vec<String>, String)>,
    under_a_site: usize,
    documents: (usize, usize),
    own_loads: (usize, usize, usize),
    popups: (usize, usize, usize),
    separators: usize,
    sites_dropped: usize,
    unreadable_only_on: BTreeSet<String>,
    unreadable_exceptions: BTreeSet<String>,
}

fn unreadable(name: &str) -> bool {
    let name = name.to_lowercase();
    name.is_empty() || !name.is_ascii() || name.contains(['^', '|', '(', ')', '+', '['])
}

fn from_text(list: &str) -> FromText {
    let mut t = FromText::default();
    let mut hides: Vec<(Vec<String>, String)> = vec![];
    for line in list.lines().map(str::trim).filter(|l| !l.is_empty() && !l.contains('\0')) {
        match detect_filter_type(line) {
            FilterType::NotSupported => (),
            FilterType::Cosmetic => {
                let sharp = line.find('#').unwrap_or(0);
                let sites = &line[..sharp];
                let unhide = line[sharp..].starts_with("#@#") || line[sharp..].starts_with("#@?#");
                if unhide {
                    let after = &line[sharp..];
                    let selector = after.strip_prefix("#@#").or(after.strip_prefix("#@?#")).unwrap_or(after).trim();
                    let names: Vec<String> = sites
                        .split(',')
                        .filter(|n| !n.is_empty() && !n.starts_with('/') && !n.ends_with(".*"))
                        .map(|n| idna::domain_to_ascii(&n.to_lowercase()).unwrap_or_default())
                        .collect();
                    let action = selector.ends_with('}')
                        || selector.ends_with(":remove()")
                        || [":style(", ":remove-attr(", ":remove-class("].iter().any(|a| selector.contains(a));
                    if !names.is_empty() && selector.is_ascii() && !selector.starts_with(['^', '+']) && !action {
                        t.unhides.push((names, selector.to_string()));
                    }
                    continue;
                }
                let after = &line[sharp..];
                let selector = after.strip_prefix("##").or(after.strip_prefix("#?#")).unwrap_or(after).trim();
                let names: Vec<&str> = sites.split(',').filter(|n| !n.is_empty()).map(|n| n.trim_start_matches('~')).collect();
                let entities = names.iter().filter(|n| n.ends_with(".*")).count();
                let action = selector.ends_with('}')
                    || selector.ends_with(":remove()")
                    || [":style(", ":remove-attr(", ":remove-class("].iter().any(|a| selector.contains(a));
                let plain = !selector.starts_with(['^', '+']) && selector.is_ascii() && !line.starts_with('[') && !action;
                if entities > 0 && plain && (after.starts_with("##") || after.starts_with("#?#")) {
                    if names.iter().all(|n| n.ends_with(".*") || n.starts_with('/')) {
                        t.entity_hides.0 += 1;
                    } else {
                        t.entity_hides.1 += 1;
                    }
                }
                hides.push((sites.split(',').filter(|n| !n.is_empty()).map(str::to_lowercase).collect(), selector.to_string()));
                for site in sites.split(',').filter(|_| !sites.is_empty()) {
                    let (set, name) = match site.strip_prefix('~') {
                        Some(n) => (&mut t.unreadable_exceptions, n),
                        None => (&mut t.unreadable_only_on, site),
                    };
                    if !name.starts_with('/') && !name.ends_with(".*") && unreadable(name) {
                        set.insert(name.to_lowercase());
                    }
                }
            }
            FilterType::Network => {
                let (exception, rest) = match line.strip_prefix("@@") {
                    Some(r) => (true, r),
                    None => (false, line),
                };
                let (pattern, options): (&str, Vec<&str>) = match rest.rfind('$') {
                    Some(i) => (&rest[..i], rest[i + 1..].split(',').collect()),
                    None => (rest, vec![]),
                };
                let named = |n: &str| options.iter().any(|o| o.trim_start_matches('~') == n);
                let types: Vec<&str> =
                    options.iter().map(|o| o.trim_start_matches('~')).filter(|o| TYPE_OPTIONS.contains(o)).collect();
                let regex = pattern.len() > 1 && pattern.starts_with('/') && pattern.ends_with('/');
                let domains: Vec<&str> =
                    options.iter().filter_map(|o| o.strip_prefix("domain=")).flat_map(|d| d.split('|')).collect();
                let sites = domains.iter().any(|d| !d.trim_start_matches('~').starts_with('/'));
                let slow = regex && {
                    let counts = pattern.split('{').skip(1).filter_map(|r| r.split([',', '}']).next()?.parse::<usize>().ok());
                    counts.into_iter().any(|n| n > 50)
                };
                if regex && !named("badfilter") {
                    if slow {
                        t.regexes.1 += 1;
                    } else {
                        t.regexes.0 += 1;
                    }
                }
                if named("badfilter") || regex {
                    continue;
                }
                if !exception && options.iter().any(|o| o.starts_with("redirect=")) {
                    if named("important") {
                        t.redirects.1 += 1;
                    } else {
                        t.redirects.0 += 1;
                    }
                }
                let refused_options = ["redirect", "rewrite", "redirect-rule", "csp", "removeparam", "to"];
                if !exception
                    && named("important")
                    && !named("match-case")
                    && !named("popup")
                    && !named("document")
                    && !options.iter().any(|o| refused_options.contains(&o.split('=').next().unwrap_or("")))
                {
                    t.important += 1;
                }
                if (named("match-case") || options.iter().any(|o| o.starts_with("to=")))
                    && !options.iter().any(|o| *o == "~document" || *o == "~doc")
                    && !options.iter().any(|o| refused_options[..5].contains(&o.split('=').next().unwrap_or("")))
                    && !options.iter().any(|o| o.strip_prefix("to=").is_some_and(|v| v.split('|').any(|n| n.starts_with('~'))))
                {
                    t.case_and_to += 1;
                }
                if options.iter().any(|o| *o == "~document" || *o == "~doc")
                    && !named("popup")
                    && !options.iter().any(|o| refused_options.contains(&o.split('=').next().unwrap_or("")))
                {
                    t.negated_documents += 1;
                }
                if exception && (named("generichide") || named("ghide")) {
                    t.generic_hides += 1;
                    continue;
                }
                for d in &domains {
                    let (set, name) = match d.strip_prefix('~') {
                        Some(n) => (&mut t.unreadable_exceptions, n),
                        None => (&mut t.unreadable_only_on, *d),
                    };
                    if !name.starts_with('/') && unreadable(name) {
                        set.insert(format!("*{}", name.to_lowercase()));
                    }
                }
                let refused = ["redirect", "rewrite", "redirect-rule", "csp", "removeparam", "generichide", "ghide", "to"];
                let positive: Vec<&str> = options.iter().copied().filter(|o| TYPE_OPTIONS.contains(o)).collect();
                let negated = options.iter().any(|o| o.strip_prefix('~').is_some_and(|o| TYPE_OPTIONS.contains(&o)));
                let unnamed = |o: &str| matches!(o, "object" | "object-subrequest" | "other" | "ping" | "beacon" | "websocket");
                let converts = !named("popup")
                    && !options.iter().any(|o| refused.contains(&o.split('=').next().unwrap_or("").trim_start_matches('~')))
                    && (positive.is_empty() || negated || !positive.iter().all(|o| unnamed(o)));
                let mut middle = pattern.strip_prefix("||").or(pattern.strip_prefix('|')).unwrap_or(pattern);
                middle = middle.strip_suffix('|').unwrap_or(middle).trim_matches('*');
                middle = middle.strip_suffix('^').unwrap_or(middle);
                if converts && middle.contains('^') {
                    let frames = named("subdocument") || named("frame") || (negated && !named("subdocument") && !named("frame"));
                    let several = positive.iter().filter(|o| !unnamed(o)).count() > 1 || negated;
                    t.separators += 1 + usize::from(frames && several && !PARTY_OPTIONS.iter().any(|p| named(p)));
                }
                let ours_only = |o: &str| NEW_TYPES.contains(&o);
                let named_by_brave = |o: &str| TYPE_OPTIONS.contains(&o) && !unnamed(o) && o != "all";
                let refused_by_both = named("popup")
                    || named("match-case")
                    || options.iter().any(|o| *o == "~document" || *o == "~doc")
                    || named("generichide")
                    || named("ghide")
                    || options.iter().any(|o| refused.contains(&o.split('=').next().unwrap_or("").trim_start_matches('~')));
                if !refused_by_both && (!positive.is_empty() || negated) && !named("all") {
                    fn canonical(o: &str) -> &str {
                        match o {
                            "css" => "stylesheet",
                            "xhr" => "xmlhttprequest",
                            "frame" => "subdocument",
                            "beacon" => "ping",
                            "object-subrequest" => "object",
                            "doc" => "document",
                            other => other,
                        }
                    }
                    let network = ["script", "image", "stylesheet", "object", "xmlhttprequest", "subdocument", "ping", "websocket", "font", "media", "other"];
                    let mut set: BTreeSet<&str> = positive.iter().map(|o| canonical(o)).collect();
                    if negated || !set.iter().any(|o| network.contains(o)) && !set.contains("popup") && !set.contains("document") {
                        set.extend(network);
                    }
                    for o in options.iter().filter_map(|o| o.strip_prefix('~')).filter(|o| TYPE_OPTIONS.contains(o)) {
                        set.remove(canonical(o));
                    }
                    if set.iter().any(|o| ours_only(o)) {
                        if set.iter().any(|o| named_by_brave(o)) {
                            t.new_types.1 += 1;
                        } else {
                            t.new_types.0 += 1;
                        }
                    }
                }
                let only_on: Vec<&str> = domains.iter().filter(|d| !d.starts_with(['~', '/'])).copied().collect();
                let star = |d: &str| d.contains('*') && !(d.ends_with(".*") && d.len() > 2 && !d[..d.len() - 2].contains('*'));
                let no_host = |d: &&str| d.is_empty() || star(d);
                if !options.contains(&"popup")
                    && ((!only_on.is_empty() && only_on.iter().all(no_host))
                        || domains.iter().any(|d| d.strip_prefix('~').is_some_and(star)))
                {
                    t.sites_dropped += 1;
                }
                let document = options.contains(&"document") || options.contains(&"doc");
                if document && !exception && types.iter().all(|&o| o == "document" || o == "doc") {
                    t.documents.0 += 1;
                }
                if exception && (document || options.contains(&"all")) && !named("popup") {
                    t.documents.1 += 1;
                    if options.iter().any(|o| o.starts_with("to=")) || options.contains(&"match-case") {
                        t.own_loads.0 += 1;
                    } else if sites && !matches!(pattern, "" | "*") {
                        t.own_loads.1 += 1;
                    } else if pattern == "||^" {
                        t.own_loads.2 += 1;
                    }
                }
                let both = domains.iter().any(|d| d.starts_with('~')) && domains.iter().any(|d| !d.starts_with('~') && !d.starts_with('/'));
                if options.contains(&"popup") && !both {
                    let split = (named("subdocument") || named("frame")) && !PARTY_OPTIONS.iter().any(|p| named(p));
                    let rules = 1 + usize::from(split);
                    t.popups.0 += 1;
                    t.popups.1 += rules;
                    t.popups.2 += if sites { rules } else { 0 };
                }
            }
        }
    }
    for (sites, selector) in &hides {
        let under = |name: &String| {
            t.unhides.iter().any(|(names, s)| {
                s == selector && names.iter().any(|e| e.len() > name.len() + 1 && e.ends_with(&format!(".{name}")))
            })
        };
        if sites.iter().any(|n| !n.starts_with('~') && under(n)) {
            t.under_a_site += 1;
        }
    }
    t
}
```

A rule of Brave's is kept if every "only on" name is one WebKit reads.

```rust
fn readable_by_webkit(rule: &Value) -> bool {
    match rule["trigger"].get("if-domain") {
        Some(Value::Array(names)) => names.iter().all(|n| n.as_str().is_some_and(webkit_reads_site_name)),
        _ => true,
    }
}
```

`brave_separators` rewrites each escaped caret (`\^`, read escape by
escape, so an escaped backslash before a `^` isn't one) in a rule's
`url-filter` as the separator class, and says whether it rewrote any.

```rust
fn brave_separators(rule: &mut Value) -> bool {
    let Some(url_filter) = rule["trigger"]["url-filter"].as_str() else {
        return false;
    };
    let mut out = String::new();
    let mut chars = url_filter.chars();
    let mut changed = false;
    while let Some(c) = chars.next() {
        if c != '\\' {
            out.push(c);
            continue;
        }
        match chars.next() {
            Some('^') => {
                out.push_str("[^a-zA-Z0-9_.%-]");
                changed = true;
            }
            Some(next) => {
                out.push('\\');
                out.push(next);
            }
            None => out.push('\\'),
        }
    }
    rule["trigger"]["url-filter"] = Value::String(out);
    changed
}
```

`brave_documents` takes Brave's blocks with an empty `resource-type` out
of their places and puts them at the end, in list order, with
`resource-type` `["document"]`. It gives the number it moved.

```rust
fn brave_documents(rules: &mut Vec<Value>) -> usize {
    let is_page = |r: &Value| {
        r["trigger"]["resource-type"].as_array().is_some_and(Vec::is_empty) && r["action"]["type"] == "block"
    };
    let (mut blocks, rest): (Vec<Value>, Vec<Value>) = rules.drain(..).partition(is_page);
    for r in &mut blocks {
        r["trigger"]["resource-type"] = serde_json::json!(["document"]);
    }
    let moved = blocks.len();
    *rules = rest;
    rules.extend(blocks);
    moved
}
```

`brave_page_exceptions` does the same for the exceptions that name
documents (Q5), after the page blocks, in list order. Each is found in
Brave's rules as Brave writes it: a page exception (`$document` alone)
with an empty `resource-type`, and one naming documents with other types
as the same filter without its `$document` (or `$all`), which is how
Brave's conversion reads it (it has no type for the page). Our converter
gives that rule (its rules for a filter with neither option are Brave's,
which the rest of this test checks), and it is taken out of Brave's once.
In its place at the end goes our rule for the filter as written; that our
rule is the right one is checked by the unit tests above, so this checks
where the rules go and that each was found. Pop-up exceptions are left to
`our_popups`, as Brave refuses them: those whose options, as written,
name `popup` (`$all` names every type, pop-ups among them, but Brave
converts it, and `our_popups` doesn't take it). Which filters are these is
`undoes_pages`'s, and their number is checked against the list's text
(`from_text`). It gives the number of filters it moved, and those whose
rule it couldn't find.

```rust
fn brave_page_exceptions(list: &str, rules: &mut Vec<Value>) -> (usize, Vec<String>) {
    let filters: Vec<NetworkFilter> = list
        .lines()
        .filter_map(|line| match parse_filter(line) {
            Some(ParsedLine::Network(f)) => Some(f),
            _ => None,
        })
        .collect();
    let bad: HashSet<FilterId> = filters.iter().filter(|f| f.badfilter).map(NetworkFilter::get_id).collect();
    let to_json = |r: Vec<CbRule>| -> Vec<Value> {
        r.into_iter().map(|r| normalized(serde_json::to_value(r).expect("a rule serializes"))).collect()
    };
    let (mut moved, mut missing, mut count) = (vec![], vec![], 0);
    for f in filters.iter().filter(|f| !f.badfilter && !bad.contains(&f.get_id())) {
        let options = f.raw_line.rfind('$').map_or("", |i| &f.raw_line[i + 1..]);
        if !undoes_pages(f) || options.split(',').any(|o| o == "popup") {
            continue;
        }
        let Ok(ours) = network_rules(f) else { continue };
        let ours = to_json(ours);
        let brave: Vec<Value> = if for_page(f) {
            ours.iter()
                .map(|r| {
                    let mut r = r.clone();
                    r["trigger"]["resource-type"] = serde_json::json!([]);
                    r
                })
                .collect()
        } else {
            let i = f.raw_line.rfind('$').unwrap_or(f.raw_line.len());
            let kept: Vec<&str> =
                f.raw_line[i + 1..].split(',').filter(|o| !matches!(*o, "document" | "doc" | "all")).collect();
            let line = if kept.is_empty() { f.raw_line[..i].to_string() } else { format!("{}${}", &f.raw_line[..i], kept.join(",")) };
            match NetworkFilter::parse(&line).ok().and_then(|g| network_rules(&g).ok()) {
                Some(r) => to_json(r),
                None => vec![],
            }
        };
        for b in &brave {
            match rules.iter().position(|r| r == b) {
                Some(at) => {
                    rules.remove(at);
                }
                None => missing.push(f.raw_line.to_string()),
            }
        }
        count += 1;
        moved.extend(ours);
    }
    rules.extend(moved);
    (count, missing)
}
```

`brave_hiding` takes Brave's element hiding rules (`css-display-none`)
out of their places and puts them at the end, after everything else, as
ours are in the hiding list, which `ours` gives after the blocking list
(T21 part C): first the generic ones (no `if-top-url` once their sites are
rewritten), then those for named sites, each in list order, as ours are
around the `$generichide` exceptions (which `our_generic_hides` takes out
of ours). It gives the number it moved. It is called after
`brave_documents` and `brave_page_exceptions`, which put the page blocks
and exceptions at the end of the blocking list.

```rust
fn brave_hiding(rules: &mut Vec<Value>) -> usize {
    let (hiding, rest): (Vec<Value>, Vec<Value>) =
        rules.drain(..).partition(|r| r["action"]["type"] == "css-display-none");
    let (generic, sites): (Vec<Value>, Vec<Value>) =
        hiding.into_iter().partition(|r| r["trigger"].get("if-top-url").is_none());
    let moved = generic.len() + sites.len();
    *rules = rest;
    rules.extend(generic);
    rules.extend(sites);
    moved
}
```

`brave_important` moves Brave's rules of the list's blocks marked
`$important` (which Brave converts as if the option were absent) to where
ours are: after the exceptions, before the first-party document exception
("An important filter isn't undone by an exception"). Each filter's rules
are found in Brave's as ours writes them alone (a filter `$important`
doesn't change), each once, and moved in list order. It gives the
filters moved, which is checked against the text (`important`), and the
filters whose rules it couldn't find.

```rust
fn brave_important(list: &str, rules: &mut Vec<Value>) -> (usize, Vec<String>) {
    let filters: Vec<NetworkFilter> = list
        .lines()
        .filter_map(|line| match parse_filter(line) {
            Some(ParsedLine::Network(f)) => Some(f),
            _ => None,
        })
        .collect();
    let bad: HashSet<FilterId> = filters.iter().filter(|f| f.badfilter).map(NetworkFilter::get_id).collect();
    let fp: Value = serde_json::from_str(FP_DOCUMENTS).expect("JSON");
    let (mut moved, mut count, mut missing) = (vec![], 0, vec![]);
    for f in filters.iter().filter(|f| !f.badfilter && !bad.contains(&f.get_id())) {
        if !f.mask.contains(NetworkFilterMask::IS_IMPORTANT)
            || f.mask.contains(NetworkFilterMask::IS_EXCEPTION)
            || f.opt_to.is_some()
            || f.mask.contains(NetworkFilterMask::MATCH_CASE)
        {
            continue;
        }
        let Ok(ours) = network_rules(f) else { continue };
        count += 1;
        for rule in ours {
            let rule = normalized(serde_json::to_value(rule).expect("a rule serializes"));
            match rules.iter().position(|r| *r == rule) {
                Some(at) => moved.push(rules.remove(at)),
                None => missing.push(f.raw_line.to_string()),
            }
        }
    }
    let at = rules.iter().position(|r| *r == fp).unwrap_or(rules.len());
    rules.splice(at..at, moved);
    (count, missing)
}
```

`our_regexes` takes out of our rules those of the list's full regular
expressions (`/.../`, pop-ups among them), which Brave refuses (each
filter's rules as `network_rules` writes it alone, each rule once): ours
against ours for what the rules are, which "Full regular expressions"
checks, and a probe against the originals; what this checks is that each
is there, and how many filters convert and how many are refused, against
the list's text (`regexes`). It gives those two counts, the rules taken
out, the rules it couldn't find, and each converted filter with its
expressions (`{"line", "exprs", "match_case"}`), which the test writes out
for each list alone (both together are the same filters again) for
`tests/blocklists.sh` to check against the originals on sampled
addresses (`tests/blocklists_regexes.py`, which "Full regular expressions"
does by hand for four filters). The test also writes our rules for the
two lists together, as the browser converts them (`combined.ours.json`),
whose every expression (`url-filter`, `if-top-url`, `unless-top-url`) the
script compiles with WebKit (`tests/blocklists_webkit.py`): WebKit refuses
a whole rule set over one expression outside its subset.

```rust
fn our_regexes(list: &str, ours: &mut Vec<Value>) -> ((usize, usize), usize, Vec<Value>, Vec<Value>) {
    let (mut converted, mut refused, mut taken, mut missing, mut written) = (0, 0, 0, vec![], vec![]);
    let lines: Vec<&str> = list.lines().map(str::trim).filter(|l| !l.contains('\0')).collect();
    let bad: HashSet<FilterId> = lines
        .iter()
        .filter_map(|l| match parse_filter(l) {
            Some(ParsedLine::Network(f)) if f.badfilter => Some(f.get_id()),
            _ => None,
        })
        .collect();
    for line in lines {
        let body = line.strip_prefix("@@").unwrap_or(line);
        let pattern = body.rfind('$').map_or(body, |i| &body[..i]);
        if !(pattern.len() > 1 && pattern.starts_with('/') && pattern.ends_with('/')) || detect_filter_type(line) != FilterType::Network {
            continue;
        }
        let options = body.rfind('$').map_or("", |i| &body[i + 1..]);
        if options.split(',').any(|o| o == "badfilter") {
            continue;
        }
        let Some(f) = NetworkFilter::parse(line).ok().filter(|f| !bad.contains(&f.get_id())) else {
            refused += 1;
            continue;
        };
        let Ok(rules) = network_rules(&f) else {
            refused += 1;
            continue;
        };
        converted += 1;
        let mut exprs: Vec<String> = vec![];
        for rule in rules {
            if !exprs.contains(&rule.trigger.url_filter) {
                exprs.push(rule.trigger.url_filter.clone());
            }
            let rule = normalized(serde_json::to_value(rule).expect("a rule serializes"));
            match ours.iter().position(|r| *r == rule) {
                Some(at) => {
                    ours.remove(at);
                    taken += 1;
                }
                None => missing.push(rule),
            }
        }
        written.push(serde_json::json!({"line": line, "exprs": exprs, "match_case": f.mask.contains(NetworkFilterMask::MATCH_CASE)}));
    }
    ((converted, refused), taken, missing, written)
}
```

`our_pages` takes out of our rules what each exception naming documents
(`undoes_pages`) gives beyond its rule in the blocking list, which
`brave_page_exceptions` checks: its rule for every load of its pages
(`on_its_pages`), in the blocking list and in the hiding list, and its
rule for its page's own load again in the hiding list, for documents only
(each filter's rules as `network_rules` writes it alone, through
`document_only`): ours against ours for what the
rules are, which "A filter for the page itself" checks; what this checks
is that each is there, and how many filters there are, against the text
(`documents`). The hiding list's are taken from the end, where it is, the
blocking list's from the first place found. It gives the filters and
rules it took out, and the rules it couldn't find.

```rust
fn our_pages(list: &str, ours: &mut Vec<Value>) -> ((usize, usize), Vec<Value>) {
    let filters: Vec<NetworkFilter> = list
        .lines()
        .filter_map(|line| match parse_filter(line) {
            Some(ParsedLine::Network(f)) => Some(f),
            _ => None,
        })
        .collect();
    let bad: HashSet<FilterId> = filters.iter().filter(|f| f.badfilter).map(NetworkFilter::get_id).collect();
    let to_json = |r: CbRule| normalized(serde_json::to_value(r).expect("a rule serializes"));
    let (mut converted, mut taken, mut missing) = (0, 0, vec![]);
    let mut take = |ours: &mut Vec<Value>, rule: Value, last: bool| {
        let at = if last { ours.iter().rposition(|r| *r == rule) } else { ours.iter().position(|r| *r == rule) };
        match at {
            Some(at) => {
                ours.remove(at);
                taken += 1;
            }
            None => missing.push(rule),
        }
    };
    for f in filters.iter().filter(|f| !f.badfilter && !bad.contains(&f.get_id()) && undoes_pages(f)) {
        let Ok(rules) = network_rules(f) else { continue };
        converted += 1;
        let pages = on_its_pages(f).ok().map(to_json);
        if let Some(pages) = &pages {
            take(ours, pages.clone(), true);
        }
        for rule in rules.iter().filter_map(document_only).rev() {
            take(ours, to_json(rule), true);
        }
        if let Some(pages) = pages {
            take(ours, pages, false);
        }
    }
    ((converted, taken), missing)
}
```

`our_own_loads` gives, of the same exceptions, how many fall back to their
rules for their page's own load (`on_its_pages`'s `OwnLoad`), by reason,
in `own_loads`' order, and the lines of those it couldn't write a rule
for, which the full-list check prints if they aren't as many as the
list's text gives.

```rust
fn our_own_loads(list: &str) -> ((usize, usize, usize), Vec<String>) {
    let lines: Vec<(&str, NetworkFilter)> = list
        .lines()
        .filter_map(|line| match parse_filter(line) {
            Some(ParsedLine::Network(f)) => Some((line, f)),
            _ => None,
        })
        .collect();
    let bad: HashSet<FilterId> = lines.iter().filter(|(_, f)| f.badfilter).map(|(_, f)| f.get_id()).collect();
    let (mut counts, mut unwritable) = ((0, 0, 0), vec![]);
    for (line, f) in lines.iter().filter(|(_, f)| !f.badfilter && !bad.contains(&f.get_id()) && undoes_pages(f)) {
        if network_rules(f).is_err() {
            continue;
        }
        match on_its_pages(f) {
            Ok(_) => (),
            Err(OwnLoad::ToOrCase) => counts.0 += 1,
            Err(OwnLoad::SitesAndPattern) => counts.1 += 1,
            Err(OwnLoad::Unwritable(e)) => {
                counts.2 += 1;
                unwritable.push(format!("{line} ({e:?})"));
            }
        }
    }
    (counts, unwritable)
}
```

`our_generic_hides` takes out of our rules those of the list's
`$generichide` exceptions, which Brave refuses (each filter's rules as
`network_rules` writes it alone, each rule once): ours against ours for
what the rules are, which "A page's generic hiding switched off" checks;
what this checks is that each is there, and how many there are, against
the list's text (`generic_hides`). It gives the filters and rules it took
out, and the rules it couldn't find.

```rust
fn our_generic_hides(list: &str, ours: &mut Vec<Value>) -> ((usize, usize), Vec<Value>) {
    our_filters_rules(list, ours, |f| f.mask.contains(NetworkFilterMask::GENERIC_HIDE))
}
```

`our_filters_rules` does that for the filters `which` picks
(`our_negated_documents` for those with `$~document`, which Brave refuses
too: "Types Brave writes no name for"; `our_case_and_to` for those with
`$match-case` or `$to=`, but full regular expressions: "Case, and the
request's host"; `our_redirects` for the `$redirect=` blocks, which Brave
refuses, and ours converts as plain blocks but for those marked
`$important`, which it refuses, so they have no rules to take out: "A
redirect filter"; the first two leave the redirect filters to the
third).

```rust
fn our_negated_documents(list: &str, ours: &mut Vec<Value>) -> ((usize, usize), Vec<Value>) {
    our_filters_rules(list, ours, |f| f.negates_document && !f.redirect)
}

fn our_case_and_to(list: &str, ours: &mut Vec<Value>) -> ((usize, usize), Vec<Value>) {
    our_filters_rules(list, ours, |f| {
        f.regex.is_none()
            && !f.negates_document
            && !f.redirect
            && (f.opt_to.is_some() || f.mask.contains(NetworkFilterMask::MATCH_CASE))
    })
}

fn our_redirects(list: &str, ours: &mut Vec<Value>) -> ((usize, usize), Vec<Value>) {
    our_filters_rules(list, ours, |f| f.redirect && f.regex.is_none())
}

fn our_filters_rules(list: &str, ours: &mut Vec<Value>, which: fn(&NetworkFilter) -> bool) -> ((usize, usize), Vec<Value>) {
    let filters: Vec<NetworkFilter> = list
        .lines()
        .filter_map(|line| match parse_filter(line) {
            Some(ParsedLine::Network(f)) => Some(f),
            _ => None,
        })
        .collect();
    let bad: HashSet<FilterId> = filters.iter().filter(|f| f.badfilter).map(NetworkFilter::get_id).collect();
    let (mut converted, mut taken, mut missing) = (0, 0, vec![]);
    for f in filters.iter().filter(|f| !f.badfilter && !bad.contains(&f.get_id())) {
        if !which(f) {
            continue;
        }
        let Ok(rules) = network_rules(f) else { continue };
        converted += 1;
        for rule in rules {
            let rule = normalized(serde_json::to_value(rule).expect("a rule serializes"));
            match ours.iter().position(|r| *r == rule) {
                Some(at) => {
                    ours.remove(at);
                    taken += 1;
                }
                None => missing.push(rule),
            }
        }
    }
    ((converted, taken), missing)
}
```

`our_popups` takes out of our rules those of the list's `$popup` filters
(any whose options, as written, name `popup`: `$document,popup` among
them, and the exceptions), each filter's rules as `network_rules` writes it alone, each
rule once, from the first place it is found. A filter a `$badfilter`
cancels, or that doesn't convert, has none. It gives how many filters
converted and how many rules it took out, and the rules it couldn't find.

```rust
fn our_popups(list: &str, ours: &mut Vec<Value>) -> ((usize, usize, usize), Vec<Value>) {
    let filters: Vec<NetworkFilter> = list
        .lines()
        .filter_map(|line| match parse_filter(line) {
            Some(ParsedLine::Network(f)) => Some(f),
            _ => None,
        })
        .collect();
    let bad: HashSet<FilterId> = filters.iter().filter(|f| f.badfilter).map(NetworkFilter::get_id).collect();
    let mut converted = 0;
    let mut openers = 0;
    let mut wanted: std::collections::HashMap<String, usize> = std::collections::HashMap::new();
    for f in filters.iter().filter(|f| !f.badfilter && !bad.contains(&f.get_id())) {
        let options = f.raw_line.rfind('$').map_or("", |i| &f.raw_line[i + 1..]);
        if !options.split(',').any(|o| o == "popup") || f.regex.is_some() {
            continue;
        }
        let Ok(rules) = network_rules(f) else { continue };
        converted += 1;
        for rule in rules {
            openers += usize::from(rule.trigger.if_top_url.is_some() || rule.trigger.unless_top_url.is_some());
            let rule = normalized(serde_json::to_value(rule).expect("a rule serializes"));
            *wanted.entry(rule.to_string()).or_insert(0) += 1;
        }
    }
    let before = ours.len();
    ours.retain(|r| match wanted.get_mut(&r.to_string()) {
        Some(n) if *n > 0 => {
            *n -= 1;
            false
        }
        _ => true,
    });
    let mut missing: Vec<Value> = wanted
        .into_iter()
        .filter(|(_, n)| *n > 0)
        .map(|(r, _)| serde_json::from_str(&r).expect("a rule we wrote is JSON"))
        .collect();
    missing.sort_by_key(Value::to_string);
    ((converted, before - ours.len(), openers), missing)
}
```

`brave_unhide` does to Brave's rules what ours does with a hiding
exception (`#@#`, "A hiding exception undoes the hiding it names"), from
the exceptions the list's text has (`from_text`'s `unhides`: each one's
sites, lowercased and as punycode, entities and AdGuard's regular
expressions left out, and its selector), written apart from the
converter's. First it takes out the rule Brave writes for each (a hiding
rule of its selector with its sites as `unless-domain`), once each. Then,
for every hiding rule of a selector with exceptions, it takes the
exceptions' names that WebKit can read out of the rule: added after the
rule's own `unless-domain` names, if it has no `if-domain`; otherwise each
`if-domain` name an exception covers (the name or a subdomain of it) is
dropped, and a rule left with none is dropped. A rule left with a name
that has an exception under it (`yahoo.com##.ads` with
`gemini.yahoo.com#@#.ads`) is given ours's expressions for its names, by
`top_sites` itself: ours against ours, for that rule's sites; what those
expressions match is checked on addresses ("A hiding exception under a
filter's site"). It gives how many of Brave's rules for exceptions it took
out and how many rules had a name with an exception under it, each checked
against the text's count.

```rust
fn brave_unhide(unhides: &[(Vec<String>, String)], rules: &mut Vec<Value>) -> (usize, usize) {
    let hides = |r: &Value, selector: &str| r["action"]["type"] == "css-display-none" && r["action"]["selector"] == selector;
    let mut removed = 0;
    for (names, selector) in unhides {
        let theirs = serde_json::json!(names);
        let found = rules.iter().position(|r| {
            hides(r, selector) && r["trigger"].get("if-domain").is_none() && r["trigger"]["unless-domain"] == theirs
        });
        if let Some(at) = found {
            rules.remove(at);
            removed += 1;
        }
    }
    let mut excepted: std::collections::HashMap<&str, Vec<String>> = std::collections::HashMap::new();
    for (names, selector) in unhides {
        let list = excepted.entry(selector.as_str()).or_default();
        for name in names.iter().filter(|n| webkit_reads_site_name(n)) {
            if !list.contains(name) {
                list.push(name.clone());
            }
        }
    }
    let covered = |e: &str, n: &str| n == e || n.ends_with(&format!(".{e}"));
    let mut under = 0;
    rules.retain_mut(|r| {
        let Some(except) = r["action"]["selector"].as_str().and_then(|s| excepted.get(s)).filter(|_| r["action"]["type"] == "css-display-none")
        else {
            return true;
        };
        let except = except.clone();
        let Some(trigger) = r["trigger"].as_object_mut() else { return true };
        let names = |v: Option<&Value>| -> Option<Vec<String>> {
            v.and_then(Value::as_array).map(|a| a.iter().filter_map(Value::as_str).map(String::from).collect())
        };
        match names(trigger.get("if-domain")) {
            Some(only_on) => {
                let kept: Vec<String> = only_on.into_iter().filter(|n| !except.iter().any(|e| covered(e, n))).collect();
                if kept.is_empty() {
                    return false;
                }
                if kept.iter().any(|n| except.iter().any(|e| e.len() > n.len() && covered(n, e))) {
                    trigger.remove("if-domain");
                    let ours = top_sites(&Some(kept), true, &except).expect("expressions for a host");
                    trigger.insert("if-top-url".into(), serde_json::json!(ours));
                    under += 1;
                } else {
                    trigger.insert("if-domain".into(), serde_json::json!(kept));
                }
            }
            None => {
                let mut not_on = names(trigger.get("unless-domain")).unwrap_or_default();
                for e in &except {
                    if !not_on.contains(e) {
                        not_on.push(e.clone());
                    }
                }
                if !not_on.is_empty() {
                    trigger.insert("unless-domain".into(), serde_json::json!(not_on));
                }
            }
        }
        true
    });
    (removed, under)
}
```

`our_entities` takes out of our hiding rules what Brave's converter doesn't
write for an entity (`google.*`, "A site under any suffix"): it refuses a
hiding filter whose sites are all entities, and drops the entities beside
other sites. So each of our expressions of an entity's shape is taken out
of a hiding rule's sites, and a rule left with no sites of the kind it had
is taken out. (A network filter's entity Brave writes, as `*name.*`, and
`as_top_sites` rewrites it as ours does.) It gives how many rules it took
out and how many it trimmed, which are checked against the text's
(`entity_hides`).

```rust
fn our_entities(ours: &mut Vec<Value>) -> (usize, usize) {
    let shape = "\\.[^/:?#@][^/:?#@]*\\.?(:[0-9]*)?";
    let (mut dropped, mut trimmed) = (0, 0);
    ours.retain_mut(|r| {
        if r["action"]["type"] != "css-display-none" {
            return true;
        }
        let Some(trigger) = r["trigger"].as_object_mut() else { return true };
        for key in ["if-top-url", "unless-top-url"] {
            let Some(Value::Array(expressions)) = trigger.get_mut(key) else { continue };
            let before = expressions.len();
            expressions.retain(|e| !e.as_str().is_some_and(|e| e.contains(shape)));
            if expressions.len() == before {
                continue;
            }
            if expressions.is_empty() {
                dropped += 1;
                return false;
            }
            trimmed += 1;
        }
        true
    });
    (dropped, trimmed)
}
```

`our_types` takes out of our network rules the types Brave's converter
doesn't write ("Types Brave writes no name for": `other`, `websocket`),
and the rules
left with none, which Brave refuses. It gives how many it took out and
how many it trimmed, which are checked against the text's (`new_types`).

```rust
fn our_types(ours: &mut Vec<Value>) -> (usize, usize) {
    let (mut dropped, mut trimmed) = (0, 0);
    ours.retain_mut(|r| {
        if r["action"]["type"] == "css-display-none" {
            return true;
        }
        let Some(Value::Array(types)) = r["trigger"].get_mut("resource-type") else { return true };
        let before = types.len();
        types.retain(|t| t != "other" && t != "websocket");
        if types.len() == before {
            return true;
        }
        if types.is_empty() {
            dropped += 1;
            return false;
        }
        trimmed += 1;
        true
    });
    (dropped, trimmed)
}
```

`trim_exceptions` drops the exception names WebKit can't read from a rule
of Brave's, and the whole `unless-domain` if none is left. It gives the
names it dropped.

```rust
fn trim_exceptions(rule: &mut Value) -> Vec<String> {
    let Some(Value::Array(names)) = rule["trigger"].get_mut("unless-domain") else {
        return vec![];
    };
    let (kept, dropped): (Vec<Value>, Vec<Value>) =
        names.drain(..).partition(|n| n.as_str().is_some_and(webkit_reads_site_name));
    *names = kept;
    if names.is_empty() {
        rule["trigger"].as_object_mut().map(|t| t.remove("unless-domain"));
    }
    dropped.iter().map(|n| n.as_str().unwrap_or("").to_string()).collect()
}
```

```rust
#[test]
#[ignore = "needs the lists and Brave's rules in tests/blocklists/: run tests/blocklists.sh"]
fn the_current_lists_convert_as_brave_does() {
    let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/blocklists");
    let read = |file: &str| {
        std::fs::read_to_string(dir.join(file)).unwrap_or_else(|e| panic!("{file} in {}: {e}; run tests/blocklists.sh", dir.display()))
    };
    let lists = [read("easylist.txt"), read("easyprivacy.txt")];
    for (name, given) in [("easylist", &lists[..1]), ("easyprivacy", &lists[1..]), ("combined", &lists[..])] {
        let read = |ext: &str| read(&format!("{name}.{ext}"));
        // The text the counts are read from: the lists given, one after the
        // other, as Brave's reference for them was converted.
        let list = given.join("\n");
        let text = from_text(&list);
        let mut brave: Vec<Value> = match normalized(serde_json::from_str(&read("json")).expect("Brave's rules are JSON")) {
            Value::Array(a) => a,
            other => panic!("Brave's rules for {name} aren't a list: {other}"),
        };
        let renamed = {
            let mut all = Value::Array(std::mem::take(&mut brave));
            let renamed = brave_fetch(&mut all);
            brave = match normalized(all) {
                Value::Array(a) => a,
                _ => vec![],
            };
            renamed
        };
        let unhides = brave_unhide(&text.unhides, &mut brave);
        assert_eq!(unhides, (text.unhides.len(), text.under_a_site), "{name}: Brave's rules for hiding exceptions taken out, and its rules with a name that has an exception under it (left), aren't the list's hiding exceptions and such filters (right)");
        let (brave, dropped): (Vec<Value>, Vec<Value>) = brave.into_iter().partition(readable_by_webkit);
        let dropped_names: BTreeSet<String> = dropped
            .iter()
            .flat_map(|r| r["trigger"]["if-domain"].as_array().into_iter().flatten())
            .filter_map(|n| n.as_str().filter(|n| !webkit_reads_site_name(n)).map(String::from))
            .collect();
        assert_eq!(dropped_names, text.unreadable_only_on, "{name}: the unreadable names of the rules dropped from Brave's (left) aren't those the list's text has (right)");
        let mut brave = brave;
        let separators = brave.iter_mut().map(brave_separators).filter(|&changed| changed).count();
        let trimmed: Vec<(String, Vec<String>)> = brave
            .iter_mut()
            .filter_map(|r| {
                let names = trim_exceptions(r);
                (!names.is_empty()).then(|| (r["trigger"]["url-filter"].as_str().unwrap_or("").to_string(), names))
            })
            .collect();
        let trimmed_names: BTreeSet<String> = trimmed.iter().flat_map(|(_, n)| n.iter().cloned()).collect();
        assert_eq!(trimmed_names, text.unreadable_exceptions, "{name}: the names trimmed from Brave's rules as unreadable by WebKit (left) aren't the exception names the list's text has (right)");
        let before = brave.len();
        let sites = brave
            .iter()
            .filter(|r| ["if-domain", "unless-domain", "if-top-url"].iter().any(|k| r["trigger"].get(k).is_some()))
            .count();
        let mut brave: Vec<Value> = brave.into_iter().filter_map(as_top_sites).collect();
        let sites_dropped = before - brave.len();
        let (important, not_found) = brave_important(&list, &mut brave);
        assert_eq!(not_found, Vec::<String>::new(), "{name}: blocks marked $important whose rules aren't in Brave's");
        assert_eq!(important, text.important, "{name}: Brave's rules of blocks marked $important moved (left) aren't the list's (right)");
        let page_blocks = brave_documents(&mut brave);
        let (page_exceptions, not_found) = brave_page_exceptions(&list, &mut brave);
        assert_eq!(not_found, Vec::<String>::new(), "{name}: exceptions naming documents whose rule isn't in Brave's");
        let hiding = brave_hiding(&mut brave);
        let documents = (page_blocks, page_exceptions);
        assert_eq!(documents, text.documents, "{name}: Brave's rules for the page itself and the exceptions naming documents, (blocks, exceptions) (left), aren't the list's (right)");
        let mut ours = match ours(&given.iter().map(String::as_str).collect::<Vec<_>>()) {
            Value::Array(a) => a,
            other => panic!("our rules for {name} aren't a list: {other}"),
        };
        let all_ours = ours.len();
        if name == "combined" {
            let json = serde_json::to_string(&ours).expect("our rules serialize");
            std::fs::write(dir.join("combined.ours.json"), json).expect("our rules are written");
        }
        let (pages, missing) = our_pages(&list, &mut ours);
        assert_eq!(missing, Vec::<Value>::new(), "{name}: rules of our exceptions naming documents, for their pages' loads and in the hiding list, that aren't in our rules");
        assert_eq!(pages.0, text.documents.1, "{name}: our exceptions naming documents with rules for their pages' loads and in the hiding list (left) aren't the list's (right)");
        let (own_loads, unwritable) = our_own_loads(&list);
        assert_eq!(own_loads, text.own_loads, "{name}: our exceptions naming documents kept to their page's own load, ($to= or $match-case, sites and a pattern, a rule that can't be written: {unwritable:?}) (left), aren't the list's (right)");
        let entities = our_entities(&mut ours);
        assert_eq!(entities, text.entity_hides, "{name}: our hiding rules with entities, taken out (all entities) and trimmed (beside other sites) (left), aren't the list's hiding filters with entities (right)");
        let (regexes, regex_rules, missing, written) = our_regexes(&list, &mut ours);
        // Each list's, for tests/blocklists_regexes.py; both together's
        // would be the same filters again.
        if name != "combined" {
            let jsonl: String = written.iter().map(|w| format!("{w}\n")).collect();
            std::fs::write(dir.join(format!("{name}.regexes.jsonl")), jsonl).expect("the converted regular expressions are written");
        }
        assert_eq!(missing, Vec::<Value>::new(), "{name}: rules of our full regular expressions that aren't in our rules");
        assert_eq!(regexes, text.regexes, "{name}: our full regular expressions converted and refused (left) aren't the list's (right)");
        let (generic_hides, missing) = our_generic_hides(&list, &mut ours);
        assert_eq!(missing, Vec::<Value>::new(), "{name}: rules of our $generichide exceptions that aren't in our rules");
        assert_eq!(generic_hides, (text.generic_hides, text.generic_hides), "{name}: our $generichide exceptions converted and their rules taken out (left) aren't the list's (right)");
        let (popups, missing) = our_popups(&list, &mut ours);
        assert_eq!(missing, Vec::<Value>::new(), "{name}: rules of our pop-up filters that aren't in our rules");
        let (redirects, missing) = our_redirects(&list, &mut ours);
        assert_eq!(missing, Vec::<Value>::new(), "{name}: rules of our $redirect= blocks that aren't in our rules");
        assert_eq!(redirects.0, text.redirects.0, "{name}: our $redirect= blocks converted (left) aren't the list's not marked $important (right); those marked $important are refused ({})", text.redirects.1);
        let (case_and_to, missing) = our_case_and_to(&list, &mut ours);
        assert_eq!(missing, Vec::<Value>::new(), "{name}: rules of our $match-case and $to= filters that aren't in our rules");
        assert_eq!(case_and_to.0, text.case_and_to, "{name}: our $match-case and $to= filters converted (left) aren't the list's (right)");
        let (negated_documents, missing) = our_negated_documents(&list, &mut ours);
        assert_eq!(missing, Vec::<Value>::new(), "{name}: rules of our $~document filters that aren't in our rules");
        assert_eq!(negated_documents.0, text.negated_documents, "{name}: our $~document filters converted (left) aren't the list's (right)");
        let types = our_types(&mut ours);
        assert_eq!(types, text.new_types, "{name}: our rules with types Brave writes no name for, taken out (only those) and trimmed (beside others) (left), aren't the list's filters with such types (right)");
        assert_eq!(popups, text.popups, "{name}: our pop-up filters converted, their rules taken out, and those with the opener's sites, (filters, rules, opener rules) (left), aren't what the list's pop-up filters give (right)");
        let our_sites = ours.iter().filter(|r| r["trigger"].get("if-top-url").is_some() || r["trigger"].get("unless-top-url").is_some()).count();
        assert_eq!((sites - sites_dropped, sites_dropped), (our_sites, text.sites_dropped), "{name}: Brave's rules with sites rewritten as the top page's host, and those dropped (left), aren't as many as ours with sites and the list's filters whose sites can't be a host (right)");
        // Ours against ours (see below): the hiding moved is checked only
        // against our own hiding rules.
        let our_hiding = ours.iter().filter(|r| r["action"]["type"] == "css-display-none").count();
        assert_eq!(hiding, our_hiding, "{name}: Brave's element hiding rules moved (left) aren't as many as ours (right)");
        assert_eq!(separators, text.separators, "{name}: Brave's rules with a separator in the middle (left) aren't as many as the list's text gives (right)");
        // Ours against ours: these count our rules and Brave's after the
        // changes above, so they only check that the changes moved or
        // rewrote as many of Brave's rules as ours has; the counts checked
        // against the list's text (from_text) are those above.
        let our_separators = ours.iter().filter(|r| r["trigger"]["url-filter"].as_str().is_some_and(|f| f.contains(SEPARATOR))).count();
        assert_eq!(separators, our_separators, "{name}: Brave's rules with a separator in the middle (left) aren't as many as ours with the separator class (right)");
        assert!(brave.len() > 10_000, "{name}: only {} rules in the reference", brave.len());
        if let Some(i) = (0..ours.len().max(brave.len())).find(|&i| ours.get(i) != brave.get(i)) {
            panic!("{name}: rule {i} differs: ours {:?}, Brave's {:?} ({} rules ours, {} Brave's)",
                   ours.get(i), brave.get(i), ours.len(), brave.len());
        }
        let split = convert(&given.iter().map(String::as_str).collect::<Vec<_>>());
        let (in_blocking, in_hiding) = (split.blocking.len(), split.hiding.len());
        assert_eq!(in_blocking + in_hiding, all_ours, "{name}: the two lists' rules aren't all our rules");
        println!("{name}: {all_ours} rules ({in_blocking} in the blocking list, {} under WebKit's 150,000; {in_hiding} in the hiding list, {} under it), {} of them the same as Brave's less the {} dropped, {} with separators, {} trimmed, {} with sites as the top page's host, less the pop-up rules ({} dropped), {} hiding moved and {:?} for the page itself expected; {:?} (filters, rules, opener rules) for pop-ups; {:?} (Brave's rules for hiding exceptions taken out, rules with a name that has one under it); {:?} (our $generichide exceptions, their rules); {:?} (our hiding rules with entities taken out, trimmed); {:?} (our rules with types Brave writes no name for taken out, trimmed); {:?} (our full regular expressions converted, refused), {} rules; {} important blocks moved; {:?} (our $~document filters, their rules); {} of Brave's raw renamed fetch; {:?} (our exceptions naming documents, their rules for their pages and in the hiding list); {:?} (of those, kept to their page's own load: $to= or $match-case, sites and a pattern, unwritable); {:?} (our $redirect= blocks, their rules), {} $important ones refused",
                 150_000 - in_blocking as i64, 150_000 - in_hiding as i64, ours.len(), dropped.len(), separators, trimmed.len(), our_sites, sites_dropped, hiding, documents, popups, unhides, generic_hides, entities, types, regexes, regex_rules, important, negated_documents, renamed, pages, own_loads, redirects, text.redirects.1);
    }
}
```

`brave_page_exceptions` takes an `@@...$all` exception out of Brave's
rules, where Brave writes it as a rule for every type, and puts ours after
the page blocks, and the list's text counts it among the exceptions that
name documents. This fails if a list with one would fail the full-list
check: if it isn't found and moved, or isn't counted.

```rust
#[test]
fn an_all_exception_is_moved_and_counted() {
    let list = "||x.example^$document\n@@||x.example^$all";
    let exception = serde_json::json!({"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x\\.example"}});
    let mut brave = vec![exception.clone(), serde_json::json!({"marker": 1})];
    assert_eq!(brave_page_exceptions(list, &mut brave), (1, vec![]));
    assert_eq!(brave, vec![serde_json::json!({"marker": 1}), exception]);
    assert_eq!(from_text(list).documents, (1, 1));
}
```

None of today's lists has a `$match-case` or `$to=` filter, so the
full-list check can't show that it takes their rules out of ours and
counts them. This fails if a list with one of each would fail it: a rule
of theirs left in ours, or a count that isn't the text's.

```rust
#[test]
fn case_and_to_filters_are_taken_out_and_counted() {
    let list = "/ads/*$to=cdn.example\n/AdX$match-case\n||x.example^\n/b/*$to=~c.example";
    let mut rules = ours(&[list]).as_array().cloned().expect("rules");
    let before = rules.len();
    let ((filters, taken), missing) = our_case_and_to(list, &mut rules);
    assert_eq!((filters, taken, missing), (2, 3, vec![]));
    assert_eq!(before - rules.len(), 3);
    assert_eq!(from_text(list).case_and_to, 2);
}
```

## What the lists lose (a measurement)

D102 asks what WebKit's rules can't do with EasyList and EasyPrivacy. This
is the converter's half of the answer: every line of a list, counted by
what became of it, and every filter that isn't converted counted by its
reason (the error the parser or the conversion gives, by its name in the
code). It measures and checks nothing: it is ignored by `cargo test` and
run by `tests/measure/blocklist-losses.sh`, which reads its output, and
`docs/measurements-m4.md` holds the latest results. WebKit's half, the
rules it skips while compiling, is measured by that script from the rules
written here.

`tally` is the measurement for one list, as counts by key. A line is
empty, not a filter (a comment, a header, AdGuard's `$$`), skipped for a
NUL (D129), or a network or cosmetic filter. A hiding exception (`#@#`)
is counted by whether any hiding filter of its selector is in the list:
it has no rule of its own, and takes its sites out of those. A filter either doesn't parse
(`parse`), is cancelled by a `$badfilter` or is one (`badfilter`), can't
be a rule (`unconvertible`), or is converted. For an unrecognised option,
the option's name is counted too, which is what the reason hides.

Among the converted network filters, the parts the rules lose without
skipping the filter are counted from the line as written (`converted,
lost`): a type WebKit has no name for alongside ones it has (it is
dropped); `$important`, which has no WebKit rule (WebKit's rules have no
priority; the conversion places its blocks after the exceptions instead,
"An important filter isn't undone by an exception", which this count
doesn't tell apart); `$method`, which has no WebKit rule and is ignored
(the filter applies to every method); a regular expression among the `$domain=` names
(dropped); and an exception name WebKit can't read (dropped, D134). Among the converted cosmetic
filters, the same is counted for their sites: an exception name IDNA
refuses (dropped, CA-P3; an "only on" one refuses the filter), AdGuard's
regular expression beside usable sites (dropped), and an exception name WebKit can't read (dropped, D134).

```rust
fn tally(list: &str) -> std::collections::BTreeMap<String, usize> {
    let mut counts = std::collections::BTreeMap::new();
    let mut add = |key: String| *counts.entry(key).or_insert(0) += 1;
    let mut network = vec![];
    let mut cosmetic = vec![];
    for line in list.lines() {
        add("lines".into());
        let filter = line.trim();
        if filter.is_empty() {
            add("not a filter: empty".into());
            continue;
        }
        if filter.contains('\0') {
            add("skipped: a NUL (D129)".into());
            continue;
        }
        match detect_filter_type(filter) {
            FilterType::NotSupported => add("not a filter: comment, header or $$".into()),
            FilterType::Network => match NetworkFilter::parse(filter) {
                Ok(f) => network.push(f),
                Err(e) => {
                    if e == NetworkFilterError::UnrecognisedOption {
                        add(format!("network: parse: UnrecognisedOption: {}", unrecognised_option(filter)));
                    }
                    add(format!("network: parse: {e:?}"));
                }
            },
            FilterType::Cosmetic => match CosmeticFilter::parse(filter) {
                Ok(f) => cosmetic.push(f),
                Err(e) => add(format!("cosmetic: parse: {e:?}")),
            },
        }
    }
    let excepted = hiding_exceptions(&cosmetic);
    let hidden: HashSet<&str> = cosmetic.iter().filter(|f| !f.unhide).map(|f| f.selector).collect();
    for f in &cosmetic {
        if f.unhide {
            add(if hidden.contains(f.selector) {
                "cosmetic: exception (#@#), taken out of its selector's hiding".into()
            } else {
                "cosmetic: exception (#@#), no hiding of its selector".into()
            });
            continue;
        }
        match cosmetic_rule(f, excepted.get(f.selector).map_or(&[][..], Vec::as_slice)) {
            Ok(_) => {
                add("cosmetic: converted".into());
                for lost in cosmetic_lost_parts(f) {
                    add(format!("cosmetic: converted, lost: {lost}"));
                }
            }
            Err(e) => add(format!("cosmetic: unconvertible: {e:?}")),
        }
    }
    let bad: HashSet<FilterId> = network.iter().filter(|f| f.badfilter).map(NetworkFilter::get_id).collect();
    for f in &network {
        if f.badfilter {
            add("network: badfilter: the $badfilter itself".into());
        } else if bad.contains(&f.get_id()) {
            add("network: badfilter: cancelled".into());
        } else {
            match network_rules(f) {
                Ok(_) => {
                    add("network: converted".into());
                    for lost in lost_parts(f.raw_line) {
                        add(format!("network: converted, lost: {lost}"));
                    }
                }
                Err(e) => add(format!("network: unconvertible: {e:?}")),
            }
        }
    }
    counts
}
```

`unrecognised_option` names the first option of a line that the parser
doesn't know, read as the parser reads options (after the last `$`, split
at commas), lowercased with any `~` and value taken off.

```rust
fn unrecognised_option(line: &str) -> String {
    let options = line.rfind('$').map_or("", |i| &line[i + 1..]);
    options
        .split(',')
        .find(|o| parse_filter_options(o).err() == Some(NetworkFilterError::UnrecognisedOption))
        .map(|o| o.trim_start_matches('~').split('=').next().unwrap_or("").to_lowercase())
        .unwrap_or_else(|| "(none found alone)".into())
}
```

`lost_parts` lists what a converted network filter's rules lose, from its
options as written: a type WebKit has no name for, named positively
alongside others (a filter with only those isn't converted); `$important`;
`$method`; a regular expression among the `$domain=` names; an exception
name WebKit can't read.

```rust
fn lost_parts(line: &str) -> Vec<&'static str> {
    let options = line.rfind('$').map_or("", |i| &line[i + 1..]);
    let mut lost = vec![];
    for o in options.split(',') {
        let (name, value) = o.split_once('=').unwrap_or((o, ""));
        match name {
            "object" | "object-subrequest" => {
                lost.push("a type WebKit has no name for")
            }
            "important" => lost.push("$important (no priority in WebKit's rules)"),
            "method" => lost.push("$method (WebKit's rules can't name a method)"),
            "domain" | "from" => {
                for d in value.split('|') {
                    let d = d.strip_prefix('~').map(|n| (true, n)).unwrap_or((false, d));
                    if d.1.starts_with('/') {
                        lost.push("a regular expression among the $domain= names");
                    } else if d.0 && !webkit_reads_site_name(&format!("*{}", ascii_name(d.1))) {
                        lost.push("an exception name WebKit can't read (D134)");
                    }
                }
            }
            _ => (),
        }
    }
    lost.sort_unstable();
    lost.dedup();
    lost
}
```

A name as the conversion writes it before checking it: lowercased, and
as punycode if it isn't ASCII (an IDNA refusal is left as it is, and so
counts as unreadable).

```rust
fn ascii_name(name: &str) -> String {
    let lower = name.to_lowercase();
    if lower.is_ascii() { lower } else { idna::domain_to_ascii(&lower).unwrap_or(lower) }
}
```

`cosmetic_lost_parts` lists what a converted cosmetic filter's rule loses
from its sites, read as `cosmetic_rule` reads them.

```rust
fn cosmetic_lost_parts(f: &CosmeticFilter) -> Vec<&'static str> {
    use CosmeticFilterLocationType as L;
    let mut lost = vec![];
    for (kind, name) in locations_before_sharp(f.raw_line, f.sharp_index) {
        match kind {
            L::Unsupported => lost.push("an AdGuard regular expression among the sites"),
            L::Entity | L::NotEntity | L::Hostname => (),
            L::NotHostname => match idna::domain_to_ascii(name) {
                Err(_) => lost.push("an exception name IDNA refuses (dropped, CA-P3)"),
                Ok(n) if !webkit_reads_site_name(&n) => lost.push("an exception name WebKit can't read (D134)"),
                Ok(_) => (),
            },
        }
    }
    lost.sort_unstable();
    lost.dedup();
    lost
}
```

The measurement reads the lists `tests/blocklists.sh` puts in
`tests/blocklists/`, prints each list's counts as one line of JSON after
`LOSSES <name> `, and writes the list's converted rules beside it
(`<name>.rules.json`) for the compile half. It also prints the rule count,
which must be what `convert` gives.

```rust
#[test]
#[ignore = "a measurement: run tests/measure/blocklist-losses.sh"]
fn what_the_current_lists_lose() {
    let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/blocklists");
    for name in ["easylist", "easyprivacy"] {
        let path = dir.join(format!("{name}.txt"));
        let list = std::fs::read_to_string(&path)
            .unwrap_or_else(|e| panic!("{}: {e}; run tests/measure/blocklist-losses.sh", path.display()));
        let mut counts = tally(&list);
        let rules = joined(convert(&[&list]));
        counts.insert("rules".into(), rules.len());
        let json = serde_json::to_string(&rules).expect("rules serialize");
        std::fs::write(dir.join(format!("{name}.rules.json")), json).expect("the rules are written");
        println!("LOSSES {name} {}", serde_json::to_string(&counts).expect("counts serialize"));
    }
}
```

# What the lists mean, judged as WebKit would (T24)

The tests above compare rules with the ones Brave's converter writes. The
tests in this part don't: they come from the lists' documented syntax
(Adblock Plus's "How to write filters" and uBlock Origin's static filter
syntax) and WebKit's documented rule format, and from the decisions in
`WHY.md` about what a filter becomes. They judge the rules by what WebKit
would do with them, not by how they are written, so any converter that
means the same thing passes, whatever expressions it writes and in
whatever order, as long as the order gives that meaning. They use nothing
of the converter but `convert` and the JSON its rules serialize to.

Each test converts a list, then asks of the rules, as WebKit would, whether
a given load is blocked, or whether a selector is hidden on a given page.
Every rule each test gets is also checked to be one WebKit reads (fields
WebKit accepts, expressions in its subset), so a test of a filter kind is
also a test that its rules are valid.

## A load, as WebKit judges it

A load is an address, its kind, and the top page it is made from. The kinds
are the loads WebKit types differently: the page itself (a top-level
document), a frame's page, an image, a style sheet, a script, a font,
media, a `fetch()` or XHR, a WebSocket, a beacon (`navigator.sendBeacon`,
which WebKit types as other), a ping (`<a ping>`), another load WebKit
types as other (a web app manifest, say), a pop-up opened by
`window.open` (judged with the opener as its top page), and an SVG
document loaded as a resource.

```rust
#[derive(Clone, Copy, Debug, PartialEq)]
enum WkType {
    Page,
    Frame,
    Image,
    Style,
    Script,
    Font,
    Media,
    Fetch,
    Socket,
    Beacon,
    Ping,
    Other,
    Popup,
    Svg,
}

#[derive(Clone, Debug)]
struct WkLoad {
    url: String,
    kind: WkType,
    top: String,
}
```

`from` is a load a page makes; `visit` is the page itself, typed or
followed by the user; `popup` is a window a page opens.

```rust
fn from(top: &str, kind: WkType, url: &str) -> WkLoad {
    WkLoad { url: url.into(), kind, top: top.into() }
}

fn visit(url: &str) -> WkLoad {
    WkLoad { url: url.into(), kind: WkType::Page, top: url.into() }
}

fn popup(opener: &str, url: &str) -> WkLoad {
    WkLoad { url: url.into(), kind: WkType::Popup, top: opener.into() }
}
```

The `resource-type` names that match a load of each kind, from WebKit's
documented list and WebKitGTK 2.52.6 and Safari 16.0's
`readResourceType`, as the converter audit read and probed them
(`m5/converter-skips-audit.md`): `raw` is fetches, WebSockets, beacons and
pings; `other` is beacons and pings (and other loads); `document` is the
page and a frame's page alike; `child-document` (WebKitGTK only) is a
frame's page.

```rust
fn type_names(kind: WkType) -> &'static [&'static str] {
    match kind {
        WkType::Page => &["document"],
        WkType::Frame => &["document", "child-document"],
        WkType::Image => &["image"],
        WkType::Style => &["style-sheet"],
        WkType::Script => &["script"],
        WkType::Font => &["font"],
        WkType::Media => &["media"],
        WkType::Fetch => &["fetch", "raw"],
        WkType::Socket => &["websocket", "raw"],
        WkType::Beacon | WkType::Other => &["other", "raw"],
        WkType::Ping => &["ping", "other", "raw"],
        WkType::Popup => &["popup"],
        WkType::Svg => &["svg-document"],
    }
}
```

A load is third-party when its site (its registrable domain, by the public
suffix list) isn't its top page's, as WebKit's `load-type` judges it.

```rust
fn site_of(url: &str) -> String {
    let parsed = url::Url::parse(url).unwrap_or_else(|e| panic!("{url}: {e}"));
    let host = parsed.host_str().unwrap_or_default().trim_end_matches('.').to_string();
    psl::domain_str(&host).unwrap_or(&host).to_string()
}

fn third_party(load: &WkLoad) -> bool {
    site_of(&load.url) != site_of(&load.top)
}
```

A rule's expression is matched as WebKit matches it: anywhere in the
address unless anchored, and without regard to case unless the rule says
`url-filter-is-case-sensitive`. The top page's conditions are matched
without regard to case. (WebKit's expressions are a subset of the `regex`
crate's syntax, checked by `webkit_reads` below, so the crate reads them as
WebKit does.)

```rust
fn expression_matches(expression: &str, text: &str, case_sensitive: bool) -> bool {
    let flags = if case_sensitive { "" } else { "(?i)" };
    regex::Regex::new(&format!("{flags}{expression}")).unwrap_or_else(|e| panic!("{expression}: {e}")).is_match(text)
}
```

`if-domain` and `unless-domain` are matched as WebKit reads them (WebKitGTK
2.52.6's `getDomainList`, Q46): a `scheme://name` anywhere in the top page's
address, and with a leading `*`, the name or any name ending in `.name`.
They are here only so that rules using them are judged as WebKit would
judge them; Q46's test below fails on any.

```rust
fn domain_matches(name: &str, top: &str) -> bool {
    let (name, subdomains) = match name.strip_prefix('*') {
        Some(n) => (n, "([^/]*\\.)*"),
        None => (name, ""),
    };
    expression_matches(&format!("[a-z][a-z+.-]*://{subdomains}{}[:/]", regex::escape(name)), top, false)
}
```

A trigger matches a load if every condition it has holds.

```rust
fn names(v: &Value) -> Vec<&str> {
    v.as_array().map(|a| a.iter().filter_map(Value::as_str).collect()).unwrap_or_default()
}

fn trigger_matches(trigger: &Value, load: &WkLoad) -> bool {
    let case = trigger["url-filter-is-case-sensitive"] == Value::Bool(true);
    let url_filter = trigger["url-filter"].as_str().unwrap_or_default();
    if !expression_matches(url_filter, &load.url, case) {
        return false;
    }
    if let Some(types) = trigger.get("resource-type") {
        if !names(types).iter().any(|t| type_names(load.kind).contains(t)) {
            return false;
        }
    }
    if let Some(parties) = trigger.get("load-type") {
        let party = if third_party(load) { "third-party" } else { "first-party" };
        if !names(parties).contains(&party) {
            return false;
        }
    }
    if let Some(contexts) = trigger.get("load-context") {
        let context = if load.kind == WkType::Frame { "child-frame" } else { "top-frame" };
        if !names(contexts).contains(&context) {
            return false;
        }
    }
    let top = |key: &str| trigger.get(key).map(|v| names(v).iter().any(|e| expression_matches(e, &load.top, false)));
    let domain = |key: &str| trigger.get(key).map(|v| names(v).iter().any(|n| domain_matches(n, &load.top)));
    for (on, key) in [(true, top("if-top-url")), (false, top("unless-top-url")), (true, domain("if-domain")), (false, domain("unless-domain"))] {
        if key.is_some_and(|hit| hit != on) {
            return false;
        }
    }
    true
}
```

A list's actions for a load are those of its rules that match, in order,
each `ignore-previous-rules` dropping every action before it (WebKit's
content rules: rules apply in order, and that action undoes what came
before it in the same list).

```rust
fn actions(rules: &[Value], load: &WkLoad) -> Vec<Value> {
    let mut kept = vec![];
    for rule in rules.iter().filter(|r| trigger_matches(&r["trigger"], load)) {
        if rule["action"]["type"] == "ignore-previous-rules" {
            kept.clear();
        } else {
            kept.push(rule["action"].clone());
        }
    }
    kept
}
```

## The rules WebKit reads

WebKit compiles a rule list all or nothing, so one rule it can't read
switches blocking off (D120). `webkit_reads` says why a rule isn't one
WebKit reads, on both systems the browser runs on (WebKitGTK 2.52 and
macOS 13's WebKit, Safari 16.0's sources, as the audit read them):

- a rule is an object with a `trigger` and an `action`, and nothing else;
- the action is `block`, `css-display-none` (with a non-empty `selector`,
  which no other action has), `ignore-previous-rules`, `block-cookies` or
  `make-https`: the actions WebKit runs for any list (`redirect` and
  `modify-headers` parse, but WebKit runs them only for lists granted
  active actions, which the browser can't grant: the audit's L1 and C1);
- the trigger has a non-empty `url-filter` and only the fields WebKit
  documents and both versions have: `url-filter-is-case-sensitive` (a
  boolean), `resource-type` (names both versions have; not
  `child-document`, which Safari 16.0 lacks), `load-type`, `load-context`,
  and at most one site condition (`if-domain`, `unless-domain`,
  `if-top-url`, `unless-top-url`, `if-frame-url`): WebKit refuses a
  trigger with two; not `request-method`, which Safari 16.0 lacks and
  WebKitGTK 2.52.6 reads as the page's own method (the audit's L3), nor
  `unless-frame-url`, which Safari 16.0 lacks;
- each list in it is non-empty, of strings, and of known names;
- each expression (the `url-filter`, the top-page and frame conditions) is
  in WebKit's subset (`in_webkit_subset`).

```rust
const WK_TYPES: &[&str] = &[
    "document", "image", "style-sheet", "script", "font", "raw", "svg-document", "media", "popup", "ping", "fetch", "websocket", "other",
];

fn webkit_reads(rule: &Value) -> Result<(), String> {
    let object = rule.as_object().ok_or("not an object")?;
    if let Some(key) = object.keys().find(|k| *k != "trigger" && *k != "action") {
        return Err(format!("a field WebKit doesn't know: {key}"));
    }
    let action = rule["action"].as_object().ok_or("no action")?;
    let typ = action.get("type").and_then(Value::as_str).ok_or("an action with no type")?;
    if !["block", "css-display-none", "ignore-previous-rules", "block-cookies", "make-https"].contains(&typ) {
        return Err(format!("an action WebKit doesn't run for the browser's lists: {typ}"));
    }
    match (typ, action.get("selector")) {
        ("css-display-none", Some(Value::String(s))) if !s.trim().is_empty() => {}
        ("css-display-none", _) => return Err("css-display-none without a selector".into()),
        (_, Some(_)) => return Err("a selector on an action that isn't css-display-none".into()),
        _ => {}
    }
    if let Some(key) = action.keys().find(|k| *k != "type" && *k != "selector") {
        return Err(format!("an action field WebKit doesn't know: {key}"));
    }
    let trigger = rule["trigger"].as_object().ok_or("no trigger")?;
    let url_filter = trigger.get("url-filter").and_then(Value::as_str).ok_or("no url-filter")?;
    in_webkit_subset(url_filter).map_err(|e| format!("url-filter {url_filter:?}: {e}"))?;
    let conditions = ["if-domain", "unless-domain", "if-top-url", "unless-top-url", "if-frame-url"];
    let mut seen = 0;
    for (key, value) in trigger {
        let list = || -> Result<Vec<&str>, String> {
            let a = value.as_array().ok_or(format!("{key} isn't a list"))?;
            let strings: Vec<&str> = a.iter().filter_map(Value::as_str).collect();
            if a.is_empty() || strings.len() != a.len() || strings.iter().any(|s| s.is_empty()) {
                return Err(format!("{key} is empty, or has something that isn't a name"));
            }
            Ok(strings)
        };
        match key.as_str() {
            "url-filter" => {}
            "url-filter-is-case-sensitive" if value.is_boolean() => {}
            "resource-type" => {
                if let Some(t) = list()?.into_iter().find(|t| !WK_TYPES.contains(t)) {
                    return Err(format!("a resource type both versions don't have: {t}"));
                }
            }
            "load-type" => {
                if list()?.iter().any(|t| *t != "first-party" && *t != "third-party") {
                    return Err("an unknown load-type".into());
                }
            }
            "load-context" => {
                if list()?.iter().any(|t| *t != "top-frame" && *t != "child-frame") {
                    return Err("an unknown load-context".into());
                }
            }
            k if conditions.contains(&k) => {
                seen += 1;
                for name in list()? {
                    if name.contains('\0') || !name.is_ascii() {
                        return Err(format!("{key} name {name:?} WebKit can't read"));
                    }
                    if k.ends_with("-url") {
                        in_webkit_subset(name).map_err(|e| format!("{key} {name:?}: {e}"))?;
                    }
                }
            }
            other => return Err(format!("a trigger field WebKit doesn't read on both systems: {other}")),
        }
    }
    if seen > 1 {
        return Err("more than one site condition in a trigger".into());
    }
    Ok(())
}
```

WebKit's expressions are a subset of regular expressions (its documented
`url-filter` syntax; WebKitGTK 2.52.6's `URLFilterParser`, whose refusals
the audit's K probe saw): ASCII only; `.`, `*`, `+`, `?`, groups and
classes (with ranges, and `^` for "not"); `\` before a character that isn't
a letter or digit; `^` only at the start and `$` only at the end. No
alternation (`|`), no counted repeats (`{n,m}`), no escapes such as `\d`,
`\w`, `\b` or back references, no `(?` groups. An empty expression is
refused too (D125). This says why an expression isn't in it, and also
checks the `regex` crate reads it, as the matcher above needs.

```rust
fn in_webkit_subset(expression: &str) -> Result<(), String> {
    if expression.is_empty() {
        return Err("empty".into());
    }
    if !expression.is_ascii() || expression.chars().any(|c| c.is_ascii_control()) {
        return Err("a character that isn't printable ASCII".into());
    }
    let chars: Vec<char> = expression.chars().collect();
    let mut in_class = false;
    let mut i = 0;
    while i < chars.len() {
        let c = chars[i];
        match c {
            '\\' => {
                let next = *chars.get(i + 1).ok_or("a trailing backslash")?;
                if next.is_ascii_alphanumeric() {
                    return Err(format!("the escape \\{next}"));
                }
                i += 1;
            }
            _ if in_class => {
                if c == ']' {
                    in_class = false;
                }
            }
            '[' => {
                in_class = true;
                if chars.get(i + 1) == Some(&'^') {
                    i += 1;
                }
            }
            '|' => return Err("alternation".into()),
            '{' | '}' => return Err("a counted repeat".into()),
            '(' if chars.get(i + 1) == Some(&'?') => return Err("a (? group".into()),
            '^' if i != 0 => return Err("^ not at the start".into()),
            '$' if i != chars.len() - 1 => return Err("$ not at the end".into()),
            _ => {}
        }
        i += 1;
    }
    if in_class {
        return Err("an unclosed class".into());
    }
    regex::Regex::new(expression).map(|_| ()).map_err(|e| format!("not a regular expression: {e}"))
}
```

The checker is checked on a few expressions, so that one that read
everything, or nothing, can't pass the tests that use it.

```rust
#[test]
fn the_subset_checker_reads_webkits_subset() {
    for good in [r"^[^:]+:(//)?([^/]+\.)?ads\.example([^a-zA-Z0-9_.%-].*)?$", r"/ad-.*\.js", "^https?://", r"\?x=[^a-z]+$", ".*"] {
        assert_eq!(in_webkit_subset(good), Ok(()), "{good}");
    }
    for bad in ["", "a|b", "a{2}", r"\d", r"a\b", "(?:a)", "a^b", "a$b", "é", "a\u{0}", "[ab", r"(a)\1"] {
        assert!(in_webkit_subset(bad).is_err(), "{bad:?} is read");
    }
    let rule = |trigger: Value| serde_json::json!({"action": {"type": "block"}, "trigger": trigger});
    assert_eq!(webkit_reads(&rule(serde_json::json!({"url-filter": "x", "resource-type": ["script"], "if-top-url": ["^https://a/"]}))), Ok(()));
    for bad in [
        serde_json::json!({"url-filter": ""}),
        serde_json::json!({"url-filter": "x", "resource-type": []}),
        serde_json::json!({"url-filter": "x", "resource-type": ["object"]}),
        serde_json::json!({"url-filter": "x", "resource-type": ["child-document"]}),
        serde_json::json!({"url-filter": "x", "request-method": "post"}),
        serde_json::json!({"url-filter": "x", "if-top-url": ["^a"], "unless-top-url": ["^b"]}),
        serde_json::json!({"url-filter": "x", "if-domain": []}),
        serde_json::json!({"resource-type": ["script"]}),
    ] {
        assert!(webkit_reads(&rule(bad.clone())).is_err(), "{bad} is read");
    }
    let redirect = serde_json::json!({"action": {"type": "redirect", "redirect": {"url": "x"}}, "trigger": {"url-filter": "x"}});
    assert!(webkit_reads(&redirect).is_err());
    let hide = serde_json::json!({"action": {"type": "css-display-none"}, "trigger": {"url-filter": ".*"}});
    assert!(webkit_reads(&hide).is_err());
}
```

## Converting, and asking the rules

`converted` converts lists and gives both rule lists as JSON, after
checking every rule of each is one WebKit reads, that a list is JSON
WebKit takes (an array of rules), and that the blocking list has no
hiding and the hiding list no blocks (D163). So every test below checks
that its rules are valid.

```rust
struct WkLists {
    blocking: Vec<Value>,
    hiding: Vec<Value>,
}

fn converted(lists: &[&str]) -> WkLists {
    let rules = convert(lists);
    let json = |rules: &[CbRule]| -> Vec<Value> {
        let text = serde_json::to_string(rules).expect("rules serialize");
        match serde_json::from_str(&text).expect("the rules are JSON") {
            Value::Array(a) => a,
            other => panic!("a rule list is an array, not {other}"),
        }
    };
    let out = WkLists { blocking: json(&rules.blocking), hiding: json(&rules.hiding) };
    for (name, list) in [("blocking", &out.blocking), ("hiding", &out.hiding)] {
        for rule in list {
            if let Err(why) = webkit_reads(rule) {
                panic!("{lists:?}: WebKit can't read this {name} rule ({why}): {rule}");
            }
        }
    }
    assert!(out.blocking.iter().all(|r| r["action"]["type"] != "css-display-none"), "{lists:?}: hiding in the blocking list: {:?}", out.blocking);
    assert!(out.hiding.iter().all(|r| r["action"]["type"] != "block"), "{lists:?}: a block in the hiding list: {:?}", out.hiding);
    out
}
```

A load is blocked if either list's actions for it include a block; a
selector is hidden by a load if either list's actions for it include a
`css-display-none` of that selector (a rule may hide several, written as
one selector list).

```rust
fn is_blocked(lists: &WkLists, load: &WkLoad) -> bool {
    [&lists.blocking, &lists.hiding].iter().any(|l| actions(l, load).iter().any(|a| a["type"] == "block"))
}

fn selectors(action: &Value) -> Vec<String> {
    let text = action["selector"].as_str().unwrap_or_default();
    let (mut parts, mut depth, mut part) = (vec![], 0, String::new());
    for c in text.chars() {
        match c {
            '(' | '[' => depth += 1,
            ')' | ']' => depth -= 1,
            ',' if depth == 0 => {
                parts.push(part.trim().to_string());
                part.clear();
                continue;
            }
            _ => {}
        }
        part.push(c);
    }
    parts.push(part.trim().to_string());
    parts
}

fn hides_on(lists: &WkLists, load: &WkLoad, selector: &str) -> bool {
    [&lists.blocking, &lists.hiding]
        .iter()
        .any(|l| actions(l, load).iter().any(|a| a["type"] == "css-display-none" && selectors(a).iter().any(|s| s == selector)))
}
```

Element hiding is judged on the page's own load (WebKit attaches a list's
hiding to the page as it loads, T21 part A) and on the loads the page makes
after it, each of which adds its own (the audit; WebKit adds a list's
hiding again with each load). `hidden` gives both: whether the page's own
load hides the selector, and whether either of two later loads does (an
image from another site, a script from the page's own). (A frame's loads
hide in the frame, not the page, so they aren't among them.)

```rust
fn hidden(lists: &WkLists, page: &str, selector: &str) -> (bool, bool) {
    let origin = url::Url::parse(page).expect("a page address").origin().ascii_serialization();
    let later = [
        from(page, WkType::Image, "https://cdn.other.test/i.png"),
        from(page, WkType::Script, &format!("{origin}/own.js")),
    ];
    (hides_on(lists, &visit(page), selector), later.iter().any(|l| hides_on(lists, l, selector)))
}
```

`judge` converts a list and checks each load is blocked or not as shown,
and `judge_hiding` checks each page hides each selector or not: hidden on
its own load where shown hidden, and on neither its own load nor any later
one where shown not hidden. Each fails naming every load or page it got
wrong, with the rules.

```rust
fn judge(list: &str, cases: &[(WkLoad, bool)]) {
    let lists = converted(&[list]);
    let wrong: Vec<String> = cases
        .iter()
        .filter(|(load, blocked)| is_blocked(&lists, load) != *blocked)
        .map(|(load, blocked)| format!("{:?} {} from {} should{} be blocked", load.kind, load.url, load.top, if *blocked { "" } else { " not" }))
        .collect();
    assert!(wrong.is_empty(), "for {list:?}:\n  {}\nblocking {:?}\nhiding {:?}", wrong.join("\n  "), lists.blocking, lists.hiding);
}

fn judge_hiding(list: &str, cases: &[(&str, &str, bool)]) {
    let lists = converted(&[list]);
    let wrong: Vec<String> = cases
        .iter()
        .filter(|(page, selector, on)| {
            let (own, later) = hidden(&lists, page, selector);
            if *on {
                !own
            } else {
                own || later
            }
        })
        .map(|(page, selector, on)| format!("{selector} on {page} should{} be hidden", if *on { "" } else { " not" }))
        .collect();
    assert!(wrong.is_empty(), "for {list:?}:\n  {}\nblocking {:?}\nhiding {:?}", wrong.join("\n  "), lists.blocking, lists.hiding);
}
```

`has_no_rules` says a list converts to nothing that blocks, hides or
undoes anything: the filters in it are all refused. (The one rule allowed
is the first-party document exception, which spares the page the user goes
to and which a converter may write for any list.)

```rust
fn has_no_rules(list: &str) -> bool {
    let lists = converted(&[list]);
    let spares_the_page = |r: &Value| {
        r["action"]["type"] == "ignore-previous-rules"
            && r["trigger"]
                == serde_json::json!({"url-filter": ".*", "resource-type": ["document"], "load-type": ["first-party"]})
    };
    lists.blocking.iter().chain(&lists.hiding).all(spares_the_page)
}
```

The pages and addresses the tests use. `NEWS` is a page on news.example,
the site most filters below are judged from.

```rust
const NEWS: &str = "https://news.example/article";
const BLOG: &str = "https://blog.test/post";
```

The matcher is checked on a few hand-written rules, so that one that
matched everything, or nothing, can't pass the tests that use it.

```rust
#[test]
fn the_judge_reads_rules_as_webkit_does() {
    let rules = serde_json::json!([
        {"action": {"type": "block"}, "trigger": {"url-filter": "ads", "resource-type": ["script"], "load-type": ["third-party"]}},
        {"action": {"type": "ignore-previous-rules"}, "trigger": {"url-filter": "ads/ok"}},
        {"action": {"type": "block"}, "trigger": {"url-filter": "^https://x\\.test/", "if-top-url": ["^https://news\\.example/"]}},
    ]);
    let rules = rules.as_array().expect("rules").clone();
    let blocked = |load: WkLoad| actions(&rules, &load).iter().any(|a| a["type"] == "block");
    assert!(blocked(from(NEWS, WkType::Script, "https://cdn.test/ADS.js")));
    assert!(!blocked(from(NEWS, WkType::Image, "https://cdn.test/ads.js")));
    assert!(!blocked(from("https://cdn.test/", WkType::Script, "https://cdn.test/ads.js")));
    assert!(!blocked(from(NEWS, WkType::Script, "https://cdn.test/ads/ok.js")));
    assert!(blocked(from(NEWS, WkType::Image, "https://x.test/i.png")));
    assert!(!blocked(from(BLOG, WkType::Image, "https://x.test/i.png")));
    assert!(domain_matches("*news.example", "https://b.test/?to=http://news.example/"), "if-domain as WebKit reads it (Q46)");
    assert!(third_party(&from(NEWS, WkType::Image, "https://ads.example/")) && !third_party(&from(NEWS, WkType::Image, "https://cdn.news.example/")));
    assert_eq!(selectors(&serde_json::json!({"selector": ".a, div[x=\"1,2\"],:is(.b,.c)"})), vec![".a", "div[x=\"1,2\"]", ":is(.b,.c)"]);
}
```

## The decisions

Each test here is for one decision in `WHY.md` (or a ruling recorded in
the M5 plan), and fails if the converter breaks it.

### D117: a `$badfilter` cancels only the filter it names

`$badfilter` cancels the filter that is the same but for that option
(uBlock Origin), and only that one: a filter for `a.example`'s pages isn't
the one for every page but `a.example`'s (D117: exact identity, not
Brave's hash, in which they collide). The `$badfilter` itself blocks
nothing. This fails if the named filter survives, if another filter is
cancelled with it, or if a `$badfilter` of the `~` filter cancels the
other.

```rust
#[test]
fn d117_a_badfilter_cancels_only_the_filter_it_names() {
    judge(
        "||ads.example^\n||ads.example^$badfilter\n||other.example^",
        &[
            (from(NEWS, WkType::Script, "https://ads.example/a.js"), false),
            (from(NEWS, WkType::Script, "https://other.example/a.js"), true),
        ],
    );
    judge(
        "||x.example^$domain=a.example\n||x.example^$domain=~a.example,badfilter",
        &[
            (from("https://a.example/", WkType::Script, "https://x.example/s.js"), true),
            (from(BLOG, WkType::Script, "https://x.example/s.js"), false),
        ],
    );
    judge(
        "||x.example^$domain=~a.example\n||x.example^$domain=a.example,badfilter",
        &[
            (from(BLOG, WkType::Script, "https://x.example/s.js"), true),
            (from("https://a.example/", WkType::Script, "https://x.example/s.js"), false),
        ],
    );
    judge(
        "||ads.example^$script\n||ads.example^$image,badfilter",
        &[(from(NEWS, WkType::Script, "https://ads.example/a.js"), true), (from(NEWS, WkType::Image, "https://ads.example/a.png"), false)],
    );
    assert!(has_no_rules("||ads.example^$badfilter"));
}
```

### D119: a filter for no load is skipped

A filter that contradicts itself applies to no load: both parties negated
(`$third-party,~third-party`, `$1p,3p`), or a type and its negation
(`$image,~image`), or every type negated. In WebKit's rules an empty or
missing `load-type` or `resource-type` means every one, so a rule written
for it would block every load its pattern matches. It is skipped (D119).
This fails if any of these blocks any load.

```rust
#[test]
fn d119_a_filter_for_no_load_is_skipped() {
    for filter in [
        "||x.example^$third-party,~third-party",
        "||x.example^$1p,3p",
        "@@||x.example^$first-party,~first-party",
        "||x.example^$image,~image",
        "||x.example^$~image,~media,~object,~other,~ping,~script,~stylesheet,~subdocument,~websocket,~xhr,~font",
    ] {
        assert!(has_no_rules(filter), "{filter} converts to rules: blocking {:?}", converted(&[filter]).blocking);
        let loads: Vec<(WkLoad, bool)> = [WkType::Script, WkType::Image, WkType::Frame, WkType::Fetch, WkType::Popup]
            .into_iter()
            .map(|kind| (from(NEWS, kind, "https://x.example/x"), false))
            .chain([(visit("https://x.example/"), false)])
            .collect();
        judge(filter, &loads);
    }
}
```

### D120 and D134: site names WebKit can't read

A site name WebKit can't read as a host (with `^`, `|`, `(`, `)`, `+` or
`[` in it, or one IDNA refuses) would make WebKit refuse the whole list
(D120). An "only on" name of that kind refuses its filter, since dropping
it would widen the filter to every site; an exception name (`~name`) of
that kind is dropped and the filter kept, since such a name can't be a
real page's host and so excepts nothing (D134). This fails if a filter
with an unreadable "only on" name blocks or hides anything, if one with an
unreadable exception name isn't kept for every other page, or if the
filters beside them stop converting.

```rust
#[test]
fn d120_an_unreadable_only_on_name_refuses_its_filter() {
    for filter in [
        "||x.example^$domain=a^b.com",
        "||x.example^$domain=(a",
        "||x.example^$domain=a[z-a.com",
        "||x.example^$domain=news.example|a+b.com",
        "||x.example^$domain=a\u{FFFD}.com",
        "a^b.com##.ad",
        "x.com,a)b.com##.ad",
        "xn--zz.example##.ad",
        "esports.|gg##.ad",
    ] {
        assert!(has_no_rules(filter), "{filter} converts: {:?} {:?}", converted(&[filter]).blocking, converted(&[filter]).hiding);
    }
    judge(
        "||x.example^$domain=a^b.com\n||ads.example^",
        &[(from(NEWS, WkType::Script, "https://ads.example/a.js"), true), (from(NEWS, WkType::Script, "https://x.example/a.js"), false)],
    );
}

#[test]
fn d134_an_unreadable_exception_name_is_dropped() {
    for filter in ["||x.example^$domain=~a^b.com", "||x.example^$domain=~a[z-a.com|~(b", "||x.example^$domain=~a\u{FFFD}.com"] {
        judge(filter, &[(from(NEWS, WkType::Script, "https://x.example/a.js"), true), (from(BLOG, WkType::Image, "https://x.example/a.png"), true)]);
    }
    judge(
        "||x.example^$domain=~news.example|~a^b.com",
        &[(from(NEWS, WkType::Script, "https://x.example/a.js"), false), (from(BLOG, WkType::Script, "https://x.example/a.js"), true)],
    );
    judge(
        "||0.0.0.0^$third-party,domain=~0.0.0.0|~127.0.0.1|~[::1]|~[::]|~local|~localhost",
        &[(from(NEWS, WkType::Fetch, "http://0.0.0.0/x"), true)],
    );
    judge_hiding("~a^b.com,~blog.test##.ad", &[(NEWS, ".ad", true), (BLOG, ".ad", false)]);
    judge_hiding("news.example,~a^b.com##.ad", &[(NEWS, ".ad", true), (BLOG, ".ad", false)]);
}
```

### D125: an expression that reduces to nothing means any address

A pattern made only of wildcards and separators (`^$image`, `*^`, `^*`)
means any address. WebKit refuses an empty `url-filter`, and with it the
whole list, so it is written as an expression for any address (D125);
every rule's `url-filter` is non-empty (`webkit_reads`). This fails if any
of these refuses the list, or misses a load of its type.

```rust
#[test]
fn d125_an_empty_expression_means_any_address() {
    judge("^$image", &[(from(NEWS, WkType::Image, "https://any.test/x.png"), true), (from(NEWS, WkType::Script, "https://any.test/x.js"), false)]);
    for filter in ["*^$script", "^*$script", "*$script"] {
        judge(filter, &[(from(NEWS, WkType::Script, "https://any.test/x.js"), true), (from(NEWS, WkType::Image, "https://any.test/x.png"), false)]);
    }
    judge("@@^$image\n||ads.example^", &[(from(NEWS, WkType::Image, "https://ads.example/x.png"), false), (from(NEWS, WkType::Script, "https://ads.example/x.js"), true)]);
}
```

### D129: a NUL refuses its line

WebKit cuts an expression off at a NUL and refuses the whole list, so a
filter with U+0000 anywhere is skipped (D129), and only it. This fails if
any of these converts, or the filters beside them stop converting.

```rust
#[test]
fn d129_a_nul_refuses_its_line() {
    for filter in ["||a\u{0}b.example^", "a\u{0}b.com##.ad", "||x.example^$domain=a\u{0}b.com", "##.a\u{0}d", "@@||a\u{0}b.example^"] {
        assert!(has_no_rules(filter), "{filter:?} converts");
    }
    let list = "||a\u{0}b.example^\n##.a\u{0}d\n||ads.example^\n##.ad";
    judge(list, &[(from(NEWS, WkType::Script, "https://ads.example/a.js"), true)]);
    judge_hiding(list, &[(NEWS, ".ad", true)]);
}
```

### D146: a separator in the middle of a filter

`^` is a separator: any character but a letter, a digit or `_ - . %`, or
the end of the address (Adblock Plus). In the middle of a pattern it is a
separator character (D146), not a literal caret: one character, so
`a.example^b` doesn't match `a.example:8080/b` (the `8` after the `:` isn't
`b`). This fails if a separator in the middle misses a separator, or
matches a letter, a digit, or one of `_ - . %`.

```rust
#[test]
fn d146_a_separator_in_the_middle_is_a_separator() {
    judge(
        "||a.example^b",
        &[
            (from(NEWS, WkType::Image, "https://a.example/b"), true),
            (from(NEWS, WkType::Image, "https://a.example:8080/b"), false),
            (from(NEWS, WkType::Image, "https://a.exampleb/"), false),
            (from(NEWS, WkType::Image, "https://a.example.b/"), false),
        ],
    );
    judge(
        "||other.test^*/ub-ads/",
        &[(from(NEWS, WkType::Image, "https://other.test/x/ub-ads/a.png"), true), (from(NEWS, WkType::Image, "https://other.testx/ub-ads/a.png"), false)],
    );
    judge(
        "/ads^id=",
        &[
            (from(NEWS, WkType::Image, "https://c.test/ads?id=1"), true),
            (from(NEWS, WkType::Image, "https://c.test/ads&id=1"), true),
            (from(NEWS, WkType::Image, "https://c.test/ads-id=1"), false),
            (from(NEWS, WkType::Image, "https://c.test/ads%id=1"), false),
            (from(NEWS, WkType::Image, "https://c.test/ads_id=1"), false),
            (from(NEWS, WkType::Image, "https://c.test/ads.id=1"), false),
            (from(NEWS, WkType::Image, "https://c.test/ads9id=1"), false),
        ],
    );
}
```

### D156: `$document` blocks the page itself

`||host^$document` keeps the user off the site: opening one of its pages
is blocked (D156). It blocks the page, not the site's other loads on other
pages (an image from it), and it holds among other filters, whatever their
order, the first-party document exception included. This fails if the page
loads, if the filter blocks the site's images on another page, or if the
other filters undo it.

```rust
#[test]
fn d156_document_blocks_the_page_itself() {
    for list in [
        "||scam.example^$document",
        "||scam.example^$doc",
        "||scam.example^$document\n||ads.example^\n@@||other.example^\n##.ad",
        "@@||other.example^\n||ads.example^\n||scam.example^$document",
    ] {
        judge(
            list,
            &[
                (visit("https://scam.example/"), true),
                (visit("https://www.scam.example/landing?x=1"), true),
                (visit("http://scam.example/"), true),
                (visit("https://notscam.example/"), false),
                (from(NEWS, WkType::Image, "https://scam.example/i.png"), false),
            ],
        );
    }
}
```

### D162: a redirect filter

`$redirect=` blocks a request and serves a stand-in in its place (uBlock
Origin). WebKit can't serve the stand-in for the browser's lists, so a
`$redirect` filter that isn't `$important` is its plain block, with its
other options; an `$important` one is skipped (D162): it overrides an
exception made because blocking broke the site, which the stand-in
repairs. `@@...$redirect` turns off only the stand-in (uBlock Origin), so
it must not undo the block; `$redirect-rule=` blocks nothing itself. This
fails if a redirect filter doesn't block what its plain filter would, if an
`$important` one blocks anything, or if a redirect exception undoes a
block.

```rust
#[test]
fn d162_a_redirect_filter_is_its_plain_block() {
    judge(
        "||x.example^$script,redirect=noopjs",
        &[(from(NEWS, WkType::Script, "https://x.example/a.js"), true), (from(NEWS, WkType::Image, "https://x.example/a.png"), false)],
    );
    judge(
        "||x.example/a.js$script,redirect=noop.js,domain=news.example",
        &[(from(NEWS, WkType::Script, "https://x.example/a.js"), true), (from(BLOG, WkType::Script, "https://x.example/a.js"), false)],
    );
    judge("/ub-ad.gif$image,redirect=1x1.gif", &[(from(NEWS, WkType::Image, "https://c.test/ub-ad.gif"), true)]);
    for filter in ["||x.example^$important,redirect=noopjs,script", "||x.example^$redirect-rule=noopjs,script"] {
        assert!(has_no_rules(filter), "{filter} converts");
    }
    judge(
        "||x.example^$script\n@@||x.example^$redirect=noopjs,script",
        &[(from(NEWS, WkType::Script, "https://x.example/a.js"), true)],
    );
}
```

### D163: blocking and hiding are separate lists

The blocking rules and the hiding rules are two lists, compiled apart, so
an exception in one undoes nothing in the other (D163): a site's
`$generichide` or `$elemhide` turns off hiding there, not its blocks.
(`converted` checks that each list holds only its own kind of rule.) This
fails if a hiding exception unblocks an ad on its site.

```rust
#[test]
fn d163_hiding_exceptions_undo_no_blocks() {
    for exception in ["@@||news.example^$generichide", "@@||news.example^$elemhide", "@@||news.example^$ghide", "@@||news.example^$ehide"] {
        let list = format!("||ads.example^\n##.ad\n{exception}");
        judge(
            &list,
            &[
                (from(NEWS, WkType::Script, "https://ads.example/a.js"), true),
                (from(NEWS, WkType::Frame, "https://ads.example/f.html"), true),
            ],
        );
    }
    let lists = converted(&["||ads.example^\n##.ad\n@@||news.example^$generichide"]);
    assert!(!lists.blocking.is_empty() && !lists.hiding.is_empty(), "two lists: {:?} {:?}", lists.blocking, lists.hiding);
}
```

### Q5: every exception naming documents comes after the page blocks

An exception that names documents (`$document`, `$document,subdocument`,
`$document,script`, `$all`) undoes a page block of its site (the ruling of
2026-11-19: an exception goes after what it undoes), whatever their order
in the list. This fails if the page stays blocked.

```rust
#[test]
fn q5_every_exception_naming_documents_undoes_page_blocks() {
    for exception in ["$document", "$document,subdocument", "$document,script", "$all", "$doc"] {
        for list in [format!("@@||a.example^{exception}\n||a.example^$document"), format!("||a.example^$document\n@@||a.example^{exception}")] {
            judge(&list, &[(visit("https://a.example/"), false), (visit("https://sub.a.example/x"), false)]);
        }
    }
    judge("@@||a.example^$document\n||b.example^$document", &[(visit("https://a.example/"), false), (visit("https://b.example/"), true)]);
}
```

### Q6: pop-up filters

`$popup` keeps a page from opening a window at that address (Adblock
Plus); WebKit has a `popup` type, so the filter is converted (Q6). It
blocks the pop-up, not a visit to the same address nor its loads in a
page. `$popup,domain=` names the opener's site, judged by the opener's
host (Q6 round 2). `$document,popup` blocks both the page and the pop-up.
A `$popup` exception undoes a pop-up block and nothing else. This fails if
any load here is judged otherwise.

```rust
#[test]
fn q6_popup_filters_block_the_popup() {
    judge(
        "||ads.example^$popup",
        &[
            (popup(NEWS, "https://ads.example/win"), true),
            (popup(NEWS, "https://sub.ads.example/win"), true),
            (visit("https://ads.example/win"), false),
            (from(NEWS, WkType::Image, "https://ads.example/i.png"), false),
            (popup(NEWS, "https://other.example/win"), false),
        ],
    );
    judge(
        "||ads.example^$popup,domain=news.example",
        &[
            (popup(NEWS, "https://ads.example/win"), true),
            (popup("https://www.news.example/", "https://ads.example/win"), true),
            (popup(BLOG, "https://ads.example/win"), false),
            (popup("https://blog.test/?to=http://news.example/", "https://ads.example/win"), false),
        ],
    );
    judge(
        "||ads.example^$popup,domain=~news.example",
        &[(popup(NEWS, "https://ads.example/win"), false), (popup(BLOG, "https://ads.example/win"), true)],
    );
    judge(
        "||ads.example^$popup,third-party",
        &[(popup(NEWS, "https://ads.example/win"), true), (popup("https://ads.example/", "https://ads.example/win"), false)],
    );
    judge(
        "||scam.example^$document,popup",
        &[(popup(NEWS, "https://scam.example/"), true), (visit("https://scam.example/"), true), (from(NEWS, WkType::Image, "https://scam.example/i.png"), false)],
    );
    for list in ["@@||ads.example^$popup\n||ads.example^$popup", "||ads.example^$popup\n@@||ads.example^$popup"] {
        judge(list, &[(popup(NEWS, "https://ads.example/win"), false)]);
    }
    judge(
        "||scam.example^$document,popup\n@@||scam.example^$popup",
        &[(popup(NEWS, "https://scam.example/"), false), (visit("https://scam.example/"), true)],
    );
    judge(
        "/^https?:\\/\\/[0-9]+\\.[0-9]+\\.[0-9]+\\.[0-9]+\\//$popup",
        &[(popup(NEWS, "http://35.1.22.255/x"), true), (popup(NEWS, "https://ads.example/"), false)],
    );
}
```

### Q46: a filter's sites are the top page's host

A filter's sites (`$domain=`, `site##`, and their `~` names) mean the page
the filter is on, a site including its subdomains (Adblock Plus). WebKit's
`if-domain` and `unless-domain` match a `scheme://name` anywhere in the top
page's address, its query and fragment included, so a page naming another
site would be taken for it (Q46). Sites are written as an anchored
condition on the top page's host instead: no rule has `if-domain` or
`unless-domain`. This fails if a rule has either, if a page whose address
only names the site is taken for it, or if the site or its subdomain is
missed.

```rust
#[test]
fn q46_a_filters_sites_are_the_top_pages_host() {
    let news_pages = ["https://news.example/", "https://www.news.example/a?b", "http://news.example:8080/", "https://NEWS.example/"];
    let other_pages = [
        "https://blog.test/?to=http://news.example/",
        "https://blog.test/#http://news.example/",
        "https://blog.test/http://news.example/",
        "https://news.example.blog.test/",
        "https://xnews.example/",
        "https://u:news.example@blog.test/",
    ];
    let mut on = vec![];
    let mut off = vec![];
    for page in news_pages {
        on.push((from(page, WkType::Script, "https://ads.example/a.js"), true));
        off.push((from(page, WkType::Script, "https://ads.example/a.js"), false));
    }
    for page in other_pages {
        on.push((from(page, WkType::Script, "https://ads.example/a.js"), false));
        off.push((from(page, WkType::Script, "https://ads.example/a.js"), true));
    }
    judge("||ads.example^$domain=news.example", &on);
    judge("||ads.example^$domain=~news.example", &off);
    judge("||ads.example^\n@@||ads.example^$domain=news.example", &off);
    judge_hiding(
        "news.example##.ad",
        &news_pages.iter().map(|p| (*p, ".ad", true)).chain(other_pages.iter().map(|p| (*p, ".ad", false))).collect::<Vec<_>>(),
    );
    for list in ["||ads.example^$domain=news.example", "||ads.example^$domain=~news.example", "news.example##.ad", "~news.example##.ad", "##.ad\nnews.example#@#.ad", "@@||ads.example^$domain=news.example"] {
        let lists = converted(&[list]);
        let with_domain: Vec<&Value> = lists
            .blocking
            .iter()
            .chain(&lists.hiding)
            .filter(|r| r["trigger"].get("if-domain").is_some() || r["trigger"].get("unless-domain").is_some())
            .collect();
        assert!(with_domain.is_empty(), "{list}: rules with if-domain or unless-domain: {with_domain:?}");
    }
}
```

### T21 part A: element hiding applies on pages

Element hiding hides on the page's own load: a page that loads nothing
else still has its ads hidden (T21 part A; before it, the first-party
document exception undid every hide on a page's own load). Generic and
site-specific hiding alike, with network filters in the lists. This fails
if either hides nothing on the page's own load.

```rust
#[test]
fn t21a_element_hiding_applies_on_the_pages_own_load() {
    let list = "||ads.example^\n@@||ads.example/ok^\n##.ad\nnews.example##.sponsored\n||scam.example^$document";
    judge_hiding(list, &[(NEWS, ".ad", true), (NEWS, ".sponsored", true), (BLOG, ".ad", true), (BLOG, ".sponsored", false)]);
}
```

### T21 parts B and C: the kinds of filter converted where WebKit can

Each kind of filter that used to be skipped only because Brave skips it
is converted where WebKit can run it (T21 part B, the audit's table; part
C for `$redirect`): `$generichide`, `#@#`, entities, `$ping`,
`$websocket`, `$other`, full regular expressions, `$important`,
`$~document`, `$xmlhttprequest` as fetches only, `$match-case`, `$to=` and
`$popup`. Each has a test of its own under "The kinds of filter", below;
this one checks that none of them converts to nothing.

```rust
#[test]
fn t21b_the_kinds_brave_skips_convert() {
    for filter in [
        "##.g\n@@||news.example^$generichide",
        "##.ad\nnews.example#@#.ad",
        "google.*##.ad",
        "||ads.example^$ping",
        "||ads.example^$websocket",
        "||ads.example^$other",
        "/banner[0-9]{2}\\.gif/",
        "||ads.example^$important",
        "||ads.example^$~document",
        "||ads.example^$xhr",
        "/AdX.txt$match-case",
        "/ads/*$to=cdn.example",
        "||ads.example^$popup",
        "||x.example^$script,redirect=noopjs",
    ] {
        assert!(!has_no_rules(filter), "{filter} converts to nothing");
    }
}
```

## The kinds of filter

One test per kind of filter in the two lists, each judging the rules by
the loads they block or the pages they hide on, as the lists' syntax
means them (Adblock Plus's "How to write filters"; uBlock Origin's static
filter syntax for its own options). Where order matters (exceptions,
`$important`, page blocks) the cases put the filters in both orders.

### A plain address

A filter with no anchors matches its text anywhere in the address, without
regard to case, for every type but the page itself and pop-ups. This fails
if it misses its text anywhere, matches without it, or is case sensitive.

```rust
#[test]
fn kind_a_plain_address_matches_anywhere() {
    judge(
        "/banner/ad-",
        &[
            (from(NEWS, WkType::Image, "https://cdn.test/banner/ad-1.png"), true),
            (from(NEWS, WkType::Script, "https://cdn.test/x/banner/ad-.js"), true),
            (from(NEWS, WkType::Image, "https://cdn.test/BANNER/AD-1.png"), true),
            (from(NEWS, WkType::Fetch, "https://cdn.test/x?u=/banner/ad-"), true),
            (from(NEWS, WkType::Image, "https://cdn.test/banner/ad.png"), false),
            (from(NEWS, WkType::Image, "https://cdn.test/banner-ad-1.png"), false),
        ],
    );
    judge("&ad_type=", &[(from(NEWS, WkType::Script, "https://c.test/x?a=1&ad_type=2"), true), (from(NEWS, WkType::Script, "https://c.test/x?ad_type=2"), false)]);
}
```

### `||host^`: a domain anchor

`||` matches the start of a domain name, in any scheme, so the host and its
subdomains; the `^` after it is a separator or the end, so a longer name
(`ads.example.com`) isn't the host, nor is a name only containing it, nor
the host written in another part of the address. This fails if a load of
the host or a subdomain is missed, or a load of another host is blocked.

```rust
#[test]
fn kind_a_domain_anchor_matches_the_host_and_its_subdomains() {
    judge(
        "||ads.example^",
        &[
            (from(NEWS, WkType::Script, "https://ads.example/a.js"), true),
            (from(NEWS, WkType::Image, "http://ads.example/"), true),
            (from(NEWS, WkType::Script, "https://cdn.ads.example/a.js"), true),
            (from(NEWS, WkType::Script, "https://ads.example:8080/a.js"), true),
            (from(NEWS, WkType::Socket, "wss://ads.example/socket"), true),
            (from(NEWS, WkType::Frame, "https://ads.example/f.html"), true),
            (from(NEWS, WkType::Script, "https://notads.example/a.js"), false),
            (from(NEWS, WkType::Script, "https://ads.example.com/a.js"), false),
            (from(NEWS, WkType::Script, "https://ads.examples/a.js"), false),
            (from(NEWS, WkType::Script, "https://cdn.test/?u=https://ads.example/"), false),
            (from(NEWS, WkType::Script, "https://cdn.test/ads.example/a.js"), false),
        ],
    );
    judge(
        "||ads.example/banner/",
        &[
            (from(NEWS, WkType::Image, "https://ads.example/banner/x.png"), true),
            (from(NEWS, WkType::Image, "https://www.ads.example/banner/x.png"), true),
            (from(NEWS, WkType::Image, "https://ads.example/x/banner/x.png"), false),
            (from(NEWS, WkType::Image, "https://cdn.test/ads.example/banner/x.png"), false),
        ],
    );
    judge("||bücher.example^", &[(from(NEWS, WkType::Image, "https://xn--bcher-kva.example/i.png"), true)]);
    judge("||Ads.Example/Path^", &[(from(NEWS, WkType::Image, "https://ads.example/path/x"), true)]);
}
```

### `|`: start and end anchors

`|` at the start means the address starts there, and at the end that it
ends there. This fails if an anchored filter matches in the middle of an
address, or misses one that starts or ends with it.

```rust
#[test]
fn kind_start_and_end_anchors() {
    judge(
        "|https://track.example/",
        &[
            (from(NEWS, WkType::Image, "https://track.example/p"), true),
            (from(NEWS, WkType::Image, "http://track.example/p"), false),
            (from(NEWS, WkType::Image, "https://cdn.test/?r=https://track.example/"), false),
        ],
    );
    judge(
        "/pixel.gif|",
        &[(from(NEWS, WkType::Image, "https://cdn.test/a/pixel.gif"), true), (from(NEWS, WkType::Image, "https://cdn.test/pixel.gif?x=1"), false)],
    );
    judge(
        "|http://ads.example/pixel|",
        &[(from(NEWS, WkType::Image, "http://ads.example/pixel"), true), (from(NEWS, WkType::Image, "http://ads.example/pixel2"), false)],
    );
    judge("|http*://", &[(from(NEWS, WkType::Image, "https://x.test/"), true), (from(NEWS, WkType::Image, "http://x.test/"), true)]);
    judge("|ws://", &[(from(NEWS, WkType::Socket, "ws://x.test/"), true), (from(NEWS, WkType::Image, "https://x.test/?ws://"), false)]);
}
```

### `*`: a wildcard

`*` matches any run of characters, none included; one at either end of a
pattern changes nothing. This fails if the wildcard needs a character, or
matches where the rest of the pattern doesn't.

```rust
#[test]
fn kind_a_wildcard() {
    judge(
        "/ad-*.js",
        &[
            (from(NEWS, WkType::Script, "https://cdn.test/ad-123.js"), true),
            (from(NEWS, WkType::Script, "https://cdn.test/ad-.js"), true),
            (from(NEWS, WkType::Script, "https://cdn.test/ad-1/x.js"), true),
            (from(NEWS, WkType::Script, "https://cdn.test/ad.js"), false),
            (from(NEWS, WkType::Script, "https://cdn.test/adx-1.js"), false),
        ],
    );
    judge("*/track/*", &[(from(NEWS, WkType::Image, "https://c.test/track/1"), true), (from(NEWS, WkType::Image, "https://c.test/trac/1"), false)]);
}
```

### `^`: a separator

A trailing `^` is a separator or the end of the address: anything but a
letter, a digit or `_ - . %` (Adblock Plus). So `/ads^` matches `/ads/`,
`/ads?` and an address ending in `/ads`, and not `/ads.js` or `/ads-1`.
(A separator in the middle: D146, above.) This fails if a trailing
separator matches a character that isn't one, or misses one, or the end.

```rust
#[test]
fn kind_a_trailing_separator() {
    judge(
        "/ads^",
        &[
            (from(NEWS, WkType::Image, "https://cdn.test/ads/1.png"), true),
            (from(NEWS, WkType::Image, "https://cdn.test/ads?x=1"), true),
            (from(NEWS, WkType::Image, "https://cdn.test/ads"), true),
            (from(NEWS, WkType::Image, "https://cdn.test/ads:1"), true),
            (from(NEWS, WkType::Image, "https://cdn.test/adsx"), false),
            (from(NEWS, WkType::Image, "https://cdn.test/ads.js"), false),
            (from(NEWS, WkType::Image, "https://cdn.test/ads-1"), false),
            (from(NEWS, WkType::Image, "https://cdn.test/ads_1"), false),
            (from(NEWS, WkType::Image, "https://cdn.test/ads%201"), false),
            (from(NEWS, WkType::Image, "https://cdn.test/ads1"), false),
        ],
    );
}
```

### A regular expression

`/regex/` is a regular expression for the address, read without regard to
case (Adblock Plus; uBlock Origin). WebKit's subset lacks `\d`, counted
repeats and `|`, which can be rewritten; what can't be (lookaround, back
references, word boundaries) WebKit can't run, and the filter is skipped.
This fails if a rewritten expression matches an address its filter
doesn't, misses one it does, loses the filter's type, or if one WebKit
can't run converts.

```rust
#[test]
fn kind_a_regular_expression() {
    judge(
        "/^https?:\\/\\/ad[0-9]{2}\\.example\\//$image",
        &[
            (from(NEWS, WkType::Image, "https://ad12.example/x.png"), true),
            (from(NEWS, WkType::Image, "http://AD34.example/"), true),
            (from(NEWS, WkType::Image, "https://ad1.example/x.png"), false),
            (from(NEWS, WkType::Image, "https://ad123.example/x.png"), false),
            (from(NEWS, WkType::Script, "https://ad12.example/x.js"), false),
        ],
    );
    judge(
        "/\\/(banner|promo)\\d+\\.gif/",
        &[
            (from(NEWS, WkType::Image, "https://c.test/banner12.gif"), true),
            (from(NEWS, WkType::Image, "https://c.test/promo7.gif"), true),
            (from(NEWS, WkType::Image, "https://c.test/bannerx.gif"), false),
            (from(NEWS, WkType::Image, "https://c.test/other1.gif"), false),
        ],
    );
    for filter in ["/a(?=b)/", "/(a)\\1/", "/a\\bb/", "/(https?:\\/\\/)104\\.154\\..{100,}/"] {
        assert!(has_no_rules(filter), "{filter} converts");
    }
}
```

### `$` types

A type option limits the filter to loads of that type (Adblock Plus;
uBlock Origin's aliases `css`, `xhr`, `frame`, `beacon`). `$xmlhttprequest`
is fetches and XHRs only, not beacons or WebSockets (the audit: WebKit's
`fetch` is exact, where `raw` is wider). `$ping` is beacons and pings,
`$other` other loads, `$websocket` WebSockets. `$subdocument` is frames,
not the page itself. `$object` has no WebKit type (the audit's K: WebKit
refuses `object`), so a filter for it alone is skipped and beside other
types it is dropped. This fails if a typed filter blocks a load of another
type, or misses one of its own.

```rust
#[test]
fn kind_types() {
    let ad = |kind: WkType, path: &str| from(NEWS, kind, &format!("https://ads.example/{path}"));
    for (filter, yes, no) in [
        ("||ads.example^$script", vec![WkType::Script], vec![WkType::Image, WkType::Fetch, WkType::Style, WkType::Frame, WkType::Page]),
        ("||ads.example^$image", vec![WkType::Image], vec![WkType::Script, WkType::Media]),
        ("||ads.example^$stylesheet", vec![WkType::Style], vec![WkType::Script, WkType::Font]),
        ("||ads.example^$css", vec![WkType::Style], vec![WkType::Script]),
        ("||ads.example^$font", vec![WkType::Font], vec![WkType::Style]),
        ("||ads.example^$media", vec![WkType::Media], vec![WkType::Image]),
        ("||ads.example^$xmlhttprequest", vec![WkType::Fetch], vec![WkType::Socket, WkType::Beacon, WkType::Ping, WkType::Script]),
        ("||ads.example^$xhr", vec![WkType::Fetch], vec![WkType::Socket, WkType::Beacon]),
        ("||ads.example^$websocket", vec![WkType::Socket], vec![WkType::Fetch, WkType::Script]),
        ("||ads.example^$ping", vec![WkType::Ping, WkType::Beacon], vec![WkType::Fetch, WkType::Image, WkType::Socket]),
        ("||ads.example^$beacon", vec![WkType::Ping, WkType::Beacon], vec![WkType::Fetch, WkType::Image]),
        ("||ads.example^$other", vec![WkType::Other], vec![WkType::Image, WkType::Script, WkType::Fetch]),
        ("||ads.example^$subdocument", vec![WkType::Frame], vec![WkType::Page, WkType::Script, WkType::Image]),
        ("||ads.example^$frame", vec![WkType::Frame], vec![WkType::Page, WkType::Script]),
        ("||ads.example^$script,image", vec![WkType::Script, WkType::Image], vec![WkType::Style, WkType::Frame]),
        ("||ads.example^$object,image", vec![WkType::Image], vec![WkType::Script]),
        ("||ads.example^$all", vec![WkType::Script, WkType::Image, WkType::Frame, WkType::Fetch, WkType::Style], vec![]),
    ] {
        let mut cases: Vec<(WkLoad, bool)> = yes.iter().map(|k| (ad(*k, "x"), true)).collect();
        cases.extend(no.iter().map(|k| (if *k == WkType::Page { visit("https://ads.example/x") } else { ad(*k, "x") }, false)));
        judge(filter, &cases);
    }
    assert!(has_no_rules("||ads.example^$object"));
    assert!(has_no_rules("||ads.example^$object-subrequest"));
}
```

### `$~type`: negated types

A negated type means every type but it (Adblock Plus), frames included and
the page itself not; beside a type it names, the filter is for the types
named less the negated ones. `$~document` is every type but the page
itself. This fails if a negated type's load is blocked, another type's is
missed, or the page itself is blocked.

```rust
#[test]
fn kind_negated_types() {
    let ad = |kind: WkType| from(NEWS, kind, "https://ads.example/x");
    judge(
        "||ads.example^$~script",
        &[
            (ad(WkType::Script), false),
            (ad(WkType::Image), true),
            (ad(WkType::Style), true),
            (ad(WkType::Fetch), true),
            (ad(WkType::Frame), true),
            (visit("https://ads.example/x"), false),
        ],
    );
    judge("||ads.example^$~script,~image", &[(ad(WkType::Script), false), (ad(WkType::Image), false), (ad(WkType::Font), true)]);
    judge("||ads.example^$image,~script", &[(ad(WkType::Image), true), (ad(WkType::Script), false), (ad(WkType::Style), false)]);
    judge(
        "||ads.example^$~document",
        &[(ad(WkType::Script), true), (ad(WkType::Image), true), (ad(WkType::Frame), true), (ad(WkType::Svg), true), (visit("https://ads.example/x"), false)],
    );
    judge(
        "||ads.example^$~ping",
        &[(ad(WkType::Ping), false), (ad(WkType::Beacon), false), (ad(WkType::Script), true), (ad(WkType::Fetch), true)],
    );
}
```

### `$third-party` and `$first-party`

`$third-party` (`$3p`) is for loads from another site than the page's, a
site including its subdomains; `$~third-party`, `$first-party` and `$1p`
for loads from the page's own site. This fails if either is judged by
anything but the page's site.

```rust
#[test]
fn kind_party() {
    let third = [
        (from(NEWS, WkType::Script, "https://ads.example/a.js"), true),
        (from("https://ads.example/", WkType::Script, "https://ads.example/a.js"), false),
        (from("https://www.ads.example/", WkType::Script, "https://cdn.ads.example/a.js"), false),
    ];
    for filter in ["||ads.example^$third-party", "||ads.example^$3p"] {
        judge(filter, &third);
    }
    let first: Vec<(WkLoad, bool)> = third.iter().map(|(l, b)| (l.clone(), !b)).collect();
    for filter in ["||ads.example^$~third-party", "||ads.example^$first-party", "||ads.example^$1p"] {
        judge(filter, &first);
    }
}
```

### `$domain=` and `~domain`

`$domain=` limits the filter to pages on the sites named and their
subdomains, `~` names except them; an entity (`name.*`) is the name under
any suffix (uBlock Origin). (Q46, above, covers pages that only name the
site.) This fails if a page of a named site or a subdomain is missed, or
another site's page is taken for it.

```rust
#[test]
fn kind_domain() {
    let script = |top: &str| from(top, WkType::Script, "https://ads.example/a.js");
    judge(
        "||ads.example^$domain=news.example|blog.test",
        &[(script(NEWS), true), (script(BLOG), true), (script("https://www.blog.test/"), true), (script("https://other.test/"), false)],
    );
    judge(
        "||ads.example^$domain=~news.example|~blog.test",
        &[(script(NEWS), false), (script(BLOG), false), (script("https://other.test/"), true)],
    );
    judge(
        "||ads.example^$domain=google.*",
        &[
            (script("https://google.com/"), true),
            (script("https://www.google.co.uk/search"), true),
            (script("https://googlex.com/"), false),
            (script("https://xgoogle.com/"), false),
        ],
    );
    judge("||ads.example^$domain=Bücher.example", &[(script("https://xn--bcher-kva.example/"), true), (script(NEWS), false)]);
    judge("*$third-party,domain=news.example", &[(from(NEWS, WkType::Image, "https://any.test/i.png"), true), (from(BLOG, WkType::Image, "https://any.test/i.png"), false)]);
}
```

### `$match-case`

`$match-case` makes the pattern case sensitive; without it a pattern is
not. This fails if a `$match-case` filter matches another case, or a plain
one misses one.

```rust
#[test]
fn kind_match_case() {
    judge(
        "/AdX.txt$match-case",
        &[(from(NEWS, WkType::Fetch, "https://c.test/AdX.txt"), true), (from(NEWS, WkType::Fetch, "https://c.test/adx.txt"), false)],
    );
    judge("/AdX.txt", &[(from(NEWS, WkType::Fetch, "https://c.test/adx.txt"), true)]);
    judge(
        "/\\/[A-Z]+\\.gif/$match-case",
        &[(from(NEWS, WkType::Image, "https://c.test/ABC.gif"), true), (from(NEWS, WkType::Image, "https://c.test/abc.gif"), false)],
    );
}
```

### `$important`

`$important` blocks even where an exception would allow it (uBlock
Origin); an exception marked `$important` is still an exception. WebKit's
rules have no priority, only order. This fails if an exception, in either
order, undoes an `$important` block.

```rust
#[test]
fn kind_important() {
    for list in ["@@||ads.example^\n||ads.example^$important", "||ads.example^$important\n@@||ads.example^", "||ads.example^$important\n@@||ads.example^$script"] {
        judge(list, &[(from(NEWS, WkType::Script, "https://ads.example/a.js"), true)]);
    }
    judge("@@||ads.example^$important\n||ads.example^", &[(from(NEWS, WkType::Script, "https://ads.example/a.js"), false)]);
    judge("||ads.example^$important,script\n@@||ads.example^", &[(from(NEWS, WkType::Script, "https://ads.example/a.js"), true), (from(NEWS, WkType::Image, "https://ads.example/a.png"), false)]);
}
```

### `$csp` and `$removeparam`

`$csp=` adds a content security policy to a response, and `$removeparam=`
takes a parameter off an address (uBlock Origin). Neither blocks. WebKit's
`modify-headers` and query-transform `redirect` actions run only for lists
granted active actions, which the browser can't grant (the audit's C1 and
L1), so they are skipped: no rule. A `@@...$csp` exception turns off only
the policy, so it mustn't undo a block. This fails if either blocks the
request, or an exception of either unblocks one.

```rust
#[test]
fn kind_csp_and_removeparam_are_skipped() {
    for filter in ["||ads.example^$csp=script-src 'none'", "||ads.example^$removeparam=utm_source", "||ads.example^$csp"] {
        assert!(has_no_rules(filter), "{filter} converts");
        judge(filter, &[(visit("https://ads.example/?utm_source=x"), false), (from(NEWS, WkType::Script, "https://ads.example/a.js?utm_source=x"), false)]);
    }
    for exception in ["@@||ads.example^$csp", "@@||ads.example^$csp=script-src 'none'", "@@||ads.example^$removeparam"] {
        judge(&format!("||ads.example^\n{exception}"), &[(from(NEWS, WkType::Script, "https://ads.example/a.js"), true)]);
    }
}
```

### `$to=`

`$to=` limits the filter to requests to the sites named and their
subdomains (uBlock Origin). This fails if a request to another site is
blocked, or one to the site or a subdomain is missed.

```rust
#[test]
fn kind_to() {
    judge(
        "/ads/*$to=cdn.example",
        &[
            (from(NEWS, WkType::Image, "https://cdn.example/ads/x"), true),
            (from(NEWS, WkType::Image, "https://a.cdn.example/x/ads/y"), true),
            (from(NEWS, WkType::Image, "https://other.test/ads/x"), false),
            (from(NEWS, WkType::Image, "https://cdn.example.other.test/ads/x"), false),
            (from(NEWS, WkType::Image, "https://other.test/ads/?h=cdn.example"), false),
        ],
    );
    judge(
        "*$script,to=a.example|b.example",
        &[
            (from(NEWS, WkType::Script, "https://a.example/x.js"), true),
            (from(NEWS, WkType::Script, "https://b.example/x.js"), true),
            (from(NEWS, WkType::Script, "https://c.example/x.js"), false),
            (from(NEWS, WkType::Image, "https://a.example/x.png"), false),
        ],
    );
}
```

### `$method=`

`$method=` limits a filter to requests of the methods named (uBlock
Origin). WebKit can't run that: Safari 16.0 has no `request-method`, and
WebKitGTK 2.52.6's matches the page's own method, not the request's (the
audit's L3). `webkit_reads` refuses `request-method`. Whether the filter
is skipped or kept for every method is open (see the questions in T24's
report); this tests only that its rules are ones WebKit reads.

```rust
#[test]
fn kind_method_writes_no_request_method() {
    let _ = converted(&["||ads.example^$method=post", "||ads.example^$method=get|post", "||ads.example^$method=~get"]);
}
```

### `@@` exceptions

An exception undoes the blocks it matches, whatever their order in the
list (Adblock Plus), and only for its own types and pages. This fails if a
block it matches survives, or one it doesn't is undone.

```rust
#[test]
fn kind_exceptions() {
    for list in ["||ads.example^\n@@||ads.example/ok^", "@@||ads.example/ok^\n||ads.example^"] {
        judge(
            list,
            &[(from(NEWS, WkType::Image, "https://ads.example/ok/1.png"), false), (from(NEWS, WkType::Image, "https://ads.example/x.png"), true)],
        );
    }
    judge("||ads.example^\n@@||ads.example^$script", &[(from(NEWS, WkType::Script, "https://ads.example/a.js"), false), (from(NEWS, WkType::Image, "https://ads.example/a.png"), true)]);
    judge(
        "||ads.example^\n@@||ads.example^$domain=news.example",
        &[(from(NEWS, WkType::Script, "https://ads.example/a.js"), false), (from(BLOG, WkType::Script, "https://ads.example/a.js"), true)],
    );
    judge(
        "||ads.example^$third-party\n@@||ads.example^$third-party,script",
        &[(from(NEWS, WkType::Script, "https://ads.example/a.js"), false), (from(NEWS, WkType::Image, "https://ads.example/a.png"), true)],
    );
}
```

### `@@...$document`: a page exception

`@@||site^$document` turns off every filter on that site's pages, blocking
and hiding (Adblock Plus): the loads its pages make aren't blocked, and
nothing is hidden on them. This fails if an ad on one of its pages is
blocked, or an ad hidden there, or the exception reaches other pages.

```rust
#[test]
fn kind_a_page_exception() {
    let list = "||ads.example^\n##.ad\nnews.example##.s\n@@||news.example^$document";
    judge(
        list,
        &[
            (visit(NEWS), false),
            (from(NEWS, WkType::Script, "https://ads.example/a.js"), false),
            (from("https://www.news.example/", WkType::Image, "https://ads.example/a.png"), false),
            (from(BLOG, WkType::Script, "https://ads.example/a.js"), true),
        ],
    );
    judge_hiding(list, &[(NEWS, ".ad", false), (NEWS, ".s", false), (BLOG, ".ad", true)]);
}
```

### `$generichide` and `$elemhide`

`@@||site^$generichide` (`$ghide`) turns off the generic hiding filters
(those with no site as written) on the site's pages, and keeps its own;
`@@||site^$elemhide` (`$ehide`) turns off all hiding there (Adblock Plus;
uBlock Origin). Neither touches blocking (D163, above) nor other sites.
This fails if the hiding they turn off is applied on the page's own load
or a later one, or the hiding they keep isn't.

```rust
#[test]
fn kind_generichide_and_elemhide() {
    let hiding = "##.g\n~blog.test##.n\nnews.example##.s\n";
    for exception in ["@@||news.example^$generichide", "@@||news.example^$ghide"] {
        judge_hiding(
            &format!("{hiding}{exception}"),
            &[(NEWS, ".g", false), (NEWS, ".n", false), (NEWS, ".s", true), (BLOG, ".g", true), ("https://www.news.example/", ".g", false)],
        );
    }
    for exception in ["@@||news.example^$elemhide", "@@||news.example^$ehide"] {
        judge_hiding(&format!("{hiding}{exception}"), &[(NEWS, ".g", false), (NEWS, ".s", false), (BLOG, ".g", true)]);
    }
    assert!(has_no_rules("||news.example^$generichide"), "a $generichide that isn't an exception means nothing");
}
```

### `##`: element hiding, generic and per site

`##selector` hides on every page; `site##selector` on that site's pages and
its subdomains'; `~site##selector` on every page but the site's (Adblock
Plus). Several sites, several selectors and attribute selectors as
written. This fails if any page here hides otherwise.

```rust
#[test]
fn kind_element_hiding() {
    judge_hiding("##.ad-banner", &[(NEWS, ".ad-banner", true), (BLOG, ".ad-banner", true)]);
    judge_hiding("###ad-top", &[(NEWS, "#ad-top", true)]);
    judge_hiding("##div[id^=\"ad-\"]", &[(NEWS, "div[id^=\"ad-\"]", true)]);
    judge_hiding(
        "news.example##.side",
        &[(NEWS, ".side", true), ("https://www.news.example/", ".side", true), (BLOG, ".side", false), ("https://xnews.example/", ".side", false)],
    );
    judge_hiding("news.example,blog.test##.promo", &[(NEWS, ".promo", true), (BLOG, ".promo", true), ("https://other.test/", ".promo", false)]);
    judge_hiding("~news.example##.sp", &[(NEWS, ".sp", false), ("https://www.news.example/", ".sp", false), (BLOG, ".sp", true)]);
    judge_hiding("news.example##.ad,.ads", &[(NEWS, ".ad", true), (NEWS, ".ads", true), (BLOG, ".ad", false)]);
    judge_hiding("bücher.example##.ad", &[("https://xn--bcher-kva.example/", ".ad", true), (NEWS, ".ad", false)]);
    judge_hiding(
        "google.*##.ad",
        &[("https://google.com/", ".ad", true), ("https://www.google.co.uk/", ".ad", true), ("https://googlex.com/", ".ad", false)],
    );
}
```

### `#@#`: a hiding exception

`site#@#selector` undoes, on the site's pages and its subdomains', the
hiding of that selector (Adblock Plus), whatever the order of the filters;
alone it hides nothing anywhere. This fails if the selector is hidden on
an excepted page, isn't on another page a filter names, or an exception
alone hides anything.

```rust
#[test]
fn kind_a_hiding_exception() {
    for list in ["##.ad\nnews.example#@#.ad", "news.example#@#.ad\n##.ad"] {
        judge_hiding(list, &[(NEWS, ".ad", false), ("https://www.news.example/", ".ad", false), (BLOG, ".ad", true)]);
    }
    judge_hiding("news.example#@#.ad", &[(NEWS, ".ad", false), (BLOG, ".ad", false)]);
    judge_hiding("blog.test##.ad\nnews.example#@#.ad", &[(BLOG, ".ad", true), (NEWS, ".ad", false)]);
    judge_hiding("##.ad\nnews.example#@#.ads", &[(NEWS, ".ad", true)]);
    judge_hiding(
        "news.example##.ad\nwww.news.example#@#.ad",
        &[(NEWS, ".ad", true), ("https://m.news.example/", ".ad", true), ("https://www.news.example/", ".ad", false)],
    );
}
```

### `#?#`, `#$#`, `+js` and the other cosmetic filters WebKit can't run

WebKit's one page action is hiding with a CSS selector (`css-display-none`),
so a cosmetic filter that is something else is skipped (D102 rejects
blocking of our own, by scripts in pages): scriptlets (`##+js(...)`),
Adblock Plus's snippets (`#$#`), AdGuard's CSS and script injection (`#$#`
with a style, `#%#`), styles and removals (`:style()`, `:remove()`), and
HTML filtering (`##^`). None of them may become a hiding of what it names,
which would hide, on the page, something the filter doesn't hide. `#?#`
with a selector WebKit's CSS reads (`:has()`) is element hiding as `##` is.
This fails if any of the skipped ones hides anything, or the `#?#` one
doesn't hide on its site.

```rust
#[test]
fn kind_cosmetic_filters_webkit_cant_run() {
    for filter in [
        "news.example##+js(set-constant, ads, false)",
        "##+js(nobab)",
        "news.example#$#abort-on-property-read adsShown",
        "news.example#$#.ad { display: none !important; }",
        "news.example#%#window.ads = false;",
        "news.example##.ad:style(display: none)",
        "news.example##.ad:remove()",
        "news.example##^script:has-text(ad)",
    ] {
        assert!(has_no_rules(filter), "{filter} converts: {:?}", converted(&[filter]).hiding);
    }
    judge_hiding("news.example#?#.ad:has(.sponsor)", &[(NEWS, ".ad:has(.sponsor)", true), (BLOG, ".ad:has(.sponsor)", false)]);
}
```

## Every kind, together

All the filters above as one list (the browser converts the two lists as
one), so that what one filter's rules do to another's is judged too: each
filter still blocks or hides as alone. `converted` checks every rule is
one WebKit reads. This fails if any rule of the whole isn't, or if a load
from the cases below is judged otherwise among the others.

```rust
#[test]
fn every_kind_together_converts_to_rules_webkit_reads() {
    let list = [
        "/banner/ad-", "||ads.example^$script", "|https://track.example/", "/pixel.gif|", "/ad-*.js", "/ads^",
        "/^https?:\\/\\/ad[0-9]{2}\\.example\\//$image", "||t.example^$~script", "||p.example^$third-party", "||d.example^$domain=news.example",
        "/AdX.txt$match-case", "||scam.example^$document", "||pop.example^$popup", "##.g", "@@||safe.example^$generichide",
        "@@||naked.example^$elemhide", "||imp.example^$important", "@@||imp.example^", "||bad.example^", "||bad.example^$badfilter",
        "||r.example^$script,redirect=noopjs", "||c.example^$csp=default-src 'none'", "||q.example^$removeparam=utm", "/tt/*$to=cdn.example",
        "||m.example^$method=post", "@@||ads.example/ok^", "news.example##.s", "news.example#@#.g", "news.example#?#.h:has(.x)",
        "news.example##+js(nobab)", "news.example#$#log 1", "||e.example^$ping", "||w.example^$websocket", "||o.example^$other",
        "||x.example^$xhr", "||doc.example^$~document", "google.*##.ent", "##.a\u{0}b", "||u.example^$domain=a^b.com", "^$media",
    ]
    .join("\n");
    judge(
        &list,
        &[
            (from(BLOG, WkType::Script, "https://ads.example/a.js"), true),
            (from(BLOG, WkType::Script, "https://ads.example/ok/a.js"), false),
            (from(BLOG, WkType::Image, "https://imp.example/a.png"), true),
            (visit("https://scam.example/"), true),
            (popup(BLOG, "https://pop.example/"), true),
            (visit("https://pop.example/"), false),
            (from(BLOG, WkType::Script, "https://bad.example/a.js"), false),
            (from(BLOG, WkType::Script, "https://r.example/a.js"), true),
            (from(BLOG, WkType::Script, "https://c.example/a.js"), false),
            (from(NEWS, WkType::Script, "https://d.example/a.js"), true),
            (from(BLOG, WkType::Script, "https://d.example/a.js"), false),
            (from(BLOG, WkType::Media, "https://any.test/v.mp4"), true),
            (from(BLOG, WkType::Script, "https://u.example/a.js"), false),
            (visit(NEWS), false),
            (visit(BLOG), false),
        ],
    );
    judge_hiding(
        &list,
        &[
            (NEWS, ".g", false),
            (NEWS, ".s", true),
            (BLOG, ".g", true),
            ("https://safe.example/", ".g", false),
            ("https://naked.example/", ".g", false),
            ("https://google.de/", ".ent", true),
            (NEWS, ".h:has(.x)", true),
        ],
    );
}
```
