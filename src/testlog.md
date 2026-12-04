# Test log: events for the integration tests

The integration tests (`tests/integration/run.py`) drive the real browser and
need to know what it did: which navigations it allowed, what pastes it
wrote to a shell, when a shell exited. This module lets the browser report those
events to a file the tests read.

Logging exists only in a build with the `test-hooks` feature, which the
integration tests build; in a plain build it is always off, and the browser
doesn't read the variable that would turn it on. In a test-hooks build,
logging is off unless the environment variable `MAKO_TEST_LOG` names a file.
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
added to, not replaced. The result is `None` when logging is off. A log that
is named but can't be opened stops the browser at its first event, loudly:
only a test build reads the variable, and a harness that gets no events
would otherwise wait out its own timeouts, showing the cause only as a
symptom (D86). In a plain build there is no file: `file` is always `None`.

```rust
#[cfg(not(feature = "test-hooks"))]
fn file() -> Option<&'static File> {
    None
}

#[cfg(feature = "test-hooks")]
fn file() -> Option<&'static File> {
    static FILE: OnceLock<Option<File>> = OnceLock::new();
    FILE.get_or_init(|| {
        let path = std::env::var("MAKO_TEST_LOG").ok()?;
        Some(std::fs::OpenOptions::new().create(true).append(true).open(path).expect("MAKO_TEST_LOG can't be opened"))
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
If logging is off it does nothing. Write errors are ignored: the file
opened, so a write that fails later is the disk's, and the browser goes on.

Most callers go through the `event!` macro below; a caller that works out
its detail only when `enabled()` says logging is on calls `write` itself, as
`main.rs` does when the window is resized.

`write` gets the file as `&'static File` and writes through the shared reference
(`std::io::Write` is implemented for `&File`), so no lock or `mut` static
is needed. Events come from more than one thread (the Markdown viewer's
answers its requests on one reader thread per view, `wrapper/mod.md`,
"One reader per view"),
so each line is made whole first and handed to the system in one write:
the file is opened for appending, so each write starts at the end
(POSIX), and a line this short is written whole by one call in practice
(seen on Linux), so two threads' lines don't interleave. `writeln!`
straight to the file wrote a line in pieces, and the `markdown-ways-in`
scenario once read a line broken by another thread's in the middle.

```rust
pub fn write(name: &str, detail: serde_json::Value) {
    let Some(mut f) = file() else { return };
    let t = mako::ui::Clock::unix_secs();
    let line = serde_json::json!({ "event": name, "detail": detail, "t": t });
    let _ = f.write_all(format!("{line}\n").as_bytes());
}
```

## The `event!` macro

Callers log with `testlog::event!(name, detail)`. The macro checks
`enabled()` first and builds the detail only when logging is on. The detail
is one token tree handed to `serde_json::json!` as written: an object
inline, such as `testlog::event!("entry-opened", { "entry": id, "kind":
"page" })`, or a variable, such as `testlog::event!("pane", state)`, which
`json!` serialises with `serde_json::to_value`. That panics if
serialisation fails, which the types logged so (derived `Serialize`, with
string keys) can't, and only in a test build. A trailing comma is
allowed.

The macro refers to the module as `$crate::testlog`, so it works from any
module of the binary. It is exported with `pub(crate) use event;` rather
than `#[macro_export]`, which makes it an ordinary item of this module:
callers name it by path as `testlog::event!` instead of finding it at the
crate root, and it stays private to the binary.

```rust
macro_rules! event {
    ($name:expr, $detail:tt $(,)?) => {
        if $crate::testlog::enabled() {
            $crate::testlog::write($name, ::serde_json::json!($detail));
        }
    };
}
pub(crate) use event;
```
