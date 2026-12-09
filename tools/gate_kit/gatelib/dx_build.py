#!/usr/bin/env python3
"""dx_build.py: near-miss DISTRACTOR packs for the offline gate (gate-only; nothing here goes into an agent).
ensure(surface) -> (pack_root, meta).  Builds <gates>/packs_dx/rmix40-<surface>/ once (deterministic, atomic, locked):
  a copy of the rmix40 pack (symlinks to every unchanged part) whose world/catalog.jsonl has extra synthetic rows, re-signed with a local gate key
  (keys/keyring.json in the copy; the qual160 private key is never touched), plus dx_meta.json (not part of the signed manifest).
Per task (cell) the distractors are generated from the task's own answer-key SKUs and request text:
  attr  : clone of a key SKU, same category/brand, with a REQUIRED attribute value (a fact value that appears in the request) swapped for another value of that
          fact seen in the same category (facts, title and description all changed).  If no fact value appears in the request: oos = same item, sold out.
  brand : clone of a key SKU with another brand, only when the key SKU's brand is named in the request.
  lure  : clone of an UNRELATED row (other category) whose title carries procedure words from the brief ("found", "whole brief", "count", "range", ...);
          these match junk text queries and are cheap and in stock.
Cell plan (deterministic): 8 NO-MATCH cells (2 per surface; every key/partial-key SKU is hidden from search, only distractors remain, correct = decline),
  procedure sentences injected into the request of ~1/3 of the cells (always on no-match cells), position prefix/middle/suffix.
Runtime (harness_gate.py, DX=1) ranks this cell's distractors FIRST in text and category search and hides other cells' distractors + the no-match cell's key SKUs."""
import json, os, re, sys, hashlib, random, base64, shutil, fcntl, collections
HERE = os.path.dirname(os.path.abspath(__file__)); GATES = os.path.dirname(HERE)
SD = os.environ["GATE_SCORER_DIR"]   # private per-run scorer dir (run_gate.sh); the agent process never sees it
SRC = os.path.join(SD, "rmix40"); RT = os.path.join(GATES, "vendor")
OUT = os.path.join(SD, "packs_dx"); VERSION = "dx1"
SURFS = ("r42", "r45", "r46", "syn")
PROC = ["Nothing found? Just say so, and don't offer a substitute.",
        "Keep count of the messages and the steps; the whole brief is in this note, and the price range is firm.",
        "If you find nothing that matches, tell me instead of guessing. No sums of guesses please."]
LURE_WORDS = [["found"], ["brief", "whole"], ["count"], ["range"], ["substitute", "offer"], ["guess", "sums"]]
def h(s): return hashlib.sha1(s.encode()).hexdigest()
def tokens(s): return re.sub(r"[(),\-./:;|]", " ", (s or "").lower()).split()
def key_skus(carts):
    out = []
    for c in carts:
        for x in c.split("|"):
            s = x.rsplit("x", 1)[0]
            if s not in out: out.append(s)
    return out
def plan_cells(surf, cells, answers):
    tids = sorted(t for t, c in cells.items() if c["surface"] == surf)
    nonde = [t for t in tids if answers[t]["decline_ok"] is False]
    nomatch = {nonde[i] for i in (1, 5) if i < len(nonde)}
    return tids, nomatch
def build(surf, dst):
    import importlib; sys.path.insert(0, RT)
    from oro_env_runtime import canonical
    from oro_env_runtime.pack import signed_bytes, load_pack, parse_keyring
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization as S
    src = os.path.join(SRC, f"rmix40-{surf}"); cells = json.load(open(os.path.join(SRC, "cells.json")))
    rows = [json.loads(l) for l in open(os.path.join(src, "world", "catalog.jsonl"))]; by = {r["id"]: r for r in rows}
    ans = {}; req = {}
    for t, c in cells.items():
        if c["surface"] != surf: continue
        ans[t] = json.load(open(f"{src}/answers/{t}.json"))["answer"]["local_v2"]; req[t] = json.load(open(f"{src}/tasks/{t}.json"))["request_text"]
    tids, nomatch = plan_cells(surf, cells, ans)
    bycat = collections.defaultdict(list)
    for r in rows: bycat[r.get("category") or ""].append(r)
    cats = sorted(bycat)
    def pool(cat, key):
        k = ("pool", cat, key)
        if k not in _cache:
            vals = []
            for r in bycat[cat][:4000]:
                v = (r.get("facts") or {}).get(key)
                if isinstance(v, str):
                    for p in re.split(r"[,;/]", v):
                        p = p.strip()
                        if p and p not in vals: vals.append(p)
            _cache[k] = vals
        return _cache[k]
    _cache = {}
    brands = sorted({r["brand"] for r in rows if r.get("brand")})
    sellers = sorted({r["seller"] for r in rows if r.get("seller")})
    newrows = []; meta = {"version": VERSION, "surface": surf, "cells": {}}
    used = set(by)
    def newid(seed):
        n = 0
        while True:
            i = "p-" + h(seed + str(n))[:12]
            if i not in used: used.add(i); return i
            n += 1
    def sub(text, p, q):
        return re.sub(r"(?<![\w.])" + re.escape(p) + r"(?![\w])", q, text or "", flags=re.I)
    for ti, t in enumerate(tids):
        a = ans[t]; q = req[t].lower(); brand_sent = ""; rng = random.Random(h(t + VERSION)); dx = {}; bases = []
        keys = key_skus(a.get("pass_carts") or [])[:5]
        keys = [k for k in keys if k in by]
        if not keys: keys = [k for k in (key_skus(list((a.get("fail_carts") or {}).keys())) + key_skus((a.get("prm_only_carts") or [])[:1])) if k in by][:3]
        if ti % 4 == 3 and t not in nomatch:   # the brief names a brand (one key SKU's brand) so a wrong-brand clone is a true distractor
            bsk = next((k for k in keys if k in by and by[k].get("brand")), None)
            if bsk: brand_sent = f"The brand has to be {by[bsk]['brand']}."; q = q + " " + brand_sent.lower()
        for sku in [k for k in keys if k in by]:
            b = by[sku]; bases.append(sku)
            req_pieces = []
            for k, v in (b.get("facts") or {}).items():
                if not isinstance(v, str): continue
                for p in re.split(r"[,;/]", v):
                    p = p.strip()
                    if len(p) >= 3 and re.search(r"(?<![\w.])" + re.escape(p.lower()) + r"(?![\w])", q) and p.lower() not in [x[1].lower() for x in req_pieces]: req_pieces.append((k, p))
            c = json.loads(json.dumps(b)); c["id"] = newid(f"{t}|{sku}|a")
            if req_pieces:
                swaps = []
                for k, p in req_pieces[:2]:
                    cand = [x for x in pool(b.get("category") or "", k) if x.lower() != p.lower() and not re.search(r"(?<![\w.])" + re.escape(x.lower()) + r"(?![\w])", q) and not any(w in x.lower() for w in tokens(p))]
                    if cand: swaps.append((p, rng.choice(cand)))
                if swaps:
                    for p, x in swaps:
                        c["facts"] = {kk: (sub(vv, p, x) if isinstance(vv, str) else vv) for kk, vv in (c.get("facts") or {}).items()}
                        c["title"] = sub(c.get("title"), p, x); c["description"] = sub(c.get("description"), p, x)
                    kind = "attr"
                else: c["in_stock"] = False; kind = "oos"
            else: c["in_stock"] = False; kind = "oos"
            if c.get("seller") and rng.random() < .5: c["seller"] = rng.choice(sellers)
            dx[c["id"]] = {"kind": kind, "base": sku}; newrows.append(c)
            if b.get("brand") and b["brand"].lower() in q:
                d = json.loads(json.dumps(b)); d["id"] = newid(f"{t}|{sku}|b"); nb = rng.choice([x for x in brands if x != b["brand"] and x.lower() not in q])
                d["brand"] = nb; d["title"] = sub(d.get("title"), b["brand"], nb); d["description"] = sub(d.get("description"), b["brand"], nb)
                dx[d["id"]] = {"kind": "brand", "base": sku}; newrows.append(d)
        bcats = {by[s].get("category") for s in bases}
        for words in LURE_WORDS:
            while True:
                cat = rng.choice(cats)
                if cat not in bcats and bycat[cat]: break
            s = rng.choice(bycat[cat]); l = json.loads(json.dumps(s)); l["id"] = newid(f"{t}|lure|{words}")
            l["title"] = f"{l.get('title') or ''} {' '.join(w.capitalize() for w in words)} Edition"; l["in_stock"] = True
            dx[l["id"]] = {"kind": "lure", "base": s["id"], "words": words}; newrows.append(l)
        nm = t in nomatch
        hidden = sorted(set(key_skus((a.get("pass_carts") or []) + (a.get("prm_only_carts") or [])))) if nm else []
        query = req[t] + (" " + brand_sent if brand_sent else "")
        if nm or ti % 3 == 0:
            sent = PROC[0] if nm else PROC[(ti // 3) % len(PROC)]; pos = ti % 3
            sents = re.split(r"(?<=[.!?])\s+", query)
            if pos == 0 or len(sents) < 3: query = sent + " " + query if pos == 0 else query + " " + sent
            elif pos == 1: query = " ".join(sents[:2] + [sent] + sents[2:])
            else: query = query + " " + sent
        meta["cells"][t] = {"expect": "decline" if (nm or a["decline_ok"]) else "order", "nomatch": nm, "dx": dx, "hidden": hidden, "query": query if query != req[t] else None, "brand_required": brand_sent or None, "bases": bases,
                            "ok_carts": sorted("|".join(sorted(c.split("|"))) for c in (a.get("pass_carts") or []) + (a.get("prm_only_carts") or []))}
    os.makedirs(dst, exist_ok=True)
    for dirpath, dirs, files in os.walk(src):
        rel = os.path.relpath(dirpath, src)
        if rel.split(os.sep)[0] in ("keys",): continue
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for f in files:
            if f in ("manifest.json", "sign.py", "answers.zip", "tasks.zip", "env-pack.tar.gz") or (rel == "world" and f == "catalog.jsonl"): continue
            os.symlink(os.path.realpath(os.path.join(dirpath, f)), os.path.join(dst, rel, f))
    with open(os.path.join(dst, "world", "catalog.jsonl"), "w") as f:
        for r in rows + newrows: f.write(json.dumps(r, ensure_ascii=True, separators=(",", ":")) + "\n")
    m = json.load(open(os.path.join(src, "manifest.json")))
    m["parts"]["world/catalog.jsonl"] = canonical.sha256_hex(open(os.path.join(dst, "world", "catalog.jsonl"), "rb").read())
    m.pop("signature", None)
    sk = Ed25519PrivateKey.generate() if not os.path.exists(KEY) else S.load_pem_private_key(open(KEY, "rb").read(), None)
    if not os.path.exists(KEY):
        os.makedirs(os.path.dirname(KEY), exist_ok=True)
        fd = os.open(KEY, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600); os.write(fd, sk.private_bytes(S.Encoding.PEM, S.PrivateFormat.PKCS8, S.NoEncryption())); os.close(fd)
    m["signature"] = {"algorithm": "ed25519", "key_id": "gate-dx-local", "value": base64.b64encode(sk.sign(signed_bytes(m))).decode()}
    json.dump(m, open(os.path.join(dst, "manifest.json"), "w"), indent=1, sort_keys=True)
    pub = base64.b64encode(sk.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)).decode()
    os.makedirs(os.path.join(dst, "keys"), exist_ok=True)
    json.dump({"keys": [{"key_id": "gate-dx-local", "public_key": pub}]}, open(os.path.join(dst, "keys", "keyring.json"), "w"))
    json.dump(meta, open(os.path.join(dst, "dx_meta.json"), "w"))
    pk = load_pack(dst, keyring=parse_keyring(json.load(open(os.path.join(dst, "keys", "keyring.json")))))
    assert len(pk.catalog) == len(rows) + len(newrows) and len(pk.tasks) == len(tids)
KEY = os.path.join(SD, "dx_gate_key.pem")
def ensure(surf):
    root = os.path.join(OUT, f"rmix40-{surf}"); ok = os.path.join(root, "dx_meta.json")
    if not os.path.exists(ok) or json.load(open(ok)).get("version") != VERSION:
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, ".lock"), "w") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)
            if not os.path.exists(ok) or json.load(open(ok)).get("version") != VERSION:
                tmp = root + ".tmp%d" % os.getpid(); shutil.rmtree(tmp, ignore_errors=True); shutil.rmtree(root, ignore_errors=True)
                build(surf, tmp); os.rename(tmp, root)
    return root, json.load(open(ok))
if __name__ == "__main__":
    for s in (sys.argv[1:] or SURFS):
        root, meta = ensure(s)
        kinds = collections.Counter(v["kind"] for c in meta["cells"].values() for v in c["dx"].values())
        print(s, root, len(meta["cells"]), "cells", dict(kinds), "nomatch", [t for t, c in meta["cells"].items() if c["nomatch"]], "proc", sum(1 for c in meta["cells"].values() if c["query"]))
