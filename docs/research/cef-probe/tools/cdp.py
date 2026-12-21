"""A stdlib-only CDP client for the probe (throwaway; used where Playwright is absent).

python3 -I cdp.py PORT version
python3 -I cdp.py PORT list
python3 -I cdp.py PORT eval URLPART EXPR          Runtime.evaluate (awaits promises), prints JSON
python3 -I cdp.py PORT click URLPART SELECTOR     a real (CDP Input) mouse click at the element's centre
python3 -I cdp.py PORT shot URLPART FILE.png      Page.captureScreenshot
python3 -I cdp.py PORT wait URLPART EXPR SECONDS  poll EXPR until truthy
"""
import base64, hashlib, json, os, socket, struct, sys, time, urllib.request


def http(port, path, method="GET"):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method)
    return json.load(urllib.request.urlopen(req, timeout=10))


class WS:
    def __init__(self, url):
        hostport, path = url[len("ws://"):].split("/", 1)
        host, port = hostport.split(":")
        self.s = socket.create_connection((host, int(port)), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET /{path} HTTP/1.1\r\nHost: {hostport}\r\nUpgrade: websocket\r\n"
                        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            resp += self.s.recv(1)
        assert b" 101 " in resp.split(b"\r\n")[0], resp
        self.id = 0

    def _recv_exact(self, n):
        b = b""
        while len(b) < n:
            c = self.s.recv(n - len(b))
            if not c:
                raise EOFError
            b += c
        return b

    def send(self, obj):
        data = json.dumps(obj).encode()
        hdr = bytes([0x81])
        n = len(data)
        if n < 126:
            hdr += bytes([0x80 | n])
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        self.s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        msg = b""
        while True:
            b1, b2 = self._recv_exact(2)
            n = b2 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._recv_exact(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._recv_exact(8))[0]
            msg += self._recv_exact(n)
            if b1 & 0x80:
                return json.loads(msg)

    def call(self, method, **params):
        self.id += 1
        self.send({"id": self.id, "method": method, "params": params})
        while True:
            m = self.recv()
            if m.get("id") == self.id:
                if "error" in m:
                    raise RuntimeError(m["error"])
                return m["result"]


def page(port, part):
    for t in http(port, "/json/list"):
        # A part starting with '$' must end the URL; otherwise it may appear anywhere.
        hit = t["url"].endswith(part[1:]) if part.startswith("$") else part in t["url"]
        if t["type"] == "page" and hit:
            return WS(t["webSocketDebuggerUrl"])
    raise SystemExit(f"no page with {part!r}")


def evaluate(ws, expr):
    r = ws.call("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
    return r.get("result", {}).get("value", r)


def main():
    port, cmd, *rest = sys.argv[1:]
    if cmd == "version":
        print(json.dumps(http(port, "/json/version"), indent=1))
    elif cmd == "list":
        for t in http(port, "/json/list"):
            print(t["type"], t["url"][:120], "|", t["title"][:60])
    elif cmd == "eval":
        print(json.dumps(evaluate(page(port, rest[0]), rest[1])))
    elif cmd == "wait":
        ws, deadline = page(port, rest[0]), time.time() + float(rest[2])
        while time.time() < deadline:
            v = evaluate(ws, rest[1])
            if v:
                print(json.dumps(v)); return
            time.sleep(0.5)
        print("TIMEOUT"); sys.exit(1)
    elif cmd == "click":
        ws = page(port, rest[0])
        r = evaluate(ws, f"(() => {{ const r = document.querySelector({json.dumps(rest[1])}).getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()")
        x, y = r
        for t in ("mousePressed", "mouseReleased"):
            ws.call("Input.dispatchMouseEvent", type=t, x=x, y=y, button="left", clickCount=1)
        print(f"clicked {rest[1]} at {x:.0f},{y:.0f}")
    elif cmd == "shot":
        data = page(port, rest[0]).call("Page.captureScreenshot", format="png")["data"]
        open(rest[1], "wb").write(base64.b64decode(data))
        print("wrote", rest[1])


if __name__ == "__main__":
    main()
