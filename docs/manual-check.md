# Manual check

One check for M1 to M5 together, with W4's Markdown viewer, W6's table grid, W2's steps, the later W4 and W6 steps, W1's, and M7's tables, Save As… and lanes without icons after them, and last the Develop menu, the File menu's New Document and Open File…, the start page, macOS's question about the downloads folder, and Save As… over the opened file. It is what a person runs on macOS, and it can be run on Linux too. On Linux the automated suite (`tests/integration/run.py`) covers most of it already; this check is for what a person has to see or do, or what needs a real Mac, a real sleep and wake, or another app.

Run the steps in order. Each step says which system it is for (**On**: Both, Linux or macOS): skip the rows that aren't for yours. A macOS row sits where it belongs in the order, so a Mac session runs from top to bottom without going back. Each step says what to do, what you should see, and the decision or ruling it checks. Write down every step that doesn't match, with what you saw instead. The latest results are in `HOW.md`.

## Before you start

### Build and run

On macOS:

1. Install Apple's command line tools: `xcode-select --install`.
2. Install Rust from rustup.rs: `curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh`, then open a new terminal. Or update it: `rustup update`.
3. In the `code` folder, run `cargo build` (step 2 checks it).

On Linux, install the build packages (`libwebkit2gtk-4.1-dev`, version 2.40 or later, and `libgtk-3-dev`), then `cargo build`. (`tests/support/setup-linux.sh` is for the automated suite on a disposable test machine: it edits the system's trusted certificates.)

To quit, close the window (or, on macOS, ⌘Q: step 164).

### The data folder

The check uses a scratch data folder of its own, so it never touches your real navigator. In each terminal you use for the check, set:

```sh
export MAKO="$HOME/mako-check-data"
```

The browser keeps `navigator.toml` (your rows) there; `block-lists` (EasyList and EasyPrivacy and the rules made from them, downloaded at first launch); and `content-rules` (the local-network rules, compiled at launch). Pages keep nothing there. To reset it, quit the browser and run `rm -rf "${MAKO:?set MAKO first}"`, which does nothing if `MAKO` isn't set. Start from a reset folder.

### Starting the browser

Every time this check says **start the browser**, do it from the `code` folder with:

- On Linux, the plain build:

  ```sh
  MAKO_DATA_DIR="$MAKO" cargo run
  ```

- On macOS, the build with test hooks and a fresh test log (several macOS steps read the log; the hooks do nothing else unless their own variables are set). Call it command L:

  ```sh
  rm -f ~/mako-log.jsonl; MAKO_TEST_LOG="$HOME/mako-log.jsonl" MAKO_DATA_DIR="$MAKO" cargo run --features test-hooks
  ```

### Terminals and the Develop menu

A terminal is made with **Open Terminal**, in the Develop menu: ⌥⌘T on macOS, Ctrl+Shift+` on Linux (the key left of 1, whatever it types), or Develop › Open Terminal (Linux: ☰ › Develop › Open Terminal). It adds a lane at the top holding a terminal. The Develop menu is there only while Settings › General › Show Develop menu is on, and a reset data folder has it off: so the steps below turn it on again after each reset of the data folder (steps 29, 49, 88, 169 after step 165's reset on macOS, and 176), and so does step 257, which writes the settings by hand. Settings opens with ⌘, on macOS (or the gear on the bar), ☰ › Settings… on Linux.

### Test pages

Some steps need small pages of your own. Run this once to make them in `~/mako-test` (run it again if an earlier check made the folder: it rewrites every file):

```sh
mkdir -p ~/mako-test/lists && cd ~/mako-test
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
<a href="ads.html">ads</a> · <a href="hop.html">hop</a> · <a href="anchor.html">anchoring</a> · <a href="clickable.html">clickable</a> ·
<a href="lists.html">own lists</a> · <a href="flood.html">flood</a></p>
<p><a href="http://example.com/">a public plain-HTTP link</a></p>
<p><input placeholder="a text field"></p>
EOF
cat > arrived.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Arrived</title><h1>Arrived on localhost</h1>
EOF
cat > probe.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Probe</title>
<p>Image from localhost: <img src="http://localhost:8000/pixel.svg?from=probe-img" onload="r('img','loaded')" onerror="r('img','refused')"> <b id="img">waiting</b></p>
<p>Image from localhost, with a name and password in its address: <img src="http://u:p@localhost:8000/pixel.svg?from=probe-cred" onload="r('cred','loaded')" onerror="r('cred','refused')"> <b id="cred">waiting</b></p>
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
<p><button onclick="window.open('arrived.html')">window.open</button>
<button onclick="window.open()">window.open() with no address</button>
<button onclick="window.open('')">window.open('')</button></p>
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
<button onclick="r.textContent='prompt: '+prompt('A prompt','typed')">prompt</button>
<button onclick="r.textContent='empty confirm: '+confirm('')">an empty confirm</button>
<button onclick="if (confirm('Go to Arrived?')) location.href='arrived.html'; else r.textContent='stayed'">a confirm that navigates</button> <b id="r"></b></p>
<p><a href="dialogs.html?onload">This page with an alert at load</a> · <a href="/auth">A page behind a sign-in box</a> ·
<a href="/auth-image">A protected page with a protected image</a></p>
<p><button onclick="setTimeout(() => alert('An alert from a hidden row'), 5000)">alert in 5 seconds</button> ·
<a href="dialogs.html?loop">A page that alerts for ever</a> ·
<a href="stall.html">A page still loading, with an alert</a></p>
<p>Long words: <button onclick="alert(blocks(1000))">a 10,000-character alert</button>
<button onclick="const v = prompt('A long default', 'y'.repeat(5000)); r.textContent = v === null ? 'prompt: null' : 'prompt: ' + v.length + ' characters, ending ' + v.slice(-4)">a prompt with a 5,000-character default</button>
<button onclick="alert('x'.repeat(1999) + '😀' + 'y')">an emoji at the cut</button>
<button onclick="alert('\uD800')">a broken character</button> ·
<a href="/auth-long">A sign-in box with a long realm</a></p>
<p><iframe src="http://127.0.0.1:8000/dialog-frame.html" width="400" height="60"></iframe></p>
<script>
// Ten characters a block, numbered: block 199 ends at character 2,000.
function blocks(n) { let s = ''; for (let i = 0; i < n; i++) s += String(i).padStart(9, '0') + ' '; return s; }
if (location.search === '?onload') alert('An alert nobody clicked for');
if (location.search === '?loop') for (let n = 1; ; n++) alert('Alert ' + n);
</script>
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
<p><button onclick="const i = new Image(); i.src = '/auth-fresh.svg?n=' + Date.now(); document.body.append(i)">Ask for a sign-in</button>
<button onclick="confirm('A confirm')">confirm</button> <a href="arrived.html">a link</a></p>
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
<li><a href="/gone">A download the server cuts off and can't resume</a></li>
<li><a href="/named?name=..">A download the site names <code>..</code></a></li>
<li><a href="/named?name=..%2F..%2Fescape.txt">A download the site names <code>../../escape.txt</code></a></li>
<li><a id="longname">A download with a 304-byte name</a></li>
<li><a href="file.bin"><img src="pixel.svg" alt="an image in a link"></a> (a link to file.bin around an image)</li>
</ul>
<script>longname.href = '/named?name=' + encodeURIComponent('é'.repeat(150) + '.txt');</script>
EOF
cat > drop.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Drops</title>
<div id="zone" style="border:3px dashed #888;padding:40px">Drop zone</div>
<p><button onclick="alert('An alert over the drop page')">alert</button></p>
<p>Got: <b id="g">nothing</b></p>
<p>Links to drag: <a href="https://example.com/">a web link</a> · <a href="data:text/html,hi">a data link</a> · <a href="file:///etc/hosts">a file link</a> · <a id="bl">a blob link</a></p>
<p style="height:300px">No drop zone here.</p>
<script>
bl.href = URL.createObjectURL(new Blob(['hi'], { type: 'text/plain' }));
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
<p><b id="s">nothing copied</b> · copy events: <b id="ce">0</b> · paste events: <b id="pe">0</b></p>
<p><input placeholder="paste here"></p>
<script>
addEventListener('copy', () => ce.textContent = +ce.textContent + 1);
addEventListener('paste', () => pe.textContent = +pe.textContent + 1);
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
cat > clickable.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Clickable</title>
<style>.t { width: 480px; padding: 12px; margin: 12px 0; border: 1px solid #888; font-size: 16px } .ad { background: #ccc; height: 150px; margin: 8px 0 }</style>
<p>Scroll down until "Scrolled far enough" is near the top of the view. Then rest the pointer on each item in turn: after a second at rest, a grey block is put just above that item (once per item).</p>
<div style="height:600px"></div>
<p>Scrolled far enough</p>
<p>Clicks: <b id="log">none</b></p>
<div class="t" id="i1"><a href="#" onclick="log.textContent='the link'; return false">1. A link</a></div>
<div class="t" id="i2"></div>
<main class="t" id="i3" role="main" tabindex="-1">3. Plain text in a &lt;main role="main" tabindex="-1"&gt;</main>
<div class="t" id="i4" style="cursor:pointer">4. A plain box with a pointer cursor</div>
<div class="t" id="i5"><iframe width="440" height="60" srcdoc="<button onmouseenter='parent.rest(&quot;i5&quot;)' onmouseleave='parent.leave()'>5. A button in a frame</button>"></iframe></div>
<div style="height:2000px"></div>
<script>
const root = i2.attachShadow({ mode: 'open' });
root.innerHTML = '<button style="font-size:16px">2. A button inside a web component</button>';
root.querySelector('button').onclick = () => log.textContent = 'the component button';
let timer;
function rest(id) {
  clearTimeout(timer);
  timer = setTimeout(() => {
    const el = document.getElementById(id);
    if (el.dataset.done) return;
    el.dataset.done = 1;
    const d = document.createElement('div'); d.className = 'ad'; d.textContent = 'An inserted block'; el.before(d);
  }, 1000);
}
function leave() { clearTimeout(timer); }
for (const id of ['i1', 'i2', 'i3', 'i4']) {
  const el = document.getElementById(id);
  el.addEventListener('mouseenter', () => rest(id));
  el.addEventListener('mouseleave', leave);
}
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
cat > flood.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Flood</title>
<p>Asking for a listed tracker every 5 ms, each stamped with when it was asked: <b id="n">0</b> asked</p>
<script>let k = 0; setInterval(() => { fetch('/ub-tracker.json?at=' + Date.now()).catch(() => {}); n.textContent = ++k; }, 5);</script>
EOF
cat > lists.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Own lists</title>
<script src="ub-plain.js"></script>
<style>.box { display: inline-block; padding: 2px 8px; border: 1px solid #888 }</style>
<p>A listed image (<code>/ub-ad.</code>): <b id="ad">waiting</b> · a listed tracker script (<code>/ub-tracker.</code>): <b id="tr">waiting</b></p>
<p>A <code>$redirect</code> script: <b id="rd">waiting</b> · an <code>$important,redirect</code> script: <b id="im">waiting</b> ·
an image at a <code>$document</code> address: <b id="dp">waiting</b> ·
a script listed only by a later update (<code>/ub-later.</code>): <b id="lt">waiting</b></p>
<p><span class="box ub-g">generic</span> <span class="box ub-s">this site's</span> Hidden by the lists? generic: <b id="g">?</b>, this site's: <b id="s">?</b> <button onclick="hid()">Look again</button></p>
<p><button onclick="pop('ub-popup.html')">window.open to a $popup address</button>
<button onclick="pop('ub-docpop.html')">window.open to a $document,popup address</button>
<a href="ub-popup.html" target="_blank">a link to the $popup address, in a new window</a> <b id="p"></b></p>
<p>This page <a href="http://localhost:8000/lists.html">on localhost</a> · <a href="http://127.0.0.1:8000/lists.html">on 127.0.0.1</a> ·
<a href="http://localhost:8000/excepted.html">its copy at an excepted address</a></p>
<script>
const say = (id, t) => document.getElementById(id).textContent = t;
function load(id, tag, src) {
  const e = tag === 'img' ? new Image() : document.createElement('script');
  e.onload = () => say(id, 'loaded');
  e.onerror = () => say(id, 'BLOCKED');
  e.src = src + '?n=' + Date.now();
  if (tag === 'script') document.head.append(e);
}
function hid() { for (const id of ['g', 's']) say(id, getComputedStyle(document.querySelector('.ub-' + id)).display === 'none' ? 'HIDDEN' : 'shown'); }
function pop(u) { const w = window.open(u); say('p', 'window.open gave ' + (w ? 'a window' : 'null')); }
load('ad', 'img', 'ub-ad.svg'); load('tr', 'script', 'ub-tracker.js'); load('rd', 'script', 'ub-redirected.js');
load('im', 'script', 'ub-important.js'); load('dp', 'img', 'ub-page-blocked.svg'); load('lt', 'script', 'ub-later.js');
addEventListener('load', hid);
</script>
EOF
cp lists.html excepted.html
echo '// a script' > ub-plain.js
for f in ub-ad ub-tracker ub-redirected ub-important ub-later; do cp ub-plain.js $f.js; done
cp pixel.svg ub-ad.svg; cp pixel.svg ub-page-blocked.svg
for f in ub-page-blocked ub-popup ub-docpop; do cp arrived.html $f.html; done
cat > lists/easylist.txt <<'EOF'
[Adblock Plus 2.0]
! Title: EasyList (the manual check's own)
! Expires: 4 days (update frequency)
/ub-ad.
/ub-page-blocked.$document
/ub-redirected.$redirect=noopjs,script
/ub-important.$important,redirect=noopjs
/ub-popup.$popup
/ub-docpop.$document,popup
##.ub-g
localhost##.ub-s
@@||localhost^$generichide
@@||localhost^*/excepted$document
EOF
cat > lists/easyprivacy.txt <<'EOF'
[Adblock Plus 2.0]
! Title: EasyPrivacy (the manual check's own)
! Expires: 4 days (update frequency)
/ub-tracker.
EOF
cat > serve.py <<'EOF'
# The test pages' server: the folder's files, on port 8000 (or the port
# given: python3 serve.py 8001), plus
#   /slow             answers after 10 seconds;
#   /redirect?to=URL  a redirect to URL;
#   /big              a 20 MB download, sent over about 15 seconds;
#   /cut?n=N          a download that promises 100 KB and is cut off at
#                     20 KB, the first time for each N; whole after that,
#                     or the rest when it is resumed;
#   /gone             a download that promises 100 KB, is cut off at 10 KB,
#                     and has nothing to resume from (no ETag, no ranges);
#   /named?name=NAME  a small download the site names NAME;
#   /auth             a page behind a sign-in box (any name and password);
#   /auth-image       a page behind it showing an image behind it too,
#                     /auth-pixel.svg;
#   /auth-fresh.svg?n=N  an image behind a sign-in box of its own for each
#                     N (realm "Fresh N"), so that it always asks;
#   /auth-long        a page behind a sign-in box whose realm is 3,000
#                     characters, numbered in blocks of ten;
#   /auth-strict      a page behind a sign-in box (realm "Strict pages")
#                     that takes any name with the password `right` only,
#                     until /auth-strict-change is opened, which makes it
#                     take `changed` only (a password the server stops
#                     taking).
# Every request that carries a sign-in is logged with the name and
# password it carries.
import base64, html, http.server, sys, time, urllib.parse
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
    def download(self, name, size, chunk, pause, stop, resumable=True):
        # A fixed ETag, and ranges, so that a paused or cut-off download can
        # be resumed where it stopped; neither when not resumable.
        etag = '"' + urllib.parse.quote(name, safe="") + '"'
        sent = 0
        asked = self.headers.get("Range", "")
        if asked:
            self.log_message("asked for %s (If-Range: %s)", asked, self.headers.get("If-Range"))
        if resumable and asked.startswith("bytes=") and asked.endswith("-") and self.headers.get("If-Range", etag) == etag:
            sent = int(asked[6:-1])
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {sent}-{size - 1}/{size}")
            stop = size
        else:
            self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(name, safe=""))
        self.send_header("Content-Length", str(size - sent))
        if resumable:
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
        auth = self.headers.get("Authorization", "")
        given = base64.b64decode(auth[6:]).decode(errors="replace") if auth.startswith("Basic ") else ""
        if auth:
            self.log_message("sign-in sent for %s: %s", url.path, given or auth)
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
        elif url.path == "/gone":
            self.download("gone.bin", 100_000, 10_000, 0.2, 10_000, resumable=False)
        elif url.path == "/named":
            self.download(query.get("name", ["named"])[0], 1000, 1000, 0, 1000)
        elif url.path == "/auth-strict-change":
            strict[0] = "changed"
            self.page(200, b"<!doctype html><title>Changed</title><h1>/auth-strict now takes the password changed</h1>")
        elif url.path == "/auth-strict":
            name, _, password = given.partition(":")
            if password != strict[0]:
                self.page(401, b"<!doctype html><title>Not signed in</title><h1>Not signed in</h1>",
                          [("WWW-Authenticate", 'Basic realm="Strict pages"')])
                return
            self.page(200, f"<!doctype html><title>Signed in</title><h1>Signed in as {html.escape(name)}</h1>".encode())
        elif url.path == "/auth-long":
            if not given:
                realm = "".join(f"{i:09d} " for i in range(300))
                self.page(401, b"<!doctype html><title>Not signed in</title><h1>Not signed in</h1>",
                          [("WWW-Authenticate", f'Basic realm="{realm}"')])
                return
            self.page(200, b"<!doctype html><title>Signed in</title><h1>Signed in past the long realm</h1>")
        elif url.path in ("/auth", "/auth-image", "/auth-pixel.svg", "/auth-fresh.svg"):
            fresh = url.path == "/auth-fresh.svg"
            realm = "Fresh " + query.get("n", [""])[0] if fresh else "Test pages"
            if not given:
                self.page(401, b"<!doctype html><title>Not signed in</title><h1>Not signed in</h1>",
                          [("WWW-Authenticate", f'Basic realm="{realm}"')])
                return
            user = html.escape(given.split(":")[0])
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
port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
http.server.ThreadingHTTPServer(("", port), Handler).serve_forever()
EOF
```

For the Markdown viewer's steps (222 to 231, 261 and 262, and Save As's and Open File's, 291 to 292 and 303 to 305) and the local links' steps (263 to 265), make a folder of notes beside them (run it again to rewrite them):

```sh
mkdir -p ~/mako-test/notes && cd ~/mako-test/notes
cp ../pixel.svg . && echo "plain text" > notes.txt
cat > read.md <<'EOF'
# Read me

Some *emphasis*, **strong**, `code` and a [link](other.md).

## Links

- [Another note](other.md)
- [A web page](https://example.com)
- [A text file of the folder](notes.txt)
- [A note outside this folder](../outside.md)

## Images

In the folder: ![a green square](pixel.svg)

Outside the folder: ![another green square](../pixel.svg)

## Raw HTML

<details>
<summary>Click to open</summary>

Hidden until opened.

</details>

Press <kbd>Ctrl</kbd>+<kbd>C</kbd> to copy.

<script>document.body.textContent = "SCRIPT RAN"</script>

<img src="pixel.svg" alt="a kept square" onerror="document.body.textContent = 'ONERROR RAN'">

<img src="missing.svg" alt="a missing square" onerror="document.body.textContent = 'ONERROR RAN'">

## The look

> [!NOTE]
> A note.

> [!TIP]
> A tip.

> [!IMPORTANT]
> Something important.

> [!WARNING]
> A warning.

> [!CAUTION]
> A caution.

- [ ] A task to do
- [x] A task done

| Name | Count |
|------|------:|
| one  | 1     |
| two  | 22    |

~~~sh
echo "a code block"
~~~

> A quotation, long enough to wrap: the quick brown fox jumps over the lazy dog, again and again.

### A third-level heading

The end.
EOF
printf '# Another note\n\n[Back to the first](read.md)\n' > other.md
printf '# Outside the folder\n\nA note beside the notes folder, not in it.\n' > ../outside.md
cat > index.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Notes</title>
<p><a href="read.md">Read me, a Markdown file</a></p>
<p><a href="page.html">Another page of this folder</a></p>
<p><a href="../index.html">The test index, outside this folder</a></p>
EOF
cat > page.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Another page</title>
<p>Another page of the notes folder.</p>
EOF
head -c 5000000 /dev/zero | tr '\0' 'a' > huge.md
```

For the table grid's steps (232 to 246, M7's, 275 to 289, and step 303), make a folder of tables beside them (run it again to rewrite them):

```sh
mkdir -p ~/mako-test/tables && cd ~/mako-test/tables
printf 'id,name,city\n1,Ann,Oslo\n2,Bo,Lima\n3,Cy,Rome\n' > people.csv
printf '{"id":1,"name":"Ann"}\n{"id":2,"name":"Bo"}\n{"id":3,"name":"Cy"}\n' > people.json
printf '{\n  "a": 1\n}\n' > pretty.json
printf '[\n  {"id": 1, "name": "Ann"},\n  {"id": 2, "name": "Bo"}\n]\n' > list.json
printf '{"data": [{"id": 1, "name": "Ann"}, {"id": 2, "name": "Bo"}]}\n' > wrapped.json
printf 'this is not a parquet file' > bad.parquet
printf 'a,b\n1,outside\n' > ../outside.csv
python3 - <<'EOF'
with open("big.csv", "w") as f:
    f.write("n,square,word\n")
    for n in range(1_000_000):
        f.write(f"{n},{n * n},w{n}\n")
with open("odd.csv", "w", encoding="utf-8") as f:
    f.write("what,text\n")
    f.write("bell,ring\u0007ring\n")
    f.write("bidi,abc‮def\n")
    f.write("long," + "x" * 12000 + "\n")
long_note = "The quick brown fox jumps over the lazy dog. " * 120
medium_note = "A note longer than its cell but shorter than two lines of seventy characters so it wraps once and grows down."
with open("sales.csv", "w") as f:
    f.write("id,city,amount,zip,note\n")
    for row in [(1, "Oslo", 300, "0150", "ok"), (2, "Lima", 1200, "15001", "ok"), (3, "Rome", 300, "00184", long_note),
                (4, "Oslo", 4500, "0151", ""), (5, "Lima", 90, "15002", medium_note), (6, "Rome", 4500, "SW1A", ""),
                (7, "Oslo", 1200, "0152", "ok"), (8, "Lima", 300, "15003", ""), (9, "Rome", 90, "00185", "ok"),
                (10, "Oslo", 90, "0153", ""), (11, "Lima", 4500, "15004", "ok"), (12, "Rome", 1200, "00186", "")]:
        f.write(",".join(str(v) for v in row) + "\n")
with open("cities.tsv", "w") as f:
    f.write("city\tcountry\tpopulation\n")
    f.write("Oslo\tNorway\t709000\nLima\tPeru\t10000000\nWashington, D.C.\tUnited States\t689000\n")
with open("prices.csv", "w") as f:
    f.write("item;price;qty\napple;1,20;3\npear;0,95;5\n")
EOF
cat > index.html <<'EOF'
<!doctype html><meta charset="utf-8"><title>Tables</title>
<p><a href="people.csv">People, a CSV file</a></p>
<p><a href="people.json">People, a JSON file</a></p>
<p><a href="../outside.csv">A CSV outside this folder</a></p>
EOF
```

Then, in the `code` folder, write the same people as Parquet and as Arrow with the tests' own writer:

```sh
cargo run -q --example table_fixture ~/mako-test/tables/people.csv ~/mako-test/tables/people.parquet
cargo run -q --example table_fixture ~/mako-test/tables/people.csv ~/mako-test/tables/people.arrow
```

Copy any PDF into `~/mako-test` as `test.pdf`. Then serve the folder, and leave this terminal open:

```sh
cd ~/mako-test && python3 serve.py 2>&1 | tee ~/mako-serve.log
```

Its log, in that terminal and in `~/mako-serve.log`, is how you see what reached the server: each request is a line such as `"GET /pixel.svg?from=probe-img HTTP/1.1" 200`. It listens on every interface, so other devices on your network can reach it too; on macOS, allow Python when the firewall asks. Your machine's address on the local network is `ipconfig getifaddr en0` on macOS, `hostname -I` on Linux; below it's written `192.168.x.x`.

A probe page opened as a file counts as a public page for the local-network guard, so it stands in for a public site trying to reach your machine.

The shield is one switch for the whole open web, local pages included (D154), with two modes, trusted and secure. The shield's tooltip, Settings and the launch notices still call the secure mode "untrusted", and the steps quote them as they read. It starts secure with a reset data folder, and is kept over a restart (D227, At launch as it was at quit). Unless a step says to quit trusted, leave the shield filled (secure) before you quit, so each restart starts secure as the steps expect. For the drop, upload and drag-out steps, keep a file manager (Finder on macOS) open on `~/mako-test`, and a plain text editor (TextEdit on macOS) with the text `example.com` on one line and `hello world` on another.

On macOS, set System Settings › Appearance › Accent colour to a strong colour (red) for the whole check: the browser adds no colour of its own (steps 167 and 168), and a red accent shows where one would come from.

## Steps

### Building

| # | On | Do | Expect |
|---|---|---|---|
| 1 | macOS | Run `rustc --version`. Look at Apple menu › About This Mac, and Safari › About Safari. | Rust 1.91 or later (the code uses `floor_char_boundary`). Write down the three versions: several steps below are about this Mac's WebKit. |
| 2 | Both | In the `code` folder, run `cargo build`, then `cargo build --features test-hooks`. | Both build, with no warnings. macOS: M5's code to the end of part 2 (`640cda9`) was built on a Mac (request 68, as the M5 code review records). What changed since, the M5 review's fixes (among them the kept sign-ins' one rule in `wrapper/mod.md`, which macOS's sign-in box now uses), hasn't been built on a Mac: note every error and warning with its file and line, and stop if the build fails. |
| 3 | macOS | Run `otool -l target/debug/mako-browser \| grep -A4 LC_BUILD_VERSION`. | It shows `minos 13.0`: the browser declares macOS 13 (D155, M5 Q7). If you have a hand-made app bundle (`~/Desktop/Browser/Mako.app`, or `Mako Debug.app` for a debug build) with an `Info.plist`, its `CFBundleIdentifier` is `org.makobrowser.mako` (`org.makobrowser.mako.debug` for the debug one); add `<key>LSMinimumSystemVersion</key><string>13.0</string>` to it, and note where that bundle's recipe should live: the repository has none. |
| 4 | macOS | Run `cargo clippy --all-targets`, then `cargo tree -p muda --target aarch64-apple-darwin`. | Clippy gives no warning in `wrapper/macos.rs` or `main.rs`. The tree is what the menu bar's crate brings in (M5 T10): it starts `muda v0.21.2`, and directly under it are `crossbeam-channel`, `dpi`, `keyboard-types`, `objc2`, `objc2-app-kit`, `objc2-core-foundation`, `objc2-foundation`, `png` and `thiserror`, and nothing else. Of everything in it, ten packages came with the menu bar: `muda` itself, `keyboard-types`, `png`, and under `png` `flate2`, `fdeflate`, `crc32fast`, `miniz_oxide` 0.8.9 and 0.9.1, `adler2` and `simd-adler32` (`png` is only for menu icons, which the browser doesn't use); the rest was in the macOS build already. Note anything else. |
| 5 | macOS | Run `cargo test`, then `cargo test --features test-hooks`. Don't run `tests/integration/run.py`: it needs Linux. | All pass, and three are ignored (`the_current_lists_against_the_old_converter`, `what_the_current_lists_lose`, `a_move_past_its_folders_rows_keeps_the_order`). None needs Linux's `/proc` any more: the two shell tests in `src/viewer.tests.md` that do, `dropping_signals_no_unrelated_process_that_reuses_a_dead_foreground_groups_id` and `the_pid_counter_is_put_back_when_the_start_panics`, pass on a Mac without checking anything (each prints a "SKIPPED" line, shown with `-- --nocapture`); the other shell tests ask `ps` and macOS's own calls. The three in `tests/test_hooks.rs` take their build lock in the target folder, so they run on a Mac too. Note every failure, by name. |

### Launch and the empty view

| # | On | Do | Expect |
|---|---|---|---|
| 6 | Both | Start the browser with a reset data folder. | One window: the bar at the top and the start page below it (step 306; macOS: if it exits at once, printing "content rules failed to compile", note it: WebKit couldn't compile the local-network rules). The bar holds, left to right, the rows-pane button (a sidebar icon: a window outline with a panel down its left side, not ☰; D180), back, forward, reload, Home (a house, D169), New (a "+"), the address field with the star at its end, the shield, filled (secure: a first launch, D227), then ☰ on Linux or the gear on macOS (each bar holds only its own system's icon, D206), and last the bell, with no count: there is no notice (D229). The bell holds the notices and the downloads alike: there is no Downloads button. No notice pane opens. The field shows the hint "Type an address, or click New". The pane is closed. macOS: the menu bar shows the app's name, then File, Edit, View, History, Window and Help (step 158). |
| 7 | Both | In a terminal outside the browser, run `pgrep -l -P $(pgrep -nf 'target/debug/mako-browser$')`: the `$` matches the browser alone, not the block lists' compile helper, whose command goes on with `--compile-block-lists`. (On macOS, `pgrep` leaves out its own ancestors, so run from a terminal inside the browser it finds nothing.) | No shell (such as `zsh` or `bash`) is listed: nothing runs until you choose (D54). WebKit's own processes may be listed, and for the first minute or so of a first launch the browser's own helper compiling the block lists (D137), a second `mako-browser`; only a shell would be wrong. |
| 8 | Both | Make the window small, then large. | The bar always spans the top and nothing overlaps. The window doesn't shrink below its minimum size. Every view lands in its place and resizes with the window. |

### macOS: the pop-up probe

Run this first on a Mac: if any of it fails, the rest of the check waits for the Agent. On macOS a new page now shares its opener's controller, its scripts and rules, and the anchoring script isn't added to it again (M5 WR-P2, as ruled in Q9: one way on both systems). There is no switch back, so a failure is a stop. Steps 103, 197 to 199, 99 and 106 check the same later, on both systems.

| # | On | Do | Expect |
|---|---|---|---|
| 9 | macOS | Wait until `ls "$MAKO/block-lists"` shows `installed.toml` (about a minute after step 6). Then: (a) open `localhost:8000/signin.html` and click "Sign in with a pop-up"; (b) open `localhost:8000/popup.html`, click "The anchoring page in a new window", point at its first button ("a block appears above me") and keep still; when the block appears, click without moving; then type `localhost:8000/anchor.html` in the pop-ups row and do the same there; (c) open `popup.html` again and click "The ads page in a new window"; close the pop-ups row with its pill's close button and reload the ads row; click the shield twice and reload it again; (d) click the shield (trusted), open `popup.html`, click "The ads page in a new window", and click the shield again (secure); (e) on `popup.html` click "The downloads page in a new window", and download `file.bin` there (if macOS asks about the Downloads folder, click Allow: step 71); (f) right-click "A link to a new window" and choose Open Link in New Window. Then quit, and start the browser again. | (a) "Sign-in window" opens as a new row right after, with the same `who=me-…` cookie as its opener, and "Link to the opener: kept". (b) Both times the button doesn't move on screen (no jump of a block's height, or of two), and the page says "Clicks: the grow button": the anchoring script runs once in the pop-up and once in the opener. (c) The ad and the tracker say "BLOCKED" and the script on no list "loaded": at first, after the opener is closed, and after the two flips. (d) Trusted, all three say "loaded": a trusted opener's pop-up has no lists. (e) The download is listed and saved. (f) A new row opens right after. No pop-up opens or closes with a crash or an exception. If any of this fails, write down which, and stop the check here. |

### The bar and addresses

| # | On | Do | Expect |
|---|---|---|---|
| 10 | Both | With nothing selected (as at launch), click the address field, type `http://example.com` and press Return. Open the pane (the rows-pane button). Then click Back. | No notice in the field (D141). Our own grey error page fills the area below the bar: a circled "!", the heading "This address was refused", the address in a monospaced line, and "Refused: plain HTTP is only allowed on your local network". The field holds the address. No row is made: the pane is empty. Back is enabled; Forward and Reload are greyed. Back takes the error page away: the empty view again, with the hint. (Typed text that isn't an address is a search since D215: step 247.) |
| 11 | Both | Type `example.com` and press Return. | The page loads over HTTPS in a new row. The address shows `https://example.com/` or similar, with **example.com** emphasized and the rest de-emphasized. |
| 12 | Both | Click the address field. Then press Escape. | The whole URL shows as plain text, selected, ready to edit. Escape brings the emphasized display back. |
| 13 | Both | Type `en.wikipedia.org/wiki/Web_browser`. Click Back, then Forward. Then Reload. | Back returns to example.com, Forward to Wikipedia, and Reload reloads it. **wikipedia.org** is the emphasized part. |
| 14 | Both | Make the window narrow, on a page with a long address. | The emphasized domain stays whole; the address is cut with "…" around it. |
| 15 | Both | On the Wikipedia page, scroll down a little. Type `javascript:alert(1)`. Then click Back. | Nothing runs and no dialog appears. The error page takes the page's place: "This address was refused", `javascript:alert(1)`, and "Refused: a typed address can't run a script" (D141). The field holds `javascript:alert(1)`; Back is enabled, Forward and Reload greyed. Back shows the page as it was, scrolled where you left it: it wasn't loaded again. |
| 16 | Both | Type `https://user:pw@example.com`, then click Back. | Nothing loads. The error page: "This address was refused", "Refused: address contains a username or password". Secure, a password typed before a host is refused (D215), and the bell counts a notice offering Settings (steps 258 to 260). Back shows the Wikipedia page again. |
| 17 | Both | Type `youtube.com/@YouTube`. | It opens: an `@` after the first `/` is part of the address, not a password. |
| 18 | Both | Copy text with a right-to-left override in it: macOS `printf "javascript:alert('\xe2\x80\xae')" \| pbcopy`; Linux the same into `wl-copy` or `xclip -selection clipboard`. Paste it into the address field and press Return. Then quit and start the browser again, and select the row. | The error page "This address was refused", "Refused: a typed address can't run a script", and the address it shows holds the override escaped (`%E2%80%AE`), never the character itself, so it can't reorder the text (M5 Q40). After the restart the row holds its page's own address, never the refused text: nothing of a refusal is saved. (Before D215 this step pasted `abc`, the override and `def`, which is now a search.) |
| 19 | Both | Type `file:///etc/hosts`. | The file opens and shows as text. macOS: if it fails, note how; steps 54 and 55 depend on it. |
| 20 | Both | Type `mailto:someone@example.com`. Then type `data:text/html,<h1>hi</h1>`. | Both open (D20): the mail app opens, if one is set up, and the data page shows "hi". |
| 21 | Both | Type `localhost:8000`. | The test pages' index opens over plain `http://`, with **localhost** emphasized. |
| 22 | Both | Type `192.168.x.x:8000` (your machine's address, without `http://`). Also type your router's address, such as `192.168.1.1`, if it has a web page. | Both open over plain `http://`. macOS 15 and later may ask before the browser reaches devices on the local network: note whether it asks, and what happens if you refuse. |
| 23 | Both | Type `http://example.com`. Then click Back, and on the test index click "a public plain-HTTP link". | The typed address gets the error page: "This address was refused", "Refused: plain HTTP is only allowed on your local network". The link opens nothing and the index stays: the page's own refused navigation isn't the user's address, so it goes to the notice pane: the bell shows a count of 1 (M5 Q39, D229). Hovering the bell shows "Notifications, 1 open". |
| 24 | Both | Click the bell. Click the notice's line. Click the bell again. Then click "a public plain-HTTP link" again, click the bell, and click the Downloads button. macOS: look at the pane in light and in dark mode (System Settings › Appearance). | The bell opens the notice pane at the window's right, below the bar, as wide as the Sidebar and over the page: the page doesn't move or narrow (D229). Its top has Sort ("Newest first") and Acknowledge All. The notice is one line: an icon, "This address was refused", its time and a ✓. Clicking the line expands it to "Refused: plain HTTP is only allowed on your local network". The bell closes the pane. The second refusal merges into the first: one line, "×2", and the bell still counts 1. The downloads panel opens over the pane, and the pane stays open. The bell, the pane and its text are greys, in light and dark mode. |
| 25 | Both | With the notice there, click in the address field, type a letter and press Escape. Click the page. Open the pane and click a row in it. Press Tab to the shield (right of the field: D171) and press the down arrow and a letter. Then press Tab until the bell has the keyboard; press Shift, Control, Option (Linux: Alt) and Command (Linux: Super) alone; then Return; then Escape. | None of these takes the notice away: the bell's count stays, since a notice leaves only when it is answered, acknowledged or no longer true (D229). Tab reaches the bell, last on the bar. Return there opens the pane, with the keyboard in it; Escape closes it and gives the keyboard back to the bell, its ring showing. macOS, with VoiceOver on (⌘F5): the notice is read out as it comes; note where VoiceOver lands when it follows the pointer over the bar. |
| 26 | Both | Type `localhost:8000/slow` (it answers after 10 seconds; `httpbin.org/delay/10` is a public one), and click the reload button while it loads. Then type `https://localhost:9` (nothing listens there). | While it loads, the button shows Stop. Clicking it stops the load. The address field never shows the stopped address, even briefly. The failed load ends with the button back to Reload. macOS has no failed-load hook, so the mark of your navigation lasts until the next commit (B9): note what the bar shows for `localhost:9`. |
| 27 | Both | Over the test index, drag onto the address field, each in turn: the text `example.com` from the text editor, a link from another app (such as a link in another browser), and `pixel.svg` from the file manager. Go back to the index after each. Then drag each onto the bar's Back button instead of the field. Then drag `hello world` from the text editor onto the field. macOS: watch the cursor before letting go each time. | Each address opens in the focused row, as if typed (M5 T12, Q10): `example.com`, the link's page, and the green square at its `file:` address. The same onto a button: a drop anywhere on the bar is a drop on the field (M5 Q13). `hello world` opens nothing: the field keeps the index's address, and a notice comes to the notice pane: "This isn't an address", which expands to "Not an address. Type a web address, such as example.com" (M5 Q40, D229). A drop stays an address: it is never searched (D215). macOS: the cursor shows the copy badge (+) for each address, and each opens; a badge with nothing opening means our drop target wasn't found (the log then has `drop-via-wry`: note which). |
| 28 | Both | Drag the `mako-test` folder from the file manager onto the address field. Then type the folder's address, `file://` and its full path (such as `file:///Users/you/mako-test`), and press Return. macOS: then drag an app from Applications onto the field. macOS: after each of the three, run `grep -E '"navigation"\|"engine-load"' ~/mako-log.jsonl \| tail -3`. | Linux: the folder opens, as WebKit shows a folder (D143). macOS, where WebKit shows no folder: each time nothing opens, the page stays, and a notice in the notice pane says "This can't be opened here" (M5 Q26, D229); the app is refused the same way, a package being a folder on disk. Each time, the last line the `grep` shows is a `navigation` with the folder's (or the app's) `file:` address and `"decision": "Refuse(Folder)"`, and no `engine-load` line comes after it. An `engine-load` line names no address, only WebKit's call (such as `"call": "provisional-failed"`, with `NSURLErrorDomain`): one after the refusal would mean WebKit was asked to load it. |

### Pages and the navigator

| # | On | Do | Expect |
|---|---|---|---|
| 29 | Both | Reset the data folder and start the browser. Open the rows pane (the sidebar button at the left of the bar). Click the rows-pane button again. Then open Settings, and in General tick Show Develop menu; close Settings. | The pane opens on the left, holding the navigator only: New is on the bar, not in the pane (M5 T13). The view moves right to make room. The second click closes the pane, and it leaves nothing on screen. Show Develop menu is off until ticked; ticked, the Develop menu is in the menus (macOS: the menu bar, between History and Window; Linux: the ☰ menu), as steps 293 and 294 check. |
| 30 | Both | Open the pane. Click New on the bar. Then choose Open Terminal (⌥⌘T; Linux: ☰ › Develop › Open Terminal). Type `echo hi` and press Return, without clicking. | New opens the launcher in a new row at the top of the list, before any section, selected (D217); its pill reads "New" with "Launcher" beneath (M5 Q17). Open Terminal adds another row at the top, before the launcher's, selected, holding a terminal with your usual shell (D289); the launcher's row stays. The keys go to the terminal with no click: `hi` is printed. |
| 31 | Both | In the terminal's row, type `example.com` in the address field. | The terminal's shell ends and the page opens in its place, in the same row (D42). |
| 32 | Both | Choose Open Terminal. In its row, type `http://example.com`. Then click Back, and type `echo still` in the terminal. Then click New, and in the launcher's row type `http://example.com`; click Back. | The error page covers the terminal (step 23's words), and no row is added. Back shows the terminal again, and its shell is still running: `still` is printed. The same over the launcher: the error page covers it, and Back shows the launcher again (M5 T9). |
| 33 | Both | In that terminal's row, type `localhost:8000`. Its pill now shows the page's title, "Test pages", with the host beneath. Drag that pill onto the right half of the `example.com` row. | The two pages pair in one row, "Test pages" on the right, side by side 50/50. The other row disappears. |
| 34 | Both | Click the left page, then the right page. | The page clicked last is focused: the bar shows its address, and it alone has the grey outline; the other page isn't dimmed (D176). |
| 35 | Both | Click into the text field on the right page and type. Press Tab six times and type again. Try a page's own `window.focus()` too, if you have a page that calls it. | Linux: all the text goes to the right page; Tab never moves the keys to the left page, the bar or the pane. macOS: the focus hold isn't built (B31): note where the keys go. |
| 36 | Both | With the right page focused, click Back, Forward and Reload. | Each acts on the right page only. |
| 37 | Both | Drag the divider between the pages left and right, well over each page. Then try with the right mouse button. | Both pages follow the pointer, and neither gets narrower than its minimum. The right button does nothing. macOS: the resize cursor shows over the divider. |
| 38 | Linux | Click New, which adds a second row (a launcher). Then select the pair's row again. | The divider is back at 50/50. |
| 39 | Both | Look at the pills, without hovering. | Every pill shows its close button all the time, not only on hover (M5 VP-P1). A running page shows a dot. |
| 40 | Both | Drag the terminal's row by its grip above the pair's row. | The rows change places. |
| 41 | Both | Look for an unpair button on the pair: there is none. Drag the pair's right pill down into the gap below its row, and hold it there before letting go. Then drag another page's pill onto the pair's row and hold it with the pointer in each third of the row in turn, left, middle and right; let go in the middle third. Drag the middle pill of that row of three sideways until the pointer is in the row's right third, and let go. Last, hold another page's pill over the middle of the full row. | The dragged pill follows the pointer as a copy, and a dashed outline (the placeholder) shows where it would land. Held in the gap, the placeholder is a row of its own there; let go, the page is in a row of its own, and the pair's row keeps its left page (D179). Over the pair's row the copy is a third of the row wide, centred on the pointer, and the placeholder follows the pointer's third: the left third puts the page first, the middle third between the two, the right third last (D185). Let go in the middle third, and the row holds three pages side by side in equal shares, the new one in the middle, with a divider between each two (D177). The middle page moves to the right end once the pointer is in the right third (D178). Over the middle of the full row, the placeholder stays in a gap above or below it, never in the row: a full row takes no fourth page. |
| 42 | Both | Have at least three rows (click New to add some). Select a row in the middle and close its page with its pill's close button. Then select the last row and close it. | The page leaves the navigator, and its row with it. The row that took its place is selected, shown, with no click; closing the last row selects the one before it (M5 Q27). The empty view shows only when no rows are left. |
| 43 | Both | Open `localhost:8000/ticks.html` in a row, then quit and restart. Run `head -n 1 "$MAKO/navigator.toml"`. | The rows, sides and order are as you left them. Nothing is selected and nothing runs: the empty view, as in step 6. The file starts `version = 4` (M5 part 2's T0b: rows of up to three, D177). |
| 44 | Both | Select the ticks row and let it count. In another terminal, run `pkill -TERM -f target/debug/mako-browser`. Restart. | The ticks pill shows a recent count, not "Ticks 0": a page's title is held in memory and saved on the signal. |
| 45 | Both | Close pages until nothing is left. Then type `example.com`. | The empty view, as in step 6. The page opens in a new row. |
| 46 | Both | Quit, add a stray line such as `oops` to `"$MAKO/navigator.toml"`, and restart. | The navigator starts empty. The pane says the saved navigator couldn't be read and names the copy it kept (`navigator.toml.damaged-…`). |
| 47 | Both | Quit, and in `navigator.toml` change one id to `e999999999`. Restart. | As in step 46: the file is set aside and the navigator starts empty (B12). |
| 48 | Both | macOS: quit and start the plain build for this step (`MAKO_DATA_DIR="$MAKO" cargo run`). In Settings › General untick Show Develop menu. Right-click a web page, a link and an image (`localhost:8000/probe.html` has all three). Right-click the bar, the pane, the launcher and a terminal too. Then tick Show Develop menu again and right-click the same. macOS: then quit and start the browser as usual (command L). | With Show Develop menu off, no menu has "Inspect Element": the developer tools are off in every view, in debug builds too (M5 B52). With it on, the web page's, the link's and the image's menus have WebKit's Inspect Element (D289; macOS: unchecked, note it), and the bar's, the pane's, the launcher's and the terminal's still don't: the tools are a web page's only. |

### Isolation

| # | On | Do | Expect |
|---|---|---|---|
| 49 | Both | Reset the data folder, start the browser, and tick Show Develop menu (as in step 29). Open `localhost:8000/store.html` and click Remember me. Open the same address in a second row. | The second page shows "none" for both: each page has its own store (D46). |
| 50 | Both | Sign in to a real site in one page. Open the same site in another page. | The second page isn't signed in. |
| 51 | Both | Quit and restart. Open both pages again. Run `ls "$MAKO"`. macOS: also look in `~/Library/WebKit` and `~/Library/Caches` for anything under the browser's name. | Nothing is remembered: store.html shows "none", and the site isn't signed in (these pages were secure: a secure-mode page keeps nothing past its row, D167). The data folder holds `navigator.toml`, `block-lists` and `content-rules` (on macOS too: each data folder has its own rule store, M5 T21), and whatever trusted pages earlier in this check kept: `web-data` and `history.toml` on Linux, `settings.toml` if a setting was changed. macOS: trusted pages keep their site data in WebKit's own store for the app, under `~/Library/WebKit` (D167), so data there from the trusted visits of step 9 is expected; note anything there from these secure-mode pages' site (unchecked on a Mac). |
| 52 | Both | Quit. Run `mkdir -p "$MAKO/site-data" && touch "$MAKO/site-data/old-cookie"`. Start the browser. | The `site-data` folder is gone (D65). Nothing else in the folder changed. |
| 53 | Both | Drag text, a link and a file from another app onto the pane. | Nothing reaches it: no text, no message, and the source app doesn't report a move (D45, D185). macOS: note what the pane does with each (unchecked on a Mac). A terminal takes drops: step 270. |

### The local network

| # | On | Do | Expect |
|---|---|---|---|
| 54 | Both | Type `file://` followed by the full path of `~/mako-test/probe.html` (for example `file:///Users/you/mako-test/probe.html`). | Both images say "refused" and the fetch "failed", and the server log shows no request with `from=probe`: a public page can't reach a local server in the background. |
| 55 | Both | On that page, click "A link to localhost". Go back, and click "A sign-in redirect to localhost". | Both open "Arrived on localhost" as its own page. |
| 56 | Both | Type `localhost:8000/probe.html`. | Both images say "loaded" and the fetch "reached", and the server's log shows all three requests (`from=probe-img`, `from=probe-cred` and `from=probe-fetch`): a local page may reach the local network, and the local-network rules let its requests through, an address with a name and password in it too. Such an image is refused only on the `file:` page (step 54), a public page: the guard's pattern takes an address's credentials into account (M5 T4 P5). |
| 57 | Both | Type `https://httpbin.org/redirect-to?url=http://localhost:8000/arrived.html` (a public site redirecting to localhost, as a sign-in callback does). If httpbin.org can't be reached or refuses the redirect, type `localhost:8000/redirect?to=http://localhost:8000/arrived.html`; that checks only that a redirect is followed, and step 55 stands in for the public one. | "Arrived on localhost" opens. |
| 58 | Both | Open `localhost:8000/frame.html` (a local page framing a public one) and click its link. | "Arrived" opens. macOS judges navigations without redirect information (B3): if the click does nothing until the page is reloaded, note it. |

### Full screen

| # | On | Do | Expect |
|---|---|---|---|
| 59 | Both | Pair `localhost:8000/fullscreen.html` with another page, with the pane open. On the full-screen page, click Full screen. | Linux: the main window goes full screen showing only that page: no bar, pane, divider or other page, and no notice. macOS: WebKit moves the page into a full-screen window of its own; the main window is left as it was, and WebKit shows no notice (D87). |
| 60 | Both | Press a key other than Esc (on Linux, also not `f`), or click in the page. | The page stays full screen. |
| 61 | Both | In full screen, type `f` in the page's text field. | Linux: full screen ends (WebKitGTK's own key, D66, B34). macOS: the `f` is typed and the page stays full screen; note it if not. |
| 62 | Both | Click in the page's text field, then press Esc. Then, macOS: go full screen again, switch to the main window (⌘`), select another row, select the pair again, and press Esc in the page. | Full screen ends. The pane, the pair and the divider are as they were before. macOS: the main window never changed while the page was full screen, and the page comes back to its place and size in the pair, also after the row change. |
| 63 | Linux | Tick "Try to keep Esc", click Full screen, and press Esc. | Full screen ends anyway, and stays ended. (On macOS a page can't keep Esc at all, D87.) |
| 64 | Both | Click "Full screen in 1 second", then at once click the other page of the pair. | Nothing stays full screen, and the main window doesn't go full screen: only the shown, focused page may (D77). The page may briefly show full screen beginning and ending. macOS: note any flash. |
| 65 | Both | On a video site, use the video's full-screen button. Press Esc. | The video fills the screen, with nothing of the browser's; Esc ends it. |
| 66 | macOS | Make the main window full screen with its green button. Pair `localhost:8000/fullscreen.html` with another page and click Full screen. Switch back to the main window and close the full-screen page with its pill's close button. | The main window stays full screen, and nothing else changes (B30). |

### Pages

| # | On | Do | Expect |
|---|---|---|---|
| 67 | Both | Open `localhost:8000/test.pdf`, and a PDF on any public site. | Each displays (B11). |
| 68 | Both | Click New and type `localhost:8000/close.html` into the launcher's row, and wait. Then open `example.com` in a row, click New, drag the launcher's pill onto the right half of the example.com row, click the launcher's half, and type `localhost:8000/close.html` there. | A page goes when its window goes (D113). WebKit lets a page close itself only if a script opened it or it has one page in its history, so it's opened from a launcher here. Alone, the page closes itself after half a second and its row goes with it, as if you had closed it: the neighbouring row is selected (M5 Q27). In the pair, it goes and leaves example.com alone in the row. The browser goes on working. macOS: the close is heard only through our own delegate piece (D124): note it if the page goes blank instead, or the browser crashes. |
| 69 | Both | Open `localhost:8000/popup.html`. Click the link; go back to the pop-ups row and click the window.open button. Then click "window.open in 10 seconds" and wait. | The link and the button each open "Arrived" as a new row right after the pop-ups row, shown and focused at once (D126). No window of its own opens. The late one opens nothing and the page says "refused": only a click opens a page (D96). No banner or notice (D109). |
| 70 | Both | On the pop-ups row, click "window.open() with no address", then "window.open('')". | Each opens a new row right after, with an empty page. It is a web page, never the launcher: its pill doesn't read "New" and "Launcher", the field doesn't open for typing, and the bar shows no launcher hint (M5 UB-P1). macOS: note the address the field shows for each (WebKit gives the address itself), and anything odd; a crash here is wry failing on an empty address. |
| 71 | Both | On the test index, click "download". | `file.bin` is saved in your Downloads folder, and listed in the bell's Downloads tab (step 90). No notice (D94). macOS: Mako looks in the folder before WebKit writes there, so if macOS hasn't yet been asked about the Downloads folder it may ask now, naming Terminal, which started the browser and lends it its permission, or Mako (note which): click Allow; while it asks, the download's row says "Waiting for macOS's permission to save to Downloads…". Steps 307 to 309 check that question with Mako started as an app. |
| 72 | Both | Open `localhost:8000/mic.html` and click both buttons. | Linux: "refused: NotAllowedError" for each, and no prompt (the engine refuses; prompts are M6). macOS: there is no fake device to test with (D75), so try both with real devices attached; with no handler set, wry may grant them (B21), so the page may say "GRANTED", or macOS may ask for access. Record what happens; step 221 repeats this with access granted. |

### The terminal

| # | On | Do | Expect |
|---|---|---|---|
| 73 | Both | Choose Open Terminal. Run `echo hello`, then `vim` (or `nano`) and quit it, then `top` and quit it. | Output appears. The editor and `top` draw correctly; quitting returns to the prompt. |
| 74 | Both | Resize the window, then run `stty size`. | The size printed matches the terminal. |
| 75 | Both | Run this twice, once in `bash` and once in `zsh` (type `bash` or `zsh` at the prompt to start it; `exit` to leave it). Both have bracketed paste on by default (macOS's own `/bin/bash` is 3.2, which has no bracketed paste: use a newer bash, such as Homebrew's, or with 3.2 expect step 76's result). Copy one line, `echo one`, and paste it into the terminal (right-click › Paste; on macOS ⌘V too). Then copy two lines, `echo one` and `echo two`, and paste them. | No paste is refused, and there is no notice (D36, ruled again 2026-11-20; M5 T23). The one line appears at the prompt and doesn't run until you press Return. The two lines both appear at the prompt, and neither runs until you press Return; then both run, printing `one` and `two`. |
| 76 | Both | Turn bracketed paste off, in a new `bash` (`bind 'set enable-bracketed-paste off'`) and then a new `zsh` (`unset zle_bracketed_paste`), and paste the two lines from step 75 into each. Then `exit` each. | The paste is sent as it is, and its line breaks run its lines: `echo one` runs at once, printing `one`, with no Return, and `echo two` waits at the prompt until you press Return. Nothing is refused, and no notice. |
| 77 | Both | Copy text with a hidden character, a no-break space and an escape character (macOS: `printf 'hi\xe2\x80\x8bthere\xc2\xa0x \x1b[31mred' \| pbcopy`; Linux: the same into `wl-copy` or `xclip -selection clipboard`). In `bash` and in `zsh`, each with bracketed paste on and then off (step 76), type `printf %s '` and paste it, then type `' \| od -c` and press Return. | Not refused, and no notice: the paste reaches the prompt cleaned. The hidden U+200B is gone, the no-break space is a plain space, and the escape character is gone, so `[31mred` shows as plain text, not in red. `od -c` lists only the characters of `hithere x [31mred`, with no `033`, `342 200 213` or `302 240`. The same in all four runs. |
| 78 | Both | Copy a 100,000-character line (macOS: `head -c 75000 /dev/urandom \| base64 \| tr -d '\n' \| pbcopy`; Linux: the same, ending in `wl-copy` or `xclip -selection clipboard` instead of `pbcopy`). In `bash`, type `printf %s '`, paste, type `' \| wc -c` and press Return. Then the same in `zsh` (bracketed paste on, its default). | Each prints 100000, and the browser stays responsive. In zsh the line appears at the prompt within a second or two of the paste (B37: it took minutes before bracketed paste was used); note how long it took to show. |
| 79 | Both | Copy more than 1 MB (`head -c 1100000 /dev/zero \| tr '\0' a`, into `pbcopy` or `wl-copy`) and paste it into the terminal. Then click in the terminal. | Nothing is pasted, and the terminal's own notice, at its bottom right, says "Paste refused: it is larger than 1 MB." The click takes it away. |
| 80 | Both | Run `yes`, wait two seconds, press Ctrl-C. | Output stops at once and the prompt returns. |
| 81 | Both | Run `sleep 300`, and while it runs close the terminal with its close button. In another terminal, run `pgrep -fl "sleep 300"`. | Nothing is found: closing ended what was attached. |
| 82 | Both | In a terminal, run `nohup sleep 300 >/dev/null 2>&1 &`, then close it. In another, run `pgrep -fl "sleep 300"`, then `pkill -f "sleep 300"`. | The detached `sleep` is still running, and `pkill` ends it (D53). |
| 83 | Both | With two rows or more, select a terminal and run `exit` in it. | Its page closes and leaves the navigator, and the neighbouring row is selected (M5 Q27). No notice, and no "shell has exited" line. |
| 84 | Both | In a terminal, run `exec false`. | Its page closes, and the bell counts a notice: "A shell ended with an error", with a ✓, which expands to "The shell ended with an error (exit status 1)." (D141, D229). |
| 85 | Both | With one terminal left and nothing else, run `exit` in it. | The empty view. No new terminal starts by itself; Open Terminal still works. |
| 86 | macOS | Open ten terminals and ten pages, and type in each terminal. | Every terminal still prints and takes keys. The terminal's wait uses `select`, limited to 1,024 file descriptors (B13): one that stops is this failing. |

### Hidden pages keep running

| # | On | Do | Expect |
|---|---|---|---|
| 87 | Both | Open `localhost:8000/ticks.html`, and in a terminal run `for i in $(seq 1 1000); do echo $i; sleep 1; done`. Select another row for a minute, with the pane open. | The ticks pill's title keeps counting while hidden. Back on each row, the count and the terminal's output are about a minute further on (D30). |

### New and the launcher

| # | On | Do | Expect |
|---|---|---|---|
| 88 | Both | Reset the data folder and start the browser, and tick Show Develop menu (as in step 29). Click New on the bar. | A new row at the top of the list, selected (D217), showing the launcher, the start page (D290): a search box, "Search or enter address", then Favorites, with its note "No favorites yet. The star adds the page you're on; drag a lane onto Favorites to add it." It has no cards: no Terminal, New Markdown, Open File… or Table card (step 306 looks closer). It has no address field of its own: the search box is the bar's field. Its pill reads "New", with "Launcher" beneath (M5 Q17). The cursor is already in the bar's address field (macOS: the focus hold is Linux-only, so note whether it is). The shield shows the switch, as everywhere (D118, D154). |
| 89 | Both | Without clicking anything, type `example.com` and press Return. | The page opens in the launcher's row, in its place. No other row is added (D118). |

### Downloads

| # | On | Do | Expect |
|---|---|---|---|
| 90 | Both | Open `localhost:8000/downloads.html`. Click the Downloads button. Click it again. Open it again and press Escape, then press Space. Then close it, in turn, with a click on the page beside it, a click in the address field, and (with the rows pane open) a click in the pane. Then look at the bar with the empty view, a launcher and a terminal selected. macOS: open it over the page once more and click inside it, on its empty part below the list and on its heading; then click the page beside it. Look at it in light and in dark mode. | The list drops from the Downloads button as a small panel about 380 px wide, its right edge under the button's and its top at the bar's bottom, over the page: the bar keeps its height and the page doesn't move (D172). It says "No downloads yet". The second click closes it. Escape closes it and leaves the keyboard on the Downloads button (its focus ring shows), and Space opens it again. Each click outside closes it, and a click on the page reaches the page as well. The Downloads button is in the same place whatever is selected: it never hides (D104). macOS: a click inside the panel leaves it open and doesn't put the keyboard in the page under it (the press is the panel's: T3's review, round 2); the click beside it closes it. The panel is greys in light and dark mode. |
| 91 | Both | Click "file.bin", wait for it to finish, and click it again, without reloading the page in between. Look at the bar's reload button after each. Open the panel. Hover each name. In a terminal, run `ls -l ~/Downloads/file*`. macOS: then run `grep -E '"(engine-load\|navigation\|address)"' ~/mako-log.jsonl \| tail -n 30` and keep the output. | The second click downloads too: the server's log shows two GETs of `/file.bin`. After each download the reload button is back to Reload, not Stop: the page isn't left loading. Both are listed, newest first, each "Finished" with its progress bar full (D104, D172). The files are `file.bin` and a numbered one such as `file (1).bin`, each 100000 bytes and not executable (D94). Hovering a name shows its whole path. By hand a second click downloads every time; if it doesn't, click again without moving, then move off the link and back and click: note which downloads. (Opening the panel doesn't move the page, so the click guard has nothing to stop there, D135.) macOS: also click file.bin twice quickly, so both download at once: wry tells downloads apart only by their address, so the two rows may be mixed up: note what each shows. |
| 92 | Both | Click "A slow 20 MB download" and watch the list. While it runs, press Tab several times, then Shift+Tab. Linux: click its Cancel. | The size counts up, "… of 19.1 MB" (the bar counts in units of 1,048,576 bytes; D101), and the list updates while it does, its progress bar (4 px, grey on a lighter grey) filling with it. Tab and Shift+Tab go round the panel's buttons that can be pressed (Linux: its Cancel alone; macOS: Pause and Cancel) and never leave the panel. Linux: Cancel is the one button, no Pause; Cancel makes it "Cancelled" at once, and the Cancel button stays, greyed (M5 UB-P8). Note what is left in `~/Downloads`: a partial file is left as WebKit leaves it (D113). |
| 93 | macOS | Start the slow download again. Look at its buttons. Click Pause; wait; click Resume; let it run to the end. Start it once more and click Cancel. Start it a third time: Pause, Resume, then Cancel. Run `ls -l ~/Downloads/big*`. | Each download has three buttons, Pause, Resume and Cancel, always there; the ones that don't apply are greyed (running: Resume greyed; paused: Pause greyed; ended: all three greyed; M5 UB-P8, T5). Pause makes it "Paused, … of 19.1 MB". Resume goes on from where it paused, not from zero, and runs to the end: the browser doesn't quit, and the download ends "Finished" with a 20000000-byte file (B64). Cancel makes it "Cancelled" (D101), and so does Cancel after a Resume, with the browser still running. If the browser aborts, keep the crash report from `~/Library/Logs/DiagnosticReports` and note which call is in its stack. |
| 94 | macOS | Start the slow download. Click Pause, then Resume and at once Cancel. Then start it again: Pause, then Resume at once, several times, within a second each. Run `ls -l ~/Downloads/big*` now and then for half a minute. | A Cancel right after a Resume leaves it cancelled: "Cancelled", never turning back to a running download, and the newest `big` file stops growing. A Resume right after a Pause still goes on: note any Resume that does nothing (WebKit then gave the pause's data late, M5 DX-P2). |
| 95 | macOS | Start the slow download, click Pause, then click Resume twice quickly. Let it run to the end, running `ls -l ~/Downloads/big*` now and then. | The second click does nothing: Resume greys once the download runs again, and a Resume while one is under way is ignored. What must never happen is two downloads: one list entry, and only one `big` file growing. It ends "Finished", and the file is whole: 20000000 bytes. |
| 96 | Both | Click "A 100 KB download cut off at 20 KB". macOS: then click its Resume, and run `grep '"download-resumed"' ~/mako-log.jsonl` and `ls -l ~/Downloads/cut*`. | It is never shown "Finished" while cut off (D128). Linux: "Failed". macOS: "Paused, 20 KB of 98 KB"; Resume asks the server for the rest (its log shows "asked for bytes=20000-"; note it if WebKit asked for the whole file again), and it ends "Finished" with a 100000-byte file (B64). Each Resume of this check logged one `download-resumed` line, each with `"wry-name": null` (M5 DX-P1's premise); a line with a name is to note, with whether that row ended Finished. |
| 97 | Both | Click "A download the server cuts off and can't resume". If it shows Resume, click it. | It is listed, and ends "Failed" or, on macOS, "Paused" if WebKit kept something to resume from (note which); a Resume then ends Finished or Failed. The browser keeps running, with no crash (M5 B66). |
| 98 | Both | Click the downloads named `..` and `../../escape.txt`, and the one with a 304-byte name. Run `ls ~/Downloads` and `ls ~ ~/..`. | Every file lands in the Downloads folder, never above it (D123). `..` is saved as `download` on Linux; on macOS WebKit itself suggests `named` for it, a plain name, which is kept as it is (B65); `../../escape.txt` as a plain name inside the folder. The long name is shortened: whole `é` characters, then `…`, then `.txt` (D136). |
| 99 | Both | Start the slow download, then close its page with the pill's close button. Then on `localhost:8000/popup.html` click "The downloads page in a new window", and download `file.bin` there. | The slow download goes on and stays listed after its page has gone: this is the only check that a download outlives its page. The download from the page opened in a new window is listed and saved like any other. |
| 100 | Both | On `downloads.html`, right-click "file.bin" and choose Download Linked File. Right-click the green square in the last line (a link to file.bin around an image): choose Download Linked File, then, again, Download Image. On the test index, right-click "a public plain-HTTP link" and choose Download Linked File. Right-click "probe" and choose Open Link in New Window. macOS: then run `grep '"link-menu-hooked"' ~/mako-log.jsonl \| tail -1`. | The Download items are the browser's, under WebKit's labels and in WebKit's places, judged as a click on the link is (D20; Linux since M5 B61, macOS D160). file.bin downloads, from its link and from the link around the image (not the image); Download Image downloads `pixel.svg`; each is listed and saved in `~/Downloads`, numbered if a file of that name is there, and no new row opens. The plain-HTTP link downloads nothing, and a notice in the notice pane says "Refused: plain HTTP is only allowed on your local network" (D229). Open Link in New Window still opens "Probe" as a new row right after. macOS: the log line says `"added": true`; if a Download item opens a new row instead of downloading, note it. A menu closed without a choice changes nothing. |
| 101 | Both | Quit and restart. Open the list. | "No downloads yet": the list is this run's only (D104, D50). The files stay in the Downloads folder. |
| 102 | Linux | Quit. Run `mkdir -p ~/mako-xdg && echo 'XDG_DOWNLOAD_DIR="$HOME/no-such-folder"' > ~/mako-xdg/user-dirs.dirs`, then start the browser with `XDG_CONFIG_HOME=~/mako-xdg MAKO_DATA_DIR="$MAKO" cargo run`, and download `file.bin`. Quit, and `rm -r ~/mako-xdg`. | The system names a Downloads folder that doesn't exist, so the file goes to `~/Downloads`, made if need be (D112). Nothing is saved in the `code` folder, and `~/no-such-folder` isn't made. |

### Pop-ups and sign-in windows

| # | On | Do | Expect |
|---|---|---|---|
| 103 | Both | Open `localhost:8000/signin.html` and click "Sign in with a pop-up". | "Sign-in window" opens as a new row right after the sign-in row, shown at once, not as a window of its own (D126). It shows the same `who=me-…` cookie the sign-in page shows: it shares its opener's logins (D96). "Link to the opener: kept". |
| 104 | Both | Click "Finish signing in". Then close the sign-in row with its pill's close button. | The sign-in window closes itself and its row goes (D113), and the sign-in row is selected again, its page shown, with no click (M5 Q27: a page that closes itself gives the selection back to its opener's row). The sign-in page says "Result: signed in as who=me-…": the result reached it before the window closed. Closing the sign-in row selects its neighbour. |
| 105 | macOS | Open `localhost:8000/signin.html` again (step 104 closed its row) and click "Sign in with a pop-up". Drag the pop-up's pill onto the sign-in row's right half, so the page is paired with a page it opened, and repeat step 64 on the opener with `fullscreen.html` typed into it. | A page that isn't focused is still refused full screen. |
| 106 | Both | On `localhost:8000/popup.html`, right-click "A link to a new window". Choose Open Link in New Window. Right-click it again and choose Copy Link (on Linux, Copy Link Location), and paste it in the address field. Go back to `popup.html`, right-click the link once more and choose Download Linked File, then at once click the link. | The menu is WebKit's own (Open Link, Open Link in New Window, Download Linked File, Copy Link and so on), with no item added (D142; the Download items do the browser's work, step 100). Open Link in New Window makes a new row right after, shown at once (D126). Copy Link copies the link's address. Download Linked File saves `arrived.html` in `~/Downloads` and lists it; the click after it opens "Arrived" as a new row right after, as with no download before it (M5 DX-P9). |

### Dialogs

The browser draws a page's dialogs itself, on both systems: inside the page's own view, the page dimmed grey under a box in the middle of it, in greys and standard controls only, headed with the asking site's host (D152; on Linux since M5 Q20). Open `localhost:8000/dialogs.html`.

| # | On | Do | Expect |
|---|---|---|---|
| 107 | Both | Click alert. Press Return. Click it again. | A box headed "localhost" (the host only, never the address) says "An alert", with one OK button; the page under it is dimmed grey, and no window of its own opens. Return answers it, and the page is usable again. It shows again the second time: the page wasn't left waiting. |
| 108 | Both | Click confirm and press Return. Again, clicking Cancel; and again, pressing Esc. | The box has Cancel and OK. The page says "confirm: true", then "confirm: false" twice. |
| 109 | Both | Click "an empty confirm" and press Return. Click "a confirm that navigates" and click Cancel; again, clicking OK. Then click Back. | The empty confirm is a box headed "localhost" with no words, only Cancel and OK, laid out as the others (M5 DX-P10); the page says "empty confirm: true". Cancel: the page says "stayed". OK: "Arrived" opens at once, and nothing is left over it. Back shows the dialogs page. |
| 110 | Both | Click prompt. Replace "typed" with "other" and press Return. Again, pressing Esc. Again, pressing Tab a few times and typing. | The box has a text field holding "typed", with the keys in it: "prompt: other", then "prompt: null". Tab keeps the keys in the field, inside the box (macOS: a field that is its own next view; note it if Tab beeps, loops oddly or leaves the box). |
| 111 | Both | Click "This page with an alert at load". | The alert shows though nobody clicked (D114). |
| 112 | Both | Show a prompt. Make the window much wider and taller, then narrower and shorter, then drag another page's pill into the middle of the row, and drag it out again into a gap of its own. | The box stays in the middle of the page each time, its heading, words, field and buttons all in view (OK at the bottom right, Cancel to its left). |
| 113 | Both | With the prompt showing, click on the dimmed page, scroll over it and type. Then click the bar, select another row, and come back. | Nothing reaches the page, and the keys go to the box. Back on the row, the prompt is still there, and the keys are in its field again. |
| 114 | Both | Answer the prompt. Click "alert from the frame", in the frame below the links. | macOS: the box is headed "127.0.0.1", the frame's host. Linux: it is headed "localhost", the page's host: WebKitGTK doesn't say which frame asked (a known limit). |
| 115 | Both | Click "alert in 5 seconds", and at once select another row and use its page: click it, press Tab and type. Then select the dialogs row again. | Nothing shows over the other page, and it stays usable; no key reaches the hidden alert. Back on the dialogs row, its alert is there, over its own page, and takes the keys. Linux: the hidden row's box can't take the keyboard (M5 Q35). macOS: the same is expected but not built; note if Tab or typing reaches the hidden box. |
| 116 | Both | Pair `dialogs.html` with another page. Show a prompt in the dialogs page, then click into the other page and use it. Back in the dialogs page, answer the prompt. | The other page works while the prompt shows. A dialog in the other page of a pair doesn't take the keyboard until you click its page. |
| 117 | Both | Click "A page that alerts for ever". Click OK a few times. Meanwhile use the bar, the pane and other rows. Click Reload a few times. Then close that row. macOS: watch Activity Monitor meanwhile. | Each OK brings "Alert 2", "Alert 3", and so on, and everything else works meanwhile. Reload ends the alert showing, and the next one shows: the reload waits behind it, and each Reload ends one more (a known limit, M5 Q21). While an alert waits, the browser and WebKit's processes are idle, near 0 % CPU; a spinning one is a fault. Closing the row ends the alerts; nothing crashes. |
| 118 | Both | Go back and click "A page behind a sign-in box". Type a name in the box, press Tab, type a password. Give the name `me` and press Return. | A box headed "localhost" says "Test pages" (the server's realm), with a name field, with the keys in it, and a password field below it, which shows dots; Tab moves between them. "Signed in as me". |
| 119 | Both | Reload. Close the row, and open `localhost:8000/auth` in a new row. Click the shield (trusted), sign in when asked; click it again (secure), and again (trusted); reload. | No box after the reload, nor in the new row: a password is kept for that server and realm until the browser quits, in every view (M5 T18). Trusted asks once: trusted and secure-mode views keep their passwords apart (M5 Q24, D154); after that, no box either way. |
| 120 | Both | Signed in at `localhost:8000/auth`, open `127.0.0.1:8000/auth`. Then, in another terminal in `~/mako-test`, start a second server with `python3 serve.py 8001`, and open `localhost:8001/auth`. Stop the second server afterwards (Ctrl-C). | A box each time: a kept password goes to no other host or port. The second server's first request for `/auth` has no "sign-in sent" line before it in its terminal. |
| 121 | Both | Open `localhost:8000/auth-strict`; give the name `me` and the password `wrong`. Then give `right`. Reload. Then open `localhost:8000/auth-strict-change` in another row, and reload `/auth-strict` in its row; give `changed`. | With `wrong` the box comes back at once: the refused password is forgotten, with no loop, and the server's log shows one request carrying `me:wrong`. macOS: the name field holds `me`, from the credential WebKit proposes. Linux: the name field is empty, since WebKitGTK proposes none. `right`: "Signed in as me"; Reload: no box. After the change the box shows again (its name field as with `wrong`); `changed` signs in. The log shows exactly one request carrying `me:right` after the change. If `/auth` was signed in earlier in the same view, the first request to `/auth-strict` carries that password (`me:` and the password typed in step 118) before any box: WebKit's own sending within one view, to the signed-in page's folder and below, whatever the realm (F5, ruled B). |
| 122 | Both | Quit and start the browser. Open `localhost:8000/auth` and click Cancel; flip the shield (trusted) and click Cancel again. macOS: also run `grep -r "wrong" ~/Library/Containers ~/Library/Preferences 2>/dev/null \| grep -i mako`, and look in Keychain Access for `localhost`. | A box each time: nothing is kept across a quit. Cancel shows the server's "Not signed in" page; if nothing changes or the page stays blank, the cancelled answer is wrong: note what shows. macOS: the `grep` finds nothing, and Keychain Access has no password of the browser's. |
| 123 | Both | Quit and start the browser, and open `localhost:8000/auth-image`. Sign in. Reload. | One sign-in box (two, one after the other, is a known limit when two requests ask at once: note it). The page says "Signed in as" and shows the green square, with no box for the image. Reload: no box at all. The server's log shows a 401 only for the first `/auth-image` (and `/auth-pixel.svg` if two boxes showed). |
| 124 | Both | Open `localhost:8000/logger.html`, move the pointer over it, and note its three counts. Click "Ask for a sign-in". Type a name and a password, pressing and releasing Shift too, Tab between the fields, and move the pointer and scroll over the dimmed page, and hover the dimmed link; then press Esc. Then show its confirm and press Return; again, holding Esc for a second. | While the box shows, no count moves: keydown, keyup and mousemove stay as they were, and the pointer is the arrow over the dimmed link, not a hand. macOS: after the box goes, keyup hasn't moved for the Esc or the Return that closed it, and holding Esc added no keydowns (M5 B57). Linux: note whether keyup moved by one for the key that closed the box (its release can land on the page once the box has gone; it carries nothing typed). Moving the pointer then counts mousemove again, and the link shows the hand (B58). Typing in the page counts as usual. |
| 125 | macOS | On the logger page, show the confirm, hold Esc, and while holding it switch apps (⌘Tab), release Esc there, and come back. Then press and release Esc in the page. Then show the confirm and Tab until OK or Cancel has the keyboard ring, if Tab reaches them, and press Space. | The page gets no Esc from the switch; the next press and release count keydown +1 and keyup +1 (B57). Space answers the confirm, and keyup doesn't move for Space's release. Note whether Tab reached the buttons at all (B59: it isn't expected to). |
| 126 | Both | Quit and start the browser, so no password is kept. Open `localhost:8000/dialogs.html` and click "A page behind a sign-in box". While the box shows, type `localhost:8000/arrived.html` and press Return. Do it again, clicking Stop instead. Then open `localhost:8000/` first, then `dialogs.html`, click the link, and click Back instead. | Each time the box goes: "Arrived" opens; with Stop `dialogs.html` stays; with Back the index shows. Nothing crashes, and no "Not signed in" page shows. |
| 127 | Both | On `dialogs.html`, show an alert and click Reload. Show it again and type `localhost:8000/arrived.html`. Click Back; show the alert again and click Forward; click Back. Then Reload under a confirm, and under a prompt. Then on `logger.html` click "Ask for a sign-in" and, while its box shows, click Reload. | Each time the dialog goes and the page changes at once, without waiting for OK (D159; M5 T17): a navigation you start ends the page's dialogs, answered as cancelled. The confirm and the prompt were answered `false` and `null`. Afterwards the keys are in the page (typing in the bar after a typed address still goes to the bar). |
| 128 | Both | Open `localhost:8000/dialogs.html` and click "A page still loading, with an alert". While the alert shows (within 10 seconds), click Stop. | The alert stays, over the same page, and OK answers it afterwards: Stop leaves the page, so its dialog stays. macOS: if the bar shows Stop until you press OK, note it (the failed load came only after the dialog, and this case wasn't reached). |
| 129 | Both | Pair `dialogs.html` with another page; show an alert in the dialogs page; focus the other page and Reload it. Also have an alert in a hidden row and reload the shown row. | Only the focused page's dialogs end: the alert in the other half and the hidden row's stay. |
| 130 | Both | Click "a 10,000-character alert". Then "a prompt with a 5,000-character default", and click OK without editing. Then "an emoji at the cut", then "a broken character". Then click "A sign-in box with a long realm" and Cancel it. | Each shows at once. The alert's words end with `000000199 …`: 2,000 characters, then "…" (M5 Q34, Q38, as Chromium bounds them). The prompt's field holds y's ending in "…", and the page says "prompt: 2001 characters, ending yyy…". The emoji alert ends `x😀…`, the emoji whole. The broken character shows as a replacement character (�) or nothing, and nothing crashes. The sign-in box's realm ends `000000199 …`. |
| 131 | Both | Open `localhost:8000/drop.html` and click its alert button. From the file manager, drag `pixel.svg` over the dimmed Drop zone and over the alert's box, and let go; then answer the alert. macOS: watch the cursor, and run `grep -E '"(drag-on-dialog-shield\|drop-under-dialog)"' ~/mako-log.jsonl \| tail -3`. | Nothing happens: no "+" on the cursor, the file slides back, the page stays `drop.html`, "Got: nothing" is unchanged, and no file opens, also after OK (D97). macOS: the log has `drag-on-dialog-shield`; `drop-under-dialog` instead means the drag got past the shield: note which. |
| 132 | macOS | Open "A page still loading, with an alert" in a new row, and at once start dragging `pixel.svg` over the page, holding the button down until the alert shows; move a little and let go. Answer the alert, then drag `pixel.svg` onto `drop.html`'s Drop zone. | The first drop is refused and nothing opens. The second reaches the zone ("files: pixel.svg"): WebKit wasn't left in the old drag. |
| 133 | macOS | On `drop.html`, show the alert. Click OK and Cancel areas, scroll and type in the box; resize the window while it shows; then end it with Reload. Then drag `pixel.svg` onto the Drop zone, and hover links. | The box works and stays centred while resizing. After the Reload the drop reaches the zone, and links show the hand on hover. |
| 134 | macOS | With a Force Touch trackpad: with an alert showing on `dialogs.html`, force click a link and a word on the dimmed page, and tap with three fingers if Look Up is set to that. | No Look Up and no preview of the page or the link appears, and the alert stays. |
| 135 | Both | Show a prompt, then close its row. Show another, then flip the shield (D154), which ends every web page. Then drop a link on the spot where the box was. | Each time nothing crashes (WebKit raises an exception if a dialog's answer is never given), and the drop goes where it would with no dialog. |
| 136 | Both | Open `https://example.com/`. Open `https://self-signed.badssl.com/` and `https://expired.badssl.com/`; and `https://client.badssl.com/`, which asks for a client certificate. | example.com loads, with no box. The two bad certificates are refused by WebKit itself, with no sign-in box; the client certificate request shows no sign-in box. Note what each shows. |
| 137 | macOS | If an NTLM server is at hand (an IIS test page, or a proxy that does NTLM), open it; and a Negotiate one. | NTLM: a box headed by its host, and signing in works. Negotiate: no box (the system's Kerberos); if the server also offers NTLM or Basic, the box for that (B60). With no such server, write "unchecked". |
| 138 | Both | With an alert showing, close the window. In another run, with an alert showing, send the browser `kill -TERM` from a terminal and then run `echo $?` in the terminal that started it. | Each time it quits at once, as with no dialog, and the `kill -TERM` run exits with status 0. |

### Drops

| # | On | Do | Expect |
|---|---|---|---|
| 139 | Both | Click New. From the file manager, drag `pixel.svg` over the start page, then off it, then back over it, and drop it there. macOS: watch the cursor before letting go. | While the drag is over the start page the whole page is outlined in grey on the hover grey, and the outline goes when the drag leaves. The green square opens in the launcher's row (D97, D118, D290: the start page still takes drops though it has no drop card). macOS: the cursor shows the copy badge; a badge with nothing opening means our drop target wasn't found (`drop-via-wry` in the log). |
| 140 | Both | Click New. Select `pixel.svg`, `arrived.html` and `test.pdf` in the file manager and drag all three onto the launcher together. | The first opens in the launcher's row; each of the others in a new row of its own after it (D143). Their order is the order the file manager hands them over, which depends on how you selected them: note it. |
| 141 | Both | Click New, and drag the text `example.com` from the text editor onto it. Click New, and drag `hello world` onto it. | `example.com` opens in the launcher's row, as if typed (D143; on macOS too, M5 Q14, Q25). `hello world` opens nothing: the launcher stays, and a notice in the notice pane says "Not an address. Type a web address, such as example.com" (D229). |
| 142 | Both | Click New, and drag the `mako-test` folder onto the launcher. macOS: click New again and drag the `mako-test` folder and `pixel.svg` together (the folder first); then click New and drag an app from Applications onto it. macOS: after the folder alone and after the app, run `grep -E '"navigation"\|"engine-load"' ~/mako-log.jsonl \| tail -3`. | Linux: the folder opens, as WebKit shows a folder (D143). macOS, where WebKit shows no folder: the launcher stays, and a notice in the notice pane says "This can't be opened here" (M5 Q26, D229); with `pixel.svg` beside it, the square opens in the launcher's row and the notice says the same of the folder; the app (a package, a folder on disk) is refused the same way. Each `grep` ends with a `navigation` line with the folder's (or the app's) `file:` address and `"decision": "Refuse(Folder)"`, and no `engine-load` line after it (as in step 28: such a line would mean WebKit was asked to load it). |
| 143 | Both | Open `localhost:8000/drop.html`. Click New, and drag the launcher's pill onto the right half of the drop page's row. Drag "a web link" from the drop page onto the launcher. Close the example.com page, click New, drag the new launcher's pill onto the right half again, and drag "a data link" onto it. Click Back. Do the same with "a file link" and "a blob link". | The web link opens example.com in the launcher's half. The data and blob links are refused (D147): the error page "This link was refused", with the link's address and "Refused: a page's link can't open a file, data or blob address here", in the launcher's place; Back shows the launcher again. The file link doesn't drag at all: WebKit starts no drag of a `file:` link from a web page, on either system, so nothing is dropped and the launcher stays. |
| 144 | Both | On `drop.html` (alone in its row), drag "a web link" onto the address field. Go back, and drag "a data link", "a file link" and "a blob link" onto the field, clicking Back after each. macOS: then run `grep -E '"(drag-on-drop-target\|drop-via-wry\|navigation)"' ~/mako-log.jsonl \| tail -12`. | The web link opens example.com in the row. Each data and blob link gets the error page "This link was refused" in the page's place, the field holding the link's address (D147). The file link doesn't drag (WebKit starts no drag of a `file:` link from a web page), so the page stays. macOS: each drop logged `drag-on-drop-target` and the refused ones a `navigation` with `Refuse(FromPage)`; no `drop-via-wry` (a page's `file:` link must never open, M5 Q10). |
| 145 | Both | On `drop.html`, drag `pixel.svg` from the file manager onto the Drop zone. Then drag selected text from the text editor onto it. | The page stays `drop.html` both times. The file: macOS, "files: pixel.svg" (D97); Linux, "no files", since WebKitGTK never gives a page a dropped file (D143). The text: "text: …" with what you dragged, on both. |
| 146 | Both | Drag `pixel.svg`, then the text `example.com`, onto `drop.html` below the zone ("No drop zone here"). Then click its "a web link". | Neither drop does anything: the page stays `drop.html` and opens neither the file nor the address (D97, D144). The click on the link still opens it. macOS: only a dropped file's address is marked, so a dropped `example.com` may navigate the page, as WebKit does by itself: note it. |
| 147 | Both | Open `localhost:8000/arrived.html` (a page that takes no drops) and drag `pixel.svg` onto it. Then the same with a name with a space and one with an accent (`cp pixel.svg "pi xel.svg"; cp pixel.svg pixél.svg` in `~/mako-test`). macOS: then run `grep -E '"page-drop-marked"\|"navigation"' ~/mako-log.jsonl \| tail -5`. | Nothing happens; the page stays (D97, D144). macOS: in M5's first Mac run the page opened the file. The log should show one `page-drop-marked` with the file's address, then a `navigation` to the same address with `Refuse(Dropped)`. If the file opens, compare the two addresses character by character, or note that no `navigation` line came. |
| 148 | Both | Pair `drop.html` with `example.com` and click `example.com`, so the drop page is the unfocused half. Drag text from the text editor onto its Drop zone. | The text reaches the zone: "text: …" (D148). Nothing is dimmed (D176); the outline is on `example.com`. |
| 149 | Both | Type `http://example.com` over a page, so the error page shows. Drag a link from another app onto the error page itself (below the bar). Then drag the same link onto the bar. | The drop on the error page does nothing. The drop on the bar opens the link in the row and replaces the error page (M5 Q39). |
| 150 | macOS | Pair two pages; on the right one type `http://example.com`. Click the error page, press Tab several times and type. Then put the left page in full screen (`fullscreen.html`), select another row, and leave full screen. | The error page sits in its half only, and a click on it focuses that half. Nothing of the page under it shows through or above it, also while it loads; note whether Tab reaches the page under it and types into it (B31). Leaving full screen with an error page up shows nothing odd. |
| 151 | macOS | Over a page, double-click the address field and drag part of the address within it. Click each bar button; click into the field and select text by dragging; right-click the field; open the downloads list and scroll it with the wheel and with the trackpad. Resize the window, open and close the list, and drop `example.com` from TextEdit on the field. Then click New, drop `example.com` on the launcher, and drop it again on the page now in that place. | Dragging within the field does nothing. Every click, selection and scroll works, and the field's menu is WebKit's, with Cut, Copy and Paste: our drop target over the bar lets them through (M5 Q14). After the resize the drop is still taken. On the launcher `example.com` opens; on the page that replaced it nothing opens: the target went with its launcher, and the page takes no drop (D97). |
| 152 | macOS | Show a dialog on a page, close its row; flip the shield; then drop a link on the launcher and the bar where the dialog was. | Each drop goes where it would with no dialog. |

### The clipboard, dragging out and uploads

| # | On | Do | Expect |
|---|---|---|---|
| 153 | Both | Open `localhost:8000/copy.html`. Click "Copy on click", then paste into the page's text field and into the text editor. | At load the page says "refused (load): NotAllowedError": it tried to copy before you did anything. After the click, "copied click-2", and both pastes give `click-2` (D95). |
| 154 | Both | Click the page outside its text field and press C. Paste again. | "copied key-3", and the paste gives `key-3`: a key press is the user's action too, as WebKit has it (D122). |
| 155 | Both | Click "Copy in 10 seconds" and wait. Paste. | "refused (late): NotAllowedError", and the paste still gives `key-3`: a copy long after your action is refused (D122). |
| 156 | Both | On a public page, such as `en.wikipedia.org/wiki/Web_browser`, select some text and drag it into the text editor. Drag a link into the text editor. Drag an image onto the desktop or the file manager. | Each arrives as WebKit offers it: the text, the link's address, the image as a file (D99). The page stays as it was. Note what arrives for each. |
| 157 | Both | Open `localhost:8000/upload.html` and click the file button. Choose `file.bin` and `pixel.svg`. Then open the picker again and cancel it. | The system's own file picker opens. The page lists exactly the two files you chose, `file.bin (100000 bytes)` and `pixel.svg`, and nothing else (D100). Cancelling changes nothing. |

### The Mac's menus

macOS has a menu bar (D180): the app menu, AppKit's Edit items, so ⌘C, ⌘V and ⌘Q work (M5 T10, B40), and the browser's commands. Linux has no menu bar (its ☰ menu is on the bar); WebKitGTK takes Ctrl+C, Ctrl+V and the rest itself.

| # | On | Do | Expect |
|---|---|---|---|
| 158 | macOS | With a web page shown, look at the menu bar, and open each menu. Choose About Mako. | The app's name, then File, Edit, View, History, Develop, Window and Help (Develop while Show Develop menu is on, as since step 88; its items are step 294's). The app menu holds "About Mako", a separator, "Settings… ⌘,", then the Mac's own (Services, Hide Mako, Hide Others, Show All) and "Quit Mako ⌘Q". File: New Lane ⌘T, New Document, Reopen Closed Lane ⇧⌘T, Open File… ⌘O, Open Address ⌘L, Close Lane ⌘W, Save As… ⌘S, Print… ⌘P (D290). Edit: Undo ⌘Z, Redo ⇧⌘Z, Cut ⌘X, Copy ⌘C, Paste ⌘V, Paste and Match Style and Select All ⌘A, never greyed (macOS may add Start Dictation and Emoji & Symbols: AppKit's own), then Find… ⌘F, Find Next ⌘G, Find Previous ⇧⌘G and Use Selection for Find ⌘E. View: Show Rows ⇧⌘L, Show Downloads ⌥⌘L, Reload Page ⌘R, Stop ⌘., Zoom In ⌘=, Zoom Out ⌘-, Actual Size ⌘0. History: Back ⌘[, Forward ⌘], Home ⇧⌘H, Clear Browsing Data…. Window: Minimize, Zoom, then Next Row ⌃⇥ and Previous Row ⌃⇧⇥. Help: Keyboard Shortcuts. Items that don't apply are greyed (step 207). About shows the standard panel with the name "Mako" and version 0.1.0, and the generic app icon. |
| 159 | macOS | On a web page with a search field (Wikipedia's), type in the field and use ⌘A, ⌘C (paste into TextEdit), ⌘X, ⌘V (text copied from TextEdit), ⌘Z and ⇧⌘Z; then the same from the Edit menu with the mouse. Select plain text on the page and ⌘C it. Then on `localhost:8000/copy.html`, select some of its text and ⌘C it, then ⌘V into its field; then the same with right-click › Copy and right-click › Paste. | Each does what it does in any Mac app: select all, copy, cut, paste, undo the typing or paste, redo it. The page's own text copies. On `copy.html`, ⌘V into its field pastes, and each ⌘C and ⌘V adds one to the page's "copy events" or "paste events", as right-click Copy and Paste do (M5 T10); the page can't read the clipboard without your paste (D95). |
| 160 | macOS | In the address field: ⌘A, ⌘C, ⌘X, ⌘V, ⌘Z, ⇧⌘Z; then ⌘V an address and press Return. | As in a text field; Return goes to the pasted address. |
| 161 | macOS | In a terminal: select text with the mouse and ⌘C it; ⌘V a line (step 75's) and `printf 'echo hi\xe2\x80\x8b' \| pbcopy` then ⌘V; try ⌘A and ⌘Z. | ⌘C copies the selection. ⌘V pastes as right-click › Paste does (D11, D36): the line waits at the prompt, and the second shows `echo hi` with no notice. Note what ⌘A and ⌘Z do (xterm.js decides). |
| 162 | macOS | In a prompt's field and in a sign-in box's fields: ⌘A, ⌘C, ⌘X, ⌘V, ⌘Z. | They work in the field. In the password field ⌘C and ⌘X do nothing (AppKit's own secure field). |
| 163 | macOS | With the launcher and then the pane under the keyboard, press ⌘C and ⌘V; with a page in full screen (`fullscreen.html`), select its text and ⌘C, then ⌘V into its field. | No beep loop, no crash; in full screen ⌘C and ⌘V still reach the page. |
| 164 | macOS | Open a terminal row and run `echo $$` (its shell's process id). Open `localhost:8000/hop.html` and move the pointer off it and back (its address changes), then press ⌘Q at once. Run `ps -p <that id>` and `grep -E '"(navigator-saved\|quit)"' ~/mako-log.jsonl`. Start again and look at the hop row's address. Then quit from the app menu. | The browser quits at once, with no crash report. The hop row has the `?left=…` address: the navigator was saved at ⌘Q (D58; M5 Q22). `ps` finds no such process: the shell ended. The log has `navigator-saved` and no `quit` (that is for a signal). Quit from the menu does the same. |
| 165 | macOS | Reset the data folder and start the browser. In a terminal, run `ps -ef \| grep -v grep \| grep compile-block-lists` every few seconds, and press ⌘Q as soon as it shows the compile helper (within the first minute). Then run `ps -ef \| grep -v grep \| grep compile-block-lists` and `ls "$MAKO/block-lists"`. | No `--compile-block-lists` process is left, and `block-lists` holds no downloaded `easylist.txt` or `easyprivacy.txt` left over from the round. |
| 166 | macOS | Compare a ⌘Q, a window close and a `kill -TERM`, each after a page changed its address: start the browser for each, look at `grep -c '"navigator-saved"' ~/mako-log.jsonl` and `grep '"quit"' ~/mako-log.jsonl` after it. | Each saves once (one `navigator-saved` at most for the exit); only the signal logs `quit`. Closing the window still saves and quits as before. |

### Greys

The browser adds no colour of its own: what it draws is grey, and what it uses keeps its own colour (the Human, 2026-11-20). WebKit's own text selection and focus rings in our pages, and AppKit's own push buttons, are the engine's and the system's.

| # | On | Do | Expect |
|---|---|---|---|
| 167 | Both | Click the address field; press Tab to each bar button. Open the pane, the downloads list and the notice pane. Show the launcher and the error page. Look in light and dark mode. | The field's focus frame and glow are a mid grey, and a Tabbed bar button has a grey ring, not the accent colour. The pane, its pills and running dot, the list, the notice pane and the bell, the launcher and the error page are greys only (M5 T4 P2, T20 B56). |
| 168 | Both | Show a prompt and a sign-in box. Select text in the name field, then click into the password field and type; Tab between them. Press and hold OK and Cancel. Look in light and dark mode. macOS: take a screenshot of each button, unpressed and pressed, light and dark. | The box, its frame and the field that has the keyboard are grey; the field's selection is grey and its caret the text's colour, in both fields, also after Tab (M5 DX-P12). Linux: the buttons are grey too. macOS: OK and Cancel are AppKit's own push buttons, with no colour of ours: whatever AppKit draws on them, the accent included, is AppKit's (note how they look). |

### The shield and trust

| # | On | Do | Expect |
|---|---|---|---|
| 169 | Both | macOS: tick Show Develop menu again (step 165 reset the data folder). Open `example.com`. Look at the shield and hover it. Then look at it, without clicking, with the empty view, a launcher, a terminal (Open Terminal), `file:///etc/hosts` and `data:text/html,hi` focused. Then, with the terminal focused, click the shield twice. | Everywhere the shield is right of the address field, outside it, before ☰ (macOS: the gear), filled, with no colour, and says "Blocking: click to trust the web"; it is never greyed out (D171, D154). Each click flips the one switch, wherever the focus is: the first empties the shield ("Trusted: click to block again") and the second fills it again; the terminal is left as it was. |
| 170 | Both | On example.com, click the shield. Run `ls "$MAKO"`. Click it again. | The page loads again at once, and the shield becomes an empty outline, "Trusted: click to block again". The data folder holds no `trust.toml`: the switch is kept in `navigator.toml` (D227). The second click fills it again, and the page loads again. |
| 171 | Both | Pair example.com with `en.wikipedia.org`. Open a third row with `example.org` and a terminal row, and type `echo kept` in the terminal. Select the pair, and click the shield. Then select the `example.org` row, then the terminal. | Both pages of the pair load again at once. The `example.org` page loads only when its row is selected: rows off screen wait unloaded. The terminal still shows `echo kept`: our own views are left as they are (D154). |
| 172 | Both | On the `example.org` row, type `http://example.com`, so the error page shows. Click the shield twice. Select another row and come back. | The error page stays over the page, which is loaded again under it, and it is still there after the row change: an error page is per page, until Back or another address (D141). |
| 173 | Both | Open `localhost:8000/hop.html`. Move the pointer from the page straight onto the shield and click at once. | The click flips the switch at once: there is no fade and no hold, since the shield changes only when you click it (D154). |
| 174 | Both | Trust with the shield. Quit and restart, and select a row. Then click the shield again. | The shield is empty (trusted): with At launch as it was at quit, the default, the switch is kept over a restart (D227). The click fills it again, for the steps that follow. |
| 175 | Both | Start a download that takes a while (step 92's), and click the shield while it runs. | The page loads again, and the download goes on to the end, listed as usual (D154). |

### Blocking

| # | On | Do | Expect |
|---|---|---|---|
| 176 | Both | Reset the data folder and start the browser (macOS: from Terminal, so you see what it prints), and tick Show Develop menu (as in step 29). Open `localhost:8000/ads.html` at once. Wait until `ls "$MAKO/block-lists"` shows `installed.toml` (about a minute; note how long on a Mac: it is the Mac's compile time). Run `cat "$MAKO/block-lists/installed.toml"`. Reload the page. | Before the lists are ready, the page may say "loaded" for all three: pages load unblocked until the first lists are downloaded and compiled (D103). `installed.toml` names `set = 1` and two counts, `blocking = …` and `hiding = …` (110,337 and 24,591 with the lists of 20 Nov 2026): the lists are two rule lists, one for blocking and one for hiding (M5 T21). Reloaded, the ad and the tracker say "BLOCKED", and the script on no list "loaded" (D102): a set of lists coming into force is swapped into every living secure-mode page (D154). If the script on no list fails too, the network is down and the step can't be judged. If blocking never starts, note what the terminal printed. |
| 177 | Both | Click the shield (trusted). Then click it again (secure). | Trusted, the page loads again and all three say "loaded": nothing is blocked while trusted (D154). Secure again, it loads again and the ad and the tracker are blocked. |
| 178 | Both | Trusted, type `127.0.0.1:8000/ads.html` in the same row, and click its "on localhost" link. Then type the `file:` address of `probe.html` (step 54). | Both say "loaded" for all three: trust is one switch for the whole web, not by site (D154). The probe page is refused as in step 54 (both images "refused", the fetch "failed", no `from=probe` in the server's log): the local-network rules stay while trusted (M5 T21). |
| 179 | Both | Quit and restart. Open `localhost:8000/ads.html` and `127.0.0.1:8000/ads.html` in two rows, without waiting. | At once, with no wait for a download, both blocked: the rules are kept across a relaunch, both lists loaded before the first page, and the browser starts secure, as it was at quit (D103, D227). |

### Waking from sleep

All the sleep steps are here. They need a real sleep: macOS, Apple menu › Sleep, and, on a laptop, also closing and opening the lid; Linux, `systemctl suspend`. Wake the computer as you usually do. The commands the steps name:

Command A, which makes the lists expire two minutes from now:

```sh
f="$(ls "$MAKO"/block-lists/lists-*/checks.toml)"
e=$(grep -m1 '^expires' "$f" | tr -dc 0-9)
sed -i.bak "s/^checked = .*/checked = $(( $(date +%s) - e + 120 )).0/" "$f"
grep checked "$f"
```

Command B, which shows the time now and when the lists were last checked:

```sh
date +%s; grep checked "$MAKO"/block-lists/lists-*/checks.toml
```

Command C, from the `code` folder, a build with test hooks that logs its triggers, to a log of its own:

```sh
rm -f ~/mako-wake.jsonl; MAKO_TEST_LIFECYCLE=first,second MAKO_TEST_LOG="$HOME/mako-wake.jsonl" MAKO_DATA_DIR="$MAKO" cargo run --features test-hooks
```

Command D, which shows what it logged:

```sh
grep -E '"(wake-source|lifecycle|blocklist-installed|blocklist-update)"' ~/mako-wake.jsonl
```

| # | On | Do | Expect |
|---|---|---|---|
| 180 | Both | After step 179, quit. Run command A. Start the browser and select no row, so no page loads. After two minutes, put the computer to sleep for a minute, and wake it. Run command B. Then open `127.0.0.1:8000/ads.html`. | The `checked` times are those you set until the wake, and then within a few seconds of the wake: the lists, expired, were checked on waking, with no timer and no page load (D103, D108, D150). The page is still blocked: the lists were never off (D120). |
| 181 | Both | Quit. In a terminal where `MAKO` is set, start the browser with command C. Leave it a minute. Put the computer to sleep and wake it, twice. Run command D. Quit. | `wake-source` once (`nsworkspace` on macOS, `logind` on Linux). At launch, `lifecycle` once for `first` and once for `second`, and `blocklist-update` once, each with trigger `launch`, and `blocklist-installed` before it (the kept set loaded first). Then for each wake the same three, once each, with trigger `wake`, and nothing between wakes (D108, D115). The terminal printed no "the kept block lists couldn't be loaded" (M5 T19: lists re-checked at launch only when due); if it did, note it. |

### Blocking with lists of your own

These steps use the lists in `~/mako-test/lists`, which name the test pages, instead of EasyList and EasyPrivacy, in a data folder of their own, so that each kind of rule can be seen at work. Command E starts the build with test hooks, fetching the lists from the test server:

```sh
rm -f ~/mako-log.jsonl; MAKO_TEST_LIST_BASE=http://localhost:8000/lists/ MAKO_TEST_LOG="$HOME/mako-log.jsonl" MAKO_DATA_DIR="$MAKO-own" cargo run --features test-hooks
```

Command F counts the listed requests that reached the server after the last page was ended:

```sh
t=$(grep '"entry-stopped"' ~/mako-log.jsonl | tail -n 1 | grep -o '"t":[0-9.]*' | cut -d: -f2)
grep -o 'ub-tracker.json?at=[0-9]*' ~/mako-serve.log | cut -d= -f2 | awk -v t="$t" '$1 / 1000 > t' | wc -l
```

Command V (macOS) counts the page views built and not yet freed, from the test log's `view-built` and `view-freed` lines, in order, so a freed view's address used again by a later one is counted right:

```sh
awk '/"view-built"/ || /"view-freed"/ { match($0, /"view":[0-9]+/); v = substr($0, RSTART + 7, RLENGTH - 7) } /"view-built"/ { live[v] = 1 } /"view-freed"/ { delete live[v] } END { n = 0; for (v in live) n++; print n " not freed" }' ~/mako-log.jsonl
```

| # | On | Do | Expect |
|---|---|---|---|
| 182 | Both | Quit. Run `rm -rf "${MAKO:?}-own"`, then start the browser with command E. Wait until `ls "$MAKO-own/block-lists"` shows `installed.toml` (seconds), and run `cat "$MAKO-own/block-lists/installed.toml"`. | The server's log shows `GET /lists/easylist.txt` and `/lists/easyprivacy.txt`. `installed.toml` names a set with both counts, `blocking` and `hiding`. macOS: if it never appears, note what the terminal printed (macOS may refuse a plain-HTTP download), and skip to step 193. |
| 183 | Both | Open `localhost:8000/lists.html`. | The listed image and the listed tracker script say "BLOCKED". The `$redirect` script says "BLOCKED": a redirect filter that isn't `$important` blocks as a plain filter (M5 T21, the Human 2026-11-20). The `$important,redirect` script says "loaded": such a filter is skipped. The image at a `$document` address says "loaded": a page block blocks only the page (D156). The script listed only later says "loaded". Hidden: generic "shown", this site's "HIDDEN": on localhost `$generichide` turns the generic hiding off, and the site's own hiding still applies, and the blocks still block (M5 T21: hiding is a list of its own). |
| 184 | Both | Click "on 127.0.0.1". Then, on localhost again, reload, wait for the page to settle, and click "Look again". | On 127.0.0.1 the same loads, but generic "HIDDEN" and this site's "shown". Back on localhost, after its script in the head and its images: generic still "shown", this site's "HIDDEN" (the exception holds through the page's loads). |
| 185 | Both | Click "its copy at an excepted address". | Every line says "loaded", and both boxes "shown": a page exception (`$document`) undoes the page's own requests' blocks and its hiding. The server's log shows `GET /ub-ad.svg` and `GET /ub-tracker.js` for it. |
| 186 | Both | Back on `localhost:8000/lists.html`, click "window.open to a $popup address", then "window.open to a $document,popup address". Then click "a link to the $popup address, in a new window". | The two buttons open no row, and the server's log has no request for `ub-popup.html` or `ub-docpop.html` (M5 Q6). The link opens "Arrived" as a new row: WebKit's pop-up type doesn't cover a link that opens a new window. |
| 187 | Both | Type `localhost:8000/ub-page-blocked.html`. Then type `localhost:8000/ub-docpop.html`. Then type `localhost:8000/ub-popup.html`. | The first two don't load: the engine shows its own error or a blank page, and the server's log has no request for either (D156: a `$document` filter blocks the page). `ub-popup.html` loads ("Arrived"): a `$popup` filter is for pop-ups, not pages (M5 Q6). |
| 188 | Both | Quit. Add a filter to your EasyList: `echo '/ub-later.' >> ~/mako-test/lists/easylist.txt` (running the setup again takes it out). Make the lists expire two minutes from now: `export MAKO="$HOME/mako-check-data-own"`, run command A, then `export MAKO="$HOME/mako-check-data"` again. Start the browser with command E and open `localhost:8000/lists.html`. After two minutes, reload it; wait a few seconds; reload it again. Run `grep '^set' "$MAKO-own/block-lists/installed.toml"` and `ls "$MAKO-own/block-lists" \| grep ContentRuleList`. | At first the later script says "loaded". The reload after two minutes checks the lists that are due (D150): the server's log shows `GET /lists/easylist.txt` answered 200 (and EasyPrivacy's 304, unchanged). Once the new set is in force, the next reload says "BLOCKED" for it, and every other line as in step 183: the living page took the new set, with no gap (D154). `set` is one more than before, N say, and the rule store holds only the new set's two lists, `ContentRuleList-block-lists-N-blocking` and `ContentRuleList-block-lists-N-hiding`: the old set's were removed after the swap (M5 T21). |
| 189 | Both | Click the shield (trusted) on `lists.html`. | Every line says "loaded", and both boxes "shown": nothing is blocked or hidden while trusted (D154). |
| 190 | Both | Still trusted, open `localhost:8000/flood.html` and wait three seconds (its count rises, and the server's log fills with `/ub-tracker.json` requests). Click the shield (secure), wait three seconds, and run command F. Then close the flood row, wait three seconds, run command F again, and once more three seconds later. macOS: then run command V. | Linux: 0: the old page asked for nothing more once the switch flipped (D154; M5 Q23). macOS: write down the number: the page can't be ended at once there, and this measures how much it still asks for after its view goes (M5 Q33, for the Agent). After the row is closed, the last two runs of command F say the same, and the server's log stops filling: no page of the flood row asks for anything once its row is gone (the second run's number, a few at most, is what was asked before its page ended). macOS: command V says as many as the web rows that have a view now: each row whose page has been on screen since the flip, shown or hidden (a hidden row's page runs on, D30), and none for a row not selected since the flip, which waits unloaded (D154), nor for a launcher or a terminal. Every other page view built since launch was freed, the old trusted one and the closed row's among them (M5 F8: before the fix, none was ever freed, and the old page asked a request a second until quit). A larger number is to note, with command V's count after each of the step's actions. |
| 191 | Both | Quit. Run `s=$(grep '^set' "$MAKO-own/block-lists/installed.toml"); printf '%s\nrules = 5\n' "$s" > "$MAKO-own/block-lists/installed.toml"`, so it reads as a record from before the split. Start the browser with command E, and open `localhost:8000/lists.html` once the server's log shows the lists asked for again. | The terminal prints "the kept block lists couldn't be loaded: the record names no rule list". The lists are downloaded again, and once they are in force the page is blocked as in step 183. |
| 192 | Both | Quit, and start the browser as usual (with `$MAKO`). Open `localhost:8000/ads.html` at once. Then quit, start with command E, and open `localhost:8000/lists.html` at once. | Each data folder kept its own lists: ads.html is blocked at once by EasyList, and lists.html by your own (M5 T21: on macOS each data folder has its own rule store, so one folder's clean-up can't remove another's lists). Quit, and start the browser as usual again. |

### What's under the pointer stays still

One script of ours, in a world of its own that pages can't see (D127, D132, D135, D140; the Human's ruling of 2026-11-19, M5 T3): while the pointer rests on something clickable, what's under it stays still; otherwise the element you're reading, at the top of the view, stays still, chosen as the CSS scroll-anchoring spec chooses it, and only once the page is scrolled from its top. A click lands only on what was under the pointer when it stopped. Nothing checks for the engine's own anchoring.

| # | On | Do | Expect |
|---|---|---|---|
| 193 | Both | Open `localhost:8000/anchor.html`. Point at the first button ("a block appears above me") and keep the mouse still. After the block appears, click without moving. Then reload, scroll down a little, and do the same. | A pink block appears at the top, and the button doesn't move on screen: the page scrolls down by the block's height, with no jump of a block's height or of two, scrolled or not (D127). "Clicks: the grow button" (D140). |
| 194 | Both | Reload. Point at the second button ("I'm swapped for an ad") and keep still. After it changes, click without moving, then right-click without moving. Then move the mouse a pixel and click again. | It becomes "AN AD, in the same place". The still click does nothing and the right-click shows no menu: what's under the pointer isn't what was there when it stopped (D135, D140). After the move every click lands: "THE AD". |
| 195 | Both | Reload. Scroll down so the "Line" paragraphs are on screen. Tick "Add a block at the top every 3 seconds". Rest the pointer on a "Line" paragraph for ten seconds. Then move it onto the bar and keep it there ten seconds. Then scroll with the wheel or trackpad, and keep still again. Then scroll to the very top of the page and keep still. Untick the box. | Changed by the Human's ruling of 2026-11-19 (M5 T3): a plain line isn't held as a clickable thing is. While the page is scrolled from its top, the line at the top of the view stays still each time a block comes, with the pointer on a line and with it on the bar: our own scroll anchoring. Your scroll scrolls as usual, and afterwards the new top line stays still. At the very top of the page the lines move down a block every 3 seconds: at its top a page holds nothing still, as the spec says. |
| 196 | Both | Open `localhost:8000/clickable.html` and scroll down as it says. Rest the pointer on each numbered item in turn, without moving, until its grey block appears above it. | Changed by M5 Q30 (the Human's final list, 2026-11-21). 1, the link, and 2, the button inside a web component, stay still: the page scrolls by the block's height. 3, the plain text in a `<main role="main" tabindex="-1">`, 4, the box with a pointer cursor, and 5, the button in a frame, aren't clickable: each moves down by the block's height under the pointer, and the line at the top of the view stays still. |

### Pop-ups and blocking

| # | On | Do | Expect |
|---|---|---|---|
| 197 | Both | On `localhost:8000/popup.html`, click "The anchoring page in a new window", and do step 193 there. Then do it again on the opener's row. | The same: the button stays exactly still, in the pop-up and in the opener. A jump of a block's height means the anchoring is running twice in a page opened by another. |
| 198 | Both | Secure, open `localhost:8000/popup.html` and click "The ads page in a new window". It opens `listed.html`, a copy of the ads page under another name (on a Mac a pop-up to `ads.html` once never opened in secure mode: if `listed.html` doesn't either, note it). Close the pop-ups row with its pill's close button, then select the ads row and reload it. Then click the shield twice and reload it again. | The page opens as a new row. The ad and the tracker say "BLOCKED" and the script on no list "loaded", before and after the opener is closed, and after the two flips: a page opened by another keeps its blocking when its opener has gone (D154). |
| 199 | Both | Trusted, open `popup.html` again and click "The ads page in a new window". | All three say "loaded": a trusted opener's pop-up has no lists (D154). |

### macOS: the rest

| # | On | Do | Expect |
|---|---|---|---|
| 200 | macOS | Start `target/debug/mako-browser` from a terminal, with `MAKO_DATA_DIR="$MAKO"`. Then, one run each, send SIGTERM (`kill -TERM`), SIGINT (Ctrl-C in that terminal) and SIGHUP (`kill -HUP`), each after a page changed its title (step 44), and run `echo $?`. Then run `MAKO_DATA_DIR="$MAKO" target/debug/mako-browser & kill -TERM $!` at once. In a browser terminal, run `sleep 300`, and `kill -TERM` it from outside. | Each signal saves (the title is kept) and exits with status 0 (D58, D69). The one sent at once may exit 0, or keep running if it came in the instant before the signal sources were registered (accepted by D58): note which. The `sleep` ends: the shell's programs don't inherit the ignored signal. |
| 201 | macOS | Turn VoiceOver on (⌘F5) and move the pointer over the bar, then over a page showing a dialog. | Note where VoiceOver lands each time: on the bar's buttons and field, and on the dialog, the page, or nothing. (The dialogs have no dialog role yet, B59.) |
| 202 | macOS | Optional, when there is time: `cargo build --release`, download the two lists (`curl -O https://easylist.to/easylist/easylist.txt -O https://easylist.to/easylist/easyprivacy.txt`), and run `python3 -I tests/measure/compile_time.py target/release/mako-browser easylist.txt easyprivacy.txt`. | It prints one JSON object: keep it, with the system's load. It is the Mac's compile time for the two rule lists (M5 T21), still to be measured. |
| 203 | macOS | The data folder from before the name. Quit. Run `ls ~/Library/Application\ Support \| grep -i -e untitled -e mako`. If it lists `untitled-browser` and not `org.makobrowser.mako`, start the plain build from the `code` folder with no data folder of the check's (`env -u MAKO_DATA_DIR cargo run`), look at the rows, quit, and run the `ls` again. If it lists `org.makobrowser.mako` already, or neither, note which and skip the rest. | The browser opens with the rows you had in the old folder, and the pane shows no notice. The `ls` then lists `org.makobrowser.mako` and not `untitled-browser`: the folder was moved once (main.md, "Starting the browser"). Any other folder named like Mako (another app's) is left as it was. |

### Find, zoom and printing (M5 T5)

| # | On | Do | Expect |
|---|---|---|---|
| 204 | Both | Open `en.wikipedia.org/wiki/Apple`. Press ⌘F (Ctrl+F), type `apple`. Press Return three times, then Shift+Return twice; then ⌘G (Ctrl+G) and ⇧⌘G (Ctrl+Shift+G). | The find bar sits over the page's top right, under the navigation bar, in greys. As you type, the first match is selected and scrolled to. Linux: the bar says how many matches ("N matches"); every other match is highlighted too (unchecked on Linux's test screen). macOS: the bar says nothing, or "No matches". Each Return and ⌘G moves the selection to the next match, each Shift+Return and ⇧⌘G to the one before, wrapping at the ends. |
| 205 | Both | With the bar open, type `qqqzzz`. Then press Escape. Then click in the page and press ⌘F again. | "No matches". Escape closes the bar and the highlights go (on macOS the last match may stay selected, as in Safari); the keyboard is the page's. ⌘F opens the bar with `qqqzzz` selected. |
| 206 | Both | On the same page, press ⌘= (Ctrl+=) three times, ⌘- once, then open a second row, look, and come back. Then ⌘0. Then flip the shield twice. | Each ⌘= makes the page larger, ⌘- smaller; the second row is at its own size; coming back keeps the first row's size; ⌘0 sets it back; the flips keep it. macOS: View's Zoom In greys at 300%, Zoom Out at 50%, Actual Size at 100%. |
| 207 | Both | Press ⌘P (Ctrl+P). Cancel. macOS: press ⌘P twice quickly. | The system's print dialog (macOS: a sheet on the window) opens for the page; Cancel closes it and the page is as it was. macOS: only one sheet opens. In a terminal and in the launcher, ⌘P, ⌘F and the zoom keys do nothing Mako's own (macOS: the menu items greyed). |

### The rest of M5 part 2 (T1–T4, T6–T9)

macOS keys are given. On Linux read ⌘ as Ctrl, except: Back and Forward are Alt+Left and Alt+Right, Home is Alt+Home, Downloads is Ctrl+J, Stop is Escape; next and previous row are Control-Tab and Control-Shift-Tab on both.

| # | On | Do | Expect |
|---|---|---|---|
| 208 | Both | Open two rows, one a pair. Click each page, the terminal, the launcher in turn. | A grey outline (shaded to suit what it's around) marks the page with the keyboard; the field shows its kind; the pane marks its row and place. Nothing else dims. |
| 209 | Both | In a page: ⌘T, ⌘W, ⇧⌘T, ⌘R, ⌘[, ⌘], ⌘L, ⇧⌘L, Control-Tab and Control-Shift-Tab. Then the same in a terminal. | In a page each does its browser job (new row, close, reopen, reload, back, forward, the field, the rows pane, next and previous row). In a terminal the keys go to the shell (except the Mac's menu keys, which the menus take). |
| 210 | Both | On a page with links, middle-click one, then ⌘-click another. | Each opens in a new row below, not shown; the current row stays. Opening that row shows the page loading then, not before. |
| 211 | Both | Look at the bar's order; click Home on a page, on a terminal, on one half of a pair. | Left to right as in step 6: the rows-pane button, back, forward, reload, Home, New, the field with its star, the shield, then ☰ on Linux or the gear on macOS, and last the bell. Home turns the page with the keyboard into a launcher, the start page, in its place; the other half of the pair stays. |
| 212 | Both | Settings… (⌘,): set Home to `example.com`; press ⇧⌘H on a page. Type `javascript:x` as Home. Change Default zoom to 125%, open a new row. Choose… a Downloads folder, download a file. Quit and reopen; open Settings again. | Settings opens as a page in a new row. Home goes to example.com. The javascript address is refused with the field's notice, and the old Home kept. A new page opens at 125%; open pages keep theirs. The download lands in the chosen folder. After reopening, every setting is as set. macOS: Terminal "Option as Meta" shows; Linux: it doesn't. |
| 213 | — | Removed: pills show no icons (D280); step 290 checks that none is shown or kept. | — |
| 214 | Both | Trusted: sign in to a site, quit, reopen it. Secure: sign in to another, close that row, reopen the site in a new secure row. | The trusted sign-in is still signed in after the restart. The secure-mode one is signed out again. Trusted visits appear in History; secure ones never do. |
| 215 | Both | History ▸ Clear Browsing Data… (Linux: ☰ ▸ Clear Browsing Data…). Untick Cookies, Clear. Then all three. | A small panel over the page with History, Cookies, Cache all ticked; Clear greys with none ticked. Only the ticked kinds are cleared (trusted sign-ins survive the first, not the second). |
| 216 | Both | Help ▸ Keyboard Shortcuts (Linux: ☰ ▸ Keyboard Shortcuts). Then untick Show Develop menu in Settings, open the panel again, and tick it again. | A panel listing Mako's keys for pages, the launcher and terminals, and the shell's own keys marked as the shell's, with Open File… (⌘O, Ctrl+O) among a page's. The Develop menu's keys (step 294) are listed only while Show Develop menu is on: the second time they are gone. Escape closes it. |
| 217 | macOS | Open each menu: Mako, File, Edit, View, History, Develop, Window, Help. In Help, type `zoom`. Open Window. | The items D180 lists, each with its key, greyed where it doesn't apply (Zoom, Find, Print on a terminal; Home on the launcher unless Home is set; the Develop menu's inspector items and User Agent on anything but a web page, step 297). Help's search finds View ▸ Zoom In. Window lists Mako's window and has Next Row, Previous Row, Bring All to Front. No Show Tab Bar or tab items anywhere. |
| 218 | Linux | Click ☰. Use Up, Down, Home, End, Return, Escape. | A grey menu under ☰ in sections, each item with its key, greyed where it doesn't apply; the keys move and choose; Escape closes it and gives ☰ the keyboard back. |
| 219 | macOS | In Settings tick Option as Meta. In a terminal press Option-B and Option-F after typing words. | With it on, Option moves by word as the shell's Meta; off, Option types the Mac's characters (∫, ƒ). |

### From M5's review

| # | On | Do | Expect |
|---|---|---|---|
| 220 | Both | Pair `localhost:8000/fullscreen.html` with another page. Click "Full screen in 1 second", then at once click the other page, press ⌘L (Ctrl+L), and type `exam`; wait 2 seconds and type `ple`. | Nothing goes full screen, and the main window doesn't (D77). The address field stays open the whole time and reads `example`: none of the typing is lost. The full-screen page may briefly show full screen beginning and ending. |
| 221 | macOS | In System Settings › Privacy & Security, turn Camera and Microphone on for Mako (the build you run). If Mako isn't listed there (macOS lists only apps that have asked), note it, and do the rest anyway. Restart Mako, open `localhost:8000/mic.html`, and click both buttons. | Each says "refused: …" or "no access: …", never "GRANTED", and the menu bar shows no camera or microphone in use: the page gets no access (B21). |

### The Markdown viewer (W4)

A `.md` file opens as a page of our own, drawn from its Markdown (D47, D225): nothing in it runs, it shows images only from its own folder and the web, and its links open Markdown and table files wherever they are (D231, D232). Below, `/Users/you` is your home folder's path (Linux: `/home/you`).

| # | On | Do | Expect |
|---|---|---|---|
| 222 | macOS | Click New. From Finder, drag `pixel.svg` over the start page, then off it, then back over it, and drop it. Click New again and press ⌘O (File › Open File…). Press ⌘O again while its sheet is up. Cancel. Then run `grep -E '"(launcher-drag\|file-chooser)"' ~/mako-log.jsonl \| tail -6`. | While the drag is over the start page, the whole page is outlined in grey on the hover grey; off it the outline goes. The drop opens the green square in the launcher's lane. ⌘O opens the system's open panel as a sheet on the window, for one file of any kind and no folders; the second ⌘O opens no second sheet. Cancel closes it, and the start page stays as it was. The log has `launcher-drag` lines with `"over": true` and `false`, and `file-chooser` with `open`, `skipped` and `closed`. (The picker is unchecked on a Mac.) |
| 223 | Both | Click New. From the file manager, drag `notes/read.md` onto the launcher. | It opens in the launcher's lane as a page with the heading "Read me": not its text as written, and not a download. Its pill's title is `read.md`. |
| 224 | Both | Click New, press ⌘O (Ctrl+O), and pick `notes/read.md`. | The system's file picker opens, for any file (D290); the file opens in the launcher's lane, in the start page's place, as on a drop. |
| 225 | Both | Over `example.com`, type `file:///Users/you/mako-test/notes/read.md` and press Return. Reload. | It opens in the lane in example.com's place, as in step 223. Reload shows it again, read anew. |
| 226 | Both | Type `file:///Users/you/mako-test/notes/index.html`, and click its link "Read me, a Markdown file". | The local web page opens, and the link opens `read.md` in its place, as in step 223 (D88). |
| 227 | Both | On `read.md`, click "Another note" under Links. Then type `read.md`'s address again and click "A web page". Then click "A text file of the folder". | "Another note" opens `other.md` in the lane, in `read.md`'s place; Back doesn't return to `read.md` (a Markdown page keeps no history). "A web page" opens example.com in a new lane at the top of the Open list, and `read.md` stays where it was. The text file opens nothing: the page stays, and a notice in the notice pane, "This link was refused", says "Only Markdown files, table files and web pages open from here". |
| 228 | Both | On `read.md`, look under Images and Raw HTML. | The green square in the folder shows. The one outside the folder (`../pixel.svg`) doesn't: an empty or broken image in its place. Under Raw HTML the `<script>` is dropped: it never runs, and the page never reads "SCRIPT RAN" (step 261 checks the rest of Raw HTML). |
| 229 | Both | Type the address of `notes/huge.md` (5 MB). | The page reads "This file is too large to show: it is over 4 MB." The browser stays responsive. |
| 230 | Both | On `read.md`, look in light and in dark mode (macOS: System Settings › Appearance; the page follows the system). Select some text. | The text sits in a centred column about 60 characters wide, in the system's font, code in its monospace. Everything is greys, with no colour, the selection and the links (underlined in grey) too: the accent colour shows nowhere. The callouts are told apart by a glyph, not a colour: NOTE an italic i and TIP a ✓, each in a ring; IMPORTANT a ! in a box; WARNING a ! and CAUTION a ✕, filled. The task boxes are drawn: the first empty, the second filled. In dark mode the page is dark, its greys light on dark. |
| 231 | macOS | On `read.md`, turn VoiceOver on (⌘F5), press VO-U (Control-Option-U) for the rotor, and go to Headings. Close it, and press VO-⌘H a few times. | The rotor lists the headings "Read me", "Links", "Images", "Raw HTML", "The look" and "A third-level heading", each read with its level (1, 2 or 3). VO-⌘H moves through them in order. Note anything read that isn't on the page. |

### The table grid (W6)

A CSV, TSV, Parquet or Arrow file opens as a page of our own, a grid laid out as Excel's: column letters over the file's column names, row numbers down the left, a selected cell, and the query bar where Excel's formula bar is: the selected cell's name, and the filter field (M7, D255). A JSON file opens by Mako's guess: a list of records in the grid, anything else as text, as in any browser; Open as Table and Open as Text switch (D279). The rows stay in the browser and are sent to the page as they come into view. Below, `/Users/you` is your home folder's path (Linux: `/home/you`). The Mac's own parts (its menu bar, its right-click menu, its open panel) are written but have never been built or run on a Mac.

| # | On | Do | Expect |
|---|---|---|---|
| 232 | Both | Click New. From the file manager, drag `tables/people.csv` onto the launcher. | It opens in the launcher's row as a grid, not as text and not as a download: the letters A, B and C over `id`, `name` and `city`, the row numbers 1 to 3 down the left, the numbers aligned right. The status line at the bottom reads "3 rows · 3 columns · CSV". The pill's title is `people.csv`, and the bar shows the file's `file:` address. |
| 233 | Both | Click New. Press ⌘O (Ctrl+O). Look at what the picker lists in `tables`, then pick `tables/people.parquet`. | The system's file picker opens, Open File (macOS: the open panel, as a sheet), listing every file of the folder, `index.html` too: there is no picker for tables only, and a table opens in the grid by its name (D290). The Parquet file opens in the grid in the start page's place: the same three rows, "3 rows · 3 columns · Parquet". |
| 234 | Both | Click New, press ⌘O (Ctrl+O), and pick `tables/people.arrow`. | It opens in the grid: the same three rows, "3 rows · 3 columns · Arrow". |
| 235 | Both | Open `example.com`. From the file manager, drag `tables/people.csv` onto the address field. | It opens in the grid in example.com's place, as in step 232. |
| 236 | Both | Type `file:///Users/you/mako-test/tables/people.parquet` and press Return. | It opens in the grid, as in step 233. |
| 237 | Both | Type `file:///Users/you/mako-test/tables/index.html`, and click "People, a CSV file". Type the page's address again, and click "A CSV outside this folder". | The first link opens `people.csv` in the grid in the page's place, never as its text. The second opens `outside.csv` in the grid in the page's place too, with no notice: "1 row · 2 columns · CSV" (D88: a table file opens from a local page wherever it is). |
| 238 | Both | Type the address of `tables/big.csv` (a million rows). As soon as the first rows show, press ⌘↓ (Linux: Ctrl+End). Then scroll up and down quickly with the trackpad or the wheel, and drag the scroll bar to the middle. | The first rows show at once, and the status reads "counting…" until the count is known (within a few seconds), then "1,000,000 rows · 3 columns · CSV". ⌘↓ (Ctrl+End) goes to the last row once it is counted: row number 1,000,000, `n` 999999 and `word` `w999999`. Scrolling stays smooth; rows that come into view fill in within a moment, and none stays blank. The browser stays responsive throughout. |
| 239 | Both | On `people.csv`, click the cell holding `Bo`. Press → , then ↓, then Home, then ⌘↑ (Linux: Ctrl+Home). | The clicked cell is outlined, its column letter (B) and row number (2) are marked, and its row and column are shaded in the Sidebar's grey. The name box at the left of the query bar reads `B2`; the filter field beside it stays empty (it no longer shows the cell's value, D255). Each key moves the selection, the shading and the name box with it: `C2`, `C3`, `A3`, then `A1`. |
| 240 | Both | Type the address of `tables/odd.csv`. Click each cell of the `text` column in turn. | Row 1 reads `ring␇ring`: the bell shows as the symbol ␇ and does nothing. Row 2 reads `abc⟨U+202E⟩def`, with `def` in its own order, not reversed: the direction character shows as its name and turns nothing around. Row 3's text is cut, ending in `…`, with a small grey mark in the cell's corner; selected, the cell grows out of its place to show the value up to the cut, about 70 characters wide and as tall as the grid, scrolling inside (D276). |
| 241 | Both | Type the address of `tables/bad.parquet`. Then type the address of `tables/people.csv`. | The grid's error page: "This file can’t be opened", the file's name, and the reader's own error, in the grid's greys. The browser goes on, and `people.csv` then opens in the grid. |
| 242 | Both | Type the address of `tables/people.json` (newline-delimited). Open the View menu (Linux: the ☰ menu, its View submenu) and choose Open as Table. Open the menu again. Then type the address of `tables/people.csv` and open the menu once more. Last, type the address of `tables/pretty.json` and choose Open as Table there. | `people.json` opens as text, as WebKit shows a JSON file: Mako's guess sends newline-delimited JSON to text (D279). Open as Table, last in View, is enabled there; chosen, the page shows in the grid in its place at the same address: "3 rows · 2 columns · JSON". On that grid the item reads Open as Text; on `people.csv`'s grid it reads Open as Table, greyed. `pretty.json` (one plain object over several lines) opens as text, and Open as Table shows the grid's page "This file can’t be shown as a table", saying why, with an Open as text button. |
| 243 | Both | Type the address of `tables/people.json` again. Right-click its text, and choose Open as Table. Then type `file:///Users/you/mako-test/tables/index.html` and click "People, a JSON file". | Typed again, it is text again: the choice isn't kept. The right-click menu ends with Open as Table, after a line; chosen, the page shows in the grid as in step 242 (macOS: unchecked). The link from the local page opens `people.json` as text, in the page's view. |
| 244 | Both | With `people.json` shown as a table (step 243), quit the browser and start it again. Select its lane. | It opens as text, not as a table: Open as Table lasts until the browser quits, and nothing of it is saved (D232). `people.csv`, `people.parquet` and `people.arrow` lanes open in the grid again. |
| 245 | Both | Look at `people.csv` and `big.csv` in light and in dark mode (macOS: System Settings › Appearance). | The grid is drawn in the Sidebar's greys: the column letters, names and row numbers on a grey band, thin grey gridlines, the selected cell outlined in grey, and the query bar over the grid. Nothing has colour: the accent colour shows nowhere. In dark mode the grid is dark, its text light. |
| 246 | macOS | Open the View menu in the menu bar on `people.json` (as text), then on `people.csv`. | Open as Table is View's last item, after a line, with no key; enabled on the JSON page, greyed on the CSV's grid, as on Linux's ☰ menu (step 242). |

### W2: the address field, new lanes, trust at launch and the notice pane

Start secure, with the test server running and a few rows open. Watch the server's log in its terminal where a step says so.

| # | On | Do | Expect |
|---|---|---|---|
| 247 | Both | Type `hello world` and press Return. Then type `HTTP: the definitive guide`, then `hello`, each with Return. | Each opens Brave Search's results for the text, in the focused row: the field shows a `search.brave.com` address with the text as its query (D215). Text with a space is a search even when it starts like a scheme; `hello`, with no dot and no scheme, is a search too. |
| 248 | Both | Open `en.wikipedia.org/wiki/Web_browser` in a row and star `example.com` (step 13's pages). Click the address field in another row and type `en.wi`, slowly. Press Down, then Up, then Escape. Type `exa` and press Return. Type `zzqx`, then click the page. Then type `localhost:8000/arrived.html` slowly, watching the server's log, and press Return only at the end. | A list drops under the field as you type, over the page: the Wikipedia row first, its address completed in the field after `en.wi`. The last row reads `Search Brave for "en.wi"`. Down and Up move through the rows; Escape closes the list. Return on `exa`'s completion opens the favorite's saved address exactly, `https://example.com/` (D216). `zzqx` shows only the search row; the click on the page closes the list. The server's log shows no request for `arrived.html` until Return: nothing leaves the machine while typing. |
| 249 | Both | Type `admin:hunter2@example.com is my login` and press Return. Then click Back. | Nothing is searched and nothing loads: the error page "This address was refused", "Refused: address contains a username or password" (D215: a password with a space is refused in both forms, never sent to the search engine). The bell counts no notice offering Settings: no setting opens it. |
| 250 | Both | Type `nas:8080/admin`. Then type `nas:8080`, then `chapter:12`, then `bob@nas`. | `nas:8080/admin` is an address over `http://` (D78): with no machine called `nas`, our error page for a server that can't be found, at `http://nas:8080/admin`. `nas:8080`, `chapter:12` and `bob@nas` each open a Brave search: a single name with a port and no path is a search, and so is a user name with no password (D215). |
| 251 | Both | With several rows, one of them in a section, select a row in the middle. Click New. Then in the Favorites tab click `example.com`. Then, on the test index, middle-click "probe" (Linux; ⌘-click on macOS). | New's launcher row and the favorite's row each go first in the Open list, before any section, selected (D217). The link opened behind goes right after the index's row instead, not shown. |
| 252 | Both | Look at the row "probe" made in step 251 without selecting it, and hover its pill. Middle-click "store" too. Watch the server's log, then select the "probe" row. Linux: click its pill and keep the pointer still. | Each new pill reads the link's text ("probe", "store"), in click order, with its site (`localhost`) as its second line, and its full address on hover (D218). The server's log shows no request for `probe.html` or `store.html` until the row is selected; then the page loads and the pill takes its own title, "Probe". Linux: after the click, no tooltip shows until the pointer moves. |
| 253 | Both | Click the shield (trusted) and open `localhost:8000/arrived.html`; click the shield again (secure). In the History tab, drag that visit onto the Open tab and drop it among the rows. Then drag a favorite from the Favorites tab onto the Open tab the same way. Watch the server's log, then select each new row. | Each drop makes a row where it is dropped, not selected and not loaded: its pill shows the visit's or favorite's title, its site as its second line, and nothing reaches the server until the row is selected (D218). |
| 254 | Both | Click the shield (trusted). Quit and start the browser. Then in Settings › Trust set At launch to Always untrusted; click the shield (trusted); quit and start again. Set At launch back to As it was at quit, and click the shield to secure. | The first restart starts trusted (the shield empty), as at quit (D227). The second starts secure (filled), whatever it was at quit. No notice either time. |
| 255 | Both | Quit. Run `sed -i.bak 's/^trust-at-launch = .*/trust-at-launch = "sometimes"/' "$MAKO/settings.toml"`. Start the browser. Click the notice's line, then Trust now. Quit and start again; this time click the notice's Settings, and set At launch to As it was at quit. Run `ls "$MAKO"`. | The browser starts secure, and the notice pane opens by itself on the right without taking the keyboard; the bell counts 1. The notice, "Started untrusted", has no ✓; expanded, it says "Your trust-at-launch setting couldn't be read, so Mako started untrusted." with Trust now and Settings (D227, D229). Trust now flips the shield to trusted, and the notice leaves. The second launch is secure again, with the notice: the file still holds the bad value. Settings opens the Settings window, and setting At launch takes the notice away. `ls` lists a `settings.toml.damaged-…` beside `settings.toml`: the file as it was is set aside at the first change (D230). |
| 256 | Both | Open the pane (the Sidebar). On the test index, click "a public plain-HTTP link" three times, and drag `hello world` from the text editor onto the bar. Click the bell. Click Sort, and Sort again. Click each notice's line. Press ⌘F (Ctrl+F). Click the page. Click the bell twice, then press Escape. Click Acknowledge All. macOS: look in light and dark mode. | The notice pane floats over the page's right edge with the Sidebar open too; neither the Sidebar nor the pages move. Two notices: "This address was refused" with "×3", and "This isn't an address", each with its time and a ✓. Sort switches between "Newest first" and "Oldest first", and the order turns over. A line expands to its sentence. The find bar opens beside the pane, not under it, unless the page has no room beside it. A click on the page leaves the pane open. Escape closes it and gives the bell the keyboard. Acknowledge All removes both, then is greyed; the bell counts none (D229). Greys only, in both modes. |
| 257 | Both | Quit. Run `printf 'version = 1\nhome = ""\ndownloads = ""\nzoom = 1.25\nappearance = "dark"\noption-as-meta = false\n' > "$MAKO/settings.toml"`. Start the browser, and run `cat "$MAKO/settings.toml"`. Then quit, delete the `appearance` line from the file, and start again. Last, tick Show Develop menu in Settings › General again, for the steps that follow. | The version-1 file is read with its values (a dark appearance, new pages at 125%) and no notice, and is written again at once (D230, D267): `version = 5`, every value as it was, and the keys it lacked at their defaults, `develop = false` (Show Develop menu, off), `shell = ""`, `terminal-font = ""`, `terminal-font-size = 13`, `trust-at-launch = "as-quit"` and a `[trust]` table with `address-passwords`, `blocking`, `history` and `site-data`, each `"follow-trust"`. No `settings.toml.damaged-…` is made. With `appearance` missing from the version-5 file, the appearance is the system's and the Sidebar's notice names `appearance` as damage. |
| 258 | Both | Secure, with Settings › Trust › Passwords in addresses on Follow the trust switch, type `http://u:pw-w2check@localhost:8000/auth`. Click the bell; expand the new notice; click its Settings. | Nothing loads, and the server's log shows no request for `/auth`: the error page "This address was refused", "Refused: address contains a username or password" (D215, safer form). The notice, "A password in an address was refused", expands to "An address typed with a password before its host isn't opened. Passwords in addresses, in Settings, chooses when it is." with a Settings button, which opens the Settings window. |
| 259 | Both | Click the shield (trusted). Type `http://u:pw-w2check@localhost:8000/auth` again. Look at the field, the row's pill, and the notice pane. Reload. Quit (trusted), then run `grep -l pw-w2check "$MAKO"/*.toml`. | The flip takes step 258's notice away. The page behind the sign-in box opens with no box, and the server's log says `sign-in sent for /auth: u:pw-w2check` (D215, looser form). The field shows `http://localhost:8000/auth`, with no name or password. A notice, "Sent a sign-in typed in an address", with a ✓, says "Sent your sign-in to localhost:8000 as u". Reload brings no box: the sign-in is kept as one typed in a box is (D182). `grep` lists no file: the password is in none of `navigator.toml`, `history.toml`, `favorites.toml` or `settings.toml`. |
| 260 | Both | Still trusted, set Passwords in addresses to Never open, and type step 259's address in a new row. Set it to Always open, click the shield (secure), and type it again. Then type `https://user@example.com`. Set the setting back to Follow the trust switch. | Never open, while trusted: refused, as in step 258, with its notice; changing the setting reloads no page. Always open takes that notice away, and the address opens while secure, with a "Sent your sign-in" notice, as in step 259. `https://user@example.com`, a user name with no password, is refused in either form, with no notice offering Settings. |

### W4: raw HTML and the Markdown page's bar

| # | On | Do | Expect |
|---|---|---|---|
| 261 | Both | Open `notes/read.md` and go to Raw HTML. Click "Click to open", and click it again. | "Click to open" is a collapsible section: the click shows "Hidden until opened.", the second hides it. `Ctrl` and `C` are drawn as keys, outlined in grey. The first image is the green square; the second shows its description, "a missing square", or a broken image. Nothing runs: the page never reads "SCRIPT RAN" or "ONERROR RAN" (D225: raw HTML cleaned to GitHub's kind of list, with no script or `on…` attribute). |
| 262 | Both | On `read.md`, look at the bar and the menus (macOS: the menu bar; Linux: ☰). Then run `echo "A line added." >> ~/mako-test/notes/read.md` and click Reload. Click the star, then click it again. | The address field shows `file:///Users/you/mako-test/notes/read.md`. Reload is enabled; Find, the zoom items and Print are greyed. Reload shows "A line added." at the end: the file is read again. The star fills, keeping the page as a favorite, and empties on the second click. |

### W6: local pages' links and opening behind

| # | On | Do | Expect |
|---|---|---|---|
| 263 | Both | Open `notes/read.md` and click "A note outside this folder" under Links. | `outside.md`, beside the notes folder, opens in `read.md`'s place, with the heading "Outside the folder" (D231: a Markdown page's link to a `.md` opens wherever the file is). No notice. |
| 264 | Both | Type `file:///Users/you/mako-test/notes/index.html`. Middle-click "Another page of this folder" (macOS: ⌘-click). Watch the Sidebar, then select the new lane. | A new lane appears right after the notes page's lane, not shown, its pill reading "Another page of this folder" with "Local file" as its second line; the notes page stays where it is, with no notice. Selected, the lane loads `page.html`, "Another page of the notes folder.", and its pill takes the title "Another page" (D88, D126: opening behind opens what a click would). |
| 265 | macOS | On `notes/index.html`, click "The test index, outside this folder". Then ⌘-click it. Run `grep '"file-link"' ~/mako-log.jsonl \| tail -2`. | Neither opens anything: the page stays and no lane is made. Each is refused with the notice "This link was refused", "Only Markdown and table files open from outside this page's folder" (D88, ruling (a)); identical notices merge, so the pane may show it once with ×2. The log has two `file-link` lines for `file:///Users/you/mako-test/index.html`, `"how": "refused"`, `"heard": true`. (On Linux the same click opens the test index: the known bug B101, not checked here.) |

### W1: the terminal's settings, drops and links, and a web page's `file:` links

Start secure, with the test server running and Show Develop menu on. For the drop steps keep the file manager open on `~/mako-test` and the text editor as in step 27; make a file with a space in its name first: `cp ~/mako-test/pixel.svg "$HOME/mako-test/pi xel.svg"`.

| # | On | Do | Expect |
|---|---|---|---|
| 266 | Both | Open Settings › General. Set Shell to `bash` and press Return; then to `/bin/bash`. Choose Open Terminal, and run `echo $0`. Clear Shell. | The Terminal group, below Develop's Show Develop menu and shown while it is on (D289), shows Shell, Font and Font size, and on macOS Option as Meta (D250, D251). `bash` is refused beside the field, as not a full path, and the old value is kept. With `/bin/bash` the new terminal runs `-bash`: a login shell (D250). A terminal already running keeps its shell. |
| 267 | Both | Quit. Run `sed -i.bak 's\|^shell = .*\|shell = "/nonexistent"\|' "$MAKO/settings.toml"`. Start the browser; choose Open Terminal. Click the bell. Then clear Shell in Settings. | The terminal runs your account's shell. A notice, "The Shell setting couldn't be run", with a ✓, says `"/nonexistent" isn't there, so the new terminal runs your account's shell, …. Shell is in Settings, General, under Terminal, which shows while Show Develop menu is on.` (D250). |
| 268 | Both | With a terminal open, set Font to another monospace family in the list, and Font size to 20; then open a second terminal. Set them back (the system's font, 13). macOS: note which families the list offers, and whether SF Mono is among them. | The running terminal is redrawn at once in the family and size chosen, and the new one starts in them (D251). |
| 269 | Linux | Select a word in the text editor. Middle-click in a terminal. Then select two lines there and middle-click again. | The selected word is pasted at the prompt, as a paste is; the two lines wait at the prompt and run only at Return (D222, D36). |
| 270 | Both | Drag onto a terminal, in turn: `pi xel.svg` from the file manager, the text `hello world` from the text editor, and a link from another app. Then set Shell to `/bin/tcsh` (macOS; on Linux if installed), open a new terminal, and drag `pixel.svg` and then `hello world` onto it. Clear Shell. | The file becomes its path, quoted, with a space after it: `'/Users/you/mako-test/pi xel.svg' ` (on Linux, your home folder's path; the file's drop seen on a Mac, 2026-12-11). The text is pasted as typed, and waits. The link is typed as one quoted word, `'https://…' ` (D221, D265). Nothing runs until Return. In tcsh the file is refused, in the terminal's notice at its bottom right: "Drop refused: tcsh, this terminal's shell, isn't one Mako can quote a file's name for, so nothing was typed.", and the text still goes in (D266). |
| 271 | Both | In a terminal run `echo https://example.com/`, then `printf '\e]8;;http://192.168.1.1/admin\e\\https://docs.example.com/\e]8;;\e\\\n'`. Hover each link; click the first plainly, then ⌘-click it (Ctrl-click on Linux). Back in the terminal, ⌘-click (Ctrl-click) the second, and click Dismiss; ⌘-click it again and press Escape. | Hovering shows each link's target at the terminal's bottom: `https://example.com/`, and for the second `http://192.168.1.1/admin`, not the text it shows (D261). A plain click opens nothing. ⌘-click opens example.com in a new lane at the top, selected; the terminal keeps running in its lane (D249). The second asks in the terminal: "This link leads to this computer or your local network:" and its address, with Open and Dismiss (D260). Dismiss and Escape open nothing. |
| 272 | Both | In a terminal run `echo file:///etc/hosts` and `echo http://example.com/`. Hover each. ⌘-click (Ctrl-click) the first and click Open; back in the terminal, ⌘-click it again. Then ⌘-click the second. | The first asks in the terminal: "This link leads to a file on this computer:" and its path, with Open and Dismiss (this wording seen on a Mac, 2026-12-11); Open opens `/etc/hosts` in a new selected lane. The second click asks again: nothing is remembered (D260). The plain-HTTP link's hover reads "Won't open:" with why; ⌘-click makes no lane, and a notice says it was refused, as the address typed would be (D249). |
| 273 | Both | Open `localhost:8000/drop.html` and click "a file link". Click the bell, expand the notice and click Open. Click Back, and click the link again; this time click Dismiss. Click the shield (trusted); click the link, Open, Back, and click it again. Open `127.0.0.1:8000/drop.html` and click its "a file link"; Dismiss. Click the shield twice (secure, then trusted) and on `localhost:8000/drop.html` click the link once more. | The click opens nothing at once, and nothing shows in the page: the question is in the notices pane only (B118, G44). The bell's badge counts a notice with no ✓, "A page links to a file on this computer", that says `http://localhost:8000 links to file:///etc/hosts. Open it?`, with Open and Dismiss (D262; this wording seen on a Mac, 2026-12-11). Open, there, opens `/etc/hosts` in the page's place. Secure, the next click asks again; Dismiss opens nothing. Trusted, after Open, the next click opens with no question (D263); the same file from `127.0.0.1:8000` asks; after the flip to secure and back, it asks again. |
| 274 | Both | Secure, on `localhost:8000/drop.html`, middle-click "a file link" (Linux; ⌘-click on macOS), and Open its notice. Watch the Sidebar, then select the new lane. Then Shift-click the link. | The question comes as for a click (D264). Open makes a lane right after the page's, not shown, named "a file link"; selected, it loads `/etc/hosts`. The Shift-click opens nothing and asks nothing: WebKit refuses it. |

### M7: sort, filter, saved queries and JSON

On `tables/sales.csv` (12 rows: `id`, `city`, `amount`, `zip`, `note`). Write down the order the `id` column shows after each step that sorts or filters.

| # | On | Do | Expect |
|---|---|---|---|
| 275 | Both | Type the address of `tables/sales.csv`. Click the cell holding `4500` in row 4. Look in light and in dark mode. | "12 rows · 5 columns · CSV". The name box reads `C4`, and the filter field is empty, its grey hint reading "Filter, as SQL's WHERE: city = 'Oslo' AND n > 5". Row 4 and column C are shaded in the Sidebar's grey, with lines a step darker on all four sides, and the cell outlined (D275). Greys only, in both modes. |
| 276 | Both | With C4 selected, click the `city` header three times, writing down the order after each click. | First click: ▲ beside `city`; the ids read 2, 5, 8, 11, 1, 4, 7, 10, 3, 6, 9, 12 (Lima, Oslo, Rome, each city's rows in the file's order); the row numbers still read 1 to 12; the selection followed its row: `C6`, still `4500`. Second: ▼; Rome's rows first (3, 6, 9, 12), then Oslo's, then Lima's. Third: no mark; ids 1 to 12, the selection back at `C4` (D258). |
| 277 | Both | Click `city` once, then `amount` twice. Then click `city` twice more. Last, press Tab until the `amount` header is outlined, and press Space. | After `amount`'s second click: `city` shows ▲1 and `amount` ▼2; the ids read 11, 2, 8, 5, 4, 7, 1, 10, 6, 12, 3, 9 (each city's amounts from 4500 down). After `city`'s two clicks its mark is gone and `amount` shows ▼ with no number: the ids read 4, 6, 11, 2, 7, 12, 1, 3, 8, 5, 9, 10 (ties in the file's order). Space on the header unsorts it: ids 1 to 12. |
| 278 | Both | Click the filter field, type `city = 'Oslo' AND amount > 200` and press Return. Click the `amount` header once. Then click the filter field and press Escape. Click `amount` twice more. | "Filtering…" shows in the bar until the rows come. The ids read 1, 4, 7 and the status "3 of 12 rows · 5 columns · CSV". The sort keeps the filter: 1, 7, 4 (300, 1200, 4500), still 3 of 12. Escape empties the field and clears the filter, and the sort stays: all 12 rows by `amount`, "12 rows · 5 columns · CSV". The two clicks put the file's order back. |
| 279 | Both | In the filter field type each of these in turn, pressing Return after each: `CITY = 'Oslo'`; `City LIKE 'O%'`; `city LIKE 'o%'`; `city ILIKE 'o%'`; `amount LIKE '4%'`; `price > 5`; `city = 'Oslo' OR`. Then press Escape. | `CITY = 'Oslo'` and `City LIKE 'O%'` each keep Oslo's four rows, "4 of 12 rows": a bare name matches in any case (D271). `city LIKE 'o%'` keeps none, "0 of 12 rows": LIKE matches case exactly (D269). Each of the last four leaves the rows as they were and says why in italics under the bar: "city ILIKE 'o%': ILIKE isn't part of a filter; LIKE matches case exactly"; "amount is a number column; LIKE only works on text" (D270); "there is no column named price"; and for the unfinished text the parser's own words, "Expected: an expression, found: the end". |
| 280 | Both | Type `zip > 10000` and press Return. Click Compare as numbers. Click Change. Click Compare as text. Then type `zip > 10000` again over the field's text and press Return. Press Escape. | The first Return runs nothing: the line under the bar asks "zip holds text, so 10000 would be compared as text (dictionary order).", with Compare as numbers and Compare as text (D272). Compare as numbers: the ids 2, 5, 8, 11, "4 of 12 rows", and the line "zip compared as numbers (1 cell isn't a number: left out)." with Change (`SW1A` isn't a number). Change asks again. Compare as text: the field now reads `zip > '10000'`, the ids 2, 5, 6, 8, 11, and the line "zip compared as text: 10000 became '10000'.". Typed again, `zip > 10000` isn't asked about: the answer holds for the column, and is said again. |
| 281 | Both | Quit, and start the browser as usual but with a test-hooks build that sees almost no free memory: `MAKO_TEST_AVAILABLE_MEMORY=1000 MAKO_DATA_DIR="$MAKO" cargo run --features test-hooks` (macOS: put `MAKO_TEST_AVAILABLE_MEMORY=1000` before command L). On `sales.csv` click the `city` header, then filter `city = 'Oslo'`. Click the bell. Quit and start the browser as usual. | The order and the headers don't change, and the bar says nothing. The bell counts two notices, "A table couldn't be sorted" and "A table couldn't be filtered", each saying "sales.csv is too large to sort or filter in the memory available now." (D256). |
| 282 | Both | Type the address of `tables/big.csv` and wait for its count. Type `word LIKE '%99999%'` in the filter field, press Return, and press Escape at once, while "Filtering…" shows. Then type `word`. | Escape stops the filter: "Filtering…" goes, the field empties, and the grid and its status are as before, "1,000,000 rows · 3 columns · CSV". Typing `word` suggests no saved query for it: a stopped filter isn't saved. (If the filter finished before Escape, the status read "N of 1,000,000 rows" and it is saved; press Escape, open `big.csv` again in a new lane and retry: a table's first filter is the slow one.) |
| 283 | Both | On `sales.csv`, click the filter field and type `city`. Press Down twice, then Return. Then type the address of `tables/people.csv`, click its filter field and press Down. Click the greyed `city = 'Oslo' AND amount > 200`. | Typing opens a list under the field of the filters that ran, each once, those holding `city` in any case, the most recent first: `city LIKE 'o%'`, `City LIKE 'O%'`, `CITY = 'Oslo'`, `city = 'Oslo' AND amount > 200`. None of the refused, failed or asked ones is there, nor step 281's. Return runs the second, `City LIKE 'O%'`: "4 of 12 rows". On `people.csv` the list holds every saved query: those that fit (`city …`) first, the rest in a lighter grey, each with why in italics (`zip > 10000`: "there is no column named zip"). The greyed one runs when clicked, and fails in words under the bar: "there is no column named amount" (D277). |
| 284 | Both | On `people.csv`, open the list with Down. Click the × of `zip > '10000'`. Click Undo. Press Down to `zip > 10000` and press Shift+Delete. Press Escape twice. Quit, run `cat "$MAKO/queries.toml"`, and start the browser again. | The × takes the query out at once, and the line under the bar reads "Removed the saved query zip > '10000'." with Undo; Undo puts it back where it was. Shift+Delete takes `zip > 10000` out the same way. The first Escape closes the list, the second clears the line. `queries.toml` starts `version = 1`, with a `[[query]]` table for each query left, oldest first, its `name` and `text` the same; `zip > 10000` isn't there. After the restart the list is the same, and no table is sorted or filtered (D257). |
| 285 | Both | On `sales.csv`, click the `note` cell of row 5. Then click row 3's `note` cell; scroll inside what it shows with the wheel; drag across a few words and copy them (⌘C, Ctrl+C on Linux). Press Enter, then ↓ a few times, then Escape. Press ↓. Look in light and in dark mode. | Row 5's note grows out of its cell: its top stays on row 5, it widens to about 70 characters and wraps to two lines, growing down over the rows below (D276). Row 3's grows as tall as the grid, centred in it, and scrolls inside; the drag selects its text, and the copy pastes as those words. Enter gives it the keyboard (outlined more thickly), ↓ scrolls it, and Escape gives the keyboard back to the grid. ↓ then moves the selection to row 4, and the grown cell shrinks back into its cell and goes. Greys only, in both modes. |
| 286 | Both | Type the address of `tables/cities.tsv`. Then type the address of `tables/prices.csv`. | `cities.tsv` opens in the grid: "3 rows · 3 columns · TSV", and `Washington, D.C.` is one cell, its comma kept. `prices.csv` opens with three columns, `item`, `price` and `qty`: "2 rows · 3 columns · CSV (semicolon)"; the prices read `1,20` and `0,95`, as text, aligned left (D278). |
| 287 | Both | On `tables/sales.csv`, split the lane with a second page (or make the window narrow) so the grid is narrower than about 110 characters. Click row 3's `note` cell. | The grown cell is at most about 60% of the grid's data area wide, never narrower than its cell, and row 3's band shows beside it (D276). In a wide window it stops at about 70 characters instead. 60% is a starting value: note whether it looks right. |
| 288 | Both | Quit. Run `python3 -c "print('[[query]]'); t='city = ' + repr('x'*17000); print('name = ' + repr(t)); print('text = ' + repr(t))" >> "$MAKO/queries.toml"`, and start the browser. On `sales.csv`, click the filter field and press Down. | The long query is in the list, greyed, with why: "the filter is too long: at most 16 KiB" (D274). The other saved queries are as before. (Clicking it is left out: its message to Mako would be over 16 KiB, `HOW.md` B133.) |
| 289 | Both | Type the address of `tables/list.json`. Open the View menu. Then type the address of `tables/wrapped.json`. Linux: right-click the grid and choose Open as Text. Quit and start the browser, and select that lane again. | `list.json` opens in the grid by itself, with no text first: "2 rows · 2 columns · JSON"; View's item reads Open as Text. `wrapped.json` opens in the grid too, and the line under the bar says "Showing “data”, the list inside this file" (D279). Open as Text shows its text in the page's place (Linux). After the restart it is guessed again and opens in the grid. |

### M7: lanes without icons, and Save As…

| # | On | Do | Expect |
|---|---|---|---|
| 290 | Both | Quit. Run `mkdir -p "$MAKO/web-data/icons" && touch "$MAKO/web-data/icons/old.png"`, start the browser, and run `ls "$MAKO/web-data"`. Trusted, open Wikipedia and GitHub; then secure, open them again. Quit, plant the folder again the same way, start, and choose Clear History at the foot of the History tab; run `ls "$MAKO/web-data"`. | The `icons` folder is gone after the launch, and again after Clear History (D280). No pill shows an icon, trusted or secure: a pill is its title and its site. No `icons` folder comes back. |
| 291 | Both | Run `chmod 640 ~/mako-test/notes/read.md` and `ln -sf notes/read.md ~/mako-test/link.md`. Open `notes/read.md`, click Edit, and type a line at its end. Press ⌘S (Linux: Ctrl+S) and click Save. Press ⌘S again, go to `~/mako-test/notes`, choose `read.md`, and click Save; answer the panel's warning with Replace. Run `ls -l ~/mako-test/notes/read.md` and `tail -n 1 ~/mako-test/notes/read.md`. Type a second line at the end. Press ⌘S, go to `~/mako-test`, choose `link.md`, click Save and Replace. Run `ls -l ~/mako-test/link.md` and `tail -n 1 ~/mako-test/notes/read.md`. Press ⌘S once more and click Cancel. Open the bell's Downloads tab. Run `tail -n 1 ~/Downloads/read.md` (or the downloads folder Settings names). | Each ⌘S opens the system's save panel (macOS: as a sheet on the window), in the downloads folder with the name `read.md` (D281). Save writes the text there, with the typed line. Choosing the opened file brings the panel's own warning that `read.md` already exists, asking whether to replace it; Replace writes it (D285): `tail` shows the typed line, the bar says nothing, and `ls -l` still shows `-rw-r-----`: the file's permission bits are kept exactly. Choosing `link.md` brings the same warning; after Replace, `ls -l` still shows a link, `link.md -> notes/read.md`, and `notes/read.md` ends with the second line: the save wrote through the link to the file it names (D292). macOS: note whether the panel shows `link.md` or its target's name once chosen. Cancel writes nothing and says nothing. The Downloads tab lists none of these saves. |
| 292 | Both | Type another line in `read.md`. Close its lane (⌘W, Ctrl+W). Click Save As…, then Cancel in the panel. Close the lane again, click Save As…, and save it (replacing the copy in the downloads folder). Open `read.md` again, edit it, and quit (⌘Q, Ctrl+Q); click Cancel. | Closing asks "Do you want to save the changes made to “read.md”?", with Save As… (the default), Discard and Cancel. The panel's Cancel leaves the lane open with its edits. Saved, the lane closes. Quitting asks the same, and Cancel keeps the browser running (macOS: the question at Quit is unchecked by hand, B115). |

### The Develop menu, the File menu and the start page

Start secure, with the test server running, a few lanes open and Show Develop menu on. macOS keys are given first; Linux's follow them.

| # | On | Do | Expect |
|---|---|---|---|
| 293 | Both | Open Settings › General. Hover Show Develop menu's box. Untick it, then tick it again, watching the toggle and the window. Run `grep '^develop' "$MAKO/settings.toml"`. Quit and start the browser, and open Settings › General again. | General holds three groups, each under its label: General, then Develop with its one toggle, Show Develop menu, then Terminal (D289). The tooltip reads "The Develop menu: the Web Inspector, the caches, the User Agent and Open Terminal. On, the Terminal settings show below." Unticked, the Terminal group goes; ticked, it comes back below the toggle. The toggle and everything above it stay where they are each time, and the window keeps its size. `grep` shows `develop = true`, and after the restart the toggle is still ticked. |
| 294 | Both | On `localhost:8000/` open the Develop menu (macOS: the menu bar; Linux: ☰ › Develop) and its User Agent submenu. Untick Show Develop menu, and look at the menus again; on the page press ⌥⌘I, ⌥⌘U and ⌥⌘T (Linux: Ctrl+Shift+I, Ctrl+U and Ctrl+Shift+`). Tick it again. | macOS: Develop sits between History and Window. Its items, in order: Show Web Inspector ⌥⌘I, Show JavaScript Console ⌥⌘C, Show Page Source ⌥⌘U, a line, Empty Caches ⌥⌘E, Disable Caches, a line, User Agent ▸, a line, Open Terminal ⌥⌘T. Linux: the same items, with Ctrl+Shift+I, Ctrl+Shift+J and Ctrl+U for the three inspector items, no key for Empty Caches, and Open Terminal's key on the key left of 1 (note how the menu writes it). User Agent holds Default, Safari for Mac, Safari for iPhone, Safari for iPad, Chrome, Edge and Firefox, Default checked (D295). Unticked, there is no Develop menu on either system, and the keys do nothing of Mako's: no inspector, no source lane, no terminal. |
| 295 | Both | Pair `localhost:8000/` with `example.com`, and click the test index's half. Press ⌥⌘I (Ctrl+Shift+I). Close the inspector with its own close button. Right-click the page and choose Inspect Element. Then untick Show Develop menu with the inspector open, and tick it again. | The engine's Web Inspector opens for the test index, docked inside its half of the pair, under the page (WebKit's own place for it: Linux opens it attached the first time; macOS: note where it opens), showing the test index's elements; `example.com` is left as it was. Inspect Element opens it again, at the element clicked. The inspector stays open as Develop turns off (macOS: unchecked, note it). macOS: if no inspector opens at all, note it and stop the check here: whether Mako's inspector opens on this macOS is unchecked. |
| 296 | Both | On the test index press ⌥⌘C (Ctrl+Shift+J). In the console, type `1 + 1` and press Return. Read every message the console lists. | The inspector opens. macOS: at its Console; Linux: as it was last left (WebKitGTK can't open a chosen tab, D294), so choose its Console. `1 + 1` gives `2`. The console shows no message of Mako's own: nothing names Mako, the anchoring script or `mako`. Note what it lists, and whether its list of contexts offers anything beyond the page. |
| 297 | Both | Select, in turn, the start page (New), a terminal (Open Terminal), `notes/read.md`, `tables/people.csv`, and an error page (type `http://example.com`). On each, open the Develop menu, press ⌥⌘I, ⌥⌘C and ⌥⌘U (Linux: Ctrl+Shift+I, Ctrl+Shift+J and Ctrl+U), and right-click it. | On none of them do the inspector items or User Agent apply: macOS greys the three inspector items and User Agent; Linux's ☰ › Develop leaves them out, and holds Empty Caches, Disable Caches and Open Terminal only. The keys open nothing (in a terminal on Linux they are the shell's), and no right-click menu has Inspect Element: Mako's own views never have the engine's tools (D289, D220). |
| 298 | Both | On the test index press ⌥⌘U (Ctrl+U). Look at the new lane, and click in its text. Then type `localhost:8000/slow` in another lane and press ⌥⌘U (Ctrl+U) while it loads; click the bell. | A new lane opens at the top, selected, its pill "Source of Test pages" (D294). It shows the index's source as the server sent it, the `index.html` of the setup, as plain text in a monospaced block: its links are text and nothing in it runs or loads. The test index's lane is left as it was. While `/slow` loads nothing opens, and the bell counts a notice, "A page's source couldn't be shown", which expands to "The page is still loading. Its source can be shown once it has loaded." |
| 299 | Both | Click the shield (trusted). Open `localhost:8000/downloads.html` (it shows `pixel.svg`) and wait ten seconds. Type its address again and press Return, watching the server's log. Choose Develop › Empty Caches (⌥⌘E; Linux: ☰ › Develop › Empty Caches). Type the address again and press Return. Click the shield (secure). macOS: run `grep '"caches-emptied"' ~/mako-log.jsonl`. | The first visit's log has `GET /pixel.svg` answered 200. The second has it answered 304, or no request for it: it came from the cache. After Empty Caches the next visit asks again, answered 200: every store's caches were cleared (D295). macOS: the log line has `"ok": true`. A load whose resources WebKit hasn't yet written to the trusted store's disk cache isn't cleared (WebKit's own limit, `linux.md`, "Caches"): with less than ten seconds' wait, a 304 after the clear is that limit. |
| 300 | Both | Type `localhost:8000/downloads.html` twice, watching the server's log (the control). Then choose Disable Caches (Linux: ☰ › Develop; macOS: Develop); open the menu again. Type the address twice more, and press Reload (⌘R / Ctrl+R) once. Choose Disable Caches again, and type the address twice more. Quit and start the browser, and open the menu. | Control: the second visit asks for no `GET /pixel.svg`, or is answered 304: the cache holds it. With Disable Caches checked (its mark shows while caches are off), each visit and the reload ask for `GET /pixel.svg` again and are answered 200, never 304: nothing is served from a cache, for every page (D295; on macOS through WebKit's private switch, D293's exception as widened on 2026-12-25). Chosen again, its mark goes, and the second of the two visits is served from the cache again. After the restart it is unchecked: the choice lasts until quit and isn't saved. macOS: if the item is greyed, the private switch isn't in this macOS (it fails safe): note it, a stop for the Human. |
| 301 | Both | Open `https://httpbin.org/user-agent` (it shows the agent the request carried). Choose Develop › User Agent › Firefox. Open the submenu again. Open the same address in a second lane and open the submenu there. Back in the first lane, choose Safari for iPhone; then click the shield twice. Choose Default. Then choose Chrome, quit, start the browser and select the lane. On the start page, open the submenu. | The page shows the engine's own agent at first. Firefox reloads the page at once, which then shows `Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:161.0) Gecko/20100101 Firefox/161.0`, on both systems (one table for both, D295); the submenu checks Firefox. The second lane shows the engine's own agent, with Default checked: the choice is the page's. Safari for iPhone shows a string with `iPhone; CPU iPhone OS 18_6`, and still after the two flips of the shield. Default shows the engine's own again. After the restart the lane is at Default: nothing is saved. On the start page User Agent is greyed (Linux: left out). If httpbin.org can't be reached, use any page that shows its visitor's user agent. |
| 302 | Both | On a web page, press ⌥⌘T (Ctrl+Shift+`), and type `echo one`. On the start page, press it again. Inside a terminal, press it again; Linux: then choose ☰ › Develop › Open Terminal there. Then untick Show Develop menu, and press the key on a web page and on the start page. Type `echo still` in a terminal; quit, start the browser and select a terminal's lane. Tick Show Develop menu again. | Each time a new lane opens at the top of the list, selected, holding a terminal with the keyboard in it (D289): `echo one` runs with no click. The web page and the start page stay in their lanes. Inside a terminal, macOS's ⌥⌘T opens another terminal (a ⌘ key goes to the menus first); on Linux the key is the shell's and opens nothing of Mako's, and the ☰ item opens one. With Develop off the key opens nothing, and the terminals running go on: `still` is printed. After the restart the terminal lanes are still there, and the selected one starts its shell, Develop on or off. |
| 303 | Both | Open the File menu (Linux: ☰ › File). On a web page in a lane of its own, press ⌘O (Ctrl+O) and pick `notes/other.md`. On the start page, press ⌘O and pick `tables/people.csv`. Select nothing (close lanes until the empty view shows, or reopen the browser) and press ⌘O, picking `notes/read.md`. Press ⌘O and Cancel. Then on the start page choose File › New Document, and type a line; then on a web page choose it again. | File holds New Lane, New Document, Reopen Closed Lane, then Open File… (⌘O, Ctrl+O) and Open Address, then Close Lane, then Save As… and Print… (D290). ⌘O opens the system's picker over the window, Open File (macOS: the open panel, as a sheet), for one file of any kind, no folders. Each file opens where a typed address would: `other.md` in the web page's place, as a Markdown page; `people.csv` in the start page's place, in the grid; `read.md` over the empty view, in a new lane. Cancel opens nothing. New Document on the start page makes an empty Markdown document, "Untitled", in Edit, in the start page's place, and the bar shows no address; on a web page it makes one in a new lane at the top, selected, and the web page stays. |
| 304 | Both | Open `notes/read.md`, click Edit and type a line. Press ⌘O (Ctrl+O) and pick `notes/other.md`; at the question, click Cancel. Press ⌘O again, pick `other.md`, and click Discard. | Before anything opens, the browser asks about the unsaved edits, as on closing the lane (step 292): "Do you want to save the changes made to “read.md”?", with Save As…, Discard and Cancel (D247). Cancel leaves `read.md` open with its edits, and nothing opens. Discard opens `other.md` in its place. |
| 305 | macOS | On a web page press ⌘O. While the open panel's sheet is up, choose File › New Lane in the menu bar (the menu bar still acts while the sheet is up); then pick `notes/other.md` in the sheet. Click the bell. | The answer is for the page Open File… was chosen over, which is no longer the one shown, so nothing opens: the bell counts a notice, "A file wasn't opened", which expands to "other.md wasn't opened: the page Open File was chosen over changed while the file was being chosen. Choose Open File again." (D290). The new lane is left as it was. |
| 306 | Both | Make sure Favorites holds `example.com` (step 248 starred it). Click New. Look at the start page in light and in dark mode. Click its search box, and type `exa` slowly; press Escape, then click the start page beside the box. Pair the start page with `example.com` (drag its pill onto the right half of the `example.com` row), click `example.com`'s half, and click the address field. Then click the start page's half, and its search box. | The start page is greys only, in both modes: a rounded search box, centred, with a magnifier and "Search or enter address", and below it Favorites (D290). There are no cards for Terminal, New Markdown, Open File… or Table. A click on the box gives the bar's address field the keyboard, its text selected: what you type goes into the field, with its suggestions under it (step 248), never into the box, and the box shows a still caret and a grey outline while the field has the keyboard; once the click on the page takes the keyboard from the field, the caret and outline go. Favorites shows `example.com` as a card, a sketch of a page with the site's first letter, with its remove control. In the pair, with `example.com` the active half, the start page's box shows no caret though the field has the keyboard: only the active viewer's box does. Clicking its box makes the start page the active half, and its box shows the caret. |

Steps 307 to 309 need Mako started as an app of its own, not from Terminal: started from Terminal, macOS asks about Terminal, or uses Terminal's permission, and Mako's own question never shows. They need a hand-made app bundle (step 3) whose executable is this build; with none, write "unchecked" for the three. Quit the browser before command P. It resets macOS's answer about the Downloads folder for the bundle, and starts the bundle with the check's data folder (for a bundle named `Mako.app`, use `org.makobrowser.mako` and its name):

```sh
tccutil reset SystemPolicyDownloadsFolder org.makobrowser.mako.debug; open -n ~/Desktop/Browser/"Mako Debug.app" --env MAKO_DATA_DIR="$MAKO"
```

| # | On | Do | Expect |
|---|---|---|---|
| 307 | macOS | Quit, and start the browser with command P. Open `localhost:8000/downloads.html` and click "file.bin". While macOS's question is up, click the bell, open its Downloads tab, scroll the page and select another lane. Then click Allow. Run `ls -l ~/Downloads/file*`. Download `file.bin` once more. | macOS asks whether Mako (by the bundle's name) may access files in the Downloads folder, before anything is written: Mako looks in the folder itself first (B134). While the question is up, the download's row, named `file.bin`, says "Waiting for macOS's permission to save to Downloads…", with Cancel the only button not greyed; the browser stays usable. Allow lets it go on: the row ends "Finished" and the file is in `~/Downloads`. The second download asks nothing. If the question names Terminal, or doesn't come, note it. |
| 308 | macOS | Quit, and start the browser with command P. Download `file.bin`, and click Don't Allow. Download it again. Click the bell and expand the notice. Click Open System Settings. There, turn Downloads Folder on for Mako; back in Mako, click the notice's Dismiss, and download `file.bin` again. | Don't Allow fails the download at once: its row says "Failed: Mako isn't allowed to save to Downloads.", with no Resume, and nothing is written. The bell counts one notice, "A download wasn't allowed", with no ✓, which expands to "Mako isn't allowed to save to Downloads. Allow Mako in System Settings, Privacy & Security, Files and Folders, then download again." with Open System Settings and Dismiss. The second download fails the same with no question, and its notice merges into the first, "×2". Open System Settings opens System Settings at Privacy & Security › Files and Folders, where Mako is listed. Dismiss takes the notice away. Allowed there, the next download finishes (if System Settings asks to quit Mako first, do, start it with command P's `open` part alone, and note it). |
| 309 | macOS | Quit, and start the browser with command P. Download `file.bin`, leave macOS's question unanswered, and wait two minutes. Download `file.bin` again, and click Cancel in its new row. Then answer the question with Allow. Run `ls -l ~/Downloads/file*`, and download `file.bin` once more. | After about a minute WebKit gives up on the waiting download: its row says "Failed: The download ended while macOS was asking whether Mako may save to Downloads.", and a notice, "A download ended while macOS asked", expands to "The download ended while macOS was asking whether Mako may save to Downloads. Answer macOS's question, or allow Mako in System Settings, Privacy & Security, Files and Folders, then download again.", with Open System Settings and Dismiss. The second download waits too, and Cancel makes it "Cancelled". Allow then writes neither: no new `file` in `~/Downloads`, and both rows stay as they were. The last download finishes. If the question went away when the first download failed, note it. Quit, and start the browser as usual (command L) for the next step. |
| 310 | Both | Run `mkdir -p ~/mako-ro`. In Settings › General, choose `mako-ro` as the Downloads folder. Run `chmod 555 ~/mako-ro`. Download `file.bin`. Then run `chmod 755 ~/mako-ro` and download it again. Choose `~/Downloads` as the Downloads folder again, and run `rm -r ~/mako-ro`. | With the folder unwritable, the download fails as it starts: its row says "Failed: The file couldn't be saved in the downloads folder.", never Paused, and its buttons are greyed (macOS: Pause and Resume too), since nothing was written to resume (B134). Writable again, the download finishes in `mako-ro`. Note the reason shown if it differs. |

### A known limitation

A page that navigates many times a second can cancel your own navigation away from it inside WebKit, so you may need to try again (B2). It reaches nothing it isn't allowed to.

## Left out

What the Agent's list of things to check at M5's Mac session asked that no step here checks, and why. Each item is named as that list named it.

| Item | Why it isn't a step |
|---|---|
| T3 Q37 and its round 5: on macOS, the click guard holding a press back before WebKit sees it (`guard_presses`) | Designed by reading, not built on macOS, so there is nothing to check yet. Its checks are `run.py` sections (own-anchoring 15 and 18 to 20, anchoring's frame runs, the probe's `webkit` check), which need Linux. |
| The `run.py` sections the list names elsewhere: `trust-switch-loads` part 1, the `$generichide` stand-in lists (HIDING_FILTERS, GENERICHIDE_FILTER), and the harness's `field_focus_colour` | The suite needs Linux (step 5). By hand, steps 183 to 185 check `$generichide` and a page exception with the check's own lists, step 190 the trust flip, and step 167 the field's grey. |
| DX-P4: a prompt, then a sign-in queued behind it | The test pages can't make a sign-in ask while a prompt shows: a prompt stops the page's scripts, and the test server answers at once. |
| DX-P4: the page's `focus` event order after a dialog | There is no record of the order from before DX-P4 to compare with. |
| DX-P10: the boxes' spacing in points (fields 8 pt apart, 16 pt padding) | Not something to judge by eye; steps 112 and 109 look at the layout. |
| DX-P9: Download Media | The test pages have no audio or video, and `~/mako-test` no media file to serve. |
| B63: the computer-use probe of a click after a download | It needs computer use driving the Mac. By hand, step 91 checks the second click, and says what a click with no move since the list moved means. |
| B66 through a 404 | The test server has no download that answers 404. Step 97 makes a download fail with nothing to resume from (`/gone`), and checks that the browser keeps running. |
| B53's probe: a folder dropped on the launcher, loaded and failing in WebKit | Superseded by M5 Q26: the folder is refused before WebKit is asked (steps 28 and 142). |
| B64: a resume cut short | Can't be forced by hand. |
| DX-P2: a download already paused or resuming never shows Paused again | It needs a connection cut during a resume, which can't be forced by hand; step 94 tries the nearest case. |
| T9: `e.code` for Command is "MetaLeft" | Superseded by D229: no key takes a notice away (step 25). |
| T17: the page's report comes once | A dialog's answer reaches the page as the return value of `alert`, `confirm` or `prompt`, which comes once; a second answer from the browser would be WebKit's exception, which steps 127 and 135 watch for (nothing crashes). That is the Agent's reasoning, not checked. |
| T21 part C: the compile time against `4ad87b5` | It needs a release build of an older commit, run alternately at the same load. Step 202 measures this commit only, and is optional. |
| T21 part C: the old default rule store (lists earlier builds left in the app's default `WKContentRuleListStore`) | Harmless (about 50 MB), and no sweep reaches it: whether to clear it once is a decision for later, not a check. |
| T21 part C: EasyPrivacy's `chartbeat.js` `$redirect` filter blocking as a plain block | The conversion is shared code, checked by `cargo test` (step 5); step 183 checks a `$redirect` filter in force with the check's own lists. |
| T10: a paste with hidden characters refused in the terminal | Superseded by T23: pastes go through, cleaned (steps 77 and 161). |
| Q14: a file from Finder onto the address field slides back; Q18's note for the merge | Superseded by Q10 at the merge: a file dropped on the bar opens as typed (step 27). |
| Q34: the cap of 10,000, `alert("x".repeat(1e6))`, the cap in UTF-16 units | Superseded by Q38: 2,000 characters, in shared code (step 130). |
| WR-P4 and Q7: macOS 12 aborting at its first layout | There is no macOS 12 to try; the binary declares macOS 13 (step 3). |
| B54 and B62 | Stopped, with nothing to check. |
| T23: the manual check's paste steps, which described refusals, to be rewritten | Done: steps 75 to 79 describe pastes as they now are. |
