#!/bin/sh
# What WebKit's rules can't do with EasyList and EasyPrivacy (D102's
# measurement; docs/measurements/measurements-m4.md). Linux. Usage, from anywhere:
#   tests/measure/blocklist-losses.sh EASYLIST.txt EASYPRIVACY.txt
#
# 1. The converter's half: copies the two lists into tests/blocklists/
#    (git-ignored, as tests/blocklists.sh does) and runs the ignored
#    measurement in src/blocklist.tests.md ("What the lists lose"), which
#    prints every line counted by what became of it and writes each list's
#    converted rules beside it.
# 2. WebKit's half: tests/measure/webkit_skips.py compiles each converted
#    rule on its own with WebKitGTK and counts the ones it skips.
#
# Prints both as JSON. Needs cargo, and python3-gi with WebKitGTK 4.1's
# bindings (gir1.2-webkit2-4.1) for step 2. The rules and the log it writes
# in tests/blocklists/ are deleted at the end; the lists' copies stay, as
# tests/blocklists.sh leaves them (that folder is git-ignored).
set -euf
[ $# -eq 2 ] || { echo "usage: $0 EASYLIST.txt EASYPRIVACY.txt" >&2; exit 2; }
repo=$(cd "$(dirname "$0")/../.." && pwd)
dir=$repo/tests/blocklists
mkdir -p "$dir"
cp "$1" "$dir/easylist.txt"
cp "$2" "$dir/easyprivacy.txt"
trap 'rm -f "$dir/easylist.rules.json" "$dir/easyprivacy.rules.json" "$dir/losses.log"' EXIT
export CARGO_INCREMENTAL=0
cd "$repo"
# Release, so that it shares the build tests/measure/compile_time.py uses.
# Checked by the log, as tests/blocklists.sh does: exactly this test, passed.
cargo test --release --lib viewer::blocklist::tests::what_the_current_lists_lose -- --ignored --exact --nocapture \
  > "$dir/losses.log"
grep -q '^test result: ok\. 1 passed; 0 failed' "$dir/losses.log" || { cat "$dir/losses.log" >&2; exit 1; }
echo "== the converter (counts by what became of each line)"
sed -n 's/^LOSSES //p' "$dir/losses.log"
echo "== WebKit (each rule compiled on its own)"
# The first Python that can load WebKitGTK's bindings ($PYTHON first, if
# set): on some machines the default python3 isn't the one gi was built for.
py=
for p in ${PYTHON:-} python3 /usr/bin/python3 python3.13 python3.12 python3.11; do
  if command -v "$p" >/dev/null && "$p" -I -c "import gi; gi.require_version('WebKit2', '4.1')" 2>/dev/null; then
    py=$p; break
  fi
done
[ -n "$py" ] || { echo "no python3 here loads WebKitGTK 4.1's bindings (python3-gi, gir1.2-webkit2-4.1)" >&2; exit 1; }
"$py" -I "$repo/tests/measure/webkit_skips.py" "$dir/easylist.rules.json" "$dir/easyprivacy.rules.json"
