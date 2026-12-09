# Cloud agent: next step (offline floor kit)

The repo is **private**. Commit `bee93e8` on branch `round3-finish` (also on `main`) added the offline gate kit and G0 checks. Pull the latest `round3-finish` before doing anything else.

## What is in the repo now
- `tools/gate_kit/` including `run_gate.sh`, layouts, packs, scorer, gatelib, g3, vendor
- `checks/` including G0 and `priv_refs/`
- Round-3 agent: `myagents/oro_v0_core.py` / `myagents/oro_v0_core_25d84d5.py`
- Round-2 reference (do not edit): `myagents/oro_v0_core_b09fc9d.py`

## Your job
1. Sync to latest `round3-finish`.
2. Install deps, run pytest, then the **full** offline floor kit on all 10 layouts. Do not skip this.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install pytest requests cryptography starlark-pyo3
pip install -r tools/gate_kit/requirements.txt
python -m pytest -q tests
cd tools/gate_kit
GATE_WORKERS=3 bash ./run_gate.sh ../../myagents/oro_v0_core.py out/
```

3. Also run (from repo root, venv active):

```bash
python3 tools/gate_kit/g3/suite_content_gate.py --strict --comments myagents/oro_v0_core.py
python3 checks/overlap_gate.py myagents/oro_v0_core.py priv:checks/priv_refs/oro_base_v0_8ccdba4.py priv:checks/priv_refs/quillion_love_8ac1950.py
```

## How to judge the kit
- Ignore the old overall VERDICT line that wants >= 39/40 correct (stub-judge artifact).
- Hard floor that must pass on **all 10 layouts** (r36 r38 r42 r43a r43b r45 r46 r47 s160 syn):
  - 0 unfinished
  - 0 invalid_arguments
  - 0 audit violations
  - 0 no-match / distractor buys
  - 0 sold-out buys
- Soft targets: min correct about 33-36 on 9 layouts; **r47 dx >= 30/40**.
- Read `tools/gate_kit/out/SUMMARY.md` first. You may look at failing episode JSONs under `out/runs/`.

## Rules while fixing
- Do **not** open the scoring side for tuning: `data/_scorer/`, `gatelib/scorer_store.py`, `gatelib/stub_llm_gate.py`, `gatelib/harness_gate.py`, `gatelib/dx_build.py`.
- Keep the 3 model constants unchanged (`anthropic/claude-haiku-5.5`, `anthropic/claude-sonnet-5.5`, `openai/gpt-6-luna`).
- Keep LF endings, size <= 950 KB, no banned G3 words, no task text in strings/comments.
- Do **not** reintroduce an `_unmet` veto in `_choose` (that collapsed plain layouts before).
- If plain-layout order counts drop a lot, revert `names_the_kind` first.

## If the floor fails
Fix the agent, re-run pytest + the full kit, and repeat until the floor is clean or you hit a clear wall. Prefer 0 no-match buys over chasing high correct counts.

## Hand back
Update the PR with:
1. Final `myagents/oro_v0_core.py` and matching `myagents/oro_v0_core_<first7ofsha256>.py`
2. Full sha256, size, pytest count
3. The per-layout table from `out/SUMMARY.md` (all 10 layouts)
4. G3 strict and G0 results
5. Candid note of anything still short of the r47 dx / soft targets

Deadline for the file: **2:00 PM ET, Dec 9 2026**. Prioritise a floor-passing file over perfect soft scores.
