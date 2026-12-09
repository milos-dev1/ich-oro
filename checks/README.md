# Pre-upload checks included here

## G3 suite-content gate (portable)
`../tools/gate_kit/g3/suite_content_gate.py` is the portable copy of our G3 gate. Run it from `project/`:

```
python3 tools/gate_kit/g3/suite_content_gate.py --strict --comments myagents/oro_v0_core.py
```

Its reference corpus is built only from old public race material (see `../tools/gate_kit/PROVENANCE.md`). It is weaker than our full
G3 on our own machine, which also holds the current qualifying suite's texts and a bigger catalog. So a PASS here is necessary but
not sufficient: our team reruns the full G3 before any upload. Also follow the banned-word list in `../../docs/RULES.md` by hand.

The full G3 script from our machine (`suite_content_gate.py`) is **not** included: it only works with its corpus cache, which is built
from the qualifying-suite texts, and we keep that content away from the agent author.

## G0 overlap gate
`overlap_gate.py` (stdlib only) compares the target with source agents:

```
python3 checks/overlap_gate.py myagents/oro_v0_core.py [PUBLISHED.py ...] priv:checks/priv_refs/oro_base_v0_8ccdba4.py priv:checks/priv_refs/quillion_love_8ac1950.py
```

* Plain sources are treated as **public** (FAIL at Jaccard-type id5/wnw/tok5 >= 0.95 or ast8 >= 0.96).
* `priv:` sources are another hotkey's **unpublished** code, including our own other hotkey (FAIL at >= 0.85, ast8 >= 0.88).
* WARN = within 0.02 below a bar.

## priv_refs/ (for G0 comparison only, never copy from)
* `oro_base_v0_8ccdba4.py`: our earlier v0 base (an ancestor of v0-core on our other line).
* `quillion_love_8ac1950.py`: our "love" agent line.

Both passed the full G3 strict gate, so they carry no suite-specific content. Do not reuse their code or prompts in v0-core;
G0 with `priv:` exists to make sure two hotkeys don't share a lineage.

Baseline (Dec 8 2026), v0-core d0295b8 vs these refs:

| ref | id5 | wnw | tok5 | ast8 | result |
|---|---|---|---|---|---|
| priv: oro_base_v0_8ccdba4 | 0.700 | 0.687 | 0.729 | 0.766 | PASS |
| priv: quillion_love_8ac1950 | 0.016 | 0.047 | 0.044 | 0.230 | PASS |

Note the 0.70-0.77 against oro_base_v0: v0-core already descends from it, so keep new code written fresh and watch this number.
