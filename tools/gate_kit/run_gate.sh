#!/bin/bash
# ORO offline gate, portable kit.   usage: ./run_gate.sh path/to/agent.py out/
# Offline only: stub store + scripted stub model; no LLM/NanoGPT/OpenRouter, no network, no upload. Needs python3 >= 3.11 and `pip install -r requirements.txt`.
# env: GATE_WORKERS (default 3)   GATE_MATRIX=quick|full (default quick: plain x good+sloppy on 10 layouts + s160 cap4; full adds nodesc and the null flavor)   GATE_DX=0 skips the near-miss "dx" combos   GATE_LAYOUTS=r42,s160 limits the layouts
# Exit 0 = every gate PASS, 1 = any FAIL. Report: OUT/SUMMARY.md, verdict.json, metrics.json, audit/, traces/, runs/
set -u
[ $# -ge 2 ] || { echo "usage: $0 path/to/agent.py out/"; exit 2; }
KIT=$(cd "$(dirname "$0")" && pwd); L=$KIT/gatelib
AGENT=$(readlink -f "$1"); OUT=$(readlink -m "$2"); mkdir -p "$OUT"
[ -f "$AGENT" ] || { echo "no such agent file: $1"; exit 2; }
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || { echo "python3 >= 3.11 required"; exit 2; }
python3 -c 'import requests, cryptography, starlark' 2>/dev/null || { echo "missing deps: pip install -r $KIT/requirements.txt"; exit 2; }
# scoring side: a private (0700) temp dir that holds the decrypted answer keys; removed on exit. It is never passed to the agent process (agent_child.py gets a scrubbed env).
GATE_SCORER_DIR=$(python3 -c "import sys; sys.path.insert(0, '$L'); import scorer_store as s; d = s.new_scorer_dir(); s.materialize(d); print(d)") || exit 2
export GATE_SCORER_DIR; trap 'rm -rf "$GATE_SCORER_DIR"' EXIT
export PYTHONDONTWRITEBYTECODE=1
cd "$KIT"
echo "== G-H hygiene"; python3 $L/hygiene.py "$AGENT" > "$OUT/hygiene.txt" 2>&1; cat "$OUT/hygiene.txt"
echo "== G3 content"; for m in default comments strict; do
  case $m in default) a="";; comments) a="--comments";; strict) a="--strict";; esac
  python3 $KIT/g3/suite_content_gate.py $a "$AGENT" > "$OUT/g3_$m.txt" 2>&1; echo "exit=$?" > "$OUT/g3_$m.exit"; sed "s/^/G3 $m /" "$OUT/g3_$m.exit"; done
echo "== G0 overlap: not in the portable kit (needs published/private agent sources); run it on the box"
echo "== G-S2 static liveness"; python3 $L/liveness_static.py "$AGENT" > "$OUT/liveness_static.txt" 2>&1; cat "$OUT/liveness_static.txt"
echo "== G-S1 stub batch"; python3 $L/run_layouts.py "$AGENT" "$OUT" --matrix "${GATE_MATRIX:-quick}" --workers "${GATE_WORKERS:-3}" ${GATE_LAYOUTS:+--layouts $GATE_LAYOUTS}
python3 $L/analyze.py "$OUT" > "$OUT/analyze.txt" 2>&1; cat "$OUT/analyze.txt"
python3 $L/make_summary.py "$OUT" "$AGENT"; RC=$?
echo "== summary: $OUT/SUMMARY.md  (exit $RC)"; exit $RC
