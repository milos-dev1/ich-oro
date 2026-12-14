# Fork Love You v4 into a clean ORO agent for oro2 (agent name: H) (one continuous run, no pauses)

Base: `bases/Love_You_v4_06b16dd3.py` (public, #5 race 51, 11,223 lines).
Output: a single self-contained file at `myagents/oro_h.py` (and a copy at `myagents/oro_h_<shortsha>.py` once final).
Keep the 3 submit model lines exactly (`anthropic/claude-haiku-5.5`, `anthropic/claude-sonnet-5.5`, `openai/gpt-6-luna`).
Follow `docs/team/` rules strictly. Do not pause for approval.
Model budget for this Cursor run: ~70-75% cheap/auto models, ~20-25% Sonnet for hard logic, Opus <=5% only if stuck.

## ORO originality rule (critical — do NOT repeat dead-code padding)
ORO rejects light forks and padded forks with an 18-hour lockout.
- **FORBIDDEN:** dead `if 0: pass` blocks, unreachable helpers, comment padding, or mechanical bulk renaming.
- Add >= 350 lines of **real, reachable new logic** that runs on normal episodes, and restructure the functions you modify.
- Pass `checks/overlap_gate.py` with **all** metrics (`id5`, `wnw`, `tok5`, `ast8`) **<= 0.90** against `bases/Love_You_v4_06b16dd3.py` (strictly below ORO's 0.95/0.96 fail line), and PASS against `priv:checks/priv_refs/oro_base_v0_8ccdba4.py` and `priv:checks/priv_refs/quillion_love_8ac1950.py`.

## Cleanups & improvements (general logic only; NO task, product, brand, unit, synonym, or tool-name tables)
1. **Final-pick verification pass before checkout:** gather every listing seen in the episode; drop contradicted, sold-out, or over-budget listings; verify each stated requirement from detail fields (opening the detail page if a requirement is unverified); then apply the shopper's pick rule (cheapest / best rated / closest match; default cheapest meeting all needs). Treat silence on an attribute as unverified, not a contradiction.
2. **No-match & decline guard:** if no seen listing meets all stated needs, do not blindly buy the "closest" item—run one broadened search (core product phrase only), ask at most one targeted question about an open attribute (never brand or seller, keeping one message in reserve), and only then decline. Before declining, double-check whether any already-seen listing is actually acceptable and buy it if so.
3. **Lane fallback resilience:** on any LLM error or timeout, retry once with short backoff, then fall back cleanly (`HEAVY -> SPARE -> LIGHT`). Ensure every `ProxyClient` keeps `max_retries >= 1`. Never drop a decision because one lane timed out.
4. **Call & cost governor:** enforce a per-episode call cap (40 calls max, majority on `LIGHT`) and a running cost estimate that curtails extra searches/judging well before ORO's $5 per-agent inference cap.
5. **Time safety & tool-schema discipline:** never finish with an unfinished episode or an empty cart when a valid buy exists; derive tool argument names dynamically from the live tool schemas (zero hardcoded tool-name lists or empty required IDs).
6. **Clean existing G3 strict hits from the base:** reword any plain string/comment phrases or tool-name tokens flagged by `suite_content_gate.py --strict --comments` so G3 passes with **0 hits**.

## Hard constraints
- No prohibited imports: `os` (except `getenv`/`environ`/`os.path`), `subprocess`, `socket`, `http`, `urllib`, `requests`, `ctypes`, `pickle`, `shutil`, `base64`, `binascii`, `codecs`, `zlib`.
- No `eval`, `exec`, `__import__`, file writes, or time/env/validator branching.
- No banned modules (`SearchDesk`, `w30_*`, `vale_*`, `p9_*`, `bb2_*`, `AnyWord`, `KITE`, `_cwa_*`).
- Never hardcode suite-specific content, tool names, or grader logic.

## Required local verification before opening the PR (run all 4 and fix any failure)
1. **Floor test (all 10 layouts + hygiene + G3):**
   ```bash
   bash tools/gate_kit/run_gate.sh myagents/oro_h.py /tmp/gate_out_lodestar
   ```
   Must exit 0 (0 invalid_arguments, all floor checks PASS, hygiene PASS, G3 PASS).
2. **G0 overlap gate:**
   ```bash
   python3 checks/overlap_gate.py myagents/oro_h.py bases/Love_You_v4_06b16dd3.py priv:checks/priv_refs/oro_base_v0_8ccdba4.py priv:checks/priv_refs/quillion_love_8ac1950.py
   ```
   Must PASS with all base metrics <= 0.90 and zero dead `if 0:` blocks.
3. **Portable G3 strict with comments:**
   ```bash
   python3 tools/gate_kit/g3/suite_content_gate.py --strict --comments myagents/oro_h.py
   ```
   Must report 0 hits.
4. **Unit & reachability tests:**
   Add `tests/test_oro_h.py` covering each new path on synthetic invented products and proving every new helper is reachable; run `pytest -q tests/test_oro_h.py`.

## Deliverable
Copy the verified file to `myagents/oro_h_<shortsha>.py` (first 8 chars of sha256), open a PR in `milos-dev1/ich-oro`, and report in the PR description: commit, full sha256, file size, lines added/removed vs base, `overlap_gate.py` metrics, `run_gate.sh` verdict, and `pytest` result.

## Cross-hotkey lineage
The default hotkey (XING v2 base) and oro2 (Love You v4 base) must stay separate lineages: never copy code between `myagents/oro_alexander*.py` and `myagents/oro_h*.py`; if the other file exists, also run `overlap_gate.py` against it with `priv:` and require PASS (< 0.85).

## Race-derived fixes (general logic only)

1. **Treat an unclear reply as a request to re-ask, not as "no preference".** When the shopper's reply to a question says they did not follow it, or asks for it again, shorter, or in simpler words, mark that subject as still open. If a message is left, send one short follow-up about the same subject that names a single property in everyday words and avoids catalog-style property names. Never move on to a different subject while the current one is open and a message is left. Today most unclear replies are followed by a question about another subject or by no further question.

2. **Finish split requests, and keep asking one property at a time afterwards.** When the shopper asks for questions singly, the next message must ask only the first property of that same subject. Once the shopper has asked for this, every later message in the episode asks about one property only.

3. **Budget messages so a re-ask is possible.** Plan the opening questions as one property per message wherever the message budget is small, and hold back at least one message for re-asking or for a step due before checkout. Do not use the last message on a new subject while an earlier subject is still open.

4. **Do not decline because questions went unanswered.** An unanswered or unclear reply means the preference is unknown, not that nothing fits. Before ending without a purchase, re-ask any open subject if a message is left. If none is left, order the best candidate that meets every requirement that is known, preferring one already placed in the cart. End without a purchase only when the search shows that no listing meets the known requirements, or when the request requires it.

5. **React to what the shopper says back at the ending.** When an attempt to order or to end without a purchase gets a reply instead of finishing, read that reply as a change. If it relaxes a requirement, states a new spending limit, or says the chosen listing changed or is unavailable, update the requirements and the cart and continue: search again, swap the affected line, and try again. Do not repeat the same ending.

6. **Check request-stated steps again after the cart last changes.** Keep a checklist of the steps the request requires besides choosing the items, including any step a later reply adds. Before ordering, or before ending without a purchase, confirm from the record that each due step was done after the cart last changed, and do any missing step if messages and steps allow. A step that needs a shopper reply is not done until that reply arrives.


Note for the H build: the base only re-asks after an unclear reply when the message limit is >= 4; races allow at most 3, so fix 1 must work within 3 messages.
