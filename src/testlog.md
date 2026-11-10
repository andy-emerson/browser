# Test log: events for the integration tests

The integration tests (`tests/integration/run.py`) drive the real browser and
need to know what it did: which navigations it allowed, which pastes it
refused, when a shell exited. This module lets the browser report those
events to a file the tests read.

Logging exists only in a build with the `test-hooks` feature, which the
integration tests build; in a plain build it is always off, and the browser
doesn't read the variable that would turn it on. In a test-hooks build,
logging is off unless the environment variable `UB_TEST_LOG` names a file.
When it does, each event is appended to that file as one JSON object per
line. When it doesn't, nothing is written, and the `event!` macro below
doesn't even build the event's detail, so the logging calls left throughout
`main.rs` and the wrapper cost a check and nothing more in normal use.

This module belongs to the binary, not the library: it is declared in
`main.rs`, and only the window-side code (`main.rs`, the wrapper) logs.

```rust
use std::fs::File;
use std::io::Write;
#[cfg(feature = "test-hooks")]
use std::sync::OnceLock;
```

## The log file

The file is opened once, on first use, and kept for the life of the process.
It is opened for appending and created if missing, so an existing file is
added to, not replaced. The result is `None` both when logging is off and when
the file can't be opened: a log that can't be written is silently treated as
logging being off, rather than stopping the browser. In a plain build there
is no file: `file` is always `None`.

```rust
#[cfg(not(feature = "test-hooks"))]
fn file() -> Option<&'static File> {
    None
}

#[cfg(feature = "test-hooks")]
fn file() -> Option<&'static File> {
    static FILE: OnceLock<Option<File>> = OnceLock::new();
    FILE.get_or_init(|| {
        let path = std::env::var("UB_TEST_LOG").ok()?;
        std::fs::OpenOptions::new().create(true).append(true).open(path).ok()
    })
    .as_ref()
}

pub fn enabled() -> bool {
    file().is_some()
}
```

## Writing an event

An event is a name and a JSON detail. `write` adds a timestamp `t`, in
seconds since the Unix epoch as a fraction (0 if the clock is set before
the epoch), and writes `{"event": …, "detail": …, "t": …}` as one line.
If logging is off it does nothing. Write errors are ignored, for the same
reason as above.

Most callers go through the `event!` macro below; a caller whose detail
takes some work to assemble can instead check `enabled()` and call `write`
itself, as `main.rs` does when it refuses an address the user asked for.

`write` gets the file as `&'static File` and writes through the shared reference
(`std::io::Write` is implemented for `&File`), so no lock or `mut` static
is needed.

```rust
pub fn write(name: &str, detail: serde_json::Value) {
    let Some(mut f) = file() else { return };
    let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0);
    let line = serde_json::json!({ "event": name, "detail": detail, "t": t });
    let _ = writeln!(f, "{line}");
}
```

## The `event!` macro

Callers log with `testlog::event!(name, detail)`. The macro checks
`enabled()` first and builds the detail only when logging is on. It has two
forms:

- **A detail written inline**, in `serde_json::json!` syntax, such as
  `testlog::event!("entry-opened", { "entry": id, "kind": "page" })`. The
  detail is handed to `json!` as written.
- **A detail given as a variable**, such as `testlog::event!("pane", state)`.
  `json!` on a variable would serialise it with a call that panics if
  serialisation fails, so this form serialises it with
  `serde_json::to_value` instead, and a failure logs `null`.

The arms are tried in order, so a bare identifier takes the first; anything
else is a single token tree (in practice a `{ … }` object) and takes the
second. A trailing comma is allowed in both.

The macro refers to the module as `$crate::testlog`, so it works from any
module of the binary. It is exported with `pub(crate) use event;` rather
than `#[macro_export]`, which makes it an ordinary item of this module:
callers name it by path as `testlog::event!` instead of finding it at the
crate root, and it stays private to the binary.

```rust
macro_rules! event {
    ($name:expr, $value:ident $(,)?) => {
        if $crate::testlog::enabled() {
            $crate::testlog::write($name, ::serde_json::to_value(&$value).unwrap_or_default());
        }
    };
    ($name:expr, $detail:tt $(,)?) => {
        if $crate::testlog::enabled() {
            $crate::testlog::write($name, ::serde_json::json!($detail));
        }
    };
}
pub(crate) use event;
```
