//! No time limit or polling in preparing the content rules (Linux).
//!
//! The browser waits for WebKit to compile its content rules before it
//! shows web content. That wait must not poll on a clock or give up after
//! a fixed time: it waits for WebKit's answer. This can't be observed from
//! outside (a compile is fast either way), so it is checked in the source:
//! the Rust that `src/wrapper/linux.md` tangles to, with its comments
//! removed, in the body of `compile_content_rules`, holds no sleep, no
//! clock, no deadline and no non-blocking main-context poll.
//!
//! Controls: the body is found and is the real one (it saves the rules to
//! WebKit's filter store), and the same search finds each forbidden form
//! in a snippet that has it, so a search that never matches can't pass.
//!
//! macOS (`src/wrapper/macos.md`) is not checked here.
//!
//! The last tests hold the whole shipped browser to the same rule (WHAT.md,
//! "No timers in our own code"): every product source, that is every
//! Markdown source in `src/` but the `.tests.md` files, and every bundled
//! page in `assets/` but the vendored third-party code and the terminal's
//! test hook. Rust is read as `syn` parses it, so comments are left out,
//! and without its top-level items under `#[cfg(feature = "test-hooks")]` or
//! `#[cfg(test)]`, which the shipped browser doesn't hold. Pages are read
//! without their comments. Reading a clock for a timestamp
//! (`SystemTime::now()`) is not a wait, so these forms are words and types
//! of waiting rather than every mention of time. Controls: each form is
//! found where it is written, and the test hooks' own timers in `main.md`
//! are found when they are not left out.

#[path = "../tangle/tangle.rs"]
#[allow(dead_code)]
mod tangle;

use std::path::Path;

const FORBIDDEN: &[&str] =
    &["sleep", "Instant", "Duration", "deadline", "timeout", "iteration(false)", "elapsed"];

/// The code with `//` comments removed (to the end of the line).
fn without_comments(code: &str) -> String {
    code.lines().map(|l| l.find("//").map_or(l, |i| &l[..i])).collect::<Vec<_>>().join("\n")
}

/// The body of `fn name`, from its first `{` to the matching `}`.
fn body<'a>(code: &'a str, name: &str) -> Option<&'a str> {
    let start = code.find(&format!("fn {name}("))?;
    let open = start + code[start..].find('{')?;
    let mut depth = 0;
    for (i, c) in code[open..].char_indices() {
        match c {
            '{' => depth += 1,
            '}' => {
                depth -= 1;
                if depth == 0 {
                    return Some(&code[open..open + i + 1]);
                }
            }
            _ => {}
        }
    }
    None
}

fn found(code: &str) -> Vec<&'static str> {
    let code = code.to_lowercase();
    FORBIDDEN.iter().copied().filter(|f| code.contains(&f.to_lowercase())).collect()
}

fn linux_code() -> String {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let md = std::fs::read_to_string(root.join("src/wrapper/linux.md")).expect("read linux.md");
    let (code, _) = tangle::tangle_file(Path::new("src/wrapper/linux.md"), &md, None).expect("linux.md tangles");
    without_comments(&code)
}

#[test]
fn the_search_finds_each_forbidden_form() {
    let snippet = "fn f() { let deadline = std::time::Instant::now() + limit; loop { context.iteration(false); std::thread::sleep(Duration::from_millis(1)); if x.elapsed() > timeout {} } }";
    assert_eq!(found(snippet), FORBIDDEN, "control: every form is found in a snippet that has it");
    assert_eq!(found(&without_comments("fn f() {} // sleep here")), Vec::<&str>::new(), "control: comments are not searched");
}

#[test]
fn compiling_the_content_rules_waits_without_a_clock() {
    let code = linux_code();
    let body = body(&code, "compile_content_rules").expect("compile_content_rules is in linux.md");
    assert!(body.contains("webkit_user_content_filter_store_save"), "control: this is the real compile:\n{body}");
    let hits = found(body);
    assert!(hits.is_empty(), "compile_content_rules still waits on a clock: {hits:?}\n{body}");
}

/// The forms of waiting on a clock, in Rust or in a page's script.
const TIMER_FORMS: &[&str] = &[
    r"(?i)sleep",
    r"\bInstant\b",
    r"\bDuration\b",
    r"(?i)deadline",
    r"(?i)timeout",
    r"(?i)setinterval",
    r"\belapsed\b",
    r"\bWaitUntil\b",
    r"ControlFlow\s*::\s*Poll\b",
    r"iteration\s*\(\s*false\s*\)",
];

fn timer_forms(code: &str) -> Vec<&'static str> {
    TIMER_FORMS.iter().copied().filter(|f| regex::Regex::new(f).unwrap().is_match(code)).collect()
}

/// Whether an item is left out of the shipped browser.
fn not_shipped(attrs: &[syn::Attribute]) -> bool {
    attrs.iter().any(|a| {
        a.path().is_ident("cfg") && {
            let cfg = a.meta.require_list().map(|l| l.tokens.to_string()).unwrap_or_default();
            cfg == "test" || cfg == "feature = \"test-hooks\""
        }
    })
}

/// The Rust a Markdown source tangles to, as tokens, without comments and,
/// if `shipped`, without the items the shipped browser doesn't hold.
fn rust_of(rel: &str, shipped: bool) -> String {
    use quote::ToTokens;
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let md = std::fs::read_to_string(root.join(rel)).unwrap_or_else(|e| panic!("read {rel}: {e}"));
    let (code, _) = tangle::tangle_file(Path::new(rel), &md, None).unwrap_or_else(|e| panic!("{rel} tangles: {e}"));
    let file = syn::parse_file(&code).unwrap_or_else(|e| panic!("{rel} parses: {e}"));
    file.items
        .iter()
        .filter(|item| !shipped || !not_shipped(attrs(item)))
        .map(|item| item.to_token_stream().to_string())
        .collect::<Vec<_>>()
        .join("\n")
}

/// An item's own outer attributes.
fn attrs(item: &syn::Item) -> &[syn::Attribute] {
    use syn::Item::*;
    match item {
        Const(i) => &i.attrs,
        Enum(i) => &i.attrs,
        ExternCrate(i) => &i.attrs,
        Fn(i) => &i.attrs,
        ForeignMod(i) => &i.attrs,
        Impl(i) => &i.attrs,
        Macro(i) => &i.attrs,
        Mod(i) => &i.attrs,
        Static(i) => &i.attrs,
        Struct(i) => &i.attrs,
        Trait(i) => &i.attrs,
        TraitAlias(i) => &i.attrs,
        Type(i) => &i.attrs,
        Union(i) => &i.attrs,
        Use(i) => &i.attrs,
        _ => &[],
    }
}

/// A bundled page without its `/* */`, `<!-- -->` and `//` comments (a `//`
/// only at the start of a line or after a space, so a URL's isn't one).
fn page_of(rel: &str) -> String {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let text = std::fs::read_to_string(root.join(rel)).unwrap_or_else(|e| panic!("read {rel}: {e}"));
    let blocks = regex::Regex::new(r"(?s)/\*.*?\*/|<!--.*?-->").unwrap().replace_all(&text, "");
    let lines = regex::Regex::new(r"(?m)(^|\s)//.*$").unwrap().replace_all(&blocks, "");
    lines.into_owned()
}

/// Every product source, by path from the package root: the Markdown in
/// `src/` but the tests, and the pages in `assets/` but the vendored code
/// and the terminal's test hook.
fn product_sources() -> Vec<String> {
    fn walk(root: &Path, dir: &Path, out: &mut Vec<String>) {
        for entry in std::fs::read_dir(root.join(dir)).unwrap().flatten() {
            let rel = dir.join(entry.file_name());
            if entry.file_type().unwrap().is_dir() {
                walk(root, &rel, out);
            } else {
                out.push(rel.to_string_lossy().replace('\\', "/"));
            }
        }
    }
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let mut all = Vec::new();
    walk(root, Path::new("src"), &mut all);
    walk(root, Path::new("assets"), &mut all);
    let mut ours: Vec<String> = all
        .into_iter()
        .filter(|p| {
            (p.starts_with("src/") && p.ends_with(".md") && !p.ends_with(".tests.md"))
                || (p.starts_with("assets/") && !p.contains("/vendor/") && p != "assets/terminal/test-hooks.js")
        })
        .collect();
    ours.sort();
    ours
}

#[test]
fn the_timer_search_finds_each_form_and_leaves_out_what_isnt_shipped() {
    let snippet = "std::thread::sleep(d); let t: Instant; let d: Duration; deadline; recv_timeout; setTimeout(f); \
                   setInterval(f); x.elapsed(); ControlFlow::WaitUntil(t); ControlFlow::Poll; context.iteration(false)";
    assert_eq!(timer_forms(snippet), TIMER_FORMS, "control: every form is found in a snippet that has it");
    assert_eq!(timer_forms("SystemTime::now().duration_since(UNIX_EPOCH); iteration(true)"), Vec::<&str>::new(),
               "control: a timestamp and a blocking iteration are not waits on a clock");
    assert!(!timer_forms(&rust_of("src/main.md", false)).is_empty(),
            "control: main.md's test hooks hold timers, found when they are not left out");
    assert!(page_of("assets/terminal/terminal.html").contains("addEventListener"),
            "control: a page's code is still there without its comments");
}

#[test]
fn the_shipped_browser_waits_without_a_clock() {
    let sources = product_sources();
    for want in ["src/main.md", "src/ui.md", "src/viewer.md", "src/wrapper/linux.md", "assets/chrome/index.html",
                 "assets/terminal/terminal.html"] {
        assert!(sources.iter().any(|s| s == want), "control: {want} is among the product sources: {sources:?}");
    }
    let hits: Vec<(String, Vec<&str>)> = sources
        .iter()
        .map(|s| (s.clone(), timer_forms(&if s.ends_with(".md") { rust_of(s, true) } else { page_of(s) })))
        .filter(|(_, forms)| !forms.is_empty())
        .collect();
    assert!(hits.is_empty(), "the shipped browser waits on a clock: {hits:?}");
}
