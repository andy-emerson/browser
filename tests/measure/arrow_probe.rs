// The Arrow probe (W6's first task; D228): the alternative to Polars that
// only reads. What the Apache Arrow crates (arrow-csv, arrow-json,
// arrow-ipc, and parquet with its Arrow reader) add to Mako's binary, and
// how fast the first screen of a large file reads with them.
//
// Not part of the browser. `tests/measure/polars.sh arrow` builds Mako twice:
// once as it is, and once with these crates added and this module compiled
// into the binary, entered from `main` when the first argument is `--probe`.
// Every reader is reachable, plus the writers this probe uses to make its
// fixtures, which the viewer would not need: the difference is an upper
// bound. Parquet keeps the codecs Polars' Parquet reader has (Snappy,
// Brotli, Gzip, LZ4, Zstd), so both read the same files; Arrow IPC keeps
// LZ4 and Zstd for the same reason. There is no SQL and no query engine.
//
// Usage (inside the probe build), the same as tests/measure/polars_probe.rs:
//   mako-browser --probe generate DIR ROWS
//       writes DIR/rows.{csv,parquet,ipc,ndjson}: the same ROWS rows as the
//       Polars probe (same generator, same columns and types).
//   mako-browser --probe first-screen FILE cold|warm ROWS
//       reads FILE's schema (CSV and NDJSON: inferred from the first 100
//       records, as Polars does) and its first ROWS rows, every column.
//       Prints `ms=<milliseconds> rows=<n> cols=<n>`.
//   mako-browser --probe count FILE cold|warm
//       counts the file's rows: Parquet from its footer, the others by
//       reading every batch. Prints `ms=<milliseconds> rows=<n>`.
//   mako-browser --probe dates FILE
//       reads CSV FILE with an inferred schema and prints
//       `date=<type of the column named date>`.

use arrow_array::{
    ArrayRef, Date32Array, Float64Array, Int32Array, Int64Array, RecordBatch, StringArray,
};
use std::error::Error;
use std::fs::File;
use std::io::{BufReader, Seek, SeekFrom};
use std::path::Path;
use std::sync::Arc;
use std::time::Instant;

type Result<T> = std::result::Result<T, Box<dyn Error>>;

/// Records read to infer a CSV or NDJSON schema (Polars' default too).
const INFER: usize = 100;

/// Runs the probe when the first argument is `--probe`; returns the exit
/// status, or `None` for a normal launch.
pub fn run() -> Option<i32> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.first().map(String::as_str) != Some("--probe") {
        return None;
    }
    let result = match args.get(1..).unwrap_or_default() {
        [cmd, dir, rows] if cmd == "generate" => generate(Path::new(dir), parse(rows)),
        [cmd, file, temp, rows] if cmd == "first-screen" => {
            first_screen(file, temp == "cold", parse(rows))
        }
        [cmd, file, temp] if cmd == "count" => count(file, temp == "cold"),
        [cmd, file] if cmd == "dates" => dates(file),
        _ => Err("usage: see tests/measure/arrow_probe.rs".into()),
    };
    Some(match result {
        Ok(()) => 0,
        Err(e) => {
            eprintln!("arrow-probe: {e}");
            1
        }
    })
}

fn parse(n: &str) -> usize {
    n.parse().expect("a row count")
}

/// The fixture: the Polars probe's rows, as one record batch.
fn generate(dir: &Path, rows: usize) -> Result<()> {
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
    let file = |ext: &str| File::create(dir.join(format!("rows.{ext}")));
    // Dates are written as ISO text in CSV and NDJSON.
    let mut csv = arrow_csv::Writer::new(file("csv")?);
    csv.write(&batch)?;
    let mut parquet = parquet::arrow::ArrowWriter::try_new(file("parquet")?, schema.clone(), None)?;
    parquet.write(&batch)?;
    parquet.close()?;
    let mut ipc = arrow_ipc::writer::FileWriter::try_new(file("ipc")?, &schema)?;
    ipc.write(&batch)?;
    ipc.finish()?;
    let mut json = arrow_json::LineDelimitedWriter::new(file("ndjson")?);
    json.write(&batch)?;
    json.finish()?;
    println!("wrote {rows} rows to {}", dir.display());
    Ok(())
}

/// The batches of FILE, by its extension, `batch` rows at a time (at most
/// `limit` rows where the format can stop early by itself).
fn batches(
    file: &str,
    batch: usize,
    limit: Option<usize>,
) -> Result<Box<dyn Iterator<Item = std::result::Result<RecordBatch, arrow_schema::ArrowError>>>> {
    let mut f = File::open(file)?;
    Ok(match Path::new(file).extension().and_then(|e| e.to_str()) {
        Some("csv") => {
            let format = arrow_csv::reader::Format::default().with_header(true);
            let (schema, _) = format.infer_schema(&mut f, Some(INFER))?;
            f.seek(SeekFrom::Start(0))?;
            Box::new(
                arrow_csv::ReaderBuilder::new(Arc::new(schema))
                    .with_format(format)
                    .with_batch_size(batch)
                    .build(f)?,
            )
        }
        Some("parquet") => {
            use parquet::arrow::arrow_reader::ParquetRecordBatchReaderBuilder;
            let mut b = ParquetRecordBatchReaderBuilder::try_new(f)?.with_batch_size(batch);
            if let Some(n) = limit {
                b = b.with_limit(n);
            }
            Box::new(b.build()?)
        }
        Some("ipc" | "arrow" | "feather") => {
            Box::new(arrow_ipc::reader::FileReader::try_new(BufReader::new(f), None)?)
        }
        Some("ndjson" | "jsonl") => {
            let mut r = BufReader::new(f);
            let (schema, _) = arrow_json::reader::infer_json_schema_from_seekable(&mut r, Some(INFER))?;
            Box::new(
                arrow_json::ReaderBuilder::new(Arc::new(schema))
                    .with_batch_size(batch)
                    .build(r)?,
            )
        }
        _ => return Err(format!("unknown extension: {file}").into()),
    })
}

/// Drops FILE from the page cache, so the next read comes from the disk.
fn evict(file: &str) -> Result<()> {
    use std::os::fd::AsRawFd;
    let f = File::open(file)?;
    // SAFETY: a valid open descriptor; advice only, no memory is touched.
    let rc = unsafe { libc::posix_fadvise(f.as_raw_fd(), 0, 0, libc::POSIX_FADV_DONTNEED) };
    if rc != 0 {
        return Err(format!("posix_fadvise failed: {rc}").into());
    }
    Ok(())
}

fn first_screen(file: &str, cold: bool, rows: usize) -> Result<()> {
    if cold {
        evict(file)?;
    }
    let start = Instant::now();
    let first = batches(file, rows, Some(rows))?.next().transpose()?;
    let screen = first.map(|b| b.slice(0, rows.min(b.num_rows())));
    let ms = start.elapsed().as_secs_f64() * 1000.0;
    let (h, w) = screen.map_or((0, 0), |b| (b.num_rows(), b.num_columns()));
    println!("ms={ms:.1} rows={h} cols={w}");
    Ok(())
}

fn count(file: &str, cold: bool) -> Result<()> {
    if cold {
        evict(file)?;
    }
    let start = Instant::now();
    let n = if file.ends_with(".parquet") {
        let b = parquet::arrow::arrow_reader::ParquetRecordBatchReaderBuilder::try_new(File::open(file)?)?;
        b.metadata().file_metadata().num_rows() as usize
    } else {
        let mut n = 0;
        for b in batches(file, 65_536, None)? {
            n += b?.num_rows();
        }
        n
    };
    let ms = start.elapsed().as_secs_f64() * 1000.0;
    println!("ms={ms:.1} rows={n}");
    Ok(())
}

fn dates(file: &str) -> Result<()> {
    let b = batches(file, 1024, None)?.next().transpose()?.ok_or("empty file")?;
    println!("date={}", b.schema().field_with_name("date")?.data_type());
    Ok(())
}
