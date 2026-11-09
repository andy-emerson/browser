// The terminal's page as shipped (assets/terminal/terminal.html).
//
// - Its cursor doesn't blink: xterm.js is made with `cursorBlink: false`, or
//   without `cursorBlink: true` (xterm.js doesn't blink by default).
// - It holds no test-only function: `window.ub.screen()`, which the
//   integration tests read the terminal's text with, is not defined in it. A
//   test-hooks build supplies it some other way (tests/test_hooks.rs checks
//   the binaries).
//
// Both are read from the source, with its `//` comments removed. The
// integration terminal scenario observes the cursor on screen too.
//
// Controls: the options object found is the real one (it sets the
// scrollback), the page found is the real one (it defines `write` and
// `pasteAccepted` for Rust), and each pattern matches a snippet in the form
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

// The text of the object passed to `new Terminal(`, to its matching `}`.
fn terminal_options(code: &str) -> Option<&str> {
    let start = code.find("new Terminal(")?;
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

fn blinks() -> Regex {
    Regex::new(r"\bcursorBlink\s*:\s*(true|!0|1)\b").unwrap()
}

// `screen` defined as a function or property: `screen() {`, `screen:`,
// `.screen =`, or `"screen":`.
fn defines_screen() -> Regex {
    Regex::new(r#"\bscreen\s*\([^)]*\)\s*\{|\bscreen\s*:|\.screen\s*=[^=]|["']screen["']\s*:"#).unwrap()
}

#[test]
fn the_patterns_find_what_they_look_for() {
    for s in ["cursorBlink: true", "cursorBlink:true", "{ cursorBlink : !0 }"] {
        assert!(blinks().is_match(s), "control: {s}");
    }
    for s in ["cursorBlink: false", "fontSize: 13"] {
        assert!(!blinks().is_match(s), "control: {s}");
    }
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
fn the_terminal_cursor_does_not_blink() {
    let code = without_comments(&page());
    let options = terminal_options(&code).expect("terminal.html makes a Terminal with options");
    assert!(options.contains("scrollback"), "control: these are the real options:\n{options}");
    assert!(!blinks().is_match(options), "the terminal is made with a blinking cursor:\n{options}");
}

#[test]
fn the_shipped_terminal_page_defines_no_screen_function() {
    let code = without_comments(&page());
    assert!(code.contains("write(") && code.contains("pasteAccepted"), "control: this is the real page");
    let hits: Vec<&str> = defines_screen().find_iter(&code).map(|m| m.as_str()).collect();
    assert!(hits.is_empty(), "terminal.html defines window.ub.screen, a test hook: {hits:?}");
}
