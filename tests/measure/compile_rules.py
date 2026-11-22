#!/usr/bin/env python3
"""How long WebKitGTK takes to compile converted rule lists, one whole
list at a time (the converter's compile-time figures, src/blocklist.md,
"The address"; T24).

Each file is either a rule set as tests/blocklists.sh writes the old
converter's (old.combined.json: {"blocking": [...], "hiding": [...]}), or
one list of rules as the full-list test writes ours (combined.ours.json:
the blocking list and then the hiding list, one after the other, split here
at the first hiding rule). Each list is compiled once with WebKitGTK's own
compiler (UserContentFilterStore), into a temporary store, and its rule
count, whether WebKit took it and the wall time are printed, one JSON
object a line. Run it on an idle machine: other work slows the compile.

Linux only (python3-gi with WebKitGTK 4.1's bindings, gir1.2-webkit2-4.1);
no display. The bindings are built for one Python version, which need not
be the first python3 on the PATH: run it with the one that loads them
(python3.12 on the machine T24 measured on; tests/blocklists.sh
finds it by trying each in turn). Usage, after tests/blocklists.sh has
written the files:

    python3.12 -I tests/measure/compile_rules.py tests/blocklists/old.combined.json tests/blocklists/combined.ours.json
"""
import json
import shutil
import sys
import tempfile
import time

import gi

gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, WebKit2  # noqa: E402


def lists_of(rules):
    if isinstance(rules, dict):
        return [(k, rules[k]) for k in ("blocking", "hiding") if rules.get(k)]
    first = next((i for i, r in enumerate(rules) if r["action"]["type"] == "css-display-none"), len(rules))
    return [(k, v) for k, v in (("blocking", rules[:first]), ("hiding", rules[first:])) if v]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    folder = tempfile.mkdtemp(prefix="compile-rules-")
    try:
        store = WebKit2.UserContentFilterStore.new(folder)
        loop = GLib.MainLoop()
        for path in sys.argv[1:]:
            with open(path) as f:
                rules = json.load(f)
            for name, rules_of_list in lists_of(rules):
                answer = {}

                def done(s, result):
                    try:
                        s.save_finish(result)
                        answer["ok"] = True
                    except GLib.Error as e:
                        answer["ok"] = e.message
                    loop.quit()

                start = time.monotonic()
                store.save(name, GLib.Bytes.new(json.dumps(rules_of_list).encode()), None, done)
                loop.run()
                print(json.dumps({"file": path, "list": name, "rules": len(rules_of_list), "compiled": answer["ok"],
                                  "seconds": round(time.monotonic() - start, 1)}))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main()
