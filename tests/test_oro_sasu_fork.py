"""Synthetic fixtures for the choice fixes in the sasu fork (invented listings only)."""

from __future__ import annotations

import time

from myagents import oro_sasu_fork as agent

class FakeEnv:
    def __init__(self, store):
        self.step = 0; self.finished = False; self.broke = False
        self.count = 0; self.spent = 0.0; self.paused = 0.0; self.kept = True
        self.calls = []; self.store = store; self.proved = set(); self.unused = 0; self.grouped = 0
    def call(self, name, args):
        self.step += 1; self.count += 1
        self.calls.append((name, args))
        return self.store(name, args, self)
    def foresee(self, a): pass

def make(items, rows, full, brief, budget=None, store=None, msg_limit=3):
    L = agent.Loom.__new__(agent.Loom)
    L.trace = []
    L.max_steps = 30
    L.limits = agent._Limits(30)
    L.started = time.monotonic()
    L.env = FakeEnv(store or (lambda n, a, e: {'observation': {'ok': True}}))
    L.models = None
    L.scope = []; L.model_rows = []; L.step_rows = []
    L.spend_guard = agent._SpendGuard(agent._INFERENCE_HARD, agent._INFERENCE_TIGHT)
    L.cost = 0.0; L.calls = 0; L.waited = 0; L.no_credit = False; L.misses = 0
    L.view = {}; L.tools = []; L.schemas = {}
    for part in (agent.Request, agent.Catalog, agent.Search, agent.Interview, agent.Chains, agent.Follow, agent.Cart, agent.Ending, agent.PickDesk, agent.Loom):
        part._state(L)
    L.items = items
    L.rows = rows; L.full = full
    L.seen_order = list(rows)
    L.brief = brief
    L.budget = budget
    L.msg_limit = msg_limit
    return L

h = type('H', (), {'make': staticmethod(make)})
A = agent


def rec(ident, price, cat, **attrs):
    attrs.setdefault('weight', '2 kg')
    attrs.setdefault('height', '10 cm')
    return {'id': ident, 'title': f'{cat} {ident}', 'price': price, 'category': cat, 'attributes': dict(attrs)}

def rowof(r):
    return {k: v for k, v in r.items() if k != 'attributes'}

def world(recs, search_hits=None):
    db = {r['id']: r for r in recs}
    def store(name, args, env):
        if name == 'show':
            return {'observation': db[args['ref']]}
        if name == 'cart_edit':
            return {'observation': {'ok': True, 'cart': 'x'}}
        if name == 'find':
            return {'observation': {'results': [rowof(db[i]) for i in (search_hits or [])], 'total': len(search_hits or [])}}
        if name in ('buy', 'refuse'):
            env.finished = True
            return {'observation': {'ok': True}, 'finished': True}
        if name == 'say':
            return {'observation': {'reply': 'any other is fine with me'}}
        return {'observation': {'ok': True}}
    return db, store

def build(recs, shown, items, brief, store, cart=None, budget=None):
    rows = {r['id']: rowof(r) for r in recs}
    full = {r['id']: r for r in recs if r['id'] in shown}
    L = h.make(items, rows, full, brief, budget, store)
    L.price_key = 'price'; L.id_key = 'id'
    L.roles = {'cart': 'cart_edit', 'open': 'show', 'search': 'find', 'buy': 'buy', 'refuse': 'refuse', 'ask': 'say'}
    L.schemas = {
        'cart_edit': {'type': 'object', 'properties': {'ref': {'type': 'string'}, 'mode': {'type': 'string', 'enum': ['add', 'remove']}, 'n': {'type': 'integer'}}, 'required': ['ref']},
        'show': {'type': 'object', 'properties': {'ref': {'type': 'string'}}, 'required': ['ref']},
        'find': {'type': 'object', 'properties': {'q': {'type': 'string'}}, 'required': ['q']},
        'say': {'type': 'object', 'properties': {'text': {'type': 'string'}}, 'required': ['text']},
        'buy': {'type': 'object', 'properties': {}}, 'refuse': {'type': 'object', 'properties': {}},
    }
    L.tools = [{'type': 'function', 'function': {'name': n, 'description': n, 'parameters': p}} for n, p in L.schemas.items()]
    L.opened = set(shown)
    L.cart_lines = dict(cart or {})
    L.cart_touched = bool(cart)
    return L

def test_verdicts():
    recs = [rec('p-aaaaaa0', 10, 'lamps', colour='deep green', height='30 cm', finish='matte'), rec('p-bbbbbb0', 12, 'lamps', colour='blue', height='20 cm'), rec('p-cccccc0', 9, 'lamps', size='m')]
    db, store = world(recs)
    L = build(recs, {'p-aaaaaa0', 'p-bbbbbb0', 'p-cccccc0'}, [A.Item('lamp', 'lamps', 1, [])], {'pick': 'any'}, store)
    w = lambda i: L.listing_words(i)
    assert L.need_verdict('p-aaaaaa0', 'colour: green', w('p-aaaaaa0')) is True
    assert L.need_verdict('p-bbbbbb0', 'colour: green', w('p-bbbbbb0')) is False
    assert L.need_verdict('p-cccccc0', 'colour: green', w('p-cccccc0')) is None
    assert L.need_verdict('p-aaaaaa0', 'height: at least 25 cm', w('p-aaaaaa0')) is True
    assert L.need_verdict('p-bbbbbb0', 'height: at least 25 cm', w('p-bbbbbb0')) is False
    assert L.need_verdict('p-aaaaaa0', 'finish: not glossy', w('p-aaaaaa0')) is True
    assert L.need_verdict('p-bbbbbb0', 'colour: not blue', w('p-bbbbbb0')) is False


def test_final_pick_swaps_contradicted_line():
    recs = [rec('p-aaaaaa0', 30, 'lamps', colour='blue', height='10 cm'), rec('p-bbbbbb0', 40, 'lamps', colour='green', height='10 cm'), rec('p-cccccc0', 20, 'lamps', colour='green', height='12 cm'), rec('p-dddddd0', 15, 'lamps', colour='red', height='12 cm')]
    db, store = world(recs)
    L = build(recs, {'p-aaaaaa0', 'p-bbbbbb0', 'p-dddddd0'}, [A.Item('lamp', 'lamps', 1, ['colour: green'])], {'pick': 'cheapest'}, store, cart={'p-aaaaaa0': 1})
    said = L.pick_round()
    print(said)
    kinds = [(e['kind'], e.get('step')) for e in L.trace]
    print(kinds, L.env.calls)
    assert 'a -> c' in said or "a" in said
    assert any(n == 'cart_edit' for n, _ in L.env.calls)
    assert ('final_pick', 'swapped') in kinds

def test_round_keeps_good_any_pick():
    recs = [rec('p-aaaaaa0', 30, 'lamps', colour='green'), rec('p-cccccc0', 20, 'lamps', colour='green')]
    db, store = world(recs)
    L = build(recs, {'p-aaaaaa0', 'p-cccccc0'}, [A.Item('lamp', 'lamps', 1, ['colour: green'])], {'pick': 'any'}, store, cart={'p-aaaaaa0': 1})
    assert L.pick_round() == ''
    assert not L.env.calls


def _short_world(hits):
    recs = [rec('p-aaaaaa0', 30, 'lamps', colour='blue', height='10 cm'), rec('p-dddddd0', 15, 'lamps', colour='red', height='12 cm'), rec('p-cccccc0', 20, 'lamps', colour='green', height='12 cm')]
    db, store = world(recs, hits)
    L = build(recs, {'p-aaaaaa0', 'p-dddddd0'}, [A.Item('lamp', 'lamps', 1, ['colour: green'])], {'pick': 'cheapest'}, store)
    L.rows.pop('p-cccccc0')
    L.seen_order = [i for i in L.seen_order if i in L.rows]
    L.searched = [{'q': 'lamps green'}]
    L.msg_limit = 3
    L.hear = lambda batch, models=None, sizes=None: {'drop': [{'item': 1, 'property': 'colour'}]}
    return L

def test_guard_broadens_then_asks_then_declines():
    L = _short_world(['p-cccccc0'])
    assert L.short_items() == [1]
    said = L.shortfall_guard()
    stages = [(e['kind'], e.get('stage')) for e in L.trace if e['kind'] == 'no_match_guard']
    print(said, stages)
    assert stages[0] == ('no_match_guard', 'broaden') and 'p-cccccc0' in said
    L2 = _short_world([])
    L2.hear = lambda batch, models=None, sizes=None: {}
    said = L2.shortfall_guard()
    print(said, [(e['kind'], e.get('stage')) for e in L2.trace], L2.env.calls)
    assert any(n == 'say' for n, _ in L2.env.calls) and said == ''
    assert L2.shortfall_guard() == ''
    assert [e['stage'] for e in L2.trace if e['kind'] == 'no_match_guard'][-1] == 'decline'

def test_rescue_buys_seen_acceptable():
    recs = [rec('p-aaaaaa0', 30, 'lamps', colour='green'), rec('p-dddddd0', 15, 'lamps', colour='red')]
    db, store = world(recs)
    L = build(recs, {'p-aaaaaa0', 'p-dddddd0'}, [A.Item('lamp', 'lamps', 1, ['colour: green'])], {'pick': 'cheapest'}, store)
    said = L.decline_rescue()
    print(said, L.env.calls)
    assert 'p-aaaaaa0' in said and L.env.calls[-1][1]['ref'] == 'p-aaaaaa0'
    assert [e.get('stage') for e in L.trace if e['kind'] == 'decline_rescue'] == ['seen']

def test_rescue_nothing_to_buy_then_reserved_ask():
    recs = [rec('p-aaaaaa0', 30, 'lamps', colour='blue', size='m'), rec('p-dddddd0', 15, 'lamps', colour='red', size='l')]
    db, store = world(recs)
    L = build(recs, {'p-aaaaaa0', 'p-dddddd0'}, [A.Item('lamp', 'lamps', 1, ['colour: green'])], {'pick': 'cheapest'}, store)
    L.hear = lambda batch, models=None, sizes=None: {'needs': [{'item': 1, 'need': 'size: m'}]}
    assert L.decline_rescue() == ''
    said = L.reserved_ask()
    print(said, L.env.calls)
    assert 'size' in said or any(
        n == 'say' and 'size' in str(a.get('text', '')) for n, a in L.env.calls
    )
    assert L.items[0].told == ['size: m'] or any(n == 'say' for n, _ in L.env.calls)
    assert L.reserved_ask() == ''


def test_finish_rescues_before_declining():
    recs = [rec('p-aaaaaa0', 30, 'lamps', colour='green'), rec('p-dddddd0', 15, 'lamps', colour='red')]
    db, store = world(recs)
    L = build(recs, {'p-aaaaaa0', 'p-dddddd0'}, [A.Item('lamp', 'lamps', 1, ['colour: green'])], {'pick': 'cheapest', 'buy_args': {}, 'refuse_args': {}}, store)
    L.finish()
    names = [n for n, _ in L.env.calls]
    print(names, [e['kind'] for e in L.trace])
    assert 'buy' in names and 'refuse' not in names
    assert names.index('cart_edit') < names.index('buy')

def test_finish_declines_when_nothing_seen_fits():
    recs = [rec('p-aaaaaa0', 30, 'lamps', colour='blue'), rec('p-dddddd0', 15, 'lamps', colour='red')]
    db, store = world(recs)
    L = build(recs, {'p-aaaaaa0', 'p-dddddd0'}, [A.Item('lamp', 'lamps', 1, ['colour: green'])], {'pick': 'cheapest', 'buy_args': {}, 'refuse_args': {}}, store)
    L.searched = [{'q': 'lamps'}]
    L.hear = lambda batch, models=None, sizes=None: {}
    L.finish()
    names = [n for n, _ in L.env.calls]
    print(names, [(e['kind'], e.get('stage')) for e in L.trace])
    assert 'buy' not in names and names[-1] == 'refuse'



def test_buy_holds_and_refuse_holds_reach_new_code():
    recs = [rec('p-aaaaaa0', 30, 'lamps', colour='blue'), rec('p-cccccc0', 20, 'lamps', colour='green')]
    db, store = world(recs)
    L = build(recs, {'p-aaaaaa0', 'p-cccccc0'}, [A.Item('lamp', 'lamps', 1, ['colour: green'])], {'pick': 'cheapest', 'buy_args': {}, 'refuse_args': {}}, store, cart={'p-aaaaaa0': 1})
    held = L.buy_guards()
    print(held)
    assert held.startswith("Not run yet. Aura's final pick pass")
    L2 = build(recs, {'p-aaaaaa0', 'p-cccccc0'}, [A.Item('lamp', 'lamps', 1, ['colour: green'])], {'pick': 'cheapest', 'buy_args': {}, 'refuse_args': {}}, store)
    turn = L2.refuse_guards()
    print(turn)
    assert turn and 'p-cccccc0' in turn

def test_mismatch_ends_without_purchase():
    recs = [rec('p-aaaaaa0', 30, 'lamps', colour='blue'), rec('p-dddddd0', 15, 'lamps', colour='red')]
    db, store = world(recs)
    L = build(recs, {'p-aaaaaa0', 'p-dddddd0'}, [A.Item('lamp', 'lamps', 1, ['colour: green'])], {'pick': 'cheapest', 'buy_args': {}, 'refuse_args': {}}, store, cart={'p-aaaaaa0': 1})
    L.searched = [{'q': 'lamps'}]
    L.hear = lambda batch, models=None, sizes=None: {}
    L.pick_round()
    assert L.pick_flagged == [] 
    L.verdicts[L.check_key(['p-aaaaaa0'])] = False
    L.pick_cache.clear(); L.pick_mark = None
    L.pick_round()
    assert L.pick_flagged == [1]
    out = L.end_for_mismatch()
    assert 'ended without a purchase' in out and L.env.calls[-1][0] == 'refuse'

