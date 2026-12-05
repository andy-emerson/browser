# Mako

A browser for working in web apps and with your own documents and data, side by side. Lanes keep the pages and tools you use together in view. One switch decides how far you trust the web.

> **Status: early development. Nothing is ready to use yet.** Mako is at its first stage on macOS: one window with Mako's bar above a single page.

## What it does today

On macOS (Intel, tested on macOS 15.7):

- **A window with Mako's bar.** Type an address in the bar to go there; Back, Forward and Reload work, and the window takes the page's title. The bar's other buttons are there but don't do anything yet.
- **Closed to remote control.** The browser opens no debugging port, whatever it's started with. A Develop menu switch, off by default, comes later.

## Where it's going

Coming, in roughly this order:
- **Lanes:** pages side by side in a Sidebar, grouped in sections.
- **A trust switch** you can tune.
- **Favorites, history, and an address field** that searches and filters what you've kept.
- **A Markdown viewer and editor**, side by side in one lane.
- **A table viewer** that queries your data files and databases.
- **Developer tools** for the web apps you build.

Each arrives when it's built and checked, and this page says so only then.

## What it values

- **Familiar.** It behaves as you'd expect a browser to.
- **Trust you can tune.** What sites leave behind follows one switch; what you keep is yours.
- **Simple.** It does what it's for, with nothing extra.

## Building it

On a Mac with Rust installed:

```sh
cargo build
tools/bundle.sh
open target/debug/Mako.app
```

The first build downloads the Chromium Embedded Framework, about 150 MB. The app is signed only for your own machine; builds for other people wait for a Developer ID.

## License

Proprietary. See `LICENSE`.
