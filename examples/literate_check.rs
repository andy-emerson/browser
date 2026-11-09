//! Equivalence check for literate sources (D52).
//!
//! Proves that a converted module's tangled code is its last hand-written
//! `.rs` version with only comments, plain doc comments and markers removed.
//! Both sides are lexed with proc-macro2 (the same token rules as rustc),
//! plain doc attributes are dropped, and the remaining token streams must be
//! identical, in order, including whether neighbouring punctuation is joined
//! (`+=` against `+ =`).
//!
//! A plain doc attribute is what a doc comment lexes to, `#[doc = "…"]` or
//! `#![doc = "…"]` with one string literal, whose text holds no fenced code
//! block (a doctest, opened by a line starting with three backticks or
//! tildes). Any other doc attribute (`#[doc(hidden)]`,
//! `#[doc = include_str!(…)]`) and any doc comment with a fence are kept as
//! tokens, so adding or removing one is a difference.
//!
//! It tangles the Markdown itself, with the same tangler as `build.rs`
//! (`tangle/tangle.rs`), and never reads `tangled/`, so a stale or missing
//! build output cannot affect the answer. Run it from the package root:
//!
//! ```text
//! cargo run --example literate_check -- src/layout.md [--rev <git revision>]
//! ```
//!
//! The original is `src/layout.rs` in the last commit (from HEAD back) that
//! has it, unless `--rev` names one. The tangled side is `src/layout.md`
//! tangled, with its `mod tests;` line replaced by an inline
//! `mod tests { ... }` holding `src/layout.tests.md` tangled, which is how
//! the original was written. Exits 0 when equivalent, 1 with the first
//! difference otherwise, and 2 when it cannot answer.

#[path = "../tangle/tangle.rs"]
#[allow(dead_code)]
mod tangle;

use std::path::Path;
use std::process::{exit, Command};

use proc_macro2::{Delimiter, Spacing, TokenStream, TokenTree};

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let (md, rev) = match args.as_slice() {
        [md] => (md.clone(), None),
        [md, flag, rev] if flag == "--rev" => (md.clone(), Some(rev.clone())),
        _ => die("usage: literate_check src/<module>.md [--rev <revision>]"),
    };
    let stem = md
        .strip_prefix("src/")
        .and_then(|s| s.strip_suffix(".md"))
        .filter(|s| !s.ends_with(".tests"))
        .unwrap_or_else(|| die("expected a module source such as src/layout.md"));
    let original_path = format!("src/{stem}.rs");
    let tests_md = format!("src/{stem}.tests.md");

    // The original.
    let rev = rev.unwrap_or_else(|| last_revision_with(&original_path));
    let original = git(&["show", &format!("{rev}:{original_path}")]);

    // The tangled side, tangled here, with the tests module put back inline.
    let tests_text = Path::new(&tests_md).exists().then(|| read(&tests_md));
    let (module, tests) =
        tangle::tangle_file(Path::new(&md), &read(&md), tests_text.as_deref()).unwrap_or_else(|e| die(&e));
    let mut generated = module.clone();
    let mut tests_from_line = usize::MAX;
    if let Some(tests) = tests {
        let file = Path::new(stem).file_name().unwrap().to_str().unwrap();
        let decl = format!("#[cfg(test)] #[path = \"{file}.tests.rs\"] mod tests;\n");
        let at = module.rfind(&decl).unwrap_or_else(|| die(&format!("{md}: tangled without the tests declaration")));
        if module.matches(&decl).count() != 1 || at + decl.len() != module.len() {
            die(&format!("{md}: the tests declaration must appear once, at the end"));
        }
        let before = &module[..at];
        tests_from_line = before.lines().count() + 2;
        generated = format!("{before}#[cfg(test)] mod tests {{\n{tests}}}\n");
    }

    let a = flatten(&original, &original_path, 0);
    let b = flatten_split(&generated, &md, &tests_md, tests_from_line);

    match a.iter().zip(&b).position(|(x, y)| x.text != y.text) {
        None if a.len() == b.len() => {
            println!(
                "equivalent: {} tokens; {rev}:{original_path} and {md}{} differ only in comments, plain doc comments and markers",
                a.len(),
                if tests_from_line == usize::MAX { String::new() } else { format!(" + {tests_md}") }
            );
        }
        found => {
            let i = found.unwrap_or(a.len().min(b.len()));
            eprintln!("NOT equivalent: first difference at token {i}");
            eprintln!("  original  {}", context(&a, i));
            eprintln!("  tangled   {}", context(&b, i));
            exit(1);
        }
    }
}

/// One significant token, with where it came from.
struct Tok {
    text: String,
    place: String,
}

fn flatten(source: &str, file: &str, line_offset: usize) -> Vec<Tok> {
    let stream: TokenStream = source.parse().unwrap_or_else(|e| die(&format!("{file}: does not lex: {e:?}")));
    let mut out = Vec::new();
    walk(stream, &mut out, &|line| format!("{file}:{}", line - line_offset));
    out
}

/// Like `flatten`, but lines from `tests_from` on are reported in the tests
/// file. Tangled code that does not lex cannot be the original, which did,
/// so that is a difference (exit 1) rather than a failure to answer.
fn flatten_split(source: &str, module: &str, tests: &str, tests_from: usize) -> Vec<Tok> {
    let stream: TokenStream = source.parse().unwrap_or_else(|e| {
        eprintln!("NOT equivalent: the tangled code of {module} does not lex: {e:?}");
        exit(1)
    });
    let mut out = Vec::new();
    walk(stream, &mut out, &|line| {
        if line >= tests_from {
            format!("{tests}:{}", line + 1 - tests_from)
        } else {
            format!("{module}:{line}")
        }
    });
    out
}

fn walk(stream: TokenStream, out: &mut Vec<Tok>, place: &dyn Fn(usize) -> String) {
    let trees: Vec<TokenTree> = stream.into_iter().collect();
    let mut i = 0;
    while i < trees.len() {
        if let Some(skip) = doc_attribute(&trees[i..]) {
            i += skip;
            continue;
        }
        let tree = &trees[i];
        let at = place(tree.span().start().line);
        match tree {
            TokenTree::Group(g) => {
                let (open, close) = match g.delimiter() {
                    Delimiter::Parenthesis => ("(", ")"),
                    Delimiter::Brace => ("{", "}"),
                    Delimiter::Bracket => ("[", "]"),
                    Delimiter::None => ("", ""),
                };
                out.push(Tok { text: open.into(), place: at });
                walk(g.stream(), out, place);
                out.push(Tok { text: close.into(), place: place(g.span().end().line) });
            }
            TokenTree::Punct(p) => {
                let joint = if p.spacing() == Spacing::Joint { "(joint)" } else { "" };
                out.push(Tok { text: format!("{}{joint}", p.as_char()), place: at });
            }
            TokenTree::Ident(id) => out.push(Tok { text: id.to_string(), place: at }),
            TokenTree::Literal(l) => out.push(Tok { text: l.to_string(), place: at }),
        }
        i += 1;
    }
}

/// If `trees` starts with a plain doc attribute, `#[doc = "…"]` or
/// `#![doc = "…"]` with one string literal and no fenced code block in its
/// text (which is what a plain doc comment lexes to), returns how many trees
/// it spans. Any other attribute, `doc` or not, is kept.
fn doc_attribute(trees: &[TokenTree]) -> Option<usize> {
    let TokenTree::Punct(hash) = trees.first()? else { return None };
    if hash.as_char() != '#' {
        return None;
    }
    let mut n = 1;
    if let Some(TokenTree::Punct(bang)) = trees.get(1) {
        if bang.as_char() == '!' {
            n = 2;
        }
    }
    let TokenTree::Group(g) = trees.get(n)? else { return None };
    if g.delimiter() != Delimiter::Bracket {
        return None;
    }
    let inner: Vec<TokenTree> = g.stream().into_iter().collect();
    let [TokenTree::Ident(id), TokenTree::Punct(eq), TokenTree::Literal(lit)] = inner.as_slice() else { return None };
    if id != "doc" || eq.as_char() != '=' {
        return None;
    }
    let text = string_value(&lit.to_string())?;
    let fenced = text.lines().any(|l| {
        let l = l.trim_start();
        l.starts_with("```") || l.starts_with("~~~")
    });
    (!fenced).then_some(n + 1)
}

/// The value of a string literal (`"…"` or `r#"…"#`), or `None` for any
/// other literal. Escapes other than `\n`, `\r`, `\t`, `\\` and quotes are
/// left as written, which is enough to find line starts.
fn string_value(lit: &str) -> Option<String> {
    if let Some(raw) = lit.strip_prefix('r') {
        let hashes = raw.len() - raw.trim_start_matches('#').len();
        let body = raw[hashes..].strip_prefix('"')?;
        return Some(body.strip_suffix(&format!("\"{}", "#".repeat(hashes)))?.to_string());
    }
    let body = lit.strip_prefix('"')?.strip_suffix('"')?;
    let mut out = String::new();
    let mut chars = body.chars();
    while let Some(c) = chars.next() {
        if c != '\\' {
            out.push(c);
            continue;
        }
        match chars.next() {
            Some('n') => out.push('\n'),
            Some('r') => out.push('\r'),
            Some('t') => out.push('\t'),
            Some(e @ ('\\' | '"' | '\'')) => out.push(e),
            Some(e) => {
                out.push('\\');
                out.push(e);
            }
            None => out.push('\\'),
        }
    }
    Some(out)
}

fn context(toks: &[Tok], i: usize) -> String {
    let from = i.saturating_sub(6);
    let to = (i + 6).min(toks.len());
    let text: Vec<String> = (from..to)
        .map(|k| if k == i { format!(">>{}<<", toks[k].text) } else { toks[k].text.clone() })
        .collect();
    let place = toks.get(i).map_or("(end of file)".to_string(), |t| t.place.clone());
    format!("at {place}: {}", text.join(" "))
}

/// The last commit, from HEAD back, in which `path` exists.
fn last_revision_with(path: &str) -> String {
    let last = git(&["rev-list", "-1", "HEAD", "--", path]);
    let last = last.trim();
    if last.is_empty() {
        die(&format!("{path} has no history in git"));
    }
    let exists = Command::new("git")
        .args(["cat-file", "-e", &format!("{last}:{path}")])
        .stderr(std::process::Stdio::null())
        .status();
    if exists.is_ok_and(|s| s.success()) {
        last.to_string()
    } else {
        // That commit removed it; the version before is the last one.
        format!("{last}^")
    }
}

fn git(args: &[&str]) -> String {
    let out = Command::new("git").args(args).output().unwrap_or_else(|e| die(&format!("git: {e}")));
    if !out.status.success() {
        die(&format!("git {}: {}", args.join(" "), String::from_utf8_lossy(&out.stderr).trim()));
    }
    String::from_utf8(out.stdout).unwrap_or_else(|_| die("git output is not UTF-8"))
}

fn read(path: &str) -> String {
    std::fs::read_to_string(path).unwrap_or_else(|e| die(&format!("{path}: {e}")))
}

fn die(message: &str) -> ! {
    eprintln!("literate_check: {message}");
    exit(2);
}
