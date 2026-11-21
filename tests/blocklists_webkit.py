#!/usr/bin/env python3
"""Whether WebKit compiles every expression the converter writes for a
list's full regular expressions (`/.../` filters; src/blocklist.md, "Full
regular expressions"). Part of the full-list check (tests/blocklists.sh).

WebKit refuses a whole rule set if one rule's `url-filter` is outside its
subset (a reversed class range, `[z-a]`, among others), so one expression
it refuses would leave the browser with no rules at all. Each expression
is compiled here on its own, as a block rule, with WebKitGTK's own
compiler (UserContentFilterStore), and every refusal is printed with its
filter and WebKit's message.

Linux only (WebKitGTK 4.1's GObject bindings: python3-gi,
gir1.2-webkit2-4.1). No display is needed. Usage:

    python3 -I tests/blocklists_webkit.py REGEXES.jsonl ...

where each line of a REGEXES.jsonl is one converted filter,
{"line": the filter as written, "exprs": [its expressions]}, as the
full-list test writes it. Prints one JSON object; exits 1 if WebKit
refused any expression, or if the files have no filters between them (so
an empty input can't pass). The store is a temporary folder that is deleted.
"""
import json
import shutil
import sys
import tempfile

import gi

gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, WebKit2  # noqa: E402


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    folder = tempfile.mkdtemp(prefix="blocklists-webkit-")
    store = WebKit2.UserContentFilterStore.new(folder)
    loop = GLib.MainLoop()

    def refusal(expression):
        answer = {}

        def done(s, result):
            try:
                s.save_finish(result)
            except GLib.Error as e:
                answer["error"] = e.message
            loop.quit()

        rule = {"trigger": {"url-filter": expression}, "action": {"type": "block"}}
        store.save("one", GLib.Bytes.new(json.dumps([rule]).encode()), None, done)
        loop.run()
        return answer.get("error")

    report = {"webkitgtk": "%d.%d.%d" % (WebKit2.get_major_version(), WebKit2.get_minor_version(),
                                          WebKit2.get_micro_version())}
    failed = False
    total = 0
    try:
        for path in sys.argv[1:]:
            with open(path) as f:
                filters = [json.loads(line) for line in f if line.strip()]
            expressions = list(dict.fromkeys(e for f in filters for e in f["exprs"]))
            refused = []
            for e in expressions:
                error = refusal(e)
                if error is not None:
                    line = next(f["line"] for f in filters if e in f["exprs"])
                    refused.append({"filter": line, "expression": e, "error": error})
            report[path.rsplit("/", 1)[-1]] = {"filters": len(filters), "expressions": len(expressions),
                                                "refused": refused}
            failed = failed or bool(refused)
            total += len(filters)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print(json.dumps(report, indent=1))
    return 1 if failed or total == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
