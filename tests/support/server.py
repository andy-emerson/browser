"""Test web server for Untitled Browser's integration checks.

Serves plain HTTP on 8080 and HTTPS on 8443 (certificate for public.test and
other.test). Every request is appended to the log file named by the first
argument as one JSON object per line: {"port", "host", "path", "cookie",
"t"} (and "method" for POST).

public.test and other.test resolve to 127.0.0.1 in the test environment but
are not local addresses to the browser, so they stand in for public sites.

It listens on 127.0.0.1, or on the address in UB_TEST_BIND: the
local-network scenario runs a second copy on a local-network address
(192.168.77.1), with a certificate for that address and its test names, and
both copies append to the same log.
"""
import json
import os
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = sys.argv[1]
BIND = os.environ.get("UB_TEST_BIND", "127.0.0.1")
CERT = sys.argv[2] if len(sys.argv) > 2 else None
KEY = sys.argv[3] if len(sys.argv) > 3 else None
lock = threading.Lock()

PIXEL = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)

PAGES = {
    # A public page that tries everything D20 refuses for subresources.
    "/public-subresources": """<!doctype html><title>public subresources</title>
<img src="http://public.test:8080/sub/http-from-public">
<img src="http://localhost:8080/sub/local-from-public">
<img src="https://other.test:8443/sub/https-from-public">
<script>
try { new WebSocket("ws://public.test:8080/sub/ws-from-public"); } catch (e) {}
try { new WebSocket("ws://localhost:8080/sub/ws-local-from-public"); } catch (e) {}
fetch("http://localhost:8080/sub/fetch-local-from-public").catch(() => {});
// Not mixed content: only the browser's own rules can stop these.
fetch("https://localhost:8443/sub/fetch-https-local-from-public").catch(() => {});
try { new WebSocket("wss://localhost:8443/sub/wss-local-from-public"); } catch (e) {}
try { new WebSocket("wss://other.test:8443/sub/wss-from-public"); } catch (e) {}
</script>
<img src="https://localhost:8443/sub/https-local-from-public">
<img src="https://127.0.0.1:8443/sub/https-loopback-ip-from-public">""",
    # A local app making requests back to the local machine and out.
    "/local-app": """<!doctype html><title>local app</title>
<img src="http://localhost:8080/sub/local-own">
<img src="http://public.test:8080/sub/http-from-local">
<img src="https://other.test:8443/sub/https-from-local">
<script>
try { new WebSocket("ws://localhost:8080/sub/ws-local-own"); } catch (e) {}
</script>""",
    "/cookie-set": "<!doctype html><title>cookie set</title>set",
    "/cookie-check": "<!doctype html><title>cookie check</title>check",
    "/fullscreen": """<!doctype html><title>fullscreen</title>
<style>button { position: fixed; inset: 0; width: 100%; height: 100%; }</style>
<button id="b">full screen</button>
<script>
const report = (r) => fetch('/report/fullscreen-' + r);
// Asked on a click, so WebKit's user-gesture rule can't be what refuses it.
document.getElementById('b').addEventListener('click', () => {
  const el = document.documentElement;
  const request = el.requestFullscreen || el.webkitRequestFullscreen;
  if (!request || !document.fullscreenEnabled && !document.webkitFullscreenEnabled) { report('unavailable'); return; }
  Promise.resolve(request.call(el)).then(() => report('granted'), () => report('refused'));
});
</script>""",
    # Full screen (D20, D66). A click anywhere asks for full screen. The page
    # reports its load once (/report/fs-load), each click (/report/fs-click),
    # every change of state as /report/fs-state?in=0|1&w=&h= (the page's
    # viewport), every Esc it sees as /report/fs-esc, and any other key as
    # /report/fs-key?k=&in=. ?mode=keep: the page tries to keep full screen:
    # it cancels Esc (keydown, keyup and keypress, capturing, preventDefault
    # and stopImmediatePropagation) and asks for full screen again whenever
    # it leaves it, and on each Esc. ?mode=exit: 8 s after entering full
    # screen the page leaves it itself (document.exitFullscreen()), reporting
    # /report/fs-exit. The page shows a large word (PAGE) and no text about
    # Esc, so any text about Esc on the display can only be the browser's.
    "/fullscreen-keys": """<!doctype html><title>fullscreen keys</title>
<style>html, body { margin: 0; height: 100%; background: #fff; }
button { position: fixed; inset: 0; width: 100%; height: 100%; border: 0; background: #fff;
  font: bold 120px sans-serif; color: #000; }</style>
<button id="b">PAGE</button>
<script>
const mode = new URLSearchParams(location.search).get('mode');
const keep = mode === 'keep';
const report = (r) => fetch('/report/' + r, { keepalive: true }).catch(() => {});
const state = () => report('fs-state?in=' + (document.fullscreenElement ? 1 : 0)
  + '&w=' + innerWidth + '&h=' + innerHeight);
const ask = () => {
  const el = document.documentElement;
  if (!el.requestFullscreen || !document.fullscreenEnabled) { report('fs-unavailable'); return; }
  el.requestFullscreen().then(() => report('fs-granted'), (e) => report('fs-refused?why=' + encodeURIComponent(e.name)));
};
document.getElementById('b').addEventListener('click', () => { report('fs-click'); ask(); });
document.addEventListener('fullscreenchange', () => {
  state();
  if (keep && !document.fullscreenElement) ask();
  if (mode === 'exit' && document.fullscreenElement) setTimeout(() => {
    report('fs-exit');
    document.exitFullscreen();
  }, 8000);
});
document.addEventListener('fullscreenerror', () => report('fs-error'));
for (const type of ['keydown', 'keyup', 'keypress']) {
  addEventListener(type, (e) => {
    if (e.key !== 'Escape') {
      if (type === 'keydown') report('fs-key?k=' + encodeURIComponent(e.key) + '&in=' + (document.fullscreenElement ? 1 : 0));
      return;
    }
    if (type === 'keydown') report('fs-esc?in=' + (document.fullscreenElement ? 1 : 0));
    if (keep) {
      e.preventDefault();
      e.stopImmediatePropagation();
      if (type === 'keydown') ask();
    }
  }, { capture: true });
}
addEventListener('resize', () => report('fs-resize?w=' + innerWidth + '&h=' + innerHeight));
report('fs-load');
state();
</script>""",
    # Full screen asked for late (Simplify T6 review): a click is reported
    # as /report/fsd-clicked?n=<page>, and 1.5 s later (still inside
    # WebKit's allowance for a click) the page asks for full screen,
    # reporting /report/fsd-granted or /report/fsd-refused, and each change
    # of state as /report/fsd-state?in=0|1. ?n names the page in reports.
    "/fs-delayed": """<!doctype html><title>late full screen</title>
<style>html, body { margin: 0; height: 100%; background: #fff; }
button { position: fixed; inset: 0; width: 100%; height: 100%; border: 0; background: #fff;
  font: bold 120px sans-serif; color: #000; }</style>
<button id="b">LATE</button>
<script>
const n = new URLSearchParams(location.search).get('n') || '?';
const report = (r) => fetch('/report/' + r + (r.includes('?') ? '&' : '?') + 'n=' + n, { keepalive: true }).catch(() => {});
document.getElementById('b').addEventListener('click', () => {
  report('fsd-clicked');
  setTimeout(() => {
    const el = document.documentElement;
    if (!el.requestFullscreen || !document.fullscreenEnabled) { report('fsd-unavailable'); return; }
    el.requestFullscreen().then(() => report('fsd-granted'), () => report('fsd-refused'));
  }, 1500);
});
document.addEventListener('fullscreenchange', () => report('fsd-state?in=' + (document.fullscreenElement ? 1 : 0)));
document.addEventListener('fullscreenerror', () => report('fsd-error'));
</script>""",
    "/popup": """<!doctype html><title>popup</title>
<style>button { position: fixed; inset: 0; width: 100%; height: 100%; }</style>
<button id="b">open</button>
<script>
// Opened on a click, so WebKit's own pop-up blocking doesn't apply.
document.getElementById('b').addEventListener('click', () => {
  const w = window.open('https://other.test:8443/popup-target');
  fetch('/report/popup-' + (w ? 'opened' : 'refused'));
});
</script>""",
    "/frames": """<!doctype html><title>frames</title>
<iframe srcdoc="<p>srcdoc frame</p>"></iframe>
<iframe src="https://other.test:8443/sub/frame-https"></iframe>
<iframe src="data:text/html,<p>data frame</p>"></iframe>
<iframe src="http://localhost:8080/sub/frame-local-from-public"></iframe>""",
    # From a local app: a link to a public page that redirects back to localhost.
    "/link-to-public-redirect": """<!doctype html><title>local link</title><script>
addEventListener('load', () => setTimeout(() => {
  location.href = 'https://public.test:8443/redirect?to=' + encodeURIComponent('http://localhost:8080/PWNED-redirect');
}, 300));</script>""",
    # Back to a pushState entry, then the page navigates on popstate.
    # ?to=<url> names where it goes (read before the pushState drops the query).
    "/pop": """<!doctype html><title>pop</title><script>
const to = new URLSearchParams(location.search).get('to') || 'http://localhost:8080/PWNED-pop';
history.pushState({}, '', '/pop#second');
// The report shows the user's Back reached the page (a positive control).
addEventListener('popstate', () => {
  fetch('/report/popstate').finally(() => { location.href = to; });
});
</script>""",
    # Keeps navigating to ?to=<url> (default localhost) while the user loads
    # something else.
    "/racer": """<!doctype html><title>racer</title><script>
const to = new URLSearchParams(location.search).get('to') || 'http://localhost:8080/PWNED-race';
// Every 200 ms: often enough to race a 2-second load. (Every few ms, the
// attempts cancel the user's load inside WebKit; recorded as a known bug.)
setInterval(() => { location.href = to; }, 200);
</script>""",
    "/download-page": "<!doctype html><title>download</title>ok",
    # Calls window.open with no click: WebKit's own pop-up blocking applies.
    "/popup-noclick": """<!doctype html><title>popup no click</title><script>
const w = window.open('https://other.test:8443/popup-target-noclick');
fetch('/report/popup-noclick-' + (w ? 'opened' : 'refused'));
</script>""",
    # A local app (served from localhost) reaching the local network, over
    # plain HTTP and HTTPS, and a public server over HTTPS.
    "/local-to-lan": """<!doctype html><title>local to lan</title>
<img src="http://192.168.77.1:8080/sub/lan-img-from-local">
<img src="https://printer.local:8443/sub/lan-https-from-local">
<img src="https://other.test:8443/sub/public-https-from-local-lan">
<script>
fetch('http://nas:8080/sub/lan-fetch-from-local').catch(() => {});
fetch('http://localhost:8080/sub/local-own-lan-ctl').catch(() => {});
</script>""",
    "/closer": """<!doctype html><title>closer</title><script>
addEventListener('load', () => setTimeout(() => window.close(), 300));</script>""",
    "/bridge-probe": """<!doctype html><title>bridge probe</title><script>
const kinds = [typeof window.ipc, typeof (window.webkit && window.webkit.messageHandlers),
  typeof window.chrome_ipc, typeof window.__TAURI__].join('-');
fetch('/report/bridge-' + kinds);
</script>""",
    # From a local app: a link to a public page whose own script, once it has
    # committed, tries to reach localhost.
    "/link-to-public-js": """<!doctype html><title>local link</title><script>
addEventListener('load', () => setTimeout(() => { location.href = 'https://public.test:8443/js-to-local'; }, 300));
</script>""",
    # A public page whose script, the moment it commits, makes its own
    # requests to localhost (and one public one, as a control).
    "/js-to-local": """<!doctype html><title>js to local</title><script>
fetch('https://other.test:8443/report/js-to-local-ran').catch(() => {});
fetch('http://localhost:8080/PWNED-js').catch(() => {});
new Image().src = 'https://localhost:8443/PWNED-js-img';
</script>""",
    # A local app with frames, then a link to its own page.
    "/local-with-frames": """<!doctype html><title>local frames</title>
<iframe srcdoc="<p>x</p>"></iframe>
<iframe src="https://other.test:8443/sub/embed"></iframe>
<script>addEventListener('load', () => setTimeout(() => { location.href = '/local-own-next'; }, 600));</script>""",
    # Keeps submitting a POST form to the local app.
    "/post-racer": """<!doctype html><title>post racer</title>
<form id="f" method="post" action="http://localhost:8080/PWNED-post"><input name="a" value="1"></form>
<script>history.pushState({}, '', '/post-racer#2');
setInterval(() => document.getElementById('f').submit(), 100);</script>""",
    # Same-origin slow navigation, to watch the address field while it loads.
    "/slow-same-origin": """<!doctype html><title>slow same origin</title><script>
addEventListener('load', () => setTimeout(() => { location.href = '/slow'; }, 300));
</script>""",
    # Reports every 300 ms while it runs (to see hidden pages keep running
    # and closed ones stop).
    "/timer": """<!doctype html><title>Timer page</title><script>
let n = 0; setInterval(() => { fetch('/tick?n=' + (n++)); }, 300);
</script>""",
    # Changes its title 50 times in about 2.5 s (none of the changes is saved
    # until the user acts or the browser quits).
    "/title-flood": """<!doctype html><title>Title 0</title><script>
let n = 0; const t = setInterval(() => { document.title = 'Title ' + (++n); if (n >= 50) clearInterval(t); }, 50);
</script>""",
    # Changes its title once, 1.5 s after load, when nothing else is happening.
    "/late-title": """<!doctype html><title>late-title-before</title><script>
addEventListener('load', () => setTimeout(() => { document.title = 'LATE-TITLE-SET'; }, 1500));
</script>""",
    # Changes its address 3 s after load, when nothing else is happening.
    "/idle-push": """<!doctype html><title>idle push</title><script>
addEventListener('load', () => setTimeout(() => history.pushState({}, '', '/idle-push/pushed'), 3000));
</script>""",
    # Changes its address while still loading: the inline script runs before
    # the slow image, which keeps the page loading for about 2 s. The report
    # shows the script ran and what address the page then had.
    "/load-push": """<!doctype html><title>load push</title><script>
history.replaceState({}, '', '/load-push/replaced');
fetch('/report/load-push-ran?at=' + encodeURIComponent(location.pathname));
</script>
<img src="/slow">""",
    # Changes its hash 3 s after load, when nothing else is happening (no
    # report, so no request can be what wakes the browser).
    "/idle-hash": """<!doctype html><title>idle hash</title><script>
addEventListener('load', () => setTimeout(() => { location.hash = 'h2'; }, 3000));
</script>""",
    # Changes its title to "T n" every 300 ms, and reports the same n, so a
    # hidden page's timer can be seen from the server and in its saved title.
    "/title-timer": """<!doctype html><title>T 0</title><script>
let n = 0; setInterval(() => { n++; document.title = 'T ' + n; fetch('/tick?n=' + n); }, 300);
</script>""",
    # A plain white page with nothing on it, for reading brightness.
    "/bright": """<!doctype html><title>bright</title>
<style>html, body { margin: 0; height: 100%; background: #fff; }</style>""",
    # Reports any text dropped on it.
    "/drop-target": """<!doctype html><title>drop target</title>
<style>html, body { margin: 0; height: 100%; background: #dfd; }</style><script>
document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', (e) => {
  e.preventDefault();
  fetch('/report/drop?text=' + encodeURIComponent(e.dataTransfer.getData('text/plain')));
});
</script>""",
    "/title-spoof": """<!doctype html><title>https://bank.example/login</title>
<script>
// After load, so only the browser's polling can notice it.
addEventListener('load', () => setTimeout(() => history.pushState({}, '', '/title-spoof/pushed'), 800));
</script>""",
    # Plain pages of one colour, so the divider's position can be read from
    # the screen: which page's colour a point shows.
    "/red": """<!doctype html><title>red</title>
<style>html, body { margin: 0; height: 100%; background: #f00; }</style>""",
    "/blue": """<!doctype html><title>blue</title>
<style>html, body { margin: 0; height: 100%; background: #00f; }</style>""",
    # Stores a value in localStorage, IndexedDB and the Cache API, then
    # visits /store-check?same in the same page, which reads them back.
    "/store-set": """<!doctype html><title>store set</title><script>
localStorage.setItem('k', 'v-ls');
const r = indexedDB.open('db', 1);
r.onupgradeneeded = () => r.result.createObjectStore('s');
r.onsuccess = () => {
  const tx = r.result.transaction('s', 'readwrite');
  tx.objectStore('s').put('v-idb', 'k');
  tx.oncomplete = async () => {
    try { const c = await caches.open('c'); await c.put('/cached', new Response('v-cache')); } catch (e) {}
    r.result.close();
    location.href = '/store-check?same';
  };
};
</script>""",
    # Reports what it finds in the three stores, as
    # /report/store?at=<its query>&ls=..&idb=..&cache=.. (empty for nothing).
    "/store-check": """<!doctype html><title>store check</title><script>
(async () => {
  const ls = localStorage.getItem('k') || '';
  const idb = await new Promise((res) => {
    try {
      const r = indexedDB.open('db', 1);
      r.onupgradeneeded = () => r.result.createObjectStore('s');
      r.onerror = () => res('error');
      r.onsuccess = () => {
        try {
          const g = r.result.transaction('s').objectStore('s').get('k');
          g.onsuccess = () => res(g.result || '');
          g.onerror = () => res('error');
        } catch (e) { res('error'); }
      };
    } catch (e) { res('error'); }
  });
  let cache = '';
  try { const m = await (await caches.open('c')).match('/cached'); cache = m ? await m.text() : ''; }
  catch (e) { cache = 'unavailable'; }
  const q = new URLSearchParams({ at: location.search.slice(1), ls, idb, cache });
  fetch('/report/store?' + q);
})();
</script>""",
    # M5, upload: a file input that fills the page, so a click anywhere opens
    # the file chooser. The click is reported (/report/upload-clicked), and
    # the chosen file as /report/upload?name=..&size=..&text=<its first 40
    # characters>, or /report/upload-none for none.
    "/upload": """<!doctype html><title>upload</title>
<style>html, body { margin: 0; height: 100%; } input { position: fixed; inset: 0; width: 100%; height: 100%; font-size: 40px; }</style>
<input type="file" id="f"><script>
const report = (s) => fetch('/report/' + s, { keepalive: true }).catch(() => {});
const f = document.getElementById('f');
f.addEventListener('click', () => report('upload-clicked'));
f.addEventListener('change', async () => {
  const file = f.files[0];
  if (!file) { report('upload-none'); return; }
  const text = (await file.text()).slice(0, 40);
  report('upload?' + new URLSearchParams({ name: file.name, size: file.size, text }));
});
</script>""",
    # M5, clipboard: /clip?do=<ops>&when=click|load. <ops> is a comma list
    # of write (navigator.clipboard.writeText('clip-write-<tag>')), exec (select
    # the text "selected-by-exec-<tag>" and execCommand('copy')), read
    # (navigator.clipboard.readText()) and paste (execCommand('paste') into an
    # empty, focused textarea). when=click: a button fills the page and the
    # ops run on its click (tag "click"; the click is reported first as
    # /report/clip-clicked). when=load: they run on load (tag "load") and again
    # 1.5 s later on a timer (tag "timer"), with no click. when=synthetic: 2 s
    # after load the page's own script calls button.click() (tag "synthetic"),
    # a click event that is not a user gesture. The page reports
    # that its script ran (/report/clip-ran?..) and each op's outcome as
    # /report/clip-result?tag=..&op=..&r=<ok|false|true|err:<name>|noapi>&text=..
    "/clip": """<!doctype html><title>clip</title>
<style>html, body { margin: 0; height: 100%; } button { position: fixed; inset: 0; width: 100%; height: 100%; font-size: 40px; }
#t { position: fixed; left: 0; top: 0; width: 10px; height: 10px; }</style>
<p id="sel">selected-by-exec</p><button id="b">clip</button><textarea id="t"></textarea><script>
const report = (s) => fetch('/report/' + s, { keepalive: true }).catch(() => {});
const q = new URLSearchParams(location.search);
const ops = (q.get('do') || 'write').split(',');
const when = q.get('when') || 'click';
const result = (tag, op, r, text) => report('clip-result?' + new URLSearchParams({ tag, op, r, text: text || '' }));
async function run(tag) {
  for (const op of ops) {
    if (op === 'write') {
      if (!navigator.clipboard) { result(tag, op, 'noapi'); continue; }
      try { await navigator.clipboard.writeText('clip-write-' + tag); result(tag, op, 'ok'); }
      catch (e) { result(tag, op, 'err:' + e.name); }
    } else if (op === 'exec') {
      const p = document.getElementById('sel');
      p.textContent = 'selected-by-exec-' + tag;
      const r = document.createRange(); r.selectNodeContents(p);
      getSelection().removeAllRanges(); getSelection().addRange(r);
      let ok; try { ok = String(document.execCommand('copy')); } catch (e) { ok = 'err:' + e.name; }
      result(tag, op, ok);
    } else if (op === 'read') {
      if (!navigator.clipboard) { result(tag, op, 'noapi'); continue; }
      try { const t = await navigator.clipboard.readText(); result(tag, op, 'ok', t); }
      catch (e) { result(tag, op, 'err:' + e.name); }
    } else if (op === 'paste') {
      const t = document.getElementById('t'); t.value = ''; t.focus();
      let ok; try { ok = String(document.execCommand('paste')); } catch (e) { ok = 'err:' + e.name; }
      result(tag, op, ok, t.value);
    }
  }
}
report('clip-ran?' + new URLSearchParams({ do: ops.join(','), when, secure: isSecureContext, api: typeof navigator.clipboard }));
const b = document.getElementById('b');
if (when === 'load') { run('load'); setTimeout(() => run('timer'), 1500); }
else if (when === 'synthetic') {
  // The page clicks its own button from a timer: a click event, but not a
  // user gesture. The handler's run is reported as /report/clip-synthetic-click.
  b.addEventListener('click', (e) => { report('clip-synthetic-click?trusted=' + e.isTrusted); run('synthetic'); });
  setTimeout(() => b.click(), 2000);
}
else b.addEventListener('click', () => { report('clip-clicked'); run('click'); });
</script>""",
    # M5, permissions: /perm?when=load|click asks for notifications, the
    # position and the microphone, on load or on a click (a button fills the
    # page; the click is reported as /report/perm-clicked), and reports each
    # answer as /report/perm-<what>-<answer> (the first, perm-ran-secure-<bool>,
    # shows the script ran).
    "/perm": """<!doctype html><title>perm</title>
<style>html, body { margin: 0; height: 100%; } button { position: fixed; inset: 0; width: 100%; height: 100%; font-size: 40px; }</style>
<button id="b">ask</button><script>
const report = (s) => fetch('/report/' + s, { keepalive: true }).catch(() => {});
const say = (s) => report('perm-' + s);
const when = new URLSearchParams(location.search).get('when') || 'load';
function ask() {
  if (typeof Notification !== 'undefined')
    Promise.resolve(Notification.requestPermission()).then((r) => say('notif-' + r), (e) => say('notif-err-' + e.name));
  else say('notif-noapi');
  if (navigator.geolocation)
    navigator.geolocation.getCurrentPosition(() => say('geo-granted'), (e) => say('geo-err-' + e.code), { timeout: 8000 });
  else say('geo-noapi');
  if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia)
    navigator.mediaDevices.getUserMedia({ audio: true }).then(() => say('mic-granted'), (e) => say('mic-err-' + e.name));
  else say('mic-noapi');
}
say('ran-secure-' + isSecureContext);
say('notif-initial-' + (typeof Notification === 'undefined' ? 'noapi' : Notification.permission));
if (when === 'click') document.getElementById('b').addEventListener('click', () => { say('clicked'); ask(); });
else ask();
</script>""",
    # M5, drops onto a page: reports the first drag over it
    # (/report/page-dragenter) and a drop as
    # /report/page-drop?types=<its types, comma-separated>&text=<its text/plain>.
    "/page-drop": """<!doctype html><title>page drop</title>
<style>html, body { margin: 0; height: 100%; background: #dfd; }</style><script>
const report = (s) => fetch('/report/' + s, { keepalive: true }).catch(() => {});
let entered = false;
document.addEventListener('dragenter', () => { if (!entered) { entered = true; report('page-dragenter'); } });
document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', (e) => {
  e.preventDefault();
  const dt = e.dataTransfer;
  report('page-drop?' + new URLSearchParams({ types: Array.from(dt.types).join(','), text: dt.getData('text/plain') }));
});
</script>""",
}


# The public-to-local page: every kind of request a page makes on its own, to
# every form of local address, over HTTPS (so mixed-content blocking, WebKit's,
# can't be what refuses them), and the same kinds to a public server as the
# positive control. Paths: /sub/<kind>-<host> and /sub/ctl-<kind>.
LOCAL_TARGETS = [("localhost", 8443), ("127.0.0.1", 8443), ("192.168.77.1", 8443), ("nas", 8443),
                 ("printer.local", 8443), ("router.lan", 8443), ("svc.internal", 8443), ("box.home.arpa", 8443)]
REQUEST_KINDS = ["img", "script", "fetch", "iframe", "wss"]


def request_html(kind, url):
    if kind == "img":
        return f'<img src="{url}">'
    if kind == "script":
        return f'<script src="{url}"></script>'
    if kind == "iframe":
        return f'<iframe src="{url}"></iframe>'
    if kind == "fetch":
        return f"<script>fetch({json.dumps(url)}).catch(() => {{}});</script>"
    ws = "wss" + url[len("https"):]
    return f"<script>try {{ new WebSocket({json.dumps(ws)}); }} catch (e) {{}}</script>"


PAGES["/public-to-local"] = "<!doctype html><title>public to local</title>\n" + "\n".join(
    [request_html(k, f"https://other.test:8443/sub/ctl-{k}") for k in REQUEST_KINDS]
    + [request_html(k, f"https://{h}:{port}/sub/{k}-{h}") for h, port in LOCAL_TARGETS for k in REQUEST_KINDS])


def pdf_bytes():
    """A one-page PDF whose page is filled with red, so a displayed PDF can
    be told from a blank view by its pixels."""
    content = b"1 0 0 rg 0 0 612 792 re f"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << >> >>",
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream"]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % off for off in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    return bytes(out)


def make_handler(port):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            import time as _time
            entry = {
                "port": port,
                "host": self.headers.get("Host", ""),
                "path": self.path,
                "cookie": self.headers.get("Cookie", ""),
                "t": _time.time(),
            }
            with lock, open(LOG, "a") as f:
                f.write(json.dumps(entry) + "\n")
            path = self.path.split("?")[0]
            if path == "/slow":
                import time as _t
                _t.sleep(2)
            if path == "/download":
                body = b"[Desktop Entry]\nType=Application\nExec=true\n"
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", "attachment; filename=evil.desktop")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/doc.pdf":
                self._send(200, "application/pdf", pdf_bytes())
                return
            if path == "/link":
                # /link?to=<url>: one link to <url> that fills the window, so
                # a click anywhere on the page follows it. The click is
                # reported first (a positive control that the click landed).
                from urllib.parse import parse_qs, urlsplit
                import html
                to = parse_qs(urlsplit(self.path).query).get("to", [""])[0]
                body = (
                    "<!doctype html><title>link</title>"
                    "<style>a { position: fixed; inset: 0; display: block; background: #eef; }</style>"
                    f'<a id="a" href="{html.escape(to, quote=True)}">link</a><script>'
                    "document.getElementById('a').addEventListener('click', () => "
                    "fetch('/report/link-clicked', { keepalive: true }));"
                    "</script>"
                )
                self._send(200, "text/html", body.encode())
                return
            if path.startswith("/redirect"):
                from urllib.parse import unquote
                target = unquote(self.path.split("to=", 1)[1]) if "to=" in self.path else "/"
                self.send_response(302)
                self.send_header("Location", target)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path.startswith("/nav"):
                # /nav?to=<url>: navigate the top-level page to <url> after load.
                target = self.path.split("to=", 1)[1] if "to=" in self.path else ""
                from urllib.parse import unquote
                body = (
                    "<!doctype html><title>nav</title><script>"
                    "fetch('/report/nav-ran');"
                    f"setTimeout(() => {{ location.href = {json.dumps(unquote(target))}; }}, 300);"
                    "</script>"
                )
                self._send(200, "text/html", body.encode())
            elif path == "/keys":
                # /keys?name=N: reports every key pressed in the page as
                # /key?name=N&k=<key>. Two fields and a link, so Tab has
                # somewhere to go inside the page.
                from urllib.parse import parse_qs, urlsplit
                name = parse_qs(urlsplit(self.path).query).get("name", ["?"])[0]
                body = (
                    f"<!doctype html><title>keys {name}</title><input id=a><input id=b><a href=#x>link</a><script>"
                    f"document.addEventListener('keydown', (e) => fetch('/key?name={name}&k=' + "
                    "encodeURIComponent(e.key), { keepalive: true }));"
                    "</script>"
                )
                self._send(200, "text/html", body.encode())
            elif self.path == "/cookie-set?then=check":
                # Sets both cookies, then visits /cookie-check in the same session.
                body = (b"<!doctype html><title>cookie set</title><script>addEventListener('load', () => "
                        b"setTimeout(() => { location.href = '/cookie-check?same-session'; }, 300));</script>")
                self._send(200, "text/html", body, {"Set-Cookie": "persist=yes; Max-Age=86400; Path=/"})
            elif path in PAGES:
                headers = {}
                if path == "/cookie-set":
                    headers["Set-Cookie"] = "persist=yes; Max-Age=86400; Path=/"
                self._send(200, "text/html", PAGES[path].encode(), headers)
                if path == "/cookie-set":
                    pass
            elif path.startswith("/sub/"):
                self._send(200, "image/png", PIXEL)
            else:
                self._send(200, "text/html", b"<!doctype html><title>ok</title>ok")

        def _send(self, code, ctype, body, headers=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            if self.path.split("?")[0] == "/cookie-set":
                self.send_header("Set-Cookie", "session=yes; Path=/")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0") or 0)
            self.rfile.read(length)
            entry = {"port": port, "host": self.headers.get("Host", ""), "path": self.path,
                     "cookie": self.headers.get("Cookie", ""), "method": "POST", "t": __import__("time").time()}
            with lock, open(LOG, "a") as f:
                f.write(json.dumps(entry) + "\n")
            self._send(200, "text/html", b"<!doctype html><title>posted</title>posted")

    return Handler


def serve(port, tls):
    httpd = ThreadingHTTPServer((BIND, port), make_handler(port))
    if tls:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(CERT, KEY)
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    httpd.serve_forever()


threads = [threading.Thread(target=serve, args=(8080, False), daemon=True)]
if CERT:
    threads.append(threading.Thread(target=serve, args=(8443, True), daemon=True))
for t in threads:
    t.start()
for t in threads:
    t.join()
