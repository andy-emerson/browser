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
that no test noticed. Each test says which. Others test what the bar
does with a drop (`bar_drops`) without a window, the chosen downloads
folder, the kept sign-ins' rule, and the link text kept for a link
opened behind (below).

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
        let path = std::env::temp_dir().join(format!("mako-wrapper-{}-{test}", std::process::id()));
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

What the bar does with a drop (`bar_drops`), with the events it would
send collected: it takes the first item of any drop that carries one,
whatever it is, a file from outside included (M5 Q10, the Human), and
sends exactly that item as `BarDropped`, with where it came from; a drop
that carries nothing is not taken and sends nothing. A file from outside
(in any case of its scheme, before a link), links from outside (the
first of two, also before a file), a URL as text, text that only looks
like a scheme (`file`, `fil`) and a `file:` link from one of our pages
(D147, refused later by main) are each taken. Where an item came from
and whether it came as text are not the bar's to ask: main checks the
item as typed (D20), after D147's refusals for a page's links. This
fails if the bar refuses a file, or anything else, takes an empty drop or
sends anything for it, or takes or sends an item other than the
first.

```rust
#[test]
fn the_bar_sends_the_first_item_of_any_drop_files_included() {
    let sent: Rc<std::cell::RefCell<Vec<(String, bool)>>> = Rc::default();
    let log = sent.clone();
    let drops = bar_drops(move |event| match event {
        AppEvent::BarDropped { item, from_view } => log.borrow_mut().push((item, from_view)),
        other => panic!("not a bar drop: {other:?}"),
    });
    let carried = |items: &[&str], from_view| Carried { items: items.iter().map(|i| i.to_string()).collect(), text: false, from_view };
    assert!(!drops(carried(&[], false)), "take refuses an empty drop");
    assert!(sent.borrow().is_empty(), "nothing is sent for an empty drop");
    for (c, item, from_view) in [
        (carried(&["file:///home/u/a.html", "https://b.example/"], false), "file:///home/u/a.html", false),
        (carried(&["FILE:///home/u/a.html"], false), "FILE:///home/u/a.html", false),
        (carried(&["File:///home/u/a.html", "https://b.example/"], false), "File:///home/u/a.html", false),
        (carried(&["https://a.example/", "https://b.example/"], false), "https://a.example/", false),
        (carried(&["https://a.example/1", "file:///x"], false), "https://a.example/1", false),
        (carried(&["http://localhost:8080/red"], false), "http://localhost:8080/red", false),
        (carried(&["localhost:8080/red"], false), "localhost:8080/red", false),
        (carried(&["file"], false), "file", false),
        (carried(&["fil"], false), "fil", false),
        (carried(&["file:///etc/passwd"], true), "file:///etc/passwd", true),
    ] {
        sent.borrow_mut().clear();
        assert!(drops(c), "take {item}");
        assert_eq!(*sent.borrow(), [(item.to_string(), from_view)]);
    }
}
```

## Which presses the guard at the widget holds back

On Linux (`wrapper/linux.md`, "The guard at the widget"), each press of a
click is held back or let through as the click guard says at that
moment, and everything that belongs to it follows that one decision: the
extra press GTK adds for a double or triple click, and the release. So
WebKit always gets a press and its release together, or neither, even
when the guard's word changes between them (the review of M5 T3, round
4: an extra press judged on its own could take a release from a press
WebKit had, leaving it dragging or selecting).

```rust
#[cfg(target_os = "linux")]
#[test]
fn a_double_clicks_extra_press_and_its_release_follow_the_first_press() {
    let mut held = HeldPresses::default();
    // The second click of a double click let through; the guard then
    // says stop before GTK's extra press and the release.
    assert!(!held.press(1, true, false));
    assert!(!held.press(1, false, true));
    assert!(!held.release(1));
    // Held back; the guard then says go: the extra press and the release
    // are held back too.
    assert!(held.press(1, true, true));
    assert!(held.press(1, false, false));
    assert!(held.press(1, false, false));
    assert!(held.release(1));
}

#[cfg(target_os = "linux")]
#[test]
fn each_button_is_held_on_its_own() {
    let mut held = HeldPresses::default();
    assert!(held.press(3, true, true));
    assert!(!held.press(1, true, false));
    assert!(!held.release(1));
    assert!(held.release(3));
    // A release with no press held back goes through, and once released
    // a button holds nothing.
    assert!(!held.release(3));
    assert!(!held.release(2));
}
```

GTK numbers buttons from 1 with no upper bound (a mouse with many
buttons, or a tablet's), and each is held like any other: a press of
button 40 while the guard says stop is held back, and so is its release,
and a press of button 8 beside it is let through.

```rust
#[cfg(target_os = "linux")]
#[test]
fn a_button_of_any_number_is_held() {
    let mut held = HeldPresses::default();
    assert!(held.press(40, true, true));
    assert!(!held.press(8, true, false));
    assert!(held.press(40, false, false));
    assert!(!held.release(8));
    assert!(held.release(40));
    assert!(!held.release(40));
}
```

## The bar's menu icon, by system

Each system's bar page holds its own icon and no other (the Human,
2026-12-04): served on Linux, the last button holds ☰'s three lines
and nothing of the gear's drawing, in its markup or in a script; on the
Mac the gear and no lines; the place for it is filled, and this build's
page (`bar_page_source`, which `bundled` serves) is its own system's.
This fails if a page carries the other system's icon, even unused, or
the icon is left to be drawn at run time.

```rust
#[test]
fn each_systems_bar_page_holds_its_own_icon_alone() {
    let gear = drawing(include_str!("../../assets/chrome/icons/gear-a.svg"));
    let lines = drawing(include_str!("../../assets/chrome/icons/menu-lines.svg"));
    assert!(gear.contains("<circle") && gear.starts_with("<path d=\"M9.67"), "control: the gear's shapes: {gear}");
    assert_eq!(lines.matches("<path").count(), 3, "control: three lines: {lines}");
    let gear_path = &gear[..gear.find("\"/>").unwrap()];
    let button = |page: &str| {
        let at = page.find("<svg id=\"menu-icon\"").expect("the button's icon");
        page[at..at + page[at..].find("</svg>").unwrap()].to_string()
    };
    let linux = bar_page(false);
    assert!(button(&linux).contains(lines), "{}", button(&linux));
    assert!(!linux.contains(gear_path) && !linux.contains("M9.67 5.61") && !linux.contains(MENU_ICON), "Linux's page has no gear, in markup or script");
    let mac = bar_page(true);
    assert!(button(&mac).contains(gear), "{}", button(&mac));
    assert!(!mac.contains(lines) && !mac.contains(MENU_ICON), "the Mac's page has no ☰");
    let this = if cfg!(target_os = "macos") { &mac } else { &linux };
    assert_eq!(bar_page_source(), this.as_str());
    assert_eq!(bundled(BAR_PAGE).map(|(body, _, _)| body), Some(this.as_bytes()), "what the scheme serves");
}
```

## The bundled pages' policies

No bundled page may show an image, the pane included, which shows no
page icons (D170): every policy starts from `default-src 'none'` and
has no `img-src`. This fails if any of them is given images, from
anywhere.

```rust
#[test]
fn no_bundled_page_may_show_images() {
    let csp = |path: &str| bundled(path).map(|(_, _, csp)| csp.to_string()).unwrap_or_default();
    for page in [PANE_PAGE, BAR_PAGE, LAUNCHER_PAGE, TERMINAL_PAGE, ERROR_PAGE, EDITOR_PAGE, CARD_PAGE, "/terminal/xterm.js"] {
        let policy = csp(page);
        assert!(policy.starts_with("default-src 'none';"), "{page}: {policy}");
        assert!(!policy.split(';').any(|d| d.trim().starts_with("img-src")), "{page}: {policy}");
    }
}
```

## The downloads folder the user chose (M5 part 2 T9b)

Written before its code. A downloads folder chosen in the settings
(D180; `set_downloads_folder`) is where the next download goes: the file
keeps the name wry gave it, numbered in the chosen folder if the name is
taken there. A chosen folder that is gone by the time of the download
(a drive unplugged) is passed over for the system's, as with no choice,
so the download still lands in a Downloads folder. With none chosen, the
system's is used, as before. The choice is the thread's (the main
thread's, in the browser), so each test sets its own. This fails if a
download goes anywhere but the chosen folder while it is there.

```rust
#[test]
fn a_download_goes_to_the_folder_the_user_chose() {
    let chosen = Folder::with("chosen", &["taken.txt"]);
    set_downloads_folder(Some(chosen.0.clone()));
    assert_eq!(downloads_folder().as_deref(), Some(chosen.0.as_path()));
    let wry = dirs::download_dir().or_else(|| std::env::current_dir().ok()).unwrap();
    let mut path = wry.join("report.pdf");
    assert!(in_downloads_folder(&mut path, None));
    assert_eq!(path, chosen.0.join("report.pdf"));
    let mut path = wry.join("taken.txt");
    assert!(in_downloads_folder(&mut path, None));
    assert_eq!(path, chosen.0.join("taken (1).txt"), "numbered in the chosen folder");

    let gone = chosen.0.join("unplugged");
    set_downloads_folder(Some(gone.clone()));
    let mut path = wry.join("report.pdf");
    assert!(in_downloads_folder(&mut path, None), "a download still goes somewhere");
    assert!(!path.starts_with(&gone), "a folder that is gone is passed over: {path:?}");
    set_downloads_folder(None);
    assert_ne!(downloads_folder().as_deref(), Some(gone.as_path()));
}
```

wry numbers a name in its own folder, the system's, before the hook sees
it: with `file.bin` to `file (19).bin` already in Downloads, it gives
`file (20).bin`. Saved in a chosen folder, the file has the name the
site gave, numbered there and only there (`placed`, with wry's folder
and the chosen one given): `file.bin` in a chosen folder that has no
`file.bin`, `file (1).bin` in one that has it. A name the site gave with
a number of its own that wry didn't add (`notes (3).txt`, with no
`notes.txt` in wry's folder) is kept as the site gave it. This fails if
wry's number is carried to the chosen folder (the Mac's `file (20).bin`,
2026-11-24).

```rust
#[test]
fn a_name_numbered_in_the_system_folder_is_numbered_afresh_in_the_chosen_one() {
    let mut taken = vec!["file.bin".to_string()];
    taken.extend((1..20).map(|n| format!("file ({n}).bin")));
    let wry = Folder::with("wry-numbered", &taken.iter().map(String::as_str).collect::<Vec<_>>());
    let empty = Folder::with("chosen-empty", &[]);
    let mut path = wry.0.join("file (20).bin");
    assert!(placed(&mut path, Some(&wry.0), &empty.0));
    assert_eq!(path, empty.0.join("file.bin"), "the site's name, unnumbered, where it is free");
    let has = Folder::with("chosen-has", &["file.bin"]);
    let mut path = wry.0.join("file (20).bin");
    assert!(placed(&mut path, Some(&wry.0), &has.0));
    assert_eq!(path, has.0.join("file (1).bin"), "numbered in the chosen folder alone");
    let mut path = wry.0.join("notes (3).txt");
    assert!(placed(&mut path, Some(&wry.0), &empty.0));
    assert_eq!(path, empty.0.join("notes (3).txt"), "a number wry didn't add is the site's own");
}
```

wry writes its number as a plain count, with no leading zero, so a name
whose number starts with one is the site's, even with the name and the
lower numbers all in wry's folder (`file.bin` there): `file (01).bin`
is kept as it is. This fails if a zero-led number is taken for wry's.

```rust
#[test]
fn a_number_with_a_leading_zero_is_the_sites_own() {
    let wry = Folder::with("wry-zero", &["file.bin", "file (1).bin", "file (2).bin"]);
    let empty = Folder::with("chosen-zero", &[]);
    for name in ["file (01).bin", "file (02).bin", "file (00).bin", "file (0).bin"] {
        let mut path = wry.0.join(name);
        assert!(placed(&mut path, Some(&wry.0), &empty.0));
        assert_eq!(path, empty.0.join(name), "{name}");
    }
}
```

## The kept sign-ins

The rule both systems share (`KeptSignIns`, R1, D167), with a stand-in
protection space (a number) and a stand-in store (a weak handle, alive
while its owner is): a trusted sign-in is answered in any trusted view
and never in an untrusted one; an untrusted one only on its own store,
never on another's or in a trusted view, and not once its store has
ended (its row closed, a flip, quit), when it is also dropped. Keeping a
second one for the same key replaces the first. A request the platform
says follows the kept one's failure isn't answered, and the kept one is
forgotten. Clearing the trusted ones forgets those alone, and `left`
reads what a trusted view could still be answered from. This fails if a
sign-in reaches a view it is not kept for.

```rust
#[derive(PartialEq)]
struct TestSpace(u8);

impl SignInSpace for TestSpace {
    fn same_as(&self, other: &Self) -> bool {
        self == other
    }
}

struct TestStore(std::rc::Weak<()>);

impl SignInStore for TestStore {
    fn alive(&self) -> bool {
        self.0.upgrade().is_some()
    }

    fn same_as(&self, other: &Self) -> bool {
        std::rc::Weak::ptr_eq(&self.0, &other.0)
    }
}

fn trusted_key(space: u8) -> SignInKey<TestSpace, TestStore> {
    SignInKey { holder: SignInHolder::Trusted, space: TestSpace(space) }
}

fn untrusted_key(space: u8, store: &Rc<()>) -> SignInKey<TestSpace, TestStore> {
    SignInKey { holder: SignInHolder::Untrusted(TestStore(Rc::downgrade(store))), space: TestSpace(space) }
}

#[test]
fn a_kept_sign_in_is_answered_only_where_its_trust_and_store_allow() {
    let kept: KeptSignIns<TestSpace, TestStore, &str> = KeptSignIns::new();
    let (a, b) = (Rc::new(()), Rc::new(()));
    kept.keep(trusted_key(1), "trusted");
    kept.keep(untrusted_key(1, &a), "a's");
    let never = |_: &&str| false;
    assert_eq!(kept.answer(&trusted_key(1), never), Some("trusted"), "any trusted view");
    assert_eq!(kept.answer(&trusted_key(2), never), None, "another protection space");
    assert_eq!(kept.answer(&untrusted_key(1, &a), never), Some("a's"), "its own store (a page it opened)");
    assert_eq!(kept.answer(&untrusted_key(1, &b), never), None, "another untrusted store");
    kept.keep(untrusted_key(1, &a), "a's again");
    assert_eq!(kept.answer(&untrusted_key(1, &a), never), Some("a's again"), "kept in place of the first");
    assert_eq!(kept.all.borrow().len(), 2);

    drop(a);
    let again = Rc::new(());
    assert_eq!(kept.answer(&untrusted_key(1, &again), never), None, "its store ended: never answered");
    assert_eq!(kept.all.borrow().len(), 1, "and dropped");

    assert_eq!(kept.answer(&trusted_key(1), |c| *c == "trusted"), None, "its failure isn't answered from it");
    assert_eq!(kept.answer(&trusted_key(1), never), None, "and it is forgotten");
}

#[test]
fn clearing_forgets_the_trusted_sign_ins_only() {
    let kept: KeptSignIns<TestSpace, TestStore, &str> = KeptSignIns::new();
    let a = Rc::new(());
    kept.keep(trusted_key(1), "one");
    kept.keep(trusted_key(2), "two");
    kept.keep(untrusted_key(1, &a), "a's");
    assert_eq!(kept.answerable(true), 2, "control: two a trusted view could be answered from");
    kept.forget(true);
    assert_eq!(kept.answerable(true), 0);
    assert_eq!(kept.answer(&trusted_key(1), |_| false), None);
    assert_eq!(kept.answer(&untrusted_key(1, &a), |_| false), Some("a's"), "the untrusted one stays");
    assert_eq!(kept.answerable(false), 1, "answerable on its own store");
    drop(a);
    assert_eq!(kept.answerable(false), 0, "not once its store has ended");
}

#[test]
fn left_is_what_answer_would_still_give_not_the_clears_filter() {
    // A trusted one the clear missed (put back after it, as a broken
    // clear would leave it) is counted, by `answer`'s own predicate.
    let kept: KeptSignIns<TestSpace, TestStore, &str> = KeptSignIns::new();
    kept.keep(trusted_key(1), "one");
    kept.forget(true);
    kept.all.borrow_mut().push((trusted_key(3), "missed"));
    assert_eq!(kept.answerable(true), 1);
    assert_eq!(kept.answer(&trusted_key(3), |_| false), Some("missed"), "control: answer gives it too");
}
```

## The link text kept for a link opened behind

On Linux the anchoring script's report of a link's text is kept until
the link's row is made (`take_link_title`, D218). Taking it clears it,
so a second link to the same address that the script didn't report
gets no stale text; a report for another address, or from another view
(another page, or an earlier view of the same page), isn't the link's,
and stays for its own. This fails if the take only reads, gives one
link's text to another address, or gives one view's text to a lane
opened behind another view (the review of W2 task 5).

```rust
#[test]
fn a_links_text_is_taken_once_and_only_for_its_own_address_and_view() {
    let view = |page: &str, gen| ViewKey { page: page.into(), gen };
    note_link_title(&view("e1", 1), "https://a.example/", "Alpha");
    assert_eq!(take_link_title(&view("e1", 1), "https://b.example/"), "", "another address gets nothing");
    assert_eq!(take_link_title(&view("e2", 1), "https://a.example/"), "", "another page's view gets nothing");
    assert_eq!(take_link_title(&view("e1", 2), "https://a.example/"), "", "a later view of the same page gets nothing");
    assert_eq!(take_link_title(&view("e1", 1), "https://a.example/"), "Alpha", "still kept for its own view and address");
    assert_eq!(take_link_title(&view("e1", 1), "https://a.example/"), "", "taken once");
}
```

## The Markdown viewer's readers

Each view's reader (`Reader`, "One reader per view") holds only its own
view: a held read stalls the jobs behind it in that view and no other.
Each test holds a reader on a job that waits for a word from the test,
as a read from a mount that has stopped answering would. `ran` is a job
that says whether it ran on a reader's thread; `held` one that holds its
thread until told. `threads` starts real threads, `told_threads` real
threads that say when they have ended (one test uses it), and
`no_threads` can start none.

```rust
type Said = std::sync::mpsc::Receiver<bool>;

const WAIT: std::time::Duration = std::time::Duration::from_secs(5);

fn ran() -> (MarkdownJob, Said) {
    let (say, said) = std::sync::mpsc::channel();
    (Box::new(move |read| say.send(read).unwrap()), said)
}

fn held() -> (MarkdownJob, std::sync::mpsc::Sender<()>, Said) {
    let (go, wait) = std::sync::mpsc::channel::<()>();
    let (say, said) = std::sync::mpsc::channel();
    let job: MarkdownJob = Box::new(move |read| {
        say.send(read).unwrap();
        let _ = wait.recv();
    });
    (job, go, said)
}

fn threads(work: Box<dyn FnOnce() + Send>) -> std::io::Result<()> {
    std::thread::Builder::new().spawn(work).map(drop)
}

static ENDED: std::sync::Mutex<Option<std::sync::mpsc::Sender<()>>> = std::sync::Mutex::new(None);

fn told_threads(work: Box<dyn FnOnce() + Send>) -> std::io::Result<()> {
    let ended = ENDED.lock().unwrap().clone();
    std::thread::Builder::new()
        .spawn(move || {
            work();
            if let Some(ended) = ended {
                let _ = ended.send(());
            }
        })
        .map(drop)
}

fn no_threads(_: Box<dyn FnOnce() + Send>) -> std::io::Result<()> {
    Err(std::io::Error::other("no threads"))
}
```

One view's held reader holds no other view: a second view's job runs at
once on its own thread, while the first view's later job waits behind
its held read, and runs, on its thread, once the read returns. No time
passes in this test that any rule measures: there is none.

```rust
#[test]
fn a_held_reader_stalls_only_its_own_view() {
    let (a, b) = (Reader::new(threads), Reader::new(threads));
    let (hold, go, holding) = held();
    a.run(hold);
    assert_eq!(holding.recv_timeout(WAIT), Ok(true), "a's read is under way");
    let (a_later, a_later_ran) = ran();
    a.run(a_later);
    let (b_page, b_page_ran) = ran();
    b.run(b_page);
    assert_eq!(b_page_ran.recv_timeout(WAIT), Ok(true), "b is answered on its own thread");
    assert!(a_later_ran.try_recv().is_err(), "a's later job waits behind a's held read");
    go.send(()).unwrap();
    assert_eq!(a_later_ran.recv_timeout(WAIT), Ok(true), "and runs once it returns");
}
```

A view whose thread can't be started has its jobs answered at once, as
busy, off any thread, and with no panic; the next view starts its own.

```rust
#[test]
fn a_reader_that_cannot_start_answers_at_once_and_the_next_view_tries_again() {
    let failed = Reader::new(no_threads);
    for _ in 0..2 {
        let (job, job_ran) = ran();
        failed.run(job);
        assert_eq!(job_ran.try_recv(), Ok(false), "answered at once, as busy");
    }
    let next = Reader::new(threads);
    let (job, job_ran) = ran();
    next.run(job);
    assert_eq!(job_ran.recv_timeout(WAIT), Ok(true));
}
```

Closing a view's reader (dropping its `MarkdownReader`) answers any job
that comes after at once, as busy, and ends its thread once the read
under way returns, and not before: a thread in the middle of a read
stays until the read returns.

```rust
#[test]
fn a_closed_reader_ends_once_its_read_returns() {
    let (ended, end) = std::sync::mpsc::channel();
    *ENDED.lock().unwrap() = Some(ended);
    let reader = MarkdownReader(Reader::new(told_threads));
    let handler = reader.0.clone();
    let (hold, go, holding) = held();
    handler.run(hold);
    assert_eq!(holding.recv_timeout(WAIT), Ok(true));
    drop(reader);
    let (after, after_ran) = ran();
    handler.run(after);
    assert_eq!(after_ran.try_recv(), Ok(false), "a job after the view closed is answered at once");
    assert!(end.try_recv().is_err(), "the thread stays while its read is under way");
    go.send(()).unwrap();
    assert_eq!(end.recv_timeout(WAIT), Ok(()), "and ends once it returns");
}
```

## A Markdown page's Save As

A Markdown page's text saved where the user chose (`save_as`) is
written all or nothing, the file the page opened included and through a
symbolic link to its target, with the permission bits of the file it replaces or else the original's, read from
the file afresh when the file isn't being edited, and always ends. Each
test has a folder of its own (`Folder`, above). `listing` is a folder's
names, hidden ones included, sorted.

```rust
fn listing(folder: &Path) -> Vec<String> {
    let mut names: Vec<String> = std::fs::read_dir(folder).unwrap().map(|e| e.unwrap().file_name().to_string_lossy().into_owned()).collect();
    names.sort();
    names
}

fn reach_of(path: &Path) -> viewer::markdown::Reach {
    viewer::markdown::Reach::of(url::Url::from_file_path(path).unwrap().as_str()).unwrap()
}
```

A write that fails halfway (a full disk, played by a writer that writes
half and then errs) leaves the folder as it was: a file under the chosen
name keeps its bytes, an absent one stays absent, and no hidden file is
left. A write that succeeds replaces the file under the name, whole.
Fails where the bytes are written straight to the chosen name, or where
the hidden file is not deleted.

```rust
#[test]
fn a_failed_write_leaves_the_chosen_file_as_it_was() {
    let half = |file: &mut std::fs::File| {
        use std::io::Write as _;
        file.write_all(b"# Half")?;
        Err(std::io::Error::other("disk full"))
    };
    let folder = Folder::with("write-fails", &[]);
    assert!(write_replacing(&folder.0.join("notes.md"), Bits::Exact(0o644), half).is_err());
    assert_eq!(listing(&folder.0), Vec::<String>::new(), "nothing is left");
    std::fs::write(folder.0.join("notes.md"), b"# Old\n").unwrap();
    assert!(write_replacing(&folder.0.join("notes.md"), Bits::Exact(0o644), half).is_err());
    assert_eq!(listing(&folder.0), ["notes.md"]);
    assert_eq!(std::fs::read(folder.0.join("notes.md")).unwrap(), b"# Old\n", "the file under the name is as it was");
    let written = write_replacing(&folder.0.join("notes.md"), Bits::Exact(0o644), |file| {
        use std::io::Write as _;
        file.write_all(b"# Whole\n")
    });
    assert_eq!(written, Ok(8));
    assert_eq!(listing(&folder.0), ["notes.md"]);
    assert_eq!(std::fs::read(folder.0.join("notes.md")).unwrap(), b"# Whole\n", "replaced, whole");
}
```

A writer that panics leaves nothing either (the hidden file is deleted
on the way out), and a save whose work panics ends with an error, never
without an answer.

```rust
#[test]
fn a_panicking_write_leaves_no_file_and_its_save_ends() {
    let folder = Folder::with("write-panics", &[]);
    let path = folder.0.join("notes.md");
    let ended = unpanicked(|| write_replacing(&path, Bits::Exact(0o644), |_| panic!("the write")));
    assert_eq!(ended, Err("The save stopped.".to_string()));
    assert_eq!(listing(&folder.0), Vec::<String>::new());
}
```

Save As replaces the file the page opened (D285): the same path, a path
through a symbolically linked folder and a hard link to it are each
written with the new text, whole, and nothing hidden is left beside it. A
hard link chosen is replaced under its own name, so the original's name
keeps the old text: the safe save's known limit. A different file and a
new name beside the original are written, and leave the original as it
was. Fails if the opened file is refused, or if a hard link's other name
is changed in place (a write that isn't the rename).

```rust
#[test]
fn save_as_replaces_the_file_the_page_opened() {
    let notes = Folder::with("replaced", &["notes.md"]);
    let file = notes.0.join("notes.md");
    let reach = reach_of(&file);
    let elsewhere = Folder::with("replaced-links", &[]);
    std::os::unix::fs::symlink(&notes.0, elsewhere.0.join("folder")).unwrap();
    for (i, same) in [file.clone(), elsewhere.0.join("folder").join("notes.md")].into_iter().enumerate() {
        std::fs::write(&file, b"# One\r\n").unwrap();
        let text = format!("# Two {i}\n");
        assert_eq!(save_to(&same, SaveText::Edited(text.clone().into_bytes()), &reach), Ok(8), "{same:?}");
        assert_eq!(std::fs::read(&file).unwrap(), text.as_bytes(), "the opened file holds the new text ({same:?})");
    }
    assert_eq!(listing(&notes.0), ["notes.md"], "nothing hidden is left beside it");
    std::fs::write(&file, b"# One\r\n").unwrap();
    std::fs::hard_link(&file, elsewhere.0.join("hard.md")).unwrap();
    assert_eq!(save_to(&elsewhere.0.join("hard.md"), SaveText::Edited(b"# Hard\n".to_vec()), &reach), Ok(7));
    assert_eq!(std::fs::read(elsewhere.0.join("hard.md")).unwrap(), b"# Hard\n", "the name chosen is replaced");
    assert_eq!(std::fs::read(&file).unwrap(), b"# One\r\n", "the other hard link keeps the old text");
    let edited = || SaveText::Edited(b"# New\n".to_vec());
    assert_eq!(save_to(&notes.0.join("other.md"), edited(), &reach), Ok(6), "a new name beside it");
    assert_eq!(std::fs::read(notes.0.join("other.md")).unwrap(), b"# New\n");
    assert_eq!(std::fs::read(&file).unwrap(), b"# One\r\n", "and the original as it was");
    let new = viewer::markdown::Reach::new_document();
    assert_eq!(save_to(&notes.0.join("Untitled.md"), edited(), &new), Ok(6), "a new document's save");
}
```

A symbolic link chosen is written through (D292): the link stays a link,
to the same file, and that file holds the new text with its own
permission bits; a link of links, a relative link and a link to nothing
(whose file the save makes) are followed the same way, and a loop of
links writes nothing. Fails if the rename replaces the link with a plain
file, if a relative link is read from the wrong folder, or if a loop
spins or writes.

```rust
#[test]
fn save_as_over_a_symbolic_link_writes_its_target() {
    use std::os::unix::fs::{symlink, PermissionsExt as _};
    let notes = Folder::with("link-target", &["notes.md"]);
    let file = notes.0.join("notes.md");
    std::fs::write(&file, b"# One\n").unwrap();
    std::fs::set_permissions(&file, std::fs::Permissions::from_mode(0o640)).unwrap();
    let links = Folder::with("link-names", &[]);
    let link = links.0.join("link.md");
    symlink(&file, &link).unwrap();
    symlink("link.md", links.0.join("again.md")).unwrap();
    let is_link = |p: &Path| std::fs::symlink_metadata(p).unwrap().file_type().is_symlink();
    let mode = |p: &Path| std::fs::metadata(p).unwrap().permissions().mode() & 0o777;
    for (chosen, text) in [(&link, b"# Two\n"), (&links.0.join("again.md"), b"# Six\n")] {
        assert_eq!(save_to(chosen, SaveText::Edited(text.to_vec()), &reach_of(&link)), Ok(6), "{chosen:?}");
        assert!(is_link(&link), "the link is still a link ({chosen:?})");
        assert_eq!(std::fs::read_link(&link).unwrap(), file, "to the same file");
        assert_eq!(std::fs::read(&file).unwrap(), text, "whose text is new");
        assert_eq!(mode(&file), 0o640, "with its own permission bits");
    }
    assert_eq!(listing(&notes.0), ["notes.md"], "nothing hidden is left beside the target");
    assert_eq!(listing(&links.0), ["again.md", "link.md"], "nor beside the links");
    symlink("gone.md", links.0.join("dangling.md")).unwrap();
    assert_eq!(save_to(&links.0.join("dangling.md"), SaveText::Edited(b"# Made\n".to_vec()), &reach_of(&file)), Ok(7));
    assert!(is_link(&links.0.join("dangling.md")));
    assert_eq!(std::fs::read(links.0.join("gone.md")).unwrap(), b"# Made\n", "a link to nothing makes its file");
    symlink("loop-b.md", links.0.join("loop-a.md")).unwrap();
    symlink("loop-a.md", links.0.join("loop-b.md")).unwrap();
    assert!(save_to(&links.0.join("loop-a.md"), SaveText::Edited(b"# No\n".to_vec()), &reach_of(&file)).is_err());
    assert_eq!(listing(&links.0), ["again.md", "dangling.md", "gone.md", "link.md", "loop-a.md", "loop-b.md"], "a loop writes nothing");
}
```

A new document has no original: its save is made as any new file is,
whatever is at the name its reach gives it (`/Untitled.md`). A file's
page has its file as its original. Fails if a new document's save looks
at `/Untitled.md` for its permission bits (the W5 review's finding 4).

```rust
#[test]
fn a_new_document_has_no_original() {
    let notes = Folder::with("original", &["notes.md"]);
    let file = notes.0.join("notes.md");
    assert_eq!(original(&reach_of(&file)), Some(file.as_path()));
    assert_eq!(original(&viewer::markdown::Reach::new_document()), None);
}
```

The file's own text, saved while it isn't being edited, is read for the
save: a change to the file shows in the next save. A new file has the
original's permission bits, a private note's 0600 as its own, not a new
file's default; a file replaced keeps its own (0644 here). Fails if the
copy of a 0600 file is readable by others (L2), or if a replaced file
takes the original's bits. The opened file, saved over, keeps its own.

```rust
#[test]
fn a_files_save_reads_it_afresh_with_its_permissions() {
    use std::os::unix::fs::PermissionsExt as _;
    let notes = Folder::with("notes", &["notes.md"]);
    let file = notes.0.join("notes.md");
    std::fs::write(&file, b"# One\r\n").unwrap();
    std::fs::set_permissions(&file, std::fs::Permissions::from_mode(0o600)).unwrap();
    let reach = reach_of(&file);
    let out = Folder::with("saved", &[]);
    let mode = |p: &Path| std::fs::metadata(p).unwrap().permissions().mode() & 0o777;
    let first = out.0.join("notes.md");
    assert_eq!(save_to(&first, SaveText::File, &reach), Ok(7));
    assert_eq!(std::fs::read(&first).unwrap(), b"# One\r\n");
    assert_eq!(mode(&first), 0o600, "a private note stays private");
    std::fs::write(&file, b"# Two\r\n").unwrap();
    let kept = out.0.join("kept.md");
    std::fs::write(&kept, b"old").unwrap();
    std::fs::set_permissions(&kept, std::fs::Permissions::from_mode(0o644)).unwrap();
    assert_eq!(save_to(&kept, SaveText::File, &reach), Ok(7));
    assert_eq!(std::fs::read(&kept).unwrap(), b"# Two\r\n", "the file as it is now");
    assert_eq!(mode(&kept), 0o644, "a file replaced keeps its own bits");
    assert_eq!(save_to(&first, SaveText::Edited(b"# Three\n".to_vec()), &reach), Ok(8));
    assert_eq!(std::fs::read(&first).unwrap(), b"# Three\n");
    assert_eq!(listing(&out.0), ["kept.md", "notes.md"], "nothing hidden left");
    assert_eq!(std::fs::read(&file).unwrap(), b"# Two\r\n", "the original is as it was");
    assert_eq!(save_to(&file, SaveText::Edited(b"# Four\n".to_vec()), &reach), Ok(7));
    assert_eq!(std::fs::read(&file).unwrap(), b"# Four\n");
    assert_eq!(mode(&file), 0o600, "the opened file, replaced, keeps its own bits");
    assert_eq!(listing(&notes.0), ["notes.md"]);
}
```

A new name is a new file, whatever the original's bits: from a 0666 or
0777 original (a USB stick's, a network share's), it is no more than
0666 narrowed by the mask, never world-writable or executable where the
mask would forbid it. Fails if the original's bits are set exactly on a
new file.

The bits kept are set exactly, not narrowed by the process's mask: a
0664 or 0666 file replaced keeps its group's and others' write bits,
and a read-only file (0444) in a writable folder is replaced, after the
panel's warning, and stays read-only. A brand-new file with no original
to copy is made as any new file is: no more than 0666, and what the mask
allows (here at most the mask's complement). Fails, under any mask that
takes write from the group or others (the usual 022), if the kept bits go
only through the open's mode.

```rust
#[test]
fn the_bits_kept_are_set_exactly_not_narrowed_by_the_mask() {
    use std::os::unix::fs::PermissionsExt as _;
    let folder = Folder::with("exact-bits", &[]);
    let mode = |p: &Path| std::fs::metadata(p).unwrap().permissions().mode() & 0o777;
    let new = viewer::markdown::Reach::new_document();
    for bits in [0o664, 0o666, 0o444] {
        let file = folder.0.join(format!("bits-{bits:o}.md"));
        std::fs::write(&file, b"old").unwrap();
        std::fs::set_permissions(&file, std::fs::Permissions::from_mode(bits)).unwrap();
        assert_eq!(save_to(&file, SaveText::Edited(b"# New\n".to_vec()), &new), Ok(6), "{bits:o}");
        assert_eq!(std::fs::read(&file).unwrap(), b"# New\n");
        assert_eq!(mode(&file), bits, "replaced, its bits kept exactly ({bits:o})");
    }
    let fresh = folder.0.join("fresh.md");
    assert_eq!(save_to(&fresh, SaveText::Edited(b"# New\n".to_vec()), &new), Ok(6));
    let mask = {
        let probe = folder.0.join("probe");
        std::fs::OpenOptions::new().write(true).create_new(true).open(&probe).unwrap();
        0o666 & !mode(&probe)
    };
    assert_eq!(mode(&fresh), 0o666 & !mask, "a brand-new file is 0666 narrowed by the mask");
    for bits in [0o666, 0o777] {
        let open = folder.0.join(format!("open-{bits:o}.md"));
        std::fs::write(&open, b"# Open\n").unwrap();
        std::fs::set_permissions(&open, std::fs::Permissions::from_mode(bits)).unwrap();
        let copy = folder.0.join(format!("copy-{bits:o}.md"));
        assert_eq!(save_to(&copy, SaveText::Edited(b"# New\n".to_vec()), &reach_of(&open)), Ok(6), "{bits:o}");
        assert_eq!(mode(&copy), 0o666 & !mask, "a new file from a {bits:o} original is a new file, narrowed by the mask");
        std::fs::remove_file(&copy).unwrap();
        std::fs::remove_file(&open).unwrap();
    }
    assert_eq!(listing(&folder.0), ["bits-444.md", "bits-664.md", "bits-666.md", "fresh.md", "probe"], "nothing hidden left");
}
```

A web page's `file:` link report (`W`, then the page's origin, the
page's address, `1` or `0` for a new lane, how it was clicked, and the
link's address, each after a tab) reads only in that form; the link's
address may hold tabs of its own, being last. How it was clicked is the
button (`p`, `m` or `k`) and then `c` for Ctrl and `m` for ⌘, in that
order. Fails if a field is read out of place, a button or modifier is
misread, or a malformed report is taken.

```rust
#[test]
fn a_web_file_link_report_reads_only_in_its_form() {
    use mako::ui::{Button, Mods};
    let link = web_file_link("W\thttps://x.test\thttps://x.test/a\t1\tk\tfile:///tmp/a\tb").expect("a report");
    assert_eq!(
        link,
        WebFileLink {
            url: "file:///tmp/a\tb".into(),
            origin: "https://x.test".into(),
            page: "https://x.test/a".into(),
            new_lane: true,
            button: Button::Keyboard,
            mods: Mods::default(),
        }
    );
    let pressed = web_file_link("W\tnull\thttps://x.test/\t0\tp\tfile:///x").expect("a report");
    assert!(!pressed.new_lane && pressed.button == Button::Left && pressed.mods == Mods::default() && pressed.origin == "null");
    let how = |how: &str| web_file_link(&format!("W\thttps://x.test\thttps://x.test/\t0\t{how}\tfile:///x")).map(|l| (l.button, l.mods));
    let (ctrl, command) = (Mods { ctrl: true, ..Mods::default() }, Mods { command: true, ..Mods::default() });
    assert_eq!(how("m"), Some((Button::Middle, Mods::default())));
    assert_eq!(how("pc"), Some((Button::Left, ctrl)));
    assert_eq!(how("pm"), Some((Button::Left, command)));
    assert_eq!(how("kc"), Some((Button::Keyboard, ctrl)));
    assert_eq!(how("pcm"), Some((Button::Left, Mods { ctrl: true, command: true, ..Mods::default() })));
    for bad in [
        "W\thttps://x.test\t1\tfile:///x",
        "W\thttps://x.test\thttps://x.test/\t2\tp\tfile:///x",
        "W\thttps://x.test\thttps://x.test/\t1\tq\tfile:///x",
        "W\thttps://x.test\thttps://x.test/\t1\t\tfile:///x",
        "W\thttps://x.test\thttps://x.test/\t1\tpmc\tfile:///x",
        "W\thttps://x.test\thttps://x.test/\t1\tps\tfile:///x",
        "W\thttps://x.test\thttps://x.test/\t1\tpcc\tfile:///x",
        "L\thttps://x.test\thttps://x.test/\t1\tp\tfile:///x",
        "",
    ] {
        assert_eq!(web_file_link(bad), None, "{bad:?}");
    }
}
```
