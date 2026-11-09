// The binary's crate root: its source is `src/main.md` (D52). Cargo needs a
// root that exists before `build.rs` tangles, and the tangler refuses a
// `main.rs` beside `main.md`, so this stub only includes the tangled file.
include!("../../tangled/main.rs");
