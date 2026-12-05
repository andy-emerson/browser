# W4 doc review drafts (approved by the Human, 2026-12-04 21:01)

Drafted 2026-12-04 from `w4/on-w2` at c13bd63, which is W2 plus W4. Tonight's rulings amend these (see ruling-changes-2026-12-04.md, sections D225 and D231).

## WHY.md

1. **D225, rewritten in place: what the Markdown viewer reads (G35)**
   - **Decision** (2026-11-28, narrowed 2026-12-01): GitHub's and comrak's forms. This covers pipe tables, footnotes (inline ones too), strikethrough, sub- and superscript, task lists, definition lists, plain `::: name` blocks, heading ids, autolinks, `> [!NOTE]` callouts, `$`/`$$` maths as MathML, wiki links and front matter. Raw HTML is dropped. Mermaid shows as code.
   - **The guard:** a broken or Pandoc-style `:::` fence never wraps the rest of the document. Its lines show as plain text.
   - **Full Pandoc** comes later as an optional part (the lean-core principle).
   - **Why:** comrak covers nearly all of it in Rust for about 0.9 MB. Pandoc's attribute divs, trailing-colon divs and simple or multiline tables would need a parser of our own (D225's reopen trigger), and Pandoc itself is GPL and large.
   - **Rejected:** writing our own pre-pass; accepting the gaps unguarded, where a trailing-colon fence swallowed the document.
   - **Reopen trigger:** Pandoc as an optional part is built.

2. **New D231: the Markdown viewer's reach and its reader**
   - **Decision:** a Markdown page is served on our own scheme (`mako-md://local/<path>`), never as a `file:` page.
     - Rust answers each request after resolving the path, including symlinks, and refuses anything outside the file's folder.
     - Only images are served.
     - Files are opened, then checked by the opened file's real path.
     - Scripts are off, with a strict CSP.
     - Files are capped at 4 MiB and images at 32 MiB; a page's images share 64 MiB.
     - A local web page may open a `.md` only in its own folder, by a user's click in its main frame.
     - A lane made from a link is checked again when it opens, within the session.
   - **The reader** (the Human, 2026-12-01): **one reading thread per Markdown view**, so a stalled disk stalls only the page that reads it.
   - **Why:** isolating the cause over detecting it. It needs no number anyone picked, and no timer.
   - **Rejected:** a shared pool with a 5-second stuck rule (a timer, and arbitrary); a queue-length limit (arbitrary); a worker per disk (more code, little gain); cancellable reads (not possible on hung mounts).
   - **Principles:** Trust; no timers; D86 (fix causes).
   - **Known limit:** after a restart, a lane restored from a link opens as a typed address does. This waits on your answer to the restored-pages question.

3. **New principle (closed 2026-12-01), worded for the record:**
   > **A lean core: heavy capabilities are optional parts, fetched the first time you use them.**
   - **Evidence:** D225 narrowed (Pandoc later); D228 changed (W6, below).
   - **Reopen trigger:** an optional part is needed by most users.

## WHAT.md
- **A new section, "The Markdown viewer".** It covers the scheme, the reach rules, the reader per view, the caps, the guard, the look (greys, the system font, a 60-character measure, callout glyphs) and the five ways a file comes:
  - the drop card;
  - the drop card's picker;
  - a typed `file:` address;
  - a link from a local page;
  - opening a link behind.
- **The launcher:** add the drop card ("Drop a file here to open it", outlined during a drag, the file picker on click).
- **Maps:** mark the node "Markdown files; what local file pages may reach" built for the viewer (W4) once you rule W4 earned. The editor (W5) stays intended.
- **Crates table:** add comrak (BSD-2-Clause) and math-core (MIT).

## HOW.md
- **W4's row becomes:**
  > **Earned** (the Human, <date>). Linux: on W2 (`w4/on-w2` c13bd63), cargo test 706/0, Clippy clean, full suite 4152 passed and 16 failed in six scenarios that pass alone twice. Mac: builds, tests and Clippy pass (b9b65a2); Mac steps 222 and 231 pending.
- **Its claim** becomes "GitHub's and comrak's forms (D225 as narrowed)", in place of "Pandoc's dialect with GitHub's additions".
- **Bugs and limits:**
  - On macOS, a script's `a.click()` counts as a user click for local pages opening a `.md`. The folder bound still holds.
  - On Linux, a click inside a local frame is judged by the page's folder.
  - A restored link-made lane isn't re-checked.

## README.md
- **New bullet:**
  > **Read Markdown files.** Drop a `.md` file on the launcher, pick one, or follow a link to one, and Mako shows it as a readable page: tables, footnotes, task lists, callouts and maths. It runs no scripts, and it reads only images from the file's own folder.
- **The status line:** stages count +1 once W4 is earned.

## manual-check.md
- Steps 222–231 are in the branch.
- Rewrite "row" to "lane" in those steps.
- Step 88 (the launcher) is already rewritten.
