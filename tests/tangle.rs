//! Tests for the literate-source tangler (D52, D61): each rule and each
//! guarantee of `tangle/tangle.rs` is tested once, by a test that fails when
//! that rule is broken. `build.rs` includes the tangler with `#[path]`; this
//! file includes it the same way and tests its two entry points:
//!
//! - `tangle_file(md_path, md_text, tests_text)` turns one Markdown module
//!   (and its tests file, if any) into Rust, or returns
//!   `"<path>:<line>: <message>"`.
//! - `tangle_tree(package_root)` tangles every Markdown source under `src/`
//!   into `tangled/`, removes stale generated files, and returns the files it
//!   wrote.
//!
//! Each refusal has a control beside it that tangles, so a tangler that
//! refused everything would fail too. The rules guard against honest
//! mistakes; deliberate evasion is left to review, so it is not tested here.
//! Markdown layout is not checked here either: `tests/commonmark_agreement.rs`
//! holds every real source to a real CommonMark parser instead.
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
const SIMPLE: &str = "# M\n\n```rust\npub fn x() {}\n```\n";
const SIMPLE_TESTS: &str = "# tests\n\n```rust\nuse super::*;\n#[test] fn t() { x(); }\n```\n";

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
    match tangle_file(Path::new(MD), md, None) {
        Ok((m, t)) => {
            assert!(t.is_none(), "{why}: no tests text was given, so none should come back");
            m
        }
        Err(e) => panic!("{why}: expected it to tangle, got error {e:?}"),
    }
}

/// Like `accepted`, for a module with a tests text: returns both outputs.
fn accepted_with_tests(md: &str, tests: &str, why: &str) -> (String, String) {
    match tangle_file(Path::new(MD), md, Some(tests)) {
        Ok((m, t)) => (m, t.expect("tests text given, so tests output expected")),
        Err(e) => panic!("{why}: expected it to tangle, got error {e:?}"),
    }
}

/// Asserts that `tests` (the tests text of a trivial module) is refused with
/// an error naming `src/m.tests.md:<line>:`.
fn refused_in_tests(tests: &str, line: usize, why: &str) {
    match tangle_file(Path::new(MD), SIMPLE, Some(tests)) {
        Ok((_, t)) => panic!("{why}: expected an error in the tests file, but it tangled to:\n{}", t.unwrap_or_default()),
        Err(e) => assert!(e.starts_with(&format!("src/m.tests.md:{line}: ")), "{why}: error should be src/m.tests.md:{line}: …, got {e:?}"),
    }
}

/// The lines of the output that are not blank and not `//` comments.
fn code_lines(out: &str) -> Vec<&str> {
    out.lines().filter(|l| !l.trim().is_empty() && !l.trim_start().starts_with("//")).collect()
}

/// Wraps `code` in a module with one `rust` block starting at line 4.
fn in_block(code: &str) -> String {
    format!("# M\n\n```rust\n{code}\n```\n")
}

// ---------------------------------------------------------------------------
// Blocks and lines.
// ---------------------------------------------------------------------------

/// Line N of the output is line N of the Markdown: the header on line 1, a
/// marker naming the line on each `rust` opener, code copied as written
/// (indentation and tabs included), and every other line (prose, other
/// fences, closers) empty.
#[test]
fn line_n_of_output_is_line_n_of_markdown() {
    let md = "# M\n\nProse with fn prose_only() {}.\n\n```rust\npub fn one() -> u32 {\n\t  1\n\n}\n```\n\n```text\nnot code\n```\n\n```rust\npub const TWO: u32 = 2;\n```\n";
    let want = [
        "// Generated from src/m.md by tangle/tangle.rs. Edit the Markdown, not this file.",
        "",
        "",
        "",
        "// md: src/m.md:5",
        "pub fn one() -> u32 {",
        "\t  1",
        "",
        "}",
        "",
        "",
        "",
        "",
        "",
        "",
        "// md: src/m.md:16",
        "pub const TWO: u32 = 2;",
        "",
    ];
    assert_eq!(accepted(md, "sample"), want.map(|l| format!("{l}\n")).concat());
}

/// Only an opener whose info string is exactly `rust` is code: other info
/// strings are prose, near-misses are refused at their line (in a tests file
/// too), and words that merely contain the letters are prose.
#[test]
fn only_exactly_rust_is_code_and_near_misses_are_errors() {
    for info in ["Rust", "RS", "rs", "rust,ignore", "rust ignore", "{.rust}", "rust-x", "text rust", "rust ", " rust"] {
        refused(&format!("# M\n\n```{info}\nfn hidden() {{}}\n```\n"), Some(3), &format!("info string {info:?}"));
    }
    refused("# M\n\n~~~Rust\nfn hidden() {}\n~~~\n", Some(3), "~~~Rust");
    refused_in_tests("# tests\n\n```Rust\n#[test] fn t() {}\n```\n", 3, "```Rust in a tests file");
    // Controls.
    for info in ["", "text", "sh", "trust", "crust-notes"] {
        let md = format!("# M\n\n```{info}\nnot code\n```\n\n```rust\nfn kept() {{}}\n```\n");
        assert_eq!(code_lines(&accepted(&md, &format!("```{info}"))), vec!["fn kept() {}"], "```{info} should be prose");
    }
}

/// A fence closes only on its own character, in a run at least as long as
/// the opener's: shorter runs and the other character are content, so a
/// `rust` fence shown inside a longer prose fence is prose.
#[test]
fn a_fence_closes_on_its_own_character_and_length() {
    let md = "# M\n\n~~~rust\nfn tilde() {}\n```\n~~~\n\n````rust\nlet s = \"```\";\n```\nfn still_inside() {}\n````\n\n````text\n```rust\nfn shown_only() {}\n```\n````\n";
    assert_eq!(code_lines(&accepted(md, "tilde and long fences")), vec!["fn tilde() {}", "```", "let s = \"```\";", "```", "fn still_inside() {}"]);
}

/// A closer may be indented up to three spaces and followed by spaces; four
/// spaces of indentation or a tab after it makes it content (as for
/// pulldown-cmark).
#[test]
fn a_closer_allows_up_to_three_spaces_before_and_only_spaces_after() {
    for (indent, tail) in [(" ", ""), ("   ", ""), ("", " "), ("", "   ")] {
        let md = format!("# M\n\n```rust\nfn a() {{}}\n{indent}```{tail}\nfn prose() {{}}\n\n~~~rust\nfn b() {{}}\n{indent}~~~~{tail}\n");
        assert_eq!(code_lines(&accepted(&md, &format!("closer {indent:?}/{tail:?}"))), vec!["fn a() {}", "fn b() {}"], "closer {indent:?}/{tail:?}");
    }
    for not_closer in ["    ```", "```\t", "``` \t"] {
        let out = accepted(&format!("# M\n\n```rust\nfn a() {{}}\n{not_closer}\nfn b() {{}}\n```\n"), &format!("{not_closer:?} then a closer"));
        assert_eq!(code_lines(&out), vec!["fn a() {}", not_closer, "fn b() {}"], "{not_closer:?} should be content");
    }
}

/// A fence never closed, code or prose, is an error at its opener.
#[test]
fn an_unclosed_fence_is_an_error() {
    refused("# M\n\n```rust\nfn open() {}\n", Some(3), "unclosed ```rust");
    refused("# M\n\n````text\nsome text\n```\n\n```rust\nfn swallowed() {}\n```\n", Some(3), "unclosed ````text swallowing a rust block");
}

#[test]
fn bare_cr_line_endings_are_an_error() {
    refused("# M\n\n```rust\nfn x() {}\rfn y() {}\n```\n", Some(4), "one bare CR inside code");
}

#[test]
fn crlf_tangles_like_lf() {
    let lf = "# M\n\nProse.\n\n```rust\nfn x() {}\nfn y() {}\n```\n";
    assert_eq!(accepted(&lf.replace('\n', "\r\n"), "CRLF file"), accepted(lf, "LF file"));
}

#[test]
fn a_byte_order_mark_is_dropped() {
    // A BOM right before a fence on line 1 must not hide the fence.
    let plain = "```rust\nfn first() {}\n```\n";
    assert_eq!(accepted(&format!("\u{feff}{plain}"), "BOM then fence on line 1"), accepted(plain, "no BOM"));
}

/// A tests text is tangled on its own, keeping its line numbers, and the
/// module gains exactly the two lines that make it a `#[cfg(test)]` module.
#[test]
fn a_tests_text_becomes_a_cfg_test_module() {
    let md = "# M\n\n```rust\npub fn x() -> u32 { 1 }\n```\n";
    let tests = "# M: tests\n\n```rust\nuse super::*;\n\n#[test]\nfn one() { assert_eq!(x(), 1); }\n```\n";
    let (m, t) = accepted_with_tests(md, tests, "a module with tests");
    assert_eq!(m, format!("{}// md: src/m.tests.md\n#[cfg(test)] #[path = \"m.tests.rs\"] mod tests;\n", accepted(md, "the module alone")));
    let tl: Vec<&str> = t.lines().collect();
    assert_eq!(tl.len(), tests.lines().count(), "tests output keeps line numbers:\n{t}");
    assert_eq!((tl[2], tl[3], tl[6]), ("// md: src/m.tests.md:3", "use super::*;", "fn one() { assert_eq!(x(), 1); }"));
}

// ---------------------------------------------------------------------------
// No doc comments, doc attributes or cfg_attr in any code.
// ---------------------------------------------------------------------------

const DOC_FORMS: &[&str] = &[
    "/// A doc comment.\npub fn x() {}",
    "//! An inner doc comment.\npub fn x() {}",
    "/** A block doc comment. */\npub fn x() {}",
    "/*! An inner block doc comment. */\npub fn x() {}",
    "#[doc = \"Doc.\"]\npub fn x() {}",
    "#![doc = \"Doc.\"]\npub fn x() {}",
    "#[cfg_attr(unix, allow(dead_code))]\npub fn x() {}",
    "#![cfg_attr(unix, allow(dead_code))]\npub fn x() {}",
];

#[test]
fn doc_comments_and_cfg_attr_in_any_code_are_errors() {
    for code in DOC_FORMS {
        refused(&in_block(code), Some(4), &format!("in a module: {code:?}"));
        refused_in_tests(&format!("# tests\n\n```rust\nuse super::*;\n{code}\n```\n"), 5, &format!("in a tests file: {code:?}"));
    }
}

/// Controls: plain comments, comments that merely contain the markers, four
/// slashes and `/***` (not doc comments in Rust), literals holding the
/// markers (a raw string with a quote inside, after a quote character), and
/// doc syntax in prose and in a text fence.
#[test]
fn comments_literals_and_prose_are_not_searched() {
    let md = "# M\n\nProse may say /// and #[doc], `mod tests` and #[test].\n\n```text\n/// shown, not tangled\n#[cfg(test)] mod tests;\n```\n\n```rust\n// A plain comment; #[test] and mod tests;\n//// Four slashes.\n/*** Not a doc comment. */\n/* plain block /// */\nconst Q: char = '\"';\nconst A: &str = \"/// #[test] mod tests\";\nconst B: &str = r#\"\" #[doc = 1] #[cfg(test)]\"#;\nfn l<'a>(s: &'a str) -> &'a str { s }\npub fn x() {} // trailing /// text\n```\n";
    assert_eq!(code_lines(&accepted(md, "markers in comments, literals and prose")).len(), 7);
}

/// Comments and literals end where Rust ends them: a nested block comment
/// at its own closer, a string or character literal not at an escaped
/// quote, and a raw string with a `b` or `c` prefix at its own closer. So
/// a marker inside one is not code, and a `#[test]` after one is still
/// found.
#[test]
fn comments_and_literals_end_where_rust_ends_them() {
    for (code, what) in [
        ("/* a /* b */ c */ #[test] fn t() {}", "after a nested comment"),
        ("const S: &str = \"a\\\"\"; #[test] fn t() {}", "after a string with an escaped quote"),
        ("const Q: char = '\\\"'; #[test] fn t() {}", "after an escaped double-quote character"),
        ("const Q: [char; 2] = ['\\'','\"']; #[test] fn t() {}", "after an escaped quote character"),
    ] {
        refused(&in_block(code), Some(4), &format!("#[test] {what}"));
    }
    let md = in_block("/* a /* b */ #[test] */\nconst S: &str = \"a\\\" #[test]\";\nconst Q: char = '\\''; const T: &str = \"#[test]\";\nconst B: &[u8] = br#\"\" #[test]\"#;\nconst C: &core::ffi::CStr = cr#\"\" #[test]\"#;");
    assert_eq!(code_lines(&accepted(&md, "markers inside nested comments and literals")).len(), 5);
}

// ---------------------------------------------------------------------------
// No code meant only for tests in a module's own code.
// ---------------------------------------------------------------------------

#[test]
fn mod_tests_in_a_module_is_an_error() {
    refused(&in_block("mod tests {}"), Some(4), "mod tests {}");
    refused(&in_block("pub(crate) mod tests;"), Some(4), "pub(crate) mod tests;");
    accepted(&in_block("mod inner {}\npub mod testsuite {}"), "control: other mods");
}

/// `#[test]` is refused, but an attribute whose path only starts with or
/// contains `test` is not a test attribute.
#[test]
fn a_test_attribute_in_a_module_is_an_error() {
    refused(&in_block("#[test]\nfn t() {}"), Some(4), "#[test]");
    refused(&in_block("pub fn x() {}\n#[ test ] fn t() {}"), Some(5), "#[ test ] on line 5");
    accepted(&in_block("#[test_case]\npub fn b() {}\n#[test::helper]\npub fn c() {}"), "control: paths not ending in `test`");
}

/// A `cfg` mentioning `test` is refused on anything but a `use`, and as
/// an inner attribute on anything at all, even when the attribute and its item are in
/// different blocks; on a `use`, after further attributes or a visibility,
/// it is allowed, as are cfgs on platforms and features.
#[test]
fn cfg_mentioning_test_on_anything_but_a_use_is_an_error() {
    for (code, line) in [
        ("#[cfg(test)]\nfn helper() {}", 4),
        ("#[cfg(not(test))]\nmod real {}", 4),
        ("#[cfg(any(unix, test))]\nstatic Y: u8 = 0;", 4),
        ("#[cfg(test)]\n#[allow(unused)]\npub mod helpers;", 4),
        ("pub struct S {\n    #[cfg(test)]\n    a: u8,\n}", 5),
        ("#![cfg(not(test))]\npub fn x() {}", 4),
        ("#![cfg(test)]\nuse std::fmt;", 4),
    ] {
        refused(&in_block(code), Some(line), &format!("cfg in a module: {code:?}"));
    }
    refused("# M\n\n```rust\n#[cfg(test)]\n```\n\nProse.\n\n```rust\nmod helpers {}\n```\n", Some(4), "split across blocks");
    let md = in_block("#[cfg(test)]\nuse std::time::Duration;\n#[cfg(not(test))]\n#[allow(unused)]\npub(crate) use std::cell::Cell;\n#[cfg(target_os = \"linux\")]\nmod linux {}\n#[cfg(feature = \"test-hooks\")]\npub fn hook() {}");
    accepted(&md, "control: cfg(test) on a use, platform and feature cfgs");
    let tests = "# tests\n\n```rust\nuse super::*;\n#[cfg(test)]\nfn helper() {}\n#[test]\nfn t() { assert!(cfg!(test)); }\nmod inner {}\n```\n";
    accepted_with_tests(SIMPLE, tests, "control: test-only code in a tests file");
}

#[test]
fn cfg_macro_mentioning_test_in_a_module_is_an_error() {
    for (code, line) in [
        ("pub fn x() {\n    if cfg!(test) {}\n}", 5),
        ("pub fn x() -> bool { cfg!(not(test)) }", 4),
        ("pub fn x() -> bool { cfg ! [ test ] }", 4),
        ("pub fn x() -> bool { cfg!{any(unix, test)} }", 4),
    ] {
        refused(&in_block(code), Some(line), &format!("cfg! in a module: {code:?}"));
    }
    let md = in_block("pub fn a() -> bool { cfg!(unix) }\npub fn b() -> bool { cfg![feature = \"test-hooks\"] }");
    assert_eq!(code_lines(&accepted(&md, "control: cfg! without `test`")).len(), 2);
}

/// A `#[path]` whose string names `tests` is refused; the forms `lib.md`
/// and `main.md` use are allowed, `testlog.rs` included.
#[test]
fn a_path_attribute_naming_tests_in_a_module_is_an_error() {
    for code in ["#[path = \"m.tests.rs\"]\nmod helpers;", "#[ path = r\"../tests/support.rs\" ] mod t;"] {
        refused(&in_block(code), Some(4), &format!("#[path] to tests in a module: {code:?}"));
    }
    let md = in_block("#[path = \"../tangled/layout.rs\"]\npub mod layout;\n#[path = \"../tangled/testlog.rs\"]\nmod testlog;");
    assert_eq!(code_lines(&accepted(&md, "control: #[path] to tangled modules")).len(), 4);
}

/// An `include!`, `include_str!` or `include_bytes!` whose string names
/// `tests` is refused; asset includes are allowed.
#[test]
fn include_macros_naming_tests_in_a_module_are_errors() {
    for code in ["include!(\"m.tests.rs\");", "const S: &str = include_str!(\"../tests/fixture.txt\");", "const B: &[u8] = include_bytes ! ( \"x.tests.bin\" );"] {
        refused(&in_block(code), Some(4), &format!("include macro naming tests in a module: {code:?}"));
    }
    let md = in_block("include!(\"../../tangled/main.rs\");\nconst P: &[u8] = include_bytes!(\"../assets/chrome/pane.html\");\nconst T: &str = include_str!(\"../assets/terminal/terminal.html\");");
    assert_eq!(code_lines(&accepted(&md, "control: include macros not naming tests")).len(), 3);
}

// ---------------------------------------------------------------------------
// The tree.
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

/// Paths returned by tangle_tree, relative to the package root.
fn relative(root: &Path, files: Vec<PathBuf>) -> Vec<PathBuf> {
    let mut out: Vec<PathBuf> = files.iter().map(|p| p.strip_prefix(root).unwrap().to_path_buf()).collect();
    out.sort();
    out
}

/// Runs `tangle_tree` in a thread; fails if it takes more than 5 s, as it
/// would by following a symlink cycle.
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

/// Every source under `src/` is tangled to the same path under `tangled/`,
/// with its tests beside it; stale generated `.rs` files are removed (and
/// nothing else in `tangled/`), unconverted `.rs` sources are left alone,
/// and a file whose content is unchanged is not rewritten (so Cargo does
/// not rebuild for nothing).
#[test]
fn the_tree_tangles_sources_and_removes_stale_files() {
    let d = TempDir::new("tree");
    d.write("src/a.md", SIMPLE);
    d.write("src/a.tests.md", SIMPLE_TESTS);
    d.write("src/sub/b.md", SIMPLE);
    d.write("src/plain.rs", "pub fn plain() {}\n");
    d.write("tangled/old.rs", "stale\n");
    d.write("tangled/sub/gone.tests.rs", "stale\n");
    d.write("tangled/notes.txt", "not generated\n");
    let files = tangle_tree(d.path()).expect("a clean tree tangles");
    let want: Vec<PathBuf> = ["tangled/a.rs", "tangled/a.tests.rs", "tangled/sub/b.rs"].iter().map(PathBuf::from).collect();
    assert_eq!(relative(d.path(), files), want);
    let (a, a_tests) = tangle_file(Path::new("src/a.md"), SIMPLE, Some(SIMPLE_TESTS)).unwrap();
    assert_eq!(fs::read_to_string(d.path().join("tangled/a.rs")).unwrap(), a);
    assert_eq!(fs::read_to_string(d.path().join("tangled/a.tests.rs")).unwrap(), a_tests.unwrap());
    assert!(d.path().join("tangled/sub/b.rs").is_file(), "tangled/sub/b.rs not written");
    assert!(!d.path().join("tangled/old.rs").exists(), "stale tangled/old.rs not removed");
    assert!(!d.path().join("tangled/sub/gone.tests.rs").exists(), "stale tangled/sub/gone.tests.rs not removed");
    assert!(d.path().join("src/plain.rs").is_file(), "an unconverted .rs under src/ must be left alone");
    assert!(d.path().join("tangled/notes.txt").is_file(), "only .rs files are removed from tangled/");

    let old = SystemTime::UNIX_EPOCH + Duration::from_secs(1_000_000);
    fs::File::options().write(true).open(d.path().join("tangled/a.rs")).unwrap().set_modified(old).unwrap();
    tangle_tree(d.path()).expect("a second run tangles");
    assert_eq!(fs::metadata(d.path().join("tangled/a.rs")).unwrap().modified().unwrap(), old, "an unchanged file was rewritten");
}

/// Sources that don't fit together are refused, naming the file (and the
/// line, for an error inside one), and nothing is written.
#[test]
fn the_tree_refuses_inconsistent_sources_and_writes_nothing() {
    for (files, named) in [
        (&[("src/x.md", SIMPLE), ("src/x.rs", "pub fn x() {}\n")][..], "src/x.md: "),
        (&[("src/x.md", SIMPLE), ("src/y.tests.md", SIMPLE_TESTS)][..], "src/y.tests.md: "),
        (&[("src/x.md", SIMPLE), ("src/x.tests.md", SIMPLE_TESTS), ("src/x.tests.tests.md", SIMPLE_TESTS)][..], "src/x.tests.tests.md: "),
        (&[("src/x.md", SIMPLE), ("src/y.md", "# M\n\n```Rust\nfn y() {}\n```\n")][..], "src/y.md:3: "),
    ] {
        let d = TempDir::new("refused");
        for (rel, text) in files {
            d.write(rel, text);
        }
        let e = tangle_tree(d.path()).expect_err(named);
        assert!(e.starts_with(named), "error should start with {named:?}: {e:?}");
        assert!(!d.path().join("tangled").exists(), "{named}: something was written although a source was refused");
    }
}

/// A tests file must be a regular file: a symbolic link to one, or a
/// directory of that name, would otherwise leave the module silently without
/// its tests.
#[cfg(unix)]
#[test]
fn a_tests_file_that_is_a_symlink_or_a_directory_is_an_error() {
    use std::os::unix::fs::symlink;
    let outside = TempDir::new("tests-link-target");
    let target = outside.write("x.tests.md", SIMPLE_TESTS);
    let link = TempDir::new("tests-link");
    link.write("src/x.md", SIMPLE);
    symlink(&target, link.path().join("src/x.tests.md")).unwrap();
    let dir = TempDir::new("tests-dir");
    dir.write("src/x.md", SIMPLE);
    fs::create_dir_all(dir.path().join("src/x.tests.md")).unwrap();
    for d in [&link, &dir] {
        match tree_within_5s(d.path()) {
            Ok(files) => panic!("a non-regular src/x.tests.md was accepted; tangled {:?}", relative(d.path(), files)),
            Err(e) => assert!(e.starts_with("src/x.tests.md: "), "error should start with the tests file's path: {e:?}"),
        }
    }
}

/// Symbolic links are never followed: not `src` itself, not a linked
/// directory under it, and nothing is written or deleted through one under
/// `tangled/`.
#[cfg(unix)]
#[test]
fn the_tree_never_follows_a_symlink() {
    use std::os::unix::fs::symlink;
    let outside = TempDir::new("link-target");
    outside.write("m.md", SIMPLE);
    let precious = outside.write("deeper/precious.rs", "keep me\n");

    // src itself a link.
    let d = TempDir::new("src-link");
    symlink(outside.path(), d.path().join("src")).unwrap();
    assert!(tree_within_5s(d.path()).is_err(), "a symlinked src/ was followed");

    // A linked directory in src/ is not searched; one in tangled/ is not
    // cleaned through.
    let d = TempDir::new("links");
    d.write("src/a.md", SIMPLE);
    symlink(outside.path(), d.path().join("src/ext")).unwrap();
    fs::create_dir_all(d.path().join("tangled")).unwrap();
    symlink(outside.path(), d.path().join("tangled/linked")).unwrap();
    let files = tree_within_5s(d.path()).expect("links are skipped");
    assert_eq!(relative(d.path(), files), vec![PathBuf::from("tangled/a.rs")], "tangled a source reached through a symlink");
    assert_eq!(fs::read_to_string(&precious).unwrap(), "keep me\n", "deleted a file through tangled/linked");

    // An output that is a link is not written through.
    fs::remove_file(d.path().join("tangled/a.rs")).unwrap();
    symlink(&precious, d.path().join("tangled/a.rs")).unwrap();
    let _ = tree_within_5s(d.path());
    assert_eq!(fs::read_to_string(&precious).unwrap(), "keep me\n", "wrote through tangled/a.rs");
}
