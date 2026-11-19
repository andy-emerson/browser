//! No colour in the pane (VP-P2; the Human's standing rule "no colour", which
//! D130 states for the shield): every colour the pane's page names is a grey,
//! its red, green and blue equal, in both colour schemes. Shape and greys
//! carry what colour carried before: the selected row, the drop marker, the
//! running dot and the notice.
//!
//! This can't be seen from outside without reading pixels, so it is checked
//! in the source, `assets/chrome/pane.html`: the declarations of its style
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
//! The buttons' keyboard focus ring is the page's own (`button:focus-visible`,
//! drawn in a grey token), so it is checked with the rest. Not covered: the
//! engine's own colours that the page doesn't name (a scroll bar, a focus
//! ring on an element the page gives none). They are WebKit's.
//!
//! Controls: each colourful form is found in a sample, each grey form is
//! passed, a colour in a comment is left out, and the pane's own style
//! sheet is read (its background token is found), so reading too little
//! can't make the test pass.

use std::path::Path;

/// The pages checked whole. (The bar and the terminal page are other
/// tasks'; the bar's focus rings are checked below, B56.)
const PAGES: &[&str] = &["assets/chrome/pane.html"];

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

fn read(rel: &str) -> String {
    std::fs::read_to_string(Path::new(env!("CARGO_MANIFEST_DIR")).join(rel)).unwrap()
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
}

#[test]
fn the_pane_names_no_colour() {
    for rel in PAGES {
        let html = read(rel);
        let found = colours_of_page(&html);
        // Control: the style sheet was read, both schemes' backgrounds among it.
        assert!(found.len() >= 20, "{rel}: only {} colours found: {found:?}", found.len());
        assert!(html.contains("prefers-color-scheme: dark"), "{rel}: no dark scheme to read");
        let colourful: Vec<&String> = found.iter().filter(|(_, grey)| !grey).map(|(c, _)| c).collect();
        assert!(colourful.is_empty(), "{rel} names colours that aren't greys: {colourful:?}");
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
/// The rest of the bar (its notices) is T9's, so only the focus rules are
/// held to greys here. Fails if a focus rule names a colour, uses a token
/// that is a colour in either scheme, or if the field's or the buttons'
/// rule is missing.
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
