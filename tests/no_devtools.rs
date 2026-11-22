//! M5 T20, B52: no view of the browser has the engine's developer tools in
//! a build users get, so no page's right-click menu shows WebKit's
//! "Inspect Element", on either system. wry turns them on by
//! default in every debug build (`devtools: true` under
//! `debug_assertions`, wry 0.57.1's `WebViewAttributes::default`; on macOS
//! through WebKit's private `developerExtrasEnabled`, on Linux WebKitGTK's
//! `enable-developer-extras`), and `cargo build` is a debug build, so each
//! view's builder must turn them off itself.
//!
//! Every web view is begun with `WebViewBuilder::new()` in
//! `src/wrapper/mod.md` (the trusted views in `build_trusted_view`, the
//! content views in `build_content_view`). The check reads that file's
//! code blocks and asks, for each place a builder is begun, that the same
//! code block turns developer tools off (`.with_devtools(false)`), and that
//! there are at least two such places, so moving one out of the file can't
//! pass by finding none. It fails if a view's builder leaves wry's default.
//!
//! Not covered: what the engine does with the setting. That is checked by
//! hand (B52): the manual check's step 48 right-clicks pages, links,
//! images and the browser's own views, and finds no "Inspect Element".

use std::path::Path;

fn code_blocks(markdown: &str) -> Vec<String> {
    let mut blocks = Vec::new();
    let mut current: Option<String> = None;
    for line in markdown.lines() {
        match &mut current {
            None if line.trim_start().starts_with("```rust") => current = Some(String::new()),
            Some(_) if line.trim_start().starts_with("```") => blocks.push(current.take().unwrap()),
            Some(block) => {
                block.push_str(line);
                block.push('\n');
            }
            None => {}
        }
    }
    blocks
}

fn builders_without_devtools_off(markdown: &str) -> (usize, Vec<String>) {
    let blocks: Vec<String> = code_blocks(markdown).into_iter().filter(|b| b.contains("WebViewBuilder::new()")).collect();
    let bad = blocks.iter().filter(|b| !b.contains(".with_devtools(false)")).cloned().collect();
    (blocks.len(), bad)
}

#[test]
fn every_view_turns_developer_tools_off() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let text = std::fs::read_to_string(root.join("src/wrapper/mod.md")).expect("read src/wrapper/mod.md");
    let (begun, bad) = builders_without_devtools_off(&text);
    assert!(begun >= 2, "expected the trusted and the content views' builders, found {begun}");
    assert!(bad.is_empty(), "a view's builder leaves wry's default developer tools on:\n{}", bad.join("\n---\n"));
}

/// The control: a builder that leaves the setting is found, one that turns
/// it off is passed, and a builder outside a code block isn't read.
#[test]
fn the_check_finds_a_builder_that_leaves_them() {
    let sample = "Prose: WebViewBuilder::new() here is not code.\n\n```rust\nfn a() { WebViewBuilder::new().with_url(\"x\"); }\n```\n\n```rust\nfn b() { WebViewBuilder::new().with_devtools(false); }\n```\n";
    let (begun, bad) = builders_without_devtools_off(sample);
    assert_eq!(begun, 2);
    assert_eq!(bad.len(), 1);
    assert!(bad[0].contains("fn a()"));
}
