//! Holds the tangler (D52) to a real CommonMark parser.
//!
//! The tangler in `tangle/tangle.rs` reads Markdown lexically and refuses
//! the layouts the project never uses. Its promise is that, for any text it
//! accepts, the code it emits is exactly the code a reader of the rendered
//! Markdown sees as Rust. This file checks that promise against
//! pulldown-cmark, a CommonMark parser that is a dev-dependency only: the
//! browser and `build.rs` never use it.
//!
//! For a text the tangler accepts, the agreement check asserts:
//!
//! - (a) pulldown-cmark finds no indented code block, no HTML block and no
//!   inline HTML (the tangler refuses all of it, claim 13 in
//!   `tests/tangle.rs`), and every fenced code block whose info string the
//!   tangler counts as Rust-like (`rust`, `rs`, `Rust`, `rust,ignore`, ...)
//!   holds exactly the lines the tangler emitted, at the same line numbers;
//! - (b) no other code block's content, and nothing else, appears in the
//!   tangler's output: every other line is empty, a `// md:` marker on the
//!   opening line of a `rust` block, or the generated-file header on line 1;
//!   and a module with tests ends in exactly the tangler's tests
//!   declaration.
//!
//! Each check runs twice: under plain CommonMark, and with pulldown-cmark's
//! GitHub extensions (footnotes, tables, strikethrough).
//!
//! The check runs over the real sources, over every input `tests/tangle.rs`
//! expects to tangle (copied into `tests/support/accepted_corpus.rs`), and
//! over a generated corpus of short documents. A text the tangler refuses is
//! fine: refusing is always safe. Controls show the check is not vacuous.

#[path = "../tangle/tangle.rs"]
#[allow(dead_code)]
mod tangle;

#[path = "support/accepted_corpus.rs"]
mod accepted_corpus;

use std::collections::HashSet;
use std::fs;
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::path::{Path, PathBuf};

use pulldown_cmark::{CodeBlockKind, Event, Options, Parser, Tag, TagEnd};
use tangle::tangle_file;

const MD: &str = "src/m.md";

// ---------------------------------------------------------------------------
// The agreement function.
// ---------------------------------------------------------------------------

/// What one line of the tangler's output must be, according to CommonMark.
#[derive(Clone, Debug, PartialEq)]
enum Want {
    /// Not Rust: the line must be empty (or the header on line 1).
    Empty,
    /// The opening fence of a `rust` block: the line must be its marker.
    Marker,
    /// A line of a `rust` block: the line must be exactly this.
    Code(String),
}

/// Which parser options a check runs under: plain CommonMark, or with the
/// GitHub extensions pulldown-cmark offers (footnotes, tables,
/// strikethrough).
#[derive(Clone, Copy, Debug)]
enum Mode {
    CommonMark,
    Gfm,
}

const MODES: [Mode; 2] = [Mode::CommonMark, Mode::Gfm];

impl Mode {
    fn options(self) -> Options {
        match self {
            Mode::CommonMark => Options::empty(),
            Mode::Gfm => Options::ENABLE_FOOTNOTES | Options::ENABLE_TABLES | Options::ENABLE_STRIKETHROUGH,
        }
    }
}

/// Whether the tangler counts `info` as Rust-like: a word (a run of ASCII
/// letters and digits) that is `rs` or starts with `rust`, in any case. It
/// accepts only exactly `rust` and refuses the rest, so the agreement holds
/// every such block to the output: a tangler that accepted one and dropped
/// it would disagree.
fn rust_like(info: &str) -> bool {
    info.to_ascii_lowercase().split(|c: char| !c.is_ascii_alphanumeric()).any(|w| w == "rs" || w.starts_with("rust"))
}

/// Checks that `out`, the tangler's output for the Markdown `md` (named
/// `name` in its markers), agrees with CommonMark. `out` must not hold the
/// tests declaration the tangler appends to a module with tests; see
/// `module_body`. Returns every disagreement found.
fn agreement(name: &str, md: &str, out: &str, mode: Mode) -> Result<(), String> {
    let md = md.strip_prefix('\u{feff}').unwrap_or(md);
    let md_lines: Vec<&str> = md.split_terminator('\n').collect();
    let out_lines: Vec<&str> = out.split_terminator('\n').collect();
    let mut problems = Vec::new();
    if md_lines.len() != out_lines.len() {
        problems.push(format!("the output has {} lines and the Markdown {}", out_lines.len(), md_lines.len()));
    }

    let mut starts = vec![0];
    starts.extend(md.match_indices('\n').map(|(i, _)| i + 1));
    let line_of = |offset: usize| starts.partition_point(|&s| s <= offset);

    // want[k - 1] is what line k of the output must be.
    let mut want = vec![Want::Empty; md_lines.len().max(out_lines.len())];
    // Lines of non-rust code blocks, for clearer messages.
    let mut other_code: HashSet<usize> = HashSet::new();

    // The code block being read: its opening line, whether it is fenced,
    // whether it is rust, and its text so far.
    let mut block: Option<(usize, bool, bool, String)> = None;
    for (event, range) in Parser::new_ext(md, mode.options()).into_offset_iter() {
        let line = line_of(range.start);
        match event {
            Event::Start(Tag::CodeBlock(CodeBlockKind::Indented)) => {
                problems.push(format!("line {line}: {mode:?} sees an indented code block here"));
                block = Some((line, false, false, String::new()));
            }
            Event::Start(Tag::CodeBlock(CodeBlockKind::Fenced(info))) => {
                let rust = rust_like(&info);
                block = Some((line, true, rust, String::new()));
            }
            Event::Text(t) if block.is_some() => block.as_mut().unwrap().3.push_str(&t),
            Event::End(TagEnd::CodeBlock) => {
                let (open, fenced, rust, text) = block.take().expect("a code block ends after it starts");
                let content: Vec<&str> = if text.is_empty() { Vec::new() } else { text.strip_suffix('\n').unwrap_or(&text).split('\n').collect() };
                // A fenced block's content lines are the source lines right
                // after its opener; an indented block's start on its first.
                let first = if fenced { open + 1 } else { open };
                if rust {
                    want[open - 1] = Want::Marker;
                }
                for (i, c) in content.iter().enumerate() {
                    let k = first + i;
                    if k > want.len() {
                        break;
                    }
                    if rust {
                        want[k - 1] = Want::Code(c.strip_suffix('\r').unwrap_or(c).to_string());
                    } else {
                        other_code.insert(k);
                    }
                }
            }
            Event::Start(Tag::HtmlBlock) => problems.push(format!("line {line}: {mode:?} sees an HTML block here")),
            Event::InlineHtml(h) => problems.push(format!("line {line}: {mode:?} sees inline HTML here: {h:?}")),
            _ => {}
        }
    }

    let header = format!("// Generated from {name} by tangle/tangle.rs. Edit the Markdown, not this file.");
    for (i, w) in want.iter().enumerate() {
        let k = i + 1;
        let got = out_lines.get(i).copied().unwrap_or("<missing>");
        match w {
            Want::Code(c) if got != c => {
                problems.push(format!("line {k}: {mode:?} sees the rust line {c:?}; the tangler emitted {got:?}"));
            }
            Want::Marker if got != format!("// md: {name}:{k}") => {
                problems.push(format!("line {k}: {mode:?} opens a rust block here; the tangler emitted {got:?}, not its marker"));
            }
            Want::Empty if !(got.is_empty() || (k == 1 && got == header)) => {
                let what = if other_code.contains(&k) { "a line of a non-rust code block" } else { "not code" };
                problems.push(format!("line {k}: the tangler emitted {got:?}, which {mode:?} sees as {what}"));
            }
            _ => {}
        }
    }
    if problems.is_empty() {
        Ok(())
    } else {
        Err(problems.join("\n"))
    }
}

/// Splits a module's output into its body and the tests declaration the
/// tangler appends when there is a tests text, checking that declaration
/// exactly: the marker naming the tests file, then the `#[cfg(test)]`
/// module pointing at `<stem>.tests.rs`.
fn split_trailer(out: &str, tests_name: &str, stem: &str) -> Result<String, String> {
    let lines: Vec<&str> = out.split_terminator('\n').collect();
    let want = [format!("// md: {tests_name}"), format!("#[cfg(test)] #[path = \"{stem}.tests.rs\"] mod tests;")];
    let keep = lines.len().saturating_sub(2);
    let got = &lines[keep..];
    if got != want {
        return Err(format!("the tests declaration is {got:?}, not {want:?}"));
    }
    Ok(lines[..keep].iter().map(|l| format!("{l}\n")).collect())
}

enum Outcome {
    Refused(String),
    Agrees,
    Disagrees(String),
    Panicked(String),
}

/// Tangles `md` (with `tests`, if given) as `path` and, if the tangler
/// accepts it, holds both outputs to CommonMark.
/// It does so under every mode in `MODES`, and a disagreement names its
/// mode (`CommonMark sees ...`, `Gfm sees ...`).
fn check(path: &Path, md: &str, tests: Option<&str>) -> Outcome {
    let result = catch_unwind(AssertUnwindSafe(|| tangle_file(path, md, tests)));
    let (module, tests_out) = match result {
        Err(p) => {
            let msg = p.downcast_ref::<String>().cloned().or_else(|| p.downcast_ref::<&str>().map(|s| s.to_string())).unwrap_or_default();
            return Outcome::Panicked(msg);
        }
        Ok(Err(e)) => return Outcome::Refused(e),
        Ok(Ok(o)) => o,
    };
    let problems: Vec<String> = MODES.iter().filter_map(|&mode| outputs_agree(path, md, tests, &module, tests_out.as_deref(), mode).err()).collect();
    if problems.is_empty() {
        Outcome::Agrees
    } else {
        Outcome::Disagrees(problems.join("\n"))
    }
}

/// Holds the tangler's outputs for `md` (and `tests`) to the parser.
fn outputs_agree(path: &Path, md: &str, tests: Option<&str>, module: &str, tests_out: Option<&str>, mode: Mode) -> Result<(), String> {
    let name = path.to_string_lossy().replace('\\', "/");
    let mut problems = Vec::new();
    match (tests, tests_out) {
        (None, _) => {
            if let Err(e) = agreement(&name, md, module, mode) {
                problems.push(format!("{name}:\n{e}"));
            }
        }
        (Some(t), Some(t_out)) => {
            let stem = name.strip_suffix(".md").unwrap_or(&name);
            let tests_name = format!("{stem}.tests.md");
            let file_stem = stem.rsplit('/').next().unwrap_or(stem);
            match split_trailer(module, &tests_name, file_stem) {
                Ok(body) => {
                    if let Err(e) = agreement(&name, md, &body, mode) {
                        problems.push(format!("{name}:\n{e}"));
                    }
                }
                Err(e) => problems.push(format!("{name}: {e}")),
            }
            if let Err(e) = agreement(&tests_name, t, t_out, mode) {
                problems.push(format!("{tests_name}:\n{e}"));
            }
        }
        (Some(_), None) => problems.push(format!("{name}: a tests text was given but no tests output came back")),
    }
    if problems.is_empty() {
        Ok(())
    } else {
        Err(problems.join("\n"))
    }
}

// ---------------------------------------------------------------------------
// Controls: the agreement function rejects what it must.
// ---------------------------------------------------------------------------

#[test]
fn control_real_tangler_output_agrees() {
    let md = "# M\n\nProse.\n\n```rust\nfn a() {}\n\nfn b() {}\n```\n\n```text\nnot code\n```\n\n~~~rust\nfn c() {}\n~~~\n";
    match check(Path::new(MD), md, None) {
        Outcome::Agrees => {}
        Outcome::Refused(e) | Outcome::Disagrees(e) | Outcome::Panicked(e) => panic!("control: expected agreement, got {e}"),
    }
}

#[test]
fn control_an_indented_code_block_is_a_disagreement() {
    // The tangler refuses this; hand it the all-blank output a tangler that
    // missed the indented block would give.
    let md = "# M\n\nProse.\n\n    fn hidden() {}\n";
    let out = "// Generated from src/m.md by tangle/tangle.rs. Edit the Markdown, not this file.\n\n\n\n\n";
    let e = agreement(MD, md, out, Mode::CommonMark).expect_err("an indented code block must be a disagreement");
    assert!(e.contains("indented code block"), "{e}");
}

#[test]
fn control_an_html_block_is_a_disagreement() {
    let md = "# M\n\n<!--\n```rust\nfn hidden() {}\n```\n-->\n";
    let out = "// Generated from src/m.md by tangle/tangle.rs. Edit the Markdown, not this file.\n\n\n\n\n\n\n";
    let e = agreement(MD, md, out, Mode::CommonMark).expect_err("an HTML block must be a disagreement");
    assert!(e.contains("HTML block"), "{e}");
    let md = "# M\n\nA <!-- hidden --> note.\n";
    let out = "// Generated from src/m.md by tangle/tangle.rs. Edit the Markdown, not this file.\n\n\n";
    let e = agreement(MD, md, out, Mode::CommonMark).expect_err("an inline comment must be a disagreement");
    assert!(e.contains("inline HTML"), "{e}");
    // Any inline HTML, since the tangler refuses it all (claim 13).
    agreement(MD, "# M\n\nA <b>bold</b> word.\n", out, Mode::CommonMark).expect_err("<b> is inline HTML");
    // Control of the control: the parser does not see HTML in a code span, or
    // before a space. (The tangler refuses the span anyway, claim 13; this
    // only checks the agreement function.)
    agreement(MD, "# M\n\nA `<b>` span, and a < b.\n", out, Mode::CommonMark).expect("not HTML");
}

#[test]
fn control_a_dropped_rust_like_block_is_a_disagreement() {
    // A tangler that accepted a near-miss label and dropped the block would
    // emit only blank lines; the agreement counts the block as Rust.
    let blank = "// Generated from src/m.md by tangle/tangle.rs. Edit the Markdown, not this file.\n\n\n\n\n";
    for info in ["rs", "Rust", "RUST", "rust,ignore", "rust ignore", "rust{1}", "{.rust}", "text rust", "rust-ignore", "&#114;ust"] {
        let md = format!("# M\n\n```{info}\nfn hidden() {{}}\n```\n");
        for mode in MODES {
            let e = agreement(MD, &md, blank, mode).expect_err(&format!("```{info} dropped must be a disagreement ({mode:?})"));
            assert!(e.contains("fn hidden() {}"), "{info}: {e}");
        }
    }
    // Controls: labels that only contain the letters are not Rust.
    for info in ["trust", "text", "crust-notes", "first", ""] {
        let md = format!("# M\n\n```{info}\nnot code\n```\n");
        for mode in MODES {
            agreement(MD, &md, blank, mode).unwrap_or_else(|e| panic!("```{info} is not Rust ({mode:?}): {e}"));
        }
    }
}

#[test]
fn control_a_changed_tests_declaration_is_a_disagreement() {
    let md = "# M\n\n```rust\npub fn x() {}\n```\n";
    let tests = "# tests\n\n```rust\nuse super::*;\n#[test] fn t() { x(); }\n```\n";
    let path = Path::new("src/a/m.md");
    let (module, t_out) = tangle_file(path, md, Some(tests)).expect("control: tangles");
    for mode in MODES {
        outputs_agree(path, md, Some(tests), &module, t_out.as_deref(), mode).expect("control: the real outputs agree");
    }
    let declaration = "#[cfg(test)] #[path = \"m.tests.rs\"] mod tests;";
    assert!(module.ends_with(&format!("// md: src/a/m.tests.md\n{declaration}\n")), "control: the declaration's form:\n{module}");
    for changed in [
        module.replace(declaration, "#[path = \"m.tests.rs\"] mod tests;"),
        module.replace(declaration, "#[cfg(test)] #[path = \"x.tests.rs\"] mod tests;"),
        module.replace(declaration, "#[cfg(test)] #[path = \"m.tests.rs\"] pub mod tests;"),
        module.replace("// md: src/a/m.tests.md", "// md: src/a/x.tests.md"),
        module.replace("// md: src/a/m.tests.md\n", ""),
        format!("{module}\n"),
    ] {
        assert_ne!(changed, module);
        let e = outputs_agree(path, md, Some(tests), &changed, t_out.as_deref(), Mode::CommonMark).expect_err(&format!("a changed declaration must fail:\n{changed}"));
        assert!(e.contains("tests declaration") || e.contains("lines"), "{e}");
    }
}

#[test]
fn control_a_dropped_block_is_a_disagreement() {
    let md = "# M\n\n```rust\nfn a() {}\n```\n\n```rust\nfn b() {}\n```\n";
    let (real, _) = tangle_file(Path::new(MD), md, None).expect("control: tangles");
    agreement(MD, md, &real, Mode::CommonMark).expect("control: the real output agrees");
    // The same output with the second block dropped: its marker and its line
    // left blank.
    let dropped = real.replace("// md: src/m.md:7\n", "\n").replace("fn b() {}\n", "\n");
    assert_ne!(dropped, real, "the hand-made output must differ");
    let e = agreement(MD, md, &dropped, Mode::CommonMark).expect_err("a dropped block must be a disagreement");
    assert!(e.contains("fn b() {}"), "the disagreement names the dropped line: {e}");
    // A blank line in a block, dropped.
    let md = "# M\n\n```rust\nfn a() {}\n\nfn b() {}\n```\n";
    let (real, _) = tangle_file(Path::new(MD), md, None).expect("control: tangles");
    let lines: Vec<&str> = real.lines().collect();
    let shifted: String = lines.iter().enumerate().filter(|(i, _)| *i != 4).map(|(_, l)| format!("{l}\n")).collect::<String>() + "\n";
    agreement(MD, md, &shifted, Mode::CommonMark).expect_err("a line moved up must be a disagreement");
}

#[test]
fn control_a_non_rust_block_in_the_output_is_a_disagreement() {
    let md = "# M\n\n```text\nnot code\n```\n";
    let (real, _) = tangle_file(Path::new(MD), md, None).expect("control: tangles");
    agreement(MD, md, &real, Mode::CommonMark).expect("control: the real output agrees");
    let added = real.replacen("\n\n\n", "\n\n\nnot code\n", 1);
    let added: String = added.lines().take(md.lines().count()).map(|l| format!("{l}\n")).collect();
    let e = agreement(MD, md, &added, Mode::CommonMark).expect_err("a text block's content in the output must be a disagreement");
    assert!(e.contains("non-rust code block"), "{e}");
}

// ---------------------------------------------------------------------------
// The real sources and the inputs tests/tangle.rs accepts.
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
fn every_real_source_agrees_with_commonmark() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let mut modules = Vec::new();
    real_sources(&root.join("src"), &mut modules);
    modules.sort();
    assert!(modules.len() >= 15, "found only {} modules", modules.len());
    let mut with_tests = 0;
    let mut problems = Vec::new();
    for path in &modules {
        let rel = path.strip_prefix(root).unwrap();
        let text = fs::read_to_string(path).unwrap();
        let tests_path = path.with_file_name(format!("{}.tests.md", path.file_stem().unwrap().to_string_lossy()));
        let tests = fs::read_to_string(&tests_path).ok();
        with_tests += tests.is_some() as usize;
        match check(rel, &text, tests.as_deref()) {
            Outcome::Agrees => {}
            Outcome::Refused(e) => problems.push(format!("refused (tests/tangle.rs covers this): {e}")),
            Outcome::Disagrees(e) => problems.push(e),
            Outcome::Panicked(e) => problems.push(format!("{}: the tangler panicked: {e}", rel.display())),
        }
    }
    assert!(with_tests >= 9, "found only {with_tests} tests files");
    assert!(problems.is_empty(), "real sources that disagree with CommonMark:\n{}", problems.join("\n\n"));
}

#[test]
fn every_input_tests_tangle_accepts_agrees_with_commonmark() {
    let corpus = accepted_corpus::accepted_corpus();
    assert!(corpus.len() >= 80, "the corpus holds only {} inputs", corpus.len());
    let mut problems = Vec::new();
    for (md, tests) in &corpus {
        match check(Path::new(MD), md, tests.as_deref()) {
            Outcome::Agrees => {}
            Outcome::Refused(e) => problems.push(format!("refused, though tests/tangle.rs expects it to tangle: {e}\n--- document ---\n{md}")),
            Outcome::Disagrees(e) => problems.push(format!("{e}\n--- document ---\n{md}")),
            Outcome::Panicked(e) => problems.push(format!("the tangler panicked: {e}\n--- document ---\n{md}")),
        }
    }
    assert!(problems.is_empty(), "{} of {} inputs fail:\n\n{}", problems.len(), corpus.len(), problems.join("\n\n"));
}

// ---------------------------------------------------------------------------
// The cases the latest review found: refused, or accepted only in agreement.
// ---------------------------------------------------------------------------

#[test]
fn the_latest_reviews_cases_are_refused_or_agree() {
    let mut bodies: Vec<String> = [
        "- >     fn hidden(){}",
        "- -     fn hidden(){}",
        "1. >     fn hidden(){}",
        "> - >     fn hidden(){}",
        "- a\n  - b\n    >     fn hidden(){}",
        "10. a\n    >     fn hidden(){}",
        "-    a\n     >     fn hidden(){}",
        "para\n\n-   - -\n    fn hidden(){}",
        "para\n\n*    * * *\n     fn hidden(){}",
        "Title\n-   \n    fn hidden(){}",
        "-\u{a0}a",
        "-\u{0b}a",
        "1.\u{2003}a",
        "- <!--\n  fn hidden(){}\n  -->",
        "> <!--\n> fn hidden(){}\n> -->",
        "- > <!-- note -->",
        "*\u{3000}a",
        "-\u{a0}    fn hidden(){}",
    ]
    .iter()
    .map(|s| s.to_string())
    .collect();
    for b in ["- a\n  - b\n    >     fn hidden(){}", "10. a\n    >     fn hidden(){}", "-    a\n     >     fn hidden(){}"] {
        bodies.push(b.lines().map(|l| format!("> {l}")).collect::<Vec<_>>().join("\n"));
    }
    let mut problems = Vec::new();
    for body in &bodies {
        let md = format!("# M\n\n{body}\n\n```rust\nfn shown() {{}}\n```\n");
        match check(Path::new(MD), &md, None) {
            Outcome::Agrees | Outcome::Refused(_) => {}
            Outcome::Disagrees(e) => problems.push(format!("{body:?}: accepted, but disagrees:\n{e}")),
            Outcome::Panicked(e) => problems.push(format!("{body:?}: the tangler panicked: {e}")),
        }
    }
    assert!(problems.is_empty(), "{} of {} review cases fail:\n\n{}", problems.len(), bodies.len(), problems.join("\n\n"));
}

/// The eighth review's cases (claim 14 in `tests/tangle.rs`): a backtick
/// left open on one line, spans split by a GFM table, footnote definitions,
/// and the reviewer's ordinary-prose controls. Each is refused, or agrees
/// under both modes. They are whole documents, without `around`.
#[test]
fn the_eighth_reviews_cases_are_refused_or_agree() {
    let cases = [
        "a `\n#b `<x>` c\n",
        "a `\n__\nb `<x>` c\n",
        "a `\n**\nb `<x>` c\n",
        "a `\n= =\nb `<x>` c\n",
        "a `\n*\nb `<x>` c\n",
        "a `\n+\nb `<x>` c\n",
        "a `\n1.\nb `<x>` c\n",
        "a `\n2. b `<x>` c\n",
        "a `\n2) b `<x>` c\n",
        "> a `\nb `<x>` c\n",
        "> - a `\nb `<x>` c\n",
        "- > a `\n  > b `<x>` c\n",
        "- a `\n==\nb `<x>` c\n",
        "> a `\nb\n===\nc `<x>` d\n",
        "[a]: /u '`'\nb `\n`<x>` c\n",
        "[a]: /u\n'`'\nb `\n`<x>` c\n",
        "| h | i |\n|---|---|\n| `a | <x> b` |\n",
        "h | i\n--|--\n`a | <x> b`\n",
        "[^a]: x `\ny `<x>` z\n",
        "- a\n\n  b `\n  `<x>` c\n",
        "#[^1]: a\n[^1]: ~~~rust\n",
        "[^1]: ```rust\nfn hidden(){}\n",
        "\\<b> x\n",
        "&lt;b&gt; x\n",
        "`` `<b>` ``\n",
        "``a`<b>`\n",
        "`a``<b>``\n",
        "- `a\n  <b>` x\n",
        "> `a\n> <b>` x\n",
        "[`<b>`](u)\n",
        "[a`](u) `<b>`\n",
        "Title `<b>`\n===\n",
        "Title `\n<b>`\n---\n",
        "> a\n`<b>`\n",
        "`Vec<u8>` in a span\n",
        "a < b and c > d\n",
        "<= and >= here: x <= y\n",
        "an arrow -> and <- too\n",
        "a span `Vec<\nu8>` wraps\n",
        "a span `Option<T>` and\n`Vec<u8>` again\n",
        "x <3 y\n",
        "see https://example.com/a\n",
        "Use `<!-- -->` sparingly\n",
        "a\\` then `Vec<u8>`\n",
        "- item `Vec<u8>`\n  wrap `Box<T>`\n",
        "# Heading `Vec<u8>`\n",
        "| `Vec<u8>` | b |\n|---|---|\n",
        "a <_x> b\n",
        "a <-x and <-> \n",
    ];
    let mut problems = Vec::new();
    for md in cases {
        match check(Path::new(MD), md, None) {
            Outcome::Agrees | Outcome::Refused(_) => {}
            Outcome::Disagrees(e) => problems.push(format!("{md:?}: accepted, but disagrees:\n{e}")),
            Outcome::Panicked(e) => problems.push(format!("{md:?}: the tangler panicked: {e}")),
        }
    }
    assert!(problems.is_empty(), "{} of {} cases fail:\n\n{}", problems.len(), cases.len(), problems.join("\n\n"));
}

/// The ninth review's cases (claims 13 and 14 in `tests/tangle.rs`): link
/// destinations and titles, GFM tables, spans, `<` at the end of a line, and
/// footnote marks. Each is refused, or agrees under both modes.
#[test]
fn the_ninth_reviews_cases_are_refused_or_agree() {
    let cases = [
        "[a](x \"`\") <b>`\n",
        "[a](`) <b>`\n",
        "[a](<`>) <b>`\n",
        "![a](`) <b>`\n",
        "[a]: <`> \"<b>`\"\n",
        "[a](x\n\"`\") <b>`\n",
        "[a]\n\n[a]: `\n`<b>`\n",
        "`|` `<b>`\n--|--\n",
        "`a|b` `<c>`\n--|--\n",
        "h | `|` `<b>`\n--|--|--\n",
        "x | y\n--|--\n`|` `<b>` | z\n",
        "a <\ndiv> b\n",
        "a `x` <\n/b> b\n",
        "&#96;<b>`\n",
        "`a&#96;<b>`\n",
        "- a `x`\n\n  `<b>`\n",
        "- a `\n\n  ` <b>`\n",
        "Title `<b>`\n---\n",
        "~~`<b>`~~ and ~~a`~~ `<c>`\n",
        "www.example.com/`<b>`\n",
        "https://x.com/a`b <c>`\n",
        "a@b.c`<d>`\n",
        "~a`~ `<b>`\n",
        "[x]: /u\n`<b>`\n",
        "a [^1] b `<c>`\n",
        "[^1]\n",
        "regex [^a-z] here\n",
        "x\n[^a-z] wraps\n",
        "[a](<b`>) `<c>`\n",
        "[a]: <b`> `<c>`\n",
        "<`<b>`\n",
        "a <`b>` c\n",
        "*`<b>`*\n",
        "- [ ] `<b>`\n",
        "# M\n\nSee [the docs](`) <!-- hidden\nprose --> `.\n\n```rust\nfn a(){}\n```\n",
        "See [a](`) <span hidden>secret</span> `.\n",
        "[r][`] <b>`\n\n[`]: /u\n",
        "[a][r`] <b>`\n\n[r`]: /u\n",
        "[a](u '`') <b>`\n",
        "[a](u (`)) <b>`\n",
        "[a](u\n'`\n') <b>`\n",
        "`x` | `a|` <b> `\n--|--\n",
        "| `a|b` | `<c>` |\n|--|--|\n",
        "| `a\\|b` | `<c>` |\n|--|--|\n",
        "a\n\n`|` `<b>`\n-|-\n",
        "- `|` `<b>`\n  -|-\n",
        "> `|` `<b>`\n> -|-\n",
        "x <\n!-- c --> d\n",
        "Use `a < b || c` here.\n",
        "A closure `|x: Vec<u8>| x.len()` here.\n",
        "The `x | y` operator.\n\nAnd `Vec<u8>`.\n",
        "A span `x\ny` wraps, and later `Vec<u8>` is fine.\n",
        "Line one has `Vec<u8>`.\nLine two `wraps\nhere`.\n",
        "> a <\n> b\n",
        "a <\nb\n",
        "- a `x`\n- b `Vec<u8>`\n",
        "A `` ` `` then `Vec<u8>`.\n",
        "A ``` `` ``` then `Vec<u8>`.\n",
    ];
    let mut problems = Vec::new();
    for md in cases {
        match check(Path::new(MD), md, None) {
            Outcome::Agrees | Outcome::Refused(_) => {}
            Outcome::Disagrees(e) => problems.push(format!("{md:?}: accepted, but disagrees:\n{e}")),
            Outcome::Panicked(e) => problems.push(format!("{md:?}: the tangler panicked: {e}")),
        }
    }
    assert!(problems.is_empty(), "{} of {} cases fail:\n\n{}", problems.len(), cases.len(), problems.join("\n\n"));
}

/// The tenth review's cases: link reference definitions with multi-line
/// titles, footnote labels with an escaped `]`, tables, NUL, Unicode
/// whitespace, email autolinks, lists against fences, odd info strings and
/// `<` forms. Each is refused, or agrees under both modes.
#[test]
fn the_tenth_reviews_cases_are_refused_or_agree() {
    let cases: &[&str] = &[
        // link reference definition with a multi-line title
        "[a]: /u '\n```rust\nfn x() {}\n```\n'\n",
        "[a]: /u \"\n```rust\nfn x() {}\n```\n\"\n",
        "[a]: /u (\n```rust\nfn x() {}\n```\n)\n",
        "[a]:\n```rust\nfn x() {}\n```\n",
        "[a]: /u\n'\n```rust\nfn x() {}\n```\n'\n",
        // footnote label with escaped bracket
        "[^a\\]b]: x\n```rust\nfn x() {}\n```\n",
        "[^a\\]b]: x\n    y\n",
        "[^a\\]b]:\n```rust\nfn x() {}\n```\n",
        "[^\\]]: x\n```rust\nfn x() {}\n```\n",
        "[^]]: x\n",
        // tables
        "| a |\n| - |\n```rust\nfn x() {}\n```\n",
        "a | b\n--|--\n```rust\nfn x() {}\n```\n",
        "| a |\n| - |\n| ```rust |\nfn x() {}\n```\n",
        // NUL
        "```rust\nlet s = \"a\0b\";\n```\n",
        "\0```rust\nfn x() {}\n```\n",
        // unicode whitespace
        "\u{a0}```rust\nfn x() {}\n```\n",
        "```rust\nfn x() {}\n\u{a0}```\n```\n",
        "```rust\nfn x() {}\n```\u{85}\n```\n",
        "```rust\nfn x() {}\n```\u{b}\n```\n",
        "```rust\nfn x() {}\n```\u{c}\n```\n",
        // email autolink starting with a digit
        "<1`a@b.co> `x`\n",
        "<1@b.co>\n",
        "x <1@b.co>\n",
        // setext / heading
        "```rust\nfn x() {}\n```\n===\n",
        "# ```rust\nfn x() {}\n",
        // fence with backticks in tilde info
        "~~~ `rust`\nfn x() {}\n~~~\n",
        "~~~rust `\nfn x() {}\n~~~\n",
        "~~~ru`st\nfn x() {}\n~~~\n",
        // lists and fences
        "- a\n```rust\nfn x() {}\n```\n",
        "- a\n\n```rust\nfn x() {}\n```\n",
        "> a\n```rust\nfn x() {}\n```\n",
        "-\n```rust\nfn x() {}\n```\n",
        "- ```text\n```rust\nfn x() {}\n```\n",
        "1.\n  a\n",
        "-\n  a\n",
        "-\n    a\n",
        "- a\n  -\n    b\n",
        "- a\n  - b\n    - c\n      d\n",
        "10. a\n    b\n",
        "1)  a\n    b\n",
        "- a\n -\n   b\n",
        "* a\n  b\n      c\n",
        "+\ta\n",
        "-a\n    b\n",
        "- a\n\u{3000}b\n",
        // Info strings
        "```rust\u{200b}\nfn x() {}\n```\n",
        "```\u{200b}rust\nfn x() {}\n```\n",
        "```ｒｕｓｔ\nfn x() {}\n```\n",
        "```rust\n```\n",
        "````rust\n```\n````\n",
        "```rust\n````\n",
        "```rust\n   ```\n",
        "```rust\n    ```\nx\n```\n",
        "~~~rust\n~~~~~ \n",
        // html via entity in code span? 
        "`&lt;b>`\n",
        "a < b and c<d\n",
        "a <3 x\n",
        "<\n",
        "x <\n",
        "x <_a>\n",
        "x <=\n",
        "x <-a>\n",
        "x <a\n",
        // Line 1 header/BOM
        "\u{feff}```rust\nfn x() {}\n```\n",
        "\u{feff}\u{feff}```rust\nfn x() {}\n```\n",
        "```rust\r\nfn x() {}\r\n```\r\n",
        "```rust\nfn x() {}\n```",
        "```rust\nfn x() {}",
        "```rust\nfn x() {}\n```\r",
    
        "[^a\\]]: ```rust\nfn h(){}\n```\n",
        "[^a\\]b]: ```rust\nfn h(){}\n```\n",
        "[^\\]]: ```rust\nfn h(){}\n```\n",
        "[^a\\]]:\n    ```rust\n    fn h(){}\n    ```\n",
        "[^a\\]]: x\n```rust\nfn h(){}\n```\n",
        "[^a\\]]:    fn h(){}\n",
        "[^a\\]]: - ```rust\nfn h(){}\n```\n",
        "> [^a\\]]: ```rust\n> fn h(){}\n> ```\n",
        "- [^a\\]]: ```rust\n  fn h(){}\n  ```\n",
        "[^a]b]: ```rust\nfn h(){}\n```\n",
        "[^a] : ```rust\nfn h(){}\n```\n",
        "[^ a]: ```rust\nfn h(){}\n```\n",
        "[^a\\\\]: ```rust\nfn h(){}\n```\n",
        "[^a\\]]: <b>\n",
        "[^a\\]]: ~~~rust\nfn h(){}\n~~~\n",
        "[^a\\]]: ```text\nfn h(){}\n```\n",
    
        "# M\n\n[^a\\]]: ```rust\nfn hidden(){}\n",
        "# M\n\n[^a\\]]: ```rust\n  fn hidden(){}\n",
        "# M\n\n[^a\\]]: ```rust fn hidden(){}\n\nText.\n",
        "# M\n\n[^a\\]]: -     fn hidden(){}\n",
        "# M\n\n[^a\\]]: >     fn hidden(){}\n",
        "# M\n\nNote[^a\\]].\n\n[^a\\]]: A note.\n",
        "# M\n\n[^a\\]]: ```rust\n",
        "# M\n\n[^x\\]: y]: ```rust\n",
        "# M\n\n[^\\\\\\]]: -     fn hidden(){}\n",
    ];
    let mut problems = Vec::new();
    for md in cases {
        match check(Path::new(MD), md, None) {
            Outcome::Agrees | Outcome::Refused(_) => {}
            Outcome::Disagrees(e) => problems.push(format!("{md:?}: accepted, but disagrees:\n{e}")),
            Outcome::Panicked(e) => problems.push(format!("{md:?}: the tangler panicked: {e}")),
        }
    }
    assert!(problems.is_empty(), "{} of {} cases fail:\n\n{}", problems.len(), cases.len(), problems.join("\n\n"));
}

/// A tab after a fence's characters: pulldown-cmark does not close a fence
/// there, so the tangler must refuse every such line rather than close it.
#[test]
fn a_tab_after_a_fence_is_refused_or_agrees() {
    let mut problems = Vec::new();
    for tail in ["\t", " \t ", "\t\t"] {
        for md in [
            format!("# M\n\n```rust\nfn a() {{}}\n```{tail}\nfn prose_only() {{}}\n```\n"),
            format!("# M\n\n~~~rust\nfn b() {{}}\n~~~~{tail}\n\n~~~rust\nfn c() {{}}\n~~~\n"),
            format!("# M\n\n```text\nnote\n```{tail}\n\n```rust\nfn c() {{}}\n```\n"),
            format!("# M\n\n```text{tail}\nnote\n```\n"),
        ] {
            match check(Path::new(MD), &md, None) {
                Outcome::Refused(_) | Outcome::Agrees => {}
                Outcome::Disagrees(e) => problems.push(format!("{e}\n--- document ---\n{md}")),
                Outcome::Panicked(e) => problems.push(format!("the tangler panicked: {e}\n--- document ---\n{md}")),
            }
        }
    }
    assert!(problems.is_empty(), "{}", problems.join("\n\n"));
    // Control: with spaces instead, the tangler accepts and agrees.
    let md = "# M\n\n```rust\nfn a() {}\n```  \n\n```text\nnote\n``` \n";
    assert!(matches!(check(Path::new(MD), md, None), Outcome::Agrees), "control: spaces after closers agree");
}

// ---------------------------------------------------------------------------
// A generated corpus.
// ---------------------------------------------------------------------------

/// xorshift64*, with a fixed seed: the corpus is the same on every run.
struct Rng(u64);

impl Rng {
    fn next(&mut self) -> u64 {
        self.0 ^= self.0 >> 12;
        self.0 ^= self.0 << 25;
        self.0 ^= self.0 >> 27;
        self.0.wrapping_mul(0x2545_f491_4f6c_dd1d)
    }
    fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }
    fn pick<'a>(&mut self, xs: &[&'a str]) -> &'a str {
        xs[self.below(xs.len())]
    }
}

const CONTENT: &[&str] = &[
    "text", "a b c", "fn hidden(){}", "fn hidden(){}", "fn hidden(){}", "# H", "## H", "===", "---", "***", "* * *", "- - -", "___", "",
    // `<` forms: inline HTML, autolinks, and controls that are not HTML.
    "a <b>x</b> c", "<title> x", "see <details> here", "x <!-- c", "-->", "</p>", "a <?x?> b", "<!x> y", "<https://e.x/>", "<me@e.x>",
    "a < b", "x <3", "`<b>` y", "``a<b``", "a <= b", "a <", "div> b", "/b> c", "!-- c -->", "a <- b", "<_x", "&lt;b&gt;", "`a < b || c`",
    "[a](`) <b>`", "[a](x \"`\") <b>`", "![a](`) <b>`", "[r][`] <b>`", "[`]: /u",
    // GFM: footnotes, tables, strikethrough.
    "[^1]: note", "[^1]:     fn hidden(){}", "x[^1] y", "[^1]", "[^a-z] x", "[^a-z]: x", "[^a\\]]: x", "[^a\\]]: -     fn hidden(){}", "[^\\\\\\]]: ```rust", "<= b", "< x", "<3 y", "| a | b |", "|---|---|", "a | b", "~~x~~", "~~rust~~",
];

/// One generated line, and the prefix a line continuing its innermost
/// container would carry: its `>` markers as written and its list markers
/// (with their spaces) as spaces.
fn gen_line(r: &mut Rng, prev: Option<&str>) -> (String, String) {
    let roll = r.below(10);
    if roll < 2 {
        return (String::new(), String::new());
    }
    if roll < 4 {
        if let Some(cont) = prev {
            // A wrap at the previous line's text column, or one column off.
            let mut prefix = cont.to_string();
            match r.below(5) {
                0 => {
                    if prefix.ends_with(' ') {
                        prefix.pop();
                    }
                }
                1 => prefix.push(' '),
                _ => {}
            }
            let content = r.pick(CONTENT);
            return (format!("{prefix}{content}"), prefix);
        }
    }
    let lead = [0, 0, 0, 0, 1, 2, 3, 4, 5, 6][r.below(10)];
    let mut line = " ".repeat(lead);
    let mut cont = " ".repeat(lead);
    for _ in 0..[0, 1, 1, 2][r.below(4)] {
        match r.below(7) {
            0 => {
                line.push('>');
                cont.push('>');
            }
            1 => {
                line.push_str("> ");
                cont.push_str("> ");
            }
            k => {
                let marker = ["-", "*", "+", "1.", "10."][k - 2];
                let spaces = 1 + r.below(5);
                line.push_str(marker);
                line.push_str(&" ".repeat(spaces));
                cont.push_str(&" ".repeat(marker.len() + spaces));
            }
        }
        // Sometimes a little space after a container too.
        if r.below(4) == 0 {
            let s = " ".repeat(1 + r.below(3));
            line.push_str(&s);
            cont.push_str(&s);
        }
    }
    let content = if r.below(40) == 0 { "```rust" } else { r.pick(CONTENT) };
    line.push_str(content);
    (line, cont)
}

/// Prefixes a line of a multi-line pattern may carry.
const PATTERN_PREFIX: &[&str] = &["", "", "", "> ", ">", "- ", "  ", "- > ", "  > ", "> - ", "1. ", "   "];

/// Lines that the tangler might take for paragraph boundaries where
/// CommonMark does not, or the reverse.
const BOUNDARY: &[&str] = &[
    "#x", "#b", "# h", "__", "**", "= =", "===", "==", "---", "-", "*", "+", "1.", "2. b", "2) b", "> b", ">b", "b", "   b", "[a]: /u '`'", "[a]: /u", "'`'",
    "[a]: /u\n'`'", "- b", "  > b", "", "~~~", "a ` b ` c",
];

/// The multi-line patterns of claim 14: an odd backtick, boundary-like
/// lines, then a span holding `<x>`; table rows with spans and pipes; and
/// footnote definitions.
fn gen_pattern(r: &mut Rng) -> Vec<String> {
    let mut lines = Vec::new();
    match r.below(3) {
        0 => {
            let opener = ["a `", "a ``", "`a", "a\\`", "[a`](u)"][r.below(5)];
            lines.push(format!("{}{opener}", r.pick(PATTERN_PREFIX)));
            for _ in 0..r.below(3) {
                lines.push(format!("{}{}", r.pick(PATTERN_PREFIX), r.pick(BOUNDARY)));
            }
            let closer = ["b `<x>` c", "`<x>` c", "b ` <x> c", "b `` <x>` c", "<x>` c", "b `Vec<u8>` c"][r.below(6)];
            lines.push(format!("{}{closer}", r.pick(PATTERN_PREFIX)));
        }
        1 => {
            let lead = ["| ", "", "|"][r.below(3)];
            let tail = [" |", "", "|"][r.below(3)];
            lines.push(format!("{lead}h | i{tail}"));
            lines.push(format!("{lead}---|---{tail}"));
            for _ in 0..1 + r.below(2) {
                let cell = ["`a | <x> b`", "`<x>`", "`a|b`", "a `b | c` <x>", "`Vec<u8>`", "x", "`a \\| <x>`"][r.below(7)];
                lines.push(format!("{lead}{cell} | c{tail}"));
            }
        }
        _ => {
            if r.below(2) == 0 {
                lines.push("#[^1]: a".to_string());
            }
            let def = ["[^1]: a", "[^1]: ~~~rust", "[^1]: ```rust", "[^a]: x `", "[^1]:", "[^1]:     fn hidden(){}"][r.below(6)];
            lines.push(format!("{}{def}", r.pick(PATTERN_PREFIX)));
            for _ in 0..r.below(3) {
                lines.push([ "fn hidden(){}", "    fn hidden(){}", "~~~", "```", "  more", "y `<x>` z", ""][r.below(7)].to_string());
            }
        }
    }
    lines
}

fn gen_doc(r: &mut Rng) -> String {
    if r.below(3) == 0 {
        let mut lines = gen_pattern(r);
        if r.below(2) == 0 {
            let at = r.below(lines.len() + 1);
            lines.insert(at, "```rust\nfn shown(){}\n```".to_string());
        }
        return lines.join("\n") + "\n";
    }
    let n = 1 + r.below(5);
    let mut lines = Vec::new();
    let mut prev: Option<String> = None;
    for _ in 0..n {
        let (line, cont) = gen_line(r, prev.as_deref());
        prev = if line.trim().is_empty() { None } else { Some(cont) };
        lines.push(line);
    }
    if r.below(2) == 0 {
        let at = r.below(lines.len() + 1);
        lines.insert(at, "```rust\nfn shown(){}\n```".to_string());
    }
    lines.join("\n") + "\n"
}

#[test]
fn generated_documents_the_tangler_accepts_agree_with_commonmark() {
    // AGREEMENT_SEED and AGREEMENT_DOCS override the corpus for one-off
    // runs; the defaults are what the suite runs.
    let docs: usize = std::env::var("AGREEMENT_DOCS").ok().and_then(|s| s.parse().ok()).unwrap_or(40_000);
    let seed: u64 = std::env::var("AGREEMENT_SEED").ok().and_then(|s| u64::from_str_radix(s.trim_start_matches("0x"), 16).ok()).unwrap_or(0x5eed_d52c_0de5_0001);
    let mut r = Rng(seed | 1);
    let mut seen = HashSet::new();
    let (mut accepted, mut refused) = (0, 0);
    let mut failures = Vec::new();
    for _ in 0..docs {
        let md = gen_doc(&mut r);
        if !seen.insert(md.clone()) {
            continue;
        }
        match check(Path::new(MD), &md, None) {
            Outcome::Refused(_) => refused += 1,
            Outcome::Agrees => accepted += 1,
            Outcome::Disagrees(e) => {
                accepted += 1;
                failures.push(format!("{e}\n--- document ---\n{md}--- end ---"));
            }
            Outcome::Panicked(e) => failures.push(format!("the tangler panicked: {e}\n--- document ---\n{md}--- end ---")),
        }
    }
    let distinct = seen.len();
    let under = |m: &str| failures.iter().filter(|f| f.contains(&format!("{m} sees")) || f.contains(&format!("{m} opens"))).count();
    let stats = format!(
        "seed {seed:#x}: generated {docs} documents, {distinct} distinct; the tangler accepted {accepted} and refused {refused}; {} disagree or panic ({} under CommonMark, {} under Gfm)",
        failures.len(),
        under("CommonMark"),
        under("Gfm")
    );
    eprintln!("{stats}");
    // AGREEMENT_DUMP=1 prints every failure, not only the first ten.
    if std::env::var_os("AGREEMENT_DUMP").is_some() {
        eprintln!("{}", failures.join("\n\n"));
    }
    assert!(accepted >= 2_000, "the check is near vacuous: {stats}");
    let shown: Vec<&String> = failures.iter().take(10).collect();
    assert!(
        failures.is_empty(),
        "{stats}. The first {}:\n\n{}",
        shown.len(),
        shown.iter().map(|s| s.as_str()).collect::<Vec<_>>().join("\n\n")
    );
}

/// The tenth review's token generator: documents of 2 to 19 tokens drawn
/// from Markdown punctuation, containers, fences, odd whitespace and `<`
/// forms, joined with no structure. A fixed seed.
const TOKS: &[&str] = &[" ", " ", " ", "  ", "    ", "\t", ">", "> ", "- ", "-", "* ", "+ ", "1. ", "10. ", "1) ", "`", "``", "```", "````", "~~~", "~~", "~", "rust", "rust", "text", "<", "b", "b>", "\n", "\n", "\n", "\n", "\n\n", "[^1]:", "[a]: /u", "|", "--|--", "| - |", "#", "# ", "===", "---", "\\", "&", "'", "\"", "(", ")", "[", "]", ":", "x", "fn h(){}", "\u{a0}", "!", "/", "?", "<!--", "-->", "\r\n", "*", "_", "1", "[^", "]:", "^", "\\]", "&#96;", "&#60;", "\u{3000}", "\u{b}", "\u{c}", "\u{85}", "\u{0}", "a]", "[^1]", "    - ", "  - ", "   ", "~~~ rust"];

#[test]
fn token_documents_the_tangler_accepts_agree_with_commonmark() {
    let docs: usize = std::env::var("AGREEMENT_DOCS").ok().and_then(|s| s.parse().ok()).unwrap_or(40_000);
    let mut r = Rng(0x7e57_0000_0000_0007);
    let mut seen = HashSet::new();
    let mut accepted = 0;
    let mut failures = Vec::new();
    for _ in 0..docs {
        let k = 2 + r.below(18);
        let mut md = String::new();
        for _ in 0..k {
            md.push_str(r.pick(TOKS));
        }
        if r.below(2) == 0 {
            md.push_str("\n```rust\nfn s(){}\n```\n");
        }
        if r.below(3) == 0 {
            md = format!("```rust\nfn s(){{}}\n```\n{md}");
        }
        if !md.ends_with('\n') {
            md.push('\n');
        }
        if !seen.insert(md.clone()) {
            continue;
        }
        match check(Path::new(MD), &md, None) {
            Outcome::Refused(_) => {}
            Outcome::Agrees => accepted += 1,
            Outcome::Disagrees(e) => {
                accepted += 1;
                failures.push(format!("{e}\n--- document ---\n{md:?}"));
            }
            Outcome::Panicked(e) => failures.push(format!("the tangler panicked: {e}\n--- document ---\n{md:?}")),
        }
    }
    let stats = format!("token corpus: {docs} documents, {} distinct; the tangler accepted {accepted}; {} disagree or panic", seen.len(), failures.len());
    eprintln!("{stats}");
    assert!(accepted >= 1_000, "the check is near vacuous: {stats}");
    assert!(failures.is_empty(), "{stats}. The first {}:\n\n{}", failures.len().min(10), failures.iter().take(10).cloned().collect::<Vec<_>>().join("\n\n"));
}
