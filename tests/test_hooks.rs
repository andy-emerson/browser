//! The browser's test hooks exist only in a test-hooks build.
//!
//! The integration tests drive the browser through environment variables
//! (`main.md`, "Test hooks", plus `UB_TEST_SHELL` and `testlog`'s
//! `UB_TEST_LOG`), and some of them run on timers (the script's steps, the
//! timed exit). A binary built without the `test-hooks` feature must not
//! read them at all, so their names must not be in it. This test reads the
//! binary Cargo built for this test run: without the feature it must hold
//! none of the names; with it, all of them (so the search can't pass by
//! reading the wrong file or searching wrongly). In both builds a name that
//! is not a hook, `UB_DATA_DIR` (the data folder, which the browser reads in
//! normal use), must be found, which is the control that the search works.
//! The names include the messages of the launcher page's drag listener, a
//! test-hooks script (`drag_test_hooks`, `src/wrapper/mod.md`).
//!
//! `tests/integration/run.py` checks the same from outside, by running the
//! plain binary with `UB_EXIT_AFTER_MS` set and seeing that it doesn't exit.

const HOOKS: &[&str] = &[
    "UB_TEST_LOG",
    "UB_TEST_SCRIPT",
    "UB_TEST_SHELL",
    "UB_TEST_COOKIE_PROBE",
    "UB_TEST_CHROME_NAV",
    "UB_TEST_MOCK_CAPTURE",
    "UB_START_URL",
    "UB_EXIT_AFTER_MS",
    "UB_TEST_STEPS",
    "UB_TEST_LIFECYCLE",
    // The launcher's and the bar's drag listener (src/wrapper/mod.md, drag_test_hooks).
    "test-saw-drag",
    "test-drag-hook",
    // M4 T10 (run.py, "M4, T10: the block lists"): the lists' stand-in
    // address, and the compile helper's two failure hooks.
    "UB_TEST_LIST_BASE",
    "UB_TEST_HELPER_CRASH_ON",
    "UB_TEST_RULES_REFUSE_ON",
    // T10 review round 1: a helper that hangs.
    "UB_TEST_HELPER_HANG_ON",
    // M4 T11 (run.py, "M4, T11: updating the lists"): the lists' clock.
    "UB_TEST_LISTS_CLOCK",
    // T21 part C review: a new set's second list failing to load.
    "UB_TEST_LOAD_FAIL_ON",
];

fn contains(hay: &[u8], needle: &str) -> bool {
    memchr::memmem::find(hay, needle.as_bytes()).is_some()
}

#[test]
fn the_binary_holds_the_test_hooks_only_in_a_test_hooks_build() {
    let path = env!("CARGO_BIN_EXE_untitled-browser");
    let bin = std::fs::read(path).unwrap_or_else(|e| panic!("read {path}: {e}"));
    assert!(contains(&bin, "UB_DATA_DIR"), "control: the search should find UB_DATA_DIR in {path}");
    let present: Vec<&str> = HOOKS.iter().copied().filter(|h| contains(&bin, h)).collect();
    if cfg!(feature = "test-hooks") {
        assert_eq!(present, HOOKS, "a test-hooks build should hold every hook");
    } else {
        assert!(present.is_empty(), "a plain build holds test hooks: {present:?} (in {path})");
    }
}

// `window.ub.screen()`, the terminal's text for the tests, is a test hook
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
fn window_ub_screen_is_only_in_a_test_hooks_build() {
    let old = b"window.ub = {\n    screen() {\n      const lines = [];";
    assert!(strict_screen().is_match(old) && loose_screen().is_match(old), "control: the old definition is found");
    assert!(!strict_screen().is_match(b"t.view.evaluate_script(\"window.ub.screen()\")"), "control: a call isn't a definition");
    let path = env!("CARGO_BIN_EXE_untitled-browser");
    let bin = std::fs::read(path).unwrap_or_else(|e| panic!("read {path}: {e}"));
    let page = terminal_page(&bin).expect("control: the terminal page is embedded in the binary");
    assert!(contains(page, "pasteAccepted") && contains(page, "new Terminal("), "control: it is the real page");
    let lossy = |m: regex::bytes::Match| String::from_utf8_lossy(m.as_bytes()).into_owned();
    if cfg!(feature = "test-hooks") {
        assert!(strict_screen().is_match(&bin), "a test-hooks build should supply window.ub.screen ({path})");
    } else {
        let in_page: Vec<String> = loose_screen().find_iter(page).map(lossy).collect();
        assert!(in_page.is_empty(), "the plain binary's terminal page defines screen: {in_page:?}");
        let anywhere: Vec<String> = strict_screen().find_iter(&bin).map(lossy).collect();
        assert!(anywhere.is_empty(), "the plain binary defines screen: {anywhere:?}");
    }
}

// D59's scope (the Human, 2026-11-17, M4 code review MN-P6, ruled B):
// state that only the test hooks read is in a test-hooks build only. In
// main, that is whether the bar's and the pane's pages have said they are
// ready (`bar_ready`, `pane_ready`, read only by `ui-rects` and used to
// time `UB_TEST_CHROME_NAV`) and the number of the bar's last state
// (`bar_seq`, for the `address` and `bar-updated` events). A plain build
// must hold none of them. The binary is the debug build Cargo makes for
// this test, whose debug information names every field of every type and
// every local variable, each once, as a null-terminated string: a plain
// build holding such a field, wherever it is kept, names it. The control is
// a field every build keeps (`may_full_screen`), found the same way, so the
// search can't pass by finding no names at all (a binary without debug
// information). In a test-hooks build nothing is asserted of the three:
// where they live there is the code's choice. Fails on master before M5
// T6 (all three found). A launcher's own flag (`LauncherView::ready`) has a
// name too common to search for: main.tests.md checks it.

const TEST_ONLY_STATE: &[&str] = &["bar_ready", "pane_ready", "bar_seq"];

fn names(hay: &[u8], name: &str) -> bool {
    contains(hay, &format!("\0{name}\0"))
}

#[test]
fn the_plain_binary_holds_no_state_only_the_test_hooks_read() {
    let path = env!("CARGO_BIN_EXE_untitled-browser");
    let bin = std::fs::read(path).unwrap_or_else(|e| panic!("read {path}: {e}"));
    assert!(names(&bin, "may_full_screen"), "control: the debug information should name may_full_screen in {path}");
    if !cfg!(feature = "test-hooks") {
        let present: Vec<&str> = TEST_ONLY_STATE.iter().copied().filter(|n| names(&bin, n)).collect();
        assert!(present.is_empty(), "a plain build holds state only the test hooks read: {present:?} (in {path})");
    }
}
