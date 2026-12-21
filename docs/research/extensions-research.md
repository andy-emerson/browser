# Extensions research: how real programs ship optional parts, and what it means for Mako's X1/X2

Status: research note (truth-seeking). It answers questions for decisions X1 (what a part is) and X2 (how parts are distributed and approved). It closes no decision.
Retrieved 2026-12-08. **Unchecked** marks a claim that no source fetched here confirms, including my own inferences.

## 1. Survey of real extension systems

| Program | What an extension is | Distribution / approval | Sandbox / permissions | When installed; updates | API and versioning | Known problems |
|---|---|---|---|---|---|---|
| **Zed** | Rust crate compiled to Wasm, run in wasmtime. The interface is WIT and the Component Model ([Zed blog][zed-blog]) | A GitHub repo is "the source of truth for which extensions exist". CI builds `archive.tar.gz` and `manifest.json` and uploads them to S3. Users never compile ([zed-blog]) | Only what the WIT exposes, plus named capabilities `process:exec`, `download_file` and `npm:install`. Users narrow these with `granted_extension_capabilities` ([Zed caps][zed-caps]) | Explicit Install click. Reloaded on change ([zed-blog]) | Each extension records the API version it was built against. The host keeps WIT directories per version (`since_v0.x`) and picks the matching one at load ([zed-blog]) | The API is deliberately narrow: "we are aware that people want a more powerful API" ([zed-blog]). `process:exec` lets an extension leave the sandbox |
| **VS Code** | JS in a separate *extension host* process with "the same permissions as VS Code itself" ([VS Code sec][vsc]) | Marketplace: malware scan before publishing, a sandboxed dynamic check, a secrets scan. Marketplace signs every extension and VS Code verifies the signature at install. Publisher-trust prompt since 1.97. Block list and enterprise allow list ([vsc]) | None at runtime. The process boundary protects the UI from crashes, not the system from the extension ([vsc]) | Explicit install | `engines.vscode` semver (unchecked) | Full access means malicious extensions are a recurring risk, so trust is moved to the marketplace |
| **Firefox** | WebExtension (JS) | Mozilla signs every extension. Release and Beta reject unsigned add-ons "with no override" since Firefox 48. AMO listings are reviewed. Unlisted add-ons get automated review and signing ([Mozilla wiki][ff]) | Manifest permissions (unchecked here; Chrome's permission-warnings page could not be fetched) | Explicit | Manifest version | Signing is centralised, so Mozilla is a gate for every release |
| **Chrome** | WebExtension (JS) | Chrome Web Store review and signed CRX (unchecked; [Chrome permission warnings][chrome] not fetched) | Permissions are declared in the manifest and warned about at install (unchecked) | Explicit | Manifest V3 | — |
| **DuckDB** (closest model) | **Native shared library** per platform (linux/osx/windows, amd64/arm64), plus `wasm_eh`/`wasm_mvp` builds ([DuckDB dist][ddb-dist]) | "By default, DuckDB uses its built-in public keys to verify the integrity of extension before loading them". Core and community extensions are signed by the DuckDB team. Unsigned extensions need `allow_unsigned_extensions` ([ddb-dist]). The signature is checked on every load ([DuckDB sec][ddb-sec]) | None. Native code runs in-process. The security levers are which signers to trust, `allow_community_extensions=false`, and `lock_configuration` ([ddb-sec]) | **Auto-install and auto-load on first use** when a query needs them (e.g. an HTTPS CSV loads `httpfs`). Not all extensions can autoload. `UPDATE EXTENSIONS` ([DuckDB overview][ddb-ov]) | "Tied both to a specific DuckDB version and a platform". A mismatched build is refused ([ddb-dist]) | One build per (version × platform). Community extensions are "code written by third party developers" ([ddb-sec]) |
| **DuckDB‑Wasm** | Wasm module loaded with Emscripten `dlopen` | Fetched on `LOAD` from extensions.duckdb.org as Brotli-compressed `.wasm`. The signature is a custom section `duckdb_signature` that must come last, verified at load ([DuckDB-Wasm ext][ddb-wasm]) | The browser sandbox | Fetched on every load. `INSTALL` is a no-op ([ddb-wasm]) | Same as native | Some extensions differ from native. httpfs is replaced by a CORS-bound version ([ddb-wasm]) |
| **Figma** | JS in a "minimal JavaScript environment" on the main thread with no browser APIs. UI lives in an iframe and talks to it by messages ([Figma][figma]) | Figma Community (unchecked) | No `fetch` or DOM in the sandbox. `networkAccess` in the manifest limits domains through CSP ([figma]) | Explicit | Plugin API | — |
| **Obsidian** | JS with full app access | Automated scans of every version. Manual review for popular, featured and flagged plugins ([Obsidian][obs]) | None: "Obsidian cannot reliably restrict plugins to specific permissions". Restricted Mode is on by default ([obs]) | Explicit opt-in | — | Full file and network access by design |
| **JupyterLab** | Prebuilt JS bundles, usually shipped as pip/conda packages ([JupyterLab][jlab]) | PyPI. Users must accept a disclaimer. Admins can set allow or block lists ([jlab]) | None: "execute arbitrary code on the server, kernel, and the browser" ([jlab]) | Explicit | "There is no check to ensure the extension is compatible" ([jlab]) | Version drift |
| **Typst** | Typst source packages (the same packages can carry Wasm plugins; unchecked here) | PRs to one GitHub repo. CI builds tarballs and an index served by a CDN. Packages are immutable once submitted ([Typst blog][typst]) | Typst language semantics | **"Downloaded on use instead of upfront"** and downloaded only once ([typst]) | Every import names an exact version, `@preview/name:1.2.3` ([typst]) | — |
| **Pandoc** | Lua filters run by the Lua 5.4 interpreter built into pandoc. JSON filters are external processes over a pipe ([Pandoc Lua][pdlua]) | User files | No sandbox described | — | Pandoc AST types | JSON pipe overhead: a Python JSON filter took 1.40 s against 1.03 s for Lua on the manual ([pdlua]) |
| **Extism** | Wasm plugin framework. The Rust host uses wasmtime and wasmtime-wasi. Every export is "bytes-in and bytes-out". Host functions grant capabilities ([Extism][extism]) | Up to the host | WASI plus host functions | Up to the host | Extism PDK ABI | — |
| **Envoy** | proxy-wasm plugins on V8, WAMR or Wasmtime. A "Null VM" links the same plugin natively instead ([Envoy][envoy]) | Operator configuration | Per-worker instances. Runtime memory is not shared ([envoy]) | Config push | Proxy-Wasm ABI 0.2.1 ([envoy]) | — |
| **macOS XPC services** | A separate helper bundle in `Contents/XPCServices`. Each has its own sandbox and is "most restricted… by default". launchd starts it on demand, restarts it after a crash and kills it when idle ([Apple XPC][xpc]) | Ships inside the signed app bundle | Its own sandbox and entitlements ([xpc]) | With the app | XPC messages | Designed for helpers bundled with the app, not downloaded ones |
| **Homebrew bottles** | Prebuilt binary tarballs | SHA‑256 pinned in the formula ("refuses to install a download whose contents do not match"). Optional Sigstore-backed build attestations. JWS-signed metadata ([Homebrew][brew]) | None | Explicit | Formula revisions | Quarantine and Gatekeeper apply to Casks, not bottles ([brew]) |

**Patterns that bear on X2.** Three kinds of approval appear: (i) **a checksum pinned in a list the client already trusts** (Homebrew formula, Typst's immutable index, Zed's repo as source of truth); (ii) **a signature by the vendor's key, checked on every load** (DuckDB, Firefox, VS Code); (iii) **review plus a marketplace**. DuckDB is the closest to Mako's plan: an approved set, signed by the vendor, fetched and loaded on first use, and pinned to host version × platform. Its weak spot is that the code is native and runs in-process, so the signature is the only protection.

## 2. Mako-specific answers

### 2.1 Cost of a WebAssembly runtime in a Rust app

- **Size, wasmtime** ([minimal embedding][wt-min], measured Linux x86_64, 2024‑12‑12, C-API library): release with default features (Cranelift included) **19 MB**. Runtime only, no compiler (`--no-default-features`) **2.1 MB**. With LTO, `panic=abort` and similar settings **1.2 MB**, down to about 700 KB on nightly. WASI is ">1M" of the roughly 2 MB CLI ([wt-min]). With the compiler included, 19 MB takes most of the 30 MB budget. Runtime only fits easily, but then modules must arrive precompiled (`.cwasm`).
- **Size, wasmer and wasmi:** no published numbers found. **Unchecked.**
- **Precompiled `.cwasm` caveats:** the runtime configuration must match the one that compiled it. Deserialising untrusted bytes "will lead to arbitrary code execution" ([wt-precompile][wt-pre]). A downloaded `.cwasm` is therefore effectively native code and needs a signature as strong as a dylib's. A `.wasm` compiled locally does not have this problem.
- **Speed:** in browsers, Wasm ran on average 45–55% slower than native, with peaks of 2.08–2.5× ([Jangda et al. 2019][notsofast]). That is old and browser-specific; no Cranelift-vs-native figure was found (**unchecked**). On a microcontroller, WAMR's AoT reached about 50% of native, and its interpreter scored 32 against 611 for AoT on CoreMark ([arXiv 2405.09213][wamr]). Interpreters like wasmi are much slower than JIT or AoT for compute-heavy work. wasmi v0.32 CoreMark on an Apple M2 Pro scores 1577 ([wasmi 0.32][wasmi32]); no direct wasmtime figure is in the text. In wasmi's benchmarks, wasmi compiled large modules such as ffmpeg.wasm (19.3 MB) quickly where wasmtime/Cranelift "timed out" ([wasmi32]).
- **Startup:** precompiling "removes compilation from the critical path" ([wt-pre]). wasmi uses lazy translation (no numbers in its text).
- **Memory and threads:** wasm32 addresses at most 4 GB ([V8 4GB][v8-4gb]). memory64 is Tier 1 in wasmtime and threads are Tier 2 ([wasmtime proposals][wt-props]). The Rust `wasm32-wasip1-threads` target is Tier 2, "experimental", and untested by the Rust project ([rustc][wasip1t]). Expect parts to run **single-threaded** in practice.
- **Sandboxing:** a guest sees only what the host links in: WASI preopened directories and host functions ([Extism][extism], [Zed caps][zed-caps]). The component model hides guest linear memory from the embedder ([BA Zulip][zulip-buf]).

**macOS distribution: this decides a lot.**
- Gatekeeper checks software that is *quarantined*. Apps that are not sandboxed do not quarantine their own downloads unless they set `LSFileQuarantineEnabled`; `curl` downloads carry no quarantine flag ([Eclectic Light][ecl-q], [Apple forum 706442][apple-te]). The conclusion that a part Mako downloads itself skips the Gatekeeper and notarization check is my inference. **Unchecked:** no Apple source here says it outright.
- **Native code (options a and b):** every arm64 executable must carry at least an ad-hoc signature ([Eclectic Light][ecl-sign]). Under the Hardened Runtime, which notarization requires, library validation loads only code "signed by Apple or with the same Team ID". The opt-out `disable-library-validation` "makes it harder to pass Gatekeeper" ([Apple forum 706437][apple-lib]). So a downloaded dylib or helper must be **codesigned with Mako's Team ID** before Mako releases it. Notarizing each part is advisable (**unchecked** whether it is strictly required when the file is not quarantined).
- **Wasm (option c):** a `.wasm` file is data to the OS (**unchecked**: no Apple source names Wasm). But a JIT (wasmtime with Cranelift, wasmer) makes the *host* need `com.apple.security.cs.allow-jit` under the Hardened Runtime, and on Apple silicon the write/execute toggling rules apply ([Apple JIT porting][apple-jit]). Loading a precompiled `.cwasm` also maps executable code, so it probably needs the same entitlement (**unchecked**). An **interpreter (wasmi) needs no JIT entitlement** (inference, **unchecked**). Net effect: Wasm swaps per-part signing and notarization for **one entitlement change to Mako's own signed binary**. Part integrity then rests entirely on Mako's own checksum or signature check (X2).

### 2.2 Can the candidate parts run as WebAssembly?

- **Pandoc: yes, officially.** Pandoc 3.9 shipped "an official wasm version". The blob is **16.1 MB compressed and about 58 MB uncompressed**, against a native static x86 binary of ">100 MB, IIRC" ([Haskell Discourse][pd-ann]). Limits of the official wrapper: no HTTP fetching, no external programs ("filters must be Lua"), no direct PDF output, and every input file passed explicitly ([pandoc/pandoc-wasm][pd-wasm]). The earlier haskell‑wasm build is a "standalone wasm32‑wasi module" runnable by wasmtime, but it listed "No lua support" because wasmtime then lacked exception handling ([haskell-wasm][pd-hw]). Wasmtime now lists exception handling as Tier 1 ([wt-props]). The two sources disagree on Lua; whether the official 3.9 blob runs under wasmtime with Lua is **unchecked**. Speed: no published numbers (**unchecked**). It still needs a 16–58 MB download, but it gives one artifact for all platforms instead of per-platform native builds.
- **DataFusion: partly.** The core crates compile for `wasm32-unknown-unknown` with default features off. That removes `bzip2` and, in `datafusion-common`, **the `parquet` dependency**. `datafusion-ffi` does not build ([DataFusion wasmtest][df-wasm]). The npm `datafusion-wasm` is "🚧 on the way" ([npm][df-npm]). wasm32‑wasi status, size and speed: **unchecked**. Single-threaded in practice (see 2.1).
- **Polars: poor.** Building for wasm32 hits C compression crates ("a pain"), a 32-bit overflow in `polars-arrow`, and maintainers who say they lack the bandwidth and expertise for WASM ([Polars #16729][polars]). No supported wasm32‑wasi build was found (**unchecked**).
- **Mermaid: needs no runtime at all.** It is JavaScript and runs in the WebKit view Mako already has. Its bundle is a few MB: mermaid.min.js was 2.8 MB at v10.3, and a later version is about 5 MB minified or about 3 MB tree-shaken ([mermaid discussion][mermaid]); version labels as reported there. It could be a lazily fetched *asset* rather than an extension. That framing is my inference.
- **Observation (inference, unchecked):** WebKit already contains a Wasm engine. pandoc.wasm is built to run in browsers ([pd-ann], [pd-wasm]), and DuckDB-Wasm exists for the browser ([ddb-wasm]). A fourth option, **(d) run Wasm parts inside the WebView**, would add no runtime to the core binary. It would inherit WebKit's JIT and sandbox, and data would cross the JS bridge. Whether Mako's WebView configuration allows this, and what it costs, is unchecked. If pursued, it is a candidate option for X1.

### 2.3 Passing data to a Wasm part

- **Tables:** the practical format is **Arrow IPC stream bytes**. One real plugin system sends Arrow IPC bytes both through Extism's bytes-in/bytes-out and through Component Model "alloc/copy/free through linear memory" ([uni-plugin-wasm-rt][uni]).
- **Copy cost:** with the component model a `list<u8>` becomes an owned `Vec`, which "implies copies". Zero-copy is "technically feasible… but not easy today". `stream<T>` is meant to help but had no concrete design at the time of that thread ([BA Zulip][zulip-buf]). Expect one copy in each direction. The 4 GB wasm32 limit caps the table size plus the engine's working set.
- **Documents (Pandoc):** input text in, output text out. The official wrapper takes stdin plus a `files` map and returns stdout, stderr, files and media ([pd-wasm]). This maps directly to a WIT `convert(args, input: list<u8>, files: list<tuple<string, list<u8>>>)`, or to WASI stdin/stdout and a preopened directory. That interface shape is an illustration and is unchecked.

### 2.4 Comparison for Mako

| | (a) Helper process (pipe) | (b) Native library in-process | (c) Wasm in an embedded runtime |
|---|---|---|---|
| Isolation | Crash isolation. OS sandbox possible (XPC-like) but no capability limit by default | None. A crash or exploit in the part is Mako's | Memory-safe sandbox. Capabilities only by grant (WASI, host functions) |
| Core size added | ~0 | ~0 (but the ABI must be stable) | wasmtime 1.2–2.1 MB runtime-only, or 19 MB with compiler ([wt-min]). wasmi unmeasured |
| Speed | Native, plus IPC copies | Native, zero-copy | JIT: roughly 1.5–2.5× slower in older browser data ([notsofast]). Interpreter much slower. Single-threaded. 4 GB cap |
| Mac friction | Per-part Team-ID codesigning (arm64 requires a signature). Notarization advisable | Same, plus library validation; same Team ID needed ([apple-lib]) | One-time `allow-jit` entitlement for a JIT. None for an interpreter (unchecked). Parts are data. A signed `.cwasm` would count as native code |
| Effort | Low. Pipe protocol, process lifecycle | Medium. C ABI or `abi_stable`, per-platform builds pinned to the Mako version (as DuckDB does) | Medium–high. WIT design, runtime embedding, Arrow-over-linear-memory glue. One artifact for all platforms |
| Pandoc | Good fit: stock binary, full features | Poor (Haskell) | Feasible: official pandoc.wasm. Lua under wasmtime unchecked |
| SQL engine | Good fit: Arrow IPC over a pipe | Good fit and fastest, but needs ABI pinning | DataFusion feasible without parquet, single-threaded. Polars poor |
| Mermaid | Unneeded | Unneeded | Unneeded: it is JS for the existing WebView |

**Reading of the evidence (my reasoning, not a recommendation of record):** (c) is real for Pandoc and plausible for DataFusion. It removes per-part Mac signing at the cost of a runtime (about 2 MB if precompiled, about 19 MB with the compiler) and probably a JIT entitlement. It costs speed and threads for the SQL engine, where (a) or (b) keep native performance. Mermaid does not need the extension mechanism. Option (d), Wasm inside the WebView, is unexamined and may dominate (c) for Pandoc.

## Evidence

Checked by fetching each linked source on 2026-12-08: Zed blog and capabilities docs; DuckDB extension distribution, overview, securing (v1.4) and Wasm extension docs; VS Code runtime security; Mozilla signing wiki; Figma "How plugins run"; Obsidian plugin security; JupyterLab 4.4 extensions; Typst package-manager blog; Pandoc Lua filters; Extism docs.rs; Envoy Wasm docs; Apple XPC guide, JIT porting guide, library-loading and trusted-execution forum posts; Eclectic Light on quarantine and on arm64 signing; Homebrew supply-chain doc; wasmtime minimal-embedding, precompiling and proposals docs; wasmi README and v0.32 blog; Jangda et al. abstract; WAMR arXiv paper; Haskell Discourse pandoc 3.9 announcement; pandoc/pandoc-wasm and haskell-wasm/pandoc-wasm READMEs; DataFusion wasmtest README; datafusion-wasm npm; Polars issue #16729; Mermaid bundle-size discussion; uni-plugin-wasm-rt ipc.rs; Bytecode Alliance Zulip on large buffers; rustc wasm32-wasip1-threads page. The V8 "Up to 4GB" post is cited from its search-result title only. Not fetched or not found: Chrome permission-warnings page (blocked), wasmer and wasmi binary sizes, Cranelift-vs-native speed, pandoc.wasm speed, Polars and DataFusion wasm32‑wasi builds, and any Apple statement on downloaded .wasm.

[zed-blog]: https://zed.dev/blog/zed-decoded-extensions
[zed-caps]: https://zed.dev/docs/extensions/capabilities
[vsc]: https://code.visualstudio.com/docs/configure/extensions/extension-runtime-security
[ff]: https://wiki.mozilla.org/Add-ons/Extension_Signing
[chrome]: https://developer.chrome.com/docs/extensions/develop/concepts/permission-warnings
[ddb-dist]: https://duckdb.org/docs/1.4/extensions/extension_distribution.html
[ddb-sec]: https://duckdb.org/docs/1.4/operations_manual/securing_duckdb/securing_extensions
[ddb-ov]: https://duckdb.org/docs/1.4/extensions/overview
[ddb-wasm]: https://duckdb.org/docs/1.4/clients/wasm/extensions
[figma]: https://developers.figma.com/docs/plugins/how-plugins-run
[obs]: https://obsidian.md/help/plugin-security
[jlab]: https://jupyterlab.readthedocs.io/en/4.4.x/user/extensions.html
[typst]: https://typst.app/blog/2023/package-manager
[pdlua]: https://pandoc.org/lua-filters.html
[extism]: https://docs.rs/crate/extism/latest
[envoy]: https://www.envoyproxy.io/docs/envoy/latest/intro/arch_overview/advanced/wasm
[xpc]: https://developer.apple.com/library/mac/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingXPCServices.html
[brew]: https://docs.brew.sh/Homebrew-Security-and-Supply-Chain
[wt-min]: https://docs.wasmtime.dev/examples-minimal.html
[wt-pre]: https://docs.wasmtime.dev/examples-pre-compiling-wasm.html
[wt-props]: https://docs.wasmtime.dev/stability-wasm-proposals.html
[notsofast]: https://arxiv.org/abs/1901.09056v3
[wamr]: https://arxiv.org/html/2405.09213v1
[wasmi32]: https://wasmi-labs.github.io/blog/posts/wasmi-v0.32
[v8-4gb]: https://v8.dev/blog/4gb-wasm-memory
[wasip1t]: https://doc.rust-lang.org/rustc/platform-support/wasm32-wasip1-threads.html
[zulip-buf]: https://bytecodealliance.github.io/zulip-archive/stream/217126-wasmtime/topic/Component.20Model.3A.20Passing.20Large.20Buffers.html
[ecl-q]: https://eclecticlight.co/2025/12/08/who-decides-to-quarantine-files/
[apple-te]: https://developer.apple.com/forums/thread/706442
[ecl-sign]: https://eclecticlight.co/2020/08/22/apple-silicon-macs-will-require-signed-code/
[apple-lib]: https://developer.apple.com/forums/thread/706437
[apple-jit]: https://developer.apple.com/documentation/apple-silicon/porting-just-in-time-compilers-to-apple-silicon.md
[pd-ann]: https://discourse.haskell.org/t/ann-pandoc-3-9-wasm/13659
[pd-wasm]: https://github.com/pandoc/pandoc-wasm
[pd-hw]: https://github.com/haskell-wasm/pandoc-wasm
[df-wasm]: https://apache.googlesource.com/datafusion-sandbox/+show/refs/heads/bash-directly/datafusion/wasmtest/README.md
[df-npm]: https://www.npmjs.com/package/datafusion-wasm
[polars]: https://github.com/pola-rs/polars/issues/16729
[mermaid]: https://github-users.yhajoa.workers.dev/orgs/mermaid-js/discussions/4314
[uni]: https://docs.rs/crate/uni-plugin-wasm-rt/2.0.6/source/src/ipc.rs
