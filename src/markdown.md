# Markdown: from a file's text to a page

A `.md` file opens as a rendered page (D47): its Markdown is turned into
HTML here, in Rust, and the view shows that HTML with no script of its own.
This module is the turning: text in, HTML out. It uses nothing of the
viewer, or of GTK and WebKit, so its tests (`markdown.tests.md`) run
without a display.

What it writes can't run or embed anything (D225, Trust): raw HTML in
the file is dropped, links and images keep only web, mail and relative
addresses, and maths becomes MathML, which WebKit draws without a script.
"Safe HTML out" has each rule.

The parser is comrak (the Human, 2026-12-01). Its dialect is D225's,
narrowed by the same ruling to the forms GitHub and comrak share: Pandoc's
own forms that comrak doesn't parse are not built here, and full Pandoc
is a later, optional part. What comrak doesn't parse shows as the plain
text it was written as (D225).

```rust
use std::collections::{HashMap, HashSet};
use std::fmt::{self, Write as _};

use comrak::html::{ChildRendering, Context};
use comrak::nodes::{AstNode, NodeValue};
use comrak::{Anchorizer, Arena, Options};
use math_core::{LatexToMathML, MathDisplay};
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
HTML is dropped by the writer ("Safe HTML out"). Mermaid diagrams need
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

```rust
pub fn to_html(source: &str) -> String {
    let options = options();
    let guarded = guard_fences(source, &options, rounds_for(source.len()));
    let arena = Arena::new();
    let root = comrak::parse_document(&arena, &guarded.text, &guarded.options);
    let state = State { ids: explicit_ids(root), maths: LatexToMathML::default() };
    let mut html = String::new();
    // Writing into a `String` can't fail, and none of our overrides fails.
    let _ = Html::format_document(root, &guarded.options, &mut html, state);
    html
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
state is the set of given heading ids and the maths converter.

```rust
#[derive(Default)]
struct State {
    ids: HashSet<String>,
    maths: LatexToMathML,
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
    NodeValue::HtmlBlock(_) | NodeValue::HtmlInline(_) => |entering| {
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

Only what Markdown makes reaches the page (D225): a file can't run or
embed anything. Every element comrak writes is one of a fixed set, its
text and attribute values escaped by comrak; what is left to check is
what the file chooses: its raw HTML and its addresses.

### Raw HTML

Raw HTML is dropped, block and inline, with nothing in its place (comrak
on its own leaves a comment). The text around an inline tag stays, so
`<b>bold</b>` shows as `bold`. A raw tag in an image's description is
part of its `alt` text, where comrak writes it escaped, as text.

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
(W4 task 3), not here.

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

## What it costs

comrak adds about 0.9 MB to the browser, and math-core about 0.3 MB more.
Measured on Linux (x86_64, Rust 1.97, the release profile with symbols
stripped), with a call of `to_html` on a formula added to `main` for the
measurement only, since the browser doesn't call it yet and the linker
drops what nothing calls:

| `mako-browser`, stripped release | bytes |
|---|---|
| before this module (`a41aadb`) | 5,967,920 |
| with comrak 1.2.0 and the parsing | 6,864,608 (+896,688) |
| with math-core 0.9.0 and safe HTML out | 7,181,992 (+317,384 more) |

A one-off measurement (2026-12-01); a later build may differ.
