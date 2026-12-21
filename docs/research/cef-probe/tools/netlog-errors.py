"""python3 -I netlog-errors.py <netlog.json> <url part>...: failed requests whose URL contains a part.
Tolerates a net log cut off by a killed process."""
import json, sys
t = open(sys.argv[1]).read().rstrip()
try:
    d = json.loads(t)
except json.JSONDecodeError:
    d = json.loads(t.rstrip(",\n") + "]}")
c = d["constants"]; err = {v: k for k, v in c["netError"].items()}; types = {v: k for k, v in c["logEventTypes"].items()}
urls, seen = {}, set()
for e in d["events"]:
    p = e.get("params", {}); sid = e["source"]["id"]
    if "url" in p: urls.setdefault(sid, p["url"])
    u = urls.get(sid, "")
    if p.get("net_error", 0) < 0 and any(x in u for x in sys.argv[2:]):
        k = (types.get(e["type"]), err.get(p["net_error"]), u[:110])
        if k not in seen: seen.add(k); print(*k)
