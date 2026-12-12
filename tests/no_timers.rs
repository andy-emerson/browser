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
//!
//! Knowing the time is not waiting (D138), but a wait can be written with
//! nothing but a clock read in a loop, and a loop can be disguised (a
//! `loop` with a `break`, a block as a `while` condition, a helper
//! function, an iterator's `take_while`, recursion, an event that sends
//! itself again). So reading a clock is kept to one small item, reviewed
//! once: `Clock` in `src/ui.md` (`CLOCK_ITEMS`), which holds no loop of any
//! kind. Everywhere else the clock's types and reads
//! (`Instant`, `Duration`, `elapsed`, `duration_since`, `SystemTime`,
//! `UNIX_EPOCH`) are forms of waiting, as before D138, and a call of
//! `Clock`'s reads is allowed only in the functions listed in
//! `CLOCK_READERS`, each of which holds no loop and doesn't call itself or
//! send an event. GLib's one-shot idle callback (`idle_add_local_once`), which
//! `linux.md` runs once per event, is not a wait either, and nor is the
//! name of logind's D-Bus signal `PrepareForSleep`, written as the string
//! literal `"PrepareForSleep"` (`linux.md`, "Waking from sleep"): it names
//! an event the browser listens for, so it is left out before the wait
//! forms are looked for (`wait_forms`).
//!
//! Controls: each form is found where it is written; each disguised wait
//! is caught, written with `Instant` or with `Clock`; a listed read is
//! not; the test hooks' own timers in
//! `main.md` are found when they are not left out; and the content rules'
//! compile (`compile_content_rules` in `linux.md`, the wait D57 names) is
//! still in the shipped code read, so leaving out too much can't make the
//! test pass.

#[path = "../tangle/tangle.rs"]
#[allow(dead_code)]
mod tangle;

use std::path::Path;

/// The forms of waiting, in Rust or in a page's script, anywhere.
const WAIT_FORMS: &[&str] = &[
    r"(?i)sleep",
    r"(?i)deadline",
    r"(?i)timeout",
    r"(?i)setinterval",
    r"\binterval\s*\(",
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

/// The clock's own types and reads, and a way to rename `Clock`: forms of
/// waiting everywhere but in `CLOCK_ITEMS`.
const CLOCK_FORMS: &[&str] = &[
    r"\bInstant\b",
    r"\bDuration\b",
    r"\belapsed\b",
    r"duration_since",
    r"\bSystemTime\b",
    r"\bUNIX_EPOCH\b",
    r"\bClock\s+as\b",
    r"=\s*Clock\s*;",
];

/// Loops of every kind, and what a disguised one is made of: none may be in
/// the clock's own items, nor in a function that reads it.
const LOOP_FORMS: &[&str] = &[r"\bloop\b", r"\bwhile\b", r"\bfor\b", r"take_while", r"send_event"];

/// A read of the clock, through `Clock`.
const CLOCK_READ: &str = r"\bClock\s*::\s*(unix_nanos|unix_secs)\b";

/// The one item that reads the clock: its types, by source.
const CLOCK_ITEMS: &[(&str, &str)] = &[("src/ui.md", "Clock")];

/// The functions that may read the clock (`CLOCK_READ`), by source: each is
/// reviewed, and holds no loop (`LOOP_FORMS`) and doesn't call itself.
const CLOCK_READERS: &[(&str, &str)] = &[
    // M4 T11: the lists' clock (D150), the one read the lists' expiry is judged by.
    ("src/main.md", "lists_now"),
    ("src/ui.md", "set_aside"),
    // W2: a damaged settings file kept beside the new one, named by the time.
    ("src/ui.md", "keep_aside"),
    // M5 part 2 T6: a damaged history set aside (D168), and a visit's time.
    ("src/ui.md", "set_history_aside"),
    ("src/main.md", "visit_time"),
    // W2 (the Human, 2026-12-04): the time of day a notice came, shown in the right pane's Notices.
    ("src/main.md", "notice_time"),
    // M6 T16: a damaged favorites file set aside, named by the time.
    ("src/ui.md", "set_favorites_aside"),
    ("src/testlog.md", "write"),
    // W1 (the Human, 2026-12-10): the Open of a page's file: link question
    // counts only a second after its box shows (a click meant for what was
    // there before can't answer it); a comparison of two reads, no wait.
    ("src/wrapper/linux.md", "mark_open_shown"),
    ("src/wrapper/linux.md", "open_press_ready"),
    ("src/wrapper/macos.md", "mark_open_shown"),
    ("src/wrapper/macos.md", "open_press_ready"),
];

fn forms_in(code: &str, forms: &[&'static str]) -> Vec<&'static str> {
    forms.iter().copied().filter(|f| regex::Regex::new(f).unwrap().is_match(code)).collect()
}

/// The wait forms in this code, with logind's signal name left out: the
/// string literal `"PrepareForSleep"` names an event, not a wait.
fn wait_forms(code: &str) -> Vec<&'static str> {
    forms_in(&code.replace("\"PrepareForSleep\"", ""), WAIT_FORMS)
}

fn all_forms() -> Vec<&'static str> {
    WAIT_FORMS.iter().chain(CLOCK_FORMS).copied().collect()
}

/// Whether an item is one of the clock's own (`CLOCK_ITEMS`): its struct,
/// or an inherent impl of it.
fn is_clock_item(rel: &str, item: &syn::Item) -> bool {
    let name = match item {
        syn::Item::Struct(s) => s.ident.to_string(),
        syn::Item::Impl(i) if i.trait_.is_none() => match &*i.self_ty {
            syn::Type::Path(p) => p.path.segments.last().map(|s| s.ident.to_string()).unwrap_or_default(),
            _ => String::new(),
        },
        _ => String::new(),
    };
    CLOCK_ITEMS.iter().any(|(r, n)| *r == rel && *n == name)
}

/// The functions of an item, each by name with its tokens; anything else
/// (a const, a static, a struct) is one unnamed piece. A module's items are
/// its own pieces.
fn pieces(item: &syn::Item) -> Vec<(String, String)> {
    use quote::ToTokens;
    match item {
        syn::Item::Fn(f) => vec![(f.sig.ident.to_string(), f.to_token_stream().to_string())],
        syn::Item::Impl(i) => i
            .items
            .iter()
            .map(|it| match it {
                syn::ImplItem::Fn(f) => (f.sig.ident.to_string(), f.to_token_stream().to_string()),
                other => (String::new(), other.to_token_stream().to_string()),
            })
            .collect(),
        syn::Item::Mod(m) => m.content.iter().flat_map(|(_, items)| items.iter().flat_map(pieces)).collect(),
        other => vec![(String::new(), other.to_token_stream().to_string())],
    }
}

/// What in this Rust (from source `rel`) is a wait, each as a line: a wait
/// form anywhere; in the clock's items, a loop; elsewhere a clock form,
/// and a clock read outside the listed readers, or in one that loops or
/// calls itself. With `shipped`, the items the shipped browser doesn't
/// hold are left out.
fn waits_in_rust(rel: &str, code: &str, shipped: bool) -> Vec<String> {
    use quote::ToTokens;
    let file = syn::parse_file(code).unwrap_or_else(|e| panic!("{rel} parses: {e}"));
    let read = regex::Regex::new(CLOCK_READ).unwrap();
    let mut out = Vec::new();
    for item in file.items.iter().filter(|item| !shipped || !not_shipped(attrs(item))) {
        let tokens = item.to_token_stream().to_string();
        let waits = wait_forms(&tokens);
        if !waits.is_empty() {
            out.push(format!("{rel}: {waits:?}"));
        }
        if is_clock_item(rel, item) {
            let loops = forms_in(&tokens, LOOP_FORMS);
            if !loops.is_empty() {
                out.push(format!("{rel}: the clock's own item holds a loop: {loops:?}"));
            }
            continue;
        }
        let clock = forms_in(&tokens, CLOCK_FORMS);
        if !clock.is_empty() {
            out.push(format!("{rel}: the clock outside its item: {clock:?}"));
        }
        for (name, body) in pieces(item) {
            if !read.is_match(&body) {
                continue;
            }
            if !CLOCK_READERS.iter().any(|(r, n)| *r == rel && *n == name) {
                out.push(format!("{rel}: {name:?} reads the clock and isn't a listed reader"));
                continue;
            }
            let loops = forms_in(&body, LOOP_FORMS);
            let calls_itself = regex::Regex::new(&format!(r"\b{name}\s*\(")).unwrap().find_iter(&body).count() > 1;
            if !loops.is_empty() || calls_itself {
                out.push(format!("{rel}: the reader {name} loops or calls itself: {loops:?}"));
            }
        }
    }
    out
}

/// A Markdown source tangled to Rust.
fn tangled(rel: &str) -> String {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let md = std::fs::read_to_string(root.join(rel)).unwrap_or_else(|e| panic!("read {rel}: {e}"));
    tangle::tangle_file(Path::new(rel), &md, None).unwrap_or_else(|e| panic!("{rel} tangles: {e}")).0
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
    let snippet = "std::thread::sleep(d); deadline; recv_timeout; setTimeout(f); setInterval(f); tokio::time::interval(d); \
                   ControlFlow::WaitUntil(t); ControlFlow::Poll; context.iteration(false); std::hint::spin_loop(); \
                   std::thread::yield_now(); requestAnimationFrame(f); requestIdleCallback(f); while (Date.now() < t) {} \
                   performance.now(); new Date(); let t: Instant; let d: Duration; x.elapsed(); a.duration_since(b); \
                   SystemTime::now(); UNIX_EPOCH; use ui::Clock as C; type C = Clock;";
    assert_eq!(forms_in(snippet, &all_forms()), all_forms(), "control: every form is found in a snippet that has it");
    assert_eq!(forms_in("iteration(true); glib::idle_add_local_once(f)", &all_forms()), Vec::<&str>::new(),
               "control: a blocking iteration and a one-shot idle callback are not waits on a clock");
    assert_eq!(wait_forms("bus.signal_subscribe(None, None, Some(\"PrepareForSleep\"), None, None, flags, f)"), Vec::<&str>::new(),
               "control: logind's signal name is not a wait");
    assert_eq!(wait_forms("\"PrepareForSleep\"; std::thread::sleep(d)"), vec![r"(?i)sleep"],
               "control: leaving out logind's signal name still finds a sleep beside it");
    assert!(!waits_in_rust("src/main.md", &tangled("src/main.md"), false).is_empty(),
            "control: main.md's test hooks hold timers, found when they are not left out");
    assert!(rust_of("src/wrapper/linux.md", true).contains("webkit_user_content_filter_store_save"),
            "control: the content rules' compile is in the shipped code read");
}

/// The disguised busy waits a reviewer wrote past round 3's check, each
/// written with `Instant` and with `Clock`, by what disguises it.
const DISGUISED_WAITS: &[(&str, &str)] = &[
    ("loop and break", "fn f(t: Instant) { loop { if Instant::now() >= t { break; } } }"),
    ("a block as a while condition", "fn f(t: Instant) { while { let n = Instant::now(); n < t } {} }"),
    ("a helper function", "fn not_yet(t: Instant) -> bool { Instant::now() < t } fn f(t: Instant) { while not_yet(t) {} }"),
    ("take_while", "fn f(t: Instant) { std::iter::repeat(()).take_while(|_| Instant::now() < t).count(); }"),
    ("recursion", "fn f(t: Instant) { if Instant::now() < t { f(t) } }"),
    ("an event sent again", "impl Browser { fn handle(&mut self, t: Instant) { if Instant::now() < t { let _ = self.proxy.send_event(AppEvent::Tick(t)); } } }"),
    ("loop and break, by Clock", "fn f(t: f64) { loop { if Clock::unix_secs() >= t { break; } } }"),
    ("a block as a while condition, by Clock", "fn f(t: f64) { while { let n = Clock::unix_secs(); n < t } {} }"),
    ("a helper function, by Clock", "fn not_yet(t: f64) -> bool { Clock::unix_secs() < t } fn f(t: f64) { while not_yet(t) {} }"),
    ("take_while, by Clock", "fn f(t: f64) { std::iter::repeat(()).take_while(|_| Clock::unix_secs() < t).count(); }"),
    ("recursion, by Clock", "fn f(t: f64) { if Clock::unix_secs() < t { f(t) } }"),
    ("an event sent again, by Clock", "impl Browser { fn handle(&mut self, t: f64) { if Clock::unix_secs() < t { let _ = self.proxy.send_event(AppEvent::Tick(t)); } } }"),
    ("Clock renamed", "use mako::ui::Clock as C; fn f(t: f64) { loop { if C::unix_secs() >= t { break; } } }"),
];

/// The same, in a listed reader (`set_aside`, in `src/ui.md`): a reader may
/// read the clock, but not loop, call itself or send an event.
const LISTED_READER_WAITS: &[(&str, &str)] = &[
    ("a listed reader that loops", "fn set_aside(t: u128) { loop { if Clock::unix_nanos() >= t { break; } } }"),
    ("a listed reader that calls itself", "fn set_aside(t: u128) { if Clock::unix_nanos() < t { set_aside(t) } }"),
    ("a listed reader that resends an event", "impl Files { fn set_aside(&self, t: u128) { if Clock::unix_nanos() < t { let _ = self.proxy.send_event(AppEvent::Tick(t)); } } }"),
];

#[test]
fn every_disguised_wait_is_caught() {
    for (what, code) in DISGUISED_WAITS {
        assert!(!waits_in_rust("src/main.md", code, true).is_empty(), "control: a disguised wait is caught: {what}: {code}");
    }
    for (what, code) in LISTED_READER_WAITS {
        assert!(!waits_in_rust("src/ui.md", code, true).is_empty(), "control: a disguised wait is caught: {what}: {code}");
    }
    let clock_loops = "impl Clock { pub fn unix_secs() -> f64 { loop { break SystemTime::now().elapsed().map_or(0.0, |d| d.as_secs_f64()); } } }";
    assert!(!waits_in_rust("src/ui.md", clock_loops, true).is_empty(), "control: a loop in the clock's own item is caught");
    let clock_elsewhere = "impl Clock { pub fn unix_secs() -> f64 { SystemTime::now().elapsed().map_or(0.0, |d| d.as_secs_f64()) } }";
    assert!(!waits_in_rust("src/main.md", clock_elsewhere, true).is_empty(),
            "control: an item named Clock outside src/ui.md is not the clock's item");
}

#[test]
fn knowing_the_time_is_not_a_wait() {
    let clock = "pub struct Clock; \
                 impl Clock { pub fn unix_secs() -> f64 { \
                     std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0.0, |d| d.as_secs_f64()) } }";
    assert_eq!(waits_in_rust("src/ui.md", clock, true), Vec::<String>::new(), "control: the clock's own item reads the clock");
    let reader = "fn set_aside(dir: &Path) -> String { format!(\"{}\", Clock::unix_nanos()) }";
    assert_eq!(waits_in_rust("src/ui.md", reader, true), Vec::<String>::new(), "control: a listed reader may read the clock");
    let unlisted = "impl Browser { fn other(&mut self) { let _ = ui::Clock::unix_secs(); } }";
    assert!(!waits_in_rust("src/main.md", unlisted, true).is_empty(), "control: an unlisted reader is caught");
}

#[test]
fn the_shipped_browser_waits_without_a_clock() {
    let sources = product_sources();
    for want in ["src/main.md", "src/ui.md", "src/viewer.md", "src/wrapper/linux.md", "assets/chrome/index.html", "assets/chrome/pane.html",
                 "assets/chrome/suggest.html",
                 "assets/terminal/terminal.html"] {
        assert!(sources.iter().any(|s| s == want), "control: {want} is among the product sources: {sources:?}");
    }
    let hits: Vec<String> = sources
        .iter()
        .flat_map(|s| {
            if s.ends_with(".md") {
                waits_in_rust(s, &tangled(s), true)
            } else {
                let forms = wait_forms(&page_of(s));
                if forms.is_empty() { vec![] } else { vec![format!("{s}: {forms:?}")] }
            }
        })
        .collect();
    assert!(hits.is_empty(), "the shipped browser waits on a clock: {hits:#?}");
    let ui = tangled("src/ui.md");
    for (_, name) in CLOCK_ITEMS {
        assert!(ui.contains(&format!("struct {name}")), "control: the clock's item {name} is in src/ui.md");
    }
}
