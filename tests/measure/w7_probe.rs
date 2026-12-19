// The W7 probe (W7's first task): what W7's sort and filter cost Mako.
// Its size in the binary, the memory a whole table takes, how well the
// memory can be estimated before reading, and what asking the OS for
// available memory takes.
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
//                  has; the filter is given in postfix words (below).
//                  Values typed in a filter, and text columns sorted as
//                  another type, are parsed with arrow-cast's `parse`
//                  (already in the tree), per type
//   probe-like     LIKE (arrow-string) in the filter
//   probe-sql      the filter given as SQL's WHERE syntax, parsed by
//                  sqlparser and turned into the same filter
//   probe-cast     values and text columns converted with arrow-cast's
//                  `cast` instead (every type to every type)
//   probe-sysinfo  available memory through the sysinfo crate
//   probe-meminfo  available memory read directly: /proc/meminfo and the
//                  cgroup's limit on Linux, host_statistics64 on macOS
//   probe-bench    the fixtures and the whole-table reads, timed and
//                  measured (only the bench build has it; its size is not
//                  compared, as its writers are not W7's)
// Each kernel is called through Arrow's `dyn Array` interface on columns
// read at run time, so the linker keeps every type's code, as W7 will.
//
// Usage (inside a probe build):
//   mako-browser --probe query FILE.arrow SORT WORDS...   (probe-kernels)
//       reads the Arrow IPC file whole, sorts it by SORT, filters it by
//       WORDS and prints `rows=<n> first=<the first row's id>`. SORT is
//       `-` or `col:asc,col:desc`, a key optionally `col:asc:TYPE` to sort
//       a text column as int64, float64, bool, date32 or timestamp (a value
//       that isn't one sorts as empty). Without probe-sql WORDS are
//       postfix: `k 22 lt k null or city zz% like not and` (lt le gt ge
//       eq ne; like nlike; null notnull; not and or). With probe-sql WORDS
//       are one WHERE expression:
//       `(k < 22 OR k IS NULL) AND NOT city LIKE 'zz%'`.
//   mako-browser --probe memory N   (probe-sysinfo or probe-meminfo)
//       asks for available memory N times each way the build has, and
//       prints `<way> bytes=<n> us=<microseconds per call, mean>
//       first_us=<the first call>`; with probe-meminfo on Linux, also what
//       the process's cgroup allows.
//   mako-browser --probe generate DIR ROWS   (probe-bench)
//       writes the fixtures (see `generate`), then DIR/done.
//   mako-browser --probe whole FILE cold|warm typed|text FILTER
//       (probe-bench) estimates FILE's size in memory as the viewer can
//       before reading it (see `estimate`), then reads it whole (cold: the
//       file dropped from the page cache first, Linux only; typed: CSV and
//       NDJSON with the column types inferred from the first 1000 rows, as
//       the viewer infers them; text: every column text, as the viewer
//       decodes them today), joins the batches into one, sorts it (city
//       ascending, k descending, then row order) and filters it with
//       FILTER: f0, f22, f99 or f100 (`filter_of`; the number is about
//       the percentage of rows kept in a typed read). Prints one line of
//       key=value: file bytes, the estimate, ms per step, the Arrow arrays'
//       bytes (the bytes their values take, not counting spare capacity or
//       buffers shared with the rest of a file's batch:
//       get_slice_memory_size), and the process's peak resident memory
//       above its start after each step (getrusage's ru_maxrss).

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
        ["whole", file, temp, mode, filter] => bench::whole(file, *temp == "cold", *mode == "text", filter),
        _ => Err(format!("usage: see tests/measure/w7_probe.rs (got {args:?})").into()),
    }
}

#[cfg(feature = "probe-kernels")]
mod engine {
    use super::Result;
    use arrow_array::cast::AsArray;
    use arrow_array::types::*;
    use arrow_array::{Array, ArrayRef, BooleanArray, RecordBatch, Scalar, UInt32Array};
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

    /// A sort key: the column, descending, and the type a text column is
    /// sorted as.
    pub type Key = (usize, bool, Option<DataType>);

    /// Sorts by `keys`, empty cells last, ties in row order: arrow-ord's
    /// lexsort is not stable, so the row number is the last key.
    pub fn sort(batch: &RecordBatch, keys: &[Key]) -> Result<RecordBatch> {
        use arrow_ord::sort::{lexsort_to_indices, SortColumn};
        let rows: ArrayRef = Arc::new(UInt32Array::from_iter_values(0..batch.num_rows() as u32));
        let mut columns = Vec::new();
        for (c, descending, as_type) in keys {
            let values = match as_type {
                Some(t) => typed(batch.column(*c), t)?,
                None => batch.column(*c).clone(),
            };
            columns.push(SortColumn { values, options: Some(SortOptions { descending: *descending, nulls_first: false }) });
        }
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

    /// A text column as `to`, each value that isn't one empty.
    #[cfg(feature = "probe-cast")]
    fn typed(column: &ArrayRef, to: &DataType) -> Result<ArrayRef> {
        Ok(arrow_cast::cast(column, to)?)
    }

    #[cfg(not(feature = "probe-cast"))]
    fn typed(column: &ArrayRef, to: &DataType) -> Result<ArrayRef> {
        use arrow_array::{BooleanArray, PrimitiveArray};
        use arrow_cast::parse::Parser;
        use arrow_schema::TimeUnit;
        fn prim<T: ArrowPrimitiveType + Parser>(text: &arrow_array::StringArray) -> ArrayRef {
            Arc::new(text.iter().map(|v| v.and_then(T::parse)).collect::<PrimitiveArray<T>>())
        }
        let Some(text) = column.as_string_opt::<i32>() else {
            return Err("only a text column is sorted as another type".into());
        };
        Ok(match to {
            DataType::Int64 => prim::<Int64Type>(text),
            DataType::Float64 => prim::<Float64Type>(text),
            DataType::Date32 => prim::<Date32Type>(text),
            DataType::Timestamp(TimeUnit::Microsecond, None) => prim::<TimestampMicrosecondType>(text),
            DataType::Boolean => Arc::new(text.iter().map(|v| v.and_then(|v| v.parse().ok())).collect::<BooleanArray>()),
            other => return Err(format!("can't sort as {other}").into()),
        })
    }

    /// The type a value is compared as: a dictionary's values' type.
    fn value_type(column: &ArrayRef) -> &DataType {
        match column.data_type() {
            DataType::Dictionary(_, v) => v,
            t => t,
        }
    }

    /// The literal as a one-value array of the column's (values') type.
    #[cfg(feature = "probe-cast")]
    fn literal(column: &ArrayRef, text: &str) -> Result<Scalar<ArrayRef>> {
        let options = arrow_cast::CastOptions { safe: false, ..Default::default() };
        let text = arrow_array::StringArray::from(vec![text]);
        Ok(Scalar::new(arrow_cast::cast_with_options(&text, value_type(column), &options)?))
    }

    #[cfg(not(feature = "probe-cast"))]
    fn literal(column: &ArrayRef, text: &str) -> Result<Scalar<ArrayRef>> {
        use arrow_array::{BooleanArray, LargeStringArray, PrimitiveArray, StringArray, StringViewArray};
        use arrow_cast::parse::{parse_decimal, Parser};
        use arrow_schema::TimeUnit;
        fn prim<T: ArrowPrimitiveType + Parser>(text: &str) -> Result<PrimitiveArray<T>> {
            let v = T::parse(text).ok_or_else(|| format!("not a {}: {text}", T::DATA_TYPE))?;
            Ok(PrimitiveArray::<T>::from_iter_values([v]))
        }
        let value: ArrayRef = match value_type(column) {
            DataType::Utf8 => Arc::new(StringArray::from(vec![text])),
            DataType::LargeUtf8 => Arc::new(LargeStringArray::from(vec![text])),
            DataType::Utf8View => Arc::new(StringViewArray::from(vec![text])),
            DataType::Boolean => Arc::new(BooleanArray::from(vec![text.parse::<bool>()?])),
            DataType::Int8 => Arc::new(prim::<Int8Type>(text)?),
            DataType::Int16 => Arc::new(prim::<Int16Type>(text)?),
            DataType::Int32 => Arc::new(prim::<Int32Type>(text)?),
            DataType::Int64 => Arc::new(prim::<Int64Type>(text)?),
            DataType::UInt8 => Arc::new(prim::<UInt8Type>(text)?),
            DataType::UInt16 => Arc::new(prim::<UInt16Type>(text)?),
            DataType::UInt32 => Arc::new(prim::<UInt32Type>(text)?),
            DataType::UInt64 => Arc::new(prim::<UInt64Type>(text)?),
            DataType::Float32 => Arc::new(prim::<Float32Type>(text)?),
            DataType::Float64 => Arc::new(prim::<Float64Type>(text)?),
            DataType::Date32 => Arc::new(prim::<Date32Type>(text)?),
            DataType::Date64 => Arc::new(prim::<Date64Type>(text)?),
            DataType::Timestamp(unit, zone) => {
                let zone = zone.clone();
                match unit {
                    TimeUnit::Second => Arc::new(prim::<TimestampSecondType>(text)?.with_timezone_opt(zone)),
                    TimeUnit::Millisecond => Arc::new(prim::<TimestampMillisecondType>(text)?.with_timezone_opt(zone)),
                    TimeUnit::Microsecond => Arc::new(prim::<TimestampMicrosecondType>(text)?.with_timezone_opt(zone)),
                    TimeUnit::Nanosecond => Arc::new(prim::<TimestampNanosecondType>(text)?.with_timezone_opt(zone)),
                }
            }
            DataType::Decimal128(p, s) => Arc::new(
                PrimitiveArray::<Decimal128Type>::from_iter_values([parse_decimal::<Decimal128Type>(text, *p, *s)?])
                    .with_precision_and_scale(*p, *s)?,
            ),
            DataType::Decimal256(p, s) => Arc::new(
                PrimitiveArray::<Decimal256Type>::from_iter_values([parse_decimal::<Decimal256Type>(text, *p, *s)?])
                    .with_precision_and_scale(*p, *s)?,
            ),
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
                let v = literal(c, pattern)?;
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

    /// `col:asc,col:desc:TYPE` as keys, or `-` for none.
    pub fn keys(batch: &RecordBatch, sort: &str) -> Result<Vec<Key>> {
        use arrow_schema::TimeUnit;
        if sort == "-" {
            return Ok(Vec::new());
        }
        sort.split(',')
            .map(|k| {
                let mut parts = k.split(':');
                let name = parts.next().unwrap_or("");
                let descending = parts.next() == Some("desc");
                let as_type = match parts.next() {
                    None => None,
                    Some("int64") => Some(DataType::Int64),
                    Some("float64") => Some(DataType::Float64),
                    Some("bool") => Some(DataType::Boolean),
                    Some("date32") => Some(DataType::Date32),
                    Some("timestamp") => Some(DataType::Timestamp(TimeUnit::Microsecond, None)),
                    Some(t) => return Err(format!("unknown type {t}").into()),
                };
                Ok((batch.schema().index_of(name)?, descending, as_type))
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
        println!("cgroup {}", direct::cgroup().unwrap_or_else(|| "none found".to_string()));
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
        /// what can be allocated without swapping (Linux 3.14 on). It is
        /// the whole machine's, blind to a cgroup's limit (`cgroup`).
        #[cfg(target_os = "linux")]
        pub fn available() -> Result<u64> {
            let text = std::fs::read_to_string("/proc/meminfo")?;
            let line = text.lines().find(|l| l.starts_with("MemAvailable:")).ok_or("no MemAvailable")?;
            let kb: u64 = line.split_whitespace().nth(1).ok_or("bad MemAvailable")?.parse()?;
            Ok(kb * 1024)
        }

        /// This process's memory cgroup's limit and use, when it has a
        /// limit: v2's memory.max and memory.current, or v1's
        /// memory.limit_in_bytes and memory.usage_in_bytes. Both uses count
        /// the page cache, which the kernel reclaims before refusing
        /// memory, so limit less use understates the room.
        #[cfg(target_os = "linux")]
        pub fn cgroup() -> Option<String> {
            let own = std::fs::read_to_string("/proc/self/cgroup").ok()?;
            let read = |p: String| std::fs::read_to_string(p).ok().and_then(|s| s.trim().parse::<u64>().ok());
            for line in own.lines() {
                let mut parts = line.splitn(3, ':');
                let (Some(_), Some(controllers), Some(path)) = (parts.next(), parts.next(), parts.next()) else {
                    continue;
                };
                let found = if controllers.split(',').any(|c| c == "memory") {
                    let dir = format!("/sys/fs/cgroup/memory{path}");
                    read(format!("{dir}/memory.limit_in_bytes"))
                        .zip(read(format!("{dir}/memory.usage_in_bytes")))
                        .map(|(max, used)| ("v1", max, used))
                } else if controllers.is_empty() {
                    let dir = format!("/sys/fs/cgroup{path}");
                    read(format!("{dir}/memory.max")).zip(read(format!("{dir}/memory.current"))).map(|(max, used)| ("v2", max, used))
                } else {
                    None
                };
                // v1 writes "no limit" as a number near i64::MAX; v2 as "max".
                if let Some((v, max, used)) = found.filter(|f| f.1 < 1 << 60) {
                    return Some(format!("{v} limit={max} used={used} room={}", max.saturating_sub(used)));
                }
            }
            None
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
    use super::engine::{self, Pred};
    use super::Result;
    use arrow_array::{
        ArrayRef, Date32Array, Decimal128Array, DictionaryArray, Float64Array, Int32Array, Int64Array,
        LargeStringArray, RecordBatch, StringArray, StringViewArray, TimestampMicrosecondArray,
    };
    use arrow_schema::{DataType, Field, Schema, SchemaRef};
    use std::fs::File;
    use std::io::{BufReader, Read};
    use std::path::Path;
    use std::sync::Arc;
    use std::time::Instant;

    /// Rows read at once; the batches are joined into one afterwards.
    const BATCH: usize = 8192;
    /// Rows the viewer infers CSV and JSON column types from (table.md's
    /// SAMPLE); the CSV and NDJSON estimate decodes as many.
    const SAMPLE: usize = 1000;
    /// Rows in a chunk of the chunked fixtures (a Parquet row group, an
    /// Arrow IPC record batch).
    const CHUNK: usize = 65_536;

    fn xorshift(mut seed: u64) -> impl FnMut() -> u64 {
        move || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed
        }
    }

    /// The fixtures, ROWS rows each:
    /// - `rows.*`, mixed columns: W6's fixture (the generator of
    ///   tests/measure/arrow_probe.rs on w6/t1-polars, commit 36f40c8: id,
    ///   qty, price, ratio, name, city, date) and `k`, 0 to 99, which the
    ///   filters use. Written as CSV, NDJSON, Parquet (one row group,
    ///   uncompressed and Zstd; row groups of CHUNK rows, uncompressed and
    ///   Zstd) and Arrow IPC (one batch, uncompressed and Zstd; batches of
    ///   CHUNK rows, uncompressed and Zstd).
    /// - `narrow.*`, short cells: `k`, four 0/1 flags, four digits, `city`
    ///   and two more one- or two-letter codes, the most Arrow memory per
    ///   byte of text. CSV, NDJSON, Parquet Zstd in row groups, Arrow IPC
    ///   in batches.
    /// - `types.arrow`, 1000 rows of the types a Parquet or Arrow file can
    ///   bring (timestamp with a zone, decimal, large text, text view,
    ///   dictionary) and numbers as text, for the size builds' queries.
    pub fn generate(dir: &Path, rows: usize) -> Result<()> {
        std::fs::create_dir_all(dir)?;
        let _ = std::fs::remove_file(dir.join("done"));
        let words = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel"];
        let mut next = xorshift(0x2545_f491_4f6c_dd1d);
        let (mut ids, mut qty, mut price, mut ratio) = (vec![], vec![], vec![], vec![]);
        let (mut names, mut cities, mut days, mut ks) = (vec![], vec![], vec![], vec![]);
        for i in 0..rows {
            let r = next();
            ids.push(i as i64);
            qty.push((r % 10_000) as i32);
            price.push((r >> 20) as f64 % 100_000.0 / 100.0);
            ratio.push((r >> 8) as f64 / u64::MAX as f64 * 256.0);
            names.push(format!("{} {}", words[(r % 8) as usize], r >> 40));
            cities.push(words[((r >> 3) % 8) as usize]);
            days.push(18_000 + (r % 3_000) as i32);
            ks.push(((r >> 11) % 100) as i64);
        }
        let wide = RecordBatch::try_from_iter(vec![
            ("id", Arc::new(Int64Array::from(ids)) as ArrayRef),
            ("qty", Arc::new(Int32Array::from(qty))),
            ("price", Arc::new(Float64Array::from(price))),
            ("ratio", Arc::new(Float64Array::from(ratio))),
            ("name", Arc::new(StringArray::from(names))),
            ("city", Arc::new(StringArray::from(cities))),
            ("date", Arc::new(Date32Array::from(days))),
            ("k", Arc::new(Int64Array::from(ks))),
        ])?;
        write_text(dir, "rows", &wide)?;
        for (name, zstd, chunk) in [
            ("rows.parquet", false, rows),
            ("rows-zstd.parquet", true, rows),
            ("rows-g64k.parquet", false, CHUNK),
            ("rows-zstd-g64k.parquet", true, CHUNK),
        ] {
            write_parquet(&dir.join(name), &wide, zstd, chunk)?;
        }
        for (name, zstd, chunk) in [
            ("rows.arrow", false, rows),
            ("rows-zstd.arrow", true, rows),
            ("rows-b64k.arrow", false, CHUNK),
            ("rows-zstd-b64k.arrow", true, CHUNK),
        ] {
            write_ipc(&dir.join(name), &wide, zstd, chunk)?;
        }

        let codes = ["a", "b", "c", "d", "e", "ab", "cd", "ef"];
        let mut next = xorshift(0x9e37_79b9_7f4a_7c15);
        let ints = ["k", "f1", "f2", "f3", "f4", "d1", "d2", "d3", "d4"];
        let texts = ["city", "t1", "t2"];
        let mut int_values: Vec<Vec<i64>> = vec![Vec::with_capacity(rows); ints.len()];
        let mut text_values: Vec<Vec<&str>> = vec![Vec::with_capacity(rows); texts.len()];
        for _ in 0..rows {
            let r = next();
            for (j, v) in int_values.iter_mut().enumerate() {
                let bits = r >> (j * 5);
                v.push(match ints[j].as_bytes()[0] {
                    b'k' => ((r >> 50) % 100) as i64,
                    b'f' => (bits & 1) as i64,
                    _ => (bits % 10) as i64,
                });
            }
            for (j, v) in text_values.iter_mut().enumerate() {
                v.push(codes[((r >> (j * 3 + 45)) % 8) as usize]);
            }
        }
        let mut narrow: Vec<(&str, ArrayRef)> = Vec::new();
        for (name, v) in ints.iter().zip(int_values) {
            narrow.push((name, Arc::new(Int64Array::from(v))));
        }
        for (name, v) in texts.iter().zip(text_values) {
            narrow.push((name, Arc::new(StringArray::from(v))));
        }
        let narrow = RecordBatch::try_from_iter(narrow)?;
        write_text(dir, "narrow", &narrow)?;
        write_parquet(&dir.join("narrow-zstd-g64k.parquet"), &narrow, true, CHUNK)?;
        write_ipc(&dir.join("narrow-b64k.arrow"), &narrow, false, CHUNK)?;

        let n = 1000;
        let utc: Option<Arc<str>> = Some("UTC".into());
        let types = RecordBatch::try_from_iter(vec![
            ("id", Arc::new(Int64Array::from_iter_values(0..n as i64)) as ArrayRef),
            (
                "ts",
                Arc::new(
                    TimestampMicrosecondArray::from_iter_values((0..n as i64).map(|i| 1_700_000_000_000_000 + i * 86_400_000_000))
                        .with_timezone_opt(utc),
                ),
            ),
            (
                "dec",
                Arc::new(Decimal128Array::from_iter_values((0..n as i128).map(|i| i * 101)).with_precision_and_scale(10, 2)?),
            ),
            ("big", Arc::new(LargeStringArray::from_iter_values((0..n).map(|i| format!("{} {i}", words[i % 8]))))),
            ("view", Arc::new(StringViewArray::from_iter_values((0..n).map(|i| format!("v{}", i % 10))))),
            (
                "dict",
                Arc::new((0..n).map(|i| ["d0", "d1", "d2", "d3", "d4"][i % 5]).collect::<DictionaryArray<arrow_array::types::Int32Type>>()),
            ),
            ("num_text", Arc::new(StringArray::from_iter_values((0..n).map(|i| ((i * 7919) % 1000).to_string())))),
        ])?;
        write_ipc(&dir.join("types.arrow"), &types, false, n)?;
        File::create(dir.join("done"))?;
        println!("wrote the fixtures, {rows} rows each, to {}", dir.display());
        Ok(())
    }

    /// CSV and NDJSON (dates as ISO text).
    fn write_text(dir: &Path, stem: &str, batch: &RecordBatch) -> Result<()> {
        let mut csv = arrow_csv::Writer::new(File::create(dir.join(format!("{stem}.csv")))?);
        csv.write(batch)?;
        let mut json = arrow_json::LineDelimitedWriter::new(File::create(dir.join(format!("{stem}.ndjson")))?);
        json.write(batch)?;
        json.finish()?;
        Ok(())
    }

    fn write_parquet(path: &Path, batch: &RecordBatch, zstd: bool, chunk: usize) -> Result<()> {
        use parquet::basic::{Compression, ZstdLevel};
        use parquet::file::properties::WriterProperties;
        let compression = if zstd { Compression::ZSTD(ZstdLevel::default()) } else { Compression::UNCOMPRESSED };
        let props = WriterProperties::builder()
            .set_compression(compression)
            .set_max_row_group_row_count(Some(chunk))
            .build();
        let mut w = parquet::arrow::ArrowWriter::try_new(File::create(path)?, batch.schema(), Some(props))?;
        w.write(batch)?;
        w.close()?;
        Ok(())
    }

    fn write_ipc(path: &Path, batch: &RecordBatch, zstd: bool, chunk: usize) -> Result<()> {
        let compression = zstd.then_some(arrow_ipc::CompressionType::ZSTD);
        let options = arrow_ipc::writer::IpcWriteOptions::default().try_with_compression(compression)?;
        let mut w = arrow_ipc::writer::FileWriter::try_new_with_options(File::create(path)?, &batch.schema(), options)?;
        let mut at = 0;
        while at < batch.num_rows() {
            let n = chunk.min(batch.num_rows() - at);
            w.write(&batch.slice(at, n))?;
            at += n;
        }
        w.finish()?;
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

    fn extension(file: &str) -> &str {
        Path::new(file).extension().and_then(|e| e.to_str()).unwrap_or("")
    }

    /// Every batch of the text in `bytes`: CSV (with its header) or
    /// NDJSON, the types inferred from `head`, the first SAMPLE rows.
    fn read_text<R: Read>(csv: bool, head: &[u8], bytes: R, text: bool) -> Result<(SchemaRef, Vec<RecordBatch>)> {
        type Batches = Vec<std::result::Result<RecordBatch, arrow_schema::ArrowError>>;
        let (schema, batches): (SchemaRef, Batches) = if csv {
            let format = arrow_csv::reader::Format::default().with_header(true).with_truncated_rows(true);
            let (schema, _) = format.infer_schema(head, Some(SAMPLE))?;
            let schema = if text { as_text(&schema) } else { Arc::new(schema) };
            let r = arrow_csv::ReaderBuilder::new(schema.clone())
                .with_format(format)
                .with_batch_size(BATCH)
                .build(BufReader::new(bytes))?;
            (schema, r.collect())
        } else {
            let (schema, _) = arrow_json::reader::infer_json_schema(head, Some(SAMPLE))?;
            let schema = if text { as_text(&schema) } else { Arc::new(schema) };
            let reader = arrow_json::ReaderBuilder::new(schema.clone())
                .with_batch_size(BATCH)
                .with_coerce_primitive(text)
                .build(BufReader::new(bytes))?;
            (schema, reader.collect())
        };
        Ok((schema, batches.into_iter().collect::<std::result::Result<Vec<_>, _>>()?))
    }

    /// The first `lines` lines of the file, within its first 4 MB
    /// (table.md's SAMPLE_BYTES), read a piece at a time so that the
    /// process's peak memory stays near its start (the fixtures have no
    /// newline inside a value; the viewer finds where records end with its
    /// walk).
    fn head(file: &str, lines: usize) -> Result<Vec<u8>> {
        let mut f = File::open(file)?.take(4 << 20);
        let (mut bytes, mut seen) = (Vec::new(), 0);
        let mut piece = [0u8; 65_536];
        loop {
            let n = f.read(&mut piece)?;
            if n == 0 {
                return Ok(bytes);
            }
            for (i, b) in piece[..n].iter().enumerate() {
                if *b == b'\n' {
                    seen += 1;
                    if seen == lines {
                        bytes.extend_from_slice(&piece[..=i]);
                        return Ok(bytes);
                    }
                }
            }
            bytes.extend_from_slice(&piece[..n]);
        }
    }

    /// Every batch of FILE, by its extension.
    fn read(file: &str, text: bool) -> Result<(SchemaRef, Vec<RecordBatch>)> {
        let f = File::open(file)?;
        match extension(file) {
            ext @ ("csv" | "ndjson") => {
                let csv = ext == "csv";
                let sample = head(file, SAMPLE + usize::from(csv))?;
                read_text(csv, &sample, f, text)
            }
            "parquet" => {
                let b = parquet::arrow::arrow_reader::ParquetRecordBatchReaderBuilder::try_new(f)?.with_batch_size(BATCH);
                let schema = b.schema().clone();
                let batches = b.build()?.collect::<std::result::Result<Vec<_>, _>>()?;
                Ok((schema, batches))
            }
            "arrow" => {
                let r = arrow_ipc::reader::FileReader::try_new(BufReader::new(f), None)?;
                let schema = r.schema();
                Ok((schema, r.collect::<std::result::Result<Vec<_>, _>>()?))
            }
            _ => Err(format!("unknown extension: {file}").into()),
        }
    }

    /// The size in memory the viewer can estimate before reading FILE, and
    /// for Parquet the footer's plain uncompressed size (0 otherwise).
    /// - CSV and NDJSON: the first SAMPLE rows decoded as the read will
    ///   decode them; their values' bytes per byte of text, times the
    ///   file's text (the header left out).
    /// - Parquet: table.md's row-group estimate (ParquetFile::open): per
    ///   column chunk, the largest of its pages' uncompressed size, its
    ///   text's decoded size plus 4 bytes a value (when the writer recorded
    ///   it), and 8 bytes a value.
    /// - Arrow IPC: table.md's `decoded_size`: each batch's and
    ///   dictionary's body, plus, when compressed, the uncompressed length
    ///   that prefixes each buffer.
    fn estimate(file: &str, text: bool) -> Result<(u64, u64)> {
        let size = std::fs::metadata(file)?.len();
        match extension(file) {
            ext @ ("csv" | "ndjson") => {
                let csv = ext == "csv";
                let sample = head(file, SAMPLE + usize::from(csv))?;
                let header = if csv { sample.iter().position(|b| *b == b'\n').map_or(0, |i| i + 1) } else { 0 };
                let (_, batches) = read_text(csv, &sample, &sample[..], text)?;
                let bytes: usize = batches.iter().map(values).sum::<Result<usize>>()?;
                let per_byte = bytes as f64 / (sample.len() - header).max(1) as f64;
                Ok(((per_byte * (size - header as u64) as f64) as u64, 0))
            }
            "parquet" => {
                use parquet::file::reader::{FileReader, SerializedFileReader};
                let reader = SerializedFileReader::new(File::open(file)?)?;
                let (mut est, mut plain) = (0u64, 0u64);
                for group in reader.metadata().row_groups() {
                    for column in group.columns() {
                        let values = column.num_values().max(0) as u64;
                        let pages = column.uncompressed_size().max(0) as u64;
                        let decoded = column.unencoded_byte_array_data_bytes().unwrap_or(0).max(0) as u64 + 4 * values;
                        est += pages.max(decoded).max(8 * values);
                        plain += pages;
                    }
                }
                Ok((est, plain))
            }
            "arrow" => Ok((ipc_decoded(file)?, 0)),
            _ => Err(format!("unknown extension: {file}").into()),
        }
    }

    /// Reads only the footer, the messages' headers and the 8-byte
    /// prefixes, as table.md does.
    fn ipc_decoded(file: &str) -> Result<u64> {
        use std::io::{Seek, SeekFrom};
        let mut f = File::open(file)?;
        let size = f.metadata()?.len();
        let mut at = |o: u64, n: u64| -> Result<Vec<u8>> {
            if o.checked_add(n).is_none_or(|end| end > size) {
                return Err("the Arrow file is cut off".into());
            }
            f.seek(SeekFrom::Start(o))?;
            let mut bytes = vec![0u8; n as usize];
            f.read_exact(&mut bytes)?;
            Ok(bytes)
        };
        let tail: [u8; 10] = at(size - 10, 10)?.as_slice().try_into()?;
        let footer_len = arrow_ipc::reader::read_footer_length(tail)? as u64;
        let footer_bytes = at(size - 10 - footer_len, footer_len)?;
        let footer = arrow_ipc::root_as_footer(&footer_bytes).map_err(|e| e.to_string())?;
        let mut total = 0u64;
        let blocks = footer.recordBatches().into_iter().flatten().chain(footer.dictionaries().into_iter().flatten());
        for b in blocks {
            let (offset, meta, body) = (b.offset() as u64, b.metaDataLength() as u64, b.bodyLength() as u64);
            let m = at(offset, meta)?;
            let m = if m.starts_with(&[0xFF; 4]) { &m[8..] } else { &m[4..] };
            let message = arrow_ipc::root_as_message(m).map_err(|e| e.to_string())?;
            let batch = message
                .header_as_record_batch()
                .or_else(|| message.header_as_dictionary_batch().and_then(|d| d.data()))
                .ok_or("an Arrow message's header is damaged")?;
            total += body;
            if batch.compression().is_some() {
                for buffer in batch.buffers().into_iter().flatten() {
                    if buffer.length() < 8 {
                        continue;
                    }
                    let prefix: [u8; 8] = at(offset + meta + buffer.offset() as u64, 8)?.as_slice().try_into()?;
                    total += u64::try_from(i64::from_le_bytes(prefix)).unwrap_or(0);
                }
            }
        }
        Ok(total)
    }

    /// The bytes the batch's values take.
    fn values(batch: &RecordBatch) -> Result<usize> {
        let mut n = 0;
        for c in batch.columns() {
            n += c.to_data().get_slice_memory_size()?;
        }
        Ok(n)
    }

    pub fn whole(file: &str, cold: bool, text: bool, filter: &str) -> Result<()> {
        let bytes = std::fs::metadata(file)?.len();
        let (est, plain) = estimate(file, text)?;
        if cold {
            evict(file)?;
        }
        let base = peak();
        let ms = |t: Instant| t.elapsed().as_secs_f64() * 1000.0;

        let t = Instant::now();
        let (schema, batches) = read(file, text)?;
        let read_ms = ms(t);
        let arrow: usize = batches.iter().map(values).sum::<Result<usize>>()?;
        let chunks = batches.len();
        let read_peak = peak() - base;

        let t = Instant::now();
        let batch = arrow_select::concat::concat_batches(&schema, &batches)?;
        drop(batches);
        let concat_ms = ms(t);
        let concat_peak = peak() - base;

        let t = Instant::now();
        let keys = engine::keys(&batch, "city:asc,k:desc")?;
        let sorted = engine::sort(&batch, &keys)?;
        let sort_ms = ms(t);
        let sort_peak = peak() - base;

        let t = Instant::now();
        let kept = engine::filter(&sorted, &filter_of(filter)?)?;
        let filter_ms = ms(t);
        let filter_peak = peak() - base;

        println!(
            "bytes={bytes} est={est} plain={plain} rows={} cols={} batches={chunks} read_ms={read_ms:.1} arrow={arrow} \
             read_peak={read_peak} concat_ms={concat_ms:.1} concat_peak={concat_peak} sort_ms={sort_ms:.1} \
             sort_peak={sort_peak} filter_ms={filter_ms:.1} kept={} filter_peak={filter_peak}",
            batch.num_rows(),
            batch.num_columns(),
            kept.num_rows()
        );
        Ok(())
    }

    /// The filters, by about the share of rows they keep (k is 0 to 99;
    /// in a text read k compares as text, so f22 keeps about 15%):
    ///   f0    k < 0
    ///   f22   (k < 22 OR k IS NULL) AND NOT city LIKE 'zz%'
    ///   f99   k < 99
    ///   f100  k >= 0
    fn filter_of(name: &str) -> Result<Pred> {
        let sql = match name {
            "f0" => "k < 0",
            "f22" => "(k < 22 OR k IS NULL) AND NOT city LIKE 'zz%'",
            "f99" => "k < 99",
            "f100" => "k >= 0",
            _ => return Err(format!("unknown filter {name}").into()),
        };
        engine::parse(&[sql])
    }
}
