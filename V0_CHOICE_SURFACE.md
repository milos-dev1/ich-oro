# V0 Round-9 choice surface (pre–Wren Mend graft)

Freeze identity (do not edit in this mapping commit):

| Item | Value |
| --- | --- |
| File | `myagents/oro_v0_core.py` |
| Size | 353912 bytes |
| sha256 | `8d1ea0763c09422b395b089c8dceb024d6834faad820a2b84325c19642c47d46` |
| Freeze twin | `myagents/oro_v0_core_8d1ea076.py` (same bytes/hash) |
| Main merge | `934c50a` (Round 9 choose) |
| Branch | `cursor/wren-graft-e535` |
| Wren private ref | `checks/priv_refs/wren_mend_fd8d4ff4.py` |

Purpose: document the **current** listing-choice surface that a Wren-style graft will **replace or keep**. This is a map only — no graft design and no edits to `oro_v0_core.py`.

---

## 1. Shell KEEP list

These stay. Graft may call them; it must not rewrite their contracts.

| Surface | Lines | Notes |
| --- | --- | --- |
| Terminal close | `_ensure_terminal` 4773–4850; `_force_close` 4614–4673; `_close_intent` 5599+; `_real_close_sent` / `_promote_terminal` | Every exit still ends buy or decline. |
| Walls | `ORDER_AT` / `HARD_STOP` 31–32; Session `order_by` / `hard_stop` 4473–4474 | Episode timing. |
| `RepeatGuard` | class 535–558; Session binds at 4476 | Schema-reject / repeat send guard. |
| Schema / tool repair | `schema_problems` 953–956; `structural_args` 1277–1372; `prepare_call` 1413–1503 | Tool-arg repair path. |
| Roles | `candidate_roles` 672–740; `resolve_roles` 743–788; `seal_roles` 912–932; `assign_closing` 800–836; `_ask_roles` 4965+ | Schema-driven role discovery. |
| Bounds | `parse_bounds` 1771–1847; `Line.bounds` 516 | Numeric bound extraction feeding Line; do not rewrite parser. |
| Plan / drive shell | `default_plan` 3946–3987; Session `_plan` 5445–5597; `_ask_extract` / `_drive` / `_loop` | Orchestration shell; graft replaces *callees* of decide/ask/choose branches carefully. |
| After / ingest | `_after` 7832–7977 (+ reply/search note helpers it calls) | Observation ingest shell. |
| 429 handling | `_complete` 4889–4963 (esp. 4936–4954); `_LANE_ORDER` 55–65; client `rate_limit_retry_delay` 35–41 | On 429, sleep briefly and advance to next lane. |
| `_CALL_CAP = 40` | 66; `_capped` 4877–4878; `_enter_cap` 4880–4887 | Model-call ceiling; decide exempt from early hard-stop inside `_complete`. |
| 3 models | `CHEAP_MODEL` / `SONNET_MODEL` / `STRONG_MODEL` 21–23 → LIGHT/HEAVY/SPARE 24–26; `MODELS` / `CLIENTS` 48–53 | Exactly three one-line ids for test/submit swap. |
| Code stock + cap | `compact_row` `in_stock` / `within_cap` 2785–2794; `_decide_rows` passes `_affordable` 6904–6908; `guard_decide` 2893–2924 | Model must trust **code** booleans; do not invent stock/money in prompts only. |

Also leave alone unless a thin call-site edit is required: `_send`, cart/view/buy/decline wiring, `agent_main` 8828–8843, search paging machinery.

---

## 2. Choice REPLACE list (line ranges + call graph)

### 2.1 Named replace targets

| Symbol | Lines | Role today |
| --- | --- | --- |
| `compact_row` | 2750–2796 | Decide payload row; keep **code** `in_stock`/`within_cap` semantics even if body moves. |
| `_final_judge` | 5694–5736 | Spare-lane `"final"` model read (clash / missing / holds). |
| `_final_pass` | 5761–5810 | Pre-cart gate: reread, `decide_ok` veto, `_can_take`, optional `_final_judge`. |
| `_stop_question` | 6031–6045 | Pre-decline ask: `_pre_decline_question` or last-chance `_question`. |
| `_option_pair` | 6161–6209 | Best open trait + ≥2 sane values among `_acceptable`. |
| `_question` | 6217–6234 | Code-built “prefer A or B?”. |
| `_finalists` | 6310–6358 | Open queue seed from `_ranked` / aisle-needs-name-price score. |
| `_ranked` | 6427–6519 | Tiered pool → qualify/aisle-cover → aisle-first sort. |
| `_contradicts` | 6730–6742 | Negation / field / claim / slot clash. |
| `_qualifies` | 6786–6820 | Stock/qty/budget + product-noun kind + no contradiction. |
| `_hard_veto` | 6837–6845 | `_buy_veto_kind` or (contradiction while id ∉ `decide_ok`). |
| `_decide_rows` | 6891–6935 | Up to 12 `compact_row`s from `_ranked`, pad with drops. |
| `_best_soft` | 6959–6981 | Best `_soft_take` among `_ranked`. |
| `_normalize_decide` | 7088–7129 | Keep buy; ask/decline → override via `_best_verified` / rerun. |
| `_run_decider` | 7146–7264 | Rows → heavy decide → force-retry → spare; parse/guard/normalize. |
| `_decide_question` | 7302–7317 | Prefer `_question`; else cleaned model question. |
| `_pre_decline_question` | 7319–7346 | Last-chance “would this near-miss work?”. |
| `_choose` | 7348–7396 | Honor decide buy/ask/decline; else walk `_ranked`; else `_best_soft`. |

Supporting choice-adjacent (same graft neighborhood; usually replace or thin-wrap):

| Symbol | Lines | Notes |
| --- | --- | --- |
| `_note_drop` | 6302–6303 | Drop telemetry counter. |
| `_aisle_ok` | 6305–6308 | Audience aisle veto. |
| `_soft_take` | 6847–6856 | Fit for decide/ask. |
| `_best_verified` | 6983–7016 | Soft + aisle + needs shown; decline/ask overrides. |
| `_buy_veto_kind` | 7018–7029 | `out_of_stock` / `over_cap` / `field_clash` / `contradiction`. |
| `_filter_rejections` | 7038–7056 | Drop model stock/money rejections code disproves. |
| `_closest_stocked` | 7058–7076 | Near-miss for pre-decline ask. |
| `_buy_from_prod` | 7078–7086 | Synthetic buy decide blob. |
| `_maybe_rerun_decide` | 7131–7144 | Extra opens + one more decide. |
| `_ensure_decided` | 7266–7300 | Once-per-line decide gate; fills `decide_ok` / decline_reasons / ask_events. |
| Module aisle/sanitize/parse/guard | `product_aisle` 2610–2622 … `guard_decide` 2893–2924 | Shared by rank/decide/ask. |
| Guides | `_GUIDE_FINAL` ~321–330; `_GUIDE_DECIDE` ~331–353 | Decide/final prompts. |

### 2.2 Call graph (current)

```text
Session._drive → _loop → _plan
  ├─ _queue_opens → _finalists → _ranked
  │                 └─ _choose (seed id)
  ├─ _ensure_decided → _run_decider
  │     ├─ _decide_rows → _ranked / compact_row / _note_drop*
  │     ├─ parse_decide → guard_decide → _filter_rejections
  │     ├─ _buy_veto_kind (on buy)
  │     └─ _normalize_decide
  │           ├─ _option_pair / _best_verified / _maybe_rerun_decide
  │           └─ decline_overrides++
  ├─ _decide_question → _question → _option_pair → _acceptable → _soft_take
  │                                      ├─ _hard_veto → _buy_veto_kind / _contradicts
  │                                      └─ _qualifies → _contradicts
  ├─ _choose → (line.decide) | _ranked walk | _best_soft
  ├─ _final_pass → _final_judge / _can_take / decide_ok veto / _queue_extra_opens
  └─ _ready_to_decline → _may_decline / _choose
        └─ _stop_question → _pre_decline_question | _question
              └─ else _decline_intent

Also: _mark_endgame / _ensure_terminal / _force_close / _close_intent
      call _ensure_decided + _choose. _relax_asked → _best_verified / _best_soft.
```

Decide / override chain detail:

```text
_run_decider
  rows = _decide_rows → compact_row(..., within_cap=_affordable)
  heavy (_complete "decide") → [force-retry heavy+spare] → spare
  accept:
    parse_decide → guard_decide(seen, stocked, affordable, want_qty)
    _filter_rejections
    on buy: _buy_veto_kind → exclude + maybe rerun
    _normalize_decide:
      buy → keep
      ask → need _option_pair else _best_verified override / rerun / keep ask
      decline → _best_verified override / rerun / keep decline
```

---

## 3. `no_fit` drops and other drop reasons

`_note_drop(reason)` (6302–6303) increments `session.drop_reasons[reason]`.

| Reason | Where it fires | Meaning |
| --- | --- | --- |
| `"no_fit"` | `_ranked` 6464 — row fails `_qualifies` **and** fails (`aisle_covers` ∧ `_aisle_ok`) | Word/kind/aisle filter miss (noun + contradiction path via `_qualifies`). |
| `"no_fit"` | `_decide_rows` pad 6929 — pool pad when not qualify and not aisle_covers | Same semantic for pad path. |
| `"stock_or_cap"` | `_decide_rows` pad 6921 | `prod.stock is False` **or** not `_affordable`. |
| `"aisle_audience"` | `_decide_rows` pad 6924 | `not _aisle_ok` (audience token in aisle absent from request). |

No other `_note_drop` call sites exist today. Related (not `drop_reasons`): `_log_veto` → `veto_counts` + `print("veto", …)`; `print("decline_override", …)`; `print("decide_rerun", …)`.

`_qualifies` word filters that feed `"no_fit"` when aisle rescue also fails: core product noun in listing text, `names_the_kind`, not `_other_kind`, multi-word title cover when ≥2 stated item words, then `_contradicts` / `requirement_status != "no"`, plus stock/qty/budget gates at the top of `_qualifies`.

---

## 4. Session state fields used by choice

### 4.1 Session fields

| Field | Init | Choice use |
| --- | --- | --- |
| `decide_ok` | 4513 `set[str]` | Trusted buy ids; `_final_pass` short-circuit; `_hard_veto` exception; filled by `_ensure_decided` / ask-skip / `_relax_asked`. |
| `lines` | 4481 | All ranking/decide/choose/ask/decline loops. |
| `calls` | 4511 | Incremented in `_complete`; emitted in `episode_stats`. |
| `lane_calls` | 4515 | Per light/heavy/spare. |
| `opens` (on **Line**) | via `_queue_opens` / `_queue_extra_opens` | Gate `_ensure_decided` (`open_at < len(opens)` blocks); finalists seed. |
| `plan` | 4480 (`budget`, `in_stock_only`, `pick`, `message_cap`) | Afford tiers, cheap bias, ask caps. |
| `seen` / `strict` | 4477 / 4510 | Guard decide / strict_ok. |
| `decline_reasons` / `decline_overrides` | 4514 / 4517 | Stats + override path. |
| `ask_events` / `asks_sent` / `question_props` | 4516 / 4487 / 4518 | Ask telemetry / caps. |
| `decide_runs` / `decide_reruns` | 4519 / 4522 | Decider telemetry. |
| `veto_counts` / `drop_reasons` | 4520 / 4521 | Veto/drop telemetry. |
| `judged` / `clashes` | 4494–4495 | `_final_judge` outcomes. |
| `order_by` / `hard_stop` / `endgame` / `timed_out` | walls | Time / lane timeout. |
| `query` | ctor | Request text for aisle/qualify/decide payload. |

### 4.2 Line fields choice reads/writes

`pool`, `paging_done`, `opens`, `open_at`, `opens_ready`, `compares`, `chosen`, `held`, `blocked`, `asked`, `option_values`, `last_keys`, `final_ids`, `decide`, `decide_done`, `decide_fallback`, `decide_exclude`, `decide_rerun`, `musts` / `hard_musts` / `prefs` / `bounds`, `qty`, `category`, `label` / `base_query`, plus dynamic `_await_opens` / `_force_retry`.

---

## 5. Decline / unfinished / buy paths + audit hook

### 5.1 Buy path

```text
_plan: paging+opens done → _ensure_decided → _choose → line.chosen
  → _final_pass (decide_ok short path OR _can_take + _final_judge)
  → cart add → … → _ready_to_buy → buy tool
Endgame: _choose again; if any held → buy.
```

### 5.2 Decline path

```text
_plan / endgame:
  _ready_to_decline → _may_decline + (_choose is None for some line | budget impossible | empty)
  → _stop_question (pre_decline or last trait ask)
  → else _decline_intent (refuse / finish-stop)
Terminal fallback: _ensure_terminal → _force_close still buy-or-decline.
```

Decide-side decline (model said decline): `_normalize_decide` may override to buy via `_best_verified`; else `_choose` returns `None` for action `decline`, feeding readiness above. `_ensure_decided` tallies `decline_reasons`.

### 5.3 Unfinished / fallback path

| Case | Behavior |
| --- | --- |
| Decide model silent / parse fail | `line.decide_fallback=True`; `_choose` walks `_ranked` (not a decline override). |
| Decide ask without usable question | `_plan` may coerce `_best_soft` → synthetic buy + `decide_ok`. |
| `decide_ok` later hard-vetoed in `_final_pass` | Discard trust, exclude, optional rerun + extra opens; `chosen=None`. |
| Time/cap walls | `_enter_cap` / endgame; still forced through terminal buy-or-decline. |

### 5.4 Where audit would hook (before decline)

Wren Mend runs `audit()` / `late_review()` before giving up on fits; v0 has no audit lane today.

**Suggested insertion point (map only):** immediately **before** `_decline_intent` is returned — i.e. after `_ready_to_decline()` / endgame `_may_decline()` are true and after `_stop_question()` returns `None`, and also before `_force_close` refuse. That is the last moment where an audit pass could:

1. reopen / re-rank candidates (`_queue_extra_opens` / refresh `decide`),
2. promote a verified buy into `decide_ok` + `_choose`,
3. only then allow decline if still no fit.

Do **not** hook inside `_normalize_decide` alone: that path can still ask or override to buy without being a terminal decline. Terminal audit belongs at the stop gate in `_plan` (~5576–5593) and the force-close refuse branch.

---

## 6. Suggested deletion vs keep after Wren-style graft

Legend: **DELETE** = remove body / replace with Wren graft; **KEEP** = retain; **THIN** = keep symbol as adapter to new logic or preserve code flags only.

| Function | After graft | Rationale |
| --- | --- | --- |
| `_ranked` | DELETE | Wren brings its own ranking / fit marks. |
| `_qualifies` | DELETE | Replaced by Wren fit/must checks. |
| `_finalists` | DELETE | Open seeding moves with new ranker. |
| `_decide_rows` | DELETE | Wren audit/decide row builder replaces. |
| `compact_row` | THIN / KEEP flags | May rebuild shape, but **keep** code `in_stock` + `within_cap`. |
| `_normalize_decide` | DELETE | Wren override/review policy replaces. |
| `_run_decider` | DELETE | Wren choose/audit model path replaces. |
| `_choose` | DELETE (or THIN wrapper) | Core pick API may keep name for `_plan` call sites. |
| `_best_soft` | DELETE | Soft fallback replaced by Wren fill/hold. |
| `_final_judge` | DELETE or THIN | Wren `audit` / judges supersede spare “final” read; if kept, only as optional spare check. |
| `_final_pass` | THIN | Keep cart gate + stock/cap veto; swap internals to Wren confirmation. |
| `_hard_veto` | DELETE | Fold into Wren drop / sold-out / clash. |
| `_contradicts` | DELETE | Wren contradiction / marks replace. |
| `_option_pair` | DELETE | Wren ask-first / trait ask replaces. |
| `_question` | DELETE | Same. |
| `_pre_decline_question` | DELETE | Wren quiet_decline / decline_hold policy replaces. |
| `_decide_question` | DELETE | Same. |
| `_stop_question` | THIN | Keep call site before decline; body may call new pre-stop ask. |
| `_note_drop` | KEEP | Stats counter; remap reason strings if needed. |
| `_soft_take` / `_best_verified` / `_buy_veto_kind` / `_filter_rejections` / `_closest_stocked` / `_buy_from_prod` / `_maybe_rerun_decide` / `_ensure_decided` | DELETE | Decide stack companions; `_ensure_decided` call sites in `_plan` need a Wren equivalent. |
| `_aisle_ok` / aisle module helpers | DELETE or KEEP if Wren still uses aisle text | Optional. |
| Shell §1 surfaces | KEEP | Untouchable. |
| `_plan` / `_after` / `_complete` | KEEP | Call-site edits only. |
| `_may_decline` / `_ready_to_decline` / `_decline_intent` | THIN / KEEP | Decline readiness shell; Wren decline_hold may wrap them. |

---

## 7. `episode_stats` fields that must keep working

Printed once at end of `Session.run` (4713–4730):

```text
print("episode_stats", {
  "calls", "lane_calls", "asks", "ask_events",
  "decline_reasons", "decline_overrides", "question_props",
  "decide_runs", "decide_reruns", "veto_counts", "drop_reasons",
  "decide_ok",  # len(self.decide_ok)
})
```

| Key | Source | Must remain |
| --- | --- | --- |
| `calls` | `self.calls` | Total model posts (`_complete`). |
| `lane_calls` | `self.lane_calls` | Per light/heavy/spare. |
| `asks` | `self.asks_sent` | Ask tool sends. |
| `ask_events` | `self.ask_events` | Decide action==ask events. |
| `decline_reasons` | `self.decline_reasons` | Counts by decline kind. |
| `decline_overrides` | `self.decline_overrides` | Ask/decline → buy overrides. |
| `question_props` | `self.question_props` | Prop labels / `pre_decline`. |
| `decide_runs` | `self.decide_runs` | Decider model invocations. |
| `decide_reruns` | `self.decide_reruns` | Extra decide passes. |
| `veto_counts` | `self.veto_counts` | `_log_veto` kinds. |
| `drop_reasons` | `self.drop_reasons` | `_note_drop` keys (`no_fit` / `stock_or_cap` / `aisle_audience` today). |
| `decide_ok` | `len(self.decide_ok)` | Trusted buy listing count. |

Graft may change **how** counters are incremented, but the print **shape** and keys above must keep working unless intentionally versioned.

---

## 8. Quick boundary checklist

- **Replace:** §2 choice methods + decide/ask module helpers/guides.
- **Keep:** §1 shell; code-authored stock/cap flags; three models; `_CALL_CAP`; walls; 429 lanes; `episode_stats` shape.
- **Audit hook:** before terminal decline (`_decline_intent` / force-close refuse), after stop-question fails.
- **This mapping commit:** adds `V0_CHOICE_SURFACE.md` only; does not edit `oro_v0_core.py`.
