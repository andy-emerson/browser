# Main: tests

The tests of the one part of main that needs no window: the lifecycle
triggers (D108), the one place that announces launch and waking from sleep
to the features registered with it. Everything else in main is tested
through the integration suite (`tests/integration/run.py`), and so is the
triggers' wiring: the system's wake (logind on Linux) reaching the
announcement, and the test hook that fakes one (the `lifecycle` and
`logind-wake` scenarios). These tests are the body of the `tests` module
inside the binary's root, so `super::*` is main, private items included.

The registry they test, as main is to define it:

- `Trigger`, a copyable value, `Trigger::Launch` or `Trigger::Wake`, that
  can be compared and printed (`Clone, Copy, Debug, PartialEq, Eq`).
- `Lifecycle<C>`, the registry, generic over the context `C` each check is
  given when it runs (in the browser, whatever main hands its checks; here,
  a record the tests read). `Lifecycle::new()` holds no checks.
- `register(&mut self, check)`, where the check is any
  `FnMut(&mut C, Trigger) + 'static`: the registry keeps it, the same one,
  for the life of the registry.
- `announce(&mut self, context: &mut C, trigger)` runs every registered
  check once, in the order they were registered, each given the context and
  the trigger.

Registering is not a trigger (D115): a check registered after an
announcement is not run for it, only at the next one.

```rust
use super::*;
```

## Fixtures

Each test's context is a record of which check ran for which trigger, in
the order they ran: check `n` pushes `(n, trigger)`. Reading the record
shows how many times each check ran, in what order, and for which trigger,
and that each was given the context it was announced with.

```rust
type Record = Vec<(usize, Trigger)>;
```

`recording(n)` is check `n`.

```rust
fn recording(n: usize) -> impl FnMut(&mut Record, Trigger) + 'static {
    move |record: &mut Record, trigger| record.push((n, trigger))
}
```

`registry(ids)` is a registry with a recording check for each id, registered
in the order given.

```rust
fn registry(ids: &[usize]) -> Lifecycle<Record> {
    let mut lifecycle = Lifecycle::new();
    for &n in ids {
        lifecycle.register(recording(n));
    }
    lifecycle
}
```

## Launch

Announcing launch runs each registered check once, and tells it the trigger
is launch. Fails if a check is skipped, run twice, told the wrong trigger, or
not given the context announced with.

```rust
#[test]
fn announcing_launch_runs_each_registered_check_once() {
    let mut lifecycle = registry(&[0, 1, 2]);
    let mut record = Record::new();
    lifecycle.announce(&mut record, Trigger::Launch);
    assert_eq!(record, vec![(0, Trigger::Launch), (1, Trigger::Launch), (2, Trigger::Launch)]);
}
```

## Waking

Announcing a wake runs each registered check once, told the trigger is a
wake, and runs nothing for launch. Fails if a wake is passed on as a launch,
or runs a check more or less than once.

```rust
#[test]
fn announcing_a_wake_runs_each_registered_check_once() {
    let mut lifecycle = registry(&[0, 1, 2]);
    let mut record = Record::new();
    lifecycle.announce(&mut record, Trigger::Wake);
    assert_eq!(record, vec![(0, Trigger::Wake), (1, Trigger::Wake), (2, Trigger::Wake)]);
}
```

Every announcement runs every check once more: launch, then two wakes, runs
each check three times, once per announcement. Fails if the registry drops
its checks after running them (a check run only at the first announcement),
or runs a check again for an earlier announcement.

```rust
#[test]
fn each_announcement_runs_each_check_once_more() {
    let mut lifecycle = registry(&[0, 1]);
    let mut record = Record::new();
    lifecycle.announce(&mut record, Trigger::Launch);
    lifecycle.announce(&mut record, Trigger::Wake);
    lifecycle.announce(&mut record, Trigger::Wake);
    assert_eq!(
        record,
        vec![
            (0, Trigger::Launch),
            (1, Trigger::Launch),
            (0, Trigger::Wake),
            (1, Trigger::Wake),
            (0, Trigger::Wake),
            (1, Trigger::Wake),
        ]
    );
}
```

## Order

Checks run in the order they were registered, not in any order of their
own: ids registered 2, 0, 1 run 2, 0, 1, at launch and at a wake. Fails if
the registry sorts its checks, runs them in reverse (a stack), or in an
order that differs between triggers.

```rust
#[test]
fn checks_run_in_registration_order() {
    let mut lifecycle = registry(&[2, 0, 1]);
    let mut record = Record::new();
    lifecycle.announce(&mut record, Trigger::Launch);
    lifecycle.announce(&mut record, Trigger::Wake);
    let order: Vec<usize> = record.iter().map(|(n, _)| *n).collect();
    assert_eq!(order, vec![2, 0, 1, 2, 0, 1]);
}
```

## The same check each time

The registry keeps the check it was given and runs that one each time, so a
check's own state carries from one announcement to the next (a feature can
remember, say, that its last try failed). Here a check counts its runs in
its own state and records the count. Fails if the registry runs a fresh copy
each time, which would record 1, 1, 1.

```rust
#[test]
fn a_check_keeps_its_own_state_between_announcements() {
    let mut lifecycle: Lifecycle<Vec<u32>> = Lifecycle::new();
    let mut runs = 0;
    lifecycle.register(move |seen: &mut Vec<u32>, _| {
        runs += 1;
        seen.push(runs);
    });
    let mut seen = Vec::new();
    lifecycle.announce(&mut seen, Trigger::Launch);
    lifecycle.announce(&mut seen, Trigger::Wake);
    lifecycle.announce(&mut seen, Trigger::Wake);
    assert_eq!(seen, vec![1, 2, 3]);
}
```

## Registering is not a trigger

A check registered after launch was announced is not run for that launch,
neither when it registers nor at any later announcement; it runs first at
the next trigger, a wake, alongside the checks registered before it (D115).
Here check 0 is registered before launch and check 1 after it. Fails if
registering runs the new check (a `(1, Launch)` right after launch), or if
a later announcement makes up for the launch it missed.

```rust
#[test]
fn a_check_registered_after_launch_runs_first_at_the_next_trigger() {
    let mut lifecycle = registry(&[0]);
    let mut record = Record::new();
    lifecycle.announce(&mut record, Trigger::Launch);
    lifecycle.register(recording(1));
    assert_eq!(record, vec![(0, Trigger::Launch)], "registering ran a check");
    lifecycle.announce(&mut record, Trigger::Wake);
    assert_eq!(record, vec![(0, Trigger::Launch), (0, Trigger::Wake), (1, Trigger::Wake)]);
}
```

## Nothing registered

With no check registered, an announcement does nothing: the context is left
as it was, and nothing panics. Fails if announcing needs at least one check.

```rust
#[test]
fn with_nothing_registered_an_announcement_does_nothing() {
    let mut lifecycle: Lifecycle<Record> = Lifecycle::new();
    let mut record = vec![(9, Trigger::Launch)];
    lifecycle.announce(&mut record, Trigger::Launch);
    lifecycle.announce(&mut record, Trigger::Wake);
    assert_eq!(record, vec![(9, Trigger::Launch)]);
}
```

## When a block list is due (D103, D150)

The rule the lists' check judges each list by, written by T11's code
writer beside the integration scenarios (`list-updates*` in run.py), which
drive it through the real browser. `list_expiry` reads the expiry a
list's header states, in seconds, and only from the header: EasyList's
own line, singular and plural units, days and hours. Fails if a stated
expiry is missed, bent (no minimum, no maximum: 0 hours is 0), or read
from a line after the first filter, or if an unreadable one is guessed.

```rust
#[test]
fn a_lists_expiry_is_read_from_its_header_as_stated() {
    let header = |line: &str| format!("[Adblock Plus 2.0]\n! Title: EasyList\n{line}\n||ads.test^\n");
    assert_eq!(list_expiry(header("! Expires: 4 days (update frequency)").as_bytes()), Some(4 * 86_400));
    assert_eq!(list_expiry(header("! Expires: 1 day").as_bytes()), Some(86_400));
    assert_eq!(list_expiry(header("! expires: 12 hours").as_bytes()), Some(12 * 3_600));
    assert_eq!(list_expiry(header("! Expires: 1 hour").as_bytes()), Some(3_600));
    assert_eq!(list_expiry(header("! Expires: 0 hours").as_bytes()), Some(0));
    assert_eq!(list_expiry(header("! Expires: 400 days").as_bytes()), Some(400 * 86_400));
    for unreadable in ["! Expires: soon", "! Expires: 4", "! Expires: 4 weeks", "! Expires:", "! Version: 4 days"] {
        assert_eq!(list_expiry(header(unreadable).as_bytes()), None, "{unreadable}");
    }
    assert_eq!(list_expiry(b"[Adblock Plus 2.0]\n||ads.test^\n! Expires: 4 days\n"), None, "after a filter");
    assert_eq!(list_expiry(b""), None);
}
```

`list_due`, the same at every trigger: a list with a stated expiry is due
once it has passed since its last good check; a list with no readable
expiry, or no check at all (never downloaded), is always due. Fails if
expiry is judged early or late, or if a list with nothing to compare is
skipped.

```rust
#[test]
fn a_list_is_due_once_its_stated_expiry_has_passed() {
    let day = 86_400.0;
    let check = ListCheck { checked: Some(10.0 * day), expires: Some(4 * 86_400), ..ListCheck::default() };
    assert!(!list_due(Some(&check), 10.0 * day));
    assert!(!list_due(Some(&check), 13.9 * day));
    assert!(list_due(Some(&check), 14.0 * day));
    assert!(list_due(Some(&check), 20.0 * day));
    let no_expiry = ListCheck { checked: Some(10.0 * day), ..ListCheck::default() };
    assert!(list_due(Some(&no_expiry), 10.0 * day));
    assert!(list_due(Some(&no_expiry), 99.0 * day));
    assert!(list_due(None, 0.0));
}
```

## Which compiled lists a sweep removes (T21)

`unused_lists` is the decision every sweep of a rule store makes: of the
identifiers the store holds, the block lists' (`SET_PREFIX`) that aren't
in `keep`. The local-network guard's list, and any other that isn't a
block list's, is never one. Fails if a list in force is removed, an old
set or a bare `rules = N` set is kept, or another kind of list is touched.

```rust
#[test]
fn a_sweep_removes_only_the_block_lists_not_kept() {
    let held: Vec<String> = [
        "block-lists-3-blocking",
        "block-lists-3-hiding",
        "block-lists-2-blocking",
        "block-lists-2-hiding",
        "block-lists-7",
        "mako-request-policy",
        "something-else",
    ]
    .map(String::from)
    .into();
    let keep = ["block-lists-3-blocking".to_string(), "block-lists-3-hiding".to_string()];
    assert_eq!(unused_lists(&held, &keep), ["block-lists-2-blocking", "block-lists-2-hiding", "block-lists-7"]);
    assert_eq!(unused_lists(&held, &[]).len(), 5, "with nothing kept, every block list");
    assert!(unused_lists(&[], &keep).is_empty());
}
```


## State only the test hooks read (D59, MN-P6)

D59's scope (the Human, 2026-11-17, M4 code review MN-P6, ruled B): state
that only the test hooks read is in a test-hooks build only. A launcher's
running view records whether its page has said it is ready, which only
`ui-rects` reads and only `MAKO_TEST_CHROME_NAV` is timed by; in a plain build
it holds its generation and its web view, and nothing else. This is checked
when the tests are compiled, not when they run: the pattern below names
every field and has no `..`, so a plain build whose `LauncherView` has
another field doesn't compile (E0027, "pattern does not mention field
`ready`", on master before M5 T6). A test-hooks build doesn't compile it:
where the flag is kept there is the code's choice. The bar's and the pane's
flags, and `bar_seq`, are checked in the plain binary itself
(`tests/test_hooks.rs`).

```rust
#[cfg(not(feature = "test-hooks"))]
#[allow(dead_code)]
fn a_plain_launcher_view_is_its_generation_and_its_view(launcher: LauncherView) -> (u64, WebView) {
    let LauncherView { gen, view } = launcher;
    (gen, view)
}
```

## The data folder carried over from before the name

`carry_over(old, new)` moves the folder from before the name was Mako to
the new one, once (main, "Starting the browser"), and gives the folder to
use with the pane's notice if it couldn't. Each case is in a folder of its
own under the system's temporary folder (`scratch`), with `old` and `new`
beside each other in it, as they are in the platform's data folder. Fails
if the old folder isn't moved with what it holds, if anything is moved or
made when the new folder is already there or the old one isn't, if a
failed move leaves the browser on a folder without the user's files or
says nothing, or if an instance that lost the race to move it is left on
the missing old folder.

```rust
fn scratch(tag: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("mako-carry-over-{tag}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}
```

The old folder alone is moved to the new path, with what it holds, and the
new path is the one used, with nothing to say.

```rust
#[test]
fn the_old_data_folder_alone_is_moved_to_the_new_name() {
    let dir = scratch("moved");
    let (old, new) = (dir.join("untitled-browser"), dir.join("mako-browser"));
    std::fs::create_dir_all(old.join("block-lists")).unwrap();
    std::fs::write(old.join("navigator.toml"), "kept").unwrap();
    assert_eq!(carry_over(&old, new.clone()), (new.clone(), None));
    assert!(std::fs::symlink_metadata(&old).is_err(), "the old folder is gone");
    assert_eq!(std::fs::read_to_string(new.join("navigator.toml")).unwrap(), "kept");
    assert!(new.join("block-lists").is_dir());
    let _ = std::fs::remove_dir_all(&dir);
}
```

With both there, or a link at the new path (even one to nothing), nothing
is moved: the new path is used and the old folder is left as it was.

```rust
#[test]
fn nothing_is_moved_when_the_new_data_folder_is_there() {
    let dir = scratch("both");
    let (old, new) = (dir.join("untitled-browser"), dir.join("mako-browser"));
    std::fs::create_dir_all(&old).unwrap();
    std::fs::write(old.join("navigator.toml"), "old").unwrap();
    std::fs::create_dir_all(&new).unwrap();
    std::fs::write(new.join("navigator.toml"), "new").unwrap();
    assert_eq!(carry_over(&old, new.clone()), (new.clone(), None));
    assert_eq!(std::fs::read_to_string(old.join("navigator.toml")).unwrap(), "old");
    assert_eq!(std::fs::read_to_string(new.join("navigator.toml")).unwrap(), "new");
    let link = dir.join("linked");
    std::os::unix::fs::symlink(dir.join("nowhere"), &link).unwrap();
    assert_eq!(carry_over(&old, link.clone()), (link, None));
    assert!(old.join("navigator.toml").is_file(), "the old folder stays");
    let _ = std::fs::remove_dir_all(&dir);
}
```

With neither there, the new path is used and nothing is made: the browser
makes its folder as it always has, when it first saves.

```rust
#[test]
fn with_no_old_data_folder_nothing_is_made() {
    let dir = scratch("neither");
    let (old, new) = (dir.join("untitled-browser"), dir.join("mako-browser"));
    assert_eq!(carry_over(&old, new.clone()), (new.clone(), None));
    assert!(std::fs::symlink_metadata(&old).is_err());
    assert!(std::fs::symlink_metadata(&new).is_err());
    let _ = std::fs::remove_dir_all(&dir);
}
```

A move that fails (here, to a folder whose parent doesn't exist) leaves the
old folder where it was, and it is the one used, so nothing is lost; the
notice for the pane names both folders.

```rust
#[test]
fn a_failed_move_keeps_the_old_data_folder_in_use_and_says_so() {
    let dir = scratch("failed");
    let old = dir.join("untitled-browser");
    let new = dir.join("missing").join("mako-browser");
    std::fs::create_dir_all(&old).unwrap();
    std::fs::write(old.join("navigator.toml"), "kept").unwrap();
    let (folder, notice) = carry_over(&old, new.clone());
    assert_eq!(folder, old);
    let notice = notice.expect("a notice for the pane");
    assert!(notice.contains(&old.display().to_string()) && notice.contains(&new.display().to_string()), "{notice}");
    assert_eq!(std::fs::read_to_string(old.join("navigator.toml")).unwrap(), "kept");
    assert!(std::fs::symlink_metadata(&new).is_err());
    let _ = std::fs::remove_dir_all(&dir);
}
```

Two instances starting at once both find the old folder and no new one;
one renames it, and the other's rename finds the old folder gone. That
second one is `not_moved` with the new folder there: it uses the new
folder, with nothing to say, rather than the missing old one. The race
itself is run too, with eight threads let go together, each of which must
end on the new folder with the user's file in it; whether any of them
loses the race depends on the scheduler, so the first part is the check
that can't pass by luck.

```rust
#[test]
fn an_instance_that_loses_the_race_to_move_uses_the_new_data_folder() {
    let dir = scratch("race");
    let (old, new) = (dir.join("untitled-browser"), dir.join("mako-browser"));
    std::fs::create_dir_all(&new).unwrap();
    let gone = std::io::Error::from(std::io::ErrorKind::NotFound);
    assert_eq!(not_moved(&old, new.clone(), &gone), (new.clone(), None));
    std::fs::remove_dir_all(&new).unwrap();

    std::fs::create_dir_all(&old).unwrap();
    std::fs::write(old.join("navigator.toml"), "kept").unwrap();
    let start = std::sync::Arc::new(std::sync::Barrier::new(8));
    let runs: Vec<_> = (0..8)
        .map(|_| {
            let (old, new, start) = (old.clone(), new.clone(), start.clone());
            std::thread::spawn(move || {
                start.wait();
                carry_over(&old, new)
            })
        })
        .collect();
    for run in runs {
        assert_eq!(run.join().unwrap(), (new.clone(), None));
    }
    assert_eq!(std::fs::read_to_string(new.join("navigator.toml")).unwrap(), "kept");
    let _ = std::fs::remove_dir_all(&dir);
}
```

With no data folder from the system, the folder is the browser's own name
in the current folder, and nothing is looked at or moved: an
`untitled-browser` in whatever folder the browser was started from isn't
known to be the user's. Fails if a base is made up and moved from.

```rust
#[test]
fn with_no_data_folder_from_the_system_nothing_is_moved() {
    assert_eq!(default_data_dir(None), (PathBuf::from(".").join(DATA_FOLDER), None));
    let dir = scratch("base");
    std::fs::create_dir_all(dir.join(OLD_DATA_FOLDER)).unwrap();
    assert_eq!(default_data_dir(Some(dir.clone())), (dir.join(DATA_FOLDER), None));
    assert!(dir.join(DATA_FOLDER).is_dir(), "control: with a base, the old folder is moved");
    let _ = std::fs::remove_dir_all(&dir);
}
```

A terminal's link (D249) to a folder, where the engine shows nothing
for one (`loads_folders` false: the Mac's `wrapper::LOADS_FOLDERS`), is
the folder's refusal and opens no lane; where the engine shows folders
(Linux's), it opens as any address. A file in the folder opens either
way; a link to this machine's name is judged at its plain local
address, and one to another host is refused before anything else. The
decision is the same function the browser runs, given the engine's
answer as a parameter, so this runs on Linux; what stays Mac-only is
the engine's own answer and the notice on screen. Fails if a folder
link opens a lane where the engine shows nothing for it, or a file
is taken for a folder.

```rust
#[test]
fn a_terminal_link_to_a_folder_is_refused_where_the_engine_shows_none() {
    let dir = scratch("terminal-link-folder");
    std::fs::create_dir_all(&dir).unwrap();
    std::fs::write(dir.join("a.txt"), "a").unwrap();
    let folder = url::Url::from_file_path(&dir).unwrap().to_string();
    let file = url::Url::from_file_path(dir.join("a.txt")).unwrap().to_string();
    let opens = |u: &str, loads| terminal_link_opens(u, Some("myhost"), loads, false);
    assert_eq!(opens(&folder, false), TerminalLink::Folder(folder.clone()));
    assert_eq!(opens(&folder, true), TerminalLink::Ask(folder.clone()));
    assert_eq!(opens(&file, false), TerminalLink::Ask(file.clone()));
    let named = folder.replacen("file://", "file://myhost", 1);
    assert_eq!(opens(&named, false), TerminalLink::Folder(folder.clone()));
    assert_eq!(opens(&folder.replacen("file://", "file://otherhost", 1), false), TerminalLink::Refused(viewer::LinkRefused::OtherComputer));
    assert_eq!(opens("https://x.test/", false), TerminalLink::Open("https://x.test/".into()));
    assert_eq!(opens("javascript://x", false), TerminalLink::Refused(viewer::LinkRefused::NotWebOrFile));
    let _ = std::fs::remove_dir_all(&dir);
}
```

A terminal's link that would reach what a page's link may not is asked
about before it opens (the Human's ruling on D249): a `file:` address
(`ui::page_may_hand`, D147) or one on this machine or the local network
(`viewer::is_local_network`, D20, D223), the scheme in any letter case.
A public web address opens straight away, and a refusal stays a
refusal: a password before a local host, with the member at its safer
form, isn't asked about but goes on to be refused as typed. Fails if a
local or file link opens unasked, or a public one is asked about.

```rust
#[test]
fn a_terminal_link_past_a_pages_reach_is_asked_about() {
    let opens = |u: &str| terminal_link_opens(u, Some("myhost"), true, false);
    for url in [
        "http://localhost:8080/x",
        "https://192.168.1.1/",
        "http://router/",
        "https://printer.local/",
        "http://[::1]:3000/",
        "https://10.0.0.2/",
        "FILE:///tmp/a.txt",
        "file://localhost/tmp/a.txt",
    ] {
        assert!(matches!(opens(url), TerminalLink::Ask(_)), "{url}: {:?}", opens(url));
    }
    for url in ["https://x.test/", "https://8.8.8.8/", "HTTPS://Example.COM/a"] {
        assert!(matches!(opens(url), TerminalLink::Open(_)), "{url}: {:?}", opens(url));
    }
    let creds = "http://u:p@localhost:8080/";
    let credentials = ui::Refused::Policy(viewer::Reason::Credentials);
    assert_eq!(opens(creds), TerminalLink::Typed(creds.into(), credentials), "refused as typed, not asked about");
    assert_eq!(terminal_link_opens(creds, None, true, true), TerminalLink::Ask(creds.into()), "the looser form asks");
    let plain = ui::Refused::Policy(viewer::Reason::PlainHttp);
    assert_eq!(opens("http://x.test/"), TerminalLink::Typed("http://x.test/".into(), plain), "plain HTTP: refused as typed");
    let hidden = "https://evil%E2%80%AE.test/";
    assert!(matches!(opens(hidden), TerminalLink::Typed(..) | TerminalLink::Refused(_)), "{:?}", opens(hidden));
}
```

A terminal's question is answered by its number: each question a
terminal asks replaces its own last one, and only the answer to the
current one counts, once (the race of two quick asks: hiding the first
sends its dismissal after the second is kept). Another terminal's
question doesn't touch this one's. A terminal that stops forgets its
question. The address kept, asked about and opened is the address as
typed checks normalise it. Fails if a stale answer opens or drops the
current question, or terminals share one.

```rust
#[test]
fn a_terminal_question_counts_only_its_own_current_answer() {
    let mut asks = LinkAsks::default();
    let first = asks.ask("e1", "http://localhost/a".into());
    let second = asks.ask("e1", "http://localhost/b".into());
    let other = asks.ask("e3", "http://localhost/c".into());
    assert_eq!(asks.answer("e1", first), None, "the first's late dismissal");
    assert_eq!(asks.answer("e3", second), None, "another terminal's number");
    assert_eq!(asks.answer("e1", second).as_deref(), Some("http://localhost/b"));
    assert_eq!(asks.answer("e1", second), None, "once");
    assert!(asks.forget("e3"), "a stopped terminal's question is forgotten");
    assert!(!asks.forget("e3"), "and only once");
    assert_eq!(asks.answer("e3", other), None, "a stopped terminal's question is gone");
    let page = asks.ask_page("e5", "file:///tmp/a".into(), Opens::Behind("a".into()), Some("https://x.test".into()));
    let asked = asks.answer_full("e5", page).expect("the page's current question");
    assert!(asked.opens == Opens::Behind("a".into()) && asked.remember.as_deref() == Some("https://x.test") && asked.url == "file:///tmp/a");
    let normal = terminal_link_opens("http://2130706433/x", None, true, false);
    assert_eq!(normal, TerminalLink::Ask("http://127.0.0.1/x".into()), "asked about, and opened, as normalised");
}
```

A question's address, judged again at Open (`decided_again`), is the
address the first judging normalised (`Ask`, or `Open`), and judging
that again gives the same answer: it is never refused outright
(`viewer::terminal_link`), whatever the machine's name is by then, since
a `file:` address normalised names no host. So the outright refusal in
`decided_again` (logged, and told with the page-link notice for a web
page's link) is reached by no question asked through these checks; a
change to the normalising that made it reachable fails here. Fails if
any address asked about or opened is judged otherwise the second time,
with the machine's name the same or changed.

```rust
#[test]
fn a_question_judged_again_is_judged_the_same() {
    let links = [
        "file:///tmp/a",
        "FILE:///tmp/a%E2%80%AEb?q#f",
        "file://localhost/tmp/b",
        "file://myhost/tmp/c",
        "file://MYHOST/tmp/d e",
        "http://localhost:8080/x",
        "http://2130706433/x",
        "http://ｌｏｃａｌｈｏｓｔ/x",
        "http://u:p@localhost/x",
        "https://192.168.1.2/a?b#c",
        "https://x.test/",
    ];
    let mut asked = 0;
    for link in links {
        for (loads_folders, passwords) in [(false, false), (true, true)] {
            let first = terminal_link_opens(link, Some("myhost"), loads_folders, passwords);
            let (TerminalLink::Ask(url) | TerminalLink::Open(url)) = &first else { continue };
            asked += 1;
            for own in [Some("myhost"), Some("renamed"), None] {
                assert_eq!(terminal_link_opens(url, own, loads_folders, passwords), first, "{link} as {url}, the machine {own:?}");
            }
        }
    }
    assert!(asked >= 15, "control: the links are asked about or opened, {asked}");
}
```

The Shell setting's program (`settings_shell`), which a new terminal
runs, the launcher's Terminal card names and the Settings window sets:
none when it is blank, the program when it is a full path this account
can run, and why not when it isn't, the full-path check's words
`ui::shell_setting`'s (the terminal then runs the account's shell, with
a notice; the card names the account's shell). Fails if an unrunnable
or relative Shell is taken, the reason isn't the check's, or a blank
one is read as a reason.

```rust
#[test]
fn the_shell_setting_is_run_only_when_it_can_be() {
    assert_eq!(settings_shell(""), Ok(None));
    assert_eq!(settings_shell("/bin/sh"), Ok(Some("/bin/sh".to_string())));
    assert!(settings_shell("/bin/fsh-not-here").is_err());
    assert_eq!(settings_shell("bin/sh"), Err("is not a full path".to_string()), "the one full-path check, in its words");
    assert_eq!(settings_shell("/bin/fsh-not-here"), Err("isn't there".to_string()));
    assert_eq!(settings_shell("  "), Ok(None), "blank: the account's shell");
}
```

A table's cancel from its page is passed to the reader only for the
filter the page last asked for.

```rust
#[test]
fn a_table_s_cancel_is_passed_on_only_for_the_filter_last_asked() {
    assert!(cancels_filter(4, 4));
    assert!(!cancels_filter(4, 3), "an earlier filter");
    assert!(!cancels_filter(4, 5), "one never asked for");
    assert!(!cancels_filter(0, 0), "none asked yet");
}
```
