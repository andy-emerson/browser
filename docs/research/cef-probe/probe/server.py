"""Test server for the CEF probe (throwaway). Logs every request as `HIT <host> <path>`.

python3 -I server.py [port]
"""
import http.server
import struct
import sys
import time
import zlib

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8765


def png(w, h, rgb):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


ICON = png(16, 16, (200, 30, 30))

P5 = f"""<!doctype html><html><head><title>p5</title>
<link rel="icon" type="image/png" href="/icon.png"></head>
<body style="font:16px sans-serif">
<p>needle one, needle two, Needle three, needles four, five needle, six needle, seven NEEDLE.</p>
<p><a id="dl" href="/big.bin">download big.bin</a></p>
<p><button id="fs" style="font-size:24px">full screen</button></p>
<p><a id="drag" href="http://127.0.0.1:{PORT}/dragged-link" style="font-size:24px">drag me</a></p>
<div id="drop" style="width:300px;height:120px;border:2px dashed #888">drop here</div>
<script>
document.getElementById('fs').onclick = () =>
  document.documentElement.requestFullscreen().then(
    () => console.log('fullscreen ok element=' + !!document.fullscreenElement + ' size=' + innerWidth + 'x' + innerHeight),
    e => console.log('fullscreen error ' + e));
document.addEventListener('fullscreenchange', () => console.log('fullscreenchange element=' + !!document.fullscreenElement + ' size=' + innerWidth + 'x' + innerHeight));
const d = document.getElementById('drop');
d.addEventListener('dragover', e => e.preventDefault());
d.addEventListener('drop', e => {{ e.preventDefault(); console.log('drop uri=' + e.dataTransfer.getData('text/uri-list') + ' text=' + e.dataTransfer.getData('text/plain')); }});
if (location.search.includes('dialogs')) setTimeout(() => {{
  alert('hello from alert');
  const c = confirm('confirm?');
  const p = prompt('prompt?', 'default-text');
  console.log('dialogs alert-returned confirm=' + c + ' prompt=' + p);
}}, 300);
</script></body></html>"""

P6 = f"""<!doctype html><html><head><title>p6 pending</title></head><body>
<p>page at 127.0.0.1; script from localhost (third party); image from localhost</p>
<script>window.adRan = false;</script>
<script src="http://localhost:{PORT}/ad.js"></script>
<img src="http://localhost:{PORT}/ad.png">
<script>
setTimeout(() => {{ document.title = 'p6 adRan=' + window.adRan; console.log('p6 adRan=' + window.adRan); }}, 500);
</script></body></html>"""

PROFILE = """<!doctype html><html><head><title>profile</title></head><body><script>
const before = 'cookie=' + (document.cookie || '-') + ' ls=' + (localStorage.getItem('k') || '-');
document.cookie = 'k=v-' + Date.now() + '; max-age=86400';
localStorage.setItem('k', 'v-' + Date.now());
document.title = 'profile before: ' + before;
console.log('profile before: ' + before);
</script></body></html>"""

BIG_SIZE = 8 * 1024 * 1024


class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send(self, body, ctype, extra=()):
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        print(f"HIT {self.headers.get('Host')} {self.path}", flush=True)
        p = self.path.split("?")[0]
        if p == "/p5.html":
            self.send(P5.encode(), "text/html")
        elif p == "/p6.html":
            self.send(P6.encode(), "text/html")
        elif p == "/profile.html":
            self.send(PROFILE.encode(), "text/html")
        elif p == "/p10.html":
            self.send(open(sys.argv[2], "rb").read() if len(sys.argv) > 2 else b"", "text/html")
        elif p == "/ad.js":
            self.send(b"window.adRan = true;", "application/javascript")
        elif p in ("/icon.png", "/favicon.ico", "/ad.png"):
            self.send(ICON, "image/png")
        elif p == "/big.bin":
            # 8 MiB in 64 KiB chunks, 80 ms apart: about 10 s.
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", 'attachment; filename="big.bin"')
            self.send_header("Content-Length", str(BIG_SIZE))
            self.end_headers()
            chunk = bytes(range(256)) * 256
            try:
                for _ in range(BIG_SIZE // len(chunk)):
                    self.wfile.write(chunk)
                    self.wfile.flush()
                    time.sleep(0.08)
            except (BrokenPipeError, ConnectionResetError) as e:
                print(f"BIG aborted {e}", flush=True)
            print("BIG done", flush=True)
        else:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()


http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
