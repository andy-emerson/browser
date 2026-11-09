//! Holds the tangler (D52) to a real CommonMark parser (D61).
//!
//! The code a reader of the rendered Markdown sees as Rust must be exactly
//! the code the tangler compiles, and the Markdown must hold no HTML. This
//! file checks that against pulldown-cmark, a dev-dependency only: the
//! browser and `build.rs` never use it.
//!
//! For a text the tangler accepts, the agreement check asserts:
//!
//! - (a) pulldown-cmark finds no indented code block, no HTML block and no
//!   inline HTML, and every fenced code block whose info string is
//!   Rust-like (`rust`, `rs`, `Rust`, `rust,ignore`, ...) holds exactly the
//!   lines the tangler emitted, at the same line numbers;
//! - (b) no other code block's content, and nothing else, appears in the
//!   tangler's output: every other line is empty, a `// md:` marker on the
//!   opening line of a `rust` block, or the generated-file header on line 1;
//!   and a module with tests ends in exactly the tangler's tests
//!   declaration.
//!
//! The check runs over every real source and its tests file, under plain
//! CommonMark and with pulldown-cmark's GitHub extensions (footnotes,
//! tables, strikethrough). Controls show the check is not vacuous.

#[path = "../tangle/tangle.rs"]
#[allow(dead_code)]
mod tangle;

use std::collections::HashSet;
use std::fs;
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

/// Tangles `md` (with `tests`, if given) as `path` and holds both outputs
/// to the parser under every mode in `MODES`. A refusal is an error too.
fn check(path: &Path, md: &str, tests: Option<&str>) -> Result<(), String> {
    let (module, tests_out) = tangle_file(path, md, tests).map_err(|e| format!("refused: {e}"))?;
    let problems: Vec<String> = MODES.iter().filter_map(|&mode| outputs_agree(path, md, tests, &module, tests_out.as_deref(), mode).err()).collect();
    if problems.is_empty() {
        Ok(())
    } else {
        Err(problems.join("\n"))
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
fn control_an_indented_code_block_is_a_disagreement() {
    // Hand it the all-blank output a tangler that missed the indented block
    // would give.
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
    // Any inline HTML.
    agreement(MD, "# M\n\nA <b>bold</b> word.\n", out, Mode::CommonMark).expect_err("<b> is inline HTML");
    // Control of the control: the parser does not see HTML in a code span, or
    // before a space.
    agreement(MD, "# M\n\nA `<b>` span, and a < b.\n", out, Mode::CommonMark).expect("not HTML");
}

#[test]
fn control_a_dropped_block_or_a_moved_line_is_a_disagreement() {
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

// ---------------------------------------------------------------------------
// The real sources.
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
        if let Err(e) = check(rel, &text, tests.as_deref()) {
            problems.push(format!("{}: {e}", rel.display()));
        }
    }
    assert!(with_tests >= 9, "found only {with_tests} tests files");
    assert!(problems.is_empty(), "real sources that disagree with CommonMark:\n{}", problems.join("\n\n"));
}
