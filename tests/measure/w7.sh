#!/bin/sh
# What W7's sort and filter cost Mako (W7's first task; W7-a, W7-d). Usage,
# from anywhere:
#   tests/measure/w7.sh [OUT]
# OUT (default: the target folder's measure-w7/) holds a copy of the
# sources, the binaries and the fixtures. Environment: ROWS (default
# 1000000) rows in each fixture, RUNS (default 5) timed runs of each read,
# SIZE (default 1; 0 skips step 1's size builds), and Cargo's own variables
# (CARGO_TARGET_DIR is shared with the copy, so dependencies build once).
#
# 1. Size. Copies the tracked sources (as they are in the working tree) to
#    OUT/src and builds the release binary once as it is ("before") and
#    once per variant, each with its dependencies added and
#    tests/measure/w7_probe.rs compiled in with its features, entered from
#    `main` when the first argument is `--probe` (so the linker keeps
#    every kernel). Strips them and prints each one's size added over
#    "before". The variants:
#      sortfilter  arrow-ord, arrow-select, arrow-arith: sort (lexsort,
#                  take) and the filter without LIKE (comparisons,
#                  and/or/not, is_null, filter)
#      kernels     sortfilter and arrow-string (LIKE)
#      engine      kernels and sqlparser (the filter as SQL's WHERE): W7-a's
#                  engine
#      sysinfo     only sysinfo (feature "system"), asking for available
#                  memory
#      direct      no dependency: /proc/meminfo, or host_statistics64 on
#                  macOS
#    The repository itself is not changed.
# 2. Memory. A "bench" build (every part, plus the fixture writers) writes
#    ROWS-row fixtures of mixed columns (ints, floats, strings, dates) in
#    every format the viewer reads (CSV, NDJSON, Parquet uncompressed,
#    Snappy and Zstd, Arrow IPC uncompressed and Zstd), then, each run a
#    fresh process, reads each file whole (CSV and NDJSON typed, and as
#    text as the viewer decodes them now), joins its batches, sorts and
#    filters it. Prints, as multiples of the file's size: the bytes the
#    Arrow arrays' values take, and the process's peak resident memory after the read, the
#    join, the sort and the filter; and the median and range of the cold read's
#    time (the file dropped from the page cache first; Linux only, warm on
#    macOS).
# 3. Available memory. Asks the OS 1000 times each way (sysinfo, direct)
#    and prints the value and the time per call.
#
# Needs cargo, strip, git and awk; Linux or macOS.
set -euf
repo=$(cd "$(dirname "$0")/../.." && pwd)
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$repo/target}"
case $CARGO_TARGET_DIR in /*) ;; *) CARGO_TARGET_DIR=$repo/$CARGO_TARGET_DIR ;; esac
out=${1:-$CARGO_TARGET_DIR/measure-w7}
rows=${ROWS:-1000000}
runs=${RUNS:-5}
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
d_sysinfo='sysinfo = { version = "0.40", default-features = false, features = ["system"] }'
d_direct=
d_bench="$d_engine
$d_sysinfo"
f_sortfilter=probe-kernels
f_kernels=probe-kernels,probe-like
f_engine=probe-kernels,probe-like,probe-sql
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
  if [ "$1" != before ]; then
    eval "deps=\$d_$1 features=\$f_$1"
    [ -z "$deps" ] || after_line '[dependencies]' "$deps"
    after_line '[features]' 'probe-kernels = []
probe-like = []
probe-sql = []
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

if [ "$sizes" = 1 ]; then
  echo "== size (stripped release binary; six builds, this takes a while)"
  features=
  build before
  b=$(size "$out/mako-before.stripped")
  printf '%-12s %12s %9s %9s\n' build bytes MB "added MB"
  printf '%-12s %12d %9s %9s\n' before "$b" "$(mb "$b")" -
  for v in sortfilter kernels engine sysinfo direct; do
    build "$v"
    a=$(size "$out/mako-$v.stripped")
    printf '%-12s %12d %9s %9s\n' "$v" "$a" "$(mb "$a")" "$(mb $((a - b)))"
  done
fi

echo "== bench build"
features=
build bench
probe() { "$out/mako-bench" --probe "$@"; }
fix=$out/fixtures-$rows
[ -f "$fix/rows-zstd.arrow" ] || probe generate "$fix" "$rows"

if [ "$sizes" = 1 ]; then
  echo "== the size builds' probes run (kernels and engine: the same filter, so the same answer)"
  for v in sortfilter kernels engine; do
    case $v in
      sortfilter) where='qty 5000 lt date null or city alpha eq not and' ;;
      kernels) where='qty 5000 lt name %7% like and date null or city alpha eq not and' ;;
      engine) where="(qty < 5000 AND name LIKE '%7%' OR date IS NULL) AND NOT city = 'alpha'" ;;
    esac
    # shellcheck disable=SC2086 # the postfix words are separate arguments
    case $v in
      engine) r=$("$out/mako-$v" --probe query "$fix/rows.arrow" city:asc,price:desc "$where") ;;
      *) r=$("$out/mako-$v" --probe query "$fix/rows.arrow" city:asc,price:desc $where) ;;
    esac
    echo "$v: $r"
  done
  for v in sysinfo direct; do "$out/mako-$v" --probe memory 1; done
fi

echo "== memory ($rows rows; multiples of the file's size; read time cold, $runs runs)"
cold=cold
[ "$(uname)" = Linux ] || cold=warm
printf '%-20s %-5s %11s %7s %7s %7s %7s %7s  %s\n' file mode bytes arrow "read" joined sorted filter "read ms, median (range)"
for f in rows.csv rows.ndjson rows.parquet rows-snappy.parquet rows-zstd.parquet rows.arrow rows-zstd.arrow; do
  case $f in *.csv | *.ndjson) modes="typed text" ;; *) modes=typed ;; esac
  for m in $modes; do
    i=0
    : >"$out/runs.txt"
    while [ $i -lt "$runs" ]; do
      probe whole "$fix/$f" "$cold" "$m" >>"$out/runs.txt"
      i=$((i + 1))
    done
    # The memory columns from the last run (they vary little between runs);
    # the time as median and range.
    t=$(sed 's/.*read_ms=\([0-9.]*\).*/\1/' "$out/runs.txt" | sort -n | awk '{ v[NR] = $1 } END {
      m = NR % 2 ? v[(NR + 1) / 2] : (v[NR / 2] + v[NR / 2 + 1]) / 2
      printf "%.0f (%.0f-%.0f)", m, v[1], v[NR] }')
    tail -n 1 "$out/runs.txt" | awk -v f="$f" -v m="$m" -v t="$t" '
      { for (i = 1; i <= NF; i++) { split($i, kv, "="); v[kv[1]] = kv[2] } }
      END {
        b = v["bytes"]
        printf "%-20s %-5s %11d %7.2f %7.2f %7.2f %7.2f %7.2f  %s\n", f, m, b,
          v["arrow"] / b, v["read_peak"] / b, v["concat_peak"] / b, v["sort_peak"] / b, v["filter_peak"] / b, t
      }'
  done
done
echo "arrow: the bytes the Arrow arrays' values take once read; read, joined, sorted, filter: the"
echo "process's peak resident memory above its start after reading, joining the"
echo "batches into one (the batches dropped), sorting (a sorted copy) and filtering"

echo "== available memory (1000 asks each way)"
probe memory 1000
