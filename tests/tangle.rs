//! Tests for the literate-source tangler (D52), held to the claims it makes.
//!
//! The tangler lives in `tangle/tangle.rs`, which `build.rs` and the
//! equivalence checker both include. This file includes it the same way and
//! tests its two entry points:
//!
//! - `tangle_file(md_path, md_text, tests_text)` turns one Markdown module
//!   (and its tests file, if any) into Rust, or returns
//!   `"<path>:<line>: <message>"`.
//! - `tangle_tree(package_root)` tangles every Markdown source under `src/`
//!   into `tangled/`, removes stale generated files, and returns the files it
//!   wrote.
//!
//! Claims 5 to 10, at the end, are the layouts the project never uses, which
//! the tangler refuses rather than guess at: fences anywhere but column 0,
//! fences in blockquotes, HTML blocks, Rust-like info strings in any form,
//! doc comments in code, test attributes in a module's own code, a
//! symlinked tests file, and (claims 10 to 12) the gaps later reviews found
//! in those rules. Each refusal has a control beside it that tangles,
//! so a tangler that refused everything would fail too. The last test holds
//! the real sources to the same rules.
//!
//! Crafted packages are built in a fresh folder under the system temporary
//! directory and removed afterwards. Only the standard library is used.

#[path = "../tangle/tangle.rs"]
#[allow(dead_code)]
mod tangle;

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::mpsc;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use tangle::{tangle_file, tangle_tree};

// Every input this file expects to tangle is also in the shared corpus,
// which `tests/commonmark_agreement.rs` holds to a real CommonMark parser.
// `accepted` and `accepted_with_tests` fail on an input missing from it, so
// the two cannot drift apart.
#[path = "support/accepted_corpus.rs"]
mod accepted_corpus;

fn in_corpus(md: &str, tests: Option<&str>) -> bool {
    static CORPUS: std::sync::OnceLock<Vec<(String, Option<String>)>> = std::sync::OnceLock::new();
    CORPUS.get_or_init(accepted_corpus::accepted_corpus).iter().any(|(m, t)| m == md && t.as_deref() == tests)
}

const MD: &str = "src/m.md";

fn module(md: &str) -> Result<String, String> {
    tangle_file(Path::new(MD), md, None).map(|(m, t)| {
        assert!(t.is_none(), "no tests text was given, so none should come back");
        m
    })
}

/// Asserts that `md` is refused, with an error of the form
/// `src/m.md:<line>: <message>`. `line`, when given, must be the line named.
fn refused(md: &str, line: Option<usize>, why: &str) {
    match tangle_file(Path::new(MD), md, None) {
        Ok((out, _)) => panic!("{why}: expected an error, but it tangled to:\n{out}"),
        Err(e) => {
            let rest = e
                .strip_prefix("src/m.md:")
                .unwrap_or_else(|| panic!("{why}: error does not start with the path: {e:?}"));
            let (num, msg) = rest
                .split_once(": ")
                .unwrap_or_else(|| panic!("{why}: error is not <path>:<line>: <message>: {e:?}"));
            let n: usize = num.parse().unwrap_or_else(|_| panic!("{why}: no line number in {e:?}"));
            assert!(!msg.trim().is_empty(), "{why}: empty message in {e:?}");
            if let Some(line) = line {
                assert_eq!(n, line, "{why}: error names the wrong line: {e:?}");
            }
        }
    }
}

fn accepted(md: &str, why: &str) -> String {
    assert!(in_corpus(md, None), "{why}: an accepted input missing from tests/support/accepted_corpus.rs; add it there:\n{md:?}");
    module(md).unwrap_or_else(|e| panic!("{why}: expected it to tangle, got error {e:?}"))
}

/// Like `accepted`, for a module with a tests text: returns both outputs.
fn accepted_with_tests(md: &str, tests: &str, why: &str) -> (String, Option<String>) {
    assert!(in_corpus(md, Some(tests)), "{why}: an accepted input missing from tests/support/accepted_corpus.rs; add it there:\n{md:?}\n{tests:?}");
    tangle_file(Path::new(MD), md, Some(tests)).unwrap_or_else(|e| panic!("{why}: expected it to tangle, got error {e:?}"))
}

/// The lines of the output that are not blank and not `//` comments.
fn code_lines(out: &str) -> Vec<&str> {
    out.lines().filter(|l| !l.trim().is_empty() && !l.trim_start().starts_with("//")).collect()
}

// ---------------------------------------------------------------------------
// Claim 1: only exact ```rust fences are code; near misses are errors.
// ---------------------------------------------------------------------------

#[test]
fn exact_rust_fence_is_code_and_prose_is_not() {
    let md = "# M\n\nSome prose with fn prose_only() {}.\n\n```rust\nfn kept() {}\n```\n\nMore prose.\n";
    let out = accepted(md, "a plain module");
    assert_eq!(code_lines(&out), vec!["fn kept() {}"]);
}

#[test]
fn near_miss_info_strings_are_errors() {
    for info in ["Rust", "RUST", "rS", "rs", "RS", "rust,ignore", "rust ignore", "Rust,ignore", "rust,no_run"] {
        let md = format!("# M\n\n```{info}\nfn hidden() {{}}\n```\n");
        refused(&md, Some(3), &format!("info string {info:?}"));
    }
}

#[test]
fn near_miss_with_tildes_is_an_error() {
    refused("# M\n\n~~~Rust\nfn hidden() {}\n~~~\n", Some(3), "~~~Rust");
    refused("# M\n\n~~~rs\nfn hidden() {}\n~~~\n", Some(3), "~~~rs");
}

#[test]
fn tab_indented_fence_is_an_error() {
    refused("# M\n\n\t```rust\nfn hidden() {}\n\t```\n", Some(3), "tab-indented ```rust");
}

#[test]
fn space_indented_fence_is_an_error() {
    // Already refused by build.rs today; kept so the move does not lose it.
    refused("# M\n\n  ```rust\nfn hidden() {}\n  ```\n", Some(3), "two-space-indented ```rust");
    refused("# M\n\n    ```rust\nfn hidden() {}\n    ```\n", Some(3), "four-space-indented ```rust");
}

#[test]
fn rust_fence_in_blockquote_is_an_error() {
    refused("# M\n\n> ```rust\n> fn hidden() {}\n> ```\n", Some(3), "> ```rust");
    refused("# M\n\n>```rust\n>fn hidden() {}\n>```\n", Some(3), ">```rust (no space)");
    refused("# M\n\n> > ```rust\n> > fn hidden() {}\n> > ```\n", Some(3), "nested blockquote");
}

#[test]
fn rust_fence_in_html_comment_is_an_error() {
    let md = "# M\n\n<!--\n```rust\nfn hidden() {}\n```\n-->\n\n```rust\nfn shown() {}\n```\n";
    refused(md, None, "```rust inside <!-- -->");
    let md = "# M\n\n<!-- a note\n\nstill hidden\n\n```rust\nfn hidden() {}\n```\nend -->\n";
    refused(md, None, "```rust inside a multi-paragraph comment");
}

// An HTML comment, even one with no code in it, now begins an HTML block,
// which the project's sources never use: see claim 5 below.
#[test]
fn html_comment_without_rust_is_an_error() {
    refused("# M\n\n<!-- just a note -->\n\n```rust\nfn shown() {}\n```\n", Some(3), "a one-line HTML comment");
}

#[test]
fn unclosed_rust_fence_is_an_error() {
    refused("# M\n\n```rust\nfn open() {}\n", Some(3), "unclosed ```rust");
    refused("# M\n\n~~~rust\nfn open() {}\n```\n", Some(3), "~~~rust closed only by backticks");
}

#[test]
fn unclosed_prose_fence_is_an_error() {
    refused("# M\n\n```text\nsome text\n", Some(3), "unclosed ```text at end");
    // A longer prose fence that is never closed swallows the rust block after it.
    let md = "# M\n\n````text\nsome text\n```\n\n```rust\nfn swallowed() {}\n```\n";
    refused(md, Some(3), "unclosed ````text swallowing a rust block");
    let md = "# M\n\n~~~text\nsome text\n\n```rust\nfn swallowed() {}\n```\n";
    refused(md, Some(3), "unclosed ~~~text swallowing a rust block");
    refused("# M\n\n```\nbare\n", Some(3), "unclosed bare fence");
}

#[test]
fn bare_cr_line_endings_are_an_error() {
    refused("# M\r\r```rust\rfn x() {}\r```\r", None, "CR-only file");
    refused("# M\n\n```rust\nfn x() {}\rfn y() {}\n```\n", None, "one bare CR inside code");
}

#[test]
fn byte_order_mark_is_stripped() {
    let plain = "# M\n\n```rust\nfn x() {}\n```\n";
    let bom = format!("\u{feff}{plain}");
    let out = accepted(&bom, "a file starting with a BOM");
    assert!(!out.contains('\u{feff}'), "the BOM reached the output: {out:?}");
    assert_eq!(out, accepted(plain, "the same file without a BOM"));
    // A BOM right before a fence on line 1 must not hide the fence.
    let out = accepted("\u{feff}```rust\nfn first() {}\n```\n", "BOM then fence on line 1");
    assert_eq!(code_lines(&out), vec!["fn first() {}"]);
}

#[test]
fn crlf_tangles_like_lf() {
    let lf = "# M\n\nProse.\n\n```rust\nfn x() {}\nfn y() {}\n```\n";
    let crlf = lf.replace('\n', "\r\n");
    let out = accepted(&crlf, "CRLF file");
    assert_eq!(out.replace('\r', ""), accepted(lf, "LF file").replace('\r', ""));
    assert_eq!(code_lines(&out.replace('\r', "")), vec!["fn x() {}", "fn y() {}"]);
}

#[test]
fn clearly_non_rust_fences_are_prose() {
    for info in ["text", "toml", "sh", "json", "html", "console", "diff"] {
        let md = format!("# M\n\n```{info}\nnot code\n```\n\n```rust\nfn kept() {{}}\n```\n");
        let out = accepted(&md, &format!("```{info}"));
        assert_eq!(code_lines(&out), vec!["fn kept() {}"], "```{info} should be prose");
    }
}

#[test]
fn rust_fence_shown_inside_a_longer_fence_is_prose() {
    let md = "# M\n\n````text\n```rust\nfn shown_only() {}\n```\n````\n\n```rust\nfn kept() {}\n```\n";
    assert_eq!(code_lines(&accepted(md, "backtick example")), vec!["fn kept() {}"]);
    let md = "# M\n\n~~~markdown\n```rust\nfn shown_only() {}\n```\n~~~\n\n```rust\nfn kept() {}\n```\n";
    assert_eq!(code_lines(&accepted(md, "tilde example")), vec!["fn kept() {}"]);
}

#[test]
fn tildes_and_longer_fences_are_code() {
    let md = "# M\n\n~~~rust\nfn tilde() {}\n~~~\n\n````rust\nlet s = \"```\";\n```\nfn still_inside() {}\n````\n\n~~~~rust\nfn long_tilde() {}\n~~~~~\n";
    let out = accepted(md, "tilde and long fences");
    assert_eq!(
        code_lines(&out),
        vec!["fn tilde() {}", "let s = \"```\";", "```", "fn still_inside() {}", "fn long_tilde() {}"]
    );
}

#[test]
fn line_n_of_output_is_line_n_of_markdown() {
    let md = "\
# M

Intro prose.

```rust
pub fn one() -> u32 {
    1
}
```

Between.

```text
not code
```

```rust
pub const TWO: u32 = 2;
```
";
    let out = accepted(md, "sample");
    let md_lines: Vec<&str> = md.lines().collect();
    let out_lines: Vec<&str> = out.lines().collect();
    assert_eq!(out_lines.len(), md_lines.len(), "line count differs:\n{out}");
    // Code lines are copied to the same line number.
    for n in [6, 7, 8, 18] {
        assert_eq!(out_lines[n - 1], md_lines[n - 1], "line {n}");
    }
    // Every other line is blank or a comment.
    for (i, l) in out_lines.iter().enumerate() {
        if ![6, 7, 8, 18].contains(&(i + 1)) {
            assert!(l.trim().is_empty() || l.trim_start().starts_with("//"), "line {} is not blank/comment: {l:?}", i + 1);
        }
    }
}

#[test]
fn tests_text_is_tangled_separately() {
    let md = "# M\n\n```rust\npub fn x() -> u32 { 1 }\n```\n";
    let tests = "# M: tests\n\n```rust\nuse super::*;\n\n#[test]\nfn one() { assert_eq!(x(), 1); }\n```\n";
    let (m, t) = accepted_with_tests(md, tests, "a module with tests");
    let t = t.expect("tests text given, so tests output expected");
    assert!(m.contains("mod tests"), "module should declare its tests module:\n{m}");
    assert!(m.contains("#[cfg(test)]"), "tests module must be cfg(test):\n{m}");
    let md_lines = md.lines().count();
    assert_eq!(&m.lines().take(md_lines).collect::<Vec<_>>()[3], &"pub fn x() -> u32 { 1 }");
    let tl: Vec<&str> = t.lines().collect();
    assert_eq!(tl.len(), tests.lines().count(), "tests output keeps line numbers:\n{t}");
    assert_eq!(tl[3], "use super::*;");
    assert_eq!(tl[6], "fn one() { assert_eq!(x(), 1); }");
    // A tests file without tests text gives no tests output.
    accepted(md, "the module alone");
    assert!(tangle_file(Path::new(MD), md, None).unwrap().1.is_none());
}

#[test]
fn tests_text_is_held_to_the_same_fence_rules() {
    let md = "# M\n\n```rust\npub fn x() {}\n```\n";
    let tests = "# tests\n\n```Rust\n#[test] fn t() {}\n```\n";
    let e = tangle_file(Path::new(MD), md, Some(tests)).expect_err("```Rust in tests text");
    assert!(e.contains("m.tests.md:3:"), "error should name the tests file and line: {e:?}");
}

// ---------------------------------------------------------------------------
// Claim 2: tests live only in .tests.md.
// ---------------------------------------------------------------------------

#[test]
fn mod_tests_in_module_is_an_error() {
    refused("# M\n\n```rust\nmod tests {\n    #[test] fn t() {}\n}\n```\n", None, "inline mod tests");
    refused("# M\n\n```rust\nmod tests;\n```\n", None, "mod tests;");
    refused("# M\n\n```rust\npub(crate) mod tests {}\n```\n", None, "pub(crate) mod tests");
}

#[test]
fn cfg_test_on_a_mod_is_an_error() {
    refused("# M\n\n```rust\n#[cfg(test)]\nmod helpers {}\n```\n", None, "cfg(test) mod helpers");
    refused("# M\n\n```rust\n#[cfg(test)] mod t { }\n```\n", None, "one-line cfg(test) mod");
    refused("# M\n\n```rust\n#[cfg(test)]\n#[allow(unused)]\nmod helpers {}\n```\n", None, "attribute between");
    refused("# M\n\n```rust\n#[cfg(test)]\npub mod helpers;\n```\n", None, "cfg(test) pub mod decl");
    // Split across two blocks: still one item once tangled.
    refused("# M\n\n```rust\n#[cfg(test)]\n```\n\nProse.\n\n```rust\nmod helpers {}\n```\n", None, "split across blocks");
}

#[test]
fn cfg_test_use_is_allowed() {
    let md = "# M\n\n```rust\n#[cfg(test)]\nuse std::sync::Mutex;\n#[cfg(test)] use std::cell::Cell;\npub fn x() {}\n```\n";
    accepted(md, "#[cfg(test)] use");
}

#[test]
fn mod_tests_in_prose_is_allowed() {
    let md = "# M\n\nThe `mod tests` module is added by the tangler as\n`#[cfg(test)] mod tests;`.\n\n```text\n#[cfg(test)] #[path = \"m.tests.rs\"] mod tests;\n```\n\n```rust\npub fn x() {}\n// mod tests is not here\nconst S: &str = \"mod tests\";\n```\n";
    accepted(md, "mentions in prose, text fences, comments and strings");
}

#[test]
fn other_mods_are_allowed() {
    accepted("# M\n\n```rust\nmod inner {}\npub mod testsuite {}\n```\n", "non-test mods");
}

// ---------------------------------------------------------------------------
// Temporary packages for tangle_tree.
// ---------------------------------------------------------------------------

struct TempDir(PathBuf);

impl TempDir {
    fn new(tag: &str) -> Self {
        static N: AtomicUsize = AtomicUsize::new(0);
        let nanos = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
        let name = format!("tangle-test-{tag}-{}-{}-{nanos}", std::process::id(), N.fetch_add(1, Ordering::SeqCst));
        let path = std::env::temp_dir().join(name);
        fs::create_dir_all(&path).unwrap();
        TempDir(path)
    }
    fn path(&self) -> &Path {
        &self.0
    }
    fn write(&self, rel: &str, text: &str) -> PathBuf {
        let p = self.0.join(rel);
        fs::create_dir_all(p.parent().unwrap()).unwrap();
        fs::write(&p, text).unwrap();
        p
    }
}

impl Drop for TempDir {
    fn drop(&mut self) {
        // remove_dir_all does not follow symlinks.
        let _ = fs::remove_dir_all(&self.0);
    }
}

const SIMPLE: &str = "# M\n\n```rust\npub fn x() {}\n```\n";
const SIMPLE_TESTS: &str = "# tests\n\n```rust\nuse super::*;\n#[test] fn t() { x(); }\n```\n";

/// Paths returned by tangle_tree, relative to the package root.
fn relative(root: &Path, files: Vec<PathBuf>) -> Vec<PathBuf> {
    let canon = root.canonicalize().unwrap();
    let mut out: Vec<PathBuf> = files
        .into_iter()
        .map(|p| {
            if p.is_absolute() {
                p.strip_prefix(root).or_else(|_| p.strip_prefix(&canon)).map(Path::to_path_buf).unwrap_or(p)
            } else {
                p
            }
        })
        .collect();
    out.sort();
    out
}

#[test]
fn tree_tangles_sources_and_removes_stale_files() {
    let d = TempDir::new("tree");
    d.write("src/a.md", SIMPLE);
    d.write("src/a.tests.md", SIMPLE_TESTS);
    d.write("src/sub/b.md", SIMPLE);
    d.write("src/plain.rs", "pub fn plain() {}\n");
    d.write("tangled/old.rs", "stale\n");
    d.write("tangled/sub/gone.tests.rs", "stale\n");
    let files = tangle_tree(d.path()).expect("a clean tree tangles");
    let want: Vec<PathBuf> = ["tangled/a.rs", "tangled/a.tests.rs", "tangled/sub/b.rs"].iter().map(PathBuf::from).collect();
    assert_eq!(relative(d.path(), files), want);
    for w in &want {
        assert!(d.path().join(w).is_file(), "{} not written", w.display());
    }
    assert!(!d.path().join("tangled/old.rs").exists(), "stale tangled/old.rs not removed");
    assert!(!d.path().join("tangled/sub/gone.tests.rs").exists(), "stale tangled/sub/gone.tests.rs not removed");
    assert!(d.path().join("src/plain.rs").is_file(), "an unconverted .rs under src/ must be left alone");
}

// ---------------------------------------------------------------------------
// Claim 3: no stale or doubled sources.
// ---------------------------------------------------------------------------

#[test]
fn md_beside_rs_is_an_error() {
    let d = TempDir::new("double");
    d.write("src/x.md", SIMPLE);
    d.write("src/x.rs", "pub fn x() {}\n");
    let e = tangle_tree(d.path()).expect_err("src/x.md and src/x.rs both exist");
    assert!(e.contains("x.md") || e.contains("x.rs"), "error should name the file: {e:?}");
}

#[test]
fn md_beside_rs_in_subfolder_is_an_error() {
    let d = TempDir::new("double-sub");
    d.write("src/p/x.md", SIMPLE);
    d.write("src/p/x.rs", "pub fn x() {}\n");
    tangle_tree(d.path()).expect_err("src/p/x.md and src/p/x.rs both exist");
}

#[test]
fn tests_md_without_module_is_an_error() {
    let d = TempDir::new("orphan");
    d.write("src/y.tests.md", SIMPLE_TESTS);
    let e = tangle_tree(d.path()).expect_err("src/y.tests.md without src/y.md");
    assert!(e.contains("y.tests.md"), "error should name the tests file: {e:?}");
}

#[test]
fn tests_md_beside_only_rs_is_an_error() {
    // y.rs is not a Markdown module, so y.tests.md has no module to belong to.
    let d = TempDir::new("orphan-rs");
    d.write("src/y.rs", "pub fn y() {}\n");
    d.write("src/y.tests.md", SIMPLE_TESTS);
    tangle_tree(d.path()).expect_err("src/y.tests.md beside src/y.rs only");
}

#[test]
fn tests_tests_md_is_an_error() {
    let d = TempDir::new("tests-tests");
    d.write("src/x.md", SIMPLE);
    d.write("src/x.tests.md", SIMPLE_TESTS);
    d.write("src/x.tests.tests.md", SIMPLE_TESTS);
    let e = tangle_tree(d.path()).expect_err("src/x.tests.tests.md");
    assert!(e.contains("x.tests.tests.md"), "error should name the file: {e:?}");
}

#[test]
fn tree_reports_file_errors_with_path_and_line() {
    let d = TempDir::new("file-error");
    d.write("src/bad.md", "# M\n\n```Rust\nfn x() {}\n```\n");
    let e = tangle_tree(d.path()).expect_err("```Rust in a source");
    assert!(e.contains("bad.md:3:"), "error should be <path>:<line>: …, got {e:?}");
}

// ---------------------------------------------------------------------------
// Claim 4: never follows symlinks.
// ---------------------------------------------------------------------------

#[cfg(unix)]
#[test]
fn cleanup_does_not_delete_through_a_symlinked_directory() {
    use std::os::unix::fs::symlink;
    let d = TempDir::new("cleanup-link");
    let outside = TempDir::new("cleanup-target");
    let precious = outside.write("precious.rs", "keep me\n");
    let nested = outside.write("deeper/also.rs", "keep me too\n");
    d.write("src/a.md", SIMPLE);
    fs::create_dir_all(d.path().join("tangled")).unwrap();
    symlink(outside.path(), d.path().join("tangled/linked")).unwrap();
    // A symlinked file, too: removing the link is fine, its target must stay.
    let target_file = outside.write("file-target.rs", "keep me as well\n");
    symlink(&target_file, d.path().join("tangled/linked_file.rs")).unwrap();

    // Ignoring or refusing the links are both fine; deleting through them is not.
    let _ = tangle_tree(d.path());

    assert!(precious.is_file(), "deleted a file through tangled/linked");
    assert!(nested.is_file(), "deleted a nested file through tangled/linked");
    assert!(target_file.is_file(), "deleted the target of tangled/linked_file.rs");
    assert_eq!(fs::read_to_string(&precious).unwrap(), "keep me\n");
}

/// Runs `tangle_tree` in a thread; fails if it takes more than 5 s.
fn tree_within_5s(root: &Path) -> Result<Vec<PathBuf>, String> {
    let (tx, rx) = mpsc::channel();
    let root = root.to_path_buf();
    std::thread::spawn(move || {
        let _ = tx.send(tangle_tree(&root));
    });
    match rx.recv_timeout(Duration::from_secs(5)) {
        Ok(r) => r,
        Err(mpsc::RecvTimeoutError::Timeout) => panic!("tangle_tree took over 5 s (following a symlink cycle?)"),
        Err(mpsc::RecvTimeoutError::Disconnected) => panic!("tangle_tree panicked"),
    }
}

#[cfg(unix)]
#[test]
fn source_search_does_not_follow_a_symlink_cycle() {
    use std::os::unix::fs::symlink;
    let d = TempDir::new("cycle");
    d.write("src/a.md", SIMPLE);
    fs::create_dir_all(d.path().join("src/sub")).unwrap();
    symlink("..", d.path().join("src/sub/up")).unwrap();
    symlink(d.path().join("src"), d.path().join("src/loop")).unwrap();
    // Skipping or refusing the links are both fine; hanging is not.
    if let Ok(files) = tree_within_5s(d.path()) {
        assert_eq!(relative(d.path(), files), vec![PathBuf::from("tangled/a.rs")]);
    }
}

#[cfg(unix)]
#[test]
fn source_search_does_not_follow_a_symlinked_directory() {
    use std::os::unix::fs::symlink;
    let d = TempDir::new("srclink");
    let outside = TempDir::new("srclink-target");
    outside.write("m.md", SIMPLE);
    d.write("src/a.md", SIMPLE);
    symlink(outside.path(), d.path().join("src/ext")).unwrap();
    if let Ok(files) = tree_within_5s(d.path()) {
        assert_eq!(relative(d.path(), files), vec![PathBuf::from("tangled/a.rs")]);
    }
    assert!(!d.path().join("tangled/ext/m.rs").exists(), "tangled a source reached through a symlink");
}

// ---------------------------------------------------------------------------
// Claim 5: fences only at column 0, never in a blockquote; no HTML blocks.
// ---------------------------------------------------------------------------

/// Asserts that `tests` (the tests text of a trivial module) is refused with
/// an error naming `src/m.tests.md:<line>:`.
fn refused_in_tests(tests: &str, line: usize, why: &str) {
    match tangle_file(Path::new(MD), SIMPLE, Some(tests)) {
        Ok((_, t)) => panic!("{why}: expected an error in the tests file, but it tangled to:\n{}", t.unwrap_or_default()),
        Err(e) => assert!(e.starts_with(&format!("src/m.tests.md:{line}: ")), "{why}: error should be src/m.tests.md:{line}: …, got {e:?}"),
    }
}

#[test]
fn a_fence_not_at_column_0_is_an_error_whatever_its_info_string() {
    for opener in [
        "- ```rust",
        "* ```rust",
        "+ ```rust",
        "1. ```rust",
        "2) ```rust",
        "- ```text",
        "1. ~~~toml",
        "-   ```",
        " ```text",
        "  ```text",
        "   ~~~",
        "   ```sh",
        "    ```text",
        "\t```text",
        " ```rust",
    ] {
        let close = opener.trim_start_matches(|c: char| c != '`' && c != '~');
        let close: String = close.chars().take_while(|c| *c == '`' || *c == '~').collect();
        let md = format!("# M\n\nSome prose.\n\n{opener}\nfn hidden() {{}}\n{close}\n\n```rust\nfn shown() {{}}\n```\n");
        refused(&md, Some(5), &format!("fence opened by {opener:?}"));
    }
}

#[test]
fn fence_like_text_inside_a_column_0_code_block_is_content() {
    // Control: inside a fence at column 0, an indented fence line is just a
    // line of the block, in code and in prose blocks alike.
    let md = "# M\n\n````rust\nconst S: &str = \"\n  ```rust\n  - ```text\n\";\n````\n\n````text\n  ```rust\n- ```\n````\n";
    let out = accepted(md, "indented fence text inside fences");
    assert_eq!(code_lines(&out), vec!["const S: &str = \"", "  ```rust", "  - ```text", "\";"]);
    // And a list item that only mentions a fence in its text is prose.
    let md = "# M\n\n- write ```rust at column 0\n- `~~~` works too\n\n```rust\nfn shown() {}\n```\n";
    assert_eq!(code_lines(&accepted(md, "fences mentioned in a list")), vec!["fn shown() {}"]);
}

#[test]
fn any_fence_on_a_blockquote_line_is_an_error() {
    for line in ["> ```text", ">```", "> ~~~toml", "> > ```", "   > ```text", "> - ```rust"] {
        let md = format!("# M\n\n{line}\n> quoted\n> ```\n\n```rust\nfn shown() {{}}\n```\n");
        refused(&md, Some(3), &format!("blockquote fence {line:?}"));
    }
    // Control: a blockquote without a fence is fine.
    let md = "# M\n\n> A quoted note,\n> over two lines.\n\n```rust\nfn shown() {}\n```\n";
    assert_eq!(code_lines(&accepted(md, "a plain blockquote")), vec!["fn shown() {}"]);
}

#[test]
fn a_line_beginning_an_html_block_is_an_error() {
    for line in ["<!-- note -->", "<!--", "<div>", "<details>", "<summary>More</summary>", "</div>", "<br>", "<p>text</p>", " <div>", "   <!-- x -->", "<?php ?>", "<![CDATA[x]]>", "<!DOCTYPE html>"] {
        let md = format!("# M\n\nProse.\n\n{line}\n\n```rust\nfn shown() {{}}\n```\n");
        refused(&md, Some(5), &format!("HTML line {line:?}"));
    }
}

#[test]
fn a_line_starting_with_lt_is_fine_unless_it_could_begin_html() {
    // There is no separate line-start rule: the anywhere-`<` rule (claim 13)
    // catches every HTML start, so a line whose text begins with `<` then a
    // space, `=`, `-` or a digit is prose like any other.
    all_accepted(&["<= b at the start", "< x at the start", "<3 at the start", "<- an arrow", "   <= after three spaces", "- <= b in an item", "> < x in a quote", "para\n<= b on a wrap"], "a line starting with `<` that cannot begin HTML");
    let bodies: Vec<String> = ["<b> at the start", "<!-- at the start -->", "</p> at the start", "<?x at the start", "- <b> in an item", "> <!-- in a quote -->", "para\n<b> on a wrap"]
        .iter()
        .map(|s| s.to_string())
        .collect();
    all_refused(&bodies, "a line starting with `<` that can begin HTML");
}

#[test]
fn angle_brackets_elsewhere_are_not_html_blocks() {
    // Controls: `<` before a space mid-line, inside code, inside a prose
    // fence, and after four spaces of indentation inside a fence. (A `<`
    // that could begin HTML is refused in prose, spans included: claim 13.)
    let md = "# M\n\nA `Vec` and a < b, mid-line.\n\n```rust\nfn f() -> Vec<u8> {\n<Vec<u8>>::new()\n}\n```\n\n```html\n<div>shown, not tangled</div>\n<!-- a comment in an example -->\n```\n";
    let out = accepted(md, "angle brackets in prose and code");
    assert_eq!(code_lines(&out), vec!["fn f() -> Vec<u8> {", "<Vec<u8>>::new()", "}"]);
}

#[test]
fn layout_rules_hold_in_tests_files_too() {
    refused_in_tests("# tests\n\n- ```rust\nfn t() {}\n```\n", 3, "list-item fence in tests text");
    refused_in_tests("# tests\n\n> ```text\n> x\n> ```\n", 3, "blockquote fence in tests text");
    refused_in_tests("# tests\n\n<div>\n", 3, "HTML in tests text");
    // Control: a plain tests file tangles.
    accepted_with_tests(SIMPLE, SIMPLE_TESTS, "control: a plain tests file tangles");
}

// ---------------------------------------------------------------------------
// Claim 6: `rust` or `rs` in an info string in any other form is an error.
// ---------------------------------------------------------------------------

#[test]
fn rust_in_any_other_form_of_info_string_is_an_error() {
    for info in [
        "{ .rust }",
        "{.rust}",
        "{#x .rust}",
        "{ #x .rust .numberLines }",
        "{.rs}",
        "{ .rs }",
        ".rust",
        "rust-ignore",
        "rust:ignore",
        "rust;ignore",
        "rust{ignore}",
        "RUST-ignore",
        "rs-x",
        "rs:x",
        "text rust",
        "text,rust",
        "rust ",
        " rust",
    ] {
        let md = format!("# M\n\n```{info}\nfn hidden() {{}}\n```\n");
        refused(&md, Some(3), &format!("info string {info:?}"));
    }
}

#[test]
fn info_strings_that_only_contain_the_letters_are_prose() {
    // Controls: `rust` inside another word is not `rust`.
    for info in ["trust", "text", "crust-notes", "first"] {
        let md = format!("# M\n\n```{info}\nnot code\n```\n\n```rust\nfn kept() {{}}\n```\n");
        assert_eq!(code_lines(&accepted(&md, &format!("```{info}"))), vec!["fn kept() {}"], "```{info} should be prose");
    }
}

// ---------------------------------------------------------------------------
// Claim 7: no doc comments or doc attributes in code blocks.
// ---------------------------------------------------------------------------

const DOC_FORMS: &[&str] = &[
    "/// A doc comment.\npub fn x() {}",
    "    /// Indented, on a field.\npub struct S { a: u8 }",
    "pub struct S {\n    /// On a field.\n    a: u8,\n}",
    "//! An inner doc comment.\npub fn x() {}",
    "/** A block doc comment. */\npub fn x() {}",
    "/*! An inner block doc comment. */\npub fn x() {}",
    "#[doc = \"Doc.\"]\npub fn x() {}",
    "#[doc(hidden)]\npub fn x() {}",
    "#![doc = \"Doc.\"]\npub fn x() {}",
    "#[ doc = \"Spaced.\" ]\npub fn x() {}",
    "#[doc = include_str!(\"x.md\")]\npub fn x() {}",
    "pub fn x() {} /// Trailing.",
];

#[test]
fn doc_comments_in_a_modules_code_are_errors() {
    for code in DOC_FORMS {
        let md = format!("# M\n\n```rust\n{code}\n```\n");
        refused(&md, None, &format!("doc form in module: {code:?}"));
    }
}

#[test]
fn doc_comments_in_a_tests_files_code_are_errors() {
    for code in DOC_FORMS {
        let tests = format!("# tests\n\n```rust\nuse super::*;\n{code}\n```\n");
        match tangle_file(Path::new(MD), SIMPLE, Some(&tests)) {
            Ok(_) => panic!("doc form in tests file was accepted: {code:?}"),
            Err(e) => assert!(e.starts_with("src/m.tests.md:"), "doc form in tests file: error should name the tests file: {e:?}"),
        }
    }
}

#[test]
fn plain_comments_and_doc_text_outside_code_are_fine() {
    // Controls: ordinary comments, comments that merely contain the
    // markers, four slashes and `/***` (not doc comments in Rust), strings
    // holding the markers, and doc syntax in prose and in a text fence.
    let md = "# M\n\nProse may say /// and #[doc] freely.\n\n```text\n/// shown, not tangled\n#[doc(hidden)]\n```\n\n```rust\n// A plain comment; see /// in the prose.\n//// Four slashes.\n/*** Not a doc comment. */\n/* plain block */\nconst A: &str = \"/// in a string\";\nconst B: &str = r\"#[doc = 1]\";\npub fn x() {} // trailing /// text\n```\n";
    let out = accepted(md, "plain comments and markers in strings");
    assert_eq!(code_lines(&out).len(), 5, "{out}");
    let tests = "# tests\n\n```rust\nuse super::*;\n// A plain comment.\n#[test]\nfn t() { x(); }\n```\n";
    accepted_with_tests("# M\n\n```rust\npub fn x() {}\n```\n", tests, "control: plain comments in a tests file");
}

// ---------------------------------------------------------------------------
// Claim 8: a module's code has no test attributes.
// ---------------------------------------------------------------------------

#[test]
fn test_attribute_in_a_module_is_an_error() {
    refused("# M\n\n```rust\n#[test]\nfn t() {}\n```\n", Some(4), "#[test] in a module");
    refused("# M\n\n```rust\n#[ test ]\nfn t() {}\n```\n", Some(4), "#[ test ] in a module");
    refused("# M\n\n```rust\npub fn x() {}\n#[test] fn t() {}\n```\n", Some(5), "one-line #[test] in a module");
}

#[test]
fn cfg_mentioning_test_on_anything_but_a_use_is_an_error() {
    for (code, line) in [
        ("#[cfg(test)]\nfn helper() {}", 4),
        ("#[cfg(test)]\npub const X: u8 = 1;", 4),
        ("#[cfg(test)]\nimpl S {}\npub struct S;", 4),
        ("#[cfg(not(test))]\npub fn real() {}", 4),
        ("#[cfg(all(test, unix))]\nfn helper() {}", 4),
        ("#[cfg(any(unix, test))]\nstatic Y: u8 = 0;", 4),
        ("pub struct S {\n    #[cfg(test)]\n    a: u8,\n}", 5),
        ("pub fn x() {\n    #[cfg(test)]\n    let _ = 1;\n}", 5),
        ("#![cfg(not(test))]\npub fn x() {}", 4),
        ("#[cfg(not(test))]\nmod real {}", 4),
    ] {
        let md = format!("# M\n\n```rust\n{code}\n```\n");
        refused(&md, Some(line), &format!("cfg in a module: {code:?}"));
    }
}

#[test]
fn cfg_on_a_use_and_other_cfgs_are_allowed() {
    // Controls: the forms the project uses, and the test-hooks feature gate
    // the browser's test hooks are built behind (its predicate names a
    // feature, not `test`).
    let md = "# M\n\n```rust\n#[cfg(test)]\nuse std::time::Duration;\n#[cfg(not(test))] use std::cell::Cell;\n#[cfg(target_os = \"linux\")]\nmod linux {}\n#[cfg(unix)]\nmod device {}\n#[cfg(not(target_os = \"linux\"))]\npub fn other() {}\n#[cfg(feature = \"test-hooks\")]\npub fn hook() {}\n#[cfg(not(feature = \"test-hooks\"))]\npub fn no_hook() {}\nconst S: &str = \"#[test] #[cfg(test)] fn x()\";\n// #[test] in a comment\n```\n";
    accepted(md, "cfg on a use, platform and feature cfgs, markers in strings and comments");
    // In a tests file, #[test] and #[cfg(test)] items are what it is for.
    let tests = "# tests\n\n```rust\nuse super::*;\n#[cfg(unix)]\nfn helper() {}\n#[test]\nfn t() { x(); }\n```\n";
    accepted_with_tests(SIMPLE, tests, "control: #[test] and #[cfg] in a tests file");
}

// ---------------------------------------------------------------------------
// Claim 9: a symlinked tests file is an error.
// ---------------------------------------------------------------------------

#[cfg(unix)]
#[test]
fn a_symlinked_tests_file_is_an_error() {
    use std::os::unix::fs::symlink;
    // Control: the same tests file as a regular file tangles with its module.
    let d = TempDir::new("tests-regular");
    d.write("src/x.md", SIMPLE);
    d.write("src/x.tests.md", SIMPLE_TESTS);
    let files = tangle_tree(d.path()).expect("control: a regular tests file tangles");
    assert!(relative(d.path(), files).contains(&PathBuf::from("tangled/x.tests.rs")), "control: tests output written");

    let d = TempDir::new("tests-link");
    let outside = TempDir::new("tests-link-target");
    let target = outside.write("x.tests.md", SIMPLE_TESTS);
    d.write("src/x.md", SIMPLE);
    symlink(&target, d.path().join("src/x.tests.md")).unwrap();
    match tree_within_5s(d.path()) {
        Ok(files) => panic!("a symlinked src/x.tests.md was accepted; tangled {:?}", relative(d.path(), files)),
        Err(e) => assert!(e.starts_with("src/x.tests.md:"), "error should start with the tests file's path: {e:?}"),
    }
    assert!(!d.path().join("tangled/x.rs").exists(), "nothing should be written when a source is refused");
}

// ---------------------------------------------------------------------------
// Claim 10: the gaps a review found are closed.
// ---------------------------------------------------------------------------

/// Whitespace that CommonMark does not allow after a closing fence (only
/// spaces and tabs are), but that Rust's `str::trim` removes.
const ODD_WHITESPACE: &[char] = &['\u{a0}', '\u{c}', '\u{b}', '\u{3000}', '\u{2003}', '\u{85}', '\u{2028}'];

#[test]
fn a_closing_fence_followed_by_odd_whitespace_is_an_error() {
    // CommonMark does not close the block at `fence + U+00A0`, so `fn hidden`
    // and `fn b` belong to code the tangler must not silently drop. Today it
    // closes there and tangles only `fn a`.
    for ws in ODD_WHITESPACE {
        let md = format!("# M\n\n```rust\nfn a(){{}}\n```{ws}\nfn hidden(){{}}\n```\n\n```rust\nfn b(){{}}\n```\n");
        refused(&md, None, &format!("closing ``` followed by {ws:?}"));
        // Tildes, and a longer closer, the same.
        let md = format!("# M\n\n~~~rust\nfn a(){{}}\n~~~~{ws}\nfn hidden(){{}}\n~~~\n\n~~~rust\nfn b(){{}}\n~~~\n");
        refused(&md, None, &format!("closing ~~~~ followed by {ws:?}"));
        // A closer with odd whitespace that is the last line: whether read as
        // a closer or not, it must not tangle.
        let md = format!("# M\n\n```rust\nfn a(){{}}\n```{ws}\n");
        refused(&md, None, &format!("last-line closer followed by {ws:?}"));
        // A prose fence closed this way would turn the rest into prose.
        let md = format!("# M\n\n```text\nnote\n```{ws}\n\n```rust\nfn b(){{}}\n```\n");
        refused(&md, None, &format!("prose closer followed by {ws:?}"));
    }
}

#[test]
fn a_fence_line_with_odd_whitespace_is_an_error() {
    // Openers too: a fence line with non-ASCII or other unusual whitespace is
    // a layout the project never uses.
    for ws in ODD_WHITESPACE {
        refused(&format!("# M\n\n```{ws}\nnote\n```\n"), Some(3), &format!("opener ``` then {ws:?}"));
        refused(&format!("# M\n\n```text{ws}\nnote\n```\n"), Some(3), &format!("opener ```text then {ws:?}"));
    }
}

#[test]
fn odd_whitespace_on_fence_lines_is_refused_in_tests_files_too() {
    // The same shape as the module case: today it tangles, dropping `t`
    // and `u`.
    let tests = "# tests\n\n```rust\nuse super::*;\n```\u{a0}\n#[test] fn t() {}\n```\n\n```rust\n#[test] fn u() {}\n```\n";
    match tangle_file(Path::new(MD), SIMPLE, Some(tests)) {
        Ok((_, t)) => panic!("closer + U+00A0 in a tests file tangled to:\n{}", t.unwrap_or_default()),
        Err(e) => assert!(e.starts_with("src/m.tests.md:"), "error should name the tests file: {e:?}"),
    }
}

#[test]
fn a_closing_fence_followed_by_spaces_still_closes() {
    // Control: spaces after a closer are allowed and ignored.
    for tail in [" ", "   "] {
        let md = format!("# M\n\n```rust\nfn a() {{}}\n```{tail}\nfn prose_only() {{}}\n\n~~~rust\nfn b() {{}}\n~~~~{tail}\n\n```text\nnote\n```{tail}\n\n```rust\nfn c() {{}}\n```\n");
        let out = accepted(&md, &format!("closers followed by {tail:?}"));
        assert_eq!(code_lines(&out), vec!["fn a() {}", "fn b() {}", "fn c() {}"], "closers followed by {tail:?}");
    }
}

#[test]
fn a_tab_after_the_fence_characters_is_an_error() {
    // Parsers disagree on whether a tab after a closer closes the fence
    // (pulldown-cmark, used by rustdoc and mdBook, does not), and the project
    // never writes one, so a tab after a fence's characters is an error on
    // any fence line, naming that line.
    for tail in ["\t", " \t ", "\t\t", "  \t"] {
        refused(&format!("# M\n\n```rust\nfn a() {{}}\n```{tail}\nfn b() {{}}\n```\n"), Some(5), &format!("rust closer ``` then {tail:?}"));
        refused(&format!("# M\n\n~~~rust\nfn a() {{}}\n~~~~{tail}\n"), Some(5), &format!("rust closer ~~~~ then {tail:?}"));
        refused(&format!("# M\n\n```text\nnote\n```{tail}\n\n```rust\nfn c() {{}}\n```\n"), Some(5), &format!("prose closer then {tail:?}"));
        refused(&format!("# M\n\n```{tail}\nnote\n```\n"), Some(3), &format!("opener ``` then {tail:?}"));
        refused(&format!("# M\n\n```text{tail}\nnote\n```\n"), Some(3), &format!("opener ```text then {tail:?}"));
        refused(&format!("# M\n\n~~~rust{tail}\nfn a() {{}}\n~~~\n"), Some(3), &format!("opener ~~~rust then {tail:?}"));
    }
    refused_in_tests("# tests\n\n```rust\nuse super::*;\n```\t\n#[test] fn t() {}\n```\n", 5, "a closer then a tab in a tests file");
    // Control: a tab inside a fence's content is content.
    let out = accepted("# M\n\n```rust\nfn a() {\n\tlet _x = 1;\n}\n```\n", "a tab inside code");
    assert_eq!(code_lines(&out), vec!["fn a() {", "\tlet _x = 1;", "}"]);
}

#[test]
fn cfg_attr_in_a_modules_code_is_an_error() {
    for (code, line) in [
        ("#[cfg_attr(test, test)]\nfn t() {}", 4),
        ("#[cfg_attr(not(test), test)]\nfn t() {}", 4),
        ("#[cfg_attr(all(), doc = \"x\")]\npub fn x() {}", 4),
        ("#[cfg_attr(all(), path = \"m.tests.rs\")]\nmod helpers;", 4),
        // Any cfg_attr, even one that names neither tests nor docs.
        ("#[cfg_attr(unix, allow(dead_code))]\npub fn x() {}", 4),
        ("#![cfg_attr(unix, allow(dead_code))]\npub fn x() {}", 4),
        ("#[ cfg_attr ( test , test ) ]\nfn t() {}", 4),
        ("pub fn x() {}\n#[cfg_attr(test, derive(Debug))]\npub struct S;", 5),
    ] {
        let md = format!("# M\n\n```rust\n{code}\n```\n");
        refused(&md, Some(line), &format!("cfg_attr in a module: {code:?}"));
    }
}

#[test]
fn a_path_qualified_test_attribute_in_a_module_is_an_error() {
    for code in [
        "#[core::prelude::v1::test]\nfn t() {}",
        "#[::core::prelude::v1::test]\nfn t() {}",
        "#[std::prelude::v1::test]\nfn t() {}",
        "#[ core :: prelude :: v1 :: test ]\nfn t() {}",
        "#[some::other::test]\nfn t() {}",
    ] {
        let md = format!("# M\n\n```rust\n{code}\n```\n");
        refused(&md, Some(4), &format!("path-qualified test attribute: {code:?}"));
    }
}

#[test]
fn attributes_whose_path_does_not_end_in_test_are_allowed() {
    // Controls: `test` as a first or middle segment, as a prefix of the last
    // segment, or inside an attribute's arguments, is not a test attribute.
    let md = "# M\n\n```rust\n#[rustfmt::skip]\npub fn a() {}\n#[test_case]\npub fn b() {}\n#[test::helper]\npub fn c() {}\n#[allow(unused)]\npub fn d() {}\n#[my::testing]\npub fn e() {}\n```\n";
    accepted(md, "attribute paths not ending in `test`");
}

#[test]
fn cfg_macro_mentioning_test_in_a_module_is_an_error() {
    for (code, line) in [
        ("pub fn x() {\n    if cfg!(test) {}\n}", 5),
        ("pub fn x() -> bool {\n    cfg!(not(test))\n}", 5),
        ("pub fn x() -> bool { cfg!(any(unix, test)) }", 4),
        ("pub fn x() -> bool { cfg ! ( test ) }", 4),
        ("pub fn x() -> bool { core::cfg!(test) }", 4),
        ("pub const T: bool = cfg!(test);", 4),
    ] {
        let md = format!("# M\n\n```rust\n{code}\n```\n");
        refused(&md, Some(line), &format!("cfg! in a module: {code:?}"));
    }
}

#[test]
fn cfg_macro_not_mentioning_test_is_allowed() {
    // Controls: cfg! on a platform or a feature, and cfg!(test) in a string
    // or a comment. In a tests file, cfg!(test) is fine.
    let md = "# M\n\n```rust\npub fn a() -> bool { cfg!(unix) }\npub fn b() -> bool { cfg!(feature = \"test-hooks\") }\npub fn c() -> bool { cfg!(not(target_os = \"linux\")) }\nconst S: &str = \"cfg!(test)\";\n// if cfg!(test) {}\n```\n";
    accepted(md, "cfg! without `test`");
    let tests = "# tests\n\n```rust\nuse super::*;\n#[test]\nfn t() { assert!(cfg!(test)); }\n```\n";
    accepted_with_tests(SIMPLE, tests, "control: cfg!(test) in a tests file");
}

#[test]
fn a_path_attribute_pointing_at_tests_in_a_module_is_an_error() {
    for code in [
        "#[path = \"m.tests.rs\"]\nmod helpers;",
        "#[path = \"../tangled/m.tests.rs\"]\npub mod helpers;",
        "#[path = \"x.tests.rs\"] mod t;",
        "#[path = \"../tests/support.rs\"]\nmod support;",
        "#[path = r\"m.tests.rs\"]\nmod helpers;",
        "#[ path = \"m.tests.rs\" ]\nmod helpers;",
    ] {
        let md = format!("# M\n\n```rust\n{code}\n```\n");
        refused(&md, Some(4), &format!("#[path] to tests in a module: {code:?}"));
    }
}

#[test]
fn path_attributes_to_tangled_modules_are_allowed() {
    // Controls: the forms `src/lib.md` and `src/main.md` use, including
    // `testlog.rs`, whose name starts with `test` but is not a tests file.
    let md = "# M\n\n```rust\n#[path = \"../tangled/layout.rs\"]\npub mod layout;\n#[path = \"../tangled/platform/mod.rs\"]\nmod platform;\n#[path = \"../tangled/testlog.rs\"]\nmod testlog;\nconst S: &str = \"#[path = \\\"m.tests.rs\\\"]\";\n```\n";
    let out = accepted(md, "#[path] to tangled modules");
    assert_eq!(code_lines(&out).len(), 7, "{out}");
}

#[test]
fn an_info_string_with_an_entity_or_a_backslash_is_an_error() {
    // CommonMark decodes entities and backslash escapes in info strings, so
    // some of these render as `rust` while the tangler reads them as prose.
    for info in ["&#114;ust", "&#x72;ust", "r&#117;st", "rus&#116;", "r\\ust", "\\rust", "rust\\", "&amp;", "text&nbsp;", "a\\b", "&"] {
        refused(&format!("# M\n\n```{info}\nfn hidden() {{}}\n```\n"), Some(3), &format!("info string {info:?}"));
        refused(&format!("# M\n\n~~~{info}\nfn hidden() {{}}\n~~~\n"), Some(3), &format!("tilde info string {info:?}"));
    }
}

#[cfg(unix)]
#[test]
fn a_directory_named_like_a_tests_file_is_an_error() {
    // Control: a regular tests file is tangled (see also claim 9).
    let d = TempDir::new("tests-dir-control");
    d.write("src/b.md", SIMPLE);
    d.write("src/b.tests.md", SIMPLE_TESTS);
    let files = tangle_tree(d.path()).expect("control: a regular tests file tangles");
    assert!(relative(d.path(), files).contains(&PathBuf::from("tangled/b.tests.rs")), "control: tests output written");

    // An empty directory, and one holding a non-Markdown file.
    for inside in [None, Some("notes.txt")] {
        let d = TempDir::new("tests-dir");
        d.write("src/b.md", SIMPLE);
        fs::create_dir_all(d.path().join("src/b.tests.md")).unwrap();
        if let Some(f) = inside {
            d.write(&format!("src/b.tests.md/{f}"), "x\n");
        }
        match tree_within_5s(d.path()) {
            Ok(files) => panic!("a directory src/b.tests.md (holding {inside:?}) was accepted; tangled {:?}", relative(d.path(), files)),
            Err(e) => assert!(e.starts_with("src/b.tests.md: "), "error should be `src/b.tests.md: …`: {e:?}"),
        }
        assert!(!d.path().join("tangled/b.rs").exists(), "nothing should be written when a source is refused");
    }
}

// ---------------------------------------------------------------------------
// Claim 11: the gaps a second review found are closed.
// ---------------------------------------------------------------------------

/// Wraps `code` in a module with one `rust` block starting at line 4.
fn in_block(code: &str) -> String {
    format!("# M\n\n```rust\n{code}\n```\n")
}

#[test]
fn cfg_macro_with_any_delimiter_mentioning_test_is_an_error() {
    for (code, line) in [
        ("pub fn x() -> bool { cfg![test] }", 4),
        ("pub fn x() -> bool { cfg!{test} }", 4),
        ("pub fn x() -> bool {\n    cfg![not(test)]\n}", 5),
        ("pub fn x() -> bool { cfg!{any(unix, test)} }", 4),
        ("pub fn x() -> bool { cfg ! [ test ] }", 4),
        ("pub fn x() -> bool { core::cfg![test] }", 4),
    ] {
        refused(&in_block(code), Some(line), &format!("cfg! with brackets or braces in a module: {code:?}"));
    }
    // Control: the same delimiters around a predicate without `test`.
    let out = accepted(&in_block("pub fn a() -> bool { cfg![unix] }\npub fn b() -> bool { cfg!{unix} }"), "cfg![unix] and cfg!{unix}");
    assert_eq!(code_lines(&out).len(), 2, "{out}");
}

#[test]
fn a_path_attribute_with_a_backslash_or_any_case_of_tests_is_an_error() {
    for code in [
        // Escapes, which the compiler decodes and a plain search does not.
        "#[path = \"m.te\\x73ts.rs\"]\nmod helpers;",
        "#[path = \"m.\\u{74}ests.rs\"]\nmod helpers;",
        "#[path = \"..\\\\tangled\\\\layout.rs\"]\nmod layout;",
        "#[path = r\"..\\tangled\\layout.rs\"]\nmod layout;",
        // `tests` in any case.
        "#[path = \"x.Tests.rs\"]\nmod helpers;",
        "#[path = \"x.TESTS.rs\"]\nmod helpers;",
        "#[path = \"../Tests/support.rs\"]\nmod support;",
    ] {
        refused(&in_block(code), Some(4), &format!("#[path] in a module: {code:?}"));
    }
    // Controls: the forms the real sources use.
    let out = accepted(&in_block("#[path = \"../tangled/testlog.rs\"]\nmod testlog;\n#[path = \"../tangled/layout.rs\"]\npub mod layout;"), "#[path] to testlog.rs and layout.rs");
    assert_eq!(code_lines(&out).len(), 4, "{out}");
}

#[test]
fn include_macros_naming_tests_in_a_module_are_errors() {
    for (code, line) in [
        ("include!(\"m.tests.rs\");", 4),
        ("include!(\"../tangled/m.tests.rs\");", 4),
        ("pub fn x() {}\ninclude!(\"x.Tests.rs\");", 5),
        ("const S: &str = include_str!(\"../tests/fixture.txt\");", 4),
        ("const S: &str = include_str!(\"TESTS.txt\");", 4),
        ("const B: &[u8] = include_bytes!(\"../tests/fixture.bin\");", 4),
        ("const B: &[u8] = include_bytes!(\"x.tests.bin\");", 4),
        ("include ! ( \"m.tests.rs\" );", 4),
    ] {
        refused(&in_block(code), Some(line), &format!("include macro naming tests in a module: {code:?}"));
    }
    // Controls: the stub roots' form (sanity only: those roots are not
    // Markdown), and the asset includes `src/views.md` uses.
    let md = in_block("include!(\"../../tangled/main.rs\");\nconst P: &[u8] = include_bytes!(\"../assets/chrome/pane.html\");\nconst T: &str = include_str!(\"../assets/terminal/terminal.html\");\nconst S: &str = \"include!(\\\"m.tests.rs\\\")\";");
    assert_eq!(code_lines(&accepted(&md, "include macros not naming tests")).len(), 4);
}

#[test]
fn include_macros_and_path_with_a_computed_argument_are_errors() {
    // An argument that is not exactly one string literal could spell a tests
    // path out of sight of the check, so it is refused whatever it names.
    for (code, line) in [
        ("include!(concat!(\"m.\", \"tests.rs\"));", 4),
        ("include!(concat!(\"../tangled/\", \"layout.rs\"));", 4),
        ("const S: &str = include_str!(concat!(env!(\"OUT_DIR\"), \"/x.txt\"));", 4),
        ("const S: &str = include_str!(env!(\"FIXTURE\"));", 4),
        ("const B: &[u8] = include_bytes!(my_path!());", 4),
        ("const B: &[u8] = include_bytes![concat!(\"a\", \"b\")];", 4),
        ("const B: &[u8] = include_bytes!{concat!(\"a\", \"b\")};", 4),
        ("const S: &str = include_str!(PATH);", 4),
        ("const S: &str = include_str!(\"a.txt\", \"b.txt\");", 4),
        ("include!();", 4),
        ("pub fn x() {}\ninclude ! ( concat ! ( \"m.\" , \"rs\" ) );", 5),
    ] {
        refused(&in_block(code), Some(line), &format!("include macro with a computed argument: {code:?}"));
    }
    for code in [
        "#[path = concat!(\"m.\", \"tests.rs\")]\nmod helpers;",
        "#[path = concat!(\"../tangled/\", \"layout.rs\")]\nmod layout;",
        "#[path = p!()]\nmod helpers;",
        "#[path = PATH]\nmod helpers;",
        "#[path = \"../tangled/\" \"layout.rs\"]\nmod layout;",
        "#[ path = concat ! ( \"a\" , \"b\" ) ]\nmod helpers;",
    ] {
        refused(&in_block(code), Some(4), &format!("#[path] with a computed argument: {code:?}"));
    }
    // Controls: single literals tangle, as does `concat!` outside an
    // include, and the computed forms written in a string.
    let md = in_block("const P: &[u8] = include_bytes!(\"../assets/chrome/pane.html\");\n#[path = \"../tangled/layout.rs\"]\npub mod layout;\nconst C: &str = concat!(\"a\", \"b\");\nconst S: &str = \"include!(concat!(\\\"m.\\\", \\\"tests.rs\\\"))\";");
    assert_eq!(code_lines(&accepted(&md, "single-literal include_bytes! and #[path]")).len(), 5);
}

#[test]
fn cfg_mentioning_doctest_in_a_module_is_an_error() {
    for (code, line) in [
        ("#[cfg(doctest)]\npub fn helper() {}", 4),
        ("#[cfg(not(doctest))]\npub fn real() {}", 4),
        ("#[cfg(any(unix, doctest))]\npub struct S;", 4),
        ("#[cfg(doctest)]\nmod helpers {}", 4),
        ("#![cfg(not(doctest))]\npub fn x() {}", 4),
        ("pub fn x() -> bool { cfg!(doctest) }", 4),
        ("pub fn x() -> bool { cfg!(not(doctest)) }", 4),
    ] {
        refused(&in_block(code), Some(line), &format!("cfg mentioning doctest in a module: {code:?}"));
    }
    // Controls: `doctest` in a string, a comment, and a feature name.
    let md = in_block("const S: &str = \"#[cfg(doctest)]\";\n// #[cfg(doctest)] in a comment\n#[cfg(feature = \"doctest-extras\")]\npub fn x() {}");
    accepted(&md, "doctest outside a cfg predicate");
}

#[test]
fn cfg_attr_in_a_tests_files_code_is_an_error() {
    for (code, line) in [
        ("#[cfg_attr(test, test)]\nfn t() {}", 5),
        ("#[cfg_attr(unix, allow(dead_code))]\nfn helper() {}", 5),
        ("#![cfg_attr(unix, allow(dead_code))]\nfn helper() {}", 5),
        ("#[test]\n#[cfg_attr(unix, ignore)]\nfn t() {}", 6),
    ] {
        let tests = format!("# tests\n\n```rust\nuse super::*;\n{code}\n```\n");
        refused_in_tests(&tests, line, &format!("cfg_attr in a tests file: {code:?}"));
    }
    // Control: plain attributes in a tests file, and cfg_attr in its prose.
    let tests = "# tests\n\nNo `#[cfg_attr(...)]` here.\n\n```rust\nuse super::*;\n#[cfg(unix)]\n#[allow(dead_code)]\nfn helper() {}\n#[test]\n#[ignore]\nfn t() { x(); }\n```\n";
    accepted_with_tests(SIMPLE, tests, "control: plain attributes in a tests file");
}

// The indentation rule. The project never indents Markdown four or more
// columns outside a fence, so the tangler does not follow CommonMark's list
// state: outside a fence, a non-blank line whose leading whitespace reaches
// column 4 (a tab reaching the next multiple of four), once `>` markers (each
// with one optional following space) and list markers (each with exactly one
// following space) are stripped, is an error. The one exception is a wrapped
// list item: a line directly after a list-item line or its wrapped lines (no
// blank line between) whose indentation equals that item's text column, the
// column where its text begins after the marker and its spaces. A tab before
// non-blank text is an error; whitespace-only lines are fine.

/// `body` at line 3 of a module, then a `rust` block that must be the only
/// code. A line `k` of `body` is line `k + 2` of the module.
fn around(body: &str) -> String {
    format!("# M\n\n{body}\n\n```rust\nfn shown() {{}}\n```\n")
}

#[test]
fn an_indented_line_outside_a_fence_is_an_error() {
    // (body, line of `body` the error must name, what it is)
    for (body, line, why) in [
        // Indented code blocks, after a blank line or a block.
        ("Prose.\n\n    fn hidden() {}", 3, "four spaces after a blank line"),
        ("Prose.\n\n        fn hidden() {}", 3, "eight spaces after a blank line"),
        ("    fn hidden() {}", 1, "four spaces after a heading"),
        ("Prose.\n\n    let a = 1;\n    let b = 2;", 3, "two indented lines: the first is named"),
        ("```rust\nfn a() {}\n```\n\n    fn hidden() {}", 5, "after a closing fence"),
        ("> A quote.\n\n    fn hidden() {}", 3, "after a blockquote"),
        // With no blank line before: a paragraph's indented line.
        ("para\n    x", 2, "four spaces right after a paragraph line"),
        ("A paragraph\n    continued lazily, with no blank line.", 2, "an indented lazy paragraph line"),
        // Gaps the review found in the old list-state rule.
        ("Title\n===\n    x", 3, "after a setext heading (===)"),
        ("Title\n---\n\n    x", 4, "after a setext heading (---) and a blank line"),
        ("* * *\n    x", 2, "after a thematic break `* * *`"),
        ("- - -\n    x", 2, "after a thematic break `- - -`"),
        ("***\n    x", 2, "after a thematic break `***`"),
        ("***\n\n    x", 3, "after `***` and a blank line"),
        ("- a\n\n      x", 3, "code inside a list item (six spaces)"),
        ("-     x", 1, "code right after a list marker (five spaces)"),
        ("1.     x", 1, "code right after an ordered marker (five spaces)"),
        (">     x", 1, "code after `>` (five spaces)"),
        ("> a\n>\n>     x", 3, "code in a blockquote after a blank quoted line"),
        ("> > x\n>\n> >     x", 3, "code in a nested blockquote"),
        ("- a\nlazy\n\n    x", 4, "after a lazy line that ends a list"),
        ("- a\n\n Para.\n\n    x", 5, "after a dedent that ends a list"),
        ("- item\nlazy line\n\n    item para", 4, "a continuation paragraph after a lazy line"),
        // List continuation paragraphs and over-indented items.
        ("- a\n\n    para", 3, "a list continuation paragraph"),
        ("1. a\n\n    para", 3, "an ordered list continuation paragraph"),
        ("- a\n  wrapped.\n\n    para", 4, "a continuation paragraph after a wrapped item"),
        ("- a\n    continuation", 2, "a wrap deeper than the item's text column (2)"),
        ("- a\n  b\n    c", 3, "a wrap deeper than the item's text column, after a wrap"),
        ("- a\n    - b", 2, "a nested item indented four spaces"),
        ("- a\n  - b\n      - c", 3, "a third-level item at six spaces"),
        // Tabs.
        ("\tx", 1, "a tab at the start of a line"),
        ("para\n\tx", 2, "a tab right after a paragraph line"),
        ("- a\n\tb", 2, "a tab-indented wrap"),
        ("  \tx", 1, "spaces then a tab"),
    ] {
        refused(&around(body), Some(line + 2), &format!("{why}: {body:?}"));
    }
    // In a tests file too.
    refused_in_tests("# tests\n\nProse.\n\n    #[test] fn hidden() {}\n", 5, "indented code block in a tests file");
    refused_in_tests("# tests\n\n- a\n\n    para\n", 5, "list continuation paragraph in a tests file");
}

#[test]
fn a_wrapped_list_item_at_its_text_column_is_fine_and_nothing_else_at_4_plus() {
    // The real source's shape (src/address.md:187-189): a nested item whose
    // text begins at column 4, wrapped at column 4.
    let wrap = "- no label is empty, and\n  - for an IPv4 host, four numbers;\n  - for a name, a loopback name, or more than one label and\n    some letter in it.";
    assert_eq!(code_lines(&accepted(&around(wrap), "wrap at the text column")), vec!["fn shown() {}"]);
    for (body, why) in [
        ("  - nested item\n    wrap one\n    wrap two", "two wraps at the text column (4)"),
        ("-   item\n    wrap", "item text at column 4 after `-` and three spaces"),
        ("10. item\n    wrap", "ordered item whose text begins at column 4"),
        ("> - a\n>   - nested item\n>     wrap", "a wrap at the text column inside a blockquote"),
    ] {
        assert_eq!(code_lines(&accepted(&around(body), why)), vec!["fn shown() {}"], "{why}");
    }
    // The same wrap one column deeper is an error.
    refused(
        &around("  - for a name, a loopback name, or more than one label and\n     some letter in it."),
        Some(4),
        "a wrap one column deeper than the text column",
    );
    // The same line after a blank line is an error.
    refused(
        &around("  - for a name, a loopback name, or more than one label and\n\n    some letter in it."),
        Some(5),
        "the wrap after a blank line",
    );
    // After a paragraph rather than a list item, an error.
    refused(&around("A paragraph line.\n    some letter in it."), Some(4), "four spaces after a paragraph");
}

#[test]
fn lines_indented_less_than_four_columns_are_fine() {
    // Controls, each followed by a rust block that must still be the only code.
    for (body, why) in [
        ("Prose.\n\n x", "one space"),
        ("Prose.\n\n  x", "two spaces"),
        ("Prose.\n\n   Three spaces is still a paragraph.", "three spaces after a blank line"),
        ("para\n   x", "three spaces right after a paragraph"),
        ("- a\n  - b", "a nested item at two spaces"),
        ("1. a\n   - b", "a nested item at three spaces"),
        ("- a\n  - b\n    - c", "a third level whose indent equals the parent's text column"),
        ("- a\n  continuation", "a wrap at the item's text column (2)"),
        ("- An item\n  wrapped.\n\n  Its second paragraph.", "a continuation paragraph at two spaces"),
        ("-  a", "two spaces after a marker"),
        ("-   a", "three spaces after a marker"),
        ("-    x", "four spaces after a marker: three after the one stripped"),
        ("1.    x", "four spaces after an ordered marker"),
        (">    x", "four spaces after `>`: three after the one stripped"),
        ("> > x", "a nested blockquote"),
        ("Prose.\n\n    \n\nMore prose.", "a line of spaces only"),
        ("Prose.\n\t\nMore prose.", "a line holding only a tab"),
        ("Prose.\n \t  \nMore prose.", "a line of spaces and tabs only"),
    ] {
        assert_eq!(code_lines(&accepted(&around(body), why)), vec!["fn shown() {}"], "{why}");
    }
}

#[test]
fn any_indentation_inside_a_fence_is_fine() {
    // In a rust fence, indented lines (after a blank line, eight spaces, a
    // tab) are code, kept as written.
    let out = accepted("# M\n\n```rust\nfn a() {\n\n    let _x = 1;\n        let _y = 2;\n\tlet _z = 3;\n}\n```\n", "indented code inside a rust fence");
    assert_eq!(code_lines(&out), vec!["fn a() {", "    let _x = 1;", "        let _y = 2;", "\tlet _z = 3;", "}"]);
    // In a prose fence, they are prose.
    let md = around("```text\nshown\n\n    four spaces\n        eight spaces\n\ta tab\n```\n\n~~~\n    under tildes\n~~~");
    assert_eq!(code_lines(&accepted(&md, "indented lines inside prose fences")), vec!["fn shown() {}"]);
}

#[test]
fn a_two_backtick_rust_fence_typo_is_an_error() {
    for (md, line) in [
        ("# M\n\n``rust\nfn hidden() {}\n``\n", 3),
        ("# M\n\nProse.\n\n``rust\nfn hidden() {}\n``\n\n```rust\nfn shown() {}\n```\n", 5),
        ("# M\n\n``rust,ignore\nfn hidden() {}\n``\n", 3),
    ] {
        refused(md, Some(line), &format!("two-backtick fence typo: {md:?}"));
    }
    refused_in_tests("# tests\n\n``rust\n#[test] fn hidden() {}\n``\n", 3, "two-backtick fence typo in a tests file");
    // Controls: inline code at the start of a line, and the typo shown inside a fence.
    let md = "# M\n\n`rust` is the info string.\n\n````text\n``rust\n````\n\n```rust\nfn shown() {}\n```\n";
    assert_eq!(code_lines(&accepted(md, "single backtick and typo inside a fence")), vec!["fn shown() {}"]);
}

#[test]
fn a_two_character_fence_typo_is_an_error_in_any_container() {
    for opener in [
        "- ``rust",
        "* ``rust",
        "1. ``rust",
        "- ``rust,ignore",
        "> ``rust",
        ">``rust",
        "> - ``rust",
        " ``rust",
        "  ``rust",
        "   ``rust",
        "~~rust",
        "~~Rust",
        "- ~~rust",
        "> ~~rust",
        "  ~~rust",
    ] {
        let close = if opener.contains('~') { "~~" } else { "``" };
        let md = format!("# M\n\nProse.\n\n{opener}\nfn hidden() {{}}\n{close}\n\n```rust\nfn shown() {{}}\n```\n");
        refused(&md, Some(5), &format!("fence typo {opener:?}"));
    }
    // Controls: inline code and strikethrough at the start of a line, plain
    // and in containers.
    for body in [
        "``rust`` is inline code.",
        "- ``rust`` is inline code in an item.",
        "> ``rust`` is inline code in a quote.",
        "  ``rust`` after two spaces.",
        "~~rust~~ text is struck through.",
        "- ~~rust~~ struck in an item.",
    ] {
        assert_eq!(code_lines(&accepted(&around(body), body)), vec!["fn shown() {}"], "{body:?}");
    }
}

// ---------------------------------------------------------------------------
// The real sources follow every rule above.
// ---------------------------------------------------------------------------

fn real_sources(dir: &Path, out: &mut Vec<PathBuf>) {
    for entry in fs::read_dir(dir).unwrap() {
        let entry = entry.unwrap();
        let kind = entry.file_type().unwrap();
        let path = entry.path();
        if kind.is_dir() {
            real_sources(&path, out);
        } else if kind.is_file() && path.extension().is_some_and(|e| e == "md") && !path.to_string_lossy().ends_with(".tests.md") {
            out.push(path);
        }
    }
}

#[test]
fn every_real_source_tangles() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let mut modules = Vec::new();
    real_sources(&root.join("src"), &mut modules);
    modules.sort();
    // Control: the walk found the modules, with and without tests files.
    assert!(modules.len() >= 15, "found only {} modules", modules.len());
    let mut with_tests = 0;
    let mut errors = Vec::new();
    for path in &modules {
        let rel = path.strip_prefix(root).unwrap();
        let text = fs::read_to_string(path).unwrap();
        let tests_path = path.with_file_name(format!("{}.tests.md", path.file_stem().unwrap().to_string_lossy()));
        let tests = fs::read_to_string(&tests_path).ok();
        with_tests += tests.is_some() as usize;
        if let Err(e) = tangle_file(rel, &text, tests.as_deref()) {
            errors.push(e);
        }
    }
    assert!(with_tests >= 9, "found only {with_tests} tests files");
    assert!(errors.is_empty(), "real sources the tangler refuses:\n{}", errors.join("\n"));
}

// ---------------------------------------------------------------------------
// Claim 12: the gaps a fourth review found are closed. Each refusal must be
// an error naming the path and a line of the layout, never a panic.
// `tests/commonmark_agreement.rs` holds the same cases, and any document the
// tangler accepts, to a real CommonMark parser.
// ---------------------------------------------------------------------------

/// Tangles `around(body)` and returns what is wrong, if anything: a panic,
/// an acceptance, or an error that is not `src/m.md:<line>: <message>` with
/// a line of `body` (line `k` of `body` is line `k + 2` of the module). A
/// panic is caught, so one case's panic does not hide the others.
fn refusal_problem(body: &str) -> Option<String> {
    let md = around(body);
    let lines = 3..=body.lines().count() + 2;
    let result = std::panic::catch_unwind(|| tangle_file(Path::new(MD), &md, None));
    match result {
        Err(p) => {
            let msg = p.downcast_ref::<String>().cloned().or_else(|| p.downcast_ref::<&str>().map(|s| s.to_string())).unwrap_or_default();
            Some(format!("{body:?}: the tangler panicked: {msg}"))
        }
        Ok(Ok((out, _))) => Some(format!("{body:?}: expected an error, but it tangled to:\n{out}")),
        Ok(Err(e)) => {
            let parsed = e.strip_prefix("src/m.md:").and_then(|rest| rest.split_once(": ")).and_then(|(n, msg)| Some((n.parse::<usize>().ok()?, msg)));
            match parsed {
                Some((n, msg)) if lines.contains(&n) && !msg.trim().is_empty() => None,
                Some((n, _)) => Some(format!("{body:?}: the error names line {n}, outside lines {lines:?} of the layout: {e:?}")),
                None => Some(format!("{body:?}: the error is not src/m.md:<line>: <message>: {e:?}")),
            }
        }
    }
}

fn all_refused(bodies: &[String], why: &str) {
    let problems: Vec<String> = bodies.iter().filter_map(|b| refusal_problem(b)).collect();
    assert!(problems.is_empty(), "{why}: {} of {} cases fail:\n\n{}", problems.len(), bodies.len(), problems.join("\n\n"));
}

/// `body` with every line inside a blockquote (`> `).
fn quoted(body: &str) -> String {
    body.lines().map(|l| format!("> {l}")).collect::<Vec<_>>().join("\n")
}

#[test]
fn a_second_container_marker_on_a_line_is_held_to_the_indentation_rule() {
    // A list item or blockquote opened after another marker on the same line,
    // whose text is then indented four more columns: an indented code block
    // in CommonMark.
    let bodies: Vec<String> = ["- >     fn hidden(){}", "- -     fn hidden(){}", "1. >     fn hidden(){}", "> - >     fn hidden(){}"].iter().map(|s| s.to_string()).collect();
    all_refused(&bodies, "a second marker on one line");
}

#[test]
fn a_marker_on_a_wrapped_or_nested_line_is_held_to_the_indentation_rule() {
    let mut bodies: Vec<String> = ["- a\n  - b\n    >     fn hidden(){}", "10. a\n    >     fn hidden(){}", "-    a\n     >     fn hidden(){}"].iter().map(|s| s.to_string()).collect();
    let in_quotes: Vec<String> = bodies.iter().map(|b| quoted(b)).collect();
    bodies.extend(in_quotes);
    all_refused(&bodies, "a marker at an item's text column, then four more columns");
}

#[test]
fn a_thematic_break_or_setext_underline_is_not_a_list_item() {
    // `-   - -` and `*    * * *` are thematic breaks, and `-   ` under a
    // paragraph line is a setext underline, not list items: the indented
    // line after them is an indented code block, not a wrap.
    let bodies: Vec<String> = ["para\n\n-   - -\n    fn hidden(){}", "para\n\n*    * * *\n     fn hidden(){}", "Title\n-   \n    fn hidden(){}"].iter().map(|s| s.to_string()).collect();
    all_refused(&bodies, "a thematic break or setext underline taken for a list item");
}

#[test]
fn whitespace_other_than_a_space_or_tab_after_a_list_marker_does_not_panic() {
    // CommonMark needs a space or a tab after a list marker, so each of these
    // is a paragraph. Refusing it is fine; accepting it is fine only if no
    // code comes out (and `tests/commonmark_agreement.rs` holds the output to
    // CommonMark). A panic is a failure.
    let mut problems = Vec::new();
    for body in ["-\u{a0}a", "-\u{0b}a", "1.\u{2003}a", "*\u{3000}a", "-\u{a0}    fn hidden(){}"] {
        let md = around(body);
        match std::panic::catch_unwind(|| tangle_file(Path::new(MD), &md, None)) {
            Err(p) => {
                let msg = p.downcast_ref::<String>().cloned().or_else(|| p.downcast_ref::<&str>().map(|s| s.to_string())).unwrap_or_default();
                problems.push(format!("{body:?}: the tangler panicked: {msg}"));
            }
            Ok(Ok((out, _))) => {
                if code_lines(&out) != vec!["fn shown() {}"] {
                    problems.push(format!("{body:?}: accepted, with code other than fn shown:\n{out}"));
                }
            }
            Ok(Err(e)) => {
                if refusal_problem(body).is_some() {
                    problems.push(format!("{body:?}: refused, but not as src/m.md:<line>: <message> on a line of the layout: {e:?}"));
                }
            }
        }
    }
    assert!(problems.is_empty(), "{}", problems.join("\n\n"));
}

#[test]
fn html_inside_a_container_is_an_error() {
    let bodies: Vec<String> = ["- <!--\n  fn hidden(){}\n  -->", "> <!--\n> fn hidden(){}\n> -->", "1. <div>\n   fn hidden(){}\n   </div>", "- > <!-- note -->"].iter().map(|s| s.to_string()).collect();
    all_refused(&bodies, "HTML in a list item or blockquote");
}

#[test]
fn ordinary_lists_wraps_and_nested_containers_stay_fine() {
    // Controls for claim 12: wraps at the text column, two-space nesting,
    // and a second marker on a line followed by one space.
    for body in [
        "- a\n  wrapped",
        "- a\n  wrapped\n  again",
        "- a\n  - b\n    - c",
        "- a\n  - b\n    wrapped",
        "1. a\n   - b\n     wrapped",
        "10. a\n    wrapped",
        "> - a\n>   - b\n>     wrapped",
        "- > a quote in an item",
        "- - a nested item on one line",
        "1. - a nested item on one line",
        "> - a\n>   wrapped",
        "- a\n  > a quote in an item",
        "para\n\n- - -\n\nMore prose.",
        "Title\n---\n\nprose",
    ] {
        assert_eq!(code_lines(&accepted(&around(body), body)), vec!["fn shown() {}"], "{body:?}");
    }
}

// ---------------------------------------------------------------------------
// Claim 13: no `<` that could begin HTML, anywhere outside fences. Outside
// fences, a `<` followed by an ASCII letter, `!`, `?` or `/` is an error,
// inside backtick code spans as well: there is no span pairing, since the
// tangler cannot tell where CommonMark's spans, links and table cells begin
// and end. That refuses inline HTML (`<title>`, `<details>`, comments),
// autolinks (`<https://…>`, `<me@example.com>`) and spans such as
// `Vec<u8>`; write `Vec` of `u8`, or put the code in a fence. A `<`
// followed by anything else (a space, `=`, `-`, a digit, `_`, the end of the
// line) is fine, as is an entity such as `&lt;`.
// ---------------------------------------------------------------------------

#[test]
fn inline_html_in_prose_is_an_error() {
    let bodies: Vec<String> = [
        "The page sets its <title> from the URL.",
        "See <details> below.",
        "A note <!-- spanning\ntwo lines --> here.",
        "A word in <b>bold</b>, mid-line.",
        "An end tag </p> mid-line.",
        "An instruction <?php echo 1; ?> mid-line.",
        "A declaration <!DOCTYPE html> mid-line.",
        "Code then a tag: `a` <span hidden>x</span> `c`.",
        "- an item with <span>x</span>",
        "> a quote with <b>b</b>",
        "- > nested <i>x</i>",
        "A wrapped paragraph whose second line\nholds <details> mid-line.",
        "An autolink <https://example.com/> mid-line.",
        "<https://example.com/> at the start.",
        "Mail <me@example.com> mid-line.",
        "An escaped \\<b> is refused too.",
        "&#96;<b>`",
    ]
    .iter()
    .map(|s| s.to_string())
    .collect();
    all_refused(&bodies, "inline HTML in prose");
    refused_in_tests("# tests\n\nSee <details> below.\n", 3, "inline HTML in a tests file");
}

#[test]
fn lt_in_a_code_span_is_an_error() {
    let bodies: Vec<String> = [
        // Spans in prose, headings, lists and quotes.
        "A `Vec<u8>` in a span.",
        "A `<b>` in a span.",
        "A ``a<b>c`` span with two backticks.",
        "A `<!-- not a comment -->` in a span.",
        "A closure `|x: Vec<u8>| x.len()` here.",
        "# Heading `Vec<u8>`",
        "Title `<b>`\n---",
        "- item `Vec<u8>`\n  wrap `Box<T>`",
        "- a `<b>` in code, mid-line",
        "> a `<b>` in a quote",
        "*`<b>`*",
        // Spans in GFM tables.
        "| `Vec<u8>` | b |\n|---|---|",
        "| h | i |\n|---|---|\n| `a | <x> b` |",
        "h | i\n--|--\n`a | <x> b`",
        "`|` `<b>`\n--|--",
        "`a|b` `<c>`\n--|--",
        "h | `|` `<b>`\n--|--|--",
        "x | y\n--|--\n`|` `<b>` | z",
        "| `a\\|b` | `<c>` |\n|--|--|",
        // Link destinations and titles that open or close a span.
        "[a](x \"`\") <b>`",
        "[a](`) <b>`",
        "[a](<`>) <b>`",
        "![a](`) <b>`",
        "[a]: <`> \"<b>`\"",
        "[a](x\n\"`\") <b>`",
        "[a]\n\n[a]: `\n`<b>`",
        "[a](u '`') <b>`",
        "[a](u (`)) <b>`",
        "[r][`] <b>`\n\n[`]: /u",
        "See [a](`) <span hidden>secret</span> `.",
        "[a](<b`>) `<c>`",
        // Backticks left open across lines the tangler and CommonMark read
        // differently.
        "a `\n#b `<x>` c",
        "a `\n2. b `<x>` c",
        "> a `\nb `<x>` c",
        "[a]: /u '`'\nb `\n`<x>` c",
        // Autolinks and strikethrough around spans.
        "www.example.com/`<b>`",
        "https://x.com/a`b <c>`",
        "~~`<b>`~~ and ~~a`~~ `<c>`",
    ]
    .iter()
    .map(|s| s.to_string())
    .collect();
    all_refused(&bodies, "`<` then a letter, `!`, `?` or `/`, in a code span");
}

/// Asserts that every `around(body)` tangles to just `fn shown`, reporting
/// every body that does not rather than only the first.
fn all_accepted(bodies: &[&str], why: &str) {
    let problems: Vec<String> = bodies
        .iter()
        .filter_map(|b| match std::panic::catch_unwind(|| accepted(&around(b), b)) {
            Ok(out) if code_lines(&out) == vec!["fn shown() {}"] => None,
            Ok(out) => Some(format!("{b:?}: tangled to unexpected code:\n{out}")),
            Err(p) => Some(p.downcast_ref::<String>().cloned().unwrap_or_else(|| format!("{b:?}: panicked"))),
        })
        .collect();
    assert!(problems.is_empty(), "{why}: {} of {} controls fail:\n\n{}", problems.len(), bodies.len(), problems.join("\n\n"));
}

#[test]
fn angle_brackets_that_cannot_begin_html_are_fine() {
    // Controls: `<` followed by a space, `=`, `-`, a digit or `_`; a `<` at
    // the end of a line followed by a letter on the next line (CommonMark
    // does not read `<` and a newline as HTML); entities; spans without `<`.
    all_accepted(&[
        "So a < b in prose.",
        "Then x <= y and y < 3.",
        "An arrow <- and <-> here.",
        "Less than <3 or <10.",
        "A name like <_x stays prose.",
        "A lone < at the end <",
        "- an item where a < b",
        "> a quote where 1 < 2",
        "Use `a < b || c` here.",
        "a <\ndiv> b",
        "a `x` <\n/b> b",
        "x <\n!-- c --> d",
        "> a <\n> b",
        "&lt;b&gt; is an entity.",
        "A `Vec` of `u8`.",
    ], "angle brackets that cannot begin html are fine");
}

// ---------------------------------------------------------------------------
// Claim 14: footnote definitions. A line whose text after its containers
// starts with `[^` and holds `]:` anywhere is an error, since the project
// never writes one (a GFM renderer can open a rust fence inside it), and an
// escaped `]` in the label (`[^a\]]:`) still makes a definition. `[^`
// elsewhere, or with no `]:` on the line, is fine.
// ---------------------------------------------------------------------------

#[test]
fn a_footnote_definition_is_an_error() {
    let bodies: Vec<String> = [
        "[^1]: a note",
        "[^a]: x `\ny z",
        "#[^1]: a\n[^1]: ~~~rust",
        "[^1]:\n    fn hidden(){}",
        "> [^1]: a quoted note",
        "- [^1]: a note in an item",
        "  [^note]: indented two spaces",
        "[^a-z]: looks like a class, but defines a footnote",
        // An escaped `]` in the label: GFM still reads a definition. Any
        // line whose text after its containers starts with `[^` and holds
        // `]:` is an error.
        "[^a\\]]: -     fn hidden(){}",
        "[^a\\]]: >     fn hidden(){}",
        "[^a\\]]: ```rust",
        "[^a\\]]: ```rust\nfn hidden(){}",
        "[^a\\]b]: x",
        "[^\\\\\\]]: -     fn hidden(){}",
        "> [^a\\]]: ```rust",
        "- [^a\\]]: x",
        "[^x\\]: y]: ```rust",
    ]
    .iter()
    .map(|s| s.to_string())
    .collect();
    all_refused(&bodies, "a footnote definition");
    // A rust fence inside a footnote definition must not tangle.
    assert!(
        refusal_problem("#[^1]: a\n[^1]: ~~~rust\nfn hidden(){}\n~~~").is_none(),
        "a rust fence inside a footnote definition must be refused"
    );
}

#[test]
fn footnote_marks_and_brackets_that_are_not_definitions_are_fine() {
    all_accepted(&[
        "A note[^1] mid-line.",
        "Text with [^1]: mid-line.",
        "[^1]",
        "[^1] at the start, with no colon.",
        "regex [^a-z] here",
        "a wrapped line\n[^a-z] starts this one",
        "a wrapped line\n[^a-z] and [b] but no colon after a bracket",
        "- an item\n  [^a-z] wraps it",
    ], "footnote marks and brackets that are not definitions are fine");
}
