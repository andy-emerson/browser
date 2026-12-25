"""Test web server for Mako's integration checks.

Serves plain HTTP on 8080 and HTTPS on 8443 (certificate for public.test and
other.test). Every request is appended to the log file named by the first
argument as one JSON object per line: {"port", "host", "path", "cookie",
"auth", "ua", "t"} (and "method" for POST); "auth" is the Authorization header;
"ua" is the request's User-Agent ("" if it sent none).

public.test and other.test resolve to 127.0.0.1 in the test environment but
are not local addresses to the browser, so they stand in for public sites.

It listens on 127.0.0.1, or on the address in MAKO_TEST_BIND: the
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
the check that the browser refuses a redirect from HTTPS to HTTP.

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
BIND = os.environ.get("MAKO_TEST_BIND", "127.0.0.1")
CERT = sys.argv[2] if len(sys.argv) > 2 else None
KEY = sys.argv[3] if len(sys.argv) > 3 else None
lock = threading.Lock()
# Holds (/hold/<key>, /release/<key>): a page's request /hold/<key> is
# answered once the harness asks for /release/<key> (before or after it), so
# a page can act at a moment the harness chooses, as an event, with no timer
# in the page. A hold not released within HOLD_FOR seconds is answered
# "timeout" (the page then acts anyway; its reports show when).
holds = {}
HOLD_FOR = 120


def hold_event(key):
    with lock:
        return holds.setdefault(key, threading.Event())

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


def wav_bytes():
    """B61: a sound for /media/<name>.wav, a second of silence (8 kHz, 16-bit, mono)."""
    import io
    import wave
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\0\0" * 8000)
    return out.getvalue()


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
    # it leaves it, and on each Esc. ?mode=exit: on the key x, while in full
    # screen, the page leaves it itself (document.exitFullscreen()), reporting
    # /report/fs-exit; the harness presses x once it has read the display in
    # full screen. ?mode=self&hold=<key>: with no user action, the page leaves
    # full screen itself once the server answers its /hold/<key>, asked as it
    # enters full screen, which the harness releases once it has read the
    # display (/release/<key>); it reports /report/fs-exit?by=hold&r=<answer>.
    # Both used to be an 8 s timer in the page, which under load could end
    # full screen before the harness had read it (B45's "page fills"
    # failure, found in T19). The page shows a large word (PAGE) and no text about
    # Esc, so any text about Esc on the display can only be the browser's.
    "/fullscreen-keys": """<!doctype html><title>fullscreen keys</title>
<style>html, body { margin: 0; height: 100%; background: #fff; }
button { position: fixed; inset: 0; width: 100%; height: 100%; border: 0; background: #fff;
  font: bold 120px sans-serif; color: #000; }</style>
<button id="b">PAGE</button>
<script>
const mode = new URLSearchParams(location.search).get('mode');
const keep = mode === 'keep';
const hold = new URLSearchParams(location.search).get('hold');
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
  if (mode === 'self' && hold && document.fullscreenElement) {
    fetch('/hold/' + encodeURIComponent(hold)).then((r) => r.text()).then((r) => {
      report('fs-exit?by=hold&r=' + encodeURIComponent(r));
      document.exitFullscreen();
    });
  }
});
document.addEventListener('fullscreenerror', () => report('fs-error'));
for (const type of ['keydown', 'keyup', 'keypress']) {
  addEventListener(type, (e) => {
    if (e.key !== 'Escape') {
      if (type === 'keydown') report('fs-key?k=' + encodeURIComponent(e.key) + '&in=' + (document.fullscreenElement ? 1 : 0));
      if (type === 'keydown' && mode === 'exit' && e.key === 'x' && document.fullscreenElement) {
        report('fs-exit');
        document.exitFullscreen();
      }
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
    # of state as /report/fsd-state?in=0|1. ?n names the page in reports,
    # and each report ends &k=<its number>, counted in the page as it is
    # made: reports are separate requests, which may reach the server out
    # of their order (a refused page's in=1 and in=0 are made together);
    # ?d gives another delay in ms (M5's review: time for a menu to show);
    # ?d=0 asks in the click's own handler, as a player's full-screen
    # button does.
    # ?load=1: the page reads document.fullscreenEnabled once, as it loads,
    # reports it (/report/fsd-load?enabled=0|1), and goes by that reading
    # alone when it asks (as a video site's player may: M5's Mac session
    # of 2026-11-23).
    "/fs-delayed": """<!doctype html><title>late full screen</title>
<style>html, body { margin: 0; height: 100%; background: #fff; }
button { position: fixed; inset: 0; width: 100%; height: 100%; border: 0; background: #fff;
  font: bold 120px sans-serif; color: #000; }</style>
<button id="b">LATE</button>
<script>
const n = new URLSearchParams(location.search).get('n') || '?';
const d = new URLSearchParams(location.search).get('d');
const delay = d === null ? 1500 : Number(d);
const atLoad = new URLSearchParams(location.search).get('load') ? document.fullscreenEnabled : null;
let k = 0;
const report = (r) => fetch('/report/' + r + (r.includes('?') ? '&' : '?') + 'n=' + n + '&k=' + (++k), { keepalive: true }).catch(() => {});
if (atLoad !== null) report('fsd-load?enabled=' + (atLoad ? 1 : 0));
const ask = () => {
  const el = document.documentElement;
  if (!el.requestFullscreen || !(atLoad === null ? document.fullscreenEnabled : atLoad)) { report('fsd-unavailable'); return; }
  el.requestFullscreen().then(() => report('fsd-granted'), () => report('fsd-refused'));
};
document.getElementById('b').addEventListener('click', () => {
  report('fsd-clicked');
  if (delay === 0) ask(); else setTimeout(ask, delay);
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
    # A page with no title (M6 T11's untitled-after-titled).
    "/untitled": "<!doctype html><p>no title here</p>",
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
    # "false" for confirm, the text or "null" for prompt>; that report is a
    # keepalive fetch, so it still reaches the server when it is sent as
    # the page is being left: a dialog ended by a navigation (M5 T17). With &on=load it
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
  fetch('/report/dialog?' + new URLSearchParams({ kind, r: String(r) }), { keepalive: true });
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
    # It also reports a drag that enters it or moves over it, once per
    # entry (/report/title-timer-drag?type=dragenter|dragover), so a test
    # can tell GTK has moved a drag onto its view (B45, T19).
    "/title-timer": """<!doctype html><title>T 0</title><script>
let n = 0; setInterval(() => { n++; document.title = 'T ' + n; fetch('/tick?n=' + n); }, 300);
let told = false;
for (const type of ['dragenter', 'dragover']) addEventListener(type, () => {
  if (!told) { told = true; fetch('/report/title-timer-drag?type=' + type); }
});
addEventListener('dragleave', () => { told = false; });
addEventListener('drop', () => { told = false; });
</script>""",
    # A page that asks for a dark scheme by its meta tag alone, with no
    # background of its own (T1 round 4: the outline's grey for it, and
    # what WebKitGTK paints under it).
    "/dark-scheme": """<!doctype html><meta name="color-scheme" content="dark"><title>dark scheme</title>""",
    # The appearance (M6 T34): a page with no colour scheme of its own,
    # white in either, and one with a dark scheme of its own, black while
    # the browser's appearance is dark.
    "/appearance-plain": """<!doctype html><title>plain</title>""",
    "/appearance-own": """<!doctype html><meta name="color-scheme" content="light dark"><title>own</title>
<style>html { background: #fff } @media (prefers-color-scheme: dark) { html { background: #000 } }</style>""",
    # A plain white page with nothing on it, for reading brightness.
    # Three links, each a block 200 px tall, for the keys' middle and
    # Ctrl-clicks (D126, D166: open-behind): to /keys?name=BG1, BG2 and
    # BG3, each a page the server sees only when it is loaded.
    "/behind": """<!doctype html><title>behind</title><style>body { margin: 0 }
a { display: block; height: 200px; }</style>
<a id=first href="/keys?name=BG1">first</a><a id=second href="/keys?name=BG2">second</a>
<a id=third href="/keys?name=BG3">third</a>""",
    # An SVG link (W2 task 5): its `href` is an animated string, not the
    # address, so the anchoring script reads its attribute. A block 200 px
    # tall at the top, to /keys?name=SVG1.
    "/behind-svg": """<!doctype html><title>behind svg</title><style>body { margin: 0 }</style>
<svg width="400" height="200"><a href="/keys?name=SVG1"><rect width="400" height="200" fill="#ccc"/>
<text x="20" y="100">svg link</text></a></svg>""",
    # A Ctrl-click the page makes itself, as it loads (no user's gesture):
    # it must not open the link behind (D166, T4 review round 3).
    "/behind-synthetic": """<!doctype html><title>behind synthetic</title>
<a id=l href="/keys?name=SYN">link</a><script>
addEventListener('load', () => {
  fetch('/report/synthetic-clicked');
  document.getElementById('l').dispatchEvent(new MouseEvent('click', { ctrlKey: true, metaKey: true, bubbles: true, cancelable: true }));
});
</script>""",
    "/bright": """<!doctype html><title>bright</title>
<style>html, body { margin: 0; height: 100%; background: #fff; }</style>""",
    # Reports any text dropped on it.
    # A drop zone, with its own link at the top left to the address the
    # tests drag as a link: reports a drop as /report/drop?types=<its types,
    # comma-separated>&text=<its text/plain>&files=<each dropped file as
    # name:size, comma-separated>.
    # It also reports a drag that enters it or moves over it, once per
    # entry (/report/drop-target-drag?type=dragenter|dragover), as
    # /title-timer does, so a test can tell GTK has moved a drag onto its
    # view before releasing it there (B45).
    "/drop-target": """<!doctype html><title>drop target</title>
<style>html, body { margin: 0; height: 100%; background: #dfd; }
#l { position: fixed; left: 0; top: 0; width: 200px; height: 60px; display: block; }</style>
<a id="l" href="https://example.invalid/outside">its own link</a><script>
document.addEventListener('dragover', (e) => e.preventDefault());
let told = false;
for (const type of ['dragenter', 'dragover']) document.addEventListener(type, () => {
  if (!told) { told = true; fetch('/report/drop-target-drag?type=' + type); }
});
document.addEventListener('dragleave', () => { told = false; });
document.addEventListener('drop', (e) => {
  e.preventDefault();
  told = false;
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
    # Four things a page offers to drag, for M5 T12 (a link dropped on the
    # address field), at the page's top left, 60 px each, clear of the drag
    # source's windows (which start at x 500): a plain link to /bright, as
    # WebKit drags any link, in the first 60 px; then, as a page's script
    # offers them (text/uri-list and text/plain, as /drag-links does), a
    # file: address, a data: address and a blob: address the page made.
    "/bar-drag": """<!doctype html><title>bar drag</title>
<style>html, body { margin: 0; height: 100%; background: #eee; }
a, div { position: fixed; left: 0; width: 300px; height: 60px; line-height: 60px; display: block; }
#l { top: 0; } #f { top: 60px; } #d { top: 120px; } #b { top: 180px; }</style>
<a id="l" href="/bright">a link</a><div id="f" draggable="true">a file link</div>
<div id="d" draggable="true">a data link</div><div id="b" draggable="true">a blob link</div><script>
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


# The anchoring page (D127, M4 T15). /anchor?mode=<mode>&run=<run>: a long
# page (5000 px) with, from the top: 150 px of space, a 50 px banner
# (#banner), an empty slot (#slot), 50 px of space, a full-width button
# 120 px tall (#b, at 250..370 px in the page), an empty slot (#after), and
# the rest. What the page does, by mode:
#   hover-insert  inserts a 300 px block (#ad) into #slot, above the button,
#                 in the button's first mouseover itself (the attack: the
#                 page moves the button as the pointer reaches it);
#   ask-insert    the same insertion, once the harness releases the hold
#                 /hold/<run>-act (see make_handler);
#   ask-resize    the banner grows from 50 px to 350 px, on that release;
#   ask-below     the 300 px block goes into #after, below the button, on it;
#   ask-insert-in (the panel page) the block goes into #pslot, inside the
#                 panel, above the button, on that release;
#   ask-swap      (D135) the button is replaced, on that release, by a link
#                 of the same size in the same place (#swap, to
#                 /report/anc-nav?run=<run>): an ad swapped in under a still
#                 pointer, with nothing moving;
#   ask-none      nothing changes on that release;
#   ask-swap-frame the button is replaced, on that release, by a same-origin
#                 embedded frame of the same size whose whole body is a
#                 link to /report/anc-nav?run=<run> with target=_top;
#   ask-reopen    on that release the page rewrites itself with
#                 document.open(), document.write(<this same page>),
#                 document.close(); the script runs again on the same
#                 window, now with mode=<then> (another mode of this list)
#                 and its holds suffixed 2 (/hold/<run>-act2, ...), and
#                 reports anc-ready again;
#   ask-wrap      (D140) the button is wrapped, on that release, in a link
#                 (#wrap, to /report/anc-nav?run=<run>): the same button,
#                 now inside a link, under the still pointer;
#   ask-pagescroll (D140) the page scrolls itself down by 300 px on that
#                 release, so something else is under the still pointer;
#   keys          as wheel, for a scroll made with the keyboard;
#   type          (D140) a field (input#b) in the button's place: the first
#                 letter typed into it shows a suggestion (#sugg) over it,
#                 and the page reports anc-sugg;
#   ask-cover     (D140) at load a frame whose body is a link sits below
#                 the button (#ff, 370..490 px); on that release CSS moves it
#                 over the button (absolute, z-index), under the still
#                 pointer, with no change to the layout of the rest;
#   ask-wrap-form (D140) the button is wrapped, on that release, in a GET
#                 form to /report/anc-nav (its input run=<run>): the button
#                 now submits it; a submit is made by the page once the
#                 click's report is sent;
#   ask-reopen with ad=1: the rewritten page has a link (#swap, to
#                 anc-nav) in the button's place;
#   ask-grow      the banner grows from 50 px to 350 px by a CSS transition
#                 (0.3 s), with no change to the DOM after its start;
#                 anc-settled comes two frames after its transitionend;
#   wheel         nothing changes; on the release of /hold/<run>-measure the
#                 page reports its state (anc-measure).
# M5 T3 (the Human, 2026-11-19: pointer anchoring over what is clickable,
# our own scroll anchoring otherwise):
#   ask-insert-top the 300 px block goes in at the very top of the body, on
#                 the release: with down=<N> (below) the page is scrolled
#                 past it, so the block comes in above the viewport, above
#                 the element at the top of the view (#lead);
#   ask-insert-twice the same insertion twice: on the release of act, then
#                 (after its anc-settled, what=first) on the release of
#                 act2, with anc-settled again (what=<mode>);
#   ask-swap-insert on the release the button is replaced by a link of the
#                 same size in the same place (#swap, to anc-nav, as
#                 ask-swap); anc-settled (what=swap) two frames later; then
#                 on the release of /hold/<run>-act2 the block goes into
#                 #slot, above it, and anc-settled again (what=<mode>).
# M5 T3, review round 2:
#   ask-insert-into-view the block goes in at the very top of the body and,
#                 in the same task, the page calls #b.scrollIntoView() (block
#                 start): at the page's top the CSS spec selects no anchor,
#                 so #b ends at the view's top;
#   ask-insert-top-class as ask-insert-top, and in the same task a class
#                 goes on the body (it moves nothing);
#   ask-insert-top-style as ask-insert-top, and in the same task the body's
#                 padding-top becomes 1 px (one of the spec's suppression
#                 triggers, on an ancestor of the anchor);
#   ask-swap-fake as ask-swap, and the page then dispatches its own
#                 (untrusted) mouseover and mousemove on the link, at the
#                 pointer's spot, from another place on the screen.
# And more parameters of the query:
#   scroll=<N>    at load the page scrolls to N instead of to down's N.
#   box=, fill=, ptop= (review round 4, the panel page) the panel's
#                 overflow: box=hidden (overflow: hidden) or box=scroll
#                 (overflow-y: scroll) instead of auto; fill=<px> the height
#                 of the space below the button inside it (2000); ptop=<px>
#                 a space that tall at its top, above #pslot, and at load
#                 (before anc-ready) the panel scrolled down by as much, so
#                 #b is where it is without it; pfirst=1 (round 5) the panel
#                 moved to the top of the body, at 0..300 px;
#   bh=<px>       the inserted block's height, instead of 300;
#   ask-tick      (the panel page) the block goes into #pslot and the
#                 panel's last child (the space below the button) is
#                 removed, as a ticker adds an item at its top and drops
#                 its last;
#   wrap=<w>      (review round 3) before the page is built (after down=),
#                 everything in the body goes into a wrapper (#wrap) that
#                 clips but that the user can't scroll: hidden (overflow:
#                 hidden), x-hidden (overflow-x: hidden; its overflow-y is
#                 then auto, with nothing to scroll) or clip (overflow:
#                 clip); or, the Human's ruling of 2026-11-21, cursor (a
#                 page-wide wrapper whose own cursor is pointer, which
#                 doesn't clip); ask-insert-top then puts its block at the
#                 top of the wrapper, not of the body;
#   cursor=body   (the ruling of 2026-11-21) a style sheet gives the body
#                 cursor: pointer, before the page is built;
#   down=<N>      a spacer N px tall (#down) goes in at the top of the body
#                 before the page is built, and at load (before anc-ready)
#                 the page scrolls itself to N: everything is where it is in
#                 the unscrolled page on screen (#lead at the view's top, #b
#                 at 250..370 px in the viewport), with the page scrolled
#                 away from its top;
#   kind=<k>      #b is, instead of the button, built before the page is.
#                 Clickable (D158's list, as M5's Q30 and its review set
#                 it, and the Human's ruling of 2026-11-21 narrowed it
#                 again): link (an a href, to anc-nav), inlink (a
#                 span#b inside an a href), area (an img#b with a usemap
#                 whose one area href covers it; its mouseover is the
#                 area's), input, select, textarea, editable (a div,
#                 contenteditable), label, summary (in an open details),
#                 vcontrols (a video with controls), audio (controls), role
#                 (a div with role=button), role-<r> (a div with role=<r>),
#                 rowfocus (a div with role=row and tabindex=-1), tabindex
#                 (a div with tabindex=0), onclick (a div with an onclick
#                 attribute), shadow (a plain div#b holding, in an open shadow root, a
#                 button that fills it), slot (a plain div#b whose open
#                 shadow root holds a button with a <slot> in it, and whose
#                 light-DOM child, span#bt, 120 px tall, is slotted there:
#                 the pointer is on the span), in-<k> (kind <k> inside a
#                 div, #pp, with role=button; with into=1 the slot the
#                 insertion goes into is moved to #pp's top, above #b);
#                 not clickable: p (a paragraph), aname (an a without
#                 href), main (a main with role=main), role-region and
#                 role-row (role-<r> without a tabindex), tabneg (a div
#                 with tabindex=-1), details (open, the pointer on its
#                 content), img, video (no controls), canvas, svg (empty),
#                 cursor (a div whose own cursor is pointer); embedded
#                 frames are the /anchor-frame and /anchor-xframe shapes,
#                 below;
#                 margin (#b is a 10 px wide div at the left, so the
#                 pointer's spot, x 900, is on the page's body, nothing but
#                 the page: its mouseover there is anc-over). With any kind
#                 a click on a link isn't followed (the page cancels it), so
#                 the probe can run after.
# Its reports, each /report/anc-<what>?run=<run>&top=<the button's top in
# the viewport, getBoundingClientRect>&sy=<scrollY>&lt=<the top of #lead,
# the 150 px space at the top of the page (with down=, the element at the
# top of the view): what the reader sees first>&...:
#   anc-ready     once loaded (after the load event);
#   anc-over      the button's first mouseover, measured before the page
#                 changes anything, with the pointer's cx, cy (clientX, Y);
#   anc-settled   two animation frames after the change (the first
#                 requestAnimationFrame runs before the frame that lays the
#                 change out, the second after it), with what=<mode>;
#   anc-click     every click, in the capture phase, with on=<the target's
#                 id, or its tag>, cx, cy, n=<clicks the page has seen,
#                 this one included>, downs=<mousedowns seen>,
#                 pdowns=<pointerdowns seen>, ups=<mouseups seen>,
#                 ctx=<contextmenus seen>, act_before=<whether the page had
#                 seen user activation (navigator.userActivation.isActive,
#                 watched every animation frame) before its first
#                 mousedown>; for a click in ask-swap-frame's frame, the
#                 frame's events are counted the same, with on=inframe; a
#                 click on a link is followed by the page itself (the top
#                 window) once its report is sent;
#   anc-nav       (not a report of the page's: the swapped-in link's target,
#                 so a navigation to it is seen in the server's log);
#   anc-scroll    every scroll event, numbered n;
#   anc-scrollend every scrollend event, if the engine fires them;
#   anc-measure   (wheel, keys) two frames after the release of
#                 /hold/<run>-measure, with at=<the id or tag of the element
#                 at the pointer's spot (900, 310), elementFromPoint>;
#   anc-pmove     every mousemove the page itself gets, px=<clientX>;
#   anc-keyup, anc-wheel: every keyup and wheel event the page gets;
#   (anc-pmove also has n=<scroll events so far>;) with cw=1 the page
#   cancels every wheel turn; with wide=1 the panel page's panel is 3000 px
#   wide inside, with overflow-x hidden;
#   anc-probe     on the release of /hold/<run>-probe: what the page can see
#                 of a script of the browser's (below), as JSON in `seen`.
# What anc-probe holds, every field read by the page's own copies of the
# engine's functions, taken before anything else on the page ran:
#   webkit        'webkit' in window, at the first line and at the probe
#                 (a message handler is reached through window.webkit);
#   win_new, win_keys_new, doc_new: the names on window
#                 (Object.getOwnPropertyNames), its enumerable keys
#                 (Object.keys) and the names on document, at the probe but
#                 not at the page's first line;
#   win_gone      names at the first line no longer there;
#   frame_extra   names on window not on a same-origin about:blank iframe's
#                 window made at the probe (a baseline the browser's script,
#                 run in top-level pages, wouldn't touch), and frame_missing
#                 the other way round;
#   traps         the engine's functions a script in the page's own world
#                 would use to read layout and scroll, each wrapped at the
#                 first line so that any call not the page's own is counted
#                 here by name (installed lists those wrapped; selftest
#                 that a call through one is counted);
#   dom           elements, the html, body and button's attributes, style
#                 sheets and adopted sheets: as the page itself left them
#                 (dom_ok), with what it found (dom).
# The same page comes in four shapes (D132), each with #b at 250..370 px in
# the page, unscrolled:
#   /anchor        #b is a button;
#   /anchor-text   #b is a plain div, nothing clickable (anything under the
#                  pointer counts);
#   /anchor-panel  #b is a button inside a scrolling panel (#panel, 300 px
#                  tall at 200..500 px, overflow auto), after an empty slot
#                  (#pslot) and 50 px of space; every report then also has
#                  pt=<the panel's scrollTop>;
#   /anchor-frame  #b is a same-origin embedded frame (srcdoc), whose own
#                  document reports the first mouseover in it as anc-over
#                  (cy in the top page's viewport) and every click in it as
#                  anc-click with on=inframe, and every mousemove in it as
#                  anc-fmove with fx=<clientX in the top page's viewport>,
#                  through the page's
#                  window.ancFrame (a name the probe would see, so the frame
#                  shape isn't for the probe);
#   /anchor-xframe the same, the frame's page from another origin
#                  (https://other.test:8443/anchor-xframe-doc), which tells
#                  the page of its mouseover and mousemoves by postMessage,
#                  and of no click.
ANCHOR_HEAD = """<!doctype html><title>anchor</title>
<script>
(() => {
const first = { win: Object.getOwnPropertyNames(window), keys: Object.keys(window),
  doc: Object.getOwnPropertyNames(document), webkit: 'webkit' in window };
const q = new URLSearchParams(location.search);
// After ask-reopen's document.open(), this same script runs again in the
// rewritten document, on the same window: it then takes its mode from
// `then` and suffixes its holds with 2.
const again = window.ancAgain === true;
const mode = again ? (q.get('then') || '') : (q.get('mode') || ''), run = q.get('run') || '';
const sfx = again ? '2' : '';
const down = Number(q.get('down') || 0), kind = q.get('kind') || '', wrap = q.get('wrap') || '';
const scrollAt = q.get('scroll') === null ? down : Number(q.get('scroll'));
const F = { fetch: window.fetch.bind(window), raf: window.requestAnimationFrame.bind(window),
  gbcr: Element.prototype.getBoundingClientRect, add: EventTarget.prototype.addEventListener,
  json: JSON.stringify, gopn: Object.getOwnPropertyNames, keysOf: Object.keys,
  efp: Document.prototype.elementFromPoint, scrollTo: window.scrollTo.bind(window) };
const traps = {}, installed = [];
const hit = (n) => { traps[n] = (traps[n] || 0) + 1; };
const owner = (o, p) => { while (o && !Object.prototype.hasOwnProperty.call(o, p)) o = Object.getPrototypeOf(o); return o; };
const method = (o, p, label) => {
  const at = owner(o, p); if (!at) return;
  const d = Object.getOwnPropertyDescriptor(at, p); if (!d || typeof d.value !== 'function' || !d.configurable) return;
  const orig = d.value;
  Object.defineProperty(at, p, { ...d, value: function (...a) { hit(label); return orig.apply(this, a); } });
  installed.push(label);
};
const accessor = (o, p, label) => {
  const at = owner(o, p); if (!at) return null;
  const d = Object.getOwnPropertyDescriptor(at, p); if (!d || !d.get || !d.configurable) return null;
  const nd = { ...d, get: function () { hit(label + '.get'); return d.get.call(this); } };
  if (d.set) nd.set = function (v) { hit(label + '.set'); return d.set.call(this, v); };
  Object.defineProperty(at, p, nd);
  installed.push(label);
  return d.get;
};
const ctor = (p) => {
  const C = window[p]; if (typeof C !== 'function') return;
  const W = new Proxy(C, { construct(t, a, nt) { hit(p); return Reflect.construct(t, a, nt); } });
  const d = Object.getOwnPropertyDescriptor(window, p);
  if (d && d.configurable) { Object.defineProperty(window, p, { ...d, value: W }); installed.push(p); }
};
const stGet = Object.getOwnPropertyDescriptor(Element.prototype, 'scrollTop').get;
const stSet = Object.getOwnPropertyDescriptor(Element.prototype, 'scrollTop').set;
const syGet = accessor(window, 'scrollY', 'scrollY');
const sy = () => syGet ? syGet.call(window) : document.documentElement.scrollTop;
for (const p of ['scrollTo', 'scrollBy', 'scroll', 'requestAnimationFrame', 'getComputedStyle'])
  method(window, p, 'window.' + p);
for (const p of ['getBoundingClientRect', 'getClientRects', 'scrollIntoView', 'scrollTo', 'scrollBy', 'scroll'])
  method(Element.prototype, p, 'Element.' + p);
for (const p of ['elementFromPoint', 'elementsFromPoint', 'caretPositionFromPoint', 'caretRangeFromPoint'])
  method(Document.prototype, p, 'Document.' + p);
method(EventTarget.prototype, 'addEventListener', 'addEventListener');
for (const p of ['scrollTop', 'scrollLeft', 'scrollHeight', 'clientHeight']) accessor(Element.prototype, p, 'Element.' + p);
for (const p of ['offsetTop', 'offsetHeight', 'offsetParent']) accessor(HTMLElement.prototype, p, 'HTMLElement.' + p);
accessor(window, 'pageYOffset', 'pageYOffset');
accessor(window, 'scrollX', 'scrollX');
accessor(Document.prototype, 'scrollingElement', 'scrollingElement');
for (const p of ['ResizeObserver', 'MutationObserver', 'IntersectionObserver']) ctor(p);

const on = (t, e, f, o) => F.add.call(t, e, f, o);
const btn = () => document.getElementById('b');
const shown = () => btn() || document.getElementById('swap');
const top = () => shown() ? Math.round(F.gbcr.call(shown()).top * 100) / 100 : '';
const panel = () => document.getElementById('panel');
const pt = () => panel() ? { pt: stGet.call(panel()) } : {};
const lead = () => document.getElementById('lead');
const lt = () => lead() ? Math.round(F.gbcr.call(lead()).top * 100) / 100 : '';
const report = (what, extra) => F.fetch('/report/anc-' + what + '?' + new URLSearchParams({ run, top: top(), sy: sy(),
  lt: lt(), ...pt(), ...(extra || {}) }), { keepalive: true }).catch(() => {});
const frames = (f) => F.raf(() => F.raf(f));
const hold = (name) => F.fetch('/hold/' + run + '-' + name + sfx).then((r) => r.text());
// A frame's document whose whole body is a link to anc-nav (target=_top),
// passing its presses, clicks and moves to the page's ancFrame.
const linkFrame = () => "<body style='margin: 0'><a href='/report/anc-nav?run=" + encodeURIComponent(run)
  + "' target='_top' style='display: block; height: 120px; background: #f0f'>ad</a><script>"
  + "for (const t of ['mousedown', 'pointerdown', 'mouseup', 'contextmenu', 'click']) "
  + "document.addEventListener(t, (e) => parent.ancFrame(e.type, e), true);"
  + "document.addEventListener('mousemove', (e) => parent.ancFrame('move', e), true);</scr" + "ipt></body>";
// Where ask-insert-top puts its block: at the top of the wrapper with
// wrap=, else of the body.
const host = () => document.getElementById('wrap') || document.body;
const bh = q.get('bh');
const block = () => {
  const d = document.createElement('div'); d.id = 'ad'; d.className = 'blk'; d.textContent = 'ad';
  if (bh) d.style.height = bh + 'px';
  return d;
};
const change = () => {
  if (mode === 'hover-insert' || mode === 'ask-insert') document.getElementById('slot').appendChild(block());
  else if (mode === 'ask-resize') document.getElementById('banner').style.height = '350px';
  else if (mode === 'ask-below') document.getElementById('after').appendChild(block());
  else if (mode === 'ask-insert-in') document.getElementById('pslot').appendChild(block());
  else if (mode === 'ask-tick') {
    document.getElementById('pslot').appendChild(block());
    panel().lastElementChild.remove();
  }
  else if (mode === 'ask-swap') {
    const a = document.createElement('a');
    a.id = 'swap'; a.href = '/report/anc-nav?run=' + encodeURIComponent(run); a.textContent = 'ad';
    btn().replaceWith(a);
  } else if (mode === 'ask-swap-frame') {
    window.ancFrame = (what, e) => {
      const r = F.gbcr.call(shown());
      if (what === 'click') follow(e, clicked(e, 'inframe', e.clientX + r.left, e.clientY + r.top));
      else if (what === 'move') report('fmove', { fx: e.clientX + r.left });
      else count(what);
    };
    const f = document.createElement('iframe');
    f.id = 'swap';
    f.srcdoc = linkFrame();
    btn().replaceWith(f);
  } else if (mode === 'ask-reopen') {
    F.fetch(location.href).then((r) => r.text()).then((html) => {
      window.ancAgain = true;
      // With ad=1 the rewritten page has, in the button's place, a link of
      // the same size (#swap, to anc-nav): the page swaps it in by
      // rewriting itself under the still pointer.
      // (The button's markup is written in two parts here, so that this
      // script's own text doesn't hold it and isn't what is replaced.)
      if (q.get('ad')) html = html.replace('<button id="b">' + 'button</button>',
        '<a id="swap" href="/report/anc-nav?run=' + encodeURIComponent(run) + '">ad</a>');
      document.open();
      document.write(html);
      document.close();
    });
    return;
  } else if (mode === 'ask-cover') {
    document.getElementById('ff').style.cssText =
      'position: absolute; left: 0; top: 250px; width: 100%; height: 120px; border: 0; z-index: 10';
  } else if (mode === 'ask-wrap-form') {
    const b = btn(), f = document.createElement('form');
    f.id = 'wrap'; f.method = 'get'; f.action = '/report/anc-nav';
    const i = document.createElement('input');
    i.type = 'hidden'; i.name = 'run'; i.value = run;
    f.appendChild(i);
    b.replaceWith(f);
    f.appendChild(b);
  } else if (mode === 'ask-wrap') {
    const b = btn(), a = document.createElement('a');
    a.id = 'wrap'; a.href = '/report/anc-nav?run=' + encodeURIComponent(run);
    b.replaceWith(a);
    a.appendChild(b);
  } else if (mode === 'ask-pagescroll') {
    window.scrollBy({ top: 300, left: 0, behavior: 'instant' });
  } else if (mode === 'ask-insert-top') {
    host().insertBefore(block(), host().firstChild);
  } else if (mode === 'ask-insert-into-view') {
    document.body.insertBefore(block(), document.body.firstChild);
    btn().scrollIntoView({ block: 'start' });
  } else if (mode === 'ask-insert-top-class') {
    document.body.insertBefore(block(), document.body.firstChild);
    document.body.classList.add('changed');
  } else if (mode === 'ask-insert-top-style') {
    document.body.insertBefore(block(), document.body.firstChild);
    document.body.style.paddingTop = '1px';
  } else if (mode === 'ask-swap-fake') {
    const a = document.createElement('a');
    a.id = 'swap'; a.href = '/report/anc-nav?run=' + encodeURIComponent(run); a.textContent = 'ad';
    btn().replaceWith(a);
    for (const t of ['mouseover', 'mousemove']) {
      a.dispatchEvent(new MouseEvent(t, { bubbles: true, screenX: 1, screenY: 1, clientX: 900, clientY: 310 }));
    }
  } else if (mode === 'ask-insert-twice') {
    document.body.insertBefore(block(), document.body.firstChild);
    frames(() => {
      report('settled', { what: 'first' });
      hold('act2').then(() => {
        document.body.insertBefore(block(), document.body.firstChild);
        frames(() => report('settled', { what: mode }));
      });
    });
    return;
  } else if (mode === 'ask-swap-insert') {
    const a = document.createElement('a');
    a.id = 'swap'; a.href = '/report/anc-nav?run=' + encodeURIComponent(run); a.textContent = 'ad';
    btn().replaceWith(a);
    frames(() => {
      report('settled', { what: 'swap' });
      hold('act2').then(() => {
        document.getElementById('slot').appendChild(block());
        frames(() => report('settled', { what: mode }));
      });
    });
    return;
  } else if (mode === 'ask-grow') {
    const banner = document.getElementById('banner');
    banner.style.transition = 'height 0.3s linear';
    F.gbcr.call(banner);
    on(banner, 'transitionend', () => frames(() => report('settled', { what: mode })));
    banner.style.height = '350px';
    return;
  }
  frames(() => report('settled', { what: mode }));
};
const dom = () => {
  const attrs = (el) => Array.from(el.attributes, (a) => a.name + '=' + a.value).join(' ');
  return { elements: document.getElementsByTagName('*').length, html: attrs(document.documentElement),
    body: attrs(document.body), button: btn() ? attrs(btn()) : '', sheets: document.styleSheets.length,
    adopted: (document.adoptedStyleSheets || []).length };
};
const probe = () => {
  // The traps' own control: a call through the wrapped function is counted
  // (and then taken off again).
  const was = traps['Element.getBoundingClientRect'] || 0;
  document.body.getBoundingClientRect();
  const selftest = (traps['Element.getBoundingClientRect'] || 0) === was + 1;
  if (was) traps['Element.getBoundingClientRect'] = was; else delete traps['Element.getBoundingClientRect'];
  const now = F.gopn(window), keys = F.keysOf(window), doc = F.gopn(document);
  const f = document.createElement('iframe');
  document.body.appendChild(f);
  const fw = F.gopn(f.contentWindow);
  f.remove();
  const d = dom();
  const added = (mode === 'ask-resize' || mode === 'wheel' || mode === 'ask-none') ? 0
    : mode === 'ask-insert-twice' ? 2 : 1;
  const want = { elements: built.elements + added, html: built.html, body: built.body,
    button: built.button, sheets: built.sheets, adopted: built.adopted };
  const seen = {
    webkit: [first.webkit, 'webkit' in window],
    win_new: now.filter((n) => !first.win.includes(n)), win_gone: first.win.filter((n) => !now.includes(n)),
    win_keys_new: keys.filter((n) => !first.keys.includes(n)), doc_new: doc.filter((n) => !first.doc.includes(n)),
    frame_extra: now.filter((n) => !fw.includes(n)), frame_missing: fw.filter((n) => !now.includes(n)),
    traps, installed, selftest, dom: d, dom_ok: F.json(d) === F.json(want),
  };
  report('probe', { seen: F.json(seen) });
};
let built = null, overs = 0, scrolls = 0;
const over = (cx, cy) => {
  if (overs++) return;
  report('over', { cx, cy });
  if (mode === 'hover-insert') change();
};
if (location.pathname === '/anchor-frame' || location.pathname === '/anchor-xframe') {
  window.ancFrame = (what, e) => {
    const r = F.gbcr.call(btn());
    if (what === 'over') over(e.clientX + r.left, e.clientY + r.top);
    else if (what === 'move') report('fmove', { fx: e.clientX + r.left });
    else report('click', { on: 'inframe', cx: e.clientX + r.left, cy: e.clientY + r.top });
  };
}
if (location.pathname === '/anchor-xframe') {
  on(window, 'message', (m) => {
    if (m.origin === 'https://other.test:8443' && Array.isArray(m.data)) {
      window.ancFrame(m.data[0], { clientX: m.data[1], clientY: m.data[2] });
    }
  });
}
on(document, 'DOMContentLoaded', () => {
  built = dom();
  // down=<N>: a spacer at the top; the page scrolls past it at load.
  if (down) {
    const d = document.createElement('div');
    d.id = 'down';
    d.style.height = down + 'px';
    document.body.insertBefore(d, document.body.firstChild);
  }
  // kind=<k>: #b is something other than a button.
  const gif = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';
  const kinds = { link: '<a id="b" href="NAV">link</a>',
    inlink: '<a href="NAV" style="display: block"><span id="b">in a link</span></a>',
    input: '<input id="b">', select: '<select id="b"><option>one</option></select>',
    textarea: '<textarea id="b"></textarea>', label: '<label id="b">label</label>',
    summary: '<details open><summary id="b">summary</summary></details>',
    details: '<details id="b" open style="padding-top: 40px">details</details>',
    img: '<img id="b" alt="" src="' + gif + '">', video: '<video id="b"></video>',
    audio: '<audio id="b" controls></audio>', canvas: '<canvas id="b"></canvas>', svg: '<svg id="b"></svg>',
    role: '<div id="b" role="button">role button</div>', tabindex: '<div id="b" tabindex="0">tabindex</div>',
    onclick: '<div id="b" onclick="void 0">onclick</div>', editable: '<div id="b" contenteditable="true">editable</div>',
    p: '<p id="b">a paragraph</p>', aname: '<a id="b">an a without href</a>',
    margin: '<div id="b" style="width: 10px"></div>',
    area: '<img id="b" alt="" usemap="#ubmap" src="' + gif + '"><map name="ubmap">'
      + '<area href="NAV" shape="rect" coords="0,0,4000,120" alt="area"></map>',
    shadow: '<div id="b"></div>', 'shadow-edge': '<div id="b"></div>',
    slot: '<div id="b"><span id="bt" style="display: block; width: 100%; height: 120px">slotted text</span></div>',
    main: '<main id="b" role="main">main text</main>',
    tabneg: '<div id="b" tabindex="-1">tabindex -1</div>',
    vcontrols: '<video id="b" controls></video>', cursor: '<div id="b" style="cursor: pointer">cursor pointer</div>',
    rowfocus: '<div id="b" role="row" tabindex="-1">a focusable row</div>' };
  const role = (k) => k.startsWith('role-') ? '<div id="b" role="' + k.slice(5) + '">' + k + '</div>' : kinds[k];
  if (kind.startsWith('role-')) kinds[kind] = role(kind);
  // in-<k>: kind <k> inside a div (#pp) with role=button; with into=1 the
  // slot the insertion goes into is moved into #pp, above #b.
  if (kind.startsWith('in-') && role(kind.slice(3))) {
    kinds[kind] = '<div id="pp" role="button">' + role(kind.slice(3)) + '</div>';
  }
  if (kinds[kind]) {
    const t = document.createElement('template');
    t.innerHTML = kinds[kind].replace('NAV', '/report/anc-nav?run=' + encodeURIComponent(run));
    btn().replaceWith(t.content);
    if (kind === 'shadow') {
      btn().attachShadow({ mode: 'open' }).innerHTML = '<style>button { display: block; width: 100%; height: 120px; '
        + 'margin: 0; border: 0; padding: 0; }</style><button>in a shadow root</button>';
    }
    // shadow-edge: the button begins at clientX edge=<x>, the host's
    // padding before it, so the pointer comes onto the host first and then
    // onto the button, each move's target (outside the component) the host.
    if (kind === 'shadow-edge') {
      const host = btn();
      host.style.paddingLeft = (Number(q.get('edge')) - F.gbcr.call(host).left) + 'px';
      host.attachShadow({ mode: 'open' }).innerHTML = '<style>button { display: block; width: 100%; height: 120px; '
        + 'margin: 0; border: 0; padding: 0; }</style><button>in a shadow root</button>';
    }
    if (kind === 'slot') {
      btn().attachShadow({ mode: 'open' }).innerHTML = '<style>button { display: block; width: 100%; height: 120px; '
        + 'margin: 0; border: 0; padding: 0; }</style><button><slot></slot></button>';
    }
    if (kind === 'area') on(document.querySelector('area'), 'mouseover', (e) => over(e.clientX, e.clientY));
    if (q.get('into')) document.getElementById('pp').prepend(document.getElementById('slot'));
  }
  // wrap=<w>: everything in the body goes into a wrapper (#wrap) whose
  // overflow clips but can't be scrolled by the user: hidden (overflow:
  // hidden), x-hidden (overflow-x: hidden, which makes its overflow-y
  // auto, with nothing to scroll), clip (overflow: clip); or one whose
  // own cursor is pointer, which doesn't clip (cursor).
  const wraps = { hidden: 'overflow: hidden', 'x-hidden': 'overflow-x: hidden', clip: 'overflow: clip',
    cursor: 'cursor: pointer' };
  if (wraps[wrap]) {
    const w = document.createElement('div');
    w.id = 'wrap';
    w.style.cssText = wraps[wrap];
    while (document.body.firstChild) w.appendChild(document.body.firstChild);
    document.body.appendChild(w);
  }
  // cursor=body: the body's cursor is pointer, by a style sheet.
  const bodyCursor = q.get('cursor') === 'body';
  if (bodyCursor) {
    const st = document.createElement('style');
    st.textContent = 'body { cursor: pointer; }';
    document.head.appendChild(st);
  }
  if (down || kinds[kind] || wraps[wrap] || bodyCursor) built = dom();
  // kind=margin: the pointer's spot is on the body itself.
  if (kind === 'margin') on(document, 'mouseover', (e) => {
    if (e.target === document.body || e.target === document.documentElement) over(e.clientX, e.clientY);
  });
  if (mode === 'type') {
    // A field in the button's place; the first letter typed into it shows
    // a suggestion (#sugg) over it, under the still pointer.
    const field = document.createElement('input');
    field.id = 'b';
    btn().replaceWith(field);
    on(field, 'input', () => {
      if (document.getElementById('sugg')) return;
      const d = document.createElement('div');
      d.id = 'sugg';
      d.style.cssText = 'position: absolute; left: 0; top: 250px; width: 100%; height: 120px; background: #ff0; z-index: 10';
      document.body.appendChild(d);
      report('sugg');
    });
    built = dom();
  }
  if (btn()) on(btn(), 'mouseover', (e) => over(e.clientX, e.clientY));
  // wide=1 (the panel page): the panel's content is 3000 px wide and its
  // overflow-x hidden, so a sideways wheel turn can't scroll it, though
  // its overflow-y is auto and it has room sideways.
  // The panel page's box (review round 4): box=hidden (overflow: hidden)
  // or scroll (overflow-y: scroll) instead of overflow auto; fill=<px>, the
  // height of the space below the button, inside the panel (2000); ptop=<px>,
  // a space that tall at the panel's top, above #pslot, and at load the
  // panel scrolled down by as much, so #b is where it is without it.
  const boxes = { hidden: 'overflow: hidden', scroll: 'overflow-y: scroll' };
  const ptop = Number(q.get('ptop') || 0);
  if (panel() && (boxes[q.get('box')] || q.get('fill') !== null || ptop || q.get('pfirst'))) {
    if (q.get('pfirst')) document.body.insertBefore(panel(), document.body.firstChild);
    if (boxes[q.get('box')]) panel().style.cssText = boxes[q.get('box')];
    if (q.get('fill') !== null) panel().lastElementChild.style.height = q.get('fill') + 'px';
    if (ptop) {
      const d = document.createElement('div');
      d.id = 'ptop';
      d.style.height = ptop + 'px';
      panel().insertBefore(d, panel().firstChild);
    }
    built = dom();
  }
  if (q.get('wide') && panel()) {
    panel().style.overflowX = 'hidden';
    const w = document.createElement('div');
    w.style.cssText = 'width: 3000px; height: 1px';
    panel().appendChild(w);
  }
  if (mode === 'ask-cover') {
    // A frame below the button, at 370..490 px in the page, whose whole
    // body is a link (to anc-nav, target=_top); its events are counted
    // as the swapped frame's are (ancFrame), and its moves reported.
    window.ancFrame = (what, e) => {
      const r = F.gbcr.call(document.getElementById('ff'));
      if (what === 'click') follow(e, clicked(e, 'inframe', e.clientX + r.left, e.clientY + r.top));
      else if (what === 'move') report('fmove', { fx: e.clientX + r.left, fy: e.clientY + r.top });
      else count(what);
    };
    const f = document.createElement('iframe');
    f.id = 'ff';
    f.style.cssText = 'display: block; width: 100%; height: 120px; border: 0';
    f.srcdoc = linkFrame();
    document.getElementById('after').appendChild(f);
  }
});
// What the page (or a frame of its, through ancFrame) has seen of presses,
// and, at its first mousedown, whether it had seen user activation before
// it (its own loop of animation frames watches navigator.userActivation).
let clicks = 0, downs = 0, pdowns = 0, ups = 0, ctx = 0, everActive = false, actBefore = null;
const watchActivation = () => {
  if (navigator.userActivation && navigator.userActivation.isActive) everActive = true;
  F.raf(watchActivation);
};
F.raf(watchActivation);
const count = (type) => {
  if (type === 'mousedown') { if (!downs++) actBefore = everActive; }
  else if (type === 'pointerdown') pdowns++;
  else if (type === 'mouseup') ups++;
  else if (type === 'contextmenu') ctx++;
};
const clicked = (e, onWhat, cx, cy) => report('click', { on: onWhat, cx, cy, n: ++clicks, downs, pdowns, ups, ctx,
  act_before: actBefore });
// A click on a link is reported before the link is followed: the page
// follows it itself once the report is sent, so the server always has the
// report first (a navigation the engine made at once would race it).
let lastSent = Promise.resolve();
const follow = (e, sent) => {
  lastSent = sent;
  const a = e.target.closest && e.target.closest('a[href]');
  if (!a) return;
  e.preventDefault();
  if (kind) return;
  sent.then(() => { window.top.location.href = a.href; });
};
// A form is submitted the same way: once the click's report is sent.
on(document, 'submit', (e) => {
  e.preventDefault();
  const f = e.target;
  lastSent.then(() => f.submit());
}, true);
for (const t of ['mousedown', 'pointerdown', 'mouseup', 'contextmenu']) on(document, t, (e) => count(e.type), true);
on(document, 'click', (e) => follow(e, clicked(e, e.target.id || e.target.tagName, e.clientX, e.clientY)), true);
on(window, 'scroll', () => report('scroll', { n: ++scrolls }));
on(window, 'mousemove', (e) => report('pmove', { px: e.clientX, n: scrolls }), true);
// cw=1: the page cancels every wheel turn (a listener that isn't passive).
if (q.get('cw')) on(window, 'wheel', (e) => e.preventDefault(), { passive: false });
on(window, 'keyup', () => report('keyup'), true);
on(window, 'wheel', () => report('wheel'), true);
on(window, 'scrollend', () => report('scrollend', { n: scrolls }));
on(window, 'load', () => {
  if (scrollAt) F.scrollTo({ top: scrollAt, left: 0, behavior: 'instant' });
  if (panel() && q.get('ptop')) stSet.call(panel(), Number(q.get('ptop')));
  report('ready');
  if (mode.startsWith('ask-')) hold('act').then(change);
  if (mode === 'wheel' || mode === 'keys') hold('measure').then(() => frames(() => {
    const at = F.efp.call(document, 900, 310);
    report('measure', { n: scrolls, at: at ? (at.id || at.tagName) : '' });
  }));
  hold('probe').then(probe);
});
})();
</script>
<style>
html, body { margin: 0; }
body { height: 5000px; background: #fff; font: 16px sans-serif; }
#banner { height: 50px; background: #0cc; }
.blk { height: 300px; background: #f0f; }
#b, #swap { display: block; width: 100%; height: 120px; margin: 0; border: 0; padding: 0; background: #0c0; }
#swap { background: #f0f; }
#panel { height: 300px; overflow: auto; }
.stripe { height: 100px; }
</style>
"""
ANCHOR_TOP = """<body><div id="lead" style="height: 150px"></div><div id="banner">banner</div><div id="slot"></div>"""
# The rest of the page: 40 stripes 100 px tall (#s0..#s39), so that a
# scroll puts a different element under the pointer.
ANCHOR_REST = ("""<div id="after"></div>
<p>The rest of a long page.</p>""" + "".join(f'<div id="s{i}" class="stripe"></div>' for i in range(40)) + "</body>")
ANCHOR_FRAME_DOC = ("<body style='margin: 0; height: 120px; background: #c0c'><script>"
                    "document.addEventListener('mouseover', (e) => parent.ancFrame('over', e), true);"
                    "document.addEventListener('click', (e) => parent.ancFrame('click', e), true);"
                    "document.addEventListener('mousemove', (e) => parent.ancFrame('move', e), true);"
                    "</script></body>")
# M5 part 2, T3 (D172): the page under the downloads panel. It fills the
# window with one colour (#0c0), so the panel's grey over it shows on
# screen, and reports each press it gets, where it got it, and its own
# viewport then: /report/dlu-press?x=<clientX>&y=<clientY>&w=<innerWidth>&h=<innerHeight>.
PAGES["/dl-under"] = """<!doctype html><title>under the panel</title>
<style>html, body { margin: 0; height: 100%; background: #0c0; }</style>
<script>
addEventListener('pointerdown', (e) => fetch('/report/dlu-press?' + new URLSearchParams({
  x: Math.round(e.clientX), y: Math.round(e.clientY), w: innerWidth, h: innerHeight })), true);
</script>"""
# T3's review, round 3: a page that asks an alert later, when the harness
# lets it: it fetches /dl/slow?gate=<gate> (reporting /report/alert-later-
# waiting once it has asked), and alerts once the response is whole, so
# the alert can come while its row isn't shown.
PAGES["/alert-later"] = """<!doctype html><title>alert later</title><script>
const gate = new URLSearchParams(location.search).get('gate') || 'alert-later';
fetch('/dl/slow?' + new URLSearchParams({ name: 'a.txt', size: 64, fill: 'a', first: 0, gate }))
  .then((r) => { fetch('/report/alert-later-waiting'); return r.text(); })
  .then(() => alert('later'));
</script>"""
PAGES["/anchor"] = ANCHOR_HEAD + ANCHOR_TOP + '<div style="height: 50px"></div><button id="b">button</button>' + ANCHOR_REST
PAGES["/anchor-text"] = ANCHOR_HEAD + ANCHOR_TOP + '<div style="height: 50px"></div><div id="b">text</div>' + ANCHOR_REST
PAGES["/anchor-panel"] = (ANCHOR_HEAD + ANCHOR_TOP + '<div id="panel"><div id="pslot"></div><div style="height: 50px"></div>'
                          '<button id="b">button</button><div style="height: 2000px"></div></div>' + ANCHOR_REST)
PAGES["/anchor-frame"] = (ANCHOR_HEAD + ANCHOR_TOP + '<div style="height: 50px"></div><iframe id="b" srcdoc="'
                          + ANCHOR_FRAME_DOC.replace('"', '&quot;') + '"></iframe>' + ANCHOR_REST)
# Q30's review: the same, the frame's page from another origin, which
# tells the page of the pointer's moves in it by postMessage (no run
# clicks in it).
PAGES["/anchor-xframe-doc"] = ANCHOR_FRAME_DOC.replace(
    "parent.ancFrame('over', e)", "parent.postMessage(['over', e.clientX, e.clientY], '*')").replace(
    "document.addEventListener('click', (e) => parent.ancFrame('click', e), true);", "").replace(
    "parent.ancFrame('move', e)", "parent.postMessage(['move', e.clientX, e.clientY], '*')")
PAGES["/anchor-xframe"] = (ANCHOR_HEAD + ANCHOR_TOP + '<div style="height: 50px"></div>'
                           '<iframe id="b" src="https://other.test:8443/anchor-xframe-doc"></iframe>' + ANCHOR_REST)


# M5 T3, review round 2: three more pages of the anchoring's.
# /anchor-scroll?run=<run>&how=smooth|key&mut=0|1: 400 lines 50 px tall,
# scrolled to 500 at load (anc-ready, with sy and the viewport's h). On
# the release of /hold/<run>-act, with mut=1 the text of the first line
# (above the view; its height doesn't change) changes at every frame;
# with how=smooth the page then scrolls itself smoothly to 4000; with
# how=key the harness presses Page Down. anc-go when it has started, and
# anc-end, with sy, at the first scrollend after it.
PAGES["/anchor-scroll"] = """<!doctype html><title>anchor scroll</title>
<style>html, body { margin: 0; } body { font: 16px sans-serif; } p { margin: 0; height: 50px; }</style>
<body><script>
(() => {
const q = new URLSearchParams(location.search), run = q.get('run') || '', how = q.get('how') || 'smooth';
const mut = q.get('mut') === '1';
const F = { fetch: window.fetch.bind(window), raf: window.requestAnimationFrame.bind(window) };
const report = (what, o) => F.fetch('/report/anc-' + what + '?' + new URLSearchParams(Object.assign({ run, sy: scrollY }, o || {})),
  { keepalive: true }).catch(() => {});
for (let i = 0; i < 400; i++) { const p = document.createElement('p'); p.textContent = 'line ' + i; document.body.appendChild(p); }
const tick = document.body.firstChild.firstChild;
let going = false;
const spin = () => { if (!going) return; tick.data = 'line 0 ' + performance.now(); F.raf(spin); };
addEventListener('scrollend', () => { if (!going) return; going = false; report('end'); });
addEventListener('load', () => {
  scrollTo({ top: 500, left: 0, behavior: 'instant' });
  F.raf(() => F.raf(() => {
    report('ready', { h: innerHeight });
    F.fetch('/hold/' + run + '-act').then(() => {
      going = true;
      if (mut) spin();
      if (how === 'smooth') scrollTo({ top: 4000, left: 0, behavior: 'smooth' });
      report('go');
    });
  }));
});
})();
</script>"""

# /anchor-long?run=<run>&n=<N>: N paragraphs 20 px tall, scrolled near
# the bottom at load (anc-ready). On the release of /hold/<run>-act, five
# times, a frame apart: a paragraph goes in at the very top of the body
# (above the view), the page has the engine lay the page out at once
# (offsetHeight), and the page's own MutationObserver, made after the
# browser's script's (at the start of the document), and so called after
# it, takes the time since that layout: what the browser's script spent
# on the change (its adjustment, and choosing and measuring the anchor
# again), with the layout, which any anchoring needs, timed apart.
# anc-timed with max and mean of each (ms; the engine's clock has 1 ms
# steps), and sy before and after.
PAGES["/anchor-long"] = """<!doctype html><title>anchor long</title>
<style>html, body { margin: 0; } body { font: 16px sans-serif; } p { margin: 0; height: 20px; }</style>
<body><script>
(() => {
const q = new URLSearchParams(location.search), run = q.get('run') || '', n = Number(q.get('n') || 10000);
const F = { fetch: window.fetch.bind(window), raf: window.requestAnimationFrame.bind(window) };
const report = (what, o) => F.fetch('/report/anc-' + what + '?' + new URLSearchParams(Object.assign({ run, sy: scrollY }, o || {})),
  { keepalive: true }).catch(() => {});
const f = document.createDocumentFragment();
for (let i = 0; i < n; i++) { const p = document.createElement('p'); p.textContent = 'paragraph ' + i; f.appendChild(p); }
document.body.appendChild(f);
const frames = () => new Promise((r) => F.raf(() => F.raf(r)));
const layouts = [];
const once = () => new Promise((res) => {
  let t1 = 0;
  const mo = new MutationObserver(() => { mo.disconnect(); res(performance.now() - t1); });
  mo.observe(document.body, { childList: true });
  const p = document.createElement('p');
  p.textContent = 'inserted';
  const t0 = performance.now();
  document.body.insertBefore(p, document.body.firstChild);
  void document.body.offsetHeight;
  t1 = performance.now();
  layouts.push(t1 - t0);
});
addEventListener('load', async () => {
  scrollTo({ top: document.documentElement.scrollHeight - innerHeight - 200, left: 0, behavior: 'instant' });
  await frames();
  report('ready');
  await F.fetch('/hold/' + run + '-act');
  const sy0 = scrollY, times = [];
  for (let i = 0; i < 5; i++) { times.push(await once()); await frames(); }
  const mean = (a) => (a.reduce((x, y) => x + y, 0) / a.length).toFixed(2);
  report('timed', { max: Math.max(...times).toFixed(2), mean: mean(times), sy0, times: times.map((t) => t.toFixed(2)).join(','),
    lmax: Math.max(...layouts).toFixed(2), lmean: mean(layouts) });
});
})();
</script>"""

# /anchor-reopen?run=<run>&how=dom|plain: a button at 800..1000 x
# 260..360 (under the anchoring's spot, 900, 310). On the release of
# /hold/<run>-act the page rewrites itself with document.open(), building
# the new document either with DOM calls (dom) or with document.write()
# of markup with no script in it (plain), and never calls
# document.close(). (The review of M5 T3 found that WebKitGTK then runs
# no fresh copy of the browser's script for the DOM-built document; with
# document.close(), or with a script in the markup, it does.) Then
# anc-rebuilt. The new
# button's first mouseover is anc-over, each mousemove on it anc-pmove
# (px). On the release of act2 the new button is replaced by a link of the
# same size in the same place (#swap), under the still pointer, anc-settled
# two frames later. A press on the link is counted, and a click on it is
# anc-click (n, downs, pdowns, ups, ctx, cx) and is not followed. All the
# page's listeners are on the new elements, since the rewrite takes those
# on the window and the document away; with listen=1 (Q37), except the
# page's own capture listeners on the window, added at once after
# document.open(), before anything else can be: they count the presses,
# releases, context menus and clicks the window sees (w*), and anc-click
# also has those counts (wdowns, wpdowns, wups, wctx, wclicks).
PAGES["/anchor-reopen"] = """<!doctype html><title>anchor reopen</title>
<body style="margin: 0; height: 3000px"><button id="b" style="position: absolute; top: 260px; left: 800px; width: 200px;
  height: 100px; margin: 0">button</button><script>
(() => {
const q = new URLSearchParams(location.search), run = q.get('run') || '', how = q.get('how') || 'dom';
const F = { fetch: window.fetch.bind(window), raf: window.requestAnimationFrame.bind(window) };
const report = (what, o) => F.fetch('/report/anc-' + what + '?' + new URLSearchParams(Object.assign({ run }, o || {})),
  { keepalive: true }).catch(() => {});
const hold = (name) => F.fetch('/hold/' + run + '-' + name).then((r) => r.text());
const css = 'position: absolute; top: 260px; left: 800px; width: 200px; height: 100px; margin: 0; display: block';
let downs = 0, pdowns = 0, ups = 0, ctx = 0, clicks = 0;
const w = { wdowns: 0, wpdowns: 0, wups: 0, wctx: 0, wclicks: 0 };
const build = () => {
  document.open();
  if (q.get('listen')) {
    for (const [t, k] of [['mousedown', 'wdowns'], ['pointerdown', 'wpdowns'], ['mouseup', 'wups'],
      ['contextmenu', 'wctx'], ['click', 'wclicks']]) window.addEventListener(t, () => { w[k]++; }, true);
  }
  if (how === 'dom') {
    const html = document.createElement('html');
    document.appendChild(html);
    const body = document.createElement('body');
    body.style.cssText = 'margin: 0; height: 3000px';
    html.appendChild(body);
    const b = document.createElement('button');
    b.id = 'b'; b.textContent = 'button'; b.style.cssText = css;
    body.appendChild(b);
  } else {
    document.write('<!doctype html><body style="margin: 0; height: 3000px"><button id="b" style="' + css + '">button</button></body>');
  }
  const b = document.getElementById('b');
  let overs = 0;
  b.addEventListener('mouseover', (e) => { if (!overs++) report('over', { cx: e.clientX, cy: e.clientY }); });
  b.addEventListener('mousemove', (e) => report('pmove', { px: e.clientX }));
  report('rebuilt');
  hold('act2').then(() => {
    const a = document.createElement('a');
    a.id = 'swap'; a.href = '#'; a.textContent = 'ad'; a.style.cssText = css;
    a.addEventListener('mousedown', () => downs++);
    a.addEventListener('pointerdown', () => pdowns++);
    a.addEventListener('mouseup', () => ups++);
    a.addEventListener('contextmenu', (e) => { ctx++; e.preventDefault(); });
    a.addEventListener('mousemove', (e) => report('pmove', { px: e.clientX }));
    a.addEventListener('click', (e) => {
      e.preventDefault();
      report('click', Object.assign({ n: ++clicks, downs, pdowns, ups, ctx, cx: e.clientX }, w));
    });
    b.replaceWith(a);
    F.raf(() => F.raf(() => report('settled')));
  });
};
addEventListener('load', () => { report('ready'); hold('act').then(build); });
})();
</script>"""


# /anchor-inframe?run=<run>&nest=0|1 (M5 T3 round 5, after the reviewer's
# probe of Q37): the pointer rests inside a frame, and the document around
# it puts a link over the pointer's spot (not over where the pointer came
# into the frame). The top page is one frame (#f, 1200 x 600 at 0, 0);
# with nest=1 that frame's document is itself one frame (#g, the same size
# at 0, 0), so the pointer rests in a frame in a frame, and the link goes
# into the middle document. The innermost document reports every
# mousemove as anc-fmove (fx: clientX, which is the top page's too) and
# every click on it as anc-fclick. On the release of /hold/<run>-act the
# document around the innermost one adds the link (850..950 x 260..360,
# above everything); anc-settled two frames later. A press on the link is
# counted, its context menu cancelled, and a click on it is anc-click (n,
# downs, ups, ctx, cx) and is not followed.
INFRAME_LEAF = ("<body style='margin:0;height:600px;background:#eef'><script>"
                "const run = new URLSearchParams(top.location.search).get('run');"
                "const rep = (w, o) => fetch('/report/anc-' + w + '?' + new URLSearchParams(Object.assign({ run }, o || {})),"
                " { keepalive: true });"
                "let fclicks = 0;"
                "addEventListener('mousemove', (e) => rep('fmove', { fx: e.clientX }));"
                "addEventListener('click', (e) => rep('fclick', { n: ++fclicks, cx: e.clientX }));"
                "</scr' + 'ipt></body>")
INFRAME_AROUND = """<script>
(() => {
const run = new URLSearchParams(top.location.search).get('run') || '';
const report = (what, o) => fetch('/report/anc-' + what + '?' + new URLSearchParams(Object.assign({ run }, o || {})),
  { keepalive: true }).catch(() => {});
let downs = 0, ups = 0, ctx = 0, clicks = 0;
top.ancAct = () => {
  const a = document.createElement('a');
  a.href = '#'; a.textContent = 'ad';
  a.style.cssText = 'position: absolute; top: 260px; left: 850px; width: 100px; height: 100px; z-index: 5; background: red; display: block';
  a.addEventListener('mousedown', () => downs++);
  a.addEventListener('mouseup', () => ups++);
  a.addEventListener('contextmenu', (e) => { ctx++; e.preventDefault(); });
  a.addEventListener('click', (e) => { e.preventDefault(); report('click', { n: ++clicks, downs, ups, ctx, cx: e.clientX }); });
  document.body.appendChild(a);
  requestAnimationFrame(() => requestAnimationFrame(() => report('settled')));
};
})();
</script>"""
def inframe_frame(doc, fid):
    return (f'<iframe id="{fid}" style="position: absolute; top: 0; left: 0; width: 1200px; height: 600px; border: 0" '
            'srcdoc="' + doc.replace('&', '&amp;').replace('"', '&quot;') + '"></iframe>')
INFRAME_TOP = """<!doctype html><title>anchor inframe</title><body style="margin: 0; height: 3000px">FRAME<script>
(() => {
const run = new URLSearchParams(location.search).get('run') || '';
const report = (what, o) => fetch('/report/anc-' + what + '?' + new URLSearchParams(Object.assign({ run }, o || {})),
  { keepalive: true }).catch(() => {});
const hold = (name) => fetch('/hold/' + run + '-' + name).then((r) => r.text());
addEventListener('load', () => { report('ready'); hold('act').then(() => window.ancAct()); });
})();
</script>"""
_leaf = INFRAME_LEAF.replace("</scr' + 'ipt>", "</script>")
PAGES["/anchor-inframe"] = INFRAME_TOP.replace("FRAME", inframe_frame(_leaf, "f")) + INFRAME_AROUND
PAGES["/anchor-inframe-nest"] = INFRAME_TOP.replace("FRAME", inframe_frame(
    "<body style='margin:0;height:600px'>" + inframe_frame(_leaf, "g") + INFRAME_AROUND + "</body>", "f"))


# /anchor-grab?run=<run> (M5 T3 round 6, after the reviewer's probe): once
# loaded, the page rewrites itself with document.open() (built with DOM
# calls, left open), adding its own capture listeners on the window
# first: mousedown, mouseup, click and contextmenu each count into w (d,
# u, c, x) and report anc-w with the counts (a context menu cancelled);
# every mousemove is anc-pmove (px, py). It builds a select (#s, 100..300
# x 260..360) and a button (#b, 800..1000 x 260..360); then anc-ready. On
# the release of /hold/<run>-act the button is replaced by a link of the
# same size (#swap, not followed), anc-settled two frames later.
PAGES["/anchor-grab"] = """<!doctype html><title>anchor grab</title><body></body><script>
(() => {
const q = new URLSearchParams(location.search), run = q.get('run') || '';
const F = { fetch: window.fetch.bind(window), raf: window.requestAnimationFrame.bind(window) };
const report = (what, o) => F.fetch('/report/anc-' + what + '?' + new URLSearchParams(Object.assign({ run }, o || {})),
  { keepalive: true }).catch(() => {});
const hold = (name) => F.fetch('/hold/' + run + '-' + name).then((r) => r.text());
const w = { d: 0, u: 0, c: 0, x: 0 };
const css = 'position: absolute; top: 260px; left: 800px; width: 200px; height: 100px; margin: 0; display: block';
addEventListener('load', () => setTimeout(() => {
  document.open();
  for (const [t, k] of [['mousedown', 'd'], ['mouseup', 'u'], ['click', 'c'], ['contextmenu', 'x']]) {
    window.addEventListener(t, (e) => { w[k]++; if (t === 'contextmenu') e.preventDefault(); report('w', w); }, true);
  }
  window.addEventListener('mousemove', (e) => report('pmove', { px: e.clientX, py: e.clientY }), true);
  const html = document.createElement('html'); document.appendChild(html);
  const body = document.createElement('body'); body.style.cssText = 'margin: 0; height: 3000px'; html.appendChild(body);
  const s = document.createElement('select'); s.id = 's';
  s.style.cssText = 'position: absolute; top: 260px; left: 100px; width: 200px; height: 100px';
  for (const t of ['one', 'two', 'three']) { const o = document.createElement('option'); o.textContent = t; s.appendChild(o); }
  body.appendChild(s);
  const b = document.createElement('button'); b.id = 'b'; b.textContent = 'button'; b.style.cssText = css; body.appendChild(b);
  report('ready');
  hold('act').then(() => {
    const a = document.createElement('a'); a.id = 'swap'; a.href = '#'; a.textContent = 'ad'; a.style.cssText = css;
    a.addEventListener('click', (e) => e.preventDefault());
    b.replaceWith(a);
    F.raf(() => F.raf(() => report('settled')));
  });
}, 0));
})();
</script>"""


# /reshow?run=<run> (M5 T10, the click after a row is shown again): the
# whole view is one link (#l, fixed over the viewport) to
# /report/anc-nav?run=<run>&on=l, which the engine follows itself. Every
# mouseover and mousemove the window sees is anc-pmove (px, py, and sx, sy
# on the screen, k, on: its target's id), and every mouseout anc-out (sx,
# sy: on the screen, since a view moved off the window has its client
# coordinates moved with it; rel: 1 if it has a relatedTarget), each
# numbered in the order the page saw them (q, which
# anc-swapped has too); every
# mousedown, pointerdown, mouseup and contextmenu is counted, and each
# click is anc-click (on, n, downs, pdowns, ups, ctx, cx, cy) before the
# engine follows it. On the release of /hold/<run>-act the link is
# replaced by another of the same size in the same place (#swap, to
# anc-nav with on=swap), under the still pointer: anc-swapped at once
# (the view may be off the window, its row not shown, where it draws no
# frames), anc-settled two frames later.
PAGES["/reshow"] = """<!doctype html><title>reshow</title>
<body style="margin: 0"><script>
(() => {
const run = new URLSearchParams(location.search).get('run') || '';
const report = (what, o) => fetch('/report/anc-' + what + '?' + new URLSearchParams(Object.assign({ run }, o || {})),
  { keepalive: true }).catch(() => {});
const css = 'position: fixed; top: 0; left: 0; right: 0; bottom: 0; display: block; background: #cfc';
const link = (id) => {
  const a = document.createElement('a');
  a.id = id; a.textContent = id; a.style.cssText = css;
  a.href = '/report/anc-nav?' + new URLSearchParams({ run, on: id });
  return a;
};
const c = { downs: 0, pdowns: 0, ups: 0, ctx: 0 };
let n = 0;
for (const [t, k] of [['mousedown', 'downs'], ['pointerdown', 'pdowns'], ['mouseup', 'ups'], ['contextmenu', 'ctx']]) {
  addEventListener(t, (e) => { c[k]++; if (t === 'contextmenu') e.preventDefault(); });
}
let seq = 0;
for (const t of ['mouseover', 'mousemove']) {
  addEventListener(t, (e) => report('pmove', { px: e.clientX, py: e.clientY, sx: e.screenX, sy: e.screenY, k: t,
    on: e.target.id, q: ++seq }));
}
addEventListener('mouseout', (e) => report('out', { sx: e.screenX, sy: e.screenY, rel: e.relatedTarget ? 1 : 0,
  q: ++seq }));
addEventListener('click', (e) => report('click', Object.assign({ on: e.target.id, n: ++n, cx: e.clientX, cy: e.clientY }, c)));
document.body.appendChild(link('l'));
addEventListener('load', () => {
  report('ready');
  fetch('/hold/' + run + '-act').then((r) => r.text()).then(() => {
    document.getElementById('l').replaceWith(link('swap'));
    report('swapped', { q: ++seq });
    requestAnimationFrame(() => requestAnimationFrame(() => report('settled')));
  });
});
})();
</script>"""


# The anchoring simulation (M4 T15, round 4): /anchor-sim?run=<run>. The
# page fetches the browser's own script (/anchor-src, served from
# assets/content/anchoring.js) and runs it, in the page's world, against a
# stand-in window and document (each scenario a fresh copy), with stand-in
# events: for sequences real input can't make happen (WebKit gives the page
# no pointer motion while a wheel scroll it runs goes on). An event goes to
# the script's capture listeners, then to the "page" (a function that may
# cancel it, or stop it: stopPropagation keeps it from the window's
# other listeners), then to its other listeners, as on the window. Each
# scenario's result is whether a press (pointerdown, mousedown, pointerup,
# mouseup, click) on the given element went through all of it unstopped;
# reported as anc-sim, seen=<JSON of the results by scenario>.
PAGES["/anchor-sim"] = """<!doctype html><title>anchor sim</title><script>
(async () => {
const run = new URLSearchParams(location.search).get('run');
const src = await (await fetch('/anchor-src')).text();
class El {
  constructor(tag, parent, style) {
    Object.assign(this, { localName: tag, tagName: tag.toUpperCase(), parentElement: parent || null, children: [],
      style: style || {}, scrollTop: 0, scrollLeft: 0, scrollHeight: 100, scrollWidth: 100, clientHeight: 100,
      clientWidth: 100, top: 0, isConnected: true });
    if (parent) parent.children.push(this);
  }
  closest(sel) {
    const tags = sel.split(',').map((t) => t.trim());
    for (let e = this; e; e = e.parentElement) if (tags.includes(e.localName)) return e;
    return null;
  }
  matches(sel) { return sel.split(',').map((t) => t.trim()).includes(this.localName); }
  hasAttribute() { return false; }
  contains(o) { for (let e = o; e; e = e.parentElement) if (e === this) return true; return false; }
  getBoundingClientRect() { return { top: this.top, left: 0 }; }
  get previousElementSibling() {
    const c = this.parentElement ? this.parentElement.children : [];
    const i = c.indexOf(this);
    return i > 0 ? c[i - 1] : null;
  }
}
// An embedded frame's element, as the script sees one (its instanceof
// tests), outside every link.
class Other {
  constructor() { this.parentElement = null; this.isConnected = true; }
  closest() { return null; }
}
const env = () => {
  const listeners = [];
  const html = new El('html'), body = new El('body', html);
  const win = { scrollY: 0, scrollX: 0, innerHeight: 600, innerWidth: 1200, scrollBy() {},
    addEventListener(type, fn, o) {
      const capture = o === true || !!(o && o.capture);
      if (!listeners.some(([t, f, c]) => t === type && f === fn && c === capture)) listeners.push([type, fn, capture]);
    } };
  win.top = win;
  let at = null;
  const doc = { documentElement: html, body, scrollingElement: { scrollHeight: 5000, scrollWidth: 1200 },
    createElement: () => ({ showPicker() { throw new Error('no activation'); } }), elementFromPoint: () => at,
    elementsFromPoint: () => (at ? [at, body, html] : [body, html]), addEventListener() {} };
  const style = (el) => ({ overflowY: el.style.overflowY || 'visible', overflowX: el.style.overflowX || 'visible' });
  const observers = [];
  class Observer {
    constructor(cb) { this.cb = cb; observers.push(this); }
    observe(target, opts) { this.target = target; this.opts = opts; }
    unobserve() {}
    disconnect() { this.target = null; }
  }
  new Function('window', 'document', 'getComputedStyle', 'Element', 'HTMLIFrameElement', 'HTMLFrameElement',
    'HTMLObjectElement', 'HTMLEmbedElement', 'MutationObserver', 'ResizeObserver', src)(
    win, doc, style, El, Other, Other, Other, Other, Observer, Observer);
  const fire = (type, o, page) => {
    const e = Object.assign({ type, isTrusted: true, detail: 1, screenX: 900, screenY: 354, clientX: 900, clientY: 310,
      deltaX: 0, deltaY: 0, relatedTarget: null, defaultPrevented: false, stopped: false, target: body }, o);
    e.preventDefault = () => { e.defaultPrevented = true; };
    e.stopImmediatePropagation = () => { e.stopped = true; };
    e.stopPropagation = () => { e.held = true; };
    for (const [t, f, c] of listeners.slice()) if (t === type && c && !e.stopped) f(e);
    if (page && !e.stopped) page(e);
    for (const [t, f, c] of listeners.slice()) if (t === type && !c && !e.stopped && !e.held) f(e);
    return e;
  };
  const point = (el, x) => {
    fire('mouseover', { target: el, screenX: x || 900, clientX: x || 900 });
    fire('mousemove', { target: el, screenX: x || 900, clientX: x || 900 });
  };
  const press = (el, x) => !['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click']
    .some((type) => fire(type, { target: el, screenX: x || 900, clientX: x || 900 }).stopped);
  const scrolled = (el, y) => { at = el; win.scrollY = y; fire('scroll', {}); };
  // document.open() with the new document built by DOM calls (the copy
  // goes on): what the engine's MutationObserver on the document's own
  // children would report.
  const rewrite = () => {
    for (const o of observers.slice()) {
      if (o.target === doc && o.opts && o.opts.childList && !o.opts.subtree) o.cb([{ removedNodes: [html] }]);
    }
  };
  return { body, win, fire, point, press, scrolled, rewrite, el: (tag, parent, st) => new El(tag, parent || body, st),
    set at(v) { at = v; } };
};
const results = {};
const scenario = (name, f) => { try { results[name] = f(); } catch (err) { results[name] = 'error: ' + err; } };
// The user's wheel scroll from A to B; with `move`, a 1 px move during it.
const userScroll = (s, A, B, move) => {
  s.at = A; s.point(A);
  s.fire('wheel', { target: A, deltaY: 100 });
  s.scrolled(A, 100);
  if (move) s.point(A, 901);
  s.scrolled(B, 300);
  s.fire('scrollend', {});
  s.point(B, move ? 901 : 900);
};
// The page scrolls itself, putting C under the still pointer at x.
const pageScroll = (s, C, x) => { s.scrolled(C, 600); s.fire('scrollend', {}); s.point(C, x); };
scenario('wheel_relearns', () => { const s = env(), A = s.el('div'), B = s.el('div'); userScroll(s, A, B); return s.press(B); });
scenario('move_during_scroll_relearns', () => {
  const s = env(), A = s.el('div'), B = s.el('div');
  userScroll(s, A, B, true);
  return s.press(B, 901);
});
scenario('move_during_scroll_then_key_then_page_scroll', () => {
  const s = env(), A = s.el('div'), B = s.el('div'), C = s.el('div');
  userScroll(s, A, B, true);
  s.fire('keydown', { key: 'a' });
  s.fire('keyup', { key: 'a' });
  pageScroll(s, C, 901);
  return s.press(C, 901);
});
scenario('cancelled_wheel_then_page_scroll', () => {
  const s = env(), A = s.el('div'), C = s.el('div');
  s.at = A; s.point(A);
  s.fire('wheel', { target: A, deltaY: 100 }, (e) => e.preventDefault());
  pageScroll(s, C);
  return s.press(C);
});
scenario('key_held_through_page_scroll', () => {
  const s = env(), A = s.el('div'), C = s.el('div');
  s.at = A; s.point(A);
  s.fire('keydown', { key: 'a' });
  s.scrolled(C, 300);
  s.fire('scrollend', {});
  s.fire('keyup', { key: 'a' });
  s.point(C);
  return s.press(C);
});
const sideways = (overflowX) => {
  const s = env(), P = s.el('div', null, { overflowY: 'auto', overflowX }), A = s.el('div', P), B = s.el('div'), C = s.el('div');
  P.scrollWidth = 3000; P.clientWidth = 1000;
  s.at = A; s.point(A);
  s.fire('wheel', { target: A, deltaX: 100 });
  if (overflowX === 'auto') { s.scrolled(B, 0); s.fire('scrollend', {}); s.point(B); return s.press(B); }
  pageScroll(s, C);
  return s.press(C);
};
scenario('sideways_can', () => sideways('auto'));
scenario('sideways_cannot', () => sideways('hidden'));
// The review's three (round 6): a turn during the user's scroll leaves
// nothing open after its scrollend; a page that cancels a turn and hides
// it (stopPropagation, or stopImmediatePropagation) from the window's
// bubble phase; a turn on a page whose scrolling is locked (overflow
// hidden on html). Each followed by the page's own scroll.
scenario('mid_scroll_turn_then_page_scroll', () => {
  const s = env(), A = s.el('div'), B = s.el('div'), C = s.el('div');
  s.at = A; s.point(A);
  s.fire('wheel', { target: A, deltaY: 100 });
  s.scrolled(A, 100);
  s.fire('wheel', { target: A, deltaY: 100 });
  s.scrolled(B, 300);
  s.fire('scrollend', {});
  s.point(B);
  pageScroll(s, C);
  return s.press(C);
});
for (const stop of ['stopPropagation', 'stopImmediatePropagation']) {
  scenario('hidden_cancel_' + stop + '_then_page_scroll', () => {
    const s = env(), A = s.el('div'), C = s.el('div');
    s.at = A; s.point(A);
    s.fire('wheel', { target: A, deltaY: 100 }, (e) => { e.preventDefault(); e[stop](); });
    pageScroll(s, C);
    return s.press(C);
  });
}
scenario('locked_page_turn_then_page_scroll', () => {
  const s = env(), A = s.el('div'), C = s.el('div');
  s.body.parentElement.style.overflowY = 'hidden';
  s.at = A; s.point(A);
  s.fire('wheel', { target: A, deltaY: 100 });
  pageScroll(s, C);
  return s.press(C);
});
// M5 T10: the pointer leaves the document (a mouseout with no
// relatedTarget, as WebKit gives when the view is moved off the window
// under a still pointer) and comes back (a mouseover, as when the view is
// put back), then a press. The pointer rested on A at 900 first.
const away = (s, A) => {
  s.at = A; s.point(A);
  s.fire('mouseout', { target: A, relatedTarget: null });
};
scenario('back_same_pixel_same_element', () => {
  const s = env(), A = s.el('div');
  away(s, A);
  s.fire('mouseover', { target: A });
  return s.press(A);
});
scenario('back_other_pixel_same_element', () => {
  const s = env(), A = s.el('div');
  away(s, A);
  s.fire('mouseover', { target: A, screenX: 950, clientX: 950 });
  return s.press(A, 950);
});
for (const tag of ['a', 'form']) {
  scenario('back_same_pixel_newly_in_' + tag, () => {
    const s = env(), A = s.el('div');
    away(s, A);
    A.parentElement = s.el(tag);
    s.fire('mouseover', { target: A });
    return s.press(A);
  });
}
scenario('back_same_pixel_other_element', () => {
  const s = env(), A = s.el('div'), B = s.el('div');
  away(s, A);
  s.fire('mouseover', { target: B });
  return s.press(B);
});
scenario('back_same_pixel_out_of_its_link', () => {
  const s = env(), L = s.el('a'), A = s.el('div', L);
  away(s, A);
  A.parentElement = s.body;
  s.fire('mouseover', { target: A });
  return s.press(A);
});
scenario('back_same_pixel_after_rewrite', () => {
  const s = env(), A = s.el('div');
  away(s, A);
  s.rewrite();
  s.fire('mouseover', { target: A });
  return s.press(A);
});
// An event in between: the pointer comes back at another pixel onto an
// embedded frame (which keeps the document away), then out of the frame
// onto A at the pixel it first left from.
scenario('back_same_pixel_after_event_elsewhere', () => {
  const s = env(), A = s.el('div');
  away(s, A);
  s.fire('mouseover', { target: new Other(), screenX: 950, clientX: 950 });
  s.fire('mouseover', { target: A });
  return s.press(A);
});
fetch('/report/anc-sim?' + new URLSearchParams({ run, seen: JSON.stringify(results) }));
})();
</script>"""


# The public-to-local page: every kind of request a page makes on its own, to
# every form of local address, over HTTPS (so mixed-content blocking, WebKit's,
# can't be what refuses them), and the same kinds to a public server as the
# positive control. Paths: /sub/<kind>-<host> and /sub/ctl-<kind>. Then
# images with credentials before the host (VP-P5: the host patterns start
# after an optional `user:pass@`), to each local target, and to a public
# server as their control: /sub/cred-<host> and /sub/ctl-cred. Then an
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


# M5, Q46 (block lists' sites): a page that asks other.test for an image
# each of the stand-in lists' site filters names (scenario
# blocklists-sites), and one no filter names, each carrying the page's tag
# (/site-page?tag=T), then reports /report/site-settled?tag=T once each has
# loaded or failed. The page's own address may name another site in its
# query or fragment; the images are asked for after the page has loaded.
SITE_RESOURCES = ["ub-site-block", "ub-site-exc", "ub-site-notfrom", "ub-unlisted"]


def site_page(tag):
    from urllib.parse import quote
    q = "?tag=" + quote(tag, safe="")
    urls = [f"https://other.test:8443/sub/{n}.png{q}" for n in SITE_RESOURCES]
    return ("<!doctype html><title>site page</title><body>site page<script>"
            f"Promise.all({json.dumps(urls)}.map((u) => new Promise((done) => {{ const e = new Image(); "
            "e.onload = e.onerror = done; e.src = u; document.body.appendChild(e); })))"
            f".then(() => fetch({json.dumps('/report/site-settled' + q)}, {{ keepalive: true }}));</script>")


# The converter-skips audit, part B (block lists' types): a page that sends
# a beacon (navigator.sendBeacon, a POST) to an address a `$ping` filter
# names and to one no filter names (scenario blocklists-types), and opens a
# WebSocket (wss://, to this server, which answers it as any request, so
# the socket fails once the server has been asked) to an address a
# `$websocket` filter names and to one no filter names, each carrying the
# page's tag (/types-page?tag=T), then, once both sockets have closed or
# failed, reports /report/types-sent?tag=T&lb=&ub= (what sendBeacon
# returned for each: false if the browser refused to send it).
def types_page(tag):
    from urllib.parse import quote
    q = "?tag=" + quote(tag, safe="")
    return ("<!doctype html><title>types page</title><body>types page<script>"
            f"const q = {json.dumps(q)};"
            "const lb = navigator.sendBeacon('/sub/ub-beacon-listed.txt' + q, 'x');"
            "const ub = navigator.sendBeacon('/sub/ub-beacon-unlisted.txt' + q, 'x');"
            "const ws = (n) => new Promise((done) => { try { const w = new WebSocket('wss://' + location.host + "
            "'/sub/' + n + q); w.onerror = w.onclose = () => done(); } catch (e) { done(); } });"
            "Promise.all([ws('ub-ws-listed.x'), ws('ub-ws-unlisted.x')]).then(() => "
            "fetch('/report/types-sent' + q + '&lb=' + lb + '&ub=' + ub, { keepalive: true }));</script>")


# M5 (block lists' element hiding): a page with elements that the stand-in
# lists' hiding filters name (scenarios blocklists-hiding and the ones after
# it): #ub-hide-g (a generic filter), .ub-hide-s (a filter for one site),
# .ub-hide-n (a filter for every site but one), .ub-hide-u (no filter: the
# control), .ub-hide-x and .ub-hide-y (filters with hiding exceptions,
# blocklists-unhide) and .ub-hide-e (a filter for an entity, other.*,
# blocklists-entity). On its load event, before it asks for anything else,
# it reports what each shows as /report/hide?tag=T&g=&s=&n=&u=&x=&y=&e=
# (each element's computed display)
# with the page's own address (&at=). ?frame=<url> puts a frame of that
# address in the page first. By default it loads nothing else. With
# ?loads=plain it loads a script in its <head> and then an image, neither
# listed, before its load event; with ?loads=listed, the stand-in lists'
# listed tracker script (in <head>) and listed ad image instead, each with
# the page's tag (&tag=), so the server's log shows whether they were
# blocked. WebKit adds a list's hiding again on each load a page makes
# (M5, probed), so a page that loads things shows whether an exception
# holds past the page's own load (T21 part C).
HIDE_LOADS = {
    "plain": ("/sub/ub-hide-head.js", "/sub/ub-hide-img.png"),
    "listed": ("/sub/ub-listed-tracker.js", "/sub/ub-listed-ad.png"),
}


def hide_page(tag, frame="", loads=""):
    from urllib.parse import quote
    framed = f"<iframe src={json.dumps(frame)}></iframe>" if frame else ""
    head, body = "", ""
    if loads in HIDE_LOADS:
        q = "?tag=" + quote(tag, safe="")
        script, image = HIDE_LOADS[loads]
        head = f"<head><script src={json.dumps(script + q)}></script></head>"
        body = f"<img src={json.dumps(image + q)}>"
    return ("<!doctype html><title>hide page</title>" + head + "<body>" + body +
            '<div id="ub-hide-g">g</div><div class="ub-hide-s">s</div><div class="ub-hide-n">n</div>'
            '<div class="ub-hide-u">u</div><div class="ub-hide-x">x</div><div class="ub-hide-y">y</div>'
            '<div class="ub-hide-e">e</div>'
            + framed + "<script>"
            "addEventListener('load', () => { const d = (s) => getComputedStyle(document.querySelector(s)).display; "
            f"fetch('/report/hide?' + new URLSearchParams({{ tag: {json.dumps(tag)}, g: d('#ub-hide-g'), "
            "s: d('.ub-hide-s'), n: d('.ub-hide-n'), u: d('.ub-hide-u'), x: d('.ub-hide-x'), "
            "y: d('.ub-hide-y'), e: d('.ub-hide-e'), at: location.href }), "
            "{ keepalive: true }); });</script>")


# M4 T17 (D154): a page that runs, an opener and the page it opens. It
# fetches a listed tracker and an unlisted image every 100 ms, or every
# `every` ms (&every=), numbered (&n=1 is its first) and stamped with the
# page's own clock when it asked (&at=, Date.now(), in ms), with keepalive,
# so a check can read which of them reached the server, whether the page
# still runs, and whether a request that reached the server late was asked
# for before or after a given moment (T19: a keepalive request asked for
# just before a page's view is dropped is still in flight then, and reaches
# the server after). Each load of the page names itself with a random
# &load=, on its requests and its report (Q23: so a late request is known
# to be the old page's or the page's loaded again). It reports
# /report/pair-ready?tag=T&opener=0|1&load=L as it loads (whether it has an
# opener). With `open`, a click anywhere (a button filling the window)
# opens `open` with window.open, keeping the link (no noopener), and
# reports /report/pair-opened?tag=T&handle=0|1. The interval belongs to the
# test page, not to the browser.
def pair_page(tag, open_url, every=100):
    from urllib.parse import quote
    q = "?tag=" + quote(tag, safe="")
    button = ('<style>button { position: fixed; inset: 0; width: 100%; height: 100%; }</style>'
              '<button id="b">open</button>') if open_url else ""
    return ("<!doctype html><title>pair page</title><body>" + button + "<script>"
            f"const open = {json.dumps(open_url)};"
            "const load = Math.random().toString(36).slice(2, 10);"
            f"fetch({json.dumps('/report/pair-ready' + q)} + '&opener=' + (window.opener ? 1 : 0) + '&load=' + load, {{ keepalive: true }});"
            "let n = 0;"
            "setInterval(() => { n++;"
            f" fetch({json.dumps('https://other.test:8443/sub/ub-listed-tracker.json' + q)} + '&n=' + n + '&at=' + Date.now() + '&load=' + load, {{ keepalive: true }}).catch(() => {{}});"
            f" fetch({json.dumps('https://other.test:8443/sub/ub-unlisted.png' + q)} + '&n=' + n + '&at=' + Date.now() + '&load=' + load, {{ keepalive: true }}).catch(() => {{}});"
            f" }}, {int(every)});"
            "if (open) document.getElementById('b').addEventListener('click', () => {"
            " const w = window.open(open);"
            f" fetch({json.dumps('/report/pair-opened' + q)} + '&handle=' + (w ? 1 : 0), {{ keepalive: true }}); }});"
            "</script>")


# M5 T5 (UB-P1's check): a page that, on a click anywhere, asks for a new
# page with no address: window.open() with no arguments (`none`), with an
# empty string (`empty`), or with about:blank (`blank`). It reports what
# window.open gave.
def open_empty_page(how):
    arg = {"none": "", "empty": "''", "blank": "'about:blank'"}[how]
    return ("<!doctype html><title>open empty</title>"
            "<style>button { position: fixed; inset: 0; width: 100%; height: 100%; }</style>"
            '<button id="b">open</button><script>'
            "document.getElementById('b').addEventListener('click', () => {"
            f" const w = window.open({arg});"
            f" fetch('/report/open-empty-{how}-' + (w ? 'handle' : 'null')); }});"
            "</script>")


for _how in ("none", "empty", "blank"):
    PAGES[f"/open-empty-{_how}"] = open_empty_page(_how)


# M5, Q20 (the browser's own dialogs on Linux). Each fills the window with
# #0c0 and acts on a click anywhere (a full-window button), reporting the
# click first as /report/<name>-clicked.
DIALOG_GREEN = ("html, body { margin: 0; height: 100%; background: #0c0; } "
                "button { position: fixed; inset: 0; width: 100%; height: 100%; background: #0c0; border: 0; }")
# Every key the page sees, as /key?name=dk&n=<count>&k=<key>; a click asks
# for /auth from script, whose sign-in box then shows over the page, and
# reports the status it got as /report/dk-auth?s=<status>.
PAGES["/dialog-keys"] = """<!doctype html><title>dialog keys</title><style>""" + DIALOG_GREEN + """</style>
<button id="b"></button><script>
let n = 0;
document.addEventListener('keydown', (e) => fetch('/key?name=dk&n=' + (++n) + '&k=' + encodeURIComponent(e.key), { keepalive: true }));
document.getElementById('b').addEventListener('click', () => {
  fetch('/report/dk-clicked', { keepalive: true });
  fetch('/auth').then(r => fetch('/report/dk-auth?s=' + r.status, { keepalive: true }));
});
</script>"""
# Served from other.test: a click navigates (through other.test's
# /redirect) to the held page /held-page?gate=<gate> on public.test, which
# doesn't commit until released; 1.5 s after the click the page, still
# other.test's, asks a prompt, and reports its answer as
# /report/redirect-answered?r=<answer>.
PAGES["/dialog-after-redirect"] = """<!doctype html><title>dialog after redirect</title><style>""" + DIALOG_GREEN + """</style>
<button id="b"></button><script>
const gate = new URLSearchParams(location.search).get('gate') || 'dar';
document.getElementById('b').addEventListener('click', () => {
  fetch('/report/redirect-clicked', { keepalive: true });
  location.href = '/redirect?to=' + encodeURIComponent('https://public.test:8443/held-page?gate=' + gate + '&tag=dar');
  setTimeout(() => {
    fetch('/report/redirect-asking', { keepalive: true });
    const r = prompt('ub-after-redirect');
    fetch('/report/redirect-answered?r=' + r, { keepalive: true });
  }, 1500);
});
</script>"""
# A page that asks to be left alone (beforeunload); a click navigates to
# /blue?from=leave.
PAGES["/dialog-leave"] = """<!doctype html><title>dialog leave</title><style>""" + DIALOG_GREEN + """</style>
<button id="b"></button><script>
addEventListener('beforeunload', (e) => { e.preventDefault(); e.returnValue = 'ub-leave'; });
document.getElementById('b').addEventListener('click', () => {
  fetch('/report/leave-clicked', { keepalive: true });
  location.href = '/blue?from=leave';
});
</script>"""
# A click asks a prompt whose message is ?n= lines ("line 0" ...), or, with
# &words=1, n words "x" on one line; with &def=<m>, its default text is m
# letters "y" (Q38), and with &defwords=<k>, k words "word " (150
# characters for 30); it reports /report/tall-asking first and
# /report/tall-answered?r=<answer> once answered, the answer encoded, so a
# line break in it reaches the server (an address drops a bare one).
PAGES["/dialog-tall"] = """<!doctype html><title>dialog tall</title><style>""" + DIALOG_GREEN + """</style>
<button id="b"></button><script>
const q = new URLSearchParams(location.search);
document.getElementById('b').addEventListener('click', () => {
  const n = +q.get('n');
  const msg = q.get('words') ? 'x '.repeat(n) : Array.from({length: n}, (_, i) => 'line ' + i).join('\\n');
  fetch('/report/tall-asking', { keepalive: true });
  const def = q.get('def') ? 'y'.repeat(+q.get('def')) : q.get('defwords') ? 'word '.repeat(+q.get('defwords')) : null;
  const r = def === null ? prompt(msg) : prompt(msg, def);
  fetch('/report/tall-answered?r=' + encodeURIComponent(r), { keepalive: true });
});
</script>"""
# Two images behind sign-in boxes of two realms, and one held until the
# harness releases /release/<gate>, so the page's load is still going on
# while both boxes are asked.
PAGES["/dialog-two-sign-ins"] = """<!doctype html><title>two sign-ins</title>
<style>html, body { margin: 0; height: 100%; background: #eef; }</style>
<img src="/auth?realm=one&img=1"><img src="/auth?realm=two&img=2"><script>
document.write('<img src="/hold/' + (new URLSearchParams(location.search).get('gate') || 'two') + '">');
</script>"""
PAGES["/public-to-local"] = "<!doctype html><title>public to local</title>\n" + "\n".join(
    [request_html(k, f"https://other.test:8443/sub/ctl-{k}") for k in REQUEST_KINDS]
    + [request_html(k, f"https://{h}:{port}/sub/{k}-{h}") for h, port in LOCAL_TARGETS for k in REQUEST_KINDS]
    + ['<img src="https://u:p@other.test:8443/sub/ctl-cred">']
    + [f'<img src="https://u:p@{h}:{port}/sub/cred-{h}">' for h, port in LOCAL_TARGETS]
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


def icon_png(rgb, marker):
    """A 16 x 16 PNG of the one colour `rgb` (three bytes), with the text
    `marker` in a tEXt chunk, so a file that keeps the icon's bytes can be
    found by it (the no-page-icons scenario: none should be fetched or kept)."""
    png = solid_png(16, rgb)
    text = b"Comment\x00" + marker.encode()
    import struct
    import zlib
    chunk = struct.pack(">I", len(text)) + b"tEXt" + text + struct.pack(">I", zlib.crc32(b"tEXt" + text))
    return png[:33] + chunk + png[33:]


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
                "ua": self.headers.get("User-Agent", ""),
                "t": _time.time(),
            }
            if self.path.startswith("/lists/"):
                entry["inm"] = self.headers.get("If-None-Match")
                entry["ims"] = self.headers.get("If-Modified-Since")
            with lock, open(LOG, "a") as f:
                f.write(json.dumps(entry) + "\n")
            path = self.path.split("?")[0]
            if path.startswith("/hold/"):
                released = hold_event(path[len("/hold/"):]).wait(HOLD_FOR)
                self._send(200, "text/plain", b"go" if released else b"timeout")
                return
            if path.startswith("/release/"):
                hold_event(path[len("/release/"):]).set()
                self._send(200, "text/plain", b"released")
                return
            if path.startswith("/lists/"):
                self._list(path[len("/lists/"):])
                return
            if path.startswith("/lists-redirect/"):
                self.send_response(302)
                self.send_header("Location", "http://other.test:8080/lists/" + path[len("/lists-redirect/"):])
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path == "/held-page":
                # M4 T17 (D154): a /blocklist-page whose response headers
                # come at once and whose body waits until the harness asks
                # for /release/<gate>: the page is answered (the engine's
                # response decision) but not committed until then. The
                # server's own wait, not the browser's: its deadline only
                # ends a run that has failed.
                from urllib.parse import parse_qs, urlsplit
                qs = parse_qs(urlsplit(self.path).query)
                body = blocklist_page(qs.get("tag", [""])[0]).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.flush()
                # Logged as if asked for, so the harness can wait for the
                # headers to have gone.
                answered = {"port": port, "host": self.headers.get("Host", ""), "cookie": "",
                            "path": f"/held-page-answered?tag={qs.get('tag', [''])[0]}", "t": _time.time()}
                with lock, open(LOG, "a") as f:
                    f.write(json.dumps(answered) + "\n")
                hold_event(qs.get("gate", [""])[0]).wait(HOLD_FOR)
                try:
                    self.wfile.write(body)
                except OSError:
                    pass
                return
            if path == "/pair-page":
                from urllib.parse import parse_qs, urlsplit
                qs = parse_qs(urlsplit(self.path).query)
                self._send(200, "text/html", pair_page(qs.get("tag", [""])[0], qs.get("open", [""])[0],
                                                       int(qs.get("every", ["100"])[0])).encode())
                return
            if path == "/types-page":
                from urllib.parse import parse_qs, urlsplit
                self._send(200, "text/html", types_page(parse_qs(urlsplit(self.path).query).get("tag", [""])[0]).encode())
                return
            if path == "/site-page":
                from urllib.parse import parse_qs, urlsplit
                self._send(200, "text/html", site_page(parse_qs(urlsplit(self.path).query).get("tag", [""])[0]).encode())
                return
            if path in ("/hide-page", "/ub-hide-excepted"):
                from urllib.parse import parse_qs, urlsplit
                qs = parse_qs(urlsplit(self.path).query)
                self._send(200, "text/html",
                           hide_page(qs.get("tag", [""])[0], qs.get("frame", [""])[0], qs.get("loads", [""])[0]).encode())
                return
            # The Develop menu's User Agent (D295): /ua-page?n=<name> is a page
            # whose script asks for /ua-report?n=<name>&ua=<its
            # navigator.userAgent>, so the log holds both the header the page
            # was asked with and what the page itself sees.
            if path == "/ua-page":
                from urllib.parse import parse_qs, urlsplit
                name = parse_qs(urlsplit(self.path).query).get("n", [""])[0]
                safe = "".join(c for c in name if c.isalnum() or c in "-_")
                body = (f"<!doctype html><title>ua {safe}</title><script>new Image().src = '/ua-report?n={safe}&ua=' + "
                        "encodeURIComponent(navigator.userAgent);</script>ua")
                self._send(200, "text/html", body.encode(), {"Cache-Control": "no-store"})
                return
            if path == "/big-page":
                # Show Page Source's limit: a page of 5 MiB, its length said,
                # nearly all of it one comment, so the page is quick to load.
                self._send(200, "text/html", b"<!doctype html><title>big</title><!--" + b"x" * (5 << 20) + b"-->big")
                return
            if path == "/big-unsized":
                # The same with no Content-Length: the body ends with the
                # connection, so the browser learns its size only by reading it.
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    self.wfile.write(b"<!doctype html><title>big</title><!--" + b"x" * (5 << 20) + b"-->big")
                except OSError:
                    pass
                self.close_connection = True
                return
            if path == "/ua-report":
                self._send(200, "text/plain", b"ok", {"Cache-Control": "no-store"})
                return
            # M5 part 2, T6 (D167, D168, D180): the trusted store, the
            # history and clearing. /cookie-named?n=<name> sets the long-lived
            # cookie <name>=yes (a day, Path=/), so each run's cookies can be
            # told apart by name; /hist?n=<name> is a page titled "hist
            # <name>", for the history; /hist-frame is one titled "hist frame"
            # holding a frame of /hist?n=inner, a load that isn't top-level;
            # /cache-page?n=<name> is a page holding /cached-res, an image the
            # browser may keep for a day (Cache-Control), so whether the
            # browser asked for it again shows whether its cache held it.
            if path in ("/cookie-named", "/hist", "/hist-frame", "/cache-page", "/cached-res"):
                from urllib.parse import parse_qs, urlsplit
                name = parse_qs(urlsplit(self.path).query).get("n", [""])[0]
                safe = "".join(c for c in name if c.isalnum() or c in "-_")
                if path == "/cookie-named":
                    self._send(200, "text/html", f"<!doctype html><title>cookie {safe}</title>set".encode(),
                               {"Set-Cookie": f"{safe}=yes; Max-Age=86400; Path=/"})
                elif path == "/hist":
                    self._send(200, "text/html", f"<!doctype html><title>hist {safe}</title>hist".encode())
                elif path == "/hist-frame":
                    self._send(200, "text/html",
                               b'<!doctype html><title>hist frame</title><iframe src="/hist?n=inner"></iframe>')
                elif path == "/cache-page":
                    self._send(200, "text/html",
                               f'<!doctype html><title>cache {safe}</title><img src="/cached-res">'.encode())
                else:
                    self._send(200, "image/png", PIXEL, {"Cache-Control": "max-age=86400"})
                return
            # The no-page-icons scenario (D170 reopened): /icon-page?icon=<address>
            # is a page whose <link rel="icon"> names that address;
            # /icon/<name>.png?c=<rrggbb> is a 16 x 16 PNG of that colour,
            # marked "mkicon-<name>" (icon_png); /favicon.ico is a blue one,
            # marked "mkicon-fallback", on other.test only, and nowhere else
            # (404), so a request for an icon would show in the log.
            if path == "/icon-page":
                from html import escape
                from urllib.parse import parse_qs, urlsplit
                icon = parse_qs(urlsplit(self.path).query).get("icon", [""])[0]
                self._send(200, "text/html", f'<!doctype html><title>icon page</title>'
                           f'<link rel="icon" href="{escape(icon)}">icon page'.encode())
                return
            if path.startswith("/icon/"):
                from urllib.parse import parse_qs, urlsplit
                colour = parse_qs(urlsplit(self.path).query).get("c", ["808080"])[0]
                name = "".join(c for c in path[len("/icon/"):].rsplit(".", 1)[0] if c.isalnum() or c in "-_")
                self._send(200, "image/png", icon_png(bytes.fromhex(colour), f"mkicon-{name}"))
                return
            if path == "/favicon.ico":
                if self.headers.get("Host", "").startswith("other.test"):
                    self._send(200, "image/png", icon_png(b"\x00\x00\xff", "mkicon-fallback"))
                else:
                    self._send(404, "text/plain", b"no icon")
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
                # ?realm=<name> names another realm (M5, Q20), with the
                # same credentials.
                from urllib.parse import parse_qs, urlsplit
                realm = parse_qs(urlsplit(self.path).query).get("realm", ["ub-test"])[0]
                want = "Basic " + base64.b64encode(b"ub-user:ub-pass").decode()
                if self.headers.get("Authorization", "") == want:
                    self._send(200, "text/html", b"<!doctype html><title>auth ok</title>signed in")
                else:
                    self._send(401, "text/html", b"<!doctype html><title>auth</title>no",
                               {"WWW-Authenticate": f'Basic realm="{realm}"'})
                return
            if path == "/dragged-out.png":
                self._send(200, "image/png", solid_png(120, (200, 60, 30)))
                return
            if path.startswith("/media/"):
                # B61: media a page shows, by the name's extension: .png an
                # image, .wav a sound.
                kind = path.rsplit(".", 1)[-1]
                if kind == "png":
                    self._send(200, "image/png", solid_png(120, (30, 90, 200)))
                elif kind == "wav":
                    self._send(200, "audio/wav", wav_bytes())
                else:
                    self._send(404, "text/plain", b"no such media")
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
                # &inner=img|video|audio&src=<url> (B61, the link menu's
                # Download items): the link wraps that element, filling it,
                # with <url> as its source. A video or audio element reports
                # /report/media-ready once it has loaded its metadata
                # (`loadedmetadata`): WebKit offers Download Video or Download
                # Audio only for media it has loaded.
                to = q.get("to", [""])[0]
                target = q.get("target", [""])[0]
                tattr = f' target="{html.escape(target, quote=True)}"' if target else ""
                # W1: &base=<name> gives the page <base target>; &download=1
                # gives the link a download attribute; &swap=<url> has the
                # page's script change the link's address as it is pressed;
                # &sandbox=1 serves the page sandboxed (CSP), its origin
                # opaque.
                base = q.get("base", [""])[0]
                bhead = f'<base target="{html.escape(base, quote=True)}">' if base else ""
                if q.get("download") == ["1"]:
                    tattr += " download"
                swap = q.get("swap", [""])[0]
                # &move=<url>: a second link, to <url>, under the first;
                # as the first is pressed, the page moves what was pressed
                # into the second and takes the first away, so the click
                # lands on another link than the one pressed.
                move = q.get("move", [""])[0]
                moved = (f'<a id="d" href="{html.escape(move, quote=True)}" style="z-index:-1"></a>' if move else "")
                csp = {"Content-Security-Policy": "sandbox allow-scripts"} if q.get("sandbox") == ["1"] else None
                inner = q.get("inner", [""])[0]
                src = html.escape(q.get("src", [""])[0], quote=True)
                content = {"": "link", "img": f'<img src="{src}">', "video": f'<video src="{src}"></video>',
                           "audio": f'<audio controls src="{src}"></audio>'}[inner]
                if move:
                    content = '<span id="s" style="display:block;width:100%;height:100%">link</span>'
                body = (
                    f"<!doctype html><title>link</title>{bhead}"
                    "<style>a { position: fixed; inset: 0; display: block; background: #eef; }"
                    " a > * { display: block; width: 100%; height: 100%; }</style>"
                    f'<a id="a" href="{html.escape(to, quote=True)}"{tattr}>{content}</a>{moved}<script>'
                    "document.getElementById('a').addEventListener('click', () => "
                    "fetch('/report/link-clicked', { keepalive: true }));"
                    "for (const m of document.querySelectorAll('video, audio')) m.addEventListener('loadedmetadata', () => "
                    "fetch('/report/media-ready', { keepalive: true }));"
                    + ("" if q.get("synthetic") != ["1"] else
                       # &synthetic=1 (W1): once loaded, the page's own
                       # script clicks the link, by click() and by
                       # dispatchEvent, then reports that it did.
                       "addEventListener('load', () => { const a = document.getElementById('a');"
                       " a.click(); a.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));"
                       " fetch('/report/synthetic-clicked', { keepalive: true }); });")
                    + ("" if not move else
                       "document.getElementById('a').addEventListener('pointerdown', () => {"
                       " document.getElementById('d').appendChild(document.getElementById('s'));"
                       " document.getElementById('a').remove(); fetch('/report/moved', { keepalive: true }); });")
                    + ("" if q.get("push") != ["1"] else
                       # &push=1: once loaded, the page changes its
                       # address by pushState (a new query), and says
                       # whether that was allowed.
                       "try { history.pushState(null, '', location.pathname + location.search + '&pushed=1');"
                       " fetch('/report/pushed', { keepalive: true }); }"
                       " catch (e) { fetch('/report/push-refused', { keepalive: true }); }")
                    + ("" if not q.get("img") else
                       # &img=<gate>: an image held until the harness
                       # releases <gate>, so the page commits but doesn't
                       # finish loading.
                       f"document.body.appendChild(Object.assign(new Image(), {{ src: '/hold/' + {json.dumps(q.get('img')[0])} }}));")
                    + ("" if q.get("report") != ["1"] else
                       # &report=1: the page reports each click and
                       # auxclick on its link, its button and the
                       # modifiers the engine gave it, and whether its
                       # default was prevented by the time it bubbled;
                       # and each key pressed, its key and the state of
                       # Meta, OS and Super as the engine gives them (0
                       # where it doesn't know the name). Every report is
                       # numbered in the page's own order (n).
                       "let reportN = 0; const held = (e, m) => { try { return +e.getModifierState(m); } catch (x) { return 0; } };"
                       "for (const t of ['click', 'auxclick', 'pointerdown', 'pointerup']) document.getElementById('a').addEventListener(t, (e) => "
                       "fetch(`/report/link-${t}?button=${e.button}&ctrl=${+e.ctrlKey}&shift=${+e.shiftKey}"
                       "&alt=${+e.altKey}&meta=${+e.metaKey}&prevented=${+e.defaultPrevented}&n=${++reportN}&at=${Date.now()}`, { keepalive: true }));"
                       "addEventListener('keydown', (e) => fetch(`/report/link-keydown?key=${encodeURIComponent(e.key)}"
                       "&meta=${held(e, 'Meta')}&os=${held(e, 'OS')}&super=${held(e, 'Super')}&n=${++reportN}`, { keepalive: true }), true);")
                    + ("" if not swap else
                       "document.getElementById('a').addEventListener('pointerdown', (e) => {"
                       f" e.currentTarget.href = {json.dumps(swap)}; fetch('/report/swapped', {{ keepalive: true }}); }});")
                    + "</script>"
                )
                self._send(200, "text/html", body.encode(), csp)
                return
            if path == "/frame-link":
                # /frame-link?to=<url> (W1): a frame filling the window,
                # holding this server's /link?to=<url>, an https page.
                from urllib.parse import parse_qs, urlsplit
                import html
                to = parse_qs(urlsplit(self.path).query).get("to", [""])[0]
                from urllib.parse import quote
                inner = "/link?to=" + quote(to, safe="")
                body = ("<!doctype html><title>frame link</title>"
                        "<style>iframe{position:fixed;inset:0;width:100%;height:100%;border:0}</style>"
                        f'<iframe src="{html.escape(inner, quote=True)}"></iframe>')
                self._send(200, "text/html", body.encode())
                return
            if path == "/no-content":
                # A 204: the server answers with nothing to show.
                self.send_response(204)
                self.end_headers()
                return
            if path.startswith("/redirect"):
                from urllib.parse import unquote
                target = unquote(self.path.split("to=", 1)[1]) if "to=" in self.path else "/"
                self.send_response(302)
                self.send_header("Location", target)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path == "/nav-repeat":
                # /nav-repeat?n=<n>&to=<url>: sends the top-level page to
                # <url> n times, 80 ms apart, from load (a redirect loop to
                # an address the browser refuses, which leaves the page
                # where it is each time), then reports /report/nav-repeat-done
                # (`to` last: it takes the rest of the query).
                from urllib.parse import parse_qs, unquote, urlsplit
                target = unquote(self.path.split("to=", 1)[1]) if "to=" in self.path else ""
                n = int(parse_qs(urlsplit(self.path.split("to=", 1)[0]).query).get("n", ["12"])[0])
                body = (
                    "<!doctype html><title>nav repeat</title><body><script>"
                    f"let i = 0; const t = setInterval(() => {{ location.href = {json.dumps(target)};"
                    f" if (++i >= {n}) {{ clearInterval(t); fetch('/report/nav-repeat-done'); }} }}, 80);"
                    "</script>"
                )
                self._send(200, "text/html", body.encode())
                return
            if path.startswith("/nav"):
                # /nav?to=<url>: navigate the top-level page to <url> after load;
                # /nav?post=1&to=<url>: submit a POST form to <url> instead;
                # /nav?after=<ms>&to=<url>: after <ms> ms, not 300 (`after`
                # before `to`, which takes the rest of the query).
                target = self.path.split("to=", 1)[1] if "to=" in self.path else ""
                from urllib.parse import parse_qs, urlsplit
                after = int(parse_qs(urlsplit(self.path.split("to=", 1)[0]).query).get("after", ["300"])[0])
                from urllib.parse import unquote
                go = (f"location.href = {json.dumps(unquote(target))};" if "post=1" not in self.path else
                      "const f = document.createElement('form'); f.method = 'post'; "
                      f"f.action = {json.dumps(unquote(target))}; document.body.appendChild(f); f.submit();")
                body = (
                    "<!doctype html><title>nav</title><body><script>"
                    "fetch('/report/nav-ran');"
                    f"setTimeout(() => {{ {go} }}, {after});"
                    "</script>"
                )
                self._send(200, "text/html", body.encode())
            elif path == "/keys":
                # /keys?name=N: reports every key pressed in the page as
                # /key?name=N&n=<its number, from 1>&k=<key>. Two fields and
                # a link, so Tab has somewhere to go inside the page. The
                # reports are separate fetches, which can reach the server
                # out of order; the number gives the order the page saw.
                # With prevent=1 the page also takes every key it sees, once
                # it has reported it (preventDefault): the keys scenario's
                # page that tries to take the browser's keys (D166).
                from urllib.parse import parse_qs, urlsplit
                query = parse_qs(urlsplit(self.path).query)
                name = query.get("name", ["?"])[0]
                take = ("document.addEventListener('keydown', (e) => e.preventDefault());"
                        if query.get("prevent") == ["1"] else "")
                body = (
                    f"<!doctype html><title>keys {name}</title><input id=a><input id=b><a href=#x>link</a><script>"
                    f"let n = 0; document.addEventListener('keydown', (e) => fetch('/key?name={name}&n=' + (++n) + '&k=' + "
                    "encodeURIComponent(e.key), { keepalive: true }));"
                    f"{take}</script>"
                )
                self._send(200, "text/html", body.encode())
            elif path == "/find":
                # /find?name=N (M5 part 2 T5, D139): three "apple"s in one
                # paragraph, at 0, 11 and 22, on a white page. It reports
                # to the server, as /find-report?name=N&…, what the
                # scenarios watch from outside the browser: its width in
                # CSS pixels when it loads and on every resize (`w`, which
                # the engine's zoom changes), where the selection starts in
                # the paragraph whenever it changes (`at`, -1 elsewhere,
                # with its text, `sel`: the engine's find selects the
                # match), and each key pressed in it (`key`). A double
                # click asks for full screen with &fs=1 (`fs`, 1 granted, 0 refused).
                from urllib.parse import parse_qs, urlsplit
                query = parse_qs(urlsplit(self.path).query)
                name, full = query.get("name", ["?"])[0], query.get("fs") == ["1"]
                body = (
                    f"<!doctype html><title>find {name}</title>"
                    "<style>html, body { margin: 0; background: #fff; color: #000; font: 20px sans-serif; }"
                    " p { margin: 8px; }</style><p id=t>apple one. apple two. apple three.</p><script>"
                    f"const report = (q) => fetch('/find-report?name={name}&' + q, {{ keepalive: true }});"
                    "const t = document.getElementById('t').firstChild;"
                    "document.addEventListener('selectionchange', () => { const s = getSelection();"
                    " const at = s.anchorNode === t ? Math.min(s.anchorOffset, s.focusOffset) : -1;"
                    " report('at=' + at + '&sel=' + encodeURIComponent(s.toString())); });"
                    "document.addEventListener('keydown', (e) => report('key=' + encodeURIComponent(e.key)));"
                    "addEventListener('resize', () => report('w=' + innerWidth));"
                    + ("document.addEventListener('dblclick', () => document.documentElement.requestFullscreen()"
                       ".then(() => report('fs=1'), () => report('fs=0')));" if full else "") +
                    "report('loaded=1&w=' + innerWidth);</script>"
                )
                self._send(200, "text/html", body.encode())
            elif path == "/anchor-src":
                # The browser's anchoring script, for /anchor-sim.
                root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
                with open(os.path.join(root, "assets", "content", "anchoring.js"), "rb") as f:
                    self._send(200, "text/javascript", f.read())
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
            /dl/release   lets /dl/slow?gate=<gate> go on.

            Two more for any but /dl/gzip: `length=none` sends no
            Content-Length (the response is HTTP/1.0, so its end is the
            connection's close), a download of a size not given; and
            `encoding=<value>` sends that Content-Encoding (`identity`, the
            bytes as they are) over the plain body."""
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
            if "encoding" in q:
                self.send_header("Content-Encoding", q["encoding"])
            if q.get("length") != "none":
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
