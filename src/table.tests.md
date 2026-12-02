# Table: tests

The tests of the reading layer (`table.md`). They are the body of the
`tests` module inside `table`, so `super::*` is the module. Every fixture is
written by the test that reads it, into a folder of its own under the
system's temporary folder: small files by hand or with Arrow's own writers,
and the large ones from a rule, so that every value read back can be
checked against the rule.

```rust
use super::*;
use arrow_array::{ArrayRef, Date32Array, Float64Array, Int64Array, StringArray};
use std::path::PathBuf;
```

## Fixtures

A test's folder is removed when the test ends, passed or failed.

```rust
struct Folder(PathBuf);

impl Folder {
    fn join(&self, name: impl AsRef<Path>) -> PathBuf {
        self.0.join(name)
    }
}

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn folder(tag: &str) -> Folder {
    let dir = std::env::temp_dir().join(format!("mako-table-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    Folder(dir)
}
```

The typed fixture: an integer, a text column with a null, a float and a
date (2024-01-31 is day 19753 of the Unix epoch).

```rust
fn small_batch() -> RecordBatch {
    let columns: Vec<(&str, ArrayRef)> = vec![
        ("id", Arc::new(Int64Array::from(vec![1, 2, 3]))),
        ("name", Arc::new(StringArray::from(vec![Some("ann"), None, Some("cy, \"q\"")]))),
        ("price", Arc::new(Float64Array::from(vec![1.5, 2.0, -3.25]))),
        ("day", Arc::new(Date32Array::from(vec![19753, 19754, 19755]))),
    ];
    RecordBatch::try_from_iter(columns).unwrap()
}

fn write(format: Format, path: &Path, batches: &[RecordBatch], group: Option<usize>) {
    let file = File::create(path).unwrap();
    let schema = batches[0].schema();
    match format {
        Format::Csv => {
            let mut w = arrow_csv::Writer::new(file);
            batches.iter().for_each(|b| w.write(b).unwrap());
        }
        Format::Parquet => {
            let props = group.map(|n| parquet::file::properties::WriterProperties::builder().set_max_row_group_row_count(Some(n)).build());
            let mut w = parquet::arrow::ArrowWriter::try_new(file, schema, props).unwrap();
            batches.iter().for_each(|b| w.write(b).unwrap());
            w.close().unwrap();
        }
        Format::Ndjson => {
            let mut w = arrow_json::LineDelimitedWriter::new(file);
            batches.iter().for_each(|b| w.write(b).unwrap());
            w.finish().unwrap();
        }
        Format::Ipc => {
            let mut w = arrow_ipc::writer::FileWriter::try_new(file, &schema).unwrap();
            batches.iter().for_each(|b| w.write(b).unwrap());
            w.finish().unwrap();
        }
    }
}

const ALL: [(Format, &str); 4] =
    [(Format::Csv, "csv"), (Format::Parquet, "parquet"), (Format::Ndjson, "ndjson"), (Format::Ipc, "arrow")];
```

## Each format

Every format gives back the fixture's names and its rows as text. The types
are the file's: Parquet and Arrow IPC store them; CSV's are inferred, the
date included; JSON has no date type, so there the date is text.

```rust
#[test]
fn each_format_reads_its_columns_and_rows() {
    let dir = folder("each");
    for (format, ext) in ALL {
        let path = dir.join(format!("small.{ext}"));
        write(format, &path, &[small_batch()], None);
        let mut t = Table::open(&path).unwrap_or_else(|e| panic!("{ext}: {e}"));
        assert_eq!(t.format(), format);
        let names: Vec<_> = t.schema().fields().iter().map(|f| f.name().as_str()).collect();
        assert_eq!(names, ["id", "name", "price", "day"], "{ext}");
        let types: Vec<_> = t.schema().fields().iter().map(|f| f.data_type().clone()).collect();
        let day = if format == Format::Ndjson { DataType::Utf8 } else { DataType::Date32 };
        assert_eq!(types, [DataType::Int64, DataType::Utf8, DataType::Float64, day], "{ext}");
        assert_eq!(t.row_count().unwrap(), 3, "{ext}");
        assert_eq!(
            t.rows(0, 3).unwrap(),
            [
                ["1", "ann", "1.5", "2024-01-31"],
                ["2", "", "2.0", "2024-02-01"],
                ["3", "cy, \"q\"", "-3.25", "2024-02-02"],
            ],
            "{ext}"
        );
        assert_eq!(t.cell(2, 1).unwrap().as_deref(), Some("cy, \"q\""), "{ext}");
        assert_eq!(t.cell(0, 3).unwrap().as_deref(), Some("2024-01-31"), "{ext}");
        assert_eq!(t.cell(1, 1).unwrap(), None, "{ext}: a null is None");
    }
}
```

Ranges: the end is excluded, a range is cut at the last row, one starting
past the end is empty, and a cell outside the table is an error.

```rust
#[test]
fn ranges_stop_at_the_end_and_cells_outside_are_errors() {
    let dir = folder("ranges");
    for (format, ext) in ALL {
        let path = dir.join(format!("small.{ext}"));
        write(format, &path, &[small_batch()], None);
        let mut t = Table::open(&path).unwrap();
        assert_eq!(t.rows(1, 2).unwrap().len(), 1, "{ext}");
        assert_eq!(t.rows(1, 99).unwrap().len(), 2, "{ext}");
        assert!(t.rows(3, 9).unwrap().is_empty(), "{ext}");
        assert!(t.rows(5000, 6000).unwrap().is_empty(), "{ext}");
        assert!(t.rows(2, 2).unwrap().is_empty(), "{ext}");
        assert!(t.rows(usize::MAX - 1, usize::MAX).unwrap().is_empty(), "{ext}");
        assert!(t.cell(3, 0).is_err(), "{ext}");
        assert!(t.cell(usize::MAX, 0).is_err(), "{ext}");
        assert!(t.cell(0, 4).is_err(), "{ext}");
        assert_eq!(t.cell(0, 0).unwrap().as_deref(), Some("1"), "{ext}");
    }
}
```

At most `MAX_ROWS` rows come back from one call.

```rust
#[test]
fn one_call_returns_at_most_max_rows() {
    let dir = folder("max");
    let path = dir.join("many.csv");
    let text: String = std::iter::once("n\n".to_string()).chain((0..MAX_ROWS + 50).map(|i| format!("{i}\n"))).collect();
    std::fs::write(&path, text).unwrap();
    let mut t = Table::open(&path).unwrap();
    let rows = t.rows(10, usize::MAX).unwrap();
    assert_eq!(rows.len(), MAX_ROWS);
    assert_eq!(rows[0], ["10"]);
}
```

## CSV as the reader reads it

The index must find the records Arrow's CSV reader finds. This file has
what moves a record boundary: quoted commas and newlines, doubled quotes,
a quote inside a plain field, `\r\n` line ends, blank lines, a byte order
mark, and no line end after the last row. It has 3000 rows, so reads start
from the second and third checkpoints; each row's `id` says which row it
is.

```rust
#[test]
fn csv_index_finds_the_rows_the_reader_finds() {
    let dir = folder("quirks");
    let mut text = String::from("\u{feff}id,note,day\r\n");
    for i in 0..3000 {
        let note = match i % 5 {
            0 => "\"two\nlines, quoted\"".to_string(),
            1 => "\"a \"\"quote\"\"\r\nand a CRLF\"".to_string(),
            2 => "in\"side".to_string(),
            3 => String::new(),
            _ => format!("plain {i}"),
        };
        text.push_str(&format!("{i},{note},2024-03-{:02}\r\n", 1 + i % 28));
        if i % 97 == 0 {
            text.push_str("\r\n\n");
        }
    }
    text.pop();
    text.pop();
    let path = dir.join("quirks.csv");
    std::fs::write(&path, &text).unwrap();
    let mut t = Table::open(&path).unwrap();
    let names: Vec<_> = t.schema().fields().iter().map(|f| f.name().clone()).collect();
    assert_eq!(names, ["id", "note", "day"]);
    assert_eq!(t.schema().field(2).data_type(), &DataType::Date32);
    for a in [2047, 2048, 2995, 1022, 0] {
        let rows = t.rows(a, a + 5).unwrap();
        for (k, row) in rows.iter().enumerate() {
            let i = a + k;
            assert_eq!(row[0], i.to_string(), "row {i}");
            assert_eq!(row[2], format!("2024-03-{:02}", 1 + i % 28), "row {i}");
        }
    }
    assert_eq!(t.cell(2045, 1).unwrap().as_deref(), Some("two\nlines, quoted"));
    assert_eq!(t.cell(2046, 1).unwrap().as_deref(), Some("a \"quote\"\r\nand a CRLF"));
    assert_eq!(t.cell(2047, 1).unwrap().as_deref(), Some("in\"side"));
    assert_eq!(t.row_count().unwrap(), 3000);
    assert_eq!(t.rows(2998, 3010).unwrap().len(), 2);
}
```

A column inferred from the sample as integers, holding a word further
down, still shows: that block is read as text.

```rust
#[test]
fn csv_block_that_breaks_the_inferred_type_shows_as_text() {
    let dir = folder("types");
    let mut text = String::from("n\n");
    (0..SAMPLE + 2000).for_each(|i| text.push_str(&format!("{i}\n")));
    text.push_str("many\n");
    let path = dir.join("types.csv");
    std::fs::write(&path, text).unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.schema().field(0).data_type(), &DataType::Int64);
    let total = t.row_count().unwrap();
    assert_eq!(total, SAMPLE + 2001);
    assert_eq!(t.rows(total - 2, total).unwrap(), [[(SAMPLE + 1999).to_string()], ["many".to_string()]]);
    assert_eq!(t.cell(5, 0).unwrap().as_deref(), Some("5"));
}
```

## Bad files

A bad file of each format is an error value, at opening or at the read
that reaches the bad part. Each format gets: bytes that are not that
format; a file of another format under its extension; a file cut short
(the CSV's last row loses fields and the JSON's last object its end, which
only the read of those rows can see); and an empty file.

```rust
fn fails(path: &Path) -> bool {
    match Table::open(path) {
        Err(_) => true,
        Ok(mut t) => match t.row_count() {
            Err(_) => true,
            Ok(n) => t.rows(n.saturating_sub(3), n + 1).is_err(),
        },
    }
}

#[test]
fn bad_files_are_errors() {
    let dir = folder("bad");
    let other = dir.join("other.parquet");
    write(Format::Parquet, &other, &[small_batch()], None);
    for (format, ext) in ALL {
        let good = dir.join(format!("good.{ext}"));
        write(format, &good, &[small_batch()], None);
        let bytes = std::fs::read(&good).unwrap();

        let garbage = dir.join(format!("garbage.{ext}"));
        std::fs::write(&garbage, b"\x00\x01\x02 this is no table \xff\xfe at all").unwrap();
        assert!(fails(&garbage), "{ext}: garbage");

        let wrong = dir.join(format!("wrong.{ext}"));
        let source = if format == Format::Parquet { dir.join("good.csv") } else { other.clone() };
        std::fs::copy(&source, &wrong).unwrap();
        assert!(fails(&wrong), "{ext}: another format");

        let cut = dir.join(format!("cut.{ext}"));
        let keep = if matches!(format, Format::Csv | Format::Ndjson) { bytes.len() - 12 } else { bytes.len() / 2 };
        std::fs::write(&cut, &bytes[..keep]).unwrap();
        assert!(fails(&cut), "{ext}: cut short");

        let empty = dir.join(format!("empty.{ext}"));
        std::fs::write(&empty, b"").unwrap();
        assert!(fails(&empty), "{ext}: empty");
    }
    assert!(Table::open(&dir.join("good.txt")).is_err(), "an unknown extension");
    assert!(Table::open(&dir.join("missing.csv")).is_err(), "a missing file");
}
```

Parquet and Arrow IPC files cut at every length are errors, none of them a
panic caught by `guarded`: the readers' own checks hold, the backstop is
not what passes this test.

```rust
#[test]
fn binary_files_cut_anywhere_are_errors_not_panics() {
    let dir = folder("cuts");
    for (format, ext) in [(Format::Parquet, "parquet"), (Format::Ipc, "arrow")] {
        let good = dir.join(format!("good.{ext}"));
        write(format, &good, &[small_batch(), small_batch()], None);
        let bytes = std::fs::read(&good).unwrap();
        let cut = dir.join(format!("cut.{ext}"));
        for keep in 0..bytes.len() {
            std::fs::write(&cut, &bytes[..keep]).unwrap();
            let result = Table::open(&cut).and_then(|mut t| t.rows(0, 10));
            let Err(e) = result else { panic!("{ext}: cut at {keep} of {} read", bytes.len()) };
            assert!(!e.0.contains("the reader failed"), "{ext}: cut at {keep}: {e}");
        }
    }
}
```

## Large files

The last rows of a 100,000-row file, in CSV and in Parquet (in row groups
of 30,000, so the last rows are in a group of their own, part-way into it),
and in Arrow IPC (batches of 8,192). Every value follows the rule in
`rule_batch`, so each row read is checked against the rule for its number.

```rust
fn rule_batch(from: usize, to: usize) -> RecordBatch {
    let ids: Vec<i64> = (from..to).map(|i| i as i64).collect();
    let columns: Vec<(&str, ArrayRef)> = vec![
        ("id", Arc::new(Int64Array::from(ids.clone()))),
        ("name", Arc::new(StringArray::from(ids.iter().map(|i| format!("name {i}")).collect::<Vec<_>>()))),
        ("price", Arc::new(Float64Array::from(ids.iter().map(|i| *i as f64 / 4.0).collect::<Vec<_>>()))),
        ("day", Arc::new(Date32Array::from(ids.iter().map(|i| 18_000 + (*i % 3000) as i32).collect::<Vec<_>>()))),
    ];
    RecordBatch::try_from_iter(columns).unwrap()
}

fn rule_row(i: usize) -> Vec<String> {
    let column = rule_batch(i, i + 1);
    let options = FormatOptions::new();
    column.columns().iter().map(|c| text(c.as_ref(), 0, &options).unwrap()).collect()
}

fn write_rule(format: Format, path: &Path, rows: usize, group: Option<usize>) {
    let batches: Vec<_> = (0..rows).step_by(8192).map(|from| rule_batch(from, (from + 8192).min(rows))).collect();
    write(format, path, &batches, group);
}

#[test]
fn the_last_rows_of_a_large_file_are_the_right_rows() {
    let dir = folder("large");
    let n = 100_000;
    for (format, ext) in [(Format::Csv, "csv"), (Format::Parquet, "parquet"), (Format::Ipc, "arrow")] {
        let path = dir.join(format!("large.{ext}"));
        write_rule(format, &path, n, Some(30_000));
        let mut t = Table::open(&path).unwrap();
        let last = t.rows(n - 40, n).unwrap();
        assert_eq!(last.len(), 40, "{ext}");
        for (k, row) in last.iter().enumerate() {
            assert_eq!(row, &rule_row(n - 40 + k), "{ext}: row {}", n - 40 + k);
        }
        assert_eq!(t.row_count().unwrap(), n, "{ext}");
        for a in [0, 29_990, 61_437, 50_000] {
            let rows = t.rows(a, a + 20).unwrap();
            assert_eq!(rows.len(), 20, "{ext}");
            for (k, row) in rows.iter().enumerate() {
                assert_eq!(row, &rule_row(a + k), "{ext}: row {}", a + k);
            }
        }
        assert_eq!(t.cell(n - 1, 1).unwrap(), Some(format!("name {}", n - 1)), "{ext}");
    }
}
```

The CSV index is built once: after the walk to the end, reading anywhere
walks no further, and the index holds one offset per `STRIDE` rows. The
window answers a read inside it without a new one.

```rust
#[test]
fn the_csv_index_is_built_once() {
    let dir = folder("once");
    let n = 100_000;
    let path = dir.join("once.csv");
    write_rule(Format::Csv, &path, n, None);
    let mut t = Table::open(&path).unwrap();
    t.rows(5000, 5010).unwrap();
    let Source::Text(text) = &t.source else { panic!("a CSV table is text") };
    assert_eq!(text.checkpoints.len(), 5000 / STRIDE + 1, "the walk stops at the block asked for");
    assert!(!text.done);
    assert_eq!(t.row_count().unwrap(), n);
    let Source::Text(text) = &t.source else { panic!() };
    let (frontier, checkpoints) = (text.frontier, text.checkpoints.len());
    assert_eq!(checkpoints, n / STRIDE + 1);
    assert_eq!(frontier, std::fs::metadata(&path).unwrap().len());
    t.rows(n - 10, n).unwrap();
    t.rows(10, 20).unwrap();
    let Source::Text(text) = &t.source else { panic!() };
    assert_eq!((text.frontier, text.checkpoints.len()), (frontier, checkpoints));
    let window = t.window.as_ref().unwrap();
    assert_eq!((window.start, window.end()), (0, STRIDE));
    assert!(window.covers(500, 600) && !window.covers(1000, 1100));
}
```

## Timing

Not a pass or fail check, and not run by default: the time to open a
1,000,000-row CSV, Parquet and Arrow IPC file and read its first screen
(50 rows), to count its rows, and to read its last screen, then the last
screen again a screen up (inside the window). Run it in a release build:

```text
cargo test --release --lib table::tests::timing -- --ignored --nocapture
```

```rust
#[test]
#[ignore]
fn timing() {
    use std::time::Instant;
    let dir = folder("timing");
    let n = 1_000_000;
    for (format, ext) in [(Format::Csv, "csv"), (Format::Parquet, "parquet"), (Format::Ipc, "arrow"), (Format::Ndjson, "ndjson")] {
        let path = dir.join(format!("timing.{ext}"));
        write_rule(format, &path, n, None);
        let size = std::fs::metadata(&path).unwrap().len();
        let ms = |t: Instant| t.elapsed().as_secs_f64() * 1000.0;
        let start = Instant::now();
        let mut t = Table::open(&path).unwrap();
        let first = t.rows(0, 50).unwrap();
        let first_ms = ms(start);
        let start = Instant::now();
        assert_eq!(t.row_count().unwrap(), n);
        let count_ms = ms(start);
        let start = Instant::now();
        let last = t.rows(n - 50, n).unwrap();
        let last_ms = ms(start);
        let start = Instant::now();
        t.rows(n - 100, n - 50).unwrap();
        let again_ms = ms(start);
        assert_eq!((first.len(), last.len()), (50, 50));
        assert_eq!(last[49], rule_row(n - 1));
        println!(
            "{ext:8} {:>4} MB: open + first screen {first_ms:7.1} ms, count {count_ms:7.1} ms, last screen {last_ms:7.1} ms, a screen up {again_ms:5.1} ms",
            size / 1_000_000
        );
    }
}
```
