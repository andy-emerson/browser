# Block lists: tests

The tests of the block-list converter (`blocklist.md`). They are the body of
the `tests` module inside `blocklist`, so `super::*` is the converter. They
hold no code taken from adblock-rust, only filters and the rules they
mean.

```rust
use super::*;
use serde_json::Value;
```

## The expected rules

What a filter means is the reference (D110): the lists' syntax (Adblock
Plus's "How to write filters", and uBlock Origin's static filter syntax
for its own options), WebKit's documented rule format, and the recorded
decisions where the syntax leaves a choice. Every expected rule is written
in WebKit's format, as ours must write it, and shares one shape, whose
parts each test below takes as given and names only what it adds:

- a domain anchor `||` is the host or a subdomain of it, after any scheme
  (`^[^:]+:(//)?([^/]+\\.)?` and the host, Adblock Plus's guide); `|` is the
  start or the end of the address (`^`, `$`); `*` is anything (`.*`);
- a trailing `^` is a separator or the end of the address,
  `([^a-zA-Z0-9_.%-].*)?$`, and after a host only a separator,
  `[^a-zA-Z0-9_.%-]` (the guide's separator; D146, and T24's ruling: see
  "`^`: a separator" and "A separator after a host");
- a type option is its WebKit `resource-type` ("Types WebKit names"), and
  `$third-party` and `$~third-party` a `load-type` (WebKit's format);
- a filter's sites are conditions on the top page's host, `if-top-url`
  and `unless-top-url` (Q46: "A filter's sites are the top page's host");
- an exception is `ignore-previous-rules`, after what it undoes (WebKit
  applies rules in order: "Filters together");
- a list with a network filter ends its blocking list with the two
  exceptions that spare the page and pop-ups from plain filters
  (`FP_DOCUMENTS`, T24's ruling; `blocklist.md`, "Converting lists").

A `resource-type` is a set, so `normalized` sorts every `resource-type`
array, and the comparison ignores that order and nothing else. The order of the rules themselves is compared:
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
fn joined(lists: RuleLists) -> Vec<Rule> {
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

`converts_to` fails, naming the filters, if ours aren't the rules given
(`rules`, as JSON in WebKit's rule format), in anything but the order of a
`resource-type` array. Two pieces of that format recur in nearly every
test, so `written` lets a test write each as a word: `SPARES`, the two
exceptions that spare the page and pop-ups (`FP_DOCUMENTS`, below), and
`TOP(name|name)`, the expressions for
a filter's sites as conditions on the top page's host (Q46: see "A
filter's sites are the top page's host", below), two for each name, with
`google.*` for an entity ("A site under any suffix").

```rust
fn converts_to(lists: &[&str], rules: &str) {
    assert_eq!(ours(lists), written(rules), "rules for {lists:?}");
}

fn written(rules: &str) -> Value {
    let mut text = rules.replace("SPARES", FP_DOCUMENTS);
    while let Some(at) = text.find("TOP(") {
        let end = at + text[at..].find(')').expect("TOP( is closed");
        let names: Vec<Value> = text[at + 4..end].split('|').flat_map(top_expressions).collect();
        text.replace_range(at..=end, &Value::Array(names).to_string());
    }
    normalized(serde_json::from_str(&text).unwrap_or_else(|e| panic!("expected rules are JSON ({e}): {text}")))
}
```

`top_expressions` writes a name's two expressions: the host, after any
scheme, user and subdomains and before any trailing dot and port, then a
path, query or fragment, or the end. This copy of the expressions' shape
says only what ours writes; whether that shape matches the right pages is
tested apart, on addresses, by "What the expressions match".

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
```

## A site name IDNA refuses, in a network filter

A `$domain=` value that isn't ASCII and that IDNA can't turn into a domain
names no site (D120), so its filter is skipped, and one such line in a
downloaded list must not stop the conversion, or the browser. (The
converter before T24, Brave's, panicked on it, `content_blocking.rs:477`
unwrapping the result; the line here is the one that showed the crash: its
domain holds U+FFFD, the replacement character, which IDNA refuses.)

This fails if the conversion panics, or if the filter is converted to any
rule at all, the exceptions that spare the page and pop-ups included:
those are added only when some network filter converts.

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
    assert_eq!(with_bad.as_array().map(Vec::len), Some(4), "two rules and the two that spare the page and pop-ups: {with_bad}");
}
```

## A filter left with no scheme

`|ws://` is an address that starts `ws://`, a WebSocket's, and
`$~websocket` is every type but a WebSocket: together they match no load,
so the filter is skipped (D119). (A crash found in review: the converter
before T24, Brave's, set one bit for the scheme and the type, and reached
an `unreachable!` with neither left.)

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
in a downloaded list would crash the conversion. With no pattern left
each is a filter for any address (Adblock Plus's guide: a filter matches
the addresses its pattern does, and an empty pattern is every address),
with its options, written in its types' schemes (D125, option C; `||`
too, since nothing after it names a host: "A pattern that reduces to
nothing", below). This fails if any of them panics, or converts to other
rules than these.

```rust
#[test]
fn a_filter_of_only_anchors_matches_any_address() {
    let any = r#"{"action":{"type":"block"},"trigger":{"url-filter":"^https?://","resource-type":["document","fetch","font","image","media","other","script","style-sheet","svg-document"]TAIL}},{"action":{"type":"block"},"trigger":{"url-filter":"^wss?://","resource-type":["websocket"]TAIL}}"#;
    for (filter, rule) in [
        ("||", any.replace("TAIL", "")),
        ("||$third-party", any.replace("TAIL", r#","load-type":["third-party"]"#)),
        (
            "|$script",
            r#"{"action":{"type":"block"},"trigger":{"url-filter":"^https?://","resource-type":["script"]}}"#.to_string(),
        ),
    ] {
        converts_to(&[filter], &format!("[{rule},{FP_DOCUMENTS}]"));
    }
}
```

## Filters that can match nothing

A filter can contradict itself: `$third-party,~third-party` applies to
neither party, and negating every type a request can have leaves it none.
Such a filter matches no load, but in WebKit's rules an empty `load-type`
or `resource-type` means every one, so a rule for it would block every
load its pattern matches. Ours skips them (D119; the converter before T24,
Brave's, wrote the rule). (A filter left with no scheme, above, is the
third kind.)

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

## Types WebKit names

Each type option is the WebKit type of the loads it names (WebKit's
documented `resource-type` values; WebKitGTK 2.52.6 and Safari 16.0's
`readResourceType`). WebKit names all of the syntax's types but `$object`:
`$ping` (`$beacon`) is its `other` (Other, Ping and CSP reports; a
`sendBeacon` is typed Other in both, the audit's L2), and so is `$other`,
and `$websocket` is its `websocket`. `$xmlhttprequest` (`$xhr`) is its
`fetch` (an XHR or a `fetch()`, typed Fetch in both), not `raw`, which is
Fetch, WebSocket, Other and Ping together, too broad. (The converter before
T24, Brave's, wrote no type for `$ping`, `$other`, `$websocket` and
`$object`, and `raw` for `$xmlhttprequest`.)
Ours writes those names, and so a negated type's "every other type"
(`$~stylesheet`) includes them too, but for `other` beside a negated
`$ping` or `$other`: WebKit's `other` is both, so it can't be one without
the other, and a rule for it would block what the filter leaves alone
(EasyPrivacy's `||yandex.*/clck/$~ping` would block the pings), so the
type list leaves it out (D134: a filter is never widened). Since T24 a
negated type's "every other type" is every type the filter doesn't
exclude (the Agent's ruling): WebKit's `svg-document` (an SVG file loaded
as a resource, as by `<use href>`), and `document`, which is frames' pages
and the page itself, the page being spared by the exception after the
blocks (`FP_DOCUMENTS`), so a filter for frames is one rule (T24's
ruling). `$~document` is every type but the page itself, so it is the
same.
Beside a type it names (`$image,~document`), `$~document` takes nothing
more: the filter is for that type. So it is for any negated type: with a
type named, the filter is for the types named less the negated ones
(`$image,~script` is images), as Adblock Plus and uBlock Origin read it.
A filter left
with only `$object`, or with `$ping` or `$other` beside the other
negated, has no type WebKit can write, and is refused. This fails if any
of these gives other rules than shown, or if the last three convert.

```rust
fn typed(url: &str, types: &str) -> String {
    format!(r#"{{"action":{{"type":"block"}},"trigger":{{"url-filter":"{url}","resource-type":[{types}]}}}}"#)
}

#[test]
fn types_webkit_names() {
    let ads = r"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]";
    for (filter, rules) in [
        ("||ads.example^$ping", vec![typed(ads, r#""other""#)]),
        ("||ads.example^$beacon", vec![typed(ads, r#""other""#)]),
        ("||ads.example^$ping,image", vec![typed(ads, r#""image","other""#)]),
        ("||ads.example^$xhr", vec![typed(ads, r#""fetch""#)]),
        ("||ads.example^$xmlhttprequest,script", vec![typed(ads, r#""fetch","script""#)]),
        ("||ads.example^$websocket", vec![typed(ads, r#""websocket""#)]),
        ("||ads.example^$websocket,script", vec![typed(ads, r#""script","websocket""#)]),
        ("-ad-manager/$~stylesheet", vec![typed("-ad-manager/", r#""document","fetch","font","image","media","other","script","svg-document","websocket""#)]),
        ("-banner-$~script,~image", vec![typed("-banner-", r#""document","fetch","font","media","other","style-sheet","svg-document","websocket""#)]),
        ("||ads.example^$image,~script", vec![typed(ads, r#""image""#)]),
        ("||ads.example^$script,~ping", vec![typed(ads, r#""script""#)]),
        ("||ads.example^$script,font,~font", vec![typed(ads, r#""script""#)]),
        ("||ads.example^$~websocket", vec![typed(ads, r#""document","fetch","font","image","media","other","script","style-sheet","svg-document""#)]),
        ("||ads.example^$other", vec![typed(ads, r#""other""#)]),
        ("||ads.example^$other,image", vec![typed(ads, r#""image","other""#)]),
        ("||ads.example^$~ping", vec![typed(ads, r#""document","fetch","font","image","media","script","style-sheet","svg-document","websocket""#)]),
        ("||ads.example^$~other", vec![typed(ads, r#""document","fetch","font","image","media","script","style-sheet","svg-document","websocket""#)]),
        ("||ads.example^$~beacon,image", vec![typed(ads, r#""image""#)]),
        ("||ads.example^$~ping,~other", vec![typed(ads, r#""document","fetch","font","image","media","script","style-sheet","svg-document","websocket""#)]),
        ("/webtracking/*$~document,~subdocument", vec![typed("/webtracking/", r#""fetch","font","image","media","other","script","style-sheet","svg-document","websocket""#)]),
        ("||ads.example^$~document", vec![typed(ads, r#""document","fetch","font","image","media","other","script","style-sheet","svg-document","websocket""#)]),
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
Ours writes it for documents, `"resource-type":["document"]`, placed after
the exception that spares the page, so that the page itself is blocked:
while untrusted, opening a listed site is blocked by WebKit (D156), which the browser shows on its error page (D174).
(The converter before T24, Brave's, wrote it with an empty type list,
which in WebKit means every type, so it blocked everything the site loads
except the page, which its first-party document exception at the end
undid.)

Probed with WebKitGTK 2.52.6's own compiler and a web view (T2 of M5, a
rule for one path, served locally): `"resource-type":[]` alone blocked an
image and the page; followed by the first-party document exception, it
blocked the image and not the page (the conversion before D156); a
`["document"]` block after the exception blocked the page ("The URL was
blocked by a content blocker", no request reached the server) and not an
image at the same address; the same block before the exception blocked
nothing. So the place is what makes it work.

This fails if a `$document` filter gives an empty type list (every load
but the page), a type other than `document`, or a rule anywhere but after
the exception that spares the page (which would undo it).

```rust
#[test]
fn a_document_filter_blocks_the_page_itself() {
    converts_to(
        &["||ads.example^$document"],
        &format!(r#"[{FP_DOCUMENTS},{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","resource-type":["document"]}}}}]"#),
    );
}
```

The same holds with the option's other spelling and with the options that
only narrow it: `$doc`; `$document,~third-party` (kept as
`"load-type":["first-party"]`); and `$document,domain=x.com` (kept as
`"if-top-url":TOP(x.com)`). What WebKit then blocks with these narrowed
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
        format!(r#"[{FP_DOCUMENTS},{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]"{extra}}}}}]"#)
    };
    let doc = r#","resource-type":["document"]"#;
    for (filter, rules) in [
        ("||ads.example^$doc", block(doc)),
        ("||ads.example^$document,~third-party", block(&format!(r#"{doc},"load-type":["first-party"]"#))),
        ("||ads.example^$document,domain=x.com", block(&format!(r#","if-top-url":TOP(x.com){doc}"#))),
    ] {
        converts_to(&[filter], &rules);
    }
}
```

Among other filters it still comes after the exception: blocking network
rules, the exceptions, the two that spare the page and pop-ups, then the
page blocks, in list order, all in the blocking list, with element hiding in
the hiding list after it. This fails if a page block is written in list
order among the other blocks, or if the other rules move.

```rust
#[test]
fn page_blocks_come_after_the_document_exception() {
    let block = |host: &str, types: &str| {
        format!(r#"{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?{host}\\.example[^a-zA-Z0-9_.%-]"{types}}}}}"#)
    };
    let doc = r#","resource-type":["document"]"#;
    let rules = format!(
        r#"[{},{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?c\\.example[^a-zA-Z0-9_.%-]"}}}},{FP_DOCUMENTS},{},{},{{"action":{{"type":"css-display-none","selector":".ad"}},"trigger":{{"url-filter":".*"}}}}]"#,
        block("b", ""),
        block("a", doc),
        block("d", doc),
    );
    assert_eq!(
        ours(&["||a.example^$document\n||b.example^\n##.ad\n@@||c.example^\n||d.example^$document"]),
        written(&rules),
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
for the page's own load that undoes those; and the same rule again after
its own, for the page and pop-ups only, so that it undoes the pop-up
blocks of its pages too (T24's review) and no `$important` block (its
second round). This fails if the exception
gives an empty type list, which in WebKit would undo every rule for every
load from its site, is placed before the page block it undoes, or loses
its rule for its pages' loads.

```rust
#[test]
fn a_document_exception_undoes_a_page_block() {
    let rule = |typ: &str| {
        format!(r#"{{"action":{{"type":"{typ}"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","resource-type":["document"]}}}}"#)
    };
    let pages = |types: &str| format!(r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":".*","if-top-url":{}{types}}}}}"#, top("ads.example"));
    converts_to(
        &["@@||ads.example^$document\n||ads.example^$document"],
        &format!("[{},{FP_DOCUMENTS},{},{},{}]", pages(""), rule("block"), rule("ignore-previous-rules"), pages(r#","resource-type":["document","popup"]"#)),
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
documents and another type is both the page block and the other type's
rule: see "`$document` with another type".) Each has
its rule for every load of its pages too, among the other exceptions
(`on_its_pages`), and both go in the hiding list as well, after the
hiding, which they undo on their pages, as a page exception does: there
its rule for its page's own load is for documents only, since the hiding
is undone on the page, not on every page that loads its other types. In
the blocking list its types are split by where they undo
(`pages_or_rest`): its document and pop-up types after the page blocks, its other types with the
other exceptions, before the `$important` blocks, which no exception
undoes; its rule for every load of its pages is in both places, for every
type with the other exceptions and for the page and pop-ups after the page
blocks. This fails if any of them comes before a page block, loses the
document type or its other types in the blocking list, keeps them in the
hiding list, is split otherwise, or is missing from either list.

```rust
#[test]
fn every_exception_naming_documents_comes_after_the_page_blocks() {
    let rule = |typ: &str, host: &str, types: &str| {
        format!(r#"{{"action":{{"type":"{typ}"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?{host}\\.example[^a-zA-Z0-9_.%-]"{types}}}}}"#)
    };
    let pages = |host: &str| {
        format!(r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":".*","if-top-url":{}}}}}"#, top(&format!("{host}.example")))
    };
    let late_pages = |host: &str| {
        format!(r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":".*","if-top-url":{},"resource-type":["document","popup"]}}}}"#, top(&format!("{host}.example")))
    };
    let doc = r#","resource-type":["document"]"#;
    let exceptions = [
        rule("ignore-previous-rules", "a", doc),
        rule("ignore-previous-rules", "b", doc),
        rule("ignore-previous-rules", "c", r#","resource-type":["document","popup"]"#),
    ];
    let hiding = [
        rule("ignore-previous-rules", "a", doc),
        rule("ignore-previous-rules", "b", doc),
        rule("ignore-previous-rules", "c", doc),
    ];
    let rules = format!(
        r#"[{},{},{},{},{},{FP_DOCUMENTS},{},{},{},{},{},{},{},{},{},{{"action":{{"type":"css-display-none","selector":".ad"}},"trigger":{{"url-filter":".*"}}}},{},{},{},{},{},{}]"#,
        pages("a"),
        rule("ignore-previous-rules", "b", r#","resource-type":["script"]"#),
        pages("b"),
        rule("ignore-previous-rules", "c", ""),
        pages("c"),
        rule("block", "a", doc),
        rule("block", "b", doc),
        rule("block", "c", doc),
        exceptions[0],
        late_pages("a"),
        exceptions[1],
        late_pages("b"),
        exceptions[2],
        late_pages("c"),
        hiding[0],
        pages("a"),
        hiding[1],
        pages("b"),
        hiding[2],
        pages("c"),
    );
    assert_eq!(
        ours(&["@@||a.example^$document,subdocument\n@@||b.example^$document,script\n@@||c.example^$all\n||a.example^$document\n||b.example^$document\n||c.example^$document\n##.ad"]),
        written(&rules),
    );
}
```

In the hiding list, an exception naming documents and another type has
its document rule only: `@@||b.example^$document,script` undoes the hiding
on b.example's pages, and a script exception there would undo the hiding
of every page that loads a script from b.example. Its rule for its page's
own load and its rule for every load of its pages are there; nothing for
scripts is, though the blocking list keeps its script exception, as a
rule of its own among the other exceptions (group 2), apart from its
document rule (group 6). This fails if the hiding list has a rule of the
exception for another type, or lacks its document rule, or if the
blocking list doesn't split them so.

```rust
#[test]
fn the_hiding_list_has_only_an_exceptions_document_rule() {
    let lists = convert(&["@@||b.example^$document,script", "##.ad"]);
    let own = |r: &&Rule| r.action.kind == ActionKind::IgnorePreviousRules && r.trigger.url_filter != ".*";
    let types = |rules: &[Rule]| -> Vec<Option<BTreeSet<ResourceType>>> {
        rules.iter().filter(own).map(|r| r.trigger.resource_type.clone()).collect()
    };
    assert_eq!(types(&lists.hiding), vec![Some(BTreeSet::from([ResourceType::Document]))], "the hiding list: {:?}", lists.hiding);
    assert!(lists.hiding.iter().any(|r| r.trigger.url_filter == ".*" && r.trigger.if_top_url.is_some()), "the hiding list lacks the rule for every load of its pages: {:?}", lists.hiding);
    assert_eq!(
        types(&lists.blocking),
        vec![Some(BTreeSet::from([ResourceType::Script])), Some(BTreeSet::from([ResourceType::Document]))],
        "the blocking list keeps the exception's script type, apart from its document: {:?}",
        lists.blocking
    );
}
```

## A filter for pop-ups

`$popup` means a pop-up: `||host^$popup` keeps a page from opening a
window at that address with `window.open` (EasyList has 2,977 such filters
today; a link opening a new window, `target=_blank`, isn't one WebKit's
type stops). WebKit has a type for it, `"popup"`, so ours writes the filter
as written, for pop-ups (Q6; the converter before it, Brave's, refused the
option). Probed with WebKitGTK 2.52 (Q6's probe): a
`["popup"]` block stopped a `window.open` pop-up to its address before
WebKit asked for a window, and left a direct visit to the same address
alone. A pop-up block goes after the exceptions that spare the page and
pop-ups from the other blocks (`FP_DOCUMENTS`; T24: before, it went with
the other blocks, before the first-party document exception, which was
for documents only). This fails if `$popup` is refused, written for other
types too, or placed before those exceptions, which would undo it.

```rust
#[test]
fn a_popup_filter_blocks_the_popup() {
    let block = |extra: &str| {
        format!(r#"[{FP_DOCUMENTS},{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","resource-type":["popup"]{extra}}}}}]"#)
    };
    for (filter, rules) in [
        ("||ads.example^$popup", block("")),
        ("||ads.example^$popup,third-party", block(r#","load-type":["third-party"]"#)),
    ] {
        assert_eq!(ours(&[filter]), written(&rules), "rules for {filter}");
    }
}
```

`$document,popup` (seven such filters in EasyList today, for scam sites)
means both: the page, as D156 writes `$document`, and a pop-up (Q6). Ours
writes one rule for both types, `["document","popup"]`, placed with the
page blocks, after the exceptions that spare the page and pop-ups, which
would otherwise undo it. It isn't split as a filter for frames is: its document is the page,
from any party. This fails if it is refused, split, written without either
type, or placed before that exception.

```rust
#[test]
fn a_document_popup_filter_blocks_the_page_and_the_popup() {
    let rules = format!(
        r#"[{FP_DOCUMENTS},{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","resource-type":["document","popup"]}}}}]"#
    );
    assert_eq!(ours(&["||ads.example^$document,popup"]), written(&rules));
}
```

A `$popup` exception (`@@`; EasyList has 42 today, such as
`@@||accounts.google.com^$popup`) is written for pop-ups too, and goes
where it undoes every pop-up block: after the page blocks, since a
`$document,popup` block is one of them (Q5: an exception goes after what
it undoes). It is for pop-ups only, so it undoes nothing for any other
load: after a `$document,popup` block, the window opens and its page is
still blocked by the document half, as the list says. Among other
filters: the exceptions that spare the page and pop-ups, the `$popup` block, the `$document,popup` page block, then the exception. This fails
if the exception is refused, written for other types, or placed before
either block.

```rust
#[test]
fn a_popup_exception_comes_after_every_popup_block() {
    let rule = |typ: &str, types: &str| {
        format!(r#"{{"action":{{"type":"{typ}"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","resource-type":[{types}]}}}}"#)
    };
    let rules = format!(
        "[{FP_DOCUMENTS},{},{},{}]",
        rule("block", r#""popup""#),
        rule("block", r#""document","popup""#),
        rule("ignore-previous-rules", r#""popup""#),
    );
    assert_eq!(
        ours(&["@@||ads.example^$popup\n||ads.example^$popup\n||ads.example^$document,popup"]),
        written(&rules),
    );
}
```

A `$popup` filter for frames too (EasyList's `/earn.php?z=$popup,subdocument`)
is two rules: one for frames, with the other blocks, and one for the
pop-up, after the exceptions that spare the page and pop-ups (T24: before,
it was split as a filter for frames then was, the pop-up with the
frames from any party and the frames from third parties). A negated
`$~popup` means nothing (a pop-up is never one of the types a negated type
implies) and refuses the filter. This fails if the pop-up rule comes before
those exceptions, or if `$~popup` converts.

```rust
#[test]
fn a_popup_filter_for_frames_splits_and_a_negated_popup_is_refused() {
    let rules = format!(
        r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"/earn\\.php\\?z=","resource-type":["document"]}}}},{FP_DOCUMENTS},{{"action":{{"type":"block"}},"trigger":{{"url-filter":"/earn\\.php\\?z=","resource-type":["popup"]}}}}]"#
    );
    assert_eq!(ours(&["/earn.php?z=$popup,subdocument"]), written(&rules));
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
    format!(r#"{{"action":{{"type":"{typ}"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","resource-type":["popup"]{extra}}}}}"#)
}

#[test]
fn a_popup_filters_sites_are_the_openers() {
    let news = top("news.example");
    let blog = top("blog.example");
    let both = format!("{},{}", &news[..news.len() - 1], &blog[1..]);
    for (filter, rules) in [
        ("||ads.example^$popup,domain=news.example", format!(r#"[{FP_DOCUMENTS},{}]"#, popup_rule("block", &format!(r#","if-top-url":{news}"#)))),
        ("||ads.example^$popup,domain=News.Example|blog.example", format!(r#"[{FP_DOCUMENTS},{}]"#, popup_rule("block", &format!(r#","if-top-url":{both}"#)))),
        ("||ads.example^$popup,domain=~news.example", format!(r#"[{FP_DOCUMENTS},{}]"#, popup_rule("block", &format!(r#","unless-top-url":{news}"#)))),
        ("||ads.example^$popup,third-party,domain=news.example", format!(r#"[{FP_DOCUMENTS},{}]"#, popup_rule("block", &format!(r#","if-top-url":{news},"load-type":["third-party"]"#)))),
        ("||ads.example^$popup,domain=bücher.example", format!(r#"[{FP_DOCUMENTS},{}]"#, popup_rule("block", &format!(r#","if-top-url":{}"#, top("xn--bcher-kva.example"))))),
        ("@@||ads.example^$popup,domain=news.example", format!(r#"[{FP_DOCUMENTS},{}]"#, popup_rule("ignore-previous-rules", &format!(r#","if-top-url":{news}"#)))),
    ] {
        assert_eq!(ours(&[filter]), written(&rules), "rules for {filter}");
    }
}
```

A filter for pop-ups and other types with sites has one condition: every
rule's sites are the top page's now (Q46, "A filter's sites are the top
page's host", below), so the pop-up's opener and the other types' page are
the same condition. It is two rules, the pop-up's after the exceptions
that spare pop-ups (T24), and `$document,popup,domain=x` is one page block
for both types, after them. Names that can't be a
host are as for any filter (D120, D134): an "only on" name WebKit can't
read refuses the filter, an exception name is dropped. An entity
(`google.*`, any suffix) is written as one too ("A site under any
suffix", below). Names of both kinds together are one condition, as for
any filter (T24). This fails if any of these keeps `if-domain`, or
converts where it shouldn't.

```rust
#[test]
fn a_popup_filter_with_other_types_is_one_rule() {
    let x = top("x.example");
    let rule = |types: &str| {
        format!(r#"{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","if-top-url":{x},"resource-type":[{types}]}}}}"#)
    };
    let rules = format!(r#"[{},{FP_DOCUMENTS},{}]"#, rule(r#""script""#), rule(r#""popup""#));
    assert_eq!(ours(&["||ads.example^$popup,script,domain=x.example"]), written(&rules));
    let rules = format!(r#"[{FP_DOCUMENTS},{}]"#, rule(r#""document","popup""#));
    assert_eq!(ours(&["||ads.example^$document,popup,domain=x.example"]), written(&rules));
    let rules = format!(r#"[{FP_DOCUMENTS},{}]"#, popup_rule("block", &format!(r#","if-top-url":{}"#, entity("google"))));
    assert_eq!(ours(&["||ads.example^$popup,domain=google.*"]), written(&rules));
    assert_ne!(ours(&["||ads.example^$popup,domain=a.example|~b.a.example"]), serde_json::json!([]));
    assert_eq!(ours(&["||ads.example^$popup,domain=a^b.example"]), serde_json::json!([]));
    let rules = format!(r#"[{FP_DOCUMENTS},{}]"#, popup_rule("block", &format!(r#","if-top-url":{x}"#)));
    assert_eq!(ours(&["||ads.example^$popup,domain=x.example|~a^b"]), written(&rules));
}
```

## A filter's sites are the top page's host

A filter's sites (`$domain=news.example`, `news.example##.ad`, and their
`~` exceptions) mean, in the list's syntax, the page the filter is on: a
request is judged by the page it is made from, a hiding filter by the
page it hides on, and a site includes its subdomains ("`example.com##.ad`
already applies on `news.example.com`", Adblock Plus's guide). WebKit's
`if-domain` and `unless-domain`, which the converter before T24 (Brave's)
wrote, are expressions over the top page's address that match a `scheme://name`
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
as the list means them (the converter before T24 wrote `if-domain`
without the `*`, the exact host only). Which page that is, is WebKit's top page for every type, as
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
        format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]"{cond}}}}},{FP_DOCUMENTS}]"#)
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
the pages it names, wherever their address names another. A filter's
names of both kinds (`$domain=a.com|~b.a.com`: on a.com but not on its
b subdomain) were refused, as WebKit takes one condition per trigger; since
T24 they are one condition, the names as written less the exceptions under
them, label by label, as for a hiding exception under a site (the Agent's
ruling; none of today's lists has one). This fails if the exception keeps
`if-domain`, or if a filter with names of both kinds isn't one condition
on the right pages.

```rust
#[test]
fn an_exceptions_sites_are_the_top_pages_host_and_both_kinds_are_refused() {
    let news = top("news.example");
    let rules = format!(
        r#"[{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?cdn\\.example[^a-zA-Z0-9_.%-]","if-top-url":{news},"resource-type":["script"]}}}},{FP_DOCUMENTS}]"#
    );
    let filter = "@@||cdn.example^$script,domain=news.example";
    assert_eq!(ours(&[filter]), written(&rules));
    for (filter, not_on) in [("||ads.example^$domain=a.example|~b.a.example", "http://b.a.example/"), ("a.example,~b.a.example##.ad", "http://x.b.a.example/")] {
        let rules = ours(&[filter]);
        let sites: Vec<&str> = rules[0]["trigger"]["if-top-url"].as_array().expect("if-top-url").iter().filter_map(Value::as_str).collect();
        assert!(rules[0]["trigger"].get("unless-top-url").is_none(), "{filter}: one condition");
        assert!(sites.iter().any(|e| matches_top(e, "http://a.example/")) && sites.iter().any(|e| matches_top(e, "http://c.a.example/")), "{filter}: {sites:?}");
        assert!(!sites.iter().any(|e| matches_top(e, not_on)), "{filter} on {not_on}: {sites:?}");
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
read without regard to case; 26 in today's lists, and 4 more for pop-ups,
which the converter before T24, Brave's, refused). WebKit's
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
exception that spares the page, which still keeps it off the page the user
goes to, as for any block (probed with WebKitGTK 2.52.6, the audit's L1: a
block, then an exception, then the same block, blocked). (The converter
before T24, Brave's, wrote it as if the option were absent, so the
exception undid it.) One that is for frames too (no type, or
`$subdocument`) is written again for frames alone after the page
exceptions (`frames_of`), which undo documents, so that none undoes its
frames either. An exception marked `$important` is an exception. This
fails if any of these gives other rules than shown, or out of that order.

```rust
#[test]
fn an_important_filter_comes_after_the_exceptions() {
    const FRAMES: &str = r#","resource-type":["document"],"load-context":["child-frame"]"#;
    let rule = |typ: &str, host: &str, extra: &str| {
        format!(r#"{{"action":{{"type":"{typ}"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?{host}\\.example[^a-zA-Z0-9_.%-]"{extra}}}}}"#)
    };
    for (list, rules) in [
        (
            "@@||ads.example^\n||ads.example^$important\n||other.example^",
            vec![rule("block", "other", ""), rule("ignore-previous-rules", "ads", ""), rule("block", "ads", ""), FP_DOCUMENTS.to_string(), rule("block", "ads", FRAMES)],
        ),
        (
            "||ads.example^$important,script,subdocument\n@@||ads.example^",
            vec![
                rule("ignore-previous-rules", "ads", ""),
                rule("block", "ads", r#","resource-type":["document","script"]"#),
                FP_DOCUMENTS.to_string(),
                rule("block", "ads", FRAMES),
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
blocked `/AdX.txt`, not `/adx.txt`; Safari 16.0 has it too). Ours keeps the pattern's case (a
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
    let cased = RequestFilter::parse("/AdX$match-case").ok().map(|f| f.identity());
    let plain = RequestFilter::parse("/adx").ok().map(|f| f.identity());
    assert!(cased.is_some() && cased != plain, "a $match-case filter is another filter for $badfilter");
}
```

`$to=name` means the request is to that site (its host the name or a
subdomain of it; uBlock Origin's syntax). A rule has one `url-filter`, so ours
writes, for each name, the filter's pattern after an address of that host:
the scheme (each type's, as for "any address": `/ads/*$to=cdn.example`,
with no type, has its two expressions for WebSockets and for the other
types), any user part, the host, a port, then a `/`, `?` or `#` and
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
    assert_eq!(urls("/ads/*$to=cdn.example").len(), 4, "two expressions, each for WebSockets and for the other types");
    assert_eq!(urls("||sub.cdn.example^$to=cdn.example"), urls("||sub.cdn.example^"));
    for filter in ["||cdn.example^$to=other.example", "/ads/*$to=~cdn.example", "|https://cdn.example/$to=cdn.example", "/a[0-9]/$to=cdn.example"] {
        assert_eq!(ours(&[filter]), serde_json::json!([]), "rules for {filter}");
    }
}
```

## A page's hiding switched off

`@@||site^$generichide` (or `$ghide`) means: on that site's pages, the
generic hiding filters (no names as written: `##sel`, `~x##sel`) don't
apply, and the site's own ones still do (Adblock Plus's and uBlock Origin's
meaning; AdGuard's names the generic ones so). Ours
writes it in the hiding list only, as an exception for every load whose
top page is on the site (`ignore-previous-rules`, `url-filter` `.*`, the
site as the top page's host: `on_its_pages`), placed after the generic
hiding rules and before the site's own: on each load the page makes it
undoes the generic hiding, and WebKit leaves out the list's sheet of
generic hiding, while the site's own hiding, after it, stays. It is in no
list with blocks, so it undoes none (T21 part C). With no pattern, its
sites are the condition; with a pattern and sites, which can't be one
condition, it falls back to an exception for the site's own page loads
(for documents in the top frame; T24: from the first party, which took in
the site's own frames too), which holds only until the page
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
    let block = r#"{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]"}}"#;
    let news = format!(r#","if-top-url":{}"#, top("news.example"));
    let blog = format!(r#","unless-top-url":{}"#, top("blog.example"));
    let gh = pages(&news);
    let own_load = format!(
        r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?news\\.example[^a-zA-Z0-9_.%-]","if-top-url":{},"resource-type":["document"],"load-context":["top-frame"]}}}}"#,
        top("a.example")
    );
    let plain = r#"{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?news\\.example[^a-zA-Z0-9_.%-]"}}"#;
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
        let f = RequestFilter::parse(filter).expect("parses");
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
        let f = RequestFilter::parse(filter).expect("parses");
        let own = request_rules(&f).expect("its own load's rules convert");
        let lists = convert(&[filter]);
        let json = |r: &Rule| serde_json::to_value(r).expect("serializes");
        let blocking: Vec<Value> = lists.blocking.iter().map(json).collect();
        assert!(own.iter().all(|r| blocking.contains(&json(r))), "the blocking list for {filter} lacks its own load's rules {own:?}: {blocking:?}");
        let every_load: Vec<&Rule> = lists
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
    assert!(lists.blocking.iter().all(|r| r.action.kind != ActionKind::CssDisplayNone), "{:?}", lists.blocking);
    assert!(lists.hiding.iter().all(|r| r.action.kind != ActionKind::Block), "{:?}", lists.hiding);
    assert_eq!(lists.blocking.iter().filter(|r| r.action.kind == ActionKind::Block).count(), 1);
    assert_eq!(lists.hiding.iter().filter(|r| r.action.kind == ActionKind::CssDisplayNone).count(), 1);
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
blocked, with no stand-in. Not when it is `$important`:
that overrides an exception the list made because blocking broke the site,
and the stand-in is what keeps the site working; without it, blocking
would break the site again, so it stays refused. Nor an exception
(`@@...$redirect=`), which in the list's syntax turns off only the
stand-in, not the block, so as a plain exception it would undo blocks it
doesn't mean to. `$redirect-rule=` redirects only what another filter
blocks, and blocks nothing itself: for us it adds nothing, and is refused.
A `$badfilter` of a redirect filter cancels it, not the plain filter
without the option (D117: the option is part of what the filter is). This fails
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
(259 of EasyList's hiding filters on 20 Nov 2026 have only entities, 68
more an entity beside other sites, and one network filter of EasyPrivacy;
the converter before T24, Brave's, refused the first and dropped the
entity from the second.) Ours writes it as top-page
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
hide what the hiding filters of that selector hide (Adblock Plus's guide).
Written as a hiding rule of its own, "hide everywhere but there" (as the
converter before T24, Brave's, wrote it), it would do nothing
where a generic filter of that selector already hides everywhere (305 of
EasyList's 340 on 20 Nov 2026), and hide the selector on every other site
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
`_ - . %`, or the end of the address (Adblock Plus's guide). In the middle
of a pattern it is the separator class, `[^a-zA-Z0-9_.%-]` (D146: the
converter before T24, Brave's, wrote a literal caret, `\^`, which no
address has, so those filters never matched). In the middle, a separator
can't be the end of the address, since more of the pattern follows; a
trailing one is the class or the end, `([^a-zA-Z0-9_.%-].*)?$` (T24's
ruling).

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

The rest of the rule is the shape every rule here has ("The expected
rules"), with the trailing `^` as the class or the end. This fails if
either separator is written any other way.

```rust
#[test]
fn a_separator_in_the_middle_is_a_character_class() {
    converts_to(
        &["||ads.example^*/track?^"],
        &format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-].*/track\\?([^a-zA-Z0-9_.%-].*)?$"}}}},{FP_DOCUMENTS}]"#),
    );
}
```

## A pattern that reduces to nothing

Some patterns made only of wildcards (`*`) and separators (`^`) come out
as an empty expression: the parser drops a leading and a trailing `*`, and
a `^` that is all that is left is a separator or the end, which every
address has. Such a filter matches any address (Adblock Plus's guide), and
WebKit refuses an empty `url-filter`, and with it the whole rule set. Ours
writes "any address" in the schemes each type's requests use, as for a
filter with no pattern at all (D125, reopened 2026-11-22, option C):
`^https?://` for a type other than WebSockets, and, for a filter with no
type, also `^wss?://` for WebSockets, in a rule of its own, the other rule
then being for every type but WebSockets. (The converter before T24,
Brave's, wrote the empty expression.)

This fails if any of these gives an empty `url-filter`, or anything but
these rules, each "any address" with its filter's types.

```rust
#[test]
fn a_pattern_that_reduces_to_nothing_means_any_address() {
    for (filter, rules) in [
        ("^$image", r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https?://","resource-type":["image"]}},SPARES]"#),
        ("*^", r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https?://","resource-type":["document","fetch","font","image","media","other","script","style-sheet","svg-document"]}},{"action":{"type":"block"},"trigger":{"url-filter":"^wss?://","resource-type":["websocket"]}},SPARES]"#),
        ("^*", r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https?://","resource-type":["document","fetch","font","image","media","other","script","style-sheet","svg-document"]}},{"action":{"type":"block"},"trigger":{"url-filter":"^wss?://","resource-type":["websocket"]}},SPARES]"#),
        ("@@^$image", r#"[{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^https?://","resource-type":["image"]}},SPARES]"#),
    ] {
        converts_to(&[filter], rules);
    }
}
```

A host anchor with nothing after it (`||`, `||$image`) is such a pattern
too: nothing names a host, so it is any address, in its types' schemes,
like `^$image`. Written as a host anchor, `^[^:]+:(//)?([^/]+\.)?`, it
would match any address with a colon, `blob:` loads among them, which
D125's option C keeps out. A host anchor followed only by a separator
(`||^`, `||^$image`) names no host either, and is the same. Nor does one
followed by a wildcard (`||*^$image`): it starts as any address, and its
wildcard and separator follow. This fails if any of them blocks a `blob:`
image or misses an `https:` one, or if the first three give other rules
than `^$image`'s (`||` alone: "A filter that is only its anchors",
above).

```rust
#[test]
fn a_host_anchor_with_nothing_after_it_means_any_address() {
    let image = |url: &str| from(BLOG, WkType::Image, url);
    for filter in ["||$image", "||^$image", "||*^$image"] {
        judge(filter, &[(image("https://cdn.test/a.png"), true), (image("blob:https://blog.test/0b6f9c2e"), false)]);
    }
    for filter in ["||$image", "||^$image"] {
        assert_eq!(ours(&[filter]), ours(&["^$image"]), "{filter} is any address");
    }
    assert_eq!(ours(&["||^"]), ours(&["^"]), "||^ is any address");
}
```

Only an empty expression changes. Patterns that leave an anchor or a
wildcard behind keep their own expression, as the shape of every rule
writes it ("The expected rules"): `|^` gives `^`, `^|` and `*^|` give `$`,
and `**^` gives `.*` and a trailing separator, each matching any address
already. This fails if "any address" replaces more than the empty
expression.

```rust
#[test]
fn a_pattern_that_leaves_something_keeps_its_expression() {
    for (filter, url_filter) in [("|^", "^"), ("^|", "$"), ("*^|", "$"), ("**^", ".*([^a-zA-Z0-9_.%-].*)?$")] {
        let rules = format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"{url_filter}"}}}},SPARES]"#);
        converts_to(&[filter], &rules);
    }
}
```

## The parser's edges

Three edges of the syntax that the tests above don't reach (mutation
testing, M5 T14, found them untested in the converter before T24), each
with the rules it means: the cosmetic markers' length, a pattern of one
slash, and an anchor before a lone `*` (Adblock Plus's guide).

A line is cosmetic when a second `#` comes within the four bytes after its
first (`line_kind`: the longest marker, `#@$?#`, is five characters). `#abc#` has it as the fourth byte: cosmetic,
and not one that parses, so nothing. `ab#cdef#g` has it as the fifth: a
network filter. This fails if the window is shorter or longer than four
bytes.

```rust
#[test]
fn a_second_sharp_within_four_bytes_makes_a_line_cosmetic() {
    converts_to(&["#abc#"], "[]");
    converts_to(
        &["ab#cdef#g"],
        &format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"ab#cdef#g"}}}},{FP_DOCUMENTS}]"#),
    );
}
```

A pattern between slashes is a regular expression ("Full regular
expressions"); but a pattern that is one slash (`/$image`, found
in M4's mutation testing) starts and ends with that same slash and is no regular expression:
it blocks any address with a slash. This fails if a pattern of one slash
is taken for a regular expression.

```rust
#[test]
fn a_pattern_of_one_slash_is_no_regular_expression() {
    for (filter, action) in [("/$image", "block"), ("@@/$image", "ignore-previous-rules")] {
        let rule = format!(r#"{{"action":{{"type":"{action}"}},"trigger":{{"url-filter":"/","resource-type":["image"]}}}}"#);
        converts_to(&[filter], &format!("[{rule},{FP_DOCUMENTS}]"));
    }
}
```

A pattern that is one `*` is nothing once the parser drops its trailing
`*`, and then it has no leading `*` left to drop: a start anchor before it
(`|*`) stays part of what the filter is, though, with no pattern, it
changes no rule. A `$badfilter` cancels only a filter that is the same
apart from it (D117), so `|*$image,badfilter` doesn't cancel `*$image`.
This fails if the parser drops a leading `*` from an empty pattern,
which takes the anchor away.

```rust
#[test]
fn an_anchored_star_is_not_the_same_filter_as_a_star() {
    converts_to(
        &["*$image\n|*$image,badfilter"],
        &format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^https?://","resource-type":["image"]}}}},{FP_DOCUMENTS}]"#),
    );
    converts_to(&["*$image\n*$image,badfilter"], "[]");
}
```

The two exceptions every blocking list has after its blocks and
exceptions: one for every page's own document, and one for every pop-up
(`blocklist.md`, "Converting lists", group 4), as JSON for two rules of a
list (T24's ruling: the lists' syntax spares the page and pop-ups from
plain filters; the converter before T24, Brave's, wrote one first-party
document exception instead, which spared frames from the page's own site
too, and no pop-up). Tests write it as `SPARES` ("The expected rules").

```rust
const FP_DOCUMENTS: &str = r#"{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-context":["top-frame"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["popup"]}}"#;
```

## A NUL character

WebKit cuts a pattern off at a NUL (U+0000), and refuses the whole rule
set. A filter with a NUL anywhere is skipped (D129). This fails if any of these converts to any rule: a NUL in a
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
such a site name (D120), which written as it is would make WebKit refuse
the whole set. These are the lines a reviewer found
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
literal) and `a_b.com` convert, each as a site's two expressions (Q46).

```rust
#[test]
fn site_names_webkit_reads_as_written_still_convert() {
    converts_to(
        &["a]b.com##.ad"],
        r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","if-top-url":TOP(a]b.com)}}]"#,
    );
    converts_to(
        &["||x^$domain=a_b.com"],
        r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x[^a-zA-Z0-9_.%-]","if-top-url":TOP(a_b.com)}},SPARES]"#,
    );
}
```

## Exception names WebKit can't read

In a filter's exceptions (`~name`, written in `unless-top-url`), a name
WebKit can't read is dropped and the filter kept (D134). Such a name can't
be a real host name, so no page is on it: dropping it excepts no page the
filter applied to, and doesn't make WebKit refuse the set. (WebKit itself would read some of these as patterns that
match real hosts, `*a(b)c.com` matching `abc.com`; the `[` names, such as
`[::1]`, it never matches.) EasyPrivacy's `||0.0.0.0^` and
`||[::]^` filters are the case today: their `~[::1]` and `~[::]` go, and
the rest of each rule is the shape every rule has ("The expected rules").
If no exception is left, the rule has no `unless-top-url` at all, since
WebKit refuses an empty list. Once dropped,
a name no longer makes "only on" and "except on" sites a combination WebKit
can't express, so `x.com,~a^b.com` is simply "only on `x.com`".

This fails if any of these gives other rules than shown.

```rust
#[test]
fn an_exception_name_webkit_cant_read_is_dropped() {
    let block_x = r#"{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x[^a-zA-Z0-9_.%-]"}}"#;
    let cases: [(&str, String); 8] = [
        (
            "||0.0.0.0^$third-party,domain=~0.0.0.0|~127.0.0.1|~[::1]|~[::]|~local|~localhost",
            format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?0\\.0\\.0\\.0[^a-zA-Z0-9_.%-]","unless-top-url":TOP(0.0.0.0|127.0.0.1|local|localhost),"load-type":["third-party"]}}}},{FP_DOCUMENTS}]"#),
        ),
        (
            "~a^b.com,~x.com##.ad",
            r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","unless-top-url":TOP(x.com)}}]"#.to_string(),
        ),
        ("||x^$domain=~a^b", format!("[{block_x},{FP_DOCUMENTS}]")),
        ("||x^$domain=~a[z-a.com|~(b", format!("[{block_x},{FP_DOCUMENTS}]")),
        ("~a^b.com##.ad", r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*"}}]"#.to_string()),
        ("~,##.ad", r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*"}}]"#.to_string()),
        (
            "x.com,~a^b.com##.ad",
            r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","if-top-url":TOP(x.com)}}]"#.to_string(),
        ),
        (
            "||x^$domain=y.com|~a^b",
            format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x[^a-zA-Z0-9_.%-]","if-top-url":TOP(y.com)}}}},{FP_DOCUMENTS}]"#),
        ),
    ];
    let differ: Vec<&str> = cases
        .iter()
        .filter(|(filter, rules)| ours(&[filter]) != written(rules))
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
    assert_eq!(HidingFilter::parse("~x.com#@#.ad").err(), Some(HidingFilterError::NegatedException));
    assert_eq!(HidingFilter::parse("x.com,~a^b.com#@#.ad").err(), Some(HidingFilterError::NegatedException));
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
network and cosmetic filters alike (CA-P3, ruled B). Dropped from a
cosmetic filter, as the converter before T24 (Brave's) did, it would widen
the filter (`xn--zz.example##.ad` hides
`.ad` on every site, and so does the un-hide `xn--zz.example#@#.ad`); that
converter panicked on one in a network filter ("A site name IDNA refuses,
in a network filter", above). None of today's lists has such a name.

An "only on" name IDNA refuses refuses the filter, and a `#@#` filter has
no rule of its own (its name IDNA refuses excepts nothing). This fails if
any of these converts to any rule, a generic hide for the `#@#` filters
included.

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
    let block_x = r#"{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x[^a-zA-Z0-9_.%-]"}}"#;
    let cases: [(&str, String); 4] = [
        ("||x^$domain=~a\u{FFFD}.com", format!("[{block_x},{FP_DOCUMENTS}]")),
        (
            "||x^$domain=y.com|~a\u{FFFD}.com",
            format!(r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x[^a-zA-Z0-9_.%-]","if-top-url":TOP(y.com)}}}},{FP_DOCUMENTS}]"#),
        ),
        ("~xn--zz.example##.ad", r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*"}}]"#.to_string()),
        (
            "x.com,~xn--zz.example##.ad",
            r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","if-top-url":TOP(x.com)}}]"#.to_string(),
        ),
    ];
    let differ: Vec<(&str, Value)> = cases
        .iter()
        .map(|(filter, _)| (*filter, ours(&[filter])))
        .zip(cases.iter())
        .filter(|((_, got), (_, rules))| *got != written(rules))
        .map(|(got, _)| got)
        .collect();
    assert!(differ.is_empty(), "these give other rules than shown: {differ:?}");
}
```

## Filters, one at a time

Each filter here is converted on its own and compared with the rules it
means, in the shape of "The expected rules". They cover the kinds of
filter in EasyList and EasyPrivacy, and the kinds the converter skips;
what backs each kind is named with it:

- **Blocking** filters, by Adblock Plus's guide: a domain anchor (`||`), a
  path, one with a `#` in its path and no anchor (`/ad#x`: a network
  filter, not element hiding, since no second `#` follows within four
  characters), a start anchor (`|`), an end anchor, wildcards and trailing
  separators (`*`, `^`), and capitals. A scheme anchor is that scheme
  only: `|ws://` is an address that starts `ws://`, and `|http*://` is
  `http`, anything, `://`. (A separator in the middle: see "A separator in
  the middle of a pattern".)
- **Exceptions** (`@@`), which become `ignore-previous-rules` (WebKit's
  format).
- **Party:** `$third-party`, `$~third-party` and `$1p`, `$3p` (WebKit's
  `load-type`).
- **Domains:** `$domain=` with one or more domains, negated ones, both kinds
  together (one condition, since T24: an exception that isn't under a
  name, as here, takes nothing out of it; Q46), a Unicode domain (written
  as punycode, as an address carries it), an empty one, a repeated option,
  a malformed one kept as written (`a..b`: no page is on it), and a regular
  expression (skipped, as a site that isn't a host name: D120).
- **Types** ("Types WebKit names"): `$script`, `$image`, `$stylesheet`,
  `$font`, `$media`, `$xhr`, negated types (a rule for every other type),
  `$subdocument` and `$frame`, `$all`, and `$object`, which WebKit has no
  type for (skipped). (`$document`: see "A filter for the page itself";
  `$popup`: "A filter for pop-ups"; `$redirect=`, a plain block: "A
  redirect filter"; regular expressions, `/.../`: "Full regular
  expressions".)
- **Options WebKit's rules can't hold**, each skipped: `$redirect-rule`,
  `$csp`, `$removeparam`, `$generichide` on a block, `$badfilter` on its
  own, and `$method` (since T24: WebKit can't hold the condition, and
  writing it for every method widens it, the Agent's ruling); and
  `$important` on its own, a plain block (its place among other rules: "An
  important filter isn't undone by an exception"). (`$elemhide`: judged by
  "`$generichide` and `$elemhide`", below.)
- **Element hiding** (`##`, WebKit's `css-display-none`): generic and per
  site, several sites, negated sites, a Unicode site, a site that is
  AdGuard's regular expression beside a usable one (`/re/,example.com`:
  converted for the usable one), several selectors, a selector that isn't
  ASCII (written with CSS escapes since T24), and the extended syntax,
  `#?#` and `:has-text()` (skipped since T24: WebKit's CSS can't parse
  them). (A site IDNA refuses: "Site names IDNA refuses"; an exception,
  `#@#`: "A hiding exception undoes the hiding it names".)
- **Cosmetic filters WebKit can't run**, each skipped: scriptlets (`+js`),
  actions (`:style`, `:remove()`), HTML filtering (`##^`).

Each fails if our rules for that filter differ from those in anything but
the order of a `resource-type` array.

```rust
const ONE_AT_A_TIME: &[(&str, &str)] = &[
    (r#"||ads.example.com^"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example\\.com[^a-zA-Z0-9_.%-]"}},SPARES]"#),
    (r#"||ads.example.com/banner/*.gif"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example\\.com/banner/.*\\.gif"}},SPARES]"#),
    (r#"/banner/ad-"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"/banner/ad-"}},SPARES]"#),
    (r#"&ad_type="#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"&ad_type="}},SPARES]"#),
    (r#"|https://track.example/"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https://track\\.example/"}},SPARES]"#),
    (r#"|http://ads.example/pixel|"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^http://ads\\.example/pixel$"}},SPARES]"#),
    (r#"@@||ads.example.com/allowed^"#, r#"[{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example\\.com/allowed([^a-zA-Z0-9_.%-].*)?$"}},SPARES]"#),
    (r#"@@||cdn.example^$script,domain=news.example"#, r#"[{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?cdn\\.example[^a-zA-Z0-9_.%-]","if-top-url":TOP(news.example),"resource-type":["script"]}},SPARES]"#),
    (r#"||tracker.example^$third-party"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?tracker\\.example[^a-zA-Z0-9_.%-]","load-type":["third-party"]}},SPARES]"#),
    (r#"||tracker.example^$~third-party"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?tracker\\.example[^a-zA-Z0-9_.%-]","load-type":["first-party"]}},SPARES]"#),
    (r#"||tracker.example^$1p"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?tracker\\.example[^a-zA-Z0-9_.%-]","load-type":["first-party"]}},SPARES]"#),
    (r#"||ads.example^$domain=news.example|blog.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","if-top-url":TOP(news.example|blog.example)}},SPARES]"#),
    (r#"||ads.example^$domain=~news.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","unless-top-url":TOP(news.example)}},SPARES]"#),
    (r#"||ads.example^$domain=news.example|~blog.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","if-top-url":TOP(news.example)}},SPARES]"#),
    (r#"||ads.example^$domain=Bücher.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","if-top-url":TOP(xn--bcher-kva.example)}},SPARES]"#),
    (r#"||bücher.example^"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?xn--bcher-kva\\.example[^a-zA-Z0-9_.%-]"}},SPARES]"#),
    (r#"||ads.example/script.js$script"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example/script\\.js","resource-type":["script"]}},SPARES]"#),
    (r#"||ads.example/pic$image"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example/pic","resource-type":["image"]}},SPARES]"#),
    (r#"&subaffid=%$subdocument,third-party"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"&subaffid=%","resource-type":["document"],"load-type":["third-party"]}},SPARES]"#),
    (r#"||ads.example^$xmlhttprequest,font,media,stylesheet"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","resource-type":["fetch", "font", "media", "style-sheet"]}},SPARES]"#),
    (r#"||ads.example^$object"#, r#"[]"#),
    (r#"||ads.example^$all"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]"}},SPARES,{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","resource-type":["document", "popup"]}}]"#),
    (r#"||ads.example^$important"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]"}},SPARES,{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","resource-type":["document"],"load-context":["child-frame"]}}]"#),
    (r#"||ads.example^$redirect-rule=noopjs"#, r#"[]"#),
    (r#"||ads.example^$csp=script-src 'none'"#, r#"[]"#),
    (r#"||ads.example^$removeparam=utm_source"#, r#"[]"#),
    (r#"||ads.example^$generichide"#, r#"[]"#),
    (r#"||ads.example^$method=post"#, r#"[]"#),
    (r#"/ad-*.js^$script"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"/ad-.*\\.js([^a-zA-Z0-9_.%-].*)?$","resource-type":["script"]}},SPARES]"#),
    (r#"ws://ads.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"ws://ads\\.example"}},SPARES]"#),
    (r#"||ads.example^$domain=/news\.example/"#, r#"[]"#),
    (r#"##.ad-banner"#, r#"[{"action":{"type":"css-display-none","selector":".ad-banner"},"trigger":{"url-filter":".*"}}]"#),
    (r#"###ad-top"#, r##"[{"action":{"type":"css-display-none","selector":"#ad-top"},"trigger":{"url-filter":".*"}}]"##),
    (r#"##div[id^="ad-"]"#, r#"[{"action":{"type":"css-display-none","selector":"div[id^=\"ad-\"]"},"trigger":{"url-filter":".*"}}]"#),
    (r#"news.example##.sidebar-ad"#, r#"[{"action":{"type":"css-display-none","selector":".sidebar-ad"},"trigger":{"url-filter":".*","if-top-url":TOP(news.example)}}]"#),
    (r#"news.example,blog.example##.promo"#, r#"[{"action":{"type":"css-display-none","selector":".promo"},"trigger":{"url-filter":".*","if-top-url":TOP(news.example|blog.example)}}]"#),
    (r#"~news.example##.sponsored"#, r#"[{"action":{"type":"css-display-none","selector":".sponsored"},"trigger":{"url-filter":".*","unless-top-url":TOP(news.example)}}]"#),
    (r#"bücher.example##.ad"#, r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","if-top-url":TOP(xn--bcher-kva.example)}}]"#),
    (r#"news.example##+js(set-constant, ads, false)"#, r#"[]"#),
    (r#"news.example##.ad:style(display: none)"#, r#"[]"#),
    (r#"news.example##.ad:remove()"#, r#"[]"#),
    (r#"news.example#?#.ad:-abp-has(.sponsor)"#, r#"[]"#),
    (r#"news.example##.ad:has-text(Sponsored)"#, r#"[]"#),
    (r#"news.example##^script:has-text(ad)"#, r#"[]"#),
    (r#"||ads.example^$badfilter"#, r#"[]"#),
    (r#"||a.example^$domain=x.example,domain=y.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?a\\.example[^a-zA-Z0-9_.%-]","if-top-url":TOP(x.example)}},SPARES]"#),
    (r#"||ads.example^$domain=a..b"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","if-top-url":TOP(a..b)}},SPARES]"#),
    (r#"|ws://"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^ws://"}},SPARES]"#),
    (r#"|http://"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^http://"}},SPARES]"#),
    (r#"|https://"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https://"}},SPARES]"#),
    (r#"|http*://"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^http.*://"}},SPARES]"#),
    (r#"*$third-party,domain=example.com"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https?://","if-top-url":TOP(example.com),"resource-type":["document","fetch","font","image","media","other","script","style-sheet","svg-document"],"load-type":["third-party"]}},{"action":{"type":"block"},"trigger":{"url-filter":"^wss?://","if-top-url":TOP(example.com),"resource-type":["websocket"],"load-type":["third-party"]}},SPARES]"#),
    (r#"||example.com^$script,third-party,domain=~a.example|~b.example"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?example\\.com[^a-zA-Z0-9_.%-]","unless-top-url":TOP(a.example|b.example),"resource-type":["script"],"load-type":["third-party"]}},SPARES]"#),
    (r#"example.com##.ad,.ads"#, r#"[{"action":{"type":"css-display-none","selector":".ad,.ads"},"trigger":{"url-filter":".*","if-top-url":TOP(example.com)}}]"#),
    (r#"##.ünicode"#, r#"[{"action":{"type":"css-display-none","selector":".\\fc nicode"},"trigger":{"url-filter":".*"}}]"#),
    (r#"||example.com^$3p,image"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?example\\.com[^a-zA-Z0-9_.%-]","resource-type":["image"],"load-type":["third-party"]}},SPARES]"#),
    (r#"||Example.COM/Path^"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?example\\.com/path([^a-zA-Z0-9_.%-].*)?$"}},SPARES]"#),
    (r#"||ads.example/$script,subdocument"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example/","resource-type":["document", "script"]}},SPARES]"#),
    (r#"||ads.example^$frame,third-party"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]","resource-type":["document"],"load-type":["third-party"]}},SPARES]"#),
    (r#"||ads.example^$method=put"#, r#"[]"#),
    (r#"/ad#x$image"#, r#"[{"action":{"type":"block"},"trigger":{"url-filter":"/ad#x","resource-type":["image"]}},SPARES]"#),
    (r#"/re/,example.com##.ad"#, r#"[{"action":{"type":"css-display-none","selector":".ad"},"trigger":{"url-filter":".*","if-top-url":TOP(example.com)}}]"#),
];
```

```rust
#[test]
fn each_kind_of_filter_converts_as_it_means() {
    for (filter, rules) in ONE_AT_A_TIME {
        converts_to(&[filter], rules);
    }
}
```

## Filters together

Some of what the converter does is about a list as a whole: each of these
lists is converted as one, and what backs each expected list is said
with it.

A `$badfilter` cancels the filter it repeats, and itself (uBlock Origin's
static filter syntax; D117): this fails if
`||ads.example^` survives, or if `||other.example^` is lost with it.

```rust
#[test]
fn a_badfilter_cancels_its_filter() {
    converts_to(
        &["||ads.example^\n||ads.example^$badfilter\n||other.example^"],
        r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?other\\.example[^a-zA-Z0-9_.%-]"}},SPARES]"#,
    );
}
```

A `$badfilter` cancels only the filter it really repeats (D117's exact
identity, which reads a filter's parts): a filter for `a.com` and one for
everywhere but `a.com` are different filters, so the first filter of each
list survives, with its rules alone. (The converter before T24, Brave's,
hashed the allowed sites and then the negated ones with nothing between,
so the two hashed the same and each list converted to no rules at all.)
This fails if the identity starts confusing allowed and negated sites.

```rust
#[test]
fn a_badfilter_for_negated_sites_doesnt_cancel_allowed_ones() {
    converts_to(
        &["||x^$domain=a.com\n||x^$domain=~a.com,badfilter"],
        r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x[^a-zA-Z0-9_.%-]","if-top-url":TOP(a.com)}},SPARES]"#,
    );
    converts_to(
        &["||x^$domain=b.com|a.com\n||x^$domain=a.com|~b.com,badfilter"],
        r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?x[^a-zA-Z0-9_.%-]","if-top-url":TOP(b.com|a.com)}},SPARES]"#,
    );
}
```

A `$to=` filter's sites are its sites too, in any order and any case
(D117): a `$badfilter` naming them in another order, or another case,
cancels the filter. This fails if either survives.

```rust
#[test]
fn a_badfilter_cancels_its_filter_whatever_the_order_of_its_to_sites() {
    converts_to(&["/ads/*$to=a.example|b.example\n/ads/*$to=b.example|a.example,badfilter"], "[]");
    converts_to(&["/ads/*$to=a.example\n/ads/*$to=A.example,badfilter"], "[]");
}
```

The order: blocking network rules first, in list order, then every
`ignore-previous-rules` rule, so that an exception undoes the blocks
before it (WebKit applies rules in order), then the two exceptions that
spare the page and pop-ups, then element hiding. Hiding goes after those
exceptions because the one for the page matches every page's own load: on
it, WebKit drops every earlier action, hiding among them, and leaves out
the list's sheet of generic hiding (`ContentExtensionsBackend.cpp`, which
adds that sheet only if no `ignore-previous-rules` rule matched). So a
page hid nothing on its own load; only a later load the page made (an
image, a script) added the hiding. Probed with WebKitGTK 2.52.6 (M5, a
page that loads nothing, and the same page after it loads an image):
with hiding before the exception (the order of the converter before T24,
Brave's), neither the generic hide nor a site's hid anything on
the page until the image loaded; with hiding after the exception, both
hid at once, on the page and in a frame from another site, and a page
exception (`@@...$document`) after them still undid them on its page, on
its load. (Placed after the exceptions, the hiding isn't undone by a
network exception that matches the page's own load, such as
`@@||site^$subdocument`: in the list's syntax only a page exception undoes
hiding.) This fails if any rule is out of that order.

```rust
#[test]
fn exceptions_come_after_the_rules_they_undo() {
    let rules = format!(
        r#"[{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example[^a-zA-Z0-9_.%-]"}}}},{{"action":{{"type":"block"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?b\\.example[^a-zA-Z0-9_.%-]","resource-type":["image"]}}}},{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":"^[^:]+:(//)?([^/]+\\.)?ads\\.example/ok([^a-zA-Z0-9_.%-].*)?$"}}}},{FP_DOCUMENTS},{{"action":{{"type":"css-display-none","selector":".ad"}},"trigger":{{"url-filter":".*","unless-top-url":TOP(news.example)}}}}]"#
    );
    assert_eq!(
        ours(&["@@||ads.example/ok^\n||ads.example^\nnews.example#@#.ad\n##.ad\n||b.example^$image"]),
        written(&rules),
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
    let exception = r#"{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^[^:]+:(//)?([^/]+\\.)?news\\.example[^a-zA-Z0-9_.%-]","resource-type":["document"]}}"#;
    let pages = format!(r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":".*","if-top-url":{}}}}}"#, top("news.example"));
    let late_pages = format!(r#"{{"action":{{"type":"ignore-previous-rules"}},"trigger":{{"url-filter":".*","if-top-url":{},"resource-type":["document","popup"]}}}}"#, top("news.example"));
    let rules = format!(
        r#"[{pages},{FP_DOCUMENTS},{exception},{late_pages},{{"action":{{"type":"css-display-none","selector":".ad"}},"trigger":{{"url-filter":".*"}}}},{exception},{pages}]"#
    );
    assert_eq!(ours(&["@@||news.example^$document\n##.ad"]), written(&rules));
}
```

The exceptions that spare the page and pop-ups are added only when a
network filter converts. A list of element hiding alone has none, so this fails if it is
added anyway.

```rust
#[test]
fn element_hiding_alone_has_no_document_exception() {
    converts_to(
        &["##.only-cosmetic\nnews.example##.x"],
        r#"[{"action":{"type":"css-display-none","selector":".only-cosmetic"},"trigger":{"url-filter":".*"}},{"action":{"type":"css-display-none","selector":".x"},"trigger":{"url-filter":".*","if-top-url":TOP(news.example)}}]"#,
    );
}
```

## The current lists

The whole of today's EasyList and EasyPrivacy must convert within WebKit's
cap of 150,000 rules for each list (`main.md`, D145), and every rule that
differs from what the converter before this one wrote (the one taken from
Brave's adblock-rust, at commit `1070c7a` of `m5/merge`, T24) must differ
for a named reason. `tests/blocklists.sh` builds that converter from the
repository's history, apart from the browser, and writes its rules beside
the lists in `tests/blocklists/` (git-ignored): for the two lists as one
(`old.combined.json`), and for each line alone (`old.each.jsonl`). The
lists and the rules are about 60 MB, too big to commit, so this test is
ignored by `cargo test` and run by that script.

The comparison is in two parts.

- **Each filter alone.** For every line of the two lists, the old rules for
  it alone are taken through the changes this converter makes on purpose
  (`explain`), and must then be our rules for it alone, exactly. Each change
  that changed something is the line's reason. A line whose rules differ in
  any other way fails the test, with its rules.
- **The two lists as one**, as the browser converts them. Each old rule is
  taken through the same changes, by the line that wrote it, found among
  the old rules of each line alone (and of each line beside one hiding
  filter, for the exceptions that are in the hiding list only when it has
  hiding); a rule several lines write is taken, each time it comes, as the
  next of those lines in list order changes it, which is the order a group
  of rules is in. Element hiding, whose sites a hiding exception of another
  line changes, is taken through by its selector. A rule no line writes
  fails the test. The rules that come out, in order, must be ours, but for the
  rules of the filters the old converter refused and ours converts, which
  are taken out of ours (each must be there), and the
  rules that spare the page and pop-ups, which are compared on their own,
  and the pop-up rules, which now come after them, with the page blocks:
  they are compared in order among themselves, each kind apart (blocks
  and exceptions, with the page or not), since a pop-up block and a page
  and pop-up block now come in list order where they came in two groups.
  So the comparison can't see where they are against the other rules;
  what their place must give, each page exception's rule for every load
  of its pages after the last pop-up block, is checked on its own.

Every differing filter is written to `differences.jsonl` beside the lists
(its reasons, its line, its old rules and ours) and counted by reason in
`differences.md`, which the script prints. The test also writes our rules
for the two lists as one (`combined.ours.json`), whose every expression
the script compiles with WebKit (`tests/blocklists_webkit.py`), and each
list's converted full regular expressions (`NAME.regexes.jsonl`), which it
checks against the originals on sampled addresses
(`tests/blocklists_regexes.py`).

### What changed on purpose

The changes, each a reason, as the converter's prose gives them
(`blocklist.md`):

- `separator`: a trailing `^` is a separator or the end
  (`([^a-zA-Z0-9_.%-].*)?$`), or after a host only a separator
  (`[^a-zA-Z0-9_.%-]`), where the old converter wrote nothing;
- `frames`: a filter for frames among other types is one rule, for
  `document` among them, where the old one wrote frames from third parties
  in a rule of their own;
- `every type but`: a filter for every type but some (`$~script`) is for
  `svg-document` and frames too;
- `pop-ups apart`: a block for pop-ups and other types is two rules;
- `$all`: a block with `$all` blocks the page and pop-ups too;
- `$method`: refused, where the old one wrote it for every method;
- `procedural`: hiding with a procedural selector is refused, where the
  old one gave it to WebKit, which left it out;
- `CSS escapes`: a selector that isn't ASCII is written with escapes, where
  the old one refused it;
- `$elemhide`: converted, where the old one refused it;
- `both kinds of sites`: converted, where the old one refused it;
- `page exception after pop-ups`: an exception naming documents has its
  rule for every load of its pages again after its own rules, after the
  pop-up blocks, which it undoes too, for the page and pop-ups only;
- `$important frames again`: a block marked `$important` that is for
  frames too is written again for frames alone after the page exceptions
  (`blocklist.md`, "Converting lists", group 7), so that none undoes its
  frames; in the two lists as one, each such rule must come after the
  last pop-up block;
- `any address for WebSockets`: a filter with no pattern for WebSockets is
  `^wss?://` for them, in a rule of its own beside the one for its other
  types, if any (no type: every type but WebSockets) with `^https?://`
  (D125, reopened 2026-11-22, option C), where the old one wrote
  `^https?://` for all, which never matches a WebSocket;
- `$rewrite`: `$rewrite=abp-resource:` is a plain block unless
  `$important`, as `$redirect=` is (D162), where the old one refused it;
- `spares`: the first-party document exception is replaced by the two
  rules that spare the page and pop-ups (checked once, not per filter).

`Change` is one of them; `CHANGES` names each.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
enum Change {
    Separator,
    Frames,
    EveryTypeBut,
    PopupsApart,
    All,
    Method,
    Procedural,
    CssEscapes,
    Elemhide,
    BothKinds,
    Rewrite,
    PagesAgain,
    ImportantFrames,
    AnyWebsocket,
}

const CHANGES: &[(Change, &str)] = &[
    (Change::Separator, "separator"),
    (Change::Frames, "frames"),
    (Change::EveryTypeBut, "every type but"),
    (Change::PopupsApart, "pop-ups apart"),
    (Change::All, "$all"),
    (Change::Method, "$method"),
    (Change::Procedural, "procedural"),
    (Change::CssEscapes, "CSS escapes"),
    (Change::Elemhide, "$elemhide"),
    (Change::BothKinds, "both kinds of sites"),
    (Change::Rewrite, "$rewrite"),
    (Change::PagesAgain, "page exception after pop-ups"),
    (Change::ImportantFrames, "$important frames again"),
    (Change::AnyWebsocket, "any address for WebSockets"),
];

fn change_name(c: Change) -> &'static str {
    CHANGES.iter().find(|(k, _)| *k == c).map_or("?", |(_, n)| *n)
}
```

The old converter's first-party document exception, and our two rules in
its place.

```rust
const OLD_FP: &str = r#"{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":".*","resource-type":["document"],"load-type":["first-party"]}}"#;

fn is_spare(rule: &Value) -> bool {
    let spares: Vec<Value> = serde_json::from_str(&format!("[{FP_DOCUMENTS}]")).expect("JSON");
    let old: Value = serde_json::from_str(OLD_FP).expect("JSON");
    spares.contains(rule) || *rule == old
}
```

`explain` takes one old rule of a line through the changes the line's
filter has, giving the rules it becomes (none to four) and the changes
that changed it: first every change but D125's schemes
(`explain_but_schemes`), then those, splitting each "any address" rule for
WebSockets into its WebSocket rule and the rest (`EVERY_BUT_WEBSOCKETS`,
for no type, is "Types WebKit names"'s list for `$~websocket`). It reads the line with our parser (`parse_filter`) for
what the filter says, and takes from the converter what decides a change:
`after_a_host` and `SEPARATOR` (how a trailing `^` is written),
`undoes_pages` and `is_page_block` (which filters are page exceptions and
page blocks), and `PROCEDURAL` (which selectors are skipped); the test
around it also takes `on_its_pages` and `pages_or_rest` for a page
exception's rule for every load of its pages. So a fault in those would
be in both sides of the comparison, and is for their own tests above to
find. A selector-only change of hiding is `explain_hiding`, by the rule's
selector.

```rust
fn explain(line: &str, rule: &Value) -> (Vec<Value>, BTreeSet<Change>) {
    let (rules, mut changes) = explain_but_schemes(line, rule);
    let mut out = vec![];
    for rule in rules {
        let types = rule["trigger"]["resource-type"].as_array().cloned();
        let sockets = types.as_ref().is_none_or(|t| t.iter().any(|t| t == "websocket"));
        if rule["trigger"]["url-filter"] != "^https?://" || !sockets {
            out.push(rule);
            continue;
        }
        changes.insert(Change::AnyWebsocket);
        let rest: Vec<Value> = match types {
            None => EVERY_BUT_WEBSOCKETS.iter().map(|t| Value::String(t.to_string())).collect(),
            Some(t) => t.into_iter().filter(|t| t != "websocket").collect(),
        };
        if !rest.is_empty() {
            let mut r = rule.clone();
            r["trigger"]["resource-type"] = Value::Array(rest);
            out.push(normalized(r));
        }
        let mut ws = rule;
        ws["trigger"]["url-filter"] = Value::String("^wss?://".into());
        ws["trigger"]["resource-type"] = serde_json::json!(["websocket"]);
        out.push(ws);
    }
    (out, changes)
}

const EVERY_BUT_WEBSOCKETS: &[&str] = &["document", "fetch", "font", "image", "media", "other", "script", "style-sheet", "svg-document"];

fn explain_but_schemes(line: &str, rule: &Value) -> (Vec<Value>, BTreeSet<Change>) {
    let mut changes = BTreeSet::new();
    if rule["action"]["type"] == "css-display-none" {
        return explain_hiding(rule, &mut changes);
    }
    let options = line.rfind('$').map_or("", |i| &line[i + 1..]);
    if options.split(',').any(|o| o.starts_with("method=")) {
        changes.insert(Change::Method);
        return (vec![], changes);
    }
    let Some(ParsedLine::Request(f)) = parse_filter(line) else { return (vec![rule.clone()], changes) };
    let mut rule = rule.clone();
    let trailing = matches!(&f.pattern, Pattern::Plain { body, .. } if body.len() > 1 && body.ends_with('^'));
    let url_filter = rule["trigger"]["url-filter"].as_str().unwrap_or_default().to_string();
    if trailing && f.to.is_none() && url_filter != ".*" {
        let end = matches!(&f.pattern, Pattern::Plain { end: true, .. });
        let base = url_filter.strip_suffix('$').filter(|_| end).unwrap_or(&url_filter).to_string();
        let host = matches!(&f.pattern, Pattern::Plain { anchor: Anchor::Host, body, .. } if after_a_host(body));
        let tail = match (host, end) {
            (true, false) => SEPARATOR.to_string(),
            (true, true) => format!("{SEPARATOR}$"),
            (false, true) => format!("({SEPARATOR})?$"),
            (false, false) => format!("({SEPARATOR}.*)?$"),
        };
        rule["trigger"]["url-filter"] = Value::String(format!("{base}{tail}"));
        changes.insert(Change::Separator);
    }
    let types = |r: &Value| -> Option<BTreeSet<String>> {
        r["trigger"]["resource-type"].as_array().map(|a| a.iter().filter_map(Value::as_str).map(String::from).collect())
    };
    let set_types = |r: &mut Value, t: &BTreeSet<String>| r["trigger"]["resource-type"] = serde_json::json!(t);
    let no_party = rule["trigger"].get("load-type").is_none();
    let every_but = f.named.is_empty() && !f.negated.is_empty() && !f.all;
    let frames = !undoes_pages(&f) && (f.named.has(Types::SUBDOCUMENT) || (every_but && !f.negated.has(Types::SUBDOCUMENT)));
    if let Some(mut t) = types(&rule) {
        let others = f.named.without(Types::SUBDOCUMENT).without(Types::DOCUMENT).without(Types::OBJECT);
        let split = frames && f.parties == 3 && (every_but || !others.without(f.negated).is_empty());
        if split && t.len() == 1 && t.contains("document") && rule["trigger"]["load-type"] == serde_json::json!(["third-party"]) {
            changes.insert(Change::Frames);
            return (vec![], changes);
        }
        if split && no_party {
            t.insert("document".into());
            changes.insert(Change::Frames);
        }
        if every_but {
            let before = t.len();
            t.insert("svg-document".into());
            if !f.negated.has(Types::SUBDOCUMENT) {
                t.insert("document".into());
            }
            if t.len() != before {
                changes.insert(Change::EveryTypeBut);
            }
        }
        set_types(&mut rule, &t);
        if t.contains("popup") && t.len() > 1 && !is_page_block(&f) && !undoes_pages(&f) {
            let mut rest = t.clone();
            rest.remove("popup");
            let mut popup = rule.clone();
            set_types(&mut rule, &rest);
            set_types(&mut popup, &BTreeSet::from(["popup".to_string()]));
            changes.insert(Change::PopupsApart);
            return (vec![rule, popup], changes);
        }
    }
    if f.all && !f.exception && types(&rule).is_none() {
        let mut page = rule.clone();
        set_types(&mut page, &BTreeSet::from(["document".to_string(), "popup".to_string()]));
        changes.insert(Change::All);
        return (vec![rule, page], changes);
    }
    (vec![rule], changes)
}

fn explain_hiding(rule: &Value, changes: &mut BTreeSet<Change>) -> (Vec<Value>, BTreeSet<Change>) {
    let selector = rule["action"]["selector"].as_str().unwrap_or_default();
    if PROCEDURAL.iter().any(|p| selector.contains(p)) {
        changes.insert(Change::Procedural);
        return (vec![], changes.clone());
    }
    (vec![rule.clone()], changes.clone())
}
```

An `$important` block's rule again for frames alone: for a rule with no
type or with `document` (but a page block's, which is for the page), the
same rule with `document` its only type and `child-frame` its context.

```rust
fn frames_again(f: &RequestFilter, rule: &Value) -> Option<Value> {
    let types = rule["trigger"]["resource-type"].as_array();
    let documents = types.is_none_or(|t| t.iter().any(|t| t == "document"));
    let page = f.named.has(Types::DOCUMENT) && types.is_some();
    if rule["action"]["type"] != "block" || !documents || page || rule["trigger"].get("load-context").is_some() {
        return None;
    }
    let mut frames = rule.clone();
    frames["trigger"]["resource-type"] = serde_json::json!(["document"]);
    frames["trigger"]["load-context"] = serde_json::json!(["child-frame"]);
    Some(normalized(frames))
}
```

What the old converter refused that ours converts, by the line alone: a
line whose old rules are none and ours some, for one of these reasons, is
explained by it. For `$rewrite=` the test checks what the rules are, too:
the line's plain block, the line converted without the option (D162,
`without_option`). For the other reasons it checks only that the line has
rules; what they are is judged by those kinds' own tests above
("`$generichide` and `$elemhide`", "A filter's sites are the top page's
host", the hiding tests).

```rust
fn without_option(line: &str, option: &str) -> String {
    let Some(at) = line.rfind('$') else { return line.to_string() };
    let kept: Vec<&str> = line[at + 1..].split(',').filter(|o| !o.starts_with(option)).collect();
    match kept.is_empty() {
        true => line[..at].to_string(),
        false => format!("{}${}", &line[..at], kept.join(",")),
    }
}
```

```rust
fn newly_converted(line: &str) -> Option<Change> {
    match parse_filter(line)? {
        ParsedLine::Hiding(f) if !f.selector.is_ascii() => Some(Change::CssEscapes),
        ParsedLine::Request(f) if f.elemhide => Some(Change::Elemhide),
        ParsedLine::Request(f) if f.redirect.as_deref().is_some_and(|r| r.starts_with("abp-resource:")) => Some(Change::Rewrite),
        ParsedLine::Request(f) => {
            let both = f.domains.as_deref().is_some_and(|d| d.split('|').any(|n| n.starts_with('~')) && d.split('|').any(|n| !n.starts_with('~')));
            both.then_some(Change::BothKinds)
        }
        ParsedLine::Hiding(f) => {
            let both = f.sites.iter().any(|(n, _)| *n) && f.sites.iter().any(|(n, s)| !*n && !s.is_empty());
            both.then_some(Change::BothKinds)
        }
    }
}
```

The old rules of one line: its blocking list, its hiding list, and its
hiding list beside one hiding filter.

```rust
type OldRules = (Vec<Value>, Vec<Value>, Vec<Value>);
```

A rule list as JSON, with each `resource-type` sorted, less the spares.

```rust
fn json_rules(rules: Vec<Rule>) -> Vec<Value> {
    rules.into_iter().map(|r| normalized(serde_json::to_value(r).expect("a rule serializes"))).filter(|r| !is_spare(r)).collect()
}

fn json_list(v: &Value) -> Vec<Value> {
    v.as_array().into_iter().flatten().map(|r| normalized(r.clone())).filter(|r| !is_spare(r)).collect()
}
```

```rust
#[test]
#[ignore = "needs the lists and the old converter's rules in tests/blocklists/: run tests/blocklists.sh"]
fn the_current_lists_against_the_old_converter() {
    let dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/blocklists");
    let read = |file: &str| {
        std::fs::read_to_string(dir.join(file)).unwrap_or_else(|e| panic!("{file} in {}: {e}; run tests/blocklists.sh", dir.display()))
    };
    let lists = [read("easylist.txt"), read("easyprivacy.txt")];
    let both: Vec<&str> = lists.iter().map(String::as_str).collect();

    let converted = convert(&both);
    let (in_blocking, in_hiding) = (converted.blocking.len(), converted.hiding.len());
    for (kind, rules) in [("blocking", &converted.blocking), ("hiding", &converted.hiding)] {
        assert!(rules.len() > 10_000, "the {kind} list has only {} rules", rules.len());
        assert!(rules.len() <= 150_000, "the {kind} list has {} rules, over WebKit's cap", rules.len());
    }
    let json = serde_json::to_string(&joined(converted.clone())).expect("our rules serialize");
    std::fs::write(dir.join("combined.ours.json"), json).expect("our rules are written");
    for (name, list) in [("easylist", &lists[0]), ("easyprivacy", &lists[1])] {
        let jsonl: String = regexes_written(list).iter().map(|w| format!("{w}\n")).collect();
        std::fs::write(dir.join(format!("{name}.regexes.jsonl")), jsonl).expect("the converted regular expressions are written");
    }

    // Each filter alone.
    let mut old_each: HashMap<String, OldRules> = HashMap::new();
    for record in read("old.each.jsonl").lines() {
        let v: Value = serde_json::from_str(record).expect("a record of the old rules is JSON");
        let line = v["line"].as_str().unwrap_or_default().to_string();
        old_each.insert(line, (json_list(&v["blocking"]), json_list(&v["hiding"]), json_list(&v["hiding_beside"])));
    }
    let mut by_rule: HashMap<(&str, String), std::collections::VecDeque<Vec<Value>>> = HashMap::new();
    let mut counts: std::collections::BTreeMap<String, (usize, usize, usize)> = std::collections::BTreeMap::new();
    let (mut written, mut unexplained, mut seen) = (String::new(), vec![], HashSet::new());
    let mut newly: Vec<String> = vec![];
    let mut important_frames: Vec<String> = vec![];
    for line in both.iter().flat_map(|l| l.lines()) {
        let first = seen.insert(line);
        let Some((old_blocking, old_hiding, old_beside)) = old_each.get(line) else { panic!("no old rules for the line {line:?}") };
        for rule in old_beside.iter().filter(|r| r["action"]["type"] != "css-display-none") {
            by_rule.entry(("hiding", rule.to_string())).or_default().push_back(explain(line, rule).0);
        }
        let ours_alone = convert(&[line]);
        let (ours_blocking, ours_hiding) = (json_rules(ours_alone.blocking), json_rules(ours_alone.hiding));
        let mut changes = BTreeSet::new();
        let pages_rule = match parse_filter(line) {
            Some(ParsedLine::Request(f)) if undoes_pages(&f) => old_blocking
                .iter()
                .find(|r| r["trigger"]["url-filter"] == ".*" && (r["trigger"].get("if-top-url").is_some() || r["trigger"].get("unless-top-url").is_some()))
                .cloned(),
            _ => None,
        };
        let mut expect = |old: &[Value], kind: &'static str, pages_again: Option<&Value>| -> Vec<Value> {
            let mut out = vec![];
            for rule in old {
                let (mut rules, mut c) = explain(line, rule);
                if let Some(pages) = pages_again.filter(|_| old.last() == Some(rule)) {
                    let mut pages = pages.clone();
                    pages["trigger"]["resource-type"] = serde_json::json!(["document", "popup"]);
                    rules.push(pages);
                    c.insert(Change::PagesAgain);
                }
                if kind == "blocking" || old_beside.is_empty() || rule["action"]["type"] == "css-display-none" {
                    by_rule.entry((kind, rule.to_string())).or_default().push_back(rules.clone());
                }
                changes.extend(c);
                out.extend(rules);
            }
            out
        };
        let (mut expect_blocking, expect_hiding) = (expect(old_blocking, "blocking", pages_rule.as_ref()), expect(old_hiding, "hiding", None));
        if let Some(ParsedLine::Request(f)) = parse_filter(line).filter(|_| first) {
            if f.important && !f.exception {
                let frames: Vec<Value> = expect_blocking.iter().filter_map(|r| frames_again(&f, r)).collect();
                if !frames.is_empty() {
                    changes.insert(Change::ImportantFrames);
                    important_frames.extend(frames.iter().map(Value::to_string));
                    expect_blocking.extend(frames);
                }
            }
        }
        let mut explained = expect_blocking == ours_blocking && expect_hiding == ours_hiding;
        if !explained && old_blocking.is_empty() && old_hiding.is_empty() {
            if let Some(c) = newly_converted(line) {
                if c == Change::Rewrite {
                    let plain = convert(&[&without_option(line, "rewrite=")]);
                    assert_eq!((json_rules(plain.blocking), json_rules(plain.hiding)), (ours_blocking.clone(), ours_hiding.clone()), "{line}: not its plain block (D162)");
                }
                changes.insert(c);
                explained = true;
                newly.extend(ours_blocking.iter().chain(&ours_hiding).map(Value::to_string));
            }
        }
        if !first {
            continue;
        }
        if !explained {
            unexplained.push(format!("{line}\n    old {old_blocking:?} {old_hiding:?}\n    ours {ours_blocking:?} {ours_hiding:?}"));
            continue;
        }
        if changes.is_empty() {
            continue;
        }
        let reason: Vec<&str> = changes.iter().map(|c| change_name(*c)).collect();
        let reason = reason.join(" + ");
        let entry = counts.entry(reason.clone()).or_default();
        entry.0 += 1;
        entry.1 += old_blocking.len() + old_hiding.len();
        entry.2 += ours_blocking.len() + ours_hiding.len();
        let record = serde_json::json!({"reason": reason, "line": line, "old": [old_blocking, old_hiding], "ours": [ours_blocking, ours_hiding]});
        written.push_str(&format!("{record}\n"));
    }
    assert!(unexplained.is_empty(), "{} filters whose rules differ from the old ones for no named reason:\n{}", unexplained.len(), unexplained.iter().take(30).cloned().collect::<Vec<_>>().join("\n"));
    std::fs::write(dir.join("differences.jsonl"), written).expect("the differences are written");

    // The two lists as one.
    let old: Value = serde_json::from_str(&read("old.combined.json")).expect("the old rules are JSON");
    let mut ambiguous = vec![];
    let mut expect_combined = |old: &[Value], kind: &'static str| -> Vec<Value> {
        let mut out = vec![];
        for rule in old {
            if rule["action"]["type"] == "css-display-none" {
                out.extend(explain_hiding(rule, &mut BTreeSet::new()).0);
                continue;
            }
            match by_rule.get_mut(&(kind, rule.to_string())).and_then(|ways| ways.pop_front()) {
                Some(rules) => out.extend(rules),
                None => ambiguous.push(rule.to_string()),
            }
        }
        out
    };
    let expect_blocking = expect_combined(&json_list(&old["blocking"]), "blocking");
    let expect_hiding = expect_combined(&json_list(&old["hiding"]), "hiding");
    assert!(ambiguous.is_empty(), "old rules no line writes: {:?}", &ambiguous[..ambiguous.len().min(20)]);
    let popups = |rules: &[Value]| -> (Vec<Value>, Vec<Value>) {
        rules.iter().cloned().partition(|r| r["trigger"]["resource-type"].as_array().is_some_and(|t| t.iter().any(|t| t == "popup")))
    };
    let take_newly = |rules: Vec<Value>, newly: &mut Vec<String>| -> Vec<Value> {
        rules
            .into_iter()
            .filter(|r| {
                let text = r.to_string();
                match newly.iter().position(|n| *n == text) {
                    Some(at) => {
                        newly.remove(at);
                        false
                    }
                    None => true,
                }
            })
            .collect()
    };
    let all_blocking = json_rules(converted.blocking);
    let last_popup = all_blocking.iter().rposition(|r| r["action"]["type"] == "block" && r["trigger"]["resource-type"].as_array().is_some_and(|t| t.iter().any(|t| t == "popup")));
    for frames in &important_frames {
        let frames: Value = serde_json::from_str(frames).expect("a rule is JSON");
        let at = all_blocking.iter().rposition(|r| *r == frames);
        assert!(at.is_some() && at > last_popup, "an $important block's frames aren't after the last pop-up block: {frames}");
    }
    let ours_blocking = take_newly(all_blocking, &mut newly);
    let ours_blocking = take_newly(ours_blocking, &mut important_frames);
    assert!(important_frames.is_empty(), "an $important block's frames rules missing: {important_frames:?}");
    let ours_hiding = take_newly(json_rules(converted.hiding), &mut newly);
    assert!(newly.is_empty(), "rules of filters the old converter refused that aren't in ours: {newly:?}");
    let (expect_popups, expect_rest) = popups(&expect_blocking);
    let (ours_popups, ours_rest) = popups(&ours_blocking);
    let kind = |rules: &[Value], action: &str, page: bool| -> Vec<Value> {
        rules
            .iter()
            .filter(|r| r["action"]["type"] == action && r["trigger"]["resource-type"].as_array().is_some_and(|t| t.iter().any(|t| t == "document")) == page)
            .cloned()
            .collect()
    };
    let popup_kinds: Vec<(&str, Vec<Value>, Vec<Value>)> = [("block", false), ("block", true), ("ignore-previous-rules", false), ("ignore-previous-rules", true)]
        .into_iter()
        .map(|(a, page)| ("pop-up", kind(&expect_popups, a, page), kind(&ours_popups, a, page)))
        .collect();
    assert_eq!(expect_popups.len(), ours_popups.len(), "pop-up rules");
    let mut compared = vec![("blocking", expect_rest.clone(), ours_rest.clone()), ("hiding", expect_hiding.clone(), ours_hiding.clone())];
    compared.extend(popup_kinds);
    for (what, expected, ours) in &compared {
        if let Some(i) = (0..ours.len().max(expected.len())).find(|&i| ours.get(i) != expected.get(i)) {
            panic!("{what} rule {i} differs: ours {:?}, the old one changed {:?} ({} ours, {} expected)", ours.get(i), expected.get(i), ours.len(), expected.len());
        }
    }

    // The pop-up rules are compared among themselves, so their place
    // against the other rules isn't seen above; what that place must give,
    // a page exception's rule for every load of its pages after every
    // pop-up block, is checked here.
    let last_popup_block = ours_blocking.iter().rposition(|r| r["action"]["type"] == "block" && r["trigger"]["resource-type"].as_array().is_some_and(|t| t.iter().any(|t| t == "popup")));
    for line in both.iter().flat_map(|l| l.lines()) {
        let Some(ParsedLine::Request(f)) = parse_filter(line) else { continue };
        let Some(pages) = undoes_pages(&f).then(|| on_its_pages(&f).ok().and_then(|r| pages_or_rest(&r, true))).flatten() else { continue };
        let pages = normalized(serde_json::to_value(pages).expect("a rule serializes"));
        let at = ours_blocking.iter().rposition(|r| *r == pages);
        assert!(at > last_popup_block, "{line}: its rule for every load of its pages isn't after the last pop-up block");
    }

    let mut summary = String::from("| Reasons | Filters | Old rules | Our rules |\n|---|---:|---:|---:|\n");
    for (reason, (filters, old_rules, our_rules)) in &counts {
        summary.push_str(&format!("| {reason} | {filters} | {old_rules} | {our_rules} |\n"));
    }
    summary.push_str("| spares (the two lists as one) | | 1 | 2 |\n");
    std::fs::write(dir.join("differences.md"), &summary).expect("the summary is written");
    println!(
        "{} blocking rules ({} under WebKit's 150,000), {} hiding rules ({} under it)\n{summary}",
        in_blocking,
        150_000 - in_blocking as i64,
        in_hiding,
        150_000 - in_hiding as i64
    );
}
```

`regexes_written` gives each of a list's full regular expressions that
converts, with its expressions, as `tests/blocklists_regexes.py` reads
them (`{"line", "exprs", "match_case"}`).

```rust
fn regexes_written(list: &str) -> Vec<Value> {
    let mut out = vec![];
    for line in list.lines().map(str::trim) {
        let Some(ParsedLine::Request(f)) = parse_filter(line) else { continue };
        if !matches!(f.pattern, Pattern::Regex(_)) || f.badfilter {
            continue;
        }
        let Ok(rules) = request_rules(&f) else { continue };
        let mut exprs: Vec<String> = vec![];
        for rule in rules {
            if !exprs.contains(&rule.trigger.url_filter) {
                exprs.push(rule.trigger.url_filter);
            }
        }
        out.push(serde_json::json!({"line": line, "exprs": exprs, "match_case": f.match_case}));
    }
    out
}
```

## What the lists lose (a measurement)

D102 asks what WebKit's rules can't do with EasyList and EasyPrivacy. This
is the converter's half of the answer: every line of a list, counted by
what became of it, and every filter that isn't converted counted by its
reason (the error the parser or the conversion gives, by its name in the
code). It measures and checks nothing: it is ignored by `cargo test` and
run by `tests/measure/blocklist-losses.sh`, which reads its output. WebKit's
half, the rules it skips while compiling, is measured by that script from
the rules written here.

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
        match line_kind(filter) {
            LineKind::NotAFilter => add("not a filter: comment, header or $$".into()),
            LineKind::Request => match RequestFilter::parse(filter) {
                Ok(f) => network.push(f),
                Err(e) => add(format!("network: parse: {e:?}")),
            },
            LineKind::Hiding => match HidingFilter::parse(filter) {
                Ok(f) => cosmetic.push(f),
                Err(e) => add(format!("cosmetic: parse: {e:?}")),
            },
        }
    }
    let excepted = hiding_exceptions(&cosmetic);
    let hidden: HashSet<&str> = cosmetic.iter().filter(|f| !f.unhide).map(|f| f.selector.as_str()).collect();
    for f in &cosmetic {
        if f.unhide {
            add(if hidden.contains(f.selector.as_str()) {
                "cosmetic: exception (#@#), taken out of its selector's hiding".into()
            } else {
                "cosmetic: exception (#@#), no hiding of its selector".into()
            });
            continue;
        }
        match hiding_rule(f, excepted.get(f.selector.as_str()).map_or(&[][..], Vec::as_slice)) {
            Ok(Some(_)) => add("cosmetic: converted".into()),
            Ok(None) => add("cosmetic: excepted everywhere it is".into()),
            Err(e) => add(format!("cosmetic: unconvertible: {e:?}")),
        }
    }
    let bad: HashSet<Identity> = network.iter().filter(|f| f.badfilter).map(RequestFilter::identity).collect();
    for f in &network {
        if f.badfilter {
            add("network: badfilter: the $badfilter itself".into());
        } else if bad.contains(&f.identity()) {
            add("network: badfilter: cancelled".into());
        } else {
            match request_rules(f) {
                Ok(_) => add("network: converted".into()),
                Err(e) => add(format!("network: unconvertible: {e:?}")),
            }
        }
    }
    counts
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

The tests above compare the rules ours writes with the rules each filter
means, as written. The tests in this part judge them instead: they come
from the lists' documented syntax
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
`readResourceType`, as M5's audit of the converter's skips read and
probed them: `raw` is fetches, WebSockets, beacons and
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
    let json = |rules: &[Rule]| -> Vec<Value> {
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
undoes anything: the filters in it are all refused. (The rules allowed are
those that spare the page the user goes to and pop-ups, which a converter
may write for any list: a first-party or top-frame document exception, and
a pop-up exception; T24 changed the first to the second and added the
third.)

```rust
fn has_no_rules(list: &str) -> bool {
    let lists = converted(&[list]);
    let spares_the_page = |r: &Value| {
        r["action"]["type"] == "ignore-previous-rules"
            && [
                serde_json::json!({"url-filter": ".*", "resource-type": ["document"], "load-type": ["first-party"]}),
                serde_json::json!({"url-filter": ".*", "resource-type": ["document"], "load-context": ["top-frame"]}),
                serde_json::json!({"url-filter": ".*", "resource-type": ["popup"]}),
            ]
            .contains(&r["trigger"])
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
order, the exception that spares the page included. This fails if the page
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

Each kind of filter that used to be skipped only because Brave's converter skipped it
is converted where WebKit can run it (T21 part B, the audit's table; part
C for `$redirect`): `$generichide`, `#@#`, entities, `$ping`,
`$websocket`, `$other`, full regular expressions, `$important`,
`$~document`, `$xmlhttprequest` as fetches only, `$match-case`, `$to=` and
`$popup`. Each has a test of its own under "The kinds of filter", below;
this one checks that none of them converts to nothing.

```rust
#[test]
fn t21b_the_kinds_once_skipped_convert() {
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

## T24's follow-ups

### A separator after a host

A trailing `^` after a pattern that is only a host is written as the
separator class alone: WebKit's address for a host always goes on with a
`/` or a `:` (probed, `blocklist.md`, `after_a_host`), so "or the end"
adds nothing there, and leaving it out keeps WebKit's compile fast. The
meaning stays: this fails if `||ads.example^` matches `ads.example.com` or
`ads.examples`, or misses `ads.example/x` or `ads.example:8080/`, as WebKit
sees them.

```rust
#[test]
fn a_separator_after_a_host_is_the_separator_class() {
    let rules = ours(&["||ads.example^"]);
    assert_eq!(rules[0]["trigger"]["url-filter"], r"^[^:]+:(//)?([^/]+\.)?ads\.example[^a-zA-Z0-9_.%-]");
    judge(
        "||ads.example^",
        &[
            (from(NEWS, WkType::Image, "https://ads.example/x"), true),
            (from(NEWS, WkType::Image, "https://ads.example:8080/"), true),
            (from(NEWS, WkType::Image, "https://cdn.ads.example/x"), true),
            (from(NEWS, WkType::Image, "https://ads.example.com/x"), false),
            (from(NEWS, WkType::Image, "https://ads.examples/x"), false),
        ],
    );
}
```

Where the end can follow, the end is still kept: `/ads^` matches an address
ending in `/ads`. This fails if it doesn't, or matches `/adsx` there.

```rust
#[test]
fn a_separator_where_the_end_can_follow_keeps_the_end() {
    judge(
        "/ads^",
        &[(from(NEWS, WkType::Image, "https://c.test/x/ads"), true), (from(NEWS, WkType::Image, "https://c.test/x/adsx"), false)],
    );
    judge("||ads.example/path^", &[(from(NEWS, WkType::Image, "https://ads.example/path"), true)]);
}
```

### `$rewrite=abp-resource:`

Adblock Plus's `$rewrite=abp-resource:...` serves a stand-in, as
`$redirect=` does, and is converted as D162 decides for it: a plain block,
and skipped when `$important`. A `$rewrite=` to anything else isn't Adblock
Plus's syntax any more, and is refused. This fails if any of these gives
other rules than shown.

```rust
#[test]
fn a_rewrite_filter_is_its_plain_block() {
    assert_eq!(ours(&["||x.example^$media,rewrite=abp-resource:blank-mp4"]), ours(&["||x.example^$media"]));
    assert_eq!(ours(&["||x.example^$media,rewrite=abp-resource:blank-mp4,important"]), serde_json::json!([]));
    assert_eq!(ours(&["@@||x.example^$media,rewrite=abp-resource:blank-mp4"]), serde_json::json!([]));
    assert_eq!(ours(&["||x.example^$rewrite=https://x.test/"]), serde_json::json!([]));
}
```

### `$document` with another type

`||x.example^$document,script` is both a page block and a block of
scripts: the page is blocked, and so are its scripts on other pages. This
fails if either is lost, or if it blocks the site's images.

```rust
#[test]
fn a_document_filter_with_another_type_is_both() {
    judge(
        "||x.example^$document,script\n||ads.example^",
        &[
            (visit("https://x.example/"), true),
            (from(NEWS, WkType::Script, "https://x.example/a.js"), true),
            (from(NEWS, WkType::Image, "https://x.example/a.png"), false),
        ],
    );
    judge("||x.example^$document,subdocument", &[(visit("https://x.example/"), true), (from(NEWS, WkType::Frame, "https://x.example/f"), true)]);
}
```

### A page exception undoes the pop-up blocks of its pages

`@@||optout.example^$document` turns off every filter on that site's
pages, pop-up blocks among them (Adblock Plus: the exception "applies to
the whole page"). Pop-up blocks come after the exceptions that spare
pop-ups from plain filters, so the page exception's rule for every load of
its pages is written after them too, after its own (T24's review found it
only before them: a pop-up from an excepted page was blocked). Probed with
WebKitGTK 2.52.6 in T24's review round 1 (`…/scratchpad/t24/probe/`,
`popup2.html`): with these rules, a pop-up opened from the excepted page
to the blocked host opened, and one opened from another page was blocked.
This fails if the order puts the rule for every load of the excepted
pages anywhere but after the pop-up block, or if a pop-up from another
page isn't blocked.

```rust
#[test]
fn a_page_exception_undoes_the_popup_blocks_of_its_pages() {
    let list = "@@||optout.example^$document\n||ads.example^$popup";
    let lists = convert(&[list]);
    let popup_block = lists.blocking.iter().position(|r| r.action.kind == ActionKind::Block && r.trigger.resource_type == Some(BTreeSet::from([ResourceType::Popup])));
    let every_load = lists.blocking.iter().rposition(|r| r.trigger.url_filter == ".*" && r.trigger.if_top_url.is_some());
    assert!(popup_block.is_some() && every_load > popup_block, "the exception's rule for its pages' loads must follow the pop-up block: {:?}", lists.blocking);
    judge(
        list,
        &[
            (popup("https://optout.example/", "https://ads.example/win"), false),
            (popup("https://www.optout.example/x", "https://ads.example/win"), false),
            (popup(NEWS, "https://ads.example/win"), true),
        ],
    );
}
```

### `$empty` and `$mp4`

uBlock Origin's `$empty` is `$redirect=empty`, and `$mp4` is
`$media,redirect=noopmp4-1s` (its wiki, "Static filter syntax"): each
blocks, and serves a stand-in, so each is its plain block as D162 decides
for `$redirect=`, and refused when `$important`. This fails if either
gives other rules than its plain block, or converts when `$important`.

```rust
#[test]
fn empty_and_mp4_are_their_plain_blocks() {
    assert_eq!(ours(&["||x.example^$script,empty"]), ours(&["||x.example^$script"]));
    assert_eq!(ours(&["||x.example^$mp4"]), ours(&["||x.example^$media"]));
    assert_eq!(ours(&["||x.example^$empty,important"]), serde_json::json!([]));
    assert_eq!(ours(&["||x.example^$mp4,important"]), serde_json::json!([]));
}
```

### What mutation testing found the tests miss (T24's review)

`$badfilter` names its filter whatever the order of its sites (D117's
"exact identity", which reads a filter's parts, not its text): a filter for
`a.example|b.example` is cancelled by a `$badfilter` for
`b.example|a.example`. This fails if the identity reads the sites in their
order.

```rust
#[test]
fn a_badfilter_names_its_filter_in_any_order_of_sites() {
    assert!(has_no_rules("||x.example^$domain=a.example|b.example\n||x.example^$domain=b.example|a.example,badfilter"));
    assert!(has_no_rules("||x.example^$script,third-party\n||x.example^$3p,script,badfilter"));
}
```

A site covers its subdomains, not every name that ends like it: an
exception for `a.example` doesn't take `nota.example` out of a hiding
filter. This fails if `covers` drops the dot.

```rust
#[test]
fn a_site_covers_its_subdomains_and_not_names_ending_like_it() {
    judge_hiding(
        "nota.example,a.example##.ad\na.example#@#.ad",
        &[("https://nota.example/", ".ad", true), ("https://a.example/", ".ad", false), ("https://www.a.example/", ".ad", false)],
    );
    judge("||x.example^$domain=nota.example|~a.example", &[(from("https://nota.example/", WkType::Script, "https://x.example/a.js"), true)]);
}
```

An exception under an entity (`google.*` with `~mail.google.com`) can't be
written: the entity's expressions can't take a host out of the names they
match. Dropping the exception would block on the page it excepts, so the
filter is refused. This fails if it converts.

```rust
#[test]
fn an_exception_under_an_entity_refuses_the_filter() {
    assert!(has_no_rules("||x.example^$domain=google.*|~mail.google.com"));
    assert!(has_no_rules("google.*,~mail.google.com##.ad"));
}
```

A `$generichide` exception with a pattern and sites falls back to its
pages' own load, with its sites kept: `@@/ads/*$generichide,domain=~a.example`
keeps the generic hiding on a.example's `/ads/` pages, judged on the
page's own load, which is all the fallback holds for. This fails if the
fallback loses its `~` sites.

```rust
#[test]
fn a_generichide_fallback_keeps_its_exceptions() {
    let lists = converted(&["##.g\n@@/ads/*$generichide,domain=~a.example"]);
    for (page, hidden_on_its_own_load) in [("https://b.example/ads/x", false), ("https://a.example/ads/x", true), ("https://b.example/other", true)] {
        assert_eq!(hidden(&lists, page, ".g").0, hidden_on_its_own_load, "{page}: {:?}", lists.hiding);
    }
}
```

### What round 2 of T24's review found

`$important` "means to ignore all exception filters" (uBlock Origin's
wiki, "Static filter syntax"), a page exception's among them: on a page
an exception names (`@@||news.example^$document`, or `$all`), a block
marked `$important` still blocks what the page loads, its scripts, its
frames and its pop-ups, in either order of the two filters, while a plain
block there is undone. The page exception's rule for every load of its
pages after the page and pop-up blocks is for the page and pop-ups only,
so it undoes no `$important` block, and a pop-up its page opens to a
plainly blocked host still opens (round 1's case). Round 2 found the
script loading. This fails if any of these loads is judged otherwise.

```rust
#[test]
fn an_important_block_holds_on_an_excepted_page() {
    let ads = |kind: WkType, path: &str| from("https://news.example/a", kind, &format!("https://ads.example/{path}"));
    for list in [
        "||ads.example^$important\n@@||news.example^$document",
        "@@||news.example^$document\n||ads.example^$important",
        "||ads.example^$important\n@@||news.example^$all",
    ] {
        judge(list, &[(ads(WkType::Script, "a.js"), true), (ads(WkType::Frame, "f.html"), true), (ads(WkType::Image, "i.png"), true)]);
    }
    judge(
        "@@||news.example^$document\n||ads.example^$popup,important\n||plain.example^$popup\n||plain.example^",
        &[
            (popup("https://news.example/a", "https://ads.example/win"), true),
            (popup("https://news.example/a", "https://plain.example/win"), false),
            (from("https://news.example/a", WkType::Script, "https://plain.example/a.js"), false),
        ],
    );
}
```

An exception naming documents and another type undoes that type's blocks
as any exception of that type does, and so not an `$important` block of
it: `@@||ads.example^$document,script` doesn't undo
`||ads.example^$important,script`, but does undo `||ads.example^$script`.
Its script rule is with the other exceptions, before the `$important`
blocks, and only its document rule after the page blocks. This fails if
the script loads beside the `$important` block, or is blocked beside the
plain one.

```rust
#[test]
fn an_exception_naming_documents_undoes_its_other_types_where_their_exceptions_go() {
    let script = from(NEWS, WkType::Script, "https://ads.example/a.js");
    judge("||ads.example^$important,script\n@@||ads.example^$document,script", &[(script.clone(), true)]);
    judge("@@||ads.example^$document,script\n||ads.example^$important,script", &[(script.clone(), true)]);
    judge("||ads.example^$script\n@@||ads.example^$document,script", &[(script, false)]);
}
```

A page exception's party is its pages' party: `$third-party` means its
pages when another site frames them, and on a visit to the site itself
(a page is never a third party to itself, WebKit's `load-type`) it
undoes nothing. Its rule for every load of its pages can't say that, so it
has none (`OwnLoad::ThirdParty`): written without the party, it would undo
every block on a direct visit. `$~third-party` is every visit to the
site's own pages, so its rule is the one with no party. This fails if a
script from a blocked host loads on a direct visit beside the
`$third-party` exception, or is blocked beside the `$~third-party` one.

```rust
#[test]
fn a_page_exceptions_party_is_kept() {
    let script = from("https://news.example/a", WkType::Script, "https://ads.example/a.js");
    judge("||ads.example^\n@@||news.example^$document,third-party", &[(script.clone(), true)]);
    judge("||ads.example^\n@@||news.example^$document,~third-party", &[(script, false)]);
    let Some(ParsedLine::Request(f)) = parse_filter("@@||news.example^$document,third-party") else { panic!("a network filter") };
    assert_eq!(on_its_pages(&f), Err(OwnLoad::ThirdParty));
    let Some(ParsedLine::Request(f)) = parse_filter("@@||news.example^$generichide,third-party") else { panic!("a network filter") };
    assert_eq!(request_rules(&f), Err(Unconvertible::ThirdPartyPages));
}
```

An exception for both the page and pop-ups (`@@||news.example^$document,popup`)
undoes a pop-up block for the same site: its pop-up part goes with its page
part, after the page and pop-up blocks (group 6, `pages_or_rest`). A pop-up
to news.example, opened from another site, opens. This fails if the pop-up
part is left behind with the ordinary exceptions (review round 3).

```rust
#[test]
fn a_page_and_popup_exception_undoes_a_popup_block() {
    judge(
        "||news.example^$popup\n@@||news.example^$document,popup",
        &[(popup("https://blog.test/post", "https://news.example/f"), false)],
    );
}
```

Three edges the tests above didn't reach (mutation testing of round 2):

- A separator at the end, before an end anchor (`/ad^|`), is a separator
  or nothing, then the end: `/ad^|` matches an address ending in `/ad`
  or in `/ad/`, and not one ending in `/adx` (Adblock Plus's guide: `^`
  matches the end of the address too).
- A trailing `*` before an end anchor (`/ad*|`) leaves nothing to anchor:
  anything may follow, so `/ad*|` matches `/ad/more`.
- A pop-up block marked `$important` holds against a pop-up exception
  (`@@||ads.example^$popup`): it goes after the pop-up exceptions (group
  7), as any `$important` block goes after the exceptions of its kind.

This fails if any of these is judged otherwise.

```rust
#[test]
fn an_end_anchor_after_a_separator_or_a_star() {
    assert!(matches("/ad^|", "https://x.example/ad"));
    assert!(matches("/ad^|", "https://x.example/ad/"));
    assert!(!matches("/ad^|", "https://x.example/adx"));
    assert!(matches("/ad*|", "https://x.example/ad/more"));
    judge("@@||ads.example^$popup\n||ads.example^$popup,important", &[(popup(NEWS, "https://ads.example/win"), true)]);
    judge("||ads.example^$document,important\n@@||ads.example^$document", &[(visit("https://ads.example/"), true)]);
}
```

### Any address for WebSockets (D125, option C)

A filter with no pattern is any address, written in the schemes its
types' requests use (D125, reopened 2026-11-22, option C): WebKit matches
a WebSocket by its `ws://` or `wss://` address, so `^https?://` alone
never blocks one (probed with WebKitGTK 2.52.6, review round 3: from a page
on 127.0.0.1 opening `ws://127.0.0.1:PORT/sock` and loading an image there,
the rules ours writes for `*$domain=127.0.0.1` blocked both, those for
`$websocket,domain=127.0.0.1` only the WebSocket, those for another site
neither, and a `websocket` rule with `^https?://` didn't block the
WebSocket). A `$websocket` filter with no pattern and sites (as
EasyList's `$websocket,domain=…` are) blocks a `wss://` connection on its
sites and nothing elsewhere; one with no type and sites is two rules, one
for WebSockets and one for every other type, the same in all else, and
blocks both kinds there; and a `$script` one is `^https?://` as before.
This fails if any of these is judged otherwise, or the rules differ.

```rust
#[test]
fn any_address_is_written_in_each_types_schemes() {
    let socket = |page: &str| from(page, WkType::Socket, "wss://live.cdn.test/feed");
    let script = |page: &str| from(page, WkType::Script, "https://cdn.test/a.js");
    judge(
        "$websocket,domain=news.example",
        &[(socket("https://news.example/a"), true), (socket(BLOG), false), (script("https://news.example/a"), false)],
    );
    judge(
        "*$domain=news.example",
        &[(socket("https://news.example/a"), true), (script("https://news.example/a"), true), (socket(BLOG), false), (script(BLOG), false)],
    );
    converts_to(
        &["$websocket,third-party,domain=news.example"],
        r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^wss?://","if-top-url":TOP(news.example),"resource-type":["websocket"],"load-type":["third-party"]}},SPARES]"#,
    );
    converts_to(
        &["$script,domain=news.example"],
        r#"[{"action":{"type":"block"},"trigger":{"url-filter":"^https?://","if-top-url":TOP(news.example),"resource-type":["script"]}},SPARES]"#,
    );
    converts_to(
        &["@@$websocket,script,domain=news.example"],
        r#"[{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^https?://","if-top-url":TOP(news.example),"resource-type":["script"]}},{"action":{"type":"ignore-previous-rules"},"trigger":{"url-filter":"^wss?://","if-top-url":TOP(news.example),"resource-type":["websocket"]}},SPARES]"#,
    );
}
```

A `$to=` site's address is written in the same schemes: a filter for
WebSockets to a site blocks a `wss://` connection to it, and one with no
type blocks WebSockets and other requests to it, each in its own rule.
Written with `^https?://` alone, `$websocket,to=…` would match nothing.
This fails if any of these is judged otherwise.

```rust
#[test]
fn to_writes_each_types_schemes() {
    let socket = |url: &str| from(BLOG, WkType::Socket, url);
    let script = |url: &str| from(BLOG, WkType::Script, url);
    judge(
        "$websocket,to=live.cdn.test",
        &[(socket("wss://live.cdn.test/feed"), true), (socket("ws://a.live.cdn.test/feed"), true), (socket("wss://cdn.test/feed"), false), (script("https://live.cdn.test/a.js"), false)],
    );
    judge(
        "/feed$to=live.cdn.test",
        &[(socket("wss://live.cdn.test/feed"), true), (script("https://live.cdn.test/feed"), true), (socket("wss://other.test/feed"), false)],
    );
}
```

An exception naming documents with no pattern keeps pop-ups in its rule
for the other types than WebSockets, as its rule with no type had them:
`@@*$all,third-party,domain=a.example` (which has no rule for every load
of its pages, "Pages") still undoes `$popup,domain=a.example` for a pop-up
a.example opens to another site, and not for one to its own site (first
party), and one that names pop-ups and
WebSockets (`@@$document,popup,websocket,domain=a.example`) keeps both
in their rules. This fails if either loses `popup`.

```rust
#[test]
fn an_exception_with_no_pattern_keeps_its_popups() {
    judge(
        "@@*$all,third-party,domain=a.example\n$popup,domain=a.example",
        &[(popup("https://a.example/", "https://ads.example/win"), false), (popup("https://a.example/", "https://www.a.example/win"), true)],
    );
    let list = "@@$document,popup,websocket,domain=a.example\n||ads.example^$popup";
    judge(list, &[(popup("https://a.example/", "https://ads.example/win"), false), (popup(BLOG, "https://ads.example/win"), true)]);
    let rules = ours(&[list]);
    let typed = |url: &str| -> Vec<Value> {
        rules.as_array().into_iter().flatten().filter(|r| r["action"]["type"] == "ignore-previous-rules" && r["trigger"]["url-filter"] == url).map(|r| r["trigger"]["resource-type"].clone()).collect()
    };
    assert_eq!(typed("^https?://"), vec![serde_json::json!(["document", "popup"])], "{rules}");
    assert_eq!(typed("^wss?://"), vec![serde_json::json!(["websocket"])], "{rules}");
}
```
