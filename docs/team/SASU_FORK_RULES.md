# ORO agent rules and pass bar (team policy, Dec 8 2026)

The official ORO rules are in `../project/docs/official_oro/code-requirements.md` (ORO "Code Requirements" page) and
`../project/docs/official_oro/miner-guide.md`. This file adds our team's own policy on top.

## Submit file
* One single Python file with one top-level `agent_main(problem_data)`.
* Size <= 950 KB (ORO's own check says under 1 MB; we use 950 KB).
* Imports: Python standard library + `src` (in practice `from src.agent.proxy_client import ProxyClient`) only.
  The ORO prohibited-import list (os, subprocess, socket, http, urllib, requests, ctypes, pickle, shutil, base64, binascii,
  codecs, zlib, ...) applies; `os.path`, `urllib.parse`, `from os import getenv/environ` are allowed.
* No `eval`, `exec`, `__import__`, no file writes.
* LLM calls only through `ProxyClient`; every `ProxyClient(...)` has `max_retries >= 1`.

## Models
* Submit models: `anthropic/claude-haiku-5.5` (cheap), `anthropic/claude-sonnet-5.5`, `openai/gpt-6-luna` (spare/strongest).
* Local team tests use NanoGPT models; the model ids are swapped by the team before submit, not by you.
* Model budget: about 70-75% cheap, 20-25% Sonnet, about 5% strongest.
* **Model lines:** keep exactly 3 distinct one-line string model constants near the top (~L21-23): `CHEAP_MODEL`, `SONNET_MODEL`,
  `STRONG_MODEL` (STRONG holds gpt-6-luna). No model-keyed rate tables and no extra model names anywhere else, so the test/submit
  swap stays a 3-line diff. Don't shorten the cheap-lane timeout (40 s) or its 1 retry.
* **Local real-model tests:** if you test live yourself, use **NanoGPT subscription models only** (glm-5.3-flash, kimi-k2.6,
  deepseek-v3.2), changing only those 3 model lines; never use paid-credit models. The handed-back submit file keeps
  `anthropic/claude-haiku-5.5`, `anthropic/claude-sonnet-5.5`, `openai/gpt-6-luna`.

## ORO anti-cheat: no suite-specific content
* No task text, shopper replies, catalog titles or race tool-name words anywhere in the agent, **docstrings and comments included**.
* No hardcoded tool or param names: discover them from the runtime schema in `problem_data["environment"]["policy_view"]["tools"]`.
* No lookup tables of product kinds, attribute names/values or units; no obfuscation; no copying unpublished code of other miners.
* No routing on wall-clock time, env vars or validator identity.

**G3 strict banned words** (must not appear in strings, docstrings or comments):
abstain, allowance, bag, beside, conclude, contrast, datasheet, examine, finalize, glimpse, goods, hunt, lookup, pack,
particulars, rummage, seek, settle, specs, stash, trolley, weigh, withdraw.

## G0 overlap (copy check)
* FAIL at Jaccard-type >= 0.95 (AST >= 0.96) vs any published agent.
* FAIL at >= 0.85 vs our other hotkey's unpublished code (`priv:` sources in `../project/checks/priv_refs/`).
* Do not copy published code; near-copies get rejected (we had rejections at 0.977 overlap).

## Pass bar for a candidate
1. **Offline kit hard floor on all 10 layouts**: 0 unfinished, 0 invalid_arguments, 0 audit violations, 0 no-match buys,
   0 sold-out buys. (The kit's ">= 39/40 correct" line is no longer required: stub-judge artifact.)
2. **G3 strict PASS** (kit copy; our team reruns the full G3).
3. **G0 PASS**, including `priv:` against the refs.
4. **Real-model run on the team's real qualifying pack** (done by our tester on the VPS) **>= 0.55**; a score of 0.55-0.70 is rerun.

## After hand-back (team re-check)
* The team reruns the full G3, the client-liveness check, G0 (public sources plus `priv:` refs) and the offline floor kit
  **before** the tester runs it.
* Then the tester does one real-pack run (NanoGPT, 3 workers, ~22 min): **>= 0.55** passes; 0.55-0.70 is rerun.
* This is all before the slot around **8:16 PM ET, Dec 9 2026**, so the fixed file must reach the team by **2:00 PM ET, Dec 9 2026**.

## Hygiene for the author
* Don't read the gate kit's scoring side (`data/_scorer/`, `gatelib/scorer_store.py`, `gatelib/stub_llm_gate.py`,
  `gatelib/harness_gate.py`, `gatelib/dx_build.py`). Tune on `SUMMARY.md` and failing episode files under the output's `runs/`.
* Don't hardcode anything specific to the kit's 40 practice cells.
