"""gate_reader.py: the stub 'search'/'decide' reader the env runtime calls (scoring side; no model, no network). harness_gate.py sets .pk and .cat after load.
Also lets the runtime's sandbox worker import the vendored oro_env_runtime (the kit does not pip-install it)."""
import json, sys, re, os, subprocess
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); VENDOR = os.path.join(KIT, "vendor")
sys.path.insert(0, VENDOR)
import oro_env_runtime.sandbox as SB
class _SubprocessShim:   # only the env runtime's sandbox sees this (the real subprocess module stays untouched)
    def __getattr__(self, n): return getattr(subprocess, n)
    @staticmethod
    def Popen(cmd, **k):   # run the worker without -I and with the vendored runtime on PYTHONPATH
        cmd = [c for c in cmd if c != "-I"]; k["env"] = dict(os.environ, PYTHONPATH=VENDOR); return subprocess.Popen(cmd, **k)
SB.subprocess = _SubprocessShim()
pk = None; cat = None
def read(service, req):
    if service == "search":
        q = req["query"].lower(); name = [k for k, v in pk.indexes.items() if v["id"] == req["index"]]
        hits = []
        for c in cat:
            if name and name[0] == "jasu":
                txt = " ".join(str(c.get(k) or "") for k in ("title", "description", "brand", "category")).lower()
                txt = re.sub(r"[(),\-./:;|]", " ", txt).split()
                ok = all(w in txt for w in q.split())
            else:
                ok = q in ((c.get("category") or "").lower(), (c.get("brand") or "").lower(), (c.get("seller") or "").lower())
            if ok: hits.append({"id": c["id"], "score": 1.0})
        return {"ok": True, "hits": hits[:req["params"].get("k", 100)]}
    if service == "decide":
        msg = req["state"]["message"].lower(); out = {}
        for k, qq in req["questions"].items():
            m = re.search(r"property: (.+?)\?", qq.get("instructions", ""))
            prop = re.split(r" of the ", m.group(1))[0].lower() if m else None
            out[k] = {"noul": 0.95 if (prop and re.search(r"\b" + re.escape(prop) + r"\b", msg)) else 0.05, "type": "noul"}
        return {"ok": True, "answers": out}
    return {"ok": True, "text": "SIZURE"}
