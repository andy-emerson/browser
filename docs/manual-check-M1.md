# Manual check: M1 Foundation

Run on each platform before M1 can be called earned. Linux steps are also
covered by `tests/integration/run.py`; this check is for what a person has to
see or do, and for macOS, where the automated checks don't run.

## Setup

- **macOS:** Apple's command line tools (`xcode-select --install`) and Rust
  (rustup.rs). In the code folder: `cargo build`.
- **Linux:** `tests/support/setup-linux.sh` once, as root, on a test machine,
  then `cargo build`.
- A local app to test with. Any will do; the simplest is
  `python3 -m http.server 8000` run in any folder.

Start the browser with `cargo run`. Each step lists what to do and what you
should see. Write down any step that doesn't match.

## Steps

| # | Do | Expect |
|---|---|---|
| 1 | Start the browser. | One window: a navigation bar at the top (back, forward, reload, address field) and an empty page below. The cursor is in the address field. |
| 2 | Type `example.com` and press Return. | The page loads. The address shows `https://www.example.com/` or similar, with **example.com** in bold and the rest grey. |
| 3 | Click the address field. | The whole URL appears as plain text, selected, ready to edit. Press Escape: the bold display returns. |
| 4 | Type `en.wikipedia.org`, Return. Then click Back. | Back returns to example.com. Forward is now enabled; click it to return to Wikipedia. |
| 5 | On a slow page, click reload, then quickly click it again. | While loading, the reload button shows a cross (Stop). Clicking it stops the load. |
| 6 | Type `localhost:8000` (with the local app running). | It loads over plain `http://`. **localhost** is bold. |
| 7 | Type `http://example.com`. | Nothing loads. A notice says plain HTTP is only allowed for local apps. |
| 8 | Type `file:///etc/hosts`. | Nothing loads. A notice says local files can't be opened. |
| 9 | Type `mailto:someone@example.com`. | Nothing opens, no mail app starts. A notice says the link would open another app. |
| 10 | Type `https://user:pw@example.com`. | Nothing loads. A notice mentions a username or password. |
| 11 | Type `hello`. | A notice says it's not an address. |
| 12 | Sign in to any site that keeps you signed in. Quit and restart the browser. Go to the site again. | You are still signed in. |
| 13 | Drag a link or a file from another app onto the navigation bar. | Nothing happens; the bar doesn't navigate. |
| 14 | Resize the window, small and large. | The bar always spans the top; the page fills the rest; nothing overlaps. |
| 15 | On a page with a video, try its full-screen button. | The video does not take over the screen. (On macOS this is the one setting whose effect couldn't be checked before your run; note what happens.) |
| 16 | Type `javascript:alert(1)`. | Nothing runs; no dialog. A notice says script addresses can't be opened. |
| 17 | Start a download (any file download link). | Nothing is saved. A notice says downloads aren't available yet (they wait on gate G9). |
| 18 | Make the window narrow, then open a site with a long address. | The bold domain stays whole and visible; the address is cut with "…" before and after it instead. |
| 19 | On any page, open the browser's developer console if available, or a page that runs `window.close()`. | The page stays; the browser doesn't lose its content area. |

## Notes

- On macOS, site data lives in WebKit's default store (its location is chosen
  by WebKit), not in the browser's own data folder. That is by design (D28).
- Known limitation: a page that tries to navigate many times a second can
  cancel your own navigation away from it inside WebKit; you may need to try
  again. It can't reach anything it isn't allowed to.

- The terminal is not part of M1; it becomes the launch view in M2.
- Pop-ups are refused silently until M7 adds the banner.
