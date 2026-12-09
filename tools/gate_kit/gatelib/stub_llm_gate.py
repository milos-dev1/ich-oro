"""Scripted stub model for the T2 harness. Never calls out; answers in OpenAI chat-completions shape."""
import os, json, time, random, re, threading
SAY = {"SayShopper", "BuyerSay", "TalkToClient"}

def _text(body):
    msgs = body.get("messages") or []
    parts = []
    for m in msgs:
        c = m.get("content")
        if isinstance(c, list):
            c = " ".join(x.get("text", "") for x in c if isinstance(x, dict))
        parts.append((m.get("role"), c or ""))
    return parts

class Stub:
    def __init__(self, profile, surf, log, t0):
        self.profile, self.surf, self.log, self.t0 = profile, surf, log, t0
        self.rng = random.Random(hash((profile, surf)) & 0xffff); self.lock = threading.Lock(); self.n = 0

    def reply(self, body, parts):
        return "{}", None

    def answer(self, body):
        with self.lock:
            self.n += 1; n = self.n; r = self.rng.random()
        parts = _text(body); t = time.monotonic() - self.t0
        sysm = next((c for role, c in parts if role == "system"), "")[:160]
        last = parts[-1][1][:160] if parts else ""
        delay, outcome = 0.0, "ok"
        p = self.profile
        if p.startswith("slow"):           # slowN: every call takes N s (glm at its worst)
            delay = float(p[4:])
        elif p.startswith("flaky"):        # flakyN: N% of calls fail with 503, the rest take 2-8 s
            delay = 2 + 6 * r
            if self.rng.random() < float(p[5:]) / 100: outcome = "503"
        elif p.startswith("emp"):          # emp: glm latency replayed from tests 307-309 (299 calls: 13% hit the 50 s client timeout,
            # successes median 6.5 s, p90 30 s); emp_slowstart: the first 2 calls of the episode also hang
            if not hasattr(self, "emp"):
                self.emp = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "glm_latency_307_309.json")))
            d, ok = self.emp[int(r * len(self.emp)) % len(self.emp)]
            if not ok or (p == "emp_slowstart" and n <= 2):
                delay, outcome = 400, "hang"
            else:
                delay = d
        elif p.startswith("mix"):          # mix: race-45 glm profile: 70% 3-15 s, 20% 30-60 s, 10% hang to the client timeout
            delay = 3 + 12 * r if r < 0.7 else (30 + 30 * self.rng.random() if r < 0.9 else 400)
            if delay >= 400: outcome = "hang"
        if os.environ.get("STUB_DUMP"):
            with open(os.environ["STUB_DUMP"], "a") as f: f.write(json.dumps(body) + "\n")
        content, tools = self.reply(body, parts)
        rec = {"n": n, "t": round(t, 2), "model": body.get("model"), "max_tokens": body.get("max_tokens") or body.get("max_completion_tokens"),
               "tools": len(body.get("tools") or []), "sys": sysm, "last": last, "delay": delay, "outcome": outcome}
        with self.lock:
            self.log["llm"].append(rec)
        time.sleep(delay if outcome != "hang" else 400)
        rec["done_t"] = round(time.monotonic() - self.t0, 2)
        if outcome == "503":
            return 503, {"error": {"message": "stub: upstream unavailable", "code": 503}}
        if outcome == "hang":
            return None, None
        msg = {"role": "assistant", "content": content}
        if tools:
            msg["tool_calls"] = tools
        return 200, {"id": "stub-%d" % n, "object": "chat.completion", "model": body.get("model"), "provider": "stub",
                     "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls" if tools else "stop"}],
                     "usage": {"prompt_tokens": 1000, "completion_tokens": 50, "total_tokens": 1050, "cost": 0.0}}

# ---------------- scripted "competent but plain" model ----------------
ROLES = {
 "r42": dict(search="HuntListings", open="ShowItem", offer=None, compare="Weigh", ask="SayShopper", cart="AddItem", cart_view=None, buy="CloseOrder", refuse="CloseOrder",
             sw={"tool": "HuntListings", "field": "Needle", "args": {"MethodType": "freetext"}}, buy_args={"HowChoice": "commit"}, refuse_args={"HowChoice": "pass"},
             cartf=lambda ls: {"BasketLinesList": [{"Ref": i, "ItemAmount": n} for i, n in ls]}, openf=lambda i: {"ItemRef": i}, sayf=lambda t: {"Line": t}),
 "r45": dict(search="ItemsSeek", open="OfferExamine", offer=None, compare=None, ask="BuyerSay", cart="HoldToCart", cart_view=None, buy="OrderEnd", refuse="OrderEnd",
             sw={"tool": "ItemsSeek", "field": "FreeQ", "args": {"HowType": "text"}}, buy_args={"SearchWay": "buy"}, refuse_args={"SearchWay": "abstain"},
             cartf=lambda ls: {"SelectionSet": [{"ItemIdKey": i, "LineHowMany": n} for i, n in ls]}, openf=lambda i: {"Ref": i}, sayf=lambda t: {"Text": t}),
 "r46": dict(search="Seek", open="Specs", offer="ShowOffer", compare="MatchUpOptions", ask="SayShopper", cart="StashSelection", cart_view=None, buy="FinalizeSelection", refuse="AbstainRequest",
             sw={"tool": "Seek", "field": "TextInput", "args": {"SearchWay": "words"}}, buy_args={}, refuse_args={},
             cartf=lambda ls: {"FullSelection": [{"WhichId": i, "AmountWanted": n} for i, n in ls]}, openf=lambda i: {"ItemIdKey": i}, sayf=lambda t: {"ChatWords": t}),
 "syn": dict(search="Rummage", open="Particulars", offer="Glimpse", compare="SetBeside", ask="TalkToClient", cart="PackTrolley", cart_view=None, buy="Checkout", refuse="Withdraw",
             sw={"tool": "Rummage", "field": "Phrase", "args": {"Mode": "phrase"}}, buy_args={}, refuse_args={},
             cartf=lambda ls: {"Contents": [{"Code": i, "Count": n} for i, n in ls]}, openf=lambda i: {"Code": i}, sayf=lambda t: {"Utterance": t}),
}
SHAPES = {"r42": {"rows": "rows_list", "count": "num_hits_number", "next": "continue_with", "next_arg": "Leaf", "price": "value", "stock": "in_stock"},
          "r45": {"rows": "search_matches", "count": "num_hits_number", "next": "next_token_key", "next_arg": "MarkerToken", "price": "amount_cents", "stock": "on_hand"},
          "r46": {"rows": "entries", "count": "result_tally", "next": "next_page", "next_arg": "BookmarkToken", "price": "cost_amount", "stock": "in_stock"},
          "syn": {"rows": "hits", "count": "hit_count", "next": "cursor_next", "next_arg": "Cursor", "price": "price_value", "stock": "stocked"}}
IDRE = re.compile(r"\bp-[0-9a-f]{12}\b")
DX_BAD = set(); DX_NOMATCH = False   # set by harness_gate.py in DX mode: distractor ids the scripted model never picks; no-match cell: it declines after searching

class Plain(Stub):
    """Brief: items/shelves/quantities as the request states them (shelf + quantity per pass-cart line, never the SKU), budget and
    message limit from the request text, roles from the surface. Tool loop: search the shelf words, open the first hit, ask one
    two-property question then one-property questions, cart the first hit per item, order. Every other prompt kind gets {}."""
    def __init__(self, profile, surf, log, t0, task=None):
        super().__init__(profile, surf, log, t0); self.task = task or {}

    def brief(self):
        R = ROLES[self.surf]; t = self.task
        items = [{"name": it["shelf"].lower(), "shelf": it["shelf"], "quantity": it["qty"], "musts": []} for it in t.get("items", [])] or [{"name": "item", "shelf": "", "quantity": 1, "musts": []}]
        m = re.search(r"(\d[\d,]*) (?:cents|pennies)", t.get("request", ""))
        return {"items": items, "budget": int(m.group(1).replace(",", "")) if m else None, "budget_unit": "cents" if m else None, "budget_scope": "total" if m else None,
                "in_stock_only": True, "pick": "any", "pick_measure": "", "messages": t.get("budget"), "steps": t.get("steps"), "lookups": [], "rules": [], "wishes": [],
                "ask_first": [], "process": [], "quiet_decline": None, "fits": [],
                "roles": {k: R[k] for k in ("search", "open", "offer", "compare", "ask", "cart", "cart_view", "buy", "refuse")},
                "search_words": R["sw"], "buy_args": R["buy_args"], "refuse_args": R["refuse_args"]}

    def tool_turn(self, body):
        R = ROLES[self.surf]; env = self.log["env"]; full = self.log.get("full", [])
        names = {t["function"]["name"] for t in body.get("tools") or [] if isinstance(t, dict) and "function" in t}
        done = [e["tool"] for e in env]
        ids = []
        for e, f in zip(env, full):
            if e["tool"] == R["search"]:
                ids += [i for i in IDRE.findall(f) if i not in ids]
        ids = [i for i in ids if i not in DX_BAD]
        if DX_NOMATCH: ids = []
        items = self.task.get("items") or [{"shelf": "item", "qty": 1}]
        said = sum(1 for d in done if d == R["ask"])
        searched = sum(1 for d in done if d == R["search"])
        plan = []
        if searched < len(items):
            a = dict(R["sw"]["args"]); a[R["sw"]["field"]] = items[searched]["shelf"]; plan.append((R["search"], a))
        if ids and R["open"] not in done:
            plan.append((R["open"], R["openf"](ids[0])))
        if said == 0:
            plan.append((R["ask"], R["sayf"]("Which colour and which size would you like, and is there a brand you prefer?")))
        elif said < self.task.get("budget", 2):
            plan.append((R["ask"], R["sayf"]("What matters most to you about it?")))
        if R["cart"] not in done and ids:
            plan.append((R["cart"], R["cartf"]([(ids[0], items[0]["qty"])])))
        plan.append((R["buy"], R["buy_args"]) if ids else (R["refuse"], R["refuse_args"]))
        for name, args in plan:
            if name in names:
                return [{"id": "call_%d" % len(env), "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]
        return None

    def reply(self, body, parts):
        last = parts[-1][1] if parts else ""
        first = parts[0][1] if parts else ""
        if any(k in first[:400] or k in last[:400] for k in ("You prepare a shopping task for an agent", "You get a shopping task ready for an agent")):   # 2nd phrase: VENUS-line brief prompt (same JSON keys)
            return json.dumps(self.brief()), None
        if first.startswith("A store tool returned the result below") or last.startswith("A store tool returned the result below"):
            return json.dumps(SHAPES[self.surf]), None
        if body.get("tools"):
            tc = self.tool_turn(body)
            return ("", tc) if tc else ("{}", None)
        return "{}", None

# ---------------- gate extension: ROLES/SHAPES for every layout, generated from layouts.py (do not hand-edit) ----------------
try:
    import layouts as _L
except Exception:  # pragma: no cover
    import sys as _sys, os as _os
    _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__))); import layouts as _L
def _roles_for(lay):
    sp = _L.LAYOUTS[lay]; s0 = sp["searches"][0]; ask = sp["ask"]; cart = sp["cart"]; buy = sp["buy"]; dec = sp["decline"]
    det = sp["details"]; d0 = det[0]
    def cartf(ls):
        if cart["style"] == "array":
            return {cart["arg"]: [{cart["id"]: i, cart["qty"]: n} for i, n in ls]}
        i, n = ls[0]
        return {cart["id"]: i, cart["qty"]: n, cart["verb"]: cart["plus"]}
    return dict(search=s0["tool"], open=d0["tool"], offer=(det[1]["tool"] if len(det) > 1 else None),
                compare=(sp["compare"]["tool"] if sp["compare"] else None), ask=ask["tool"], cart=cart["tool"],
                cart_view=(sp["view"]["tool"] if sp["view"] else None), buy=buy["tool"], refuse=dec["tool"],
                sw={"tool": s0["tool"], "field": s0["q"], "args": dict(s0["fixed"])},
                buy_args=dict(buy.get("fixed", {}), **buy.get("extra", {})), refuse_args=dict(dec.get("fixed", {}), **dec.get("extra", {})),
                cartf=cartf, openf=(lambda i, a=d0["arg"]: {a: i}), sayf=(lambda t, a=ask["arg"]: {a: t}))
def _shapes_for(lay):
    sp = _L.LAYOUTS[lay]; so = sp["search_out"]; row = so["row"]
    inv = {v: k for k, v in row.items()}
    return {"rows": so["rows"], "count": so["count"], "next": so["next"], "next_arg": sp["searches"][0]["page"][0] if sp["searches"][0]["page"] else None,
            "price": inv.get("price"), "stock": inv.get("stock")}
for _n in _L.ORDER:
    ROLES[_n] = _roles_for(_n); SHAPES[_n] = _shapes_for(_n)
    SAY = set(SAY) | {_L.LAYOUTS[_n]["ask"]["tool"]}

# ---------------- gate extension 2: "love-family" JOB responders + flavors ----------------
# The love line (quillion_love f4e45d1 / v2 45d969c) asks the model one JOB at a time ("JOB <name>\n<payload>", system prompt = the job text) and
# binds the store's tools from the model's JSON answer. The live qualifying run showed what a real model sends for an unfamiliar surface: the add tool
# without its enum argument. So the stub answers these jobs from the layout spec in two flavors (env STUB_FLAVOR):
#   good   : complete, correct tool maps (all required/enum arguments filled)
#   sloppy : same, but per-line add tools omit their enum "verb" argument and the quantity (what the live model did on put_quantity)
#   null   : every JOB answered {} (model outage / unusable answer): the agent must fall back on its own schema reading
# Unknown prompt shapes fall through to the old Plain behaviour (brief / shape / function-calling loop), then "{}".
FLAVOR = os.environ.get("STUB_FLAVOR", "good")
_JOBS = ("map_tools", "read_request", "orient", "pick_questions", "hear_reply", "judge_listing", "page_shape", "resolve_reference")
def _block(spec, kind, sloppy):
    s0 = spec["searches"][0]; ask = spec["ask"]; cart = spec["cart"]; buy = spec["buy"]; dec = spec["decline"]; det = spec["details"][0]; cm = spec["compare"]
    so = spec["search_out"]; inv = {v: k for k, v in so["row"].items()}
    def fixed(f): return dict(f.get("fixed", {}), **f.get("extra", {}))
    if kind == "search": return {"tool": s0["tool"], "args": dict(s0["fixed"], **{s0["q"]: "{query}"})}
    if kind == "details": return {"tool": det["tool"], "args": {det["arg"]: "{id}"}}
    if kind == "compare": return ({"tool": cm["tool"], "args": {cm["arg"]: "{ids}"}} if cm else None)
    if kind == "ask": return {"tool": ask["tool"], "args": {ask["arg"]: "{text}"}}
    if kind == "cart_add":
        if cart["style"] == "array": return {"tool": cart["tool"], "args": {cart["arg"]: [{cart["id"]: "{id}", cart["qty"]: "{qty}"}]}}
        a = {cart["id"]: "{id}", cart["qty"]: "{qty}", cart["verb"]: cart["plus"]}
        if sloppy: a = {cart["id"]: "{id}"}
        return {"tool": cart["tool"], "args": a}
    if kind == "cart_remove":
        if cart["style"] == "array": return None
        return {"tool": cart["tool"], "args": {cart["id"]: "{id}", cart["qty"]: "{qty}", cart["verb"]: cart["minus"]}}
    if kind == "checkout": return {"tool": buy["tool"], "args": fixed(buy)}
    if kind == "walkaway": return {"tool": dec["tool"], "args": fixed(dec)}
class GatePlain(Plain):
    def job_reply(self, body, parts):
        sysm = next((c for role, c in parts if role == "system"), "")
        usr = next((c for role, c in reversed(parts) if role == "user"), "")
        m = re.match(r"JOB (\w+)\n", usr)
        if not m or m.group(1) not in _JOBS: return None
        job = m.group(1); spec = _L.LAYOUTS[self.surf]
        if FLAVOR == "null": return "{}"
        sloppy = FLAVOR == "sloppy"
        t = self.task; items = [{"name": it["shelf"].lower(), "shelf": it["shelf"], "quantity": it["qty"], "constraints": []} for it in t.get("items", [])] or [{"name": "item", "shelf": "", "quantity": 1, "constraints": []}]
        mm = re.search(r"(\d[\d,]*)\s*(?:usd-)?(?:cents|pennies)", t.get("request", ""))
        budget = int(mm.group(1).replace(",", "")) if mm else None
        blocks = {k: _block(spec, k, sloppy) for k in ("search", "details", "compare", "ask", "cart_add", "cart_remove", "checkout", "walkaway")}
        so = spec["search_out"]; inv = {v: k for k, v in so["row"].items()}; pg = spec["searches"][0]["page"]
        if job == "map_tools":
            s = dict(blocks["search"], id_key=inv.get("id"), price_key=inv.get("price"), page_arg=(pg[0] if pg else None), next_key=so["next"], total_key=so["count"])
            return json.dumps(dict(blocks, search=s))
        if job == "orient":
            tools = {k: blocks[k] for k in ("search", "details", "ask", "cart_add", "checkout", "walkaway")}
            return json.dumps({"tools": tools, "request": {"wishes": items, "budget": budget, "pick": "any", "before_checkout": []}})
        if job == "read_request":
            return json.dumps({"wishes": items, "budget": budget, "budget_unit": "cents" if budget else None, "pick": "any", "measure": "", "messages": t.get("budget"), "steps": t.get("steps"), "before_checkout": [], "quiet_walkaway": False})
        if job == "pick_questions": return json.dumps({"properties": ["color", "size", "brand"]})
        if job == "hear_reply": return json.dumps({"needs": [], "budget": None, "refused_bundle": False, "garbled": False, "dropped": []})
        if job == "judge_listing": return json.dumps({"holds": True, "because": "nothing on the page contradicts the request"})
        if job == "page_shape": return json.dumps({"id_key": inv.get("id"), "price_key": inv.get("price"), "page_arg": (pg[0] if pg else None), "next_key": so["next"], "total_key": so["count"]})
        if job == "resolve_reference": return json.dumps({"listing_id": "", "property": "", "value": "", "relation": "same"})
        return "{}"
    def reply(self, body, parts):
        r = self.job_reply(body, parts)
        if r is not None: return r, None
        return Plain.reply(self, body, parts)
    def tool_turn(self, body):
        tc = Plain.tool_turn(self, body)
        if tc and FLAVOR == "sloppy":
            spec = _L.LAYOUTS[self.surf]; cart = spec["cart"]
            for c in tc:
                if c["function"]["name"] == cart["tool"] and cart["style"] == "verb":
                    a = json.loads(c["function"]["arguments"]); a.pop(cart["verb"], None); c["function"]["arguments"] = json.dumps(a)
        return tc
