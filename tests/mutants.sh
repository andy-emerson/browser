#!/bin/sh
# Mutation testing. Usage:
#   tests/mutants.sh [--integration "SCENARIO..."] [--in-diff BASE-REV] [CARGO-MUTANTS-ARGS...]
# By default it mutates the library (ui, viewer with wrapper/unix) and runs
# its unit tests. --integration mutates main and the Linux wrapper instead, and each
# mutant's test is tests/integration/run.py SCENARIO... (failing on any
# FAIL), through tests/support/mutants-integration.rs. --in-diff keeps only
# code changed since BASE-REV (as in `git diff BASE-REV`).
# cargo-mutants doesn't follow include!, and build.rs re-tangles, so this
# tangles into a scratch copy with no build script, rooted at tangled/lib.rs
# and tangled/main.rs, with module paths from there. Tangled line N is line N of the
# Markdown, so tangled/x.rs:N is src/x.md:N. It never uses the real target/.
# Only the integration mode's run.py takes the integration lock, one
# mutant at a time. Report: $OUT/report.txt.
set -euf
repo=$(cd "$(dirname "$0")/.." && pwd)
OUT=${MUTANTS_OUT:-${TMPDIR:-/tmp}/untitled-mutants}
copy=$OUT/crate
export CARGO_TARGET_DIR=$copy/target CARGO_PROFILE_DEV_DEBUG=0
trap 'rm -rf "$CARGO_TARGET_DIR" "$OUT/tangler" "$OUT/base"' EXIT
rm -rf "$copy" "$OUT/mutants.out" && mkdir -p "$copy"

cp -r "$repo/src" "$repo/.cargo" "$repo/Cargo.lock" "$copy/"
sed -e 's#src/roots/#tangled/#' -e 's#^publish = false#&\nbuild = false\nautotests = false\nautoexamples = false#' \
    "$repo/Cargo.toml" > "$copy/Cargo.toml"
rustc --edition 2021 -o "$OUT/tangler" "$repo/build.rs"
CARGO_MANIFEST_DIR=$copy "$OUT/tangler" > /dev/null
rm -rf "$copy/src"
sed -i 's#\.\./tangled/##' "$copy/tangled/lib.rs" "$copy/tangled/main.rs"

if [ "${1:-}" = --integration ]; then
  files="-f tangled/main.rs -f tangled/wrapper/*.rs -e tangled/wrapper/macos.rs -e tangled/wrapper/unix.rs" tests=--test=mutants_integration
  # What run.py builds and runs, and the test target that runs it.
  cp -r "$repo/assets" "$repo/tests" "$repo/examples" "$copy/"
  printf '[[test]]\nname = "mutants_integration"\npath = "tests/support/mutants-integration.rs"\nharness = false\n%s\n' \
    '[[test]]
name = "test_hooks"
[[example]]
name = "spike_pane_drag"' >> "$copy/Cargo.toml"
  # A run.py without its own run slots is wrapped in the lock its callers use.
  lock=; grep -q '^SLOTS' "$repo/tests/integration/run.py" || lock="flock /home/claude/.ub-integration.lock"
  export MUTANTS_TEST_CMD="$lock python3 tests/integration/run.py $2"
  shift 2
else
  # Only the library: no binary to build for each mutant. wrapper/unix.rs is
  # the viewer's, compiled into the library.
  files="-f tangled/ui.rs -f tangled/viewer.rs -f tangled/wrapper/unix.rs" tests=--lib
  sed -i '/^\[\[bin\]\]/,/^$/d' "$copy/Cargo.toml"
fi
if [ "${1:-}" = --in-diff ]; then
  # Diff the tangled forms: prose lines are blank there, and cargo-mutants
  # checks the diff's lines against the tree it mutates.
  rm -rf "$OUT/base" && mkdir "$OUT/base"
  git -C "$repo" archive "$2" src | tar -x -C "$OUT/base"
  CARGO_MANIFEST_DIR=$OUT/base "$OUT/tangler" > /dev/null
  (cd "$OUT" && git diff --no-index --no-prefix base/tangled crate/tangled) |
    sed -E 's# base/tangled/# a/tangled/#; s# crate/tangled/# b/tangled/#' > "$OUT/diff"
  shift 2; set -- --in-diff "$OUT/diff" "$@"
fi
cd "$copy"
status=0
nice cargo mutants --in-place --no-shuffle -o "$OUT" $files --cargo-test-arg=$tests "$@" || status=$?

m=$OUT/mutants.out
{ for k in caught missed timeout unviable; do printf '%s %s\n' "$k" "$(cat "$m/$k.txt" 2>/dev/null | wc -l)"; done
  echo "missed, by source line:"
  sed -E 's#^tangled/(.*)\.rs:#src/\1.md:#' "$m/missed.txt" 2>/dev/null || true
  echo "cargo mutants exit status: $status"; } > "$OUT/report.txt"
cat "$OUT/report.txt"
exit "$status"
