// The Markdown inputs `tests/tangle.rs` expects the tangler to accept,
// copied here so that `tests/commonmark_agreement.rs` can hold each of them
// to a real CommonMark parser. Each entry is a module's text and, when the
// test gives one, its tests text. When a test in `tests/tangle.rs` gains an
// accepted input, add it here too; `commonmark_agreement.rs` checks that
// every entry here is still accepted.

const SIMPLE: &str = "# M\n\n```rust\npub fn x() {}\n```\n";
const SIMPLE_TESTS: &str = "# tests\n\n```rust\nuse super::*;\n#[test] fn t() { x(); }\n```\n";

fn in_block(code: &str) -> String {
    format!("# M\n\n```rust\n{code}\n```\n")
}

fn around(body: &str) -> String {
    format!("# M\n\n{body}\n\n```rust\nfn shown() {{}}\n```\n")
}

pub fn accepted_corpus() -> Vec<(String, Option<String>)> {
    let mut c: Vec<(String, Option<String>)> = Vec::new();
    let mut m = |md: &str| c.push((md.to_string(), None));

    // Claim 1.
    m("# M\n\nSome prose with fn prose_only() {}.\n\n```rust\nfn kept() {}\n```\n\nMore prose.\n");
    let plain = "# M\n\n```rust\nfn x() {}\n```\n";
    m(plain);
    m(&format!("\u{feff}{plain}"));
    m("\u{feff}```rust\nfn first() {}\n```\n");
    let lf = "# M\n\nProse.\n\n```rust\nfn x() {}\nfn y() {}\n```\n";
    m(lf);
    m(&lf.replace('\n', "\r\n"));
    for info in ["text", "toml", "sh", "json", "html", "console", "diff"] {
        m(&format!("# M\n\n```{info}\nnot code\n```\n\n```rust\nfn kept() {{}}\n```\n"));
    }
    m("# M\n\n````text\n```rust\nfn shown_only() {}\n```\n````\n\n```rust\nfn kept() {}\n```\n");
    m("# M\n\n~~~markdown\n```rust\nfn shown_only() {}\n```\n~~~\n\n```rust\nfn kept() {}\n```\n");
    m("# M\n\n~~~rust\nfn tilde() {}\n~~~\n\n````rust\nlet s = \"```\";\n```\nfn still_inside() {}\n````\n\n~~~~rust\nfn long_tilde() {}\n~~~~~\n");
    m("# M\n\nIntro prose.\n\n```rust\npub fn one() -> u32 {\n    1\n}\n```\n\nBetween.\n\n```text\nnot code\n```\n\n```rust\npub const TWO: u32 = 2;\n```\n");

    // Claim 2.
    m("# M\n\n```rust\n#[cfg(test)]\nuse std::sync::Mutex;\n#[cfg(test)] use std::cell::Cell;\npub fn x() {}\n```\n");
    m("# M\n\nThe `mod tests` module is added by the tangler as\n`#[cfg(test)] mod tests;`.\n\n```text\n#[cfg(test)] #[path = \"m.tests.rs\"] mod tests;\n```\n\n```rust\npub fn x() {}\n// mod tests is not here\nconst S: &str = \"mod tests\";\n```\n");
    m("# M\n\n```rust\nmod inner {}\npub mod testsuite {}\n```\n");

    // Claim 5.
    m("# M\n\n````rust\nconst S: &str = \"\n  ```rust\n  - ```text\n\";\n````\n\n````text\n  ```rust\n- ```\n````\n");
    m("# M\n\n- write ```rust at column 0\n- `~~~` works too\n\n```rust\nfn shown() {}\n```\n");
    m("# M\n\n> A quoted note,\n> over two lines.\n\n```rust\nfn shown() {}\n```\n");
    m("# M\n\nA `Vec` and a < b, mid-line.\n\n```rust\nfn f() -> Vec<u8> {\n<Vec<u8>>::new()\n}\n```\n\n```html\n<div>shown, not tangled</div>\n<!-- a comment in an example -->\n```\n");

    // Claim 6.
    for info in ["trust", "text", "crust-notes", "first"] {
        m(&format!("# M\n\n```{info}\nnot code\n```\n\n```rust\nfn kept() {{}}\n```\n"));
    }

    // Claim 7.
    m("# M\n\nProse may say /// and #[doc] freely.\n\n```text\n/// shown, not tangled\n#[doc(hidden)]\n```\n\n```rust\n// A plain comment; see /// in the prose.\n//// Four slashes.\n/*** Not a doc comment. */\n/* plain block */\nconst A: &str = \"/// in a string\";\nconst B: &str = r\"#[doc = 1]\";\npub fn x() {} // trailing /// text\n```\n");

    // Claim 8.
    m("# M\n\n```rust\n#[cfg(test)]\nuse std::time::Duration;\n#[cfg(not(test))] use std::cell::Cell;\n#[cfg(target_os = \"linux\")]\nmod linux {}\n#[cfg(unix)]\nmod device {}\n#[cfg(not(target_os = \"linux\"))]\npub fn other() {}\n#[cfg(feature = \"test-hooks\")]\npub fn hook() {}\n#[cfg(not(feature = \"test-hooks\"))]\npub fn no_hook() {}\nconst S: &str = \"#[test] #[cfg(test)] fn x()\";\n// #[test] in a comment\n```\n");

    // Claim 10.
    for tail in [" ", "   "] {
        m(&format!("# M\n\n```rust\nfn a() {{}}\n```{tail}\nfn prose_only() {{}}\n\n~~~rust\nfn b() {{}}\n~~~~{tail}\n\n```text\nnote\n```{tail}\n\n```rust\nfn c() {{}}\n```\n"));
    }
    m("# M\n\n```rust\n#[rustfmt::skip]\npub fn a() {}\n#[test_case]\npub fn b() {}\n#[test::helper]\npub fn c() {}\n#[allow(unused)]\npub fn d() {}\n#[my::testing]\npub fn e() {}\n```\n");
    m("# M\n\n```rust\npub fn a() -> bool { cfg!(unix) }\npub fn b() -> bool { cfg!(feature = \"test-hooks\") }\npub fn c() -> bool { cfg!(not(target_os = \"linux\")) }\nconst S: &str = \"cfg!(test)\";\n// if cfg!(test) {}\n```\n");
    m("# M\n\n```rust\n#[path = \"../tangled/layout.rs\"]\npub mod layout;\n#[path = \"../tangled/platform/mod.rs\"]\nmod platform;\n#[path = \"../tangled/testlog.rs\"]\nmod testlog;\nconst S: &str = \"#[path = \\\"m.tests.rs\\\"]\";\n```\n");

    // Claim 11.
    m(&in_block("pub fn a() -> bool { cfg![unix] }\npub fn b() -> bool { cfg!{unix} }"));
    m(&in_block("#[path = \"../tangled/testlog.rs\"]\nmod testlog;\n#[path = \"../tangled/layout.rs\"]\npub mod layout;"));
    m(&in_block("include!(\"../../tangled/main.rs\");\nconst P: &[u8] = include_bytes!(\"../assets/chrome/pane.html\");\nconst T: &str = include_str!(\"../assets/terminal/terminal.html\");\nconst S: &str = \"include!(\\\"m.tests.rs\\\")\";"));
    m(&in_block("const P: &[u8] = include_bytes!(\"../assets/chrome/pane.html\");\n#[path = \"../tangled/layout.rs\"]\npub mod layout;\nconst C: &str = concat!(\"a\", \"b\");\nconst S: &str = \"include!(concat!(\\\"m.\\\", \\\"tests.rs\\\"))\";"));
    m(&in_block("const S: &str = \"#[cfg(doctest)]\";\n// #[cfg(doctest)] in a comment\n#[cfg(feature = \"doctest-extras\")]\npub fn x() {}"));

    // The indentation rule.
    m(&around("- no label is empty, and\n  - for an IPv4 host, four numbers;\n  - for a name, a loopback name, or more than one label and\n    some letter in it."));
    for body in [
        "  - nested item\n    wrap one\n    wrap two",
        "-   item\n    wrap",
        "10. item\n    wrap",
        "> - a\n>   - nested item\n>     wrap",
    ] {
        m(&around(body));
    }
    for body in [
        "Prose.\n\n x",
        "Prose.\n\n  x",
        "Prose.\n\n   Three spaces is still a paragraph.",
        "para\n   x",
        "- a\n  - b",
        "1. a\n   - b",
        "- a\n  - b\n    - c",
        "- a\n  continuation",
        "- An item\n  wrapped.\n\n  Its second paragraph.",
        "-  a",
        "-   a",
        "-    x",
        "1.    x",
        ">    x",
        "> > x",
        "Prose.\n\n    \n\nMore prose.",
        "Prose.\n\t\nMore prose.",
        "Prose.\n \t  \nMore prose.",
    ] {
        m(&around(body));
    }
    m("# M\n\n```rust\nfn a() {\n\n    let _x = 1;\n        let _y = 2;\n\tlet _z = 3;\n}\n```\n");
    m(&around("```text\nshown\n\n    four spaces\n        eight spaces\n\ta tab\n```\n\n~~~\n    under tildes\n~~~"));

    // Fence typos: controls.
    m("# M\n\n`rust` is the info string.\n\n````text\n``rust\n````\n\n```rust\nfn shown() {}\n```\n");
    for body in [
        "``rust`` is inline code.",
        "- ``rust`` is inline code in an item.",
        "> ``rust`` is inline code in a quote.",
        "  ``rust`` after two spaces.",
        "~~rust~~ text is struck through.",
        "- ~~rust~~ struck in an item.",
    ] {
        m(&around(body));
    }

    // Claim 12: controls.
    for body in [
        "- a\n  wrapped",
        "- a\n  wrapped\n  again",
        "- a\n  - b\n    - c",
        "- a\n  - b\n    wrapped",
        "1. a\n   - b\n     wrapped",
        "10. a\n    wrapped",
        "> - a\n>   - b\n>     wrapped",
        "- > a quote in an item",
        "- - a nested item on one line",
        "1. - a nested item on one line",
        "> - a\n>   wrapped",
        "- a\n  > a quote in an item",
        "para\n\n- - -\n\nMore prose.",
        "Title\n---\n\nprose",
    ] {
        m(&around(body));
    }

    // Claim 10 and claim 1: a tab inside code, and a module without its tests.
    m("# M\n\n```rust\nfn a() {\n\tlet _x = 1;\n}\n```\n");
    m("# M\n\n```rust\npub fn x() -> u32 { 1 }\n```\n");

    // Claim 13: controls.
    for body in [
        "So a < b in prose.",
        "Then x <= y and y < 3.",
        "An arrow <- and <-> here.",
        "Less than <3 or <10.",
        "A name like <_x stays prose.",
        "A lone < at the end <",
        "- an item where a < b",
        "> a quote where 1 < 2",
        "Use `a < b || c` here.",
        "a <\ndiv> b",
        "a `x` <\n/b> b",
        "x <\n!-- c --> d",
        "> a <\n> b",
        "&lt;b&gt; is an entity.",
        "A `Vec` of `u8`.",
    ] {
        m(&around(body));
    }

    // Lines starting with `<` that cannot begin HTML.
    for body in ["<= b at the start", "< x at the start", "<3 at the start", "<- an arrow", "   <= after three spaces", "- <= b in an item", "> < x in a quote", "para\n<= b on a wrap"] {
        m(&around(body));
    }

    // Claim 14: controls.
    for body in [
        "A note[^1] mid-line.",
        "Text with [^1]: mid-line.",
        "[^1]",
        "[^1] at the start, with no colon.",
        "regex [^a-z] here",
        "a wrapped line\n[^a-z] starts this one",
        "a wrapped line\n[^a-z] and [b] but no colon after a bracket",
        "- an item\n  [^a-z] wraps it",
    ] {
        m(&around(body));
    }

    // Modules with tests texts.
    let mut t = |md: &str, tests: &str| c.push((md.to_string(), Some(tests.to_string())));
    t("# M\n\n```rust\npub fn x() -> u32 { 1 }\n```\n", "# M: tests\n\n```rust\nuse super::*;\n\n#[test]\nfn one() { assert_eq!(x(), 1); }\n```\n");
    t(SIMPLE, SIMPLE_TESTS);
    t("# M\n\n```rust\npub fn x() {}\n```\n", "# tests\n\n```rust\nuse super::*;\n// A plain comment.\n#[test]\nfn t() { x(); }\n```\n");
    t(SIMPLE, "# tests\n\n```rust\nuse super::*;\n#[cfg(unix)]\nfn helper() {}\n#[test]\nfn t() { x(); }\n```\n");
    t(SIMPLE, "# tests\n\n```rust\nuse super::*;\n#[test]\nfn t() { assert!(cfg!(test)); }\n```\n");
    t(SIMPLE, "# tests\n\nNo `#[cfg_attr(...)]` here.\n\n```rust\nuse super::*;\n#[cfg(unix)]\n#[allow(dead_code)]\nfn helper() {}\n#[test]\n#[ignore]\nfn t() { x(); }\n```\n");
    c
}
