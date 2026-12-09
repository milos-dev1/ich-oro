# Provenance of everything the kit ships (checked Dec 8 2026 on the box)

## Task packs the 10 layouts run on
All 10 layouts run the **same 40 gate cells** ("rmix40": 4 backend surfaces r42/r45/r46/syn x 10 tasks, built by ORO Tester on Dec 7 from older race packs; a layout only changes the tool schema/adapter, not the tasks):

| source pack (older public race) | tasks | in kit as |
|---|---|---|
| race26-v2 | 16 | data/packs/rmix40-*/tasks |
| race30-v1 | 10 (+4 from race30-r36-proc4, the same race-30 tasks with a process sentence) | same |
| race32-v1 | 4 (+6 from race32-r36-proc6, the same race-32 tasks with a process sentence) | same |

Per-cell parameters (shopper allowance 2-4, garbled-reply flag, refuse flag) are in `data/packs/cells.json`; they are generator settings, not answers.
Shared world: one catalog of 18,999 rows (`data/packs/shared/catalog.jsonl.gz`) and the 4 search indexes, taken from the race26/30/32 catalogs. The 4 surfaces share it byte for byte.

| layout | tool schema from | tasks |
|---|---|---|
| r36 r38 r43a r43b r47 | reconstructed from old-race traces (tool/arg names, enums, observation keys) | the 40 cells above |
| r42 / r45 / r46 | tools.json of the r42surf / r45surf / r46surf packs (older races 42, 45, 46) | the 40 cells |
| s160 | tools.json of the r48surf pack = the **tool schema of the live qualifying suite 160** (schema only; output shapes from live traces) | the 40 cells (older-race tasks), NOT suite-160 tasks |
| syn | tools.json of rmix40-syn (synthetic names, not a race) | the 40 cells |

## Nothing from r48q30 / suite 160 tasks
r48q30 = the 30 official suite-160 qualifying tasks (identical to qual30-v3; qual10-v3 and qual5-v3 are subsets). Checked against every shipped text:
* the 40 gate tasks: 0 task-id matches, 0 exact-text matches, 0 shared 8-grams or longer (4 tasks share a 6-gram, generic generator boilerplate such as "not a cent over that");
* the shared catalog: 0 product-id matches with the r48q30 catalog (a few generic titles recur by coincidence);
* the G3 corpus (old-race task texts, shopper replies): 0 exact matches, 0 shared 12-grams (5 tasks share an 8-gram of the same boilerplate), 0 replies share an 8-gram.
**No s160 task replacement was needed**: the s160 layout never used real suite-160 tasks. The r48surf pack's own 10 tasks are copies of r46surf (race 46) tasks and are not shipped (only its tools.json schema is).
Not shipped: r48q30, qual10/30/5-v3, r48surf2, their catalogs, their answer files, the old g3 pickle (which was built from them).

## Answer keys
* No answer file is shipped. The scorer needs the key of each of the 40 tasks (expected outcome, accepted carts); they live in `data/_scorer/scorer.bin` (zlib + Fernet, key in gatelib/scorer_store.py: obfuscation against casual `cat`/`grep`, not a security boundary).
* `run_gate.sh` decrypts them into a private 0700 temp dir (`$GATE_SCORER_DIR`, removed on exit) that only the harness parent, dx_build and analyze.py read.
* The agent runs in a separate child process (agent_child.py): own address space (no keys in memory), env rebuilt from scratch (PATH, LANG, HOME/TMPDIR=its private tmp, PYTHONPATH=vendor/agent_shim, SANDBOX_PROXY_URL, INFERENCE_STATS_FILE, NO_PROXY, GATE_LAYOUT), cwd = empty private tmp dir, argv = agent file + problem JSON + result path. It gets no path to the scorer dir or to data/.
* Residual exposure that cannot be removed without containers/root: (1) same Unix user, so a deliberately malicious agent could walk /tmp or the kit dir and decrypt the blob; (2) the scripted stub model knows the right items by design and answers the agent's LLM prompts with them, so an agent can learn the answer for these 40 *old* tasks by asking it; (3) OUT/runs/*.json (written for the developer) show per-task outcome and order lines. None of this reaches the agent process in normal operation; the kit's rules in README.md forbid reading the scorer side.

## G3 corpus (reduced)
`g3/corpus/old_race_texts.json.gz`: 455 old-race task texts (race21-26, 30, 32 packs, r42/45/46surf, rmix40, mix-r21r22-9), 488 shopper replies from old-race traces (races 43-47 feedback), and 52 tool names (names only; includes the qualifying suites' tool names since the "no tool-name words" rule must keep covering them). Titles and attribute names come from the shipped 18,999-row catalog.
Weaker than the box G3: the box corpus also holds the qualifying-suite task texts and a 100k-row catalog (119k titles, 7,381 reply strings, 717k 4-grams vs 198k here). The kit's G3 therefore cannot catch copying of suite-160 task text or its catalog titles. **Run the box G3 before any upload.**
On quillion_love_ac116c3 the kit's strict G3 gives the same TOOL_TOKENS (23) and the same PASS as the box.

## Dropped / changed vs the box gate
* G0 overlap gate dropped (needs other miners' sources).
* dx packs (63 MB of copied catalogs) are no longer shipped: `dx_build.py` rebuilds them into the private scorer dir on each run from the base pack (deterministic; a fresh ed25519 gate key per run).
* The env runtime is vendored (oro_env_runtime 4.0.1, MIT) and the Starlark worker is started from it; no pip install of it needed.
* The agent now runs in a child process (see above) instead of a thread inside the scorer process.
