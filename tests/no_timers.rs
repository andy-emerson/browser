//! No timers in our own code (WHAT.md): the shipped browser waits only on
//! events. This can't be observed from outside (a wait on a clock and a
//! wait on an event look the same when both are quick), so it is checked in
//! the source: every product source, that is every Markdown source in
//! `src/` but the `.tests.md` files (`src/wrapper/macos.md` included), and
//! every file of `assets/` that the browser builds in (the `include_bytes!`
//! list in `src/wrapper/mod.md`) but the vendored third-party code, holds no
//! form of waiting on a clock.
//!
//! Rust is read as `syn` parses it, so comments are left out, and without
//! its top-level items under `#[cfg(feature = "test-hooks")]` or
//! `#[cfg(test)]`, which the shipped browser doesn't hold. Pages are read
//! whole, comments included: no comment of theirs names a form, and
//! stripping them can't be made safe without parsing JavaScript (a `/*` or
//! `//` inside a string would hide the code after it), so a comment that
//! names a form fails the test rather than code hiding behind a string.
//! Reading a clock for a timestamp (`SystemTime::now()` in Rust) is not a
//! wait, and nor is reading the steady clock to compare two moments
//! (`Instant::now()`, subtracting or comparing `Instant`s and `Duration`s,
//! `elapsed()`; D138), so the forms are words and types of waiting rather
//! than every mention of time. A loop whose condition reads a clock is a
//! wait (a busy wait), and is caught. GLib's one-shot idle callback
//! (`idle_add_local_once`), which `linux.md` runs once per event, is left
//! out for the same reason.
//!
//! Controls: each form is found where it is written; the test hooks' own
//! timers in `main.md` are found when they are not left out; and the
//! content rules' compile (`compile_content_rules` in `linux.md`, the wait
//! D57 names) is still in the shipped code read, so leaving out too much
//! can't make the test pass.

#[path = "../tangle/tangle.rs"]
#[allow(dead_code)]
mod tangle;

use std::path::Path;

/// The forms of waiting on a clock, in Rust or in a page's script.
const TIMER_FORMS: &[&str] = &[
    r"(?i)sleep",
    r"(?i)deadline",
    r"(?i)timeout",
    r"(?i)setinterval",
    r"\binterval\s*\(",
    r"\bwhile\b[^{;]*(Instant\s*::\s*now|\belapsed\b|duration_since|SystemTime\s*::\s*now)",
    r"\bWaitUntil\b",
    r"ControlFlow\s*::\s*Poll\b",
    r"iteration\s*\(\s*false\s*\)",
    r"spin_loop",
    r"yield_now",
    r"requestAnimationFrame",
    r"(?i)requestIdleCallback",
    r"\bDate\s*\.\s*now\b",
    r"\bperformance\s*\.\s*now\b",
    r"\bnew\s+Date\b",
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

/// A bundled page, whole.
fn page_of(rel: &str) -> String {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    std::fs::read_to_string(root.join(rel)).unwrap_or_else(|e| panic!("read {rel}: {e}"))
}

/// Every product source, by path from the package root: the Markdown in
/// `src/` but the tests, and the files the browser builds in from `assets/`
/// (read from `src/wrapper/mod.md`'s `include_bytes!` list, so a file in the
/// folder that isn't shipped, such as macOS's `.DS_Store`, is never read)
/// but the vendored code.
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
    let built_in = regex::Regex::new(r#"include_bytes!\("\.\./\.\./(assets/[^"]+)"\)"#).unwrap();
    all.extend(built_in.captures_iter(&page_of("src/wrapper/mod.md")).map(|c| c[1].to_string()));
    let mut ours: Vec<String> = all
        .into_iter()
        .filter(|p| (p.starts_with("src/") && p.ends_with(".md") && !p.ends_with(".tests.md")) || (p.starts_with("assets/") && !p.contains("/vendor/")))
        .collect();
    ours.sort();
    ours
}

#[test]
fn the_timer_search_finds_each_form_and_leaves_out_what_isnt_shipped() {
    let snippet = "std::thread::sleep(d); deadline; recv_timeout; setTimeout(f); \
                   setInterval(f); tokio::time::interval(d); while Instant :: now () < t {} ControlFlow::WaitUntil(t); ControlFlow::Poll; context.iteration(false); \
                   std::hint::spin_loop(); std::thread::yield_now(); requestAnimationFrame(f); requestIdleCallback(f); \
                   while (Date.now() < t) {} performance.now(); new Date()";
    assert_eq!(timer_forms(snippet), TIMER_FORMS, "control: every form is found in a snippet that has it");
    assert_eq!(timer_forms("SystemTime::now().duration_since(UNIX_EPOCH); iteration(true); glib::idle_add_local_once(f)"), Vec::<&str>::new(),
               "control: a timestamp, a blocking iteration and a one-shot idle callback are not waits on a clock");
    let compare = "const HOLD: Duration = Duration::from_millis(500); let t: Instant = Instant::now(); \
                   if now.saturating_duration_since(t) >= HOLD { } let late = t.elapsed() > HOLD; let d = Instant::now() - t; \
                   if Instant::now() >= t + HOLD { }";
    assert_eq!(timer_forms(compare), Vec::<&str>::new(),
               "control: reading the steady clock to compare two moments is not a wait (D138)");
    for wait in ["while Instant :: now () < t { }", "while t . elapsed () < HOLD { }", "while now . duration_since (t) < d { }",
                 "while SystemTime :: now () < t { }", "std :: thread :: sleep (HOLD)", "rx . recv_timeout (HOLD)",
                 "glib :: timeout_add_local (HOLD , f)", "ControlFlow :: WaitUntil (Instant :: now () + HOLD)",
                 "std :: thread :: park_timeout (HOLD)", "tokio :: time :: interval (HOLD)"] {
        assert!(!timer_forms(wait).is_empty(), "control: a wait is still caught: {wait}");
    }
    assert!(!timer_forms(&rust_of("src/main.md", false)).is_empty(),
            "control: main.md's test hooks hold timers, found when they are not left out");
    assert!(rust_of("src/wrapper/linux.md", true).contains("webkit_user_content_filter_store_save"),
            "control: the content rules' compile is in the shipped code read");
}

#[test]
fn the_shipped_browser_waits_without_a_clock() {
    let sources = product_sources();
    for want in ["src/main.md", "src/ui.md", "src/viewer.md", "src/wrapper/linux.md", "assets/chrome/index.html", "assets/chrome/pane.html",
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
