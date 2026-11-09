# Lib: the library crate, `untitled`

The browser is two crates in one package. The binary, `untitled-browser`
(`main.md`), opens the window, builds the web views and runs the event loop.
This library, `untitled`, holds the parts that don't need a window: what the
browser decides, as opposed to what it shows.

Everything here is plain Rust with unit tests. `main.md`, `platform` and
`views.md` wire it to tao, wry and WebKit. Keeping the two apart means the
library's tests run without a display or a web engine, and the library
doesn't depend on any one platform: `platform` is declared in the binary,
not here, which is what lets the library be compiled for Windows as a check
(see `platform/mod.md`).

## The crate root

Cargo needs a crate root that exists before `build.rs` runs, and the tangler
refuses a `lib.rs` beside `lib.md`. So the root Cargo compiles is a stub,
`src/roots/lib.rs`, which only includes this file's tangled form,
`tangled/lib.rs`; the binary's root, `src/roots/main.rs`, does the same for
`main.md`. Through `include!` the root can't carry inner attributes
(`#![...]`, including `//!` crate docs), so there are none.

A module path declared in an included file is resolved from the included
file's folder, `tangled/`, not the stub's. Each module below is tangled from
its Markdown source, and `../tangled/` from `tangled/` is `tangled/` again,
so each declaration names its generated file.

## The modules

- `address`: turning what the user typed into an address, and splitting an
  address for display in the bar.
- `content_rules`: the content-blocking rules that enforce the request policy
  for everything a page loads.
- `entries`: the navigator: which entries exist, which are open, which is
  shown, and its file.
- `ipc`: the messages the bar, the pane and terminals send, and their
  validation.
- `layout`: where each view sits in the window.
- `navigation`: judging each navigation of a content view.
- `paste`: checking a paste before it reaches a shell.
- `policy`: the request policy.
- `pty`: running a shell on a pseudo-terminal.
- `rows`: the navigator as rows of one or two pages, the selected row and
  the focus. It replaces `entries` during M3.

```rust
#[path = "../tangled/address.rs"]
pub mod address;
#[path = "../tangled/content_rules.rs"]
pub mod content_rules;
#[path = "../tangled/entries.rs"]
pub mod entries;
#[path = "../tangled/ipc.rs"]
pub mod ipc;
#[path = "../tangled/layout.rs"]
pub mod layout;
#[path = "../tangled/navigation.rs"]
pub mod navigation;
#[path = "../tangled/paste.rs"]
pub mod paste;
#[path = "../tangled/policy.rs"]
pub mod policy;
#[path = "../tangled/pty.rs"]
pub mod pty;
#[path = "../tangled/rows.rs"]
pub mod rows;
```
