#!/bin/sh
# Mutation testing of the library (ui, viewer) with its unit tests only.
# Usage: tests/mutants.sh [--in-diff BASE-REV] [CARGO-MUTANTS-ARGS...]
# --in-diff: only code changed since BASE-REV (as in `git diff BASE-REV`).
# cargo-mutants doesn't follow include!, and build.rs re-tangles, so this
# tangles into a scratch copy with no build script and no binary, rooted at
# a lib.rs naming tangled/ui.rs and tangled/viewer.rs. Tangled line N is
# line N of the Markdown, so tangled/x.rs:N is src/x.md:N. It never uses
# the real target/ or the integration lock. Report: $OUT/report.txt.
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
OUT=${MUTANTS_OUT:-${TMPDIR:-/tmp}/untitled-mutants}
copy=$OUT/crate
export CARGO_TARGET_DIR=$copy/target
trap 'rm -rf "$CARGO_TARGET_DIR" "$OUT/tangler" "$OUT/base"' EXIT
rm -rf "$copy" "$OUT/mutants.out" && mkdir -p "$copy"

cp -r "$repo/src" "$repo/.cargo" "$repo/Cargo.lock" "$copy/"
sed -e 's#src/roots/lib.rs#lib.rs#' -e 's#^publish = false#&\nbuild = false#' \
    -e '/^\[\[bin\]\]/,/^$/d' "$repo/Cargo.toml" > "$copy/Cargo.toml"
rustc --edition 2021 -o "$OUT/tangler" "$repo/build.rs"
CARGO_MANIFEST_DIR=$copy "$OUT/tangler" > /dev/null
rm -rf "$copy/src"
sed 's#\.\./tangled/#tangled/#' "$copy/tangled/lib.rs" > "$copy/lib.rs"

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
nice cargo mutants --in-place --no-shuffle -o "$OUT" "$@" -- --lib || status=$?

m=$OUT/mutants.out
{ for k in caught missed timeout unviable; do printf '%s %s\n' "$k" "$(cat "$m/$k.txt" 2>/dev/null | wc -l)"; done
  echo "missed, by source line:"
  sed -E 's#^tangled/(.*)\.rs:#src/\1.md:#' "$m/missed.txt" 2>/dev/null || true
  echo "cargo mutants exit status: $status"; } > "$OUT/report.txt"
cat "$OUT/report.txt"
exit "$status"
