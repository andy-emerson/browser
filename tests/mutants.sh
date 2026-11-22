#!/bin/sh
# Mutation testing. Usage:
#   tests/mutants.sh [--integration "SCENARIO..."] [--in-diff BASE-REV] [CARGO-MUTANTS-ARGS...]
# By default it mutates the library (ui, viewer with wrapper/unix, and the
# block-list converter) and runs its unit tests, with the converter's
# full-list test (blocklist.tests.md, "The current lists"), which is
# ignored in a plain `cargo test`: it needs the lists and the old converter's
# rules in tests/blocklists/, which tests/blocklists.sh puts there, so run that once
# first; no other ignored test runs. --integration mutates main and the Linux wrapper instead, and
# each mutant's tests are main's own unit tests (main.tests.md, and the
# wrapper's) and then tests/integration/run.py SCENARIO... (failing on any
# FAIL), through tests/support/mutants-integration.rs. An empty SCENARIO
# list ("") runs main's unit tests only. --in-diff keeps only
# code changed since BASE-REV (as in `git diff BASE-REV`). The script's own
# options come before the caller's, so arguments after a `--` reach the
# test binaries: `tests/mutants.sh -F REGEX -- --skip TEST`.
# --baseline=skip is refused: a test that fails unmutated would make
# every mutant look caught.
# cargo-mutants doesn't follow include!, and build.rs re-tangles, so this
# tangles into a scratch copy with no build script, rooted at tangled/lib.rs
# and tangled/main.rs, with module paths from there. Tangled line N is line N of the
# Markdown, so tangled/x.rs:N is src/x.md:N. It never uses the real target/.
# Only the integration mode's run.py takes the integration lock, one
# mutant at a time (and --in-place allows only one job: no -j). Report:
# $OUT/report.txt.
set -euf
die() { echo "tests/mutants.sh: $*" >&2; exit 2; }
prev=
for a; do
  case $a in --baseline=skip) die "--baseline=skip is refused: a test failing unmutated would make every mutant look caught";; esac
  [ "$prev" = --baseline ] && [ "$a" = skip ] && die "--baseline skip is refused: a test failing unmutated would make every mutant look caught"
  prev=$a
done
repo=$(cd "$(dirname "$0")/.." && pwd)
OUT=${MUTANTS_OUT:-${TMPDIR:-/tmp}/untitled-mutants}
copy=$OUT/crate
export CARGO_TARGET_DIR=$copy/target
trap 'rm -rf "$CARGO_TARGET_DIR" "$OUT/tangler" "$OUT/base"' EXIT
rm -rf "$copy" "$OUT/mutants.out" "$OUT/report.txt" && mkdir -p "$copy"

cp -r "$repo/src" "$repo/.cargo" "$repo/Cargo.lock" "$copy/"
sed -e 's#src/roots/#tangled/#' -e 's#^publish = false#&\nbuild = false\nautotests = false\nautoexamples = false#' \
    "$repo/Cargo.toml" > "$copy/Cargo.toml"
rustc --edition 2021 -o "$OUT/tangler" "$repo/build.rs"
CARGO_MANIFEST_DIR=$copy "$OUT/tangler" > /dev/null
rm -rf "$copy/src"
sed -i 's#\.\./tangled/##' "$copy/tangled/lib.rs" "$copy/tangled/main.rs"

if [ "${1:-}" = --integration ]; then
  [ $# -ge 2 ] || die "--integration needs a SCENARIO list (\"\" for main's unit tests only)"
  scenarios=$2; shift 2
  files="-f tangled/main.rs -f tangled/wrapper/*.rs -e tangled/wrapper/macos.rs -e tangled/wrapper/unix.rs"
  # main's unit tests (the binary's), then the scenarios. The `--` is as in
  # the library mode below; mutants_integration ignores its arguments.
  opts="--cargo-test-arg=--bins --cargo-test-arg=--test=mutants_integration --cargo-test-arg=--"
  # The dev profile's debug information stays, whatever the caller's
  # environment says: tests/test_hooks.rs, which run.py runs, finds the
  # plain binary's fields by their names in it.
  unset CARGO_PROFILE_DEV_DEBUG
  # What run.py builds and runs, and the test target that runs it: every
  # example in examples/ (run.py builds each one it uses), and test_hooks.
  cp -r "$repo/assets" "$repo/tests" "$repo/examples" "$copy/"
  printf '[[test]]\nname = "mutants_integration"\npath = "tests/support/mutants-integration.rs"\nharness = false\n%s\n' \
    '[[test]]
name = "test_hooks"' >> "$copy/Cargo.toml"
  find "$repo/examples" -maxdepth 1 -name '*.rs' | sort | sed 's#.*/\(.*\)\.rs$#[[example]]\nname = "\1"#' >> "$copy/Cargo.toml"
  if [ -z "$scenarios" ]; then
    export MUTANTS_TEST_CMD=true
  else
    # A run.py without its own run slots is wrapped in the lock its callers use.
    lock=; grep -q '^SLOTS' "$repo/tests/integration/run.py" || lock="flock /home/claude/.ub-integration.lock"
    export MUTANTS_TEST_CMD="$lock python3 tests/integration/run.py $scenarios"
  fi
else
  # The library's tests don't need debug information.
  export CARGO_PROFILE_DEV_DEBUG=0
  # Only the library: no binary to build for each mutant. wrapper/unix.rs is
  # the viewer's, and blocklist.rs the converter (viewer::blocklist), both
  # compiled into the library.
  files="-f tangled/ui.rs -f tangled/viewer.rs -f tangled/wrapper/unix.rs -f tangled/blocklist.rs"
  sed -i '/^\[\[bin\]\]/,/^$/d' "$copy/Cargo.toml"
  # The full-list test reads tests/blocklists/ beside Cargo.toml. It is the
  # only ignored test wanted: the losses measurement checks nothing, and the
  # rest of the code's ignored tests (ui's, ignored for a gate such as G15)
  # aren't the converter's and may fail, which would stop the baseline.
  lists=$repo/tests/blocklists
  for f in easylist.txt easyprivacy.txt old.combined.json old.each.jsonl; do
    [ -s "$lists/$f" ] || die "$lists/$f is empty or missing: run tests/blocklists.sh EASYLIST.txt EASYPRIVACY.txt first"
  done
  mkdir -p "$copy/tests" && cp -r "$lists" "$copy/tests/"
  # The test binary's arguments go through --cargo-test-arg, after a `--`
  # of their own, so a caller's arguments after `--` follow them there.
  opts="--cargo-test-arg=--lib --cargo-test-arg=-- --cargo-test-arg=--include-ignored"
  opts="$opts --cargo-test-arg=--skip --cargo-test-arg=viewer::blocklist::tests::what_the_current_lists_lose"
  # Each ignored test outside the converter (its function after an
  # #[ignore], in any tangled file but blocklist's) is skipped by name.
  for t in $(find "$copy/tangled" -name '*.rs' ! -name 'blocklist*' -exec awk '
      /^[[:space:]]*#\[ignore/ { want = 1; next }
      want && /fn [A-Za-z0-9_]+/ { match($0, /fn [A-Za-z0-9_]+/); print substr($0, RSTART + 3, RLENGTH - 3); want = 0 }' {} +); do
    opts="$opts --cargo-test-arg=--skip --cargo-test-arg=tests::$t"
  done
fi
if [ "${1:-}" = --in-diff ]; then
  [ $# -ge 2 ] || die "--in-diff needs a BASE-REV"
  # Diff the tangled forms: prose lines are blank there, and cargo-mutants
  # checks the diff's lines against the tree it mutates.
  rm -rf "$OUT/base" && mkdir "$OUT/base"
  git -C "$repo" archive "$2" src | tar -x -C "$OUT/base"
  CARGO_MANIFEST_DIR=$OUT/base "$OUT/tangler" > /dev/null
  (cd "$OUT" && git diff --no-index --no-prefix base/tangled crate/tangled) |
    sed -E 's# base/tangled/# a/tangled/#; s# crate/tangled/# b/tangled/#' > "$OUT/diff"
  shift 2; opts="$opts --in-diff $OUT/diff"
fi
cd "$copy"
status=0
# $opts is split into words (no glob: set -f): no word in it, $OUT
# included, may hold a space.
nice cargo mutants --in-place --no-shuffle -o "$OUT" $files $opts "$@" || status=$?

m=$OUT/mutants.out
{ for k in caught missed timeout unviable; do printf '%s %s\n' "$k" "$(cat "$m/$k.txt" 2>/dev/null | wc -l)"; done
  echo "missed, by source line:"
  sed -E 's#^tangled/(.*)\.rs:#src/\1.md:#' "$m/missed.txt" 2>/dev/null || true
  echo "cargo mutants exit status: $status"; } > "$OUT/report.txt"
cat "$OUT/report.txt"
exit "$status"
