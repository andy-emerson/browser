#!/usr/bin/env python3
"""Turns the copy at argv[1] into the measuring copy: the old harness's
instrumentation (measure_block.md, beside this script) plus its hooks, the total
cap off, and the line length N read from DM_N (unset or 0: no breaking)."""
import sys
from pathlib import Path
root = Path(sys.argv[1])
def sub(path, old, new, count=1):
    p = root / path; s = p.read_text()
    assert s.count(old) == count, (path, old, s.count(old))
    p.write_text(s.replace(old, new))

# The total cap off (measuring copy only).
sub("src/ui.md", "pub const DIALOG_TEXT_MAX: usize = 2_000;", "pub const DIALOG_TEXT_MAX: usize = usize::MAX;")
# N from the environment (measuring copy only).
sub("src/ui.md", "pub const DIALOG_LINE_MAX: usize = 100;",
    "pub const DIALOG_LINE_MAX: usize = 100;\n\npub fn dialog_line_max() -> usize {\n"
    "    static N: std::sync::OnceLock<usize> = std::sync::OnceLock::new();\n"
    "    *N.get_or_init(|| match std::env::var(\"DM_N\").ok().and_then(|v| v.parse().ok()) {\n"
    "        Some(0) | None => usize::MAX,\n        Some(n) => n,\n    })\n}")
sub("src/ui.md", "let mut shown = String::with_capacity(text.len() + text.len() / DIALOG_LINE_MAX + 1);",
    "let line_max = dialog_line_max();\n    let mut shown = String::with_capacity(text.len() + text.len() / line_max + 1);")
sub("src/ui.md", "if on_line == DIALOG_LINE_MAX {", "if on_line == line_max {")

L = "src/wrapper/linux.md"
# The signal, and the handler's end.
sub(L, """            let host = me.page_host.borrow().clone();
            me.push(script_asked(host.as_deref(), dialog));""",
"""            dialog_measure::signal(&me);
            let host = me.page_host.borrow().clone();
            let asked = script_asked(host.as_deref(), dialog);
            dialog_measure::marks(&[("copy_done", dialog_measure::now_ms())]);
            me.push(asked);
            dialog_measure::marks(&[("pushed", dialog_measure::now_ms())]);""")
# The message's fetch and cut.
sub(L, """    let message = dialog.message().map(|m| crate::ui::dialog_text(&m)).unwrap_or_default();
    let (kind, text, fields, ok, cancel) = match dialog.dialog_type() {""",
"""    let t0 = dialog_measure::now_ms();
    let raw = dialog.message();
    let t1 = dialog_measure::now_ms();
    let message = raw.map(|m| crate::ui::dialog_text(&m)).unwrap_or_default();
    let t2 = dialog_measure::now_ms();
    dialog_measure::marks(&[("msg_start", t0), ("msg_done", t1), ("cut_done", t2)]);
    let (kind, text, fields, ok, cancel) = match dialog.dialog_type() {""")
# The breaking: inside the text view's code (66b5712, 6cad217) or in
# `fill_words` (from ac700f6 on), indented 8 or 4.
_line = "buffer.set_text(&crate::ui::dialog_lines(text));"
_ind = "        " if ("        " + _line) in Path(L).read_text() else "    "
sub(L, _ind + _line, "\n".join(_ind + l for l in [
    "let b0 = dialog_measure::now_ms();",
    "let lines = crate::ui::dialog_lines(text);",
    "let b1 = dialog_measure::now_ms();",
    "buffer.set_text(&lines);",
    "let b2 = dialog_measure::now_ms();",
    'dialog_measure::marks(&[("brk_start", b0), ("brk_done", b1), ("set_done", b2)]);']))
# The first draw of the box.
sub(L, """    dialog.set_widget_name("untitled-dialog");""",
"""    dialog.set_widget_name("untitled-dialog");
    dialog_measure::watch_draw(&dialog);""")
# The fitting.
sub(L, "        let (w, h) = fit(shown, width, height);",
"""        let c0 = dialog_measure::now_ms();
        let (w, h) = fit(shown, width, height);
        dialog_measure::centred(c0, dialog_measure::now_ms());""")
p = root / L
block = (Path(__file__).parent / "measure_block.md").read_text()
# "draw" wants a gboolean back: let the box draw on (the old block gave None).
old = "            });\n            None\n        });\n    }"
assert block.count(old) == 1
p.write_text(p.read_text() + block.replace(old, "            });\n            Some(false.to_value())\n        });\n    }"))
# The narrow-box mode (DM_RESIZE=2): the box re-fitted to a page 300, then
# 200, then 1000 wide (the window can't be made narrower than 1200 here).
sub(L, """            Some("1") => vec![(1000, 700), (400, 600), (1400, 900)],""",
"""            Some("1") => vec![(1000, 700), (400, 600), (1400, 900)],
            Some("2") => vec![(300, 600), (200, 600), (1000, 700)],""")
sub(L, """                return Some(Box::new(move || {
                    if let Some(top) = dialogs""",
"""                if std::env::var("DM_RESIZE").ok().as_deref() == Some("2") {
                    return Some(Box::new(move || {
                        if let Some(d) = dialogs.and_then(|d| d.upgrade()) {
                            let (px, py, _, _) = d.at.get();
                            d.at.set((px, py, w, h));
                            d.centre();
                        }
                    }));
                }
                return Some(Box::new(move || {
                    if let Some(top) = dialogs""")
print("instrumented", root)
