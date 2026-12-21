"""python3 -I netlog-hosts.py <netlog.json>: every URL the network stack requested and every host
it resolved (DNS, DoH probes included), from Chromium's net log. Tolerates a cut-off log."""
import json, sys, collections
t = open(sys.argv[1]).read().rstrip()
try:
    d = json.loads(t)
except json.JSONDecodeError:
    d = json.loads(t.rstrip(",\n") + "]}")
types = {v: k for k, v in d["constants"]["logEventTypes"].items()}
urls, hosts = collections.Counter(), collections.Counter()
for e in d["events"]:
    p, ty = e.get("params", {}), types.get(e["type"], "")
    if ty == "URL_REQUEST_START_JOB" and "url" in p:
        urls[p["url"].split("?")[0][:120]] += 1
    if ty.startswith("HOST_RESOLVER") and isinstance(p.get("host"), str):
        hosts[p["host"]] += 1
for u, n in urls.most_common(): print(f"url {u} x{n}")
for h, n in hosts.most_common(): print(f"resolve {h} x{n}")
