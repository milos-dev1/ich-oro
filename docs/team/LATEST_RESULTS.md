# Latest results for v0-core (d0295b8, file sha256 5e424811…c147)

Aggregated numbers only. No task texts, shopper replies, catalog titles or answers are included here.

## 1. Real qualifying pack (team tester, NanoGPT models, 30 tasks, test 343), Dec 8 2026

| item | value |
|---|---|
| **Score** | **0.27** (target >= 0.55) |
| Orders placed | 15: 6 right, 9 wrong |
| Wrong orders, breakdown | 5 wrong item; 2 not the cheapest acceptable listing; 1 missed a hidden need; 1 should have declined |
| Declines | 15: 2 right, 13 wrong; all declines gave the reason "nothing in stock fit" |
| Wrong declines where acceptable listings had already been shown | 7 (up to 10 acceptable listings shown) |
| Wrong declines that were search misses | 6 search misses: 2 were long queries with 0 hits, 4 never surfaced an acceptable listing |
| Query drift | in 1 wrong buy, later searches drifted to off-topic terms with hundreds of hits (retries must stay anchored on the item noun) |
| Unfinished | 0 |
| invalid_arguments | 0 |
| AI-call timeouts | 4 of 544 AI calls overall timed out; all 4 were glm judge calls on the cheap lane, and 2 of those episodes still passed. Don't shorten the cheap-lane timeout (40 s) or its 1 retry |
| Messages sent to the shopper | **0** (the agent never asked a question) |
| Price/budget refusal at finish | never fired on the real tasks (every submit was accepted), so fix 1 (refused finish) can't be proven on the real pack; the offline kit is its only test |

Reading: the agent loses in both directions. It declines tasks where an acceptable listing was already in front of it
(7 of 13 wrong declines), it fails to find the right listing (6 search misses: 2 were long queries with 0 hits, 4 never surfaced
an acceptable listing), and when it buys it sometimes picks a wrong or not-cheapest listing or misses a hidden need
(9 wrong orders). It never uses the shopper-message tool.

## 2. Offline gate kit (stub model, 10 tool layouts x 40 cells x combos = 1280 episodes)

Full report: `box_gate_SUMMARY_d0295b8.md` (same file sha256).

| floor check | result |
|---|---|
| unfinished | 0 |
| invalid_arguments | 0 |
| audit violations / repeats after rejection | 0 / 0 |
| no-match (distractor) buys | 0 |
| sold-out buys | 0 |
| **hard floor** | **PASS** |

Weak spot: over-declining. Orders per 40 cells range from 12 to 26; min correct per layout is 18-30/40. The report's overall
"VERDICT: FAIL" comes from the old ">= 39/40 correct in every combo" line, which our team no longer requires because the stub
judge always answers "holds" and that line mostly measures the stub model. The kit still prints that old verdict; judge the kit
run by the hard-floor columns above.

Known offline bug: in the offline kit, 26 sessions reached a finish that the store refused (price or budget changed
mid-checkout). The final report counts them as declines, but the agent stopped instead of adjusting and retrying, which is
fix 1 in `../PROMPT.md`.

## 3. Static checks on d0295b8

* G-H hygiene: PASS (206,065 bytes, one top-level `agent_main(problem_data)`, stdlib + `src` imports only, no eval/exec/file writes)
* G3 strict (full and kit): PASS, 0 hits
* G0: PASS (35 sources; max id5 0.011, wnw 0.038, tok5 0.038, ast8 0.207). Against priv refs: see `../project/checks/README.md`.
* Client liveness: PASS (3 ProxyClient instances, max_retries 1/1/2; runtime dead-client probes 0)

## 4. Lessons from the earlier "love" agent line (its real-task test, 27 losses)

* 14 of 27 losses: the agent declined even though the right listing had been shown or opened. Lesson: be hard only on
  requirements the shopper explicitly stated; treat soft or inferred attributes as preferences that rank candidates, never as vetoes.
  A shopper reply like "any will do" means relax.
* 13 of 27 losses: the right listing never surfaced (best hit rank 18-354). Lesson: use 2-3 query phrasings (item noun + one
  attribute, noun alone, a synonym the model gives), page past page 1, and use the search tool's sort/filter params when its schema has them.
* Bugs to avoid: submitting an empty cart, and sending internal identifiers (e.g. variable names) as text to the shopper.
