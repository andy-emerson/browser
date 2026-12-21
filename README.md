# Mako

A browser for building browser apps. It puts the tools you build with beside the pages you're building: lanes of pages side by side, a terminal, a Markdown editor and tables of your data, all in one window. Written in Rust, on the WebKit that comes with macOS and Linux.

> **Early development, not ready for general use.** It's checked by automated tests on Linux; on macOS it's built and unit-tested, but not every feature has been checked by hand.

## Principles

- **One thing well.** Everything needed to build and run browser apps, and only that.
- **Simple.** Nothing that isn't needed, and nothing before it's needed.
- **Familiar.** It behaves as you'd expect a browser to.
- **Trust you can tune.** One switch for the web, and you decide what it switches.
- **Trust where it's earned.** It relies on the WebKit your system supplies and patches, rather than rebuilding it.
- **Secure.** Websites are kept apart from everything trusted, such as the address bar and the terminal.

## What it does

- **Split view by drag and drop.** Drag one page beside another to see up to three at once. Pages viewed together form a lane in the sidebar, and lanes can be grouped into sections that are restored when the browser reopens.
- **Secure and trusted modes, one switch apart.** In secure mode, ads and trackers are blocked and nothing a site stores outlasts the page. In trusted mode, sites can keep you signed in. Settings decide which protections the switch controls.
- **No accidental clicks while pages load.** Content arriving above the pointer doesn't push the page under it, and a click is held back if the target changes anyway.
- **Markdown, edited with a live preview** side by side.
- **Data files as tables.** CSV, TSV, Parquet, Arrow and JSON open as sortable tables of any length, filtered with SQL's `WHERE` syntax.
- **Terminals** running your own shell, with pasted text checked for hidden characters.
- **Safe defaults.** Websites must use HTTPS and can't reach your local network or the browser's own pages, and address-bar suggestions stay on your machine until you press Return.

## Known issues

- Downloads from websites fail on macOS.
- Save As can't replace the file you opened, even after a warning.
- Unsaved Markdown edits are lost on restart.
- Passkey sign-ins, such as Google's, fail on macOS until the app is signed by Apple.
- Branching history isn't built yet.
- Windows isn't supported yet.

## Building

macOS 13 or later needs Apple's command line tools (`xcode-select --install`). Linux needs WebKitGTK 2.40 or later (`sudo apt install libwebkit2gtk-4.1-dev libgtk-3-dev` on Debian or Ubuntu). Both need Rust, via [rustup](https://rustup.rs). Then:

```sh
cargo run --release
```

The source is written as Markdown, with the explanations beside the code; the build turns it into Rust.

## More

`docs/WHAT.md` is the design, `docs/WHY.md` the principles and decisions, `docs/HOW.md` the plan, known bugs and check results, `docs/manual-check.md` the hand checklist, and `docs/research/` the research behind the decisions. MIT or Apache-2.0, at your choice.
