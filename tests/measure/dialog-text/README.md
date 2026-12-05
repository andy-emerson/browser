# Measuring a dialog's words (Linux)

The scripts behind `docs/measurements/measurements-m5-dialog-text.md`. Run every step
from this folder: the scripts look for the measuring copy's binary in
`bin/`, keep their scratch in `work/`, and take every OUTDIR as a folder
under this one.

Needs Linux with: `Xvfb`, `dbus-run-session`, Python 3, ImageMagick's
`import` (for the screenshots), and what the browser itself needs to
build (`docs/manual-check.md`).

1. `python3 instrument.py <copy of the repository>` (66b5712, 6cad217,
   or any commit from this one on) turns a copy into
   the measuring copy (never the product): it adds the timing hooks
   (`measure_block.md`), turns the total cap off, and makes the line
   length read from `DM_N` (unset or 0: nothing broken). It keeps
   whatever rule for breaking lines the copy has, so the copy's commit is
   the rule measured. Build the copy with
   `cargo build --release --features test-hooks` (the start page is a
   test hook) and put its binary at `bin/mako-browser` here.
2. Serve the test pages: `python3 -m http.server 8795 -d www` (the port is
   `DM_PORT` in the scripts).
3. Start an X server, `Xvfb :57 -screen 0 1400x1000x24`. The scripts set
   `DISPLAY=:57`.
4. Run what is wanted. Each writes `OUTDIR/LABEL-<kind>-<length>.jsonl`
   and `OUTDIR/LABEL-load.txt`:
   - `run_grid.sh OUTDIR PREFIX`: first showing, N = 50, 100 and 200, at
     normal load. PREFIX is a label prefix: `N` gives the labels N50,
     N100 and N200 (the record's sections 1 and 5).
   - `run_rest.sh`: the outlier reruns (`rerun/`, the record's section
     8), the window resizes (`resize/`), the prompt's field (`prompt/`,
     P100 and P0), and first showing with a CPU hog (`hog/`, H50, H100,
     H200; the script starts and stops the hog itself).
   - `run_narrow.sh`: re-layout when the box narrows (`narrow/`, W50,
     W100, W200 and W0).
   - `run_ruled.sh OUTDIR`: 2,000 characters, every kind, 10 runs: C100,
     CP100 (the prompt's field) and CH100 (with a CPU hog, which the
     script starts and stops itself). The record's section 7.
   - `run_spot.sh OUTDIR`: one long word with nothing broken (`base`, as
     before the fix: on 6cad217's copy 427 / 506 ms; the record's
     456 / 559 ms came from 66b5712's), and a long word and prose with N = 100
     (S100, then T100 once the load average is under 0.6). The record's
     opening and section 4.
5. `python3 table2.py OUTDIR LABEL…` and
   `python3 narrow_table.py OUTDIR LABEL…` make the tables.
6. Screenshots: `shoot.sh BINARY OUT.png` shows `www/url.html` (an
   822-character address in an alert) in a build of the product itself
   (`cargo build --release --features test-hooks`, not the measuring
   copy) and saves the screen.

`bin/`, `work/` and the output folders are not kept.
