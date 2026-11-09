//! The tangler (D52): turns the literate Markdown sources under `src/` into
//! the Rust files the compiler reads. `build.rs` runs it on every build, the
//! equivalence checker (`examples/literate_check.rs`) runs it on the module
//! it checks, and `tests/tangle.rs` tests it; all three load this file with
//! `#[path]`. It stays plain Rust, since it is what turns Markdown into
//! Rust, and it uses only the standard library.
//!
//! Every error is a `String` of the form `<path>:<line>: <message>`, or
//! `<path>: <message>` when it is about a whole file rather than a line.
//!
//! # Which files
//!
//! Every `*.md` file under `src/` is a source. `src/a/b.md` is tangled to
//! `tangled/a/b.rs` at the package root. `tangled/` is git-ignored and
//! rewritten by every build; never edit it. A file named `b.tests.md` holds
//! the tests of `b.md` beside it and is tangled to `tangled/a/b.tests.rs`.
//! These are errors:
//!
//! - `b.md` beside `b.rs`: two sources for one module;
//! - `b.tests.md` without `b.md` (a `b.rs` does not count);
//! - `b.tests.tests.md`.
//!
//! Unconverted `.rs` files are left alone. A converted module is loaded by
//! pointing its declaration at the tangled file, for example in `src/lib.rs`:
//!
//! ```text
//! #[path = "../tangled/layout.rs"]
//! pub mod layout;
//! ```
//!
//! `#[path]` (rather than `include!`) makes the tangled file a real module
//! file, so inner attributes (`#![...]`) work as in a hand-written file. A
//! `mod x;` declaration inside it resolves relative to the tangled file's
//! place in `tangled/`, not in `src/`: in `tangled/platform/mod.rs`,
//! `mod linux;` loads `tangled/platform/linux.rs`. So a converted module's
//! file submodules must be converted too, or be declared with a `#[path]`
//! back into `src/`.
//!
//! Symbolic links are never followed. The source search skips them, a
//! `b.tests.md` that is a link or a directory (anything but a regular file)
//! is an error rather than a module silently without its tests, and a link
//! anywhere on the way to a file this would write is an error, so nothing
//! is ever written or deleted through one.
//!
//! # Which blocks
//!
//! Only fenced code blocks whose info string is exactly `rust`, opened with
//! three or more backticks or tildes at column 0, are tangled. Clearly other
//! info strings (`text`, `toml`, none) are prose. A fence is closed as
//! CommonMark closes it (up to three spaces, a run at least as long as the
//! opener's, then only spaces and tabs), so a fence shown inside a longer
//! fence stays prose, and every other line inside a fence is that block's
//! content.
//!
//! This is not a Markdown parser. Outside fences, layouts the project never
//! uses are refused rather than interpreted, so a mistake can neither hide
//! code nor change what is compiled. These are errors:
//!
//! - a fence (any info string) not at column 0: indented by spaces or tabs,
//!   or after a list marker (`-`, `*`, `+`, `1.`, `1)`);
//! - a fence (any info string) on a blockquote line (`>`);
//! - a fence typo, in any container or indentation: two backticks then a
//!   Rust-like info string (` ``rust `) with no later backtick on the line,
//!   or two tildes (`~~rust`, any case) with no later tilde. Inline code
//!   (` ``rust`` `) and strikethrough (`~~rust~~`) are fine;
//! - a non-blank line indented to column 4 or more. Indentation is measured
//!   once `>` markers (each with one optional following space) are
//!   stripped, and counts the spaces before a list marker plus those after
//!   it beyond the one it needs. So indented code blocks, list continuation
//!   paragraphs and over-indented items are all refused, whatever CommonMark
//!   would make of them; the tangler keeps no list state beyond this:
//!   - the one exception is a wrapped list item: a line directly after a
//!     list-item line, or after that item's earlier wraps, with no blank
//!     line between, whose indentation equals the item's text column (where
//!     its text begins after the marker and its spaces). A nested item at
//!     its parent's text column counts too, and this holds inside
//!     blockquotes;
//!   - a tab before text is an error; lines of only spaces and tabs are
//!     fine;
//! - a line beginning an HTML block: a `<` at the start of a line, after up
//!   to three spaces. HTML comments are included. A `<` later in a line is
//!   fine;
//! - an info string with `rs`, or a word starting with `rust`, in any case
//!   and any form other than exactly `rust` (words are runs of letters and
//!   digits): `Rust`, `rs`, `rust,ignore`, `rust ignore`, `rust-ignore`,
//!   `rust:ignore`, `{.rust}`, `{#x .rust}`, `text rust`, and `rust` with a
//!   space before or after. `trust` and `crust-notes` are prose;
//! - an info string holding `&` or `\`, which Markdown decodes as an
//!   entity or an escape (`&#114;ust` renders as `rust`);
//! - a fence line, opening or closing, with whitespace other than spaces
//!   and tabs after the run (U+00A0, form feed, U+3000, ...): CommonMark
//!   does not close a fence there, and Rust's `trim` would;
//! - any fence, `rust` or not, that is never closed;
//! - a bare CR line ending. CRLF works like LF, and a leading UTF-8 byte
//!   order mark is dropped.
//!
//! Blocks are joined in order; there are no named chunks.
//!
//! # No documentation or `cfg_attr` in code
//!
//! The prose is the documentation, so the code of a module and of its tests
//! file may hold no doc comment (`///`, `//!`, `/**`, `/*!`; `////` and
//! `/***` are plain comments) and no `#[doc ...]` or `#![doc ...]`
//! attribute. Plain comments are fine. Neither may carry a `cfg_attr`,
//! inner or outer, which could add any attribute (a doc, a test, a path)
//! out of sight of these checks.
//!
//! # Tests only in `.tests.md`
//!
//! A module's own code may not:
//!
//! - declare `mod tests` (with any visibility, inline or as `mod tests;`);
//! - carry an attribute whose path ends in `test` (`#[test]`,
//!   `#[core::prelude::v1::test]`);
//! - carry a `#[cfg(...)]` whose predicate mentions `test` or `doctest`
//!   in any way (`not(test)` included) on anything but a `use` item, or a
//!   `#![cfg(...)]` mentioning either;
//! - use `cfg!`, with any delimiter, with a predicate mentioning either;
//! - carry a `#[path = ...]`, or use `include!`, `include_str!` or
//!   `include_bytes!`, with anything but exactly one string literal (no
//!   `concat!`, `env!`, constant or second argument), or with one that
//!   holds `tests` in any case or a `\` (an escape could spell `tests`);
//!   `../tangled/testlog.rs` is fine.
//!
//! Tests belong in the `.tests.md` file, whose module the tangler declares.
//! A `cfg` that does not name `test` (a platform, or
//! `feature = "test-hooks"`) is allowed. Comments and string literals are
//! not searched for any of these, except the strings of `#[path]` and the
//! `include!` family.
//!
//! These checks are lexical, so they have known limits. They do not see:
//!
//! - an attribute built by a macro (`#[$m]` inside `macro_rules!`);
//! - `test` or `cfg` renamed through `use`
//!   (`use core::prelude::v1::test as t; #[t]`, or `use core::cfg as c;
//!   c!(test)`);
//! - tests in a file whose path does not say `tests`, reached by an
//!   ordinary `#[path]` or `include!` (`#[path = "helpers.rs"]`). Such a
//!   file is hand-written Rust outside these rules, which review must
//!   catch.
//!
//! # Lines and markers
//!
//! Line N of the tangled file is line N of the Markdown: code lines are
//! copied unchanged (line endings become LF), and every other line becomes
//! empty, except that a `rust` fence's opening line becomes a marker comment
//! naming its file and line (`// md: src/layout.md:40`). So a compiler error
//! at `tangled/layout.rs:41:5` is at `src/layout.md:41:5`. If line 1 is
//! prose, it becomes a comment saying the file is generated.
//!
//! # Tests
//!
//! When `b.tests.md` exists, one line is appended to `b.rs` after the last
//! Markdown line, below a marker naming the tests file:
//!
//! ```text
//! #[cfg(test)] #[path = "b.tests.rs"] mod tests;
//! ```
//!
//! The tests file is the body of that module: it starts with its own
//! `use super::*;` and does not repeat the `mod tests` wrapper. The
//! `#[cfg(test)]` is added here, never in the Markdown, so tests can't reach
//! the product.

use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

const SRC: &str = "src";
const OUT: &str = "tangled";

// ---------------------------------------------------------------------------
// One file.
// ---------------------------------------------------------------------------

/// Tangles one Markdown module and, when `tests_text` is given, its tests
/// file (named `<stem>.tests.md` beside `md_path`). Returns the module's
/// Rust, with the tests declaration appended when there are tests, and the
/// tests' Rust.
pub fn tangle_file(md_path: &Path, md_text: &str, tests_text: Option<&str>) -> Result<(String, Option<String>), String> {
    let name = slash(md_path);
    let stem = md_path
        .file_name()
        .and_then(|n| n.to_str())
        .and_then(|n| n.strip_suffix(".md"))
        .ok_or_else(|| format!("{name}: not a UTF-8 .md file name"))?;

    let mut module = tangle_text(&name, md_text)?;
    let toks = lex(&module);
    check_all_code(&name, &toks)?;
    check_no_tests(&name, &toks)?;

    let tests = match tests_text {
        None => None,
        Some(text) => {
            let tests_path = md_path.with_file_name(format!("{stem}.tests.md"));
            let tests_name = slash(&tests_path);
            let tests = tangle_text(&tests_name, text)?;
            check_all_code(&tests_name, &lex(&tests))?;
            module.push_str(&format!("// md: {tests_name}\n"));
            module.push_str(&format!("#[cfg(test)] #[path = \"{stem}.tests.rs\"] mod tests;\n"));
            Some(tests)
        }
    };
    Ok((module, tests))
}

/// What a fenced line opens.
#[derive(Clone, Copy, PartialEq)]
enum Kind {
    Code,
    Prose,
}

/// An open fence: its character, run length, kind and line.
struct Open {
    ch: char,
    len: usize,
    kind: Kind,
    line: usize,
}

/// Tangles one Markdown text, named `name` in errors and markers.
fn tangle_text(name: &str, text: &str) -> Result<String, String> {
    let text = text.strip_prefix('\u{feff}').unwrap_or(text);
    if let Some(at) = text.char_indices().find(|&(i, c)| c == '\r' && !text[i + 1..].starts_with('\n')).map(|(i, _)| i) {
        let line = text[..at].matches('\n').count() + 1;
        return Err(format!("{name}:{line}: bare CR line ending; use LF or CRLF"));
    }

    let mut out = String::new();
    let mut open: Option<Open> = None;
    // The list item the previous line belongs to, if any, as its blockquote
    // depth and text column, for the wrapped-item exception to the
    // indentation rule.
    let mut item: Option<(usize, usize)> = None;

    for (i, raw) in text.split_terminator('\n').enumerate() {
        let n = i + 1;
        let line = raw.strip_suffix('\r').unwrap_or(raw);
        let err = |message: &str| Err(format!("{name}:{n}: {message}"));

        if let Some(f) = &open {
            match closes(line, f) {
                Close::Yes => {
                    open = None;
                    item = None;
                }
                Close::Odd => return err("a closing fence followed by whitespace other than spaces and tabs; end the line after the fence"),
                Close::No if f.kind == Kind::Code => out.push_str(line),
                Close::No => {}
            }
        } else if let Some((ch, len, info)) = fence(line) {
            if info.contains(|c: char| c.is_whitespace() && c != ' ' && c != '\t') {
                return err("a fence line with whitespace other than spaces and tabs; use plain spaces");
            }
            if info.contains(['&', '\\']) {
                return err(&format!("info string {info:?} holds `&` or `\\`, which Markdown decodes (an entity or an escape); write the info string plainly"));
            }
            let kind = match classify(info) {
                Info::Rust => Kind::Code,
                Info::NearMiss => {
                    return err(&format!("info string {info:?} looks like Rust but is not exactly `rust`; write `rust`, or a non-Rust info string such as `text`"))
                }
                Info::Other => Kind::Prose,
            };
            if kind == Kind::Code {
                out.push_str(&format!("// md: {name}:{n}"));
            } else if n == 1 {
                out.push_str(&header(name));
            }
            open = Some(Open { ch, len, kind, line: n });
        } else {
            let (quoted, inner) = strip_containers(line);
            if fence(inner).is_some() {
                if quoted {
                    return err("a fence on a blockquote line is not used in this project; start the fence at column 0, outside the quote");
                }
                return err("a fence not at column 0 (indented, or in a list item) is not used in this project; start it at column 0");
            }
            if fence_typo(inner) {
                return err("two backticks or tildes then a Rust-like info string: a fence needs three; write ```rust at column 0");
            }
            if line.len() - line.trim_start_matches(' ').len() <= 3 && line.trim_start_matches(' ').starts_with('<') {
                return err("a line starting with `<` begins an HTML block (comments included), which this project does not use; reword it, or put it in a ```text fence");
            }
            indentation(line, &mut item).map_err(|message| format!("{name}:{n}: {message}"))?;
            if n == 1 {
                out.push_str(&header(name));
            }
        }
        out.push('\n');
    }
    if let Some(f) = open {
        let what = if f.kind == Kind::Code { "```rust fence" } else { "fence" };
        return Err(format!("{name}:{}: {what} is never closed", f.line));
    }
    Ok(out)
}

fn header(name: &str) -> String {
    format!("// Generated from {name} by tangle/tangle.rs. Edit the Markdown, not this file.")
}

/// `line` with indentation, blockquote markers and list markers set aside,
/// and whether a blockquote marker was among them.
fn strip_containers(line: &str) -> (bool, &str) {
    let mut rest = line;
    let mut quoted = false;
    loop {
        let t = rest.trim_start();
        if let Some(t) = t.strip_prefix('>') {
            quoted = true;
            rest = t;
        } else if let Some(t) = strip_list_marker(t) {
            rest = t;
        } else {
            return (quoted, t);
        }
    }
}

/// Whether `s` (a line with its containers set aside) is a fence typo:
/// exactly two backticks or tildes, then a Rust-like info string with no
/// further backtick or tilde on the line.
fn fence_typo(s: &str) -> bool {
    ['`', '~'].into_iter().any(|ch| {
        let two: String = [ch, ch].iter().collect();
        match s.strip_prefix(two.as_str()) {
            Some(rest) => !rest.contains(ch) && !matches!(classify(rest), Info::Other),
            None => false,
        }
    })
}

/// Holds a line outside fences to the indentation rule: once `>` markers
/// (each with one optional following space) are stripped, its leading
/// spaces, plus those after a list marker beyond the one it needs, must
/// reach no further than column 3, and hold no tab. The exception is a line
/// right after a list item (or its earlier wraps) whose indentation is that
/// item's text column: a wrap, or a nested item. `item` carries that item
/// from line to line as its blockquote depth and text column.
fn indentation(line: &str, item: &mut Option<(usize, usize)>) -> Result<(), &'static str> {
    const TAB: &str = "a tab before text outside a fence is not used in this project; indent with spaces";
    const DEEP: &str = "a line indented four or more columns outside a fence (an indented code block, or a list continuation) is not used in this project; use a fence, or indent less";
    let mut rest = line;
    let mut depth = 0;
    loop {
        let t = rest.trim_start_matches([' ', '\t']);
        let ws = &rest[..rest.len() - t.len()];
        match t.strip_prefix('>') {
            Some(after) if ws.len() < 4 && !ws.contains('\t') => {
                rest = after.strip_prefix(' ').unwrap_or(after);
                depth += 1;
            }
            _ => break,
        }
    }
    let text = rest.trim_start_matches([' ', '\t']);
    if text.is_empty() {
        *item = None;
        return Ok(());
    }
    let lead = &rest[..rest.len() - text.len()];
    if lead.contains('\t') {
        return Err(TAB);
    }
    let col = lead.len();
    let wraps = *item == Some((depth, col));
    match strip_list_marker(text) {
        Some(after) => {
            let body = after.trim_start_matches([' ', '\t']);
            let gap = &after[..after.len() - body.len()];
            if gap.contains('\t') {
                return Err(TAB);
            }
            let extra = gap.len() - 1;
            if extra >= 4 || (!wraps && col + extra >= 4) {
                return Err(DEEP);
            }
            *item = Some((depth, col + (text.len() - after.len()) + gap.len()));
        }
        None => {
            if !wraps {
                if col >= 4 {
                    return Err(DEEP);
                }
                *item = None;
            }
        }
    }
    Ok(())
}

/// `s` after a list marker (`-`, `*`, `+`, or up to nine digits and `.` or
/// `)`) that is followed by whitespace, or `None` if `s` starts with none.
fn strip_list_marker(s: &str) -> Option<&str> {
    let digits = s.len() - s.trim_start_matches(|c: char| c.is_ascii_digit()).len();
    let marker = if s.starts_with(['-', '*', '+']) {
        1
    } else if (1..=9).contains(&digits) && s[digits..].starts_with(['.', ')']) {
        digits + 1
    } else {
        return None;
    };
    let rest = &s[marker..];
    rest.starts_with(char::is_whitespace).then_some(rest)
}

/// A fence opener at the start of `s`: three or more backticks or tildes,
/// then the info string. Returns the character, the run length and the
/// info string exactly as written (untrimmed).
fn fence(s: &str) -> Option<(char, usize, &str)> {
    let ch = s.chars().next()?;
    if ch != '`' && ch != '~' {
        return None;
    }
    let len = s.len() - s.trim_start_matches(ch).len();
    if len < 3 {
        return None;
    }
    let info = &s[len..];
    if ch == '`' && info.contains('`') {
        return None;
    }
    Some((ch, len, info))
}

enum Info {
    Rust,
    NearMiss,
    Other,
}

/// `rust`, exactly, is Rust. An info string with any other word (a run of
/// letters and digits) that is `rs` or starts with `rust`, in any case, is a
/// near miss; everything else is prose.
fn classify(info: &str) -> Info {
    if info == "rust" {
        return Info::Rust;
    }
    let lower = info.to_ascii_lowercase();
    if lower.split(|c: char| !c.is_ascii_alphanumeric()).any(|w| w == "rs" || w.starts_with("rust")) {
        Info::NearMiss
    } else {
        Info::Other
    }
}

/// What a line inside an open fence does to it.
enum Close {
    /// It closes the fence.
    Yes,
    /// It would close the fence but for whitespace other than spaces and
    /// tabs after the run, which CommonMark does not allow and `str::trim`
    /// would: refused rather than guessed at.
    Odd,
    /// It is content.
    No,
}

/// Whether `line` closes the fence `f`: up to three spaces, a run of at
/// least the opener's length, then only spaces and tabs.
fn closes(line: &str, f: &Open) -> Close {
    let indent = line.len() - line.trim_start_matches(' ').len();
    if indent > 3 {
        return Close::No;
    }
    let rest = &line[indent..];
    let run = rest.len() - rest.trim_start_matches(f.ch).len();
    let tail = &rest[run..];
    if run < f.len || !tail.chars().all(char::is_whitespace) {
        Close::No
    } else if tail.chars().all(|c| c == ' ' || c == '\t') {
        Close::Yes
    } else {
        Close::Odd
    }
}

// ---------------------------------------------------------------------------
// Checks on the code: no docs or cfg_attr anywhere, tests only in .tests.md.
// ---------------------------------------------------------------------------

#[derive(Debug, PartialEq)]
enum Tok {
    Ident(String),
    Punct(char),
    /// A doc comment: `///`, `//!`, `/**` or `/*!`.
    Doc,
    /// A string literal (plain or raw), with its text as written.
    Str(String),
    Other,
}

type Toks = [(Tok, usize)];

fn is_ident(toks: &Toks, i: usize, s: &str) -> bool {
    matches!(toks.get(i), Some((Tok::Ident(x), _)) if x == s)
}

fn is_punct(toks: &Toks, i: usize, c: char) -> bool {
    matches!(toks.get(i), Some((Tok::Punct(x), _)) if *x == c)
}

/// The tokens inside the brackets opened at `open`.
fn inside(toks: &Toks, open: usize) -> &Toks {
    &toks[(open + 1).min(toks.len())..matching(toks, open).min(toks.len())]
}

/// Whether the brackets opened at `open` hold the identifier `test` or
/// `doctest`.
fn mentions_test(toks: &Toks, open: usize) -> bool {
    inside(toks, open).iter().any(|(t, _)| matches!(t, Tok::Ident(x) if x == "test" || x == "doctest"))
}

/// Whether a string literal, as written, could name a tests file: it
/// holds `tests` in any case, or a backslash (an escape the compiler
/// decodes, or a Windows separator).
fn names_tests(s: &str) -> bool {
    s.to_ascii_lowercase().contains("tests") || s.contains('\\')
}

/// Whether token `i` opens a bracket of any kind.
fn is_open(toks: &Toks, i: usize) -> bool {
    is_punct(toks, i, '(') || is_punct(toks, i, '[') || is_punct(toks, i, '{')
}

/// Refuses, in any code (module or tests): doc comments, `#[doc]` /
/// `#![doc]` attributes, and `cfg_attr`.
fn check_all_code(name: &str, toks: &Toks) -> Result<(), String> {
    for i in 0..toks.len() {
        let line = toks[i].1;
        if toks[i].0 == Tok::Doc {
            return Err(format!("{name}:{line}: a doc comment in code; write the documentation as prose around the block, or use a plain `//` comment"));
        }
        let open = i + 1 + is_punct(toks, i + 1, '!') as usize;
        if is_punct(toks, i, '#') && is_punct(toks, open, '[') && is_ident(toks, open + 1, "doc") {
            return Err(format!("{name}:{line}: a `doc` attribute in code; write the documentation as prose around the block"));
        }
        if is_punct(toks, i, '#') && is_punct(toks, open, '[') && is_ident(toks, open + 1, "cfg_attr") {
            return Err(format!("{name}:{line}: `cfg_attr` is not used in this project's code; write the attribute plainly"));
        }
    }
    Ok(())
}

/// Refuses test code in a module's own code: `mod tests`, an attribute
/// whose path ends in `test`, a `cfg` attribute whose predicate mentions
/// `test` or `doctest` on anything but a `use`, a `cfg!` mentioning either,
/// and a `#[path]` or an `include!`-family macro whose argument is not one
/// string literal, or is one that could name tests.
fn check_no_tests(name: &str, toks: &Toks) -> Result<(), String> {
    let ident = |i: usize, s: &str| is_ident(toks, i, s);
    let punct = |i: usize, c: char| is_punct(toks, i, c);

    for i in 0..toks.len() {
        let line = toks[i].1;
        let err = |message: &str| Err(format!("{name}:{line}: {message}"));
        if ident(i, "mod") && ident(i + 1, "tests") {
            return err("`mod tests` belongs in the .tests.md file, which the tangler declares");
        }
        if ident(i, "cfg") && punct(i + 1, '!') && is_open(toks, i + 2) && mentions_test(toks, i + 2) {
            return err("`cfg!` mentioning `test` or `doctest` in a module; test code belongs in the .tests.md file");
        }
        if ["include", "include_str", "include_bytes"].iter().any(|m| ident(i, m)) && punct(i + 1, '!') && is_open(toks, i + 2) {
            match inside(toks, i + 2) {
                [(Tok::Str(s), _)] if names_tests(s) => {
                    return err("an `include!`-family macro naming tests (or with a `\\` in its path) in a module; tests belong in the .tests.md file");
                }
                [(Tok::Str(_), _)] => {}
                _ => return err("an `include!`-family macro whose argument is not exactly one string literal, in a module; a computed path could name tests out of sight of this check"),
            }
        }
        if !punct(i, '#') {
            continue;
        }
        let inner = punct(i + 1, '!');
        let open = i + 1 + inner as usize;
        if !punct(open, '[') {
            continue;
        }
        // The attribute's path: `::`-separated identifiers, with an optional
        // leading `::`.
        let mut j = open + 1;
        if punct(j, ':') && punct(j + 1, ':') {
            j += 2;
        }
        let first = j;
        while matches!(toks.get(j), Some((Tok::Ident(_), _))) && punct(j + 1, ':') && punct(j + 2, ':') {
            j += 3;
        }
        if ident(j, "test") {
            return err("a test attribute belongs in the .tests.md file");
        }
        if j == first && ident(j, "path") {
            match toks.get(j + 2) {
                Some((Tok::Str(s), _)) if punct(j + 1, '=') && punct(j + 3, ']') => {
                    if names_tests(s) {
                        return err("a `#[path]` to a tests file (or with a `\\`) in a module; tests belong in the .tests.md file, which the tangler declares");
                    }
                }
                _ => return err("a `#[path]` whose value is not exactly one string literal, in a module; a computed path could name tests out of sight of this check"),
            }
        }
        // #[cfg(...)] or #![cfg(...)] mentioning `test` or `doctest` anywhere.
        if !(j == first && ident(j, "cfg") && punct(j + 1, '(') && mentions_test(toks, j + 1)) {
            continue;
        }
        if inner {
            return err("a `#![cfg(...)]` mentioning `test` or `doctest` in a module; test code belongs in the .tests.md file");
        }
        // Skip the rest of this attribute, any further attributes, and a visibility.
        let mut j = matching(toks, open) + 1;
        while punct(j, '#') && punct(j + 1, '[') {
            j = matching(toks, j + 1) + 1;
        }
        if ident(j, "pub") {
            j += 1;
            if punct(j, '(') {
                j = matching(toks, j) + 1;
            }
        }
        if !ident(j, "use") {
            return err("a `#[cfg(...)]` mentioning `test` or `doctest` on something other than a `use`; test code belongs in the .tests.md file");
        }
    }
    Ok(())
}

/// The index of the bracket that closes the one at `open` (or the end).
fn matching(toks: &Toks, open: usize) -> usize {
    let mut depth = 0usize;
    for (k, (t, _)) in toks.iter().enumerate().skip(open) {
        match t {
            Tok::Punct('(' | '[' | '{') => depth += 1,
            Tok::Punct(')' | ']' | '}') => {
                depth = depth.saturating_sub(1);
                if depth == 0 {
                    return k;
                }
            }
            _ => {}
        }
    }
    toks.len()
}

/// A rough Rust lexer: identifiers and punctuation with their lines.
/// Plain comments are dropped and doc comments become `Tok::Doc`. String
/// literals (plain and raw) become `Tok::Str` and other literals
/// (characters, numbers) `Tok::Other`, so no comment or literal is ever
/// taken for code.
fn lex(code: &str) -> Vec<(Tok, usize)> {
    let c: Vec<char> = code.chars().collect();
    let mut toks = Vec::new();
    let mut line = 1;
    let mut i = 0;
    // Advances over c[i], counting lines.
    macro_rules! bump {
        () => {{
            if c[i] == '\n' {
                line += 1;
            }
            i += 1;
        }};
    }
    while i < c.len() {
        let ch = c[i];
        let next = c.get(i + 1).copied();
        if ch.is_whitespace() {
            bump!();
        } else if ch == '/' && next == Some('/') {
            // `///` (not `////`) and `//!` are doc comments.
            let third = c.get(i + 2).copied();
            if third == Some('!') || (third == Some('/') && c.get(i + 3) != Some(&'/')) {
                toks.push((Tok::Doc, line));
            }
            while i < c.len() && c[i] != '\n' {
                i += 1;
            }
        } else if ch == '/' && next == Some('*') {
            // `/**` (not `/***` or `/**/`) and `/*!` are doc comments.
            let third = c.get(i + 2).copied();
            if third == Some('!') || (third == Some('*') && !matches!(c.get(i + 3), Some('*' | '/'))) {
                toks.push((Tok::Doc, line));
            }
            let mut depth = 0;
            while i < c.len() {
                if c[i] == '/' && c.get(i + 1) == Some(&'*') {
                    depth += 1;
                    i += 2;
                } else if c[i] == '*' && c.get(i + 1) == Some(&'/') {
                    depth -= 1;
                    i += 2;
                    if depth == 0 {
                        break;
                    }
                } else {
                    bump!();
                }
            }
        } else if ch == '"' {
            let at = line;
            bump!();
            let start = i;
            while i < c.len() && c[i] != '"' {
                if c[i] == '\\' {
                    bump!();
                }
                if i < c.len() {
                    bump!();
                }
            }
            let text: String = c[start..i.min(c.len())].iter().collect();
            i += 1;
            toks.push((Tok::Str(text), at));
        } else if let Some(hashes) = raw_string_start(&c, i) {
            let at = line;
            while c[i] != '"' {
                i += 1;
            }
            i += 1;
            let start = i;
            let close: Vec<char> = std::iter::once('"').chain(std::iter::repeat('#').take(hashes)).collect();
            while i < c.len() && !c[i..].starts_with(&close) {
                bump!();
            }
            let text: String = c[start..i.min(c.len())].iter().collect();
            i += close.len();
            toks.push((Tok::Str(text), at));
        } else if ch == '\'' {
            // A character literal, or a lifetime / label.
            if next == Some('\\') {
                // The quote, the backslash and the escaped character.
                i += 3;
                while i < c.len() && c[i] != '\'' {
                    i += 1;
                }
                i += 1;
                toks.push((Tok::Other, line));
            } else if c.get(i + 2) == Some(&'\'') {
                i += 3;
                toks.push((Tok::Other, line));
            } else {
                i += 1;
                while i < c.len() && (c[i].is_alphanumeric() || c[i] == '_') {
                    i += 1;
                }
                toks.push((Tok::Other, line));
            }
        } else if ch.is_ascii_digit() {
            while i < c.len() && (c[i].is_alphanumeric() || c[i] == '_') {
                i += 1;
            }
            toks.push((Tok::Other, line));
        } else if ch.is_alphanumeric() || ch == '_' {
            let start = i;
            while i < c.len() && (c[i].is_alphanumeric() || c[i] == '_') {
                i += 1;
            }
            // r#ident is the identifier `ident`.
            let start = if i - start == 1 && c[start] == 'r' && c.get(i) == Some(&'#') && c.get(i + 1).is_some_and(|x| x.is_alphabetic() || *x == '_') {
                i += 1;
                let s = i;
                while i < c.len() && (c[i].is_alphanumeric() || c[i] == '_') {
                    i += 1;
                }
                s
            } else {
                start
            };
            toks.push((Tok::Ident(c[start..i].iter().collect()), line));
        } else {
            toks.push((Tok::Punct(ch), line));
            i += 1;
        }
    }
    toks
}

/// If a raw string (`r"`, `r#"`, `br"`, `cr#"`, …) starts at `i`, the
/// number of `#`s it uses.
fn raw_string_start(c: &[char], i: usize) -> Option<usize> {
    if i > 0 && (c[i - 1].is_alphanumeric() || c[i - 1] == '_') {
        return None;
    }
    let mut j = i;
    if matches!(c.get(j), Some('b' | 'c')) {
        j += 1;
    }
    if c.get(j) != Some(&'r') {
        return None;
    }
    j += 1;
    let hashes = c[j..].iter().take_while(|&&x| x == '#').count();
    (c.get(j + hashes) == Some(&'"')).then_some(hashes)
}

// ---------------------------------------------------------------------------
// The tree.
// ---------------------------------------------------------------------------

/// Tangles every Markdown source under `<package_root>/src` into
/// `<package_root>/tangled`, rewriting only files whose content changed and
/// removing generated `.rs` files whose source is gone. Returns every file
/// it generated, as `package_root` joined with `tangled/…`. Nothing is
/// written unless every source tangles.
pub fn tangle_tree(package_root: &Path) -> Result<Vec<PathBuf>, String> {
    let src = package_root.join(SRC);
    if !is_real_dir(&src) {
        return Err(format!("{SRC}: not a directory (or a symbolic link, which is not followed)"));
    }
    let mut md = Vec::new();
    let mut rs = Vec::new();
    find_sources(package_root, Path::new(SRC), &mut md, &mut rs)?;
    md.sort();

    // Relative output path -> content.
    let mut outputs: BTreeMap<PathBuf, String> = BTreeMap::new();
    for rel in &md {
        let name = slash(rel);
        let file = name.rsplit('/').next().unwrap_or(&name);
        if file.ends_with(".tests.tests.md") {
            return Err(format!("{name}: a tests file of a tests file; name it <module>.tests.md"));
        }
        if let Some(module) = file.strip_suffix(".tests.md") {
            let parent = rel.with_file_name(format!("{module}.md"));
            if !md.contains(&parent) {
                return Err(format!("{name}: tests file without its module: {} not found", slash(&parent)));
            }
            continue;
        }
        let stem = file.strip_suffix(".md").expect("found as .md");
        let twin = rel.with_file_name(format!("{stem}.rs"));
        if rs.contains(&twin) {
            return Err(format!("{name}: {} exists too; a module has one source, so remove the stale one", slash(&twin)));
        }
        let tests_rel = rel.with_file_name(format!("{stem}.tests.md"));
        // The search skips links and descends into directories, so a tests
        // file that is either would otherwise leave the module silently
        // without its tests.
        if let Ok(m) = fs::symlink_metadata(package_root.join(&tests_rel)) {
            if !m.file_type().is_file() {
                let what = if m.file_type().is_symlink() { "a symbolic link" } else if m.is_dir() { "a directory" } else { "not a regular file" };
                return Err(format!("{}: is {what}; a tests file must be a regular file", slash(&tests_rel)));
            }
        }
        let text = read(package_root, rel)?;
        let tests = if md.contains(&tests_rel) { Some(read(package_root, &tests_rel)?) } else { None };
        let (module, tests_out) = tangle_file(rel, &text, tests.as_deref())?;

        let under = rel.strip_prefix(SRC).expect("under src");
        let out = Path::new(OUT).join(under).with_file_name(format!("{stem}.rs"));
        outputs.insert(out, module);
        if let Some(t) = tests_out {
            outputs.insert(Path::new(OUT).join(under).with_file_name(format!("{stem}.tests.rs")), t);
        }
    }

    let mut written = Vec::new();
    for (rel, content) in &outputs {
        write_if_changed(package_root, rel, content)?;
        written.push(package_root.join(rel));
    }
    remove_stale(package_root, Path::new(OUT), &outputs)?;
    Ok(written)
}

fn is_real_dir(path: &Path) -> bool {
    fs::symlink_metadata(path).is_ok_and(|m| m.is_dir())
}

/// Collects `.md` and `.rs` files under `root/dir`, as paths relative to
/// `root`. Symbolic links are skipped, never followed.
fn find_sources(root: &Path, dir: &Path, md: &mut Vec<PathBuf>, rs: &mut Vec<PathBuf>) -> Result<(), String> {
    let entries = fs::read_dir(root.join(dir)).map_err(|e| format!("{}: {e}", slash(dir)))?;
    for entry in entries {
        let entry = entry.map_err(|e| format!("{}: {e}", slash(dir)))?;
        let rel = dir.join(entry.file_name());
        let kind = entry.file_type().map_err(|e| format!("{}: {e}", slash(&rel)))?;
        if kind.is_symlink() {
            continue;
        } else if kind.is_dir() {
            find_sources(root, &rel, md, rs)?;
        } else if rel.extension().is_some_and(|e| e == "md") {
            md.push(rel);
        } else if rel.extension().is_some_and(|e| e == "rs") {
            rs.push(rel);
        }
    }
    Ok(())
}

fn read(root: &Path, rel: &Path) -> Result<String, String> {
    fs::read_to_string(root.join(rel)).map_err(|e| format!("{}: {e}", slash(rel)))
}

/// Refuses a path under `root` any of whose components (from the first) is
/// a symbolic link, so that nothing is written through one.
fn refuse_links(root: &Path, rel: &Path) -> Result<(), String> {
    let mut at = PathBuf::new();
    for part in rel.components() {
        at.push(part);
        if fs::symlink_metadata(root.join(&at)).is_ok_and(|m| m.file_type().is_symlink()) {
            return Err(format!("{}: is a symbolic link; the tangler does not write through links, so remove it", slash(&at)));
        }
    }
    Ok(())
}

fn write_if_changed(root: &Path, rel: &Path, content: &str) -> Result<(), String> {
    refuse_links(root, rel)?;
    let path = root.join(rel);
    if fs::read_to_string(&path).is_ok_and(|old| old == content) {
        return Ok(());
    }
    if let Some(dir) = rel.parent() {
        fs::create_dir_all(root.join(dir)).map_err(|e| format!("{}: {e}", slash(dir)))?;
        // create_dir_all may have raced a link into place; check again.
        refuse_links(root, rel)?;
    }
    fs::write(&path, content).map_err(|e| format!("{}: {e}", slash(rel)))
}

/// Removes regular `.rs` files under `root/dir` that this run did not
/// generate. Symbolic links are neither followed nor removed.
fn remove_stale(root: &Path, dir: &Path, keep: &BTreeMap<PathBuf, String>) -> Result<(), String> {
    if !is_real_dir(&root.join(dir)) {
        return Ok(());
    }
    let Ok(entries) = fs::read_dir(root.join(dir)) else { return Ok(()) };
    for entry in entries.flatten() {
        let rel = dir.join(entry.file_name());
        let Ok(kind) = entry.file_type() else { continue };
        if kind.is_symlink() {
            continue;
        } else if kind.is_dir() {
            remove_stale(root, &rel, keep)?;
        } else if kind.is_file() && rel.extension().is_some_and(|e| e == "rs") && !keep.contains_key(&rel) {
            fs::remove_file(root.join(&rel)).map_err(|e| format!("{}: {e}", slash(&rel)))?;
        }
    }
    Ok(())
}

fn slash(path: &Path) -> String {
    path.to_string_lossy().replace('\\', "/")
}
