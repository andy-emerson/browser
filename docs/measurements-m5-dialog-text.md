# M5 measurements: a dialog's words on Linux (the dialog-text cap)

What the Human asked to be measured (2026-11-21): how long a page's dialog
takes to show, by the length and shape of its words, before and after the
fix that breaks long unbroken stretches into lines (`dialog_lines`,
`DIALOG_LINE_MAX` = 100), and so what the total cap (`DIALOG_TEXT_MAX`)
should be.

Two rules for where a line breaks have been measured:

- **The exact-100 rule** (commit 66b5712): every line ends at 100
  characters, but never inside a grapheme cluster (a letter and its
  combining marks, an emoji sequence, a flag): a line that would end
  inside one ends before it instead, so it can be a few characters short
  of 100, and only a cluster longer than a whole line is broken inside.
  Sections 1, 2, 3, 5, 6 and 8 measured this rule; their `complex` rows
  (mixed scripts, emoji and combining marks) measured its breaking before
  clusters. It has been superseded.
- **The committed rule** (commit 6cad217, ruled by the Human on
  2026-11-21): each line ends after the last space or `/` that fits in
  its 100 characters, and only a line with neither ends at exactly 100.
  Sections 4 and 7 measured this rule.

**Ruling (the Human, 2026-11-21):** the cap stays at 2,000 characters, with
this record as its evidence. What the record shows at 2,000 characters,
under the committed rule (section 7, 10 runs per cell):

- **At normal load,** one cell goes over a 16 ms frame: prose (`words`)
  stalled 18.7 ms worst in one run of ten (median 9.4; the other nine at
  10.1 ms or less). In section 4's five-run spot checks, prose stalled
  19.3 ms in one run of five in a pass just after a build, and at most
  11.5 ms in the other two passes. One long word, short lines and mixed
  scripts stayed under 16 ms (worst 13.5, 11.3 and 9.9).
- **With a CPU hog,** every kind stayed under 16 ms (worst 15.3, prose).
- **The prompt's field** stayed under 16 ms for every kind (worst 12.5).
- **After the box is drawn,** two cells had a late gap over 16 ms: prose
  at normal load, 17.4 ms, and one long word in the prompt's field,
  20.1 ms (section 7 says what a late gap is).
- **Re-layout when the box narrows** was measured only under the exact-100
  rule (section 3's W100, 2 shows per kind): at 2,000 characters every
  gap stayed under 16 ms.

Above 2,000, only the exact-100 rule was measured. Under it, 5,000 passed
first showing but failed the prompt's field (22 ms worst), whose text is
never broken under either rule. 3,000 and 4,000 were not measured.
**macOS is not measured yet**; by the Human's ruling the smaller of the
two systems' figures sets the cap.

- **Machine:** the build sandbox: Linux 6.18 x86_64, 2 CPUs, WebKitGTK
  2.52.6, an X server with no window manager; a release build of a
  measuring copy (the product plus timing hooks, `instrument.py`).
- **Stall:** the longest gap in the GTK main loop from the page's call
  until the box is drawn (+20 ms). Under 16 ms is a frame.
- **Kinds of words:** `words` (prose), `long` (one unbroken word),
  `lines` (many short lines), `complex` (mixed scripts and combining
  marks). Total cap off in the measuring copy, so lengths above 2,000 are
  shown whole.
- **Under load:** the same, with a CPU hog busy on one of the two cores.
- **Before the fix:** one 2,000-character unbroken word stalled 456 ms
  median, 559 ms worst. These are 5 runs of the measuring copy of 66b5712
  with nothing broken (`DM_N=0`): `drive.py OUTDIR base long 2000 5 alert`,
  which `run_spot.sh` runs. Re-run on 6cad217's copy, the same command
  gave 427 ms median, 506 ms worst.
- The raw per-run records are not kept in the repository; the scripts in
  `tests/measure/dialog-text/` re-run every table (its `README.md` says
  how).

## 1. First showing: the largest length under 16 ms for every kind (exact-100 rule)

Measured with lines ending at exactly N characters (66b5712's rule,
superseded), for three line lengths N.

| Line length N | normal load | CPU hog |
|---|---:|---:|
| 50 | 1,000 | 1,000 |
| 100 (the length kept; this rule superseded) | 100,000 | 20,000 |
| 200 | 2,000 | 1,000 |

The full tables, for every N, kind and length (median and worst stall in
ms over 5 runs, the late gaps, and the breaking pass's and the view's own
time), are sections 5 and 6.

## 2. The prompt's default text (one-line field, never broken), N = 100 (exact-100 rule's build)

The field is never broken, so the rule doesn't touch what is measured
here; the build measured was 66b5712's. Section 7 re-measures 2,000 on
the committed rule's build, for every kind.

| kind | length | runs | stall median | stall worst | late worst |
|---|---:|---:|---:|---:|---:|
| words | 1,000 | 5 | 6.6 | 7.4 | 3.6 |
| words | 2,000 | 5 | 7.5 | 8.0 | 6.5 |
| words | 5,000 | 5 | 7.9 | 12.4 | 16.4 |
| words | 10,000 | 5 | 11.2 | 20.9 | 8.2 |
| long | 1,000 | 5 | 6.8 | 8.3 | 20.8 |
| long | 2,000 | 5 | 7.1 | 8.1 | 3.2 |
| long | 5,000 | 5 | 9.7 | 11.1 | 7.1 |
| long | 10,000 | 5 | 14.4 | 21.3 | 10.5 |
| complex | 1,000 | 5 | 8.2 | 9.2 | 4.4 |
| complex | 2,000 | 5 | 9.5 | 11.0 | 6.3 |
| complex | 5,000 | 5 | 18.3 | 22.2 | 9.3 |
| complex | 10,000 | 5 | 31.7 | 40.0 | 23.4 |

P100: largest total length with every kind measured having its worst stall under 16 ms at it and every shorter length: 2,000
P100: worst stall at each length, and its kind: 1,000: 9.2 (complex), 2,000: 11.0 (complex), 5,000: 22.2 (complex), 10,000: 40.0 (complex)

## 3. Re-layout when the box narrows (page 300, 200, then 1000 px wide; exact-100 rule)

The window can't be shrunk with no window manager, so the measuring copy
re-fits the box to a page of the given width. Worst main-loop gap after
each re-fit, in ms, over 2 shows; W0 is the measuring copy with nothing
broken (`DM_N=0`: as before the fix), W100 with N = 100. "quiet after" is how long the main loop stayed
busy after the last re-fit.

### W0

| kind | length | shows | box width seen | worst gap, page 300 | page 200 | page 1000 | quiet after (s) |
|---|---:|---:|---|---:|---:|---:|---:|
| words | 2,000 | 2 | [200, 300, 1000] | 8.7 | 6.6 | 8.0 | 1.41 |
| words | 10,000 | 2 | [200, 300, 1000] | 26.9 | 20.0 | 26.3 | 2.77 |
| words | 100,000 | 2 | [200, 300, 1000] | 216.8 | 259.7 | 211.7 | 0.80 |
| words | 1,000,000 | 2 | [200, 300, 1000] | 1.6 s | 1.2 s | 1.2 s | 3.54 |
| long | 2,000 | 2 | [200, 300, 1000] | 43.4 | 48.7 | 42.8 | 0.86 |
| long | 10,000 | 2 | [200, 300, 1000] | 677.6 | 615.5 | 732.7 | 2.08 |
| long | 100,000 | 0 | [] | - | - | - | 0.00 |
| lines | 2,000 | 2 | [200, 300, 1000] | 6.3 | 2.9 | 5.6 | 6.05 |
| lines | 10,000 | 2 | [200, 300, 1000] | 6.4 | 6.1 | 7.1 | 1.50 |
| lines | 100,000 | 2 | [200, 300, 1000] | 11.4 | 4.2 | 5.4 | 3.30 |
| lines | 1,000,000 | 2 | [200, 300, 1000] | 6.5 | 6.5 | 6.6 | 1.40 |
| complex | 2,000 | 2 | [200, 300, 1000] | 12.0 | 11.0 | 15.8 | 0.43 |
| complex | 10,000 | 2 | [200, 300, 1000] | 64.3 | 38.8 | 35.7 | 2.14 |
| complex | 100,000 | 2 | [200, 300, 1000] | 430.3 | 360.9 | 357.4 | 5.01 |
| complex | 1,000,000 | 2 | [200, 300, 1000] | 3.7 s | 3.4 s | 3.6 s | 28.45 |

### W100

| kind | length | shows | box width seen | worst gap, page 300 | page 200 | page 1000 | quiet after (s) |
|---|---:|---:|---|---:|---:|---:|---:|
| words | 2,000 | 2 | [200, 300, 1000] | 6.4 | 5.2 | 6.8 | 1.40 |
| words | 10,000 | 2 | [200, 300, 1000] | 6.3 | 7.4 | 6.9 | 0.77 |
| words | 100,000 | 2 | [200, 300, 1000] | 9.2 | 10.5 | 8.1 | 10.00 |
| words | 1,000,000 | 2 | [200, 300, 1000] | 18.0 | 54.1 | 94.7 | 76.22 |
| long | 2,000 | 2 | [200, 300, 1000] | 10.9 | 13.6 | 12.9 | 0.12 |
| long | 10,000 | 2 | [200, 300, 1000] | 50.0 | 19.3 | 9.2 | 3.56 |
| long | 100,000 | 2 | [200, 300, 1000] | 18.0 | 24.4 | 18.7 | 30.01 |
| long | 1,000,000 | 2 | [200, 300, 1000] | 61.1 | 36.6 | 131.5 | 257.85 |
| lines | 2,000 | 2 | [200, 300, 1000] | 5.4 | 2.7 | 4.8 | 0.02 |
| lines | 10,000 | 2 | [200, 300, 1000] | 5.3 | 3.0 | 5.6 | 1.81 |
| lines | 100,000 | 2 | [200, 300, 1000] | 5.7 | 6.8 | 5.7 | 1.59 |
| lines | 1,000,000 | 2 | [200, 300, 1000] | 6.9 | 4.8 | 6.4 | 1.13 |
| complex | 2,000 | 2 | [200, 300, 1000] | 6.4 | 5.6 | 6.8 | 0.93 |
| complex | 10,000 | 2 | [200, 300, 1000] | 6.0 | 20.3 | 25.1 | 0.47 |
| complex | 100,000 | 2 | [200, 300, 1000] | 6.1 | 6.4 | 7.6 | 3.33 |
| complex | 1,000,000 | 2 | [200, 300, 1000] | 20.0 | 13.5 | 14.9 | 15.55 |

## 4. How the fix looks

`measurements-m5-dialog-text/before.png`, `after.png` and
`after-spaces.png`: an 822-character address in an alert (no line
breaks of its own), before the fix, with breaks at exactly 100
characters (66b5712), and with the rule now ruled and built.

- **Before:** the view's own wrapping, 20 lines, breaking after `/` and
  `-` and inside the query's long runs.
- **At exactly 100 characters:** 26 lines; words are split at each
  forced break (`add` / `ress`, `segmen` / `t10`), leaving short lines.
- **Ruled and built (the Human, 2026-11-21): each line ends after the
  last space or `/` that fits on it, and only a line with neither ends
  at exactly 100 characters, on a code point** (as Chromium's
  `ElideRectangleString` does on Linux); grapheme clusters are no longer
  kept whole, and `icu_properties` is no longer a direct dependency.
  `after-spaces.png`: 21 lines. Every line of the path ends after a
  `/`, and none of our breaks splits a segment, so it reads as before
  (the view's own wrapping still breaks inside segments, after a `-`,
  as it did before). One of our lines, in the query, has no space or
  `/` in the line's 100 characters, so it ends at exactly 100, inside a
  word (`&ses` / `sion=`). The view's own wrapping then breaks the next
  line inside `front`, where Pango draws a hyphen. `shoot.sh` takes
  these screenshots (a fresh run on 6cad217's build was identical to
  `after-spaces.png`, pixel for pixel).
- **Its cost, re-run on the new rule** (three passes of 5 runs each on
  the measuring copy of 6cad217's rule, N = 100, median / worst ms;
  `run_spot.sh` runs S100, then T100 once the load average is under
  0.6):

  | pass | load | one 2,000-character word | 2,000 characters of prose |
  |---|---|---:|---:|
  | S100 | 2.0, just after a build | 7.5 / 9.8 | 11.6 / 19.3 |
  | T100 | 0.6 | 9.1 / 14.8 | 7.6 / 10.3 |
  | S100 again (`run_spot.sh`) | 0.7 | 7.2 / 7.8 | 7.7 / 11.5 |

  The first pass's prose runs were 7.5, 7.4, 11.7, 19.3 and 11.6 ms.
  With breaks at exactly 100 characters (section 5's N100) the two were
  8.1 / 12.5 and 11.2 / 12.8. Section 7 has 10 runs of every kind.

## 5. First showing, normal load (labels N50, N100, N200; exact-100 rule)


### N50

| kind | length | runs | stall median | stall worst | late worst | dialog_lines worst | set_text worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| words | 1,000 | 5 | 7.9 | 9.7 | 4.0 | 0.0 | 0.1 |
| words | 2,000 | 5 | 9.4 | 12.4 | 12.1 | 0.1 | 0.0 |
| words | 5,000 | 5 | 7.8 | 9.6 | 4.1 | 0.2 | 0.1 |
| words | 10,000 | 5 | 6.1 | 7.8 | 8.3 | 0.4 | 0.4 |
| words | 20,000 | 5 | 7.1 | 7.3 | 5.7 | 0.7 | 0.3 |
| words | 50,000 | 5 | 7.6 | 8.1 | 8.1 | 1.4 | 0.6 |
| words | 100,000 | 5 | 9.8 | 11.7 | 8.4 | 3.8 | 1.5 |
| words | 200,000 | 5 | 12.5 | 16.2 | 9.5 | 7.2 | 2.8 |
| words | 500,000 | 5 | 25.8 | 32.3 | 8.5 | 17.8 | 7.1 |
| words | 1,000,000 | 5 | 46.8 | 49.5 | 10.2 | 28.5 | 12.2 |
| words | 10,000,000 | 5 | 465.3 | 482.6 | 26.8 | 291.7 | 140.9 |
| long | 1,000 | 5 | 11.5 | 13.5 | 4.8 | 0.0 | 0.0 |
| long | 2,000 | 5 | 10.8 | 12.7 | 14.0 | 0.1 | 0.3 |
| long | 5,000 | 5 | 7.1 | 10.0 | 17.8 | 0.2 | 0.1 |
| long | 10,000 | 5 | 10.1 | 11.1 | 10.7 | 0.4 | 0.2 |
| long | 20,000 | 5 | 9.7 | 10.3 | 11.5 | 0.7 | 0.3 |
| long | 50,000 | 5 | 9.0 | 10.4 | 12.6 | 1.8 | 0.8 |
| long | 100,000 | 5 | 7.7 | 13.9 | 15.4 | 5.3 | 2.2 |
| long | 200,000 | 5 | 12.5 | 16.0 | 14.1 | 6.9 | 2.7 |
| long | 500,000 | 5 | 25.7 | 30.0 | 20.5 | 15.5 | 7.5 |
| long | 1,000,000 | 5 | 41.9 | 55.1 | 30.8 | 31.6 | 13.8 |
| long | 10,000,000 | 5 | 482.3 | 496.6 | 29.7 | 288.9 | 142.9 |
| lines | 1,000 | 5 | 7.8 | 8.7 | 18.2 | 0.0 | 0.0 |
| lines | 2,000 | 5 | 8.2 | 21.0 | 5.6 | 0.1 | 0.1 |
| lines | 5,000 | 5 | 7.2 | 8.8 | 27.6 | 0.2 | 0.1 |
| lines | 10,000 | 5 | 6.7 | 8.2 | 4.3 | 0.3 | 0.3 |
| lines | 20,000 | 5 | 7.0 | 7.2 | 15.5 | 0.6 | 0.3 |
| lines | 50,000 | 5 | 6.3 | 7.2 | 17.5 | 1.7 | 0.6 |
| lines | 100,000 | 5 | 9.3 | 10.3 | 4.0 | 3.5 | 1.9 |
| lines | 200,000 | 5 | 16.1 | 31.7 | 3.9 | 7.0 | 3.8 |
| lines | 500,000 | 5 | 26.2 | 40.2 | 19.6 | 16.8 | 12.5 |
| lines | 1,000,000 | 5 | 50.4 | 67.7 | 5.6 | 34.8 | 19.6 |
| lines | 10,000,000 | 5 | 521.6 | 557.8 | 20.8 | 294.7 | 186.5 |
| complex | 1,000 | 5 | 8.6 | 11.7 | 4.8 | 0.0 | 0.0 |
| complex | 2,000 | 5 | 8.6 | 12.1 | 4.1 | 0.1 | 0.1 |
| complex | 5,000 | 5 | 7.0 | 8.5 | 8.6 | 0.3 | 0.1 |
| complex | 10,000 | 5 | 7.5 | 9.3 | 13.8 | 0.4 | 0.3 |
| complex | 20,000 | 5 | 7.0 | 8.2 | 5.1 | 0.8 | 0.4 |
| complex | 50,000 | 5 | 7.1 | 8.2 | 5.8 | 2.2 | 1.0 |
| complex | 100,000 | 5 | 10.0 | 11.4 | 8.9 | 4.8 | 2.2 |
| complex | 200,000 | 5 | 15.6 | 18.5 | 8.1 | 9.4 | 4.6 |
| complex | 500,000 | 5 | 33.8 | 35.9 | 11.6 | 18.9 | 10.0 |
| complex | 1,000,000 | 5 | 59.8 | 62.0 | 20.5 | 31.9 | 18.1 |
| complex | 10,000,000 | 5 | 608.5 | 659.0 | 26.8 | 348.1 | 209.1 |

N50: largest total length with every kind's worst stall under 16 ms at it and every shorter length: 1,000
N50: worst stall at each length, and its kind: 1,000: 13.5 (long), 2,000: 21.0 (lines), 5,000: 10.0 (long), 10,000: 11.1 (long), 20,000: 10.3 (long), 50,000: 10.4 (long), 100,000: 13.9 (long), 200,000: 31.7 (lines), 500,000: 40.2 (lines), 1,000,000: 67.7 (lines), 10,000,000: 659.0 (complex)

### N100

| kind | length | runs | stall median | stall worst | late worst | dialog_lines worst | set_text worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| words | 1,000 | 5 | 7.7 | 9.6 | 5.5 | 0.0 | 0.0 |
| words | 2,000 | 5 | 11.2 | 12.8 | 3.5 | 0.1 | 0.1 |
| words | 5,000 | 5 | 7.8 | 9.8 | 5.3 | 0.2 | 0.1 |
| words | 10,000 | 5 | 6.8 | 8.3 | 6.1 | 0.5 | 0.1 |
| words | 20,000 | 5 | 6.9 | 7.5 | 5.6 | 0.5 | 0.3 |
| words | 50,000 | 5 | 6.7 | 9.1 | 6.2 | 2.0 | 0.7 |
| words | 100,000 | 5 | 9.5 | 11.4 | 6.4 | 3.7 | 1.2 |
| words | 200,000 | 5 | 13.7 | 24.2 | 6.4 | 7.0 | 2.6 |
| words | 500,000 | 5 | 24.6 | 28.3 | 14.8 | 16.5 | 5.4 |
| words | 1,000,000 | 5 | 44.5 | 54.0 | 7.3 | 32.7 | 11.1 |
| words | 10,000,000 | 5 | 424.6 | 469.8 | 12.1 | 312.3 | 118.3 |
| long | 1,000 | 5 | 7.7 | 12.2 | 4.1 | 0.0 | 0.0 |
| long | 2,000 | 5 | 8.1 | 12.5 | 6.4 | 0.1 | 0.0 |
| long | 5,000 | 5 | 12.2 | 14.5 | 7.8 | 0.2 | 0.1 |
| long | 10,000 | 5 | 9.8 | 15.9 | 16.0 | 0.5 | 0.1 |
| long | 20,000 | 5 | 9.7 | 13.2 | 11.0 | 0.7 | 0.3 |
| long | 50,000 | 5 | 9.6 | 12.6 | 15.0 | 1.7 | 0.8 |
| long | 100,000 | 5 | 9.7 | 14.3 | 16.9 | 3.5 | 1.3 |
| long | 200,000 | 5 | 13.6 | 17.2 | 34.3 | 7.0 | 2.5 |
| long | 500,000 | 5 | 26.2 | 34.8 | 23.6 | 18.5 | 6.0 |
| long | 1,000,000 | 5 | 55.4 | 59.5 | 23.6 | 34.9 | 11.9 |
| long | 10,000,000 | 5 | 451.4 | 457.5 | 44.8 | 289.7 | 129.9 |
| lines | 1,000 | 5 | 7.5 | 8.4 | 9.4 | 0.3 | 0.0 |
| lines | 2,000 | 5 | 7.2 | 12.3 | 11.1 | 0.1 | 0.1 |
| lines | 5,000 | 5 | 7.4 | 9.2 | 43.0 | 0.2 | 0.1 |
| lines | 10,000 | 5 | 7.7 | 8.8 | 5.9 | 0.4 | 0.2 |
| lines | 20,000 | 5 | 6.6 | 7.5 | 5.8 | 0.8 | 0.4 |
| lines | 50,000 | 5 | 7.3 | 8.1 | 8.7 | 2.1 | 0.9 |
| lines | 100,000 | 5 | 9.1 | 10.3 | 3.9 | 3.6 | 1.9 |
| lines | 200,000 | 5 | 12.3 | 12.7 | 5.4 | 5.4 | 2.9 |
| lines | 500,000 | 5 | 28.8 | 34.1 | 12.5 | 17.2 | 8.8 |
| lines | 1,000,000 | 5 | 51.5 | 76.6 | 6.5 | 44.5 | 19.5 |
| lines | 10,000,000 | 5 | 523.9 | 537.5 | 4.6 | 278.1 | 189.6 |
| complex | 1,000 | 5 | 8.5 | 10.7 | 4.0 | 0.1 | 0.0 |
| complex | 2,000 | 5 | 7.3 | 9.8 | 10.1 | 0.1 | 0.1 |
| complex | 5,000 | 5 | 8.0 | 10.0 | 5.9 | 0.3 | 0.1 |
| complex | 10,000 | 5 | 7.1 | 8.1 | 9.8 | 0.4 | 0.3 |
| complex | 20,000 | 5 | 7.4 | 7.9 | 6.4 | 1.2 | 0.4 |
| complex | 50,000 | 5 | 7.3 | 8.0 | 5.0 | 1.6 | 0.9 |
| complex | 100,000 | 5 | 10.0 | 12.9 | 6.3 | 4.9 | 1.9 |
| complex | 200,000 | 5 | 14.4 | 16.0 | 8.8 | 7.9 | 3.3 |
| complex | 500,000 | 5 | 41.1 | 42.2 | 10.2 | 24.5 | 9.3 |
| complex | 1,000,000 | 5 | 57.5 | 78.4 | 21.6 | 48.0 | 18.1 |
| complex | 10,000,000 | 5 | 716.4 | 730.4 | 25.7 | 426.5 | 184.1 |

N100: largest total length with every kind's worst stall under 16 ms at it and every shorter length: 100,000
N100: worst stall at each length, and its kind: 1,000: 12.2 (long), 2,000: 12.8 (words), 5,000: 14.5 (long), 10,000: 15.9 (long), 20,000: 13.2 (long), 50,000: 12.6 (long), 100,000: 14.3 (long), 200,000: 24.2 (words), 500,000: 42.2 (complex), 1,000,000: 78.4 (complex), 10,000,000: 730.4 (complex)

### N200

| kind | length | runs | stall median | stall worst | late worst | dialog_lines worst | set_text worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| words | 1,000 | 5 | 9.1 | 9.9 | 3.7 | 0.0 | 0.0 |
| words | 2,000 | 5 | 9.5 | 14.6 | 3.1 | 0.1 | 0.1 |
| words | 5,000 | 5 | 7.9 | 10.5 | 8.7 | 0.2 | 0.1 |
| words | 10,000 | 5 | 7.0 | 7.6 | 5.6 | 0.3 | 0.1 |
| words | 20,000 | 5 | 8.1 | 9.3 | 8.9 | 0.7 | 0.3 |
| words | 50,000 | 5 | 7.7 | 8.9 | 6.1 | 1.9 | 0.6 |
| words | 100,000 | 5 | 8.4 | 9.7 | 9.7 | 2.8 | 0.9 |
| words | 200,000 | 5 | 15.5 | 23.8 | 28.8 | 7.3 | 2.9 |
| words | 500,000 | 5 | 24.7 | 26.0 | 10.8 | 14.4 | 4.8 |
| words | 1,000,000 | 5 | 41.8 | 57.4 | 6.4 | 34.7 | 10.9 |
| words | 10,000,000 | 5 | 428.1 | 475.1 | 23.7 | 310.6 | 108.5 |
| long | 1,000 | 5 | 9.3 | 13.5 | 6.2 | 0.0 | 0.0 |
| long | 2,000 | 5 | 8.5 | 13.4 | 11.7 | 0.1 | 0.0 |
| long | 5,000 | 5 | 10.7 | 15.0 | 10.6 | 0.2 | 0.1 |
| long | 10,000 | 5 | 11.6 | 14.0 | 9.9 | 0.3 | 0.1 |
| long | 20,000 | 5 | 11.7 | 13.6 | 11.8 | 0.6 | 0.2 |
| long | 50,000 | 5 | 16.6 | 17.8 | 19.2 | 2.2 | 0.6 |
| long | 100,000 | 5 | 13.2 | 16.8 | 20.7 | 3.4 | 1.1 |
| long | 200,000 | 5 | 17.2 | 24.4 | 22.6 | 7.3 | 2.2 |
| long | 500,000 | 5 | 29.7 | 38.9 | 21.2 | 18.4 | 5.3 |
| long | 1,000,000 | 5 | 48.7 | 64.2 | 22.5 | 38.9 | 9.9 |
| long | 10,000,000 | 5 | 413.5 | 498.2 | 68.9 | 306.4 | 108.5 |
| lines | 1,000 | 5 | 9.1 | 11.0 | 3.3 | 0.0 | 0.0 |
| lines | 2,000 | 5 | 7.1 | 8.3 | 2.1 | 0.1 | 0.0 |
| lines | 5,000 | 5 | 7.3 | 8.7 | 3.3 | 0.2 | 0.1 |
| lines | 10,000 | 5 | 7.0 | 14.7 | 5.4 | 0.4 | 0.3 |
| lines | 20,000 | 5 | 6.4 | 7.7 | 4.1 | 0.8 | 0.4 |
| lines | 50,000 | 5 | 6.7 | 8.1 | 11.2 | 1.3 | 0.7 |
| lines | 100,000 | 5 | 7.3 | 10.1 | 6.9 | 3.5 | 1.8 |
| lines | 200,000 | 5 | 10.9 | 15.6 | 4.6 | 7.1 | 3.0 |
| lines | 500,000 | 5 | 26.4 | 38.9 | 7.3 | 17.9 | 10.2 |
| lines | 1,000,000 | 5 | 49.2 | 69.0 | 6.4 | 37.5 | 18.7 |
| lines | 10,000,000 | 5 | 509.4 | 635.9 | 5.5 | 317.5 | 264.6 |
| complex | 1,000 | 5 | 11.1 | 11.7 | 4.3 | 0.0 | 0.0 |
| complex | 2,000 | 5 | 8.6 | 9.3 | 6.3 | 0.1 | 0.0 |
| complex | 5,000 | 5 | 8.8 | 18.6 | 16.3 | 0.5 | 0.1 |
| complex | 10,000 | 5 | 7.0 | 9.1 | 5.2 | 0.5 | 0.2 |
| complex | 20,000 | 5 | 7.6 | 7.8 | 11.5 | 0.8 | 0.3 |
| complex | 50,000 | 5 | 7.6 | 9.4 | 5.3 | 1.9 | 0.8 |
| complex | 100,000 | 5 | 9.2 | 11.3 | 7.8 | 4.5 | 1.6 |
| complex | 200,000 | 5 | 14.0 | 17.7 | 12.7 | 9.3 | 3.0 |
| complex | 500,000 | 5 | 32.1 | 33.2 | 9.2 | 16.8 | 7.8 |
| complex | 1,000,000 | 5 | 56.9 | 61.3 | 15.0 | 32.7 | 16.4 |
| complex | 10,000,000 | 5 | 572.5 | 607.8 | 19.7 | 326.2 | 167.9 |

N200: largest total length with every kind's worst stall under 16 ms at it and every shorter length: 2,000
N200: worst stall at each length, and its kind: 1,000: 13.5 (long), 2,000: 14.6 (words), 5,000: 18.6 (complex), 10,000: 14.7 (lines), 20,000: 13.6 (long), 50,000: 17.8 (long), 100,000: 16.8 (long), 200,000: 24.4 (long), 500,000: 38.9 (lines), 1,000,000: 69.0 (lines), 10,000,000: 635.9 (lines)

## 6. First showing, with the CPU hog (labels H50, H100, H200; exact-100 rule)


### H50

| kind | length | runs | stall median | stall worst | late worst | dialog_lines worst | set_text worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| words | 1,000 | 5 | 8.0 | 10.5 | 4.0 | 0.1 | 0.0 |
| words | 2,000 | 5 | 10.4 | 16.1 | 5.4 | 0.1 | 0.0 |
| words | 5,000 | 5 | 8.3 | 10.6 | 4.9 | 0.5 | 0.2 |
| words | 10,000 | 5 | 7.4 | 14.4 | 6.6 | 0.5 | 0.2 |
| words | 20,000 | 5 | 7.6 | 8.5 | 7.3 | 1.0 | 0.3 |
| words | 50,000 | 5 | 8.0 | 9.1 | 6.2 | 2.0 | 0.7 |
| words | 100,000 | 5 | 9.1 | 10.2 | 7.1 | 3.6 | 1.6 |
| words | 200,000 | 5 | 15.5 | 16.4 | 10.0 | 8.7 | 2.7 |
| words | 500,000 | 5 | 25.0 | 31.1 | 12.7 | 19.1 | 6.3 |
| words | 1,000,000 | 5 | 46.8 | 49.1 | 10.8 | 27.6 | 14.2 |
| words | 10,000,000 | 5 | 413.9 | 484.3 | 50.3 | 289.8 | 130.5 |
| long | 1,000 | 5 | 9.2 | 12.5 | 21.5 | 0.0 | 0.0 |
| long | 2,000 | 5 | 8.5 | 11.7 | 12.2 | 0.1 | 0.1 |
| long | 5,000 | 5 | 7.1 | 10.2 | 17.8 | 0.2 | 0.1 |
| long | 10,000 | 5 | 5.9 | 7.1 | 47.4 | 0.4 | 0.1 |
| long | 20,000 | 5 | 9.8 | 10.5 | 15.4 | 0.7 | 0.3 |
| long | 50,000 | 5 | 10.5 | 12.2 | 13.0 | 2.6 | 0.9 |
| long | 100,000 | 5 | 10.1 | 12.8 | 20.4 | 3.9 | 1.5 |
| long | 200,000 | 5 | 17.2 | 18.5 | 35.6 | 7.9 | 2.8 |
| long | 500,000 | 5 | 24.9 | 33.7 | 22.2 | 18.3 | 7.5 |
| long | 1,000,000 | 5 | 48.7 | 61.9 | 14.9 | 37.7 | 14.1 |
| long | 10,000,000 | 5 | 465.4 | 572.3 | 28.9 | 348.6 | 140.2 |
| lines | 1,000 | 5 | 7.9 | 12.1 | 20.5 | 0.0 | 0.1 |
| lines | 2,000 | 5 | 8.6 | 10.1 | 20.9 | 0.1 | 0.1 |
| lines | 5,000 | 5 | 7.2 | 9.6 | 4.7 | 0.2 | 0.1 |
| lines | 10,000 | 5 | 7.2 | 8.3 | 4.0 | 0.3 | 0.3 |
| lines | 20,000 | 5 | 6.4 | 7.5 | 10.9 | 0.6 | 0.3 |
| lines | 50,000 | 5 | 7.1 | 7.7 | 7.0 | 1.4 | 0.9 |
| lines | 100,000 | 5 | 9.4 | 10.2 | 14.1 | 4.2 | 1.9 |
| lines | 200,000 | 5 | 17.9 | 20.1 | 5.1 | 13.1 | 4.3 |
| lines | 500,000 | 5 | 26.8 | 33.6 | 5.7 | 16.6 | 8.7 |
| lines | 1,000,000 | 5 | 49.5 | 53.3 | 7.1 | 28.5 | 15.1 |
| lines | 10,000,000 | 5 | 508.0 | 540.2 | 6.8 | 287.3 | 213.8 |
| complex | 1,000 | 5 | 10.1 | 14.3 | 15.4 | 0.1 | 0.0 |
| complex | 2,000 | 5 | 8.5 | 11.3 | 4.4 | 0.1 | 0.1 |
| complex | 5,000 | 5 | 11.6 | 15.2 | 10.2 | 0.3 | 0.1 |
| complex | 10,000 | 5 | 7.2 | 9.0 | 8.6 | 0.6 | 0.3 |
| complex | 20,000 | 5 | 8.1 | 8.5 | 14.6 | 1.0 | 0.5 |
| complex | 50,000 | 5 | 8.1 | 8.6 | 6.4 | 2.4 | 1.1 |
| complex | 100,000 | 5 | 9.4 | 10.9 | 9.1 | 4.5 | 1.8 |
| complex | 200,000 | 5 | 14.7 | 22.0 | 26.8 | 12.1 | 4.1 |
| complex | 500,000 | 5 | 33.0 | 50.2 | 14.7 | 26.7 | 11.0 |
| complex | 1,000,000 | 5 | 62.8 | 81.5 | 9.0 | 47.2 | 20.9 |
| complex | 10,000,000 | 5 | 720.4 | 783.2 | 57.2 | 437.4 | 233.8 |

H50: largest total length with every kind's worst stall under 16 ms at it and every shorter length: 1,000
H50: worst stall at each length, and its kind: 1,000: 14.3 (complex), 2,000: 16.1 (words), 5,000: 15.2 (complex), 10,000: 14.4 (words), 20,000: 10.5 (long), 50,000: 12.2 (long), 100,000: 12.8 (long), 200,000: 22.0 (complex), 500,000: 50.2 (complex), 1,000,000: 81.5 (complex), 10,000,000: 783.2 (complex)

### H100

| kind | length | runs | stall median | stall worst | late worst | dialog_lines worst | set_text worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| words | 1,000 | 5 | 8.3 | 9.2 | 15.3 | 0.1 | 0.0 |
| words | 2,000 | 5 | 9.1 | 11.6 | 4.0 | 0.1 | 0.0 |
| words | 5,000 | 5 | 7.9 | 8.4 | 5.5 | 0.2 | 0.1 |
| words | 10,000 | 5 | 6.9 | 7.9 | 20.1 | 0.3 | 0.1 |
| words | 20,000 | 5 | 6.4 | 8.2 | 5.8 | 0.8 | 0.3 |
| words | 50,000 | 5 | 6.6 | 8.4 | 6.1 | 1.8 | 0.7 |
| words | 100,000 | 5 | 7.9 | 10.5 | 6.1 | 3.6 | 1.2 |
| words | 200,000 | 5 | 11.8 | 15.6 | 6.2 | 6.5 | 2.7 |
| words | 500,000 | 5 | 24.1 | 25.0 | 8.2 | 13.8 | 5.2 |
| words | 1,000,000 | 5 | 48.3 | 56.6 | 7.5 | 34.3 | 11.7 |
| words | 10,000,000 | 5 | 426.6 | 450.6 | 24.2 | 273.8 | 129.3 |
| long | 1,000 | 5 | 8.5 | 14.1 | 6.3 | 0.2 | 0.0 |
| long | 2,000 | 5 | 7.8 | 11.5 | 15.9 | 0.1 | 0.0 |
| long | 5,000 | 5 | 10.1 | 13.7 | 9.5 | 0.2 | 0.1 |
| long | 10,000 | 5 | 15.2 | 15.8 | 15.7 | 0.4 | 0.2 |
| long | 20,000 | 5 | 10.6 | 13.3 | 13.7 | 0.9 | 0.4 |
| long | 50,000 | 5 | 13.3 | 18.5 | 17.5 | 1.8 | 0.7 |
| long | 100,000 | 5 | 11.8 | 16.0 | 31.4 | 3.8 | 1.3 |
| long | 200,000 | 5 | 13.1 | 17.8 | 33.9 | 7.3 | 2.5 |
| long | 500,000 | 5 | 32.1 | 39.1 | 20.3 | 20.2 | 7.0 |
| long | 1,000,000 | 5 | 46.7 | 63.9 | 19.7 | 42.7 | 11.8 |
| long | 10,000,000 | 5 | 403.7 | 436.7 | 35.8 | 270.5 | 119.3 |
| lines | 1,000 | 5 | 6.7 | 8.1 | 5.5 | 0.0 | 0.0 |
| lines | 2,000 | 5 | 7.7 | 11.4 | 5.4 | 0.1 | 0.1 |
| lines | 5,000 | 5 | 7.9 | 8.0 | 5.3 | 0.2 | 0.1 |
| lines | 10,000 | 5 | 7.4 | 11.5 | 7.4 | 0.4 | 0.3 |
| lines | 20,000 | 5 | 7.5 | 10.9 | 5.9 | 0.8 | 0.4 |
| lines | 50,000 | 5 | 7.7 | 8.5 | 4.2 | 1.8 | 1.4 |
| lines | 100,000 | 5 | 7.5 | 10.9 | 4.1 | 3.6 | 1.8 |
| lines | 200,000 | 5 | 15.6 | 16.1 | 28.1 | 7.4 | 3.6 |
| lines | 500,000 | 5 | 29.1 | 38.9 | 7.5 | 20.4 | 9.4 |
| lines | 1,000,000 | 5 | 53.5 | 65.8 | 14.5 | 34.8 | 17.8 |
| lines | 10,000,000 | 5 | 519.1 | 542.1 | 9.3 | 267.6 | 189.5 |
| complex | 1,000 | 5 | 12.6 | 13.4 | 5.9 | 0.1 | 0.0 |
| complex | 2,000 | 5 | 8.1 | 14.3 | 4.5 | 0.1 | 0.1 |
| complex | 5,000 | 5 | 8.3 | 11.1 | 7.7 | 0.3 | 0.1 |
| complex | 10,000 | 5 | 6.8 | 8.0 | 8.5 | 0.5 | 0.3 |
| complex | 20,000 | 5 | 8.6 | 14.1 | 8.3 | 1.0 | 0.4 |
| complex | 50,000 | 5 | 6.7 | 8.5 | 6.3 | 2.6 | 1.0 |
| complex | 100,000 | 5 | 11.1 | 15.4 | 9.2 | 9.2 | 2.1 |
| complex | 200,000 | 5 | 16.6 | 22.3 | 7.7 | 10.6 | 3.8 |
| complex | 500,000 | 5 | 31.9 | 36.3 | 7.2 | 20.7 | 8.9 |
| complex | 1,000,000 | 5 | 59.6 | 74.0 | 13.4 | 41.0 | 18.1 |
| complex | 10,000,000 | 5 | 628.7 | 742.4 | 23.1 | 439.8 | 189.2 |

H100: largest total length with every kind's worst stall under 16 ms at it and every shorter length: 20,000
H100: worst stall at each length, and its kind: 1,000: 14.1 (long), 2,000: 14.3 (complex), 5,000: 13.7 (long), 10,000: 15.8 (long), 20,000: 14.1 (complex), 50,000: 18.5 (long), 100,000: 16.0 (long), 200,000: 22.3 (complex), 500,000: 39.1 (long), 1,000,000: 74.0 (complex), 10,000,000: 742.4 (complex)

### H200

| kind | length | runs | stall median | stall worst | late worst | dialog_lines worst | set_text worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| words | 1,000 | 5 | 6.6 | 9.3 | 3.4 | 0.0 | 0.1 |
| words | 2,000 | 5 | 7.8 | 9.9 | 3.7 | 0.1 | 0.0 |
| words | 5,000 | 5 | 8.0 | 12.0 | 6.8 | 0.2 | 0.2 |
| words | 10,000 | 5 | 7.7 | 8.8 | 5.4 | 0.3 | 0.2 |
| words | 20,000 | 5 | 6.4 | 8.0 | 5.9 | 0.8 | 0.2 |
| words | 50,000 | 5 | 8.9 | 14.5 | 8.4 | 1.9 | 0.6 |
| words | 100,000 | 5 | 10.7 | 11.1 | 6.2 | 3.4 | 1.5 |
| words | 200,000 | 5 | 13.1 | 16.0 | 11.7 | 7.0 | 2.1 |
| words | 500,000 | 5 | 24.0 | 35.6 | 18.8 | 19.3 | 5.8 |
| words | 1,000,000 | 5 | 56.2 | 64.2 | 10.8 | 38.9 | 12.1 |
| words | 10,000,000 | 5 | 445.8 | 476.0 | 14.8 | 315.1 | 109.9 |
| long | 1,000 | 5 | 11.7 | 13.6 | 7.8 | 0.0 | 0.0 |
| long | 2,000 | 5 | 10.8 | 19.5 | 11.0 | 0.1 | 0.0 |
| long | 5,000 | 5 | 16.5 | 20.2 | 11.6 | 0.2 | 0.1 |
| long | 10,000 | 5 | 14.3 | 18.7 | 18.9 | 0.5 | 0.1 |
| long | 20,000 | 5 | 16.5 | 17.7 | 23.0 | 0.7 | 0.3 |
| long | 50,000 | 5 | 14.0 | 15.6 | 25.1 | 1.7 | 0.6 |
| long | 100,000 | 5 | 17.6 | 19.4 | 22.2 | 4.1 | 1.1 |
| long | 200,000 | 5 | 17.0 | 20.5 | 37.4 | 6.7 | 2.0 |
| long | 500,000 | 5 | 26.6 | 36.2 | 29.3 | 17.9 | 5.3 |
| long | 1,000,000 | 5 | 57.2 | 65.1 | 42.1 | 36.0 | 12.1 |
| long | 10,000,000 | 5 | 451.5 | 480.5 | 46.4 | 311.0 | 111.6 |
| lines | 1,000 | 5 | 7.8 | 9.3 | 5.0 | 0.1 | 0.1 |
| lines | 2,000 | 5 | 8.1 | 12.6 | 8.2 | 0.1 | 0.1 |
| lines | 5,000 | 5 | 7.8 | 9.7 | 4.2 | 0.2 | 0.1 |
| lines | 10,000 | 5 | 7.1 | 8.2 | 4.3 | 0.4 | 0.2 |
| lines | 20,000 | 5 | 7.0 | 7.7 | 6.2 | 0.8 | 0.4 |
| lines | 50,000 | 5 | 8.3 | 11.1 | 4.3 | 2.1 | 1.0 |
| lines | 100,000 | 5 | 8.2 | 10.6 | 3.6 | 3.7 | 1.8 |
| lines | 200,000 | 5 | 12.2 | 16.1 | 9.2 | 7.3 | 3.8 |
| lines | 500,000 | 5 | 27.4 | 38.9 | 4.1 | 18.4 | 10.3 |
| lines | 1,000,000 | 5 | 64.7 | 78.7 | 11.0 | 41.7 | 23.0 |
| lines | 10,000,000 | 5 | 563.6 | 612.3 | 10.0 | 345.5 | 225.6 |
| complex | 1,000 | 5 | 8.6 | 10.3 | 2.7 | 0.0 | 0.0 |
| complex | 2,000 | 5 | 8.8 | 11.9 | 4.5 | 0.1 | 0.1 |
| complex | 5,000 | 5 | 8.3 | 9.2 | 9.1 | 0.3 | 0.1 |
| complex | 10,000 | 5 | 9.2 | 10.2 | 9.8 | 0.5 | 0.4 |
| complex | 20,000 | 5 | 7.1 | 10.9 | 7.6 | 0.9 | 0.4 |
| complex | 50,000 | 5 | 8.6 | 13.2 | 11.4 | 2.7 | 0.9 |
| complex | 100,000 | 5 | 11.3 | 14.0 | 8.2 | 4.8 | 1.8 |
| complex | 200,000 | 5 | 20.0 | 20.9 | 10.5 | 10.1 | 3.4 |
| complex | 500,000 | 5 | 35.9 | 40.3 | 12.5 | 21.9 | 8.4 |
| complex | 1,000,000 | 5 | 60.7 | 76.5 | 16.8 | 46.9 | 17.1 |
| complex | 10,000,000 | 5 | 607.3 | 724.2 | 28.7 | 441.9 | 183.5 |

H200: largest total length with every kind's worst stall under 16 ms at it and every shorter length: 1,000
H200: worst stall at each length, and its kind: 1,000: 13.6 (long), 2,000: 19.5 (long), 5,000: 20.2 (long), 10,000: 18.7 (long), 20,000: 17.7 (long), 50,000: 15.6 (long), 100,000: 19.4 (long), 200,000: 20.9 (complex), 500,000: 40.3 (complex), 1,000,000: 78.7 (lines), 10,000,000: 724.2 (complex)

## 7. The committed rule at the cap: 2,000 characters (labels C100, CH100, CP100)

The measuring copy of 6cad217 (each line ends after its last space or
`/`, or at exactly 100), 10 runs per cell, made by `run_ruled.sh`: C100
at normal load (load 0.3 to 0.6), CP100 the prompt's field (the default
text, never broken; the message empty), and CH100 with a CPU hog on one
of the two cores.

### C100

| kind | length | runs | stall median | stall worst | late worst | dialog_lines worst | set_text worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| words | 2,000 | 10 | 9.4 | 18.7 | 17.4 | 0.0 | 0.1 |
| long | 2,000 | 10 | 8.1 | 13.5 | 10.6 | 0.0 | 0.7 |
| lines | 2,000 | 10 | 8.3 | 11.3 | 10.3 | 0.0 | 0.1 |
| complex | 2,000 | 10 | 7.3 | 9.9 | 8.4 | 0.0 | 0.1 |

C100: largest total length with every kind measured having its worst stall under 16 ms at it and every shorter length: none
C100: worst stall at each length, and its kind: 2,000: 18.7 (words)

### CH100

| kind | length | runs | stall median | stall worst | late worst | dialog_lines worst | set_text worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| words | 2,000 | 10 | 8.7 | 15.3 | 9.6 | 0.0 | 0.1 |
| long | 2,000 | 10 | 7.1 | 12.4 | 10.8 | 0.0 | 0.0 |
| lines | 2,000 | 10 | 7.9 | 9.6 | 9.0 | 0.0 | 0.1 |
| complex | 2,000 | 10 | 9.8 | 13.7 | 7.1 | 0.2 | 0.2 |

CH100: largest total length with every kind measured having its worst stall under 16 ms at it and every shorter length: 2,000
CH100: worst stall at each length, and its kind: 2,000: 15.3 (words)

### CP100

| kind | length | runs | stall median | stall worst | late worst |
|---|---:|---:|---:|---:|---:|
| words | 2,000 | 10 | 6.9 | 9.6 | 12.4 |
| long | 2,000 | 10 | 7.2 | 9.9 | 20.1 |
| lines | 2,000 | 10 | 7.6 | 9.7 | 7.6 |
| complex | 2,000 | 10 | 9.5 | 12.5 | 7.3 |

CP100: largest total length with every kind measured having its worst stall under 16 ms at it and every shorter length: 2,000
CP100: worst stall at each length, and its kind: 2,000: 12.5 (complex)

The prose's ten runs at normal load (C100): 6.7, 6.7, 6.7, 8.9, 9.3,
9.5, 9.7, 10.1, 10.1 and 18.7 ms. One run in ten went over a frame.

**Late gaps.** "Late worst" is the longest gap in the main loop after the
box is first drawn (from 20 ms after that, until the loop is quiet): the
box is already on screen, but a frame drawn then (a scroll, a click on
it, the page behind it) waits that long. At 2,000 characters under the
committed rule, two cells have a late gap over 16 ms: C100 prose,
17.4 ms, and CP100 one long word in the prompt's field, 20.1 ms. Every
other cell's late gaps stay under 16 ms.

## 8. Outlier re-runs (exact-100 rule; labels N50 and N200 under `rerun/`)

`run_rest.sh` ran again, 10 times each, the cells of sections 5 and 6
whose single worst run stood out: N50 short lines at 2,000 (21.0 ms worst
in section 5), N200 mixed scripts at 5,000 (18.6 ms), and N200 one long
word at 50,000 and 100,000 (17.8 and 16.8 ms).

### N50

| kind | length | runs | stall median | stall worst | late worst | dialog_lines worst | set_text worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| lines | 2,000 | 10 | 8.1 | 16.0 | 4.8 | 0.1 | 0.1 |

N50: largest total length with every kind measured having its worst stall under 16 ms at it and every shorter length: 2,000
N50: worst stall at each length, and its kind: 2,000: 16.0 (lines)

### N200

| kind | length | runs | stall median | stall worst | late worst | dialog_lines worst | set_text worst |
|---|---:|---:|---:|---:|---:|---:|---:|
| long | 50,000 | 10 | 14.6 | 18.0 | 19.5 | 1.9 | 0.6 |
| long | 100,000 | 10 | 14.4 | 18.8 | 24.3 | 3.5 | 1.1 |
| complex | 5,000 | 10 | 7.5 | 9.1 | 20.1 | 0.3 | 0.1 |

N200: largest total length with every kind measured having its worst stall under 16 ms at it and every shorter length: none
N200: worst stall at each length, and its kind: 5,000: 9.1 (complex), 50,000: 18.0 (long), 100,000: 18.8 (long)

N50's short lines at 2,000: worst 15.96 ms, shown rounded as 16.0, so
under 16 ms by the script's test. N200's long word at 50,000 and 100,000
went over 16 ms again (18.0 and 18.8); its mixed scripts at 5,000 did
not (9.1).
