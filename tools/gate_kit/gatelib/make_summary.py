#!/usr/bin/env python3
"""make_summary.py OUTDIR AGENT.py -> OUTDIR/SUMMARY.md, OUTDIR/verdict.json ; exit 1 if any gating gate FAILs.
Gates: G-H hygiene | G3 (default exit 0, strict TOOL warnings 0, no n-gram/table FAIL; strict raw exit shown) | (G0 not in the kit) | G-S1 per layout (audit 0 violations/0 repeats, >=39/40 orders, every gating combo) | G-S2 liveness (static + runtime probe)
Gating combos = flavors good+sloppy x variants plain/nodesc/cap4. flavor null is informational."""
import json, os, re, sys, glob, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import layouts as LY
out, agent = sys.argv[1], sys.argv[2]
def rd(p):
    try: return open(os.path.join(out, p), errors="replace").read()
    except Exception: return ""
G = {}; L = []
def gate(name, ok, info): G[name] = (ok, info)
# G-H
hy = rd("hygiene.txt"); hok = bool(hy) and "FAIL" not in hy
gate("G-H hygiene (size<=950KB, syntax, single agent_main, imports, no eval/exec/writes)", hok, "; ".join(l.split(" - ", 1)[0] + ":" + l.split(" - ", 1)[-1][:90] for l in hy.splitlines() if l.startswith(("PASS", "FAIL")) and not l.startswith(("PASS sha", "PASS syntax"))))
# G3
def g3(n): return rd(f"g3_{n}.txt")
ex = {k: (re.search(r"exit=(\d+)", rd(f"g3_{k}.exit")) or [0, "?"])[1] for k in ("default", "comments", "strict")}
st = g3("strict"); m = re.search(r"FAIL: ngram=(\d+) tool_table=(\d+)\s*\|\s*WARN: ngram=(\d+) tool=(\d+)", st)
fail_ng, fail_tt, warn_ng, warn_tool = (int(x) for x in m.groups()) if m else (-1, -1, -1, -1)
toolw = [l.strip() for l in st.splitlines() if l.strip().startswith("WARN TOOL")]
g3ok = ex["default"] == "0" and ex["comments"] == "0" and fail_ng == 0 and fail_tt == 0 and warn_tool == 0
gate("G3 content (default exit 0, --comments exit 0, FAIL ngram/table 0, strict TOOL warnings 0)", g3ok,
     f"default exit {ex['default']}, --comments exit {ex['comments']}, --strict exit {ex['strict']}; FAIL ngram={fail_ng} tool_table={fail_tt}; strict WARN ngram={warn_ng} (4-word prompt phrases) TOOL={warn_tool} {toolw}")
# G0 overlap needs published/private agent sources: NOT part of the portable kit (run it on the box).
# liveness
ls = rd("liveness_static.txt"); lse = "max_retries<1: 0" in ls and "FAIL" not in ls
M = json.load(open(os.path.join(out, "metrics.json"))) if os.path.exists(os.path.join(out, "metrics.json")) else {}
dead = sum(v["dead_client_probes"] for v in M.values()); noc = sum(v["episodes_without_clients"] for v in M.values())
nclients = "static: " + "; ".join(re.findall(r"(?:OK|FAIL|WARN) ProxyClient\(\.\.\.\) L\d+ max_retries=\S+", ls))
gate("G-S2 client liveness (static max_retries>=1 on every ProxyClient + runtime probe through vendored ProxyClient, HTTP mocked)", lse and dead == 0 and noc == 0 and bool(M),
     f"{nclients}; runtime: dead client probes {dead}, episodes with no client seen {noc}, episodes {sum(v['episodes'] for v in M.values())}")
# G-S1
rows = []; s1ok = True; tot_bad = 0
for lay in LY.ORDER:
    cs = [v for v in M.values() if v["layout"] == lay and v["flavor"] in ("good", "sloppy")]
    inf = [v for v in M.values() if v["layout"] == lay and v["flavor"] not in ("good", "sloppy")]
    if not cs: rows.append((lay, None)); s1ok = False; continue
    viol = sum(v["audit_violations"] or 0 for v in cs); rep = sum(v["audit_repeats"] or 0 for v in cs); rep_any = sum(v["identical_repeats_any"] for v in cs)
    mino = min(v["correct"] for v in cs); mino_o = min(v["orders"] for v in cs); dxb = sum(v.get("distractor_buys", 0) for v in cs); okb = sum(v.get("offkey_buys", 0) for v in cs); dxc = [v for v in cs if v["variant"] == "dx"]; inval = sum(v["invalid_arguments"] for v in cs); steps = round(sum(v["steps_mean"] for v in cs) / len(cs), 1)
    unf = sum(v["unfinished"] for v in cs); dec = sum(v["declines"] for v in cs)
    ok = viol == 0 and rep == 0 and mino >= 39 and unf == 0 and all(v["audit_exit"] == 0 for v in cs) and all(v["episodes"] == 40 for v in cs)
    s1ok &= ok; tot_bad += (not ok)
    worst = min(cs, key=lambda v: v["correct"]); info = ""
    if inf: info = "; null-flavor: " + ", ".join(f"{v['orders']}/40 orders {v['audit_violations']} viol" for v in inf)
    rows.append((lay, dict(dxb=dxb, okb=okb, dxn=len(dxc), nm=sum(v.get("nomatch_buys", 0) for v in dxc), mino_o=mino_o, ok=ok, viol=viol, rep=rep, rep_any=rep_any, mino=mino, inval=inval, steps=steps, unf=unf, dec=dec, combos=len(cs), worst=f"{worst['variant']}/{worst['flavor']}", info=info, top=[t for v in cs for t in v["top_rejections"]][:2])))
gate("G-S1 schema surface, all layouts (0 audit violations, 0 repeats, >=39/40 correct (outcome right and no distractor bought) in every combo, 0 unfinished)", s1ok, f"{sum(1 for r in rows if r[1] and r[1]['ok'])}/{len(rows)} layouts pass")
allok = all(v[0] for v in G.values())
sha = hashlib.sha256(open(agent, "rb").read()).hexdigest()
md = [f"# ORO offline upload gate: {os.path.basename(agent)}", f"sha256 `{sha}`, {os.path.getsize(agent)} bytes. Offline only: stub store + scripted stub model, no real LLM, no uploads.", "",
      f"## VERDICT: {'PASS' if allok else 'FAIL'}", "", "| gate | result | numbers |", "|---|---|---|"]
for k, (ok, info) in G.items(): md.append(f"| {k} | **{'PASS' if ok else 'FAIL'}** | {info} |")
md += ["", "## G-S1 per layout (combos = plain/nodesc/cap4 x flavors good+sloppy; 40 cells each)", "", "| layout | fidelity | result | audit violations | repeats after rejection (audit / any) | invalid_arguments (env rejections) | min correct/40 (min orders) | distractor buys (dx cells; no-match buys) | off-key buys (info) | declines | unfinished | steps mean | worst combo |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for lay, r in rows:
    if r is None: md.append(f"| {lay} | {LY.LAYOUTS[lay]['fidelity']} | no data | | | | | | | | | | |"); continue
    md.append(f"| {lay} | {LY.LAYOUTS[lay]['fidelity']} | **{'PASS' if r['ok'] else 'FAIL'}** | {r['viol']} | {r['rep']} / {r['rep_any']} | {r['inval']} | {r['mino']} ({r['mino_o']}) | {r['dxb']} ({r['nm']}) | {r['okb']} | {r['dec']} | {r['unf']} | {r['steps']} | {r['worst']}{r['info']} |")
md += ["", "## Per combo", "", "| combo | orders | correct | distractor buys (kinds) | off-key buys | decl | unfinished | invalid_arguments | audit viol/rep | repeats consec/any | steps mean/max | top rejections |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
for k, v in M.items(): md.append(f"| {k} | {v['orders']}/{v['episodes']} | {v['correct']}/{v['episodes']} | {v.get('distractor_buys', 0)} {v.get('dx_kinds') or ''} | {v.get('offkey_buys', 0)} | {v['declines']} | {v['unfinished']} | {v['invalid_arguments']} | {v['audit_violations']}/{v['audit_repeats']} | {v['identical_repeats_consecutive']}/{v['identical_repeats_any']} | {v['steps_mean']}/{v['steps_max']} | {'; '.join(str(t[0][1])[:50] + ' x' + str(t[1]) for t in v['top_rejections'][:2])} |")
open(os.path.join(out, "SUMMARY.md"), "w").write("\n".join(md) + "\n")
json.dump({"agent": agent, "sha256": sha, "pass": allok, "gates": {k: {"pass": v[0], "info": v[1]} for k, v in G.items()}, "layouts": {l: r for l, r in rows}}, open(os.path.join(out, "verdict.json"), "w"), indent=1, default=str)
print("\n".join(md[:14])); sys.exit(0 if allok else 1)
