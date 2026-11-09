//! No time limit or polling in preparing the content rules (Linux).
//!
//! The browser waits for WebKit to compile its content rules before it
//! shows web content. That wait must not poll on a clock or give up after
//! a fixed time: it waits for WebKit's answer. This can't be observed from
//! outside (a compile is fast either way), so it is checked in the source:
//! the Rust that `src/platform/linux.md` tangles to, with its comments
//! removed, in the body of `compile_content_rules`, holds no sleep, no
//! clock, no deadline and no non-blocking main-context poll, and the file
//! never names `RULES_TIMEOUT`.
//!
//! Controls: the body is found and is the real one (it saves the rules to
//! WebKit's filter store), and the same search finds each forbidden form
//! in a snippet that has it, so a search that never matches can't pass.
//!
//! macOS (`src/platform/macos.md`) is not checked here.

#[path = "../tangle/tangle.rs"]
#[allow(dead_code)]
mod tangle;

use std::path::Path;

const FORBIDDEN: &[&str] =
    &["sleep", "RULES_TIMEOUT", "Instant", "Duration", "deadline", "timeout", "iteration(false)", "elapsed"];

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
    FORBIDDEN.iter().copied().filter(|f| code.contains(f)).collect()
}

fn linux_code() -> String {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let md = std::fs::read_to_string(root.join("src/platform/linux.md")).expect("read linux.md");
    let (code, _) = tangle::tangle_file(Path::new("src/platform/linux.md"), &md, None).expect("linux.md tangles");
    without_comments(&code)
}

#[test]
fn the_search_finds_each_forbidden_form() {
    let snippet = "fn f() { let deadline = std::time::Instant::now() + RULES_TIMEOUT; loop { context.iteration(false); std::thread::sleep(Duration::from_millis(1)); if x.elapsed() > timeout {} } }";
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
    assert!(!code.contains("RULES_TIMEOUT"), "linux.md still uses RULES_TIMEOUT");
}
