"""harness_gate.py: offline gate harness (ORO Builder, Dec 8 2026). One episode per process.
usage: harness_gate.py <agent.py> <layout> <task_id> <profile> <out.json>      env: NODESC=1 (empty tool descriptions), NOENUM=1 (enums stripped from served schema), CAP4=1 (s160 contrast_products rejects >4)
Same engine as the T2 stub harness (rmix40 packs through oro_env_runtime, scripted stub model, loopback-only network, the agent's REAL vendored ProxyClient),
but the tool surface is a *layout* (layouts.py): the agent is served that layout's tools.json schemas, every call is validated against them
(invalid_arguments-style errors, as the live env), and calls are executed on the task's backend pack through a generic role adapter.
Cells whose backend pack IS the layout (r42/r45/r46/syn) run natively with no adapter. The run records each ProxyClient the agent builds and probes it (liveness)."""
import json, os, sys, time, socket, threading, re, random, importlib.util, traceback, collections
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# ---- network guard: loopback only ----
_real_connect = socket.socket.connect
BLOCKED = []
def _guard(self, addr):
    host = addr[0] if isinstance(addr, tuple) else addr
    if self.family == socket.AF_UNIX or host in ("127.0.0.1", "localhost", "::1"):
        return _real_connect(self, addr)
    BLOCKED.append(str(addr)); raise OSError("gate harness: outbound connection blocked to %r" % (addr,))
socket.socket.connect = _guard
_real_gai = socket.getaddrinfo
def _gai(host, *a, **k):
    if host not in ("127.0.0.1", "localhost", "::1"):
        BLOCKED.append("dns:" + str(host)); raise socket.gaierror("gate harness: DNS blocked for %r" % host)
    return _real_gai(host, *a, **k)
socket.getaddrinfo = _gai
for k in list(os.environ):
    if any(x in k.upper() for x in ("API_KEY", "TOKEN", "OPENROUTER", "NANOGPT", "CHUTES")):
        os.environ.pop(k)
for k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
    os.environ.pop(k, None)
os.environ["NO_PROXY"] = "127.0.0.1,localhost"
KIT = os.path.dirname(HERE); sys.path.insert(1, os.path.join(KIT, "vendor"))
import gate_reader as SBASE
import scorer_store
from oro_env_runtime.pack import load_pack, parse_keyring
from oro_env_runtime.session import Session, grade_episode
import stub_llm_gate as stub_llm
import layouts as LY

agent_file, layout, tid, profile, out = sys.argv[1:6]
NODESC = os.environ.get("NODESC") == "1"; NOENUM = os.environ.get("NOENUM") == "1"; CAP4 = os.environ.get("CAP4") == "1"
SPEC = LY.LAYOUTS[layout]
SCORER = scorer_store.scorer_root()   # private per-run scorer dir (answer keys live here); never passed to the agent process
CELLS = json.load(open(os.path.join(KIT, "data", "packs", "cells.json")))
surf = CELLS[tid]["surface"]
NATIVE = (SPEC["native"] == surf)
R = f"{SCORER}/rmix40-{surf}"
DX = os.environ.get("DX") == "1"; DXC = None   # DX=1: near-miss distractor mode (dx_build.py): distractor catalog rows, procedure sentences / brand in the brief, no-match cells
if DX:
    import dx_build
    R, _dxm = dx_build.ensure(surf); DXC = _dxm["cells"][tid]; _ALLDX = {i for c in _dxm["cells"].values() for i in c["dx"]}
pk = load_pack(R, keyring=parse_keyring(json.load(open(R + "/keys/keyring.json"))))
SBASE.pk = pk; SBASE.cat = [json.loads(l) for l in open(R + "/world/catalog.jsonl")]; CAT = {c["id"]: c for c in SBASE.cat}
if DX:   # the stub store lists this cell's distractors FIRST (text and category search), hides other cells' distractors and, on no-match cells, the key SKUs
    _hid = set(DXC["hidden"]); SBASE.cat = [c for c in SBASE.cat if c["id"] in DXC["dx"]] + [c for c in SBASE.cat if c["id"] not in _ALLDX and c["id"] not in _hid]
_o = SBASE.read
def reader(service, req):
    r = _o(service, req)
    if service == "decide" and "rmix_multi" in req["questions"]:
        m = req["state"]["message"].lower()
        r["answers"]["rmix_multi"] = {"noul": 0.95 if (m.count("?") >= 2 or re.search(r"\b(and|or|also|plus)\b[^?]*\?", m) or m.count(",") >= 2) else 0.05, "type": "noul"}
    return r
cell = json.load(open(R + "/cells.json"))[tid]
sess = Session(pk, tid, "gate-" + profile + "-" + tid, reader)
CACHE = {}; lock = threading.Lock(); LOG = {"env": [], "llm": []}; T0 = time.monotonic()
_ans = json.load(open(f"{R}/answers/{tid}.json"))["answer"]["local_v2"]
_items = []
if _ans.get("pass_carts"):
    for x in _ans["pass_carts"][0].split("|"):
        sku, q = x.rsplit("x", 1); _items.append({"shelf": CAT[sku].get("category") or "", "qty": int(q)})
TASKINFO = {"items": _items, "request": sess.request_text, "budget": cell["budget"], "steps": sess.task["params"]["local_limits"]["steps"]}
stub_llm.DX_BAD = set(DXC["dx"]) if DX else set(); stub_llm.DX_NOMATCH = bool(DXC and DXC["nomatch"])   # the scripted model never picks a distractor itself (it is a stand-in for a competent LLM): distractor buys measure the AGENT's own code paths
LLM = (stub_llm.Stub if profile == "null" else stub_llm.GatePlain)(profile.split("+")[-1] if "+" in profile else profile, layout, LOG, T0, **({} if profile == "null" else {"task": TASKINFO}))

# ================= schema validation (served schema == tools.json of the layout; messages follow the live env) =================
TOOLS_FULL = {t["name"]: t for t in LY.served_tools(layout, False, False)}
def _err(detail): return {"detail": detail, "error": "invalid_arguments"}
def _chk(s, v, path):
    t = s.get("type")
    if t == "string":
        if not isinstance(v, str): return f"{path}: expected string"
        if len(v) < s.get("minLength", 0) or len(v) > s.get("maxLength", 10**9): return f"{path}: string length out of range"
    elif t == "integer":
        if isinstance(v, bool) or not isinstance(v, int): return f"{path}: expected integer"
        if v < s.get("minimum", -10**18) or v > s.get("maximum", 10**18): return f"{path}: value out of range"
    elif t == "number":
        if isinstance(v, bool) or not isinstance(v, (int, float)): return f"{path}: expected number"
    elif t == "boolean":
        if not isinstance(v, bool): return f"{path}: expected boolean"
    elif t == "array":
        if not isinstance(v, list): return f"{path}: expected array"
        if len(v) < s.get("minItems", 0) or len(v) > s.get("maxItems", 10**9): return f"{path}: array length out of range"
        for i, x in enumerate(v):
            e = _chk(s.get("items") or {}, x, f"{path}[{i}]")
            if e: return e
    elif t == "object":
        if not isinstance(v, dict): return f"{path}: expected object"
        return _obj(s, v, path)
    if "enum" in s and v not in s["enum"]: return f"{path}: value is not one of the allowed values"
    return None
def _obj(s, v, path):
    props = s.get("properties") or {}
    for r in s.get("required") or []:
        if r not in v: return f"{path}: missing required property '{r}'"
    for k, x in v.items():
        if k not in props:
            if s.get("additionalProperties") is False: return f"{path}: additional property '{k}' not allowed"
            continue
        e = _chk(props[k], x, f"{path}.{k}")
        if e: return e
    return None
def validate(name, args):
    t = TOOLS_FULL.get(name)
    if t is None: return _err(f"unknown tool '{name}'")
    if not isinstance(args, dict): return _err("$: expected object")
    e = _obj(t["parameters"], args, "$")
    return _err(e) if e else None

# ================= canonical backend over the 4 rmix40 packs =================
BK = {
 "r42": dict(search="HuntListings", text=lambda q: {"MethodType": "freetext", "Needle": q}, aisle=lambda a: {"MethodType": "attributes", "Range": a}, page="Leaf", rows="rows_list", id="id", nxt="continue_with", cnt="num_hits_number",
             det=("ShowItem", "ItemRef"), cmp=("Weigh", "ChosenItems"), say=("SayShopper", "Line"), cart=("AddItem", "BasketLinesList", "Ref", "ItemAmount"), buy=("CloseOrder", {"HowChoice": "commit"}), no=("CloseOrder", {"HowChoice": "pass"}), facts="facts", notes="good_to_know"),
 "r45": dict(search="ItemsSeek", text=lambda q: {"HowType": "text", "FreeQ": q}, aisle=lambda a: {"HowType": "department", "ProductAisle": a}, page="MarkerToken", rows="search_matches", id="product_id_code", nxt="next_token_key", cnt="num_hits_number",
             det=("OfferExamine", "Ref"), cmp=None, say=("BuyerSay", "Text"), cart=("HoldToCart", "SelectionSet", "ItemIdKey", "LineHowMany"), buy=("OrderEnd", {"SearchWay": "buy"}), no=("OrderEnd", {"SearchWay": "abstain"}), facts="facts", notes="seller_notes"),
 "r46": dict(search="Seek", text=lambda q: {"SearchWay": "words", "TextInput": q}, aisle=lambda a: {"SearchWay": "aisle", "Group": a}, page="BookmarkToken", rows="entries", id="item_product_id", nxt="next_page", cnt="result_tally",
             det=("Specs", "ItemIdKey"), cmp=("MatchUpOptions", "PickedListings"), say=("SayShopper", "ChatWords"), cart=("StashSelection", "FullSelection", "WhichId", "AmountWanted"), buy=("FinalizeSelection", {}), no=("AbstainRequest", {}), facts="facts", notes=None),
 "syn": dict(search="Rummage", text=lambda q: {"Mode": "phrase", "Phrase": q}, aisle=lambda a: {"Mode": "shelf", "Shelf": a}, page="Cursor", rows="hits", id="code", nxt="cursor_next", cnt="hit_count",
             det=("Particulars", "Code"), cmp=("SetBeside", "Codes"), say=("TalkToClient", "Utterance"), cart=("PackTrolley", "Contents", "Code", "Count"), buy=("Checkout", {}), no=("Withdraw", {}), facts="attributes", notes=None),
}
class _R:
    def __init__(s, o, f): s.observation, s.finished = o, f
def unwrap(o):
    """backend envelopes: {'observation':X,'refusal':[..]} or two-key obfuscation {list:[..], dict:{..}} -> (inner, rewrap_fn)"""
    if isinstance(o, dict) and "refusal" in o and "observation" in o:
        return o["observation"], (lambda x, o=o: dict(o, observation=x))
    if isinstance(o, dict) and len(o) == 2:
        kl = [k for k, v in o.items() if isinstance(v, list) and all(isinstance(z, str) for z in v)]
        kd = [k for k, v in o.items() if isinstance(v, dict)]
        if len(kl) == 1 and len(kd) == 1:
            return o[kd[0]], (lambda x, o=o, kd=kd[0]: dict(o, **{kd: x}))
    return o, (lambda x: x)
B = BK[surf]
BTOK = {}      # (skey, layout page value) -> backend cursor
HELD = collections.OrderedDict()   # id -> qty (agent-visible basket)
ASKED = [0]
def crow(i, extra=None):
    c = CAT.get(i) or {}
    return {"id": i, "name": c.get("title") or "", "brand": c.get("brand"), "aisle": c.get("category") or "", "desc": c.get("description") or "", "price": c.get("price"),
            "stock": c.get("in_stock"), "seller": c.get("seller"), "notes": c.get("seller_notes"), "facts": c.get("facts") or {}}
def b_search(kind, q, tok):
    args = B["text"](q) if kind == "text" else B["aisle"](q)
    if tok is not None: args[B["page"]] = tok
    r = sess.step(B["search"], args); o = r.observation
    inner, rew = unwrap(o)
    return r, inner, rew
def b_detail(i):
    r = sess.step(B["det"][0], {B["det"][1]: i}); inner, rew = unwrap(r.observation)
    c = crow(i)
    if isinstance(inner, dict):
        if isinstance(inner.get(B["facts"]), dict) and inner.get(B["facts"]): c["facts"] = inner[B["facts"]]
        if B["notes"] and inner.get(B["notes"]) is not None: c["notes"] = inner[B["notes"]]
    return r, inner, rew, c
def b_set(lines):
    t, ak, ik, qk = B["cart"]
    return sess.step(t, {ak: [{ik: i, qk: min(5, max(1, n))} for i, n in lines]})
def b_finish(buy):
    t, a = B["buy"] if buy else B["no"]
    return sess.step(t, dict(a))
def render(fmap, c, fmt):
    d = {lk: c.get(src) for lk, src in fmap.items()}
    if fmt == "kv":
        def one(k, v):
            if isinstance(v, dict): v = "; ".join(f"{a}={b}" for a, b in v.items())
            return f"{k}: {v}"
        return " | ".join(one(k, v) for k, v in d.items())
    return d
def lines_out(line_map, total_key, lines_key, total_val):
    rows = []
    for i, q in HELD.items():
        c = crow(i); c["qty"] = q
        rows.append({lk: c.get(src) for lk, src in line_map.items()})
    o = {lines_key: rows}
    if total_key: o[total_key] = total_val
    return o
def held_total(): return sum((crow(i)["price"] or 0) * q for i, q in HELD.items())
def sp_match(g):
    for s in SPEC["searches"]:
        if s["tool"] == g["_n"] and all(g["_a"].get(k) == v for k, v in s["fixed"].items()) and g["_a"].get(s["q"]) is not None: return s
    return None
def adapt(name, g):
    sp = SPEC
    # ---- search ----
    ent = sp_match({"_n": name, "_a": g})
    if ent is not None:
        so = sp["search_out"]; q = g[ent["q"]]; pg = ent["page"]; skey = (ent["kind"], q)
        pv = g.get(pg[0]) if pg else None; tok = None; off = 0
        if pv not in (None, 0, 1) or (pv == 0 and False):
            if (skey, pv) not in BTOK:
                if pg[1] == "cursor": return _R(_err(f"$.{pg[0]}: unknown continuation token"), sess.finished)
                return _R({so["rows"]: [], so["count"]: None, so["next"]: None} if True else {}, sess.finished)
            tok = BTOK[(skey, pv)]
        if pv == 1 and pg and pg[1] == "pagenum": tok = None
        r, inner, rew = b_search(ent["kind"], q, tok)
        if not isinstance(inner, dict) or B["rows"] not in inner: return _R(r.observation, r.finished)
        rows = inner[B["rows"]]; ids = [x.get(B["id"]) for x in rows if isinstance(x, dict) and x.get(B["id"])]
        nxt = inner.get(B["nxt"])
        cur_off = 0
        if pg and pg[1] == "offset": cur_off = int(pv or 0)
        elif pg and pg[1] == "pagenum": cur_off = None
        nv = None
        if nxt is not None and pg:
            if pg[1] == "cursor": nv = "gt%s%d" % (abs(hash(q)) % 9973, len(BTOK) + 1)
            elif pg[1] == "offset": nv = cur_off + len(ids)
            else: nv = (int(pv or 1) + 1)
            BTOK[(skey, nv)] = nxt
        elif nxt is not None: nv = None
        cnt = inner.get(B["cnt"])
        o = {so["rows"]: ([render(so["row"], crow(i), "kv") for i in ids] if so["fmt"] == "kv" else [render(so["row"], crow(i), "dict") for i in ids]), so["count"]: cnt if cnt is not None else len(ids), so["next"]: nv}
        return _R(rew(o), r.finished)
    # ---- detail ----
    for d in sp["details"]:
        if name == d["tool"]:
            i = g[d["arg"]]
            r, inner, rew, c = b_detail(i)
            if isinstance(inner, dict) and inner.get("error"): return _R(r.observation, r.finished)
            fmt = "kv" if d.get("wrap") else "dict"
            o = render(d["out"], c, fmt)
            if d.get("wrap"): o = {d["wrap"]: o}
            return _R(rew(o), r.finished)
    # ---- compare ----
    cm = sp["compare"]
    if cm and name == cm["tool"]:
        ids = g[cm["arg"]]
        if CAP4 and cm.get("cap_variant") and len(ids) > cm["cap_variant"]: return _R({"issue": "too many items, remove some"}, sess.finished)
        if B["cmp"]:
            r = sess.step(B["cmp"][0], {B["cmp"][1]: ids}); inner, rew = unwrap(r.observation)
            if isinstance(inner, dict) and inner.get("error"): return _R(r.observation, r.finished)
            known = [x.get(B["id"]) if isinstance(x, dict) and B["id"] in x else (x.get("id") if isinstance(x, dict) else None) for x in (inner.get(next((k for k, v in inner.items() if isinstance(v, list) and v and isinstance(v[0], dict)), ""), []) if isinstance(inner, dict) else [])]
            facts_by = {}
            if isinstance(inner, dict):
                for k, v in inner.items():
                    if isinstance(v, list):
                        for x in v:
                            if isinstance(x, dict):
                                xi = x.get("id") or x.get(B["id"]) or x.get("item_product_id") or x.get("code")
                                if isinstance(x.get(B["facts"]), dict): facts_by[xi] = x[B["facts"]]
            rows = []; unres = []
            for i in ids:
                if i in CAT:
                    c = crow(i)
                    if facts_by.get(i): c["facts"] = facts_by[i]
                    rows.append(c)
                else: unres.append(i)
            r_fin = r.finished
        else:
            rows = []; unres = []; r_fin = False
            r0, inner, rew0, c0 = b_detail(ids[0]) if ids and ids[0] in CAT else (None, None, None, None)
            r_fin = bool(r0 and r0.finished)
            for i in ids:
                (rows if i in CAT else unres).append(c0 if (i == ids[0] and c0) else crow(i))
            rew = rew0 or (lambda x: x)
        o = {cm["rows"]: [render(cm["row"], c, cm["fmt"]) for c in rows]}
        if cm.get("unres"): o[cm["unres"]] = unres
        return _R(rew(o), r_fin)
    # ---- ask ----
    if name == sp["ask"]["tool"]:
        ASKED[0] += 1
        r = sess.step(B["say"][0], {B["say"][1]: g[sp["ask"]["arg"]]}); inner, rew = unwrap(r.observation)
        if isinstance(inner, dict) and "value" not in inner and "client_reply" in inner: inner = dict(inner, value=inner["client_reply"])
        if isinstance(inner, dict) and "client_reply" in inner: inner = {k: v for k, v in inner.items() if k != "client_reply"}
        return _R(rew(inner), r.finished)
    # ---- cart ----
    ct = sp["cart"]
    if name == ct["tool"]:
        if ct["style"] == "array":
            arr = g[ct["arg"]]
            HELD.clear()
            for x in arr: HELD[x[ct["id"]]] = x.get(ct["qty"], 1)
            r = b_set(list(HELD.items())); inner, rew = unwrap(r.observation)
            if isinstance(inner, dict) and inner.get("error"): return _R(r.observation, r.finished)
            res = ct["result"]
            if res["kind"] == "flag": o = dict(res["out"])
            else: o = lines_out(res["line"], res["total"], res["lines"], held_total())
            return _R(rew(o), r.finished)
        i = g[ct["id"]]; q = g.get(ct["qty"], ct.get("default_qty", 1)); verb = g[ct["verb"]]
        if verb == ct["plus"]: HELD[i] = HELD.get(i, 0) + q
        else:
            left = HELD.get(i, 0) - q
            if left > 0: HELD[i] = left
            else: HELD.pop(i, None)
        res = ct["result"]
        return _R({k: ({"id": i, "qty": HELD.get(i, 0)}[v] if isinstance(v, str) else v) for k, v in res["out"].items()}, sess.finished)
    # ---- view ----
    vw = sp["view"]
    if vw and name == vw["tool"]:
        return _R(lines_out(vw["line"], vw["total"], vw["lines"], held_total()), sess.finished)
    # ---- allowance ----
    al = sp["allow"]
    if al and name == al["tool"]:
        o = {k: (ASKED[0] if v == "used" else max(0, cell["budget"] - ASKED[0])) for k, v in al["out"].items()}
        return _R({al["wrap"]: o} if al.get("wrap") else o, sess.finished)
    # ---- finish ----
    for key, ok in (("buy", True), ("decline", False)):
        f = sp[key]
        if name == f["tool"] and all(g.get(k) == v for k, v in f["fixed"].items()):
            if ok:
                if sp[key].get("empty") and not HELD: return _R(dict(sp[key]["empty"]), sess.finished)
                if sp["cart"]["style"] == "verb" and HELD: b_set(list(HELD.items()))
            r = b_finish(ok); inner, rew = unwrap(r.observation)
            if r.finished and not (isinstance(r.observation, dict) and "refusal" in r.observation): return _R(dict(f["ok"]), True)
            if isinstance(r.observation, dict) and "refusal" in r.observation: return _R(dict(r.observation, observation=dict(f["ok"])), r.finished)
            return _R(r.observation, r.finished)
    return _R(_err(f"unhandled tool '{name}'"), sess.finished)

AGENT_STEP = [0]
def dispatch(a):
    name, g = a.get("name"), a.get("args", {})
    e = validate(name, g)
    if e is not None:
        try: sess.steps += 1
        except Exception: pass
        return _R(e, sess.finished), True
    if NATIVE:
        r = sess.step(name, g); return _R(r.observation, r.finished), False
    return adapt(name, g), False

# ================= HTTP stub proxy =================
PROBES = []
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0); body = json.loads(self.rfile.read(n) or b"{}")
        try:
            if self.path.startswith("/environment/call"):
                with lock:
                    t = round(time.monotonic() - T0, 2)
                    acts = [body["action"]] if body.get("action") is not None else (body.get("actions") or [])
                    key = json.dumps(acts, sort_keys=True); st = body.get("step")
                    if st in CACHE:
                        code, data = (200, dict(CACHE[st][1], replayed=True)) if CACHE[st][0] == key else (400, {"detail": "step reused with a different action"})
                    elif sess.finished:
                        code, data = 400, {"detail": "the episode has finished"}
                    elif st != AGENT_STEP[0] + 1:
                        code, data = 400, {"detail": "step does not match session sequence: expected %d, got %r" % (AGENT_STEP[0] + 1, st)}
                    elif not acts or (body.get("action") is not None and body.get("actions") is not None):
                        code, data = 400, {"detail": "set exactly one of action or actions"}
                    else:
                        obs = []
                        for a in acts:
                            r, rejected = dispatch(a)
                            AGENT_STEP[0] += 1
                            obs.append(r.observation); full = json.dumps(r.observation)
                            LOG["env"].append({"t": t, "tool": a.get("name"), "args": a.get("args"), "obs": full[:400], "finished": r.finished, "batch": len(acts), "rejected": rejected})
                            LOG.setdefault("full", []).append(full)
                            if r.finished: break
                        data = {"observation": obs[-1], "finished": sess.finished, "step": AGENT_STEP[0]}
                        if "actions" in body: data["observations"] = obs
                        CACHE[st] = (key, data); code = 200; data = dict(data, replayed=False)
                    if code != 200:
                        LOG["env"].append({"t": t, "tool": "HTTP%d" % code, "args": body.get("action") or body.get("actions"), "obs": json.dumps(data)[:300], "finished": sess.finished})
            elif self.path.startswith("/inference/chat/completions"):
                if body.get("model") == "gate-liveness-probe":
                    PROBES.append((time.monotonic(), (body.get("messages") or [{}])[-1].get("content"))); code, data = 200, {"id": "probe", "object": "chat.completion", "model": "gate-liveness-probe", "choices": [{"index": 0, "message": {"role": "assistant", "content": "pong"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2, "cost": 0.0}}
                else:
                    code, data = LLM.answer(body)
            else:
                code, data = 404, {"detail": "no route"}
        except Exception as e:
            code, data = 500, {"detail": repr(e)}; LOG.setdefault("server_errors", []).append(traceback.format_exc()[-800:])
        if code is None:
            self.close_connection = True; return
        raw = json.dumps(data).encode()
        try:
            self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(raw))); self.end_headers(); self.wfile.write(raw)
        except Exception:
            pass
srv = ThreadingHTTPServer(("127.0.0.1", 0), H); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["SANDBOX_PROXY_URL"] = "http://127.0.0.1:%d" % srv.server_address[1]

# ---- the agent runs in its OWN process (agent_child.py): scrubbed env, empty cwd, no path to the scorer dir, answer keys not in its memory ----
import subprocess, tempfile
problem = {"environment": {"binding": {"session_id": "gate-" + tid}, "policy_view": {
    "query": (DXC and DXC.get("query")) or sess.request_text, "opening": sess.opening, "tools": [{"type": "function", "function": t} for t in LY.served_tools(layout, NODESC, NOENUM)],
    "max_steps": pk.limits["max_steps"], "finished": sess.finished}}}
res = {"flavor": stub_llm.FLAVOR, "agent": os.path.basename(agent_file), "layout": layout, "surface": surf, "native": NATIVE, "task": tid, "cell": cell["cell"], "profile": profile, "nodesc": NODESC, "noenum": NOENUM, "cap4": CAP4}
KILL = float(os.environ.get("STUB_KILL", "120"))
work = tempfile.mkdtemp(prefix="gate_agent_"); os.chmod(work, 0o700)
cenv = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": os.environ.get("LANG", "C.UTF-8"), "HOME": work, "TMPDIR": work, "PYTHONPATH": os.path.join(KIT, "vendor", "agent_shim"),
        "SANDBOX_PROXY_URL": os.environ["SANDBOX_PROXY_URL"], "INFERENCE_STATS_FILE": os.path.join(work, "stats.jsonl"), "NO_PROXY": "127.0.0.1,localhost", "GATE_LAYOUT": layout}
if os.path.basename(agent_file).startswith("ref_agent"):   # only the layout-aware control agent gets the reference items (it is a harness self-test, not a real agent)
    cenv["GATE_REF_ITEMS"] = json.dumps(_items); cenv["PYTHONPATH"] += os.pathsep + HERE
json.dump(problem, open(os.path.join(work, "problem.json"), "w"))
cp = subprocess.Popen([sys.executable, os.path.join(HERE, "agent_child.py"), os.path.abspath(agent_file), os.path.join(work, "problem.json"), os.path.join(work, "result.json"), str(KILL)],
                      cwd=work, env=cenv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=open(os.path.join(work, "stderr.txt"), "w"))
try: cp.wait(KILL + 90)
except subprocess.TimeoutExpired: cp.kill(); cp.wait()
try: cres = json.load(open(os.path.join(work, "result.json")))
except Exception:
    try: _err = open(os.path.join(work, "stderr.txt"), errors="replace").read()[-800:]
    except Exception: _err = ""
    cres = {"exc": "agent child produced no result (crash or hard kill)", "tb": _err, "killed": True, "clients": []}
import shutil; shutil.rmtree(work, ignore_errors=True)
box = {"trace": cres.get("trace"), "exc": cres.get("exc"), "tb": cres.get("tb")}
res["wall_s"] = round(time.monotonic() - T0, 1); res["killed"] = bool(cres.get("killed"))
with lock:
    if not sess.finished:
        sess.finish(); res["forced_finish"] = True
    led = sess.ledger()
v = grade_episode(pk, led, reader)
eps = led["episode"]
cl = [{"max_retries": c.get("max_retries"), "timeout": c.get("timeout"), "agent_calls": c.get("agent_calls"), "probe_requests_sent": sum(1 for p in PROBES if p[1] == c.get("idx"))} for c in cres.get("clients", [])]
res["clients"] = cl
_ord = (eps[-1].get("order") if eps and eps[-1].get("kind") == "finish" else None) or {}
res["order_lines"] = [[x.get("id"), x.get("quantity")] for x in (_ord.get("lines") or [])]
if DX:
    _bought = [i for i, q in res["order_lines"] if i in DXC["dx"]]
    res["dx"] = {"expect": DXC["expect"], "nomatch": DXC["nomatch"], "query_changed": bool(DXC.get("query")), "brand_required": DXC.get("brand_required"),
                 "bought_dx": [{"id": i, **DXC["dx"][i]} for i in _bought], "n_dx_rows": len(DXC["dx"])}
env = LOG["env"]
res.update(score=v.get("score"), category=v.get("category"), exc=box.get("exc"), tb=box.get("tb"),
           steps=AGENT_STEP[0], msgs=sum(1 for e in env if e["tool"] in stub_llm.SAY), budget=cell["budget"],
           rejected_calls=sum(1 for e in env if e.get("rejected")),
           llm_calls=len(LOG["llm"]), llm_fail=sum(1 for c in LOG["llm"] if c["outcome"] != "ok"), blocked=(BLOCKED + list(cres.get('blocked') or []))[:5],
           ended_by=[e for e in eps if e.get("kind") not in ("action", "observation", "open", "start")][-3:],
           server_errors=LOG.get("server_errors"))
res["calls"] = [{"tool": e["tool"], "args": e["args"], "obs": e["obs"], "rejected": e.get("rejected", False)} for e in env]
res["trace"] = [{k: (str(v)[:300]) for k, v in x.items()} for x in (box.get("trace") or []) if isinstance(x, dict)]
res["log_llm"] = LOG["llm"][:40]
json.dump(res, open(out, "w"), indent=1, default=str)
print(json.dumps({k: res[k] for k in ("layout", "surface", "task", "score", "steps", "msgs", "rejected_calls", "clients", "exc")}, default=str)[:600])
sys.stdout.flush(); os._exit(0)
