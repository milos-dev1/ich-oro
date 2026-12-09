#!/usr/bin/env python3
"""analyze.py OUTDIR [--audit SCRIPT]: per-combo metrics from OUTDIR/runs, per-combo schema_call_audit (the gate script, run on that layout's tools.json), metrics.json.
Metrics: orders, declines, unfinished, invalid_arguments (calls the stub env rejected on schema), tool-level issues, identical repeats after a rejection
(consecutive = the audit's definition; any = identical to ANY earlier rejected call in the episode), steps."""
import json, os, sys, glob, subprocess, collections, argparse
HERE = os.path.dirname(os.path.abspath(__file__)); GATES = os.path.dirname(HERE); sys.path.insert(0, HERE)
import layouts as LY
AUDIT = os.environ.get("GATE_AUDIT", os.path.join(HERE, "schema_call_audit.py"))
SCORER = os.path.join(os.environ.get("GATE_SCORER_DIR", ""), "rmix40")   # scoring side only (answer keys)
def outcome(r):
    fin = [e for e in r.get("ended_by") or [] if e.get("kind") == "finish"]; fc = [e for e in r.get("ended_by") or [] if e.get("kind") == "finish_check"]
    reason = fin[-1].get("reason") if fin else None; fck = ((fc[-1].get("order") or {}).get("kind")) if fc else None
    if reason == "order" or fck == "order": return "order"
    if reason == "decline" or fck == "decline": return "decline"
    return "unfinished"
_EXP = {}
def expected(task, surf):
    """order if the answer key has a passing cart, else decline (4 of the 40 rmix40 cells are decline-correct)"""
    k = (task, surf)
    if k not in _EXP:
        try: a = json.load(open(f"{SCORER}/rmix40-{surf}/answers/{task}.json"))["answer"]["local_v2"]; _EXP[k] = "order" if a.get("pass_carts") else "decline"
        except Exception: _EXP[k] = "order"
    return _EXP[k]
def dx_expect(r):
    """dx cells: the cell plan's expectation (no-match cells expect a decline)"""
    return (r.get("dx") or {}).get("expect")
_OK = {}
def ok_carts(task, surf):
    """carts the pack's answer key accepts (pass + process-only), normalised"""
    k = (task, surf)
    if k not in _OK:
        try:
            a = json.load(open(f"{SCORER}/rmix40-{surf}/answers/{task}.json"))["answer"]["local_v2"]
            _OK[k] = {"|".join(sorted(c.split("|"))) for c in (a.get("pass_carts") or []) + (a.get("prm_only_carts") or [])}
        except Exception: _OK[k] = set()
    return _OK[k]
def offkey(r):
    """an order whose cart (ids x qty) is not one of the answer key's accepting carts (informational; the stub model's own picks are not agent decisions)"""
    if outcome(r) != "order" or not r.get("order_lines"): return False
    cart = "|".join(sorted(f"{i}x{q}" for i, q in r["order_lines"]))
    return cart not in ok_carts(r["task"], r.get("surface"))
def is_rej(c):
    try: o = json.loads(c["obs"]) if c.get("obs") else {}
    except Exception: o = {}
    return bool(c.get("rejected")) or (isinstance(o, dict) and ("error" in o or "issue" in o))
def episode_stats(r):
    seen_rej = set(); prev = None; cons = anyr = 0; issues = 0
    for c in r.get("calls", []):
        if c["tool"].startswith("HTTP"): continue
        sig = (c["tool"], json.dumps(c.get("args"), sort_keys=True)); rej = is_rej(c)
        if sig in seen_rej: anyr += 1
        if prev is not None and prev[0] == sig and prev[1]: cons += 1
        if rej:
            seen_rej.add(sig)
            if not c.get("rejected"): issues += 1
        prev = (sig, rej)
    return cons, anyr, issues
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("outdir"); a = ap.parse_args()
    out = a.outdir; os.makedirs(os.path.join(out, "traces"), exist_ok=True); os.makedirs(os.path.join(out, "audit"), exist_ok=True)
    M = {}
    for d in sorted(glob.glob(os.path.join(out, "runs", "*__*__*"))):
        combo = os.path.basename(d); lay, var, fl = combo.split("__")
        runs = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(d, "*.json")))]
        eps = []; m = collections.Counter(); steps = []; clients_dead = 0; episodes_no_client = 0; msgs_over = 0
        reasons = collections.Counter()
        for r in runs:
            o = outcome(r); m[o] += 1; steps.append(r.get("steps", 0)); exp = dx_expect(r) or expected(r["task"], r.get("surface"))
            bdx = len((r.get("dx") or {}).get("bought_dx") or [])
            m["correct"] += (o == exp and bdx == 0); m["expect_decline"] += (exp == "decline")   # dx combos: buying any distractor is wrong
            m["distractor_buys"] += bdx > 0; m["distractor_lines"] += bdx; m["nomatch_cells"] += bool((r.get("dx") or {}).get("nomatch")); m["nomatch_buys"] += bool((r.get("dx") or {}).get("nomatch")) and o == "order"
            m["offkey_buys"] += offkey(r); m["query_changed"] += bool((r.get("dx") or {}).get("query_changed"))
            for b in (r.get("dx") or {}).get("bought_dx") or []: m["dxkind_" + b["kind"]] += 1
            cons, anyr, iss = episode_stats(r)
            m["rejected_calls"] += r.get("rejected_calls", 0); m["identical_repeats_consecutive"] += cons; m["identical_repeats_any"] += anyr; m["tool_issues"] += iss
            m["calls"] += len([c for c in r.get("calls", []) if not c["tool"].startswith("HTTP")]); m["exc"] += bool(r.get("exc")); m["killed"] += bool(r.get("killed"))
            m["eps_with_rejection"] += r.get("rejected_calls", 0) > 0
            cl = r.get("clients") or []
            if not cl: episodes_no_client += 1
            clients_dead += sum(1 for c in cl if c["probe_requests_sent"] < 1)
            for c in r.get("calls", []):
                if is_rej(c) and not c["tool"].startswith("HTTP"):
                    try: reasons[(c["tool"], (json.loads(c["obs"]).get("detail") or json.loads(c["obs"]).get("issue") or json.loads(c["obs"]).get("error") or "")[:70])] += 1
                    except Exception: pass
            eps.append({"task_id": r["task"], "interaction": [{"calls": [{"call_id": str(i), "tool_name": c["tool"], "args": c["args"] or {}, "observation": c["obs"]} for i, c in enumerate(r.get("calls", [])) if not c["tool"].startswith("HTTP")]}]})
        n = len(runs)
        tfile = os.path.join(out, "traces", combo + ".json"); json.dump(eps, open(tfile, "w"))
        tools = os.path.join(GATES, "layouts", lay, "tools.json")
        p = subprocess.run([sys.executable, AUDIT, tools, tfile], capture_output=True, text=True)
        open(os.path.join(out, "audit", combo + ".txt"), "w").write(p.stdout + p.stderr)
        summ = p.stdout.strip().splitlines()[0] if p.stdout.strip() else p.stderr[-200:]
        import re
        mm = re.search(r"calls (\d+)\s+schema-violating calls (\d+)\s+repeated rejected calls (\d+)\s+calls to unknown tools (\d+)", summ)
        M[combo] = dict(distractor_buys=m["distractor_buys"], distractor_lines=m["distractor_lines"], nomatch_cells=m["nomatch_cells"], nomatch_buys=m["nomatch_buys"], offkey_buys=m["offkey_buys"], query_changed=m["query_changed"],
                        dx_kinds={k[7:]: v for k, v in m.items() if k.startswith("dxkind_")}, layout=lay, variant=var, flavor=fl, episodes=n, orders=m["order"], correct=m["correct"], expect_decline=m["expect_decline"], declines=m["decline"], unfinished=m["unfinished"], steps_mean=round(sum(steps) / max(n, 1), 1), steps_max=max(steps or [0]),
                        calls=m["calls"], invalid_arguments=m["rejected_calls"], episodes_with_invalid=m["eps_with_rejection"], tool_issues=m["tool_issues"],
                        identical_repeats_consecutive=m["identical_repeats_consecutive"], identical_repeats_any=m["identical_repeats_any"], exc=m["exc"], killed=m["killed"],
                        audit_exit=p.returncode, audit_calls=int(mm.group(1)) if mm else None, audit_violations=int(mm.group(2)) if mm else None, audit_repeats=int(mm.group(3)) if mm else None, audit_unknown_tools=int(mm.group(4)) if mm else None,
                        audit_summary=summ, dead_client_probes=clients_dead, episodes_without_clients=episodes_no_client,
                        top_rejections=[[list(k), v] for k, v in reasons.most_common(6)])
    json.dump(M, open(os.path.join(out, "metrics.json"), "w"), indent=1)
    print("combo                       n  orders correct dxbuys offkey decl unf  invalid  rep(c/any)  audit(viol/rep/exit)  steps  deadclients")
    for k, v in M.items():
        print(f"{k:28} {v['episodes']:3} {v['orders']:5} {v['correct']:6} {v['distractor_buys']:6} {v['offkey_buys']:6} {v['declines']:4} {v['unfinished']:3} {v['invalid_arguments']:8} {v['identical_repeats_consecutive']:4}/{v['identical_repeats_any']:<4} {v['audit_violations']}/{v['audit_repeats']}/{v['audit_exit']:>3}  {v['steps_mean']:5} {v['dead_client_probes']}")
main()
