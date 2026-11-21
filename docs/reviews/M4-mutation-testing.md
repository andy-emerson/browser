# Mutation testing, M4: what it found (summary for the Human)

**What it is.** A tool (cargo-mutants) makes small deliberate mistakes in the code, one at a time: `>` becomes `>=`, `&&` becomes `||`, a function returns nothing. After each, the tests run. A good test suite fails ("catches" the mistake). A mistake the tests miss marks code no test really checks. Run on `d41f8af` (17 Nov), Linux. Full report: `mutants-report.md`.

**Results.**

| Run | Mistakes tried | Caught | Missed | Notes |
|---|---|---|---|---|
| Library unit tests (UI, viewer, terminal I/O, converter) | 966 | 761 | 107 | 95 didn't build; 94 of the missed are in the block-list converter |
| The converter's missed ones, with its full-list test turned on | 154 | 57 | 86 | most remaining are harmless (code that changes nothing) |
| Integration scenarios, 7 groups (downloads, drops, lists, trust, helper) | 166 of 391 | 119 | 33 | 225 not run (about 15–25 hours) |

Outside the converter, about 9 in 10 mistakes are caught.

**What the missed ones mean, in groups.**
- **One real crash risk in the converter:** a malformed list line such as `||` or `||$third-party` would crash the conversion if one comparison were slightly wrong. Today's code is right, but no test feeds such a line.
- **Converter edge cases untested:** `$method=` with an unknown method, a filter with `#` in its path, `$image,~script`, `/re/,example.com##.ad`.
- **Downloads:** no test of a download with no size given, a third file of the same name, or a name exactly at the length limit.
- **List updates:** no test that an update removing an entry unblocks that address; no list of exactly the size cap; no converted set over WebKit's rule cap.
- **Drops (Linux):** the source app isn't told a launcher took its drop; a drag that crosses a page without dropping.
- **The test tooling itself:** the integration mode was broken (a missing example), the default mode skipped the converter, the converter's strongest test is switched off by default, and main's own unit tests never run under mutation.
- **Possibly unneeded code:** about a dozen pieces in the converter that change nothing (copied from Brave's crate, kept close to it by D110), and one Linux drag guard.

**Proposed.** Tests for each gap above (about 20 small tests), and the four tooling fixes. Removing the unneeded converter code is a decision against D110 (keep Brave's code close to its source), so it's listed, not proposed. None of this blocks M4; it would go into M5's first task with the code-review proposals, if you agree.
