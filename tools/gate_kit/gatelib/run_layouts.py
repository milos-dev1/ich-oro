#!/usr/bin/env python3
"""run_layouts.py AGENT OUTDIR [--workers N] [--matrix full|quick] [--layouts a,b] [--timeout S]
Runs the stub batch: for every combo (layout, variant, flavor) all 40 rmix40 cells, one harness process per episode.
variant: plain | nodesc (empty descriptions) | cap4 (s160 only: contrast_products rejects >4 ids) | dx (near-miss distractors, no-match cells, procedure sentences; good flavor)   flavor: good | sloppy | null (see stub_llm_gate.py)
Results: OUTDIR/runs/<layout>__<variant>__<flavor>/<task>.json"""
import json, os, sys, subprocess, time, argparse, concurrent.futures as cf
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import layouts as LY
ap = argparse.ArgumentParser(); ap.add_argument("agent"); ap.add_argument("outdir"); ap.add_argument("--workers", type=int, default=int(os.environ.get("GATE_WORKERS", "3")))
ap.add_argument("--matrix", default="full"); ap.add_argument("--layouts", default=""); ap.add_argument("--timeout", type=int, default=150); ap.add_argument("--agent-label", default=""); ap.add_argument("--only", default="", help="only these variants, e.g. dx")
a = ap.parse_args(); a.outdir = os.path.abspath(a.outdir)
cells = json.load(open(os.path.join(os.path.dirname(HERE), "data", "packs", "cells.json"))); tids = sorted(cells)   # task ids + cell parameters only (no answers)
lays = a.layouts.split(",") if a.layouts else LY.ORDER
combos = []
for l in lays:
    for v in (["plain"] if a.matrix == "quick" else ["plain", "nodesc"]):
        for f in ("good", "sloppy"): combos.append((l, v, f))
    if a.matrix != "quick": combos.append((l, "plain", "null"))
    if os.environ.get("GATE_DX", "1") != "0": combos.append((l, "dx", "good"))   # near-miss distractor cells (dx_build.py), good flavor only (adds ~45% runtime to quick); GATE_DX=0 skips
    if l == "s160":
        for f in ("good", "sloppy"): combos.append((l, "cap4", f))
if a.only: combos = [c for c in combos if c[1] in a.only.split(",")]
os.makedirs(a.outdir, exist_ok=True)
if any(c[1] == "dx" for c in combos):
    import dx_build
    for _s in dx_build.SURFS: dx_build.ensure(_s)
jobs = []
for (l, v, f) in combos:
    d = os.path.join(a.outdir, "runs", f"{l}__{v}__{f}"); os.makedirs(d, exist_ok=True)
    for t in tids:
        if not os.path.exists(os.path.join(d, t + ".json")): jobs.append((l, v, f, t, os.path.join(d, t + ".json")))
def one(j):
    l, v, f, t, out = j
    env = dict(os.environ, STUB_FLAVOR=f, NODESC="1" if v == "nodesc" else "0", CAP4="1" if v == "cap4" else "0", DX="1" if v == "dx" else "0")
    try:
        p = subprocess.run(["timeout", str(a.timeout), "python3", os.path.join(HERE, "harness_gate.py"), os.path.abspath(a.agent), l, t, "plain", out], capture_output=True, text=True, env=env, cwd=HERE)
        return j, p.returncode, (p.stdout + p.stderr)[-300:]
    except Exception as e:
        return j, -1, repr(e)
t0 = time.time(); bad = 0
with cf.ThreadPoolExecutor(a.workers) as ex, open(os.path.join(a.outdir, "runs.log"), "a") as lg:
    for j, rc, tail in ex.map(one, jobs):
        if rc != 0 or not os.path.exists(j[4]):
            bad += 1; lg.write(f"FAILED rc={rc} {j[:4]} {tail!r}\n"); lg.flush()
print(f"ran {len(jobs)} episodes in {round(time.time()-t0)}s, harness failures {bad}, combos {len(combos)}", flush=True)
sys.exit(0)
