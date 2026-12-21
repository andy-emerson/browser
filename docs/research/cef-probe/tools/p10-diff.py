"""python3 -I p10-diff.py A.json B.json: the checks where two p10.html results differ.
Each file is either the page's JSON or an object with it under "result"."""
import json, sys
def load(p):
    d = json.load(open(p)); return d.get("result", d)
def flat(x, p=""):
    out = {}
    if isinstance(x, dict):
        for k, v in x.items(): out.update(flat(v, f"{p}.{k}" if p else k))
    elif isinstance(x, list): out[p] = json.dumps(x)[:160]
    else: out[p] = x
    return out
a, b = flat(load(sys.argv[1])), flat(load(sys.argv[2]))
for k in sorted(set(a) | set(b)):
    if k.startswith("generatedAt") or "elapsed" in k.lower() or k.endswith(".ms"): continue
    if a.get(k) != b.get(k): print(f"{k}\n   A: {a.get(k)}\n   B: {b.get(k)}")
