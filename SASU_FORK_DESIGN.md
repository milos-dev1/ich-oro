# SASU fork design map (`cursor/sasu-fork-e535`)

Base file: `checks/priv_refs/sasu_v8_v1_06b18422.py` (12,675 lines; byte-identical to working `myagents/oro_sasu_fork.py` today).  
Target artifact: `myagents/oro_sasu_fork_<shortsha>.py` (rename on hand-back; keep developing in `oro_sasu_fork.py` until then).  
Primary class: `Loom` (MRO: `Runtime` → `Request` → `Catalog` → `Search` → `Interview` → `Chains` → `Follow` → `Cart` → `Ending` → `Loom`).

## Episode call graph (high level)

```
agent_main (L12652)
  └─ Loom(problem).run() (L12532)
       ├─ read_request() (L2117)          # brief/models via ask('brief'…)
       ├─ first_moves() (L6445)           # optional opening search/opens
       ├─ work(loop_calls, spend_hard) (L12569)
       │    └─ turns() (L12590)
       │         ├─ ready_to_ask → interview() (L7071/L7117)
       │         └─ think('loop') → run_calls → call_reply (L1783/L12132/L12155)
       │              ├─ is_buy → buy_holds() (L12251/L12291)
       │              ├─ is_refuse → refuse_holds() → decline_hold/audit/complete_cart (L12255/L12372)
       │              └─ search/open → Catalog.absorb, judge_store, fill_facts…
       └─ end_episode() (L12560)
            └─ finish(again) → decline_now / forced buy (L11732/L11783)
```

Catalog memory for “seen listings”: `CatalogRows.absorb` (L2549) fills `rows`, `full`, `seen_order` (L2487–L2491). Opening/detail state: `opened`, `facts_seen`, `offer_seen`.

Model I/O today: `Runtime.think` (L1783), `Runtime.ask` → `ask_models` (L1854/L1860), registered lanes `CALLS` (L1446–L1475). Env steps: `Runtime.act` → `_EnvLane.call` (L1876).

---

## Cross-cutting: model constants (RULES L19–21)

**Today:** L10–12 `LIGHT` / `HEAVY` / `SPARE` (haiku-5.5 / sonnet-5.5 / gpt-6-luna).  
**Required:** three one-line constants at ~L21–23: `CHEAP_MODEL`, `SONNET_MODEL`, `STRONG_MODEL`.

**Rename plan (no behavior change):**

1. Replace L10–12 with the three `*_MODEL` names (same string values).
2. Mechanical replace `LIGHT`→`CHEAP_MODEL`, `HEAVY`→`SONNET_MODEL`, `SPARE`→`STRONG_MODEL` across ~49 sites, especially:
   - `CALLS` `_register(...)` tuples (L1450–L1475)
   - `Runtime.judges` / `heavy_guess` / `note_usage` (L1769–L1837)
   - `Ending.audit_call` judge list (L11615–L11616)
3. Do **not** add fourth model strings or rate tables.
4. Keep `_llm` ProxyClient at L64 (`timeout=50`, `max_retries=1`) unchanged per RULES.

Lane semantics after rename (for Fix 4): **SONNET_MODEL (heavy) → STRONG_MODEL (spare) → CHEAP_MODEL (light)** for decision calls; loop stays cheap-first but must fall through on failure.

---

## G3 banned-word scrub (strings / docstrings / comments only)

Identifiers like `hunt_open` may stay; **string literals** must be cleaned before submit.

| Area | Lines (approx) | Issue | Scrub approach |
|------|----------------|-------|----------------|
| `GUIDE`, `BRIEF`, `CHECK`, `READING`, `MEASURES` | L67–L93 | `bag` in examples | Rephrase examples (“item’s shape field”) |
| `REHEAR` | L113 | `weigh` | Rewrite sentence without banned token |
| `WEIGH` prompt + `ask('weigh')` | L114, L1458, L2329 | identifier `weigh` in kind string | Rename kind to `firmness` / `need_firm` and constant to `FIRMNESS` |
| `CATCH_ALL` | L121 | `specs` in regex | Use `specifications` only or alternate pattern |
| Trace `kind` values | e.g. L5952 `'hunt'` | `hunt` in JSON strings | Rename trace kinds in new code (`scan`, `deep_read`, etc.) |
| `brief.get('lookups')` loop var | L2132 | variable name `lookup` | Rename to `chain_need` (not in strings) |

Audit with team G3 kit after edits.

---

## Originality strategy (≥300 reachable lines, Jaccard ≤0.96 vs `priv:` base)

Add a **new mixin** `PickCouncil` (or split module section ~400 lines) mixed into `Loom` **before** `Ending`, with only callable entry points from:

- `buy_holds` (pre-checkout)
- `refuse_holds` / `decline_now` (pre-decline)
- `end_episode` / `finish` (time safety)
- `turns` (budget throttle)

Restructure touched regions: move listing-eligibility helpers out of inline logic in `CartFill`/`SearchDepth` into `PickCouncil` with renamed helpers (not thin wrappers). Keep `states_value` / `states_needs` but add parallel **three-valued** need matrix (`met` / `open` / `failed`) instead of boolean-only `states_needs` (L10698–L10721).

---

## Fix 1 — Final-pick pass before checkout

**Goal:** Over all listing ids in `seen_order`, drop sold-out, over-budget, and **proved** contradictions; treat silence as **open**, not fail; open detail when needed; then pick per `brief['pick']` (cheapest / best-rated / closest / default cheapest).

### Where base is weak

- `stated_fit` (L10694–L10721): `states_needs` returns `False` when attribute missing or limit words present—treats unverified as reject.
- `buy_holds` (L12291–L12362): `check_cart`, `hunt_cheaper`, `near_hold`—no unified scan of **all** seen ids before allowing `is_buy`.
- `judged_candidates` (L4174–L4182): excludes only explicit `states_value is False`, can still admit “closest” unverified rows.

### Graft location

| Hook | File region | Action |
|------|-------------|--------|
| **H1a** | New `PickCouncil.final_pick_pass(item_numbers) → dict[str,int]` | Core ~200 lines: enumerate `seen_order`, filter, verify, rank |
| **H1b** | `CartFill.buy_holds` (L12340–L12362) | Before `return None`, call `final_pick_pass`; if cart ≠ optimum or empty, return hold string + auto `set_cart` |
| **H1c** | `Loom.call_reply` buy branch (L12251–L12254) | Optionally run pass once when `ending` and `left() > hold_steps` |
| **H1d** | `Ending.finish` → `cart_holding` (L11763–L11768) | If empty cart but pass finds lines, `fill_empty_cart` from pass result |
| **H1e** | `CartFill.complete_cart` (L11398–L11405) | Replace implicit lead list with pass output for multi-item |

### Verification subgraph (new logic)

```
final_pick_pass(n)
  ├─ candidates = [id for id in seen_order if buyable(id)]
  ├─ drop if sold_out / budget (reuse price_of, brief budget_scope)
  ├─ for each need in needs_now():
  │     status = tri_state_need(id, need)  # met | open | failed
  │     if open → queue open via fill_facts([id], room)  # L3180s CatalogOpens
  │     re-eval after open
  ├─ keep ids with no failed need and no open need
  └─ rank by pick rule (extend price_rank, add rating_key if present in rows)
```

**Silence rule:** `open` when `states_value` is `None` and row text does not **break** (`text_fit is False` forbidden); only `failed` on explicit contradiction.

---

## Fix 2 — No-match guard

**Goal:** If no listing meets **every** stated need, do not buy “closest”; one broadened search (product phrase only); one shopper question if messages remain; then decline.

### Where base is weak

- `fill_at_decline` / `judged_fill` (L4223–L4233, L4185–L4200): can cart `stated_fit` / `judged_candidates` without full verification.
- `decline_hold` (L4119–L4137): pushes more category reading but not a strict **no-match** gate.
- `rank_unfit` (L5392+): opens rows when `stated_fit is None`—can still lead to weak buys elsewhere.

### Graft location

| Hook | Region | Action |
|------|--------|--------|
| **H2a** | `PickCouncil.no_match_for_item(n) → bool` | True iff after pass, zero fully-verified fits |
| **H2b** | `SearchQuery` / new `broaden_phrase_search(n)` (~L6799+) | Single search using `items[n-1].name` only (no value tokens); wire from guard |
| **H2c** | `Interview.ask_nomatch_once(n)` | If `msgs_free() > reserve+1`, one property question via `plan_lanes`/`ask_next` (L7124–L7134); set flag in `PickCouncil` state |
| **H2d** | Intercept buys: `fill_empty_cart`, `fill_short_cart`, `judged_fill`, `early_line` (L11206–L11255, L4185+) | If `no_match_for_item` and not `broaden_done`, block cart + run H2b→H2c chain |
| **H2e** | `refuse_holds` before `decline_hold` (L12398+) | Require `no_match_for_item` all items OR explicit decline path after H2b/H2c |

**Do not** use `text_fit`-only or partial `states_needs` as sufficient for purchase.

---

## Fix 3 — Before decline: buy acceptable seen listing

**Goal:** If acceptable listing exists in seen set, buy it; at most one question on an **open** property (never brand/seller); keep one message in reserve.

### Where base already helps

- `refuse_holds` (L12372–L12401): `audit`, `complete_cart`, `refuse_blocks`, `decline_hold`, `judged_fill`.
- `Ending.audit` (L11480–L11497): LLM `fits` → `leads` / `complete_cart` (L11356).

### Graft location

| Hook | Region | Action |
|------|--------|--------|
| **H3a** | `PickCouncil.acceptable_seen(n) → list[str]` | Subset of final_pick_pass candidates with all needs met |
| **H3b** | `refuse_holds` (L12381–L12391) | **Before** audit: if `acceptable_seen` non-empty, `set_cart` + force checkout via `carry_plan` (reuse L11407) |
| **H3c** | `Interview.late_question` / new `refuse_open_property_q` (L7165+) | If one need still `open` and not brand/seller (`MAKER_ARG`/`SELLER_KEY` L139–L141), ask once; require `msgs_free() >= reserve + 1` (L1763) |
| **H3d** | `decline_now` (L11783) | Call H3b pipeline before `gate('end')` + refuse act |

Prefer **deterministic** `acceptable_seen` over audit LLM when pass already verified attributes.

---

## Fix 4 — Lane resilience

**Goal:** On model error/timeout: retry once with short backoff; then next lane heavy → spare → light; never leave a decision unmade because one lane failed.

### Where base is weak

- `think` (L1783–L1809): retries waits inside one model, then **next model in `CALLS[kind].models` only**; many kinds lack SONNET (e.g. `loop` = LIGHT, SPARE only L1450).
- `ask_models` (L1860–L1874): same pattern; returns `None` → `turns` increments `misses` (L12602–L12610) with no fallback decision.
- Empty assistant replies (`llm_fail` L1828) do not try next lane consistently.

### Graft location

| Hook | Region | Action |
|------|--------|--------|
| **H4a** | New `Runtime.invoke_lane(kind, messages, tools, lane_order)` | Replace inner loops of `think` + `ask_models` |
| **H4b** | `_Limits` | Add `lane_backoff = (1.5, 4.0)`; first retry short sleep (1–2s), preserve total `wait_total` cap |
| **H4c** | `CALLS` | Document default fallback order per kind; for `loop`, set models `(CHEAP, STRONG, SONNET)` or invoke H4a override |
| **H4d** | `turns` (L12601–L12610) | On `message is None`, call lightweight **deterministic fallback** for `loop` only: e.g. `after_cart` / `bare_finish` trigger—not silent idle break |
| **H4e** | Decision kinds `brief`, `audit`, `check`, `gate`, `plan`, `hear` | Force lane order `(SONNET, STRONG, CHEAP)` via `invoke_lane` |

**Preserve** `_llm` 40s timeout and `max_retries=1` on ProxyClient (separate from app-level retry).

---

## Fix 5 — Budget guard

**Goal:** Per-episode **40** total inference calls (mostly cheap); running USD estimate stops extra search/judging before ORO ~$5 cap.

### Where base is today

- `_Limits.set_times` (L1351–L1355): `all_calls=60`, `loop_calls=42`, `spend_soft=0.055`, `spend_hard=0.078`.
- `turns` (L12592): stops on `loop_calls`, `cost < spend_cap`.
- `judges()` (L1773–L1778): gates SONNET on cost.
- `dear_review` (L11621–L11627): skips heavy audit by guess.

### Graft location

| Hook | Region | Action |
|------|--------|--------|
| **H5a** | `_Limits.set_times` | `all_calls=40`, `loop_calls=32` (tune), add `spend_ceiling=4.2` (stop judging/search below $5) |
| **H5b** | `Runtime.start_counts` (L1718+) | Track `call_by_tier: Counter` for telemetry |
| **H5c** | New `Runtime.budget_allows(kind) → bool` | False when `calls >= 40` or projected cost + `heavy_guess` > `spend_ceiling` |
| **H5d** | Gate before expensive paths: `audit_call`, `check_cart`, `rows`, `hunt_*`, `read_through`, `interview` widen | Early return if not `budget_allows` |
| **H5e** | `work` / `end_episode` `again_calls` (L12565) | Clamp secondary loop to remaining budget |

Prefer skipping **optional** LLM (rows rank, dear audit) over skipping final pick / checkout decision.

---

## Fix 6 — Time safety

**Goal:** Never finish unfinished or with empty cart when a valid buy exists.

### Where base helps

- `turns` while condition (L12592): extends if empty cart + `model_room`.
- `end_episode` (L12560–L12567): `finish(again=True)` second `work` slice.
- `agent_main` (L12662–L12667): crash → `finish` → `bare_finish`.
- `late_decline_held` (L12262–L12270), `finish`/`fill_empty_cart` (L11766–L11768).

### Graft location

| Hook | Region | Action |
|------|--------|--------|
| **H6a** | `PickCouncil.time_safe_finish()` | If `not finished` and `acceptable_seen` for all items → cart + buy |
| **H6b** | `end_episode` (L12566–L12567) | Call H6a before final `finish()` |
| **H6c** | `turns` break paths (L12604–L12624) | On break, invoke H6a once |
| **H6d** | `agent_main` except block (L12661–L12668) | After `bare_finish`, append trace if still not `finished` |
| **H6e** | `bare_finish` (L11714) | If holding cart fails, try H6a minimal buy |

Valid buy = pass output from Fix 1 with stock + budget + all needs met.

---

## Implementation order

1. Model constant rename + G3 string scrub (mechanical, low risk).  
2. `invoke_lane` + budget counters (Fix 4/5 infrastructure).  
3. `PickCouncil` + Fix 1 final pick (unblocks 2, 3, 6).  
4. No-match guard + decline hooks (Fix 2/3).  
5. Time safety envelopes (Fix 6).  
6. Synthetic pytest per fix; overlap check vs `priv_refs/sasu_v8_v1_06b18422.py`; rename to `oro_sasu_fork_<shortsha>.py`.

---

## Hook table (summary)

| Fix | Primary hooks | Methods / lines |
|-----|----------------|-----------------|
| **1 Final pick** | H1a–H1e | `PickCouncil.final_pick_pass`; `buy_holds` L12291+; `finish`/`cart_holding` L11732+; `complete_cart` L11356+ |
| **2 No-match** | H2a–H2e | `no_match_for_item`; `broaden_phrase_search` ~SearchQuery; `ask_nomatch_once`; cart fills L11206–L11255, L4185+; `refuse_holds` L12372+ |
| **3 Before decline** | H3a–H3d | `acceptable_seen`; `refuse_holds` L12381+; `late_question`/refuse Q L7165+; `decline_now` L11783 |
| **4 Lanes** | H4a–H4e | `invoke_lane`; refactor `think` L1783, `ask_models` L1860; `turns` L12590+; `CALLS` L1450+ |
| **5 Budget** | H5a–H5e | `_Limits.set_times` L1328+; `budget_allows`; audit/check/hunt entry points |
| **6 Time** | H6a–H6e | `time_safe_finish`; `end_episode` L12560; `turns` breaks; `agent_main` L12652; `bare_finish` L11714 |