//! The tangler (D52): turns the literate Markdown sources under `src/` into
//! the Rust files the compiler reads. It has to stay plain Rust, since it is
//! what turns Markdown into Rust, and it uses only the standard library.
//!
//! # Which files
//!
//! Every `*.md` file under `src/` is a source. `src/a/b.md` is tangled to
//! `tangled/a/b.rs` at the package root. `tangled/` is git-ignored and
//! rewritten by every build; never edit it. A file named `b.tests.md` holds
//! the tests of `b.md` beside it (it is an error without one) and is tangled
//! to `tangled/a/b.tests.rs`.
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
//! file, so inner attributes (`#![...]`) and `mod x;` declarations inside it
//! work as they would in a hand-written file.
//!
//! # Which blocks
//!
//! Only fenced code blocks whose info string is exactly `rust` are tangled,
//! opened with three or more backticks (or tildes) at the start of the line.
//! Any other info string (`text`, `rust example`, `rust,ignore`, none) is
//! prose. Fences are matched as CommonMark matches them, so a fence shown
//! inside a longer fence stays prose. A `rust` fence that is indented, or
//! that is never closed, is an error rather than being silently skipped.
//! Blocks are joined in order; there are no named chunks.
//!
//! # Lines and markers
//!
//! Line N of the tangled file is line N of the Markdown: code lines are
//! copied unchanged, and every other line becomes empty, except that a
//! `rust` fence's opening line becomes a marker comment naming its file and
//! line (`// md: src/layout.md:40`). So a compiler error at
//! `tangled/layout.rs:41:5` is at `src/layout.md:41:5`. If line 1 is prose,
//! it becomes a comment saying the file is generated.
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
//!
//! # When it runs
//!
//! Cargo reruns this script when `build.rs` or anything under `src/` changes
//! (`src/` is watched as a whole so that a newly added Markdown file is
//! seen), and every Markdown source is also named on its own. Files are only
//! rewritten when their content changes, and tangled files whose Markdown is
//! gone are removed. If `tangled/` is deleted by hand, touch any file under
//! `src/` (or run `cargo clean`) to bring it back.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::exit;

const SRC: &str = "src";
const OUT: &str = "tangled";

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed={SRC}");

    let mut sources = Vec::new();
    find_markdown(Path::new(SRC), &mut sources);
    sources.sort();

    let mut written = Vec::new();
    for md in &sources {
        println!("cargo:rerun-if-changed={}", slash(md));
        let rel = md.strip_prefix(SRC).expect("under src");
        let name = rel.file_name().unwrap().to_str().unwrap_or_else(|| fail(md, 0, "file name is not UTF-8"));
        let stem = name.strip_suffix(".md").unwrap();

        let mut rust = tangle(md);
        if let Some(module) = stem.strip_suffix(".tests") {
            let parent = md.with_file_name(format!("{module}.md"));
            if !parent.is_file() {
                fail(md, 0, &format!("tests file without its module: {} not found", slash(&parent)));
            }
        } else {
            let tests = md.with_file_name(format!("{stem}.tests.md"));
            if tests.is_file() {
                rust.push_str(&format!("// md: {}\n", slash(&tests)));
                rust.push_str(&format!("#[cfg(test)] #[path = \"{stem}.tests.rs\"] mod tests;\n"));
            }
        }

        let out = Path::new(OUT).join(rel).with_file_name(format!("{stem}.rs"));
        write_if_changed(&out, &rust);
        written.push(out);
    }
    remove_stale(Path::new(OUT), &written);
}

/// Tangles one Markdown file: same line count, code lines verbatim.
fn tangle(md: &Path) -> String {
    let text = fs::read_to_string(md).unwrap_or_else(|e| fail(md, 0, &e.to_string()));
    let name = slash(md);
    let mut out = String::new();
    // The open fence, if any: its character, its length, whether it is tangled.
    let mut open: Option<(char, usize, bool, usize)> = None;

    for (i, raw) in text.split_terminator('\n').enumerate() {
        let n = i + 1;
        let line = raw.strip_suffix('\r').unwrap_or(raw);
        match open {
            None => match fence(line) {
                Some((ch, len, info, indent)) => {
                    let tangled = info == "rust";
                    if tangled && indent > 0 {
                        fail(md, n, "an indented ```rust fence is not tangled; start it at column 0");
                    }
                    if tangled {
                        out.push_str(&format!("// md: {name}:{n}"));
                    } else if n == 1 {
                        out.push_str(&header(&name));
                    }
                    open = Some((ch, len, tangled, n));
                }
                None if n == 1 => out.push_str(&header(&name)),
                None => {}
            },
            Some((ch, len, tangled, _)) => {
                if closes(line, ch, len) {
                    open = None;
                } else if tangled {
                    out.push_str(line);
                }
            }
        }
        out.push('\n');
    }
    if let Some((_, _, true, start)) = open {
        fail(md, start, "```rust fence is never closed");
    }
    out
}

fn header(name: &str) -> String {
    format!("// Generated by build.rs from {name}. Edit the Markdown, not this file.")
}

/// A CommonMark fence opener: up to three spaces, then three or more
/// backticks or tildes, then the info string. Returns the character, the
/// run length, the trimmed info string and the indent.
fn fence(line: &str) -> Option<(char, usize, &str, usize)> {
    let indent = line.len() - line.trim_start_matches(' ').len();
    if indent > 3 {
        // Not a fence in CommonMark; still refuse a ```rust that a reader
        // might take for tangled code.
        let rest = line.trim_start();
        if rest.starts_with("```rust") && rest[7..].trim().is_empty() {
            return Some(('`', 3, "rust", indent));
        }
        return None;
    }
    let rest = &line[indent..];
    let ch = rest.chars().next()?;
    if ch != '`' && ch != '~' {
        return None;
    }
    let len = rest.len() - rest.trim_start_matches(ch).len();
    if len < 3 {
        return None;
    }
    let info = rest[len..].trim();
    if ch == '`' && info.contains('`') {
        return None;
    }
    Some((ch, len, info, indent))
}

/// Whether `line` closes a fence opened with `len` of `ch`.
fn closes(line: &str, ch: char, len: usize) -> bool {
    let indent = line.len() - line.trim_start_matches(' ').len();
    if indent > 3 {
        return false;
    }
    let rest = &line[indent..];
    let run = rest.len() - rest.trim_start_matches(ch).len();
    run >= len && rest[run..].trim().is_empty()
}

fn find_markdown(dir: &Path, found: &mut Vec<PathBuf>) {
    let entries = fs::read_dir(dir).unwrap_or_else(|e| fail(dir, 0, &e.to_string()));
    for entry in entries {
        let path = entry.unwrap_or_else(|e| fail(dir, 0, &e.to_string())).path();
        if path.is_dir() {
            find_markdown(&path, found);
        } else if path.extension().is_some_and(|e| e == "md") {
            found.push(path);
        }
    }
}

fn write_if_changed(path: &Path, content: &str) {
    if fs::read_to_string(path).is_ok_and(|old| old == content) {
        return;
    }
    if let Some(dir) = path.parent() {
        fs::create_dir_all(dir).unwrap_or_else(|e| fail(dir, 0, &e.to_string()));
    }
    fs::write(path, content).unwrap_or_else(|e| fail(path, 0, &e.to_string()));
}

/// Removes `.rs` files under `dir` that this run did not write.
fn remove_stale(dir: &Path, keep: &[PathBuf]) {
    let Ok(entries) = fs::read_dir(dir) else { return };
    for entry in entries.flatten() {
        let path = entry.path();
        if path.is_dir() {
            remove_stale(&path, keep);
        } else if path.extension().is_some_and(|e| e == "rs") && !keep.contains(&path) {
            let _ = fs::remove_file(&path);
        }
    }
}

fn slash(path: &Path) -> String {
    path.to_string_lossy().replace('\\', "/")
}

fn fail(path: &Path, line: usize, message: &str) -> ! {
    if line > 0 {
        eprintln!("error: {}:{line}: {message}", slash(path));
    } else {
        eprintln!("error: {}: {message}", slash(path));
    }
    exit(1);
}
