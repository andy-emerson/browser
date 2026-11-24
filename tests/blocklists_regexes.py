#!/usr/bin/env python3
r"""Whether the expressions the converter writes for a list's full regular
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

Python's `re` stands in for JavaScript's here, with `re.ASCII`, so that
`\d` and `\w` are ASCII, as in JavaScript. That
the two read the converted filters alike is assumed, not checked: they
differ on syntax the converter refuses (an empty class, `[]`, for one),
and on the syntax it accepts (characters and escapes, `.`, classes,
groups, `(?:`, `|`, repeats, `^` and `$` at the ends) no difference that
an address without line breaks could show is known. A filter whose
original Python's `re` can't read fails here, named.

The sampling is checked first (`self_test`): sampled addresses of a
negated class of one character (`[^/]`, which `re` parses as
`NOT_LITERAL`), of a wider one, and of `\d`, `\D`, `\w`, `\W`, `\s`
and `\S` must match their pattern, with and without regard to case. An
opcode with no sampling written fails the filter, named ("unsampled"),
rather than reading as an address that doesn't match.

Usage:

    python3 -I tests/blocklists_regexes.py REGEXES.jsonl ...

where each line of a REGEXES.jsonl is one converted filter, {"line",
"exprs", "match_case"}, as the full-list test writes it. Prints a line per
filter that differs (with up to three of its addresses) or couldn't be
checked, and one JSON object of counts; exits 1 if the self-test fails, if
any address differs or any filter couldn't be checked, or if the files
have no filters between them.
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


class Unsampled(Exception):
    """An opcode `sample` has no sampling for: a failure of this check,
    named, never read as an address that doesn't match."""


# The characters a class or `.` is sampled from: the address characters,
# capitals, and some that only a negated class or `\\W`, `\\s` or `\\S`
# would give.
POOL = ALPHA + "ABCXYZ_ \t^!#"

CATEGORIES = {
    C.CATEGORY_DIGIT: lambda ch: "0" <= ch <= "9",
    C.CATEGORY_NOT_DIGIT: lambda ch: not "0" <= ch <= "9",
    C.CATEGORY_WORD: lambda ch: ch.isascii() and (ch.isalnum() or ch == "_"),
    C.CATEGORY_NOT_WORD: lambda ch: not (ch.isascii() and (ch.isalnum() or ch == "_")),
    C.CATEGORY_SPACE: lambda ch: ch in " \t\n\r\f\v",
    C.CATEGORY_NOT_SPACE: lambda ch: ch not in " \t\n\r\f\v",
}


def in_class(items, ch, flags):
    """Whether `ch` is in the class whose parsed items are `items` (an
    `IN`'s), read as `re` reads it with `flags`: without regard to case
    under IGNORECASE, the case variants of `ch` are each tried before a
    `^` negates."""
    negated = False
    variants = {ch, ch.lower(), ch.upper()} if flags & re.IGNORECASE else {ch}
    hit = False
    for o, a in items:
        if o is C.NEGATE:
            negated = True
        elif o is C.LITERAL:
            hit = hit or any(ord(v) == a for v in variants)
        elif o is C.RANGE:
            hit = hit or any(a[0] <= ord(v) <= a[1] for v in variants)
        elif o is C.CATEGORY and a in CATEGORIES:
            hit = hit or any(CATEGORIES[a](v) for v in variants)
        else:
            raise Unsampled(f"no sampling for {o} {a} in a class")
    return hit != negated


def one_of(items, flags):
    candidates = [c for c in POOL if in_class(items, c, flags)]
    if not candidates:
        raise Unsampled(f"no character of the pool is in the class {items}")
    return random.choice(candidates)


def sample(tree, out, flags):
    """Appends to `out` a string the parsed pattern `tree` matches, as `re`
    reads it with `flags`. Raises Unsampled for an opcode it has no
    sampling for (every one the converter accepts has one)."""
    for op, av in tree:
        if op is C.LITERAL:
            out.append(chr(av))
        elif op is C.NOT_LITERAL:
            out.append(one_of([(C.NEGATE, None), (C.LITERAL, av)], flags))
        elif op is C.ANY:
            out.append(random.choice(ALPHA))
        elif op is C.IN:
            out.append(one_of(av, flags))
        elif op is C.CATEGORY:
            out.append(one_of([(C.CATEGORY, av)], flags))
        elif op in (C.MAX_REPEAT, C.MIN_REPEAT):
            lo, hi, sub = av
            hi = min(hi, lo + 4) if hi != C.MAXREPEAT else lo + random.choice([0, 1, 3, 8])
            for _ in range(random.randint(lo, hi)):
                sample(sub, out, flags)
        elif op is C.SUBPATTERN:
            sample(av[-1], out, flags)
        elif op is C.BRANCH:
            sample(random.choice(av[1]), out, flags)
        elif op is C.AT and av in (C.AT_BEGINNING, C.AT_END, C.AT_BEGINNING_STRING, C.AT_END_STRING):
            pass
        else:
            raise Unsampled(f"no sampling for {op} {av}")


def address(pattern, flags):
    """An address the pattern matches, with something before and after it
    where the pattern isn't anchored there."""
    out = []
    sample(sre_parse.parse(pattern, flags), out, flags)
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


SELF_TESTS = ["ads[^/]x", "ads[^/a]x", r"a\Wb", r"a\Db", r"a\sb", r"a\Sb", r"a\db", r"a\wb", r"a[\W]b", r"a[\d_]b"]


def self_test():
    """Fails (returns the problems) if a sampled address of one of
    SELF_TESTS doesn't match it, or if an opcode with no sampling isn't a
    named failure."""
    problems = []
    for pattern in SELF_TESTS:
        for flags in (re.ASCII, re.ASCII | re.IGNORECASE):
            compiled = re.compile(pattern, flags)
            for _ in range(50):
                try:
                    u = address(pattern, flags)
                except Exception as e:  # noqa: BLE001 -- any failure is the self-test's
                    problems.append(f"{pattern}: sampling raised {e!r}")
                    break
                if not compiled.search(u):
                    problems.append(f"{pattern}: sampled {u!r}, which it doesn't match")
                    break
    try:
        result = check({"line": "/a(?=b)/", "exprs": ["ab"]})
        if not (isinstance(result, str) and result.startswith("unsampled:")):
            problems.append(f"/a(?=b)/: checked ({result!r}), though no sampling is written for lookahead")
    except Exception as e:  # noqa: BLE001
        problems.append(f"/a(?=b)/: raised {e!r}, not a named failure")
    return problems


def check(d):
    """The addresses asked about for the converted filter `d` and those on
    which the original and its expressions differ, or, as a string, why it
    couldn't be checked (an original `re` can't read, or an opcode with no
    sampling)."""
    flags = re.ASCII | (0 if d.get("match_case") else re.IGNORECASE)
    src = source(d["line"])
    try:
        original = re.compile(src, flags)
    except re.error as e:
        return f"unreadable original: {d['line']}: {e}"
    exprs = list(dict.fromkeys(d["exprs"]))
    ours = [re.compile(e, flags) for e in exprs]
    try:
        urls = [address(src, flags) for _ in range(TRIES_PER_ORIGINAL)]
        for e in exprs:
            urls += [address(e, flags) for _ in range(TRIES_PER_EXPRESSION)]
    except Unsampled as e:
        return f"unsampled: {d['line']}: {e}"
    urls += [mutate(u) for u in urls for _ in range(MUTATIONS)]
    diff = [u for u in urls if bool(original.search(u)) != any(x.search(u) for x in ours)]
    return urls, diff, original


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    random.seed(7)
    problems = self_test()
    for p in problems:
        print(f"self-test: {p}")
    if problems:
        return 1
    report = {}
    failing_filters = 0
    total_filters = 0
    for path in sys.argv[1:]:
        with open(path) as f:
            filters = [json.loads(line) for line in f if line.strip()]
        addresses = differing = unchecked = 0
        for d in filters:
            result = check(d)
            if isinstance(result, str):
                print(result)
                unchecked += 1
                failing_filters += 1
                continue
            urls, diff, original = result
            addresses += len(urls)
            differing += len(diff)
            if diff:
                failing_filters += 1
                print(f"{len(diff)} of {len(urls)} addresses differ: {d['line']}")
                for u in diff[:3]:
                    print(f"    {u} (the filter matches: {bool(original.search(u))})")
        total_filters += len(filters)
        report[path.rsplit("/", 1)[-1]] = {
            "filters": len(filters), "addresses": addresses, "differing": differing, "unchecked": unchecked,
        }
    print(json.dumps(report))
    return 1 if failing_filters or total_filters == 0 else 0


if __name__ == "__main__":
    sys.exit(main())
