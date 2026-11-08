//! Event log for integration tests.
//!
//! When `UB_TEST_LOG` names a file, events are appended to it as one JSON
//! object per line. Otherwise nothing is written.

use std::io::Write;

pub fn event(name: &str, detail: serde_json::Value) {
    let Ok(path) = std::env::var("UB_TEST_LOG") else { return };
    let t = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0);
    let line = serde_json::json!({ "event": name, "detail": detail, "t": t });
    if let Ok(mut f) = std::fs::OpenOptions::new().create(true).append(true).open(path) {
        let _ = writeln!(f, "{line}");
    }
}
