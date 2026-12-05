#!/usr/bin/env python3
"""What WebKitGTK leaves behind when a download is cut off, and whether
it can fetch the rest itself (D101's measurement, docs/measurements/measurements-m4.md).

Linux only. Needs WebKitGTK 4.1's GObject bindings (python3-gi,
gir1.2-webkit2-4.1) and a display (run under xvfb-run). Usage:

    xvfb-run -a python3 -I tests/measure/resume_probe.py

A local HTTP server on 127.0.0.1 stands in for a site. It serves a
100,000-byte file with an ETag and `Accept-Ranges: bytes`, in three ways:

- `cut`: promises 100,000 bytes, sends 20,000, then closes cleanly;
- `reset`: the same, but the connection is reset (RST);
- `range`: honours `Range` (with a matching `If-Range`, or none),
  answering 206 with the rest.

Probes, each through WebKit's own download machinery in an ephemeral
context:

1. a cut download: which signals WebKit sends, how many bytes it says
   arrived, what is in the folder while it runs (at `created-destination`)
   and afterwards, and whether a hard link made to WebKit's partial file
   at `created-destination` still holds the bytes after WebKit deletes it;
2. a reset download: the same;
3. whether WebKit can ask for the rest itself: a `URIRequest` with
   `Range` and `If-Range` headers loaded in a view, what reaches the
   server, and what WebKit saves from the 206 answer.

Prints one JSON object. Writes only into a temporary folder it deletes.
"""
import json
import shutil
import socket
import struct
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import GLib, Gtk, WebKit2  # noqa: E402

SIZE, FIRST, ETAG = 100_000, 20_000, '"v1"'
BODY = bytes((i * 7) % 251 for i in range(SIZE))
SEEN = []  # (path, headers) of every request the server got


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def do_GET(self):
        SEEN.append((self.path, {k: v for k, v in self.headers.items()}))
        kind = self.path.split("?")[0].strip("/").split("/")[0]
        rng, if_range = self.headers.get("Range"), self.headers.get("If-Range")
        if kind == "range" and rng and rng.startswith("bytes=") and if_range in (None, ETAG):
            start = int(rng[len("bytes="):].split("-")[0])
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{SIZE - 1}/{SIZE}")
            self.send_header("Content-Length", str(SIZE - start))
            body = BODY[start:]
        else:
            self.send_response(200)
            self.send_header("Content-Length", str(SIZE))
            body = BODY if kind == "range" else BODY[:FIRST]
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", f'attachment; filename="{kind}.bin"')
        self.send_header("ETag", ETAG)
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        self.wfile.write(body)
        self.wfile.flush()
        if kind == "reset":
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        if kind in ("cut", "reset"):
            self.close_connection = True
            self.connection.close()


def run_download(start, folder, wait_s=20):
    """Starts a download with `start(on_download)`, follows it to its end,
    and reports its signals and what is in `folder` afterwards."""
    out = {"signals": []}
    loop = GLib.MainLoop()

    def follow(d):
        def decide(d, name):
            d.set_destination(GLib.filename_to_uri(str(folder / name), None))
            return True

        d.connect("decide-destination", decide)

        def created(d, uri):
            out["while-running"] = {p.name: p.stat().st_size for p in sorted(folder.iterdir())}
            for p in folder.iterdir():
                if p.name.endswith(".wkdownload"):
                    keep = folder.parent / f"{folder.name}-kept"
                    keep.hardlink_to(p)
                    out["kept-link"] = keep

        d.connect("created-destination", created)
        d.connect("failed", lambda d, e: out["signals"].append(f"failed: {e.message}"))

        def finished(d):
            out["signals"].append("finished")
            out["received"] = d.get_received_data_length()
            r = d.get_response()
            if r is not None:
                h = r.get_http_headers()
                out["status"] = r.get_status_code()
                out["content-length"] = r.get_content_length()
                out["etag-visible"] = h.get_one("ETag") if h else None
            GLib.idle_add(loop.quit)

        d.connect("finished", finished)

    start(follow)
    GLib.timeout_add_seconds(wait_s, loop.quit)  # a probe's guard, not the browser's
    loop.run()
    out["on-disk"] = {p.name: p.stat().st_size for p in sorted(folder.iterdir())}
    keep = out.pop("kept-link", None)
    if keep is not None:
        data = keep.read_bytes()
        out["kept-link-bytes"] = len(data)
        out["kept-link-is-the-first-bytes"] = data == BODY[:len(data)]
    return out


def main():
    Gtk.init(None)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    scratch = Path(tempfile.mkdtemp(prefix="resume-probe-"))
    result = {"webkitgtk": "%d.%d.%d" % (WebKit2.get_major_version(), WebKit2.get_minor_version(),
                                          WebKit2.get_micro_version()),
              "download-methods": sorted(m for m in dir(WebKit2.Download)
                                         if not m.startswith("_") and ("resum" in m or "pause" in m))}
    try:
        for kind in ("cut", "reset"):
            folder = scratch / kind
            folder.mkdir()
            ctx = WebKit2.WebContext.new_ephemeral()

            def start(follow, ctx=ctx, kind=kind):
                ctx.connect("download-started", lambda _c, d: follow(d))
                ctx.download_uri(f"{base}/{kind}/file")

            result[kind] = run_download(start, folder)

        folder = scratch / "range"
        folder.mkdir()
        ctx = WebKit2.WebContext.new_ephemeral()
        view = WebKit2.WebView.new_with_context(ctx)
        window = Gtk.OffscreenWindow()
        window.add(view)
        window.show_all()

        def policy(_v, decision, kind):
            if kind == WebKit2.PolicyDecisionType.RESPONSE:
                decision.download()
                return True
            return False

        view.connect("decide-policy", policy)
        before = len(SEEN)

        def start(follow):
            ctx.connect("download-started", lambda _c, d: follow(d))
            req = WebKit2.URIRequest.new(f"{base}/range/file")
            h = req.get_http_headers()
            h.append("Range", f"bytes={FIRST}-")
            h.append("If-Range", ETAG)
            view.load_request(req)

        got = run_download(start, folder)
        sent = [hdrs for _p, hdrs in SEEN[before:]]
        got["server-saw-range"] = [s.get("Range") for s in sent]
        got["server-saw-if-range"] = [s.get("If-Range") for s in sent]
        saved = folder / "range.bin"
        got["saved-is-the-rest"] = saved.exists() and saved.read_bytes() == BODY[FIRST:]
        result["webkit-range-request"] = got
    finally:
        server.shutdown()
        shutil.rmtree(scratch, ignore_errors=True)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    sys.exit(main())
