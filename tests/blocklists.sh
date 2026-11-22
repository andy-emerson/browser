#!/bin/sh
# The full-list check of the block-list converter (src/blocklist.tests.md,
# "The current lists"). Usage:
#   tests/blocklists.sh EASYLIST.txt EASYPRIVACY.txt
# Copies the two lists into tests/blocklists/ (git-ignored), converts them
# with the converter before ours (src/blocklist.md at commit $REFERENCE,
# the one taken from Brave's adblock-rust, replaced in T24), to write its
# rules beside them: for both lists as one (old.combined.json) and for each
# line alone (old.each.jsonl). Then runs the ignored test that converts
# them with ours, checks both lists are within WebKit's cap, and checks
# that every rule that differs from the old one's differs for a named
# reason; it writes the differences (differences.jsonl, and their counts
# by reason in differences.md, printed here), each list's converted full
# regular expressions (NAME.regexes.jsonl) and our rules for both together,
# as the browser converts them (combined.ours.json). tests/blocklists_regexes.py
# then checks that each full regular expression's expressions match what
# the filter does, on sampled addresses, and tests/blocklists_webkit.py
# compiles every expression of our rules (url-filter, if-top-url,
# unless-top-url) with WebKitGTK, failing on any it refuses. Needs git
# (the old converter comes from the repository's history), cargo, and
# python3-gi with WebKitGTK 4.1's bindings (gir1.2-webkit2-4.1); no
# display.
#
# The old converter is built in a scratch folder, deleted on exit: its
# Markdown is tangled by our own tangler (tangle/tangle.rs) and compiled
# with serde, serde_json and idna at the versions in our Cargo.lock, and
# nothing else. It is never part of the browser or its build. Cargo is
# tried offline first, so a machine that has the crates cached needs no
# network.
set -euf
[ $# -eq 2 ] || { echo "usage: $0 EASYLIST.txt EASYPRIVACY.txt" >&2; exit 2; }
REFERENCE=1070c7a
repo=$(cd "$(dirname "$0")/.." && pwd)
dir=$repo/tests/blocklists
work=${TMPDIR:-/tmp}/untitled-blocklists-reference
trap 'rm -rf "$work"' EXIT
rm -rf "$work" && mkdir -p "$dir" "$work/src"
cp "$1" "$dir/easylist.txt"
cp "$2" "$dir/easyprivacy.txt"

# The old converter, as a program: with two lists, their rules as one
# ({"blocking", "hiding"}); with --each, the rules of each line of its
# input alone, and the hiding-list rules of the line beside one hiding
# filter (an exception for pages is in the hiding list only when the list
# has hiding), one JSON object a line.
git -C "$repo" show "$REFERENCE:src/blocklist.md" > "$work/old_blocklist.md"
cp "$repo/Cargo.lock" "$work/Cargo.lock"
cat > "$work/Cargo.toml" <<EOF
[package]
name = "old-converter"
version = "0.0.0"
edition = "2021"
publish = false
[workspace]
[dependencies]
serde = { version = "1", features = ["derive"] }
serde_json = "1"
idna = "1"
[[bin]]
name = "tangle"
path = "src/tangle_main.rs"
[[bin]]
name = "old-converter"
path = "src/main.rs"
EOF
cat > "$work/src/tangle_main.rs" <<EOF
#[path = "$repo/tangle/tangle.rs"]
#[allow(dead_code)]
mod tangle;
fn main() {
    let args: Vec<String> = std::env::args().collect();
    let md = std::fs::read_to_string(&args[1]).expect("the old converter's Markdown");
    let (code, _) = tangle::tangle_file(std::path::Path::new("src/blocklist.md"), &md, None).expect("it tangles");
    std::fs::write(&args[2], code).expect("its Rust is written");
}
EOF
cat > "$work/src/main.rs" <<'EOF'
#[allow(dead_code, unused)]
#[path = "old_blocklist.rs"]
mod blocklist;
use std::io::BufRead;
fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().map(String::as_str) == Some("--each") {
        for line in std::io::stdin().lock().lines() {
            let line = line.expect("a line");
            let alone = blocklist::convert(&[&line]);
            let beside = blocklist::convert(&[&line, "##.t24-hiding"]);
            let beside: Vec<serde_json::Value> = beside
                .hiding
                .iter()
                .map(|r| serde_json::to_value(r).expect("a rule"))
                .filter(|r| r["action"]["selector"] != ".t24-hiding")
                .collect();
            println!("{}", serde_json::json!({"line": line, "blocking": alone.blocking, "hiding": alone.hiding, "hiding_beside": beside}));
        }
        return;
    }
    let texts: Vec<String> =
        args.iter().map(|f| String::from_utf8_lossy(&std::fs::read(f).expect("a list")).into_owned()).collect();
    let lists: Vec<&str> = texts.iter().map(String::as_str).collect();
    let rules = blocklist::convert(&lists);
    println!("{}", serde_json::json!({"blocking": rules.blocking, "hiding": rules.hiding}));
}
EOF
# Built in the scratch folder whatever CARGO_TARGET_DIR says, which is
# left for the browser's own build below.
build() { (cd "$work" && export CARGO_TARGET_DIR="$work/target" && { cargo build --release --quiet --offline --bin "$1" || cargo build --release --quiet --bin "$1"; }); }
build tangle
"$work/target/release/tangle" "$work/old_blocklist.md" "$work/src/old_blocklist.rs"
build old-converter
"$work/target/release/old-converter" "$dir/easylist.txt" "$dir/easyprivacy.txt" > "$dir/old.combined.json"
# Both lists' lines, one after the other, as the test reads them.
{ cat "$dir/easylist.txt"; printf '\n'; cat "$dir/easyprivacy.txt"; } \
  | "$work/target/release/old-converter" --each > "$dir/old.each.jsonl"
# By its exact name, and only if exactly that one test ran and passed: a
# renamed test would otherwise run nothing and pass. (sh has no pipefail,
# so the log, not cargo's status, is what is checked.)
# What the test writes is cleared first, and afterwards must be exactly
# what the checks below read, so that a file nothing reads is found.
cd "$repo"
ls "$dir" | grep -E '\.(regexes\.jsonl|ours\.json)$|^differences\.' | while read -r f; do rm -f "$dir/$f"; done
cargo test --release --lib viewer::blocklist::tests::the_current_lists_against_the_old_converter -- --ignored --exact --nocapture \
  | tee "$work/test.log"
grep -q '^test result: ok\. 1 passed; 0 failed' "$work/test.log" || { echo "the full-list test didn't run exactly once" >&2; exit 1; }
written=$(ls "$dir" | grep -E '\.(regexes\.jsonl|ours\.json)$|^differences\.' | tr '\n' ' ')
[ "$written" = "combined.ours.json differences.jsonl differences.md easylist.regexes.jsonl easyprivacy.regexes.jsonl " ] \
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
