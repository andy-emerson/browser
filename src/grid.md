# Grid: the table viewer's page and the reader behind it

A CSV, TSV, Parquet or Arrow IPC file opens as a page of its own kind, a
JSON file that is a list of records does too, and any other JSON file of
rows (one object a line, or one object holding a list) does when the
user asks (Open as Table): a grid laid out as Excel's (W6, D228). The grid page
(`assets/table/table.html`) is one of our own trusted pages, as the
terminal's is, and the file stays in Rust: the page is sent the file's
columns, its row count, and only the rows it shows, and asks for more as
they come into view. This module is everything of that which needs no
view, so it is tested directly (`grid.tests.md`):

- **Which addresses** open in the grid (`table_path`), and which of them
  by themselves (`is_table`) or only when asked (`is_json`).
- **The page's messages**, a closed set read as every trusted page's are
  (`GridMessage`, `parse_grid`), and **the replies** sent back (`Reply`,
  `Reply::script`).
- **The text shown**, with control and bidirectional characters made
  visible and inert (`inert`, `shown`).
- **Paging**: the rows asked for, read again from where a short read
  stopped, with a row the reader can't read shown as an error and the
  others kept (`fetch`).
- **Sorting and filtering**: sorting from the column headers (W7, D258),
  each header's clicks cycling its column (`Sort`), and filtering from
  the bar (D254, D255); once the table is read whole, the reader pages
  the rows a filter keeps, in the sorted order (`Sheet`).
- **The reader**, a thread of its own for each grid, which opens the file,
  answers the page's asks and counts the rows, so nothing slow runs on the
  browser's thread (`Reader`).

`main.md` ("A table") builds the view (`wrapper::build_table`), starts the
reader, and passes the page's asks to it and its replies to the page.

```rust
use crate::table::{self, Cell, Choice, Filter, Format, Mismatch, NotHeld, ReadAs, SortKey, Table, Whole};
use crate::viewer::markdown::Reach;
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};
use std::sync::mpsc;
```

## Which addresses

A `file:` address whose file's extension the reader knows
(`table::Format::from_path`, without case: `.csv` or `.tsv`; `.parquet` or `.pq`;
`.json`, `.ndjson` or `.jsonl`; `.arrow`, `.ipc` or `.feather`) can be
shown in the grid (`table_path`). Its path is the address's as the `url`
crate reads it (`%20` a space); a query or a fragment is no part of it,
and an address naming a host other than the local one has none.

Not every one opens there by itself (the Human, 2026-12-04). A CSV, TSV,
Parquet or Arrow IPC file does (`is_table`), however it comes: typed,
dropped on the launcher or the address field, picked from the launcher's
cards, or followed from a local page's link (`main.md`, "A table"). A
JSON file (`is_json`) opens by the best guess of what the user wants
(the Human, 2026-12-19): in the grid if it is a list of records, or an
object whose one key holds one (that list, said in the page's message
line), and otherwise as it would in any browser, in WebKit's own view,
as text. The guess is the reader's (`Json::Guess`, "The reader"), from
the file's first characters (`table::looks_like_records`) or, for an
object, a streamed scan of it (`table::holds_one_list`), so the
browser's thread reads nothing of the file. A typed JSON address whose
file is missing or can't be read shows the grid's page saying the file
can't be opened (`failed`), not WebKit's text view. JSON is the web's own format, read far more
often than it is a table's file, and much of it (an API's answer, one
object) is no table at all. Either way the user may switch: Open as
Table shows a JSON page shown as text in the grid, and Open as Text a
JSON page in the grid as text (`ui.md`, "Open as Table"). Asked for a
table, the grid shows a file that can't be one as a page saying what it
is, with its ways forward (`not-table`, "The replies"). A JSON file
reached by a link inside a web page's view stays where WebKit shows it,
as text, unguessed until the page's view is built again (a relaunch, or
its lane reopened), which guesses it.

Which file a grid reads is fixed here, from its page's address in the
navigator, when its view is built (`main.md`, "A table"): the grid's page
never names a file, so it can ask only for rows and cells of the one its
reader holds.

```rust
pub fn table_path(address: &str) -> Option<PathBuf> {
    let url = url::Url::parse(address).ok()?;
    if url.scheme() != "file" {
        return None;
    }
    let path = url.to_file_path().ok()?;
    Format::from_path(&path)?;
    Some(path)
}

pub fn is_table(address: &str) -> bool {
    table_path(address).is_some_and(|p| opens_by_itself(&p))
}

pub fn is_json(address: &str) -> bool {
    table_path(address).is_some_and(|p| !opens_by_itself(&p))
}

pub fn opens_by_itself(path: &Path) -> bool {
    Format::from_path(path).is_some_and(|f| f != Format::Ndjson)
}
```

`OPENS_BY_ITSELF` names those extensions, which the content views'
anchoring script also knows as viewer files (`grid.tests.md`).
`TABLE_CARD` is what the launcher's Table card's file picker shows
(`main.md`, "The drop card"): those, and `.json`, as a list of records
opens in the grid by itself (its newline-delimited forms open as text,
so the picker leaves them out).

```rust
pub const OPENS_BY_ITSELF: &[&str] = &["csv", "tsv", "parquet", "pq", "arrow", "ipc", "feather"];

pub const TABLE_CARD: &[&str] = &["csv", "tsv", "parquet", "pq", "arrow", "ipc", "feather", "json"];
```

## The page's messages

The grid page's messages are read as the bar's and the terminal's are
(`ui.md`, "The messages from the trusted views"): a closed set, each a
JSON object whose `type` names it, with nothing unknown, malformed or
larger than `ui::MAX_MESSAGE_BYTES` accepted (D7). The page may say it is
ready, and ask for:

- `rows`: rows `from` to `to` (`to` excluded), and of each the columns
  `left` to `right` (`right` excluded), all counted from 0;
- `cell`: the value of row `row` in column `col`, whole as the reader
  gives it, asked for each time the selection moves: the page shows it
  whole at the cell when the cell can't, and says it for a screen reader
  (the bar, which showed it before, is the filter field, D255);
- `sort`: column `col`'s header was clicked (or pressed: Enter or Space
  on it), with the selected row, `row`, so the reply can say where that
  row's data went ("Sorting and filtering");
- `filter`: the filter field's `text`, entered (Enter) or cleared
  (Escape: empty text), with the selected row, `row`, as for `sort`, and
  the choices the user just made in the message line (`choose`, none
  unless a button was pressed: a column and `numbers`, `booleans`,
  `text`, `number` or `forget`). Its length is bounded only by the message's;
- `forget`: remove the saved query whose text is `text` (its × in the
  suggestions), and `restore`: put back the one this page last removed,
  if its text is `text` (Undo). Main answers both ("Saved queries");
  neither goes to the reader.
- `open-as-text`: show the file as text instead (the not-table page's
  button; main's Open as Text, `main.md`), and `open-key`: open the array the not-table page offered as
  `index` (its place in the list sent, never the key's text). Neither
  goes to the reader: main acts on them (`main.md`, "A table");
- `cancel`: stop the filter asked for as `seq` (Escape while it runs).
  Main passes it on only for the filter it last saw asked
  (`TableView::filtering`, `main.md`) and gives it to the reader at once
  (`Reader::cancel`; `Reader::ask` does the same with one), not through
  the queue the reader takes asks from, which waits while a filter
  runs.

Each ask carries the page's number for it, `seq`, which its reply carries
back, so the page knows which ask a reply answers.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
#[serde(tag = "type", rename_all = "kebab-case", deny_unknown_fields)]
pub enum GridMessage {
    Ready {},
    Rows { seq: u64, from: usize, to: usize, left: usize, right: usize },
    Cell { seq: u64, row: usize, col: usize },
    Sort { seq: u64, col: usize, row: usize },
    Filter {
        seq: u64,
        text: String,
        row: usize,
        #[serde(default)]
        choose: Vec<Chosen>,
    },
    Cancel { seq: u64 },
    Forget { text: String },
    Restore { text: String },
    OpenAsText {},
    OpenKey { index: usize },
}
```

The field types do part of the checking: a negative or fractional number
doesn't fit `usize` or `u64`, and the message is dropped. An ask for rows
must ask for something, and not too much: at least one row and one
column, at most `MAX_ASK_ROWS` rows and `MAX_ASK_COLUMNS` columns. The
page asks for what is on screen and a margin around it, about 140 rows
and 50 columns on a 4K screen; the limits bound one reply's size whatever
a page asks (with `GRID_CHARS`, below). A row or column past the table's
end isn't refused here, where the table isn't known: the reader answers
it with nothing (`fetch`). A sort's `col`, or a choice's `column`, past
the table's columns is refused by the reader before anything is read
(`sorted`, `filtered`, below).

```rust
pub const MAX_ASK_ROWS: usize = 200;

pub const MAX_ASK_COLUMNS: usize = 100;

pub fn parse_grid(raw: &str) -> Option<GridMessage> {
    let message: GridMessage = crate::ui::parse_within(raw, crate::ui::MAX_MESSAGE_BYTES)?;
    match &message {
        GridMessage::Rows { from, to, left, right, .. }
            if from >= to || left >= right || to - from > MAX_ASK_ROWS || right - left > MAX_ASK_COLUMNS =>
        {
            None
        }
        _ => Some(message),
    }
}
```

## The text shown

A cell's text is the file's, character for character (`table.md`, "What
the grid must do with the text"), so it can hold control characters (a
bell, an escape, a line break) and the characters that reorder the text
around them (U+202E, right-to-left override). Every text of the file the
page shows (a cell, a column's name, the file's own name, a reader's
error) is set only as text (`textContent`), never as markup, each cell
isolated for direction (`unicode-bidi: isolate`); and before any of it is
sent, `inert` replaces each such character with a visible stand-in that
does nothing:

- a C0 control (U+0000 to U+001F) by its Control Pictures symbol (U+2400
  to U+241F: `␇` for a bell, `␛` for an escape, `␊` for a line feed), and
  delete (U+007F) by `␡`;
- a C1 control (U+0080 to U+009F), a bidirectional control (the marks
  U+200E, U+200F and U+061C, the embeddings and overrides U+202A to
  U+202E, the isolates U+2066 to U+2069) and the line and paragraph
  separators (U+2028, U+2029), which have no symbol of their own, by its
  code point in angle brackets: `⟨U+202E⟩`.

So no text of the file acts on the page: a cell is one line, and nothing
in it reorders anything. The joiners that hold an emoji or a script's
letters together (U+200D, U+200C) are kept, as they reorder nothing.

```rust
pub fn inert(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for c in text.chars() {
        match c as u32 {
            n @ 0x00..=0x1F => out.push(char::from_u32(0x2400 + n).unwrap_or('\u{FFFD}')),
            0x7F => out.push('\u{2421}'),
            n @ (0x80..=0x9F | 0x061C | 0x200E | 0x200F | 0x202A..=0x202E | 0x2066..=0x2069 | 0x2028 | 0x2029) => {
                out.push_str(&format!("⟨U+{n:04X}⟩"));
            }
            _ => out.push(c),
        }
    }
    out
}
```

A grid's cell is a column wide, so it is sent at most `GRID_CHARS`
characters of its inert text, and `…` after them when there was more
(`shown`); a `cell` ask is answered with the whole value (`Reply::Cell`). Column
names and the file's name are shown the same way, and a column's type
(the tooltip over its name), which names a nested column's fields, is
sent inert. This is only the display's cut, and not the reader's
(`Cell::cut`, below): every text this long is wider than its column
anyway.

```rust
pub const GRID_CHARS: usize = 200;

pub fn shown(text: &str) -> String {
    let text = inert(text);
    match text.char_indices().nth(GRID_CHARS) {
        Some((at, _)) => format!("{}…", &text[..at]),
        None => text,
    }
}
```

## Paging

The grid's reads go through `Source`, the three calls of the reader's
interface paging uses (`table.md`, "The interface"), so that the paging
below is tested against a source that misbehaves on purpose
(`grid.tests.md`), as well as against real files (through `Sheet`,
"Sorting and filtering").

```rust
pub trait Source {
    fn row_count(&mut self) -> table::Result<usize>;
    fn rows(&mut self, a: usize, b: usize) -> table::Result<Vec<Vec<String>>>;
    fn cell(&mut self, row: usize, col: usize) -> table::Result<Option<Cell>>;
}
```

What the page is sent of one row: its cells in the columns asked for, as
shown, and which of those columns the reader cut (`cut`, by column
number); or, for a row the reader couldn't read, the reader's error
(`error`, inert), and no cells.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Line {
    #[serde(skip_serializing_if = "Option::is_none")]
    pub error: Option<String>,
    pub cells: Vec<String>,
    pub cut: Vec<usize>,
}
```

`fetch` reads rows `from` to `to`, columns `left` to `right`, as the
reader's interface asks its callers to (`table.md`, "The interface", and
"What the grid must do with the text"):

- **A short read is asked again from where it stopped.** `rows(a, b)`
  returns at most `table::MAX_ROWS` rows, and fewer when they would pass
  the reader's memory budget; the rows returned start at `a` and follow
  each other, so the next read starts after the last one. Only a read
  that starts at or past the end comes back empty, and that ends the
  fetch: the lines returned are then fewer than asked, and the page knows
  the rest are past the end.
- **A row in error is shown as an error, and the others are kept.** A read
  that fails is tried again for its first row alone; if that fails too,
  the row is a line holding the error, and the fetch goes on from the
  next row. So a row too long to read (the reader's "row N is too long to
  show") is one error line among the rows around it. Where the reader
  fails a whole block of rows at once (rows whose bytes that aren't UTF-8,
  once replaced, would pass the budget; a file changed since it was
  indexed), each row asked for in that block is an error line: the reader
  can't say which of them is at fault.
- **A cut cell is said to be cut.** `rows` gives a cell cut at the
  reader's `MAX_CHARS` with `…` added, but not that it was cut, which
  only `cell` says (`Cell::cut`). So each cell that ends in `…` is asked
  for again by `cell`, which reads it from the rows just read (the
  reader's window) without reading the file again, and its column is in
  `cut` when the reader says so. A cell that is the file's own text
  ending in `…` is asked for too, and isn't cut.

```rust
pub fn fetch(source: &mut impl Source, from: usize, to: usize, left: usize, right: usize) -> Vec<Line> {
    let mut lines = Vec::new();
    let mut at = from;
    while at < to {
        let read = match source.rows(at, to) {
            Err(_) if to - at > 1 => source.rows(at, at + 1),
            read => read,
        };
        match read {
            Ok(rows) if rows.is_empty() => break,
            Ok(rows) => {
                for cells in rows.into_iter().take(to - at) {
                    lines.push(line(source, at, &cells, left, right));
                    at += 1;
                }
            }
            Err(e) => {
                lines.push(Line { error: Some(inert(&e.0)), cells: Vec::new(), cut: Vec::new() });
                at += 1;
            }
        }
    }
    lines
}

fn line(source: &mut impl Source, row: usize, cells: &[String], left: usize, right: usize) -> Line {
    let mut line = Line { error: None, cells: Vec::new(), cut: Vec::new() };
    for (col, text) in cells.iter().enumerate().take(right).skip(left) {
        if text.ends_with('…') && matches!(source.cell(row, col), Ok(Some(Cell { cut: true, .. }))) {
            line.cut.push(col);
        }
        line.cells.push(shown(text));
    }
    line
}
```

## Sorting and filtering

Every column header sorts (W7, D258). A click on a header cycles its
column ascending, descending, and unsorted again; every sorted column
applies at once, in the order its header was first clicked, so two
sorted headers are a two-column sort, the second ordering the first's
ties. A header that cycles keeps its place among the keys; one unsorted
and then clicked again goes last. That state is `Sort`, held by the
reader (`answer`), so a click the reader refuses leaves it as it was.
The sort itself is `Whole::sorted` (`table.md`, "The whole table"):
stable, empty cells last in either direction, each column by its type's
order (a CSV or JSON column by the type the grid shows it as, so a
number column sorts as numbers).

The bar is the filter field (D255): a condition in SQL's WHERE syntax,
kept small (D254; `table.md`, "The filter's text"), keeps the rows it is
true of. Sort and filter compose: the rows a filter keeps are sorted by
the headers' keys, a new filter keeps the sort, and a sort keeps the
filter. Empty text clears the filter.

The filter solves loudly (the Human's principle, 2026-12-09): a value
of another kind than its column is asked about, not refused and not
guessed (`table.md`, "The filter's text"). The reader answers such a
filter `filter-asked`, one question a column, and runs nothing; the
page shows each question in the message line under the bar with its
choices as buttons, and a button asks for the filter again with the
choice (`choose`). `Sheet` keeps each column's choice for the page's
life (`choices`: in the reader, so never saved, and gone when the page
is; a filter that is stopped keeps none it brought, "The reader"), applies it to every later filter on the column, and says so each
time in `filtered` (`Said`), where the page shows it with a Change
button that forgets it and asks again. A choice that rewrites the value
(quotes put on or taken off) comes back as the text that ran
(`Filtered::text`, raw: only messages are made inert), which the page
puts in the field, unless the user has changed the field since the ask
or another filter is waiting, so the field holds what ran. Change puts
back the text the user typed before the rewrite and asks again; until
an answer replaces it, the line keeps saying which choice the rows on
screen were filtered with ("Rows still filtered with zip compared as
text; answer above to change."), with the question and after a sort.

A cell that doesn't read as its column's inferred type (`table.md`,
"Comparing text-held values"), or as the kind a choice compares a text
column as, is empty to a filter's comparisons and sorted last. The
reader marks such cells in each column a filter compares or a sort
orders by (`unreadable`: a mask a column and kind, 1 bit a row, kept by
the sheet as the table doesn't change; `masks`). A filter on a table
held makes the masks it needs before its rows change, under its cancel,
so a cancel there is answered `filter-stopped` and changes nothing; a
first filter makes them after its whole read, and on a cancel drops the
table again, as it was before. Counting then only reads the masks
(`unread_in`). The counts (`Unread`, and a choice's `Said`) go with
`filtered` and `sorted`: for a filter, all such cells and those of them
in rows it kept, so the page can say which were left out with their
rows and which are in rows kept anyway (by `IS NULL`, or an `OR` that
found the row another way): "2 cells in price aren't numbers: left
out", "… 1 left out, 1 in rows kept anyway"; for a sort, those in the
rows on screen, all the table's or the filter's kept rows (`Count`):
"… sorted last".
Treating such a column as text instead isn't offered.

`Sorts` is a source that can be put in an order and filtered, and says
how many columns it has (`columns`): `sort`
takes the keys (none for the file's own order) and the row selected, by
its place in the order the page has, and gives that row's place in the
new order, so the selection stays on the same row's data; or why the
table can't be held (`NotHeld`), and then the order is unchanged.
`filter` takes the field's text and the row selected the same way, and
gives that row's place (the first row's if the filter drops it) with how
many rows are kept and how many the table has (`Filtered`: N of M); or
why not (`NotFiltered`): the text is wrong (`Wrong`: it doesn't parse,
names no column, or holds a value its column's type can't read, all
found before the table is read), it needs a choice (`Asked`, above), or
the table can't be held (`NotHeld`).
Either way the rows and their order are unchanged. A filter whose
cancel was asked for (`Cancels`, below) stops at its next check and
leaves them unchanged too. `Filtered`'s counts are none only for a clear
with no table held, where the page has the count already or is still
waiting on it, and no count is made for it.

`Sheet` is the reader's table, its sort keys, the rows its filter kept
and their order (`Held`, while any is set). Its first sort or filter reads the
table whole (`Table::whole`), which first checks that its estimate fits
in the memory available now, less what other tables' reads and sorts
have reserved (D256; `table.md`, "Available memory"); this runs on the
reader's thread, as every read does, never on the browser's. A filter
first reserves what it can allocate (`Whole::filter_estimate`), and
keeps the rows it is true of, in the file's order. Two things a
filter holds aren't in any reservation: the rows a filter kept stay held
(4 bytes a row) while the next sort reserves only its own estimate, and
a table held stays held while a later filter or sort reserves its own.
Both are memory already in use, which the system's figure of what is
available, read just before each reservation, has already taken off.
Every sort,
the first and each after it, first reserves what it can allocate
(`Whole::sort_estimate`: its key columns joined or parsed, and the
order), checked against the memory available then, so a further key
column on a table held whole can still be refused for memory; the
reservation ends with the sort. A sort reserves 2.0 times its estimate
(`table::SORT_HEADROOM`, measured in `table.md`), where a read reserves
4.5 times its own (D256); a filter reserves the same 2.0 times. A sort
with a filter sorts only the rows kept; a new filter is sorted by the
keys there are. The whole table is kept while
any column is sorted or a filter is set, so a second header, a change of
direction or another filter works again without reading the file (the
timings are `table.md`'s), and is dropped once every header is unsorted
and the filter cleared: paging then reads the file again, as before any
sort. Held, a page of rows is the whole table's rows at the row numbers
the sort or the filter gave, in that order (`Whole::rows`), and a cell
the one at its row's number. The table held is sorted and filtered where it
is held, and its rows and order replaced only once the new ones are
made (`Held::arranged`, then `Sheet::arrange`); with none held, the
table is read whole and held, with its rows and order, only once they
are made, so a sort or filter
that fails or panics part way (an error, a refusal for memory, or a
fault) leaves the table, the rows and the order there were, which the
keys the reader keeps and the marks and count the page shows still
describe. Stopped (its page gone), the table is dropped instead; a
cancelled filter leaves it held. In a test-hooks build, `panic_in_sort`
puts a fault in the nth sort or filter that gets as far as holding its
table, and `use_pool` gives the sheet a memory pool of its own in place
of the process's `MEMORY` (every whole read and reservation the sheet
makes goes to its pool), so a test can see its reservations alone.

Escape while a filter runs cancels it (`cancel`, above): its whole read,
its filter and its sort run under the reader's stop or the filter's own
(`table::Stop::or`), `Cancels` holds the filter running and the highest
seq cancelled, so a cancel that comes before its filter starts stops it
as it starts, and the filter is answered `filter-stopped`. The page then
asks for the clear it queued. No timer is involved: the stop is checked
where the read and the filter already check it.

Nothing of a sort or a filter is saved (D257): the reader and the page
hold it, so a table opens unsorted and unfiltered, with an empty field,
after a restart or when opened again.

The page shows "Sorting…" or "Filtering…" in the bar from a header's
ask, or a filter's, until its answer, as a first one on a large file
takes seconds (no timer: set as the ask goes, cleared as the answer
comes). Every ask is answered: sorted or refused, filtered, failed or
refused. A panic in the table's own reading or sorting is caught
there (`table.md`, "No panics") and answered as the reader's failure
("… couldn't be sorted or filtered: the file could not be read (the
reader failed: …)"); one elsewhere on the sort's path (the estimate,
the memory reading, the grid's own code) is caught here and answered as
"the sort failed unexpectedly" (`PANICKED`), or for a filter "the
filter failed unexpectedly" (`FILTER_PANICKED`). The small parts of
`Whole::sorted_until` outside its own guard (its stop checks, the list
of row numbers it starts from and the check that they are in the table)
are caught here too. Either way the reader goes on, and the table, its
rows, its order and the keys stay as they were (above). If the selection
was moved to another row while the sort ran, it stays on that row's
place (in the new order) rather than going to where the row selected at
the click went; a move within the row (another
column) doesn't count.
Only the first sorted header has `aria-sort` (ARIA allows one); each
header's button is named for assistive technology with its sort and its
place among the keys ("name, sorted ascending, 2nd"), and the visible
mark is hidden from it. The headers are each a Tab stop: one stop for
all, with the arrow keys moving between them, would change what the
arrows do (they move the selected cell, D258), so it isn't done.

```rust
pub trait Sorts: Source {
    fn sort(&mut self, keys: &[SortKey], row: usize) -> Result<usize, NotHeld>;
    fn filter(&mut self, text: &str, row: usize, cancel: &table::Stop, choose: &[Chosen]) -> Result<Filtered, NotFiltered>;
    fn settle(&mut self, done: bool, stopped: bool);
    fn unread(&mut self, columns: &[usize]) -> Vec<Unread>;
    fn columns(&self) -> usize;
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Unread {
    pub column: usize,
    pub name: String,
    pub kind: &'static str,
    pub count: usize,
    pub kept: usize,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Chosen {
    pub column: usize,
    pub choice: Chose,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum Chose {
    Numbers,
    Booleans,
    Text,
    Number,
    Forget,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Filtered {
    pub row: usize,
    pub rows: Option<usize>,
    pub total: Option<usize>,
    pub text: String,
    pub said: Vec<Said>,
    pub unread: Vec<Unread>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Said {
    pub column: usize,
    pub name: String,
    pub choice: &'static str,
    pub value: String,
    pub unread: Option<usize>,
    pub kept: Option<usize>,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Asked {
    pub column: usize,
    pub name: String,
    pub mismatch: &'static str,
    pub value: String,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum NotFiltered {
    Wrong(table::Error),
    NotHeld(NotHeld),
    Asked(Vec<Asked>),
}

pub struct Sheet {
    table: Table,
    reader: table::Stop,
    choices: table::Choices,
    unread: std::collections::HashMap<(usize, Option<ReadAs>), arrow_buffer::BooleanBuffer>,
    pool: &'static table::Pool,
    held: Option<Held>,
    before: Option<Before>,
    chosen_before: Option<table::Choices>,
    #[cfg(feature = "test-hooks")]
    fault: (usize, Option<usize>),
}

enum Before {
    Unheld,
    Whole(Held),
    Parts { keys: Vec<SortKey>, kept: Option<Option<Vec<u32>>>, sorted: Option<Vec<u32>> },
}

struct Held {
    whole: Whole,
    keys: Vec<SortKey>,
    kept: Option<Vec<u32>>,
    sorted: Option<Vec<u32>>,
}

struct Arranged {
    kept: Option<Option<Vec<u32>>>,
    sorted: Option<Vec<u32>>,
}

impl Sheet {
    pub fn new(table: Table) -> Sheet {
        Sheet {
            reader: table.stop().clone(),
            choices: table::Choices::new(),
            unread: Default::default(),
            table,
            pool: &table::MEMORY,
            held: None,
            before: None,
            chosen_before: None,
            #[cfg(feature = "test-hooks")]
            fault: (0, None),
        }
    }

    #[cfg(feature = "test-hooks")]
    pub fn panic_in_sort(&mut self, call: usize) {
        self.fault = (0, Some(call));
    }

    #[cfg(feature = "test-hooks")]
    pub fn use_pool(&mut self, pool: &'static table::Pool) {
        self.pool = pool;
    }

    fn at(&self, row: usize) -> Option<u32> {
        match &self.held {
            Some(held) => held.order().get(row).copied(),
            None => u32::try_from(row).ok(),
        }
    }

    fn arrange(&mut self, keys: &[SortKey], filter: Option<Option<&Filter>>, row: usize) -> Result<usize, NotHeld> {
        let at = self.at(row);
        let filtered = match filter {
            Some(filter) => filter.is_some(),
            None => self.held.as_ref().is_some_and(|h| h.kept.is_some()),
        };
        if keys.is_empty() && !filtered {
            self.before = Some(self.held.take().map_or(Before::Unheld, Before::Whole));
            return Ok(at.map_or(0, |at| at as usize));
        }
        let stop = self.table.stop().clone();
        let place = |held: &Held| at.and_then(|at| held.order().iter().position(|&r| r == at)).unwrap_or(0);
        let made = match &mut self.held {
            Some(held) => {
                #[cfg(feature = "test-hooks")]
                fault(&mut self.fault);
                held.arranged(keys, filter, &stop, self.pool).map(|arranged| {
                    self.before = Some(held.apply(keys, arranged));
                    place(held)
                })
            }
            None => {
                let whole = self.table.whole_in(self.pool, &table::available_memory)?.reserving_in(self.pool);
                let mut held = Held { whole, keys: Vec::new(), kept: None, sorted: None };
                #[cfg(feature = "test-hooks")]
                fault(&mut self.fault);
                held.arranged(keys, filter, &stop, self.pool).map(|arranged| {
                    held.apply(keys, arranged);
                    let at = place(&held);
                    self.held = Some(held);
                    self.before = Some(Before::Unheld);
                    at
                })
            }
        };
        if made.is_err() && self.reader.stopped() {
            self.held = None;
        }
        made
    }
}

impl Held {
    fn apply(&mut self, keys: &[SortKey], arranged: Arranged) -> Before {
        let kept = arranged.kept.map(|kept| std::mem::replace(&mut self.kept, kept));
        Before::Parts { keys: std::mem::replace(&mut self.keys, keys.to_vec()), kept, sorted: std::mem::replace(&mut self.sorted, arranged.sorted) }
    }

    fn order(&self) -> &[u32] {
        self.sorted.as_deref().or(self.kept.as_deref()).unwrap_or_default()
    }

    fn arranged(
        &self,
        keys: &[SortKey],
        filter: Option<Option<&Filter>>,
        stop: &table::Stop,
        pool: &table::Pool,
    ) -> Result<Arranged, NotHeld> {
        let reserve = |estimate| pool.reserve_within(estimate, table::available_memory()?, table::SORT_HEADROOM);
        let kept = match filter {
            None => None,
            Some(None) => Some(None),
            Some(Some(filter)) => {
                let _reserved = reserve(self.whole.filter_estimate(filter))?;
                Some(Some(self.whole.filtered_until(filter, stop)?))
            }
        };
        let rows = match &kept {
            Some(kept) => kept.as_deref(),
            None => self.kept.as_deref(),
        };
        let sorted = match keys {
            [] => None,
            keys => {
                let _reserved = reserve(self.whole.sort_estimate(keys))?;
                Some(self.whole.sorted_until(keys, rows, stop)?)
            }
        };
        Ok(Arranged { kept, sorted })
    }
}

impl Source for Sheet {
    fn row_count(&mut self) -> table::Result<usize> {
        match &self.held {
            Some(held) => Ok(held.order().len()),
            None => self.table.row_count(),
        }
    }

    fn rows(&mut self, a: usize, b: usize) -> table::Result<Vec<Vec<String>>> {
        match &self.held {
            Some(held) => match held.order().get(a..b.min(held.order().len())) {
                Some(rows) if !rows.is_empty() => held.whole.rows(rows),
                _ => Ok(Vec::new()),
            },
            None => self.table.rows(a, b),
        }
    }

    fn cell(&mut self, row: usize, col: usize) -> table::Result<Option<Cell>> {
        match &self.held {
            Some(held) => match held.order().get(row) {
                Some(&at) => held.whole.cell(at, col),
                None => Err(table::Error(format!("no row {row}: the table ends before it"))),
            },
            None => self.table.cell(row, col),
        }
    }
}

#[derive(Clone, Copy)]
enum Count {
    Filter,
    Sort,
}

impl Sheet {
    fn masks(&mut self, wanted: &[(usize, Option<ReadAs>)], stop: &table::Stop) -> table::Result<()> {
        let Some(held) = self.held.as_ref() else { return Ok(()) };
        for &(column, kind) in wanted {
            if let std::collections::hash_map::Entry::Vacant(entry) = self.unread.entry((column, kind)) {
                entry.insert(held.whole.unreadable(column, kind, stop)?);
            }
        }
        Ok(())
    }

    fn unread_in(&self, column: usize, kind: Option<ReadAs>, count: Count) -> Option<Unread> {
        let held = self.held.as_ref()?;
        let bad = self.unread.get(&(column, kind))?;
        let in_kept = held.kept.as_ref().map(|kept| kept.iter().filter(|&&r| (r as usize) < bad.len() && bad.value(r as usize)).count());
        let (count, kept) = match (count, in_kept) {
            (Count::Filter, Some(in_kept)) => (bad.count_set_bits(), in_kept),
            (Count::Filter, None) => (bad.count_set_bits(), 0),
            (Count::Sort, Some(in_kept)) => (in_kept, 0),
            (Count::Sort, None) => (bad.count_set_bits(), 0),
        };
        let field = held.whole.schema().fields().get(column)?;
        let what = match (kind, field.data_type()) {
            (Some(ReadAs::Numbers), _) | (None, arrow_schema::DataType::Int64 | arrow_schema::DataType::Float64) => "numbers",
            (Some(ReadAs::Booleans), _) | (None, arrow_schema::DataType::Boolean) => "true or false",
            (None, arrow_schema::DataType::Date32) => "dates",
            _ => "times",
        };
        (count > 0).then(|| Unread { column, name: shown(field.name()), kind: what, count, kept })
    }
}

impl Sorts for Sheet {
    fn columns(&self) -> usize {
        self.table.schema().fields().len()
    }

    fn sort(&mut self, keys: &[SortKey], row: usize) -> Result<usize, NotHeld> {
        let sorted = self.arrange(keys, None, row);
        self.before = None;
        sorted
    }

    fn settle(&mut self, done: bool, stopped: bool) {
        if let Some(choices) = self.chosen_before.take().filter(|_| stopped) {
            self.choices = choices;
        }
        match (self.before.take(), done && !stopped) {
            (_, true) | (None, false) => {}
            (Some(Before::Unheld), false) => self.held = None,
            (Some(Before::Whole(held)), false) => self.held = Some(held),
            (Some(Before::Parts { keys, kept, sorted }), false) => {
                if let Some(held) = &mut self.held {
                    (held.keys, held.sorted) = (keys, sorted);
                    if let Some(kept) = kept {
                        held.kept = kept;
                    }
                }
            }
        }
    }

    fn unread(&mut self, columns: &[usize]) -> Vec<Unread> {
        let stop = self.reader.clone();
        let wanted: Vec<(usize, Option<ReadAs>)> = columns.iter().map(|&c| (c, None)).collect();
        if self.masks(&wanted, &stop).is_err() {
            return Vec::new();
        }
        columns.iter().filter_map(|&column| self.unread_in(column, None, Count::Sort)).collect()
    }

    fn filter(&mut self, text: &str, row: usize, cancel: &table::Stop, choose: &[Chosen]) -> Result<Filtered, NotFiltered> {
        self.chosen_before = Some(self.choices.clone());
        for chosen in choose {
            match chosen.choice {
                Chose::Numbers => self.choices.insert(chosen.column, Choice::Numbers),
                Chose::Booleans => self.choices.insert(chosen.column, Choice::Booleans),
                Chose::Text => self.choices.insert(chosen.column, Choice::Text),
                Chose::Number => self.choices.insert(chosen.column, Choice::Number),
                Chose::Forget => self.choices.remove(&chosen.column),
            };
        }
        let read = table::read_filter(text, self.table.schema(), &self.choices).map_err(NotFiltered::Wrong)?;
        let names: Vec<String> = self.table.schema().fields().iter().map(|f| shown(f.name())).collect();
        let name = |column: usize| names.get(column).cloned().unwrap_or_default();
        if !read.asked.is_empty() {
            let asked = read.asked.iter().map(|a| Asked {
                column: a.column,
                name: name(a.column),
                mismatch: match a.mismatch {
                    Mismatch::TextNumber => "text-number",
                    Mismatch::TextBoolean => "text-boolean",
                    Mismatch::NumberText => "number-text",
                },
                value: shown(&a.value),
            });
            return Err(NotFiltered::Asked(asked.collect()));
        }
        let filter = read.filter;
        if let Some(filter) = &filter {
            self.table.check_filter(filter).map_err(NotFiltered::Wrong)?;
        }
        let read_as = |choice: Choice| match choice {
            Choice::Numbers => Some(ReadAs::Numbers),
            Choice::Booleans => Some(ReadAs::Booleans),
            _ => None,
        };
        let as_kind: Vec<(usize, Option<ReadAs>)> =
            read.said.iter().filter_map(|s| read_as(s.choice).map(|kind| (s.column, Some(kind)))).collect();
        let named: Vec<usize> = filter.iter().flat_map(|f| f.named()).filter(|c| !as_kind.iter().any(|(k, _)| k == c)).collect();
        let wanted: Vec<(usize, Option<ReadAs>)> = as_kind.iter().copied().chain(named.iter().map(|&c| (c, None))).collect();
        let counting = self.reader.or(cancel);
        let was_held = self.held.is_some();
        if was_held {
            self.masks(&wanted, &counting).map_err(|e| NotFiltered::NotHeld(NotHeld::Failed(e)))?;
        }
        let keys = self.held.as_ref().map(|h| h.keys.clone()).unwrap_or_default();
        let before = self.held.as_ref().map(|h| h.whole.row_count());
        self.table.stop_with(self.reader.or(cancel));
        let arranged = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| self.arrange(&keys, Some(filter.as_ref()), row)));
        self.table.stop_with(self.reader.clone());
        let row = arranged.unwrap_or_else(|panic| std::panic::resume_unwind(panic)).map_err(NotFiltered::NotHeld)?;
        if !was_held {
            if let Err(e) = self.masks(&wanted, &counting) {
                self.held = None;
                return Err(NotFiltered::NotHeld(NotHeld::Failed(e)));
            }
        }
        let (rows, total) = match (&self.held, before) {
            (Some(held), _) => (Some(held.order().len()), Some(held.whole.row_count())),
            (None, total) => (total, total),
        };
        let mut said = Vec::new();
        for s in &read.said {
            let read_as = read_as(s.choice);
            let counted = read_as.and_then(|kind| self.unread_in(s.column, Some(kind), Count::Filter));
            let choice = match s.choice {
                Choice::Numbers => "numbers",
                Choice::Booleans => "booleans",
                Choice::Text => "text",
                Choice::Number => "number",
            };
            let (unread, kept) = match (read_as, counted) {
                (Some(_), Some(u)) => (Some(u.count), Some(u.kept)),
                (Some(_), None) => (Some(0), Some(0)),
                _ => (None, None),
            };
            said.push(Said { column: s.column, name: name(s.column), choice, value: shown(&s.value), unread, kept });
        }
        let unread = named.iter().filter_map(|&column| self.unread_in(column, None, Count::Filter)).collect();
        Ok(Filtered { row, rows, total, text: read.text, said, unread })
    }
}
```

```rust
#[cfg(feature = "test-hooks")]
fn fault((calls, at): &mut (usize, Option<usize>)) {
    *calls += 1;
    assert!(*at != Some(*calls), "a fault put in the sort by the tests");
}
```

```rust
#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct Sort(Vec<SortKey>);

impl Sort {
    pub fn clicked(&self, column: usize) -> Sort {
        let mut keys = self.0.clone();
        match keys.iter().position(|k| k.column == column) {
            None => keys.push(SortKey { column, descending: false }),
            Some(at) if !keys[at].descending => keys[at].descending = true,
            Some(at) => {
                keys.remove(at);
            }
        }
        Sort(keys)
    }

    pub fn keys(&self) -> &[SortKey] {
        &self.0
    }
}
```

## The replies

What the reader sends the page, each answering an ask or a step of its
own:

- `opened`: the file opened, with its name, its format for the status
  line (`CSV`, `TSV`, `CSV (semicolon)` for a CSV read with semicolons,
  `Parquet`, `JSON` or `Arrow`), its columns (each
  its name as shown, its Arrow type, and whether that type is a number's,
  which the page aligns right), its row count when the file's footer
  gives it (Parquet and Arrow IPC; `rows`, none for CSV, TSV and JSON until
  counted), and the reader's cut, `limit` (`table::MAX_CHARS`), which
  the page says for a screen reader of a value it cut ("more than 10,000
  characters"); `inside`, inert, the key of a JSON object whose one list
  of records was opened as the table by itself (`table::Table::inside`),
  which the page says once in its message line ("Showing “key”, the
  list inside this file"), none otherwise; and, for main
  alone, never sent to the page (`#[serde(skip)]`), the columns' names
  as the file has them (`names`), which saved queries are fitted to
  ("Saved queries");
- `failed`: the file couldn't be opened (a bad, truncated or wrong-format
  file, a file not there), with the reader's error: the page shows its
  error page instead of the grid;
- `not-table`: a JSON file that can't be a table (`table::Unfit`): what
  it is (`message`, inert) and the keys of its object that hold arrays
  of objects (`keys`, each inert): the page shows its error page with a
  button for each key, Open "key" as a table, and Open as text. The keys
  as the file has them (`raw`) are kept for main, which opens the one a
  button names by its place, and are never sent;
- `refused`: the file was refused before anything of it was read (a
  `judged` file whose name now leads elsewhere, "The reader"), with why:
  the page shows its error page, saying the file was refused;
- `as-text`: a JSON file the reader was asked to guess (`Json::Guess`)
  isn't a list of records, nor an object holding one: main shows it as
  text instead, and returns before sending the reply on, so the page,
  about to be replaced, never gets it;
- `counted`, or `count-failed` with the reader's error: the rows of a CSV,
  TSV or JSON file, once counted;
- `rows`: the lines of an ask for rows (`fetch`), from its first row and
  column;
- `cell`: one value, inert and whole as the reader gives it, `None` for a
  null, whether the reader cut it, or the reader's error for it;
- `sorted`: a `sort` ask done, with the keys now applied (`Key`: a column
  and whether it is descending, in the order they apply; none when the
  last header was unsorted), where the selected row's data now is, and
  the key columns' cells that didn't read as their type (`unread`);
- `sort-refused`: a `sort` ask refused, with why, from `NotHeld`'s
  message for the file ("big.csv is too large to sort or filter in the
  memory available now.", or "big.csv can't be sorted or filtered: Mako
  can't tell how much memory it would need.", or a read's error), inert:
  the page keeps its order and its headers' marks, and main says it in a
  notice (`main.md`, "A table");
- `filtered`: a `filter` ask done (or a filter cleared), with the rows
  now shown (`rows`, N), the table's (`total`, M; both none for a clear
  with no table held), where the selected row's data now is, the text
  that ran (`text`, raw), each column's choice applied (`said`, with the
  cells that didn't read as the chosen kind and how many of them are in
  kept rows) and the compared columns' unread cells (`unread`, likewise); the page shows "N of M rows" while a filter
  is set;
- `filter-asked`: a `filter` ask that needs a choice (`asked`: each
  column, its name, which mismatch, `text-number`, `text-boolean` or
  `number-text`, and the value), run not at all;
- `filter-failed`: a `filter` ask whose text is wrong, with why, inert:
  the bar says it, and nothing else changes;
- `filter-refused`: a `filter` ask refused, with why, as `sort-refused`
  is, and said in a notice the same way;
- `filter-stopped`: a `filter` ask cancelled, before it ended or as it
  did (above, `filtered`): nothing changes, its rows nor the choices it
  brought (`choose`), which are kept only when it isn't stopped.

`script` is each as the page's own call, `window.mako.take`, with the
reply as JSON, which is a JavaScript expression: its strings can hold no
character that ends them, whatever the file holds.

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Column {
    pub name: String,
    pub kind: String,
    pub numeric: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(tag = "type", rename_all = "kebab-case")]
pub enum Reply {
    Opened {
        name: String,
        format: &'static str,
        columns: Vec<Column>,
        rows: Option<usize>,
        limit: usize,
        inside: Option<String>,
        #[serde(skip)]
        names: Vec<String>,
    },
    Failed { name: String, message: String },
    NotTable {
        name: String,
        message: String,
        keys: Vec<String>,
        #[serde(skip)]
        raw: Vec<String>,
    },
    Refused { name: String, message: String },
    AsText { name: String },
    Counted { rows: usize },
    CountFailed { message: String },
    Rows { seq: u64, from: usize, left: usize, lines: Vec<Line> },
    Cell { seq: u64, row: usize, col: usize, text: Option<String>, cut: bool, error: Option<String> },
    Sorted { seq: u64, keys: Vec<Key>, row: usize, unread: Vec<Unread> },
    SortRefused { seq: u64, message: String },
    Filtered { seq: u64, rows: Option<usize>, total: Option<usize>, row: usize, text: String, said: Vec<Said>, unread: Vec<Unread> },
    FilterAsked { seq: u64, asked: Vec<Asked> },
    FilterFailed { seq: u64, message: String },
    FilterRefused { seq: u64, message: String },
    FilterStopped { seq: u64 },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
pub struct Key {
    pub column: usize,
    pub descending: bool,
}

impl Reply {
    pub fn script(&self) -> String {
        let json = serde_json::to_string(self).expect("a reply is strings and numbers");
        format!("window.mako && window.mako.take({json});")
    }
}
```

## Saved queries

The filters that ran are kept as saved queries (W7 task 6; main keeps
the list, `ui::Queries`), and every table's page is sent them all, for
the suggestions under its filter field. `suggestions` orders them for
one table, whose columns are `columns`, the file's own names (not those
the grid shows, made inert and cut: a name of 250 characters, or one
holding a control character, is named whole in a query that runs):
first those that fit it
(`table::query_fits`), then the rest, each with why not (`reason`);
within each, the most recent first (`queries` is oldest first, as the
file is). `queries_script` is the list as the page's own call, as a
reply is (`queries`).

```rust
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Suggestion {
    pub text: String,
    pub fits: bool,
    pub reason: Option<String>,
}

pub fn suggestions<'a>(queries: impl DoubleEndedIterator<Item = &'a str>, columns: &[&str]) -> Vec<Suggestion> {
    let (mut fit, mut rest) = (Vec::new(), Vec::new());
    for text in queries.rev() {
        match table::query_fits(text, columns) {
            Ok(()) => fit.push(Suggestion { text: text.to_string(), fits: true, reason: None }),
            Err(why) => rest.push(Suggestion { text: text.to_string(), fits: false, reason: Some(inert(&why)) }),
        }
    }
    fit.extend(rest);
    fit
}

pub fn queries_script(list: &[Suggestion]) -> String {
    let json = serde_json::json!({ "type": "queries", "list": list });
    format!("window.mako && window.mako.take({json});")
}
```

## The reader

Each grid has a reader: a thread of its own that holds the `Table` and
answers the page's asks one at a time, sending each reply through
`reply` (in the browser, an event to the event loop with the view's key,
which main hands to the page). So opening the file, counting its rows,
and a read far down a file not walked yet (`table.md`: a few hundred
milliseconds for 100 MB) never hold up the browser's thread. The asks
come through a channel (`ask`); dropping the `Reader` (its page closed or
reloaded) closes it and stops the reader (`table::Stop`): a count's walk,
a byte scan, a whole read or a sort in progress ends at its next check
(each 1,024 records, each megabyte, each batch; a sort before and after
each key column's join and the sort itself), the table it held is
dropped, nothing more is sent (no reply of any kind, the file's opening
included, once stopped), and the thread ends and closes the file. What
isn't interrupted: the file's open and its sample read (at most a
megabyte or so), and a sort's own ordering once it has begun. Its replies would be dropped anyway,
as a closed or reloaded view's events are (`main.md`, "A table"); not
sending them also keeps a stopped read's error from being sent as a
refusal.

In a test-hooks build, `Reader::open_stopped` opens a reader under a
given stop (one with a hook), so a test can hold a filter in its work
and cancel it through the reader, as the page does; such a reader has
that stop alone, not the pause below. Every reader `Reader::open` opens
in a test-hooks build has a pause of its own (`hold::Gate`), the hook of
its stop: a scenario arms it (`Reader::hold`, main's `grid-hold` step,
naming the table), the reader's next stop check, in whatever it is
doing, says so (main logs `grid-held`) and waits on a condition
variable until `Reader::release` (`grid-release`), a cancel, or the
reader's drop. So a scenario can hold one table's filter while the user
types and see what the page does when it comes back; other readers run
on. No timer is involved, and a plain build has none of it.

If the thread can't be started, the page is told the file couldn't be
opened, with the system's error.

A table whose address is the file a page's link resolved to (one opened
in the page's place, or behind and waiting: `main.md`, "A table") is
opened `judged`, as such a Markdown page is (`markdown.md`, "What the
page may load"): its address was the file's real path when the rule for
links let the link through, and must still be when the reader opens it.
If the name now leads elsewhere (the file was swapped for a symbolic
link to another file while the lane waited), the file is refused
(`Reply::Refused`, `MOVED`) and nothing of the file it leads to is read;
otherwise the reader reads the file it judged (`Reach::opened`). The
check is made on the reader's thread, as every open of the file is. A
table the user named (typed, dropped, picked) is opened by its name, as
a Markdown page the user named is.

```rust
pub const MOVED: &str = "Its name now leads to another file.";

pub struct Reader {
    asks: mpsc::Sender<GridMessage>,
    stop: table::Stop,
    cancels: std::sync::Arc<Cancels>,
    #[cfg(feature = "test-hooks")]
    hold: std::sync::Arc<hold::Gate>,
}

#[derive(Debug, Default)]
pub struct Cancels {
    up_to: std::sync::atomic::AtomicU64,
    running: std::sync::Mutex<Option<(u64, table::Stop)>>,
}

impl Cancels {
    fn running(&self) -> std::sync::MutexGuard<'_, Option<(u64, table::Stop)>> {
        self.running.lock().unwrap_or_else(|e| e.into_inner())
    }

    pub fn cancel(&self, seq: u64) {
        self.up_to.fetch_max(seq, std::sync::atomic::Ordering::SeqCst);
        if let Some((at, stop)) = self.running().as_ref() {
            if *at <= seq {
                stop.stop();
            }
        }
    }

    fn start(&self, seq: u64) -> table::Stop {
        let stop = table::Stop::default();
        *self.running() = Some((seq, stop.clone()));
        if self.up_to.load(std::sync::atomic::Ordering::SeqCst) >= seq {
            stop.stop();
        }
        stop
    }

    fn end(&self) {
        *self.running() = None;
    }
}

impl Reader {
    pub fn open(path: PathBuf, judged: Option<Reach>, json: Json, reply: impl Fn(Reply) + Clone + Send + 'static) -> Reader {
        #[cfg(not(feature = "test-hooks"))]
        return Reader::start(path, judged, json, table::Stop::default(), reply);
        #[cfg(feature = "test-hooks")]
        {
            let gate = std::sync::Arc::new(hold::Gate::default());
            let held = gate.clone();
            let mut reader = Reader::start(path, judged, json, table::Stop::hooked(move |_| held.at_check()), reply);
            reader.hold = gate;
            reader
        }
    }

    #[cfg(feature = "test-hooks")]
    pub fn open_stopped(path: PathBuf, stop: table::Stop, reply: impl Fn(Reply) + Clone + Send + 'static) -> Reader {
        Reader::start(path, None, Json::Table, stop, reply)
    }

    #[cfg(feature = "test-hooks")]
    pub fn hold(&self, on_held: impl Fn() + Send + 'static) {
        self.hold.arm(on_held);
    }

    #[cfg(feature = "test-hooks")]
    pub fn release(&self) {
        self.hold.release();
    }

    fn start(path: PathBuf, judged: Option<Reach>, json: Json, stop: table::Stop, reply: impl Fn(Reply) + Clone + Send + 'static) -> Reader {
        let (asks, taken) = mpsc::channel();
        let (name, answer) = (shown(&file_name(&path)), reply.clone());
        let (stopped, cancels) = (stop.clone(), std::sync::Arc::new(Cancels::default()));
        let cancelled = cancels.clone();
        let started = std::thread::Builder::new()
            .name("mako-table".into())
            .spawn(move || serve(&path, judged.as_ref(), &json, stopped, &cancelled, &taken, &answer));
        if let Err(e) = started {
            reply(Reply::Failed { name, message: format!("the file's reader couldn't start: {e}") });
        }
        Reader {
            asks,
            stop,
            cancels,
            #[cfg(feature = "test-hooks")]
            hold: Default::default(),
        }
    }

    pub fn cancel(&self, seq: u64) {
        self.cancels.cancel(seq);
        #[cfg(feature = "test-hooks")]
        self.hold.release();
    }

    pub fn ask(&self, message: GridMessage) {
        if let GridMessage::Cancel { seq } = message {
            return self.cancel(seq);
        }
        // Fails only once the thread has ended (its file couldn't be
        // opened): there is nothing left to answer.
        let _ = self.asks.send(message);
    }
}

impl Drop for Reader {
    fn drop(&mut self) {
        self.stop.stop();
        #[cfg(feature = "test-hooks")]
        self.hold.release();
    }
}

fn file_name(path: &Path) -> String {
    path.file_name().map_or_else(|| path.display().to_string(), |n| n.to_string_lossy().into_owned())
}
```

`serve` opens the file and says so (`opened`, or `failed`, `not-table`,
`refused` or `as-text` and the thread ends), then answers the asks
(`answer`). What main asks of a JSON file is `Json`: `Guess` for a page
with no choice yet, which answers `as-text` at once unless the file's
first characters start a list of records (`table::looks_like_records`)
or it is one object whose one key holds such a list
(`table::holds_one_list`, which streams the object to its end; the
object is then scanned again as it opens); `Table`, for a table the user asked for; or
`Key`, for a page whose not-table key the user chose, which opens that
key's array. Other formats ignore it. A JSON file is opened by its
shape (`Table::open_json`) under the reader's stop, so a page closed
while a large object is scanned stops the scan.

```rust
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Json {
    Guess,
    Table,
    Key(String),
}

fn serve(
    path: &Path,
    judged: Option<&Reach>,
    json: &Json,
    stop: table::Stop,
    cancels: &Cancels,
    asks: &mpsc::Receiver<GridMessage>,
    reply: &impl Fn(Reply),
) {
    let reply = &|r| {
        if !stop.stopped() {
            reply(r)
        }
    };
    let name = shown(&file_name(path));
    let file = match judged {
        None => std::fs::File::open(path).map_err(table::Error::from),
        Some(reach) if reach.moved() => return reply(Reply::Refused { name, message: MOVED.into() }),
        Some(reach) => reach.opened().ok_or_else(|| table::Error("the file couldn't be read".into())),
    };
    let opened = match (file, Format::from_path(path)) {
        (Ok(file), Some(Format::Ndjson))
            if *json == Json::Guess && !(table::looks_like_records(&file).unwrap_or(false) || table::holds_one_list(&file, &stop)) =>
        {
            return reply(Reply::AsText { name });
        }
        (Ok(file), Some(Format::Ndjson)) => match Table::open_json(file, if let Json::Key(key) = json { Some(key) } else { None }, &stop) {
            Ok(table) => Ok(table),
            Err(unfit) => {
                let keys = unfit.keys.iter().map(|k| shown(k)).collect();
                return reply(Reply::NotTable { name, message: inert(&unfit.message), keys, raw: unfit.keys });
            }
        },
        (Ok(file), Some(format)) => Table::open_file(file, format),
        (Err(e), _) => Err(e),
        (_, None) => Err(table::Error("not a CSV, Parquet, JSON or Arrow file".into())),
    };
    let mut table = match opened {
        Ok(table) => table,
        Err(e) => return reply(Reply::Failed { name, message: inert(&e.0) }),
    };
    table.stop_with(stop.clone());
    let rows = match table.format() {
        Format::Csv(_) | Format::Ndjson => None,
        Format::Parquet | Format::Ipc => table.row_count().ok(),
    };
    let columns = table
        .schema()
        .fields()
        .iter()
        .map(|f| Column { name: shown(f.name()), kind: inert(&f.data_type().to_string()), numeric: f.data_type().is_numeric() })
        .collect();
    let names = table.schema().fields().iter().map(|f| f.name().clone()).collect();
    let format = match table.format() {
        Format::Csv(b'\t') => "TSV",
        Format::Csv(b';') => "CSV (semicolon)",
        Format::Csv(_) => "CSV",
        Format::Parquet => "Parquet",
        Format::Ndjson => "JSON",
        Format::Ipc => "Arrow",
    };
    let inside = table.inside().map(shown);
    reply(Reply::Opened { name: name.clone(), format, columns, rows, limit: table::MAX_CHARS, inside, names });
    answer(&mut Sheet::new(table), &name, rows.is_some(), cancels, asks, reply);
}
```

`answer` takes the asks in turn. Those waiting together are taken
together, and only the last ask for rows and the last for a cell of them
are answered: the page asks again as the user scrolls, and a reply to
where the grid was a moment ago is no use (the page keeps what it is
sent, and asks for what it still lacks). A cell is answered before the
rows.

A `sort` or a `filter` is answered as it is taken, before the rows and
the cell waiting with it, and every reply after `sorted` or `filtered`
is in the new order: the page drops the rows it had when either comes,
and asks again. The page sends one `sort` or `filter` at a time and
waits for its answer, so the row it sends is always a place in the
order the reader has. Once a filter is answered with counts, the rows
are not counted again (below): the `filtered` reply has given the
table's count, and a count then would be the filter's. A `cancel`
never comes through the queue in the browser (`Reader::ask` routes it
to `Cancels`); the queue's arm for it, which does the same, keeps the
match whole and serves tests that send one straight to the queue.
`open-as-text` and `open-key` are main's and never reach the reader;
their arm does nothing.

A CSV, TSV or JSON file's rows are counted once the page has been sent the
first rows it asked for, and only while no ask is waiting: the first
screen comes before the count, which walks the whole file, and the page
shows the count as "counting…" until then. The count is one call that
can't be broken off, so an ask that comes during it waits for it; the
page can't ask far down the file before it knows the count, so what
waits is the rows around the first screen.

```rust
fn answer(
    source: &mut impl Sorts,
    name: &str,
    counted: bool,
    cancels: &Cancels,
    asks: &mpsc::Receiver<GridMessage>,
    reply: &impl Fn(Reply),
) {
    let (mut counted, mut sent_rows, mut sort) = (counted, false, Sort::default());
    loop {
        let first = if counted || !sent_rows {
            asks.recv().ok()
        } else {
            match asks.try_recv() {
                Ok(ask) => Some(ask),
                Err(mpsc::TryRecvError::Empty) => {
                    counted = true;
                    reply(match source.row_count() {
                        Ok(rows) => Reply::Counted { rows },
                        Err(e) => Reply::CountFailed { message: inert(&e.0) },
                    });
                    continue;
                }
                Err(mpsc::TryRecvError::Disconnected) => None,
            }
        };
        let Some(first) = first else { return };
        let (mut rows, mut cell) = (None, None);
        for ask in std::iter::once(first).chain(asks.try_iter()) {
            match ask {
                GridMessage::Rows { .. } => rows = Some(ask),
                GridMessage::Cell { .. } => cell = Some(ask),
                GridMessage::Sort { seq, col, row } => reply(sorted(source, &mut sort, name, seq, col, row)),
                GridMessage::Filter { seq, text, row, choose } => {
                    let done = filtered(source, cancels, name, seq, &text, row, &choose);
                    counted |= matches!(done, Reply::Filtered { total: Some(_), .. });
                    reply(done);
                }
                GridMessage::Cancel { seq } => cancels.cancel(seq),
                GridMessage::Ready {} | GridMessage::Forget { .. } | GridMessage::Restore { .. } | GridMessage::OpenAsText {} | GridMessage::OpenKey { .. } => {}
            }
        }
        if let Some(GridMessage::Cell { seq, row, col }) = cell {
            reply(match source.cell(row, col) {
                Ok(value) => Reply::Cell {
                    seq,
                    row,
                    col,
                    cut: value.as_ref().is_some_and(|c| c.cut),
                    text: value.map(|c| inert(&c.text)),
                    error: None,
                },
                Err(e) => Reply::Cell { seq, row, col, text: None, cut: false, error: Some(inert(&e.0)) },
            });
        }
        if let Some(GridMessage::Rows { seq, from, to, left, right }) = rows {
            reply(Reply::Rows { seq, from, left, lines: fetch(source, from, to, left, right) });
            sent_rows = true;
        }
    }
}
```

`sorted` answers one `sort`: the click's next state of `Sort`, kept only
if the source sorts by it. A `col` the table doesn't have is answered
`sort-refused` at once ("… it has 2 columns, not 8"), before the source
reads anything, and never joins the keys; a `filter` carrying a choice
for such a column is answered `filter-refused` the same way, and its
choices are kept for none (`no_column`). `filtered` answers one `filter`, under its
own cancel (`Cancels::start`); a panic on its path is caught as a
sort's is, and a filter whose cancel is set when it ends, in an error
or done (a cancel that came after its last stop check), is answered
`filter-stopped`. One done is then undone: `Sheet::arrange` keeps what
the new rows and order replaced (`Before`: none held, the held table
whole for a clear, or its keys, rows and order), and `Sorts::settle`
puts that back, or drops it once the filter is answered `filtered`.
The choices the filter brought (`choose`) are recorded as it starts,
and the ones before them kept too (`chosen_before`): a stopped filter
puts those back, so the column it answered is unanswered again; one
that ends otherwise, a failure or a question about another column
included, keeps its answers, so the page isn't asked the same question
twice. So a stopped filter is never reported filtered, the reader's
rows and choices are those it had, and main never saves it as a query.
A cancel that comes after that last look finds the filter answered
`filtered`, and main saves it; the clear the page sends with every
cancel follows it. `Sheet::filter` puts its reader's own
stop back on the table on every path out, a panic in the work included
(caught, put back, and resumed for `filtered` to answer). A sort's
answer carries the unread cells of its key columns (`Sorts::unread`),
counted after the sort.

```rust
pub const PANICKED: &str = "the sort failed unexpectedly";

fn no_column(source: &impl Sorts, name: &str, column: usize) -> Option<String> {
    let n = source.columns();
    (column >= n).then(|| inert(&NotHeld::Failed(table::Error(format!("it has {n} column{}, not {}", if n == 1 { "" } else { "s" }, column + 1))).message(name)))
}

fn sorted(source: &mut impl Sorts, sort: &mut Sort, name: &str, seq: u64, col: usize, row: usize) -> Reply {
    if let Some(message) = no_column(source, name, col) {
        return Reply::SortRefused { seq, message };
    }
    let next = sort.clicked(col);
    let done = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| source.sort(next.keys(), row)));
    let done = done.unwrap_or_else(|_| Err(NotHeld::Failed(table::Error(PANICKED.into()))));
    match done {
        Ok(row) => {
            *sort = next;
            let keys: Vec<Key> = sort.keys().iter().map(|k| Key { column: k.column, descending: k.descending }).collect();
            let columns: Vec<usize> = keys.iter().map(|k| k.column).collect();
            let unread = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| source.unread(&columns))).unwrap_or_default();
            Reply::Sorted { seq, keys, row, unread }
        }
        Err(e) => Reply::SortRefused { seq, message: inert(&e.message(name)) },
    }
}
```

```rust
pub const FILTER_PANICKED: &str = "the filter failed unexpectedly";

fn filtered(source: &mut impl Sorts, cancels: &Cancels, name: &str, seq: u64, text: &str, row: usize, choose: &[Chosen]) -> Reply {
    if let Some(message) = choose.iter().find_map(|c| no_column(source, name, c.column)) {
        return Reply::FilterRefused { seq, message };
    }
    let cancel = cancels.start(seq);
    let done = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| source.filter(text, row, &cancel, choose)));
    cancels.end();
    let done = done.unwrap_or_else(|_| Err(NotFiltered::NotHeld(NotHeld::Failed(table::Error(FILTER_PANICKED.into())))));
    let stopped = cancel.stopped();
    source.settle(done.is_ok(), stopped);
    match done {
        _ if stopped => Reply::FilterStopped { seq },
        Ok(Filtered { row, rows, total, text, said, unread }) => Reply::Filtered { seq, rows, total, row, text, said, unread },
        Err(NotFiltered::Asked(asked)) => Reply::FilterAsked { seq, asked },
        Err(NotFiltered::Wrong(e)) => Reply::FilterFailed { seq, message: inert(&e.0) },
        Err(NotFiltered::NotHeld(e)) => Reply::FilterRefused { seq, message: inert(&e.message(name)) },
    }
}
```

```rust
#[cfg(feature = "test-hooks")]
pub mod hold {
    use std::sync::{Condvar, Mutex};

    type Held = Box<dyn Fn() + Send>;

    #[derive(Default)]
    pub struct Gate {
        state: Mutex<(Option<Held>, bool)>,
        open: Condvar,
    }

    impl Gate {
        fn state(&self) -> std::sync::MutexGuard<'_, (Option<Held>, bool)> {
            self.state.lock().unwrap_or_else(|e| e.into_inner())
        }

        pub fn arm(&self, on_held: impl Fn() + Send + 'static) {
            self.state().0 = Some(Box::new(on_held));
        }

        pub fn release(&self) {
            let mut state = self.state();
            state.0 = None;
            state.1 = false;
            self.open.notify_all();
        }

        pub(super) fn at_check(&self) {
            let mut state = self.state();
            let Some(on_held) = state.0.take() else { return };
            state.1 = true;
            on_held();
            while state.1 {
                state = self.open.wait(state).unwrap_or_else(|e| e.into_inner());
            }
        }
    }
}
```
