// The W7 probe (W7's first task): what W7's sort and filter cost Mako.
// Its size in the binary, the memory a whole table takes, and what asking
// the OS for available memory takes.
//
// Not part of the browser. `tests/measure/w7.sh` builds Mako several times:
// once as it is, and once per variant with that variant's dependencies
// added and this module compiled into the binary with the variant's
// features, entered from `main` when the first argument is `--probe`. The
// parts, by feature:
//   probe-kernels  sort (arrow-ord's lexsort, arrow-select's take) and
//                  filter (arrow-ord's comparisons, arrow-arith's Kleene
//                  and/or/not and is_null, arrow-select's filter), over a
//                  whole Arrow IPC file read with the reader Mako already
//                  has; the filter is given in postfix words (below)
//   probe-like     LIKE (arrow-string) in the filter
//   probe-sql      the filter given as SQL's WHERE syntax, parsed by
//                  sqlparser and turned into the same filter
//   probe-sysinfo  available memory through the sysinfo crate
//   probe-meminfo  available memory read directly: /proc/meminfo on Linux,
//                  host_statistics64 on macOS
//   probe-bench    the fixtures and the whole-table reads, timed and
//                  measured (only the bench build has it; its size is not
//                  compared, as its writers are not W7's)
// Each kernel is called through Arrow's `dyn Array` interface on columns
// read at run time, so the linker keeps every type's code, as W7 will.
//
// Usage (inside a probe build):
//   mako-browser --probe query FILE.arrow SORT WORDS...   (probe-kernels)
//       reads the Arrow IPC file whole, sorts it by SORT (`col:asc,col:desc`
//       or `-`), filters it by WORDS and prints `rows=<n> first=<id>`.
//       Without probe-sql WORDS are postfix: `qty 5000 lt name %7% like
//       and date null or city alpha eq not and` (lt le gt ge eq ne; like nlike; null notnull;
//       not and or). With probe-sql WORDS are one WHERE expression:
//       `(qty < 5000 AND name LIKE '%7%' OR date IS NULL) AND NOT city = 'alpha'`.
//   mako-browser --probe memory N   (probe-sysinfo or probe-meminfo)
//       asks for available memory N times each way the build has, and
//       prints `<way> bytes=<n> us=<microseconds per call, mean>`,
//       `first_us=<the first call>`.
//   mako-browser --probe generate DIR ROWS   (probe-bench)
//       writes DIR/rows.{csv,parquet,arrow,ndjson}, rows-snappy.parquet,
//       rows-zstd.parquet and rows-zstd.arrow: ROWS rows of
//       tests/measure/arrow_probe.rs's columns (id, qty, price, ratio, name,
//       city, date), same generator.
//   mako-browser --probe whole FILE cold|warm typed|text   (probe-bench)
//       reads FILE whole (cold: dropped from the page cache first, Linux
//       only); typed: CSV and NDJSON with the column types inferred from
//       the first 1000 rows, as the viewer infers them; text: every column
//       text, as the viewer decodes them today. Then joins the batches into
//       one, sorts it (city ascending, price descending, then row order),
//       and filters it (the filter above). Prints one line of key=value:
//       file bytes, ms per step, the Arrow arrays' bytes (the bytes their
//       values take, not counting spare capacity or buffers shared with
//       the rest of a file's batch: get_slice_memory_size), and the process's peak resident memory above its start
//       after each step (getrusage's ru_maxrss).

use std::error::Error;

type Result<T> = std::result::Result<T, Box<dyn Error>>;

/// Runs the probe when the first argument is `--probe`; returns the exit
/// status, or `None` for a normal launch.
pub fn run() -> Option<i32> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().map(String::as_str) != Some("--probe") {
        return None;
    }
    let args: Vec<&str> = args[1..].iter().map(String::as_str).collect();
    Some(match dispatch(&args) {
        Ok(()) => 0,
        Err(e) => {
            eprintln!("w7-probe: {e}");
            1
        }
    })
}

fn dispatch(args: &[&str]) -> Result<()> {
    match args {
        #[cfg(feature = "probe-kernels")]
        ["query", file, sort, words @ ..] => engine::query(file, sort, words),
        #[cfg(any(feature = "probe-sysinfo", feature = "probe-meminfo"))]
        ["memory", n] => memory::command(n.parse()?),
        #[cfg(feature = "probe-bench")]
        ["generate", dir, rows] => bench::generate(std::path::Path::new(dir), rows.parse()?),
        #[cfg(feature = "probe-bench")]
        ["whole", file, temp, mode] => bench::whole(file, *temp == "cold", *mode == "text"),
        _ => Err(format!("usage: see tests/measure/w7_probe.rs (got {args:?})").into()),
    }
}

#[cfg(feature = "probe-kernels")]
mod engine {
    use super::Result;
    use arrow_array::cast::AsArray;
    use arrow_array::types::*;
    use arrow_array::{Array, ArrayRef, BooleanArray, PrimitiveArray, RecordBatch, Scalar, StringArray, UInt32Array};
    use arrow_cast::parse::Parser;
    use arrow_schema::{DataType, SortOptions};
    use std::sync::Arc;

    #[derive(Debug, Clone, Copy)]
    pub enum Op {
        Eq,
        NotEq,
        Lt,
        LtEq,
        Gt,
        GtEq,
    }

    /// A filter: what W7's WHERE subset can say.
    #[derive(Debug)]
    #[cfg_attr(not(feature = "probe-like"), allow(dead_code))]
    pub enum Pred {
        Cmp(String, Op, String),
        Like(String, String, bool),
        IsNull(String, bool),
        Not(Box<Pred>),
        And(Box<Pred>, Box<Pred>),
        Or(Box<Pred>, Box<Pred>),
    }

    /// Sorts by `keys` (column, descending), empty cells last, ties in row
    /// order: arrow-ord's lexsort is not stable, so the row number is the
    /// last key.
    pub fn sort(batch: &RecordBatch, keys: &[(usize, bool)]) -> Result<RecordBatch> {
        use arrow_ord::sort::{lexsort_to_indices, SortColumn};
        let rows: ArrayRef = Arc::new(UInt32Array::from_iter_values(0..batch.num_rows() as u32));
        let mut columns: Vec<SortColumn> = keys
            .iter()
            .map(|&(c, descending)| SortColumn {
                values: batch.column(c).clone(),
                options: Some(SortOptions { descending, nulls_first: false }),
            })
            .collect();
        columns.push(SortColumn { values: rows, options: None });
        let indices = lexsort_to_indices(&columns, None)?;
        Ok(arrow_select::take::take_record_batch(batch, &indices)?)
    }

    pub fn filter(batch: &RecordBatch, pred: &Pred) -> Result<RecordBatch> {
        let mask = eval(batch, pred)?;
        Ok(arrow_select::filter::filter_record_batch(batch, &mask)?)
    }

    fn column<'a>(batch: &'a RecordBatch, name: &str) -> Result<&'a ArrayRef> {
        batch.column_by_name(name).ok_or_else(|| format!("no column named {name}").into())
    }

    /// The literal as a one-value array of the column's type.
    fn literal(column: &ArrayRef, text: &str) -> Result<Scalar<ArrayRef>> {
        fn prim<T: ArrowPrimitiveType + Parser>(text: &str) -> Result<ArrayRef> {
            let v = T::parse(text).ok_or_else(|| format!("not a {}: {text}", T::DATA_TYPE))?;
            Ok(Arc::new(PrimitiveArray::<T>::from_iter_values([v])))
        }
        let value: ArrayRef = match column.data_type() {
            DataType::Utf8 => Arc::new(StringArray::from(vec![text])),
            DataType::Boolean => Arc::new(BooleanArray::from(vec![text.parse::<bool>()?])),
            DataType::Int8 => prim::<Int8Type>(text)?,
            DataType::Int16 => prim::<Int16Type>(text)?,
            DataType::Int32 => prim::<Int32Type>(text)?,
            DataType::Int64 => prim::<Int64Type>(text)?,
            DataType::UInt8 => prim::<UInt8Type>(text)?,
            DataType::UInt16 => prim::<UInt16Type>(text)?,
            DataType::UInt32 => prim::<UInt32Type>(text)?,
            DataType::UInt64 => prim::<UInt64Type>(text)?,
            DataType::Float32 => prim::<Float32Type>(text)?,
            DataType::Float64 => prim::<Float64Type>(text)?,
            DataType::Date32 => prim::<Date32Type>(text)?,
            DataType::Date64 => prim::<Date64Type>(text)?,
            other => return Err(format!("can't compare a {other} column with a value").into()),
        };
        Ok(Scalar::new(value))
    }

    fn eval(batch: &RecordBatch, pred: &Pred) -> Result<BooleanArray> {
        use arrow_arith::boolean::{and_kleene, is_not_null, is_null, not, or_kleene};
        use arrow_ord::cmp;
        Ok(match pred {
            Pred::Cmp(name, op, text) => {
                let c = column(batch, name)?;
                let v = literal(c, text)?;
                let f = match op {
                    Op::Eq => cmp::eq,
                    Op::NotEq => cmp::neq,
                    Op::Lt => cmp::lt,
                    Op::LtEq => cmp::lt_eq,
                    Op::Gt => cmp::gt,
                    Op::GtEq => cmp::gt_eq,
                };
                f(c, &v)?
            }
            #[cfg(feature = "probe-like")]
            Pred::Like(name, pattern, negated) => {
                let c = column(batch, name)?;
                let v = Scalar::new(StringArray::from(vec![pattern.as_str()]));
                if *negated {
                    arrow_string::like::nlike(c, &v)?
                } else {
                    arrow_string::like::like(c, &v)?
                }
            }
            #[cfg(not(feature = "probe-like"))]
            Pred::Like(..) => return Err("LIKE is not in this build".into()),
            Pred::IsNull(name, negated) => {
                let c = column(batch, name)?;
                if *negated {
                    is_not_null(c.as_ref())?
                } else {
                    is_null(c.as_ref())?
                }
            }
            Pred::Not(p) => not(&eval(batch, p)?)?,
            Pred::And(a, b) => and_kleene(&eval(batch, a)?, &eval(batch, b)?)?,
            Pred::Or(a, b) => or_kleene(&eval(batch, a)?, &eval(batch, b)?)?,
        })
    }

    /// The filter from the command line: SQL with probe-sql, else postfix.
    pub fn parse(words: &[&str]) -> Result<Pred> {
        #[cfg(feature = "probe-sql")]
        {
            super::sql::parse(&words.join(" "))
        }
        #[cfg(not(feature = "probe-sql"))]
        {
            postfix(words)
        }
    }

    #[cfg(not(feature = "probe-sql"))]
    fn postfix(words: &[&str]) -> Result<Pred> {
        enum Item {
            Word(String),
            Pred(Pred),
        }
        let mut stack: Vec<Item> = Vec::new();
        fn word(stack: &mut Vec<Item>) -> Result<String> {
            match stack.pop() {
                Some(Item::Word(w)) => Ok(w),
                _ => Err("expected a word".into()),
            }
        }
        fn pred(stack: &mut Vec<Item>) -> Result<Pred> {
            match stack.pop() {
                Some(Item::Pred(p)) => Ok(p),
                _ => Err("expected a filter".into()),
            }
        }
        for &w in words {
            let op = match w {
                "eq" => Some(Op::Eq),
                "ne" => Some(Op::NotEq),
                "lt" => Some(Op::Lt),
                "le" => Some(Op::LtEq),
                "gt" => Some(Op::Gt),
                "ge" => Some(Op::GtEq),
                _ => None,
            };
            let p = if let Some(op) = op {
                let v = word(&mut stack)?;
                Pred::Cmp(word(&mut stack)?, op, v)
            } else {
                match w {
                    "like" | "nlike" => {
                        let v = word(&mut stack)?;
                        Pred::Like(word(&mut stack)?, v, w == "nlike")
                    }
                    "null" | "notnull" => Pred::IsNull(word(&mut stack)?, w == "notnull"),
                    "not" => Pred::Not(Box::new(pred(&mut stack)?)),
                    "and" | "or" => {
                        let b = Box::new(pred(&mut stack)?);
                        let a = Box::new(pred(&mut stack)?);
                        if w == "and" { Pred::And(a, b) } else { Pred::Or(a, b) }
                    }
                    _ => {
                        stack.push(Item::Word(w.to_string()));
                        continue;
                    }
                }
            };
            stack.push(Item::Pred(p));
        }
        match (stack.pop(), stack.is_empty()) {
            (Some(Item::Pred(p)), true) => Ok(p),
            _ => Err("the postfix filter does not reduce to one filter".into()),
        }
    }

    /// `col:asc,col:desc` as column indexes, or `-` for none.
    pub fn keys(batch: &RecordBatch, sort: &str) -> Result<Vec<(usize, bool)>> {
        if sort == "-" {
            return Ok(Vec::new());
        }
        sort.split(',')
            .map(|k| {
                let (name, dir) = k.split_once(':').unwrap_or((k, "asc"));
                let i = batch.schema().index_of(name)?;
                Ok((i, dir == "desc"))
            })
            .collect()
    }

    /// Reads an Arrow IPC file whole with the reader Mako already has.
    pub fn query(file: &str, sort_by: &str, words: &[&str]) -> Result<()> {
        let f = std::io::BufReader::new(std::fs::File::open(file)?);
        let reader = arrow_ipc::reader::FileReader::try_new(f, None)?;
        let schema = reader.schema();
        let batches = reader.collect::<std::result::Result<Vec<_>, _>>()?;
        let batch = arrow_select::concat::concat_batches(&schema, &batches)?;
        let keys = keys(&batch, sort_by)?;
        let sorted = sort(&batch, &keys)?;
        let kept = if words.is_empty() { sorted } else { filter(&sorted, &parse(words)?)? };
        let first = match kept.column_by_name("id") {
            Some(c) if kept.num_rows() > 0 && c.data_type() == &DataType::Int64 => {
                c.as_primitive::<Int64Type>().value(0).to_string()
            }
            _ => "-".to_string(),
        };
        println!("rows={} first={first}", kept.num_rows());
        Ok(())
    }
}

#[cfg(feature = "probe-sql")]
mod sql {
    use super::engine::{Op, Pred};
    use super::Result;
    use sqlparser::ast::{BinaryOperator, Expr, UnaryOperator, Value};
    use sqlparser::dialect::GenericDialect;
    use sqlparser::parser::Parser;

    /// A WHERE expression, parsed by sqlparser and turned into a filter.
    /// Anything outside W7's subset is refused (without printing the
    /// expression back: Expr's Display is not needed).
    pub fn parse(text: &str) -> Result<Pred> {
        let expr = Parser::new(&GenericDialect {}).try_with_sql(text)?.parse_expr()?;
        convert(&expr)
    }

    fn convert(e: &Expr) -> Result<Pred> {
        let b = |e: &Expr| convert(e).map(Box::new);
        Ok(match e {
            Expr::Nested(inner) => convert(inner)?,
            Expr::UnaryOp { op: UnaryOperator::Not, expr } => Pred::Not(b(expr)?),
            Expr::BinaryOp { left, op, right } => {
                let cmp = |op| Ok::<_, Box<dyn std::error::Error>>(Pred::Cmp(name(left)?, op, literal(right)?));
                match op {
                    BinaryOperator::And => Pred::And(b(left)?, b(right)?),
                    BinaryOperator::Or => Pred::Or(b(left)?, b(right)?),
                    BinaryOperator::Eq => cmp(Op::Eq)?,
                    BinaryOperator::NotEq => cmp(Op::NotEq)?,
                    BinaryOperator::Lt => cmp(Op::Lt)?,
                    BinaryOperator::LtEq => cmp(Op::LtEq)?,
                    BinaryOperator::Gt => cmp(Op::Gt)?,
                    BinaryOperator::GtEq => cmp(Op::GtEq)?,
                    _ => return Err("not in the filter's subset".into()),
                }
            }
            Expr::Like { negated, any: false, expr, pattern, escape_char: None } => {
                Pred::Like(name(expr)?, literal(pattern)?, *negated)
            }
            Expr::IsNull(e) => Pred::IsNull(name(e)?, false),
            Expr::IsNotNull(e) => Pred::IsNull(name(e)?, true),
            _ => return Err("not in the filter's subset".into()),
        })
    }

    fn name(e: &Expr) -> Result<String> {
        match e {
            Expr::Identifier(id) => Ok(id.value.clone()),
            _ => Err("expected a column name".into()),
        }
    }

    fn literal(e: &Expr) -> Result<String> {
        match e {
            Expr::Value(v) => match &v.value {
                Value::Number(n, _) => Ok(n.clone()),
                Value::SingleQuotedString(s) => Ok(s.clone()),
                Value::Boolean(b) => Ok(b.to_string()),
                _ => Err("expected a number or a quoted string".into()),
            },
            Expr::UnaryOp { op: UnaryOperator::Minus, expr } => Ok(format!("-{}", literal(expr)?)),
            _ => Err("expected a value".into()),
        }
    }
}

#[cfg(any(feature = "probe-sysinfo", feature = "probe-meminfo"))]
mod memory {
    use super::Result;
    use std::time::Instant;

    /// Asks `n` times each way this build has; prints the value and the
    /// mean time per call, and the first call's time on its own.
    pub fn command(n: usize) -> Result<()> {
        #[cfg(feature = "probe-sysinfo")]
        time("sysinfo", n, sysinfo_available)?;
        #[cfg(feature = "probe-meminfo")]
        time("direct", n, direct::available)?;
        #[cfg(all(feature = "probe-meminfo", target_os = "linux"))]
        if let Some(room) = direct::cgroup_room() {
            println!("cgroup room={room}");
        }
        Ok(())
    }

    fn time(way: &str, n: usize, f: fn() -> Result<u64>) -> Result<()> {
        let start = Instant::now();
        let mut bytes = f()?;
        let first = start.elapsed().as_secs_f64() * 1e6;
        let start = Instant::now();
        for _ in 0..n {
            bytes = std::hint::black_box(f()?);
        }
        let us = start.elapsed().as_secs_f64() * 1e6 / n.max(1) as f64;
        println!("{way} bytes={bytes} us={us:.1} first_us={first:.1}");
        Ok(())
    }

    /// A fresh `System` each time, as a check before one sort would make.
    #[cfg(feature = "probe-sysinfo")]
    fn sysinfo_available() -> Result<u64> {
        use sysinfo::{MemoryRefreshKind, System};
        let mut s = System::new()?;
        s.refresh_memory_specifics(MemoryRefreshKind::nothing().with_ram());
        Ok(s.available_memory())
    }

    #[cfg(feature = "probe-meminfo")]
    pub mod direct {
        use super::Result;

        /// MemAvailable from /proc/meminfo: the kernel's own estimate of
        /// what can be allocated without swapping (Linux 3.14 on).
        #[cfg(target_os = "linux")]
        pub fn available() -> Result<u64> {
            let text = std::fs::read_to_string("/proc/meminfo")?;
            let line = text.lines().find(|l| l.starts_with("MemAvailable:")).ok_or("no MemAvailable")?;
            let kb: u64 = line.split_whitespace().nth(1).ok_or("bad MemAvailable")?.parse()?;
            Ok(kb * 1024)
        }

        /// What this process's cgroup (v2) still allows, when it has a
        /// limit: memory.max less memory.current.
        #[cfg(target_os = "linux")]
        pub fn cgroup_room() -> Option<u64> {
            let own = std::fs::read_to_string("/proc/self/cgroup").ok()?;
            let path = own.lines().find_map(|l| l.strip_prefix("0::"))?;
            let dir = format!("/sys/fs/cgroup{path}");
            let read = |f: &str| std::fs::read_to_string(format!("{dir}/{f}")).ok();
            let max: u64 = read("memory.max")?.trim().parse().ok()?;
            let current: u64 = read("memory.current")?.trim().parse().ok()?;
            Some(max.saturating_sub(current))
        }

        /// host_statistics64, as sysinfo reads it (active + inactive + free
        /// pages; XNU's "available non-compressed memory"). Unchecked: not
        /// built or run on a Mac in W7's first task.
        #[cfg(target_os = "macos")]
        pub fn available() -> Result<u64> {
            use std::sync::OnceLock;
            static PORT: OnceLock<libc::mach_port_t> = OnceLock::new();
            // SAFETY: plain Mach calls with a zeroed out-structure of the
            // size passed as its count.
            #[allow(deprecated)]
            unsafe {
                let port = *PORT.get_or_init(|| libc::mach_host_self());
                let mut stat: libc::vm_statistics64 = std::mem::zeroed();
                let mut count = libc::HOST_VM_INFO64_COUNT;
                let rc = libc::host_statistics64(
                    port,
                    libc::HOST_VM_INFO64,
                    &mut stat as *mut libc::vm_statistics64 as *mut libc::integer_t,
                    &mut count,
                );
                if rc != libc::KERN_SUCCESS {
                    return Err(format!("host_statistics64 failed: {rc}").into());
                }
                let page = libc::sysconf(libc::_SC_PAGESIZE) as u64;
                let pages = u64::from(stat.active_count) + u64::from(stat.inactive_count) + u64::from(stat.free_count);
                Ok(pages * page)
            }
        }
    }
}

#[cfg(feature = "probe-bench")]
mod bench {
    #[cfg(not(feature = "probe-sql"))]
    use super::engine::Op;
    use super::engine::{self, Pred};
    use super::Result;
    use arrow_array::{ArrayRef, Date32Array, Float64Array, Int32Array, Int64Array, RecordBatch, StringArray};
    use arrow_schema::{DataType, Field, Schema, SchemaRef};
    use std::fs::File;
    use std::io::{BufReader, Seek, SeekFrom};
    use std::path::Path;
    use std::sync::Arc;
    use std::time::Instant;

    /// Rows read at once; the batches are joined into one afterwards.
    const BATCH: usize = 8192;
    /// Rows the viewer infers CSV and JSON column types from (table.md's
    /// SAMPLE).
    const SAMPLE: usize = 1000;

    /// tests/measure/arrow_probe.rs's fixture, in every format and the
    /// common compressions of the binary ones.
    pub fn generate(dir: &Path, rows: usize) -> Result<()> {
        use parquet::basic::{Compression, ZstdLevel};
        use parquet::file::properties::WriterProperties;
        std::fs::create_dir_all(dir)?;
        let mut seed: u64 = 0x2545_f491_4f6c_dd1d;
        let mut next = move || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed
        };
        let words = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel"];
        let (mut ids, mut qty, mut price, mut ratio) = (vec![], vec![], vec![], vec![]);
        let (mut names, mut cities, mut days) = (vec![], vec![], vec![]);
        for i in 0..rows {
            let r = next();
            ids.push(i as i64);
            qty.push((r % 10_000) as i32);
            price.push((r >> 20) as f64 % 100_000.0 / 100.0);
            ratio.push((r >> 8) as f64 / u64::MAX as f64 * 256.0);
            names.push(format!("{} {}", words[(r % 8) as usize], r >> 40));
            cities.push(words[((r >> 3) % 8) as usize]);
            days.push(18_000 + (r % 3_000) as i32);
        }
        let columns: Vec<(&str, ArrayRef)> = vec![
            ("id", Arc::new(Int64Array::from(ids))),
            ("qty", Arc::new(Int32Array::from(qty))),
            ("price", Arc::new(Float64Array::from(price))),
            ("ratio", Arc::new(Float64Array::from(ratio))),
            ("name", Arc::new(StringArray::from(names))),
            ("city", Arc::new(StringArray::from(cities))),
            ("date", Arc::new(Date32Array::from(days))),
        ];
        let batch = RecordBatch::try_from_iter(columns)?;
        let schema = batch.schema();
        let file = |name: &str| File::create(dir.join(name));
        let mut csv = arrow_csv::Writer::new(file("rows.csv")?);
        csv.write(&batch)?;
        for (name, compression) in [
            ("rows.parquet", Compression::UNCOMPRESSED),
            ("rows-snappy.parquet", Compression::SNAPPY),
            ("rows-zstd.parquet", Compression::ZSTD(ZstdLevel::default())),
        ] {
            let props = WriterProperties::builder().set_compression(compression).build();
            let mut w = parquet::arrow::ArrowWriter::try_new(file(name)?, schema.clone(), Some(props))?;
            w.write(&batch)?;
            w.close()?;
        }
        for (name, compression) in [("rows.arrow", None), ("rows-zstd.arrow", Some(arrow_ipc::CompressionType::ZSTD))] {
            let options = arrow_ipc::writer::IpcWriteOptions::default().try_with_compression(compression)?;
            let mut w = arrow_ipc::writer::FileWriter::try_new_with_options(file(name)?, &schema, options)?;
            w.write(&batch)?;
            w.finish()?;
        }
        let mut json = arrow_json::LineDelimitedWriter::new(file("rows.ndjson")?);
        json.write(&batch)?;
        json.finish()?;
        println!("wrote {rows} rows to {}", dir.display());
        Ok(())
    }

    /// The process's peak resident memory so far, in bytes.
    fn peak() -> u64 {
        // SAFETY: getrusage fills the zeroed struct it is given.
        let r = unsafe {
            let mut u: libc::rusage = std::mem::zeroed();
            libc::getrusage(libc::RUSAGE_SELF, &mut u);
            u.ru_maxrss as u64
        };
        if cfg!(target_os = "macos") { r } else { r * 1024 }
    }

    #[cfg(target_os = "linux")]
    fn evict(file: &str) -> Result<()> {
        use std::os::fd::AsRawFd;
        let f = File::open(file)?;
        // SAFETY: a valid open descriptor; advice only.
        let rc = unsafe { libc::posix_fadvise(f.as_raw_fd(), 0, 0, libc::POSIX_FADV_DONTNEED) };
        if rc != 0 {
            return Err(format!("posix_fadvise failed: {rc}").into());
        }
        Ok(())
    }

    #[cfg(not(target_os = "linux"))]
    fn evict(_: &str) -> Result<()> {
        Err("cold reads are Linux only".into())
    }

    fn as_text(schema: &Schema) -> SchemaRef {
        Arc::new(Schema::new(
            schema.fields().iter().map(|f| Field::new(f.name(), DataType::Utf8, true)).collect::<Vec<_>>(),
        ))
    }

    /// Every batch of FILE, by its extension.
    fn read(file: &str, text: bool) -> Result<(SchemaRef, Vec<RecordBatch>)> {
        let mut f = File::open(file)?;
        let ext = Path::new(file).extension().and_then(|e| e.to_str()).unwrap_or("");
        let (schema, batches): (SchemaRef, Vec<std::result::Result<RecordBatch, arrow_schema::ArrowError>>) = match ext {
            "csv" => {
                let format = arrow_csv::reader::Format::default().with_header(true).with_truncated_rows(true);
                let (schema, _) = format.infer_schema(&mut f, Some(SAMPLE))?;
                f.seek(SeekFrom::Start(0))?;
                let schema = if text { as_text(&schema) } else { Arc::new(schema) };
                let r = arrow_csv::ReaderBuilder::new(schema.clone())
                    .with_format(format)
                    .with_batch_size(BATCH)
                    .build(BufReader::new(f))?;
                (schema, r.collect())
            }
            "ndjson" => {
                let mut r = BufReader::new(f);
                let (schema, _) = arrow_json::reader::infer_json_schema_from_seekable(&mut r, Some(SAMPLE))?;
                let schema = if text { as_text(&schema) } else { Arc::new(schema) };
                let reader = arrow_json::ReaderBuilder::new(schema.clone())
                    .with_batch_size(BATCH)
                    .with_coerce_primitive(text)
                    .build(r)?;
                (schema, reader.collect())
            }
            "parquet" => {
                let b = parquet::arrow::arrow_reader::ParquetRecordBatchReaderBuilder::try_new(f)?.with_batch_size(BATCH);
                let schema = b.schema().clone();
                (schema, b.build()?.collect())
            }
            "arrow" => {
                let r = arrow_ipc::reader::FileReader::try_new(BufReader::new(f), None)?;
                (r.schema(), r.collect())
            }
            _ => return Err(format!("unknown extension: {file}").into()),
        };
        Ok((schema, batches.into_iter().collect::<std::result::Result<Vec<_>, _>>()?))
    }

    pub fn whole(file: &str, cold: bool, text: bool) -> Result<()> {
        if cold {
            evict(file)?;
        }
        let bytes = std::fs::metadata(file)?.len();
        let base = peak();
        let ms = |t: Instant| t.elapsed().as_secs_f64() * 1000.0;

        let t = Instant::now();
        let (schema, batches) = read(file, text)?;
        let read_ms = ms(t);
        let arrow: usize = batches.iter().map(values).sum::<Result<usize>>()?;
        let read_peak = peak() - base;

        let t = Instant::now();
        let batch = arrow_select::concat::concat_batches(&schema, &batches)?;
        drop(batches);
        let concat_ms = ms(t);
        let joined = values(&batch)?;
        let concat_peak = peak() - base;

        let t = Instant::now();
        let keys = engine::keys(&batch, "city:asc,price:desc")?;
        let sorted = engine::sort(&batch, &keys)?;
        let sort_ms = ms(t);
        let sort_peak = peak() - base;

        let t = Instant::now();
        let pred = filter_of(&batch)?;
        let kept = engine::filter(&sorted, &pred)?;
        let filter_ms = ms(t);
        let filter_peak = peak() - base;

        println!(
            "bytes={bytes} rows={} cols={} read_ms={read_ms:.1} arrow={arrow} read_peak={read_peak} \
             concat_ms={concat_ms:.1} joined={joined} concat_peak={concat_peak} sort_ms={sort_ms:.1} \
             sort_peak={sort_peak} filter_ms={filter_ms:.1} kept={} filter_peak={filter_peak}",
            batch.num_rows(),
            batch.num_columns(),
            kept.num_rows()
        );
        Ok(())
    }

    /// The bytes the batch's values take.
    fn values(batch: &RecordBatch) -> Result<usize> {
        let mut n = 0;
        for c in batch.columns() {
            n += c.to_data().get_slice_memory_size()?;
        }
        Ok(n)
    }

    /// `(qty < 5000 AND name LIKE '%7%' OR date IS NULL) AND NOT city =
    /// 'alpha'`, through SQL when the build has it. In a text read qty
    /// compares as text.
    fn filter_of(_batch: &RecordBatch) -> Result<Pred> {
        #[cfg(feature = "probe-sql")]
        {
            engine::parse(&["(qty < 5000 AND name LIKE '%7%' OR date IS NULL) AND NOT city = 'alpha'"])
        }
        #[cfg(not(feature = "probe-sql"))]
        {
            let s = |x: &str| x.to_string();
            let either = Pred::Or(
                Box::new(Pred::And(
                    Box::new(Pred::Cmp(s("qty"), Op::Lt, s("5000"))),
                    Box::new(Pred::Like(s("name"), s("%7%"), false)),
                )),
                Box::new(Pred::IsNull(s("date"), false)),
            );
            let alpha = Pred::Cmp(s("city"), Op::Eq, s("alpha"));
            Ok(Pred::And(Box::new(either), Box::new(Pred::Not(Box::new(alpha)))))
        }
    }
}
