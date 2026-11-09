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
//!
//! `tests/integration/run.py` checks the same from outside, by running the
//! plain binary with `UB_EXIT_AFTER_MS` set and seeing that it doesn't exit.

const HOOKS: &[&str] = &[
    "UB_TEST_LOG",
    "UB_TEST_SCRIPT",
    "UB_TEST_SHELL",
    "UB_TEST_COOKIE_PROBE",
    "UB_TEST_CHROME_NAV",
    "UB_START_URL",
    "UB_EXIT_AFTER_MS",
];

fn contains(hay: &[u8], needle: &str) -> bool {
    hay.windows(needle.len()).any(|w| w == needle.as_bytes())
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
