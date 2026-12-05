# Changes to the approved W2/W4/W6 drafts from the rulings of 2026-12-04 20:15–22:41

The Human approved the W2, W4 and W6 drafts at 21:01, except D215 item 3 and the password items. These entries replace or extend the drafts accordingly; they are recorded with each milestone's doc pass once the code they describe is merged and checked.

## D215 (W2 WHY draft, item 1)
- **Item 1 becomes:** a typed address carrying a password before its host (`name:password@host`, no space) is a **member of the trust switch** (the Human, 21:01; ruling A = a1, B = b1):
  - **Safer form (untrusted by default):** refused. The error page shows in the page's place, and a notice offers one click to Settings.
  - **Looser form (trusted):** the address loads **without** the credentials, and the typed name and password answer the server's sign-in request once, kept or forgotten as a password typed in a site's sign-in box is (D182). The password never appears in the address field, history, lanes or favorites.
  - **A notice each time it is sent** (the Human, 22:36): "Sent your sign-in to <site> as <name>", naming the site as the address really names it, never the password, posted the moment the credentials are sent (so it is true whether or not the site accepts them, and even if the page closes).
  - **Its own setting** in Settings › Trust, "Passwords in addresses": Follow the trust switch (default) / Never open / Always open. Changing it reloads no page. `settings.toml` becomes version 3 (D230's migration fills it for older files).
  - Text with a space that holds a password is refused in both forms, never searched. `https://user@host` (a user name, no password) is refused in both forms.
  - *Why:* Familiarity (Chrome and Firefox open such addresses; Firefox warns first), with the trust switch deciding, as for its other members. a1 keeps the password out of every saved record; the switch still decides whether it is used at all (disguised addresses such as `www.mybank.com:login@evil.example`, plain `http://`, accidental pastes); the notice names the real site, as Firefox's warning does, without a dialog.
  - *Rejected:* always refused (unfamiliar; breaks router and NAS admin pages); a standalone setting (the switch already has a pattern for this); loading the address as typed (the password shown and saved in plain text); stripping it from saved files afterwards (the engine's own history keeps it); a confirmation dialog (no dialogs).
- **Item 3 closed (the Human, 21:12): as built.** A single name with a port is an address only when a path follows (`nas:8080/`, `nas:8080/admin`); a bare `nas:8080` or `chapter:12` is a search. *Rejected:* every `name:port` an address (Chrome's rule; `chapter:12` would try to open a website); known hosts from history only (a lookup the suggestion list already nearly does).
- **Item 5 confirmed:** `name@host` with no colon holds no password in a form a browser would send, so it is a search.

## D225 (W4 WHY draft, item 1)
- **Raw HTML** is no longer dropped wholesale (the Human, 21:01): a small allowlist of harmless tags and attributes is kept, following GitHub's approach, cleaned in Rust before the page is built; everything else is removed. Scripts stay off; images and links inside it follow the viewer's existing folder and link rules. (The allowlist is recorded with the built code.)
- **Mermaid** shows as code by default; drawing it is an optional part, fetched the first time a document uses it, offered in the notice pane (the Human, 20:46; not built).

## D231 (W4 WHY draft, item 2)
- **Known limit removed:** a lane made from a link stays checked after a restart, and when reopened (the Human, 20:46, "nothing changes over a restart"). `navigator.toml` gains a mark on such pages (version 6); older files read with no marks; a page the user names (typed, dropped, picked) is unmarked.

## D88 (changed, the Human 2026-12-04 22:41, narrowed 2026-12-05 06:22): where a local page's links may lead
- **Ruling (a), 2026-12-05:** a link the user clicks on a local web page to a **Markdown or table file** (.md, .csv, .parquet, .arrow and the grid's other table names) opens wherever the file is, judged (the real path; re-checked when its lane opens, also after a restart). Any **other file outside the page's folder**: on macOS refused with a notice ("Only Markdown and table files open from outside this page's folder"); on Linux it opens, as it did before — a **known bug** to close later. Inside the folder, unchanged.
- **Middle/⌘-click** (the Human, 06:47; D126, D166): opens behind exactly what a left click would open in place. D147 keeps only its original case: a page dragging a `file:` link onto the launcher or the bar is refused. A `file:` link opened behind whose path hides a slash (%2F, %5C) is refused; on macOS a non-viewer file opens behind only if it really (decoded, resolved) lies in the page's folder.
- **Unchanged:** a local page's scripts can't read other files; Mako never launches anything; a web page's links never open a local file; a Markdown page serves only images from its own folder.
- *Why:* Familiarity for the viewers, which run no scripts and read nothing but images. The 22:41 version (any local file) was narrowed because a local page's script can steer the user's click (swap an address on press, an invisible full-page link), and with downloads not prompting a page could drop an HTML file into Downloads and open it with read access to all of Downloads (security review, 2026-12-05).
- *Rejected:* folder only for everything (unfamiliar, and silent on the Mac); any local file (the Downloads chain); local HTML pages reading only themselves (Chrome's model: closes the chain but breaks saved pages' own images and styles — a later decision for HTML).
- *Reopen trigger:* the Linux HTML bug is closed, or HTML files get Chrome's model.

## D232 (W6 WHY draft, item 2)
- **A Markdown page's link to a table** opens in the grid (the Human, 2026-12-04 20:29), wherever the table is, judged. The HOW limit "waiting on your answer" is removed.

## D231 (again, the Human 2026-12-05 06:47)
- **A Markdown page's link to another .md** opens wherever the file is, judged, as table links do (Markdown pages run no scripts, so a click can't be steered). This replaces "its own folder and below" for Markdown→Markdown links.

## Optional parts (for the optional-parts milestone, not built)
- **Intended use of the notice pane:** offering an optional part the first time a page needs it ("Fetch / Not now").
- **Testing:** each new build installed for testing starts with no optional parts; the install step clears the parts folder, and the app itself behaves as a normal build (the Human, 21:01; the Agent's proposal for how).
