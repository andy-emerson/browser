# Markdown: from a file's text to a page

A `.md` file opens as a rendered page (D47): its Markdown is turned into
HTML here, in Rust, and the view shows that HTML with no script of its own.
This module is the turning: text in, HTML out. It uses nothing of the
viewer, or of GTK and WebKit, so its tests (`markdown.tests.md`) run
without a display.

The parser is comrak (the Human, 2026-12-01). Its dialect is D225's,
narrowed by the same ruling to the forms GitHub and comrak share: Pandoc's
own forms that comrak doesn't parse are not built here, and full Pandoc
is a later, optional part. What comrak doesn't parse shows as the plain
text it was written as (D225).

```rust
use std::collections::HashSet;
use std::fmt::Write as _;

use comrak::nodes::{AstNode, NodeValue};
use comrak::{Arena, Options};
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

Raw HTML is never rendered: comrak's unsafe rendering stays off, so a tag
in the file is not passed through. Mermaid diagrams need JavaScript, so a
`mermaid` code block shows as code (D225). Neither needs an option.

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
    let guarded = guard_fences(source, &options, MAX_ROUNDS);
    let arena = Arena::new();
    let root = comrak::parse_document(&arena, &guarded.text, &guarded.options);
    let explicit = explicit_ids(root);
    let mut html = String::new();
    // Writing into a `String` can't fail, and none of our overrides fails.
    let _ = Html::format_document(root, &guarded.options, &mut html, explicit);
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
shows as the text it was written as, and the file is parsed again. That
can free another fence (the opener's would-be closer may now open a block
of its own), so the check repeats until the tree has no such block. Each
round escapes at least one opening line, and an escaped line never opens a
block again, so it ends; past `MAX_ROUNDS` (a file nested more than that
deep in broken fences) `:::` blocks are turned off for the file, and every
fence line shows as text.

Plain names are what Pandoc's `::: name` form and GitHub's readers share:
one word of letters, digits, `-` and `_`. Pandoc's attribute form,
`::: {.note #n1}`, is not one: comrak takes the whole brace as a class
name, so it shows as text (D225: what the parser can't do shows as
text).

What isn't corrected: two blocks nested with fences of the same length.
comrak checks the outer block's fence first, so the first closing line
closes both, and the second closing line, a bare fence, is escaped by the
guard and shows as text. Nesting by different lengths (`::::` outside,
`:::` inside) works, as Pandoc writes it.

```rust
const MAX_ROUNDS: usize = 16;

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
        let broken: Vec<(usize, usize)> = root
            .descendants()
            .filter(|node| is_broken_block(node, &lines))
            .map(|node| {
                let start = node.data().sourcepos.start;
                (start.line, start.column)
            })
            .collect();
        if broken.is_empty() {
            return Guarded { text, options: options.clone() };
        }
        text = escape_openers(&text, &broken);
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
`::: a`, `::: b`, `:::`, the one fence closes `b`, and `a`, ending on the
same line, was never closed.

```rust
fn is_broken_block<'a>(node: &'a AstNode<'a>, lines: &[&str]) -> bool {
    let data = node.data();
    let NodeValue::BlockDirective(ref block) = data.value else {
        return false;
    };
    if !is_plain_name(&block.info) {
        return true;
    }
    let end = data.sourcepos.end.line;
    let last = lines
        .get(end.wrapping_sub(1))
        .map_or("", |l| l.trim_start_matches([' ', '\t', '>']).trim_end());
    let own_fence = last.len() >= block.fence_length && last.bytes().all(|b| b == b':');
    let inner_ends_there = node.descendants().skip(1).any(|n| n.data().sourcepos.end.line >= end);
    end <= data.sourcepos.start.line || !own_fence || inner_ends_there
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

Escaping puts a backslash before the first colon at or after the block's
starting column (comrak counts columns in bytes, from 1). Positions are
taken from the text as it was parsed, so the lines are rebuilt from that
text, keeping each line's own ending.

```rust
fn escape_openers(text: &str, at: &[(usize, usize)]) -> String {
    let mut out = String::with_capacity(text.len() + at.len());
    let mut line = 1;
    let mut rest = text;
    while !rest.is_empty() {
        let end = rest.find(['\n', '\r']).unwrap_or(rest.len());
        let ending = if rest[end..].starts_with("\r\n") { 2 } else { usize::from(end < rest.len()) };
        let content = &rest[..end];
        match at.iter().find(|(l, _)| *l == line) {
            Some(&(_, column)) => {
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

fn heading_id<'a>(node: &'a AstNode<'a>, context: &mut comrak::html::Context<HashSet<String>>) -> String {
    if let Some(id) = node.data().attrs.as_ref().and_then(|a| a.id.clone()) {
        return id;
    }
    let text = node.collect_text();
    loop {
        let id = context.anchorizer.anchorize(&text);
        if !context.user.contains(&id) {
            return id;
        }
    }
}
```

## Writing the HTML

comrak's own writer writes every node but headings. Its user state is the
set of given heading ids.

```rust
comrak::create_formatter!(Html<HashSet<String>>, {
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
});
```

## What comrak costs

comrak adds about 0.9 MB to the browser. Measured on Linux (x86_64,
Rust 1.97, the release profile with symbols stripped), with a call of
`to_html` added to `main` for the measurement only, since the browser
doesn't call it yet and the linker drops what nothing calls:

| `mako-browser`, stripped release | bytes |
|---|---|
| before this module (`a41aadb`) | 5,967,920 |
| with comrak 1.2.0 and this module | 6,864,608 (+896,688) |

A one-off measurement (2026-12-01); a later build may differ.
