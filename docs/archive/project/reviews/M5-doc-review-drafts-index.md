# M5 documentation review: drafts (not applied)

Drafted 2026-11-23 from `m5/merge` at `bdd995f` (read-only; nothing in the repository was edited or committed). Review phase, step 5 of AGENTS.md: one document at a time, in order. Each was checked for Truth, Placement, Shape and Readability, and each draft says how.

**M5 is not marked earned anywhere.** HOW's line reads "pending the Human's ruling".

| Order | Draft | Form |
|---|---|---|
| 1 | `WHAT.md` | Full replacement, with notes per section |
| 2 | `WHY.md` | Precise patch: Principles rows, changed entries in full, new entries D161–D197, proposed principles |
| 3 | `HOW.md` | Full replacement, with notes |
| 4 | `README.md` | Two full replacements: A now, B if M5 is ruled earned |

## 1. WHAT.md

**What changes:**
- Every M5 feature is described as the present design: keys and menus; rows of three and dragging; the active viewer; the bar's order and Home; error pages and the notice icon; find, zoom and printing; the downloads panel; trusted mode's store and history; the kept sign-ins (R1); favicons; settings; our own converter; our own scroll anchoring; Linux dialogs; pastes.
- These false lines are removed:
  - Brave's converter and the MPL;
  - "no channel to the browser" (R3);
  - no menu bar, no shortcuts, no settings;
  - the unpair button;
  - the shield in the field;
  - the list in a taller bar;
  - trusted stores never written;
  - "planned for M5" and "until M5" throughout.
- The intended map gets M5 and M6 nodes. The built map stays M1–M4 (M5 isn't earned), and states M4 earned on macOS.

**Needs the Human's attention:**
1. **The pane drag (D185).** WHAT describes the pointer-event design you ruled at 21:11, but it is on `m5/panedrag3` (`4d3c3a5`), not yet on `m5/merge`. If WHAT is approved before it merges, use this sentence instead: "Dragging in the pane is being rebuilt on the pointer's own events (D185); the rules below are unchanged."
2. **The Linux terminal has no keyboard way out** (stated as a limit, G33). It is your open question from the decision log.
3. **The macOS widget guard isn't built** (stated in WHAT, B73 in HOW). R3's channel exists on Linux only.
4. **The menu pane is renamed the rows pane** throughout. That is the code's name since T2; the decision log called the rename a follow-up.

## 2. WHY.md

**What changes:**
- **The drafts D161–D181 are reused.** They are updated where later work changed them: D161 now says the MPL has gone; D164 covers both systems' caps; D166 and D176 get their as-built details. D166, D167/D168, D173, D161 and D165 close G16, G28, G30, G25 and G29.
- **Tonight's rulings recorded:**
  - **D182:** R1, untrusted sign-ins go as cookies do; it amends D167 and D152.
  - **D183:** R2, opening behind on macOS only after a real press (D96), with the cap of two.
  - **D184:** R3, the content scripts' channel (`makoGuard`, `makoBackground`, isolated worlds only, `no_bridge`), as an exception to D7 and D127, revisited after its test.
  - **D185:** the pane drag on pointer events. The HTML-drag designs are superseded, and D177–D179 are unchanged.
  - **D186:** the refactor opens M6.
  - **D187:** M5.5 approved. D1, D49 and D93 are reopened for study, not changed.
  - **D188:** settings as a page, Keyboard Shortcuts and Clear Browsing Data as panels, the ☰ as our view, and Clear's semantics.
  - **D189:** the find bar's count.
  - **D190:** T9's choices (your Q19, and the Agent's Q39).
- **Found in the review, not in the drafts:**
  - D158 rewritten as our own anchoring (Q1, Q30, Q31); it was still "the engine's scroll anchoring".
  - D114 changed for Linux's own dialogs (Q20).
  - D125 option C.
  - D191, muda trusted (and the trust rule's scope).
  - D192, the launcher's kind (Q3, Q17, Q32).
  - D193, close selects a neighbour (Q27).
  - D194, drops on the bar (Q10, Q13, Q14).
  - D195, a flip ends pages first (Q23, Q33).
  - D196, folders refused on macOS (Q26).
  - D197, later dialogs stay (Q21).
  - "Changed by" lines on D1, D7, D13, D22, D37, D39, D40, D45, D46, D50, D51, D83, D93, D96, D104, D127, D131 and D154.
- **The trust model's paths** (`code/…`) are fixed, and the Level 1 row is updated.
- **The principles table's evidence** gets M5's decisions.

**Needs the Human's attention:**
1. **Entries marked "the Agent's, for the Human to approve":**
   - the as-built parts of D166, D167, D168 (the history file's format, which freezes a format), D170, D171, D174, D176 and D181;
   - D183's cap and fallback;
   - D185's blur rule;
   - D188 and D189;
   - D190's seven details;
   - D193, D195, D196 and D197.
2. **D188's Linux sign-in limit** (B78): option C, following the engine, was chosen. A and B are offered.
3. **D189, the find bar's count:** this is made against Familiarity. The alternative is a script that works out the current match.
4. **Three proposed principles:** the Brave principle, the colour rule (both from the earlier drafts), and the shield's one rule (new, from R1's wording). Close or decline each.
5. **Numbering:** D161–D197 and G31–G33 are provisional.
6. **Not recorded,** and why: listed at the end of the WHY draft (the pane drag's earlier designs, tooling choices, the downloads panel's details, O19). Say if you want any as an entry.

## 3. HOW.md

**What changes:**
- **The milestones.** M4 is earned on macOS. M5 is "built; pending the Human's ruling", with an "M5's review" section that states the evidence by check item. M5.5 is added (approved; G32 gates only its second step). M6 opens with the refactor, and gets G31 (bookmarks) and G33 (the terminal's keyboard way out). M7 and M8 lose what M5 built.
- **The gates.** G16, G28, G30, G25 and G29 are closed.
- **The assumptions** are updated from the Mac sessions.
- **The bug table is redone** (T22's claim): closures with their commits or Mac steps, and M5's finds as B67–B89. These include:
  - **B67–B69:** F11, F12 and O19, fixed in code and unchecked on the Mac;
  - **B70:** the ☰ strip under Xvfb;
  - **B71:** the keys/terminal flake;
  - **B21:** to rule;
  - the content-script channel's revisit (open work, and B75's probe).
- **Latest check results** are replaced with M5's.

**Needs the Human's attention:**
1. **The M5 ruling's evidence is incomplete, as recorded:**
   - no full Linux suite has run after the review's fixes: the last is 3,153 passed, 3 failed, all three fixed since;
   - the review's macOS fixes are unbuilt on the Mac (`bdd995f`'s build fix included);
   - manual-check steps 208–219 haven't run;
   - D185 isn't merged.

   The task said "later runs listed in M5-part2.md", but I found no full run there after 18:40. Its rows are per-task runs.
2. **Items marked [to confirm],** because I found no evidence either way:
   - B9 (whether macOS's failed-load report now reaches the user mark);
   - B24's cause;
   - B38 on the Mac;
   - F15 on the Mac;
   - whether "menu pane" is gone from the prose;
   - the commit of the 3,153 run;
   - the `cargo test` counts at `208a19f`;
   - whether `harness-events` was finished (its open-work line is removed).
3. **Rulings carried over:** M3 and Simplify on macOS; B3 (close as not seen?); B21 (R4); G14 withdrawn; G26 (fold into G31?); G33's gate (M6?); B15–B18; the process lesson; the persistent-store idea.
4. **A process finding** (review step 3): several "done but not planned" items in M5.

## 4. README.md

**What changes:**
- **Version A, now:** it pitches M1–M4 only (the built map), but removes every sentence M5's code has made false: no menu bar, the divider Linux-only, no dimming on macOS, the shield in the field, multi-line pastes refused, logins never survive, "not yet checked on a Mac", and the old paths. It adds the licence.
- **Version B:** if M5 is ruled earned, M5's features in the user's words, with the two limits (no keyboard way out of a terminal on Linux; Mako's ⌘ keys on macOS).

**Needs the Human's attention:**
1. **Which version** to apply, which depends on the M5 ruling.
2. **The acronym (Markdown, Analytics, Kernel, Open web)** isn't explained. Nothing it names is built but the open web, so the built-only rule doesn't allow it yet.

## Sources read

**The documents (on `m5/merge` at `bdd995f`):**
- `docs/WHAT.md`, `docs/WHY.md`, `docs/HOW.md` and `README.md`;
- `docs/plans/M5.md`, `M5-part2.md`, `M5.5-draft.md` and `M5-mac-sessions.md`;
- `docs/reviews/M5-doc-review-drafts-WHY.md`, `M5-agent-decisions.md` and `M5-code-review.md`.

**The review reports:** the four full reports, `m5-review-*.md` in the scratchpad.

**Rulings and records:**
- `/home/claude/m4/rulings.txt`, from 2026-11-22 on;
- `/home/claude/m5/mac-results.md`;
- the full-suite logs `m5-full-1.log` and `m5-full-2.log` in the scratchpad;
- `git log 25a5faf..bdd995f`, and `m5/panedrag3` at `4d3c3a5`.

**The code:**
- `src/ui.md`: the bar, the keys, routes, `PressSeen`, Home, the error page, the outline, history, settings, the popup, find and zoom, and the navigator's versions;
- `src/main.md`: trust, clearing, refused addresses and the block lists;
- `src/wrapper/mod.md`: the saved store, the kept sign-ins, anchoring and the widget guard;
- `src/wrapper/linux.md` and `macos.md`: the relevant sections;
- `assets/chrome/index.html`, `assets/terminal/terminal.html`, `Cargo.toml`, `tests/no_bridge.rs` and `tests/integration/run.py`.
