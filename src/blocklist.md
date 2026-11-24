# Block lists: the converter

This module turns EasyList and EasyPrivacy into WebKit's content rules
(D102, D103). It is the browser's own converter (D110), written from the
two documented formats it sits between:

- **The lists' syntax**, Adblock Plus's ("How to write filters",
  help.adblockplus.org), with the options uBlock Origin adds that the two
  lists use (its "Static filter syntax" wiki): a line is a comment, a
  network filter (an address pattern and options, `@@` for an exception), or
  an element hiding filter (sites, `##`, a CSS selector; `#@#` for an
  exception).
- **WebKit's rule format** ("Introduction to WebKit Content Blockers" on
  webkit.org, Apple's "Creating a content blocker"): a JSON list of rules,
  each a trigger (a `url-filter` expression over the request's address, and
  optional resource types, load types and conditions on the top page's
  address) and an action (`block`, `ignore-previous-rules`, or
  `css-display-none` with a selector). WebKit applies the rules in order:
  an `ignore-previous-rules` undoes the actions of the rules before it that
  matched the same load, and nothing after it.

One rule runs through everything below (the Brave principle, the Human,
2026-11-20): a filter is skipped only where WebKit can't run it or the
browser doesn't need it. Every skip has its reason, named where it is made
and listed in "Why a filter is skipped". Where the lists' syntax and
WebKit's format leave a choice, the recorded decision that made it is
named (Dnnn, or the question Qnn and task it was ruled in).

Everything here is plain Rust working on text, with no view or engine, so it
is tested directly (`blocklist.tests.md`). A list is downloaded data, so
nothing here may panic on it: there is no `unwrap`, and no indexing that a
line could put out of range.

```rust
use std::collections::{BTreeSet, HashMap, HashSet};
```

## What WebKit reads

A rule, as WebKit's JSON names its parts. The browser serializes the lists
of these and hands them to WebKit (`main.md`, "Compiling"). Only the parts
the converter writes are here.

```rust
#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize)]
pub struct Rule {
    pub trigger: Trigger,
    pub action: Action,
}
```

An action is its type, and for element hiding the selector.

```rust
#[derive(Debug, Clone, PartialEq, Eq, serde::Serialize)]
pub struct Action {
    #[serde(rename = "type")]
    pub kind: ActionKind,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub selector: Option<String>,
}
```

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum ActionKind {
    Block,
    IgnorePreviousRules,
    CssDisplayNone,
}
```

A trigger. `url-filter` is required; every other part is left out when it
doesn't narrow the rule, since WebKit reads a missing part as "any", and
refuses an empty list where a list is given.

```rust
#[derive(Debug, Clone, Default, PartialEq, Eq, serde::Serialize)]
#[serde(rename_all = "kebab-case")]
pub struct Trigger {
    pub url_filter: String,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub url_filter_is_case_sensitive: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub if_top_url: Option<Vec<String>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub unless_top_url: Option<Vec<String>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub resource_type: Option<BTreeSet<ResourceType>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub load_type: Option<Vec<LoadType>>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub load_context: Option<Vec<LoadContext>>,
}
```

WebKit's resource types, the ones the converter writes. They are declared
in the order of their names, so that a set of them is written sorted and
the same lists always give the same JSON. WebKit's `raw` (fetches,
WebSockets, beacons and pings together) is never written: each of those has
a name of its own.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord, serde::Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum ResourceType {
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

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum LoadType {
    FirstParty,
    ThirdParty,
}
```

Whether a document is a page's own (`top-frame`) or a frame's
(`child-frame`). WebKitGTK 2.52.6 reads it (probed in T24: a `document`
block for `child-frame` blocked a frame and not its page, and one for
`top-frame` the page); Safari 16.0's sources have it, unchecked on a Mac.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, serde::Serialize)]
#[serde(rename_all = "kebab-case")]
pub enum LoadContext {
    TopFrame,
    ChildFrame,
}
```

## Converting lists

`convert` reads the lists given, as one list in the order given, and
writes two rule lists (D163, T21 part C): one for blocking, and one for
element hiding. WebKit compiles each list apart and caps each at 150,000
rules (`main.md`), and an `ignore-previous-rules` undoes only what is
before it in its own list. So an exception for every load of a site's
pages, which a page exception and `$generichide` mean, undoes only what it
should: `$generichide`'s, written in the hiding list only, undoes no block.

```rust
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct RuleLists {
    pub blocking: Vec<Rule>,
    pub hiding: Vec<Rule>,
}
```

The lists are read as one so that what one list's filters do to the
other's holds: an exception in one undoes the other's blocks, a
`$badfilter` in one cancels the other's filter, and a hiding exception in
one takes its sites out of the other's hiding (`main.md`, "The block
lists").

Order is everything in WebKit's rules, so each rule goes into a group, and
the groups are written one after another, each in list order.

The blocking list:

1. **Blocks.**
2. **Exceptions**, after the blocks they undo. With them, for each
   exception naming documents (a page exception, `@@...$document`, and the
   like), its rules for the types it names but the page and pop-ups
   (`@@...$document,script`'s script rule), and its rule for every load
   whose top page is one of its pages (`on_its_pages`, "Pages", below).
3. **Blocks marked `$important`**, which no exception undoes: WebKit's
   rules have no priority, only order, so they come after every exception
   that could undo them. uBlock Origin's documentation, whose option it
   is, says `$important` "means to ignore all exception filters" (its wiki,
   "Static filter syntax", `important`), so they come after the page
   exceptions' rules for their pages' loads too, and no later exception
   undoes what they block. The exceptions of group 6 are for the page and
   pop-ups only, which group 4 spares from these blocks anyway. A frame's
   page is a document too, though, so group 6 would undo a frame; a block
   here that is for frames is therefore written again for frames alone in
   group 7 (`frames_of`).
4. **What a plain filter doesn't block** (`spares`): the page itself and
   pop-ups. A filter blocks a page's requests; only `$document` blocks a
   page and only `$popup` a pop-up (Adblock Plus's guide, whose syntax the
   lists are written in). In WebKit a rule with no `resource-type` is for
   every type, a pop-up and the page among them (probed in T24, WebKitGTK
   2.52.6: such a rule stopped a `window.open`). So two exceptions follow
   the blocks: one for every page's own document (`load-context`
   `top-frame`, which is every page the user goes to and every pop-up's
   page), and one for every pop-up. A frame's page is not spared, so a
   filter for frames blocks a frame from the page's own site too, as the
   syntax means (T24's probe: an exception for first-party documents, which
   this one replaces, spared those frames).
5. **Page blocks and pop-up blocks** (`$document`, D156; `$popup`, Q6),
   after those exceptions, so that they don't undo them: opening a listed
   site fails as WebKit's content blocker blocks it, and the browser shows
   its error page for that (D174, `ui.md`'s `Failure::Blocked`).
6. **Exceptions naming documents, and pop-up exceptions**, after the page
   and pop-up blocks they undo (Q5: an exception goes after what it
   undoes), each for the page and pop-ups only (`pages_or_rest`): an
   exception naming documents has its rules for its pages' own load here, for
   `document` and `popup` of the types it has, and its rule for every load
   of its pages again, for those two types, so that it undoes the pop-up
   blocks of its pages as it undoes their other blocks (T24's review,
   probed with WebKitGTK 2.52.6: with that rule in group 2 only, a pop-up
   its page opened was blocked). Its other types stay in group 2: here,
   after group 3, they would undo the `$important` blocks (T24's review
   round 2: a script from an `$important` block's host loaded on a page
   exception's page).
7. **Page and pop-up blocks marked `$important`**, after the exceptions
   of group 6, as group 3 is after group 2; and the frames of group 3's
   blocks, again.

The hiding list:

1. **Generic hiding**: filters without sites as written (`##.ad`, and those
   with only `~` sites).
2. **`$generichide` exceptions**, which undo the generic hiding on their
   pages (WebKit also leaves out the list's sheet of generic hiding for a
   load an `ignore-previous-rules` matched), and not what comes after.
3. **Hiding for named sites.**
4. **Exceptions naming documents** again, so that a page exception undoes
   the hiding on its pages too, as it undoes their blocks: its rule for the
   page's own load (for documents only), and its rule for every load of its
   pages, since WebKit adds a list's hiding again with each load a page
   makes; and `$elemhide` exceptions, which mean only that. The hiding
   is in a list of its own, without the exceptions of group 4 of the
   blocking list, so that it works on the page's own load (T21 part A:
   after such an exception, WebKit dropped it there).

A hiding list with no hiding in it is empty, exceptions and all: WebKit
refuses an empty list, and the browser leaves an empty one out of the set.

```rust
pub fn convert(lists: &[&str]) -> RuleLists {
    let mut network = vec![];
    let mut cosmetic = vec![];
    for list in lists {
        for line in list.lines() {
            match parse_filter(line) {
                Some(ParsedLine::Request(f)) => network.push(f),
                Some(ParsedLine::Hiding(f)) => cosmetic.push(f),
                None => (),
            }
        }
    }
    let cancelled: HashSet<Identity> = network.iter().filter(|f| f.badfilter).map(RequestFilter::identity).collect();

    let mut groups: [Vec<Rule>; 7] = Default::default();
    let [blocks, exceptions, important, _, late_blocks, late_exceptions, late_important] = &mut groups;
    let mut generic_hidden = vec![];
    let mut generic_unhidden = vec![];
    let mut site_hidden = vec![];
    let mut pages_unhidden = vec![];
    let mut important_frames = vec![];

    for f in network.iter().filter(|f| !f.badfilter && !cancelled.contains(&f.identity())) {
        let Ok(rules) = request_rules(f) else { continue };
        if f.generichide {
            generic_unhidden.extend(rules);
        } else if f.elemhide {
            pages_unhidden.extend(rules);
        } else if undoes_pages(f) {
            let pages = on_its_pages(f).ok();
            exceptions.extend(rules.iter().filter_map(|r| pages_or_rest(r, false)));
            exceptions.extend(pages.clone());
            pages_unhidden.extend(rules.iter().filter_map(document_only));
            pages_unhidden.extend(pages.clone());
            late_exceptions.extend(rules.iter().filter_map(|r| pages_or_rest(r, true)));
            late_exceptions.extend(pages.as_ref().and_then(|r| pages_or_rest(r, true)));
        } else {
            for rule in rules {
                let types = rule.trigger.resource_type.as_ref();
                let page = !f.exception && f.named.has(Types::DOCUMENT) && types.is_some_and(|t| t.contains(&ResourceType::Document));
                let late = is_page_block(f) || page || types.is_some_and(|t| t.contains(&ResourceType::Popup));
                let group = match (f.exception, late, f.important) {
                    (true, false, _) => &mut *exceptions,
                    (true, true, _) => &mut *late_exceptions,
                    (false, false, false) => &mut *blocks,
                    (false, false, true) => &mut *important,
                    (false, true, false) => &mut *late_blocks,
                    (false, true, true) => &mut *late_important,
                };
                if !f.exception && f.important && !late {
                    important_frames.extend(frames_of(&rule));
                }
                group.push(rule);
            }
        }
    }
    late_important.extend(important_frames);
    if groups.iter().any(|g| !g.is_empty()) {
        groups[3] = spares();
    }

    let excepted = hiding_exceptions(&cosmetic);
    for f in cosmetic.iter().filter(|f| !f.unhide) {
        let except = excepted.get(f.selector.as_str()).map_or(&[][..], Vec::as_slice);
        if let Ok(Some(rule)) = hiding_rule(f, except) {
            if rule.trigger.if_top_url.is_some() {
                site_hidden.push(rule);
            } else {
                generic_hidden.push(rule);
            }
        }
    }

    let mut hiding = vec![];
    if !generic_hidden.is_empty() || !site_hidden.is_empty() {
        hiding.extend(generic_hidden);
        hiding.extend(generic_unhidden);
        hiding.extend(site_hidden);
        hiding.extend(pages_unhidden);
    }
    RuleLists { blocking: groups.into_iter().flatten().collect(), hiding }
}
```

What a plain filter doesn't block (group 4 above): every page's own
document, and every pop-up.

```rust
fn spares() -> Vec<Rule> {
    let exception = |resource: ResourceType, context: Option<LoadContext>| Rule {
        trigger: Trigger {
            url_filter: ".*".into(),
            resource_type: Some(BTreeSet::from([resource])),
            load_context: context.map(|c| vec![c]),
            ..Trigger::default()
        },
        action: Action { kind: ActionKind::IgnorePreviousRules, selector: None },
    };
    vec![exception(ResourceType::Document, Some(LoadContext::TopFrame)), exception(ResourceType::Popup, None)]
}
```

An exception naming documents is split by the groups its types undo
(groups 2 and 6 above): `pages_or_rest(rule, true)` is the rule for the
page and pop-ups alone (`document` and `popup`, of those it has; every
type has both), and `pages_or_rest(rule, false)` for its other types (a
rule for every type keeps every type: in group 2 it undoes only the blocks
of group 1, whose pages and pop-ups the spares undo anyway). Either is
`None` when the rule has none of those types.

```rust
fn pages_or_rest(rule: &Rule, pages: bool) -> Option<Rule> {
    let late = |t: &ResourceType| matches!(t, ResourceType::Document | ResourceType::Popup);
    let types = match &rule.trigger.resource_type {
        None if pages => Some(BTreeSet::from([ResourceType::Document, ResourceType::Popup])),
        None => None,
        Some(t) => {
            let kept: BTreeSet<ResourceType> = t.iter().filter(|t| late(t) == pages).cloned().collect();
            if kept.is_empty() {
                return None;
            }
            Some(kept)
        }
    };
    let mut rule = rule.clone();
    rule.trigger.resource_type = types;
    Some(rule)
}
```

A block marked `$important` that is for frames too (no type, `$subdocument`,
or every type but some others, such as `$~script`) is written again for frames alone in group 7, after the
exceptions of group 6, which undo documents: so no exception undoes its
frames either. It is the same rule with `document` as its only type and
`child-frame` as its context: a page's own load is spared by group 4
whatever the block, so only frames are left.

```rust
fn frames_of(rule: &Rule) -> Option<Rule> {
    let documents = rule.trigger.resource_type.as_ref().is_none_or(|t| t.contains(&ResourceType::Document));
    let frames = rule.trigger.load_context.as_ref().is_none_or(|c| c.contains(&LoadContext::ChildFrame));
    (documents && frames).then(|| {
        let mut rule = rule.clone();
        rule.trigger.resource_type = Some(BTreeSet::from([ResourceType::Document]));
        rule.trigger.load_context = Some(vec![LoadContext::ChildFrame]);
        rule
    })
}
```

## Lines

A line is read as Adblock Plus's guide describes. Space at either end is
not part of it. An empty line, a comment (`!`) and the list's header (`[Adblock
Plus 2.0]`) are no filter.

A line with a NUL character anywhere is skipped whatever it is (D129):
WebKit cuts a pattern off at a NUL and refuses the whole rule set, and no
real filter has one.

An element hiding filter is a line with one of the markers that join sites
to a selector: `##`, `#@#`, `#?#`, `#@?#`, and the others uBlock Origin and
AdGuard use for scripts and styles (`#$#`, `#%#`, `#@$?#` and the like),
the longest of them five characters. So a line is cosmetic when a second
`#` comes within the four characters after its first. One that starts with
`|` or `@@|` is a network filter whatever follows, since only a network
filter's address starts with an anchor (`|http://x/#a#`). AdGuard's HTML
filters (`$$`, `$@$`) are no filter either: WebKit's rules never see a
page's HTML.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum LineKind {
    NotAFilter,
    Request,
    Hiding,
}

pub fn line_kind(line: &str) -> LineKind {
    if line.is_empty() || line.starts_with('!') || (line.starts_with('[') && line.ends_with(']')) {
        return LineKind::NotAFilter;
    }
    if line.starts_with('|') || line.starts_with("@@|") {
        return LineKind::Request;
    }
    if let Some(sharp) = line.find('#') {
        if line.as_bytes().iter().skip(sharp + 1).take(4).any(|&b| b == b'#') {
            return LineKind::Hiding;
        }
    }
    if line.contains("$$") || line.contains("$@$") {
        return LineKind::NotAFilter;
    }
    LineKind::Request
}
```

`parse_filter` reads one line into a filter, or nothing: no filter, a NUL,
or a filter whose syntax is refused (the reason is in the error, which
`convert` doesn't need; the measurement in the tests counts it).

```rust
#[derive(Debug, Clone)]
pub enum ParsedLine {
    Request(RequestFilter),
    Hiding(HidingFilter),
}

pub fn parse_filter(line: &str) -> Option<ParsedLine> {
    let line = line.trim();
    if line.contains('\0') {
        return None;
    }
    match line_kind(line) {
        LineKind::NotAFilter => None,
        LineKind::Request => RequestFilter::parse(line).ok().map(ParsedLine::Request),
        LineKind::Hiding => HidingFilter::parse(line).ok().map(ParsedLine::Hiding),
    }
}
```

## Network filters

A network filter is an address pattern and, after the last `$`, its
options, separated by commas; `@@` before it makes it an exception. A
pattern between slashes (`/banner[0-9]+/`) is a regular expression, and
then the whole filter, `$` and all, is the expression if it ends with the
slash, since a regular expression may hold a `$` of its own.

### What a filter says

The request types the options name, as Adblock Plus names them, one bit
each. `NETWORK` is every type a filter without a type option is for:
everything but pop-ups and the page itself.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Default)]
pub struct Types(u16);

impl Types {
    pub const SCRIPT: Types = Types(1);
    pub const IMAGE: Types = Types(1 << 1);
    pub const STYLESHEET: Types = Types(1 << 2);
    pub const OBJECT: Types = Types(1 << 3);
    pub const XHR: Types = Types(1 << 4);
    pub const SUBDOCUMENT: Types = Types(1 << 5);
    pub const PING: Types = Types(1 << 6);
    pub const WEBSOCKET: Types = Types(1 << 7);
    pub const FONT: Types = Types(1 << 8);
    pub const MEDIA: Types = Types(1 << 9);
    pub const OTHER: Types = Types(1 << 10);
    pub const POPUP: Types = Types(1 << 11);
    pub const DOCUMENT: Types = Types(1 << 12);
    pub const NETWORK: Types = Types((1 << 11) - 1);

    pub fn has(self, t: Types) -> bool {
        self.0 & t.0 != 0
    }

    fn with(self, t: Types) -> Types {
        Types(self.0 | t.0)
    }

    fn without(self, t: Types) -> Types {
        Types(self.0 & !t.0)
    }

    pub fn is_empty(self) -> bool {
        self.0 == 0
    }
}
```

The type options, with the other names the syntaxes give them.

```rust
fn type_option(name: &str) -> Option<Types> {
    Some(match name {
        "script" => Types::SCRIPT,
        "image" => Types::IMAGE,
        "stylesheet" | "css" => Types::STYLESHEET,
        "object" | "object-subrequest" => Types::OBJECT,
        "xmlhttprequest" | "xhr" => Types::XHR,
        "subdocument" | "frame" => Types::SUBDOCUMENT,
        "ping" | "beacon" => Types::PING,
        "websocket" => Types::WEBSOCKET,
        "font" => Types::FONT,
        "media" => Types::MEDIA,
        "other" => Types::OTHER,
        "popup" => Types::POPUP,
        "document" | "doc" => Types::DOCUMENT,
        _ => return None,
    })
}
```

The parties a filter can be for, as bits: a load from the page's own site
(first party) or from another (third party). `$third-party` keeps the
second, `$~third-party` and `$first-party` the first; both kept is both.

```rust
const FIRST_PARTY: u8 = 1;
const THIRD_PARTY: u8 = 2;
```

A pattern: its left anchor (`|`, the start of the address; `||`, the start
of a host name or of one of its subdomains), what lies between the anchors
as written, and its right anchor (`|`, the end of the address); or a
regular expression.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Pattern {
    Plain { anchor: Anchor, body: String, end: bool },
    Regex(String),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Anchor {
    None,
    Start,
    Host,
}
```

A network filter as read. `domains` and `to` are kept as written, and read
when the rules are written, so that a site name the conversion refuses
refuses only its own filter.

```rust
#[derive(Debug, Clone)]
pub struct RequestFilter {
    pub exception: bool,
    pub pattern: Pattern,
    pub named: Types,
    pub negated: Types,
    pub all: bool,
    pub parties: u8,
    pub domains: Option<String>,
    pub to: Option<String>,
    pub important: bool,
    pub badfilter: bool,
    pub match_case: bool,
    pub redirect: Option<String>,
    pub generichide: bool,
    pub elemhide: bool,
}
```

### Reading one

`parse` splits the line and reads each option. The errors are those of the
syntax; what WebKit can't do with a well-formed filter is found later,
when its rules are written (`Unconvertible`).

```rust
impl RequestFilter {
    pub fn parse(line: &str) -> Result<RequestFilter, RequestFilterError> {
        let (exception, body) = match line.strip_prefix("@@") {
            Some(rest) => (true, rest),
            None => (false, line),
        };
        let (pattern, options) = match body.rfind('$') {
            Some(_) if is_regex(body) => (body, None),
            Some(i) => (&body[..i], Some(&body[i + 1..])),
            None => (body, None),
        };
        let mut f = RequestFilter {
            exception,
            pattern: read_pattern(pattern),
            named: Types::default(),
            negated: Types::default(),
            all: false,
            parties: FIRST_PARTY | THIRD_PARTY,
            domains: None,
            to: None,
            important: false,
            badfilter: false,
            match_case: false,
            redirect: None,
            generichide: false,
            elemhide: false,
        };
        for option in options.into_iter().flat_map(|o| o.split(',')) {
            f.read_option(option)?;
        }
        Ok(f)
    }
}
```

```rust
fn is_regex(pattern: &str) -> bool {
    pattern.len() > 1 && pattern.starts_with('/') && pattern.ends_with('/')
}
```

The pattern's anchors come off its ends. Then its wildcards at either end:
a pattern matches anywhere in the address unless anchored, so a `*` at
either end adds nothing, and one beside an anchor takes the anchor's
meaning away (`|*ad` is anywhere, `ad*|` is not only at the end). The
trailing one goes first, so that a pattern of one `*` after `|` keeps its
anchor: `|*` and `*` are then different filters for `$badfilter`, as they
are written differently, though both match every address. A `*` after
`||` stays: `||*ad` is still anchored at a host.

```rust
fn read_pattern(pattern: &str) -> Pattern {
    if is_regex(pattern) {
        return Pattern::Regex(pattern[1..pattern.len() - 1].to_string());
    }
    let (mut anchor, rest) = if let Some(rest) = pattern.strip_prefix("||") {
        (Anchor::Host, rest)
    } else if let Some(rest) = pattern.strip_prefix('|') {
        (Anchor::Start, rest)
    } else {
        (Anchor::None, pattern)
    };
    let (mut body, mut end) = match rest.strip_suffix('|') {
        Some(body) => (body, true),
        None => (rest, false),
    };
    if let Some(b) = body.strip_suffix('*') {
        body = b;
        end = false;
    }
    if anchor != Anchor::Host {
        if let Some(b) = body.strip_prefix('*') {
            body = b;
            anchor = Anchor::None;
        }
    }
    Pattern::Plain { anchor, body: body.to_string(), end }
}
```

### Its options

Each option is read as the guide and the wiki describe it. A `~` negates
the types and the party; on any other option it means nothing, and the
filter is refused. Option names are read as written, lowercase, as the
lists write them.

- **Types** (`$script`, `$~image`, ...): kept as named and negated; what
  that means is worked out with the rules ("Types").
- **`$all`**: every type.
- **Party**: `$third-party` (`$3p`), `$first-party` (`$1p`), negated or not.
- **`$domain=`** (`$from=`, uBlock Origin's newer name): the pages the
  filter is on. A second one is ignored: the syntax gives no meaning to two,
  and the first stands.
- **`$to=`**: the sites the request is to.
- **`$important`**, **`$badfilter`**, **`$match-case`**.
- **`$redirect=`**: block, and answer with a stand-in. WebKit's rules have
  no stand-in, so a filter that isn't `$important` is written as a plain
  block, and an `$important` one is skipped (D162).
  Adblock Plus's `$rewrite=abp-resource:...` is the same thing in its
  words, and is read the same way (the Agent's ruling for T24: a plain
  block does what the filter is for, less the stand-in). So are uBlock
  Origin's older `$empty` (`$redirect=empty`) and `$mp4`
  (`$media,redirect=noopmp4-1s`, its wiki's "Static filter syntax"): each
  blocks, and serves a stand-in.
- **`$generichide`** (`$ghide`): on its pages, no generic hiding.
- **`$elemhide`** (`$ehide`): on its pages, no hiding at all (uBlock
  Origin: "turn off all cosmetic filtering on matching pages"). WebKit can
  run it, as a page exception in the hiding list only, so it is converted
  (the Brave principle; the Agent's ruling for T24).

The options the syntax has that WebKit's rules can't do are refused, each
for its reason (`refused_option`).

```rust
impl RequestFilter {
    fn read_option(&mut self, option: &str) -> Result<(), RequestFilterError> {
        let (negated, option) = match option.strip_prefix('~') {
            Some(o) => (true, o),
            None => (false, option),
        };
        let (name, value) = match option.split_once('=') {
            Some((n, v)) => (n, Some(v)),
            None => (option, None),
        };
        if let Some(t) = type_option(name).filter(|_| value.is_none()) {
            if negated && t == Types::POPUP {
                return Err(RequestFilterError::NegatedOption);
            }
            if negated {
                self.negated = self.negated.with(t);
            } else {
                self.named = self.named.with(t);
            }
            return Ok(());
        }
        match (name, value) {
            ("third-party" | "3p", None) => self.parties &= if negated { FIRST_PARTY } else { THIRD_PARTY },
            ("first-party" | "1p", None) => self.parties &= if negated { THIRD_PARTY } else { FIRST_PARTY },
            _ if negated => return Err(RequestFilterError::NegatedOption),
            ("all", None) => self.all = true,
            ("domain" | "from", Some(v)) => {
                if self.domains.is_none() {
                    self.domains = Some(v.to_string());
                }
            }
            ("to", Some(v)) => self.to = Some(v.to_string()),
            ("important", None) => self.important = true,
            ("badfilter", None) => self.badfilter = true,
            ("match-case", None) => self.match_case = true,
            ("redirect", Some(v)) if !v.is_empty() => self.redirect = Some(v.to_string()),
            ("rewrite", Some(v)) if v.starts_with("abp-resource:") => self.redirect = Some(v.to_string()),
            ("empty", None) => self.redirect = Some("empty".into()),
            ("mp4", None) => {
                self.redirect = Some("noopmp4-1s".into());
                self.named = self.named.with(Types::MEDIA);
            }
            ("generichide" | "ghide", None) => self.generichide = true,
            ("elemhide" | "ehide", None) => self.elemhide = true,
            _ => return Err(refused_option(name)),
        }
        Ok(())
    }
}
```

The options refused, each named with its reason (see "Why a filter is
skipped"):

- **Redirects that block nothing, or name no stand-in**: `$redirect-rule=`
  (a stand-in for what another filter blocks; it blocks nothing itself, so
  a plain block would block what the list doesn't), a `$rewrite=` to
  anything but Adblock Plus's own resources (`abp-resource:`), which it no
  longer allows.
- **What a response is given, or how an address is changed**: `$csp=`,
  `$removeparam=` (`$queryprune=`), `$header=`, `$permissions=`,
  `$urltransform=`, `$replace=`, `$inline-script`, `$inline-font`. WebKit's actions for these run only for rule lists an
  embedder grants active actions, which WebKitGTK has no way to grant (the
  converter audit's probes L1 and C1).
- **`$specifichide`** (`$shide`): a site's own hiding switched off, and
  not the generic. It can't be written: any exception in the hiding list
  that matches a page's load also drops WebKit's sheet of generic hiding,
  so undoing a site's own hiding undoes the generic too. No filter in
  today's lists uses it.
- **`$genericblock`**: blocks without sites switched off on its pages,
  and the site's own kept. It would take every block without sites placed
  before an exception for those pages and every block with sites after it,
  a second order for the whole blocking list beside the one it has; that
  isn't built, since no filter in today's lists uses it.
- **Conditions WebKit's triggers can't hold**: `$method=` (WebKitGTK
  2.52.6's `request-method` judges the page's own navigation, not the
  request, the audit's L3; Safari 16.0 has none), skipped rather than
  written for every method, which would widen the filter (the Agent's
  ruling for T24; EasyPrivacy has one, `$method=POST`); `$cname` (a
  request judged by the host its name's CNAME record points to, which
  WebKit's rules never see); `$denyallow=` (a request
  *not* to some sites: WebKit's expressions have no "not"), `$strict1p`
  and `$strict3p` (the same host, not the same site), `$popunder` (WebKit
  can't tell a pop-under from a pop-up).
- Anything else is no option of the syntax.

```rust
fn refused_option(name: &str) -> RequestFilterError {
    match name {
        "rewrite" | "redirect-rule" => RequestFilterError::Refused("a redirect that blocks nothing or names no stand-in"),
        "csp" | "removeparam" | "queryprune" | "header" | "permissions" | "urltransform" | "uritransform" | "replace"
        | "inline-script" | "inline-font" => RequestFilterError::Refused("an action WebKitGTK can't grant"),
        "specifichide" | "shide" | "genericblock" => RequestFilterError::Refused("hiding or blocks switched off by kind"),
        "method" | "cname" | "denyallow" | "strict1p" | "strict3p" | "popunder" => RequestFilterError::Refused("a condition WebKit can't hold"),
        _ => RequestFilterError::UnrecognisedOption,
    }
}
```

### Its identity

`$badfilter` cancels the filter it repeats, less its own option (D117):
exactly that filter, and itself. Two filters are the same if every part
read from them is: the same anchors and pattern (in lowercase, unless
`$match-case`), the same types and party, the same sites, `$domain=`'s and
`$to=`'s (each in any order and any case, but `a.com` and `~a.com` apart),
and the same other options. So a filter
written with its options in another order is the same filter, and one
for `a.com` isn't the one for everywhere but `a.com`.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub struct Identity(String);

impl RequestFilter {
    pub fn identity(&self) -> Identity {
        let pattern = match &self.pattern {
            Pattern::Plain { anchor, body, end } if !self.match_case => {
                Pattern::Plain { anchor: *anchor, body: body.to_lowercase(), end: *end }
            }
            other => other.clone(),
        };
        fn sites<'a>(lists: impl Iterator<Item = &'a String>) -> Vec<String> {
            let mut sites: Vec<String> = lists.flat_map(|d| d.split('|')).map(str::to_lowercase).collect();
            sites.sort();
            sites
        }
        Identity(format!(
            "{:?}",
            (
                self.exception,
                pattern,
                (self.named.0, self.negated.0, self.all, self.parties),
                sites(self.domains.iter()),
                sites(self.to.iter()),
                (self.important, self.match_case, self.generichide, self.elemhide),
                &self.redirect,
            )
        ))
    }
}
```

## A network filter's rules

`request_rules` writes a filter's rules, or says why it can't. A filter
has one rule, or several: one per expression its pattern needs (a regular
expression's branches, `$to=`'s sites), and two where its frames are
written apart from its other types ("Types").

A `$generichide` exception's rule is its exception for its pages' loads,
and an `$elemhide` exception's are a page exception's, for the hiding list
("A page's hiding switched off", below). A `$redirect=` filter is
its plain block (D162), but one marked `$important` is refused: it
overrides an exception the list made because blocking broke the site, and
the stand-in is what kept the site working, so without it the block would
break the site again. A redirect exception turns off only the stand-in,
not the block, so as a plain exception it would undo blocks it doesn't
mean to: it is refused too.

```rust
pub fn request_rules(f: &RequestFilter) -> Result<Vec<Rule>, Unconvertible> {
    if f.generichide {
        return generichide_rules(f);
    }
    if f.elemhide {
        return elemhide_rules(f);
    }
    if !f.exception && f.named.has(Types::DOCUMENT) && !is_page_block(f) {
        return page_and_rest(f);
    }
    if f.redirect.is_some() && f.important {
        return Err(Unconvertible::ImportantRedirect);
    }
    if f.redirect.is_some() && f.exception {
        return Err(Unconvertible::RedirectException);
    }
    let parties = load_type(f.parties)?;
    let kinds = rule_types(f, parties)?;
    let sites = filter_sites(f)?;
    let expressions = expressions(f)?;
    if websockets_only(f) && kinds.iter().all(|(types, _)| types.as_ref().is_some_and(|t| !t.contains(&ResourceType::Websocket))) {
        return Err(Unconvertible::MatchesNothing);
    }
    let action = if f.exception { ActionKind::IgnorePreviousRules } else { ActionKind::Block };
    let mut rules = vec![];
    for url_filter in &expressions {
        for (types, load) in &kinds {
            for (url_filter, types) in by_scheme(f, url_filter, types, parties)? {
                rules.push(Rule {
                    trigger: Trigger {
                        url_filter,
                        url_filter_is_case_sensitive: f.match_case,
                        if_top_url: sites.if_top.clone(),
                        unless_top_url: sites.unless_top.clone(),
                        resource_type: types,
                        load_type: load.map(|l| vec![l]),
                        load_context: None,
                    },
                    action: Action { kind: action, selector: None },
                });
            }
        }
    }
    Ok(rules)
}
```

### Party

No party bit left means `$third-party` and `$~third-party` together, which
no load is: the filter matches nothing, and is skipped rather than written
as a rule for every party, which WebKit would read a rule with no load type
as (D119).

```rust
fn load_type(parties: u8) -> Result<Option<LoadType>, Unconvertible> {
    match parties {
        FIRST_PARTY => Ok(Some(LoadType::FirstParty)),
        THIRD_PARTY => Ok(Some(LoadType::ThirdParty)),
        0 => Err(Unconvertible::MatchesNothing),
        _ => Ok(None),
    }
}
```

### Types

A filter's types, in the list's syntax:

- with types named, those types, less any negated (`$image,~script` is for
  images, as Adblock Plus and uBlock Origin read it);
- with only negated types, every type of `NETWORK` but those;
- with none, every type a plain filter is for: the rule gets no
  `resource-type`, and the exceptions that follow the blocks (`spares`) keep
  it off the page itself and pop-ups;
- `$all`, uBlock Origin's option, so its meaning: "all network-based types
  + `popup`, `document`" (its wiki, "Static filter syntax"; the Agent's
  ruling for T24). A block is a plain rule and a page and pop-up block
  (`["document","popup"]`) after the spares; an exception, which names
  documents, undoes its pages ("Pages").

None left (`$image,~image`, or every type negated) matches nothing, and
the filter is skipped (D119), since a rule with no type would be for every
type.

Each becomes WebKit's name for it (WebKitGTK 2.52.6 and Safari 16.0's
type lists):

| Option | WebKit |
|---|---|
| `script`, `image`, `font`, `media` | the same |
| `stylesheet` | `style-sheet` |
| `xmlhttprequest` | `fetch` (an XHR or a `fetch()`) |
| `websocket` | `websocket` |
| `ping`, `other` | `other` (Other, Ping and CSP reports; a `sendBeacon` is typed Other) |
| `subdocument` | `document`, a frame's page; the page itself is spared after |
| `popup` | `popup` |
| `document` | `document` (the page itself, "Pages") |
| `object` | none: WebKit has no type for plugins |

`ping` and `other` are one WebKit type, so a filter for one that negates the
other can't have it: the rule would block what the filter leaves alone
(EasyPrivacy's `||yandex.*/clck/$~ping`), so `other` is left out, and a
filter left with no type WebKit has is refused (D134: a filter is never
widened). `$object` beside other types is dropped, and alone refuses the
filter: WebKit has no type for it.

A filter for every type but some (`$~script`, `$~document`) is for every
type it doesn't exclude: WebKit's `svg-document` (an SVG file loaded as a
resource, as by `<use href>`) among them, and frames' pages, the page
itself being spared after (the Agent's ruling for T24). With a type named,
a negated one takes nothing more.

A frame's own load is WebKit's `document`, which is also the type of the
page the user goes to; the spares after the blocks keep the page itself
out, and leave frames in, from any site, so a filter for frames among
other types is one rule.

A block for pop-ups and other types (`/earn.php?z=$popup,subdocument`) is
two rules, one for the pop-ups, written after the spares with the other
pop-up blocks, and one for the rest, with the other blocks. A page block
for pop-ups too (`$document,popup`) is one rule, with the page blocks.

A block for the page and another type (`$document,script`, none in today's
lists) is both: the page block, with the page blocks ("Pages"), and a rule
for the other types, with the other blocks (the Agent's ruling for T24:
writing only the other types drops part of what the filter says). Frames
(`$document,subdocument`) are in the page block: it comes after the
exceptions that spare the page, so it blocks a frame's page as well as the
page itself.

```rust
type RuleKind = (Option<BTreeSet<ResourceType>>, Option<LoadType>);

fn rule_types(f: &RequestFilter, parties: Option<LoadType>) -> Result<Vec<RuleKind>, Unconvertible> {
    let named = f.named;
    if f.all && !f.exception {
        return Ok(vec![(None, parties), (Some(BTreeSet::from([ResourceType::Document, ResourceType::Popup])), parties)]);
    }
    if f.all || (named.is_empty() && f.negated.is_empty()) {
        return Ok(vec![(None, parties)]);
    }
    let every_but = named.is_empty();
    let types = if every_but { Types::NETWORK.without(f.negated) } else { named.without(f.negated) };
    if types.is_empty() {
        return Err(Unconvertible::MatchesNothing);
    }
    let mut webkit = BTreeSet::new();
    for (t, w) in [
        (Types::SCRIPT, ResourceType::Script),
        (Types::IMAGE, ResourceType::Image),
        (Types::STYLESHEET, ResourceType::StyleSheet),
        (Types::XHR, ResourceType::Fetch),
        (Types::WEBSOCKET, ResourceType::Websocket),
        (Types::FONT, ResourceType::Font),
        (Types::MEDIA, ResourceType::Media),
        (Types::POPUP, ResourceType::Popup),
        (Types::DOCUMENT, ResourceType::Document),
        (Types::SUBDOCUMENT, ResourceType::Document),
    ] {
        if types.has(t) {
            webkit.insert(w);
        }
    }
    if (types.has(Types::PING) && !f.negated.has(Types::OTHER)) || (types.has(Types::OTHER) && !f.negated.has(Types::PING)) {
        webkit.insert(ResourceType::Other);
    }
    if every_but {
        webkit.insert(ResourceType::SvgDocument);
    }
    if webkit.is_empty() {
        return Err(Unconvertible::NoWebKitType);
    }
    let popups = webkit.contains(&ResourceType::Popup);
    if popups && webkit.len() > 1 && !is_page_block(f) && !undoes_pages(f) {
        webkit.remove(&ResourceType::Popup);
        return Ok(vec![(Some(webkit), parties), (Some(BTreeSet::from([ResourceType::Popup])), parties)]);
    }
    Ok(vec![(Some(webkit), parties)])
}
```

A pattern anchored at a WebSocket address (`|ws://`, `|wss://`) matches
only WebSockets, so a filter for other types only matches nothing, and is
skipped (D119).

```rust
fn websockets_only(f: &RequestFilter) -> bool {
    match &f.pattern {
        Pattern::Plain { anchor: Anchor::Start, body, .. } => {
            let body = body.to_ascii_lowercase();
            body.starts_with("ws://") || body.starts_with("wss://")
        }
        _ => false,
    }
}
```

`by_scheme` gives the rules one expression and one type list become: as
they are, but for an expression a plain pattern's address starts with in
"any address" (D125, above): the pattern's own "any address", or a
`$to=` site's address after it ("The request's host: `$to=`"). Its
scheme is for a WebSocket `^wss?://`, and for the other types
`^https?://`, as written. A regular expression's scheme is its own. A list with `websocket`
and other types is two, the WebSockets apart; no type list (every type) is
two too, the other types being every type but WebSockets. That is the list
of a filter for every type but WebSockets (`$~websocket`, "Types"), which
has no `popup`, and, for an exception naming documents (`undoes_pages`),
`popup` too: a rule with no type was for pop-ups as well, and such an
exception's rule for the page and pop-ups (`pages_or_rest`, group 6) must
keep them, or it would no longer undo the pop-up blocks of its pages
(`@@*$all,third-party,domain=a.example`, which has no rule for every load
of its pages). For a block, and for any other exception, `popup` stays
out, as before the split: a block's pop-ups are spared after the blocks
anyway, and with `popup` in its list a block would go with the pop-up
blocks (group 5) and an exception after the `$important` blocks (group
6).

```rust
type ByScheme = Vec<(String, Option<BTreeSet<ResourceType>>)>;

fn by_scheme(f: &RequestFilter, url_filter: &str, types: &Option<BTreeSet<ResourceType>>, parties: Option<LoadType>) -> Result<ByScheme, Unconvertible> {
    let whole = vec![(url_filter.to_string(), types.clone())];
    let Some(after) = url_filter.strip_prefix(ANY_ADDRESS).filter(|_| matches!(f.pattern, Pattern::Plain { .. })) else {
        return Ok(whole);
    };
    let websocket = BTreeSet::from([ResourceType::Websocket]);
    let rest = match types {
        None => {
            let every_but = RequestFilter { named: Types::default(), negated: Types::WEBSOCKET, all: false, ..f.clone() };
            let mut rest = rule_types(&every_but, parties)?.into_iter().next().and_then(|(t, _)| t);
            if undoes_pages(f) {
                rest.get_or_insert_with(BTreeSet::new).insert(ResourceType::Popup);
            }
            rest
        }
        Some(t) if t.contains(&ResourceType::Websocket) => Some(t.iter().filter(|t| **t != ResourceType::Websocket).cloned().collect::<BTreeSet<_>>()),
        Some(_) => return Ok(whole),
    };
    let mut out = vec![];
    if let Some(rest) = rest.filter(|r| !r.is_empty()) {
        out.push((url_filter.to_string(), Some(rest)));
    }
    out.push((format!("{ANY_WEBSOCKET}{after}"), Some(websocket)));
    Ok(out)
}
```

### Pages

A block is for the page itself when it names `$document` and no other type
but `$popup` or frames (D156; `$document,popup`, seven of EasyList's
scam-site filters, is the page and a pop-up to it, one rule for both). One
with other types too is its page block and the rest (`page_and_rest`):
the page block's rules go with the page blocks, the rest's with the other
blocks (`convert`).

```rust
fn page_and_rest(f: &RequestFilter) -> Result<Vec<Rule>, Unconvertible> {
    let page = RequestFilter { named: f.named.without(f.named.without(Types::DOCUMENT).without(Types::POPUP).without(Types::SUBDOCUMENT)), ..f.clone() };
    let rest = RequestFilter { named: f.named.without(Types::DOCUMENT).without(Types::SUBDOCUMENT), ..f.clone() };
    let mut rules = request_rules(&rest)?;
    rules.extend(request_rules(&page)?);
    Ok(rules)
}
```

```rust
fn is_page_block(f: &RequestFilter) -> bool {
    !f.exception && f.named.has(Types::DOCUMENT) && f.named.without(Types::DOCUMENT).without(Types::POPUP).without(Types::SUBDOCUMENT).is_empty()
}
```

An exception naming documents (`@@...$document`, or with other types, or
`$all`) means its pages: in the list's syntax it turns off every filter
on those pages (Adblock Plus: "`$document` ... the whole page"). Its rules
are for its pages' own load, for the types it names; and so that the
blocks of what its pages load are off too, it has one more rule, for every
load whose top page is one of its pages (`on_its_pages`). One naming
pop-ups (`$document,popup`) is a pop-up exception too, and goes where they
go, which is the same place.

```rust
pub fn undoes_pages(f: &RequestFilter) -> bool {
    f.exception && !f.generichide && !f.elemhide && (f.named.has(Types::DOCUMENT) || f.all)
}
```

`on_its_pages` writes the rule for every load of the filter's pages: an
`ignore-previous-rules` for any address (`.*`), with the pages as a
condition on the top page's address.

- `||host^`, a host and nothing after it, names the host's pages: the host
  as the top page's host ("Site names and the top page"), so
  `host.evil.example` isn't one of them.
- Any other pattern is its own expression, read against the top page's
  address, and so is no pattern at all (every page).
- With no pattern, the sites (`@@$document,domain=x`) are the pages.
- A pattern with sites can't be one condition on the top page (WebKit takes
  one per trigger), nor can `$to=` (about the request, not the page) or
  `$match-case` (WebKit's top-page conditions ignore case unless a rule
  sets `top-url-filter-is-case-sensitive`, which ours doesn't write:
  probed with WebKitGTK 2.52.6 in T24's review round 2, an `if-top-url` of
  `TOP\.HTML` matched the page `/top.html`, and with that key it didn't).
  Those have no such rule, with that reason (`OwnLoad`), and keep only
  their rules for their pages' own load; so does `||^`, whose empty host
  names no site.
- The party: a page exception with `$third-party` is for its pages loaded
  as third-party frames (its own rule's `load-type`), and WebKit's
  top-page condition can't say that, since the top page itself is always
  first-party (probed with WebKitGTK 2.52.6 in T24's review round 2: a
  `document` block with `load-type` `third-party` left a page the user
  opened alone, and one with `first-party` blocked it). Written
  without the party, the rule would undo every block on a direct visit to
  those pages, so it has none (`OwnLoad::ThirdParty`) and keeps only its
  rules for its pages' own load. With `$~third-party` (`$1p`) every top
  page on its site is one, so the rule is the same as with no party.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum OwnLoad {
    ToOrCase,
    ThirdParty,
    SitesAndPattern,
    Unwritable(Unconvertible),
}

pub fn on_its_pages(f: &RequestFilter) -> Result<Rule, OwnLoad> {
    if f.to.is_some() || f.match_case {
        return Err(OwnLoad::ToOrCase);
    }
    if f.parties == THIRD_PARTY {
        return Err(OwnLoad::ThirdParty);
    }
    let no_pattern = matches!(&f.pattern, Pattern::Plain { anchor, body, .. } if body.is_empty() && *anchor != Anchor::Host);
    let mut trigger = Trigger { url_filter: ".*".into(), ..Trigger::default() };
    if f.domains.is_some() {
        if !no_pattern {
            return Err(OwnLoad::SitesAndPattern);
        }
        let sites = filter_sites(f).map_err(OwnLoad::Unwritable)?;
        trigger.if_top_url = sites.if_top;
        trigger.unless_top_url = sites.unless_top;
    } else if let Some(host) = only_a_host(f) {
        let host = host.map_err(OwnLoad::Unwritable)?;
        trigger.if_top_url = top_sites(&Some(vec![host]), true, &[]).map_err(OwnLoad::Unwritable)?;
        if trigger.if_top_url.is_none() {
            return Err(OwnLoad::Unwritable(Unconvertible::SiteNotHost));
        }
    } else {
        trigger.if_top_url = Some(expressions(f).map_err(OwnLoad::Unwritable)?);
    }
    Ok(Rule { trigger, action: Action { kind: ActionKind::IgnorePreviousRules, selector: None } })
}
```

The host of a pattern that is `||host^` and nothing more (a right anchor
after it adds nothing), lowercased and as punycode; `None` for any other.

```rust
fn only_a_host(f: &RequestFilter) -> Option<Result<String, Unconvertible>> {
    let Pattern::Plain { anchor: Anchor::Host, body, .. } = &f.pattern else { return None };
    let host = body.strip_suffix('^')?;
    if host.chars().any(|c| !is_host_char(c)) {
        return None;
    }
    Some(match host.is_empty() {
        true => Err(Unconvertible::SiteNotHost),
        false => normal_name(host).ok_or(Unconvertible::HostNotIdna),
    })
}
```

The page exception's rule for its page's own load, in the hiding list,
is for documents only: there it undoes the hiding of its pages, and a
script exception (`@@||b.example^$document,script`) would undo the hiding
of every page that loads a script from b.example.

```rust
pub fn document_only(rule: &Rule) -> Option<Rule> {
    let has_document = rule.trigger.resource_type.as_ref().is_none_or(|t| t.contains(&ResourceType::Document));
    has_document.then(|| {
        let mut rule = rule.clone();
        rule.trigger.resource_type = Some(BTreeSet::from([ResourceType::Document]));
        rule
    })
}
```

### A page's hiding switched off

`@@||site^$generichide` (`$ghide`) means: on that site's pages, the
generic hiding filters (`##sel`, `~x##sel`) don't apply, and the site's own
ones still do (Adblock Plus's and uBlock Origin's meaning). It is written
in the hiding list only (see "Converting lists"): its rule for every load
of its pages (`on_its_pages`), after the generic hiding and before the
site's own. With a pattern and sites, which can't be one condition, it is
an exception for the site's own page loads (`top-frame` documents), which
holds only until the page loads something: WebKit judges each load on its
own. A non-exception `$generichide` means nothing, and
one with a type isn't the syntax's: both are refused.

```rust
fn generichide_rules(f: &RequestFilter) -> Result<Vec<Rule>, Unconvertible> {
    if !f.exception {
        return Err(Unconvertible::GenerichideBlock);
    }
    if f.all || !f.named.is_empty() || !f.negated.is_empty() {
        return Err(Unconvertible::GenerichideWithType);
    }
    match on_its_pages(f) {
        Ok(rule) => Ok(vec![rule]),
        Err(OwnLoad::SitesAndPattern) => {
            let sites = filter_sites(f)?;
            Ok(expressions(f)?
                .into_iter()
                .map(|url_filter| Rule {
                    trigger: Trigger {
                        url_filter,
                        if_top_url: sites.if_top.clone(),
                        unless_top_url: sites.unless_top.clone(),
                        resource_type: Some(BTreeSet::from([ResourceType::Document])),
                        load_context: Some(vec![LoadContext::TopFrame]),
                        ..Trigger::default()
                    },
                    action: Action { kind: ActionKind::IgnorePreviousRules, selector: None },
                })
                .collect())
        }
        Err(OwnLoad::ToOrCase) => Err(Unconvertible::ToOrCaseOnPages),
        Err(OwnLoad::ThirdParty) => Err(Unconvertible::ThirdPartyPages),
        Err(OwnLoad::Unwritable(e)) => Err(e),
    }
}
```

`@@||site^$elemhide` (`$ehide`) turns off all hiding on the site's pages.
It is a page exception (`@@||site^$document`) in the hiding list only, in
its place there (group 4): its rule for its pages' own load, for
documents, and its rule for every load of its pages where that can be
written ("Pages"). It undoes no block, since it is in no list with blocks
(D163). As for `$generichide`, a non-exception means nothing and one with a
type isn't the syntax's. Its rule for its pages' own load is the filter's
own rule, with no type, for documents only (`document_only`).

```rust
fn elemhide_rules(f: &RequestFilter) -> Result<Vec<Rule>, Unconvertible> {
    if !f.exception {
        return Err(Unconvertible::GenerichideBlock);
    }
    if f.all || !f.named.is_empty() || !f.negated.is_empty() {
        return Err(Unconvertible::GenerichideWithType);
    }
    let page = RequestFilter { elemhide: false, ..f.clone() };
    let mut rules: Vec<Rule> = request_rules(&page)?.iter().filter_map(document_only).collect();
    rules.extend(on_its_pages(&page).ok());
    Ok(rules)
}
```

### The address

A filter's expressions (`url-filter`): its plain pattern's, a regular
expression's branches, or, with `$to=`, one or two per site.

```rust
fn expressions(f: &RequestFilter) -> Result<Vec<String>, Unconvertible> {
    match (&f.pattern, &f.to) {
        (Pattern::Regex(re), None) => regex_expressions(re),
        (Pattern::Regex(_), Some(_)) => Err(Unconvertible::ToUnwritable),
        (Pattern::Plain { anchor, body, end }, None) => Ok(vec![plain_expression(*anchor, body, *end, f.match_case)?]),
        (Pattern::Plain { anchor, body, end }, Some(to)) => to_expressions(*anchor, body, *end, f.match_case, to),
    }
}
```

The expressions, in WebKit's subset of regular expressions:

- `||` is the start of a host or of a subdomain: any scheme, `//`
  (optional, for `about:` and the like), and labels before the host;
- `|` at the start is `^`, at the end `$`;
- `*` is `.*`;
- `^`, a separator, is any character but a letter, a digit or `_ - . %`,
  or the end of the address (Adblock Plus). One before more pattern can't
  be the end, so it is that character class (D146). One at the end, the
  most common (`||ads.example^`), is "a separator and anything, or
  nothing, to the end": `([^a-zA-Z0-9_.%-].*)?$`, the one expression
  WebKit's subset has for it without `|`, so that `||ads.example^` isn't
  `ads.example.com` or `ads.examples` (T24's tests; before, it was written
  as nothing, which matched those). After a pattern that ends at a host
  (`||` and host characters only: no `/`, `*` or `^` before the trailing
  one), the end of the address can't follow: the address WebKit's rules
  see for a host always goes on with a `/` or a `:` (a port), so that
  `^` is the plain class, `[^a-zA-Z0-9_.%-]` (`after_a_host`, below). That
  is most of the lists (`||ads.example^`), and the group with `.*` and `$`
  is what made WebKit's compile slow: today's blocking list took
  WebKitGTK 2.52.6 43 s with the group after every host, and takes 7.3 s
  with the class after a host, against 7.1 s for the old converter's list,
  which wrote the trailing `^` as nothing (T24, one compile of the whole
  list each, as the compile helper does, D137, by
  `tests/measure/compile_rules.py` on the files `tests/blocklists.sh`
  writes);
- every other character WebKit's subset gives a meaning is escaped.

A pattern is matched without regard to case unless `$match-case`, so it is
written in lowercase; a host is lowercase whatever the case, and as
punycode if it isn't ASCII, as an address carries it. Anything else not
ASCII can never match, since an address carries such characters
percent-encoded, so the filter is skipped (D119's "matches nothing").

A pattern with nothing left once its anchors, wildcards and trailing
separator are taken off matches any address (D125): WebKit refuses an
empty `url-filter`, and with it the whole rule set, so it is written as
"any address" in the schemes the requests of the rule's types use (D125
reopened, option C, the Human, 2026-11-22): `^wss?://` for the
`websocket` type, and `^https?://` for every other type. WebKit matches a
WebSocket by its `ws://` or `wss://` address (T24's review round 1,
probed; and again with the rules ours writes, "Any address for
WebSockets" in the tests), so `^https?://` alone never blocks one (EasyList's
`$websocket,domain=…` filters); and "any scheme" would take in `blob:`
loads, which WebKitGTK 2.52.6 applies rules to (probed: blob images,
scripts, fetches and frames blocked; `data:` loads never), and which the
lists don't mean. So a rule for WebSockets and other types, or for every
type, is two rules (`by_scheme`, below), the same in all but their
`url-filter` and `resource-type`. A `||` pattern that names no host is
such a pattern too: `||` alone, `||^`, `||*^`, whatever follows `||` that
doesn't begin with a host's characters. It starts as any address does,
and the rest is written after that (written with the host anchor's start,
`^[^:]+:(//)?([^/]+\.)?`, it would match `blob:` loads). With a host
after `||`, the host part is written: it says the address has that host,
in any scheme.

```rust
const HOST_START: &str = "^[^:]+:(//)?([^/]+\\.)?";
const ANY_ADDRESS: &str = "^https?://";
const ANY_WEBSOCKET: &str = "^wss?://";
const SEPARATOR: &str = "[^a-zA-Z0-9_.%-]";

fn plain_expression(anchor: Anchor, body: &str, end: bool, match_case: bool) -> Result<String, Unconvertible> {
    if body.is_empty() {
        return Ok(ANY_ADDRESS.into());
    }
    let names_no_host = anchor == Anchor::Host && split_host(body).0.is_empty();
    let text = match anchor {
        Anchor::Host => {
            let (host, rest) = split_host(body);
            let host = if host.is_empty() { String::new() } else { normal_name(host).ok_or(Unconvertible::HostNotIdna)? };
            host + &case(rest, match_case)
        }
        _ => case(body, match_case),
    };
    if !text.is_ascii() {
        return Err(Unconvertible::NotAscii);
    }
    let mut out = String::from(match anchor {
        Anchor::Host if names_no_host => ANY_ADDRESS,
        Anchor::Host => HOST_START,
        Anchor::Start => "^",
        Anchor::None => "",
    });
    if anchor == Anchor::Host && after_a_host(&text) {
        out.push_str(&translate(text.strip_suffix('^').unwrap_or(&text)));
        out.push_str(SEPARATOR);
        if end {
            out.push('$');
        }
    } else {
        out.push_str(&body_expression(&text, end));
    }
    Ok(if out.is_empty() { ANY_ADDRESS.into() } else { out })
}
```

Whether a `||` pattern is a host and its trailing separator, and nothing
more. Probed in T24 with WebKitGTK 2.52.6, a rule for the host followed
by the end, `?`, `#` or `:` (`^[a-z]+://127\.0\.0\.1([?#:].*)?$`) blocked
none of `http://127.0.0.1`, `http://127.0.0.1#x`, `http://127.0.0.1:80?x`
(the default port is dropped), `ws://127.0.0.1`, `ws://127.0.0.1?x`,
`https://127.0.0.1`, `https://127.0.0.1?x` and `https://127.0.0.1#x`,
and one for the host followed by `/` blocked each: WebKit's parsed address
puts the path's `/` after the host, as the URL standard does for every
scheme with a host (`http`, `https`, `ws`, `wss`, `ftp`, `file`). A port's
`:` is a separator too, so the class matches what follows a host either
way.

```rust
fn after_a_host(text: &str) -> bool {
    text.strip_suffix('^').is_some_and(|host| !host.is_empty() && host.chars().all(is_host_char))
}
```

`body_expression` writes what follows the left anchor: the characters,
then a trailing separator and the right anchor. A trailing separator with
nothing before it (`^$image`, `||^`) says nothing more, and is left out,
so that D125's "any address" and a bare host stay as they are.

```rust
fn body_expression(text: &str, end: bool) -> String {
    let (core, separator) = match text.strip_suffix('^') {
        Some(core) => (core, !core.is_empty()),
        None => (text, false),
    };
    let mut out = translate(core);
    match (separator, end) {
        (true, false) => out.push_str(&format!("({SEPARATOR}.*)?$")),
        (true, true) => out.push_str(&format!("({SEPARATOR})?$")),
        (false, true) => out.push('$'),
        (false, false) => (),
    }
    out
}
```

```rust
fn case(text: &str, match_case: bool) -> String {
    if match_case { text.to_string() } else { text.to_lowercase() }
}
```

The host at the start of a `||` pattern: the characters a host name can
have (letters, digits, `-`, `.` and `_`, and letters of other scripts,
which punycode writes in ASCII).

```rust
fn is_host_char(c: char) -> bool {
    c.is_alphanumeric() || matches!(c, '-' | '.' | '_')
}

fn split_host(body: &str) -> (&str, &str) {
    let at = body.find(|c: char| !is_host_char(c)).unwrap_or(body.len());
    body.split_at(at)
}
```

`translate` writes a pattern's characters as WebKit reads them.

```rust
fn translate(text: &str) -> String {
    let mut out = String::new();
    for c in text.chars() {
        match c {
            '*' => out.push_str(".*"),
            '^' => out.push_str(SEPARATOR),
            '.' | '+' | '?' | '$' | '{' | '}' | '(' | ')' | '|' | '[' | ']' | '\\' => {
                out.push('\\');
                out.push(c);
            }
            c => out.push(c),
        }
    }
    out
}
```

### The request's host: `$to=`

`$to=name` means the request is to that site: its host is the name or a
subdomain of it. A rule has one `url-filter`, so for each name the
filter's pattern is written after an address of that host: the scheme
(each type's, as for "any address", by `by_scheme`), any user part, the host, a port, then a `/`, `?` or `#` and anything before the
pattern. If the pattern starts with one of those, or with a separator,
which can then only be that character, it can also come right there. A
filter with no pattern is the host followed by one of those or by the end.
A pattern found inside the host part isn't matched, the one thing the
syntax means that this misses.

For a `||host` filter, the name is a condition on its host: if the name
covers the host, the rule is as without `$to=`; if the host covers the
name, the rule is for the name's host; otherwise that name adds nothing,
and with no name left the filter matches nothing.

A `~name` (not to that site) can't be written: WebKit's expressions have no
"not". Nor can a `|`-anchored pattern or a regular expression, whose start
is already fixed. Those are refused, as is a name that can't be a host
(D120). None of today's lists has `$to=`.

```rust
fn to_expressions(anchor: Anchor, body: &str, end: bool, match_case: bool, to: &str) -> Result<Vec<String>, Unconvertible> {
    let mut names = vec![];
    for name in to.split('|') {
        let name = match name.strip_prefix('~') {
            Some(_) => return Err(Unconvertible::ToUnwritable),
            None => normal_name(name).filter(|n| readable(n) && !n.contains('*')).ok_or(Unconvertible::ToUnwritable)?,
        };
        names.push(name);
    }
    let mut out: Vec<String> = vec![];
    match anchor {
        Anchor::Start => return Err(Unconvertible::ToUnwritable),
        Anchor::Host => {
            let (host, rest) = split_host(body);
            let host = normal_name(host).ok_or(Unconvertible::HostNotIdna)?;
            for name in &names {
                let e = if covers(name, &host) {
                    plain_expression(anchor, body, end, match_case)?
                } else if covers(&host, name) {
                    plain_expression(anchor, &format!("{name}{rest}"), end, match_case)?
                } else {
                    continue;
                };
                if !out.contains(&e) {
                    out.push(e);
                }
            }
        }
        Anchor::None => {
            let text = case(body, match_case);
            if !text.is_ascii() {
                return Err(Unconvertible::NotAscii);
            }
            for name in &names {
                let host = format!("{ANY_ADDRESS}([^/?#]*@)?{SUBDOMAINS}{}\\.?(:[0-9]*)?", escape(name));
                if text.is_empty() || text == "^" {
                    out.push(format!("{host}[/?#]"));
                    out.push(format!("{host}$"));
                    continue;
                }
                out.push(format!("{host}[/?#].*{}", body_expression(&text, end)));
                if text.starts_with(['/', '?', '#']) {
                    out.push(format!("{host}{}", body_expression(&text, end)));
                } else if let Some(after) = text.strip_prefix('^') {
                    out.push(format!("{host}[/?#]{}", body_expression(after, end)));
                }
            }
        }
    }
    if out.is_empty() {
        return Err(Unconvertible::MatchesNothing);
    }
    Ok(out)
}
```

### Full regular expressions

A filter `/regex/` is a regular expression for the address (JavaScript's,
read without regard to case). WebKit's subset has `.`, classes, groups,
`*`, `+`, `?`, and `^` and `$` at the ends; no `|`, no counted repeats and
no `\d` or `\w`. So the expression is rewritten into that subset:

- `\d`, `\w` (and `\D`, `\W`) become classes; an escaped character WebKit
  gives no meaning is written plain (`\/` is `/`); `.*?` and the like lose
  the `?`, which only changes what is captured;
- a counted repeat is its atom repeated: `x{2,4}` is `xxx?x?`, `x{2,}` is
  `xx+`;
- each `|` makes one expression per branch, every combination for several
  groups, so one filter can be several rules; a group of one branch, not
  repeated, is written in place, so a branch that ends the expression can
  end with `$` (`\.(php|j$)`).

What can't be rewritten is refused, each for its reason (`RegexError`):
lookaround, back references, word boundaries and other escapes; a repeated
group with branches; an anchor anywhere but at the start or end; a class
with a range WebKit refuses or that would mean something else (`[a-\d]`,
`[z-a]`); an empty class (`[]` matches nothing, `[^]` any character); more
than 64 expressions; and a counted repeat over 50 (the nine
`/(https?:\/\/)104\.154\..{100,}/` and the like: an unanchored pattern with
100 `.` in a row took WebKitGTK 2.52.6 over 90 s to compile, 40 took
0.03 s).

```rust
fn regex_expressions(re: &str) -> Result<Vec<String>, Unconvertible> {
    let chars: Vec<char> = re.chars().collect();
    let mut p = ReParser { s: &chars, i: 0 };
    let branches = p.branches()?;
    if p.i != chars.len() {
        return Err(Unconvertible::Regex(RegexError::Unbalanced));
    }
    let mut out: Vec<String> = vec![];
    for e in expand_branches(&branches)? {
        let text = finish_anchors(&e)?;
        if !out.contains(&text) {
            out.push(text);
        }
    }
    Ok(out)
}
```

The expression is read into this shape: a unit of text (a character, an
escape, a class or `.`, already as WebKit writes it), a group of branches,
a repeat, or an anchor.

```rust
#[derive(Debug, Clone)]
enum Re {
    Unit(String),
    Group(Vec<Vec<Re>>),
    Repeat(Box<Re>, u32, Option<u32>),
    Start,
    End,
}

struct ReParser<'a> {
    s: &'a [char],
    i: usize,
}
```

The reasons a regular expression can't be rewritten.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RegexError {
    Lookaround,
    Escape,
    Unbalanced,
    BadRepeat,
    LongRepeat,
    RepeatedBranches,
    Anchor,
    BadClass,
    NotAscii,
    Empty,
    TooMany,
}
```

The reader, one level at a time: branches until a `)` or the end; each
branch a run of atoms, each perhaps repeated.

```rust
const MAX_REPEAT: u32 = 50;

impl ReParser<'_> {
    fn peek(&self) -> Option<char> {
        self.s.get(self.i).copied()
    }

    fn next(&mut self) -> Result<char, RegexError> {
        let c = self.peek().ok_or(RegexError::Unbalanced)?;
        self.i += 1;
        Ok(c)
    }

    fn branches(&mut self) -> Result<Vec<Vec<Re>>, RegexError> {
        let mut branches = vec![vec![]];
        while let Some(c) = self.peek() {
            match c {
                ')' => break,
                '|' => {
                    self.i += 1;
                    branches.push(vec![]);
                }
                _ => {
                    let atom = self.atom()?;
                    let atom = self.repeat(atom)?;
                    if let Some(branch) = branches.last_mut() {
                        branch.push(atom);
                    }
                }
            }
        }
        Ok(branches)
    }

    fn atom(&mut self) -> Result<Re, RegexError> {
        Ok(match self.next()? {
            '(' => {
                if self.peek() == Some('?') {
                    self.i += 1;
                    if self.next()? != ':' {
                        return Err(RegexError::Lookaround);
                    }
                }
                let inner = self.branches()?;
                if self.next()? != ')' {
                    return Err(RegexError::Unbalanced);
                }
                Re::Group(inner)
            }
            '[' => Re::Unit(self.class()?),
            '\\' => Re::Unit(self.escape()?),
            '.' => Re::Unit(".".into()),
            '^' => Re::Start,
            '$' => Re::End,
            '*' | '+' | '?' | '{' => return Err(RegexError::BadRepeat),
            c @ (']' | '}') => Re::Unit(format!("\\{c}")),
            c if !c.is_ascii() => return Err(RegexError::NotAscii),
            c => Re::Unit(c.to_string()),
        })
    }
}
```

A repeat after an atom: `*`, `+`, `?` or a count, with a `?` after it (lazy)
dropped. An anchor can't be repeated.

```rust
impl ReParser<'_> {
    fn repeat(&mut self, atom: Re) -> Result<Re, RegexError> {
        let (min, max) = match self.peek() {
            Some('*') => (0, None),
            Some('+') => (1, None),
            Some('?') => (0, Some(1)),
            Some('{') => {
                self.i += 1;
                let min = self.number()?;
                let max = match self.next()? {
                    '}' => Some(min),
                    ',' if self.peek() == Some('}') => None,
                    ',' => Some(self.number()?),
                    _ => return Err(RegexError::BadRepeat),
                };
                if self.s.get(self.i - 1) != Some(&'}') && self.next()? != '}' {
                    return Err(RegexError::BadRepeat);
                }
                if max.is_some_and(|m| m < min) {
                    return Err(RegexError::BadRepeat);
                }
                if min > MAX_REPEAT || max.is_some_and(|m| m > MAX_REPEAT) {
                    return Err(RegexError::LongRepeat);
                }
                self.i -= 1;
                (min, max)
            }
            _ => return Ok(atom),
        };
        self.i += 1;
        if self.peek() == Some('?') {
            self.i += 1;
        }
        if matches!(atom, Re::Start | Re::End) {
            return Err(RegexError::Anchor);
        }
        Ok(Re::Repeat(Box::new(atom), min, max))
    }

    fn number(&mut self) -> Result<u32, RegexError> {
        let start = self.i;
        while self.peek().is_some_and(|c| c.is_ascii_digit()) {
            self.i += 1;
        }
        let digits: String = self.s.get(start..self.i).unwrap_or_default().iter().collect();
        digits.parse().map_err(|_| RegexError::BadRepeat)
    }
}
```

An escape outside a class. `\d`, `\w` and their negations become classes;
an escaped letter or digit is something WebKit has no form for (a word
boundary, a back reference, `\s`), refused; any other escaped character is
itself, escaped where WebKit gives it a meaning.

```rust
const WEBKIT_SPECIAL: &str = ".*+?^$()[]{}|\\";

impl ReParser<'_> {
    fn escape(&mut self) -> Result<String, RegexError> {
        Ok(match self.next()? {
            'd' => "[0-9]".into(),
            'D' => "[^0-9]".into(),
            'w' => "[a-zA-Z0-9_]".into(),
            'W' => "[^a-zA-Z0-9_]".into(),
            c if c.is_ascii_alphanumeric() || !c.is_ascii() => return Err(RegexError::Escape),
            c if WEBKIT_SPECIAL.contains(c) => format!("\\{c}"),
            c => c.to_string(),
        })
    }
}
```

A class, `[...]` or `[^...]`. Its items are characters, ranges of two
characters, and `\d` and `\w` written out; `\D` and `\W` can't be written
inside a class. A `-` that isn't a range is written escaped unless it
ends the class or starts it, where it can only be itself.

```rust
enum ClassItem {
    Char(char),
    Set(&'static str),
}

impl ReParser<'_> {
    fn class(&mut self) -> Result<String, RegexError> {
        let mut out = String::from("[");
        if self.peek() == Some('^') {
            self.i += 1;
            out.push('^');
        }
        if self.peek() == Some(']') {
            return Err(RegexError::BadClass);
        }
        let first = out.len();
        loop {
            let c = self.next()?;
            if c == ']' {
                break;
            }
            let item = self.class_item(c)?;
            let range = self.peek() == Some('-') && self.s.get(self.i + 1).is_some_and(|&n| n != ']');
            match (item, range) {
                (ClassItem::Char(lo), true) => {
                    self.i += 1;
                    let next = self.next()?;
                    let ClassItem::Char(hi) = self.class_item(next)? else { return Err(RegexError::BadClass) };
                    if hi < lo {
                        return Err(RegexError::BadClass);
                    }
                    push_class_char(&mut out, lo, false);
                    out.push('-');
                    push_class_char(&mut out, hi, false);
                }
                (ClassItem::Set(_), true) => return Err(RegexError::BadClass),
                (ClassItem::Set(set), false) => out.push_str(set),
                (ClassItem::Char(c), false) => {
                    let edge = out.len() == first || self.peek() == Some(']');
                    push_class_char(&mut out, c, edge);
                }
            }
        }
        out.push(']');
        Ok(out)
    }

    fn class_item(&mut self, c: char) -> Result<ClassItem, RegexError> {
        if !c.is_ascii() {
            return Err(RegexError::NotAscii);
        }
        if c != '\\' {
            return Ok(ClassItem::Char(c));
        }
        Ok(match self.next()? {
            'd' => ClassItem::Set("0-9"),
            'w' => ClassItem::Set("a-zA-Z0-9_"),
            e if e.is_ascii_alphanumeric() || !e.is_ascii() => return Err(RegexError::Escape),
            e => ClassItem::Char(e),
        })
    }
}

fn push_class_char(out: &mut String, c: char, edge: bool) {
    if matches!(c, ']' | '\\' | '[' | '^') || (c == '-' && !edge) {
        out.push('\\');
    }
    out.push(c);
}
```

The expressions a reading stands for: each branch, and in each branch
every combination of its groups' branches. The anchors are carried as two
control characters until the end, where each must be at its end of the
expression (`finish_anchors`).

```rust
const MAX_EXPRESSIONS: usize = 64;
const START_MARK: char = '\u{1}';
const END_MARK: char = '\u{2}';

fn expand_branches(branches: &[Vec<Re>]) -> Result<Vec<String>, RegexError> {
    let mut out = vec![];
    for branch in branches {
        for e in expand_sequence(branch)? {
            if !out.contains(&e) {
                out.push(e);
            }
        }
    }
    if out.len() > MAX_EXPRESSIONS {
        return Err(RegexError::TooMany);
    }
    Ok(out)
}

fn expand_sequence(seq: &[Re]) -> Result<Vec<String>, RegexError> {
    let mut out = vec![String::new()];
    for node in seq {
        let parts = expand(node)?;
        let mut next = vec![];
        for head in &out {
            for part in &parts {
                next.push(format!("{head}{part}"));
            }
        }
        if next.len() > MAX_EXPRESSIONS {
            return Err(RegexError::TooMany);
        }
        out = next;
    }
    Ok(out)
}
```

One node's expressions. A repeat is of one expression: a group with
branches can't be repeated, since each repetition could take another
branch. Its atom is written as many times as it must appear, then once
more with `?` for each it may (or with `+` or `*` for no upper bound), in
parentheses where it is more than one unit.

```rust
fn expand(node: &Re) -> Result<Vec<String>, RegexError> {
    Ok(match node {
        Re::Unit(text) => vec![text.clone()],
        Re::Start => vec![START_MARK.to_string()],
        Re::End => vec![END_MARK.to_string()],
        Re::Group(branches) => expand_branches(branches)?,
        Re::Repeat(atom, min, max) => {
            let inner = expand(atom)?;
            let [x] = inner.as_slice() else { return Err(RegexError::RepeatedBranches) };
            if x.contains([START_MARK, END_MARK]) {
                return Err(RegexError::Anchor);
            }
            let quantified = if is_unit(atom) { x.clone() } else { format!("({x})") };
            let mut out = x.repeat(*min as usize);
            match max {
                Some(m) => out.push_str(&format!("{quantified}?").repeat((m - min) as usize)),
                None if *min == 0 => out.push_str(&format!("{quantified}*")),
                None => {
                    out = x.repeat(*min as usize - 1);
                    out.push_str(&format!("{quantified}+"));
                }
            }
            vec![out]
        }
    })
}

fn is_unit(node: &Re) -> bool {
    match node {
        Re::Unit(_) => true,
        Re::Group(branches) => matches!(branches.as_slice(), [branch] if matches!(branch.as_slice(), [only] if is_unit(only))),
        _ => false,
    }
}
```

The anchors, back as `^` and `$`, each only where it can be.

```rust
fn finish_anchors(e: &str) -> Result<String, RegexError> {
    let body = e.strip_prefix(START_MARK);
    let (start, body) = match body {
        Some(b) => ("^", b),
        None => ("", e),
    };
    let (body, end) = match body.strip_suffix(END_MARK) {
        Some(b) => (b, "$"),
        None => (body, ""),
    };
    if body.contains([START_MARK, END_MARK]) {
        return Err(RegexError::Anchor);
    }
    if body.is_empty() {
        return Err(RegexError::Empty);
    }
    Ok(format!("{start}{body}{end}"))
}
```

### A filter's sites

`$domain=` names the pages a filter is on (`a.com`), or isn't (`~a.com`),
separated by `|`. Each is read as a site name ("Site names and the top
page"): lowercased, and as punycode.

- A name that is a regular expression (`/re/`) is dropped: WebKit's site
  conditions could take one only as an expression over the whole address,
  and none of today's lists has one beside a name.
- An "only on" name WebKit can't read refuses the filter (D120): dropping
  it would widen the filter. An exception name it can't read is dropped
  (D134): it can't be a real host, so it excepts nothing.
- An empty name, or one with a `*` that isn't an entity's `name.*`, can't
  be a host: as an "only on" name it is dropped, and a filter left with
  none is refused, since it is on no page (Q46: WebKit's old reading matched
  nothing for it); as an exception, an empty one is dropped, and one with a
  `*` refuses the filter, since what it excepts can't be written.
- A filter whose names were all regular expressions, or regular
  expressions and names dropped, has nothing usable, and is refused: it
  would otherwise be for every page.
- Names of both kinds (`$domain=a.com|~b.a.com`: on a.com but not on its
  b subdomain) can't be two conditions, since WebKit takes one per
  trigger, but they can be one: the names as written, less what the
  exceptions take out of them, label by label ("A site with exceptions
  under it"; the Agent's ruling for T24). An exception that isn't under a
  name as written takes nothing out of it, and is dropped; one that covers
  a name drops that name, and a filter left with none is on no page, and
  matches nothing (D119). Only an exception under an entity (`google.*`)
  can't be written, and refuses the filter. None of today's lists has
  both kinds.

```rust
#[derive(Debug, Clone, Default, PartialEq, Eq)]
struct Sites {
    if_top: Option<Vec<String>>,
    unless_top: Option<Vec<String>>,
}

fn filter_sites(f: &RequestFilter) -> Result<Sites, Unconvertible> {
    let Some(domains) = &f.domains else { return Ok(Sites::default()) };
    let names = domains.split('|').map(|n| match n.strip_prefix('~') {
        Some(n) => (true, n),
        None => (false, n),
    });
    let (only, except) = read_sites(names, true)?;
    site_condition(only, except)?.ok_or(Unconvertible::MatchesNothing)
}
```

`site_condition` makes the one condition of a filter's names as written
and its exceptions, or none (`None`) where the exceptions leave no page.

```rust
fn site_condition(mut only: Vec<String>, except: Vec<String>) -> Result<Option<Sites>, Unconvertible> {
    if only.is_empty() {
        return Ok(Some(Sites { if_top: None, unless_top: top_sites(&Some(except), false, &[])? }));
    }
    only.retain(|n| !except.iter().any(|e| covers(e, n)));
    if only.is_empty() {
        return Ok(None);
    }
    let mut under = vec![];
    for e in &except {
        for n in only.iter().filter(|n| *n != e && covers(n, e)) {
            if n.ends_with(".*") {
                return Err(Unconvertible::BothKindsOfSites);
            }
            under.push(e.clone());
        }
    }
    Ok(Some(Sites { if_top: top_sites(&Some(only), true, &under)?, unless_top: None }))
}
```

`read_sites` reads a filter's names, `true` for an exception, into its
"only on" names and its exceptions, as the rules above say. A name is
written as `top_sites` reads it: a host, or an entity as `name.*`. For a
network filter an empty "only on" name counts as one written
(`$domain=` names nothing); a hiding filter's empty sites are no sites
(`,##.ad` is generic), as the syntax writes them.

```rust
fn read_sites<'a>(names: impl Iterator<Item = (bool, &'a str)>, empty_is_a_name: bool) -> Result<(Vec<String>, Vec<String>), Unconvertible> {
    let (mut only, mut except) = (vec![], vec![]);
    let (mut only_written, mut regex_dropped) = (false, false);
    for (negated, name) in names {
        if name.starts_with('/') {
            regex_dropped = true;
            continue;
        }
        if name.is_empty() {
            only_written |= !negated && empty_is_a_name;
            continue;
        }
        only_written |= !negated;
        let (base, entity) = match name.strip_suffix(".*") {
            Some(base) if !base.is_empty() && !base.contains('*') => (base, true),
            _ => (name, false),
        };
        if base.contains('*') {
            if negated {
                return Err(Unconvertible::SiteNotHost);
            }
            continue;
        }
        let normal = normal_name(base).filter(|n| readable(n));
        let written = match (normal, negated) {
            (Some(n), _) => if entity { format!("{n}.*") } else { n },
            (None, true) => continue,
            (None, false) => return Err(Unconvertible::SiteUnreadable),
        };
        if negated { except.push(written) } else { only.push(written) }
    }
    if regex_dropped && only.is_empty() && except.is_empty() {
        return Err(Unconvertible::NoUsableSites);
    }
    if only_written && only.is_empty() {
        return Err(Unconvertible::SiteNotHost);
    }
    Ok((only, except))
}
```

## Element hiding

An element hiding filter is the sites it is on, a marker, and a CSS
selector: `news.example,~blog.news.example##.ad`. `##` hides; `#@#` is an
exception, on its sites, to the hiding of the same selector; `#?#` and
`#@?#` are the same for Adblock Plus's extended selectors. One WebKit's
CSS reads (`:has()`) is element hiding as `##` is; the procedural ones,
which the list engines run as scripts (`:has-text()`, `:-abp-has()`,
`:xpath()` and the like), WebKit's CSS can't parse, and they are skipped,
with that reason (the Agent's ruling for T24; before, they were given to
WebKit, which left each out of the compiled list itself).

```rust
#[derive(Debug, Clone)]
pub struct HidingFilter {
    pub sites: Vec<(bool, String)>,
    pub unhide: bool,
    pub selector: String,
}
```

Refused, each for its reason (`HidingFilterError`):

- **What isn't hiding**: a scriptlet (`##+js(...)`), a style or a change to
  an element (`:style()`, `:remove()`, `:remove-attr()`,
  `:remove-class()`, a `{...}` declaration, and the markers `#$#`, `#%#`
  and their exceptions, AdGuard's styles and scripts), and HTML filtering
  (`##^`). WebKit's only page action is hiding (`css-display-none`), and
  D102 rejected running scripts in pages.
- **A procedural selector** (above): the pseudo-classes of Adblock
  Plus's and uBlock Origin's extended syntax, which no CSS engine has.
- **Modifiers before the sites** (`[$domain=...]##`, uBlock Origin's and
  AdGuard's): not Adblock Plus's syntax, and none in today's lists.
- **`~site#@#`**: an exception except on a site, a double negation the
  syntax doesn't have; and **`#@#` with no sites**: an exception
  everywhere, which would undo its selector's hiding on every page, what
  the list says by leaving the hiding filter out; no filter in today's
  lists uses it.
- **An empty selector**, which hides nothing.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum HidingFilterError {
    UnsupportedMarker,
    Scriptlet,
    Action,
    HtmlFiltering,
    Procedural,
    Modifiers,
    NegatedException,
    ExceptionEverywhere,
    EmptySelector,
}

impl HidingFilter {
    pub fn parse(line: &str) -> Result<HidingFilter, HidingFilterError> {
        let sharp = line.find('#').ok_or(HidingFilterError::UnsupportedMarker)?;
        let (sites, after) = line.split_at(sharp);
        let (unhide, selector) = if let Some(s) = after.strip_prefix("##") {
            (false, s)
        } else if let Some(s) = after.strip_prefix("#@#") {
            (true, s)
        } else if let Some(s) = after.strip_prefix("#?#") {
            (false, s)
        } else if let Some(s) = after.strip_prefix("#@?#") {
            (true, s)
        } else {
            return Err(HidingFilterError::UnsupportedMarker);
        };
        let selector = selector.trim();
        if selector.is_empty() {
            return Err(HidingFilterError::EmptySelector);
        }
        if selector.starts_with("+js(") {
            return Err(HidingFilterError::Scriptlet);
        }
        if selector.starts_with('^') {
            return Err(HidingFilterError::HtmlFiltering);
        }
        if selector.ends_with('}') || [":style(", ":remove()", ":remove-attr(", ":remove-class("].iter().any(|a| selector.contains(a)) {
            return Err(HidingFilterError::Action);
        }
        if PROCEDURAL.iter().any(|p| selector.contains(p)) {
            return Err(HidingFilterError::Procedural);
        }
        if sites.starts_with('[') {
            return Err(HidingFilterError::Modifiers);
        }
        let sites: Vec<(bool, String)> = sites
            .split(',')
            .map(|s| match s.strip_prefix('~') {
                Some(n) => (true, n.to_string()),
                None => (false, s.to_string()),
            })
            .collect();
        let named = sites.iter().any(|(_, n)| !n.is_empty());
        if unhide && sites.iter().any(|(negated, _)| *negated) {
            return Err(HidingFilterError::NegatedException);
        }
        if unhide && !named {
            return Err(HidingFilterError::ExceptionEverywhere);
        }
        Ok(HidingFilter { sites, unhide, selector: selector.to_string() })
    }
}
```

The procedural pseudo-classes: Adblock Plus's (`:-abp-has()`,
`:-abp-contains()`, `:-abp-properties()`, `:xpath()`), uBlock Origin's
(`:has-text()`, `:matches-css()` and its `-before` and `-after`,
`:matches-attr()`, `:matches-path()`, `:matches-prop()`,
`:min-text-length()`, `:upward()`, `:watch-attr()`, `:others()`,
`:shadow()`, `:remove()`, `:style()`), and AdGuard's (`:contains()`,
`:if()`, `:if-not()`, `:nth-ancestor()`).

```rust
const PROCEDURAL: &[&str] = &[
    ":-abp-has(", ":-abp-contains(", ":-abp-properties(", ":xpath(", ":has-text(", ":matches-css(", ":matches-css-before(",
    ":matches-css-after(", ":matches-attr(", ":matches-path(", ":matches-prop(", ":min-text-length(", ":upward(", ":watch-attr(",
    ":others(", ":shadow(", ":contains(", ":if(", ":if-not(", ":nth-ancestor(",
];
```

A selector with characters that aren't ASCII (`.广告`) is written with CSS
escapes (`.\5e7f \544a `: a backslash, the character's number in hex,
and a space that ends it), since WebKit's rules are ASCII, and CSS reads
the escape as the character (the converter audit's H6 probe hid
`class="广告"` with it; the Agent's ruling for T24).

```rust
fn css_ascii(selector: &str) -> String {
    let mut out = String::new();
    for c in selector.chars() {
        if c.is_ascii() {
            out.push(c);
        } else {
            out.push_str(&format!("\\{:x} ", c as u32));
        }
    }
    out
}
```

### Hiding, and the exceptions that undo it

`sites#@#selector` means: on those sites, and their subdomains, don't hide
what the hiding filters of that selector hide. It has no rule of its own:
it takes its sites out of the hiding filters of the same selector, from
any list given and in any order, a selector being the same if it is
written the same. `hiding_exceptions` gathers, for each selector, the
sites its exceptions name, in the order first named; a name that can't be
a host (D120's, or one IDNA refuses) excepts nothing, and a regular
expression (AdGuard's `/re/`) is left out.

```rust
pub fn hiding_exceptions(filters: &[HidingFilter]) -> HashMap<&str, Vec<String>> {
    let mut out: HashMap<&str, Vec<String>> = HashMap::new();
    for f in filters.iter().filter(|f| f.unhide) {
        let names = out.entry(f.selector.as_str()).or_default();
        for (_, name) in &f.sites {
            let (base, entity) = match name.strip_suffix(".*") {
                Some(base) => (base, true),
                None => (name.as_str(), false),
            };
            if base.is_empty() || base.starts_with('/') || base.contains('*') {
                continue;
            }
            let Some(n) = normal_name(base).filter(|n| readable(n)) else { continue };
            let n = if entity { format!("{n}.*") } else { n };
            if !names.contains(&n) {
                names.push(n);
            }
        }
    }
    out
}
```

`hiding_rule` writes a hiding filter's rule, with the exceptions of its
selector (`excepted`) taken out, or no rule if they leave it on no site.
Its sites are read as a network filter's are ("A filter's sites"), and
written as conditions on the top page's host: a hiding filter's sites
are the page it hides on, and a site includes its subdomains, as Adblock
Plus's guide says. With the exceptions:

- a filter without names as written (generic, or only `~` names) gets them
  as exceptions beside its own, as `unless-top-url`;
- of a filter's names as written, one an exception covers (the name, or a
  subdomain of it) is dropped, and a filter left with none hides nowhere;
- a name with an exception under it (`yahoo.com##.ads` with
  `gemini.yahoo.com#@#.ads`, EasyList's one such pair) is written as the
  hosts it still covers ("Site names and the top page").

The filter's own `~` names beside names as written
(`a.example,~b.a.example##.ad`) are exceptions of the same kind, and taken
out the same way ("A filter's sites", `site_condition`).

An entity exception (`google.*#@#.ad`, none today) covers a name that is
the same entity, or a host with the entity's name as one of its labels and
more after it, as the entity's expressions do.

```rust
pub fn hiding_rule(f: &HidingFilter, excepted: &[String]) -> Result<Option<Rule>, Unconvertible> {
    let names = f.sites.iter().map(|(negated, name)| (*negated, name.as_str()));
    let (only, mut except) = read_sites(names, false)?;
    for e in excepted {
        if !except.contains(e) {
            except.push(e.clone());
        }
    }
    let Some(sites) = site_condition(only, except)? else { return Ok(None) };
    let trigger = Trigger { url_filter: ".*".into(), if_top_url: sites.if_top, unless_top_url: sites.unless_top, ..Trigger::default() };
    Ok(Some(Rule { trigger, action: Action { kind: ActionKind::CssDisplayNone, selector: Some(css_ascii(&f.selector)) } }))
}
```

## Site names and the top page

A site name is lowercased, and written as punycode where it isn't ASCII or
already has a punycode label (`xn--`), which IDNA must be able to read: a
name IDNA refuses (`a\u{FFFD}.com`, `xn--zz.example`) can't be a host, and
is treated as one WebKit can't read.

```rust
fn normal_name(name: &str) -> Option<String> {
    let lower = name.to_lowercase();
    let punycode = !lower.is_ascii() || lower.split('.').any(|label| label.starts_with("xn--"));
    let ascii = if punycode { idna::domain_to_ascii(&lower).ok()? } else { lower };
    ascii.is_ascii().then_some(ascii)
}
```

Names WebKit can't read (D120, D134): empty, or with a `^`, `|`, `(`, `)`,
`+` or `[`. WebKitGTK 2.52.6 read a name as part of a regular expression
of its own (`ContentExtensionParser.cpp`, `getDomainList`), escaping some
characters and not those, so one such line made it refuse the whole set.
This converter writes its own expressions, which escape every one of them,
and D120 and D134 stand all the same: none of these can be a real host.

```rust
fn readable(name: &str) -> bool {
    !name.is_empty() && !name.contains(['^', '|', '(', ')', '+', '['])
}
```

Whether `outer` covers `inner`: the same host, or a subdomain of it; or, for
an entity `name.*`, a host with `name` as a label and at least one label
after it.

```rust
fn covers(outer: &str, inner: &str) -> bool {
    if let Some(base) = outer.strip_suffix(".*") {
        let inner = inner.strip_suffix(".*").map_or(inner.to_string(), |b| format!("{b}.x"));
        return inner.starts_with(&format!("{base}.")) || inner.contains(&format!(".{base}."));
    }
    inner == outer || inner.ends_with(&format!(".{outer}"))
}
```

### The expressions

WebKit's `if-domain` and `unless-domain` read a name as a `scheme://name`
anywhere in the top page's address, its query and fragment included
(WebKitGTK 2.52.6's `getDomainList` writes it with no anchor), so a page
whose own address named another site (`?to=http://b.test/`) got that site's
filters (Q46, reproduced in Q6's reviews). Every site is written instead as
a condition on the top page's host (`if-top-url`, `unless-top-url`): two
expressions per name, the host being the name or a subdomain of it,
followed by a port, path, query or fragment, or by the end. WebKit's
subset has no `|`, and it refused the one-expression form `([:/?#]|$)`.
The page's address may start with `blob:` (a page a site's script made),
whose site is the origin after it; and a user part (`u:p@`) before the host
is skipped, so that `http://a.test:pw@b.test/` is b.test's.

WebKit's top-page conditions judge the top page for every load, as
`if-domain` did. For a request a frame makes, the list means the frame's
page; WebKit's frame condition (`if-frame-url`) would match it for a frame
from another site, but not for a frame a page writes itself (`about:blank`,
where list engines judge by the page; probed, WebKitGTK 2.52.6), nor for a
frame's own load or a hiding rule, and macOS 13's WebKit has no
`unless-frame-url`. So a frame's request is judged by the top page, a known
difference from the list that WebKit can't avoid.

```rust
const TOP_START: &str = "^(blob:)?[a-z][a-z0-9+.-]*://([^/?#]*@)?";
const SUBDOMAINS: &str = "([^/:?#@]*\\.)?";
const TOP_ENDS: [&str; 2] = ["\\.?(:[0-9]*)?[/?#]", "\\.?(:[0-9]*)?$"];
const ANY_SUFFIX: &str = "\\.[^/:?#@][^/:?#@]*";
const LABEL_REST: &str = "[^./:?#@]*";
```

`escape` writes a name's characters that WebKit's expressions give a
meaning, escaped.

```rust
fn escape(name: &str) -> String {
    let mut out = String::new();
    for c in name.chars() {
        if ".+?^${}()|[]\\*".contains(c) {
            out.push('\\');
        }
        out.push(c);
    }
    out
}
```

`top_sites` writes the expressions for a filter's names, `only_on` for
names as written (`if-top-url`) or not (`unless-top-url`), with `excepted`
the hiding exceptions under them. It reads names as `read_sites` writes
them, and as a network filter's sites were once written, with a leading
`*` (which means nothing more: a site includes its subdomains). It gives no
expressions (`None`) for no names, since WebKit refuses an empty list.

An entity (`google.*`) is the name under any public suffix: the host is
the name and at least one more label, or a subdomain of that. That is an
approximation, since only the public suffix list knows the suffixes: it
matches every host the entity means, and also hosts that aren't a public
suffix after the name (`google.example.com`).

```rust
pub fn top_sites(names: &Option<Vec<String>>, only_on: bool, excepted: &[String]) -> Result<Option<Vec<String>>, Unconvertible> {
    let mut out = vec![];
    for name in names.iter().flatten() {
        let name = name.strip_prefix('*').unwrap_or(name);
        let (host, suffix) = match name.strip_suffix(".*") {
            Some(base) if !base.is_empty() => (base, ANY_SUFFIX),
            _ => (name, ""),
        };
        if host.is_empty() {
            continue;
        }
        if host.contains('*') {
            if only_on {
                continue;
            }
            return Err(Unconvertible::SiteNotHost);
        }
        let under: Vec<&str> = match only_on && suffix.is_empty() {
            true => excepted.iter().filter_map(|e| e.strip_suffix(&format!(".{host}"))).collect(),
            false => vec![],
        };
        if under.is_empty() {
            push_both(&mut out, &format!("{TOP_START}{SUBDOMAINS}{}{suffix}", escape(host)));
        } else {
            push_both(&mut out, &format!("{TOP_START}{}", escape(host)));
            cover(&mut out, host, &LabelTree::of(&under));
        }
    }
    Ok((!out.is_empty()).then_some(out))
}

fn push_both(out: &mut Vec<String>, start: &str) {
    for end in TOP_ENDS {
        out.push(format!("{start}{end}"));
    }
}
```

### A site with exceptions under it

A hiding filter for `a.test` with an exception for `x.a.test` hides on
a.test and its subdomains, but not on x.a.test or its subdomains. A rule
takes one condition, so the exception can't be an `unless-top-url` beside
the filter's `if-top-url`, and WebKit's expressions can't say "not" (no
lookahead). So the name is written as the hosts it still covers: the name
itself, and each subdomain whose label just before the name isn't an
excepted one, label by label for a deeper exception.

The excepted names under a host, as a tree of labels from the host
outwards: `g.y` under a.test is `y`, then `g`. A label that is excepted
itself ends its branch, since everything under it is excepted too.

```rust
#[derive(Debug, Default)]
struct LabelTree {
    excepted: bool,
    children: std::collections::BTreeMap<String, LabelTree>,
}

impl LabelTree {
    fn of(names: &[&str]) -> LabelTree {
        let mut root = LabelTree::default();
        for name in names {
            let mut node = &mut root;
            for label in name.rsplit('.') {
                if node.excepted {
                    break;
                }
                node = node.children.entry(label.to_string()).or_default();
            }
            node.excepted = true;
            node.children.clear();
        }
        root
    }
}
```

`cover` writes the subdomains of `host` that aren't excepted, given its
tree. A label that isn't any of the tree's labels is a label that, read
character by character against them, either stops where none does, or
goes on where none goes on, or differs at some character: so the labels'
characters are walked as a tree of their own (`walk`), and at each place
three kinds of expression are written:

- the label that stops here, if no label of the tree is exactly this;
- a label that goes on with a character no label of the tree has next
  (a class of every character but those), then anything;
- and, for each character some label has next, the same one place on.

A label of the tree that has exceptions deeper under it (`y` for `g.y`) is
written as a host of its own, `y.a.test`, with its own subtree. Each
expression matches any subdomain of the label found, as any site does.

```rust
fn cover(out: &mut Vec<String>, host: &str, tree: &LabelTree) {
    walk(out, host, tree, "");
}

fn walk(out: &mut Vec<String>, host: &str, tree: &LabelTree, prefix: &str) {
    let next: BTreeSet<char> = tree.children.keys().filter_map(|l| l.strip_prefix(prefix)?.chars().next()).collect();
    let label = tree.children.get(prefix);
    let suffix = format!("\\.{}", escape(host));
    if !prefix.is_empty() && label.is_none() {
        push_both(out, &format!("{TOP_START}{SUBDOMAINS}{}{suffix}", escape(prefix)));
    }
    let mut class = String::new();
    for c in &next {
        if matches!(c, '-' | ']' | '\\' | '^') {
            class.push('\\');
        }
        class.push(*c);
    }
    push_both(out, &format!("{TOP_START}{SUBDOMAINS}{}[^{class}./:?#@]{LABEL_REST}{suffix}", escape(prefix)));
    for c in next {
        walk(out, host, tree, &format!("{prefix}{c}"));
    }
    if let Some(sub) = label.filter(|l| !l.excepted) {
        let deeper = format!("{prefix}.{host}");
        push_both(out, &format!("{TOP_START}{}", escape(&deeper)));
        cover(out, &deeper, sub);
    }
}
```

## Why a filter is skipped

Each reason a well-formed filter isn't written, with where it is decided.
`RequestFilterError` and `HidingFilterError` are the syntax's
(above); these are the conversion's.

| Reason | What it is | Why |
|---|---|---|
| `MatchesNothing` | no party, no type, a WebSocket address for other types, `$to=` with no name its host relates to, or sites whose exceptions cover every name as written | D119: a rule would match every load where the filter matches none |
| `NoWebKitType` | only `$object`, or `$ping`/`$other` beside the other negated | WebKit has no type for it, and a rule with none would be for every type (D134: never widened) |
| `SiteUnreadable` | an "only on" name WebKit can't read or IDNA refuses | D120 |
| `SiteNotHost` | "only on" names none of which can be a host; an exception with a `*` | Q46 |
| `NoUsableSites` | sites that were all regular expressions | it would be for every site (D134) |
| `BothKindsOfSites` | an exception under an entity as written (`google.*` and `~mail.google.com`) | WebKit takes one condition per trigger, and an entity's expressions can't take a host out |
| `HostNotIdna` | a `||` host IDNA refuses | it can't be a host |
| `NotAscii` | a pattern with characters an address carries percent-encoded | it matches nothing (D119) |
| `Regex` | a regular expression outside what can be rewritten | WebKit's subset, or its compile time |
| `ToUnwritable` | `$to=` with `~`, an anchored pattern or a regular expression | WebKit's expressions have no "not", and the start is fixed |
| `ImportantRedirect`, `RedirectException` | see "A network filter's rules" | D162 |
| `GenerichideBlock`, `GenerichideWithType`, `ToOrCaseOnPages` | see "A page's hiding switched off" | the syntax |
| `ThirdPartyPages` | `$generichide` with `$third-party` | its pages are third-party frames, and no top page is one ("Pages") |

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Unconvertible {
    MatchesNothing,
    NoWebKitType,
    SiteUnreadable,
    SiteNotHost,
    NoUsableSites,
    BothKindsOfSites,
    HostNotIdna,
    NotAscii,
    Regex(RegexError),
    ToUnwritable,
    ImportantRedirect,
    RedirectException,
    GenerichideBlock,
    GenerichideWithType,
    ToOrCaseOnPages,
    ThirdPartyPages,
}

impl From<RegexError> for Unconvertible {
    fn from(e: RegexError) -> Unconvertible {
        Unconvertible::Regex(e)
    }
}
```

The syntax's reasons for a network filter.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum RequestFilterError {
    UnrecognisedOption,
    NegatedOption,
    Refused(&'static str),
}
```
