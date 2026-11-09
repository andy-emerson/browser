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
//! Symbolic links are never followed. The source search skips them, and a
//! link anywhere on the way to a file this would write is an error, so
//! nothing is ever written or deleted through one.
//!
//! # Which blocks
//!
//! Only fenced code blocks whose info string is exactly `rust`, opened with
//! three or more backticks or tildes at column 0, are tangled. Clearly other
//! info strings (`text`, `toml`, none) are prose. Fences are matched as
//! CommonMark matches them, so a fence shown inside a longer fence stays
//! prose. Because a block the reader takes for code must never be silently
//! left out, these are errors:
//!
//! - a near-miss info string, in any case: `Rust`, `rs`, `rust,ignore`,
//!   `rust ignore`, `rust,no_run`, `{.rust}` (any whose first word is
//!   `rust` or `rs` and that is not exactly `rust`);
//! - a `rust` fence indented by spaces or tabs, or inside a blockquote;
//! - a `rust` fence inside an HTML comment (`<!--` at the start of a line,
//!   up to the line holding `-->`);
//! - any fence, `rust` or not, that is never closed;
//! - a bare CR line ending. CRLF works like LF, and a leading UTF-8 byte
//!   order mark is dropped.
//!
//! Blocks are joined in order; there are no named chunks.
//!
//! # Tests only in `.tests.md`
//!
//! A module's own blocks may not declare `mod tests` (with any visibility,
//! inline or as `mod tests;`) or put a `#[cfg(test)]` on any `mod`, nor
//! carry `#![cfg(test)]`. Tests belong in the `.tests.md` file, whose module
//! the tangler declares. `#[cfg(test)]` on anything else (a `use`, say) is
//! allowed. Comments and string literals are not searched.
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
    check_no_tests(&name, &module)?;

    let tests = match tests_text {
        None => None,
        Some(text) => {
            let tests_path = md_path.with_file_name(format!("{stem}.tests.md"));
            let tests_name = slash(&tests_path);
            let tests = tangle_text(&tests_name, text)?;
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

/// An open fence: its character, run length, blockquote depth, kind and line.
struct Open {
    ch: char,
    len: usize,
    depth: usize,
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
    let mut comment: Option<usize> = None;

    for (i, raw) in text.split_terminator('\n').enumerate() {
        let n = i + 1;
        let line = raw.strip_suffix('\r').unwrap_or(raw);
        let err = |message: &str| Err(format!("{name}:{n}: {message}"));

        if let Some(f) = &open {
            if closes(line, f) {
                open = None;
            } else if f.kind == Kind::Code {
                out.push_str(line);
            }
        } else if comment.is_some() {
            if looks_like_rust_fence(line) {
                return err("a ```rust fence inside an HTML comment is not tangled; move it out of the comment");
            }
            if line.contains("-->") {
                comment = None;
            }
        } else {
            let (depth, rest) = strip_quotes(line);
            let indent = rest.len() - rest.trim_start_matches(' ').len();
            let opener = if rest.starts_with(|c: char| c.is_whitespace() && c != ' ') || indent > 3 {
                None
            } else {
                fence(&rest[indent..])
            };
            match opener {
                Some((ch, len, info)) => {
                    let kind = match classify(info) {
                        Info::Rust if depth > 0 => return err("a ```rust fence in a blockquote is not tangled; start it at column 0"),
                        Info::Rust if indent > 0 => return err("an indented ```rust fence is not tangled; start it at column 0"),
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
                    open = Some(Open { ch, len, depth, kind, line: n });
                }
                None => {
                    if looks_like_rust_fence(line) {
                        return err("an indented ```rust fence is not tangled; start it at column 0");
                    }
                    let rest = rest.trim_start_matches(' ');
                    if indent <= 3 && rest.starts_with("<!--") && !rest[4..].contains("-->") {
                        comment = Some(n);
                    }
                    if n == 1 {
                        out.push_str(&header(name));
                    }
                }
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

/// Strips blockquote markers (`>`, each after up to three spaces and with
/// one optional space after it). Returns how many, and the rest.
fn strip_quotes(line: &str) -> (usize, &str) {
    let mut rest = line;
    let mut depth = 0;
    loop {
        let t = rest.trim_start_matches(' ');
        if rest.len() - t.len() > 3 || !t.starts_with('>') {
            return (depth, rest);
        }
        rest = &t[1..];
        rest = rest.strip_prefix(' ').unwrap_or(rest);
        depth += 1;
    }
}

/// A fence opener at the start of `s`: three or more backticks or tildes,
/// then the info string. Returns the character, the run length and the
/// trimmed info string.
fn fence(s: &str) -> Option<(char, usize, &str)> {
    let ch = s.chars().next()?;
    if ch != '`' && ch != '~' {
        return None;
    }
    let len = s.len() - s.trim_start_matches(ch).len();
    if len < 3 {
        return None;
    }
    let info = s[len..].trim();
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

fn classify(info: &str) -> Info {
    if info == "rust" {
        return Info::Rust;
    }
    let lower = info.to_ascii_lowercase();
    let first = lower
        .trim_start_matches(['{', '.'])
        .split(|c: char| c.is_whitespace() || matches!(c, ',' | ';' | '{' | '}'))
        .next()
        .unwrap_or("");
    if first == "rust" || first == "rs" {
        Info::NearMiss
    } else {
        Info::Other
    }
}

/// Whether `line`, once any indentation and blockquote markers are set
/// aside, opens a fence whose info string is `rust` or a near miss.
fn looks_like_rust_fence(line: &str) -> bool {
    let rest = line.trim_start_matches(|c: char| c.is_whitespace() || c == '>');
    matches!(fence(rest), Some((_, _, info)) if !matches!(classify(info), Info::Other))
}

/// Whether `line` closes the fence `f`: the same blockquote depth, up to
/// three spaces, a run of at least the opener's length, then only spaces.
fn closes(line: &str, f: &Open) -> bool {
    let (depth, rest) = strip_quotes(line);
    if depth != f.depth {
        return false;
    }
    let indent = rest.len() - rest.trim_start_matches(' ').len();
    if indent > 3 {
        return false;
    }
    let rest = &rest[indent..];
    let run = rest.len() - rest.trim_start_matches(f.ch).len();
    run >= f.len && rest[run..].trim().is_empty()
}

// ---------------------------------------------------------------------------
// Tests only in .tests.md.
// ---------------------------------------------------------------------------

#[derive(Debug, PartialEq)]
enum Tok {
    Ident(String),
    Punct(char),
    Other,
}

/// Refuses `mod tests` and `#[cfg(test)]` on a `mod` in a module's code.
fn check_no_tests(name: &str, code: &str) -> Result<(), String> {
    let toks = lex(code);
    let ident = |i: usize, s: &str| matches!(toks.get(i), Some((Tok::Ident(x), _)) if x == s);
    let punct = |i: usize, c: char| matches!(toks.get(i), Some((Tok::Punct(x), _)) if *x == c);

    for i in 0..toks.len() {
        let line = toks[i].1;
        if ident(i, "mod") && ident(i + 1, "tests") {
            return Err(format!("{name}:{line}: `mod tests` belongs in the .tests.md file, which the tangler declares"));
        }
        // #[cfg(...)] or #![cfg(...)] mentioning `test` and not `not`.
        if !punct(i, '#') {
            continue;
        }
        let inner = punct(i + 1, '!');
        let open = i + 1 + inner as usize;
        if !(punct(open, '[') && ident(open + 1, "cfg") && punct(open + 2, '(')) {
            continue;
        }
        let close = matching(&toks, open + 2);
        let pred = &toks[open + 3..close.min(toks.len())];
        let has = |s: &str| pred.iter().any(|(t, _)| matches!(t, Tok::Ident(x) if x == s));
        if !has("test") || has("not") {
            continue;
        }
        if inner {
            return Err(format!("{name}:{line}: `#![cfg(test)]` makes the module test-only; tests belong in the .tests.md file"));
        }
        // Skip the rest of this attribute, any further attributes, and a visibility.
        let mut j = matching(&toks, open) + 1;
        while punct(j, '#') && punct(j + 1, '[') {
            j = matching(&toks, j + 1) + 1;
        }
        if ident(j, "pub") {
            j += 1;
            if punct(j, '(') {
                j = matching(&toks, j) + 1;
            }
        }
        if ident(j, "mod") {
            return Err(format!("{name}:{line}: `#[cfg(test)]` on a `mod`: test code belongs in the .tests.md file"));
        }
    }
    Ok(())
}

/// The index of the bracket that closes the one at `open` (or the end).
fn matching(toks: &[(Tok, usize)], open: usize) -> usize {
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
/// Comments are dropped, and literals (strings, raw strings, characters,
/// numbers) become `Tok::Other`, so neither is searched.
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
            while i < c.len() && c[i] != '\n' {
                i += 1;
            }
        } else if ch == '/' && next == Some('*') {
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
            while i < c.len() && c[i] != '"' {
                if c[i] == '\\' {
                    bump!();
                }
                if i < c.len() {
                    bump!();
                }
            }
            i += 1;
            toks.push((Tok::Other, at));
        } else if let Some(hashes) = raw_string_start(&c, i) {
            let at = line;
            while c[i] != '"' {
                i += 1;
            }
            i += 1;
            let close: Vec<char> = std::iter::once('"').chain(std::iter::repeat('#').take(hashes)).collect();
            while i < c.len() && !c[i..].starts_with(&close) {
                bump!();
            }
            i += close.len();
            toks.push((Tok::Other, at));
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
