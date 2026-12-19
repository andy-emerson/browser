#!/bin/sh
# What W7's sort and filter cost Mako (W7's first task; W7-a, W7-d). Usage,
# from anywhere:
#   tests/measure/w7.sh [OUT]
# OUT (default: the target folder's measure-w7/) holds a copy of the
# sources, the binaries and the fixtures. Environment: ROWS (default
# 1000000) rows in each fixture, SIZE (default 1; 0 skips step 1's size
# builds), and Cargo's own variables (CARGO_TARGET_DIR is shared with the
# copy, so dependencies build once).
#
# 1. Size. Copies the tracked sources (as they are in the working tree) to
#    OUT/src and builds the release binary once as it is ("before") and
#    once per variant, each with its dependencies added and
#    tests/measure/w7_probe.rs compiled in with its features, entered from
#    `main` when the first argument is `--probe` (so the linker keeps
#    every kernel). Strips them and prints each one's size added over
#    "before". The variants:
#      sortfilter   arrow-ord, arrow-select, arrow-arith: sort (lexsort,
#                   take) and the filter without LIKE (comparisons,
#                   and/or/not, is_null, filter); values parsed per type
#                   with arrow-cast's `parse`
#      kernels      sortfilter and arrow-string (LIKE)
#      engine       kernels and sqlparser (the filter as SQL's WHERE): W7-a's
#                   engine
#      engine-cast  engine, with values and text columns converted by
#                   arrow-cast's `cast` instead of `parse`
#      sysinfo      only sysinfo (feature "system"), asking for available
#                   memory
#      direct       no dependency: /proc/meminfo and the cgroup's limit, or
#                   host_statistics64 on macOS
#    Then runs each variant's probe: a sort and filter of a 1M-row Arrow
#    file, and for engine and engine-cast one over a timestamp with a zone,
#    a decimal, large text, a text view, a dictionary and numbers held as
#    text. The repository itself is not changed.
# 2. Memory. A "bench" build (engine, plus the fixture writers) writes
#    ROWS-row fixtures (w7_probe.rs, `generate`): mixed columns in every
#    format the viewer reads, the binary ones in one chunk and in chunks of
#    65536 rows, uncompressed and Zstd; and short cells (0/1 flags, digits,
#    one- or two-letter codes). For each file it estimates the size in
#    memory as the viewer can before reading (w7_probe.rs, `estimate`:
#    CSV and NDJSON from their first 1000 rows, Parquet from its footer,
#    Arrow IPC from its batches' headers), then reads it whole (CSV and
#    NDJSON typed, and as text as the viewer decodes them now), joins its
#    batches, sorts and filters it, once per filter (keeping about 0%, 22%,
#    99% and 100% of the rows), each a fresh process. Prints, per file: the
#    Arrow arrays' bytes over the file's; the estimate over the Arrow
#    bytes; the process's peak resident memory over the Arrow bytes after
#    the read, the join, the sort and each filter; the share kept; the
#    worst peak over the estimate (what the "fits" check must multiply the
#    estimate by); and the cold read's time, median and range of the four
#    runs (the file dropped from the page cache first; Linux only, warm on
#    macOS).
# 3. Available memory. Asks the OS 1000 times each way (sysinfo, direct)
#    and prints the value and the time per call, and the cgroup's limit.
#
# What the runs show and don't (2026-12-07 runs 3 and 4, and ROWS=100000):
# - The worst peak over the estimate was 3.85 at 1M rows and 3.96 at 100k
#   (a 64Ki-batch IPC file). W7-d's factor, x4.5, is headroom chosen above
#   that, not a result of the data. The probe keeps the joined batch, the
#   sorted copy and the filtered copy alive at once; a filter computed while
#   an earlier result is still held would need about one copy more.
# - The Parquet estimate is over only for files that record their decoded
#   text size (all fixtures here, written by arrow-rs); table.md names the
#   case where it can be under. CSV and NDJSON's sample estimate is this
#   probe's, not table.md's, and was checked only on files whose rows look
#   alike throughout.
# - Typed values from text are shown for sort keys only: a filter compares
#   a text-held column as text ("num_text < 5" kept 445 rows, not 5), so
#   W7's filter must parse a column to its type before comparing.
# - The cgroup limit is read from cgroup v1 only; v2 and parent cgroups are
#   unchecked. Nothing here has run on a Mac.
#
# Needs cargo, strip, git and awk; Linux or macOS.
set -euf
repo=$(cd "$(dirname "$0")/../.." && pwd)
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$repo/target}"
case $CARGO_TARGET_DIR in /*) ;; *) CARGO_TARGET_DIR=$repo/$CARGO_TARGET_DIR ;; esac
out=${1:-$CARGO_TARGET_DIR/measure-w7}
rows=${ROWS:-1000000}
sizes=${SIZE:-1}
mkdir -p "$out"
out=$(cd "$out" && pwd)
src=$out/src
bin=$CARGO_TARGET_DIR/release/mako-browser

# The dependencies each variant adds. The Arrow crates are the version
# Mako already has; sqlparser the newest (none in the tree), with its
# default features (std, and recursive-protection: a deeply nested
# expression grows the stack instead of overflowing it).
d_sortfilter='arrow-ord = "60"
arrow-select = "60"
arrow-arith = "60"'
d_kernels="$d_sortfilter
arrow-string = \"60\""
d_engine="$d_kernels
sqlparser = \"0.64\""
d_engine_cast=$d_engine
d_sysinfo='sysinfo = { version = "0.40", default-features = false, features = ["system"] }'
d_direct=
d_bench="$d_engine
$d_sysinfo"
f_sortfilter=probe-kernels
f_kernels=probe-kernels,probe-like
f_engine=probe-kernels,probe-like,probe-sql
f_engine_cast=probe-kernels,probe-like,probe-sql,probe-cast
f_sysinfo=probe-sysinfo
f_direct=probe-meminfo
f_bench=probe-kernels,probe-like,probe-sql,probe-sysinfo,probe-meminfo,probe-bench

echo "== machine"
if [ "$(uname)" = Darwin ]; then
  echo "cpu: $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.ncpu) CPUs, $(($(sysctl -n hw.memsize) / 1073741824)) GiB"
else
  echo "cpu: $(sed -n 's/^model name[[:space:]]*: //p' /proc/cpuinfo | head -n 1), $(nproc) CPUs, $(awk '/MemTotal/ {printf "%d", $2 / 1048576}' /proc/meminfo) GiB"
fi
echo "os: $(uname -sr)"
echo "rustc: $(rustc --version)"
echo "commit: $(git -C "$repo" rev-parse --short HEAD)$(git -C "$repo" diff --quiet HEAD || echo ' (with uncommitted changes)')"

# The tracked sources, as they are in the working tree.
fresh() {
  rm -rf "$src"
  mkdir -p "$src"
  (cd "$repo" && git ls-files -z | xargs -0 tar -cf -) | (cd "$src" && tar -xf -)
}
one() { # $1: a line that must appear exactly once in the copy's Cargo.toml
  [ "$(grep -cxF "$1" "$src/Cargo.toml")" = 1 ] || { echo "Cargo.toml: expected one '$1'" >&2; exit 1; }
}
after_line() { # $1: line, $2: text; inserts text after the line in the copy's Cargo.toml
  one "$1"
  printf '%s\n' "$2" >"$out/insert.txt"
  awk -v line="$1" -v f="$out/insert.txt" '{ print } $0 == line { while ((getline l < f) > 0) print l }' \
    "$src/Cargo.toml" >"$src/Cargo.toml.new"
  mv "$src/Cargo.toml.new" "$src/Cargo.toml"
}
build() { # $1: name; "before" is Mako as it is, any other a variant with its probe
  fresh
  features=
  if [ "$1" != before ]; then
    var=$(echo "$1" | tr - _)
    eval "deps=\$d_$var features=\$f_$var"
    [ -z "$deps" ] || after_line '[dependencies]' "$deps"
    after_line '[features]' 'probe-kernels = []
probe-like = []
probe-sql = []
probe-cast = []
probe-sysinfo = []
probe-meminfo = []
probe-bench = []'
    printf '\n#[path = "%s"]\nmod probe;\n' "$repo/tests/measure/w7_probe.rs" >>"$src/src/roots/main.rs"
    [ "$(grep -c '^fn main() {$' "$src/src/main.md")" = 1 ] || { echo "src/main.md: expected one 'fn main() {'" >&2; exit 1; }
    sed 's/^fn main() {$/fn main() {\
    if let Some(status) = probe::run() {\
        std::process::exit(status);\
    }/' "$src/src/main.md" >"$src/src/main.md.new"
    mv "$src/src/main.md.new" "$src/src/main.md"
  fi
  (cd "$src" && cargo build --release --bin mako-browser ${features:+--features "$features"}) >"$out/build-$1.log" 2>&1 \
    || { tail -n 30 "$out/build-$1.log" >&2; exit 1; }
  cp "$bin" "$out/mako-$1"
  cp "$bin" "$out/mako-$1.stripped"
  strip "$out/mako-$1.stripped"
}
size() { wc -c <"$1" | tr -d ' '; }
mb() { awk -v b="$1" 'BEGIN { printf "%.2f", b / 1e6 }'; }

variants="sortfilter kernels engine engine-cast sysinfo direct"
if [ "$sizes" = 1 ]; then
  echo "== size (stripped release binary; seven builds, this takes a while)"
  build before
  b=$(size "$out/mako-before.stripped")
  printf '%-12s %12s %9s %9s\n' build bytes MB "added MB"
  printf '%-12s %12d %9s %9s\n' before "$b" "$(mb "$b")" -
  for v in $variants; do
    build "$v"
    a=$(size "$out/mako-$v.stripped")
    printf '%-12s %12d %9s %9s\n' "$v" "$a" "$(mb "$a")" "$(mb $((a - b)))"
  done
fi

echo "== bench build"
build bench
probe() { "$out/mako-bench" --probe "$@"; }
fix=$out/fixtures-$rows
[ -f "$fix/done" ] || probe generate "$fix" "$rows"

if [ "$sizes" = 1 ]; then
  echo "== the size builds' probes run (kernels, engine and engine-cast: the same filter, so the same answer;"
  echo "   sortfilter's has no LIKE)"
  sql="(k < 22 OR k IS NULL) AND NOT city LIKE 'zz%'"
  echo "sortfilter: $("$out/mako-sortfilter" --probe query "$fix/rows.arrow" city:asc,price:desc k 22 lt k null or)"
  echo "kernels: $("$out/mako-kernels" --probe query "$fix/rows.arrow" city:asc,price:desc k 22 lt k null or city zz% like not and)"
  echo "engine: $("$out/mako-engine" --probe query "$fix/rows.arrow" city:asc,price:desc "$sql")"
  echo "engine-cast: $("$out/mako-engine-cast" --probe query "$fix/rows.arrow" city:asc,price:desc "$sql")"
  types="ts > '2025-01-01T00:00:00Z' AND dec < 500.25 AND big LIKE 'b%' AND view = 'v1' OR dict = 'd3'"
  echo "types: $types, sorted by num_text as int64 descending"
  for v in engine engine-cast; do
    echo "$v: $("$out/mako-$v" --probe query "$fix/types.arrow" num_text:desc:int64 "$types" 2>&1)"
  done
  for v in sysinfo direct; do "$out/mako-$v" --probe memory 1; done
fi

echo "== memory ($rows rows; four filters, each a fresh process, cold reads)"
cold=cold
[ "$(uname)" = Linux ] || cold=warm
runs=$out/runs.txt
: >"$runs"
for f in rows.csv rows.ndjson rows.parquet rows-zstd.parquet rows-g64k.parquet rows-zstd-g64k.parquet \
  rows.arrow rows-zstd.arrow rows-b64k.arrow rows-zstd-b64k.arrow \
  narrow.csv narrow.ndjson narrow-zstd-g64k.parquet narrow-b64k.arrow; do
  case $f in *.csv | *.ndjson) modes="typed text" ;; *) modes=typed ;; esac
  for m in $modes; do
    for filter in f0 f22 f99 f100; do
      printf 'file=%s mode=%s filter=%s %s\n' "$f" "$m" "$filter" "$(probe whole "$fix/$f" "$cold" "$m" "$filter")" >>"$runs"
    done
  done
done
awk '
  function med(a, n,   i, j, t) {
    for (i = 2; i <= n; i++) for (j = i; j > 1 && a[j - 1] > a[j]; j--) { t = a[j]; a[j] = a[j - 1]; a[j - 1] = t }
    return n % 2 ? a[(n + 1) / 2] : (a[n / 2] + a[n / 2 + 1]) / 2
  }
  function flush(   w, i) {
    if (key == "") return
    w = 0
    for (i = 1; i <= 4; i++) if (fp[i] > w) w = fp[i]
    printf "%-24s %-5s %5.2f %5.2f %5s %5.2f %5.2f %5.2f %5.2f %5.2f %5.2f %5.2f %4.0f%% %4.0f%% %6.2f  %.0f (%.0f-%.0f)\n",
      file, mode, arrow / bytes, est / arrow, plain ? sprintf("%.2f", plain / arrow) : "-",
      rp / arrow, cp / arrow, sp / arrow, fp[1] / arrow, fp[2] / arrow, fp[3] / arrow, fp[4] / arrow,
      100 * kept[2] / rows, 100 * kept[3] / rows, w / est, med(t, 4), t[1], t[4]
    if (w / est > worst) { worst = w / est; worstfile = file " " mode }
    if (w / arrow > worstarrow) worstarrow = w / arrow
  }
  BEGIN {
    printf "%-24s %-5s %5s %5s %5s %5s %5s %5s %5s %5s %5s %5s %5s %5s %6s  %s\n", "file", "mode", "arrow", "est",
      "plain", "read", "join", "sort", "f0", "f22", "f99", "f100", "kept", "kept", "worst", "read ms"
    printf "%-24s %-5s %5s %5s %5s %5s %5s %5s %5s %5s %5s %5s %5s %5s %6s  %s\n", "", "", "/file", "/arr",
      "/arr", "/arr", "/arr", "/arr", "/arr", "/arr", "/arr", "/arr", "f22", "f99", "/est", "median (range)"
  }
  {
    delete v
    for (i = 1; i <= NF; i++) { split($i, kv, "="); v[kv[1]] = kv[2] }
    k = v["file"] " " v["mode"]
    if (k != key) { flush(); key = k; n = 0; rp = cp = sp = 0 }
    n++
    file = v["file"]; mode = v["mode"]; bytes = v["bytes"]; est = v["est"]; plain = v["plain"]
    arrow = v["arrow"]; rows = v["rows"]; t[n] = v["read_ms"]; kept[n] = v["kept"]; fp[n] = v["filter_peak"]
    if (v["read_peak"] > rp) rp = v["read_peak"]
    if (v["concat_peak"] > cp) cp = v["concat_peak"]
    if (v["sort_peak"] > sp) sp = v["sort_peak"]
  }
  END {
    flush()
    printf "worst peak / estimate: %.2f (%s); worst peak / Arrow bytes: %.2f\n", worst, worstfile, worstarrow
  }' "$runs"
echo "arrow/file: the bytes the Arrow arrays' values take over the file's; est/arr: the"
echo "estimate over them; plain/arr: Parquet's footer uncompressed sizes over them;"
echo "read, join, sort: the process's peak resident memory after the read, the join"
echo "into one batch and the sorted copy (the most of the four runs); f0-f100: after"
echo "each filter; kept: the rows f22 and f99 kept; worst/est: the most of f0-f100"
echo "over the estimate; read ms: the four cold reads"

echo "== available memory (1000 asks each way)"
probe memory 1000
