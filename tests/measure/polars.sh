#!/bin/sh
# What Polars, or a smaller alternative, costs Mako (W6's first task; D228):
# the size it adds to a stripped release binary, and how fast the first
# screen of a large file reads. Usage, from anywhere:
#   tests/measure/polars.sh [VARIANT[+dates]] [OUT]
# VARIANT (default full) picks what is measured:
#   full     Polars with csv, parquet, json, ipc, lazy and sql (D228's set)
#   lto3     full, with Mako's release profile set to lto = "fat",
#            codegen-units = 1, opt-level = 3 (both builds: "before" shows
#            what the profile alone does to Mako)
#   ltos     the same with opt-level = "s"
#            (rustc needs more than 3.2 GB for polars-core at
#            codegen-units = 1; a 2-CPU, 7 GiB machine with a memory cgroup
#            killed it)
#   min      Polars with csv, parquet and lazy only
#   min-sql  min and sql
#   arrow    no Polars: arrow-csv, arrow-json, arrow-ipc and parquet's Arrow
#            reader (tests/measure/arrow_probe.rs)
# "+dates" adds Polars' dtype-date feature (Polars variants only; with
# json, dtype-datetime too).
# OUT (default: the target folder's measure-VARIANT/) holds a copy of the
# sources, the two binaries and the fixtures. Environment: ROWS (default
# 1000000) rows in each fixture, RUNS (default 7) timed runs of each kind,
# SCREEN (default 50) rows in a first screen, SPEED (default 1; 0 skips
# step 3), POLARS (overrides the variant's dependency lines), and Cargo's
# own variables (CARGO_TARGET_DIR is shared with the copy, so dependencies
# build once).
#
# 1. Size. Copies the tracked sources (as they are in the working tree) to
#    OUT/src and builds the release binary twice there: "before" without a
#    polars line in Cargo.toml; "after" with the variant's dependencies
#    added and its probe (tests/measure/polars_probe.rs or arrow_probe.rs)
#    compiled in, entered from `main` when the first argument is `--probe`
#    (so the linker keeps every reader the variant has). Strips both and
#    prints the difference. The repository itself is not changed.
# 2. Dates. Writes a three-row CSV with an ISO date column and asks the
#    probe to read it, parsing dates; prints the column's type, or the
#    failure (Polars without dtype-date panics).
# 3. Speed. The "after" binary writes ROWS-row fixtures (ints, floats,
#    strings, dates) in every format it has (CSV, Parquet, Arrow IPC,
#    NDJSON), then, each run a fresh process: reads each file's first
#    SCREEN rows, every column, cold (the file dropped from the page cache
#    first) and warm; and counts its rows (through SQL where the variant has
#    it). Prints the median and range of RUNS runs, in milliseconds, timed
#    inside the process.
#
# Needs cargo, strip and git; Linux or macOS.
set -euf
repo=$(cd "$(dirname "$0")/../.." && pwd)
export CARGO_TARGET_DIR="${CARGO_TARGET_DIR:-$repo/target}"
case $CARGO_TARGET_DIR in /*) ;; *) CARGO_TARGET_DIR=$repo/$CARGO_TARGET_DIR ;; esac
variant=${1:-full}
out=${2:-$CARGO_TARGET_DIR/measure-$variant}
rows=${ROWS:-1000000}
runs=${RUNS:-7}
screen=${SCREEN:-50}
speed=${SPEED:-1}
pl() { # $1: Polars features beyond the formats every variant has
  printf 'polars = { version = "0.55", default-features = false, features = ["csv", "parquet", "lazy"%s%s] }' \
    "$1" "$dates_feature"
}
dates_feature=
case $variant in *+dates) dates_feature=', "dtype-date"'; variant=${variant%+dates} ;; esac
profile=
probe=polars_probe.rs
case $variant in
  # D228: only the formats the viewer opens, lazy evaluation and SQL.
  # Polars 0.55.2's JSON reader does not compile with dtype-date alone; it
  # needs dtype-datetime too.
  full | lto3 | ltos)
    [ -z "$dates_feature" ] || dates_feature="$dates_feature, \"dtype-datetime\""
    deps=$(pl ', "json", "ipc", "sql"'); features=probe-sql,probe-json,probe-ipc,probe-dates ;;
  min) deps=$(pl ''); features=${dates_feature:+probe-dates} ;;
  min-sql) deps=$(pl ', "sql"'); features=probe-sql,probe-dates ;;
  arrow)
    [ -z "$dates_feature" ] || { echo "+dates: Polars variants only" >&2; exit 2; }
    # Parquet keeps the codecs Polars' reader has; see arrow_probe.rs.
    deps='arrow-array = "60"
arrow-schema = "60"
arrow-csv = "60"
arrow-json = "60"
arrow-ipc = { version = "60", features = ["lz4", "zstd"] }
parquet = { version = "60", default-features = false, features = ["arrow", "snap", "brotli", "flate2-zlib-rs", "lz4", "zstd"] }'
    features=
    probe=arrow_probe.rs ;;
  *) echo "unknown variant: $variant (see the head of $0)" >&2; exit 2 ;;
esac
case $variant in
  lto3) profile='lto = "fat"
codegen-units = 1
opt-level = 3' ;;
  ltos) profile='lto = "fat"
codegen-units = 1
opt-level = "s"' ;;
esac
deps=${POLARS:-$deps}
mkdir -p "$out"
out=$(cd "$out" && pwd)
src=$out/src
bin=$CARGO_TARGET_DIR/release/mako-browser

echo "== machine"
if [ "$(uname)" = Darwin ]; then
  echo "cpu: $(sysctl -n machdep.cpu.brand_string), $(sysctl -n hw.ncpu) CPUs, $(($(sysctl -n hw.memsize) / 1073741824)) GiB"
else
  echo "cpu: $(sed -n 's/^model name[[:space:]]*: //p' /proc/cpuinfo | head -n 1), $(nproc) CPUs, $(awk '/MemTotal/ {printf "%d", $2 / 1048576}' /proc/meminfo) GiB"
fi
echo "os: $(uname -sr)"
echo "rustc: $(rustc --version)"
echo "commit: $(git -C "$repo" rev-parse --short HEAD)$(git -C "$repo" diff --quiet HEAD || echo ' (with uncommitted changes)')"
echo "variant: $variant${dates_feature:+ +dates}"
echo "measured: $deps" | sed '2,$s/^/          /'
[ -z "$profile" ] || echo "release profile (both builds): $profile" | sed '2,$s/^/          /'

# The tracked sources, as they are in the working tree.
rm -rf "$src"
mkdir -p "$src"
(cd "$repo" && git ls-files -z | xargs -0 tar -cf -) | (cd "$src" && tar -xf -)

build() { # $1: name, $2: Mako features; builds, copies and strips the binary
  (cd "$src" && cargo build --release --bin mako-browser ${2:+--features "$2"}) >"$out/build-$1.log" 2>&1 \
    || { tail -n 30 "$out/build-$1.log" >&2; exit 1; }
  cp "$bin" "$out/mako-$1"
  cp "$bin" "$out/mako-$1.stripped"
  strip "$out/mako-$1.stripped"
}
size() { wc -c <"$1" | tr -d ' '; }

echo "== size (building twice; this takes a while)"
grep -v '^polars = ' "$repo/Cargo.toml" >"$src/Cargo.toml"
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
if [ -n "$profile" ]; then
  ! grep -q '^\[profile\.release\]$' "$src/Cargo.toml" || { echo "Cargo.toml already has [profile.release]" >&2; exit 1; }
  printf '\n[profile.release]\n%s\n' "$profile" >>"$src/Cargo.toml"
fi
build before ""
after_line '[dependencies]' "$deps"
after_line '[features]' 'probe-sql = []
probe-json = []
probe-ipc = []
probe-dates = []'
printf '\n#[path = "%s"]\nmod probe;\n' "$repo/tests/measure/$probe" >>"$src/src/roots/main.rs"
[ "$(grep -c '^fn main() {$' "$src/src/main.md")" = 1 ] || { echo "src/main.md: expected one 'fn main() {'" >&2; exit 1; }
sed 's/^fn main() {$/fn main() {\
    if let Some(status) = probe::run() {\
        std::process::exit(status);\
    }/' "$src/src/main.md" >"$src/src/main.md.new"
mv "$src/src/main.md.new" "$src/src/main.md"
build after "$features"
b=$(size "$out/mako-before.stripped")
a=$(size "$out/mako-after.stripped")
printf '%-28s %12s %12s\n' "stripped release binary" bytes MB
printf '%-28s %12d %12.1f\n' "before (Mako alone)" "$b" "$(echo "$b / 1000000" | bc -l)"
printf '%-28s %12d %12.1f\n' "after (variant + probe)" "$a" "$(echo "$a / 1000000" | bc -l)"
printf '%-28s %12d %12.1f\n' "added" "$((a - b))" "$(echo "($a - $b) / 1000000" | bc -l)"

probe() { "$out/mako-after" --probe "$@"; }

echo "== dates (a CSV column of ISO dates, read asking for dates)"
printf 'id,date\n1,2024-01-31\n2,2024-02-29\n3,1999-12-31\n' >"$out/dates.csv"
probe dates "$out/dates.csv" 2>"$out/dates.err" || echo "failed: $(grep -m 1 . "$out/dates.err")"

[ "$speed" = 1 ] || exit 0
formats="csv parquet"
case $variant in full | lto3 | ltos | arrow) formats="$formats ipc ndjson" ;; esac
echo "== speed ($rows rows; first screen = $screen rows, every column; $runs runs each)"
fix=$out/fixtures-$rows
[ -f "$fix/rows.parquet" ] || probe generate "$fix" "$rows"
for f in $formats; do
  printf '%-8s %10d bytes\n' "$f" "$(size "$fix/rows.$f")"
done
stats() { # stdin: "ms=..." lines; prints median and range
  sed -n 's/^ms=\([0-9.]*\).*/\1/p' | sort -n | awk '{v[NR]=$1} END {
    m = NR % 2 ? v[(NR + 1) / 2] : (v[NR / 2] + v[NR / 2 + 1]) / 2
    printf "%9.1f  (%.1f-%.1f)", m, v[1], v[NR]
  }'
}
repeat() { # runs the probe $runs times with the given arguments
  i=0
  while [ $i -lt "$runs" ]; do probe "$@"; i=$((i + 1)); done
}
printf '%-8s %-26s %-26s %-26s\n' file "first screen cold, ms" "first screen warm, ms" "count rows cold, ms"
for f in $formats; do
  file=$fix/rows.$f
  check=$(probe first-screen "$file" warm "$screen")
  case $check in *"rows=$screen cols=7") ;; *) echo "$f: unexpected first screen: $check" >&2; exit 1 ;; esac
  check=$(probe count "$file" warm)
  case $check in *"rows=$rows") ;; *) echo "$f: unexpected count: $check" >&2; exit 1 ;; esac
  cold=$(repeat first-screen "$file" cold "$screen" | stats)
  warm=$(repeat first-screen "$file" warm "$screen" | stats)
  count=$(repeat count "$file" cold | stats)
  printf '%-8s %-26s %-26s %-26s\n' "$f" "$cold" "$warm" "$count"
done
