# Research

Research notes and spikes behind Mako's decisions. Each note is a snapshot from its date: it reports what was read or measured then, and closes no decision; the decisions themselves are in `docs/WHY.md`, and open questions in `docs/HOW.md`.

## In this folder

| Note | Date | What it covers | Used by |
|---|---|---|---|
| `cef-research.md` | 2026-12-19 | Every Mako feature against CEF's own mechanisms; Alloy or Chrome style; a literate rewrite; a milestone outline (R0–R12); questions Q1–Q10 | the Chromium track's rebuild |
| `servo-research.md` | 2026-12-20 | Servo's state, size measured on a Mac, what's built on it, embedding routes close to Mako's stack, Blitz | D93's reopening (G48) |
| `revenue-research.md` | 2026-12-20 | Search revenue for small browsers, how comparable browsers fund themselves, models for the builder side | G46 (DuckDuckGo), G47 ("Sustainable") |
| `extensions-research.md` | 2026-12-08 | How real programs ship optional parts; the cost of a WebAssembly runtime; which parts can run as WebAssembly | Extensions, X1 and X2 |
| `extensions-spike.md` and `ext-wasm-spike/` | 2026-12-08 | pandoc.wasm in a trusted WebKit page (works) and in Rust runtimes (doesn't); the harness code | Extensions, X1 |
| `cef-probe/` | 2026-11-25 | The M5.5 probe's program and its re-runnable checks, notably the capture of what Chromium contacts on its own (to re-run at every CEF update) and the codec comparison | D187; the P8 ruling |
| `solve-loudly-survey.md` | 2026-12-09 | Where Mako refuses or guesses without saying, ranked, with a fix for each | the solve-loudly survey milestone |

## Elsewhere in the repository

- `tests/measure/polars.sh`, `polars_probe.rs`, `arrow_probe.rs`: the measurement of Polars adding 91.5 MB to Mako's binary (2026-12-01), behind keeping a full SQL engine out of the core.
- `docs/measurements/`: measured results from M4 and M5.
- `docs/archive/`: finished history, never updated. Research there:
  - `project/reviews/cef-probe-report.md`: the M5.5 Chromium probe's report (2026-11-25), the evidence behind D187 (its tools are in `cef-probe/` here);
  - `project/notes/latex-options.md`: showing `.tex` files (2026-12-05);
  - `project/notes/polars-databases.md`: Polars and databases (2026-11-28);
  - `research/G16-shortcuts-study.md` and `research/G27-wry-study.md`: earlier studies.
