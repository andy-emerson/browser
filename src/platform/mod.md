# Platform: the boundary around engine- and OS-specific code

The browser embeds the operating system's own WebKit through tao (windows)
and wry (web views). wry hides most of the differences between platforms,
but not all of them. Everything the browser needs that wry doesn't give it
the same way everywhere lives behind this boundary, in one module per
platform (D49):

- the **container** the views are placed in, how a view is moved and
  sized inside it, the dimming of an unfocused view, and the divider
  between the two pages of a pair;
- **building a content view** with the engine's own navigation and load
  hooks;
- which view was **clicked**, keeping the **focus** on one view, and
  refusing **drags** from outside a trusted view;
- the **content rules**: compiling the request policy's content-blocking
  rules (see `content_rules.rs`) and attaching them to a content view;
- **engine settings** wry doesn't expose, which harden a content view;
- a page going **full screen** (only the shown, focused page) and leaving
  it, Esc always leaving it wherever the keyboard is, and the notice that
  says so (D20);
- following a view's **address and history**, and asking where back or
  forward would go;
- **stopping a load**, and, in a test-hooks build, waking the event loop at
  a deadline;
- **termination signals** (SIGTERM, SIGINT, SIGHUP), turned into a call the
  event loop hears about, so the browser can save and exit cleanly.

On Linux (`linux.md`) the engine is WebKitGTK; on macOS (`macos.md`) it is
WKWebView. Windows is designed for but not built (D49): a Windows module
using WebView2 would be a third file here offering the same items, so that
no shared code has to change. There is no Windows branch yet, so the browser
itself doesn't compile for Windows. This module is declared in `main.rs`,
not in the library (`lib.rs`), which is what lets the shared library be
compiled for Windows as a check.

Both modules offer the same items: `Container` (with its `dim`,
`set_focusable`, `add_divider`, `watch_full_screen`, `full_screen_notice`
and `place_full_screen_notice`), `Divider` (with its `place`),
`ContentRules`, `FullScreen`, `FullScreenWatch`, `MainLoad`, `UrlWatch`,
`build_content`, `compile_content_rules`, `guard_drags`,
`harden_content_view`, `history_url`, `install_url_watch`, `on_click`,
`catch_termination` (with its `Termination`), `allow_full_screen`, `place`
and `stop`, and, only when the `test-hooks` feature is on, `wake_at`. Where
a platform can't do what an item asks, the item does less, and its file
says so.

## Waiting for the content rules

Both platforms compile the content rules by handing them to WebKit and
waiting for its answer. The browser shows no web content before the rules
are in place (`main.rs` exits if they don't compile), so the launch waits
for that answer, however long it takes: the wait is woken by WebKit's
callback, with no clock and no time limit.

## Choosing the platform

Exactly one platform module is compiled, chosen by the target operating
system, and its items are re-exported, so the rest of the browser writes
`platform::place` and never names a platform. The files these declarations
load are `linux.rs` and `macos.rs` beside this module's own generated file,
in `tangled/platform/`, which `build.rs` tangles from `linux.md` and
`macos.md`.

```rust
#[cfg(target_os = "linux")]
mod linux;
#[cfg(target_os = "linux")]
pub use linux::*;

#[cfg(target_os = "macos")]
mod macos;
#[cfg(target_os = "macos")]
pub use macos::*;
```
