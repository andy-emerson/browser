# W6 stop: familiar local links — a risk I didn't put to you (2026-12-05, overnight)

**Why W6 isn't merged.** Your merge permission rested on no new decision appearing. One did. When you ruled familiar local links (22:41), my account of the risks missed a chain the security review found in the built code. W6 stays unmerged until you rule on it. W2 (6b3395f) and W4 (3dcb752) are merged.

## What the review found
1. **A local page's script can steer "your click".** The page can't click for you, but it controls what your click lands on: it can swap a link's address the instant you press, or lay one invisible full-page link over everything. So **one click anywhere on a local page can open any local file the page can name.** (On Linux, a script's `a.click()` inside its handler for your real click also counts as yours.)
2. **The chain I underplayed.** Mako gives a local HTML file read access to **its own folder** (your Nov 14 ruling, like Firefox; Chrome gives none). A malicious local page can make Mako download `evil.html` into **Downloads** without asking (downloads don't prompt, D94), then turn your next click into opening it. `evil.html` then runs with read access to **everything in your Downloads folder**. I told you a chain "needs an attacker file already in a sensitive folder"; Downloads is exactly where one can be put.
3. **On the Mac, read access may build up** within one tab: after a click-out, going Back might let the original page read the target's folder too (WebKit grants per process, unverified; needs a Mac check).

Opening Markdown files and tables anywhere is **not** affected: Mako's own viewers run no scripts and read nothing but images from the file's folder.

## Options
| | You'd see | Risk |
|---|---|---|
| **(a) Familiar for Markdown and tables; HTML files outside the folder stay as before** *(recommended)* | Clicking a `.md`, `.csv`, `.parquet` or `.arrow` link opens it anywhere. An HTML link outside the folder: on Linux it already opened before tonight; on the Mac it's refused **with a notice** (not silently) | No new chain from tonight's change. Linux's pre-existing HTML behaviour still allows the chain — record it as a bug to close (b) for HTML later |
| (b) Familiar for everything, and local HTML pages read **nothing** but themselves (Chrome's model) | Every clicked local link opens; local HTML pages lose access to sibling files (images and scripts beside them break, as in Chrome) | Closes the chain. Changes your Nov 14 ruling; breaks saved-page folders that load their own images/CSS |
| (c) As built | Every clicked local link opens; local pages keep folder read access | The Downloads chain above |

**Recommendation: (a)** now, which ships the value you wanted (Markdown and tables open from anywhere) with no new risk, and (b) as a later decision for HTML with its own trade-off (saved web pages that load their own images).

## Also waiting (not blocking)
- Middle/⌘-clicking a local HTML link to open it behind is refused even inside the folder (D147, older rule).
- Whether a Markdown page's link to another `.md` outside its folder should open.
- math-core added to WHY's trusted crates (follows your approval of the crates-table line; confirm).
- W2 docs: "At launch" has two options in code (my draft said three); a background link's lane goes after its page (my draft said first).
