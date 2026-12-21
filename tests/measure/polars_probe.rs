// The Polars probe (W6's first task; D228): what Polars adds to Mako's
// binary, and how fast the first screen of a large file reads.
//
// Not part of the browser. tests/measure/polars.sh builds Mako twice: once
// as it is, and once with Polars added and this module compiled into the
// binary, entered from `main` when the first argument is `--probe`.
// So the size difference is what Polars costs Mako's own binary when every
// format the variant reads and SQL (if it has it) are reachable, plus the
// writers this probe uses to make its fixtures, which the viewer may not
// need: the difference is an upper bound.
//
// The script turns on, as features of its copy of Mako, what the variant's
// Polars features allow: `probe-sql`, `probe-json`, `probe-ipc`,
// `probe-dates`. Without `probe-sql`, `count` counts through the lazy API
// instead.
//
// Usage (inside the probe build):
//   mako-browser --probe generate DIR ROWS
//       writes DIR/rows.{csv,parquet,ipc,ndjson} (the formats compiled in):
//       ROWS rows of ints, floats, strings and dates.
//   mako-browser --probe first-screen FILE cold|warm ROWS
//       opens FILE lazily and collects its first ROWS rows, every column.
//       `cold` first asks the kernel to drop the file from the page cache
//       (posix_fadvise DONTNEED). Prints one line:
//       `ms=<milliseconds> rows=<n> cols=<n>`.
//   mako-browser --probe count FILE cold|warm
//       counts the file's rows (through Polars' SQL with `probe-sql`), as a
//       scroll bar needs.
//       Prints `ms=<milliseconds> rows=<n>`.
//   mako-browser --probe dates FILE
//       reads CSV FILE asking the reader to parse dates, and prints
//       `date=<type of the column named date>`. Without Polars'
//       `dtype-date` feature this panics; without `temporal` (no
//       `probe-dates`) it fails.
//
// Each run is a fresh process, so Polars' thread pool starts inside the
// timed span, as it would the first time a page opens a table.

use polars::prelude::*;
#[cfg(feature = "probe-sql")]
use polars::sql::SQLContext;
use std::path::Path;
use std::time::Instant;

/// Runs the probe when the first argument is `--probe`; returns the
/// exit status, or `None` for a normal launch.
pub fn run() -> Option<i32> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().map(String::as_str) != Some("--probe") {
        return None;
    }
    let result = match args.get(1..).unwrap_or_default() {
        [cmd, dir, rows] if cmd == "generate" => generate(Path::new(dir), parse(rows)),
        [cmd, file, temp, rows] if cmd == "first-screen" => {
            first_screen(file, temp == "cold", parse(rows) as IdxSize)
        }
        [cmd, file, temp] if cmd == "count" => count(file, temp == "cold"),
        [cmd, file] if cmd == "dates" => dates(file),
        _ => Err(polars_err!(InvalidOperation: "usage: see tests/measure/polars_probe.rs")),
    };
    Some(match result {
        Ok(()) => 0,
        Err(e) => {
            eprintln!("polars-probe: {e}");
            1
        }
    })
}

fn parse(n: &str) -> usize {
    n.parse().expect("a row count")
}

/// The fixture: ROWS rows of mixed types, from a fixed-seed generator so
/// every run writes the same files.
fn generate(dir: &Path, rows: usize) -> PolarsResult<()> {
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
    let date = Series::new("date".into(), days).cast(&DataType::Date)?;
    let mut df = DataFrame::new(
        rows,
        vec![
            Column::new("id".into(), ids),
            Column::new("qty".into(), qty),
            Column::new("price".into(), price),
            Column::new("ratio".into(), ratio),
            Column::new("name".into(), names),
            Column::new("city".into(), cities),
            date.into(),
        ],
    )?;
    let file = |ext: &str| std::fs::File::create(dir.join(format!("rows.{ext}")));
    // This feature set's CSV writer refuses dates, so the CSV holds them as
    // ISO text (as most CSV files do).
    let iso: Vec<String> = df.column("date")?.cast(&DataType::Int32)?.i32()?.into_no_null_iter().map(iso_date).collect();
    let mut csv = df.clone();
    csv.with_column(Column::new("date".into(), iso))?;
    CsvWriter::new(file("csv")?).finish(&mut csv)?;
    ParquetWriter::new(file("parquet")?).finish(&mut df)?;
    #[cfg(feature = "probe-ipc")]
    IpcWriter::new(file("ipc")?).finish(&mut df)?;
    #[cfg(feature = "probe-json")]
    JsonWriter::new(file("ndjson")?).with_json_format(JsonFormat::JsonLines).finish(&mut df)?;
    println!("wrote {rows} rows to {}", dir.display());
    Ok(())
}

/// Days since 1970-01-01 as `YYYY-MM-DD` (Howard Hinnant's civil_from_days).
fn iso_date(days: i32) -> String {
    let z = days as i64 + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    format!("{y:04}-{m:02}-{d:02}")
}

/// A lazy scan of FILE, by its extension: the viewer's way in.
fn scan(file: &str) -> PolarsResult<LazyFrame> {
    let path = PlRefPath::new(file);
    match Path::new(file).extension().and_then(|e| e.to_str()) {
        // Dates stay text: with this feature set, asking the CSV reader to
        // parse them panics ("activate one of {'dtype-date', ...}").
        Some("csv") => LazyCsvReader::new(path).finish(),
        Some("parquet") => LazyFrame::scan_parquet(path, ScanArgsParquet::default()),
        #[cfg(feature = "probe-ipc")]
        Some("ipc" | "arrow" | "feather") => {
            LazyFrame::scan_ipc(path, Default::default(), Default::default())
        }
        #[cfg(feature = "probe-json")]
        Some("ndjson" | "jsonl") => LazyJsonLineReader::new(path).finish(),
        _ => Err(polars_err!(InvalidOperation: "unknown extension: {file}")),
    }
}

/// Drops FILE from the page cache, so the next read comes from the disk.
fn evict(file: &str) -> PolarsResult<()> {
    use std::os::fd::AsRawFd;
    let f = std::fs::File::open(file)?;
    // SAFETY: a valid open descriptor; advice only, no memory is touched.
    let rc = unsafe { libc::posix_fadvise(f.as_raw_fd(), 0, 0, libc::POSIX_FADV_DONTNEED) };
    if rc != 0 {
        return Err(polars_err!(ComputeError: "posix_fadvise failed: {rc}"));
    }
    Ok(())
}

fn first_screen(file: &str, cold: bool, rows: IdxSize) -> PolarsResult<()> {
    if cold {
        evict(file)?;
    }
    let start = Instant::now();
    let df = scan(file)?.limit(rows).collect()?;
    let ms = start.elapsed().as_secs_f64() * 1000.0;
    println!("ms={ms:.1} rows={} cols={}", df.height(), df.width());
    Ok(())
}

fn count(file: &str, cold: bool) -> PolarsResult<()> {
    if cold {
        evict(file)?;
    }
    let start = Instant::now();
    #[cfg(feature = "probe-sql")]
    let df = {
        let mut ctx = SQLContext::new();
        ctx.register("t", scan(file)?);
        ctx.execute("SELECT COUNT(*) AS n FROM t")?.collect()?
    };
    #[cfg(not(feature = "probe-sql"))]
    let df = scan(file)?.select([len().alias("n")]).collect()?;
    let ms = start.elapsed().as_secs_f64() * 1000.0;
    let n = df.column("n")?.get(0)?;
    println!("ms={ms:.1} rows={n}");
    Ok(())
}

/// Needs Polars' `temporal` feature, which `dtype-date` and the formats
/// beyond CSV and Parquet bring in; the script's `probe-dates` says so.
#[cfg(feature = "probe-dates")]
fn dates(file: &str) -> PolarsResult<()> {
    let df = LazyCsvReader::new(PlRefPath::new(file)).with_try_parse_dates(true).finish()?.collect()?;
    println!("date={}", df.column("date")?.dtype());
    Ok(())
}

#[cfg(not(feature = "probe-dates"))]
fn dates(_: &str) -> PolarsResult<()> {
    Err(polars_err!(InvalidOperation: "no date parsing: this feature set lacks Polars' `temporal`"))
}
