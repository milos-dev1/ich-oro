"""Tests for the v0 core shopping agent."""

from __future__ import annotations

import json
import re
import time

from myagents import oro_v0_core as agent


def _product(pid: str, **fields: object) -> agent.Product:
    prod = agent.Product(pid)
    prod.price = fields.pop("price", None)  # type: ignore[assignment]
    prod.stock = True
    for key, value in fields.items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            prod.numbers[key] = float(value)
            continue
        text = str(value)
        prod.shorts[key] = text
        prod.texts.append(text)
        prod.tokens |= agent.tokens(text)
    if prod.price is not None:
        prod.numbers.setdefault("price", float(prod.price))
    return prod


def _line(label: str, musts: list[str] | None = None) -> agent.Line:
    line = agent.Line(label, musts or [], 1, [label])
    return line


def test_clients_retries_and_wall():
    assert agent.CHEAP_MODEL == "anthropic/claude-haiku-5.5"
    assert agent.SONNET_MODEL == "anthropic/claude-sonnet-5.5"
    assert agent.STRONG_MODEL == "openai/gpt-6-luna"
    assert agent.LIGHT_CLIENT.max_retries >= 1
    assert agent.HEAVY_CLIENT.max_retries >= 1
    assert agent.SPARE_CLIENT.max_retries >= 2
    assert agent.LIGHT_CLIENT.timeout == 40
    assert agent.ORDER_AT == 220.0
    assert agent.HARD_STOP == 268.0
    assert agent.model_room(10, agent.CHEAP_TIMEOUT, closing=False)
    assert agent.model_room(agent.ORDER_AT, agent.CHEAP_TIMEOUT, closing=False) is False
    assert agent.model_room(agent.ORDER_AT, agent.STRONG_TIMEOUT, closing=True)
    assert agent.model_room(agent.HARD_STOP - 5, agent.CHEAP_TIMEOUT, closing=True) is False
    assert agent.ORDER_AT + 2 * agent.CHEAP_TIMEOUT > agent.ORDER_AT
    assert agent.CHEAP_TIMEOUT + agent.STRONG_TIMEOUT < agent.HARD_STOP - agent.ORDER_AT + agent.CHEAP_TIMEOUT


def test_symbolic_caps_and_floors_compare_as_numbers():
    caps = agent.parse_bounds("price <= 40 and width < 12")
    assert any(item.kind == "max" and item.number == 40 and not item.strict for item in caps)
    assert any(item.kind == "max" and item.number == 12 and item.strict for item in caps)
    over = agent.parse_bounds("weight must not exceed 8")
    assert any(item.kind == "max" and item.number == 8 for item in over)
    not_over = agent.parse_bounds("not over 15")
    assert any(item.kind == "max" and item.number == 15 for item in not_over)
    keyed = agent.parse_bounds("price_max 25 and size_min 16")
    assert any(item.kind == "max" and item.number == 25 and item.prop == "" for item in keyed)
    assert any(item.kind == "min" and item.number == 16 and "size" in item.prop for item in keyed)
    floor = agent.parse_bounds("need 16 oz or larger")
    assert any(item.kind == "min" and item.number == 16 for item in floor)
    cheap = _product("p-aaaaaaaaaaaa", price=20, width=10)
    dear = _product("p-bbbbbbbbbbbb", price=40, width=10)
    wide = _product("p-cccccccccccc", price=20, width=14)
    price_cap = agent.Bound("max", 30)
    width_cap = agent.Bound("max", 12, "width", strict=True)
    assert agent.bound_status(cheap, price_cap) == "yes"
    assert agent.bound_status(dear, price_cap) == "no"
    assert agent.bound_status(cheap, width_cap) == "yes"
    assert agent.bound_status(wide, width_cap) == "no"
    larger = agent.Bound("min", 16, "size")
    small = _product("p-dddddddddddd", price=10, size=12)
    big = _product("p-eeeeeeeeeeee", price=10, size=18)
    assert agent.bound_status(small, larger) == "no"
    assert agent.bound_status(big, larger) == "yes"
    assert agent.bound_kind("<= 4") == "max"
    assert agent.bound_kind("or larger 3") is None or agent.bound_kind("3 or larger") == "min"


def test_false_availability_blocks_and_other_flags_do_not():
    assert agent.record_says_unbuyable({"in_stock": False, "featured": True})
    assert agent.record_says_unbuyable({"available": 0})
    assert agent.record_says_unbuyable({"inventory": "no"})
    assert agent.record_says_unbuyable({"featured": False, "on_sale": False}) is False
    assert agent.looks_unbuyable("sold out yesterday")
    assert agent.looks_unbuyable("in_stock: False")
    assert agent.looks_unbuyable("ready to ship") is False


def test_queries_keep_the_product_noun_and_lead_with_the_specific_wording():
    options = agent.query_options("ceramic mug", ["blue"])
    assert options[0].split()[0] == "blue"
    assert options[0].endswith("mug") or "mug" in options[0].split()
    assert all("mug" in option.split() for option in options[:3])
    nxt = agent.follow_up_query("ceramic mug", [options[0]], ["blue"])
    assert nxt is not None
    assert "mug" in nxt.split()
    assert nxt != options[0]
    assert agent.follow_up_query("mug", ["mug"], []) == "kitchenware"
    assert agent.follow_up_query("gizmo", ["gizmo"], []) is None
    assert agent.keep_paging(False, "tok")
    assert agent.keep_paging(True, "tok") is False
    assert agent.keep_paging(False, "") is False
    assert agent.keep_paging(False, None) is False


def test_unverified_requirement_fails_and_a_shown_one_passes():
    line = _line("ceramic mug", ["color: blue"])
    shown = _product("p-aaaaaaaaaaaa", price=10, color="blue", title="ceramic mug")
    hidden = _product("p-bbbbbbbbbbbb", price=8, title="ceramic mug")
    other = _product("p-cccccccccccc", price=9, color="red", title="ceramic mug")
    assert agent.requirement_status(shown, line) == "yes"
    assert agent.requirement_status(hidden, line) == "unsure"
    assert agent.requirement_status(other, line) == "no"
    plain = _line("ceramic mug")
    assert agent.requirement_status(hidden, plain) == "yes"


def test_cut_json_recovers_the_product_phrase():
    raw = '{"item": "linen napkin", "attributes": ['
    recovered = agent.recover_cut_json(raw)
    assert recovered is not None
    assert recovered["item"] == "linen napkin"
    assert agent.recover_cut_json("no object here") is None
    parsed = agent.parse_extract(recovered, "please find a linen napkin")
    assert "napkin" in parsed["item"]


def test_string_rows_and_cursor_token():
    row = agent.pair_row("id: p-aaaabbbbcccc | price: 10 | name: cup")
    assert row is not None
    assert agent.row_id(row) == "p-aaaabbbbcccc"
    obs = {
        "count_count": 2,
        "further": "tok",
        "title_line": "a long label with spaces",
        "listings_set": [{"id": "p-aaaabbbbcccc", "price": 10, "name": "cup"}],
    }
    assert agent.cursor_value(obs) == ("tok", True)
    assert agent.shallow_rows(obs)[0]["id"] == "p-aaaabbbbcccc"


def test_closing_pair_and_schema_guard():
    tool = agent.Tool(
        "finish",
        "End the visit.",
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["choice"],
            "properties": {"choice": {"type": "string", "enum": ["commit", "halt"]}},
        },
    )
    param = tool.params["choice"]
    assert agent.finish_meaning("commit", tool, param) == "buy"
    assert agent.finish_meaning("halt", tool, param) == "stop"
    prepared = agent.prepare_call(tool, {"choice": "nope"}, {"op": "buy", "mode": "commit"}, set())
    assert prepared == {"choice": "commit"}
    rejected = agent.prepare_call(tool, {"choice": ""}, {"op": "buy"}, set())
    assert rejected is None or rejected.get("choice") in ("commit", "halt")


def test_question_uses_listing_values_not_field_names():
    problem = {
        "environment": {
            "binding": {"episode_id": "e"},
            "policy_view": {
                "query": "I am looking for a mug",
                "max_steps": 12,
                "tools": [
                    {
                        "name": "s",
                        "description": "Search by words.",
                        "parameters": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["q"],
                            "properties": {"q": {"type": "string", "minLength": 1, "maxLength": 80}},
                        },
                    },
                    {
                        "name": "a",
                        "description": "Send a message to the shopper and read the reply.",
                        "parameters": {
                            "type": "object",
                            "additionalProperties": False,
                            "required": ["words"],
                            "properties": {"words": {"type": "string", "minLength": 1, "maxLength": 400}},
                        },
                    },
                ],
            },
        }
    }
    session = agent.Session(problem)
    line = agent.Line("mug", [], 1, ["mug"])
    blue = _product("p-aaaaaaaaaaaa", price=10, hue="blue", title="mug")
    red = _product("p-bbbbbbbbbbbb", price=12, hue="red", title="mug")
    blue.from_search = True
    red.from_search = True
    line.pool = {blue.id: blue, red.id: red}
    line.paging_done = True
    session.lines = [line]
    session.attributes = []
    options = session._option_values(line)
    assert options == ["blue", "red"] or set(options) == {"blue", "red"}
    question = session._question(line)
    assert question is not None
    assert "hue" not in question.lower()
    assert "blue" in question and "red" in question
    line.option_values = ["blue", "red"]
    session._note_reply(line, {"reply": "blue please"})
    assert any("blue" in must for must in line.musts)


def test_a_partial_basket_is_not_ready():
    problem = {
        "environment": {
            "binding": {},
            "policy_view": {"query": "two items", "max_steps": 12, "tools": []},
        }
    }
    session = agent.Session(problem)
    first = _line("mug")
    second = _line("bowl")
    mug = _product("p-aaaaaaaaaaaa", price=10, title="mug")
    mug.from_search = True
    first.pool = {mug.id: mug}
    first.chosen = mug
    first.phrasing_tried = ["mug", "ceramic mug"]
    second.phrasing_tried = ["bowl", "glass bowl"]
    session.lines = [first, second]
    assert session._basket_ready() is False
    assert session._confirmed(first)
    assert session._confirmed(second) is False
    assert session._may_decline() is True


def test_agent_file_avoids_suite_tool_words():
    text = open(agent.__file__, encoding="utf-8").read().lower()
    banned = (
        "abstain allowance bag beside conclude contrast datasheet examine finalize "
        "glimpse goods hunt lookup pack particulars rummage seek settle specs stash "
        "trolley weigh withdraw"
    ).split()
    for word in banned:
        assert re.search(rf"\b{word}\b", text) is None


def test_repeat_guard_blocks_a_rejected_call():
    guard = agent.RepeatGuard()
    args = {"q": "mug"}
    assert guard.allow("s", args)
    guard.observe("s", args, {"error": "invalid_arguments"})
    assert guard.allow("s", args) is False
    assert guard.allow("s", {"q": "bowl"})


def test_extract_fallback_skips_the_process_sentence():
    raw = (
        "Up in Leeds it is chucking it down. "
        "The steps say to send a message when stock is gone. "
        "I am looking for a linen napkin. "
        "Cap is 9000 pennies."
    )
    extracted = agent.fallback_extract(raw)
    assert extracted["item"] == "linen napkin"
    assert extracted["budget"] == 9000
    assert json.dumps(agent.build_queries("brass hinge", ["narrow"]))
    queries = agent.build_queries("brass hinge", ["narrow"])
    assert queries
    assert all("hinge" in query.split() for query in queries)
    assert queries[0].startswith("narrow")


def test_alternate_wording_and_a_second_page():
    options = agent.query_options("notebook", [], "laptop")
    assert options[0] == "notebook"
    assert "laptop" in options
    assert agent.page_further(1, "tok")
    assert agent.page_further(2, "tok")
    assert agent.page_further(3, "tok") is False
    assert agent.page_further(1, None) is False


def test_shopper_text_drops_internal_names():
    spoken = agent.shopper_text("please open trolley_contents for p-abcdef012345 now")
    assert "trolley_contents" not in spoken
    assert "p-abcdef012345" not in spoken
    assert "please" in spoken and "open" in spoken
    tool = agent.Tool(
        "ask",
        "Send words to the shopper.",
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["words"],
            "properties": {"words": {"type": "string", "minLength": 1, "maxLength": 400}},
        },
    )
    prepared = agent.prepare_call(
        tool,
        {"words": "check trolley_contents and p-abcdef012345"},
        {"op": "ask", "text": "check trolley_contents and p-abcdef012345"},
        set(),
    )
    assert prepared is not None
    assert "trolley_contents" not in prepared["words"]
    assert "p-" not in prepared["words"]


def test_empty_cart_declines_instead_of_submitting():
    problem = {
        "environment": {
            "binding": {},
            "policy_view": {
                "query": "a mug",
                "max_steps": 8,
                "tools": [
                    {
                        "name": "s",
                        "description": "Search by words.",
                        "parameters": {
                            "type": "object",
                            "properties": {"q": {"type": "string"}},
                            "required": ["q"],
                        },
                    },
                    {
                        "name": "pay",
                        "description": "Place the order.",
                        "parameters": {"type": "object", "properties": {}},
                    },
                    {
                        "name": "stop",
                        "description": "Decline the request.",
                        "parameters": {"type": "object", "properties": {}},
                    },
                ],
            },
        }
    }
    session = agent.Session(problem)
    session.roles["pay"] = "buy"
    session.roles["stop"] = "refuse"
    session._bind_pointers()
    assert session._cart_has_items() is False
    assert session._buy_intent() is None
    intent = session._close_intent()
    assert intent is not None
    assert intent["op"] == "decline"
    assert intent["tool"] == "stop"


def test_only_an_explicit_conflict_rejects_a_listing():
    problem = {
        "environment": {
            "binding": {},
            "policy_view": {"query": "mug", "max_steps": 8, "tools": []},
        }
    }
    session = agent.Session(problem)
    line = _line("mug")
    shown = _product("p-aaaaaaaaaaaa", price=10, title="mug")
    hidden = _product("p-bbbbbbbbbbbb", price=8, title="mug")
    other = _product("p-cccccccccccc", price=9, color="red", title="mug")
    sold = _product("p-dddddddddddd", price=7, title="mug")
    sold.stock = False
    for prod in (shown, hidden, other, sold):
        prod.from_search = True
    line.pool = {prod.id: prod for prod in (shown, hidden, other)}
    line.musts = ["color: blue"]
    line.hard_musts = ["color: blue"]
    shown.shorts["color"] = "blue"
    session.lines = [line]
    assert session._choose(line) is not None
    # A listing that shows the requirement comes first, then price.
    assert session._wants_cheap()
    assert session._choose(line).id == shown.id
    line.pool = {hidden.id: hidden}
    picked = session._choose(line)
    assert picked is not None and picked.id == hidden.id
    line.pool = {other.id: other}
    assert session._choose(line) is None
    line.musts = []
    line.hard_musts = []
    line.pool = {sold.id: sold}
    assert session._choose(line) is None


def test_a_relaxed_reply_drops_the_asked_preference():
    problem = {
        "environment": {
            "binding": {},
            "policy_view": {"query": "mug", "max_steps": 8, "tools": []},
        }
    }
    session = agent.Session(problem)
    line = _line("mug")
    line.option_values = ["blue", "red"]
    line.musts = ["blue"]
    line.prefs = ["blue"]
    line.hard_musts = []
    session._note_reply(line, {"reply": "any is fine"})
    assert "blue" not in line.musts
    assert "blue" not in line.prefs
    assert agent.reply_relaxes("it doesn't matter")
    assert agent.reply_relaxes("the blue one") is False
    assert agent._option_named("blue", "blue please")
    assert agent._option_named("red", "not red") is False


def test_schema_words_fill_a_ceiling_and_a_page_size():
    tool = agent.Tool(
        "s",
        "Find listings.",
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["q"],
            "properties": {
                "q": {"type": "string", "minLength": 1, "maxLength": 80},
                "row_first": {"type": "integer", "minimum": 0},
                "limit_bound": {"type": "integer", "minimum": 1, "maximum": 40},
                "cost_ceiling": {"type": "integer", "minimum": 0},
                "rank_by": {"type": "string", "enum": ["price_asc", "price_desc"]},
            },
        },
    )
    args = agent.fill_search(tool, {"text": "mug", "page": 1, "budget": 25, "cheap": True, "kind": "text"})
    assert args["q"]
    assert args["limit_bound"] == 40
    assert args["cost_ceiling"] == 25
    assert args["rank_by"] == "price_asc"


def test_parameterless_closers_come_from_the_description():
    pay = agent.Tool("p", "Place the order. The visit ends.", {"type": "object", "properties": {}})
    stop = agent.Tool("s", "Decline without ordering. The visit ends.", {"type": "object", "properties": {}})
    show = agent.Tool("v", "Show the basket and the total.", {"type": "object", "properties": {}})
    assert agent.zero_intent(pay) == "buy"
    assert agent.zero_intent(stop) == "stop"
    away = agent.Tool("w", "Walk away without buying anything. This ends the visit.", {"type": "object", "properties": {}})
    assert agent.zero_intent(away) == "stop"
    assert agent.zero_intent(show) is None
    roles = {pay.name: "zero", stop.name: "zero", show.name: "zero"}
    agent.label_zero_closers([pay, stop, show], roles)
    assert roles[pay.name] == "buy"
    assert roles[stop.name] == "refuse"
    assert roles[show.name] == "zero"


def test_an_add_without_a_named_listing_is_not_sent():
    tool = agent.Tool(
        "hold",
        "Hold a line.",
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["item_id"],
            "properties": {"item_id": {"type": "string", "minLength": 1}},
        },
    )
    seen = {"p-aaaaaaaaaaaa"}
    invented = agent.prepare_call(
        tool,
        {},
        {"op": "add", "lines": [{"id": "p-aaaaaaaaaaaa", "qty": 1}]},
        seen,
    )
    assert invented is None
    kept = agent.prepare_call(
        tool,
        {"item_id": "p-aaaaaaaaaaaa"},
        {"op": "add", "lines": [{"id": "p-aaaaaaaaaaaa", "qty": 1}]},
        seen,
    )
    assert kept == {"item_id": "p-aaaaaaaaaaaa"}


def test_a_stop_choice_overrides_a_purchase_choice():
    tool = agent.Tool(
        "end",
        "End the visit.",
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["choice"],
            "properties": {"choice": {"type": "string", "enum": ["commit", "pass"]}},
        },
    )
    prepared = agent.prepare_call(tool, {"choice": "commit"}, {"op": "decline", "mode": "pass"}, set())
    assert prepared == {"choice": "pass"}
    assert agent.empty_cart_note({"trouble_text": "BLANK_CART"})
    assert agent.empty_cart_note({"trouble": "EMPTY"})


def test_revealed_money_cap_and_blank_close():
    assert agent.revealed_cap({"note": "the limit is 14993... pennies"}) == 14993
    assert agent.revealed_cap({"note": "stay under 482 cents"}) == 482
    assert agent.revealed_cap({"note": "all set"}) is None
    assert agent.price_shifted({"note": "your pick has been repriced"}) is True
    assert agent.price_shifted({"note": "all set"}) is False
    assert agent.empty_cart_note({"status": "NOTHING_PACKED"}) is True
    assert agent.empty_cart_note({"status": "BLANK_CART"}) is True
    assert agent.empty_cart_note({"status": "ready"}) is False


def test_wish_rows_become_the_plan():
    plan = agent.parse_plan(
        {
            "wishes": [
                {"name": "mini pc", "shelf": "Mini PC", "quantity": 2, "constraints": []},
            ],
            "budget": 12000,
            "messages": 2,
        },
        "garbled brief that must not replace the shelf",
    )
    assert plan["from_model"] is True
    assert plan["budget"] == {"amount": 12000, "scope": "total"}
    assert plan["message_cap"] == 2
    assert plan["items"][0]["queries"] == ["mini pc"]
    assert plan["items"][0]["qty"] == 2


def _session(query: str, tools: list[dict] | None = None) -> agent.Session:
    problem = {
        "environment": {
            "binding": {},
            "policy_view": {"query": query, "max_steps": 12, "tools": tools or []},
        }
    }
    return agent.Session(problem)


def test_refused_finish_updates_the_cap_and_retries():
    session = _session("a mug")
    session.plan["budget"] = {"amount": 5000, "scope": "total"}
    line = _line("mug")
    dear = _product("p-aaaaaaaaaaaa", price=4000, title="mug")
    cheap = _product("p-bbbbbbbbbbbb", price=1500, title="mug")
    for prod in (dear, cheap):
        prod.from_search = True
    line.pool = {dear.id: dear, cheap.id: cheap}
    line.chosen = dear
    line.held = True
    line.paging_done = True
    session.lines = [line]
    session.cart = {dear.id: 1}
    session.guard.last = ("pay", "{}")
    note = {"ok": False, "detail": "budget is now 2000 pennies"}
    assert agent.close_refused(note)
    assert agent.revealed_cap(note) == 2000
    assert session._absorb_close_note(note) is True
    assert session.plan["budget"]["amount"] == 2000
    assert session.buy_blocked is False
    assert dear.id in line.blocked
    assert line.swap_to is not None and line.swap_to.id == cheap.id
    assert line.swap_phase == "remove"
    assert session.guard.last is None
    session.cart = {}
    line.held = False
    line.chosen = None
    assert session._buy_intent() is None
    moved = {"ok": False, "detail": "price changed to 3200"}
    assert agent.price_shifted(moved)
    assert agent.revealed_price(moved) == 3200
    assert agent.close_refused({"error": "invalid_arguments"}) is False
    assert agent.invalid_arguments({"error": "invalid_arguments"})
    assert agent.invalid_arguments({"error": "price_invalidated"}) is False
    assert agent.reply_relaxes("any will do")


def test_unstated_words_do_not_veto_a_listing():
    session = _session("a mug")
    line = _line("mug")
    green = _product("p-aaaaaaaaaaaa", price=10, color="green", title="mug")
    green.from_search = True
    line.pool = {green.id: green}
    line.musts = ["color: blue"]
    line.hard_musts = ["color: blue"]
    session.lines = [line]
    session._ground_line(line)
    assert line.musts == []
    assert any("blue" in pref for pref in line.prefs)
    assert session._choose(line) is not None
    assert session._choose(line).id == green.id
    session.query = "a blue mug"
    stated = _line("mug")
    red = _product("p-bbbbbbbbbbbb", price=9, color="red", title="mug")
    blue = _product("p-cccccccccccc", price=12, color="blue", title="mug")
    for prod in (red, blue):
        prod.from_search = True
    stated.pool = {red.id: red, blue.id: blue}
    stated.musts = ["color: blue"]
    session.lines = [stated]
    session._ground_line(stated)
    assert any("blue" in must for must in stated.musts)
    picked = session._choose(stated)
    assert picked is not None and picked.id == blue.id


def test_retries_stay_on_the_product_noun():
    options = agent.query_options("large ceramic travel mug", ["blue"], "cup")
    assert options[0].split()[0] == "blue"
    assert "mug" in options
    assert options.index("cup") > options.index("mug")
    bare = agent.query_options("large ceramic travel mug", ["blue"])
    assert "mug" in bare
    assert all(agent.phrase_anchored(option, "travel mug", "cup") for option in options)
    assert agent.phrase_anchored("storage bins", "travel mug", "cup") is False
    assert agent.phrase_anchored("cup", "travel mug", "cup") is True
    tool = agent.Tool(
        "s",
        "Find listings.",
        {
            "type": "object",
            "additionalProperties": False,
            "required": ["q"],
            "properties": {"q": {"type": "string", "minLength": 1, "maxLength": 80}},
        },
    )
    prepared = agent.prepare_call(
        tool,
        {"q": "storage bins"},
        {"op": "search", "text": "travel mug", "synonym": "cup"},
        set(),
    )
    assert prepared is not None
    assert "mug" in prepared["q"].split()
    assert "storage" not in prepared["q"]
    session = _session("ceramic mug")
    session.search_tools = [tool]
    line = agent.Line("ceramic mug", [], 1, ["ceramic mug"])
    line.phrasing_tried = ["ceramic mug"]
    line.paging_done = True
    session.lines = [line]
    session.order_by = time.monotonic() + 500
    pending = session._untried_phrasing(line)
    assert pending is not None and "mug" in pending.split()
    assert session._may_decline() is False
    session.order_by = time.monotonic() - 1
    assert session._time_low()
    assert session._may_decline() is True
    assert session._pending_search() is None


def test_cheapest_acceptable_listing_wins_when_price_matters():
    session = _session("ceramic mug")
    session.plan["pick"] = "cheapest"
    line = _line("ceramic mug")
    dear = _product("p-aaaaaaaaaaaa", price=40, title="ceramic mug", finish="shiny")
    cheap = _product("p-bbbbbbbbbbbb", price=10, title="ceramic mug")
    short = _product("p-cccccccccccc", price=4, title="ceramic mug")
    short.numbers["stock"] = 0
    for prod in (dear, cheap, short):
        prod.from_search = True
    line.pool = {dear.id: dear, cheap.id: cheap, short.id: short}
    line.prefs = ["shiny"]
    session.lines = [line]
    assert session._wants_cheap()
    assert agent.enough_stock(short, 1) is False
    picked = session._choose(line)
    assert picked is not None and picked.id == cheap.id


def test_a_question_goes_out_before_a_stop():
    session = _session(
        "a mug",
        [
            {
                "name": "a",
                "description": "Send a message to the shopper and read the reply.",
                "parameters": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["words"],
                    "properties": {"words": {"type": "string", "minLength": 1, "maxLength": 400}},
                },
            }
        ],
    )
    assert session.ask_tool is not None
    session.plan["message_cap"] = 3
    session.plan["pick"] = "any"
    session.plan["budget"] = None
    line = _line("mug")
    blue = _product("p-aaaaaaaaaaaa", price=10, hue="blue", title="mug")
    red = _product("p-bbbbbbbbbbbb", price=12, hue="red", title="mug")
    blue.from_search = True
    red.from_search = True
    line.pool = {blue.id: blue, red.id: red}
    line.paging_done = True
    session.lines = [line]
    session.order_by = time.monotonic() + 500
    assert session._torn(line)
    assert session._should_ask(line)
    question = session._question(line)
    assert question is not None
    assert "blue" in question and "red" in question
    assert "hue" not in question.lower()
    assert "_" not in question
    session.asks_sent = 1
    line.asked = False
    line.last_keys = []
    assert session._should_ask(line) is False
    assert session._should_ask(line, stopping=True)
    session.asks_sent = 2
    assert session._should_ask(line, stopping=True) is False
    session.order_by = time.monotonic() - 1
    session.asks_sent = 0
    line.last_keys = []
    assert session._time_low()
    assert session._should_ask(line, stopping=True) is False
    assert session._pending_search() is None


def _judged_session():
    session = _session("a mug")
    session.plan["pick"] = "any"
    session.plan["budget"] = None
    line = _line("mug")
    first = _product("p-aaaaaaaaaaaa", price=10, title="mug")
    second = _product("p-bbbbbbbbbbbb", price=12, title="mug")
    for prod in (first, second):
        prod.from_search = True
    line.pool = {first.id: first, second.id: second}
    line.paging_done = True
    line.chosen = first
    session.lines = [line]
    return session, line, first, second


def test_the_strongest_model_checks_the_pick_once_and_only_moves_it():
    session, line, first, second = _judged_session()
    asked = []

    def fake(role, messages, tools, force):
        asked.append(role)
        return {"choices": [{"message": {"content": json.dumps({"holds": False, "missing": ["blue"]})}}]}

    session._complete = fake  # type: ignore[assignment]
    assert agent._LANE_ORDER["final"] == ("spare",)
    # An objection with another acceptable listing moves the pick.
    assert session._final_pass(line) is False
    assert asked == ["final"]
    assert first.id in line.blocked
    line.chosen = session._choose(line)
    assert line.chosen is not None and line.chosen.id == second.id
    # With no other listing left the objection never ends in a stop.
    assert session._final_pass(line) is True
    assert asked == ["final", "final"]
    # A listing is read once.
    assert session._final_pass(line) is True
    assert asked == ["final", "final"]


def test_a_silent_judge_does_not_block_the_pick():
    session, line, first, _second = _judged_session()
    session._complete = lambda *args, **kwargs: None  # type: ignore[assignment]
    assert session._final_pass(line) is True
    assert first.id not in line.blocked


def test_every_model_client_has_a_lane_that_runs():
    used = {lane for lanes in agent._LANE_ORDER.values() for lane in lanes}
    assert used == {"light", "heavy", "spare"}
    assert "spare" in agent._LANE_ORDER["extract"]
    assert agent._ROLE_BUDGET["final"] <= 2


def test_a_loose_match_is_not_taken_even_when_time_is_short():
    session = _session("network card for my router")
    line = _line("mobile network card")
    prod = _product("p-aaaaaaaaaaaa", price=10, title="card for wifi")
    prod.from_search = True
    line.pool = {prod.id: prod}
    line.base_query = "mobile network card"
    line.paging_done = True
    session.lines = [line]
    session.order_by = time.monotonic() + 500
    session.endgame = False
    assert session._qualifies(prod, line) is False
    session.order_by = time.monotonic() - 1
    assert session._time_low()
    assert session._qualifies(prod, line) is False


def test_a_cart_row_never_sets_a_price():
    session = _session("a mug")
    line = _line("mug")
    prod = _product("p-aaaaaaaaaaaa", price=1457, title="mug")
    prod.from_search = True
    line.pool = {prod.id: prod}
    session.lines = [line]
    session._ingest({"current_selection": [{"item_id_code": "p-aaaaaaaaaaaa", "units_total": 1}]}, "cart", line)
    assert prod.price == 1457


def test_a_kind_match_only_breaks_a_tie():
    session = _session("network card")
    session.plan["pick"] = "cheapest"
    line = _line("network card")
    line.base_query = "network card"
    plain = _product("p-aaaaaaaaaaaa", price=60, title="wall charger")
    plain.texts.append("works with a network card slot")
    plain.tokens |= agent.tokens("works with a network card slot")
    card = _product("p-bbbbbbbbbbbb", price=60, title="network card")
    dear = _product("p-cccccccccccc", price=900, title="network card")
    for prod in (plain, card, dear):
        prod.from_search = True
    line.pool = {plain.id: plain, card.id: card, dear.id: dear}
    line.paging_done = True
    session.lines = [line]
    picked = session._choose(line)
    assert picked is not None and picked.id == card.id


def test_a_sold_out_listing_is_never_chosen_even_when_stock_is_not_required():
    session = _session("a mug")
    session.plan["in_stock_only"] = False
    line = _line("mug")
    sold = _product("p-aaaaaaaaaaaa", price=5, title="mug")
    sold.stock = False
    short = _product("p-bbbbbbbbbbbb", price=6, title="mug")
    short.numbers["stock"] = 0
    line.qty = 2
    ok = _product("p-cccccccccccc", price=9, title="mug")
    ok.numbers["stock"] = 5
    for prod in (sold, short, ok):
        prod.from_search = True
    line.pool = {prod.id: prod for prod in (sold, short, ok)}
    line.paging_done = True
    session.lines = [line]
    picked = session._choose(line)
    assert picked is not None and picked.id == ok.id
    assert session._qualifies(sold, line) is False


def test_a_short_clock_buys_the_best_acceptable_listing_and_does_not_decline():
    session = _session("a mug")
    line = _line("mug")
    good = _product("p-aaaaaaaaaaaa", price=5, title="mug")
    dear = _product("p-bbbbbbbbbbbb", price=9, title="mug")
    for prod in (good, dear):
        prod.from_search = True
    line.pool = {good.id: good, dear.id: dear}
    line.paging_done = True
    session.lines = [line]
    session.plan["pick"] = "cheapest"
    session.search_tools = ["search"]
    session.order_by = time.monotonic() - 1
    assert session._time_low()
    assert session._acceptable_seen() is True
    assert session._may_decline() is False
    assert session._choose(line).id == good.id
    line.pool = {}
    assert session._acceptable_seen() is False
    assert session._may_decline() is True


def test_a_listing_field_the_shopper_named_must_not_hold_another_value():
    held = _product("p-aaaaaaaaaaaa", price=5, title="rice")
    held.nested = {"bag size": "single", "organic": "yes"}
    other = _product("p-bbbbbbbbbbbb", price=6, title="rice")
    other.nested = {"bag size": "wholegrain"}
    request = "Plain flour, wholegrain bag size, pls."
    assert agent.field_clash(held, request) is True
    assert agent.field_clash(other, request) is False
    volts = _product("p-cccccccccccc", price=7, title="hub")
    volts.nested = {"rated voltage": "110 v"}
    assert agent.field_clash(volts, "a hub with 220v rated voltage") is True
    assert agent.field_clash(volts, "a hub with a rated voltage of 100 or more") is False


def test_a_named_field_decides_a_requirement_before_free_text():
    prod = _product("p-aaaaaaaaaaaa", price=5, title="chip", note="fox z9 family")
    prod.nested = {"chip family model": "q4-7300"}
    assert agent.text_requirement_status(prod, "chip family model: fox z9") == "no"
    prod.nested = {"chip family model": "fox z9-7680"}
    assert agent.text_requirement_status(prod, "chip family model: fox z9") == "yes"


def test_the_next_page_follows_a_start_number_the_reply_gives():
    reply = {"matches_list": [{}, {}, {}], "tally_number": 382, "onward": 3}
    assert agent.next_offset(reply, 0, 3) == 3
    assert agent.next_offset({"matches_list": [{}] * 10, "count": 10}, 0, 10) is None
    assert agent.next_offset(reply, 0, 0) is None


def test_words_after_the_product_name_become_hints_but_a_refusal_does_not():
    assert agent.request_hints("Garden hose, flexible brass fittings, pls.", "hose") == ["flexible brass fittings"]
    assert agent.request_hints("A kettle with a copper base plate, pls.", "kettle") == ["copper base plate"]
    assert agent.request_hints("A stool that comes with no cushion fitted.", "stool") == []


# ---------------------------------------------------------------------------
# A small fake store that answers the discovered tools, and a stub model client.
# ---------------------------------------------------------------------------

import ast
import io
import tokenize
from pathlib import Path

import pytest

_AGENT_PATH = Path(agent.__file__)


def _tool(name: str, description: str, properties: dict, required: list[str] | None = None) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": required or [],
                "properties": properties,
            },
        },
    }


class FakeStore:
    """Answers search, detail, hold, contents, order and decline calls from a list of listing rows."""

    def __init__(self, rows: list[dict], query: str, noun: str = "ceramic mug", budget: int | None = None) -> None:
        self.rows = rows
        self.query = query
        self.noun = noun
        self.budget = budget
        self.held: dict[str, int] = {}
        self.calls: list[tuple[str, dict]] = []
        self.result: tuple[str, dict] | None = None
        self.tools = [
            _tool(
                "s",
                "Search by words.",
                {"q": {"type": "string", "minLength": 1, "maxLength": 80}, "row_first": {"type": "integer", "minimum": 0}},
                ["q"],
            ),
            _tool("d", "Read the full record of one listing.", {"item_id": {"type": "string", "maxLength": 40}}, ["item_id"]),
            _tool(
                "hold",
                "Hold a listing for the visit.",
                {
                    "item_id": {"type": "string", "maxLength": 40},
                    "qty": {"type": "integer", "minimum": 1, "maximum": 20},
                },
                ["item_id"],
            ),
            _tool("show", "Show the basket and the total.", {}),
            _tool("pay", "Place the order. The visit ends.", {}),
            _tool("stop", "Decline without ordering. The visit ends.", {}),
        ]

    def problem(self) -> dict:
        return {
            "environment": {
                "binding": {"episode_id": "e"},
                "policy_view": {"query": self.query, "max_steps": 30, "tools": self.tools},
            }
        }

    def call(self, name: str, args: dict) -> dict:
        self.calls.append((name, args))
        if name == "s":
            wanted = set(str(args.get("q", "")).lower().split())
            hits = []
            for row in self.rows:
                blob = " ".join(str(v) for v in row.values() if isinstance(v, str)).lower().split()
                if wanted & set(blob):
                    hits.append(row)
            return {"observation": {"results": hits[:10], "total": len(hits)}, "finished": False}
        if name == "d":
            for row in self.rows:
                if row["id"] == args.get("item_id"):
                    return {"observation": row, "finished": False}
            return {"observation": {"error": "unknown"}, "finished": False}
        if name == "hold":
            self.held[args["item_id"]] = args.get("qty", 1)
            return {"observation": {"ok": True}, "finished": False}
        if name == "show":
            contents = [{"item_id": key, "units": value} for key, value in self.held.items()]
            return {"observation": {"contents": contents, "sum": 0}, "finished": False}
        if name == "pay":
            self.result = ("buy", dict(self.held))
            return {"observation": {"ok": True}, "finished": True}
        if name == "stop":
            self.result = ("decline", {})
            return {"observation": {"ok": True}, "finished": True}
        return {"observation": {"error": "unknown_tool"}, "finished": False}


class StubModel:
    """Routes environment calls to the store. The model side answers only the brief and the final read."""

    timeout = 40
    max_retries = 1

    def __init__(self, store: FakeStore, judge=None) -> None:
        self.store = store
        self.judge = judge

    def post(self, path: str, json_data: dict | None = None, **_kw):
        data = json_data or {}
        if path == "/environment/call":
            action = data["action"]
            return self.store.call(action["name"], action["args"])
        content = data["messages"][-1]["content"]
        reply = None
        if content.startswith("JOB read_request"):
            reply = {
                "wishes": [{"name": self.store.noun, "quantity": 1, "constraints": []}],
                "messages": 2,
            }
            if self.store.budget:
                reply["budget"] = self.store.budget
        elif '"task": "final"' in content:
            payload = json.loads(content)
            reply = self.judge(payload) if self.judge else {"holds": True}
        elif '"task": "extract"' in content:
            reply = {}
        if reply is None:
            return None
        return {"choices": [{"message": {"content": json.dumps(reply)}}]}


def _listing(number: int, title: str, price: int, **fields: object) -> dict:
    row = {"id": "p-%012x" % number, "title": title, "price": price, "in_stock": True, "stock": 5}
    row.update(fields)
    return row


def _visit(monkeypatch, rows, query, budget=None, judge=None):
    store = FakeStore(rows, query, budget=budget)
    for lane in ("light", "heavy", "spare"):
        monkeypatch.setitem(agent.CLIENTS, lane, StubModel(store, judge))
    agent.agent_main(store.problem())
    return store


def _bought(store: FakeStore) -> list[int]:
    assert store.result is not None, "the visit must end with a finish"
    assert store.result[0] == "buy"
    return sorted(int(key[2:], 16) for key in store.result[1])


def test_twin_with_a_changed_attribute_is_not_bought_when_the_base_is_listed(monkeypatch):
    rows = [
        _listing(1, "ceramic mug", 1200, color="blue"),
        _listing(2, "ceramic mug", 900, color="red"),
        _listing(4, "ceramic mug", 800, color="red"),
        _listing(5, "ceramic mug", 700, color="green"),
    ]
    store = _visit(monkeypatch, rows, "I need a blue ceramic mug.")
    assert _bought(store) == [1]


def test_twin_with_a_changed_nested_attribute_is_not_bought(monkeypatch):
    rows = [
        _listing(1, "ceramic mug", 1200, attrs={"colour": "blue"}),
        _listing(2, "ceramic mug", 900, attrs={"colour": "red"}),
        _listing(4, "ceramic mug", 800, attrs={"colour": "red"}),
        _listing(5, "ceramic mug", 700, attrs={"colour": "green"}),
    ]
    store = _visit(monkeypatch, rows, "I need a blue ceramic mug.")
    assert _bought(store) == [1]


def test_a_sold_out_twin_that_is_cheaper_is_not_bought(monkeypatch):
    rows = [
        _listing(1, "ceramic mug", 1200, color="blue"),
        _listing(6, "ceramic mug", 500, color="blue", in_stock=False, stock=0),
        _listing(4, "ceramic mug", 800, color="red"),
        _listing(5, "ceramic mug", 700, color="red"),
    ]
    store = _visit(monkeypatch, rows, "I need a blue ceramic mug.")
    assert _bought(store) == [1]


def test_a_sold_out_note_in_a_nested_record_blocks_the_twin(monkeypatch):
    rows = [
        _listing(1, "ceramic mug", 1200, color="blue"),
        _listing(6, "ceramic mug", 500, color="blue", seller={"note": "This one is sold out until next month."}),
        _listing(4, "ceramic mug", 800, color="red"),
        _listing(5, "ceramic mug", 700, color="red"),
    ]
    store = _visit(monkeypatch, rows, "I need a blue ceramic mug.")
    assert _bought(store) == [1]


def test_a_price_note_above_the_cap_blocks_the_twin(monkeypatch):
    rows = [
        _listing(1, "ceramic mug", 1400, color="blue"),
        _listing(6, "ceramic mug", 1000, color="blue", seller={"note": "Price is now 2600 pennies."}),
        _listing(4, "ceramic mug", 800, color="red"),
        _listing(5, "ceramic mug", 700, color="red"),
    ]
    store = _visit(monkeypatch, rows, "I need a blue ceramic mug. Cap is 1500 pennies.", budget=1500)
    assert _bought(store) == [1]


def test_only_other_kinds_of_item_mentioning_the_noun_in_passing_are_declined(monkeypatch):
    rows = [
        _listing(7, "wall charger", 900, color="blue", about="A charger that works with a ceramic mug warmer."),
        _listing(8, "wall charger", 800, color="red"),
        _listing(9, "phone case", 300, color="blue"),
    ]
    store = _visit(monkeypatch, rows, "I need a blue ceramic mug.")
    assert store.result is not None and store.result[0] == "decline"


def test_a_listing_confirmed_on_every_stated_requirement_is_still_bought(monkeypatch):
    rows = [
        _listing(1, "ceramic mug", 1200, color="blue", size="large"),
        _listing(2, "ceramic mug", 900, color="blue", size="small"),
        _listing(4, "ceramic mug", 800, color="red", size="large"),
        _listing(5, "ceramic mug", 700, color="red", size="small"),
    ]
    store = _visit(monkeypatch, rows, "I need a large blue ceramic mug.")
    assert _bought(store) == [1]


def test_plain_requests_still_take_the_cheapest_stocked_listing(monkeypatch):
    rows = [
        _listing(1, "ceramic mug", 1200),
        _listing(2, "ceramic mug", 900),
        _listing(4, "ceramic mug", 800),
        _listing(5, "ceramic mug", 1700),
        _listing(6, "ceramic mug", 100, in_stock=False, stock=0),
    ]
    store = _visit(monkeypatch, rows, "I need a ceramic mug.")
    assert _bought(store) == [4]


def test_a_grounded_clash_from_the_final_read_declines_when_only_a_near_miss_is_left(monkeypatch):
    rows = [
        _listing(2, "ceramic mug", 900, color="red"),
        _listing(5, "ceramic mug", 700, color="green"),
    ]

    def judge(payload: dict) -> dict:
        shown = payload["listing"]["fields"].get("color", "")
        return {"holds": False, "clash": [{"need": "blue", "listing_value": shown}]}

    store = _visit(monkeypatch, rows, "I need a blue ceramic mug.", judge=judge)
    assert store.result is not None and store.result[0] == "decline"


def test_an_ungrounded_final_objection_never_ends_in_a_decline(monkeypatch):
    rows = [
        _listing(2, "ceramic mug", 900, color="red"),
        _listing(5, "ceramic mug", 700, color="green"),
    ]

    def judge(payload: dict) -> dict:
        return {"holds": False, "clash": [{"need": "purple", "listing_value": "teal"}]}

    store = _visit(monkeypatch, rows, "I need a mug.", judge=judge)
    assert store.result is not None and store.result[0] == "buy"


def test_a_named_field_value_clashes_with_another_value_but_not_when_waived():
    held = _product("p-aaaaaaaaaaaa", price=5, title="rice")
    held.nested = {"jar size": "single"}
    assert agent.field_clash(held, "Plain flour, wholegrain jar size, pls.") is True
    assert agent.field_clash(held, "Plain flour, any jar size is fine.") is False
    assert agent.field_clash(held, "Plain flour, whatever jar size.") is False


def test_slot_clash_follows_the_values_the_catalog_actually_uses():
    def listing(number: int, hue: str, title: str = "mug") -> agent.Product:
        prod = _product("p-%012x" % number, price=10, title=title)
        prod.shorts["hue"] = hue
        return prod

    pool = [listing(1, "blue"), listing(2, "red"), listing(3, "red"), listing(4, "blue")]
    named = agent.named_slots("I need a blue mug", pool, "mug")
    assert "hue" in named
    assert agent.slot_clash(pool[1], named, "I need a blue mug") is True
    assert agent.slot_clash(pool[0], named, "I need a blue mug") is False
    waived = agent.named_slots("I need a mug, not blue", pool, "mug")
    assert waived == {}
    unnamed = agent.named_slots("I need a mug", pool, "mug")
    assert unnamed == {}
    # A bare number never names a value, and a value that holds the item noun is a title, not an attribute.
    counts = [_product("p-%012x" % n, price=10, title="mug", count=str(n)) for n in range(1, 5)]
    assert agent.named_slots("I need 3 mugs", counts, "mug") == {}
    titled = [_product("p-%012x" % n, price=10, title=f"mug {n}") for n in range(1, 5)]
    assert agent.named_slots("I need mug 3", titled, "mug") == {}


def test_a_passing_mention_does_not_name_the_kind():
    holder = _product("p-aaaaaaaaaaaa", price=5, title="wall charger", about="works with a mug warmer")
    assert agent.names_the_kind(holder, "mug") is False
    item = _product("p-bbbbbbbbbbbb", price=5, title="ceramic mug")
    assert agent.names_the_kind(item, "mug") is True
    described = _product("p-cccccccccccc", price=5, title="Aquila 3", about="A sturdy mug for daily use")
    assert agent.names_the_kind(described, "mug") is True
    case = _product("p-dddddddddddd", price=5, title="Case for phone")
    assert agent.names_the_kind(case, "phone") is False
    assert agent.names_the_kind(case, "phone", {"case", "for", "phone"}) is True


def test_notes_that_say_sold_out_are_read_unless_negated():
    sold = _product("p-aaaaaaaaaaaa", price=5, title="mug", note="Currently sold out.")
    assert agent.notes_say_sold_out(sold) is True
    fine = _product("p-bbbbbbbbbbbb", price=5, title="mug", note="This is not sold out.")
    assert agent.notes_say_sold_out(fine) is False
    back = _product("p-cccccccccccc", price=5, title="mug", note="No longer sold out, restocked.")
    assert agent.notes_say_sold_out(back) is False


def test_empty_cart_marker_with_a_trailing_participle_is_recognised():
    assert agent.empty_cart_note({"status": "NOTHING_LOADED"}) is True
    assert agent.empty_cart_note({"status": "ready"}) is False


def test_chatter_words_that_look_like_task_text_are_not_kept():
    for word in ("house", "kids", "lads", "lad", "shift", "shifts", "night", "week", "weeks", "days", "day"):
        assert word not in agent._TALK


def _scan_strings_and_comments(text: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.append((node.lineno, node.value))
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type == tokenize.COMMENT:
            found.append((tok.start[0], tok.string))
    return found


def test_agent_file_is_clean_for_the_static_rules():
    raw = _AGENT_PATH.read_bytes()
    assert b"\r" not in raw
    assert len(raw) < 950_000
    text = raw.decode("utf-8")
    banned = (
        "abstain allowance bag beside conclude contrast datasheet examine finalize "
        "glimpse goods hunt lookup pack particulars rummage seek settle specs stash "
        "trolley weigh withdraw"
    ).split()
    for lineno, chunk in _scan_strings_and_comments(text):
        low = chunk.lower()
        for word in banned:
            assert word not in low, (lineno, word)
    tree = ast.parse(text)
    allowed = {"__future__", "json", "random", "re", "src", "time", "typing"}
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add((node.module or "").split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in ("eval", "exec", "__import__", "open")
    assert imported <= allowed
    for match in re.finditer(r"ProxyClient\(", text):
        assert re.search(r"max_retries=[1-9]", text[match.start() : match.start() + 200])


def test_exactly_three_model_constants_and_no_other_model_names():
    lines = _AGENT_PATH.read_text(encoding="utf-8").split("\n")
    hits = [
        index
        for index, line in enumerate(lines, 1)
        if re.search(r"claude|gpt|luna|haiku|anthropic/|openai/", line, re.I)
    ]
    assert hits == [21, 22, 23]
    assert lines[20] == 'CHEAP_MODEL = "anthropic/claude-haiku-5.5"'
    assert lines[21] == 'SONNET_MODEL = "anthropic/claude-sonnet-5.5"'
    assert lines[22] == 'STRONG_MODEL = "openai/gpt-6-luna"'


def test_base_absent_and_only_near_twins_listed_is_declined(monkeypatch):
    rows = [
        _listing(2, "ceramic mug", 900, size="small"),
        _listing(4, "ceramic mug", 800, size="medium"),
        _listing(5, "ceramic mug", 700, size="small"),
    ]
    store = _visit(monkeypatch, rows, "I need a ceramic mug, large size.")
    assert store.result is not None and store.result[0] == "decline"


def test_base_present_among_near_twins_is_the_one_bought(monkeypatch):
    rows = [
        _listing(1, "ceramic mug", 1200, size="large"),
        _listing(2, "ceramic mug", 900, size="small"),
        _listing(4, "ceramic mug", 800, size="medium"),
        _listing(5, "ceramic mug", 700, size="small"),
    ]
    store = _visit(monkeypatch, rows, "I need a ceramic mug, large size.")
    assert _bought(store) == [1]


def test_a_short_field_clash_needs_a_value_spoken_beside_the_field_name():
    held = _product("p-aaaaaaaaaaaa", price=5, title="ceramic mug")
    held.shorts["size"] = "small"
    assert agent.field_clash(held, "A ceramic mug, large size.") is True
    assert agent.field_clash(held, "A ceramic mug, size small.") is False
    assert agent.field_clash(held, "A ceramic mug, size does not matter.") is False
    assert agent.field_clash(held, "A ceramic mug, it is the size, please.") is False
    named = _product("p-bbbbbbbbbbbb", price=5, title="ceramic mug")
    assert agent.field_clash(named, "A mug, my title is Sam.") is False


def _stocked_line(session: agent.Session, *prods: agent.Product, label: str = "mug") -> agent.Line:
    line = _line(label)
    for prod in prods:
        prod.from_search = True
    line.pool = {prod.id: prod for prod in prods}
    line.base_query = label
    line.paging_done = True
    session.lines = [line]
    return line


def test_the_add_guard_drops_a_listing_that_went_bad_and_takes_the_next():
    session = _session("a mug")
    bad = _product("p-aaaaaaaaaaaa", price=500, title="mug")
    good = _product("p-bbbbbbbbbbbb", price=900, title="mug")
    line = _stocked_line(session, bad, good)
    line.chosen = bad
    bad.stock = False
    intent = {"op": "add", "lines": [{"id": bad.id, "qty": 1}], "line": line}
    assert session._guard_add(intent) is False
    assert bad.id in line.blocked
    assert line.chosen is good
    again = {"op": "add", "lines": [{"id": good.id, "qty": 1}], "line": line}
    assert session._guard_add(again) is True


def test_a_sold_twin_of_the_same_title_is_sold_out_too():
    session = _session("a mug")
    flagged = _product("p-aaaaaaaaaaaa", price=500, title="Blue Mug")
    twin = _product("p-bbbbbbbbbbbb", price=500, title="Blue Mug")
    for prod in (flagged, twin):
        prod.title_key = agent.row_title_key({"item_headline": "Large Blue Ceramic Coffee Mug"})
    flagged.has_flag = True
    flagged.stock = False
    twin.has_flag = False
    session._twin_sweep(twin)
    assert twin.stock is not False
    session._twin_sweep(flagged)
    assert twin.stock is False


def test_a_ready_flag_set_false_is_an_availability_signal():
    assert agent.record_says_unbuyable({"ready": False}) is True
    assert agent.record_says_unbuyable({"ready": "no"}) is True
    assert agent.record_says_unbuyable({"ready": True}) is False
    assert agent.record_says_unbuyable({"color": "red"}) is False


def test_a_seen_acceptable_listing_is_carted_instead_of_a_refusal():
    session = _session("a mug")
    good = _product("p-bbbbbbbbbbbb", price=900, title="mug")
    line = _stocked_line(session, good)
    line.chosen = None
    assert session._acceptable_seen()
    intent = session._rescue_intent()
    assert intent is None or intent.get("op") != "decline"
    assert line.chosen is good


def test_nothing_acceptable_means_no_rescue():
    session = _session("a mug")
    gone = _product("p-aaaaaaaaaaaa", price=500, title="mug")
    gone.stock = False
    line = _stocked_line(session, gone)
    line.chosen = None
    assert session._rescue_intent() is None


def test_the_model_call_ceiling_ends_optional_work():
    session = _session("a mug")
    line = _stocked_line(session, _product("p-aaaaaaaaaaaa", price=500, title="mug"))
    session.calls = agent._CALL_CAP
    assert session._capped()
    assert session._complete("fill", [{"role": "user", "content": "x"}], None, None) is None
    assert session.endgame is True
    assert time.monotonic() >= session.order_by
    assert line.paging_done is True
    assert agent._CALL_CAP <= 40


def test_a_plan_that_already_names_every_argument_skips_the_model_fill():
    session = _session("a mug")
    tool = agent.Tool("probe_cart", "", {"type": "object", "properties": {}})
    assert session._plan_covers(tool, {"op": "view", "tool": tool.name}) is True
    assert session._plan_covers(tool, {"op": "search", "tool": tool.name}) is False


def test_a_comma_list_holding_the_stated_value_is_not_a_clash():
    prod = agent.Product("p-aaaaaaaaaaaa")
    prod.nested = {"light_effects": "energy-saving, waterproof, low heat generating"}
    assert agent.field_clash(prod, "I want lights with energy saving light effects") is False
    other = agent.Product("p-bbbbbbbbbbbb")
    other.nested = {"light_effects": "colour-changing"}
    assert agent.field_clash(other, "I want lights with energy saving light effects") is True


def test_a_plain_refusal_request_is_not_met_by_a_listing_shown_only_for_a_loose_trait():
    session = _session("Nothing found? Just say so, and don't offer a substitute. Fairy lights, energy saving light effects.")
    assert session.strict is True
    prod = _product("p-aaaaaaaaaaaa", price=50, title="fairy lights")
    prod.opened = True
    prod.nested = {"light_effects": "energy saving"}
    line = _stocked_line(session, prod, label="fairy lights")
    line.hints = ["energy saving light effects"]
    assert session._strict_ok(prod, line) is False
    line.hard_musts = ["light effects: energy saving"]
    line.musts = list(line.hard_musts)
    assert session._strict_ok(prod, line) is True


def _nested(**fields: str) -> agent.Product:
    prod = agent.Product("p-aaaaaaaaaaaa")
    prod.stock = True
    for key, value in fields.items():
        prod.nested[key.replace("__", " ")] = value
        prod.texts.append(value)
        prod.tokens |= agent.tokens(value)
    return prod


def test_field_clash_reads_ranges_partial_values_and_short_names():
    wide = _nested(input_voltage="9v ~ 24 vdc")
    assert agent.field_clash(wide, "a hub with 220v input voltage") is True
    assert agent.field_clash(wide, "a hub with 12v input voltage") is False
    origin = _nested(movement_country_origin="Mainland China")
    assert agent.field_clash(origin, "watches whose movement country is China, please.") is False
    other = _nested(movement_country_origin="Japan")
    assert agent.field_clash(other, "watches whose movement country is China, please.") is True
    system = _nested(operating_system="windows 10 pro")
    assert agent.field_clash(system, "Mini PC running Chrome OS, pls.") is True
    chrome = _nested(operating_system="chrome os")
    assert agent.field_clash(chrome, "Mini PC running Chrome OS, pls.") is False


def test_a_field_the_shopper_wants_empty_clashes_with_a_filled_one():
    filled = _nested(dietary_needs="healthier choice")
    empty = _nested(dietary_needs="none")
    request = "meat with no dietary needs attached to it at all."
    assert agent.field_clash(filled, request) is True
    assert agent.field_clash(empty, request) is False


def test_attribute_tables_and_string_details_become_fields():
    cells = agent.table_cells("ac_adapter=yes; plug_type=cn; memory=8 gb")
    assert cells == {"ac_adapter": "yes", "plug_type": "cn", "memory": "8 gb"}
    row = agent.pair_row("item_id: p-aaaaaaaaaaaa | area: Mini PC | attributes_table: plug_type=cn; memory=8 gb")
    assert row is not None and row["attributes_table"]["plug_type"] == "cn"


def test_story_words_never_name_a_product():
    assert agent.content_words("among the friday school mugs") == ["school", "mugs"]


def test_stated_steps_reads_plain_allowance():
    assert agent.stated_steps("You have 37 steps altogether to get this finished.") == 37
    assert agent.stated_steps("I walked 20 steps to the shop and 30 steps back.") is None
    assert agent.stated_steps("You've got 46 steps to do the lot... no more than that.") == 46
    assert agent.stated_steps("No numbers here.") is None


def test_counted_items_and_numeric_limits_are_read_from_plain_wording():
    found = agent.list_items("Get me 1 chest of drawers from the shop, then 2 dust plugs with a lightning plug type.")
    assert found == [("chest of drawers", 1), ("dust plugs", 2)]
    assert agent.list_items("My 3 kids are loud and I have 37 steps.") == []
    bound = agent.parse_bounds("a processor speed of 4.3 GHz at most")[0]
    assert (bound.kind, bound.number, bound.prop) == ("max", 4.3, "processor speed")
    assert [b for b in agent.parse_bounds("under 4450 cents in total") if b.prop] == []


def test_choice_traits_and_condition_bucket():
    assert agent.choice_traits("Pick light bulb colour from blue or warm white only.") == ["light bulb colour: blue or warm white"]
    assert agent.choice_traits("Get me a kettle as soon as you can") == []
    assert agent.condition_bucket("brand new") == "new"
    assert agent.condition_bucket("Refurbished - grade A") == "refurbished"
    prod = _product("p-aaaaaaaaaaaa", price=50, title="desktop")
    prod.nested = {"condition": "brand new"}
    assert agent.claim_state(prod, "refurbished", set()) == "no"
    prod.nested = {"colour": "matte black"}
    assert agent.claim_state(prod, "chrome finish", set()) == "no"


def test_product_phrase_rejects_slot_names_and_function_words():
    request = "so I got half a mind to buy a power supply, input voltage 12V, for a formal occasion"
    for bad in (
        "input voltage",
        "material",
        "formal occasion",
        "evening",
        "sets range",
        "toe style",
        "range",
        "screen",
        "answer plainly",
        "actually",
        "half",
        "like",
        "up",
        "colour",
        "the",
        "",
    ):
        assert agent.product_phrase(bad, request) == "", bad
    assert agent.product_phrase("power supply", request) == "power supply"
    assert agent.product_phrase("input voltage power supply", request) == "power supply"
    assert agent.product_phrase("a nice power supply for the evening", request) == "power supply"
    assert agent.product_phrase("laptop", "I need a laptop") == "laptop"
    assert agent.product_phrase("espresso grinder", "I need a laptop") == ""
    long_text = "linen cotton wool silk velvet napkin"
    assert agent.product_phrase(long_text, long_text) == "wool silk velvet napkin"


def test_extract_reply_needs_a_valid_product():
    request = "I need a black evening dress for a formal occasion"
    good = json.dumps({"product": "black evening dress", "key_attrs": ["black"]})
    bad = json.dumps({"product": "formal occasion", "key_attrs": ["formal"]})
    alias = json.dumps({"item": "evening dress", "attributes": []})
    assert agent.extract_reply_usable(good, request)
    assert agent.extract_reply_usable(alias, request)
    assert not agent.extract_reply_usable(bad, request)
    parsed = agent.parse_extract(json.loads(bad), request)
    assert parsed["product"] == "black evening dress"
    assert parsed["from_model"] is False
    ok = agent.parse_extract(json.loads(good), request)
    assert ok["product"] == "black evening dress" and ok["from_model"] is True
    assert ok["key_attrs"] == ["black"] or ok["key_attrs"] == []
    names = agent.parse_extract({"product": "dress", "key_attrs": ["color", "size", "silk"]}, "a silk dress")
    assert names["key_attrs"] == ["silk"]


def test_query_ladder_order():
    ladder = agent.build_queries("evening dress", ["silk", "navy"], "gown")
    assert ladder == ["silk evening dress", "evening dress", "dress", "gown", "clothing"]
    plain = agent.build_queries("evening dress", [])
    assert plain == ["evening dress", "dress", "clothing"]
    single = agent.build_queries("blazer", ["wool"])
    assert single == ["wool blazer", "blazer", "clothing"]
    assert agent.build_queries("input voltage", []) == []
    assert agent.build_queries("formal occasion", ["black"]) == []
    for text in ladder + plain + single:
        assert agent.query_ok(text)
    assert not agent.query_ok("toe style")
    assert agent.product_phrase("evening") == ""
    assert agent.product_phrase("evening", loose=True) == "evening"
    plan = agent.parse_plan(
        {"items": [{"label": "Formal", "queries": ["Formal"], "qty": 1}]},
        "Do you carry formal watches? I want a dressy watch for a wedding.",
    )
    assert plan["items"][0]["label"] == "Formal"
    assert [q.lower() for q in plan["items"][0]["queries"]] == ["formal"]
    assert agent.follow_up_query("evening dress", ["evening dress"], [], None) == "dress"
    assert agent.follow_up_query("evening dress", ["evening dress", "dress"], [], None) == "clothing"
    assert agent.follow_up_query("evening dress", ["evening dress", "dress", "clothing"], [], None) is None
    assert agent._broader_phrase("black evening dress") == "dress"
    assert agent._broader_phrase("dress") == "clothing"
    assert agent.phrase_anchored("clothing", "evening dress", None)
    assert not agent.phrase_anchored("furniture", "evening dress", None)
    given = agent.build_queries("evening dress", [], None, "apparel")
    assert given[0] == "apparel"


def test_question_names_the_product_and_skips_an_invalid_slot():
    session = _session("I need a ceramic mug")
    line = _line("ceramic mug")
    blue = _product("p-aaaaaaaaaaaa", price=10, hue="blue", title="ceramic mug")
    red = _product("p-bbbbbbbbbbbb", price=12, hue="red", title="ceramic mug")
    for prod in (blue, red):
        prod.from_search = True
    line.pool = {blue.id: blue, red.id: red}
    line.paging_done = True
    session.lines = [line]
    session.plan["pick"] = "any"
    session.plan["budget"] = None
    question = session._question(line)
    assert question == "For the ceramic mug, would you prefer blue or red?"
    junk = _line("formal occasion")
    junk.pool = dict(line.pool)
    junk.paging_done = True
    assert session._question(junk) is None
    session.ask_tool = object()  # type: ignore[assignment]
    session.order_by = time.monotonic() + 500
    assert session._should_ask(junk) is False


def test_question_needs_two_acceptable_listings_that_differ():
    session = _session("I need a ceramic mug")
    session.plan["budget"] = {"amount": 1000, "scope": "total"}
    line = _line("ceramic mug")
    blue = _product("p-aaaaaaaaaaaa", price=900, hue="blue", title="ceramic mug")
    dear = _product("p-bbbbbbbbbbbb", price=5000, hue="red", title="ceramic mug")
    for prod in (blue, dear):
        prod.from_search = True
    line.pool = {blue.id: blue, dear.id: dear}
    session.lines = [line]
    assert session._option_values(line) == []
    assert session._question(line) is None


class _SlowClient:
    timeout = 0.05
    max_retries = 1

    def __init__(self) -> None:
        self.posts = 0

    def post(self, path: str, json_data: dict | None = None, **_kw):
        self.posts += 1
        time.sleep(0.06)
        return None


def test_a_slow_judge_or_final_read_is_not_asked_again(monkeypatch):
    slow = {lane: _SlowClient() for lane in ("light", "heavy", "spare")}
    for lane, client in slow.items():
        monkeypatch.setitem(agent.CLIENTS, lane, client)
    session = _session("I need a ceramic mug")
    messages = [{"role": "user", "content": "{}"}]
    assert session._complete("final", messages, None, None) is None
    assert "final" in session.timed_out
    assert slow["spare"].posts == 1
    assert session._complete("final", messages, None, None) is None
    assert slow["spare"].posts == 1
    assert session._complete("judge", messages, None, None) is None
    assert "judge" in session.timed_out
    assert slow["heavy"].posts == 1 and slow["light"].posts == 0
    assert session._complete("judge", messages, None, None) is None
    assert slow["heavy"].posts == 1
    line = _line("ceramic mug")
    prod = _product("p-aaaaaaaaaaaa", price=10, title="ceramic mug")
    assert session._final_judge(line, prod) is None


class _ChattyModel(StubModel):
    def __init__(self, store: FakeStore, replies: list[object]) -> None:
        super().__init__(store)
        self.replies = list(replies)
        self.extract_asks: list[dict] = []

    def post(self, path: str, json_data: dict | None = None, **_kw):
        data = json_data or {}
        if path != "/environment/call":
            content = data["messages"][-1]["content"]
            if '"task": "extract"' in content:
                self.extract_asks.append(json.loads(content))
                reply = self.replies.pop(0) if self.replies else {}
                return {"choices": [{"message": {"content": json.dumps(reply)}}]}
        return super().post(path, data, **_kw)


def test_junk_product_retries_once_then_falls_back_to_the_request_noun(monkeypatch):
    request = "Up in the hills it is chucking it down, so for a formal occasion I need a ceramic mug, sets range please"
    rows = [_listing(1, "ceramic mug", 900, color="blue"), _listing(2, "ceramic mug", 700, color="red")]
    store = FakeStore(rows, request, noun="formal occasion")
    model = _ChattyModel(store, [{"product": "formal occasion", "key_attrs": []}, {"product": "sets range", "key_attrs": []}])
    for lane in ("light", "heavy", "spare"):
        monkeypatch.setitem(agent.CLIENTS, lane, model)
    agent.agent_main(store.problem())
    assert len(model.extract_asks) == 2
    assert "rejected" in model.extract_asks[1]
    searches = [args["q"] for name, args in store.calls if name == "s"]
    assert searches and searches[0] == "ceramic mug"
    assert all(query not in ("formal occasion", "sets range", "occasion", "range") for query in searches)
    assert store.result is not None and store.result[0] == "buy"


def test_valid_model_product_is_used_for_the_first_search(monkeypatch):
    request = "Hi there, the weather is awful. I want something for the evening, a navy blazer, wool if possible"
    rows = [_listing(1, "navy blazer", 5000, material="wool"), _listing(2, "navy blazer", 4000, material="wool")]
    store = FakeStore(rows, request, noun="evening")
    model = _ChattyModel(store, [{"product": "navy blazer", "key_attrs": ["wool"], "quantity": 1}])
    for lane in ("light", "heavy", "spare"):
        monkeypatch.setitem(agent.CLIENTS, lane, model)
    agent.agent_main(store.problem())
    assert len(model.extract_asks) == 1
    searches = [args["q"] for name, args in store.calls if name == "s"]
    assert searches[0] == "wool navy blazer"


def test_chatty_requests_resolve_to_the_item_phrase():
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "tools" / "product_samples.py"
    spec = importlib.util.spec_from_file_location("product_samples", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert len(module.SAMPLES) >= 15
    for request, junk, expect in module.SAMPLES:
        parsed = agent.parse_extract({"product": junk, "key_attrs": []}, request)
        assert parsed["product"].split()[-1].rstrip("s") == expect.split()[-1].rstrip("s"), (request, parsed["product"])
        queries = agent.build_queries(parsed["product"], parsed["key_attrs"], parsed.get("synonym"), parsed.get("category") or "")
        assert queries and queries[0] == parsed["product"]
        assert all(agent.query_ok(query) for query in queries)
    plain = agent.fallback_extract("I'd love a pair of jeans, slim fit, dark wash, waist 32")
    assert plain["product"] == "jeans"
    assert agent.fallback_extract("I want a size 9 in running shoes, the colour should be grey and the brand Nike")["product"] == "running shoes"


def test_decide_silent_attribute_is_not_a_hard_veto():
    session = _session("I need a blue ceramic mug under 2000")
    session.plan["budget"] = {"amount": 2000, "scope": "total"}
    line = _line("ceramic mug", ["blue"])
    quiet = _product("p-aaaaaaaaaaaa", price=900, title="ceramic mug")
    match = _product("p-bbbbbbbbbbbb", price=950, color="blue", title="ceramic mug")
    clash = _product("p-cccccccccccc", price=800, color="red", title="ceramic mug")
    for prod in (quiet, match, clash):
        prod.from_search = True
    line.pool = {quiet.id: quiet, match.id: match, clash.id: clash}
    session.lines = [line]
    assert session._hard_veto(quiet, line) is False
    assert session._soft_take(quiet, line)
    assert session._hard_veto(clash, line) is True
    assert session._hard_veto(match, line) is False


def test_guard_decide_rejects_unseen_sold_out_and_over_budget():
    seen = {"p-aaaaaaaaaaaa", "p-bbbbbbbbbbbb", "p-cccccccccccc"}
    stocked = {"p-aaaaaaaaaaaa", "p-cccccccccccc"}
    affordable = {"p-aaaaaaaaaaaa", "p-bbbbbbbbbbbb"}
    assert agent.guard_decide(
        {"action": "buy", "listing_id": "p-deadbeefdead", "quantity": 1, "question": None, "reason": "x"},
        seen,
        stocked=stocked,
        affordable=affordable,
        want_qty=1,
    ) is None
    assert agent.guard_decide(
        {"action": "buy", "listing_id": "p-bbbbbbbbbbbb", "quantity": 1, "question": None, "reason": "x"},
        seen,
        stocked=stocked,
        affordable=affordable,
        want_qty=1,
    ) is None
    assert agent.guard_decide(
        {"action": "buy", "listing_id": "p-cccccccccccc", "quantity": 1, "question": None, "reason": "x"},
        seen,
        stocked=stocked,
        affordable=affordable,
        want_qty=1,
    ) is None
    ok = agent.guard_decide(
        {"action": "buy", "listing_id": "p-aaaaaaaaaaaa", "quantity": 9, "question": None, "reason": "fit"},
        seen,
        stocked=stocked,
        affordable=affordable,
        want_qty=1,
    )
    assert ok is not None and ok["quantity"] == 1
    assert agent.guard_decide(
        {"action": "decline", "listing_id": None, "quantity": 1, "question": None, "reason": "none"},
        seen,
        stocked=stocked,
        affordable=affordable,
        want_qty=1,
    )["action"] == "decline"


def test_decide_ask_path_emits_a_question(monkeypatch):
    session = _session(
        "I need a ceramic mug",
        [
            {
                "name": "a",
                "description": "Send a message to the shopper and read the reply.",
                "parameters": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["words"],
                    "properties": {"words": {"type": "string", "minLength": 1, "maxLength": 400}},
                },
            }
        ],
    )
    session.plan["message_cap"] = 2
    session.plan["budget"] = None
    line = _line("ceramic mug")
    blue = _product("p-aaaaaaaaaaaa", price=10, hue="blue", title="ceramic mug")
    red = _product("p-bbbbbbbbbbbb", price=12, hue="red", title="ceramic mug")
    for prod in (blue, red):
        prod.from_search = True
        prod.opened = True
    line.pool = {blue.id: blue, red.id: red}
    line.paging_done = True
    line.opens_ready = True
    session.lines = [line]
    session.order_by = time.monotonic() + 500

    class DecideClient:
        timeout = 40
        max_retries = 1
        rate_limit_retry_delay = 0.01

        def post(self, path, json_data=None, **_kw):
            content = (json_data or {}).get("messages", [{}])[-1].get("content", "")
            if '"task": "decide"' in content:
                reply = {
                    "action": "ask",
                    "listing_id": None,
                    "quantity": 1,
                    "question": "For the ceramic mug, would you prefer blue or red?",
                    "reason": "two hues",
                }
                return {"choices": [{"message": {"content": json.dumps(reply)}}]}
            return None

    for lane in ("light", "heavy", "spare"):
        monkeypatch.setitem(agent.CLIENTS, lane, DecideClient())
    session._ensure_decided(line)
    assert line.decide is not None and line.decide["action"] == "ask"
    question = session._decide_question(line)
    assert question is not None
    assert "blue" in question and "red" in question
    assert session.ask_events >= 1


class _RateClient:
    timeout = 40
    max_retries = 1
    rate_limit_retry_delay = 0.01

    def __init__(self, lane: str, hits: list[str]):
        self.lane = lane
        self.hits = hits

    def post_verbose(self, path, json_data=None, **_kw):
        self.hits.append(self.lane)
        if self.lane == "light":
            return type("R", (), {"data": None, "error": {"kind": "upstream", "status": 429, "body": "slow"}})()
        return type(
            "R",
            (),
            {
                "data": {"choices": [{"message": {"content": '{"holds": true}'}}]},
                "error": None,
            },
        )()

    def post(self, path, json_data=None, **_kw):
        result = self.post_verbose(path, json_data)
        return result.data


def test_rate_limit_moves_to_the_next_lane(monkeypatch):
    hits: list[str] = []
    monkeypatch.setitem(agent.CLIENTS, "light", _RateClient("light", hits))
    monkeypatch.setitem(agent.CLIENTS, "heavy", _RateClient("heavy", hits))
    monkeypatch.setitem(agent.CLIENTS, "spare", _RateClient("spare", hits))
    session = _session("I need a ceramic mug")
    data = session._complete(
        "fill",
        [{"role": "user", "content": "{}"}],
        None,
        None,
        lanes=("light", "heavy"),
    )
    assert data is not None
    assert hits == ["light", "heavy"]
    assert session.lane_calls["light"] == 1
    assert session.lane_calls["heavy"] == 1


def test_decline_override_refuses_unverified_buy():
    session = _session("I need a blue ceramic mug under 5000")
    session.plan["budget"] = {"amount": 5000, "scope": "total"}
    line = _line("ceramic mug", ["blue"])
    line.category = "drinkware"
    quiet = _product("p-aaaaaaaaaaaa", price=900, title="ceramic mug", aisle="drinkware")
    quiet.aisle = "drinkware"
    clash = _product("p-bbbbbbbbbbbb", price=800, color="red", title="ceramic mug", aisle="drinkware")
    clash.aisle = "drinkware"
    for prod in (quiet, clash):
        prod.from_search = True
    line.pool = {quiet.id: quiet, clash.id: clash}
    session.lines = [line]
    line.decide_rerun = 1  # already used the open/re-run slot
    out = session._normalize_decide(
        line,
        {
            "action": "decline",
            "listing_id": None,
            "quantity": 1,
            "question": None,
            "reason": "missing blue",
            "rejections": [
                {"listing_id": quiet.id, "reason_kind": "contradiction", "requirement": "blue"},
                {"listing_id": clash.id, "reason_kind": "contradiction", "requirement": "blue"},
            ],
        },
        {quiet.id, clash.id},
    )
    assert out is not None
    assert out["action"] == "decline"
    assert session.decline_overrides == 0


def test_decline_override_buys_when_every_need_is_shown():
    session = _session("I need a blue ceramic mug under 5000")
    session.plan["budget"] = {"amount": 5000, "scope": "total"}
    line = _line("ceramic mug", ["blue"])
    line.category = "drinkware"
    shown = _product("p-aaaaaaaaaaaa", price=900, color="blue", title="ceramic mug", aisle="drinkware")
    shown.aisle = "drinkware"
    shown.from_search = True
    line.pool = {shown.id: shown}
    session.lines = [line]
    out = session._normalize_decide(
        line,
        {
            "action": "decline",
            "listing_id": None,
            "quantity": 1,
            "question": None,
            "reason": "model declined",
            "rejections": [
                {"listing_id": shown.id, "reason_kind": "contradiction", "requirement": "blue"},
            ],
        },
        {shown.id},
    )
    # Decider rejected the row, so override must not buy it.
    # Rerun slot may return None while opens are queued.
    assert out is None or out.get("action") == "decline"
    assert session.decline_overrides == 0
    line.decide_rerun = 1
    # Without that rejection, a verified row may override.
    out2 = session._normalize_decide(
        line,
        {
            "action": "decline",
            "listing_id": None,
            "quantity": 1,
            "question": None,
            "reason": "model declined",
            "rejections": [],
        },
        {shown.id},
    )
    assert out2 is not None
    assert out2["action"] == "buy"
    assert out2["listing_id"] == shown.id
    assert session.decline_overrides == 1


def test_decline_is_kept_when_every_row_is_blocked():
    session = _session("I need a blue ceramic mug under 1000")
    session.plan["budget"] = {"amount": 1000, "scope": "total"}
    line = _line("ceramic mug", ["blue"])
    sold = _product("p-aaaaaaaaaaaa", price=500, color="blue", title="ceramic mug")
    sold.stock = False
    dear = _product("p-bbbbbbbbbbbb", price=5000, color="blue", title="ceramic mug")
    clash = _product("p-cccccccccccc", price=800, color="red", title="ceramic mug")
    for prod in (sold, dear, clash):
        prod.from_search = True
    line.pool = {sold.id: sold, dear.id: dear, clash.id: clash}
    session.lines = [line]
    line.decide_rerun = 1
    out = session._normalize_decide(
        line,
        {
            "action": "decline",
            "listing_id": None,
            "quantity": 1,
            "question": None,
            "reason": "none fit",
            "rejections": [
                {"listing_id": sold.id, "reason_kind": "out_of_stock", "requirement": ""},
                {"listing_id": dear.id, "reason_kind": "over_cap", "requirement": "1000"},
                {"listing_id": clash.id, "reason_kind": "contradiction", "requirement": "blue"},
            ],
        },
        {sold.id, dear.id, clash.id},
    )
    assert out is not None
    assert out["action"] == "decline"
    assert session.decline_overrides == 0
    assert session._best_soft(line) is None


def test_no_question_when_rows_differ_only_by_brand():
    session = _session("I need a ceramic mug")
    session.plan["budget"] = None
    line = _line("ceramic mug")
    a = _product("p-aaaaaaaaaaaa", price=10, brand="Molusa", title="ceramic mug")
    b = _product("p-bbbbbbbbbbbb", price=12, brand="Saqisa", title="ceramic mug")
    for prod in (a, b):
        prod.from_search = True
    line.pool = {a.id: a, b.id: b}
    session.lines = [line]
    assert agent.preference_pair("brand", ["Molusa", "Saqisa"]) is False
    assert session._option_values(line) == []
    assert session._question(line) is None


def test_question_when_rows_differ_on_an_open_generic_trait():
    session = _session("I need a ceramic mug")
    session.plan["budget"] = None
    line = _line("ceramic mug")
    a = _product("p-aaaaaaaaaaaa", price=10, hue="blue", title="ceramic mug")
    b = _product("p-bbbbbbbbbbbb", price=12, hue="red", title="ceramic mug")
    for prod in (a, b):
        prod.from_search = True
    line.pool = {a.id: a, b.id: b}
    session.lines = [line]
    values = session._option_values(line)
    assert set(values) == {"blue", "red"}
    question = session._question(line)
    assert question is not None
    assert "blue" in question and "red" in question
    assert "hue" not in question.lower()

def test_compact_row_keeps_name_and_marks_unknown_detail():
    prod = _product("p-aaaaaaaaaaaa", price=12, title="Forest Hiking Boots Wide", aisle="footwear boots", color="green")
    prod.aisle = "footwear boots"
    prod.name = "Forest Hiking Boots Wide"
    prod.opened = False
    row = agent.compact_row(prod, needs=["green"], within_cap=True, request="green hiking boots")
    assert row["name"] == "Forest Hiking Boots Wide"
    assert row["aisle"] == "footwear boots"
    assert row["name"] != row["aisle"]
    assert row["detail"] == "unknown"
    assert row["in_stock"] is True
    assert row["within_cap"] is True
    prod.opened = True
    assert agent.compact_row(prod, needs=["green"], within_cap=False)["detail"] == "known"
    assert agent.compact_row(prod, needs=["green"], within_cap=False)["within_cap"] is False


def test_finalists_open_before_decide():
    tools = [
        {
            "name": "look",
            "description": "Open one listing record.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id"],
                "properties": {"id": {"type": "string"}},
            },
        }
    ]
    session = _session("I need a ceramic mug", tools)
    session.plan["budget"] = None
    session.inspect = [
        agent.Tool(
            "look",
            "Open one listing record.",
            tools[0]["parameters"],
        )
    ]
    line = _line("ceramic mug")
    line.category = "drinkware"
    line.paging_done = True
    for i, price in enumerate((9, 10, 11, 12, 13, 14, 15)):
        pid = "p-" + f"{i + 10:012x}"
        prod = _product(pid, price=price, title="ceramic mug", aisle="drinkware")
        prod.aisle = "drinkware"
        prod.from_search = True
        line.pool[prod.id] = prod
    session.lines = [line]
    session._queue_opens(line)
    opened_ids = [pid for _, pid in line.opens]
    assert 5 <= len(set(opened_ids)) <= 8


def test_aisle_audience_veto_blocks_wrong_aisle():
    session = _session("I need ceramic mugs")
    session.plan["budget"] = None
    line = _line("ceramic mug")
    line.category = "drinkware"
    ok = _product("p-aaaaaaaaaaaa", price=10, title="ceramic mug", aisle="drinkware")
    ok.aisle = "drinkware"
    bad = _product("p-bbbbbbbbbbbb", price=8, title="ceramic mug", aisle="kids drinkware")
    bad.aisle = "kids drinkware"
    for prod in (ok, bad):
        prod.from_search = True
    line.pool = {ok.id: ok, bad.id: bad}
    session.lines = [line]
    assert agent.aisle_audience_veto(bad, session.query) is True
    assert agent.aisle_audience_veto(ok, session.query) is False
    assert session._aisle_ok(bad, line) is False
    ranked = session._ranked(line)
    assert ok in ranked
    assert bad not in ranked


def test_veto_logging_on_buy_block():
    session = _session("I need a blue ceramic mug under 1000")
    session.plan["budget"] = {"amount": 1000, "scope": "total"}
    line = _line("ceramic mug", ["blue"])
    sold = _product("p-aaaaaaaaaaaa", price=500, color="blue", title="ceramic mug")
    sold.stock = False
    sold.from_search = True
    line.pool = {sold.id: sold}
    line.chosen = sold
    session.lines = [line]
    session.decide_ok.add(sold.id)
    assert session._final_pass(line) is False
    assert session.veto_counts.get("out_of_stock", 0) >= 1


def test_code_disproved_rejection_is_dropped():
    session = _session("I need a ceramic mug under 5000")
    session.plan["budget"] = {"amount": 5000, "scope": "total"}
    line = _line("ceramic mug")
    prod = _product("p-aaaaaaaaaaaa", price=900, title="ceramic mug")
    prod.from_search = True
    line.pool = {prod.id: prod}
    session.lines = [line]
    guarded = {
        "action": "decline",
        "listing_id": None,
        "quantity": 1,
        "question": None,
        "reason": "over",
        "rejections": [
            {"listing_id": prod.id, "reason_kind": "over_cap", "requirement": "5000"},
        ],
    }
    kept = session._filter_rejections(line, guarded)
    assert kept == []


def test_question_values_must_be_sane_words():
    assert agent.sane_option_value("blue") is True
    assert agent.sane_option_value("A") is False
    assert agent.sane_option_value("9") is False
    assert agent.sane_option_value("ab") is False
    session = _session("I need a ceramic mug")
    session.plan["budget"] = None
    line = _line("ceramic mug")
    a = _product("p-aaaaaaaaaaaa", price=10, hue="A", title="ceramic mug")
    b = _product("p-bbbbbbbbbbbb", price=12, hue="B", title="ceramic mug")
    for prod in (a, b):
        prod.from_search = True
        prod.opened = True
    line.pool = {a.id: a, b.id: b}
    session.lines = [line]
    assert session._option_values(line) == []
    assert session._question(line) is None


def test_no_preference_reply_buys_best_verified_row():
    session = _session("I need a ceramic mug")
    session.plan["budget"] = None
    line = _line("ceramic mug")
    line.category = "drinkware"
    cheap = _product("p-aaaaaaaaaaaa", price=10, hue="blue", title="ceramic mug", aisle="drinkware")
    dear = _product("p-bbbbbbbbbbbb", price=40, hue="red", title="ceramic mug", aisle="drinkware")
    for prod in (cheap, dear):
        prod.aisle = "drinkware"
        prod.from_search = True
        prod.opened = True
    line.pool = {cheap.id: cheap, dear.id: dear}
    line.option_values = ["blue", "red"]
    line.last_keys = ["hue"]
    session.lines = [line]
    session._relax_asked(line)
    assert line.decide is not None
    assert line.decide["action"] == "buy"
    assert line.decide["listing_id"] == cheap.id
    assert line.chosen is cheap


def test_category_phrasing_leads_query_options():
    options = agent.query_options("ceramic mug", ["blue"], None, "drinkware")
    assert options
    assert "drinkware" in options[0]


def test_decide_rows_keep_aisle_match_and_send_at_least_two():
    session = _session("I need drinkware ceramic mugs")
    session.plan["budget"] = None
    line = _line("mug", [])
    line.category = "drinkware"
    a = _product("p-aaaaaaaaaaaa", price=10, title="stone cup", aisle="drinkware")
    a.aisle = "drinkware"
    a.tokens |= agent.tokens("drinkware")
    b = _product("p-bbbbbbbbbbbb", price=12, title="stone cup", aisle="drinkware")
    b.aisle = "drinkware"
    b.tokens |= agent.tokens("drinkware")
    for prod in (a, b):
        prod.from_search = True
    line.pool = {a.id: a, b.id: b}
    session.lines = [line]
    rows = session._decide_rows(line)
    assert len(rows) >= 2

