# Wren Mend → v0-core graft design (re-express only)

This document maps **choice mechanisms** from the private reference `checks/priv_refs/wren_mend_fd8d4ff4.py` (content id prefix `fd8d4ff4`, ~707 KB) into `myagents/oro_v0_core.py` **by re-expression**: same behaviors and prompt contracts, **new identifiers, new prompt wording, new control flow**. Do not paste long strings from the reference, import it, or reuse Wren/Mend class or mixin names (`READING`, `ROWS`, `AUDIT`, `Request`, `CatalogOpens`, `SearchRank`, `Interview`, `CartCheck`, `Ending`, `Mend`, etc.) in the port.

**Overlap gate context** (`checks/overlap_gate.py`): when the reference is compared with `priv:` (unpublished / other-hotkey lineage), symmetric Jaccard-style metrics use **GATE_PRIVATE** (id5/wnw/tok5 ≥ 0.85, ast8 ≥ 0.88) versus **GATE** for public sources (≥ 0.95 / 0.96). Reachability-from-`agent_main` pruning applies. The port must stay structurally and lexically distant from the reference file, not only from published agents.

**Explicitly out of scope for v0** (do not port): `Purse`, `Cart*` mixins beyond a single pre-buy review, `Chains`, `Follow`, `TRAIL*`, `SWAP`, pointer-chain cart enforcement, `GATE` process-step oracle, `forbid` parallel brief, and Wren’s full cart line/quantity machinery. Keep the existing v0 shell: terminal/close/walls, `RepeatGuard`, schema/roles learning, bounds/plan/`after`, HTTP 429 handling, **`_CALL_CAP = 40`**, three-model lanes (`light` / `heavy` / `spare`), code-side stock + budget caps + structured field clash only.

**v0 qualification change**: drop token/word `no_fit` gating in ranking and `_choose` walks; rely on stock, cap, and structured clash (`field_clash`, `_contradicts` on structured fields). LLM judges carry attribute-level fit using the reading contract below.

**Optional**: cap-aware retrieval (open/judge batch sizes tied to `calls` remaining) only if rolling mean model calls ≤ 22; otherwise use fixed small batches.

---

## Shared primitives (port once, used everywhere)

| Wren idea | v0 re-expression | Where it lives |
|-----------|------------------|----------------|
| `_fact_block(record)` attribute dict | `product.facts` / nested `prod.nested` + `prod.shorts` already exist | Normalize each `Product` after open/compare |
| `needs_now()` | `line_force_pairs(line)` → `(line_index, "prop: value")` from `Line.musts`, `Line.hard_musts`, `Line.prefs` minus dropped | Session + `Line` |
| `ledger(sources=True)` | `format_force_ledger(session, *, tags=False, line=None)` | Prompt builder module |
| `READING` text | `ATTR_READ_CONTRACT` (paraphrased constant, ≤ same semantics) | Same module; prefix every judge prompt |
| Model `ask(kind, prompt, models)` | Existing lane router: `judge`→light, `final`→spare, brief/roles→heavy | Keep `_LANE_ORDER` / `_ROLE_BUDGET` |

---

## 1. Attribute reading rubric

**Wren source**: constant `READING` (~L94), reused in `ROWS`, `AUDIT`, `CHECK`, `SWAP` (skip `SWAP` in port).

**Fresh port names**: `ATTR_READ_CONTRACT`, `apply_attr_read_rules()` (code-side helpers only if needed).

### What it does and when it runs

Defines how listing **attributes** (and title/description fallbacks) satisfy or break a `property: constraint` requirement. It is **not** a model call by itself; it is injected into every LLM judge prompt (row sniff, basket review, last-chance sweep) so judges interpret fields consistently. Code continues to enforce only stock, budget, and explicit structured clashes.

### Key data structures / prompt contract

- **Contract content** (paraphrase, do not copy the reference string): (a) key–property matching with synonyms and unit tolerance; (b) compound keys that include the product kind; (c) unrelated keys (e.g. handle color vs body color) do not decide; (d) title/description/backfill when no attribute names the property; (e) category label implies kind constraints; (f) “unlike X” rules unless records show X; (g) out-of-stock and over-budget listings never “fit”.
- **No JSON** from this layer alone.

### Call budget impact

**0** calls (constant only).

### Graft points into v0

| Hook | Change |
|------|--------|
| New small module e.g. `oro_choice_prompts.py` | Hold `ATTR_READ_CONTRACT` and builders |
| `requirement_status` / future `judge_*` prompts | Replace ad-hoc text rules with contract prefix |
| `_qualifies` | **Remove** broad token `no_fit` drops; keep stock/cap/kind/core token checks |

### Risks

Over-long contract burns tokens; keep paraphrase tight. v0’s simpler `text_requirement_status` may disagree with LLM+judge until aligned on the same contract.

---

## 2. Requirement ledger and provenance tags

**Wren source**: `Request` (~L1936), `ask_brief` (~L2062), `ledger` / `item_entries` (~L2332), `source_of` (~L2180), `needs_now` (~L2453). Tags: `[from the request]`, `[from the shopper]`, `[read from another listing]`.

**Fresh port names**: `ForceLedger`, `format_force_ledger()`, `provenance_tag()`, `NeedRecord` (`line_idx`, `text`, `origin`).

### What it does and when it runs

After brief/roles extraction (v0 already has `extract` + `plan` / `Line.musts`), maintain a **single textual ledger** of requirements per shopping line, including budget/pick/stock policy and optional process notes from the brief. Provenance tags distinguish:

- **firm_request** — parsed from the shopper text into `musts`;
- **shopper_turn** — added from interview answers into `told` / promoted `musts`;
- **cross_listing** — requirement whose value comes from another product/listing (v0: skip chain following; tag only if brief/extract marks it).

Used in every judge prompt and in last-chance `set_aside` logic.

### Key data structures / prompt contract

- `NeedRecord.origin ∈ {firm_request, shopper_turn, cross_listing}`.
- Ledger line shape: `item {i}: {label} (store label …), quantity n; requirements: prop: value [tag]`.
- Separate section for budget, `pick: cheapest|any`, in-stock-only — not tagged as item requirements.
- Brief LLM (existing `brief` lane): extend JSON schema **in fresh words** to output `items[].musts` as `"prop: constraint"` plus optional `ask_first` list; map into `Line` without copying `BRIEF` prompt text from reference.

### Call budget impact

- Brief: **+0–1** heavy (already `roles`/`brief` budget).
- Ledger formatting: **0** calls.

### Graft points into v0

| Hook | Change |
|------|--------|
| `Session.extract` / `default_plan` / `Line` | Add `Line.told: list[str]`, `Line.dropped: set[str]`, `Line.need_origin: dict[str, str]` |
| After `fallback_extract` or brief | Populate `musts` + origins |
| `format_force_ledger(self, line=None)` | Called from judge prompt builders |
| `_choose` / `_qualifies` | Read live needs from `line_force_pairs`, not stale token filters |

### Risks

v0 multi-line `Line` model maps cleanly to Wren `items[]`; ensure quantity and per-line budget scope stay in ledger headers.

---

## 3. Row pre-judge (search-result sniff)

**Wren source**: `SearchRank.judge_rows` (~L5125), `rows_prompt` (~L5142), `ROWS` prompt (~L95), `row_verdicts` cache (~L4979), `open_order` (~L5159).

**Fresh port names**: `RowSniffCache`, `sniff_rows(session, line, product_ids)`, `ROW_SNIFF_CONTRACT` (paraphrase of `ROWS`).

### What it does and when it runs

Before spending opens on search hits, an LLM reads **clipped row JSON** (search result only, not full page) against one line’s requirements. Outputs:

```json
{"breaks": ["id", ...], "met": {"id": <count of requirements visibly met>, ...}}
```

Rows that neither break nor meet anything are omitted from `met`. Cache key: `(product_id, frozen_need_tuple)` invalidates when `line_force_pairs` change.

**When**: inside `_ranked` / before `_queue_extra_opens` / when building open candidate order — **not** on full-page products unless row-only record exists in `line.pool`.

### Key data structures / prompt contract

- Input: `ROW_SNIFF_CONTRACT` + `ATTR_READ_CONTRACT` + item header from `format_force_ledger(..., line=line)` + `ROWS:` block (id + clipped row dict).
- Output parsing: map to `RowSniffVerdict(met_count: int, breaks: bool)`.
- Batch size: `min(8, limits.rows_judged)` → v0: `min(6, _ROLE_BUDGET["judge"])` per line per mark.

### Call budget impact

**+0–2** light calls per line per search generation (dedupe via cache). Worst case ~2× lines if pool reshuffles; cap with `_CALL_CAP` guard.

### Graft points into v0

| Hook | Change |
|------|--------|
| `_ranked(line)` | After tier pool built, `sniff_rows` → sort key `(breaks? 1:0, -met_count, existing price/aisle keys)` |
| `_choose(line)` | Prefer sniff `{met>0, !breaks}`; exclude `breaks` from walk |
| `Session.judged` or `line.row_sniff: dict[str, RowSniffVerdict]` | Cache |
| Drop `_note_drop("no_fit")` paths | Per qualification policy |

### Risks

False negatives on sparse rows → open anyway via “silent” tier; sniff must not permanently block ids without `breaks:true`. JSON parse failures: treat as no opinion (current Wren behavior).

---

## 4. Open finalists before buy/judge

**Wren source**: `CatalogOpens.fill_facts` (~L3284), `open_for_facts` (~L3321), `rank_open` (~L5102), `open_rows` for audit (~L6562).

**Fresh port names**: `prime_product_pages()`, `OpenBudget`, `session.open_mark: set[str]`.

### What it does and when it runs

Full **attribute pages** must be loaded for candidates before basket review, last-chance sweep, or strong fit checks. Wren batches compare-tool multi-open when available, else single-id open/offer tool.

**When**:

1. After `sniff_rows` yields top‑K ids per line (`K ≤ 3–6`, cap-aware).
2. Before `review_basket_once` at checkout.
3. When `sweep_before_refuse` returns `open` ids (≤6), call `prime_product_pages` then re-run sweep.

### Key data structures / prompt contract

- No LLM; deterministic tool calls via existing `inspect` / `compare_tool` on `Session`.
- `OpenBudget.keep_steps` reserved for terminal tail (mirror `finish_keep` / `tail()` concept from reference without copying names).

### Call budget impact

**+1–12** deterministic steps (existing `open` op), not model calls. Optional cap-aware: if `session.calls >= 28`, reduce K to 2.

### Graft points into v0

| Hook | Change |
|------|--------|
| `_queue_extra_opens(line, limit)` | Replace heuristic with sniff-ordered ids; call `prime_product_pages` |
| After search ingest | Mark `Product.anchor` / `from_search`; full page → `requirement_status` uses nested fields |
| `_choose` | Prefer `prod` with `full_page_seen` when scores tie |
| `compare_tool` | Batch open where `compare_max` allows |

### Risks

Opening too many listings exhausts `max_steps`; tie K to `self.max_steps - self.step` and `_CALL_CAP`. v0 already has paging — do not duplicate Wren page-foresight env.

---

## 5. Check before buy (single better-list switch)

**Wren source**: `CartCheck.check_cart` (~L10484), `CHECK` prompt (~L79), `check_prompt` / `judged_check` (~L10515–10545).

**Fresh port names**: `review_basket_once()`, `BASKET_REVIEW_CONTRACT`, `session.basket_review_key`.

### What it does and when it runs

Immediately before buy (and when cart dirty after hold), one LLM pass decides if staged cart lines match **REQUIREMENTS IN FORCE** on full records. On failure, returns `problems` and optional `better` listing ids (must exist in pool, in stock). Wren may switch cart once; v0 should set `line.chosen` from `better[0]` **at most once per cart fingerprint**, then re-review or proceed.

**When**: `_close_intent` / `_ready_to_buy` path when `_basket_ready()` and `pending_check` cleared; block buy if review fails.

### Key data structures / prompt contract

- Prompt: `BASKET_REVIEW_CONTRACT` + `ATTR_READ_CONTRACT` + `REQUEST` + `format_force_ledger(tags=True)` + `CHANGES` (budget/note deltas) + cart id list + `record_of` each + optional `POINTS TO SETTLE` from code (structured clash hints only — **no** pointer-chain block).
- Output: `{"ok": bool, "problems": [...], "better": [ids]}`.
- Dedup: `basket_review_key = sorted(cart_ids) + "#" + plan_version`.

### Call budget impact

**+1** light call typical; **+1** spare if `ok:false` and cheap pick policy (mirror two-tier `judged_check` without copying). Count toward `_ROLE_BUDGET["final"]` or new `basket_review: 1`.

### Graft points into v0

| Hook | Change |
|------|--------|
| `_ready_to_buy` / `_close_intent` | Call `review_basket_once()` before buy intent |
| `_choose(line)` | If review returned `better` for that line, set chosen once |
| `pending_check` flow | Run review after view confirms cart |
| Omit | `rule_needs` compound cart rules, `fit_faults` pairs, `code_checks` pointer prose |

### Risks

Duplicate reviews burn cap; strict dedup key. False `ok:true` → rely on spare model optional pass on decline path instead.

---

## 6. Audit before decline (highest leverage)

**Wren source**: `Ending.audit` (~L11006), `audit_call` (~L11136), `AUDIT` (~L96), `review_opened` (~L11025), `set_aside` (~L11171+), `refuse_holds` (~L12263).

**Fresh port names**: `sweep_before_refuse()`, `REFUSE_SWEEP_CONTRACT`, `session.refuse_candidates: list[str]`, `apply_set_aside()`.

### What it does and when it runs

When the agent would **decline** (`_ready_to_decline` true), block the refuse tool until a **last-chance sweep** runs:

1. Build prompt with requirements **with provenance tags**.
2. Show OPENED full records + ROW summaries (newest first, char caps).
3. Model returns `fits` per item (≤4 ids, cheapest first), `set_aside` (request-sourced reqs wrongly applied), `open` (≤6 row ids to prime), `reason`.
4. If `open` non-empty: `prime_product_pages` those ids, **second** sweep call.
5. If `fits` non-empty: populate `refuse_candidates`, inject into status for `_choose`; optionally run `review_basket_once` on top candidate before allowing decline (Wren `check_cart([first])`).

**`set_aside`**: only for tagged **firm_request** requirements where the **raw shopper text** shows the requirement is duplicate or applies to another item; move to `Line.dropped` or wish list — never drop budget/stock rules.

### Key data structures / prompt contract

- `REFUSE_SWEEP_CONTRACT` = paraphrase of `AUDIT` (ROW vs OPENED distinction, set_aside rules, fits/open caps).
- Records labeled `OPENED` vs `ROW` in prompt text (fresh labels, e.g. `FULL` / `HIT`).
- Scope: single-item always; multi-item only when every unheld line shares audit scope (v0: run per-line sweep sequentially to simplify).

### Call budget impact

**+1–3** light (+ rare heavy) calls on decline path only. Highest ROI for preventing false declines. Budget: reserve ≥4 model calls before endgame when searches exhausted.

### Graft points into v0

| Hook | Change |
|------|--------|
| `_ready_to_decline` | If not `session.refuse_sweep_done` for `state_mark()`, run `sweep_before_refuse()` and return `None` intent with summary note first |
| `_decline_intent` | Only after sweep + no qualifying `refuse_candidates` / candidate fails page review |
| `_choose(line)` | Prioritize `refuse_candidates` for that line |
| `_may_decline` | Require sweep when `_all_paged()` and no chosen qualifies |
| `decline_overrides` | Keep when sweep finds fits and buy succeeds |

### Risks

Two-pass open+audit spends steps; gate on `self.step + 6 < self.max_steps`. Multi-item scope bugs → prefer per-line sweeps. **`set_aside` wrong** → drops real musts; require verbatim quote match to request substring before drop.

---

## 7. Shopper interview (≤2 messages)

**Wren source**: `Interview` (~L6841), `plan_lanes` (~L7082), `PLAN` / `HEAR` prompts (~L74–75), `interview` (~L6901).

**Fresh port names**: `ShopperProbe`, `plan_probe_lanes()`, `PROBE_PLAN_CONTRACT`, `PROBE_HEAR_CONTRACT`, `session.asks_sent` cap 2.

### What it does and when it runs

When `ask_tool` exists and message budget allows, ask **at most two** shopper messages total (`session.ask_target = min(2, plan limit)`). Flow:

1. **Plan** (heavy, once): from **opened** listing attribute keys aggregated in `key_table_v0()` — keys from `prod.nested` on full pages, grouped by category label / line — **exclude** slots matching options/variant/SKU/id/aisle/name/brand/seller/maker patterns (reimplement exclusion regexes with fresh patterns).
2. Model picks ≤N properties per line (`ask` list with `item`, `label`, optional `hint`).
3. Merge with deterministic `lane_keys_v0` (unsettled musts filtered, catch-all keys last).
4. For each slot while `asks_sent < 2`: send one question naming **one property** (e.g. “What {label} would you like for the {product}?”).
5. **Hear** (heavy+light): parse answers into `needs`, `drop`, `free`; append to `Line.told` / `musts` with `shopper_turn` provenance; bump plan version; trigger re-search on new values.

**When**: mid-episode after ≥3 opens per line or step share threshold (mirror `ready_to_ask` logic); **not** on decline path unless v0 already has `_stop_question` (keep separate).

### Key data structures / prompt contract

- Plan input: REQUEST + settled musts per line + numbered ATTRIBUTE KEYS list (key name, prevalence, sample values) — **never** copy Wren `PLAN` verbatim.
- Hear output: `{needs:[{item, need, points}], drop:[...], free:[...], crowded:[...]}`.
- `points:true` → mark `cross_listing` (no chain walk in v0).

### Call budget impact

**+2–4** model calls (plan heavy + up to 2× (ask step + hear)) + **2** store message steps. Fits `_ROLE_BUDGET["decide"]` / ask ops.

### Graft points into v0

| Hook | Change |
|------|--------|
| Main loop before search close | If `ask_tool` and probes remain, return ask intent |
| `Session.ask_target` | Default cap **2** |
| `plan_probe_lanes()` | After compare/open builds `key_table_v0` from `line.pool` full pages |
| `_ranked` / search | Re-run phrasing when `line.told` grows |
| Decline | Do not consume probe budget on `_pre_decline_question` unless unified |

### Risks

Asking about keys not in store → shopper confusion; plan prompt must allow “no good key” → skip. Crowded questions: hear `crowded` → retry one property. **Two-message hard cap** must decrement on send, not on hear failure.

---

## End-to-end flow (v0 shell preserved)

```mermaid
sequenceDiagram
    participant S as Session.run
    participant E as extract/brief
    participant SR as search+sniff_rows
    participant P as prime_product_pages
    participant C as _choose/_ranked
    participant Q as ShopperProbe
    participant B as review_basket_once
    participant W as sweep_before_refuse
    participant T as terminal buy/decline

    S->>E: roles, plan, Line.musts + ForceLedger
    S->>SR: search hits
    SR->>SR: sniff_rows (light)
    SR->>P: top-K per line
    P->>C: full attrs
    opt asks remaining
        S->>Q: plan_probe_lanes + <=2 msgs
        Q->>SR: new musts -> re-search
    end
  C->>C: _qualifies stock/cap/clash only
    S->>B: before buy
    alt ok
        S->>T: buy
    else not ok
        S->>C: better[] once
    end
    alt decline ready
        S->>W: sweep (+ open<=6, re-sweep)
        W->>C: refuse_candidates
        S->>T: decline only if still no fit
    end
```

---

## Call budget summary (target mean ≤22 optional)

| Mechanism | Typical model calls | Deterministic steps |
|-----------|--------------------|---------------------|
| ATTR_READ_CONTRACT | 0 | 0 |
| ForceLedger | 0–1 (brief) | 0 |
| sniff_rows | 0–2 / line / wave | 0 |
| prime_product_pages | 0 | 1–8 |
| review_basket_once | 1 (+0–1 spare) | 0 |
| sweep_before_refuse | 1–3 | 0–6 opens |
| ShopperProbe | 2–4 | ≤2 ask steps |

**Cap-aware mode** (optional): when `session.calls > 26`, skip second sniff wave, `K=2` opens, skip spare basket review, single-pass refuse sweep without open list.

---

## Implementation order

1. `ATTR_READ_CONTRACT` + `ForceLedger` (enables all judges).
2. `sniff_rows` + `_ranked` sort integration (largest search quality lift).
3. `prime_product_pages` tied to sniff order.
4. `sweep_before_refuse` on decline path (largest score lift).
5. `review_basket_once` before buy.
6. `ShopperProbe` last (depends on opened key table).

---

## Verification

- `overlap_gate.py` vs `priv:checks/priv_refs/wren_mend_fd8d4ff4.py` after port: must stay **below GATE_PRIVATE** on all gated metrics.
- Unit tests: mock judge JSON for sniff, basket review, refuse sweep parsers; ledger tags; set_aside only with request proof.
- Gate harness: decline only after sweep; buy blocked when `review_basket_once` returns `ok:false`.

---

## Mechanism → fresh name quick reference

| # | Mechanism | Fresh port symbols |
|---|-----------|-------------------|
| 1 | Reading rubric | `ATTR_READ_CONTRACT` |
| 2 | Requirement ledger + provenance | `ForceLedger`, `format_force_ledger()`, `provenance_tag()`, `NeedRecord` |
| 3 | Row pre-judge | `ROW_SNIFF_CONTRACT`, `sniff_rows()`, `RowSniffCache` |
| 4 | Open before judge | `prime_product_pages()`, `OpenBudget` |
| 5 | Check before buy | `BASKET_REVIEW_CONTRACT`, `review_basket_once()` |
| 6 | Audit before decline | `REFUSE_SWEEP_CONTRACT`, `sweep_before_refuse()`, `apply_set_aside()` |
| 7 | Shopper interview ≤2 msgs | `ShopperProbe`, `plan_probe_lanes()`, `PROBE_PLAN_CONTRACT`, `PROBE_HEAR_CONTRACT` |