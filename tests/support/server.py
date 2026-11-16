"""Test web server for Untitled Browser's integration checks.

Serves plain HTTP on 8080 and HTTPS on 8443 (certificate for public.test and
other.test). Every request is appended to the log file named by the first
argument as one JSON object per line: {"port", "host", "path", "cookie",
"ua", "t"} (and "method" for POST); "ua" is the request's User-Agent ("" if
it sent none).

public.test and other.test resolve to 127.0.0.1 in the test environment but
are not local addresses to the browser, so they stand in for public sites.

It listens on 127.0.0.1, or on the address in UB_TEST_BIND: the
local-network scenario runs a second copy on a local-network address
(192.168.77.1), with a certificate for that address and its test names, and
both copies append to the same log.

Block lists (M4 T10): /lists/<set>/<name> serves the file <set>/<name> from
the folder "lists" beside the log file (the run folder), as text, or 404 if
there is none. While a file <name>.hold exists beside it, the response is
held: the request is logged at once, as every request is, and answered only
once the .hold file is deleted (seen through inotify, tests/support/
waiting.py, not by polling), so a scenario decides when the browser's
download finishes. A hold that is never released ends after HOLD_LIMIT
seconds, so no thread outlives a failed run's checks for long.

M4 T11 (list updates): every list response (200) carries an ETag (a hash
of the file's bytes, so a changed file has a new one) and a Last-Modified
(the file's mtime), unless a file <name>.noetag (no ETag) or
<name>.nolastmod (no Last-Modified) exists beside it. A request whose
If-None-Match names the current ETag, or (with no If-None-Match) whose
If-Modified-Since is no earlier than the file's mtime, is answered
304 Not Modified with no body. A file <name>.status beside the list makes
the server fail instead: its text a status code (e.g. "500"), answered
with that code and no list; or "drop", the connection closed with no
answer at all (a failed connection, as the browser sees it). The log
entry of each /lists/ request also holds "inm" and "ims", the request's
If-None-Match and If-Modified-Since (null if absent), and each answer
given is appended to <set>/answers.log as one JSON object per line:
{"name", "status", "etag", "last_modified", "t"} (status "drop" for a
dropped connection).

Review round 1 of T10: /lists-redirect/<set>/<name> answers 302 to the
same list over plain HTTP (http://other.test:8080/lists/<set>/<name>), for
the check that the browser refuses a redirect from HTTPS to HTTP;
/no-content answers 204; and /beacon-page (below) keeps asking for a
listed tracker while it navigates away.

It prints "ready" once it is listening on every port, so the harness waits
for that line rather than for a time.
"""
import json
import os
import ssl
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG = sys.argv[1]
LISTS = os.path.join(os.path.dirname(os.path.abspath(LOG)), "lists")
HOLD_LIMIT = 300
BIND = os.environ.get("UB_TEST_BIND", "127.0.0.1")
CERT = sys.argv[2] if len(sys.argv) > 2 else None
KEY = sys.argv[3] if len(sys.argv) > 3 else None
lock = threading.Lock()

PIXEL = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)

# Pages served with a long-lived cookie (persist=yes) and a session cookie
# (session=yes).
COOKIE_SETTERS = {"/cookie-set", "/store-set"}

PAGES = {
    "/cookie-set": "<!doctype html><title>cookie set</title>set",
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
<iframe src="http://localhost:8080/sub/frame-local-from-public"></iframe>""",
    "/download-page": "<!doctype html><title>download</title>ok",
    # Calls window.open with no click: WebKit's own pop-up blocking applies.
    "/popup-noclick": """<!doctype html><title>popup no click</title><script>
const w = window.open('https://other.test:8443/popup-target-noclick');
fetch('/report/popup-noclick-' + (w ? 'opened' : 'refused'));
</script>""",
    # A local app (served from localhost) reaching the local network, over
    # plain HTTP and HTTPS, itself (a WebSocket too), and a public server
    # over HTTPS and plain HTTP.
    "/local-to-lan": """<!doctype html><title>local to lan</title>
<img src="http://192.168.77.1:8080/sub/lan-img-from-local">
<img src="https://printer.local:8443/sub/lan-https-from-local">
<img src="https://other.test:8443/sub/public-https-from-local-lan">
<img src="http://public.test:8080/sub/http-from-local">
<script>
fetch('http://nas:8080/sub/lan-fetch-from-local').catch(() => {});
fetch('http://localhost:8080/sub/local-own-lan-ctl').catch(() => {});
try { new WebSocket("ws://localhost:8080/sub/ws-local-own"); } catch (e) {}
</script>
<iframe src="http://localhost:8080/sub/frame-local-own"></iframe>""",
    # Calls window.close() 300 ms after it loads. Then, in a task queued
    # after the close (WebKit sends the close to the browser from a task of
    # its own, queued first), it sets its title to "close-called": the
    # browser hears of the title after the close, on the same connection,
    # so once it shows the title it has had the close and dealt with it.
    "/closer": """<!doctype html><title>closer</title><script>
addEventListener('load', () => setTimeout(() => {
  window.close();
  setTimeout(() => { document.title = 'close-called'; }, 0);
}, 300));</script>""",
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
    # Same-origin slow navigation, to watch the address field while it loads.
    "/slow-same-origin": """<!doctype html><title>slow same origin</title><script>
addEventListener('load', () => setTimeout(() => { location.href = '/slow'; }, 300));
</script>""",
    # Reports every 300 ms while it runs (to see hidden pages keep running
    # and closed ones stop).
    "/timer": """<!doctype html><title>Timer page</title><script>
let n = 0; setInterval(() => { fetch('/tick?timer=' + (n++)); }, 300);
</script>""",
    # Changes its title 20 times, the last to LATE-TITLE-SET, from 1 s to
    # 1.5 s after load, then nothing else happens.
    "/late-title": """<!doctype html><title>late-title-before</title><script>
addEventListener('load', () => setTimeout(() => {
  let n = 0; const t = setInterval(() => { document.title = ++n < 20 ? 'late-' + n : 'LATE-TITLE-SET'; if (n >= 20) clearInterval(t); }, 25);
}, 1000));
</script>""",
    # Claims a bank's address in its title; changes its address 3 s after
    # load, then its hash 3 s after that, when nothing else is happening (no
    # report, so no request can be what wakes the browser).
    "/idle-push": """<!doctype html><title>https://bank.example/login</title><script>
addEventListener('load', () => setTimeout(() => {
  history.pushState({}, '', '/idle-push/pushed');
  setTimeout(() => { location.hash = 'h2'; }, 3000);
}, 3000));
</script>""",
    # Changes its address while still loading: the inline script runs before
    # the slow image, which keeps the page loading for about 2 s. The report
    # shows the script ran and what address the page then had.
    "/load-push": """<!doctype html><title>load push</title><script>
history.replaceState({}, '', '/load-push/replaced');
fetch('/report/load-push-ran?at=' + encodeURIComponent(location.pathname));
</script>
<img src="/slow">""",
    # Changes its title to "T n" every 300 ms, and reports the same n, so a
    # hidden page's timer can be seen from the server and in its saved title.
    "/title-timer": """<!doctype html><title>T 0</title><script>
let n = 0; setInterval(() => { n++; document.title = 'T ' + n; fetch('/tick?n=' + n); }, 300);
</script>""",
    # A plain white page with nothing on it, for reading brightness.
    "/bright": """<!doctype html><title>bright</title>
<style>html, body { margin: 0; height: 100%; background: #fff; }</style>""",
    # Reports any text dropped on it.
    # Reports a drop as /report/drop?types=<its types, comma-separated>&text=<its text/plain>.
    "/drop-target": """<!doctype html><title>drop target</title>
<style>html, body { margin: 0; height: 100%; background: #dfd; }</style><script>
document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', (e) => {
  e.preventDefault();
  const dt = e.dataTransfer;
  fetch('/report/drop?' + new URLSearchParams({ types: Array.from(dt.types).join(','), text: dt.getData('text/plain') }));
});
</script>""",
    # Plain pages of one colour, so the divider's position can be read from
    # the screen: which page's colour a point shows.
    "/red": """<!doctype html><title>red</title>
<style>html, body { margin: 0; height: 100%; background: #f00; }</style>""",
    "/blue": """<!doctype html><title>blue</title>
<style>html, body { margin: 0; height: 100%; background: #00f; }</style>""",
    # Stores a value in localStorage, IndexedDB and the Cache API (and is
    # served with a long-lived and a session cookie, COOKIE_SETTERS), then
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
  // After every write it tried: the browser hears of the title after any
  // write to the clipboard, so once it shows it, any write has landed.
  document.title = 'clip-done-' + tag;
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
    # position, the microphone and the camera, on load or on a click (a button
    # fills the page; the click is reported as /report/perm-clicked), counts
    # the capture devices on load (perm-devices-<kind>-<n>), and reports each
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
  for (const [what, want] of [['mic', { audio: true }], ['cam', { video: true }]]) {
    if (navigator.mediaDevices && navigator.mediaDevices.getUserMedia)
      navigator.mediaDevices.getUserMedia(want).then((s) => { say(what + '-granted'); s.getTracks().forEach((t) => t.stop()); },
                                                    (e) => say(what + '-err-' + e.name));
    else say(what + '-noapi');
  }
}
if (navigator.mediaDevices && navigator.mediaDevices.enumerateDevices)
  navigator.mediaDevices.enumerateDevices().then((ds) => ['audioinput', 'videoinput'].forEach((k) =>
    say('devices-' + k + '-' + ds.filter((d) => d.kind === k).length)), (e) => say('devices-err-' + e.name));
else say('devices-noapi');
say('ran-secure-' + isSecureContext);
say('notif-initial-' + (typeof Notification === 'undefined' ? 'noapi' : Notification.permission));
if (when === 'click') document.getElementById('b').addEventListener('click', () => { say('clicked'); ask(); });
else ask();
</script>""",
}


# The public-to-local page: every kind of request a page makes on its own, to
# every form of local address, over HTTPS (so mixed-content blocking, WebKit's,
# can't be what refuses them), and the same kinds to a public server as the
# positive control. Paths: /sub/<kind>-<host> and /sub/ctl-<kind>. Then an
# image and a WebSocket to a public site, and an image, a WebSocket and a
# fetch to localhost, over plain HTTP, which are refused.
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


# D130: a page that changes its own address every 400 ms (history.pushState),
# so the shield's 500 ms after a change never runs out; the page's own timer.
PAGES["/trust-push"] = ("<!doctype html><title>trust push</title>push<script>"
                        "let n = 0; setInterval(() => history.pushState(null, '', '/trust-push?n=' + (++n)), 400);"
                        "</script>")

# M4 T10: a page that asks for what the test block lists list and don't
# list, from another public site (third-party, as ads and trackers are), and
# one thing on the local machine, which the local-network guard refuses
# whatever the lists say. Each request carries the page's tag
# (/blocklist-page?tag=T), so a scenario can tell one load's requests from
# another's. Once every request has settled (loaded, failed or blocked), the
# page reports /report/blocklist-settled?tag=T: every request that wasn't
# blocked reached the server before that report was sent. run.py's
# BLOCK_RESOURCES mirrors these names and paths.
BLOCK_RESOURCES = [
    ("ad-domain", "img", "https://other.test:8443/ub-ads/banner.png"),           # EasyList: ||other.test^*/ub-ads/
    ("ad-path", "img", "https://other.test:8443/sub/ub-listed-ad.png"),          # EasyList: /ub-listed-ad.
    ("tracker-script", "script", "https://other.test:8443/sub/ub-listed-tracker.js"),  # EasyPrivacy
    ("tracker-fetch", "fetch", "https://other.test:8443/sub/ub-listed-tracker.json"),  # EasyPrivacy
    ("excepted", "img", "https://other.test:8443/ub-ads/ub-excepted-banner.png"),  # EasyList's @@ exception
    ("unlisted", "img", "https://other.test:8443/sub/ub-unlisted.png"),          # in no list
    ("second", "img", "https://other.test:8443/sub/ub-second-listed.png"),       # only in the "second" lists
    ("local", "img", "https://localhost:8443/sub/ub-local-from-public.png"),     # the local-network guard
]


def blocklist_page(tag):
    from urllib.parse import quote
    q = "?tag=" + quote(tag, safe="")
    js = ["const settle = [];",
          "const el = (tag, url) => settle.push(new Promise((done) => { const e = document.createElement(tag); "
          "e.onload = e.onerror = done; e.src = url; document.body.appendChild(e); }));"]
    for _name, kind, url in BLOCK_RESOURCES:
        if kind == "fetch":
            js.append(f"settle.push(fetch({json.dumps(url + q)}).then(() => {{}}, () => {{}}));")
        else:
            js.append(f"el({json.dumps(kind)}, {json.dumps(url + q)});")
    js.append(f"Promise.all(settle).then(() => fetch({json.dumps('/report/blocklist-settled' + q)}, "
              "{ keepalive: true }));")
    return ("<!doctype html><title>blocklist page</title><body>blocklist page<script>"
            + "\n".join(js) + "</script>")


# M4 T10, review round 1: a page that keeps fetching a listed tracker and
# an unlisted image (every 100 ms, numbered, the same way, with keepalive
# so a navigation doesn't cancel them; the unlisted one is the control that
# the page's requests went on), and 300 ms after it loads reports
# /report/beacon-go?tag=T and follows a link (an anchor's click()) to `go`.
# A check reads which of its requests reached the server while the view's
# navigation was under way, and after a navigation that never commits. The
# interval belongs to the test page, not to the browser.
def beacon_page(tag, go):
    from urllib.parse import quote
    q = "?tag=" + quote(tag, safe="")
    return ("<!doctype html><title>beacon page</title><body>beacon page<script>"
            "let n = 0;"
            "setInterval(() => { n++;"
            f" fetch({json.dumps('https://other.test:8443/sub/ub-listed-tracker.json' + q)} + '&n=' + n, {{ keepalive: true }}).catch(() => {{}});"
            f" fetch({json.dumps('https://other.test:8443/sub/ub-unlisted.png' + q)} + '&n=' + n, {{ keepalive: true }}).catch(() => {{}});"
            " }, 100);"
            "setTimeout(() => {"
            f" fetch({json.dumps('/report/beacon-go' + q)}, {{ keepalive: true }}).then(() => {{"
            f" if (!{json.dumps(go)}) return;"
            " const a = document.createElement('a');"
            f" a.href = {json.dumps(go)}; document.body.appendChild(a); a.click(); }}); }}, 300);"
            "</script>")


PAGES["/public-to-local"] = "<!doctype html><title>public to local</title>\n" + "\n".join(
    [request_html(k, f"https://other.test:8443/sub/ctl-{k}") for k in REQUEST_KINDS]
    + [request_html(k, f"https://{h}:{port}/sub/{k}-{h}") for h, port in LOCAL_TARGETS for k in REQUEST_KINDS]
    + ['<img src="http://public.test:8080/sub/http-from-public">',
       '<script>try { new WebSocket("ws://public.test:8080/sub/ws-from-public"); } catch (e) {}</script>',
       '<img src="http://localhost:8080/sub/http-local-from-public">',
       '<script>try { new WebSocket("ws://localhost:8080/sub/ws-local-from-public"); } catch (e) {}</script>',
       '<script>fetch("http://localhost:8080/sub/fetch-local-from-public").catch(() => {});</script>'])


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
                "ua": self.headers.get("User-Agent", ""),
                "t": _time.time(),
            }
            if self.path.startswith("/lists/"):
                entry["inm"] = self.headers.get("If-None-Match")
                entry["ims"] = self.headers.get("If-Modified-Since")
            with lock, open(LOG, "a") as f:
                f.write(json.dumps(entry) + "\n")
            path = self.path.split("?")[0]
            if path.startswith("/lists/"):
                self._list(path[len("/lists/"):])
                return
            if path.startswith("/lists-redirect/"):
                self.send_response(302)
                self.send_header("Location", "http://other.test:8080/lists/" + path[len("/lists-redirect/"):])
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path == "/no-content":
                self.send_response(204)
                self.end_headers()
                return
            if path == "/beacon-page":
                from urllib.parse import parse_qs, urlsplit
                qs = parse_qs(urlsplit(self.path).query)
                self._send(200, "text/html", beacon_page(qs.get("tag", [""])[0], qs.get("go", [""])[0]).encode())
                return
            if path == "/blocklist-page":
                from urllib.parse import parse_qs, urlsplit
                tag = parse_qs(urlsplit(self.path).query).get("tag", [""])[0]
                self._send(200, "text/html", blocklist_page(tag).encode())
                return
            if path == "/slow":
                import time as _t
                # The subject, not a wait: /slow is a response that takes 2 s,
                # for the scenarios that act while a page is still loading.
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
                # /nav?to=<url>: navigate the top-level page to <url> after load;
                # /nav?post=1&to=<url>: submit a POST form to <url> instead.
                target = self.path.split("to=", 1)[1] if "to=" in self.path else ""
                from urllib.parse import unquote
                go = (f"location.href = {json.dumps(unquote(target))};" if "post=1" not in self.path else
                      "const f = document.createElement('form'); f.method = 'post'; "
                      f"f.action = {json.dumps(unquote(target))}; document.body.appendChild(f); f.submit();")
                body = (
                    "<!doctype html><title>nav</title><body><script>"
                    "fetch('/report/nav-ran');"
                    f"setTimeout(() => {{ {go} }}, 300);"
                    "</script>"
                )
                self._send(200, "text/html", body.encode())
            elif path == "/keys":
                # /keys?name=N: reports every key pressed in the page as
                # /key?name=N&n=<its number, from 1>&k=<key>. Two fields and
                # a link, so Tab has somewhere to go inside the page. The
                # reports are separate fetches, which can reach the server
                # out of order; the number gives the order the page saw.
                from urllib.parse import parse_qs, urlsplit
                name = parse_qs(urlsplit(self.path).query).get("name", ["?"])[0]
                body = (
                    f"<!doctype html><title>keys {name}</title><input id=a><input id=b><a href=#x>link</a><script>"
                    f"let n = 0; document.addEventListener('keydown', (e) => fetch('/key?name={name}&n=' + (++n) + '&k=' + "
                    "encodeURIComponent(e.key), { keepalive: true }));"
                    "</script>"
                )
                self._send(200, "text/html", body.encode())
            elif path in PAGES:
                headers = {}
                if path in COOKIE_SETTERS:
                    headers["Set-Cookie"] = "persist=yes; Max-Age=86400; Path=/"
                self._send(200, "text/html", PAGES[path].encode(), headers)
            elif path.startswith("/sub/"):
                self._send(200, "image/png", PIXEL)
            else:
                self._send(200, "text/html", b"<!doctype html><title>ok</title>ok")

        def _list(self, rel):
            """A block list from the run's lists folder (see the module's
            docstring), held while its .hold file exists."""
            parts = rel.split("/")
            if len(parts) != 2 or any(p in ("", ".", "..") for p in parts):
                self._send(404, "text/plain", b"no such list")
                return
            folder = os.path.join(LISTS, parts[0])
            f = os.path.join(folder, parts[1])
            hold = f + ".hold"
            if os.path.exists(hold):
                sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
                import waiting
                with waiting.Files(folder) as changes:
                    waiting.wait(lambda: not os.path.exists(hold), HOLD_LIMIT, [changes])
            status = None
            if os.path.exists(f + ".status"):
                with open(f + ".status") as fh:
                    status = fh.read().strip()
            if status == "drop":
                self._answered(folder, parts[1], "drop")
                import socket
                self.close_connection = True
                with __import__("contextlib").suppress(OSError):
                    self.connection.shutdown(socket.SHUT_RDWR)
                return
            if status:
                self._answered(folder, parts[1], int(status))
                self._send(int(status), "text/plain", b"")
                return
            try:
                with open(f, "rb") as fh:
                    body = fh.read()
                mtime = int(os.stat(f).st_mtime)
            except OSError:
                self._send(404, "text/plain", b"no such list")
                return
            import hashlib
            from email.utils import formatdate, parsedate_to_datetime
            headers = {}
            if not os.path.exists(f + ".noetag"):
                headers["ETag"] = '"' + hashlib.sha256(body).hexdigest()[:16] + '"'
            if not os.path.exists(f + ".nolastmod"):
                headers["Last-Modified"] = formatdate(mtime, usegmt=True)
            inm, ims = self.headers.get("If-None-Match"), self.headers.get("If-Modified-Since")
            fresh = False
            if inm is not None:
                tags = [t.strip().removeprefix("W/") for t in inm.split(",")]
                fresh = "ETag" in headers and (headers["ETag"] in tags or "*" in tags)
            elif ims is not None and "Last-Modified" in headers:
                try:
                    fresh = parsedate_to_datetime(ims).timestamp() >= mtime
                except (TypeError, ValueError):
                    fresh = False
            if fresh:
                self._answered(folder, parts[1], 304, headers)
                self.send_response(304)
                for k, v in headers.items():
                    self.send_header(k, v)
                self.end_headers()
                return
            self._answered(folder, parts[1], 200, headers)
            self._send(200, "text/plain; charset=utf-8", body, headers)

        def _answered(self, folder, name, status, headers=None):
            """Appends the answer given for a list to the set's answers.log."""
            import time as _time
            headers = headers or {}
            line = {"name": name, "status": status, "etag": headers.get("ETag"),
                    "last_modified": headers.get("Last-Modified"), "t": _time.time()}
            with lock, open(os.path.join(folder, "answers.log"), "a") as fh:
                fh.write(json.dumps(line) + "\n")

        def _send(self, code, ctype, body, headers=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            if self.path.split("?")[0] in COOKIE_SETTERS:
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


def server(port, tls):
    """A server bound and listening on `port` (the constructor binds and
    listens), not yet serving."""
    httpd = ThreadingHTTPServer((BIND, port), make_handler(port))
    if tls:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(CERT, KEY)
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    return httpd


servers = [server(8080, False)] + ([server(8443, True)] if CERT else [])
threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in servers]
for t in threads:
    t.start()
print("ready", flush=True)
for t in threads:
    t.join()
