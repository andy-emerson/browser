// The terminal's page as shipped (assets/terminal/terminal.html) holds no
// test-only function: `window.ub.screen()`, which the integration tests read
// the terminal's text with, is not defined in it. A test-hooks build supplies
// it some other way (tests/test_hooks.rs checks the binaries).
//
// It is read from the source, with its `//` comments removed.
//
// Controls: the page found is the real one (it defines `write` and
// `pasteAccepted` for Rust), and the pattern matches a snippet in each form
// it must find, so a pattern that never matches can't pass.

use regex::Regex;

fn page() -> String {
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
    std::fs::read_to_string(root.join("assets/terminal/terminal.html")).expect("read terminal.html")
}

// The code with `//` comments removed (to the end of the line), keeping
// `://` in URLs.
fn without_comments(code: &str) -> String {
    let comment = Regex::new(r"(^|[^:])//.*$").unwrap();
    code.lines().map(|l| comment.replace(l, "$1").into_owned()).collect::<Vec<_>>().join("\n")
}

// `screen` defined as a function or property: `screen() {`, `screen:`,
// `.screen =`, or `"screen":`.
fn defines_screen() -> Regex {
    Regex::new(r#"\bscreen\s*\([^)]*\)\s*\{|\bscreen\s*:|\.screen\s*=[^=]|["']screen["']\s*:"#).unwrap()
}

#[test]
fn the_patterns_find_what_they_look_for() {
    for s in [
        "window.ub = { screen() { return 1; } }",
        "window.ub = { screen: () => 1 }",
        "window.ub.screen = function () {}",
        "Object.assign(window.ub, { \"screen\": f })",
    ] {
        assert!(defines_screen().is_match(s), "control: {s}");
    }
    for s in ["// the visible text of the screen", "fullscreen() {", "window.ub.screen()"] {
        assert!(!defines_screen().is_match(&without_comments(s)), "control: {s}");
    }
    assert_eq!(without_comments("a(); // b\nsrc=\"app://localhost/x\""), "a(); \nsrc=\"app://localhost/x\"");
}

#[test]
fn the_shipped_terminal_page_defines_no_screen_function() {
    let code = without_comments(&page());
    assert!(code.contains("write(") && code.contains("pasteAccepted"), "control: this is the real page");
    let hits: Vec<&str> = defines_screen().find_iter(&code).map(|m| m.as_str()).collect();
    assert!(hits.is_empty(), "terminal.html defines window.ub.screen, a test hook: {hits:?}");
}
