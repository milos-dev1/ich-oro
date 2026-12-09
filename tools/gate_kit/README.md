# ORO offline gate: portable kit

Offline upload gate for an ORO shopping agent file (`agent_main(problem_data)`), packaged to run from any directory on a plain Linux VM.
No LLM, no network, no API keys, no VPS, no Docker. Python >= 3.11.

```
pip install -r requirements.txt            # requests, cryptography, starlark-pyo3 (the env runtime's Starlark sandbox)
GATE_WORKERS=3 ./run_gate.sh path/to/agent.py out/      # exit 0 = every gate PASS, 1 = any FAIL
```
Reads `out/SUMMARY.md` first (verdict, per-layout table, per-combo table); also `verdict.json`, `metrics.json`, `audit/`, `traces/`, `runs/<layout>__<variant>__<flavor>/<task>.json`.
Run time for a 250 KB agent with 3 workers: see "Timing" at the end. Env: `GATE_WORKERS` (default 3), `GATE_MATRIX=quick|full` (default quick), `GATE_DX=0` (skip near-miss combos), `GATE_LAYOUTS=r42,s160` (subset of layouts, for fast iteration; the final check needs all 10).

## What it checks
| gate | what |
|---|---|
| G-H hygiene | size <= 950 KB, syntax, one top-level `agent_main`, no prohibited imports, no eval/exec/file writes |
| G3 content | no string constant or docstring holding task text, shopper replies, catalog titles or race tool-name words (default, `--comments`, `--strict`). **Corpus is reduced in this kit**, see PROVENANCE.md |
| G-S2 liveness | every `ProxyClient` has `max_retries >= 1` (static) and puts a request on the wire (runtime probe) |
| G-S1 schema surface | the agent is run on 10 tool layouts x 40 tasks x flavors (plain/nodesc/cap4/dx; good + sloppy stub model), every call validated against that layout's tools.json. Pass = >= 39/40 *correct* in every combo (right outcome and no distractor bought), 0 unfinished, 0 schema violations, 0 repeats after a rejection |
| G0 overlap | **not in the kit** (needs published and other miners' agent sources). Run it on the box before any upload |

## Rules for whoever (human or agent) uses the kit
* The agent under test runs in its own process (`gatelib/agent_child.py`): scrubbed environment, empty private cwd, vendored `ProxyClient`, loopback-only network. It is given no path to the scorer side.
* Do NOT open `data/_scorer/`, `gatelib/scorer_store.py`, `gatelib/stub_llm_gate.py`, `gatelib/harness_gate.py`, `gatelib/dx_build.py` or the decrypted `$GATE_SCORER_DIR` while building an agent: they are the scoring side (answer keys of the 40 gate tasks, the scripted stub model that "knows" the right items, the distractor planner). An agent tuned to them passes the gate and proves nothing. Read only `SUMMARY.md` and the failing episode JSONs under `out/runs/`.
* The stub model is a stand-in for a competent LLM: it never picks a distractor itself and its "judge" answers always say "holds". So dx results measure the agent's own code paths, not model quality. A pass here is necessary, not sufficient: the real test is the NanoGPT run on the race surface.
* Never copy task text, shopper replies, catalog titles or tool-name words into the agent (G3 checks this, but only against the reduced corpus).

## Layout
```
run_gate.sh  requirements.txt  README.md  PROVENANCE.md
gatelib/    harness + analysis (scoring side files listed above)
layouts/    the 10 tool layouts the agent is served (tools.json + meta.json each)
data/schemas/   tools.json schemas of the real-pack layouts (r42 r45 r46 s160 syn)
data/packs/     the 40 task prompts (tasks/), cells.json, shared catalog (gz) + search indexes, per-surface Starlark world code
data/_scorer/   scorer.bin: answer keys, obfuscated (scoring side only)
g3/         suite_content_gate.py + corpus/ (old public race texts)
vendor/     oro_env_runtime 4.0.1 (MIT, unmodified) and the ORO ProxyClient shim the agent imports as src.agent.proxy_client
```

## Timing
quillion_love_ac116c3 (257 KB), GATE_WORKERS=3, quick matrix (32 combos x 40 = 1280 episodes): ~9 min for the episode batch, ~10 min total on an 8-core box. Memory: ~150 MB per worker.
