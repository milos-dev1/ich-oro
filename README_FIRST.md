# ORO v0-core handoff (Dec 8 2026)

Fix our ORO (Bittensor subnet 15) shopping agent **v0-core** so its real-task score goes from **0.27** to **>= 0.55**.
Open this folder as a project in Cursor and paste `PROMPT.md` into Cursor.

## What's in the zip
```
README_FIRST.md          this file
PROMPT.md                ready-to-paste Cursor prompt: goal, 6 fixes, top-agent ideas, self-tests, what to hand back
docs/
  RULES.md               submit rules, anti-cheat rules, G3 banned words, G0 bars, pass bar, deadline
  LATEST_RESULTS.md      real-task test 343 (0.27) + offline kit results, aggregated
  box_gate_SUMMARY_d0295b8.md   our offline gate report for this exact file
project/
  myagents/oro_v0_core.py    the agent (commit d0295b8, sha256 5e424811...c147, 206,065 bytes)
  myagents/__init__.py       empty; lets the tests import the agent
  tests/test_oro_v0_core.py  pytest suite (24 tests)
  src/agent/proxy_client.py  ORO ProxyClient (the agent's only non-stdlib import)
  pyproject.toml             pytest settings (pythonpath) and ruff config
  tools/gate_kit/            offline gate kit (stub store + stub model; no network, no keys)
  checks/                    G0 overlap gate, priv_refs/ (G0 comparison only), README for the checks
  docs/official_oro/         official ORO README, miner guide, Code Requirements page, LICENSE
```
Source: private repo branch `cursor/oro-v0-core`, commit `aa91f63` (agent added in `d0295b8`). No git history is included.

## Setup
* Linux, Python >= 3.11.
```
cd project
python3 -m venv .venv && . .venv/bin/activate
pip install pytest requests cryptography starlark-pyo3
```
No API keys are needed for pytest or the offline gate kit.

## Run
```
# unit tests (baseline: 24 passed)
python -m pytest -q tests/test_oro_v0_core.py

# offline gate kit, all 10 layouts (baseline: ~20 min on 3 workers; one layout with 5 combos took ~3 min)
cd tools/gate_kit && GATE_WORKERS=3 bash ./run_gate.sh ../../myagents/oro_v0_core.py out/ ; cd ../..
# quick subset while iterating:
#   cd tools/gate_kit && GATE_WORKERS=3 GATE_LAYOUTS=r42,s160 bash ./run_gate.sh ../../myagents/oro_v0_core.py out_quick/

# G3 suite-content gate (portable copy)
python3 tools/gate_kit/g3/suite_content_gate.py --strict --comments myagents/oro_v0_core.py

# G0 overlap vs our other lines (private-lineage refs)
python3 checks/overlap_gate.py myagents/oro_v0_core.py priv:checks/priv_refs/oro_base_v0_8ccdba4.py priv:checks/priv_refs/quillion_love_8ac1950.py
```
Gate kit output: `out/SUMMARY.md` (read this first), `verdict.json`, `analyze.txt`, `runs/`.
The kit's overall VERDICT still uses the old ">= 39/40 correct" line, which we no longer require. Judge the kit by the hard floor:
**0 unfinished, 0 invalid_arguments, 0 audit violations, 0 no-match buys, 0 sold-out buys** on all 10 layouts.

## Baseline of this file (d0295b8)
* pytest: 24 passed (run in a fresh copy of `project/` from this zip).
* Gate kit from this zip, s160 layout subset (5 combos, 200 episodes, ~3 min, 3 workers): ran fine, 0 harness failures;
  0 unfinished, 0 invalid_arguments, 0 audit violations, 0 distractor/no-match buys, matching our full box run.
  We skipped the full 10-layout kit run here because it takes ~20 min; our full box run is in `docs/box_gate_SUMMARY_d0295b8.md`.
* Offline kit (our full run, 1280 episodes): hard floor PASS (0 / 0 / 0 / 0 / 0), but over-declining (12-26 orders per 40 cells).
* G3 strict: PASS. G0: PASS (vs priv refs: oro_base_v0 id5 0.700 / ast8 0.766; love id5 0.016 / ast8 0.230).
* Real-task test 343: **0.27**, 15 orders (6 right), 15 declines (13 wrong), 0 shopper messages.

## Optional: live test with real models
If you test the agent live yourself, use **NanoGPT subscription models only** (glm-5.3-flash, kimi-k2.6, deepseek-v3.2), by
changing only the 3 model lines near the top of the agent (`CHEAP_MODEL`, `SONNET_MODEL`, `STRONG_MODEL`, ~L21-23). Never use
paid-credit models. Hand back the file with the submit models in those 3 lines: `anthropic/claude-haiku-5.5`,
`anthropic/claude-sonnet-5.5`, `openai/gpt-6-luna`. Keep exactly these 3 distinct one-line model constants, with no model-keyed
rate tables or extra model names elsewhere, so the swap stays a 3-line diff.

## Bring back
Just the fixed agent, saved under a distinct name **`oro_v0_core_<shortsha>.py`**, plus its commit (if committed), sha256, size
in bytes, pytest count, the gate-kit per-layout table (all 10 layouts) and the G3 strict / G0 results. Don't send anything else.

## After hand-back (team re-check)
The team reruns the full G3, the client-liveness check, G0 (public plus priv refs) and the offline floor kit before the tester.
Then the tester runs it once on the real pack (NanoGPT, 3 workers, ~22 min): >= 0.55 passes; 0.55-0.70 is rerun.

Deadline: the fixed file must reach the team by **2:00 PM ET, Dec 9 2026**, for the slot around **8:16 PM ET, Dec 9 2026**.
