//! The Develop menu's inspector items act on web pages only, never on one of
//! the browser's own views (D220, D293, D294). Every view is built with the
//! engine's developer tools off (`tests/no_devtools.rs`); the engine's
//! developer extras are switched on later, and only on content views, by
//! main's Develop menu (`main.md`, "The Develop menu"). This check holds the
//! calls that switch them, and the inspector's, to that code.
//!
//! It reads the Rust the compiler reads, `tangled/` (generated from
//! `src/**/*.md` by `build.rs`, which runs before this test is compiled),
//! tests files left out, and finds the function each call is made in. Each
//! call may be made only in the functions named below:
//!
//! - main calls `wrapper::set_developer_extras` only in `content_view` (a
//!   content view as it is built) and `set_develop` (each running web
//!   page's view, inside its `Running::Page` arm), `wrapper::show_inspector`
//!   and `wrapper::page_source` only on `focused_web_page`'s view, which is
//!   a `Running::Page`'s only, and `wrapper::developer_extras` only in the
//!   test hooks' read (`log_devtools`);
//! - the platforms touch the engine's switch and its inspector only in
//!   those functions: WebKitGTK's `set_enable_developer_extras` and its
//!   `inspector()`, the Mac's `developerExtrasEnabled` and `_inspector`.
//!
//! So moving a call into the code of a trusted view, the Markdown viewer or
//! a grid fails here. It doesn't check what the engine does with the
//! setting: the `inspector` scenario reads it back from every view on Linux.

use std::path::Path;

fn read(file: &str) -> String {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    std::fs::read_to_string(root.join(file)).unwrap_or_else(|e| panic!("read {file}: {e}"))
}

/// Each function's name, where it starts (its `fn`) and its body, to its
/// closing brace, nested functions included in their parent's body.
fn functions(code: &str) -> Vec<(String, usize, String)> {
    let mut out = Vec::new();
    let bytes = code.as_bytes();
    let mut at = 0;
    while let Some(found) = code[at..].find("fn ") {
        let start = at + found;
        at = start + 3;
        let word_before = start > 0 && (bytes[start - 1].is_ascii_alphanumeric() || bytes[start - 1] == b'_');
        if word_before {
            continue;
        }
        let name: String = code[at..].chars().take_while(|c| c.is_alphanumeric() || *c == '_').collect();
        if name.is_empty() {
            continue;
        }
        let Some(open) = code[at..].find(['{', ';']).map(|i| at + i) else { break };
        if bytes[open] == b';' {
            continue;
        }
        let mut depth = 0;
        let mut end = open;
        for (i, b) in bytes.iter().enumerate().skip(open) {
            match b {
                b'{' => depth += 1,
                b'}' => {
                    depth -= 1;
                    if depth == 0 {
                        end = i;
                        break;
                    }
                }
                _ => {}
            }
        }
        out.push((name, start, code[start..=end].to_string()));
    }
    out
}

/// The innermost function each occurrence of `needle` is in.
fn callers(code: &str, needle: &str) -> Vec<String> {
    let fns = functions(code);
    let mut found = Vec::new();
    let mut at = 0;
    while let Some(i) = code[at..].find(needle) {
        let pos = at + i;
        at = pos + needle.len();
        let inner = fns
            .iter()
            .filter_map(|(name, start, body)| (*start <= pos && pos < start + body.len()).then_some((body.len(), name.clone())))
            .min();
        found.push(inner.map_or_else(|| "(outside any function)".to_string(), |(_, n)| n));
    }
    found.sort();
    found.dedup();
    found
}

fn body_of(code: &str, name: &str) -> String {
    functions(code).into_iter().find(|(n, _, _)| n == name).unwrap_or_else(|| panic!("no fn {name}")).2
}

#[test]
fn main_switches_developer_extras_on_content_views_only() {
    let main = read("tangled/main.rs");
    assert_eq!(callers(&main, "wrapper::set_developer_extras("), ["content_view", "set_develop"]);
    assert_eq!(callers(&main, "wrapper::show_inspector("), ["inspect"]);
    assert_eq!(callers(&main, "wrapper::page_source("), ["ask_source"]);
    assert_eq!(callers(&main, "wrapper::developer_extras("), ["log_devtools"]);

    let content_view = body_of(&main, "content_view");
    assert!(content_view.contains("wrapper::build_content_view("), "content_view builds a content view");

    let set_develop = body_of(&main, "set_develop");
    let arm = set_develop.find("if let Running::Page(p) = running").expect("set_develop switches web pages' views only");
    let call = set_develop.find("wrapper::set_developer_extras(&p.view").expect("on the web page's view");
    assert!(arm < call, "the call is inside the Running::Page arm");
    assert_eq!(set_develop.matches("set_developer_extras(").count(), 1);

    for user in ["inspect", "ask_source"] {
        let body = body_of(&main, user);
        assert!(body.contains("self.focused_web_page()"), "{user} acts on the focused web page");
        assert!(body.contains("(&p.view"), "{user} acts on that page's view");
    }
    let focused = body_of(&main, "focused_web_page");
    let arms: Vec<&str> = focused.lines().map(str::trim).filter(|l| l.contains("=>")).collect();
    assert_eq!(arms, ["Some(Running::Page(p)) => Some((id, p)),", "_ => None,"], "only a web page's view");
}

#[test]
fn the_platforms_touch_the_inspector_only_in_its_functions() {
    let linux = read("tangled/wrapper/linux.rs");
    assert_eq!(callers(&linux, "set_enable_developer_extras("), ["set_developer_extras"]);
    assert_eq!(callers(&linux, ".inspector()"), ["show_inspector", "watch_inspector"]);
    assert_eq!(callers(&linux, "watch_inspector("), ["build_content", "watch_inspector"]);
    let mac = read("tangled/wrapper/macos.rs");
    assert_eq!(callers(&mac, "developerExtrasEnabled"), ["developer_extras", "set_developer_extras"]);
    assert_eq!(callers(&mac, "_inspector"), ["show_inspector"]);
    let shared = read("tangled/wrapper/mod.rs");
    for needle in ["set_developer_extras", "show_inspector", "developerExtrasEnabled", "_inspector", "set_enable_developer_extras"] {
        assert!(!shared.contains(needle), "the shared wrapper builds every kind of view, and names no inspector call ({needle})");
    }
}

#[test]
fn the_reader_finds_each_call_s_function() {
    let code = "fn a() { x(); }\nfn b() { fn c() { x(); } y(); }\nconst Z: u8 = 0;\nfn d();\n";
    assert_eq!(callers(code, "x()"), ["a", "c"]);
    assert_eq!(callers(code, "y()"), ["b"]);
    assert_eq!(callers(code, "Z:"), ["(outside any function)"]);
}
