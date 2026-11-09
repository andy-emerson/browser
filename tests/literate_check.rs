//! Tests for the literate equivalence checker (D52), run as a process.
//!
//! The checker (`examples/literate_check.rs`) is built once with
//! `cargo build --example literate_check`, then run with its working
//! directory set to a package root, as `cargo run --example` would from the
//! repository:
//!
//! ```text
//! literate_check src/<module>.md --rev <revision>
//! ```
//!
//! Most cases run in a crafted package under the system temporary directory:
//! a git repository whose one commit holds `src/m.rs` (the original), and
//! whose working tree holds `src/m.md` instead (the converted module). So the
//! real working tree is never changed. Where the checker under test still
//! reads `tangled/`, each case also writes a fresh `tangled/m.rs` matching
//! the Markdown, so only the stale-output case depends on whether it reads
//! that folder.
//!
//! The claims held here: the checker tangles the Markdown for itself (a
//! stale `tangled/` file cannot make it pass); a doc form in the Markdown's
//! code (a doc comment or a `doc` attribute) is refused, never reported
//! equivalent; and of the doc forms in the original `.rs`, it ignores only
//! plain doc comments: removing `#[doc(hidden)]`, `#[doc = include_str!(…)]`,
//! or a doc comment carrying a fenced doctest is a difference.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::OnceLock;
use std::time::{SystemTime, UNIX_EPOCH};

const ROOT: &str = env!("CARGO_MANIFEST_DIR");

/// The checker binary, built once per test run.
fn checker() -> &'static Path {
    static BIN: OnceLock<PathBuf> = OnceLock::new();
    BIN.get_or_init(|| {
        let out = Command::new(env!("CARGO"))
            .args(["build", "--example", "literate_check", "--message-format=json"])
            .current_dir(ROOT)
            .output()
            .expect("run cargo build");
        assert!(out.status.success(), "building the checker failed:\n{}", String::from_utf8_lossy(&out.stderr));
        let stdout = String::from_utf8(out.stdout).unwrap();
        for line in stdout.lines() {
            let Ok(msg) = serde_json::from_str::<serde_json::Value>(line) else { continue };
            if msg["reason"] == "compiler-artifact" && msg["target"]["name"] == "literate_check" {
                if let Some(exe) = msg["executable"].as_str() {
                    return PathBuf::from(exe);
                }
            }
        }
        panic!("cargo did not report the literate_check executable");
    })
}

struct Outcome {
    code: Option<i32>,
    stdout: String,
    stderr: String,
}

impl Outcome {
    fn text(&self) -> String {
        format!("exit {:?}\nstdout:\n{}\nstderr:\n{}", self.code, self.stdout, self.stderr)
    }
    fn assert_equivalent(&self, why: &str) {
        assert!(
            self.code == Some(0) && self.stdout.contains("equivalent") && !self.stderr.contains("NOT equivalent"),
            "{why}: expected equivalent\n{}",
            self.text()
        );
    }
    /// The tangler refused the Markdown: exit 2, naming `src/m.md` and the
    /// Markdown line, with `reason`, and no equivalence claimed either way.
    fn assert_refused(&self, line: usize, reason: &str, why: &str) {
        let at = format!("literate_check: src/m.md:{line}: {reason}");
        assert!(
            self.code == Some(2)
                && self.stderr.contains(&at)
                && !self.stdout.contains("equivalent")
                && !self.stderr.contains("equivalent"),
            "{why}: expected refusal (exit 2) with {at:?}\n{}",
            self.text()
        );
    }
    fn assert_not_equivalent(&self, why: &str) {
        assert!(
            self.code == Some(1) && self.stderr.contains("NOT equivalent"),
            "{why}: expected NOT equivalent (exit 1)\n{}",
            self.text()
        );
    }
}

fn run_checker(dir: &Path, md: &str, rev: &str) -> Outcome {
    let out = Command::new(checker()).args([md, "--rev", rev]).current_dir(dir).output().expect("run checker");
    Outcome {
        code: out.status.code(),
        stdout: String::from_utf8_lossy(&out.stdout).into_owned(),
        stderr: String::from_utf8_lossy(&out.stderr).into_owned(),
    }
}

// ---------------------------------------------------------------------------
// A crafted package with git history.
// ---------------------------------------------------------------------------

struct Scratch(PathBuf);

impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn git(dir: &Path, args: &[&str]) {
    let out = Command::new("git")
        .args(["-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"])
        .args(args)
        .current_dir(dir)
        .output()
        .expect("run git");
    assert!(out.status.success(), "git {args:?}: {}", String::from_utf8_lossy(&out.stderr));
}

/// Wraps Rust code as a converted module: prose, then one `rust` block.
fn as_markdown(code: &str) -> String {
    format!("# M\n\nA scratch module for the checker's tests.\n\n```rust\n{code}```\n\nThe end.\n")
}

/// A fresh, empty directory with a `src` folder, removed when dropped.
fn scratch() -> Scratch {
    static N: AtomicUsize = AtomicUsize::new(0);
    let nanos = SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_nanos();
    let dir = std::env::temp_dir().join(format!(
        "literate-check-test-{}-{}-{nanos}",
        std::process::id(),
        N.fetch_add(1, Ordering::SeqCst)
    ));
    fs::create_dir_all(dir.join("src")).unwrap();
    Scratch(dir)
}

/// A package whose commit holds `src/m.rs` = `original`, and whose working
/// tree holds `src/m.md` = `md` and `tangled/m.rs` = `tangled` instead.
fn package(original: &str, md: &str, tangled: &str) -> Scratch {
    let s = scratch();
    let d = &s.0;
    fs::write(d.join("Cargo.toml"), "[package]\nname = \"scratch\"\nversion = \"0.0.0\"\nedition = \"2021\"\n").unwrap();
    fs::write(d.join(".gitignore"), "/tangled\n").unwrap();
    fs::write(d.join("src/m.rs"), original).unwrap();
    git(d, &["init", "-q"]);
    git(d, &["add", "."]);
    git(d, &["commit", "-q", "-m", "original"]);
    fs::remove_file(d.join("src/m.rs")).unwrap();
    fs::write(d.join("src/m.md"), md).unwrap();
    fs::create_dir_all(d.join("tangled")).unwrap();
    fs::write(d.join("tangled/m.rs"), tangled).unwrap();
    s
}

/// Checks a converted module whose code is `converted`, against `original`,
/// with a fresh `tangled/m.rs`.
fn check(original: &str, converted: &str) -> Outcome {
    let s = package(original, &as_markdown(converted), converted);
    run_checker(&s.0, "src/m.md", "HEAD")
}

const ORIGINAL: &str = "\
pub fn add(a: u32, b: u32) -> u32 {
    a + b
}

pub struct S;
";

/// The Markdown line of line `n` (from 1) of the code that `as_markdown`
/// wraps: its block opens on line 5.
fn md_line(n: usize) -> usize {
    5 + n
}

const DOC_COMMENT: &str = "a doc comment in code";
const DOC_ATTRIBUTE: &str = "a `doc` attribute in code";

// ---------------------------------------------------------------------------
// Controls: what must still pass.
// ---------------------------------------------------------------------------

/// The output of `git` run in the repository, which must succeed.
fn git_out(args: &[&str]) -> String {
    let out = Command::new("git").args(args).current_dir(ROOT).output().expect("run git");
    assert!(out.status.success(), "git {args:?}: {}", String::from_utf8_lossy(&out.stderr));
    String::from_utf8(out.stdout).unwrap()
}

/// The pilot conversion as it was when converted. The layout has grown
/// since (M3's T5), so the live `src/layout.md` no longer matches the old
/// `.rs`; this test checks the checker, with the pilot as its example.
const PILOT_REV: &str = "0d3f914";

#[test]
fn real_layout_is_equivalent_to_its_last_rs() {
    // The pilot module, as of PILOT_REV, against the commit before it was
    // converted. The checker reads its Markdown (and the tests' Markdown)
    // from its working directory, so both are written, as of PILOT_REV, to
    // a scratch directory; GIT_DIR points its `git show` at this repository
    // for the original. Reads only; nothing in the working tree is changed.
    let s = scratch();
    for file in ["src/layout.md", "src/layout.tests.md"] {
        fs::write(s.0.join(file), git_out(&["show", &format!("{PILOT_REV}:{file}")])).unwrap();
    }
    let git_dir = git_out(&["rev-parse", "--absolute-git-dir"]);
    let out = Command::new(checker())
        .args(["src/layout.md", "--rev", "85222a5^"])
        .current_dir(&s.0)
        .env("GIT_DIR", git_dir.trim())
        .env_remove("GIT_WORK_TREE")
        .output()
        .expect("run checker");
    Outcome {
        code: out.status.code(),
        stdout: String::from_utf8_lossy(&out.stdout).into_owned(),
        stderr: String::from_utf8_lossy(&out.stderr).into_owned(),
    }
    .assert_equivalent(&format!("src/layout.md as of {PILOT_REV} against 85222a5^"));
}

#[test]
fn identical_code_is_equivalent() {
    check(ORIGINAL, ORIGINAL).assert_equivalent("unchanged code");
}

#[test]
fn plain_doc_comments_are_ignored() {
    // Every plain doc form, in the original only: the Markdown may hold none.
    let original = "\
//! Module docs.

/// Adds two numbers.
/// Second line, with `code` in it.
pub fn add(a: u32, b: u32) -> u32 {
    a + b
}

/** A block doc comment. */
#[doc = \"A literal doc attribute.\"]
pub struct S;
";
    check(original, ORIGINAL).assert_equivalent("original with //!, ///, /** */ and #[doc = \"…\"]");
    // Control: skipping them must not hide a change in the code around them.
    check(original, &ORIGINAL.replace("a + b", "a * b"))
        .assert_not_equivalent("original with plain doc comments, a + b became a * b");
}

#[test]
fn removed_plain_doc_comments_are_ignored() {
    let original = "/// Adds.\npub fn add(a: u32, b: u32) -> u32 {\n    a + b\n}\n\n/// A unit.\npub struct S;\n";
    check(original, ORIGINAL).assert_equivalent("removed plain doc comments");
}

#[test]
fn a_code_change_is_not_equivalent() {
    check(ORIGINAL, &ORIGINAL.replace("a + b", "a * b")).assert_not_equivalent("a + b became a * b");
}

// ---------------------------------------------------------------------------
// Claim: the checker tangles for itself.
// ---------------------------------------------------------------------------

#[test]
fn stale_tangled_file_does_not_pass() {
    // The Markdown has changed; tangled/ still holds the old, matching file.
    let md = as_markdown(&ORIGINAL.replace("a + b", "a * b"));
    let s = package(ORIGINAL, &md, ORIGINAL);
    run_checker(&s.0, "src/m.md", "HEAD").assert_not_equivalent("changed Markdown with a stale tangled/m.rs");
}

#[test]
fn missing_tangled_folder_is_not_needed() {
    // With no tangled/ at all, the checker still answers from the Markdown.
    let s = package(ORIGINAL, &as_markdown(ORIGINAL), "");
    fs::remove_dir_all(s.0.join("tangled")).unwrap();
    run_checker(&s.0, "src/m.md", "HEAD").assert_equivalent("no tangled/ folder");
}

// ---------------------------------------------------------------------------
// Claim: a doc form in the Markdown is refused, not reported equivalent.
// Each adds, to the Markdown only, a form that would change the program or
// its documentation tests.
// ---------------------------------------------------------------------------

const DOC_HIDDEN: &str = "#[doc(hidden)]\npub struct S;";
const INNER_DOC_HIDDEN: &str = "#![doc(hidden)]\n";
const DOC_INCLUDE_STR: &str = "#[doc = include_str!(\"../README.md\")]\npub struct S;";
const DOCTEST: &str = "/// Adds.\n///\n/// ```\n/// assert_eq!(untitled::add(1, 2), 3);\n/// ```\npub fn add";
const BLOCK_DOCTEST: &str = "/**\n```\nlet _ = 1;\n```\n*/\npub struct S;";

#[test]
fn added_doc_hidden_is_not_equivalent() {
    let converted = ORIGINAL.replace("pub struct S;", DOC_HIDDEN);
    check(ORIGINAL, &converted).assert_refused(md_line(5), DOC_ATTRIBUTE, "added #[doc(hidden)]");
}

#[test]
fn added_inner_doc_hidden_is_not_equivalent() {
    let converted = format!("{INNER_DOC_HIDDEN}{ORIGINAL}");
    check(ORIGINAL, &converted).assert_refused(md_line(1), DOC_ATTRIBUTE, "added #![doc(hidden)]");
}

#[test]
fn added_doc_include_str_is_not_equivalent() {
    let converted = ORIGINAL.replace("pub struct S;", DOC_INCLUDE_STR);
    check(ORIGINAL, &converted).assert_refused(md_line(5), DOC_ATTRIBUTE, "added #[doc = include_str!(…)]");
}

#[test]
fn added_doctest_is_not_equivalent() {
    let converted = ORIGINAL.replace("pub fn add", DOCTEST);
    check(ORIGINAL, &converted).assert_refused(md_line(1), DOC_COMMENT, "added /// doc comment with a ``` doctest");
}

#[test]
fn added_block_doctest_is_not_equivalent() {
    let converted = ORIGINAL.replace("pub struct S;", BLOCK_DOCTEST);
    check(ORIGINAL, &converted).assert_refused(md_line(5), DOC_COMMENT, "added /** */ doc comment with a ``` doctest");
}

// ---------------------------------------------------------------------------
// Claim: of the doc forms in the original, only plain doc comments are
// ignored. The Markdown cannot carry the others, so a conversion that drops
// one is a difference.
// ---------------------------------------------------------------------------

#[test]
fn removed_doc_hidden_is_not_equivalent() {
    let original = ORIGINAL.replace("pub struct S;", DOC_HIDDEN);
    check(&original, ORIGINAL).assert_not_equivalent("removed #[doc(hidden)]");
}

#[test]
fn removed_inner_doc_hidden_is_not_equivalent() {
    let original = format!("{INNER_DOC_HIDDEN}{ORIGINAL}");
    check(&original, ORIGINAL).assert_not_equivalent("removed #![doc(hidden)]");
}

#[test]
fn removed_doc_include_str_is_not_equivalent() {
    let original = ORIGINAL.replace("pub struct S;", DOC_INCLUDE_STR);
    check(&original, ORIGINAL).assert_not_equivalent("removed #[doc = include_str!(…)]");
}

#[test]
fn removed_doctest_is_not_equivalent() {
    let original = ORIGINAL.replace("pub fn add", DOCTEST);
    check(&original, ORIGINAL).assert_not_equivalent("removed /// doc comment with a ``` doctest");
}

#[test]
fn removed_block_doctest_is_not_equivalent() {
    let original = ORIGINAL.replace("pub struct S;", BLOCK_DOCTEST);
    check(&original, ORIGINAL).assert_not_equivalent("removed /** */ doc comment with a ``` doctest");
}
