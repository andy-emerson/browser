"""Test web server for Untitled Browser's integration checks.

Serves plain HTTP on 8080 and HTTPS on 8443 (certificate for public.test and
other.test). Every request is appended to the log file named by the first
argument as one JSON object per line: {"port", "host", "path", "cookie",
"auth", "t"} (and "method" for POST); "auth" is the Authorization header.

public.test and other.test resolve to 127.0.0.1 in the test environment but
are not local addresses to the browser, so they stand in for public sites.

It listens on 127.0.0.1, or on the address in UB_TEST_BIND: the
local-network scenario runs a second copy on a local-network address
(192.168.77.1), with a certificate for that address and its test names, and
both copies append to the same log.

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
BIND = os.environ.get("UB_TEST_BIND", "127.0.0.1")
CERT = sys.argv[2] if len(sys.argv) > 2 else None
KEY = sys.argv[3] if len(sys.argv) > 3 else None
lock = threading.Lock()

PIXEL = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)



def solid_png(size, rgb):
    """An opaque PNG of one colour, `size` px square, for an image a person
    could see and drag (the drag-out page)."""
    import struct
    import zlib

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = b"".join(b"\x00" + bytes(rgb) * size for _ in range(size))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


# Pages served with a long-lived cookie (persist=yes) and a session cookie
# (session=yes).
COOKIE_SETTERS = {"/cookie-set", "/store-set", "/signin-opener"}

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
    # M4 T3 (D105). The other ways a page can try to open a new page with no
    # click: window.open with noopener, and the page's own click() on a
    # target=_blank link (an untrusted click, not a user gesture). Each
    # target is a page no other test asks for.
    "/popup-noclick-more": """<!doctype html><title>popup no click, more</title>
<a id="a" href="https://other.test:8443/popup-target-noclick-blank" target="_blank">blank</a><script>
const w = window.open('https://other.test:8443/popup-target-noclick-noopener', '_blank', 'noopener');
fetch('/report/popup-noclick-noopener-' + (w ? 'handle' : 'null'));
document.getElementById('a').click();
fetch('/report/popup-noclick-blank-clicked');
</script>""",
    # M4 T3 (D105): a sign-in window. The opener (served with a long-lived
    # and a session cookie, COOKIE_SETTERS) stores a value in localStorage,
    # and on a click anywhere opens /signin-popup, same origin, keeping its
    # link (no noopener). It reports what window.open gave, and every
    # message it receives, with the sender's origin.
    "/signin-opener": """<!doctype html><title>signin opener</title>
<style>button { position: fixed; inset: 0; width: 100%; height: 100%; }</style>
<button id="b">sign in</button>
<script>
localStorage.setItem('who', 'opener');
window.addEventListener('message', (e) =>
  fetch('/report/opener-got?' + new URLSearchParams({ data: String(e.data), origin: e.origin })));
document.getElementById('b').addEventListener('click', () => {
  const w = window.open('/signin-popup');
  fetch('/report/signin-open-' + (w ? 'handle' : 'null'));
});
</script>""",
    # The sign-in window: reports whether it has its opener and what it
    # finds in localStorage (the opener's value if the two share a store),
    # posts its result to its opener, and closes itself once its report
    # has been sent.
    "/signin-popup": """<!doctype html><title>signin popup</title><script>
const has = window.opener ? 1 : 0;
fetch('/report/signin-popup?' + new URLSearchParams({ opener: has, ls: localStorage.getItem('who') || '' }))
  .finally(() => {
    if (window.opener) window.opener.postMessage('signed-in', '*');
    fetch('/report/signin-posted').finally(() => window.close());
  });
</script>""",
    # M4 T3 (D113): a page that closes itself as it loads, once its report
    # has been sent. It is the first page its view loads, so it may (the
    # HTML standard's "script-closable": a history of one document).
    "/close-self": """<!doctype html><title>close self</title><script>
fetch('/report/close-self').finally(() => window.close());
</script>""",
    # M4 T3 (D105): opens a new page with noopener on a click anywhere; the
    # target reports whether it has an opener (/opener-check).
    "/open-noopener": """<!doctype html><title>open noopener</title>
<style>button { position: fixed; inset: 0; width: 100%; height: 100%; }</style>
<button id="b">open</button>
<script>
document.getElementById('b').addEventListener('click', () => {
  const w = window.open('https://other.test:8443/opener-check?name=noopener', '_blank', 'noopener');
  fetch('/report/noopener-open-' + (w ? 'handle' : 'null'));
});
</script>""",
    # Reports whether the page has an opener, as
    # /report/opener-check?name=<its name>&opener=0|1.
    "/opener-check": """<!doctype html><title>opener check</title><script>
fetch('/report/opener-check?' + new URLSearchParams({
  name: new URLSearchParams(location.search).get('name') || '', opener: window.opener ? 1 : 0 }));
</script>""",
    # M4 T3 (D105): the page's dialogs. /dialogs?kind=alert|confirm|prompt
    # fills the window with one colour (#0c0) and, on a click anywhere,
    # reports the click and, during the click, shows that dialog and reports what it
    # returned once it is answered, as
    # /report/dialog?kind=..&r=<the result: "undefined" for alert, "true" or
    # "false" for confirm, the text or "null" for prompt>. With &on=load it
    # shows the dialog as the page loads instead, with no click.
    "/dialogs": """<!doctype html><title>dialogs</title>
<style>html, body { margin: 0; height: 100%; background: #0c0; }
button { position: fixed; inset: 0; width: 100%; height: 100%; background: #0c0; border: 0; }</style>
<button id="b"></button>
<script>
const q = new URLSearchParams(location.search);
const kind = q.get('kind');
const ask = () => {
  const r = kind === 'alert' ? alert('ub-alert') : kind === 'confirm' ? confirm('ub-confirm') : prompt('ub-prompt', '');
  fetch('/report/dialog?' + new URLSearchParams({ kind, r: String(r) }));
};
document.getElementById('b').addEventListener('click', () => {
  fetch('/report/dialog-clicked?' + new URLSearchParams({ kind }), { keepalive: true });
  ask();
});
if (q.get('on') === 'load') addEventListener('load', ask);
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
    # A drop zone, with its own link at the top left to the address the
    # tests drag as a link: reports a drop as /report/drop?types=<its types,
    # comma-separated>&text=<its text/plain>&files=<each dropped file as
    # name:size, comma-separated>.
    "/drop-target": """<!doctype html><title>drop target</title>
<style>html, body { margin: 0; height: 100%; background: #dfd; }
#l { position: fixed; left: 0; top: 0; width: 200px; height: 60px; display: block; }</style>
<a id="l" href="https://example.invalid/outside">its own link</a><script>
document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', (e) => {
  e.preventDefault();
  const dt = e.dataTransfer;
  fetch('/report/drop?' + new URLSearchParams({ types: Array.from(dt.types).join(','), text: dt.getData('text/plain'),
    files: Array.from(dt.files).map((f) => f.name + ':' + f.size).join(',') }));
});
</script>""",
    # Three links a page offers to drag, for M4 T4 (D147), as a page's
    # script can (text/uri-list and text/plain), at the page's bottom left,
    # 60 px each: a file: address 180-120 px above the bottom, a data:
    # address under it, and a blob: address (one the page made) in the last
    # 60 px. (WebKit starts no drag of an <a href="file:..."> on a web page,
    # so a page's script is the way a page offers one.)
    "/drag-links": """<!doctype html><title>drag links</title>
<style>html, body { margin: 0; height: 100%; background: #eef; }
div { position: fixed; left: 0; width: 300px; height: 60px; line-height: 60px; }
#f { bottom: 120px; } #d { bottom: 60px; } #b { bottom: 0; }</style>
<div id="f" draggable="true">a file link</div><div id="d" draggable="true">a data link</div>
<div id="b" draggable="true">a blob link</div><script>
const blob = URL.createObjectURL(new Blob(["<title>made</title>"], { type: "text/html" }));
for (const [id, uri] of [["f", "file:///etc/hostname"], ["d", "data:text/html,dropped"], ["b", blob]]) {
  document.getElementById(id).addEventListener("dragstart", (e) => {
    e.dataTransfer.setData("text/uri-list", uri);
    e.dataTransfer.setData("text/plain", uri);
  });
}
</script>""",
    # A page that doesn't take drops but reacts to one, for M4 T4 (D144):
    # it lets drops be dispatched to it (dragover cancelled), and its drop
    # handler, without cancelling the drop, adds an iframe of /bright, whose
    # navigation comes before WebKit's own load of what was dropped.
    "/drop-frame": """<!doctype html><title>drop frame</title>
<style>html, body { margin: 0; height: 100%; background: #ffd; }</style><script>
document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', () => {
  const f = document.createElement('iframe');
  f.src = '/bright';
  document.body.append(f);
});
</script>""",
    # A page that takes no drops (no drag or drop listener), for M4 T4
    # (D97, D144): text dropped on it does nothing, and the navigation
    # WebKit asks for to a link or file dropped on it is refused, for that
    # address only.
    "/drop-none": """<!doctype html><title>drop none</title>
<style>html, body { margin: 0; height: 100%; background: #fdd; }</style>""",
    # Things to drag out of a page (M4 T6, D99), each 300x80 or 120x120 at a
    # fixed place: a text the page keeps selected (selected again after
    # each drag, so a drag of it is WebKit's own drag of a selection), a
    # link, and an image (/dragged-out.png, opaque). The page reports when its image has loaded
    # (/report/dragout-ready), each drag's start as
    # /report/dragout-start?id=, and its end as
    # /report/dragout-end?id=&effect=<the drop effect WebKit gives the page>.
    "/drag-out": """<!doctype html><title>drag out</title>
<style>html, body { margin: 0; height: 100%; background: #eef; font: 24px sans-serif; }
#t, #l { position: absolute; left: 20px; width: 300px; height: 80px; line-height: 80px; display: block; }
#t { top: 20px; } #l { top: 150px; } #i { position: absolute; left: 20px; top: 280px; width: 120px; height: 120px; }
</style>
<div id="t">dragged-out-text</div>
<a id="l" href="https://example.invalid/dragged-out-link">dragged out link</a>
<img id="i" src="/dragged-out.png">
<script>
const select = () => {
  const s = getSelection(), r = document.createRange();
  r.selectNodeContents(document.getElementById('t'));
  s.removeAllRanges(); s.addRange(r);
};
const idOf = (n) => (n.nodeType === Node.TEXT_NODE ? n.parentNode : n).id;
select();
document.addEventListener('dragstart', (e) => fetch('/report/dragout-start?' + new URLSearchParams({ id: idOf(e.target) })));
document.addEventListener('dragend', (e) => {
  fetch('/report/dragout-end?' + new URLSearchParams({ id: idOf(e.target), effect: e.dataTransfer.dropEffect }));
  select();
});
const img = document.getElementById('i');
(img.complete ? Promise.resolve() : new Promise((ok) => img.addEventListener('load', ok))).then(() => fetch('/report/dragout-ready'));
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
    # a click event that is not a user gesture. when=key: the ops run on the
    # first key pressed in the page (tag "key"; the key is reported first as
    # /report/clip-key?key=..&trusted=..), with no click. The page reports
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
else if (when === 'key') {
  document.addEventListener('keydown', (e) => {
    report('clip-key?' + new URLSearchParams({ key: e.key, trusted: e.isTrusted }));
    run('key');
  }, { once: true });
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


def noise(size):
    """`size` bytes that don't compress, the same every time: SHA-256 of
    each counter in turn."""
    import hashlib
    return b"".join(hashlib.sha256(str(i).encode()).digest() for i in range(size // 32 + 1))[:size]


_gates = {}
_gates_lock = threading.Lock()


def download_gate(name):
    """The event a /dl/slow response with this gate waits on, set by
    /dl/release with the same gate."""
    with _gates_lock:
        return _gates.setdefault(name, threading.Event())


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
                "auth": self.headers.get("Authorization", ""),
                "t": _time.time(),
            }
            with lock, open(LOG, "a") as f:
                f.write(json.dumps(entry) + "\n")
            path = self.path.split("?")[0]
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
            if path.startswith("/dl/"):
                self._download(path)
                return
            if path == "/auth":
                # M4 T3 (D105): a page behind HTTP Basic authentication, the
                # browser's sign-in box. Without the right credentials
                # (user "ub-user", password "ub-pass") it answers 401 and
                # asks for them; with them, a page. The log's "auth" field
                # holds what the browser sent.
                import base64
                want = "Basic " + base64.b64encode(b"ub-user:ub-pass").decode()
                if self.headers.get("Authorization", "") == want:
                    self._send(200, "text/html", b"<!doctype html><title>auth ok</title>signed in")
                else:
                    self._send(401, "text/html", b"<!doctype html><title>auth</title>no",
                               {"WWW-Authenticate": 'Basic realm="ub-test"'})
                return
            if path == "/dragged-out.png":
                self._send(200, "image/png", solid_png(120, (200, 60, 30)))
                return
            if path == "/doc.pdf":
                self._send(200, "application/pdf", pdf_bytes())
                return
            if path == "/link":
                # /link?to=<url>: one link to <url> that fills the window, so
                # a click anywhere on the page follows it. The click is
                # reported first (a positive control that the click landed).
                # &target=<name> gives the link that target (M4 T3:
                # target=_blank, which browsers open with noopener).
                from urllib.parse import parse_qs, urlsplit
                import html
                q = parse_qs(urlsplit(self.path).query)
                to = q.get("to", [""])[0]
                target = q.get("target", [""])[0]
                tattr = f' target="{html.escape(target, quote=True)}"' if target else ""
                body = (
                    "<!doctype html><title>link</title>"
                    "<style>a { position: fixed; inset: 0; display: block; background: #eef; }</style>"
                    f'<a id="a" href="{html.escape(to, quote=True)}"{tattr}>link</a><script>'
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

        def _download(self, path):
            """The downloads scenario's files (M4 T2, D94, D101, D104). The
            query names each: `name`, the file name the response suggests,
            sent as it is (`filename="<name>"`), or, with `star=1`, in the
            encoded form (`filename*=UTF-8''<name, percent-encoded>`), so a
            hostile name can be sent either way; `size`, its length in
            bytes; `fill`, the text its body repeats, so each file's content
            tells it from the others.

            /dl/file      the whole file at once.
            /dl/slow      `first` bytes, then nothing more until the harness
                          asks for /dl/release?gate=<gate>, then the rest: a
                          download caught part way, for its progress and
                          for cancelling it. When the response is over
                          (written whole, or cut off because the browser
                          closed the connection), the server logs
                          /dl/ended?gate=<gate>&ok=<1|0> as if asked for it,
                          so the harness can wait for that.
            /dl/broken    `first` bytes of the promised `size`, then the
                          connection is closed: a download that fails.
            /dl/gzip      the file gzip-compressed, sent with
                          Content-Encoding: gzip and the compressed length
                          as its Content-Length; with `cut=1`, only the
                          first half of the compressed bytes, then the
                          connection is closed (D128). With `noise=1` the
                          file is `noise(size)` instead of `fill` repeated:
                          bytes that don't compress, so the compressed
                          length is larger than the file.
            /dl/trickle   1024 bytes of the promised `size` every 50 ms
                          (the server's own pace) until the harness asks for
                          /dl/release?gate=<gate>, then the rest: a download
                          whose progress keeps changing while the list is
                          clicked. It stops when the browser closes the
                          connection.
            /dl/release   lets /dl/slow?gate=<gate> go on."""
            from urllib.parse import parse_qs, quote, urlsplit
            q = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query, keep_blank_values=True).items()}
            if path == "/dl/release":
                download_gate(q.get("gate", "")).set()
                self._send(200, "text/plain", b"released")
                return
            name = q.get("name", "file.bin")
            size = int(q.get("size", "1000"))
            fill = q.get("fill", "x").encode() or b"x"
            body = noise(size) if q.get("noise") == "1" else (fill * (size // len(fill) + 1))[:size]
            first = min(int(q.get("first", str(size))), size)
            disposition = (f"attachment; filename*=UTF-8''{quote(name, safe='')}" if q.get("star") == "1"
                           else f'attachment; filename="{name}"')
            if path == "/dl/gzip":
                import gzip
                packed = gzip.compress(body, mtime=0)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Disposition", disposition)
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Length", str(len(packed)))
                self.end_headers()
                if q.get("cut") == "1":
                    self.wfile.write(packed[:len(packed) // 2])
                    self.wfile.flush()
                    self.close_connection = True
                else:
                    self.wfile.write(packed)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", disposition)
            self.send_header("Content-Length", str(size))
            self.end_headers()
            if path == "/dl/file":
                self.wfile.write(body)
                return
            if path == "/dl/trickle":
                import time as _time
                gate, sent = download_gate(q.get("gate", "")), 0
                try:
                    while sent < size and not gate.is_set():
                        self.wfile.write(body[sent:sent + 1024])
                        self.wfile.flush()
                        sent += 1024
                        gate.wait(0.05)
                    self.wfile.write(body[sent:])
                except OSError:
                    pass
                return
            ok = True
            try:
                self.wfile.write(body[:first])
                self.wfile.flush()
                if path == "/dl/broken":
                    self.close_connection = True
                    return
                # The server's own wait for the harness's release, not the
                # browser's: its deadline only ends a run that has failed.
                download_gate(q.get("gate", "")).wait(120)
                self.wfile.write(body[first:])
                self.wfile.flush()
            except OSError:
                ok = False
            finally:
                if path == "/dl/slow":
                    import time as _time
                    entry = {"port": port, "host": self.headers.get("Host", ""),
                             "path": f"/dl/ended?gate={q.get('gate', '')}&ok={int(ok)}", "cookie": "",
                             "t": _time.time()}
                    with lock, open(LOG, "a") as f:
                        f.write(json.dumps(entry) + "\n")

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
                     "cookie": self.headers.get("Cookie", ""), "auth": self.headers.get("Authorization", ""), "method": "POST", "t": __import__("time").time()}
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
