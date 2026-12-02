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
folder, and the kept sign-ins' rule (below).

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
    let carried = |items: &[&str], from_view| Carried { items: items.iter().map(|i| i.to_string()).collect(), from_view };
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
    for page in [BAR_PAGE, LAUNCHER_PAGE, TERMINAL_PAGE, ERROR_PAGE, "/terminal/xterm.js"] {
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

## The Markdown viewer's workers

`MarkdownPool` never makes a job wait behind workers that may never come
back (`markdown_worker`). Each test holds its workers on jobs that wait
for a word from the test, as a read from a mount that has stopped
answering would hold them. `pool` starts one with real threads; `ran`
is a job that says whether it ran on a worker; `held` one that holds its
worker until told.

```rust
type Said = std::sync::mpsc::Receiver<bool>;

fn pool(workers: usize, queue: usize, stuck_ms: u64) -> MarkdownPool {
    MarkdownPool::start(workers, queue, stuck_ms, &|_, work| {
        std::thread::Builder::new().spawn(work).map(drop)
    })
    .expect("the workers start")
}

fn ran() -> (MarkdownJob, Said) {
    let (say, said) = std::sync::mpsc::channel();
    (Box::new(move |worker| say.send(worker).unwrap()), said)
}

fn held() -> (MarkdownJob, std::sync::mpsc::Sender<()>, Said) {
    let (go, wait) = std::sync::mpsc::channel::<()>();
    let (say, said) = std::sync::mpsc::channel();
    let job: MarkdownJob = Box::new(move |worker| {
        say.send(worker).unwrap();
        let _ = wait.recv();
    });
    (job, go, said)
}

fn now_busy(submitted: Submitted) -> Vec<MarkdownJob> {
    match submitted {
        Submitted::Busy(now) => now,
        Submitted::Queued => panic!("queued, not answered at once"),
        Submitted::Gone(_) => panic!("the pool is gone"),
    }
}

const WAIT: std::time::Duration = std::time::Duration::from_secs(5);
```

A full queue answers a new job at once, as busy; what was queued still
runs on a worker once one is free.

```rust
#[test]
fn a_full_queue_answers_at_once() {
    let pool = pool(1, 1, 60_000);
    let (hold, go, holding) = held();
    assert!(matches!(pool.submit(hold), Submitted::Queued));
    assert_eq!(holding.recv_timeout(WAIT), Ok(true));
    let (queued, queued_ran) = ran();
    assert!(matches!(pool.submit(queued), Submitted::Queued));
    let (over, over_ran) = ran();
    for job in now_busy(pool.submit(over)) {
        job(false);
    }
    assert_eq!(over_ran.try_recv(), Ok(false), "answered at once, off the workers");
    go.send(()).unwrap();
    assert_eq!(queued_ran.recv_timeout(WAIT), Ok(true));
}
```

When every worker has been held past the pool's limit, a new job is
answered at once, and so is every job queued behind them; while any
worker is free of that, jobs queue as before.

```rust
#[test]
fn stuck_workers_hold_no_one_else() {
    let pool = pool(2, 8, 100);
    let (hold1, go1, holding1) = held();
    let (hold2, go2, holding2) = held();
    assert!(matches!(pool.submit(hold1), Submitted::Queued));
    assert!(matches!(pool.submit(hold2), Submitted::Queued));
    assert_eq!((holding1.recv_timeout(WAIT), holding2.recv_timeout(WAIT)), (Ok(true), Ok(true)));
    let (early, early_ran) = ran();
    assert!(matches!(pool.submit(early), Submitted::Queued), "not stuck yet");
    std::thread::sleep(std::time::Duration::from_millis(250));
    let (late, late_ran) = ran();
    let now = now_busy(pool.submit(late));
    assert_eq!(now.len(), 2, "the queued job and the new one");
    for job in now {
        job(false);
    }
    assert_eq!((early_ran.try_recv(), late_ran.try_recv()), (Ok(false), Ok(false)));
    go1.send(()).unwrap();
    std::thread::sleep(std::time::Duration::from_millis(100));
    let (after, after_ran) = ran();
    assert!(matches!(pool.submit(after), Submitted::Queued), "a worker came back");
    assert_eq!(after_ran.recv_timeout(WAIT), Ok(true));
    go2.send(()).unwrap();
}
```

A pool whose workers couldn't start answers the job as busy and is tried
again for the next job, rather than kept as none; once one starts, jobs
run on it.

```rust
#[test]
fn a_pool_that_failed_to_start_is_tried_again() {
    let slot = std::sync::Mutex::new(None);
    let (first, first_ran) = ran();
    let failed = |_: usize, _: Box<dyn FnOnce() + Send>| Err(std::io::Error::other("no threads"));
    let now = submit_markdown(&slot, first, || MarkdownPool::start(2, 4, 60_000, &failed));
    assert_eq!(now.len(), 1);
    for job in now {
        job(false);
    }
    assert_eq!(first_ran.try_recv(), Ok(false));
    assert!(slot.lock().unwrap().is_none(), "nothing kept");
    let (second, second_ran) = ran();
    assert!(submit_markdown(&slot, second, || Some(pool(1, 4, 60_000))).is_empty());
    assert_eq!(second_ran.recv_timeout(WAIT), Ok(true));
}
```
