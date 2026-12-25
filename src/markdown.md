# Markdown: from a file's text to a page

A `.md` file opens as a rendered page (D47): its Markdown is turned into
HTML here, in Rust, and the view shows that HTML with no script of its own.
This module is the turning, text in and HTML out, and the viewer's
reach: which addresses a Markdown page may load or open ("The viewer's
reach"). It uses nothing of GTK and WebKit, so its tests
(`markdown.tests.md`) run without a display; the view itself is the
wrapper's (`wrapper/mod.md`, "The Markdown viewer").

What it writes can't run or embed anything (D225, Trust): raw HTML in
the file is cleaned to a short list of harmless tags and attributes, as
GitHub cleans it (the Human, 2026-12-04), links and images keep only web,
mail and relative addresses, and maths becomes MathML, which WebKit draws
without a script.
"Safe HTML out" has each rule.

The parser is comrak (the Human, 2026-12-01). Its dialect is D225's,
narrowed by the same ruling to the forms GitHub and comrak share: Pandoc's
own forms that comrak doesn't parse are not built here, and full Pandoc
is a later, optional part. What comrak doesn't parse shows as the plain
text it was written as (D225).

```rust
use std::collections::{HashMap, HashSet};
use std::fmt::{self, Write as _};
use std::fs::File;
use std::io::Read as _;
use std::path::{Component, Path, PathBuf};
use std::sync::{Mutex, OnceLock};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};

use comrak::html::{ChildRendering, Context};
use comrak::nodes::{AstNode, NodeValue};
use comrak::{Anchorizer, Arena, Options};
use math_core::{LatexToMathML, MathDisplay};
use url::Url;
```

## What is turned on

Every construct D225 names that comrak has is turned on, each by its own
option:

- pipe tables, footnotes (`[^1]` and inline `^[…]`), `~~strike~~`, task
  lists, definition lists (a term, then `: ` and its definition);
- `~sub~` and `^sup^`: a single tilde is subscript, as in Pandoc (D225);
- `::: name` blocks, nested by fences of different lengths (see "The
  `:::` guard" for what isn't one);
- heading ids: Pandoc's `{#id}` after a heading, and otherwise an id made
  from the heading's text, as GitHub makes it;
- bare web addresses as links (`https://…`, `www.…`), and GitHub's
  callouts, `> [!NOTE]` and the others;
- maths, `$…$` inline and `$$…$$` for display;
- wiki links, `[[note]]` and `[[note|shown text]]` (Obsidian's order);
- front matter between `---` lines at the top of the file.

comrak's unsafe rendering, which passes raw HTML through, stays off; raw
HTML is cleaned by the writer ("Safe HTML out", "Raw HTML"). Mermaid diagrams need
JavaScript, so a `mermaid` code block shows as code (D225), with no
option.

Heading attributes need comrak's `attributes` feature (`Cargo.toml`); it
only parses them. comrak writes a heading's attributes into the page only
with unsafe rendering on, which stays off, so a heading's classes and
`key=value` pairs are dropped and only its id is used ("Headings").

```rust
fn options() -> Options<'static> {
    let mut options = Options::default();
    let e = &mut options.extension;
    e.table = true;
    e.footnotes = true;
    e.inline_footnotes = true;
    e.strikethrough = true;
    e.subscript = true;
    e.superscript = true;
    e.tasklist = true;
    e.description_lists = true;
    e.block_directive = true;
    e.header_attributes = true;
    e.header_id_prefix = Some(String::new());
    e.autolink = true;
    e.alerts = true;
    e.math_dollars = true;
    e.math_dollars_block = true;
    e.wikilinks_title_after_pipe = true;
    e.front_matter_delimiter = Some("---".to_string());
    options
}
```

## Turning a file into HTML

`to_html` is the module's one entry. comrak parses the text into a tree in
an arena, the guard below checks the tree's `:::` blocks, and the tree is
written out as HTML. comrak's parser is total: any text is a document, so
there is no error to return.

`to_html_and_links` is the same, and gives as well each link of the page
that is written as a link, with its text (`link_texts`, below): the viewer
names a lane a link opened behind by it (`Serving::link_text`).

```rust
pub fn to_html(source: &str) -> String {
    to_html_and_links(source).0
}

pub fn to_html_and_links(source: &str) -> (String, Vec<(String, String)>) {
    let options = options();
    let guarded = guard_fences(source, &options, rounds_for(source.len()));
    let arena = Arena::new();
    let root = comrak::parse_document(&arena, &guarded.text, &guarded.options);
    let raw = clean_raw_html(root);
    let links = link_texts(root);
    let state = State { ids: explicit_ids(root), maths: LatexToMathML::default(), raw };
    let mut html = String::new();
    // Writing into a `String` can't fail, and none of our overrides fails.
    let _ = Html::format_document(root, &guarded.options, &mut html, state);
    (html, links)
}
```

`link_texts` is each link the page writes as one, in order: its address
as written in the `href` (a kept link's own, a wiki link's made one;
"Safe HTML out") and its text, the text and code inside it with each line
break a space. A refused link is written as text, so it has none. A raw
`<a>` kept by the cleaning ("Raw HTML") isn't listed, so a lane it opens
behind is named as a link with no text is.

```rust
fn link_texts<'a>(root: &'a AstNode<'a>) -> Vec<(String, String)> {
    let href = |node: &'a AstNode<'a>| match node.data().value {
        NodeValue::Link(ref link) if is_web_address(&link.url) => Some(link.url.to_string()),
        NodeValue::WikiLink(ref wiki) => wiki_href(&wiki.url),
        _ => None,
    };
    let text = |node: &'a AstNode<'a>| -> String {
        node.descendants()
            .filter_map(|n| match n.data().value {
                NodeValue::Text(ref t) => Some(t.to_string()),
                NodeValue::Code(ref c) => Some(c.literal.clone()),
                NodeValue::SoftBreak | NodeValue::LineBreak => Some(" ".to_string()),
                _ => None,
            })
            .collect()
    };
    root.descendants().filter_map(|node| Some((href(node)?, text(node)))).collect()
}
```

## The `:::` guard

comrak's `:::` blocks are a container that a fence of at least as many
colons closes. That leaves two failures, which the probe of comrak 1.2.0
showed (the Agent's probe, 2026-12-01, its `edge.md`):

- **An unmatched fence wraps the rest of the document.** A `:::` line
  that nothing closes opens a block that runs to the end, so everything
  after it is drawn inside a `div`.
- **Pandoc's trailing-colon form**, `::: Warning ::::::`, isn't an opener
  to comrak (colons in the name), so it shows as text, but its closing
  line, a bare run of colons, then opens a block with no name, which
  nothing closes.

The guard keeps comrak's own reading of the file and only corrects it: a
`:::` block whose name isn't a plain name, or which its own fence doesn't
close, is not a block. Its opening line gets a backslash before its first
colon, `\:::`, which CommonMark reads as an escaped colon, so the line
shows as the text it was written as; so does its closing line when its own
fence closed it, since that fence, freed, would only open a nameless block
of its own. Then the file is parsed again. Escaping can still free a fence
(one that closed an inner block too, or one that comrak read as text
inside an unclosed block), so the check repeats until the tree has no such
block. Each round escapes at least one fence line, and an escaped line
never opens a block again, so it ends.

The rounds are bounded by the file's size, since each one parses the whole
file: in all the guard parses at most `GUARD_BYTES` (2 MiB), or the file
once when it is larger, and never more than `MAX_ROUNDS` times. A file
that needs more rounds than that (broken fences nested deep, or a
megabyte file with a broken fence that frees another) has `:::` blocks
turned off, and every fence line shows as text. A megabyte of the worst
inputs found takes about a second in release (`markdown.tests.md`, the
timing test).

Plain names are what Pandoc's `::: name` form and GitHub's readers share:
one word of letters, digits, `-` and `_`. Pandoc's attribute form,
`::: {.note #n1}`, is not one: comrak takes the whole brace as a class
name, so it shows as text (D225: what the parser can't do shows as
text).

What isn't corrected: two blocks nested with fences of the same length.
comrak opens no block inside one whose fence is as long, so in
`::: a`, `::: b`, `x`, `:::`, `:::` the line `::: b` is text inside `a`,
the first closing line closes `a`, and the second opens a block that
nothing closes, which the guard escapes: `a` is kept, and `::: b` and the
second `:::` show as text. Nesting by different lengths (`::::` outside,
`:::` inside) works, as Pandoc writes it.

```rust
const MAX_ROUNDS: usize = 16;
const GUARD_BYTES: usize = 2 << 20;

fn rounds_for(len: usize) -> usize {
    (GUARD_BYTES / len.max(1)).clamp(1, MAX_ROUNDS)
}

struct Guarded {
    text: String,
    options: Options<'static>,
}

fn guard_fences(source: &str, options: &Options<'static>, rounds: usize) -> Guarded {
    let mut text = source.to_string();
    for _ in 0..rounds {
        let arena = Arena::new();
        let root = comrak::parse_document(&arena, &text, options);
        let lines: Vec<&str> = lines(&text);
        let broken: Vec<(usize, usize)> = root.descendants().flat_map(|node| broken_fences(node, &lines)).collect();
        if broken.is_empty() {
            return Guarded { text, options: options.clone() };
        }
        text = escape_fences(&text, &broken);
    }
    let mut options = options.clone();
    options.extension.block_directive = false;
    Guarded { text: source.to_string(), options }
}
```

A `:::` block is broken when its name isn't plain or its own fence doesn't
close it. comrak records where a block ends, not why, so "closed by its
own fence" is read from the text: the block's last line is a bare run of
at least as many colons as it opened with (after any `>` and spaces of
the containers it sits in), and no block inside it ends on that line. The
second part matters because a closing line ends every block it closes: in
`::::: a`, `::: b`, `:::::`, the one fence closes both, and only the
innermost, `b`, was closed by it; only its last child can end on that
line, so that is the one checked. A broken block yields its opening line
and, when its own fence closed it, its closing line.

```rust
fn broken_fences<'a>(node: &'a AstNode<'a>, lines: &[&str]) -> Vec<(usize, usize)> {
    let data = node.data();
    let NodeValue::BlockDirective(ref block) = data.value else {
        return Vec::new();
    };
    let (start, end) = (data.sourcepos.start, data.sourcepos.end.line);
    let last = lines
        .get(end.wrapping_sub(1))
        .map_or("", |l| l.trim_start_matches([' ', '\t', '>']).trim_end());
    let own_fence = last.len() >= block.fence_length && last.bytes().all(|b| b == b':');
    let inner_ends_there = node.last_child().is_some_and(|n| n.data().sourcepos.end.line >= end);
    let closed = end > start.line && own_fence && !inner_ends_there;
    match (closed, is_plain_name(&block.info)) {
        (true, true) => Vec::new(),
        (true, false) => vec![(start.line, start.column), (end, 1)],
        (false, _) => vec![(start.line, start.column)],
    }
}

fn is_plain_name(info: &str) -> bool {
    !info.is_empty() && info.chars().all(|c| c.is_alphanumeric() || c == '-' || c == '_')
}
```

The text's lines, split where comrak splits them (CommonMark's line
endings: `\n`, `\r\n` and a bare `\r`), so that a line number from a
block's position finds its line here.

```rust
fn lines(text: &str) -> Vec<&str> {
    let mut lines = Vec::new();
    let mut start = 0;
    let bytes = text.as_bytes();
    let mut i = 0;
    while i < bytes.len() {
        match bytes[i] {
            b'\n' => {
                lines.push(&text[start..i]);
                start = i + 1;
            }
            b'\r' => {
                lines.push(&text[start..i]);
                if bytes.get(i + 1) == Some(&b'\n') {
                    i += 1;
                }
                start = i + 1;
            }
            _ => {}
        }
        i += 1;
    }
    lines.push(&text[start..]);
    lines
}
```

Escaping puts a backslash before the first colon at or after a column
(comrak counts columns in bytes, from 1): the block's starting column on
an opening line, and column 1 on a closing line, whose container prefix
(`>` and spaces) holds no colon. Positions are taken from the text as it
was parsed, so the lines are rebuilt from that text, keeping each line's
own ending. The lines to escape are looked up in a map, so a pass is
linear in the text however many fences it escapes.

```rust
fn escape_fences(text: &str, at: &[(usize, usize)]) -> String {
    let mut columns: HashMap<usize, usize> = HashMap::with_capacity(at.len());
    for &(line, column) in at {
        columns.entry(line).or_insert(column);
    }
    let mut out = String::with_capacity(text.len() + at.len());
    let mut line = 1;
    let mut rest = text;
    while !rest.is_empty() {
        let end = rest.find(['\n', '\r']).unwrap_or(rest.len());
        let ending = if rest[end..].starts_with("\r\n") { 2 } else { usize::from(end < rest.len()) };
        let content = &rest[..end];
        match columns.get(&line) {
            Some(&column) => {
                let from = column.saturating_sub(1).min(content.len());
                let colon = content.get(from..).and_then(|s| s.find(':')).map(|i| from + i);
                match colon {
                    Some(i) => {
                        out.push_str(&content[..i]);
                        out.push('\\');
                        out.push_str(&content[i..]);
                    }
                    None => out.push_str(content),
                }
            }
            None => out.push_str(content),
        }
        out.push_str(&rest[end..end + ending]);
        rest = &rest[end + ending..];
        line += 1;
    }
    out
}
```

## Headings

A heading's id is its `{#id}` when it has one, and otherwise the id comrak
makes from its text, GitHub's way (lower case, spaces as `-`, punctuation
dropped, `-1`, `-2`… on repeats). comrak only honours `{#id}` with unsafe
rendering on, which stays off, so headings are written here. An id made
from text never takes one given by `{#id}` elsewhere in the file: the given
ids are collected first, and a made id that is one of them is made again,
which gives the next numbered form.

```rust
fn explicit_ids<'a>(root: &'a AstNode<'a>) -> HashSet<String> {
    root.descendants()
        .filter(|n| matches!(n.data().value, NodeValue::Heading(_)))
        .filter_map(|n| n.data().attrs.as_ref().and_then(|a| a.id.clone()))
        .collect()
}

fn heading_id<'a>(node: &'a AstNode<'a>, context: &mut Context<State>) -> String {
    if let Some(id) = node.data().attrs.as_ref().and_then(|a| a.id.clone()) {
        return id;
    }
    let text = node.collect_text();
    loop {
        let id = context.anchorizer.anchorize(&text);
        if !context.user.ids.contains(&id) {
            return id;
        }
    }
}
```

## Writing the HTML

comrak's own writer writes every node but those below: headings
("Headings"), and the nodes "Safe HTML out" checks or replaces. Its user
state is the set of given heading ids, the maths converter, and what each
raw HTML node is written as, cleaned (`clean_raw_html`); a raw node
not there is written as nothing.

```rust
#[derive(Default)]
struct State {
    ids: HashSet<String>,
    maths: LatexToMathML,
    raw: HashMap<usize, String>,
}

comrak::create_formatter!(Html<State>, {
    NodeValue::Heading(ref heading) => |context, node, entering| {
        if entering {
            context.cr()?;
            let id = heading_id(node, context);
            write!(context, "<h{} id=\"", heading.level)?;
            context.escape(&id)?;
            context.write_str("\">")?;
        } else {
            write!(context, "</h{}>", heading.level)?;
            context.lf()?;
        }
    },
    NodeValue::HtmlBlock(_) => |context, node, entering| {
        if let Some(html) = context.user.raw.remove(&node_key(node)).filter(|h| entering && !h.trim().is_empty()) {
            context.cr()?;
            context.write_str(&html)?;
            context.cr()?;
        }
        return Ok(if entering { ChildRendering::Skip } else { ChildRendering::HTML });
    },
    NodeValue::HtmlInline(_) => |context, node, entering| {
        if let Some(html) = context.user.raw.remove(&node_key(node)).filter(|_| entering) {
            context.write_str(&html)?;
        }
        return Ok(if entering { ChildRendering::Skip } else { ChildRendering::HTML });
    },
    NodeValue::Link(ref link) | NodeValue::Image(ref link) => |context, node, entering| {
        if is_web_address(&link.url) {
            return comrak::html::format_node_default(context, node, entering);
        }
    },
    NodeValue::WikiLink(ref wiki) => |context, entering| {
        if let Some(href) = wiki_href(&wiki.url) {
            if entering {
                context.write_str("<a href=\"")?;
                context.escape(&href)?;
                context.write_str("\">")?;
            } else {
                context.write_str("</a>")?;
            }
        }
    },
    NodeValue::Math(ref math) => |context, entering| {
        if entering {
            write_maths(context, &math.literal, math.display_math)?;
        }
        return Ok(ChildRendering::Skip);
    },
    NodeValue::MathBlock(ref math) => |context, entering| {
        if entering {
            context.cr()?;
            write_maths(context, &math.literal, true)?;
            context.lf()?;
        }
        return Ok(ChildRendering::Skip);
    },
    NodeValue::FrontMatter(ref text) => |context, entering| {
        if entering {
            write_front_matter(context, text)?;
        }
    },
});
```

## Safe HTML out

Only what Markdown makes, and raw HTML cleaned to a short list of tags,
reaches the page (D225, as the Human changed it on 2026-12-04): a file
can't run or embed anything. Every element comrak writes is one of a
fixed set, its text and attribute values escaped by comrak; what is left
to check is what the file chooses: its raw HTML and its addresses.

### Raw HTML

Raw HTML is cleaned as GitHub cleans it: a small list of harmless tags
and attributes is kept, and everything else is removed, here in Rust
before the page is built (the Human, 2026-12-04). The kept tags, with
the only attributes each may have:

| Tags | Attributes |
|---|---|
| `details` | `open` |
| `abbr` | `title` |
| `ol` | `start` (a whole number) |
| `th`, `td` | `align` (`left`, `center`, `right`), `colspan`, `rowspan` (a number) |
| `img` | `src`, `alt`, `title`, `width`, `height` (a number) |
| `a` | `href`, `title` |
| `summary`, `kbd`, `sub`, `sup`, `br`, `b`, `i`, `strong`, `em`, `ins`, `del`, `s`, `mark`, `code`, `pre`, `blockquote`, `hr`, `p`, `div`, `span`, `h1`–`h6`, `ul`, `li`, `dl`, `dt`, `dd`, `table`, `thead`, `tbody`, `tr` | none |

So no `style`, `class`, `id` or `on…` attribute, and no `script`,
`style`, `iframe`, `object`, `embed`, `form`, `input`, `button`, `svg`,
`math`, `meta`, `link` or `base`. A removed tag loses its markup and
keeps its text, which is written as text; `script`, `style`, `iframe`,
`object`, `embed`, `template` and `noscript` lose their content too.
Comments, `<![CDATA[…]]>`, `<?…>` and `<!…>` are removed with their
content.

An `a`'s `href` and an `img`'s `src` are judged exactly as a Markdown
link's and image's address are ("Links and images"): its character
references are read first (`&#106;avascript:` is `javascript:`), and
then only a web, mail or relative address is kept. An `a` without a
kept `href` is removed and keeps its text, as a refused Markdown link
shows its text; an `img` without a kept `src` is removed and shows its
`alt`, as a refused Markdown image shows its description. What the page
may then load or open is the viewer's, by the same rules as Markdown's
images and links ("The viewer's reach").

**What is read, and what is written.** The file's HTML is never written
to the page. It is read here into tags and text (`pieces`), and the page
gets only what is written from that reading: a kept tag in its plain
form, its kept attributes' values in double quotes with `"`, `<` and `>`
escaped (an address as comrak writes a Markdown link's,
`escape_href`, from the value as read), and text with `<` and `>`
escaped. So where this reading of a malformed tag differs from the
engine's, the engine still sees only tags of the list: a tag that never
ends (no `>` before the end of the HTML) is removed with the rest of the
HTML after it, as the engine would; an attribute without quotes ends at
a space or `>`; names are read in any case; a repeated attribute keeps
its first value. Character references in text and in `title` and `alt`
are left as they are, for the engine to read as text.

**Every element is closed where it opens.** A kept tag's end must be in
the same place as its start: among the children of the same element of
the page (a paragraph, a list item, the document). So the usual block,
`<details>`, a blank line, Markdown, a blank line, `</details>`, holds
the Markdown between, and an inline `<kbd>Ctrl</kbd>` its text; but a
tag whose end is missing, or is inside another element (a table's cell,
a quote), is removed with its end, and keeps its text. This is the
`:::` guard's rule ("The `:::` guard"): an unclosed `<details>` can't
swallow the rest of the file. Ends are matched to starts as the engine
nests them: an end closes the nearest open tag of its name, and a tag
still open inside it was never closed, so is removed (`<b><i>x</b>` keeps
`<b>`, not `<i>`). Elements that need no end (`br`, `hr`, `img`) are
written where they are. A `script` (or another of the seven whose
content goes) is removed from its start to its end in the same element,
with whatever Markdown lies between; with no end there, only its tag is
removed. Inside one block of HTML, a `script`'s, `style`'s and the
like's content is read as the engine reads it, as text up to its end
tag.

Kept tags still follow the engine's own rules of nesting, so a kept tag
in an odd place (a `<p>` inside a paragraph, a `<td>` outside a table)
can move or drop the elements around it as the engine repairs it; that
changes only the page's layout, since every element it makes is one of
the page's own or of the list. An image's description is left alone: a
raw tag there is part of its `alt` text, where comrak writes it escaped,
as text.

A block of HTML that cleans to nothing but spaces and line breaks is
written as nothing.

`clean_raw_html` cleans the whole tree before it is written, each
element's children together, and gives what each raw node is to be
written as, by the node's address in the arena (`node_key`); the writer
writes a raw node only from there ("Writing the HTML"), so a raw node it
missed would be written as nothing. Children removed with a `script`
are taken out of the tree, so nothing is written or listed for them.
The walk, the matching and the reading are each linear in the file:
a missing end tag is looked for once for each name, not once for each
start, so a hostile file of unclosed tags costs no more than one of
closed ones.

```rust
const KEPT: &[&str] = &[
    "details", "summary", "kbd", "sub", "sup", "br", "b", "i", "strong", "em", "ins", "del", "s", "mark", "abbr",
    "code", "pre", "blockquote", "hr", "p", "div", "span", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl",
    "dt", "dd", "table", "thead", "tbody", "tr", "th", "td", "img", "a",
];
const VOID: &[&str] = &["br", "hr", "img"];
const CONTENT_GOES: &[&str] = &["script", "style", "iframe", "object", "embed", "template", "noscript"];
const RAW_TEXT: &[&str] = &[
    "script", "style", "iframe", "noscript", "noembed", "noframes", "xmp", "textarea", "title", "template",
];

fn attributes_of(tag: &str) -> &'static [&'static str] {
    match tag {
        "details" => &["open"],
        "abbr" => &["title"],
        "ol" => &["start"],
        "th" | "td" => &["align", "colspan", "rowspan"],
        "img" => &["src", "alt", "title", "width", "height"],
        "a" => &["href", "title"],
        _ => &[],
    }
}

fn node_key(node: &AstNode<'_>) -> usize {
    std::ptr::from_ref(node).addr()
}
```

`pieces` reads one raw node's HTML into tags and text. A `<` that starts
no tag, comment or declaration is text.

```rust
enum Piece {
    Start(String, Vec<(String, String)>),
    End(String),
    Text(String),
}

fn pieces(html: &str) -> Vec<Piece> {
    let mut out = Vec::new();
    let mut text = String::new();
    let mut unclosed: HashSet<&str> = HashSet::new();
    let mut at = 0;
    while let Some(lt) = html[at..].find('<').map(|i| at + i) {
        text.push_str(&html[at..lt]);
        let Some((piece, len)) = markup(&html[lt..]) else {
            text.push('<');
            at = lt + 1;
            continue;
        };
        at = lt + len;
        let Some(piece) = piece else { continue };
        if !text.is_empty() {
            out.push(Piece::Text(std::mem::take(&mut text)));
        }
        let raw_text = match &piece {
            Piece::Start(name, _) => RAW_TEXT.iter().copied().find(|n| n == name),
            _ => None,
        };
        out.push(piece);
        if let Some(name) = raw_text.filter(|n| !unclosed.contains(n)) {
            match end_tag_at(&html[at..], name) {
                Some(end) => {
                    if end > 0 {
                        out.push(Piece::Text(html[at..at + end].to_string()));
                    }
                    at += end;
                }
                None => {
                    unclosed.insert(name);
                }
            }
        }
    }
    text.push_str(&html[at..]);
    if !text.is_empty() {
        out.push(Piece::Text(text));
    }
    out
}
```

`end_tag_at` is where the first end tag of `name` starts in `html`, in
any case (`</SCRIPT >`), as the engine ends a `script`'s text.

```rust
fn end_tag_at(html: &str, name: &str) -> Option<usize> {
    html.match_indices("</").map(|(i, _)| i).find(|&i| {
        let after = &html.as_bytes()[i + 2..];
        after.len() > name.len()
            && after[..name.len()].eq_ignore_ascii_case(name.as_bytes())
            && matches!(after[name.len()], b'\t' | b'\n' | b'\x0c' | b'\r' | b' ' | b'/' | b'>')
    })
}
```

`markup` reads what starts at a `<`: the piece, or `None` for something
removed whole (a comment, a declaration, an end tag with no name), and
its length; or `None` when the `<` starts nothing and is text. Something
that never ends takes the rest of the HTML with it.

```rust
fn markup(html: &str) -> Option<(Option<Piece>, usize)> {
    let to = |end: &str, from: usize| html[from..].find(end).map_or(html.len(), |i| from + i + end.len());
    let bytes = html.as_bytes();
    if let Some(comment) = html.strip_prefix("<!--") {
        let len = if comment.starts_with('>') {
            5
        } else if comment.starts_with("->") {
            6
        } else {
            comment_end(html)
        };
        return Some((None, len));
    }
    if html.starts_with("<![CDATA[") {
        return Some((None, to("]]>", 9)));
    }
    if html.starts_with("<!") || html.starts_with("<?") {
        return Some((None, to(">", 2)));
    }
    if let Some(end) = html.strip_prefix("</") {
        return match bytes.get(2) {
            Some(b) if b.is_ascii_alphabetic() => {
                let (name, _, len) = tag(end);
                Some((len.map(|_| Piece::End(name)), len.map_or(html.len(), |l| l + 2)))
            }
            Some(b'>') => Some((None, 3)),
            _ => Some((None, to(">", 2))),
        };
    }
    if bytes.get(1).is_some_and(u8::is_ascii_alphabetic) {
        let (name, attributes, len) = tag(&html[1..]);
        return Some((len.map(|_| Piece::Start(name, attributes)), len.map_or(html.len(), |l| l + 1)));
    }
    None
}
```

A comment ends at the first `-->` or `--!>`, found in one pass, so a
block of many comments costs one reading of it, however its comments end.

```rust
fn comment_end(html: &str) -> usize {
    let body = &html[4..];
    body.match_indices('>')
        .map(|(i, _)| i)
        .find(|&i| body[..i].ends_with("--") || body[..i].ends_with("--!"))
        .map_or(html.len(), |i| 4 + i + 1)
}
```

`tag` reads a tag's name and attributes, after its `<` or `</`, as the
engine's tokenizer does: the name runs to a space, `/` or `>`; an
attribute's name to a space, `/`, `>` or `=`; a value is in double or
single quotes or, without quotes, runs to a space or `>`. Names are
lower-cased; a repeated attribute keeps its first value, the names seen
kept in a set, so a tag of many attributes is read in one pass. The
length is `None` when the tag doesn't end.

```rust
fn tag(html: &str) -> (String, Vec<(String, String)>, Option<usize>) {
    let space = |b: u8| matches!(b, b'\t' | b'\n' | b'\x0c' | b'\r' | b' ');
    let bytes = html.as_bytes();
    let run = |from: usize, stop: &dyn Fn(u8) -> bool| from + bytes[from..].iter().position(|&b| stop(b)).unwrap_or(bytes.len() - from);
    let end = run(0, &|b| space(b) || b == b'/' || b == b'>');
    let name = html[..end].to_ascii_lowercase();
    let mut attributes: Vec<(String, String)> = Vec::new();
    let mut seen: HashSet<String> = HashSet::new();
    let mut i = end;
    loop {
        i = run(i, &|b| !space(b) && b != b'/');
        match bytes.get(i) {
            None => return (name, attributes, None),
            Some(b'>') => return (name, attributes, Some(i + 1)),
            Some(_) => {}
        }
        let key_end = run(i + 1, &|b| space(b) || b == b'/' || b == b'>' || b == b'=');
        let key = html[i..key_end].to_ascii_lowercase();
        i = run(key_end, &|b| !space(b));
        let mut value = String::new();
        if bytes.get(i) == Some(&b'=') {
            i = run(i + 1, &|b| !space(b));
            match bytes.get(i) {
                Some(&q @ (b'"' | b'\'')) => {
                    let Some(close) = html[i + 1..].find(char::from(q)) else { return (name, attributes, None) };
                    value = html[i + 1..i + 1 + close].to_string();
                    i += close + 2;
                }
                _ => {
                    let value_end = run(i, &|b| space(b) || b == b'>');
                    value = html[i..value_end].to_string();
                    i = value_end;
                }
            }
        }
        if seen.insert(key.clone()) {
            attributes.push((key, value));
        }
    }
}
```

`clean_raw_html` walks the tree, each element's children at a time, and
skips an image's, whose raw tags are its `alt` text.

```rust
fn clean_raw_html<'a>(root: &'a AstNode<'a>) -> HashMap<usize, String> {
    let mut written = HashMap::new();
    let mut stack = vec![root];
    while let Some(parent) = stack.pop() {
        clean_children(parent, &mut written);
        stack.extend(parent.children().filter(|c| !matches!(c.data().value, NodeValue::Image(_))));
    }
    written
}

fn clean_children<'a>(parent: &'a AstNode<'a>, written: &mut HashMap<usize, String>) {
    let mut raw: Vec<&'a AstNode<'a>> = Vec::new();
    let mut items: Vec<(Option<usize>, Option<Piece>, &'a AstNode<'a>)> = Vec::new();
    for child in parent.children() {
        let html = match child.data().value {
            NodeValue::HtmlBlock(ref block) => Some(pieces(&block.literal)),
            NodeValue::HtmlInline(ref literal) => Some(pieces(literal)),
            _ => None,
        };
        match html {
            Some(html) => {
                items.extend(html.into_iter().map(|p| (Some(raw.len()), Some(p), child)));
                raw.push(child);
            }
            None => items.push((None, None, child)),
        }
    }
    if raw.is_empty() {
        return;
    }
    let shown = match_tags(&items.iter().map(|(_, p, _)| p.as_ref()).collect::<Vec<_>>());
    let mut out = vec![String::new(); raw.len()];
    for ((at, _, node), shown) in items.into_iter().zip(shown) {
        match (at, shown) {
            (Some(at), Some(html)) => out[at].push_str(&html),
            (None, None) => node.detach(),
            _ => {}
        }
    }
    for (node, html) in raw.into_iter().zip(out) {
        written.insert(node_key(node), html);
    }
}
```

`match_tags` is what each of one element's children is written as: for
a piece of raw HTML, its HTML, or `None` when it is removed; for a node
of the tree (`None` in), `Some` to keep it and `None` to take it out
(inside a `script`'s start and end). Open tags are counted by name, so
an end with no start is passed over without a search.

```rust
fn match_tags(items: &[Option<&Piece>]) -> Vec<Option<String>> {
    let mut out: Vec<Option<String>> = items.iter().map(|p| p.is_none().then(String::new)).collect();
    let mut open: Vec<(&str, usize)> = Vec::new();
    let mut counts: HashMap<&str, usize> = HashMap::new();
    let mut unclosed: HashSet<&str> = HashSet::new();
    let mut i = 0;
    while i < items.len() {
        match items[i] {
            None => {}
            Some(Piece::Text(text)) => out[i] = Some(escape_text(text)),
            Some(Piece::Start(name, attributes)) => {
                let name = name.as_str();
                if CONTENT_GOES.contains(&name) {
                    let end = if unclosed.contains(name) {
                        None
                    } else {
                        items[i + 1..].iter().position(|p| matches!(p, Some(Piece::End(n)) if n == name))
                    };
                    match end {
                        Some(end) => {
                            out[i..=i + 1 + end].fill(None);
                            i += end + 2;
                            continue;
                        }
                        None => {
                            unclosed.insert(name);
                        }
                    }
                } else if VOID.contains(&name) {
                    out[i] = start_tag(name, attributes).or_else(|| {
                        let alt = attributes.iter().find(|(k, _)| k == "alt");
                        alt.filter(|_| name == "img").map(|(_, v)| escape_text(v))
                    });
                } else if KEPT.contains(&name) {
                    open.push((name, i));
                    *counts.entry(name).or_default() += 1;
                }
            }
            Some(Piece::End(name)) => {
                let name = name.as_str();
                if counts.get(name).copied().unwrap_or(0) > 0 {
                    while let Some((top, start)) = open.pop() {
                        if let Some(n) = counts.get_mut(top) {
                            *n -= 1;
                        }
                        if top == name {
                            if let Some(Piece::Start(_, attributes)) = items[start] {
                                if let Some(tag) = start_tag(name, attributes) {
                                    out[start] = Some(tag);
                                    out[i] = Some(format!("</{name}>"));
                                }
                            }
                            break;
                        }
                    }
                }
            }
        }
        i += 1;
    }
    out
}
```

`start_tag` writes a kept tag with its kept attributes, or `None` when
the tag is removed: an `a` or `img` whose address is refused or missing.
A number is digits only (`start` may have a `-`), a few of them, so it
can't hold anything but a number.

```rust
fn start_tag(name: &str, attributes: &[(String, String)]) -> Option<String> {
    let number = |v: &str, signed: bool| {
        let digits = if signed { v.strip_prefix('-').unwrap_or(v) } else { v };
        (!digits.is_empty() && digits.len() <= 6 && digits.bytes().all(|b| b.is_ascii_digit())).then(|| v.to_string())
    };
    let mut tag = format!("<{name}");
    let mut address = false;
    for (key, value) in attributes.iter().filter(|(k, _)| attributes_of(name).contains(&k.as_str())) {
        let value = value.trim_matches(|c: char| c.is_ascii_whitespace());
        let kept = match key.as_str() {
            "open" => {
                tag.push_str(" open");
                None
            }
            "start" => number(value, true),
            "colspan" | "rowspan" | "width" | "height" => number(value, false),
            "align" => ["left", "center", "right"].iter().find(|a| a.eq_ignore_ascii_case(value)).map(|a| a.to_string()),
            "title" | "alt" => Some(escape_attribute(value)),
            _ => {
                let url = decode_references(value);
                if !is_web_address(&url) {
                    return None;
                }
                address = true;
                let mut href = String::new();
                let _ = comrak::html::escape_href(&mut href, &url, false);
                Some(href)
            }
        };
        if let Some(kept) = kept {
            let _ = write!(tag, " {key}=\"{kept}\"");
        }
    }
    if matches!(name, "a" | "img") && !address {
        return None;
    }
    tag.push_str(if VOID.contains(&name) { " />" } else { ">" });
    Some(tag)
}
```

Text and `title` and `alt` are escaped so they can't be markup: `<` and
`>` everywhere, and `"` in an attribute's value. An `&` is left, so a
character reference shows as its character.

```rust
fn escape_text(text: &str) -> String {
    text.replace('<', "&lt;").replace('>', "&gt;")
}

fn escape_attribute(text: &str) -> String {
    escape_text(text).replace('"', "&quot;")
}
```

`decode_references` reads an address's character references as the
engine reads them in an attribute, so an address is judged as the
engine will follow it: a numeric one (`&#106;`, `&#x6A;`, its `;`
optional), and the named ones that stand for an ASCII character or a
no-break space, which are the ones that can change how an address is
read (`&colon;`, `&sol;`, `&Tab;` and the like; `&amp;`, `&lt;`, `&gt;`
and `&quot;` also without their `;`, unless a letter, digit or `=`
follows). Any other `&` is kept as it is. The address is then written
from what was read, `&` escaped, so the engine reads back exactly the
address that was judged: a name not in this list is a literal `&…;` in
the address, never a character the judgement didn't see.

```rust
const REFERENCES: &[(&str, char)] = &[
    ("amp", '&'), ("AMP", '&'), ("lt", '<'), ("LT", '<'), ("gt", '>'), ("GT", '>'), ("quot", '"'), ("QUOT", '"'),
    ("apos", '\''), ("Tab", '\t'), ("NewLine", '\n'), ("nbsp", '\u{a0}'), ("excl", '!'), ("num", '#'),
    ("dollar", '$'), ("percnt", '%'), ("lpar", '('), ("rpar", ')'), ("ast", '*'), ("midast", '*'), ("plus", '+'),
    ("comma", ','), ("period", '.'), ("sol", '/'), ("colon", ':'), ("semi", ';'), ("equals", '='), ("quest", '?'),
    ("commat", '@'), ("lsqb", '['), ("lbrack", '['), ("bsol", '\\'), ("rsqb", ']'), ("rbrack", ']'), ("Hat", '^'),
    ("lowbar", '_'), ("UnderBar", '_'), ("grave", '`'), ("DiacriticalGrave", '`'), ("lcub", '{'), ("lbrace", '{'),
    ("verbar", '|'), ("vert", '|'), ("VerticalLine", '|'), ("rcub", '}'), ("rbrace", '}'),
];
const BARE: &[&str] = &["amp", "AMP", "lt", "LT", "gt", "GT", "quot", "QUOT"];

fn decode_references(value: &str) -> String {
    let mut out = String::with_capacity(value.len());
    let mut rest = value;
    while let Some(amp) = rest.find('&') {
        out.push_str(&rest[..amp]);
        rest = &rest[amp + 1..];
        let (c, len) = reference(rest).unwrap_or(('&', 0));
        out.push(c);
        rest = &rest[len..];
    }
    out.push_str(rest);
    out
}

fn reference(after: &str) -> Option<(char, usize)> {
    if let Some(number) = after.strip_prefix('#') {
        let (hex, digits) = match number.strip_prefix(['x', 'X']) {
            Some(digits) => (true, digits),
            None => (false, number),
        };
        let len = digits.bytes().take_while(|b| if hex { b.is_ascii_hexdigit() } else { b.is_ascii_digit() }).count();
        if len == 0 {
            return None;
        }
        let radix = if hex { 16 } else { 10 };
        let code = digits[..len].chars().filter_map(|d| d.to_digit(radix)).fold(0u32, |n, d| (n * radix + d).min(0x11_0000));
        let c = char::from_u32(code).filter(|&c| c != '\0').unwrap_or('\u{fffd}');
        let semi = usize::from(digits[len..].starts_with(';'));
        return Some((c, 1 + usize::from(hex) + len + semi));
    }
    let name_len = after.bytes().take_while(u8::is_ascii_alphanumeric).count();
    let name = &after[..name_len];
    if after[name_len..].starts_with(';') {
        return REFERENCES.iter().find(|(n, _)| *n == name).map(|&(_, c)| (c, name_len + 1));
    }
    BARE.iter()
        .filter(|n| after.starts_with(**n))
        .find(|n| !after[n.len()..].starts_with(|c: char| c.is_ascii_alphanumeric() || c == '='))
        .and_then(|n| REFERENCES.iter().find(|(r, _)| r == n))
        .map(|&(n, c)| (c, n.len()))
}
```

### Links and images

A link or image keeps its address only when it is a web address, a mail
address or a relative one: an `http:`, `https:` or `mailto:` address, a
path, or a fragment. Anything else (`javascript:`, `data:`, `vbscript:`,
`file:` and every other scheme) is refused: a refused link shows its text
with no link, and a refused image shows its description as text.

An address is read as WebKit reads it (the WHATWG URL standard): tabs and
line breaks anywhere are dropped, and spaces and control characters at
either end; the scheme is a letter, then letters, digits, `+`, `-` and
`.`, up to a `:`. So `java\tscript:` is `javascript:`, and an address
whose `:` comes after a `/`, `?` or `#`, or after a character no scheme
holds, has no scheme and is relative. comrak has already turned
character references into characters (`&#106;avascript:` is
`javascript:`), so they hide nothing.

A path that starts with two slashes, `//host/…` (in either slash), is
refused too: from a file page it names a host, not a path. Every other
path is kept as written, an absolute one (`/etc/passwd`) as much as a
relative one (`../notes.md`): which folders a path may reach is the
local-file rule's (D88), enforced by the viewer when the page loads it
or the user follows it ("The viewer's reach"), not here.

```rust
fn is_web_address(url: &str) -> bool {
    let url: String = url.chars().filter(|c| !matches!(c, '\t' | '\n' | '\r')).collect();
    let url = url.trim_matches(|c: char| c <= ' ');
    if url.chars().take(2).filter(|c| matches!(c, '/' | '\\')).count() == 2 {
        return false;
    }
    match scheme(url) {
        Some(scheme) => ["http", "https", "mailto"].iter().any(|s| scheme.eq_ignore_ascii_case(s)),
        None => true,
    }
}

fn scheme(url: &str) -> Option<&str> {
    let end = url.find(':')?;
    let scheme = &url[..end];
    let mut chars = scheme.chars();
    let first = chars.next()?;
    let valid = first.is_ascii_alphabetic() && chars.all(|c| c.is_ascii_alphanumeric() || matches!(c, '+' | '-' | '.'));
    valid.then_some(scheme)
}
```

### Wiki links

A wiki link, `[[note]]`, opens the `.md` file of that name in the file's
own folder or below (D225, D88): `[[note]]` is `note.md` and
`[[notes/today]]` is `notes/today.md`; a target that already ends in
`.md` keeps its name. A part after `#` is a heading in that file, as the
heading's id would be made from its text ("Headings"), and
`[[#Heading]]` alone is a heading of this file. The target is resolved
from its text, not looked up on the disk, so a link to a file that isn't
there is still a link (Obsidian's search of every folder for a name is
not done).

A target that could leave the folder is refused and shows as its text: a
`..` part, an absolute path (`/`, `\`), or a `:` anywhere (a scheme or a
drive, `C:`). So is an empty part (`a//b`) and an empty target. Every
character but letters, digits and `-._~/` is percent-encoded, so a name
with `?`, `#` or a space is still one path.

```rust
fn wiki_href(target: &str) -> Option<String> {
    let (path, heading) = match target.split_once('#') {
        Some((path, heading)) => (path.trim(), Some(heading.trim())),
        None => (target.trim(), None),
    };
    let fragment = heading.map(|h| format!("#{}", Anchorizer::new().anchorize(h)));
    if path.is_empty() {
        return fragment;
    }
    let parts: Vec<&str> = path.split(['/', '\\']).collect();
    if path.contains(':') || parts.iter().any(|p| p.is_empty() || *p == "..") {
        return None;
    }
    let mut href = String::new();
    for byte in parts.join("/").bytes() {
        if byte.is_ascii_alphanumeric() || b"-._~/".contains(&byte) {
            href.push(char::from(byte));
        } else {
            let _ = write!(href, "%{byte:02X}");
        }
    }
    if !path.to_ascii_lowercase().ends_with(".md") {
        href.push_str(".md");
    }
    href.push_str(fragment.as_deref().unwrap_or(""));
    Some(href)
}
```

### Maths

`$…$` and `$$…$$` become MathML Core (D47), which WebKit draws as
mathematics with no script. The converter is math-core 0.9 (MIT,
LaTeX to MathML Core), with its default settings: no `\newcommand`
carried from one formula to the next, and an unknown command an error.
A formula it can't convert shows as its LaTeX, in a `code` element.

math-core writes MathML elements and attributes, with three exceptions:
`\textsc` writes a `span` with a `style` (small capitals) inside an
`mtext`, `\label` gives an equation's cell an `id`, and `\eqref` writes a
link to that id, `<a href="#…">`, inside an `mtext`. It has no `\href`, so
it links nowhere but within the page, and it escapes the formula's text;
the hostile fixture's check (`markdown.tests.md`) holds it to that.

```rust
fn write_maths(context: &mut Context<State>, tex: &str, display: bool) -> fmt::Result {
    let display = if display { MathDisplay::Block } else { MathDisplay::Inline };
    match context.user.maths.convert_with_local_state(tex, display) {
        Ok(result) => context.write_str(&result.mathml),
        Err(_) => {
            context.write_str("<code class=\"math\">")?;
            context.escape(tex)?;
            context.write_str("</code>")
        }
    }
}
```

### Front matter

Front matter shows as a small table, one row a key (D225). It is read as
YAML's simplest form, not parsed as YAML: a line `key: value` is a row;
an indented line, or one starting `-`, continues the row above it (a list
or a long value), shown on a line of its own; a line starting `#` is a
comment. Any other line is a row with no key. Values are text: nothing
in them is read as Markdown.

```rust
fn front_matter_rows(text: &str) -> Vec<(String, Vec<String>)> {
    let mut rows: Vec<(String, Vec<String>)> = Vec::new();
    let mut lines = text.lines().map(str::trim_end).skip_while(|l| l.is_empty());
    let _opening = lines.next();
    for line in lines {
        if line.trim() == "---" {
            break;
        }
        let continues = line.starts_with([' ', '\t', '-']);
        if line.trim().is_empty() || line.starts_with('#') {
            continue;
        }
        match rows.last_mut() {
            Some((_, values)) if continues => values.push(line.trim().to_string()),
            _ => match line.split_once(':') {
                Some((key, value)) => {
                    let value = value.trim();
                    let values = if value.is_empty() { Vec::new() } else { vec![value.to_string()] };
                    rows.push((key.trim().to_string(), values));
                }
                None => rows.push((String::new(), vec![line.trim().to_string()])),
            },
        }
    }
    rows
}

fn write_front_matter(context: &mut Context<State>, text: &str) -> fmt::Result {
    let rows = front_matter_rows(text);
    if rows.is_empty() {
        return Ok(());
    }
    context.cr()?;
    context.write_str("<table class=\"front-matter\">\n<tbody>\n")?;
    for (key, values) in rows {
        context.write_str("<tr><th>")?;
        context.escape(&key)?;
        context.write_str("</th><td>")?;
        for (n, value) in values.iter().enumerate() {
            if n > 0 {
                context.write_str("<br />")?;
            }
            context.escape(value)?;
        }
        context.write_str("</td></tr>\n")?;
    }
    context.write_str("</tbody>\n</table>\n")
}
```

## The viewer's reach

A Markdown page is shown in a view of its own, the Markdown viewer (W4,
D47; the view is the wrapper's, `wrapper/mod.md`). What that view may
load or open is decided here, as plain Rust: the local-file rule (D88),
a page reads its own folder and below, for images, and D225's links, a
`.md` file opens in the viewer and a web address as a new lane.

A Markdown page is a `file:` address whose file name ends in `.md`, in
any case (`is_markdown`). It is a web page in the navigator, `kind =
"page"` with that address, as a typed `file:` page always was: nothing
new is saved, and main opens such an address in the viewer
(`main.md`, "A Markdown page").

```rust
pub fn is_markdown(url: &str) -> bool {
    Url::parse(url).ok().filter(|u| u.scheme() == "file").and_then(|u| u.to_file_path().ok()).is_some_and(|p| is_md(&p))
}

pub fn is_md(path: &Path) -> bool {
    path.extension().is_some_and(|e| e.eq_ignore_ascii_case("md"))
}
```

### A new document

A new document (W5 task 5: the launcher's New Markdown card) is a
Markdown page with no file: titled "Untitled", as TextEdit, GNOME Text
Editor and Typora title one, and offered as `Untitled.md` by Save As…. It is a
web page in the navigator too, and needs an address, which is its
identity for the run: one file's pages share one text (E4), and the two
halves of a new document's split share one in the same way, by the
address they share. `new_document` is the address of the `n`th, on a
scheme of our own, `mako-new` (`is_new_document`). Anyone can write such
an address, so its scheme alone is no proof it is ours: main opens a page
as a new document only at an address its New Markdown made this run, and
the request policy refuses `mako-new:` to every navigation, typed,
dropped or a page's own (`viewer::check`; `main.md`, "A new document").
The address lives only in memory: the navigator's file never holds one
(`ui.md`, "The file": a new document's page is left out when the
navigator is written), the history records only `http`, `https` and
`file`, a favorite is one of those three too, and the bar shows a new
document's address as empty (`main.md`, "Telling the bar and the
pane"). So a new document doesn't outlive the run: its edits are lost at
quit, as any unsaved edits are (E5), and its page isn't restored.

```rust
pub const NEW_DOCUMENT: &str = "mako-new";

pub fn new_document(n: u64) -> String {
    format!("{NEW_DOCUMENT}:{n}")
}

pub fn is_new_document(url: &str) -> bool {
    Url::parse(url).is_ok_and(|u| u.scheme() == NEW_DOCUMENT)
}
```

### A page's source

Show Page Source (D294) opens a web page's source in a new lane: a page
of the browser's own holding the main resource's bytes as the engine
received them, shown as text. It is a web page in the navigator as a new
document is, and its address is its identity for the run, on a scheme of
our own, `mako-source` (`source_page`, `is_source`), which only main
makes, from the source it was handed: the request policy refuses
`mako-source:` to every navigation as it refuses `mako-new:`
(`viewer::check`, `Reason::PageSource`), and a page may not hand one to
the launcher or the bar (`ui::page_may_hand`). Like a new document's,
the address lives only in memory (`made_this_run`, which the navigator's
file, the history, the favorites, Reopen and the bar ask): the source is
the run's, and a relaunch doesn't bring the lane back.

```rust
pub const SOURCE: &str = "mako-source";

pub fn source_page(n: u64) -> String {
    format!("{SOURCE}:{n}")
}

pub fn is_source(url: &str) -> bool {
    Url::parse(url).is_ok_and(|u| u.scheme() == SOURCE)
}

pub fn made_this_run(url: &str) -> bool {
    is_new_document(url) || is_source(url)
}
```

### Addresses in the view

The view never loads a `file:` address. Its page and everything the page
asks for are served on a scheme of the browser's own, `mako-md`, on the
host `local`, by the wrapper's handler, which answers only what `Reach`
allows. A file's address there is its absolute path, as its `file:`
address writes it: `/home/u/notes/a.md` is
`mako-md://local/home/u/notes/a.md`. So the engine resolves a relative
image or link as it would against the `file:` address, and the handler
sees where it really points: `../x.png` from that page is
`/home/u/x.png`, outside the folder, and an absolute `/etc/passwd` is
`/etc/passwd`, not a file of the folder (with only the folder's own path
in the address, both would have been clamped into the folder, and loaded
a file the author didn't name).

```rust
pub const SCHEME: &str = "mako-md";
const HOST: &str = "local";
const ORIGIN: &str = "mako-md://local";
```

### What the page may load

`Reach` is one page's reach: its file, as named and as it resolved the
first time the page was read (`real`, symbolic links resolved), and its
folder, the file's own folder with symbolic links resolved
(`canonicalize`). A folder that can't be resolved (it was removed) is
kept as written, and then nothing in it resolves either, so nothing
loads.

`Reach::of` touches no disk: it is called on the browser's thread, when a
page opens (`main.md`), where a folder on a mount that has stopped
answering would hold the whole window. The folder and the file are
resolved the first time they are needed, which is on the view's
reader (`wrapper/mod.md`, "One reader per view"): the page's first read,
or a link or image judged. Each is resolved once and kept for the
page's life, so the file the page was first read from is the one every
later read must find (`render`).

A page whose address is already the file a link resolved to (one opened
behind and waiting, or opened in a page's place: `main.md`, "A Markdown
page") is reached as `judged`: its address was the file's real path when
the rule for links let it through, and must still be when the page is
read. If the name now leads elsewhere (the file was swapped for a
symbolic link to another file while the lane waited), the page is
refused (`moved`) and nothing of the file it leads to is read. A page the
user named (typed, dropped, picked) is not `judged`: its name may lead
elsewhere, as a dotfiles manager's links do (`render`).

A page's source is shown in the Markdown viewer's view (`Reach::source`),
the safest view the browser has for text it didn't write: it runs no
script (JavaScript off and a policy naming no script source), has no
message bridge, keeps no data, and loads only what its reach allows
(`wrapper/mod.md`, "The Markdown viewer"). The source is never parsed as
Markdown or HTML: it is escaped whole into one `pre` (`source_html`), so
the page's markup is shown, never run or drawn, and it names nothing for
the view to load. Its reach is a new document's (no file, no folder:
nothing of the disk is ever read), named `/Source.txt`, with its title
and its text; its read is that text. A source over `MAX_BYTES` (4 MiB,
the viewer's own limit) is never read into one: main refuses it by its
bytes (`main.md`, "The Develop menu"). A source that isn't UTF-8 is
shown with each bad byte as U+FFFD, as a Markdown file is: the page's
own character set isn't read, so a page in another one shows garbled
past ASCII.

A new document's reach (`Reach::new_document`) has no file and no
folder (`new`): it is named `/Untitled.md`, which gives the page its
address in the view (`mako-md://local/Untitled.md`) and Save As… its
name, and nothing of the disk is ever read for it. Its read is the empty
text (`read`), every file is refused before anything is opened (`local`:
an image; `link_file`: a link to a `.md` or a table file, which from a
file's page opens wherever it is, W6), and its title is
"Untitled" (`title`). So an image or a link in a new document reaches
the web only, as a link to a web address does from any page.

```rust
#[derive(Debug, Clone)]
pub struct Reach {
    file: PathBuf,
    parent: PathBuf,
    real: OnceLock<Option<PathBuf>>,
    folder: OnceLock<PathBuf>,
    page: String,
    judged: bool,
    new: bool,
    source: Option<(String, std::sync::Arc<str>)>,
}

impl Reach {
    pub fn of(url: &str) -> Option<Reach> {
        let file = Url::parse(url).ok().filter(|u| u.scheme() == "file")?.to_file_path().ok()?;
        let parent = file.parent()?.to_path_buf();
        let page = format!("{ORIGIN}{}", Url::from_file_path(&file).ok()?.path());
        Some(Reach { file, parent, real: OnceLock::new(), folder: OnceLock::new(), page, judged: false, new: false, source: None })
    }

    pub fn new_document() -> Reach {
        let (file, parent) = (PathBuf::from("/Untitled.md"), PathBuf::from("/"));
        let page = format!("{ORIGIN}/Untitled.md");
        Reach { file, parent, real: OnceLock::new(), folder: OnceLock::new(), page, judged: false, new: true, source: None }
    }

    pub fn source(title: &str, text: std::sync::Arc<str>) -> Reach {
        let (file, parent) = (PathBuf::from("/Source.txt"), PathBuf::from("/"));
        let page = format!("{ORIGIN}/Source.txt");
        let source = Some((title.to_string(), text));
        Reach { file, parent, real: OnceLock::new(), folder: OnceLock::new(), page, judged: false, new: true, source }
    }

    pub fn judged(self) -> Reach {
        Reach { judged: true, ..self }
    }

    pub fn is_judged(&self) -> bool {
        self.judged
    }

    pub fn is_new(&self) -> bool {
        self.new
    }

    pub fn moved(&self) -> bool {
        self.judged && self.real() != Some(self.file.as_path())
    }

    fn folder(&self) -> &Path {
        self.folder.get_or_init(|| self.parent.canonicalize().unwrap_or_else(|_| self.parent.clone()))
    }

    fn real(&self) -> Option<&Path> {
        self.real.get_or_init(|| self.file.canonicalize().ok()).as_deref()
    }

    pub fn page(&self) -> &str {
        &self.page
    }

    pub fn file(&self) -> &Path {
        &self.file
    }
}
```

`local` reads an address of the view as a file of the folder: the path it
names (`named`), the file it really is (`real`), and that file, open. Each
step refuses:

- **Not ours.** Any address but `mako-md://local/…`, with no port, user
  or password.
- **A query** (`?…`). The handler answers by path, so `pic.png?1` and
  `pic.png?2` would be one file to it and two to the engine, which loads
  and holds each: a page could make one large image cost as much as it
  liked. A query is refused, so one path has one answer.
- **Out of the folder by its name.** The path is percent-decoded, as
  `file:` paths are (`Url::to_file_path`), and then any `..` or `.` part
  is refused, so `%2e%2e/` and `..%2f` (decoded, `../`) are refused even
  if the engine left them in. WebKit already resolves `..` and `%2e%2e`
  before it asks (the WHATWG URL standard), so this is a second check.
- **Not there.** The file is opened (`open_in`); one that can't be is
  refused.
- **Out of the folder by where it leads.** The file is judged by what was
  opened, not by its name: the opened file's own path (`fd_path`, which
  the system gives for an open file, with every symbolic link resolved)
  must be in the resolved folder or below, and it must be a plain file.
  A symbolic link inside the folder that leads out of it
  (`pic.png → /etc/passwd`, or a linked folder) is refused; one that
  leads to another file of the folder is followed, and judged as that
  file (an image's type is the file it leads to). Because what is read is
  the file that was judged, a link swapped in after the check and before
  the read changes nothing: the read is of the file already open.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Refusal {
    NotOurs,
    Query,
    Outside,
    NotFound,
    NotImage,
    NotMarkdown,
    Scheme,
    Frame,
    TooLarge,
    Budget,
    Unasked,
    Unreadable,
    Busy,
    Moved,
}

impl Reach {
    fn named(&self, address: &str) -> Result<PathBuf, Refusal> {
        let url = Url::parse(address).map_err(|_| Refusal::NotOurs)?;
        let ours = url.scheme() == SCHEME && url.host_str() == Some(HOST) && url.port().is_none();
        if !ours || !url.username().is_empty() || url.password().is_some() {
            return Err(Refusal::NotOurs);
        }
        if url.query().is_some() {
            return Err(Refusal::Query);
        }
        let named = Url::parse(&format!("file://{}", url.path()))
            .ok()
            .and_then(|f| f.to_file_path().ok())
            .ok_or(Refusal::Outside)?;
        if named.components().any(|c| !matches!(c, Component::RootDir | Component::Normal(_))) {
            return Err(Refusal::Outside);
        }
        Ok(named)
    }

    fn local(&self, address: &str) -> Result<(PathBuf, File, PathBuf), Refusal> {
        let named = self.named(address)?;
        if self.new {
            return Err(Refusal::NotFound);
        }
        let (file, real) = open_in(self.folder(), &named)?;
        Ok((named, file, real))
    }
}
```

`open_in` opens a file for reading, bounded by `folder`, and judges it by
what was opened. Three rules hold whatever the disk does between steps:

- **Nothing outside the folder is opened.** The name is resolved first
  (`canonicalize`), and one that leads out of the folder is refused
  before anything is opened. The resolved path, taken relative to the
  folder, is then opened by the system with the folder as its bound
  (`open_beneath`), so a link swapped in after the check still can't
  lead out: the system refuses to leave the folder while it walks the
  path.
- **Only a plain file is opened for reading.** A device can do something
  when it is opened, a named pipe can wait for a writer, and either can
  be read without end, so neither may be: what the path names is held
  first without being opened for reading, checked to be a plain file,
  and only then opened, without blocking (`O_NONBLOCK`) and never as the
  process's terminal (`O_NOCTTY`). A folder that holds devices (`/`
  itself, or `/dev`) never opens one: `/dev/zero` is refused as
  `NotFound`, as a missing file is.
- **What is read is what was judged.** The opened file's own path from
  the system (`fd_path`, every symbolic link resolved) must be in the
  folder or below. The file is returned open, and every read is of it.

```rust
pub fn open_in(folder: &Path, named: &Path) -> Result<(File, PathBuf), Refusal> {
    let resolved = named.canonicalize().map_err(|_| Refusal::NotFound)?;
    let inside = resolved.strip_prefix(folder).map_err(|_| Refusal::Outside)?;
    let file = open_beneath(folder, inside)?;
    let real = fd_path(&file).ok_or(Refusal::NotFound)?;
    if !real.starts_with(folder) {
        return Err(Refusal::Outside);
    }
    Ok((file, real))
}

fn plain(file: &File) -> Result<(), Refusal> {
    if file.metadata().is_ok_and(|m| m.is_file()) { Ok(()) } else { Err(Refusal::NotFound) }
}
```

On Linux, `open_beneath` opens the folder, then the path inside it with
`openat2` (Linux 5.6): `RESOLVE_BENEATH` refuses any step out of the
folder (a `..` above it, an absolute symbolic link, a link that leads
out), and `RESOLVE_NO_MAGICLINKS` refuses the `/proc` links that lead
anywhere. It opens with `O_PATH`, which holds the file without opening it
(a device's driver isn't called; `open(2)`), so the file is checked
(`plain`, by `fstat`) before anything reads it. A plain file is then
opened for reading through its own `/proc/self/fd` entry, which is the
held file itself and can't be swapped, and checked again to be the same
file (its device and inode).

A kernel without `openat2` (`ENOSYS`: before 5.6, or a sandbox that
filters it) gets `walk_beneath` instead: the path is opened one part at
a time from the folder, each with `O_NOFOLLOW`, so no symbolic link is
followed at all. The path was resolved first, so a file of the folder
has none in it; one that appears after the check is refused.

```rust
#[cfg(target_os = "linux")]
fn open_beneath(folder: &Path, inside: &Path) -> Result<File, Refusal> {
    use std::os::unix::fs::{MetadataExt as _, OpenOptionsExt as _};
    let dir = std::fs::OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_PATH | libc::O_DIRECTORY)
        .open(folder)
        .map_err(|_| Refusal::NotFound)?;
    let held = match openat2_beneath(&dir, inside) {
        Err(e) if e.raw_os_error() == Some(libc::ENOSYS) => walk_beneath(&dir, inside),
        Err(e) if matches!(e.raw_os_error(), Some(libc::EXDEV | libc::ELOOP)) => Err(Refusal::Outside),
        held => held.map_err(|_| Refusal::NotFound),
    }?;
    plain(&held)?;
    let file = reopen(&held).map_err(|_| Refusal::NotFound)?;
    let (a, b) = (held.metadata().map_err(|_| Refusal::NotFound)?, file.metadata().map_err(|_| Refusal::NotFound)?);
    if (a.dev(), a.ino()) != (b.dev(), b.ino()) {
        return Err(Refusal::NotFound);
    }
    Ok(file)
}

#[cfg(target_os = "linux")]
fn openat2_beneath(dir: &File, inside: &Path) -> std::io::Result<File> {
    use std::os::fd::{AsRawFd as _, FromRawFd as _};
    use std::os::unix::ffi::OsStrExt as _;
    let name = std::ffi::CString::new(inside.as_os_str().as_bytes()).map_err(|_| std::io::ErrorKind::InvalidInput)?;
    // SAFETY: `open_how` is plain integers, for which all zeros is valid (and the kernel's default for each).
    let mut how: libc::open_how = unsafe { std::mem::zeroed() };
    how.flags = (libc::O_PATH | libc::O_CLOEXEC) as u64;
    how.resolve = libc::RESOLVE_BENEATH | libc::RESOLVE_NO_MAGICLINKS;
    // SAFETY: `name` is NUL-terminated, `how` is an `open_how` of the size given, and both outlive the call.
    let fd = unsafe {
        libc::syscall(libc::SYS_openat2, dir.as_raw_fd(), name.as_ptr(), &raw const how, std::mem::size_of::<libc::open_how>())
    };
    if fd < 0 {
        return Err(std::io::Error::last_os_error());
    }
    // SAFETY: the call returned a new descriptor, which nothing else owns.
    Ok(unsafe { File::from_raw_fd(fd as libc::c_int) })
}

#[cfg(target_os = "linux")]
fn walk_beneath(dir: &File, inside: &Path) -> Result<File, Refusal> {
    use std::os::fd::{AsRawFd as _, FromRawFd as _};
    use std::os::unix::ffi::OsStrExt as _;
    let parts: Vec<_> = inside.components().collect();
    if parts.is_empty() || parts.iter().any(|c| !matches!(c, Component::Normal(_))) {
        return Err(Refusal::NotFound);
    }
    let mut at: Option<File> = None;
    for (n, part) in parts.iter().enumerate() {
        let last = n + 1 == parts.len();
        let name = std::ffi::CString::new(part.as_os_str().as_bytes()).map_err(|_| Refusal::NotFound)?;
        let flags = libc::O_PATH | libc::O_NOFOLLOW | libc::O_CLOEXEC | if last { 0 } else { libc::O_DIRECTORY };
        let from = at.as_ref().unwrap_or(dir).as_raw_fd();
        // SAFETY: `name` is NUL-terminated and outlives the call; `from` is an open descriptor.
        let fd = unsafe { libc::openat(from, name.as_ptr(), flags) };
        if fd < 0 {
            return Err(Refusal::NotFound);
        }
        // SAFETY: the call returned a new descriptor, which nothing else owns.
        at = Some(unsafe { File::from_raw_fd(fd) });
    }
    at.ok_or(Refusal::NotFound)
}

#[cfg(target_os = "linux")]
fn reopen(held: &File) -> std::io::Result<File> {
    use std::os::fd::AsRawFd as _;
    use std::os::unix::fs::OpenOptionsExt as _;
    std::fs::OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NONBLOCK | libc::O_NOCTTY)
        .open(format!("/proc/self/fd/{}", held.as_raw_fd()))
}
```

On macOS (unchecked: written from Apple's `open(2)` and `fcntl(2)`, and
not yet built or run there), the resolved path is checked to be a plain
file without following it (`symlink_metadata`), so a device is never
opened, and then opened with `O_NOFOLLOW_ANY` (no symbolic link
anywhere in the path; macOS 11), without blocking and never as the
terminal, and checked again (`plain`); `open_in` then checks its path
(`F_GETPATH`). macOS has no `O_PATH`, so a plain file swapped for a
device node between the check and the open would be opened: making a
device node takes the administrator, and the file is still refused
before it is read.

```rust
#[cfg(target_os = "macos")]
fn open_beneath(folder: &Path, inside: &Path) -> Result<File, Refusal> {
    use std::os::unix::fs::OpenOptionsExt as _;
    let path = folder.join(inside);
    if !std::fs::symlink_metadata(&path).is_ok_and(|m| m.file_type().is_file()) {
        return Err(Refusal::NotFound);
    }
    let file = std::fs::OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW_ANY | libc::O_NONBLOCK | libc::O_NOCTTY)
        .open(&path)
        .map_err(|_| Refusal::NotFound)?;
    plain(&file)?;
    Ok(file)
}
```

`fd_path` is an open file's own path, as the system knows it. On Linux it
is the link `/proc/self/fd/N`, which the kernel resolves to the opened
file's path. On macOS it is `fcntl(F_GETPATH)`, which writes the path into
a buffer of `MAXPATHLEN` bytes (Apple's `fcntl(2)`); unchecked: written
from Apple's documentation, and not yet built or run on macOS, nor checked
to give the same form of a path as `canonicalize` (both should give
`/private/var/…` for `/var/…`). A file with more than one hard link has
more than one path, and `F_GETPATH` names one of them, which need not be
the one opened: a file of the folder that also has a name outside it can
be refused as `Outside`. That fails safe: a file is refused, never let
out.

```rust
#[cfg(target_os = "linux")]
fn fd_path(file: &File) -> Option<PathBuf> {
    use std::os::fd::AsRawFd as _;
    std::fs::read_link(format!("/proc/self/fd/{}", file.as_raw_fd())).ok()
}

#[cfg(target_os = "macos")]
fn fd_path(file: &File) -> Option<PathBuf> {
    use std::os::fd::AsRawFd as _;
    use std::os::unix::ffi::OsStrExt as _;
    let mut buf = vec![0u8; libc::PATH_MAX as usize];
    // SAFETY: F_GETPATH writes at most MAXPATHLEN (= PATH_MAX, 1024) bytes, NUL included, into `buf`.
    if unsafe { libc::fcntl(file.as_raw_fd(), libc::F_GETPATH, buf.as_mut_ptr()) } == -1 {
        return None;
    }
    let len = buf.iter().position(|&b| b == 0)?;
    Some(PathBuf::from(std::ffi::OsStr::from_bytes(&buf[..len])))
}
```

`is_page` says whether an address is the page itself (with any fragment,
but no query): the file it names is the page's file, compared as named,
so a page opened through a linked folder is still itself.

```rust
impl Reach {
    pub fn is_page(&self, address: &str) -> bool {
        self.named(address).is_ok_and(|n| n == self.file)
    }
}
```

An image loads when it is a file of the folder whose resolved name ends
in an image's extension; it is served with that type. Nothing else of the
folder is served: not another Markdown file, a text file or a page, so
the view can read only images, whatever the HTML asks for. The image is
returned open, with its resolved path: it is read from that open file.

```rust
impl Reach {
    pub fn image(&self, address: &str) -> Result<(File, PathBuf, &'static str), Refusal> {
        let (_, file, real) = self.local(address)?;
        let kind = image_type(&real).ok_or(Refusal::NotImage)?;
        Ok((file, real, kind))
    }
}

pub fn image_type(path: &Path) -> Option<&'static str> {
    let ext = path.extension()?.to_str()?.to_ascii_lowercase();
    Some(match ext.as_str() {
        "png" => "image/png",
        "jpg" | "jpeg" => "image/jpeg",
        "gif" => "image/gif",
        "webp" => "image/webp",
        "avif" => "image/avif",
        "bmp" => "image/bmp",
        "ico" => "image/x-icon",
        "svg" => "image/svg+xml",
        _ => return None,
    })
}
```

An SVG is served as an image only: the view loads it from an `img`
element, where an SVG's scripts never run, and a link to it is refused
below, so it never opens as a document.

### What a click may open

`link` judges a navigation of the view, which with no script is a link
the user followed (or the page's own first load):

- **The page itself** (`Here`): its first load, or a link to a heading of
  it (`#id`); the view goes ahead.
- **Another `.md` file anywhere** (`Markdown`), in the folder or out of
  it (the Human, 2026-12-05 06:47: a Markdown page runs no script, so
  nothing can steer the user's click; this changes D231's "its own folder
  and below"), named `.md` both as written and as resolved, and a plain
  file once resolved (`opens_anywhere`): it opens in the viewer, in this
  page's place, as the `file:` address of the file it resolved to, so
  what opens is the file that was judged, not whatever its name leads to
  by then, and it is checked again as it opens (`Reach::judged`). That
  page's own reach for images is then its own folder (D88).
- **A table file anywhere** (`Table`): a CSV, TSV, Parquet or Arrow IPC
  file (`grid::opens_by_itself`), named so both as written and as resolved,
  in the folder or out of it, under the rule for a local page's clicked
  links (D232 as extended, the Human, 2026-12-04; `opens_anywhere`,
  below): it opens in the grid in this page's place, as the `file:`
  address of the file it resolved to, and is checked again as it opens
  (`main.md`, "A table").
- **A web address** (`Web`), `http:` or `https:`: it opens as a new lane
  at the top (D225, D217), checked there as a typed address is.
- **Anything else** (`Refused`): a file that is neither Markdown nor a
  table (a `.txt`, a `.html`, an
  image), a missing file, an address with a query, a `mailto:` or any
  other scheme. The view stays where it is.

The navigation handler runs on the browser's thread and must answer at
once, so the judgement comes in two parts. `link_now` is everything that
needs no disk: the page itself, a web address, another scheme, and an
address refused by its name alone; its answer is the whole judgement.
Where it has none (`None`), the address names a file of the folder that
must be opened to be judged, and the view doesn't go ahead whatever the
answer: `link` (`link_now`, then the file opened, `link_file`) is asked
on the view's reader thread, and what it says decides only whether the file opens in the
viewer or the bar says it was refused.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Link {
    Here,
    Markdown(String),
    Table(String),
    Web(String),
    Refused(Refusal),
}

impl Reach {
    pub fn link(&self, address: &str) -> Link {
        self.link_now(address).unwrap_or_else(|| self.link_file(address))
    }

    pub fn link_now(&self, address: &str) -> Option<Link> {
        if self.is_page(address) {
            return Some(Link::Here);
        }
        let Ok(url) = Url::parse(address) else { return Some(Link::Refused(Refusal::NotOurs)) };
        if matches!(url.scheme(), "http" | "https") {
            return Some(Link::Web(url.to_string()));
        }
        if url.scheme() != SCHEME {
            return Some(Link::Refused(Refusal::Scheme));
        }
        if let Err(why) = self.named(address) {
            return Some(Link::Refused(why));
        }
        None
    }

    fn link_file(&self, address: &str) -> Link {
        if self.new {
            return Link::Refused(Refusal::NotFound);
        }
        if let Some(named) = self.named(address).ok().filter(|n| crate::grid::opens_by_itself(n)) {
            return match opens_anywhere(&named, crate::grid::opens_by_itself) {
                Ok(file) => Link::Table(file),
                Err(why) => Link::Refused(why),
            };
        }
        if let Some(named) = self.named(address).ok().filter(|n| is_md(n)) {
            return match opens_anywhere(&named, is_md) {
                Ok(file) => Link::Markdown(file),
                Err(why) => Link::Refused(why),
            };
        }
        match self.local(address) {
            Ok(_) => Link::Refused(Refusal::NotMarkdown),
            Err(why) => Link::Refused(why),
        }
    }
}
```

### From a local web page

A local web page (a `file:` page in a web page's view) may open a `.md`
file in the viewer too, wherever the file is: a link the user clicks on
a local page opens a Markdown or table file anywhere, as in familiar
browsers (D88 as changed, the Human's ruling of 2026-12-05 06:22, (a);
`opens_from`). Only the page
itself opens one, from a link the user followed (`followed`): never a
frame, and never the page's own script (`Frame`). Otherwise a frame or a
script of any local page could put a file from anywhere on the disk in
the page's place. The wrapper says which navigations were followed links
of the page (`wrapper/mod.md`, `judge`). On macOS that can't be told
from a link the page's script clicks, so there a script of the page can
open a `.md` or a table of its folder or below; one outside its folder
WebKit itself drops there before it asks (`wrapper/mod.md`, `judge`).
The page must be a local one: a web page's link opens no file
(`Outside`).

The file must be named `.md` as written and as resolved, and be a plain
file once resolved (`opens_anywhere`); it opens as the `file:` address
of the file it resolved to, as a Markdown page's link does, and is
checked again as it opens (`Reach::judged`). Its own reach is then its
own folder.

A refusal for `followed` needs no disk, so the wrapper asks it on the
browser's thread; any other answer opens files and is asked on the view's reader thread
(`wrapper/mod.md`, `judge`).

A local page's link to a table file (`grid::opens_by_itself`: a CSV,
TSV, Parquet or Arrow IPC file) is judged by the same rule, to open in the
grid in the page's place (W6): `opens_from_as` is `opens_from` with the
kind of file asked for, which the name must have as written and as
resolved (`NotMarkdown` otherwise, the refusal's name kept from W4).

`behind_file` judges a local page's link opened behind to a file that is
neither Markdown nor a table, where that must be in the page's folder or
below (`wrapper/mod.md`, `judge`): by where both really are, the page's
folder resolved (`Reach::folder`), and the link's path decoded and
resolved, every `..` and symbolic link followed. It gives the `file:`
address of the file it resolved to, so the lane's load reads that
file's own folder, never one above the page's. A file out of the folder
(`Outside`), one that isn't there (`NotFound`), and a folder or
anything else that isn't a plain file (`NotMarkdown`, of another kind:
a link to the page's own folder, `./`, whose read access would be the
folder above), are refused, and so is any link from a page that isn't
local. It reads the disk, so the wrapper asks it on the view's reader.

`still_itself` is that lane's check as it loads, the same as a Markdown
or table lane's (`Reach::moved`): its address, the file's real path when
it was judged, must still be the real path of a plain file, or it is
refused (`Moved`: its name now leads to another file, a folder of its
path swapped for a symbolic link, say; `NotFound`; `NotMarkdown`). A
file put in its place under the same name is read, as for a Markdown
lane. It reads the disk too, and main asks it off its thread
(`main.md`, `open_page`).

`opens_anywhere` opens a linked file wherever it is, bounded by the
folder it resolves to, by the same steps as a file of a page's folder
(`open_in`): only a plain file, judged by what was opened, which must be
the file the name resolved to, of the kind asked for as named and as
resolved. It gives the `file:` address of the resolved file.

```rust
pub fn opens_from(page: Option<&str>, target: &str, followed: bool) -> Result<String, Refusal> {
    opens_from_as(page, target, followed, is_md)
}

pub fn opens_from_as(page: Option<&str>, target: &str, followed: bool, kind: fn(&Path) -> bool) -> Result<String, Refusal> {
    if !followed {
        return Err(Refusal::Frame);
    }
    page.and_then(Reach::of).ok_or(Refusal::Outside)?;
    let named = Url::parse(target).ok().filter(|u| u.scheme() == "file").and_then(|u| u.to_file_path().ok());
    let named = named.ok_or(Refusal::Scheme)?;
    opens_anywhere(&named, kind)
}

pub fn behind_file(page: &str, target: &str) -> Result<String, Refusal> {
    let folder = Reach::of(page).ok_or(Refusal::Outside)?.folder().to_path_buf();
    let named = Url::parse(target).ok().filter(|u| u.scheme() == "file").and_then(|u| u.to_file_path().ok());
    let real = named.ok_or(Refusal::Scheme)?.canonicalize().map_err(|_| Refusal::NotFound)?;
    if !real.starts_with(&folder) {
        return Err(Refusal::Outside);
    }
    if !std::fs::metadata(&real).is_ok_and(|m| m.is_file()) {
        return Err(Refusal::NotMarkdown);
    }
    Url::from_file_path(&real).map(String::from).map_err(|()| Refusal::Outside)
}

pub fn still_itself(url: &str) -> Result<(), Refusal> {
    let path = Url::parse(url).ok().filter(|u| u.scheme() == "file").and_then(|u| u.to_file_path().ok());
    let path = path.ok_or(Refusal::Scheme)?;
    let real = path.canonicalize().map_err(|_| Refusal::NotFound)?;
    if real != path {
        return Err(Refusal::Moved);
    }
    if !std::fs::metadata(&real).is_ok_and(|m| m.is_file()) {
        return Err(Refusal::NotMarkdown);
    }
    Ok(())
}

pub fn opens_anywhere(named: &Path, kind: fn(&Path) -> bool) -> Result<String, Refusal> {
    let resolved = named.canonicalize().map_err(|_| Refusal::NotFound)?;
    let folder = resolved.parent().ok_or(Refusal::NotFound)?;
    let (_, real) = open_in(folder, named)?;
    if real != resolved {
        return Err(Refusal::NotFound);
    }
    if !(kind(named) && kind(&real)) {
        return Err(Refusal::NotMarkdown);
    }
    Url::from_file_path(&real).map(String::from).map_err(|()| Refusal::Outside)
}
```

### The page

`render` reads the file and makes the page the view shows: `to_html`'s
HTML inside a document of ours, titled with the file's name. The wrapper
calls it off the browser's thread, since a hostile megabyte takes about
a second ("The `:::` guard"). A file larger than `MAX_BYTES` (4 MiB) is
not read: the page says it is too large to show, so no file holds a
thread for long. A file that can't be read says so, and so does one that
is no longer the file the page was first read from: the file is opened
by `open_in`, bounded by the folder of the file it resolved to, and read
only if what was opened is that file (`real`), so a name swapped for a
link to another file after the page was first read reads nothing. So the
page is a plain file too, as a link's file and an image are: a named
pipe or a device (a page that is a link to `/dev/zero`) is never read,
and a device never opened. The bound is the resolved file's own folder,
not the page's: a page that is itself a link to a file elsewhere (a
dotfiles manager's) is shown, as the file the user opened. Text that isn't UTF-8 is read with each bad byte as
U+FFFD, as browsers show a text file. `render_and_links` gives the
page's links with their text too (`to_html_and_links`).

A page being edited (W5) is rendered from its text instead
(`render_text_and_links`): the editor's text, held in Rust, with the same
page around it, and no file read.

A `judged` page whose name now leads elsewhere (`moved`) is not
rendered: `refused_page` says it was refused, and `Serving` answers it
as such (`Answer::Moved`).

```rust
pub const MAX_BYTES: u64 = 4 << 20;

impl Reach {
    pub fn title(&self) -> String {
        if let Some((title, _)) = &self.source {
            return title.clone();
        }
        if self.new {
            return "Untitled".to_string();
        }
        self.file.file_name().map_or_else(String::new, |n| n.to_string_lossy().into_owned())
    }

    pub fn render(&self) -> String {
        self.render_and_links().0
    }

    pub fn render_and_links(&self) -> (String, Vec<(String, String)>) {
        if let Some((title, text)) = &self.source {
            return (source_html(title, text), Vec::new());
        }
        let (body, links) = match self.read() {
            Read::Bytes(bytes) => to_html_and_links(&String::from_utf8_lossy(&bytes)),
            Read::TooLarge => ("<p>This file is too large to show: it is over 4 MB.</p>\n".to_string(), Vec::new()),
            Read::Unreadable => ("<p>This file couldn't be read.</p>\n".to_string(), Vec::new()),
        };
        (page_html(&self.title(), &body), links)
    }

    pub fn read(&self) -> Read {
        if let Some((_, text)) = &self.source {
            return Read::Bytes(text.as_bytes().to_vec());
        }
        if self.new {
            return Read::Bytes(Vec::new());
        }
        match self.opened().map(|file| read_capped(file, MAX_BYTES)) {
            Some(Ok(Some(bytes))) => Read::Bytes(bytes),
            Some(Ok(None)) => Read::TooLarge,
            _ => Read::Unreadable,
        }
    }
}

#[derive(Debug, PartialEq, Eq)]
pub enum Read {
    Bytes(Vec<u8>),
    TooLarge,
    Unreadable,
}

impl Reach {
    pub fn render_text_and_links(&self, text: &str) -> (String, Vec<(String, String)>) {
        let (body, links) = to_html_and_links(text);
        (page_html(&self.title(), &body), links)
    }

    pub fn refused_page(&self) -> String {
        page_html(&self.title(), "<p>This file was refused: its name now leads to another file.</p>\n")
    }
}
```

`read` is the file's bytes as `render` reads them, by the same steps and
bounds, or why there are none: the editor reads its text with it (W5),
on the view's reader, so a file is edited by the rules it is shown by.

`opened` is the open `read` makes: the page's file, opened bounded by the folder of
the file it resolved to, or nothing if what was opened is not that file
(`real`). The grid's reader opens a `judged` table file with it too
(`grid.md`, "The reader"), so a table lane made from a link is held to
the same rule as a Markdown one.

```rust
impl Reach {
    pub fn opened(&self) -> Option<File> {
        let real = self.real()?;
        let (file, at) = open_in(real.parent()?, &self.file).ok()?;
        (at == real).then_some(file)
    }
}
```

`read_capped` reads whole what it is given, or `None` if that holds more
than `max` bytes; it reads at most one byte past `max`, so a file that
grows while it is read is caught too. The viewer's images are read with
it as well.

```rust
pub fn read_capped(from: impl std::io::Read, max: u64) -> std::io::Result<Option<Vec<u8>>> {
    let mut bytes = Vec::new();
    from.take(max + 1).read_to_end(&mut bytes)?;
    Ok((bytes.len() as u64 <= max).then_some(bytes))
}
```

The document holds the policy the view is served with (`CSP`, below) in a
`meta` element as well, so it holds even where an engine took no header
from the handler; no referrer, so an image from the web isn't told the
file's path (the page's address is its path); both colour schemes,
following the system; and our one style sheet, `STYLE`, the only styles
a page has. The file's own HTML was cleaned by `to_html`, which keeps no
`style` or `class`, so it has no styles or scripts of its own.

The look is the Sidebar's (`assets/chrome/pane.html`): its greys for the
text, the muted text, the lines and the selection, on a plain page, in
light and dark, and no other colour (`tests/no_colour.rs`,
`the_markdown_viewer_names_no_colour`). The text is the system's own
font, code its monospace, in a centred column 60 characters wide. Links
are underlined in grey, not coloured. GitHub's callouts are told apart
by a glyph rather than by colour (a note's i and a tip's ✓ in a ring,
an important one's ! in a box, a warning's ! and a caution's ✕ filled),
and a task list's boxes are drawn by the sheet, empty or filled, not as
the engine's controls. The tags raw HTML may keep ("Raw HTML") are
drawn in the same greys: a `kbd` as a key, outlined, and a `mark`'s
highlight the selection's grey, not the engine's yellow. The sheet loads
nothing: no web font, image or other sheet, so a page's look needs
nothing from outside the browser.

```rust
const STYLE: &str = r#"
:root { color-scheme: light dark;
  --bg: #ffffff; --text: #1e1e1e; --muted: #5f5f5f; --line: #dcdcdc; --rule: #b4b4b4;
  --tint: #f4f4f4; --tint-strong: #e6e6e6; --select: #d2d2d2; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #1b1b1b; --text: #ededed; --muted: #a4a4a4; --line: #363636; --rule: #5a5a5a;
    --tint: #262626; --tint-strong: #333333; --select: #484848; }
}
* { box-sizing: border-box; }
html { background: var(--bg); color: var(--text); }
body { margin: 0; font: 16px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, system-ui, sans-serif;
  -webkit-text-size-adjust: 100%; overflow-wrap: break-word; }
::selection { background: var(--select); color: var(--text); }
main { max-width: calc(60ch + 48px); margin: 0 auto; padding: 40px 24px 96px; }
main > :first-child { margin-top: 0; }
p, ul, ol, dl, blockquote, pre, table, .markdown-alert, math[display="block"] { margin: 0 0 1em; }
h1, h2, h3, h4, h5, h6 { margin: 1.8em 0 0.6em; font-weight: 600; line-height: 1.25; }
h1 { font-size: 1.75em; letter-spacing: -0.01em; }
h2 { font-size: 1.375em; padding-bottom: 0.3em; border-bottom: 1px solid var(--line); }
h3 { font-size: 1.125em; }
h4 { font-size: 1em; }
h5, h6 { font-size: 0.8125em; letter-spacing: 0.05em; text-transform: uppercase; color: var(--muted); }
a { color: inherit; text-decoration: underline; text-decoration-color: var(--rule);
  text-decoration-thickness: 1px; text-underline-offset: 0.18em; }
a:hover { text-decoration-color: currentColor; }
a:focus-visible { outline: 2px solid var(--text); outline-offset: 2px; border-radius: 2px; }
strong { font-weight: 600; }
del { color: var(--muted); }
sub, sup { font-size: 0.75em; line-height: 0; }
hr { height: 0; margin: 2em 0; border: 0; border-top: 1px solid var(--line); }
ul, ol { padding-left: 1.6em; }
li + li, li > ul, li > ol { margin-top: 0.25em; }
li > ul, li > ol { margin-bottom: 0; }
ul:has(> li > input[type="checkbox"]:first-child) { padding-left: 0.2em; list-style: none; }
input[type="checkbox"] { -webkit-appearance: none; appearance: none; width: 0.95em; height: 0.95em; margin: 0 0.45em 0 0;
  vertical-align: -0.12em; border: 1.5px solid var(--muted); border-radius: 3px; background: transparent; opacity: 1; }
input[type="checkbox"]:checked { border-color: var(--text); background: var(--text); box-shadow: inset 0 0 0 2px var(--bg); }
code, pre, kbd, samp { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, "DejaVu Sans Mono", monospace; }
code { padding: 0.1em 0.35em; border-radius: 4px; background: var(--tint-strong); font-size: 0.875em;
  -webkit-box-decoration-break: clone; box-decoration-break: clone; }
pre { padding: 12px 16px; overflow-x: auto; border: 1px solid var(--line); border-radius: 8px; background: var(--tint);
  font-size: 0.875em; line-height: 1.5; white-space: pre; overflow-wrap: normal; }
pre code { padding: 0; border-radius: 0; background: none; font-size: 1em; }
kbd { padding: 0.1em 0.4em; border: 1px solid var(--rule); border-radius: 4px; box-shadow: inset 0 -1px 0 var(--rule);
  font-size: 0.8125em; }
mark { background: var(--select); color: inherit; }
details { margin: 0 0 1em; }
summary { cursor: pointer; }
blockquote { padding: 0 0 0 1em; border-left: 3px solid var(--rule); color: var(--muted); }
blockquote > :last-child, .markdown-alert > :last-child, li > :last-child, dd > :last-child { margin-bottom: 0; }
.markdown-alert { padding: 10px 16px 12px; border-left: 3px solid var(--rule); border-radius: 4px 8px 8px 4px;
  background: var(--tint); }
.markdown-alert-warning, .markdown-alert-caution { border-left-color: var(--text); background: var(--tint-strong); }
.markdown-alert-title { display: flex; align-items: center; gap: 0.5em; margin: 0 0 0.35em; font-size: 0.8125em;
  font-weight: 600; letter-spacing: 0.05em; text-transform: uppercase; }
.markdown-alert-title::before { flex: none; display: inline-flex; align-items: center; justify-content: center;
  width: 1.5em; height: 1.5em; border: 1.5px solid currentColor; border-radius: 50%;
  font-size: 0.9em; line-height: 1; letter-spacing: 0; text-transform: none; }
.markdown-alert-note .markdown-alert-title::before { content: "i"; font-family: Georgia, serif; font-style: italic; }
.markdown-alert-tip .markdown-alert-title::before { content: "\2713"; }
.markdown-alert-important .markdown-alert-title::before { content: "!"; border-radius: 4px; }
.markdown-alert-warning .markdown-alert-title::before { content: "!"; background: var(--text); color: var(--bg);
  border-color: var(--text); }
.markdown-alert-caution .markdown-alert-title::before { content: "\2715"; background: var(--text); color: var(--bg);
  border-color: var(--text); border-radius: 4px; }
table { display: block; width: max-content; max-width: 100%; overflow-x: auto; border-collapse: collapse;
  font-variant-numeric: tabular-nums; }
th, td { padding: 0.4em 1em 0.4em 0; border-bottom: 1px solid var(--line); vertical-align: top; }
th:not([align]) { text-align: left; }
th:last-child, td:last-child { padding-right: 0; }
thead th { border-bottom-color: var(--rule); font-weight: 600; }
table.front-matter { margin: 0 0 2em; font-size: 0.8125em; line-height: 1.45; color: var(--muted); }
table.front-matter th, table.front-matter td { padding: 0.25em 1.5em 0.25em 0; border-bottom: 1px solid var(--line); }
table.front-matter th { font-weight: 600; }
dt { font-weight: 600; }
dd { margin: 0.15em 0 0.75em 1.5em; }
img { max-width: 100%; height: auto; }
math { font-size: 1.1em; }
math[display="block"] { display: block math; overflow-x: auto; overflow-y: hidden; padding: 0.25em 0; }
.footnotes { margin-top: 3em; padding-top: 1em; border-top: 1px solid var(--line); font-size: 0.875em; color: var(--muted); }
.footnotes ol { padding-left: 1.4em; }
.footnotes p { margin: 0 0 0.4em; }
.footnote-ref a, .footnote-backref { padding: 0 0.15em; text-decoration: none; }
.footnote-ref a:hover, .footnote-backref:hover { text-decoration: underline; }
body.source main { max-width: none; padding: 16px 24px 48px; }
pre.source { margin: 0; padding: 0; border: 0; border-radius: 0; background: none; white-space: pre-wrap;
  overflow-wrap: anywhere; }
"#;

fn page_html(title: &str, body: &str) -> String {
    page_html_as(title, "", body)
}

fn page_html_as(title: &str, class: &str, body: &str) -> String {
    let mut title_text = String::new();
    for c in title.chars() {
        match c {
            '&' => title_text.push_str("&amp;"),
            '<' => title_text.push_str("&lt;"),
            '>' => title_text.push_str("&gt;"),
            '"' => title_text.push_str("&quot;"),
            c => title_text.push(c),
        }
    }
    format!(
        "<!doctype html>\n<html><head><meta charset=\"utf-8\">\
         <meta http-equiv=\"Content-Security-Policy\" content=\"{CSP}\">\
         <meta name=\"referrer\" content=\"no-referrer\">\
         <meta name=\"color-scheme\" content=\"light dark\">\
         <title>{title_text}</title><style>{STYLE}</style></head>\n<body{class}><main>\n{body}</main></body></html>\n"
    )
}
```

`source_html` is a page's source as the page shows it: the same head
(the policy, no referrer, light and dark), the text escaped whole into
one `pre` across the page's width, lines wrapped, so `<`, `>` and `&`
show as written. A newline follows the `pre`'s tag, which HTML's parser
drops, so a source that starts with a blank line keeps it. The size
limit is main's, on the bytes (`main.md`, "The Develop menu").

```rust
fn source_html(title: &str, text: &str) -> String {
    let mut body = String::with_capacity(text.len() + 64);
    body.push_str("<pre class=\"source\">\n");
    for c in text.chars() {
        match c {
            '&' => body.push_str("&amp;"),
            '<' => body.push_str("&lt;"),
            '>' => body.push_str("&gt;"),
            c => body.push(c),
        }
    }
    body.push_str("</pre>\n");
    page_html_as(title, " class=\"source\"", &body)
}
```

The policy every answer of the handler carries, the page's and a
refusal's alike: nothing loads but images, from the folder (the
`mako-md` origin, which serves only the folder's images) or the web;
styles only inline (ours); no form goes anywhere; no `base` element
moves the page's addresses. No script source is listed, so none runs
even where the engine runs scripts.

```rust
pub const CSP: &str = "default-src 'none'; img-src mako-md://local http: https:; style-src 'unsafe-inline'; \
form-action 'none'; base-uri 'none'";
```

### Serving the view

`Serving` is what the view's handler answers from, one for each view:
its `Reach`, and two limits that hold across all of the page's requests,
since one request at a time can't see a page asking for too much in
many.

- **The page is served once for each navigation to it.** The view asks
  for its page when it loads or reloads it, which is a navigation, judged
  first (`link`, `Here`), and that navigation lets the next request for
  the page be served (`asked`). Anything else that asks for the page's
  address, an `img` naming the file itself, is refused (`Unasked`): it
  would render the file again for each, up to a second of work each
  time. Only a document request may take the navigation's leave
  (`answer_as` with `document`, which the wrapper tells by the request's
  Accept header): an image of the page is refused outright and leaves it,
  so it can't take the page's one serving from the reload that asked for
  it (the review of ed2961e). `answer` is a document's answer. A navigation to a heading of the page (`#id`) asks nothing of
  the handler and leaves the page askable once more: one render at most.
- **A budget of image bytes** (`PAGE_BUDGET`, 64 MiB) for each serving
  of the page: each image served is taken from it, and an image that
  would overdraw it is refused (`Budget`). Images that differ only in
  spelling (`%70ic.png` and `pic.png`, one file to the handler, two to
  the engine) each cost their bytes, so no spelling makes one large
  image cost more than the budget. One image is at most
  `MAX_IMAGE_BYTES` (32 MiB; `TooLarge`).

- **The text, when the page is being edited** (W5, `editor.md`): main
  gives the serving the editor's text (`set_text`), and the page is
  rendered from that, not read from the file, until it is taken away. The
  images and every other rule are as for the file's own page: the same
  folder, the same budget, the same policy, and no script.

`Serving::link` is `Reach::link` with that first rule; `link_now` is
`Reach::link_now` with it, the part the browser's thread may ask. A
refusal of `Busy` is never `Serving`'s: the wrapper gives it when the
view's reader can't take a request or a link, its thread not started
or the view closed (`wrapper/mod.md`, "One reader per view").

The page, served, is answered as `Moved` instead when its reach is
`judged` and its name now leads elsewhere (`Reach::moved`): our page
saying it was refused, with nothing of the file read; the wrapper says
so in a notice. Each serving of the page keeps its links' texts, by the
address each resolves to from the page (`link_text`), so a link opened
behind is named by its text: the view runs no script that could say it.

```rust
pub const MAX_IMAGE_BYTES: u64 = 32 << 20;
pub const PAGE_BUDGET: u64 = 64 << 20;

#[derive(Debug, PartialEq, Eq)]
pub enum Answer {
    Page(String),
    Moved(String),
    Image(Vec<u8>, &'static str),
    Refused(Refusal),
}

#[derive(Debug)]
pub struct Serving {
    reach: Reach,
    asked: AtomicBool,
    left: AtomicU64,
    texts: Mutex<HashMap<String, String>>,
    text: Mutex<Option<std::sync::Arc<str>>>,
}

impl Serving {
    pub fn new(reach: Reach) -> Serving {
        Serving { reach, asked: AtomicBool::new(false), left: AtomicU64::new(PAGE_BUDGET), texts: Mutex::default(), text: Mutex::default() }
    }

    pub fn set_text(&self, text: Option<std::sync::Arc<str>>) {
        if let Ok(mut held) = self.text.lock() {
            *held = text;
        }
    }

    pub fn text(&self) -> Option<std::sync::Arc<str>> {
        self.text.lock().ok().and_then(|t| t.clone())
    }

    pub fn link_text(&self, address: &str) -> String {
        self.texts.lock().ok().and_then(|t| t.get(address).cloned()).unwrap_or_default()
    }

    fn keep_texts(&self, links: Vec<(String, String)>) {
        let Ok(page) = Url::parse(self.reach.page()) else { return };
        let texts = links.into_iter().filter_map(|(href, text)| Some((page.join(&href).ok()?.to_string(), text)));
        if let Ok(mut kept) = self.texts.lock() {
            *kept = texts.collect();
        }
    }


    pub fn reach(&self) -> &Reach {
        &self.reach
    }

    pub fn link(&self, address: &str) -> Link {
        self.link_now(address).unwrap_or_else(|| self.reach.link_file(address))
    }

    pub fn link_now(&self, address: &str) -> Option<Link> {
        let link = self.reach.link_now(address);
        if link == Some(Link::Here) {
            self.asked.store(true, Ordering::SeqCst);
        }
        link
    }

    pub fn answer(&self, address: &str) -> Answer {
        self.answer_as(address, true)
    }

    pub fn answer_as(&self, address: &str, document: bool) -> Answer {
        if self.reach.is_page(address) {
            if !document || !self.asked.swap(false, Ordering::SeqCst) {
                return Answer::Refused(Refusal::Unasked);
            }
            self.left.store(PAGE_BUDGET, Ordering::SeqCst);
            if self.reach.moved() {
                return Answer::Moved(self.reach.refused_page());
            }
            let (page, links) = match self.text() {
                Some(text) => self.reach.render_text_and_links(&text),
                None => self.reach.render_and_links(),
            };
            self.keep_texts(links);
            return Answer::Page(page);
        }
        let (file, _, kind) = match self.reach.image(address) {
            Ok(image) => image,
            Err(why) => return Answer::Refused(why),
        };
        let cap = MAX_IMAGE_BYTES.min(self.left.load(Ordering::SeqCst));
        let bytes = match read_capped(file, cap) {
            Ok(Some(bytes)) => bytes,
            Ok(None) if cap < MAX_IMAGE_BYTES => return Answer::Refused(Refusal::Budget),
            Ok(None) => return Answer::Refused(Refusal::TooLarge),
            Err(_) => return Answer::Refused(Refusal::Unreadable),
        };
        let len = bytes.len() as u64;
        let mut left = self.left.load(Ordering::SeqCst);
        loop {
            let Some(rest) = left.checked_sub(len) else {
                return Answer::Refused(Refusal::Budget);
            };
            match self.left.compare_exchange_weak(left, rest, Ordering::SeqCst, Ordering::SeqCst) {
                Ok(_) => return Answer::Image(bytes, kind),
                Err(now) => left = now,
            }
        }
    }
}
```

## What it costs

comrak adds about 0.9 MB to the browser, and math-core about 0.3 MB more.
Measured on Linux (x86_64, Rust 1.97, the release profile with symbols
stripped), with a call of `to_html` on a formula added to `main` for the
measurement only, since the browser didn't call it yet at the time and
the linker drops what nothing calls:

| `mako-browser`, stripped release | bytes |
|---|---|
| before this module (`a41aadb`) | 5,967,920 |
| with comrak 1.2.0 and the parsing | 6,864,608 (+896,688) |
| with math-core 0.9.0 and safe HTML out | 7,181,992 (+317,384 more) |

A one-off measurement (2026-12-01); a later build may differ.
