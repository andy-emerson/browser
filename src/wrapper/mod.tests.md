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

The pane shows each page's icon as a `data:` image (D170, M5 part 2 T8),
so its policy allows images from `data:` addresses, and from nowhere
else; every other bundled page still allows no image at all, and every
policy starts from `default-src 'none'`. Written before the code (T8).
This fails if the pane can't show a `data:` image, if it may load an
image from anywhere else (`*`, a scheme, a host), or if another page is
given images too.

```rust
#[test]
fn the_pane_alone_may_show_images_and_only_from_data_addresses() {
    let csp = |path: &str| bundled(path).map(|(_, _, csp)| csp.to_string()).unwrap_or_default();
    let images = |csp: &str| -> Option<Vec<String>> {
        csp.split(';').map(str::trim).find_map(|d| d.strip_prefix("img-src ").map(|s| s.split_whitespace().map(str::to_string).collect()))
    };
    let pane = csp(PANE_PAGE);
    assert!(pane.starts_with("default-src 'none';"), "{pane}");
    assert_eq!(images(&pane), Some(vec!["data:".to_string()]), "{pane}");
    for page in [BAR_PAGE, LAUNCHER_PAGE, TERMINAL_PAGE, ERROR_PAGE, EDITOR_PAGE, "/terminal/xterm.js"] {
        let other = csp(page);
        assert!(other.starts_with("default-src 'none';"), "{page}: {other}");
        assert_eq!(images(&other), None, "{page}: {other}");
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
    assert!(in_downloads_folder(&mut path));
    assert_eq!(path, chosen.0.join("report.pdf"));
    let mut path = wry.join("taken.txt");
    assert!(in_downloads_folder(&mut path));
    assert_eq!(path, chosen.0.join("taken (1).txt"), "numbered in the chosen folder");

    let gone = chosen.0.join("unplugged");
    set_downloads_folder(Some(gone.clone()));
    let mut path = wry.join("report.pdf");
    assert!(in_downloads_folder(&mut path), "a download still goes somewhere");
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

## A Markdown page's download

A Markdown page's text downloaded (W5 task 3, `save_download`) is
written all or nothing, under a name nothing already has, with the
original's permission bits, read from the file afresh when the file isn't
being edited, and always ends. Each test has a folder of its own
(`Folder`, above). `listing` is a folder's names, hidden ones included,
sorted.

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
half and then errs) leaves nothing in the folder: no file under the
name, numbered or not, and no hidden file either. A write that succeeds
leaves exactly the named file, whole. Fails where the bytes are written
straight to the final name (the review of 9368b3c, M1: a truncated
`notes.md` was left), or where the hidden file is not deleted.

```rust
#[test]
fn a_failed_write_leaves_no_file() {
    let folder = Folder::with("write-fails", &[]);
    let failed = write_new(&folder.0, OsStr::new("notes.md"), 0o644, |file| {
        use std::io::Write as _;
        file.write_all(b"# Half")?;
        Err(std::io::Error::other("disk full"))
    });
    assert!(failed.is_err());
    assert_eq!(listing(&folder.0), Vec::<String>::new(), "nothing is left");
    let written = write_new(&folder.0, OsStr::new("notes.md"), 0o644, |file| {
        use std::io::Write as _;
        file.write_all(b"# Whole\n")
    });
    assert_eq!(written, Ok((folder.0.join("notes.md"), 8, Move::Rename)));
    assert_eq!(listing(&folder.0), ["notes.md"]);
    assert_eq!(std::fs::read(folder.0.join("notes.md")).unwrap(), b"# Whole\n");
}
```

A writer that panics leaves nothing either (the hidden file is deleted
on the way out), and a download whose work panics ends with an error,
never without an answer (L5: a job that panicked left its download
"started" for good).

```rust
#[test]
fn a_panicking_write_leaves_no_file_and_its_download_ends() {
    let folder = Folder::with("write-panics", &[]);
    let path = folder.0.clone();
    let ended = unpanicked(|| write_new(&path, OsStr::new("notes.md"), 0o644, |_| panic!("the write")));
    assert_eq!(ended, Err("The download stopped.".to_string()));
    assert_eq!(listing(&folder.0), Vec::<String>::new());
}
```

The move to the final name writes over no file already there, by each
of its three ways (`Move`), each tried first as on a file system without
the ones before it: a name taken is refused as `AlreadyExists`, and the
file there and the one to move are both as they were, the folder holding
nothing more; a free name is taken, the old name is gone, and the move
says which way it took. And a placeholder made for a rename that then
fails (its source gone) is removed. Fails if a way is a plain rename,
which replaces, if the placeholder way writes over a taken name, or if
a failed rename leaves its placeholder. It doesn't reach the moment
between the placeholder and its rename, when another program could
write the name.

```rust
#[test]
fn the_move_to_the_name_never_writes_over_a_file() {
    for first in [Move::Rename, Move::Link, Move::Reserve] {
        let folder = Folder::with(&format!("no-replace-{first:?}"), &["taken.md", "part"]);
        std::fs::write(folder.0.join("taken.md"), b"mine\n").unwrap();
        std::fs::write(folder.0.join("part"), b"moved\n").unwrap();
        let e = move_from(&folder.0.join("part"), &folder.0.join("taken.md"), first).unwrap_err();
        assert_eq!(e.kind(), std::io::ErrorKind::AlreadyExists, "{first:?}");
        assert_eq!(std::fs::read(folder.0.join("taken.md")).unwrap(), b"mine\n", "{first:?}");
        assert_eq!(listing(&folder.0), ["part", "taken.md"], "{first:?}");
        assert_eq!(move_from(&folder.0.join("part"), &folder.0.join("free.md"), first).unwrap(), first);
        assert_eq!(listing(&folder.0), ["free.md", "taken.md"], "{first:?}: under the free name, the old name gone");
        assert_eq!(std::fs::read(folder.0.join("free.md")).unwrap(), b"moved\n", "{first:?}");
    }
    let folder = Folder::with("reserve-fails", &[]);
    assert!(reserve_new(&folder.0.join("gone"), &folder.0.join("notes.md")).is_err());
    assert_eq!(listing(&folder.0), Vec::<String>::new(), "a failed rename removes its placeholder");
}
```

A whole download by the placeholder way, the name taken, is numbered
and written whole, with nothing hidden left. And a move that leaves the
hidden file under its old name too (a link whose removal of the old name
failed, played by a move that only links) leaves no hidden file:
`write_new` removes it, where the second try at removing it succeeds,
as here. Fails if `write_new` lets the hidden file go on the move's word
alone (the review of 9096025).

```rust
#[test]
fn a_download_by_any_move_leaves_no_hidden_file() {
    let write = |file: &mut std::fs::File| {
        use std::io::Write as _;
        file.write_all(b"# Whole\n")
    };
    let folder = Folder::with("by-reserve", &["notes.md"]);
    let written = write_new_by(&folder.0, OsStr::new("notes.md"), 0o644, write, |f, t| move_from(f, t, Move::Reserve));
    assert_eq!(written, Ok((folder.0.join("notes (1).md"), 8, Move::Reserve)));
    assert_eq!(listing(&folder.0), ["notes (1).md", "notes.md"]);
    assert_eq!(std::fs::read(folder.0.join("notes (1).md")).unwrap(), b"# Whole\n");
    let folder = Folder::with("link-kept", &[]);
    let written = write_new_by(&folder.0, OsStr::new("notes.md"), 0o644, write, |f, t| std::fs::hard_link(f, t).map(|()| Move::Link));
    assert_eq!(written, Ok((folder.0.join("notes.md"), 8, Move::Link)));
    assert_eq!(listing(&folder.0), ["notes.md"], "the hidden file is removed");
    assert_eq!(std::fs::read(folder.0.join("notes.md")).unwrap(), b"# Whole\n");
}
```

A broken link named as the file takes the name: the download is
numbered past it, and written. Fails if the name is judged free by
following the link (`exists`), which numbered nothing and then failed
every try (the review's L1).

```rust
#[test]
fn a_broken_link_under_the_name_is_numbered_past() {
    let folder = Folder::with("broken-link", &[]);
    std::os::unix::fs::symlink(folder.0.join("gone.md"), folder.0.join("notes.md")).unwrap();
    assert_eq!(numbered(&folder.0, OsStr::new("notes.md")), folder.0.join("notes (1).md"));
    let written = write_new(&folder.0, OsStr::new("notes.md"), 0o644, |file| {
        use std::io::Write as _;
        file.write_all(b"x")
    });
    assert_eq!(written, Ok((folder.0.join("notes (1).md"), 1, Move::Rename)));
}
```

A new document has no original: its download is made as any new file
is, whatever is at the name its reach gives it (`/Untitled.md`). A
file's page has its file as its original. Fails if a new document's
download looks at `/Untitled.md` for its permission bits (the W5
review's finding 4).

```rust
#[test]
fn a_new_document_has_no_original() {
    let notes = Folder::with("original", &["notes.md"]);
    let file = notes.0.join("notes.md");
    assert_eq!(original(&reach_of(&file)), Some(file.as_path()));
    assert_eq!(original(&viewer::markdown::Reach::new_document()), None);
}
```

The file's own text, downloaded while it isn't being edited, is read for
the download: a change to the file shows in the next download. The copy
has the original's permission bits, a private note's 0600 as its own,
not a new file's default. With no downloads folder, the download fails
with a reason. Fails if the copy of a 0600 file is readable by others
(L2), or if the folder's absence is not an error (L4).

```rust
#[test]
fn a_files_download_reads_it_afresh_with_its_permissions() {
    use std::os::unix::fs::PermissionsExt as _;
    let notes = Folder::with("notes", &["notes.md"]);
    let file = notes.0.join("notes.md");
    std::fs::write(&file, b"# One\r\n").unwrap();
    std::fs::set_permissions(&file, std::fs::Permissions::from_mode(0o600)).unwrap();
    let reach = reach_of(&file);
    let out = Folder::with("downloads", &[]);
    let (first, n, _) = download(Some(&out.0), OsStr::new("notes.md"), DownloadText::File, &reach).unwrap();
    assert_eq!((std::fs::read(&first).unwrap(), n), (b"# One\r\n".to_vec(), 7));
    assert_eq!(std::fs::metadata(&first).unwrap().permissions().mode() & 0o777, 0o600, "a private note stays private");
    std::fs::write(&file, b"# Two\r\n").unwrap();
    let (second, _, _) = download(Some(&out.0), OsStr::new("notes.md"), DownloadText::File, &reach).unwrap();
    assert_eq!(second, out.0.join("notes (1).md"));
    assert_eq!(std::fs::read(&second).unwrap(), b"# Two\r\n", "the file as it is now");
    let (edited, _, _) = download(Some(&out.0), OsStr::new("notes.md"), DownloadText::Edited(b"# Three\n".to_vec()), &reach).unwrap();
    assert_eq!(std::fs::read(&edited).unwrap(), b"# Three\n");
    assert_eq!(std::fs::metadata(&edited).unwrap().permissions().mode() & 0o777, 0o600);
    assert!(download(None, OsStr::new("notes.md"), DownloadText::File, &reach).is_err(), "no downloads folder");
    assert_eq!(std::fs::read(&file).unwrap(), b"# Two\r\n", "the original is never written");
}
```

A web page's `file:` link report is heard by the platform only from a
view showing a web page, and only if it names that page, fragments
aside. Fails if a report from a frame (another address), a local or
blank page, or a page the view has left is heard, or the page's own
isn't.

```rust
#[test]
fn a_web_file_link_report_is_heard_only_from_the_page_shown() {
    let from = |page: &str| WebFileLink {
        url: "file:///tmp/a".into(),
        origin: "https://x.test".into(),
        page: page.into(),
        new_lane: false,
        button: mako::ui::Button::Left,
        mods: mako::ui::Mods::default(),
    };
    assert!(web_report_heard(&from("https://x.test/a?b"), "https://x.test/a?b#c"));
    assert!(web_report_heard(&from("http://x.test/"), "http://x.test/"));
    assert!(!web_report_heard(&from("https://x.test/frame"), "https://x.test/a"), "a frame's address");
    assert!(!web_report_heard(&from("https://x.test/a"), "https://x.test/b"), "a page the view left");
    assert!(!web_report_heard(&from("file:///tmp/p.html"), "file:///tmp/p.html"), "a local page");
    assert!(!web_report_heard(&from("about:blank"), "about:blank"));
    assert!(!web_report_heard(&from(""), ""), "no address");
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
