## Version B (apply if M5 is ruled earned)

As Version A, with these changes:

**The status line:**

```markdown
> **Status: early development. Nothing is ready to use yet.** The first six stages are built and pass their checks on Linux and macOS.
```

**"What it does today":** replace the first four bullets, and the shield, downloads, pop-ups and terminal bullets, with these. Keep the rest as in A.

```markdown
- **A browser window.** Back, forward, reload, Home and New sit left of the address field; the trust shield and Downloads sit right of it. The address field shows the real address of the page, with the site's domain emphasized. A refused or failed address gets a clear error page in the page's place, not a message in the address field.
- **Rows of up to three pages** in a side pane. A row shows its pages side by side, with dividers you can drag. The page you're using has a thin grey outline and gets the keys. Drag a page within its row, onto another row, or between rows to make a new one; rows are still there when you reopen the browser.
- **Keyboard shortcuts** as in Safari on macOS and Chrome or Firefox on Linux: new row, close row, reopen a closed row, next and previous row, the address field, reload, back and forward, find, zoom and print. A terminal gets every key while you use it. Middle-click or ⌘-click (Ctrl-click on Linux) opens a link in a row in the background.
- **Menus** as each system has them: the menu bar on macOS, and a ☰ menu on Linux. Settings for your home page, downloads folder and default zoom; Keyboard Shortcuts; and Clear Browsing Data.
- **Find in page, zoom and printing**, WebKit's own. On Linux, find says how many matches there are; on macOS it says only when there are none.
- **New opens a launcher:** type an address, or click Terminal. Drop a file on it, or on the address field, to open it. Home takes the page you're in back to your home page, the launcher unless you set one.
- **Icons** of the pages in the side pane.
- **One switch to trust the web.** The shield button: filled, the web is untrusted, which is how it starts every time; clear, trusted. Flipping it reloads the pages on screen; the others reload when you next show them.
  - **Untrusted:** ads and trackers are blocked, every page keeps its own cookies and storage in memory only, and nothing a page stores, no sign-in you type, and no history outlives the page.
  - **Trusted:** nothing is blocked, sites keep you signed in across restarts, and visits are kept in your history.
- **Downloads.** Files go to your Downloads folder, or one you choose. The Downloads button opens a small panel of this run's downloads, newest first, with their progress. On macOS a download can be paused, resumed and cancelled; on Linux, cancelled. A download cut off part way is never shown as finished.
- **Pop-ups and dialogs as you'd expect.** A link that opens a new window opens a new row. Alerts, prompts and sign-in boxes appear over the page that asked, and the rest of the browser stays usable; going somewhere else closes them.
- **Built-in terminals** running your usual shell, as many as you like, from the launcher.
  - A multi-line paste waits at the prompt when your shell supports it (zsh does, and bash from 5.1). Characters you can't see are removed from every paste.
  - Closing a terminal works like closing a terminal window on your desktop.
```

**After the list, add the limits:**

```markdown
On Linux there's no keyboard way out of a terminal yet: click the bar or the side pane. On macOS a web page can't take over Mako's ⌘ keys.
```

**"Platforms":** unchanged from A.
