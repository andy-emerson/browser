# Table: reading a file for the grid

This module is the table viewer's reading layer (W6, D228 as the Human
ruled it on 2026-12-01: Apache Arrow's readers, not Polars; W7's sort
and filter, D253: a subset of SQL's WHERE read by `sqlparser` and run by
Arrow's kernels, no query engine). It opens one file and answers what
the grid asks of it:

- the columns, names and types, as the file gives them;
- how many rows there are;
- rows `a` to `b`, every cell as display text;
- one cell's value.

It reads four formats: CSV (a header line first; a comma, a semicolon when
that header has no comma outside quotes and at least one semicolon, or a
tab when the file is `.tsv`), Parquet, JSON (one object per line, or one
array of objects) and the Arrow IPC file format (also called Feather 2). Which of them the browser shows here by itself
is the grid's to say (`grid.md`, "Which addresses": JSON only when it
looks like a list of records, `looks_like_records`, or the user asks). Paging the grid holds no whole file in memory (see "The
memory budget"); a sort or a filter reads the table whole, and only when
it fits in the memory available (see "The whole table"). Nothing here
panics on a file: a
file is data from anywhere, so a bad, truncated or wrong-format file is an
`Error` value.

Everything here is plain Rust with no view, so it is tested directly
(`table.tests.md`, which writes its own fixtures).

```rust
use arrow_array::builder::StringBuilder;
use arrow_array::cast::AsArray;
use arrow_array::types::{TimestampMicrosecondType, TimestampMillisecondType, TimestampNanosecondType, TimestampSecondType};
use arrow_array::{Array, ArrayRef, RecordBatch, Scalar};
use arrow_buffer::{BooleanBuffer, NullBuffer};
use arrow_cast::display::{ArrayFormatter, FormatOptions};
use arrow_json::reader::{ArrayDecoder, DecoderContext, DecoderFactory, Tape, TapeElement};
use arrow_schema::{ArrowError, DataType, Field, FieldRef, Schema, SchemaRef, TimeUnit};
use parquet::arrow::arrow_reader::{ArrowReaderMetadata, ArrowReaderOptions, ParquetRecordBatchReaderBuilder};
use parquet::file::metadata::{ColumnChunkMetaData, PageIndexPolicy};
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
  `Table::open_json(file, key, stop)` opens JSON by its shape, or says
  why it can't be a table and what can (`Unfit`; "One array of
  objects"); `table.inside()` names the key of an object whose one list
  of objects it opened by itself ("What isn't a table").
  `looks_like_records(file)` is the cheap guess of whether a JSON file
  is a list of records, from its first characters ("The guess").
- `table.format()` and `table.schema()`: the format, and the columns'
  names and Arrow types.
- `table.separator()`: the separator a CSV was read with (`b','`, `b';'`
  or `b'\t'` for a `.tsv`), or `None` for JSON, Parquet and Arrow.
- `table.row_count()`: the number of rows. For Parquet and Arrow IPC this
  is in the file's footer; for CSV and JSON it is counted once, on the
  first call (see "The index").
- `table.rows(a, b)`: rows `a` to `b` (`b` excluded), each a list of cells
  as display text, a null as the empty string. At most `MAX_ROWS` rows
  come back from one call, and fewer when the rows asked for would take
  more memory than one read may hold (see "The memory budget"): the rows
  returned always start at `a` and are consecutive, so the grid asks
  again from where they stop. Only a range starting at or past the end
  (`row_count()`) is empty.
- `table.cell(row, col)`: that cell as a `Cell`, `None` for a null; a row
  or column past the end is an error.
- `table.whole()`: the whole table, read for a sort or a filter if it
  fits in the memory available now, or why not (`NotHeld`); `Whole` then
  sorts and filters it as lists of row numbers and shows rows by number
  (see "The whole table").

A value longer than `MAX_CHARS` characters is cut there for display (or
a little before, so as not to split an accented letter or a joined emoji;
see `Capped`), and `…` is added. `rows` gives the cut text; `cell` gives
the same text with `cut` set, so the grid can say the value is longer
than what it shows.

The reads take `&mut self`, since they extend the index and keep the last
rows read.

```rust
pub const MAX_ROWS: usize = 10_000;

pub const MAX_CHARS: usize = 10_000;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Cell {
    pub text: String,
    pub cut: bool,
}
```

### What the grid must do with the text

Two things are the grid's (W6's third task), not this module's, and the
page must do them:

- The text is the file's, character for character: control characters
  (a bell, an escape, a carriage return) and bidirectional overrides
  (U+202E) pass through unchanged. The page must show them without
  letting them act, as text in a text node and with each cell isolated
  for direction (`unicode-bidi: isolate` or `<bdi>`), so that one cell
  can't reorder its neighbours.
- `row_count()` on a CSV or JSON file walks the whole file the first time
  (a few hundred milliseconds for 100 MB; see the timing test), as can a
  read far down a file not yet walked, and `whole()` reads every row.
  Call them off the UI thread (the grid's reader thread, `grid.md`).

### Formats and errors

`Format::Csv` carries the separator byte the file is read with. `.tsv` is
a tab. `.csv` is a comma until opening, which may choose a semicolon from
the header (see "CSV and JSON"). JSON, Parquet and Arrow have none, and
`Table::separator` is `None` for them.

```rust
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Format {
    Csv(u8),
    Parquet,
    Ndjson,
    Ipc,
}
```

The extensions, compared without case. `.csv` is `Format::Csv(b',')` and
`.tsv` is `Format::Csv(b'\t')`. `.json`, `.ndjson` and `.jsonl`
are all JSON (`Format::Ndjson`, named for the shape it was first read
in), read by the shape the file has, whatever its extension: one object
a line, or one array of objects ("One array of objects"). JSON of any
other shape (one object over several lines, an array of numbers, a
single value) is no table, and says what it is instead (`Unfit`).

```rust
impl Format {
    pub fn from_path(path: &Path) -> Option<Format> {
        let ext = path.extension()?.to_str()?.to_ascii_lowercase();
        Some(match ext.as_str() {
            "csv" => Format::Csv(b','),
            "tsv" => Format::Csv(b'\t'),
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
nobody tried would take the browser down with it. So every call into them,
Arrow's display of a value included, goes through `guarded`, which turns a
panic into an `Error`. The table's own state changes only after a read
succeeds (see `Table::load` and `Text::reach`), so a table that caught a
panic is still usable. This needs the default `panic = "unwind"`, which
`Cargo.toml` keeps.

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

## The memory budget

One read may hold at most `BUDGET` bytes of decoded rows. Each format
checks what a read would take before it decodes, from what the file says
about itself, and reads fewer rows when the rows asked for would take more:
it starts at the first row asked for and stops before the budget. A single
row that alone would take more is an error for that read, not an abort;
the rows around it still read. A read from a row before the end never
comes back empty: it is at least that row, or the error naming it.

- **CSV and JSON:** a read first walks the bytes of its rows (see "Where
  records end") and counts their cost: the readers hold a field's text
  about twice for CSV and three times for JSON (the bytes read, the
  reader's own copy, Arrow's array), plus about 16 bytes of offsets per
  field. So one CSV line of more than 32 MB, or one JSON line of more than
  about 21 MB, is an error for its row.
- **Parquet:** the footer gives each row group's size per column: the
  uncompressed size of its pages, and, when the writer recorded it, the
  size of its text once decoded. A row group's estimate is, per column,
  the largest of those and 8 bytes a value. The estimate chooses the rows
  to read; it can be wrong, as text written with a dictionary by a writer
  that recorded no decoded size decodes to a whole dictionary value a
  row, and a page's header can claim more than the footer. So the rows
  are decoded in batches, and kept only while together they fit (see
  `decode`). Where the footer can't bound a column, a batch is sized from
  the most one row of it could take (its dictionary, at most its pages'
  size), so that what decodes at once stays within half the budget, or
  one row when a row could take more. The limits: one row is decoded
  before it is known to be too long, so a row of a list column holding
  many copies of a large dictionary value can still take more than the
  budget while it decodes; and such columns' rows are read a few at a
  time, slower than the rest.
- **Arrow IPC:** a record batch is decoded whole, so the budget is checked
  per batch: its body's length and, when compressed, the uncompressed
  length that prefixes each of its buffers. Arrow's decompression stops at
  that length, so this is an upper bound. A read takes whole batches
  while they fit; a batch that alone passes the budget is an error for its
  rows. The dictionaries, which Arrow's reader holds from opening, are
  checked against the budget at opening.

Opening reads a sample of the rows to find the columns (see "CSV and
JSON"), capped at `SAMPLE_BYTES` as well as `SAMPLE` rows, so a file whose
first row is longer than `SAMPLE_BYTES` can't be opened as JSON, nor one
whose header is longer as CSV.

```rust
pub const BUDGET: usize = 64 << 20;
```

## The table

A table is its format, its schema, where its rows come from (an Arrow
file's reader boxed, as it is much the largest), and the last rows read
(the window), kept so that the grid's next small move, or a cell
asked for in what is on screen, needs no read.

```rust
pub struct Table {
    format: Format,
    schema: SchemaRef,
    source: Source,
    window: Option<Window>,
    stop: Stop,
    inside: Option<String>,
}

enum Source {
    Text(Text),
    Parquet(ParquetFile),
    Ipc(Box<IpcFile>),
}
```

A table is opened from its path, its format the path's (`open`, or
`open_as` with a format), or from a file already open (`open_file`), for
a caller that has judged which file it is first (`grid.md`, "The
reader").

```rust
impl Table {
    pub fn open(path: &Path) -> Result<Table> {
        match Format::from_path(path) {
            Some(format) => Table::open_as(path, format),
            None => error(format!("{}: not a CSV, TSV, Parquet, JSON or Arrow file", path.display())),
        }
    }

    pub fn open_as(path: &Path, format: Format) -> Result<Table> {
        Table::open_file(File::open(path)?, format)
    }

    pub fn open_file(file: File, format: Format) -> Result<Table> {
        guarded(|| {
            let (schema, source, format) = match format {
                Format::Csv(separator) => {
                    let (schema, text) = Text::open(file, Some(separator))?;
                    let separator = text.separator;
                    (schema, Source::Text(text), Format::Csv(separator))
                }
                Format::Ndjson => {
                    return Table::open_json(file, None, &Stop::default()).map_err(|unfit| Error(unfit.message));
                }
                Format::Parquet => {
                    let (schema, parquet) = ParquetFile::open(file)?;
                    (schema, Source::Parquet(parquet), Format::Parquet)
                }
                Format::Ipc => {
                    let (schema, ipc) = IpcFile::open(file)?;
                    (schema, Source::Ipc(Box::new(ipc)), Format::Ipc)
                }
            };
            if schema.fields().is_empty() {
                return error("the file has no columns");
            }
            Ok(Table { format, schema, source, window: None, stop: Stop::default(), inside: None })
        })
    }

    pub fn format(&self) -> Format {
        self.format
    }

    pub fn separator(&self) -> Option<u8> {
        match self.format {
            Format::Csv(separator) => Some(separator),
            Format::Parquet | Format::Ndjson | Format::Ipc => None,
        }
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

## The text of a cell

Parquet and Arrow IPC store typed values, and a cell's text is Arrow's
display of its value (`arrow_cast::display`): dates as `2024-01-31`,
numbers as Rust writes them, nested values as Arrow writes them. CSV and
JSON are text already, and a cell there is the file's own text, whatever
type the column was given (see "CSV and JSON"): a CSV field as written
(`1.50` stays `1.50`, `TRUE` stays `TRUE`), a JSON string's content, and
any other JSON value as compact JSON, numbers as written.

A value Arrow can't display shows as `#error`, so that one odd value
doesn't hide the rows around it. One case is common enough to show
instead: a timestamp in a named time zone (`America/New_York`). Arrow
reads named zones only through the `chrono-tz` crate, which would add its
zone tables to the binary; without it, it reads only fixed offsets
(`+05:00`). So a timestamp whose zone Arrow can't read shows as the
instant in UTC with the zone's name after it, in the form RFC 9557 gives:
`2024-01-31T17:00:00Z[America/New_York]`.

`show` turns one batch's rows into text, a null as the empty string;
`cell` below uses `shown` for one value that isn't null. Each value is formatted under its own `catch_unwind`, so a panic in
Arrow's display of one value is `#error` for that cell only.

```rust
fn show(batch: &RecordBatch, rows: impl IntoIterator<Item = usize>, out: &mut Vec<Vec<String>>) {
    let options = FormatOptions::new();
    let columns: Vec<_> = batch.columns().iter().map(displayable).collect();
    let formatters: Vec<_> = columns
        .iter()
        .map(|(column, zone)| (column, ArrayFormatter::try_new(column.as_ref(), &options).ok(), zone.as_deref()))
        .collect();
    for i in rows {
        let row = formatters.iter().map(|(column, f, zone)| {
            if column.is_null(i) {
                String::new()
            } else {
                shown(f.as_ref(), *zone, i).text
            }
        });
        out.push(row.collect());
    }
}

fn shown(formatter: Option<&ArrayFormatter>, zone: Option<&str>, i: usize) -> Cell {
    let unreadable = || Cell { text: "#error".to_string(), cut: false };
    let Some(formatter) = formatter else { return unreadable() };
    let mut text = Capped { text: String::new(), room: MAX_CHARS, cut: false };
    let written = catch_unwind(AssertUnwindSafe(|| formatter.value(i).write(&mut text)));
    if text.cut {
        text.text.push('…');
    } else if !matches!(written, Ok(Ok(()))) {
        return unreadable();
    } else if let Some(zone) = zone {
        text.text.push_str(&format!("Z[{zone}]"));
    }
    Cell { text: text.text, cut: text.cut }
}
```

A column whose time zone Arrow can't read is given to Arrow as the same
instants with no zone, which Arrow shows as UTC, and the zone is kept to
write after them.

```rust
fn displayable(column: &ArrayRef) -> (ArrayRef, Option<Arc<str>>) {
    let DataType::Timestamp(unit, Some(zone)) = column.data_type() else {
        return (column.clone(), None);
    };
    if zone.parse::<arrow_array::timezone::Tz>().is_ok() {
        return (column.clone(), None);
    }
    let none = None::<&str>;
    let utc: ArrayRef = match unit {
        TimeUnit::Second => Arc::new(column.as_primitive::<TimestampSecondType>().clone().with_timezone_opt(none)),
        TimeUnit::Millisecond => Arc::new(column.as_primitive::<TimestampMillisecondType>().clone().with_timezone_opt(none)),
        TimeUnit::Microsecond => Arc::new(column.as_primitive::<TimestampMicrosecondType>().clone().with_timezone_opt(none)),
        TimeUnit::Nanosecond => Arc::new(column.as_primitive::<TimestampNanosecondType>().clone().with_timezone_opt(none)),
    };
    (utc, Some(zone.clone()))
}
```

`Capped` takes what Arrow writes until `MAX_CHARS` characters, then refuses
the rest, so a long value is never copied whole.

A cut that would split a character as the reader sees it (a letter from
its accent, one emoji of a joined family from the next) moves back to
before it. Which code points continue the one before is a range check,
`joins`, with no Unicode tables: the combining-mark blocks, the zero-width
joiner, variation selectors, skin tones and emoji tags. A mark outside
those blocks (most scripts' own vowel signs, say) can still be split from
its letter, and two regional indicators (a flag) can be.

```rust
struct Capped {
    text: String,
    room: usize,
    cut: bool,
}

impl std::fmt::Write for Capped {
    fn write_str(&mut self, s: &str) -> std::fmt::Result {
        if self.cut {
            return Err(std::fmt::Error);
        }
        match s.char_indices().nth(self.room) {
            None => {
                self.room -= s.chars().count();
                self.text.push_str(s);
                Ok(())
            }
            Some((at, next)) => {
                self.text.push_str(&s[..at]);
                if joins(next) || self.text.ends_with(ZWJ) {
                    while let Some(c) = self.text.pop() {
                        if !joins(c) && !self.text.ends_with(ZWJ) {
                            break;
                        }
                    }
                }
                (self.room, self.cut) = (0, true);
                Err(std::fmt::Error)
            }
        }
    }
}

const ZWJ: char = '\u{200D}';

fn joins(c: char) -> bool {
    matches!(
        c as u32,
        0x0300..=0x036F
            | 0x1AB0..=0x1AFF
            | 0x1DC0..=0x1DFF
            | 0x200D
            | 0x20D0..=0x20FF
            | 0xFE00..=0xFE0F
            | 0xFE20..=0xFE2F
            | 0x1F3FB..=0x1F3FF
            | 0xE0020..=0xE007F
            | 0xE0100..=0xE01EF
    )
}
```

`rows` and `cell` both go through the window.

```rust
impl Table {
    pub fn rows(&mut self, a: usize, b: usize) -> Result<Vec<Vec<String>>> {
        let b = b.min(a.saturating_add(MAX_ROWS));
        if a >= b {
            return Ok(Vec::new());
        }
        let window = self.load(a, b)?;
        let end = b.min(window.end());
        guarded(|| {
            let mut out = Vec::new();
            let mut first = window.start;
            for batch in &window.batches {
                let last = first + batch.num_rows();
                if a.max(first) < end.min(last) {
                    show(batch, a.max(first) - first..end.min(last) - first, &mut out);
                }
                first = last;
            }
            Ok(out)
        })
    }

    pub fn cell(&mut self, row: usize, col: usize) -> Result<Option<Cell>> {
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
        guarded(|| {
            let (column, zone) = displayable(column);
            let formatter = ArrayFormatter::try_new(column.as_ref(), &FormatOptions::new()).ok();
            Ok(Some(shown(formatter.as_ref(), zone.as_deref(), i)))
        })
    }
}
```

## The window

A read asks the source for whole blocks of `STRIDE` rows around what was
asked: from the block holding `a` to the end of the block holding `b - 1`.
So scrolling inside the same blocks reads nothing, and the text formats can
start at a block (see "The index"). The source is also given `a`: when the
blocks would pass the budget, it reads from `a` instead, as many rows as
fit. What comes back is kept as the window: the row its first batch starts
at, its batches, and whether it reached the end of the file (so a request
past the end is answered from it too).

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
                Source::Text(t) => t.read(lo, hi, a),
                Source::Parquet(p) => p.read(lo, hi, a),
                Source::Ipc(i) => i.read(lo, hi, a),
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

The memory a table holds is the index (below), one window of at most
`BUDGET` bytes of decoded rows, the readers' buffers, and for Arrow IPC the
file's dictionaries. A `Whole`, once read, is held apart from the table,
by its caller.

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
- **CSV and JSON:** there is no footer, so `Text` keeps where every
  `STRIDE`th row begins, found by walking the file's bytes once, only as
  far as rows have been asked for. A read seeks to the place before the
  first row asked for, and the reader parses from there. Counting the rows
  walks to the end once; after that, any range is one seek and at most a
  block of rows parsed before it.

The index costs 16 bytes per `STRIDE` rows for CSV and JSON (about 16 KB
for a million rows), 32 bytes per record batch for Arrow IPC, and
Parquet's footer as the reader holds it.

## CSV and JSON

`Text` is a CSV or JSON file and its index: `checkpoints[k]` is the `Mark`
(byte offset and line number) where row `k * STRIDE` begins, `rows` the
rows counted so far, `frontier` the mark just past the last row counted,
and `done` whether the walk has reached the end. `separator` is the byte
between a CSV file's fields (a comma, a semicolon or a tab); a JSON file
keeps a comma and does not use it. `text_schema` is the
file's columns with every one text, which is what the readers decode.

A file's records are its lines for CSV and newline-delimited JSON, or the
items of one JSON array (`Shape::Array`, "One array of objects" below):
the file's whole value, or the value of one key of its top-level object
(`keyed`).

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Shape {
    Csv,
    Lines,
    Array { keyed: bool },
}

struct Text {
    file: File,
    shape: Shape,
    separator: u8,
    text_schema: SchemaRef,
    checkpoints: Vec<Mark>,
    rows: usize,
    frontier: Mark,
    done: bool,
    stop: Stop,
}
```

Opening reads the column types from a sample: the first `SAMPLE` rows, or
as many whole rows as end within the first `SAMPLE_BYTES`. Arrow's CSV
inference finds integers, floats, booleans, dates (`2024-01-31`) and
timestamps, and anything else is text; its JSON inference takes the JSON
types, so a date there is a string. A column with no value in the sample
(a CSV with only its header, a JSON key always null) is text. (This is
newline-delimited JSON's sample; an array's columns and types are found
as "One array of objects" says.)

The types are what `schema()` reports, for the grid to align and, later,
sort by; they are a guess from the sample, so the rows are read as text,
never as these types. A value further down that doesn't fit its column's
type (a word in a column of numbers, a JSON object where the sample had
strings) shows as it is, and reading never fails on it. A JSON key that
isn't in the sample is not a column, and its values are not shown.

The sample's bytes that are not UTF-8 are each replaced with `�`, as a
read replaces them (see `decode`), so such a byte near the start of a file
doesn't stop it opening.

A CSV or TSV file with a NUL in its first 8 KB is binary (a Parquet or
Arrow file, an image), refused before inference reads it as text ("not
a CSV file", or "not a TSV file" for a `.tsv`: it holds binary data). A
byte order mark is skipped. In a CSV the header is the first record; the
rows begin after it. A row shorter than the header is padded with nulls
and a longer one loses its extra fields, in inference and in reading.

The separator is chosen once, here, and then used everywhere a record is
split. A `.tsv` keeps its tab. A `.csv` opened with a comma asks
`header_separator`: the header record (the first record, blank lines
skipped) is scanned with `csv_byte`, and a comma or a semicolon outside
quotes each end a field, so a quote after either one can open. No comma
there and at least one semicolon chooses a semicolon; anything else stays
a comma. The scan stops at that record's end, so a later row cannot
change it. `delimited_format` gives the byte to Arrow (`with_delimiter`)
for the sample inferred here and for each batch read later, and the walk
takes the same byte.

```rust
const SAMPLE: usize = 1000;

const SAMPLE_BYTES: u64 = 4 << 20;

fn delimited_format(separator: u8, header: bool) -> arrow_csv::reader::Format {
    arrow_csv::reader::Format::default().with_delimiter(separator).with_header(header).with_truncated_rows(true)
}

impl Text {
    fn open(mut file: File, separator: Option<u8>) -> Result<(SchemaRef, Text)> {
        let csv = separator.is_some();
        let mut head = Vec::new();
        (&mut file).take(8192).read_to_end(&mut head)?;
        if csv && head.contains(&0) {
            return error(if separator == Some(b'\t') { "not a TSV file: it holds binary data" } else { "not a CSV file: it holds binary data" });
        }
        let origin = Mark { offset: if head.starts_with(b"\xEF\xBB\xBF") { 3 } else { 0 }, line: 1 };
        let separator = match separator {
            Some(b',') => header_separator(&file, origin)?,
            other => other.unwrap_or(b','),
        };
        let (mut header, mut sample_end, mut rows) = (None, origin.offset, 0);
        let walked = walk(&file, origin, origin.offset + SAMPLE_BYTES, if csv { Shape::Csv } else { Shape::Lines }, separator, |record| {
            sample_end = record.end.offset;
            if csv && header.is_none() {
                header = Some(record.end);
            } else {
                rows += 1;
            }
            rows < SAMPLE
        })?;
        if walked == Walked::Limit && (if csv { header.is_none() } else { rows == 0 }) {
            let what = if csv { "header" } else { "first row" };
            return error(too_long_to_sample(what));
        }
        file.seek(SeekFrom::Start(origin.offset))?;
        let mut sample = Vec::new();
        (&file).take(sample_end - origin.offset).read_to_end(&mut sample)?;
        let sample = String::from_utf8_lossy(&sample);
        let sample = sample.as_bytes();
        let schema = if csv {
            let format = delimited_format(separator, true);
            format.infer_schema(sample, None)?.0
        } else {
            let schema = arrow_json::reader::infer_json_schema(sample, None)?.0;
            first_seen_order(schema, sample)
        };
        Ok(Text::made(file, if csv { Shape::Csv } else { Shape::Lines }, separator, &schema, header.unwrap_or(origin)))
    }

    fn made(file: File, shape: Shape, separator: u8, schema: &Schema, start: Mark) -> (SchemaRef, Text) {
        let as_text = |f: &FieldRef| Field::new(f.name(), DataType::Utf8, true);
        let schema = Schema::new(
            schema
                .fields()
                .iter()
                .map(|f| if f.data_type() == &DataType::Null { as_text(f) } else { f.as_ref().clone() })
                .collect::<Vec<_>>(),
        );
        let text_schema = Schema::new(schema.fields().iter().map(as_text).collect::<Vec<_>>());
        let text = Text {
            file,
            shape,
            separator,
            text_schema: Arc::new(text_schema),
            checkpoints: vec![start],
            rows: 0,
            frontier: start,
            done: false,
            stop: Stop::default(),
        };
        (Arc::new(schema), text)
    }
}
```

Arrow's JSON inference gives a line's new fields in name order (it reads
each object as a map sorted by key). The grid shows them in the order
first seen, as an array's items' are ("One array of objects"; the
Human, 2026-12-19): the first line's keys as written, then each key no
earlier line had, as the lines bring them (`first_seen_order`, each
sampled line's top-level keys read by `keys_in_order`). The sample is
already in memory, as text; a line that isn't an object gives the keys
read before its fault, and a field no line names (none, as Arrow's
fields are the lines' keys) would go last.

```rust
fn first_seen_order(schema: Schema, sample: &[u8]) -> Schema {
    let mut order = std::collections::HashMap::<String, usize>::new();
    for line in sample.split(|&b| b == b'\n') {
        for key in keys_in_order(&String::from_utf8_lossy(line)) {
            let next = order.len();
            order.entry(key).or_insert(next);
        }
    }
    let mut fields: Vec<_> = schema.fields().iter().cloned().collect();
    fields.sort_by_key(|f| order.get(f.name()).copied().unwrap_or(usize::MAX));
    Schema::new(fields)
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
        let stop = &self.stop;
        let walked = walk(&self.file, self.frontier, u64::MAX, self.shape, self.separator, |record| {
            rows += 1;
            frontier = record.end;
            if rows % STRIDE == 0 {
                found.push(record.end);
            }
            want >= known + found.len() && !(rows % STRIDE == 0 && stop.stopped())
        })?;
        self.checkpoints.extend(found);
        (self.rows, self.frontier, self.done) = (rows, frontier, walked == Walked::End);
        if !self.done && want >= self.checkpoints.len() && self.stop.stopped() {
            return error(STOPPED);
        }
        Ok(())
    }

    fn count(&mut self) -> Result<usize> {
        self.reach(usize::MAX)?;
        Ok(self.rows)
    }
}
```

A read first walks the index to the end of its blocks, `hi`, so every
record it will decode has been walked, and for JSON checked to be one
value on one line. Then `fit` walks the records from the checkpoint of
`lo`'s block, counting their cost against the budget (see "The memory
budget"); when they don't all fit, and the ones that fit end before `a`,
the read starts at `a` instead. The reader is given exactly the bytes of
the records that fit, and must find exactly that many, or the read is an
error rather than rows that might be the wrong ones.

```rust
struct Fit {
    rows: usize,
    end: u64,
    next: Mark,
    widest: u64,
    fields: u64,
    at_end: bool,
}

impl Text {
    fn read(&mut self, lo: usize, hi: usize, a: usize) -> Result<Window> {
        self.reach(hi)?;
        let past_end = Window { start: self.rows, batches: Vec::new(), at_end: true };
        let Some(&from) = self.checkpoints.get(lo / STRIDE) else {
            return Ok(past_end);
        };
        let fit = self.fit(from, hi - lo)?;
        if fit.rows == hi - lo || fit.at_end || a < lo + fit.rows {
            let batches = self.decode(from, &fit)?;
            return Ok(Window { start: lo, batches, at_end: fit.at_end });
        }
        let at = if a == lo { Some(from) } else { self.nth(from, a - lo)?.map(|record| record.end) };
        let Some(at) = at else { return Ok(past_end) };
        let fit = self.fit(at, hi - a)?;
        if fit.rows == 0 && !fit.at_end {
            return error(format!("row {a} is too long to show: it would take more than the {} MB one read may hold", BUDGET >> 20));
        }
        let batches = self.decode(at, &fit)?;
        Ok(Window { start: a, batches, at_end: fit.at_end })
    }

    fn per_byte(&self) -> u64 {
        if self.shape == Shape::Csv {
            2
        } else {
            3
        }
    }

    fn fit(&self, from: Mark, want: usize) -> Result<Fit> {
        let per_byte = self.per_byte();
        let mut fit = Fit { rows: 0, end: from.offset, next: from, widest: 0, fields: 0, at_end: false };
        let mut fields = 0;
        let walked = walk(&self.file, from, from.offset + BUDGET as u64 / per_byte, self.shape, self.separator, |record| {
            fields += record.fields;
            if per_byte * (record.end.offset - from.offset) + 16 * fields > BUDGET as u64 {
                return false;
            }
            fit.rows += 1;
            fit.end = record.end.offset;
            fit.next = record.end;
            fit.fields = fields;
            fit.widest = fit.widest.max(record.fields);
            fit.rows < want
        })?;
        fit.at_end = walked == Walked::End;
        Ok(fit)
    }

    fn nth(&self, from: Mark, n: usize) -> Result<Option<Record>> {
        let (mut seen, mut found) = (0, None);
        walk(&self.file, from, u64::MAX, self.shape, self.separator, |record| {
            seen += 1;
            if seen == n {
                found = Some(record);
            }
            seen < n
        })?;
        Ok(found)
    }
}
```

The CSV reader is told the widest record's number of fields, keeps the
file's columns and drops the rest, and pads short records with nulls
(Arrow's `truncated_rows`). Arrow names a bad CSV record by its count from
where the reader started, as "line N"; `relined` puts the file's own line
number there, where the record begins. The JSON reader decodes every
column with `AsText` (below).

Both readers refuse bytes that are not UTF-8, and refuse them for the
whole read, a block of rows. So when a read fails, `decode` reads its
bytes again, and if they are not UTF-8, replaces each bad sequence with
`�` (U+FFFD, Rust's `from_utf8_lossy`) and parses that text instead: the
rows read, and only the bad field shows `�`. Bytes are replaced, never
dropped, and only bytes from `0x80` up are, never the quotes, commas,
brackets and line ends the walk counts records by, so the text holds the
records the index counted and the reader must still find exactly that
many. The index stays in the file's bytes; the replaced text lives only
for the read. A `�` takes three bytes where the bad bytes took as few as
one, so the text's cost is checked against the budget again before it is
made; when it would pass, the whole read is that error, every row of it
(`fit` measured the file's bytes, and a block of mostly bad bytes is
rare enough not to fit again). A read that fails for any
other reason, or whose bytes are UTF-8, keeps the reader's error.

```rust
impl Text {
    fn decode(&self, from: Mark, fit: &Fit) -> Result<Vec<RecordBatch>> {
        if fit.rows == 0 {
            return Ok(Vec::new());
        }
        let mut file = &self.file;
        file.seek(SeekFrom::Start(from.offset))?;
        let failed = match self.parse(BufReader::new(file.take(fit.end - from.offset)), from, fit) {
            Err(e) => e,
            read => return read,
        };
        let mut bytes = Vec::new();
        file.seek(SeekFrom::Start(from.offset))?;
        file.take(fit.end - from.offset).read_to_end(&mut bytes)?;
        if std::str::from_utf8(&bytes).is_ok() {
            return Err(failed);
        }
        let replaced: usize = bytes
            .utf8_chunks()
            .map(|c| c.valid().len() + if c.invalid().is_empty() { 0 } else { '\u{FFFD}'.len_utf8() })
            .sum();
        if self.per_byte() * replaced as u64 + 16 * fit.fields > BUDGET as u64 {
            return error(format!(
                "these rows are too long to show: with their bytes that are not UTF-8 replaced, they would take more than the {} MB one read may hold",
                BUDGET >> 20
            ));
        }
        let text = String::from_utf8_lossy(&bytes).into_owned();
        drop(bytes);
        self.parse(text.as_bytes(), from, fit)
    }

    fn parse(&self, bytes: impl BufRead, from: Mark, fit: &Fit) -> Result<Vec<RecordBatch>> {
        let columns = self.text_schema.fields().len();
        let batches = if self.shape == Shape::Csv {
            let extra = (columns..fit.widest as usize).map(|k| Field::new(format!("extra {k}"), DataType::Utf8, true));
            let wide: Vec<Field> = self.text_schema.fields().iter().map(|f| f.as_ref().clone()).chain(extra).collect();
            arrow_csv::ReaderBuilder::new(Arc::new(Schema::new(wide)))
                .with_format(delimited_format(self.separator, false))
                .with_projection((0..columns).collect())
                .with_batch_size(fit.rows)
                .build_buffered(bytes)?
                .collect::<std::result::Result<Vec<_>, _>>()
                .map_err(|e| self.relined(from, e))?
        } else {
            let reader = arrow_json::ReaderBuilder::new(self.text_schema.clone())
                .with_decoder_factory(Arc::new(AsText))
                .with_batch_size(fit.rows);
            match self.shape {
                Shape::Array { .. } => reader.with_flatten(true).build((&b"["[..]).chain(bytes).chain(&b"]"[..]))?.collect::<std::result::Result<Vec<_>, _>>()?,
                _ => reader.build(bytes)?.collect::<std::result::Result<Vec<_>, _>>()?,
            }
        };
        if batches.iter().map(RecordBatch::num_rows).sum::<usize>() != fit.rows {
            return error("the rows read don't match the file's index (has the file changed?)");
        }
        Ok(batches)
    }

    fn relined(&self, from: Mark, e: ArrowError) -> Error {
        let message = e.to_string();
        let Some(at) = message.find("line ").map(|i| i + "line ".len()) else { return Error(message) };
        let digits = message[at..].bytes().take_while(u8::is_ascii_digit).count();
        let line = message[at..at + digits].parse().ok().and_then(|n| self.nth(from, n).ok().flatten());
        match line {
            Some(record) => Error(format!("{}{}{}", &message[..at], record.line, &message[at + digits..])),
            None => Error(message),
        }
    }
}
```

`AsText` makes Arrow's JSON reader give each value as text: a string's
content, and anything else as compact JSON, with numbers as the file
wrote them. The tape lists a nested value's parts in order, so writing it
out is one loop with a stack of the objects and lists it is inside, and
no recursion however deep it nests. Arrow's tape gives `I64`, `I32`, `F64`
and `F32` only for values it was handed as Rust values, never for bytes
read from a file, so they are an error here.

```rust
#[derive(Debug)]
struct AsText;

impl DecoderFactory for AsText {
    fn make_default_decoder(
        &self,
        _ctx: &DecoderContext,
        field: &FieldRef,
        _is_nullable: bool,
    ) -> std::result::Result<Option<Box<dyn ArrayDecoder>>, ArrowError> {
        Ok(match field.data_type() {
            DataType::Utf8 => Some(Box::new(AsText)),
            _ => None,
        })
    }
}

impl ArrayDecoder for AsText {
    fn decode(&mut self, tape: &Tape<'_>, pos: &[u32]) -> std::result::Result<ArrayRef, ArrowError> {
        let mut out = StringBuilder::new();
        let mut json = String::new();
        for &p in pos {
            match tape.get(p) {
                TapeElement::Null => out.append_null(),
                TapeElement::String(s) => out.append_value(tape.get_string(s)),
                _ => {
                    json.clear();
                    write_json(tape, p, &mut json)?;
                    out.append_value(&json);
                }
            }
        }
        Ok(Arc::new(out.finish()))
    }
}

fn write_json(tape: &Tape<'_>, p: u32, out: &mut String) -> std::result::Result<(), ArrowError> {
    let last = match tape.get(p) {
        TapeElement::StartObject(end) | TapeElement::StartList(end) => end,
        _ => p,
    };
    let mut inside: Vec<(bool, usize)> = Vec::new();
    for at in p..=last {
        let element = tape.get(at);
        if !matches!(element, TapeElement::EndObject(_) | TapeElement::EndList(_)) {
            if let Some((object, n)) = inside.last_mut() {
                out.push_str(match (*object, *n) {
                    (_, 0) => "",
                    (true, n) if n % 2 == 1 => ":",
                    _ => ",",
                });
                *n += 1;
            }
        }
        match element {
            TapeElement::StartObject(_) => {
                out.push('{');
                inside.push((true, 0));
            }
            TapeElement::StartList(_) => {
                out.push('[');
                inside.push((false, 0));
            }
            TapeElement::EndObject(_) | TapeElement::EndList(_) => {
                out.push(if inside.pop().is_some_and(|(object, _)| object) { '}' } else { ']' });
            }
            TapeElement::String(s) => out.push_str(&serde_json::to_string(tape.get_string(s)).unwrap_or_default()),
            TapeElement::Number(s) => out.push_str(tape.get_string(s)),
            TapeElement::True => out.push_str("true"),
            TapeElement::False => out.push_str("false"),
            TapeElement::Null => out.push_str("null"),
            _ => return Err(tape.error(at, "a JSON value read from text")),
        }
    }
    Ok(())
}
```

### Where records end

`walk` reads from a mark and calls `each` with every record it finds,
until `each` returns false (`Stopped`, even for the file's last record:
`fit` refuses a last record over the budget this way, and must not be
told the walk reached the end), the file ends (`End`), or it
reaches the byte offset `limit` (`Limit`, so that a very long record
doesn't hold up a walk that only wants the start of the file). A record
is where it ends (the mark just past it), the line its content starts on,
and how many fields it has. The walk must find the records the readers
find, or the index would point into the middle of one:

- **CSV**, as Arrow's reader (the `csv` crate) reads it: a record ends at
  `\n` or `\r` outside quotes (so `\r\n` ends one and starts an empty one);
  a line with nothing on it is not a record; a quote opens a quoted field
  only at the start of a field, where `""` is a quote and a newline is part
  of the field; a quote anywhere else is a plain character; the separator
  outside quotes ends a field (`Kind::Comma` is that separator, a comma, a
  semicolon or a tab); and the last record needs no line ending.
  Lines are counted at `\r`, `\n` and `\r\n`.
- **JSON**, one value per line: a record ends at `\n`, and a line of only
  spaces, tabs and `\r` is not one. Every other line must hold exactly one
  object, whole: `Json` follows the brackets and strings on the line, and
  a line that ends inside an object or a string, holds a second value, or
  holds anything but an object is the error "not newline-delimited JSON
  (line N)". Without this check, Arrow's reader, which doesn't care about
  lines, would read a pretty-printed object as one row where the index
  counted several, and every row after it would be the wrong one. A
  record's fields are its commas and colons, a measure of its size.
  Lines are counted at `\n`.
- **A JSON array's items** are walked by `walk_array` ("Walking an
  array", under "One array of objects").

The loop takes the bytes that change nothing (inside a CSV field or a
JSON string, or inside a JSON object and not a bracket) on a short path
first, skipping a run of bytes that are no punctuation at all, and in a
plain CSV field not the separator either, in one
step, since they are most of a file and the
walk is what counting the rows costs. For the same reason the loop is
compiled once for each format (`walk_as`), so it doesn't ask which one at
every byte. The separator is an argument of that one loop.

Lines are numbered from 1 at the start of the file, and a mark carries the
line number of the byte it points at, so a walk from a checkpoint numbers
lines as a walk from the start would. A `\r\n` split by a checkpoint is
one line end because a walk looks at the byte before where it starts.

`header_separator` reads from the mark, at most `SAMPLE_BYTES`, and stops
at the first record's end. It asks `csv_byte` twice, once for a comma and
once for a semicolon, and either one outside quotes ends the field, so
the quote state is the one a reader of either separator would be in. A
semicolon counts only then, and a comma likewise. The record's end is a
newline outside those quotes, which also skips a blank line before the
header; bytes after that end are not looked at. No comma and at least one
semicolon chooses a semicolon. A tab is never chosen here.

```rust
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Mark {
    offset: u64,
    line: u64,
}

struct Record {
    end: Mark,
    line: u64,
    fields: u64,
}

#[derive(Debug, PartialEq, Eq)]
enum Walked {
    Stopped,
    End,
    Limit,
}

fn walk(file: &File, from: Mark, limit: u64, shape: Shape, separator: u8, each: impl FnMut(Record) -> bool) -> Result<Walked> {
    match shape {
        Shape::Csv => walk_as::<true>(file, from, limit, separator, each),
        Shape::Lines => walk_as::<false>(file, from, limit, separator, each),
        Shape::Array { keyed } => walk_array(file, from, limit, keyed, each),
    }
}

fn walk_as<const CSV: bool>(file: &File, from: Mark, limit: u64, separator: u8, mut each: impl FnMut(Record) -> bool) -> Result<Walked> {
    let csv = CSV;
    let mut f = file;
    let mut before = [0u8];
    if from.offset > 0 {
        f.seek(SeekFrom::Start(from.offset - 1))?;
        f.read_exact(&mut before)?;
    } else {
        f.seek(SeekFrom::Start(0))?;
    }
    let mut reader = BufReader::with_capacity(1 << 16, f.take(limit.saturating_sub(from.offset).saturating_add(1)));
    let (mut pos, mut line, mut prev) = (from.offset, from.line, before[0]);
    let (mut field, mut json) = (Quoting::Start, Json::default());
    let (mut content, mut first, mut fields) = (false, line, 0);
    loop {
        let buf = reader.fill_buf()?;
        if buf.is_empty() {
            if content {
                if !csv && !json.complete() {
                    return not_ndjson(line);
                }
                if !each(Record { end: Mark { offset: pos, line }, line: first, fields: fields + 1 }) {
                    return Ok(Walked::Stopped);
                }
            }
            return Ok(Walked::End);
        }
        let n = buf.len();
        let within = usize::try_from(limit.saturating_sub(pos)).map_or(n, |room| n.min(room));
        let mut i = 0;
        while i < within {
            let byte = buf[i];
            i += 1;
            let plain = |b: &u8| !matches!(b, b'"' | b',' | b':' | b'{' | b'}' | b'[' | b']' | b'\\' | b'\n' | b'\r');
            if csv {
                match field {
                    Quoting::Quoted => {
                        match byte {
                            b'"' => field = Quoting::QuoteInQuoted,
                            b'\r' => line += 1,
                            b'\n' if prev != b'\r' => line += 1,
                            _ => {}
                        }
                        i += buf[i..within].iter().take_while(|b| plain(b)).count();
                        prev = buf[i - 1];
                        continue;
                    }
                    Quoting::Plain if byte != separator && !matches!(byte, b'\n' | b'\r') => {
                        i += buf[i..within].iter().take_while(|b| plain(b) && **b != separator).count();
                        prev = buf[i - 1];
                        continue;
                    }
                    _ => {}
                }
            } else if json.string {
                match byte {
                    _ if json.escape => json.escape = false,
                    b'\\' => json.escape = true,
                    b'"' => json.string = false,
                    b'\n' => return not_ndjson(line),
                    _ => {}
                }
                if json.string && !json.escape {
                    i += buf[i..within].iter().take_while(|b| plain(b)).count();
                }
                continue;
            } else if json.depth > 0 {
                match byte {
                    b'"' => {
                        json.string = true;
                        continue;
                    }
                    b',' | b':' => {
                        fields += 1;
                        continue;
                    }
                    b'{' | b'}' | b'[' | b']' | b'\n' => {}
                    _ => {
                        i += buf[i..within].iter().take_while(|b| plain(b)).count();
                        continue;
                    }
                }
            }
            let ends = if csv {
                let (next, kind) = csv_byte(field, byte, separator);
                field = next;
                fields += u64::from(kind == Kind::Comma);
                kind == Kind::End
            } else if byte == b'\n' {
                if !json.complete() {
                    return not_ndjson(line);
                }
                true
            } else if json.byte(byte) {
                false
            } else {
                return not_ndjson(line);
            };
            let here = line;
            if (byte == b'\n' && !(csv && prev == b'\r')) || (csv && byte == b'\r') {
                line += 1;
            }
            prev = byte;
            if ends {
                if content {
                    let record = Record { end: Mark { offset: pos + i as u64, line }, line: first, fields: fields + 1 };
                    if !each(record) {
                        return Ok(Walked::Stopped);
                    }
                }
                (content, fields, json) = (false, 0, Json::default());
            } else if !content && (csv || !matches!(byte, b' ' | b'\t' | b'\r')) {
                (content, first) = (true, here);
            }
        }
        if within < n {
            return Ok(Walked::Limit);
        }
        reader.consume(n);
        pos += n as u64;
    }
}

fn not_ndjson<T>(line: u64) -> Result<T> {
    error(format!("not newline-delimited JSON (line {line})"))
}

#[derive(Clone, Copy, PartialEq)]
enum Quoting {
    Start,
    Plain,
    Quoted,
    QuoteInQuoted,
}

#[derive(PartialEq)]
enum Kind {
    End,
    Comma,
    Other,
}

fn csv_byte(field: Quoting, byte: u8, separator: u8) -> (Quoting, Kind) {
    match (field, byte) {
        (Quoting::Quoted, b'"') => (Quoting::QuoteInQuoted, Kind::Other),
        (Quoting::Quoted, _) => (Quoting::Quoted, Kind::Other),
        (_, b'\n' | b'\r') => (Quoting::Start, Kind::End),
        _ if byte == separator => (Quoting::Start, Kind::Comma),
        (Quoting::Start | Quoting::QuoteInQuoted, b'"') => (Quoting::Quoted, Kind::Other),
        _ => (Quoting::Plain, Kind::Other),
    }
}

fn header_separator(file: &File, origin: Mark) -> Result<u8> {
    let mut f = file;
    f.seek(SeekFrom::Start(origin.offset))?;
    let mut reader = BufReader::new(f.take(SAMPLE_BYTES));
    let (mut field, mut content, mut comma, mut semi) = (Quoting::Start, false, false, false);
    let mut buf = [0u8; 8192];
    'scan: loop {
        let n = reader.read(&mut buf)?;
        if n == 0 {
            break;
        }
        for &byte in &buf[..n] {
            let (next, kind) = csv_byte(field, byte, b',');
            let semicolon = csv_byte(field, byte, b';').1 == Kind::Comma;
            if kind == Kind::End {
                if content {
                    break 'scan;
                }
                field = Quoting::Start;
                continue;
            }
            comma |= kind == Kind::Comma;
            semi |= semicolon;
            field = if kind == Kind::Comma || semicolon { Quoting::Start } else { next };
            content = true;
        }
    }
    Ok(if !comma && semi { b';' } else { b',' })
}
```

`Json` is the state of one line: how deep in brackets, whether in a string
(and just after a backslash there), and whether the line's one object has
ended. The walk follows strings and separators itself and hands `byte`
the rest: a bracket, or any byte outside the object; it says whether the
line can still be one object. This checks the structure only; Arrow's reader checks the rest, so a
line that passes here and is still bad JSON is the reader's error for its
rows.

```rust
#[derive(Default)]
struct Json {
    depth: u64,
    string: bool,
    escape: bool,
    ended: bool,
}

impl Json {
    fn byte(&mut self, byte: u8) -> bool {
        match byte {
            b' ' | b'\t' | b'\r' if self.depth == 0 => true,
            _ if self.depth == 0 && (self.ended || byte != b'{') => false,
            b'{' | b'[' => {
                self.depth += 1;
                true
            }
            b'}' | b']' => {
                self.depth -= 1;
                self.ended = self.depth == 0;
                true
            }
            _ => true,
        }
    }

    fn complete(&self) -> bool {
        self.depth == 0
    }
}
```

## One array of objects

The JSON most often meant as a table is not one object a line but one
array of objects, often pretty-printed over many lines:

```json
[
  {"id": 1, "name": "Ben B.", "team": "Build", "score": 91.1},
  {"id": 2, "name": "Ada K.", "team": "Run", "remote": true}
]
```

`Table::open_json` opens a JSON file by its shape, read from its first
byte that isn't whitespace (after a byte order mark):

- `[` whose first item is an object: one row for each item. The records
  are the array's items (`Shape::Array`), walked by `walk_array` as a
  line is by `walk`, so the index, the paging, the memory budget and the
  whole read are the same as for newline-delimited JSON.
- `{`: one object whose one key holds an array of objects: that array,
  the object's list of records (below). Otherwise newline-delimited JSON
  (`Text::open`, "CSV and JSON"); if it is not, and the object does not
  end on its first line, it is one object, which is no table (below).
- Anything else is no table (below).

The columns are every key of the sampled items (the first `SAMPLE`
items, or those that end within `SAMPLE_BYTES`), in the order first
seen: the first item's keys in its order, then each key no earlier item
had, in the order the items bring them. The types are Arrow's
inference from the same items, as newline-delimited JSON's are, and are
only the grid's guess for aligning, sorting and filtering: the
cells are read as text (`AsText`), so a nested object or list is its
compact JSON, and a number is as the file wrote it. A number too large
for a float (`1e400`) or nesting deeper than `serde_json` follows (128)
can't be given to Arrow's inference: that item is left out of the
inference (its keys are still columns; a column with no other value is
text), and its cells still show as written. A sampled item that isn't
valid JSON is no table (below); one past the sample is the reader's
error for its rows, as a bad line of newline-delimited JSON is.

The reader is given the bytes of the items a read takes, which start
after the array's `[` or after an item's `}`, so they begin with the
whitespace and comma between items; Arrow's reader is given them inside
`[` and `]` and told to make each item of a top-level array a row
(`with_flatten`), which skips the commas. No second copy of the file is
made: the bytes go to the reader as they are read, as for one object a
line.

The memory budget and the whole read's estimate count an item's bytes
as they count a line's ("The memory budget"; "The whole table"): the
whitespace of a pretty-printed file is in the bytes counted and not in
what the reader holds, so both stay upper bounds and are only looser
("What the bound costs" measures how much).

### What isn't a table

A JSON file that can't be a table is not refused bare (the Human's
principle, solve loudly, 2026-12-09): `Unfit` says what the file is and
what would make it one, for the grid to show with its way forward
(`grid.md`, "The replies"): open it as text, always, and, for an object
whose keys hold arrays of objects, open one of them as the table
(`keys`, in the object's order, at most `MAX_KEYS`).

The best guess comes first (the Human, 2026-12-19): an object, on one
line or over many, with exactly one top-level key holding an array of
objects opens that array as the table (`inside`), and `table.inside()`
names the key, for the grid to say once what it shows. With two or more
such keys the guess would be a pick, so the file is no table and offers
each. An object on one line that newline-delimited JSON reads as one row
counts as such an object only when it is the whole file (`one_line`):
the scan of a real newline-delimited file stops where its second line
starts. A key the user chose (`open_json` with a key) is not named
again.

- an empty file, or one of only whitespace;
- an empty array: no rows to show;
- an array whose first item isn't an object (an array of numbers,
  strings, arrays, booleans or nulls);
- one object spread over lines, with no key, or two or more keys, that
  hold an array whose first item is an object (the keys are offered);
- one object on one line, the whole file, with two or more such keys
  (one with none is newline-delimited JSON's one row);
- a single string, number, boolean or null;
- not JSON: a first byte that starts no JSON value, an object the file
  ends inside, or a sampled item that isn't valid JSON, with the line;
- an array whose walk over the sample fails (`walk_array`): a later item
  that isn't an object, a missing comma or one before the `]`, anything
  after the array, a line break inside a string, an end of file inside
  the array, with the line. Past the sample such a fault is the walk's
  error for the count and the reads that reach it, as a bad line of
  newline-delimited JSON is;
- one object on one line, longer than `SAMPLE_BYTES` (4 MB), too long to
  sample as a row, with two or more keys that hold an array of objects:
  the reason, and the keys, which open as any object's do. With exactly
  one such key it opens (an `{"data": [...]}` written on one line); with
  none, the reason alone;
- newline-delimited JSON that isn't (its first object ends on its first
  line, and a later line isn't one object): the walk's error, "not
  newline-delimited JSON (line N)";
- objects with no keys at all: no columns to show.

An object is read through by `scan_object`, without holding it: its
top-level keys are followed, and a key whose value is `[` followed by `{`
is one that can open. The scan goes to the object's end, and past it to
the end of the file, so that "one object" is said only of a file that is
one; it checks the table's `Stop` each megabyte, as the estimate's byte
scan does, so a page closed while a large file is scanned stops it.

`Table::open_json` with a key opens that key's array: the object is
scanned to the key, and the array read from there, its walk ending at
its `]` (`keyed`). What follows that `]` in the object is not checked
when a key opens: the scan that offered the key read the object
through, and a file changed since is read as it is now, its fault, if
any, found only by a later open as a whole.

```rust
pub const MAX_KEYS: usize = 20;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Unfit {
    pub message: String,
    pub keys: Vec<String>,
}

impl Unfit {
    fn says(message: impl Into<String>) -> Unfit {
        Unfit { message: message.into(), keys: Vec::new() }
    }
}

impl From<Error> for Unfit {
    fn from(e: Error) -> Unfit {
        Unfit::says(e.0)
    }
}

impl From<io::Error> for Unfit {
    fn from(e: io::Error) -> Unfit {
        Unfit::says(e.to_string())
    }
}

impl Table {
    pub fn open_json(file: File, key: Option<&str>, stop: &Stop) -> std::result::Result<Table, Unfit> {
        let (schema, text, inside) = guarded(|| Ok(json_text(file, key, stop)))??;
        if schema.fields().is_empty() {
            return Err(Unfit::says("Its objects have no keys, so there are no columns to show."));
        }
        Ok(Table { format: Format::Ndjson, schema, source: Source::Text(text), window: None, stop: Stop::default(), inside })
    }

    pub fn inside(&self) -> Option<&str> {
        self.inside.as_deref()
    }
}
```

`json_text` gives the schema, the text and the key opened by the best
guess (`Opened`).

```rust
type Opened = (SchemaRef, Text, Option<String>);

fn json_text(file: File, key: Option<&str>, stop: &Stop) -> std::result::Result<Opened, Unfit> {
    let mut start = Mark { offset: 0, line: 1 };
    let mut bom = [0u8; 3];
    let mut f = &file;
    f.seek(SeekFrom::Start(0))?;
    if f.read(&mut bom)? == 3 && bom == *b"\xEF\xBB\xBF" {
        start.offset = 3;
    }
    let Some((byte, at)) = next_byte(&file, start)? else {
        return Err(Unfit::says("It is empty: there is no JSON value in it."));
    };
    if let Some(key) = key {
        let found = match byte {
            b'{' => scan_object(&file, at, Some(key), stop)?.found,
            _ => None,
        };
        let Some(open) = found else {
            return Err(Unfit::says(format!("Its key {} no longer holds an array of objects (has the file changed?)", quoted(key))));
        };
        return Ok(with(array_text(file, open, true)?, None));
    }
    match byte {
        b'[' => {
            let open = Mark { offset: at.offset + 1, line: at.line };
            match next_byte(&file, open)? {
                Some((b'{', _)) => Ok(with(array_text(file, open, false)?, None)),
                Some((b']', _)) => Err(Unfit::says("It holds an empty array: there are no rows to show.")),
                Some((b, item)) => match kind(b) {
                    Some((_, kinds)) => Err(Unfit::says(format!(
                        "It holds an array of {kinds}, not of objects: a table needs an array with one object for each row."
                    ))),
                    None => Err(not_json(item.line, "its array's first item starts no JSON value")),
                },
                None => Err(not_json(at.line, "it ends inside its array")),
            }
        }
        b'{' => match Text::open(file.try_clone()?, None) {
            Ok(opened) => match one_line(&file, at, stop)? {
                Some(keys) if !keys.is_empty() => inside(file, at, keys, "It holds one JSON object, not rows of data.", stop),
                _ => Ok(with(opened, None)),
            },
            Err(lines) => match one_object(&file, at, lines, stop) {
                unfit if unfit.keys.len() == 1 => inside(file, at, unfit.keys, &unfit.message, stop),
                unfit => Err(unfit),
            },
        },
        b => Err(match kind(b) {
            Some((one, _)) => Unfit::says(format!(
                "It holds just {one}, not rows of data: a table needs an array of objects, or one object on each line."
            )),
            None => not_json(at.line, "its first character starts no JSON value"),
        }),
    }
}

```

`with` names the key a text was opened on by the guess, or none.
`one_line` says whether the object at `at` is the whole file, on its
first line, and gives its keys holding arrays of objects. `inside`
opens the one such key's array, naming it; with more than one it is
`Unfit` with `why` (what the file is) and the offer.

```rust
fn with((schema, text): (SchemaRef, Text), inside: Option<String>) -> Opened {
    (schema, text, inside)
}

fn one_line(file: &File, at: Mark, stop: &Stop) -> std::result::Result<Option<Vec<String>>, Unfit> {
    let object = scan_object(file, at, None, stop)?;
    Ok((object.end_line == at.line && object.more.is_none()).then_some(object.keys))
}

fn inside(file: File, at: Mark, keys: Vec<String>, why: &str, stop: &Stop) -> std::result::Result<Opened, Unfit> {
    let [key] = keys.as_slice() else {
        let message = format!("{why} {}", offer(&keys));
        return Err(Unfit { message, keys });
    };
    let Some(open) = scan_object(&file, at, Some(key), stop)?.found else {
        return Err(Unfit::says(format!("Its key {} no longer holds an array of objects (has the file changed?)", quoted(key))));
    };
    Ok(with(array_text(file, open, true)?, Some(key.clone())))
}

```

### The guess

`looks_like_records` is the guess the browser opens a JSON file by (the
Human, 2026-12-19): a list of records opens in the grid, and so does an
object holding one (`holds_one_list`, below); anything else as text. It
reads the file's first `GUESS_BYTES` (64 KB) once and looks
at its first two bytes that aren't JSON's whitespace, after a byte order
mark: `[` then `{`, the start of an array whose first item is an object.
It reads no item whole, so a file whose items break later is still
guessed a table and then says what is wrong ("What isn't a table").
Leading whitespace past 64 KB is no list. Newline-delimited JSON is not
guessed a table: telling a first line that is one object from the first
line of an object over many needs that line read whole, up to
`SAMPLE_BYTES`, which isn't cheap; it opens as text, and Open as Table
reads it.

`holds_one_list` is the guess's second half, for a file starting with
`{` (after a byte order mark and whitespace): the object is read through
by `scan_object`, streamed and holding no more than its keys, the
table's `Stop` checked each megabyte; exactly one top-level key holding
an array of objects, and nothing after the object, is a list of records
wrapped in an object (`{"data": [...]}`), which opens as that list
("What isn't a table"). Two or more such keys, none, a fault, or more
after the object (newline-delimited JSON's second line, where the scan
stops) are not: the file opens as text, and Open as Table offers the
keys there are.

```rust
pub fn looks_like_records(file: &File) -> io::Result<bool> {
    let mut head = Vec::new();
    let mut f = file;
    f.seek(SeekFrom::Start(0))?;
    f.take(GUESS_BYTES).read_to_end(&mut head)?;
    let body = head.strip_prefix(b"\xEF\xBB\xBF").unwrap_or(&head);
    let mut bytes = body.iter().filter(|b| !matches!(b, b' ' | b'\t' | b'\r' | b'\n'));
    Ok(bytes.next() == Some(&b'[') && bytes.next() == Some(&b'{'))
}

const GUESS_BYTES: u64 = 64 << 10;
```

```rust
pub fn holds_one_list(file: &File, stop: &Stop) -> bool {
    let mut start = Mark { offset: 0, line: 1 };
    let mut bom = [0u8; 3];
    let mut f = file;
    if f.seek(SeekFrom::Start(0)).is_err() {
        return false;
    }
    if f.read(&mut bom).is_ok_and(|n| n == 3) && bom == *b"\xEF\xBB\xBF" {
        start.offset = 3;
    }
    match next_byte(file, start) {
        Ok(Some((b'{', at))) => scan_object(file, at, None, stop).is_ok_and(|o| o.more.is_none() && o.keys.len() == 1),
        _ => false,
    }
}
```

```rust
fn not_json(line: u64, what: &str) -> Unfit {
    Unfit::says(format!("It isn't valid JSON: {what} (line {line})."))
}

fn quoted(key: &str) -> String {
    format!("\u{201C}{key}\u{201D}")
}

fn kind(byte: u8) -> Option<(&'static str, &'static str)> {
    Some(match byte {
        b'"' => ("a string", "strings"),
        b'-' | b'0'..=b'9' => ("a number", "numbers"),
        b't' | b'f' => ("a boolean (true or false)", "booleans (true or false)"),
        b'n' => ("null", "nulls"),
        b'[' => ("an array", "arrays"),
        _ => return None,
    })
}
```

`next_byte` finds the first byte at or after a mark that isn't JSON's
whitespace (space, tab, `\r`, `\n`), and its mark.

```rust
fn next_byte(file: &File, from: Mark) -> io::Result<Option<(u8, Mark)>> {
    let mut f = file;
    f.seek(SeekFrom::Start(from.offset))?;
    let mut reader = BufReader::with_capacity(1 << 16, f);
    let (mut at, mut line) = (from.offset, from.line);
    loop {
        let buf = reader.fill_buf()?;
        if buf.is_empty() {
            return Ok(None);
        }
        for (i, &b) in buf.iter().enumerate() {
            match b {
                b'\n' => line += 1,
                b' ' | b'\t' | b'\r' => {}
                _ => return Ok(Some((b, Mark { offset: at + i as u64, line }))),
            }
        }
        let n = buf.len();
        reader.consume(n);
        at += n as u64;
    }
}
```

`one_object` says what a file starting with `{` is when it isn't
newline-delimited JSON: one object over lines, with its keys (`offer`);
one object on one line that the sample's limit stopped (`SAMPLE_BYTES`,
the lines' error `too_long_to_sample` gives, and no other), with that
reason and its keys, when it has any; otherwise the lines' error, so a
short line that is bad JSON, or holds a number too large, says that and
offers nothing. `json_text` then opens an object's one key itself
(`inside`), so a single key's offer is never shown.

```rust
fn one_object(file: &File, at: Mark, lines: Error, stop: &Stop) -> Unfit {
    let object = match scan_object(file, at, None, stop) {
        Ok(object) => object,
        Err(unfit) => return unfit,
    };
    if object.end_line == at.line && (object.more.is_some() || object.keys.is_empty() || lines.0 != too_long_to_sample("first row")) {
        return Unfit::says(lines.0);
    }
    if object.end_line == at.line {
        let message = format!("It holds one JSON object on one line, too long to read as a row: {}. {}", lines.0, offer(&object.keys));
        return Unfit { message, keys: object.keys };
    }
    if let Some(line) = object.more {
        return not_json(line, &format!("more follows the object that ends on line {}", object.end_line));
    }
    let message = match object.keys.as_slice() {
        [] => "It holds one JSON object, not rows of data: a table needs an array of objects, or one object on each line.".to_string(),
        keys => format!("It holds one JSON object, not rows of data. {}", offer(keys)),
    };
    Unfit { message, keys: object.keys }
}

fn too_long_to_sample(what: &str) -> String {
    format!("the {what} is longer than {} MB, too long to find the columns in", SAMPLE_BYTES >> 20)
}

fn offer(keys: &[String]) -> String {
    match keys {
        [key] => format!("Its key {} holds an array of objects, which can be a table.", quoted(key)),
        keys => format!(
            "Its keys {} hold arrays of objects, each of which can be a table.",
            keys.iter().map(|k| quoted(k)).collect::<Vec<_>>().join(", ")
        ),
    }
}

#[derive(Default)]
struct Nest {
    bits: Vec<u64>,
    depth: u64,
}

impl Nest {
    fn open(&mut self, object: bool) {
        let (word, bit) = ((self.depth / 64) as usize, self.depth % 64);
        if word == self.bits.len() {
            self.bits.push(0);
        }
        if object {
            self.bits[word] |= 1 << bit;
        } else {
            self.bits[word] &= !(1 << bit);
        }
        self.depth += 1;
    }

    fn close(&mut self, object: bool) -> bool {
        let Some(depth) = self.depth.checked_sub(1) else { return false };
        let (word, bit) = ((depth / 64) as usize, depth % 64);
        if ((self.bits[word] >> bit) & 1 == 1) != object {
            return false;
        }
        self.depth = depth;
        true
    }
}

const MISMATCH: &str = "a closing bracket doesn't match its opening one";
```

`scan_object` reads the object starting at `at` (its `{`) through. It
follows strings (a raw line break in one is not JSON) and brackets; at
depth 1, a string after `{` or `,` is a key, and a value that is `[`
followed by `{` makes the key one that can open. With `want`, it stops
at that key's array and gives the mark just after its `[` (`found`).
Otherwise it gives the keys found, the line the object ends on, and the
line of anything but whitespace after it (`more`). A key longer than
`MAX_KEY_BYTES` isn't offered. Each bracket opened is kept by its kind
(`Nest`, one bit a level, so deep nesting costs an eighth of a byte a
level), and a closing bracket of the other kind is "a closing bracket
doesn't match its opening one", at its line: a `]` closing an object
ends neither the object nor an item, and offers no key.

```rust
const MAX_KEY_BYTES: usize = 1024;

struct Object {
    keys: Vec<String>,
    found: Option<Mark>,
    end_line: u64,
    more: Option<u64>,
}

fn scan_object(file: &File, at: Mark, want: Option<&str>, stop: &Stop) -> std::result::Result<Object, Unfit> {
    let mut f = file;
    f.seek(SeekFrom::Start(at.offset))?;
    let mut reader = BufReader::with_capacity(1 << 20, f);
    let mut object = Object { keys: Vec::new(), found: None, end_line: 0, more: None };
    let (mut pos, mut line, mut nest) = (at.offset, at.line, Nest::default());
    let (mut string, mut escape, mut in_key, mut expect_key) = (false, false, false, false);
    let (mut raw, mut key): (Vec<u8>, Option<String>) = (Vec::new(), None);
    let mut opened: Option<Mark> = None;
    let plain = |b: &u8| !matches!(b, b'"' | b'\\' | b'\n' | b',' | b':' | b'{' | b'}' | b'[' | b']');
    loop {
        stop.check()?;
        let buf = reader.fill_buf()?;
        if buf.is_empty() {
            if nest.depth > 0 {
                return Err(not_json(line, "it ends inside its object"));
            }
            return Ok(object);
        }
        let n = buf.len();
        let mut i = 0;
        while i < n {
            let byte = buf[i];
            i += 1;
            if string {
                let from = i - 1;
                if escape {
                    escape = false;
                } else {
                    match byte {
                        b'\\' => escape = true,
                        b'"' => string = false,
                        b'\n' => return Err(not_json(line, "a line break inside a string")),
                        _ => {}
                    }
                }
                if string && !escape {
                    i += buf[i..].iter().take_while(|b| plain(b)).count();
                }
                if in_key {
                    if string && raw.len() <= MAX_KEY_BYTES {
                        raw.extend_from_slice(&buf[from..i]);
                    } else {
                        in_key = false;
                        let mut quoted = vec![b'"'];
                        quoted.extend_from_slice(&raw);
                        quoted.push(b'"');
                        key = (raw.len() <= MAX_KEY_BYTES).then(|| serde_json::from_slice(&quoted).ok()).flatten();
                    }
                }
                continue;
            }
            if let Some(open) = opened {
                if matches!(byte, b' ' | b'\t' | b'\r' | b'\n') {
                    line += u64::from(byte == b'\n');
                    continue;
                }
                opened = None;
                if byte == b'{' {
                    if let Some(k) = key.take() {
                        if want == Some(k.as_str()) {
                            object.found = Some(open);
                            return Ok(object);
                        }
                        if !object.keys.contains(&k) && object.keys.len() < MAX_KEYS {
                            object.keys.push(k);
                        }
                    }
                }
            }
            let depth = nest.depth;
            if depth == 0 && object.end_line > 0 {
                match byte {
                    b'\n' => line += 1,
                    b' ' | b'\t' | b'\r' => {}
                    _ => {
                        object.more = Some(line);
                        return Ok(object);
                    }
                }
                continue;
            }
            match byte {
                b'"' => {
                    string = true;
                    if depth == 1 && expect_key {
                        (in_key, key) = (true, None);
                        raw.clear();
                    }
                }
                b':' if depth == 1 => expect_key = false,
                b',' if depth == 1 => (expect_key, key) = (true, None),
                b'{' | b'[' => {
                    nest.open(byte == b'{');
                    if nest.depth == 1 {
                        expect_key = true;
                    } else if nest.depth == 2 && byte == b'[' && !expect_key {
                        opened = Some(Mark { offset: pos + i as u64, line });
                    }
                }
                b'}' | b']' => {
                    if !nest.close(byte == b'}') {
                        return Err(not_json(line, MISMATCH));
                    }
                    if nest.depth == 0 {
                        object.end_line = line;
                    }
                }
                b'\n' => line += 1,
                _ => i += buf[i..].iter().take_while(|b| plain(b)).count(),
            }
        }
        reader.consume(n);
        pos += n as u64;
    }
}
```

`array_text` opens an array whose items start at `open` (just after its
`[`): the sample's items are walked, then each is parsed once for its
keys in order (`keys_in_order`) and once as a value for Arrow's
inference, one at a time, so the sample is held as bytes only. Bytes
that aren't UTF-8 are replaced in each item's text, as a read replaces
them.

```rust
fn array_text(file: File, open: Mark, keyed: bool) -> std::result::Result<(SchemaRef, Text), Unfit> {
    let shape = Shape::Array { keyed };
    let mut items: Vec<(u64, u64)> = Vec::new();
    let walked = walk(&file, open, open.offset + SAMPLE_BYTES, shape, b',', |record| {
        items.push((record.end.offset, record.line));
        items.len() < SAMPLE
    })
    .map_err(|e| Unfit::says(format!("It can't be read as a table: {e}.")))?;
    let Some(&(sample_end, _)) = items.last() else {
        if walked == Walked::Limit {
            return Err(Unfit::says(format!("Its first row is longer than {} MB, too long to find the columns in.", SAMPLE_BYTES >> 20)));
        }
        return Err(Unfit::says("It holds an empty array: there are no rows to show."));
    };
    let mut sample = Vec::new();
    let mut f = &file;
    f.seek(SeekFrom::Start(open.offset))?;
    f.take(sample_end - open.offset).read_to_end(&mut sample)?;
    let mut spans = Vec::with_capacity(items.len());
    let mut from = 0usize;
    for &(end, line) in &items {
        let end = (end - open.offset) as usize;
        let skip = sample[from..end].iter().take_while(|b| matches!(b, b' ' | b'\t' | b'\r' | b'\n' | b',')).count();
        spans.push((from + skip, end, line));
        from = end;
    }
    let mut order = Vec::<String>::new();
    let mut seen = std::collections::HashSet::new();
    for &(a, b, _) in &spans {
        for key in keys_in_order(&String::from_utf8_lossy(&sample[a..b])) {
            if seen.insert(key.clone()) {
                order.push(key);
            }
        }
    }
    let inferred = match infer_items(&sample, &spans, false)? {
        Ok(schema) => schema,
        Err(_) => infer_items(&sample, &spans, true)?.map_err(Error::from)?,
    };
    let fields: Vec<Field> = order
        .iter()
        .map(|name| match inferred.field_with_name(name) {
            Ok(field) => field.clone(),
            Err(_) => Field::new(name, DataType::Utf8, true),
        })
        .collect();
    Ok(Text::made(file, shape, b',', &Schema::new(fields), open))
}
```

`infer_items` runs Arrow's inference over the sample's items, parsed one
at a time. Arrow's inference refuses some nesting that is valid JSON (a
list holding both strings and objects); the cells of such a column are
shown as their JSON text anyway, so when the items as they are can't be
inferred, they are inferred again with each nested value (a top-level
key's object or list) taken as text, and those columns are text. An item
that isn't valid JSON is `Unfit`, with its line (the outer `Result`).
The two faults that aren't (a number too large, nesting past
`serde_json`'s limit) are told by their messages: `serde_json` classes
them as syntax errors, as it does invalid JSON (`Error::classify`), so
the class can't tell them apart; the 1e400 test catches a rewording.

```rust
type Inferred = std::result::Result<Schema, ArrowError>;

fn infer_items(sample: &[u8], spans: &[(usize, usize, u64)], flat: bool) -> std::result::Result<Inferred, Unfit> {
    let mut bad = None;
    let values = spans.iter().filter_map(|&(a, b, line)| {
        let text = String::from_utf8_lossy(&sample[a..b]);
        match serde_json::from_str::<serde_json::Value>(&text) {
            Ok(serde_json::Value::Object(map)) if flat => Some(Ok(serde_json::Value::Object(
                map.into_iter()
                    .map(|(k, v)| match v {
                        serde_json::Value::Object(_) | serde_json::Value::Array(_) => (k, serde_json::Value::String(v.to_string())),
                        v => (k, v),
                    })
                    .collect(),
            ))),
            Ok(value) => Some(Ok(value)),
            Err(e) if e.to_string().starts_with("number out of range") || e.to_string().starts_with("recursion limit exceeded") => None,
            Err(e) => {
                let what = e.to_string();
                let what = what.rfind(" at line ").map_or(what.as_str(), |at| &what[..at]).to_string();
                bad.get_or_insert_with(|| not_json(line + e.line() as u64 - 1, &what));
                None
            }
        }
    });
    let inferred = arrow_json::reader::infer_json_schema_from_iterator(values);
    match bad {
        Some(bad) => Err(bad),
        None => Ok(inferred),
    }
}
```

`keys_in_order` reads one object's top-level keys in the order written,
skipping their values unparsed (`IgnoredAny`, which reads a number
without converting it, so `1e400` is no error here). An item that isn't
an object, or isn't valid JSON, gives the keys read before the fault.

```rust
fn keys_in_order(text: &str) -> Vec<String> {
    struct Keys<'a>(&'a mut Vec<String>);
    impl<'de> serde::de::Visitor<'de> for Keys<'_> {
        type Value = ();
        fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
            f.write_str("an object")
        }
        fn visit_map<A: serde::de::MapAccess<'de>>(self, mut map: A) -> std::result::Result<(), A::Error> {
            while let Some(key) = map.next_key::<String>()? {
                map.next_value::<serde::de::IgnoredAny>()?;
                self.0.push(key);
            }
            Ok(())
        }
    }
    let mut keys = Vec::new();
    let mut de = serde_json::Deserializer::from_str(text);
    let _ = serde::Deserializer::deserialize_map(&mut de, Keys(&mut keys));
    keys
}
```

### Walking an array

`walk_array` is `walk` for the items of an array, from a mark just after
its `[` or just after an item's closing `}` (which of the two, it reads
from the byte before the mark, as `walk` reads a `\r`). A record is one
item, from its `{` to its `}`, the line it starts on, and its fields (its
commas and colons). Between items only whitespace and one comma may
stand; anything else is an error naming its line: an item that isn't an
object, a missing comma, a raw line break in a string, a closing
bracket of the other kind than the one it closes (`Nest`). The walk ends
(`End`) at the array's `]`, and for an array that is the whole file
(not `keyed`), only after checking that nothing but whitespace follows
it; a file that ends first is an error. As in `walk`, strings and the
bytes inside an item that change nothing are skipped on a short path,
since they are most of a file.

```rust
#[derive(Clone, Copy, PartialEq, Eq)]
enum Between {
    Open,
    After,
    Comma,
    Closed,
}

fn walk_array(file: &File, from: Mark, limit: u64, keyed: bool, mut each: impl FnMut(Record) -> bool) -> Result<Walked> {
    let mut f = file;
    let mut before = [0u8];
    f.seek(SeekFrom::Start(from.offset.saturating_sub(1)))?;
    f.read_exact(&mut before)?;
    let mut between = if before[0] == b'}' { Between::After } else { Between::Open };
    let mut reader = BufReader::with_capacity(1 << 16, f.take(limit.saturating_sub(from.offset).saturating_add(1)));
    let (mut pos, mut line, mut first, mut fields) = (from.offset, from.line, from.line, 0u64);
    let (mut nest, mut string, mut escape) = (Nest::default(), false, false);
    let plain = |b: &u8| !matches!(b, b'"' | b',' | b':' | b'{' | b'}' | b'[' | b']' | b'\\' | b'\n');
    loop {
        let buf = reader.fill_buf()?;
        if buf.is_empty() {
            if between == Between::Closed {
                return Ok(Walked::End);
            }
            return array_error(line, "the file ends inside its array");
        }
        let n = buf.len();
        let within = usize::try_from(limit.saturating_sub(pos)).map_or(n, |room| n.min(room));
        let mut i = 0;
        while i < within {
            let byte = buf[i];
            i += 1;
            if string {
                if escape {
                    escape = false;
                } else {
                    match byte {
                        b'\\' => escape = true,
                        b'"' => string = false,
                        b'\n' => return array_error(line, "a line break inside a string is not JSON"),
                        _ => {}
                    }
                }
                if string && !escape {
                    i += buf[i..within].iter().take_while(|b| plain(b)).count();
                }
                continue;
            }
            if nest.depth > 0 {
                match byte {
                    b'"' => string = true,
                    b',' | b':' => fields += 1,
                    b'{' | b'[' => nest.open(byte == b'{'),
                    b'}' | b']' => {
                        if !nest.close(byte == b'}') {
                            return array_error(line, MISMATCH);
                        }
                        if nest.depth == 0 {
                            between = Between::After;
                            let record = Record { end: Mark { offset: pos + i as u64, line }, line: first, fields: fields + 1 };
                            if !each(record) {
                                return Ok(Walked::Stopped);
                            }
                        }
                    }
                    b'\n' => line += 1,
                    _ => i += buf[i..within].iter().take_while(|b| plain(b)).count(),
                }
                continue;
            }
            match (between, byte) {
                (_, b' ' | b'\t' | b'\r') => {}
                (_, b'\n') => line += 1,
                (Between::Closed, _) => return array_error(line, "more follows the array"),
                (Between::Open | Between::Comma, b'{') => {
                    nest.open(true);
                    (first, fields) = (line, 0);
                }
                (Between::Open | Between::After, b']') if keyed => return Ok(Walked::End),
                (Between::Open | Between::After, b']') => between = Between::Closed,
                (Between::After, b',') => between = Between::Comma,
                (Between::After, _) => return array_error(line, "a comma or the array's end was expected"),
                (Between::Comma, b']') => return array_error(line, "a comma ends the array"),
                (Between::Open | Between::Comma, b) => match kind(b) {
                    Some((one, _)) => return array_error(line, &format!("an item of the array is {one}, not an object")),
                    None => return array_error(line, "an item of the array starts no JSON value"),
                },
            }
        }
        if within < n {
            return Ok(Walked::Limit);
        }
        reader.consume(n);
        pos += n as u64;
    }
}

fn array_error<T>(line: u64, what: &str) -> Result<T> {
    error(format!("{what} (line {line})"))
}
```

## Parquet

`ParquetFile` holds the file, its footer as Arrow's reader parsed it,
`starts` (the first row of every row group, then the total), `sizes`
(each row group's estimated size once decoded) and `worst` (per row group,
the most one row may take in the columns the estimate can't bound; see
"The memory budget"). The footer fixes the schema, Arrow's types for
Parquet's (a date column is a date).

A column's estimate can't be trusted when its text is written with a
dictionary and the writer recorded no decoded size: each row then decodes
to a whole dictionary value, however small the pages are. A value is at
most the dictionary page, which is inside the column's pages, so for such
a column `worst` counts its uncompressed size once a row, or once a value
for a column of lists (whose rows can hold any number of values).

```rust
struct ParquetFile {
    file: File,
    meta: ArrowReaderMetadata,
    starts: Vec<usize>,
    sizes: Vec<u64>,
    worst: Vec<u64>,
    pages_read: std::cell::RefCell<std::collections::HashMap<(u64, u64), Option<Pages>>>,
}

impl ParquetFile {
    fn open(file: File) -> Result<(SchemaRef, ParquetFile)> {
        use parquet::basic::{Encoding, Type};
        let options = ArrowReaderOptions::new().with_offset_index_policy(PageIndexPolicy::Optional);
        let meta = ArrowReaderMetadata::load(&file, options)?;
        let mut starts = vec![0];
        let (mut sizes, mut worst) = (Vec::new(), Vec::new());
        let mut total = 0usize;
        for group in meta.metadata().row_groups() {
            let rows = usize::try_from(group.num_rows()).or_else(|_| error("a row group has a negative row count"))?;
            total = total.checked_add(rows).map_or_else(|| error("the row count overflows"), Ok)?;
            starts.push(total);
            let (mut size, mut most) = (0u64, 0u64);
            for column in group.columns() {
                let values = column.num_values().max(0) as u64;
                let pages = column.uncompressed_size().max(0) as u64;
                let decoded = column.unencoded_byte_array_data_bytes().unwrap_or(0).max(0) as u64 + 4 * values;
                size = size.saturating_add(pages.max(decoded).max(8 * values));
                let unbounded = column.unencoded_byte_array_data_bytes().is_none()
                    && matches!(column.column_type(), Type::BYTE_ARRAY | Type::FIXED_LEN_BYTE_ARRAY)
                    && column.encodings().any(|e| matches!(e, Encoding::RLE_DICTIONARY | Encoding::PLAIN_DICTIONARY));
                if unbounded {
                    let per_row = if column.column_descr().max_rep_level() > 0 { values.max(1) } else { 1 };
                    most = most.saturating_add(pages.saturating_mul(per_row));
                }
            }
            sizes.push(size);
            worst.push(most);
        }
        let schema = meta.schema().clone();
        Ok((schema, ParquetFile { file, meta, starts, sizes, worst, pages_read: Default::default() }))
    }

    fn total(&self) -> usize {
        self.starts.last().copied().unwrap_or(0)
    }
}
```

`fit(from, to)` is the row before which the rows from `from` stop fitting
in the budget (at most `to`), from each group's size spread evenly over
its rows. The groups holding rows `start` to `end` are those that start
before `end`, from the last one starting at or before `start`.

A read decodes the rows from `lo` when the estimate says they fit or
reach `a`. The estimate can be wrong (see "The memory budget"), so
`decode` stops at the budget wherever it is; when that is before `a`, or
the estimate says the rows from `lo` stop before `a`, the read starts at
`a` instead: the reader skips to it (`with_offset`, which the offset
index, when the file has one, turns into skipped pages) and decodes from
there. A row that alone passes the budget, by the estimate or decoded, is
the error for that row.

```rust
impl ParquetFile {
    fn group_of(&self, row: usize) -> usize {
        self.starts[..self.starts.len() - 1].partition_point(|&s| s <= row).saturating_sub(1)
    }

    fn fit(&self, from: usize, to: usize) -> usize {
        let to = to.min(self.total());
        let (mut row, mut bytes) = (from, 0u64);
        for g in self.group_of(from)..self.sizes.len() {
            if row >= to {
                break;
            }
            let n = (self.starts[g + 1].min(to) - row) as u64;
            let per_row = self.sizes[g].div_ceil((self.starts[g + 1] - self.starts[g]).max(1) as u64).max(1);
            let room = (BUDGET as u64 - bytes) / per_row;
            if n > room {
                return row + room as usize;
            }
            bytes += n * per_row;
            row += n as usize;
        }
        row
    }

    fn read(&mut self, lo: usize, hi: usize, a: usize) -> Result<Window> {
        let total = self.total();
        let past_end = Window { start: total, batches: Vec::new(), at_end: true };
        if lo >= total {
            return Ok(past_end);
        }
        let end = self.fit(lo, hi);
        if end >= hi.min(total) || end > a {
            let batches = self.decode(lo, end)?;
            let got = batches.iter().map(RecordBatch::num_rows).sum::<usize>();
            if lo + got > a || lo + got >= total {
                return Ok(Window { start: lo, batches, at_end: lo + got >= total });
            }
        }
        if a >= total {
            return Ok(past_end);
        }
        let too_long = || error(format!("row {a} is too long to show: it would take more than the {} MB one read may hold", BUDGET >> 20));
        let end = self.fit(a, hi);
        if end == a {
            return too_long();
        }
        let batches = self.decode(a, end)?;
        let got = batches.iter().map(RecordBatch::num_rows).sum::<usize>();
        if got == 0 {
            return too_long();
        }
        Ok(Window { start: a, batches, at_end: a + got >= total })
    }
}
```

`decode(start, end)` decodes rows `start` to `end` in batches and keeps
them while together they fit the budget: a batch that would pass it is
dropped, and the rows kept stop before it. A batch's size is from the
rows asked for (at least eight batches, of at most `STRIDE` rows) and, in
row groups with a column the estimate can't bound, from the budget and
`worst`: half the budget over the most one row may take, at least one
row. A batch that is dropped while larger than one row is decoded again
one row at a time, so the rows that fit are still kept, and a row is
never dropped for its neighbours. So what is held is at most the budget,
and what is decoding at once at most half the budget or one row.

```rust
impl ParquetFile {
    fn decode(&self, start: usize, end: usize) -> Result<Vec<RecordBatch>> {
        let groups = |from: usize| (from..self.sizes.len()).take_while(move |&g| self.starts[g] < end);
        let worst = groups(self.group_of(start)).map(|g| self.worst[g]).max().unwrap_or(0);
        let by_rows = (end - start).div_ceil(8).clamp(1, STRIDE);
        let by_worst = (BUDGET as u64 / 2).checked_div(worst).map_or(usize::MAX, |n| usize::try_from(n).unwrap_or(usize::MAX));
        let mut size = by_rows.min(by_worst).max(1);
        let (mut batches, mut bytes, mut row) = (Vec::new(), 0, start);
        'read: while row < end {
            let first = self.group_of(row);
            let reader = ParquetRecordBatchReaderBuilder::new_with_metadata(self.file.try_clone()?, self.meta.clone())
                .with_row_groups(groups(first).collect())
                .with_offset(row - self.starts[first])
                .with_limit(end - row)
                .with_batch_size(size)
                .build()?;
            for batch in reader {
                let batch = batch?;
                let cost = batch.get_array_memory_size();
                if bytes + cost > BUDGET {
                    if size > 1 {
                        size = 1;
                        continue 'read;
                    }
                    break 'read;
                }
                bytes += cost;
                row += batch.num_rows();
                batches.push(batch);
            }
            break;
        }
        Ok(batches)
    }
}
```

## Arrow IPC

`IpcFile` holds Arrow's file reader, which seeks to a record batch by its
number; `starts`, the first row of every batch, then the total; and each
batch's block (where its message is), to size it before it is read. `file`
is a second handle on the file, for those sizes.

```rust
struct IpcFile {
    reader: arrow_ipc::reader::FileReader<BufReader<File>>,
    file: File,
    size: u64,
    starts: Vec<usize>,
    blocks: Vec<Block>,
    dictionaries: u64,
}

#[derive(Clone, Copy)]
struct Block {
    offset: u64,
    meta: u64,
    body: u64,
}

impl IpcFile {
    fn open(mut file: File) -> Result<(SchemaRef, IpcFile)> {
        let size = file.metadata()?.len();
        let (batches, dictionaries) = blocks(&mut file, size)?;
        let mut held = 0u64;
        for block in &dictionaries {
            held = held.saturating_add(decoded_size(&mut file, block, size)?);
        }
        if held > BUDGET as u64 {
            return error(format!(
                "the Arrow file's dictionaries would take {} MB, more than the {} MB one read may hold",
                held >> 20,
                BUDGET >> 20
            ));
        }
        let mut starts = vec![0];
        let mut total = 0usize;
        for (rows, _) in &batches {
            total = total.checked_add(*rows).map_or_else(|| error("the row count overflows"), Ok)?;
            starts.push(total);
        }
        let handle = file.try_clone()?;
        file.seek(SeekFrom::Start(0))?;
        let reader = arrow_ipc::reader::FileReader::try_new_buffered(file, None)?;
        if reader.num_batches() != batches.len() {
            return error("the Arrow file's footer disagrees with itself");
        }
        let blocks = batches.into_iter().map(|(_, block)| block).collect();
        Ok((reader.schema(), IpcFile { reader, file: handle, size, starts, blocks, dictionaries: held }))
    }

    fn total(&self) -> usize {
        self.starts.last().copied().unwrap_or(0)
    }
}
```

A read takes the batches holding rows `lo` to `hi` if together they fit
the budget, else as many as fit from the one holding `a`.

```rust
impl IpcFile {
    fn read(&mut self, lo: usize, hi: usize, a: usize) -> Result<Window> {
        let total = self.total();
        if lo >= total {
            return Ok(Window { start: total, batches: Vec::new(), at_end: true });
        }
        let count = self.starts.len() - 1;
        let batch_of = |row: usize| self.starts[..count].partition_point(|&s| s <= row).saturating_sub(1);
        let (first, from_a) = (batch_of(lo), batch_of(a));
        let mut sizes = Vec::new();
        for b in (first..count).take_while(|&b| self.starts[b] < hi) {
            sizes.push((b, decoded_size(&mut self.file, &self.blocks[b], self.size)?));
        }
        let all = sizes.iter().fold(0u64, |sum, (_, size)| sum.saturating_add(*size));
        let chosen: Vec<usize> = if all <= BUDGET as u64 {
            sizes.iter().map(|(b, _)| *b).collect()
        } else {
            let mut held = 0u64;
            let fits = sizes.iter().filter(|(b, _)| *b >= from_a).take_while(|(_, size)| {
                held = held.saturating_add(*size);
                held <= BUDGET as u64
            });
            fits.map(|(b, _)| *b).collect()
        };
        let Some(&start) = chosen.first() else {
            let size = sizes.iter().find(|(b, _)| *b == from_a).map_or(0, |(_, size)| *size);
            return error(format!(
                "row {a} is in an Arrow record batch that would take {} MB, more than the {} MB one read may hold",
                size >> 20,
                BUDGET >> 20
            ));
        };
        let mut batches = Vec::new();
        for &b in &chosen {
            self.reader.set_index(b)?;
            let batch = match self.reader.next() {
                Some(batch) => batch?,
                None => return error("the Arrow file ends early"),
            };
            if batch.num_rows() != self.starts[b + 1] - self.starts[b] {
                return error("an Arrow record batch is not the length its header says");
            }
            batches.push(batch);
        }
        let last = chosen.last().copied().unwrap_or(start);
        Ok(Window { start: self.starts[start], batches, at_end: last + 1 == count })
    }
}
```

The file format (Arrow's "IPC File Format"): it starts with `ARROW1`, and
ends with the footer, its length as 4 bytes, and `ARROW1`. The footer, a
flatbuffer, lists each record batch's and each dictionary's block: the
offset of its message, the length of the message's metadata, and the
length of its body, which follows the metadata. That metadata, after an
optional `0xFFFFFFFF` and a 4-byte length, is a flatbuffer `Message`
whose header holds the batch's length in rows, its buffers (offset and
length in the body) and whether they are compressed; a compressed buffer
starts with its uncompressed length as 8 bytes, `-1` for a buffer stored
uncompressed. Arrow's flatbuffer readers check what they read, and every
offset and length here is checked against the file, so a bad file is an
error.

```rust
type Blocks = (Vec<(usize, Block)>, Vec<Block>);

fn blocks(file: &mut File, size: u64) -> Result<Blocks> {
    let mut magic = [0u8; 6];
    file.seek(SeekFrom::Start(0))?;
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
    let block = |b: &arrow_ipc::Block| -> Result<Block> {
        let field = |n: i64| u64::try_from(n).or_else(|_| error("a negative offset or length in the Arrow footer"));
        Ok(Block { offset: field(b.offset())?, meta: field(i64::from(b.metaDataLength()))?, body: field(b.bodyLength())? })
    };
    let mut batches = Vec::new();
    for b in footer.recordBatches().into_iter().flatten() {
        let block = block(b)?;
        let meta = read_at(file, block.offset, block.meta, size)?;
        let message = message(&meta)
            .and_then(|m| m.header_as_record_batch())
            .map_or_else(|| error("an Arrow record batch's header is damaged"), Ok)?;
        let rows = usize::try_from(message.length()).or_else(|_| error("a negative length in an Arrow batch"))?;
        batches.push((rows, block));
    }
    let dictionaries = footer.dictionaries().into_iter().flatten().map(block).collect::<Result<_>>()?;
    Ok((batches, dictionaries))
}

fn message(meta: &[u8]) -> Option<arrow_ipc::Message<'_>> {
    let body = match meta.get(..4) {
        Some([0xFF, 0xFF, 0xFF, 0xFF]) => meta.get(8..),
        _ => meta.get(4..),
    };
    body.and_then(|b| arrow_ipc::root_as_message(b).ok())
}

fn decoded_size(file: &mut File, block: &Block, size: u64) -> Result<u64> {
    let body = block.offset.checked_add(block.meta).filter(|&at| at.checked_add(block.body).is_some_and(|end| end <= size));
    let Some(body) = body else { return error("the Arrow file is cut off") };
    let meta = read_at(file, block.offset, block.meta, size)?;
    let message = message(&meta).map_or_else(|| error("an Arrow message's header is damaged"), Ok)?;
    let batch = message.header_as_record_batch().or_else(|| message.header_as_dictionary_batch().and_then(|d| d.data()));
    let Some(batch) = batch else { return error("an Arrow message's header is damaged") };
    let mut total = block.body;
    if batch.compression().is_some() {
        for buffer in batch.buffers().into_iter().flatten() {
            if buffer.length() < 8 {
                continue;
            }
            let at = u64::try_from(buffer.offset()).ok().and_then(|o| o.checked_add(body));
            let prefix = read_at(file, at.unwrap_or(u64::MAX), 8, size)?;
            let length = i64::from_le_bytes(prefix.try_into().unwrap_or([0; 8]));
            total = total.saturating_add(if length < 0 { 0 } else { length as u64 });
        }
    }
    Ok(total)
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

## The whole table

A sort or a filter needs every row (W7-d), so for them the table is read
whole, into Rust, once, and kept by the caller as a `Whole`. The grid's
sort and filter call `whole` (`grid.md`, "Sorting and filtering") from
the grid's reader thread, where the reader's table lives and every read
of it is made, never from the browser's thread (by construction: no test
watches which thread). Before anything is read, the table's size in memory is
estimated from what the file says about itself, and compared with the
memory the system has available at that moment: if the estimate times
`HEADROOM` fits, the table is read; if not, the request is refused with
`NotHeld::TooLarge`, whose message the caller shows as a notice. There is no fixed
cap: a machine with the memory sorts a table of any size.

The estimate is an upper bound on the bytes the read's arrays have in
use (below), never a guess that could be under: a table that is read
must not then take the browser down for want of memory. Where the file
doesn't say enough to bound it, the answer is that it can't be told
(`NotHeld::Unknown`), not a low guess. Bytes in use are what Arrow's
`get_slice_memory_size` counts, a shared dictionary once; the readers'
builders allocate more than they use (16.0 MB in use was 20.8 MB
allocated for a 12 MB CSV file, in review), and the bound doesn't cover
that slack; `HEADROOM` is what has to (below).

`HEADROOM`, 4.5, is chosen above what W7's first task measured
(`tests/measure/w7.sh`): the worst peak of the process's resident memory
over a read, sort and filter (which includes the allocator's slack) was
3.85 to 3.96 times that probe's estimate, over 14 files in every format at
100,000 and 1,000,000 rows. That probe joined the batches into one and
kept a sorted and a filtered copy of the table, most of that peak; here
the batches are held as read, and a sort and a filter are row numbers (4
bytes a row), so the peak should be lower. The probe's CSV and JSON
estimate was a sample, near what is in use for its files, where this one
is a bound at or above it, so the factor is applied to a larger figure.

Measured on this code (`peak_measure` in `table.tests.md`: the process's
peak resident memory, allocator and transients included, above where it
started, over the estimate, each file in a process of its own, release
build, 1,000,000 rows unless said), for a whole read, a sort by a text
column, a filter on it and a sort of the rows it kept:

| File | Read | Sort | Filter and sort |
|---|---|---|---|
| Parquet, 500 values of 1 KB as a dictionary, 1 row group | 1.44 | 2.39 | 2.57 |
| the same, 2,000,000 rows in 2 row groups | 1.20 | 2.09 | 2.25 |
| Parquet, 150,000 distinct values of 500 bytes (fell back to plain) | 1.19 | 2.18 | 2.18 |
| Parquet, the rule table | 1.31 | 1.84 | 1.90 |
| Arrow IPC, the rule table | 1.08 | 1.69 | 2.00 |
| CSV, the rule table | 1.30 | 1.67 | 1.75 |
| JSON, the rule table | 0.73 | 0.97 | 1.02 |
| JSON, the rule table as one array, pretty-printed (97 MB) | 0.71 | 0.89 | 0.92 |

The worst is 2.57, under 4.5, and the same in every run so far (2.54 to
2.57). JSON's is the one that moves between runs: 1.02 in six runs in a
row here, 1.17 in an earlier run of this code's predecessor, 0.91,
1.13 and 1.18 (read, sort, filter and sort) in a reviewer's run on
another machine, and 0.92, 1.15 and 1.19 in two runs beside the array's
(the array: 0.71, 0.89 and 0.92 in all three of its runs); the
allocator's timing of returning memory may be what moves it. The array
holds the same table as the lines (51 MB in use for both) at the same
peak (about 80 MB for a read of either): its items reach Arrow's reader
as the lines do, with no second copy, and its larger estimate (113 MB to
87 MB, its indentation counted) makes its ratio the lower. These are
eight files on one machine
(Linux), not a proof: a table whose sort keys are many text columns, or
a file shaped unlike these, can go higher, and nothing here has run on
a Mac.

### What the bound costs

The bound is loose where the file holds little of what is kept, and so
it asks for more memory than the read will use, and refuses some tables
that would fit. Measured (`how_loose_the_text_estimate_is` and the other
estimate tests in `table.tests.md`; 20,000-row files):

| File | Estimate ÷ in use | Estimate ÷ file |
|---|---|---|
| JSON, 30 keys and one-digit values | 4.83 | 1.21 |
| JSON, the rule table | 1.79 | 1.25 |
| JSON, the rule table as one array, an item a line | 1.81 | 1.25 |
| the same, pretty-printed, indented 2 spaces | 2.35 | 1.18 |
| the same, indented with tabs | 2.35 | 1.32 |
| CSV of one-digit numbers, 10 columns | 1.23 | 3.06 |
| CSV, half its rows one field of 10 | 1.08 | 1.88 |
| CSV, rows of commas only after full ones | 1.20 | |
| Parquet, the rule table | 1.22 | |
| Arrow IPC | 1.00 | |

The memory free a first sort needs is the estimate times 4.5 for the
whole read (about 5.4 to 5.6 GB for a 1 GB JSON file of those kinds, and
about 14 GB for a 1 GB CSV file of small numbers, whose values are
smaller than their offsets), and then, with the table held, its own
estimate (`Whole::sort_estimate`, "Available memory") times 2.0 for the
sort itself; a later sort of a table already held needs only the
latter.
Parquet files a bound can't be found for (`NotHeld::Unknown`, below) are
refused however much memory there is.

Finding the bound for CSV or JSON passes over the whole file twice: the
walk that counts its rows (none if the grid has counted them already) and
a check of its bytes. The read then passes over it again, so a first
sort or filter reads a CSV or JSON file up to three times. In a release
build from the page cache (the timing test, 1,000,000 rows):

| | Estimate | Whole read | Sort by text | Filter |
|---|---|---|---|---|
| CSV, 38 MB | 132 ms | 186 ms | 37 ms | 15 ms |
| JSON, 70 MB | 188 ms | 452 ms | 36 ms | 15 ms |
| Parquet, 33 MB | 0.5 ms | 20 ms | 34 ms | 4 ms |
| Arrow IPC, 34 MB | 0.1 ms | 13 ms | 31 ms | 5 ms |

So the estimate costs about 3 s a gigabyte of CSV or JSON.

`WHOLE_ROWS` is how many rows a whole read decodes at once.

```rust
pub const HEADROOM: f64 = 4.5;

const WHOLE_ROWS: usize = 8 * STRIDE;
```

`NotHeld` is why a table wasn't read whole: too large (the estimate and
the memory available, for the log); its size in memory can't be told
from the file (a Parquet file, below); or an error reading it, asking for
the memory available, or a table of more rows than a sort can number
(`u32::MAX`, 4,294,967,295, checked before reading). `message` is its
text for the user, given the file's name as the grid shows it
(`grid::shown`): too large names the file and says it is too large to
sort or filter in the memory available now; unknown, that it can't be
sorted or filtered as Mako can't tell how much memory it would need; an
error, that it couldn't be sorted or filtered, and the error. The sort
and the filter give the same refusals, so the texts say "sort or
filter".

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum NotHeld {
    TooLarge { estimate: u64, available: u64 },
    Unknown,
    Failed(Error),
}

impl NotHeld {
    pub fn message(&self, file: &str) -> String {
        match self {
            NotHeld::TooLarge { .. } => format!("{file} is too large to sort or filter in the memory available now."),
            NotHeld::Unknown => format!("{file} can't be sorted or filtered: Mako can't tell how much memory it would need."),
            NotHeld::Failed(e) => format!("{file} couldn't be sorted or filtered: {}.", e.0.trim_end_matches('.')),
        }
    }
}

impl From<Error> for NotHeld {
    fn from(e: Error) -> Self {
        NotHeld::Failed(e)
    }
}
```

`estimate` is the most the table can take in memory, read as a whole
read reads it, found without reading it, or `None` where the file
doesn't say enough to bound it:

- **CSV and JSON:** each value read is a text value, which costs its
  bytes, 4 bytes of offset and a bit of its null bitmap, plus, once a
  column per piece the read decodes (below), one more offset and the
  bitmap's last byte. A value's bytes are never more than its text in
  the file (quotes, separators, escapes and JSON's keys are dropped), with
  two exceptions: a byte that isn't UTF-8 is replaced by a 3-byte `�` (see
  `decode`), and a JSON value nested in an object or list is written back
  by `serde_json` (`AsText`), which escapes a raw control character (one
  below U+0020; JSON's own rules forbid them unescaped, but Arrow's reader
  takes them) as up to 6 bytes (`\u0001`), a tab or carriage return as
  2 (`\t`, `\r`). It escapes nothing else the
  file doesn't already hold escaped: quotes and backslashes in a string
  are escaped in the file too, and other characters are written as they
  are. So the bound is the rows (the walk's exact count, `Text::count`)
  times the columns times 4.125, plus 5 bytes a column for each piece,
  plus the file's bytes after the header (after an array's `[`, the rest
  of the file, so a key's array counts what follows it too), plus 2
  bytes for each byte that isn't UTF-8 and, for JSON, 1 for each tab or
  carriage return and 5 for each other control byte but a line's end
  (`scan`, one pass over the file counting them). An array's whitespace
  between and inside its items (a pretty-printed file's indentation) is
  in the bytes counted and not in what is held, so the bound is looser
  there, never under. A value a record
  lacks (a short CSV row padded with nulls, a JSON object without some
  keys) costs its offset and bit with no byte in the file, which is why
  the rows and columns are counted rather than the bytes scaled. The
  pieces are bounded by the read's own rule (`fit`): each is `WHOLE_ROWS`
  records or stops where the next record would take it past the budget,
  so the short ones, together with the record after each, cost more than
  the budget each, and there are fewer than twice the read's whole cost
  over the budget.
- **Parquet:** a top-level text or binary column whose every chunk has a
  dictionary page and data pages that are all dictionary-encoded is read
  as an Arrow dictionary (an `Int32` key a value, and the row group's
  dictionary once, shared by its batches): it costs its values times 5
  (the key and a null bit), the dictionary's bytes and 8 bytes an entry.
  The chunk's list of encodings can't tell such a chunk from one whose
  dictionary filled and whose later pages fell back to plain (both list
  `PLAIN` and `RLE_DICTIONARY`), so each data page's own header is read
  for its encoding (`read_page_header`, a parser of just the fields
  needed in Parquet's Thrift encoding, walking the chunk page by page;
  see "Reading page headers"). A
  chunk that fell back is read as plain text: as a dictionary, the batch
  at the switch would expand its rows to text and every later batch would
  build a dictionary of its own. Every other column chunk costs its
  values (nulls included) times what each costs as the Arrow type it is
  read as (the schema's leaves, in order: a struct's fields, a list's or
  map's items): a fixed-width type's width (a decimal's 16 or 32 bytes
  however small its pages, a dictionary's key and value), text's or
  binary's offset, view or key; plus a byte for its null bits and 8 for
  each level of lists it is in (their offsets). Text and binary there add
  their data: the decoded size, when the writer recorded it; else, from
  the pages' headers, the dictionary-encoded pages' values times the
  dictionary's longest value, and the plain and `DELTA_LENGTH_BYTE_ARRAY`
  pages' decoded size (they hold every value's bytes), counting the
  dictionary-encoded values as the more of the pages' count and the
  footer's. A dictionary page is read, for its size and longest value,
  only when its header gives its decoded size, as the format requires,
  and that is at most the budget, and it is decompressed here to at most
  that size (see "Reading page headers"). What a chunk's headers said is
  kept for the table's life (`pages_read`, by the chunk's place and
  length), so a later estimate, or the read's choice of dictionary
  columns, doesn't walk them or decompress the dictionary again. A page written as `DELTA_BYTE_ARRAY`,
  which stores each value as a change from the one before, so that its
  size bounds nothing, or in any other encoding, a header that can't be
  read, a dictionary page too large or unreadable, or a schema whose
  leaves don't match the file's columns, makes the estimate `None`. Plus
  32 bytes a column for each batch read.
- **Arrow IPC:** every record batch's `decoded_size` (its body, and when
  compressed the uncompressed lengths), and the dictionaries'. Arrow's
  decompression stops at those lengths, so this is an upper bound on the
  buffers.

`whole` reserves in the process's `MEMORY` (below), asking the system
for the memory available (`available_memory`) just before it reserves,
after the count and the estimate's byte scan, which can take seconds, so
a read that ended meanwhile is counted as what it holds; `whole_in`
takes the pool and how to ask, and `whole_within` a fixed figure, with a
pool of its own, for the tests. The whole table's own later
reservations (a mended dictionary's copy, below) go to `MEMORY` unless
it is given another pool (`Whole::reserving_in`, which the grid's sheet
does with its own). A read stops, as an error (`STOPPED`),
once the table's `Stop` is set (`stop_with`; the grid sets it when its
page goes): the CSV and JSON walk checks it every 1,024 records, the
byte scan every megabyte, and a whole read before each batch. `Stop::or`
makes a stop that is set when either of two is: the grid's filter runs
under its reader's stop or its own cancel (`grid.md`, "Sorting and
filtering"), and setting the one made sets the cancel, never the
reader's. In a
test-hooks build a `Stop` can be made to stop itself at its nth check
(`Stop::after`) and counts its checks (`Stop::checks`), or call a hook
at each (`Stop::hooked`: a test holds a filter there while it cancels
it from another thread), so the tests can
stop a read or a sort at a known point; those tests run only in a
test-hooks build (`cargo test --features test-hooks`): the manual check
runs them in its macOS step 5, and its Linux step 2 only builds that
build. `check` is the crate's own. The table's own state is
unchanged by either, so a refused or failed table still pages as before.

```rust
impl Table {
    pub fn estimate(&mut self) -> Result<Option<u64>> {
        let columns = self.schema.fields().len() as u64;
        match &mut self.source {
            Source::Text(t) => guarded(|| t.estimate(columns).map(Some)),
            Source::Parquet(p) => guarded(|| p.estimate()),
            Source::Ipc(i) => guarded(|| i.estimate().map(Some)),
        }
    }

    pub fn stop_with(&mut self, stop: Stop) {
        if let Source::Text(t) = &mut self.source {
            t.stop = stop.clone();
        }
        self.stop = stop;
    }

    pub fn stop(&self) -> &Stop {
        &self.stop
    }

    pub fn whole(&mut self) -> std::result::Result<Whole, NotHeld> {
        self.whole_in(&MEMORY, &available_memory)
    }

    pub fn whole_within(&mut self, available: u64) -> std::result::Result<Whole, NotHeld> {
        self.whole_in(&Pool::new(), &|| Ok(available))
    }

    pub fn whole_in(&mut self, pool: &Pool, available: &dyn Fn() -> Result<u64>) -> std::result::Result<Whole, NotHeld> {
        let total = match &mut self.source {
            Source::Text(t) => guarded(|| t.count())?,
            Source::Parquet(p) => p.total(),
            Source::Ipc(i) => i.total(),
        };
        too_many_rows(total)?;
        let Some(estimate) = self.estimate()? else {
            return Err(NotHeld::Unknown);
        };
        self.stop.check()?;
        let _reserved = pool.reserve_within(estimate, available()?, HEADROOM)?;
        let (source, stop) = (&mut self.source, &self.stop);
        let batches = guarded(|| match source {
            Source::Text(t) => t.whole(),
            Source::Parquet(p) => p.whole(stop),
            Source::Ipc(i) => i.whole(stop),
        })?;
        let text = matches!(self.source, Source::Text(_));
        let schema = match batches.first() {
            Some(batch) if !text => batch.schema(),
            _ => self.schema.clone(),
        };
        Ok(Whole::new(schema, text, batches)?)
    }
}
```

A whole read of CSV or JSON reads its records `WHOLE_ROWS` at a time,
each piece as a window's read is (`fit`, then `decode`, which replaces
bytes that aren't UTF-8): so a record too long for one read is an error
here too, naming its row. Parquet is read in batches of `WHOLE_ROWS`,
with the dictionary columns above asked for as dictionaries; when there
are any, a row group at a time, so that no batch spans two row groups'
dictionaries (Arrow's reader would expand such a batch to plain text and
pack a dictionary of its own for it). What the grid shows, and how they
sort and compare, are the same as for plain text (Arrow's display,
comparators and comparisons take dictionaries). Arrow IPC is
read batch by batch as the file has them. Each checks that it read the
rows its file's footer or headers count.

```rust
struct Scanned {
    not_utf8: u64,
    control: u64,
    short: u64,
}

fn scan(file: &File, from: u64, stop: &Stop) -> Result<Scanned> {
    let mut f = file;
    f.seek(SeekFrom::Start(from))?;
    let mut reader = BufReader::with_capacity(1 << 20, f);
    let mut found = Scanned { not_utf8: 0, control: 0, short: 0 };
    let mut carry = Vec::new();
    loop {
        stop.check()?;
        let buf = reader.fill_buf()?;
        let end = buf.is_empty();
        found.control += buf.iter().filter(|&&b| b < 0x20 && b != b'\n').count() as u64;
        found.short += buf.iter().filter(|&&b| b == b'\t' || b == b'\r').count() as u64;
        let mut bytes = std::mem::take(&mut carry);
        bytes.extend_from_slice(buf);
        let n = buf.len();
        reader.consume(n);
        let chunks: Vec<_> = bytes.utf8_chunks().collect();
        for (k, chunk) in chunks.iter().enumerate() {
            let invalid = chunk.invalid();
            if !end && k + 1 == chunks.len() && (1..4).contains(&invalid.len()) {
                carry = invalid.to_vec();
            } else {
                found.not_utf8 += invalid.len() as u64;
            }
        }
        if end {
            return Ok(found);
        }
    }
}

fn too_many_rows(total: usize) -> std::result::Result<(), NotHeld> {
    if u32::try_from(total).is_err() {
        return Err(NotHeld::Failed(Error(format!(
            "the table has {total} rows, more than the {} a sort or filter can number",
            u32::MAX
        ))));
    }
    Ok(())
}

impl Text {
    fn estimate(&mut self, columns: u64) -> Result<u64> {
        let from = self.checkpoints[0];
        let rows = self.count()? as u64;
        let bytes = self.file.metadata()?.len().saturating_sub(from.offset);
        let scanned = scan(&self.file, from.offset, &self.stop)?;
        let escapes = if self.shape == Shape::Csv { 0 } else { 5 * (scanned.control - scanned.short) + scanned.short };
        let grown = (2 * scanned.not_utf8).saturating_add(escapes);
        let fields = bytes.saturating_add(rows);
        let cost = self.per_byte().saturating_mul(bytes.saturating_add(grown)).saturating_add(16 * fields);
        let pieces = rows / WHOLE_ROWS as u64 + 2 + 2 * cost / BUDGET as u64;
        let offsets = rows.saturating_mul(columns).saturating_mul(33) / 8;
        Ok(offsets
            .saturating_add(pieces.saturating_mul(columns).saturating_mul(5))
            .saturating_add(bytes)
            .saturating_add(grown))
    }

    fn whole(&self) -> Result<Vec<RecordBatch>> {
        let (mut at, mut row, mut batches) = (self.checkpoints[0], 0usize, Vec::new());
        loop {
            self.stop.check()?;
            let fit = self.fit(at, WHOLE_ROWS)?;
            if fit.rows == 0 {
                if fit.at_end {
                    return Ok(batches);
                }
                return error(format!("row {row} is too long to read: it would take more than the {} MB one read may hold", BUDGET >> 20));
            }
            batches.extend(self.decode(at, &fit)?);
            row += fit.rows;
            if fit.at_end {
                return Ok(batches);
            }
            at = fit.next;
        }
    }
}

impl ParquetFile {
    fn estimate(&self) -> Result<Option<u64>> {
        let (types, firsts) = self.leaf_types();
        let metadata = self.meta.metadata();
        let columns = metadata.file_metadata().schema_descr().num_columns();
        if types.len() != columns {
            return Ok(None);
        }
        let as_dictionary = self.as_dictionary()?;
        let groups = metadata.row_groups();
        let pieces = (self.total() / WHOLE_ROWS + groups.len() + 1) as u64;
        let mut total = pieces.saturating_mul(columns as u64).saturating_mul(32);
        for group in groups {
            for (leaf, (column, kind)) in group.columns().iter().zip(&types).enumerate() {
                let values = column.num_values().max(0) as u64;
                let levels = 1 + 8 * column.column_descr().max_rep_level().max(0) as u64;
                let kept = firsts.iter().position(|&f| f == leaf).is_some_and(|field| as_dictionary[field]);
                let size = if kept {
                    let Some(Pages { dictionary: Some(dictionary), .. }) = self.pages(column)? else { return Ok(None) };
                    values
                        .saturating_mul(4 + levels)
                        .saturating_add(dictionary.bytes)
                        .saturating_add(dictionary.entries.saturating_mul(8))
                } else {
                    match leaf_cost(kind) {
                        None => return Ok(None),
                        Some(Leaf::Fixed(width)) => values.saturating_mul(width + levels),
                        Some(Leaf::Bytes(each)) => match self.byte_data(column)? {
                            None => return Ok(None),
                            Some(data) => values.saturating_mul(each + levels).saturating_add(data),
                        },
                    }
                };
                total = total.saturating_add(size);
            }
        }
        Ok(Some(total))
    }

    fn leaf_types(&self) -> (Vec<DataType>, Vec<usize>) {
        let (mut types, mut firsts) = (Vec::new(), Vec::new());
        for field in self.meta.schema().fields() {
            firsts.push(types.len());
            leaves(field.data_type(), &mut types);
        }
        (types, firsts)
    }

    fn as_dictionary(&self) -> Result<Vec<bool>> {
        let (types, firsts) = self.leaf_types();
        let groups = self.meta.metadata().row_groups();
        self.meta
            .schema()
            .fields()
            .iter()
            .zip(&firsts)
            .map(|(field, &leaf)| {
                let text = matches!(field.data_type(), DataType::Utf8 | DataType::LargeUtf8 | DataType::Binary | DataType::LargeBinary);
                if !text || types.len() != self.meta.metadata().file_metadata().schema_descr().num_columns() || groups.is_empty() {
                    return Ok(false);
                }
                for group in groups {
                    let Some(column) = group.columns().get(leaf) else { return Ok(false) };
                    match self.pages(column)? {
                        Some(Pages { dictionary: Some(_), fell_back: false, .. }) => {}
                        _ => return Ok(false),
                    }
                }
                Ok(true)
            })
            .collect()
    }

    fn byte_data(&self, column: &ColumnChunkMetaData) -> Result<Option<u64>> {
        use parquet::basic::Type;
        let values = column.num_values().max(0) as u64;
        if column.column_type() == Type::FIXED_LEN_BYTE_ARRAY {
            let width = column.column_descr().type_length().max(0) as u64;
            return Ok(Some(values.saturating_mul(width)));
        }
        if let Some(bytes) = column.unencoded_byte_array_data_bytes() {
            return Ok(u64::try_from(bytes).ok());
        }
        let Some(pages) = self.pages(column)? else { return Ok(None) };
        let looked_up = match (&pages.dictionary, pages.dictionary_values) {
            (_, 0) => 0,
            (Some(dictionary), n) => n.max(values).saturating_mul(dictionary.longest),
            (None, _) => return Ok(None),
        };
        Ok(Some(looked_up.saturating_add(pages.other_bytes)))
    }

    fn pages(&self, column: &ColumnChunkMetaData) -> Result<Option<Pages>> {
        let key = column.byte_range();
        if let Some(found) = self.pages_read.borrow().get(&key) {
            return Ok(found.clone());
        }
        let found = self.read_pages(column)?;
        self.pages_read.borrow_mut().insert(key, found.clone());
        Ok(found)
    }

    fn read_pages(&self, column: &ColumnChunkMetaData) -> Result<Option<Pages>> {
        Ok(self.walk_pages(column)?.0)
    }

    fn walk_pages(&self, column: &ColumnChunkMetaData) -> Result<(Option<Pages>, u64)> {
        let (start, length) = column.byte_range();
        let size = self.file.metadata()?.len();
        let Some(end) = start.checked_add(length).filter(|&end| end <= size) else { return Ok((None, 0)) };
        let values = column.num_values().max(0) as u64;
        let most_pages = values.saturating_add(OTHER_PAGES).min(length / MIN_PAGE + 1);
        let mut window = ChunkBytes::new(&self.file, end);
        let mut found = Pages { dictionary: None, dictionary_values: 0, other_bytes: 0, fell_back: false };
        let (mut at, mut pages) = (start, 0u64);
        let none = |window: &ChunkBytes| Ok((None, window.reads));
        while at < end {
            pages += 1;
            if pages > most_pages {
                return none(&window);
            }
            let Some((header, size)) = window.header(at)? else { return none(&window) };
            let body = at + size;
            let Some(next) = body.checked_add(header.stored).filter(|&next| next <= end && next > at) else { return none(&window) };
            if matches!(header.kind, PAGE_DATA | PAGE_DATA_V2) && header.values == 0 {
                return none(&window);
            }
            match header.kind {
                PAGE_DICTIONARY if at == start => {
                    if header.decoded > BUDGET as u64 || header.stored > BUDGET as u64 {
                        return none(&window);
                    }
                    let mut stored = vec![0u8; header.stored as usize];
                    let mut f = &self.file;
                    f.seek(SeekFrom::Start(body))?;
                    f.read_exact(&mut stored)?;
                    window.reads += 1;
                    let Some(plain) = decompressed(column.compression(), &stored, header.decoded as usize) else { return none(&window) };
                    let Some(dictionary) = dictionary_values(&plain, header.values) else { return none(&window) };
                    found.dictionary = Some(dictionary);
                }
                PAGE_DATA | PAGE_DATA_V2 => match header.encoding {
                    ENCODING_PLAIN_DICTIONARY | ENCODING_RLE_DICTIONARY => {
                        found.dictionary_values = found.dictionary_values.saturating_add(header.values);
                    }
                    ENCODING_PLAIN | ENCODING_DELTA_LENGTH_BYTE_ARRAY => {
                        found.fell_back = true;
                        found.other_bytes = found.other_bytes.saturating_add(header.decoded);
                    }
                    _ => return none(&window),
                },
                PAGE_INDEX => {}
                _ => return none(&window),
            }
            at = next;
        }
        Ok((Some(found), window.reads))
    }

    fn whole(&self, stop: &Stop) -> Result<Vec<RecordBatch>> {
        let as_dictionary = self.as_dictionary()?;
        let meta = if as_dictionary.contains(&true) {
            let fields: Vec<Field> = self
                .meta
                .schema()
                .fields()
                .iter()
                .zip(&as_dictionary)
                .map(|(f, &dictionary)| {
                    let kind = if dictionary {
                        DataType::Dictionary(Box::new(DataType::Int32), Box::new(f.data_type().clone()))
                    } else {
                        f.data_type().clone()
                    };
                    f.as_ref().clone().with_data_type(kind)
                })
                .collect();
            let options = ArrowReaderOptions::new().with_schema(Arc::new(Schema::new(fields)));
            ArrowReaderMetadata::try_new(self.meta.metadata().clone(), options)?
        } else {
            self.meta.clone()
        };
        let groups: Vec<Vec<usize>> = if as_dictionary.contains(&true) {
            (0..self.meta.metadata().num_row_groups()).map(|g| vec![g]).collect()
        } else {
            vec![(0..self.meta.metadata().num_row_groups()).collect()]
        };
        let mut batches = Vec::new();
        for chosen in groups {
            let reader = ParquetRecordBatchReaderBuilder::new_with_metadata(self.file.try_clone()?, meta.clone())
                .with_row_groups(chosen)
                .with_batch_size(WHOLE_ROWS)
                .build()?;
            for batch in reader {
                stop.check()?;
                batches.push(batch?);
            }
        }
        if batches.iter().map(RecordBatch::num_rows).sum::<usize>() != self.total() {
            return error("the rows read don't match the Parquet file's footer");
        }
        Ok(batches)
    }
}

enum Leaf {
    Fixed(u64),
    Bytes(u64),
}

fn leaf_cost(kind: &DataType) -> Option<Leaf> {
    Some(match kind {
        DataType::Null => Leaf::Fixed(0),
        DataType::Boolean => Leaf::Fixed(1),
        DataType::FixedSizeBinary(n) => Leaf::Fixed(u64::try_from(*n).ok()?),
        DataType::Utf8 | DataType::Binary => Leaf::Bytes(4),
        DataType::LargeUtf8 | DataType::LargeBinary => Leaf::Bytes(8),
        DataType::Utf8View | DataType::BinaryView => Leaf::Bytes(16),
        DataType::Dictionary(key, value) => {
            let key = key.primitive_width()? as u64;
            match leaf_cost(value)? {
                Leaf::Fixed(width) => Leaf::Fixed(key + width),
                Leaf::Bytes(each) => Leaf::Bytes(key + each),
            }
        }
        kind => Leaf::Fixed(kind.primitive_width()? as u64),
    })
}

fn leaves(kind: &DataType, out: &mut Vec<DataType>) {
    match kind {
        DataType::Struct(fields) => fields.iter().for_each(|f| leaves(f.data_type(), out)),
        DataType::List(f)
        | DataType::LargeList(f)
        | DataType::ListView(f)
        | DataType::LargeListView(f)
        | DataType::FixedSizeList(f, _)
        | DataType::Map(f, _) => leaves(f.data_type(), out),
        kind => out.push(kind.clone()),
    }
}

fn dictionary_values(plain: &[u8], entries: u64) -> Option<DictionaryPage> {
    let mut page = DictionaryPage { entries, bytes: 0, longest: 0 };
    let mut at = 0usize;
    for _ in 0..entries {
        let &[a, b, c, d] = plain.get(at..at.checked_add(4)?)? else { return None };
        let len = u32::from_le_bytes([a, b, c, d]) as usize;
        at = at.checked_add(4)?.checked_add(len).filter(|&end| end <= plain.len())?;
        page.bytes += len as u64;
        page.longest = page.longest.max(len as u64);
    }
    Some(page)
}

fn decompressed(codec: parquet::basic::Compression, stored: &[u8], decoded: usize) -> Option<Vec<u8>> {
    use parquet::basic::Compression;
    let bounded = |reader: &mut dyn Read| {
        let mut out = Vec::new();
        reader.take(decoded as u64 + 1).read_to_end(&mut out).ok()?;
        (out.len() == decoded).then_some(out)
    };
    let raw = |block: &[u8], out: &mut [u8]| lz4_flex::block::decompress_into(block, out).ok().filter(|&n| n == out.len());
    match codec {
        Compression::UNCOMPRESSED => (stored.len() == decoded).then(|| stored.to_vec()),
        Compression::SNAPPY => {
            if snap::raw::decompress_len(stored).ok()? != decoded {
                return None;
            }
            let mut out = vec![0u8; decoded];
            snap::raw::Decoder::new().decompress(stored, &mut out).ok().filter(|&n| n == decoded)?;
            Some(out)
        }
        Compression::GZIP(_) => bounded(&mut flate2::read::MultiGzDecoder::new(stored)),
        Compression::BROTLI(_) => {
            if stored.first().is_some_and(|b| b & 0x7F == 0x11) {
                return None;
            }
            let mut reader = brotli_decompressor::Decompressor::new(stored, 4096);
            reader.set_parameter(brotli_decompressor::BrotliDecoderParameter::BROTLI_DECODER_PARAM_LARGE_WINDOW, 0);
            bounded(&mut reader)
        }
        Compression::ZSTD(_) => bounded(&mut zstd::stream::read::Decoder::with_buffer(stored).ok()?),
        Compression::LZ4_RAW => {
            let mut out = vec![0u8; decoded];
            raw(stored, &mut out)?;
            Some(out)
        }
        Compression::LZ4 => {
            let blocks = hadoop_blocks(stored, decoded);
            if !blocks.is_empty() {
                let mut out = vec![0u8; decoded];
                let mut filled = 0;
                for (block, want) in blocks {
                    raw(block, &mut out[filled..filled + want])?;
                    filled += want;
                }
                return Some(out);
            }
            if let Some(framed) = bounded(&mut lz4_flex::frame::FrameDecoder::new(stored)) {
                return Some(framed);
            }
            let mut out = vec![0u8; decoded];
            raw(stored, &mut out)?;
            Some(out)
        }
        _ => None,
    }
}

fn hadoop_blocks(mut input: &[u8], decoded: usize) -> Vec<(&[u8], usize)> {
    let (mut blocks, mut total) = (Vec::new(), 0usize);
    while !input.is_empty() {
        let Some((head, rest)) = input.split_at_checked(8) else { return Vec::new() };
        let size = |b: &[u8]| u32::from_be_bytes([b[0], b[1], b[2], b[3]]) as usize;
        let (want, have) = (size(&head[..4]), size(&head[4..]));
        let Some(block) = rest.get(..have) else { return Vec::new() };
        total = match total.checked_add(want).filter(|&t| t <= decoded) {
            Some(total) => total,
            None => return Vec::new(),
        };
        blocks.push((block, want));
        input = &rest[have..];
    }
    if total == decoded { blocks } else { Vec::new() }
}

#[derive(Clone)]
struct DictionaryPage {
    entries: u64,
    bytes: u64,
    longest: u64,
}

#[derive(Clone)]
struct Pages {
    dictionary: Option<DictionaryPage>,
    dictionary_values: u64,
    other_bytes: u64,
    fell_back: bool,
}
```

### Reading page headers

A Parquet file is data from anywhere, and its page headers are read here
by hand (Arrow's own parser is private to its crate). What is trusted is
only what the walk can't check: the footer's offsets, sizes and counts of
values for each column chunk (checked against the file's length, and
bounding the walk), and that a header which parses describes its page.
A header is a Thrift compact struct; `Thrift` reads its fields, skipping
those it doesn't need of any type, at most 32 structs deep, with every
length checked against the bytes and every field id kept to an `i16`, as
Thrift's are, so no input makes it read past its bytes, overflow or
recurse without end. `page_header` keeps a header only when the fields
the format requires are there with the types it gives them: the page's
type and its decoded and stored sizes, each an `i32` from 0 to
`i32::MAX`; and for a data, dictionary or version-2 data page, the count
of values and the encoding from that kind's own sub-header (fields 5, 7
and 8; one in another kind's is not taken). Anything less is no header,
and the estimate can't be told: a size given in another type can't
stand in for a missing one (it would read as 0, and let a page of any
size through the budget), and a run of zero bytes is not a run of empty
pages.

The walk (`walk_pages`) reads the chunk through one window of
`WINDOW` bytes (`ChunkBytes`), and gives a header at most `HEADER_MOST`
bytes: a header that doesn't end within them is no header. So after the
first read, a read happens only when a header's 64 KB runs past the
window, and each read moves the window at least 64 KB on: a chunk costs
its first read, at most one more per 64 KB of it, whatever its pages,
and one read of its dictionary page when it has one. It stops, as "can't tell", at the page
after the footer's count of values for the chunk plus `OTHER_PAGES` (each
data page holds at least one value; the rest are the dictionary and
index pages), or after one page per `MIN_PAGE` bytes, at a page whose
stored size runs past the chunk's end, or at a data page holding no
values. Its worst cases, made by hand (the tests; release build, a chunk
of 8.4 MB whose footer counts 3,000,000 values): 8-byte index pages, 128
reads in 23 ms (2.7 s a gigabyte); headers of 4 KB, 127 reads in 1.3 ms.

A dictionary page the estimate reads (`walk_pages`, the first page of a
chunk) is read and decompressed here, not by Parquet's reader.
`decompressed` gives at most the decoded size its header gives (and that
is at most the budget), and a page that decodes to more or less is
"can't tell". Parquet's own decoders for GZIP, Brotli and LZ4 frames read
a page to its end before they compare it with the header, so a small
page that decodes to a gigabyte would take a gigabyte. Here GZIP,
Brotli, Zstd and LZ4 frames are read for at most one byte past the
header's size; Snappy's own length is checked first; LZ4 blocks (raw, or
in Hadoop's framing, whose block sizes must add up to the header's size
before anything is decoded) decode into one buffer of the header's size,
made only for the path taken; LZO and any other codec are "can't tell".

That bounds the output, not each decoder's own working memory, which is
what its format lets a stream ask for. As the libraries set them (from
their limits, not measured here, except Brotli's large window): GZIP's
window is 32 KB; Snappy and LZ4 blocks need none beyond the output; an
LZ4 frame's blocks are at most 4 MB, so its decoder holds about 8 MB;
Brotli's window is at most 16 MB in the standard format (RFC 7932, the
one Parquet names); Zstd's is left at the library's default limit,
`2^27` bytes (128 MB), past which it refuses the stream. Brotli's
decoder also takes large-window streams, an extension outside RFC 7932
whose window can be a gigabyte: an 826-byte one made Brotli's own reader
hold 1,056 MB at peak while it gave 1 MB of output
(`brotli_large_window_peak`). The estimate refuses a stream that marks a
large window (its first byte's low seven bits `0x11`) and turns the
decoder's large window off besides; refused, that stream cost 80 KB.
The decoders are those Parquet itself brings, at its versions
(`brotli-decompressor` under Parquet's `brotli`).

This bounds only the estimate. The whole-table read, and the grid's
paging (W6; "The memory budget"), decompress pages through Parquet's
reader, so a page made to decompress to far more than its header says
can still take that much memory there. That is a known limit, not yet
closed.

```rust
const MIN_PAGE: u64 = 8;

const HEADER_MOST: usize = 64 << 10;

const WINDOW: usize = 2 * HEADER_MOST;

const OTHER_PAGES: u64 = 8;

const PAGE_DATA: i64 = 0;
const PAGE_INDEX: i64 = 1;
const PAGE_DICTIONARY: i64 = 2;
const PAGE_DATA_V2: i64 = 3;
const ENCODING_PLAIN: i64 = 0;
const ENCODING_PLAIN_DICTIONARY: i64 = 2;
const ENCODING_DELTA_LENGTH_BYTE_ARRAY: i64 = 6;
const ENCODING_RLE_DICTIONARY: i64 = 8;

#[derive(Default)]
struct PageHeader {
    kind: i64,
    decoded: u64,
    stored: u64,
    values: u64,
    encoding: i64,
    seen: u8,
}

const SEEN_KIND: u8 = 1;
const SEEN_DECODED: u8 = 2;
const SEEN_STORED: u8 = 4;
const SEEN_VALUES: u8 = 8;
const SEEN_ENCODING: u8 = 16;
const SEEN_REQUIRED: u8 = SEEN_KIND | SEEN_DECODED | SEEN_STORED;

struct ChunkBytes<'a> {
    file: &'a File,
    start: u64,
    end: u64,
    bytes: Vec<u8>,
    reads: u64,
}

impl ChunkBytes<'_> {
    fn new(file: &File, end: u64) -> ChunkBytes<'_> {
        ChunkBytes { file, start: 0, end, bytes: Vec::new(), reads: 0 }
    }

    fn at(&mut self, at: u64, want: usize) -> Result<&[u8]> {
        let until = at.saturating_add(want as u64).min(self.end);
        let held = self.start.saturating_add(self.bytes.len() as u64);
        if at < self.start || until > held {
            let n = (WINDOW as u64).min(self.end.saturating_sub(at)) as usize;
            self.bytes.resize(n, 0);
            let mut f = self.file;
            f.seek(SeekFrom::Start(at))?;
            f.read_exact(&mut self.bytes)?;
            (self.start, self.reads) = (at, self.reads + 1);
        }
        let from = (at - self.start) as usize;
        Ok(&self.bytes[from..from + (until - at) as usize])
    }

    fn header(&mut self, at: u64) -> Result<Option<(PageHeader, u64)>> {
        let bytes = self.at(at, HEADER_MOST)?;
        let mut reader = Thrift { bytes, at: 0 };
        Ok(reader.page_header().map(|h| (h, reader.at as u64)))
    }
}

struct Thrift<'a> {
    bytes: &'a [u8],
    at: usize,
}

impl Thrift<'_> {
    fn byte(&mut self) -> Option<u8> {
        let b = *self.bytes.get(self.at)?;
        self.at += 1;
        Some(b)
    }

    fn varint(&mut self) -> Option<u64> {
        let mut value = 0u64;
        for shift in (0..64).step_by(7) {
            let b = self.byte()?;
            value |= u64::from(b & 0x7F) << shift;
            if b & 0x80 == 0 {
                return Some(value);
            }
        }
        None
    }

    fn int(&mut self) -> Option<i64> {
        let v = self.varint()?;
        Some((v >> 1) as i64 ^ -((v & 1) as i64))
    }

    fn fields(&mut self, mut each: impl FnMut(&mut Self, i64, u8) -> Option<()>) -> Option<()> {
        let mut id = 0i64;
        loop {
            let b = self.byte()?;
            if b == 0 {
                return Some(());
            }
            let (delta, kind) = (b >> 4, b & 0x0F);
            id = if delta == 0 { self.int()? } else { id.checked_add(i64::from(delta))? };
            if i16::try_from(id).is_err() {
                return None;
            }
            each(self, id, kind)?;
        }
    }

    fn skip(&mut self, kind: u8, depth: u32) -> Option<()> {
        if depth > 32 {
            return None;
        }
        match kind {
            1 | 2 => Some(()),
            3 => self.byte().map(|_| ()),
            4..=6 => self.varint().map(|_| ()),
            7 => {
                self.at = self.at.checked_add(8).filter(|&a| a <= self.bytes.len())?;
                Some(())
            }
            8 => {
                let len = usize::try_from(self.varint()?).ok()?;
                self.at = self.at.checked_add(len).filter(|&a| a <= self.bytes.len())?;
                Some(())
            }
            9 | 10 => {
                let head = self.byte()?;
                let size = if head >> 4 == 15 { self.varint()? } else { u64::from(head >> 4) };
                for _ in 0..size {
                    self.element(head & 0x0F, depth)?;
                }
                Some(())
            }
            11 => {
                let size = self.varint()?;
                if size > 0 {
                    let kinds = self.byte()?;
                    for _ in 0..size {
                        self.element(kinds >> 4, depth)?;
                        self.element(kinds & 0x0F, depth)?;
                    }
                }
                Some(())
            }
            12 => self.fields(|r, _, k| r.skip(k, depth + 1)),
            _ => None,
        }
    }

    fn element(&mut self, kind: u8, depth: u32) -> Option<()> {
        if kind == 1 || kind == 2 {
            self.byte().map(|_| ())
        } else {
            self.skip(kind, depth + 1)
        }
    }

    fn page_header(&mut self) -> Option<PageHeader> {
        let mut h = PageHeader::default();
        // Each page kind's own header (5 data, 7 dictionary, 8 data v2): its
        // count of values and encoding, when given.
        let mut own: [(Option<u64>, Option<i64>); 3] = [(None, None); 3];
        let int32 = |r: &mut Self| r.int().filter(|v| i32::try_from(*v).is_ok());
        let size = |v: i64| u64::try_from(v).ok();
        self.fields(|r, id, kind| match (id, kind) {
            (1, 5) => int32(r).map(|v| h.kind = v).map(|_| h.seen |= SEEN_KIND),
            (2, 5) => size(int32(r)?).map(|v| h.decoded = v).map(|_| h.seen |= SEEN_DECODED),
            (3, 5) => size(int32(r)?).map(|v| h.stored = v).map(|_| h.seen |= SEEN_STORED),
            (1..=3, _) => None,
            (5 | 7 | 8, 12) => {
                let slot = match id {
                    5 => 0,
                    7 => 1,
                    _ => 2,
                };
                let (values_field, encoding_field) = if id == 8 { (1, 4) } else { (1, 2) };
                r.fields(|r, inner, kind| match (inner, kind) {
                    (i, 5) if i == values_field => size(int32(r)?).map(|v| own[slot].0 = Some(v)),
                    (i, 5) if i == encoding_field => int32(r).map(|v| own[slot].1 = Some(v)),
                    (i, _) if i == values_field || i == encoding_field => None,
                    (_, k) => r.skip(k, 1),
                })
            }
            (_, k) => r.skip(k, 0),
        })?;
        let mine = match h.kind {
            PAGE_DATA => Some(own[0]),
            PAGE_DICTIONARY => Some(own[1]),
            PAGE_DATA_V2 => Some(own[2]),
            _ => None,
        };
        if let Some((values, encoding)) = mine {
            h.values = values?;
            h.encoding = encoding?;
            h.seen |= SEEN_VALUES | SEEN_ENCODING;
        }
        (h.seen & SEEN_REQUIRED == SEEN_REQUIRED).then_some(h)
    }
}

impl IpcFile {
    fn estimate(&mut self) -> Result<u64> {
        let mut total = self.dictionaries;
        for block in &self.blocks {
            total = total.saturating_add(decoded_size(&mut self.file, block, self.size)?);
        }
        Ok(total)
    }

    fn whole(&mut self, stop: &Stop) -> Result<Vec<RecordBatch>> {
        let mut batches = Vec::new();
        for b in 0..self.blocks.len() {
            stop.check()?;
            self.reader.set_index(b)?;
            let batch = match self.reader.next() {
                Some(batch) => batch?,
                None => return error("the Arrow file ends early"),
            };
            if batch.num_rows() != self.starts[b + 1] - self.starts[b] {
                return error("an Arrow record batch is not the length its header says");
            }
            batches.push(batch);
        }
        Ok(batches)
    }
}
```

### Available memory

`available_memory` is what the system can give now without swapping. In
a test-hooks build, `MAKO_TEST_AVAILABLE_MEMORY` sets it (bytes, read
by `hooked_memory`), so a scenario can see the refusal on a file of any
size; a plain build doesn't read it.

```rust
pub fn available_memory() -> Result<u64> {
    #[cfg(feature = "test-hooks")]
    if let Some(bytes) = hooked_memory(std::env::var("MAKO_TEST_AVAILABLE_MEMORY").ok().as_deref()) {
        return Ok(bytes);
    }
    system_memory()
}

#[cfg(feature = "test-hooks")]
fn hooked_memory(value: Option<&str>) -> Option<u64> {
    value?.trim().parse().ok()
}
```

```rust
#[derive(Debug, Default)]
pub struct Pool(std::sync::Mutex<u64>);

pub static MEMORY: Pool = Pool::new();

#[derive(Debug)]
pub struct Reservation<'a>(&'a Pool, u64);

impl Drop for Reservation<'_> {
    fn drop(&mut self) {
        let mut reserved = self.0.lock();
        *reserved = reserved.saturating_sub(self.1);
    }
}

impl Pool {
    pub const fn new() -> Pool {
        Pool(std::sync::Mutex::new(0))
    }

    fn lock(&self) -> std::sync::MutexGuard<'_, u64> {
        self.0.lock().unwrap_or_else(|e| e.into_inner())
    }

    pub fn reserved(&self) -> u64 {
        *self.lock()
    }

    pub fn reserve_within(&self, estimate: u64, available: u64, headroom: f64) -> std::result::Result<Reservation<'_>, NotHeld> {
        let mut reserved = self.lock();
        let available = available.saturating_sub(*reserved);
        let need = (estimate as f64 * headroom).ceil() as u64;
        if need > available {
            return Err(NotHeld::TooLarge { estimate, available });
        }
        *reserved = reserved.saturating_add(need);
        Ok(Reservation(self, need))
    }
}

pub const SORT_HEADROOM: f64 = 2.0;

pub const STOPPED: &str = "the read was stopped: its page is gone";

#[derive(Debug, Clone, Default)]
pub struct Stop {
    flag: Arc<std::sync::atomic::AtomicBool>,
    also: Option<Arc<std::sync::atomic::AtomicBool>>,
    #[cfg(feature = "test-hooks")]
    after: Option<(Arc<std::sync::atomic::AtomicUsize>, usize)>,
    #[cfg(feature = "test-hooks")]
    hook: Option<Hook>,
}

#[cfg(feature = "test-hooks")]
#[derive(Clone)]
pub struct Hook(Arc<dyn Fn(usize) + Send + Sync>);

#[cfg(feature = "test-hooks")]
impl std::fmt::Debug for Hook {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("Hook")
    }
}

impl Stop {
    #[cfg(feature = "test-hooks")]
    pub fn after(checks: usize) -> Stop {
        Stop { flag: Arc::default(), also: None, after: Some((Arc::default(), checks)), hook: None }
    }

    #[cfg(feature = "test-hooks")]
    pub fn hooked(hook: impl Fn(usize) + Send + Sync + 'static) -> Stop {
        Stop { hook: Some(Hook(Arc::new(hook))), ..Stop::after(usize::MAX) }
    }

    #[cfg(feature = "test-hooks")]
    pub fn checks(&self) -> usize {
        self.after.as_ref().map_or(0, |(n, _)| n.load(std::sync::atomic::Ordering::Relaxed))
    }

    pub fn stop(&self) {
        self.flag.store(true, std::sync::atomic::Ordering::Relaxed);
    }

    pub fn or(&self, other: &Stop) -> Stop {
        Stop {
            flag: other.flag.clone(),
            also: Some(self.flag.clone()),
            #[cfg(feature = "test-hooks")]
            after: self.after.clone(),
            #[cfg(feature = "test-hooks")]
            hook: self.hook.clone(),
        }
    }

    pub fn stopped(&self) -> bool {
        #[cfg(feature = "test-hooks")]
        if let Some((n, at)) = &self.after {
            if n.load(std::sync::atomic::Ordering::Relaxed) >= *at {
                return true;
            }
        }
        self.flag.load(std::sync::atomic::Ordering::Relaxed)
            || self.also.as_ref().is_some_and(|a| a.load(std::sync::atomic::Ordering::Relaxed))
    }

    pub(crate) fn check(&self) -> Result<()> {
        #[cfg(feature = "test-hooks")]
        if let Some((n, _)) = &self.after {
            let made = n.fetch_add(1, std::sync::atomic::Ordering::Relaxed) + 1;
            if let Some(Hook(hook)) = &self.hook {
                hook(made);
            }
        }
        if self.stopped() {
            return error(STOPPED);
        }
        Ok(())
    }
}
```

What is available is the system's, so two tables read whole at once
would each see the memory the other is about to take. So each whole read
and each sort reserves what its check asked for in a `Pool`, the
process's `MEMORY`, for as long as it runs (`Reservation`, dropped when
it ends, failed or not), and the check is against what is available less
what is reserved: a read its estimate times `HEADROOM`, a sort its own
estimate (below) times `SORT_HEADROOM`. The reservation is
conservative: while a read runs, what it has taken already shows in
both the system's figure and the reservation. `Whole::sort_estimate` is
what a sort can allocate: for each key column, its arrays as held (a
join copies them, and a dictionary's ranks and joined values are less)
plus 9 bytes a row (a parsed number or date and its null bit, or a
larger text array's wider offsets), and 4 bytes a row for the order.

`SORT_HEADROOM`, 2.0, keeps D256's proportion. `HEADROOM`, 4.5, leaves
1.75 times over the worst whole-process peak measured over a read, a
sort and a filter together (2.57, the "Filter and sort" column under
"The whole table"; a read alone peaked at 1.44 at worst); a sort's own
reservation carries that proportion over the worst peak a sort alone was
measured to take, 1.12: 1.12 × 1.75 = 1.96, rounded up to 2.0. The sort
was measured (`sort_peak_measure` in `table.tests.md`; release build,
Linux, glibc; one sort in a process of its own after the table's whole
read, the freed heap handed back and the peak reset first; the peak of
resident memory above where it was, over `sort_estimate`), on the files
the read's peak was measured on, by 29 sets of keys:

| File | Keys | Peak ÷ estimate |
|---|---|---|
| Parquet, 150,000 distinct 500-byte values (plain) | id | 1.12 |
| the same | word; word, id | 0.77; 0.76 |
| CSV, the rule table, 1,000,000 rows | id; price; name | 0.88; 0.74; 0.65 |
| the same | day, name; day, price, name | 0.51; 0.45 |
| JSON, the rule table | id; price; name | 0.82; 0.68; 0.60 |
| Parquet, the rule table | id; price; name; day, name | 0.64; 0.63; 0.63; 0.57 |
| Arrow IPC, the rule table | any of five | 0.20 to 0.28 |
| Parquet, 1 KB values as a dictionary, 1 and 2 row groups | word; word, id; id | 0.17; 0.22 to 0.23; 0.60 to 0.63 |

The worst, 1.12, is a small table's (3.6 MB over 3.2 MB), where what
the allocator keeps counts most; on the million-row tables the worst is
0.88. Run with every key set in one process, the peaks read lower (to
0): the allocator served the sort from memory the read had freed, so
each set runs alone. As with the reads' 4.5, these are some files on one
machine, not a proof: the measurement is glibc's on Linux, and macOS's
allocator is unmeasured.

**Linux:** `MemAvailable` from `/proc/meminfo`, the kernel's estimate of
what can be allocated without swapping. It is the whole machine's, so it
is lowered to the room a memory cgroup leaves, when the process is in
one with a limit (a container, a systemd slice).

```rust
#[cfg(target_os = "linux")]
fn system_memory() -> Result<u64> {
    let meminfo = std::fs::read_to_string("/proc/meminfo")?;
    let Some(machine) = mem_available(&meminfo) else {
        return error("the memory available couldn't be read (no MemAvailable in /proc/meminfo)");
    };
    let own = std::fs::read_to_string("/proc/self/cgroup").unwrap_or_default();
    Ok(cgroup_room(&own, Path::new("/sys/fs/cgroup")).map_or(machine, |room| room.min(machine)))
}

#[cfg(target_os = "linux")]
fn mem_available(meminfo: &str) -> Option<u64> {
    let line = meminfo.lines().find(|l| l.starts_with("MemAvailable:"))?;
    let kb: u64 = line.split_whitespace().nth(1)?.parse().ok()?;
    kb.checked_mul(1024)
}
```

`cgroup_room` reads the process's cgroups from `/proc/self/cgroup`: a v1
`memory` controller line, under `memory/`, and the v2 line (`0::`), under
the cgroup root when it is v2 alone or `unified/` beside v1. Each limit of
the cgroup and of every parent up to the mount's root counts, and the
tightest wins. A path the mount doesn't show (a container's cgroup, seen
from inside it) leaves only the root, which inside the container is the
container's own. A cgroup's room is its limit less its use, its use less
the inactive file pages (`inactive_file`, v1's hierarchical
`total_inactive_file`), which the kernel reclaims before refusing memory.
No limit is v2's `max`, or v1's number near `i64::MAX`. v2's
`memory.high` is not read: it is where the kernel starts reclaiming and
slowing the cgroup down, not where it refuses memory or ends a process,
so going past it makes a sort slow, not a crash, which is what the check
is for.

```rust
#[cfg(target_os = "linux")]
fn cgroup_room(own: &str, root: &Path) -> Option<u64> {
    let unified = if root.join("cgroup.controllers").exists() { root.to_path_buf() } else { root.join("unified") };
    let mut room: Option<u64> = None;
    for line in own.lines() {
        let mut parts = line.splitn(3, ':');
        let (Some(_), Some(controllers), Some(path)) = (parts.next(), parts.next(), parts.next()) else { continue };
        let (base, files) = if controllers.is_empty() {
            (unified.clone(), ["memory.max", "memory.current", "inactive_file"])
        } else if controllers.split(',').any(|c| c == "memory") {
            (root.join("memory"), ["memory.limit_in_bytes", "memory.usage_in_bytes", "total_inactive_file"])
        } else {
            continue;
        };
        let mut dir = base.join(path.trim_start_matches('/'));
        loop {
            if let Some(here) = limit_room(&dir, files) {
                room = Some(room.map_or(here, |r| r.min(here)));
            }
            if dir == base || !dir.pop() {
                break;
            }
        }
    }
    room
}

#[cfg(target_os = "linux")]
fn limit_room(dir: &Path, [max, current, inactive]: [&str; 3]) -> Option<u64> {
    let number = |name: &str| std::fs::read_to_string(dir.join(name)).ok()?.trim().parse::<u64>().ok();
    let limit = number(max).filter(|&l| l < 1 << 60)?;
    let used = number(current)?;
    let stat = std::fs::read_to_string(dir.join("memory.stat")).unwrap_or_default();
    let reclaimable = stat
        .lines()
        .find_map(|l| l.strip_prefix(inactive)?.strip_prefix(' ')?.trim().parse::<u64>().ok())
        .unwrap_or(0);
    Some(limit.saturating_sub(used.saturating_sub(reclaimable)))
}
```

**macOS:** `host_statistics64`'s free and inactive pages, what the system
can hand out without compressing or swapping. (`mach_host_self` is
deprecated in the `libc` crate in favour of `mach2`, which the browser
doesn't have.) Elsewhere
there is no reading, and a sort or filter is refused with that error.

```rust
#[cfg(target_os = "macos")]
#[allow(deprecated)]
fn system_memory() -> Result<u64> {
    // SAFETY: plain Mach calls, given a zeroed out-structure and its size
    // in `integer_t`s as its count.
    unsafe {
        let mut stat: libc::vm_statistics64 = std::mem::zeroed();
        let mut count = libc::HOST_VM_INFO64_COUNT;
        let rc = libc::host_statistics64(
            libc::mach_host_self(),
            libc::HOST_VM_INFO64,
            &mut stat as *mut libc::vm_statistics64 as *mut libc::integer_t,
            &mut count,
        );
        if rc != libc::KERN_SUCCESS {
            return error(format!("the memory available couldn't be read (host_statistics64: {rc})"));
        }
        let page = u64::try_from(libc::sysconf(libc::_SC_PAGESIZE)).unwrap_or(4096);
        Ok((u64::from(stat.free_count) + u64::from(stat.inactive_count)).saturating_mul(page))
    }
}

#[cfg(not(any(target_os = "linux", target_os = "macos")))]
fn system_memory() -> Result<u64> {
    error("the memory available can't be read on this system")
}
```

### What is held

`Whole` is its columns (`schema`), whether they are held as text, its
batches as they were read, and the first row of each. For Parquet and
Arrow IPC the columns are what the batches hold, so a Parquet text
column read as a dictionary is a dictionary there (and the grid's own
columns, `Table::schema`, still say text). For CSV and JSON they are the
types the grid shows, over batches that hold every column as text (read
as the viewer reads them, so the grid shows the file's own text); see
"Comparing text-held values". The batches are never joined into one: a join
is a second copy of the table, and W7's measure found such copies most of
a whole read's peak. Rows are numbered from 0 in the file's order, as
`u32` (4 bytes a row), so a table of more than `u32::MAX` (4,294,967,295)
rows is refused before it is read (`too_many_rows`): Parquet and Arrow
IPC by their footers' counts, CSV and JSON by the walk's.

A sort is a list of row numbers in order; a filter, a list of the row
numbers it keeps, in the file's order. Neither copies a value. A sort
key is a column and its direction; a filter is a tree of comparisons of a
column with a value (as the column's type, or a text column as numbers),
`LIKE`, `IS NULL`, and `NOT`, `AND` and `OR`: what the filter bar's
subset of SQL's WHERE (D254) is turned into ("The filter's text").

```rust
pub struct Whole {
    schema: SchemaRef,
    text: bool,
    batches: Vec<RecordBatch>,
    starts: Vec<usize>,
    mended: std::sync::Mutex<std::collections::HashMap<usize, Mended>>,
    pool: &'static Pool,
    #[cfg(feature = "test-hooks")]
    parses: std::sync::atomic::AtomicUsize,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct SortKey {
    pub column: usize,
    pub descending: bool,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Op {
    Eq,
    NotEq,
    Lt,
    LtEq,
    Gt,
    GtEq,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Filter {
    Compare { column: usize, op: Op, value: String },
    CompareAs { column: usize, op: Op, value: String, kind: ReadAs },
    Like { column: usize, pattern: String },
    IsNull { column: usize },
    Not(Box<Filter>),
    And(Box<Filter>, Box<Filter>),
    Or(Box<Filter>, Box<Filter>),
}
```

`locate` finds a row's batch, and its place there, from the batches'
first rows.

```rust
impl Whole {
    fn new(schema: SchemaRef, text: bool, batches: Vec<RecordBatch>) -> Result<Whole> {
        let mut starts = vec![0];
        let mut total = 0usize;
        for batch in &batches {
            total = total.saturating_add(batch.num_rows());
            starts.push(total);
        }
        if u32::try_from(total).is_err() {
            return error(format!("the table has {total} rows, more than {} can be sorted or filtered", u32::MAX));
        }
        Ok(Whole {
            schema,
            text,
            batches,
            starts,
            mended: Default::default(),
            pool: &MEMORY,
            #[cfg(feature = "test-hooks")]
            parses: Default::default(),
        })
    }

    pub fn reserving_in(mut self, pool: &'static Pool) -> Whole {
        self.pool = pool;
        self
    }

    pub fn schema(&self) -> &Schema {
        &self.schema
    }

    pub fn row_count(&self) -> usize {
        self.starts.last().copied().unwrap_or(0)
    }

    pub fn sort_estimate(&self, keys: &[SortKey]) -> u64 {
        let rows = self.row_count() as u64;
        let mut total = rows.saturating_mul(4);
        for key in keys {
            let held: u64 = self
                .batches
                .iter()
                .filter(|b| key.column < b.num_columns())
                .map(|b| b.column(key.column).get_array_memory_size() as u64)
                .sum();
            total = total.saturating_add(held).saturating_add(rows.saturating_mul(9));
        }
        total
    }

    fn locate(&self, row: u32) -> Result<(usize, usize)> {
        let row = row as usize;
        if row >= self.row_count() {
            return error(format!("no row {row}: the table ends before it"));
        }
        let b = self.starts[..self.batches.len()].partition_point(|&s| s <= row) - 1;
        Ok((b, row - self.starts[b]))
    }
}
```

`rows` gives the rows numbered, in the order given, as the grid's text,
at most `MAX_ROWS` of them, by `show`, a batch at a time; `cell` one
value, as `Table::cell` does. A row number past the end is an error.

```rust
impl Whole {
    pub fn rows(&self, rows: &[u32]) -> Result<Vec<Vec<String>>> {
        let rows = &rows[..rows.len().min(MAX_ROWS)];
        let mut by_batch: std::collections::BTreeMap<usize, Vec<(usize, usize)>> = Default::default();
        for (at, &row) in rows.iter().enumerate() {
            let (b, i) = self.locate(row)?;
            by_batch.entry(b).or_default().push((at, i));
        }
        guarded(|| {
            let mut out = vec![Vec::new(); rows.len()];
            for (b, wanted) in by_batch {
                let mut shown = Vec::new();
                show(&self.batches[b], wanted.iter().map(|&(_, i)| i), &mut shown);
                for ((at, _), cells) in wanted.into_iter().zip(shown) {
                    out[at] = cells;
                }
            }
            Ok(out)
        })
    }

    pub fn cell(&self, row: u32, col: usize) -> Result<Option<Cell>> {
        if col >= self.schema.fields().len() {
            return error(format!("no column {col}: the table has {}", self.schema.fields().len()));
        }
        let (b, i) = self.locate(row)?;
        let column = self.batches[b].column(col);
        if column.is_null(i) {
            return Ok(None);
        }
        guarded(|| {
            let (column, zone) = displayable(column);
            let formatter = ArrayFormatter::try_new(column.as_ref(), &FormatOptions::new()).ok();
            Ok(Some(shown(formatter.as_ref(), zone.as_deref(), i)))
        })
    }
}
```

`sorted` orders the rows given (a filter's), or every row, by the keys
in turn: Arrow's comparators, one per key, on the column as it is
compared (`compared`, below). The sort is stable, so rows that tie on
every key keep the order they were given in; empty cells come last
whichever the direction. Each key column is joined across the batches
into one array (parsed, for a text-held one) before the sort, and all of
them are held while it runs and dropped after it; a text column over
2 GB, past what one Arrow text array's offsets reach, is joined as large
text instead. A dictionary column is not joined (Arrow's join appends
every batch's dictionary, and each batch of a row group carries the same
one): `ranked` joins the distinct dictionaries once, sorts their values
once, gives each value its rank (equal values the same), and makes the
key one `u32` rank a row, so a sort by a dictionary column orders by its
values and costs 4 bytes a row.

```rust
impl Whole {
    pub fn sorted(&self, keys: &[SortKey], rows: Option<&[u32]>) -> Result<Vec<u32>> {
        self.sorted_until(keys, rows, &Stop::default())
    }

    pub fn sorted_until(&self, keys: &[SortKey], rows: Option<&[u32]>, stop: &Stop) -> Result<Vec<u32>> {
        stop.check()?;
        let mut order: Vec<u32> = match rows {
            Some(rows) => rows.to_vec(),
            None => (0..self.row_count() as u32).collect(),
        };
        if let Some(&row) = order.iter().find(|&&r| r as usize >= self.row_count()) {
            return error(format!("no row {row}: the table ends before it"));
        }
        if keys.is_empty() || order.len() < 2 {
            return Ok(order);
        }
        guarded(|| {
            use arrow_ord::sort::{LexicographicalComparator, SortColumn};
            let mut columns = Vec::new();
            for key in keys {
                stop.check()?;
                let options = arrow_schema::SortOptions { descending: key.descending, nulls_first: false };
                columns.push(SortColumn { values: self.key(key.column)?, options: Some(options) });
            }
            stop.check()?;
            let comparator = LexicographicalComparator::try_new(&columns)?;
            order.sort_by(|&a, &b| comparator.compare(a as usize, b as usize));
            drop(comparator);
            drop(columns);
            stop.check()?;
            Ok(order)
        })
    }

    fn key(&self, col: usize) -> Result<ArrayRef> {
        self.check(col)?;
        let parts = (0..self.batches.len()).map(|b| self.compared(b, col)).collect::<Result<Vec<_>>>()?;
        if parts.iter().all(|p| p.as_any_dictionary_opt().is_some()) {
            return ranked(&parts);
        }
        if parts.len() == 1 {
            return Ok(parts[0].clone());
        }
        let text: Vec<_> = parts.iter().filter_map(|p| p.as_string_opt::<i32>()).collect();
        if text.len() == parts.len() && text.iter().map(|t| t.values().len()).sum::<usize>() > i32::MAX as usize {
            let large: arrow_array::LargeStringArray = text.iter().flat_map(|t| t.iter()).collect();
            return Ok(Arc::new(large));
        }
        let refs: Vec<&dyn Array> = parts.iter().map(|p| p.as_ref()).collect();
        Ok(arrow_select::concat::concat(&refs)?)
    }

    fn check(&self, col: usize) -> Result<()> {
        if col >= self.schema.fields().len() {
            return error(format!("no column {col}: the table has {}", self.schema.fields().len()));
        }
        Ok(())
    }
}
```

`filtered` first checks every value against its column's type
(`check_filter`), so a value that doesn't parse is an error even on a
table with no rows, and then works a batch at a time (`filtered_until`;
the grid's reader passes its stop), checking the stop before each batch
and at every part of the filter's tree within it, so a stop or a cancel
ends a long filter within one comparison. In a batch each column the
filter names is made ready to compare once (`column_in`: parsed, for a
text-held column, or as another kind for `CompareAs`, and with NaN and
-0.0 made canonical, below) and shared by every comparison of it, so a
run of 2,000 `OR`s on one column parses it once a batch, not 2,000
times; a test-hooks build counts the preparations (`Whole::parses`). What a filter holds beyond the table is one
batch's compared columns and its bitmaps, and the row numbers kept.
`filter_estimate` is what a filter reserves before it runs (`grid.md`,
"Sorting and filtering"): 12 bytes a row for the row numbers kept (4 a
row, up to three times that while the list doubles as it grows), and
twice the columns the filter names in the batch where they are largest
(a text-held column parsed to numbers can be larger than its text).
That bound is reasoned from what the code holds, not measured.
The same check is made on the `Table`, before it is read whole
(`Table::check_filter`, with the columns the grid shows and whether they
are held as text), so a wrong value is answered at once, not after a
read of the whole file, and not as a refusal for memory. A filter is SQL's
three-valued logic: a comparison with an empty cell is neither true nor
false, `NOT` of that is still not true, `AND` is false where either side
is and `OR` true where either is. So each part gives two bitmaps, the
rows where it is true and those where it is false, and only the rows
where the whole filter is true are kept. `IS NULL` is true of an empty
cell, and of a text-held value that doesn't parse (below).

Floating-point values compare and sort as SQL has them, with Arrow's
kernels' exceptions mended: those order by IEEE 754's total order, in
which -0.0 is below 0.0 and a NaN with its sign bit set (as x86 makes
0.0/0.0, and numpy and pandas write) below every number, and two NaNs
with different payloads differ. So `canonical` makes every NaN the
ordinary NaN and -0.0 0.0, in every column a filter or a sort compares
(`compared`, so the sort's keys too, dictionaries of floats included)
and in a filter's value (`literal`). It copies a column only when one
of its values needs it, and a dictionary only once however many
batches share it (`Whole::mended`, a map keyed by the dictionary's
address, holding the dictionary so the address isn't reused; the
sort's ranks then still see one dictionary). A mended dictionary's copy
is reserved, before it is made, in the whole table's pool (the sheet's;
`MEMORY` by default) for as long as the table is held: `canonical_after`
asks for it, at the values' size, only once it has found a value to
mend; a refusal there is the comparison's error, and nothing is copied. Then `x = 0` keeps -0.0, ties between -0.0 and
0.0 keep the file's order, and NaN is as PostgreSQL has it: equal to
NaN and above every other number, so `x >= 0` keeps it, `x = 'NaN'`
finds every NaN, and an ascending sort puts them after every number.

```rust
impl Whole {
    pub fn filtered(&self, filter: &Filter) -> Result<Vec<u32>> {
        self.filtered_until(filter, &Stop::default())
    }

    pub fn filtered_until(&self, filter: &Filter, stop: &Stop) -> Result<Vec<u32>> {
        check_filter(&self.schema, self.text, filter)?;
        guarded(|| {
            let mut kept = Vec::new();
            for (b, start) in self.starts[..self.batches.len()].iter().enumerate() {
                stop.check()?;
                let mut columns = std::collections::HashMap::new();
                let (yes, _) = self.truth(b, filter, &mut columns, stop)?;
                drop(columns);
                kept.extend(yes.set_indices().map(|i| (start + i) as u32));
            }
            Ok(kept)
        })
    }

    pub fn filter_estimate(&self, filter: &Filter) -> u64 {
        let mut used = Vec::new();
        filter.columns(&mut used);
        let rows = self.row_count() as u64;
        let widest = self
            .batches
            .iter()
            .map(|b| {
                used.iter()
                    .filter(|&&c| c < b.num_columns())
                    .map(|&c| b.column(c).get_array_memory_size() as u64)
                    .fold(0u64, u64::saturating_add)
            })
            .max()
            .unwrap_or(0);
        rows.saturating_mul(12).saturating_add(widest.saturating_mul(2))
    }

    #[cfg(feature = "test-hooks")]
    pub fn parses(&self) -> usize {
        self.parses.load(std::sync::atomic::Ordering::Relaxed)
    }

    fn column_in(
        &self,
        b: usize,
        col: usize,
        kind: Option<ReadAs>,
        columns: &mut std::collections::HashMap<(usize, Option<ReadAs>), ArrayRef>,
    ) -> Result<ArrayRef> {
        self.check(col)?;
        if let Some(values) = columns.get(&(col, kind)) {
            return Ok(values.clone());
        }
        let values = match kind {
            None => self.compared(b, col)?,
            Some(kind) => read_as(&self.compared(b, col)?, kind).0,
        };
        #[cfg(feature = "test-hooks")]
        self.parses.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        columns.insert((col, kind), values.clone());
        Ok(values)
    }

    pub fn unreadable(&self, col: usize, kind: Option<ReadAs>, stop: &Stop) -> Result<BooleanBuffer> {
        self.check(col)?;
        let mut bad = arrow_buffer::BooleanBufferBuilder::new(self.row_count());
        if kind.is_none() && (!self.text || !parses(self.schema.field(col).data_type())) {
            bad.append_n(self.row_count(), false);
            return Ok(bad.finish());
        }
        for b in 0..self.batches.len() {
            stop.check()?;
            let batch = guarded(|| {
                Ok(match kind {
                    Some(kind) => read_as(&self.compared(b, col)?, kind).1,
                    None => {
                        let parsed = self.compared(b, col)?;
                        let blanks = blanks(self.batches[b].column(col));
                        (0..parsed.len()).map(|i| !blanks[i] && parsed.is_null(i)).collect()
                    }
                })
            })?;
            for x in batch {
                bad.append(x);
            }
        }
        Ok(bad.finish())
    }

    fn truth(
        &self,
        b: usize,
        filter: &Filter,
        columns: &mut std::collections::HashMap<(usize, Option<ReadAs>), ArrayRef>,
        stop: &Stop,
    ) -> Result<(BooleanBuffer, BooleanBuffer)> {
        stop.check()?;
        Ok(match filter {
            Filter::Compare { column, op, value } | Filter::CompareAs { column, op, value, .. } => {
                let kind = match filter {
                    Filter::CompareAs { kind, .. } => Some(*kind),
                    _ => None,
                };
                let values = self.column_in(b, *column, kind, columns)?;
                let literal = literal(values.data_type(), value, self.schema.field(*column).name())?;
                use arrow_ord::cmp;
                let compare = match op {
                    Op::Eq => cmp::eq,
                    Op::NotEq => cmp::neq,
                    Op::Lt => cmp::lt,
                    Op::LtEq => cmp::lt_eq,
                    Op::Gt => cmp::gt,
                    Op::GtEq => cmp::gt_eq,
                };
                let result = compare(&values, &literal)?;
                let valid = validity(result.nulls(), result.len());
                (result.values() & &valid, &!result.values() & &valid)
            }
            Filter::Like { column, pattern } => {
                let values = self.column_in(b, *column, None, columns)?;
                let pattern = literal(values.data_type(), pattern, self.schema.field(*column).name())?;
                let result = arrow_string::like::like(&values, &pattern)?;
                let valid = validity(result.nulls(), result.len());
                (result.values() & &valid, &!result.values() & &valid)
            }
            Filter::IsNull { column } => {
                let values = self.column_in(b, *column, None, columns)?;
                let valid = validity(values.logical_nulls().as_ref(), values.len());
                (!&valid, valid)
            }
            Filter::Not(inner) => {
                let (yes, no) = self.truth(b, inner, columns, stop)?;
                (no, yes)
            }
            Filter::And(x, y) => {
                let ((xy, xn), (yy, yn)) = (self.truth(b, x, columns, stop)?, self.truth(b, y, columns, stop)?);
                (&xy & &yy, &xn | &yn)
            }
            Filter::Or(x, y) => {
                let ((xy, xn), (yy, yn)) = (self.truth(b, x, columns, stop)?, self.truth(b, y, columns, stop)?);
                (&xy | &yy, &xn & &yn)
            }
        })
    }
}

impl Filter {
    pub fn named(&self) -> Vec<usize> {
        let mut used = Vec::new();
        self.columns(&mut used);
        used
    }

    fn columns(&self, used: &mut Vec<usize>) {
        match self {
            Filter::Compare { column, .. }
            | Filter::CompareAs { column, .. }
            | Filter::Like { column, .. }
            | Filter::IsNull { column } => {
                if !used.contains(column) {
                    used.push(*column);
                }
            }
            Filter::Not(inner) => inner.columns(used),
            Filter::And(x, y) | Filter::Or(x, y) => {
                x.columns(used);
                y.columns(used);
            }
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum ReadAs {
    Numbers,
    Booleans,
}

fn blank(text: &str) -> bool {
    text.trim().is_empty()
}

fn blanks(values: &ArrayRef) -> Vec<bool> {
    fn each<'a>(text: impl Iterator<Item = Option<&'a str>>) -> Vec<bool> {
        text.map(|v| v.is_none_or(blank)).collect()
    }
    if let Some(text) = values.as_string_opt::<i32>() {
        return each(text.iter());
    }
    if let Some(text) = values.as_string_opt::<i64>() {
        return each(text.iter());
    }
    if let Some(text) = values.as_string_view_opt() {
        return each(text.iter());
    }
    if let Some(dictionary) = values.as_any_dictionary_opt() {
        let own = blanks(dictionary.values());
        let nulls = dictionary.keys().logical_nulls();
        return dictionary
            .normalized_keys()
            .into_iter()
            .enumerate()
            .map(|(row, key)| nulls.as_ref().is_some_and(|n| n.is_null(row)) || own.get(key).copied().unwrap_or(true))
            .collect();
    }
    (0..values.len()).map(|i| values.is_null(i)).collect()
}

fn read_as(values: &ArrayRef, kind: ReadAs) -> (ArrayRef, Vec<bool>) {
    use arrow_array::types::Float64Type;
    use arrow_array::{BooleanArray, Float64Array};
    use arrow_cast::parse::Parser;
    let blanks = blanks(values);
    let read: ArrayRef = match values.as_any_dictionary_opt() {
        Some(dictionary) => {
            let (own, _) = read_as(dictionary.values(), kind);
            let nulls = dictionary.keys().logical_nulls();
            let keys = dictionary.normalized_keys();
            let mended: ArrayRef = match kind {
                ReadAs::Numbers => {
                    let own = own.as_primitive::<Float64Type>();
                    let numbers: Float64Array = keys
                        .iter()
                        .enumerate()
                        .map(|(row, &key)| {
                            let null = nulls.as_ref().is_some_and(|n| n.is_null(row)) || key >= own.len() || own.is_null(key);
                            (!null).then(|| own.value(key))
                        })
                        .collect();
                    Arc::new(numbers)
                }
                ReadAs::Booleans => {
                    let own = own.as_boolean();
                    let booleans: BooleanArray = keys
                        .iter()
                        .enumerate()
                        .map(|(row, &key)| {
                            let null = nulls.as_ref().is_some_and(|n| n.is_null(row)) || key >= own.len() || own.is_null(key);
                            (!null).then(|| own.value(key))
                        })
                        .collect();
                    Arc::new(booleans)
                }
            };
            let bad = (0..mended.len()).map(|i| !blanks[i] && mended.is_null(i)).collect();
            return (mended, bad);
        }
        None => {
            fn each<'a>(text: impl Iterator<Item = Option<&'a str>>, kind: ReadAs) -> ArrayRef {
                match kind {
                    ReadAs::Numbers => {
                        let numbers: Float64Array = text.map(|v| v.and_then(|v| Float64Type::parse(v.trim()))).collect();
                        canonical(Arc::new(numbers))
                    }
                    ReadAs::Booleans => Arc::new(text.map(|v| v.and_then(|v| parse_bool(v.trim()))).collect::<BooleanArray>()),
                }
            }
            if let Some(t) = values.as_string_opt::<i32>() {
                each(t.iter(), kind)
            } else if let Some(t) = values.as_string_opt::<i64>() {
                each(t.iter(), kind)
            } else if let Some(t) = values.as_string_view_opt() {
                each(t.iter(), kind)
            } else {
                each(std::iter::repeat_n(None, values.len()), kind)
            }
        }
    };
    let bad = (0..read.len()).map(|i| !blanks[i] && read.is_null(i)).collect();
    (read, bad)
}

struct Mended {
    _given: ArrayRef,
    own: ArrayRef,
    _reserved: Option<Reservation<'static>>,
}

impl Whole {
    fn mended(&self, column: ArrayRef) -> Result<ArrayRef> {
        let Some(dictionary) = column.as_any_dictionary_opt() else { return Ok(canonical(column)) };
        let values = dictionary.values();
        if !matches!(values.data_type(), DataType::Float16 | DataType::Float32 | DataType::Float64) {
            return Ok(column);
        }
        let mut mended = self.mended.lock().unwrap_or_else(|e| e.into_inner());
        let key = Arc::as_ptr(values) as *const u8 as usize;
        let own = match mended.get(&key) {
            Some(m) => m.own.clone(),
            None => {
                let mut reserved = None;
                let own = canonical_after::<Error>(values.clone(), &mut |bytes| {
                    let held = self
                        .pool
                        .reserve_within(bytes as u64, available_memory()?, 1.0)
                        .map_err(|_| Error("too little memory is available now to compare this column".into()))?;
                    reserved = Some(held);
                    Ok(())
                })?;
                mended.insert(key, Mended { _given: values.clone(), own: own.clone(), _reserved: reserved });
                own
            }
        };
        if Arc::ptr_eq(&own, values) {
            return Ok(column);
        }
        Ok(dictionary.with_values(own))
    }
}

fn canonical(values: ArrayRef) -> ArrayRef {
    match canonical_after::<std::convert::Infallible>(values, &mut |_| Ok(())) {
        Ok(values) => values,
    }
}

fn canonical_after<E>(values: ArrayRef, before: &mut dyn FnMut(usize) -> std::result::Result<(), E>) -> std::result::Result<ArrayRef, E> {
    use arrow_array::types::{Float16Type, Float32Type, Float64Type};
    use arrow_array::ArrowPrimitiveType;
    type Half = <Float16Type as ArrowPrimitiveType>::Native;
    fn mended<T: ArrowPrimitiveType, E>(
        values: &ArrayRef,
        before: &mut dyn FnMut(usize) -> std::result::Result<(), E>,
        odd: impl Fn(T::Native) -> bool,
        mend: impl Fn(T::Native) -> T::Native,
    ) -> std::result::Result<ArrayRef, E> {
        let array = values.as_primitive::<T>();
        if !array.values().iter().any(|&x| odd(x)) {
            return Ok(values.clone());
        }
        before(values.get_array_memory_size())?;
        Ok(Arc::new(array.unary::<_, T>(mend)))
    }
    Ok(match values.data_type() {
        DataType::Float16 => mended::<Float16Type, E>(
            &values,
            before,
            |x| (x.is_nan() && x.to_bits() != Half::NAN.to_bits()) || (x == Half::ZERO && x.is_sign_negative()),
            |x| if x.is_nan() { Half::NAN } else if x == Half::ZERO { Half::ZERO } else { x },
        )?,
        DataType::Float32 => mended::<Float32Type, E>(
            &values,
            before,
            |x| (x.is_nan() && x.to_bits() != f32::NAN.to_bits()) || (x == 0.0 && x.is_sign_negative()),
            |x| if x.is_nan() { f32::NAN } else if x == 0.0 { 0.0 } else { x },
        )?,
        DataType::Float64 => mended::<Float64Type, E>(
            &values,
            before,
            |x| (x.is_nan() && x.to_bits() != f64::NAN.to_bits()) || (x == 0.0 && x.is_sign_negative()),
            |x| if x.is_nan() { f64::NAN } else if x == 0.0 { 0.0 } else { x },
        )?,
        DataType::Dictionary(_, inner) if matches!(inner.as_ref(), DataType::Float16 | DataType::Float32 | DataType::Float64) => {
            let Some(dictionary) = values.as_any_dictionary_opt() else { return Ok(values) };
            let mended = canonical_after(dictionary.values().clone(), before)?;
            if Arc::ptr_eq(&mended, dictionary.values()) {
                return Ok(values);
            }
            dictionary.with_values(mended)
        }
        _ => values,
    })
}

impl Table {
    pub fn check_filter(&self, filter: &Filter) -> Result<()> {
        check_filter(&self.schema, matches!(self.source, Source::Text(_)), filter)
    }
}

fn check_filter(schema: &Schema, text: bool, filter: &Filter) -> Result<()> {
    match filter {
        Filter::Compare { column, value, .. } => {
            let field = field_at(schema, *column)?;
            let shown = field.data_type();
            let compared = if !text || parses(shown) { shown.clone() } else { DataType::Utf8 };
            literal(&compared, value, field.name()).map(|_| ())
        }
        Filter::CompareAs { column, value, kind, .. } => {
            let field = field_at(schema, *column)?;
            likes_text(field)?;
            let to = match kind {
                ReadAs::Numbers => DataType::Float64,
                ReadAs::Booleans => DataType::Boolean,
            };
            literal(&to, value, field.name()).map(|_| ())
        }
        Filter::Like { column, .. } => likes_text(field_at(schema, *column)?),
        Filter::IsNull { column } => field_at(schema, *column).map(|_| ()),
        Filter::Not(inner) => check_filter(schema, text, inner),
        Filter::And(x, y) | Filter::Or(x, y) => check_filter(schema, text, x).and_then(|_| check_filter(schema, text, y)),
    }
}

fn field_at(schema: &Schema, column: usize) -> Result<&Field> {
    match schema.fields().get(column) {
        Some(field) => Ok(field),
        None => error(format!("no column {column}: the table has {}", schema.fields().len())),
    }
}

fn ranked(parts: &[ArrayRef]) -> Result<ArrayRef> {
    let mut distinct: Vec<ArrayRef> = Vec::new();
    let mut start_of = Vec::new();
    let mut starts = vec![0usize];
    for part in parts {
        let Some(dictionary) = part.as_any_dictionary_opt() else { return error("a sort key mixes dictionaries and plain values") };
        let values = dictionary.values();
        let at = match distinct.iter().position(|d| Arc::ptr_eq(d, values)) {
            Some(at) => at,
            None => {
                distinct.push(values.clone());
                starts.push(starts[starts.len() - 1] + values.len());
                distinct.len() - 1
            }
        };
        start_of.push(starts[at]);
    }
    let refs: Vec<&dyn Array> = distinct.iter().map(|d| d.as_ref()).collect();
    let all = arrow_select::concat::concat(&refs)?;
    drop(distinct);
    let options = arrow_schema::SortOptions { descending: false, nulls_first: false };
    let order = arrow_ord::sort::sort_to_indices(&all, Some(options), None)?;
    let same = arrow_ord::ord::make_comparator(all.as_ref(), all.as_ref(), options)?;
    let mut rank = vec![0u32; all.len()];
    let (mut r, mut previous) = (0u32, None);
    for i in order.values().iter().map(|&i| i as usize) {
        if previous.is_some_and(|p| same(p, i) != std::cmp::Ordering::Equal) {
            r += 1;
        }
        rank[i] = r;
        previous = Some(i);
    }
    let mut ranks = arrow_array::builder::UInt32Builder::with_capacity(parts.iter().map(|p| p.len()).sum());
    for (part, &start) in parts.iter().zip(&start_of) {
        let Some(dictionary) = part.as_any_dictionary_opt() else { return error("a sort key mixes dictionaries and plain values") };
        let keys = dictionary.normalized_keys();
        let nulls = dictionary.keys().logical_nulls();
        let own = dictionary.values().len();
        for (row, key) in keys.into_iter().enumerate() {
            let at = Some(key).filter(|&key| key < own).and_then(|key| start.checked_add(key)).filter(|&at| at < all.len());
            let rank = match at {
                Some(at) if !nulls.as_ref().is_some_and(|n| n.is_null(row)) && !all.is_null(at) => Some(rank[at]),
                _ => None,
            };
            ranks.append_option(rank);
        }
    }
    Ok(Arc::new(ranks.finish()))
}

fn validity(nulls: Option<&NullBuffer>, len: usize) -> BooleanBuffer {
    nulls.map_or_else(|| BooleanBuffer::new_set(len), |n| n.inner().clone())
}
```

### Comparing text-held values

A CSV or JSON column is held as text, but the grid shows it with the type
inferred from the file's first records (`Text::open`), and a sort or a
filter compares it as that type, so `num < 5` compares numbers, not text
(as text, `"10" < "5"`). `parsed` turns a batch's column into its type
when it is compared or sorted, and drops it after: an integer, a float,
a date, a boolean (`true` or `false` in any case, as CSV's reader reads
them) or a timestamp with no zone (read as CSV's reader reads it, as
UTC). A value that doesn't parse as its column's type (an `N/A` or a
`1,234` past the rows the type was inferred from) is empty: it sorts
last and matches no comparison (it is true of `IS NULL`). That isn't
silent: `Whole::unreadable` marks such cells in a column, and the grid
says how many there are in its message line, for each column a filter
compares or a sort orders by, split for a filter into those in rows it
left out and those in rows it kept ("2 cells in price aren't numbers:
left out", "… 1 left out, 1 in rows kept anyway", "… sorted last";
`grid.md`). One rule for blank cells holds in every count: a cell that
is empty or only spaces is empty, never counted as unread (`blanks`),
in plain text and dictionary text alike. Columns of any other type (text, and
JSON's lists and objects, shown as JSON) compare as text. Parquet and
Arrow columns are stored typed, and compare as they are.

```rust
impl Whole {
    fn compared(&self, b: usize, col: usize) -> Result<ArrayRef> {
        let column = self.batches[b].column(col);
        if !self.text {
            return self.mended(column.clone());
        }
        Ok(canonical(parsed(column, self.schema.field(col).data_type())))
    }
}

fn parsed(column: &ArrayRef, to: &DataType) -> ArrayRef {
    use arrow_array::types::{Date32Type, Float64Type, Int64Type};
    use arrow_array::{BooleanArray, PrimitiveArray};
    use arrow_cast::parse::Parser;
    fn each<T: arrow_array::ArrowPrimitiveType>(text: &arrow_array::StringArray, f: impl Fn(&str) -> Option<T::Native>) -> ArrayRef {
        Arc::new(text.iter().map(|v| v.and_then(&f)).collect::<PrimitiveArray<T>>())
    }
    let Some(text) = column.as_string_opt::<i32>().filter(|_| parses(to)) else { return column.clone() };
    match to {
        DataType::Int64 => each::<Int64Type>(text, Int64Type::parse),
        DataType::Float64 => each::<Float64Type>(text, Float64Type::parse),
        DataType::Date32 => each::<Date32Type>(text, Date32Type::parse),
        DataType::Boolean => Arc::new(text.iter().map(|v| v.and_then(parse_bool)).collect::<BooleanArray>()),
        DataType::Timestamp(unit, None) => match unit {
            TimeUnit::Second => each::<TimestampSecondType>(text, |v| timestamp(v, *unit)),
            TimeUnit::Millisecond => each::<TimestampMillisecondType>(text, |v| timestamp(v, *unit)),
            TimeUnit::Microsecond => each::<TimestampMicrosecondType>(text, |v| timestamp(v, *unit)),
            TimeUnit::Nanosecond => each::<TimestampNanosecondType>(text, |v| timestamp(v, *unit)),
        },
        _ => column.clone(),
    }
}

fn parses(to: &DataType) -> bool {
    matches!(to, DataType::Int64 | DataType::Float64 | DataType::Date32 | DataType::Boolean | DataType::Timestamp(_, None))
}

fn parse_bool(text: &str) -> Option<bool> {
    if text.eq_ignore_ascii_case("true") {
        Some(true)
    } else if text.eq_ignore_ascii_case("false") {
        Some(false)
    } else {
        None
    }
}

fn timestamp(text: &str, unit: TimeUnit) -> Option<i64> {
    timestamp_in(text, unit, None)
}

fn timestamp_in(text: &str, unit: TimeUnit, zone: Option<&str>) -> Option<i64> {
    let utc = || "+00:00".parse::<arrow_array::timezone::Tz>().ok();
    let zone = zone.and_then(|z| z.parse().ok()).or_else(utc)?;
    let at = arrow_cast::parse::string_to_datetime(&zone, text).ok()?;
    match unit {
        TimeUnit::Second => Some(at.timestamp()),
        TimeUnit::Millisecond => Some(at.timestamp_millis()),
        TimeUnit::Microsecond => Some(at.timestamp_micros()),
        TimeUnit::Nanosecond => at.timestamp_nanos_opt(),
    }
}
```

The value a column is compared with is parsed to the column's type (a
dictionary's values' type): text as it is; binary as the value's bytes
(a fixed-size binary only at its width); integers, floats (half floats
too), dates, times of day and durations as Arrow's parsers read them; a
boolean as above; a decimal at the column's scale; and a timestamp in
the column's zone where Arrow can read the zone, else as UTC, as the
grid shows such a column (see "The text of a cell"). A value that isn't
of the column's type is an error naming both. A column of a type no
value is written for (a list, a struct, a map, an interval) is an error
saying it can't be compared with a value. The duration arms are matched
on each type's `DATA_TYPE`: `tests/no_timers.rs` reads the bare name of
Arrow's duration type as the clock's.

```rust
fn literal(column: &DataType, text: &str, name: &str) -> Result<Scalar<ArrayRef>> {
    use arrow_array::types::*;
    use arrow_array::{
        BinaryArray, BinaryViewArray, BooleanArray, FixedSizeBinaryArray, LargeBinaryArray, LargeStringArray, PrimitiveArray,
        StringArray, StringViewArray,
    };
    use arrow_cast::parse::{parse_decimal, Parser};
    let kind = match column {
        DataType::Dictionary(_, v) => v.as_ref().clone(),
        t => t.clone(),
    };
    fn one<T: ArrowPrimitiveType>(v: Option<T::Native>) -> Option<ArrayRef> {
        Some(Arc::new(PrimitiveArray::<T>::from_iter_values([v?])))
    }
    fn prim<T: ArrowPrimitiveType + Parser>(text: &str) -> Option<ArrayRef> {
        one::<T>(T::parse(text))
    }
    fn decimal<T: DecimalType>(text: &str, p: u8, s: i8) -> Option<ArrayRef> {
        let v = parse_decimal::<T>(text, p, s).ok()?;
        Some(Arc::new(PrimitiveArray::<T>::from_iter_values([v]).with_precision_and_scale(p, s).ok()?))
    }
    let bytes = text.as_bytes();
    let value: Option<ArrayRef> = match &kind {
        DataType::Utf8 => Some(Arc::new(StringArray::from(vec![text]))),
        DataType::LargeUtf8 => Some(Arc::new(LargeStringArray::from(vec![text]))),
        DataType::Utf8View => Some(Arc::new(StringViewArray::from(vec![text]))),
        DataType::Binary => Some(Arc::new(BinaryArray::from(vec![bytes]))),
        DataType::LargeBinary => Some(Arc::new(LargeBinaryArray::from(vec![bytes]))),
        DataType::BinaryView => Some(Arc::new(BinaryViewArray::from(vec![bytes]))),
        DataType::FixedSizeBinary(n) => usize::try_from(*n)
            .ok()
            .filter(|&n| n == bytes.len())
            .and_then(|_| FixedSizeBinaryArray::try_from_iter(std::iter::once(bytes)).ok())
            .map(|a| Arc::new(a) as ArrayRef),
        DataType::Boolean => parse_bool(text).map(|b| Arc::new(BooleanArray::from(vec![b])) as ArrayRef),
        DataType::Int8 => prim::<Int8Type>(text),
        DataType::Int16 => prim::<Int16Type>(text),
        DataType::Int32 => prim::<Int32Type>(text),
        DataType::Int64 => prim::<Int64Type>(text),
        DataType::UInt8 => prim::<UInt8Type>(text),
        DataType::UInt16 => prim::<UInt16Type>(text),
        DataType::UInt32 => prim::<UInt32Type>(text),
        DataType::UInt64 => prim::<UInt64Type>(text),
        DataType::Float16 => prim::<Float16Type>(text),
        DataType::Float32 => prim::<Float32Type>(text),
        DataType::Float64 => prim::<Float64Type>(text),
        DataType::Date32 => prim::<Date32Type>(text),
        DataType::Date64 => prim::<Date64Type>(text),
        DataType::Time32(TimeUnit::Second) => prim::<Time32SecondType>(text),
        DataType::Time32(TimeUnit::Millisecond) => prim::<Time32MillisecondType>(text),
        DataType::Time64(TimeUnit::Microsecond) => prim::<Time64MicrosecondType>(text),
        DataType::Time64(TimeUnit::Nanosecond) => prim::<Time64NanosecondType>(text),
        k if *k == DurationSecondType::DATA_TYPE => prim::<DurationSecondType>(text),
        k if *k == DurationMillisecondType::DATA_TYPE => prim::<DurationMillisecondType>(text),
        k if *k == DurationMicrosecondType::DATA_TYPE => prim::<DurationMicrosecondType>(text),
        k if *k == DurationNanosecondType::DATA_TYPE => prim::<DurationNanosecondType>(text),
        DataType::Timestamp(unit, zone) => {
            let v = timestamp_in(text, *unit, zone.as_deref());
            let zone = zone.clone();
            match unit {
                TimeUnit::Second => one::<TimestampSecondType>(v).map(|a| with_zone::<TimestampSecondType>(a, zone)),
                TimeUnit::Millisecond => one::<TimestampMillisecondType>(v).map(|a| with_zone::<TimestampMillisecondType>(a, zone)),
                TimeUnit::Microsecond => one::<TimestampMicrosecondType>(v).map(|a| with_zone::<TimestampMicrosecondType>(a, zone)),
                TimeUnit::Nanosecond => one::<TimestampNanosecondType>(v).map(|a| with_zone::<TimestampNanosecondType>(a, zone)),
            }
        }
        DataType::Decimal32(p, s) => decimal::<Decimal32Type>(text, *p, *s),
        DataType::Decimal64(p, s) => decimal::<Decimal64Type>(text, *p, *s),
        DataType::Decimal128(p, s) => decimal::<Decimal128Type>(text, *p, *s),
        DataType::Decimal256(p, s) => decimal::<Decimal256Type>(text, *p, *s),
        _ => return error(format!("{name}, a column of {kind}, can't be compared with a value")),
    };
    value
        .map(|v| Scalar::new(canonical(v)))
        .ok_or_else(|| Error(format!("{} can't be compared with {name}, a column of {kind}", cut_text(text))))
}

fn with_zone<T: arrow_array::types::ArrowTimestampType>(array: ArrayRef, zone: Option<Arc<str>>) -> ArrayRef {
    Arc::new(array.as_primitive::<T>().clone().with_timezone_opt(zone))
}
```

### The filter's text

What the user types in the grid's bar (W7, D254: SQL's WHERE, kept
small) becomes a `Filter` here, against the columns the grid shows.
`sqlparser`'s generic dialect reads the text as one SQL expression (an
optional leading `WHERE` is allowed, and nothing may follow the
expression); `filter_of` takes from it only:

- a comparison, `=`, `!=` or `<>`, `<`, `<=`, `>`, `>=`, of a column with
  a value: a number (a leading `-` or `+` included), text in single
  quotes (`'it''s'` for a quote in it), `TRUE` or `FALSE`. The value may
  come first (`5 < n`), and the comparison is turned round (`n > 5`). A
  date or time is written as text, `'2024-01-31'`; what a value means is
  its column's type's (`literal`, above);
- `LIKE` and `NOT LIKE` (`NOT` of `LIKE`) of a text column with a
  pattern in single quotes: `%` any run of characters, `_` any one, case
  exactly (the Human, 2026-12-09, question 1 (a): standard SQL, Arrow's
  `like`). The escape character is the backslash, or the one `ESCAPE 'c'`
  names, or none for `ESCAPE ''`, as in PostgreSQL: before `%`, `_` or itself it makes that
  character literal (`'50\%'`); before any other character it is that
  character; at the end of the pattern it is an error, "the LIKE
  pattern ends with its escape character" (PostgreSQL's rule; Arrow
  would take it as a literal backslash). `escaped` turns the pattern
  into Arrow's form, the backslash as its escape. `ILIKE` isn't part of the filter and
  says so. LIKE on a column that isn't text is an error naming its kind,
  "year is a number column; LIKE only works on text" (question 3 (a), as
  PostgreSQL; `likes_text`);
- `IS NULL` and `IS NOT NULL` (`NOT` of `IS NULL`), on a column;
- `AND`, `OR`, `NOT` and parentheses, with SQL's precedence (`NOT`, then
  `AND`, then `OR`).

A column is named as SQL names one (question 4 (b)): a bare name
matches its column whatever the case (`name` finds `Name`); a name in
double quotes matches only as written, and is how a name with a space
or other characters SQL doesn't allow bare is written (`"first name"`).
A bare name that matches two columns differing only in case is an error
naming both and asking for double quotes (`column_named`). Text in
double quotes is therefore always a column's name, as in SQL, never a
value.

A value of another kind than its column is neither refused nor guessed
at (question 2, closed by the Human's principle "solve loudly",
2026-12-09): `value_for` finds a number written bare against a text
column (`zip > 80000`, which as text compares in dictionary order), a
bare `true` or `false` against a text column (which as text is the
word, as typed: the question, the note and a rewrite keep the case
the user typed it in, `TRUE` staying `TRUE`, as compared as text the
case matters; compared as true or false any case reads), and a number in quotes against a number column (`age = '5'`),
and asks
(`Asked`, one a column whatever the comparisons on it), and nothing
runs until the page answers. The answers (`Choice`) are a column's, kept
by the page's reader for the page's life (`Choices`, never saved):
compare as numbers, or as true or false (`Filter::CompareAs`, its
`ReadAs`: the column's text read a row at a time, `read_as`, what
doesn't read left out of the comparison and marked for counting,
`Whole::unreadable`), compare as text (the value put in quotes in the
text), or use the number (the quotes taken off). A later filter on the column applies its answer without asking,
and the answer is said each time (`Said`), so it stays in view and can
be changed. The rewrites are made in the text the user typed, at the
values' places as sqlparser gives them (`rewritten`; a sign written
apart from its number goes with it), so the text returned (`FilterRead`)
is the text that runs, and the page shows it. A quoted value that
isn't a number against a number column isn't asked about: it is the
column type's error, as before (`literal`). `parse_filter` reads with
no answers and gives a question as its error.

Anything else is an error, in words for the bar: text too long (below),
what doesn't parse
(sqlparser's own message, "the end" for the end of the text), what is
left after the expression, a column that isn't there (and, for a
double-quoted name compared with a column, that a value is written in
single quotes, on either side), a comparison with `NULL` (never true:
use `IS NULL`), a comparison of two columns, and any other form (a
function, `IN`, `BETWEEN`, arithmetic), named with the part that isn't
part of a filter, cut at 60 characters, and the subset in a few words.
A column whose name is also a word of SQL's (`where`, `user`) can't be
written bare: when an error's text would parse with such names in double
quotes (`quoted_keywords`, by sqlparser's own tokens, each bare word
matched to a column by the filter's own rule, `column_in`: case ignored,
and no column when it names two), the error says so, naming the column
as the file has it (`where` typed for a column `Where` is hinted
`"Where"`). A value echoed in a type's error (`literal`) is
cut at 60 characters too. Blank text is no filter (`None`).

How deep the text can make things is bounded before it is parsed
(`condition`). sqlparser parses a run of binary operators (`OR`, `AND`,
`=`, `+`, ...) without recursion, but into a left-nested tree one level
per operator, and Rust drops such a tree, and prints it in an error,
recursively: about 100 bytes a level in a debug build, so 6,000 levels
overflowed a 512 KiB stack (5,000 didn't), and a 20,000-term `OR` run a
Mac's 2 MiB test thread. Every level uses an operator, a keyword or a
parenthesis, so the text's tokens of those kinds (numbers,
single-quoted strings, names and commas aside) are counted, and more
than `MAX_FILTER_PARTS`, 2,000, is refused: "the filter is too long: at
most 2,000 operators, keywords and parentheses". An `OR` run of 1,000
terms is two parts a term and is accepted; the longest text a page can
send (16 KiB, about 2,340 terms) is refused. The deepest accepted text,
either way, parses, filters, fits and drops on a 512 KiB stack in a
debug build (`table.tests.md`), a quarter of the reader thread's (Rust's
default 2 MiB: the bar's filter is read there) and a sixteenth of the
main thread's (8 MiB, where saved queries are fitted).

A run of `AND`s, or of `OR`s, is collected without recursion and built
back as a balanced tree (`balanced`), which means the same as both are
associative in SQL's three-valued logic. So every recursion here and in
`Whole::truth` is at most as deep as the nesting (which sqlparser bounds
with its default limit of 50 recursions: deeper is "nested too deeply")
times the logarithm of the longest run.

```rust
pub fn parse_filter(text: &str, schema: &Schema) -> Result<Option<Filter>> {
    let read = read_filter(text, schema, &Choices::new())?;
    match read.asked.first() {
        Some(asked) => error(asked.to_string()),
        None => Ok(read.filter),
    }
}

pub fn read_filter(text: &str, schema: &Schema, choices: &Choices) -> Result<FilterRead> {
    let message = match parse_text(text, schema, choices) {
        Err(Error(message)) => message,
        read => return read,
    };
    match quoted_keywords(text, schema) {
        Some((name, fixed)) if parse_text(&fixed, schema, choices).is_ok() => error(format!(
            "{message} ({} is also a word of SQL's: write the column's name in double quotes, \"{}\")",
            cut_text(&name),
            cut_text(&name)
        )),
        _ => error(message),
    }
}

fn parse_text(text: &str, schema: &Schema, choices: &Choices) -> Result<FilterRead> {
    if text.trim().is_empty() {
        return Ok(FilterRead { filter: None, text: text.to_string(), asked: Vec::new(), said: Vec::new() });
    }
    let expr = condition(text)?;
    let r = Reading { schema, choices, text, found: Default::default() };
    let filter = filter_of(&expr, &r)?;
    let found = r.found.into_inner();
    let mut asked: Vec<Asked> = Vec::new();
    for a in found.asked {
        if !asked.iter().any(|b| b.column == a.column) {
            asked.push(a);
        }
    }
    let mut said: Vec<Said> = Vec::new();
    for a in found.said {
        if !said.iter().any(|b| b.column == a.column) {
            said.push(a);
        }
    }
    Ok(FilterRead { text: rewritten(text, found.edits), filter: asked.is_empty().then_some(filter), asked, said })
}

pub const MAX_FILTER_PARTS: usize = 2_000;

fn condition(text: &str) -> Result<sqlparser::ast::Expr> {
    use sqlparser::dialect::GenericDialect;
    use sqlparser::keywords::Keyword;
    use sqlparser::parser::Parser;
    use sqlparser::tokenizer::{Token, Tokenizer};
    let dialect = GenericDialect {};
    let tokens = Tokenizer::new(&dialect, text).tokenize_with_location().map_err(|e| unparsed(e.into()))?;
    let part = |t: &Token| match t {
        Token::Whitespace(_) | Token::Comma | Token::EOF | Token::Number(..) | Token::SingleQuotedString(_) => false,
        Token::Word(w) => w.quote_style.is_none() && w.keyword != Keyword::NoKeyword,
        _ => true,
    };
    if tokens.iter().filter(|t| part(&t.token)).count() > MAX_FILTER_PARTS {
        return error("the filter is too long: at most 2,000 operators, keywords and parentheses".to_string());
    }
    let mut parser = Parser::new(&dialect).with_tokens_with_locations(tokens);
    let _ = parser.parse_keyword(Keyword::WHERE);
    let expr = parser.parse_expr().map_err(unparsed)?;
    let next = parser.peek_token().token;
    if next != Token::EOF {
        return error(format!("the filter's condition ends before {}", cut_text(&next.to_string())));
    }
    Ok(expr)
}

fn quoted_keywords(text: &str, schema: &Schema) -> Option<(String, String)> {
    use sqlparser::dialect::GenericDialect;
    use sqlparser::keywords::Keyword;
    use sqlparser::tokenizer::{Token, Tokenizer};
    let tokens = Tokenizer::new(&GenericDialect {}, text).tokenize().ok()?;
    let names: Vec<&str> = schema.fields().iter().map(|f| f.name().as_str()).collect();
    let named = |t: &Token| match t {
        Token::Word(w) if w.quote_style.is_none() && w.keyword != Keyword::NoKeyword => {
            column_in(&sqlparser::ast::Ident::new(w.value.clone()), &names).ok().map(|at| names[at].to_string())
        }
        _ => None,
    };
    let first = tokens.iter().find_map(named)?;
    let fixed = tokens
        .iter()
        .map(|t| match (named(t), t) {
            (Some(name), _) => format!("\"{name}\""),
            (None, Token::SingleQuotedString(s)) => format!("'{}'", s.replace('\'', "''")),
            (None, Token::Word(w)) if w.quote_style == Some('"') => format!("\"{}\"", w.value.replace('"', "\"\"")),
            (None, t) => t.to_string(),
        })
        .collect();
    Some((first, fixed))
}

fn unparsed(e: sqlparser::parser::ParserError) -> Error {
    use sqlparser::parser::ParserError;
    match e {
        ParserError::TokenizerError(s) | ParserError::ParserError(s) => Error(s.replace("found: EOF", "found: the end")),
        ParserError::RecursionLimitExceeded => Error("the filter is nested too deeply".into()),
    }
}

fn filter_of(expr: &sqlparser::ast::Expr, r: &Reading) -> Result<Filter> {
    use sqlparser::ast::{BinaryOperator, Expr, UnaryOperator};
    let schema = r.schema;
    let inner = |e: &Expr| filter_of(e, r).map(Box::new);
    match expr {
        Expr::Nested(e) => filter_of(e, r),
        Expr::UnaryOp { op: UnaryOperator::Not, expr } => Ok(Filter::Not(inner(expr)?)),
        Expr::BinaryOp { op: op @ (BinaryOperator::And | BinaryOperator::Or), .. } => {
            let mut terms = Vec::new();
            let mut at = expr;
            while let Expr::BinaryOp { left, op: next, right } = at {
                if next != op {
                    break;
                }
                terms.push(right.as_ref());
                at = left;
            }
            terms.push(at);
            terms.reverse();
            let terms = terms.into_iter().map(|t| filter_of(t, r)).collect::<Result<Vec<_>>>()?;
            Ok(balanced(terms, *op == BinaryOperator::And))
        }
        Expr::BinaryOp { left, op, right } => {
            let op = match op {
                BinaryOperator::Eq => Op::Eq,
                BinaryOperator::NotEq => Op::NotEq,
                BinaryOperator::Lt => Op::Lt,
                BinaryOperator::LtEq => Op::LtEq,
                BinaryOperator::Gt => Op::Gt,
                BinaryOperator::GtEq => Op::GtEq,
                _ => return unsupported(expr),
            };
            comparison(expr, left, op, right, r)
        }
        Expr::IsNull(e) => Ok(Filter::IsNull { column: column_side(expr, e, schema)? }),
        Expr::IsNotNull(e) => Ok(Filter::Not(Box::new(Filter::IsNull { column: column_side(expr, e, schema)? }))),
        Expr::Like { negated, any: false, expr: e, pattern, escape_char } => {
            let like = like(expr, e, pattern, escape_char.as_deref(), schema)?;
            Ok(if *negated { Filter::Not(Box::new(like)) } else { like })
        }
        Expr::ILike { .. } => error(format!(
            "{}: ILIKE isn't part of a filter; LIKE matches case exactly",
            cut_text(&expr.to_string())
        )),
        _ => unsupported(expr),
    }
}

fn balanced(mut terms: Vec<Filter>, and: bool) -> Filter {
    if terms.len() == 1 {
        return terms.remove(0);
    }
    let right = terms.split_off(terms.len() / 2);
    let (x, y) = (Box::new(balanced(terms, and)), Box::new(balanced(right, and)));
    if and { Filter::And(x, y) } else { Filter::Or(x, y) }
}

enum Side<'a> {
    Column(&'a sqlparser::ast::Ident),
    Value { text: String, quoted: bool, span: sqlparser::tokenizer::Span, signed: bool },
    Null,
    Other,
}

fn side(expr: &sqlparser::ast::Expr) -> Side<'_> {
    use sqlparser::ast::{Expr, UnaryOperator, Value};
    match expr {
        Expr::Identifier(id) => Side::Column(id),
        Expr::Nested(e) => side(e),
        Expr::Value(v) => match &v.value {
            Value::Number(n, _) => Side::Value { text: n.clone(), quoted: false, span: v.span, signed: false },
            Value::SingleQuotedString(s) => Side::Value { text: s.clone(), quoted: true, span: v.span, signed: false },
            Value::Boolean(b) => Side::Value { text: b.to_string(), quoted: false, span: v.span, signed: false },
            Value::Null => Side::Null,
            _ => Side::Other,
        },
        Expr::UnaryOp { op, expr } => match (op, expr.as_ref()) {
            (UnaryOperator::Minus, Expr::Value(v)) => match &v.value {
                Value::Number(n, _) => Side::Value { text: format!("-{n}"), quoted: false, span: v.span, signed: true },
                _ => Side::Other,
            },
            (UnaryOperator::Plus, Expr::Value(v)) => match &v.value {
                Value::Number(n, _) => Side::Value { text: n.clone(), quoted: false, span: v.span, signed: true },
                _ => Side::Other,
            },
            _ => Side::Other,
        },
        _ => Side::Other,
    }
}

fn comparison(
    expr: &sqlparser::ast::Expr,
    left: &sqlparser::ast::Expr,
    op: Op,
    right: &sqlparser::ast::Expr,
    r: &Reading,
) -> Result<Filter> {
    let schema = r.schema;
    let (id, value, op) = match (side(left), side(right)) {
        (Side::Column(id), Side::Value { text, quoted, span, signed }) => (id, (text, quoted, span, signed), op),
        (Side::Value { text, quoted, span, signed }, Side::Column(id)) => (id, (text, quoted, span, signed), op.flipped()),
        (Side::Column(id), Side::Null) | (Side::Null, Side::Column(id)) => {
            return error(format!("a comparison with NULL is never true: write {id} IS NULL, or {id} IS NOT NULL"));
        }
        (Side::Column(a), Side::Column(b)) => {
            for id in [a, b] {
                match column_named(id, schema) {
                    Err(_) if id.quote_style == Some('"') => {
                        return error(format!(
                            "there is no column named {} (a value is written in single quotes: '{}')",
                            cut_text(&id.to_string()),
                            cut_text(&id.value)
                        ));
                    }
                    Err(e) => return Err(e),
                    Ok(_) => {}
                }
            }
            return error(format!("{} compares two columns: a filter compares a column with a value", cut_text(&expr.to_string())));
        }
        _ => return unsupported(expr),
    };
    let column = column_named(id, schema)?;
    Ok(match value_for(r, column, value)? {
        Valued::As(value) => Filter::Compare { column, op, value },
        Valued::Read(value, kind) => Filter::CompareAs { column, op, value, kind },
    })
}

fn column_side(expr: &sqlparser::ast::Expr, e: &sqlparser::ast::Expr, schema: &Schema) -> Result<usize> {
    match side(e) {
        Side::Column(id) => column_named(id, schema),
        _ => unsupported(expr),
    }
}

impl Op {
    fn flipped(self) -> Op {
        match self {
            Op::Lt => Op::Gt,
            Op::LtEq => Op::GtEq,
            Op::Gt => Op::Lt,
            Op::GtEq => Op::LtEq,
            same => same,
        }
    }
}

fn unsupported<T>(expr: &sqlparser::ast::Expr) -> Result<T> {
    error(format!(
        "{} isn't part of a filter: compare a column with a value (= != < > <= >=) or ask IS NULL, \
         joined by AND, OR, NOT and parentheses",
        cut_text(&expr.to_string())
    ))
}

fn cut_text(text: &str) -> String {
    const SHOWN: usize = 60;
    match text.char_indices().nth(SHOWN) {
        Some((at, _)) => format!("{}…", &text[..at]),
        None => text.to_string(),
    }
}
```

The four questions the Human ruled on 2026-12-09 are each answered in
one place: a column name's case in `column_named`, a value of another
kind in `value_for` (with the types after it), and LIKE's case and its
columns in `like` and `likes_text`.

### The columns a saved query names

`query_fits` says whether a saved query (W7 task 6) fits a table whose
columns are `names`: every column it names is found there by the rule a
filter's names are read by (`column_in`: a bare name in any case, a
quoted one exactly, and a bare name two columns answer to is no fit).
`Err` is why not, the message a filter would give: "there is no column
named amount". In a filter every identifier is a column (a value is
quoted or a number), so the names are every `Identifier` in the parsed
condition, walked with a stack of its own, as a long OR chain is deep.
`condition` is the parse a filter's text and a saved query share: at
most `MAX_FILTER_PARTS` parts (above, "The filter's text"), an optional
`WHERE`, one condition, and nothing after it. Text that doesn't parse,
or is too long, is no fit, with the filter's message, so a long query
in a hand-edited `queries.toml` is greyed, not parsed on the main
thread.

```rust
pub fn query_fits(text: &str, names: &[&str]) -> std::result::Result<(), String> {
    use sqlparser::ast::Expr;
    let expr = condition(text).map_err(|e| e.0)?;
    let mut stack = vec![&expr];
    while let Some(e) = stack.pop() {
        match e {
            Expr::Identifier(id) => {
                column_in(id, names).map_err(|e| e.0)?;
            }
            Expr::Nested(e) | Expr::UnaryOp { expr: e, .. } | Expr::IsNull(e) | Expr::IsNotNull(e) => stack.push(e),
            Expr::BinaryOp { left, right, .. } => stack.extend([right.as_ref(), left.as_ref()]),
            Expr::Like { expr, pattern, .. } | Expr::ILike { expr, pattern, .. } => stack.extend([pattern.as_ref(), expr.as_ref()]),
            _ => {}
        }
    }
    Ok(())
}
```

```rust
fn column_named(id: &sqlparser::ast::Ident, schema: &Schema) -> Result<usize> {
    let names: Vec<&str> = schema.fields().iter().map(|f| f.name().as_str()).collect();
    column_in(id, &names)
}

fn column_in(id: &sqlparser::ast::Ident, names: &[&str]) -> Result<usize> {
    let found: Vec<usize> = match id.quote_style {
        Some(_) => names.iter().enumerate().filter(|(_, n)| **n == id.value).map(|(at, _)| at).collect(),
        None => names.iter().enumerate().filter(|(_, n)| n.to_lowercase() == id.value.to_lowercase()).map(|(at, _)| at).collect(),
    };
    match found[..] {
        [at] => Ok(at),
        [] => error(format!("there is no column named {}", cut_text(&id.to_string()))),
        [..] => {
            let names: Vec<String> = found.iter().map(|&at| format!("\"{}\"", cut_text(names[at]))).collect();
            error(format!("{} names {}: put the one meant in double quotes", cut_text(&id.value), names.join(" and ")))
        }
    }
}

fn value_for(r: &Reading, column: usize, (text, quoted, span, signed): (String, bool, sqlparser::tokenizer::Span, bool)) -> Result<Valued> {
    let field = r.schema.field(column);
    let kind = match field.data_type() {
        DataType::Dictionary(_, v) => v.as_ref().clone(),
        t => t.clone(),
    };
    let text_column = matches!(kind, DataType::Utf8 | DataType::LargeUtf8 | DataType::Utf8View);
    let choice = r.choices.get(&column).copied();
    let mut found = r.found.borrow_mut();
    let bare = match () {
        _ if quoted => None,
        _ if number_literal(&text) => Some((Mismatch::TextNumber, ReadAs::Numbers, Choice::Numbers)),
        _ if parse_bool(&text).is_some() => Some((Mismatch::TextBoolean, ReadAs::Booleans, Choice::Booleans)),
        _ => None,
    };
    if let (true, Some((mismatch, kind, read))) = (text_column, bare) {
        let text = match mismatch {
            Mismatch::TextBoolean => span_text(r.text, span).unwrap_or(text),
            _ => text,
        };
        return Ok(match choice {
            Some(c) if c == read => {
                found.said.push(Said { column, choice: c, value: text.clone() });
                Valued::Read(text, kind)
            }
            Some(Choice::Text) => {
                found.edits.push(Edit { span, signed, with: format!("'{text}'") });
                found.said.push(Said { column, choice: Choice::Text, value: text.clone() });
                Valued::As(text)
            }
            _ => {
                found.asked.push(Asked { column, name: field.name().clone(), mismatch, value: text.clone() });
                Valued::As(text)
            }
        });
    }
    if kind.is_numeric() && quoted && number_literal(&text) {
        literal(field.data_type(), &text, field.name())?;
        return Ok(match choice {
            Some(Choice::Number) => {
                found.edits.push(Edit { span, signed, with: text.clone() });
                found.said.push(Said { column, choice: Choice::Number, value: text.clone() });
                Valued::As(text)
            }
            _ => {
                found.asked.push(Asked { column, name: field.name().clone(), mismatch: Mismatch::NumberText, value: text.clone() });
                Valued::As(text)
            }
        });
    }
    Ok(Valued::As(text))
}

enum Valued {
    As(String),
    Read(String, ReadAs),
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Choice {
    Numbers,
    Booleans,
    Text,
    Number,
}

pub type Choices = std::collections::HashMap<usize, Choice>;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Mismatch {
    TextNumber,
    TextBoolean,
    NumberText,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Asked {
    pub column: usize,
    pub name: String,
    pub mismatch: Mismatch,
    pub value: String,
}

impl std::fmt::Display for Asked {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        let (name, value) = (cut_text(&self.name), cut_text(&self.value));
        match self.mismatch {
            Mismatch::TextNumber => write!(f, "{name} holds text, so {value} would be compared as text (dictionary order)"),
            Mismatch::TextBoolean => write!(f, "{name} holds text, so {value} would be compared as the text '{value}'"),
            Mismatch::NumberText => write!(f, "{name} holds numbers; '{value}' is text"),
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Said {
    pub column: usize,
    pub choice: Choice,
    pub value: String,
}

#[derive(Debug, Clone, PartialEq)]
pub struct FilterRead {
    pub filter: Option<Filter>,
    pub text: String,
    pub asked: Vec<Asked>,
    pub said: Vec<Said>,
}

struct Reading<'a> {
    schema: &'a Schema,
    choices: &'a Choices,
    text: &'a str,
    found: std::cell::RefCell<Found>,
}

#[derive(Default)]
struct Found {
    asked: Vec<Asked>,
    said: Vec<Said>,
    edits: Vec<Edit>,
}

struct Edit {
    span: sqlparser::tokenizer::Span,
    signed: bool,
    with: String,
}

fn number_literal(text: &str) -> bool {
    let digits = text.strip_prefix(['-', '+']).unwrap_or(text);
    let (mantissa, exponent) = match digits.find(['e', 'E']) {
        Some(at) => (&digits[..at], Some(&digits[at + 1..])),
        None => (digits, None),
    };
    let (whole, fraction) = mantissa.split_once('.').unwrap_or((mantissa, ""));
    let all = |s: &str| s.bytes().all(|b| b.is_ascii_digit());
    (!whole.is_empty() || !fraction.is_empty())
        && all(whole)
        && all(fraction)
        && exponent.is_none_or(|e| {
            let e = e.strip_prefix(['-', '+']).unwrap_or(e);
            !e.is_empty() && all(e)
        })
}

fn char_at(chars: &[char], line: u64, column: u64) -> Option<usize> {
    let (mut l, mut c) = (1u64, 1u64);
    for (i, ch) in chars.iter().enumerate() {
        if l == line && c == column {
            return Some(i);
        }
        if *ch == '\n' {
            l += 1;
            c = 1;
        } else {
            c += 1;
        }
    }
    (l == line && c == column).then_some(chars.len())
}

fn span_text(text: &str, span: sqlparser::tokenizer::Span) -> Option<String> {
    let chars: Vec<char> = text.chars().collect();
    let start = char_at(&chars, span.start.line, span.start.column)?;
    let end = char_at(&chars, span.end.line, span.end.column)?;
    (start <= end).then(|| chars[start..end].iter().collect())
}

fn rewritten(text: &str, mut edits: Vec<Edit>) -> String {
    let chars: Vec<char> = text.chars().collect();
    let at = |line: u64, column: u64| char_at(&chars, line, column);
    let mut places: Vec<(usize, usize, String)> = Vec::new();
    for edit in edits.drain(..) {
        let (Some(mut start), Some(end)) = (at(edit.span.start.line, edit.span.start.column), at(edit.span.end.line, edit.span.end.column))
        else {
            continue;
        };
        if edit.signed {
            let mut back = start;
            while back > 0 && chars[back - 1].is_whitespace() {
                back -= 1;
            }
            if back > 0 && matches!(chars[back - 1], '-' | '+') {
                start = back - 1;
            }
        }
        places.push((start, end, edit.with));
    }
    places.sort_by_key(|p| std::cmp::Reverse(p.0));
    let mut out = chars;
    for (start, end, with) in places {
        if start <= end && end <= out.len() {
            out.splice(start..end, with.chars());
        }
    }
    out.into_iter().collect()
}

fn like(
    expr: &sqlparser::ast::Expr,
    column: &sqlparser::ast::Expr,
    pattern: &sqlparser::ast::Expr,
    escape: Option<&sqlparser::ast::Expr>,
    schema: &Schema,
) -> Result<Filter> {
    let (Side::Column(id), Side::Value { text, quoted: true, .. }) = (side(column), side(pattern)) else {
        return error(format!(
            "{}: LIKE takes a column and a pattern in single quotes",
            cut_text(&expr.to_string())
        ));
    };
    let column = column_named(id, schema)?;
    likes_text(schema.field(column))?;
    let pattern = match escape.map(side) {
        None => escaped(&text, '\\')?,
        Some(Side::Value { text: e, quoted: true, .. }) if e.chars().count() == 1 => escaped(&text, e.chars().next().unwrap_or('\\'))?,
        Some(Side::Value { text: e, quoted: true, .. }) if e.is_empty() => text.replace('\\', "\\\\"),
        Some(_) => return error("ESCAPE takes one character in single quotes, or none ('')"),
    };
    Ok(Filter::Like { column, pattern })
}

fn likes_text(field: &Field) -> Result<()> {
    let kind = match field.data_type() {
        DataType::Dictionary(_, v) => v.as_ref().clone(),
        t => t.clone(),
    };
    if matches!(kind, DataType::Utf8 | DataType::LargeUtf8 | DataType::Utf8View) {
        return Ok(());
    }
    let what = match kind {
        k if k.is_numeric() => "number".to_string(),
        DataType::Boolean => "true or false".to_string(),
        DataType::Date32 | DataType::Date64 => "date".to_string(),
        DataType::Timestamp(..) => "timestamp".to_string(),
        DataType::Time32(_) | DataType::Time64(_) => "time".to_string(),
        k => k.to_string(),
    };
    error(format!("{} is a {what} column; LIKE only works on text", cut_text(field.name())))
}

fn escaped(pattern: &str, escape: char) -> Result<String> {
    let mut out = String::with_capacity(pattern.len());
    let mut chars = pattern.chars();
    while let Some(c) = chars.next() {
        match c {
            c if c == escape => match chars.next() {
                Some(n @ ('%' | '_' | '\\')) => {
                    out.push('\\');
                    out.push(n);
                }
                Some(n) => out.push(n),
                None => return error("the LIKE pattern ends with its escape character"),
            },
            '\\' => out.push_str("\\\\"),
            c => out.push(c),
        }
    }
    Ok(out)
}
```
