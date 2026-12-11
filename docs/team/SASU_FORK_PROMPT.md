# Fork sasu_v8 v1 into our own ORO agent (one continuous run, no pauses)

Base: `sasu_v8_v1_06b18422.py` (public, race-49 winner, 12,675 lines). Output: a single file `oro_sasu_fork.py`.
Keep the 3 submit model lines exactly (haiku-5.5 / sonnet-5.5 / gpt-6-luna). Follow RULES.md strictly.
Model budget for this build: most work on cheap/auto models, hard logic on Sonnet, Opus only if stuck.

## Why
Unmodified, it scores 0.60 locally (18/30). Losses: 7 wrong buys although an acceptable listing was shown
(mostly "not the best option" / a stated need not verified), 3 buys when no acceptable listing was shown
(one should have been a decline), 2 declines with an acceptable listing shown. Its heavy lane also failed
often on network timeouts with no fallback.

## ORO originality rule (critical)
ORO rejects light forks (renames, config/caps, reordering, dead code) with an 18 h lockout.
Add >= 300 lines of REAL, REACHABLE new logic (called on normal episodes), and keep identifier-token
Jaccard overlap vs the base <= 0.96. Restructure where you touch code; do not just rename.

## Fixes (general logic only; no task, product, brand, unit or tool-name tables)
1. Final-pick pass before checkout: gather every listing seen in the episode, drop ones that contradict a
   stated need, are sold out, or exceed the budget; for each remaining one, verify each stated need from its
   detail fields (open the detail if a need is unverified). Then apply the request's pick rule
   (cheapest / best rated / closest match; default cheapest that meets all needs). Silence about a need is
   not a contradiction; it needs verifying, not rejecting.
2. No-match guard: if after search no listing meets every stated need, do not buy the "closest" one;
   run one broadened search (product phrase only), then one shopper question if messages remain, then decline.
3. Before any decline: if an acceptable listing exists in the seen set, buy it instead; ask at most one
   question about a property the request leaves open (never brand or seller), keeping one message in reserve.
4. Lane resilience: on a model call that errors or times out, retry once with short backoff, then fall to the
   next lane (heavy -> strong spare -> light). Never leave a decision un-made because a lane failed.
5. Budget guard: per-episode call cap 40 total (most on the light model), and a running cost estimate that
   stops extra searches/judging well before ORO's $5-per-agent inference cap.
6. Time safety: never finish with an unfinished episode or an empty cart when a valid buy exists.

## Self-check before handing back
- pytest for each fix (synthetic fixtures only, invented products), plus a test that each new path is reached.
- No prohibited imports, eval/exec/__import__, file writes, env/time/validator branching; every client max_retries >= 1.
- Report: commit, sha256, size, lines added/removed vs base, overlap number, mean/max calls per episode.
Open a PR in milos-dev1/ich-oro with the file at myagents/oro_sasu_fork_<shortsha>.py.
