//! No colour in our interface (VP-P2, D141; the Human's standing rule "no colour", which
//! D130 states for the shield): every colour our own pages name (every
//! page the browser builds in: the bar, the rows pane, the downloads panel,
//! the find bar, the popup, the settings page, the launcher, the terminal
//! page, a table's grid and the error page) is a grey, its
//! red, green and blue equal, in both colour schemes, and so is every colour
//! the Markdown viewer's style sheet names (`STYLE` in `src/markdown.md`,
//! the only styles a viewed file has) and every colour
//! our native code names (`src/wrapper/*.md`). Shape and greys
//! carry what colour carried before: the selected row, the drop marker, the
//! running dot and the notice.
//!
//! This can't be seen from outside without reading pixels, so it is checked
//! in the source, each page the browser builds in (`shipped_pages`, read
//! from `src/wrapper/mod.md`'s `include_bytes!` list, as `no_timers.rs`
//! reads it, so a page added there is read without a list to update): the
//! declarations of its style
//! sheet (comments left out), the values of its elements' colour attributes
//! (`fill`, `stroke`, `color`, `bgcolor`, `style`), and the string literals
//! of its script (which could set a style). A colour is a hex colour, a
//! colour function (`rgb`, `rgba`, `hsl`, `hsla`, `hwb`, `lab`, `lch`,
//! `oklab`, `oklch`, `color`, `color-mix`), a CSS colour keyword, or a
//! system colour keyword. `rgb`/`rgba` and hex are greys when their red,
//! green and blue are equal, whatever their alpha; `hsl`/`hsla` when the
//! saturation is 0; the grey keywords (`black`, `white`, `gray` and the
//! rest) are greys; every other function and keyword is refused, since its
//! hue can't be read here or is the platform's (`AccentColor`,
//! `Highlight`). `currentColor`, `transparent` and `inherit` name no colour
//! of their own.
//!
//! The pane's and the bar's buttons' keyboard focus ring (`button:focus-visible`)
//! and the bar's address field's (`#input:focus`) are the pages' own, drawn in grey
//! tokens, so they are checked with the rest. Not covered, since we don't
//! remove the colour things come with: the engine's own colours that a page
//! doesn't name (a scroll bar, a focus ring on an element the page gives
//! none), the vendored xterm.js and its style sheet
//! (`assets/terminal/vendor`, not read), with its ANSI palette, which the
//! terminal page doesn't set, so programs' output keeps its colours, a
//! page's icon in its pill (D170, M5 part 2 T8: the site's own image, the
//! page's content as much as the page is, shown in its own colours; the
//! pane names no colour for it, and the placeholder drawn where a page has
//! none is the pane's, in its greys, read here with the rest), and the
//! system's own drawing (GTK's theme, macOS's menus).
//!
//! The native code's colours are read from the Rust blocks of
//! `src/wrapper/*.md`: the CSS strings it loads into GTK (a string literal
//! holding a declaration, `{ name: value;`, read as CSS is above), cairo's
//! `set_source_rgb(a)` and gdk's `RGBA::new` (a grey when the first three
//! arguments are the same), and AppKit's `NSColor`: `colorWithWhite` is a
//! grey, a colour made from components or a hue is refused, and of its
//! named colours only the system's greys in `NS_GREYS` pass (an accent or
//! a system hue is refused).
//!
//! The engine's own drawing that a page names no colour for (a classic
//! scroll bar's track and thumb, a control) is drawn in the scheme the
//! page declares, light by default whatever the system's: so each page
//! declares its schemes, `color-scheme: light dark` on its root where it
//! has a dark scheme, `dark` for the terminal, which is dark in both
//! (`our_pages_declare_their_schemes`). That the engine then draws a
//! scroll bar in greys is the platform's, and not read here.
//!
//! Controls: each colourful form is found in a sample, each grey form is
//! passed, a colour in a comment is left out, and each page's style sheet
//! and each native file's colours are read (at least as many as it names
//! now), so reading too little can't make the test pass.

use std::path::Path;

/// The controls for each page checked: the fewest colours its style sheet
/// names (that it was read) and whether it has a dark scheme to read (the
/// terminal page is dark in both). Which pages are checked isn't this
/// list's: it is every page shipped (`shipped_pages`), and a shipped page
/// with no controls here fails, so a new page can't go unread.
const PAGES: &[(&str, usize, bool)] = &[
    ("assets/chrome/pane.html", 20, true),
    ("assets/error/error.html", 8, true),
    ("assets/chrome/card.html", 8, true),
    ("assets/chrome/index.html", 22, true),
    ("assets/chrome/suggest.html", 10, true),
    ("assets/chrome/find.html", 12, true),
    ("assets/chrome/popup.html", 16, true),
    ("assets/chrome/notices.html", 16, true),
    ("assets/chrome/settings.html", 20, true),
    ("assets/launcher/launcher.html", 10, true),
    ("assets/editor/editor.html", 10, true),
    ("assets/terminal/terminal.html", 4, false),
    ("assets/table/table.html", 20, true),
];

/// The native files with the fewest colours each names (the control that
/// it was read); the other files of `src/wrapper` name none now, and are
/// read too.
const NATIVE: &[(&str, usize)] = &[("linux.md", 26), ("macos.md", 6)];

/// The fewest colours the Markdown viewer's style sheet names (the control
/// that it was read): both schemes' tokens among them.
const MARKDOWN_STYLE_FEWEST: usize = 16;

/// AppKit's named colours that are the system's greys (their hue is none in
/// either appearance): the ones the native code draws with.
const NS_GREYS: &[&str] = &[
    "windowBackgroundColor", "separatorColor", "labelColor", "secondaryLabelColor", "tertiaryLabelColor",
    "textColor", "textBackgroundColor", "unemphasizedSelectedTextBackgroundColor", "blackColor", "whiteColor",
    "grayColor", "clearColor",
];

/// The CSS colour keywords that are greys.
const GREY_KEYWORDS: &[&str] = &[
    "black", "white", "gray", "grey", "darkgray", "darkgrey", "dimgray", "dimgrey", "gainsboro", "lightgray",
    "lightgrey", "silver", "whitesmoke",
];

/// The CSS colour keywords that are not greys, and the system colours.
const COLOUR_KEYWORDS: &[&str] = &[
    "aliceblue", "antiquewhite", "aqua", "aquamarine", "azure", "beige", "bisque", "blanchedalmond", "blue",
    "blueviolet", "brown", "burlywood", "cadetblue", "chartreuse", "chocolate", "coral", "cornflowerblue",
    "cornsilk", "crimson", "cyan", "darkblue", "darkcyan", "darkgoldenrod", "darkgreen", "darkkhaki",
    "darkmagenta", "darkolivegreen", "darkorange", "darkorchid", "darkred", "darksalmon", "darkseagreen",
    "darkslateblue", "darkslategray", "darkslategrey", "darkturquoise", "darkviolet", "deeppink", "deepskyblue",
    "dodgerblue", "firebrick", "floralwhite", "forestgreen", "fuchsia", "gold", "goldenrod", "green",
    "greenyellow", "honeydew", "hotpink", "indianred", "indigo", "ivory", "khaki", "lavender", "lavenderblush",
    "lawngreen", "lemonchiffon", "lightblue", "lightcoral", "lightcyan", "lightgoldenrodyellow", "lightgreen",
    "lightpink", "lightsalmon", "lightseagreen", "lightskyblue", "lightslategray", "lightslategrey",
    "lightsteelblue", "lightyellow", "lime", "limegreen", "linen", "magenta", "maroon", "mediumaquamarine",
    "mediumblue", "mediumorchid", "mediumpurple", "mediumseagreen", "mediumslateblue", "mediumspringgreen",
    "mediumturquoise", "mediumvioletred", "midnightblue", "mintcream", "mistyrose", "moccasin", "navajowhite",
    "navy", "oldlace", "olive", "olivedrab", "orange", "orangered", "orchid", "palegoldenrod", "palegreen",
    "paleturquoise", "palevioletred", "papayawhip", "peachpuff", "peru", "pink", "plum", "powderblue", "purple",
    "rebeccapurple", "red", "rosybrown", "royalblue", "saddlebrown", "salmon", "sandybrown", "seagreen",
    "seashell", "sienna", "skyblue", "slateblue", "slategray", "slategrey", "snow", "springgreen", "steelblue",
    "tan", "teal", "thistle", "tomato", "turquoise", "violet", "wheat", "yellow", "yellowgreen",
    // System colours: the platform's, often its accent.
    "accentcolor", "accentcolortext", "activetext", "highlight", "highlighttext", "linktext", "mark", "marktext",
    "selecteditem", "selecteditemtext", "visitedtext", "-webkit-focus-ring-color", "-apple-system-blue",
];

fn re(p: &str) -> regex::Regex {
    regex::Regex::new(p).unwrap()
}

/// Whether a hex colour's digits (3, 4, 6 or 8 of them) are a grey.
fn hex_is_grey(d: &str) -> bool {
    let c: Vec<char> = d.chars().collect();
    match c.len() {
        3 | 4 => c[0] == c[1] && c[1] == c[2],
        6 | 8 => c[0..2] == c[2..4] && c[2..4] == c[4..6],
        _ => false,
    }
}

/// The numbers in a colour function's arguments, as written.
fn numbers(args: &str) -> Vec<f64> {
    re(r"-?[0-9]*\.?[0-9]+").find_iter(args).filter_map(|m| m.as_str().parse().ok()).collect()
}

/// Every colour in a piece of CSS (a declaration block, or an attribute's
/// value), each with whether it is a grey. `keywords` says whether colour
/// keywords count (in CSS they do; in a script's string they are words).
fn colours_in(css: &str, keywords: bool) -> Vec<(String, bool)> {
    let lower = css.to_ascii_lowercase();
    let mut out = Vec::new();
    for m in re(r"#([0-9a-f]{3,8})\b").captures_iter(&lower) {
        let d = &m[1];
        if [3, 4, 6, 8].contains(&d.len()) {
            out.push((m[0].to_string(), hex_is_grey(d)));
        }
    }
    for m in re(r"\b(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix)\s*\(([^)]*)\)").captures_iter(&lower) {
        let n = numbers(&m[2]);
        let grey = match &m[1] {
            "rgb" | "rgba" => n.len() >= 3 && n[0] == n[1] && n[1] == n[2],
            "hsl" | "hsla" => n.len() >= 3 && n[1] == 0.0,
            _ => false,
        };
        out.push((m[0].to_string(), grey));
    }
    if keywords {
        for w in re(r"-?[a-z][a-z-]*").find_iter(&lower) {
            let w = w.as_str();
            if COLOUR_KEYWORDS.contains(&w) {
                out.push((w.to_string(), false));
            } else if GREY_KEYWORDS.contains(&w) {
                out.push((w.to_string(), true));
            }
        }
    }
    out
}

/// Every colour a page names, as `colours_in` reads them, from its style
/// sheets' declarations, its colour attributes, and its script's strings.
fn colours_of_page(html: &str) -> Vec<(String, bool)> {
    let mut out = Vec::new();
    for style in re(r"(?s)<style[^>]*>(.*?)</style>").captures_iter(html) {
        let css = re(r"(?s)/\*.*?\*/").replace_all(&style[1], "");
        // A block that holds no other block is declarations; the text
        // before a `{` that opens one is a selector or an at-rule.
        for block in re(r"\{([^{}]*)\}").captures_iter(&css) {
            out.extend(colours_in(&block[1], true));
        }
    }
    let tags = re(r"(?s)<script[^>]*>.*?</script>").replace_all(html, "");
    for a in re(r#"(?i)\b(fill|stroke|color|bgcolor|style)\s*=\s*"([^"]*)""#).captures_iter(&tags) {
        out.extend(colours_in(&a[2], true));
    }
    for script in re(r"(?s)<script[^>]*>(.*?)</script>").captures_iter(html) {
        for s in re(r#""([^"\\]*)"|'([^'\\]*)'|`([^`\\]*)`"#).captures_iter(&script[1]) {
            let text = s.get(1).or(s.get(2)).or(s.get(3)).map_or("", |m| m.as_str());
            out.extend(colours_in(text, false));
        }
    }
    out
}

/// Every colour the Rust blocks of a literate file name, each with whether
/// it is a grey (see the head of this file).
fn colours_of_native(md: &str) -> Vec<(String, bool)> {
    let mut out = Vec::new();
    for block in re(r"(?s)```rust\n(.*?)```").captures_iter(md) {
        let code = &block[1];
        for lit in re(r#"(?s)"((?:[^"\\]|\\.)*)""#).captures_iter(code) {
            let css = re(r"(?s)/\*.*?\*/").replace_all(&lit[1], "");
            if re(r"\{\s*[a-z-]+\s*:[^;{}]*;").is_match(&css) {
                for decl in re(r"\{([^{}]*)\}").captures_iter(&css) {
                    out.extend(colours_in(&decl[1], true));
                }
            }
        }
        for m in re(r"(?:set_source_rgba?|RGBA::new)\s*\(([^)]*)\)").captures_iter(code) {
            let args: Vec<&str> = m[1].split(',').map(str::trim).collect();
            out.push((m[0].to_string(), args.len() >= 3 && args[0] == args[1] && args[1] == args[2]));
        }
        for m in re(r"NSColor::([A-Za-z_]+)").captures_iter(code) {
            let name = &m[1];
            let grey = name.starts_with("colorWithWhite") || NS_GREYS.contains(&name);
            out.push((m[0].to_string(), grey));
        }
    }
    out
}

fn read(rel: &str) -> String {
    std::fs::read_to_string(Path::new(env!("CARGO_MANIFEST_DIR")).join(rel)).unwrap()
}

/// Every page the browser builds in: the HTML files of `src/wrapper/mod.md`'s
/// `include_bytes!` list, by path from the package root, but the vendored
/// code's.
fn shipped_pages() -> Vec<String> {
    let built_in = regex::Regex::new(r#"include_bytes!\("\.\./\.\./(assets/[^"]+\.html)"\)"#).unwrap();
    let mut pages: Vec<String> = built_in
        .captures_iter(&read("src/wrapper/mod.md"))
        .map(|c| c[1].to_string())
        .filter(|p| !p.contains("/vendor/"))
        .collect();
    pages.sort();
    pages.dedup();
    pages
}

#[test]
fn the_colour_search_finds_each_colourful_form_and_passes_greys() {
    let not_grey = |css: &str| {
        let page = format!("<style>a {{ {css} }}</style>");
        let found = colours_of_page(&page);
        !found.is_empty() && found.iter().any(|(_, grey)| !grey)
    };
    for css in [
        "color: #2457c5;", "color: #2457C5;", "color: #abc;", "color: #fff4e5cc;", "color: #12345f80;",
        "background: rgb(47, 158, 91);", "background: rgba(47 158 91 / 0.5);", "background: rgb(10% 20% 30%);",
        "background: hsl(210, 50%, 40%);", "color: hwb(0 0% 0%);", "color: oklch(0.6 0.1 250);",
        "color: color(display-p3 1 0 0);", "color: color-mix(in srgb, white, black);", "color: red;",
        "border: 2px dashed royalblue;", "color: AccentColor;", "outline-color: Highlight;", "--x: Tan;",
    ] {
        assert!(not_grey(css), "{css} is a colour");
    }
    for css in [
        "color: #fff;", "color: #FFFFFF;", "color: #1d1d1d;", "color: #80808080;", "color: rgb(12, 12, 12);",
        "color: rgba(0 0 0 / 0.3);", "color: rgb(50% 50% 50%);", "color: hsl(210, 0%, 40%);", "color: black;",
        "color: Gainsboro;", "color: currentColor;", "background: transparent;", "color: inherit;",
    ] {
        assert!(!not_grey(css), "{css} is a grey or no colour");
    }
    // A colour in an attribute, and in a script's string, is found; in a
    // comment, or in the text of a selector, it isn't.
    assert!(colours_of_page(r##"<svg><path fill="#2457c5"/></svg>"##).iter().any(|(_, g)| !g));
    assert!(colours_of_page(r#"<div style="background: green"></div>"#).iter().any(|(_, g)| !g));
    assert!(colours_of_page("<script>el.style.background = \"#2f9e5b\";</script>").iter().any(|(_, g)| !g));
    assert!(colours_of_page("<style>/* was #2457c5 */ a { color: #111; }</style>").iter().all(|(_, g)| *g));
    assert!(colours_of_page("<style>#add, .red { color: #222; }</style>").iter().all(|(_, g)| *g));
    // A message type in a script that happens to be a colour's name is a word.
    assert!(colours_of_page("<script>send({ type: \"red\" });</script>").is_empty());

    // Native code: each colourful form is found, each grey one passed, and
    // a string that isn't CSS (a message, a format) is left alone.
    let native = |code: &str| colours_of_native(&format!("```rust\n{code}\n```\n"));
    let colourful = |code: &str| native(code).iter().any(|(_, g)| !g);
    for code in [
        r#"css.load_from_data(b"* { background-color: #3584e4; }");"#,
        "const CSS: &str = \"\n#d entry:focus { border-color: #2457c5; }\n\";",
        "cr.set_source_rgba(0.2, 0.5, 0.9, 0.5);", "cr.set_source_rgb(1.0, 0.0, 0.0);",
        "gdk::RGBA::new(0.1, 0.1, 0.2, 1.0)", "NSColor::controlAccentColor()", "NSColor::systemBlueColor()",
        "NSColor::colorWithSRGBRed_green_blue_alpha(0.1, 0.2, 0.3, 1.0)", "NSColor::keyboardFocusIndicatorColor()",
    ] {
        assert!(colourful(code), "{code} is a colour");
    }
    for code in [
        r#"css.load_from_data(b"* { background-color: #c8c8c8; }");"#, "cr.set_source_rgba(0.0, 0.0, 0.0, DIMMING);",
        "NSColor::colorWithWhite_alpha(0.0, DIMMING)", "NSColor::separatorColor()",
    ] {
        assert!(!native(code).is_empty() && !colourful(code), "{code} is a grey");
    }
    assert!(native(r#"eprintln!("red {x:?}: {}", "blue"); let s = "{ a: b }";"#).is_empty());
    // Outside a Rust block, it isn't code.
    assert!(colours_of_native("`NSColor::systemBlueColor()` in prose\n").is_empty());
}

#[test]
fn our_pages_name_no_colour() {
    let shipped = shipped_pages();
    // Control: the list is the code's, the pages added in M5 among it.
    for page in ["assets/chrome/index.html", "assets/chrome/popup.html", "assets/chrome/settings.html"] {
        assert!(shipped.iter().any(|p| p == page), "{page} isn't among the shipped pages read: {shipped:?}");
    }
    for &(rel, _, _) in PAGES {
        assert!(shipped.iter().any(|p| p == rel), "{rel} has controls but isn't shipped: {shipped:?}");
    }
    for rel in &shipped {
        let &(_, fewest, dark) = PAGES
            .iter()
            .find(|(p, _, _)| p == rel)
            .unwrap_or_else(|| panic!("{rel} is shipped but has no controls in PAGES: add its count of colours"));
        let html = read(rel);
        let found = colours_of_page(&html);
        // Control: the style sheet was read, both schemes' backgrounds among it.
        assert!(found.len() >= fewest, "{rel}: only {} colours found: {found:?}", found.len());
        assert!(!dark || html.contains("prefers-color-scheme: dark"), "{rel}: no dark scheme to read");
        let colourful: Vec<&String> = found.iter().filter(|(_, grey)| !grey).map(|(c, _)| c).collect();
        assert!(colourful.is_empty(), "{rel} names colours that aren't greys: {colourful:?}");
    }
}

/// The `color-scheme` a page's style sheets declare on its root, outside
/// any at-rule (a top-level `:root { … }` rule), comments left out; None
/// if none does.
fn root_scheme(html: &str) -> Option<String> {
    let mut found = None;
    for style in re(r"(?s)<style[^>]*>(.*?)</style>").captures_iter(html) {
        let css = re(r"(?s)/\*.*?\*/").replace_all(&style[1], "");
        for rule in re(r"(?m)^:root\s*\{([^{}]*)\}").captures_iter(&css) {
            if let Some(v) = re(r"(?:^|[;\s])color-scheme\s*:\s*([^;}]*)").captures(&rule[1]) {
                found = Some(v[1].split_whitespace().collect::<Vec<_>>().join(" "));
            }
        }
    }
    found
}

/// The bug of 0dd29a8 on a Mac in dark mode: a page that declares no
/// scheme is light to the engine, so a classic scroll bar's track down the
/// pane's list was drawn white while there was nothing to scroll. Each
/// shipped page declares its schemes on its root: `light dark` where it
/// has a dark scheme (PAGES), `dark` for a page dark in both. Fails if a
/// page declares none, or another.
#[test]
fn our_pages_declare_their_schemes() {
    // Controls: a root rule's declaration is read, one inside @media or a
    // comment isn't.
    assert_eq!(root_scheme("<style>\n:root { color-scheme: light  dark; }\n</style>").as_deref(), Some("light dark"));
    assert_eq!(root_scheme("<style>\n:root { --bg: #fff; }\n</style>"), None);
    assert_eq!(root_scheme("<style>\n@media (x) {\n  :root { color-scheme: dark; }\n}\n</style>"), None);
    assert_eq!(root_scheme("<style>\n/* :root { color-scheme: dark; } */\n</style>"), None);
    let shipped = shipped_pages();
    assert!(shipped.len() >= PAGES.len(), "{shipped:?}");
    for rel in &shipped {
        let &(_, _, dark) = PAGES
            .iter()
            .find(|(p, _, _)| p == rel)
            .unwrap_or_else(|| panic!("{rel} is shipped but has no controls in PAGES"));
        let want = if dark { "light dark" } else { "dark" };
        let got = root_scheme(&read(rel));
        assert_eq!(got.as_deref(), Some(want), "{rel}: its root's color-scheme");
    }
}

#[test]
fn our_native_code_names_no_colour() {
    let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("src/wrapper");
    let mut files: Vec<String> = std::fs::read_dir(&dir)
        .unwrap()
        .map(|e| e.unwrap().file_name().into_string().unwrap())
        .filter(|n| n.ends_with(".md"))
        .collect();
    files.sort();
    for &(name, _) in NATIVE {
        assert!(files.iter().any(|f| f == name), "src/wrapper/{name} is missing");
    }
    for name in &files {
        let found = colours_of_native(&read(&format!("src/wrapper/{name}")));
        let fewest = NATIVE.iter().find(|(n, _)| n == name).map_or(0, |&(_, k)| k);
        assert!(found.len() >= fewest, "src/wrapper/{name}: only {} colours found: {found:?}", found.len());
        let colourful: Vec<&String> = found.iter().filter(|(_, grey)| !grey).map(|(c, _)| c).collect();
        assert!(colourful.is_empty(), "src/wrapper/{name} names colours that aren't greys: {colourful:?}");
    }
}

/// The rules of a page's style sheets whose selector holds `:focus`, each
/// as (selector, declarations), comments left out.
fn focus_rules(html: &str) -> Vec<(String, String)> {
    let mut out = Vec::new();
    for style in re(r"(?s)<style[^>]*>(.*?)</style>").captures_iter(html) {
        let css = re(r"(?s)/\*.*?\*/").replace_all(&style[1], "");
        for rule in re(r"([^{}]*)\{([^{}]*)\}").captures_iter(&css) {
            if rule[1].contains(":focus") {
                out.push((rule[1].trim().to_string(), rule[2].to_string()));
            }
        }
    }
    out
}

/// M5 T20, B56: the bar's own focus rings are grey (the standing rule, no
/// colour): the address field's frame and glow while it has the keyboard,
/// and the buttons' keyboard ring, which without a rule of the page's own
/// is the engine's, drawn in the system's accent colour (blue on a Mac).
/// Each `:focus` rule of the bar's page is read, with every custom property
/// it uses (`var(--name)`) in each of its definitions (light and dark).
/// The whole page is held to greys by `our_pages_name_no_colour`; this
/// test also requires both rules to be there, since without the buttons'
/// the engine's accent ring comes back with no colour named. Fails if a
/// focus rule names a colour, uses a token that is a colour in either
/// scheme, or if the field's or the buttons' rule is missing.
#[test]
fn the_bars_focus_rings_are_grey() {
    let html = read("assets/chrome/index.html");
    let rules = focus_rules(&html);
    assert!(rules.iter().any(|(s, _)| s.contains("#input:focus")), "the address field's focus rule: {rules:?}");
    assert!(rules.iter().any(|(s, _)| s.contains("button:focus-visible")), "the buttons' focus rule: {rules:?}");
    let mut colours = Vec::new();
    for (selector, declarations) in &rules {
        colours.extend(colours_in(declarations, true).into_iter().map(|c| (selector.clone(), c)));
        for name in re(r"var\(\s*(--[a-z0-9-]+)").captures_iter(declarations) {
            let defined = re(&format!(r"{}\s*:\s*([^;}}]*)", regex::escape(&name[1])));
            let values: Vec<String> = defined.captures_iter(&html).map(|v| v[1].to_string()).collect();
            assert!(!values.is_empty(), "{selector} uses {} with no definition", &name[1]);
            for value in values {
                colours.extend(colours_in(&value, true).into_iter().map(|c| (format!("{selector} {}", &name[1]), c)));
            }
        }
    }
    assert!(!colours.is_empty(), "the focus rules name no colour at all: {rules:?}");
    let colourful: Vec<_> = colours.iter().filter(|(_, (_, grey))| !grey).collect();
    assert!(colourful.is_empty(), "the bar's focus rings use colours that aren't greys: {colourful:?}");
}

/// The Markdown viewer's style sheet: the raw string of `const STYLE` in
/// `src/markdown.md`'s Rust, which `page_html` puts in each viewed file's
/// one `<style>` element.
fn markdown_style() -> String {
    let md = read("src/markdown.md");
    let found = re(r##"(?s)const STYLE: &str = r#"(.*?)"#;"##).captures(&md);
    found.expect("src/markdown.md has no `const STYLE: &str = r#\"…\"#;`")[1].to_string()
}

/// W4: a Markdown file reads in Mako's greys too. The viewer's style sheet
/// is read as a page's is: every colour in its declarations a grey, a dark
/// scheme to read, and `light dark` declared on its root. Fails if `STYLE`
/// names a colour that isn't a grey, or can't be found or read.
#[test]
fn the_markdown_viewer_names_no_colour() {
    let style = markdown_style();
    let page = format!("<style>{style}</style>");
    let found = colours_of_page(&page);
    assert!(found.len() >= MARKDOWN_STYLE_FEWEST, "STYLE: only {} colours found: {found:?}", found.len());
    assert!(style.contains("prefers-color-scheme: dark"), "STYLE: no dark scheme to read");
    assert_eq!(root_scheme(&page).as_deref(), Some("light dark"), "STYLE: its root's color-scheme");
    let colourful: Vec<&String> = found.iter().filter(|(_, grey)| !grey).map(|(c, _)| c).collect();
    assert!(colourful.is_empty(), "the Markdown viewer's STYLE names colours that aren't greys: {colourful:?}");
}
