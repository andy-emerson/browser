#!/bin/sh
# The full-list check of the block-list converter (src/blocklist.tests.md,
# "The current lists"). Usage:
#   tests/blocklists.sh EASYLIST.txt EASYPRIVACY.txt
# Copies the two lists into tests/blocklists/ (git-ignored), converts each
# with Brave's adblock 0.13.5, the crate the converter was taken from, to
# write the reference rules beside them, then runs the ignored test that
# converts each list with ours and compares the rules.
#
# Brave's crate is built in a scratch folder, deleted on exit; it is never
# part of the browser or its build. It is built as the converter's earlier
# probe built it (default features off, content-blocking on), with idna at
# the version in our Cargo.lock, so that only the converters differ. Cargo
# is tried offline first, so a machine that has the crates cached needs no
# network.
set -euf
[ $# -eq 2 ] || { echo "usage: $0 EASYLIST.txt EASYPRIVACY.txt" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/.." && pwd)
dir=$repo/tests/blocklists
work=${TMPDIR:-/tmp}/untitled-blocklists-reference
trap 'rm -rf "$work"' EXIT
rm -rf "$work" && mkdir -p "$dir" "$work/src"
cp "$1" "$dir/easylist.txt"
cp "$2" "$dir/easyprivacy.txt"

idna=$(sed -n '/^name = "idna"$/{n;s/^version = "\(.*\)"$/\1/p;}' "$repo/Cargo.lock")
[ -n "$idna" ] || { echo "no idna in Cargo.lock" >&2; exit 1; }
cat > "$work/Cargo.toml" <<EOF
[package]
name = "brave-reference"
version = "0.1.0"
edition = "2024"
publish = false

[dependencies]
adblock = { version = "=0.13.5", default-features = false, features = ["content-blocking"] }
idna = "=$idna"
serde_json = "1"
EOF
cat > "$work/src/main.rs" <<'EOF'
// Reads a filter list on stdin and prints Brave's content-blocking rules
// for it as JSON.
use adblock::lists::{FilterSet, ParseOptions};
use std::io::Read;
fn main() {
    let mut list = String::new();
    std::io::stdin().read_to_string(&mut list).expect("a list on stdin");
    let mut set = FilterSet::new(true);
    set.add_filter_list(list, ParseOptions::default());
    let (rules, _) = set.into_content_blocking().expect("debug mode");
    println!("{}", serde_json::to_string(&rules).expect("rules serialize"));
}
EOF
export CARGO_TARGET_DIR="$work/target" CARGO_INCREMENTAL=0
(cd "$work" && { cargo build --release --quiet --offline || cargo build --release --quiet; })
for name in easylist easyprivacy; do
  "$work/target/release/brave-reference" < "$dir/$name.txt" > "$dir/$name.json"
done
unset CARGO_TARGET_DIR
# By its exact name, and only if exactly that one test ran and passed: a
# renamed test would otherwise run nothing and pass. (sh has no pipefail,
# so the log, not cargo's status, is what is checked.)
cd "$repo"
cargo test --lib viewer::blocklist::tests::the_current_lists_convert_as_brave_does -- --ignored --exact --nocapture \
  | tee "$work/test.log"
grep -q '^test result: ok\. 1 passed; 0 failed' "$work/test.log" || { echo "the full-list test didn't run exactly once" >&2; exit 1; }
