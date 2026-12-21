"""python3 -I p8-strace.py <strace file>: network use seen in an strace of the probe.

Prints every connect() to an IP address, loopback included (the proxy is 127.0.0.1:8888), and
the names in DNS queries: only sendto() on a socket that the same process connected to port 53.
"""
import re, sys, collections
dest, dns_fds, names = collections.Counter(), set(), collections.Counter()
conn = re.compile(r'^(\d+) +connect\((\d+), \{sa_family=AF_INET6?, sin6?_port=htons\((\d+)\).*?(?:inet_addr\("|inet_pton\(AF_INET6, ")([^"]+)"')
send = re.compile(r'^(\d+) +sendto\((\d+), "((?:[^"\\]|\\.)*)"')
for line in open(sys.argv[1], errors="replace"):
    m = conn.match(line)
    if m:
        pid, fd, port, addr = m.groups()
        dest[(addr, port)] += 1
        (dns_fds.add if port == "53" else dns_fds.discard)((pid, fd))
        continue
    m = send.match(line)
    if m and (m.group(1), m.group(2)) in dns_fds:
        raw = m.group(3).encode().decode("unicode_escape").encode("latin-1")
        i, labels = 12, []
        while i < len(raw) and raw[i] and len(labels) < 20:
            n = raw[i]; labels.append(raw[i + 1:i + 1 + n].decode("latin-1")); i += 1 + n
        names[".".join(labels) + ("" if i < len(raw) else " (truncated)")] += 1
for (addr, port), n in dest.most_common():
    print(f"connect {addr}:{port} x{n}")
for n, c in names.most_common():
    print(f"dns query {n} x{c}")
