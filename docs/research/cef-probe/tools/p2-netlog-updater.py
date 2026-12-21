"""p2-netlog-updater.py <netlog.json>: proxy changes, and each update.googleapis.com request's
start (s from the log's first event), its proxy, and how it ended (net error, if any)."""
import json, sys
d = json.load(open(sys.argv[1]))
c = d["constants"]
et = {v: k for k, v in c["logEventTypes"].items()}
ne = {v: k for k, v in c.get("netError", {}).items()}
t0 = int(d["events"][0]["time"])
src = {}
for e in d["events"]:
    t = (int(e["time"]) - t0) / 1000
    p = e.get("params", {}) or {}
    name = et[e["type"]]
    sid = e["source"]["id"]
    if name == "PROXY_CONFIG_CHANGED":
        nc = p.get("new_config", {})
        print(f"{t:6.1f} proxy config -> {'PAC' if 'pac_url' in nc else nc}")
    if name == "REQUEST_ALIVE" and "update.googleapis.com" in p.get("url", ""):
        src[sid] = p["url"].split("?")[0]
        print(f"{t:6.1f} request {src[sid]} (source {sid})")
    if sid in src and name in ("PROXY_RESOLUTION_SERVICE_RESOLVED_PROXY_LIST", "HTTP_STREAM_JOB_CONTROLLER_PROXY_SERVER_RESOLVED"):
        print(f"{t:6.1f}   source {sid} proxy {p.get('proxy_info') or p.get('proxy_server') or p}")
    if sid in src and "net_error" in p and name in ("URL_REQUEST_START_JOB", "REQUEST_ALIVE", "FAILED", "CORS_REQUEST"):
        print(f"{t:6.1f}   source {sid} ended {ne.get(p['net_error'], p['net_error'])}")
