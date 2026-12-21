//! Spike: run the official pandoc.wasm (npm pandoc-wasm 1.1.0, pandoc 3.10)
//! outside a browser, under an embedded Rust runtime, through WASI preview 1
//! only: one preopened host directory seen by the guest as "/", holding the
//! files the pandoc-wasm wrapper's `convert` export reads and writes by name
//! ("stdin", "stdout", "stderr", "warnings", the output file, Lua filters).
//! The host does what the npm package's `core.js` does in JS: call the
//! constructors, `hs_init_with_rtsopts`, then `convert(opts_ptr, opts_len)`
//! with the options as JSON in guest memory.
//!
//! Usage: ext-wasm-rt <pandoc.wasm|.cwasm> <job>...
//!   job = from:to:input[:output-file[:lua-filter]]   (output "-" = stdout)
//!   ext-wasm-rt --precompile <pandoc.wasm> <out.cwasm>   (wasmtime-cl only)
//! Results go to $SPIKE_OUT (default /tmp/ext-wasm-out).

use std::path::{Path, PathBuf};
use std::time::Instant;

struct Job {
    from: String,
    to: String,
    input: PathBuf,
    output: Option<String>,
    filter: Option<PathBuf>,
}

fn parse_job(s: &str) -> Job {
    let p: Vec<&str> = s.split(':').collect();
    Job {
        from: p[0].into(),
        to: p[1].into(),
        input: p[2].into(),
        output: p.get(3).filter(|o| **o != "-").map(|o| o.to_string()),
        filter: p.get(4).map(PathBuf::from),
    }
}

/// What a runtime has to offer the driver: guest calls and guest memory.
trait Guest {
    fn call0(&mut self, name: &str);
    fn call_i32(&mut self, name: &str, args: &[i32]) -> i32;
    fn write(&mut self, at: u32, bytes: &[u8]);
}

fn malloc(g: &mut dyn Guest, n: usize) -> u32 {
    g.call_i32("malloc", &[n as i32]) as u32
}

/// `core.js`'s start-up: constructors, then the Haskell RTS with argv.
fn init(g: &mut dyn Guest) {
    g.call0("__wasm_call_ctors");
    let args = ["pandoc.wasm", "+RTS", "-H64m", "-RTS"];
    let argc = malloc(g, 4);
    g.write(argc, &(args.len() as u32).to_le_bytes());
    let argv = malloc(g, 4 * (args.len() + 1));
    for (i, a) in args.iter().enumerate() {
        let p = malloc(g, a.len() + 1);
        let mut b = a.as_bytes().to_vec();
        b.push(0);
        g.write(p, &b);
        g.write(argv + 4 * i as u32, &p.to_le_bytes());
    }
    g.write(argv + 4 * args.len() as u32, &0u32.to_le_bytes());
    let argvp = malloc(g, 4);
    g.write(argvp, &argv.to_le_bytes());
    g.call_i32("hs_init_with_rtsopts", &[argc as i32, argvp as i32]);
}

/// One conversion, as `core.js`'s `convert`: the preopened folder is reset
/// to the job's files, the options go in as JSON, the results are read back.
fn convert(g: &mut dyn Guest, dir: &Path, job: &Job) -> (f64, usize, usize, String) {
    for e in std::fs::read_dir(dir).unwrap() {
        std::fs::remove_file(e.unwrap().path()).unwrap();
    }
    std::fs::copy(&job.input, dir.join("stdin")).unwrap();
    for f in ["stdout", "stderr", "warnings"] {
        std::fs::write(dir.join(f), b"").unwrap();
    }
    let mut opts = serde_json::json!({ "from": job.from, "to": job.to });
    if let Some(o) = &job.output {
        opts["output-file"] = o.clone().into();
        std::fs::write(dir.join(o), b"").unwrap();
    }
    if let Some(f) = &job.filter {
        std::fs::copy(f, dir.join("filter.lua")).unwrap();
        opts["filters"] = serde_json::json!(["filter.lua"]);
    }
    let s = opts.to_string();
    let t = Instant::now();
    let p = malloc(g, s.len());
    g.write(p, s.as_bytes());
    g.call_i32("convert", &[p as i32, s.len() as i32]);
    let ms = t.elapsed().as_secs_f64() * 1e3;
    let out = std::fs::read(dir.join("stdout")).unwrap();
    let file = job.output.as_ref().map(|o| std::fs::read(dir.join(o)).unwrap().len()).unwrap_or(0);
    let err = String::from_utf8_lossy(&std::fs::read(dir.join("stderr")).unwrap()).chars().take(300).collect();
    let keep = std::env::var("SPIKE_OUT").unwrap_or("/tmp/ext-wasm-out".into());
    std::fs::create_dir_all(&keep).unwrap();
    let name = format!("{}-{}", job.input.file_stem().unwrap().to_string_lossy(), job.to);
    std::fs::write(Path::new(&keep).join(format!("{name}.stdout")), &out).unwrap();
    if let Some(o) = &job.output {
        std::fs::copy(dir.join(o), Path::new(&keep).join(format!("{name}.{o}"))).unwrap();
    }
    (ms, out.len(), file, err)
}

fn peak_rss_mb() -> String {
    std::fs::read_to_string("/proc/self/status")
        .unwrap_or_default()
        .lines()
        .find(|l| l.starts_with("VmHWM"))
        .unwrap_or("VmHWM: ?")
        .to_string()
}

#[cfg(feature = "wasmi")]
mod rt {
    use super::Guest;
    use wasmi::{Engine, Extern, Linker, Memory, Module, Store, Val};
    use wasmi_wasi::{ambient_authority, Dir, WasiCtx, WasiCtxBuilder};
    pub const NAME: &str = "wasmi";
    pub struct G {
        store: Store<WasiCtx>,
        inst: wasmi::Instance,
        mem: Memory,
    }
    pub fn load(bytes: &[u8], dir: &std::path::Path) -> G {
        let mut cfg = wasmi::Config::default();
        cfg.wasm_simd(true);
        let engine = Engine::new(&cfg);
        let t = std::time::Instant::now();
        let module = Module::new(&engine, bytes).expect("compile");
        eprintln!("load/translate: {:.0} ms", t.elapsed().as_secs_f64() * 1e3);
        let args: Vec<String> = ["pandoc.wasm", "+RTS", "-H64m", "-RTS"].iter().map(|s| s.to_string()).collect();
        let wasi = WasiCtxBuilder::new()
            .args(&args)
            .unwrap()
            .preopened_dir(Dir::open_ambient_dir(dir, ambient_authority()).unwrap(), "/")
            .unwrap()
            .build();
        let mut store = Store::new(&engine, wasi);
        let mut linker = Linker::<WasiCtx>::new(&engine);
        wasmi_wasi::add_to_linker(&mut linker, |c| c).unwrap();
        let inst = linker.instantiate_and_start(&mut store, &module).expect("instantiate");
        let mem = match inst.get_export(&store, "memory") {
            Some(Extern::Memory(m)) => m,
            _ => panic!("no memory"),
        };
        G { store, inst, mem }
    }
    impl Guest for G {
        fn call0(&mut self, name: &str) {
            let f = self.inst.get_func(&self.store, name).unwrap();
            f.call(&mut self.store, &[], &mut []).unwrap();
        }
        fn call_i32(&mut self, name: &str, args: &[i32]) -> i32 {
            let f = self.inst.get_func(&self.store, name).unwrap();
            let a: Vec<Val> = args.iter().map(|v| Val::I32(*v)).collect();
            let n = f.ty(&self.store).results().len();
            let mut r = vec![Val::I32(0); n];
            f.call(&mut self.store, &a, &mut r).unwrap_or_else(|e| panic!("{name}: {e}"));
            r.first().and_then(|v| v.i32()).unwrap_or(0)
        }
        fn write(&mut self, at: u32, bytes: &[u8]) {
            self.mem.write(&mut self.store, at as usize, bytes).unwrap();
        }
    }
}

#[cfg(any(feature = "wasmtime-cl", feature = "wasmtime-rt"))]
mod rt {
    use super::Guest;
    use wasmtime::{Config, Engine, Linker, Memory, Module, Store, Val};
    use wasmtime_wasi::p1::WasiP1Ctx;
    use wasmtime_wasi::{FsPerms, WasiCtxBuilder};
    #[cfg(feature = "wasmtime-cl")]
    pub const NAME: &str = "wasmtime+cranelift";
    #[cfg(not(feature = "wasmtime-cl"))]
    pub const NAME: &str = "wasmtime runtime-only";
    pub struct G {
        store: Store<WasiP1Ctx>,
        inst: wasmtime::Instance,
        mem: Memory,
    }
    pub fn engine() -> Engine {
        #[allow(unused_mut)]
        let mut c = Config::new();
        // SPIKE_SERIAL=1: compile functions one at a time (Cranelift's peak
        // memory on the 58 MB module was over 3.4 GB in parallel on 2 cores).
        #[cfg(feature = "wasmtime-cl")]
        if std::env::var("SPIKE_SERIAL").is_ok() {
            c.parallel_compilation(false);
        }
        // SPIKE_LEGACY=1: wasmtime's hidden, deprecated, spec-test-only switch
        // for the legacy exception-handling instructions (try/catch) that
        // pandoc.wasm uses. Not a supported configuration.
        if std::env::var("SPIKE_LEGACY").is_ok() {
            #[allow(deprecated)]
            c.wasm_legacy_exceptions(true);
        }
        // SPIKE_OPT=none: Cranelift without optimisation passes.
        #[cfg(feature = "wasmtime-cl")]
        if std::env::var("SPIKE_OPT").as_deref() == Ok("none") {
            c.cranelift_opt_level(wasmtime::OptLevel::None);
        }
        Engine::new(&c).unwrap()
    }
    #[cfg(feature = "wasmtime-cl")]
    pub fn precompile(wasm: &[u8]) -> Vec<u8> {
        engine().precompile_module(wasm).unwrap()
    }
    pub fn load(bytes: &[u8], dir: &std::path::Path) -> G {
        let engine = engine();
        let t = std::time::Instant::now();
        let module = if bytes.starts_with(b"\0asm") {
            #[cfg(feature = "wasmtime-cl")]
            {
                Module::new(&engine, bytes).expect("compile")
            }
            #[cfg(not(feature = "wasmtime-cl"))]
            panic!("runtime-only build needs a .cwasm")
        } else {
            unsafe { Module::deserialize(&engine, bytes).expect("deserialize") }
        };
        eprintln!("load/compile: {:.0} ms", t.elapsed().as_secs_f64() * 1e3);
        let wasi = WasiCtxBuilder::new()
            .args(&["pandoc.wasm", "+RTS", "-H64m", "-RTS"])
            .preopened_dir(dir, "/", FsPerms::ReadWrite)
            .unwrap()
            .build_p1();
        let mut store = Store::new(&engine, wasi);
        let mut linker = Linker::<WasiP1Ctx>::new(&engine);
        wasmtime_wasi::p1::add_to_linker_sync(&mut linker, |c| c).unwrap();
        let inst = linker.instantiate(&mut store, &module).expect("instantiate");
        let mem = inst.get_memory(&mut store, "memory").unwrap();
        G { store, inst, mem }
    }
    impl Guest for G {
        fn call0(&mut self, name: &str) {
            let f = self.inst.get_func(&mut self.store, name).unwrap();
            f.call(&mut self.store, &[], &mut []).unwrap();
        }
        fn call_i32(&mut self, name: &str, args: &[i32]) -> i32 {
            let f = self.inst.get_func(&mut self.store, name).unwrap();
            let a: Vec<Val> = args.iter().map(|v| Val::I32(*v)).collect();
            let n = f.ty(&self.store).results().len();
            let mut r = vec![Val::I32(0); n];
            f.call(&mut self.store, &a, &mut r).unwrap_or_else(|e| panic!("{name}: {e:?}"));
            r.first().and_then(|v| v.i32()).unwrap_or(0)
        }
        fn write(&mut self, at: u32, bytes: &[u8]) {
            self.mem.write(&mut self.store, at as usize, bytes).unwrap();
        }
    }
}

#[cfg(not(any(feature = "wasmi", feature = "wasmtime-cl", feature = "wasmtime-rt")))]
mod rt {
    // The baseline: the same host with no runtime, for the size delta.
    pub const NAME: &str = "none";
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    println!("runtime: {}", rt::NAME);
    #[cfg(feature = "wasmtime-cl")]
    if args.get(1).map(|s| s.as_str()) == Some("--precompile") {
        let t = Instant::now();
        let out = rt::precompile(&std::fs::read(&args[2]).unwrap());
        std::fs::write(&args[3], &out).unwrap();
        println!("precompiled in {:.0} ms, {} bytes", t.elapsed().as_secs_f64() * 1e3, out.len());
        return;
    }
    #[cfg(any(feature = "wasmi", feature = "wasmtime-cl", feature = "wasmtime-rt"))]
    {
        let bytes = std::fs::read(&args[1]).unwrap();
        let dir = std::env::temp_dir().join(format!("ext-wasm-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let t = Instant::now();
        let mut g = rt::load(&bytes, &dir);
        println!("load+instantiate: {:.0} ms", t.elapsed().as_secs_f64() * 1e3);
        let t = Instant::now();
        init(&mut g);
        println!("hs_init: {:.0} ms", t.elapsed().as_secs_f64() * 1e3);
        for j in &args[2..] {
            let job = parse_job(j);
            let (ms, out, file, err) = convert(&mut g, &dir, &job);
            println!("{j}: {ms:.0} ms, stdout {out} B, file {file} B{}", if err.is_empty() { String::new() } else { format!(", stderr: {err}") });
        }
        println!("{}", peak_rss_mb());
        let _ = std::fs::remove_dir_all(&dir);
    }
    let _ = (&args, peak_rss_mb as fn() -> String);
}
