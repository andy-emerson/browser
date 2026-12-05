# Showing .tex files in Mako's document viewer — options

Research note, 2026-12-05. Facts cite a URL or a local run (in /tmp, this session); everything else is marked
**judgement** or **unverified**. Test input: a small `article` with amsmath/tikz/siunitx, two `\newcommand`s,
`\label`/`\ref`, `\cite` + `\bibliography`, an equation, itemize, tabular, a TikZ picture and a figure.

## Options at a glance

| # | Route | What the user sees | Fidelity on a typical paper | Size added | Licence fit | Scripts in page | Integration work (judgement) |
|---|---|---|---|---|---|---|---|
| A | **Source view** (text, maths via math-core) | The .tex text, monospaced, `$…$`/`\[…\]` replaced by MathML | Low as a *document*, perfect as *source*: no headings, lists, numbering, refs | ~0 (math-core already in core) | Core: MIT | None | Small (days) |
| B | **latex-reader** (Rust) → Mako's own HTML, maths via math-core | Real document: title, numbered sections, lists, tables, figures, numbered equations, resolved `\ref`; unknown commands shown as source | Medium: structure good; `\SI`, TikZ, `\cite` text (no .bib) not rendered | Small (no deps) — core-able | MIT | None (Mako writes the HTML) | Medium (1–3 weeks) |
| C | **Pandoc LaTeX reader** (optional part) | Clean HTML with MathML; macros expanded; siunitx handled | Medium–high; TikZ silently dropped, citations empty without `--citeproc` + .bib | 36.6 MB download, 162 MB binary | GPL-2.0+ → optional part only | None seen | Small once Pandoc part exists |
| D | **LaTeXML** — Perl original or **latexml-oxide** (Rust port) | arXiv-style HTML5 + MathML | Highest of the non-TeX routes (it is arXiv's converter) | Large; needs TeX Live for raw packages | Public domain / CC0 (+LGPL/LPPL parts in binaries) | Unverified (see notes) | Medium–large |
| E | **tex4ht/make4ht, lwarp** | HTML from a real TeX run | High, but per-document setup (lwarp needs preamble changes) | A TeX distribution (GBs; unverified) + Perl/Poppler (lwarp) | LPPL 1.3 | Configurable | Large; not lean |
| F | **Tectonic** (real engine, Rust) | A PDF, not HTML (HTML mode not usable for ordinary docs) | Highest (real XeTeX) — but as PDF | 26.4 MB binary + on-demand TeX bundle files | MIT (+TeX Live file licences) | None (PDF) | Medium; needs a PDF view |
| G | **LaTeX → Typst** (tylax / mitex) then Typst → HTML | HTML via an experimental Typst exporter | Low–medium; two lossy hops | Typst compiler (large; unmeasured) + converter | Apache-2.0 | None, but may fetch Typst packages | Large; experimental |
| H | **Other Rust "LaTeX → doc" crates** (rtex, carta, techy) | Varies | Unproven | Varies | MIT/Apache | None | Unknown; all very young |

## Notes per option

**A. Source view.** No library. Shows exactly what is in the file, maths readable; would not show structure,
numbering, figures, or expand `\newcommand` unless Mako harvests them (math-core's `LatexToMathML::new(config,
macros)` accepts custom macros — checked in math-core 0.9.0 source, `src/lib.rs`). Honest and safe; useful as the
fallback for every other option.

**B. latex-reader 0.3.0** ([crate](https://crates.io/crates/latex-reader), MIT, first release 2026-11-09, 3 releases,
151 downloads). README: reads LaTeX into "semantic events" — headings, lists, theorems, tables, figures, footnotes,
references, citations; numbering by document class; `\ref`/`\eqref`/`\cite` resolved; "Reading never fails. Unknown
commands … stay visible as source"; "no dependencies, does not render, and reads no files itself". Formulas are
prepared for KaTeX with the macro bindings visible at each formula. **Local run**: on the test file it produced title,
author, numbered heading, `\ref`→"1", equation `\tag*{(1)}`, itemize/emph, tabular cells, figure + numbered caption;
`\SI{3}{\metre}` came out as `Unsupported`, TikZ as a raw `TikzPicture` event, `\bibliography` as an `Include` event,
citation unresolved (no .bib). Risk: brand-new, single maintainer, targets KaTeX not math-core (prepared TeX + macro
list should feed math-core's macro API — **unverified** end to end). Fits "lean core" best (**judgement**).
Related: **techy 0.2.0** ([crate](https://crates.io/crates/techy), MIT/Apache, "experimental", a port of pylatexenc by
its author) is a parser only — Mako would write all semantics itself. texlab's parser is GPL-3.0
([CTAN](https://ctan.org/tex-archive/support/texlab)); `latex-to-html` 0.1.2 is GPL-3.0 and last released 2022;
`latex-ast` is AGPL, WIP — all excluded from core.

**C. Pandoc.** GPL "version 2 or later" ([COPYRIGHT](https://hackage.haskell.org/package/pandoc-3.8/src/COPYRIGHT)).
3.14 released 2026-11-12 ([mirror](https://sourceforge.net/projects/pandoc.mirror/files/3.10/)); Linux amd64 tarball
36.6 MB, unpacked `pandoc` binary 162 MB (measured); statically linked, no data files
([install](https://pandoc.org/installing.html)). Macros: with `latex_macros` it "will parse LaTeX macro definitions
and apply the resulting macros" ([manual](https://pandoc.org/chunkedhtml-demo/8.15-latex-macros.html)). **Local run**:
macros expanded into MathML, `\SI` → "3 m", `\ref` → link "1", list/table/figure correct; TikZ dropped without
warning; `\cite` → empty `<span class="citation">`; equation number not shown; no `<script>` in fragment or `-s`
output. Unknown packages are ignored rather than loaded (**judgement** from the run). If the Pandoc part ships anyway
for other formats, .tex costs nothing extra.

**D. LaTeXML.** Perl original 0.8.8 is public domain ([notices](https://math.nist.gov/~BMiller/LaTeXML/notices.html));
needs Perl modules, libxml2/libxslt; "Virtually all users … will want to install TeX"
([get](https://math.nist.gov/~BMiller/LaTeXML/get.html)). arXiv's HTML papers use LaTeXML; arXiv calls them
experimental and says some papers fail ([arXiv](https://info.arxiv.org/about/accessible_HTML.html)).
**latexml-oxide** ([crate `latexml` 0.8.0](https://crates.io/crates/latexml), 2026-11-28, CC0, "public beta"): README
claims it powers ar5iv and "the production arXiv HTML Papers, converting 98% … without an error" (**unverified**;
arXiv's page names LaTeXML, not the port). Its release binaries embed TeX Live format dumps (LPPL), libxml2/libxslt,
libmarpa (MIT with LGPL parts), libkpathsea (LGPL-2.1); "Raw packages, expl3 and fonts need a TeX installation";
custom bindings in Rhai (a sandboxed scripting language run by the *converter*, not in the page). Best fidelity
without running TeX; shape fits an optional part. Binary size not measured.

**E. tex4ht/make4ht, lwarp.** make4ht 0.4e (2026-02-24) and lwarp 0.922 (2026-06-16), both LPPL 1.3
([make4ht](https://ctan.org/tex-archive/support/make4ht), [lwarp](https://ctan.org/pkg/lwarp)). Both run a real TeX
engine; lwarp also needs "Poppler utilities, and Perl". Shipping means shipping/fetching a TeX distribution — against
lean core (**judgement**).

**F. Tectonic 0.17.0** (MIT, [crate](https://crates.io/crates/tectonic), 2026-07-27). Linux musl binary 26.4 MB
(10.2 MB compressed, measured); support files fetched on demand. HTML: `Tectonic.toml` output type — "Right now, only
"pdf" is valid" ([ref](https://docs.rs/crate/tectonic/0.17.0/source/docs/src/ref/tectonic-toml.md)); the maintainer
says HTML mode is for inputs "designed for HTML processing" and otherwise "just pretend that the HTML mode doesn't
exist" ([discussion, 2024](https://www.github.com/tectonic-typesetting/tectonic/discussions/1140)). So this is a PDF
route; Mako's viewer would need a PDF display. The packages bundle size is **unverified**.

**G. Typst routes.** **mitex** 0.2.4 (Apache-2.0, last release 2024-06-17): maths plus "Basic text mode support"; no
package support, figures/algorithms unimplemented ([repo](https://www.github.com/mitex-rs/mitex)). **tylax** 0.3.8
(Apache-2.0, 2026-09-14): full documents, macro expansion, tables, experimental TikZ→CeTZ. **Local run**
(`latex_document_to_typst`): good Typst (headings, refs, table, list, maths with macros expanded); TikZ became code
that imports `@preview/cetz` — compiling it needs a Typst package download. Typst HTML export is "very incomplete …
Do not use this feature for production" ([docs](https://typst.app/docs/reference/html/)); 0.15 added MathML equations
([blog](https://typst.app/blog/2026/typst-0.15)). Two lossy hops plus an experimental exporter (**judgement**).

**H. Other.** **rtex** 0.1.11 (Apache-2.0, 2026-09): own parser → PDF/HTML/DOCX/EPUB, fetches .sty from CTAN; "not a
full TeX engine" (README) — untested here. **carta** 0.0.16 (MIT/Apache, 2026-12-01): "a fast, lightweight
reimplementation of pandoc", has a `latex` reader feature; "API is still unstable" — untested; whether a
reimplementation is free of GPL derivation is **unverified**.

## Browser-like precedents
SwiftLaTeX/TeXbrain and BusyTeX run real TeX engines compiled to WebAssembly in the page, fetching TeX Live files on
demand and producing **PDF** ([TeXbrain](https://raw.githubusercontent.com/swimmingbrain/texbrain/main/README.md),
[BusyTeX](https://texlyre.github.io/texlyre-busytex)) — they rely on page scripts, which Mako's viewer forbids, but the
same engine could run natively (that is option F). latexml-oxide offers a live editor at latexml.rs (not visited).

## Recommendation (my reasoning, not a principle from WHY.md)
1. **Core: B with A as fallback.** latex-reader is MIT, dependency-free, never fails, and keeps unknown commands
   visible as source — the same shape as Mako's Markdown path (Rust → HTML, maths via math-core, no scripts). Ship
   the source view (A) for anything it can't structure. Risk: a month-old crate; pin and vendor-review it.
2. **Optional part for fidelity: Pandoc (C)** if the Pandoc part is being built anyway — it is GPL so it must stay
   optional, and .tex then costs nothing extra. If the Human wants arXiv-grade fidelity instead, evaluate
   **latexml-oxide (D)** as a separate optional part (licence-friendly, but large and needs TeX for raw packages).
3. **Not recommended now:** E (TeX distribution), F (PDF only), G (experimental, two hops), H (unproven).
Decision this would freeze: whether .tex has a core renderer (B) at all, or is source-view-only until a part is fetched.

## What I could not verify
- latexml-oxide's binary size, whether its HTML includes scripts, and its "98% of arXiv" / production claims.
- latex-reader's output piped through math-core end to end (only the event stream was run).
- Tectonic bundle download size; size of a TeX Live install needed by E/D; Typst compiler binary size.
- rtex and carta behaviour (not run); carta's licence provenance relative to pandoc.
- GitHub repo activity for most projects (GitHub API was blocked here; dates are crates.io/CTAN release dates).
