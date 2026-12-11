"""Pre-buy basket review and pre-refusal sweep on the v0 core."""

from __future__ import annotations

import json

from myagents import oro_v0_core as agent
from test_oro_v0_core import FakeStore, StubModel, _line, _listing, _product, _session


class ReaderStub(StubModel):
    """Adds scripted answers for the basket review and the refusal sweep."""

    def __init__(self, store, review=None, sweep=None):
        super().__init__(store, None)
        self.review = review
        self.sweep = sweep
        self.seen_prompts: list[tuple[str, str]] = []

    def post(self, path, json_data=None, **kw):
        data = json_data or {}
        if path != "/environment/call":
            system = data["messages"][0]["content"]
            user = data["messages"][-1]["content"]
            if system == agent.BASKET_REVIEW_CONTRACT:
                self.seen_prompts.append(("review", user))
                reply = self.review(user, data["model"]) if self.review else None
            elif system == agent.REFUSE_SWEEP_CONTRACT:
                self.seen_prompts.append(("sweep", user))
                reply = self.sweep(user) if self.sweep else None
            elif '"task": "roles"' in user and any(t["function"]["name"] == "hold" and "action" in t["function"]["parameters"]["properties"] for t in self.store.tools):
                reply = {"enums": {"hold": {"action": {"add": "add", "remove": "remove"}}}}
            else:
                return super().post(path, json_data, **kw)
            if reply is None:
                return None
            return {"choices": [{"message": {"content": json.dumps(reply)}}]}
        return super().post(path, json_data, **kw)


class RemovableStore(FakeStore):
    """A store whose hold tool also takes a removal verb."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for tool in self.tools:
            fn = tool["function"]
            if fn["name"] == "hold":
                fn["parameters"]["properties"]["action"] = {"type": "string", "enum": ["add", "remove"]}
                fn["parameters"]["required"] = ["item_id", "action"]
                fn["description"] = "Add a listing to the basket or remove it again."

    def call(self, name, args):
        if name == "hold" and args.get("action") == "remove":
            self.calls.append((name, args))
            self.held.pop(args["item_id"], None)
            return {"observation": {"ok": True}, "finished": False}
        return super().call(name, args)


def _run(monkeypatch, rows, query, review=None, sweep=None, budget=None, removable=True):
    store = (RemovableStore if removable else FakeStore)(rows, query, budget=budget)
    stub = ReaderStub(store, review, sweep)
    for lane in ("light", "heavy", "spare"):
        monkeypatch.setitem(agent.CLIENTS, lane, stub)
    session = agent.Session(store.problem())
    session.run()
    return store, session, stub


def _bought(store):
    assert store.result is not None and store.result[0] == "buy", store.result
    return sorted(int(key[2:], 16) for key in store.result[1])


def test_contracts_are_fresh_and_bounded():
    assert "ok" in agent.BASKET_REVIEW_CONTRACT and "better" in agent.BASKET_REVIEW_CONTRACT
    for word in ("fits", "set_aside", "open", "quote"):
        assert word in agent.REFUSE_SWEEP_CONTRACT
    assert agent._CALL_CAP == 40


def test_review_passes_and_buys(monkeypatch):
    rows = [_listing(1, "ceramic mug", 900, color="blue"), _listing(2, "ceramic mug", 1200, color="blue")]
    store, session, _stub = _run(monkeypatch, rows, "I need a blue ceramic mug.", review=lambda _u, _m: {"ok": True})
    assert _bought(store) == [1]
    assert session.basket_reviews == 1
    assert session.better_switches == 0


def test_failed_review_blocks_buy_and_switches_to_better_listing_once(monkeypatch):
    rows = [_listing(1, "ceramic mug", 900, color="blue"), _listing(2, "ceramic mug", 1200, color="blue")]
    first = "p-%012x" % 1
    second = "p-%012x" % 2

    def review(user, _model):
        if f"item 1: {first} x1" in user:
            return {"ok": False, "problems": ["wrong"], "bad": [first], "better": [second]}
        return {"ok": True}

    store, session, _stub = _run(monkeypatch, rows, "I need a blue ceramic mug.", review=review)
    assert _bought(store) == [2]
    assert session.better_switches == 1
    assert session.basket_reviews == 2
    assert first in session.review_rejected


def test_unreadable_review_never_blocks(monkeypatch):
    rows = [_listing(1, "ceramic mug", 900, color="blue")]
    store, session, _stub = _run(monkeypatch, rows, "I need a blue ceramic mug.", review=lambda _u, _m: None)
    assert _bought(store) == [1]
    assert session.better_switches == 0


def test_better_listing_must_be_in_pool_and_in_stock(monkeypatch):
    rows = [
        _listing(1, "ceramic mug", 900, color="blue"),
        _listing(2, "ceramic mug", 1200, color="blue", in_stock=False, stock=0),
    ]
    first = "p-%012x" % 1

    def review(user, _model):
        if f"item 1: {first} x1" in user:
            return {"ok": False, "bad": [first], "better": ["p-%012x" % 2, "p-deadbeefdead"]}
        return {"ok": True}

    store, session, _stub = _run(monkeypatch, rows, "I need a blue ceramic mug.", review=review)
    assert session.better_switches == 0
    assert store.result is not None and store.result[0] == "decline"


def _single_line_session(query: str, musts: list[str]) -> tuple[agent.Session, agent.Line]:
    session = _session(query)
    line = _line("mug", musts)
    session.lines = [line]
    return session, line


def test_set_aside_needs_request_quote_and_firm_origin():
    session, line = _single_line_session("A red mug. The strap should be wide for my other bag.", ["color: red", "strap: wide"])
    refused = session.apply_set_aside([{"item": 1, "requirement": "strap: wide", "quote": "strap should be wide for my other bag"}])
    assert refused == set()
    assert "strap: wide" in line.dropped and "strap: wide" not in line.musts
    assert session.set_asides == 1

    session, line = _single_line_session("A red mug.", ["color: red"])
    assert session.apply_set_aside([{"item": 1, "requirement": "color: red", "quote": "blue"}]) == {1}
    assert not line.dropped and session.set_asides == 0

    session, line = _single_line_session("A red mug.", ["color: red"])
    line.need_origin["color: red"] = "shopper_turn"
    assert session.apply_set_aside([{"item": 1, "requirement": "color: red", "quote": "A red mug"}]) == {1}
    assert not line.dropped

    session, line = _single_line_session("A red mug.", ["color: red"])
    line.need_origin["color: red"] = "cross_listing"
    assert session.apply_set_aside([{"item": 1, "requirement": "color: red", "quote": "A red mug"}]) == {1}

    session, line = _single_line_session("A mug under 40.", ["under 40"])
    assert session.apply_set_aside([{"item": 1, "requirement": "under 40", "quote": "under 40"}]) == {1}
    assert not line.dropped


def _sweep_session(query="a blue mug"):
    session, line = _single_line_session(query, [])
    session.refuse_tool = object()  # type: ignore[assignment]
    first = _product("p-aaaaaaaaaaaa", price=5, title="mug", color="red")
    second = _product("p-bbbbbbbbbbbb", price=7, title="mug", color="blue")
    for prod in (first, second):
        prod.from_search = True
        prod.opened = True
        line.blocked.add(prod.id)
    line.pool = {first.id: first, second.id: second}
    line.paging_done = True
    return session, line, first, second


def test_sweep_puts_a_named_fit_back_in_play():
    session, line, _first, second = _sweep_session()
    session._ask_json = lambda role, contract, body, lanes=None: {  # type: ignore[method-assign]
        "fits": {"1": [second.id]},
        "set_aside": [],
        "open": [],
        "reason": "blue",
    }
    assert session._choose(line) is None
    assert session.sweep_before_refuse() is False
    assert session.refuse_sweeps == 1
    assert line.chosen is second
    assert session._choose(line) is second
    assert second.id in session.decide_ok
    assert session.sweep_before_refuse() is True


def test_sweep_runs_once_per_state_and_allows_refusal_without_fits():
    session, line, _first, _second = _sweep_session()
    calls = []

    def ask(role, contract, body, lanes=None):
        calls.append(role)
        return {"fits": {}, "set_aside": [], "open": [], "reason": "none"}

    session._ask_json = ask  # type: ignore[method-assign]
    assert session.sweep_before_refuse() is True
    assert session.sweep_before_refuse() is True
    assert calls == ["sweep"]


def test_sweep_discards_fits_when_set_aside_lacks_request_proof():
    session, line, _first, second = _sweep_session("a blue mug")
    line.musts = ["color: blue"]
    line.hard_musts = ["color: blue"]
    session._ask_json = lambda role, contract, body, lanes=None: {  # type: ignore[method-assign]
        "fits": {"1": [second.id]},
        "set_aside": [{"item": 1, "requirement": "color: blue", "quote": "red"}],
        "open": [],
    }
    assert session.sweep_before_refuse() is True
    assert not line.dropped and session.set_asides == 0


def test_sweep_honors_a_proven_set_aside_with_its_fit():
    session, line, _first, second = _sweep_session("a mug, and a strap that is wide for my other bag")
    line.musts = ["strap: wide"]
    line.hard_musts = ["strap: wide"]
    session._ask_json = lambda role, contract, body, lanes=None: {  # type: ignore[method-assign]
        "fits": {"1": [second.id]},
        "set_aside": [{"item": 1, "requirement": "strap: wide", "quote": "strap that is wide for my other bag"}],
        "open": [],
    }
    assert session.sweep_before_refuse() is False
    assert "strap: wide" in line.dropped
    assert session.set_asides == 1


def test_sweep_ignores_sold_out_and_unknown_ids():
    session, line, first, second = _sweep_session()
    second.stock = False
    session._ask_json = lambda role, contract, body, lanes=None: {  # type: ignore[method-assign]
        "fits": {"1": [second.id, "p-ffffffffffff"]},
        "set_aside": [],
        "open": [],
    }
    assert session.sweep_before_refuse() is True
    assert not session.refuse_candidates


def test_pinned_pick_respects_code_vetoes():
    session, line = _single_line_session("a mug", [])
    good = _product("p-aaaaaaaaaaaa", price=5, title="mug")
    sold = _product("p-bbbbbbbbbbbb", price=5, title="mug")
    sold.stock = False
    line.pool = {good.id: good, sold.id: sold}
    session.refuse_candidates = [sold.id, good.id]
    assert session._pinned_pick(line) is good
    session.review_rejected.add(good.id)
    assert session._pinned_pick(line) is None
