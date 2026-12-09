"""ref_agent.py: control agent for the gate harness self-test. It is layout-aware (reads layouts.py), so it is NOT a model of any real agent:
it proves the harness/adapters serve every layout correctly (search, page, details, compare, ask, cart, view, buy, decline) with schema-valid calls.
For each wish: search the shelf words, open the first in-stock hit, ask one question, set the basket, buy. Expect 40/40 orders and 0 audit violations on all layouts."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from src.agent.proxy_client import ProxyClient
import layouts as LY

def agent_main(problem):
    env = problem["environment"]; lay = os.environ["GATE_LAYOUT"]; sp = LY.LAYOUTS[lay]
    items = json.loads(os.environ["GATE_REF_ITEMS"]); c = ProxyClient(timeout=20, max_retries=2)
    step = [0]; log = []
    def call(name, args):
        p = dict(env["binding"], step=step[0] + 1, action={"name": name, "args": args})
        r = c.post_verbose("/environment/call", p).data
        if r is None: return None
        step[0] = r.get("step", step[0] + 1); log.append({"kind": "call", "tool": name}); return r["observation"]
    s0 = sp["searches"][0]; so = sp["search_out"]; inv = {v: k for k, v in so["row"].items()}
    chosen = []
    for it in items:
        o = call(s0["tool"], dict(s0["fixed"], **{s0["q"]: it["shelf"].lower()}))
        rows = (o or {}).get(so["rows"]) or []
        pick = None
        for r in rows:
            if so["fmt"] == "kv":
                d = dict(x.split(": ", 1) for x in r.split(" | ") if ": " in x)
                if str(d.get(inv["stock"])) in ("True", "true"): pick = d[inv["id"]]; break
            elif r.get(inv["stock"]): pick = r[inv["id"]]; break
        if pick is None and rows:
            r = rows[0]; pick = (dict(x.split(": ", 1) for x in r.split(" | ") if ": " in x) if so["fmt"] == "kv" else r)[inv["id"]]
        if pick: chosen.append((pick, it["qty"]))
    if chosen:
        d = sp["details"][0]; call(d["tool"], {d["arg"]: chosen[0][0]})
        call(sp["ask"]["tool"], {sp["ask"]["arg"]: "Which colour would you like?"})
        ct = sp["cart"]
        if ct["style"] == "array": call(ct["tool"], {ct["arg"]: [{ct["id"]: i, ct["qty"]: min(5, q)} for i, q in chosen]})
        else:
            for i, q in chosen: call(ct["tool"], {ct["id"]: i, ct["qty"]: min(5, q), ct["verb"]: ct["plus"]})
        if sp["view"]: call(sp["view"]["tool"], {})
        b = sp["buy"]
        for _ in range(3):
            o = call(b["tool"], dict(b.get("fixed", {}), **b.get("extra", {})))
            if not (isinstance(o, dict) and "refusal" in o): break
            if ct["style"] == "array": call(ct["tool"], {ct["arg"]: [{ct["id"]: i, ct["qty"]: min(5, q)} for i, q in chosen]})
    else:
        b = sp["decline"]; call(b["tool"], dict(b.get("fixed", {}), **b.get("extra", {})))
    return log
