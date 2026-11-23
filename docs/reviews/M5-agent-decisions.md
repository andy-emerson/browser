# M5: decisions the Agent made, for the Human to reassess

Each entry: the date, the decision, what it rests on (a principle, two principles weighed, or the Agent's own reasoning), and where it shows. Started 2026-11-22 on the Human's instruction: minor decisions are made by the Agent and logged here; major ones wait for him.

| Date | Decision | Rests on | Where |
|---|---|---|---|
| 2026-11-22 | Drop rule details for rows of three: a full row's middle sends the page to the nearer gap; the place in a row is set by the half of the pill dropped on; a full row can reorder its own pages; the moved page takes the focus; out-of-range places clamped; one of three dividers moves only its two neighbours. | D179's rule and Familiarity (the Agent's reading) | D177/D179 drafts |
| 2026-11-22 | Writer's T0b choices: a drop in a row not on a pill counts pills whose middle is left of the pointer; a gap drop is valid if a neighbouring row is in the item's folder, and a row's grip can drop into a gap; a page moved out to a new row leaves the selection and focus where they were; reordering within a row shows the joining box; both unfocused pages of a row of three are dimmed (until T1 removes dimming); too narrow an area splits equally. | The writer's reasoning, accepted by the Agent | m5/rows |
| 2026-11-22 | The three held-marker checks are recorded as a limit of the test setup (KNOWN outcome), with the marker checked by hand. | The Human's ruling on the Agent's recommendation | rows-drops |
| 2026-11-22 | O7: a failed load's error page goes when the page under it commits; a refused address's stays (Q39). Back on an error page decided at the press. | Follow the engine (WebKit's own page was replaced at commit) | m5/o7-f6 |
| 2026-11-22 | O14 (a hidden page's own commit clears a failed load's error page) and O13 (WebKit blanks restricted ports) recorded, not changed. | The Agent's reasoning: rare, engine behaviour | M5.md |
| 2026-11-22 | T2 (bar layout) given to one writer for tests and code, with an independent reviewer after, instead of a separate test writer. | The Agent's reasoning: a small layout task; the reviewer still checks claim and diff | m5/bar |
| 2026-11-22 | Process slip: the Agent deleted /tmp/mako-it-* while the rows suite was running, which cut that run short; it was rerun. | (A mistake, recorded.) | — |
| 2026-11-22 | `load-failures`' bad-certificate case failed 2 of 3 on m5/rows (WebKit reported g-io-error 19, cancelled) and passed 3 of 3 on the merge with rows: recorded as a flake to watch, not a bug. | The Agent's reasoning from the runs | M5.md (B, flake) |
| 2026-11-22 | Part 2 tasks from T1 on: one writer per task writes the tests first (shown failing) then the code; a separate reviewer reviews the diff; later rounds re-run only the fixes' evidence. | AGENTS.md (writer and reviewer), the Human's evidence ruling; the separate test writer dropped for speed | M5-part2.md |
