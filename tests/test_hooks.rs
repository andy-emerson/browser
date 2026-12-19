//! The browser's test hooks exist only in a test-hooks build.
//!
//! The integration tests drive the browser through environment variables
//! (`main.md`, "Test hooks", plus `MAKO_TEST_SHELL` and `testlog`'s
//! `MAKO_TEST_LOG`), and some of them run on timers (the script's steps, the
//! timed exit). A binary built without the `test-hooks` feature must not
//! read them at all, so their names must not be in it. This test reads the
//! binary Cargo built for this test run: without the feature it must hold
//! none of the names; with it, all of them (so the search can't pass by
//! reading the wrong file or searching wrongly). In both builds a name that
//! is not a hook, `MAKO_DATA_DIR` (the data folder, which the browser reads in
//! normal use), must be found, which is the control that the search works.
//! The names include the messages of the launcher page's drag listener, a
//! test-hooks script (`drag_test_hooks`, `src/wrapper/mod.md`).
//!
//! `tests/integration/run.py` checks the same from outside, by running the
//! plain binary with `MAKO_EXIT_AFTER_MS` set and seeing that it doesn't exit.
//!
//! The plain and the test-hooks builds write the same file
//! (`target/debug/mako-browser`), so a build of the other kind between
//! Cargo's build for this run and these tests' reading it made every test
//! read the wrong binary (B28: all three failed, then passed on a rerun).
//! So the binary these tests read is their own copy (`binary`): this test
//! builds the binary of its own kind, under the build lock the integration
//! runs build under (D73, run.py's `BUILD_LOCK`), and copies it to a path of
//! its own before letting the lock go. A caller that already holds the lock
//! (run.py, which runs this test inside its own builds) says so with
//! `MAKO_BUILD_LOCK_HELD=1`, and the lock is then not taken again.
//!
//! The lock guards the target folder, so it lives there, on any machine
//! (`build_lock`): the path in `MAKO_BUILD_LOCK`, which run.py sets to its
//! own, or else `mako-integration.build` in Cargo's `CARGO_TARGET_TMPDIR`
//! (`<target>/tmp`), the same file run.py uses when nothing is set.
//!
//! The last test searches the binary's debug information for names of
//! fields, which only full debug information holds: a run whose profile
//! asks for less (`CARGO_PROFILE_DEV_DEBUG=line-tables-only`) builds this
//! package with full debug information all the same (`full_debug`). The
//! debug information is not always in the binary. On macOS rustc leaves it in the object files
//! (Cargo's default `split-debuginfo` there is `unpacked`), and the binary
//! holds only a list of them, its debug map. There `dsymutil`, from the
//! Command Line Tools that the build already needs (rustc runs it itself for
//! `packed`), gathers it into a `.dSYM` beside the copy. It runs under the
//! build lock, while the object files are still the ones the copy was linked
//! from.

use std::path::{Path, PathBuf};
use std::sync::OnceLock;

/// The build lock's file, run.py's `BUILD_LOCK`: `MAKO_BUILD_LOCK` if set,
/// else `mako-integration.build` in Cargo's temporary folder in the target
/// folder, made if missing.
fn build_lock() -> PathBuf {
    let path = std::env::var_os("MAKO_BUILD_LOCK")
        .map(PathBuf::from)
        .unwrap_or_else(|| Path::new(env!("CARGO_TARGET_TMPDIR")).join("mako-integration.build"));
    if let Some(folder) = path.parent() {
        std::fs::create_dir_all(folder).unwrap_or_else(|e| panic!("make the build lock's folder {}: {e}", folder.display()));
    }
    path
}

/// This run's own copy of the binary of this test's kind (plain, or with
/// the `test-hooks` feature), built and copied under the build lock; made
/// once, the first time a test asks. On macOS its debug information is
/// gathered under the lock too, into `<copy>.dSYM` (`dsym`).
fn binary() -> &'static Path {
    static COPY: OnceLock<PathBuf> = OnceLock::new();
    COPY.get_or_init(|| {
        let lock = (std::env::var("MAKO_BUILD_LOCK_HELD").as_deref() != Ok("1")).then(|| {
            let path = build_lock();
            let file = std::fs::OpenOptions::new().create(true).append(true).open(&path)
                .unwrap_or_else(|e| panic!("open the build lock {}: {e}", path.display()));
            use std::os::fd::AsRawFd;
            assert_eq!(unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX) }, 0, "take the build lock");
            file
        });
        let mut build = std::process::Command::new(std::env::var("CARGO").unwrap_or_else(|_| "cargo".into()));
        build.current_dir(env!("CARGO_MANIFEST_DIR")).args(["build", "--bin", "mako-browser"]);
        if cfg!(feature = "test-hooks") {
            build.args(["--features", "test-hooks"]);
        }
        if !full_debug(std::env::var("CARGO_PROFILE_DEV_DEBUG").ok().as_deref()) {
            build.args(["--config", "profile.dev.package.mako-browser.debug=2"]);
        }
        let status = build.status().expect("run cargo build");
        assert!(status.success(), "the binary builds: {status}");
        let kind = if cfg!(feature = "test-hooks") { "hooks" } else { "plain" };
        let copy = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("test_hooks-{kind}-{}", std::process::id()));
        std::fs::copy(env!("CARGO_BIN_EXE_mako-browser"), &copy)
            .unwrap_or_else(|e| panic!("copy the binary to {}: {e}", copy.display()));
        if cfg!(target_os = "macos") {
            let status = std::process::Command::new("dsymutil").arg(&copy).arg("-o").arg(dsym(&copy)).status();
            let status = status.expect("run dsymutil");
            assert!(status.success(), "dsymutil gathers the copy's debug information: {status}");
        }
        drop(lock);
        copy
    })
}

/// Whether the debug profile's setting, as the environment gives it
/// (`CARGO_PROFILE_DEV_DEBUG`; unset is Cargo's default, full), keeps the
/// names of fields and variables, which the last test searches. A run that
/// asks for less (`line-tables-only`, to save room) builds this package
/// alone with full debug information (`binary`): its dependencies are
/// built as they were, and only this package is built again.
fn full_debug(setting: Option<&str>) -> bool {
    matches!(setting, None | Some("2" | "full" | "true"))
}

/// Where `dsymutil` puts a binary's debug information.
fn dsym(binary: &Path) -> PathBuf {
    let mut name = binary.as_os_str().to_owned();
    name.push(".dSYM");
    PathBuf::from(name)
}

/// What the tests read, each read once: the copy's bytes, and on macOS its
/// debug information's (`None` elsewhere, where it is in the binary).
struct Read {
    binary: (String, Vec<u8>),
    debug: Option<(String, Vec<u8>)>,
}

/// Reads the copy, and on macOS the one file in its `.dSYM`'s `DWARF`
/// folder, and then removes them: each run makes its own, and a full-debug
/// binary and its debug information are large.
fn read() -> &'static Read {
    static READ: OnceLock<Read> = OnceLock::new();
    READ.get_or_init(|| {
        let path = binary();
        let bytes = std::fs::read(path).unwrap_or_else(|e| panic!("read {}: {e}", path.display()));
        let _ = std::fs::remove_file(path);
        let debug = cfg!(target_os = "macos").then(|| {
            let bundle = dsym(path);
            let folder = bundle.join("Contents/Resources/DWARF");
            let files: Vec<PathBuf> = std::fs::read_dir(&folder)
                .unwrap_or_else(|e| panic!("list {}: {e}", folder.display()))
                .map(|entry| entry.expect("list the DWARF folder").path())
                .collect();
            assert_eq!(files.len(), 1, "one file of debug information in {}: {files:?}", folder.display());
            let bytes = std::fs::read(&files[0]).unwrap_or_else(|e| panic!("read {}: {e}", files[0].display()));
            let _ = std::fs::remove_dir_all(&bundle);
            (files[0].display().to_string(), bytes)
        });
        Read { binary: (path.display().to_string(), bytes), debug }
    })
}

fn binary_bytes() -> (&'static str, &'static [u8]) {
    let (path, bytes) = &read().binary;
    (path, bytes)
}

/// The bytes that hold the binary's debug information: the binary's own,
/// except on macOS.
fn debug_bytes() -> (&'static str, &'static [u8]) {
    match &read().debug {
        Some((path, bytes)) => (path, bytes),
        None => binary_bytes(),
    }
}

const HOOKS: &[&str] = &[
    "MAKO_TEST_LOG",
    "MAKO_TEST_SCRIPT",
    "MAKO_TEST_SHELL",
    "MAKO_TEST_COOKIE_PROBE",
    "MAKO_TEST_CHROME_NAV",
    "MAKO_TEST_MOCK_CAPTURE",
    "MAKO_START_URL",
    "MAKO_EXIT_AFTER_MS",
    "MAKO_TEST_STEPS",
    "MAKO_TEST_LIFECYCLE",
    // The launcher's and the bar's drag listener (src/wrapper/mod.md, drag_test_hooks).
    "test-saw-drag",
    "test-drag-hook",
    // M4 T10 (run.py, "M4, T10: the block lists"): the lists' stand-in
    // address, and the compile helper's two failure hooks.
    "MAKO_TEST_LIST_BASE",
    "MAKO_TEST_HELPER_CRASH_ON",
    "MAKO_TEST_RULES_REFUSE_ON",
    // T10 review round 1: a helper that hangs.
    "MAKO_TEST_HELPER_HANG_ON",
    // M4 T11 (run.py, "M4, T11: updating the lists"): the lists' clock.
    "MAKO_TEST_LISTS_CLOCK",
    // T21 part C review: a new set's second list failing to load.
    "MAKO_TEST_LOAD_FAIL_ON",
    // M5 part 2 T9b: the folder chooser's answers (main.md, "The settings").
    "MAKO_TEST_FOLDER_CHOICE",
    "MAKO_TEST_EXTRA_NOTICE",
    // W4 T4: the launcher's file picker's answers (main.md, "The drop card").
    "MAKO_TEST_FILE_CHOICE",
    // W6 T3: a table's count held back (main.md, `test_count_delay`).
    "MAKO_TEST_COUNT_DELAY_MS",
    // W7 T3: the memory available to a sort (table.md, `available_memory`).
    "MAKO_TEST_AVAILABLE_MEMORY",
    // macOS's rule for a local page's file links opened behind, on Linux
    // (wrapper/linux.md, `behind_in_folder`).
    "MAKO_TEST_BEHIND_IN_FOLDER",
    // The pane's drag step and its script (main.md, `pane_drag`).
    "pane-drag",
    // W4 T3: a Markdown view's reader held, as by a mount that stopped answering
    // (wrapper/mod.md, `stall_for_test`).
    "MAKO_TEST_MARKDOWN_STALL",
    // W4 T3: scripts put into a Markdown page, to see that none runs
    // (wrapper/mod.md, `with_test_script`).
    "MAKO_TEST_MARKDOWN_SCRIPT",
    // W5 task 3's review: a Markdown download's write or job failing
    // (wrapper/mod.md, `download_failure_for_test`).
    "MAKO_TEST_DOWNLOAD_FAIL",
    // The review of 9096025: a Markdown download's move started at its
    // link or its placeholder (wrapper/mod.md, `first_move`).
    "MAKO_TEST_DOWNLOAD_MOVE",
    // The review of 4a29f2e: a Markdown download's write held until the
    // test lets it go (wrapper/mod.md, `download_gate_for_test`).
    "MAKO_TEST_DOWNLOAD_GATE",
];

fn contains(hay: &[u8], needle: &str) -> bool {
    memchr::memmem::find(hay, needle.as_bytes()).is_some()
}

#[test]
fn the_binary_holds_the_test_hooks_only_in_a_test_hooks_build() {
    let (path, bin) = binary_bytes();
    assert!(contains(bin, "MAKO_DATA_DIR"), "control: the search should find MAKO_DATA_DIR in {path}");
    let present: Vec<&str> = HOOKS.iter().copied().filter(|h| contains(bin, h)).collect();
    if cfg!(feature = "test-hooks") {
        assert_eq!(present, HOOKS, "a test-hooks build should hold every hook");
    } else {
        assert!(present.is_empty(), "a plain build holds test hooks: {present:?} (in {path})");
    }
}

// `window.mako.screen()`, the terminal's text for the tests, is a test hook
// too. The terminal page embedded in the binary (found from its title to its
// `</html>`) must not define it in a plain build, and the binary must hold
// no such definition anywhere else. In a test-hooks build some definition
// of it must be in the binary (the control that the search can find one,
// and that the hook is still supplied). The strict pattern is used across
// the whole binary, because its debug symbols are full of `screen:` (gdk's
// `auto::screen::Screen`); the page itself is searched more loosely.
// Controls: the page is found and is the real one, and both patterns match
// the definition the page used to carry.

fn find(hay: &[u8], needle: &[u8], from: usize) -> Option<usize> {
    memchr::memmem::find(&hay[from..], needle).map(|i| i + from)
}

fn terminal_page(bin: &[u8]) -> Option<&[u8]> {
    let title = find(bin, b"<title>Terminal</title>", 0)?;
    let start = bin[..title].windows(15).rposition(|w| w.eq_ignore_ascii_case(b"<!doctype html>"))?;
    let end = find(bin, b"</html>", title)? + 7;
    Some(&bin[start..end])
}

fn strict_screen() -> regex::bytes::Regex {
    regex::bytes::Regex::new(r"\bscreen\s*\(\s*\)\s*\{|\.screen\s*=\s*(function|\()|\bscreen\s*:\s*(function|\()").unwrap()
}

fn loose_screen() -> regex::bytes::Regex {
    regex::bytes::Regex::new(r#"\bscreen\s*\([^)]*\)\s*\{|\bscreen\s*:|\.screen\s*=[^=]|["']screen["']\s*:"#).unwrap()
}

#[test]
fn window_mako_screen_is_only_in_a_test_hooks_build() {
    let old = b"window.mako = {\n    screen() {\n      const lines = [];";
    assert!(strict_screen().is_match(old) && loose_screen().is_match(old), "control: the old definition is found");
    assert!(!strict_screen().is_match(b"t.view.evaluate_script(\"window.mako.screen()\")"), "control: a call isn't a definition");
    let (path, bin) = binary_bytes();
    let page = terminal_page(bin).expect("control: the terminal page is embedded in the binary");
    assert!(contains(page, "pasted()") && contains(page, "new Terminal("), "control: it is the real page");
    let lossy = |m: regex::bytes::Match| String::from_utf8_lossy(m.as_bytes()).into_owned();
    if cfg!(feature = "test-hooks") {
        assert!(strict_screen().is_match(bin), "a test-hooks build should supply window.mako.screen ({path})");
    } else {
        let in_page: Vec<String> = loose_screen().find_iter(page).map(lossy).collect();
        assert!(in_page.is_empty(), "the plain binary's terminal page defines screen: {in_page:?}");
        let anywhere: Vec<String> = strict_screen().find_iter(bin).map(lossy).collect();
        assert!(anywhere.is_empty(), "the plain binary defines screen: {anywhere:?}");
    }
}

// The table page's counters for the tests, `data-measures` and
// `data-grown` on its grown cell (`#full`), are a test hook too (the
// Human's ruling of 2026-12-19 on the W7 review's M3): a test-hooks
// build's setup script defines `window.makoTally`, which keeps them
// (`table_test_hooks`, `src/wrapper/mod.md`). The table page embedded in
// the binary (found from its title to its `</html>`) must set neither in
// any build: no attribute written in its markup, no `dataset` write of
// either in its script (its comments may name them). A plain binary
// must hold no definition of the tally and none of those four anywhere;
// a test-hooks one must hold the definition, and the probe that reads
// the counters (the control that the search finds what is there).
// Control: the page found is the real one.

fn table_page(bin: &[u8]) -> Option<&[u8]> {
    let title = find(bin, b"<title>Table</title>", 0)?;
    let start = bin[..title].windows(15).rposition(|w| w.eq_ignore_ascii_case(b"<!doctype html>"))?;
    let end = find(bin, b"</html>", title)? + 7;
    Some(&bin[start..end])
}

#[test]
fn the_table_page_s_counters_are_only_in_a_test_hooks_build() {
    const COUNTERS: &[&str] = &["data-measures=", "data-grown=", "dataset.measures", "dataset.grown"];
    let (path, bin) = binary_bytes();
    let page = table_page(bin).expect("control: the table page is embedded in the binary");
    assert!(contains(page, "id=\"full\"") && contains(page, "window.mako = Object.freeze("), "control: it is the real page");
    let in_page: Vec<&str> = COUNTERS.iter().copied().filter(|c| contains(page, c)).collect();
    assert!(in_page.is_empty(), "the table page carries its test counters itself: {in_page:?} (in {path})");
    let defined = contains(bin, "window.makoTally = ");
    if cfg!(feature = "test-hooks") {
        assert!(defined, "a test-hooks build should define window.makoTally ({path})");
        assert!(contains(bin, "dataset.measures") && contains(bin, "dataset.grown"), "control: the probe that reads them is found ({path})");
    } else {
        let anywhere: Vec<&str> = COUNTERS.iter().copied().filter(|c| contains(bin, c)).collect();
        assert!(!defined && anywhere.is_empty(), "the plain binary holds the table's test counters: {anywhere:?}, tally {defined} ({path})");
    }
}

// D59's scope (the Human, 2026-11-17, M4 code review MN-P6, ruled B):
// state that only the test hooks read is in a test-hooks build only. In
// main, that is whether the pages of the bar, the pane, the suggestion
// list, the Settings window, the popup and the right pane have said they
// are ready (`bar_ready`, `pane_ready`, `suggest_ready`, `settings_ready`,
// `popup_ready`, `notices_ready`), read only by `ready_once`, which loads
// `MAKO_TEST_CHROME_NAV` in each view once, the number of the bar's last
// state (`bar_seq`, for the `address` and `bar-updated` events), and whether the
// pane's state is held back and one is waiting (`pane_held`,
// `pane_waiting`, the `hold-pane` step, M5 part 2's T1). A plain build
// must hold none of them. The binary is the debug build Cargo makes for
// this test, whose debug information (in the binary, or on macOS gathered
// by `dsymutil`, which keeps what the linked code uses) names every field
// of every type and every local variable, each once, as a null-terminated
// string: a plain build holding such a field, wherever it is kept, names
// it. The control is a field every build keeps (`may_full_screen`), found
// the same way, so the search can't pass by finding no names at all (a
// binary without debug information, or on macOS debug information that
// `dsymutil` couldn't gather). In a test-hooks build nothing is asserted
// of them: where they live there is the code's choice. Fails on
// master before M5 T6 (the first three found). A launcher's own flag
// (`LauncherView::ready`) has a name too common to search for:
// main.tests.md checks it.

const TEST_ONLY_STATE: &[&str] =
    &["bar_ready", "pane_ready", "suggest_ready", "settings_ready", "popup_ready", "notices_ready", "bar_seq", "pane_held", "pane_waiting"];

fn names(hay: &[u8], name: &str) -> bool {
    contains(hay, &format!("\0{name}\0"))
}

#[test]
fn the_plain_binary_holds_no_state_only_the_test_hooks_read() {
    let (path, debug) = debug_bytes();
    assert!(names(debug, "may_full_screen"), "control: the debug information should name may_full_screen in {path}");
    if !cfg!(feature = "test-hooks") {
        let present: Vec<&str> = TEST_ONLY_STATE.iter().copied().filter(|n| names(debug, n)).collect();
        assert!(present.is_empty(), "a plain build holds state only the test hooks read: {present:?} (in {path})");
    }
}
