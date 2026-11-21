# Untitled Browser

A browser for running browser apps, whether they're served from the web or from your own machine. It's written in Rust, on top of the WebKit that comes with macOS and Linux.

> **Status: early development. Nothing is ready to use yet.** The first five stages are built and pass their checks on Linux. On macOS they build and have been checked by hand, with the differences listed below; the fifth stage's last Mac checks are still to run.

## What it does today

These work on Linux and macOS, except where noted:

- **A browser window.** It has back, forward, reload and an address field. The address field shows the real address of the page, with the site's domain emphasized.
- **Rows of one or two pages** in a side pane. A row shows its pages side by side, with a divider you can drag (Linux only so far), and the page you clicked last gets the keys. Rows can be reordered, paired and unpaired by dragging, and they're still there when you reopen the browser.
- **New opens a launcher:** type an address, or click Terminal. Drop a file on it to open the file.
- **Each page kept apart.** Every page has its own cookies and storage, in memory only, so pages share nothing and nothing they store reaches the disk. Logins don't survive closing the page or the browser.
- **Ads and trackers blocked.** EasyList and EasyPrivacy are downloaded the first time you start the browser, and kept up to date when they expire, checked at launch and when the computer wakes. Blocking starts once they're ready.
- **One switch to trust the web.** The shield in the address field: filled, the web is untrusted and ads and trackers are blocked, which is how it starts every time; clear, trusted, and nothing is blocked. Flipping it reloads the pages on screen; the others reload when you next show them.
- **What you're about to click stays put.** While your pointer rests on a page, content loading above doesn't move what's under it. And if what's under a still pointer changes, your next click doesn't go to it until you move the mouse.
- **Downloads.** Files go to your Downloads folder. The Downloads button beside the address field lists this run's downloads, newest first, with their progress. On macOS a download can be paused, resumed and cancelled; on Linux, cancelled. A download cut off part way is never shown as finished.
- **Pop-ups and dialogs as you'd expect.** A link that opens a new window opens a new row. Alerts, prompts and sign-in boxes appear over the page that asked (on macOS too, inside the page), and the rest of the browser stays usable.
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
  - A paste never runs anything: a paste with a line break or hidden characters is refused, with a short notice.
  - Closing a terminal works like closing a terminal window on your desktop.

There is no menu bar yet: close the window to quit. On macOS that also means ⌘C, ⌘V and ⌘Q do nothing; right-click › Paste works. On macOS the page you aren't using isn't dimmed yet. Not yet checked on a Mac: the right-click menu's Download items, and checking the lists when the computer wakes.

## What it values

- **One thing well.** Everything needed to run browser apps, and only that.
- **Simple.** Nothing that isn't needed, and nothing before it's needed.
- **Familiar.** It behaves as you'd expect a browser to, and as its WebKit does, except where running browser apps calls for something different.
- **Trust where it's earned.** It relies on the WebKit your system supplies and patches, and on a short list of trusted packages, rather than rebuilding them.
- **Secure.** Websites are kept apart from everything trusted, such as the address bar and the terminal.

## Platforms

- **macOS:** built and checked by hand on a Mac, with the differences noted above.
- **Linux:** the same code, using WebKitGTK. Built and tested.
- **Windows:** not supported. Nothing has been compiled for it.

## Building

You'll need:

- **macOS:** Apple's command line tools (`xcode-select --install`) and Rust, via [rustup](https://rustup.rs).
- **Linux:** Rust via rustup, plus WebKitGTK 2.40 or later and the GTK development packages. On Debian or Ubuntu:

  ```sh
  sudo apt install libwebkit2gtk-4.1-dev libgtk-3-dev
  ```

Then, from the `code` folder:

```sh
cargo run --release
```

The source is written as Markdown, with the explanations beside the code. The build turns it into Rust automatically.

## Documentation

- `claude/WHAT.md`: the design, from a developer's point of view.
- `claude/WHY.md`: the principles and the decisions made.
- `claude/HOW.md`: the build plan, its progress, known bugs and the latest check results.
- `code/docs/manual-check.md`: the checklist for checking a build by hand.
