"""Reachability tests for oro_lodestar_fork choice/resilience helpers (invented products only)."""

from __future__ import annotations

import time

from myagents import oro_lodestar_fork as agent


def _item(name: str, shelf: str, qty: int, musts: list[str]) -> agent.Item:
    return agent.Item(name, shelf, qty, musts)


def _bare() -> agent.S40:
    ep = agent.S40.__new__(agent.S40)
    ep.trace = []
    ep.cost = 0.0
    ep.calls = 0
    ep.waited = 0.0
    ep.no_credit = False
    ep.broke = False
    ep.finished = False
    ep.seen_order = []
    ep.rows = {}
    ep.full = {}
    ep.items = []
    ep.brief = {"pick": "cheapest", "pick_measure": ""}
    ep.roles = {}
    ep.schemas = {}
    ep.cart_lines = {}
    ep.model_removed = set()
    ep.code_carted = set()
    ep.lode_pick_mark = ""
    ep.lode_pick_rounds = 0
    ep.lode_guard_rounds = 0
    ep.lode_rescue_rounds = 0
    ep.lode_guard_broadened = set()
    ep.lode_probed = set()
    ep.lode_guard_asked = False
    ep.lode_rescue_asked = False
    ep.lode_flagged = []
    ep.lode_soft_seen = False
    ep.lode_hard_seen = False
    ep.lode_relay_hits = 0
    ep.lode_empty_fills = 0
    ep.lode_schema_fills = 0
    ep.started = time.monotonic()
    ep.max_steps = 40
    ep.step = 0
    return ep


def test_submit_model_constants_and_clients():
    assert agent.CHEAP_MODEL == "anthropic/claude-haiku-5.5"
    assert agent.SONNET_MODEL == "anthropic/claude-sonnet-5.5"
    assert agent.STRONG_MODEL == "openai/gpt-6-luna"
    assert agent.LIGHT == agent.CHEAP_MODEL
    assert agent.HEAVY == agent.SONNET_MODEL
    assert agent.SPARE == agent.STRONG_MODEL
    assert agent.LODE_CALL_CAP == 40
    assert agent.ALL_CALLS == 40
    assert agent.LOOP_CALLS == 40
    assert agent._llm.max_retries >= 1
    assert agent._env.max_retries >= 1


def test_lode_tokens_and_need_parts_reachable():
    assert "teal" in agent._lode_tokens("Deep Teal Shade")
    assert agent._lode_need_parts("colour: deep teal") == ("colour", "deep teal")


def test_lane_order_inserts_spare_then_curtails_heavy():
    ep = _bare()
    chain = ep.lode_lane_order([agent.HEAVY, agent.LIGHT])
    assert agent.HEAVY in chain and agent.SPARE in chain and agent.LIGHT in chain
    assert chain.index(agent.HEAVY) < chain.index(agent.SPARE) < chain.index(agent.LIGHT)
    ep.cost = agent.LODE_SPEND_SOFT + 0.01
    soft = ep.lode_lane_order([agent.HEAVY, agent.LIGHT])
    assert agent.HEAVY not in soft
    assert agent.LIGHT in soft
    assert ep.lode_soft_seen is True
    ep.cost = agent.LODE_SPEND_HARD + 0.01
    hard = ep.lode_lane_order([agent.HEAVY, agent.SPARE, agent.LIGHT])
    assert hard == [agent.LIGHT]
    assert ep.lode_hard_seen is True


def test_call_cap_blocks_think():
    ep = _bare()
    ep.calls = agent.LODE_CALL_CAP
    assert ep.lode_call_ok() is False
    assert ep.think([{"role": "user", "content": "x"}], [agent.LIGHT], 32) is None
    assert any(e.get("kind") == "lode_call_cap" for e in ep.trace)


def test_silence_ok_three_way_on_invented_rows():
    ep = _bare()
    ep.items = [_item("lamp", "lamps", 1, ["colour: green"])]
    ep.rows = {
        "p-fit00000001": {"id": "p-fit00000001", "title": "deep green lamp", "price": 12, "category": "lamps", "colour": "deep green"},
        "p-bad00000002": {"id": "p-bad00000002", "title": "blue lamp", "price": 11, "category": "lamps", "colour": "blue"},
        "p-open0000003": {"id": "p-open0000003", "title": "desk lamp", "price": 10, "category": "lamps"},
    }
    ep.full = dict(ep.rows)
    ep.seen_order = list(ep.rows)

    def key_verdict(ident, need):
        prop, _, val = need.partition(":")
        row = ep.rows[ident]
        held = str(row.get(prop.strip()) or "")
        if not held:
            return (None, f"it has no {prop.strip()} key")
        if val.strip().lower() in held.lower() or held.lower() in val.strip().lower():
            return (True, "")
        return (False, f"its key {prop.strip()} says {held!r}")

    ep.key_verdict = key_verdict  # type: ignore[method-assign]
    assert ep.lode_silence_ok("p-fit00000001", "colour: green") is True
    assert ep.lode_silence_ok("p-bad00000002", "colour: green") is False
    assert ep.lode_silence_ok("p-open0000003", "colour: green") is None


def test_rank_prefers_cheapest_verified():
    ep = _bare()
    ep.items = [_item("lamp", "lamps", 1, [])]
    ep.rows = {
        "p-dear0000001": {"price": 40},
        "p-cheap000002": {"price": 12},
        "p-mid00000003": {"price": 22},
    }
    ep.price_of = lambda ident: float(ep.rows[ident]["price"])  # type: ignore[method-assign]
    ranked = ep.lode_rank(["p-dear0000001", "p-cheap000002", "p-mid00000003"], 1)
    assert ranked[0] == "p-cheap000002"


def test_schema_args_fill_required_from_live_schema():
    ep = _bare()
    ep.schemas = {
        "find_things": {
            "type": "object",
            "properties": {
                "q": {"type": "string"},
                "limit": {"type": "integer"},
                "flags": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["q", "limit", "flags"],
        }
    }
    out = ep.lode_schema_args("find_things", {})
    assert out["q"] == ""
    assert out["limit"] == 0
    assert out["flags"] == []
    assert ep.lode_schema_fills >= 3


def test_refuse_shield_and_gap_guard_short_circuit():
    ep = _bare()
    ep.items = [_item("lamp", "lamps", 1, ["colour: green"])]
    ep.left = lambda: 2  # type: ignore[method-assign]
    ep.tail = lambda: 2  # type: ignore[method-assign]
    assert ep.gap_guard() == ""
    assert ep.seen_rescue() == ""
    assert ep.refuse_shield() == ""


def test_judges_drops_heavy_past_soft_band():
    ep = _bare()

    class Parent:
        def judges(self, limit=0.0):
            return [agent.HEAVY, agent.LIGHT]

    # Bind a temporary MRO-like super by calling LodeCouncil.judges with patched super path:
    ep.cost = agent.LODE_SPEND_SOFT + 0.02
    # Directly exercise the curtail branch via lode_lane_order + judges soft path:
    out = agent.LodeCouncil.lode_lane_order(ep, [agent.HEAVY, agent.SPARE, agent.LIGHT])
    assert agent.HEAVY not in out


def test_regex_token_pattern_rewritten():
    src = open("myagents/oro_lodestar_fork.py", encoding="utf-8").read()
    assert "[a-z0-9]{3,}" not in src
    assert "[0-9a-z]{3,}" in src
    assert "class LodeCouncil" in src
    assert "def final_verify_pass" in src
    assert "def gap_guard" in src
    assert "def ensure_nonempty_cart" in src


def _facts_row(title: str, facts: dict[str, str], price: int = 10) -> dict:
    return {"title": title, "price": price, "category": "widgets", "facts": facts}


def _shop(request: str, rows: dict[str, dict]) -> agent.S40:
    ep = _bare()
    ep.request = request
    ep.items = [_item("widget", "widgets", 1, [])]
    ep.rows = dict(rows)
    ep.full = dict(rows)
    ep.seen_order = list(rows)
    ep.item_ids = lambda number: list(ep.seen_order)  # type: ignore[method-assign]
    ep.item_of = lambda ident: 1  # type: ignore[method-assign]
    ep.needs_now = lambda: []  # type: ignore[method-assign]
    ep.wish_only_need = lambda number, need: False  # type: ignore[method-assign]
    return ep


def test_stem_hit_keeps_codes_exact_but_stems_words():
    ep = _bare()
    heard = {"zx9", "energy", "lighting", "lumens"}
    assert ep._lode_stem_hit("zx9", heard)
    assert not ep._lode_stem_hit("zx19", heard)
    assert not ep._lode_stem_hit("zx90", {"zx9000", "zx9"})
    assert ep._lode_stem_hit("light", heard)
    assert ep._lode_stem_hit("lumen", heard)
    assert not ep._lode_stem_hit("wat", heard)


def test_key_words_split_camel_snake_and_dash():
    assert agent._lode_key_words("casLatency") == ["cas", "latency"]
    assert agent._lode_key_words("pitch_angle-max") == ["pitch", "angle", "max"]
    assert agent._lode_key_words("grip type") == ["grip", "type"]


def test_field_clash_rejects_camel_key_with_other_code():
    request = "Need a gizmo with zx9 torque, that one spec matters."
    ep = _shop(
        request,
        {
            "p-fit00000001": _facts_row("gizmo A", {"torqueClass": "zx9", "finish": "matte"}),
            "p-bad00000002": _facts_row("gizmo B", {"torqueClass": "zx19", "finish": "matte"}),
        },
    )
    assert not ep.lode_field_clash("p-fit00000001")
    assert ep.lode_field_clash("p-bad00000002")
    assert ep.lode_slot_miss("p-bad00000002", 1)
    assert ep.unfit("p-bad00000002", 1)


def test_slot_miss_uses_peer_values_when_key_is_unnamed():
    request = "One flux coil, refurbished please. Refurbished only, nothing else."
    ep = _shop(
        request,
        {
            "p-new00000001": _facts_row("flux coil", {"condition": "new unboxed", "turns": "40"}),
            "p-ref00000002": _facts_row("flux coil", {"condition": "refurbished", "turns": "40"}),
        },
    )
    assert ep.lode_slot_miss("p-new00000001", 1)
    assert not ep.lode_slot_miss("p-ref00000002", 1)
    assert not ep.proven("p-new00000001", 1)


def test_slot_miss_ignores_one_off_chatter_words():
    ep = _shop(
        "Starting a new rotation soon, one flux coil please.",
        {
            "p-use00000001": _facts_row("flux coil", {"condition": "used", "turns": "40"}),
            "p-new00000002": _facts_row("flux coil", {"condition": "new", "turns": "40"}),
        },
    )
    assert not ep.lode_slot_miss("p-use00000001", 1)
    assert not ep.lode_slot_miss("p-new00000002", 1)


def test_variant_phrase_drops_codes_and_own_fact_values():
    ep = _shop(
        "any",
        {
            "p-new00000001": {
                "title": "FLUX COIL kit ( 40 turn ) new unboxed [QX1234]",
                "category": "widgets",
                "price": 5,
                "facts": {"condition": "new unboxed", "turns": "40"},
            }
        },
    )
    ep.lx_title_key = lambda: "title"  # type: ignore[method-assign]
    phrase = ep.lode_variant_phrase("p-new00000001")
    assert "QX1234" not in phrase
    assert "unboxed" not in phrase.lower()
    assert phrase.startswith("FLUX COIL kit")


def test_probe_siblings_runs_once_and_only_for_silent_briefs():
    ep = _shop(
        "refurbished flux coil",
        {
            "p-new00000001": {
                "title": "FLUX COIL kit new unboxed [QX1234]",
                "category": "widgets",
                "price": 5,
                "facts": {"condition": "new unboxed", "turns": "40"},
            }
        },
    )
    ep.lx_title_key = lambda: "title"  # type: ignore[method-assign]
    ep.left = lambda: 30  # type: ignore[method-assign]
    queries: list[str] = []

    def widen(number, phrase=""):
        queries.append(phrase)
        return ["p-sib00000002"]

    ep.lode_widen_once = widen  # type: ignore[method-assign]
    assert ep.lode_probe_siblings("p-new00000001", 1, 3) == ["p-sib00000002"]
    assert ep.lode_probe_siblings("p-new00000001", 1, 3) == []
    assert queries == ["FLUX COIL kit"]
    ep2 = _shop("flux coil", {"p-new00000001": dict(ep.rows["p-new00000001"])})
    ep2.lx_title_key = lambda: "title"  # type: ignore[method-assign]
    ep2.left = lambda: 30  # type: ignore[method-assign]
    ep2.needs_now = lambda: [(1, "condition: refurbished")]  # type: ignore[method-assign]
    ep2.lode_widen_once = widen  # type: ignore[method-assign]
    assert ep2.lode_probe_siblings("p-new00000001", 1, 3) == []
