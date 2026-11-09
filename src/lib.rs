//! Untitled Browser: the parts that don't need a window.
//!
//! Everything here is plain Rust with unit tests. `main.rs` and `platform`
//! wire it to tao, wry and WebKit.

#[path = "../tangled/address.rs"]
pub mod address;
#[path = "../tangled/content_rules.rs"]
pub mod content_rules;
pub mod entries;
pub mod ipc;
#[path = "../tangled/layout.rs"]
pub mod layout;
pub mod navigation;
pub mod paste;
#[path = "../tangled/policy.rs"]
pub mod policy;
pub mod pty;
