// The test target of `tests/mutants.sh --integration` (never run otherwise):
// cargo-mutants can only run `cargo test`, so this runs the command the
// script put in MUTANTS_TEST_CMD and passes iff it exits 0.
fn main() {
    let cmd = std::env::var("MUTANTS_TEST_CMD").expect("set by tests/mutants.sh");
    let ok = std::process::Command::new("sh").args(["-c", &cmd]).status().is_ok_and(|s| s.success());
    std::process::exit(if ok { 0 } else { 1 });
}
