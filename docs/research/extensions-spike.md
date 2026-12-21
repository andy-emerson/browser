# Extensions spike: WebAssembly parts, options (c) and (d)

Spike run on 2026-12-08. It is exploration only and nothing here merges. The harnesses were on the throwaway branch `spike/ext-wasm` (commit 91c8b85) and are kept beside this note in `ext-wasm-spike/`:

- `wk/` is a wry 0.57.1 + tao 0.37.2 host. It uses the browser's `Cargo.lock`, so it has the same wry, tao and webkit2gtk. It serves `app://localhost/…` with a Content-Security-Policy header on every response and reports through `window.ipc`. This copies how `build_trusted_view` and `serve` work in `src/wrapper/mod.md`, but it is a separate program, not Mako.
- `rt/` is a Rust WASI preview 1 driver for pandoc.wasm. It builds four variants: none, wasmi, wasmtime runtime-only, and wasmtime with Cranelift.
- `js/` holds a Node bench and the script that makes the glue.

**Machine.** A 2-core x86_64 VM under Xvfb with WebKitGTK 2.52.6. Bash processes share a 6 GB memory cgroup with other jobs that were running at the same time (another agent's builds and integration tests). Timings are single runs on a noisy machine unless a row says otherwise. Treat them as an order of magnitude, not a benchmark.

**The artifact.** pandoc.wasm comes from npm `pandoc-wasm` 1.1.0, which is pandoc 3.10 (`pandoc-version.txt`). It is 58,580,800 bytes uncompressed, and the npm tarball carries a provenance attestation. The GitHub API for pandoc/pandoc-wasm was not reachable from this session ("GitHub access to this repository is not enabled"), so the release assets were not checked. npm worked.

**What the module is.** Read from `WebAssembly.Module.imports/exports` in Node:
- Its imports are WASI preview 1 only (`wasi_snapshot_preview1.*`: fd, path, clock, random, poll_oneoff, proc_exit). There are no JS imports.
- Its exports are `memory`, `__wasm_call_ctors`, `_start`, `convert`, `query`, `malloc` and `hs_init_with_rtsopts`.
- The npm wrapper (`core.js`) runs it as a *reactor*. The steps are: call the constructors, call `hs_init_with_rtsopts` with argv `pandoc.wasm +RTS -H64m -RTS`, then `convert(ptr, len)` with the options as JSON in guest memory. Input and output are files in an in-memory preopened `/`: `stdin`, `stdout`, `stderr`, `warnings`, the `output-file`, and any filter files. There are no network imports at all.
- The module uses **SIMD** and the **legacy exception-handling instructions** (`try`/`catch`, not the standardised `exnref` form). This decides question 2 (below).

---

## 1. Option (d): pandoc.wasm in our own WebView (WebKitGTK)

**It works.** A page served by our scheme loaded pandoc.wasm, converted Mako's README.md (11 KB) and a 1 MB Markdown file to HTML and to docx, and returned the files to Rust. Each docx is a valid zip of 16 entries (`zipfile.testzip()` found no errors), and native pandoc 3.1.3 reads `wk-readme.docx` back to the README's text. The Lua filter ran: it shifted headings to `<h2>` and made "Mako" bold.

### CSP

Measured in `wk` by setting the header per run.

| Policy (served as a header from `app://localhost`) | Result |
|---|---|
| Mako's `PAGE_CSP` exactly (`default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'`) | `fetch` of the module is refused: violation `connect-src app://localhost/pandoc.wasm` |
| `PAGE_CSP` + `connect-src app://localhost` | The fetch works. `WebAssembly.compile` (async) **succeeds**, but `WebAssembly.instantiate` is refused: "Refused to create a WebAssembly object because 'unsafe-eval' or 'wasm-unsafe-eval' is not an allowed source of script". The synchronous `new WebAssembly.Module` is refused the same way |
| `PAGE_CSP` + `connect-src app://localhost` + `'wasm-unsafe-eval'` in `script-src` | Everything works. `eval("1")` is still refused, so `'wasm-unsafe-eval'` does not open up JS eval |

So a part's page needs two additions to the trusted-page policy:
- `script-src … 'wasm-unsafe-eval'`;
- a way to get the 58 MB of bytes in, here `connect-src app://localhost`.

WebKit lets async compile through without the keyword and blocks only at instantiation. That is a WebKit quirk; the point is that nothing runs without the keyword.

Other observations from the same page:
- `SharedArrayBuffer` is `undefined` and `crossOriginIsolated` is `false` in this page. **pandoc.wasm does not need SharedArrayBuffer or threads**: everything above ran without them. No COOP/COEP headers were needed.

### Timings

WebKitGTK 2.52.6, default JSC tiers. Three runs: run2 / run3 / run4; ms; module served from `app://`.

| Step | WebKitGTK | Node 22 / V8, 1 run |
|---|---|---|
| fetch 58.6 MB from `app://` | 605 / — / 529 | n/a (read from disk) |
| `WebAssembly.compile` | 924 / 800 / 785 | 619 |
| instantiate + `hs_init` | 856 / 815 / 586 | 397 |
| README → HTML, 1st call (warm-up) | 1333 / 1290 / 1119 | 5355 |
| README → HTML, 2nd call | 193 / 184 / 192 | 460 |
| README → docx | 594 / 524 / 448 | 554 |
| README → HTML + Lua filter | 295 / 298 / 225 | 776 |
| 1 MB .md → HTML (3.8 MB out) | 7163 / 7226 / 5884 | 14738 |
| 1 MB .md → docx (619 KB out) | 6081 / 5795 / 5727 | 9842 |

**Cold start.** From page load to the first conversion finished takes about 4–4.6 s here. That is fetch plus compile plus init plus a first call that is about 1.1–1.3 s slower than later calls, which suggests lazy tier-up.

**Native pandoc, for scale only.** The installed native pandoc is **3.1.3, a different version**. On the 1 MB file it took 2.2 s to HTML and 2.3 s to docx, and 0.22 s for the README to HTML. So Wasm in WebKit is roughly 2.5–3.3× native on the big file. Same-version native is **unchecked**.

**Memory.** Peak RSS (VmHWM) of our WebKitWebProcess:
- 1.45 GB for the full run including the 1 MB conversions (four runs: 1,452,696 / 1,445,912 / 1,453,552 / 1,456,556 kB);
- 971 MB after only fetch and compile (the run where instantiation was refused);
- about 249 MB for the page before it fetched the module.

Node's whole process was 597 MB RSS after the same job list. That is not comparable: V8 compiles lazily and it is a different process model.

**JIT is used.** JSC options passed in the environment reach the web process:
- `JSC_useBBQJIT=false JSC_useOMGJIT=false` makes compile fail: "JIT is disabled, but the entrypoint for 1 requires JIT". So there is no interpreter-only path for this module in this build.
- `JSC_useOMGJIT=false` (baseline BBQ JIT only) works, but the 1 MB conversions take 11.9 s and 12.4 s against 5.7–7.2 s with OMG.

So both of JSC's Wasm JIT tiers are in use by default. A platform build with JIT disabled could not run it. **Unchecked:** whether any target WebKit (macOS WKWebView; WebKitGTK on non-x86 distros) disables the Wasm JIT.

### Getting a 1 MB document in and files out

**In.** `fetch("app://localhost/big.md")` took 19–34 ms for the 1 MB text. Passing it to `convert` is a JS string → `TextEncoder` → the shim's in-memory file; that cost is included in the conversion time.

**Out, through the IPC bridge as base64.** For the 619 KB docx, base64 encoding took 13–16 ms and `postMessage` 1–4 ms on the page side, giving an 826 KB message, which Rust decodes. **But Mako's bridge refuses this as it stands**: trusted views' messages are capped at `MAX_MESSAGE_BYTES` = 16 KiB, checked before parsing (`src/ui.md`, "Parsing"). Even the 21.6 KB message for the 16 KB README docx is over that cap. A part would need its own message kind with its own cap, as the terminal has (`6 * MAX_PASTE_BYTES + 1024`), or the next route.

**Out, as a POST to our own scheme.** `fetch("app://localhost/upload/…", {method: "POST", body})` delivers raw bytes to the Rust handler with no base64:
- 619,438 bytes in 88 ms round trip, byte-identical to the IPC copy (`cmp`).
- This needs wry's **`linux-body`** feature. Without it, wry 0.57.1 hands Rust an empty body: 0 bytes received.
- With `linux-body`, a `Blob` body **crashed the host** with a segfault (1 run), and a `Uint8Array` body worked (1 run). Unexplained and not reproduced further.
- On macOS a POST body to a custom scheme handler: **unchecked**.

---

## 2. Option (c): an embedded runtime in Rust

### Size

`rt` crate, the browser's release profile (no LTO, opt 3; Mako sets no `[profile.release]`). The binaries are stripped with `strip`. The baseline is the same program with no runtime; the delta is the cost.

| Variant | Stripped | Delta |
|---|---|---|
| none (baseline: std + serde_json) | 346,160 B | — |
| wasmi 2.0.5 + wasmi_wasi (wasi-common 36), SIMD off | 3,549,384 B | +3.2 MB |
| wasmi 2.0.5 + wasmi_wasi, `simd` feature (pandoc needs it) | 4,516,168 B | **+4.2 MB** |
| wasmtime 51.0.1 runtime-only (`runtime, std, gc, gc-drc`) + wasmtime-wasi `p1` | 3,601,704 B | **+3.3 MB** |
| the same + `cranelift` + `parallel-compilation` | 14,226,952 B | **+13.9 MB** |

For reference, Mako's current stripped release is 21.6 MB (`targets/w7`, stripped copy).

- These deltas were measured on a minimal host, not inside Mako. Shared dependencies would make Mako's real delta a little smaller (**unchecked**).
- `gc` is in the wasmtime row because wasmtime gates exception handling behind its GC support ("exceptions support requires garbage collection (GC) to be enabled in the build"), and pandoc.wasm needs exceptions.
- wasmtime-wasi's `p1` feature pulls in `p2`, and with it the component model and async.

### Can pandoc.wasm run outside a browser?

Yes in principle: it needs only WASI p1, and **no JS shim** beyond the host doing `core.js`'s reactor start-up, which `rt/src/main.rs` does in about 30 lines. **In practice it did not run in either Rust runtime:**

- **wasmi 2.0.5:** with SIMD off it fails with "SIMD support is not enabled". With SIMD on it fails with "**exceptions proposal not enabled**" at offset 622711. wasmi 2.0.5's `Config` has no exception-handling switch at all (`src/engine/config.rs` lists mutable-global through relaxed-simd). **pandoc.wasm cannot run under wasmi.**
- **wasmtime 51.0.1 + Cranelift:**
  - With default settings, parsing fails with "exceptions proposal not enabled" until the `gc` feature is on.
  - With `gc` on, it is **OOM-killed** while compiling (3.4 GB RSS, parallel).
  - Serial with `OptLevel::None`, it gets to function 505016 (byte offset 20.9 MB of 58.6 MB) and fails: "**legacy_exceptions feature required for try instruction**".
  - wasmtime's switch for that, `wasm_legacy_exceptions`, is `#[doc(hidden)]` and deprecated ("only exists for internal usage with the spec testsuite"). Setting it gives "the wasm_legacy_exceptions feature is not supported on this compiler configuration".
  - **So the official blob as shipped cannot run under wasmtime 51.**
- **wasmtime on a translated copy:** binaryen 132 (npm) `wasm-opt --translate-to-exnref` turned the legacy instructions into standard `exnref` EH in 18 s. The output is 58.65 MB. With `--all-features` it also emitted compact imports that wasmtime rejects, so the features have to be listed explicitly. wasmtime then **parses the copy**, but Cranelift compiling it was OOM-killed every time:
  - parallel: at 5.2 GB RSS;
  - serial: at 4.3 GB and 3.7 GB;
  - serial with opt-level none: at 2.7 GB, while other jobs held memory.
  - Whether it compiles with enough memory, how big the `.cwasm` would be, whether it then converts correctly, and how fast are all **unchecked**. What is measured is that ahead-of-time compiling this module with Cranelift takes more than 4 GB of memory, which is above what a browser could do on a user's machine at install time. It would have to be precompiled on our side and shipped as a `.cwasm`, which the research treats as native code (signing).
- **Conversion timings under wasmi and wasmtime:** **not measured**, because neither ran.
- **Lua filters:** they work in the official blob under V8 and under JSC (measured, above). Under wasmtime they are **unchecked**, since nothing ran. The Lua in this build is what uses the legacy EH instructions; that is **an inference**, not checked per function.

**Net for (c) with Pandoc.** The official artifact is built for browser engines. They implement legacy EH, as the Node and WebKitGTK runs show. The two Rust runtimes do not. Using (c) for Pandoc means one of:
- our own build of pandoc for standard EH;
- a binaryen post-processing step plus a heavy offline precompile;
- waiting for upstream.

---

## 3. Chromium (CEF) portability

This section is from reading and citations only; CEF cannot run here.

- **Same JS API: yes.** `WebAssembly.*` is part of V8's JS global in any page, and the Node run above shows V8 compiling and running this exact module with the same `core.js` path. That is evidence for V8, not for CEF's renderer.
- **CSP: the same keyword.** Chromium shipped `'wasm-unsafe-eval'`, a CSP source keyword "that would allow a web page to compile and execute WebAssembly modules" (milestone M96, [blink-dev Intent to Ship](https://groups.google.com/a/chromium.org/g/blink-dev/c/5U_SgZ3r8QI/m/pnOzK2S3BAAJ)). The CEF build's trusted pages use the same `PAGE_CSP` string (`mako-browser/src/main.rs:56`), so they would need the same two additions as on WebKit.
  - **Unchecked:** whether Chromium, unlike WebKit, also blocks `WebAssembly.compile` itself (the CSP spec gates compilation); it makes no difference once the keyword is present.
- **Custom scheme: one flag is missing.** The CEF build registers `app` with `STANDARD | SECURE | CORS_ENABLED` (`src/main.rs:2541`, `src/bin/mako_helper.rs:111`). CEF's scheme options say "If FetchEnabled is set the scheme can perform Fetch API requests" ([CefSharp SchemeOptions](https://cefsharp.github.io/api/95.7.x/html/T_CefSharp_Enums_SchemeOptions.htm)). So a part page that `fetch`es its `.wasm` (or POSTs results) from `app://` would need `CEF_SCHEME_OPTION_FETCH_ENABLED` added. That is inference from the docs and **unchecked** in a run.
  - The CEF handler serves bodies from an in-memory `StreamResourceHandler`. Serving 58 MB that way is **unchecked**.
- **Option (c) is engine-independent.** It runs entirely on the Rust side and talks to the page, if at all, only through Mako's own bridge. Nothing in `rt/` touches WebKit. The engine-specific part is only how results reach the UI, which is the same as for any Rust feature. That is a design reading, not a run on CEF.
- **Option (d) is engine-dependent in the details** (CSP, scheme flags, body delivery, JIT availability), but portable in the API.

---

## 4. What a part could do beyond a web app's limits

A web app here means a page in a content view: no bridge, web origin, the browser's normal limits.

### (d) Wasm in a trusted page of ours

The part is confined by the WebView. It gains only what the Rust host chooses to answer.

- **Can (by our grant):**
  - get the bytes of a file the user chose in Mako's own picker. Rust reads the file and serves it from `app://` or passes it in. The page never sees the path or the folder.
  - hand back output files for Rust to write where the user chose: by bridge message (needs a larger cap than 16 KiB) or by POST to the scheme (needs wry `linux-body`).
  - run long after the user's page has gone, since it lives in its own view.
  - use the JIT and Wasm SIMD.
- **Cannot:**
  - open arbitrary files or folders. The WASI preopen is the shim's in-memory map, and the host is not reached except through fetch or IPC that Rust answers.
  - spawn processes, open sockets or reach the network, given `default-src 'none'` and `connect-src` limited to our origin. pandoc.wasm imports no sockets anyway.
  - use threads or `SharedArrayBuffer`: they are absent here, and enabling them needs cross-origin isolation headers (**unchecked** on `app://`).
  - exceed wasm32's 4 GB.
  - get past the web process's sandbox and memory limits.
  - escape `eval` refusal: `'wasm-unsafe-eval'` does not grant JS `eval` (measured).

### (c) Wasm in an embedded Rust runtime

The part is confined by the runtime. It gains exactly the imports we link.

- **Can (by our grant):**
  - real host files via **WASI preopens**: one host folder per grant, read-only or read-write (`FsPerms` in wasmtime-wasi, a cap-std `Dir` in wasmi_wasi). `rt` preopens a per-run temp folder as `/`.
  - **host functions** we define: read a user-chosen file by handle, write an output, report progress, ask for an Arrow table.
  - run off the UI thread, in Rust, without a WebView.
  - be stopped by fuel or epoch interruption (wasmtime) or fuel (wasmi). This is **unchecked** in this spike.
- **Cannot:**
  - touch anything not preopened or linked: no ambient filesystem, environment variables (we passed none), clocks beyond WASI's, or network (WASI p1 has no socket creation).
  - use threads in practice: wasm32-wasip1-threads is experimental (research §2.1).
  - exceed the 4 GB cap.
  - use JIT without Cranelift: runtime-only wasmtime needs a precompiled `.cwasm`, which counts as native code.
  - run proposals the runtime lacks. This is the one that bit here: legacy EH in both runtimes, and EH entirely in wasmi.

**What neither gives.** Running a stock native tool with its full feature set: pandoc's PDF output via LaTeX, external filters, HTTP fetching. Those stay with option (a), a helper process.

---

## Summary for the X1 decision

These are readings of the evidence above, not a recommendation of record.

1. **(d) is proven for Pandoc on WebKitGTK.** It adds no binary size and uses the JIT. A trusted page needs `'wasm-unsafe-eval'` plus a way to get the bytes in. Costs: about 4–4.6 s cold start, about 1.45 GB peak in the web process, about 2.5–3× native on a 1 MB file. It also needs a bridge path for files larger than 16 KiB.
2. **(c) is not proven for Pandoc.** The official blob uses legacy exception handling, which neither wasmi nor wasmtime 51 accepts, and a translated copy would not compile within the memory available here. The runtime costs +3.3 MB for wasmtime runtime-only, +4.2 MB for wasmi and +13.9 MB with Cranelift.
3. **Portability:** (d) maps to CEF with the same CSP keyword and an added `FETCH_ENABLED` scheme flag (by citation). (c) is engine-independent by construction.

---

Evidence: Every row above was run on 2026-12-08 in `/home/claude/spike-work`, unless the row says otherwise.
- `node bench.mjs pandoc.wasm` (Node 22.23.5): the Node column and Lua effect true/true.
- `xvfb-run -a ./wk`, WebKitGTK 2.52.6, logs `wk-run1.log` … `wk-run5.log`, `wk-run-nojit.log`, `wk-run-bbq.log`:
  - the CSP table;
  - three full timing runs;
  - JIT-disabled and BBQ-only runs;
  - base64 and POST file return, with `cmp` byte-identical;
  - VmHWM from `/proc`.
- `python3 zipfile.testzip` (no errors, 16 entries each) and `pandoc -f docx` read-back: docx validity.
- `time pandoc` 3.1.3: the native figures, a different version.
- `strip` + `ls -l` of four `rt` builds: the sizes.
- `rt-wasmi` / `rt-wasmtime-cl`: the runtime failures, with the error texts quoted.
- `wasm-opt --translate-to-exnref` (binaryen 132): 18 s.
- Four Cranelift precompiles: each exit 137, with the peak RSS sampled by `ps`.

Not run:
- pandoc under wasmtime or wasmi to completion, or with Lua;
- anything on CEF, macOS, or a same-version native pandoc;
- threads or COOP/COEP on `app://`;
- fuel or epoch limits;
- repeated runs of the Node bench and of the Blob-POST crash.

Harness code: `ext-wasm-spike/` beside this note (from branch `spike/ext-wasm` @ 91c8b85).
