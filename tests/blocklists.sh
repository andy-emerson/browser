#!/bin/sh
# The full-list check of the block-list converter (src/blocklist.tests.md,
# "The current lists"). Usage:
#   tests/blocklists.sh EASYLIST.txt EASYPRIVACY.txt
# Copies the two lists into tests/blocklists/ (git-ignored), converts each
# with Brave's adblock 0.13.5, the crate the converter was taken from, to
# write the reference rules beside them, and both as one, then runs the
# ignored test that converts each list, and both together, with ours and
# compares the rules. That test writes
# each list's converted full regular expressions beside them
# (NAME.regexes.jsonl), and our rules for both together, as the browser
# converts them (combined.ours.json): tests/blocklists_regexes.py then
# checks that each full regular expression's expressions match what the
# filter does, on sampled addresses, and tests/blocklists_webkit.py
# compiles every expression of our rules (url-filter, if-top-url,
# unless-top-url) with WebKitGTK, failing on any it refuses. Needs
# python3-gi with WebKitGTK 4.1's bindings (gir1.2-webkit2-4.1); no
# display.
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
# Both lists as one, one after the other with a line break between, as the
# test joins them, so that what one list's filters do to the other's
# (a hiding exception, #@#, of one for the other's hiding) is compared too.
{ cat "$dir/easylist.txt"; printf '\n'; cat "$dir/easyprivacy.txt"; } \
  | "$work/target/release/brave-reference" > "$dir/combined.json"
unset CARGO_TARGET_DIR
# By its exact name, and only if exactly that one test ran and passed: a
# renamed test would otherwise run nothing and pass. (sh has no pipefail,
# so the log, not cargo's status, is what is checked.)
# What the test writes is cleared first, and afterwards must be exactly
# what the checks below read, so that a file nothing reads is found.
cd "$repo"
ls "$dir" | grep -E '\.(regexes\.jsonl|ours\.json)$' | while read -r f; do rm -f "$dir/$f"; done
cargo test --lib viewer::blocklist::tests::the_current_lists_convert_as_brave_does -- --ignored --exact --nocapture \
  | tee "$work/test.log"
grep -q '^test result: ok\. 1 passed; 0 failed' "$work/test.log" || { echo "the full-list test didn't run exactly once" >&2; exit 1; }
written=$(ls "$dir" | grep -E '\.(regexes\.jsonl|ours\.json)$' | tr '\n' ' ')
[ "$written" = "combined.ours.json easylist.regexes.jsonl easyprivacy.regexes.jsonl " ] \
  || { echo "the full-list test wrote $written, not what the checks read" >&2; exit 1; }
python3 -I "$repo/tests/blocklists_regexes.py" "$dir/easylist.regexes.jsonl" "$dir/easyprivacy.regexes.jsonl" \
  || { echo "an expression of the converted full regular expressions doesn't match what its filter does" >&2; exit 1; }
# The first Python that can load WebKitGTK's bindings ($PYTHON first, if
# set), as tests/measure/blocklist-losses.sh finds it.
py=
for p in ${PYTHON:-} python3 /usr/bin/python3 python3.13 python3.12 python3.11; do
  if command -v "$p" >/dev/null && "$p" -I -c "import gi; gi.require_version('WebKit2', '4.1')" 2>/dev/null; then
    py=$p; break
  fi
done
[ -n "$py" ] || { echo "no python3 here loads WebKitGTK 4.1's bindings (python3-gi, gir1.2-webkit2-4.1)" >&2; exit 1; }
"$py" -I "$repo/tests/blocklists_webkit.py" "$dir/combined.ours.json" \
  || { echo "WebKit refused an expression of our rules" >&2; exit 1; }
