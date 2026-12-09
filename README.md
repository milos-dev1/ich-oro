# ich-oro

ORO v0-core agent (round 3). Repo is private so the offline kit is included.

## Layout
- myagents/oro_v0_core.py : current build
- myagents/oro_v0_core_25d84d5.py : round-3 hand-back copy
- myagents/oro_v0_core_b09fc9d.py : round-2 build
- tests/test_oro_v0_core.py : pytest
- src/agent/proxy_client.py : ProxyClient
- tools/gate_kit/ : offline floor kit. From tools/gate_kit run:
  GATE_WORKERS=3 bash ./run_gate.sh ../../myagents/oro_v0_core.py out/
- checks/ : G0 overlap gate + priv_refs
- docs/official_oro/ and docs/team/ : rules
- PROMPT.md / README_FIRST.md : original handoff

## Setup
Python >= 3.11
python3 -m venv .venv && . .venv/bin/activate
pip install pytest requests cryptography starlark-pyo3
pip install -r tools/gate_kit/requirements.txt
python -m pytest -q tests
cd tools/gate_kit && GATE_WORKERS=3 bash ./run_gate.sh ../../myagents/oro_v0_core.py out/

Do not open the scoring side for tuning. Judge from out/SUMMARY.md.