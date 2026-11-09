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
//! Beyond tangling correctly, the tangler refuses what D61 names: doc
//! comments in code, code meant only for tests in a module, a symlinked or
//! non-regular tests file, and near-miss `rust` info strings. Each refusal
//! has a control beside it that tangles, so a tangler that refused
//! everything would fail too. Markdown layout is not checked here:
//! `tests/commonmark_agreement.rs` holds every real source to a real
//! CommonMark parser instead. The last test tangles the real sources.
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

/// Like `accepted`, for a module with a tests text: returns both outputs.
fn accepted_with_tests(md: &str, tests: &str, why: &str) -> (String, Option<String>) {
    tangle_file(Path::new(MD), md, Some(tests)).unwrap_or_else(|e| panic!("{why}: expected it to tangle, got error {e:?}"))
}

/// The lines of the output that are not blank and not `//` comments.
fn code_lines(out: &str) -> Vec<&str> {
    out.lines().filter(|l| !l.trim().is_empty() && !l.trim_start().starts_with("//")).collect()
}

/// Wraps `code` in a module with one `rust` block starting at line 4.
fn in_block(code: &str) -> String {
    format!("# M\n\n```rust\n{code}\n```\n")
}

/// Asserts that `tests` (the tests text of a trivial module) is refused with
/// an error naming `src/m.tests.md:<line>:`.
fn refused_in_tests(tests: &str, line: usize, why: &str) {
    match tangle_file(Path::new(MD), SIMPLE, Some(tests)) {
        Ok((_, t)) => panic!("{why}: expected an error in the tests file, but it tangled to:\n{}", t.unwrap_or_default()),
        Err(e) => assert!(e.starts_with(&format!("src/m.tests.md:{line}: ")), "{why}: error should be src/m.tests.md:{line}: …, got {e:?}"),
    }
}

// ---------------------------------------------------------------------------
// Fences, line mapping, and the tests-file wrapping.
// ---------------------------------------------------------------------------

#[test]
fn exact_rust_fence_is_code_and_prose_is_not() {
    let md = "# M\n\nSome prose with fn prose_only() {}.\n\n```rust\nfn kept() {}\n```\n\nMore prose.\n";
    let out = accepted(md, "a plain module");
    assert_eq!(code_lines(&out), vec!["fn kept() {}"]);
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

#[test]
fn a_closing_fence_followed_by_spaces_still_closes() {
    // Control: spaces after a closer are allowed and ignored.
    for tail in [" ", "   "] {
        let md = format!("# M\n\n```rust\nfn a() {{}}\n```{tail}\nfn prose_only() {{}}\n\n~~~rust\nfn b() {{}}\n~~~~{tail}\n\n```text\nnote\n```{tail}\n\n```rust\nfn c() {{}}\n```\n");
        let out = accepted(&md, &format!("closers followed by {tail:?}"));
        assert_eq!(code_lines(&out), vec!["fn a() {}", "fn b() {}", "fn c() {}"], "closers followed by {tail:?}");
    }
}

// ---------------------------------------------------------------------------
// Near-miss `rust` info strings are errors.
// ---------------------------------------------------------------------------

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

#[test]
fn an_info_string_with_an_entity_or_a_backslash_is_an_error() {
    // CommonMark decodes entities and backslash escapes in info strings, so
    // some of these render as `rust` while the tangler reads them as prose.
    for info in ["&#114;ust", "&#x72;ust", "r&#117;st", "rus&#116;", "r\\ust", "\\rust", "rust\\"] {
        refused(&format!("# M\n\n```{info}\nfn hidden() {{}}\n```\n"), Some(3), &format!("info string {info:?}"));
        refused(&format!("# M\n\n~~~{info}\nfn hidden() {{}}\n~~~\n"), Some(3), &format!("tilde info string {info:?}"));
    }
}

// ---------------------------------------------------------------------------
// No doc comments or doc attributes in code.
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
// No code meant only for tests in a module.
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
// Sources: no stale or doubled files, no symlinks, a regular tests file.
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

#[cfg(unix)]
#[test]
fn a_directory_named_like_a_tests_file_is_an_error() {
    // Control: a regular tests file is tangled.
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
// The real sources tangle.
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
