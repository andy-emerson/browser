# Lib: the library crate, `mako`

The browser is two crates in one package. The binary, `mako-browser`
(`main.md`), opens the window, builds the web views and runs the event loop.
This library, `mako`, holds the parts that don't need a window: what the
browser decides, as opposed to what it shows.

Everything here is plain Rust with unit tests. `main.md` and the wrapper
(`wrapper/`) wire it to tao, wry and WebKit. Keeping the two apart means the
library's tests run without a display or a web engine, and the library
doesn't depend on any one platform's views: `wrapper` is declared in the
binary, not here. One file of the wrapper's folder is the exception, so the
library is Unix-only for now (see `wrapper/mod.md`): `wrapper/unix.md`, the
terminal's master side, is compiled into this library, as part of `viewer`,
because the viewer's `Pty` is built on it and the library can't depend on
the binary.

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

- `ui`: the UI part (`ui.md`): the address field's text, the navigator's
  rows and their file, the layout, the messages from the bar and the pane,
  the state sent to them, and the mark of a navigation the user started.
- `viewer`: the viewer part (`viewer.md`): the request policy, the
  local-network guard's content rules, the block lists' converter
  (`blocklist.md`), Markdown pages' HTML (`markdown.md`), the
  terminal's messages, the paste guard, the
  terminal's session, and the shell in its pseudo-terminal.
- `grid`: the table viewer's page (`grid.md`): which addresses open in
  the grid, the grid page's messages and the replies sent to it, the text
  shown made inert, paging, and the reader thread each grid has.
- `table`: the table viewer's reading layer (`table.md`): a CSV, Parquet,
  newline-delimited JSON or Arrow IPC file opened for its column names and
  types, a range of rows as display text, and one cell's value; and the
  whole table, read when it fits in the memory available, sorted and
  filtered as lists of row numbers.

```rust
#[path = "../tangled/grid.rs"]
pub mod grid;
#[path = "../tangled/table.rs"]
pub mod table;
#[path = "../tangled/ui.rs"]
pub mod ui;
#[path = "../tangled/viewer.rs"]
pub mod viewer;
```
