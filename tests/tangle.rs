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
    module(md).unwrap_or_else(|e| panic!("{why}: expected it to tangle, got error {e:?}"))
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

#[test]
fn html_comment_without_rust_is_fine() {
    let md = "# M\n\n<!-- just a note -->\n\n```rust\nfn shown() {}\n```\n";
    assert_eq!(code_lines(&accepted(md, "comment with no code")), vec!["fn shown() {}"]);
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
    let (m, t) = tangle_file(Path::new(MD), md, Some(tests)).expect("tangles");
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
