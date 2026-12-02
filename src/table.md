# Table: reading a file for the grid

This module is the table viewer's reading layer (W6, D228 as the Human
ruled it on 2026-12-01: Apache Arrow's readers, not Polars, and no SQL
yet). It opens one file and answers what the grid asks of it:

- the columns, names and types, as the file gives them;
- how many rows there are;
- rows `a` to `b`, every cell as display text;
- one cell's value.

It reads four formats: CSV (comma-separated, a header line first),
Parquet, newline-delimited JSON (one object per line) and the Arrow IPC
file format (also called Feather 2). Nothing here holds a whole file in
memory, and nothing here panics on a file: a file is data from anywhere,
so a bad, truncated or wrong-format file is an `Error` value.

Everything here is plain Rust with no view, so it is tested directly
(`table.tests.md`, which writes its own fixtures).

```rust
use arrow_array::{Array, RecordBatch};
use arrow_cast::display::{ArrayFormatter, FormatOptions};
use arrow_schema::{ArrowError, DataType, Field, Schema, SchemaRef};
use parquet::arrow::arrow_reader::{ArrowReaderMetadata, ArrowReaderOptions, ParquetRecordBatchReaderBuilder};
use parquet::file::metadata::PageIndexPolicy;
use std::fs::File;
use std::io::{self, BufRead, BufReader, Read, Seek, SeekFrom};
use std::panic::{catch_unwind, AssertUnwindSafe};
use std::path::Path;
use std::sync::Arc;
```

## The interface

The whole interface the grid page (W6's third task) builds on:

- `Table::open(path)` picks the format from the file's extension
  (`Format::from_path`); `Table::open_as(path, format)` names it.
- `table.format()` and `table.schema()`: the format, and the columns'
  names and Arrow types.
- `table.row_count()`: the number of rows. For Parquet and Arrow IPC this
  is in the file's footer; for CSV and JSON it is counted once, on the
  first call (see "The index").
- `table.rows(a, b)`: rows `a` to `b` (`b` excluded), each a list of cells
  as display text, a null as the empty string. Rows past the end are left
  out, so a range past the end is empty, and at most `MAX_ROWS` rows come
  back from one call.
- `table.cell(row, col)`: that cell as text, `None` for a null; a row or
  column past the end is an error.

The reads take `&mut self`, since they extend the index and keep the last
rows read. The text is what Arrow's own display gives
(`arrow_cast::display`): dates as `2024-01-31`, numbers as Rust writes
them, nested values as Arrow writes them.

```rust
pub const MAX_ROWS: usize = 10_000;
```

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Format {
    Csv,
    Parquet,
    Ndjson,
    Ipc,
}
```

The extensions, compared without case. `.json` is read as newline-delimited
JSON, the form a data file in JSON usually takes; a file holding one JSON
array is an error (its one value is not an object).

```rust
impl Format {
    pub fn from_path(path: &Path) -> Option<Format> {
        let ext = path.extension()?.to_str()?.to_ascii_lowercase();
        Some(match ext.as_str() {
            "csv" => Format::Csv,
            "parquet" | "pq" => Format::Parquet,
            "ndjson" | "jsonl" | "json" => Format::Ndjson,
            "arrow" | "ipc" | "feather" => Format::Ipc,
            _ => return None,
        })
    }
}
```

An error is a message for the page to show. The readers' own errors
(Arrow's, Parquet's, the file system's) keep their text.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Error(pub String);

impl std::fmt::Display for Error {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(&self.0)
    }
}

impl std::error::Error for Error {}

impl From<io::Error> for Error {
    fn from(e: io::Error) -> Self {
        Error(e.to_string())
    }
}

impl From<ArrowError> for Error {
    fn from(e: ArrowError) -> Self {
        Error(e.to_string())
    }
}

impl From<parquet::errors::ParquetError> for Error {
    fn from(e: parquet::errors::ParquetError) -> Self {
        Error(e.to_string())
    }
}

pub type Result<T> = std::result::Result<T, Error>;

fn error<T>(message: impl Into<String>) -> Result<T> {
    Err(Error(message.into()))
}
```

## No panics

The readers are meant to return errors on bad input, and the tests feed
each a bad file. They are large, though, and a panic in one on some input
nobody tried would take the browser down with it. So every call into them
goes through `guarded`, which turns a panic into an `Error`. The table's
own state changes only after a read succeeds (see `Table::load` and
`Text::reach`), so a table that caught a panic is still usable. This needs
the default `panic = "unwind"`, which `Cargo.toml` keeps.

```rust
fn guarded<T>(f: impl FnOnce() -> Result<T>) -> Result<T> {
    catch_unwind(AssertUnwindSafe(f)).unwrap_or_else(|panic| {
        let what = panic
            .downcast_ref::<&str>()
            .map(|s| s.to_string())
            .or_else(|| panic.downcast_ref::<String>().cloned())
            .unwrap_or_default();
        error(format!("the file could not be read (the reader failed: {what})"))
    })
}
```

## The table

A table is its format, its schema, where its rows come from, and the last
rows read (the window), kept so that the grid's next small move, or a cell
asked for in what is on screen, needs no read.

```rust
pub struct Table {
    format: Format,
    schema: SchemaRef,
    source: Source,
    window: Option<Window>,
}

enum Source {
    Text(Text),
    Parquet(ParquetFile),
    Ipc(IpcFile),
}
```

```rust
impl Table {
    pub fn open(path: &Path) -> Result<Table> {
        match Format::from_path(path) {
            Some(format) => Table::open_as(path, format),
            None => error(format!("{}: not a CSV, Parquet, JSON or Arrow file", path.display())),
        }
    }

    pub fn open_as(path: &Path, format: Format) -> Result<Table> {
        let file = File::open(path)?;
        guarded(|| {
            let (schema, source) = match format {
                Format::Csv | Format::Ndjson => {
                    let (schema, text) = Text::open(file, format == Format::Csv)?;
                    (schema, Source::Text(text))
                }
                Format::Parquet => {
                    let (schema, parquet) = ParquetFile::open(file)?;
                    (schema, Source::Parquet(parquet))
                }
                Format::Ipc => {
                    let (schema, ipc) = IpcFile::open(file)?;
                    (schema, Source::Ipc(ipc))
                }
            };
            if schema.fields().is_empty() {
                return error("the file has no columns");
            }
            Ok(Table { format, schema, source, window: None })
        })
    }

    pub fn format(&self) -> Format {
        self.format
    }

    pub fn schema(&self) -> &Schema {
        &self.schema
    }

    pub fn row_count(&mut self) -> Result<usize> {
        match &mut self.source {
            Source::Text(text) => guarded(|| text.count()),
            Source::Parquet(p) => Ok(p.total()),
            Source::Ipc(i) => Ok(i.total()),
        }
    }
}
```

`rows` and `cell` both go through the window. The text of a cell is
Arrow's display of it; a value Arrow can't display (which its display
reports rather than panicking) shows as `#error`, so that one odd value
doesn't hide the rows around it.

```rust
impl Table {
    pub fn rows(&mut self, a: usize, b: usize) -> Result<Vec<Vec<String>>> {
        let b = b.min(a.saturating_add(MAX_ROWS));
        if a >= b {
            return Ok(Vec::new());
        }
        let window = self.load(a, b)?;
        let options = FormatOptions::new().with_null("");
        let mut out = Vec::new();
        for row in a..b.min(window.end()) {
            let Some((batch, i)) = window.at(row) else { break };
            let cells = batch
                .columns()
                .iter()
                .map(|column| text(column.as_ref(), i, &options))
                .collect::<Result<Vec<_>>>()?;
            out.push(cells);
        }
        Ok(out)
    }

    pub fn cell(&mut self, row: usize, col: usize) -> Result<Option<String>> {
        if col >= self.schema.fields().len() {
            return error(format!("no column {col}: the table has {}", self.schema.fields().len()));
        }
        let window = self.load(row, row.saturating_add(1))?;
        let Some((batch, i)) = window.at(row) else {
            return error(format!("no row {row}: the table ends before it"));
        };
        let Some(column) = batch.columns().get(col) else {
            return error(format!("no column {col} in the rows read"));
        };
        if column.is_null(i) {
            return Ok(None);
        }
        text(column.as_ref(), i, &FormatOptions::new()).map(Some)
    }
}

fn text(column: &dyn Array, i: usize, options: &FormatOptions) -> Result<String> {
    let formatter = ArrayFormatter::try_new(column, options)?;
    Ok(formatter.value(i).try_to_string().unwrap_or_else(|_| "#error".to_string()))
}
```

## The window

A read asks the source for whole blocks of `STRIDE` rows around what was
asked: from the block holding `a` to the end of the block holding `b - 1`.
So scrolling inside the same blocks reads nothing, and the text formats can
start at a block (see "The index"). What comes back is kept as the window:
the row its first batch starts at, its batches, and whether it reached the
end of the file (so a request past the end is answered from it too).

```rust
pub const STRIDE: usize = 1024;

struct Window {
    start: usize,
    batches: Vec<RecordBatch>,
    at_end: bool,
}

impl Window {
    fn end(&self) -> usize {
        self.start + self.batches.iter().map(RecordBatch::num_rows).sum::<usize>()
    }

    fn covers(&self, a: usize, b: usize) -> bool {
        a >= self.start && (b <= self.end() || self.at_end)
    }

    fn at(&self, row: usize) -> Option<(&RecordBatch, usize)> {
        let mut first = self.start;
        for batch in &self.batches {
            if row < first {
                return None;
            }
            if row < first + batch.num_rows() {
                return Some((batch, row - first));
            }
            first += batch.num_rows();
        }
        None
    }
}

impl Table {
    fn load(&mut self, a: usize, b: usize) -> Result<&Window> {
        if !self.window.as_ref().is_some_and(|w| w.covers(a, b)) {
            let lo = a / STRIDE * STRIDE;
            let hi = b.div_ceil(STRIDE).saturating_mul(STRIDE).max(lo.saturating_add(STRIDE));
            let source = &mut self.source;
            let window = guarded(|| match source {
                Source::Text(t) => t.read(lo, hi),
                Source::Parquet(p) => p.read(lo, hi),
                Source::Ipc(i) => i.read(lo, hi),
            })?;
            self.window = Some(window);
        }
        match &self.window {
            Some(window) => Ok(window),
            None => error("no rows were read"),
        }
    }
}
```

The memory a table holds is the index (below) and one window: at most
`MAX_ROWS` plus two blocks of rows for CSV, JSON and Parquet, decoded as
Arrow arrays, plus the readers' buffers. For Arrow IPC the window is the
file's own record batches that overlap the rows asked for, since a batch is
decoded whole; so there it is bounded by the largest batch in the file,
which the file's writer chose.

## The index

To show rows near the end without reading from the start every time, each
format has an index of where rows begin, built once per file.

- **Parquet:** the footer lists the row groups and how many rows each has;
  their running sum says which groups hold rows `a` to `b`, and the reader
  is given those groups and an offset into the first. The footer's offset
  index, when the file has one, lets it skip pages too.
- **Arrow IPC:** the footer lists the record batches but not their lengths,
  so `IpcFile::open` reads each batch's small header (not its body) once
  for its length.
- **CSV and JSON:** there is no footer, so `Text` keeps the byte offset of
  every `STRIDE`th row, found by walking the file's bytes once, only as far
  as rows have been asked for. A read seeks to the offset before the first
  row asked for, and the reader parses from there. Counting the rows walks
  to the end once; after that, any range is one seek and at most a block
  of rows parsed before it.

The index costs 8 bytes per `STRIDE` rows for CSV and JSON (about 8 KB for
a million rows), 8 bytes per record batch for Arrow IPC, and Parquet's
footer as the reader holds it.

## CSV and JSON

`Text` is a CSV or JSON file and its index: `checkpoints[k]` is the byte
offset where row `k * STRIDE` begins, `rows` the rows counted so far,
`frontier` the offset just past the last row counted, and `done` whether
the walk has reached the end. `typeless` is the CSV schema with every column
text, for the fallback in `Text::decode`.

```rust
struct Text {
    file: File,
    csv: bool,
    schema: SchemaRef,
    typeless: SchemaRef,
    checkpoints: Vec<u64>,
    rows: usize,
    frontier: u64,
    done: bool,
}
```

Opening reads the column types from the first `SAMPLE` rows: Arrow's CSV
inference finds integers, floats, booleans, dates (`2024-01-31`) and
timestamps, and anything else is text; its JSON inference takes the JSON
types, so a date there is a string. A CSV file that starts with a NUL in
its first 8 KB is binary (a Parquet or Arrow file, an image), refused
before inference reads it as text. A byte order mark is skipped. The header
is the first record; the rows begin after it.

```rust
const SAMPLE: usize = 1000;

impl Text {
    fn open(mut file: File, csv: bool) -> Result<(SchemaRef, Text)> {
        let mut head = Vec::new();
        (&mut file).take(8192).read_to_end(&mut head)?;
        if csv && head.contains(&0) {
            return error("not a CSV file: it holds binary data");
        }
        let mut start = if head.starts_with(b"\xEF\xBB\xBF") { 3 } else { 0 };
        file.seek(SeekFrom::Start(start))?;
        let schema = if csv {
            let format = arrow_csv::reader::Format::default().with_header(true);
            format.infer_schema(BufReader::new(&file), Some(SAMPLE))?.0
        } else {
            let schema = arrow_json::reader::infer_json_schema_from_seekable(BufReader::new(&file), Some(SAMPLE))?.0;
            file.seek(SeekFrom::Start(start))?;
            in_file_order(schema, &file)?
        };
        if csv {
            walk(&file, start, true, |end| {
                start = end;
                false
            })?;
        }
        let typeless = Schema::new(
            schema.fields().iter().map(|f| Field::new(f.name(), DataType::Utf8, true)).collect::<Vec<_>>(),
        );
        let schema = Arc::new(schema);
        let text = Text {
            file,
            csv,
            schema: schema.clone(),
            typeless: Arc::new(typeless),
            checkpoints: vec![start],
            rows: 0,
            frontier: start,
            done: false,
        };
        Ok((schema, text))
    }
}
```

Arrow's JSON inference gives the fields in name order. The grid shows
them in the file's order: as their keys first appear in the first line,
then any the first line lacks, in Arrow's order. A key is found as itself
in quotes followed by a colon, which inside a JSON string can't occur
unescaped. Only the first megabyte is looked at. A key of a nested object
comes after its parent's, so it can't move a field ahead of where its own
key stands.

```rust
fn in_file_order(schema: Schema, file: &File) -> Result<Schema> {
    let mut first = String::new();
    let mut lines = BufReader::new(file.take(1 << 20));
    while first.trim().is_empty() {
        first.clear();
        if lines.read_line(&mut first)? == 0 {
            break;
        }
    }
    let at = |name: &str| {
        let quoted = serde_json::to_string(name).unwrap_or_default();
        first
            .match_indices(quoted.as_str())
            .map(|(i, _)| i)
            .find(|&i| first[i + quoted.len()..].trim_start().starts_with(':'))
            .unwrap_or(usize::MAX)
    };
    let mut fields: Vec<_> = schema.fields().iter().cloned().collect();
    fields.sort_by_key(|f| at(f.name()));
    Ok(Schema::new(fields))
}
```

`reach(row)` walks on from the frontier until the checkpoint of `row`'s
block is known, or the file ends. What it finds is kept only when the walk
succeeds, so a read error part-way leaves the index as it was.

```rust
impl Text {
    fn reach(&mut self, row: usize) -> Result<()> {
        let want = row / STRIDE;
        if self.done || want < self.checkpoints.len() {
            return Ok(());
        }
        let (mut rows, mut frontier, mut found) = (self.rows, self.frontier, Vec::new());
        let known = self.checkpoints.len();
        let ended = walk(&self.file, self.frontier, self.csv, |end| {
            rows += 1;
            frontier = end;
            if rows % STRIDE == 0 {
                found.push(end);
            }
            want >= known + found.len()
        })?;
        self.checkpoints.extend(found);
        (self.rows, self.frontier, self.done) = (rows, frontier, ended);
        Ok(())
    }

    fn count(&mut self) -> Result<usize> {
        self.reach(usize::MAX)?;
        Ok(self.rows)
    }
}
```

A read seeks to the checkpoint of `lo`'s block and parses up to `hi - lo`
rows from there with the file's schema. A CSV block that doesn't parse with
the inferred types (a column that looked like integers in the sample and
holds a word further down) is parsed again with every column as text, so it
still shows, as the file has it. A block that doesn't parse either way (a
row with too few fields, a truncated line) is an error for the rows in it.

```rust
impl Text {
    fn read(&mut self, lo: usize, hi: usize) -> Result<Window> {
        self.reach(lo)?;
        let Some(&offset) = self.checkpoints.get(lo / STRIDE) else {
            return Ok(Window { start: self.rows, batches: Vec::new(), at_end: true });
        };
        let want = hi - lo;
        let batches = match self.decode(offset, want, &self.schema.clone()) {
            Err(_) if self.csv => self.decode(offset, want, &self.typeless.clone())?,
            other => other?,
        };
        let got: usize = batches.iter().map(RecordBatch::num_rows).sum();
        Ok(Window { start: lo, batches, at_end: got < want })
    }

    fn decode(&mut self, offset: u64, want: usize, schema: &SchemaRef) -> Result<Vec<RecordBatch>> {
        self.file.seek(SeekFrom::Start(offset))?;
        let reader: Box<dyn Iterator<Item = std::result::Result<RecordBatch, ArrowError>>> = if self.csv {
            let format = arrow_csv::reader::Format::default().with_header(false);
            Box::new(
                arrow_csv::ReaderBuilder::new(schema.clone())
                    .with_format(format)
                    .with_batch_size(want)
                    .build(&self.file)?,
            )
        } else {
            Box::new(
                arrow_json::ReaderBuilder::new(schema.clone())
                    .with_batch_size(want)
                    .build(BufReader::new(&self.file))?,
            )
        };
        let mut batches = Vec::new();
        let mut got = 0;
        for batch in reader {
            let batch = batch?;
            got += batch.num_rows();
            batches.push(batch);
            if got >= want {
                break;
            }
        }
        if got > want {
            if let Some(last) = batches.pop() {
                let keep = last.num_rows() - (got - want);
                batches.push(last.slice(0, keep));
            }
        }
        Ok(batches)
    }
}
```

### Where records end

`walk` reads from `start` and calls `each` with the offset just past every
record it finds, until `each` returns false; it returns whether it reached
the end of the file. It must find the records the readers find, or the
index would point into the middle of one:

- **CSV**, as Arrow's reader (the `csv` crate) reads it: a record ends at
  `\n` or `\r` outside quotes (so `\r\n` ends one and starts an empty one);
  a line with nothing on it is not a record; a quote opens a quoted field
  only at the start of a field, where `""` is a quote and a newline is part
  of the field; a quote anywhere else is a plain character; and the last
  record needs no line ending.
- **JSON**, one value per line: a record ends at `\n`, and a line of only
  spaces, tabs and `\r` is not one. (Two values on one line would be two
  rows to the reader and one here: newline-delimited JSON has one per
  line.)

```rust
#[derive(Clone, Copy, PartialEq)]
enum Quoting {
    Start,
    Plain,
    Quoted,
    QuoteInQuoted,
}

fn walk(file: &File, start: u64, csv: bool, mut each: impl FnMut(u64) -> bool) -> io::Result<bool> {
    let mut f = file;
    f.seek(SeekFrom::Start(start))?;
    let mut reader = BufReader::with_capacity(1 << 16, f);
    let (mut pos, mut field, mut content) = (start, Quoting::Start, false);
    loop {
        let buf = reader.fill_buf()?;
        if buf.is_empty() {
            if content {
                each(pos);
            }
            return Ok(true);
        }
        let n = buf.len();
        for (i, &byte) in buf.iter().enumerate() {
            let end_of_line = if csv {
                let (next, ends) = csv_byte(field, byte);
                field = next;
                ends
            } else {
                byte == b'\n'
            };
            if end_of_line {
                if content {
                    content = false;
                    if !each(pos + i as u64 + 1) {
                        return Ok(false);
                    }
                }
            } else if csv || !matches!(byte, b' ' | b'\t' | b'\r') {
                content = true;
            }
        }
        reader.consume(n);
        pos += n as u64;
    }
}

fn csv_byte(field: Quoting, byte: u8) -> (Quoting, bool) {
    match (field, byte) {
        (Quoting::Quoted, b'"') => (Quoting::QuoteInQuoted, false),
        (Quoting::Quoted, _) => (Quoting::Quoted, false),
        (_, b'\n' | b'\r') => (Quoting::Start, true),
        (_, b',') => (Quoting::Start, false),
        (Quoting::Start | Quoting::QuoteInQuoted, b'"') => (Quoting::Quoted, false),
        _ => (Quoting::Plain, false),
    }
}
```

## Parquet

`ParquetFile` holds the file, its footer as Arrow's reader parsed it, and
`starts`: the first row of every row group, then the total. The footer
fixes the schema, Arrow's types for Parquet's (a date column is a date).

```rust
struct ParquetFile {
    file: File,
    meta: ArrowReaderMetadata,
    starts: Vec<usize>,
}

impl ParquetFile {
    fn open(file: File) -> Result<(SchemaRef, ParquetFile)> {
        let options = ArrowReaderOptions::new().with_offset_index_policy(PageIndexPolicy::Optional);
        let meta = ArrowReaderMetadata::load(&file, options)?;
        let mut starts = vec![0];
        let mut total = 0usize;
        for group in meta.metadata().row_groups() {
            let rows = usize::try_from(group.num_rows()).or_else(|_| error("a row group has a negative row count"))?;
            total = total.checked_add(rows).map_or_else(|| error("the row count overflows"), Ok)?;
            starts.push(total);
        }
        let schema = meta.schema().clone();
        Ok((schema, ParquetFile { file, meta, starts }))
    }

    fn total(&self) -> usize {
        self.starts.last().copied().unwrap_or(0)
    }
}
```

The groups holding rows `lo` to `hi` are those that start before `hi`, from
the last one starting at or before `lo`.

```rust
impl ParquetFile {
    fn read(&mut self, lo: usize, hi: usize) -> Result<Window> {
        let total = self.total();
        if lo >= total {
            return Ok(Window { start: total, batches: Vec::new(), at_end: true });
        }
        let groups = self.starts.len() - 1;
        let first = self.starts[..groups].partition_point(|&s| s <= lo).saturating_sub(1);
        let chosen: Vec<usize> = (first..groups).take_while(|&g| self.starts[g] < hi).collect();
        let reader = ParquetRecordBatchReaderBuilder::new_with_metadata(self.file.try_clone()?, self.meta.clone())
            .with_row_groups(chosen)
            .with_offset(lo - self.starts[first])
            .with_limit(hi - lo)
            .with_batch_size(hi - lo)
            .build()?;
        let batches = reader.collect::<std::result::Result<Vec<_>, _>>()?;
        Ok(Window { start: lo, batches, at_end: hi >= total })
    }
}
```

## Arrow IPC

`IpcFile` holds Arrow's file reader, which seeks to a record batch by its
number, and `starts`: the first row of every batch, then the total.

```rust
struct IpcFile {
    reader: arrow_ipc::reader::FileReader<BufReader<File>>,
    starts: Vec<usize>,
}

impl IpcFile {
    fn open(mut file: File) -> Result<(SchemaRef, IpcFile)> {
        let lengths = batch_lengths(&mut file)?;
        file.seek(SeekFrom::Start(0))?;
        let reader = arrow_ipc::reader::FileReader::try_new_buffered(file, None)?;
        if reader.num_batches() != lengths.len() {
            return error("the Arrow file's footer disagrees with itself");
        }
        let mut starts = vec![0];
        let mut total = 0usize;
        for rows in lengths {
            total = total.checked_add(rows).map_or_else(|| error("the row count overflows"), Ok)?;
            starts.push(total);
        }
        Ok((reader.schema(), IpcFile { reader, starts }))
    }

    fn total(&self) -> usize {
        self.starts.last().copied().unwrap_or(0)
    }

    fn read(&mut self, lo: usize, hi: usize) -> Result<Window> {
        let total = self.total();
        if lo >= total {
            return Ok(Window { start: total, batches: Vec::new(), at_end: true });
        }
        let count = self.starts.len() - 1;
        let first = self.starts[..count].partition_point(|&s| s <= lo).saturating_sub(1);
        let mut batches = Vec::new();
        let mut last = first;
        for b in (first..count).take_while(|&b| self.starts[b] < hi) {
            self.reader.set_index(b)?;
            let batch = match self.reader.next() {
                Some(batch) => batch?,
                None => return error("the Arrow file ends early"),
            };
            if batch.num_rows() != self.starts[b + 1] - self.starts[b] {
                return error("an Arrow record batch is not the length its header says");
            }
            batches.push(batch);
            last = b;
        }
        Ok(Window { start: self.starts[first], batches, at_end: last + 1 == count })
    }
}
```

The file format (Arrow's "IPC File Format"): it starts with `ARROW1`, and
ends with the footer, its length as 4 bytes, and `ARROW1`. The footer, a
flatbuffer, lists each record batch's block: the offset of its message and
the length of the message's metadata. That metadata, after an optional
`0xFFFFFFFF` and a 4-byte length, is a flatbuffer `Message` whose header
holds the batch's length in rows. Arrow's flatbuffer readers check what
they read, and every offset and length here is checked against the file,
so a bad file is an error.

```rust
fn batch_lengths(file: &mut File) -> Result<Vec<usize>> {
    let size = file.metadata()?.len();
    let mut magic = [0u8; 6];
    if size < 16 || file.read_exact(&mut magic).is_err() || &magic != b"ARROW1" {
        return error("not an Arrow IPC file");
    }
    let mut tail = [0u8; 10];
    file.seek(SeekFrom::Start(size - 10))?;
    file.read_exact(&mut tail)?;
    let footer_len = arrow_ipc::reader::read_footer_length(tail)? as u64;
    let footer_start = (size - 10).checked_sub(footer_len).map_or_else(|| error("the Arrow file's footer is cut off"), Ok)?;
    let footer_bytes = read_at(file, footer_start, footer_len, size)?;
    let footer = arrow_ipc::root_as_footer(&footer_bytes).map_err(|e| Error(format!("the Arrow file's footer is damaged: {e}")))?;
    let mut lengths = Vec::new();
    for block in footer.recordBatches().into_iter().flatten() {
        let offset = u64::try_from(block.offset()).or_else(|_| error("a negative offset in the Arrow footer"))?;
        let len = u64::try_from(block.metaDataLength()).or_else(|_| error("a negative length in the Arrow footer"))?;
        let meta = read_at(file, offset, len, size)?;
        let body = match meta.get(..4) {
            Some([0xFF, 0xFF, 0xFF, 0xFF]) => meta.get(8..),
            _ => meta.get(4..),
        };
        let message = body
            .and_then(|b| arrow_ipc::root_as_message(b).ok())
            .and_then(|m| m.header_as_record_batch())
            .map_or_else(|| error("an Arrow record batch's header is damaged"), Ok)?;
        lengths.push(usize::try_from(message.length()).or_else(|_| error("a negative length in an Arrow batch"))?);
    }
    Ok(lengths)
}

fn read_at(file: &mut File, offset: u64, len: u64, size: u64) -> Result<Vec<u8>> {
    if offset.checked_add(len).is_none_or(|end| end > size) {
        return error("the Arrow file is cut off");
    }
    file.seek(SeekFrom::Start(offset))?;
    let mut bytes = vec![0u8; len as usize];
    file.read_exact(&mut bytes)?;
    Ok(bytes)
}
```
