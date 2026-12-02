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
        "<a href=\"note\" data-wikilink=\"true\">note</a>",
        "<a href=\"other\" data-wikilink=\"true\">Shown</a>",
        "<span data-math-style=\"inline\">x^2</span>",
        "<span data-math-style=\"display\">y</span>",
        "<div data-math-style=\"display\">",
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

Front matter is not shown as Markdown: its lines are not a heading or a
paragraph.

```rust
#[test]
fn front_matter_is_not_shown_as_markdown() {
    let html = to_html(FIXTURE);
    lacks(&html, "title: Probe");
}
```

Raw HTML is not rendered: no tag from the file reaches the page, and the
text around an inline tag stays. A Mermaid block is code.

```rust
#[test]
fn raw_html_is_not_rendered_and_mermaid_is_code() {
    let html = to_html(FIXTURE);
    lacks(&html, "<script");
    lacks(&html, "<b ");
    lacks(&html, "onclick");
    has(&html, "raw");
    has(&html, " text</p>");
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

Two blocks nested with fences of the same length: the first closing fence
closes both (comrak checks the outer block first), so the inner block,
never closed by its own fence, and the second fence show as text, and
what follows is outside every block.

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
    assert_eq!(html, "<p>::: stray</p>\n<p>after</p>\n");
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

`lines` splits where comrak does, and `escape_openers` puts its backslash
before the first colon at or after the column, keeping each line's own
ending.

```rust
#[test]
fn lines_and_escapes_keep_the_text_as_it_was() {
    assert_eq!(lines("a\nb\r\nc\rd"), ["a", "b", "c", "d"]);
    assert_eq!(lines("a\n"), ["a", ""]);
    assert_eq!(escape_openers("x\r\n> :::a\r\ny", &[(2, 3)]), "x\r\n> \\:::a\r\ny");
    assert_eq!(escape_openers("x:\n:::", &[(1, 1), (2, 1)]), "x\\:\n\\:::");
    assert_eq!(escape_openers("abc", &[(1, 9)]), "abc");
}
```
