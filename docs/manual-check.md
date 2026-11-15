# Manual check

One check for M1, M2, M3 and Simplify together, including the cleanup merged on master `ac35f08`. It's what a person runs on macOS, where nothing has been built yet, and it can be run on Linux too. On Linux the automated suite (`tests/integration/run.py`) covers most of it already; this check is for what a person has to see or do.

Each step says what to do and what you should see. Write down every step that doesn't match, with what you saw instead. The "macOS only" section at the end lists what has never been compiled or run on a Mac, and what to look for in the steps.

## Before you start

### Build and run

On macOS:

1. Install Apple's command line tools: `xcode-select --install`.
2. Install Rust from rustup.rs: `curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh`, then open a new terminal.
3. In the `code` folder, run `cargo build`.

On Linux, install the build packages (`libwebkit2gtk-4.1-dev`, version 2.40 or later, and `libgtk-3-dev`), then `cargo build`. (`tests/support/setup-linux.sh` is for the automated suite on a disposable test machine: it edits the system's trusted certificates.)

To quit, close the window.

### The data folder

The check uses a scratch data folder of its own, so it never touches your real navigator. In each terminal you use for the check, set:

```sh
export UB="$HOME/ub-check-data"
```

Start the browser, every time this check says so, from the `code` folder with:

```sh
UB_DATA_DIR="$UB" cargo run
```

The browser keeps `navigator.toml` (your rows) here, and on Linux also `content-rules` (compiled at launch). Pages keep nothing here. To reset it, quit the browser and run `rm -rf "${UB:?set UB first}"`, which does nothing if `UB` isn't set. Start from a reset folder.

### Test pages

Some steps need small pages of your own. Run this once to make them in `~/ub-test`:

```sh
mkdir -p ~/ub-test && cd ~/ub-test
head -c 100000 /dev/urandom > file.bin
cat > pixel.svg <<'EOF'
<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><rect width="40" height="40" fill="green"/></svg>
EOF
cat > index.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Test pages</title>
<p><a href="probe.html">probe</a> · <a href="store.html">store</a> · <a href="fullscreen.html">fullscreen</a> ·
<a href="ticks.html">ticks</a> · <a href="close.html">close</a> · <a href="popup.html">popup</a> ·
<a href="mic.html">mic</a> · <a href="frame.html">frame</a> · <a href="file.bin">download</a> · <a href="test.pdf">pdf</a></p>
<p><a href="http://example.com/">a public plain-HTTP link</a></p>
<p><input placeholder="a text field"></p>
EOF
cat > arrived.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Arrived</title><h1>Arrived on localhost</h1>
EOF
cat > probe.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Probe</title>
<p>Image from localhost: <img src="http://localhost:8000/pixel.svg?from=probe-img" onload="r('img','loaded')" onerror="r('img','refused')"> <b id="img">waiting</b></p>
<p>Fetch to localhost: <b id="fetch">waiting</b></p>
<p><a href="http://localhost:8000/arrived.html">A link to localhost</a></p>
<p><button onclick="location.href='http://localhost:8000/arrived.html?code=123'">A sign-in redirect to localhost</button></p>
<script>
function r(id, t) { document.getElementById(id).textContent = t; }
fetch('http://localhost:8000/arrived.html?from=probe-fetch').then(() => r('fetch', 'reached'), () => r('fetch', 'failed'));
</script>
EOF
cat > store.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Store</title>
<p>Cookie: <b id="c"></b> · Local storage: <b id="l"></b></p>
<button onclick="const v=Math.random().toString(36).slice(2,8);document.cookie='me='+v+';max-age=86400';localStorage.me=v;show()">Remember me</button>
<script>function show(){c.textContent=document.cookie||'none';l.textContent=localStorage.me||'none'}show()</script>
EOF
cat > fullscreen.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Full screen</title>
<p><button id="go">Full screen</button> <button id="late">Full screen in 1 second</button>
<label><input id="hold" type="checkbox"> Try to keep Esc</label></p>
<p><input placeholder="type here"> <b id="s">not full screen</b></p>
<script>
const s = document.getElementById('s'), hold = document.getElementById('hold');
const go = () => document.documentElement.requestFullscreen().catch(e => s.textContent = 'refused: ' + e.name);
document.getElementById('go').onclick = go;
document.getElementById('late').onclick = () => setTimeout(go, 1000);
addEventListener('keydown', e => { if (e.key === 'Escape' && hold.checked) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
document.addEventListener('fullscreenchange', () => {
  s.textContent = document.fullscreenElement ? 'full screen' : 'not full screen';
  if (!document.fullscreenElement && hold.checked) go();
});
</script>
EOF
cat > ticks.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Ticks 0</title><h1 id="t">0</h1>
<script>let n=0;setInterval(()=>{n++;document.title='Ticks '+n;t.textContent=n},1000)</script>
EOF
cat > close.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Close</title>
<button onclick="window.close()">window.close()</button>
<script>setTimeout(() => window.close(), 500)</script>
EOF
cat > popup.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Pop-ups</title>
<p><a href="arrived.html" target="_blank">A link to a new window</a></p>
<p><button onclick="window.open('arrived.html')">window.open</button></p>
EOF
cat > mic.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Microphone and camera</title>
<p><button onclick="ask({audio:true},r)">Ask for the microphone</button> <b id="r">not asked</b></p>
<p><button onclick="ask({video:true},v)">Ask for the camera</button> <b id="v">not asked</b></p>
<script>
function ask(what, out) {
  try { navigator.mediaDevices.getUserMedia(what).then(() => out.textContent = 'GRANTED', e => out.textContent = 'refused: ' + e.name); }
  catch (e) { out.textContent = 'no access: ' + e.name; }
}
</script>
EOF
cat > frame.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Frame</title>
<p><a href="arrived.html">A link in this local page</a></p>
<iframe src="https://example.com/" width="500" height="200"></iframe>
EOF
cat > serve.py <<'EOF'
# The test pages' server: the folder's files, plus /slow (answers after
# 10 seconds) and /redirect?to=URL (a redirect to URL).
import http.server, time, urllib.parse
class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        if url.path == "/slow":
            time.sleep(10)
            body = b"<!doctype html><title>Slow</title><h1>Slow page loaded</h1>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif url.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", urllib.parse.parse_qs(url.query).get("to", ["/"])[0])
            self.send_header("Content-Length", "0")
            self.end_headers()
        else:
            super().do_GET()
http.server.ThreadingHTTPServer(("", 8000), Handler).serve_forever()
EOF
```

Copy any PDF into `~/ub-test` as `test.pdf`. Then serve the folder, and leave this terminal open:

```sh
cd ~/ub-test && python3 serve.py
```

Its log is how you see what reached the server: each request is a line such as `"GET /pixel.svg?from=probe-img HTTP/1.1" 200`. It listens on every interface, so other devices on your network can reach it too; on macOS, allow Python when the firewall asks. Your machine's address on the local network is `ipconfig getifaddr en0` on macOS, `hostname -I` on Linux; below it's written `192.168.x.x`.

A probe page opened as a file counts as a public page for the local-network guard, so it stands in for a public site trying to reach your machine.

## Steps

### Launch and the empty view

| # | Do | Expect |
|---|---|---|
| 1 | Start the browser with a reset data folder. | One window: the bar at the top (menu button, back, forward, reload, address field) and nothing below it. The address field shows the hint "Type an address, or click New in the menu". The pane is closed. |
| 2 | In a terminal outside the browser, run `pgrep -l -P $(pgrep -nf target/debug/untitled-browser)`. (On macOS, `pgrep` leaves out its own ancestors, so run from a terminal inside the browser it finds nothing.) | No shell (such as `zsh` or `bash`) is listed: nothing runs until you choose (D54). On Linux, WebKit's own processes (`WebKitWebProcess`, `WebKitNetworkProcess`) may be listed; only a shell would be wrong. |
| 3 | Make the window small, then large. | The bar always spans the top and nothing overlaps. The window doesn't shrink below its minimum size. |

### The bar and addresses

| # | Do | Expect |
|---|---|---|
| 4 | Click the address field, type `example.com` and press Return. | The page loads over HTTPS in a new row. The address shows `https://example.com/` or similar, with **example.com** emphasized and the rest de-emphasized. |
| 5 | Click the address field. Then press Escape. | The whole URL shows as plain text, selected, ready to edit. Escape brings the emphasized display back. |
| 6 | Type `en.wikipedia.org/wiki/Web_browser`. Click Back, then Forward. Then Reload. | Back returns to example.com, Forward to Wikipedia, and Reload reloads it. **wikipedia.org** is the emphasized part. |
| 7 | Make the window narrow, on a page with a long address. | The emphasized domain stays whole; the address is cut with "…" around it. |
| 8 | Type `javascript:alert(1)`. | Nothing runs and no dialog appears. The notice says "Refused: a typed address can't run a script". |
| 9 | Type `https://user:pw@example.com`. | Nothing loads. The notice says "Refused: address contains a username or password". |
| 10 | Type `youtube.com/@YouTube`. | It opens: an `@` after the first `/` is part of the address, not a password. |
| 11 | Type `hello`. | Nothing loads. The notice says "Not a valid address". |
| 12 | Click in the address field, or type a key there. Then make the notice again (step 11), open the pane, and click a row or a button in it. | Each time, the notice goes. |
| 13 | Type `file:///etc/hosts`. | The file opens and shows as text. |
| 14 | Type `mailto:someone@example.com`. Then type `data:text/html,<h1>hi</h1>`. | Both open (D20): the mail app opens, if one is set up, and the data page shows "hi". |
| 15 | Type `localhost:8000`. | The test pages' index opens over plain `http://`, with **localhost** emphasized. |
| 16 | Type `192.168.x.x:8000` (your machine's address, without `http://`). Also type your router's address, such as `192.168.1.1`, if it has a web page. | Both open over plain `http://`. |
| 17 | Type `http://example.com`. Then, on the test index, click "a public plain-HTTP link". | Neither opens. Both give the notice "Refused: plain HTTP is only allowed on your local network". |
| 18 | Type `localhost:8000/slow` (it answers after 10 seconds; `httpbin.org/delay/10` is a public one), and click the reload button while it loads. | While it loads, the button shows Stop. Clicking it stops the load. The address field never shows the stopped address, even briefly. |
| 19 | Drag a link or a file from another app onto the bar. | Nothing happens; the bar doesn't navigate. |

### Pages and the navigator

| # | Do | Expect |
|---|---|---|
| 20 | Reset the data folder and start the browser. Open the menu (the button at the left of the bar). | The pane opens on the left, holding the navigator and "New terminal". The view moves right to make room. Click the menu button again: the pane closes and leaves nothing on screen. |
| 21 | Open the pane. Click New terminal. | A terminal opens in a new row at the end, selected, with your usual shell. |
| 22 | In the terminal's row, type `example.com` in the address field. | The terminal's shell ends and the page opens in its place, in the same row (D42). |
| 23 | Click New terminal. In its row, type `http://example.com`. | Refused, with the notice from step 17. The shell is still running (it still takes typing), and no row is added. |
| 24 | In that terminal's row, type `localhost:8000`. Its pill now shows the page's title, "Test pages", with the host beneath. Drag that pill onto the right half of the `example.com` row. | The two pages pair in one row, "Test pages" on the right, side by side 50/50. The other row disappears. |
| 25 | Click the left page, then the right page. | The page clicked last is focused: the bar shows its address and the other page is dimmed. |
| 26 | Click into the text field on the right page and type. Press Tab six times and type again. | All the text goes to the right page. Tab never moves the keys to the left page, the bar or the pane. |
| 27 | With the right page focused, click Back, Forward and Reload. | Each acts on the right page only. |
| 28 | Drag the divider between the pages left and right, well over each page. Then try with the right mouse button. | Both pages follow the pointer, and neither gets narrower than its minimum. The right button does nothing. |
| 29 | Click New terminal, which adds a second row. Then select the pair's row again. | The divider is back at 50/50. |
| 30 | Hover a pill. | Its close button appears. A running page shows a dot. |
| 31 | Drag the terminal's row by its grip above the pair's row. | The rows change places. |
| 32 | Click the pair's unpair button. | It becomes two rows, left page first. |
| 33 | Close a page with its pill's close button. | It leaves the navigator; a row left empty disappears. |
| 34 | Open `localhost:8000/ticks.html` in a row, then quit and restart. | The rows, sides and order are as you left them. Nothing is selected and nothing runs: the empty view, as in step 1. |
| 35 | Select the ticks row and let it count. In another terminal, run `pkill -TERM -f target/debug/untitled-browser`. Restart. | The ticks pill shows a recent count, not "Ticks 0": a page's title is held in memory and saved on the signal. |
| 36 | Close pages until nothing is left. Then type `example.com`. | The empty view, as in step 1. The page opens in a new row. |
| 37 | Quit, add a stray line such as `oops` to `"$UB/navigator.toml"`, and restart. | The navigator starts empty. The pane says the saved navigator couldn't be read and names the copy it kept (`navigator.toml.damaged-…`). |
| 38 | Quit, and in `navigator.toml` change one id to `e999999999`. Restart. | As in step 37: the file is set aside and the navigator starts empty (B12). |

### Isolation

| # | Do | Expect |
|---|---|---|
| 39 | Reset the data folder. Open `localhost:8000/store.html` and click Remember me. Open the same address in a second row. | The second page shows "none" for both: each page has its own store (D46). |
| 40 | Sign in to a real site in one page. Open the same site in another page. | The second page isn't signed in. |
| 41 | Quit and restart. Open both pages again. | Nothing is remembered: store.html shows "none", and the site isn't signed in. The data folder holds only `navigator.toml`, and on Linux `content-rules`. |
| 42 | Quit. Run `mkdir -p "$UB/site-data" && touch "$UB/site-data/old-cookie"`. Start the browser. | The `site-data` folder is gone (D65). Nothing else in the folder changed. |
| 43 | Drag text, a link and a file from another app onto the pane and onto a terminal. | Nothing reaches them: no text, no message. The source app doesn't report a move. |

### The local network

| # | Do | Expect |
|---|---|---|
| 44 | Type `file://` followed by the full path of `~/ub-test/probe.html` (for example `file:///Users/you/ub-test/probe.html`). | The image says "refused" and the fetch "failed", and the server log shows no request with `from=probe`: a public page can't reach a local server in the background. |
| 45 | On that page, click "A link to localhost". Go back, and click "A sign-in redirect to localhost". | Both open "Arrived on localhost" as its own page. |
| 46 | Type `localhost:8000/probe.html`. | The image loads, the fetch says "reached", and the log shows both `from=probe` requests: a local app may reach the local network. |
| 47 | Type `https://httpbin.org/redirect-to?url=http://localhost:8000/arrived.html` (a public site redirecting to localhost, as a sign-in callback does). If httpbin.org can't be reached or refuses the redirect, type `localhost:8000/redirect?to=http://localhost:8000/arrived.html`; that checks only that a redirect is followed, and step 45 stands in for the public one. | "Arrived on localhost" opens. |

### Full screen

| # | Do | Expect |
|---|---|---|
| 48 | Pair `localhost:8000/fullscreen.html` with another page, with the pane open. On the full-screen page, click Full screen. | Linux: the main window goes full screen showing only that page: no bar, pane, divider or other page, and no notice. macOS: WebKit moves the page into a full-screen window of its own; the main window is left as it was. WebKit shows no notice on macOS (D87). |
| 49 | Press a key other than Esc (on Linux, also not `f`), or click in the page. | The page stays full screen. |
| 49a | In full screen, type `f` in the page's text field. | Linux: full screen ends (WebKitGTK's own key, D66, B34). macOS: expect the `f` to be typed and the page to stay full screen; note what happens. |
| 50 | Click in the page's text field, then press Esc. | Full screen ends. The pane, the pair and the divider are as they were before. On macOS the main window never changed while the page was full screen. |
| 51 | Linux only. Tick "Try to keep Esc", click Full screen, and press Esc. | Full screen ends anyway, and stays ended. (On macOS a page can't keep Esc at all, D87.) |
| 52 | Click "Full screen in 1 second", then at once click the other page of the pair. | Nothing goes full screen: only the shown, focused page may. The page says "refused". |
| 53 | On a video site, use the video's full-screen button. Press Esc. | The video fills the screen, with nothing of the browser's; Esc ends it. |

### Pages

| # | Do | Expect |
|---|---|---|
| 54 | Open `localhost:8000/test.pdf`, and a PDF on any public site. | Each displays (B11). |
| 55 | Open `localhost:8000/close.html` and wait, then click its button. | The page stays. |
| 56 | Open `localhost:8000/popup.html`. Click the link, then the button. | No window opens. Each time, the notice says "Refused: the page tried to open a new window". |
| 57 | On the test index, click "download". | Nothing is saved. The notice says "Refused: downloads aren't available yet". |
| 58 | Open `localhost:8000/mic.html` and click both buttons. | Linux: "refused: NotAllowedError" for each, and no prompt (the engine refuses; prompts are M6). macOS: see "The microphone and camera" below. |

### The terminal

| # | Do | Expect |
|---|---|---|
| 59 | Click New terminal. Run `echo hello`, then `vim` (or `nano`) and quit it, then `top` and quit it. | Output appears. The editor and `top` draw correctly; quitting returns to the prompt. |
| 60 | Resize the window, then run `stty size`. | The size printed matches the terminal. |
| 61 | Copy one line, `echo one`, and paste it into the terminal (right-click › Paste). | It appears at the prompt and doesn't run until you press Return. |
| 62 | Copy two lines, `echo one` and `echo two`, and paste them. | Refused, with a notice that the paste contains a line break. Nothing reaches the prompt. |
| 63 | Copy text with a hidden character (macOS: `printf 'echo hi\xe2\x80\x8b' \| pbcopy`; Linux: the same into `wl-copy` or `xclip -selection clipboard`) and paste it. | Refused, with a notice naming the character (U+200B). Nothing reaches the prompt. |
| 64 | Copy a 100,000-character line (macOS: `head -c 75000 /dev/urandom \| base64 \| tr -d '\n' \| pbcopy`; Linux: the same, ending in `wl-copy` or `xclip -selection clipboard` instead of `pbcopy`). Type `printf %s '`, paste, type `' \| wc -c` and press Return. | It prints 100000. The browser stays responsive. |
| 65 | Run `yes`, wait two seconds, press Ctrl-C. | Output stops at once and the prompt returns. |
| 66 | Run `sleep 300`, and while it runs close the terminal with its close button. In another terminal, run `pgrep -fl "sleep 300"`. | Nothing is found: closing ended what was attached. |
| 67 | In a terminal, run `nohup sleep 300 >/dev/null 2>&1 &`, then close it. In another, run `pgrep -fl "sleep 300"`, then `pkill -f "sleep 300"`. | The detached `sleep` is still running, and `pkill` ends it (D53). |
| 68 | In a terminal, run `exit`. | Its page closes and leaves the navigator. No notice, and no "shell has exited" line. |
| 69 | In a terminal, run `exec false`. | Its page closes, and a notice says "The shell ended with an error (exit status 1)." |
| 70 | With one terminal left and nothing else, run `exit` in it. | The empty view. No new terminal starts by itself; New terminal still works. |

### Hidden pages keep running

| # | Do | Expect |
|---|---|---|
| 71 | Open `localhost:8000/ticks.html`, and in a terminal run `for i in $(seq 1 1000); do echo $i; sleep 1; done`. Select another row for a minute, with the pane open. | The ticks pill's title keeps counting while hidden. Back on each row, the count and the terminal's output are about a minute further on (D30). |

### A known limitation

A page that navigates many times a second can cancel your own navigation away from it inside WebKit, so you may need to try again (B2). It reaches nothing it isn't allowed to.

## macOS only

None of this has been compiled or run on a Mac. It was written to match the Linux code, from reading. For each item, note what you saw.

- **Build.** `cargo build` has no warnings, and `cargo test` passes. `src/wrapper/macos.md` has never been compiled, including its full screen, its loading watch and its signal handling: note every error. The shell tests in `src/viewer.tests.md` read Linux's `/proc` and are expected to fail on a Mac: note which fail. The master-handle tests there are compiled only on Linux. Don't run `tests/integration/run.py`; it needs Linux.
- **Content rules.** If WebKit can't compile the rules' regex groups, the browser exits at launch with "content rules failed to compile" in the terminal. If it starts, steps 44 to 47 check the rules work. WebKit keeps the compiled rules itself, not in `$UB`, so expect no `content-rules` there; a compiled rule list may appear under `~/Library/WebKit`.
- **Typed `file:` URLs.** wry loads every URL with `loadRequest`, and WKWebView normally needs `loadFileURL` for files, so a typed `file:` URL may fail. Steps 13, 44 and 45 depend on it; if it fails, note how, and steps 44 and 45 can't be run.
- **Local network permission.** macOS 15 asks before an app reaches devices on the local network, and may block step 16's machine address and the router. Note whether it asks, and what happens if you refuse.
- **Several views (A1).** Every view lands in its place and resizes with the window (steps 3, 20, 24).
- **Clicks.** A click in each half of a pair is reported for the view it landed in (step 25). The click monitor and its coordinate check are new macOS code. Look for the wrong page getting focus.
- **Focus lock (B31).** Not done on macOS: `set_focusable` and the window's focus hold are Linux-only. In step 26, press Tab repeatedly in the right page: note whether the keys move to the left page, the bar or the pane. Also try a page's own `window.focus()`.
- **Dimming.** Not done on macOS. Expect no dimming in step 25.
- **Divider.** Not done on macOS. Expect no divider to drag in steps 28 and 29; a pair stays 50/50.
- **Drag guard.** Not done on macOS, so drops from outside may reach the bar, the pane or a terminal (steps 19, 43). Check that drags inside the pane still work (steps 24, 31).
- **Per-page stores (A3).** Steps 39 to 41 depend on wry giving each incognito view its own store, never written to disk. Also look in `~/Library/WebKit` and `~/Library/Caches` for site data under the browser's name.
- **Stop.** Stop shows from a load's start until it finishes or fails, following WebKit's own loading state (D76, step 18). Note if it stays after the page has loaded.
- **The user-navigation mark (B9).** There's no failed-load hook, so the mark of your navigation lasts until the next commit. Type an address that fails, such as `https://localhost:9`: the bar should show Stop and then reload. Note what it shows. The next commit counts as yours: at most one extra save.
- **Redirects in frames (B3).** macOS judges navigations without redirect information. Open `localhost:8000/frame.html` (a local page framing a public one) and click its link: it may do nothing until the page is reloaded. Note what happens.
- **The terminal's wait (B13).** It uses `select`, limited to 1,024 file descriptors. A terminal that prints nothing, or stops taking keys, is this failing (step 59). Open many terminals and pages, and note if any terminal stops responding.
- **`window.close()` (B13).** Nothing prevents it on macOS. Note whether the page vanishes, goes blank or crashes the browser (step 55).
- **Pastes (A4).** The paste check runs before text reaches the shell (steps 61 to 63).
- **Pop-ups (A6).** Step 56.
- **Full screen.** WebKit moves the page into a full-screen window of its own (D66).
  - Does WebKit's own full-screen window appear, with the main window unchanged (step 48)?
  - Does Esc always exit, from the text field and with "Try to keep Esc" ticked (steps 50, 51)?
  - Does the page come back to its place and size in the pair (step 50), also after you switch to the main window and select another row while it's full screen?
  - Is a page that isn't shown and focused refused (step 52)? This depends on preferences changed after the view is built taking effect (B33).
  - Before macOS 13 the browser hears nothing of full screen, so there is no backstop (B33). Note your macOS version.
  - **Closing a full-screen page (B30).** Make the main window full screen with its green button. Pair `localhost:8000/fullscreen.html` with another page and click Full screen. Switch back to the main window and close the full-screen page with its pill's close button. The main window should stay full screen; note if it leaves full screen, or anything else changes.
- **Copy and paste.** Try ⌘C and ⌘V between a page, the address field, the terminal and other apps. wry apps may need an Edit menu for these, and the browser has no menu yet. Use right-click › Paste where ⌘V does nothing.
- **Quitting.** With no menu, ⌘Q probably does nothing; close the window instead. Note what it does.
- **Dropping a file onto a page.** Accepting it waits for M4. Note what happens: nothing, the file opening in the page, or anything else.
- **The microphone and camera (step 58).** There's no fake-device pre-test on macOS: WKWebView has no public setting for fake devices (D75). Try both with real devices attached. With no handler set, wry 0.57 may grant them on macOS 12 and later (B21), so the page may say "GRANTED", or macOS may ask for access. Before calling a failure a bug, check System Settings › Privacy & Security › Microphone and Camera for the browser. Record what happens.
- **Termination signals (`dispatch2`, D58, D69).** Never compiled: note any build error. Start `target/debug/untitled-browser` from a terminal, with `UB_DATA_DIR="$UB"`. Then, one run each, send SIGTERM (`kill -TERM`), SIGINT (Ctrl-C in that terminal) and SIGHUP (`kill -HUP`): each should save (step 35) and exit with status 0 (`echo $?`). Also run `target/debug/untitled-browser & kill -TERM $!` at once: it may exit 0, or keep running if the signal came in the instant before the signal sources were registered (accepted by D58); note which. In a browser terminal, run `sleep 300`, and `kill -TERM` it from outside: it ends, so the shell's programs don't inherit the ignored signal.
