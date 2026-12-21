# Mako

A browser for running browser apps, whether they're served from the web or from your own machine. It's written in Rust, on top of the WebKit that comes with macOS and Linux.

> **Status: early development. Nothing is ready to use yet.** The first thirteen stages are built and pass their checks on Linux and macOS. A Chromium-based version is being built alongside, in its own repository.

## What it does today

These work on Linux and macOS, except where noted:

- **A browser window.** Back, forward, reload, Home and New sit left of the address field; the trust shield and Settings (a gear on macOS, the ☰ menu on Linux) sit right of it. The address field shows the real address of the page, with the site's domain emphasized, and a star to keep the page as a favorite. A refused or failed address gets a clear error page in the page's place, not a message in the address field. The bell at the far right opens a pane with two tabs: Notices, which stay until you deal with them, with repeats merged into one, and Downloads. The bell counts your open notices and shows the progress of downloads under way.
- **Search from the address field** with Brave Search. A list under the field suggests from your history, favorites and open lanes, and nothing you type leaves your machine until you press Return. A password typed or pasted before an address's host is never sent to the search engine: while secure the address is refused, and while trusted the page opens without it, and it is sent only as your sign-in to that site, with a notice saying where it went.
- **Lanes of up to three pages** in a Sidebar. A lane shows its pages side by side, with dividers you can drag. The page you're using has a thin grey outline and gets the keys. Drag a page within its lane, onto another lane, or between lanes to make a new one. Group lanes in named sections you can collapse. Your lanes and sections are still there when you reopen the browser, which starts at the launcher with nothing loaded until you choose. New lanes go at the top. Drop a favorite or a History item on the Open tab to add a lane without loading it. A link you open in the background waits, named by its text, until you select it. Lanes show pages by their titles, with no site icons: Mako doesn't fetch or keep them, and deletes any an earlier version kept.
- **History and Favorites** are tabs of the Sidebar beside Open, each with a filter. Favorites can be pages or whole lanes, kept in sections: add one with the star, by right-clicking a lane, or by dragging a page or lane onto the Favorites tab. Clear History is at the foot of the History tab.
- **Keyboard shortcuts** as in Safari on macOS and Chrome or Firefox on Linux: new lane, close lane, reopen a closed lane, next and previous lane, the address field, reload, back and forward, find, zoom, print, history and favorites. A terminal gets every key while you use it, except the keys that move to the next or previous lane (Ctrl+Page Down and Up on Linux, ⇧⌘] and ⇧⌘[ on macOS). Middle-click or ⌘-click (Ctrl-click on Linux) opens a link in a lane in the background.
- **Menus** as each system has them: the menu bar on macOS, and a ☰ menu on Linux, whose submenus (File, Edit, View, History, Window, Help) mirror the Mac's menus, with Settings and Quit (Ctrl+Q) at its foot; each shows only what can apply to the page you're on. A Settings window with two tabs: General (your home page, downloads folder, default zoom, light or dark appearance, and the terminal's shell and font) and Trust (what the trust switch changes, how it starts, and the block lists); Keyboard Shortcuts; and Clear Browsing Data.
- **Find in page, zoom and printing**, WebKit's own. On Linux, find says how many matches there are; on macOS it says only when there are none.
- **New opens a launcher:** type an address, click Terminal or New Markdown, or click one of your favorites. Drop a file on it, or on the address field, to open it, or click Open File… to pick one. Home takes the page you're in back to your home page, the launcher unless you set one.
- **Read Markdown files.** Drop a `.md` file on the launcher, pick one, or follow a link to one, and Mako shows it as a readable page: tables, footnotes, task lists, callouts, maths, and the small set of HTML GitHub allows, such as collapsible sections. It runs no scripts, and it reads only images from the file's own folder and below.
- **Edit Markdown files.** A Markdown page has a small bar: Edit and Preview switch between the text and the rendered page (⇧⌘P, Ctrl+Shift+P), and Split puts the editor and a preview side by side, the preview following as you type. New Markdown on the launcher starts an empty "Untitled" document.
  - **Save As…** (⌘S, Ctrl+S) opens your system's save dialog, starting in your downloads folder with the file's own name, and writes the text where you choose, with the file's own line endings. Mako never changes the file you opened: choosing it is refused, and the bar says so. Cancel writes nothing.
  - **Edits you haven't saved are asked about** before they'd be lost: closing the last page showing the file, Reload, typing another address over it, Home, or quitting. You can Save As…, Discard or Cancel.
  - **Limits:** edits you haven't saved don't survive a restart; on macOS, quitting from the Dock or logging out doesn't ask, and loses them; and on macOS the question at Quit and Save As… haven't been checked by hand yet. Find, zoom and printing don't work on Markdown pages yet.
- **Look through data files.** Open a CSV, TSV, Parquet or Arrow file and Mako shows it as a grid you can scroll to the end of, however long it is; a CSV written with semicolons is read with them. A JSON file that is a list of records opens as a table too, and any other JSON as text; Open as Table and Open as Text, in the View menu, switch between the two.
  - **Sort** by clicking a column's header: ascending, descending, then back to the file's order. Sort several headers and they all apply, in the order you clicked them, each header showing its arrow and its place.
  - **Filter** by typing a condition in the bar over the grid, as in SQL: `city = 'Oslo' AND n > 5`, `name LIKE 'A%'`, `price IS NULL`. The status line shows how many rows are left ("21 of 200 rows"); Escape clears the filter, or stops one still running. A filter Mako can't read is explained in words under the bar. Where your text could mean two things, such as a number typed against a column of text, Mako asks which you meant, once for that column, rather than guessing.
  - **Your filters are kept.** Every filter you run is saved, and offered under the bar as you type, on any table: those that fit the table you're on come first. A × removes one, with Undo.
  - **Long values** you select grow out of their cell to show the whole value, scrolling if they're very long, and the selected cell's row and column are shaded so you can follow them.
  - **Big tables:** a sort or filter reads the whole table into memory only if it fits in the memory free at that moment; if not, Mako says so and leaves the table as it was. Sorts and filters aren't kept when you close the browser.
- **Ads and trackers blocked.** EasyList and EasyPrivacy are downloaded the first time you start the browser, and kept up to date when they expire, checked at launch and when the computer wakes. Blocking starts once they're ready.
- **One switch to trust the web.** The shield button: filled, secure; clear, trusted. (The shield's tooltip, Settings and the launch notices still say "untrusted" for secure.) It starts the way you left it, or always secure if you choose that in Settings. Flipping it reloads the pages on screen; the others reload when you next show them. By default:
  - **Secure:** ads and trackers are blocked, every page keeps its own cookies and storage in memory only, and nothing a page stores, no sign-in you type, and no history outlives the page.
  - **Trusted:** nothing is blocked, sites keep you signed in across restarts, and visits are kept in your history.

  In Settings you can fix any of the four (blocking, site data, history, passwords in addresses) at its safer or looser setting whatever the switch says. Favorites are yours, so they're kept either way.
- **What you're about to click stays put.** While your pointer rests on a page, content loading above doesn't move what's under it, and a preview floating over the page doesn't count as what's under it. And if what's under a still pointer changes, your next click doesn't go to it until you move the mouse.
- **Downloads.** Files go to your Downloads folder, or one you choose. The bell's Downloads tab lists this run's downloads, newest first, with their progress; a download starting opens nothing, and the bell shows its progress. On macOS a download can be paused, resumed and cancelled; on Linux, cancelled. A download cut off part way is never shown as finished.
- **Pop-ups and dialogs as you'd expect.** A link that opens a new window opens a new lane. Alerts, prompts and sign-in boxes appear over the page that asked, and the rest of the browser stays usable; going somewhere else closes them.
- **Drag and drop.** A page that takes files gets them (on macOS; on Linux WebKit gives pages no dropped files), and dragging out of a page works.
- **Copying from a page** happens only when you click or press a key there: a page can't write to your clipboard on its own. Uploads use your system's file picker.
- **Safe by default.**
  - Websites load over HTTPS. Apps on your own machine and devices on your local network, such as a router, may use plain HTTP.
  - A website's own requests can't reach your local network, with two known exceptions: a public page framed inside a local app, and a public name that points at a local address.
  - Websites can't launch other programs, and can't talk to the browser itself or to the terminal. A website's link to a file on your computer opens only if you say Open when Mako asks; while trusted, that answer is remembered for that site and that file until you switch to secure.
  - An address you type never runs as code. An address carrying a username or password is refused, except a password you type yourself while trusted (above).
- **Full screen**, the way each platform's WebKit does it. Esc always leaves it. On macOS there's no "Press Esc" notice, as WebKit shows none there.
- **Files you type** (`file:` addresses) open, a Markdown file as a readable page and a data file as a grid, and on macOS a file can use the files in its own folder and below.
- **Built-in terminals** running your usual shell, or one you choose in Settings, in the font and size you choose, as many as you like, from the launcher.
  - A multi-line paste waits at the prompt when your shell supports it (zsh does, and bash from 5.1). Characters you can't see are removed from every paste. On Linux, middle-click pastes your selection the same way.
  - Links in a terminal's output open with ⌘-click (Ctrl-click on Linux) in a new lane. Hovering a link shows where it really leads, and a link to a file, your own machine or your local network asks first.
  - Drop a file on a terminal to type its path, quoted for your shell; a dropped link is quoted the same way, and dropped text goes in as a paste does.
  - Closing a terminal works like closing a terminal window on your desktop.

On macOS a web page can't take over Mako's ⌘ keys, and web pages are told the browser is Safari, so sites treat it as one.

## What it values

- **One thing well.** Everything needed to run browser apps, and only that.
- **Simple.** Nothing that isn't needed, and nothing before it's needed.
- **Familiar.** It behaves as you'd expect a browser to, and as its WebKit does, except where running browser apps calls for something different.
- **Trust you can tune.** One switch for the web, and you decide what it switches. What sites leave behind follows the switch; what you choose to keep is yours.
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
