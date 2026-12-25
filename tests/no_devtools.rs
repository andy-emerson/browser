//! M5 T20, B52: no view of the browser has the engine's developer tools in
//! a build users get, so no page's right-click menu shows WebKit's
//! "Inspect Element", on either system. wry turns them on by
//! default in every debug build (`devtools: true` under
//! `debug_assertions`, wry 0.57.1's `WebViewAttributes::default`; on macOS
//! through WebKit's private `developerExtrasEnabled`, on Linux WebKitGTK's
//! `enable-developer-extras`), and `cargo build` is a debug build, so each
//! view's builder must turn them off itself.
//!
//! Every web view is begun with `WebViewBuilder::new()` or, for a view
//! that shares a context (M5 part 2 T6: trusted pages' saved store),
//! `WebViewBuilder::new_with_web_context(`, in the wrapper's files (the
//! trusted views in `build_trusted_view`, the content views in
//! `build_content_view`, both in `src/wrapper/mod.md`, and the saved
//! store's own view in `src/wrapper/linux.md`). The check reads those
//! files' code blocks and asks, for each place a builder is begun, that the
//! same code block turns developer tools off (`.with_devtools(false)`), and
//! that there are at least two such places in `mod.md`, so moving one out
//! of the files can't pass by finding none. It fails if a view's builder
//! leaves wry's default.
//!
//! The Develop menu (D289, D293, D294) turns the engine's developer extras
//! on later, after a content view is built and only while Show Develop
//! menu is on (`set_developer_extras`); every builder still begins with
//! them off, so no view of ours ever has them, and a web page has them only
//! while Develop is on. `tests/devtools_pages_only.rs` holds that call, and
//! the inspector's, to the content views' code; the `inspector` scenario
//! reads the setting back from every view.
//!
//! Not covered here: what the engine does with the setting. The
//! `inspector` scenario checks it on Linux; on macOS it is checked by hand
//! (B52): the manual check's step 48 right-clicks pages, links, images and
//! the browser's own views, and finds no "Inspect Element" while Develop is
//! off.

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
    let begins = |b: &String| b.contains("WebViewBuilder::new()") || b.contains("WebViewBuilder::new_with_web_context(");
    let blocks: Vec<String> = code_blocks(markdown).into_iter().filter(begins).collect();
    let bad = blocks.iter().filter(|b| !b.contains(".with_devtools(false)")).cloned().collect();
    (blocks.len(), bad)
}

#[test]
fn every_view_turns_developer_tools_off() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"));
    let read = |file: &str| std::fs::read_to_string(root.join(file)).unwrap_or_else(|e| panic!("read {file}: {e}"));
    let (begun, mut bad) = builders_without_devtools_off(&read("src/wrapper/mod.md"));
    assert!(begun >= 2, "expected the trusted and the content views' builders, found {begun}");
    for platform in ["src/wrapper/linux.md", "src/wrapper/macos.md"] {
        bad.extend(builders_without_devtools_off(&read(platform)).1);
    }
    assert!(bad.is_empty(), "a view's builder leaves wry's default developer tools on:\n{}", bad.join("\n---\n"));
}

/// The control: a builder that leaves the setting is found, one that turns
/// it off is passed, and a builder outside a code block isn't read.
#[test]
fn the_check_finds_a_builder_that_leaves_them() {
    let sample = "Prose: WebViewBuilder::new() here is not code.\n\n```rust\nfn a() { WebViewBuilder::new().with_url(\"x\"); }\n```\n\n```rust\nfn b() { WebViewBuilder::new().with_devtools(false); }\n```\n\n```rust\nfn c(w: &mut WebContext) { WebViewBuilder::new_with_web_context(w).with_url(\"x\"); }\n```\n";
    let (begun, bad) = builders_without_devtools_off(sample);
    assert_eq!(begun, 3);
    assert_eq!(bad.len(), 2);
    assert!(bad[0].contains("fn a()") && bad[1].contains("fn c("));
}
