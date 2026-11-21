# Manual check

One check for M1, M2, M3, Simplify and M4 together. It's what a person runs on macOS, and it can be run on Linux too. On Linux the automated suite (`tests/integration/run.py`) covers most of it already; this check is for what a person has to see or do, or what needs a real Mac, a real sleep and wake, or another app.

Steps 1 to 71 are the earlier milestones', changed where M4 changed them (each change names its decision). Steps 72 onwards are M4's. Each step says what to do, what you should see, and the decision it checks. Write down every step that doesn't match, with what you saw instead. The "macOS only" section at the end says what has been run on a Mac and what hasn't, and what to look for in the steps.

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

The browser keeps `navigator.toml` (your rows) here; `block-lists` (EasyList and EasyPrivacy and the rules made from them, downloaded at first launch); and on Linux also `content-rules` (the local-network rules, compiled at launch). Pages keep nothing here. To reset it, quit the browser and run `rm -rf "${UB:?set UB first}"`, which does nothing if `UB` isn't set. Start from a reset folder.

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
<p><a href="downloads.html">downloads</a> · <a href="signin.html">sign-in</a> · <a href="dialogs.html">dialogs</a> · <a href="logger.html">logger</a> ·
<a href="drop.html">drops</a> · <a href="copy.html">copy</a> · <a href="upload.html">upload</a> ·
<a href="ads.html">ads</a> · <a href="hop.html">hop</a> · <a href="anchor.html">anchoring</a></p>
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
<p><button onclick="setTimeout(() => s.textContent = window.open('arrived.html') ? 'opened' : 'refused', 10000)">window.open in 10 seconds</button> <b id="s"></b></p>
<p><a href="downloads.html" target="_blank">The downloads page in a new window</a> ·
<a href="anchor.html" target="_blank">The anchoring page in a new window</a> ·
<a href="listed.html" target="_blank">The ads page in a new window</a></p>
EOF
cat > signin.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Sign-in</title>
<p>Cookie here: <b id="c"></b></p>
<p><button onclick="document.cookie='who=me-'+Math.random().toString(36).slice(2,6)+';max-age=3600';c.textContent=document.cookie;window.open('signin-popup.html','signin','width=400,height=300')">Sign in with a pop-up</button></p>
<p>Result: <b id="r">none yet</b></p>
<script>
c.textContent = document.cookie || 'none';
addEventListener('message', e => { if (e.origin === location.origin) r.textContent = e.data; });
</script>
EOF
cat > signin-popup.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Sign-in window</title>
<p>The opener's cookie, seen here: <b id="c"></b> · Link to the opener: <b id="o"></b></p>
<p><button onclick="opener.postMessage('signed in as '+document.cookie, location.origin); window.close()">Finish signing in</button></p>
<script>c.textContent = document.cookie || 'none'; o.textContent = window.opener ? 'kept' : 'none';</script>
EOF
cat > dialogs.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Dialogs</title>
<p><button onclick="alert('An alert')">alert</button>
<button onclick="r.textContent='confirm: '+confirm('A confirm')">confirm</button>
<button onclick="r.textContent='prompt: '+prompt('A prompt','typed')">prompt</button> <b id="r"></b></p>
<p><a href="dialogs.html?onload">This page with an alert at load</a> · <a href="/auth">A page behind a sign-in box</a> ·
<a href="/auth-image">A protected page with a protected image</a></p>
<p><button onclick="setTimeout(() => alert('An alert from a hidden row'), 5000)">alert in 5 seconds</button> ·
<a href="dialogs.html?loop">A page that alerts for ever</a> ·
<a href="stall.html">A page still loading, with an alert</a></p>
<p><iframe src="http://127.0.0.1:8000/dialog-frame.html" width="400" height="60"></iframe></p>
<script>if (location.search === '?onload') alert('An alert nobody clicked for');
if (location.search === '?loop') for (let n = 1; ; n++) alert('Alert ' + n);</script>
EOF
cat > stall.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Still loading</title>
<p>This page is still loading for 10 seconds (its image comes from <code>/slow</code>); an alert shows after 1 second.</p>
<img src="/slow?from=stall" alt="the slow image">
<script>setTimeout(() => alert('An alert while the page loads'), 1000);</script>
EOF
cat > logger.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Logger</title>
<p>keydown: <b id="kd">0</b> · keyup: <b id="ku">0</b> · mousemove: <b id="mm">0</b></p>
<p><button onclick="const i = new Image(); i.src = '/auth-fresh.svg?n=' + Date.now(); document.body.append(i)">Ask for a sign-in</button></p>
<script>
for (const [type, id] of [['keydown', 'kd'], ['keyup', 'ku'], ['mousemove', 'mm']])
  addEventListener(type, () => { const b = document.getElementById(id); b.textContent = +b.textContent + 1; }, true);
</script>
EOF
cat > dialog-frame.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>A frame from another host</title>
<button onclick="alert('An alert from the frame')">alert from the frame</button>
EOF
cat > downloads.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Downloads</title>
<ul>
<li><a href="file.bin">file.bin</a> (download it twice: the names clash)</li>
<li><a href="/big">A slow 20 MB download</a> (about 15 seconds)</li>
<li><a href="/cut?n=1">A 100 KB download cut off at 20 KB</a> (<a href="/cut?n=2">another</a>)</li>
<li><a href="/named?name=..">A download the site names <code>..</code></a></li>
<li><a href="/named?name=..%2F..%2Fescape.txt">A download the site names <code>../../escape.txt</code></a></li>
<li><a id="longname">A download with a 304-byte name</a></li>
</ul>
<script>longname.href = '/named?name=' + encodeURIComponent('é'.repeat(150) + '.txt');</script>
EOF
cat > drop.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Drops</title>
<div id="zone" style="border:3px dashed #888;padding:40px">Drop zone</div>
<p><button onclick="alert('An alert over the drop page')">alert</button></p>
<p>Got: <b id="g">nothing</b></p>
<p>Links to drag: <a href="https://example.com/">a web link</a> · <a href="data:text/html,hi">a data link</a> · <a href="file:///etc/hosts">a file link</a></p>
<p style="height:300px">No drop zone here.</p>
<script>
zone.addEventListener('dragover', e => e.preventDefault());
zone.addEventListener('drop', e => {
  e.preventDefault();
  const f = [...e.dataTransfer.files].map(x => x.name), t = e.dataTransfer.getData('text/plain');
  g.textContent = (f.length ? 'files: ' + f.join(', ') : 'no files') + ' · text: ' + (t || 'none');
});
</script>
EOF
cat > copy.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Copy</title>
<p><button id="b">Copy on click</button> <button id="late">Copy in 10 seconds</button> Or press the C key on this page.</p>
<p><b id="s">nothing copied</b></p>
<p><input placeholder="paste here"></p>
<script>
let n = 0;
function put(how) {
  const t = how + '-' + (++n);
  if (!navigator.clipboard) { s.textContent = 'no clipboard API'; return; }
  navigator.clipboard.writeText(t).then(() => s.textContent = 'copied ' + t, e => s.textContent = 'refused (' + how + '): ' + e.name);
}
b.onclick = () => put('click');
late.onclick = () => setTimeout(() => put('late'), 10000);
addEventListener('keydown', e => { if (e.key === 'c' && e.target.tagName !== 'INPUT') put('key'); });
put('load');
</script>
EOF
cat > upload.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Upload</title>
<p><input type="file" id="f" multiple></p><ul id="l"></ul>
<script>f.onchange = () => { l.textContent = ''; for (const x of f.files) { const li = document.createElement('li'); li.textContent = x.name + ' (' + x.size + ' bytes)'; l.append(li); } };</script>
EOF
cat > ads.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Ads</title>
<p>An ad script (EasyList): <b id="a">waiting</b></p>
<p>A tracker script (EasyPrivacy): <b id="t">waiting</b></p>
<p>A script on no list: <b id="u">waiting</b></p>
<p>This page <a href="http://localhost:8000/ads.html">on localhost</a> · <a href="http://127.0.0.1:8000/ads.html">on 127.0.0.1</a></p>
<script>
function load(id, src) {
  const s = document.createElement('script');
  s.src = src;
  s.onload = () => document.getElementById(id).textContent = 'loaded';
  s.onerror = () => document.getElementById(id).textContent = 'BLOCKED';
  document.head.append(s);
}
load('a', 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js');
load('t', 'https://www.google-analytics.com/analytics.js');
load('u', 'https://cdnjs.cloudflare.com/ajax/libs/jquery/3.7.1/jquery.min.js');
</script>
EOF
cp ads.html listed.html
cat > hop.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Hop</title>
<p>Each time the pointer leaves this page, the page changes its address: <b id="n">0</b></p>
<script>let k = 0; document.addEventListener('mouseout', e => { if (e.relatedTarget === null) { history.replaceState(null, '', '?left=' + (++k)); n.textContent = k; } });</script>
EOF
cat > anchor.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Anchoring</title>
<style>button { width: 480px; font-size: 16px; padding: 12px } .ad { background: #fcc; height: 250px; margin: 8px 0 }</style>
<div id="above"></div>
<p>Clicks: <b id="log">none</b></p>
<p><button id="grow">Point at me and keep still: a block appears above me</button></p>
<p><button id="swap">Point at me and keep still: I'm swapped for an ad</button></p>
<p><label><input type="checkbox" id="tick"> Add a block at the top every 3 seconds</label></p>
<div id="filler"></div>
<script>
const clicked = what => log.textContent = what + ' at ' + new Date().toLocaleTimeString();
const add = () => { const d = document.createElement('div'); d.className = 'ad'; d.textContent = 'An inserted block'; above.prepend(d); };
grow.onclick = () => clicked('the grow button');
grow.onmouseenter = () => setTimeout(add, 1000);
swap.onclick = () => clicked('the swap button');
swap.onmouseenter = () => setTimeout(() => {
  const ad = document.createElement('button');
  ad.textContent = 'AN AD, in the same place';
  ad.onclick = () => clicked('THE AD');
  swap.replaceWith(ad);
}, 1000);
let every;
tick.onchange = () => { clearInterval(every); if (tick.checked) every = setInterval(add, 3000); };
for (let i = 1; i <= 100; i++) { const p = document.createElement('p'); p.textContent = 'Line ' + i; filler.append(p); }
</script>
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
# The test pages' server: the folder's files, plus
#   /slow             answers after 10 seconds;
#   /redirect?to=URL  a redirect to URL;
#   /big              a 20 MB download, sent over about 15 seconds;
#   /cut?n=N          a download that promises 100 KB and is cut off at
#                     20 KB, the first time for each N; whole after that,
#                     or the rest when it is resumed;
#   /named?name=NAME  a small download the site names NAME;
#   /auth             a page behind a sign-in box (any name and password);
#   /auth-image       a page behind it showing an image behind it too,
#                     /auth-pixel.svg;
#   /auth-fresh.svg?n=N  an image behind a sign-in box of its own for each
#                     N (realm "Fresh N"), so that it always asks;
#   /auth-strict      a page behind a sign-in box (realm "Strict pages")
#                     that takes any name with the password `right` only,
#                     until /auth-strict-change is opened, which makes it
#                     take `changed` only (a password the server stops
#                     taking).
import base64, html, http.server, time, urllib.parse
cut = set()
strict = ["right"]
class Handler(http.server.SimpleHTTPRequestHandler):
    def page(self, status, body, headers=()):
        self.send_response(status)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)
    def download(self, name, size, chunk, pause, stop):
        # A fixed ETag, and ranges, so that a paused or cut-off download can
        # be resumed where it stopped.
        etag = '"' + urllib.parse.quote(name, safe="") + '"'
        sent = 0
        asked = self.headers.get("Range", "")
        if asked:
            self.log_message("asked for %s (If-Range: %s)", asked, self.headers.get("If-Range"))
        if asked.startswith("bytes=") and asked.endswith("-") and self.headers.get("If-Range", etag) == etag:
            sent = int(asked[6:-1])
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {sent}-{size - 1}/{size}")
            stop = size
        else:
            self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(name, safe=""))
        self.send_header("Content-Length", str(size - sent))
        self.send_header("ETag", etag)
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        try:
            while sent < stop:
                n = min(chunk, stop - sent)
                self.wfile.write(b"x" * n)
                self.wfile.flush()
                sent += n
                time.sleep(pause)
        except (BrokenPipeError, ConnectionResetError):
            pass
        self.close_connection = True
    def do_GET(self):
        url = urllib.parse.urlparse(self.path)
        query = urllib.parse.parse_qs(url.query)
        if url.path == "/slow":
            time.sleep(10)
            self.page(200, b"<!doctype html><title>Slow</title><h1>Slow page loaded</h1>")
        elif url.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", query.get("to", ["/"])[0])
            self.send_header("Content-Length", "0")
            self.end_headers()
        elif url.path == "/big":
            self.download("big.bin", 20_000_000, 400_000, 0.3, 20_000_000)
        elif url.path == "/cut":
            n = query.get("n", [""])[0]
            first = n not in cut
            cut.add(n)
            self.download(f"cut-{n}.bin", 100_000, 10_000, 0.2, 20_000 if first else 100_000)
        elif url.path == "/named":
            self.download(query.get("name", ["named"])[0], 1000, 1000, 0, 1000)
        elif url.path == "/auth-strict-change":
            strict[0] = "changed"
            self.page(200, b"<!doctype html><title>Changed</title><h1>/auth-strict now takes the password changed</h1>")
        elif url.path == "/auth-strict":
            auth = self.headers.get("Authorization", "")
            given = base64.b64decode(auth[6:]).decode(errors="replace") if auth.startswith("Basic ") else ""
            name, _, password = given.partition(":")
            if password != strict[0]:
                self.page(401, b"<!doctype html><title>Not signed in</title><h1>Not signed in</h1>",
                          [("WWW-Authenticate", 'Basic realm="Strict pages"')])
                return
            self.page(200, f"<!doctype html><title>Signed in</title><h1>Signed in as {html.escape(name)}</h1>".encode())
        elif url.path in ("/auth", "/auth-image", "/auth-pixel.svg", "/auth-fresh.svg"):
            auth = self.headers.get("Authorization", "")
            fresh = url.path == "/auth-fresh.svg"
            realm = "Fresh " + query.get("n", [""])[0] if fresh else "Test pages"
            if not auth.startswith("Basic "):
                self.page(401, b"<!doctype html><title>Not signed in</title><h1>Not signed in</h1>",
                          [("WWW-Authenticate", f'Basic realm="{realm}"')])
                return
            user = html.escape(base64.b64decode(auth[6:]).decode(errors="replace").split(":")[0])
            if url.path in ("/auth-pixel.svg", "/auth-fresh.svg"):
                body = open("pixel.svg", "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", "image/svg+xml")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif url.path == "/auth-image":
                self.page(200, f'<!doctype html><title>Signed in</title><h1>Signed in as {user}</h1><img src="/auth-pixel.svg">'.encode())
            else:
                self.page(200, f"<!doctype html><title>Signed in</title><h1>Signed in as {user}</h1>".encode())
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

The browser starts untrusted at every launch: the shield is one switch for the whole open web, local pages included (D154). For the drop, upload and drag-out steps, keep a file manager (Finder on macOS) open on `~/ub-test`, and a plain text editor.

## Steps

### Launch and the empty view

| # | Do | Expect |
|---|---|---|
| 1 | Start the browser with a reset data folder. | One window: the bar at the top and nothing below it. The bar holds, left to right, the menu button, back, forward, reload, the Downloads button, and the address field, with the shield inside the field at its left end, filled (untrusted); no button is right of the field (D104, D131, D154). The address field shows the hint "Type an address, or click New in the menu". The pane is closed. |
| 2 | In a terminal outside the browser, run `pgrep -l -P $(pgrep -nf target/debug/untitled-browser)`. (On macOS, `pgrep` leaves out its own ancestors, so run from a terminal inside the browser it finds nothing.) | No shell (such as `zsh` or `bash`) is listed: nothing runs until you choose (D54). On Linux, WebKit's own processes (`WebKitWebProcess`, `WebKitNetworkProcess`) may be listed, and for the first minute or so of a first launch the browser's own helper compiling the block lists (D137), a second `untitled-browser`; only a shell would be wrong. |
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
| 19 | Drag a link, then a file, from another app onto the bar. | Each opens in the focused row, as if its address were typed (Q10, Q13); a folder is refused with the notice on macOS (Q26). |

### Pages and the navigator

| # | Do | Expect |
|---|---|---|
| 20 | Reset the data folder and start the browser. Open the menu (the button at the left of the bar). | The pane opens on the left, holding the navigator and "New" (D118). The view moves right to make room. Click the menu button again: the pane closes and leaves nothing on screen. |
| 21 | Open the pane. Click New, then the launcher's Terminal button. | New opens the launcher in a new row at the end, selected (step 72). Terminal makes that row a terminal, with your usual shell (D118). |
| 22 | In the terminal's row, type `example.com` in the address field. | The terminal's shell ends and the page opens in its place, in the same row (D42). |
| 23 | Click New, then Terminal. In its row, type `http://example.com`. | Refused, with the notice from step 17. The shell is still running (it still takes typing), and no row is added. |
| 24 | In that terminal's row, type `localhost:8000`. Its pill now shows the page's title, "Test pages", with the host beneath. Drag that pill onto the right half of the `example.com` row. | The two pages pair in one row, "Test pages" on the right, side by side 50/50. The other row disappears. |
| 25 | Click the left page, then the right page. | The page clicked last is focused: the bar shows its address and the other page is dimmed. |
| 26 | Click into the text field on the right page and type. Press Tab six times and type again. | All the text goes to the right page. Tab never moves the keys to the left page, the bar or the pane. |
| 27 | With the right page focused, click Back, Forward and Reload. | Each acts on the right page only. |
| 28 | Drag the divider between the pages left and right, well over each page. Then try with the right mouse button. | Both pages follow the pointer, and neither gets narrower than its minimum. The right button does nothing. |
| 29 | Click New, which adds a second row (a launcher). Then select the pair's row again. | The divider is back at 50/50. |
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
| 41 | Quit and restart. Open both pages again. | Nothing is remembered: store.html shows "none", and the site isn't signed in. The data folder holds only `navigator.toml`, `block-lists`, and on Linux `content-rules`. |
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
| 55 | Click New and type `localhost:8000/close.html` into the launcher's row, and wait. Then open `example.com` in a row, click New, drag the launcher's pill onto the right half of the example.com row, click the launcher's half, and type `localhost:8000/close.html` there. | Changed by D113: a page goes when its window goes. WebKit lets a page close itself only if a script opened it or it has one page in its history, so it's opened from a launcher here. Alone, the page closes itself after half a second and its row goes with it, as if you had closed it. In the pair, it goes and leaves example.com in the row, unpaired. The browser goes on working. |
| 56 | Open `localhost:8000/popup.html`. Click the link; go back to the pop-ups row and click the window.open button. Then click "window.open in 10 seconds" and wait. | Changed by D126: the link and the button each open "Arrived" as a new row right after the pop-ups row, shown and focused at once. No window of its own opens. The late one opens nothing and the page says "refused": only a click opens a page (D96). No banner or notice (D109). |
| 57 | On the test index, click "download". | Changed by D94: `file.bin` is saved in your Downloads folder, and listed under the Downloads button (step 74). No notice. |
| 58 | Open `localhost:8000/mic.html` and click both buttons. | Linux: "refused: NotAllowedError" for each, and no prompt (the engine refuses; prompts are M6). macOS: see "The microphone and camera" below. |

### The terminal

| # | Do | Expect |
|---|---|---|
| 59 | Click New, then Terminal. Run `echo hello`, then `vim` (or `nano`) and quit it, then `top` and quit it. | Output appears. The editor and `top` draw correctly; quitting returns to the prompt. |
| 60 | Resize the window, then run `stty size`. | The size printed matches the terminal. |
| 61 | Run each of these twice, once in `bash` and once in `zsh` (type `bash` or `zsh` at the prompt to start it; `exit` to leave it). Both have bracketed paste on by default. Copy one line, `echo one`, and paste it into the terminal (right-click › Paste). Then copy two lines, `echo one` and `echo two`, and paste them. | Changed by D36 (2026-11-20): no paste is refused, and there is no notice. The one line appears at the prompt and doesn't run until you press Return. The two lines both appear at the prompt, and neither runs until you press Return; then both run, printing `one` and `two`. |
| 62 | Turn bracketed paste off, in a new `bash` (`bind 'set enable-bracketed-paste off'`) and then a new `zsh` (`unset zle_bracketed_paste`), and paste the two lines from step 61 into each. Then `exit` each. | The paste is sent as it is, and its line breaks run its lines: `echo one` runs at once, printing `one`, with no Return, and `echo two` waits at the prompt until you press Return. Nothing is refused, and no notice. |
| 63 | Copy text with a hidden character, a no-break space and an escape character (macOS: `printf 'hi\xe2\x80\x8bthere\xc2\xa0x \x1b[31mred' \| pbcopy`; Linux: the same into `wl-copy` or `xclip -selection clipboard`). In `bash` and in `zsh`, each with bracketed paste on and then off (step 62), type `printf %s '` and paste it, then type `' \| od -c` and press Return. | Not refused, and no notice: the paste reaches the prompt cleaned. The hidden U+200B is gone, the no-break space is a plain space, and the escape character is gone, so `[31mred` shows as plain text, not in red. `od -c` lists only the characters of `hithere x [31mred`, with no `033`, `342 200 213` or `302 240`. The same in all four runs. |
| 64 | Copy a 100,000-character line (macOS: `head -c 75000 /dev/urandom \| base64 \| tr -d '\n' \| pbcopy`; Linux: the same, ending in `wl-copy` or `xclip -selection clipboard` instead of `pbcopy`). Type `printf %s '`, paste, type `' \| wc -c` and press Return. | It prints 100000. The browser stays responsive. |
| 64a | In `zsh` (bracketed paste on, its default), repeat step 64. | B37: the line appears at the prompt within a second or two of the paste, and it prints 100000. Note how long the paste took to show; many seconds is B37 again. |
| 65 | Run `yes`, wait two seconds, press Ctrl-C. | Output stops at once and the prompt returns. |
| 66 | Run `sleep 300`, and while it runs close the terminal with its close button. In another terminal, run `pgrep -fl "sleep 300"`. | Nothing is found: closing ended what was attached. |
| 67 | In a terminal, run `nohup sleep 300 >/dev/null 2>&1 &`, then close it. In another, run `pgrep -fl "sleep 300"`, then `pkill -f "sleep 300"`. | The detached `sleep` is still running, and `pkill` ends it (D53). |
| 68 | In a terminal, run `exit`. | Its page closes and leaves the navigator. No notice, and no "shell has exited" line. |
| 69 | In a terminal, run `exec false`. | Its page closes, and a notice says "The shell ended with an error (exit status 1)." |
| 70 | With one terminal left and nothing else, run `exit` in it. | The empty view. No new terminal starts by itself; New, then Terminal, still works. |

### Hidden pages keep running

| # | Do | Expect |
|---|---|---|
| 71 | Open `localhost:8000/ticks.html`, and in a terminal run `for i in $(seq 1 1000); do echo $i; sleep 1; done`. Select another row for a minute, with the pane open. | The ticks pill's title keeps counting while hidden. Back on each row, the count and the terminal's output are about a minute further on (D30). |

### New and the launcher (M4)

| # | Do | Expect |
|---|---|---|
| 72 | Reset the data folder and start the browser. Open the pane and click New. | A new row at the end, selected, showing the launcher: "New", "Type an address in the bar above, or open:", and a Terminal button. It has no address field of its own. The cursor is already in the bar's address field. The shield shows the switch, as everywhere (D118, D154). |
| 73 | Without clicking anything, type `example.com` and press Return. | The page opens in the launcher's row, in its place. No other row is added (D118). |

### Downloads (M4)

| # | Do | Expect |
|---|---|---|
| 74 | Open `localhost:8000/downloads.html`. Click the Downloads button. Click it again. Then look at the bar with the empty view, a launcher and a terminal selected. | The list opens under the bar's buttons, the bar growing taller and the page moving down, and says "No downloads yet". The second click closes it. The Downloads button is in the same place whatever is selected: it never hides (D104). |
| 75 | Click "file.bin", wait for it to finish, and click it again, without reloading the page in between. Look at the bar's reload button after each. Open the list. Hover each name. In a terminal, run `ls -l ~/Downloads/file*`. | The second click downloads too: the server's log shows two GETs of `/file.bin`. After each download the reload button is back to Reload, not Stop: the page isn't left loading. Both are listed, newest first, each "Finished" (D104). The files are `file.bin` and a numbered one such as `file (1).bin`, each 100000 bytes and not executable (D94). Hovering a name shows its whole path. macOS: if the second click does nothing, see "Downloads" under M4 below before reloading. |
| 76 | Click "A slow 20 MB download" and watch the list. Linux: click its Cancel. | The size counts up, "… of 19.1 MB" (the bar counts in units of 1,048,576 bytes; D101). Linux: only Cancel is offered, no Pause; Cancel makes it "Cancelled" at once. Note what is left in `~/Downloads`: a partial file is left as WebKit leaves it (D113). |
| 77 | macOS only. Start the slow download again. Click Pause; wait; click Resume; let it run to the end. Start it once more and click Cancel. Start it a third time: Pause, Resume, then Cancel. | Pause makes it "Paused, … of 19.1 MB" with a Resume button. Resume goes on from where it paused, not from zero, and runs to the end: the browser doesn't quit, and the download ends "Finished" with a 20000000-byte file (T13: a resumed download's end aborted the browser). Cancel makes it "Cancelled" (D101), and so does Cancel after a Resume, with the browser still running. |
| 77a | macOS only. Start the slow download, click Pause, then click Resume and at once Cancel. Wait half a minute, running `ls -l ~/Downloads/big*` now and then. | A Cancel right after a Resume leaves it cancelled: the list says "Cancelled" and stays so, never turning back to a running download, and the newest `big` file stops growing. By hand the Cancel nearly always lands once the download is running again, so this mostly repeats step 77's Cancel after Resume (see "Downloads" in the macOS section). |
| 77b | macOS only. Start the slow download, click Pause, then click Resume twice quickly. If it ends up Paused, click Resume again; let it run to the end, running `ls -l ~/Downloads/big*` now and then. | Pause and Resume are one button, and Resume turns it back to Pause within moments, so the second click either does nothing or pauses the download again: both are right. What must never happen is two downloads: one list entry, and only one `big` file growing. It ends "Finished", and the file is whole: 20000000 bytes. |
| 78 | Click "A 100 KB download cut off at 20 KB". macOS: then click its Resume. | It is never shown "Finished" (D128). Linux: "Failed". macOS: "Paused, 20 KB of 98 KB" with Resume; Resume asks the server for the rest, which this time it sends, and it ends "Finished" with a 100000-byte file. The server's log shows "asked for bytes=20000-" for a true resume; note it if WebKit asked for the whole file again. |
| 79 | Click the downloads named `..` and `../../escape.txt`, and the one with a 304-byte name. Run `ls ~/Downloads` and `ls ~ ~/..`. | Every file lands in the Downloads folder, never above it (D123). `..` is saved as `download` on Linux; on macOS WebKit itself suggests `named` for it, a plain name, which is kept as it is (B65); `../../escape.txt` as a plain name inside the folder. The long name is shortened: whole `é` characters, then `…`, then `.txt` (D136). |
| 80 | Start the slow download, then close its page with the pill's close button. Then on `localhost:8000/popup.html` click "The downloads page in a new window", and download `file.bin` there. | The slow download goes on and stays listed after its page has gone: this is the only check that a download outlives its page. The download from the page opened in a new window is listed and saved like any other. |
| 81 | On `downloads.html`, right-click "file.bin" and choose Download Linked File. macOS: also right-click "probe" on the test index (an ordinary link) and choose Download Linked File; open `localhost:8000/probe.html`, right-click the green square and choose Download Image; then go back to the index, right-click "probe" again and choose Open Link in New Window. | Linux: WebKit's own: it downloads and is listed, as a click on it does (D142). macOS: the three Download items are the browser's, under WebKit's titles and in WebKit's places (Download Linked File, Download Image, and Download Media for a video or audio). Download Linked File on `file.bin` and on "probe", and Download Image on the square, each download: listed, saved in `~/Downloads` (`probe.html`, `pixel.svg`, numbered if an earlier run left a file of that name, as in step 75), and no new row. Open Link in New Window still opens "Probe" as a new row right after. If Download Linked File opens a new row instead of downloading, note it: the browser takes WebKit's request as the menu's download only if its navigation type is "other", which is unchecked. |
| 82 | Quit and restart. Open the list. | "No downloads yet": the list is this run's only (D104, D50). The files stay in the Downloads folder. |
| 83 | Linux only. Quit. Run `mkdir -p ~/ub-xdg && echo 'XDG_DOWNLOAD_DIR="$HOME/no-such-folder"' > ~/ub-xdg/user-dirs.dirs`, then start the browser with `XDG_CONFIG_HOME=~/ub-xdg UB_DATA_DIR="$UB" cargo run`, and download `file.bin`. Quit, and `rm -r ~/ub-xdg`. | The system names a Downloads folder that doesn't exist, so the file goes to `~/Downloads`, made if need be (D112). Nothing is saved in the `code` folder, and `~/no-such-folder` isn't made. |

### Pop-ups and sign-in windows (M4)

| # | Do | Expect |
|---|---|---|
| 84 | Open `localhost:8000/signin.html` and click "Sign in with a pop-up". | "Sign-in window" opens as a new row right after the sign-in row, shown at once, not as a window of its own (D126). It shows the same `who=me-…` cookie the sign-in page shows: it shares its opener's logins (D96). "Link to the opener: kept". |
| 85 | Click "Finish signing in". | The sign-in window closes itself and its row goes (D113), and the sign-in row is selected again, its page shown, with no click (Q27: a page that closes itself gives the selection back to its opener's row). The sign-in page says "Result: signed in as who=me-…": the result reached it before the window closed. Then close the sign-in row with its pill's close button: the row after it is selected (the next row, or the previous if it was the last); the empty view shows only when no rows are left. |
| 86 | Linux only (on macOS, see "Dialogs" in the macOS section). Open `localhost:8000/dialogs.html`. Click alert, confirm (once OK, once Cancel) and prompt. Then click "This page with an alert at load". Then go back and click "A page behind a sign-in box": once give any name and password, once cancel. | Each dialog shows over the page that asked, drawn by the browser (as on macOS, D152; Q20), the page dimmed grey under a grey box headed with the page's host, never as a row; Return answers OK and Escape Cancel; the page then says "confirm: true", "confirm: false", "prompt: typed". The alert at load shows though nobody clicked (D114). The sign-in box is the browser's too: with a name, "Signed in as" it; cancelled, "Not signed in". |
| 87 | On `localhost:8000/popup.html`, right-click "A link to a new window". Choose Open Link in New Window. Right-click it again and choose Copy Link, and paste it in the address field. | The menu is WebKit's own (Open Link, Open Link in New Window, Download Linked File, Copy Link and so on), with no item added (D142; on macOS the Download items do the browser's work, step 81). Open Link in New Window makes a new row right after, shown at once (D126). Copy Link copies the link's address. |

### Drops (M4)

| # | Do | Expect |
|---|---|---|
| 88 | Click New. From the file manager, drag `pixel.svg` onto the launcher. | The green square opens in the launcher's row (D97, D118). |
| 89 | Click New. Select `pixel.svg`, `arrived.html` and `test.pdf` in the file manager and drag all three onto the launcher together. | The first opens in the launcher's row; each of the others in a new row of its own after it (D143). Their order is the order the file manager hands them over, which depends on how you selected them: note it. |
| 90 | Click New, and drag the `ub-test` folder onto the launcher. Click New again, select the text `example.com` in the text editor and drag it onto the launcher. macOS also: on that page, drag the `ub-test` folder onto the address field; then type the folder's address in the field (`file://` and its full path, such as `file:///Users/you/ub-test`) and press Return; then click New and drag an app from Applications onto the launcher. | `example.com` opens in the launcher's row, as if typed (D143; on macOS too, Q14). Linux: the folder opens as WebKit shows a folder (D143). macOS, where WebKit shows no folder: the folder, by each of its three ways, and the app (a package, a folder on disk) open nothing; the launcher or the page stays, and the bar's notice icon says "This can't be opened here" (M5 Q26). |
| 91 | Open `localhost:8000/drop.html`. Click New, and drag the launcher's pill onto the right half of the drop page's row. Drag "a web link" from the drop page onto the launcher. Close the example.com half with its pill's close button (a row holds at most two pages), click New, drag the new launcher's pill onto the right half of the drop page's row, and drag "a data link" onto it, then "a file link". | The web link opens example.com in the launcher's half. The data and file links are refused, with the notice "Refused: a page's link can't open a file, data or blob address here", and the launcher stays (D147). |
| 92 | On `drop.html`, drag `pixel.svg` from the file manager onto the Drop zone. Then drag selected text from the text editor onto it. | The page stays `drop.html` both times. The file: macOS, "files: pixel.svg" (D97); Linux, "no files", since WebKitGTK never gives a page a dropped file (D143). The text: "text: …" with what you dragged, on both. |
| 93 | Drag `pixel.svg`, then the text `example.com`, onto `drop.html` below the zone ("No drop zone here"). Then click its "a web link". | Neither drop does anything: the page stays `drop.html` and opens neither the file nor the address (D97, D144). The click on the link still opens it. |
| 94 | Drag `pixel.svg` onto `example.com`, a page with no drop zone. | Nothing happens; the page stays (D97, D144). |
| 95 | Pair `drop.html` with `example.com` and click `example.com`, so the drop page is the dimmed half. Drag text from the text editor onto its Drop zone. | The text reaches the zone: "text: …" (D148). The dimming shows focus; it doesn't stop drops. (On macOS there is no dimming yet.) |

### The clipboard, dragging out and uploads (M4)

| # | Do | Expect |
|---|---|---|
| 96 | Open `localhost:8000/copy.html`. Click "Copy on click", then paste into the page's text field and into the text editor. | At load the page says "refused (load): NotAllowedError": it tried to copy before you did anything. After the click, "copied click-2", and both pastes give `click-2` (D95). |
| 97 | Click the page outside its text field and press C. Paste again. | "copied key-3", and the paste gives `key-3`: a key press is the user's action too, as WebKit has it (D122). |
| 98 | Click "Copy in 10 seconds" and wait. Paste. | "refused (late): NotAllowedError", and the paste still gives `key-3`: a copy long after your action is refused (D122). |
| 99 | On a public page, such as `en.wikipedia.org/wiki/Web_browser`, select some text and drag it into the text editor. Drag a link into the text editor. Drag an image onto the desktop or the file manager. | Each arrives as WebKit offers it: the text, the link's address, the image as a file (D99). The page stays as it was. Note what arrives for each. |
| 100 | Open `localhost:8000/upload.html` and click the file button. Choose `file.bin` and `pixel.svg`. Then open the picker again and cancel it. | The system's own file picker opens. The page lists exactly the two files you chose, `file.bin (100000 bytes)` and `pixel.svg`, and nothing else (D100). Cancelling changes nothing. |

### The shield and trust (M4)

| # | Do | Expect |
|---|---|---|
| 101 | Open `example.com`. Look at the shield and hover it. Then look at it, without clicking, with the empty view, a launcher, a terminal, `file:///etc/hosts` and `data:text/html,hi` focused. Then, with the terminal focused, click the shield twice. | Everywhere the shield is inside the address field, at its left end, filled, with no colour, and says "Blocking: click to trust the web"; it is never greyed out (D131, D154). Each click flips the one switch, wherever the focus is: the first empties the shield ("Trusted: click to block again") and the second fills it again; the terminal is left as it was. |
| 102 | On example.com, click the shield. Run `ls "$UB"`. Click it again. | The page loads again at once, and the shield becomes an empty outline, "Trusted: click to block again". The data folder holds no `trust.toml`: the switch is never stored (D154). The second click fills it again, and the page loads again. |
| 103 | Pair example.com with `en.wikipedia.org`. Open a third row with `example.org` and a terminal row, and type `echo kept` in the terminal. Select the pair, and click the shield. Then select the `example.org` row, then the terminal. | Both pages of the pair load again at once. The `example.org` page loads only when its row is selected: rows off screen wait unloaded. The terminal still shows `echo kept`: our own views are left as they are (D154). |
| 104 | Open `localhost:8000/hop.html`. Move the pointer from the page straight onto the shield and click at once. | The click flips the switch at once: there is no fade and no hold, since the shield changes only when you click it (D154). |
| 105 | Trust with the shield. Quit and restart, and select a row. | The shield is filled: the browser starts untrusted at every launch (D154). |
| 106 | Start a download that takes a while (step 76's), and click the shield while it runs. | The page loads again, and the download goes on to the end, listed as usual (D154). |

### Blocking (M4)

| # | Do | Expect |
|---|---|---|
| 107 | Reset the data folder and start the browser. Open `localhost:8000/ads.html` at once. Wait until `ls "$UB/block-lists"` shows `installed.toml` (about a minute), then reload the page. | Before the lists are ready, the page may say "loaded" for all three: pages load unblocked until the first lists are downloaded and compiled (D103). After, the same page, reloaded: the ad and the tracker say "BLOCKED", and the script on no list "loaded" (D102): a set of lists coming into force is swapped into every living untrusted page (D154). If the script on no list fails too, the network is down and the step can't be judged. |
| 108 | Click the shield (trusted). Then click it again (untrusted). | Trusted, the page loads again and all three say "loaded": nothing is blocked while trusted (D154). Untrusted again, it loads again and the ad and the tracker are blocked. |
| 109 | Trusted, type `127.0.0.1:8000/ads.html` in the same row, and click its "on localhost" link. | Both say "loaded" for all three: trust is one switch for the whole web, not by site (D154). |
| 110 | Quit and restart. Open `localhost:8000/ads.html` and `127.0.0.1:8000/ads.html` in two rows, without waiting. | At once, with no wait for a download, both blocked: the rules are kept across a relaunch, and the browser starts untrusted (D103, D154). |

### Waking from sleep (M4)

These need a real sleep: macOS, Apple menu › Sleep; Linux, `systemctl suspend`. Wake the computer as you usually do. The commands the steps name:

Command A, which makes the lists expire two minutes from now:

```sh
f="$(ls "$UB"/block-lists/lists-*/checks.toml)"
e=$(grep -m1 '^expires' "$f" | tr -dc 0-9)
sed -i.bak "s/^checked = .*/checked = $(( $(date +%s) - e + 120 )).0/" "$f"
grep checked "$f"
```

Command B, which shows the time now and when the lists were last checked:

```sh
date +%s; grep checked "$UB"/block-lists/lists-*/checks.toml
```

Command C, from the `code` folder, a build with test hooks that logs its triggers:

```sh
UB_TEST_LIFECYCLE=first,second UB_TEST_LOG="$HOME/ub-log.jsonl" UB_DATA_DIR="$UB" cargo run --features test-hooks
```

Command D, which shows what it logged:

```sh
grep -E '"(wake-source|lifecycle|blocklist-update)"' ~/ub-log.jsonl
```

| # | Do | Expect |
|---|---|---|
| 111 | After step 110, quit. Run command A. Start the browser and select no row, so no page loads. After two minutes, put the computer to sleep for a minute, and wake it. Run command B. Then open `127.0.0.1:8000/ads.html`. | The `checked` times are those you set until the wake, and then within a few seconds of the wake: the lists, expired, were checked on waking, with no timer and no page load (D103, D108, D150). The page is still blocked: the lists were never off (D120). |
| 112 | Quit. Start the browser with command C. Leave it a minute. Put the computer to sleep and wake it, twice. Run command D. Quit, `rm ~/ub-log.jsonl`, and go back to the plain `cargo run`. | `wake-source` once (`nsworkspace` on macOS, `logind` on Linux). At launch, `lifecycle` once for `first` and once for `second`, and `blocklist-update` once, each with trigger `launch`. Then for each wake the same three, once each, with trigger `wake`, and nothing between wakes (D108, D115). |

### What's under the pointer stays still (M4)

| # | Do | Expect |
|---|---|---|
| 113 | Open `localhost:8000/anchor.html`. Point at the first button ("a block appears above me") and keep the mouse still. After the block appears, click without moving. | A pink block appears at the top, and the button doesn't move on screen: the page scrolls down by the block's height (D127). "Clicks: the grow button" (D140). |
| 114 | Reload. Point at the second button ("I'm swapped for an ad") and keep still. After it changes, click without moving. Then move the mouse a little and click again. | It becomes "AN AD, in the same place". The first click does nothing: the clicks line is unchanged, since what's under the pointer isn't what was there when it stopped (D135, D140). After you move, the ad is what you're pointing at, and the click reaches it: "THE AD". |
| 115 | Reload. Tick "Add a block at the top every 3 seconds". Point at one of the "Line" paragraphs and keep still for ten seconds. Then scroll with the wheel or trackpad, and keep still again. Then move the pointer onto the bar and keep it there. Untick the box. | While the pointer is still over the page, the line under it doesn't move, though it isn't clickable (D132). Your scroll scrolls as usual, and afterwards the line now under the pointer is the one that stays still (D140). With the pointer on the bar, off the page, the lines move down a block every 3 seconds: nothing is held still (D127). On an engine with scroll anchoring of its own they may stay still instead, once the page isn't at its top (step 116a). |
| 116 | On `localhost:8000/popup.html`, click "The anchoring page in a new window", and do step 113 there. | The same: the button stays exactly still. If it jumps up by a block's height, the anchoring is running twice in a page opened by another. |
| 116a | macOS. An observation, not pass or fail: it decides how M5 builds the Human's decision of 2026-11-18 (every page keeps the engine's own scroll anchoring; with the pointer resting on something clickable, what's under it is held still; on plain text, the engine's anchoring alone). Open `localhost:8000/anchor.html` in a new row and scroll down a little first, so the page isn't at its top (an engine's anchoring does nothing at the top). Point at the grow button and keep still; let the block appear; click without moving. Then reload, scroll down again (the "Line" paragraphs on screen), tick "Add a block at the top every 3 seconds", and move the pointer onto the bar and keep it there for ten seconds, so this build holds nothing still (with the pointer on a plain line it holds the line itself, step 115). Note your macOS version (Apple menu › About This Mac) and Safari's (Safari › About Safari). | The button stays exactly still and the click reaches it ("Clicks: the grow button"). A jump of a block's height means both anchorings acted on it: note it. With the pointer on the bar, note whether the lines stay still (the engine's own scroll anchoring) or move down a block every 3 seconds (the engine has none). Write down what you saw, with both versions. |

### Pop-ups and blocking (M4)

| # | Do | Expect |
|---|---|---|
| 117 | Untrusted, open `localhost:8000/popup.html` and click "The ads page in a new window". It opens `listed.html`, a copy of the ads page under another name. On a Mac a pop-up to `ads.html` never opened untrusted, and opened at once trusted (T13), so this step uses another name for the pop-up to open; if it doesn't open untrusted either, note it. Close the pop-ups row with its pill's close button, then select the ads row and reload it. | The page opens as a new row. The ad and the tracker say "BLOCKED" and the script on no list "loaded", before and after the opener is closed: a page opened by another keeps its blocking when its opener has gone. On a Mac this is the only check of it; whether a newer set of lists then reaches such a page is unchecked there (D154). |

### A known limitation

A page that navigates many times a second can cancel your own navigation away from it inside WebKit, so you may need to try again (B2). It reaches nothing it isn't allowed to.

## macOS only

For each item, note what you saw.

### M4

M4's macOS code was written from reading, to match the Linux code. T13 (2026-11-17) ran most of steps 72 to 117 on a Mac: steps 72 to 77 at 1280c9e, then, with its fix for a resumed download's end (807f4f0, built there, `cargo test` 252 passed), the Human's retests of 75 and 77 and steps 78 to 117. What changed after that run has not been run on a Mac: every new window (pop-ups, Open Link in New Window: steps 80, 84, 87, 116 pass through new code), the link menu's Download items (step 81), one resume at a time (steps 77a, 77b), and a page's dialog closing when the page is left, a drop and a force click under a dialog (the Dialogs items below). The integration tests that check M4 are Linux's.

- **Build.** On the merged code, `cargo build` and `cargo build --features test-hooks` have no warnings, and `cargo test` passes, apart from the Linux-only tests named under "From M1 to Simplify". Note every error.
- **Downloads (steps 74 to 83).** Everything beyond wry's two hooks comes from our own piece in front of wry's delegates (D124). T13 ran steps 74 to 82 on a Mac; what it found is in the items below.
  - Progress counts up, and the list updates while it does (step 76). WebKit reports progress on whatever thread it likes: note a crash, or a list that only updates at the end.
  - Pause, Resume and Cancel (step 77). After Resume, note whether the size counts on from where it paused or from zero. A Resume that does nothing means WebKit gave no resume data. A resumed download's end, finished (steps 77, 78) or cancelled (step 77), is our piece's alone and never reaches wry, whose code aborted the browser there (T13); if the browser still aborts, keep the crash report from `~/Library/Logs/DiagnosticReports` and note which call is in its stack.
  - A link that becomes a download leaves the page usable (step 75). By hand a second click a few seconds later downloads again (T13); a click within about a second of a download may be ignored, cause unknown; the Human judged step 75 no bug (whether the bar was back to Reload each time wasn't recorded; check it). Run step 75 in the test-hooks build with a test log (Command C, under "Waking from sleep" above). If the second click does nothing: first click it again without moving the pointer; then move the pointer off the link and back by hand, and click once more; note which of these downloads. Then run `grep -E '"(engine-load|navigation|address)"' ~/ub-log.jsonl | tail -n 30` and keep the output. It shows whether WebKit ended the first load ("provisional-failed", code 102, and the view's loading flag), whether each later click reached the browser's navigation check (a `navigation` event for `file.bin`), and what the bar was told (`address`, `loading`).
  - One resume at a time. A second Resume while one is under way does nothing, and a download cancelled while WebKit hasn't yet handed back the resumed one is cancelled as soon as it is, so nothing runs on unlisted. That in-between moment is too short to reach by hand: it is handled in the code and unchecked. Steps 77a and 77b check only what a person can reach: note a second entry, a file that isn't 20000000 bytes, or a Cancelled download whose file goes on growing.
  - A cut-off download shows Paused with Resume, not Finished or Failed (step 78, D128).
  - Click `file.bin` twice quickly, so both download at once (step 75): wry names a download only by its address, so the two may be mixed up in the list. Note what each row shows.
  - Note whether a download with no system Downloads folder can be tried: step 83 is Linux's way.
- **New pages (steps 56, 80, 84 to 87, 116).** A new page's view is built on the settings WebKit gives for it, shared with its opener except for its preferences, which are copied.
  - The sign-in window shares its opener's cookie and link (step 84), and closes itself (step 85): its close reaches us through our own delegate piece (D124).
  - Pair the sign-in page with a page it opened, and repeat step 52 in the opener: a page that isn't focused is still refused full screen. If not, the two pages share their preferences.
  - **A new page shares its opener's controller (WR-P2, the probe; run these first).** The new page's view now shares its opener's user content controller, as on Linux, with its scripts and content rules, and the anchoring script isn't added to it again (WR-P2, as ruled: the one way on both systems; `wrapper/macos.md`). Run steps 84 (the link to the opener kept, the cookie shared), 116 (the button stays exactly still, in the pop-up and, after it, back in the opener), 117 (the pop-up blocks the ad and the tracker before and after its opener is closed) and 80 (a download from the pop-up is listed), and then, untrusted, flip the shield twice and repeat 117 (still blocked). If any of these fails, or the browser crashes or logs an exception opening or closing a pop-up, the probe has failed: note what failed and stop there (there is no switch back any more; a failure goes to the Agent).
  - Blocking works in a page opened by another (step 117, which opens the ads page as `listed.html`): the new page is governed by its opener's controller and store (D154); note anything odd.
  - Anchoring works in a page opened by another, once (step 116): the opener's anchoring script reaches the new page through the shared controller; were it added again, it would run twice in both pages, and the button would jump. T13 saw the button stay exactly still with a controller of the page's own.
  - Downloads from a page opened by another are listed (step 80).
- **The launcher (steps 72, 73).** A view of our own, built like the bar and the pane. Note whether it lands in its row's place, whether the cursor is really in the bar's address field so typing needs no click (the focus hold is Linux-only), and whether the Terminal button works.
- **Dialogs (step 86, D152).** On macOS the browser draws them itself, inside the page's own view, as on Linux, from our own delegate piece (D124). T13 ran the alert, confirm, prompt, sign-in box, the password kept for the view, and keys under a box; the other items below haven't been run on a Mac. The page is dimmed grey under a box in the middle of it, in greys and system controls only, headed with the asking site's host. Open `localhost:8000/dialogs.html`.
  - **alert.** Click alert. A box headed "localhost" (the host only, never the address) says "An alert", with one OK button. Press Return: it goes, and the page is usable again. Click it again: it shows again, so the page wasn't left waiting.
  - **confirm.** Click confirm and press Return: the page says "confirm: true". Again, clicking Cancel; and again, pressing Esc: "confirm: false".
  - **prompt.** Click prompt. The box has a text field holding "typed", with the keys in it. Replace it with "other" and press Return: "prompt: other". Again, pressing Esc: "prompt: null".
  - **Greys only.** With a prompt showing, the field with the keys has a grey frame around it and no blue focus ring; select its text: the selection is grey, and so is the caret (or the text's own colour), whatever accent colour System Settings › Appearance has. Paste with right-click › Paste: ⌘V doesn't paste into a dialog's field until the Edit menu (M5, B40).
  - **The box stays in the middle.** With the prompt showing, make the window much wider and taller, then narrower and shorter, and pair and unpair the row: the box stays in the middle of the page each time.
  - **The dialog is the page's.** With the prompt showing, click on the dimmed page, scroll over it and type: nothing reaches the page, and the keys go to the box. Then click the bar and select another row, and come back: the prompt is still there, and the keys are in its field again.
  - **The frame's host.** Click "alert from the frame", in the frame below the links: the box is headed "127.0.0.1", the frame's host, not "localhost". Then click "This page with an alert at load": the alert shows though nobody clicked (D114).
  - **A hidden row's dialog.** Click "alert in 5 seconds", and at once select another row and use its page. Nothing shows over it, and it stays usable. Select the dialogs row again: its alert is there, over its own page.
  - **More than one at once.** Pair `dialogs.html` with another page. Show a prompt in the dialogs page, then click into the other page and use it: it works while the prompt shows. Back in the dialogs page, answer the prompt.
  - **An alert for ever.** Click "A page that alerts for ever". Each OK brings "Alert 2", "Alert 3", and so on. Meanwhile the bar, the pane and other rows work. Close that row: the alerts end, nothing crashes, and the browser goes on.
  - **The sign-in box.** Go back and click "A page behind a sign-in box". A box headed "localhost" says "Test pages" (the server's realm) and has a name field, with the keys in it, and below it a password field, which shows dots; Tab moves between them. Give the name `me` and any password and press Return: "Signed in as me". Go back and click it again: no box (WebKit keeps the password in memory, in the row's own store, until its view goes, G28). Open `localhost:8000/auth` in a new row: it asks again. Click in the password field, then on the dimmed page: the keys stay in the password field. Then quit and launch again, open `localhost:8000/auth`, and click Cancel: the server's "Not signed in" page shows. If instead nothing changes or the page stays blank, the cancelled answer (`SIGN_IN_CANCELLED`, `RejectProtectionSpace`) is wrong: note what shows. Look in Keychain Access for `localhost`: the browser saved no password.
  - **One box per sign-in, not per request.** Quit and launch again, and open `localhost:8000/auth-image`. One sign-in box shows; sign in: the page says "Signed in as" and shows the green square, with no second box for the image. Reload: no box at all. The server's log shows a 401 only for the first `/auth-image`.
  - **Nothing typed reaches the page under a box.** Open `localhost:8000/logger.html`, move the pointer over it, and note its three counts. Click "Ask for a sign-in": a sign-in box shows over the logger page. Type a name and a password, pressing and releasing Shift too, Tab between the fields, and move the pointer and scroll over the dimmed page; then press Esc. While the box shows, the keydown and keyup counts don't move. A known limit: the Esc that closes the box may add one to keyup, since its release lands on the page after the box has gone (T13: keyup 1); it carries nothing typed. Note whether mousemove moved: WebKit follows the pointer itself, past the panel (macos.md, "Dialogs"), so it may have (T13: it did).
  - **An abandoned sign-in box closes.** Each time in a new row, which has no password yet: open `localhost:8000/dialogs.html` and click "A page behind a sign-in box". While the box shows, type `localhost:8000/arrived.html` in the bar and press Return: the box goes and "Arrived" opens. In the next row, click Stop instead: the box goes and `dialogs.html` stays. In the next, open `localhost:8000/` first, then `dialogs.html`, and click Back instead: the box goes and the test pages' index shows. Each time nothing crashes, and no "Not signed in" page shows.
  - **Leaving the page closes its dialog.** A page's alert, confirm or prompt showing ends when the user navigates the page (Reload, Back, Forward, an address typed), answered as cancelled, so the navigation doesn't wait behind it (the Human, 2026-11-18; M5 T17). On `dialogs.html`, show an alert and click Reload: the alert goes and the page loads again at once. Show it again and type `localhost:8000/arrived.html` in the bar: the alert goes and "Arrived" opens. Click Back; show the alert again on `dialogs.html` and click Forward: the alert goes and "Arrived" opens; click Back, then Forward, and Back again under an alert: the alert goes and `dialogs.html` opens. Do Reload again under a confirm and under a prompt: each goes and the page reloads at once; the page took them as cancelled (a confirm `false`, a prompt `null`). And with "A page behind a sign-in box" showing its box, click Reload: the box goes. Known limit, not a fault: a page that asks again as soon as its dialog returns ("A page that alerts for ever") shows the next one, and the navigation waits behind that; each press of Reload ends one more (what to do with a dialog asked while the navigation is pending is the Human's, M5 Q21). Note the browser's and WebKit's CPU use meanwhile (Activity Monitor): it should be idle while the next alert waits for you, not spinning. A load that fails doesn't close the dialog of a page that stays: open `localhost:8000/dialogs.html` again and click "A page still loading, with an alert" (its image takes 10 seconds, so the page is still loading), and while the alert shows, click Stop within those seconds: the alert stays, over the same page, and OK answers it afterwards. Unchecked on a Mac: that WebKit reports the stopped load while the dialog holds the page's process. If the bar goes on showing Stop until you press OK, note it: then the failed load came only after the dialog, and this case wasn't reached. Note a navigation that hangs until the dialog is answered (a single dialog, not one asked again): then `end_page_dialogs` didn't end it.
  - **A drop onto a dialog.** Open `localhost:8000/drop.html` and click its alert button. From Finder, drag `pixel.svg` onto the alert's box, then onto the dimmed Drop zone. Nothing happens: the page stays `drop.html`, "Got: nothing" is unchanged, no file opens, and the alert stays until you answer it.
  - **A force click under a dialog.** With a Force Touch trackpad: with an alert showing on `dialogs.html`, force click a link and a word on the dimmed page, and tap with three fingers if Look Up is set to that. No Look Up and no preview of the page or the link appears, and the alert stays.
  - **A dialog whose view goes.** Show a prompt, then close its row. Show another, then flip the shield (D154), which ends every web page. Each time nothing crashes: WebKit raises an exception if a dialog's answer is never given.
  - **Certificates are as without us.** Open `https://example.com/`: it loads, with no box. Open `https://self-signed.badssl.com/` and `https://expired.badssl.com/`: each is refused, with no sign-in box, as WebKit refuses them by itself; and `https://client.badssl.com/`, which asks for a client certificate: no sign-in box. Note what each shows.
  - **Quitting with a box showing.** With an alert showing, close the window, and in another run send the browser `kill -TERM` from a terminal: each time it quits at once, as with no dialog, and a `kill -TERM` exits with status 0 (`echo $?`).
- **WebKit's link menu (steps 81, 87).** The menu is WebKit's (D142). Its Download Linked File, Download Image and Download Media do nothing in WebKit on macOS without a private call, so the browser points them at its own action, with public calls only (the Human, 2026-11-18; the way iCab does it, <https://icab.de/blog/?p=119>): the item borrows its "Open … in New Window" partner's request and downloads it in the same view, judged as any navigation is (D20). Never run. Note whether each Download item downloads (step 81), whether Open Link in New Window still makes a new row after the page, and whether a test-hooks run logs `link-menu-hooked`. If a Download item does nothing, the hook wasn't added or the menu's identifiers differ; if it opens a row, WebKit's request isn't of type "other".
- **A page closing itself (step 55, D113).** Heard only through our delegate piece. Note whether the page and its row go, or the page goes blank, or the browser crashes.
- **Drops (steps 88 to 95).** On the launcher and the bar a drop target of ours, over the view, reads the drag itself: the addresses it carries (a file's or folder's as its `file:` URL), or else its text, and whether it started in one of the browser's own views (Q14).
  - The launcher takes links and text as well as files, as on Linux (Q14, D143): `example.com` dragged from the text editor opens there, as if typed (step 90).
  - A folder opens nothing on a Mac, so it is refused, by every way in: dropped on the launcher, dropped on the address field, or typed as a `file:` address, with the notice "This can't be opened here"; so is an app or another package, a folder on disk (M5 Q26, step 90).
  - A file, data or blob link dragged from a web page onto the launcher or the address field is refused, as on Linux (D147, step 91; ea2bbe6).
  - A file dropped on the address field opens in the focused row, as its `file:` address typed would (M5 Q10): drag `pixel.svg` from Finder onto the address field over a page, and the green square opens in that row.
  - **The cursor tells the truth.** Drag `pixel.svg` from Finder over the launcher, and then over the address field, and watch the cursor before letting go each time: it shows the copy badge (+), and the drop opens the file. If AppKit doesn't find our drop target over the view, wry's own handler still answers "copy" for the drag, so the cursor shows the badge and nothing happens: note which view did that.
  - On a page, only a dropped file's address is marked, so a dropped link (step 93's `example.com`) may navigate the page, as WebKit does by itself. A file dropped outside the zone should do nothing (steps 93, 94).
  - A file dropped on the zone reaches the page (step 92): this is the one platform where it should.
  - There is no dimming yet (step 95); check only that a drop on the unfocused half reaches it.
- **The clipboard, dragging out and uploads (steps 96 to 100).** All WebKit's own, with no code of ours (D99, D100, D122): note anything different from Linux. ⌘C and ⌘V may not work (see "Copy and paste" below); use the right-click menu.
- **The shield (steps 101 to 106).** The same bar as on Linux. A flip drops every web page's view and builds new ones; T13 ran steps 101, 102, 104 to 106 and part of 103 with no crash, and a download went on through a flip. Note a page that doesn't load again, a crash, or a download that stops (step 106).
- **Blocking (steps 107 to 110).** The lists are compiled in a helper process, into a store in `$UB/block-lists` (D137). Note how long after a first launch `installed.toml` appears: it's the Mac's compile time, still to be measured (T12). If blocking never starts, run the browser from a terminal and note what it prints.
- **Waking (steps 111, 112).** The wake comes from the system's own notification (`NSWorkspaceDidWakeNotification`), never run. Check a real sleep from the Apple menu, and also closing and opening the lid if it's a laptop.
- **What's under the pointer (steps 113 to 116a).** The script runs in a content world of its own. If nothing stays still, the script isn't running; if the page can see it, that's a security defect: note anything the page's own console shows. Step 116a records whether this Mac's WebKit has scroll anchoring of its own, and whether it and ours together move a button twice; it decides how M5 builds the Human's decision of 2026-11-18 on scroll anchoring.

### From M1 to Simplify

These items were written before the first Mac run, from reading; `HOW.md` records what that run found. Run them again on the merged code.

- **Build.** `cargo build` has no warnings, and `cargo test` passes: note every error. The shell tests in `src/viewer.tests.md` read Linux's `/proc` and are expected to fail on a Mac: note which fail. The master-handle tests there are compiled only on Linux. Don't run `tests/integration/run.py`; it needs Linux.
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
- **Pastes (A4).** No paste is refused for its content. Before text reaches the shell, hidden, look-alike and control characters are removed and look-alike spaces and line breaks become plain ones, and the paste is wrapped in bracketed paste's markers while the shell has the mode on (steps 61 to 64a, in bash and zsh, with the mode on and off). Note a paste that runs before Return with the mode on, a character that reaches the prompt when it should have gone, and a large zsh paste that is slow.
- **Full screen.** WebKit moves the page into a full-screen window of its own (D66).
  - Does WebKit's own full-screen window appear, with the main window unchanged (step 48)?
  - Does Esc always exit, from the text field and with "Try to keep Esc" ticked (steps 50, 51)?
  - Does the page come back to its place and size in the pair (step 50), also after you switch to the main window and select another row while it's full screen?
  - Is a page that isn't shown and focused refused (step 52)? This depends on preferences changed after the view is built taking effect (B33).
  - The browser needs macOS 13 or later (D155): it follows full screen by `fullscreenState` without asking whether it is there. Note your macOS version.
  - **Closing a full-screen page (B30).** Make the main window full screen with its green button. Pair `localhost:8000/fullscreen.html` with another page and click Full screen. Switch back to the main window and close the full-screen page with its pill's close button. The main window should stay full screen; note if it leaves full screen, or anything else changes.
- **Copy and paste.** Try ⌘C and ⌘V between a page, the address field, the terminal and other apps. wry apps may need an Edit menu for these, and the browser has no menu yet. Use right-click › Paste where ⌘V does nothing.
- **Quitting.** With no menu, ⌘Q probably does nothing; close the window instead. Note what it does.
- **The microphone and camera (step 58).** There's no fake-device pre-test on macOS: WKWebView has no public setting for fake devices (D75). Try both with real devices attached. With no handler set, wry 0.57 may grant them on macOS 12 and later (B21), so the page may say "GRANTED", or macOS may ask for access. Before calling a failure a bug, check System Settings › Privacy & Security › Microphone and Camera for the browser. Record what happens.
- **Termination signals (`dispatch2`, D58, D69).** Never compiled: note any build error. Start `target/debug/untitled-browser` from a terminal, with `UB_DATA_DIR="$UB"`. Then, one run each, send SIGTERM (`kill -TERM`), SIGINT (Ctrl-C in that terminal) and SIGHUP (`kill -HUP`): each should save (step 35) and exit with status 0 (`echo $?`). Also run `target/debug/untitled-browser & kill -TERM $!` at once: it may exit 0, or keep running if the signal came in the instant before the signal sources were registered (accepted by D58); note which. In a browser terminal, run `sleep 300`, and `kill -TERM` it from outside: it ends, so the shell's programs don't inherit the ignored signal.
