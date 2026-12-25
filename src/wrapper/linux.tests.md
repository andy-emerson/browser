# The Linux wrapper: tests

The tests of what the link menu's replacement (`replace_downloads`, under
"Downloading from the link menu") does to a menu, without a window or a
page: WebKitGTK's menus and items are plain objects, made here as WebKit
makes them, with its stock actions. What a chosen item does in the
browser, through WebKit's own menu, is the `link-menu-download`
scenario's (`tests/integration/run.py`). These tests are the body of the
`tests` module inside `wrapper::linux`, so `super::*` is this module,
private items included.

```rust
use super::*;
use std::sync::mpsc;
use std::sync::{Mutex, OnceLock};
use webkit2gtk::{ContextMenu, ContextMenuAction, ContextMenuExt, ContextMenuItem, ContextMenuItemExt};
```

## One thread for GTK

The bindings let GTK's objects be made only on the thread that set GTK up,
and each test runs on a thread of its own. So the tests hand their work to
one thread kept for it, which sets GTK up once. `cargo test` runs with no
display, where `gtk::init` fails after setting up all of GTK but the
display; the bindings are then told GTK is set up
(`gtk::set_initialized`), since nothing here draws. A test's failure on
that thread is handed back to the test, which fails with it.

```rust
type Job = Box<dyn FnOnce() + Send>;
type Done = mpsc::Sender<std::thread::Result<()>>;

fn on_gtk_thread(job: impl FnOnce() + Send + 'static) {
    static JOBS: OnceLock<Mutex<mpsc::Sender<(Job, Done)>>> = OnceLock::new();
    let jobs = JOBS.get_or_init(|| {
        let (send, receive) = mpsc::channel::<(Job, Done)>();
        std::thread::spawn(move || {
            if gtk::init().is_err() {
                unsafe { gtk::set_initialized() };
            }
            for (job, done) in receive {
                let _ = done.send(std::panic::catch_unwind(std::panic::AssertUnwindSafe(job)));
            }
        });
        Mutex::new(send)
    });
    let (done, result) = mpsc::channel();
    jobs.lock().unwrap().send((Box::new(job), done)).unwrap();
    if let Err(panic) = result.recv().unwrap() {
        std::panic::resume_unwind(panic);
    }
}
```

`menu_of` is a menu of WebKit's stock items, in order. `shape` is what a
menu holds, in order: each item's stock action, and for one of ours (a
`Custom` item) its action's name. `addresses` gives an address to each of
the given Download actions and none to the others. `chosen` collects the
addresses the replacements download, as `download` is called with them.

```rust
fn menu_of(actions: &[ContextMenuAction]) -> ContextMenu {
    let menu = ContextMenu::new();
    for &a in actions {
        menu.append(&ContextMenuItem::from_stock_action(a));
    }
    menu
}

fn shape(menu: &ContextMenu) -> Vec<(ContextMenuAction, Option<String>)> {
    menu.items()
        .iter()
        .map(|i| {
            let name = (i.stock_action() == ContextMenuAction::Custom).then(|| i.gaction().unwrap().name().to_string());
            (i.stock_action(), name)
        })
        .collect()
}

fn addresses(given: &'static [(ContextMenuAction, &'static str)]) -> impl Fn(ContextMenuAction) -> Option<String> {
    move |action| given.iter().find(|(a, _)| *a == action).map(|(_, s)| s.to_string())
}

type Chosen = Rc<RefCell<Vec<String>>>;

fn chosen() -> (Chosen, Rc<dyn Fn(String)>) {
    let got = Rc::new(RefCell::new(Vec::new()));
    let to = got.clone();
    (got, Rc::new(move |a| to.borrow_mut().push(a)))
}
```

## Each item downloads its own address

WebKitGTK files a menu's actions by name when it shows the menu, so two
items whose actions share a name both run the one filed last (B61, the
review of T22: over a link wrapping an image, Download Linked File
downloaded the image; the reviewer's probe showed it in WebKitGTK and that
distinct names fix it). So every replacement's action has a name of its
own. The control: choosing each replacement downloads its own address,
which holds by the action objects alone, whatever their names.

```rust
#[test]
fn each_replaced_item_has_an_action_of_its_own_name() {
    on_gtk_thread(|| {
        use ContextMenuAction::*;
        let menu = menu_of(&[OpenLink, DownloadLinkToDisk, CopyLinkToClipboard, OpenImageInNewWindow,
                             DownloadImageToDisk, DownloadVideoToDisk, DownloadAudioToDisk]);
        let (got, download) = chosen();
        replace_downloads(&menu, addresses(&[(DownloadLinkToDisk, "https://l.test/link"),
                                             (DownloadImageToDisk, "https://l.test/image"),
                                             (DownloadVideoToDisk, "https://l.test/video"),
                                             (DownloadAudioToDisk, "https://l.test/audio")]), download);
        let names: Vec<String> = shape(&menu).into_iter().filter_map(|(_, n)| n).collect();
        assert_eq!(names.len(), 4, "four replacements: {:?}", shape(&menu));
        let distinct: HashSet<&String> = names.iter().collect();
        assert_eq!(distinct.len(), 4, "each replacement's action has its own name: {names:?}");
        for item in menu.items().iter().filter(|i| i.stock_action() == Custom) {
            item.gaction().unwrap().activate(None);
        }
        assert_eq!(*got.borrow(), ["https://l.test/link", "https://l.test/image", "https://l.test/video",
                                   "https://l.test/audio"], "control: each downloads its own address");
    });
}
```

## Removed items don't move the rest

An item whose address can't be had is removed, with nothing in its place
(B61, the review of T22), so every later item is a place nearer the top
than it was. Each replacement still takes the place of the item it
replaces, among the rest in their order. Two removals ahead of a
replacement are needed to see it: a replacement put back one place too far
lands just after its own item, which is then removed, so one removal
alone leaves the order as it should be.

```rust
#[test]
fn a_replacement_takes_its_items_place_after_items_removed_above_it() {
    on_gtk_thread(|| {
        use ContextMenuAction::*;
        let menu = menu_of(&[DownloadLinkToDisk, DownloadImageToDisk, OpenLink, DownloadVideoToDisk,
                             CopyVideoLinkToClipboard, OpenVideoInNewWindow]);
        let (_, download) = chosen();
        replace_downloads(&menu, addresses(&[(DownloadVideoToDisk, "https://l.test/video")]), download);
        let actions: Vec<ContextMenuAction> = shape(&menu).into_iter().map(|(a, _)| a).collect();
        assert_eq!(actions, [OpenLink, Custom, CopyVideoLinkToClipboard, OpenVideoInNewWindow],
                   "the two without an address removed, the video's replaced in its place: {:?}", shape(&menu));
    });
}
```

## A dialog's words go into its view broken, and whole

The view's buffer is filled with a page's words broken into lines
(`fill_words`), with nothing cut: the words come already capped, and
the box may add its own in front (the leave question), which must not
push the end of the page's words out. A text buffer needs no display, so
this runs on the GTK thread. This fails if the buffer holds the words
unbroken, or with anything cut or changed besides the breaks.

```rust
#[test]
fn a_dialogs_words_go_into_its_view_broken_and_whole() {
    on_gtk_thread(|| {
        let buffer = gtk::TextBuffer::new(None::<&gtk::TextTagTable>);
        let page = crate::ui::dialog_text(&format!("{} {}", "w".repeat(150), "x/".repeat(2_000)));
        let words = format!("Are you sure you want to leave this page?\n\n{page}");
        fill_words(&buffer, &words);
        let (start, end) = buffer.bounds();
        let held = buffer.text(&start, &end, true).map(|t| t.to_string()).unwrap_or_default();
        assert_eq!(held, crate::ui::dialog_lines(&words));
        assert!(held.contains("w\nw"), "the words are broken in the view");
        assert_eq!(held.replace('\n', ""), words.replace('\n', ""), "and nothing is cut");
        assert!(held.replace('\n', "").ends_with(&page), "the page's own words are all there, to their end");
    });
}
```

## A key GTK reports is its chord (D166, M5 part 2 T4)

`chord_of` turns the key GTK reports (its keyval, its hardware keycode
and its modifier state) into the UI's `Chord`, which `ui::command` reads
(`linux.md`, "The keys"). A letter is its lower case, with Shift a
modifier of its own. Any ASCII character the layout gives is that
character (its keysym, as GTK's accelerators match), wherever its key
is: Dvorak's T (keycode 45) is T, and Dvorak's `,` (at the US W,
keycode 25) is `,`, so Ctrl+`,` there is no Close row (review round 3);
Shift+`[` is `{` with Shift, which no command uses. A character that
isn't ASCII (a Cyrillic or Greek letter) is the key at the same place on
a US keyboard, by its keycode, so Ctrl and the key where T is are New
row on a Cyrillic layout (round 2), and Cyrillic `т`, at the US N
(keycode 57), is N, not T. The key left of 1 (keycode 49) is `` ` `` by
its place, Shift or not, whatever the layout types there (`~` on a US
layout, `¬` on a UK one, `°` on a German one, `|` on an Italian one), so
Ctrl+Shift+`` ` `` is Open Terminal on each (`ui::command`). Shift+Tab, which X reports as `ISO_Left_Tab`, is Tab with Shift; Page
Up and Page Down, the keypad's too (without Num Lock), are those keys
(the way out of a terminal, G33); Alt
is GDK's Mod1 and Super is ⌘'s place (`command`); the modifiers that
don't change what a key is (Num Lock, Caps Lock, the pointer's buttons)
are left out. A key that is only a modifier, or none the commands use, is
none. GDK's keyval functions need no display. The keycodes are X's (the
evdev code plus 8): 28 is T, 34 is `[`, 46 is L. This fails if Ctrl+Shift+T
reads as anything but T with Ctrl and Shift, an ASCII character is read
by its key's US place (Dvorak's `,` as W), a Cyrillic letter isn't its
key's place, Ctrl+Shift+Tab isn't Tab, Ctrl+Page Down isn't Page Down, Num Lock
makes a key no command, or a lone modifier is a chord.

```rust
#[test]
fn a_gdk_key_is_its_chord() {
    use crate::ui::{Chord, Key, Mods};
    use gdk::keys::constants as keys;
    use gdk::ModifierType as M;
    let mods = |ctrl, shift, alt, command| Mods { ctrl, shift, alt, command };
    let cases = [
        (keys::t, 28, M::CONTROL_MASK, Some(Chord { key: Key::Char('t'), mods: mods(true, false, false, false) })),
        (keys::T, 28, M::CONTROL_MASK | M::SHIFT_MASK, Some(Chord { key: Key::Char('t'), mods: mods(true, true, false, false) })),
        (keys::t, 45, M::CONTROL_MASK, Some(Chord { key: Key::Char('t'), mods: mods(true, false, false, false) })),
        (keys::Cyrillic_ie, 28, M::CONTROL_MASK, Some(Chord { key: Key::Char('t'), mods: mods(true, false, false, false) })),
        (keys::Cyrillic_IE, 28, M::CONTROL_MASK | M::SHIFT_MASK, Some(Chord { key: Key::Char('t'), mods: mods(true, true, false, false) })),
        (keys::Cyrillic_de, 46, M::CONTROL_MASK, Some(Chord { key: Key::Char('l'), mods: mods(true, false, false, false) })),
        (keys::braceleft, 34, M::CONTROL_MASK | M::SHIFT_MASK, Some(Chord { key: Key::Char('{'), mods: mods(true, true, false, false) })),
        (keys::comma, 25, M::CONTROL_MASK, Some(Chord { key: Key::Char(','), mods: mods(true, false, false, false) })),
        (keys::Cyrillic_te, 57, M::CONTROL_MASK, Some(Chord { key: Key::Char('n'), mods: mods(true, false, false, false) })),
        (keys::Tab, 23, M::CONTROL_MASK, Some(Chord { key: Key::Tab, mods: mods(true, false, false, false) })),
        (keys::ISO_Left_Tab, 23, M::CONTROL_MASK | M::SHIFT_MASK, Some(Chord { key: Key::Tab, mods: mods(true, true, false, false) })),
        (keys::Escape, 9, M::empty(), Some(Chord { key: Key::Escape, mods: Mods::default() })),
        (keys::Left, 113, M::MOD1_MASK, Some(Chord { key: Key::Left, mods: mods(false, false, true, false) })),
        (keys::Right, 114, M::MOD1_MASK | M::MOD2_MASK, Some(Chord { key: Key::Right, mods: mods(false, false, true, false) })),
        (keys::Home, 110, M::MOD1_MASK | M::LOCK_MASK, Some(Chord { key: Key::Home, mods: mods(false, false, true, false) })),
        (keys::r, 27, M::CONTROL_MASK | M::BUTTON1_MASK, Some(Chord { key: Key::Char('r'), mods: mods(true, false, false, false) })),
        (keys::t, 28, M::SUPER_MASK, Some(Chord { key: Key::Char('t'), mods: mods(false, false, false, true) })),
        (keys::bracketleft, 34, M::CONTROL_MASK, Some(Chord { key: Key::Char('['), mods: mods(true, false, false, false) })),
        (keys::Page_Down, 117, M::CONTROL_MASK, Some(Chord { key: Key::PageDown, mods: mods(true, false, false, false) })),
        (keys::Page_Up, 112, M::CONTROL_MASK | M::MOD2_MASK, Some(Chord { key: Key::PageUp, mods: mods(true, false, false, false) })),
        (keys::KP_Page_Down, 89, M::CONTROL_MASK, Some(Chord { key: Key::PageDown, mods: mods(true, false, false, false) })),
        (keys::Control_L, 37, M::CONTROL_MASK, None),
        (keys::Shift_L, 50, M::empty(), None),
        (keys::F5, 71, M::empty(), None),
        (keys::grave, 49, M::CONTROL_MASK, Some(Chord { key: Key::Char('`'), mods: mods(true, false, false, false) })),
    ];
    for (keyval, keycode, state, want) in cases {
        assert_eq!(chord_of(keyval, keycode, state), want, "{keyval:?} {keycode} {state:?}");
    }
    let open_terminal = Some(Chord { key: Key::Char('`'), mods: mods(true, true, false, false) });
    for (layout, keyval) in [("US", keys::asciitilde), ("UK", keys::notsign), ("German", keys::degree), ("Italian", keys::bar)] {
        let chord = chord_of(keyval, 49, M::CONTROL_MASK | M::SHIFT_MASK);
        assert_eq!(chord, open_terminal, "{layout}: the key left of 1, by its place");
        assert_eq!(chord.and_then(|c| crate::ui::command(crate::ui::System::Linux, c)), Some(crate::ui::Command::OpenTerminal), "{layout}");
    }
    assert_eq!(chord_of(keys::asciitilde, 56, M::CONTROL_MASK | M::SHIFT_MASK).map(|c| c.key), Some(Key::Char('~')), "a ~ elsewhere is itself");
}
```

## The keys' hand-back follows the display

A key coming round is handed back to its view only on X11 (`linux.md`,
"The keys"): on Wayland GTK 3 gives a held key's repeats the time of the
last real key, so a repeat can't be told from WebKit's second pass of
it, and the hand-back is off; any other display, or none, is off too,
the old way. This fails if the hand-back is on anywhere but X11's
display.

```rust
#[test]
fn keys_are_handed_back_only_on_x11() {
    assert!(hands_back_keys("GdkX11Display"));
    for other in ["GdkWaylandDisplay", "GdkBroadwayDisplay", "", "GdkDisplay"] {
        assert!(!hands_back_keys(other), "{other}");
    }
}
```

## The Table card's picker shows its files in any case

The picker's filter for the Table card's extensions (`grid::TABLE_CARD`,
`.json` among them) lets a table or JSON file through whatever the case
of its extension, and nothing else (not `.jsonl` or `.ndjson`): GTK's own match, on a file's
display name, as the chooser asks it. This fails if a mixed-case name
(`Data.Csv`) is missed, as it was with only the lower- and upper-case
patterns.

```rust
#[test]
fn the_table_card_s_filter_shows_its_files_in_any_case() {
    on_gtk_thread(|| {
        let filter = only_these(mako::grid::TABLE_CARD);
        let shows = |name: &str| filter.filter(&gtk::FileFilterInfo::new(None, None, Some(name), None));
        for name in ["data.csv", "DATA.CSV", "Data.Csv", "t.PaRqUeT", "t.Pq", "t.Arrow", "t.IPC", "t.feather", "data.json", "Data.JSON"] {
            assert!(shows(name), "{name} is shown");
        }
        for name in ["data.jsonl", "data.ndjson", "data.csv.txt", "csv", "data.md", "data.cs"] {
            assert!(!shows(name), "{name} is not shown");
        }
    });
}
```

## A web page's file: link report

A web page's `file:` link report is heard by the platform only from a
view showing a web page, and only if it names that page, fragments
aside. Fails if a report from a frame (another address), a local or
blank page, or a page the view has left is heard, or the page's own
isn't.

```rust
#[test]
fn a_web_file_link_report_is_heard_only_from_the_page_shown() {
    let from = |page: &str| super::super::WebFileLink {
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

The page a report is checked against is the one shown, with
WebKitGTK's events in the order it sends them (probed; no `Started`
after `Redirected`): the address of a load asked for, a redirect's
target (of a load asked for or one the page started), a failed load,
and the old load's finish when a new one starts on an unfinished page
leave it the last committed page's; a commit makes it the new page's; a
change of the address with the view not loading (`pushState`, a failed
load's address going back) is taken, and one made while the page loads
with no navigation under way is heard too and taken once the view stops
loading. Fails if an address of a navigation that hasn't committed is
heard, or a `pushState` is lost.

```rust
#[test]
fn the_page_shown_is_the_committed_one_and_follows_pushstate() {
    use webkit2gtk::LoadEvent::{Committed, Finished, Redirected, Started};
    let pages = |a: &ShownAddress| a.pages().map(String::from).collect::<Vec<_>>();
    let mut a = ShownAddress::default();
    // A load the browser asks for, in WebKitGTK's order (probed): the
    // address moves at the request, with the view loading; Started comes
    // later; the address and Committed together.
    a.asked();
    a.moved("https://x.test/a", true);
    assert_eq!(pages(&a), [""], "the request's address isn't the page shown");
    a.load(Started, "https://x.test/a");
    a.load(Committed, "https://x.test/a");
    // pushState while the page still loads: heard, then the page shown.
    a.moved("https://x.test/a?early=1", true);
    assert_eq!(pages(&a), ["https://x.test/a", "https://x.test/a?early=1"]);
    a.load(Finished, "https://x.test/a?early=1");
    a.stopped();
    assert_eq!(pages(&a), ["https://x.test/a?early=1"]);
    a.moved("https://x.test/a?pushed=1", false);
    assert_eq!(pages(&a), ["https://x.test/a?pushed=1"], "pushState, not loading");
    // A load asked for that redirects, as WebKitGTK sends it (probed): the
    // request's address, a Finished (WebKitGTK ends the old load as the new
    // one starts), Started, the target's address, then Redirected. Neither
    // address is the page shown. It never commits: it fails, below.
    a.asked();
    a.moved("https://x.test/redirect", true);
    a.load(Finished, "https://x.test/redirect");
    a.load(Started, "https://x.test/redirect");
    assert_eq!(pages(&a), ["https://x.test/a?pushed=1"]);
    a.moved("https://y.test/b", true);
    assert_eq!(pages(&a), ["https://x.test/a?pushed=1"], "the redirect's target isn't the page shown");
    a.load(Redirected, "https://y.test/b");
    assert_eq!(pages(&a), ["https://x.test/a?pushed=1"]);
    // It fails: the view stops loading, and the address goes back.
    a.stopped();
    a.moved("https://x.test/a?pushed=1", false);
    assert_eq!(pages(&a), ["https://x.test/a?pushed=1"], "failed: still the old page");
    // A load the page starts (a link) that redirects: Started, the
    // target's address, Redirected, then the address with Committed.
    a.load(Started, "https://x.test/a?pushed=1");
    a.moved("https://z.test/r", true);
    assert_eq!(pages(&a), ["https://x.test/a?pushed=1"], "a redirect's target isn't the page shown");
    a.load(Redirected, "https://z.test/r");
    a.moved("https://z.test/c", true);
    assert_eq!(pages(&a), ["https://x.test/a?pushed=1"], "its address only with its commit");
    a.load(Committed, "https://z.test/c");
    assert_eq!(pages(&a), ["https://z.test/c"]);
    // The page shown committed but unfinished, and a load asked for: the
    // old load finishes at once, with the new address.
    a.asked();
    a.moved("https://z.test/held", true);
    a.load(Finished, "https://z.test/held");
    a.load(Started, "https://z.test/held");
    assert_eq!(pages(&a), ["https://z.test/c"], "no address that hasn't committed");
}
```
