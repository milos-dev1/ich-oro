# Prompt for Cursor: fix the ORO v0-core shopping agent

Paste everything below this line into Cursor.

---

You are working on **v0-core**, our shopping agent for **Bittensor subnet 15 (ORO)**. ORO runs an agent in a simulated store for one
shopper request per task. The agent reads the world's tools from `problem_data["environment"]["policy_view"]["tools"]` (OpenAI
function format, different per world), makes one tool call per step to `/environment/call`, may ask the shopper questions where the
world has a message tool, and must finish with one order or a decline. A task scores 1 only if the finish is fully correct: every
stated and hidden requirement met, the cheapest/best choice when the request asks for it, and any stated procedure followed.
Otherwise 0. Things can change mid-task (prices, budget).

## Project layout
* `project/myagents/oro_v0_core.py`: **the agent to fix** (commit d0295b8, sha256 `5e424811d74f48ba955c6cbc1ae93378c60ee4f6a2d19b5d1b3d247d4b21c147`, 206,065 bytes).
* `project/tests/test_oro_v0_core.py`: pytest suite (24 tests at baseline).
* `project/src/agent/proxy_client.py`: the ORO `ProxyClient` the agent imports (the only non-stdlib import allowed).
* `project/tools/gate_kit/`: offline gate kit (stub store + scripted stub model, no network, no keys). Read its `README.md` and `PROVENANCE.md`.
* `project/checks/`: G0 overlap gate + private-lineage refs (`priv_refs/`, comparison only, never copy from).
* `docs/RULES.md`: submit rules, anti-cheat rules, pass bar. `docs/LATEST_RESULTS.md`: latest test results (aggregated).
* `project/docs/official_oro/`: official ORO README, miner guide and Code Requirements page.

## Goal
Raise the real-task score of v0-core from **0.27 to >= 0.55**, without breaking the hard floor (0 unfinished, 0 invalid_arguments,
0 audit violations, 0 no-match buys, 0 sold-out buys).

## What the latest real-task test showed (30 tasks, score 0.27)
* Orders 15: 6 right, 9 wrong (5 wrong item, 2 not the cheapest acceptable listing, 1 missed a hidden need, 1 should have declined).
* Declines 15: 2 right, 13 wrong. In **7** wrong declines acceptable listings had already been shown (up to 10); **6** were search
  misses: 2 were long queries with 0 hits, 4 never surfaced an acceptable listing.
* Query drift: in one wrong buy, later searches drifted to off-topic terms that returned hundreds of hits. Retries must stay
  anchored on the item noun.
* **0 messages ever sent to the shopper.**
* 0 unfinished, 0 invalid args.
* AI-call timeouts: 4 of 544 AI calls overall timed out. All 4 were glm judge calls on the cheap lane, and 2 of those episodes
  still passed. Don't shorten the cheap-lane timeout (40 s) or its 1 retry.
* Price/budget refusal at finish: never fired on the real tasks (every submit was accepted).
* Offline kit: 26 sessions stopped after a finish the store refused (price or budget changed mid-checkout) instead of retrying.

Where to look in the code (line numbers are for the baseline file): `_final_judge` / `_final_pass` (~L3640-3706: the final judge's
"missing"/"holds" answer can veto a candidate), `_ready_to_decline` / `_may_decline` (~L4273-4325), `_absorb_close_note`
(~L5079: handles a refused close only when it recognises a new cap or price shift), `_ensure_terminal` (~L2955), `_should_ask` /
`_question` (~L3898-3946: asks only when the request is vague, so in practice never), `build_queries` / `query_options` /
`_advance_phrasing` (~L1727, 1987, 4659), `_affordable` (~L4180).

## Required fixes (write pytest tests for each in `project/tests/test_oro_v0_core.py`)
1. **Refused finish.** If a finish/purchase call comes back refused / not ok (price or budget changed mid-checkout), read the
   reason from the observation, update the constraints (new cap, new price), re-check the cart against them, fix the cart
   (swap to a cheaper acceptable item or remove an item if needed) and retry the finish. Never just stop; never end unfinished.
   Also: never submit an empty cart.
   *Test note:* this fix can't be proven on the real pack (the refusal never fired in test 343). The offline kit is its only test,
   so add pytest coverage and check the offline kit for it.
2. **Relax the decline rule.** Only requirements the shopper **explicitly stated** are hard. Soft or inferred attributes are
   preferences that rank candidates, never vetoes. If any shown listing meets the explicit hard requirements, buy the best one
   (the cheapest acceptable one when price matters) instead of declining. A shopper reply like "any is fine" relaxes soft prefs.
3. **Search recovery before declining.** When a search returns 0 or poor hits: retry with a shorter query (core item noun + at most
   one attribute), then the noun alone, then one synonym given by the model. Page past page 1. Use the search tool's sort/filter
   params when its schema has them. Keep every retry **anchored on the item noun**: never let later searches drift to off-topic
   terms (see "query drift" above).
4. **Ask before declining, or when torn.** Before declining, or when unsure between candidates, or when the request hints at an
   unstated need, send the shopper **one short natural question** built from real listing values (max 1-2 questions per episode,
   within the request's message budget), and act on the reply. Never send internal identifiers (variable names, snake_case tokens)
   to the shopper.
   **Message budget:** respect the per-task shopper-message cap from the request or schema. Earlier builds lost recoveries to a
   3-message cap, so reserve one message for the decline/ask case (don't spend the whole cap early).
   Open a few listings before asking, so the question uses real property values; ask about one property per message, no repeats.
5. **Wrong-buy guard.** Before adding to the cart, check: price cap / budget including the cart total and quantity, requested
   quantity, availability / sold-out, and each explicitly stated requirement against the listing's fields. Prefer the cheapest
   acceptable listing when price matters.
   **Cheapest across everything seen:** compare all acceptable listings from every query and every page before buying, and right
   before finishing re-check the cart for a cheaper acceptable swap (2 wrong orders weren't the cheapest).
6. **Time budget.** Fixes 3 and 4 add search and question calls, so keep a hard per-episode wall clock with margin. When time runs
   low, skip further recovery and asking and finish with the best acceptable listing. Never time out: past builds lost tasks to
   model timeouts against a 280 s deadline. Don't shorten the cheap-lane timeout (40 s) or its 1 retry.

## Ideas from top agents (behaviour only, never copy code)
Taken from the behaviour of a top agent (VENUS v10, the race-47 winner). Use the ideas only: never copy code or prompts from other
agents; G0 rejects near-copies.
* (a) A first brief call returns structured: musts, quantity, budget and its scope, in-stock-only, the pick rule
  (cheapest/most/least) and any stated process steps.
* (b) Open a few listings before asking, so the question uses real property values; one property per message, no repeats.
* (c) An endgame pass before buying that re-reads unread listing notes and seller notes, and checks for sold-out twins and
  price-cap misreads.
* (d) Learn the result shape (rows, price, stock and next-page keys) from the first result instead of guessing.

## Keep (do not regress)
* 0 unfinished and 0 invalid_arguments on every layout; schema-guarded tool calls.
* Schema-driven tool use: discover tool and param names from the runtime schema; never hardcode tool/param names.
* No hardcoding of tasks, products, answers; no suite-specific content anywhere (docstrings and comments included).
* No public or other-miner code; don't copy from `priv_refs/`.
* LLM calls only via `ProxyClient`; every client `max_retries >= 1`; split about 70-75% cheap / 20-25% Sonnet / ~5% strongest.
* **Model lines:** keep exactly 3 distinct one-line string model constants near the top (~L21-23):
  `CHEAP_MODEL = "anthropic/claude-haiku-5.5"`, `SONNET_MODEL = "anthropic/claude-sonnet-5.5"`,
  `STRONG_MODEL = "openai/gpt-6-luna"` (STRONG holds luna). No model-keyed rate tables and no extra model names anywhere else,
  so the test/submit model swap stays a 3-line diff. Don't shorten the cheap-lane timeout (40 s) or its 1 retry.
* Single file, single top-level `agent_main(problem_data)`, <= 950 KB, stdlib + `src` imports only, no eval/exec/file writes.
* G3 strict banned words must not appear in strings/docstrings/comments: abstain, allowance, bag, beside, conclude, contrast,
  datasheet, examine, finalize, glimpse, goods, hunt, lookup, pack, particulars, rummage, seek, settle, specs, stash, trolley,
  weigh, withdraw.

## Self-test (from `project/`)
```
python3 -m venv .venv && . .venv/bin/activate
pip install pytest requests cryptography starlark-pyo3
python -m pytest -q tests/test_oro_v0_core.py
cd tools/gate_kit && GATE_WORKERS=3 bash ./run_gate.sh ../../myagents/oro_v0_core.py out/ ; cd ../..
python3 tools/gate_kit/g3/suite_content_gate.py --strict --comments myagents/oro_v0_core.py
python3 checks/overlap_gate.py myagents/oro_v0_core.py priv:checks/priv_refs/oro_base_v0_8ccdba4.py priv:checks/priv_refs/quillion_love_8ac1950.py
```
* Gate kit: read `out/SUMMARY.md`. The kit's overall "VERDICT" still uses the old ">= 39/40 correct" line, which we no longer
  require (stub-judge artifact). Judge it by the hard floor: 0 unfinished, 0 invalid_arguments, 0 audit violations,
  0 no-match/distractor buys, 0 sold-out buys, on all 10 layouts. Watch "orders" and "declines" per layout as a sign of over-declining.
  For quick iteration use `GATE_LAYOUTS=r42,s160`; the final check needs all 10 layouts.
* Optional live test with real models: use **NanoGPT subscription models only** (glm-5.3-flash, kimi-k2.6, deepseek-v3.2), by
  changing only the 3 model lines; never use paid-credit models. The file you hand back must have the submit models
  (haiku-5.5, sonnet-5.5, gpt-6-luna) in those 3 lines.
* Do not open the kit's scoring side (`data/_scorer/`, `gatelib/scorer_store.py`, `gatelib/stub_llm_gate.py`,
  `gatelib/harness_gate.py`, `gatelib/dx_build.py`).

## Hand back
* The fixed agent as a distinct file, `oro_v0_core_<shortsha>.py` (copy of `project/myagents/oro_v0_core.py`), plus its commit if you committed it
* Its sha256 (`sha256sum ...`) and size in bytes
* pytest result (passed/failed count)
* The gate-kit per-layout table from `out/SUMMARY.md` (all 10 layouts) plus the G3 strict and G0 results
* A short list of what changed, per fix 1-6

Our tester then runs it once on the real pack (NanoGPT, 3 workers, ~22 min).

Deadline: the fixed file must reach our tester by **2:00 PM ET, Dec 9 2026**.
