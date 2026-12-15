# Round-9 v0-core listing-choice surface (pre–Wren Mend graft)

Source: `myagents/oro_v0_core.py` on `cursor/wren-graft-e535`  
File sha256 prefix: `8d1ea076…` (~354 KB / 353912 bytes)  
Purpose: map the **current** decide / rank / ask / decline / override surface that a Wren Mend graft will replace. Do not treat this as graft design.

Private reference for the incoming graft: `checks/priv_refs/wren_mend_fd8d4ff4.py`.

---

## 1. Choice-layer definitions and call graph

### 1.1 Module helpers (shared by ranking / decide / ask)

| Symbol | Lines | Role |
| --- | --- | --- |
| `product_aisle` | 2610–2622 | Aisle/department text from `prod.aisle` or aisle-like keys in `nested`/`shorts`. |
| `sanitize_musts` | 2625–2662 | Cap hard needs to ≤3 short request-grounded phrases; drop story/process/noise. |
| `sane_option_value` | 2665–2676 | Shopper-visible trait value (≥3 chars, not bare digit/letter). |
| `category_tokens` | 2679–2696 | Category words from `line.category` / label, else a few request words. |
| `aisle_covers` | 2699–2709 | True when aisle tokens cover `category_tokens`. |
| `aisle_audience_veto` | 2712–2722 | True when aisle adds an `_AUDIENCE_WORDS` token the request never used. |
| `needs_positively_shown` | 2725–2739 | Every hard must/bound is status `"yes"` (silence fails). |
| `name_overlap` | 2742–2747 | Count of label/base_query content words in product name. |
| `compact_row` | 2750–2796 | Decide payload row: `id`, `name`, `aisle`, `attrs`, `desc`, `price`, **`in_stock`**, **`within_cap`**, `detail`. |
| `preference_pair` | 2839–2849 | Open trait suitable for ask (not identity/maker Title Case). |
| `parse_decide` | 2852–2890 | Parse model JSON → `{action, listing_id, quantity, question, reason, rejections}`. |
| `guard_decide` | 2893–2924 | Hard guards: buy must be seen + stocked + affordable; qty forced to `want_qty`. |
| `confirmed_needs` | 2927–2939 | Count of musts/bounds with status `"yes"`. |
| `requirement_status` | 2942–2956 | `"yes"` / `"unsure"` / `"no"` over bounds + musts. |

`compact_row` code booleans (graft must preserve semantics of these flags as code truth):

```text
in_stock   = prod.stock is not False and not notes_say_sold_out(prod)
within_cap = bool(within_cap)   # caller passes Session._affordable(prod, line)
detail     = "known" if prod.opened else "unknown"
```

### 1.2 Session methods (listing choice core)

| Method | Lines | Role |
| --- | --- | --- |
| `_final_judge` | 5694–5736 | Spare-lane `"final"` model read; grounded clash / missing / `holds`. |
| `_final_pass` | 5761–5810 | Pre-cart gate: reread, decide_ok veto path, `_can_take`, optional `_final_judge`. |
| `_option_pair` | 6161–6209 | Best open trait + ≥2 sane values among `_acceptable` rows. |
| `_option_values` | 6211–6215 | Values only from `_option_pair`. |
| `_question` | 6217–6234 | Code-built “prefer A or B?”; updates `line.option_values` / `last_keys` / `question_props`. |
| `_note_drop` | 6302–6303 | Increment `session.drop_reasons[reason]`. |
| `_aisle_ok` | 6305–6308 | `not aisle_audience_veto(...)`. |
| `_finalists` | 6310–6358 | Open queue: prefer `_ranked`, else score aisle/needs/name/price. |
| `_ranked` | 6427–6519 | Tiered pool → qualify/aisle-cover survivors → aisle-first sort (cheap vs not). |
| `_contradicts` | 6730–6742 | Negation in listing text, `field_clash`, `_claim_clash`, `_slot_clash`. |
| `_qualifies` | 6786–6820 | Stock/qty/budget + product-noun kind + no contradiction + not `requirement_status=="no"`. |
| `_hard_veto` | 6837–6845 | `_buy_veto_kind` or (contradiction while id ∉ `decide_ok`). |
| `_soft_take` | 6847–6856 | Fit for decide/ask: not blocked, no hard veto, no `_value_blocks_must`, `_qualifies`. |
| `_decide_rows` | 6891–6935 | Up to 12 `compact_row`s from `_ranked`, pad with aisle-ok qualify/cover, else raw pool. |
| `_best_soft` | 6959–6981 | Best `_soft_take` among `_ranked` (aisle, shown needs, price / pick). |
| `_best_verified` | 6983–7016 | Soft + aisle ok + (optional) `needs_positively_shown`; used by decline/ask overrides. |
| `_buy_veto_kind` | 7018–7029 | `"out_of_stock"` / `"over_cap"` / `"field_clash"` / `"contradiction"` / `None`. |
| `_normalize_decide` | 7088–7129 | Keep buy; ask/decline → override buy via `_best_verified`, or rerun, else keep. |
| `_maybe_rerun_decide` | 7131–7144 | One extra open batch + decide pass (`decide_rerun` / `decide_reruns`). |
| `_run_decider` | 7146–7264 | Build rows → heavy decide → optional force-retry → spare; parse/guard/filter/normalize. |
| `_ensure_decided` | 7266–7300 | Once per line when paging/opens/copy clear; stores `line.decide` / fallback / stats. |
| `_decide_question` | 7302–7317 | Prefer `_question`; else cleaned model question. |
| `_pre_decline_question` | 7319–7346 | Last-chance “would this near-miss work?” before stop. |
| `_choose` | 7348–7396 | Honor decide buy/ask/decline; else walk `_ranked` with soft filters; else `_best_soft`. |
| `_may_decline` | 7558–7571 | Decline only after search settled / late with no acceptable seen. |
| `_ready_to_decline` | 7602–7618 | Refuse tool ready, `_may_decline`, pages done (or endgame), not a ready held basket. |

Supporting choice-adjacent Session helpers (same graft neighborhood, often called from the above):

| Method | Lines | Notes |
| --- | --- | --- |
| `_ground_line` | 5955–5972 | Grounds musts/bounds; calls `sanitize_musts`; sets `hard_musts`. |
| `_can_take` | 5992–6003 | Stock/qty/afford/`requirement_status`/`_strict_ok`/`_qualifies`. |
| `_acceptable` | 6158–6159 | Pool rows with `stock is not False` and `_soft_take`. |
| `_queue_opens` / `_queue_extra_opens` | 6270–6379 | Open scheduling from `_finalists` / `_choose`. |
| `_value_blocks_must` | 6858–6889 | Compact field holds other value while need absent. |
| `_filter_rejections` | 7038–7056 | Drop model stock/money rejections code can disprove. |
| `_closest_stocked` | 7058–7076 | Near-miss for pre-decline ask. |
| `_buy_from_prod` | 7078–7086 | Synthetic buy decide blob. |
| `_stop_question` | 6031–6045 | Pre-decline or last-chance `_question` before stop. |
| `_relax_asked` | 8381+ | Don’t-care reply → buy `_best_verified` / `_best_soft`. |

### 1.3 Call graph (current)

Primary episode flow into the choice surface:

```text
Session._drive
  └─ _loop → _plan
        ├─ _queue_opens → _finalists → _ranked → (_qualifies | aisle_covers + _aisle_ok)
        │                 └─ _choose (seed)
        ├─ _ensure_decided → _run_decider
        │     ├─ _decide_rows → _ranked / compact_row / _note_drop*
        │     ├─ parse_decide → guard_decide → _filter_rejections
        │     ├─ _buy_veto_kind (on buy)
        │     └─ _normalize_decide
        │           ├─ _option_pair / _best_verified / _maybe_rerun_decide
        │           └─ decline_overrides++
        ├─ _decide_question → _question → _option_pair → _acceptable → _soft_take
        │                                          └─ _hard_veto → _buy_veto_kind / _contradicts
        │                                          └─ _qualifies → _contradicts
        ├─ _choose → (line.decide) | _ranked walk | _best_soft
        ├─ _final_pass → _final_judge / _can_take / decide_ok veto / _queue_extra_opens
        └─ _ready_to_decline → _may_decline / _choose
              └─ _stop_question → _pre_decline_question | _question

Also: _mark_endgame / _ensure_terminal / _force_close / _close_intent call _ensure_decided + _choose.
      _ground_line (from _attach_requirements) → sanitize_musts.
```

`_ranked` drop path: non-qualify and non–aisle-cover → `_note_drop("no_fit")`.  
`_decide_rows` pad path: `_note_drop("stock_or_cap" | "aisle_audience" | "no_fit")`.

Aisle helper chain:

```text
product_aisle
  ├─ aisle_covers ← category_tokens(line, request)
  ├─ aisle_audience_veto
  └─ compact_row / _merge_row backfill

Session._aisle_ok ← aisle_audience_veto
used by: _ranked, _decide_rows, _best_verified, _choose (direct veto), _finalists
```

Decide / override chain:

```text
_run_decider
  rows = _decide_rows → compact_row(..., within_cap=_affordable, ...)
  heavy (_complete "decide") → [optional force-retry heavy+spare] → spare
  accept:
    parse_decide → guard_decide(seen, stocked, affordable, want_qty)
    _filter_rejections
    on buy: _buy_veto_kind → exclude + maybe rerun
    _normalize_decide:
      buy → keep
      ask → need _option_pair else _best_verified override / rerun / keep ask
      decline → _best_verified override / rerun / keep decline
```

### 1.4 Exact behavioral notes (graft-sensitive)

- **`_qualifies`**: requires core product noun in listing text, `names_the_kind`, not `_other_kind`, multi-word title cover when ≥2 stated item words, then `_contradicts` / `requirement_status != "no"`.
- **`_ranked`**: four affordability/stock/must tiers; within a tier keeps `_qualifies` **or** (`aisle_covers` and `_aisle_ok`); sort key aisle_rank → shown needs → unmet hints → name_overlap → match/price.
- **`_choose`**: decide `buy` returns pool product unless `_buy_veto_kind`; `ask`/`decline` return `None`; fallback walk skips blocked/excluded/sold-out/audience-veto/`requirement_status=="no"`/`field_clash`/failed `_strict_ok`; last resort `_best_soft`.
- **`_final_pass`**: if id in `decide_ok`, only hard `_buy_veto_kind` / blocked can reject (then one decide rerun + extra opens); else `_can_take` + at most one `_final_judge`.
- **Silence**: `_hard_veto` / `_soft_take` intentionally do **not** treat silent attributes as veto; `needs_positively_shown` is for verified overrides only.
- **Guides**: `_GUIDE_DECIDE` (331–353) and `_GUIDE_FINAL` (321–330) are part of the current choose surface prompts; graft may replace decide logic but must not silently change unrelated lanes.

---

## 2. What MUST stay untouched

These are **outside** the listing-choice graft. Preserve APIs, constants, and behavior:

| Surface | Location | Why |
| --- | --- | --- |
| `_ensure_terminal` | Session 4773–4850 | Every exit still closes with buy/decline. |
| `_force_close` | Session 4614–4673 | Last-resort terminal. |
| Walls | `ORDER_AT=220.0`, `HARD_STOP=268.0` (31–32); `order_by`/`hard_stop` on Session | Episode timing contract. |
| `RepeatGuard` | 535–558 | Schema-reject / repeat send guard. |
| `prepare_call` / `structural_args` / `_repair_value` | 1234–1503 | Tool-arg repair path. |
| `candidate_roles` / `resolve_roles` | 672–788 | Schema-driven role discovery. |
| `parse_bounds` | 1771–1847 | Numeric bound extraction (feeds Line.bounds; do not rewrite parser). |
| `_ask_roles` / `_ask_extract` / `_plan` | 4965–5113, 5445–5597 | Drive/loop orchestration (graft may change *callees* of `_plan`’s decide/ask branches only with care; keep `_plan` structure). |
| `_after` / `_note_search` / `_note_reply` | 7832–7977, 8102–8199, 8397–8460 | Observation ingest and reply handling shell. |
| 429 lanes | `_complete` 4936–4954; `_LANE_ORDER` 55–65 | Rate-limit advance to next lane. |
| `_CALL_CAP = 40` | 66; `_capped` / `_enter_cap` | Model-call ceiling (decide exempt from early hard stop inside `_complete`). |
| `max_retries` | LIGHT/HEAVY `>=1`, SPARE `>=2` (34–46) | ProxyClient contract. |
| Three model constants | `CHEAP_MODEL` / `SONNET_MODEL` / `STRONG_MODEL` (21–23) → LIGHT/HEAVY/SPARE | Exactly three one-line ids for test/submit swap. |
| `within_cap` / `in_stock` **code** booleans | `compact_row` 2785–2794; `_decide_rows` passes `_affordable` | Model must trust code flags; do not invent stock/money in prompts only. |

Also leave alone unless a graft explicitly requires a thin call-site edit: `_send`, cart/view/buy/decline tool wiring, `agent_main`, role sealing (`seal_roles` / `assign_closing`), and search paging machinery.

---

## 3. Line / Product / Session fields the choice layer reads/writes

### 3.1 `Product` (442–462)

| Field | Choice reads | Choice / nearby writes |
| --- | --- | --- |
| `id` | everywhere | set at construct / merge |
| `price` | afford, rank, compact_row, pre-decline | `_merge_row`; temp mutate in `_affordable_at` |
| `stock` | qualify/rank/decide/choose/decline | `_merge_row`, `_reread_blocks`, `_twin_sweep` → False |
| `tokens` | must_ok, qualifies, soft filters | `_merge_row` |
| `nested` / `shorts` | traits, compact attrs, option_pair, aisle/name | `_merge_row` |
| `texts` | listing text, compact desc, reread prices | `_merge_row` |
| `numbers` | bounds / price helpers | `_merge_row` |
| `opened` | compact `detail`; option_pair prefers opened | set True on open ingest (~8246) |
| `from_search` / `anchor` | pool filters in rank/decide/finalists | `_merge_row` |
| `judged` | (product flag) | set on judge path (~8329); Session also has `judged: set[str]` |
| `confirmed` | (post `_final_pass`) | `_final_pass` True/False; guard_add False |
| `has_flag` / `title_key` | sold-twin / reread | `_merge_row` / `_twin_sweep` |
| `name` / `aisle` | `product_name` / `product_aisle` / compact_row | `_merge_row` (+ backfill via helpers) |
| `claim_cache` | `_claim_states` | filled by claim helpers |
| `nulls` | identity / nullish filters | `_merge_row` |

### 3.2 `Line` (465–532)

| Field | Choice reads | Choice writes |
| --- | --- | --- |
| `label`, `base_query`, `query`, `queries` | noun/kind/rank/ask text | (build/search; not decide core) |
| `musts`, `hard_musts`, `prefs`, `bounds` | qualify, veto, compact needs, judge | `_ground_line` / attach / reply paths |
| `qty` | stock/afford/decide qty | — |
| `category`, `synonym` | aisle tokens, queries | plan/extract |
| `pool` | all ranking/decide | ingest |
| `paging_done`, `opens`, `open_at`, `opens_ready`, `compares` | gates for `_ensure_decided` / opens | `_queue_opens`, `_queue_extra_opens`, `_verify_open` |
| `chosen`, `held`, `blocked` | cart / final / decline | `_choose`, `_final_pass`, plan/close |
| `asked`, `option_values`, `last_keys`, `ask_style` | ask / relax | `_question`, reply paths |
| `final_ids` | — | `_final_pass` adds id |
| `decide`, `decide_done`, `decide_fallback` | `_choose`, plan ask | `_ensure_decided`, normalize/rerun, `_relax_asked` |
| `decide_exclude`, `decide_rerun` | choose / rows / normalize | veto, normalize, final_pass |
| `hints`, `slot_cache`, `vocab_cache`, `full_cache` | claim/strict/live hints | claim/vocab helpers |
| `extra_opens` | verify budget | `_verify_open` |
| `_await_opens`, `_force_retry` | (dynamic attrs) | `_maybe_rerun_decide` / `_run_decider` |

### 3.3 `Session` fields choice-touched

| Field | Use |
| --- | --- |
| `query`, `plan` (`budget`, `in_stock_only`, `pick`, `message_cap`) | afford, rank tiers, cheap bias, ask caps |
| `lines`, `seen`, `strict` | pools / strict_ok |
| `decide_ok` | buy ids trusted by `_final_pass` / `_hard_veto` exception |
| `decline_reasons`, `decline_overrides` | stats + override path |
| `ask_events`, `asks_sent`, `question_props` | ask telemetry / caps |
| `decide_runs`, `decide_reruns` | decider telemetry |
| `veto_counts`, `drop_reasons` | veto/drop telemetry |
| `judged`, `clashes` | final_judge outcomes |
| `calls`, `lane_calls`, `budget` (RoleBudget) | `_complete` / caps |
| `order_by`, `hard_stop`, `endgame`, `timed_out` | walls / lane timeout |
| `sold_titles`, `title_index`, `recover_ids` | stock twin / cart recovery |
| `inspect`, `ask_tool`, `ask_param`, compare limits | open/ask scheduling |

---

## 4. `episode_stats` keys today and where printed

Printed once at end of `Session.run` (≈4713–4730) as:

```text
print("episode_stats", { ... })
```

| Key | Source field | Meaning |
| --- | --- | --- |
| `calls` | `self.calls` | Total model posts |
| `lane_calls` | `self.lane_calls` | Per light/heavy/spare |
| `asks` | `self.asks_sent` | Ask tool sends |
| `ask_events` | `self.ask_events` | Decide action==ask events |
| `decline_reasons` | `self.decline_reasons` | Counts by decline kind |
| `decline_overrides` | `self.decline_overrides` | Ask/decline → buy overrides |
| `question_props` | `self.question_props` | Prop labels / `pre_decline` |
| `decide_runs` | `self.decide_runs` | Decider model invocations |
| `decide_reruns` | `self.decide_reruns` | Extra decide passes |
| `veto_counts` | `self.veto_counts` | `_log_veto` kinds |
| `drop_reasons` | `self.drop_reasons` | `_note_drop` keys |
| `decide_ok` | `len(self.decide_ok)` | Trusted buy listing count |

**`drop_reasons` keys written today:**

| Reason | Where |
| --- | --- |
| `"no_fit"` | `_ranked` (non-qualify and non-aisle-cover); `_decide_rows` pad |
| `"stock_or_cap"` | `_decide_rows` pad (sold out or not affordable) |
| `"aisle_audience"` | `_decide_rows` pad (`not _aisle_ok`) |

Related one-off prints (not inside `episode_stats` dict):

- `print("veto", {kind, id})` from `_log_veto`
- `print("decline_override", {...})` from `_normalize_decide`
- `print("decide_rerun", {...})` from `_maybe_rerun_decide`

---

## 5. Pytest patterns in `tests/test_oro_v0_core.py` that will need updates

Fixtures used by choice tests: module helpers `_product`, `_line`, and `_session(...)` (build Session with query + optional tools). Many tests set `prod.from_search = True`, `line.paging_done`, `session.plan["budget"]`, and sometimes `line.category` / `prod.aisle` explicitly.

### 5.1 Decide / guard / normalize / override

| Test | What it locks | Graft impact |
| --- | --- | --- |
| `test_decide_silent_attribute_is_not_a_hard_veto` | silence ≠ `_hard_veto`; clash is | soft/hard veto semantics |
| `test_guard_decide_rejects_unseen_sold_out_and_over_budget` | `guard_decide` buy rules + qty coerce | keep or replace with new guard |
| `test_decide_ask_path_emits_a_question` | monkeypatched decide client → `_ensure_decided` ask + `_decide_question` | decider I/O + ask bridge |
| `test_decline_override_refuses_unverified_buy` | decline stays when needs not shown / rejected | `_normalize_decide` / `_best_verified` |
| `test_decline_override_buys_when_every_need_is_shown` | override buy after empty rejections + rerun used | same |
| `test_decline_is_kept_when_every_row_is_blocked` | decline + `_best_soft is None` | soft take / stock-cap |
| `test_code_disproved_rejection_is_dropped` | `_filter_rejections` drops false over_cap | rejection filter |
| `test_veto_logging_on_buy_block` | `_final_pass` + `decide_ok` + sold → `veto_counts` | final/decide_ok path |
| `test_no_preference_reply_buys_best_verified_row` | `_relax_asked` → buy cheapest verified | reply → choose bridge |
| `test_decide_rows_keep_aisle_match_and_send_at_least_two` | `_decide_rows` ≥2 aisle rows | row builder |
| `test_compact_row_keeps_name_and_marks_unknown_detail` | name/aisle/detail/`in_stock`/`within_cap` | compact_row contract |
| `test_finalists_open_before_decide` | `_queue_opens` opens ~5–8 ids | finalists/open budget |

### 5.2 Ask / question / option pair

| Test | What it locks |
| --- | --- |
| `test_question_uses_listing_values_not_field_names` | values in question, not key names |
| `test_a_question_goes_out_before_a_stop` | `_should_ask` caps + stopping |
| `test_question_names_the_product_and_skips_an_invalid_slot` | product phrase + junk line |
| `test_question_needs_two_acceptable_listings_that_differ` | need ≥2 acceptable |
| `test_no_question_when_rows_differ_only_by_brand` | `preference_pair` blocks brand |
| `test_question_when_rows_differ_on_an_open_generic_trait` | hue blue/red ask |
| `test_question_values_must_be_sane_words` | `sane_option_value` + empty options |

### 5.3 Choose / qualify / aisle / final / decline readiness

| Test | What it locks |
| --- | --- |
| choose assertions inside early tests (~379–391, 590–603, 667, 819–860) | `_choose` picks shown / respects stock |
| `test_a_partial_basket_is_not_ready` | `_basket_ready` / `_may_decline` |
| `test_a_short_clock_buys_the_best_acceptable_listing_and_does_not_decline` | late clock + `_may_decline` |
| `test_aisle_audience_veto_blocks_wrong_aisle` | audience veto + `_ranked` order |
| final_pass / final_judge tests (~740–765, 1144, 1158, 1627) | `_final_pass` / grounded clash / timeout |
| `test_unstated_words_do_not_veto_a_listing` | soft vs hard requirements |
| `test_a_named_field_decides_a_requirement_before_free_text` | claim/field precedence |
| `test_a_relaxed_reply_drops_the_asked_preference` | reply updates musts/prefs |
| `test_a_stop_choice_overrides_a_purchase_choice` | finish enum buy vs stop |

### 5.4 Untouched-adjacent tests (should stay green without choice rewrites)

- `test_clients_retries_and_wall` — models, retries, `ORDER_AT`/`HARD_STOP`/`model_room`
- `test_rate_limit_moves_to_the_next_lane` — 429 lane advance
- `test_closing_pair_and_schema_guard` — `prepare_call`
- bound/availability/query/row parsing tests at file top

When grafting Wren Mend choice logic: expect to **rewrite or replace** the §5.1–5.3 tests that bind to `_ranked` / `_soft_take` / `_normalize_decide` / `_decide_rows` / `_question` shapes; keep §5.4 and the “MUST stay untouched” contracts.

---

## 6. Quick graft boundary checklist

**Replace / rewrite candidates:** Session decide/rank/ask/decline/override methods in §1.2; module aisle/sanitize/compact/parse/guard helpers in §1.1; `_GUIDE_DECIDE` (and possibly how `_final_judge` interacts with new choose).

**Keep:** §2 surfaces; `compact_row`’s code-authored `in_stock`/`within_cap`; three model constants; `_CALL_CAP`; walls; 429 lane behavior; `episode_stats` print **shape** unless intentionally versioned.

**Do not edit in the mapping commit:** `myagents/oro_v0_core.py` itself (this document only).
