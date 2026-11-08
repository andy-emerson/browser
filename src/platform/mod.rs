//! Platform-specific code: placing views in the window, content rules,
//! engine settings wry doesn't expose, and stopping a load.

/// How long to wait for WebKit to compile the content rules before giving up.
pub const RULES_TIMEOUT: std::time::Duration = std::time::Duration::from_secs(15);

#[cfg(target_os = "linux")]
mod linux;
#[cfg(target_os = "linux")]
pub use linux::*;

#[cfg(target_os = "macos")]
mod macos;
#[cfg(target_os = "macos")]
pub use macos::*;
