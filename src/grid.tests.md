# Grid: tests

The tests of the grid's plain Rust (`grid.md`). They are the body of the
`tests` module inside `grid`, so `super::*` is the module. Paging is
tested against `Fake`, a source that reads short and fails rows on
purpose, and against real files the tests write, each into a folder of
its own under the system's temporary folder.

```rust
use super::*;
use std::sync::mpsc::Receiver;
```

## Fixtures

A test's folder is removed when the test ends, passed or failed.

```rust
struct Folder(PathBuf);

impl Folder {
    fn new(tag: &str) -> Folder {
        let dir = std::env::temp_dir().join(format!("mako-grid-{tag}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        Folder(dir)
    }

    fn write(&self, name: &str, text: &str) -> PathBuf {
        let path = self.0.join(name);
        std::fs::write(&path, text).unwrap();
        path
    }
}

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}
```

`Fake` holds its rows, each its cells or the error a read of it gives,
and reads at most `per_read` rows at once; a read whose rows include one
in error fails whole, with that row's error, as the reader fails a block.
`cut` names the cells its `cell` says were cut. It records every read.
It sorts by putting its rows in order by their text, stably, from the
file's order (`ids`, each row's place in the file), or refuses with
`refuse` when that is set. It filters by keeping every row, except that
the text `wrong` is wrong (its message holds a right-to-left override,
to see that the reply's is inert), and refuses as it sorts.

```rust
struct Fake {
    rows: Vec<Result<Vec<String>, String>>,
    per_read: usize,
    cut: Vec<(usize, usize)>,
    reads: Vec<(usize, usize)>,
    counted: bool,
    ids: Vec<usize>,
    refuse: Option<NotHeld>,
    panic: bool,
}

impl Fake {
    fn new(rows: usize, per_read: usize) -> Fake {
        let ids = (0..rows).collect();
        let rows = (0..rows).map(|r| Ok(vec![format!("a{r}"), format!("b{r}"), format!("c{r}")])).collect();
        Fake { rows, per_read, cut: Vec::new(), reads: Vec::new(), counted: false, ids, refuse: None, panic: false }
    }
}

impl Source for Fake {
    fn row_count(&mut self) -> table::Result<usize> {
        self.counted = true;
        Ok(self.rows.len())
    }

    fn rows(&mut self, a: usize, b: usize) -> table::Result<Vec<Vec<String>>> {
        self.reads.push((a, b));
        let end = b.min(a + self.per_read).min(self.rows.len());
        let mut out = Vec::new();
        for row in self.rows.get(a..end).unwrap_or_default() {
            match row {
                Ok(cells) => out.push(cells.clone()),
                Err(e) => return Err(table::Error(e.clone())),
            }
        }
        Ok(out)
    }

    fn cell(&mut self, row: usize, col: usize) -> table::Result<Option<Cell>> {
        match self.rows.get(row) {
            Some(Ok(cells)) => Ok(cells.get(col).map(|t| Cell { text: t.clone(), cut: self.cut.contains(&(row, col)) })),
            Some(Err(e)) => Err(table::Error(e.clone())),
            None => Err(table::Error("no row".into())),
        }
    }
}

impl Sorts for Fake {
    fn sort(&mut self, keys: &[SortKey], row: usize) -> Result<usize, NotHeld> {
        assert!(!self.panic, "a sort that fails unexpectedly");
        if let Some(refused) = &self.refuse {
            return Err(refused.clone());
        }
        let at = self.ids.get(row).copied();
        let text = |r: &Result<Vec<String>, String>, col: usize| r.as_ref().ok().and_then(|c| c.get(col).cloned());
        let mut paired: Vec<_> = self.ids.drain(..).zip(self.rows.drain(..)).collect();
        paired.sort_by_key(|(id, _)| *id);
        paired.sort_by(|(_, x), (_, y)| {
            keys.iter()
                .map(|k| {
                    let order = text(x, k.column).cmp(&text(y, k.column));
                    if k.descending { order.reverse() } else { order }
                })
                .find(|o| o.is_ne())
                .unwrap_or(std::cmp::Ordering::Equal)
        });
        (self.ids, self.rows) = paired.into_iter().unzip();
        Ok(at.and_then(|at| self.ids.iter().position(|&id| id == at)).unwrap_or(0))
    }

    fn settle(&mut self, _done: bool, _stopped: bool) {}

    fn filter(&mut self, text: &str, row: usize, _cancel: &table::Stop, _choose: &[Chosen]) -> Result<Filtered, NotFiltered> {
        assert!(!self.panic, "a filter that fails unexpectedly");
        if let Some(refused) = &self.refuse {
            return Err(NotFiltered::NotHeld(refused.clone()));
        }
        if text == "wrong" {
            return Err(NotFiltered::Wrong(table::Error("\u{202e}wrong".into())));
        }
        Ok(Filtered { row, rows: Some(self.rows.len()), total: Some(self.rows.len()), text: text.into(), said: vec![], unread: vec![] })
    }

    fn unread(&mut self, _columns: &[usize]) -> Vec<Unread> {
        Vec::new()
    }

    fn columns(&self) -> usize {
        self.rows.iter().filter_map(|r| r.as_ref().ok().map(Vec::len)).max().unwrap_or(3)
    }
}

fn filtered_reply(seq: u64, rows: Option<usize>, total: Option<usize>, row: usize) -> Reply {
    Reply::Filtered { seq, rows, total, row, text: String::new(), said: vec![], unread: vec![] }
}

fn plain(reply: Reply) -> Reply {
    match reply {
        Reply::Filtered { seq, rows, total, row, .. } => filtered_reply(seq, rows, total, row),
        other => other,
    }
}

fn texts(lines: &[Line]) -> Vec<Vec<String>> {
    lines.iter().map(|l| l.cells.clone()).collect()
}
```

## Which addresses

```rust
#[test]
fn a_local_table_file_address_opens_in_the_grid() {
    for name in ["a.csv", "a.tsv", "a.TSV", "a.parquet", "a.pq", "a.json", "a.ndjson", "a.jsonl", "a.arrow", "a.ipc", "a.feather", "A.CSV"] {
        let address = format!("file:///tmp/{name}");
        assert_eq!(table_path(&address), Some(PathBuf::from(format!("/tmp/{name}"))), "{address}");
    }
    assert_eq!(table_path("file:///tmp/my%20data.csv?x=1#y"), Some(PathBuf::from("/tmp/my data.csv")));
    assert!(is_table("file://localhost/tmp/a.csv"));
}

#[test]
fn csv_parquet_and_arrow_open_by_themselves_and_json_only_when_asked() {
    for name in ["a.csv", "a.tsv", "a.TSV", "a.parquet", "a.pq", "a.arrow", "a.ipc", "a.feather", "A.CSV", "a.PARQUET"] {
        let address = format!("file:///tmp/{name}");
        assert!(is_table(&address) && !is_json(&address), "{address}");
    }
    for name in ["a.json", "a.ndjson", "a.jsonl", "A.JSON"] {
        let address = format!("file:///tmp/{name}");
        assert!(!is_table(&address) && is_json(&address), "{address}");
        assert!(table_path(&address).is_some(), "{address}");
    }
    for address in ["https://example.com/a.json", "file:///tmp/a.txt", "file:///tmp/a.md", "file://server/a.json", ""] {
        assert!(!is_json(address), "{address}");
    }
}

#[test]
fn the_table_card_s_extensions_are_the_ones_that_open_by_themselves() {
    for ext in OPENS_BY_ITSELF {
        assert!(opens_by_itself(Path::new(&format!("a.{ext}"))), "{ext}");
    }
    assert_eq!(TABLE_CARD.split_last(), Some((&"json", OPENS_BY_ITSELF)));
    for ext in ["csv", "tsv", "parquet", "pq", "arrow", "ipc", "feather", "json", "ndjson", "jsonl"] {
        let named = Path::new(&format!("a.{ext}")).to_path_buf();
        assert_eq!(opens_by_itself(&named), OPENS_BY_ITSELF.contains(&ext), "{ext}");
    }
}

#[test]
fn the_anchoring_script_names_the_same_viewer_files() {
    let script = include_str!("../assets/content/anchoring.js");
    let mark = "const viewerFile = /\\.(";
    let at = script.find(mark).expect("viewerFile");
    let rest = &script[at + mark.len()..];
    let end = rest.find(")$/i").expect("the end of viewerFile");
    let got: Vec<&str> = rest[..end].split('|').collect();
    let want: Vec<&str> = std::iter::once("md").chain(OPENS_BY_ITSELF.iter().copied()).collect();
    assert_eq!(got, want);
}

#[test]
fn nothing_else_opens_in_the_grid() {
    for address in [
        "https://example.com/a.csv",
        "http://localhost/a.parquet",
        "file:///tmp/a.txt",
        "file:///tmp/a.md",
        "file:///tmp/csv",
        "file:///tmp/",
        "file://server/share/a.csv",
        "data:text/csv,a,b",
        "a.csv",
        "",
    ] {
        assert!(!is_table(address), "{address}");
    }
}
```

## The page's messages

```rust
#[test]
fn the_grid_s_messages_parse() {
    assert_eq!(parse_grid(r#"{"type":"ready"}"#), Some(GridMessage::Ready {}));
    assert_eq!(
        parse_grid(r#"{"type":"rows","seq":7,"from":100,"to":300,"left":0,"right":100}"#),
        Some(GridMessage::Rows { seq: 7, from: 100, to: 300, left: 0, right: 100 })
    );
    assert_eq!(
        parse_grid(r#"{"type":"cell","seq":8,"row":999999,"col":3}"#),
        Some(GridMessage::Cell { seq: 8, row: 999_999, col: 3 })
    );
    assert_eq!(parse_grid(r#"{"type":"sort","seq":9,"col":2,"row":40}"#), Some(GridMessage::Sort { seq: 9, col: 2, row: 40 }));
    assert_eq!(parse_grid(r#"{"type":"open-as-text"}"#), Some(GridMessage::OpenAsText {}));
    assert_eq!(parse_grid(r#"{"type":"open-key","index":1}"#), Some(GridMessage::OpenKey { index: 1 }));
}

#[test]
fn a_message_outside_the_closed_set_is_dropped() {
    for raw in [
        r#"{"type":"open","path":"/etc/passwd"}"#,
        r#"{"type":"cell","seq":1,"row":0,"col":0,"path":"/etc/passwd"}"#,
        r#"{"type":"rows","seq":1,"from":0,"to":10,"left":0}"#,
        r#"{"type":"rows","seq":1,"from":-1,"to":10,"left":0,"right":1}"#,
        r#"{"type":"rows","seq":1,"from":0.5,"to":10,"left":0,"right":1}"#,
        r#"{"type":"cell","seq":-1,"row":0,"col":0}"#,
        r#"{"type":"cell","seq":1,"row":"0","col":0}"#,
        r#"["cell",1,0,0]"#,
        r#"{"type":"Ready"}"#,
        r#"{"type":"open-key","key":"data"}"#,
        r#"{"type":"open-key","index":0,"key":"data"}"#,
        r#"{"type":"open-as-text","path":"/etc/passwd"}"#,
        "not json",
    ] {
        assert_eq!(parse_grid(raw), None, "{raw}");
    }
}

#[test]
fn an_ask_for_rows_asks_for_something_and_not_too_much() {
    let rows = |from: usize, to: usize, left: usize, right: usize| {
        parse_grid(&format!(r#"{{"type":"rows","seq":1,"from":{from},"to":{to},"left":{left},"right":{right}}}"#))
    };
    assert!(rows(0, 1, 0, 1).is_some());
    assert!(rows(5, 5 + MAX_ASK_ROWS, 9, 9 + MAX_ASK_COLUMNS).is_some());
    assert!(rows(5, 5, 0, 1).is_none());
    assert!(rows(6, 5, 0, 1).is_none());
    assert!(rows(0, 1, 3, 3).is_none());
    assert!(rows(0, 1, 4, 3).is_none());
    assert!(rows(5, 6 + MAX_ASK_ROWS, 0, 1).is_none());
    assert!(rows(0, 1, 9, 10 + MAX_ASK_COLUMNS).is_none());
}

#[test]
fn an_oversized_message_is_dropped_before_it_is_parsed() {
    let padded = format!(r#"{{"type":"ready"{}}}"#, " ".repeat(crate::ui::MAX_MESSAGE_BYTES));
    assert_eq!(parse_grid(&padded), None);
}
```

## The text shown

```rust
#[test]
fn control_characters_show_as_their_symbols() {
    assert_eq!(inert("a\u{7}b\u{1b}[31mc"), "a␇b␛[31mc");
    assert_eq!(inert("line\r\nnext\tcell\0"), "line␍␊next␉cell␀");
    assert_eq!(inert("\u{7f}"), "␡");
    assert_eq!(inert("\u{85}\u{9b}"), "⟨U+0085⟩⟨U+009B⟩");
}

#[test]
fn bidirectional_controls_show_as_their_code_points() {
    assert_eq!(inert("abc\u{202e}fed"), "abc⟨U+202E⟩fed");
    for (c, shown) in [
        ('\u{200e}', "⟨U+200E⟩"),
        ('\u{200f}', "⟨U+200F⟩"),
        ('\u{061c}', "⟨U+061C⟩"),
        ('\u{202a}', "⟨U+202A⟩"),
        ('\u{2066}', "⟨U+2066⟩"),
        ('\u{2069}', "⟨U+2069⟩"),
        ('\u{2028}', "⟨U+2028⟩"),
        ('\u{2029}', "⟨U+2029⟩"),
    ] {
        assert_eq!(inert(&c.to_string()), shown);
    }
}

#[test]
fn other_text_is_unchanged() {
    let text = "<b>bold</b> & \"q\" café 👩\u{200d}💻 שלום 123";
    assert_eq!(inert(text), text);
}

#[test]
fn a_grid_cell_is_cut_for_display_at_grid_chars() {
    let exactly = "x".repeat(GRID_CHARS);
    assert_eq!(shown(&exactly), exactly);
    let longer = "é".repeat(GRID_CHARS + 1);
    assert_eq!(shown(&longer), format!("{}…", "é".repeat(GRID_CHARS)));
    assert_eq!(shown("a\u{202e}b"), "a⟨U+202E⟩b");
}
```

## Paging

```rust
#[test]
fn a_short_read_is_asked_again_from_where_it_stopped() {
    let mut fake = Fake::new(100, 3);
    let lines = fetch(&mut fake, 10, 20, 0, 3);
    assert_eq!(lines.len(), 10);
    assert_eq!(lines[0].cells, ["a10", "b10", "c10"]);
    assert_eq!(lines[9].cells, ["a19", "b19", "c19"]);
    assert_eq!(fake.reads, [(10, 20), (13, 20), (16, 20), (19, 20)]);
}

#[test]
fn a_fetch_past_the_end_returns_the_rows_there_are() {
    let mut fake = Fake::new(5, 100);
    assert_eq!(texts(&fetch(&mut fake, 3, 10, 0, 1)), [["a3"], ["a4"]]);
    assert!(fetch(&mut fake, 5, 10, 0, 1).is_empty());
    assert!(fetch(&mut fake, 7, 10, 0, 1).is_empty());
}

#[test]
fn only_the_columns_asked_for_are_sent() {
    let mut fake = Fake::new(3, 100);
    assert_eq!(texts(&fetch(&mut fake, 0, 2, 1, 3)), [["b0", "c0"], ["b1", "c1"]]);
    assert_eq!(texts(&fetch(&mut fake, 0, 1, 2, 50)), [["c0"]]);
    assert_eq!(texts(&fetch(&mut fake, 0, 1, 7, 9)), [Vec::<String>::new()]);
}

#[test]
fn a_row_in_error_is_one_error_line_and_the_others_are_kept() {
    let mut fake = Fake::new(6, 100);
    fake.rows[2] = Err("row 2 is too long to show".into());
    let lines = fetch(&mut fake, 0, 6, 0, 1);
    assert_eq!(lines.len(), 6);
    assert_eq!(lines[2], Line { error: Some("row 2 is too long to show".into()), cells: vec![], cut: vec![] });
    for (i, line) in lines.iter().enumerate().filter(|(i, _)| *i != 2) {
        assert_eq!(line.cells, [format!("a{i}")]);
        assert_eq!(line.error, None);
    }
}

#[test]
fn a_last_row_in_error_ends_the_fetch_cleanly() {
    let mut fake = Fake::new(3, 100);
    fake.rows[2] = Err("bad".into());
    let lines = fetch(&mut fake, 1, 3, 0, 1);
    assert_eq!(lines.len(), 2);
    assert_eq!(lines[1].error.as_deref(), Some("bad"));
}

#[test]
fn an_error_s_text_is_inert() {
    let mut fake = Fake::new(1, 100);
    fake.rows[0] = Err("bad \u{202e}line\n".into());
    assert_eq!(fetch(&mut fake, 0, 1, 0, 1)[0].error.as_deref(), Some("bad ⟨U+202E⟩line␊"));
}

#[test]
fn a_cut_cell_is_said_to_be_cut_and_a_file_s_own_ellipsis_is_not() {
    let mut fake = Fake::new(2, 100);
    fake.rows[0] = Ok(vec!["long…".into(), "own…".into(), "plain".into()]);
    fake.cut = vec![(0, 0)];
    let lines = fetch(&mut fake, 0, 2, 0, 3);
    assert_eq!(lines[0].cut, [0]);
    assert_eq!(lines[0].cells, ["long…", "own…", "plain"]);
    assert!(lines[1].cut.is_empty());
}

#[test]
fn cells_are_sent_inert() {
    let mut fake = Fake::new(1, 100);
    fake.rows[0] = Ok(vec!["\u{7}\u{202e}x".into()]);
    assert_eq!(fetch(&mut fake, 0, 1, 0, 1)[0].cells, ["␇⟨U+202E⟩x"]);
}
```

Through the real reader: a CSV of 30,000 rows, more than one read's
`table::MAX_ROWS`, read whole in one fetch; and a cell longer than the
reader's `MAX_CHARS`, cut and said to be.

```rust
#[test]
fn a_real_file_is_fetched_past_one_read() {
    let folder = Folder::new("fetch");
    let mut text = String::from("n,sq\n");
    for i in 0..30_000 {
        text.push_str(&format!("{i},{}\n", i * i));
    }
    let mut t = Sheet::new(Table::open(&folder.write("big.csv", &text)).unwrap());
    let lines = fetch(&mut t, 5, 25_000, 0, 2);
    assert_eq!(lines.len(), 24_995);
    assert_eq!(lines[0].cells, ["5", "25"]);
    assert_eq!(lines[24_994].cells, ["24999", "624950001"]);
}

#[test]
fn a_real_cut_cell_is_said_to_be_cut() {
    let folder = Folder::new("cut");
    let long = "y".repeat(table::MAX_CHARS + 10);
    let mut t = Sheet::new(Table::open(&folder.write("long.csv", &format!("a,b\n{long},x…\n"))).unwrap());
    let lines = fetch(&mut t, 0, 1, 0, 2);
    assert_eq!(lines[0].cut, [0]);
    assert_eq!(lines[0].cells[0], format!("{}…", "y".repeat(GRID_CHARS)));
    assert_eq!(lines[0].cells[1], "x…");
}
```

## The replies

```rust
#[test]
fn a_reply_is_the_page_s_call_with_json() {
    let reply = Reply::Rows {
        seq: 3,
        from: 10,
        left: 1,
        lines: vec![
            Line { error: None, cells: vec!["</script>\"'".into()], cut: vec![1] },
            Line { error: Some("bad".into()), cells: vec![], cut: vec![] },
        ],
    };
    assert_eq!(
        reply.script(),
        r#"window.mako && window.mako.take({"type":"rows","seq":3,"from":10,"left":1,"lines":[{"cells":["</script>\"'"],"cut":[1]},{"error":"bad","cells":[],"cut":[]}]});"#
    );
    assert_eq!(Reply::Counted { rows: 5 }.script(), r#"window.mako && window.mako.take({"type":"counted","rows":5});"#);
}
```

## The reader

The reader's thread, given a real file: it says the file opened, with
its columns; answers the first ask for rows; and only then counts a CSV's
rows; and answers a cell, whole and inert. A `.tsv` opens as `TSV` and a
`.csv` read with semicolons as `CSV (semicolon)`, for the status line.

```rust
fn reader(path: PathBuf) -> (Reader, Receiver<Reply>) {
    let (to, from) = mpsc::channel();
    (Reader::open(path, None, Json::Table, move |r| drop(to.send(r))), from)
}

#[test]
fn the_reader_opens_answers_and_counts_after_the_first_rows() {
    let folder = Folder::new("reader");
    let path = folder.write("t.csv", "id,name\n1,ann\n2,\"b\u{202e}c\"\n3,\n");
    let (reader, replies) = reader(path);
    let Reply::Opened { name, format, columns, rows, limit, .. } = replies.recv().unwrap() else { panic!("not opened") };
    assert_eq!((name.as_str(), format, rows, limit), ("t.csv", "CSV", None, table::MAX_CHARS));
    assert_eq!(columns[0], Column { name: "id".into(), kind: "Int64".into(), numeric: true });
    assert_eq!(columns[1], Column { name: "name".into(), kind: "Utf8".into(), numeric: false });
    reader.ask(GridMessage::Rows { seq: 1, from: 0, to: 10, left: 0, right: 2 });
    let Reply::Rows { seq: 1, from: 0, left: 0, lines } = replies.recv().unwrap() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["1", "ann"], ["2", "b⟨U+202E⟩c"], ["3", ""]]);
    assert_eq!(replies.recv().unwrap(), Reply::Counted { rows: 3 });
    reader.ask(GridMessage::Cell { seq: 2, row: 1, col: 1 });
    assert_eq!(
        replies.recv().unwrap(),
        Reply::Cell { seq: 2, row: 1, col: 1, text: Some("b⟨U+202E⟩c".into()), cut: false, error: None }
    );
    reader.ask(GridMessage::Cell { seq: 3, row: 2, col: 1 });
    assert_eq!(replies.recv().unwrap(), Reply::Cell { seq: 3, row: 2, col: 1, text: None, cut: false, error: None });
    reader.ask(GridMessage::Cell { seq: 4, row: 9, col: 0 });
    assert!(matches!(replies.recv().unwrap(), Reply::Cell { seq: 4, text: None, error: Some(_), .. }));
}

#[test]
fn a_tab_or_semicolon_file_is_named_for_its_separator() {
    let folder = Folder::new("separators");
    for (name, text, format) in
        [("t.tsv", "n\tm\n1\t2\n", "TSV"), ("t.csv", "n;m\n1;2\n", "CSV (semicolon)"), ("c.csv", "n,m\n1,2\n", "CSV")]
    {
        let (_reader, replies) = reader(folder.write(name, text));
        let Reply::Opened { format: got, columns, .. } = replies.recv().unwrap() else { panic!("{name}: not opened") };
        assert_eq!((got, columns.len()), (format, 2), "{name}");
    }
}

#[test]
fn a_parquet_file_s_count_comes_with_its_columns() {
    use arrow_array::{ArrayRef, Int64Array, RecordBatch};
    let folder = Folder::new("parquet");
    let path = folder.0.join("t.parquet");
    let batch = RecordBatch::try_from_iter([("n", std::sync::Arc::new(Int64Array::from(vec![4, 5, 6])) as ArrayRef)]).unwrap();
    let mut w = parquet::arrow::ArrowWriter::try_new(std::fs::File::create(&path).unwrap(), batch.schema(), None).unwrap();
    w.write(&batch).unwrap();
    w.close().unwrap();
    let (reader, replies) = reader(path);
    let Reply::Opened { format, rows, .. } = replies.recv().unwrap() else { panic!("not opened") };
    assert_eq!((format, rows), ("Parquet", Some(3)));
    reader.ask(GridMessage::Rows { seq: 1, from: 1, to: 3, left: 0, right: 1 });
    let Reply::Rows { lines, .. } = replies.recv().unwrap() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["5"], ["6"]]);
}

#[test]
fn a_bad_file_is_a_failure_and_no_panic() {
    let folder = Folder::new("bad");
    for (name, bytes) in [
        ("bin.csv", &b"PAR1\0\0\0binary"[..]),
        ("bad.parquet", &b"not parquet at all"[..]),
        ("bad.arrow", &b"ARROW1"[..]),
    ] {
        let path = folder.0.join(name);
        std::fs::write(&path, bytes).unwrap();
        let (_reader, replies) = reader(path);
        match replies.recv().unwrap() {
            Reply::Failed { name: n, message } => assert!(n == name && !message.is_empty(), "{name}: {message}"),
            other => panic!("{name}: {other:?}"),
        }
    }
    let (_reader, replies) = reader(folder.0.join("missing.csv"));
    assert!(matches!(replies.recv().unwrap(), Reply::Failed { .. }));
}
```

A JSON file whose top level is an array of objects opens as any table.
One that can't be a table is `not-table`, not `failed`: what the file is
(`table::Unfit`'s message, inert), and the keys that can open, shown
inert for the page and kept raw for main (`raw`, never sent: the page
answers with a key's place in the list). The reader opened with one of
those keys opens its array. An object with one such key opens it by
itself, its key sent inert as `inside`.

```rust
#[test]
fn a_json_array_opens_and_json_that_isnt_a_table_says_so_with_its_keys() {
    let folder = Folder::new("json");
    let path = folder.write("data.json", "[\n  {\"id\": 1, \"name\": \"Ben B.\"},\n  {\"id\": 2, \"team\": \"Build\"}\n]\n");
    let (open, replies) = reader(path);
    let Reply::Opened { format, columns, rows, .. } = replies.recv().unwrap() else { panic!("not opened") };
    assert_eq!((format, rows), ("JSON", None));
    assert_eq!(columns.iter().map(|c| c.name.as_str()).collect::<Vec<_>>(), ["id", "name", "team"]);
    open.ask(GridMessage::Rows { seq: 1, from: 0, to: 10, left: 0, right: 3 });
    let Reply::Rows { lines, .. } = replies.recv().unwrap() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["1", "Ben B.", ""], ["2", "", "Build"]]);
    let key = "da\u{202e}ta";
    let path = folder.write("api.json", &format!("{{\n \"{key}\": [{{\"id\": 7}}],\n \"more\": [{{\"id\": 8}}]\n}}\n"));
    let (_reader, replies) = reader(path.clone());
    let reply = replies.recv().unwrap();
    let Reply::NotTable { name, message, keys, raw } = reply.clone() else { panic!("{reply:?}") };
    assert_eq!((name.as_str(), keys, raw), ("api.json", vec!["da⟨U+202E⟩ta".to_string(), "more".to_string()], vec![key.to_string(), "more".to_string()]));
    assert!(message.starts_with("It holds one JSON object, not rows of data.") && message.contains("⟨U+202E⟩"), "{message}");
    assert!(!reply.script().contains('\u{202e}') && !reply.script().contains("raw"), "{}", reply.script());
    let (to, from) = mpsc::channel();
    let keyed = Reader::open(path, None, Json::Key(key.to_string()), move |r| drop(to.send(r)));
    assert!(matches!(from.recv().unwrap(), Reply::Opened { .. }));
    keyed.ask(GridMessage::Rows { seq: 1, from: 0, to: 10, left: 0, right: 1 });
    let Reply::Rows { lines, .. } = from.recv().unwrap() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["7"]]);
    let inside = folder.write("inside.json", &format!("{{\n \"{key}\": [{{\"id\": 9}}]\n}}\n"));
    let (_reader, replies) = reader(inside);
    let reply = replies.recv().unwrap();
    let Reply::Opened { inside, .. } = reply.clone() else { panic!("{reply:?}") };
    assert_eq!(inside.as_deref(), Some("da⟨U+202E⟩ta"));
    assert!(!reply.script().contains('\u{202e}') && reply.script().contains(r#""inside":"da⟨U+202E⟩ta""#), "{}", reply.script());
    let (_reader, replies) = reader(folder.write("numbers.json", "[1, 2, 3]"));
    let Reply::NotTable { keys, .. } = replies.recv().unwrap() else { panic!("not not-table") };
    assert!(keys.is_empty());
}
```

A reader asked to guess (`Json::Guess`) opens a list of records, and one
whose later item breaks says so as any asked-for table does; an object
whose one key holds a list of objects, on one line or over many, opens
that list, named as `inside`; any other JSON (newline-delimited, even
when each line holds such a key; an object with two such keys; a plain
object; a list of numbers) answers `as-text`, its first reply, and reads
no rows. Asked for a table
(`Json::Table`), newline-delimited JSON opens.

```rust
#[test]
fn a_guessed_json_file_opens_only_if_it_is_a_list_of_records() {
    let folder = Folder::new("guess");
    let guessed = |name: &str, body: &str| {
        let (to, from) = mpsc::channel();
        let _reader = Reader::open(folder.write(name, body), None, Json::Guess, move |r| drop(to.send(r)));
        from.recv().unwrap()
    };
    assert!(matches!(guessed("rows.json", "[\n {\"a\": 1}\n]"), Reply::Opened { .. }));
    assert!(matches!(guessed("bad.json", "[{\"a\": 1},\n 5]"), Reply::NotTable { .. }), "a list that breaks later says so");
    for body in ["{\"data\": [{\"a\": 1}, {\"a\": 2}]}\n", "\u{FEFF}{\n  \"count\": 2,\n  \"data\": [\n    {\"a\": 1},\n    {\"a\": 2}\n  ]\n}\n"] {
        let reply = guessed("wrapped.json", body);
        let Reply::Opened { inside, .. } = reply else { panic!("{body:?}: {reply:?}") };
        assert_eq!(inside.as_deref(), Some("data"), "{body:?}");
    }
    for (name, body) in [
        ("lines.json", "{\"a\": 1}\n{\"a\": 2}\n"),
        ("listed.json", "{\"data\": [{\"a\": 1}]}\n{\"data\": [{\"a\": 2}]}\n"),
        ("two.json", "{\"a\": [{\"x\": 1}], \"b\": [{\"y\": 2}]}"),
        ("plain.json", "{\n \"a\": 1\n}"),
        ("n.json", "[1]"),
    ] {
        let reply = guessed(name, body);
        assert_eq!(reply, Reply::AsText { name: name.to_string() }, "{name}");
        assert!(reply.script().contains(r#""type":"as-text""#));
    }
    let (to, from) = mpsc::channel();
    let _reader = Reader::open(folder.write("lines.json", "{\"a\": 1}\n"), None, Json::Table, move |r| drop(to.send(r)));
    assert!(matches!(from.recv().unwrap(), Reply::Opened { .. }), "asked for, newline-delimited JSON opens");
}
```

A column's type is sent inert. A nested column's type names its fields,
which are the file's text; Arrow 60 writes them escaped as Rust does
(`"a\u{202e}b"`), so this holds without `inert` today, and checks the
guarantee against a later Arrow that writes them raw.

```rust
#[test]
fn a_column_s_type_is_sent_inert() {
    let folder = Folder::new("kind");
    let path = folder.write("t.ndjson", concat!(r#"{"o":{"a\u202eb\u0007":1}}"#, "\n"));
    let (_reader, replies) = reader(path);
    let Reply::Opened { columns, .. } = replies.recv().unwrap() else { panic!("not opened") };
    let kind = &columns[0].kind;
    assert!(kind.starts_with("Struct(") && !kind.chars().any(|c| c == '\u{202e}' || c.is_control()), "{kind}");
}
```

A `judged` table (one whose address is the file a page's link resolved
to) is opened while its name is still that file, and refused once its
name leads elsewhere: swapped for a symbolic link out of its folder, it
is answered `refused`, with `MOVED`, and nothing else (the thread ends,
having read nothing of the file it leads to). The same file named by the
user, not `judged`, opens where it leads, as a dotfiles manager's link
does. This fails if a judged table is opened by its name alone.

```rust
#[test]
fn a_judged_table_is_refused_once_its_name_leads_elsewhere() {
    let folder = Folder::new("judged");
    let notes = folder.0.join("notes");
    std::fs::create_dir_all(&notes).unwrap();
    let notes = std::fs::canonicalize(&notes).unwrap();
    let b = notes.join("b.csv");
    std::fs::write(&b, "id\n1\n").unwrap();
    let secret = folder.write("secret.csv", "secret\nx\n");
    let url = url::Url::from_file_path(&b).unwrap().to_string();
    let judged = || Some(Reach::of(&url).unwrap().judged());
    let open = |judged: Option<Reach>| {
        let (to, from) = mpsc::channel();
        (Reader::open(b.clone(), judged, Json::Table, move |r| drop(to.send(r))), from)
    };
    let (_reader, replies) = open(judged());
    let Reply::Opened { columns, .. } = replies.recv().unwrap() else { panic!("not opened while its name is the file") };
    assert_eq!(columns[0].name, "id");
    std::fs::remove_file(&b).unwrap();
    std::os::unix::fs::symlink("../secret.csv", &b).unwrap();
    let (_reader, replies) = open(judged());
    assert_eq!(replies.recv().unwrap(), Reply::Refused { name: "b.csv".into(), message: MOVED.into() });
    assert!(replies.recv().is_err(), "nothing after the refusal");
    let (_reader, replies) = open(None);
    let Reply::Opened { columns, .. } = replies.recv().unwrap() else { panic!("not opened as named") };
    assert_eq!((columns[0].name.as_str(), secret.exists()), ("secret", true));
}
```

`answer` itself, on `Fake`: asks waiting together are answered as one,
the cell first and then the last ask for rows; the count waits for the
first rows; and the thread ends when its channel closes.

```rust
#[test]
fn waiting_asks_are_answered_as_the_last_of_each_and_the_count_comes_after_the_first_rows() {
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    asks.send(GridMessage::Ready {}).unwrap();
    asks.send(GridMessage::Cell { seq: 1, row: 0, col: 0 }).unwrap();
    asks.send(GridMessage::Rows { seq: 2, from: 0, to: 2, left: 0, right: 1 }).unwrap();
    asks.send(GridMessage::Rows { seq: 3, from: 4, to: 6, left: 0, right: 1 }).unwrap();
    asks.send(GridMessage::Cell { seq: 4, row: 5, col: 2 }).unwrap();
    let worker = std::thread::spawn(move || {
        let mut fake = Fake::new(10, 100);
        answer(&mut fake, "t.csv", false, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
        fake
    });
    assert_eq!(replies.recv().unwrap(), Reply::Cell { seq: 4, row: 5, col: 2, text: Some("c5".into()), cut: false, error: None });
    let Reply::Rows { seq: 3, from: 4, lines, .. } = replies.recv().unwrap() else { panic!("not the last rows") };
    assert_eq!(texts(&lines), [["a4"], ["a5"]]);
    assert_eq!(replies.recv().unwrap(), Reply::Counted { rows: 10 });
    asks.send(GridMessage::Cell { seq: 5, row: 1, col: 1 }).unwrap();
    assert!(matches!(replies.recv().unwrap(), Reply::Cell { seq: 5, .. }));
    drop(asks);
    let fake = worker.join().unwrap();
    assert!(fake.counted);
    assert_eq!(fake.reads, [(4, 6)]);
}

#[test]
fn no_count_before_the_first_rows_are_asked_for() {
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    asks.send(GridMessage::Cell { seq: 1, row: 0, col: 0 }).unwrap();
    drop(asks);
    let mut fake = Fake::new(3, 100);
    answer(&mut fake, "t.csv", false, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    assert!(!fake.counted);
    assert!(matches!(replies.try_recv(), Ok(Reply::Cell { seq: 1, .. })));
    assert!(replies.try_recv().is_err());
}
```

## Sorting

A header's click cycles its column ascending, descending, unsorted;
every sorted column is a key, in the order its header was first clicked;
a header keeps its place as it cycles, and a column sorted again after
it was unsorted goes last.

```rust
fn keys(sort: &Sort) -> Vec<(usize, bool)> {
    sort.keys().iter().map(|k| (k.column, k.descending)).collect()
}

#[test]
fn a_header_cycles_ascending_descending_unsorted() {
    let none = Sort::default();
    let up = none.clicked(2);
    assert_eq!(keys(&up), [(2, false)]);
    let down = up.clicked(2);
    assert_eq!(keys(&down), [(2, true)]);
    assert_eq!(down.clicked(2), none);
}

#[test]
fn sorted_headers_apply_in_the_order_they_were_first_clicked() {
    let two = Sort::default().clicked(1).clicked(0);
    assert_eq!(keys(&two), [(1, false), (0, false)]);
    let first_down = two.clicked(1);
    assert_eq!(keys(&first_down), [(1, true), (0, false)], "a header keeps its place as it cycles");
    let first_gone = first_down.clicked(1);
    assert_eq!(keys(&first_gone), [(0, false)]);
    assert_eq!(keys(&first_gone.clicked(1)), [(0, false), (1, false)], "sorted again, it goes last");
    assert_eq!(keys(&Sort::default().clicked(0).clicked(1).clicked(2)), [(0, false), (1, false), (2, false)]);
}
```

`answer` sorts as each click comes: the reply says the keys and where
the selected row's data went, and the rows answered after it are in the
sorted order. A refusal (too large, or can't tell) leaves the order and
the keys as they were, and says why, naming the file: the click after it
is that column's first.

```rust
#[test]
fn a_sort_is_answered_with_its_keys_and_the_selected_row_s_place() {
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    let worker = std::thread::spawn(move || {
        let mut fake = Fake::new(5, 100);
        answer(&mut fake, "t.csv", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    });
    asks.send(GridMessage::Sort { seq: 1, col: 0, row: 1 }).unwrap();
    assert_eq!(replies.recv().unwrap(), Reply::Sorted { seq: 1, keys: vec![Key { column: 0, descending: false }], row: 1, unread: vec![] });
    asks.send(GridMessage::Sort { seq: 2, col: 0, row: 1 }).unwrap();
    assert_eq!(replies.recv().unwrap(), Reply::Sorted { seq: 2, keys: vec![Key { column: 0, descending: true }], row: 3, unread: vec![] });
    asks.send(GridMessage::Rows { seq: 3, from: 0, to: 5, left: 0, right: 1 }).unwrap();
    let Reply::Rows { lines, .. } = replies.recv().unwrap() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["a4"], ["a3"], ["a2"], ["a1"], ["a0"]]);
    asks.send(GridMessage::Sort { seq: 4, col: 0, row: 3 }).unwrap();
    assert_eq!(replies.recv().unwrap(), Reply::Sorted { seq: 4, keys: vec![], row: 1, unread: vec![] }, "unsorted: the file's order");
    drop(asks);
    worker.join().unwrap();
}

#[test]
fn a_refused_sort_leaves_the_order_and_the_keys_as_they_were() {
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    let mut fake = Fake::new(3, 100);
    fake.refuse = Some(NotHeld::TooLarge { estimate: 10, available: 1 });
    asks.send(GridMessage::Sort { seq: 1, col: 1, row: 0 }).unwrap();
    asks.send(GridMessage::Rows { seq: 2, from: 0, to: 3, left: 1, right: 2 }).unwrap();
    drop(asks);
    answer(&mut fake, "t.csv", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    assert_eq!(
        replies.recv().unwrap(),
        Reply::SortRefused { seq: 1, message: "t.csv is too large to sort or filter in the memory available now.".into() }
    );
    let Reply::Rows { lines, .. } = replies.recv().unwrap() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["b0"], ["b1"], ["b2"]]);

    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    fake.refuse = Some(NotHeld::Unknown);
    asks.send(GridMessage::Sort { seq: 3, col: 1, row: 0 }).unwrap();
    let worker = std::thread::spawn(move || {
        answer(&mut fake, "t.parquet", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
        fake
    });
    assert_eq!(
        replies.recv().unwrap(),
        Reply::SortRefused { seq: 3, message: "t.parquet can't be sorted or filtered: Mako can't tell how much memory it would need.".into() }
    );
    drop(asks);
    let mut fake = worker.join().unwrap();
    fake.refuse = None;
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    asks.send(GridMessage::Sort { seq: 4, col: 1, row: 0 }).unwrap();
    drop(asks);
    answer(&mut fake, "t.csv", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    assert_eq!(
        replies.recv().unwrap(),
        Reply::Sorted { seq: 4, keys: vec![Key { column: 1, descending: false }], row: 0, unread: vec![] },
        "the refused clicks changed nothing: this is the column's first"
    );
}
```

The reader, given a real CSV file, reads it whole on its first sort and
pages it in the sorted order: a number column sorts as numbers (9
before 10, 100 after both), empty cells last in either direction, ties
in the file's order; a second header sorts the first's ties; the
selected row's data stays selected; and with every header unsorted, the
rows are the file's again.

```rust
#[test]
fn the_reader_sorts_a_csv_file_and_pages_it_in_that_order() {
    let folder = Folder::new("sort");
    let path = folder.write("t.csv", "n,name\n10,b\n9,a\n,c\n100,a\n9,c\n");
    let (reader, replies) = reader(path);
    assert!(matches!(replies.recv().unwrap(), Reply::Opened { .. }));
    let rows = |seq| {
        reader.ask(GridMessage::Rows { seq, from: 0, to: 10, left: 0, right: 2 });
        loop {
            match replies.recv().unwrap() {
                Reply::Rows { lines, .. } => return texts(&lines),
                Reply::Counted { .. } => continue,
                other => panic!("not rows: {other:?}"),
            }
        }
    };
    assert_eq!(rows(1), [["10", "b"], ["9", "a"], ["", "c"], ["100", "a"], ["9", "c"]]);
    let sort = |seq, col, row| {
        reader.ask(GridMessage::Sort { seq, col, row });
        loop {
            match replies.recv().unwrap() {
                Reply::Sorted { keys, row, .. } => return (keys.iter().map(|k| (k.column, k.descending)).collect::<Vec<_>>(), row),
                Reply::Counted { .. } => continue,
                other => panic!("not sorted: {other:?}"),
            }
        }
    };
    assert_eq!(sort(2, 0, 0), (vec![(0, false)], 2), "the selected row, 10, is third");
    assert_eq!(rows(3), [["9", "a"], ["9", "c"], ["10", "b"], ["100", "a"], ["", "c"]]);
    assert_eq!(sort(4, 1, 2), (vec![(0, false), (1, false)], 2));
    assert_eq!(sort(5, 1, 2), (vec![(0, false), (1, true)], 2));
    assert_eq!(rows(6), [["9", "c"], ["9", "a"], ["10", "b"], ["100", "a"], ["", "c"]]);
    reader.ask(GridMessage::Cell { seq: 7, row: 4, col: 1 });
    assert!(matches!(replies.recv().unwrap(), Reply::Cell { seq: 7, text: Some(t), .. } if t == "c"));
    assert_eq!(sort(8, 0, 0), (vec![(0, true), (1, true)], 2), "9,c stays selected");
    assert_eq!(rows(9), [["100", "a"], ["10", "b"], ["9", "c"], ["9", "a"], ["", "c"]], "descending: empty cells still last");
    assert_eq!(sort(10, 0, 2), (vec![(1, true)], 1), "the first header unsorted: the second alone");
    assert_eq!(sort(11, 1, 1), (vec![], 4), "unsorted: 9,c is the file's last row");
    assert_eq!(rows(12), [["10", "b"], ["9", "a"], ["", "c"], ["100", "a"], ["9", "c"]]);
}
```

A reader stopped before it starts (its page gone at once) sends
nothing, not even that the file opened. In a test-hooks build, one
stopped half way through its whole read's batches (after the estimate's
checks and the one before reserving) sends that the file opened and
nothing after it, and makes no check past the one that stopped it. A
sort that panics is answered as refused, every ask of it, and the reader
goes on to the next. In a test-hooks build, a sort that panics after the
table is held (`Sheet::panic_in_sort`: a fault at the nth sort that gets
as far as holding its table; a sort refused or failed before that isn't
counted) leaves
the rows in the order the earlier sort gave and the keys as they were,
so the next click adds its column to them; this fails if the table is
taken out of the sheet before sorting. The test-hooks tests run only
with `cargo test --features test-hooks`.

```rust
fn big_csv(folder: &Folder, rows: usize) -> PathBuf {
    let mut text = String::from("n,name\n");
    for i in 0..rows {
        text.push_str(&format!("{},name{i}\n", rows - i));
    }
    folder.write("big.csv", &text)
}

#[test]
fn a_stopped_reader_sends_nothing_not_even_that_it_opened() {
    let folder = Folder::new("stopped");
    let path = big_csv(&folder, 1_000);
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    asks.send(GridMessage::Sort { seq: 1, col: 0, row: 0 }).unwrap();
    drop(asks);
    let stop = table::Stop::default();
    stop.stop();
    serve(&path, None, &Json::Table, stop, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    assert_eq!(replies.try_iter().collect::<Vec<_>>(), []);
}

#[cfg(feature = "test-hooks")]
#[test]
fn a_reader_stopped_during_its_batch_read_sends_nothing_after_it() {
    let folder = Folder::new("stopped-mid");
    let path = big_csv(&folder, 200_000);
    let run = |stop: table::Stop| {
        let (asks, taken) = mpsc::channel();
        let (to, replies) = mpsc::channel();
        asks.send(GridMessage::Sort { seq: 1, col: 0, row: 0 }).unwrap();
        drop(asks);
        serve(&path, None, &Json::Table, stop.clone(), &Cancels::default(), &taken, &move |r| drop(to.send(r)));
        (replies.try_iter().map(|r| match r {
            Reply::Opened { .. } => "opened",
            Reply::Sorted { .. } => "sorted",
            Reply::SortRefused { .. } => "refused",
            _ => "other",
        }).collect::<Vec<_>>(), stop.checks())
    };
    let (all, checks) = run(table::Stop::after(usize::MAX));
    assert_eq!(all, ["opened", "sorted"], "control: unstopped, it sorts");
    let estimating = table::Stop::after(usize::MAX);
    let mut t = Table::open(&path).unwrap();
    t.stop_with(estimating.clone());
    t.estimate().unwrap();
    let before_batches = estimating.checks() + 1;
    let batches = 200_000usize.div_ceil(8 * table::STRIDE);
    assert_eq!(checks, before_batches + batches + 4 + batches, "control: the estimate's, one before reserving, one a batch, a sort's four, and one a batch counting the key's unread cells");
    let at = before_batches + batches / 2;
    let (stopped, made) = run(table::Stop::after(at));
    assert_eq!(stopped, ["opened"], "stopped at check {at} of {checks}, in the batches: nothing after it is sent");
    assert_eq!(made, at, "nothing is read past the check that stopped it");
}

#[test]
fn a_sort_that_panics_is_answered_as_refused() {
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    let mut fake = Fake::new(3, 100);
    fake.panic = true;
    asks.send(GridMessage::Sort { seq: 1, col: 0, row: 0 }).unwrap();
    asks.send(GridMessage::Sort { seq: 2, col: 0, row: 0 }).unwrap();
    drop(asks);
    answer(&mut fake, "t.csv", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    let message = format!("t.csv couldn't be sorted or filtered: {PANICKED}.");
    assert_eq!(
        replies.try_iter().collect::<Vec<_>>(),
        [Reply::SortRefused { seq: 1, message: message.clone() }, Reply::SortRefused { seq: 2, message }],
        "every ask is answered, and the reader goes on"
    );
}
```

```rust
#[cfg(feature = "test-hooks")]
#[test]
fn a_sort_that_panics_after_the_table_is_held_leaves_the_order_and_the_keys_as_they_were() {
    let folder = Folder::new("panic-held");
    let path = folder.write("t.csv", "n,name\n3,b\n1,c\n2,a\n");
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    let worker = std::thread::spawn(move || {
        let mut sheet = Sheet::new(Table::open(&path).unwrap());
        sheet.panic_in_sort(2);
        answer(&mut sheet, "t.csv", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    });
    let key = |column| Key { column, descending: false };
    asks.send(GridMessage::Sort { seq: 1, col: 0, row: 0 }).unwrap();
    assert_eq!(replies.recv().unwrap(), Reply::Sorted { seq: 1, keys: vec![key(0)], row: 2, unread: vec![] });
    asks.send(GridMessage::Sort { seq: 2, col: 1, row: 0 }).unwrap();
    assert_eq!(
        replies.recv().unwrap(),
        Reply::SortRefused { seq: 2, message: format!("t.csv couldn't be sorted or filtered: {PANICKED}.") }
    );
    asks.send(GridMessage::Rows { seq: 3, from: 0, to: 3, left: 0, right: 2 }).unwrap();
    let Reply::Rows { lines, .. } = replies.recv().unwrap() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["1", "c"], ["2", "a"], ["3", "b"]], "still in the first sort's order, as the page's marks say");
    asks.send(GridMessage::Sort { seq: 4, col: 1, row: 0 }).unwrap();
    assert_eq!(replies.recv().unwrap(), Reply::Sorted { seq: 4, keys: vec![key(0), key(1)], row: 0, unread: vec![] }, "the keys too are as they were");
    drop(asks);
    worker.join().unwrap();
}
```

The reader, given a real CSV file, filters it from the bar's text and
answers with N of M and the selected row's place: numbers compared as
numbers, the file's order kept; a sort then orders only the rows kept, a
new filter keeps the sort, and clearing the filter keeps it too. A
wrong filter (no such column, a value its column can't read) is
answered as failed and changes nothing. No count the reader sends is a
filter's. Then, through `answer` and `Fake`: a failure's message is
inert and the reader goes on; a refusal for memory names the file; a
panic is answered as refused, every ask of it. A sort by a column the
table doesn't have, or a filter carrying a choice for one, is refused
before anything is read (the table's stop set shows it: a read would be
answered stopped), and the choice isn't kept; a column it has still
sorts, and a choice for one is kept. A `Sheet` checks a
filter's text before reading the table whole, and clearing a filter
none was set on reads nothing and counts nothing (no counts in its
answer).

```rust
#[test]
fn a_filter_is_answered_with_n_of_m_and_composes_with_the_sort() {
    let folder = Folder::new("filter");
    let path = folder.write("t.csv", "n,name\n10,b\n9,a\n,c\n100,a\n9,c\n");
    let (reader, replies) = reader(path);
    assert!(matches!(replies.recv().unwrap(), Reply::Opened { .. }));
    let next = || loop {
        match replies.recv().unwrap() {
            Reply::Counted { rows } => assert_eq!(rows, 5, "a count is the file's, never a filter's"),
            other => return other,
        }
    };
    let rows = |seq| {
        reader.ask(GridMessage::Rows { seq, from: 0, to: 10, left: 0, right: 2 });
        let Reply::Rows { lines, .. } = next() else { panic!("not rows") };
        texts(&lines)
    };
    let filter = |seq, text: &str, row| {
        reader.ask(GridMessage::Filter { seq, text: text.into(), row, choose: vec![] });
        plain(next())
    };
    let sort = |seq, col, row| {
        reader.ask(GridMessage::Sort { seq, col, row });
        let Reply::Sorted { row, .. } = next() else { panic!("not sorted") };
        row
    };
    assert_eq!(rows(1).len(), 5);
    assert_eq!(filter(2, "n >= 9", 3), filtered_reply(2, Some(4), Some(5), 2), "100's row, fourth, is third of four");
    assert_eq!(rows(3), [["10", "b"], ["9", "a"], ["100", "a"], ["9", "c"]], "as numbers, in the file's order");
    assert_eq!(sort(4, 0, 2), 3, "sorted within the filter: 100 last");
    assert_eq!(rows(5), [["9", "a"], ["9", "c"], ["10", "b"], ["100", "a"]]);
    assert_eq!(filter(6, "name = 'a'", 3), filtered_reply(6, Some(2), Some(5), 1), "a new filter keeps the sort");
    assert_eq!(rows(7), [["9", "a"], ["100", "a"]]);
    assert_eq!(
        filter(8, "nope = 1", 0),
        Reply::FilterFailed { seq: 8, message: "there is no column named nope".into() },
        "an error changes nothing"
    );
    assert_eq!(
        filter(9, "n < 'ten'", 0),
        Reply::FilterFailed { seq: 9, message: "ten can't be compared with n, a column of Int64".into() }
    );
    assert_eq!(rows(10), [["9", "a"], ["100", "a"]]);
    assert_eq!(filter(11, "", 1), filtered_reply(11, Some(5), Some(5), 3), "cleared: still sorted, 100 fourth");
    assert_eq!(rows(12), [["9", "a"], ["9", "c"], ["10", "b"], ["100", "a"], ["", "c"]]);
    assert_eq!(filter(13, "n < 0", 0), filtered_reply(13, Some(0), Some(5), 0));
    assert_eq!(rows(14), Vec::<Vec<String>>::new());
    assert_eq!(sort(15, 0, 0), 0, "descending, still filtered");
    assert_eq!(sort(16, 0, 0), 0, "unsorted, still filtered");
    assert_eq!(filter(17, "n IS NULL OR n > 50", 0), filtered_reply(17, Some(2), Some(5), 0));
    assert_eq!(rows(18), [["", "c"], ["100", "a"]], "the file's order");
    assert_eq!(filter(19, "  ", 1), filtered_reply(19, Some(5), Some(5), 3), "unfiltered and unsorted: 100 is the file's fourth");
    assert_eq!(rows(20), [["10", "b"], ["9", "a"], ["", "c"], ["100", "a"], ["9", "c"]]);
}

#[test]
fn a_sort_or_a_choice_for_a_column_the_table_lacks_is_refused_before_anything_is_read() {
    let folder = Folder::new("no-column");
    let path = folder.write("t.csv", "n,name\n3,b\n1,c\n2,a\n");
    let mut stopped = Table::open(&path).unwrap();
    let stop = table::Stop::default();
    stop.stop();
    stopped.stop_with(stop);
    let mut sheet = Sheet::new(stopped);
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    let chosen = |column| vec![Chosen { column, choice: Chose::Numbers }];
    asks.send(GridMessage::Sort { seq: 1, col: 2, row: 0 }).unwrap();
    asks.send(GridMessage::Filter { seq: 2, text: "n > 1".into(), row: 0, choose: chosen(7) }).unwrap();
    drop(asks);
    answer(&mut sheet, "t.csv", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    assert_eq!(
        replies.try_iter().collect::<Vec<_>>(),
        [
            Reply::SortRefused { seq: 1, message: "t.csv couldn't be sorted or filtered: it has 2 columns, not 3.".into() },
            Reply::FilterRefused { seq: 2, message: "t.csv couldn't be sorted or filtered: it has 2 columns, not 8.".into() },
        ],
        "refused before any read: the table's stop is set, so a read would have been answered stopped"
    );
    assert!(sheet.choices.is_empty(), "the bogus choice isn't kept");
    let mut sheet = Sheet::new(Table::open(&path).unwrap());
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    asks.send(GridMessage::Sort { seq: 3, col: 1, row: 0 }).unwrap();
    asks.send(GridMessage::Filter { seq: 4, text: "n > 1".into(), row: 0, choose: chosen(0) }).unwrap();
    drop(asks);
    answer(&mut sheet, "t.csv", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    let replies: Vec<Reply> = replies.try_iter().collect();
    assert!(
        matches!(&replies[..], [Reply::Sorted { seq: 3, keys, .. }, Reply::Filtered { seq: 4, rows: Some(2), .. }] if keys == &[Key { column: 1, descending: false }]),
        "control: a column the table has sorts, the refused one never joined the keys, and a choice for one is taken: {replies:?}"
    );
    assert_eq!(sheet.choices.get(&0), Some(&table::Choice::Numbers));
}

#[test]
fn a_filter_refused_or_failing_is_answered_and_the_reader_goes_on() {
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    let mut fake = Fake::new(3, 100);
    asks.send(GridMessage::Filter { seq: 1, text: "wrong".into(), row: 0, choose: vec![] }).unwrap();
    asks.send(GridMessage::Filter { seq: 2, text: "right".into(), row: 2, choose: vec![] }).unwrap();
    drop(asks);
    answer(&mut fake, "t.csv", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    assert_eq!(
        replies.try_iter().map(plain).collect::<Vec<_>>(),
        [
            Reply::FilterFailed { seq: 1, message: "⟨U+202E⟩wrong".into() },
            filtered_reply(2, Some(3), Some(3), 2),
        ],
        "a failure's message is inert"
    );
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    fake.refuse = Some(NotHeld::TooLarge { estimate: 10, available: 1 });
    asks.send(GridMessage::Filter { seq: 3, text: "n = 1".into(), row: 0, choose: vec![] }).unwrap();
    drop(asks);
    answer(&mut fake, "big.csv", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    assert_eq!(
        replies.try_iter().collect::<Vec<_>>(),
        [Reply::FilterRefused { seq: 3, message: "big.csv is too large to sort or filter in the memory available now.".into() }]
    );
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    fake.refuse = None;
    fake.panic = true;
    asks.send(GridMessage::Filter { seq: 4, text: "n = 1".into(), row: 0, choose: vec![] }).unwrap();
    asks.send(GridMessage::Filter { seq: 5, text: "n = 1".into(), row: 0, choose: vec![] }).unwrap();
    drop(asks);
    answer(&mut fake, "t.csv", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    let message = format!("t.csv couldn't be sorted or filtered: {FILTER_PANICKED}.");
    assert_eq!(
        replies.try_iter().collect::<Vec<_>>(),
        [Reply::FilterRefused { seq: 4, message: message.clone() }, Reply::FilterRefused { seq: 5, message }]
    );
}

#[test]
fn a_sheet_s_filter_is_checked_before_the_table_is_read() {
    let folder = Folder::new("filter-refused");
    let path = folder.write("t.csv", "n,name\n10,b\n9,a\n");
    let mut sheet = Sheet::new(Table::open(&path).unwrap());
    assert_eq!(
        sheet.filter("n = 1 AND", 0, &table::Stop::default(), &[]),
        Err(NotFiltered::Wrong(table::Error("Expected: an expression, found: the end".into()))),
        "a filter that doesn't parse is an error before the table is read"
    );
    let counts = |f: Result<Filtered, NotFiltered>| f.map(|f| (f.row, f.rows, f.total));
    assert_eq!(counts(sheet.filter("", 1, &table::Stop::default(), &[])), Ok((1, None, None)), "no filter to clear: no count is made");
    assert_eq!(counts(sheet.filter("n > 9", 0, &table::Stop::default(), &[])), Ok((0, Some(1), Some(2))));
    assert_eq!(sheet.rows(0, 5).unwrap(), [["10", "b"]]);
}
```

In a test-hooks build, a filter that panics after the table is held
leaves the rows the earlier filter kept, in the sort's order, and the
next filter works from them.

```rust
#[cfg(feature = "test-hooks")]
#[test]
fn a_filter_that_panics_after_the_table_is_held_leaves_the_rows_and_the_sort_as_they_were() {
    let folder = Folder::new("panic-filter");
    let path = folder.write("t.csv", "n,name\n3,b\n1,c\n2,a\n");
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    let worker = std::thread::spawn(move || {
        let mut sheet = Sheet::new(Table::open(&path).unwrap());
        sheet.panic_in_sort(3);
        answer(&mut sheet, "t.csv", true, &Cancels::default(), &taken, &move |r| drop(to.send(r)));
    });
    asks.send(GridMessage::Sort { seq: 1, col: 0, row: 0 }).unwrap();
    assert!(matches!(replies.recv().unwrap(), Reply::Sorted { seq: 1, .. }));
    asks.send(GridMessage::Filter { seq: 2, text: "n > 1".into(), row: 0, choose: vec![] }).unwrap();
    assert_eq!(plain(replies.recv().unwrap()), filtered_reply(2, Some(2), Some(3), 0));
    asks.send(GridMessage::Filter { seq: 3, text: "n > 2".into(), row: 0, choose: vec![] }).unwrap();
    assert_eq!(
        replies.recv().unwrap(),
        Reply::FilterRefused { seq: 3, message: format!("t.csv couldn't be sorted or filtered: {FILTER_PANICKED}.") }
    );
    asks.send(GridMessage::Rows { seq: 4, from: 0, to: 3, left: 0, right: 2 }).unwrap();
    let Reply::Rows { lines, .. } = replies.recv().unwrap() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["2", "a"], ["3", "b"]], "still the earlier filter, sorted");
    asks.send(GridMessage::Filter { seq: 5, text: "".into(), row: 0, choose: vec![] }).unwrap();
    assert_eq!(plain(replies.recv().unwrap()), filtered_reply(5, Some(3), Some(3), 1), "cleared: 2 is second, sorted");
    drop(asks);
    worker.join().unwrap();
}
```

A filter cancelled before it starts (its cancel taken first) is
answered `filter-stopped`, the sorted rows the earlier filter kept stay
as they were, and the next filter runs.

```rust
#[test]
fn a_cancelled_filter_is_answered_as_stopped_and_changes_nothing() {
    let folder = Folder::new("filter-cancel");
    let path = folder.write("t.csv", "n,name\n3,b\n1,c\n2,a\n");
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    let cancels = std::sync::Arc::new(Cancels::default());
    let shared = cancels.clone();
    let worker = std::thread::spawn(move || {
        let mut sheet = Sheet::new(Table::open(&path).unwrap());
        answer(&mut sheet, "t.csv", true, &shared, &taken, &move |r| drop(to.send(r)));
    });
    asks.send(GridMessage::Sort { seq: 1, col: 0, row: 0 }).unwrap();
    assert!(matches!(replies.recv().unwrap(), Reply::Sorted { seq: 1, .. }));
    asks.send(GridMessage::Filter { seq: 2, text: "n > 1".into(), row: 0, choose: vec![] }).unwrap();
    assert_eq!(plain(replies.recv().unwrap()), filtered_reply(2, Some(2), Some(3), 0));
    cancels.cancel(3);
    asks.send(GridMessage::Filter { seq: 3, text: "n > 2".into(), row: 0, choose: vec![] }).unwrap();
    assert_eq!(replies.recv().unwrap(), Reply::FilterStopped { seq: 3 }, "cancelled before it started");
    asks.send(GridMessage::Rows { seq: 4, from: 0, to: 3, left: 0, right: 2 }).unwrap();
    let Reply::Rows { lines, .. } = replies.recv().unwrap() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["2", "a"], ["3", "b"]], "the earlier filter, sorted, as it was");
    asks.send(GridMessage::Filter { seq: 5, text: "n > 2".into(), row: 0, choose: vec![] }).unwrap();
    assert_eq!(plain(replies.recv().unwrap()), filtered_reply(5, Some(1), Some(3), 0), "a later filter runs");
    drop(asks);
    worker.join().unwrap();
}
```

In a test-hooks build, a sort by an Arrow file's dictionary of floats
holding -0.0 mends the dictionary, and the copy's reservation is in the
sheet's own pool (`use_pool`), not the process's, for as long as the
table is held: unsorted, the table and the reservation go. And a filter
cancelled from another thread while a
stop hook holds it inside its work (after its reservation) is answered
`filter-stopped`; its reservation, in the sheet's own pool, is
released, and the rows the earlier filter kept, sorted, are as they
were.

```rust
#[cfg(feature = "test-hooks")]
#[test]
fn a_mended_dictionary_is_reserved_in_the_sheet_s_pool_while_its_table_is_held() {
    use arrow_array::{ArrayRef, DictionaryArray, Float64Array, Int32Array, RecordBatch};
    static POOL: table::Pool = table::Pool::new();
    let folder = Folder::new("mended-pool");
    let path = folder.0.join("t.arrow");
    let values = std::sync::Arc::new(Float64Array::from(vec![1.0, -0.0, 0.5]));
    let x: ArrayRef = std::sync::Arc::new(DictionaryArray::new(Int32Array::from(vec![0, 1, 2, 1]), values));
    let batch = RecordBatch::try_from_iter([("x", x)]).unwrap();
    let mut w = arrow_ipc::writer::FileWriter::try_new(std::fs::File::create(&path).unwrap(), &batch.schema()).unwrap();
    w.write(&batch).unwrap();
    w.finish().unwrap();
    let mut sheet = Sheet::new(Table::open(&path).unwrap());
    sheet.use_pool(&POOL);
    assert_eq!(sheet.sort(&[SortKey { column: 0, descending: false }], 0), Ok(3), "1.0 last, after both -0.0 and 0.5");
    let reserved = POOL.reserved();
    assert!(reserved > 0, "the dictionary's mended copy is reserved in the sheet's pool, for as long as the table is held");
    assert_eq!(sheet.sort(&[], 0), Ok(1), "unsorted: the first sorted row, a -0.0, is the file's second");
    assert_eq!(POOL.reserved(), 0, "dropped with the table");
}

#[cfg(feature = "test-hooks")]
#[test]
fn a_filter_cancelled_while_it_runs_stops_and_leaves_the_table_and_the_memory_as_they_were() {
    use std::sync::atomic::{AtomicBool, Ordering};
    use std::sync::{Arc, Mutex};
    static POOL: table::Pool = table::Pool::new();
    let folder = Folder::new("filter-cancel-mid");
    let path = folder.write("t.csv", "n,name\n3,b\n1,c\n2,a\n");
    let (paused, held) = mpsc::channel();
    let (go, wait) = mpsc::channel::<()>();
    let (armed, wait) = (Arc::new(AtomicBool::new(false)), Mutex::new(wait));
    let arm = armed.clone();
    let stop = table::Stop::hooked(move |_| {
        if arm.swap(false, Ordering::SeqCst) {
            let _ = paused.send(POOL.reserved());
            let _ = wait.lock().unwrap().recv();
        }
    });
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    let cancels = Arc::new(Cancels::default());
    let shared = cancels.clone();
    let worker = std::thread::spawn(move || {
        let mut table = Table::open(&path).unwrap();
        table.stop_with(stop);
        let mut sheet = Sheet::new(table);
        sheet.use_pool(&POOL);
        answer(&mut sheet, "t.csv", true, &shared, &taken, &move |r| drop(to.send(r)));
    });
    asks.send(GridMessage::Sort { seq: 1, col: 0, row: 0 }).unwrap();
    assert!(matches!(replies.recv().unwrap(), Reply::Sorted { seq: 1, .. }));
    asks.send(GridMessage::Filter { seq: 2, text: "n > 1".into(), row: 0, choose: vec![] }).unwrap();
    assert_eq!(plain(replies.recv().unwrap()), filtered_reply(2, Some(2), Some(3), 0));
    assert_eq!(POOL.reserved(), 0, "control: nothing reserved between asks");
    armed.store(true, Ordering::SeqCst);
    asks.send(GridMessage::Filter { seq: 3, text: "n > 2".into(), row: 0, choose: vec![] }).unwrap();
    let reserved = held.recv().unwrap();
    assert!(reserved > 0, "paused inside the filter, its reservation made");
    cancels.cancel(3);
    go.send(()).unwrap();
    assert_eq!(replies.recv().unwrap(), Reply::FilterStopped { seq: 3 }, "stopped while it ran");
    assert_eq!(POOL.reserved(), 0, "its reservation released");
    asks.send(GridMessage::Rows { seq: 4, from: 0, to: 3, left: 0, right: 2 }).unwrap();
    let Reply::Rows { lines, .. } = replies.recv().unwrap() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["2", "a"], ["3", "b"]], "the earlier filter, sorted, as it was");
    drop(asks);
    worker.join().unwrap();
}
```

Through the reader, on a CSV file: a number against a text column is
asked about and nothing runs; compared as numbers it runs, saying the
row left out; the answer is kept for a later filter on the column; a
`forget` asks again; compared as text, the text that ran comes back
quoted. Two number columns with quoted values are asked about, one
question each; used as numbers, the text comes back unquoted, and
price's cell that isn't a number is counted, left out by one filter and
kept (in a row kept anyway) by one with `IS NULL`, and for a sort by
price; under `price > 0`, which left it out, a sort says nothing of it.
`true` against the text column is asked about and, compared as true or
false, finds nothing (no zip is either) and counts every cell. The text
that ran comes back raw, a tab a tab.

```rust
#[test]
fn a_value_that_doesnt_fit_is_asked_about_and_the_answer_is_kept_for_its_column() {
    let folder = Folder::new("filter-loud");
    let mut text = String::from("zip,age,price\n");
    for i in 0..1_010 {
        text.push_str(&format!("{},{},{i}\n", if i == 3 { "N/A".to_string() } else { (79_990 + i).to_string() }, i % 50));
    }
    text.push_str("90001,7,N/A\n");
    let path = folder.write("t.csv", &text);
    let (reader, replies) = reader(path);
    let Reply::Opened { columns, .. } = replies.recv().unwrap() else { panic!("not opened") };
    assert_eq!((columns[0].kind.as_str(), columns[2].kind.as_str()), ("Utf8", "Int64"), "control: zip is text, price numbers");
    let next = || loop {
        match replies.recv().unwrap() {
            Reply::Counted { .. } => continue,
            other => return other,
        }
    };
    let filter = |seq, text: &str, choose: Vec<Chosen>| {
        reader.ask(GridMessage::Filter { seq, text: text.into(), row: 0, choose });
        next()
    };
    let chosen = |column, choice| vec![Chosen { column, choice }];
    let asked_zip = Reply::FilterAsked {
        seq: 1,
        asked: vec![Asked { column: 0, name: "zip".into(), mismatch: "text-number", value: "80000".into() }],
    };
    assert_eq!(filter(1, "zip > 80000", vec![]), asked_zip, "asked, nothing run");
    let Reply::Filtered { rows, text, said, .. } = filter(2, "zip > 80000", chosen(0, Chose::Numbers)) else { panic!("not filtered") };
    assert_eq!((rows, text.as_str()), (Some(1_000), "zip > 80000"), "79,990..80,000 and N/A left out of 1,011");
    assert_eq!(said, [Said { column: 0, name: "zip".into(), choice: "numbers", value: "80000".into(), unread: Some(1), kept: Some(0) }]);
    let Reply::Filtered { rows, said, .. } = filter(3, "zip >= 90001", vec![]) else { panic!("not filtered") };
    assert_eq!((rows, said[0].choice), (Some(1), "numbers"), "the column's answer is kept: not asked again");
    assert!(matches!(filter(4, "zip > 80000", chosen(0, Chose::Forget)), Reply::FilterAsked { seq: 4, .. }), "Change forgets it");
    let Reply::Filtered { text, said, .. } = filter(5, "zip > 80000", chosen(0, Chose::Text)) else { panic!("not filtered") };
    assert_eq!((text.as_str(), said[0].choice), ("zip > '80000'", "text"), "the bar's text is rewritten to what ran");
    let Reply::FilterAsked { asked, .. } = filter(6, "age = '5' AND price > '3'", vec![]) else { panic!("not asked") };
    assert_eq!(asked.iter().map(|a| (a.column, a.mismatch)).collect::<Vec<_>>(), [(1, "number-text"), (2, "number-text")]);
    let Reply::Filtered { text, said, unread, .. } = filter(7, "age = '5' AND price > '3'", vec![Chosen { column: 1, choice: Chose::Number }, Chosen { column: 2, choice: Chose::Number }]) else {
        panic!("not filtered")
    };
    assert_eq!((text.as_str(), said.len()), ("age = 5 AND price > 3", 2));
    assert_eq!(unread, [Unread { column: 2, name: "price".into(), kind: "numbers", count: 1, kept: 0 }], "price's N/A: left out");
    let Reply::Filtered { unread, .. } = filter(8, "price IS NULL OR price > 1005", vec![]) else { panic!("not filtered") };
    assert_eq!(unread, [Unread { column: 2, name: "price".into(), kind: "numbers", count: 1, kept: 1 }], "kept by IS NULL: read as empty");
    reader.ask(GridMessage::Sort { seq: 9, col: 2, row: 0 });
    let Reply::Sorted { unread, .. } = next() else { panic!("not sorted") };
    assert_eq!(unread, [Unread { column: 2, name: "price".into(), kind: "numbers", count: 1, kept: 0 }], "the kept N/A, sorted last");
    let Reply::Filtered { .. } = filter(91, "price > 0", vec![]) else { panic!("not filtered") };
    reader.ask(GridMessage::Sort { seq: 92, col: 2, row: 0 });
    let Reply::Sorted { unread, .. } = next() else { panic!("not sorted") };
    assert_eq!(unread, [], "under a filter that left the N/A out, a sort says nothing of it");
    let Reply::FilterAsked { asked, .. } = filter(10, "zip = true", chosen(0, Chose::Forget)) else { panic!("not asked") };
    assert_eq!(asked[0].mismatch, "text-boolean", "true against a text column is asked about too");
    let Reply::Filtered { rows, said, .. } = filter(11, "zip = true", chosen(0, Chose::Booleans)) else { panic!("not filtered") };
    assert_eq!((rows, said[0].choice, said[0].unread), (Some(0), "booleans", Some(1_011)), "no zip is true or false");
    let Reply::Filtered { text, .. } = filter(12, "zip\t= '1'", vec![]) else { panic!("not filtered") };
    assert_eq!(text, "zip\t= '1'", "the text that ran comes back raw, a tab a tab");
}
```

A cancel asked of the `Reader` reaches its cancels before `ask`
returns, not through the reader's queue, and the filter it names is
answered stopped. In a test-hooks build, a filter cancelled through the
reader while a stop hook holds it in its work stops, and leaves the
rows the earlier filter kept.

```rust
#[test]
fn a_cancel_asked_of_the_reader_goes_to_its_cancels_at_once() {
    let folder = Folder::new("cancel-ask");
    let path = folder.write("t.csv", "n\n1\n");
    let (reader, replies) = reader(path);
    assert!(matches!(replies.recv().unwrap(), Reply::Opened { .. }));
    reader.ask(GridMessage::Cancel { seq: 7 });
    assert_eq!(reader.cancels.up_to.load(std::sync::atomic::Ordering::SeqCst), 7, "set before ask returns, not by the reader's queue");
    reader.ask(GridMessage::Filter { seq: 7, text: "n > 0".into(), row: 0, choose: vec![] });
    let stopped = loop {
        match replies.recv().unwrap() {
            Reply::Counted { .. } | Reply::Rows { .. } => continue,
            other => break other,
        }
    };
    assert_eq!(stopped, Reply::FilterStopped { seq: 7 });
}

#[cfg(feature = "test-hooks")]
#[test]
fn a_filter_cancelled_through_the_reader_while_it_runs_stops() {
    use std::sync::atomic::{AtomicBool, Ordering};
    use std::sync::{Arc, Mutex};
    let folder = Folder::new("cancel-reader-mid");
    let path = folder.write("t.csv", "n,name\n3,b\n1,c\n2,a\n");
    let (paused, held) = mpsc::channel();
    let (go, wait) = mpsc::channel::<()>();
    let (armed, wait) = (Arc::new(AtomicBool::new(false)), Mutex::new(wait));
    let arm = armed.clone();
    let stop = table::Stop::hooked(move |_| {
        if arm.swap(false, Ordering::SeqCst) {
            let _ = paused.send(());
            let _ = wait.lock().unwrap().recv();
        }
    });
    let (to, replies) = mpsc::channel();
    let reader = Reader::open_stopped(path, stop, move |r| drop(to.send(r)));
    let next = || loop {
        match replies.recv().unwrap() {
            Reply::Counted { .. } | Reply::Opened { .. } => continue,
            other => return other,
        }
    };
    reader.ask(GridMessage::Filter { seq: 1, text: "n > 1".into(), row: 0, choose: vec![] });
    assert!(matches!(next(), Reply::Filtered { seq: 1, rows: Some(2), .. }));
    armed.store(true, Ordering::SeqCst);
    reader.ask(GridMessage::Filter { seq: 2, text: "n > 2".into(), row: 0, choose: vec![] });
    held.recv().unwrap();
    reader.ask(GridMessage::Cancel { seq: 2 });
    go.send(()).unwrap();
    assert_eq!(next(), Reply::FilterStopped { seq: 2 }, "stopped while it ran, through the reader");
    reader.ask(GridMessage::Rows { seq: 3, from: 0, to: 3, left: 0, right: 2 });
    let Reply::Rows { lines, .. } = next() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["3", "b"], ["2", "a"]], "the earlier filter's rows, as they were");
}
```

In a test-hooks build: a filter cancelled while it makes its masks on
a table held is answered stopped, and every row is as the sort left
it; a reader's pause holds that reader alone, another runs on, and a
cancel lets it go.

```rust
#[cfg(feature = "test-hooks")]
#[test]
fn a_filter_cancelled_while_it_counts_is_answered_stopped_and_changes_nothing() {
    use std::sync::atomic::{AtomicBool, Ordering};
    use std::sync::{Arc, Mutex};
    let folder = Folder::new("cancel-counting");
    let path = folder.write("t.csv", "zip,n\n1,3\nN/A,1\n3,2\n");
    let (paused, held) = mpsc::channel();
    let (go, wait) = mpsc::channel::<()>();
    let (armed, wait) = (Arc::new(AtomicBool::new(false)), Mutex::new(wait));
    let arm = armed.clone();
    let stop = table::Stop::hooked(move |_| {
        if arm.swap(false, Ordering::SeqCst) {
            let _ = paused.send(());
            let _ = wait.lock().unwrap().recv();
        }
    });
    let (asks, taken) = mpsc::channel();
    let (to, replies) = mpsc::channel();
    let cancels = Arc::new(Cancels::default());
    let shared = cancels.clone();
    let worker = std::thread::spawn(move || {
        let mut table = Table::open(&path).unwrap();
        table.stop_with(stop);
        answer(&mut Sheet::new(table), "t.csv", true, &shared, &taken, &move |r| drop(to.send(r)));
    });
    asks.send(GridMessage::Sort { seq: 1, col: 1, row: 0 }).unwrap();
    assert!(matches!(replies.recv().unwrap(), Reply::Sorted { seq: 1, .. }), "control: the table held, sorted by n");
    armed.store(true, Ordering::SeqCst);
    asks.send(GridMessage::Filter { seq: 2, text: "zip > 1".into(), row: 0, choose: vec![Chosen { column: 0, choice: Chose::Numbers }] })
        .unwrap();
    held.recv().unwrap();
    cancels.cancel(2);
    go.send(()).unwrap();
    assert_eq!(replies.recv().unwrap(), Reply::FilterStopped { seq: 2 }, "stopped while counting zip's cells, before any rows changed");
    asks.send(GridMessage::Rows { seq: 3, from: 0, to: 5, left: 0, right: 2 }).unwrap();
    let Reply::Rows { lines, .. } = replies.recv().unwrap() else { panic!("not rows") };
    assert_eq!(texts(&lines), [["N/A", "1"], ["3", "2"], ["1", "3"]], "the sort's rows, all of them, as they were");
    drop(asks);
    worker.join().unwrap();
}

#[cfg(feature = "test-hooks")]
#[test]
fn a_reader_s_hold_holds_it_alone_and_a_cancel_lets_it_go() {
    let folder = Folder::new("hold-cancel");
    let path = folder.write("t.csv", "n\n1\n2\n");
    let (reader, replies) = reader(path);
    let next = || loop {
        match replies.recv().unwrap() {
            Reply::Counted { .. } | Reply::Opened { .. } | Reply::Rows { .. } => continue,
            other => return other,
        }
    };
    let (said, held) = mpsc::channel();
    reader.hold(move || {
        let _ = said.send(());
    });
    reader.ask(GridMessage::Filter { seq: 1, text: "n > 1".into(), row: 0, choose: vec![] });
    held.recv().unwrap();
    let other = Folder::new("hold-other");
    let (other_reader, other_replies) = super::tests::reader(other.write("o.csv", "n\n5\n"));
    other_reader.ask(GridMessage::Filter { seq: 1, text: "n > 1".into(), row: 0, choose: vec![] });
    let answered = loop {
        match other_replies.recv().unwrap() {
            Reply::Counted { .. } | Reply::Opened { .. } => continue,
            other => break other,
        }
    };
    assert!(matches!(answered, Reply::Filtered { seq: 1, .. }), "another reader isn't held");
    reader.cancel(1);
    assert_eq!(next(), Reply::FilterStopped { seq: 1 }, "the cancel let the held reader go, and stopped its filter");
}
```

## Saved queries

For one table, the queries that fit it come first, then the rest with
why not; each part most recent first (the list is oldest first). A bare
name fits in any case, a quoted one only exactly, and a bare name two
columns answer to doesn't fit; an OR run of 1,000 terms fits, and one
of 20,000 is refused as too long before it is parsed. A query past the
16 KiB limit, which only a hand-edited `queries.toml` holds, is kept and
offered as not fitting, with that reason. The page may ask to forget or
restore one by its text. This fails if a column's case keeps a query from fitting, or a
query naming a column the table lacks is offered as fitting.

```rust
#[test]
fn saved_queries_that_fit_a_table_come_first() {
    let queries = ["n >= 10", "city = 'Oslo'", "\"City\" = 'Lima' AND amount > 5", "CITY = 'x'", "\"city\" = 'x'"];
    let list = suggestions(queries.iter().copied(), &["Amount", "City"]);
    let got: Vec<(&str, bool, Option<&str>)> = list.iter().map(|s| (s.text.as_str(), s.fits, s.reason.as_deref())).collect();
    assert_eq!(
        got,
        [
            ("CITY = 'x'", true, None),
            ("\"City\" = 'Lima' AND amount > 5", true, None),
            ("city = 'Oslo'", true, None),
            ("\"city\" = 'x'", false, Some("there is no column named \"city\"")),
            ("n >= 10", false, Some("there is no column named n")),
        ]
    );
    assert_eq!(
        crate::table::query_fits("city = 'x'", &["city", "City"]),
        Err("city names \"city\" and \"City\": put the one meant in double quotes".to_string())
    );
    assert_eq!(crate::table::query_fits("WHERE NOT (a IS NULL) AND b LIKE 'x%' OR c IS NOT NULL", &["a", "b", "c"]), Ok(()));
    assert!(crate::table::query_fits("a LIKE 'x%' AND d = -1", &["a"]).is_err());
    let long = vec!["a = 1"; 1_000].join(" OR ");
    assert_eq!(crate::table::query_fits(&long, &["A"]), Ok(()));
    let longer = vec!["a = 1"; 20_000].join(" OR ");
    assert!(crate::table::query_fits(&longer, &["A"]).is_err_and(|e| e.contains("too long")), "refused before it is parsed");
    let limit = crate::ui::MAX_MESSAGE_BYTES;
    let too_long = format!("the filter is too long: at most {} KiB", limit / 1024);
    let edited = format!("a = '{}'", "x".repeat(limit));
    let mut queries = crate::ui::Queries::default();
    queries.used(&edited);
    let read = crate::ui::Queries::from_toml(&queries.to_toml()).expect("a long query in the file is kept, not damage");
    let offered = suggestions(read.list().iter().map(|q| q.text.as_str()), &["a"]);
    assert_eq!((offered[0].fits, offered[0].reason.as_deref()), (false, Some(too_long.as_str())), "a hand-edited query past the limit doesn't fit");
    assert!(crate::table::query_fits("a = (", &["a"]).is_err());
    assert!(queries_script(&list).starts_with("window.mako && window.mako.take({\"list\":[{"));
    assert_eq!(parse_grid(r#"{"type":"forget","text":"a = 1"}"#), Some(GridMessage::Forget { text: "a = 1".into() }));
    assert_eq!(parse_grid(r#"{"type":"restore","text":"a = 1"}"#), Some(GridMessage::Restore { text: "a = 1".into() }));
    assert_eq!(parse_grid(r#"{"type":"forget","text":"a","at":1}"#), None);
}
```

A table is fitted by its file's own column names (`Reply::Opened`'s
`names`, which the page isn't sent), not those the grid shows, which are
made inert and cut at 200 characters: a query naming a column of 250
characters, or one holding a control character, runs, and fits. This
fails if the shown names are used.

```rust
#[test]
fn saved_queries_fit_by_the_files_own_column_names() {
    let long = "c".repeat(250);
    let folder = Folder::new("raw-names");
    let path = folder.write("t.csv", &format!("{long},a\u{1}b\n1,2\n3,4\n"));
    let (reader, replies) = reader(path);
    let Reply::Opened { columns, names, .. } = replies.recv().unwrap() else { panic!("not opened") };
    assert_eq!(names, [long.clone(), "a\u{1}b".to_string()]);
    assert_ne!(columns[0].name, long, "control: the grid shows the long name cut");
    assert_ne!(columns[1].name, "a\u{1}b", "control: and the control character made visible");
    let raw: Vec<&str> = names.iter().map(String::as_str).collect();
    let shown: Vec<&str> = columns.iter().map(|c| c.name.as_str()).collect();
    for (seq, query) in [(1, format!("\"{long}\" > 1")), (2, "\"a\u{1}b\" > 2".to_string())] {
        reader.ask(GridMessage::Filter { seq, text: query.clone(), row: 0, choose: vec![] });
        let ran = loop {
            match replies.recv().unwrap() {
                Reply::Counted { .. } => continue,
                other => break other,
            }
        };
        assert!(matches!(ran, Reply::Filtered { rows: Some(1), .. }), "the query runs: {ran:?}");
        assert!(suggestions([query.as_str()].into_iter(), &raw)[0].fits, "{query} fits by the file's names");
        assert!(!suggestions([query.as_str()].into_iter(), &shown)[0].fits, "control: it wouldn't by the shown names");
    }
}
```

A cancel that comes after a filter's last stop check, while it finishes,
is answered stopped, not filtered, and the rows are put back as they
were (`settle`): a filter over a filter, a sort, no table held, and a
clear. This fails if `filtered` reports such a filter filtered, or the
reader keeps its rows.

```rust
struct LateCancel<'a>(&'a mut Sheet);

impl Source for LateCancel<'_> {
    fn row_count(&mut self) -> table::Result<usize> {
        self.0.row_count()
    }
    fn rows(&mut self, a: usize, b: usize) -> table::Result<Vec<Vec<String>>> {
        self.0.rows(a, b)
    }
    fn cell(&mut self, row: usize, col: usize) -> table::Result<Option<Cell>> {
        self.0.cell(row, col)
    }
}

impl Sorts for LateCancel<'_> {
    fn sort(&mut self, keys: &[SortKey], row: usize) -> Result<usize, NotHeld> {
        self.0.sort(keys, row)
    }
    fn filter(&mut self, text: &str, row: usize, cancel: &table::Stop, choose: &[Chosen]) -> Result<Filtered, NotFiltered> {
        let done = self.0.filter(text, row, cancel, choose);
        cancel.stop();
        done
    }
    fn settle(&mut self, done: bool, stopped: bool) {
        self.0.settle(done, stopped);
    }
    fn unread(&mut self, columns: &[usize]) -> Vec<Unread> {
        self.0.unread(columns)
    }
    fn columns(&self) -> usize {
        self.0.columns()
    }
}

#[test]
fn a_filter_cancelled_after_its_last_check_is_stopped_and_put_back() {
    let folder = Folder::new("late-cancel");
    let path = folder.write("t.csv", "n,name\n3,b\n1,c\n2,a\n");
    let cancels = Cancels::default();
    let all = vec![vec!["3", "b"], vec!["1", "c"], vec!["2", "a"]];
    let rows = |sheet: &mut Sheet| sheet.rows(0, 5).unwrap();
    let ran = |sheet: &mut Sheet, seq, text: &str| filtered(sheet, &cancels, "t.csv", seq, text, 0, &[]);
    let late = |sheet: &mut Sheet, seq, text: &str| filtered(&mut LateCancel(sheet), &cancels, "t.csv", seq, text, 0, &[]);

    let mut sheet = Sheet::new(Table::open(&path).unwrap());
    assert_eq!(late(&mut sheet, 1, "n > 1"), Reply::FilterStopped { seq: 1 }, "no table held");
    assert_eq!(rows(&mut sheet), all);
    assert!(matches!(ran(&mut sheet, 2, "n > 1"), Reply::Filtered { rows: Some(2), .. }), "control: it runs uncancelled");
    assert_eq!(rows(&mut sheet), [vec!["3", "b"], vec!["2", "a"]]);
    assert_eq!(late(&mut sheet, 3, "n > 2"), Reply::FilterStopped { seq: 3 }, "over a filter");
    assert_eq!(rows(&mut sheet), [vec!["3", "b"], vec!["2", "a"]]);
    assert_eq!(late(&mut sheet, 4, ""), Reply::FilterStopped { seq: 4 }, "a clear");
    assert_eq!(rows(&mut sheet), [vec!["3", "b"], vec!["2", "a"]]);
    assert!(matches!(ran(&mut sheet, 5, ""), Reply::Filtered { .. }));
    sheet.sort(&[SortKey { column: 0, descending: false }], 0).unwrap();
    assert_eq!(rows(&mut sheet), [vec!["1", "c"], vec!["2", "a"], vec!["3", "b"]], "control: sorted");
    assert_eq!(late(&mut sheet, 6, "n > 1"), Reply::FilterStopped { seq: 6 }, "over a sort");
    assert_eq!(rows(&mut sheet), [vec!["1", "c"], vec!["2", "a"], vec!["3", "b"]]);
    assert!(matches!(ran(&mut sheet, 7, "n > 1"), Reply::Filtered { rows: Some(2), .. }));
    assert!(sheet.before.is_none() && sheet.chosen_before.is_none(), "nothing is kept to undo once a filter is answered");
}
```

A stopped filter leaves the choices as they were: one that answers
"compare as numbers" for a text column and is cancelled after its last
check leaves the column unanswered, so the same filter asks again; one
answered and left to run keeps the answer. A filter that is asked
about another column, not stopped, keeps the answer it brought. This
fails if a stopped filter's answers are kept.

```rust
#[test]
fn a_stopped_filter_leaves_the_choices_as_they_were() {
    let folder = Folder::new("late-choices");
    let path = folder.write("t.csv", "zip,code\n1,3\nN/A,1\n3,2\n");
    let cancels = Cancels::default();
    let numbers = [Chosen { column: 0, choice: Chose::Numbers }];
    let mut sheet = Sheet::new(Table::open(&path).unwrap());
    let stopped = filtered(&mut LateCancel(&mut sheet), &cancels, "t.csv", 1, "zip > 1", 0, &numbers);
    assert_eq!(stopped, Reply::FilterStopped { seq: 1 });
    assert!(matches!(filtered(&mut sheet, &cancels, "t.csv", 2, "zip > 1", 0, &[]), Reply::FilterAsked { seq: 2, .. }),
            "the column is unanswered: asked again");
    let asked = filtered(&mut sheet, &cancels, "t.csv", 3, "zip > 1 AND code = '5'", 0, &numbers);
    assert!(matches!(asked, Reply::FilterAsked { seq: 3, .. }), "control: asked about code, not stopped: {asked:?}");
    assert!(matches!(filtered(&mut sheet, &cancels, "t.csv", 4, "zip > 1", 0, &[]), Reply::Filtered { seq: 4, rows: Some(1), .. }),
            "the answer it brought is kept");
}
```

A saved query with text after its condition doesn't fit, as such a
filter doesn't run: the two share one parse (`table::condition`). The
page's `opened` has no `names` (the file's own names stay in Rust), while
the reply main gets holds them.

```rust
#[test]
fn trailing_text_is_no_fit_and_the_page_is_never_sent_the_raw_names() {
    let names = ["a", "b"];
    assert_eq!(crate::table::query_fits("a = 1", &names), Ok(()), "control");
    let trailing = crate::table::query_fits("a = 1 b", &names);
    assert!(trailing.as_ref().is_err_and(|e| e.contains("ends before")), "{trailing:?}");
    assert!(crate::table::query_fits("WHERE a = 1 2", &names).is_err());

    let folder = Folder::new("opened-names");
    let path = folder.write("t.csv", "a\u{1}b,c\n1,2\n");
    let (_reader, replies) = reader(path);
    let opened = replies.recv().unwrap();
    let Reply::Opened { names, .. } = &opened else { panic!("not opened") };
    assert_eq!(names, &["a\u{1}b", "c"]);
    let sent = serde_json::to_value(&opened).unwrap();
    assert_eq!(sent["type"], "opened", "control: the page's reply");
    assert!(sent.get("names").is_none() && !opened.script().contains("a\u{1}b"), "{sent}");
}
```
