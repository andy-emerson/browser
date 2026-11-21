#!/usr/bin/env python3
"""Whether the expressions the converter writes for a list's full regular
expressions (`/.../` filters; src/blocklist.md, "Full regular expressions")
match what the filters do. Part of the full-list check
(tests/blocklists.sh).

For each converted filter, the original (a JavaScript regular expression,
read without regard to case unless the filter has `$match-case`) and the
union of its expressions (WebKit's subset, which Python's `re` reads the
same way) are asked about the same addresses: addresses sampled from the
original and from each expression, then each mutated (a character taken
out, put in or changed) three times. Every address must get the same
answer from both. The sampling is seeded, so a run repeats.

Python's `re` stands in for JavaScript's here; the two differ on syntax
the converter refuses (an empty class, `[]`, for one), so for what
converts they agree. It reads the original, so a filter whose syntax
Python's `re` doesn't take fails here, named.

Usage:

    python3 -I tests/blocklists_regexes.py REGEXES.jsonl ...

where each line of a REGEXES.jsonl is one converted filter, {"line",
"exprs", "match_case"}, as the full-list test writes it. Prints a line per
filter that differs (with up to three of its addresses) and one JSON
object of counts; exits 1 if any address differs, or if the files have no
filters between them.
"""
import json
import random
import re
import sys

import re._constants as C
import re._parser as sre_parse

ALPHA = "abcdefghijklmnopqrstuvwxyz0123456789-._/:?=&%@,~"
TRIES_PER_ORIGINAL = 400
TRIES_PER_EXPRESSION = 60
MUTATIONS = 3


def sample(tree, out):
    """Appends to `out` a string the parsed pattern `tree` matches."""
    for op, av in tree:
        if op is C.LITERAL:
            out.append(chr(av))
        elif op is C.ANY:
            out.append(random.choice(ALPHA))
        elif op is C.IN:
            negated = any(o is C.NEGATE for o, _ in av)

            def ok(ch):
                hit = False
                for o, a in av:
                    if o is C.LITERAL and ord(ch) == a:
                        hit = True
                    elif o is C.RANGE and a[0] <= ord(ch) <= a[1]:
                        hit = True
                    elif o is C.CATEGORY:
                        if a is C.CATEGORY_DIGIT and ch.isdigit():
                            hit = True
                        if a is C.CATEGORY_WORD and (ch.isalnum() or ch == "_"):
                            hit = True
                return hit != negated

            candidates = [c for c in ALPHA + "ABCXYZ" if ok(c)]
            if candidates:
                out.append(random.choice(candidates))
        elif op in (C.MAX_REPEAT, C.MIN_REPEAT):
            lo, hi, sub = av
            hi = min(hi, lo + 4) if hi != C.MAXREPEAT else lo + random.choice([0, 1, 3, 8])
            for _ in range(random.randint(lo, hi)):
                sample(sub, out)
        elif op is C.SUBPATTERN:
            sample(av[-1], out)
        elif op is C.BRANCH:
            sample(random.choice(av[1]), out)
        elif op is C.AT:
            pass
        elif op is C.CATEGORY:
            out.append("5")
        else:
            raise ValueError(f"no sampling for {op}")


def address(pattern, flags):
    """An address the pattern matches, with something before and after it
    where the pattern isn't anchored there."""
    out = []
    sample(sre_parse.parse(pattern, flags), out)
    s = "".join(out)
    if not pattern.startswith("^"):
        s = random.choice(["", "https://x.test/?u=", "http://a.b/"]) + s
    if not pattern.endswith("$"):
        s += random.choice(["", "/x", "?q=1", "abc"])
    return s


def mutate(s):
    s = list(s)
    for _ in range(random.randint(1, 3)):
        k = random.randrange(len(s) + 1)
        r = random.random()
        if r < 0.33 and s:
            s.pop(min(k, len(s) - 1))
        elif r < 0.66:
            s.insert(k, random.choice(ALPHA))
        elif s:
            s[min(k, len(s) - 1)] = random.choice(ALPHA)
    return "".join(s)


def source(line):
    """The regular expression of a `/.../` filter line, without `@@`, its
    slashes and its options."""
    body = line[2:] if line.startswith("@@") else line
    if "$" in body and body.rindex("$") > body.rindex("/"):
        body = body[: body.rindex("$")]
    return body[1 : body.rindex("/")]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    random.seed(7)
    report = {}
    differing_filters = 0
    total_filters = 0
    for path in sys.argv[1:]:
        with open(path) as f:
            filters = [json.loads(line) for line in f if line.strip()]
        addresses = differing = 0
        for d in filters:
            flags = re.ASCII | (0 if d.get("match_case") else re.IGNORECASE)
            src = source(d["line"])
            try:
                original = re.compile(src, flags)
            except re.error as e:
                print(f"unreadable original: {d['line']}: {e}")
                differing_filters += 1
                continue
            exprs = list(dict.fromkeys(d["exprs"]))
            ours = [re.compile(e, flags) for e in exprs]
            urls = [address(src, flags) for _ in range(TRIES_PER_ORIGINAL)]
            for e in exprs:
                urls += [address(e, flags) for _ in range(TRIES_PER_EXPRESSION)]
            urls += [mutate(u) for u in urls for _ in range(MUTATIONS)]
            diff = [u for u in urls if bool(original.search(u)) != any(x.search(u) for x in ours)]
            addresses += len(urls)
            differing += len(diff)
            if diff:
                differing_filters += 1
                print(f"{len(diff)} of {len(urls)} addresses differ: {d['line']}")
                for u in diff[:3]:
                    print(f"    {u} (the filter matches: {bool(original.search(u))})")
        total_filters += len(filters)
        report[path.rsplit("/", 1)[-1]] = {"filters": len(filters), "addresses": addresses, "differing": differing}
    print(json.dumps(report))
    return 1 if differing_filters or total_filters == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
