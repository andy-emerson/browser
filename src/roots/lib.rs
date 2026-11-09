// The library's crate root: its source is `src/lib.md` (D52). Cargo needs a
// root that exists before `build.rs` tangles, and the tangler refuses a
// `lib.rs` beside `lib.md`, so this stub only includes the tangled file.
include!("../../tangled/lib.rs");
