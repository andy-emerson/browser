# Markdown: tests

The tests of the Markdown module (`markdown.md`), in the order of its
sections. They are the body of the `tests` module inside `markdown`, so
`super::*` is the module.

Fixtures are Markdown in Rust strings. A code block inside one is fenced
with tildes, `~~~`, so that no line of a fixture is a backtick fence that
would end this file's own Rust block.

```rust
use super::*;
```

## Shorthands

`depth_at` is how many `div` elements are open where `needle` first
appears in `html`. A paragraph the guard kept outside every `:::` block is
at depth 0; one that a stray fence swallowed is deeper.

```rust
fn depth_at(html: &str, needle: &str) -> usize {
    let at = html.find(needle).unwrap_or_else(|| panic!("{needle:?} not in:\n{html}"));
    let before = &html[..at];
    before.matches("<div").count() - before.matches("</div>").count()
}

fn has(html: &str, needle: &str) {
    assert!(html.contains(needle), "{needle:?} not in:\n{html}");
}

fn lacks(html: &str, needle: &str) {
    assert!(!html.contains(needle), "{needle:?} in:\n{html}");
}
```

## What is turned on

One fixture holds every construct D225 names that comrak parses, and each
shows in the HTML as its element. The expected forms are comrak 1.2.0's,
as its probe printed them (the Agent's probe, 2026-12-01, `fixture.md` and
`edge.md`).

```rust
const FIXTURE: &str = "---
title: Probe
tags: [a, b]
---

# Heading with id {#custom-id}

## A heading of its own

| a | b |
|---|---|
| 1 | 2 |

Footnote here[^1] and inline^[the inline note].

[^1]: The note.

~~strike~~ and H~2~O and E=mc^2^.

- [x] done
- [ ] todo

Term
: Definition one

::: warning
Inside a block.
:::

:::: outer
::: inner
nested
:::
::::

Visit https://example.com and www.example.org.

> [!NOTE]
> A callout.

[[note]] and [[other|Shown]]

Inline $x^2$ and display $$y$$ and

$$
\\int_0^1 x\\,dx
$$

~~~mermaid
graph TD
~~~

<script>alert(1)</script>

<b onclick=\"x()\">raw</b> text
";

#[test]
fn every_construct_in_the_fixture_shows_as_its_element() {
    let html = to_html(FIXTURE);
    for needle in [
        "<table>",
        "<th>a</th>",
        "<td>2</td>",
        "<sup class=\"footnote-ref\"><a href=\"#fn-1\"",
        "<section class=\"footnotes\"",
        "the inline note",
        "<del>strike</del>",
        "H<sub>2</sub>O",
        "mc<sup>2</sup>",
        "type=\"checkbox\" checked=\"\" disabled=\"\"",
        "<dl>",
        "<dt>Term</dt>",
        "<dd>Definition one</dd>",
        "<div class=\"warning\">",
        "<div class=\"outer\">",
        "<div class=\"inner\">",
        "<a href=\"https://example.com\">https://example.com</a>",
        "<a href=\"http://www.example.org\">www.example.org</a>",
        "<div class=\"markdown-alert markdown-alert-note\">",
        "<a href=\"note.md\">note</a>",
        "<a href=\"other.md\">Shown</a>",
        "<math><msup><mi>x</mi><mn>2</mn></msup></math>",
        "<math display=\"block\"><mi>y</mi></math>",
        "<math display=\"block\"><msubsup><mo",
        "<table class=\"front-matter\">",
        "<code class=\"language-mermaid\">graph TD",
    ] {
        has(&html, needle);
    }
    assert_eq!(depth_at(&html, "<section class=\"footnotes\""), 0);
}
```

Headings: a given `{#id}` is the id, and the text of the braces is not
shown; a heading without one gets GitHub's id from its text.

```rust
#[test]
fn a_heading_has_its_given_id_or_one_from_its_text() {
    let html = to_html(FIXTURE);
    has(&html, "<h1 id=\"custom-id\">Heading with id</h1>");
    has(&html, "<h2 id=\"a-heading-of-its-own\">A heading of its own</h2>");
}
```

A made id never repeats a given one or another made one: a heading whose
text makes `intro` while another is given `{#intro}` takes the next form.

```rust
#[test]
fn a_made_heading_id_never_repeats_another() {
    let html = to_html("# Intro\n\n# Intro\n\n## Elsewhere {#intro}\n");
    has(&html, "<h1 id=\"intro-1\">Intro</h1>");
    has(&html, "<h1 id=\"intro-2\">Intro</h1>");
    has(&html, "<h2 id=\"intro\">Elsewhere</h2>");
}
```

A heading's classes and `key=value` pairs are parsed off and dropped: no
attribute but the id is written.

```rust
#[test]
fn a_heading_keeps_only_its_id() {
    let html = to_html("## Second {#sec .cls onclick=x}\n");
    assert_eq!(html, "<h2 id=\"sec\">Second</h2>\n");
}
```

Front matter is not shown as Markdown: its lines are a table
("Front matter", below), not a heading or a paragraph.

```rust
#[test]
fn front_matter_is_not_shown_as_markdown() {
    let html = to_html(FIXTURE);
    lacks(&html, "title: Probe");
    has(&html, "<tr><th>title</th><td>Probe</td></tr>");
}
```

Raw HTML is cleaned: a kept tag (`b`) stays, without its handler, and a
`script` goes with its content. A Mermaid block is code.

```rust
#[test]
fn raw_html_is_not_rendered_and_mermaid_is_code() {
    let html = to_html(FIXTURE);
    lacks(&html, "<script");
    lacks(&html, "<b ");
    lacks(&html, "onclick");
    lacks(&html, "alert(1)");
    lacks(&html, "<!--");
    has(&html, "<p><b>raw</b> text</p>");
    has(&html, "<pre><code class=\"language-mermaid\">");
}
```

## The `:::` guard

The probe's `edge.md` case: Pandoc's trailing-colon form, then a nested
pair of blocks, then the rest of the file. comrak alone wrapped all of it
from the trailing form's closing line on, in a `div` with no class. With
the guard, both lines of the trailing form show as text, the nested
blocks are blocks, and the rest of the file is outside every block.

```rust
const EDGE: &str = "# Plain {#plain-id}

::: Warning ::::::
trailing colons
::::::::::::::::::

:::: outer
::: inner
nested
:::
::::

Term
:   Pandoc indented definition

Note^[inline note] here.

> [!WARNING]
> careful

$a$ and $$b$$ inline, price $5 and $6.
";

#[test]
fn the_trailing_colon_form_shows_as_text_and_wraps_nothing() {
    let html = to_html(EDGE);
    has(&html, "<p>::: Warning ::::::\ntrailing colons\n::::::::::::::::::</p>");
    lacks(&html, "<div class=\"\">");
    has(&html, "<div class=\"outer\">\n<div class=\"inner\">\n<p>nested</p>\n</div>\n</div>");
    assert_eq!(depth_at(&html, "<dl>"), 0);
    assert_eq!(depth_at(&html, "<p>Note"), 0);
    assert_eq!(depth_at(&html, "<div class=\"markdown-alert"), 0);
    assert_eq!(depth_at(&html, "price $5 and $6."), 0);
}
```

An opening fence that nothing closes shows as text, and so does a closing
fence with nothing open; neither wraps what follows.

```rust
#[test]
fn an_unmatched_fence_shows_as_text() {
    let html = to_html("::: note\nopened, never closed\n\nafter\n");
    assert_eq!(html, "<p>::: note\nopened, never closed</p>\n<p>after</p>\n");
    let html = to_html("before\n\n:::\n\nafter\n");
    assert_eq!(html, "<p>before</p>\n<p>:::</p>\n<p>after</p>\n");
}
```

A plain block after a broken one still works, and so does one before it.

```rust
#[test]
fn plain_blocks_around_a_broken_one_keep_working() {
    let html = to_html("::: a\none\n:::\n\n::: c\nthree\n:::\n\n::: b\nstray\n\nafter\n");
    has(&html, "<div class=\"a\">\n<p>one</p>\n</div>");
    has(&html, "<div class=\"c\">\n<p>three</p>\n</div>");
    has(&html, "<p>::: b\nstray</p>");
    assert_eq!(depth_at(&html, "<p>after"), 0);
}
```

A stray opener before a plain block takes that block's closing fence:
comrak closes the outer block first, so the stray one is a block, ending
at that fence, and the plain one, never closed by its own fence, shows
as text inside it. Nothing after that fence is wrapped.

```rust
#[test]
fn a_stray_opener_ends_at_the_next_closing_fence() {
    let html = to_html("::: b\nstray\n\n::: c\nthree\n:::\n\nafter\n");
    assert_eq!(html, "<div class=\"b\">\n<p>stray</p>\n<p>::: c\nthree</p>\n</div>\n<p>after</p>\n");
}
```

Pandoc's attribute form isn't a plain name, so it shows as text, and its
closing fence with it.

```rust
#[test]
fn the_attribute_form_shows_as_text() {
    let html = to_html("::: {.note #n1}\nattr\n:::\n\nafter\n");
    assert_eq!(html, "<p>::: {.note #n1}\nattr\n:::</p>\n<p>after</p>\n");
}
```

Two blocks nested with fences of the same length: comrak doesn't open the
inner one, so its opening line is text inside the outer block, the first
closing fence closes the outer block, the second shows as text, and what
follows is outside every block.

```rust
#[test]
fn same_length_nesting_shows_the_inner_fences_as_text() {
    let html = to_html("::: a\n::: b\ninner\n:::\n:::\n\nafter\n");
    has(&html, "<div class=\"a\">\n<p>::: b\ninner</p>\n</div>");
    has(&html, "<p>:::</p>");
    assert_eq!(depth_at(&html, "<p>after"), 0);
}
```

Fences in other containers are read with their prefixes: a block inside a
quote, closed inside it, is a block.

```rust
#[test]
fn a_block_in_a_quote_is_a_block() {
    let html = to_html("> ::: note\n> quoted\n> :::\n\nafter\n");
    has(&html, "<blockquote>\n<div class=\"note\">\n<p>quoted</p>\n</div>\n</blockquote>");
    assert_eq!(depth_at(&html, "<p>after"), 0);
}
```

Line numbers survive front matter and Windows line endings: a broken
fence after either is the one escaped.

```rust
#[test]
fn the_guard_counts_lines_as_comrak_does() {
    let html = to_html("---\nt: x\n---\n\n::: stray\n\nafter\n");
    has(&html, "</table>\n<p>::: stray</p>\n<p>after</p>\n");
    let html = to_html("::: a\r\none\r\n:::\r\n\r\n::: stray\r\n\r\nafter\r\n");
    has(&html, "<div class=\"a\">\n<p>one</p>\n</div>");
    has(&html, "<p>::: stray</p>\n<p>after</p>\n");
    let html = to_html("x\r\r::: stray\r\rafter\r");
    assert_eq!(html, "<p>x</p>\n<p>::: stray</p>\n<p>after</p>\n");
}
```

A `:::` line inside a code block is code: the guard escapes only fences
comrak read as blocks.

```rust
#[test]
fn fences_in_code_are_left_alone() {
    let html = to_html("~~~\n::: note\n:::\n~~~\n\n    :::\n");
    assert_eq!(html, "<pre><code>::: note\n:::\n</code></pre>\n<pre><code>:::\n</code></pre>\n");
}
```

Each round of the guard can free a fence that the next round escapes, so
broken blocks nested many deep take several rounds, and the guard still
ends with nothing wrapped and the plain block kept. Past its rounds,
blocks are turned off for the file, so every fence line is text and
nothing is wrapped, even plain blocks; a file needing two rounds, given
one, shows that.

```rust
fn nested_broken(depth: usize) -> String {
    let mut text = String::from("::: ok\nfine\n:::\n\n");
    for d in 0..depth {
        text.push_str(&format!("{} {{.x}}\n", ":".repeat(3 + depth - d)));
    }
    text.push_str("body\n");
    for d in 0..depth {
        text.push_str(&format!("{}\n", ":".repeat(3 + d)));
    }
    text.push_str("\nafter\n");
    text
}

#[test]
fn the_guard_ends_and_never_wraps_the_rest() {
    let html = to_html(&nested_broken(40));
    assert_eq!(html.matches("<div").count(), 1, "{html}");
    has(&html, "<div class=\"ok\">\n<p>fine</p>\n</div>");
    assert_eq!(depth_at(&html, "body"), 0);
    assert_eq!(depth_at(&html, "<p>after"), 0);
}

#[test]
fn past_its_rounds_the_guard_turns_blocks_off() {
    let options = options();
    let source = "::: ok\nfine\n:::\n\n:::: {.x}\nbody\n:::\n::::\n\nafter\n";
    let guarded = guard_fences(source, &options, 1);
    assert_eq!(guarded.text, source);
    assert!(!guarded.options.extension.block_directive);
    let guarded = guard_fences(source, &options, MAX_ROUNDS);
    assert!(guarded.options.extension.block_directive);
    assert_eq!(guarded.text, "::: ok\nfine\n:::\n\n\\:::: {.x}\nbody\n\\:::\n\\::::\n\nafter\n");
}
```

A broken block that its own fence closes has both fences escaped at once,
so a run of them needs one round, not one per fence it frees. The guard's
rounds shrink as the file grows: it parses at most `GUARD_BYTES` in all,
or the file once when it is larger.

```rust
#[test]
fn a_closed_broken_block_loses_both_fences_in_one_round() {
    let options = options();
    let source = ":::\n".repeat(1000);
    let guarded = guard_fences(&source, &options, 2);
    assert!(guarded.options.extension.block_directive);
    assert_eq!(guarded.text, "\\:::\n".repeat(1000));
    let guarded = guard_fences(":::: outer\n::: {.x}\ny\n:::\n::::\n", &options, 2);
    assert_eq!(guarded.text, ":::: outer\n\\::: {.x}\ny\n\\:::\n::::\n");
    has(&to_html(&guarded.text), "<div class=\"outer\">\n<p>::: {.x}\ny\n:::</p>\n</div>");
}

#[test]
fn the_guard_parses_a_bounded_amount() {
    assert_eq!(rounds_for(0), MAX_ROUNDS);
    assert_eq!(rounds_for(10_000), MAX_ROUNDS);
    assert_eq!(rounds_for(1 << 20), 2);
    assert_eq!(rounds_for(GUARD_BYTES + 1), 1);
    for len in [1, 1000, 100_000, 1 << 20, 50 << 20] {
        assert!(rounds_for(len) * len <= GUARD_BYTES.max(len), "{len}");
    }
}
```

The bound in time, on a megabyte of each input that once made the guard
slow (`":::\n"` repeated took 33 s in release), and of plain text. Timing
depends on the machine and the build, so this test is run by hand
(`cargo test --lib -- --ignored megabyte`); its bound is 3 s in release
and 30 s in a debug build, each several times what it took when written
(at most 1.3 s and 8 s).

```rust
#[test]
#[ignore = "timing; run by hand in release"]
fn a_megabyte_of_broken_fences_takes_about_a_second() {
    let megabyte = |unit: &str| unit.repeat((1 << 20) / unit.len());
    for unit in [":::\n", "::: a\n", "> ::: a\n> x\n\n", "::: a\n:::\n::: b\n", "plain words\n\n"] {
        let text = megabyte(unit);
        let start = std::time::Instant::now();
        to_html(&text);
        let took = start.elapsed();
        let bound = std::time::Duration::from_secs(if cfg!(debug_assertions) { 30 } else { 3 });
        assert!(took < bound, "{unit:?} took {took:?}");
    }
}
```

`lines` splits where comrak does, and `escape_fences` puts its backslash
before the first colon at or after the column, keeping each line's own
ending.

```rust
#[test]
fn lines_and_escapes_keep_the_text_as_it_was() {
    assert_eq!(lines("a\nb\r\nc\rd"), ["a", "b", "c", "d"]);
    assert_eq!(lines("a\n"), ["a", ""]);
    assert_eq!(escape_fences("x\r\n> :::a\r\ny", &[(2, 3)]), "x\r\n> \\:::a\r\ny");
    assert_eq!(escape_fences("x:\n:::", &[(1, 1), (2, 1)]), "x\\:\n\\:::");
    assert_eq!(escape_fences("abc", &[(1, 9)]), "abc");
}
```

## Safe HTML out

### The hostile fixture

Everything a Markdown file could use to run or embed something: raw
script, frames, objects, SVG with script, event attributes, a style
sheet, a refresh, a form; a `javascript:` (and `data:`, `vbscript:`,
`file:`, `//host`) address in every Markdown link form (inline, angle
brackets, references of all three kinds, autolinks, images, wiki links),
with case, a tab, a character reference, a leading space and a control
character; attribute breakouts in titles, footnote names, a callout
title, a code block's language and a heading's attributes; and maths
reaching for links, styles and raw tags, and writing its own `span`,
`id` and in-page link.

```rust
const HOSTILE: &str = "<script>alert(1)</script>

<iframe src=\"https://evil.example\"></iframe>

<object data=\"x.swf\"></object><embed src=\"x.swf\">

<svg onload=\"alert(1)\"><script>alert(1)</script></svg>

<img src=x onerror=\"alert(1)\"> and <a href=\"javascript:alert(1)\">raw link</a>

<style>body{background:url(https://evil.example)}</style><link rel=stylesheet href=x.css>
<meta http-equiv=refresh content=\"0;url=javascript:alert(1)\">

<form action=\"javascript:alert(1)\"><input type=submit></form>

Inline <b onclick=\"alert(1)\">bold</b> and <!-- comment --> and <?php x ?> and <![CDATA[x]]>.

[inline](javascript:alert(1)) [upper](JaVaScRiPt:alert(1)) [tab](<java\tscript:alert(1)>)
[entity](&#106;avascript:alert(1)) [named](javascript&colon;alert(1)) [lead]( javascript:alert(1))
[ctrl](<\u{1}javascript:alert(1)>) [vb](vbscript:msgbox(1)) [data](data:text/html,x)
[file](file:///etc/passwd) [proto](//evil.example/x) [unc](\\\\\\\\evil.example\\\\x) [mixed](/\\\\evil.example)

[ref][r] and [collapsed][] and [shortcut]

[r]: javascript:alert(1)
[collapsed]: data:text/html;base64,PHNjcmlwdD5hbGVydCgxKTwvc2NyaXB0Pg==
[shortcut]: vbscript:x \"title\"

<javascript:alert(1)> <data:text/html,x> <mailto:a@example.com> <https://ok.example>

![data image](data:image/png;base64,iVBORw0KGgo=) ![js](javascript:alert(1))
![svg](<data:image/svg+xml,<svg onload=alert(1)>>) ![ok](pic.png) ![alt <b onclick=x>](pic.png)

[title](https://ok.example \"\\\" onmouseover=\\\"alert(1)\") ![t](pic.png \"\\\"><script>alert(1)</script>\")

[[javascript:alert(1)]] [[a\"onclick=\"x]] [[x|<script>alert(1)</script>]] [[../up]]

Footnote[^a\"onmouseover=\"x] and ^[inline <script>alert(1)</script>].

[^a\"onmouseover=\"x]: note <iframe src=x></iframe>

> [!NOTE] <img src=x onerror=alert(1)>
> body

~~~\"><script>alert(1)</script>
code <script>
~~~

## Heading {#a\"onclick=x .c onclick=alert(1)}

::: x\"onclick=y
div
:::

$\\href{javascript:alert(1)}{x}$ $\\color{red;background:url(https://evil.example)}{x}$
$\\text{<iframe>}$ $\\class{x\" onclick=\"y}{z}$ $\\style{background:url(x)}{y}$ $a<b>c$
$\\color{red}{x}$ $\\textsc{</span><script>x}$ $\\eqref{eq1}$

$$
\\text{</math><script>alert(1)</script>}
$$

$$
\\begin{equation}x\\label{eq1}\\end{equation}
$$

| a <script>x</script> |
|---|
| <iframe> |

- [ ] <input onfocus=alert(1) autofocus>
";
```

### What the output may hold

`assert_inert` reads the HTML as a list of tags and text, and fails on
anything that could run or embed. The check is written from the HTML
and MathML Core element lists, not from the module's code:

- every `<` starts a tag of the form comrak and math-core write (a name,
  then attributes with double-quoted values); text holds no `<` or `>`;
- every element is one of the set Markdown makes and raw HTML may keep
  (`ELEMENTS`), MathML
  Core's (`MATHML`), or a `span` with only a `style` (math-core's
  `\textsc`), so no `script`, `iframe`, `object`, `embed`, `svg`,
  `style`, `link`, `meta` or `form`;
- every attribute is one of a fixed set (`ATTRIBUTES`), so no `on…`
  handler, `srcdoc`, `action`, `xlink:href` or `srcset`;
- `href` is only on `a` and `src` only on `img`, and each is a web, mail,
  relative or fragment address (`inert_address`; a `:` first starts no
  scheme, so `:x` is relative); an `input` is a disabled checkbox; a
  `style` (math-core's colour, width or small capitals) names no `url(`.

```rust
const ELEMENTS: &[&str] = &[
    "a", "abbr", "b", "blockquote", "br", "code", "dd", "del", "details", "div", "dl", "dt", "em", "h1", "h2", "h3",
    "h4", "h5", "h6", "hr", "i", "img", "input", "ins", "kbd", "li", "mark", "ol", "p", "pre", "s", "section",
    "strong", "sub", "summary", "sup", "table", "tbody", "td", "th", "thead", "tr", "ul",
];

const MATHML: &[&str] = &[
    "math", "annotation", "merror", "mfrac", "mi", "mmultiscripts", "mn", "mo", "mover", "mpadded", "mphantom",
    "mprescripts", "mroot", "mrow", "ms", "mspace", "msqrt", "mstyle", "msub", "msubsup", "msup", "mtable", "mtd",
    "mtext", "mtr", "munder", "munderover", "none", "semantics",
];

const ATTRIBUTES: &[&str] = &[
    "accent", "accentunder", "align", "alt", "aria-label", "checked", "class", "colspan", "columnalign", "columnspan",
    "data-footnote-backref", "data-footnote-backref-idx", "data-footnote-ref", "data-footnotes", "depth",
    "disabled", "display", "displaystyle", "fence", "form", "height", "href", "id", "largeop", "lspace", "mathvariant",
    "maxsize", "minsize", "movablelimits", "open", "rowspan", "rspace", "scriptlevel", "separator", "src", "start",
    "stretchy", "style", "symmetric", "title", "type", "voffset", "width",
];

fn inert_address(value: &str) -> bool {
    let v = value.replace("&amp;", "&").to_ascii_lowercase();
    let v = v.trim();
    if v.starts_with("http://") || v.starts_with("https://") || v.starts_with("mailto:") || v.starts_with('#') {
        return true;
    }
    let before_path = v.split(['/', '?', '#']).next().unwrap_or("");
    let scheme = before_path.find(':').is_some_and(|at| at > 0);
    !scheme && !v.starts_with("//") && !v.starts_with("\\\\") && !v.starts_with("/\\")
        && !v.starts_with("\\/") && !v.chars().any(|c| c.is_control())
}

fn assert_inert(html: &str) {
    let tag = regex::Regex::new(r#"<(/?)([a-zA-Z][a-zA-Z0-9-]*)((?:\s+[a-zA-Z][a-zA-Z0-9-]*(?:="[^"<>]*")?)*)\s*/?>"#).unwrap();
    let attribute = regex::Regex::new(r#"([a-zA-Z][a-zA-Z0-9-]*)(?:="([^"]*)")?"#).unwrap();
    let text = tag.replace_all(html, "");
    assert!(!text.contains('<') && !text.contains('>'), "a stray < or > in:\n{text}");
    for t in tag.captures_iter(html) {
        let name = &t[2];
        assert!(ELEMENTS.contains(&name) || MATHML.contains(&name) || name == "span", "element {name} in {}", &t[0]);
        if name == "span" {
            assert!(attribute.captures_iter(&t[3]).all(|a| &a[1] == "style"), "{}", &t[0]);
        }
        for a in attribute.captures_iter(&t[3]) {
            let key = &a[1];
            let value = a.get(2).map_or("", |v| v.as_str());
            assert!(ATTRIBUTES.contains(&key), "attribute {key} in {}", &t[0]);
            match key {
                "href" => assert!(name == "a" && inert_address(value), "{}", &t[0]),
                "src" => assert!(name == "img" && inert_address(value), "{}", &t[0]),
                "style" => assert!(
                    (MATHML.contains(&name) || name == "span") && !value.to_ascii_lowercase().contains("url("),
                    "{}",
                    &t[0]
                ),
                "type" => assert!(name == "input" && value == "checkbox", "{}", &t[0]),
                _ => {}
            }
        }
        if name == "input" {
            assert!(t[3].contains("disabled"), "{}", &t[0]);
        }
    }
}

#[test]
fn the_hostile_fixture_comes_out_inert() {
    let html = to_html(HOSTILE);
    assert_inert(&html);
    has(&html, "<span style=\"font-variant-caps: small-caps\">&lt;/span&gt;&lt;script&gt;x</span>");
    has(&html, "id=\"eq1\"");
    has(&html, "<a href=\"#eq1\">");
    for refused in ["javascript", "vbscript", "data:", "file:", "evil.example\"", "<!--"] {
        let in_attributes = html.split('"').skip(1).step_by(2).any(|v| v.to_ascii_lowercase().contains(refused));
        assert!(!in_attributes, "{refused} in an attribute:\n{html}");
    }
}
```

The check catches what it should: each of these, if the module wrote it,
fails `assert_inert`.

```rust
#[test]
fn the_inert_check_refuses_what_could_run_or_embed() {
    for bad in [
        "<script>x</script>",
        "<p onclick=\"x\">a</p>",
        "<a href=\"javascript:x\">a</a>",
        "<a href=\"JavaScript:x\">a</a>",
        "<a href=\"//evil.example\">a</a>",
        "<img src=\"data:image/png,x\" />",
        "<iframe src=\"x\"></iframe>",
        "<svg></svg>",
        "<p>a < b</p>",
        "<mrow style=\"background:url(x)\"></mrow>",
        "<p src=\"x.png\">a</p>",
        "<input type=\"text\" />",
        "<span class=\"x\">a</span>",
        "<span style=\"background:url(x)\">a</span>",
    ] {
        let caught = std::panic::catch_unwind(|| assert_inert(bad)).is_err();
        assert!(caught, "{bad} passed");
    }
    assert_inert("<p><a href=\"notes/a.md#b\">a</a> <img src=\"https://x.example/p.png\" alt=\"p\" /></p>");
}
```

Refused links show their text, refused images their description, and
what is allowed keeps its address.

```rust
#[test]
fn refused_addresses_leave_their_text() {
    let html = to_html(HOSTILE);
    has(&html, "inline upper tab");
    has(&html, "<p>ref and collapsed and shortcut</p>");
    has(&html, "javascript:alert(1) data:text/html,x <a href=\"mailto:a@example.com\">");
    has(&html, "<a href=\"https://ok.example\">https://ok.example</a>");
    has(&html, "data image js");
    has(&html, "<img src=\"pic.png\" alt=\"ok\" />");
    has(&html, "<a href=\"https://ok.example\" title=\"&quot; onmouseover=&quot;alert(1)\">title</a>");
}
```

### Raw HTML

In the hostile fixture, the kept `b` loses its handler, a comment and
the declarations go with nothing in their place, and what can run or
embed is gone.

```rust
#[test]
fn raw_html_in_the_hostile_fixture_is_cleaned() {
    let html = to_html(HOSTILE);
    has(&html, "<p>Inline <b>bold</b> and  and  and .</p>");
    has(&html, "<img src=\"x\" /> and raw link");
    lacks(&html, "raw HTML omitted");
    for gone in ["<iframe", "<svg", "<object", "<embed", "<style", "<link", "<meta", "<form", "<input onfocus", "onerror=\""] {
        lacks(&html, gone);
    }
}
```

Each kept tag is written in its plain form, inline and in any case, and
an attribute the list doesn't give it is removed.

```rust
#[test]
fn each_kept_tag_is_written_without_other_attributes() {
    for name in KEPT.iter().filter(|n| !VOID.contains(n) && !matches!(**n, "a" | "img")) {
        let upper = name.to_ascii_uppercase();
        let html = to_html(&format!("x <{upper} style=\"color:red\" class=c id=i onclick=y>in</{name}> y\n"));
        assert_eq!(html, format!("<p>x <{name}>in</{name}> y</p>\n"), "{name}");
    }
    assert_eq!(to_html("a<br>b<BR/>c <hr class=x>\n"), "<p>a<br />b<br />c <hr /></p>\n");
}
```

The attributes each tag may keep, each kept, and each value that isn't
of its kind removed.

```rust
#[test]
fn each_kept_attribute_is_written() {
    for (input, written) in [
        ("<details open>x</details>", "<details open>x</details>"),
        ("<details open=\"no\" onclick=x>x</details>", "<details open>x</details>"),
        ("<abbr title=\"Hyper &amp; Text\">HT</abbr>", "<abbr title=\"Hyper &amp; Text\">HT</abbr>"),
        ("<ol start=3>x</ol>", "<ol start=\"3\">x</ol>"),
        ("<ol start=-2>x</ol>", "<ol start=\"-2\">x</ol>"),
        ("<ol start=\"1e3\" reversed>x</ol>", "<ol>x</ol>"),
        ("<td align=CENTER colspan=2 rowspan=\"3\">x</td>", "<td align=\"center\" colspan=\"2\" rowspan=\"3\">x</td>"),
        ("<th align=justify colspan=\"2;x\" rowspan=1234567>x</th>", "<th>x</th>"),
        (
            "<img src=\"pic.png\" alt=\"A pic\" title=t width=10 height=\"20\" srcset=\"x.png 2x\" loading=lazy>",
            "<img src=\"pic.png\" alt=\"A pic\" title=\"t\" width=\"10\" height=\"20\" />",
        ),
        ("<img src=pic.png width=100% height=1px>", "<img src=\"pic.png\" />"),
        ("<a href=\"https://ok.example/?a=1&amp;b=2\" title=T target=_blank>x</a>", "<a href=\"https://ok.example/?a=1&amp;b=2\" title=\"T\">x</a>"),
        ("<a href=notes/b.md>x</a>", "<a href=\"notes/b.md\">x</a>"),
        ("<a href='#part'>x</a>", "<a href=\"#part\">x</a>"),
        ("<a href=\"mailto:a@example.com\">x</a>", "<a href=\"mailto:a@example.com\">x</a>"),
        ("<a href=\"my notes.md\">x</a>", "<a href=\"my%20notes.md\">x</a>"),
        ("<a name=top>x</a>", "x"),
        ("<span title=t>x</span><div align=center>y</div>", "<span>x</span><div>y</div>"),
        ("<img src=pic.png width=\" 10 \" height=\"\t20\n\">", "<img src=\"pic.png\" width=\"10\" height=\"20\" />"),
    ] {
        assert_eq!(to_html(&format!("p {input} q\n")), format!("<p>p {written} q</p>\n"), "{input}");
    }
}
```

An image's description is not cleaned: a raw tag there is its `alt`
text, written escaped by comrak, and a `script`'s content in it stays.

```rust
#[test]
fn an_images_description_keeps_its_raw_tags_as_text() {
    let html = to_html("![a <script>z</script> b](p.png)\n");
    assert_eq!(html, "<p><img src=\"p.png\" alt=\"a &lt;script&gt;z&lt;/script&gt; b\" /></p>\n");
}
```

The usual block: a `<details>` whose Markdown is between blank lines,
and a key in a sentence.

```rust
#[test]
fn details_hold_their_markdown_and_kbd_its_key() {
    let html = to_html("<details>\n<summary>More</summary>\n\nSome **bold** text.\n\n</details>\n\nPress <kbd>Ctrl</kbd>+<kbd>C</kbd>.\n");
    assert_eq!(
        html,
        "<details>\n<summary>More</summary>\n<p>Some <strong>bold</strong> text.</p>\n</details>\n\
         <p>Press <kbd>Ctrl</kbd>+<kbd>C</kbd>.</p>\n"
    );
}
```

Matching: a tag is kept only with its end among the same children, as
the engine nests them; a removed tag keeps its text.

```rust
#[test]
fn a_tag_is_kept_only_with_its_end() {
    for (input, written) in [
        ("<b>x", "<p>x</p>\n"),
        ("x</b>", "<p>x</p>\n"),
        ("<b><i>x</b></i>", "<p><b>x</b></p>\n"),
        ("<b>a <i>b</i> c</b>", "<p><b>a <i>b</i> c</b></p>\n"),
        ("*<b>x*</b>", "<p><em>x</em></p>\n"),
        ("<details>\n<summary>s</summary>\n\nafter\n", "\n<summary>s</summary>\n<p>after</p>\n"),
        ("> <details>\n\n</details>\n", "<blockquote>\n</blockquote>\n"),
        ("<table><tr><td>x</table>", "<table>x</table>\n"),
        (
            "<table><tr><td><table><tr><td>in</td></tr></table></td></tr></table>",
            "<table><tr><td><table><tr><td>in</td></tr></table></td></tr></table>\n",
        ),
    ] {
        assert_eq!(to_html(input), written, "{input:?}");
    }
}
```

The hostile corpus: each case is a file, what its page must not hold, and
what it must. Each check holds of the cleaned page and fails of the page
comrak writes with raw HTML passed through (`unsafe_html`), so none of
them would pass without the cleaning.

```rust
const RAW_HOSTILE: &[(&str, &[&str], &[&str])] = &[
    ("<script>alert(1)</script>\n", &["<script", "alert"], &[]),
    ("a <script>alert(1)</script> b\n", &["<script", "alert"], &["<p>a  b</p>"]),
    ("a <ScRiPt >alert(1)</sCrIpT > b\n", &["cript", "alert"], &["<p>a  b</p>"]),
    ("<img src=x onerror=alert(1)>\n", &["onerror", "alert"], &["<img src=\"x\" />"]),
    ("<IMG SRC=x ONERROR=\"alert(1)\">\n", &["ONERROR", "onerror", "alert"], &["<img src=\"x\" />"]),
    ("<div>\n<img src=\"x\"onerror=alert(1)>\n</div>\n", &["onerror", "alert"], &["<img src=\"x\" />"]),
    ("<a href=\"javascript:alert(1)\">raw</a>\n", &["href", "javascript"], &["raw"]),
    ("<a href=\"JaVaScRiPt:alert(1)\">raw</a>\n", &["href", "JaVaScRiPt"], &["raw"]),
    ("<a href=\" javascript:alert(1)\">raw</a>\n", &["href", "javascript"], &["raw"]),
    ("<a href=\"java\tscript:alert(1)\">raw</a>\n", &["href", "script:"], &["raw"]),
    ("<a href=\"&#106;avascript:alert(1)\">raw</a>\n", &["href", "&#106;"], &["raw"]),
    ("<a href=\"&#x6A;avascript:alert(1)\">raw</a>\n", &["href", "&#x6A;"], &["raw"]),
    ("<a href=\"&#0000106avascript:alert(1)\">raw</a>\n", &["href", "&#0000106"], &["raw"]),
    ("<a href=\"java&Tab;script:alert(1)\">raw</a>\n", &["href", "&Tab;"], &["raw"]),
    ("<a href=\"javascript&colon;alert(1)\">raw</a>\n", &["href", "&colon;"], &["raw"]),
    ("<a href=\"data:text/html,<script>alert(1)</script>\">raw</a>\n", &["href", "data:", "alert"], &["raw"]),
    ("<a href=\"vbscript:msgbox(1)\">raw</a>\n", &["href", "vbscript"], &["raw"]),
    ("<a href=\"//evil.example/x\">raw</a>\n", &["href", "evil"], &["raw"]),
    ("<a href=\"/&#47;evil.example/x\">raw</a>\n", &["href", "evil"], &["raw"]),
    ("<img src=\"data:image/svg+xml,<svg onload=alert(1)>\" alt=\"an svg\">\n", &["<img", "data:", "alert"], &["an svg"]),
    ("<img src=\"javascript:alert(1)\">\n", &["<img", "javascript"], &[]),
    ("<p style=\"background:url(https://evil.example)\" class=x id=y onclick=z>t</p>\n", &["style", "class", "id=", "onclick"], &["<p>t</p>"]),
    ("<style>body{background:url(https://evil.example)}</style>\n", &["<style", "evil"], &[]),
    ("<svg onload=alert(1)><circle r=1></circle></svg> s\n", &["<svg", "<circle", "alert"], &["s"]),
    ("<math><mi>x</mi><maction actiontype=statusline>y</maction></math> m\n", &["<math", "<mi", "maction"], &["xy m"]),
    ("<iframe src=\"https://evil.example\">in</iframe>\n", &["<iframe", "evil", "in"], &[]),
    ("<iframe>\n\nMarkdown **inside**\n\n</iframe>\n\nafter\n", &["<iframe", "inside"], &["<p>after</p>"]),
    ("<object data=x.swf>fallback</object><embed src=x.swf>\n", &["<object", "<embed", "fallback", "swf"], &[]),
    ("<template><img src=x onerror=alert(1)></template>\n", &["<template", "<img", "alert"], &[]),
    ("<noscript><b>no</b></noscript> n\n", &["noscript", "<b>"], &["n"]),
    ("<base href=\"https://evil.example/\"><meta http-equiv=refresh content=0><link rel=stylesheet href=x.css>\n", &["<base", "<meta", "<link", "evil"], &[]),
    ("<form action=\"https://evil.example\"><input name=q><button>Go</button></form>\n", &["<form", "<input", "<button", "evil"], &["Go"]),
    ("<details open>\n<summary>s</summary>\n\nswallowed?\n\n## Next\n", &["<details"], &["<h2"]),
    ("<details><summary>x</summary><script>alert(1)</script></details>\n", &["<script", "alert"], &["<details><summary>x</summary></details>"]),
    ("<!-- <script>alert(1)</script> -->c\n", &["<!--", "alert"], &["c"]),
    ("<div><![CDATA[<script>alert(1)</script>]]>c</div>\n", &["CDATA", "alert"], &["<div>c</div>"]),
    ("<div><?php alert(1) ?>c</div>\n", &["<?", "alert"], &["<div>c</div>"]),
    ("<abbr title='\"><script>alert(1)</script>'>x</abbr>\n", &["<script", "\"><"], &["<abbr title=\"&quot;&gt;&lt;script&gt;alert(1)&lt;/script&gt;\">x</abbr>"]),
    ("<div>\n<b title=\"a\nb\" onclick=alert(1)>x</b>\n</div>\n", &["onclick", "alert"], &["<b>x</b>"]),
    ("<div>\n<a href=\"https://ok.example\n</div>\n\nafter\n", &["<a", "ok.example"], &["<p>after</p>"]),
    ("<div>\n<style>a</b><script>alert(1)</style>after\n</div>\n", &["<style", "<script", "alert"], &["after"]),
    ("<div>\n<textarea><b>t</b></textarea>\n</div>\n", &["<textarea", "<b>"], &["&lt;b&gt;t&lt;/b&gt;"]),
    ("<div>\n<xmp><img src=x onerror=alert(1)></xmp>\n</div>\n", &["<xmp", "<img"], &["&lt;img"]),
];

fn unsafe_html(source: &str) -> String {
    let mut options = options();
    options.render.r#unsafe = true;
    comrak::markdown_to_html(source, &options)
}

fn holds(html: &str, not: &[&str], must: &[&str]) -> bool {
    not.iter().all(|n| !html.contains(n)) && must.iter().all(|m| html.contains(m))
}

#[test]
fn the_raw_hostile_corpus_is_cleaned() {
    for (source, not, must) in RAW_HOSTILE {
        let html = to_html(source);
        assert!(holds(&html, not, must), "{source:?} gave:\n{html}");
        assert_inert(&html);
    }
}

#[test]
fn without_the_cleaning_each_hostile_check_fails() {
    for (source, not, must) in RAW_HOSTILE {
        let html = unsafe_html(source);
        assert!(!holds(&html, not, must), "{source:?} passes uncleaned:\n{html}");
    }
}
```

Text in raw HTML keeps its character references for the engine to read,
and a `<` or `>` in it is text.

```rust
#[test]
fn raw_text_is_text() {
    assert_eq!(to_html("<div>\na < b &amp; &copy; &lt;i&gt;\n</div>\n"), "<div>\na &lt; b &amp; &copy; &lt;i&gt;\n</div>\n");
}
```

`decode_references` reads an address's references as the engine does,
and leaves what it doesn't know as written.

```rust
#[test]
fn an_address_is_read_with_its_references() {
    for (value, read) in [
        ("&#106;avascript:", "javascript:"),
        ("&#x6a;&#X61;", "ja"),
        ("&#106avascript:", "javascript:"),
        ("&#0000000106;", "j"),
        ("&#99999999999;", "\u{fffd}"),
        ("&#0;&#xD800;&#x110000;", "\u{fffd}\u{fffd}\u{fffd}"),
        ("&#;&#x;", "&#;&#x;"),
        ("java&Tab;script&colon;", "java\tscript:"),
        ("&sol;&sol;evil", "//evil"),
        ("?a=1&amp;b=2&b=3", "?a=1&b=2&b=3"),
        ("&amp=1&ampx&amp", "&amp=1&ampx&"),
        ("&copy;&nosuch;", "&copy;&nosuch;"),
    ] {
        assert_eq!(decode_references(value), read, "{value:?}");
    }
}
```

`pieces` reads tags as the engine's tokenizer does in the cases that
matter: quotes, attributes with no value or no quotes, slashes, every
way a comment ends, and a tag that never ends taking the rest. `read`
shows each piece as a string: a start tag with its attributes as
`key=[value]`, an end tag, or text in quotes.

```rust
fn read(html: &str) -> Vec<String> {
    pieces(html)
        .into_iter()
        .map(|piece| match piece {
            Piece::Start(name, attributes) => {
                let attributes: String = attributes.iter().map(|(k, v)| format!(" {k}=[{v}]")).collect();
                format!("<{name}{attributes}>")
            }
            Piece::End(name) => format!("</{name}>"),
            Piece::Text(text) => format!("{text:?}"),
        })
        .collect()
}

#[test]
fn pieces_read_tags_as_the_engine_does() {
    assert_eq!(
        read("<A HREF=x Title='a>b' open/data-x = \"1\" href=y>t</A>"),
        ["<a href=[x] title=[a>b] open=[] data-x=[1]>", "\"t\"", "</a>"]
    );
    assert_eq!(read("<img/src=x/>"), ["<img src=[x/]>"]);
    assert_eq!(read("a < b <3 <b"), ["\"a < b <3 \""]);
    assert!(read("<b title=\"x>").is_empty());
    assert_eq!(read("x<!-->y<!--->z<!-- a --!>w<!-- b --->v</>u</ x>t<!-- never"), ["\"xyzwvut\""]);
    assert_eq!(read("<script>a</b>\"</script x></script>"), ["<script>", "\"a</b>\\\"\"", "</script>", "</script>"]);
}
```

A file of unclosed and unmatched tags is cleaned in time linear in its
size: a megabyte of each kind (two of the ends) took at most 1.3 s in
release, the guard's and the page's two parses about 0.8 s of that
(one-off run, 2026-12-04; run by hand in release, like the guard's, and
it prints one parse's time beside the whole).

```rust
#[test]
#[ignore = "timing; run by hand in release"]
fn a_megabyte_of_unclosed_tags_is_cleaned_quickly() {
    let megabyte = |unit: &str| unit.repeat((1 << 20) / unit.len());
    for (name, text) in [
        ("inline scripts", megabyte("a <script> ")),
        ("inline bolds", megabyte("a <b> ")),
        ("ends", megabyte("<i> ") + &megabyte("</b> ")),
        ("block scripts", format!("<div>\n{}", megabyte("<script>x "))),
        ("block tags", format!("<div>\n{}", megabyte("<b title=x>y "))),
        ("unended", format!("<div>\n{}", megabyte("<a "))),
    ] {
        let started = std::time::Instant::now();
        let _ = comrak::parse_document(&Arena::new(), &text, &options());
        let parse = started.elapsed();
        let started = std::time::Instant::now();
        let html = to_html(&text);
        let whole = started.elapsed();
        assert_inert(&html);
        println!("{name}: {whole:?} ({parse:?} of it one parse)");
        assert!(whole < std::time::Duration::from_secs(5), "{name}");
    }
}
```

Two more shapes, inside one block of HTML: many comments, where one way
of ending a comment (`--!>`) never comes, and one tag of many
attributes. Each must be read in one pass. When the first was read by
searching for each ending in turn, and the second by comparing each
attribute with those before it, a megabyte of comments took 107 s and
of attributes 27 s; read in one pass, 0.08 s and 0.44 s (one-off runs
in release, 2026-12-04). Timed by hand in release, as above.

```rust
fn read_in_time(name: &str, text: &str) {
    let started = std::time::Instant::now();
    let html = to_html(text);
    let whole = started.elapsed();
    assert_inert(&html);
    println!("{name}: {whole:?}");
    assert!(whole < std::time::Duration::from_secs(5), "{name}: {whole:?}");
}

#[test]
#[ignore = "timing; run by hand in release"]
fn a_megabyte_of_comments_is_read_quickly() {
    read_in_time("comments", &format!("<div>\n{}\n</div>\n", "<!---->".repeat((1 << 20) / 7)));
}

#[test]
#[ignore = "timing; run by hand in release"]
fn a_tag_of_a_megabyte_of_attributes_is_read_quickly() {
    let names: String = (0..(1 << 20) / 8).map(|n| format!(" a{n}")).collect();
    read_in_time("attributes", &format!("<div>\n<b{names}>x</b>\n</div>\n"));
}
```

### Links and images

`is_web_address` against the forms that matter: kept are web, mail,
relative and fragment addresses; refused is every other scheme, however
it is written, and a path naming a host.

```rust
#[test]
fn only_web_mail_and_relative_addresses_are_kept() {
    for kept in [
        "https://example.com",
        "HTTP://example.com",
        "mailto:a@example.com",
        "notes/a.md",
        "a.md#part",
        "#part",
        "?q=1",
        "/abs/path.md",
        "pic.png",
        "a/b:c",
        "a b:c",
        "",
    ] {
        assert!(is_web_address(kept), "{kept:?} refused");
    }
    for refused in [
        "javascript:alert(1)",
        "JAVASCRIPT:alert(1)",
        "java\tscript:alert(1)",
        "java\nscript:alert(1)",
        " javascript:alert(1)",
        "\u{1}javascript:alert(1)",
        "javascript:alert(1)\u{0}",
        "vbscript:x",
        "data:image/png;base64,x",
        "file:///etc/passwd",
        "ftp://example.com",
        "blob:https://example.com/x",
        "about:blank",
        "x-custom+scheme.1:thing",
        "//evil.example/x",
        "\\\\evil.example\\x",
        "/\\evil.example",
        "\\/evil.example",
    ] {
        assert!(!is_web_address(refused), "{refused:?} kept");
    }
}
```

### Wiki links

`wiki_href`: the folder and below, as `.md` files; never out of it.

```rust
#[test]
fn wiki_links_stay_in_the_folder_and_below() {
    for (target, href) in [
        ("note", Some("note.md")),
        ("notes/today", Some("notes/today.md")),
        ("notes\\today", Some("notes/today.md")),
        ("Note.MD", Some("Note.MD")),
        ("my note", Some("my%20note.md")),
        ("a?b#Some Heading", Some("a%3Fb.md#some-heading")),
        ("#Here", Some("#here")),
        ("café", Some("caf%C3%A9.md")),
        ("./note", Some("./note.md")),
        ("../up", None),
        ("a/../../up", None),
        ("/etc/passwd", None),
        ("\\\\host\\share", None),
        ("C:/x", None),
        ("javascript:alert(1)", None),
        ("a//b", None),
        ("", None),
    ] {
        assert_eq!(wiki_href(target).as_deref(), href, "{target:?}");
    }
}

#[test]
fn a_wiki_link_is_a_link_or_its_text() {
    let html = to_html("[[notes/a|Shown]] and [[../b|Up]] and [[c]]\n");
    assert_eq!(html, "<p><a href=\"notes/a.md\">Shown</a> and Up and <a href=\"c.md\">c</a></p>\n");
}
```

### Maths

Inline and display maths are MathML; a formula math-core can't convert
shows as its LaTeX in `code`, escaped.

```rust
#[test]
fn maths_is_mathml_or_its_latex() {
    let html = to_html("$\\frac{a}{b}$ and $\\nosuch<x>$\n\n$$\nx^2\n$$\n");
    has(&html, "<math><mfrac><mi>a</mi><mi>b</mi></mfrac></math>");
    has(&html, "<code class=\"math\">\\nosuch&lt;x&gt;</code>");
    has(&html, "<math display=\"block\"><msup><mi>x</mi><mn>2</mn></msup></math>");
}
```

### Front matter

`front_matter_rows`: `key: value` lines, continued lines, comments, and
a line with no key; the table escapes what it shows.

```rust
#[test]
fn front_matter_is_read_as_rows() {
    let rows = front_matter_rows("---\ntitle: A: B\ntags:\n  - a\n  - b\n# note\n\nloose line\nempty:\n---\n");
    let expected: Vec<(String, Vec<String>)> = vec![
        ("title".into(), vec!["A: B".into()]),
        ("tags".into(), vec!["- a".into(), "- b".into()]),
        (String::new(), vec!["loose line".into()]),
        ("empty".into(), vec![]),
    ];
    assert_eq!(rows, expected);
}

#[test]
fn front_matter_is_a_small_table() {
    let html = to_html("---\ntitle: <b>x</b> & y\ntags:\n  - a\n  - b\n---\n\nText\n");
    assert_eq!(
        html,
        "<table class=\"front-matter\">\n<tbody>\n\
         <tr><th>title</th><td>&lt;b&gt;x&lt;/b&gt; &amp; y</td></tr>\n\
         <tr><th>tags</th><td>- a<br />- b</td></tr>\n\
         </tbody>\n</table>\n<p>Text</p>\n"
    );
}
```

## The viewer's reach

### Markdown pages

A Markdown page is a `file:` address whose file name ends in `.md`, in
any case, after percent-decoding; nothing else is, a web address to a
`.md` included.

```rust
#[test]
fn markdown_pages_are_md_files() {
    for yes in ["file:///home/u/a.md", "file:///home/u/A.MD", "file:///home/u/a%2Emd", "file:///home/u/my%20notes/a.md"] {
        assert!(is_markdown(yes), "{yes}");
    }
    for no in ["file:///home/u/a.md.txt", "file:///home/u/.md", "file:///home/u/a.markdown", "https://example.com/a.md", "a.md", ""] {
        assert!(!is_markdown(no), "{no}");
    }
}
```

### Addresses in the view

A page's address in the view is its absolute path on the `mako-md`
scheme, encoded as its `file:` address is; a file that isn't there still
has one.

```rust
#[test]
fn a_page_is_served_at_its_own_path() {
    let reach = Reach::of("file:///nowhere/my%20notes/a.md").expect("a file address");
    assert_eq!(reach.page(), "mako-md://local/nowhere/my%20notes/a.md");
    assert_eq!(reach.file(), Path::new("/nowhere/my notes/a.md"));
    assert_eq!(reach.title(), "a.md");
    assert!(reach.is_page("mako-md://local/nowhere/my%20notes/a.md#a-heading"));
    assert!(Reach::of("https://example.com/a.md").is_none());
}
```

### A new document

A new document's address is ours (`mako-new`), one per number, and no
other address is one; it isn't a Markdown file's, and has no file reach.
Its own reach is named `/Untitled.md`, titled "Untitled", and reads the
empty text. Nothing of the disk is reached from it: an image or a `.md`
of a real folder, named by its absolute path, is refused before it is
opened, while the page itself and a web address are judged as from any
page. Its page is served from the text, titled "Untitled", and from no
text as the empty document. This fails if a new document reads a file,
or opens an image or a page from the disk.

```rust
#[test]
fn a_new_document_has_no_file_and_reaches_no_folder() {
    assert_eq!(new_document(1), "mako-new:1");
    assert_ne!(new_document(1), new_document(2));
    assert!(is_new_document(&new_document(7)));
    for other in ["file:///n/Untitled.md", "mako-md://local/Untitled.md", "https://x.test/", "mako-new", ""] {
        assert!(!is_new_document(other), "{other}");
    }
    assert!(!is_markdown(&new_document(1)) && Reach::of(&new_document(1)).is_none());
    let reach = Reach::new_document();
    assert!(!reach.is_judged() && !reach.moved());
    assert_eq!((reach.page(), reach.file(), reach.title().as_str()), ("mako-md://local/Untitled.md", Path::new("/Untitled.md"), "Untitled"));
    assert_eq!(reach.read(), Read::Bytes(Vec::new()));
    let tree = Tree::new("new-document", false);
    let real = |rest: &str| format!("mako-md://local{}", Url::from_file_path(tree.0.join(rest)).unwrap().path());
    assert!(tree.reach().image(&real("notes/pic.png")).is_ok(), "control: a file's page reaches the image");
    assert_eq!(reach.image(&real("notes/pic.png")).map(|(_, _, k)| k), Err(Refusal::NotFound));
    assert_eq!(reach.link(&real("notes/b.md")), Link::Refused(Refusal::NotFound));
    assert_eq!(reach.link("mako-md://local/b.md"), Link::Refused(Refusal::NotFound));
    assert_eq!(reach.link("mako-md://local/Untitled.md#top"), Link::Here);
    assert_eq!(reach.link("https://example.com/"), Link::Web("https://example.com/".into()));
    let serving = Serving::new(reach);
    let page = serving.reach().page().to_string();
    assert_eq!(serving.link(&page), Link::Here);
    match serving.answer(&page) {
        Answer::Page(html) => assert!(html.contains("<title>Untitled</title>") && html.contains("<main>\n</main>"), "{html}"),
        other => panic!("{other:?}"),
    }
    serving.set_text(Some("# Typed".into()));
    assert_eq!(serving.link(&page), Link::Here);
    match serving.answer(&page) {
        Answer::Page(html) => assert!(html.contains("<title>Untitled</title>") && html.contains("Typed</h1>"), "{html}"),
        other => panic!("{other:?}"),
    }
}
```

A page's source (D294) has an address of the run's own (`mako-source`),
which is no new document's and no Markdown file's; both are made this
run. Its reach is named `/Source.txt`, titled as given, reads its text,
and reaches nothing of the disk, as a new document's. Its page is the
text escaped whole into one `pre`, never Markdown or HTML: a script, a
tag, an image and a character reference show as written, and the page
keeps the viewer's policy. A text over `MAX_BYTES` isn't shown. This
fails if the source is parsed, can run or load anything, or reads a file.

```rust
#[test]
fn a_page_source_is_shown_as_text_and_reaches_nothing() {
    assert_eq!(source_page(1), "mako-source:1");
    assert!(is_source(&source_page(3)) && !is_new_document(&source_page(3)) && !is_markdown(&source_page(3)));
    assert!(made_this_run(&source_page(1)) && made_this_run(&new_document(1)));
    for other in ["https://x.test/", "file:///s.txt", "mako-md://local/Source.txt", ""] {
        assert!(!made_this_run(other), "{other}");
    }
    let text = "<script>alert(1)</script>\n<img src=x onerror=y> &amp; # Not a heading\n";
    let reach = Reach::source("Source of x", text.into());
    assert_eq!((reach.page(), reach.title().as_str()), ("mako-md://local/Source.txt", "Source of x"));
    assert_eq!(reach.read(), Read::Bytes(text.as_bytes().to_vec()));
    let tree = Tree::new("page-source", false);
    let real = |rest: &str| format!("mako-md://local{}", Url::from_file_path(tree.0.join(rest)).unwrap().path());
    assert_eq!(reach.image(&real("notes/pic.png")).map(|(_, _, k)| k), Err(Refusal::NotFound));
    assert_eq!(reach.link(&real("notes/b.md")), Link::Refused(Refusal::NotFound));
    let serving = Serving::new(reach);
    let page = serving.reach().page().to_string();
    assert_eq!(serving.link(&page), Link::Here);
    let Answer::Page(html) = serving.answer(&page) else { panic!("the page") };
    let body = html.split("<main>").nth(1).unwrap_or_default();
    assert_eq!(
        body,
        "\n<pre class=\"source\">&lt;script&gt;alert(1)&lt;/script&gt;\n&lt;img src=x onerror=y&gt; &amp;amp; # Not a heading\n</pre>\n</main></body></html>\n"
    );
    assert!(html.contains("<title>Source of x</title>") && html.contains(CSP) && html.contains("<body class=\"source\">"), "{html}");
    let large = "x".repeat(MAX_BYTES as usize + 1);
    let (html, links) = Reach::source("big", large.into()).render_and_links();
    assert!(html.contains("too large to show") && !html.contains("xxxx") && links.is_empty(), "{}", &html[..200]);
}
```

### A folder to reach into

`Tree` is a folder made for one test, removed when it ends:

```text
<tree>/secret.png, secret.md
<tree>/notes/a.md          the page
<tree>/notes/b.md, pic.png, notes.txt
<tree>/notes/sub/c.md, sub/d.png
```

and, where `links` is asked for, symbolic links in `notes`: `in.png` to
`pic.png`, `out.png` to `../secret.png`, `out.md` to `../secret.md`,
`txt.md` to `notes.txt`, and `outdir` to the tree itself.

```rust
struct Tree(PathBuf);

impl Tree {
    fn new(tag: &str, links: bool) -> Tree {
        let root = std::env::temp_dir().join(format!("mako-md-reach-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let notes = root.join("notes");
        std::fs::create_dir_all(notes.join("sub")).unwrap();
        for (path, text) in [
            ("secret.png", "s"),
            ("secret.md", "# secret"),
            ("notes/a.md", "# A"),
            ("notes/b.md", "# B"),
            ("notes/pic.png", "p"),
            ("notes/notes.txt", "t"),
            ("notes/sub/c.md", "# C"),
            ("notes/sub/d.png", "d"),
        ] {
            std::fs::write(root.join(path), text).unwrap();
        }
        if links {
            symlinks(&root);
        }
        Tree(root)
    }

    fn reach(&self) -> Reach {
        Reach::of(Url::from_file_path(self.0.join("notes/a.md")).unwrap().as_str()).unwrap()
    }

    fn at(&self, rest: &str) -> String {
        format!("{}{rest}", self.reach().page().trim_end_matches("a.md"))
    }
}

impl Drop for Tree {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}
```

Symbolic links are a Unix call; the library is built for Unix only
(B32), and the test that uses them says so.

```rust
#[cfg(unix)]
fn symlinks(root: &Path) {
    let notes = root.join("notes");
    for (link, to) in [
        ("in.png", "pic.png"),
        ("out.png", "../secret.png"),
        ("out.md", "../secret.md"),
        ("txt.md", "notes.txt"),
        ("outdir", ".."),
    ] {
        std::os::unix::fs::symlink(to, notes.join(link)).unwrap();
    }
}

#[cfg(not(unix))]
fn symlinks(_root: &Path) {}
```

### Images

An image of the folder or below loads, with its type; one outside it is
refused, by `../`, by `%2e%2e/`, by `..%2f`, by an absolute path or by
another host or scheme; so is a file that isn't an image, or isn't there.

```rust
#[test]
fn images_load_from_the_folder_and_below_only() {
    let tree = Tree::new("images", false);
    let reach = tree.reach();
    let real = |p: &str| tree.0.join(p).canonicalize().unwrap();
    let image = |a: &str| reach.image(a).map(|(_, real, kind)| (real, kind));
    assert_eq!(image(&tree.at("pic.png")), Ok((real("notes/pic.png"), "image/png")));
    assert_eq!(image(&tree.at("sub/d.png")), Ok((real("notes/sub/d.png"), "image/png")));
    for (address, why) in [
        (tree.at("../secret.png"), Refusal::Outside),
        (tree.at("%2e%2e/secret.png"), Refusal::Outside),
        (tree.at("%2E%2E/secret.png"), Refusal::Outside),
        (tree.at("..%2fsecret.png"), Refusal::Outside),
        (tree.at("sub/..%2F..%2Fsecret.png"), Refusal::Outside),
        ("mako-md://local/etc/passwd".to_string(), Refusal::Outside),
        ("mako-md://local/".to_string(), Refusal::Outside),
        (tree.at("notes.txt"), Refusal::NotImage),
        (tree.at("b.md"), Refusal::NotImage),
        (tree.at("missing.png"), Refusal::NotFound),
        (tree.at("sub"), Refusal::NotFound),
        (tree.at("pic.png").replace("//local/", "//elsewhere/"), Refusal::NotOurs),
        (tree.at("pic.png").replace("//local/", "//local:8080/"), Refusal::NotOurs),
        (tree.at("pic.png").replace("//local/", "//me@local/"), Refusal::NotOurs),
        (tree.at("pic.png").replace("mako-md:", "file:"), Refusal::NotOurs),
        ("https://example.com/pic.png".to_string(), Refusal::NotOurs),
        (tree.at("pic.png?1"), Refusal::Query),
        (tree.at("pic.png?"), Refusal::Query),
    ] {
        assert_eq!(image(&address).map(|(_, k)| k), Err(why), "{address}");
    }
}
```

A symbolic link is followed and judged by where it leads: one to an image
of the folder loads; one that leads out of the folder, a file or a
folder, is refused.

```rust
#[cfg(unix)]
#[test]
fn symbolic_links_are_judged_by_where_they_lead() {
    let tree = Tree::new("links", true);
    let reach = tree.reach();
    let pic = tree.0.join("notes/pic.png").canonicalize().unwrap();
    assert_eq!(reach.image(&tree.at("in.png")).map(|(_, real, k)| (real, k)), Ok((pic, "image/png")));
    assert_eq!(reach.image(&tree.at("out.png")).map(|(_, _, k)| k), Err(Refusal::Outside));
    assert_eq!(reach.image(&tree.at("outdir/secret.png")).map(|(_, _, k)| k), Err(Refusal::Outside));
    assert_eq!(reach.image(&tree.at("outdir/notes/pic.png")).map(|(_, _, k)| k), Ok("image/png"), "back inside");
    let secret = Url::from_file_path(tree.0.join("secret.md").canonicalize().unwrap()).unwrap().to_string();
    assert_eq!(reach.link(&tree.at("out.md")), Link::Markdown(secret.clone()), "a .md anywhere, as the file it leads to");
    assert_eq!(reach.link(&tree.at("outdir/secret.md")), Link::Markdown(secret));
    assert_eq!(reach.link(&tree.at("txt.md")), Link::Refused(Refusal::NotMarkdown));
}
```

A folder reached through a symbolic link is the folder it leads to: a
page opened as `<link>/a.md` reaches the real folder's images, and is
still itself.

```rust
#[cfg(unix)]
#[test]
fn a_linked_folder_is_its_real_folder() {
    let tree = Tree::new("linked-folder", false);
    let link = tree.0.join("alias");
    std::os::unix::fs::symlink(tree.0.join("notes"), &link).unwrap();
    let reach = Reach::of(Url::from_file_path(link.join("a.md")).unwrap().as_str()).unwrap();
    assert!(reach.page().ends_with("/alias/a.md"), "{}", reach.page());
    assert!(reach.is_page(reach.page()));
    let pic = reach.page().replace("a.md", "pic.png");
    assert_eq!(reach.image(&pic).map(|(_, _, k)| k), Ok("image/png"));
    assert_eq!(reach.image(&reach.page().replace("a.md", "../secret.png")).map(|(_, _, k)| k), Err(Refusal::Outside));
}
```

### Links

The page itself, with a fragment, goes ahead; another `.md`, of the
folder, below it or outside it (by `../` or an absolute path; the Human,
2026-12-05 06:47), opens as the `file:` address of the file it resolves
to; a web address opens as a lane; everything else is refused: a `..`
hidden behind an encoded slash, not Markdown, a file
outside the folder that is neither Markdown nor a table, not there, or
another scheme.

```rust
#[test]
fn links_open_markdown_from_anywhere_and_web_pages_only() {
    let tree = Tree::new("links-plain", false);
    let reach = tree.reach();
    let file = |p: &str| Url::from_file_path(tree.0.join(p).canonicalize().unwrap()).unwrap().to_string();
    assert_eq!(reach.link(reach.page()), Link::Here);
    assert_eq!(reach.link(&tree.at("a.md#a")), Link::Here);
    assert_eq!(reach.link(&tree.at("b.md")), Link::Markdown(file("notes/b.md")));
    assert_eq!(reach.link(&tree.at("sub/c.md#x")), Link::Markdown(file("notes/sub/c.md")));
    assert_eq!(reach.link("https://example.com/a?b#c"), Link::Web("https://example.com/a?b#c".to_string()));
    assert_eq!(reach.link("http://example.com"), Link::Web("http://example.com/".to_string()));
    assert_eq!(reach.link(&tree.at("../secret.md")), Link::Markdown(file("secret.md")), "outside the folder");
    let absolute = format!("mako-md://local{}", Url::from_file_path(tree.0.join("secret.md")).unwrap().path());
    assert_eq!(reach.link(&absolute), Link::Markdown(file("secret.md")), "by an absolute path");
    assert_eq!(reach.link(&tree.at("%2e%2e/secret.md")), Link::Markdown(file("secret.md")), "`%2e%2e` is `..` to the URL parser");
    for (address, why) in [
        (tree.at("..%2Fsecret.md"), Refusal::Outside),
        (tree.at("../secret.png"), Refusal::Outside),
        (tree.at("notes.txt"), Refusal::NotMarkdown),
        (tree.at("pic.png"), Refusal::NotMarkdown),
        (tree.at("missing.md"), Refusal::NotFound),
        ("mailto:a@example.com".to_string(), Refusal::Scheme),
        ("file:///etc/passwd".to_string(), Refusal::Scheme),
        ("javascript:alert(1)".to_string(), Refusal::Scheme),
        ("data:text/html,x".to_string(), Refusal::Scheme),
        ("not an address".to_string(), Refusal::NotOurs),
        (tree.at("b.md?x"), Refusal::Query),
        (tree.at("a.md?x"), Refusal::Query),
    ] {
        assert_eq!(reach.link(&address), Link::Refused(why), "{address}");
    }
}
```

A page opened from a link has its own folder for its images: from
`sub/c.md`, `d.png` beside it loads, and `../pic.png` doesn't; a link to
`../a.md` opens, as a `.md` anywhere does.

```rust
#[test]
fn a_linked_page_reaches_its_own_folder() {
    let tree = Tree::new("own-folder", false);
    let Link::Markdown(c) = tree.reach().link(&tree.at("sub/c.md")) else { panic!("c.md opens") };
    let reach = Reach::of(&c).unwrap();
    let a = Url::from_file_path(tree.0.join("notes/a.md").canonicalize().unwrap()).unwrap().to_string();
    assert_eq!(reach.link(&reach.page().replace("c.md", "../a.md")), Link::Markdown(a));
    assert_eq!(reach.image(&reach.page().replace("c.md", "d.png")).map(|(_, _, k)| k), Ok("image/png"));
    assert_eq!(reach.image(&reach.page().replace("c.md", "../pic.png")).map(|(_, _, k)| k), Err(Refusal::Outside));
}
```

A link to a table file opens in the grid wherever the file is (D232 as
extended, the Human, 2026-12-04): of the folder, below it, or outside it
(by `../`, or by a symbolic link that leads out), as the file it resolves
to. One named a table that resolves to something else, one that isn't
there, and a JSON file (which doesn't open in the grid by itself) are
refused.

```rust
#[cfg(unix)]
#[test]
fn a_markdown_page_opens_a_table_from_anywhere() {
    let tree = Tree::new("md-table", true);
    for path in ["notes/t.csv", "notes/sub/t.parquet", "notes/t.json", "out.csv"] {
        std::fs::write(tree.0.join(path), "a\n1\n").unwrap();
    }
    std::os::unix::fs::symlink("../out.csv", tree.0.join("notes/link.csv")).unwrap();
    std::os::unix::fs::symlink("notes.txt", tree.0.join("notes/txt.csv")).unwrap();
    let reach = tree.reach();
    let file = |p: &str| Url::from_file_path(tree.0.join(p).canonicalize().unwrap()).unwrap().to_string();
    assert_eq!(reach.link(&tree.at("t.csv")), Link::Table(file("notes/t.csv")));
    assert_eq!(reach.link(&tree.at("sub/t.parquet")), Link::Table(file("notes/sub/t.parquet")));
    assert_eq!(reach.link(&tree.at("../out.csv")), Link::Table(file("out.csv")), "outside the folder");
    assert_eq!(reach.link(&tree.at("link.csv")), Link::Table(file("out.csv")), "as the file a link leads to");
    for (address, why) in [
        (tree.at("txt.csv"), Refusal::NotMarkdown),
        (tree.at("missing.csv"), Refusal::NotFound),
        (tree.at("t.json"), Refusal::NotMarkdown),
    ] {
        assert_eq!(reach.link(&address), Link::Refused(why), "{address}");
    }
}
```

### The page

The page is the file's HTML in our document: titled with the file's name
(escaped), with the policy in a `meta` element, no referrer, and our
stylesheet; the file's own script is gone. A file over `MAX_BYTES` isn't
rendered, and a missing one says it couldn't be read.

```rust
#[test]
fn the_page_is_our_document_around_the_files_html() {
    let tree = Tree::new("render", false);
    let file = tree.0.join("notes/<x>.md");
    std::fs::write(&file, "# Hi\n\n<script>document.title = 'ran'</script>\n\n![p](pic.png)\n").unwrap();
    let reach = Reach::of(Url::from_file_path(&file).unwrap().as_str()).unwrap();
    let page = reach.render();
    has(&page, "<title>&lt;x&gt;.md</title>");
    has(&page, &format!("<meta http-equiv=\"Content-Security-Policy\" content=\"{CSP}\">"));
    has(&page, "<meta name=\"referrer\" content=\"no-referrer\">");
    has(&page, "<h1 id=\"hi\">Hi</h1>");
    has(&page, "<img src=\"pic.png\" alt=\"p\" />");
    lacks(&page, "<script");
    lacks(&page, "'ran'");
    assert_eq!(page.matches("<style>").count(), 1);

    std::fs::write(&file, vec![b'a'; MAX_BYTES as usize + 1]).unwrap();
    has(&reach.render(), "This file is too large to show");
    std::fs::write(&file, vec![b'a'; MAX_BYTES as usize]).unwrap();
    lacks(&reach.render(), "too large");
    std::fs::remove_file(&file).unwrap();
    has(&reach.render(), "This file couldn't be read.");
}

#[test]
fn reading_is_capped() {
    let tree = Tree::new("capped", false);
    let f = tree.0.join("notes/pic.png");
    assert_eq!(read_capped(File::open(&f).unwrap(), 1).unwrap(), Some(b"p".to_vec()));
    assert_eq!(read_capped(File::open(&f).unwrap(), 0).unwrap(), None);
}
```

### What is read is what was judged

The security review's race: a name checked, then swapped for a link out
of the folder before it is read. An image is returned open, so swapping
its name afterwards changes nothing read; the page is read only if what
opens is the file the page was opened on; a link to a `.md` through a
symbolic link opens the file it led to, not the link's name.

```rust
#[cfg(unix)]
#[test]
fn what_is_read_is_what_was_judged() {
    let tree = Tree::new("swap", false);
    let notes = tree.0.join("notes");
    let (file, _, _) = reach_image(&tree, "pic.png");
    std::fs::remove_file(notes.join("pic.png")).unwrap();
    std::os::unix::fs::symlink("../secret.png", notes.join("pic.png")).unwrap();
    assert_eq!(read_capped(file, 10).unwrap(), Some(b"p".to_vec()), "the file judged, not the link swapped in");
    assert_eq!(tree.reach().image(&tree.at("pic.png")).map(|(_, _, k)| k), Err(Refusal::Outside));

    let reach = tree.reach();
    has(&reach.render(), "<h1 id=\"a\">A</h1>");
    std::fs::remove_file(notes.join("a.md")).unwrap();
    std::os::unix::fs::symlink("../secret.md", notes.join("a.md")).unwrap();
    let page = reach.render();
    has(&page, "This file couldn't be read.");
    lacks(&page, "secret");

    std::os::unix::fs::symlink("sub/c.md", notes.join("to-c.md")).unwrap();
    let c = Url::from_file_path(notes.join("sub/c.md").canonicalize().unwrap()).unwrap().to_string();
    assert_eq!(tree.reach().link(&tree.at("to-c.md")), Link::Markdown(c));
}

fn reach_image(tree: &Tree, name: &str) -> (File, PathBuf, &'static str) {
    tree.reach().image(&tree.at(name)).expect("an image of the folder")
}
```

A named pipe under an image's name is refused at once: it isn't a plain
file, so it is never opened for reading and can't hold its view's reader.

```rust
#[cfg(unix)]
#[test]
fn a_named_pipe_is_refused_without_waiting() {
    let tree = Tree::new("fifo", false);
    mkfifo(&tree.0.join("notes/pipe.png"));
    assert_eq!(tree.reach().image(&tree.at("pipe.png")).map(|(_, _, k)| k), Err(Refusal::NotFound));
}
```

A page that isn't a plain file is never read: a named pipe (whose
reader would wait for a writer, or read without end) and a link to
`/dev/zero` (a device, which reads without end) each say they couldn't
be read, at once. A page that is a link to a plain file elsewhere (a
dotfiles manager's) is shown: its bound is the folder of the file it
resolved to.

```rust
#[cfg(unix)]
#[test]
fn a_page_that_is_no_plain_file_is_not_read() {
    let tree = Tree::new("page-kinds", false);
    let notes = tree.0.join("notes");
    mkfifo(&notes.join("pipe.md"));
    std::os::unix::fs::symlink("/dev/zero", notes.join("zero.md")).unwrap();
    std::os::unix::fs::symlink("../secret.md", notes.join("elsewhere.md")).unwrap();
    let page = |name: &str| Reach::of(Url::from_file_path(notes.join(name)).unwrap().as_str()).unwrap().render();
    let started = std::time::Instant::now();
    has(&page("pipe.md"), "This file couldn't be read.");
    has(&page("zero.md"), "This file couldn't be read.");
    assert!(started.elapsed() < std::time::Duration::from_secs(2), "{:?}", started.elapsed());
    has(&page("elsewhere.md"), "<h1 id=\"secret\">secret</h1>");
}

#[cfg(unix)]
fn mkfifo(path: &Path) {
    let c = std::ffi::CString::new(path.as_os_str().as_encoded_bytes()).unwrap();
    // SAFETY: a valid NUL-terminated path.
    assert_eq!(unsafe { libc::mkfifo(c.as_ptr(), 0o600) }, 0);
}
```

A folder that holds devices never opens one, not even to refuse it: in
`/`, `/dev/zero` is refused. A named pipe shows that nothing is opened
for reading: a writer waiting for a reader on it is still waiting after
the pipe was refused, so the refusal never opened it.

```rust
#[cfg(target_os = "linux")]
#[test]
fn a_device_or_pipe_is_never_opened() {
    assert_eq!(open_in(Path::new("/"), Path::new("/dev/zero")).map(|_| ()), Err(Refusal::NotFound));
    assert_eq!(open_in(Path::new("/dev"), Path::new("/dev/null")).map(|_| ()), Err(Refusal::NotFound));
    let tree = Tree::new("pipe-unopened", false);
    let pipe = tree.0.join("notes/pipe.png");
    mkfifo(&pipe);
    let writer = {
        let pipe = pipe.clone();
        std::thread::spawn(move || std::fs::OpenOptions::new().write(true).open(pipe).map(drop))
    };
    std::thread::sleep(std::time::Duration::from_millis(100));
    let folder = tree.0.join("notes").canonicalize().unwrap();
    assert_eq!(open_in(&folder, &pipe).map(|_| ()), Err(Refusal::NotFound));
    std::thread::sleep(std::time::Duration::from_millis(200));
    assert!(!writer.is_finished(), "the writer found a reader: the pipe was opened");
    drop(File::open(&pipe).unwrap());
    writer.join().unwrap().unwrap();
}
```

Both ways of opening beneath the folder refuse a step out of it, and the
walk (for a kernel without `openat2`) follows no symbolic link at all,
even one that stays in the folder; `open_in` resolves names first, so a
file of the folder reaches the walk with none in its path.

```rust
#[cfg(target_os = "linux")]
#[test]
fn opening_beneath_the_folder_never_leaves_it() {
    use std::os::unix::fs::OpenOptionsExt as _;
    let tree = Tree::new("beneath", true);
    let dir = std::fs::OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_PATH | libc::O_DIRECTORY)
        .open(tree.0.join("notes"))
        .unwrap();
    assert!(openat2_beneath(&dir, Path::new("pic.png")).is_ok());
    assert!(openat2_beneath(&dir, Path::new("in.png")).is_ok(), "a link that stays in the folder");
    for out in ["../secret.png", "out.png", "outdir/secret.png", "/etc/passwd"] {
        let e = openat2_beneath(&dir, Path::new(out)).expect_err(out);
        assert!(matches!(e.raw_os_error(), Some(libc::EXDEV | libc::ELOOP)), "{out}: {e}");
    }
    assert!(walk_beneath(&dir, Path::new("pic.png")).is_ok_and(|f| plain(&f).is_ok()));
    assert!(walk_beneath(&dir, Path::new("sub/d.png")).is_ok_and(|f| plain(&f).is_ok()));
    for no in ["in.png", "out.png", "outdir/secret.png", "outdir/notes/pic.png", "../secret.png", ""] {
        let held = walk_beneath(&dir, Path::new(no));
        assert!(held.is_err() || held.is_ok_and(|f| plain(&f).is_err()), "{no}");
    }
}
```

A link's judgement on the browser's thread needs no disk: `link_now`
answers the page itself, a web address, another scheme and an address
refused by its name, and leaves a file of the folder (`None`) to be
opened elsewhere, even one that isn't there.

```rust
#[test]
fn what_needs_no_disk_is_judged_at_once() {
    let reach = Reach::of("file:///nowhere/notes/a.md").unwrap();
    let at = |rest: &str| format!("mako-md://local/nowhere/notes/{rest}");
    assert_eq!(reach.link_now(&at("a.md#x")), Some(Link::Here));
    assert_eq!(reach.link_now("https://example.com/"), Some(Link::Web("https://example.com/".to_string())));
    assert_eq!(reach.link_now("mailto:a@example.com"), Some(Link::Refused(Refusal::Scheme)));
    assert_eq!(reach.link_now(&at("b.md?x")), Some(Link::Refused(Refusal::Query)));
    assert_eq!(reach.link_now(&at("..%2fb.md")), Some(Link::Refused(Refusal::Outside)));
    assert_eq!(reach.link_now(&at("b.md")), None);
    assert_eq!(reach.link(&at("b.md")), Link::Refused(Refusal::NotFound));
}
```

### Serving the view

The page is served once for each navigation to it, and never as an
image of itself; the page's images share one budget, which a new
navigation to the page renews; an image over `MAX_IMAGE_BYTES` is
refused on its own.

```rust
#[test]
fn the_page_is_served_only_for_a_navigation_to_it() {
    let tree = Tree::new("serve-page", false);
    let serving = Serving::new(tree.reach());
    let page = serving.reach().page().to_string();
    assert_eq!(serving.answer(&page), Answer::Refused(Refusal::Unasked), "no navigation yet");
    assert_eq!(serving.link(&page), Link::Here);
    assert!(matches!(serving.answer(&page), Answer::Page(_)));
    assert_eq!(serving.answer(&page), Answer::Refused(Refusal::Unasked), "the page asked twice for one navigation");
    assert_eq!(serving.link(&page), Link::Here);
    assert_eq!(serving.answer_as(&page, false), Answer::Refused(Refusal::Unasked), "an img of the page itself");
    assert!(matches!(serving.answer(&page), Answer::Page(_)), "the navigation's leave kept for its own document");
    assert_eq!(serving.answer(&format!("{page}?1")), Answer::Refused(Refusal::Query));
    assert_eq!(serving.link(&format!("{page}#a")), Link::Here);
    assert!(matches!(serving.answer(&page), Answer::Page(_)), "a reload after a heading's link");
}
```

A page being edited is rendered from the editor's text (W5): given the
text, the page served is that text's, not the file's, its raw HTML still
cleaned and its images still judged by the folder; taken away, the file
is read again. Its links' texts are the text's. This fails if the text is
ignored, or outlives being taken away, or skips the cleaning.

```rust
#[test]
fn a_page_being_edited_is_rendered_from_its_text() {
    let tree = Tree::new("serve-text", false);
    let serving = Serving::new(tree.reach());
    let page = serving.reach().page().to_string();
    let served = || {
        serving.link(&page);
        match serving.answer(&page) {
            Answer::Page(html) => html,
            other => panic!("{other:?}"),
        }
    };
    assert!(served().contains("<h1 id=\"a\">A</h1>"), "control: the file");
    serving.set_text(Some("# Edited\n\n[to B](b.md) <script>x()</script>\n".into()));
    let html = served();
    assert!(html.contains("<h1 id=\"edited\">Edited</h1>") && !html.contains(">A</h1>"), "{html}");
    assert!(!html.contains("<script>x"), "{html}");
    assert_eq!(serving.link_text(&tree.at("b.md")), "to B");
    assert_eq!(serving.answer(&tree.at("pic.png")), Answer::Image(b"p".to_vec(), "image/png"));
    assert_eq!(serving.answer(&tree.at("../secret.png")), Answer::Refused(Refusal::Outside));
    serving.set_text(None);
    assert!(served().contains("<h1 id=\"a\">A</h1>"), "the file again");
}
```

A `judged` page (one whose address is the file a link resolved to) is
served while its name is still that file, and refused as `Moved` once
the name leads elsewhere: swapped for a symbolic link out of the folder,
nothing of the file it leads to is served. The same name reached as one
the user gave (not `judged`) is shown, as a dotfiles manager's link is.

```rust
#[cfg(unix)]
#[test]
fn a_judged_page_is_refused_once_its_name_leads_elsewhere() {
    let tree = Tree::new("judged", false);
    let notes = tree.0.join("notes").canonicalize().unwrap();
    let b = Url::from_file_path(notes.join("b.md")).unwrap().to_string();
    let served = |reach: Reach| {
        let serving = Serving::new(reach);
        let page = serving.reach().page().to_string();
        assert_eq!(serving.link(&page), Link::Here);
        serving.answer(&page)
    };
    let judged = || Reach::of(&b).unwrap().judged();
    assert!(!judged().moved());
    assert!(matches!(served(judged()), Answer::Page(p) if p.contains("<h1 id=\"b\">B</h1>")));
    std::fs::remove_file(notes.join("b.md")).unwrap();
    std::os::unix::fs::symlink("../secret.md", notes.join("b.md")).unwrap();
    assert!(judged().moved());
    match served(judged()) {
        Answer::Moved(page) => {
            has(&page, "This file was refused");
            lacks(&page, "secret");
        }
        other => panic!("not refused: {other:?}"),
    }
    assert!(!Reach::of(&b).unwrap().moved(), "a name the user gave may lead elsewhere");
    assert!(matches!(served(Reach::of(&b).unwrap()), Answer::Page(p) if p.contains("secret")));
}
```

Each link the page writes keeps its text, by the address it resolves to
from the page, once the page is served: a relative link, a web address
(written as a bare address too) and a wiki link. A refused link (a
`javascript:` one) is written as text, so it keeps none, and an address
the page doesn't link has none.

```rust
#[test]
fn a_served_page_keeps_its_links_texts() {
    let tree = Tree::new("link-texts", false);
    std::fs::write(
        tree.0.join("notes/a.md"),
        "[Notes *B*](b.md) and [`code`\nnext](sub/c.md) <https://example.com/x> [[sub/c|See C]] [no](javascript:x)\n",
    )
    .unwrap();
    let serving = Serving::new(tree.reach());
    let page = serving.reach().page().to_string();
    assert_eq!(serving.link_text(&tree.at("b.md")), "", "nothing before the page is served");
    serving.link(&page);
    assert!(matches!(serving.answer(&page), Answer::Page(_)));
    assert_eq!(serving.link_text(&tree.at("b.md")), "Notes B");
    assert_eq!(serving.link_text(&tree.at("sub/c.md")), "See C", "the last link to an address names it");
    assert_eq!(serving.link_text("https://example.com/x"), "https://example.com/x");
    assert_eq!(serving.link_text("javascript:x"), "");
    assert_eq!(serving.link_text(&tree.at("notes.txt")), "");
    let (_, links) = to_html_and_links("[`code`\nnext](sub/c.md)");
    assert_eq!(links, vec![("sub/c.md".to_string(), "code next".to_string())]);
}

#[test]
fn images_share_the_pages_budget() {
    let tree = Tree::new("serve-budget", false);
    let notes = tree.0.join("notes");
    std::fs::write(notes.join("big.png"), vec![0u8; 20 << 20]).unwrap();
    std::fs::write(notes.join("huge.png"), vec![0u8; MAX_IMAGE_BYTES as usize + 1]).unwrap();
    let serving = Serving::new(tree.reach());
    let page = serving.reach().page().to_string();
    let image = |name: &str| match serving.answer(&tree.at(name)) {
        Answer::Image(bytes, kind) => Ok((bytes.len(), kind)),
        Answer::Refused(why) => Err(why),
        Answer::Page(_) | Answer::Moved(_) => panic!("{name} served as the page"),
    };
    serving.link(&page);
    assert!(matches!(serving.answer(&page), Answer::Page(_)));
    assert_eq!(image("huge.png"), Err(Refusal::TooLarge));
    assert_eq!(image("big.png"), Ok((20 << 20, "image/png")));
    assert_eq!(image("%62ig.png"), Ok((20 << 20, "image/png")), "another spelling, the same file: it costs again");
    assert_eq!(image("bi%67.png"), Ok((20 << 20, "image/png")));
    assert_eq!(image("b%69g.png"), Err(Refusal::Budget), "64 MiB in all");
    assert_eq!(image("pic.png"), Ok((1, "image/png")), "a small one still fits");
    serving.link(&page);
    assert!(matches!(serving.answer(&page), Answer::Page(_)));
    assert_eq!(image("big.png"), Ok((20 << 20, "image/png")), "a reload renews the budget");
}
```

### From a local web page

A local page opens a `.md` wherever it is, from a link followed in the
page itself (D88 as changed, 2026-12-04): of its own folder, below it,
above it, or through a symbolic link that leads out of it, each as the
file it resolves to. One a frame or a script asks for, one that isn't
Markdown as named and as resolved, one that isn't a plain file (a link
to a device), one that isn't there, and any from a page that isn't
local, are refused.

```rust
#[test]
fn a_local_page_opens_markdown_from_anywhere_by_a_followed_link_only() {
    let tree = Tree::new("from-page", true);
    let file = |p: &str| Url::from_file_path(tree.0.join(p)).unwrap().to_string();
    let real = |p: &str| Url::from_file_path(tree.0.join(p).canonicalize().unwrap()).unwrap().to_string();
    let page = file("notes/page.html");
    let up = file("notes/sub/up.html");
    assert_eq!(opens_from(Some(&page), &file("notes/b.md"), true), Ok(real("notes/b.md")));
    assert_eq!(opens_from(Some(&page), &file("notes/sub/c.md"), true), Ok(real("notes/sub/c.md")));
    assert_eq!(opens_from(Some(&up), &file("notes/sub/c.md"), true), Ok(real("notes/sub/c.md")));
    assert_eq!(opens_from(Some(&up), &file("notes/b.md"), true), Ok(real("notes/b.md")), "above the page's folder");
    assert_eq!(opens_from(Some(&page), &file("secret.md"), true), Ok(real("secret.md")), "outside it");
    assert_eq!(opens_from(Some(&page), &file("notes/out.md"), true), Ok(real("secret.md")), "as the file a link leads to");
    std::os::unix::fs::symlink("/dev/zero", tree.0.join("notes/zero.md")).unwrap();
    for (from, to, followed, why) in [
        (Some(page.as_str()), file("notes/b.md"), false, Refusal::Frame),
        (Some(page.as_str()), file("secret.md"), false, Refusal::Frame),
        (Some(page.as_str()), file("notes/txt.md"), true, Refusal::NotMarkdown),
        (Some(page.as_str()), file("notes/zero.md"), true, Refusal::NotFound),
        (Some(page.as_str()), file("notes/missing.md"), true, Refusal::NotFound),
        (Some("https://example.com/"), file("notes/b.md"), true, Refusal::Outside),
        (None, file("notes/b.md"), true, Refusal::Outside),
    ] {
        assert_eq!(opens_from(from, &to, followed), Err(why), "{from:?} -> {to}");
    }
}
```

A local page's link to a table file is judged by the same rule, with the
grid's kind of file (`opens_from_as`, W6): a CSV of its folder, below it
or outside it opens, as the file it resolved to; a JSON file (whose
view a link doesn't choose: it is followed as text in the page's view,
and guessed only when a view is built for it), a `.md`, and a frame's or
script's ask are refused.

```rust
#[test]
fn a_local_page_opens_a_table_from_anywhere_by_a_followed_link_only() {
    let tree = Tree::new("table-from-page", false);
    for path in ["notes/t.csv", "notes/sub/t.parquet", "notes/t.json", "out.csv"] {
        std::fs::write(tree.0.join(path), "a\n1\n").unwrap();
    }
    let file = |p: &str| Url::from_file_path(tree.0.join(p)).unwrap().to_string();
    let real = |p: &str| Url::from_file_path(tree.0.join(p).canonicalize().unwrap()).unwrap().to_string();
    let page = file("notes/page.html");
    let table = crate::grid::opens_by_itself;
    assert_eq!(opens_from_as(Some(&page), &file("notes/t.csv"), true, table), Ok(real("notes/t.csv")));
    assert_eq!(opens_from_as(Some(&page), &file("notes/sub/t.parquet"), true, table), Ok(real("notes/sub/t.parquet")));
    assert_eq!(opens_from_as(Some(&page), &file("out.csv"), true, table), Ok(real("out.csv")), "outside the folder");
    for (to, followed, why) in [
        (file("notes/t.csv"), false, Refusal::Frame),
        (file("out.csv"), false, Refusal::Frame),
        (file("notes/t.json"), true, Refusal::NotMarkdown),
        (file("notes/b.md"), true, Refusal::NotMarkdown),
    ] {
        assert_eq!(opens_from_as(Some(&page), &to, followed, table), Err(why), "{to}");
    }
}
```

A local page's link opened behind to a file that isn't a viewer's is
judged by where both really are (`behind_file`, which macOS asks): a
file of the folder or below opens, as the file it resolves to; one whose
`%2F` spelling decodes to a path out of it doesn't, nor one through a
linked folder inside it that leads out, nor one that isn't there, nor a
folder (the page's own, `./` or `.`, whose read access would be the
folder above), nor any from a page that isn't local. A path that the
anchoring script can't decode (a bare `%`, `%ZZ`, bytes that aren't
UTF-8) is read here as the URL parser leaves it: a `%` that starts no
escape stays as it is, and a byte that isn't UTF-8 is taken as a byte.
Read so, these name no file in the folder (`NotFound`); a file of that
very name would be judged as any other.

```rust
#[cfg(unix)]
#[test]
fn a_file_opened_behind_must_really_be_a_file_of_the_folder() {
    let tree = Tree::new("in-folder", false);
    std::fs::create_dir_all(tree.0.join("x")).unwrap();
    std::fs::write(tree.0.join("x/evil.html"), "e").unwrap();
    std::fs::write(tree.0.join("notes/page.html"), "p").unwrap();
    std::fs::write(tree.0.join("notes/z.html"), "z").unwrap();
    std::os::unix::fs::symlink(tree.0.join("x"), tree.0.join("notes/l")).unwrap();
    let file = |p: &str| Url::from_file_path(tree.0.join(p)).unwrap().to_string();
    let real = |p: &str| Url::from_file_path(tree.0.join(p).canonicalize().unwrap()).unwrap().to_string();
    let page = file("notes/page.html");
    assert_eq!(behind_file(&page, &file("notes/z.html")), Ok(real("notes/z.html")));
    assert_eq!(behind_file(&page, &file("notes/sub/c.md")), Ok(real("notes/sub/c.md")));
    assert_eq!(behind_file(&page, &format!("{}/sub/../z.html", file("notes"))), Ok(real("notes/z.html")));
    let notes = format!("{}/", file("notes"));
    assert!(notes.ends_with("/notes/"), "{notes}");
    for (target, why) in [
        (format!("{notes}..%2Fx%2Fevil.html"), Refusal::Outside),
        (format!("{notes}sub/..%2F..%2Fx%2Fevil.html"), Refusal::Outside),
        (file("notes/l/evil.html"), Refusal::Outside),
        (file("x/evil.html"), Refusal::Outside),
        (file("notes/missing.html"), Refusal::NotFound),
        (notes.clone(), Refusal::NotMarkdown),
        (format!("{notes}."), Refusal::NotMarkdown),
        (file("notes/sub"), Refusal::NotMarkdown),
    ] {
        assert_eq!(behind_file(&page, &target), Err(why), "{target}");
    }
    assert_eq!(behind_file("https://example.com/", &file("notes/z.html")), Err(Refusal::Outside));
    for broken in ["z%ZZ.html", "z%.html", "z%FF.html", "%E2%82.html"] {
        assert_eq!(behind_file(&page, &format!("{notes}{broken}")), Err(Refusal::NotFound), "a path that doesn't decode: {broken}");
    }
}
```

A lane made from such a link is checked again as it loads
(`still_itself`): its file, unchanged, passes; swapped after it was
judged for a symbolic link (to a file out of the folder, or by a folder
of its path), it is refused as moved; gone, or now a folder, refused too.

```rust
#[cfg(unix)]
#[test]
fn a_file_lane_is_refused_if_its_name_leads_elsewhere_when_it_loads() {
    let tree = Tree::new("still-itself", false);
    std::fs::write(tree.0.join("notes/page.html"), "p").unwrap();
    std::fs::create_dir_all(tree.0.join("notes/d")).unwrap();
    for name in ["z.html", "y.html", "w.html", "d/v.html"] {
        std::fs::write(tree.0.join("notes").join(name), "f").unwrap();
    }
    std::fs::write(tree.0.join("evil.html"), "e").unwrap();
    let page = Url::from_file_path(tree.0.join("notes/page.html")).unwrap().to_string();
    let lane = |name: &str| behind_file(&page, Url::from_file_path(tree.0.join("notes").join(name)).unwrap().as_str()).unwrap();
    let (z, y, w, v) = (lane("z.html"), lane("y.html"), lane("w.html"), lane("d/v.html"));
    assert_eq!(still_itself(&z), Ok(()), "unchanged");
    std::fs::remove_file(tree.0.join("notes/y.html")).unwrap();
    std::os::unix::fs::symlink(tree.0.join("evil.html"), tree.0.join("notes/y.html")).unwrap();
    assert_eq!(still_itself(&y), Err(Refusal::Moved), "swapped for a link out of the folder");
    std::fs::rename(tree.0.join("notes/d"), tree.0.join("notes/d2")).unwrap();
    std::fs::create_dir_all(tree.0.join("elsewhere")).unwrap();
    std::fs::write(tree.0.join("elsewhere/v.html"), "e").unwrap();
    std::os::unix::fs::symlink(tree.0.join("elsewhere"), tree.0.join("notes/d")).unwrap();
    assert_eq!(still_itself(&v), Err(Refusal::Moved), "a folder of its path swapped for a link");
    std::fs::remove_file(tree.0.join("notes/w.html")).unwrap();
    assert_eq!(still_itself(&w), Err(Refusal::NotFound), "gone");
    std::fs::create_dir_all(tree.0.join("notes/w.html")).unwrap();
    assert_eq!(still_itself(&w), Err(Refusal::NotMarkdown), "a folder now");
}
```

The policy is the brief's: nothing but images from the folder's origin
and the web, inline styles, no form target, no base; no script source.

```rust
#[test]
fn the_policy_allows_images_and_our_styles_only() {
    assert_eq!(
        CSP,
        "default-src 'none'; img-src mako-md://local http: https:; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'"
    );
    lacks(CSP, "script-src");
}
```
