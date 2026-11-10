//! Holds the literate source to D63: every `rust` code block is one or more
//! complete items (a function, a type, a `use`, an `impl` block, a `mod`, a
//! const, ...), so the blocks of a document can stand in any order.
//!
//! Each block is parsed on its own with `syn` (a dev-dependency only), as a
//! file that must hold at least one item and nothing else: a block split in
//! the middle of an item does not parse, and an inner attribute (`#![...]`)
//! is not an item and only works at the top of a file. Failures are
//! reported as `<file>:<line>` of the block's opening fence.
//!
//! The blocks are found by the tangler itself (`tangle/tangle.rs`), so this
//! check sees exactly the blocks the build compiles: in the tangler's output
//! a block's opening fence is a `// md:` marker naming its own line, and the
//! block's lines follow, copied unchanged, up to its closing fence, which is
//! the first line that differs from the Markdown.

#[path = "../tangle/tangle.rs"]
#[allow(dead_code)]
mod tangle;

use std::fs;
use std::path::{Path, PathBuf};

use tangle::tangle_file;

/// The sources held to the rule. Today's source was not written to it, so
/// this lists only the files that already pass; the four-part rewrite (D62,
/// D63) adds every file it rewrites, until the list is every source.
const ENFORCED: &[&str] = &[
    "src/address.tests.md",
    "src/content_rules.tests.md",
    "src/ipc.md",
    "src/ipc.tests.md",
    "src/layout.md",
    "src/layout.tests.md",
    "src/lib.md",
    "src/navigation.tests.md",
    "src/paste.md",
    "src/paste.tests.md",
    "src/platform/linux.md",
    "src/platform/macos.md",
    "src/platform/mod.md",
    "src/policy.tests.md",
    "src/pty.tests.md",
    "src/rows.tests.md",
    "src/testlog.md",
    "src/views.md",
];

/// A `rust` block: the line of its opening fence, and its code.
struct Block {
    line: usize,
    code: String,
}

/// The `rust` blocks of `md`, found in `out`, the tangler's output for it.
fn blocks(name: &str, md: &str, out: &str) -> Vec<Block> {
    let md: Vec<&str> = md.strip_prefix('\u{feff}').unwrap_or(md).lines().collect();
    let out: Vec<&str> = out.lines().collect();
    let mut found = Vec::new();
    for (i, l) in out.iter().enumerate().take(md.len()) {
        if *l != format!("// md: {name}:{}", i + 1) {
            continue;
        }
        let body: Vec<&str> = (i + 1..md.len()).map_while(|k| (out.get(k) == Some(&md[k])).then_some(md[k])).collect();
        found.push(Block { line: i + 1, code: body.join("\n") });
    }
    found
}

/// Why a block is not one or more complete items, if it is not.
fn not_items(code: &str) -> Option<String> {
    match syn::parse_file(code) {
        // syn's message for a text that is not even a token stream: here,
        // nearly always a bracket opened in one block and closed in another.
        Err(e) if e.to_string() == "cannot parse string into token stream" => Some("unbalanced brackets or an unterminated literal, as in an item split across blocks".into()),
        Err(e) => Some(format!("does not parse as complete items: {e}")),
        Ok(f) if !f.attrs.is_empty() || f.shebang.is_some() => Some("holds an inner attribute (`#![...]`), which is not an item".into()),
        Ok(f) if f.items.is_empty() => Some("holds no item".into()),
        Ok(_) => None,
    }
}

/// `<name>:<line>: <reason>` for every block of `md` that is not complete
/// items. `out` is the tangler's output for `md`.
fn failures(name: &str, md: &str, out: &str) -> Vec<String> {
    blocks(name, md, out)
        .iter()
        .filter_map(|b| not_items(&b.code).map(|why| format!("{name}:{}: {why}", b.line)))
        .collect()
}

/// Every Markdown source under `src/`, relative to the package root.
fn sources(dir: &Path, found: &mut Vec<PathBuf>) {
    for entry in fs::read_dir(dir).unwrap() {
        let entry = entry.unwrap();
        let kind = entry.file_type().unwrap();
        let path = entry.path();
        if kind.is_dir() {
            sources(&path, found);
        } else if kind.is_file() && path.extension().is_some_and(|e| e == "md") {
            found.push(path);
        }
    }
}

/// The failures of one real source, named like `src/x.md`. A tests file is
/// tangled with its module, as the build does.
fn check_source(name: &str) -> Vec<String> {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let text = fs::read_to_string(root.join(name)).unwrap_or_else(|e| panic!("{name}: {e}"));
    let out = match name.strip_suffix(".tests.md") {
        None => tangle_file(Path::new(name), &text, None).map(|(m, _)| m),
        Some(stem) => {
            let module = format!("{stem}.md");
            let module_text = fs::read_to_string(root.join(&module)).unwrap();
            tangle_file(Path::new(&module), &module_text, Some(&text)).map(|(_, t)| t.unwrap())
        }
    };
    failures(name, &text, &out.unwrap_or_else(|e| panic!("{e}")))
}

fn all_sources() -> Vec<String> {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let mut found = Vec::new();
    sources(&root.join("src"), &mut found);
    let mut names: Vec<String> = found.iter().map(|p| p.strip_prefix(root).unwrap().to_string_lossy().replace('\\', "/")).collect();
    names.sort();
    names
}

/// The rule itself: every block of every enforced file is complete items.
/// Fails, naming each block, when an enforced file gains a block split
/// mid-item, or when an enforced file is renamed or removed.
#[test]
fn enforced_sources_hold_only_complete_items() {
    let all = all_sources();
    let mut bad = Vec::new();
    for name in ENFORCED {
        assert!(all.iter().any(|n| n == name), "{name} is listed as enforced but is not a source");
        bad.extend(check_source(name));
    }
    assert!(bad.is_empty(), "blocks that are not complete items:\n{}", bad.join("\n"));
}

/// The checker itself: a block split in the middle of a function is
/// reported at its own line, and so are a block of statements, a block
/// with an inner attribute, and a block holding only a comment; whole
/// items of each kind pass. Fails if the checker stops finding blocks
/// (every sample would pass) or stops parsing them.
#[test]
fn the_checker_reports_split_items_and_passes_complete_ones() {
    let check = |md: &str| {
        let out = tangle_file(Path::new("src/m.md"), md, None).unwrap().0;
        failures("src/m.md", md, &out)
    };

    let split = "# M\n\n```rust\npub fn whole() {}\n```\n\nThe first half.\n\n```rust\npub fn half() -> u32 {\n    let x = 1;\n```\n\nThe second half.\n\n```rust\n    x + 1\n}\n```\n";
    let bad = check(split);
    assert_eq!(bad.len(), 2, "both halves should be reported: {bad:?}");
    assert!(bad[0].starts_with("src/m.md:9: "), "{bad:?}");
    assert!(bad[1].starts_with("src/m.md:16: "), "{bad:?}");

    for (code, what) in [("let x = 1;", "a statement"), ("#![allow(dead_code)]\npub fn x() {}", "an inner attribute"), ("// only a comment", "no item")] {
        let bad = check(&format!("# M\n\n```rust\n{code}\n```\n"));
        assert_eq!(bad.len(), 1, "{what} should be reported: {bad:?}");
        assert!(bad[0].starts_with("src/m.md:3: "), "{bad:?}");
    }

    let whole = "# M\n\n```rust\nuse std::fmt;\n```\n\n```rust\npub struct S {\n\n    a: u8,\n}\n```\n\n```text\nnot code {\n```\n\n```rust\nimpl fmt::Debug for S {\n    fn fmt(&self, f: &mut fmt::Formatter) -> fmt::Result {\n        write!(f, \"S\")\n    }\n}\n```\n\n```rust\n#[cfg(unix)]\nmod inner {}\nconst C: u8 = 1;\nmacro_rules! m { () => {} }\n```\n";
    let out = tangle_file(Path::new("src/m.md"), whole, None).unwrap().0;
    assert_eq!(blocks("src/m.md", whole, &out).len(), 4, "every rust block, and only those, should be found");
    assert_eq!(failures("src/m.md", whole, &out), Vec::<String>::new());
}

/// Not a check: lists every source's blocks that are not complete items.
/// Run with `cargo test --test complete_items -- --ignored --nocapture`
/// to see which files the four-part rewrite still has to bring under the
/// rule.
#[test]
#[ignore]
fn survey() {
    for name in all_sources() {
        let bad = check_source(&name);
        println!("{:4} {name}", bad.len());
        for b in &bad {
            println!("       {b}");
        }
    }
}
