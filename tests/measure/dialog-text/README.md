# Measuring a dialog's words (Linux)

The scripts behind `docs/measurements-m5-dialog-text.md`.

1. `python3 instrument.py <copy of the repository>`: adds the timing hooks
   (`measure_block.md`) to a copy, never to the product. Build that copy
   with `cargo build --release` and put its binary in `bin/untitled-browser`
   here.
2. Serve the test page: `python3 -m http.server 8795 -d www` (the port is
   `DM_PORT`).
3. Start an X server (`Xvfb :57`) and set `DISPLAY=:57`.
4. `run_grid.sh OUTDIR N` (first showing), `run_rest.sh` (reruns and the
   prompt's field), `run_narrow.sh` (re-layout when the box narrows); with
   a CPU hog on one core for the loaded runs.
5. `table2.py OUTDIR LABEL…` and `narrow_table.py OUTDIR LABEL…` make the
   tables.

`bin/`, `work/` and the output folders are not kept.
