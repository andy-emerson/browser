//! M1 T11: the content view must never get a message bridge (WHY.md D7).
//!
//! Checks the Rust the compiler actually reads (D52): every `.rs` file under
//! `src/` (hand-written modules, and any stubs that load tangled files) plus
//! every `.rs` file under `tangled/` (generated from `src/**/*.md` by
//! `build.rs`, which always runs before this test is compiled). Walking both
//! trees keeps the check valid when a module moves between `src/x.rs` and
//! `src/x.md`, or when `main.rs`/`lib.rs` become stubs. The Markdown itself
//! is not read: its prose is not compiled, and its code is in `tangled/`.
//!
//! Generated tests files (`tangled/**/*.tests.rs`) are left out. They are
//! compiled only under `#[cfg(test)]`, so they are not part of the product,
//! and a test may name the method in a string to check for it.

use std::path::{Path, PathBuf};

const MESSAGE_BRIDGE: &str = ".with_ipc_handler(";

/// What a content view's builder must never be given: a message bridge,
/// the bridge's parsers, messages, limits or page API, or a custom scheme.
/// The bridge's items are those of the IPC section of `src/ui.md`, each
/// named here, since the module path (`ui::`) is shared with the rest of
/// the UI. `MAX_URL` is defined with the navigator, but it is also the
/// limit on a navigate message's input, so it is named too.
const FORBIDDEN: &[&str] = &[
    "with_ipc_handler",
    "postMessage",
    "with_custom_protocol",
    "with_asynchronous_custom_protocol",
    "ui::parse",
    "parse_pane",
    "parse_terminal",
    "parse_within",
    "no_fields",
    "ChromeMessage",
    "PaneMessage",
    "TerminalMessage",
    "ChromeState",
    "PaneState",
    "PaneRow",
    "PanePage",
    "MAX_MESSAGE_BYTES",
    "MAX_URL",
    "MAX_TERMINAL_INPUT_BYTES",
    "MAX_PASTE_BYTES",
];

/// A content view is begun in `wrapper::build_content_view` and finished in
/// `wrapper::build_content`, which each platform module defines and which
/// is handed the builder. Every definition of `build_content` is checked,
/// one per platform, and there must be at least two, so a platform's version
/// can't be skipped by moving it.
///
/// The content view's own code is more than those bodies: its handlers are
/// made by helpers (`refuse_new_window`, `pass_title`, ...) whose closures
/// are installed on the view. So every function a checked body calls, by
/// name or as a method, that its own file defines is checked too, and so on
/// from there. Moving code into a helper in the same file can't hide it.
/// Calls into other modules (`viewer::check`, `viewer::Reason::notice`) are not
/// followed: those are shared with the rest of the browser.
#[test]
fn content_view_has_no_message_handler() {
    let files = product_files();
    let mut roots = function_bodies(&files, "build_content_view");
    assert_eq!(roots.len(), 1, "build_content_view defined more than once: {:?}", roots.iter().map(|d| &d.0).collect::<Vec<_>>());
    let finished = function_bodies(&files, "build_content");
    assert!(finished.len() >= 2, "build_content should be defined by each platform module; found {:?}",
        finished.iter().map(|(p, _)| p).collect::<Vec<_>>());
    roots.extend(finished);

    let checked = reached_from(&files, roots);
    let helpers = checked.iter().filter(|(_, name, _)| name != "build_content_view" && name != "build_content").count();
    assert!(helpers > 0, "no helper of build_content_view was found: the call walk is broken");
    for (path, name, body) in &checked {
        for forbidden in FORBIDDEN {
            assert!(!body.contains(forbidden), "{name} in {} must not use {forbidden} (checked: {:?})",
                path.display(), checked.iter().map(|c| &c.1).collect::<Vec<_>>());
        }
    }
}

/// The given functions, and every function they call (transitively) that
/// is defined in the caller's own file, each once, as (file, name, body).
fn reached_from(files: &[(PathBuf, String)], roots: Vec<(PathBuf, String)>) -> Vec<(PathBuf, String, String)> {
    let mut seen: Vec<(PathBuf, String, String)> = Vec::new();
    let mut todo: Vec<(PathBuf, String, String)> =
        roots.into_iter().map(|(path, body)| { let name = defined_name(&body); (path, name, body) }).collect();
    while let Some((path, name, body)) = todo.pop() {
        if seen.iter().any(|(p, n, b)| *p == path && *n == name && *b == body) {
            continue;
        }
        let text = &files.iter().find(|(p, _)| *p == path).unwrap().1;
        for callee in called_names(&body[body.find('{').unwrap_or(0)..]) {
            for callee_body in bodies_in(&path, text, &callee) {
                todo.push((path.clone(), callee.clone(), callee_body));
            }
        }
        seen.push((path, name, body));
    }
    seen
}

/// The name in a body that starts `fn name(` or `fn name<`.
fn defined_name(body: &str) -> String {
    body["fn ".len()..].chars().take_while(|&c| is_ident(c as u8)).collect()
}

/// Every identifier directly followed by `(` (a call of a function or a
/// method, or a tuple constructor), each once.
fn called_names(code: &str) -> Vec<String> {
    let b = code.as_bytes();
    let mut names: Vec<String> = Vec::new();
    for (i, _) in code.match_indices('(') {
        let start = (0..i).rev().take_while(|&j| is_ident(b[j])).last();
        if let Some(start) = start {
            let name = code[start..i].to_string();
            if !names.contains(&name) {
                names.push(name);
            }
        }
    }
    names
}

/// Every definition of `fn name` in one file, each from its signature to
/// its closing brace.
fn bodies_in(path: &Path, text: &str, name: &str) -> Vec<String> {
    let needle = format!("fn {name}");
    text.match_indices(&needle)
        .map(|(i, _)| i)
        .filter(|&i| {
            let after = text.as_bytes().get(i + needle.len());
            let before = if i == 0 { None } else { text.as_bytes().get(i - 1) };
            matches!(after, Some(b'(') | Some(b'<')) && !before.is_some_and(|&c| is_ident(c))
        })
        .map(|start| {
            let end = matching_brace_end(&text[start..])
                .unwrap_or_else(|| panic!("{name} in {} has no balanced body", path.display()));
            text[start..start + end].to_string()
        })
        .collect()
}

#[test]
fn only_the_chrome_view_has_a_message_handler() {
    let files = product_files();
    let found: Vec<String> = files
        .iter()
        .flat_map(|(path, text)| text.match_indices(MESSAGE_BRIDGE).map(move |_| path.display().to_string()))
        .collect();
    assert_eq!(
        found.len(),
        1,
        "exactly one view (the chrome view) may register a message handler; found {MESSAGE_BRIDGE} in {found:?}"
    );
    let trusted = function_body(&files, "build_trusted_view");
    assert!(trusted.contains(MESSAGE_BRIDGE), "the one message handler must be in build_trusted_view");
}

/// The product's Rust sources: `src/**/*.rs` and `tangled/**/*.rs`, minus
/// generated `*.tests.rs`. Panics if `tangled/` is missing or holds no
/// product Rust, so a broken setup can't pass by checking nothing.
fn product_files() -> Vec<(PathBuf, String)> {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let tangled = root.join("tangled");
    assert!(tangled.is_dir(), "{} is missing: build.rs should have generated it", tangled.display());
    let generated: Vec<PathBuf> = walk(&tangled).into_iter().filter(|p| !is_tests_file(p)).collect();
    assert!(!generated.is_empty(), "{} holds no product .rs files: build.rs should have generated them", tangled.display());

    let mut files = walk(&root.join("src"));
    files.extend(generated);
    files.into_iter().map(|p| (p.clone(), std::fs::read_to_string(&p).unwrap())).collect()
}

fn is_tests_file(path: &Path) -> bool {
    path.file_name().and_then(|n| n.to_str()).is_some_and(|n| n.ends_with(".tests.rs"))
}

/// The text of `fn name` from its signature to its closing brace. Panics
/// unless exactly one product file defines it exactly once.
fn function_body(files: &[(PathBuf, String)], name: &str) -> String {
    let defs = function_bodies(files, name);
    assert_eq!(defs.len(), 1, "{name} defined more than once: {:?}", defs.iter().map(|d| &d.0).collect::<Vec<_>>());
    defs.into_iter().next().unwrap().1
}

/// Every definition of `fn name` in the product, with its file, each from
/// its signature to its closing brace. Panics if there is none.
fn function_bodies(files: &[(PathBuf, String)], name: &str) -> Vec<(PathBuf, String)> {
    let defs: Vec<(PathBuf, String)> = files
        .iter()
        .flat_map(|(path, text)| bodies_in(path, text, name).into_iter().map(move |body| (path.clone(), body)))
        .collect();
    assert!(!defs.is_empty(), "{name} not found in any product source");
    defs
}

/// Byte offset just past the brace closing the first `{` in `code`, ignoring
/// braces inside comments, string literals and char literals.
fn matching_brace_end(code: &str) -> Option<usize> {
    let b = code.as_bytes();
    let (mut i, mut depth, mut opened) = (0, 0usize, false);
    while i < b.len() {
        match b[i] {
            b'/' if b.get(i + 1) == Some(&b'/') => {
                while i < b.len() && b[i] != b'\n' {
                    i += 1;
                }
            }
            b'/' if b.get(i + 1) == Some(&b'*') => {
                i += 2;
                while i + 1 < b.len() && !(b[i] == b'*' && b[i + 1] == b'/') {
                    i += 1;
                }
                i += 1;
            }
            b'r' if matches!(b.get(i + 1), Some(b'"') | Some(b'#')) && (i == 0 || !is_ident(b[i - 1])) => {
                let hashes = b[i + 1..].iter().take_while(|&&c| c == b'#').count();
                if b.get(i + 1 + hashes) == Some(&b'"') {
                    let close = format!("\"{}", "#".repeat(hashes));
                    let from = i + 2 + hashes;
                    i = from + code[from..].find(&close)? + close.len() - 1;
                }
            }
            b'"' => {
                i += 1;
                while i < b.len() && b[i] != b'"' {
                    i += if b[i] == b'\\' { 2 } else { 1 };
                }
            }
            b'\'' => {
                // A char literal ('x', '\n', '\u{7b}'); otherwise a lifetime.
                if b.get(i + 1) == Some(&b'\\') {
                    i += 2;
                    while i < b.len() && b[i] != b'\'' {
                        i += 1;
                    }
                } else if let Some(c) = code[i + 1..].chars().next() {
                    if code[i + 1 + c.len_utf8()..].starts_with('\'') {
                        i += c.len_utf8() + 1;
                    }
                }
            }
            b'{' => {
                depth += 1;
                opened = true;
            }
            b'}' => {
                depth = depth.checked_sub(1)?;
                if opened && depth == 0 {
                    return Some(i + 1);
                }
            }
            _ => {}
        }
        i += 1;
    }
    None
}

fn is_ident(c: u8) -> bool {
    c.is_ascii_alphanumeric() || c == b'_'
}

fn walk(dir: &Path) -> Vec<PathBuf> {
    let mut files = Vec::new();
    for entry in std::fs::read_dir(dir).unwrap_or_else(|e| panic!("{}: {e}", dir.display())) {
        let path = entry.unwrap().path();
        if path.is_dir() {
            files.extend(walk(&path));
        } else if path.extension().is_some_and(|e| e == "rs") {
            files.push(path);
        }
    }
    files.sort();
    files
}
