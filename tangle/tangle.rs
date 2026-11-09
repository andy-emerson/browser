//! The tangler (D52): turns the literate Markdown sources under `src/` into
//! the Rust files the compiler reads. `build.rs` runs it on every build, the
//! equivalence checker (`examples/literate_check.rs`) runs it on the module
//! it checks, and `tests/tangle.rs` tests it; all three load this file with
//! `#[path]`. It uses only the standard library.
//!
//! Every error is a `String` of the form `<path>:<line>: <message>`, or
//! `<path>: <message>` when it is about a whole file.
//!
//! # Files
//!
//! Every `*.md` file under `src/` is a source: `src/a/b.md` is tangled to
//! `tangled/a/b.rs` (git-ignored, rewritten by every build). `b.tests.md`
//! holds the tests of `b.md` and is tangled to `tangled/a/b.tests.rs`; two
//! lines are appended to `b.rs`:
//!
//! ```text
//! // md: src/a/b.tests.md
//! #[cfg(test)] #[path = "b.tests.rs"] mod tests;
//! ```
//!
//! so the tests file is the body of that module and can't reach the
//! product. Errors: `b.md` beside `b.rs`; `b.tests.md` without `b.md`;
//! `b.tests.tests.md`; a `b.tests.md` that is a symbolic link, a directory
//! or anything but a regular file. Unconverted `.rs` files are left alone.
//! Symbolic links are never followed, and nothing is written or deleted
//! through one.
//!
//! # Blocks and lines
//!
//! A fenced code block opened at column 0 (three or more backticks or
//! tildes) with the info string exactly `rust` is code; every other fence
//! is prose. A fence closes as in CommonMark. Line N of the output is line
//! N of the Markdown: code lines are copied (line endings become LF), a
//! `rust` fence's opening line becomes `// md: <path>:<line>`, line 1 if
//! prose becomes a generated-file header, and every other line is empty.
//! Errors: a fence never closed; a bare CR (CRLF works; a leading byte
//! order mark is dropped); a near-miss info string, one other than exactly
//! `rust` with a word that is `rs` or starts with `rust` in any case
//! (`Rust`, `rust,ignore`, `{.rust}`, ` rust`), or holding `&` or `\`.
//!
//! # Code
//!
//! In any code: no doc comment (`///`, `//!`, `/**`, `/*!`), no `#[doc]` or
//! `#![doc]`, and no `cfg_attr`, which could add either out of sight. In a
//! module's own code, nothing meant only for tests: no `mod tests`; no
//! attribute whose path ends in `test`; no `cfg` attribute or `cfg!`
//! mentioning `test` or `doctest`, except a `#[cfg(...)]` on a `use`; no
//! `#[path]` or `include!`-family macro unless its argument is one string
//! literal that holds neither `tests` (any case) nor `\`. Comments and other
//! strings are not searched.
//!
//! # What checks this, and its limits
//!
//! Layout is not checked here: `tests/commonmark_agreement.rs` checks every
//! real source against pulldown-cmark (CommonMark and GFM), that what it
//! shows as Rust is exactly what is tangled, and that there is no HTML. The
//! rules guard against honest mistakes. Known limits, left to review:
//! deliberate evasion, attributes built by macros (`#[$m]`), renames through
//! `use` (`use core::prelude::v1::test as t;`), and tests in a file whose
//! name does not say `tests`.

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

/// An open fence: its character, run length, whether it is `rust`, and its
/// line.
struct Open {
    ch: char,
    len: usize,
    code: bool,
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
    for (i, raw) in text.split_terminator('\n').enumerate() {
        let n = i + 1;
        let line = raw.strip_suffix('\r').unwrap_or(raw);
        if let Some(f) = &open {
            if closes(line, f) {
                open = None;
            } else if f.code {
                out.push_str(line);
            }
        } else if let Some((ch, len, info)) = fence(line) {
            let code = info == "rust";
            if !code && (rust_like(info) || info.contains(['&', '\\'])) {
                return Err(format!(
                    "{name}:{n}: info string {info:?} looks like Rust (or holds `&` or `\\`, which Markdown decodes) but is not exactly `rust`; write `rust`, or a non-Rust info string such as `text`"
                ));
            }
            if code {
                out.push_str(&format!("// md: {name}:{n}"));
            } else if n == 1 {
                out.push_str(&header(name));
            }
            open = Some(Open { ch, len, code, line: n });
        } else if n == 1 {
            out.push_str(&header(name));
        }
        out.push('\n');
    }
    if let Some(f) = open {
        let what = if f.code { "```rust fence" } else { "fence" };
        return Err(format!("{name}:{}: {what} is never closed", f.line));
    }
    Ok(out)
}

fn header(name: &str) -> String {
    format!("// Generated from {name} by tangle/tangle.rs. Edit the Markdown, not this file.")
}

/// A fence opener at column 0: three or more backticks or tildes, then the
/// info string. Returns the character, the run length and the info string
/// as written.
fn fence(line: &str) -> Option<(char, usize, &str)> {
    let ch = line.chars().next().filter(|c| *c == '`' || *c == '~')?;
    let len = line.len() - line.trim_start_matches(ch).len();
    let info = &line[len..];
    (len >= 3 && !(ch == '`' && info.contains('`'))).then_some((ch, len, info))
}

/// Whether an info string has a word (a run of ASCII letters and digits)
/// that is `rs` or starts with `rust`, in any case.
fn rust_like(info: &str) -> bool {
    info.to_ascii_lowercase().split(|c: char| !c.is_ascii_alphanumeric()).any(|w| w == "rs" || w.starts_with("rust"))
}

/// Whether `line` closes the fence `f`, as in CommonMark: up to three
/// spaces, a run of at least the opener's length, then only spaces or tabs.
fn closes(line: &str, f: &Open) -> bool {
    let rest = line.trim_start_matches(' ');
    let run = rest.len() - rest.trim_start_matches(f.ch).len();
    line.len() - rest.len() <= 3 && run >= f.len && rest[run..].trim_matches([' ', '\t']).is_empty()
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
