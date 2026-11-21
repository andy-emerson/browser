#!/usr/bin/env python3
"""Whether WebKit compiles every regular expression the converter writes
(src/blocklist.md): each rule's `url-filter`, and each expression of its
`if-top-url` and `unless-top-url` (a filter's sites, `top_sites`). Part
of the full-list check (tests/blocklists.sh).

WebKit refuses a whole rule set if one expression is outside its subset
(a reversed class range, `[z-a]`, or a counted repeat, `a{2}`, among
others), so one expression it refuses would leave the browser with no
rules at all. Each distinct expression is compiled as a rule of its own
(a `url-filter` as a block's; a site expression as the `if-top-url` or
`unless-top-url` of a block for `.*`, where it was found) with WebKitGTK's
own compiler (UserContentFilterStore): all of one field's in one set, and
a set WebKit refuses is halved until the expressions it refuses are found
one by one. Every refusal is printed with its field, a rule it is in, and
WebKit's message.

The check is checked first (`self_test`): a `[z-a]` in each field, and a
`a{2}` in `unless-top-url`, must be refused and found among good ones, and
the good ones accepted.

Linux only (WebKitGTK 4.1's GObject bindings: python3-gi,
gir1.2-webkit2-4.1). No display is needed. Usage:

    python3 -I tests/blocklists_webkit.py RULES.json ...

where each RULES.json is a list of content-blocking rules, as the
full-list test writes ours (combined.ours.json: both lists converted
together, as the browser converts them). Prints one JSON object; exits 1
if the self-test fails, if WebKit refused any expression, or if the files
have no rules between them (so an empty input can't pass). The store is a
temporary folder that is deleted.
"""
import json
import shutil
import sys
import tempfile

import gi

gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, WebKit2  # noqa: E402

FIELDS = ("url-filter", "if-top-url", "unless-top-url")


def expressions(rules):
    """Each field's distinct expressions in `rules`, in order, each with
    the first rule it is in."""
    found = {field: {} for field in FIELDS}
    for rule in rules:
        trigger = rule.get("trigger", {})
        url = trigger.get("url-filter")
        if url is not None:
            found["url-filter"].setdefault(url, rule)
        for field in FIELDS[1:]:
            for e in trigger.get(field, []):
                found[field].setdefault(e, rule)
    return found


class Compiler:
    def __init__(self, folder):
        self.store = WebKit2.UserContentFilterStore.new(folder)
        self.loop = GLib.MainLoop()

    def error(self, rules):
        """WebKit's message refusing the rule set, or None if it compiles."""
        answer = {}

        def done(s, result):
            try:
                s.save_finish(result)
            except GLib.Error as e:
                answer["error"] = e.message
            self.loop.quit()

        self.store.save("one", GLib.Bytes.new(json.dumps(rules).encode()), None, done)
        self.loop.run()
        return answer.get("error")

    def refused(self, field, exprs):
        """The expressions of `exprs`, for `field`, that WebKit refuses,
        each with its message."""

        def rule(e):
            if field == "url-filter":
                return {"trigger": {"url-filter": e}, "action": {"type": "block"}}
            return {"trigger": {"url-filter": ".*", field: [e]}, "action": {"type": "block"}}

        out = []
        pending = [list(exprs)]
        while pending:
            part = pending.pop()
            if not part:
                continue
            error = self.error([rule(e) for e in part])
            if error is None:
                continue
            if len(part) == 1:
                out.append((part[0], error))
            else:
                pending += [part[: len(part) // 2], part[len(part) // 2 :]]
        return out


def self_test(compiler):
    problems = []
    good = {
        "url-filter": ["^[^:]+:(//)?([^/]+\\.)?ads\\.example", "/ad[^a-zA-Z0-9_.%-]"],
        "if-top-url": ["^(blob:)?[a-z][a-z0-9+.-]*://([^/?#]*@)?([^/:?#@]*\\.)?a\\.test\\.?(:[0-9]*)?[/?#]"],
        "unless-top-url": ["^(blob:)?[a-z][a-z0-9+.-]*://([^/?#]*@)?([^/:?#@]*\\.)?b\\.test\\.?(:[0-9]*)?$"],
    }
    bad = {"url-filter": ["[z-a]"], "if-top-url": ["[z-a]"], "unless-top-url": ["[z-a]", "a{2}"]}
    rules = [{"trigger": {"url-filter": e}, "action": {"type": "block"}} for e in good["url-filter"] + bad["url-filter"]]
    for field in FIELDS[1:]:
        rules += [{"trigger": {"url-filter": ".*", field: [e]}, "action": {"type": "block"}} for e in good[field] + bad[field]]
    found = expressions(rules)
    for field in FIELDS:
        refused = sorted(e for e, _ in compiler.refused(field, list(found[field])))
        if refused != sorted(bad[field]):
            problems.append(f"{field}: refused {refused}, not {sorted(bad[field])}")
    return problems


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    folder = tempfile.mkdtemp(prefix="blocklists-webkit-")
    report = {"webkitgtk": "%d.%d.%d" % (WebKit2.get_major_version(), WebKit2.get_minor_version(),
                                          WebKit2.get_micro_version())}
    failed = False
    total = 0
    try:
        compiler = Compiler(folder)
        problems = self_test(compiler)
        if problems:
            report["self-test"] = problems
            failed = True
        for path in sys.argv[1:]:
            with open(path) as f:
                rules = json.load(f)
            found = expressions(rules)
            entry = {"rules": len(rules)}
            for field in FIELDS:
                refused = compiler.refused(field, list(found[field]))
                entry[field] = {
                    "expressions": len(found[field]),
                    "refused": [{"expression": e, "rule": found[field][e], "error": m} for e, m in refused],
                }
                failed = failed or bool(refused)
            report[path.rsplit("/", 1)[-1]] = entry
            total += len(rules)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print(json.dumps(report, indent=1))
    return 1 if failed or total == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
