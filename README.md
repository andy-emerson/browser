# Mako

A browser for running browser apps, whether they're served from the web or from your own machine, with the tools you use beside them: a terminal, a Markdown editor, and a viewer for data files. It's written in Rust, on top of the WebKit that comes with macOS and Linux.

> **Status: early development. Not ready for general use.** Thirteen stages are built. All of them pass their automated checks on Linux, apart from known timing flakes in the tests. On macOS each is built and its unit tests pass, but the hand checks are incomplete: the latest stage (sorting and filtering tables, JSON tables, Save As) hasn't been fully checked by hand on a Mac, and downloads from websites currently fail there (see Limits). A Chromium-based version is being built alongside, in its own repository.

## What makes it different

- **Lanes instead of tabs.** Your pages live in a Sidebar as lanes, stacked vertically. A lane holds up to three pages side by side, with dividers you can drag; drag a page within its lane, onto another lane to join it, or between lanes to make a new one. Group lanes in named sections you can collapse. Lanes and sections are still there when you reopen the browser, and a link you open in the background (middle-click, or ⌘-click; Ctrl-click on Linux) waits, unloaded, named by its text, until you select it. Lanes show pages by their titles, with no site icons: Mako doesn't fetch or keep them.
- **One switch to trust the web.** The shield button: filled, secure; clear, trusted. Flipping it reloads the pages on screen; the others reload when you next show them.
  - **Secure:** ads and trackers are blocked, every page keeps its own cookies and storage in memory only, and nothing a page stores, no sign-in you type, and no history outlives the page.
  - **Trusted:** nothing is blocked, sites keep you signed in across restarts, visits are kept in your history, and your answer to a site's link to a file on your computer is remembered until you switch back.

  It switches four things: blocking, site data, history, and passwords in addresses (a password typed before an address's host is never sent to the search engine; secure refuses the address, and trusted sends the password only to that site, as your sign-in, with a notice). In Settings you can pin any of the four at its safer or looser setting, whatever the switch says. Favorites are yours, so they're kept either way. (The shield's tooltip, Settings and the launch notices still say "untrusted" for secure.)
- **What you're about to click stays put.** While your pointer rests on a page, content loading above doesn't move what's under it, and a preview floating over the page doesn't count as what's under it. If what's under a still pointer changes anyway, your next click doesn't go to it until you move the mouse.
- **Markdown you can read and write.** Open a `.md` file and Mako shows it as a readable page, much as GitHub does: tables, footnotes, task lists, callouts, maths, and the small set of HTML GitHub allows. It runs no scripts, and reads only images from the file's own folder and below. A small bar switches between Edit and Preview (⇧⌘P, Ctrl+Shift+P), and Split puts the editor beside a live preview. New Markdown on the launcher starts an empty document.
  - **Save As…** (⌘S, Ctrl+S) opens your system's save dialog, starting in your downloads folder with the file's own name. Mako never changes the file you opened: choosing it is refused, and the bar says so.
  - **Edits you haven't saved are asked about** before they'd be lost: closing the file's last page, Reload, typing another address over it, Home, or quitting. You can Save As…, Discard or Cancel.
- **Data files as tables.** Open a CSV, TSV, Parquet or Arrow file, or a JSON file that is a list of records, and Mako shows it as a grid you can scroll to the end of, however long it is. Open as Table and Open as Text, in the View menu, switch a JSON file between the two.
  - **Sort** by clicking headers; several sorted headers apply together, in the order you clicked them.
  - **Filter** by typing a condition in the bar over the grid, as in SQL: `city = 'Oslo' AND n > 5`, `name LIKE 'A%'`, `price IS NULL`. The status line shows how many rows are left, and a filter Mako can't read is explained in words. Every filter you run is kept and offered again as you type.
  - **Long values** you select grow out of their cell to show the whole value.
  - A sort or filter runs only if the table fits in the memory free at that moment; if not, Mako says so and leaves the table as it was.
- **Built-in terminals** running your usual shell, as many as you like, from the launcher. Characters you can't see are removed from every paste, and a multi-line paste waits at the prompt when your shell supports it. Drop a file on a terminal to type its quoted path. Links in its output open with ⌘-click (Ctrl-click on Linux); hovering one shows where it really leads, and a link to a file, your own machine or your local network asks first. On Linux, middle-click paste goes through the same paste check.

## Everything else you'd expect

These work on Linux and macOS, except where noted.

- **The window.** Back, forward, reload, Home and New left of the address field; the shield and Settings right of it; the bell at the far right for notices and downloads. The address field shows the page's real address, with the site's domain emphasized, and a star to keep it as a favorite. A refused or failed address gets an error page in the page's place.
- **Search** with Brave Search from the address field. Suggestions come from your history, favorites and open lanes, and nothing you type leaves your machine until you press Return.
- **New opens a launcher:** type an address, open a terminal or a new Markdown document, pick a favorite, or drop or pick a file to open. You can also type `file:` addresses.
- **History and Favorites** are tabs of the Sidebar, each with a filter. Favorites can be pages or whole lanes, in sections.
- **Keyboard shortcuts** as in Safari on macOS and Chrome or Firefox on Linux. A terminal gets every key while you use it, except the keys that move between lanes.
- **Menus** as each system has them: the menu bar on macOS, a ☰ menu on Linux. Settings has a General tab (home page, downloads folder, zoom, appearance, the terminal's shell and font) and a Trust tab (what the switch changes, how it starts, the block lists).
- **Find, zoom and printing,** WebKit's own; **full screen**, with Esc always leaving it.
- **Ads and trackers blocked** in secure mode, with EasyList and EasyPrivacy downloaded at first start and kept up to date.
- **Downloads** to your Downloads folder or one you choose, listed in the bell's Downloads tab with their progress (but see Limits for macOS).
- **Pop-ups and dialogs as you'd expect:** a new window opens a new lane, and alerts appear over the page that asked.
- **Drag and drop** into and out of pages (on Linux, WebKit gives pages no dropped files).
- **Safe by default.** Websites load over HTTPS; apps on your own machine and your local network may use plain HTTP. A website's own requests can't reach your local network, with two known exceptions: a public page framed inside a local app, and a public name that points at a local address. Websites can't launch programs or talk to the browser or the terminal; a website's link to a file on your computer opens only if you say so. A page can't write to your clipboard on its own. On macOS a web page can't take over Mako's ⌘ keys, and web pages are told the browser is Safari, so sites treat it as one.

## Limits

- **Downloads from websites fail on macOS** right now: the download stops as it starts and the Downloads tab offers Resume. Linux isn't affected.
- **The newest features haven't been checked by hand on a Mac:** sorting and filtering tables, JSON tables, and Save As. They build and pass their unit tests there.
- **No branching history yet.**
- **Markdown:** edits you haven't saved don't survive a restart, and on macOS quitting from the Dock or logging out loses them without asking. Find, zoom and printing don't work on Markdown pages yet.
- **Tables:** sorts and filters aren't kept when you close the browser; a JSON file that stores each column as a list opens only as text; and a typed filter close to 16 KiB long gets no answer instead of a message.
- **Not signed by Apple yet,** so sign-ins that need passkeys, such as Google's, fail on macOS.
- **No Windows.** Nothing has been compiled for it.

## What it values

- **One thing well.** Everything needed to run browser apps, and only that.
- **Simple.** Nothing that isn't needed, and nothing before it's needed.
- **Familiar.** It behaves as you'd expect a browser to, and as its WebKit does, except where running browser apps calls for something different.
- **Trust you can tune.** One switch for the web, and you decide what it switches. What sites leave behind follows the switch; what you choose to keep is yours.
- **Trust where it's earned.** It relies on the WebKit your system supplies and patches, and on a short list of trusted packages, rather than rebuilding them.
- **Secure.** Websites are kept apart from everything trusted, such as the address bar and the terminal.

## Platforms

- **macOS 13 or later:** built and unit-tested on a Mac; most stages also checked by hand, though some steps of several are still to run (see `docs/HOW.md`).
- **Linux:** the same code, using WebKitGTK 2.40 or later. Built and tested, including the full automated suite.
- **Windows:** not supported.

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
