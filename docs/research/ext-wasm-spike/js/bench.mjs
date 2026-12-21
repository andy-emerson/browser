import {readFileSync} from "node:fs";
import {createPandocInstance} from "./core.mjs";
const t=()=>performance.now();
const bin=readFileSync(process.argv[2]);
let t0=t(); const mod=await WebAssembly.compile(bin); let t1=t();
console.log(`compile ${(t1-t0).toFixed(0)} ms (${(bin.length/1e6).toFixed(1)} MB)`);
// createPandocInstance takes binary; pass Module works too for WebAssembly.instantiate
t0=t(); const p=await createPandocInstance(mod); t1=t();
console.log(`instantiate+hs_init ${(t1-t0).toFixed(0)} ms`);
const readme=readFileSync("/home/claude/spike-work/readme.md","utf8");
const big=readFileSync("/home/claude/spike-work/big.md","utf8");
const lua=readFileSync("/home/claude/spike-work/filter.lua","utf8");
async function run(label,opts,stdin,files){const a=t();const r=await p.convert(opts,stdin,files||{});const b=t();
 const out=opts["output-file"]? r.files[opts["output-file"]]:null;
 console.log(`${label}: ${(b-a).toFixed(0)} ms, stdout ${r.stdout.length} B${out?`, file ${out.size} B`:""}${r.stderr?`, stderr: ${r.stderr.slice(0,200)}`:""}`);return r;}
await run("readme->html (1st)",{from:"markdown",to:"html"},readme);
await run("readme->html (2nd)",{from:"markdown",to:"html"},readme);
await run("readme->html standalone",{from:"markdown",to:"html",standalone:true},readme);
const d=await run("readme->docx",{from:"markdown",to:"docx","output-file":"out.docx"},readme);
const r=await run("readme->html +lua",{from:"markdown",to:"html",filters:["f.lua"]},readme,{"f.lua":lua});
console.log("  lua effect:", /<h2/.test(r.stdout), /<strong>Mako<\/strong>/.test(r.stdout));
await run("big(1MB)->html",{from:"markdown",to:"html"},big);
await run("big(1MB)->docx",{from:"markdown",to:"docx","output-file":"big.docx"},big);
const {writeFileSync}=await import("node:fs");
writeFileSync("/home/claude/spike-work/node-readme.docx",new Uint8Array(await d.files["out.docx"].arrayBuffer()));
console.log("rss MB",(process.memoryUsage().rss/1e6).toFixed(0));
