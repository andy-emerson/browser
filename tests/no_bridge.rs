//! M1 T11: the content view must never get a message bridge (WHY.md D7).
//!
//! Reads `src/views.rs` and fails if `build_content_view` mentions an IPC
//! handler, or if any view other than the chrome view does.

#[test]
fn content_view_has_no_message_handler() {
    let source = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/src/views.rs")).unwrap();
    let start = source.find("pub fn build_content_view").expect("build_content_view exists");
    let body = &source[start..];
    let end = body[1..].find("\npub fn ").map(|i| i + 1).unwrap_or(body.len());
    let body = &body[..end];
    for forbidden in ["with_ipc_handler", "ipc::", "postMessage", "with_custom_protocol", "with_asynchronous_custom_protocol"] {
        assert!(!body.contains(forbidden), "build_content_view must not use {forbidden}");
    }
}

#[test]
fn only_the_chrome_view_has_a_message_handler() {
    let src = concat!(env!("CARGO_MANIFEST_DIR"), "/src");
    let mut count = 0;
    for entry in walk(std::path::Path::new(src)) {
        let text = std::fs::read_to_string(&entry).unwrap();
        count += text.matches(".with_ipc_handler(").count();
    }
    assert_eq!(count, 1, "exactly one view (the chrome view) may register a message handler");
}

fn walk(dir: &std::path::Path) -> Vec<std::path::PathBuf> {
    let mut files = Vec::new();
    for entry in std::fs::read_dir(dir).unwrap() {
        let path = entry.unwrap().path();
        if path.is_dir() {
            files.extend(walk(&path));
        } else if path.extension().map_or(false, |e| e == "rs") {
            files.push(path);
        }
    }
    files
}
