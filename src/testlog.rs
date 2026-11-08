//! Event log for integration tests.
//!
//! When `UB_TEST_LOG` names a file, events are appended to it as one JSON
//! object per line. Otherwise nothing is written, and `event!` doesn't build
//! its detail.

use std::fs::File;
use std::io::Write;
use std::sync::OnceLock;

/// The log file, opened on first use; `None` when logging is off or the
/// file can't be opened.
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

/// Writes an event to the log, if logging is on.
pub fn write(name: &str, detail: serde_json::Value) {
    let Some(mut f) = file() else { return };
    let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0);
    let line = serde_json::json!({ "event": name, "detail": detail, "t": t });
    let _ = writeln!(f, "{line}");
}

/// Logs an event, building its detail (`serde_json::json!` syntax) only when
/// logging is on. A detail given as a variable is serialised without
/// `json!`, which panics if serialisation fails; a failure logs `null`.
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
