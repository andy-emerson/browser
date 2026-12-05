# Brief for Grok: Markdown to a safe page (M9, first slice)

You are a writer for one task in Mako, a Rust web browser. Your work is accepted only if its tests pass and an independent review agrees; write for that.

## The claim to earn

A new library module, `markdown`, turns a Markdown file's text into one complete HTML page that runs no scripts, shown in the browser's own greys, light and dark. It is a pure function with unit tests; nothing in the browser calls it yet (wiring it to `file:` pages is a later task, by someone else, on both engines).

```rust
pub fn render(markdown: &str, title: &str) -> String
```

## Requirements

- **Parsing:** CommonMark plus GitHub tables, strikethrough and task lists, with `pulldown-cmark`. LaTeX between `$…$` and `$$…$$` becomes MathML (a maintained pure-Rust crate, e.g. `pulldown-latex` or `latex2mathml`; name your choice and why). No JavaScript, no KaTeX (decision D47).
- **No scripts, ever:** the page's first element in `<head>` is a `Content-Security-Policy` meta with `default-src 'none'; style-src 'unsafe-inline'; img-src file: data:` (nothing else). Raw HTML in the Markdown is shown as text, not passed through. Links keep their address; `javascript:` and other non-`http(s)`/`file`/`mailto`/fragment links are rendered as plain text.
- **Look:** one inline `<style>`, greys only (no hue: a test, `tests/no_colour.rs`, checks colour use; read it and keep to it), `color-scheme: light dark` and `prefers-color-scheme` for dark. Readable measure (~70ch), system fonts, monospace code, bordered tables.
- **Escaping:** the title and every text node escaped.

## Where

- `src/markdown.md`: a literate source. Prose explains; the code lives in ```` ```rust ```` blocks, which `build.rs` tangles into `tangled/markdown.rs`. Read `src/lib.md` and `src/viewer.md` first for the house style (headings name what a section does; prose says why, not what).
- `src/markdown.tests.md`: its unit tests, the way `viewer.tests.md` pairs with `viewer.md`.
- Declare the module in `src/lib.md` the way the others are declared.
- `Cargo.toml`: the new crates.
- Touch nothing else.

## Rules of the repository

- Work on your own branch from `m6/merge`: `grok/m9-markdown`. Never push to `m6/merge` or `main`.
- No timers anywhere (`tests/no_timers.rs`).
- Commit author: `Andy Emerson <156483017+andy-emerson@users.noreply.github.com>` — never any other email. Each commit's subject states what is now true; its last line is `Evidence:` naming what was run and what it showed.

## Evidence that earns it

- `cargo test` passes in full (all existing tests too), and `cargo clippy --all-targets` is clean.
- Tests show at least: a heading, a table, a task list, inline and display math as MathML; `<script>`, an `onerror=` attribute, raw `<iframe>` and a `javascript:` link all neutralized; the CSP meta comes first in `<head>`; the title escaped.
- Report back with: the branch and head commit, the crates chosen and why, what you could not do, and the evidence line. Your report is a claim; it will be checked.
