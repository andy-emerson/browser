//! M1 T11: the content view must never get a message bridge (WHY.md D7),
//! but the two script-message handlers R3 allows (`ALLOWED_HANDLERS`).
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
    "ChromeMessage",
    "PaneMessage",
    "TerminalMessage",
    "ChromeState",
    "PaneState",
    "PaneRow",
    "PanePage",
    "MAX_MESSAGE_BYTES",
    "MAX_URL",
    "MAX_PASTE_BYTES",
];

/// A content view is begun in `wrapper::build_content_view` and finished in
/// `wrapper::build_content`, which each platform module defines and which
/// is handed the builder. Every definition of `build_content` is checked,
/// one per platform, and there must be at least two, so a platform's version
/// can't be skipped by moving it.
///
/// The content view's own code is more than those bodies: its handlers are
/// made by helpers (`open_new_window`, `pass_title`, ...) whose closures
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

/// The script-message handlers a content view may have (D7's exceptions,
/// the review's R3 at M5, 2026-11-23), each in an isolated world of ours
/// that a page can't reach: the click guard's (`makoGuard`, the anchoring
/// world: which press it holds back, `linux.md`, "The guard at the widget")
/// and the view's background read (`makoBackground`, a world of its own:
/// that the page's colour scheme changed, `linux.md`, "A view's
/// background"). Our own views talk through wry's IPC, which
/// `only_the_chrome_view_has_a_message_handler` holds to them.
const ALLOWED_HANDLERS: &[&str] = &["makoGuard", "makoBackground"];

/// The engines' calls that register or answer a script-message handler:
/// WebKitGTK's (`webkit_user_content_manager_register_script_message_handler`
/// and its world's variant, and the `script-message-received` signal) and
/// WebKit's on macOS (`addScriptMessageHandler:name:` and its variants).
const HANDLER_CALLS: &[&str] = &[
    "register_script_message_handler",
    "connect_script_message_received",
    "addScriptMessageHandler",
];

/// Every script-message handler a source names, where it registers or
/// answers one (`HANDLER_CALLS`, the name a string or a `const` of the same
/// file holding one) or where a script posts to one
/// (`messageHandlers.<name>`): as (what, name), the name `None` where the
/// call's name can't be read, which counts as a handler not allowed.
fn handlers_named(text: &str) -> Vec<(String, Option<String>)> {
    let consts: Vec<(String, String)> = regex_all(text, r#"const\s+([A-Z_][A-Z0-9_]*)\s*:\s*&str\s*=\s*"([^"]*)""#)
        .into_iter()
        .map(|c| (c[0].clone(), c[1].clone()))
        .collect();
    let mut found = Vec::new();
    for call in HANDLER_CALLS {
        for (at, _) in text.match_indices(call) {
            let rest = &text[at + call.len()..];
            let call_text = &rest[..rest.find(';').unwrap_or(rest.len()).min(400)];
            // The name: macOS's `name:` argument, or else the first argument.
            let arg = match call_text.find("name:") {
                Some(n) => &call_text[n + "name:".len()..],
                None => &call_text[..call_text.find(',').unwrap_or(call_text.len())],
            };
            let arg = &arg[..arg.find([',', ']', ';']).unwrap_or(arg.len())];
            let literal = regex_all(arg, r#""([^"]*)""#).into_iter().map(|c| c[0].clone()).next();
            let named = literal.or_else(|| {
                let words: Vec<String> = regex_all(arg, r"([A-Za-z_][A-Za-z0-9_]*)").into_iter().map(|c| c[0].clone()).collect();
                consts.iter().find(|(name, _)| words.contains(name)).map(|(_, value)| value.clone())
            });
            found.push((call.to_string(), named));
        }
    }
    for c in regex_all(text, r"messageHandlers\s*\.\s*([A-Za-z_$][A-Za-z0-9_$]*)") {
        found.push(("messageHandlers.".to_string(), Some(c[0].clone())));
    }
    found
}

/// Every place a source registers a script-message handler in the page's
/// own world, or could without the source saying which (R3: the two
/// allowed handlers live only in isolated worlds of ours, which a page
/// can't reach): WebKitGTK's `register_script_message_handler` without
/// `_in_world` (the page's world); macOS's `addScriptMessageHandler` with
/// no `contentWorld`, or with the page's (`pageWorld`); and a selector made
/// at run time from anything but a literal (`NSSelectorFromString`,
/// `Sel::register`, `sel_registerName`), or from a literal naming a
/// script-message handler call, which could reach the same unseen.
fn page_world_registrations(text: &str) -> Vec<String> {
    let snippet = |at: usize| {
        let rest = &text[at..];
        rest[..rest.find(';').unwrap_or(rest.len()).min(300)].to_string()
    };
    let mut found = Vec::new();
    for (at, _) in text.match_indices("register_script_message_handler") {
        if !text[at..].starts_with("register_script_message_handler_in_world") {
            found.push(snippet(at));
        }
    }
    for (at, _) in text.match_indices("addScriptMessageHandler") {
        let call = snippet(at);
        if !call.contains("contentWorld") || call.contains("pageWorld") || call.contains("page_world") {
            found.push(call);
        }
    }
    for maker in ["NSSelectorFromString", "Sel::register", "sel_registerName"] {
        for (at, _) in text.match_indices(maker) {
            let call = snippet(at);
            let arg = call[maker.len()..].trim_start().trim_start_matches(['(', '&', ' ']);
            let literal = arg.starts_with('"') || arg.starts_with("c\"") || arg.starts_with("ns_string!(\"");
            if !literal || call.contains("ScriptMessageHandler") {
                found.push(call);
            }
        }
    }
    found
}

/// R3: the two allowed handlers are registered only in isolated worlds,
/// on both systems' sources. Controls: a registration in the page's world
/// on each system, and a selector made at run time from a variable, are
/// each found; the isolated-world forms are not.
#[test]
fn script_message_handlers_are_registered_only_in_isolated_worlds() {
    let page_linux = "manager.register_script_message_handler(GUARD_HANDLER);";
    let world_linux = "manager.register_script_message_handler_in_world(GUARD_HANDLER, super::ANCHORING_WORLD);";
    let page_mac = r#"let _: () = msg_send![&*c, addScriptMessageHandler: &*h, name: ns_string!("makoGuard")];"#;
    let page_world_mac = r#"c.addScriptMessageHandler_contentWorld_name(&h, &WKContentWorld::pageWorld(mtm), ns_string!("makoGuard"));"#;
    let world_mac = r#"c.addScriptMessageHandler_contentWorld_name(&h, &world, ns_string!("makoGuard"));"#;
    let runtime = "let s = NSSelectorFromString(&name);";
    let literal = r#"let s = Sel::register(c"webView:didFinishNavigation:");"#;
    for bad in [page_linux, page_mac, page_world_mac, runtime] {
        assert_eq!(page_world_registrations(bad).len(), 1, "control: found in {bad}");
    }
    for good in [world_linux, world_mac, literal] {
        assert!(page_world_registrations(good).is_empty(), "control: not found in {good}");
    }

    let found: Vec<(String, String)> = product_files()
        .iter()
        .flat_map(|(path, text)| page_world_registrations(text).into_iter().map(move |c| (path.display().to_string(), c)))
        .collect();
    assert!(found.is_empty(), "script-message handlers registered outside an isolated world of ours (R3): {found:?}");
}

fn regex_all(text: &str, pattern: &str) -> Vec<Vec<String>> {
    regex::Regex::new(pattern)
        .unwrap()
        .captures_iter(text)
        .map(|c| c.iter().skip(1).map(|m| m.map_or(String::new(), |m| m.as_str().to_string())).collect())
        .collect()
}

/// D7, R3: no script-message handler but the two allowed. Every product
/// source is read (the Rust the compiler reads, and the scripts the
/// browser builds in, `assets/**/*.js` but the vendored), so a handler
/// added anywhere, under any name, on either system, fails here; and each
/// allowed one must be found, registered and posted to, so reading too
/// little can't pass. Controls: a third handler, by a string or by a
/// constant, and a script posting to one, are each found.
#[test]
fn content_views_have_only_the_two_allowed_script_message_handlers() {
    let third = r#"manager.register_script_message_handler_in_world("makoThird", WORLD);"#;
    assert_eq!(handlers_named(third), [("register_script_message_handler".to_string(), Some("makoThird".to_string()))]);
    let by_const = "const THIRD: &str = \"makoThird\";\nmanager.connect_script_message_received(Some(THIRD), f);";
    assert_eq!(handlers_named(by_const)[0].1.as_deref(), Some("makoThird"));
    let mac = r#"let _: () = msg_send![&*controller, addScriptMessageHandler: &*h, name: ns_string!("makoThird")];"#;
    assert_eq!(handlers_named(mac)[0].1.as_deref(), Some("makoThird"));
    let unread = "manager.register_script_message_handler(&name);";
    assert_eq!(handlers_named(unread)[0].1, None, "a name that can't be read is found as unknown");
    assert_eq!(handlers_named("window.webkit.messageHandlers.makoThird.postMessage(1)")[0].1.as_deref(), Some("makoThird"));

    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let mut sources = product_files();
    sources.extend(walk_ext(&root.join("assets"), "js").into_iter().filter(|p| !p.components().any(|c| c.as_os_str() == "vendor"))
        .map(|p| (p.clone(), std::fs::read_to_string(&p).unwrap())));
    let mut seen: Vec<(String, String, Option<String>)> = Vec::new();
    for (path, text) in &sources {
        for (what, name) in handlers_named(text) {
            seen.push((path.display().to_string(), what, name));
        }
    }
    let others: Vec<&(String, String, Option<String>)> =
        seen.iter().filter(|(_, _, n)| !n.as_deref().is_some_and(|n| ALLOWED_HANDLERS.contains(&n))).collect();
    assert!(others.is_empty(), "script-message handlers other than {ALLOWED_HANDLERS:?} (D7, R3): {others:?}");
    for name in ALLOWED_HANDLERS {
        let registered = seen.iter().any(|(_, w, n)| w == "register_script_message_handler" && n.as_deref() == Some(name));
        let posted = seen.iter().any(|(_, w, n)| w == "messageHandlers." && n.as_deref() == Some(name));
        assert!(registered && posted, "control: {name} registered and posted to: {seen:?}");
    }
}

fn walk_ext(dir: &Path, ext: &str) -> Vec<PathBuf> {
    let mut files = Vec::new();
    for entry in std::fs::read_dir(dir).unwrap_or_else(|e| panic!("{}: {e}", dir.display())) {
        let path = entry.unwrap().path();
        if path.is_dir() {
            files.extend(walk_ext(&path, ext));
        } else if path.extension().is_some_and(|e| e == ext) {
            files.push(path);
        }
    }
    files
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
