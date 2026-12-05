#!/usr/bin/env python3
"""Which converted rules WebKit skips while compiling (D102's measurement,
docs/measurements/measurements-m4.md).

WebKit skips some rules without refusing the set: a `css-display-none`
rule whose selector its CSS parser rejects is dropped, "to be
backwards-compatible" (WebKit's ContentExtensionParser.cpp, loadAction),
and the rest compile. Nothing reports which. So each rule is compiled
here on its own, with WebKitGTK's own compiler (UserContentFilterStore):
a rule WebKit skips leaves an empty set, which WebKit refuses as "Empty
extension.", and any other refusal is counted with its message. The
selectors of the skipped rules are then sorted by the first pseudo-class
they use that isn't standard CSS (the procedural ones of AdBlock Plus,
uBlock Origin and AdGuard), or else by `:has()` inside `:has()`, which
CSS doesn't allow, so the counts say what kind of rule is lost.

Linux only (WebKitGTK 4.1's GObject bindings: python3-gi,
gir1.2-webkit2-4.1). No display is needed. Usage:

    python3 -I tests/measure/webkit_skips.py RULES.json ...

where each RULES.json is a converted list, as the converter's measurement
writes it (tests/measure/blocklist-losses.sh). Prints one JSON object.
The store is a temporary folder that is deleted.
"""
import collections
import json
import re
import shutil
import sys
import tempfile

import gi

gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, WebKit2  # noqa: E402

# Pseudo-classes and pseudo-elements of standard CSS that a list's selectors
# use; any other name is counted as a kind of its own.
STANDARD = {
    "not", "is", "where", "has", "nth-child", "nth-of-type", "nth-last-child", "nth-last-of-type",
    "first-child", "last-child", "only-child", "first-of-type", "last-of-type", "only-of-type",
    "empty", "root", "hover", "focus", "visited", "link", "checked", "disabled", "enabled",
    "before", "after", "lang", "target", "active", "any-link", "placeholder-shown", "first-line",
    "first-letter", "selection", "focus-within", "focus-visible", "required", "optional",
    "read-only", "read-write", "default", "indeterminate", "valid", "invalid", "scope", "dir",
    "matches", "-webkit-any", "defined", "autofill",
}
# A colon escaped with a backslash is part of a class name (`.md\:block`).
PSEUDO = re.compile(r"(?<!\\)::?(-?[a-zA-Z][a-zA-Z0-9-]*)")
QUOTED = re.compile(r'"[^"]*"|\'[^\']*\'')
NESTED_HAS = re.compile(r":has\([^()]*:has\(")


def kind_of(selector):
    """The first non-standard pseudo-class, outside quoted strings (whose
    colons aren't pseudo-classes), or else nested `:has()`."""
    bare = QUOTED.sub('""', selector)
    for m in PSEUDO.finditer(bare):
        if m.group(1).lower() not in STANDARD:
            return ":" + m.group(1).lower()
    if NESTED_HAS.search(bare):
        return ":has() inside :has()"
    return "(no non-standard pseudo-class)"


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    folder = tempfile.mkdtemp(prefix="webkit-skips-")
    store = WebKit2.UserContentFilterStore.new(folder)
    loop = GLib.MainLoop()

    def compile_alone(rule):
        answer = {}

        def done(s, result):
            try:
                s.save_finish(result)
                answer["ok"] = True
            except GLib.Error as e:
                answer["error"] = e.message
            loop.quit()

        store.save("one", GLib.Bytes.new(json.dumps([rule]).encode()), None, done)
        loop.run()
        return answer

    report = {"webkitgtk": "%d.%d.%d" % (WebKit2.get_major_version(), WebKit2.get_minor_version(),
                                          WebKit2.get_micro_version())}
    try:
        for path in sys.argv[1:]:
            with open(path) as f:
                rules = json.load(f)
            by_type = collections.Counter(r["action"]["type"] for r in rules)
            skipped = collections.Counter()
            errors = collections.Counter()
            kinds = collections.Counter()
            examples = collections.defaultdict(list)
            for rule in rules:
                answer = compile_alone(rule)
                if answer.get("ok"):
                    continue
                typ = rule["action"]["type"]
                if answer.get("error") == "Empty extension.":
                    skipped[typ] += 1
                    if typ == "css-display-none":
                        k = kind_of(rule["action"]["selector"])
                        kinds[k] += 1
                        if len(examples[k]) < 3:
                            examples[k].append(rule["action"]["selector"][:120])
                else:
                    errors[f"{typ}: {answer.get('error')}"] += 1
            report[path.rsplit("/", 1)[-1]] = {
                "rules": len(rules),
                "rules_by_action": dict(by_type),
                "skipped_by_webkit_by_action": dict(skipped),
                "refused_alone": dict(errors),
                "skipped_selectors_by_kind": dict(kinds.most_common()),
                "examples": dict(examples),
            }
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    sys.exit(main())
