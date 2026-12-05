# CEF probe, phase 2: a migration slice (approved by the Human, 2026-11-25 01:05)

**Purpose:** turn "about two to three weeks to rebuild on Chromium" (the Agent's estimate, 2026-11-25) into a measured estimate, by porting a thin real slice of the browser onto CEF on Linux and timing it.

**The slice:** one CEF window (Alloy style, Views) holding the browser's own bar and sidebar pages and one content view per lane, driven by the browser's UI model (`ui.md`) unchanged where possible:
- the sidebar lists the lanes of a `navigator.toml`; selecting a lane (on press, as M6) shows its page; dragging reorders; ✕ closes; New adds a lane;
- the bar shows the shown page's address and takes a typed address;
- one page per lane (no pairs, no terminal, no dialogs, no downloads).

**Measured:**
- hours of work per part (model, sidebar, bar, content views, glue);
- lines carried over unchanged / changed / new, per file, against the oracle (`m6/merge`);
- what in `ui.md` assumed wry or WebKit, if anything;
- how the integration harness could drive it (CDP vs X11): one scenario ported as a sample, with its cost.

**Output:** a section added to the probe report: the slice's numbers, and a migration estimate per part of the browser, with the evidence behind each and its uncertainty stated.

**Where:** the probe's branch (`probe/cef`), throwaway like the probe; `mako-browser` stays empty until the Human's go. Linux only (the Mac half of the probe already answered the packaging questions). About a day.

**Not decided here:** go or no-go; the new repo's form; anything the probe report lists as the Human's decisions.
