"""A logging proxy that refuses everything (throwaway, for P8).

python3 -I logproxy.py <port> <logfile> [cert.pem key.pem]
Each request line is logged as `<seconds since start>\t<method>\t<target>`, then answered 403.
With a certificate, a CONNECT is accepted and its TLS ended here, so the inner request line
(the path) is logged too, as `<t>\tTLS\t<host> <method> <path>`; the probe must then run with
--ignore-certificate-errors. Nothing is forwarded: attempts are recorded, never completed.
"""
import socketserver
import ssl
import sys
import time

PORT, LOG = int(sys.argv[1]), sys.argv[2]
CTX = None
if len(sys.argv) > 4:
    CTX = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    CTX.load_cert_chain(sys.argv[3], sys.argv[4])
T0 = time.time()


def log(*fields):
    with open(LOG, "a") as f:
        f.write(f"{time.time() - T0:.1f}\t" + "\t".join(fields) + "\n")


FORBIDDEN = b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"


class H(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            line = self.rfile.readline(65536).decode("latin-1").strip()
        except Exception:
            return
        if not line:
            return
        method, target = (line.split() + ["", ""])[:2]
        log(method, target)
        if method != "CONNECT" or CTX is None:
            self.wfile.write(FORBIDDEN)
            return
        # Drain the CONNECT headers, accept, end TLS here, log the inner request line.
        while self.rfile.readline(65536) not in (b"\r\n", b"\n", b""):
            pass
        self.wfile.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        self.wfile.flush()
        try:
            tls = CTX.wrap_socket(self.connection, server_side=True)
            tls.settimeout(10)
            data = b""
            while b"\r\n" not in data and len(data) < 65536:
                chunk = tls.recv(4096)
                if not chunk:
                    break
                data += chunk
            inner = data.split(b"\r\n")[0].decode("latin-1")
            if inner.startswith("PRI * HTTP/2"):
                inner = "(HTTP/2 preface; path not read)"
            log("TLS", f"{target} {inner}")
            tls.sendall(FORBIDDEN)
            tls.close()
        except Exception as e:
            log("TLSERR", f"{target} {type(e).__name__}: {e}")


class S(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


S(("127.0.0.1", PORT), H).serve_forever()
