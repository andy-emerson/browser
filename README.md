# Mako

A browser for running browser apps, whether they're served from the web or from your own machine. It's written in Rust, on top of the WebKit that comes with macOS and Linux.

> **Status: early development. Nothing is ready to use yet.** The first six stages are built and pass their checks on Linux and macOS; a few of the sixth's hand checks on macOS are still to run.

## What it does today

These work on Linux and macOS, except where noted:

- **A browser window.** Back, forward, reload, Home and New sit left of the address field; the trust shield and Downloads sit right of it. The address field shows the real address of the page, with the site's domain emphasized. A refused or failed address gets a clear error page in the page's place, not a message in the address field.
- **Rows of up to three pages** in a side pane. A row shows its pages side by side, with dividers you can drag. The page you're using has a thin grey outline and gets the keys. Drag a page within its row, onto another row, or between rows to make a new one; rows are still there when you reopen the browser.
- **Keyboard shortcuts** as in Safari on macOS and Chrome or Firefox on Linux: new row, close row, reopen a closed row, next and previous row, the address field, reload, back and forward, find, zoom and print. A terminal gets every key while you use it. Middle-click or ⌘-click (Ctrl-click on Linux) opens a link in a row in the background.
- **Menus** as each system has them: the menu bar on macOS, and a ☰ menu on Linux. Settings for your home page, downloads folder and default zoom; Keyboard Shortcuts; and Clear Browsing Data.
- **Find in page, zoom and printing**, WebKit's own. On Linux, find says how many matches there are; on macOS it says only when there are none.
- **New opens a launcher:** type an address, or click Terminal. Drop a file on it, or on the address field, to open it. Home takes the page you're in back to your home page, the launcher unless you set one.
- **Icons** of the pages in the side pane.
- **Ads and trackers blocked.** EasyList and EasyPrivacy are downloaded the first time you start the browser, and kept up to date when they expire, checked at launch and when the computer wakes. Blocking starts once they're ready.
- **One switch to trust the web.** The shield button: filled, the web is untrusted, which is how it starts every time; clear, trusted. Flipping it reloads the pages on screen; the others reload when you next show them.
  - **Untrusted:** ads and trackers are blocked, every page keeps its own cookies and storage in memory only, and nothing a page stores, no sign-in you type, and no history outlives the page.
  - **Trusted:** nothing is blocked, sites keep you signed in across restarts, and visits are kept in your history.
- **What you're about to click stays put.** While your pointer rests on a page, content loading above doesn't move what's under it. And if what's under a still pointer changes, your next click doesn't go to it until you move the mouse.
- **Downloads.** Files go to your Downloads folder, or one you choose. The Downloads button opens a small panel of this run's downloads, newest first, with their progress. On macOS a download can be paused, resumed and cancelled; on Linux, cancelled. A download cut off part way is never shown as finished.
- **Pop-ups and dialogs as you'd expect.** A link that opens a new window opens a new row. Alerts, prompts and sign-in boxes appear over the page that asked, and the rest of the browser stays usable; going somewhere else closes them.
- **Drag and drop.** A page that takes files gets them (on macOS; on Linux WebKit gives pages no dropped files), and dragging out of a page works.
- **Copying from a page** happens only when you click or press a key there: a page can't write to your clipboard on its own. Uploads use your system's file picker.
- **Safe by default.**
  - Websites load over HTTPS. Apps on your own machine and devices on your local network, such as a router, may use plain HTTP.
  - A website's own requests can't reach your local network, with two known exceptions: a public page framed inside a local app, and a public name that points at a local address.
  - Websites can't open files on your computer or launch other programs, and can't talk to the browser itself or to the terminal.
  - An address you type never runs as code, and an address carrying a username or password is refused.
- **Full screen**, the way each platform's WebKit does it. Esc always leaves it. On macOS there's no "Press Esc" notice, as WebKit shows none there.
- **Files you type** (`file:` addresses) open, and on macOS a file can use the files in its own folder and below.
- **Built-in terminals** running your usual shell, as many as you like, from the launcher.
  - A multi-line paste waits at the prompt when your shell supports it (zsh does, and bash from 5.1). Characters you can't see are removed from every paste.
  - Closing a terminal works like closing a terminal window on your desktop.

On Linux there's no keyboard way out of a terminal yet: click the bar or the side pane. On macOS a web page can't take over Mako's ⌘ keys.

## What it values

- **One thing well.** Everything needed to run browser apps, and only that.
- **Simple.** Nothing that isn't needed, and nothing before it's needed.
- **Familiar.** It behaves as you'd expect a browser to, and as its WebKit does, except where running browser apps calls for something different.
- **Trust where it's earned.** It relies on the WebKit your system supplies and patches, and on a short list of trusted packages, rather than rebuilding them.
- **Secure.** Websites are kept apart from everything trusted, such as the address bar and the terminal.

## Platforms

- **macOS 13 or later:** built and checked by hand on a Mac.
- **Linux:** the same code, using WebKitGTK 2.40 or later. Built and tested.
- **Windows:** not supported. Nothing has been compiled for it.

## Building

You'll need:

- **macOS:** Apple's command line tools (`xcode-select --install`) and Rust, via [rustup](https://rustup.rs).
- **Linux:** Rust via rustup, plus WebKitGTK 2.40 or later and the GTK development packages. On Debian or Ubuntu:

  ```sh
  sudo apt install libwebkit2gtk-4.1-dev libgtk-3-dev
  ```

Then, from the repository's folder:

```sh
cargo run --release
```

The program is called `mako-browser`. The source is written as Markdown, with the explanations beside the code. The build turns it into Rust automatically.

## Licence

MIT or Apache-2.0, at your choice (`LICENSE-MIT`, `LICENSE-APACHE`).

## Documentation

- `docs/WHAT.md`: the design, from a developer's point of view.
- `docs/WHY.md`: the principles and the decisions made.
- `docs/HOW.md`: the build plan, its progress, known bugs and the latest check results.
- `docs/manual-check.md`: the checklist for checking a build by hand.
