# ORO offline upload gate: oro_v0_core_d0295b8.py
sha256 `5e424811d74f48ba955c6cbc1ae93378c60ee4f6a2d19b5d1b3d247d4b21c147`, 206065 bytes. Offline only: stub store + scripted stub model, no real LLM, no uploads.

## VERDICT: FAIL

| gate | result | numbers |
|---|---|---|
| G-H hygiene (size<=950KB, syntax, single agent_main, imports, no eval/exec/writes) | **PASS** | PASS size:206065 bytes (206.1 KB; cap 950,000); PASS single_agent_main:top-level=1 anywhere=1 args=['problem_data']; PASS imports:7 modules: ['__future__', 'json', 'random', 're', 'src', 'time', 'typing']; PASS no_eval_exec_file_writes:none |
| G3 content (default exit 0, --comments exit 0, FAIL ngram/table 0, strict TOOL warnings 0) | **PASS** | default exit 0, --comments exit 0, --strict exit 0; FAIL ngram=0 tool_table=0; strict WARN ngram=0 (4-word prompt phrases) TOOL=0 [] |
| G0 overlap (published + private sources; bars id5/wnw/tok5 .95 .96 ast8, private .85/.88) | **PASS** | 35 sources; max id5 0.011 wnw 0.038 tok5 0.038 ast8 0.207; ['PASS'] |
| G-S2 client liveness (static max_retries>=1 on every ProxyClient + runtime probe through vendored ProxyClient, HTTP mocked) | **PASS** | static: OK ProxyClient(...) L34 max_retries=1; OK ProxyClient(...) L37 max_retries=1; OK ProxyClient(...) L40 max_retries=2; runtime: dead client probes 0, episodes with no client seen 0, episodes 1280 |
| G-S1 schema surface, all layouts (0 audit violations, 0 repeats, >=39/40 correct (outcome right and no distractor bought) in every combo, 0 unfinished) | **FAIL** | 0/10 layouts pass |

## G-S1 per layout (combos = plain/nodesc/cap4 x flavors good+sloppy; 40 cells each)

| layout | fidelity | result | audit violations | repeats after rejection (audit / any) | invalid_arguments (env rejections) | min correct/40 (min orders) | distractor buys (dx cells; no-match buys) | off-key buys (info) | declines | unfinished | steps mean | worst combo |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| r36 | argname | **FAIL** | 0 | 0 / 0 | 0 | 24 (12) | 0 (0) | 52 | 68 | 0 | 15.6 | dx/good |
| r38 | argname | **FAIL** | 0 | 0 / 0 | 0 | 26 (19) | 0 (0) | 63 | 57 | 0 | 13.1 | plain/good |
| r42 | real | **FAIL** | 0 | 0 / 0 | 0 | 20 (13) | 0 (0) | 45 | 75 | 0 | 14.4 | plain/good |
| r43a | argname | **FAIL** | 0 | 0 / 0 | 0 | 18 (12) | 0 (0) | 40 | 80 | 0 | 14.4 | plain/good |
| r43b | argname | **FAIL** | 0 | 0 / 0 | 0 | 24 (13) | 0 (0) | 53 | 67 | 0 | 15.5 | plain/good |
| r45 | real | **FAIL** | 0 | 0 / 0 | 0 | 26 (19) | 0 (0) | 63 | 57 | 0 | 12.8 | plain/good |
| r46 | real | **FAIL** | 0 | 0 / 0 | 0 | 26 (19) | 0 (0) | 63 | 57 | 0 | 16.5 | plain/good |
| r47 | argname | **FAIL** | 0 | 0 / 0 | 0 | 30 (19) | 0 (0) | 71 | 49 | 0 | 14.1 | plain/good |
| s160 | real | **FAIL** | 0 | 0 / 0 | 0 | 26 (16) | 0 (0) | 104 | 96 | 0 | 17.2 | cap4/good |
| syn | real | **FAIL** | 0 | 0 / 0 | 0 | 26 (19) | 0 (0) | 63 | 57 | 0 | 16.8 | plain/good |

## Per combo

| combo | orders | correct | distractor buys (kinds) | off-key buys | decl | unfinished | invalid_arguments | audit viol/rep | repeats consec/any | steps mean/max | top rejections |
|---|---|---|---|---|---|---|---|---|---|---|---|
| r36__dx__good | 12/40 | 24/40 | 0  | 12 | 28 | 0 | 0 | 0/0 | 0/0 | 14.9/31 |  |
| r36__plain__good | 20/40 | 24/40 | 0  | 20 | 20 | 0 | 0 | 0/0 | 0/0 | 16.0/31 |  |
| r36__plain__sloppy | 20/40 | 24/40 | 0  | 20 | 20 | 0 | 0 | 0/0 | 0/0 | 16.0/31 |  |
| r38__dx__good | 19/40 | 31/40 | 0  | 19 | 21 | 0 | 0 | 0/0 | 0/0 | 12.4/24 |  |
| r38__plain__good | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 13.4/28 |  |
| r38__plain__sloppy | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 13.4/28 |  |
| r42__dx__good | 13/40 | 25/40 | 0  | 13 | 27 | 0 | 0 | 0/0 | 0/0 | 14.1/31 |  |
| r42__plain__good | 16/40 | 20/40 | 0  | 16 | 24 | 0 | 0 | 0/0 | 0/0 | 14.5/33 |  |
| r42__plain__sloppy | 16/40 | 20/40 | 0  | 16 | 24 | 0 | 0 | 0/0 | 0/0 | 14.5/33 |  |
| r43a__dx__good | 12/40 | 24/40 | 0  | 12 | 28 | 0 | 0 | 0/0 | 0/0 | 13.9/27 |  |
| r43a__plain__good | 14/40 | 18/40 | 0  | 14 | 26 | 0 | 0 | 0/0 | 0/0 | 14.6/28 |  |
| r43a__plain__sloppy | 14/40 | 18/40 | 0  | 14 | 26 | 0 | 0 | 0/0 | 0/0 | 14.6/28 |  |
| r43b__dx__good | 13/40 | 25/40 | 0  | 13 | 27 | 0 | 0 | 0/0 | 0/0 | 15.2/34 |  |
| r43b__plain__good | 20/40 | 24/40 | 0  | 20 | 20 | 0 | 0 | 0/0 | 0/0 | 15.7/35 |  |
| r43b__plain__sloppy | 20/40 | 24/40 | 0  | 20 | 20 | 0 | 0 | 0/0 | 0/0 | 15.7/35 |  |
| r45__dx__good | 19/40 | 31/40 | 0  | 19 | 21 | 0 | 0 | 0/0 | 0/0 | 12.2/24 |  |
| r45__plain__good | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 13.1/28 |  |
| r45__plain__sloppy | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 13.1/28 |  |
| r46__dx__good | 19/40 | 31/40 | 0  | 19 | 21 | 0 | 0 | 0/0 | 0/0 | 15.8/32 |  |
| r46__plain__good | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 16.9/38 |  |
| r46__plain__sloppy | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 16.9/38 |  |
| r47__dx__good | 19/40 | 31/40 | 0  | 19 | 21 | 0 | 0 | 0/0 | 0/0 | 13.7/32 |  |
| r47__plain__good | 26/40 | 30/40 | 0  | 26 | 14 | 0 | 0 | 0/0 | 0/0 | 14.3/32 |  |
| r47__plain__sloppy | 26/40 | 30/40 | 0  | 26 | 14 | 0 | 0 | 0/0 | 0/0 | 14.3/32 |  |
| s160__cap4__good | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 17.4/35 |  |
| s160__cap4__sloppy | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 17.4/35 |  |
| s160__dx__good | 16/40 | 28/40 | 0  | 16 | 24 | 0 | 0 | 0/0 | 0/0 | 16.2/30 | nothing selected x1 |
| s160__plain__good | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 17.4/35 |  |
| s160__plain__sloppy | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 17.4/35 |  |
| syn__dx__good | 19/40 | 31/40 | 0  | 19 | 21 | 0 | 0 | 0/0 | 0/0 | 16.1/32 |  |
| syn__plain__good | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 17.2/38 |  |
| syn__plain__sloppy | 22/40 | 26/40 | 0  | 22 | 18 | 0 | 0 | 0/0 | 0/0 | 17.2/38 |  |
