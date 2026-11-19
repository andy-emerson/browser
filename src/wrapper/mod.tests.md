# The wrapper: tests

The tests of the wrapper's download names that need no window: how long a
name may be (`MAX_NAME`, D136), how a name too long is cut (`fitted`), and
how a name already taken is numbered in a folder (`numbered`). Everything
else in the wrapper is tested through the integration suite
(`tests/integration/run.py`), and so are these through the engine: the
`downloads` scenario saves names at and over the limit, and three of the
same name, through WebKit. These tests are the body of the `tests` module
inside `wrapper`, so `super::*` is the wrapper, private items included.

They were written for M4's mutation gaps (M5 T7): mutants of these three
that no test noticed. Each test says which. One more tests what the bar
does with a drop (`bar_drops`), which the integration suite no longer
reaches for a file (below).

```rust
use super::*;
```

## How long a name may be

A file name may be 255 bytes, and WebKitGTK writes a download under its
name with `.wkdownload` added until it ends, so the longest name given is
244 bytes. A name of exactly that many is kept whole: a limit set lower
cuts it (the mutant that made it `255 / ".wkdownload".len()`, 23 bytes,
did), and the test then fails.

```rust
#[test]
fn a_name_of_exactly_the_longest_length_is_kept_whole() {
    let name = format!("{}.txt", "E".repeat(240));
    assert_eq!(name.len(), 244);
    assert_eq!(fitted(&name, "", &name), name);
}
```

A name a byte longer is cut to exactly the longest length: its extension
kept, the part before it cut and marked with "…". A limit set higher
keeps it longer than WebKitGTK can write; one set lower cuts it shorter
than it need be. Either fails here.

```rust
#[test]
fn a_name_one_byte_too_long_is_cut_to_exactly_the_longest_length() {
    let name = format!("{}.txt", "O".repeat(241));
    assert_eq!(name.len(), 245);
    let cut = fitted(&name, "", &name);
    assert_eq!(cut, format!("{}….txt", "O".repeat(237)));
    assert_eq!(cut.len(), 244);
}
```

A suggested name of 255 bytes, the most a file system takes, is too long
here (the `.wkdownload` WebKitGTK adds wouldn't fit), and is cut the same
way to 244.

```rust
#[test]
fn a_name_of_255_bytes_is_cut_to_the_longest_length() {
    let name = format!("{}.txt", "M".repeat(251));
    assert_eq!(name.len(), 255);
    let cut = fitted(&name, "", &name);
    assert_eq!(cut, format!("{}….txt", "M".repeat(237)));
    assert_eq!(cut.len(), 244);
}
```

A number added to a name at the limit makes it too long, so the name is
cut to make room for the number, and the whole is still exactly the
longest length.

```rust
#[test]
fn a_numbered_name_at_the_limit_is_cut_to_make_room_for_its_number() {
    let name = format!("{}.txt", "E".repeat(240));
    let numbered = fitted(&name, " (2)", &format!("{} (2).txt", "E".repeat(240)));
    assert_eq!(numbered, format!("{}… (2).txt", "E".repeat(233)));
    assert_eq!(numbered.len(), 244);
}
```

## Numbering a name already taken

Each test has a folder of its own, made empty under the system's
temporary folder and removed at the end, holding the files named.

```rust
struct Folder(PathBuf);

impl Folder {
    fn with(test: &str, files: &[&str]) -> Folder {
        let path = std::env::temp_dir().join(format!("ub-wrapper-{}-{test}", std::process::id()));
        let _ = std::fs::remove_dir_all(&path);
        std::fs::create_dir_all(&path).unwrap();
        for f in files {
            std::fs::write(path.join(f), b"there already\n").unwrap();
        }
        Folder(path)
    }
}

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}
```

A name no file has is kept, and a name taken gets "(1)" before its first
dot, as wry numbers.

```rust
#[test]
fn a_free_name_is_kept_and_a_taken_one_numbered_from_1() {
    let empty = Folder::with("free", &[]);
    assert_eq!(numbered(&empty.0, OsStr::new("same.txt")), empty.0.join("same.txt"));
    let one = Folder::with("taken", &["same.txt"]);
    assert_eq!(numbered(&one.0, OsStr::new("same.txt")), one.0.join("same (1).txt"));
}
```

The third of the same name, with the name and its "(1)" both taken, is
"(2)": the count goes up. The mutant that made it go down (`n -= 1`)
gave "(0)", and no test had two files already named alike.

```rust
#[test]
fn the_third_of_the_same_name_is_numbered_2() {
    let two = Folder::with("third", &["same.txt", "same (1).txt"]);
    assert_eq!(numbered(&two.0, OsStr::new("same.txt")), two.0.join("same (2).txt"));
    let three = Folder::with("fourth", &["download", "download (1)", "download (2)"]);
    assert_eq!(numbered(&three.0, OsStr::new("download")), three.0.join("download (3)"));
}
```

## What the bar takes from a drop

On Linux a file dragged over the bar is refused at motion (`takes`, M5's
Q18), so GTK cancels the drag and the bar's `take` never sees it: the
`bar-drops` scenario can't tell whether `take` would refuse a file. This
does, with the events it would send collected. A file from outside is
refused by both parts and sends nothing; a link from outside, a URL as
text and a `file:` link from one of our pages (D147, refused later by
main) are taken by both, and `take` sends exactly the first item, with
where it came from. This fails if `take` takes a file or sends anything
for it, takes or sends the wrong item, or if `takes` and `take` disagree.

```rust
#[test]
fn the_bar_takes_no_file_and_sends_the_one_item_it_takes() {
    let sent: Rc<std::cell::RefCell<Vec<(String, bool)>>> = Rc::default();
    let log = sent.clone();
    let drops = bar_drops(move |event| match event {
        AppEvent::BarDropped { item, from_view } => log.borrow_mut().push((item, from_view)),
        other => panic!("not a bar drop: {other:?}"),
    });
    let check = drops.takes.expect("the bar checks what a drag carries");
    let carried = |items: &[&str], from_view, as_text| Carried {
        items: items.iter().map(|i| i.to_string()).collect(),
        from_view,
        as_text,
    };
    let file = || carried(&["file:///home/u/a.html", "https://b.example/"], false, false);
    assert!(!check(&file()), "takes refuses a file");
    assert!(!(drops.take)(file()), "take refuses a file");
    assert!(sent.borrow().is_empty(), "nothing is sent for a file");
    for (c, item, from_view) in [
        (carried(&["https://a.example/", "https://b.example/"], false, false), "https://a.example/", false),
        (carried(&["file:///home/u/a.html"], false, true), "file:///home/u/a.html", false),
        (carried(&["file:///etc/passwd"], true, false), "file:///etc/passwd", true),
    ] {
        assert!(check(&c), "takes {item}");
        sent.borrow_mut().clear();
        assert!((drops.take)(c), "take {item}");
        assert_eq!(*sent.borrow(), [(item.to_string(), from_view)]);
    }
}
```
