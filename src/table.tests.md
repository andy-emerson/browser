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

A test's folder is removed when the test ends, passed or failed. `cell`
reads one cell's text, `None` for a null.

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

fn cell(t: &mut Table, row: usize, col: usize) -> Option<String> {
    t.cell(row, col).unwrap().map(|c| c.text)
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
        Format::Csv(_) => {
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
    [(Format::Csv(b','), "csv"), (Format::Parquet, "parquet"), (Format::Ndjson, "ndjson"), (Format::Ipc, "arrow")];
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
        assert_eq!(t.separator(), match format {
            Format::Csv(separator) => Some(separator),
            _ => None,
        }, "{ext}");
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
        assert_eq!(cell(&mut t, 2, 1).as_deref(), Some("cy, \"q\""), "{ext}");
        assert_eq!(cell(&mut t, 0, 3).as_deref(), Some("2024-01-31"), "{ext}");
        assert_eq!(cell(&mut t, 1, 1), None, "{ext}: a null is None");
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
        assert_eq!(cell(&mut t, 0, 0).as_deref(), Some("1"), "{ext}");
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
    assert_eq!(cell(&mut t, 2045, 1).as_deref(), Some("two\nlines, quoted"));
    assert_eq!(cell(&mut t, 2046, 1).as_deref(), Some("a \"quote\"\r\nand a CRLF"));
    assert_eq!(cell(&mut t, 2047, 1).as_deref(), Some("in\"side"));
    assert_eq!(t.row_count().unwrap(), 3000);
    assert_eq!(t.rows(2998, 3010).unwrap().len(), 2);
}
```

A column inferred from the sample as integers, holding a word further
down, still shows: the rows are read as text, whatever the column's type.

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
    assert_eq!(cell(&mut t, 5, 0).as_deref(), Some("5"));
}
```

## Bad files

A bad file of each format is an error value, at opening or at the read
that reaches the bad part. Each format gets: bytes that are not that
format; a file of another format under its extension; a file cut short
(the JSON's last object loses its end, which only the walk to that line
can see); and an empty file. A CSV cut short is not an error but a short
last row, padded like any short row (see "Ragged CSV").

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
        let keep = if matches!(format, Format::Csv(_) | Format::Ndjson) { bytes.len() - 12 } else { bytes.len() / 2 };
        std::fs::write(&cut, &bytes[..keep]).unwrap();
        if matches!(format, Format::Csv(_)) {
            let last = Table::open(&cut).unwrap().rows(2, 3).unwrap().remove(0);
            assert_eq!((last[0].as_str(), last[3].as_str()), ("3", ""), "csv: cut short is a short row");
        } else {
            assert!(fails(&cut), "{ext}: cut short");
        }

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
    let mut out = Vec::new();
    show(&rule_batch(i, i + 1), 0..1, &mut out);
    out.remove(0)
}

fn write_rule(format: Format, path: &Path, rows: usize, group: Option<usize>) {
    let batches: Vec<_> = (0..rows).step_by(8192).map(|from| rule_batch(from, (from + 8192).min(rows))).collect();
    write(format, path, &batches, group);
}

#[test]
fn the_last_rows_of_a_large_file_are_the_right_rows() {
    let dir = folder("large");
    let n = 100_000;
    for (format, ext) in [(Format::Csv(b','), "csv"), (Format::Parquet, "parquet"), (Format::Ipc, "arrow")] {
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
        assert_eq!(cell(&mut t, n - 1, 1), Some(format!("name {}", n - 1)), "{ext}");
    }
}
```

The CSV index is built once: a read walks only to the end of the blocks
it reads; after the walk to the end, reading anywhere walks no further, and the index holds one offset per `STRIDE` rows. The
window answers a read inside it without a new one.

```rust
#[test]
fn the_csv_index_is_built_once() {
    let dir = folder("once");
    let n = 100_000;
    let path = dir.join("once.csv");
    write_rule(Format::Csv(b','), &path, n, None);
    let mut t = Table::open(&path).unwrap();
    t.rows(5000, 5010).unwrap();
    let Source::Text(text) = &t.source else { panic!("a CSV table is text") };
    assert_eq!(text.checkpoints.len(), 5010_usize.div_ceil(STRIDE) + 1, "the walk stops at the end of the blocks read");
    assert!(!text.done);
    assert_eq!(t.row_count().unwrap(), n);
    let Source::Text(text) = &t.source else { panic!() };
    let (frontier, checkpoints) = (text.frontier.offset, text.checkpoints.len());
    assert_eq!(checkpoints, n / STRIDE + 1);
    assert_eq!(frontier, std::fs::metadata(&path).unwrap().len());
    t.rows(n - 10, n).unwrap();
    t.rows(10, 20).unwrap();
    let Source::Text(text) = &t.source else { panic!() };
    assert_eq!((text.frontier.offset, text.checkpoints.len()), (frontier, checkpoints));
    let window = t.window.as_ref().unwrap();
    assert_eq!((window.start, window.end()), (0, STRIDE));
    assert!(window.covers(500, 600) && !window.covers(1000, 1100));
}
```

## Text as the file has it

A CSV cell is the field as the file writes it, in every block: the rows
before a value that breaks the column's inferred type show the same text
as the rows after it (`1.50` is not `1.5` in one block and `1.50` in the
next, nor `TRUE` and `true`).

```rust
#[test]
fn csv_cells_are_the_files_text_in_every_block() {
    let dir = folder("astext");
    let path = dir.join("floats.csv");
    let mut text = String::from("f,b\n");
    (0..3000).for_each(|_| text.push_str("1.50,TRUE\n"));
    text.push_str("x,y\n");
    std::fs::write(&path, text).unwrap();
    let mut t = Table::open(&path).unwrap();
    let types: Vec<_> = t.schema().fields().iter().map(|f| f.data_type().clone()).collect();
    assert_eq!(types, [DataType::Float64, DataType::Boolean]);
    assert_eq!(t.rows(0, 1).unwrap(), [["1.50", "TRUE"]]);
    assert_eq!(t.rows(2999, 3001).unwrap(), [["1.50", "TRUE"], ["x", "y"]]);
}
```

A CSV with only its header has text columns, not `Null` ones, and no
rows; so does a JSON key that is null all through the sample.

```rust
#[test]
fn columns_with_no_values_in_the_sample_are_text() {
    let dir = folder("headeronly");
    for (name, body) in [("newline.csv", "a,b\n"), ("bare.csv", "a,b"), ("nulls.json", "{\"a\":1,\"n\":null}\n")] {
        let path = dir.join(name);
        std::fs::write(&path, body).unwrap();
        let mut t = Table::open(&path).unwrap();
        let last = t.schema().fields().last().unwrap().clone();
        assert_eq!(last.data_type(), &DataType::Utf8, "{name}");
        if name.ends_with(".csv") {
            assert_eq!(t.row_count().unwrap(), 0, "{name}");
            assert!(t.rows(0, 5).unwrap().is_empty(), "{name}");
        }
    }
}
```

A JSON value of another type than its column's sample shows as text: a
string as its content, anything else as compact JSON with numbers as
written. A key that isn't in the sample is not a column.

```rust
#[test]
fn json_values_of_another_type_show_as_text_and_unsampled_keys_are_dropped() {
    let dir = folder("jsontext");
    let path = dir.join("later.json");
    let mut text = String::new();
    (0..1500).for_each(|i| text.push_str(&format!("{{\"id\":{i},\"s\":\"v{i}\"}}\n")));
    text.push_str("{\"id\":\"word\",\"s\":{\"a\":[1,2.50,\"q\\\"}\"],\"b\":null,\"c\":{}},\"extra\":1}\n");
    text.push_str("{\"s\":true,\"id\":1e3}\n");
    std::fs::write(&path, text).unwrap();
    let mut t = Table::open(&path).unwrap();
    let fields: Vec<_> = t.schema().fields().iter().map(|f| (f.name().clone(), f.data_type().clone())).collect();
    assert_eq!(fields, [("id".to_string(), DataType::Int64), ("s".to_string(), DataType::Utf8)]);
    assert_eq!(
        t.rows(1499, 1502).unwrap(),
        [["1499", "v1499"], ["word", r#"{"a":[1,2.50,"q\"}"],"b":null,"c":{}}"#], ["1e3", "true"]]
    );
}
```

## Ragged CSV

A row shorter than the header is padded with nulls and a longer one loses
its extra fields, in the sample that opening reads and further down.

```rust
#[test]
fn csv_rows_of_the_wrong_length_are_padded_or_cut() {
    let dir = folder("ragged");
    let path = dir.join("ragged.csv");
    std::fs::write(&path, "a,b\n1,2\n3\n4,5,6\n\"7\",\"8,9\",\"x\ny\"\n").unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.rows(0, 9).unwrap(), [["1", "2"], ["3", ""], ["4", "5"], ["7", "8,9"]]);
    assert_eq!(cell(&mut t, 1, 1), None);
    let mut text = String::from("a,b\n");
    (0..3000).for_each(|i| text.push_str(&format!("{i},{i}\n")));
    text.push_str("9\n1,2,3,4,5\n");
    std::fs::write(&path, text).unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.rows(2048, 2050).unwrap().len(), 2);
    assert_eq!(t.rows(2999, 3005).unwrap(), [["2999", "2999"], ["9", ""], ["1", "2"]]);
    assert_eq!(t.row_count().unwrap(), 3002);
}
```

An error the CSV reader reports for a record names the file's line where
that record begins, counted from the start of the file, not from where the
read began. Every record the reader is given has been walked and fits, so
a real file rarely makes it fail (bytes that are not UTF-8 are replaced,
below); the error is made here as Arrow words it, for the 1,027th record
of a read that starts at row 2048, where every row takes two lines, so
the record is row 3074 and starts at line 6150.

```rust
#[test]
fn csv_errors_name_the_line_from_the_start_of_the_file() {
    let dir = folder("lines");
    let path = dir.join("lines.csv");
    let mut bytes = b"id,note\n".to_vec();
    (0..3100).for_each(|i| bytes.extend(format!("{i},\"two\nlines\"\n").as_bytes()));
    std::fs::write(&path, bytes).unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.rows(2049, 2050).unwrap(), [["2049", "two\nlines"]]);
    let Source::Text(text) = &t.source else { panic!("not text") };
    let from = text.checkpoints[2];
    let e = ArrowError::CsvError("incorrect number of fields for line 1027, expected 2 got 3".into());
    assert_eq!(text.relined(from, e).0, "Csv error: incorrect number of fields for line 6150, expected 2 got 3");
}
```

## TSV and a semicolon-separated CSV

A `.tsv` (any case) is the CSV reader with a tab as its separator. A quoted
field keeps a tab and a newline, and a comma in a cell stays in the cell.
A `.csv` whose header record has no comma outside quotes and at least one
semicolon is read with a semicolon; a comma in that header, or a semicolon
only inside quotes, keeps the comma. Rows below the header are not asked.
Reading a few thousand rows from a checkpoint, or the whole table, gives
the same cells as reading those rows from the top. A quoted field right
after a semicolon, holding a comma and a newline, is one cell on that
far read and in the whole table, the same as from the top.

```rust
#[test]
fn a_tsv_reads_a_quoted_field_holding_a_tab_and_a_newline() {
    let dir = folder("tsv-quoted");
    let body = "name\tnote\nada\t\"has\ta tab\nand a line\"\nbea\tplain\n";
    for name in ["quoted.tsv", "quoted.TSV"] {
        let path = dir.join(name);
        std::fs::write(&path, body).unwrap();
        let mut t = Table::open(&path).unwrap();
        assert_eq!(t.format(), Format::Csv(b'\t'), "{name}");
        assert_eq!(t.separator(), Some(b'\t'), "{name}");
        assert_eq!(t.row_count().unwrap(), 2, "{name}");
        assert_eq!(t.rows(0, 2).unwrap(), [["ada", "has\ta tab\nand a line"], ["bea", "plain"]], "{name}");
        assert_eq!(cell(&mut t, 0, 1).as_deref(), Some("has\ta tab\nand a line"), "{name}");
    }
}

#[test]
fn a_semicolon_csv_reads_its_columns() {
    let dir = folder("semi");
    let path = dir.join("semi.csv");
    std::fs::write(&path, "name;city;n\nann;paris;1\n\"bo;b\";lyon;2\n").unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.separator(), Some(b';'));
    assert_eq!(t.format(), Format::Csv(b';'));
    let names: Vec<_> = t.schema().fields().iter().map(|f| f.name().as_str()).collect();
    assert_eq!(names, ["name", "city", "n"]);
    assert_eq!(t.rows(0, 2).unwrap(), [["ann", "paris", "1"], ["bo;b", "lyon", "2"]]);
    assert_eq!(cell(&mut t, 1, 0).as_deref(), Some("bo;b"));
}

#[test]
fn a_csv_header_with_a_comma_and_a_semicolon_keeps_the_comma() {
    let dir = folder("semi-comma");
    let path = dir.join("both.csv");
    std::fs::write(&path, "name,city;note\nann,paris;x\n").unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.separator(), Some(b','));
    let names: Vec<_> = t.schema().fields().iter().map(|f| f.name().as_str()).collect();
    assert_eq!(names, ["name", "city;note"]);
    assert_eq!(t.rows(0, 1).unwrap(), [["ann", "paris;x"]]);
}

#[test]
fn a_csv_header_with_a_semicolon_only_inside_quotes_keeps_the_comma() {
    let dir = folder("semi-quoted");
    for (name, body, columns, row) in [
        ("beside.csv", "name,\"city;note\"\nann,\"paris;x\"\n", vec!["name", "city;note"], vec!["ann", "paris;x"]),
        ("only.csv", "\"city;note\"\n\"paris;x\"\n", vec!["city;note"], vec!["paris;x"]),
    ] {
        let path = dir.join(name);
        std::fs::write(&path, body).unwrap();
        let mut t = Table::open(&path).unwrap();
        assert_eq!(t.separator(), Some(b','), "{name}");
        let names: Vec<_> = t.schema().fields().iter().map(|f| f.name().as_str()).collect();
        assert_eq!(names, columns, "{name}");
        assert_eq!(t.rows(0, 1).unwrap(), [row], "{name}");
    }
}

#[test]
fn a_quoted_comma_and_a_semicolon_in_the_header_uses_the_semicolon() {
    let dir = folder("semi-inside");
    let path = dir.join("inside.csv");
    std::fs::write(&path, "a;\"b,c\"\n1;2\n").unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.separator(), Some(b';'));
    let names: Vec<_> = t.schema().fields().iter().map(|f| f.name().as_str()).collect();
    assert_eq!(names, ["a", "b,c"]);
    assert_eq!(t.rows(0, 1).unwrap(), [["1", "2"]]);
}

#[test]
fn the_separator_is_decided_by_the_header_alone() {
    let dir = folder("semi-below");
    let path = dir.join("below.csv");
    std::fs::write(&path, "name;city\nann,bob;paris\n").unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.separator(), Some(b';'));
    let names: Vec<_> = t.schema().fields().iter().map(|f| f.name().as_str()).collect();
    assert_eq!(names, ["name", "city"]);
    assert_eq!(t.rows(0, 1).unwrap(), [["ann,bob", "paris"]]);
}

#[test]
fn a_tsv_keeps_a_comma_inside_a_cell() {
    let dir = folder("tsv-comma");
    let path = dir.join("comma.tsv");
    std::fs::write(&path, "name\tnote\nann\thello, world\n").unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.separator(), Some(b'\t'));
    assert_eq!(t.rows(0, 1).unwrap(), [["ann", "hello, world"]]);
    assert_eq!(cell(&mut t, 0, 1).as_deref(), Some("hello, world"));
}

#[test]
fn a_tsv_read_far_down_or_whole_matches_reading_from_the_top() {
    let dir = folder("tsv-far");
    let path = dir.join("many.tsv");
    let n = 3000;
    let mut text = String::from("id\tnote\n");
    for i in 0..n {
        if i == 1500 {
            text.push_str("1500\t\"has\ta tab, and\na line\"\n");
        } else if i == 2500 {
            text.push_str("2500\tkept\tdropped\n");
        } else {
            text.push_str(&format!("{i}\trow {i}, ok\n"));
        }
    }
    std::fs::write(&path, text).unwrap();
    let row = |i: usize| -> Vec<String> {
        if i == 1500 {
            vec!["1500".into(), "has\ta tab, and\na line".into()]
        } else if i == 2500 {
            vec!["2500".into(), "kept".into()]
        } else {
            vec![i.to_string(), format!("row {i}, ok")]
        }
    };
    let mut top = Table::open(&path).unwrap();
    let from_top = top.rows(0, 2503).unwrap();
    assert_eq!(from_top[0], row(0));
    assert_eq!(from_top[1500], row(1500));
    assert_eq!(&from_top[2500..2503], &[row(2500), row(2501), row(2502)]);
    assert_eq!(cell(&mut top, 1500, 1).as_deref(), Some("has\ta tab, and\na line"));
    assert_eq!(top.row_count().unwrap(), n);
    let mut far = Table::open(&path).unwrap();
    assert_eq!(far.separator(), Some(b'\t'));
    assert_eq!(far.rows(2500, 2503).unwrap(), &from_top[2500..2503]);
    assert_eq!(far.rows(1500, 1501).unwrap(), [from_top[1500].clone()]);
    let whole = far.whole_within(u64::MAX).unwrap();
    assert_eq!(whole.row_count(), n);
    assert_eq!(whole.rows(&[0, 1500, 2500, 2999]).unwrap(), [row(0), row(1500), row(2500), row(2999)]);
}

#[test]
fn a_semicolon_csv_read_far_down_or_whole_matches_reading_from_the_top() {
    let dir = folder("semi-far");
    let path = dir.join("many.csv");
    let n = 3000;
    let mut text = String::from("id;note\n");
    for i in 0..n {
        if i == 1500 || i == 2500 {
            text.push_str(&format!("{i};\""));
            text.push_str(",\nstill, the field");
            text.push_str("\"\n");
        } else {
            text.push_str(&format!("{i};row {i}, ok\n"));
        }
    }
    std::fs::write(&path, text).unwrap();
    let row = |i: usize| -> Vec<String> {
        if i == 1500 || i == 2500 {
            vec![i.to_string(), ",\nstill, the field".into()]
        } else {
            vec![i.to_string(), format!("row {i}, ok")]
        }
    };
    let mut top = Table::open(&path).unwrap();
    assert_eq!(top.separator(), Some(b';'));
    let from_top = top.rows(0, 2503).unwrap();
    assert_eq!(from_top[0], row(0));
    assert_eq!(from_top[1500], row(1500));
    assert_eq!(&from_top[2500..2503], &[row(2500), row(2501), row(2502)]);
    assert_eq!(cell(&mut top, 1500, 1).as_deref(), Some(",\nstill, the field"));
    assert_eq!(top.row_count().unwrap(), n);
    let mut far = Table::open(&path).unwrap();
    assert_eq!(far.separator(), Some(b';'));
    assert_eq!(far.rows(2500, 2503).unwrap(), &from_top[2500..2503]);
    assert_eq!(far.rows(1500, 1501).unwrap(), [from_top[1500].clone()]);
    assert_eq!(cell(&mut far, 2500, 1).as_deref(), Some(",\nstill, the field"));
    let whole = far.whole_within(u64::MAX).unwrap();
    assert_eq!(whole.row_count(), n);
    assert_eq!(whole.rows(&[0, 1500, 2500, 2999]).unwrap(), [row(0), row(1500), row(2500), row(2999)]);
}
```

## Bytes that are not UTF-8

A byte that is not UTF-8 shows as `�` in its field, and every row of its
block reads, in CSV and JSON: here row 1500 of 3000, in the block of rows
1024 to 2047, holds the byte `\xff` (and the JSON one, also a cut
character, `\xe2\x82`). Each bad sequence is one `�`; the rest of the field
and every other row are as the file has them, the count doesn't change,
and the next block still starts at row 2048. A bad byte in the rows that
opening samples for the columns doesn't stop the file opening. A row of
20 MB of bad bytes fits the CSV budget as it is in the file (twice 20 MB)
but not replaced (three bytes each): every read of its block is that
error, since the walk that fits a read to the budget counts the file's
bytes, not the replaced text.

```rust
#[test]
fn a_byte_that_is_not_utf8_shows_as_a_replacement_character() {
    let dir = folder("notutf8");
    for ext in ["csv", "json"] {
        let path = dir.join(format!("bad.{ext}"));
        let mut bytes = if ext == "csv" { b"n,word\n".to_vec() } else { Vec::new() };
        for r in 0..3000 {
            let word = if r == 1500 { b"ab\xffcd\xe2\x82".to_vec() } else { format!("w{r}").into_bytes() };
            if ext == "csv" {
                bytes.extend(format!("{r},").as_bytes());
                bytes.extend(&word);
            } else {
                bytes.extend(format!("{{\"n\":{r},\"word\":\"").as_bytes());
                bytes.extend(&word);
                bytes.extend(b"\"}");
            }
            bytes.push(b'\n');
        }
        std::fs::write(&path, bytes).unwrap();
        let mut t = Table::open(&path).unwrap();
        assert_eq!(t.row_count().unwrap(), 3000, "{ext}");
        let rows = t.rows(1024, 2048).unwrap_or_else(|e| panic!("{ext}: {e}"));
        assert_eq!(rows.len(), 1024, "{ext}");
        for (k, row) in rows.iter().enumerate() {
            let r = 1024 + k;
            let word = if r == 1500 { "ab\u{FFFD}cd\u{FFFD}".to_string() } else { format!("w{r}") };
            assert_eq!(row, &[r.to_string(), word], "{ext}");
        }
        for r in 1024..2048 {
            assert!(t.cell(r, 1).is_ok(), "{ext}: row {r}");
        }
        assert_eq!(cell(&mut t, 1500, 1).as_deref(), Some("ab\u{FFFD}cd\u{FFFD}"), "{ext}");
        assert_eq!(t.rows(2048, 2050).unwrap(), [["2048", "w2048"], ["2049", "w2049"]], "{ext}");
        assert_eq!(t.row_count().unwrap(), 3000, "{ext}");
        let path = dir.join(format!("early.{ext}"));
        let body: &[u8] = if ext == "csv" { b"n,w\n1,a\xffb\n2,c\n" } else { b"{\"n\":1,\"w\":\"a\xffb\"}\n{\"n\":2,\"w\":\"c\"}\n" };
        std::fs::write(&path, body).unwrap();
        let mut t = Table::open(&path).unwrap_or_else(|e| panic!("{ext}: {e}"));
        assert_eq!(t.rows(0, 2).unwrap(), [["1", "a\u{FFFD}b"], ["2", "c"]], "{ext}");
    }
    let path = dir.join("wide.csv");
    let mut bytes = b"a\n1\n".to_vec();
    bytes.extend(vec![0xff; 20 << 20]);
    bytes.extend(b"\n3\n");
    std::fs::write(&path, bytes).unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.row_count().unwrap(), 3);
    for a in 0..3 {
        let e = t.rows(a, a + 1).unwrap_err();
        assert!(e.0.starts_with("these rows are too long to show: with their bytes that are not UTF-8 replaced"), "{e}");
    }
}
```

## One JSON object per line

A `.json` file whose first object is on its first line, and whose later
objects are not one a line, is an error naming the line, never rows
counted one way and read another. Here an object is
spread over three lines at line 1200: the rows before its block read, and
any read or count that reaches it is that error.

```rust
#[test]
fn json_that_is_not_one_object_per_line_is_an_error_never_wrong_rows() {
    let dir = folder("ndjsonlines");
    let path = dir.join("pretty.json");
    let mut text = String::new();
    (0..1199).for_each(|i| text.push_str(&format!("{{\"id\":{i}}}\n")));
    text.push_str("{\n  \"id\": 1199\n}\n");
    (1200..3000).for_each(|i| text.push_str(&format!("{{\"id\":{i}}}\n")));
    std::fs::write(&path, text).unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.rows(0, 3).unwrap(), [["0"], ["1"], ["2"]]);
    let message = "not newline-delimited JSON (line 1200)";
    assert_eq!(t.row_count().unwrap_err().0, message);
    for a in [1023, 1024, 1199, 2048, 2990] {
        match t.rows(a, a + 5) {
            Err(e) => assert_eq!(e.0, message),
            Ok(rows) => rows.iter().enumerate().for_each(|(k, row)| assert_eq!(row[0], (a + k).to_string())),
        }
    }
    assert_eq!(t.rows(1020, 1023).unwrap(), [["1020"], ["1021"], ["1022"]]);
    for (name, body, line) in [
        ("two", "{\"id\":0}\n{\"id\":1} {\"id\":2}\n", 2),
        ("scalar", "{\"id\":0}\n7\n", 2),
        ("open", "{\"id\":0}\n{\"id\":\n", 2),
        ("closed", "{\"id\":0}}\n", 1),
        ("string", "{\"id\":0}\n\n\n{\"id\":\"a\n\"}\n", 4),
    ] {
        let path = dir.join(format!("{name}.json"));
        std::fs::write(&path, body).unwrap();
        let e = Table::open(&path).and_then(|mut t| t.row_count()).unwrap_err();
        assert_eq!(e.0, format!("not newline-delimited JSON (line {line})"), "{name}");
    }
    let path = dir.join("braces.json");
    std::fs::write(&path, "{\"s\":\"a}\\\"{[\",\"n\":[{\"m\":1}]}\r\n  \n{\"s\":\"b\"}").unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.row_count().unwrap(), 2);
    assert_eq!(t.rows(0, 2).unwrap(), [["a}\"{[", r#"[{"m":1}]"#], ["b", ""]]);
}
```

The first line's keys give the columns' order, read from its first
megabyte as bytes: a line longer than that, cut through a two-byte
character at any of the four alignments, still opens.

```rust
#[test]
fn a_json_first_line_over_a_megabyte_opens() {
    let dir = folder("bigline");
    let path = dir.join("big.json");
    for shift in 0..4 {
        let mut s = format!("{{\"z\":1,\"s\":\"{}", "x".repeat(shift));
        while s.len() < (1 << 20) + 10 {
            s.push('é');
        }
        s.push_str("\"}\n");
        std::fs::write(&path, &s).unwrap();
        let mut t = Table::open(&path).unwrap_or_else(|e| panic!("shift {shift}: {e}"));
        let names: Vec<_> = t.schema().fields().iter().map(|f| f.name().clone()).collect();
        assert_eq!(names, ["z", "s"], "shift {shift}");
        assert_eq!(cell(&mut t, 0, 0).as_deref(), Some("1"));
    }
}
```

Every sampled line's keys give the columns' order, in the order first
seen: the first line's as written, then each key no earlier line had,
as the lines bring them (here `q`, then `c` before `a` as the third line
writes them; Arrow's own order would be `a`, `c`), as an array's items'
do. A blank line brings nothing.

```rust
#[test]
fn json_lines_columns_are_in_the_order_first_seen() {
    let dir = folder("ndjsonorder");
    let path = dir.join("order.json");
    std::fs::write(&path, "{\"z\":1,\"m\":2}\n{\"q\":3,\"z\":4}\n\n{\"c\":{\"b\":5},\"a\":6}\n").unwrap();
    let t = Table::open(&path).unwrap();
    let names: Vec<_> = t.schema().fields().iter().map(|f| f.name().clone()).collect();
    assert_eq!(names, ["z", "m", "q", "c", "a"]);
}
```

## One array of objects

A JSON file whose top level is an array of objects opens as a table, one
row an item, pretty-printed or not (`table.md`, "One array of objects").
Its columns are every sampled item's keys in the order first seen (here
`extra`, which only the third item has, comes after the first item's
keys, and `team`, which the fourth lacks, keeps its place); a missing key
is a null; a nested value is its compact JSON (and a column of them is
text when Arrow's inference refuses its nesting, a list of strings and
objects); a column of mixed types is read as written; a number too large
for a float, or an integer too large for 64 bits, is shown as written
and doesn't stop the file opening.

```rust
fn unfit(dir: &Folder, name: &str, body: &str, key: Option<&str>) -> Unfit {
    let path = dir.join(name);
    std::fs::write(&path, body).unwrap();
    match Table::open_json(File::open(&path).unwrap(), key, &Stop::default()) {
        Ok(_) => panic!("{name} opened"),
        Err(unfit) => unfit,
    }
}

fn names(t: &Table) -> Vec<String> {
    t.schema().fields().iter().map(|f| f.name().clone()).collect()
}

#[test]
fn an_array_of_objects_opens_one_row_an_item() {
    let dir = folder("jsonarray");
    let path = dir.join("data.json");
    std::fs::write(
        &path,
        "\u{FEFF}\n[\n  {\"id\": 1, \"name\": \"Ben B.\", \"team\": \"Build\", \"remote\": true, \"score\": 91.1, \"mixed\": 1},\n  \
         {\"id\": 2, \"name\": \"Ada\",\n   \"team\": \"Run\", \"remote\": false, \"score\": 7, \"mixed\": \"two\"},\n  \
         {\"id\": 3, \"extra\": {\"a\": [1, 2.50, \"x\"]}, \"team\": \"Build\", \"mixed\": [3]},\n  \
         {\"name\": \"Cy, \\\"q\\\" ]}[\", \"id\": 4, \"score\": null}\n]\n",
    )
    .unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.format(), Format::Ndjson);
    assert_eq!(names(&t), ["id", "name", "team", "remote", "score", "mixed", "extra"]);
    let types: Vec<_> = t.schema().fields().iter().map(|f| f.data_type().clone()).collect();
    assert_eq!(types[..5], [DataType::Int64, DataType::Utf8, DataType::Utf8, DataType::Boolean, DataType::Float64]);
    assert_eq!(t.row_count().unwrap(), 4);
    assert_eq!(
        t.rows(0, 4).unwrap(),
        [
            ["1", "Ben B.", "Build", "true", "91.1", "1", ""],
            ["2", "Ada", "Run", "false", "7", "two", ""],
            ["3", "", "Build", "", "", "[3]", r#"{"a":[1,2.50,"x"]}"#],
            ["4", "Cy, \"q\" ]}[", "", "", "", "", ""],
        ]
    );
    assert_eq!(cell(&mut t, 3, 2), None, "a missing key is a null");
    let huge = dir.join("huge.json");
    std::fs::write(&huge, "[{\"a\": 1e400, \"b\": 123456789012345678901234567890, \"c\": 1},\n {\"a\": 2, \"b\": 3, \"c\": -1E-400}]").unwrap();
    let mut t = Table::open(&huge).unwrap();
    assert_eq!(names(&t), ["a", "b", "c"]);
    assert_eq!(t.rows(0, 9).unwrap(), [["1e400", "123456789012345678901234567890", "1"], ["2", "3", "-1E-400"]]);
    let mixed = dir.join("mixed.json");
    std::fs::write(&mixed, "[{\"id\": 1, \"tags\": [\"a\", {\"b\": 2}], \"o\": {\"x\": 1}}, {\"id\": 2, \"tags\": []}]").unwrap();
    let mut t = Table::open(&mixed).unwrap();
    let types: Vec<_> = t.schema().fields().iter().map(|f| f.data_type().clone()).collect();
    assert_eq!(types, [DataType::Int64, DataType::Utf8, DataType::Utf8], "a list Arrow can't infer: its nested columns are text");
    assert_eq!(t.rows(0, 9).unwrap(), [["1", r#"["a",{"b":2}]"#, r#"{"x":1}"#], ["2", "[]", ""]]);
}
```

A large array pages as newline-delimited JSON does: through the index, a
read far down is the right rows, the count is the items', and the table
is read whole, sorted and filtered like any other. Both compact items, a
line each, and pretty-printed ones are read; the rule table as an array
gives the rule table's rows.

```rust
fn rule_array(dir: &Folder, rows: usize, pretty: bool) -> PathBuf {
    let lines = dir.join("rule.ndjson");
    write_rule(Format::Ndjson, &lines, rows, None);
    let text = std::fs::read_to_string(&lines).unwrap();
    let items: Vec<String> = text
        .lines()
        .map(|l| if pretty { l.replace("{\"", "{\n    \"").replace(",\"", ",\n    \"").replace('}', "\n  }") } else { l.to_string() })
        .collect();
    let path = dir.join(if pretty { "pretty.json" } else { "compact.json" });
    std::fs::write(&path, format!("[\n  {}\n]\n", items.join(",\n  "))).unwrap();
    path
}

#[test]
fn a_large_array_pages_counts_and_sorts_as_any_table() {
    let dir = folder("jsonarray-large");
    let n = 30_000;
    for pretty in [false, true] {
        let path = rule_array(&dir, n, pretty);
        let mut t = Table::open(&path).unwrap();
        assert_eq!(names(&t), ["id", "name", "price", "day"]);
        for a in [0, 1023, 1024, 17_000, n - 3] {
            let rows = t.rows(a, a + 3).unwrap();
            assert_eq!(rows, [rule_row(a), rule_row(a + 1), rule_row(a + 2)], "pretty {pretty}, row {a}");
        }
        assert_eq!(t.row_count().unwrap(), n);
        assert!(t.rows(n, n + 1).unwrap().is_empty());
        let whole = t.whole_within(u64::MAX).unwrap();
        let order = whole.sorted(&[SortKey { column: 0, descending: true }], None).unwrap();
        assert_eq!(order[..2], [(n - 1) as u32, (n - 2) as u32]);
        assert_eq!(whole.filtered(&cmp(0, Op::Lt, "3")).unwrap(), [0, 1, 2]);
        assert_eq!(whole.filtered(&cmp(1, Op::Eq, "name 12345")).unwrap(), [12_345]);
    }
}
```

The empty array, and every other JSON that can't be a table, is `Unfit`:
what the file is, and the keys that can open where there are any. An
object whose keys hold arrays of objects offers them in its order, each
once; a key holding an array of numbers, an empty array or an object
isn't offered (an object with exactly one such key opens it instead:
`an_object_with_one_key_holding_rows_opens_that_list`). A key of an
object on one line over 4 MB opens when named; a short one-line
object that fails for another reason (bad JSON, a number too large)
keeps that error and offers nothing. Newline-delimited JSON that breaks on a later line keeps
the walk's error. `Table::open`'s error is the same message.

```rust
#[test]
fn json_that_cant_be_a_table_says_what_it_is_and_offers_a_way() {
    let dir = folder("jsonunfit");
    let says = |name: &str, body: &str| unfit(&dir, name, body, None).message;
    assert_eq!(says("empty.json", ""), "It is empty: there is no JSON value in it.");
    assert_eq!(says("blank.json", " \n\t\n"), "It is empty: there is no JSON value in it.");
    assert_eq!(says("none.json", "[ ]\n"), "It holds an empty array: there are no rows to show.");
    for (body, kinds) in [("[1, 2]", "numbers"), ("[\"a\"]", "strings"), ("[[1], [2]]", "arrays"), ("[true]", "booleans (true or false)"), ("[null]", "nulls")] {
        assert_eq!(says("values.json", body), format!("It holds an array of {kinds}, not of objects: a table needs an array with one object for each row."));
    }
    for (body, one) in [("\"text\"", "a string"), ("-4.5", "a number"), ("false", "a boolean (true or false)"), ("null", "null")] {
        assert_eq!(says("scalar.json", body), format!("It holds just {one}, not rows of data: a table needs an array of objects, or one object on each line."));
    }
    let object = unfit(
        &dir,
        "api.json",
        "{\n  \"count\": 2,\n  \"numbers\": [1, 2],\n  \"none\": [],\n  \"meta\": {\"rows\": [{\"x\": 1}]},\n  \
         \"results\": [ {\"id\": 1}, {\"id\": 2} ],\n  \"r\\u00e9sum\\u00e9\": [\n {\"a\": 1}],\n  \"results\": [{\"id\": 3}]\n}\n",
        None,
    );
    assert_eq!(object.keys, ["results", "résumé"]);
    assert_eq!(
        object.message,
        "It holds one JSON object, not rows of data. Its keys \u{201C}results\u{201D}, \u{201C}résumé\u{201D} hold arrays of objects, each of which can be a table."
    );
    let long = format!("{{\"data\": [{}{{\"id\": 0}}], \"next\": null}}\n", "{\"id\": 1, \"pad\": \"xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\"}, ".repeat(100_000));
    std::fs::write(dir.join("long.json"), &long).unwrap();
    for (name, body) in [("bad.json", "{\"data\": [{\"a\": 1}], \"x\": tru}\n"), ("range.json", "{\"data\": [{\"a\": 1}], \"n\": 1e400}\n")] {
        let short = unfit(&dir, name, body, None);
        let lines = Text::open(File::open(dir.join(name)).unwrap(), None).err().map(|e| e.0);
        assert!(short.keys.is_empty(), "{name}: {short:?}");
        assert_eq!(Some(short.message), lines, "{name}: a short line keeps the lines' own error");
    }
    let path = dir.join("long.json");
    let mut t = Table::open_json(File::open(&path).unwrap(), Some("data"), &Stop::default()).unwrap();
    assert_eq!(t.row_count().unwrap(), 100_001);
    let plain = unfit(&dir, "plain.json", "{\n \"a\": 1,\n \"b\": [1]\n}", None);
    assert!(plain.keys.is_empty());
    assert_eq!(plain.message, "It holds one JSON object, not rows of data: a table needs an array of objects, or one object on each line.");
    for (body, message) in [
        ("x", "It isn't valid JSON: its first character starts no JSON value (line 1)."),
        ("[\n{\"a\": 1},\n", "It can't be read as a table: the file ends inside its array (line 3)."),
        ("[{\"a\": 1}\n {\"a\": 2}]", "It can't be read as a table: a comma or the array's end was expected (line 2)."),
        ("[{\"a\": 1},\n 5]", "It can't be read as a table: an item of the array is a number, not an object (line 2)."),
        ("[{\"a\": 1}, ]", "It can't be read as a table: a comma ends the array (line 1)."),
        ("[{\"a\": 1}]\n[{\"a\": 2}]", "It can't be read as a table: more follows the array (line 2)."),
        ("[{\"a\": \"x\ny\"}]", "It can't be read as a table: a line break inside a string is not JSON (line 1)."),
        ("[{\"a\": 1},\n {\"a\": tru}]", "It isn't valid JSON: expected ident (line 2)."),
        ("[?]", "It isn't valid JSON: its array's first item starts no JSON value (line 1)."),
        ("{\n \"a\": [1,\n", "It isn't valid JSON: it ends inside its object (line 3)."),
        ("{\n \"a\": 1\n}\n{\n \"a\": 2\n}\n", "It isn't valid JSON: more follows the object that ends on line 3 (line 4)."),
        ("{\"a\": 1}\n{\"a\":\n 2}\n", "not newline-delimited JSON (line 2)"),
    ] {
        assert_eq!(says("bad.json", body), message, "{body:?}");
        let path = dir.join("bad.json");
        assert_eq!(Table::open(&path).err().map(|e| e.0).as_deref(), Some(message), "{body:?}");
    }
}
```

The best guess for a wrapped list: an object with exactly one key holding
an array of objects opens that array, and names the key (`inside`),
whether the object is over lines (other keys there, a list of numbers
among them, don't count), on one short line, or on one line over 4 MB.
A one-line object with no such key is still one row, and real
newline-delimited JSON whose lines each hold such a key is still one
row a line. Two such keys are offered, not guessed; a key the user
chose opens unnamed.

```rust
#[test]
fn an_object_with_one_key_holding_rows_opens_that_list() {
    let dir = folder("jsoninside");
    let opens = |name: &str, body: &str| {
        let path = dir.join(name);
        std::fs::write(&path, body).unwrap();
        let mut t = Table::open_json(File::open(&path).unwrap(), None, &Stop::default()).unwrap_or_else(|u| panic!("{name}: {u:?}"));
        let rows = t.row_count().unwrap();
        (t.inside().map(str::to_string), names(&t), rows)
    };
    let one = (Some("data".to_string()), vec!["a".to_string(), "b".to_string()], 2);
    assert_eq!(opens("lines.json", "{\n \"count\": 2,\n \"data\": [{\"a\": 1}, {\"b\": 2, \"a\": 3}],\n \"n\": [1]\n}\n"), one);
    assert_eq!(opens("line.json", "{\"count\": 2, \"data\": [{\"a\": 1}, {\"b\": 2, \"a\": 3}]}\n"), one);
    let long = format!("{{\"data\": [{}{{\"id\": 0}}], \"next\": null}}\n", "{\"id\": 1}, ".repeat(500_000));
    assert!(long.len() as u64 > SAMPLE_BYTES, "control: one line over {} bytes", SAMPLE_BYTES);
    assert_eq!(opens("long.json", &long), (Some("data".to_string()), vec!["id".to_string()], 500_001));
    assert_eq!(opens("row.json", "{\"a\": 1, \"b\": [1, 2]}\n"), (None, vec!["a".to_string(), "b".to_string()], 1));
    assert_eq!(opens("rows.json", "{\"data\": [{\"a\": 1}]}\n{\"data\": [{\"a\": 2}]}\n"), (None, vec!["data".to_string()], 2));
    let two = unfit(&dir, "two.json", "{\"x\": [{\"a\": 1}], \"y\": [{\"b\": 1}]}\n", None);
    assert_eq!(two.keys, ["x", "y"]);
    assert_eq!(
        two.message,
        "It holds one JSON object, not rows of data. Its keys \u{201C}x\u{201D}, \u{201C}y\u{201D} hold arrays of objects, each of which can be a table."
    );
    let path = dir.join("two.json");
    let t = Table::open_json(File::open(&path).unwrap(), Some("y"), &Stop::default()).unwrap();
    assert_eq!((t.inside(), names(&t)), (None, vec!["b".to_string()]));
}
```

The guess the browser opens a JSON file by (`looks_like_records`): `[`
then `{` as the first characters that aren't whitespace, after a byte
order mark, whatever follows (a bad item is the reader's to say). An
empty file, an empty array, an array of anything but objects first,
newline-delimited JSON, an object holding a list, a string, and a list
only past the first 64 KB are not lists of records.

```rust
#[test]
fn a_list_of_records_is_told_from_its_first_characters() {
    let dir = folder("jsonguess");
    let guess = |body: &str| {
        let path = dir.join("g.json");
        std::fs::write(&path, body).unwrap();
        looks_like_records(&File::open(&path).unwrap()).unwrap()
    };
    for body in ["[{\"a\": 1}]", "\u{FEFF}\n  [\n\t{", "[ {\"a\": tru", "[{"] {
        assert!(guess(body), "{body:?}");
    }
    let far = format!("{}[{{\"a\": 1}}]", " ".repeat(64 << 10));
    for body in ["", "  ", "[]", "[1, {\"a\": 1}]", "[[{\"a\": 1}]]", "{\"a\": 1}\n{\"a\": 2}\n", "{\"data\": [{\"a\": 1}]}", "\"[{\"", "x[{", far.as_str()] {
        assert!(!guess(body), "{:?}", &body[..body.len().min(20)]);
    }
}
```

The guess's scan for an object (`holds_one_list`): exactly one top-level
key holding an array of objects, on one line or over many, after a byte
order mark and whitespace, other keys (a list of numbers) aside. Two
such keys, none, newline-delimited JSON, an object the file ends
inside, an array, and an empty file are not.

```rust
#[test]
fn an_object_holding_one_list_is_told_by_its_scan() {
    let dir = folder("jsonholds");
    let holds = |body: &str| {
        let path = dir.join("h.json");
        std::fs::write(&path, body).unwrap();
        holds_one_list(&File::open(&path).unwrap(), &Stop::default())
    };
    for body in ["{\"data\": [{\"a\": 1}]}", "\u{FEFF} \n{\n \"n\": [1],\n \"data\": [\n  {\"a\": 1}\n ]\n}\n"] {
        assert!(holds(body), "{body:?}");
    }
    for body in ["{\"a\": [{\"x\": 1}], \"b\": [{\"y\": 2}]}", "{\"a\": 1}", "{\"d\": [{\"a\": 1}]}\n{\"d\": [{\"a\": 2}]}", "{\"d\": [{\"a\": 1}]", "[{\"a\": 1}]", ""] {
        assert!(!holds(body), "{body:?}");
    }
}
```

A closing bracket of the other kind than the one it closes is an error
at its line, in an array's first item, in a later one, and in an object
whose key's array is closed by a `]` where its `}` belongs (no key is
offered from it).

```rust
#[test]
fn a_closing_bracket_that_doesnt_match_is_an_error_at_its_line() {
    let dir = folder("jsonbrackets");
    for (body, message) in [
        ("[{\"a\": 1]]", "It can't be read as a table: a closing bracket doesn't match its opening one (line 1)."),
        ("[{\"a\": 1},\n {\"b\": [1}}]", "It can't be read as a table: a closing bracket doesn't match its opening one (line 2)."),
        ("{\n \"d\": [{\"x\": 1}]\n]\n", "It isn't valid JSON: a closing bracket doesn't match its opening one (line 3)."),
    ] {
        assert_eq!(unfit(&dir, "b.json", body, None).message, message, "{body:?}");
    }
}
```

A key offered opens: its array is the table, its walk ends at the
array's `]`, and whatever follows in the object is no part of it. A key
that no longer holds an array of objects says so.

```rust
#[test]
fn a_key_holding_an_array_of_objects_opens_as_the_table() {
    let dir = folder("jsonkey");
    let path = dir.join("api.json");
    let items: Vec<String> = (0..3000).map(|i| format!("    {{\"id\": {i}, \"tag\": \"t{}\"}}", i % 7)).collect();
    let body = format!(
        "{{\n  \"page\": 1,\n  \"data\": [\n{}\n  ],\n  \"more\": [{{\"id\": \"not this\"}}],\n  \"meta\": {{\"n\": 3000}}\n}}\n",
        items.join(",\n")
    );
    std::fs::write(&path, body).unwrap();
    let mut t = Table::open_json(File::open(&path).unwrap(), Some("data"), &Stop::default()).unwrap();
    assert_eq!(names(&t), ["id", "tag"]);
    assert_eq!(t.row_count().unwrap(), 3000);
    assert_eq!(t.rows(2998, 3005).unwrap(), [["2998", "t2"], ["2999", "t3"]]);
    let mut t = Table::open_json(File::open(&path).unwrap(), Some("more"), &Stop::default()).unwrap();
    assert_eq!(t.rows(0, 9).unwrap(), [["not this"]]);
    for key in ["page", "meta", "gone"] {
        assert_eq!(
            unfit(&dir, "api2.json", &std::fs::read_to_string(&path).unwrap(), Some(key)).message,
            format!("Its key \u{201C}{key}\u{201D} no longer holds an array of objects (has the file changed?)")
        );
    }
}
```

## Time zones

A timestamp in a named zone, which Arrow can't read without `chrono-tz`,
shows as the instant in UTC followed by the zone; so does one in a zone
that doesn't exist. A fixed offset shows as Arrow shows it. A value Arrow
can't display (a timestamp past the year 262,143) is `#error` for its cell
only, and the rest of the rows still come back.

```rust
#[test]
fn timestamps_in_a_named_zone_show_in_utc_with_the_zone() {
    use arrow_array::TimestampMillisecondArray;
    let dir = folder("zones");
    let day = 86_400_000;
    let columns: Vec<(&str, ArrayRef)> = vec![
        ("named", Arc::new(TimestampMillisecondArray::from(vec![Some(0), None]).with_timezone("America/New_York"))),
        ("bad", Arc::new(TimestampMillisecondArray::from(vec![day, 0]).with_timezone("Not/AZone"))),
        ("offset", Arc::new(TimestampMillisecondArray::from(vec![0, 0]).with_timezone("+05:00"))),
        ("huge", Arc::new(TimestampMillisecondArray::from(vec![i64::MAX, 0]))),
    ];
    let batch = RecordBatch::try_from_iter(columns).unwrap();
    for (format, ext) in [(Format::Parquet, "parquet"), (Format::Ipc, "arrow")] {
        let path = dir.join(format!("zones.{ext}"));
        write(format, &path, std::slice::from_ref(&batch), None);
        let mut t = Table::open(&path).unwrap();
        assert_eq!(
            t.rows(0, 2).unwrap(),
            [
                ["1970-01-01T00:00:00Z[America/New_York]", "1970-01-02T00:00:00Z[Not/AZone]", "1970-01-01T05:00:00+05:00", "#error"],
                ["", "1970-01-01T00:00:00Z[Not/AZone]", "1970-01-01T05:00:00+05:00", "1970-01-01T00:00:00"],
            ],
            "{ext}"
        );
        assert_eq!(cell(&mut t, 0, 0).as_deref(), Some("1970-01-01T00:00:00Z[America/New_York]"), "{ext}");
        assert_eq!(cell(&mut t, 1, 0), None, "{ext}");
        assert_eq!(cell(&mut t, 0, 3).as_deref(), Some("#error"), "{ext}");
    }
}
```

## The memory budget

A value longer than `MAX_CHARS` characters is cut there, with `…` after
it, in `rows` and in `cell`, and `cell` says it was cut. A value of
exactly `MAX_CHARS` is whole.

```rust
#[test]
fn long_values_are_cut_for_display_and_cell_says_so() {
    let dir = folder("cut");
    let path = dir.join("long.csv");
    let (long, exact) = ("é".repeat(MAX_CHARS + 5), "x".repeat(MAX_CHARS));
    std::fs::write(&path, format!("s,n\n{long},1\n{exact},2\n")).unwrap();
    let mut t = Table::open(&path).unwrap();
    let cut = format!("{}…", "é".repeat(MAX_CHARS));
    assert_eq!(t.rows(0, 2).unwrap(), [[cut.clone(), "1".to_string()], [exact.clone(), "2".to_string()]]);
    assert_eq!(t.cell(0, 0).unwrap(), Some(Cell { text: cut, cut: true }));
    assert_eq!(t.cell(1, 0).unwrap(), Some(Cell { text: exact, cut: false }));
}
```

A cut that would fall inside an accented letter, after its base and
before its combining accent, or inside a family emoji joined by
zero-width joiners, moves back to before the letter or the emoji.

```rust
#[test]
fn a_cut_does_not_split_an_accent_or_a_joined_emoji() {
    let dir = folder("grapheme");
    let path = dir.join("marks.csv");
    let x = |n: usize| "x".repeat(n);
    let accent = format!("{}e\u{301}\u{301}tail", x(MAX_CHARS - 1));
    let joined = format!("{}\u{1F468}\u{200D}\u{1F469}\u{200D}\u{1F467}", x(MAX_CHARS - 2));
    let before_joiner = format!("{}\u{1F468}\u{200D}\u{1F469}", x(MAX_CHARS - 1));
    std::fs::write(&path, format!("s\n{accent}\n{joined}\n{before_joiner}\n")).unwrap();
    let mut t = Table::open(&path).unwrap();
    let rows = t.rows(0, 3).unwrap();
    assert_eq!(rows[0][0], format!("{}…", x(MAX_CHARS - 1)));
    assert_eq!(rows[1][0], format!("{}…", x(MAX_CHARS - 2)));
    assert_eq!(rows[2][0], format!("{}…", x(MAX_CHARS - 1)));
    assert_eq!(t.cell(0, 0).unwrap(), Some(Cell { text: format!("{}…", x(MAX_CHARS - 1)), cut: true }));
}
```

A CSV or JSON row that would take more than the budget to read is an
error for that row: a read from before it stops before it, and the rows
after it read.

```rust
#[test]
fn a_text_row_over_the_budget_is_an_error_for_that_row_only() {
    let dir = folder("textbudget");
    for (ext, body) in [
        ("csv", format!("a\n1\n{}\n3\n", "x".repeat(BUDGET / 2 + 1))),
        ("json", format!("{{\"a\":1}}\n{{\"a\":\"{}\"}}\n{{\"a\":3}}\n", "x".repeat(BUDGET / 3 + 1))),
    ] {
        let path = dir.join(format!("long.{ext}"));
        std::fs::write(&path, body).unwrap();
        let mut t = Table::open(&path).unwrap();
        assert_eq!(t.row_count().unwrap(), 3, "{ext}");
        assert_eq!(t.rows(0, 3).unwrap(), [["1"]], "{ext}");
        let e = t.rows(1, 3).unwrap_err();
        assert!(e.0.starts_with("row 1 is too long to show"), "{ext}: {e}");
        assert_eq!(t.rows(2, 3).unwrap(), [["3"]], "{ext}");
        assert_eq!(cell(&mut t, 2, 0).as_deref(), Some("3"), "{ext}");
    }
}
```

The same holds for the file's last row with no line end after it: a row
over the budget by its number of fields alone (four million empty CSV
fields, a JSON list of four million zeros), which is the error for that
row, never an empty read as if the file ended before it.

```rust
#[test]
fn a_last_text_row_over_the_budget_is_an_error_not_dropped() {
    let dir = folder("lastrow");
    for (ext, body, row) in [
        ("csv", format!("a\n1\n2\n{}", ",".repeat(4_000_000)), 2),
        ("json", format!("{{\"a\":1}}\n{{\"a\":[{}0]}}", "0,".repeat(4_000_000)), 1),
    ] {
        let path = dir.join(format!("last.{ext}"));
        std::fs::write(&path, body).unwrap();
        let mut t = Table::open(&path).unwrap();
        assert_eq!(t.row_count().unwrap(), row + 1, "{ext}");
        assert_eq!(t.rows(0, 10).unwrap().len(), row, "{ext}");
        let message = format!("row {row} is too long to show");
        let e = t.rows(row, row + 1).unwrap_err();
        assert!(e.0.starts_with(&message), "{ext}: {e}");
        let e = t.cell(row, 0).unwrap_err();
        assert!(e.0.starts_with(&message), "{ext}: {e}");
        assert_eq!(t.row_count().unwrap(), row + 1, "{ext}");
    }
}
```

Opening samples whole rows from the first `SAMPLE_BYTES` only. Here the
second row would make the first column text, but it ends past
`SAMPLE_BYTES`, so the column is integers (and the word still shows). A
JSON first row, or a CSV header, longer than `SAMPLE_BYTES` can't be
sampled, and opening says so.

```rust
#[test]
fn the_sample_is_capped_in_bytes() {
    let dir = folder("sample");
    let pad = "p".repeat(3 << 20);
    let path = dir.join("pad.csv");
    std::fs::write(&path, format!("n,pad\n1,{pad}\nword,{pad}\n2,x\n")).unwrap();
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.schema().field(0).data_type(), &DataType::Int64);
    assert_eq!(cell(&mut t, 1, 0).as_deref(), Some("word"));
    let long = "x".repeat(SAMPLE_BYTES as usize);
    let path = dir.join("long.json");
    std::fs::write(&path, format!("{{\"a\":\"{long}\"}}\n")).unwrap();
    assert_eq!(Table::open(&path).err().unwrap().0, "the first row is longer than 4 MB, too long to find the columns in");
    let path = dir.join("long.csv");
    std::fs::write(&path, format!("{long}\n1\n")).unwrap();
    assert_eq!(Table::open(&path).err().unwrap().0, "the header is longer than 4 MB, too long to find the columns in");
}
```

Parquet and Arrow IPC files of 80 values of 1 MB each, compressed to a few
kilobytes: a read asked for all 80 gets fewer, and reading on from where
each read stops gets every row, in order. A Parquet row, or an Arrow
record batch, that alone passes the budget is an error. An Arrow file
whose compressed buffers claim a terabyte uncompressed is an error before
anything is decompressed.

```rust
fn megabyte_rows(n: usize) -> RecordBatch {
    let mb = "a".repeat(1 << 20);
    let values: Vec<String> = (0..n).map(|i| format!("{i:02}{mb}")).collect();
    RecordBatch::try_from_iter(vec![("s", Arc::new(StringArray::from(values)) as ArrayRef)]).unwrap()
}

fn compressed(format: Format, path: &Path, batches: &[RecordBatch]) {
    let file = File::create(path).unwrap();
    if format == Format::Parquet {
        let props = parquet::file::properties::WriterProperties::builder()
            .set_compression(parquet::basic::Compression::ZSTD(Default::default()))
            .set_dictionary_enabled(false)
            .build();
        let mut w = parquet::arrow::ArrowWriter::try_new(file, batches[0].schema(), Some(props)).unwrap();
        batches.iter().for_each(|b| w.write(b).unwrap());
        w.close().unwrap();
    } else {
        let options = arrow_ipc::writer::IpcWriteOptions::default().try_with_compression(Some(arrow_ipc::CompressionType::ZSTD)).unwrap();
        let mut w = arrow_ipc::writer::FileWriter::try_new_with_options(file, &batches[0].schema(), options).unwrap();
        batches.iter().for_each(|b| w.write(b).unwrap());
        w.finish().unwrap();
    }
}

fn read_on(t: &mut Table, n: usize) -> usize {
    let (mut a, mut reads) = (0, 0);
    while a < n {
        let rows = t.rows(a, n).unwrap();
        assert!(!rows.is_empty() && rows.len() < n, "rows({a}, {n}) gave {}", rows.len());
        for (k, row) in rows.iter().enumerate() {
            assert!(row[0].starts_with(&format!("{:02}a", a + k)) && row[0].ends_with('…'), "row {}", a + k);
        }
        a += rows.len();
        reads += 1;
    }
    reads
}

#[test]
fn binary_reads_stay_within_the_budget() {
    let dir = folder("binbudget");
    let all = megabyte_rows(80);
    let path = dir.join("big.parquet");
    compressed(Format::Parquet, &path, std::slice::from_ref(&all));
    assert!(std::fs::metadata(&path).unwrap().len() < 1 << 20);
    let mut t = Table::open(&path).unwrap();
    assert!(read_on(&mut t, 80) >= 2);
    assert!(t.rows(75, 80).unwrap()[0][0].starts_with("75a"));

    let path = dir.join("batches.arrow");
    let batches: Vec<_> = (0..10).map(|k| all.slice(k * 8, 8)).collect();
    compressed(Format::Ipc, &path, &batches);
    let mut t = Table::open(&path).unwrap();
    assert!(read_on(&mut t, 80) >= 2);

    let path = dir.join("one.arrow");
    compressed(Format::Ipc, &path, std::slice::from_ref(&all));
    let e = Table::open(&path).unwrap().rows(0, 1).unwrap_err();
    assert!(e.0.starts_with("row 0 is in an Arrow record batch that would take 80 MB"), "{e}");

    let mut bytes = std::fs::read(&path).unwrap();
    let frames: Vec<usize> = (8..bytes.len() - 4).filter(|&i| bytes[i..i + 4] == [0x28, 0xb5, 0x2f, 0xfd]).collect();
    assert!(!frames.is_empty());
    frames.iter().for_each(|&i| bytes[i - 8..i].copy_from_slice(&(1i64 << 40).to_le_bytes()));
    let path = dir.join("lie.arrow");
    std::fs::write(&path, bytes).unwrap();
    let e = Table::open(&path).unwrap().rows(0, 1).unwrap_err();
    assert!(e.0.contains("would take"), "{e}");

    let huge = RecordBatch::try_from_iter(vec![("s", Arc::new(StringArray::from(vec!["b".repeat(BUDGET + 1)])) as ArrayRef)]).unwrap();
    let path = dir.join("huge.parquet");
    compressed(Format::Parquet, &path, &[huge]);
    let e = Table::open(&path).unwrap().rows(0, 1).unwrap_err();
    assert!(e.0.starts_with("row 0 is too long to show"), "{e}");
}
```

Text written with a dictionary, by a writer that recorded no decoded size,
is what the footer can't bound: every row decodes to a whole dictionary
value, here two values of `len` bytes taken in turn, beside an `id`
column. The file is a few hundred bytes.

```rust
fn dictionary_parquet(path: &Path, len: usize, rows: usize) {
    use arrow_array::{types::Int32Type, DictionaryArray, Int32Array};
    let values: Vec<String> = (0..2).map(|k| format!("{k}{}", "a".repeat(len))).collect();
    let keys = Int32Array::from((0..rows).map(|i| (i % 2) as i32).collect::<Vec<_>>());
    let text = DictionaryArray::<Int32Type>::try_new(keys, Arc::new(StringArray::from(values))).unwrap();
    let ids = Int64Array::from((0..rows as i64).collect::<Vec<_>>());
    let batch = RecordBatch::try_from_iter(vec![("id", Arc::new(ids) as ArrayRef), ("s", Arc::new(text) as ArrayRef)]).unwrap();
    let props = parquet::file::properties::WriterProperties::builder()
        .set_compression(parquet::basic::Compression::ZSTD(Default::default()))
        .set_dictionary_page_size_limit(1 << 30)
        .set_statistics_enabled(parquet::file::properties::EnabledStatistics::None)
        .build();
    let options = parquet::arrow::arrow_writer::ArrowWriterOptions::new().with_properties(props).with_skip_arrow_metadata(true);
    let mut w = parquet::arrow::ArrowWriter::try_new_with_options(File::create(path).unwrap(), batch.schema(), options).unwrap();
    w.write(&batch).unwrap();
    let meta = w.close().unwrap();
    assert!(meta.row_groups()[0].columns()[1].unencoded_byte_array_data_bytes().is_none());
}

fn held(t: &Table) -> usize {
    t.window.as_ref().map_or(0, |w| w.batches.iter().map(RecordBatch::get_array_memory_size).sum())
}
```

With values of 1 MB, the footer's estimate says a block of rows fits,
and decoding stops at the budget well before the end of the block: a read
from further on starts at the row asked for. With values of 8 MB, what a
read holds stays within the budget, and every read is at least its first
row.

```rust
#[test]
fn parquet_dictionary_text_reads_from_the_row_asked_within_the_budget() {
    let dir = folder("pqdict");
    for (mb, rows, points) in [(1, 2048, vec![0, 1000, 1023, 1500, 2047, 1024]), (8, 1024, vec![0, 500, 1023])] {
        let path = dir.join(format!("dict{mb}.parquet"));
        dictionary_parquet(&path, mb << 20, rows);
        let mut shared = Table::open(&path).unwrap();
        for a in points {
            for t in [&mut Table::open(&path).unwrap(), &mut shared] {
                let got = t.rows(a, a + 50).unwrap();
                assert!(!got.is_empty(), "{mb} MB: rows({a}, {}) is empty", a + 50);
                for (k, row) in got.iter().enumerate() {
                    assert_eq!(row[0], (a + k).to_string(), "{mb} MB: row {}", a + k);
                    assert!(row[1].starts_with(&format!("{}a", (a + k) % 2)), "{mb} MB: row {}", a + k);
                }
                assert!(held(t) <= BUDGET, "{mb} MB: rows({a}, ..) holds {} MB", held(t) >> 20);
                assert_eq!(cell(t, a, 0), Some(a.to_string()), "{mb} MB");
            }
        }
    }
}
```

## The whole table

`held_whole` opens a file and reads it whole whatever the memory
available; `held_bytes` counts the bytes its arrays have in use
(`get_slice_memory_size`), a dictionary shared by several batches once,
not what the allocator gave them. Each format's estimate is at or above
what the table has in use once read, over the rule table (20,000 rows,
Parquet in row groups of 6,000), and within twice it (three times for
JSON, whose keys are in the file but not kept); a compressed Arrow file
is estimated at its decoded size. The CSV and JSON bound holds where a
sample's scaling fell far under: rows padded with nulls or of commas only
after 1,000 full rows, over 2, 10 and 100 columns; JSON objects with 1 of
50 keys after 1,000 with all 50; long records then short ones, and short
then long; bytes that aren't UTF-8; and JSON whose nested strings hold
raw control characters, which are written back escaped. The counts of
both are checked. `how_loose_the_text_estimate_is` measures how far over
the bound is, against what is in use and against the file's size, for
the cases `table.md` ("What the bound costs") lists, among them the rule
table as one JSON array, an item a line and pretty-printed with spaces
and with tabs (a tab counted as the one byte its escape adds).

```rust
fn held_bytes(batches: &[RecordBatch]) -> Result<u64> {
    let (mut bytes, mut seen) = (0u64, std::collections::HashSet::new());
    for batch in batches {
        for column in batch.columns() {
            let in_use = match column.as_any_dictionary_opt() {
                Some(d) => {
                    let values = d.values();
                    let first = seen.insert(Arc::as_ptr(values) as *const () as usize);
                    let shared = if first { values.to_data().get_slice_memory_size()? } else { 0 };
                    d.keys().to_data().get_slice_memory_size()? + shared
                }
                None => column.to_data().get_slice_memory_size()?,
            };
            bytes = bytes.saturating_add(in_use as u64);
        }
    }
    Ok(bytes)
}

fn held_whole(path: &Path) -> (Table, Whole) {
    let mut t = Table::open(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    let whole = t.whole_within(u64::MAX).unwrap_or_else(|e| panic!("{}: {e:?}", path.display()));
    (t, whole)
}

#[test]
fn the_estimate_is_near_what_the_whole_table_holds() {
    let dir = folder("estimate");
    let n = 20_000;
    for (format, ext) in ALL {
        let path = dir.join(format!("rule.{ext}"));
        write_rule(format, &path, n, Some(6_000));
        let (mut t, whole) = held_whole(&path);
        let estimate = t.estimate().unwrap().unwrap();
        let held = held_bytes(&whole.batches).unwrap();
        let ratio = estimate as f64 / held as f64;
        println!("{ext}: estimate {estimate}, held {held}, ratio {ratio:.3}");
        let most = if format == Format::Ndjson { 3.0 } else { 2.0 };
        assert!((1.0..most).contains(&ratio), "{ext}: {ratio}");
        assert_eq!(whole.row_count(), n, "{ext}");
        let rows = whole.rows(&[0, 12_345, (n - 1) as u32]).unwrap();
        assert_eq!(rows, [rule_row(0), rule_row(12_345), rule_row(n - 1)], "{ext}");
    }
}

#[test]
fn a_compressed_arrow_file_is_estimated_at_its_decoded_size() {
    let dir = folder("estimate-zstd");
    let path = dir.join("rule.arrow");
    let batches: Vec<_> = (0..20_000).step_by(8192).map(|from| rule_batch(from, (from + 8192).min(20_000))).collect();
    let options = arrow_ipc::writer::IpcWriteOptions::default().try_with_compression(Some(arrow_ipc::CompressionType::ZSTD)).unwrap();
    let mut w = arrow_ipc::writer::FileWriter::try_new_with_options(File::create(&path).unwrap(), &batches[0].schema(), options).unwrap();
    batches.iter().for_each(|b| w.write(b).unwrap());
    w.finish().unwrap();
    let (mut t, whole) = held_whole(&path);
    let (estimate, held) = (t.estimate().unwrap().unwrap(), held_bytes(&whole.batches).unwrap());
    assert!(std::fs::metadata(&path).unwrap().len() < held / 2, "control: the file is compressed");
    assert!(estimate >= held && (estimate as f64) < held as f64 * 1.5, "estimate {estimate}, held {held}");
}

fn estimate_and_held(path: &Path) -> (u64, u64) {
    let (mut t, whole) = held_whole(path);
    (t.estimate().unwrap().unwrap(), held_bytes(&whole.batches).unwrap())
}

fn csv_of(columns: usize, first: &str, then: &str, rows: usize) -> String {
    let header: Vec<String> = (0..columns).map(|c| format!("c{c}")).collect();
    std::iter::once(header.join(",") + "\n")
        .chain((0..SAMPLE).map(|_| format!("{first}\n")))
        .chain((0..rows).map(|_| format!("{then}\n")))
        .collect()
}

#[test]
fn the_text_estimate_is_never_under_what_is_held() {
    let dir = folder("estimate-bound");
    let mut cases: Vec<(String, String)> = Vec::new();
    for columns in [2, 10, 100] {
        let full = vec!["x".repeat(20); columns].join(",");
        cases.push((format!("padded {columns}"), csv_of(columns, &full, "1", 20_000)));
        cases.push((format!("commas {columns}"), csv_of(columns, &full, &",".repeat(columns - 1), 20_000)));
    }
    cases.push(("long, then short".into(), csv_of(2, &format!("1,{}", "x".repeat(1000)), "1,a", 50_000)));
    cases.push(("short, then long".into(), csv_of(2, "1,a", &format!("1,{}", "x".repeat(1000)), 5_000)));
    for (name, text) in &cases {
        let path = dir.join("bound.csv");
        std::fs::write(&path, text).unwrap();
        let (estimate, held) = estimate_and_held(&path);
        println!("{name}: estimate {estimate}, held {held}, ratio {:.2}", estimate as f64 / held as f64);
        assert!(estimate >= held, "{name}: estimate {estimate}, held {held}");
    }
    let keys: Vec<String> = (0..50).map(|k| format!("\"k{k}\": \"{}\"", "v".repeat(10))).collect();
    let json: String = (0..SAMPLE).map(|_| format!("{{{}}}\n", keys.join(", "))).chain((0..20_000).map(|i| format!("{{\"k0\": {i}}}\n"))).collect();
    let path = dir.join("missing.ndjson");
    std::fs::write(&path, json).unwrap();
    let (estimate, held) = estimate_and_held(&path);
    println!("JSON missing 49 of 50 keys: estimate {estimate}, held {held}");
    assert!(estimate >= held, "JSON missing keys: estimate {estimate}, held {held}");
    let control = "\u{1}".repeat(50);
    let json: String = (0..SAMPLE)
        .map(|i| format!("{{\"n\": {i}, \"o\": {{\"s\": \"plain\"}}}}\n"))
        .chain((0..20_000).map(|i| format!("{{\"n\": {i}, \"o\": {{\"s\": \"{control}\", \"t\": \"\t\"}}}}\n")))
        .collect();
    let path = dir.join("control.ndjson");
    std::fs::write(&path, json).unwrap();
    let (estimate, held) = estimate_and_held(&path);
    println!("JSON nested control characters: estimate {estimate}, held {held}");
    assert!(estimate >= held, "control characters: estimate {estimate}, held {held}");
    assert_eq!(scan(&File::open(&path).unwrap(), 0, &Stop::default()).unwrap().control, 20_000 * 51);
    let mut bad = b"n,word\n".to_vec();
    for i in 0..20_000 {
        bad.extend_from_slice(format!("{i},").as_bytes());
        bad.extend_from_slice(&[0xFF; 40]);
        bad.push(b'\n');
    }
    let path = dir.join("bad.csv");
    std::fs::write(&path, bad).unwrap();
    let (estimate, held) = estimate_and_held(&path);
    println!("bytes that aren't UTF-8: estimate {estimate}, held {held}");
    assert!(estimate >= held, "not UTF-8: estimate {estimate}, held {held}");
    assert_eq!(scan(&File::open(&path).unwrap(), 0, &Stop::default()).unwrap().not_utf8, 20_000 * 40);
}
```

A table is read whole only when its estimate times `HEADROOM` fits the
memory given (the pool's check, `reserve_within`, which every read and
sort makes); otherwise it is refused with the estimate and the figure,
and its notice names the file. The row cap is `u32::MAX`. The test hook's
value is read as bytes (test-hooks builds only; tested through
`hooked_memory`, so no test changes the process's environment), and the
system's own figure is some memory.

```rust
#[test]
fn a_table_is_read_whole_only_when_it_fits() {
    let pool = Pool::new();
    assert!(pool.reserve_within(100, 450, HEADROOM).is_ok());
    assert_eq!(pool.reserve_within(100, 449, HEADROOM).unwrap_err(), NotHeld::TooLarge { estimate: 100, available: 449 });
    assert!(pool.reserve_within(0, 0, HEADROOM).is_ok());
    let dir = folder("fits");
    let path = dir.join("small.csv");
    write(Format::Csv(b','), &path, &[small_batch()], None);
    let mut t = Table::open(&path).unwrap();
    let estimate = t.estimate().unwrap().unwrap();
    assert!(estimate > 0);
    let room = (estimate as f64 * HEADROOM) as u64;
    match t.whole_within(room - 1) {
        Err(refused @ NotHeld::TooLarge { .. }) => {
            assert_eq!(refused, NotHeld::TooLarge { estimate, available: room - 1 });
            assert_eq!(refused.message("small.csv"), "small.csv is too large to sort or filter in the memory available now.");
        }
        other => panic!("expected a refusal, got {:?}", other.map(|w| w.row_count())),
    }
    assert_eq!(t.whole_within(room + 1).unwrap().row_count(), 3);
    assert_eq!(t.rows(0, 3).unwrap().len(), 3, "the table still reads after a refusal");
    assert!(too_many_rows(u32::MAX as usize).is_ok());
    assert!(matches!(too_many_rows(u32::MAX as usize + 1), Err(NotHeld::Failed(_))));
}

#[cfg(feature = "test-hooks")]
#[test]
fn the_test_hook_sets_the_memory_available() {
    assert_eq!(hooked_memory(Some("7")), Some(7));
    assert_eq!(hooked_memory(Some(" 7\n")), Some(7));
    assert_eq!(hooked_memory(Some("seven")), None);
    assert_eq!(hooked_memory(None), None);
}

#[test]
fn the_memory_available_is_read() {
    let bytes = system_memory().unwrap();
    assert!(bytes > 16 << 20, "{bytes}");
}
```

On Linux, `MemAvailable` is read from `/proc/meminfo`, and lowered to a
cgroup's room: built here as folders of files, v1, v2 and both, a limit
on a parent, no limit, and a path the mount doesn't show.

```rust
#[cfg(target_os = "linux")]
#[test]
fn mem_available_is_read_from_meminfo() {
    assert_eq!(mem_available("MemTotal: 100 kB\nMemFree: 5 kB\nMemAvailable:    6951644 kB\n"), Some(6951644 * 1024));
    assert_eq!(mem_available("MemTotal: 100 kB\n"), None);
}

#[cfg(target_os = "linux")]
#[test]
fn a_cgroup_limit_lowers_the_memory_available() {
    let dir = folder("cgroup");
    let put = |path: &str, text: &str| {
        let path = dir.join(path);
        std::fs::create_dir_all(path.parent().unwrap()).unwrap();
        std::fs::write(path, text).unwrap();
    };
    // v1: the tightest of the cgroup and its parents, less what the
    // kernel can reclaim; no limit is a number near i64::MAX.
    put("v1/memory/memory.limit_in_bytes", "9223372036854771712\n");
    put("v1/memory/memory.usage_in_bytes", "5\n");
    put("v1/memory/a/memory.limit_in_bytes", "800\n");
    put("v1/memory/a/memory.usage_in_bytes", "700\n");
    put("v1/memory/a/b/memory.limit_in_bytes", "1000\n");
    put("v1/memory/a/b/memory.usage_in_bytes", "600\n");
    put("v1/memory/a/b/memory.stat", "inactive_file 7\ntotal_inactive_file 100\n");
    assert_eq!(cgroup_room("4:memory:/a/b\n0::/\n", &dir.join("v1")), Some(100));
    put("v1/memory/a/memory.limit_in_bytes", "9223372036854771712\n");
    assert_eq!(cgroup_room("4:memory:/a/b\n", &dir.join("v1")), Some(500));
    assert_eq!(cgroup_room("4:cpu:/a/b\n", &dir.join("v1")), None);
    // A path the mount doesn't show (a container's cgroup seen from
    // inside): its own root is read.
    put("v1/memory/memory.limit_in_bytes", "300\n");
    assert_eq!(cgroup_room("4:memory:/elsewhere/c\n", &dir.join("v1")), Some(295));
    // v2, on its own or beside v1 (hybrid, under unified/).
    put("v2/cgroup.controllers", "memory\n");
    put("v2/s/memory.max", "max\n");
    put("v2/s/memory.current", "50\n");
    assert_eq!(cgroup_room("0::/s\n", &dir.join("v2")), None);
    put("v2/s/memory.max", "2000\n");
    put("v2/s/memory.stat", "anon 10\ninactive_file 30\n");
    assert_eq!(cgroup_room("0::/s\n", &dir.join("v2")), Some(1980));
    put("hybrid/unified/s/memory.max", "400\n");
    put("hybrid/unified/s/memory.current", "100\n");
    assert_eq!(cgroup_room("0::/s\n", &dir.join("hybrid")), Some(300));
}
```

Sorts and filters over a typed table held in several batches (Arrow IPC
in three, Parquet in row groups of two), with empty cells in both a text
and a number column: each is a list of row numbers, a sort stable with
empty cells last in either direction, a filter in three-valued logic,
and a sort over a filter's rows.

```rust
fn people() -> Vec<RecordBatch> {
    let batch = |ids: Vec<i64>, names: Vec<Option<&str>>, scores: Vec<Option<f64>>| {
        let columns: Vec<(&str, ArrayRef)> = vec![
            ("id", Arc::new(Int64Array::from(ids))),
            ("name", Arc::new(StringArray::from(names))),
            ("score", Arc::new(Float64Array::from(scores))),
        ];
        RecordBatch::try_from_iter(columns).unwrap()
    };
    vec![
        batch(vec![0, 1, 2], vec![Some("cy"), None, Some("ann")], vec![Some(2.0), Some(1.0), None]),
        batch(vec![3, 4], vec![Some("bo"), Some("ann")], vec![Some(2.0), Some(0.5)]),
        batch(vec![5, 6], vec![None, Some("dee")], vec![Some(3.0), Some(2.0)]),
    ]
}

fn cmp(column: usize, op: Op, value: &str) -> Filter {
    Filter::Compare { column, op, value: value.to_string() }
}

#[test]
fn a_sort_is_row_numbers_stable_with_empty_cells_last() {
    let dir = folder("sort");
    let path = dir.join("people.arrow");
    write(Format::Ipc, &path, &people(), None);
    let (_, whole) = held_whole(&path);
    assert_eq!(whole.batches.len(), 3, "control: the table is held in several batches");
    let by = |keys: &[(usize, bool)]| {
        let keys: Vec<_> = keys.iter().map(|&(column, descending)| SortKey { column, descending }).collect();
        whole.sorted(&keys, None).unwrap()
    };
    assert_eq!(by(&[]), [0, 1, 2, 3, 4, 5, 6]);
    assert_eq!(by(&[(2, false)]), [4, 1, 0, 3, 6, 5, 2], "ties in row order, the empty score last");
    assert_eq!(by(&[(2, true)]), [5, 0, 3, 6, 1, 4, 2], "descending: ties still in row order, empty still last");
    assert_eq!(by(&[(1, false)]), [2, 4, 3, 0, 6, 1, 5]);
    assert_eq!(by(&[(1, true)]), [6, 0, 3, 2, 4, 1, 5]);
    assert_eq!(by(&[(2, false), (1, true)]), [4, 1, 6, 0, 3, 5, 2], "the second key orders the first's ties");
    let order = by(&[(1, false)]);
    assert_eq!(whole.rows(&order[..2]).unwrap(), [["2", "ann", ""], ["4", "ann", "0.5"]]);
    assert_eq!(whole.cell(6, 1).unwrap().map(|c| c.text).as_deref(), Some("dee"));
    assert_eq!(whole.cell(1, 1).unwrap(), None);
    assert!(whole.cell(7, 0).is_err() && whole.cell(0, 3).is_err() && whole.rows(&[7]).is_err());
    assert!(whole.sorted(&[SortKey { column: 3, descending: false }], None).is_err());
}

#[test]
fn a_filter_is_row_numbers_in_three_valued_logic() {
    let dir = folder("filter");
    let path = dir.join("people.parquet");
    write(Format::Parquet, &path, &people(), Some(2));
    let (_, whole) = held_whole(&path);
    let keep = |f: Filter| whole.filtered(&f).unwrap();
    assert_eq!(keep(cmp(2, Op::Eq, "2")), [0, 3, 6]);
    assert_eq!(keep(cmp(2, Op::NotEq, "2")), [1, 4, 5], "an empty score is neither equal nor not");
    assert_eq!(keep(cmp(2, Op::Lt, "2")), [1, 4]);
    assert_eq!(keep(cmp(2, Op::LtEq, "2")), [0, 1, 3, 4, 6]);
    assert_eq!(keep(cmp(2, Op::Gt, "2")), [5]);
    assert_eq!(keep(cmp(2, Op::GtEq, "2.0")), [0, 3, 5, 6]);
    assert_eq!(keep(cmp(1, Op::Eq, "ann")), [2, 4]);
    assert_eq!(keep(cmp(1, Op::Lt, "bz")), [2, 3, 4]);
    assert_eq!(keep(Filter::IsNull { column: 1 }), [1, 5]);
    assert_eq!(keep(Filter::Not(Box::new(Filter::IsNull { column: 2 }))), [0, 1, 3, 4, 5, 6]);
    assert_eq!(keep(Filter::Not(Box::new(cmp(2, Op::Lt, "2")))), [0, 3, 5, 6], "NOT of an empty cell's comparison is not true");
    let low = || Box::new(cmp(2, Op::Lt, "2"));
    let ann = || Box::new(cmp(1, Op::Eq, "ann"));
    assert_eq!(keep(Filter::And(low(), ann())), [4]);
    assert_eq!(keep(Filter::Or(low(), ann())), [1, 2, 4]);
    assert_eq!(keep(Filter::Not(Box::new(Filter::Or(low(), ann())))), [0, 3, 6], "NOT (unknown OR false) is not true");
    assert_eq!(keep(Filter::Not(Box::new(Filter::And(low(), ann())))), [0, 3, 5, 6], "NOT (true AND unknown) is not true; NOT (false AND unknown) is");
    let kept = keep(cmp(2, Op::GtEq, "1"));
    let sorted = whole.sorted(&[SortKey { column: 1, descending: false }], Some(&kept)).unwrap();
    assert_eq!(sorted, [3, 0, 6, 1, 5], "a sort over a filter's rows");
    assert!(whole.filtered(&cmp(2, Op::Lt, "two")).is_err(), "a value that isn't the column's type is an error");
    assert!(whole.filtered(&cmp(9, Op::Lt, "2")).is_err());
}
```

A Parquet file of 20,000 values of 500 bytes, written with statistics
off so that no decoded size is recorded: as a dictionary, the estimate
is at or above what is held (Decimal128 and Decimal256 dictionary columns
beside it); with statistics, too; as `DELTA_BYTE_ARRAY`, it can't be told
and the table is refused with its own message.

Parquet text written with a dictionary is held as a dictionary: a
million short values and one of 10 KB are estimated in megabytes, not in
the gigabytes their longest value times their count would be, and they
show, filter (NOT included) and sort as text. A chunk of 75 MB whose
dictionary fell back to plain pages is held as plain text and estimated
from its pages' headers.

A dictionary column in three row groups, whose dictionaries are not in
the values' order and hold empty cells, sorts as the same text held
plainly does, either way and over a filter's rows. A chunk that fell back
to plain pages is held as plain text. A dictionary page that is small
stored but decodes past the budget (Zstd) is not read, and the estimate
can't be told; the chunk's headers are read once and kept.

The page-header parser against inputs made to break it: a whole header
parses; field 2 sent as an `i64`, a lone stop byte, a header without its
stored size, a negative size, a size past an `i32`, a data page whose
count is in a dictionary page's sub-header, a data page without its own
header, the 14-byte input whose field id passes an `i16`, and a cut
header are each no header. Then 200,000 inputs, random or mutated from a
dictionary and a data page header (bytes changed, bits flipped, cut,
inserted), seeded so a failure repeats: none panics, and each that
parses has every field its kind requires. A Parquet chunk of over 4 MB,
zeroed, is "can't tell" at its first header, in well under 2 seconds.

The estimate's own decompression: a plain dictionary page compressed
each way Parquet allows (Snappy, GZIP, Brotli, Zstd, LZ4 raw, LZ4 in
Hadoop's framing and as a frame) decodes to itself, and to nothing when
its header claims one byte less; 100 MB of zeros compressed by GZIP,
Brotli, Zstd and LZ4 frames, claiming 1 MB, is refused (printing how
long); so are Snappy holding 64 MB and Snappy whose length field says
4 GB less a byte, a raw LZ4 block of 100 MB, LZ4 in Hadoop's framing
claiming 100 MB (its framing is not taken), and a Brotli stream that
marks a large window, which Brotli's own reader decodes.
`brotli_large_window_peak` (not run by default; release) measures the
peak resident memory of such a stream refused here and read by Brotli's
own reader stopped at 1 MB of output, each from a fresh peak. Real files written with each codec have their dictionary read and
estimated at or above what is in use. Chunks made by hand (8-byte index
pages; headers of 4 KB) are walked in at most one read per 64 KB, and a
page that runs past its chunk's end is "can't tell". A null key whose
value lies past its own dictionary, though inside the next one, sorts as
empty.

Filter values for the types beyond the ones the readers give CSV and
JSON: times, small decimals, half floats, durations and binary, each
parsed, a fixed-size binary only at its width; a list column refused;
and an unparsable value refused on a table with no rows.

```rust
#[test]
fn a_parquet_file_without_decoded_sizes_is_bounded_or_refused() {
    use arrow_array::{Decimal128Array, Decimal256Array};
    use parquet::basic::Encoding;
    use parquet::file::properties::{EnabledStatistics, WriterProperties};
    use parquet::schema::types::ColumnPath;
    let dir = folder("parquet-bound");
    let n = 20_000;
    let words: Vec<String> = (0..n).map(|i| format!("{:0500}", i % 7)).collect();
    let small = Decimal128Array::from_iter_values((0..n).map(|i| (i % 5) as i128)).with_precision_and_scale(20, 2).unwrap();
    let large = Decimal256Array::from_iter_values((0..n).map(|i| arrow_buffer::i256::from((i % 5) as i64)))
        .with_precision_and_scale(50, 2)
        .unwrap();
    let columns: Vec<(&str, ArrayRef)> =
        vec![("word", Arc::new(StringArray::from(words))), ("small", Arc::new(small)), ("large", Arc::new(large))];
    let batch = RecordBatch::try_from_iter(columns).unwrap();
    let path = dir.join("bound.parquet");
    let written = |props: WriterProperties| {
        let mut w = parquet::arrow::ArrowWriter::try_new(File::create(&path).unwrap(), batch.schema(), Some(props)).unwrap();
        w.write(&batch).unwrap();
        w.close().unwrap();
        let meta = ParquetRecordBatchReaderBuilder::try_new(File::open(&path).unwrap()).unwrap().metadata().clone();
        let word = meta.row_group(0).column(0).clone();
        (word.unencoded_byte_array_data_bytes(), word.encodings().collect::<Vec<_>>())
    };
    let quiet = || WriterProperties::builder().set_statistics_enabled(EnabledStatistics::None);
    let (recorded, encodings) = written(quiet().build());
    assert!(recorded.is_none() && encodings.contains(&Encoding::RLE_DICTIONARY), "control: {recorded:?} {encodings:?}");
    let (estimate, held) = estimate_and_held(&path);
    println!("dictionary, no decoded size: estimate {estimate}, held {held}");
    assert!(estimate >= held, "dictionary: estimate {estimate}, held {held}");
    let (recorded, _) = written(WriterProperties::builder().build());
    assert!(recorded.is_some(), "control");
    let (estimate, held) = estimate_and_held(&path);
    println!("dictionary, decoded size recorded: estimate {estimate}, held {held}");
    assert!(estimate >= held && estimate < 2 * held, "recorded: estimate {estimate}, held {held}");
    let delta = quiet().set_dictionary_enabled(false).set_column_encoding(ColumnPath::from("word"), Encoding::DELTA_BYTE_ARRAY);
    let (_, encodings) = written(delta.build());
    assert!(encodings.contains(&Encoding::DELTA_BYTE_ARRAY), "control: {encodings:?}");
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.estimate().unwrap(), None);
    let refused = t.whole_within(u64::MAX).err().unwrap();
    assert_eq!(refused, NotHeld::Unknown);
    assert_eq!(refused.message("bound.parquet"), "bound.parquet can't be sorted or filtered: Mako can't tell how much memory it would need.");
}

#[test]
fn how_loose_the_text_estimate_is() {
    let dir = folder("estimate-loose");
    let keys: Vec<String> = (0..30).map(|k| format!("\"key_number_{k:02}\": {}", k % 10)).collect();
    let key_heavy: String = (0..20_000).map(|_| format!("{{{}}}\n", keys.join(", "))).collect();
    let mut rule = Vec::new();
    arrow_json::LineDelimitedWriter::new(&mut rule).write_batches(&[&rule_batch(0, 20_000)]).unwrap();
    let digits = csv_of(10, "1,2,3,4,5,6,7,8,9,0", "1,2,3,4,5,6,7,8,9,0", 20_000);
    let ragged = csv_of(10, &vec!["x".repeat(8); 10].join(","), "1", 20_000)
        + &(0..20_000).map(|_| format!("{}\n", vec!["x".repeat(8); 10].join(","))).collect::<String>();
    let array = |indent: &str| -> Vec<u8> {
        let text = String::from_utf8(rule.clone()).unwrap();
        let items: Vec<String> = text
            .lines()
            .map(|l| l.replace("{\"", &format!("{{\n{indent}{indent}\"")).replace(",\"", &format!(",\n{indent}{indent}\"")).replace('}', &format!("\n{indent}}}")))
            .collect();
        format!("[\n{indent}{}\n]\n", items.join(&format!(",\n{indent}"))).into_bytes()
    };
    let compact = format!("[{}]", String::from_utf8(rule.clone()).unwrap().trim_end().replace('\n', ",\n")).into_bytes();
    let (spaces, tabs) = (array("  "), array("\t"));
    let cases: [(&str, &str, Vec<u8>, f64, f64); 7] = [
        ("JSON, many keys", "k.ndjson", key_heavy.into_bytes(), 4.5, 5.2),
        ("JSON, the rule table", "r.ndjson", rule, 1.6, 2.0),
        ("JSON array, the rule table, an item a line", "a.json", compact, 1.6, 2.0),
        ("JSON array, the rule table, indented 2 spaces", "s.json", spaces, 2.1, 2.6),
        ("JSON array, the rule table, indented with tabs", "t.json", tabs, 2.1, 2.6),
        ("CSV of digits", "d.csv", digits.into_bytes(), 1.0, 1.4),
        ("CSV, ragged", "g.csv", ragged.into_bytes(), 1.0, 1.2),
    ];
    for (name, file, bytes, least, most) in cases {
        let path = dir.join(file);
        std::fs::write(&path, &bytes).unwrap();
        let (estimate, held) = estimate_and_held(&path);
        let (over_held, over_file) = (estimate as f64 / held as f64, estimate as f64 / bytes.len() as f64);
        println!("{name}: estimate / held {over_held:.2}, estimate / file {over_file:.2}");
        assert!((least..most).contains(&over_held), "{name}: {over_held:.2}");
    }
}

fn write_parquet(path: &Path, batch: &RecordBatch, props: parquet::file::properties::WriterProperties) {
    let mut w = parquet::arrow::ArrowWriter::try_new(File::create(path).unwrap(), batch.schema(), Some(props)).unwrap();
    w.write(batch).unwrap();
    w.close().unwrap();
}

#[test]
fn parquet_dictionary_text_is_held_as_a_dictionary() {
    use parquet::file::properties::{EnabledStatistics, WriterProperties};
    let dir = folder("parquet-dictionary");
    let quiet = || WriterProperties::builder().set_statistics_enabled(EnabledStatistics::None);
    let n = 1_000_000;
    let mut words: Vec<String> = (0..n).map(|i| format!("w{}", i % 10)).collect();
    words[n / 2] = "x".repeat(10_000);
    let batch = RecordBatch::try_from_iter([("word", Arc::new(StringArray::from(words)) as ArrayRef)]).unwrap();
    let path = dir.join("one-long.parquet");
    write_parquet(&path, &batch, quiet().build());
    let (mut t, whole) = held_whole(&path);
    let (estimate, held) = (t.estimate().unwrap().unwrap(), held_bytes(&whole.batches).unwrap());
    println!("1M short values and one of 10 KB: file {}, estimate {estimate}, held {held}", std::fs::metadata(&path).unwrap().len());
    assert!(matches!(whole.batches[0].column(0).data_type(), DataType::Dictionary(..)), "control: held as a dictionary");
    assert!(matches!(whole.schema().field(0).data_type(), DataType::Dictionary(..)), "the schema says what is held");
    assert!(estimate >= held && estimate < 20 << 20, "estimate {estimate}, held {held}");
    assert_eq!(whole.rows(&[(n / 2) as u32]).unwrap()[0][0], "x".repeat(10_000), "shown as text");
    assert_eq!(whole.filtered(&cmp(0, Op::Eq, "w3")).unwrap().len(), n / 10);
    let not = whole.filtered(&Filter::Not(Box::new(cmp(0, Op::Lt, "w5")))).unwrap();
    assert_eq!(not.len(), n / 2 + 1, "w5 to w9, and the long x in place of a w0");
    let order = whole.sorted(&[SortKey { column: 0, descending: true }], None).unwrap();
    assert_eq!(order[0], (n / 2) as u32, "the x sorts last ascending, first descending");
    assert_eq!(whole.rows(&order[1..2]).unwrap(), [["w9"]]);

    let mut distinct: Vec<String> = (0..150_000).map(|i| format!("{i:0500}")).collect();
    distinct.push("tail".into());
    let batch = RecordBatch::try_from_iter([("word", Arc::new(StringArray::from(distinct)) as ArrayRef)]).unwrap();
    let path = dir.join("fallback.parquet");
    write_parquet(&path, &batch, quiet().set_max_row_group_row_count(Some(1_000_000)).build());
    let meta = ParquetRecordBatchReaderBuilder::try_new(File::open(&path).unwrap()).unwrap().metadata().clone();
    let chunk = meta.row_group(0).column(0).clone();
    assert!(chunk.uncompressed_size() > BUDGET as i64 && chunk.dictionary_page_offset().is_some(), "control: a dictionary chunk over the budget");
    let (_, whole) = held_whole(&path);
    assert_eq!(whole.batches[0].column(0).data_type(), &DataType::Utf8, "a chunk that fell back is read as plain text");
    let (estimate, held) = estimate_and_held(&path);
    println!("a dictionary that fell back to plain pages, chunk {} bytes: estimate {estimate}, held {held}", chunk.uncompressed_size());
    assert!(estimate >= held, "fallback: estimate {estimate}, held {held}");
}

#[test]
fn a_dictionary_sorts_by_its_values_across_row_groups() {
    use parquet::file::properties::WriterProperties;
    let dir = folder("dictionary-sort");
    let n = 9_000;
    let words: Vec<Option<String>> =
        (0..n).map(|i| if i % 11 == 0 { None } else { Some(format!("v{:02}", (i * 7 + i / 3000 * 5) % 13)) }).collect();
    let batch = RecordBatch::try_from_iter([("w", Arc::new(StringArray::from(words)) as ArrayRef)]).unwrap();
    let path = dir.join("groups.parquet");
    write_parquet(&path, &batch, WriterProperties::builder().set_max_row_group_row_count(Some(3_000)).build());
    let (_, whole) = held_whole(&path);
    let dictionaries: Vec<_> = whole.batches.iter().map(|b| b.column(0).as_any_dictionary().values().clone()).collect();
    assert!(dictionaries.len() >= 3 && !Arc::ptr_eq(&dictionaries[0], &dictionaries[2]), "control: a dictionary per row group");
    let first = dictionaries[0].as_string::<i32>();
    assert!(first.iter().zip(first.iter().skip(1)).any(|(a, b)| a > b), "control: a dictionary not in value order");
    let plain = Whole::new(batch.schema(), false, vec![batch.clone()]).unwrap();
    for descending in [false, true] {
        let keys = [SortKey { column: 0, descending }];
        assert_eq!(whole.sorted(&keys, None).unwrap(), plain.sorted(&keys, None).unwrap(), "descending {descending}");
        let kept: Vec<u32> = (0..n as u32).filter(|i| i % 3 != 0).collect();
        assert_eq!(whole.sorted(&keys, Some(&kept)).unwrap(), plain.sorted(&keys, Some(&kept)).unwrap(), "over a filter's rows");
    }
}

#[test]
fn a_dictionary_page_too_large_once_decompressed_is_not_read() {
    use parquet::basic::{Compression, ZstdLevel};
    use parquet::file::properties::{EnabledStatistics, WriterProperties};
    let dir = folder("dictionary-bomb");
    let words: Vec<String> = (0..700).map(|i| format!("{i:06}{}", "x".repeat(100_000))).collect();
    let batch = RecordBatch::try_from_iter([("w", Arc::new(StringArray::from(words)) as ArrayRef)]).unwrap();
    let path = dir.join("bomb.parquet");
    let props = WriterProperties::builder()
        .set_statistics_enabled(EnabledStatistics::None)
        .set_compression(Compression::ZSTD(ZstdLevel::default()))
        .set_dictionary_page_size_limit(usize::MAX)
        .build();
    write_parquet(&path, &batch, props);
    let meta = ParquetRecordBatchReaderBuilder::try_new(File::open(&path).unwrap()).unwrap().metadata().clone();
    let chunk = meta.row_group(0).column(0).clone();
    let stored = chunk.data_page_offset() - chunk.dictionary_page_offset().unwrap();
    let file = File::open(&path).unwrap();
    let size = file.metadata().unwrap().len();
    let (header, _) = ChunkBytes::new(&file, size).header(chunk.dictionary_page_offset().unwrap() as u64).unwrap().unwrap();
    assert!(stored < (BUDGET / 16) as i64 && header.decoded > BUDGET as u64, "control: {stored} stored, {} decoded", header.decoded);
    assert_eq!(header.kind, PAGE_DICTIONARY);
    let mut t = Table::open(&path).unwrap();
    assert_eq!(t.estimate().unwrap(), None);
    let mut t = Table::open(&path).unwrap();
    let _ = t.estimate().unwrap();
    let Source::Parquet(p) = &t.source else { panic!("control: a Parquet table") };
    assert_eq!(p.pages_read.borrow().len(), 1, "each chunk's pages are read once, and kept");
}

fn varint(mut v: u64, out: &mut Vec<u8>) {
    while v >= 0x80 {
        out.push((v as u8 & 0x7F) | 0x80);
        v >>= 7;
    }
    out.push(v as u8);
}

// A Thrift compact i32 field after the one `delta` before it.
fn int_field(delta: u8, v: i64, out: &mut Vec<u8>) {
    out.push(delta << 4 | 5);
    varint(((v << 1) ^ (v >> 63)) as u64, out);
}

// A dictionary page's header: type, decoded and stored sizes, then the
// dictionary page header (field 7) with its entries and encoding.
fn dictionary_header(decoded: i64, stored: i64) -> Vec<u8> {
    let mut out = Vec::new();
    int_field(1, PAGE_DICTIONARY, &mut out);
    int_field(1, decoded, &mut out);
    int_field(1, stored, &mut out);
    out.push(4 << 4 | 12);
    int_field(1, 10, &mut out);
    int_field(1, ENCODING_PLAIN, &mut out);
    out.extend([0, 0]);
    out
}

fn header_of(bytes: &[u8]) -> Option<PageHeader> {
    Thrift { bytes, at: 0 }.page_header()
}

#[test]
fn a_page_header_without_its_required_fields_is_no_header() {
    let good = dictionary_header(70 << 20, 100);
    let h = header_of(&good).expect("control: a whole header parses");
    assert_eq!((h.kind, h.decoded, h.stored, h.values), (PAGE_DICTIONARY, 70 << 20, 100, 10));
    let mut mistyped = good.clone();
    assert_eq!(mistyped[2], 0x15, "control: field 2 is an i32");
    mistyped[2] = 0x16;
    assert!(header_of(&mistyped).is_none(), "the decoded size given as an i64");
    assert!(header_of(&[0x00]).is_none(), "a lone stop byte");
    let mut no_stored = Vec::new();
    int_field(1, PAGE_DATA, &mut no_stored);
    int_field(1, 10, &mut no_stored);
    no_stored.push(0);
    assert!(header_of(&no_stored).is_none(), "no stored size");
    assert!(header_of(&dictionary_header(-1, 100)).is_none(), "a negative size");
    let mut no_data_header = Vec::new();
    int_field(1, PAGE_DATA, &mut no_data_header);
    int_field(1, 10, &mut no_data_header);
    int_field(1, 10, &mut no_data_header);
    no_data_header.push(0);
    assert!(header_of(&no_data_header).is_none(), "a data page without its count and encoding");
    let mut overflow = vec![0x05];
    varint(u64::MAX - 1, &mut overflow);
    overflow.extend([0x00, 0x15, 0x00]);
    assert_eq!(overflow.len(), 14, "control: the reviewer's input");
    assert!(header_of(&overflow).is_none(), "a field id past an i16");
    assert!(header_of(&[0x15]).is_none(), "a cut header");
}

#[test]
fn a_header_out_of_range_or_with_another_kind_of_own_header_is_no_header() {
    assert!(header_of(&dictionary_header(i64::from(i32::MAX) + 1, 100)).is_none(), "a size past an i32");
    assert!(header_of(&dictionary_header(i64::from(i32::MAX), 100)).is_some(), "control: an i32's most");
    let mut data_with_dictionary_header = dictionary_header(100, 100);
    data_with_dictionary_header[1] = 0;
    assert_eq!(header_of(&dictionary_header(100, 100)).map(|h| h.kind), Some(PAGE_DICTIONARY), "control");
    assert!(header_of(&data_with_dictionary_header).is_none(), "a data page whose count is in a dictionary page's header");
}

#[test]
fn a_dictionary_page_decompresses_to_its_header_size_or_not_at_all() {
    use parquet::basic::{BrotliLevel, Compression, GzipLevel, ZstdLevel};
    use std::io::Write;
    let plain: Vec<u8> = (0..20u32).flat_map(|i| {
        let word = format!("word {i}");
        [(word.len() as u32).to_le_bytes().to_vec(), word.into_bytes()].concat()
    }).collect();
    let gzip = |bytes: &[u8]| {
        let mut e = flate2::write::GzEncoder::new(Vec::new(), flate2::Compression::default());
        e.write_all(bytes).unwrap();
        e.finish().unwrap()
    };
    let brotli = |bytes: &[u8]| {
        let mut out = Vec::new();
        {
            let mut w = brotli::CompressorWriter::new(&mut out, 4096, 5, 22);
            w.write_all(bytes).unwrap();
        }
        out
    };
    let frame = |bytes: &[u8]| {
        let mut e = lz4_flex::frame::FrameEncoder::new(Vec::new());
        e.write_all(bytes).unwrap();
        e.finish().unwrap()
    };
    let zstd = |bytes: &[u8]| zstd::stream::encode_all(bytes, 1).unwrap();
    let block = lz4_flex::block::compress(&plain);
    let mut hadoop = (plain.len() as u32).to_be_bytes().to_vec();
    hadoop.extend((block.len() as u32).to_be_bytes());
    hadoop.extend(&block);
    let cases: Vec<(Compression, Vec<u8>)> = vec![
        (Compression::UNCOMPRESSED, plain.clone()),
        (Compression::SNAPPY, snap::raw::Encoder::new().compress_vec(&plain).unwrap()),
        (Compression::GZIP(GzipLevel::default()), gzip(&plain)),
        (Compression::BROTLI(BrotliLevel::default()), brotli(&plain)),
        (Compression::ZSTD(ZstdLevel::default()), zstd(&plain)),
        (Compression::LZ4_RAW, block.clone()),
        (Compression::LZ4, hadoop),
        (Compression::LZ4, frame(&plain)),
    ];
    for (codec, stored) in &cases {
        assert_eq!(decompressed(*codec, stored, plain.len()).as_deref(), Some(&plain[..]), "{codec:?}");
        assert!(decompressed(*codec, stored, plain.len() - 1).is_none(), "{codec:?}: claims one byte less");
    }
    let page = dictionary_values(&plain, 20).unwrap();
    assert_eq!((page.entries, page.longest), (20, 7));
    let zeros = vec![0u8; 100 << 20];
    for (codec, stored) in [
        (Compression::GZIP(GzipLevel::default()), gzip(&zeros)),
        (Compression::BROTLI(BrotliLevel::default()), brotli(&zeros)),
        (Compression::ZSTD(ZstdLevel::default()), zstd(&zeros)),
        (Compression::LZ4, frame(&zeros)),
    ] {
        assert!(stored.len() < 1 << 20, "control: {codec:?} holds 100 MB in {} bytes", stored.len());
        let started = std::time::Instant::now();
        assert!(decompressed(codec, &stored, 1 << 20).is_none(), "{codec:?}: a bomb claiming 1 MB");
        println!("{codec:?} bomb refused in {:?}", started.elapsed());
    }
    let snappy = snap::raw::Encoder::new().compress_vec(&zeros[..64 << 20]).unwrap();
    assert!(decompressed(Compression::SNAPPY, &snappy, 1 << 20).is_none(), "Snappy holding 64 MB, claiming 1 MB");
    let mut huge = Vec::new();
    varint(u64::from(u32::MAX), &mut huge);
    huge.extend([0u8; 16]);
    assert!(decompressed(Compression::SNAPPY, &huge, 1 << 20).is_none(), "Snappy's length field 4 GB - 1");
    let block = lz4_flex::block::compress(&zeros);
    assert!(decompressed(Compression::LZ4_RAW, &block, 1 << 20).is_none(), "a raw LZ4 block of 100 MB");
    let mut hadoop = (100u32 << 20).to_be_bytes().to_vec();
    hadoop.extend((block.len() as u32).to_be_bytes());
    hadoop.extend(&block);
    assert!(hadoop_blocks(&hadoop, 1 << 20).is_empty(), "Hadoop's framing claiming 100 MB is not taken");
    assert!(decompressed(Compression::LZ4, &hadoop, 1 << 20).is_none(), "LZ4 in Hadoop's framing claiming 100 MB");
    let large = brotli_large_window(&zeros[..1 << 20]);
    assert_eq!(large[0] & 0x7F, 0x11, "control: a large-window stream");
    let mut whole = Vec::new();
    brotli::Decompressor::new(&large[..], 4096).read_to_end(&mut whole).unwrap();
    assert_eq!(whole.len(), 1 << 20, "control: Brotli's own reader takes it");
    assert!(decompressed(Compression::BROTLI(BrotliLevel::default()), &large, 1 << 20).is_none(), "a large-window Brotli stream");
}

fn brotli_large_window(bytes: &[u8]) -> Vec<u8> {
    let params = brotli::enc::BrotliEncoderParams { large_window: true, lgwin: 30, quality: 9, ..Default::default() };
    let mut out = Vec::new();
    brotli::BrotliCompress(&mut &bytes[..], &mut out, &params).unwrap();
    out
}

#[test]
#[ignore]
fn brotli_large_window_peak() {
    use parquet::basic::{BrotliLevel, Compression};
    let stream = brotli_large_window(&vec![0u8; 1 << 30]);
    // Writing 5 to clear_refs starts the peak afresh from what is resident
    // now, so the gigabyte the stream was made from doesn't count.
    let fresh = || std::fs::write("/proc/self/clear_refs", "5").unwrap();
    fresh();
    let base = resident_peak();
    assert!(decompressed(Compression::BROTLI(BrotliLevel::default()), &stream, 1 << 20).is_none());
    let refused = resident_peak() - base;
    fresh();
    let base = resident_peak();
    let mut reader = brotli::Decompressor::new(&stream[..], 4096);
    let mut out = Vec::new();
    let _ = (&mut reader).take((1 << 20) + 1).read_to_end(&mut out);
    let taken = resident_peak() - base;
    println!("brotli large window, a {}-byte stream: refused with {} KB more resident at peak; Brotli's own reader, stopped at 1 MB of output, {} MB", stream.len(), refused >> 10, taken >> 20);
}

#[test]
fn every_codec_s_dictionary_is_read_for_the_estimate() {
    use parquet::basic::{BrotliLevel, Compression, GzipLevel, ZstdLevel};
    use parquet::file::properties::{EnabledStatistics, WriterProperties};
    let dir = folder("codecs");
    let words: Vec<String> = (0..20_000).map(|i| format!("{:0200}", i % 50)).collect();
    let batch = RecordBatch::try_from_iter([("w", Arc::new(StringArray::from(words)) as ArrayRef)]).unwrap();
    for codec in [
        Compression::UNCOMPRESSED,
        Compression::SNAPPY,
        Compression::GZIP(GzipLevel::default()),
        Compression::BROTLI(BrotliLevel::default()),
        Compression::ZSTD(ZstdLevel::default()),
        Compression::LZ4,
        Compression::LZ4_RAW,
    ] {
        let path = dir.join("codec.parquet");
        let props = WriterProperties::builder().set_statistics_enabled(EnabledStatistics::None).set_compression(codec).build();
        write_parquet(&path, &batch, props);
        let (mut t, whole) = held_whole(&path);
        let estimate = t.estimate().unwrap();
        let held = held_bytes(&whole.batches).unwrap();
        assert!(matches!(whole.batches[0].column(0).data_type(), DataType::Dictionary(..)), "{codec:?}: held as a dictionary");
        assert!(estimate.is_some_and(|e| e >= held), "{codec:?}: estimate {estimate:?}, held {held}");
    }
}

fn crafted_chunk(page: &[u8], tail: &[u8]) -> (Folder, PathBuf, u64) {
    use parquet::file::properties::{EnabledStatistics, WriterProperties};
    use std::io::Write;
    let dir = folder("crafted");
    let n = 3_000_000;
    let batch = RecordBatch::try_from_iter([("n", Arc::new(Int64Array::from_iter_values((0..n).map(|i| i * 7_919))) as ArrayRef)]).unwrap();
    let path = dir.join("crafted.parquet");
    write_parquet(&path, &batch, WriterProperties::builder().set_statistics_enabled(EnabledStatistics::None).set_dictionary_enabled(false).build());
    let meta = ParquetRecordBatchReaderBuilder::try_new(File::open(&path).unwrap()).unwrap().metadata().clone();
    let (start, length) = meta.row_group(0).column(0).byte_range();
    let mut bytes: Vec<u8> = page.iter().copied().cycle().take(length as usize - tail.len()).collect();
    bytes.extend(tail);
    let mut f = std::fs::OpenOptions::new().write(true).open(&path).unwrap();
    f.seek(SeekFrom::Start(start)).unwrap();
    f.write_all(&bytes).unwrap();
    (dir, path, length)
}

fn walk_crafted(path: &Path) -> (bool, u64, std::time::Duration) {
    let t = Table::open(path).unwrap();
    let Source::Parquet(p) = &t.source else { panic!("control: Parquet") };
    let column = p.meta.metadata().row_group(0).column(0).clone();
    let started = std::time::Instant::now();
    let (found, reads) = p.walk_pages(&column).unwrap();
    (found.is_some(), reads, started.elapsed())
}

#[test]
fn a_crafted_chunk_walks_in_reads_of_its_bytes_over_64_kb() {
    let mut index = Vec::new();
    int_field(1, PAGE_INDEX, &mut index);
    int_field(1, 0, &mut index);
    int_field(1, 1, &mut index);
    index.push(0);
    index.push(0xAA);
    assert_eq!(index.len(), 8, "control: an 8-byte index page");
    let mut long = Vec::new();
    int_field(1, PAGE_INDEX, &mut long);
    int_field(1, 0, &mut long);
    int_field(1, 0, &mut long);
    long.push(4 << 4 | 8);
    varint(4_100, &mut long);
    long.extend(std::iter::repeat_n(b'x', 4_100));
    long.push(0);
    println!("a {}-byte header", long.len());
    for (name, page) in [("8-byte index pages", index), ("headers of 4 KB", long)] {
        let (_dir, path, length) = crafted_chunk(&page, &[]);
        let (walked, reads, took) = walk_crafted(&path);
        println!("{name}: {length} bytes, {reads} reads, {took:?}, {:.1} s/GB", took.as_secs_f64() * 1e9 / length as f64);
        assert!(reads <= length / (64 << 10) + 2, "{name}: {reads} reads for {length} bytes");
        let _ = walked;
    }
    let mut past = Vec::new();
    int_field(1, PAGE_INDEX, &mut past);
    int_field(1, 0, &mut past);
    int_field(1, 1_000, &mut past);
    past.push(0);
    let (_dir, path, _) = crafted_chunk(&[0x15, 0x02, 0x15, 0x00, 0x15, 0x02, 0x00, 0xAA], &past);
    let (walked, _, _) = walk_crafted(&path);
    assert!(!walked, "a page that runs past the chunk's end");
}

#[test]
fn a_null_key_past_its_own_dictionary_is_empty() {
    use arrow_array::types::Int32Type;
    use arrow_array::{DictionaryArray, Int32Array};
    let small = Arc::new(StringArray::from(vec!["b", "a"])) as ArrayRef;
    let large = Arc::new(StringArray::from((0..10).map(|i| format!("c{i}")).collect::<Vec<_>>())) as ArrayRef;
    let keys = Int32Array::new(vec![0, 5].into(), Some(vec![true, false].into()));
    // SAFETY: the one key out of range is in a null slot, as Arrow allows.
    let first = unsafe { DictionaryArray::<Int32Type>::new_unchecked(keys, small) };
    let second = DictionaryArray::<Int32Type>::try_new(Int32Array::from(vec![1, 0]), large).unwrap();
    let ranks = ranked(&[Arc::new(first), Arc::new(second)]).unwrap();
    let ranks = ranks.as_primitive::<arrow_array::types::UInt32Type>();
    assert_eq!(ranks.iter().collect::<Vec<_>>(), [Some(1), None, Some(3), Some(2)]);
}

#[test]
fn page_headers_from_mutated_bytes_never_panic_and_always_have_their_fields() {
    let mut seed = 0x9E37_79B9_7F4A_7C15u64;
    let mut next = move || {
        seed ^= seed << 13;
        seed ^= seed >> 7;
        seed ^= seed << 17;
        seed
    };
    let mut data = Vec::new();
    int_field(1, PAGE_DATA, &mut data);
    int_field(1, 4096, &mut data);
    int_field(1, 1024, &mut data);
    data.push(2 << 4 | 12);
    int_field(1, 1000, &mut data);
    int_field(1, ENCODING_RLE_DICTIONARY, &mut data);
    data.extend([0, 0]);
    let seeds = [dictionary_header(1 << 20, 4000), data];
    let mut parsed = 0;
    for i in 0..200_000 {
        let mut bytes = if i % 4 == 0 {
            (0..next() % 40).map(|_| next() as u8).collect()
        } else {
            seeds[i % 2].clone()
        };
        for _ in 0..1 + next() % 4 {
            if bytes.is_empty() {
                break;
            }
            let at = (next() % bytes.len() as u64) as usize;
            match next() % 4 {
                0 => bytes[at] = next() as u8,
                1 => bytes[at] ^= 1 << (next() % 8),
                2 => bytes.truncate(at),
                _ => bytes.insert(at, next() as u8),
            }
        }
        if let Some(h) = header_of(&bytes) {
            parsed += 1;
            assert_eq!(h.seen & SEEN_REQUIRED, SEEN_REQUIRED, "{bytes:?}");
            if matches!(h.kind, PAGE_DATA | PAGE_DATA_V2 | PAGE_DICTIONARY) {
                assert_eq!(h.seen & (SEEN_VALUES | SEEN_ENCODING), SEEN_VALUES | SEEN_ENCODING, "{bytes:?}");
            }
        }
    }
    assert!(parsed > 1000, "control: some mutated headers still parse ({parsed})");
}

#[test]
fn a_zeroed_chunk_is_found_out_at_its_first_header() {
    use parquet::file::properties::{EnabledStatistics, WriterProperties};
    use std::io::Write;
    let dir = folder("zeroed");
    let words: Vec<String> = (0..20_000).map(|i| format!("{i:0400}")).collect();
    let batch = RecordBatch::try_from_iter([("w", Arc::new(StringArray::from(words)) as ArrayRef)]).unwrap();
    let path = dir.join("zeroed.parquet");
    write_parquet(&path, &batch, WriterProperties::builder().set_statistics_enabled(EnabledStatistics::None).build());
    let meta = ParquetRecordBatchReaderBuilder::try_new(File::open(&path).unwrap()).unwrap().metadata().clone();
    let (start, length) = meta.row_group(0).column(0).byte_range();
    assert!(length > 4 << 20, "control: a chunk of {length} bytes");
    let mut f = std::fs::OpenOptions::new().write(true).open(&path).unwrap();
    f.seek(SeekFrom::Start(start)).unwrap();
    f.write_all(&vec![0u8; length as usize]).unwrap();
    drop(f);
    let started = std::time::Instant::now();
    assert_eq!(Table::open(&path).unwrap().estimate().unwrap(), None);
    assert!(started.elapsed() < std::time::Duration::from_secs(2), "{:?}", started.elapsed());
}

#[test]
fn filter_values_are_parsed_for_each_type_or_refused() {
    use arrow_array::{
        BinaryArray, Decimal32Array, Decimal64Array, DurationMillisecondArray, FixedSizeBinaryArray, Float32Array, ListArray,
        Time32SecondArray, Time64NanosecondArray,
    };
    let half = arrow_cast::cast(&Float32Array::from(vec![0.5, 1.5, 2.5]), &DataType::Float16).unwrap();
    let list = ListArray::from_iter_primitive::<arrow_array::types::Int32Type, _, _>(vec![Some(vec![Some(1)]); 3]);
    let columns: Vec<(&str, ArrayRef)> = vec![
        ("t32", Arc::new(Time32SecondArray::from(vec![3600, 7200, 10800]))),
        ("t64", Arc::new(Time64NanosecondArray::from(vec![1, 2_000_000_000, 3_000_000_000]))),
        ("d32", Arc::new(Decimal32Array::from(vec![150, 250, 350]).with_precision_and_scale(5, 2).unwrap())),
        ("d64", Arc::new(Decimal64Array::from(vec![150, 250, 350]).with_precision_and_scale(12, 2).unwrap())),
        ("half", half),
        ("span", Arc::new(DurationMillisecondArray::from(vec![10, 20, 30]))),
        ("bin", Arc::new(BinaryArray::from(vec![&b"ab"[..], b"cd", b"ef"]))),
        ("fixed", Arc::new(FixedSizeBinaryArray::try_from_iter(vec![b"ab", b"cd", b"ef"].into_iter()).unwrap())),
        ("list", Arc::new(list)),
    ];
    let batch = RecordBatch::try_from_iter(columns).unwrap();
    let whole = Whole::new(batch.schema(), false, vec![batch]).unwrap();
    let keep = |column: usize, op: Op, value: &str| whole.filtered(&cmp(column, op, value));
    assert_eq!(keep(0, Op::Gt, "01:30:00").unwrap(), [1, 2]);
    assert_eq!(keep(1, Op::Lt, "00:00:02.5").unwrap(), [0, 1]);
    assert_eq!(keep(2, Op::Eq, "2.5").unwrap(), [1]);
    assert_eq!(keep(3, Op::GtEq, "2.50").unwrap(), [1, 2]);
    assert_eq!(keep(4, Op::Lt, "2").unwrap(), [0, 1]);
    assert_eq!(keep(5, Op::Eq, "20").unwrap(), [1]);
    assert_eq!(keep(6, Op::Gt, "b").unwrap(), [1, 2]);
    assert_eq!(keep(7, Op::Eq, "cd").unwrap(), [1]);
    assert!(keep(7, Op::Eq, "cde").is_err(), "a value of another width");
    let refused = keep(8, Op::Eq, "1").unwrap_err();
    assert!(refused.0.starts_with("list, a column of List("), "{refused}");
    assert!(refused.0.ends_with("can't be compared with a value"), "{refused}");
    let empty = Whole::new(Arc::new(Schema::new(vec![Field::new("n", DataType::Int64, true)])), true, Vec::new()).unwrap();
    assert!(empty.filtered(&cmp(0, Op::Lt, "five")).is_err(), "an unparsable value is an error on an empty table too");
    assert_eq!(empty.filtered(&cmp(0, Op::Lt, "5")).unwrap(), Vec::<u32>::new());
}
```

A CSV's columns, held as text, compare and sort as the types the grid
shows them as: the first `SAMPLE` rows make the types (an integer, a
date, a boolean, a timestamp, text), and the rows after hold values that
don't parse as them, which are empty. The text is still shown as the file
has it. JSON's are the same.

```rust
#[test]
fn text_held_columns_compare_as_the_type_the_grid_shows() {
    let dir = folder("parsed");
    let path = dir.join("held.csv");
    let mut text = String::from("num,day,flag,at,word\n");
    for i in 0..SAMPLE {
        let n = SAMPLE - i;
        let flag = if i % 2 == 0 { "TRUE" } else { "false" };
        text += &format!("{n},2024-01-{:02},{flag},2024-01-31T{:02}:00:00,w{n}\n", 1 + i % 28, i % 24);
    }
    text += "x,someday,maybe,noon,w\n,,,,\n2.5,2024-13-01,1,2024-01-31T25:00:00,w\n";
    std::fs::write(&path, text).unwrap();
    let (t, whole) = held_whole(&path);
    let types: Vec<_> = t.schema().fields().iter().map(|f| f.data_type().clone()).collect();
    assert_eq!(
        types,
        [DataType::Int64, DataType::Date32, DataType::Boolean, DataType::Timestamp(TimeUnit::Second, None), DataType::Utf8],
        "control: the types the grid shows"
    );
    let (x, empty, odd) = (SAMPLE as u32, SAMPLE as u32 + 1, SAMPLE as u32 + 2);
    let last = SAMPLE as u32 - 1;
    assert_eq!(whole.filtered(&cmp(0, Op::Lt, "5")).unwrap(), [last - 3, last - 2, last - 1, last], "as numbers, not text");
    let words = whole.filtered(&cmp(4, Op::Lt, "w2")).unwrap().len();
    assert_eq!(words, 1 + 10 + 100 + 1 + 2, "text stays text: w1, w10 to w19, w100 to w199, w1000, and w twice");
    for column in 0..4 {
        assert_eq!(whole.filtered(&Filter::IsNull { column }).unwrap(), [x, empty, odd], "column {column}: what doesn't parse is empty");
    }
    assert_eq!(whole.filtered(&cmp(1, Op::GtEq, "2024-01-28")).unwrap().len(), 1 + (SAMPLE - 28) / 28);
    let trues = whole.filtered(&cmp(2, Op::Eq, "true")).unwrap();
    assert_eq!((trues.len(), trues[0], trues[1]), (SAMPLE / 2, 0, 2), "TRUE is true");
    assert_eq!(whole.filtered(&cmp(3, Op::Gt, "2024-01-31T22:30:00")).unwrap().len(), SAMPLE / 24);
    let order = whole.sorted(&[SortKey { column: 0, descending: false }], None).unwrap();
    assert_eq!(order[..2], [last, last - 1]);
    assert_eq!(order[SAMPLE..], [x, empty, odd], "what doesn't parse sorts with the empty cells, last");
    assert_eq!(whole.rows(&[odd]).unwrap(), [["2.5", "2024-13-01", "1", "2024-01-31T25:00:00", "w"]], "shown as the file has it");
    assert!(whole.filtered(&cmp(0, Op::Lt, "five")).is_err());
}

#[test]
fn json_held_as_text_compares_as_its_types_too() {
    let dir = folder("parsed-json");
    let path = dir.join("held.ndjson");
    let n = SAMPLE + 20;
    let text: String = (0..n).map(|i| format!("{{\"n\": {}, \"ok\": {}}}\n", n - i, i % 2 == 0)).collect::<String>() + "{\"n\": \"x\", \"ok\": null}\n";
    std::fs::write(&path, text).unwrap();
    let (t, whole) = held_whole(&path);
    assert_eq!(t.schema().field(0).data_type(), &DataType::Int64, "control");
    let n = n as u32;
    assert_eq!(whole.filtered(&cmp(0, Op::Lt, "3")).unwrap(), [n - 2, n - 1]);
    assert_eq!(whole.filtered(&cmp(1, Op::Eq, "false")).unwrap().len(), SAMPLE / 2 + 10);
    assert_eq!(whole.filtered(&Filter::IsNull { column: 0 }).unwrap(), [n]);
}
```

## Peak memory over the estimate

Not a pass or fail check, and not run by default: the process's peak
resident memory, above where it started, over the estimate, for a whole
read, a sort by a text column, a filter on it and a sort of the filter's
rows. `peak_fixtures` writes the files into `MAKO_PEAK_DIR` (the rule
table as each format, and as one pretty-printed JSON array);
`peak_measure` measures the one `MAKO_PEAK_FILE` names, each in a
process of its own, as task 1's probe did. Run them in a release build:

```text
export MAKO_PEAK_DIR=/tmp/mako-peak
cargo test --release --lib table::tests::peak_fixtures -- --ignored
for f in $MAKO_PEAK_DIR/*; do MAKO_PEAK_FILE=$f cargo test --release --lib table::tests::peak_measure -- --ignored --nocapture | grep peak; done
```

```rust
fn dictionary_batch(from: usize, to: usize) -> RecordBatch {
    let words: Vec<String> = (from..to).map(|i| format!("w{:03}{}", (i * 37) % 500, "x".repeat(1000))).collect();
    let columns: Vec<(&str, ArrayRef)> =
        vec![("id", Arc::new(Int64Array::from_iter_values(from as i64..to as i64))), ("word", Arc::new(StringArray::from(words)))];
    RecordBatch::try_from_iter(columns).unwrap()
}

#[test]
#[ignore]
fn peak_fixtures() {
    use parquet::file::properties::WriterProperties;
    let dir = PathBuf::from(std::env::var("MAKO_PEAK_DIR").expect("MAKO_PEAK_DIR"));
    std::fs::create_dir_all(&dir).unwrap();
    let n = 1_000_000;
    for (format, ext) in [(Format::Csv(b','), "csv"), (Format::Ndjson, "ndjson"), (Format::Parquet, "parquet"), (Format::Ipc, "arrow")] {
        write_rule(format, &dir.join(format!("rule.{ext}")), n, None);
    }
    let lines = std::fs::read_to_string(dir.join("rule.ndjson")).unwrap();
    let pretty: Vec<String> = lines.lines().map(|l| l.replace("{\"", "{\n    \"").replace(",\"", ",\n    \"").replace('}', "\n  }")).collect();
    std::fs::write(dir.join("rule-array.json"), format!("[\n  {}\n]\n", pretty.join(",\n  "))).unwrap();
    for (name, rows, group) in [("dictionary-1-group", n, n), ("dictionary-2-groups", 2 * n, n)] {
        let props = WriterProperties::builder().set_max_row_group_row_count(Some(group)).build();
        let file = File::create(dir.join(format!("{name}.parquet"))).unwrap();
        let mut w = parquet::arrow::ArrowWriter::try_new(file, dictionary_batch(0, 1).schema(), Some(props)).unwrap();
        for from in (0..rows).step_by(65_536) {
            w.write(&dictionary_batch(from, (from + 65_536).min(rows))).unwrap();
        }
        w.close().unwrap();
    }
    let distinct: Vec<String> = (0..150_000).map(|i| format!("{i:0500}")).collect();
    let batch = RecordBatch::try_from_iter([
        ("id", Arc::new(Int64Array::from_iter_values(0..150_000)) as ArrayRef),
        ("word", Arc::new(StringArray::from(distinct)) as ArrayRef),
    ])
    .unwrap();
    write_parquet(&dir.join("fallback.parquet"), &batch, WriterProperties::builder().build());
}

fn resident_peak() -> u64 {
    // VmHWM, the most this process's memory has been resident: getrusage's
    // ru_maxrss would carry over the peak of the process that started it
    // (Linux keeps it across exec), here Cargo's.
    let status = std::fs::read_to_string("/proc/self/status").unwrap();
    let line = status.lines().find(|l| l.starts_with("VmHWM:")).unwrap();
    line.split_whitespace().nth(1).unwrap().parse::<u64>().unwrap() * 1024
}

#[test]
#[ignore]
fn peak_measure() {
    let path = PathBuf::from(std::env::var("MAKO_PEAK_FILE").expect("MAKO_PEAK_FILE"));
    let base = resident_peak();
    let mut t = Table::open(&path).unwrap();
    let estimate = t.estimate().unwrap().unwrap();
    let whole = t.whole_within(u64::MAX).unwrap();
    let read = resident_peak() - base;
    let held = held_bytes(&whole.batches).unwrap();
    let column = whole.schema().index_of(if whole.schema().index_of("word").is_ok() { "word" } else { "name" }).unwrap();
    let order = whole.sorted(&[SortKey { column, descending: true }], None).unwrap();
    let sort = resident_peak() - base;
    let kept = whole.filtered(&cmp(column, Op::Lt, if column == 1 && whole.schema().field(1).name() == "word" { "w250" } else { "name 5" })).unwrap();
    let again = whole.sorted(&[SortKey { column, descending: false }], Some(&kept)).unwrap();
    let all = resident_peak() - base;
    let name = path.file_name().unwrap().to_string_lossy();
    let r = |b: u64| b as f64 / estimate as f64;
    println!(
        "peak {name}: estimate {estimate}, in use {held} ({:.2}), peak / estimate: read {:.2}, sort {:.2}, filter and sort {:.2} ({} rows, {} kept)",
        r(held), r(read), r(sort), r(all), order.len(), again.len()
    );
}
```

## Timing

Not a pass or fail check, and not run by default: the time to open a
1,000,000-row CSV, Parquet and Arrow IPC file and read its first screen
(50 rows), to count its rows, and to read its last screen, then the last
screen again a screen up (inside the window); then to estimate it (opened
afresh, so a CSV or JSON file is walked again), read it whole, sort it by
a text column and filter it by a number. Run it in a release build:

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
    for (format, ext) in [(Format::Csv(b','), "csv"), (Format::Parquet, "parquet"), (Format::Ipc, "arrow"), (Format::Ndjson, "ndjson")] {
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
        let mut fresh = Table::open(&path).unwrap();
        let start = Instant::now();
        fresh.estimate().unwrap().unwrap();
        let estimate_ms = ms(start);
        let start = Instant::now();
        let whole = t.whole_within(u64::MAX).unwrap();
        let whole_ms = ms(start);
        let start = Instant::now();
        let order = whole.sorted(&[SortKey { column: 1, descending: true }], None).unwrap();
        let sort_ms = ms(start);
        let start = Instant::now();
        let kept = whole.filtered(&Filter::Compare { column: 2, op: Op::Lt, value: "1000".into() }).unwrap();
        let filter_ms = ms(start);
        assert_eq!((order.len(), kept.len()), (n, 4000));
        println!(
            "{ext:8} {:>4} MB: open + first screen {first_ms:7.1} ms, count {count_ms:7.1} ms, last screen {last_ms:7.1} ms, a screen up {again_ms:5.1} ms, \
             estimate (fresh) {estimate_ms:6.1} ms, whole {whole_ms:7.1} ms, sort by text {sort_ms:7.1} ms, filter {filter_ms:5.1} ms",
            size / 1_000_000
        );
    }
}
```

Reads and sorts in flight reserve memory in a pool, so two tables read
at once can't each count the same free memory: a third reservation that
the first two leave too little room for is refused, and fits once one
ends; a table's whole read is refused while another's reservation
leaves too little, read once it ends, and its own reservation ends with
it. A stopped table stops its count's walk and its whole read, in each
format, as an error (`STOPPED`), and a table not stopped counts as
before. A sort's estimate is its order (4 bytes a row) and, for each
key, the column as held and 9 bytes a row; and a failed read's message
is a sentence naming the file.

```rust
#[test]
fn a_pool_counts_what_reads_in_flight_hold() {
    let pool = Pool::new();
    let first = pool.reserve_within(100, 1_000, HEADROOM).unwrap();
    assert_eq!(pool.reserved(), 450);
    let second = pool.reserve_within(100, 1_000, HEADROOM).unwrap();
    assert_eq!(pool.reserved(), 900);
    assert_eq!(pool.reserve_within(100, 1_000, HEADROOM).unwrap_err(), NotHeld::TooLarge { estimate: 100, available: 100 });
    drop(first);
    assert_eq!(pool.reserved(), 450);
    let third = pool.reserve_within(100, 1_000, HEADROOM).unwrap();
    drop((second, third));
    assert_eq!(pool.reserved(), 0);

    let dir = folder("pool");
    let path = dir.0.join("t.csv");
    std::fs::write(&path, (0..5_000).map(|i| format!("{i},name{i}\n")).fold(String::from("n,name\n"), |s, l| s + &l)).unwrap();
    let mut t = Table::open(&path).unwrap();
    let estimate = t.estimate().unwrap().unwrap();
    let room = (estimate as f64 * HEADROOM).ceil() as u64;
    let held = pool.reserve_within(estimate, room, HEADROOM).unwrap();
    assert!(matches!(t.whole_in(&pool, &|| Ok(room)), Err(NotHeld::TooLarge { .. })), "another read's reservation leaves too little");
    drop(held);
    assert_eq!(t.whole_in(&pool, &|| Ok(room)).unwrap().row_count(), 5_000);
    assert_eq!(pool.reserved(), 0, "a read's reservation ends with it");
}

#[test]
fn a_stopped_table_stops_its_walk_and_its_whole_read() {
    let dir = folder("stop");
    let path = dir.0.join("t.csv");
    std::fs::write(&path, (0..50_000).map(|i| format!("{i},name{i}\n")).fold(String::from("n,name\n"), |s, l| s + &l)).unwrap();
    let mut t = Table::open(&path).unwrap();
    let stop = Stop::default();
    t.stop_with(stop.clone());
    stop.stop();
    assert_eq!(t.row_count().unwrap_err().0, STOPPED, "the count's walk stops");
    assert_eq!(t.whole_within(u64::MAX).err(), Some(NotHeld::Failed(Error(STOPPED.into()))));
    let mut fresh = Table::open(&path).unwrap();
    assert_eq!(fresh.row_count().unwrap(), 50_000, "control: unstopped, it counts");
    for format in [Format::Parquet, Format::Ipc] {
        let typed = dir.0.join(if format == Format::Parquet { "t.parquet" } else { "t.arrow" });
        write(format, &typed, &[fresh.whole_within(u64::MAX).unwrap().batches[0].clone()], None);
        let mut t = Table::open(&typed).unwrap();
        let stop = Stop::default();
        t.stop_with(stop.clone());
        stop.stop();
        assert_eq!(t.whole_within(u64::MAX).err(), Some(NotHeld::Failed(Error(STOPPED.into()))), "{format:?}");
    }
}

#[test]
fn a_sort_s_estimate_counts_its_keys_and_its_order() {
    let dir = folder("sort-estimate");
    let path = dir.0.join("people.arrow");
    write(Format::Ipc, &path, &people(), None);
    let (_, whole) = held_whole(&path);
    assert_eq!(whole.sort_estimate(&[]), 7 * 4);
    let name: u64 = whole.batches.iter().map(|b| b.column(1).get_array_memory_size() as u64).sum();
    assert_eq!(whole.sort_estimate(&[SortKey { column: 1, descending: false }]), 7 * 4 + name + 7 * 9);
    assert_eq!(NotHeld::Failed(Error("the file ends early.".into())).message("t.csv"), "t.csv couldn't be sorted or filtered: the file ends early.");
}
```

A sort's own peak (`SORT_HEADROOM`), not run by default: the file
`MAKO_PEAK_FILE` names is read whole, the freed heap is handed back
(`malloc_trim`) and the peak reset (`clear_refs`, 5), and one set of
keys (`MAKO_PEAK_KEYS`, by its number) is sorted (Linux only: `malloc_trim`
and `/proc` are glibc's and Linux's); the peak above the
resident memory before it, over `sort_estimate`, is printed. Each set
runs in a process of its own: run together, a sort is served from what
an earlier one freed and reads low. The files are `peak_fixtures`'s:

```text
for f in $MAKO_PEAK_DIR/*; do for k in 0 1 2 3 4; do MAKO_PEAK_KEYS=$k MAKO_PEAK_FILE=$f cargo test --release --lib table::tests::sort_peak_measure -- --ignored --nocapture | grep "sort peak"; done; done
```

```rust
#[cfg(target_os = "linux")]
fn resident_now() -> u64 {
    let status = std::fs::read_to_string("/proc/self/status").unwrap();
    let line = status.lines().find(|l| l.starts_with("VmRSS:")).unwrap();
    line.split_whitespace().nth(1).unwrap().parse::<u64>().unwrap() * 1024
}

#[cfg(target_os = "linux")]
#[test]
#[ignore]
fn sort_peak_measure() {
    let path = PathBuf::from(std::env::var("MAKO_PEAK_FILE").expect("MAKO_PEAK_FILE"));
    let mut t = Table::open(&path).unwrap();
    let whole = t.whole_within(u64::MAX).unwrap();
    let schema = whole.schema().clone();
    let col = |name: &str| schema.index_of(name).unwrap();
    let key = |name: &str, descending: bool| SortKey { column: col(name), descending };
    let sets: Vec<(&str, Vec<SortKey>)> = if schema.index_of("word").is_ok() {
        vec![
            ("word", vec![key("word", true)]),
            ("word, id", vec![key("word", true), key("id", false)]),
            ("id", vec![key("id", true)]),
        ]
    } else {
        vec![
            ("name", vec![key("name", true)]),
            ("id", vec![key("id", true)]),
            ("price", vec![key("price", false)]),
            ("day, name", vec![key("day", false), key("name", true)]),
            ("day, price, name", vec![key("day", true), key("price", false), key("name", true)]),
        ]
    };
    let name = path.file_name().unwrap().to_string_lossy().into_owned();
    let only: Option<usize> = std::env::var("MAKO_PEAK_KEYS").ok().and_then(|k| k.parse().ok());
    for (k, (label, keys)) in sets.into_iter().enumerate() {
        if only.is_some_and(|only| only != k) {
            continue;
        }
        // SAFETY: glibc's own call, with no pointers: it hands freed heap
        // back to the system, so the sort's allocations show as resident.
        unsafe { libc::malloc_trim(0) };
        std::fs::write("/proc/self/clear_refs", "5").expect("reset VmHWM (clear_refs 5)");
        let base = resident_now();
        let estimate = whole.sort_estimate(&keys);
        let order = whole.sorted(&keys, None).unwrap();
        let peak = resident_peak().saturating_sub(base);
        println!(
            "sort peak {name} by {label}: estimate {estimate}, peak above before {peak}, peak / estimate {:.2} ({} rows)",
            peak as f64 / estimate as f64,
            order.len()
        );
        drop(order);
    }
}
```

In a test-hooks build, a read and a sort stopped at a known check (half
way through the checks an unstopped one makes, and at each of a
two-key sort's five) end there, as `STOPPED`, having made no check
after it: nothing is read or sorted past the point the stop was seen.

```rust
#[cfg(feature = "test-hooks")]
#[test]
fn a_stopped_read_and_sort_end_at_the_check_that_stopped_them() {
    let dir = folder("stop-at");
    let path = dir.0.join("t.csv");
    std::fs::write(&path, (0..200_000).map(|i| format!("{i},name{i}\n")).fold(String::from("n,name\n"), |s, l| s + &l)).unwrap();
    let read = |stop: Stop| {
        let mut t = Table::open(&path).unwrap();
        t.stop_with(stop.clone());
        (t.whole_within(u64::MAX).map(|w| w.row_count()), stop.checks())
    };
    let (all, checks) = read(Stop::after(usize::MAX));
    assert_eq!(all.unwrap(), 200_000);
    assert!(checks > 4, "control: a whole read checks often: {checks}");
    let at = checks / 2;
    let (stopped, made) = read(Stop::after(at));
    assert_eq!(stopped.err(), Some(NotHeld::Failed(Error(STOPPED.into()))));
    assert_eq!(made, at, "nothing is read past the check that stopped it");

    let mut t = Table::open(&path).unwrap();
    let whole = t.whole_within(u64::MAX).unwrap();
    let keys = [SortKey { column: 1, descending: true }, SortKey { column: 0, descending: false }];
    let every = Stop::after(usize::MAX);
    assert_eq!(whole.sorted_until(&keys, None, &every).unwrap().len(), 200_000);
    assert_eq!(every.checks(), 5, "before, before each key column, before the sort, after it");
    for at in 1..=5 {
        let stop = Stop::after(at);
        assert_eq!(whole.sorted_until(&keys, None, &stop).unwrap_err().0, STOPPED, "stopped at check {at}");
        assert_eq!(stop.checks(), at);
    }
}
```

The filter's text (`table.md`, "The filter's text"), against five
columns of the types a filter meets: each comparison, a value first,
signs, quotes, a name in double quotes, dates and booleans as text,
LIKE, NOT LIKE and ESCAPE, IS NULL and IS NOT NULL, and NOT, AND, OR and
parentheses with SQL's precedence. Then each error, with its words: text
that doesn't parse, text after the condition, no such column (and the
single-quotes hint), two columns, NULL, every form outside the subset
(cut when long), ILIKE, LIKE on a column that isn't text or without a
quoted pattern, a long ESCAPE, and nesting too deep. A value its column
can't read is an error from the `Table`, before it is read whole. The
deepest text 16 KiB holds (a `+` chain, and an OR run) parses, filters,
fits and drops, and is refused in words when it is no filter or the
whole of it is compared with a value, without overflowing, on each
path's own stack: the reader thread's 2 MiB for the bar's filter, the
main thread's 8 MiB for a saved query. One step more, a run of 20,000
terms, and longer text that wouldn't even tokenize are refused as too
long before they are tokenized, as filters and as saved queries.
Through the text, a CSV file's columns compare as their types.

```rust
fn filter_schema() -> Schema {
    Schema::new(vec![
        Field::new("n", DataType::Int64, true),
        Field::new("name", DataType::Utf8, true),
        Field::new("first name", DataType::Utf8, true),
        Field::new("day", DataType::Date32, true),
        Field::new("ok", DataType::Boolean, true),
    ])
}

fn parsed_filter(text: &str) -> Result<Option<Filter>> {
    parse_filter(text, &filter_schema())
}

fn parsed_error(text: &str) -> String {
    match parsed_filter(text) {
        Err(Error(message)) => message,
        Ok(f) => panic!("{text:?} parsed: {f:?}"),
    }
}

#[test]
fn a_filter_s_text_is_parsed_into_its_tree() {
    let p = |text: &str| parsed_filter(text).unwrap_or_else(|e| panic!("{text:?}: {e}")).unwrap_or_else(|| panic!("{text:?}: no filter"));
    assert_eq!(parsed_filter("").unwrap(), None);
    assert_eq!(parsed_filter("  \t").unwrap(), None, "blank is no filter");
    for (text, op) in [
        ("n = 5", Op::Eq),
        ("n != 5", Op::NotEq),
        ("n <> 5", Op::NotEq),
        ("n < 5", Op::Lt),
        ("n <= 5", Op::LtEq),
        ("n > 5", Op::Gt),
        ("n >= 5", Op::GtEq),
    ] {
        assert_eq!(p(text), cmp(0, op, "5"), "{text}");
    }
    assert_eq!(p("5 < n"), cmp(0, Op::Gt, "5"), "a value first: the comparison turned round");
    assert_eq!(p("5 >= n"), cmp(0, Op::LtEq, "5"));
    assert_eq!(p("5 = n"), cmp(0, Op::Eq, "5"));
    assert_eq!(p("n = -3"), cmp(0, Op::Eq, "-3"));
    assert_eq!(p("n = +3"), cmp(0, Op::Eq, "3"));
    assert_eq!(p("n > 2.5"), cmp(0, Op::Gt, "2.5"));
    assert_eq!(p("(n) = (5)"), cmp(0, Op::Eq, "5"));
    assert_eq!(p("name = 'ann'"), cmp(1, Op::Eq, "ann"));
    assert_eq!(p("name = 'it''s'"), cmp(1, Op::Eq, "it's"), "a quote in a value is doubled");
    assert_eq!(p("name = ''"), cmp(1, Op::Eq, ""));
    assert_eq!(p("\"first name\" = 'Ann'"), cmp(2, Op::Eq, "Ann"), "a name with a space, in double quotes");
    assert_eq!(p("day >= '2024-01-31'"), cmp(3, Op::GtEq, "2024-01-31"));
    assert_eq!(p("ok = true"), cmp(4, Op::Eq, "true"));
    assert_eq!(p("ok = FALSE"), cmp(4, Op::Eq, "false"));
    assert_eq!(p("name IS NULL"), Filter::IsNull { column: 1 });
    let like = |pattern: &str| Filter::Like { column: 1, pattern: pattern.into() };
    assert_eq!(p("name LIKE 'a%'"), like("a%"));
    assert_eq!(p("name NOT LIKE 'a%'"), Filter::Not(Box::new(like("a%"))));
    assert_eq!(p("name LIKE '%!%' ESCAPE '!'"), like("%\\%"), "ESCAPE's character becomes Arrow's backslash");
    assert_eq!(p("name LIKE 'a\\b!!' ESCAPE '!'"), like("a\\\\b!"), "a backslash is literal under another escape");
    assert_eq!(p("name LIKE '%\\_' ESCAPE '\\'"), like("%\\_"));
    assert_eq!(p("name IS NOT NULL"), Filter::Not(Box::new(Filter::IsNull { column: 1 })));
    let one = || Box::new(cmp(0, Op::Eq, "1"));
    let ann = || Box::new(cmp(1, Op::Eq, "a"));
    let two = || Box::new(cmp(0, Op::Eq, "2"));
    assert_eq!(p("NOT n = 1"), Filter::Not(one()));
    assert_eq!(p("not n = 1"), Filter::Not(one()), "keywords in any case");
    assert_eq!(p("n = 1 AND name = 'a' OR n = 2"), Filter::Or(Box::new(Filter::And(one(), ann())), two()), "AND before OR");
    assert_eq!(p("n = 1 AND (name = 'a' OR n = 2)"), Filter::And(one(), Box::new(Filter::Or(ann(), two()))));
    assert_eq!(p("NOT (n = 1 OR name = 'a')"), Filter::Not(Box::new(Filter::Or(one(), ann()))));
    assert_eq!(p("NOT n = 1 AND n = 2"), Filter::And(Box::new(Filter::Not(one())), two()), "NOT before AND");
    assert_eq!(p("WHERE n = 1"), *one(), "a leading WHERE is allowed");
    assert_eq!(p("  n = 1  "), *one());
}

#[test]
fn a_filter_outside_the_subset_is_an_error_saying_why() {
    let error = parsed_error("n =");
    assert!(error.starts_with("Expected: an expression, found: the end"), "{error}");
    assert!(parsed_error("n = 'open").contains("Unterminated string literal"), "{}", parsed_error("n = 'open"));
    assert_eq!(parsed_error("n = 1 ORDER BY n"), "the filter's condition ends before ORDER");
    assert_eq!(parsed_error("n = 1 n = 2"), "the filter's condition ends before n");
    assert_eq!(parsed_error("x = 1"), "there is no column named x");
    assert_eq!(parsed_error("first name = 'a'"), "the filter's condition ends before name");
    assert_eq!(parsed_error("\"last name\" = 'a'"), "there is no column named \"last name\"");
    assert_eq!(parsed_error("nope = \"ann\""), "there is no column named nope");
    assert_eq!(parsed_error("name = \"ann\""), "there is no column named \"ann\" (a value is written in single quotes: 'ann')");
    assert_eq!(parsed_error("\"ann\" = name"), "there is no column named \"ann\" (a value is written in single quotes: 'ann')");
    assert_eq!(parsed_error("n = name"), "n = name compares two columns: a filter compares a column with a value");
    assert_eq!(parsed_error("n = NULL"), "a comparison with NULL is never true: write n IS NULL, or n IS NOT NULL");
    assert_eq!(parsed_error("NULL != n"), "a comparison with NULL is never true: write n IS NULL, or n IS NOT NULL");
    let subset = "isn't part of a filter: compare a column with a value (= != < > <= >=) or ask IS NULL, \
                  joined by AND, OR, NOT and parentheses";
    for (text, shown) in [
        ("n IN (1, 2)", "n IN (1, 2)"),
        ("n BETWEEN 1 AND 2", "n BETWEEN 1 AND 2"),
        ("upper(name) = 'A'", "upper(name) = 'A'"),
        ("n + 1 = 2", "n + 1 = 2"),
        ("ok", "ok"),
        ("1 = 1", "1 = 1"),
        ("-n = 1", "-n = 1"),
        ("n = 1 + 1", "n = 1 + 1"),
        ("(n = 1) = (n = 2)", "(n = 1) = (n = 2)"),
        ("5 IS NULL", "5 IS NULL"),
        ("n = 1 AND n IN (2)", "n IN (2)"),
    ] {
        assert_eq!(parsed_error(text), format!("{shown} {subset}"), "{text}");
    }
    let long = format!("n IN ({})", vec!["1"; 40].join(", "));
    assert!(parsed_error(&long).starts_with(&format!("{}… isn't part", &long[..60])), "a long fragment is cut");
    assert_eq!(parsed_error("name ILIKE 'a%'"), "name ILIKE 'a%': ILIKE isn't part of a filter; LIKE matches case exactly");
    assert_eq!(parsed_error("n LIKE '1%'"), "n is a number column; LIKE only works on text");
    assert_eq!(parsed_error("day LIKE '2024%'"), "day is a date column; LIKE only works on text");
    assert_eq!(parsed_error("ok NOT LIKE 't%'"), "ok is a true or false column; LIKE only works on text");
    assert_eq!(parsed_error("name LIKE name"), "name LIKE name: LIKE takes a column and a pattern in single quotes");
    assert_eq!(parsed_error("'a' LIKE name"), "'a' LIKE name: LIKE takes a column and a pattern in single quotes");
    assert_eq!(parsed_error("name LIKE 'a' ESCAPE '!!'"), "ESCAPE takes one character in single quotes, or none ('')");
    let deep = format!("{}n = 1{}", "(".repeat(100), ")".repeat(100));
    assert_eq!(parsed_error(&deep), "the filter is nested too deeply");
}
```

```rust
#[test]
fn a_value_not_of_its_column_s_type_is_an_error_before_the_table_is_read() {
    let dir = folder("filter-type");
    let path = dir.join("t.csv");
    std::fs::write(&path, "n,day,name\n1,2024-01-02,a\n2,2024-01-03,b\n").unwrap();
    let t = Table::open(&path).unwrap();
    let check = |text: &str| t.check_filter(&parse_filter(text, t.schema()).unwrap().unwrap());
    assert_eq!(check("n < 'five'").unwrap_err().0, "five can't be compared with n, a column of Int64");
    assert_eq!(check("day = '2024-02-30'").unwrap_err().0, "2024-02-30 can't be compared with day, a column of Date32");
    assert!(check("n < 5 AND day >= '2024-01-03' AND name = 'b'").is_ok());
}
```

```rust
#[test]
fn the_deepest_filter_that_fits_runs_on_its_path_s_own_stack_and_a_longer_one_is_refused() {
    deepest_filters_on(2 << 20, 8 << 20);
}

// The bar's filter is read on the reader thread (`reader`: Rust's
// default 2 MiB), and saved queries are fitted on the main thread
// (`main`: 8 MiB).
fn deepest_filters_on(reader: usize, main: usize) {
    use crate::ui::MAX_MESSAGE_BYTES;
    let dir = folder("filter-long");
    let path = dir.join("t.csv");
    std::fs::write(&path, "n,name\n1,a\n2,b\n3,c\n").unwrap();
    // `head` and as many `step`s after it as fit in the limit, `room` left.
    let fill = |head: &str, step: &str, room: usize| {
        let mut text = head.to_string();
        while text.len() + step.len() + room <= MAX_MESSAGE_BYTES {
            text.push_str(step);
        }
        text
    };
    // The deepest tree a byte can buy: sqlparser nests a run of binary
    // operators one level an operator, and "+n" is the shortest step
    // (no binary operator is shorter than one character, nor its
    // operand). The deepest that filters: an OR run of comparisons.
    let deepest = fill("n", "+n", 0);
    let deepest_or = fill("n=3", " OR n=9", 0);
    let wrapped = format!("({})=1", fill("n=3", " OR n=9", 4));
    assert!([&deepest, &deepest_or, &wrapped].iter().all(|t| t.len() > MAX_MESSAGE_BYTES - 7 && t.len() <= MAX_MESSAGE_BYTES));
    let too_long = format!("the filter is too long: at most {} KiB", MAX_MESSAGE_BYTES / 1024);
    // One step more; 20,000 terms; and a text that wouldn't tokenize,
    // refused as too long, so before it is tokenized.
    let longer = [format!("{deepest}+n"), format!("n=3{}", " OR n=9".repeat(20_000)), format!("{deepest} '")];
    assert!(longer.iter().all(|t| t.len() > MAX_MESSAGE_BYTES));
    let (t, whole) = held_whole(&path);
    let schema = t.schema().clone();
    let (texts, refused) = ((deepest.clone(), deepest_or.clone()), longer.clone());
    let on_reader = std::thread::Builder::new()
        .stack_size(reader)
        .spawn(move || {
            let filter = parse_filter(&deepest_or, &schema).unwrap().unwrap();
            let kept = whole.filtered(&filter).unwrap();
            drop(filter);
            let plus = parse_filter(&deepest, &schema).map(|_| ()).unwrap_err().0;
            let wrapped = parse_filter(&wrapped, &schema).map(|_| ()).unwrap_err().0;
            let refused: Vec<String> = refused.iter().map(|text| parse_filter(text, &schema).map(|_| ()).unwrap_err().0).collect();
            (kept, plus, wrapped, refused)
        })
        .unwrap()
        .join()
        .expect("no overflow on the reader thread's stack");
    let on_main = std::thread::Builder::new()
        .stack_size(main)
        .spawn(move || {
            let fits = (query_fits(&texts.0, &["n"]), query_fits(&texts.1, &["N"]));
            (fits, longer.iter().map(|text| query_fits(text, &["n"])).collect::<Vec<_>>())
        })
        .unwrap()
        .join()
        .expect("no overflow on the main thread's stack");
    let (kept, plus, wrapped, refused) = on_reader;
    assert_eq!(kept, [2]);
    assert!(plus.contains("isn't part of a filter"), "{plus}");
    assert!(wrapped.ends_with("parentheses"), "a long condition compared with a value is refused: {wrapped}");
    assert_eq!(refused, [too_long.clone(), too_long.clone(), too_long.clone()]);
    assert_eq!(on_main.0, (Ok(()), Ok(())));
    assert_eq!(on_main.1, [Err(too_long.clone()), Err(too_long.clone()), Err(too_long)], "a saved query too");
}
```

```rust
#[test]
fn a_typed_filter_on_a_csv_file_compares_numbers_and_dates_as_such() {
    let dir = folder("filter-csv");
    let path = dir.join("t.csv");
    std::fs::write(&path, "n,day,name\n10,2024-01-02,b\n9,2024-01-10,a\n,2023-12-31,c\n100,,a\n9,2024-01-05,c\n").unwrap();
    let (t, whole) = held_whole(&path);
    let keep = |text: &str| whole.filtered(&parse_filter(text, t.schema()).unwrap().unwrap()).unwrap();
    assert_eq!(keep("n < 10"), [1, 4], "as numbers: not 10 or 100");
    assert_eq!(keep("n >= 10"), [0, 3]);
    assert_eq!(keep("n IS NULL"), [2]);
    assert_eq!(keep("day > '2024-01-02'"), [1, 4], "as dates");
    assert_eq!(keep("day IS NULL OR name = 'b'"), [0, 3]);
    assert_eq!(keep("NOT (n = 9)"), [0, 3], "an empty n is neither 9 nor not");
    assert_eq!(keep("name = 'a' AND n > 9"), [3]);
}
```

A column named like a word of SQL's gets the hint to double-quote it
when quoting makes the text parse, and none where it wouldn't help; the
bare word is matched to the column as the filter matches names (`where`
is hinted to a column `Where`), and one naming two columns gets none; a
value too long to show is cut in its type's error; -0.0 equals 0 and
NaN sorts above every number, as in PostgreSQL; a filter stops at its
stop, and a cancel stops the work, not the reader (`Stop::or`). In a
test-hooks build, a filter checks its stop at every part of its tree,
and stops inside a batch.

Every NaN (its sign bit set, another payload) is one NaN, and -0.0 is
0.0, in a filter and in a sort alike, for a plain column and a
dictionary of floats.

```rust
#[test]
fn a_column_named_like_a_word_of_sql_s_is_hinted_into_double_quotes() {
    let schema = Schema::new(vec![
        Field::new("user", DataType::Utf8, true),
        Field::new("where", DataType::Int64, true),
        Field::new("n", DataType::Int64, true),
    ]);
    let error = |text: &str| parse_filter(text, &schema).unwrap_err().0;
    assert!(
        error("where = 1").ends_with("(where is also a word of SQL's: write the column's name in double quotes, \"where\")"),
        "{}",
        error("where = 1")
    );
    assert_eq!(parse_filter("\"where\" = 1", &schema).unwrap(), Some(cmp(1, Op::Eq, "1")), "quoted, it is the column");
    assert_eq!(parse_filter("\"user\" = 'a'", &schema).unwrap(), Some(cmp(0, Op::Eq, "a")));
    let plain = error("n = 1 AND nope = 2");
    assert_eq!(plain, "there is no column named nope", "no hint where quoting wouldn't help");
    assert!(error("where = 1 AND \"user\" = 'it''s'").ends_with("\"where\")"), "a quote in a value survives the requoting");
}

#[test]
fn the_hint_finds_a_keyword_column_by_the_filter_s_own_name_rule() {
    let schema = Schema::new(vec![Field::new("Where", DataType::Int64, true), Field::new("n", DataType::Int64, true)]);
    let error = |text: &str| parse_filter(text, &schema).unwrap_err().0;
    assert!(
        error("where = 1").ends_with("(Where is also a word of SQL's: write the column's name in double quotes, \"Where\")"),
        "a bare name ignores case, so where is Where: {}",
        error("where = 1")
    );
    assert_eq!(parse_filter("\"Where\" = 1", &schema).unwrap(), Some(cmp(0, Op::Eq, "1")), "control: the hint's text parses");
    let two = Schema::new(vec![Field::new("Where", DataType::Int64, true), Field::new("where", DataType::Int64, true)]);
    let message = parse_filter("WHERE = 1", &two).unwrap_err().0;
    assert!(!message.contains("double quotes, \""), "a bare name that names two columns gets no hint to one: {message}");
}

#[test]
fn a_value_too_long_to_show_is_cut_in_its_error() {
    let dir = folder("filter-cut");
    let path = dir.join("t.csv");
    std::fs::write(&path, "n\n1\n").unwrap();
    let t = Table::open(&path).unwrap();
    let long = "x".repeat(200);
    let message = t.check_filter(&parse_filter(&format!("n = '{long}'"), t.schema()).unwrap().unwrap()).unwrap_err().0;
    assert_eq!(message, format!("{}… can't be compared with n, a column of Int64", "x".repeat(60)));
}

#[test]
fn minus_zero_equals_zero_and_nan_is_above_every_number() {
    let dir = folder("filter-zero");
    let path = dir.join("zero.arrow");
    let x: ArrayRef = Arc::new(Float64Array::from(vec![Some(-0.0), Some(0.0), Some(1.0), Some(f64::NAN), None, Some(-1.0)]));
    write(Format::Ipc, &path, &[RecordBatch::try_from_iter(vec![("x", x)]).unwrap()], None);
    let (t, whole) = held_whole(&path);
    let keep = |text: &str| whole.filtered(&parse_filter(text, t.schema()).unwrap().unwrap()).unwrap();
    assert_eq!(keep("x = 0"), [0, 1], "-0 = 0, as in SQL");
    assert_eq!(keep("x = -0"), [0, 1]);
    assert_eq!(keep("x >= 0"), [0, 1, 2, 3], "NaN is above every number, as in Postgres");
    assert_eq!(keep("x < 0"), [5]);
    assert_eq!(keep("x != 0"), [2, 3, 5]);
    assert_eq!(keep("x = 'NaN'"), [3], "NaN equals NaN, as in Postgres");
    assert_eq!(keep("x IS NULL"), [4]);
}

#[test]
fn every_nan_is_one_nan_and_minus_zero_is_zero_in_filter_and_sort_alike() {
    let dir = folder("filter-nan");
    let minus_nan = f64::from_bits(f64::NAN.to_bits() | 1 << 63);
    let other_nan = f64::from_bits(f64::NAN.to_bits() | 1);
    let values = [minus_nan, f64::NAN, -1.0, 1.0, -0.0, 0.0, other_nan];
    let plain: ArrayRef = Arc::new(Float64Array::from(values.to_vec()));
    let keys = arrow_array::Int32Array::from((0..values.len() as i32).collect::<Vec<_>>());
    let dictionary: ArrayRef = Arc::new(arrow_array::DictionaryArray::new(keys, Arc::new(Float64Array::from(values.to_vec()))));
    for (name, x) in [("plain", plain), ("dictionary", dictionary)] {
        let path = dir.join(format!("{name}.arrow"));
        write(Format::Ipc, &path, &[RecordBatch::try_from_iter(vec![("x", x)]).unwrap()], None);
        let (t, whole) = held_whole(&path);
        let keep = |text: &str| whole.filtered(&parse_filter(text, t.schema()).unwrap().unwrap()).unwrap();
        assert_eq!(keep("x = 'NaN'"), [0, 1, 6], "{name}: every NaN, whatever its sign and payload");
        assert_eq!(keep("x < 0"), [2], "{name}: a NaN with its sign bit set isn't below 0");
        assert_eq!(keep("x >= 0"), [0, 1, 3, 4, 5, 6], "{name}");
        assert_eq!(keep("x = 0"), [4, 5], "{name}");
        let by = |descending| whole.sorted(&[SortKey { column: 0, descending }], None).unwrap();
        assert_eq!(by(false), [2, 4, 5, 3, 0, 1, 6], "{name}: -0 ties 0 and every NaN ties, in file order, NaN last");
        assert_eq!(by(true), [0, 1, 6, 3, 4, 5, 2], "{name}");
    }
}

#[test]
fn a_filter_stops_at_its_stop_and_a_cancel_stops_only_the_work() {
    let dir = folder("filter-stop");
    let path = dir.join("t.csv");
    std::fs::write(&path, "n\n1\n2\n3\n").unwrap();
    let (t, whole) = held_whole(&path);
    let filter = parse_filter("n = 1 OR n = 2 OR n = 3 OR n = 4", t.schema()).unwrap().unwrap();
    let stop = Stop::default();
    assert_eq!(whole.filtered_until(&filter, &stop).unwrap(), [0, 1, 2]);
    stop.stop();
    assert_eq!(whole.filtered_until(&filter, &stop).unwrap_err().0, STOPPED);
    let reader = Stop::default();
    let cancel = Stop::default();
    let either = reader.or(&cancel);
    assert!(!either.stopped());
    cancel.stop();
    assert!(either.stopped() && !reader.stopped(), "a cancel stops the work, not the reader");
    let either = Stop::default().or(&Stop::default());
    let gone = Stop::default();
    let both = gone.or(&Stop::default());
    gone.stop();
    assert!(both.stopped() && !either.stopped(), "the reader's stop stops the work too");
}
```

```rust
#[cfg(feature = "test-hooks")]
#[test]
fn a_filter_checks_its_stop_at_every_part_of_its_tree() {
    let dir = folder("filter-checks");
    let path = dir.join("t.csv");
    std::fs::write(&path, "n\n1\n2\n3\n").unwrap();
    let (t, whole) = held_whole(&path);
    let filter = parse_filter("n = 1 OR n = 2 OR n = 3 OR n = 4", t.schema()).unwrap().unwrap();
    let stop = Stop::after(usize::MAX);
    whole.filtered_until(&filter, &stop).unwrap();
    assert_eq!(whole.batches.len(), 1, "control: one batch");
    assert_eq!(stop.checks(), 1 + 7, "one a batch, and one at each of the tree's 3 ORs and 4 comparisons");
    let stop = Stop::after(4);
    assert_eq!(whole.filtered_until(&filter, &stop).unwrap_err().0, STOPPED, "stopped inside the batch");
}
```

In a test-hooks build, a filter prepares each column it names once a
batch, whatever the number of comparisons of it.

```rust
#[cfg(feature = "test-hooks")]
#[test]
fn a_filter_parses_each_column_it_names_once_a_batch() {
    let dir = folder("filter-parses");
    let path = dir.join("t.csv");
    std::fs::write(&path, "n,m\n1,1\n2,2\n3,3\n").unwrap();
    let (t, whole) = held_whole(&path);
    assert_eq!(whole.batches.len(), 1, "control: one batch");
    let parse = |text: &str| parse_filter(text, t.schema()).unwrap().unwrap();
    whole.filtered(&parse("n = 1 OR n = 2 OR n = 3 OR n IS NULL")).unwrap();
    assert_eq!(whole.parses(), 1, "one column, four parts: parsed once");
    whole.filtered(&parse("n = 1 OR m = 2 OR n = 3 OR m = 4")).unwrap();
    assert_eq!(whole.parses(), 3, "two columns: twice more");
}
```

LIKE over a CSV file's text, plain text and dictionary text: starts
with, ends with, contains, one character, NOT LIKE leaving an empty cell
out, case exactly, the backslash and ESCAPE making % and _ literal.
Then a column name's case: bare names in any case, quoted ones exactly,
and a bare name matching two columns.

```rust
#[test]
fn like_matches_text_case_exactly_with_its_wildcards_and_escapes() {
    let dir = folder("filter-like");
    let names = vec![Some("Ann"), Some("ann"), Some("bob"), None, Some("50%"), Some("a_b"), Some("axb")];
    let plain: ArrayRef = Arc::new(StringArray::from(names.clone()));
    let keys = arrow_array::Int32Array::from((0..names.len() as i32).collect::<Vec<_>>());
    let dictionary: ArrayRef = Arc::new(arrow_array::DictionaryArray::new(keys, Arc::new(StringArray::from(names))));
    let csv = dir.join("names.csv");
    std::fs::write(&csv, "name,k\nAnn,0\nann,1\nbob,2\n,3\n50%,4\na_b,5\naxb,6\n").unwrap();
    let mut files = vec![("csv", csv)];
    for (name, x) in [("plain", plain), ("dictionary", dictionary)] {
        let path = dir.join(format!("{name}.arrow"));
        write(Format::Ipc, &path, &[RecordBatch::try_from_iter(vec![("name", x)]).unwrap()], None);
        files.push((name, path));
    }
    for (name, path) in files {
        let (t, whole) = held_whole(&path);
        let keep = |text: &str| whole.filtered(&parse_filter(text, t.schema()).unwrap().unwrap()).unwrap();
        assert_eq!(keep("name LIKE 'a%'"), [1, 5, 6], "{name}: starts with, case exactly");
        assert_eq!(keep("name LIKE 'A%'"), [0], "{name}");
        assert_eq!(keep("name LIKE '%b'"), [2, 5, 6], "{name}: ends with");
        assert_eq!(keep("name LIKE '%n%'"), [0, 1], "{name}: contains");
        assert_eq!(keep("name LIKE '_nn'"), [0, 1], "{name}: one character");
        assert_eq!(keep("name NOT LIKE 'a%'"), [0, 2, 4], "{name}: an empty cell is neither");
        assert_eq!(keep("name LIKE 'a_b'"), [5, 6], "{name}: _ is any one character");
        assert_eq!(keep("name LIKE 'a\\_b'"), [5], "{name}: \\_ is a literal _");
        assert_eq!(keep("name LIKE 'a!_b' ESCAPE '!'"), [5], "{name}: as is !_ under ESCAPE '!'");
        assert_eq!(keep("name LIKE '%\\%'"), [4], "{name}: \\% is a literal %");
        assert_eq!(keep("name LIKE '%#%' ESCAPE '#'"), [4], "{name}");
    }
}

#[test]
fn a_bare_column_name_ignores_case_and_a_quoted_one_matches_exactly() {
    let schema = Schema::new(vec![
        Field::new("Name", DataType::Utf8, true),
        Field::new("city", DataType::Utf8, true),
        Field::new("CITY", DataType::Utf8, true),
    ]);
    let parse = |text: &str| parse_filter(text, &schema);
    assert_eq!(parse("name = 'a'").unwrap(), Some(cmp(0, Op::Eq, "a")));
    assert_eq!(parse("NAME = 'a'").unwrap(), Some(cmp(0, Op::Eq, "a")));
    assert_eq!(parse("\"Name\" = 'a'").unwrap(), Some(cmp(0, Op::Eq, "a")));
    assert_eq!(parse("\"name\" = 'a'").unwrap_err().0, "there is no column named \"name\"");
    assert_eq!(parse("city = 'x'").unwrap_err().0, "city names \"city\" and \"CITY\": put the one meant in double quotes");
    assert_eq!(parse("\"CITY\" = 'x'").unwrap(), Some(cmp(2, Op::Eq, "x")));
    assert_eq!(parse("\"city\" IS NULL").unwrap(), Some(Filter::IsNull { column: 1 }));
}
```

Solving loudly: each mismatch asked about (one question a column, and
`parse_filter` answering with it), each choice applied and said, the
text rewritten to what runs (signs apart from their numbers, lines), a
quoted value fitting a text column and a number a number column. A text
column compared as numbers leaves out what isn't a number and counts
it; a quoted non-number against a number column is the type's error. A
text-held column's cells that don't read as its inferred type are
counted, past the rows it was inferred from.

```rust
#[test]
fn a_value_that_doesnt_fit_its_column_is_asked_about_or_settled_by_the_column_s_choice() {
    let schema = Schema::new(vec![
        Field::new("zip", DataType::Utf8, true),
        Field::new("age", DataType::Int64, true),
        Field::new("price", DataType::Float64, true),
    ]);
    let read = |text: &str, choices: &Choices| read_filter(text, &schema, choices).unwrap_or_else(|e| panic!("{text}: {e}"));
    let none = Choices::new();
    let r = read("zip > 80000", &none);
    assert_eq!(r.filter, None, "asked: nothing runs");
    assert_eq!(r.asked, [Asked { column: 0, name: "zip".into(), mismatch: Mismatch::TextNumber, value: "80000".into() }]);
    assert_eq!(r.asked[0].to_string(), "zip holds text, so 80000 would be compared as text (dictionary order)");
    assert_eq!(parse_filter("zip > 80000", &schema).unwrap_err().0, r.asked[0].to_string(), "parse_filter answers with the question");
    let numbers = Choices::from([(0, Choice::Numbers)]);
    let r = read("zip > 80000", &numbers);
    assert_eq!(r.filter, Some(Filter::CompareAs { column: 0, op: Op::Gt, value: "80000".into(), kind: ReadAs::Numbers }));
    assert_eq!((r.text.as_str(), r.said), ("zip > 80000", vec![Said { column: 0, choice: Choice::Numbers, value: "80000".into() }]));
    let text = Choices::from([(0, Choice::Text)]);
    let r = read("zip > 80000 AND zip < -5", &text);
    assert_eq!(r.text, "zip > '80000' AND zip < '-5'", "the bar's text is what runs");
    assert_eq!(r.filter, Some(Filter::And(Box::new(cmp(0, Op::Gt, "80000")), Box::new(cmp(0, Op::Lt, "-5")))));
    assert_eq!(r.said.len(), 1, "one note a column");
    assert_eq!(read("(zip)\n >  - 5", &text).text, "(zip)\n >  '-5'", "a sign apart from its number, on a second line");
    assert_eq!(read("zip > '80000'", &none).asked, [], "a quoted value fits a text column");
    let r = read("age = '5'", &none);
    assert_eq!(r.asked, [Asked { column: 1, name: "age".into(), mismatch: Mismatch::NumberText, value: "5".into() }]);
    assert_eq!(r.asked[0].to_string(), "age holds numbers; '5' is text");
    let r = read("zip = TRUE", &none);
    assert_eq!(r.asked[0].value, "TRUE", "a bare boolean keeps the case it was typed in");
    assert_eq!(read("zip = True", &text).text, "zip = 'True'", "and compared as text, the text is as typed");
    let number = Choices::from([(1, Choice::Number)]);
    let r = read("age = '5'", &number);
    assert_eq!((r.text.as_str(), r.filter), ("age = 5", Some(cmp(1, Op::Eq, "5"))));
    assert_eq!(read("age = 5", &none).asked, [], "a number fits a number column");
    assert_eq!(read("age = '5x'", &none).asked, [], "not a number: no question; the column's type answers it (below)");
    let r = read("zip > 1 OR zip < 2 OR age = '3' OR price > '2.5'", &none);
    assert_eq!(r.asked.iter().map(|a| a.column).collect::<Vec<_>>(), [0, 1, 2], "one question a column");
}

#[test]
fn a_text_column_compared_as_numbers_leaves_out_what_isn_t_a_number_and_counts_it() {
    let dir = folder("filter-numbers");
    let path = dir.join("t.csv");
    std::fs::write(&path, "zip,k\nN/A,0\n80001,1\n79999,2\n,3\n123456,4\n 80000.5 ,5\n").unwrap();
    let (t, whole) = held_whole(&path);
    assert_eq!(t.schema().field(0).data_type(), &DataType::Utf8, "control: zip is text");
    let numbers = Choices::from([(0, Choice::Numbers)]);
    let filter = read_filter("zip > 80000", t.schema(), &numbers).unwrap().filter.unwrap();
    t.check_filter(&filter).unwrap();
    assert_eq!(whole.filtered(&filter).unwrap(), [1, 4, 5], "as numbers; N/A and the empty cell left out");
    let bad = whole.unreadable(0, Some(ReadAs::Numbers), &Stop::default()).unwrap();
    assert_eq!(bad.iter().collect::<Vec<_>>(), [true, false, false, false, false, false], "N/A, not the empty cell");
    let age = dir.join("age.csv");
    std::fs::write(&age, "age\n1\n2\n").unwrap();
    let t = Table::open(&age).unwrap();
    let five = parse_filter("age = '5x'", t.schema()).unwrap().unwrap();
    assert_eq!(t.check_filter(&five).unwrap_err().0, "5x can't be compared with age, a column of Int64");
}

#[test]
fn cells_that_don_t_read_as_their_column_s_type_are_counted() {
    let dir = folder("filter-unread");
    let path = dir.join("t.csv");
    let mut text = String::from("price,day\n");
    for i in 0..SAMPLE + 10 {
        text.push_str(&format!("{i},2024-01-01\n"));
    }
    text.push_str("N/A,2024-01-02\n\"1,234\",soon\n,2024-01-03\n");
    std::fs::write(&path, text).unwrap();
    let (t, whole) = held_whole(&path);
    assert_eq!(t.schema().field(0).data_type(), &DataType::Int64, "control: price is read as numbers");
    let count = |col| whole.unreadable(col, None, &Stop::default()).unwrap().count_set_bits();
    assert_eq!(count(0), 2, "N/A and 1,234; not the empty cell");
    assert_eq!(count(1), 1, "soon");
}
```

LIKE's escapes as PostgreSQL has them: a pattern ending in its escape
character, the backslash or ESCAPE's, is an error; an escaped backslash
is a backslash; an escape before another character is that character;
`ESCAPE ''` has none.
A blank cell (empty or spaces) is never counted, in plain text or a
dictionary. A dictionary of floats shared by two batches is mended once
for both.

```rust
#[test]
fn a_like_pattern_may_not_end_in_its_escape_character() {
    let schema = Schema::new(vec![Field::new("name", DataType::Utf8, true)]);
    let error = |text: &str| parse_filter(text, &schema).unwrap_err().0;
    let like = |text: &str| match parse_filter(text, &schema).unwrap() {
        Some(Filter::Like { pattern, .. }) => pattern,
        other => panic!("{other:?}"),
    };
    assert_eq!(error("name LIKE 'a\\'"), "the LIKE pattern ends with its escape character", "a trailing backslash, as PostgreSQL");
    assert_eq!(error("name LIKE 'a!' ESCAPE '!'"), "the LIKE pattern ends with its escape character");
    assert_eq!(like("name LIKE 'a\\\\'"), "a\\\\", "an escaped backslash is a backslash");
    assert_eq!(like("name LIKE '\\a'"), "a", "an escape before another character is that character, as PostgreSQL");
    assert_eq!(like("name LIKE '!a' ESCAPE '!'"), "a");
    assert_eq!(like("name LIKE 'a\\%' ESCAPE ''"), "a\\\\%", "ESCAPE '': no escape character, a backslash is itself");
}

#[test]
fn a_blank_cell_is_never_counted_and_a_dictionary_counts_as_plain_text_does() {
    let values = vec![Some("1"), Some(""), Some("  "), None, Some("x")];
    let plain: ArrayRef = Arc::new(StringArray::from(values.clone()));
    let keys = arrow_array::Int32Array::from((0..values.len() as i32).collect::<Vec<_>>());
    let dictionary: ArrayRef = Arc::new(arrow_array::DictionaryArray::new(keys, Arc::new(StringArray::from(values))));
    for array in [plain, dictionary] {
        let (_, bad) = read_as(&array, ReadAs::Numbers);
        assert_eq!(bad, [false, false, false, false, true], "{:?}", array.data_type());
        assert_eq!(blanks(&array), [false, true, true, true, false]);
    }
}

#[test]
fn a_shared_dictionary_of_floats_is_mended_once() {
    let dictionary = Arc::new(Float64Array::from(vec![-0.0, 1.0]));
    let batch = |keys: Vec<i32>| {
        let x: ArrayRef = Arc::new(arrow_array::DictionaryArray::new(arrow_array::Int32Array::from(keys), dictionary.clone()));
        RecordBatch::try_from_iter(vec![("x", x)]).unwrap()
    };
    let batches = vec![batch(vec![0, 1]), batch(vec![1, 0])];
    let whole = Whole::new(batches[0].schema(), false, batches).unwrap();
    let values = |b| whole.compared(b, 0).unwrap().as_any_dictionary_opt().map(|d| d.values().clone()).unwrap();
    let (first, second) = (values(0), values(1));
    assert!(Arc::ptr_eq(&first, &second), "one dictionary, mended once, shared by both batches");
    assert_eq!(first.as_primitive::<arrow_array::types::Float64Type>().value(0).to_bits(), 0.0f64.to_bits(), "-0.0 mended to 0.0");
}
```
