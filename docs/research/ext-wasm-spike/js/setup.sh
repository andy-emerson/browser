#!/bin/sh
# Spike setup (not a build step of the browser). Makes, in the current
# folder: node_modules with npm pandoc-wasm 1.1.0 (pandoc 3.10) and its WASI
# shim; core.mjs, the package's core.js patched to accept an already
# compiled WebAssembly.Module (so compile and instantiate time separately);
# and pandoc-glue.js, shim + core bundled as one inline-able script that sets
# window.createPandocInstance (for ../wk/page.html).
# core.js is GPL-2.0-or-later, so it is patched here, not copied into the repo.
set -e
npm init -y >/dev/null
npm install --no-save pandoc-wasm@1.1.0 esbuild@0.27
sed -e 's#}).then(({instance}) => {#}).then(r => { const instance = r.instance || r;#' \
    node_modules/pandoc-wasm/src/core.js > core.mjs
npx esbuild entry.mjs --bundle --format=iife --minify --outfile=pandoc-glue.js
cp node_modules/pandoc-wasm/src/pandoc.wasm .
# Node run: node bench.mjs pandoc.wasm  (reads /home/claude/spike-work/{readme.md,big.md,filter.lua})
