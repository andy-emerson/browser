//! Runs the tangler (D52) on every build: the literate Markdown sources under
//! `src/` become the Rust files under `tangled/` that the compiler reads.
//! The rules (which files and blocks are code, what is an error, how lines
//! map) are in `tangle/tangle.rs`, which the tests (`tests/tangle.rs`,
//! `tests/commonmark_agreement.rs`, `tests/complete_items.rs`) load too.
//!
//! # When it runs
//!
//! Cargo reruns this script when `build.rs`, `tangle/`, or anything under
//! `src/` changes (`src/` is watched as a whole so that a newly added
//! Markdown file is seen), and when any file it generated is missing or
//! changed. So deleting `tangled/`, or a file in it, brings it back on the
//! next build. Every run re-tangles every source and rewrites only files
//! whose content changed.
//!
//! Cargo judges this by modification times, which are only meaningful
//! within one checkout. Two checkouts sharing one target folder share this
//! script's last-run record, so every path is printed absolute: Cargo stores
//! a path inside the checkout that ran as relative and one inside another
//! checkout as absolute, so the watched list it recorded differs from the
//! one in the last run's output whenever that run came from another
//! checkout, and the script reruns (and the crate is rebuilt). That is
//! observed behaviour of Cargo 1.97, not a documented promise; a separate
//! target folder per checkout needs no such reliance.

#[path = "tangle/tangle.rs"]
mod tangle;

use std::path::PathBuf;

fn main() {
    let root = PathBuf::from(std::env::var_os("CARGO_MANIFEST_DIR").expect("cargo sets CARGO_MANIFEST_DIR"));
    for watched in ["build.rs", "tangle", "src"] {
        println!("cargo:rerun-if-changed={}", root.join(watched).display());
    }

    match tangle::tangle_tree(&root) {
        Ok(files) => {
            for file in files {
                println!("cargo:rerun-if-changed={}", file.display());
            }
        }
        Err(e) => {
            eprintln!("error: {e}");
            std::process::exit(1);
        }
    }
}
