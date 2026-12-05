# M4 measurements (D101, D102)

What D101 and D102 asked to be measured, not built: what WebKit can't do
with EasyList and EasyPrivacy, how long converting and compiling them
takes, and what resuming an interrupted download on Linux would cost.
Every number here is from a run named below, on the machine and lists
named with it; the scripts that made them are in `tests/measure/`, and
"How to re-run" says how. The resume size in section 3 is an estimate,
not a measurement.

- **Lists:** EasyList and EasyPrivacy, both `Version: 202611152135` (header: Last
  modified 15 Nov 2026 21:35 UTC); EasyList 2,071,714 bytes, 78,782 lines;
  EasyPrivacy 1,517,148 bytes, 57,430 lines.
- **Linux machine:** the build sandbox: Linux 6.18 x86_64, 2 CPUs, 7 GiB,
  WebKitGTK 2.52.6; branch `m4/t12` (on `m4/t10`), plain release build.
- **macOS:** not measured yet (Mac session; see "How to re-run").

## 1. Converting and compiling: time and memory

The compile helper (D137) run on both lists, as the browser runs it: it
converts them into one set of 131,677 rules and has WebKit compile it into
an empty store. Two sets of five runs, each run into a fresh store, at two
loads of the shared machine (another worker's integration suite was
running; the script records the load average).

| Platform | Load average | Wall time, median (range) | CPU time, user + sys (range) | Peak memory of the helper, median (range) | Compiled store |
| --- | --- | --- | --- | --- | --- |
| Linux (WebKitGTK 2.52.6) | ~2.5 | **7.6 s** (7.4–7.7 s) | 7.2–7.6 s | **675 MiB** (661–721 MiB) | |
| Linux (WebKitGTK 2.52.6) | ~6 | 10.5 s (8.0–13.1 s) | 7.4–7.6 s | 651 MiB (642–658 MiB) | 44.7 MB |
| macOS | | not yet run | | | |

The CPU time is steady at about 7.5 s while the wall time follows the
load, and at the lower load the two are nearly equal: the work is
essentially on one core, and on an idle machine it takes about 7.5 s. The
time is the helper's whole life, conversion and WebKit's compile
together; they aren't separated. Every run answered `{"compiled":131677}`.
(The store's size was added to the script after the first set.)

## 2. What WebKit's rules can't apply

Two places lose filters: the converter skips what WebKit's rules can't
express (or drops part of a filter and keeps the rest), and WebKit, while
compiling, silently skips rules it can't parse.

### The converter

Each list converted on its own; every line is counted once.

| | EasyList | EasyPrivacy |
| --- | ---: | ---: |
| Lines | 78,782 | 57,430 |
| Not filters (comments, header) | 278 | 772 |
| **Network filters** | **53,740** | **56,621** |
| converted | 50,562 | 56,520 |
| skipped: `$popup` (an option WebKit's rules have no equivalent for) | 2,977 | 0 |
| skipped: `$generichide` | 167 | 0 |
| skipped: a full regular expression (`/.../`) | 19 | 7 |
| skipped: `$redirect` (or an empty one) | 7 | 31 |
| skipped: `$csp` | 4 | 2 |
| skipped: only types WebKit has no name for (`$object`, `$other`, `$ping`, `$websocket`) | 4 | 60 |
| skipped: `$~document` (negated `document`) | 0 | 1 |
| **Cosmetic filters** | **24,764** | **37** |
| converted | 24,451 | 2 |
| skipped: only entities (`google.*`) or regular expressions as sites | 257 | 0 |
| skipped: actions (`:style()`, `:remove()`) | 40 | 4 |
| skipped: non-ASCII in the rule | 16 | 0 |
| skipped: scriptlets (`##+js(...)`) | 0 | 30 |
| skipped: HTML filtering (`##^`) | 0 | 1 |
| Rules written | 75,127 | 56,551 |

Nothing in either list is skipped for a NUL (D129), a site name WebKit
can't read (D120), a `$badfilter`, or the two fixed crashes. Part of a
filter is lost, and the rest kept, in a few converted filters:

| Converted, but losing part | EasyList | EasyPrivacy |
| --- | ---: | ---: |
| a type WebKit has no name for, beside ones it has (dropped) | 3 | 14 |
| `$important` (WebKit's rules have no priority: an exception still undoes it) | 0 | 4 |
| `$method` (ignored: the rule applies to every method) | 0 | 1 |
| an exception site name WebKit can't read (dropped, D134) | 0 | 2 |
| cosmetic: an entity among usable sites (dropped) | 68 | 0 |

### WebKit, at compile

Every converted rule compiled on its own with WebKitGTK 2.52.6's compiler.
WebKit skips a `css-display-none` rule whose selector its CSS parser
rejects and keeps the rest of the set (`ContentExtensionParser.cpp`,
`loadAction`); compiled alone, such a rule leaves an empty set, which
WebKit refuses as "Empty extension.". No rule was refused for any other
reason, and no rule of another kind was skipped.

| Skipped by WebKit | EasyList | EasyPrivacy |
| --- | ---: | ---: |
| `css-display-none` rules | 24,451 | 2 |
| skipped | **265** | 0 |
| — `:has-text()` (uBlock Origin / AdGuard procedural) | 254 | |
| — `:-abp-properties()` (AdBlock Plus procedural) | 6 | |
| — `:has()` inside `:has()` (not allowed by CSS) | 4 | |
| — `:xpath()` | 1 | |

EasyList has 287 `:has-text()` filters, all written as `#?#` (AdBlock
Plus's extended syntax, 289 lines). The converter reads `#?#` as `##`, as
Brave's does, and WebKit then drops them; the other 33
were skipped by the converter first, so never reached WebKit.

### In short

- **EasyList:** of 53,740 network filters, 3,178 (5.9%) can't be rules,
  nine in ten of them `$popup`. Of 24,764 hiding filters, 313 are skipped
  by the converter and 265 more by WebKit: 578 (2.3%) are lost, mostly
  procedural ones (`:has-text()`) and site entities (`google.*`).
- **EasyPrivacy:** 101 of 56,621 network filters (0.2%) can't be rules,
  most of them `$ping`/`$other`-only or `$redirect`; 35 of its 37 hiding
  filters are scriptlets or actions.
- What none of this can do, by kind: open pop-ups (`$popup`), turn off
  generic hiding (`$generichide`), rewrite or redirect responses
  (`$redirect`, `$csp`, `$removeparam`), run scriptlets, hide by text or
  computed style (procedural cosmetics), and match by full regular
  expression.

## 3. Resuming an interrupted download on Linux (D101): a sketch and its cost

### What WebKitGTK does today (measured)

`tests/measure/resume_probe.py`, WebKitGTK 2.52.6, against a local server
that promises 100,000 bytes, sends 20,000, then closes the connection
(or resets it):

- `WebKitDownload` has no pause or resume method.
- The download emits `failed` ("Connection terminated unexpectedly", or
  "Connection reset by peer"), then `finished`, and has received 20,000
  bytes. Its response, with the server's `ETag`, is still readable.
- **Nothing is left on disk:** while running, WebKit writes to
  `<name>.wkdownload` beside an empty `<name>`; on the failure it deletes
  both. So there is no partial file to resume from unless the browser
  keeps one.
- A hard link made to `<name>.wkdownload` when WebKit creates it
  (`created-destination`) keeps all 20,000 bytes, unchanged, after WebKit
  deletes its own name.
- WebKit can fetch the rest itself: a `URIRequest` with `Range:
  bytes=20000-` loaded in a view reaches the server with its `Range`, and
  the 206 answer is saved as a download of its own holding exactly the
  remaining 80,000 bytes. But WebKit **doesn't send the `If-Range`** it
  was given in the request, so the server can't refuse to splice a
  changed file; the browser has to compare the 206 answer's `ETag` with
  the one kept.

### The design

Where it plugs into T2 (branch `m4/t2`: `src/wrapper/linux.md`,
"Downloads", `Downloads::follow`):

1. **Keep the bytes.** In `follow`'s `created-destination` handler,
   hard-link `<path>.wkdownload` to a hidden name in the same folder, and
   keep the address, the response's `ETag` (or `Last-Modified`) and its
   length. A failed link (a file system without hard links) means no
   resume: failed, as today.
2. **Show it as interrupted.** In `failed` (not cancelled by the user),
   with a validator and a kept file, report `Paused` instead of `Failed`,
   as D128 already does for macOS; a Linux flag lets the list offer Resume
   for it (today `CAN_PAUSE = false` hides Resume; `assets/chrome/index.html`
   lines 209–212 on `m4/t2`).
3. **Ask for the rest**, one of two ways:
   - **A. Through WebKit**, in the download's own WebKit context, so the
     page's cookies, proxy and TLS settings apply (each content view has
     its own context, D46; a closed view's context is gone, so its
     download can't be resumed). A hidden view in that context loads a
     `URIRequest` with `Range: bytes=<kept>-`, its response is made a
     download, and `follow` recognises it as the resume (by address).
   - **B. Through libsoup**, as T10's `fetch` does for the lists, with a
     real `If-Range`, writing the body onto the kept file as it arrives.
     It needs the page's cookies copied from the view's cookie manager,
     and the browser then owns the transfer: progress, cancel, redirects
     and TLS policy.
4. **Join.** On a 206 whose `Content-Range` starts at the kept length and
   whose validator matches: append the rest to the kept file and rename it
   to the download's name (A; in B it is already appended). On a 200 (the
   server ignored the range): the new file is the whole file. Anything else,
   or a validator that differs: failed, and the kept file deleted.
5. **Clean up:** the kept file is deleted on success, cancel, failure and
   quit (the list lives only for the run, D50).

### Its size (an estimate, not measured)

| | Rust (code lines, without the literate prose) | Tests |
| --- | ---: | ---: |
| 1–2, 5: keep, show, clean up | ~50 | |
| 3–4, way A (through WebKit) | ~100–130 | |
| 3–4, way B (through libsoup) | ~150–180 | |
| UI: the Linux Resume flag (`ui.md`, `index.html`) | ~10 | |
| Integration scenarios: resume a cut download (file whole), a changed `ETag` (no splice), a server without ranges (200), cancel during resume, quit removes the kept file; Range support in `tests/support/server.py` | | ~150–200 |
| **Total** | **~160–190 (A)**, **~210–240 (B)** | **~150–200** |

For scale (counted): T2's whole Linux downloads code is 74 lines of Rust
(`linux.md`, "Downloads"), and T10's list `fetch` is 49. So resume would
make the Linux downloads code three to four times what it is. Both ways
depend on WebKit's `.wkdownload` name, an internal detail no API
promises, and A also on checking the validator after the fact, since
WebKit doesn't send `If-Range`; B makes the browser own a transfer the
engine does today. Whether that is cheap enough is D101's reopen
question, for the Human; this sketch doesn't answer it. It also shows
the as-yet-unnamed choices a build would need: Paused or a new state for
an interrupted download (D128), and A or B.

## How to re-run

From the checkout, with the two lists saved somewhere (the browser
downloads them from `https://easylist.to/easylist/easylist.txt` and
`.../easyprivacy.txt`). `CARGO_INCREMENTAL=0` as usual.

**1. Time and memory** (Linux and macOS; Python's standard library only):

    cargo build --release
    python3 -I tests/measure/compile_time.py target/release/untitled-browser EASYLIST.txt EASYPRIVACY.txt

On the Mac: the same two commands in Terminal, in the checkout, after
copying the same two list files across so both machines measure the same
lists. It prints JSON: each run, the medians, the store's size and the
load average; record the medians in section 1's table.

**2. What the lists lose** (Linux; needs `python3-gi` and
`gir1.2-webkit2-4.1`, no display):

    tests/measure/blocklist-losses.sh EASYLIST.txt EASYPRIVACY.txt

It runs the ignored measurement in `src/blocklist.tests.md` ("What the
lists lose"), which counts every line by what became of it and writes the
converted rules, then `tests/measure/webkit_skips.py`, which compiles each
rule alone with WebKitGTK (about a minute). It prints both as JSON.

**3. What WebKitGTK does with a cut download** (Linux; a display):

    xvfb-run -a python3 -I tests/measure/resume_probe.py

(With `python3` a Python that has WebKitGTK's GObject bindings.)
