# M5: the Mac steps, walked through

For the Human, on the Mac, with **Mako Debug** open. Each step: what to do, then what you should see. Write a short note per step ("ok", or what was different) and send them in any order. Steps 220 and 221 are already done. This is a plain-words version of `docs/manual-check.md`, which stays the reference: where a detail here differs, the manual check is right (a few setup details here, such as a failing address for 150, are my shorthand).

Before you start: the test server must be running. Open `localhost:8000/fullscreen.html` in a row; if it shows buttons, it is. If not, run `bash ~/Desktop/Browser/m5-setup.sh` in Terminal first.

## 1. Full screen (about 10 minutes)

Set up a pair: in the pane, a row with two pages side by side, one of them `localhost:8000/fullscreen.html`. (The "Full s… | andy-…" row already is one.) Click that row.

- **59.** On the full-screen page, click **Full screen**.
  *Expect:* the page fills the screen in its own window; the main window behind doesn't change; no notice.
- **60.** While it's full screen, press some keys (not Esc) and click in the page.
  *Expect:* it stays full screen.
- **61.** Click in the page's "type here" box and type `f`.
  *Expect:* the `f` is typed; it stays full screen.
- **62.** Press **Esc**.
  *Expect:* full screen ends; the pair and the divider are as before.
  Then: click **Full screen** again, press **⌘`** (switches to the main window), click another row in the pane, click the pair's row again, click on the full-screen page and press **Esc**.
  *Expect:* the page comes back to its place and size in the pair.
- **64.** Click **Full screen in 1 second**, then at once click the other page of the pair.
  *Expect:* nothing goes full screen (a brief flash is allowed; note it).
- **66.** Make the main window full screen with its green button (top left). Click **Full screen** on the page. Press **⌘`** to get back to the main window, and close the full-screen page with the ✕ on its pill in the pane.
  *Expect:* the main window stays full screen; nothing else changes. Leave the main window's full screen afterwards (green button again).
- **105.** Open `localhost:8000/signin.html`, click **Sign in with a pop-up**. Drag the pop-up's pill onto the right half of the sign-in row, so they're a pair. On the sign-in page (the opener), type `localhost:8000/fullscreen.html` into the field, then do step 64 there.
  *Expect:* not full screen.
- **150.** Pair two pages; on the right one type `hello` in any box. On the left page open an address that fails (`localhost:9/`), click the error page, press Tab a few times and type. Then make the left page `fullscreen.html`, click **Full screen**, click another row, and press Esc.
  *Expect:* the error page stays in its half; nothing of the page under it shows through; note whether Tab reached the page under it.

## 2. Keys and clicks (about 10 minutes)

- **208.** Click in each page of a pair, then in a terminal, then in a launcher (a "New" row).
  *Expect:* a grey outline marks whichever has the keyboard; the pane marks its row; nothing else dims.
- **209.** In a page, press each: ⌘T (new row), ⌘W (close), ⇧⌘T (reopen), ⌘R (reload), ⌘[ (back), ⌘] (forward), ⌘L (address field), ⇧⌘L (rows pane), ⌃Tab and ⌃⇧Tab (next and previous row). Then the same in a terminal.
  *Expect:* in a page each does its job; in a terminal the keys go to the shell, except the ⌘ keys, which the menus take.
- **210.** On a page with links (Wikipedia), ⌘-click a link, then middle-click another (if you have a middle button).
  *Expect:* each opens in a new row below, not shown; your row stays.
- **219.** Open Settings (⌘,), tick **Option as Meta**. In a terminal, type `echo one two three`, then press Option-B a few times and Option-F.
  *Expect:* the cursor moves by word. Untick it: Option types characters (∫, ƒ).
- **86.** Open ten terminals and ten pages (⌘T and New, quickly), and type `echo hi` in each terminal.
  *Expect:* every terminal still prints and takes keys.

## 3. Settings, trust and data (about 15 minutes)

- **212.** Settings (⌘,): set Home to `example.com`; on a page press ⇧⌘H. Then set Home to `javascript:x`. Set Default zoom to 125% and open a new row with a page. Choose a Downloads folder and download a file (the test index's "download" link). Quit (⌘Q) and reopen; open Settings again.
  *Expect:* Home goes to example.com; `javascript:x` is refused with a notice and the old Home kept; the new page opens at 125%; the file lands in the chosen folder; settings are kept after reopening.
- **214.** In a trusted row (the shield clicked to trusted), sign in to a site; quit and reopen. In an untrusted row, sign in to another site, close the row, open the site again in a new untrusted row.
  *Expect:* trusted is still signed in; untrusted is signed out. Trusted visits appear in History; untrusted ones never do.
- **215.** History › Clear Browsing Data…: untick Cookies, Clear. Then all three.
  *Expect:* a small panel with History, Cookies, Cache ticked; Clear is grey with none ticked. The first clear keeps trusted sign-ins; the second doesn't.
- **50.** Sign in to a site in one untrusted page; open the same site in another untrusted page.
  *Expect:* the second isn't signed in.
- **169.** Open `example.com`. Look at the shield (right of the address field) and hover it. Then look at it with the empty view, a launcher, a terminal, `file:///etc/hosts` and `data:text/html,hi`. With the terminal focused, click the shield twice.
  *Expect:* always in the same place, never greyed out; the hover says what a click does.
- **171.** Pair `example.com` with `en.wikipedia.org`; open a row with `example.org` and a terminal row with `echo kept` typed. Select the pair and click the shield.
  *Expect:* both pages of the pair reload at once; `example.org` reloads only when you select its row; the terminal still shows `echo kept`.

## 4. Dialogs and drag (about 10 minutes)

Open `localhost:8000/dialogs.html` (and `drop.html` where named).

- **125.** Show the confirm. Hold Esc, and while holding it press ⌘Tab to another app, release Esc there, come back. Then press and release Esc in the page. Then show the confirm again and press Tab until OK or Cancel has a ring, and press Space.
  *Expect:* the page shows keydown +1 and keyup +1 only for the last press; Space answers the confirm.
- **132.** Open "A page still loading, with an alert" in a new row, and at once drag `pixel.svg` (from Finder, in `~/mako-test`) over the page, holding until the alert shows; move a little and let go. Answer the alert, then drag `pixel.svg` onto `drop.html`'s Drop zone.
  *Expect:* the first drop does nothing; the second shows "files: pixel.svg".
- **133.** On `drop.html` show the alert. Click around, scroll, type in its box, resize the window; end it with Reload. Then drag `pixel.svg` onto the Drop zone, and hover links.
  *Expect:* the box works and stays centred; afterwards the drop works and links show the hand.
- **168.** Show a prompt and a sign-in box. Select text in the name field, click the password field and type; Tab between them; press and hold OK and Cancel. Check in light and dark mode (System Settings › Appearance).
  *Expect:* everything grey, no blue: the box, the focused field, the selection, the buttons.
- **134.** Only with a Force Touch trackpad: with an alert showing, force-click a link and a word on the dimmed page.
  *Expect:* no Look Up and no preview.

## Leave unchecked unless there's time

137 (needs an NTLM server), 188 (a two-minute list refresh), 196 items 4–5, 202 (a release-build timing).
