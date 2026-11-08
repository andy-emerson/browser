//! Untitled Browser: the parts that don't need a window.
//!
//! Everything here is plain Rust with unit tests. `main.rs` and `platform`
//! wire it to tao, wry and WebKit.

pub mod address;
pub mod content_rules;
#[path = "../tangled/entries.rs"]
pub mod entries;
pub mod ipc;
#[path = "../tangled/layout.rs"]
pub mod layout;
pub mod navigation;
pub mod paste;
pub mod policy;
#[path = "../tangled/pty.rs"]
pub mod pty;
