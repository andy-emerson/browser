# Open rulings, 2026-12-01 (for the Human)

Drafted by the Agent while the Human was away. Nothing here is decided. Each item says what it gates. The user's point of view is modelled on the Human as the user.

## R1. W4: the Markdown parser's gaps (D225's reopen trigger fired)
comrak 1.2.0 covers almost all of D225, raw HTML out, for about 0.9 MB (measured on a standalone program, not Mako's binary). It can't do three things:
- Pandoc attribute divs, `::: {.note}`: the class shows as text.
- Trailing-colon divs, `::: Warning ::::::`: misread. The closing line opens a div that wraps the rest of the document. The Agent checked this in the probe output.
- Pandoc's simple and multiline tables: these come out as jumbled text. Pipe and grid tables work.

| Option | User | Developer |
|---|---|---|
| (a) Accept comrak; list the three under D225's "left out" | Files using those forms render badly; the trailing-colon case wraps the whole document | Nothing to build |
| (b) Our own pre-pass to rewrite them before comrak | Pandoc files render as written | A small parser of our own to maintain and harden |
| (c) Narrow D225 to the GitHub and comrak forms | Same as (a), but stated as the dialect | Nothing to build |

**Recommend (c), plus a small fix for trailing-colon divs** so they show as plain text instead of swallowing the document. This is the Agent's reasoning; no principle covers it.
**Gates:** W4 tasks 2, 3 and 5.

## R2. W6: Polars' size (D228's reopen trigger fired)
Measured as the stripped size added to Mako's release binary (6.0 MB today), on Linux. Script: `tests/measure/polars.sh` (branch `w6/t1-polars`, `36f40c8`).

| Variant | Added | CSV dates |
|---|---|---|
| Polars, D228's set (csv, parquet, json, ipc, lazy, sql) | 91.5 MB | no |
| + dates | 91.6 MB | yes |
| Polars, csv + parquet + lazy | 63.7 MB | no |
| + dates | 67.4 MB | yes |
| + sql (SQL alone ≈ 25.7 MB) | 89.4 MB | no |
| Polars with link-time optimisation | not measurable: the compiler ran out of memory here | — |
| **Apache Arrow's readers (arrow-csv, -json, -ipc, parquet), no query engine** | **15.0 MB** | yes |

Speed meets the 2-second limit everywhere, with the first screen of 1M rows in milliseconds. Arrow's weak spot is a single-block IPC file: 50 ms against Polars' 30 ms.

| Option | User | Developer |
|---|---|---|
| (a) Raise the limit; Polars as D228 says (~92 MB) | The app grows 6 → ~98 MB; SQL in W7 comes free | One library; the size never comes back |
| (b) **Arrow readers for W6 (15 MB); choose the query engine at W7** | The grid works the same; W7's queries wait for their own ruling | The grid's model is Arrow either way, so a later query engine plugs in; DataFusion, Polars and others to be measured then |
| (c) Polars without SQL (~67 MB) | — | Still over the limit |
| (d) Retry with link-time optimisation on the desktop Mac | Unknown | Likely smaller but unmeasured; Mako's whole release profile changes |

**Recommend (b).** It is the only option under the limit. W6 only reads files, and the query bar's SQL is W7. This is the Agent's reasoning, with Minimalism as the nearest principle.
**Gates:** W6 tasks 2–6.

## R3. W2: D78 against D215 (the old `plain-http` test fails)
D78 says a typed local address without a scheme, `nas:8080/admin`, gets `http://`. D215 says text with no dot and no scheme is a search. W2 followed D215, which broke D78's single-label case.
- (a) D78 wins for a name with a port: `nas:8080` opens, and so would `chapter:12`.
- (b) D215 wins: `nas:8080` is searched, and the test changes.
- (c) A name with a port **and a path** is an address; a bare `name:port` is a search.

**The Agent leans toward (a)** on Familiarity, from memory, unchecked.
**Gates:** recommending W2's merge.

## R4. W2: text with a space that starts like a scheme
`HTTP: the definitive guide` and `About: me` are refused today; they can never open as an address.
- (a) Recommended: a space always means search. The known-scheme list goes away.
- (b) Keep the list.

**Gates:** W2's merge. The fixed tests type `http://a b` as their refused input, so (a) would need a different refused input there.

## R5. W2: typed text containing an `@`
`user:pass@host` is refused (D20). `bob@nas` and `foo@bar` are refused too (they used to be searched), and plain emails such as `someone@example.com` were already refused (a dot makes them addresses). Chrome searches typed emails.
- (a) Recommended: refuse only when a password is present (`user:pass@`); search everything else.
- (b) Keep it as built.

**Gates:** W2's merge.

## R6. W2: trust at launch fails open
If the setting can't be read, it falls back to "as it was at quit". Someone who chose "always untrusted" could start trusted.
- Recommended: for this one key, fall back to untrusted (the trust principle).

**Gates:** W2's merge.

## R7. W2: work done but not in the plan (for your OK)
- Unloaded pages show their full address as their second line, not the host. This includes lanes restored at launch and `file:` pages, which show their full path.
- Link text names a lane opened from a link.
- On Linux, the Settings window takes Escape and Ctrl+W.

## R8. W4 drop card wording
The card's name lines read "Open File…" and "From this computer". The writer chose this wording; please confirm or change it.

## R9. The menu test fails on `main` too
Since 74fdf5a, a hidden Mac gear icon inside the menu button breaks the test's three-line icon check. Fix the test, or the icon?

## Process finding
W2's tasks ran only the tests they touched, so 105 outdated tests went unseen until the full suite ran. **Proposed:** run the full suite before every milestone review.
