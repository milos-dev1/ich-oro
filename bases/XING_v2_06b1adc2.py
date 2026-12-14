from __future__ import annotations
import json
import random
import re
import time
from typing import Any
from src.agent.proxy_client import ProxyClient
import threading
LIGHT = 'anthropic/claude-haiku-5.5'
HEAVY = 'anthropic/claude-sonnet-5.5'
SONNET_EFFORT = 'medium'
HAIKU_EFFORT = 'high'
HAIKU_ROOM = 8000
SPARE = 'openai/gpt-6-luna'
LOOP_CALLS = 42
ALL_CALLS = 60
SPEND_SOFT = 0.055
SPEND_HARD = 0.07
RATES = {'anthropic/claude-haiku-5.5': (0.126, 0.011, 0.457), 'openai/gpt-6-luna': (0.125, 0.01, 0.5)}
HEAVY_RATE = (2.0, 0.2, 10.0)
AUDIT_ROUNDS = 3
AUDIT_ROOM = 0.01


REVIEW_BUY = True
REVIEW_RUNS = 2

KM_LAST_CHANCE = True
KM_LAST_CHANCE_LEFT = 4
REVIEW_ROOM = 45.0
REVIEW_PLACES = 2
AUDIT_LIGHT_TOKENS = 6000
AUDIT_ROW_SLOTS = 3
RANK_ROWS = 10
MONEY_KEY = '\\b(?:price|cost|value|total|subtotal|sum|fee|charge|cents?|dollars?|usd)\\b'
ITEM_AMOUNT_KEY = '\\bitems?\\s+amount\\b|\\bamount\\s+of\\s+(?:items?|units?)\\b'
DOLLAR_UNIT = '\\b(?:dollars?|usd|bucks)\\b|\\$'
CENT_UNIT = '\\bcents?\\b'
KM_SCARCE_PAIR = 2


KM_SCARCE_LISTS = True
KM_SCARCE_FIRST, KM_SCARCE_LAST = 3, 12
KM_PAIR_GENERIC = ('type', 'kind', 'level', 'the', 'for')


V14_OWN_MODEL = True
V14_FIT_WORDS = True
V14_READ_WORDS = True
V14_NAME_UNITS = True
V14_PLAIN_NUMBERS = True
V14_HEAR_REKEY = True
V14_MERGE_NEEDS = True
V14_RELATION_GUARD = True
V14_PAIRING = True
V14_SETTLE_OPENED = True
V14_JUDGE_STEPS = True

V14_UNKNOWN_OK = False
V14_FINISH_LOOK = True
V14_LAST_STEPS = True
V14_SPEND_TAIL = True
V14_NO_REDIRECT = True
V14_SPEND_MORE = 0.012
V14_UNKNOWN_ROOM = 6
V14_NEGATED_BEFORE = "(?:\\bsettle\\s+for|\\bnothing|\\bnone|\\bno|\\bnot(?:\\s+\\w+){0,3}|\\bnever(?:\\s+\\w+){0,3}|n't(?:\\s+\\w+){0,4}|\\bwithout|\\bonly)\\s+$"
V14_SAME_WORDS = '\\b(?:same|identical|exactly|precisely|equal(?:s|led)?|just\\s+like)\\b'
V14_OWNER_KEY = 'shop|store|seller|vendor|brand|maker|make|merchant|manufacturer|sold'
V14_FIT_VERB = '^\\s*(?:fits?|fitting|fitment|suits?|compatib\\w*|goes\\s+with|go\\s+with|works?\\s+with|for\\s+my)\\b'
V14_MODEL_CODE = '\\b[A-Z][A-Za-z]{1,5}[ -]?\\d{2,5}[A-Za-z]?\\b|\\b(?:my|our)\\b'
V14_PAIR_WORDS = '\\b(?:match\\w*|go(?:es)?\\s+(?:well\\s+|together\\s+)?with|(?<!the )(?<!a )pairs?\\s+(?:well\\s+|up\\s+)?with|paired\\s+with|compatible|fits?|suits?|works?\\s+with|counterpart|partner)\\b'
V14_EXCLUDE_WORDS = '\\b(?:unlike|different|differ\\w*|other\\s+than|anything\\s+but|not\\s+the\\s+same|except|instead\\s+of)\\b'
V14_PAIR_HINT = ('This page states a rule that pairs values of this property. Unless the request, in its own words, asks '
                 'for the same or identical value, it asks for the value that rule pairs with the one stated.')


def _v14_fit_must(must: str) -> bool:
    """A must tying the item to a model the shopper has ("fits: AB-6040"), not a clothing fit such as "fit: slim"."""
    prop, _, value = str(must).partition(':')
    return bool(re.search(V14_FIT_VERB, prop, re.I)) and bool(re.search(V14_MODEL_CODE, value))


def _v14_models(item: Any) -> set[str]:
    """The models an item must fit, by code (letters and digits) or, without a code, by the words of the must's va..."""
    out: set[str] = set()
    for must in getattr(item, 'musts', []) or []:
        if _v14_fit_must(must):
            value = must.partition(':')[2]
            codes = {a.upper() + b for a, b in re.findall('\\b([A-Z][A-Za-z]{1,5})[ -]?(\\d{2,5})', value)}
            out |= codes or {' '.join(re.findall('[a-z0-9]+', value.lower()))}
    return out


def _v14_unit_only(word: str, text: str) -> bool:
    """True when the word (or its singular or plural) occurs in the text only right after a number, as a unit."""
    low = ' '.join(str(text).lower().split())
    forms = {word, word + 's', word + 'es'} | ({word[:-1]} if len(word) > 3 and word.endswith('s') else set()) | ({word[:-2]} if len(word) > 4 and word.endswith('es') else set())
    hits = [m.start() for f in forms for m in re.finditer('(?<![a-z0-9])' + re.escape(f) + '(?![a-z0-9])', low)]
    return bool(hits) and all((re.search('\\d\\s*$', low[:h]) for h in hits))


def _v14_asked_label(need: str, asked: Any, replies: list[str], taken: Any=()) -> str:
    """The one asked label (not one already used by another need of this reading or answered "don't mind") whose w..."""
    value = ' '.join(str(need).partition(':')[2].lower().split())
    if not value:
        return ''
    gone = {' '.join(re.findall('[a-z0-9]+', str(t).lower())) for t in taken or ()}
    found: list[str] = []
    for label in asked or ():
        words = [w for w in re.findall('[a-z0-9]+', str(label).lower()) if len(w) > 2]
        if not words or ' '.join(re.findall('[a-z0-9]+', str(label).lower())) in gone:
            continue
        hit = False
        for reply in replies:
            for sentence in re.split('(?<=[.!?;])\\s+', str(reply)):
                low = ' '.join(sentence.lower().split())
                if value in low and all((re.search('(?<![a-z0-9])' + re.escape(w) + 's?(?![a-z0-9])', low) for w in words)):
                    hit = True
                    break
            if hit:
                break
        if hit:
            found.append(str(label))
    found = list(dict.fromkeys(found))
    return found[0] if len(found) == 1 else ''


def _v14_merge_told(obj: Any, number: int, need: str) -> tuple[str, bool]:
    """A restated need of an item's property (one wording's words inside the other's, at least two words): one nee..."""
    item = obj.items[number - 1]
    prop, _, value = need.partition(':')
    key = ' '.join(re.findall('[a-z0-9]+', prop.lower()))
    new = set(re.findall('[a-z0-9]+', value.lower()))
    for index, old in enumerate(item.told):
        old_prop, _, old_value = old.partition(':')
        if old in item.dropped or ' '.join(re.findall('[a-z0-9]+', old_prop.lower())) != key:
            continue
        had = set(re.findall('[a-z0-9]+', old_value.lower()))
        small, big = (new, had) if len(new) <= len(had) else (had, new)
        if len(small) < 2 or not small <= big:
            continue
        if len(new) <= len(had):
            return (old, False)
        item.told[index] = need
        obj.refs = [(n, need if (n == number and m == old) else m) for n, m in obj.refs]
        for table in ('ref_values', 'ref_wanted'):
            got = obj.__dict__.get(table)
            if isinstance(got, dict):
                got.pop(old, None)
        return (need, True)
    return ('', False)


def _v14_rule_pairs(obj: Any, need: str, ident: str, value: str) -> bool:
    """The chain's last page states a pairing rule for this property and value, and the words the need comes from..."""
    record = obj.full.get(ident) or obj.rows.get(ident)
    prop = _partner_words(need.partition(':')[0])
    if not record or not prop or not any((prop & _partner_words(s) for s in _pair_sentences(record, value))):
        return False
    told = any((need in it.told for it in obj.items))
    if told:
        words = need.partition(':')[2]
    else:
        said = _partner_words(need)
        sentences = [s for s in re.split('(?<=[.!?;])\\s+', str(obj.request or '')) if prop & _partner_words(s)]
        words = max(sentences, key=lambda s: len(said & _partner_words(s)), default='')
    return bool(re.search(V14_PAIR_WORDS, words, re.I)) and not re.search(V14_SAME_WORDS, words, re.I) and not re.search(V14_EXCLUDE_WORDS, words + ' ' + need, re.I)


def _v14_chain_reached(obj: Any, need: str) -> bool:
    """A page of this pointer requirement's chain was opened: a chain link the trail reader named, or a page whose..."""
    low = ' '.join(need.lower().split())
    got = obj.__dict__.get('trail_got')
    if isinstance(got, dict):
        for chain in _items(got.get('chains')):
            if isinstance(chain, dict) and str(chain.get('need') or '').strip() == need and any((isinstance(link, dict) and str(link.get('id') or '').strip() in obj.opened for link in _items(chain.get('links')))):
                return True
    for ident in obj.opened:
        record = obj.full.get(ident) or obj.rows.get(ident) or {}
        for key, value in record.items():
            if isinstance(value, str) and 3 <= len(value.strip()) <= 40 and re.search(V14_OWNER_KEY, str(key), re.I) and re.search('(?<![a-z0-9])' + re.escape(' '.join(value.lower().split())) + '(?![a-z0-9])', low):
                return True
    return False


V14_LIVE_LOOPS = True
V14_PARTNER_WANTED = True
V14_RANGE_VALUES = True
V14_REFUSAL_ROOM = False
V14_TOTAL_SPARE = False


V14_PRICE_ORDER = True


V14_WORD_CAP = False

V14_OVER_BUDGET = True
V14_OPEN_BEFORE_DECLINE = True
V14_REVIEW_WINDOW = True
V14_TITLE_GUIDE = True
V14_CHEAP_VIEW = True
V14_PAIR_RESCUE = True
V14_FAST_LONG = True
V14_QUERY_WORDS = True
V14_QUERY_NOUN = False

V14_JOIN_WORDS = '(?:and|or|an?|the|of|for|with)'
V14_QUERY_REWRITES = True

V14_REWRITE_EACH = 1
V14_REWRITE_SHORT = 60
V14_SORTED_MIN = 5
V14_SORTED_VOTES = 4
V14_VIEW_ROWS = 5
V14_REFUSAL_KEEP = 6
V15_PROOF_FIX = True
V15_POINTER_PROP = True
V15_STRIP_AS = True
V15_OLD_PRICE = False
V15_PAGE_TYPE = True
V15_PAGE_GUARD = True
V15_LONG_EFFORT = True
V15_LONG_BURST = True
V15_BURST_SPAN = 8
V15_BURST_PAGES = 1
V15_BURST_OPENS = 2
V15_BURST_KEEP = 12
V15_BURST_SHARE = 6
V15_BURST_LATE = 3
V15_BURST_BY = 200.0

V15_ASK_FIRST = True

V15_ASK_CAP = 2

V15_LATE_SWEEP = True


V16_STRICT_RESCUE = True


V16_OBJECTIVE = True

V16_TYPED_ASK = True

V16_BUDGET_GUARD = True
V16_PROFILE_LOG = True
V16_COVERAGE = True

V16_HOLD_KIND = True
V16_OPEN_STEP = 2
V16_OPEN_MAX = 15
V16_OPEN_PAGES = 4
V16_OPEN_SHARE = 3
V16_OPEN_BY = 60.0
V16_COVER_ROOM = 45.0
V16_HOLD_ROOM = 45.0
V16_HARD_HOLDS = 2
V16_FIX_STEPS = {'missing': 2, 'extra': 1, 'count': 2, 'sold': 2, 'budget': 2}
V16_QUERY_TYPED = True
V16_PLAN_ALTS = True


V16_ALT_MAX = 2
V16_ALT_PAIR = True
V16_ALT_ROOM = 30.0
V16_ALT_PACE = 30.0
V16_PLAIN_NOT = ('\\d|\\b(?:at least|at most|least|most|under|over|below|above|between|up to|no more|no less|max|min|not|no|non|'
                 'except|other than|anything but|without|any|either|or|nor|than|within|precisely|exactly|value|page|listing|same|'
                 'match|matches|matching|like|compatible|fits?|fit|goes|works|suits?|unlike)\\b')
V16_PRICE_WORDS = '\\b(?:price|prices|priced|cost|costs|costly|expensive|pricey|dear|dearest|cheap|cheaper|cheapest|money)\\b'


V17_LEFT_RECORDS = True

V17_SAME_PRICE_OFF = True

V17_REPLY_NOTES = True

V17_LAST_CART = True


V17_CAP_PROBE = True

V17_WALK_FIRST = True

V17_WALK_KEEP = 3
V17_WALK_CALLS = 5
V17_PROBE_CALLS = 3
V17_EVERY_ITEM = True
V17_ITEM_PAGES = True

V17_SET_MARKS = True

V17_DEADLINE = True


V18_REFUSAL_FIX = True


V18_WRAP_MARGIN = 8.0
V18_REREAD_REFUSED = True

V18_OUT_HOLD = True

V18_END_BY_CART = True


V18_MISSING_NAMED = True
V18_AUDIT_PER_ITEM = True

V18_FIRST_CART = True

V18_NO_FIGURE = True
V18_PLAIN_QUERY = True
V18_PAGE_ON_KIND = True

V18_KIND_SHARE = 0.5

V18_GROUP_ASK = False


V18_GROUP_MOST = 3
V18_HINT_VOID = True

V18_CLUE_ALONE = False


V18_ASK_EARLY = True
V18_ASK_SHARE = 0.4
V18_TRAIL_CAP = False


V18_TRAIL_SHARE = 0.3
V18_VALUE_TEST = True

V18_NO_END_RESERVE = True


V20_LABEL_KEY = True


V20_DESC_SEEN = True

V20_TIE_FOLD = True


V20_SAME_SEARCH = True


V20_GENERIC = {'type', 'kind', 'sort', 'style', 'form', 'format', 'variety', 'option'}
V20_NEGATION = 'not|no|non|never|nothing|none|without|except|avoid|anything but|free|other than|instead of'


def _v20_roots(text):
    """Roots of a text's words (as _km_roots), British -our spelled -or."""
    return {w[:-3] + 'or' if w.endswith('our') else w for w in _km_roots(text)}


def _v20_prop(text):
    """A property's words for sameness."""
    return frozenset(_v20_roots(text) or {_km_words(text)})


def _v20_label_key(obj, number, label, table):
    """The item's read store key a long planner label names: first a key all of whose words are in the label (the..."""
    words = _v20_roots(label)
    first = _v20_roots(label.split()[0]) if label.split() else set()
    rows = [(key, carried) for lbl, key, carried, _ in table if obj.owner_of(lbl) == number]
    if not rows and len(obj.items) == 1:
        rows = [(key, carried) for _, key, carried, _ in table]
    best = None
    for key, carried in rows:
        kw = _v20_roots(key)
        if not kw or _km_id_key(key) or re.search(KM_CATCH_ALL, key):
            continue
        full = kw <= words
        lead = bool(first) and not first & V20_GENERIC and first <= kw and kw - first <= V20_GENERIC
        if not (full or lead):
            continue
        score = (full, len(kw & words), -len(kw - words), carried if isinstance(carried, (int, float)) else 0)
        if best is None or score > best[0]:
            best = (score, _km_words(key))
    return best[1] if best else ''


def _v20_word(w):
    return w[:-1] if len(w) > 3 and w.endswith('s') and not w.endswith('ss') else w


def _v20_tokens(text):
    """Words and numbers of a text, plural 's' dropped ('16mm' gives '16' and 'mm')."""
    return {_v20_word(w) for w in re.findall('[a-z]+|\\d+(?:\\.\\d+)?', str(text).lower())}


def _v20_content(text):
    """The words of a value that carry it: bound phrases ('at most'), function words and single letters left out."""
    plain = re.sub('\\b(?:' + KM_BOUND + ')\\b', ' ', str(text).lower())
    return {w for w in _v20_tokens(plain) if len(w) >= 2 and not re.fullmatch(KM_STOP_RX, w)}


def _v20_value_seen(obj, number, value):
    """One seen listing of the item's own department (search row or opened page) states every content word and number"""
    words = _v20_content(value)
    if not words or not 1 <= number <= len(obj.items):
        return False
    item = obj.items[number - 1]
    cat_key = obj.category_key()
    for ident in list(dict.fromkeys(list(obj.full) + list(obj.rows))):
        records = [r for r in (obj.full.get(ident), obj.rows.get(ident)) if isinstance(r, dict)]
        if not records:
            continue
        if cat_key and not any(obj.owns(item, str(r.get(cat_key) or '')) for r in records if r.get(cat_key)):
            continue
        try:
            text = ' '.join(json.dumps(r, default=str) for r in records)
        except (TypeError, ValueError):
            continue
        if words <= _v20_tokens(text):
            return True
    return False


def _v20_clauses(reply):
    """The reply's clauses as word lists in order: split at sentence ends, semicolons, new lines, "but", a comma b..."""
    out = []
    bound = '[.!?;]+(?:\\s+|$)|\\n+|\\bbut\\b|,\\s*(?:and|plus|also|while)\\b|\\band\\s+(?:it|they|i|we|she|he|also)\\b'
    for part in re.split(bound, str(reply).lower()):
        words = [_v20_word(w) for w in re.findall('[a-z]+|\\d+(?:\\.\\d+)?', part)]
        if words:
            out.append(words)
    return out


def _v20_after_tie(reply, tie):
    """The words said after the tie in the clause that states it (the clause sharing the most words with the tie's"""
    want = _v20_content(str(tie.get('need') or '').partition(':')[2])
    best, hits = None, 0
    for words in _v20_clauses(reply):
        got = len(want & set(words))
        if got > hits:
            best, hits = words, got
    if not best:
        return set()
    marks = [i for i, w in enumerate(best) if w in ('same', 'identical') or w.startswith('match')]
    start = marks[0] if marks else min(i for i, w in enumerate(best) if w in want)
    return set(best[start + 1:])


def _v20_tie_fold(obj, got, sent):
    """White's tie rule. When a single reply ties a property of an item to another listing ("the same brand as the..."""
    if not V20_TIE_FOLD or len(sent) != 1 or not isinstance(got, dict):
        return got
    needs = [e for e in _km_items(got.get('needs')) if isinstance(e, dict)]
    if len(needs) < 2:
        return got
    count = len(obj.items)
    item_of = lambda e: min(max(1, _km_count(e.get('item')) or 1), count)
    ties = [e for e in needs if e.get('points') is True and ':' in str(e.get('need') or '')]
    if not ties:
        return got
    after = {id(t): _v20_after_tie(sent[0][2], t) for t in ties}
    kept, folded = [], {}
    for entry in needs:
        tie = next((t for t in ties if item_of(t) == item_of(entry)), None) if entry.get('points') is not True else None
        prop, _, value = str(entry.get('need') or '').partition(':')
        words = _v20_content(value)
        plain = value.lower()
        firm = bool(re.search('\\d', plain) or re.search('\\b(?:' + KM_BOUND + '|under|over|below|above|max|min)\\b', plain)
                    or re.search('\\b(?:' + V20_NEGATION + ')\\b', plain))
        own = tie is not None and _v20_prop(prop) == _v20_prop(str(tie['need']).partition(':')[0])
        if tie is None or own or firm or not prop.strip() or not words or not words <= after[id(tie)]:
            kept.append(entry)
            continue
        folded.setdefault(id(tie), []).append(f'{prop.strip()} {value.strip()}')
    if not folded:
        return got
    for tie in ties:
        have = _v20_tokens(tie['need'])
        extra = [d for d in folded.get(id(tie), []) if not _v20_content(d) <= have]
        if extra:
            tie['need'] = str(tie['need']).rstrip() + ' (the listing with ' + ', '.join(extra) + ')'
    obj.__dict__['v20_folds'] = obj.__dict__.get('v20_folds', 0) + sum(len(v) for v in folded.values())
    got['needs'] = kept
    return got


def _v20_state(obj):
    return (obj.__dict__.get('version'), len(obj.__dict__.get('notes') or []), obj.__dict__.get('refused_at'))


def _v20_carted(obj):
    """Something was carted or bought this episode: the store may since have changed a carted line silently."""
    return bool(obj.__dict__.get('cart_touched') or obj.__dict__.get('cart_lines') or obj.__dict__.get('buys'))


def _v20_key(obj, name, args):
    """A search's key: every argument, strings lower-cased with spaces collapsed; the page argument left out only..."""
    schemas = obj.__dict__.get('schemas') if isinstance(obj.__dict__.get('schemas'), dict) else {}
    spec = (schemas.get(name) or {}).get('properties') or {}
    page = (obj.__dict__.get('page_args') or {}).get(name)
    kept = {}
    for key, value in args.items():
        if key == page and isinstance(value, int) and not isinstance(value, bool):
            rule = spec.get(key) if isinstance(spec.get(key), dict) else {}
            first = rule.get('default', rule.get('minimum', 1))
            if value == first:
                continue
        kept[key] = ' '.join(value.lower().split()) if isinstance(value, str) else value
    return name + json.dumps(kept, sort_keys=True, default=str)


def _v20_reuse(obj, name, args):
    """The earlier result of the same search at the same store state, once per real search, while nothing is carted:"""
    if not V20_SAME_SEARCH or name != obj.roles.get('search') or obj.finished or not isinstance(args, dict) or _v20_carted(obj):
        return None
    try:
        mark = _v20_key(obj, name, args)
    except Exception:
        return None
    memo = obj.__dict__.setdefault('v20_search', {})
    kept = memo.get(mark)
    if not kept or kept[0] != _v20_state(obj) or kept[2] >= 1:
        return None
    memo[mark] = (kept[0], kept[1], kept[2] + 1)
    obj.__dict__['v20_reused'] = obj.__dict__.get('v20_reused', 0) + 1
    obj.__dict__['said_no'] = False
    return {'observation': json.loads(kept[1]), 'finished': False, 'step': obj.step}


def _v20_keep(obj, name, args, seen):
    """Keeps a real search's result that holds listings for _v20_reuse (none once something is carted)."""
    if not V20_SAME_SEARCH or name != obj.roles.get('search') or not isinstance(args, dict) or _v20_carted(obj):
        return
    if not isinstance(seen, (dict, list)) or _km_failed(seen) or (isinstance(seen, dict) and seen.get('error')):
        return
    try:
        if not obj.records_in(seen):
            return
        mark = _v20_key(obj, name, args)
        text = json.dumps(seen)
    except Exception:
        return
    obj.__dict__.setdefault('v20_search', {})[mark] = (_v20_state(obj), text, 0)


V21_QTY_LIST = True
V21_QTY_GUARD = True
V21_DROP_SEARCH = True
V21_DROP_CALLS = 2
V21_DROP_ROOM = 6


def _v21_list_cart(obj):
    """The cart tool whose argument is a list of entries, each with a listing id (string) and a count (integer): ..."""
    name = obj.roles.get('cart') or ''
    props = (obj.schemas.get(name) or {}).get('properties') or {}
    for key, spec in props.items():
        shape = spec.get('items') if isinstance(spec, dict) and 'array' in _kinds(spec) else None
        if isinstance(shape, dict) and isinstance(shape.get('properties'), dict):
            inner = shape['properties']
            id_key = next((k for k, s in inner.items() if isinstance(s, dict) and 'string' in _kinds(s) and 'enum' not in s), None)
            count_key = next((k for k, s in inner.items() if isinstance(s, dict) and 'integer' in _kinds(s)), None)
            return (name, key, id_key, count_key) if id_key and count_key else None
    return None


def _v21_fix_counts(obj, wrong):
    """V21_QTY_LIST: count_fixes' wrong counts on a list cart, fixed with ONE cart call that sends the whole ..."""
    shape = _v21_list_cart(obj) if V21_QTY_LIST else None
    if not shape:
        return obj.fix_counts(wrong)
    if not wrong or obj.finished:
        return []
    name = shape[0]
    want = {ident: units for ident, _, units in wrong}
    ids = obj.cart_ids()
    if not ids or any((obj.sold_out(i) for i in ids)):
        return []
    lines = {}
    for ident in ids:
        units = want.get(ident, obj.held_units(ident) or 0)
        if isinstance(units, int) and units > 0:
            lines[ident] = units
    if set(want) - set(lines):
        return []
    calls = obj.cart_calls(lines, [])
    if not calls or len(calls) != 1 or obj.left() < 2:
        return []
    faults: list[str] = []
    args = _shape(calls[0], obj.schemas.get(name), 'args', faults)
    if faults:
        return []
    refused = obj.__dict__.setdefault('v21_qty_refused_marks', set())
    mark = obj.cart_mark()
    if mark in refused:
        return []
    reply = obj.act(name, args)
    if reply is None:
        return []
    seen = reply.get('observation')
    obj.cart_said = _dump(seen)
    obj.cart_said_at = obj.step
    obj.observe(name, seen)
    obj.__dict__['v21_qty_fixes'] = int(obj.__dict__.get('v21_qty_fixes') or 0) + 1
    if _failed(seen) or obj.finished:
        obj.__dict__['v21_qty_refused'] = obj.step
        refused.add(mark)
        return []
    obj.note_cart(name, args)
    return [_dump(args) + ' -> ' + obj.show(seen)[:300]]


def _v21_qty_guard(obj, keep=1):
    """V21_QTY_GUARD: right before a checkout (the buyer's, at any step count, and the wrap-up finish()), a list ..."""
    if not V21_QTY_GUARD or obj.finished or not _v21_list_cart(obj) or obj.left() < 1 + max(1, keep):
        return ''
    try:
        wrong = obj.count_fixes()
    except Exception:
        return ''
    if not wrong:
        return ''
    tried = obj.__dict__.setdefault('v21_qty_tried', set())
    mark = obj.cart_mark()
    if mark in tried:
        return ''
    tried.add(mark)
    return '; '.join(_v21_fix_counts(obj, wrong))


def _v21_drop_words(dropped):
    """Content words of the dropped requirements' values ('occasion: work' gives {'work'})."""
    words = set()
    for need in dropped:
        value = str(need).split(':', 1)[1] if ':' in str(need) else str(need)
        words |= {w for w in re.findall('[a-z0-9]+', value.lower()) if len(w) >= 2 and not re.fullmatch(KM_STOP_RX, w)}
    return words


def _v21_drop_queries(obj, number, dropped):
    """The item's earlier word searches that held a dropped value's word, with those words taken out, newest first."""
    plan = obj.value_template()
    if not plan or not dropped:
        return []
    tool, base, field = plan
    words = _v21_drop_words(dropped)
    if not words:
        return []
    out = []
    for mark, (name, args) in reversed(list((obj.__dict__.get('read_args') or {}).items())):
        text = args.get(field) if name == tool and isinstance(args, dict) else None
        if not isinstance(text, str) or not text.strip():
            continue
        parts = text.split()
        kept = [p for p in parts if re.sub('[^a-z0-9]', '', p.lower()) not in words]
        if len(kept) == len(parts) or not kept:
            continue
        query = ' '.join(kept)
        if query.lower() not in {q.lower() for q in out}:
            out.append(query)
    if not out:
        item = obj.items[number - 1]
        values = [v for v, _ in obj.value_words(number)]
        name_words = [w for w in item.name.split() if re.sub('[^a-z0-9]', '', w.lower()) not in words]
        query = ' '.join(values[:1] + name_words).strip()
        if query:
            out.append(query)
    return out


def _v21_drop_search(obj, lines, dropped, numbers=None):
    """V21_DROP_SEARCH: after a requirement is dropped on a cheapest pick in a store with no price-capped listing ..."""
    plan = obj.value_template()
    if not plan or not (lines or numbers):
        return 0
    tool, base, field = plan
    cat_key = obj.category_key()
    numbers = list(numbers or [])
    for line in ([] if numbers else lines):
        number = obj.owner_of(str((obj.rows.get(line) or {}).get(cat_key) or '')) if cat_key else (1 if len(obj.items) == 1 else 0)
        if number and number not in numbers:
            numbers.append(number)
    ran = 0
    for number in numbers:
        for query in _v21_drop_queries(obj, number, dropped)[:V21_DROP_CALLS]:
            if obj.finished or obj.left() <= obj.tail() + V21_DROP_ROOM - 2 or obj.rushed():
                return ran
            faults: list[str] = []
            args = _shape({**base, field: query}, obj.schemas.get(tool), 'args', faults)
            if faults or obj.call_mark(tool, args) in obj.read_calls:
                continue
            reply = obj.act(tool, args)
            if reply is None:
                return ran
            ran += 1
            obj.observe(tool, reply.get('observation'))
            if V21_DROP_PAGES and not obj.finished:
                obj.more_pages(tool, args, reply.get('observation'))
    obj.__dict__['v21_drop_searches'] = int(obj.__dict__.get('v21_drop_searches') or 0) + ran
    return ran


def _v21_type(obj, key, default=None):
    """One field of the task's type (default before the classifier ran or when it failed)."""
    kind = obj.__dict__.get('v21_type') or {}
    return kind.get(key, default)


V21_END_REPLAN = True
V21_FIT_PROOF = True
V21_DROP_PAGES = True
V21_LINK_TYPED = True
V21_SCARCE_TYPED = True
V21_NO_SINGLE = True
V21_TOTAL_SCAN = True
V21_FIT_VERBS = False


V21_LIMIT_NOT = True
V21_COMBOS = 256
V21_SCARCE_FIRST_ONE = 2
V21_SCARCE_LAST_FREE = 8
V21_SCARCE_LAST_TOLD = 3
V21_SCARCE_LAST_MANY = 5
V21_LINK_SHORT = 6
V21_LINK_ROOMY = 4
V21_TOTAL_STEP = 'Tell the shopper the order total before checking out'
V21_FIT_WORKS = ('works with|compatible with|fits|goes with|pairs with|for use with|made for|designed for' if V21_FIT_VERBS else 'works with|compatible with|fits')
V21_TOTAL_RX = ("\\b(?:grand\\s+|full\\s+|whole\\s+|final\\s+|sub)?totals?\\b|\\bsum\\b|\\bfull\\s+amount\\b|"
                "\\bcomes?\\s+to\\b|\\badds?\\s+up\\b|\\bwhat\\s+(?:i|we)(?:'m|\\s+am|'ll|\\s+will)?\\s+(?:be\\s+)?"
                "(?:paying|pay|spending|owe)\\b|\\bon\\s+the\\s+hook\\s+for\\b")
V21_TOTAL_WHOLE = ("\\b(?:order(?:s|ed|ing)?|cart|basket|everything|it\\s+all|whole|check\\s*(?:ing\\s+)?out|buy|"
                   "buying|bought|purchase|place|placing|pay|paying)\\b")
V21_TOTAL_NOT = ("\\b(?:no\\s+need\\s+to|don'?t|do\\s+not|doesn'?t|does\\s+not|never|not)\\s+(?:\\w+\\s+){0,2}?"
                 "(?:tell|telling|show|showing|know|hear|bother|need|mention|share|care|mind|matter|worry)\\b|\\btotal\\s+(?:number|count|quantity)\\b")
V21_TOTAL_LIMIT = ("\\b(?:messages|steps|questions|calls|moves|turns|tries)\\b|\\b(?:\\d+|one|two|three|four|five|six|seven|eight|nine|ten)\\s+(?:more\\s+)?(?:message|step|question|call|move|turn|try)\\b|\\b(?:each|per|apiece)\\b|"
                   "\\b(?:under|below|within|over|at\\s+most|no\\s+more\\s+than|cap|limit|budget|spend\\s+no)\\b|"
                   "(?<!adds\\s)(?<!add\\s)\\bup\\s+to\\b|\\b(?:cheap\\w*|lowest|lower|least|smallest|minim\\w*|"
                   "maxim\\w*|highest|most)\\b|\\bhow\\s+much\\b.{0,20}\\b(?:holds?|stores?|room|fits?)\\b")


def _v21_scarce_size(obj):
    """C4a: properties per question in a task with 2 messages (KmAsk.scarce_size's typed form)."""
    single = _v21_type(obj, 'basket', 'single' if len(obj.items) <= 1 else 'many') == 'single'
    if obj.msgs_free() > 1:
        return V21_SCARCE_FIRST_ONE if single else KM_SCARCE_FIRST
    if not single:
        return V21_SCARCE_LAST_MANY
    return V21_SCARCE_LAST_FREE if obj.__dict__.get('v21_last_reply') == 'free' else V21_SCARCE_LAST_TOLD


def _v21_link_cap(obj):
    """C3: how many link searches a pointer chain may run: V21_LINK_SHORT for a one-item task with more than 18 ..."""
    if not V21_LINK_TYPED:
        return 3
    single = _v21_type(obj, 'basket', 'single' if len(obj.items) <= 1 else 'many') == 'single'
    left = obj.left()
    if single and left > 18:
        return V21_LINK_SHORT
    if left > 30:
        return V21_LINK_ROOMY
    return 3


V21_TOTAL_NEXT = ('price|prices|cost|costs|amount|bill|charges?|sum|due|owed|spend|spent|payment|paid|value|including|'
                  'of|for|before|after|is|was|will|would|comes?|came|to|with|on|when|once|and|or|so|then|first|please|'
                  'that|you|i|me|us|we|it|here|now')


def _v21_money_total(text):
    """C6: the sentence names the order's money total: 'in total' (a count) is taken out, and a 'total' right befo..."""
    text = re.sub('\\bin\\s+total\\b', ' ', text, flags=re.I)
    for m in re.finditer(V21_TOTAL_RX, text, re.I):
        after = re.match('\\s*([a-z]+)', text[m.end():], re.I)
        if not re.search('totals?$', m.group(0), re.I) or not after or re.fullmatch(V21_TOTAL_NEXT, after.group(1), re.I):
            return True
    return False


def _v21_total_net(obj):
    """C6: when the brief's process steps hold no order-stage total duty, a request sentence that asks to be told,..."""
    try:
        if not V21_TOTAL_SCAN or any((p.get('when') == 'order' and _tells_total(p.get('step', '')) for p in obj.process)):
            return False
        for sentence in re.split('(?<=[.!?])\\s+|\\n+', str(obj.request or '')):
            text = sentence.strip()
            ask = re.search(TELL_WORDS + '|\\b(?:me|i|we|us)\\b[^.]{0,20}\\b(?:hear|know|see|learn)\\b', text, re.I)
            if text and ask and re.search(V21_TOTAL_RX, text, re.I) and _v21_money_total(text) and re.search(V21_TOTAL_WHOLE, text, re.I) and not re.search(V21_TOTAL_LIMIT, text, re.I) and not re.search(V21_TOTAL_NOT, text, re.I):
                obj.process.append({'step': V21_TOTAL_STEP, 'when': 'order', 'messages': 1})
                obj.__dict__['v21_total_added'] = text[:160]
                return True
        return False
    except Exception:
        return False


def _v21_fit_proven(obj, planned):
    """C1b: True when the listings prove every must-fit pair of the task: one device line and its part lines, the ..."""
    if not obj.bound:
        return True
    try:
        index = obj.fit_index()
        marks = index['marks']
        cart = list(planned)
        for part, main in obj.bound:
            devices = [i for i in cart if i in obj.item_ids(main)]
            parts = [i for i in cart if i in obj.item_ids(part)]
            if len(devices) != 1 or not parts:
                return False
            system = obj.link_system(part, main, index)
            if system:
                carrier, _, families = system
                for line in parts:
                    carried, namer = (line, devices[0]) if carrier == part else (devices[0], line)
                    if obj.link_holds(carried, namer, families, index) is not True:
                        return False
                continue
            codes = set((marks.get(devices[0]) or {}).get('codes') or [])
            if not codes:
                return False
            for line in parts:
                works = obj.fit_set(line, index)
                bars = set((marks.get(line) or {}).get('bars') or [])
                if not any((_code_hit(p, c) for p in works for c in codes)) or any((_code_hit(p, c) for p in bars for c in codes)):
                    return False
        return not obj.fit_faults(cart)
    except Exception:
        return False


V21_LIMIT_FIGURE = '\\s+(?:than\\s+)?(?:(?:about|around|roughly|approximately|approx\\.?)\\s+)?[$\\u20ac\\u00a3]?\\s*\\d'


def _v21_limit_cmp(low):
    """C8: 'le' / 'ge' / 'eq' / '' for a requirement's limit text: with one figure, a negated comparison first ..."""
    one = len(re.findall('\\d+(?:[.,]\\d+)?', low)) <= 1
    if one and re.search('\\b(?:no|not|never)\\s+(?:more|greater|higher|larger|bigger|longer|wider|taller|heavier|over|above|exceeding)' + V21_LIMIT_FIGURE, low):
        return 'le'
    if one and re.search('\\b(?:no|not|never)\\s+(?:less|fewer|lower|smaller|shorter|narrower|lighter|under|below)' + V21_LIMIT_FIGURE, low):
        return 'ge'
    return 'ge' if re.search('\\b(?:at least|minimum|min|no less than|or more|and up|over|above|more than)\\b', low) else 'le' if re.search('\\b(?:at most|maximum|max|no more than|up to|or less|under|below|less than)\\b', low) else 'eq' if re.fullmatch('-?[\\d.,]+\\s*[a-z%"]{0,8}', low.strip()) else ''


def _v21_order(obj, ids, held):
    """Listings in the task's pick order: cheapest by price, most / least by the measure, else held lines first."""
    pick = obj.brief.get('pick')
    price = lambda i: obj.price_of(i) or 0.0
    if pick == 'cheapest':
        return sorted(ids, key=price)
    if _v16_measured(obj, ids):
        return _v16_by_objective(obj, sorted(ids, key=price))
    return sorted(ids, key=lambda i: (i not in held, price(i)))


def _v21_product(sizes):
    """Every index tuple over lists of these sizes (itertools.product without the import), at most 4**6 of them."""
    out = [()]
    for size in sizes[:6]:
        out = [r + (k,) for r in out for k in range(size)]
    return out if len(sizes) <= 6 else []


def _v21_end_plan(obj):
    """C1a: cart lines (listing -> units) for every requested item from opened, buyable listings whose pages meet..."""
    cat_key = obj.category_key()
    if not cat_key or not obj.items:
        return {}
    live = {need for _, need in obj.needs_now()}
    if any((need in live and need not in obj.ref_values for _, need in obj.refs)):
        return {}
    held = [i for i in obj.cart_ids() if (obj.held_units(i) or 0) > 0]
    rejected = set()
    for key, value in list((obj.verdicts or {}).items()):
        if value is False:
            rejected.update(str(key).split('#', 1)[0].split('|'))
    for kept in ('plan_rejects', 'review_refusals'):
        for key in list(obj.__dict__.get(kept) or {}):
            rejected.update(str(key).split('#', 1)[0].split('|'))
    lists = []
    for number, item in enumerate(obj.items, 1):
        strict = []
        for ident in dict.fromkeys(held + obj.item_ids(number)):
            if ident not in obj.full or ident in obj.gone or ident in obj.unavailable or obj.sold_out(ident) or (not obj.buyable(ident)) or obj.price_of(ident) is None or ident in rejected or _v18_page_out(obj, ident):
                continue
            if not obj.owns(item, str((obj.rows.get(ident) or obj.full.get(ident) or {}).get(cat_key) or '')):
                continue
            if _v16_fit(obj, ident, number) is not None:
                strict.append(ident)
        ranked = _v21_order(obj, strict, held)
        if not ranked:
            return {}
        lists.append(ranked[:4])
    budget = obj.budget
    capped = isinstance(budget, (int, float)) and (not isinstance(budget, bool)) and budget > 0
    each = obj.brief.get('budget_scope') == 'each'
    price = lambda i: obj.price_of(i) or 0.0
    combos = sorted(_v21_product([len(l) for l in lists]), key=lambda r: (sum(r), r))[:V21_COMBOS]
    for ranks in combos:
        chosen = [lists[k][r] for k, r in enumerate(ranks)]
        if len(set(chosen)) < len(chosen):
            continue
        if capped:
            if each and any((price(i) > budget + 1e-09 for i in chosen)):
                continue
            if not each and sum((price(i) * obj.items[k].qty for k, i in enumerate(chosen))) > budget + 1e-09:
                continue
        if obj.bound and not (V21_FIT_PROOF and _v21_fit_proven(obj, chosen)):
            continue
        return {i: obj.items[k].qty for k, i in enumerate(chosen)}
    return {}


def _v21_replan(obj):
    """C1a: after the store refused an ending call with a note that changed the requirements, order in code the se..."""
    try:
        if not V21_END_REPLAN or obj.finished or obj.broke:
            return (False, '')
        if not obj.roles.get('cart') or not obj.roles.get('buy') or obj.roles.get('cart') not in obj.schemas:
            return (False, '')
        tried = obj.__dict__.setdefault('v21_end_tried', set())
        if obj.version in tried:
            return (False, '')
        plan = _v21_end_plan(obj)
        if not plan or len(plan) < len(obj.items):
            return (False, '')
        if obj.buys and obj.refused_at >= obj.cart_at and set(obj.cart_ids()) == set(plan):
            return (False, '')
        refused_buy = obj.__dict__.get('v21_buy_refused_at')
        if refused_buy is not None and refused_buy >= obj.cart_at and set(obj.cart_ids()) == set(plan):
            return (False, '')
        drop = [i for i in obj.cart_ids() if i not in plan]
        calls = obj.cart_calls(plan, drop)
        if calls is None:
            return (False, '')
        free = obj.msg_used < obj.msg_limit
        order_msg = 1 if free and any((p['when'] == 'order' and p['messages'] > 0 for p in obj.process)) else 0
        if len(calls) + 1 + order_msg > obj.left():
            return (False, '')
        tried.add(obj.version)
        named = ', '.join(plan)
        buys = obj.buys
        done = obj.place_lines(plan, calls, named, 1)
        obj.__dict__['v21_end_runs'] = int(obj.__dict__.get('v21_end_runs') or 0) + 1
        if not done:
            return (False, '')
        if not obj.finished:
            obj.recent = []
            obj.dropped = obj.dropped - set(plan) | set(drop)
            obj.built = list(plan)
        how = 'every requested item has an opened listing whose page meets each requirement in force' + (' and whose codes prove the parts fit' if obj.bound else '')
        text = done.replace('the independent check confirmed ' + named, how + ' (' + named + ')', 1)
        if obj.buys > buys or obj.finished:
            return (True, text)
        return (True, f'Cairn set the cart to {named} ({how}) but the order did not go through: ' + done.split('Store reply: ', 1)[-1])
    except Exception:
        return (False, '')


def _v21_after_refused_end(obj, before, final=False):
    """C1a: an ending call (decline) the store refused with a note that changed the requirements."""
    if not V21_END_REPLAN or obj.finished or obj.version <= before:
        return ''
    if not final and obj.left() > obj.tail() + len(obj.items) + 3:
        return ''
    bought, said = _v21_replan(obj)
    return ('\n[Cairn re-planned the order under the changed requirements] ' + said) if bought else ''


def _v21_refused_note(obj, observation, before, final=False):
    """C1a for finish()'s own decline: read the refusal's notes (run_calls reads them for the buyer's calls), then..."""
    if not V21_END_REPLAN or obj.finished:
        return ''
    meaning = ''
    try:
        lines = obj.loose_lines(observation)
        meaning = obj.take_note(lines) if lines else ''
    except Exception:
        meaning = ''
    said = _v21_after_refused_end(obj, before, final)
    return (('\n[note read] ' + meaning) if meaning else '') + said


def _v15_line_item(obj, text):
    """The one requested item an ask-first line names (0 when it names none or several)."""
    roots = _km_roots(text)
    hits = [n for n, item in enumerate(obj.items, 1) if roots & (_km_roots(item.name) | _km_roots(item.shelf or ''))]
    return hits[0] if len(hits) == 1 else 0


def _v15_plain(text):
    return re.sub('[^a-z0-9]+', ' ', _km_words(str(text)).lower())


def _v15_ask_first_order(obj, hint_order, lanes):
    """Each ask-first line that names one requested item: that item leads the question order, and the item's label"""
    alone = set()
    lead = []
    picked = {}
    for text in [str(x) for x in _km_items(obj.brief.get('ask_first')) if str(x).strip()]:
        number = _v15_line_item(obj, text)
        if not number:
            continue
        words = [w[:-1] if len(w) > 3 and w.endswith('s') else w for w in _v15_plain(text).split()]
        line = frozenset(words)
        held = list(hint_order.get(number) or [])
        pool = held + [x for x in lanes.get(number) or [] if all((_km_words(x) != _km_words(h) for h in held))]
        scored = []
        for order, label in enumerate(pool):
            whole = _km_stem(_v15_plain(label))
            mine = frozenset((w for w in whole if len(w) >= 3))
            if not mine or not mine <= line or re.search(KM_CATCH_ALL, _km_words(label)):
                continue
            scored.append((not whole <= line, -len(mine), min((k for k, w in enumerate(words) if w in mine)), order, label))
        if not scored:
            continue
        best = min(scored)[4]
        if number not in lead:
            lead.append(number)
        if all((_km_words(best) != _km_words(x) for x in picked.get(number, []))):
            picked.setdefault(number, []).append(best)
        alone.add((number, _km_words(best)))
    for number, bests in picked.items():
        held = list(hint_order.get(number) or [])
        opened = [x for x in held if any((_km_words(x) == _km_words(o) for o in (obj.__dict__.get('open_first') or {}).get(number) or []))]
        rest = [x for x in held if x not in opened and all((_km_words(x) != _km_words(b) for b in bests))]
        hint_order[number] = opened + [b for b in bests if all((_km_words(b) != _km_words(o) for o in opened))] + rest
    if lead:
        obj.plan_order[:] = lead + [n for n in obj.plan_order if n not in lead]
    obj.__dict__['v15t_alone'] = alone


def _v15_kind_rows(obj, line):
    """The item a cart line serves and the buyable rows seen of the line's kind (the line included)."""
    cat_key = obj.category_key()
    label = str((obj.rows.get(line) or {}).get(cat_key) or '') if cat_key else ''
    number = obj.owner_of(label) if label else 0
    if not number:
        return (0, label, [])
    kind = label.strip().lower()
    rows = [i for i in obj.seen_order if obj.buyable(i) and obj.price_of(i) is not None and i not in obj.gone and str((obj.rows.get(i) or {}).get(cat_key) or '').strip().lower() == kind]
    return (number, label, rows)


def _v15_rows_judged(obj, line):
    """Cheaper rows of the line's kind can be judged from their titles alone: the line's item has no requirement left"""
    number, _, _ = _v15_kind_rows(obj, line)
    return bool(number) and (not [need for n, need in obj.needs_now() if n == number])


def _v15_one_sweep(obj, line):
    """One price-capped listing of the line's kind below the cheapest listing of that kind seen so far."""
    plan = obj.cap_template()
    number, label, rows = _v15_kind_rows(obj, line)
    if not plan or not number or not label:
        return
    tool, base, shelf, cap = plan
    low = min((obj.price_of(i) for i in rows), default=None)
    if low is None or low < 2:
        return
    limit = int(low) - 1 if float(low).is_integer() else int(low)
    done = obj.__dict__.setdefault('v15t_swept', set())
    if (label.strip().lower(), limit) in done:
        return
    done.add((label.strip().lower(), limit))
    faults = []
    args = _shape({**base, shelf: label, cap: limit}, obj.schemas.get(tool), 'args', faults)
    if faults:
        return
    reply = obj.act(tool, args)
    if reply is not None and (not obj.finished):
        obj.observe(tool, reply.get('observation'))


def _v15_unread_note(obj, ident):
    """The re-pick's mark for a row whose page was not read; after a late sweep it carries the row's title."""
    if not (V15_LATE_SWEEP and obj.__dict__.get('v15_late')):
        return ' (not opened)'
    title = obj.title_key()
    text = ' '.join(str((obj.rows.get(ident) or {}).get(title) or '').split())[:70] if title else ''
    return f' (not opened: {text})' if text else ' (not opened)'

def _v16_plain(need):
    """(property, value) of a requirement whose value is a plain word value (no number, limit, negation, pointer or"""
    prop, _, value = str(need).partition(':')
    prop, value = prop.strip(), value.strip()
    if not prop or not value or len(value.split()) > 4 or re.search(V16_PLAIN_NOT, value, re.I) or re.search(V16_PLAIN_NOT, prop, re.I):
        return None
    return (prop, value)


def _v16_exact(block, prop):
    """Values under the keys that name exactly this property (key spelling and plural ignored)."""
    want = _stem(prop)
    return [str(v) for k, v in block.items() if want and _stem(str(k)) == want and isinstance(v, (str, int, float)) and (not isinstance(v, bool)) and len(str(v)) <= 160]


def _v16_number(text):
    """(number, unit word) of the first figure in a text, else None; "1,000" is a thousand (also "12,345.67"), "1,..."""
    hit = re.search('(-?\\d{1,3}(?:,\\d{3})+(?:\\.\\d+)?|-?\\d+(?:[.,]\\d+)?)\\s*([a-z%"]{1,8})?', str(text).lower())
    if not hit:
        return None
    raw = hit.group(1)
    value = raw.replace(',', '') if re.fullmatch('-?\\d{1,3}(?:,\\d{3})+(?:\\.\\d+)?', raw) else raw.replace(',', '.')
    try:
        return (float(value), hit.group(2) or '')
    except ValueError:
        return None


def _v16_limit_state(block, need):
    """'kept' when the attribute that names the requirement's property states a figure in the same unit that meets..."""
    prop, _, value = str(need).partition(':')
    low = value.strip().lower()
    want = _v16_number(low)
    if not want or not prop.strip():
        return 'unknown'
    cmp = _v21_limit_cmp(low) if V21_LIMIT_NOT else 'ge' if re.search('\\b(?:at least|minimum|min|no less than|or more|and up|over|above|more than)\\b', low) else 'le' if re.search('\\b(?:at most|maximum|max|no more than|up to|or less|under|below|less than)\\b', low) else 'eq' if re.fullmatch('-?[\\d.,]+\\s*[a-z%"]{0,8}', low.strip()) else ''
    if not cmp:
        return 'unknown'
    state = 'unknown'
    for text in _v16_exact(block, prop.strip()):
        have = _v16_number(text)
        if not have or have[1] != want[1]:
            continue
        if (cmp == 'ge' and have[0] < want[0]) or (cmp == 'le' and have[0] > want[0]) or (cmp == 'eq' and abs(have[0] - want[0]) > 1e-09):
            return 'broken'
        state = 'kept'
    return state


def _v16_fit(obj, ident, number):
    """How many requirements an opened listing meets when its page meets every requirement in force for the item:"""
    if ident not in obj.full:
        return None
    block = _fact_block(obj.full.get(ident) or {}) or {}
    needs = [need for owner, need in obj.needs_now() if owner == number]
    if not needs:
        return None
    for need in needs:
        pv = _v16_plain(need)
        if pv:
            vals = _v16_exact(block, pv[0])
            if not vals or not any((Cairn.holds_value(v, pv[1], pv[0]) for v in vals)):
                return None
        elif _v16_limit_state(block, need) != 'kept':
            return None
    return len(needs)


def _v16_measure_at(obj, ident):
    """(value, unit) a listing is ranked by under a most / least pick: its price when the measure is about price,..."""
    measure = str(obj.brief.get('pick_measure') or '').strip()
    if not measure:
        return None
    if re.search(V16_PRICE_WORDS, measure, re.I):
        price = obj.price_of(ident)
        return (float(price), '$') if isinstance(price, (int, float)) and (not isinstance(price, bool)) else None
    block = _fact_block(obj.full.get(ident) or obj.rows.get(ident) or {}) or {}
    want = _stem(measure)
    if not want:
        return None
    keys = [k for k in block if _stem(str(k)) == want] or [k for k in block if _names(want, _stem(str(k))) or _names(_stem(str(k)), want)]
    for key in keys:
        got = _v16_number(block[key])
        if got:
            return got
    return None


def _v16_measure(obj, ident):
    got = _v16_measure_at(obj, ident)
    return got[0] if got else None


def _v16_by_objective(obj, ids):
    """Listings in the order the task's objective prefers: most / least by the measure, compared only within the unit"""
    pick = obj.brief.get('pick')
    ids = list(ids)
    if not (V16_OBJECTIVE and pick in ('most', 'least')):
        return ids
    scored = [(i, _v16_measure_at(obj, i)) for i in ids]
    units = [m[1] for _, m in scored if m]
    if not units:
        return ids
    unit = max(units, key=units.count)
    known = sorted([(i, m[0]) for i, m in scored if m and m[1] == unit], key=lambda s: -s[1] if pick == 'most' else s[1])
    first = [i for i, _ in known]
    return first + [i for i in ids if i not in first]


def _v16_measured(obj, ids):
    """True when the objective can rank these listings (a most / least pick and at least one readable measure)."""
    return V16_OBJECTIVE and obj.brief.get('pick') in ('most', 'least') and any((_v16_measure_at(obj, i) for i in ids))


def _v16_rescue_plan(obj):
    """Cart lines for every item from the strict reading - a cart line or an opened listing of the item's kind whose"""
    cat_key = obj.category_key()
    if not cat_key or not obj.items or obj.bound:
        return {}
    live = {need for _, need in obj.needs_now()}
    if any((need in live and need not in obj.ref_values for _, need in obj.refs)):
        return {}
    held = [i for i in obj.cart_ids() if (obj.held_units(i) or 0) > 0]
    pick = obj.brief.get('pick')
    price = lambda i: obj.price_of(i) or 0.0
    plan = {}
    ranked = []
    for number, item in enumerate(obj.items, 1):
        fits = []
        for ident in list(dict.fromkeys(held + obj.item_ids(number))):
            if ident in plan or ident in obj.gone or ident in obj.unavailable or obj.sold_out(ident) or (not obj.buyable(ident)) or obj.price_of(ident) is None:
                continue
            if not obj.owns(item, str((obj.rows.get(ident) or obj.full.get(ident) or {}).get(cat_key) or '')):
                continue
            stated = _v16_fit(obj, ident, number)
            if stated is not None:
                fits.append((ident, stated))
        if not fits:
            return {}
        ids = [i for i, _ in fits]
        if pick == 'cheapest':
            order = sorted(ids, key=price)
        elif _v16_measured(obj, ids):
            order = _v16_by_objective(obj, sorted(ids, key=price))
        else:
            order = sorted(ids, key=lambda i: (i not in held, price(i)))
        plan[order[0]] = item.qty
        ranked.append((order, item.qty))
    budget = obj.budget
    if isinstance(budget, (int, float)) and (not isinstance(budget, bool)):
        if obj.brief.get('budget_scope') == 'each':
            choice = []
            for order, qty in ranked:
                ok = [i for i in order if price(i) <= budget + 1e-09]
                if not ok:
                    return {}
                choice.append((ok[0], qty))
            return dict(choice)
        if sum((price(i) * q for i, q in plan.items())) > budget + 1e-09:
            floor = [min((price(i) for i in order)) * qty for order, qty in ranked]
            choice = []
            spent = 0.0
            for k, (order, qty) in enumerate(ranked):
                room = budget - spent - sum(floor[k + 1:])
                ok = [i for i in order if price(i) * qty <= room + 1e-09]
                if not ok:
                    return {}
                choice.append((ok[0], qty))
                spent += price(ok[0]) * qty
            return dict(choice)
    return plan


def _v16_rescue(obj):
    """Phase 1: order the strict plan instead of ending without a purchase; once per task, no model call."""
    try:
        if not V16_STRICT_RESCUE or obj.finished or obj.broke or obj.__dict__.get('v16_rescued'):
            return (False, '')
        if not obj.roles.get('cart') or not obj.roles.get('buy') or obj.roles.get('cart') not in obj.schemas:
            return (False, '')
        plan = _v16_rescue_plan(obj)
        if not plan or len(plan) < len(obj.items):
            return (False, '')
        if obj.buys and obj.refused_at >= obj.cart_at and set(obj.cart_ids()) == set(plan):
            return (False, '')
        drop = [i for i in obj.cart_ids() if i not in plan]
        calls = obj.cart_calls(plan, drop)
        free = obj.msg_used < obj.msg_limit
        order_msg = 1 if free and any((p['when'] == 'order' and p['messages'] > 0 for p in obj.process)) else 0
        end_msg = 1 if free and any((p['when'] == 'end' and p['messages'] > 0 for p in obj.process)) else 0
        if calls is None or len(calls) + 1 + order_msg + 1 + end_msg > obj.left():
            return (False, '')
        obj.__dict__['v16_rescued'] = True
        named = ', '.join(plan)
        buys = obj.buys
        done = obj.place_lines(plan, calls, named, 1)
        if not done:
            return (False, '')
        if not obj.finished:
            obj.recent = []
            obj.dropped = obj.dropped - set(plan) | set(drop)
            obj.built = list(plan)
        text = done.replace('the independent check confirmed ' + named, 'every requested item has a listing whose page meets each requirement in force (' + named + ')', 1)
        if obj.buys > buys or obj.finished:
            return (True, text)
        return (True, f'Cairn set the cart to {named}, whose pages meet every requirement in force, but did not check out: ' + done.split('Store reply: ', 1)[-1])
    except Exception:
        return (False, '')

def _v16_clue_type(obj, plan):
    """T1: the task's interview type, set only when the question planner answered: 'clue' when the planner tied a"""
    if not isinstance(plan, dict) or not _km_items(plan.get('ask')):
        return
    named = any((isinstance(pick, dict) and str(pick.get('hint') or '').strip() and str(pick.get('hint')).strip().lower() not in NO_NAME and (not _v18_pick_void(obj, pick)) for pick in _km_items(plan.get('ask'))))
    asked = bool(obj.__dict__.get('v15t_alone')) or any((v for v in (obj.__dict__.get('open_first') or {}).values()))
    obj.__dict__['v16_clue'] = bool(named or asked)


def _v16_ask_cap(obj):
    """T1: most properties one question may name. A clue task keeps V15_ASK_CAP (targeted questions); a task with no"""
    if not V15_ASK_CAP:
        return 0
    if not V16_TYPED_ASK:
        return V15_ASK_CAP
    clue = obj.__dict__.get('v16_clue')
    if clue is None:
        return V15_ASK_CAP
    return V15_ASK_CAP if clue else 0


def _v16_budget_broken(obj):
    """T2: never raises (it runs inside the episode's ending); see _v16_budget_reason."""
    try:
        return _v16_budget_reason(obj)
    except Exception:
        return ''


def _v16_line_price(obj, reply, ident):
    """The price a cart reply states for one line: the number under the listings' own price key in the reply's"""
    key = obj.price_key
    if not key:
        return None
    found = set()
    stack = [reply]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if ident in [v.strip() for v in node.values() if isinstance(v, str)]:
                value = node.get(key)
                if isinstance(value, (int, float)) and (not isinstance(value, bool)):
                    found.add(float(value))
            stack += [v for v in node.values() if isinstance(v, (dict, list))]
        elif isinstance(node, list):
            stack += node
    return found.pop() if len(found) == 1 else None


def _v16_budget_reason(obj):
    """T2: the reason the held cart breaks the budget in force, judged only on the store's own figures since the cart"""
    budget = obj.budget
    if not V16_BUDGET_GUARD or not isinstance(budget, (int, float)) or isinstance(budget, bool) or budget <= 0:
        return ''
    each = obj.brief.get('budget_scope') == 'each'
    view = obj.cart_view is not None and obj.cart_seen_at >= obj.cart_at
    reply = _json_obj(obj.cart_said) if isinstance(obj.cart_said, str) and obj.cart_said_at >= obj.cart_at else None
    lines = [(i, obj.held_units(i) or 0) for i in obj.cart_ids()]
    lines = [(i, q) for i, q in lines if q > 0]
    if not lines or not (view or (reply is not None and all((i in obj.cart_said for i, _ in lines)))):
        return ''
    prices = []
    for ident, units in lines:
        seen = []
        if obj.offer_seen.get(ident, -99) > obj.line_at.get(ident, -1):
            read = obj.price_of(ident)
            if read is not None:
                seen.append(read)
        if reply is not None and units == 1 and obj.cart_said_at >= obj.line_at.get(ident, obj.cart_said_at + 1):
            stated = _v16_line_price(obj, reply, ident)
            if stated is not None:
                seen.append(stated)
        if not seen:
            return ''
        latest = obj.price_of(ident)
        prices.append(min(seen + ([latest] if latest is not None else [])))
    total = sum((p * q for p, (_, q) in zip(prices, lines)))
    over = any((p > budget + 1e-09 for p in prices)) if each else total > budget + 1e-09
    if over and (not each):
        said = obj.cart_total_said()
        if said is not None and obj.cart_said_at >= max((obj.offer_seen.get(i, -99) for i, _ in lines)):
            over = said > budget + 1e-09
    if not over:
        return ''
    obj.__dict__['v16_guarded'] = obj.__dict__.get('v16_guarded', 0) + 1
    shown = lambda x: f'{x:,.2f}'.rstrip('0').rstrip('.')
    return 'found that the cart breaks the budget (' + ('a line over the limit for each item' if each else f'total {shown(total)} over {shown(budget)}') + '): an order over the budget never counts, so fix the cart or end without a purchase'


def _v17_every(obj):
    """Part 2: the ledger's cheapest pick on a task with 2+ items says that it holds for every item (an order is j..."""
    if not V17_EVERY_ITEM or len(obj.items) < 2:
        return ''
    return '; this holds for every item: each line of the order is the lowest-priced listing that fits that item'


def _v17_reply_notes(answer):
    """Part 1: store notes riding on the shopper's reply - a reply observation holding one list of sentences besid..."""
    if not isinstance(answer, dict) or len(answer) < 2:
        return ([], answer)
    lists = [k for k, v in answer.items() if isinstance(v, list) and v and all((isinstance(s, str) and len(s.split()) >= 3 for s in v))]
    if len(lists) != 1:
        return ([], answer)
    rest = {k: v for k, v in answer.items() if k != lists[0]}
    reply = next(iter(rest.values())) if len(rest) == 1 else rest
    return (list(answer[lists[0]]), reply)


def _v17_reply_words(obj, tool, answer):
    """Part 1 (question stage): the shopper's own words for the reply reader; the store notes beside them go to th..."""
    notes, reply = _v17_reply_notes(answer)
    if not notes:
        return obj.spoken(answer)
    words = obj.spoken(reply)
    if len(words.split()) < 2:
        return obj.spoken(answer)
    fresh = [n for n in dict.fromkeys(notes) if n not in obj.heard]
    if fresh:
        try:
            meaning = obj.take_note(fresh)
        except Exception:
            meaning = ''
        if not meaning:
            return obj.spoken(answer)
        obj.queued.append(f'(seen on {tool}) {meaning}')
    return words


def _v17_missing_items(obj):
    """Requested items with no cart line (by the department of each line still in stock); empty when unknown: a line"""
    cat_key = obj.category_key()
    if not cat_key or not obj.items:
        return set()
    lines = [i for i in obj.cart_ids() if not obj.sold_out(i)]
    held = {obj.owner_of(str((obj.rows.get(i) or obj.full.get(i) or {}).get(cat_key) or '')) for i in lines}
    if 0 in held or len(lines) >= len(obj.items):
        return set()
    return {n for n in range(1, len(obj.items) + 1) if n not in held}


def _v17_cart_room(obj):
    """Part 1: 2+ steps left, the cart lacks a line for a requested item and no message to the shopper is due befo..."""
    if not V17_LAST_CART or obj.finished or obj.left() < 2 or not obj.roles.get('cart'):
        return False
    if any((p.get('when') == 'order' and (p.get('messages') or 0) > 0 for p in obj.process)) and obj.msg_used < obj.msg_limit and obj.gate_due('order'):
        return False
    return bool(_v17_missing_items(obj))


def _v17_records(obj, ids, size=4000):
    """Records of listings for the buyer, whole records only, up to about `size` characters."""
    out, used = [], 0
    for ident in ids:
        text = f'{ident}: {obj.record_of(str(ident))}'
        if out and used + len(text) > size:
            break
        out.append(text[:size])
        used += len(text) + 1
    return '\n'.join(out)


def _v17_last_cart(obj, name, args):
    """Part 1: this call of the cart tool puts in a listing of an item the cart has no line for (see _v17_cart_room)."""
    if name != obj.roles.get('cart') or not _v17_cart_room(obj):
        return False
    missing = _v17_missing_items(obj)
    cat_key = obj.category_key()
    cart = set(obj.cart_ids())
    named = set()

    def walk(node):
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)
        elif isinstance(node, str) and node in obj.rows and node not in cart:
            named.add(node)
    walk(args)
    return any((obj.owner_of(str((obj.rows.get(i) or obj.full.get(i) or {}).get(cat_key) or '')) in missing for i in named))


def _v17_mark(obj, tool, shelf, cap, mode, ok):
    """ok: True proven, False ruled out, None held by one call (waits for a second capped call)."""
    obj.__dict__.setdefault('v17_caps', {})[(tool, shelf, cap, mode)] = ok


def _v17_proven(obj):
    """Part 2: a price-cap template a probe proved, (tool, option values, department argument, cap argument), whil..."""
    for (tool, shelf, cap, mode), ok in (obj.__dict__.get('v17_caps') or {}).items():
        if ok is True and obj.cap_modes(tool).get((cap, mode)) is not False:
            return (tool, dict(mode), shelf, cap)
    return None


def _v17_list_mode(obj, tool, props, schema):
    """The search tool's option values for listing a department: an option named like a list or filter mode, or, w..."""
    base = {}
    options_args = [k for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and len(v['enum']) >= 2]
    single = len(options_args) == 1 and options_args[0] in (schema.get('required') or [])
    sent = [dict(a) for a in obj.searched] + [dict(a) for n, a in obj.read_args.values() if n == tool and isinstance(a, dict)]

    def worded_call(a):
        return any((isinstance(v, str) and v.strip() and not (isinstance(props.get(k), dict) and 'enum' in props[k]) and re.search(QUERY_WORDS, _snake(k), re.I) for k, v in a.items()))
    for key in options_args:
        options = props[key]['enum']
        worded = {a[key] for a in sent if isinstance(a.get(key), (str, int, float)) and worded_call(a)}
        named = [o for o in options if isinstance(o, str) and re.search(LIST_MODE, o, re.I)]
        unworded = [o for o in options if o not in worded]
        pick = named[0] if len(named) == 1 else unworded[0] if single and worded and len(unworded) == 1 else None
        if pick is None:
            return None
        base[key] = pick
    return base


def _v17_probe_plans(obj):
    """Part 2: price-cap templates to try on the search tool when none is known: a pair held by one call first (it..."""
    tool = obj.roles.get('search')
    schema = obj.schemas.get(tool or '') or {}
    props = schema.get('properties') or {}
    if not tool or not props:
        return []
    tried = obj.__dict__.setdefault('v17_caps', {})
    learned = obj.cap_modes(tool)
    for (t, s, c, m), ok in list(tried.items()):
        if ok is None and t == tool and learned.get((c, m)) is False:
            tried[(t, s, c, m)] = False
    held = [(t, dict(m), s, c) for (t, s, c, m), ok in tried.items() if ok is None and t == tool]
    if held:
        return held[:1]
    page_key = (obj.shapes.get(tool) or {}).get('next_arg') or obj.page_args.get(tool)
    numbers = [k for k, v in props.items() if isinstance(v, dict) and {'integer', 'number'} & set(_kinds(v)) and k != page_key and (not re.search(CAP_NOT, k, re.I)) and (not re.search(CAP_LOW, _snake(k), re.I))]
    if not numbers:
        return []
    base = _v17_list_mode(obj, tool, props, schema)
    if base is None:
        return []
    free = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _kinds(v) and 'enum' not in v and (not re.search(QUERY_WORDS, _snake(k), re.I))]
    shelves = [k for k in obj.shelf_args(tool) if k in free]
    if len(shelves) != 1:
        shelves = _v17_shelf_order(obj, tool, free)
    mode = tuple(sorted(base.items()))
    out = []
    for shelf in shelves:
        for cap in numbers:
            if cap == shelf or (tool, shelf, cap, mode) in tried or learned.get((cap, mode)) is False:
                continue
            out.append((tool, dict(base), shelf, cap))
    return out


def _v17_chance(obj, want, limit, shown):
    """How likely `shown` rows of a department all sit at or under `limit` by chance, from the prices known for that"""
    cat_key = obj.category_key()
    pool = [p for i, row in obj.rows.items() if ' '.join(str(row.get(cat_key) or '').lower().split()) == want for p in [obj.price_of(i)] if p is not None] if cat_key else []
    if not pool or shown <= 0:
        return 1.0
    return (sum((p <= limit for p in pool)) / len(pool)) ** shown


def _v17_shelf_order(obj, tool, keys):
    """Department argument candidates, most likely first: one an earlier call filled with a department label the rows"""
    cat_key = obj.category_key()
    labels = {' '.join(str(r.get(cat_key) or '').lower().split()) for r in obj.rows.values()} - {''} if cat_key else set()
    used = {k for n, a in obj.read_args.values() if n == tool and isinstance(a, dict) for k in keys if ' '.join(str(a.get(k) or '').lower().split()) in labels}
    text = ' '.join((str((t.get('function') or t).get('description') or '') for t in obj.tools if (t.get('function') or t).get('name') == tool)).lower()

    def where(key):
        found = re.search('(?<![a-z0-9_])' + re.escape(key.lower()) + '(?![a-z0-9_])', text)
        return found.start() if found else len(text) + 1
    return sorted(keys, key=lambda k: (k not in used, where(k), keys.index(k)))


def _v17_reserve(obj):
    """Part 2: steps a cheapest task keeps for a re-pick after a refused checkout: a walk of V17_WALK_CALLS capped..."""
    return obj.tail() + V17_WALK_KEEP + V17_WALK_CALLS


def _v17_deadline(obj):
    """Part 2: the cheapest hold before the first checkout names the step count by which to check out."""
    if not V17_DEADLINE:
        return ''
    keep = _v17_reserve(obj)
    return (f' Check out at the latest when {keep} steps are left: a store often changes a price, a requirement or the stock when you'
            f' check out, and finding the cheapest fit again after that takes about {keep} steps.')


def _v17_norm(text):
    return ' '.join(str(text or '').lower().split())


def _v17_dept_listed(obj, tool, shelf, want):
    """A call of the tool with this department in the department argument returned rows of that department (the value"""
    cat_key = obj.category_key()
    for mark, (name, args) in list(obj.read_args.items()):
        if name != tool or not isinstance(args, dict) or _v17_norm(args.get(shelf)) != want:
            continue
        if any((_v17_norm((obj.rows.get(i) or {}).get(cat_key)) == want for i, _ in obj.records_in(obj.read_calls.get(mark)))):
            return True
    return False


def _v17_walk_said(obj, label, line, price, want, calls, done, earlier):
    """The walk's line for the buyer, from what is known now: the cheapest listing of the department below the price."""
    cat_key = obj.category_key()
    known = sorted(((obj.price_of(i), i) for i, row in obj.rows.items() if i != line and _v17_norm(row.get(cat_key)) == want and obj.price_of(i) is not None and obj.price_of(i) < price and obj.buyable(i)))
    if earlier:
        head = f'Earlier, Cairn listed {label} under price caps down to the cheapest: '
    else:
        head = f'Cairn listed {label} under price caps below {line} ({price:g}), {calls} step' + ('s' if calls != 1 else '') + ': '
    if known:
        return head + f'the cheapest listing of that kind {"is" if done else "shown so far is"} {known[0][1]} at {known[0][0]:g}; check it against the requirements in force.'
    return head + (f'no listing of that kind costs less than {line} ({price:g}).' if done else 'no cheaper listing of that kind showed yet.')


def _v17_walk(obj, keep, fresh_after=None):
    """Part 2: the price-capped walk below the cart lines of a cheapest task, once per department (from below its..."""
    if not V17_WALK_FIRST or obj.brief.get('pick') != 'cheapest' or obj.finished or obj.rushed():
        return ''
    cat_key = obj.category_key()
    if not cat_key or not obj.price_key:
        return ''
    groups = {}
    for line in [i for i in obj.cart_ids() if not obj.sold_out(i) and i not in obj.gone]:
        if fresh_after is not None and obj.offer_seen.get(line, -99) < fresh_after:
            continue
        price = obj.price_of(line)
        label = str((obj.rows.get(line) or obj.full.get(line) or {}).get(cat_key) or '')
        if price is None or price < 2 or not label.strip():
            continue
        group = groups.setdefault(_v17_norm(label), {'line': line, 'price': price, 'label': label, 'lines': []})
        group['lines'].append(line)
        if price > group['price']:
            group.update(line=line, price=price, label=label)
    said = []
    walks = obj.__dict__.get('v17_walks') or {}
    below = obj.__dict__.get('v17_below') or set()
    for group in groups.values():
        if obj.finished:
            break
        st = walks.get(_v17_norm(group['label'])) or {}
        own = bool(st.get('done') or st.get('since', st.get('calls'))) and group['price'] <= st.get('start', 0)
        if (group['line'], group['price']) in below and (fresh_after is not None or not own):
            continue
        text = _v17_walk_line(obj, group['line'], group['price'], group['label'], keep, group['lines'])
        if text and text not in said:
            said.append(text)
    return ' '.join(said)


def _v17_walk_line(obj, line, price, label, keep, lines=()):
    """Price caps below a cart line, descending: each cap one below the lowest price the last call showed, until a..."""
    cat_key = obj.category_key()
    want = _v17_norm(label)
    p0 = float(price)
    state = obj.__dict__.setdefault('v17_walks', {})
    st = dict(state.get(want) or {})
    if st and p0 > st.get('start', p0):
        st = {'start': p0, 'stop_at': st['start'] if st.get('done') else None, 'listed': st.get('listed', False), 'calls': st.get('calls', 0), 'since': 0}
        state[want] = st
    if st.get('done'):
        for i in lines or [line]:
            obj.capped.add((i, obj.price_of(i)))
        return _v17_walk_said(obj, label, line, p0, want, st.get('calls', 0), True, True)
    plan = obj.cap_template()
    if plan is None and V17_CAP_PROBE:
        plan = _v17_proven(obj)
    proven = plan is not None
    tries = [plan] if proven else (_v17_probe_plans(obj) if V17_CAP_PROBE else [])
    if not tries:
        return ''
    caps = obj.__dict__.setdefault('v17_caps', {})
    held_at = obj.__dict__.setdefault('v17_held', {})

    def pair(t):
        return (t[0], t[2], t[3], tuple(sorted(t[1].items())))

    def here(t):
        return not proven and pair(t) in caps and caps[pair(t)] is None and want in held_at.get(pair(t), ())
    below = int(p0) - 1 if p0.is_integer() else int(p0)
    held = here(tries[0])
    if proven or held:
        limit = below if st.get('limit') is None else min(st['limit'], below)
    else:
        limit = int(p0) + 1
    listed, stop_at = (bool(st.get('listed')), st.get('stop_at'))
    calls, done = (0, False)
    while tries and calls < V17_WALK_CALLS and (not obj.finished) and (not obj.rushed()) and obj.left() > obj.tail() + keep:
        if proven and (limit < 1 or (stop_at is not None and limit < stop_at)):
            done = True
            break
        if limit < 1 or (not proven and obj.__dict__.get('v17_probes', 0) >= V17_PROBE_CALLS):
            break
        t = tries[0]
        tool, base, shelf, cap = t
        faults = []
        args = _shape({**base, shelf: label, cap: limit}, obj.schemas.get(tool), 'args', faults)
        if faults:
            if proven:
                break
            caps[pair(t)] = False
            tries.pop(0)
            held = bool(tries) and here(tries[0])
            limit = below if held else int(p0) + 1
            continue
        reply = obj.act(tool, args)
        if reply is None:
            break
        calls += 1
        if not proven:
            obj.__dict__['v17_probes'] = obj.__dict__.get('v17_probes', 0) + 1
        seen = reply.get('observation')
        obj.observe(tool, seen)
        failed = _failed(seen)
        rows = [] if failed else obj.records_in(seen)
        prices = [obj.price_of(i) for i, _ in rows]
        kinds = {_v17_norm((obj.rows.get(i) or {}).get(cat_key)) for i, _ in rows}
        fits = bool(rows) and None not in prices and max(prices) <= limit and kinds == {want}
        page = obj.paging(tool, seen) if rows else None
        whole = bool(rows) and ((page is not None and page[0] <= page[1]) or obj.price_sorted(seen))
        listed = listed or fits
        if not proven:
            if held and not rows and not failed:
                caps[pair(t)] = True
                held_at.pop(pair(t), None)
                proven, held, done = (True, False, True)
                break
            if not fits:
                caps[pair(t)] = False
                held_at.pop(pair(t), None)
                tries.pop(0)
                held = bool(tries) and here(tries[0])
                limit = below if held else int(p0) + 1
                continue
            if held or _v17_chance(obj, want, limit, len(rows)) < CAP_CHANCE:
                caps[pair(t)] = True
                held_at.pop(pair(t), None)
                proven, held = (True, False)
            else:
                caps[pair(t)] = None
                held_at.setdefault(pair(t), set()).add(want)
                held = True
            tries = [t]
        elif not fits:
            if rows and pair(t) in caps:
                caps[pair(t)] = False
                proven = False
            done = proven and not rows and not failed and (listed or _v17_dept_listed(obj, tool, shelf, want))
            break
        if whole:
            done = True
            break
        if proven and page is not None and page[0] <= 2 * page[1] and page[3] is not None:
            if calls < V17_WALK_CALLS and obj.left() > obj.tail() + keep and not obj.rushed():
                faults = []
                more = _shape({**args, page[2]: page[3]}, obj.schemas.get(tool), 'args', faults)
                got = None if faults else obj.act(tool, more)
                if got is not None:
                    calls += 1
                    obj.observe(tool, got.get('observation'))
                    done = not _failed(got.get('observation'))
            break
        bottom = min((p for p in prices if p is not None), default=None)
        if bottom is None:
            break
        nxt = int(bottom) - 1 if float(bottom).is_integer() else int(bottom)
        limit = min(nxt, limit - 1)
    total = st.get('calls', 0) + calls
    if calls:
        obj.__dict__['v17_walk_calls'] = obj.__dict__.get('v17_walk_calls', 0) + calls
    state[want] = {'start': st.get('start', p0), 'stop_at': stop_at, 'listed': listed, 'calls': total, 'done': done,
                   'limit': limit if (proven or held) and not done else None, 'since': st.get('since', st.get('calls', 0)) + calls}
    if done:
        for i in lines or [line]:
            obj.capped.add((i, obj.price_of(i)))
    elif calls:
        obj.capped.add((line, price))
    if not (done or (proven and calls)):
        return ''
    return _v17_walk_said(obj, label, line, p0, want, total, done, False)


def _v17_item_number(obj, args, template):
    named = obj.named_values(str(args.get(template[2]) or ''))
    numbers = {n for n, _ in named}
    return numbers.pop() if len(numbers) == 1 else 0


def _v17_item_room(obj, args, template):
    """Part 2: pages left for the one item a value search names, on a cheapest task with 2+ items: a share of the..."""
    number = _v17_item_number(obj, args, template)
    if not number:
        return None
    spent = (obj.__dict__.get('v17_item_pages') or {}).get(number, 0)
    open_items = max(1, len(_v17_missing_items(obj)))
    share = (obj.left() - obj.tail() - obj.search_floor()) // open_items
    return max(0, min(_v22_page_budget(obj, True), share) - spent)


def _v17_item_spent(obj, args, template, pages):
    number = _v17_item_number(obj, args, template)
    if number:
        spent = obj.__dict__.setdefault('v17_item_pages', {})
        spent[number] = spent.get(number, 0) + pages


def _v17_first_page(given):
    if isinstance(given, str):
        return given.strip() in ('', '0', '1')
    return given is None or (isinstance(given, int) and given in (0, 1))


def _v17_whole(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _v17_known_set(obj, tool, mark, query, param):
    """A set read before under another wording of the same tool (by any caller): how far it was read."""
    calls = []
    for call_mark, (name, args) in list(obj.read_args.items()):
        if name == tool and isinstance(args, dict):
            calls.append((call_mark, args, obj.call_mark(tool, {k: v for k, v in args.items() if k != param})))
    for call_mark, args, other in calls:
        if other == query or not _v17_first_page(args.get(param)):
            continue
        seen = obj.read_calls.get(call_mark)
        rows = obj.records_in(seen)
        page = obj.paging(tool, seen) if seen is not None else None
        if not rows or not page or (tool, page[0], tuple((i for i, _ in rows))) != mark:
            continue
        nxt = page[3]
        for later_mark, later, again in calls:
            if again != other:
                continue
            given = later.get(param)
            after = obj.paging(tool, obj.read_calls.get(later_mark)) if obj.read_calls.get(later_mark) is not None else None
            if after and _v17_whole(given) and _v17_whole(nxt) and given >= nxt:
                nxt = after[3]
        return {'query': other, 'next': nxt, 'end': nxt is None}
    return None


def _v17_set_jump(obj, tool, args, rows, page):
    """Part 2: result sets known by their count and first-page listings. 'stop' when a new wording returned a set..."""
    if not page or not rows:
        return None
    param = page[2]
    query = obj.call_mark(tool, {k: v for k, v in args.items() if k != param})
    sets = obj.__dict__.setdefault('v17_sets', {})
    owners = obj.__dict__.setdefault('v17_set_of', {})
    if not _v17_first_page(args.get(param)):
        mark = owners.get(query)
        if mark in sets:
            sets[mark] = {**sets[mark], 'next': page[3], 'end': page[3] is None}
        return None
    mark = (tool, page[0], tuple((i for i, _ in rows)))
    owners[query] = mark
    known = sets.get(mark)
    if known is None:
        known = _v17_known_set(obj, tool, mark, query, param)
    if known is None or known.get('query') == query:
        sets[mark] = {'query': query, 'next': page[3], 'end': page[3] is None}
        return None
    sets[mark] = known
    obj.__dict__['v17_set_hits'] = obj.__dict__.get('v17_set_hits', 0) + 1
    if known.get('end'):
        return 'stop'
    step = known.get('next')
    if _v17_whole(step) and _v17_whole(page[3]) and step > page[3]:
        return step
    return None


def _v18_out_value(value):
    """R1: a stock value that reads as out of stock (False, zero or below, or a sold-out word)."""
    if isinstance(value, str):
        return bool(re.search(STOCK_OUT, value.strip(), re.I))
    return value is False or (isinstance(value, (int, float)) and (not isinstance(value, bool)) and value <= 0)


def _v18_mark_cart(obj, ident):
    """R1: the stock value a line showed when it entered the cart (called from note_cart before the cart lines are"""
    try:
        if obj.stock_key:
            seen = obj.__dict__.setdefault('v18_stock_at', {})
            value = (obj.rows.get(ident) or {}).get(obj.stock_key)
            if ident not in obj.cart_lines:
                seen[ident] = value
            elif seen.get(ident) is None and value is not None and (not _v18_out_value(value)):
                seen[ident] = value
    except Exception:
        pass


def _v18_page_out(obj, ident):
    """R1: the store page of a cart line, read after the line was carted and after the last refused checkout, show..."""
    if obj.brief.get('in_stock_only', True) is False or not obj.stock_key:
        return False
    if obj.offer_seen.get(ident, -99) <= max(obj.line_at.get(ident, -1), obj.refused_at):
        return False
    value = (obj.rows.get(ident) or {}).get(obj.stock_key)
    if not _v18_out_value(value):
        return False
    before = (obj.__dict__.get('v18_stock_at') or {}).get(ident)
    if before is not None:
        return not _v18_out_value(before)
    return value is False


def _v18_fresh(obj, observation, lines=None):
    """R1/R2: whether a store reply carries note lines and every one is new (asked before observe() files them, or..."""
    try:
        new = obj.loose_lines(observation) if lines is None else list(lines)
        if not new:
            return False
        heard = obj.heard
        obj.heard = set()
        try:
            every = obj.loose_lines(observation)
        finally:
            obj.heard = heard
        if len(every) != len(new):
            return False
        said = obj.spoken(observation)
        return not any((line in said for line in obj.sold_lines))
    except Exception:
        return False


def _v18_refusal_read(obj, fresh):
    """R1/R2: after a refused checkout's note was read, whether the note reader explained the refusal by a change..."""
    try:
        explained = bool(fresh) and bool(obj.__dict__.get('v17_note_changed')) and (not obj.note_sold)
    except Exception:
        explained = False
    obj.__dict__['v18_refusal_read'] = (obj.refused_at, explained)


def _v18_explained(obj):
    seen = obj.__dict__.get('v18_refusal_read')
    return bool(seen) and seen[0] == obj.refused_at and bool(seen[1])


def _v18_out_lines(obj):
    """R1: the held cart's lines whose store page shows them out of stock (see _v18_page_out)."""
    if not V18_REFUSAL_FIX:
        return []
    try:
        return [i for i in obj.cart_ids() if _v18_page_out(obj, i)]
    except Exception:
        return []


def _v18_keep_stale(obj, stale):
    """R2: after a refused checkout of the unchanged cart, the pre-checkout re-read keeps every stale line when the"""
    try:
        return V18_REREAD_REFUSED and bool(obj.buys) and obj.refused_at >= obj.cart_at and obj.left() >= len(stale) + 3 and (not _v18_explained(obj))
    except Exception:
        return False


def _v18_wrap_out(obj):
    """R1 (the wrap-up checkout in finish): after a refused checkout of the unchanged cart, the lines not read sin..."""
    try:
        if not V18_REFUSAL_FIX or obj.finished or obj.broke:
            return []
        if obj.brief.get('in_stock_only', True) is False or not obj.stock_key:
            return []
        ids = obj.cart_ids()
        if not ids:
            return []
        reviewed = REVIEW_BUY and obj.check_key(ids) in (obj.__dict__.get('review_refusals') or {})
        if obj.buys and obj.refused_at >= obj.cart_at and (not reviewed) and (not _v18_explained(obj)):
            stale = [i for i in ids if obj.offer_seen.get(i, -99) <= obj.refused_at]
            if stale and obj.single_target(obj.offer_tool()) and obj.left() >= len(stale) + 3 and obj.clock() < LATE_STOP - V18_WRAP_MARGIN and (not obj.rushed()):
                obj.reread_offers(stale)
        return _v18_out_lines(obj)
    except Exception:
        return []


def _v18_out_text(obj, out):
    """R1: what the buyer is told when the wrap-up checkout is not sent."""
    one = len(out) == 1
    return ('did not check out: the store page of ' + ', '.join(out) + (' shows it' if one else ' shows them') + ' out of stock now'
            + (', read after the checkout was refused' if obj.buys and obj.refused_at >= obj.cart_at else '') + '. Take ' + ('that line' if one else 'those lines')
            + ' out of the cart and add, for each such item, another listing that fits it at the requested quantity; then check out.')


def _v18_hold_out(obj):
    """R2b: cart lines the pre-checkout sold-out hold names besides the base's sold-out marks."""
    if not V18_OUT_HOLD:
        return []
    return [i for i in _v18_out_lines(obj) if i not in obj.gone]


def _v18_broken(obj, ident, number):
    """4.1: a requirement in force for the item that the listing's own page breaks - a plain value under the prope..."""
    block = _fact_block(obj.full.get(ident) or {}) or {}
    for owner, need in obj.needs_now():
        if owner != number:
            continue
        pv = _v16_plain(need)
        if pv:
            vals = _v16_exact(block, pv[0])
            if vals and (not any((Cairn.holds_value(v, pv[1], pv[0]) for v in vals))):
                return need
        elif _v16_limit_state(block, need) == 'broken':
            return need
    return ''


def _v18_complete(obj):
    """4.1: a decline about to go through while the cart holds one line per requested item orders that cart instead,"""
    try:
        if not V18_END_BY_CART or obj.finished or obj.broke or obj.bound or obj.__dict__.get('v18_completed'):
            return (False, '')
        buy = obj.roles.get('buy')
        if not buy or buy not in obj.schemas:
            return (False, '')
        ids = obj.cart_ids()
        if not ids or len(ids) != len(obj.items) or (obj.buys and obj.refused_at >= obj.cart_at):
            return (False, '')
        live = {need for _, need in obj.needs_now()}
        if any((need in live for _, need in obj.refs)):
            return (False, '')
        owners = set()
        units = {}
        for ident in ids:
            number = obj.review_owner(ident)
            if not number or number in owners:
                return (False, '')
            owners.add(number)
            if ident not in obj.full or (not obj.buyable(ident)) or _v18_page_out(obj, ident) or _v18_broken(obj, ident, number):
                return (False, '')
            if any((owner == number for owner, _ in obj.needs_now())) and (not _fact_block(obj.full.get(ident) or {})):
                return (False, '')
            units[ident] = obj.held_units(ident)
            if units[ident] != obj.items[number - 1].qty:
                return (False, '')
        stem = '|'.join(sorted(ids)) + '#'
        if any((k.startswith(stem) and v is False for k, v in obj.verdicts.items())):
            return (False, '')
        if any((k.startswith(stem) for k in list(obj.__dict__.get('plan_rejects') or {}) + list(obj.__dict__.get('review_refusals') or {}))):
            return (False, '')
        budget = obj.budget
        if isinstance(budget, (int, float)) and (not isinstance(budget, bool)) and budget > 0:
            prices = {i: obj.price_of(i) for i in ids}
            if any((p is None for p in prices.values())):
                return (False, '')
            if obj.brief.get('budget_scope') == 'each':
                if any((prices[i] > budget + 1e-09 for i in ids)):
                    return (False, '')
            elif sum((prices[i] * units[i] for i in ids)) > budget + 1e-09:
                return (False, '')
        if _v16_budget_broken(obj):
            return (False, '')
        free = obj.msg_used < obj.msg_limit
        order_msg = 1 if free and any((p['when'] == 'order' and p['messages'] > 0 for p in obj.process)) else 0
        end_msg = 1 if free and any((p['when'] == 'end' and p['messages'] > 0 for p in obj.process)) else 0
        if 1 + order_msg + 1 + end_msg > obj.left():
            return (False, '')
        obj.__dict__['v18_completed'] = True
        named = ', '.join(ids)
        buys = obj.buys
        done = obj.place_lines(units, [], named, 1)
        if not done:
            return (False, '')
        if obj.buys > buys or obj.finished:
            return (True, done.replace('the independent check confirmed ' + named + ', so Cairn set the cart () and checked out', 'the cart holds one line for every requested item (' + named + ') and no page breaks a requirement in force, so Cairn checked it out instead of ending without a purchase', 1))
        return (True, f'Not run: the cart holds one line for every requested item ({named}), so Cairn tried to check it out instead of ending without a purchase, but the order did not go out: ' + done.split('Store reply: ', 1)[-1])
    except Exception:
        return (False, '')


def _v18_missing_said(obj):
    """4.1: the decline pushes name the requested items the cart has no line for, when it holds lines for the others."""
    if not V18_MISSING_NAMED:
        return ''
    try:
        missing = sorted(_v17_missing_items(obj))
    except Exception:
        return ''
    if not missing or len(missing) >= len(obj.items):
        return ''
    return ' The cart already holds a line for every other item: spend the steps on ' + ', '.join((f'item {n} ({obj.items[n - 1].name})' for n in missing)) + '.'


def _v18_audit_kept(first, owner, room):
    """4.2: the decline review's opened-record slots shared out per requested item (round robin over the items, each"""
    if len(first) <= room:
        return first[:room]
    lanes = {}
    for ident in first:
        lanes.setdefault(owner(ident), []).append(ident)
    picked = set()
    depth = 0
    while len(picked) < room:
        added = False
        for number in sorted(lanes):
            if depth < len(lanes[number]) and len(picked) < room:
                picked.add(lanes[number][depth])
                added = True
        if not added:
            break
        depth += 1
    return [i for i in first if i in picked]


def _v18_swap_order(obj, lost):
    """4.2: the sold-out swap reads the records of the lost lines' items first (newest first within each part)."""
    order = list(reversed(obj.seen_order))
    if not V18_AUDIT_PER_ITEM:
        return order
    try:
        cat_key = obj.category_key()
        known = {}

        def owner(ident):
            label = str((obj.full.get(ident) or obj.rows.get(ident) or {}).get(cat_key) or '') if cat_key else ''
            if not label:
                return 1 if len(obj.items) == 1 else 0
            if label not in known:
                owners = [n for n, item in enumerate(obj.items, 1) if obj.owns(item, label)]
                known[label] = owners[0] if len(owners) == 1 else 0
            return known[label]
        mine = {owner(i) for i in lost} - {0}
        if not mine:
            return order
        first = [i for i in order if owner(i) in mine]
        chosen = set(first)
        return first + [i for i in order if i not in chosen]
    except Exception:
        return order


def _v18_cart_nudge(obj):
    """4.3: on an "any" pick, once the step share typed by the item count is used (one item 0.5, two 0.55, three or"""
    if not V18_FIRST_CART or obj.brief.get('pick') not in (None, '', 'any') or obj.max_steps <= 0 or obj.finished:
        return ''
    share = min(0.6, 0.45 + 0.05 * len(obj.items))
    if obj.step < share * obj.max_steps:
        return ''
    try:
        if obj.bound:
            return ''
        done = obj.__dict__.setdefault('v18_nudged', set())
        cart = set(obj.cart_ids())
        held = {obj.review_owner(i) for i in cart}
        if 0 in held:
            return ''
        groups = {n: set(obj.item_ids(n)) for n in range(1, len(obj.items) + 1)}
        if any((groups[a] & groups[b] for a in groups for b in groups if a < b)):
            return ''
        budget = obj.budget if isinstance(obj.budget, (int, float)) and (not isinstance(obj.budget, bool)) and obj.budget > 0 else None
        said = []
        for number, item in enumerate(obj.items, 1):
            if number in held or number in done:
                continue
            fits = [i for i in obj.item_ids(number) if i not in cart and i in obj.full and obj.buyable(i) and (not obj.sold_out(i)) and (budget is None or (obj.price_of(i) or 0) * item.qty <= budget + 1e-09) and _v16_fit(obj, i, number) is not None]
            if fits:
                done.add(number)
                said.append(f'item {number} ({item.name}): {fits[0]}')
        if not said:
            return ''
        return f'\n[cart now] {round(share * 100)}% of the steps are used. These opened listings state every requirement in force for an item with no cart line yet; cart each at the requested quantity now (the store may sell it out), then go on: ' + '; '.join(said)
    except Exception:
        return ''


def _v18_plain(text):
    """4.4 G3: a code query without the words "or" and "of" (they use up a store's counted query words)."""
    if not V18_PLAIN_QUERY:
        return text
    return ' '.join((w for w in str(text).split() if w.lower() not in ('or', 'of')))


def _v18_plain_all(queries):
    if not V18_PLAIN_QUERY:
        return queries
    return [q for q in dict.fromkeys((_v18_plain(q) for q in queries)) if q]


def _v18_skip_pages(obj, seen, number, query, tries):
    """4.4 G1: the opening does not page a query form whose first page is mostly other kinds than the item's, while"""
    if not V18_PAGE_ON_KIND or not tries or query == tries[-1]:
        return False
    try:
        cat_key = obj.category_key()
        rows = obj.records_in(seen)
        if not cat_key or not rows or not 1 <= number <= len(obj.items):
            return False
        item = obj.items[number - 1]
        mine = sum((1 for _, r in rows if obj.owns(item, str(r.get(cat_key) or ''))))
        if mine >= V18_KIND_SHARE * len(rows):
            return False
        return any((obj.owns(item, str(r.get(cat_key) or '')) for r in list(obj.rows.values())[:600]))
    except Exception:
        return False


def _v18_small_rest(obj, tool, observation, n):
    """4.4 G1: a result set that fits in one more page is read whole (only the first next page)."""
    if not V18_PAGE_ON_KIND or n:
        return False
    try:
        page = obj.paging(tool, observation)
        return bool(page) and page[3] is not None and page[0] <= 2 * page[1]
    except Exception:
        return False


def _v18_groups(obj, numbers):
    """3.1: a task with no clue and more items (with labels to ask) than free messages gets one question about every"""
    if obj.__dict__.get('v16_clue') is not False or obj.__dict__.get('v18_grouped'):
        return []
    try:
        most = min(V18_GROUP_MOST, int(obj.list_now()))
        group = [n for n in numbers if not obj.lane_spent.get(n, 0) and (not obj.items[n - 1].told)][:most]
    except Exception:
        return []
    if len(group) < 2:
        return []
    obj.__dict__['v18_grouped'] = True
    return [group]


def _v18_hint_void(obj, number, hint):
    """3.2: a planner hint whose words the request already uses for something else: the pick rule, a requirement the"""
    if not V18_HINT_VOID:
        return False
    try:
        text = ' '.join(str(hint or '').lower().split())
        if not text or text in NO_NAME:
            return False
        words = set(re.findall('[a-z0-9]+', text))
        pick = obj.brief.get('pick')
        if pick == 'cheapest' and re.search('\\b(?:cheapest|cheaper|lowest|least expensive|inexpensive|best price|lowest[- ]priced)\\b', text):
            return True
        if pick in ('most', 'least'):
            measure = {w for w in re.findall('[a-z0-9]+', str(obj.brief.get('pick_measure') or '').lower()) if len(w) >= 3}
            if measure and measure & words and re.search('\\b(?:most|least|highest|lowest|largest|smallest|biggest|longest|shortest|max\\w*|min\\w*|top)\\b', text):
                return True
        if 1 <= number <= len(obj.items):
            for must in obj.items[number - 1].musts:
                value = {w for w in re.findall('[a-z0-9]+', must.partition(':')[2].lower()) if len(w) >= 3 and (not re.fullmatch('the|and|for|with|not|any|one|are', w))}
                if value and value <= words:
                    return True
        if len(obj.items) > 1 and re.search('\\b(?:fit|fits|fitting|works? with|compatible|goes? with|match(?:es|ing)?|pairs? with|suits?)\\b', text):
            for other, item in enumerate(obj.items, 1):
                names = {w for w in re.findall('[a-z]+', item.name.lower()) if len(w) >= 3}
                if other != number and names and names & words:
                    return True
        return False
    except Exception:
        return False


def _v18_pick_void(obj, pick):
    """3.2: _v18_hint_void for one planner pick (its item number read as plan_lanes reads it); never raises."""
    if not V18_HINT_VOID:
        return False
    try:
        return _v18_hint_void(obj, min(max(1, _km_count(pick.get('item') or 1) or 1), len(obj.items)), pick.get('hint'))
    except Exception:
        return False


def _v18_alone(obj, number, label):
    """3.3: on a clue task a planner hint goes out alone while 2+ messages are free; planner alternates keep v16's"""
    try:
        return V18_CLUE_ALONE and obj.__dict__.get('v16_clue') is True and obj.msgs_free() >= 2 and (number, _km_words(label)) not in (obj.__dict__.get('v16_alts') or {})
    except Exception:
        return False


def _v18_widen_keep(obj, keep):
    """3.4: the reading before the first question ends once V18_ASK_SHARE of the steps is used; the base's keep co..."""
    steps = getattr(obj, 'max_steps', 0)
    if not V18_ASK_EARLY or not isinstance(steps, int) or steps <= 0:
        return keep
    return max(keep, int(steps * (1 - V18_ASK_SHARE) + 0.999))


def _v18_trail_room(obj):
    """3.4: the chain walk right after the questions gets at most V18_TRAIL_SHARE of the task's steps as its ROUND..."""
    room = max(1, obj.left())
    steps = getattr(obj, 'max_steps', 0)
    if V18_TRAIL_CAP and isinstance(steps, int) and steps > 0:
        room = min(room, max(4, int(steps * V18_TRAIL_SHARE)))
    return room


def _v18_id_key(key, table):
    """3.5 H1: the base's name list (KM_NOT_PROPERTY) marks a key as an identifier or media key; a listed key whos..."""
    if not _km_id_key(key):
        return False
    if not V18_VALUE_TEST:
        return True
    try:
        return _v18_id_values(key, table)
    except Exception:
        return True


def _v18_id_values(key, table):
    values = [str(v).strip() for _, k, _, vals in table if k == key for v in vals if str(v).strip()]
    carried = max([c for _, k, c, _ in table if k == key] or [0])
    if len(values) < 2 or carried < 3 or len({v.lower() for v in values}) >= carried:
        return True
    return any((re.search('https?://|www\\.|\\.(?:jpe?g|png|gif|webp|mp4)\\b', v, re.I) or len(v.split()) > 4 or (re.search('\\d', v) and re.search('[a-z]', v, re.I) and ' ' not in v and len(v) >= 6) for v in values))

def _v16_profile(obj):
    """T8: the task's type and what the store and the shopper showed - facts the request and the trajectory show"""
    brief = obj.brief or {}
    out = {'items': len(obj.items), 'max_steps': obj.max_steps, 'long': obj.max_steps >= V14_FAST_STEPS, 'messages': obj.msg_limit,
           'pick': brief.get('pick'), 'pick_measure': str(brief.get('pick_measure') or ''), 'budget_scope': brief.get('budget_scope')}
    parts = (('pointers', lambda: len(obj.refs)), ('pairs', lambda: len(obj.bound)),
             ('own_model', lambda: any((_v14_fit_must(m) for it in obj.items for m in it.musts))),
             ('process', lambda: sorted({str(p.get('when')) for p in obj.process})),
             ('ask_first', lambda: bool([x for x in _km_items(brief.get('ask_first')) if str(x).strip()])),
             ('questions', lambda: obj.msg_used), ('lists_answered', lambda: bool(obj.__dict__.get('km_list_taken'))),
             ('too_many_answer', lambda: bool(obj.__dict__.get('v16_crowded'))), ('lone_store', lambda: bool(obj.lone_store())),
             ('price_cap_tool', lambda: bool(obj.cap_template())), ('steps_used', lambda: obj.step))
    for key, get in parts:
        try:
            out[key] = get()
        except Exception:
            out[key] = None
    return out


def _v16_stamp_profile(episode):
    """T8: the profile rides on the last entry of the returned dialogue (the runner keeps the dialogue as the run'..."""
    if V16_PROFILE_LOG and episode.dialogue and isinstance(episode.dialogue[-1], dict):
        episode.dialogue[-1]['task_profile'] = _v16_profile(episode)
        if V22_PROFILE:
            episode.dialogue[-1]['task_profile']['store'] = _v22_facts(episode)

def _v16_open_each(obj):
    """T3: rows the opening search gathers per item. A long task (V14_FAST_STEPS steps or more) with 2+ items, in..."""
    if not V16_COVERAGE or obj.max_steps < V14_FAST_STEPS or len(obj.items) < 2 or not obj.category_key():
        return OPEN_EACH
    share = obj.max_steps // len(obj.items)
    return max(OPEN_EACH, min(V16_OPEN_MAX, share // V16_OPEN_STEP))


def _v16_more_rows(obj, tool, args, seen, stop_at, number):
    """T3: the opening's next pages of one query, until the item has its typed row count. The first page follows v..."""
    want = _v16_open_each(obj)
    if want <= OPEN_EACH:
        return obj.more_rows_for_keys(tool, args, seen, stop_at, number)
    shown = []
    last = seen
    for n in range(V16_OPEN_PAGES):
        have = obj.rows_of_item(number)
        if (have >= want and (not _v18_small_rest(obj, tool, last, n))) or obj.finished or obj.step >= stop_at:
            break
        if (n or have >= OPEN_EACH) and (obj.step >= obj.max_steps // V16_OPEN_SHARE or obj.clock() > V16_OPEN_BY):
            break
        page = obj.paging(tool, last)
        if not page or page[3] is None:
            break
        faults = []
        call = _shape({**args, page[2]: page[3]}, obj.schemas.get(tool), 'args', faults)
        if faults:
            break
        reply = obj.act(tool, call)
        if reply is None:
            break
        last = reply.get('observation')
        obj.observe(tool, last)
        shown.append('next page: ' + obj.show(last))
        if not obj.records_in(last):
            break
    return shown


def _v16_fault_kind(text):
    """T4: the kind of a line fault from line_faults() (or T3's line count): 'missing', 'extra' (also a line of a..."""
    text = str(text)
    if text.endswith(' has no line in the cart') or (text.startswith('the cart has ') and ' line(s) for ' in text):
        return 'missing'
    if text.endswith('; keep one') or text.endswith(' is not a kind the shopper asked for: take it out'):
        return 'extra'
    if ' is held at ' in text and ' unit(s); item ' in text:
        return 'count'
    if text.endswith(' is sold out'):
        return 'sold'
    if (text.startswith('the total is ') and ', over the budget of ' in text) or (', over the ' in text and text.endswith(' limit for each item')):
        return 'budget'
    return ''


def _v16_hard(kind, lines, items, mapped=True):
    """T4: whether a fault of this kind fails every time, given the cart's line count and the request's item count..."""
    if kind in ('sold', 'budget'):
        return True
    if kind == 'missing':
        return lines < items
    if kind == 'extra':
        return lines > items
    if kind == 'count':
        return lines == items and mapped
    return False


def _v16_missing_lines(obj, faults):
    """T3: a cart with fewer lines than the request has items. Each item of the brief is its own product (the brief's"""
    if len(obj.items) < 2 or any(_v16_fault_kind(f) == 'missing' for f in faults):
        return []
    ids = [i for i in obj.cart_ids() if (obj.held_units(i) or 0) > 0]
    short = len(obj.items) - len(ids)
    if not ids or short <= 0:
        return []
    if obj.left() < obj.tail() + 3 * short or obj.model_room() < V16_COVER_ROOM:
        return []
    names = ', '.join(f'item {n} ({item.name})' for n, item in enumerate(obj.items, 1))
    return [f'the cart has {len(ids)} line(s) for {len(obj.items)} items ({names}): each item needs its own line, so search for the one(s) still missing and add the best fit, or end without a purchase if the store has none']


def _v16_line_faults(obj, keep=None):
    """T3 + T4: the line faults that hold the buyer's checkout. While v16's two holds and step margin allow, every..."""
    keep = obj.tail() if keep is None else keep
    base = obj.line_holds < 2 and obj.left() > keep + 2
    obj.__dict__['v16_late'] = not base
    if not base and not V16_HOLD_KIND:
        return []
    if not base and obj.left() <= keep:
        return []
    faults = list(obj.line_faults())
    if V16_COVERAGE:
        faults += _v16_missing_lines(obj, faults)
    if base:
        return faults
    lines = len([i for i in obj.cart_ids() if (obj.held_units(i) or 0) > 0])
    kinds = [_v16_fault_kind(f) for f in faults]
    mapped = not any(k in ('missing', 'extra') for k in kinds)
    hard = [f for f, k in zip(faults, kinds) if _v16_hard(k, lines, len(obj.items), mapped)]
    if not hard:
        return []
    need = sum(V16_FIX_STEPS.get(_v16_fault_kind(f), 2) for f in hard)
    if obj.left() < keep + need or obj.model_room() < V16_HOLD_ROOM:
        return []
    held = obj.__dict__.setdefault('v16_hard_holds', {})
    mark = obj.cart_mark()
    if held.get(mark, 0) >= V16_HARD_HOLDS:
        return []
    held[mark] = held.get(mark, 0) + 1
    return hard


def _v16_keep(obj):
    """T4: the steps the checkout itself keeps: tail() without its one step per cart line whose offer is unread (t..."""
    return obj.tail() - len(obj.unread_lines())


def _v16_last_hold(obj):
    """T4 on the last steps: run_calls' checkout checks start only with more than 2 steps left, so a hard line fau..."""
    if not V16_HOLD_KIND or obj.finished or obj.left() > 2 or not obj.roles.get('cart'):
        return []
    said = obj.cart_said
    if obj.cart_said_at >= obj.cart_at and _failed(_json_obj(said) if isinstance(said, str) else said):
        return []
    if set(obj.__dict__.get('v16_refused') or ()) & set(obj.cart_ids()):
        return []
    hard = _v16_line_faults(obj, _v16_keep(obj))
    if hard:
        obj.__dict__['v16_fix_due'] = obj.cart_mark()
    return hard


def _v16_note_refusal(obj, args, observation):
    """T4: the listings named in a cart call the store refused (kept until a later cart call naming them is accept..."""
    ids = set()
    for value in (args or {}).values():
        for part in (value if isinstance(value, list) else [value]):
            for v in (part.values() if isinstance(part, dict) else [part]):
                if isinstance(v, str) and v in obj.rows:
                    ids.add(v)
    refused = obj.__dict__.setdefault('v16_refused', set())
    if _failed(observation):
        refused |= ids
    else:
        refused -= ids


def _v16_fix_due(obj, name):
    """T4 on the last steps: after a last-steps hold, one call of the cart tool may use a step tail() keeps for un..."""
    due = obj.__dict__.get('v16_fix_due')
    return bool(V16_HOLD_KIND and due and name) and name == obj.roles.get('cart') and due == obj.cart_mark() and obj.left() > _v16_keep(obj)


def _v16_full_query(obj, wanted, noun):
    """T9, typed query size: v16's opening query carries at most 2 of an item's searchable values. An item with mo..."""
    values = list(dict.fromkeys(w for w in wanted if w))
    if not V16_QUERY_TYPED or len(values) <= 2 or obj.word_votes['any'] > obj.word_votes['all']:
        return ''
    query = ' '.join(values + [noun])
    obj.__dict__.setdefault('v16_full_texts', set()).add(' '.join(query.split()))
    return query


def _v16_full_probe(obj, ordered):
    """T9 for the interview's value probes (they serve every task, also the single-item tasks the code opening ski..."""
    values = [(v, _km_store_words(v)) for v in ordered]
    values = [(v, w) for v, w in values if w]
    if not V16_QUERY_TYPED or len(values) <= 2 or obj.word_votes['any'] > obj.word_votes['all']:
        return None
    words = list(dict.fromkeys(w for _, ws in values for w in ws))
    label = ' + '.join(v for v, _ in values)
    obj.__dict__.setdefault('v16_full_probes', set()).add(label)
    return (label, words)


def _v16_probe_query(obj, label, words, noun):
    """T9: one value probe's query. v16's probes: the words and the noun, cut at KM_STORE_READS words. The typed"""
    full = V16_QUERY_TYPED and label in obj.__dict__.get('v16_full_probes', ())
    query = ' '.join((words + ([noun] if noun and noun not in words else []))[:None if full else KM_STORE_READS])
    if full:
        obj.__dict__.setdefault('v16_full_texts', set()).add(' '.join(query.split()))
    return query


def _v16_probe_pages(obj, label, limit):
    """T9: the extra pages one value probe may read: none for the typed all-values probe (one step, like the openi..."""
    return 0 if V16_QUERY_TYPED and label in obj.__dict__.get('v16_full_probes', ()) else limit


def _v16_no_vote(obj, text):
    """T9: a typed all-values query casts no store-word vote (learn_words). A store that reads only its first words"""
    return bool(V16_QUERY_TYPED) and ' '.join(str(text).split()) in obj.__dict__.get('v16_full_texts', ())


def _v16_open_done(obj, number):
    """T3: whether the opening stops querying for an item: it has its typed row count (_v16_open_each), or, on a t..."""
    have = obj.rows_of_item(number)
    want = _v16_open_each(obj)
    if have >= want:
        return True
    return want > OPEN_EACH and have >= OPEN_EACH and (obj.step >= obj.max_steps // V16_OPEN_SHARE or obj.clock() > V16_OPEN_BY)


def _v16_refault(obj):
    """T4: the line faults after Cairn set the cart's quantities itself. After a hold within v16's holds, all of t..."""
    return _v16_line_faults(obj) if obj.__dict__.get('v16_late') else obj.line_faults()

def _v16_alts_on(obj):
    """Hint alternates (V16_PLAN_ALTS), typed by the task's shape: on only in a task with 2+ items and more free m..."""
    if not V16_PLAN_ALTS:
        return False
    return len(obj.items) >= 2 and obj.msgs_free() > len(obj.items)


def _v16_plan_seat(obj, seat_input):
    """Right after v16's planner call (its prompt and answer unchanged): keeps the planner's input for the alternates"""
    obj.__dict__['v16_alt_seat'] = seat_input
    obj.__dict__['v16_alt_picks'] = []
    obj.__dict__['v16_alts'] = {}
    obj.__dict__['v16_alts_typed'] = _v16_alts_on(obj)
    obj.__dict__['v16_alts_fetched'] = False


def _v16_alt_note(obj, number, label, hint):
    """Keeps each hinted pick of the planner's answer (item, label, hint words); never raises."""
    try:
        if obj.__dict__.get('v16_alts_typed'):
            obj.__dict__.setdefault('v16_alt_picks', []).append((number, label, ' '.join(str(hint or '').split())[:120]))
    except Exception:
        pass


def _v16_alt_label(text):
    """A model label cleaned as plan_lanes cleans the planner's labels; '' when unusable."""
    label = re.split('\\s+(?:and|or)\\s+|[/,;(]', str(text or ''))[0].strip().rstrip('?.')
    return label if label and len(label.split()) <= 5 else ''


def _v16_twin(one, other):
    """Two labels for one property in other spellings: the same word beginnings (first four letters of each word of"""
    stems = lambda text: {w[:4] for w in re.findall('[a-z]+', _km_words(text)) if len(w) >= 3 and w not in KM_PAIR_GENERIC}
    a = stems(one)
    return bool(a) and a == stems(other)


def _v16_waiting(obj, number):
    """Items other than this one that have had no question yet and still have a label to ask."""
    waiting = 0
    for n, lane in (obj.lanes or {}).items():
        if n == number or obj.lane_spent.get(n, 0):
            continue
        used = obj.lane_used.get(n, set())
        if any((_km_words(x) not in used and (not obj.told_about(n, x)) for x in lane)):
            waiting += 1
    return waiting


def _v16_fits(obj, owed, ask=0):
    """Whether `ask` more questions still leave room for `owed` later ones: for each a free message, a step above the"""
    return obj.msgs_free() - ask >= owed and obj.left() - ask - owed > 6 and obj.clock() + V16_ALT_PACE * (ask + owed) <= KM_QUESTION_BY


def _v16_room(obj, number, ask=1):
    """Whether `ask` more questions for this item (alternates) may go out now: never while another item has had no"""
    if _v16_waiting(obj, number):
        return False
    owed = len(obj.follow_up or [])
    return not owed or _v16_fits(obj, owed, ask)


def _v16_fetch_alts(obj):
    """Once per interview, when the hint walk has no hinted pick left: for the hinted picks whose own question was..."""
    try:
        if obj.__dict__.get('v16_alts_fetched'):
            return bool(obj.__dict__.get('v16_alts'))
        obj.__dict__['v16_alts_fetched'] = True
        if not obj.__dict__.get('v16_alts_typed') or obj.clock() > KM_ASK_BY - V16_ALT_ROOM or KM_HEAVY not in obj.judges():
            return False
        hints = obj.__dict__.get('hint_labels') or {}
        hit = obj.__dict__.get('v16_alt_hit') or set()
        named = obj.__dict__.get('v16_named') or set()
        picks = []
        for number, label, hint in obj.__dict__.get('v16_alt_picks') or []:
            held = hints.get(number) or []
            spelled = next((x for x in held if _km_words(x) == _km_words(label) or _km_spelled(x) == _km_spelled(label)), None)
            if spelled is None or (number, _km_words(spelled)) in hit or obj.told_about(number, spelled):
                continue
            if (number, _km_words(spelled)) not in named or any((f[0] == number and f[1] and _km_words(f[1][0]) == _km_words(spelled) for f in obj.follow_up or [])):
                continue
            if not _v16_room(obj, number):
                continue
            if all((p[1] != spelled or p[0] != number for p in picks)):
                picks.append((number, spelled, hint))
        if not picks:
            return False
        lines = [f'item {n}: {label}' + (f' (from: "{hint}")' if hint else '') for n, label, hint in picks]
        given = obj.__dict__.get('v16_alt_seat', '') + '\n\nHINTED PICKS WITHOUT AN ANSWER:\n' + '\n'.join(lines)
        got = obj.ask_json(KM_ALTS, given, [KM_HEAVY], KM_ALT_TOKENS) or {}
        table = obj.key_table()
        plain = lambda text: re.sub('our\\b', 'or', re.sub('(?<=[a-z]{3})s\\b', '', _km_words(text)))
        found = {}
        for entry in _km_items(got.get('others')):
            if not isinstance(entry, dict):
                continue
            number = _km_count(entry.get('item'))
            if not number:
                digits = re.search('\\d+', str(entry.get('item') or ''))
                number = int(digits.group()) if digits else 0
            mine = [(n, label) for n, label, _ in picks if not number or n == number]
            said = plain(str(entry.get('pick') or ''))
            base = next(((n, label) for n, label in mine if plain(label) == said), None)
            if base is None and len(mine) == 1:
                base = mine[0]
            if base is None:
                continue
            keys = entry.get('keys')
            keys = keys.split(',') if isinstance(keys, str) else _km_items(keys)
            found.setdefault(base, []).extend((k for k in keys if isinstance(k, str)))
        alts = {}
        new_hints = {n: list(v) for n, v in hints.items()}
        for number in sorted({n for n, _ in found}):
            held = list(hints.get(number) or [])
            by_plain = {}
            for key in obj.lane_keys(number, table):
                by_plain.setdefault(plain(key), key)
            taken = {_km_words(x) for x in held} | {w for n, w in named if n == number} | set(obj.lane_used.get(number, set()))
            per = []
            claimed = []
            for (n, base), names in found.items():
                if n != number:
                    continue
                valid = []
                for name in names:
                    key = by_plain.get(plain(name)) or by_plain.get(plain(_v16_alt_label(name)))
                    if not key:
                        continue
                    words = _km_words(key)
                    if re.search(KM_CATCH_ALL, words) or (_km_id_key(key) and (not re.search('\\w[ _]models?\\b', key))) or words in taken or obj.told_about(number, key) or any((words == _km_words(v) or _v16_twin(key, v) for v in valid + claimed)) or any((_v16_twin(key, x) for x in taken)):
                        continue
                    valid.append(key)
                    if len(valid) >= V16_ALT_MAX:
                        break
                claimed += valid
                per.append((base, valid))
            added = []
            for depth in range(V16_ALT_MAX):
                for base, valid in per:
                    if depth >= len(valid) or _km_words(valid[depth]) in taken or any((_v16_twin(valid[depth], x) for x in added)):
                        continue
                    taken.add(_km_words(valid[depth]))
                    added.append(valid[depth])
                    alts[(number, _km_words(valid[depth]))] = _km_words(base)
            if added:
                new_hints[number] = held + added
        if alts:
            obj.__dict__['hint_labels'] = new_hints
            obj.__dict__['v16_alts'] = alts
        return bool(alts)
    except Exception:
        obj.__dict__['v16_alts'] = {}
        return False


def _v16_alt_wait(obj, number, label):
    """True when this hint label is an alternate that must not be asked now: a question that named its hinted pick or"""
    try:
        base = (obj.__dict__.get('v16_alts') or {}).get((number, _km_words(label)))
        if base is None:
            return False
        if (number, base) in (obj.__dict__.get('v16_alt_hit') or set()):
            return True
        if (number, _km_words(label)) in (obj.__dict__.get('v16_named') or set()):
            return True
        return not _v16_room(obj, number)
    except Exception:
        return True


def _v16_alt_after(obj, number, labels, before, follow_before):
    """After every question (finish_ask) of a task typed for alternates: every label it named is kept as named for..."""
    try:
        if not obj.__dict__.get('v16_alts_typed'):
            return
        alts = obj.__dict__.get('v16_alts') or {}
        obj.__dict__.setdefault('v16_named', set()).update(((number, _km_words(x)) for x in labels))
        if obj.lane_found.get(number, 0) > before:
            hit = obj.__dict__.setdefault('v16_alt_hit', set())
            for x in labels:
                hit.add((number, _km_words(x)))
                if (number, _km_words(x)) in alts:
                    hit.add((number, alts[(number, _km_words(x))]))
        key = (number, _km_words(labels[0])) if labels else None
        if key in alts and (not obj.__dict__.get('v16_alt_closed') or key in (obj.__dict__.get('v16_alt_asked') or set())):
            fresh = [f for f in obj.follow_up if not any((f is g for g in follow_before))]
            others = len(obj.follow_up) - len(fresh) + _v16_waiting(obj, number)
            if fresh and others and (not _v16_fits(obj, others + len(fresh))):
                obj.follow_up[:] = [f for f in obj.follow_up if any((f is g for g in follow_before))]
    except Exception:
        pass


def _v16_alt_close(obj):
    """When the hint walk ends (alternates are asked only there): the alternates it asked stay the ones whose foll..."""
    try:
        named = obj.__dict__.get('v16_named') or set()
        obj.__dict__['v16_alt_asked'] = {k for k in obj.__dict__.get('v16_alts') or {} if k in named}
        obj.__dict__['v16_alt_closed'] = True
    except Exception:
        pass


def _v16_alt_partner(obj, number, label):
    """An alternate goes out with the first label of its item's lane that is not asked, told, named by an earlier"""
    try:
        alts = obj.__dict__.get('v16_alts') or {}
        if not V16_ALT_PAIR or (number, _km_words(label)) not in alts or obj.msg_limit <= KM_SCARCE_MESSAGES or (not obj.listing):
            return []
        mine = _km_spelled(label)
        stems = {w[:4] for w in re.findall('[a-z]+', label.lower()) if len(w) >= 3 and w not in KM_PAIR_GENERIC}
        used = obj.lane_used.get(number, set())
        named = obj.__dict__.get('v16_named') or set()
        for other in obj.lanes.get(number) or []:
            words = _km_words(other)
            if not words or words == _km_words(label) or words in used or (number, words) in named or obj.told_about(number, other) or re.search(KM_CATCH_ALL, words) or any((n == number and _v16_twin(other, w) for n, w in named)):
                continue
            spelled = _km_spelled(other)
            if mine and spelled and (_km_names(mine, spelled) or _km_names(spelled, mine)):
                continue
            if stems & {w[:4] for w in re.findall('[a-z]+', other.lower()) if len(w) >= 3 and w not in KM_PAIR_GENERIC}:
                continue
            return [other]
        return []
    except Exception:
        return []


def _v15_effort_due(obj, tools):
    """False for a buyer turn (a call that carries tools) on a long task when V15_LONG_EFFORT is on: no effort is..."""
    try:
        return not (V15_LONG_EFFORT and tools and obj.max_steps >= V14_FAST_STEPS)
    except Exception:
        return True


def _v15_page_arg(shape, observation, props):
    try:
        if not V15_PAGE_TYPE or not isinstance(shape, dict) or not isinstance(observation, dict) or not isinstance(props, dict):
            return shape
        arg, nxt = (shape.get('next_arg'), shape.get('next'))
        value = observation.get(nxt) if isinstance(nxt, str) else None
        if not arg or not isinstance(value, int) or isinstance(value, bool):
            return shape
        kinds = _kinds(props[arg]) if isinstance(props.get(arg), dict) else []
        if not kinds or 'integer' in kinds:
            return shape
        whole = [k for k, v in props.items() if isinstance(v, dict) and 'integer' in _kinds(v)]
        if len(whole) == 1:
            shape['next_arg'] = whole[0]
    except Exception:
        pass
    return shape


def _v15_page_seen(agent, name, args, seen):
    try:
        if not V15_PAGE_GUARD or not isinstance(args, dict):
            return
        obs = _unwrapped(seen)
        if not isinstance(obs, dict) or obs.get('error'):
            return
        lists = sorted((k for k, v in obs.items() if isinstance(v, list) and v and all((isinstance(r, dict) for r in v))))
        if not lists:
            return
        rows = json.dumps([obs[k] for k in lists], sort_keys=True, default=str)
        shape = (agent.__dict__.get('shapes') or {}).get(name)
        arg = shape.get('next_arg') if isinstance(shape, dict) else None
        page = args.get(arg) if arg else None
        later = isinstance(page, int) and (not isinstance(page, bool)) and page not in (0, 1) or (isinstance(page, str) and bool(page.strip()))
        base = json.dumps({k: v for k, v in args.items() if k != arg}, sort_keys=True, default=str)
        pages = agent.__dict__.setdefault('v15_pages', {}).setdefault((name, base), {})
        mark = json.dumps(page, sort_keys=True, default=str)
        again = isinstance(shape, dict) and isinstance(shape.get('next'), str) and obs.get(shape['next']) == page
        if later and again and any((m != mark and r == rows for m, r in pages.items())):
            shape['v15_stuck'] = True
        pages[mark] = rows
    except Exception:
        pass


def _v15_pointer_prop(agent, entry, prop, value, texts):
    p = ' '.join(prop.lower().replace('_', ' ').split())
    probe = ' '.join(value.lower().split()[:6])
    pat = '\\b' + re.escape(p) + '\\b'
    if not p or len(probe) < 8:
        return prop
    for text in texts:
        low = text.lower()
        at = low.find(probe)
        if at < 0:
            continue
        before, after = low[:at], low[at:]
        before = re.split('[.!?;](?:\\s|$)', before)[-1]
        if re.search(pat, before) or not re.search(pat, after):
            return prop
        found = re.search('\\d+', str(entry.get('item') or '1'))
        number = min(max(1, int(found.group()) if found else 1), len(agent.items))
        keys = set()
        for label, key, _, _ in agent.key_table():
            if len(agent.items) == 1 or agent.owner_of(label) == number:
                k = ' '.join(re.sub('(?<=[a-z])(?=[A-Z])', ' ', str(key)).replace('_', ' ').lower().split())
                if k and k != p:
                    keys.add(k)
        hits = [k for k in keys if re.search('\\b' + re.escape(k) + '\\b', before)]
        hits = [k for k in hits if not any((o != k and re.search('\\b' + re.escape(k) + '\\b', o) for o in hits))]
        return hits[0] if len(hits) == 1 else prop
    return prop


def _v15_fix_needs(agent, got, replies):
    try:
        needs = got.get('needs') if isinstance(got, dict) else None
        if not isinstance(needs, list):
            return got
        texts = [' '.join(r.split()) for r in replies if isinstance(r, str) and r.strip()]
        for entry in needs:
            if not isinstance(entry, dict) or ':' not in str(entry.get('need') or ''):
                continue
            prop, _, value = str(entry['need']).partition(':')
            prop, value = prop.strip(), value.strip()
            if not prop or not value:
                continue
            if entry.get('points') is True:
                if V15_POINTER_PROP:
                    named = _v15_pointer_prop(agent, entry, prop, value, texts)
                    if named and named != prop:
                        entry['need'] = f'{named}: {value}'
            elif V15_STRIP_AS:
                lead = re.match('(?:as|As)\\s+(?=\\S)', value)
                rest = value[lead.end():].strip() if lead else ''
                if lead and re.search('[a-z0-9]', rest, re.I) and (not re.match(KM_REF_START, rest, re.I)) and (not re.match('(?:is|shown|pictured|pictures?|posted|needed|usual|well|such|follows)\\b', rest, re.I)):
                    entry['need'] = f'{prop}: {rest}'
        return got
    except Exception:
        return got


def _v15_raised(agent, lines, dropped, was):
    try:
        if not V15_OLD_PRICE or dropped or was is not None:
            return {}
        first = agent.__dict__.get('v15_first_price') or {}
        out = {}
        for i in lines:
            old, new = first.get(i), agent.price_of(i)
            if isinstance(old, float) and isinstance(new, float) and old < new:
                out[i] = old
        cap = agent.budget if isinstance(agent.budget, (int, float)) and (not isinstance(agent.budget, bool)) else None
        if out and cap is not None:
            if agent.brief.get('budget_scope') == 'each':
                if any(((agent.price_of(i) or 0.0) > cap for i in agent.cart_ids())):
                    return {}
            elif sum(((agent.price_of(i) or 0.0) * (q if isinstance(q, int) else 1) for i, q in agent.cart_lines.items())) > cap:
                return {}
        return out
    except Exception:
        return {}
V14_SPARE_MESSAGES = 5
V14_DECLINE_OPENS = 4
V14_REVIEW_ROWS = 8
V14_FAST_STEPS = 60
V14_FAST_EFFORT = 'medium'
V14_RANGE_UPPER = '\\b(?:at\\s+most|up\\s+to|under|below|less\\s+than|max(?:imum)?(?:\\s+of)?)\\s+(\\d+(?:\\.\\d+)?)\\s*([a-z]{1,10})\\b|(?<![\\d.])(\\d+(?:\\.\\d+)?)\\s*([a-z]{1,10})\\s+(?:or\\s+(?:less|under|below|lower|smaller|fewer)|max(?:imum)?)\\b'
V14_RANGE_LOWER = '\\b(?:at\\s+least|over|above|more\\s+than|min(?:imum)?(?:\\s+of)?)\\s+(\\d+(?:\\.\\d+)?)\\s*([a-z]{1,10})\\b|(?<![\\d.])(\\d+(?:\\.\\d+)?)\\s*([a-z]{1,10})\\s+(?:or\\s+(?:more|over|above|higher|larger|greater|bigger)|min(?:imum)?)\\b'
V14_NOT_UNIT = '(?:or|and|to|of|in|an?|the|x|for|per|each|than|with|at|by|from|up|no|not|is|are)'


def _v14_stale(obj: Any, number: int, values: list[str], forms: dict[str, list[str]], query: str) -> bool:
    """A query of the cheapest re-search holds a value whose requirement is no longer in force (dropped while it r..."""
    try:
        now = {v for v, _ in obj.value_words(number)}
        if HUNT_WIDER:
            now |= set(obj.pointer_values(number))
        low = ' '.join(query.lower().split())
        for value in values:
            if value in now:
                continue
            for form in [value] + list(forms.get(value, [])):
                form = ' '.join(str(form).lower().split())
                if form and re.search('(?<![a-z0-9])' + re.escape(form) + '(?![a-z0-9])', low):
                    return True
        return False
    except Exception:
        return False


V14_PAIR_VERB = '\\b(?:go(?:es)?|went)\\s+(?:well\\s+|together\\s+)?with\\b|\\bpair(?:s|ed)?\\s+(?:well\\s+|up\\s+)?with\\b'
V14_PAIR_STRICT = '\\bgo(?:es)?\\s+(?:together\\s+)?with\\b|\\bpairs\\s+with\\b'
V14_GLUE = '(?:a|an|the|only|just|also|at|in|on|for|from|of|to|by|as|or|and|but|so|our|my|your|this|that|these|those|its|their|it|they|them|we|you|he|she|which|who|is|are|be|any|all|every|each|per|than|with|when|if|while|like|everything|anything|something|many|most)'


def _v14_norm(part: Any) -> str:
    return ' '.join(re.sub('[^a-z0-9 -]', ' ', str(part).lower()).split())


def _v14_held(record: Any) -> list[tuple[str, str]]:
    """(key, text) of every string the page holds under a key that is not a text key (as _own_value reads them)."""
    held: list[tuple[str, str]] = []

    def walk(node: Any, key: str, depth: int) -> None:
        if depth > 5:
            return
        if isinstance(node, dict):
            for k, v in node.items():
                if not re.search(OWN_TEXT_KEY, str(k).lower()):
                    walk(v, str(k), depth + 1)
        elif isinstance(node, list):
            for v in node:
                walk(v, key, depth + 1)
        elif isinstance(node, str):
            held.append((key, node))
    walk(record, '', 0)
    return held


def _v14_names_prop(prop: str, key: str) -> bool:
    return bool(str(prop).strip()) and (_names(_stem(prop), _stem(key)) or _same_prop(prop, key))


def _v14_attr_named(record: Any, value: str, prop: str) -> bool:
    """The page holds exactly this value (punctuation aside) under a key that names the property (any key without..."""
    want = _v14_norm(value)
    if not want:
        return False
    return any((_v14_norm(piece) == want and (not str(prop).strip() or _v14_names_prop(prop, key)) for key, text in _v14_held(record) for piece in re.split('[,;/|]', text)))


def _v14_outside(record: Any) -> list[str]:
    """The page's sentences, titles and attribute values that hold no pairing talk, normalised."""
    return [_v14_norm(s) for t in _page_text(record) for s in re.split('(?<=[.!?;])\\s+', ' '.join(str(t).split()).lower()) if not re.search(PAIR_TALK, s)]


def _v14_loose(record: Any, value: str) -> bool:
    """The page names this value outside its pairing talk in some form: a whole word or phrase (also inside a longer"""
    want = _v14_norm(value)
    if not want:
        return False
    whole = '(?<![a-z0-9])' + re.escape(want) + '(?![a-z0-9])'
    flat = re.sub('[^a-z0-9]', '', want)
    single = ' ' not in want and '-' not in want and len(want) >= 3
    for text in _v14_outside(record):
        if re.search(whole, text):
            return True
        tokens = re.findall('[a-z0-9]+', text)
        for i in range(len(tokens)):
            joined = ''
            for token in tokens[i:i + 4]:
                joined += token
                if joined == flat:
                    return True
                if len(joined) >= len(flat):
                    break
        if single and any((t != want and len(t) >= 3 and (t.startswith(want) or want.startswith(t)) and abs(len(t) - len(want)) <= 4 for t in tokens)):
            return True
    return False


def _v14_pair_side(record: Any, read: str, prop: str='') -> tuple[str, str]:
    """Which side of the page's pairing statement a value read from the page is on: ('partner', read) when read is..."""
    try:
        norm = _v14_norm
        want = norm(read)
        if not want or re.fullmatch(V14_GLUE, want.split()[0]) or re.fullmatch(V14_GLUE, want.split()[-1]):
            return ('', '')
        mark = '(?<![a-z0-9])' + re.escape(want) + '(?![a-z0-9])'
        texts = [' '.join(str(t).split()) for t in _page_text(record)]
        pieces = [s for t in texts for s in re.split('(?<=[.!?;])\\s+', t.lower())]
        sentences = [s for s in pieces if re.search(PAIR_TALK, s) and re.search(mark, norm(s))]
        if not sentences:
            return ('', '')
        plain = [s for s in pieces if not re.search(PAIR_TALK, s)]
        rest = ' '.join((norm(s) for s in plain))
        facts = {str(k): norm(v) for k, v in (_fact_block(record) or {}).items() if isinstance(v, str)}
        tail = norm(prop).split()
        mine_words = set(want.split())
        named = lambda key: bool(tail) and _v14_names_prop(prop, key)
        held = _v14_held(record)
        key_words = sorted({tuple(_words(k).split()) for k, _ in held} | {tuple(_words(k).split()) for k in facts}, key=len, reverse=True)

        def strength(value: str) -> int:
            """2: an attribute holds exactly this value (punctuation aside: "3.5mm" is read as "3 5mm"); 0 when a longer"""
            if not value or all((glue(w) for w in value.split())):
                return 0
            if any((norm(piece) == value for _, text in held for piece in re.split('[,;/|]', text))):
                return 2
            bounded = '(?<![a-z0-9])' + re.escape(value) + '(?![a-z0-9])'
            if any((re.search(bounded, f) for f in facts.values())):
                return 0
            return 1 if re.search(bounded, rest) else 0

        def glue(word: str) -> bool:
            return word not in mine_words and re.fullmatch(V14_GLUE, word) is not None

        def crowded(subject: list[str]) -> bool:
            """The subject also holds another of the page's attribute values ("its black us plug type"): which value the"""
            text = ' ' + ' '.join(subject) + ' '
            text = text.replace(f' {want} ', ' | ')
            if tail:
                text = text.replace(' ' + ' '.join(tail) + ' ', ' | ')
            for run in re.split('\\|', text):
                words = [w for w in run.split() if not glue(w)]
                for n in range(1, min(3, len(words)) + 1):
                    if any((_own_value(record, ' '.join(words[i:i + n])) for i in range(len(words) - n + 1))):
                        return True
            return False

        def unkey(words: list[str], other: list[str]=()) -> list[str]:
            """Drops trailing words that name one of the page's keys ("2 pin plug type", "white color"; review 3), only"""
            words, other = (list(words), list(other))
            for kw in key_words:
                if kw and len(words) > len(kw) and tuple(words[-len(kw):]) == kw and (_v14_names_prop(prop, ' '.join(kw)) or tuple(other[-len(kw):]) == kw):
                    return words[:-len(kw)]
            return words

        def value_of(words: list[str], other: list[str]=()) -> tuple[str, bool]:
            words = list(words)
            while words and words[0] in ('a', 'an', 'the'):
                words.pop(0)
            cut = next((k for k, w in enumerate(words) if glue(w)), len(words))
            kept = words[:cut]
            if tail and len(kept) > len(tail) and kept[-len(tail):] == tail:
                kept = kept[:-len(tail)]
            return (' '.join(unkey(kept, other)), cut < len(words))

        def stated(value: str) -> bool:
            """The page gives this value as its own: an attribute named for the property, or "<property>: value" in its"""
            if _v14_attr_named(record, value, prop):
                return True
            shape = '[^a-z0-9]+'.join((re.escape(w) for w in value.split()))
            for s in plain:
                for hit in re.finditer('(?<![a-z0-9])([a-z][a-z _-]{0,30}?)\\s*[:\uff1a]\\s*(?=' + shape + '(?![a-z0-9]))', s):
                    label = hit.group(1).strip()
                    if label and (not tail or (named(label) and _v14_names_prop(label, prop))):
                        return True
            return False
        def labeled_form(value: str) -> bool:
            """The page labels its own value as a longer form of this one-word value: "Material: Wooden" for "wood" """
            if ' ' in value or '-' in value or len(value) < 4:
                return False
            for s in plain:
                for hit in re.finditer('(?<![a-z0-9])([a-z][a-z _-]{0,30}?)\\s*[:\uff1a]\\s*(?=([a-z0-9]+))', s):
                    label, word = hit.group(1).strip(), hit.group(2)
                    if label and (not tail or named(label)) and word != value and word.startswith(value) and len(word) - len(value) <= 4:
                        return True
            return False
        owned = [v for v in {norm(piece) for k, text in held if named(k) for piece in re.split('[,;/|]', text)} if v and (not all((glue(w) for w in v.split())))]
        votes: set[tuple[str, str]] = set()
        joins = '[,;]' if ' and ' in f' {want} ' else '[,;]|\\band\\b'
        for sentence in sentences:
            clauses = [c.split(':')[-1] for c in re.split(joins, sentence)]
            verbs = [re.search(V14_PAIR_VERB, c) is not None for c in clauses]
            listy = True
            for c in clauses[next((i for i, v in enumerate(verbs) if v), len(clauses)):]:
                if not norm(c).split():
                    continue
                link = re.search(V14_PAIR_VERB, c) or re.search('\\bwith\\b', c)
                if not link or len(norm(re.split('\\b(?:is|are)(?:\\s+that)?\\b', c[:link.start()])[-1]).split()) > 3 or len(norm(c[link.end():]).split()) > 3:
                    listy = False
                    break
            strict_list = listy and all((re.search(V14_PAIR_STRICT, c) for c, v in zip(clauses, verbs) if v))
            for k, clause in enumerate(clauses):
                talk = re.search(V14_PAIR_VERB, clause) or (re.search('\\bwith\\b', clause) if listy and any(verbs[:k]) else None)
                if not talk:
                    continue
                strict = re.search(V14_PAIR_STRICT, clause) is not None if verbs[k] else strict_list
                if re.search("\\b(?:not|no|never|cannot|nothing|none)\\b|n't\\b", clause[:talk.start()]):
                    if re.search(mark, norm(clause)):
                        votes.add(('', ''))
                    continue
                subject = norm(re.split('\\b(?:is|are)(?:\\s+that)?\\b', clause[:talk.start()])[-1]).split()
                object_ = norm(clause[talk.end():]).split()
                pointer = bool(subject) and subject[0] in ('its', 'that', 'this')
                if subject in ([], ['which'], ['that']):
                    j = k - 1
                    while j >= 0 and (not norm(clauses[j]).split()):
                        j -= 1
                    if j < 0 or verbs[j] or (re.search('\\bwith\\b', clauses[j]) and any(verbs[:j])):
                        continue
                    subject = norm(clauses[j]).split()
                    pointer = any((strength(' '.join(subject[-n:])) >= 1 for n in range(1, min(4, len(subject)) + 1)))
                    if not pointer:
                        continue
                elif subject[0] == 'the' and sum(verbs) == 1 and len(subject) <= 4:
                    pointer = not any((strength(' '.join(subject[-n:])) == 2 for n in range(1, len(subject))))
                value, cut = value_of(object_, subject)
                on_right = value == want
                on_left = re.search(mark, ' '.join(subject)) is not None if pointer else ' '.join(subject[-len(want.split()):]) == want
                if on_left == on_right:
                    if on_left:
                        votes.add(('', ''))
                    continue
                if pointer:
                    if on_right:
                        votes.add(('partner', read))
                    else:
                        known = strength(want)
                        votes.add(('own', value) if strict and re.search('\\bgo(?:es)?\\s+together\\s+with\\b', clause) and value and (not cut) and len(value.split()) <= 4 and known >= 1 and known >= strength(value) and (not crowded(subject)) else ('', ''))
                    continue
                anchors = [v for v in owned if re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', norm(sentence))]
                if anchors and (not any((re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', side) for v in anchors for side in (' '.join(subject), value)))):
                    votes.add(('', ''))
                    continue
                other = subject if on_right else value.split()
                tries = [' '.join(other[-n:]) if on_right else ' '.join(other[:n]) for n in range(1, len(other) + 1)]
                theirs, mine = (max((strength(t) for t in tries), default=0), strength(want))
                if theirs == mine == 0 and labeled_form(' '.join(other)) and (not _v14_loose(record, want)):
                    theirs = 1
                if theirs > mine and theirs >= 1:
                    votes.add(('partner', read))
                elif mine > theirs and mine >= 1 and strict and stated(want):
                    if on_right:
                        left = unkey(subject, object_)
                        partner = ' '.join(left) if len(left) <= 2 and (not any((glue(w) for w in left))) else ''
                    else:
                        partner = value if value and (not cut) and len(value.split()) <= 4 else ''
                    sure = bool(tail) and _v14_attr_named(record, want, prop)
                    votes.add(('own', partner) if partner and (sure or not _v14_loose(record, partner)) else ('', ''))
                else:
                    votes.add(('', ''))
        if len(votes) != 1:
            return ('', '')
        side, value = votes.pop()
        if side == 'own':
            if norm(value) != want and _v14_attr_named(record, value, ''):
                return ('', '')
            shape = '(?<![a-z0-9])' + '[^a-z0-9]+'.join((re.escape(w) for w in value.split())) + '(?![a-z0-9])'
            for text in texts:
                hit = re.search(shape, text, re.I)
                if hit:
                    return ('own', hit.group(0))
            return ('own', value)
        return (side, value)
    except Exception:
        return ('', '')


def _v14_partner_pick(obj: Any, need: str, ident: str, read: str, ask: bool=True) -> tuple[str, bool]:
    """A pointer requirement that asks for what goes with another listing's value (its partner or counterpart; no..."""
    try:
        if not read or re.search(V14_EXCLUDE_WORDS, need, re.I) or re.search(OTHER_VALUE, need, re.I):
            return (read, False)
        if not (re.search(PARTNER_WORDS, need, re.I) or _partner_asked(str(obj.__dict__.get('request') or ''), need)):
            return (read, False)
        record = obj.full.get(ident) or obj.rows.get(ident)
        if not record:
            return (read, False)
        prop = need.partition(':')[0]
        side, value = _v14_pair_side(record, read, prop)
        if side == 'partner':
            return (read, True)
        if side == 'own' and ask:
            return (value, True)
        if ask and (not side):
            sure = bool(prop.strip()) and _v14_attr_named(record, read, prop)
            talk = any((re.search(V14_PAIR_STRICT, str(t).lower()) for t in _page_text(record)))
            if talk and (sure or not _fact_block(record)):
                other = obj.partner_said(need, ident, read)
                if other and other.lower() != read.lower() and _partner_only(record, other) and (sure or not _v14_loose(record, other)):
                    return (other, True)
        return (read, False)
    except Exception:
        return (read, False)


def _v14_mark_partner(obj: Any, need: str, ident: str) -> None:
    value = str((obj.__dict__.get('ref_values') or {}).get(need) or '')
    if value and _v14_partner_pick(obj, need, ident, value, False) == (value, True):
        obj.__dict__.setdefault('ref_wanted', {})[need] = True


def _v14_range(value: str) -> tuple[Any, Any, str] | None:
    """(low, high, unit) of a requirement value that bounds a number with a unit word ("at most 120 gb", "between..."""
    text = ' '.join(str(value).lower().replace('’', "'").split())
    parts = [' '.join(p.replace(',', '').split()) for p in re.split('[;()]|,\\s', text)]
    numbered = [p for p in parts if re.search('\\d', p)]
    if len(numbered) != 1:
        return None
    text = re.sub('\\b(?:no|not)\\s+less\\s+than\\b', 'at least', re.sub('\\b(?:no|not)\\s+more\\s+than\\b', 'at most', numbered[0]))
    if re.search("\\b(?:not|no|never|nothing|none|cannot|without|avoid|except|nor|neither|too)\\b|n't\\b", text):
        return None
    pair = re.search('\\b(?:between|from)\\s+(\\d+(?:\\.\\d+)?)(?:\\s*([a-z]{1,10}))?\\s+(?:and|to)\\s+(\\d+(?:\\.\\d+)?)\\s*([a-z]{1,10})\\b', text)
    if pair:
        unit = pair.group(4)
        if re.fullmatch(V14_NOT_UNIT, unit) or (pair.group(2) and pair.group(2) != unit):
            return None
        low, high = sorted((float(pair.group(1)), float(pair.group(3))))
        return (low, high, unit)
    upper, lower = (re.search(V14_RANGE_UPPER, text), re.search(V14_RANGE_LOWER, text))
    if bool(upper) == bool(lower):
        return None
    hit = upper or lower
    number, unit = (hit.group(1) or hit.group(3), hit.group(2) or hit.group(4))
    if not number or not unit or re.fullmatch(V14_NOT_UNIT, unit):
        return None
    return (None, float(number), unit) if upper else (float(number), None, unit)


def _v14_range_seen(obj: Any, number: int) -> list[str]:
    """In-range figures of an item's bounded requirement as the listings of the item's kind already seen write them"""
    try:
        item = obj.items[number - 1]
        refs = [m for _, m in obj.refs]
        bound, prop = None, ''
        for n, need in obj.needs_now():
            if n == number and ':' in need and need not in refs:
                bound = _v14_range(need.split(':', 1)[1])
                if bound:
                    prop = need.split(':', 1)[0].strip()
                    break
        if not bound:
            return []
        low, high, unit = bound
        cat_key = obj.category_key()
        budget = obj.budget if isinstance(obj.budget, (int, float)) and (not isinstance(obj.budget, bool)) and obj.budget > 0 else None
        shape ='(?<![\\d.])(\\d+(?:\\.\\d+)?)\\s?' + re.escape(unit) + '(?![a-z])'

        def tally(named: bool) -> tuple[dict[float, int], dict[float, dict[str, int]], dict[float, float]]:
            counts: dict[float, int] = {}
            forms: dict[float, dict[str, int]] = {}
            cheapest: dict[float, float] = {}
            for ident in obj.seen_order:
                record = obj.full.get(ident) or obj.rows.get(ident)
                if not isinstance(record, dict):
                    continue
                label = str(record.get(cat_key) or '') if cat_key else ''
                if cat_key and not (label and obj.owns(item, label)):
                    continue
                if obj.sold_out(ident) or ident in obj.gone or ident in obj.unavailable or (not obj.buyable(ident)):
                    continue
                cost = obj.price_of(ident)
                if budget is not None and cost is not None and cost > budget + 1e-09:
                    continue
                if named:
                    block = _fact_block(record) or {}
                    texts = [str(v) for k, v in block.items() if isinstance(v, (str, int, float)) and _names(_stem(prop), _stem(str(k)))]
                else:
                    texts = [str(t) for t in _page_text(record)]
                found = set()
                for text in texts:
                    for hit in re.finditer(shape, text.lower()):
                        figure = float(hit.group(1))
                        if (low is None or figure >= low) and (high is None or figure <= high):
                            found.add(figure)
                            form = ' '.join(hit.group(0).split())
                            forms.setdefault(figure, {})[form] = forms.setdefault(figure, {}).get(form, 0) + 1
                price = obj.price_of(ident)
                for figure in found:
                    counts[figure] = counts.get(figure, 0) + 1
                    if price is not None:
                        cheapest[figure] = min(cheapest.get(figure, price), price)
            return (counts, forms, cheapest)
        counts, forms, cheapest = tally(True)
        if not counts:
            counts, forms, cheapest = tally(False)
        ranked = sorted(counts, key=lambda f: (cheapest.get(f, float('inf')), -counts[f], f))
        return [max(forms[f], key=lambda k: forms[f][k]) for f in ranked]
    except Exception:
        return []


def _v14_learn_cap(obj: Any, rest: str, text: str, ids: list[str], count: int) -> None:
    """Two first-page searches (same other arguments) where one query is the other plus later words, listing the same"""
    try:
        words = [w for w in (w.strip('.,;:!?()[]"\'') for w in text.lower().split()) if w]
        log = obj.__dict__.setdefault('v14_cap_log', {}).setdefault(rest, [])
        if len(ids) >= 2 and words:
            for other, other_ids, other_count, query in log:
                if other == words or other_ids != tuple(ids) or other_count != count:
                    continue
                short, long_ = (other, words) if len(other) < len(words) else (words, other)
                if not short or long_[:len(short)] != short:
                    continue
                extra = [w for w in long_[len(short):] if w not in short]
                if not extra:
                    continue
                mark = lambda t: any((re.search('(?<![a-z0-9])' + re.escape(w) + '(?![a-z0-9])', t) for w in extra))
                listed = [' '.join((str(t) for t in _page_text(obj.full.get(i) or obj.rows.get(i) or {}))).lower() for i in ids]
                known = any((mark(' '.join((str(t) for t in _page_text(obj.full.get(i) or obj.rows.get(i) or {}))).lower()) for i in obj.seen_order))
                if known and any((not mark(t) for t in listed)):
                    cap = obj.__dict__.get('v14_word_cap')
                    obj.__dict__['v14_word_cap'] = min(cap, len(short)) if cap else len(short)
                    obj.__dict__['v14_cap_pair'] = (' '.join(short), ' '.join(long_))
        log.append((words, tuple(ids), count, ' '.join(text.split())))
    except Exception:
        return


def _v14_dear(obj: Any, ident: str) -> str:
    """The buyer's first open of a listing priced over the whole budget: a note instead of the call (no step used)..."""
    try:
        budget = obj.budget
        if not isinstance(budget, (int, float)) or isinstance(budget, bool) or budget <= 0:
            return ''
        price = obj.price_of(ident)
        if price is None or price <= budget + 1e-09 or obj.sold_out(ident):
            return ''
        live = {need for _, need in obj.needs_now()}
        if any((need in live and need not in obj.ref_values for _, need in obj.refs)):
            return ''
        told = obj.__dict__.setdefault('v14_dear_told', set())
        if ident in told:
            return ''
        told.add(ident)
        return f'Not run (no step used): {ident} was last seen at {_figure(price)}, more than the whole budget of {_figure(budget)}. Spend the step on listings inside the budget; call it again only if a requirement points at this page or you have reason to think its price changed.'
    except Exception:
        return ''


def _v14_open_unread(obj: Any) -> None:
    """Once per task, before the decline review: open up to V14_DECLINE_OPENS listings seen only as search rows th..."""
    try:
        if obj.__dict__.get('v14_decline_opened') or obj.finished:
            return
        obj.__dict__['v14_decline_opened'] = True
        budget = obj.budget if isinstance(obj.budget, (int, float)) and (not isinstance(obj.budget, bool)) and obj.budget > 0 else None
        cat_key = obj.category_key()
        if not cat_key:
            return
        ranks = obj.__dict__.get('row_ranks') or {}
        held = obj.__dict__.get('value_rows') or set()
        cart = set(obj.cart_ids())
        cheap = obj.brief.get('pick') == 'cheapest'
        per: dict[int, list[str]] = {}
        for ident in obj.seen_order:
            if ident in obj.full or ident in cart or ident not in obj.rows or obj.sold_out(ident) or ident in obj.gone or ident in obj.unavailable or not obj.buyable(ident):
                continue
            price = obj.price_of(ident)
            if budget is not None and price is not None and price > budget + 1e-09:
                continue
            label = str((obj.rows.get(ident) or {}).get(cat_key) or '')
            number = next((n for n, item in enumerate(obj.items, 1) if label and obj.owns(item, label)), 0)
            if number and ident not in per.setdefault(number, []):
                per[number].append(ident)
        price_or_top = lambda i: (obj.price_of(i) if obj.price_of(i) is not None else float('inf')) if cheap else ranks.get(i, (999, 0))[0]
        for ids in per.values():
            ids.sort(key=lambda i: (i not in held, price_or_top(i), obj.price_of(i) or 0.0))
        picks: list[str] = []
        while len(picks) < V14_DECLINE_OPENS and any(per.values()):
            for number in sorted(per):
                if per[number] and len(picks) < V14_DECLINE_OPENS:
                    picks.append(per[number].pop(0))
        room = obj.left() - obj.tail() - 6
        if not picks or room < 1:
            return
        obj.fill_facts(picks[:room], obj.tail() + 6)
    except Exception:
        return


def _v14_cheap_view(obj: Any, skip: list[str], limit: int) -> str | None:
    """The last check's other listings on a cheapest pick: listings seen that are inside the budget and of a reque..."""
    try:
        budget = obj.budget if isinstance(obj.budget, (int, float)) and (not isinstance(obj.budget, bool)) and obj.budget > 0 else None
        cat_key = obj.category_key()
        pool = []
        for ident in obj.seen_order:
            if ident in skip or obj.sold_out(ident) or ident in obj.gone or ident in obj.unavailable or ident in pool:
                continue
            record = obj.full.get(ident) or obj.rows.get(ident)
            if not record:
                continue
            price = obj.price_of(ident)
            if budget is not None and price is not None and price > budget + 1e-09:
                continue
            label = str(record.get(cat_key) or '') if cat_key and isinstance(record, dict) else ''
            if label and not any((obj.owns(item, label) for item in obj.items)):
                continue
            pool.append(ident)
        cost = lambda i: obj.price_of(i) if obj.price_of(i) is not None else float('inf')
        opened = sorted((i for i in pool if i in obj.full), key=cost)
        rows = sorted((i for i in pool if i not in obj.full), key=cost)
        opened = opened[:max(0, limit - min(len(rows), V14_VIEW_ROWS))]
        shown = sorted(opened + rows[:max(0, limit - len(opened))], key=lambda i: (cost(i), i not in obj.full))
        return '\n'.join((('' if i in obj.full else 'ROW (its page is not read) ') + _dump(_clip(obj.full.get(i) or obj.rows.get(i), 160))[:900] for i in shown))
    except Exception:
        return None


def _v14_pair_rescue(obj: Any) -> bool:
    """The decline step and the last chance for items that must fit each other (v14 Phase 1 kept them off for pairs)."""
    return V14_PAIR_RESCUE and REVIEW_BUY and bool(obj.roles.get('cart')) and bool(obj.roles.get('buy')) and bool(obj.bound) and (obj.brief.get('pick') not in ('most', 'least')) and _v14_fit_readable(obj)


def _v14_fit_readable(obj: Any) -> bool:
    """The store's pages let code read fit for every pair of items that must fit each other: a series system, or m..."""
    try:
        index = obj.fit_index()
        marks = index['marks']
        for part, main in obj.bound:
            if obj.link_system(part, main, index):
                continue
            if any(((marks.get(i) or {}).get('codes') for i in obj.item_ids(main))) and any((obj.fit_set(i, index) for i in obj.item_ids(part))):
                continue
            return False
        return True
    except Exception:
        return False


def _v14_pairs_known(obj: Any, planned: list[str]) -> bool:
    """Every pair of items that must fit each other is known to fit in the planned set: a series both pages carry..."""
    try:
        index = obj.fit_index()
        marks = index['marks']
        for part, main in obj.bound:
            devices = [i for i in planned if i in obj.item_ids(main)]
            parts = [i for i in planned if i in obj.item_ids(part)]
            if len(devices) != 1 or not parts:
                return False
            device = devices[0]
            system = obj.link_system(part, main, index)
            codes = set((marks.get(device) or {}).get('codes') or [])
            for line in parts:
                if system:
                    carrier, _, families = system
                    carried, namer = (line, device) if carrier == part else (device, line)
                    if obj.link_holds(carried, namer, families, index) is True:
                        continue
                barred = set((marks.get(line) or {}).get('bars') or [])
                if codes and any((_code_hit(p, c) for p in obj.fit_set(line, index) for c in codes)) and (not any((_code_hit(p, c) for p in barred for c in codes))):
                    continue
                return False
        return True
    except Exception:
        return False


def _v14_effort(obj: Any, tools: Any) -> str:
    """Buyer turns (calls that carry tools) on a long task think at V14_FAST_EFFORT once, at the pace so far, the..."""
    try:
        if V14_FAST_LONG and tools and obj.max_steps >= V14_FAST_STEPS:
            if obj.__dict__.get('v14_fast'):
                return V14_FAST_EFFORT
            began, at = obj.__dict__.setdefault('v14_pace_from', (obj.step, obj.clock()))
            if obj.step - began >= 8:
                spent = obj.clock()
                if (spent - at) / (obj.step - began) * (obj.max_steps - obj.step) > max(0.0, LAST_TURN - spent):
                    obj.__dict__['v14_fast'] = True
                    return V14_FAST_EFFORT
    except Exception:
        pass
    return HAIKU_EFFORT


def _v14_page_vote(obj: Any, rows: list[Any]) -> None:
    """One vote per distinct search page with 3+ prices, all known: rising or not (V14_PRICE_ORDER)."""
    try:
        prices = [obj.price_of(i) for i, _ in rows]
        if len(prices) < 3 or None in prices:
            return
        seen = obj.__dict__.setdefault('v14_vote_pages', set())
        mark = tuple((i for i, _ in rows))
        if mark in seen:
            return
        seen.add(mark)
        votes = obj.__dict__.setdefault('v14_price_votes', [0, 0])
        votes[0 if all((a <= b for a, b in zip(prices, prices[1:]))) else 1] += 1
    except Exception:
        return


def _v14_sorted(obj: Any, observation: Any) -> bool | None:
    """A result page is price-ordered: 5+ rising prices; 3-4 rising prices only when at least V14_SORTED_VOTES search"""
    try:
        rows = obj.records_in(observation)
        prices = [obj.price_of(i) for i, _ in rows]
        if len(prices) < 3 or None in prices:
            return False
        _v14_page_vote(obj, rows)
        if not all((a <= b for a, b in zip(prices, prices[1:]))):
            return False
        if len(prices) >= V14_SORTED_MIN:
            return True
        votes = obj.__dict__.get('v14_price_votes') or [0, 0]
        return votes[1] == 0 and votes[0] >= V14_SORTED_VOTES
    except Exception:
        return None
WALK_PAGES = 8
AHEAD_PAGES = 2
AHEAD_ROOM = 20
HEAVY_ROOM = 0.02
WAITS = (4, 10, 20, 35)
WAIT_TOTAL = 45
BUSY = 'in-flight'
BUSY_WAITS = (4, 10)
BUSY_TRIES = 4
BUSY_TOTAL = 120.0
BUSY_WORDS = 'in_flight_budget|in-flight requests'
BRIEF_BY = 120.0
BRIEF_GAP = 10.0
OUTAGE_BY = 150.0
SHOW_CHARS = 450
LIST_CHARS = 200
HUNT_STEPS = 24
ENV_GAP = 0.25
OPEN_GAP = 0.5
TABLE_KEYS = 18
CHEAPER_SHOWN = 4
OVERRIDE_MARK = r"\bnot (?:taken )?(?:from |to |by )?this\b|\brather than (?:to )?this\b|\binstead of this\b|\bfrom that (?:product|item|listing)\b|\b(?:another|a different) (?:product|listing|item)\b"
OVERRIDE_FOR = r"(?:for|as for|regarding) (?:its |the |this item's )?([a-z][a-z0-9 /\-]{1,40}?), (?:check|see|look at|look to|refer to|consult|go by|use|take it from|get it from)\b(.*)"
OVERRIDE_TAKE = r"(?:take|get) (?:its |the )?([a-z][a-z0-9 /\-]{1,40}?) from\b(.*)"
OVERRIDE_TAKEN = r"(?:its |the |this item's )?(?:whether it is )?([a-z][a-z0-9 /\-]{1,40}?) (?:comes|is to be taken|should be taken|must be taken|is taken|is copied|is borrowed|is drawn) from\b(.*)"
CHEAP_HOLDS = 2
CHEAP_LIMIT = r'\d|\b(?:at least|at most|minimum|maximum|under|over|below|above|between|up to|no more|no less|not|unlike|except|without|other than|same as|like the|near)\b'
QUIET_WORD = 4
OPEN_LATER = 2
PAGE_ATTR_CHARS = 700
PAGE_REST_CHARS = 300
NO_NAME = ('none', 'null', 'n/a', 'unknown')
ASK_TURNS = 2
MESSAGE_FIELD = '(?:^|_)(?:texts?|body|messages?|notes?|contents?|questions?|msg|say)(?:_|$)'
NOT_MESSAGE = '(?:^|_)(?:id|ids|type|format|code|lang|language|kind)$'
TRAIL_ROOM = 15
FIT_PAGES = 2
CRASH_TURNS = 3
OPEN_MIN_STEPS = 20
OPEN_ROWS = 5
OPEN_ITEMS = 2
OPEN_SHARE = 5
OPEN_EACH = 6
OPEN_NOT = '\\b(?:not|no|other than|unlike|at most|at least|under|over|below|above|less|more|between|within|up to|or|same|listing)\\b'
SHORT_KEEP = 8
SET_SHOWN = 2
STOCK_OUT = '^(?:no|none|false|0|n)$|out[ _-]?of[ _-]?stock|sold[ _-]?out|unavailable|not[ _-]?available'
HUNT_WHOLE = 49
HUNT_GRACE = 25.0
HUNT_VALUE_CHARS = 30
ASK_WORDS = '\\b(?:one|each|single|first|time|many|much|several|list|once|separate\\w*|split|short\\w*|questions?|ask\\w*|turn|lot|too|all)\\b'
HUNT_ROUNDS = 2
HUNT_KEEP = 10
HUNT_IDLE = 4
HUNT_PAGE_NEW = 5
HUNT_FIT_WORDS = 4
HUNT_FIT_OPENS = 4
HUNT_COMMON = 0.6
HUNT_BY = 200.0
TITLE_CHARS = 200
MIX_LABELS = 3
TEXT_CHARS = 3000
OBS_LIMIT = 15000
HISTORY_LIMIT = 150000
GATE_ROUNDS = 3
AUTO_PAGES = 6
LONE_PROBE = 200
LONE_ROWS = 80
LONE_PAGES = 8
LONE_OPEN = 5
LONE_TOTAL = 30
CHEAPER_OPENS = 3
U1_OPENS, U1_SHOWN, U1_ROOM = 3, 6, 10
U2_OPENS = 2
TASK_SECONDS = 300.0
TIME_MARGIN = 20.0
CALL_FLOOR = 6.0
ASK_BY = 165.0
QUESTION_BY = 210.0
WIND_DOWN = 200.0
LAST_TURN = 255.0
LATE_STOP = 280.0
EMPTY_ROOM = 12.0
LATE_BY = 190.0
LATE_STEPS = 8


POINTER_SETTLE = True
SCARCE_MESSAGES = 2
LIST_SIZE = 12
LIST_MIXED = 8
LIST_STEPS = (1, 3)
LIST_STEPS_PAIR = (3, 8)
LIST_STEPS_MIXED = (3, 3)
CAP_ARG = '(?:^|_)(?:cap|max|maximum|ceiling|under|up_?to|at_?most)(?:_|$)'
CAP_NOT = 'result|row|page|count|size|num|item|step'
CAP_PRICED = 'price|cost|budget|spend|money|amount'
CAP_LOW = '(?:^|_)(?:min|minimum|low|lowest|least|from|start|offset|floor)(?:_|$)'
EARLY_TRAILS = 6
CAP_CHANCE = 0.05
WALK_SEARCHES = 12
LINK_OPENS = 4
OTHER_VALUE = '\\b(?:not|differ\\w*|other than|unlike|anything but|something else)\\b'
WALK_ROOM = 10
WALK_CALLS = 4
SHELF_ARG = 'section|department|categor|label|shelf|aisle|(?<!age)(?:^|_)group(?:_name|_label)?$'
LIST_MODE = 'field|filter|facet|brows|categor|list|structured'
AMOUNT = '\\d[\\d.,]*\\s*[a-z"\']{1,12}'
FLOOR = '\\b(?:at least|no (?:less|fewer) than|min(?:imum)?)\\s+(' + AMOUNT + ')\\s*$'
QUERY_WORDS = '(?:^|_)(?:q|query|search|text|phrase|keywords?|terms?|words?)(?:_|$)|query|phrase|keyword'
_llm = ProxyClient(timeout=50, max_retries=1, retry_delay=1)
_llm_short: dict[int, ProxyClient] = {}
_env = ProxyClient(timeout=95, max_retries=3, retry_delay=1)
SILENT_FIT = True

FIT_RULE = "a requirement that the product fits, works with or goes with a particular model the shopper already has, named by its code (such as 'fit my AB-6040'), is met by a listing whose own words name that code or a range covering it (a code written with x for digits, such as AB-60xx, covers every code it matches) and not as an exception, and it fails for a listing whose fits, goes-with or works-with statement names other model codes (letters with digits, such as 'goes with XY 532') but not that one; a listing with no such statement, or whose statement names only makes or vehicles (such as 'fits a Mitsubishi Canter'), meets it only as a fallback, when no listing shown that meets every other requirement of that item names the code, and then it counts as a fit; a make, brand or vehicle the product is meant for, such as 'for a Honda', is a property of the product, not such a requirement"
FIT_GUIDE = '- A requirement that a product fits, works with or goes with a particular model the shopper already has, named by its code (such as "fit my AB-6040"), is met by a listing whose own words name that code or a range covering it (a code written with x for digits, such as AB-60xx, covers every code it matches) and not as an exception, and it fails for a listing whose fits, goes-with or works-with statement names other model codes (letters with digits, such as "goes with XY 532") but not that one. Prefer listings that name the code. A listing with no such statement, or whose statement names only makes or vehicles (such as "fits a Mitsubishi Canter"), is the fallback: when, after searching, no listing that meets the other requirements of the item names the code, buy the best such listing (with a cheapest pick, the cheapest of them) rather than ending without a purchase; never end without a purchase only because listings are silent about the code. A make, brand or vehicle the product is meant for ("for a Honda") is a property of the product, not such a requirement.\n'
FIT_CHECK = "; a listing with no fits, goes-with or works-with statement naming a model code is no problem for a requirement to fit the shopper's own model when no listing shown that meets the other requirements of that item names the model's code"
if V14_FIT_WORDS:
    FIT_RULE = FIT_RULE.replace('fits, works with or goes with a particular model', 'fits, suits, works with, goes with or is compatible with a particular model', 1).replace('name that code or a range covering it', "name that code, another name the store gives that same model (a page saying 'Model number: X. Also sold as Y.' makes X and Y one model) or a range covering it", 1).replace('fits, goes-with or works-with statement names other model codes', 'fits, goes-with, works-with or compatible-with statement names other model codes', 1).replace('but not that one;', 'but neither that one nor another name of it;', 1)
    FIT_GUIDE = FIT_GUIDE.replace('fits, works with or goes with a particular model', 'fits, suits, works with, goes with or is compatible with a particular model', 1).replace('name that code or a range covering it', 'name that code, another name the store gives that same model (a page saying "Model number: X. Also sold as Y." makes X and Y one model) or a range covering it', 1).replace('fits, goes-with or works-with statement names other model codes', 'fits, goes-with, works-with or compatible-with statement names other model codes', 1).replace('but not that one.', 'but neither that one nor another name of it.', 1)
    FIT_CHECK = FIT_CHECK.replace('no fits, goes-with or works-with statement', 'no fits, goes-with, works-with or compatible-with statement', 1)
GUIDE = 'You are Cairn, a careful buyer working for one shopper in an online store. You can act only by calling the store\'s tools. The episode is graded 1 or 0: it earns 1 only when the finish is exactly right. A purchase must contain every requested item at the requested quantity, each meeting every requirement in force when you check out, inside the budget; or, when the store truly has nothing that meets everything, the episode must end with the no-purchase tool in the way the request asks.\n\nHOW THE STORE WORKS\n- Every tool call is one step and steps are limited; thinking costs nothing. Tool names, argument names and result shapes are particular to this store: read each tool\'s description and schema and use the exact argument names and allowed values.\n- Search tools can be narrow: a category filter, a keyword mode that may only read the first words of the query, a page size of a few rows, a token or offset for the next page. Compare the reported total with the rows you have seen and page on (with the exact token or offset the store gives) when the answer depends on seeing all of them. Keyword queries work best short and value-first (the wanted value plus the product noun); a store\'s search can read attribute values and shop names as well as titles and may want every word, so a few required values plus the noun can list nearly the whole fitting set, and a model or part code may find nothing (one try tells). A filtered search that returns no rows usually means the filter value or the filter parameter is wrong: retry with the label exactly as result rows show it, or with another filter parameter.\n- Search rows are summaries. Stores split a listing\'s record differently: one view can show its attributes (properties), another only its offer and description, and a side-by-side view may carry either. The ledger names the tool that shows attributes once Cairn knows it. Judge every requirement on a property from those attributes, so read them for each listing you may buy; one call that shows several listings saves steps when it shows what you need. Never open a listing again when nothing has changed since you read it. Each reply costs about 15 seconds of the 300 the episode has, so put every store call you already know you need into the same reply (the searches for several items, every listing you mean to open), not one call per reply.\n- Questions to the shopper are handled for you by Cairn\'s interviewer, so you never message the shopper yourself. Its answers arrive in the conversation and are added to the ledger.\n- The request can also ask for steps along the way: an approval, a message, something to check or read first. The ledger lists them. Cairn carries out the ones due just before the order or the ending itself when you call the checkout or the ending tool, so never wait for those and never end without a purchase because of them; do any others with the store\'s tools (product questions go through Cairn\'s interviewer).\n\nWHAT COUNTS AS A FIT\n- The kind of product is decided by the listing\'s category label: only the label that matches the requested item as a whole counts, never a neighbouring one.\n- A requirement on a property is met when the listing\'s attribute for that property states the value. Key spelling does not matter (spaces, underscores, camel case, prefixes), but a base or boost clock or frequency (keys such as base clock, base frequency, boost clock) does not state a processor speed or clock speed requirement, and neither does a GHz figure in the title or description of a listing whose attributes give only such a base or boost value; and one element of a comma or slash list is enough. Values match by their words: case, singular or plural and plain synonyms are fine, and a value that contains the required value\'s words counts ("deep teal" meets teal, "extra roomy fit" meets roomy). A value with different words does not count (an abbreviation or code is not the word it stands for, and "teal green" is not "sea green"). Units are converted before comparing numbers, limits include the edge value, and a range must lie wholly inside a limit.\n- An attribute whose key names the requirement\'s property (under that name or a plain synonym) decides: if it says something else, the listing fails whatever other keys or the title say. A value under a key that adds the item\'s own name to the property (a bag\'s "bag shape") counts even when the bare key ("shape") says something else. A key for a different property, even a related one (a handle colour is not the body\'s colour), decides nothing about the requirement. Cairn adds [evidence] lines after opened listings with the keys whose names match a requirement.\n- When the listing has no attribute for that property, the wanted value stated under another attribute (for example a list of styles or features that includes it) or in the title or description counts. A number of another kind does not (a weight is not a capacity), nor a bare figure whose text does not say what it measures.\n- When the category label itself states a requirement\'s value (a season or audience in the label), that requirement is met by the category. A listing under the requested label is that kind of product even when its title or description names something else, so judge it on the requirements, price and stock.\n- A requirement can point at another listing instead of giving a value ("the same X as the listing sold by <shop> with <property>", "within N of the X on the page of ..."). Resolve it first: find that listing (search its category, brand, shop or words), open its page in full with the single-item or side-by-side tool (a search row is not enough), and when that page refers you to a further listing for the property, find and open that one the same way; the last page gives the value; when the requirement asks for what goes with that listing\'s value (its partner, its counterpart) and the page names what its value pairs with, the requirement is that other value. The order counts only when every page of that chain was opened. When the wanted value is anything but that other listing\'s value, the rule excludes only listings sharing that exact value, and never end without a purchase because of it alone.\n- When a listing you are about to buy sends you to another page for more about it, look at that page before you buy.\n- When one requested item must fit another (an accessory for a device), choose the two together from the listings\' own words (a list of what it fits, a model or series code that both pages carry). When no accessory that meets its own requirements fits the device you picked, switch to another device that meets its requirements and that such an accessory fits; never end without a purchase while that switch is untried.\n- When several requested items must work with one another (one model or series code that each listing names), start with the item whose own requirements leave the fewest listings (usually the item carrying the longest list of requirements): find those listings, note the models they go with, and choose the device and the other items among listings that go with one of those models. Do not fix the device first and hope its partners exist.\n' + (FIT_GUIDE if SILENT_FIT else '') + '- Respect exclusions and closed lists. Wishes ("ideally", "would be nice") are tie-breakers only.\n- Never buy an item that the store shows as sold out; the total (price times quantity, summed over every line) may not exceed the budget; equal is fine.\n\nCHOOSING\n- When the request asks for the cheapest (lowest total, smallest price), the order must hold the lowest-priced listing among ALL listings that fit. Find the whole fitting set (page through it: result rows are often in no price order, and Cairn reads the next pages of a short result itself), check candidates in ascending price, and take the first that fully fits. When a search takes a maximum price, use it: list the category below the price of your current best pick, so only cheaper candidates are left to check.\n- When the request asks for the most or least of some measure, compare every fitting listing on that measure and take the extreme; a listing that does not state the measure cannot win.\n- Otherwise any listing that meets everything is right: do not waste steps hunting for something better.\n- Cart each item as soon as you have opened a listing that meets every requirement for it (with a cheapest, most or least pick: once you have compared the fitting set), then move on. Stores often sell out a carted line soon after it is added, and an early cart leaves steps to replace it.\n- A request for several different items needs one cart line per item, each at its requested quantity.\n\nCHANGES WHILE YOU WORK\n- The shopper or the store can change things: a new budget, a requirement added or dropped, a price change, a listing sold out. They appear inside tool results, often when you try to check out (a refusal); a note counts whichever tool\'s result shows it, and the ledger lists the requirements in force. The episode goes on after a refusal: apply every change, fix the cart and check out again.\n- Price and stock can change silently: Cairn re-reads the cart\'s lines and looks at the cart when you call the checkout, so do not spend a turn on either.\n\nFINISHING\n- Put exactly the chosen lines in the cart (remove anything else), then check out with a call on its own.\n- End without a purchase only after a real search finds no listing that meets everything. Running short of steps proves nothing of the kind: then check out the best cart you have. Follow the request\'s wording for that ending, and when a remark is needed, keep it short and name no listing.\n- Every reply must call at least one tool. Keep your text short: what you know, then the next move.'
if V14_NO_REDIRECT:
    GUIDE = GUIDE.replace('- When a listing you are about to buy sends you to another page for more about it, look at that page before you buy.\n', "- On a listing you are about to buy, a seller's note that sends you to another listing for one of its properties does not change that listing's own attributes: judge the listing you buy on its own attributes (a requirement that points at another listing is a different matter, handled above).\n", 1)
if V14_TITLE_GUIDE:
    GUIDE = GUIDE.replace('so judge it on the requirements, price and stock.\n', "so judge it on the requirements, price and stock. A word in a listing's title or description never makes it fail a requirement that its attributes meet.\n", 1).replace('check candidates in ascending price, and take the first that fully fits.', "check candidates in ascending price, and take the first that fully fits. Between fitting listings at the same price, take the one whose attributes state each required value under that property's own name over one that shows it only in its title, its description or under another key.", 1)
if V17_SAME_PRICE_OFF:
    GUIDE = GUIDE.replace(" Between fitting listings at the same price, take the one whose attributes state each required value under that property's own name over one that shows it only in its title, its description or under another key.", '', 1)
BRIEF = 'You prepare a shopping task for an agent. Read the shopper\'s request and the store\'s tools and return ONE JSON object (compact, no indentation, nothing else) with these keys:\n\n"items": a list with one entry per distinct product the shopper wants bought, each {"name": the kind of product in the request\'s words, "shelf": the store\'s category label for it when a tool lists labels (copy it exactly), or the category the request itself names for it ("a coat in rainwear" gives "rainwear"), else "", "quantity": units of that one listing (integer, 1 when not stated; a pair or a set that is one listing counts as 1), "musts": a list of firm requirements on that product, each "property: constraint" with the exact value, limit, exclusion or closed list. Name the property with the request\'s own word for it ("meant for a lakeside occasion" gives "occasion: lakeside", "a 12-inch blade" gives "blade length: 12 inch"); do not swap it for a neighbouring property. A must whose value is read from another listing is ONE must holding the whole description of that listing ("rim colour: unlike the rim colour of the kettle Ovarno sells with a glass lid"): words that describe that other listing (its shop, its kind, "with <property> <value> and <property> <value>" after it) stay inside that one must and are never musts of this product}. Never put price, budget, stock or quantity into musts. The story around the request (the person meant to use it, where it will stand, what went wrong before, the occasion behind it) is context, not a must, unless it states a property\'s value or limit outright; and never turn words that are part of what the product is called (a season or an audience named with the product) into musts: those belong to "name". A use or occasion the request makes a property of the product itself ("blazers for business wear", "a dress made for parties", "a bag, and it is for a wedding", "the occasion has to be party") IS a must on that property ("occasion: business"), unless the store\'s category label already names it; a particular person\'s event, a person or a setting the product is bought for ("to wear at his wedding", "for a colleague"), and how it should sit, feel or look in use, stay context. A product the request names in one phrase joined by "and" (one "I want ..." with one quantity, often the name of one store department) is ONE item; make separate items only when the request gives each product its own quantity or its own requirements.\n"budget": the most the shopper will pay in total as a number in the request\'s own unit, or null.\n"budget_unit": that unit in words (for example "cents"), or null.\n"budget_scope": "total" when the limit covers the whole order, "each" when it is per item, null when there is no limit.\n"in_stock_only": true unless the request clearly accepts items that are not available.\n"pick": "cheapest" when the request asks for the lowest price or smallest total, "most" or "least" when it asks for the extreme of some measure, else "any". Remarks that money is tight are not a pick rule.\n"pick_measure": what is maximised or minimised for "most"/"least", else "".\n"messages": how many messages the shopper allows the agent to send (integer), or null when not stated.\n"steps": how many steps, moves or tool calls the request allows (integer), or null.\n"lookups": a list of the musts (copied exactly) whose value must first be read from another listing the request points at, else [].\n"rules": a list of every instruction the request gives about how to work or how to end, each in at most 12 words.\n"wishes": a list of things the shopper would merely like.\n"ask_first": a list of things the request explicitly says to check with the shopper before choosing (empty when none).\n"process": a list of the steps the request requires the agent to take besides finding and buying the right items (getting the shopper\'s approval, telling or showing the shopper something, checking something with them, reading something first, using a particular tool), each {"step": what must be done, in at most 15 words, "when": "choose" (before the products are chosen), "order" (right before checking out) or "end" (just before ending without a purchase), "messages": how many messages to the shopper it takes (0 when none)}; [] when the request asks for no such step. Requirements on the items, the budget, stock, the limits on messages and steps, and how to end when nothing fits are not steps.\n"quiet_decline": true when the request says not to suggest or name alternatives when nothing fits, false when it asks for them, null when it says nothing.\n"fits": a list of {"item": item number, "with": item number} for each requested item that the request says must work with, fit or suit ANOTHER requested item (the one the agent picks); [] when none.\n"roles": an object naming the exact tool for each job, or null when no tool does it: "search", "open" (shows one listing\'s attributes or properties; when two single-listing tools exist, the one whose description promises attributes, properties or specifications), "offer" (shows one listing\'s current offer, such as its price and stock, when that is a different tool from "open"), "compare" (several listings in full), "ask" (sends a message to the shopper), "cart" (changes the cart), "cart_view" (shows the cart), "buy" (checks out), "refuse" (ends without a purchase).\n"search_words": {"tool": the tool that searches listings by free words (when one tool lists a category and another takes words, the one that takes words), "field": its parameter that takes the words, "args": the fixed arguments that make it search by words (for a tool with a mode argument, that mode), else {}}.\n"buy_args": the fixed arguments that make the "buy" tool check out (for a tool with a mode argument, that mode), else {}.\n"refuse_args": the fixed arguments that make the "refuse" tool end without a purchase, else {}.\n'
if V14_OWN_MODEL:
    BRIEF = BRIEF.replace('ANOTHER requested item (the one the agent picks); [] when none.', 'ANOTHER requested item (the one the agent picks); [] when none. Never a pair for a requirement to fit, suit, go with, work with or be compatible with something the shopper already has (their own vehicle, phone or device, often named by a model code): that is a must on each item it covers.', 1).replace('Never put price, budget, stock or quantity into musts.', 'A requirement that the product fits, suits, goes with, works with or is compatible with a model the shopper already has (often named by a model code) is a must "fits: <the model\'s code or name>" on each item it covers. Never put price, budget, stock or quantity into musts.', 1)
if V14_READ_WORDS:
    BRIEF = BRIEF.replace('("rim colour: unlike the rim colour of the kettle Ovarno sells with a glass lid")', '("rim colour: unlike the rim colour of the kettle Ovarno sells with a glass lid"), keeping the request\'s own relation words exactly as written (match, go with, same as, unlike ...)', 1).replace('into musts: those belong to "name".', 'into musts: those belong to "name". A word in front of the product noun that describes the product itself with a value of one of its properties (a style such as vintage, a colour, a material, an era) is also a must on that property, unless the store\'s category label for the item already contains it; a word naming what the product is used with or for (the wine of a wine glass) is not.', 1).replace('"lookups": a list of the musts (copied exactly) whose value must first be read from another listing the request points at, else [].', '"lookups": a list of the musts (copied exactly) whose value must first be read from another listing the request points at, else []. Give a property a value from another listing only when the request ties that very property to that listing; a property the request only says matters (to the shopper or to someone else) has no value yet and is neither a must nor a lookup.', 1)
PLAN = 'You choose the questions a shopping agent sends to a shopper. Shoppers hold a few firm preferences they did not write down, each about one property of one requested product. A question reveals a preference only when it names that exact property; a property the shopper has no view on gets "don\'t mind", and one the shopper does not think about at all gets a puzzled reply, so every property named spends part of a message.\n\nYou get the request, the items with what the request already settles for each, and a numbered list of attribute keys seen on opened listings of each item\'s category, with how many of those listings carry the key and example values. An unwritten preference may be on a property that no listed key names.\n\nChoose the properties in this order:\n0. What the request itself asks you to check with the shopper (listed under ASK FIRST when there is any), each named by the property it is about.\n1. Hinted properties. The request\'s story often points at an unwritten preference without giving its value: a sentence about something the shopper cannot judge or leaves to you, someone whose taste decides, the product\'s looks or the setting it belongs in, the person meant to use or wear it, or what is inside it. For each such sentence, name the one property it points at and the item it is about, in the order the story gives them.\nName a hinted property by a listed key of that item when one fits the hint (a hint about who will wear it: the key for gender or audience; about its looks: the listed key for colour, pattern or finish that most of its listings carry); a property no listing of the item carries comes after the item\'s three most carried keys.\n2. Then the listed keys, ranked: favour the properties a buyer of that kind of product chooses between first (often its type or style, its form or fit, its size, capacity or dimensions, its material, colour or pattern, whichever that kind of product is bought by) and keys carried by most of the item\'s listings; once five or more listings were read, avoid keys seen on only one or two of them.\nSkip a property the request already settles for that item (a requirement names that property; a key whose values only repeat a required value, such as a pattern key showing the required decoration, is NOT settled), a second name for a property already chosen, a key whose values each list several purchase options at once, identifiers, model names, warranty and other logistics. Pack sizes, counts and quantities per pack are properties like any other, and a key marked [not the stated ...] is another property than that requirement, whatever words its name shares with it. Rank every item on its own: its hinted properties first, then its listed keys.\n"label" is the property\'s plain name: for a listed key, all of the key\'s words in plain spelling ("lid colour" for lidColour, "rim finish" for rim_finish; never shortened to "colour" or "finish"); only the property\'s name, no example values, no brackets, no second property.\nChoose up to COUNT for each item, best first. Return ONE JSON object and nothing else: {"ask": [{"item": item number, "label": "...", "hint": "at most 8 of the story\'s words it comes from, or an empty string"}]}, each item\'s picks in rank order'
HEAR = 'A shopping agent asked a shopper some questions. Read each answer and return ONE JSON object and nothing else:\n{"needs": [{"item": item number, "need": "property: constraint", "points": true when the value is to be read from another listing, else false}], "drop": [{"item": item number, "property": "a requirement the shopper now gives up"}], "free": [{"item": item number, "property": "..."}], "crowded": [numbers of the questions whose answer complains that the message asked about too many things or wants them asked one at a time; not answers that only say they did not follow it or want it in simpler words], "budget": new total limit as a number or null}\n- "needs": every firm preference an answer states, with the exact value or limit and its unit ("at least 30 cm", "oval", "not wicker"). Name the need by the property the answer itself names, which may differ from the one asked about; several answers about one property make one need. Copy the value word for word as the answer says it, keeping its nouns and units ("at least 3 shelves", not "at least 3"); the value is only what a listing could state, from the wanted value or its limit word to its end, without the framing the answer puts around it ("oval" for "matching oval", "settled, with oval" or "oval and nothing else", "at least 30 cm" for "equal to at least 30 cm").\n- An answer can give the value by pointing at another listing (a value like, unlike or near the one on some shop\'s product, that product picked out by a few of its properties): that is ONE need on the property the answer names, with "points": true. Its value is the answer\'s own words copied exactly, from the comparison words to the end of that description, including what it says about a listing that page may name; never shorten or reword it. The properties describing the other product are not needs of this item.\n- "free": the property of each question the shopper said they do not mind about.\n- Folksy or roundabout wording that names a value still states that value. Wording that refuses to bargain over a value (it will not be traded, given up or changed) states that value as wanted; write \"not X\" only when the answer rejects X itself.'
NOTE = 'While a shopping agent works, the store showed this note (it may come from the shopper or the store). Return ONE JSON object and nothing else:\n{"kind": "change" when the note changes the task (budget, requirements, a price, availability, a refusal of the order), "error" when it only reports that a call was malformed or not accepted, "other" for anything else, "budget": the new total limit as a number in the request\'s unit, or null, "add": [{"item": item number, "need": "property: constraint"}], "drop": [{"item": item number, "need": "the requirement no longer wanted"}], "gone": [listing ids said to be unavailable], "sold_out": true when it says a chosen listing is gone, sold out or no longer available (even without naming it), "price_moved": true when it says a price changed, "summary": "one short sentence"}\nA replaced requirement is a drop of the old one plus an add of the new one. Report every change in the note.'
CHECK = 'You are the last check before a shopping agent checks out. Decide from the records shown whether this cart is exactly right.\nReading rules: a base or boost clock or frequency (keys such as base clock, base frequency, boost clock) does not state a processor speed or clock speed requirement, and neither does a GHz figure in the title or description of a listing whose attributes give only such a base or boost value; a requirement is met when the listing\'s attribute for that property states the value (any key spelling, one element of a list is enough, case, singular/plural and plain synonyms count, a value containing the required value\'s words counts, such as "deep teal" for teal, units converted, limits include the edge, a range must lie wholly inside); an attribute whose key names the same property as the requirement decides, and if it says something else the listing fails, though a value under a key that adds the item\'s own name to the property (a bag\'s "bag shape") counts even when the bare key ("shape") says something else; a key for a different property, even a related one (a handle colour is not the body\'s colour), decides nothing; when the listing has no attribute for that property, the wanted value stated under another attribute or in the title counts, and stated only in the description it counts only when no listing shown states that value in an attribute (a number of another kind does not: a weight is not a capacity; nor does a bare figure whose text does not say what it measures); a requirement the category label itself states is met by that category; the category label must match the requested item as a whole, and a listing under the requested label is that kind of product even when its title or description names something else, so judge it only on the requirements, price and stock; a rule of being unlike another listing\'s value counts as met unless the records show that same value. Each requested item must appear as a separate cart line at the requested quantity, nothing else may be in the cart, no line the store marks sold out, and the sum of price times quantity over all lines must stay within the budget. The newest record of a listing wins.\nWhen the pick rule is cheapest, most or least, also look at the other listings shown: if one of them clearly fits every requirement and beats the cart\'s choice on that rule, the cart is wrong.\nReturn ONE JSON object and nothing else: {"ok": true or false, "problems": ["short, concrete problem", ...], "better": [listing ids that should replace a cart line, best first]}. Use ok=false only for a problem the records clearly show or a requirement no record addresses.'
READING = 'a base or boost clock or frequency (keys such as base clock, base frequency, boost clock) does not state a processor speed or clock speed requirement, and neither does a GHz figure in the title or description of a listing whose attributes give only such a base or boost value; the listing\'s attribute for a property decides when its key names that same property (any key spelling, one element of a list is enough, synonyms and unit conversions count, a value containing the required value\'s words counts, such as "deep teal" for teal, limits include the edge); a value under a key that adds the item\'s own name to the property (a bag\'s "bag shape") counts even when the bare key ("shape") says something else; a key for a different property, even a related one (a handle colour is not the body\'s colour), decides nothing; when no attribute names that property, the wanted value stated under another attribute or in the title or description counts (a bare figure that does not say what it measures counts for nothing); a requirement the category label itself states is met by that category; the category label must match the item; a rule of being unlike another listing\'s value counts as met unless the records show that same value; ' + (FIT_RULE + '; ' if SILENT_FIT else '') + 'out-of-stock listings and listings that break the budget do not fit.'
CHECK_END_V13 = 'Use ok=false only for a problem the records clearly show or a requirement no record addresses.'
CHECK_END_V14 = 'Use ok=false only for a problem the records clearly show; a requirement that no record addresses is not a problem by itself: list it under "unverified".'
JUDGE_STEPS_NOTE = 'Steps the request asks for along the way (an approval, a message or question to the shopper, telling a total) are handled separately and are never a problem of the cart or a reason that a listing does not fit.'
if V14_UNKNOWN_OK:
    CHECK = CHECK.replace('best first]}. ' + CHECK_END_V13, 'best first], "unverified": ["a requirement that no record addresses", ...]}. ' + CHECK_END_V14, 1)
if V14_JUDGE_STEPS:
    CHECK = CHECK.replace('\nReturn ONE JSON object', '\n' + JUDGE_STEPS_NOTE + '\nReturn ONE JSON object', 1)
_CHECK_END = 'list it under "unverified".' if V14_UNKNOWN_OK else 'or a requirement no record addresses.'
CHECK_FIT = CHECK.replace('unless the records show that same value. Each requested item must appear', 'unless the records show that same value; ' + FIT_RULE + '. Each requested item must appear', 1).replace(_CHECK_END, _CHECK_END[:-1] + FIT_CHECK + '.', 1) if SILENT_FIT else CHECK
AUDIT = 'A shopping agent wants to end without buying because it thinks nothing fits. Check the listing records shown against the requirements, with these reading rules: ' + READING + '\nRecords marked ROW were seen only as a search result row: their page (the attributes) has not been read, so they can be neither passed nor failed on a property the row does not show.\nReturn ONE JSON object and nothing else: {"fits": {"item number": [listing ids that appear to meet every requirement, cheapest first, at most 4]}, "open": [ids of ROW listings of a requested kind, inside the budget, whose page could show that they fit, most promising first, at most 6], "reason": "one sentence"}'
if V14_JUDGE_STEPS:
    AUDIT = AUDIT.replace('\nRecords marked ROW', '\n' + JUDGE_STEPS_NOTE + '\nRecords marked ROW', 1)
UNMIX = 'A shopper\'s request was read into firm requirements on a product. Some requirements take their value from another listing the request points at, and the words that pick out that other listing (its kind, its shop, the properties named after it with "with ...") are sometimes read by mistake as requirements on the product being bought. Using the request\'s wording, say which of the OTHER REQUIREMENTS below only describe that other listing. Return ONE JSON object and nothing else: {"describe_other": [those requirements copied exactly; empty when every one is a real requirement on the product]}'
TRAIL = 'A shopping agent is about to check out. Some requirements take their value from another listing instead of stating it, and a listing\'s page can send the reader on to a further listing for that property. The order counts only when the agent has opened in full every listing along each such chain. Follow each requirement\'s chain from the requirement\'s own description, link by link, through the pages\' own words, using the records below (OPENED: the agent has opened that page; ROW: its page not read, seen only as a search result row or by its attributes).\nReturn ONE JSON object and nothing else: {"chains": [{"need": the requirement copied exactly, "links": [{"id": the listing id when a record below is that link, else "", "about": how the requirement or the previous page describes that listing, "shop": "the shop or brand name exactly as that description gives it, else \"\"", "kind": "the kind of product that description gives", "values": {"property": "value", one entry for each property value that description gives for that listing}, "find": "for a link not found: search words (its shop and the values the description gives)"}], "done": true when the last link is an OPENED page that states the property\'s value itself (also when the requirement asks for a value other than or unlike that one: the page\'s value is what it is measured against), else false, "value": the property\'s value as stated on that last page; when the requirement asks for what goes with that value and the page names what its value pairs with, that other value; or ""}]}\nA record is a link only when it matches the whole description of that link: the shop or brand, the kind of product AND every property value the description gives (for example "a 10 pieces multipack" rules out the same shop\'s listing with 10 capsules and no multipack); when no record matches all of it, that link is not found yet, even if the same shop sells other listings of that kind. Give "find" for such a link: the shop\'s name and the description\'s values, as a few search words.\nList each chain\'s links in order and stop at the first link whose page is not OPENED or not found, since its words are still unknown.'
GATE = 'A shopping agent is about to STAGE. The shopper\'s request asks for the steps below along the way. Decide from the numbered RECORD of what the agent has done whether each step due before this STAGE is done for the cart as it is now. A step counts as done only when a RECORD line shows it being done and, for a step about the cart or the order, that line comes after the cart last changed and its reply grants it; questions on a product\'s properties do not do a step.\nWhen a step is still missing, give the one store call that does it next: a tool from TOOLS with its arguments. A message to the shopper goes through the messaging tool: one short sentence or question about that step alone, in plain words, naming no product properties or values the step does not need. Give no call when every due step is done or when the messages or steps left cannot do the missing one.\nReturn ONE JSON object and nothing else: {"steps": [{"step": the step, "done": true or false, "lines": [the RECORD line numbers that show it done]}], "call": {"tool": "...", "args": {...}} or null, "hold": what a reply asks to change before going on, or "", "needs": [{"item": item number, "need": "property: constraint"} for each firm requirement such a reply states]}'


TELL_WORDS = '\\b(?:tell|tells|told|telling|inform|informs|informed|notify|notifies|notified|show|shows|shown|share|shares|shared|state|states|stated|say|says|said|report|reports|reported|give|gives|given|quote|quotes|quoted|mention|mentions|mentioned|confirm|confirms|confirmed|announce|announces|announced|send|sends|sent|message|messages|provide|provides|provided|update|updates|updated|explain|explains|explained|knows?|spell out|read out|let\\b.{0,20}\\bknow)\\b'
TOTAL_WORDS = ("(?<!\\bin\\s)\\b(?:sub|grand\\s+)?totals?\\b(?=\\s*(?:$|[.,;:!?)]|(?:price|cost|amount|sum|value|due|bill|charge|spend|paid|pay|to|before|and|with|for|when|at|once|after|so|then|that|is|comes)\\b))"
               "|\\bfinal\\s+(?:price|amount|cost|total|bill|figure)\\b|\\b(?:order|cart|basket|purchase)(?:'s)?\\s+(?:price|cost|amount|sum|value|total)\\b"
               "|\\b(?:price|cost|amount|sum|value|total)\\s+of\\s+(?:the\\s+|your\\s+|my\\s+|this\\s+|their\\s+)?(?:order|cart|basket|purchase)\\b"
               "|\\bwhat\\s+(?:the\\s+|your\\s+|my\\s+|this\\s+)?(?:whole\\s+|full\\s+|entire\\s+)?(?:order|cart|basket|bill|purchase|everything|it\\s+all)\\s+(?:comes\\s+to|adds\\s+up|will\\s+come\\s+to|will\\s+cost|costs?)\\b"
               "|\\bhow\\s+much\\s+(?:the\\s+|your\\s+|my\\s+|this\\s+)?(?:whole\\s+|full\\s+|entire\\s+)?(?:order|cart|basket|bill|purchase|everything|it\\s+all)\\s+(?:costs?|comes?\\s+to|adds?\\s+up|will\\s+cost|is)\\b"
               "|\\bhow\\s+much\\s+(?:they|you|the\\s+shopper|i)\\s+(?:will\\s+|would\\s+|are\\s+going\\s+to\\s+)?(?:pay|owe|spend)\\b")
TOTAL_NOT = '\\b(?:each|every|per|to\\s+run|running\\s+costs?)\\b|\\b(?:within|under|below|over|exceeds?|stays?\\s+(?:within|under))\\b.{0,30}\\b(?:budget|limit|cap)\\b'
TOTAL_KEY = '^(?:(?:sub|grand|cart|order|basket)_?)?total(?:_(?:price|cost|amount|value))?$|^amount_due$'
COMPARE_SAYS = '\\b(?:up to|at most|no more than|maximum(?: of)?|max\\.?|as many as|limited to)\\s+(\\d{1,2})\\s+(?:listings?|items?|products?|offers?|ids?|entries|rows|options|choices|things)\\b'


def _tells_total(step: str) -> bool:
    return bool(re.search(TELL_WORDS, step, re.I) and re.search(TOTAL_WORDS, step, re.I) and not re.search(TOTAL_NOT, step, re.I))
MONEY_TELL = '\\b(?:totals?|subtotal|prices?|priced|costs?|amount|sum|bill|charged|pay|paid|payment|spend|budget|approv\\w*|ok|okay|go-ahead|permission|consent|sign[- ]?off|confirm\\w*|agree\\w*|cart|basket|purchase)\\b'

def _pure_tell(step: str) -> bool:
    return bool(re.search(TELL_WORDS, step, re.I) and (not _tells_total(step)) and (not re.search(MONEY_TELL, step, re.I)))
SWAP = "A listing in a shopping agent's cart has just sold out. Find replacements for that cart line among the other listing records shown, with these reading rules: " + READING + '\nReturn ONE JSON object and nothing else: {"fits": [{"id": listing id, "price": its price as a number as the record shows it} for every listing that appears to meet every requirement of the sold-out line\'s item, at most 6], "reason": "one sentence"}'
SHAPE = 'A store tool returned the result below. Name its parts by the exact keys the result and the tool\'s parameters use. Return ONE JSON object and nothing else: {"rows": the key of the list of listings, "count": the key holding how many listings matched in all (not how many are shown), or null, "next": the key holding the value that asks for the following page, or null, "next_arg": the tool parameter that takes that value, or null, "price": the key, inside a row, of the listing\'s price, or null, "stock": the key, inside a row, that says whether the listing can be bought now, or null}'
GUARD_KEYS = 3
GUARD_SHARE = 0.0
GUARD_GAP = 0.34
KM_HEAD_KEYS = False
ID_HEAD = '^(?:options?|variants?|models?|sku|ids?|codes?|asin|upc|ean|barcodes?|videos?|urls?|links?|images?|photos?)$'
ID_TAIL = '^(?:numbers?|no|names?|counts?|gallery|galleries|lists?)$'
LOW_KEY = '\\b(?:condition|warrant\\w*)\\b'


def _id_words(words: list[str]) -> bool:


    if not words:
        return False
    if re.match(ID_HEAD, words[-1]):
        return True
    return len(words) >= 2 and bool(re.match(ID_TAIL, words[-1])) and any((re.match(ID_HEAD, w) for w in words[:-1]))


def _id_key(key: str) -> bool:

    if not KM_HEAD_KEYS:
        return bool(re.search(NOT_PROPERTY, key))
    return _id_words(re.sub('[^a-z0-9 ]+', ' ', _words(key)).split())


def _km_id_key(key: str) -> bool:
    if not KM_HEAD_KEYS:
        return bool(re.search(KM_NOT_PROPERTY, key))
    return _id_words(re.sub('[^a-z0-9 ]+', ' ', _km_words(key)).split())


def _low_key(key: str) -> bool:


    return KM_HEAD_KEYS and bool(re.search(LOW_KEY, _words(key)))
NOT_PROPERTY = '\\b(?:options?|variants?|models?|sku|ids?|codes?|asin|upc|ean|barcodes?|warrant\\w*|video|url|links?|images?|photos?|condition)\\b'
CATCH_ALL = '^(?!.*\\b(?:types?|styles?|kinds?|shapes?)\\b).*\\b(?:features?|functions?|highlights?|specs?|specifications?|descriptions?|includ\\w*|accessor\\w*|extras?|misc\\w*)\\b'
WIDEN_EACH = 6
FIT_CODE = '[A-Z][A-Za-z]{0,5}[ -]?(?:\\d{3,6}|\\d{1,5}[xX]{1,3})'
PART_CODE = '[A-Z]{1,5}\\d{0,3}-?\\d{3,7}'
VALUE_ROOM = 12
VALUE_KEEP = 8
HUNT_FORMS = 2


HUNT_WIDER = True
GLUE_MAX = 3
LOOK_ALIKES = 2
LINK_SEARCHES = 3
LINK_ROWS = 3
LINK_FAMILIES = 12

def _no_decimals(text: str) -> str:
    out: list[str] = []
    skip = False
    for word in str(text or '').split():
        if re.fullmatch('[-+]?\\d+[.,]\\d+', word):
            skip = True
            continue
        if skip and re.fullmatch('[A-Za-z]{1,6}\\.?', word):
            skip = False
            continue
        skip = False
        out.append(word)
    return ' '.join(out)


def _codes(text: Any) -> list[str]:
    found = re.findall('\\b' + FIT_CODE + '\\b', str(text or ''))
    return [re.sub('[\\s-]+', ' ', c).strip().lower() for c in found if not re.fullmatch('[A-Z][a-z]+ (?:19|20)\\d\\d', c)]

def _code_hit(pattern: str, code: str) -> bool:
    wide, plain = (re.sub('[\\s-]+', '', pattern), re.sub('[\\s-]+', '', code))
    stem = wide.rstrip('x')
    if stem != wide and stem[-1:].isdigit():
        return plain.startswith(stem) and len(plain) == len(wide)
    return wide == plain

def _fit_marks(text: Any) -> dict[str, Any]:
    text = str(text or '')
    own = re.search('[\\[(]\\s*(?:part\\s+)?(' + PART_CODE + ')\\s*[\\])]', text, re.I)
    codes: list[str] = []
    for hit in re.finditer('\\bmodel\\s*(?:no\\.?|number|#)?\\s*[:.]?\\s*(?!(?:no|number)\\b)(' + FIT_CODE + ')\\b', text, re.I):
        codes += _codes(hit.group(1))
    for hit in re.finditer('\\b(?:also sold as|also known as|sold also as)\\s+([^.;]+)', text, re.I):
        codes += _codes(hit.group(1))
    works: list[str] = []
    bars: list[str] = []
    for hit in re.finditer('\\b(?<!not )(?<!never )(?:' + V21_FIT_WORKS + ')\\s*:?\\s+([^.;]+)', text, re.I):
        if not re.search('\\bpart\\s+' + PART_CODE + '\\s+also\\s+$', text[max(0, hit.start() - 40):hit.start()], re.I):
            cut = re.split('(?i)\\b(?:except|excluding|but not)\\b', hit.group(1), maxsplit=1)
            works += _codes(cut[0])
            bars += _codes(cut[1]) if len(cut) > 1 else []
    also = [(hit.group(1).upper(), _codes(hit.group(2))) for hit in re.finditer('\\bpart\\s+(' + PART_CODE + ')\\s+also fits\\s*:?\\s*([^.;]+)', text, re.I)]
    more = re.search('\\b(?:more|details|see|read)\\s+(?:on|at|under|about)?\\s*(?:the\\s+)?part\\s+(' + PART_CODE + ')', text, re.I)
    fam, named = _series_marks(text)
    return {'own': own.group(1).upper() if own else '', 'codes': codes, 'works': works, 'bars': bars, 'also': also, 'more': more.group(1).upper() if more else '', 'fam': fam, 'named': named}

def _series_marks(text: str) -> tuple[list[str], list[str]]:
    fam = {hit.upper() for hit in re.findall('\\b([A-Za-z]{1,5}\\d{1,3})-\\d{2,7}\\b', text)}
    rest = re.sub('\\b[A-Za-z]{1,5}\\d{1,3}-\\d{2,7}\\b', ' ', text)
    rest = re.sub('(?i)\\b(?:except|excluding|but not|not for|not compatible with|does not (?:fit|take))\\b[^.;]*', ' ', rest)
    return sorted(fam), sorted({hit.upper() for hit in re.findall('\\b[A-Za-z]{1,5}\\d{1,3}\\b', rest)})
PAIR_MARKS = (': ', ' = ', '=', ' -> ', ' - ')
FIELD_MARKS = (' | ', '\n', ' || ', ' ; ', '; ', '\t', ' // ', ' · ', ' • ', '|', ';', ', ')
FIELD_NAME = "[A-Za-z][A-Za-z0-9_ ./&'()-]{0,38}"
LIST_BULLET = '^\\s*(?:[-*•·]|\\d{1,3}[.)])\\s+'
RECORD_FIELDS = 3
NOTE_FIELDS = 5
FIELD_SHARE = 0.15
PAIR_SHARE = 0.7
BLOCK_NAME = 60
BLOCK_VALUE = 40
TAG_TEXT = 20000
PAIR_KEY = 'name|key|label|attr|prop|field|spec|title|^k$'
ID_FIELD = '(?:^|[_ -])(?:id|idx|sku|pid|ref|asin|ident\\w*)(?:$|[_ -])|^id(?-i:[A-Z0-9])|(?-i:Ident)|(?<![a-z])(?!(?:paid|valid|grid|solid|rigid|fluid|liquid|hybrid|rapid|void|acid|humid|android|said|laid)$)[a-z]*id$'
FAIL_KEY = 'error|fail|(?<!de)fault|trouble(?!shoot)|denied|refus|invalid'

def _failed(observation: Any) -> bool:
    if not isinstance(observation, dict) or not 0 < len(observation) <= 3:
        return False
    if any((value and re.search(FAIL_KEY, str(key), re.I) for key, value in observation.items())):
        return True
    only = next(iter(observation.values()))
    return len(observation) == 1 and isinstance(only, str) and 0 < len(only) <= 40 and ' ' not in only

def _plain(text: str) -> Any:
    bare = text.strip()
    low = bare.lower()
    if low in ('true', 'false'):
        return low == 'true'
    if low in ('none', 'null', ''):
        return None
    money = re.fullmatch('[$€£]?\\s?((?:\\d{1,3}(?:,\\d{3})+|\\d+)(?:\\.\\d+)?)', bare)
    if money and not re.match('0\\d', money.group(1)):
        number = float(money.group(1).replace(',', ''))
        return int(number) if number.is_integer() and '.' not in money.group(1) else number
    return bare

def _block_value(text: str) -> Any:
    found = _plain(text)
    return text.strip() if isinstance(found, bool) or (found is None and text.strip()) else found

def _pair(text: str, mark: str) -> tuple[str, str] | None:
    head, found, rest = text.partition(mark)
    if not found and text.endswith(mark.strip()):
        head, found, rest = (text[:-len(mark.strip())], mark, '')
    name = re.sub(LIST_BULLET, '', head).strip()
    if not found or not re.fullmatch(FIELD_NAME, name) or len(name.split()) > 5:
        return None
    return (name, rest.strip())

def _split_fields(text: str, between: str, mark: str) -> tuple[list[tuple[str, str]], int]:
    parts = [p for p in text.split(between) if p.strip()]
    fields: list[tuple[str, str]] = []
    named = 0
    heading = -1
    if parts and not _pair(parts[0].strip(), mark):
        return ([], 0)
    for part in parts:
        bare = part.strip()
        if between == '\n' and heading >= 0 and (re.match(LIST_BULLET, part) or part[:1] in ' \t'):
            name, value = fields[heading]
            fields[heading] = (name, (value + '\n' if value else '') + bare)
            continue
        heading = -1
        if between == '\n' and bare.endswith(':') and re.fullmatch(FIELD_NAME, bare[:-1].strip()):
            fields.append((bare[:-1].strip(), ''))
            heading = len(fields) - 1
            named += 1
            continue
        pair = _pair(bare, mark)
        if pair:
            fields.append(pair)
            named += 1
        elif fields:
            name, value = fields[-1]
            fields[-1] = (name, value + between + bare)
    return (fields, named) if len(parts) else ([], 0)

def _attr_block(text: str) -> dict[str, Any] | None:
    bare = text.strip()
    if len(bare) < 5:
        return None
    if bare[0] in '{[' and bare[-1] in '}]':
        try:
            parsed = json.loads(bare)
            return parsed if isinstance(parsed, dict) else None
        except (ValueError, RecursionError):
            found = dict(re.findall('[\'"]?([A-Za-z][\\w ./-]{0,38})[\'"]?\\s*[:=]\\s*[\'"]?([^,\'"}\\]]*)', bare))
            return {k.strip(): _plain(v) for k, v in found.items()} if len(found) >= 2 else None
    if '=' in bare:
        out: dict[str, Any] = {}
        last = ''
        parts = [p for p in re.split(';\\s+|;$|\\s\\|\\s|\\n', bare) if p.strip()]
        for part in parts:
            name, found, value = part.partition('=')
            if found and 0 < len(name.strip()) <= BLOCK_NAME and name.strip() not in out:
                last = name.strip()
                out[last] = _block_value(value)
            elif last:
                out[last] = f'{out[last]}; {part.strip()}'
            else:
                return None
        return out if len(out) >= 2 or (out and ':' not in last and len(last) <= 30 and len(bare) <= 90) else None
    lines = [line for line in bare.splitlines() if line.strip()]
    if len(lines) >= 2 and all((re.match(LIST_BULLET, line) for line in lines)):
        pairs = [_pair(line.strip(), ': ') for line in lines]
        if all(pairs):
            return {name: _plain(value) for name, value in pairs}
    for between in (', ', '; '):
        if between in bare and ': ' in bare:
            pairs = [_pair(part.strip(), ': ') for part in bare.split(between)]
            if len(pairs) >= 2 and all(pairs) and all(('.' not in name and len(value) <= BLOCK_VALUE for name, value in pairs)):
                return {name: _plain(value) for name, value in pairs}
    return None

def _record_text(text: str) -> dict[str, Any] | None:
    best: tuple[int, list[tuple[str, str]]] | None = None
    for between in FIELD_MARKS:
        if between not in text:
            continue
        pieces = len([p for p in text.split(between) if p.strip()])
        for mark in PAIR_MARKS:
            fields, named = _split_fields(text, between, mark)
            if named < RECORD_FIELDS or named < (PAIR_SHARE if between == ', ' else FIELD_SHARE) * pieces:
                continue
            if len({name for name, _ in fields}) * 2 <= len(fields):
                continue
            if best is None or named > best[0]:
                best = (named, fields)
        if best:
            break
    if best is None:
        return None
    record: dict[str, Any] = {}
    for name, value in best[1]:
        if name in record:
            continue
        inner = _attr_block(value)
        record[name] = inner if inner else value.strip() if re.search(ID_FIELD, name, re.I) else _plain(value)
    return record

def _table_text(text: str) -> list[dict[str, Any]] | None:
    lines = [line.strip().strip('|').strip() for line in text.splitlines() if line.strip() and not re.fullmatch('[\\s|:+=-]+', line)]
    if len(lines) < 2:
        return None
    for between in ('|', '\t', ';', ','):
        cells = [[c.strip() for c in line.split(between)] for line in lines]
        size = len(cells[0])
        if size < 3 or any((len(row) != size for row in cells)) or not all((re.fullmatch(FIELD_NAME, c) for c in cells[0])):
            continue
        if any((re.fullmatch('[\\d.,$]+', c) for c in cells[0])):
            continue
        return [{name: _plain(c) for name, c in zip(cells[0], row)} for row in cells[1:]]
    return None

def _records_text(text: str) -> Any:
    bare = text.strip()
    if len(bare) < 12:
        return None
    if bare[0] in '{[':
        try:
            return _restore(json.loads(bare))
        except (ValueError, RecursionError):
            pass
    for parts in (re.split('\\n\\s*\\n', bare), bare.splitlines()):
        if len(parts) >= 2:
            rows = [_record_text(p) for p in parts]
            good = [r for r in rows if r]
            if len(good) >= 2 and len(good) * 5 >= len(parts) * 4 and len({next(iter(r)) for r in good}) == 1:
                return good
    found = _table_text(bare) if '\n' in bare and _record_text(bare) is None else _record_text(bare)
    if found is None and len(bare) <= TAG_TEXT and re.search('<[a-zA-Z/][^<>]{0,40}>', bare):
        plain = re.sub('</?(?:b|i|em|strong|span|a|u|small)\\b[^<>]{0,40}>', '', bare, flags=re.I)
        plain = re.sub('</t[dh]>\\s*<t[dh][^<>]{0,40}>', ': ', plain, flags=re.I)
        plain = re.sub('\\s*(?:<[^<>]{1,40}>\\s*)+', '\n', plain).strip()
        if plain != bare and len(plain) >= 12:
            return _records_text(plain)
    if found is None and '\n' in bare:
        lines = [re.sub('(?:[ ]{2,}|\t)', ': ', line.strip(), count=1) for line in bare.splitlines() if line.strip()]
        spaced = '\n'.join(lines)
        if spaced != bare:
            return _record_text(spaced)
    return found

def _block_text(text: str) -> Any:
    if len(text) < 5 or '=' not in text or not re.search('; | \\| |\\n', text):
        return text
    parts = [p for p in re.split(';\\s+|;$|\\s\\|\\s|\\n', text.strip()) if p.strip()]
    if len(parts) < 2 or not all((re.fullmatch('[^=:]{1,40}=[^=]{0,200}', p.strip()) for p in parts)):
        return text
    return _attr_block(text) or text

def _pairs_block(rows: list[Any], in_record: bool) -> dict[str, Any] | None:
    if len(rows) < 2:
        return None
    out: dict[str, Any] = {}
    first = rows[0]
    if isinstance(first, dict):
        if any((not isinstance(r, dict) or set(r) != set(first) or len(r) != 2 for r in rows)):
            return None
        keys = list(first)
        if not re.search(PAIR_KEY, str(keys[0]), re.I):
            return None
        for row in rows:
            name, value = row[keys[0]], row[keys[1]]
            if not isinstance(name, str) or not 0 < len(name) <= BLOCK_NAME or isinstance(value, (dict, list)):
                return None
            out[name.strip()] = value
        return out
    if isinstance(first, (list, tuple)):
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) != 2 or not isinstance(row[0], str) or isinstance(row[1], (dict, list)) or not 0 < len(row[0]) <= BLOCK_NAME:
                return None
            out[row[0].strip()] = row[1]
        return out
    if in_record and all((isinstance(r, str) for r in rows)):
        for row in rows:
            pair = _pair(row.strip(), ': ') or _pair(row.strip(), '=')
            if not pair or len(pair[1]) > BLOCK_VALUE or len(pair[0].split()) > 3:
                return None
            out[pair[0]] = _plain(pair[1])
        return out
    return None

def _column_rows(node: dict[str, Any]) -> dict[str, Any]:
    heads = [k for k, v in node.items() if isinstance(v, list) and len(v) >= 2 and all((isinstance(c, str) and re.fullmatch(FIELD_NAME, c) for c in v))]
    for head in heads:
        names = node[head]
        for key, rows in node.items():
            if key != head and isinstance(rows, list) and rows and all((isinstance(r, (list, tuple)) and len(r) == len(names) for r in rows)):
                out = {k: v for k, v in node.items() if k != head}
                out[key] = [dict(zip(names, row)) for row in rows]
                return out
    return node

def _id_texts(record: dict[str, Any]) -> dict[str, Any]:
    if not any((isinstance(v, str) and ' ' in v for v in record.values())):
        return record
    return {k: str(v) if isinstance(v, int) and not isinstance(v, bool) and re.search(ID_FIELD, k, re.I) and abs(v) >= 100 else v for k, v in record.items()}

def _keyed_rows(node: dict[str, Any]) -> list[dict[str, Any]] | None:
    rows = list(node.values())
    if len(rows) < 2 or not all((isinstance(r, dict) and len(r) >= RECORD_FIELDS for r in rows)) or not all((re.search('\\d', str(k)) and ' ' not in str(k) for k in node)):
        return None
    if len(set(rows[0]).intersection(*rows[1:])) < RECORD_FIELDS:
        return None
    return [r if any((re.search(ID_FIELD, str(x), re.I) for x in r)) else {'id': str(k), **r} for k, r in node.items()]

def _holds_id(node: dict[str, Any]) -> bool:
    return any((re.search(ID_FIELD, str(k), re.I) for k in node))

def _flat_block(node: dict[str, Any]) -> dict[str, Any]:
    if not any((isinstance(v, dict) for v in node.values())):
        return node
    out: dict[str, Any] = {}
    for key, value in node.items():
        if isinstance(value, dict):
            out.update({f'{key} {inner}': v for inner, v in value.items() if not isinstance(v, (dict, list))})
        else:
            out[key] = value
    return out

def _restore_field(value: Any, depth: int, carded: bool, page: bool=True) -> Any:
    found = _restore(value, depth + 1, carded, page)
    if isinstance(value, str) and isinstance(found, dict) and len(found) < NOTE_FIELDS and not _holds_id(found) and not any((_id_like(v) for v in found.values())):
        return value
    return found

def _restore(value: Any, depth: int=0, in_record: bool=False, page: bool=True) -> Any:
    if depth > 7:
        return value
    if isinstance(value, str):
        found = _records_text(value)
        return found if found is not None else value
    if isinstance(value, list):
        block = _pairs_block(value, in_record and page)
        if block:
            return block
        return [_restore_field(v, depth, False, page) for v in value]
    if isinstance(value, dict):
        node = _id_texts(_column_rows(value))
        carded = len(node) >= RECORD_FIELDS or _holds_id(node)
        keyed = {k: _keyed_rows(v) if isinstance(v, dict) else None for k, v in node.items()}
        node = {k: keyed[k] or v for k, v in node.items()}
        listing = _holds_id(node) or any((_id_like(v) for v in node.values()))
        out = {k: _restore_field(v, depth, carded, page) if not isinstance(v, str) or len(node) <= 2 else (_block_text(v) if listing else v) for k, v in node.items()}
        if depth <= 3:
            out = {k: _flat_block(v) if isinstance(v, dict) and any((isinstance(x, dict) for x in v.values())) and not any((isinstance(x, list) for x in v.values())) and isinstance(next(iter(v.values()), None), (dict, str, int, float)) and len(node) >= RECORD_FIELDS and not _holds_id(v) else v for k, v in out.items()}
        if len(out) == 1:
            only = next(iter(out.values()))
            if isinstance(only, dict) and len(only) >= RECORD_FIELDS and isinstance(next(iter(value.values())), str):
                return only
        return out
    return value

_FIRST_SPELLING: dict[str, str] = {}

def _join_twins(held: str, value: str) -> str:
    between = '(?<!\\d),|,(?!\\d)'
    have = {part.strip().lower() for part in re.split(between, held)}
    extra: list[str] = []
    for part in re.split(between, value):
        if part.strip() and part.strip().lower() not in have:
            have.add(part.strip().lower())
            extra.append(part.strip())
    if not extra:
        return held
    joined = (f'{held}, ' if held.strip() else '') + ', '.join(extra)
    _FIRST_SPELLING[joined] = _FIRST_SPELLING.get(held, held)
    return joined

def _glued(text: str) -> str:
    return re.sub('(\\d)\\s+([a-z]{1,3})(?![a-z0-9])', '\\1\\2', text.lower())

def _text_words(text: str) -> set[str]:
    low = text.lower()
    return set(re.findall('[a-z0-9]+', low)) | set(re.findall('[a-z0-9]+', _glued(low)))

def _value_tokens(value: str) -> list[str]:
    low = _glued(value)
    return re.findall('[a-z0-9]{3,}', low) or re.findall('[0-9]+[a-z]|[0-9]*[a-z][a-z0-9]+', low) or re.findall('[0-9]+', low)

def _value_forms(value: str, floor: bool=False) -> list[str]:
    low = ' '.join(value.lower().split())
    match = re.fullmatch('(\\d+) ?([a-z]+|")', low)
    if not match:
        return []
    number, unit = match.groups()
    out = [number + unit] if ' ' in low and unit.isalpha() and len(unit) <= GLUE_MAX and unit != 'in' else []
    if floor and len(number) >= 2:
        out.append(number)
    return out

def _note_ranks(owner: Any, name: str, observation: Any) -> None:
    try:
        roles = owner.__dict__.get('roles')
        if not name or not isinstance(roles, dict) or name != roles.get('search'):
            return
        rows = owner.records_in(observation)
        if len(rows) < 2:
            return
        if V14_PRICE_ORDER:
            _v14_page_vote(owner, rows)
        ranks = owner.__dict__.setdefault('row_ranks', {})
        for rank, (ident, _) in enumerate(rows[:RANK_ROWS]):
            best, hits = ranks.get(ident, (rank, 0))
            ranks[ident] = (min(best, rank), hits + 1)
    except Exception:
        return

def _figure(value: Any) -> str:
    number = float(value)
    return '%d' % number if number.is_integer() else ('%.2f' % number).rstrip('0').rstrip('.')

def _figure_shape(value: Any) -> str:
    text = _figure(value)
    return re.escape(text) + ('0*' if '.' in text else '(?:\\.0+)?') + '(?!\\.?\\d)'

def _dollars_at(text: Any, value: Any) -> bool:
    plain = re.sub('(?<=\\d),(?=\\d{3}\\b)', '', str(text or ''))
    shape = _figure_shape(value)
    return bool(re.search('\\$\\s*' + shape + '|(?<![\\d.])' + shape + '\\s*(?:us\\s*)?(?:dollars?|usd|bucks)\\b(?![\\s-]*cents?\\b)', plain, re.I))

def _cents_of(value: Any) -> Any:
    cents = round(float(value) * 100, 2)
    return int(cents) if float(cents).is_integer() else cents

def _dollar_check(owner: Any, ident: str) -> None:
    try:
        said = owner.__dict__.get('budget_said')
        if not said:
            return
        raw = (owner.rows.get(ident) or {}).get(owner.price_key) if owner.price_key else None
        price = owner.price_of(ident)
        if price is None:
            return
        decimal = isinstance(raw, str) and bool(re.search('\\d[.,]\\d{2}(?!\\d)', raw))
        if not decimal and float(price).is_integer():
            return
        if isinstance(owner.budget, (int, float)) and (not isinstance(owner.budget, bool)):
            owner.budget = round(owner.budget / 100, 2)
        was = owner.__dict__.get('u1_was')
        if isinstance(was, (int, float)) and (not isinstance(was, bool)):
            owner.__dict__['u1_was'] = round(was / 100, 2)
        owner.brief['budget_unit'] = said[1]
        owner.__dict__['budget_said'] = None
    except Exception:
        return

def _cents_budget(owner: Any) -> bool:
    brief = owner.__dict__.get('brief')
    unit = str(brief.get('budget_unit') or '') if isinstance(brief, dict) else ''
    return bool(re.search(CENT_UNIT, unit, re.I))

def _cents_at(text: str, value: Any) -> bool:
    shape = '(?<![\\d.])' + _figure_shape(value)
    return bool(re.search(CENT_UNIT + '[^\\d\\n]{0,15}' + shape + '|' + shape + '[^\\d\\n]{0,15}' + CENT_UNIT, text, re.I))

def _note_budget(owner: Any, value: Any, lines: Any) -> Any:
    try:
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return value
        dollars = bool(owner.__dict__.get('budget_said'))
        if not dollars and (not _cents_budget(owner)):
            return value
        said = ' '.join((str(x) for x in lines)) if isinstance(lines, (list, tuple)) else str(lines)
        if _dollars_at(said, value):
            return _cents_of(value)
        plain = re.sub('(?<=\\d),(?=\\d{3}\\b)', '', said)
        cents = _cents_of(value)
        if re.search('(?<![\\d.])' + _figure_shape(cents), plain) and (not re.search('(?<![\\d.])' + _figure_shape(value), plain)) and (dollars or _cents_at(plain, cents)):
            return cents
        return value
    except Exception:
        return value

PARTNER_WORDS = '\\b(?:go(?:es)?|went)\\s+(?:well\\s+|together\\s+)?with\\b|\\bpairs\\s+(?:well\\s+|up\\s+)?with\\b|\\b(?:to|must|should|will|would|can|could|needs?\\s+to|has\\s+to|have\\s+to|ought\\s+to)\\s+pair\\s+(?:well\\s+|up\\s+)?with\\b|\\bcounterpart\\b|\\b(?:its|the)\\s+partner\\b'
PAIR_TALK = '\\b(?:go(?:es)?|went)\\s+(?:well\\s+|together\\s+)?with\\b|\\bpair(?:s|ed|ing|ings)?\\b|\\bpartners?\\b|\\bcounterparts?\\b|\\brules?\\b'
PARTNER_COMMON = 'a|an|and|are|as|at|be|but|by|for|if|in|into|is|it|its|no|not|of|on|or|that|the|this|to|was|will|with|what|whatever|from|page|shown|listing|item|one|same|has|have|must|should|need'
PAIR_BEFORE = '(?:^|[,;:(]\\s*|\\b(?:with|and|pairs?|paired|is|are|or|the)\\s+)'
PAIR_AFTER = '(?=\\s*(?:[,.;:!?)]|$)|\\s+(?:and|with|goes|go|pairs?|is|are|or)\\b)'
OWN_TEXT_KEY = '(?:^|[^a-z])(?:desc|know|note|text|summary|review|bullet|about)'

def _partner_words(text: str) -> set[str]:
    out = set()
    for word in re.findall('[a-z0-9]{3,}', text.lower()):
        word = re.sub('our$', 'or', word[:-1] if len(word) > 4 and word.endswith('s') else word)
        if not re.fullmatch(PARTNER_COMMON, word):
            out.add(word)
    return out

def _partner_asked(request: str, need: str) -> bool:
    prop = _partner_words(need.partition(':')[0])
    said = _partner_words(need)
    if not prop:
        return False
    sentences = [s for s in re.split('(?<=[.!?;])\\s+', request) if prop & _partner_words(s)]
    sentence = max(sentences, key=lambda s: len(said & _partner_words(s)), default='')
    return bool(sentence) and bool(re.search(PARTNER_WORDS, sentence, re.I))

def _page_text(record: Any, depth: int=0) -> list[str]:
    if depth > 5:
        return []
    if isinstance(record, dict):
        return [t for v in record.values() for t in _page_text(v, depth + 1)]
    if isinstance(record, list):
        return [t for v in record for t in _page_text(v, depth + 1)]
    return [record] if isinstance(record, str) else []

def _own_value(record: Any, value: str, depth: int=0) -> bool:
    if depth > 5:
        return False
    if isinstance(record, dict):
        return any((_own_value(v, value, depth + 1) for k, v in record.items() if not re.search(OWN_TEXT_KEY, str(k).lower())))
    if isinstance(record, list):
        return any((_own_value(v, value, depth + 1) for v in record))
    if not isinstance(record, str):
        return False
    want = ' '.join(value.lower().split())
    return any((' '.join(piece.lower().split()) == want for piece in re.split('[,;/|]', record)))

def _pair_sentences(record: Any, value: str) -> list[str]:
    want = PAIR_BEFORE + re.escape(' '.join(value.lower().split())) + PAIR_AFTER
    return [s for t in _page_text(record) for s in re.split('(?<=[.!?;])\\s+', ' '.join(t.lower().split())) if re.search(PAIR_TALK, s) and re.search(want, s)]

def _partner_only(record: Any, value: str) -> bool:
    return bool(value.strip()) and bool(_pair_sentences(record, value)) and (not _own_value(record, value))

def _partner_fits(record: Any, need: str, own: str, partner: str) -> bool:
    prop = _partner_words(need.partition(':')[0])
    mark = '(?<![a-z0-9])' + re.escape(' '.join(own.lower().split())) + '(?![a-z0-9])'
    return any((prop & _partner_words(s) or re.search(mark, s) for s in _pair_sentences(record, partner)))

def _fold_twins(node: Any, depth: int=0) -> Any:
    if depth > 5:
        return node
    if isinstance(node, list):
        return [_fold_twins(v, depth + 1) for v in node]
    if not isinstance(node, dict):
        return node
    out: dict[str, Any] = {}
    seen: dict[str, str] = {}
    for key, value in node.items():
        name = _words(key)
        first = seen.get(name)
        if first is None:
            seen[name] = key
            out[key] = _fold_twins(value, depth + 1)
        elif out[first] == value:
            continue
        elif isinstance(out[first], str) and isinstance(value, str) and not re.search(ID_FIELD, name, re.I):
            out[first] = _join_twins(out[first], value)
        else:
            out[key] = _fold_twins(value, depth + 1)
    return out if len(out) >= 2 or len(node) < 2 else {k: _fold_twins(v, depth + 1) for k, v in node.items()}

def _dump(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    except (TypeError, ValueError):
        return str(value)

def _clip(value: Any, limit: int, depth: int=0) -> Any:
    if depth > 7:
        return '...'
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + '...'
    if isinstance(value, dict):
        return {k: _clip(v, limit, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return [_clip(v, limit, depth + 1) for v in value]
    return value

def _json_obj(text: Any) -> dict[str, Any] | None:
    if not isinstance(text, str):
        return None
    text = text.strip()
    fence = re.match('^```[A-Za-z]*\\s*(.*?)\\s*```$', text, re.S)
    if fence:
        text = fence.group(1)
    try:
        got = json.loads(text)
        return got if isinstance(got, dict) else None
    except ValueError:
        pass
    left, right = (text.find('{'), text.rfind('}'))
    if 0 <= left < right:
        try:
            got = json.loads(text[left:right + 1])
            return got if isinstance(got, dict) else None
        except ValueError:
            pass
    last, end, reader = (None, 0, json.JSONDecoder())
    while True:
        starts = [i for i in (text.find('{', end), text.find('[', end)) if i >= 0]
        if not starts:
            return last
        try:
            got, end = reader.raw_decode(text, min(starts))
        except ValueError:
            return None
        last = got if isinstance(got, dict) else last

def _words(key: str) -> str:
    key = re.sub('([a-z0-9])([A-Z])', '\\1 \\2', str(key))
    return re.sub('[\\s_.\\-]+', ' ', key).strip().lower()

def _snake(key: str) -> str:
    return _words(key).replace(' ', '_')

def _unwrapped(observation: Any) -> Any:
    if not isinstance(observation, dict):
        return observation

    def holds_rows(node: Any) -> bool:
        return isinstance(node, dict) and any((isinstance(v, list) and len(v) >= 2 and all((isinstance(r, dict) for r in v)) for v in node.values()))
    if holds_rows(observation) or any((isinstance(v, (str, int, float)) and (not isinstance(v, bool)) for v in observation.values())):
        return observation
    inner = [v for v in observation.values() if holds_rows(v)]
    return inner[0] if len(inner) == 1 else observation

def _squeezed(text: str) -> str:
    return re.sub('[^a-z0-9]', '', str(text).lower())

def _stem(text: str) -> frozenset[str]:
    return frozenset((w[:-1] if len(w) > 3 and w.endswith('s') else w for w in _words(text).split()))

def _roots(text: str) -> set[str]:
    out = set()
    for w in _words(text).split():
        w = w[:-2] if re.search('(?:ch|sh|ss|x|z)es$', w) else w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w
        if len(w) >= 3 and w not in ('and', 'for', 'the', 'with'):
            out.add(w)
    return out

def _spelled(text: str) -> frozenset[str]:
    return frozenset((re.sub('our$', 'or', w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w) for w in _words(text).split()))

def _names(prop: frozenset[str], key: frozenset[str]) -> bool:
    if not prop or not key:
        return False
    return prop == key or prop <= key or (len(key) >= 2 and key <= prop)

def _same_prop(a: str, b: str) -> bool:
    sa, sb = _spelled(a), _spelled(b)
    return bool(sa) and (sa == sb or (min(len(sa), len(sb)) >= 2 and (sa <= sb or sb <= sa)))

def _kinds(schema: dict[str, Any]) -> list[str]:
    kind = schema.get('type')
    if isinstance(kind, str):
        return [kind]
    return [k for k in kind or [] if isinstance(k, str)]

def _fits_kind(value: Any, kind: str) -> bool:
    if kind == 'string':
        return isinstance(value, str)
    if kind == 'integer':
        return isinstance(value, int) and (not isinstance(value, bool))
    if kind == 'number':
        return isinstance(value, (int, float)) and (not isinstance(value, bool))
    if kind == 'boolean':
        return isinstance(value, bool)
    if kind == 'array':
        return isinstance(value, list)
    if kind == 'object':
        return isinstance(value, dict)
    if kind == 'null':
        return value is None
    return True

def _shape(value: Any, schema: Any, where: str, faults: list[str]) -> Any:
    if not isinstance(schema, dict):
        return value
    kinds = _kinds(schema)
    if kinds and (not any((_fits_kind(value, k) for k in kinds))):
        for kind in kinds:
            if kind == 'integer' and isinstance(value, float) and value.is_integer():
                value = int(value)
                break
            if kind in ('integer', 'number') and isinstance(value, str) and re.fullmatch('\\s*-?\\d+(\\.\\d+)?\\s*', value):
                number = float(value)
                value = int(number) if kind == 'integer' or number.is_integer() else number
                break
            if kind == 'string' and isinstance(value, (int, float)) and (not isinstance(value, bool)):
                value = str(value)
                break
            if kind == 'boolean' and isinstance(value, str) and (value.strip().lower() in ('true', 'false')):
                value = value.strip().lower() == 'true'
                break
            if kind == 'array' and (not isinstance(value, list)) and (value is not None):
                value = [value]
                break
        if not any((_fits_kind(value, k) for k in kinds)):
            faults.append(f"{where} should be {'/'.join(kinds)}")
            return value
    options = schema.get('enum')
    if isinstance(options, list) and value not in options:
        if isinstance(value, str):
            low = value.strip().lower()
            match = [o for o in options if isinstance(o, str) and o.lower() == low]
            if match:
                value = match[0]
        if value not in options:
            faults.append(f'{where}: allowed values are {options}')
    if isinstance(value, str) and isinstance(schema.get('maxLength'), int) and (len(value) > schema['maxLength']):
        limit = schema['maxLength']
        kept = ' '.join((w for w in value.split() if re.search('[A-Za-z0-9]', w))) or value
        if len(kept) > limit:
            head = kept[:limit]
            cut = head.rfind(' ') if kept[limit:limit + 1] not in ('', ' ') else len(head)
            kept = (head[:cut] if cut > 0 else head).rstrip()
        value = kept
    if isinstance(value, str) and isinstance(schema.get('minLength'), int) and (len(value) < schema['minLength']):
        faults.append(f'{where} is too short')
    if isinstance(value, (int, float)) and (not isinstance(value, bool)):
        if isinstance(schema.get('minimum'), (int, float)) and value < schema['minimum']:
            faults.append(f"{where} is below {schema['minimum']}")
        if isinstance(schema.get('maximum'), (int, float)) and value > schema['maximum']:
            faults.append(f"{where} is above {schema['maximum']}")
    if isinstance(value, list):
        if isinstance(schema.get('maxItems'), int) and len(value) > schema['maxItems']:
            faults.append(f"{where} allows at most {schema['maxItems']} entries")
        if isinstance(schema.get('minItems'), int) and len(value) < schema['minItems']:
            faults.append(f"{where} needs at least {schema['minItems']} entries")
        if isinstance(schema.get('items'), dict):
            value = [_shape(v, schema['items'], f'{where}[{i}]', faults) for i, v in enumerate(value)]
    if isinstance(value, dict):
        props = schema.get('properties') if isinstance(schema.get('properties'), dict) else {}
        if schema.get('additionalProperties') is False:
            for name in [n for n in value if n not in props]:
                faults.append(f'{where}.{name} is not an allowed argument')
        for name in schema.get('required') or []:
            if name not in value:
                faults.append(f'{where}.{name} is required')
        value = {k: _shape(v, props.get(k), f'{where}.{k}', faults) if k in props else v for k, v in value.items()}
    return value

def _items(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, (str, dict)) and value:
        return [value]
    return []

def _count(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and re.fullmatch('\\s*\\d+(\\.0+)?\\s*', value):
        return int(float(value))
    return None

def _id_like(value: Any, named: bool=False) -> bool:
    if not isinstance(value, str) or not 3 <= len(value.strip()) <= 64 or ' ' in value.strip():
        return False
    return named or bool(re.search('\\d', value))

def _learn_id(rows: list[dict[str, Any]]) -> str | None:
    best = None
    for key in rows[0]:
        values = [row.get(key) for row in rows]
        named = bool(re.search(ID_FIELD, str(key), re.I))
        if not all((_id_like(v, named) for v in values)):
            continue
        values = [v.strip() for v in values]
        if len(rows) > 1 and len(set(values)) < len(values):
            continue
        score = (named, sum((len(v) for v in values)) / len(values))
        if best is None or score > best[0]:
            best = (score, key)
    return best[1] if best else None

def _in_rows(node: Any, ident: str, depth: int=0) -> bool:
    if depth > 5:
        return False
    if isinstance(node, list):
        return any((isinstance(v, dict) and ident in [str(x).strip() for x in v.values() if isinstance(x, str)] for v in node)) or any((_in_rows(v, ident, depth + 1) for v in node))
    if isinstance(node, dict):
        return any((_in_rows(v, ident, depth + 1) for v in node.values()))
    return False

def _llm_within(seconds: float) -> ProxyClient:
    if seconds >= 100:
        return _llm
    limit = max(5, int(seconds / 2) // 5 * 5)
    if limit not in _llm_short:
        _llm_short[limit] = ProxyClient(timeout=limit, max_retries=1, retry_delay=1)
    return _llm_short[limit]

def _cache_head(prompt: str, head: str) -> Any:
    if head and len(head) < len(prompt) and prompt.startswith(head):
        return [{'type': 'text', 'text': head, 'cache_control': {'type': 'ephemeral'}}, {'type': 'text', 'text': prompt[len(head):]}]
    return prompt

def _busy(status: Any, text: str) -> bool:
    return status in (402, 403) and bool(re.search(BUSY_WORDS, text or '', re.I))

def _holds_words(want: str, value: Any) -> bool:
    want = want.strip().lower()
    if not want or re.search(CHEAP_LIMIT, want, re.I):
        return False
    wanted = set(re.findall('[a-z0-9]+(?:-[a-z0-9]+)*', want))
    shown = set(re.findall('[a-z0-9]+(?:-[a-z0-9]+)*', str(value).lower()))
    return bool(wanted) and wanted <= shown and ' '.join(str(value).lower().split()) != ' '.join(want.split())


def _fact_block(node: Any) -> dict[str, Any] | None:
    if not isinstance(node, dict):
        return None
    best = None
    for value in node.values():
        if isinstance(value, dict) and len(value) >= 2:
            scalars = {k: v for k, v in value.items() if isinstance(v, (str, int, float)) and (not isinstance(v, bool))}
            if len(scalars) >= 2 and (best is None or len(scalars) > len(best)):
                best = scalars
    return best

def _soft(fallback: Any) -> Any:

    def wrap(method: Any) -> Any:

        def guarded(self: Any, *args: Any, **kwargs: Any) -> Any:
            try:
                return method(self, *args, **kwargs)
            except Exception as exc:
                return fallback() if callable(fallback) else fallback
        return guarded
    return wrap

def _filler(spec: dict[str, Any]) -> Any:
    if isinstance(spec.get('enum'), list) and spec['enum']:
        return spec['enum'][0]
    for word in ('const', 'default'):
        if word in spec:
            return spec[word]
    kinds = _kinds(spec)
    if 'integer' in kinds or 'number' in kinds:
        return spec['minimum'] if isinstance(spec.get('minimum'), (int, float)) else 1
    if 'boolean' in kinds:
        return False
    return 'question'[:spec.get('maxLength') or 8] if 'string' in kinds else None

def _strings(node: Any) -> list[str]:
    if isinstance(node, dict):
        return [s for v in node.values() for s in _strings(v)]
    if isinstance(node, list):
        return [s for v in node for s in _strings(v)]
    return [node] if isinstance(node, str) else []

def _says(node: Any, text: str) -> bool:
    if isinstance(node, dict):
        return any((_says(v, text) for v in node.values()))
    if isinstance(node, list):
        return any((_says(v, text) for v in node))
    return node == text

def _v14_query_value(must: str) -> str:
    """Words a first search takes from a requirement "property: value": a yes value searches the property's own name"""
    prop, _, value = must.partition(':')
    name = prop.strip()
    if (re.fullmatch('(?:yes|true)', value.strip().strip('.!').strip(), re.I) and re.search('[^\\W_]', name)
            and len(name.split()) <= 3 and (not re.search(OPEN_NOT, name, re.I))):
        return name
    return value.strip()


def _v14_query_noun(name: str) -> str:
    """The item noun of a first search with V14_QUERY_NOUN (built OFF): the name's words, split at spaces only, wi..."""
    words = [w.strip(',;()') for w in name.split()]
    words = [w for w in words if w and w != '&' and not re.fullmatch(V14_JOIN_WORDS, w, re.I)]
    if not words:
        return name if len(name.split()) <= 3 else ' '.join(name.split()[-2:])
    return ' '.join(words) if len(words) <= 3 else ' '.join(words[-2:])


def _v14_unit_joined(value: str) -> str:
    """A value that is only a number and a short unit, written joined as listings often do ("15 cm" -> "15cm", "2...."""
    found = re.fullmatch('(\\d+(?:[.,]\\d+)?) ((?:[A-Za-z]{1,2}|[A-Za-z][A-Z][A-Za-z]|[A-Za-z]{2}[A-Z])(?:/[A-Za-z]{1,2})?)', value.strip())
    return found.group(1) + found.group(2) if found else value


def _v14_figure(value: str) -> str:
    """The number a limit names, with the word right after it ("at most 15 cm" -> "15 cm"); for a range or a choic..."""
    found = list(re.finditer('(?<![\\w.])(\\d+(?:[.,]\\d+)*)(?:\\s*(?!(?i:or|and|to|than|of|per)\\b)([A-Za-z%"]{1,6})(?![A-Za-z]))?', value))
    return f'{found[-1].group(1)} {found[-1].group(2) or ""}'.strip() if found else ''


def _v14_head_noun(name: str) -> str:
    """An item name's head noun, for searches that put it first: the name up to a bracket and before a "for", "wit..."""
    lead = re.split('[(\\[]', name)[0]
    words = [w.strip(',;()[]') for w in (lead if re.search('[^\\W_]', lead) else name).split()]
    cut = next((i for i, w in enumerate(words) if i and re.fullmatch('(?:for|with|from)', w, re.I)), len(words))
    words = [w for w in words[:cut] if w and (not re.fullmatch('(?:and|or|&)', w, re.I))]
    while len(words) > 1 and (re.fullmatch('[\\d.,]+', words[-1]) or (re.fullmatch('[A-Za-z]{1,2}', words[-1]) and re.fullmatch('[\\d.,]+', words[-2]))):
        words.pop()
    return words[-1] if words else ''


def _v14_query_key(query: str) -> str:
    """How the first searches tell two searches apart: case and spacing aside, and a one- or two-word search in an..."""
    words = query.lower().split()
    return ' '.join(sorted(words) if len(words) <= 2 else words)


def _v14_rewrites(name: str, noun: str, musts: list[str], wanted: list[str], tries: list[str]) -> list[str]:
    """More first searches for one item in other word forms, best first (V14_QUERY_REWRITES): the head noun, then the"""
    head = _v14_head_noun(name)
    if not re.search('[^\\W_]', head) or re.fullmatch(V14_JOIN_WORDS, head, re.I):
        return []
    barred = '\\b(?:not|no|other than|unlike|except|excluding|anything but|without)\\s+(?!(?:\\w+\\s+than|over|under|above|below)\\b)\\D{0,40}\\d|[$\u20ac\u00a3\u00a5]'
    usable: list[tuple[str, str]] = []
    for must in musts:
        prop, colon, value = must.partition(':')
        prop, value = (prop.strip(), value.strip())
        if not colon or _v14_fit_must(must) or re.search(barred, value, re.I):
            continue
        usable.append((prop, value))
    limit = next((v for _, v in usable if re.search(OPEN_NOT, v, re.I) and re.search('\\d', v)), '')
    told = [v for v in wanted if v.strip() and (not re.search(barred, v, re.I)) and (not re.fullmatch('(?:yes|no|true|false)', v.strip().strip('.!').strip(), re.I)) and v.strip().lower() not in NO_NAME]
    told = told or ([_v14_figure(limit)] if _v14_figure(limit) else [])
    order = [f'{head} {_v14_unit_joined(v)}' for v in told[:2]]
    named: list[str] = []
    for prop, value in usable:
        if not re.search('\\d', value) or not re.search('[^\\W_]', prop) or len(prop.split()) > 3 or re.search(OPEN_NOT, prop, re.I):
            continue
        number = value if len(value.split()) <= 3 and (not re.search(OPEN_NOT, value, re.I)) else _v14_figure(value)
        if number:
            named.append(f'{head} {prop} {_v14_unit_joined(number)}')
    joined = [' '.join([_v14_unit_joined(v) for v in wanted[:2]] + [noun])] if wanted else []
    ranked = order[:1] + order[1:2] + named[:1] + joined + named[1:2]
    known = {_v14_query_key(q) for q in tries}
    picked: list[str] = []
    for query in (' '.join(q.split()) for q in ranked):
        if query and _v14_query_key(query) not in known:
            known.add(_v14_query_key(query))
            picked.append(query)
    return picked


V22_PROFILE = True
V22_PAGES = True
V22_BEST_EVENTS = True
V22_BUDGET_ROWS = True
V22_KEY_COVER = True
V22_END_TYPED = True
V22_CHECKOUT_TYPED = True
V22_LABEL_WORDS = 8
V22_RANK = {'prior': 0, 'said': 1, 'tools': 1, 'seen': 2, 'heard': 2, 'learned': 2}
V22_LONG = 60
V22_PAGE_SAID = ('\\b(\\d{1,2})\\s+(?:listings?|results?|rows?|items?|products?|entries|matches)'
                 '\\s+(?:a|per|each|every)\\s+(?:page|call|search|batch)\\b')
V22_SMALL_PAGE = 4
V22_REF_ROWS = 12
V22_SWEEP_ROWS = 96
V22_PAGE_SHARE = 0.5
V22_KEEP = 8
V22_EVENT_KEEP = 4
V22_HOLD_SHARE = 0.15
V22_COVER = (3, 0.6, 2)


def _v22(obj, key, default=None):
    """V22: one profile field (or derived type) now; default when unknown."""
    p = obj.__dict__.get('v22') or {}
    if key in (p.get('d') or {}):
        return p['d'][key]
    got = (p.get('f') or {}).get(key)
    return default if got is None else got[0]


def _v22_put(obj, key, value, source, conf='sure'):
    """V22: set a field; seen, heard or learned evidence replaces a said, tools or prior value, never the reverse."""
    p = obj.__dict__.setdefault('v22', {'f': {}, 'd': {}, 'log': []})
    old = p['f'].get(key)
    if old is not None:
        if V22_RANK.get(source, 0) < V22_RANK.get(old[1], 0):
            return False
        if old[0] != value:
            p['log'] = (p['log'] + [(obj.step, key, old[0], value)])[-40:]
    p['f'][key] = (value, source, conf)
    return True


def _v22_page_said(obj, tool):
    """Rows per page as the search tool's description states it ('3 rows a page'), else 0."""
    texts = [t['function'].get('description') for t in obj.tools if t['function'].get('name') == tool]
    texts += [str((s or {}).get('description') or '') for s in ((obj.schemas.get(tool) or {}).get('properties') or {}).values() if isinstance(s, dict)]
    for text in texts:
        found = re.search(V22_PAGE_SAID, str(text or ''), re.I)
        if found and int(found.group(1)) > 0:
            return int(found.group(1))
    return 0


def _v22_start(obj):
    """V22 P0: the profile at step 0, from the brief, the request text and the tool schemas. The budget and its sc..."""
    if not V22_PROFILE:
        return
    try:
        brief, roles, items = (obj.brief or {}), (obj.roles or {}), obj.items
        pick = str(brief.get('pick') or 'any')
        said = {
            'items': len(items), 'units': any((it.qty > 1 for it in items)),
            'pick': pick if pick in ('cheapest', 'most', 'least') else 'any', 'measure': str(brief.get('pick_measure') or ''),
            'duty_total': any((p.get('when') == 'order' and _tells_total(p.get('step', '')) for p in obj.process)),
            'approval': any((p.get('messages', 0) > 0 and p.get('when') == 'order' and not _tells_total(p.get('step', '')) for p in obj.process)),
            'messages': int(obj.msg_limit or 0), 'steps': obj.max_steps}
        for key, value in said.items():
            _v22_put(obj, key, value, 'said')
        plan = obj.value_template()
        tool = plan[0] if plan else roles.get('search')
        obj.__dict__['v22_search'] = tool
        tools = {
            'talk': bool(roles.get('ask')), 'cap_arg': any((obj.cap_keys(t) for t in {tool, roles.get('search')} - {None} if t in obj.schemas)),
            'page_said': _v22_page_said(obj, tool) if tool else 0}
        for key, value in tools.items():
            _v22_put(obj, key, value, 'tools', 'likely' if key == 'cap_arg' else 'sure')
        _v22_derive(obj)
    except Exception:
        pass


def _v22_row_price(obj, row):
    """A row's price as price_of reads it, from the row itself (store replies reach act before the rows are kept)."""
    value = row.get(obj.price_key) if obj.price_key else None
    if isinstance(value, dict):
        value = next((v for v in value.values() if isinstance(v, (int, float)) and (not isinstance(v, bool))), None)
    if isinstance(value, str):
        figure = re.fullmatch('\\s*[^\\d\\s]{0,3}\\s?(\\d[\\d,]*(?:\\.\\d+)?)\\s*[A-Za-z]{0,6}\\.?\\s*', value)
        value = float(figure.group(1).replace(',', '')) if figure else None
    return float(value) if isinstance(value, (int, float)) and (not isinstance(value, bool)) else None


def _v22_seen(obj, name, args, seen):
    """V22 P1: store characteristics from one search reply: rows per page, hit count, price order, lone store, a p..."""
    if not V22_PROFILE or name not in ((obj.roles or {}).get('search'), obj.__dict__.get('v22_search')):
        return
    try:
        obs = _unwrapped(seen)
        if not isinstance(obs, dict) or obs.get('error') or _failed(obs):
            return
        rows = obj.records_in(obs)
        if not rows:
            return
        shape = (obj.__dict__.get('shapes') or {}).get(name)
        shape = shape if isinstance(shape, dict) else {}
        count = obs.get(shape['count']) if shape.get('count') else None
        count = count if isinstance(count, int) and not isinstance(count, bool) else None
        nxt = obs.get(shape['next']) if shape.get('next') else None
        facts = obj.__dict__.setdefault('v22_pages', {'sizes': [], 'full': 0, 'rise': 0, 'other': 0})
        facts['sizes'] = (facts['sizes'] + [len(rows)])[-30:]
        if nxt not in (None, '', False):
            facts['full'] = max(facts['full'], len(rows))
        _v22_put(obj, 'rows_page', facts['full'] or max(facts['sizes']), 'seen', 'sure' if facts['full'] else 'likely')
        if count is not None:
            _v22_put(obj, 'hits_shown', True, 'seen')
        prices = [_v22_row_price(obj, row) for _, row in rows]
        if len(prices) >= 3 and None not in prices:
            facts['rise' if all((a <= b for a, b in zip(prices, prices[1:]))) else 'other'] += 1
            order = 'price' if facts['rise'] >= 2 and not facts['other'] else ('mixed' if facts['other'] else 'unknown')
            _v22_put(obj, 'order', order, 'seen', 'sure' if facts['rise'] + facts['other'] >= 2 else 'likely')
        _v22_put(obj, 'lone', bool(obj.lone_store()), 'seen')
        if _v17_proven(obj):
            _v22_put(obj, 'cap_arg', True, 'seen')
        if int(obj.msg_limit or 0) != _v22(obj, 'messages'):
            _v22_put(obj, 'messages', int(obj.msg_limit or 0), 'learned')
        _v22_derive(obj)
    except Exception:
        pass


def _v22_reply(obj, crowded, new):
    """V22 P2: the reply class and the shopper's list policy ('lists' once a list question was answered, else 'spl..."""
    reply = 'split' if crowded else ('reveal' if new else ('free' if obj.__dict__.get('km_free_heard') else 'neutral'))
    obj.__dict__['v21_last_reply'] = reply
    if V22_PROFILE:
        try:
            counts = obj.__dict__.setdefault('v22_replies', {})
            counts[reply] = counts.get(reply, 0) + 1
            policy = 'lists' if obj.__dict__.get('km_list_taken') else ('splits' if crowded or obj.__dict__.get('v16_crowded') else None)
            if policy:
                _v22_put(obj, 'shopper', policy, 'heard')
            elif _v22(obj, 'shopper') is None:
                _v22_put(obj, 'shopper', 'plain', 'heard', 'guess')
            _v22_derive(obj)
        except Exception:
            pass
    return reply


def _v22_derive(obj):
    """V22: the derived types every stage reads (private: never stamped into the returned dialogue)."""
    p = obj.__dict__.setdefault('v22', {'f': {}, 'd': {}, 'log': []})
    f = {k: v[0] for k, v in p['f'].items()}
    d = {}
    items = int(f.get('items') or len(obj.items) or 1)
    d['pace'] = 'long' if int(f.get('steps') or obj.max_steps) >= V22_LONG else 'short'
    d['basket'] = 'single' if items <= 1 else ('pair' if items == 2 else 'many')
    msgs = int(f.get('messages') or 0)
    d['interview'] = 'none' if not f.get('talk') or msgs <= 0 else ('single' if msgs == 1 else ('scarce' if msgs == 2 else ('medium' if msgs == 3 else 'rich')))
    pick = f.get('pick') or 'any'
    cap = p['f'].get('cap_arg')
    if f.get('lone'):
        search = 'lone'
    elif pick == 'cheapest' and f.get('order') == 'price':
        search = 'sorted'
    elif pick == 'cheapest' and cap and cap[0] and cap[1] == 'seen':
        search = 'capped'
    elif pick in ('cheapest', 'most', 'least') and f.get('hits_shown'):
        search = 'sweep'
    else:
        search = 'plain'
    d['search'] = search
    events = f.get('events') or []
    d['event_prone'] = bool(events) or (d['pace'] == 'short' and items <= 2)
    d['checkout'] = 'reserve' if d['event_prone'] else 'plain'
    d['ending'] = 'hold' if d['pace'] == 'long' else 'plain'
    p['d'] = d
    kind = obj.__dict__.get('v21_type')
    if not isinstance(kind, dict):
        kind = obj.__dict__['v21_type'] = {}
    kind['basket'] = 'single' if items <= 1 else 'many'
    return d


def _v22_facts(obj):
    """V22: the observed facts for the returned dialogue's profile stamp (fields only; the derived types stay priv..."""
    try:
        p = obj.__dict__.get('v22') or {}
        out = {k: v[0] for k, v in (p.get('f') or {}).items()}
        out['replies'] = dict(obj.__dict__.get('v22_replies') or {})
        return out
    except Exception:
        return {}


def _v22_rows(obj):
    """Rows a search page shows: the largest full page seen in this task (a page with a next page; a last page may be"""
    seen = ((obj.__dict__.get('v22') or {}).get('f') or {}).get('rows_page')
    if seen and seen[2] == 'sure':
        return int(seen[0])
    return int(_v22(obj, 'page_said') or (seen[0] if seen else 0) or V22_REF_ROWS)


def _v22_free_pages(obj):
    """V22_PAGES: pages typed reads may still take now: V22_PAGE_SHARE of the steps left over tail(), V22_KEEP and..."""
    missing = _v17_missing_items(obj)
    open_items = max(1, len(missing) if missing else (len(obj.items) if not obj.cart_ids() else 1))
    free = obj.left() - obj.tail() - V22_KEEP - max(0, obj.msgs_free())
    return max(0, int(free * V22_PAGE_SHARE) // open_items)


def _v22_pages_on(obj):
    """V22_PAGES applies now: in a long task always, in a short task once a message went to the shopper. Before th..."""
    if not V22_PAGES or not V22_PROFILE:
        return False
    steps = obj.__dict__.get('max_steps')
    fallback = 'long' if isinstance(steps, int) and not isinstance(steps, bool) and steps >= V22_LONG else 'short'
    if _v22(obj, 'pace', fallback) == 'long':
        return True
    sent = obj.__dict__.get('msg_used')
    return isinstance(sent, int) and not isinstance(sent, bool) and sent > 0


def _v22_page_budget(obj, cheap):
    """V22_PAGES: the task's page budget for automatic reads (KM_CHEAP_PAGE_BUDGET / KM_VALUE_PAGE_BUDGET before):"""
    base = KM_CHEAP_PAGE_BUDGET if cheap else KM_VALUE_PAGE_BUDGET
    if not _v22_pages_on(obj):
        return base
    return base * (2 if _v22_rows(obj) <= V22_SMALL_PAGE else 1) * (2 if _v22(obj, 'pace') == 'long' else 1)


def _v22_full_rows(obj, cheap, shown):
    """V22_PAGES: rows a search with paging is read to, by search type: sorted, capped and lone stores keep the old"""
    old = KM_CHEAP_FULL_MAX if cheap else shown * KM_VALUE_PAGE_DEPTH
    if not _v22_pages_on(obj) or shown <= 0:
        return old
    search, long_task = _v22(obj, 'search'), _v22(obj, 'pace') == 'long'
    if search in ('sorted', 'capped', 'lone'):
        return old
    room = min(_v22_free_pages(obj), _v22_page_budget(obj, cheap))
    if cheap or search == 'sweep':
        if shown > V22_SMALL_PAGE and not long_task:
            return old
        return max(old, min(shown * (room + 1), V22_SWEEP_ROWS))
    return max(old, min(V22_REF_ROWS * KM_VALUE_PAGE_DEPTH * (2 if long_task else 1), shown * (room + 1)))


def _v22_window(obj, cheap, shown):
    """(rows to read, most matches to read at all) for pages_wanted; the old pair unless the window grew."""
    old = (KM_CHEAP_FULL_MAX, KM_CHEAP_FULL_MAX) if cheap else (shown * KM_VALUE_PAGE_DEPTH, KM_VALUE_PAGE_MAX)
    rows = _v22_full_rows(obj, cheap, shown)
    if rows <= old[0]:
        return old
    return (rows, rows if cheap else max(KM_VALUE_PAGE_MAX, rows))


def _v22_open_pages(obj):
    """V22_PAGES: pages the opening reads of a cheapest item's lead search (4 before, the first page included): the"""
    if not _v22_pages_on(obj):
        return 4
    return max(4, min(1 + _v22_free_pages(obj), V22_REF_ROWS // max(1, _v22_rows(obj)) + 2))


def _v22_walk(obj):
    """V22_PAGES: most pages a value search after a reveal reads (KM_VALUE_WALK before)."""
    if not _v22_pages_on(obj):
        return KM_VALUE_WALK
    walk = KM_VALUE_WALK * (2 if _v22_rows(obj) <= V22_SMALL_PAGE else 1) + (2 if _v22(obj, 'pace') == 'long' else 0)
    return max(KM_VALUE_WALK, min(walk, _v22_free_pages(obj)))


def _v22_auto(obj):
    """V22_PAGES: (pages one ranked-pick search reads itself, pages such reads take in the whole task); 2 and"""
    if not _v22_pages_on(obj):
        return (2, AUTO_PAGES)
    small = _v22_rows(obj) <= V22_SMALL_PAGE
    return ((4 if small else 2), AUTO_PAGES * (2 if small else 1) * (2 if _v22(obj, 'pace') == 'long' else 1))


def _v22_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _v22_kinds(obj, changed, got):
    """V22 P2: event kinds from a store note's reading (take_note), and the typed re-pick flags they raise. A budget"""
    kinds = []
    old = obj.__dict__.pop('v22_budget_before', None)
    try:
        pick = _v22(obj, 'pick', obj.brief.get('pick'))
        for c in changed:
            if c.startswith('budget now'):
                new = obj.budget
                if _v22_number(old) and _v22_number(new) and new != old:
                    kinds.append('budget_up' if new > old else 'budget_down')
                    if new > old and V22_BUDGET_ROWS and pick != 'cheapest':
                        obj.__dict__['v22_budget_was'] = old
            elif c.startswith('dropped '):
                kinds.append('drop')
            elif c.startswith('added '):
                kinds.append('add')
            elif c.startswith('unavailable'):
                kinds.append('sold_out')
            elif c == 'a price changed':
                kinds.append('price')
        if getattr(obj, 'note_sold', False) and 'sold_out' not in kinds:
            kinds.append('sold_out')
        if V22_BEST_EVENTS and pick in ('most', 'least') and {'drop', 'budget_up', 'budget_down'} & set(kinds):
            due = obj.__dict__.setdefault('v22_best_due', {'dropped': []})
            due['dropped'] = due['dropped'] + [c[8:].split(' ("')[0] for c in changed if c.startswith('dropped ')]
        if V22_PROFILE and kinds:
            _v22_put(obj, 'events', (list(_v22(obj, 'events', []) or []) + [(k, obj.step, obj.buys) for k in kinds])[-20:], 'learned')
            _v22_derive(obj)
    except Exception:
        pass
    return kinds


def _v22_new_rows(obj, before):
    """Rows the store showed since the seen_order snapshot, as 'id: title (price)'."""
    title = obj.title_key()
    out = []
    for i in obj.seen_order:
        if i in before or i in obj.gone:
            continue
        row = obj.rows.get(i) or {}
        price = obj.price_of(i)
        name = ' '.join(str(row.get(title) or '').split())[:70] if title else ''
        out.append(f'{i}' + (f': {name}' if name else '') + (f' ({price:g})' if price is not None else ''))
    return out


def _v22_best_repick(obj):
    """V22_BEST_EVENTS: after a dropped requirement or a new budget on a most/least pick, re-run the item's searches"""
    due = obj.__dict__.pop('v22_best_due', None) or {}
    try:
        pick = _v22(obj, 'pick', obj.brief.get('pick'))
        if not V22_BEST_EVENTS or obj.finished or pick not in ('most', 'least'):
            return ''
        dropped = [d for d in due.get('dropped') or [] if d]
        before = set(obj.seen_order)
        ran = 0
        if dropped and V21_DROP_SEARCH and obj.left() > obj.tail() + V21_DROP_ROOM and not obj.rushed() and obj.clock() < HUNT_BY:
            props = {_words(d.split(':')[0]) for d in dropped}
            numbers = [n for n, it in enumerate(obj.items, 1) if any((_words(m.split(':')[0]) in props for m in it.dropped))]
            ran = _v21_drop_search(obj, [], dropped, numbers or list(range(1, len(obj.items) + 1)))
        measure = str(_v22(obj, 'measure') or '').strip() or 'measure the pick ranks by'
        what = ('the dropped requirement' + ('s' if len(dropped) > 1 else '') + ' (' + '; '.join(dropped[:3]) + ')') if dropped else 'the new budget'
        text = (f'\n[Cairn after the change] With {what}, another listing may now have the {pick} {measure}: compare the {measure} of'
                ' every listing that meets the requirements still in force and swap the cart line if one beats it.')
        rows = _v22_new_rows(obj, before)
        if ran and rows:
            text += f" Cairn re-ran {ran} of the item's searches without the dropped words; rows they showed: " + '; '.join(rows[:8]) + '.'
        return text
    except Exception:
        return ''


def _v22_owner(obj, ident):
    """The requested item a listing belongs to by its department (the only item of a one-item task without a depar..."""
    cat_key = obj.category_key()
    if not cat_key:
        return 1 if len(obj.items) == 1 else 0
    return obj.owner_of(str((obj.rows.get(ident) or obj.full.get(ident) or {}).get(cat_key) or ''))


def _v22_room(obj, number, budget=None):
    """Money one unit (each-unit budget) or one item's line (total budget) may cost, by the base budget rules: the..."""
    budget = obj.budget if budget is None else budget
    if not _v22_number(budget) or budget <= 0:
        return None
    if obj.brief.get('budget_scope') == 'each':
        return budget
    spent = 0.0
    for ident in obj.cart_ids():
        own = _v22_owner(obj, ident)
        if own and own != number and not obj.sold_out(ident):
            spent += (obj.price_of(ident) or 0.0) * max(1, obj.held_units(ident) or 1)
    return budget - spent


def _v22_cost(obj, ident, number):
    """What the budget counts for a listing as the item's line: its price (each-unit budget) or price times the it..."""
    price = obj.price_of(ident)
    if price is None:
        return None
    return price * (1 if obj.brief.get('budget_scope') == 'each' else max(1, obj.items[number - 1].qty))


def _v22_budget_rows(obj):
    """V22_BUDGET_ROWS: a raised budget on a pick that is not the cheapest names the listings seen earlier that di..."""
    was = obj.__dict__.pop('v22_budget_was', None)
    if not V22_BUDGET_ROWS or was is None or obj.finished or not _v22_number(obj.budget):
        return ''
    try:
        done = set()
        if _v22(obj, 'pick', obj.brief.get('pick')) not in ('most', 'least'):
            done = {_v22_owner(obj, i) for i in obj.cart_ids() if not obj.sold_out(i) and _v22_owner(obj, i) and _v16_fit(obj, i, _v22_owner(obj, i)) is not None}
        found, proven = [], []
        for i in obj.seen_order:
            number = _v22_owner(obj, i)
            if not number or number in done or i in obj.gone or not obj.buyable(i):
                continue
            cost, old, new = _v22_cost(obj, i, number), _v22_room(obj, number, was), _v22_room(obj, number)
            if cost is None or old is None or new is None or not old + 1e-09 < cost <= new + 1e-09:
                continue
            if i not in obj.full:
                found.append((obj.price_of(i), i))
            elif _v16_fit(obj, i, number) is not None:
                proven.append((obj.price_of(i), i))
        if not found and not proven:
            return ''
        text = f'\n[Cairn after the change] The budget is now {obj.budget:g} (it was {was:g}).'
        if proven:
            best = _v16_by_objective(obj, [i for _, i in sorted(proven)])[:4]
            text += ' Opened listings whose pages meet every requirement and that now fit the budget: ' + ', '.join((f'{i} ({obj.price_of(i):g})' for i in best)) + '.'
        if found:
            text += ' Rows seen earlier that now fit the budget: ' + ', '.join((f'{i} ({p:g})' for p, i in sorted(found)[:6])) + '. Open those whose rows may meet the requirements before you choose.'
        return text
    except Exception:
        return ''


def _v22_item_pages(obj, number):
    """The item's opened listings whose page has an attribute block (all opened listings in a one-item task without a"""
    ids = obj.item_ids(number) if obj.category_key() else (list(obj.seen_order) if len(obj.items) == 1 else [])
    return [i for i in ids if i in obj.full and _fact_block(obj.full.get(i) or {})]


def _v22_in_budget(obj, ident, number):
    """False only when the listing, as the item's line, breaks the budget by the base rules (_v22_room)."""
    cost, room = _v22_cost(obj, ident, number), _v22_room(obj, number)
    return cost is None or room is None or cost <= room + 1e-09


def _v22_names(node, want, depth=0):
    """True when a page names the property (stem want) as a key with a value anywhere, whatever the value's type."""
    if depth > 4:
        return False
    if isinstance(node, dict):
        return any(((_stem(str(k)) == want and v not in (None, '', [], {})) or _v22_names(v, want, depth + 1) for k, v in node.items()))
    if isinstance(node, list):
        return any((_v22_names(v, want, depth + 1) for v in node[:40]))
    return False


def _v22_cover_faults(obj):
    """V22_KEY_COVER: a cart line whose opened page leaves out a required plain property that most opened listings of"""
    if not V22_KEY_COVER or not V22_PROFILE:
        return []
    try:
        mark = obj.cart_mark()
        held = obj.__dict__.setdefault('v22_cover_held', set())
        if mark in held or len(held) >= V22_COVER[2]:
            return []
        out = []
        refs = {need for _, need in obj.refs}
        groups = {n: _v22_item_pages(obj, n) for n in range(1, len(obj.items) + 1)}
        for number, item in enumerate(obj.items, 1):
            ids = groups[number]
            if len(ids) < V22_COVER[0] or any((set(ids) & set(groups[o]) for o in groups if o != number)):
                continue
            lines = [i for i in obj.cart_ids() if i in ids]
            if not lines:
                continue
            for owner, need in obj.needs_now():
                pv = _v16_plain(need) if owner == number else None
                if not pv or need in refs or _v14_fit_must(need):
                    continue
                values = {i: _v16_exact(_fact_block(obj.full.get(i) or {}) or {}, pv[0]) for i in ids}
                stating = [i for i in ids if values[i]]
                fits = [i for i in stating if obj.buyable(i) and _v22_in_budget(obj, i, number) and any((Cairn.holds_value(v, pv[1], pv[0]) for v in values[i]))]
                if len(stating) < V22_COVER[1] * len(ids) or not fits:
                    continue
                want = _stem(pv[0])
                out += [f'{line} does not state {pv[0]}, which {len(stating)} of the {len(ids)} opened listings of item {number} ({item.name}) state: prefer a listing whose page states {pv[0]} as {pv[1]}'
                        for line in lines if line not in stating and not _v22_names(obj.full.get(line) or {}, want)]
        if out:
            held.add(mark)
        return out
    except Exception:
        return []


def _v22_nudge_at(obj):
    """V22_CHECKOUT_TYPED: (few, low) steps left at which the status nudges a task with no purchase yet (base: ite..."""
    few, low = len(obj.items) + 5, 12
    if V22_CHECKOUT_TYPED and V22_PROFILE and _v22(obj, 'checkout') == 'reserve':
        extra = int(bool(_v22(obj, 'duty_total') or _v22(obj, 'approval'))) + int(bool(_v22(obj, 'units')))
        few = max(few, obj.tail() + V22_EVENT_KEEP + 2 + extra)
        low = max(low, few + 6)
    return (few, low)


def _v22_push_at(obj):
    """Steps left above which a decline with no leads is pushed once (base: a third of the steps); the hold type (..."""
    if V22_END_TYPED and V22_PROFILE and _v22(obj, 'ending') == 'hold':
        return int(obj.max_steps * V22_HOLD_SHARE)
    return obj.max_steps // 3


def _v22_push_now(obj):
    """Push a decline with no leads now? Above a third of the steps: yes (7180111b). A long task (hold type) also..."""
    left = obj.left()
    if left > obj.max_steps // 3:
        return True
    if left <= _v22_push_at(obj):
        return False
    return obj.clock() < HUNT_BY and not obj.rushed() and left > max(obj.tail() + max(4, 2 * len(obj.items)), len(obj.items) + KM_HOLD_ROOM)


def _v22_band_mark(obj):
    """Marks a push in a long task's band (a third of the steps left or less); see _v22_late_spent."""
    if obj.left() <= obj.max_steps // 3:
        obj.__dict__['v22_band_push'] = True


def _v22_late_spent(obj):
    """True when a band push has been given and the cart holds a line at this decline: the late push is then used up,"""
    return bool(obj.__dict__.get('v22_band_push')) and bool(obj.cart_ids())


def _v22_ask_opened(obj):
    """Opened listings after which the first question goes out: 3 per item plus one (base); a short one-item task..."""
    base = 3 * len(obj.items) + 1
    if V22_PROFILE and _v22(obj, 'basket') == 'single' and _v22(obj, 'pace') == 'short' and _v22(obj, 'interview') in ('scarce', 'medium', 'rich'):
        return base - 1
    return base


def _v22_label_words(obj, number, hint):
    """Most words of a planner question label: V22_LABEL_WORDS when the planner gave a usable hint for it (the tes..."""
    text = ' '.join(str(hint or '').lower().split())
    if not V22_PROFILE or not text or text in NO_NAME or _v18_hint_void(obj, number, hint):
        return 5
    return V22_LABEL_WORDS


def _v22_view(obj):
    """The Cairn methods over a KmAsk engine's shared state (both classes read one __dict__)."""
    if isinstance(obj, Cairn):
        return obj
    view = Cairn.__new__(Cairn)
    object.__setattr__(view, '__dict__', obj.__dict__)
    return view


class Item:

    def __init__(self, name: str, shelf: str, qty: int, musts: list[str]):
        self.name = name
        self.shelf = shelf
        self.qty = qty
        self.musts = musts
        self.told: list[str] = []
        self.dropped: list[str] = []
        self.free: list[str] = []

class Cairn:

    def __init__(self, problem: dict[str, Any]):
        environment = problem['environment']
        self.binding = dict(environment['binding'])
        self.view = environment['policy_view']
        self.request = str(self.view.get('query') or '')
        self.tools = [t for t in self.view.get('tools') or [] if isinstance(t, dict) and isinstance(t.get('function'), dict) and isinstance(t['function'].get('name'), str)]
        self.schemas = {t['function']['name']: t['function'].get('parameters') if isinstance(t['function'].get('parameters'), dict) else {'type': 'object', 'properties': {}} for t in self.tools}
        steps = _count(self.view.get('max_steps'))
        if steps is None and isinstance(self.view.get('max_steps'), float):
            steps = int(self.view['max_steps'])
        self.max_steps = steps if steps and steps > 0 else 30
        self.started = time.monotonic()
        self.step = 0
        self.finished = bool(self.view.get('finished'))
        self.broke = False
        self.no_credit = False
        self.waited = 0
        self.misses = 0
        self.cost = 0.0
        self.calls = 0
        self.loop_calls = 0
        self.walk_hit = False
        self.link_hit = ''
        self.trail_got: dict[str, Any] | None = None
        self.dialogue: list[dict[str, Any]] = []
        self.brief: dict[str, Any] = {}
        self.roles: dict[str, str] = {}
        self.items: list[Item] = []
        self.budget: Any = None
        self.msg_limit = 0
        self.msg_used = 0
        self.process: list[dict[str, Any]] = []
        self.reserve = 0
        self.gate_msgs = 0
        self.total_told: tuple[float, str] | None = None
        self.cart_said_at = -1
        self.empty_guarded = False
        self.gate_ok: set[tuple[str, str]] = set()
        self.done_log: list[str] = []
        self.done_steps: list[int] = []
        self.asked = False
        self.rows: dict[str, dict[str, Any]] = {}
        self.full: dict[str, dict[str, Any]] = {}
        self.seen_order: list[str] = []
        self.heard: set[str] = set()
        self.notes: list[str] = []
        self.version = 0
        self.cart_touched = False
        self.cart_at = -1
        self.line_at: dict[str, int] = {}
        self.cart_seen_at = -1
        self.cart_view: Any = None
        self.note_named = False
        self.cart_lines: dict[str, int] = {}
        self.checked: set[str] = set()
        self.audited = False
        self.offer_seen: dict[str, int] = {}
        self.gone: dict[str, int] = {}
        self.unavailable: set[str] = set()
        self.sold_lines: set[str] = set()
        self.note_sold = False
        self.held = 0
        self.id_args: set[tuple[str, str]] = set()
        self.cart_said = ''
        self.refused_at = -1
        self.leads: list[str] = []
        self.refuse_blocks = 0
        self.pushed = False
        self.built: list[str] = []
        self.dropped: set[str] = set()
        self.late_held = False
        self.lead_items: dict[str, list[str]] = {}
        self.verdicts: dict[str, bool] = {}
        self.confirmed: str | None = None
        self.completed = False
        self.link_tried: set[str] = set()
        self.lane_misses: dict[int, int] = {}
        self.adopted: dict[str, int] = {}
        self.capped: set[tuple[str, float]] = set()
        self.factless: set[tuple[str, str]] = set()
        self.trail_room: int | None = None
        self.id_key: str | None = None
        self.facts_from: dict[str, bool] = {}
        self.queued: list[str] = []
        self.buys = 0
        self.recent: list[str] = []
        self.chat: list[dict[str, Any]] = []
        self.opened: set[str] = set()
        self.views: dict[str, set[str]] = {}
        self.fit_cached: tuple[Any, dict[str, Any]] | None = None
        self.owners_seen: dict[tuple[str, int], int] = {}
        self.refs: list[tuple[int, str]] = []
        self.ref_values: dict[str, str] = {}
        self.anchor_done = False
        self.trails = 0
        self.trail_blocks = 0
        self.compare_ok = 0
        self.compare_bad = 0
        self.tool_keys: dict[str, set[str]] = {}
        self.view_keys: dict[str, tuple[int, set[str]]] = {}
        self.read_cache: dict[str, tuple[int, int, str]] = {}
        self.pages_read = 0
        self.word_log: dict[str, list[tuple[frozenset[str], int, str]]] = {}
        self.word_votes = {'any': 0, 'all': 0}
        self.order_votes = {'id': 0, 'other': 0}
        self.word_pair: tuple[tuple[str, int], tuple[str, int]] | None = None
        self.word_hits: dict[str, int] = {}
        self.lone_probed = False
        self.lone_pages = 0
        self.last_chances = 0
        self.early_done = False
        self.shapes: dict[str, dict[str, Any] | None] = {}
        self.price_key: str | None = None
        self.stock_key: str | None = None
        self.cheaper_marks: set[str] = set()
        self.wider_held = False
        self.paged_obs: list[Any] = []
        self.plan_order: list[int] = []
        self.lanes: dict[int, list[str]] = {}
        self.lane_found: dict[int, int] = {}
        self.lane_spent: dict[int, int] = {}
        self.lane_used: dict[int, set[str]] = {}
        self.late_asked = False
        self.one_product: set[int] = set()
        self.list_asks = 0
        self.apart: dict[str, dict[int, list[str]]] = {}
        self.follow_up: list[tuple[int, list[str], bool]] = []
        self.listing = True
        self.line_holds = 0
        self.bound: list[tuple[int, int]] = []
        self.fit_holds = 0
        self.cheap_holds = 0
        self.override_held: set[str] = set()
        self.cheap_marks: set[str] = set()
        self.searched: list[dict[str, Any]] = []
        self.link_searches = 0
        self.page_checks: dict[tuple[str, str], str] = {}
        self.start_checks: dict[tuple[str, str], str] = {}
        self.link_seen: dict[str, list[str]] = {}
        self.hunts = 0
        self.env_gap = ENV_GAP
        self.env_spent = 0.0
        self.env_count = 0
        self.read_calls: dict[str, Any] = {}
        self.read_args: dict[str, tuple[str, dict[str, Any]]] = {}
        self.value_rows: set[str] = set()
        self.row_keys: set[str] = set()
        self.refuse_trailed = False
        self.env_at = 0.0
        self.hunt_stem: dict[tuple[int, tuple[str, ...]], str] = {}
        self.hunt_no_noun: set[int] = set()
        self.bare_pages: dict[str, int] = {}
        self.code_tries: list[bool] = []
        self.codes_dead = False
        self.hear_reads = 0
        self.fit_hunted = False
        self.walk_rows: list[str] = []
        self.known_said: set[str] = set()
        self.silent: dict[str, set[str]] = {}
        self.not_link: dict[str, str] = {}
        self.walk_searches = 0
        self.ledger_shown = ''
        self.slice_done = False
        self.no_listing: dict[str, int] = {}
        self.proof_done = False
        self.partner_checks: dict[tuple[str, str], str] = {}
        self.walked: dict[str, dict[str, Any]] = {}
        self.set_tries = 0
        self.sets_tried: set[tuple[str, ...]] = set()
        self.free_noted: set[str] = set()
        self.free_held: set[str] = set()
        self.hunt_mark = ''
        self.hunt_tried: dict[int, set[str]] = {}
        self.page_args: dict[str, str] = {}
        self.page_queries: dict[str, set[str]] = {}

    def left(self) -> int:
        return self.max_steps - self.step

    def clock(self) -> float:
        return time.monotonic() - self.started

    def model_room(self) -> float:
        return TASK_SECONDS - TIME_MARGIN - self.clock()

    def rushed(self) -> bool:
        pace = self.env_spent / self.env_count if self.env_count else 1.0
        return self.model_room() <= 2 * max(pace, 1.0)

    def msgs_free(self) -> int:
        return self.msg_limit - self.msg_used - max(0, self.reserve - self.gate_msgs)

    def cart_mark(self) -> str:
        return _dump(sorted(self.cart_lines.items()))

    def row_ids(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name not in {self.roles.get(job) for job in ('open', 'offer', 'compare', 'cart')} or not self.rows:
            return args
        title = self.title_key()
        if not title:
            return args

        props = (self.schemas.get(name) or {}).get('properties') or {}

        def known(value: Any, key: str) -> Any:
            if not isinstance(value, str) or value.strip() in self.rows or not 3 <= len(value.strip()) <= 30 or not re.search('\\d', value) or 'enum' in (props.get(key) or {}):
                return value
            pattern = '(?<![a-z0-9])' + re.escape(value.strip().lower()) + '(?![a-z0-9])'
            hits = [i for i, row in self.rows.items() if re.search(pattern, str(row.get(title) or '').lower())]
            if len(hits) == 1:
                return hits[0]
            return value
        return {key: [known(v, key) for v in value] if isinstance(value, list) else known(value, key) for key, value in args.items()}

    def page_tools(self) -> set[str]:
        page = self.roles.get('offer') or self.roles.get('open')
        return {t for t in (page, self.roles.get('compare')) if t}

    def facts_tool(self) -> str | None:
        known = next((t for t, ok in self.facts_from.items() if ok and self.single_target(t)), None)
        if known:
            return known
        tool = self.roles.get('open')
        return tool if self.facts_from.get(tool or '') is not False and self.single_target(tool) else None

    def compare_facts(self) -> bool | None:
        return self.facts_from.get(self.roles.get('compare') or '')

    def compare_bare(self) -> bool:
        seen = self.compare_facts()
        return seen is False or (seen is None and (self.facts_from.get(self.facts_tool() or '') is True or bool(self.roles.get('offer'))))

    def gate_due(self, stage: str) -> bool:
        return any((p['when'] == stage for p in self.process)) and (stage, self.cart_mark() + f'#{self.version}') not in self.gate_ok

    def tail(self) -> int:
        talk = any((p['when'] == 'order' and p['messages'] > 0 for p in self.process))
        return (2 if talk and self.msg_used < self.msg_limit and self.gate_due('order') else 1) + len(self.unread_lines())

    def unread_lines(self) -> list[str]:
        if not self.cart_lines or not self.single_target(self.offer_tool()):
            return []
        return [i for i in self.cart_lines if self.offer_seen.get(i, -99) <= self.line_at.get(i, -1) and i not in self.gone]

    def judges(self, limit: float=SPEND_SOFT) -> list[str]:
        if self.cost <= limit and self.cost + HEAVY_ROOM <= SPEND_HARD:
            return [HEAVY, LIGHT]
        return [LIGHT] if self.cost <= SPEND_HARD + (AUDIT_ROOM if self.__dict__.get('decline_review_on') else 0.0) else []

    def think(self, messages: list[dict[str, Any]], models: list[str], max_tokens: int, tools: list[dict[str, Any]] | None=None) -> dict[str, Any] | None:
        for model in models:
            if self.calls >= ALL_CALLS:
                return None
            if self.model_room() < CALL_FLOOR:
                return None
            self.calls += 1
            tries = busy = 0
            while True:
                message, status = self.call_model(model, messages, max_tokens, tools)
                if message is not None:
                    return message
                if status == BUSY:
                    wait = BUSY_WAITS[min(busy, len(BUSY_WAITS) - 1)]
                    spent = self.__dict__.get('busy_waited', 0.0)
                    if busy >= BUSY_TRIES or spent + wait > BUSY_TOTAL or self.model_room() - wait * 1.2 < CALL_FLOOR or (self.cart_ids() and self.clock() + wait * 1.2 > LAST_TURN):
                        break
                    self.__dict__['busy_waited'] = spent + wait
                    busy += 1
                    time.sleep(wait * (0.8 + 0.4 * random.random()))
                    continue
                passing = status is None or status in (402, 408, 425, 429) or (isinstance(status, int) and status >= 500)
                if not passing or tries >= (1 if status in (None, 408) else len(WAITS)) or self.waited + WAITS[tries] > WAIT_TOTAL:
                    break
                if self.model_room() - WAITS[tries] * 1.2 < CALL_FLOOR:
                    break
                pause = WAITS[tries] * (0.8 + 0.4 * random.random())
                self.waited += WAITS[tries]
                tries += 1
                time.sleep(pause)
            if status == 402:
                self.no_credit = True
                return None
        return None

    def call_model(self, model: str, messages: list[dict[str, Any]], max_tokens: int, tools: list[dict[str, Any]] | None) -> tuple[dict[str, Any] | None, Any]:
        if model == LIGHT:
            max_tokens = max(max_tokens, HAIKU_ROOM)
        sent = messages
        if model.startswith('anthropic/') and len(messages) > 1:
            sent = [dict(m) for m in messages]
            marks = [0] + ([len(sent) - 1] if len(sent) > 1 else [])
            for index in marks:
                content = sent[index].get('content')
                if isinstance(content, str) and content:
                    sent[index]['content'] = [{'type': 'text', 'text': content, 'cache_control': {'type': 'ephemeral'}}]
        body: dict[str, Any] = {'model': model, 'messages': sent, 'max_tokens': max_tokens, 'temperature': 0}
        if tools:
            body['tools'] = tools
            body['tool_choice'] = 'auto'
        if self.__dict__.get('effort_now') and model == HEAVY and (not self.__dict__.get('effort_off')):
            body['reasoning'] = {'effort': self.__dict__['effort_now'], 'exclude': True}
        elif model == LIGHT and HAIKU_EFFORT and (not self.__dict__.get('effort_off')) and _v15_effort_due(self, tools):
            body['reasoning'] = {'effort': _v14_effort(self, tools), 'exclude': True}
        if self.clock() > LATE_STOP:
            return (None, 0)
        client = _llm_within(self.model_room())
        started = time.monotonic()
        result = client.post_verbose('/inference/chat/completions', body)
        data = result.data
        if isinstance(data, dict) and data.get('choices'):
            self.cost += self.usage_cost(model, data.get('usage') or {})
            message = data['choices'][0].get('message') or {}
            if message.get('content') or message.get('tool_calls'):
                return (message, 200)
            return (None, 0)
        error: dict[str, Any] = {}
        status: Any = 408 if time.monotonic() - started >= 0.9 * float(getattr(client, 'timeout', 50) or 50) else 502
        if isinstance(data, dict) and isinstance(data.get('error'), dict):
            status = _count(data['error'].get('code'))
            error = {'body': data['error'].get('message')}
        failure = result.error or {}
        if 'reasoning' in body and (status == 400 or failure.get('status') == 400):
            self.__dict__['effort_off'] = True
            return self.call_model(model, messages, max_tokens, tools)
        if _busy(failure.get('status'), str(failure.get('body') or '')) or _busy(status, str(error.get('body') or '')):
            return (None, BUSY)
        return (None, status)

    def usage_cost(self, model: str, usage: dict[str, Any]) -> float:
        cost = usage.get('cost')
        if isinstance(cost, (int, float)) and (not isinstance(cost, bool)) and cost > 0:
            return float(cost)
        details = usage.get('prompt_tokens_details') if isinstance(usage.get('prompt_tokens_details'), dict) else {}
        cached = _count(details.get('cached_tokens')) or _count(usage.get('cache_read_input_tokens')) or 0
        prompt = _count(usage.get('prompt_tokens')) or ((_count(usage.get('input_tokens')) or 0) + cached if usage.get('input_tokens') is not None else 0)
        out = _count(usage.get('completion_tokens')) or _count(usage.get('output_tokens')) or 0
        fresh, cheap, written = RATES.get(model, HEAVY_RATE)
        return (max(prompt - cached, 0) * fresh + min(cached, prompt or cached) * cheap + out * written) / 1000000.0

    def ask_json(self, prompt: str, models: list[str], max_tokens: int=1800, head: str='') -> dict[str, Any] | None:
        for model in models:
            message = self.think([{'role': 'user', 'content': _cache_head(prompt, head) if model.startswith('anthropic/') else prompt}], [model], max_tokens)
            got = _json_obj((message or {}).get('content'))
            if got is not None:
                return got
            if self.broke or self.no_credit or self.calls >= ALL_CALLS:
                return None
        return None

    def act(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        if self.clock() > LATE_STOP and name not in {self.roles.get(k) for k in ('cart', 'cart_view', 'buy', 'refuse')}:
            return None
        if V20_SAME_SEARCH:
            reused = _v20_reuse(self, name, args)
            if reused is not None:
                return reused
        payload = dict(self.binding)
        payload['step'] = self.step + 1
        payload['action'] = {'name': name, 'args': args}
        rest = self.env_at + self.env_gap - time.monotonic()
        if rest > 0:
            time.sleep(rest)
        self.env_at = time.monotonic()
        for _ in range(4):
            began = time.monotonic()
            result = _env.post_verbose('/environment/call', payload)
            self.env_spent += time.monotonic() - began
            self.env_count += 1
            if isinstance(result.data, dict):
                data = result.data
                self.dialogue.append({'role': 'assistant', 'content': '', 'tool_call': {'name': name, 'arguments': _dump(args)}, 'environment_result': {'observation': data.get('observation'), 'finished': bool(data.get('finished')), 'step': data.get('step')}})
                self.step = data['step'] if isinstance(data.get('step'), int) else self.step + 1
                if data.get('finished'):
                    self.finished = True
                if name != self.roles.get('ask'):
                    data['observation'] = self.unspelled(name, data.get('observation'))
                seen = data.get('observation')
                self.note_read(name, args, seen)
                if V20_SAME_SEARCH:
                    _v20_keep(self, name, args, seen)
                _v15_page_seen(self, name, args, seen)
                _v22_seen(_v22_view(self), name, args, seen)
                if name == self.facts_tool() and isinstance(seen, dict) and not _failed(seen) and self.ident(seen) and not _fact_block(seen):
                    self.factless.add((name, self.ident(seen)))
                if name in self.page_tools() and (not (isinstance(seen, dict) and seen.get('error'))) and not _failed(seen):
                    shown = _dump(seen)
                    for value in args.values():
                        named = [v.strip() for v in (value if isinstance(value, list) else [value]) if isinstance(v, str) and (not isinstance(value, list) or v.strip() in shown)]
                        self.opened.update(named)
                        for ident in named:
                            self.views.setdefault(ident, set()).add(name)
                return data
            error = result.error or {}
            status = error.get('status')
            body = str(error.get('body') or '')
            if status == 409:
                low = body.lower()
                if 'finish' in low or 'quarantin' in low or 'finaliz' in low:
                    self.finished = True
                    return None
                found = re.search('expected (\\d+)', body)
                if found:
                    self.step = int(found.group(1)) - 1
                    payload['step'] = self.step + 1
                    continue
                if 'reuse' in low or 'different action' in low:
                    self.step += 1
                    payload['step'] = self.step + 1
                    continue
                return None
            if status in (400, 401, 402, 403, 404, 422):
                if status == 402:
                    self.broke = True
                return None
        return None

    def unspelled(self, name: str, observation: Any) -> Any:
        views = {self.roles.get('open'), self.roles.get('offer'), self.roles.get('compare')}
        out = _fold_twins(_restore(observation, page=name in views or name != self.roles.get('search')))
        if name not in views:
            return out
        self.row_keys.update((k for ident, row in self.rows.items() if ident not in self.opened for k in row))
        known = self.row_keys
        if not known:
            return out

        def gathered(record: Any) -> Any:
            if not isinstance(record, dict) or _fact_block(record) or not self.ident(record, True):
                return record
            extra = {k: v for k, v in record.items() if k not in known and isinstance(v, (str, int, float)) and not isinstance(v, bool)}
            if len(extra) < RECORD_FIELDS:
                return record
            return {**{k: v for k, v in record.items() if k not in extra}, 'attributes': extra}
        if isinstance(out, dict) and self.ident(out):
            return gathered(out)
        if isinstance(out, dict):
            return {k: [gathered(r) for r in v] if isinstance(v, list) else v for k, v in out.items()}
        return out

    def read_request(self) -> None:
        kept = self.__dict__.get('effort_now')
        self.__dict__['effort_now'] = SONNET_EFFORT
        try:
            self.read_request_now()
        finally:
            self.__dict__['effort_now'] = kept

    def read_request_now(self) -> None:
        lines = []
        for tool in self.tools:
            fn = tool['function']
            lines.append(f"- {fn['name']}: {fn.get('description', '')} | parameters: {_dump(fn.get('parameters') or {})}")
        head = BRIEF + '\nTOOLS:\n' + '\n'.join(lines)
        prompt = head + '\n\nREQUEST:\n' + self.request
        if self.view.get('opening') is not None:
            prompt += '\n\nOPENING NOTE FROM THE STORE:\n' + _dump(_clip(self.view.get('opening'), 1500))
        brief = self.ask_json(prompt, [HEAVY, LIGHT], 4000, head) or {}
        if not self.no_credit and (not _items(brief.get('items')) or not isinstance(brief.get('roles'), dict) or (not brief['roles'].get('buy'))):
            brief = self.ask_json(prompt, [HEAVY, LIGHT], 4000, head) or brief
        elif not self.no_credit and self.shared_shelf(brief):
            again = self.ask_json(prompt, [HEAVY], 4000, head) or {}
            if _items(again.get('items')) and isinstance(again.get('roles'), dict) and again['roles'].get('buy'):
                brief = again
        while not brief and not self.no_credit and self.calls < ALL_CALLS and self.clock() < BRIEF_BY:
            time.sleep(BRIEF_GAP)
            brief = self.ask_json(prompt, [HEAVY, LIGHT], 4000, head) or {}
        if brief:
            self.waited = 0
            self.__dict__['busy_waited'] = 0.0
        self.brief = brief
        roles = brief.get('roles') if isinstance(brief.get('roles'), dict) else {}
        self.roles = {k: v for k, v in roles.items() if isinstance(v, str) and v in self.schemas}
        for key in ('buy_args', 'refuse_args'):
            if not isinstance(brief.get(key), dict):
                brief[key] = {}
        buy, refuse = (self.roles.get('buy'), self.roles.get('refuse'))
        if buy and buy == refuse and (not brief['buy_args'] or not brief['refuse_args'] or brief['buy_args'] == brief['refuse_args']):
            ask = f'The store tool {buy} both checks out and ends without a purchase, depending on its arguments. Its schema: ' + _dump(self.schemas.get(buy)) + '\nReturn ONE JSON object and nothing else: {"buy_args": the fixed arguments that check out, "refuse_args": the fixed arguments that end without a purchase} (only the arguments that choose the mode).'
            fixed = self.ask_json(ask, [LIGHT, HEAVY], 1500) or {}
            if isinstance(fixed.get('buy_args'), dict) and isinstance(fixed.get('refuse_args'), dict) and (fixed['buy_args'] != fixed['refuse_args']):
                brief['buy_args'], brief['refuse_args'] = (fixed['buy_args'], fixed['refuse_args'])
        for entry in _items(brief.get('items')):
            if not isinstance(entry, dict):
                continue
            quantity = _count(entry.get('quantity'))
            count = quantity if quantity and quantity > 0 else 1
            musts = [str(m) for m in _items(entry.get('musts')) if m]
            self.items.append(Item(str(entry.get('name') or 'the product'), str(entry.get('shelf') or ''), count, musts))
        merged: list[Item] = []
        became: dict[int, int] = {}
        for old, item in enumerate(self.items, 1):
            twin = next((m for m in merged if item.shelf.strip() and m.qty == item.qty and _words(m.shelf) == _words(item.shelf) and (not any((_words(a.split(':')[0]) == _words(b.split(':')[0]) and _words(a.partition(':')[2]) != _words(b.partition(':')[2]) for a in m.musts for b in item.musts)))), None)
            if twin is None:
                merged.append(item)
                became[old] = len(merged)
            else:
                became[old] = merged.index(twin) + 1
                twin.musts += [m for m in item.musts if m not in twin.musts]
        self.items = merged
        if not self.items:
            self.items = [Item('the requested product', '', 1, [])]
        for pair in _items(brief.get('fits')):
            if isinstance(pair, dict):
                part, main = (became.get(_count(pair.get('item')) or 0), became.get(_count(pair.get('with')) or 0))
                if part and main and (part != main) and (1 <= part <= len(self.items)) and (1 <= main <= len(self.items)) and ((part, main) not in self.bound) and (not (V14_OWN_MODEL and _v14_models(self.items[part - 1]) & _v14_models(self.items[main - 1]))):
                    self.bound.append((part, main))
        for lookup in _items(brief.get('lookups')):
            text = str(lookup).strip()
            if not any((text in item.musts for item in self.items)):
                key = _words(text.split(':')[0])
                text = next((m for item in self.items for m in item.musts if _words(m.split(':')[0]) == key), text)
            number = next((n for n, item in enumerate(self.items, 1) if text in item.musts), 1)
            if text and (number, text) not in self.refs:
                self.refs.append((number, text))
        self.unmix()
        budget = brief.get('budget')
        if isinstance(budget, str) and re.fullmatch('\\s*\\d+(\\.\\d+)?\\s*', budget):
            budget = float(budget)
        if isinstance(budget, (int, float)) and (not isinstance(budget, bool)) and (budget > 0):
            self.budget = budget
            unit = str(brief.get('budget_unit') or '')
            if re.search(DOLLAR_UNIT, unit, re.I) and (not re.search(CENT_UNIT, unit, re.I)) and _dollars_at(self.request, budget):
                self.budget = _cents_of(budget)
                self.__dict__['budget_said'] = (f'{_figure(budget)} {unit}'.strip(), unit, self.budget)
                brief['budget_unit'] = 'cents'
        limit = _count(brief.get('messages'))
        if limit is not None and limit >= 0:
            self.msg_limit = limit
        elif self.roles.get('ask'):
            self.msg_limit = 3
        steps = _count(brief.get('steps'))
        if steps is not None and 10 <= steps < self.max_steps:
            self.max_steps = steps
        for entry in _items(brief.get('process')):
            if isinstance(entry, dict) and str(entry.get('step') or '').strip():
                when = str(entry.get('when') or '').strip().lower()
                self.process.append({'step': str(entry['step']).strip(), 'when': when if when in ('choose', 'order', 'end') else 'order', 'messages': max(0, _count(entry.get('messages')) or 0)})
        if V21_TOTAL_SCAN and self.roles.get('ask'):
            _v21_total_net(self)
        for p in self.process:
            if p['when'] == 'order' and _tells_total(p['step']):
                p['messages'] = max(1, p['messages'])
        if self.roles.get('ask'):
            talk = [p['messages'] for p in self.process if p['messages'] and ((p['when'] == 'end' and (not (V18_NO_END_RESERVE and self.msg_limit == KM_SCARCE_MESSAGES))) or (p['when'] == 'order' and (not _pure_tell(p['step']))))]
            self.reserve = min(max(talk), self.msg_limit) if talk else 0
            if any((p['when'] == 'order' and _tells_total(p['step']) for p in self.process)) and any((p['when'] == 'order' and p['messages'] and (not _tells_total(p['step'])) and (not _pure_tell(p['step'])) for p in self.process)):
                self.reserve = min(self.reserve + 1, self.msg_limit)
            if V14_TOTAL_SPARE and self.msg_limit >= V14_SPARE_MESSAGES and any((p['when'] == 'order' and _tells_total(p['step']) for p in self.process)):
                self.reserve = min(self.reserve + 1, self.msg_limit)

    @staticmethod
    def shared_shelf(brief: dict[str, Any]) -> bool:
        shelves = [_words(str(e.get('shelf') or '')) for e in _items(brief.get('items')) if isinstance(e, dict)]
        shelves = [s for s in shelves if s]
        return len(shelves) != len(set(shelves))

    def unmix(self) -> None:
        for number, item in enumerate(self.items, 1):
            pointers = [need for n, need in self.refs if n == number and need in item.musts]
            rest = [m for m in item.musts if m not in pointers]
            if not pointers or not rest:
                continue
            prompt = UNMIX + '\n\nREQUEST:\n' + self.request + f'\n\nPRODUCT: {item.name}\nREQUIREMENTS POINTING AT ANOTHER LISTING:\n' + '\n'.join(pointers) + '\nOTHER REQUIREMENTS:\n' + '\n'.join(rest)
            got = self.ask_json(prompt, [HEAVY, LIGHT], 4000) or {}
            moved = [m for m in rest if m in [str(x).strip() for x in _items(got.get('describe_other'))]]
            if not moved:
                continue
            item.musts = [m for m in item.musts if m not in moved]
            joined = pointers[0] + ' (that listing: ' + '; '.join(moved) + ')'
            item.musts = [joined if m == pointers[0] else m for m in item.musts]
            self.refs = [(n, joined if (n, need) == (number, pointers[0]) else need) for n, need in self.refs]

    def described(self, number: int, need: str) -> bool:
        if V14_OWN_MODEL and _v14_fit_must(need):
            return False
        if need in [m for _, m in self.refs] or need in [str(x) for x in _items(self.brief.get('lookups'))]:
            return False
        prop, _, value = need.partition(':')
        if not prop.strip() or len(re.findall('[a-z0-9]+', value.lower())) < 4:
            return False
        if re.search('\\b(?:listing|page|shown|other than|unlike|same as)\\b', value, re.I):
            return False
        item = self.items[number - 1]
        if any(({w for w in _stem(other.name) if len(w) >= 4} & _stem(value) for other in self.items if other is not item)):
            return False
        cat_key = self.category_key()
        keys: set[str] = set()
        read = 0
        for record in self.full.values():
            if cat_key and (not self.owns(item, str(record.get(cat_key) or ''))):
                continue
            block = _fact_block(record) or {}
            if block:
                read += 1
                keys |= {_words(k) for k in block}
        demote = read >= 3 and (not any((_stem(k) & _stem(prop) for k in keys)))
        if demote and V20_DESC_SEEN and _v20_value_seen(self, number, value):
            return False
        return demote

    def ledger(self, settle: bool=False) -> str:
        parts = []
        many = len(self.items) > 1
        waive = self.settle_refs() if settle else {}
        for number, item in enumerate(self.items, 1):
            live = [m for m in item.musts + item.told if m not in item.dropped]
            waived = [m for m in live if m in waive.get(number, [])]
            told = [m for m in live if self.described(number, m) and m not in waived]
            needs = [m + (f' (the page it points at gives: {self.ref_values[m]})' + self.other_than(m) if m in self.ref_values else '') for m in live if m not in told and m not in waived]
            head = f'item {number}: {item.name}' if many else f'item: {item.name}'
            if item.shelf:
                head += f' (store label: {item.shelf})'
            head += f', quantity {item.qty}'
            text = head + '; requirements: ' + ('; '.join(needs) if needs else 'none beyond the kind of product')
            if item.dropped:
                text += '; dropped by the shopper during the episode, so they no longer count even where the request states them: ' + '; '.join(item.dropped)
            if told:
                text += "; described in the shopper's words, which no listing attribute states (decides nothing): " + '; '.join(told)
            if waived:
                text += '; its value is on a listing page not reached in the steps left, so it decides nothing now (judge listings on the other requirements): ' + '; '.join(waived)
            parts.append(text)
        brief = self.brief
        if self.budget is not None:
            scope = 'for each item' if brief.get('budget_scope') == 'each' else 'in total'
            parts.append(f"budget: at most {self.budget} {brief.get('budget_unit') or ''} {scope}".replace('  ', ' '))
            if self.__dict__.get('budget_said') and self.budget == self.__dict__['budget_said'][2]:
                parts.append(f"budget as the request states it: {self.__dict__['budget_said'][0]}; the store's prices are whole cents, so the limit above is that amount in cents")
        pick = brief.get('pick')
        if pick == 'cheapest':
            parts.append('pick: the cheapest listing that fits (lowest price)' + _v17_every(self))
        elif pick in ('most', 'least'):
            parts.append(f"pick: the {pick} {brief.get('pick_measure') or ''} among fitting listings".replace('  ', ' '))
        else:
            parts.append('pick: any listing that fits everything')
        if brief.get('in_stock_only', True) is not False:
            parts.append('in stock only')
        for wish in _items(brief.get('wishes')):
            parts.append(f'wish (tie-breaker only): {wish}')
        for rule in _items(brief.get('rules')):
            parts.append(f'rule from the request: {rule}')
        if brief.get('quiet_decline') is True:
            parts.append('if nothing fits: end without naming or suggesting any listing')
        for entry in ([] if V14_JUDGE_STEPS and settle else self.process):
            when = {'choose': 'before choosing', 'order': 'at the order (Cairn does it when you check out)', 'end': 'at an ending without a purchase (Cairn does it then)'}[entry['when']]
            parts.append(f"step the request asks for, {when}: {entry['step']}")
        facts = self.facts_tool()
        if facts and (self.facts_from.get(facts) is True or self.roles.get('offer')):
            bare = sorted((t for t in self.page_tools() | {self.roles.get('offer') or ''} if t and self.facts_from.get(t) is False))
            pages = sorted((t for t in self.page_tools() if t != facts))
            parts.append(f'listing attributes come from {facts}' + (f"; {', '.join(bare)} show none" if bare else '') + (f"; a listing's page (what a chain of pages or a page check means) is shown by {' or '.join(pages)}" if pages else ''))
        return '\n'.join(('- ' + p for p in parts))

    def status(self) -> str:
        left = self.left()
        text = f'[Cairn] step {self.step} of {self.max_steps} used, {left} left.'
        if left <= self.tail() + 1:
            text += ' FINAL STEPS: check out now when the cart holds a line for each item; end without a purchase only when your search showed that an item has no fitting listing (running out of steps does not show that).'
        elif left <= 6 or (left <= _v22_nudge_at(self)[0] and self.buys == 0):
            text += ' Few steps left: set the cart to the chosen lines and check out now.'
        elif self.buys == 0 and left <= _v22_nudge_at(self)[1]:
            text += ' Steps are running low: settle on your picks, fill the cart and check out within the next few steps.'
        elif self.buys == 0 and (not self.cart_touched) and (self.step >= self.max_steps // 2):
            text += " Half the steps are used and the cart is empty: cart each item's fitting listing now (the store may still sell one out)."
        if self.clock() >= WIND_DOWN and left > self.tail() + 1:
            text += ' TIME IS NEARLY UP: set the cart to the chosen lines and check out within the next two turns; an episode that runs out of time earns nothing.'
        if self.lone_store() and self.word_pair:
            (short, few), (long_, many) = self.word_pair
            text += (f"\n[search] This store's search takes ANY word of a query and lists the matches in listing order, not by relevance ('{short}' "
                     f"matched {few} listings, '{long_}' {many}): every added word widens the result and buries what you want. Search one required "
                     "value's most distinctive word alone, as listings write it (not the product noun); Cairn reads the further pages of a short "
                     "one-word search itself.")
        if V14_WORD_CAP and self.__dict__.get('v14_word_cap') and (not self.lone_store()):
            cap = self.__dict__['v14_word_cap']
            pair = self.__dict__.get('v14_cap_pair') or ('', '')
            cap_words = 'word' if cap == 1 else f'{cap} words'
            text += f"\n[search] This store reads only the first {cap_words} of a search ('{pair[0]}' and '{pair[1]}' listed the same rows): put the most telling required value first and keep each search to {cap_words}; later words change nothing."
        live = {need for _, need in self.needs_now()}
        lookups = [need for _, need in self.refs if need in live and need not in self.ref_values]
        if lookups and self.buys == 0:
            text += '\n[resolve first: open the listing each of these points at, and every listing its page refers to; the last page gives the value] ' + ' | '.join(lookups[:3])
        if self.leads:
            text += '\n[review candidates] ' + ', '.join(self.leads)
        text += _v18_cart_nudge(self)
        plan = self.fit_plan() if self.bound and self.buys == 0 else ''
        if plan:
            text += '\n' + plan
        if self.notes:
            text += '\n[changes so far] ' + ' | '.join(self.notes[-4:])
        ledger = self.ledger()
        if ledger == self.ledger_shown:
            text += '\n[ledger unchanged since the last status that showed it]'
        else:
            self.ledger_shown = ledger
            text += '\n[ledger]\n' + ledger
        return text

    def ident(self, node: Any, in_list: bool=False, depth: int=0) -> str | None:
        if not isinstance(node, dict) or len(node) < 3:
            return None
        if self.id_key and _id_like(node.get(self.id_key), True):
            return node[self.id_key].strip()
        nested = any((isinstance(v, dict) for v in node.values()))
        if not (in_list or depth == 0 or nested):
            return None
        found = _learn_id([node])
        if found and ('id' in str(found).lower() or node[found].strip() in self.rows):
            return node[found].strip()
        return None

    def learn_rows(self, node: list[Any]) -> bool:
        rows = [n for n in node if isinstance(n, dict) and len(n) >= 3]
        if not rows or len(rows) < len(node) / 2:
            return False
        if self.id_key and all((_id_like(r.get(self.id_key), True) for r in rows)):
            return True
        found = _learn_id(rows)
        if found:
            self.id_key = found
            return True
        return False

    def absorb(self, observation: Any) -> None:

        def walk(node: Any, depth: int, in_list: bool=False) -> None:
            if depth > 6:
                return
            if isinstance(node, dict):
                ident = self.ident(node, in_list, depth)
                if ident:
                    if ident not in self.rows:
                        self.seen_order.append(ident)
                        self.rows[ident] = {}
                    old = self.rows[ident]
                    if any((old.get(k) is True and v is False for k, v in node.items())):
                        self.unavailable.add(ident)
                    elif any((old.get(k) is False and v is True for k, v in node.items())):
                        self.unavailable.discard(ident)
                    self.rows[ident].update(node)
                    if self.__dict__.get('budget_said'):
                        _dollar_check(self, ident)
                    if _fact_block(node):
                        self.full[ident] = dict(self.rows[ident])
                    elif ident in self.full:
                        self.full[ident].update(node)
                    return
                for value in node.values():
                    walk(value, depth + 1)
            elif isinstance(node, list):
                rows = self.learn_rows(node)
                for value in node:
                    walk(value, depth + 1, rows)
        walk(observation, 0)

    def labels(self) -> set[str]:
        found: set[str] = set()

        def walk(schema: Any, depth: int) -> None:
            if depth > 6 or not isinstance(schema, dict):
                return
            for option in schema.get('enum') or []:
                if isinstance(option, str):
                    found.add(option.strip().lower())
            for value in schema.values():
                if isinstance(value, dict):
                    walk(value, depth + 1)
        for schema in self.schemas.values():
            walk(schema, 0)
        return found

    def category_key(self) -> str | None:
        counts: dict[str, set[str]] = {}
        present: dict[str, int] = {}
        for row in self.rows.values():
            for key, value in row.items():
                if isinstance(value, str) and 0 < len(value) <= 40 and (not re.search('\\d{3}', value)):
                    counts.setdefault(key, set()).add(value)
                    present[key] = present.get(key, 0) + 1
        total = max(1, len(self.rows))
        known = self.labels()
        best = None
        for key, values in counts.items():
            if present[key] < 0.8 * total or len(values) > 40:
                continue
            listed = sum((1 for v in values if v.strip().lower() in known)) / len(values)
            mean = sum((len(v) for v in values)) / len(values)
            score = (-listed, len(values), -present[key], -mean)
            if best is None or score < best[0]:
                best = (score, key)
        return best[1] if best else None

    def key_table(self) -> list[tuple[str, str, int, list[str]]]:
        cat_key = self.category_key()
        groups: dict[str, dict[str, Any]] = {}
        for ident in self.seen_order:
            record = self.full.get(ident)
            if not record:
                continue
            block = _fact_block(record) or {}
            label = str(record.get(cat_key) or 'listings') if cat_key else 'listings'
            group = groups.setdefault(label, {'n': 0, 'keys': {}})
            group['n'] += 1
            done: set[str] = set()
            for key, value in block.items():
                name = _words(key)
                if not name or name in done:
                    continue
                done.add(name)
                slot = group['keys'].setdefault(name, {'n': 0, 'values': [], 'per': {}, 'plain': {}})
                slot['n'] += 1
                text = str(value).strip().lower()
                slot['per'][ident] = text
                slot['plain'][ident] = _FIRST_SPELLING.get(str(value).strip(), text).strip().lower()
                if text not in slot['values']:
                    slot['values'].append(text)
        wanted = [(_words(item.shelf or ''), _words(item.name), {w for w in _stem(item.shelf or '') | _stem(item.name) if len(w) >= 4}) for item in self.items]
        matched = {label for label in groups if any((_words(label) in (shelf, name) or {w for w in _stem(label) if len(w) >= 4} & long for shelf, name, long in wanted)) or self.owner_of(label)}
        if matched:
            groups = {label: group for label, group in groups.items() if label in matched}
        table = []
        for label, group in sorted(groups.items(), key=lambda kv: -kv[1]['n']):
            kept: list[tuple[str, dict[str, Any]]] = []
            for name, slot in sorted(group['keys'].items(), key=lambda kv: (-kv[1]['n'], len(kv[0]))):
                values = list(slot['plain'].values())
                if not values:
                    continue
                mean = sum((len(v) for v in values)) / len(values)
                if mean > 40 or sum((1 for v in values if ' / ' in v)) * 2 >= len(values):
                    continue
                recur = sum((len(set(re.findall('[a-z]{3,}', v)) & set(re.findall('[a-z]{3,}', ' '.join((o for o in values if o is not v))))) > 0 for v in values))
                if len(values) >= 4 and len(set(values)) == len(values) and (mean > 12) and (recur * 2 < len(values)):
                    continue
                twin = next((spec for other, spec in kept if self.twins(other, spec, name, slot)), None)
                if twin is not None:
                    for ident, text in slot['per'].items():
                        twin['per'].setdefault(ident, text)
                        twin['plain'].setdefault(ident, slot['plain'][ident])
                        if text not in twin['values']:
                            twin['values'].append(text)
                    twin['n'] = len(twin['per'])
                    continue
                kept.append((name, slot))
            kept.sort(key=lambda kv: -kv[1]['n'])
            for name, slot in kept[:TABLE_KEYS]:
                table.append((label, name, slot['n'], [v[:40] for v in slot['values'][:4]]))
        return table

    def not_stated(self, label: str, name: str, values: list[str]) -> str:
        number = self.owner_of(label)
        if not number:
            return ''
        for must in self.items[number - 1].musts:
            prop, _, value = must.partition(':')
            if re.search('\\b(?:not|no|other than|unlike|at most|at least|under|over|below|above|less|more|between|within|up to|or)\\b', value, re.I):
                continue
            words = set(re.findall('[a-z0-9]{3,}', value.lower()))
            shown = set(re.findall('[a-z0-9]{3,}', ' '.join(values).lower()))
            if prop.strip() and _words(prop) != name and _stem(prop) & _stem(name) and words and (not words <= shown):
                return f' [not the stated {prop.strip()}: another property]'
        return ''

    @staticmethod
    def twins(name: str, spec: dict[str, Any], other: str, slot: dict[str, Any]) -> bool:
        a, b = (set(name.split()), set(other.split()))
        if not a or not b or (not a & b):
            return False

        def agree(x: str, y: str) -> bool:
            wx, wy = (re.findall('[a-z0-9]+', x.lower()), re.findall('[a-z0-9]+', y.lower()))
            short, long = (wx, wy) if len(wx) <= len(wy) else (wy, wx)
            return x == y or (bool(short) and set(short) <= set(long) and (len(long) <= 2 * len(short) + 2))
        both = [i for i in spec['plain'] if i in slot['plain'] and spec['plain'][i].strip() and slot['plain'][i].strip()]
        same = sum((1 for i in both if agree(spec['plain'][i], slot['plain'][i])))
        if not (a <= b or b <= a):
            return len(both) >= 2 and same == len(both)
        if both:
            return same * 2 > len(both)
        return bool((set(spec['values']) & set(slot['values'])) - {''})

    def item_groups(self) -> list[list[str]]:
        cat_key = self.category_key()
        groups: dict[str, list[str]] = {}
        for ident in self.seen_order:
            label = str(self.rows[ident].get(cat_key) or '') if cat_key else ''
            groups.setdefault(label, []).append(ident)
        wanted = [(_words(item.shelf or ''), _words(item.name), {w for w in _stem(item.shelf or '') | _stem(item.name) if len(w) >= 4}) for item in self.items]
        matched = [ids for label, ids in groups.items() if any((_words(label) in (shelf, name) or {w for w in _stem(label) if len(w) >= 4} & long for shelf, name, long in wanted)) or self.owner_of(label)]
        pool = matched or list(groups.values())
        return sorted(pool, key=lambda ids: -len(ids))[:max(1, len(self.items))]

    def single_target(self, tool: str | None) -> str | None:
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _kinds(v) and ('enum' not in v)]
        target = next((k for k in schema.get('required') or [] if k in texts), None) or (texts[0] if len(texts) == 1 else None)
        if not tool or not target or any((k != target for k in schema.get('required') or [])):
            return None
        return target

    def price_of(self, ident: str) -> float | None:
        value = (self.rows.get(ident) or {}).get(self.price_key) if self.price_key else None
        if isinstance(value, dict):
            value = next((v for v in value.values() if isinstance(v, (int, float)) and (not isinstance(v, bool))), None)
        if isinstance(value, str):
            figure = re.fullmatch('\\s*[^\\d\\s]{0,3}\\s?(\\d[\\d,]*(?:\\.\\d+)?)\\s*[A-Za-z]{0,6}\\.?\\s*', value)
            value = float(figure.group(1).replace(',', '')) if figure else None
        price = float(value) if isinstance(value, (int, float)) and (not isinstance(value, bool)) else None
        if price is not None and V15_OLD_PRICE:
            self.__dict__.setdefault('v15_first_price', {}).setdefault(ident, price)
        return price

    def buyable(self, ident: str) -> bool:
        if self.sold_out(ident):
            return False
        value = (self.rows.get(ident) or {}).get(self.stock_key) if self.stock_key else None
        if isinstance(value, str) and re.search(STOCK_OUT, value.strip(), re.I):
            return False
        return not (value is False or (isinstance(value, (int, float)) and (not isinstance(value, bool)) and (value <= 0)))

    def records_in(self, observation: Any) -> list[tuple[str, dict[str, Any]]]:
        if isinstance(observation, dict):
            ident = self.ident(observation)
            if ident:
                return [(ident, observation)]
            found: list[tuple[str, dict[str, Any]]] = []
            for value in observation.values():
                if isinstance(value, list):
                    found += [(i, r) for r in value if isinstance(r, dict) for i in [self.ident(r, True)] if i]
                elif isinstance(value, dict):
                    inner = self.ident(value, False, 1)
                    found += [(inner, value)] if inner else [(i, r) for v in value.values() if isinstance(v, list) for r in v if isinstance(r, dict) for i in [self.ident(r, True)] if i]
            return found
        if isinstance(observation, list):
            return [(i, r) for r in observation if isinstance(r, dict) for i in [self.ident(r, True)] if i]
        return []

    def note_view(self, name: str, observation: Any) -> None:
        for ident, record in self.records_in(observation):
            keys = set(record)
            self.tool_keys.setdefault(name, set()).update(keys)
            version, have = self.view_keys.get(ident, (-1, set()))
            self.view_keys[ident] = (self.version, (have if version == self.version else set()) | keys)

    def shown_already(self, name: str, ident: str) -> bool:
        version, have = self.view_keys.get(ident, (-1, set()))
        keys = self.tool_keys.get(name)
        return bool(keys) and version == self.version and (keys <= have) and (ident not in self.gone)

    def read_shape(self, name: str, observation: Any) -> dict[str, Any] | None:
        if name in self.shapes:
            return self.shapes[name]
        if not isinstance(observation, dict):
            return None
        lists = [k for k, v in observation.items() if isinstance(v, list) and len(v) >= 2 and all((isinstance(r, dict) for r in v))]
        if not lists:
            return None
        self.shapes[name] = None
        sample = {k: v[:3] if k in lists else v for k, v in observation.items()}
        prompt = SHAPE + '\n\nTOOL: ' + name + ' | parameters: ' + _dump(self.schemas.get(name) or {}) + '\n\nRESULT (first rows only):\n' + _dump(_clip(sample, 120))[:4000]
        got = self.ask_json(prompt, [LIGHT, HEAVY], 2500) or {}
        rows = got.get('rows') if got.get('rows') in lists else None
        if not rows:
            return None
        first = observation[rows][0]
        props = (self.schemas.get(name) or {}).get('properties') or {}

        def named(key: Any, where: dict[str, Any]) -> str | None:
            return key if isinstance(key, str) and key in where else None
        shape = {'rows': rows, 'count': named(got.get('count'), observation), 'next': named(got.get('next'), observation), 'next_arg': named(got.get('next_arg'), props), 'price': named(got.get('price'), first), 'stock': named(got.get('stock'), first)}
        if not shape['next_arg'] and shape['next'] and isinstance(observation.get(shape['next']), int) and not isinstance(observation.get(shape['next']), bool):
            whole = [k for k, v in props.items() if isinstance(v, dict) and 'integer' in _kinds(v)]
            if len(whole) == 1:
                shape['next_arg'] = whole[0]
        _v15_page_arg(shape, observation, props)
        if shape['count'] and (isinstance(observation[shape['count']], bool) or not isinstance(observation[shape['count']], int)):
            shape['count'] = None
        self.shapes[name] = shape
        self.price_key = self.price_key or shape['price']
        self.stock_key = self.stock_key or shape['stock']
        return shape

    def paging(self, name: str, observation: Any) -> tuple[int, int, str, Any] | None:
        observation = _unwrapped(observation)
        shape = self.read_shape(name, observation)
        if not shape or not shape['count'] or (not shape['next']) or (not shape['next_arg']) or (not isinstance(observation, dict)):
            return None
        rows, count, value = (observation.get(shape['rows']), observation.get(shape['count']), observation.get(shape['next']))
        if not isinstance(rows, list) or not rows or isinstance(count, bool) or (not isinstance(count, int)):
            return None
        if value is not None and (isinstance(value, bool) or not isinstance(value, (str, int))):
            return None
        if V15_PAGE_TYPE and isinstance(value, int) and (not isinstance(value, bool)):
            _v15_page_arg(shape, observation, ((self.__dict__.get('schemas') or {}).get(name) or {}).get('properties') or {})
        if V15_PAGE_GUARD and shape.get('v15_stuck'):
            value = None
        return (count, len(rows), shape['next_arg'], value)

    def price_sorted(self, observation: Any) -> bool:
        prices = [self.price_of(i) for i, _ in self.records_in(observation)]
        if V14_PRICE_ORDER:
            judged = _v14_sorted(self, observation)
            if judged is not None:
                return judged
        return len(prices) >= 3 and None not in prices and all((a <= b for a, b in zip(prices, prices[1:])))

    def page_ahead(self, name: str, args: dict[str, Any], observation: Any) -> str:
        if self.brief.get('pick') in ('cheapest', 'most', 'least'):
            return ''
        plan = self.paging(name, observation)
        if not plan:
            return ''
        count, shown, param, value = plan
        given = args.get(param)
        later = given not in (None, 0, 1) if isinstance(given, int) and (not isinstance(given, bool)) else bool(str(given or '').strip())
        if not later or value is None:
            return ''
        texts = []
        for _ in range(AHEAD_PAGES):
            if self.finished or self.left() - self.tail() < AHEAD_ROOM:
                break
            faults: list[str] = []
            call = _shape({**args, param: value}, self.schemas.get(name), 'args', faults)
            if faults:
                break
            reply = self.act(name, call)
            if reply is None or self.finished:
                break
            seen = reply.get('observation')
            if V15_LONG_BURST:
                self.__dict__.setdefault('v15_ahead', []).append(seen)
            self.observe(name, seen)
            shown_text = self.show(seen)
            self.read_cache[name + _dump(call)] = (self.version, self.step, shown_text)
            texts.append(f'{param}={_dump(value)}: {shown_text}')
            after = self.paging(name, seen)
            value = after[3] if after else None
            if value is None:
                break
        if not texts:
            return ''
        return '\n[Cairn read the next pages of this search too, one step a page, to save time]\n' + '\n'.join(texts)

    def v15_long(self) -> bool:
        return V15_LONG_BURST and self.max_steps >= V14_FAST_STEPS and len(self.items) >= 2

    def v15_room(self, steps: int) -> bool:
        spent = self.__dict__.get('v15_spent', 0)
        return (not self.finished) and spent + steps <= self.max_steps // V15_BURST_SHARE and self.left() - self.tail() - steps >= V15_BURST_KEEP and (not self.rushed())

    def v15_read_on(self, name: str, args: dict[str, Any], plan: tuple[int, int, str, Any], pages: int) -> tuple[list[tuple[Any, Any, str]], list[Any]]:
        param, value = (plan[2], plan[3])
        out: list[tuple[Any, Any, str]] = []
        known: list[Any] = []
        while value is not None and len(out) + len(known) < pages and self.v15_room(1):
            faults: list[str] = []
            call = _shape({**args, param: value}, self.schemas.get(name), 'args', faults)
            if faults:
                break
            before = self.read_calls.get(self.call_mark(name, call))
            if before is not None:
                known.append(before)
                after = self.paging(name, before)
                value = after[3] if after else None
                continue
            reply = self.act(name, call)
            if reply is None:
                break
            seen = reply.get('observation')
            self.observe(name, seen)
            self.__dict__['v15_spent'] = self.__dict__.get('v15_spent', 0) + 1
            text = self.show(seen)
            self.read_cache[name + _dump(call)] = (self.version, self.step, text)
            out.append((value, seen, text))
            if self.finished:
                break
            after = self.paging(name, seen)
            value = after[3] if after else None
        return (out, known)

    def v15_values(self, number: int) -> list[str]:
        refs = {need for _, need in self.refs}
        out: list[str] = []
        for owner, need in self.needs_now():
            if owner != number or need in refs or ':' not in need:
                continue
            value = need.split(':', 1)[1].strip().lower()
            if value and len(value.split()) <= 3 and (not re.search(OPEN_NOT, value, re.I)) and (value not in out):
                out.append(value)
        return out

    def v15_devices(self, part: int, main: int) -> list[str]:
        cart = [i for i in self.cart_ids() if i in self.item_ids(main)]
        if cart:
            return cart
        values = self.v15_values(main)
        if not values:
            return []
        cap = self.budget if isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool)) else None
        out = []
        for ident in self.item_ids(main):
            record = self.full.get(ident)
            if not record or not self.buyable(ident) or (cap is not None and (self.price_of(ident) or 0) > cap):
                continue
            text = _dump(record).lower()
            if all((re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', text) for v in values)):
                out.append(ident)
        return out[:3] if len(out) <= 3 else []

    def v15_fit_rank(self, number: int) -> Any:
        index = self.fit_index()
        marks = index['marks']
        anchors: list[tuple[str, str]] = []
        for part, main in self.bound:
            if number == part:
                anchors += [('part', d) for d in self.v15_devices(part, main)]
            elif number == main:
                anchors += [('device', i) for i in self.cart_ids() if i in self.item_ids(part)]
        if not anchors:
            return lambda ident: 1

        def works(piece: str, device: str) -> int:
            codes = set((marks.get(device) or {}).get('codes') or [])
            fits = self.fit_set(piece, index)
            if not codes or not fits:
                return 1
            if any((_code_hit(p, c) for p in (marks.get(piece) or {}).get('bars') or [] for c in codes)):
                return 2
            return 0 if any((_code_hit(p, c) for p in fits for c in codes)) else 2

        def rank(ident: str) -> int:
            got = [works(ident, other) if role == 'part' else works(other, ident) for role, other in anchors]
            return 0 if 0 in got else 2 if got and all((g == 2 for g in got)) else 1
        return rank

    def v15_picks(self, observations: list[Any]) -> tuple[int, list[str]]:
        cat_key = self.category_key()
        rows: list[str] = []
        for seen in observations:
            rows += [i for i, _ in self.records_in(seen) if i not in rows]
        owner: dict[str, int] = {}
        for ident in rows:
            label = str((self.rows.get(ident) or {}).get(cat_key) or '') if cat_key else ''
            owner[ident] = next((n for n, it in enumerate(self.items, 1) if label and self.owns(it, label)), 0)
        counts: dict[int, int] = {}
        for number in owner.values():
            if number:
                counts[number] = counts.get(number, 0) + 1
        target = max(counts, key=lambda n: (counts[n], -n)) if counts else 0
        cap = self.budget if isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool)) else None
        cart = set(self.cart_ids())
        pool = [i for i in rows if i not in self.full and i not in self.opened and (i not in cart) and self.buyable(i) and (not target or owner[i] == target) and (cap is None or self.price_of(i) is None or self.price_of(i) <= cap)]
        values = self.v15_values(target) if target else []

        def hits(ident: str) -> int:
            text = ' '.join((str(v) for v in (self.rows.get(ident) or {}).values() if isinstance(v, str))).lower()
            return sum((1 for v in values if re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', text)))
        cheapest = self.brief.get('pick') == 'cheapest'

        def price(ident: str) -> float:
            figure = self.price_of(ident)
            return figure if figure is not None and cheapest else 0.0
        fit = self.v15_fit_rank(target) if target else lambda ident: 1
        pool.sort(key=lambda i: (fit(i), -hits(i), price(i), rows.index(i)))
        return (target, pool[:V15_BURST_OPENS])

    @_soft('')
    def v15_burst(self, name: str, args: dict[str, Any], observation: Any, paged_now: list[Any], ahead: list[Any]) -> str:
        """Long tasks with 2+ items: after a model search that matched more listings than it showed, read the next pag..."""
        if not self.v15_long() or name != self.roles.get('search') or self.finished or self.clock() > V15_BURST_BY:
            return ''
        plan = self.paging(name, observation)
        if not plan or plan[0] <= plan[1] or self.left() - self.tail() <= self.max_steps // V15_BURST_LATE:
            return ''
        count, shown, param, value = plan
        given = args.get(param)
        later = given not in (None, 0, 1) if isinstance(given, int) and (not isinstance(given, bool)) else bool(str(given or '').strip())
        marks = self.__dict__.setdefault('v15_marks', set())
        mark = self.call_mark(name, {k: v for k, v in args.items() if later or k != param})
        if mark in marks or not self.v15_room(V15_BURST_OPENS):
            return ''
        marks.add(mark)
        pages: list[tuple[Any, Any, str]] = []
        known: list[Any] = []
        if not later and (not paged_now) and (not ahead) and value is not None and shown < count <= V15_BURST_SPAN * shown and self.brief.get('pick') not in ('cheapest', 'most', 'least') and (not self.lone_store()) and self.v15_room(V15_BURST_PAGES + V15_BURST_OPENS):
            pages, known = self.v15_read_on(name, args, plan, V15_BURST_PAGES)
        if self.finished:
            return ''
        target, picks = self.v15_picks([observation] + list(paged_now) + list(ahead) + known + [seen for _, seen, _ in pages])
        before = self.step
        read = self.fill_facts(picks, self.tail() + V15_BURST_KEEP) if picks and self.v15_room(1) else []
        self.__dict__['v15_spent'] = self.__dict__.get('v15_spent', 0) + max(0, self.step - before)
        text = ''
        if pages:
            text += '\n[Cairn read the next page of this search itself, one step]\n' + '\n'.join((f'{param}={_dump(v)}: {t}' for v, _, t in pages))
        if read:
            text += '\n[Cairn opened the best unread rows of this search itself, one step each. A word in a title or text is not an attribute: a listing fits only if its own record states every requirement]\n' + '\n'.join(read)
        return text

    def more_pages(self, name: str, args: dict[str, Any], observation: Any) -> str:
        self.paged_obs = []
        if self.lone_store():
            return self.lone_more(name, args, observation)
        pick = self.brief.get('pick')
        plan = self.paging(name, observation) if pick in ('cheapest', 'most', 'least') else None
        if not plan:
            return ''
        count, shown, param, value = plan
        given = args.get(param)
        later = given not in (None, 0, 1) if isinstance(given, int) and (not isinstance(given, bool)) else bool(str(given or '').strip())
        if value is None or later or count <= shown:
            return ''
        if pick == 'cheapest' and self.price_sorted(observation):
            return ''
        pages = -(-(count - shown) // shown)
        each, total = _v22_auto(self)
        if pages > each and self.pages_read + each <= total and (self.left() - self.tail() - each >= 12):
            pages = each
        if pages > each or self.pages_read + pages > total or self.left() - self.tail() - pages < 12:
            return f"\n[Cairn] This search matched {count} listings and showed {shown}, in no price order. The pick counts every fitting listing: search with narrower words (the requirement's value) or page on with {param}={_dump(value)}."
        texts = []
        for _ in range(pages):
            faults: list[str] = []
            call = _shape({**args, param: value}, self.schemas.get(name), 'args', faults)
            if faults:
                break
            reply = self.act(name, call)
            if reply is None or self.finished:
                break
            self.pages_read += 1
            seen = reply.get('observation')
            self.observe(name, seen)
            self.paged_obs.append(seen)
            shown_text = self.show(seen)
            self.read_cache[name + _dump(call)] = (self.version, self.step, shown_text)
            texts.append(f'{param}={_dump(value)}: {shown_text}')
            after = self.paging(name, seen)
            value = after[3] if after else None
            if value is None:
                break
        rest = f"\n[Cairn] {count} listings matched and Cairn has read {shown * (len(texts) + 1)} rows of them; narrow the search with the requirement's value or page on to see the rest." if value is not None and texts else ''
        return '\n[Cairn read the next pages of this search itself, one step a page]\n' + '\n'.join(texts) + rest if texts else ''

    def cap_ignored(self, name: str, args: dict[str, Any], observation: Any) -> str:
        props = (self.schemas.get(name) or {}).get('properties') or {}

        def priced(key: str) -> bool:
            spec = props.get(key) if isinstance(props.get(key), dict) else {}
            return bool(re.search('price|cost|amount|budget|spend|money', key + ' ' + str(spec.get('description') or ''), re.I))
        limits = self.cap_keys(name)
        caps = [k for k, v in args.items() if k in props and isinstance(v, (int, float)) and (not isinstance(v, bool)) and (re.search('max|most|under|below|limit|cap|upto|up_to', k, re.I) and priced(k) or k in limits[:1] and len(limits) == 1)]
        if not caps or not self.price_key:
            return ''
        caps.sort(key=lambda k: args[k])
        cap = args[caps[0]]
        over = [i for i, _ in self.records_in(observation) if (self.price_of(i) or 0) > cap]
        if not over:
            return ''
        modes = {k: v for k, v in args.items() if isinstance(v, str) and isinstance((props.get(k) or {}).get('enum'), list)}
        others = {k: [o for o in props[k]['enum'] if o != v] for k, v in modes.items()}
        hint = '; list the category with ' + ', '.join((f'{k}={_dump(o[0])}' for k, o in others.items() if o)) + f' and the same {caps[0]} to see only cheaper listings' if any(others.values()) else ''
        return f'\n[Cairn] This search did not apply {caps[0]}={cap:g}: {len(over)} of its rows cost more{hint}.'

    def cheapest_here(self, observations: list[Any]) -> str:
        if self.brief.get('pick') != 'cheapest' or not self.price_key:
            return ''
        found = {i for seen in observations for i, _ in self.records_in(seen)}
        rows = [(self.price_of(i), i) for i in found if self.buyable(i) and self.price_of(i) is not None]
        if len(rows) < 2:
            return ''
        return '\n[Cairn] buyable rows here, cheapest first: ' + ', '.join((f'{i} ({p:g})' for p, i in sorted(rows)[:6]))

    def wider_hold(self) -> str:
        if self.wider_held or self.brief.get('pick') != 'cheapest' or self.left() < 14 + 2 * len(self.items):
            return ''
        self.wider_held = True
        lines = [f'{i} at {self.price_of(i):g}' for i in self.cart_ids() if self.price_of(i) is not None]
        return f"Not run yet (no step used). {self.left()} steps are left and the pick is the cheapest. Searches may read only part of a listing, so a requirement's value finds only some of the fitting listings, and rows come in no price order. Before checking out, run a few more searches for each item under other names for the product (its plain one-word name, synonyms, words from fitting titles you have seen) and look only at buyable rows priced below the cart's line" + (f" ({'; '.join(lines)})" if lines else '') + '; read the attributes of the cheapest such rows, swap in any that fits, then check out.' + _v17_deadline(self)

    def note_facts(self, tool: str, shown: bool) -> None:
        if shown:
            self.facts_from[tool] = True
        elif self.facts_from.get(tool) is not True:
            self.bare_pages[tool] = self.bare_pages.get(tool, 0) + 1
            if self.bare_pages[tool] >= 2:
                self.facts_from[tool] = False

    def lists_things(self, tool: str) -> bool:
        target = self.single_target(tool) or ''
        return bool(re.search(SHELF_ARG, _snake(target), re.I) or re.search(QUERY_WORDS, _snake(target), re.I)) or tool in self.shapes

    def fill_facts(self, ids: list[str], keep: int) -> list[str]:
        tool = self.facts_tool()
        target = self.single_target(tool)
        if (not tool or not target) and self.compare_facts() is not True:
            return []
        texts = []
        wanted = [i for i in ids if i in self.rows and i not in self.full and (not self.sold_out(i))]
        side = self.roles.get('compare')
        many = self.compare_target()
        unread: list[str] = []
        while side and many and self.compare_facts() is True and len(wanted) >= 2 and self.left() > keep and not self.finished and not self.rushed():
            room = self.compare_room()
            batch, wanted = (wanted[:room], wanted[room:])
            faults_side: list[str] = []
            args_side = _shape({many: batch}, self.schemas.get(side), 'args', faults_side)
            if faults_side:
                wanted = batch + wanted
                break
            reply = self.act(side, args_side)
            if reply is None:
                wanted = batch + wanted
                break
            seen = reply.get('observation')
            self.observe(side, seen)
            self.note_view(side, seen)
            rows = self.records_in(seen)
            for ident, record in rows:
                texts.append(f'{ident}: ' + self.show(record)[:1500])
            if rows:
                self.compare_ok = max(self.compare_ok, len(rows))
                unread += [i for i in batch if i not in self.full]
                continue
            self.compare_bad = min(self.compare_bad or 999, len(batch))
            wanted = batch + wanted
            if self.compare_room() >= len(batch):
                break
        if not tool or not target:
            return texts
        for ident in unread + wanted:
            if self.left() <= keep or self.finished or self.facts_from.get(tool) is False or self.rushed():
                break
            if (tool, ident) in self.factless:
                continue
            faults: list[str] = []
            args = _shape({target: ident}, self.schemas.get(tool), 'args', faults)
            if faults:
                break
            reply = self.act(tool, args)
            if reply is None:
                break
            seen = reply.get('observation')
            self.observe(tool, seen)
            self.note_view(tool, seen)
            if isinstance(seen, dict) and self.ident(seen):
                self.note_facts(tool, bool(_fact_block(seen)))
            texts.append(f'{ident}: ' + self.show(seen)[:1500])
        return texts

    def show_links(self, ids: list[str], keep: int) -> None:
        plan = self.value_template()
        if not plan or (len(self.items) < 2 and len(ids) < 2):
            return
        tool, base, field = plan
        for ident in ids:
            marks = self.fit_index()['marks']
            code = (marks.get(ident) or {}).get('more')
            if not code or code in self.link_tried or any((mark.get('own') == code for mark in marks.values())):
                continue
            if self.left() <= keep or self.finished or self.rushed():
                return
            self.link_tried.add(code)
            faults: list[str] = []
            args = _shape({**base, field: code}, self.schemas.get(tool), 'args', faults)
            if faults:
                return
            reply = self.act(tool, args)
            if reply is None:
                return
            self.observe(tool, reply.get('observation'))
            marks = self.fit_index()['marks']
            self.fill_facts([i for i, mark in marks.items() if mark.get('own') == code], max(keep, self.tail() + 6))

    def cap_template(self) -> tuple[str, dict[str, Any], str, str] | None:
        for tool, schema in self.schemas.items():
            props = (schema or {}).get('properties') or {}
            caps = self.cap_keys(tool)
            shelves = self.shelf_args(tool)
            if len(caps) != 1 or len(shelves) != 1:
                continue
            learned = [(dict(mode), held) for (key, mode), held in self.cap_modes(tool).items() if key == caps[0]]
            options_args = [k for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and len(v['enum']) >= 2]
            single = len(options_args) == 1 and options_args[0] in ((schema or {}).get('required') or [])
            base: dict[str, Any] = {}
            for key, spec in props.items():
                options = spec.get('enum') if isinstance(spec, dict) else None
                if not isinstance(options, list) or len(options) < 2:
                    continue
                pick = next((mode[key] for mode, held in learned if held and key in mode), None)
                if pick is None:
                    pick = next((a[key] for a in reversed(self.searched) if shelves[0] in a and key in a and not any(k != shelves[0] and not (isinstance(props.get(k), dict) and 'enum' in props[k]) and isinstance(v, str) and v.strip() and re.search(QUERY_WORDS, _snake(k), re.I) for k, v in a.items())), None)
                    named = [o for o in options if isinstance(o, str) and re.search(LIST_MODE, o, re.I)]
                    worded = {a[key] for a in self.searched if key in a and any(isinstance(v, str) and v.strip() and re.search(QUERY_WORDS, _snake(k), re.I) for k, v in a.items())}
                    unworded = [o for o in options if o not in worded]
                    pick = pick if pick is not None else named[0] if len(named) == 1 else unworded[0] if single and worded and len(unworded) == 1 else None
                spoiled = {mode[key] for mode, held in learned if not held and key in mode} if single else set()
                if spoiled and (pick is None or pick in spoiled):
                    rest = [o for o in options if o not in spoiled]
                    pick = rest[0] if len(rest) == 1 else None
                if pick is None:
                    return None
                base[key] = pick
            proof = self.__dict__.get('shelf_modes', {}).get((tool, shelves[0]))
            if proof is not None and (not any((all((base.get(k) == v for k, v in mode.items())) for mode in proof))):
                return None
            return (tool, base, shelves[0], caps[0])
        return None

    def shelf_args(self, tool: str) -> list[str]:
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        free = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _kinds(v) and 'enum' not in v]
        named = [k for k in free if re.search(SHELF_ARG, _snake(k), re.I)]
        if named:
            return named
        cat_key = self.category_key()
        proven: list[str] = []
        modes: dict[str, list[dict[str, Any]]] = {}
        for key in free if cat_key else []:
            held = clash = False
            for mark, (name, args) in self.read_args.items():
                value = args.get(key)
                if name != tool or not isinstance(value, str) or not value.strip():
                    continue
                rows = self.records_in(self.read_calls.get(mark))
                labels = {_words(str(row.get(cat_key) or '')) for _, row in rows}
                if not labels:
                    continue
                if labels == {_words(value)}:
                    if len(rows) >= 2 and (not any((isinstance(args.get(other), str) and args[other].strip() for other in free if other != key))):
                        held = True
                        modes.setdefault(key, []).append({k: v for k, v in args.items() if isinstance(props.get(k), dict) and isinstance(props[k].get('enum'), list)})
                else:
                    clash = True
            if held and not clash:
                proven.append(key)
        if len(proven) != 1:
            return []
        self.__dict__.setdefault('shelf_modes', {})[(tool, proven[0])] = modes.get(proven[0], [])
        return proven

    def cap_keys(self, tool: str) -> list[str]:
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        numbers = [k for k, v in props.items() if isinstance(v, dict) and {'integer', 'number'} & set(_kinds(v)) and not re.search(CAP_NOT, k, re.I) and not re.search(CAP_LOW, _snake(k), re.I)]
        held = {key for (key, _), ok in self.cap_modes(tool).items() if ok}
        named = [k for k in numbers if re.search(CAP_ARG, _snake(k), re.I)]
        priced = [k for k in numbers if re.search(CAP_PRICED, _snake(k), re.I)]
        for group in ([k for k in numbers if k in held], [k for k in named if k in priced], priced, named):
            if group:
                return group
        return []

    def cap_modes(self, tool: str) -> dict[tuple[str, tuple[tuple[str, Any], ...]], bool]:
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        cat_key = self.category_key()
        out: dict[tuple[str, tuple[tuple[str, Any], ...]], bool] = {}
        prices: dict[str, list[float]] = {}
        for ident, row in self.rows.items():
            price = self.price_of(ident)
            if price is not None:
                prices.setdefault(str(row.get(cat_key) or '').strip().lower() if cat_key else '', []).append(price)
        for mark, (name, args) in self.read_args.items():
            if name != tool:
                continue
            rows = [i for i, _ in self.records_in(self.read_calls.get(mark))]
            shown = [self.price_of(i) for i in rows]
            if not rows or None in shown:
                continue
            mode = tuple(sorted(((k, v) for k, v in args.items() if isinstance(props.get(k), dict) and isinstance(props[k].get('enum'), list) and isinstance(v, (str, int, float)))))
            labels = {str((self.rows.get(i) or {}).get(cat_key) or '').strip().lower() for i in rows} if cat_key else set()
            for key, value in args.items():
                if key not in props or isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                pool = [p for label in labels for p in prices.get(label, [])]
                if max(shown) > value:
                    out[(key, mode)] = False
                elif out.get((key, mode)) is not False and pool and (sum((p <= value for p in pool)) / len(pool)) ** len(rows) < CAP_CHANCE:
                    out[(key, mode)] = True
        return out

    def list_below(self, cart: list[str]) -> None:
        plan = self.cap_template()
        cat_key = self.category_key()
        if not plan or not cat_key:
            return
        tool, base, shelf, cap = plan
        for line in cart:
            price = self.price_of(line)
            label = str((self.rows.get(line) or {}).get(cat_key) or '')
            if price is None or price < 2 or not label or (line, price) in self.capped:
                continue
            self.capped.add((line, price))
            limit = int(price) - 1 if float(price).is_integer() else int(price)
            tried: set[int] = set()
            for _ in range(WALK_CALLS):
                if self.left() <= self.tail() + (WALK_ROOM if tried else 7) or self.finished or self.rushed():
                    return
                if limit < 1 or limit in tried:
                    break
                tried.add(limit)
                faults: list[str] = []
                args = _shape({**base, shelf: label, cap: limit}, self.schemas.get(tool), 'args', faults)
                if faults:
                    return
                reply = self.act(tool, args)
                if reply is None:
                    return
                self.__dict__.setdefault('v17_below', set()).add((line, price))
                seen = reply.get('observation')
                self.observe(tool, seen)
                rows = self.records_in(seen)
                page = self.paging(tool, seen)
                if not rows or any(((self.price_of(i) or 0) > limit for i, _ in rows)) or not page or page[0] <= page[1] or self.price_sorted(seen):
                    break
                if page[0] <= 2 * page[1]:
                    call = _shape({**args, page[2]: page[3]}, self.schemas.get(tool), 'args', faults) if page[3] is not None else None
                    more = None if faults or call is None or self.left() <= self.tail() + 7 or self.rushed() else self.act(tool, call)
                    if more is not None:
                        self.observe(tool, more.get('observation'))
                    break
                low = min((p for i, _ in rows for p in [self.price_of(i)] if p is not None), default=None)
                if low is None:
                    break
                limit = int(low) - 1 if float(low).is_integer() else int(low)

    def cheaper_rows(self) -> list[str]:
        if self.brief.get('pick') != 'cheapest':
            return []
        mark = self.cart_mark() + f'#{self.version}'
        cat_key = self.category_key()
        if mark in self.cheaper_marks or not cat_key:
            return []
        self.cheaper_marks.add(mark)
        cart = self.cart_ids()
        self.list_below(cart)
        picks: list[str] = []
        room = self.compare_room() if self.compare_facts() is True else 0
        for line in cart:
            price = self.price_of(line)
            kind = str((self.rows.get(line) or {}).get(cat_key) or '').strip().lower()
            if price is None or not kind:
                continue
            pool = [i for i in self.seen_order if i not in cart and i not in self.full and self.buyable(i) and (str((self.rows.get(i) or {}).get(cat_key) or '').strip().lower() == kind) and ((self.price_of(i) if self.price_of(i) is not None else float('inf')) < price)]
            pool.sort(key=lambda i: self.price_of(i) or 0.0)
            lowest = [i for i in pool if i in self.value_rows][:1]
            pool = lowest + [i for i in pool if i not in lowest]
            picks += [i for i in pool[:room or 2] if i not in picks]
        return self.fill_facts(picks[:room * len(cart) if room else min(6, CHEAPER_OPENS * max(1, len(cart)))], self.tail() + 2)

    @_soft('')
    def u1_repick(self) -> str:
        self.u1_due = False
        self.__dict__.pop('v15_late', None)
        dropped = [d for d in self.__dict__.get('u1_dropped') or [] if d]
        touched = set(self.__dict__.get('u1_items') or set())
        stale = set(self.__dict__.get('u1_stale') or set())
        self.u1_dropped, self.u1_items, self.u1_stale = ([], set(), set())
        if self.brief.get('pick') != 'cheapest' or self.finished:
            return ''
        hint = ' Searches no longer need the dropped value' + ('s' if len(dropped) > 1 else '') + ': ' + '; '.join(dropped[:4]) + '.' if dropped else ''
        cat_key = self.category_key()
        cart = [i for i in self.cart_ids() if not self.sold_out(i)]
        lines = [i for i in cart if 0 in touched or self.owner_of(str((self.rows.get(i) or {}).get(cat_key) or '')) in touched | {0}] if cat_key else []
        was = self.__dict__.get('u1_was')
        self.u1_was = None
        if not lines and 0 in touched and isinstance(was, (int, float)) and isinstance(self.budget, (int, float)) and self.budget > was:
            return self.u2_new_budget(was) + hint
        moved = ''
        raised: dict[str, float] = {}
        if self.__dict__.get('u1_price') and lines:
            self.u1_price = False
            if self.left() > self.tail() + 3 and (not self.rushed()):
                self.reread_offers()
            moved = ' Newest prices of the cart lines: ' + ', '.join((f'{i} now {self.price_of(i):g}' for i in lines if self.price_of(i) is not None)) + '.'
            raised = _v15_raised(self, lines, dropped, was)
        mark = _dump([lines, [self.price_of(i) for i in lines], self.needs_now(), self.budget])
        if not lines or mark == self.__dict__.get('u1_mark'):
            return '\n[Cairn after the change]' + hint if hint and (not cart) else ''
        self.u1_mark = mark
        before = set(self.seen_order)
        scanned = False
        if self.left() > self.tail() + U1_ROOM and (not self.rushed()) and self.cap_template():
            self.capped -= stale
            first = self.step
            self.list_below(lines)
            scanned = self.step > first
        elif V15_LATE_SWEEP and dropped and len(lines) == 1 and len(self.items) == 1 and self.left() >= self.tail() + 3 and (not self.rushed()) and self.cap_template() and _v15_rows_judged(self, lines[0]):
            first = self.step
            _v15_one_sweep(self, lines[0])
            scanned = self.step > first
            self.__dict__['v15_late'] = scanned
        elif V21_DROP_SEARCH and dropped and (not self.cap_template()) and self.left() > self.tail() + V21_DROP_ROOM and (not self.rushed()):
            v21_ran = _v21_drop_search(self, lines, dropped)
            if v21_ran:
                hint = f" Cairn re-ran {v21_ran} of the item's searches without the dropped words; any cheaper rows they showed are named here (pages it did not read may hold more)." + hint
        cap = self.budget if isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool)) else None
        each = self.brief.get('budget_scope') == 'each'
        shown: list[str] = []
        opened: list[str] = []
        known: list[str] = []
        listed: list[str] = []
        for line in lines:
            price = self.price_of(line)
            kind = str((self.rows.get(line) or {}).get(cat_key) or '').strip().lower()
            if price is None or not kind:
                continue
            units = max(1, self.held_units(line) or 1)
            pool = [i for i in self.seen_order if i not in cart and i not in self.gone and self.buyable(i) and self.price_of(i) is not None and (self.price_of(i) or 0.0) < raised.get(line, price) and str((self.rows.get(i) or {}).get(cat_key) or '').strip().lower() == kind and (cap is None or (self.price_of(i) or 0.0) * (1 if each else units) <= cap)]
            pool.sort(key=lambda i: self.price_of(i) or 0.0)
            unread = [i for i in pool if i not in self.full][:U1_OPENS]
            if unread and self.left() > self.tail() + 6:
                opened += self.fill_facts(unread, self.tail() + 5)
            top = pool[:U1_SHOWN]
            if top:
                shown.append(f'below {line} ({raised.get(line, price):g}): ' + ', '.join((f'{i} at {self.price_of(i):g}' + ('' if i in self.full else _v15_unread_note(self, i)) for i in top)))
                known += [self.page_text(i, self.full[i]) for i in top if i in self.full and i not in unread]
                listed += [i for i in top if i in self.full]
        kept = (' A price that rose after the pick does not change which listing is the best one: that is judged at the prices from before the change (' + ', '.join((f'{i} was {p:g}' for i, p in raised.items())) + ').') if raised else ''
        if not shown and raised:
            return '\n[Cairn after the change]' + moved + kept + ' No listing below that old price is known, so keep the cart line.' + hint
        if not shown:
            return ("\n[Cairn after the change] Cairn listed this kind of product below the cart line's price: no cheaper listing in stock." + moved + hint) if scanned else ('\n[Cairn after the change]' + moved + hint if hint or moved else '')
        text = ("\n[Cairn after the change] With a requirement dropped, a new budget or a moved price, a cheaper listing can be the right pick now." + moved + kept + " Cheaper listings of the cart line's kind, cheapest first: "
                + '; '.join(shown) + '. Check them against the requirements still in force (a dropped one no longer counts) and swap the cart line to the cheapest that meets them all.' + hint)
        if opened:
            text += "\nCairn read these listings' attributes (one step each):\n" + '\n'.join(opened)
        if known:
            text += '\nRead earlier: ' + ' | '.join(known)[:3000]
        proof = self.evidence([self.full[i] for i in listed])
        if proof:
            text += '\n' + proof
        if V15_LATE_SWEEP and self.__dict__.get('v15_late'):
            text += ' Steps are short: open nothing more. To swap, take the old line out and put the new one in, then check out.'
        return text

    @_soft('')
    def u2_new_budget(self, was: float) -> str:
        cat_key = self.category_key()
        each = self.brief.get('budget_scope') == 'each'
        units = {n: max(1, _count(item.qty) or 1) for n, item in enumerate(self.items, 1)}
        cart = set(self.cart_ids())

        def owner(i: str) -> int:
            return self.owner_of(str((self.rows.get(i) or self.full.get(i) or {}).get(cat_key) or '')) if cat_key else (1 if len(self.items) == 1 else 0)

        def total(i: str) -> float:
            return (self.price_of(i) or 0.0) * (1 if each else units.get(owner(i), 1))
        pool = [i for i in self.seen_order if i not in cart and i not in self.gone and self.buyable(i) and self.price_of(i) is not None and owner(i) > 0 and was < total(i) <= self.budget]
        pool.sort(key=lambda i: (i not in self.full, self.price_of(i) or 0.0))
        unread = sorted((i for i in pool if i not in self.full), key=lambda i: self.price_of(i) or 0.0)[:U2_OPENS]
        opened = self.fill_facts(unread, self.tail() + 5) if unread and self.left() > self.tail() + 6 else []
        shown = sorted((i for i in pool if i in self.full), key=lambda i: self.price_of(i) or 0.0)[:U1_SHOWN]
        if not shown:
            return ''
        text = (f'\n[Cairn after the change] The budget went from {was:g} to {self.budget:g}. Read listings of a requested kind that were over the old budget and fit the new one, cheapest first: '
                + ', '.join((f'{i} at {self.price_of(i):g}' for i in shown)) + '. Cart the cheapest one that meets every requirement now, then go on.')
        if opened:
            text += "\nCairn read these listings' attributes (one step each):\n" + '\n'.join(opened)
        proof = self.evidence([self.full[i] for i in shown])
        return text + ('\n' + proof if proof else '')

    @_soft('')
    def below_cart(self) -> str:
        cat_key = self.category_key()
        cart = self.cart_ids()
        lines = []
        for line in cart:
            price = self.price_of(line)
            kind = str((self.rows.get(line) or {}).get(cat_key) or '').strip().lower() if cat_key else ''
            if price is None or not kind:
                continue
            pool = [i for i in self.seen_order if i not in cart and i not in self.full and self.buyable(i) and str((self.rows.get(i) or {}).get(cat_key) or '').strip().lower() == kind and (self.price_of(i) if self.price_of(i) is not None else float('inf')) < price]
            pool.sort(key=lambda i: self.price_of(i) or 0.0)
            lines += [f'{i} at {self.price_of(i):g}' for i in pool[:CHEAPER_SHOWN]]
        return 'Still unread and below a cart line: ' + ', '.join(lines) + '.' if lines else ''

    def title_key(self) -> str | None:
        cat_key = self.category_key()
        totals: dict[str, list[Any]] = {}
        for row in self.rows.values():
            for key, value in row.items():
                if key != cat_key and isinstance(value, str) and len(value) <= TITLE_CHARS:
                    slot = totals.setdefault(key, [0, 0, 0, set()])
                    slot[0] += len(value.split())
                    slot[1] += 1
                    slot[2] += len(value)
                    slot[3].add(value)
        kept = [(slot[2] / slot[1], key, len(slot[3])) for key, slot in totals.items() if slot[1] * 5 >= len(self.rows) * 4 and slot[0] >= slot[1] * 2 and len(slot[3]) * 2 >= slot[1]]
        most = max((distinct for _, _, distinct in kept), default=0)
        ranked = [(mean, key) for mean, key, distinct in kept if distinct * 10 >= most * 9]
        return min(ranked)[1] if ranked else None

    def hunt_words(self, number: int) -> tuple[str, list[str]]:
        cat_key = self.category_key()
        item = self.items[number - 1]
        title = self.title_key()
        labels = [str(row.get(cat_key) or '') for row in self.rows.values() if self.owns(item, str(row.get(cat_key) or ''))] if cat_key else []
        names = [str(row.get(title) or '') for row in self.rows.values() if title and cat_key and self.owns(item, str(row.get(cat_key) or ''))]
        for record in self.full.values():
            if cat_key and self.owns(item, str(record.get(cat_key) or '')):
                names.append(' '.join((str(v) for v in (_fact_block(record) or {}).values() if isinstance(v, str) and len(v) <= HUNT_VALUE_CHARS)))
        others = {w for n, other in enumerate(self.items, 1) if n != number for w in re.findall('[a-z]{4,}', ((other.shelf or '') + ' ' + other.name).lower())}
        label = max(labels, key=labels.count).lower() if labels else (item.shelf or item.name).lower()
        nouns = [w for w in re.findall('[a-z]{4,}', label) if w not in others]
        noun = '' if number in self.hunt_no_noun else (max(nouns, key=len) if nouns else '')
        if not names:
            return (noun, [])
        counts: dict[str, int] = {}
        for name in names:
            for word in dict.fromkeys((w.lower() for w in re.findall("[A-Za-z][A-Za-z'-]{2,}", name))):
                counts[word] = counts.get(word, 0) + 1
        own = _roots(item.shelf or '') | _roots(item.name)
        ceiling = max(2, int(len(names) * HUNT_COMMON))
        words = [w for w, n in counts.items() if 2 <= n <= ceiling and w != noun and _roots(w) and not _roots(w) & own]
        words.sort(key=lambda w: (-counts[w], w))
        return (noun, words)

    def cheap_sizes(self, number: int) -> list[str]:
        cat_key, title = (self.category_key(), self.title_key())
        item = self.items[number - 1]
        rows = sorted(((self.price_of(i), i) for i in self.seen_order if self.buyable(i) and self.price_of(i) is not None and (not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or '')))))[:3]
        sizes: list[str] = []
        for _, ident in rows:
            text = str((self.rows.get(ident) or self.full.get(ident) or {}).get(title) or '') if title else ''
            found = re.search('(?<![\\w.,])(\\d+) ?([A-Za-z]{1,6})\\b(?![.,]\\d)', text)
            if found and found.group(0) not in sizes:
                sizes.append(found.group(0))
        return sizes

    def rows_of_item(self, number: int) -> int:
        cat_key = self.category_key()
        item = self.items[number - 1]
        return sum((1 for row in self.rows.values() if not cat_key or self.owns(item, str(row.get(cat_key) or ''))))

    @_soft('')
    def hunt_cheaper(self, after_refusal: bool=False) -> str:
        mark = _dump([self.needs_now(), self.budget, sorted(self.gone)])
        if self.brief.get('pick') != 'cheapest' or self.hunts >= HUNT_ROUNDS + (1 if after_refusal else 0) or self.hunt_mark == mark:
            return ''
        plan = self.value_template()
        if not plan or not self.price_key or self.clock() > HUNT_BY + (HUNT_GRACE if after_refusal else 0):
            return ''
        tool, base, field = plan
        room = min(8, self.left() - self.tail() - 3 - len(self.items)) if after_refusal else min(HUNT_STEPS, self.left() - self.tail() - HUNT_KEEP - 2 * len(self.items) - (V14_REFUSAL_KEEP if V14_REFUSAL_ROOM and self.buys == 0 else 0))
        if room < 3:
            return ''
        self.hunts += 1
        self.hunt_mark = mark
        cart = self.cart_ids()
        numbers = list(range(1, len(self.items) + 1))
        spare = self.left() - self.tail() - HUNT_KEEP - 2 * len(self.items) - room
        paged = 0
        if spare >= 2 and not after_refusal:
            wanted = {number: {w for value, _ in self.value_words(number) for w in _value_tokens(value)} for number in numbers}
            paged = self.unread_pages(tool, {n: w for n, w in wanted.items() if w}, min(12, spare))
        share = max(3, room // max(1, len(numbers)))
        spent = 0
        fresh_total = 0
        for number in numbers:
            if spent >= room or self.finished:
                break
            used, gained = self.hunt_item(number, tool, base, field, min(share, room - spent))
            spent += used
            fresh_total += gained
        if spent:
            self.wider_held = True
        return (f'Cairn read {paged} more pages of earlier searches. ' if paged else '') + (f'Cairn ran {spent} more searches for the lowest price, one step each, and they showed {fresh_total} more rows.' if spent else '')

    def pointer_values(self, number: int) -> list[str]:
        """Values read off other listings for an item's requirements that want that same value (resolved only)."""
        out = []
        wanted = self.__dict__.get('ref_wanted') or {}
        for n, need in self.needs_now():
            if n != number or need not in [m for _, m in self.refs] or need not in self.ref_values:
                continue

            same = bool(re.search('\\b(?:same\\s+as|identical\\s+to|just\\s+like|match(?:es|ing)?)\\b', need, re.I)) and (not re.search(OTHER_VALUE, need, re.I))
            if not wanted.get(need, same):
                continue
            value = ' '.join(str(self.ref_values[need]).split())
            if value and not value.lower().startswith('as stated on') and len(value) <= HUNT_VALUE_CHARS:
                out.append(value)
        return out

    @staticmethod
    def short_forms(value: str) -> list[str]:
        """A multi-word value's shorter endings that keep a word of at least 2 characters ("core i5", "i5"); not an en..."""
        words = value.split()
        out = []
        for k in range(1, len(words)):
            tail = words[k:]
            if not any((len(re.sub('[^0-9a-z]', '', w.lower())) >= 2 for w in tail)):
                continue
            if tail[0].lower() in ('of', 'and', 'or', 'in', 'with', 'for', 'the', 'a', 'an', 'to', 'by', 'per', 'on', 'at'):
                continue
            if len(tail) == 1 and len(tail[0]) <= 4 and (not re.search('[0-9]', tail[0])):
                continue
            if not re.search('[0-9]', ' '.join(tail)) and re.search('[0-9]', ' '.join(words[:k])):
                continue
            out.append(' '.join(tail))
        return out

    def hunt_item(self, number: int, tool: str, base: dict[str, Any], field: str, room: int) -> tuple[int, int]:
        tried = self.hunt_tried.setdefault(number, set())
        noun, _ = self.hunt_words(number)
        values = [value for value, _ in self.value_words(number)]
        ranged = _v14_range_seen(self, number)[:1] if V14_RANGE_VALUES and (not values) and (not (HUNT_WIDER and self.pointer_values(number))) else []
        stated = list(values)
        if HUNT_WIDER:
            values += [v for v in self.pointer_values(number) if v not in values]
        forms = self.value_forms(number)
        spent = gained = idle = 0
        issued = refused = skipped = False

        def run(query: str, whole: bool=True, least_new: int=HUNT_PAGE_NEW, one: bool=False) -> bool:
            nonlocal spent, gained, idle, issued, refused, skipped
            cap = self.__dict__.get('v14_word_cap') if V14_WORD_CAP else None
            if cap and len(query.split()) > cap:
                tried.add(query.lower())
                query = ' '.join(query.split()[:cap])
                if query.lower() in tried:
                    skipped = True
                    return False
            tried.add(query.lower())
            if V14_LIVE_LOOPS and _v14_stale(self, number, values, forms, query):
                skipped = True
                return False
            faults: list[str] = []
            args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
            refused = refused or bool(faults)
            if faults or spent >= room or self.finished:
                return False
            issued = True
            holds_values = whole and bool(stated) and all((any((f.lower() in query.lower() for f in [v] + forms.get(v, []))) for v in stated))
            found = False
            walked: set[str] = set()
            read = 0
            while not self.finished and self.clock() <= HUNT_BY + HUNT_GRACE:
                mark = self.call_mark(tool, args)
                if mark in walked:
                    return found
                walked.add(mark)
                if mark in self.read_calls:
                    seen = self.read_calls[mark]
                    new = HUNT_PAGE_NEW
                elif spent >= room:
                    return found
                else:
                    before = self.rows_of_item(number)
                    reply = self.act(tool, args)
                    spent += 1
                    if reply is None:
                        return found
                    seen = reply.get('observation')
                    self.observe(tool, seen)
                    new = self.rows_of_item(number) - before
                    gained += new
                    idle = 0 if new else idle + 1
                    if V14_LIVE_LOOPS and _v14_stale(self, number, values, forms, query):
                        return found or bool(self.records_in(seen))
                rows = self.records_in(seen)
                found = found or bool(rows)
                read += len(rows)
                if holds_values:
                    self.value_rows.update((i for i, _ in rows))
                if one:
                    return found
                page = self.paging(tool, seen)
                if V17_SET_MARKS and page:
                    jump = _v17_set_jump(self, tool, args, rows, page)
                    if jump == 'stop':
                        return found
                    if jump is not None:
                        page = (page[0], page[1], page[2], jump)
                if not page or page[3] is None or (new < least_new and page[0] > HUNT_WHOLE):
                    if HUNT_WIDER and holds_values and page and page[0] > read:
                        self.__dict__.setdefault('hunt_more', set()).add(number)
                    return found
                faults = []
                args = _shape({**args, page[2]: page[3]}, self.schemas.get(tool), 'args', faults)
                if faults:
                    return found
            return found
        if self.lone_store():
            for query in self.lone_words(number) + [w for w in [self.head_word(number)] if w]:
                if spent >= room or refused or self.finished:
                    break
                if query.lower() not in tried:
                    run(query)
            return (spent, gained)
        if ranged and noun and room - spent >= 4 and not self.finished:
            figure = f'{ranged[0]} {noun}'.strip()
            if figure.lower() not in tried:
                run(figure, True, HUNT_PAGE_NEW, True)
        mark = (number, tuple(values))
        stem = self.hunt_stem.get(mark)
        if stem is None:
            tries = ([' '.join((values + [noun])).strip(), ' '.join(values)] if values else []) + ([' '.join((values[:-1] + [noun])).strip()] if len(values) >= 2 else []) + ([noun] if noun else [])
            stem = ''
            for query in dict.fromkeys(tries):
                issued = skipped = False
                if run(query):
                    stem = query
                    break
                if skipped:
                    continue
                if not issued:
                    return (spent, gained)
                if query == noun:
                    self.hunt_no_noun.add(number)
                    noun = ''
            self.hunt_stem[mark] = stem
            bare = ' '.join(values)
            if stem and len(values) >= 2 and stem != bare and bare.lower() not in tried and spent < room and not self.finished:
                run(bare, True, 1)
        tail, kept_idle = ([noun] if noun and (not stem or noun in stem.split()) else []), idle
        for query in [' '.join(values[:i] + [form] + values[i + 1:] + tail) for i, value in enumerate(values) for form in forms.get(value, [])][:HUNT_FORMS]:
            if spent >= room or refused or self.finished:
                break
            if query.lower() not in tried:
                run(query)
        if HUNT_WIDER and number in self.__dict__.get('hunt_more', set()):
            for query in [' '.join(values[:i] + [form] + values[i + 1:] + tail) for i, value in enumerate(values) for form in self.short_forms(value)][:HUNT_FORMS]:
                if spent >= room or refused or self.finished:
                    break
                if query.lower() not in tried:
                    run(query)
        rest = [v for v in values if v not in self.floor_values(number)]
        for query in dict.fromkeys([' '.join([(forms.get(v) or [v])[0] for v in rest] + tail), ' '.join(rest + tail)] if rest and len(rest) < len(values) else []):
            if spent >= room or refused or self.finished:
                break
            if query.lower() not in tried:
                run(query, False)
        idle = kept_idle
        while spent < room and idle < HUNT_IDLE and not refused and not self.finished and self.clock() <= HUNT_BY + HUNT_GRACE:
            sized = [f'{size} {stem}'.strip() for size in self.cheap_sizes(number) if f'{size} {stem}'.strip().lower() not in tried]
            if sized:
                run(sized[0])
                continue
            _, words = self.hunt_words(number)
            words = [w for w in words if f'{w} {stem}'.strip().lower() not in tried and w not in stem.lower().split()]
            if not words:
                break
            run(f'{words[0]} {stem}'.strip())
        return (spent, gained)

    @_soft(list)
    def hunt_fits(self) -> list[str]:
        if self.fit_hunted or self.clock() > HUNT_BY:
            return []
        plan = self.value_template()
        if not plan:
            return []
        tool, base, field = plan
        keep = self.tail() + len(self.items) + 1
        spare = self.left() - keep
        if spare < 3:
            return []
        self.fit_hunted = True
        cat_key = self.category_key()
        held = [str((self.rows.get(i) or {}).get(cat_key) or '') for i in self.cart_ids() if (self.held_units(i) or 0) > 0] if cat_key else []
        numbers = [n for n, item in enumerate(self.items, 1) if not any((self.owns(item, label) for label in held))] or list(range(1, len(self.items) + 1))
        wanted = {number: {w for value, _ in self.value_words(number) for w in _value_tokens(value)} for number in numbers}
        paged = self.unread_pages(tool, wanted, min(FIT_PAGES, spare // 2))
        room = min(HUNT_STEPS, self.left() - self.tail() - HUNT_KEEP)
        spent = self.value_walk(tool, base, field, numbers, room) if room >= 3 else 0
        for number in numbers if room >= 3 else []:
            item = self.items[number - 1]
            pairs = self.value_words(number)
            noun, words = self.hunt_words(number)
            tries = [f'{family} {value} {noun}'.strip() for family in self.series_for(number) for value in ([v for v, _ in pairs][:1] or [''])]
            tries += [f'{value} {noun}'.strip() for value, _ in pairs] + [value for value, _ in pairs if noun] + [f'{word} {noun}'.strip() for word in words[:HUNT_FIT_WORDS]] + ([noun] if noun else [])
            if self.lone_store():
                tries = self.lone_words(number) + [w for w in [self.head_word(number)] if w]
            share = max(2, room // max(1, len(numbers)))
            used = 0
            for query in dict.fromkeys(tries):
                if spent >= room or used >= share or self.finished or self.clock() > HUNT_BY + HUNT_GRACE:
                    break
                faults: list[str] = []
                args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
                if faults:
                    continue
                reply = self.act(tool, args)
                spent += 1
                used += 1
                if reply is None:
                    return []
                self.observe(tool, reply.get('observation'))
        picks: list[str] = []
        for number in numbers:
            item = self.items[number - 1]
            pool = [i for i in self.seen_order if i not in self.full and self.buyable(i) and (not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or '')))]
            cap = self.budget if isinstance(self.budget, (int, float)) else None
            pool = [i for i in pool if cap is None or (self.price_of(i) or 0) <= cap]
            words = wanted.get(number) or set()
            pool.sort(key=lambda i: (-len(words & _text_words(_dump(self.rows.get(i) or {}))), self.price_of(i) if self.price_of(i) is not None else float('inf')))
            picks += pool[:HUNT_FIT_OPENS]
        read: list[str] = []
        for start in range(0, len(picks), HUNT_FIT_OPENS):
            if self.clock() > HUNT_BY + HUNT_GRACE:
                break
            read += self.fill_facts(picks[start:start + HUNT_FIT_OPENS], keep)
        return read

    def department_arg(self, tool: str, number: int) -> dict[str, Any]:
        shelf = ' '.join(self.items[number - 1].shelf.lower().split())
        for key, spec in sorted(((self.schemas.get(tool) or {}).get('properties') or {}).items()):
            options = spec.get('enum') if isinstance(spec, dict) else None
            if shelf and isinstance(options, list):
                hit = next((o for o in options if isinstance(o, str) and ' '.join(o.lower().split()) == shelf), None)
                if hit is not None:
                    return {key: hit}
        return {}

    def value_walk(self, tool: str, base: dict[str, Any], field: str, numbers: list[int], room: int) -> int:
        spent = 0
        for place, number in enumerate(numbers):
            scope = self.department_arg(tool, number)
            values = sorted({v.strip() for v, _ in self.value_words(number) if re.search('[a-z]', v, re.I) and len(v.strip()) <= HUNT_VALUE_CHARS}, key=lambda v: (len(v.split()), v))
            share = max(2, (room - spent) // max(1, len(numbers) - place))
            used = 0
            for rank, value in enumerate(values):
                faults: list[str] = []
                args = _shape({**base, **scope, field: value}, self.schemas.get(tool), 'args', faults)
                if faults:
                    continue
                walked: set[str] = set()
                for _ in range(max(1, min(WALK_PAGES, share - (len(values) - 1))) if rank == 0 else 1):
                    mark = self.call_mark(tool, args)
                    if mark in walked or self.finished:
                        break
                    walked.add(mark)
                    if mark in self.read_calls:
                        seen = self.read_calls[mark]
                    else:
                        if spent >= room or used >= share:
                            break
                        reply = self.act(tool, args)
                        spent += 1
                        used += 1
                        if reply is None:
                            return spent
                        seen = reply.get('observation')
                        self.observe(tool, seen)
                    self.walk_rows += [i for i, _ in self.records_in(seen) if i not in self.walk_rows]
                    page = self.paging(tool, seen)
                    if not page or page[3] is None:
                        break
                    faults = []
                    args = _shape({**args, page[2]: page[3]}, self.schemas.get(tool), 'args', faults)
                    if faults:
                        break
        return spent

    def unread_pages(self, tool: str, wanted: dict[int, set[str]], room: int) -> int:
        spent = 0
        cat_key = self.category_key()
        share = max(1, room // max(1, len(wanted)))
        for limit in (share, room):
            for number, words in wanted.items():
                stop = min(room, spent + limit)
                for mark, (name, args) in list(self.read_args.items()):
                    text = ' '.join((v for v in args.values() if isinstance(v, str))).lower()
                    if name != tool or not words & _text_words(text) or (self.lone_store() and len(text.split()) >= 2):
                        continue
                    seen = self.read_calls[mark]
                    owners = {self.owner_of(str(record.get(cat_key) or '')) for _, record in self.records_in(seen)} if cat_key else set()
                    if owners and 0 not in owners and number not in owners:
                        continue
                    call, walked = args, {mark}
                    while spent < stop and not self.finished:
                        page = self.paging(tool, seen)
                        if not page or page[3] is None:
                            break
                        faults: list[str] = []
                        call = _shape({**call, page[2]: page[3]}, self.schemas.get(tool), 'args', faults)
                        now = self.call_mark(tool, call) if not faults else ''
                        if faults or now in walked:
                            break
                        walked.add(now)
                        if now in self.read_calls:
                            seen = self.read_calls[now]
                            continue
                        reply = self.act(tool, call)
                        spent += 1
                        if reply is None:
                            return spent
                        seen = reply.get('observation')
                        self.observe(tool, seen)
        return spent

    def call_mark(self, name: str, args: dict[str, Any]) -> str:
        props = (self.schemas.get(name) or {}).get('properties') or {}
        kept: dict[str, Any] = {}
        for key, value in sorted(args.items()):
            spec = props.get(key) if isinstance(props.get(key), dict) else {}
            first = value in (spec.get('minimum'), spec.get('default')) or (value == 1 and key == self.page_args.get(name) and spec.get('minimum') is None and spec.get('default') is None)
            if isinstance(value, int) and not isinstance(value, bool) and first:
                continue
            kept[key] = ' '.join(value.lower().split()) if isinstance(value, str) else value
        return name + _dump(kept)

    def note_read(self, name: str, args: dict[str, Any], seen: Any) -> None:
        self.learn_words(name, args, seen)
        if name in self.page_tools() or name in {self.roles.get(r) for r in ('ask', 'cart', 'cart_view', 'buy', 'refuse')}:
            return
        self.query_is_new(name, args)
        if isinstance(seen, (dict, list)) and not _failed(seen):
            self.read_calls[self.call_mark(name, args)] = seen
            self.read_args[self.call_mark(name, args)] = (name, dict(args))

    def query_is_new(self, name: str, args: dict[str, Any]) -> bool:
        mark = _dump({k: v for k, v in args.items() if isinstance(v, bool) or not isinstance(v, int)})
        seen = self.page_queries.setdefault(name, set())
        fresh = mark not in seen
        seen.add(mark)
        return fresh

    @_soft('')
    def last_page_first(self, name: str, args: dict[str, Any], observation: Any) -> str:
        if name in self.page_args or not isinstance(observation, dict):
            return ''
        props = (self.schemas.get(name) or {}).get('properties') or {}
        numeric = [k for k, v in args.items() if isinstance(v, int) and not isinstance(v, bool) and k in props and v > (props[k].get('minimum') if isinstance(props[k].get('minimum'), int) else 1)]
        if len(numeric) != 1 or self.left() <= self.tail() + 4:
            return ''
        shape = self.read_shape(name, observation)
        if not shape or not shape.get('count') or shape.get('next') is None or observation.get(shape['next']) is not None:
            return ''
        rows = observation.get(shape['rows'])
        count = observation.get(shape['count'])
        if not isinstance(rows, list) or not isinstance(count, int) or count <= len(rows):
            return ''
        key = numeric[0]
        low = props[key].get('minimum') if isinstance(props[key].get('minimum'), int) else 1
        faults: list[str] = []
        call = _shape({**args, key: low}, self.schemas.get(name), 'args', faults)
        if faults:
            return ''
        reply = self.act(name, call)
        if reply is None:
            return ''
        seen = reply.get('observation')
        self.observe(name, seen)
        new = seen.get(shape['rows']) if isinstance(seen, dict) else None
        if not isinstance(new, list) or len(new) < len(rows) or {i for i, _ in self.records_in(seen)} & {i for i, _ in self.records_in(observation)}:
            return ''
        self.page_args[name] = key
        return f'\n[Cairn] {key} is the page number of this search: the call above showed its last page. Page {low} of the same search:\n' + self.show(seen)

    @_soft(False)
    def names_code(self, args: dict[str, Any]) -> bool:
        said = {c for v in args.values() if isinstance(v, str) for c in _codes(v)}
        if not said:
            return False
        known: set[str] = set()
        for mark in self.fit_index()['marks'].values():
            known.update(mark.get('codes') or [])
            known.update(mark.get('works') or [])
        return bool(said & known)

    def first_look(self, name: str, args: dict[str, Any], fresh: bool) -> dict[str, Any]:
        key = self.page_args.get(name)
        if not key or not fresh or not isinstance(args.get(key), int):
            return args
        props = (self.schemas.get(name) or {}).get('properties') or {}
        low = props.get(key, {}).get('minimum') if isinstance(props.get(key, {}).get('minimum'), int) else 1
        return {**args, key: low}

    @_soft('')
    def shorter_search(self, name: str, args: dict[str, Any], observation: Any) -> str:
        plan = self.value_template()
        if not plan or plan[0] != name or self.left() <= self.tail() + SHORT_KEEP or self.finished or not isinstance(observation, dict):
            return ''
        field = plan[2]
        text = args.get(field)
        if not isinstance(text, str) or self.records_in(observation) or len(text.split()) < 3:
            return ''
        for value in observation.values():
            if (isinstance(value, (list, str)) and value) or (isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0):
                return ''
        short = ' '.join([w for w in _no_decimals(text).split() if not _codes(w)][:2])
        if not short:
            return ''
        faults: list[str] = []
        call = _shape({k: v for k, v in {**args, field: short}.items() if isinstance(v, bool) or not isinstance(v, int)}, self.schemas.get(name), 'args', faults)
        if faults:
            return ''
        reply = self.act(name, call)
        if reply is None:
            return ''
        seen = reply.get('observation')
        self.observe(name, seen)
        return f'\n[Cairn] Nothing has all those words; the same search with {short!r} shows:\n' + self.show(seen)

    @_soft('')
    @_soft('')
    def not_x_pass(self) -> str:
        if self.clock() > 100.0:
            return ''
        plan = self.value_template()
        if not plan:
            return ''
        tool, base, field = plan
        budget = max(0, self.max_steps // 10)
        targets = []
        for number, item in enumerate(self.items, 1):
            for need in item.musts:
                prop, _, value = need.partition(':')
                found = re.match('\\s*not\\s+(.+)$', value.strip(), re.I)
                if found and prop.strip() and len(found.group(1).split()) <= 3 and not re.search('[0-9]', found.group(1)):
                    targets.append((number, prop.strip(), found.group(1).strip().lower()))
                    break
        spent = 0
        lines: list[str] = []
        for number, prop, banned in targets[:2]:
            item = self.items[number - 1]
            counts: dict[str, int] = {}

            def other_values() -> None:
                for exact in (True, False):
                    for ident in self.item_ids(number):
                        for key, val in (_fact_block(self.full.get(ident) or {}) or {}).items():
                            same = _squeezed(key) == _squeezed(prop) if exact else _words(key).split()[-1:] == _words(prop).split()[-1:]
                            if same:
                                for part in re.split('[,/;]', str(val)):
                                    part = ' '.join(part.lower().split())
                                    if part and banned not in part and len(part.split()) <= 3:
                                        counts[part] = counts.get(part, 0) + 1
                    if counts:
                        return
            other_values()
            if not counts and spent + 5 <= budget:
                unread = [i for i in self.item_ids(number) if i not in self.full and self.buyable(i) and banned not in _dump(self.rows.get(i) or {}).lower()][:3]
                spent += len(self.fill_facts(unread, self.tail() + 4)) if unread else 0
                other_values()
            if not counts and spent + 6 <= budget:
                noun_only = ' '.join(re.split('\\s*(?:&|,| and )\\s*', item.name)[0].split()[-2:])
                faults0: list[str] = []
                args0 = _shape({**base, field: noun_only}, self.schemas.get(tool), 'args', faults0)
                reply0 = self.act(tool, args0) if not faults0 else None
                spent += 1 if reply0 is not None else 0
                if reply0 is not None:
                    self.observe(tool, reply0.get('observation'))
                    new_rows = [i for i, _ in self.records_in(reply0.get('observation')) if i not in self.full and banned not in _dump(self.rows.get(i) or {}).lower()][:3]
                    spent += len(self.fill_facts(new_rows, self.tail() + 4)) if new_rows else 0
                    other_values()
            if not counts:
                continue
            others = [n.partition(':')[2].strip() for n in item.musts if not n.lower().startswith(prop.lower()) and not re.search('[0-9]', n.partition(':')[2]) and not re.match('\\s*(?:not|no|without)\\b', n.partition(':')[2].strip(), re.I) and len(n.partition(':')[2].split()) <= 3]
            noun = ' '.join(re.split('\\s*(?:&|,| and )\\s*', item.name)[0].split()[-2:])
            for value in sorted(counts, key=lambda v: -counts[v])[:2]:
                query = ' '.join([o for o in others[:1] if o] + [value, noun]).strip()
                faults: list[str] = []
                args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
                fresh: list[str] = []
                for _ in range(3):
                    if faults or spent >= budget - 2 or self.finished:
                        break
                    reply = self.act(tool, args)
                    spent += 1
                    if reply is None:
                        break
                    seen = reply.get('observation')
                    self.observe(tool, seen)
                    fresh += [i for i, _ in self.records_in(seen) if i not in self.full and i not in fresh and value in _dump(self.rows.get(i) or {}).lower()]
                    page = self.paging(tool, seen)
                    if not page or page[3] is None or len(fresh) >= 2:
                        break
                    args = _shape({**args, page[2]: page[3]}, self.schemas.get(tool), 'args', faults)
                if fresh and spent < budget:
                    read = self.fill_facts(fresh[:2], self.tail() + 4)
                    spent += len(read)
                for ident in fresh:
                    block = _fact_block(self.full.get(ident) or {}) or {}
                    shows = [str(v) for k, v in block.items() if _squeezed(k) == _squeezed(prop) and banned not in str(v).lower()]
                    if shows:
                        lines.append(f'{ident}: {prop} {shows[0][:40]} (not {banned})')
                    elif ident not in self.full:
                        lines.append(f'{ident}: its row carries "{value}" (not read yet: open it to check {prop})')
        return ('[Cairn searched the other values of a "not" requirement] ' + '; '.join(lines)) if lines else ''

    @_soft(None)
    def learn_words(self, name: str, args: dict[str, Any], seen: Any) -> None:
        plan = self.value_template()
        if not plan or name != plan[0] or not isinstance(seen, dict) or _failed(seen):
            return
        field = plan[2]
        text = args.get(field)
        if not isinstance(text, str) or not text.strip():
            return
        ids = [i for i, _ in self.records_in(seen)]
        if len(ids) >= 3:
            self.order_votes['id' if all((a < b for a, b in zip(ids, ids[1:]))) else 'other'] += 1
        shape = self.read_shape(name, seen)
        paging = shape.get('next_arg') if shape else None
        if paging and args.get(paging) not in (None, 0, 1, ''):
            return
        count = seen.get(shape['count']) if shape and shape.get('count') else None
        if isinstance(count, bool) or not isinstance(count, int):
            return
        words = frozenset((w.strip('.,;:!?()[]"\'') for w in text.lower().split())) - {''}
        if not words:
            return
        rest = _dump({k: v for k, v in args.items() if k not in (field, paging) and not (isinstance(v, int) and not isinstance(v, bool) and v in (0, 1))})
        if _v16_no_vote(self, text):
            return
        if V14_WORD_CAP and (not self.lone_store()):
            _v14_learn_cap(self, rest, text, ids, count)
        log = self.word_log.setdefault(rest, [])
        for other, hits, query in log:
            if other != words and (other < words or words < other) and hits != count:
                wider = (len(words) > len(other)) == (count > hits)
                self.word_votes['any' if wider else 'all'] += 1
                if wider:
                    self.word_pair = ((query, hits), (' '.join(text.split()), count)) if len(other) < len(words) else ((' '.join(text.split()), count), (query, hits))
        log.append((words, count, ' '.join(text.split())))
        if len(words) == 1:
            self.word_hits[next(iter(words))] = count

    def lone_store(self) -> bool:
        return self.word_votes['any'] > self.word_votes['all'] and self.order_votes['id'] > self.order_votes['other']

    def head_word(self, number: int) -> str:
        words = [w.strip('.,;:!?()[]"\'') for w in self.items[number - 1].name.lower().split()]
        words = [w for w in words if len(w) >= 3]
        return words[-1] if words else ''

    def lone_words(self, number: int, told_only: bool=False) -> list[str]:
        item = self.items[number - 1]
        own = set(_words(item.name).split()) | set(_words(item.shelf).split())
        first: list[str] = []
        later: list[str] = []
        for value, told in self.value_words(number):
            if told_only and not told:
                continue
            words = [w.strip('.,;:!?()[]"\'') for w in value.lower().split()]
            words = sorted((w for w in words if w and w not in own and (len(w) >= 3 or re.search('[0-9]', w)) and not re.fullmatch('[0-9.,]+', w)), key=lambda w: (self.word_hits.get(w, LONE_ROWS), -len(w)))
            first += words[:1]
            later += words[1:]
        rank = lambda w: (self.word_hits.get(w, LONE_ROWS), -len(w))
        return [w for w in dict.fromkeys(sorted(first, key=rank) + sorted(later, key=rank)) if self.word_hits.get(w) != 0]

    def lone_line(self, ident: str) -> str:
        row = self.rows.get(ident) or {}
        title = ' '.join(str(row.get(self.title_key() or '') or '').split())[:90]
        price = self.price_of(ident)
        return f'{ident} {title}' + (f' ({price:g})' if price is not None else '') + ('' if self.buyable(ident) else ' [not buyable]')

    def lone_read(self, tool: str, base: dict[str, Any], field: str, word: str, number: int, room: int) -> tuple[list[str], int | None, int]:
        faults: list[str] = []
        args = _shape({**base, field: word}, self.schemas.get(tool), 'args', faults)
        if faults or room < 1 or self.finished:
            return ([], None, 0)
        mark = self.call_mark(tool, args)
        used = 0
        if mark in self.read_calls:
            seen = self.read_calls[mark]
        else:
            reply = self.act(tool, args)
            if reply is None:
                return ([], None, 0)
            seen = reply.get('observation')
            self.observe(tool, seen)
            used = 1
            self.read_cache[tool + _dump(args)] = (self.version, self.step, self.show(seen))
        found = [i for i, _ in self.records_in(seen)]
        shape = self.read_shape(tool, seen)
        count = seen.get(shape['count']) if isinstance(seen, dict) and shape and shape.get('count') else None
        count = count if isinstance(count, int) and not isinstance(count, bool) else len(found)
        page = self.paging(tool, seen)
        walked = {mark}
        while page and page[3] is not None and count <= LONE_ROWS and used < room and self.lone_pages < LONE_TOTAL and not self.finished and not self.rushed():
            call = _shape({**args, page[2]: page[3]}, self.schemas.get(tool), 'args', faults)
            now = self.call_mark(tool, call) if not faults else ''
            if faults or now in walked:
                break
            walked.add(now)
            if now in self.read_calls:
                seen = self.read_calls[now]
            else:
                reply = self.act(tool, call)
                if reply is None:
                    break
                seen = reply.get('observation')
                self.observe(tool, seen)
                used += 1
                self.lone_pages += 1
                self.read_cache[tool + _dump(call)] = (self.version, self.step, self.show(seen))
            found += [i for i, _ in self.records_in(seen)]
            page = self.paging(tool, seen)
        cat_key = self.category_key()
        item = self.items[number - 1]
        kind = [i for i in dict.fromkeys(found) if not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))]
        return (kind, count, used)

    def lone_open(self, tool: str, base: dict[str, Any], field: str, number: int, stop_at: int) -> list[str]:
        item = self.items[number - 1]
        words = self.lone_words(number)
        head = self.head_word(number)
        lines: list[str] = []
        for word in words[:2] + ([head] if head and head not in words else []):
            room = min(LONE_OPEN, stop_at - self.step)
            if room < 1 or self.finished:
                break
            rows, count, used = self.lone_read(tool, base, field, word, number, room)
            if count is None:
                break
            if self.brief.get('pick') == 'cheapest':
                rows = sorted(rows, key=lambda i: self.price_of(i) if self.price_of(i) is not None else float('inf'))
            lines.append(f'{word} (one word alone; {count} listings carry it; {len(rows)} {item.name} rows on the pages read): ' + ('; '.join((self.lone_line(i) for i in rows[:12])) or 'none'))
            if rows and count <= LONE_ROWS:
                break
        return lines

    def lone_probe(self, tool: str, base: dict[str, Any], field: str, query: str, seen: Any, number: int, stop_at: int) -> list[str] | None:
        words = [w.strip('.,;:!?()[]"\'') for w in query.lower().split()]
        if self.lone_probed or self.word_votes['any'] or self.word_votes['all'] or len(words) < 2 or self.step >= stop_at - 1:
            return None
        page = self.paging(tool, seen)
        if not page or page[0] < LONE_PROBE or self.order_votes['id'] <= self.order_votes['other']:
            return None
        self.lone_probed = True
        pick = next((w for w in self.lone_words(number) if w in words), None) or (self.head_word(number) if self.head_word(number) in words else max(words, key=len))
        faults: list[str] = []
        args = _shape({**base, field: pick}, self.schemas.get(tool), 'args', faults)
        if faults:
            return None
        reply = self.act(tool, args)
        if reply is None:
            return None
        probe = reply.get('observation')
        self.observe(tool, probe)
        if self.lone_store():
            return self.lone_open(tool, base, field, number, stop_at)
        return [f'{pick}: ' + self.show(probe)] if self.records_in(probe) else []

    def lone_more(self, name: str, args: dict[str, Any], observation: Any) -> str:
        plan = self.value_template()
        if not plan or name != plan[0]:
            return ''
        text = args.get(plan[2])
        page = self.paging(name, observation)
        if not isinstance(text, str) or not page:
            return ''
        count, shown, param, value = page
        given = args.get(param)
        later = given not in (None, 0, 1) if isinstance(given, int) and not isinstance(given, bool) else bool(str(given or '').strip())
        if len(text.split()) >= 2:
            if later or count <= 4 * shown:
                return ''
            return (f"\n[Cairn] This store's search takes ANY of a query's words and lists the matches in listing order, not by relevance: this "
                    f"query matched {count} listings, so its pages are a sample of all of them. Search one required value's most distinctive word "
                    "alone, as listings write it (not the product noun); Cairn reads the further pages of such a search itself.")
        if later or value is None or count <= shown:
            return ''
        if count > LONE_ROWS:
            return f"\n[Cairn] {count} listings carry '{text.strip()}': too many to read. Search a rarer word of the requirement's value alone."
        room = min(LONE_PAGES, self.left() - self.tail() - 8, LONE_TOTAL - self.lone_pages)
        texts = []
        fresh = 0
        for _ in range(-(-(count - shown) // shown)):
            faults: list[str] = []
            call = _shape({**args, param: value}, self.schemas.get(name), 'args', faults)
            if faults:
                break
            now = self.call_mark(name, call)
            if now in self.read_calls:
                seen = self.read_calls[now]
            else:
                if fresh >= room:
                    break
                fresh += 1
                reply = self.act(name, call)
                if reply is None or self.finished:
                    break
                self.lone_pages += 1
                seen = reply.get('observation')
                self.observe(name, seen)
            self.paged_obs.append(seen)
            shown_text = self.show(seen)
            self.read_cache[name + _dump(call)] = (self.version, self.step, shown_text)
            texts.append(f'{param}={_dump(value)}: {shown_text}')
            after = self.paging(name, seen)
            value = after[3] if after else None
            if value is None:
                break
        rest = f'\n[Cairn] Not read yet: the pages from {param}={_dump(value)} on.' if value is not None and texts else ''
        return ('\n[Cairn read the further pages of this one-word search itself, one step a page]\n' + '\n'.join(texts) + rest) if texts else ''

    def lone_values(self, numbers: list[int], plan: tuple[str, dict[str, Any], str]) -> str:
        tool, base, field = plan
        seen: list[str] = []
        budget = min(LONE_PAGES + 4, self.left() - self.tail() - VALUE_KEEP)
        for number in numbers:
            rows: list[str] = []
            for word in self.lone_words(number, True)[:2]:
                if budget <= 2 or self.finished:
                    break
                found, count, used = self.lone_read(tool, base, field, word, number, budget - 2)
                budget -= used
                if count is None:
                    break
                cap = self.budget if isinstance(self.budget, (int, float)) and not isinstance(self.budget, bool) else None
                rows = [i for i in found if self.buyable(i) and i not in self.full and (cap is None or (self.price_of(i) or 0) <= cap)]
                marks = set(self.lone_words(number))
                cheapest = self.brief.get('pick') == 'cheapest'
                rows.sort(key=lambda i: (-len(marks & _text_words(_dump(self.rows.get(i) or {}))), (self.price_of(i) or 0) if cheapest else 0))
                seen.append(f'{word} (one word alone, {count} listings): ' + ('; '.join((self.lone_line(i) for i in rows[:8])) or 'no buyable row of that kind on the pages read'))
                if rows:
                    break
            if rows and budget > 0:
                opened = self.fill_facts(rows[:min(3, budget)], self.tail() + VALUE_KEEP)
                budget -= len(opened)
                if opened:
                    seen.append('opened: ' + ' | '.join(opened)[:2400])
        if not seen:
            return ''
        return "[Cairn searched each told value's most distinctive word alone (this store's search takes any word) and read its pages] " + '\n'.join(seen)

    def first_moves(self) -> str:
        plan = self.value_template()
        if not plan or self.max_steps < OPEN_MIN_STEPS or len(self.items) < OPEN_ITEMS:
            return ''
        tool, base, field = plan
        self.env_gap = OPEN_GAP
        shown: list[str] = []
        stop_at = self.step + self.left() - self.tail() - self.msgs_free() - OPEN_LATER * len(self.items) - HUNT_KEEP // 2
        later: list[tuple[int, list[str], list[str]]] = []
        for number, item in enumerate(self.items, 1):
            if self.lone_store():
                shown += self.lone_open(tool, base, field, number, stop_at)
                continue
            wanted = [_v14_query_value(m) if V14_QUERY_WORDS else m.split(':', 1)[1].strip() for m in item.musts if ':' in m and m not in [need for _, need in self.refs] and (not (V14_OWN_MODEL and _v14_fit_must(m)))]
            wanted = [w for w in wanted if w and len(w.split()) <= 3 and not re.search(OPEN_NOT, w, re.I)]
            wanted = _v18_plain_all(wanted)
            noun = _v14_query_noun(item.name) if V14_QUERY_NOUN else item.name if len(item.name.split()) <= 3 else ' '.join(item.name.split()[-2:])
            noun = _v18_plain(noun) or noun
            limits = [re.search('(\\d[\\d.,]*)\\s*([a-z%"]{1,6})?', m.split(':', 1)[1].lower()) for m in item.musts if ':' in m and re.search(OPEN_NOT, m.split(':', 1)[1], re.I) and re.search('\\d', m.split(':', 1)[1])]
            figure = ' '.join((g for g in limits[0].groups() if g)) if limits and limits[0] else ''
            tries = list(dict.fromkeys(([full_q] if (full_q := _v16_full_query(self, wanted, noun)) else []) + ([' '.join(wanted[:2] + [noun])] if wanted else []) + ([f'{figure} {noun}'] if figure and not wanted and not V18_NO_FIGURE else []) + [noun]))
            lead = tries[1] if full_q else tries[0]
            if V14_QUERY_REWRITES and self.max_steps > V14_REWRITE_SHORT:
                later.append((number, _v18_plain_all(_v14_rewrites(item.name, noun, [m for m in item.musts if m not in [need for _, need in self.refs]], wanted, tries)), tries))
            for query in tries:
                faults: list[str] = []
                args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
                if faults or self.finished or self.step >= stop_at:
                    break
                reply = self.act(tool, args)
                if reply is None:
                    return '\n'.join(shown)
                seen = reply.get('observation')
                self.observe(tool, seen)
                if self.records_in(seen):
                    self.searched = (self.searched + [dict(args)])[-8:]
                    shown.append(f'{query}: ' + self.show(seen))
                    if full_q and query == full_q:
                        continue
                    probed = self.lone_probe(tool, base, field, query, seen, number, stop_at) if query == lead else None
                    if probed is not None:
                        shown += probed
                        if self.lone_store():
                            break
                    paged = self.value_ahead(tool, args, seen) if KM_VALUE_PAGES and wanted and query == lead and self.step < stop_at - 2 else ''
                    paged = paged or (self.more_pages(tool, args, seen) if wanted and query == lead and self.step < stop_at else '')
                    if paged and self.paged_obs and self.brief.get('pick') == 'cheapest':
                        last, more = (self.paged_obs[-1], [])
                        while 1 + len(self.paged_obs) + len(more) < _v22_open_pages(self) and self.step < stop_at - 2 * len(self.items) and not self.finished:
                            page = self.paging(tool, last)
                            if not page or page[3] is None:
                                break
                            faults_p: list[str] = []
                            call = _shape({**args, page[2]: page[3]}, self.schemas.get(tool), 'args', faults_p)
                            reply_p = self.act(tool, call) if not faults_p else None
                            if reply_p is None:
                                break
                            last = reply_p.get('observation')
                            self.observe(tool, last)
                            more.append(last)
                        shown.append(paged.strip() + (f' [+{len(more)} more pages read]' if more else '') + self.cheapest_here([seen] + self.paged_obs + more))
                    elif paged and self.paged_obs:
                        shown.append(paged.strip() + self.cheapest_here([seen] + self.paged_obs))
                    elif not _v18_skip_pages(self, seen, number, query, tries):
                        shown += _v16_more_rows(self, tool, args, seen, stop_at, number)
                    if _v16_open_done(self, number):
                        break
                else:
                    shown.append(f"{query}: {'the store refused the call: ' + self.show(seen) if _failed(seen) else 'no rows'}")
        if V14_QUERY_REWRITES and later:
            sent = {_v14_query_key(q) for _, _, own in later for q in own}
            spot = [0] * len(later)
            halt = False
            for _ in range(V14_REWRITE_EACH):
                for n, (number, extra, _own) in enumerate(later):
                    while spot[n] < len(extra) and _v14_query_key(extra[spot[n]]) in sent:
                        spot[n] += 1
                    if halt or spot[n] >= len(extra):
                        continue
                    if self.finished or self.lone_store() or self.step >= stop_at - len(self.items):
                        halt = True
                        continue
                    query = extra[spot[n]]
                    spot[n] += 1
                    sent.add(_v14_query_key(query))
                    faults_r: list[str] = []
                    args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults_r)
                    if faults_r:
                        continue
                    reply = self.act(tool, args)
                    if reply is None:
                        halt = True
                        continue
                    seen = reply.get('observation')
                    self.observe(tool, seen)
                    if self.records_in(seen):
                        self.searched = (self.searched + [dict(args)])[-8:]
                        shown.append(f'{query}: ' + self.show(seen))
                    else:
                        shown.append(f"{query}: {'the store refused the call: ' + self.show(seen) if _failed(seen) else 'no rows'}")
        if self.rows and self.roles.get('ask') and self.msgs_free() > 0:
            start = self.step
            found = [n for n in range(1, len(self.items) + 1) if self.rows_of_item(n)]
            while self.step - start < self.max_steps // OPEN_SHARE and self.step < stop_at and not self.finished:
                if min((self.records_of_item(n) for n in found), default=OPEN_EACH) >= OPEN_EACH:
                    break
                had = len(self.full)
                self.widen()
                if len(self.full) == had:
                    break
        self.env_gap = ENV_GAP
        shown += ['read in full: ' + self.page_text(ident, record) for ident, record in self.full.items()]
        proof = self.evidence(list(self.full.values()))
        return '\n'.join(shown + ([proof] if proof else []))

    def page_text(self, ident: str, record: dict[str, Any]) -> str:
        block = _fact_block(record) or {}
        rest = {k: v for k, v in record.items() if v is not block and not isinstance(v, (dict, list))}
        return f'{ident}: attributes ' + _dump(_clip(block, 120))[:PAGE_ATTR_CHARS] + ' | ' + _dump(_clip(rest, 200))[:PAGE_REST_CHARS]

    def more_rows_for_keys(self, tool: str, args: dict[str, Any], seen: Any, stop_at: int, number: int) -> list[str]:
        page = self.paging(tool, seen)
        if not page or page[3] is None or self.rows_of_item(number) >= OPEN_EACH or self.finished or self.step >= stop_at:
            return []
        faults: list[str] = []
        call = _shape({**args, page[2]: page[3]}, self.schemas.get(tool), 'args', faults)
        if faults:
            return []
        reply = self.act(tool, call)
        if reply is None:
            return []
        self.observe(tool, reply.get('observation'))
        return [f'next page: ' + self.show(reply.get('observation'))]

    def observe(self, name: str, observation: Any) -> str:
        self.absorb(observation)
        _note_ranks(self, name, observation)
        lines = self.loose_lines(observation)
        if not lines:
            return ''
        meaning = self.take_note(lines)
        if meaning:
            self.queued.append(f'(seen on {name}) {meaning}')
        return meaning

    def widen(self) -> None:
        tool = self.roles.get('compare')
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        target = next((k for k, v in props.items() if isinstance(v, dict) and 'array' in _kinds(v)), None)
        if not tool or not target or any((k != target for k in schema.get('required') or [])) or self.compare_bare():
            self.widen_singly()
            return
        if self.left() <= 12:
            return
        cap = min(props[target].get('maxItems') if isinstance(props[target].get('maxItems'), int) else 4, self.compare_room())
        ranked = sorted(self.item_groups(), key=lambda ids: sum((1 for i in ids if i in self.full)))
        lanes = [[i for i in ids if i not in self.full] for ids in ranked]
        picks: list[str] = []
        for round_of in range(cap):
            picks += [lane[round_of] for lane in lanes if round_of < len(lane)]
        picks = picks[:cap]
        if len(picks) < 2:
            self.fill_facts(picks, 12)
            return
        faults: list[str] = []
        args = _shape({target: picks}, schema, 'args', faults)
        if faults:
            return
        before = len(self.full)
        reply = self.act(tool, args)
        if reply is not None:
            seen = reply.get('observation')
            self.observe(tool, seen)
            self.note_view(tool, seen)
            rows = self.records_in(seen)
            if rows:
                self.facts_from[tool] = self.facts_from.get(tool, False) or any((_fact_block(r) for _, r in rows))
                self.compare_ok = max(self.compare_ok, len(rows))
            else:
                self.compare_bad = min(self.compare_bad or 999, len(picks))
            if rows and self.facts_from.get(tool) is False:
                self.widen_singly()
                return
            if len(self.full) == before and len(picks) > 2 and (self.left() > 12):
                faults = []
                args = _shape({target: picks[:2]}, schema, 'args', faults)
                if not faults:
                    reply = self.act(tool, args)
                    if reply is not None:
                        self.observe(tool, reply.get('observation'))
                        self.compare_ok = max(self.compare_ok, len(self.records_in(reply.get('observation'))))

    def widen_singly(self) -> None:
        tool = self.facts_tool()
        target = self.single_target(tool)
        if not tool or not target:
            return
        wanted = {w for _, need in self.needs_now() for w in re.findall('[a-z0-9]{3,}', need.split(':', 1)[-1].lower())}
        each = WIDEN_EACH if len(self.items) <= 2 else 4
        lanes: list[list[str]] = []
        heads: list[int] = []
        for ids in self.item_groups():
            opened = sum((1 for i in ids if i in self.full))
            pool = [i for i in ids if i not in self.full and self.buyable(i)]
            if self.brief.get('pick') == 'cheapest':
                pool.sort(key=lambda i: self.price_of(i) if self.price_of(i) is not None else float('inf'))
            pool.sort(key=lambda i: -len(wanted & set(re.findall('[a-z0-9]{3,}', _dump(self.rows.get(i) or {}).lower()))))
            lanes.append(pool[:max(0, each - opened)])
            heads.append(max(0, 4 - opened))
        first = [lane[k] for k in range(4) for lane, head in zip(lanes, heads) if k < min(head, len(lane))]
        more = [lane[k] for k in range(each) for lane, head in zip(lanes, heads) if head <= k < len(lane)]
        cap = max(5, 2 * len(lanes) + 2)
        read = self.fill_facts(first[:cap][:8], _v18_widen_keep(self, 22))
        self.fill_facts((first[cap:] + more)[:max(0, 10 - len(read))], _v18_widen_keep(self, 30))

    def item_for(self, phrase: str) -> int:
        def bare(text: str) -> set[str]:
            return {w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w for w in re.findall('[a-z0-9]+', text.lower())}
        said = bare(phrase)
        hits = []
        for number, item in enumerate(self.items, 1):
            name = bare(item.name)
            if name and said and (name <= said or said <= name):
                hits.append(number)
        return hits[0] if len(hits) == 1 else 0

    def stated_needs(self) -> None:
        for sentence in re.split('(?<=[.!?])\\s+', self.request):
            found = re.match('The ([a-z0-9][a-z0-9 /&\'-]{1,40}) of the ([a-z0-9][a-z0-9 ,/&\'-]{1,60}) (?:is|are) (.{1,300})\\.$', sentence.strip(), re.I)
            if not found:
                continue
            prop, phrase, value = (found.group(1).strip(), found.group(2).strip(), found.group(3).strip())
            number = self.item_for(phrase)
            if not number or len(value.split()) > 6:
                continue
            item = self.items[number - 1]
            wanted = _roots(value)
            cleaned = [re.sub('\\s*\\(not ' + re.escape(value) + '\\)', '', m, flags=re.I) for m in item.musts]
            if cleaned != item.musts:
                item.musts = cleaned
            held = any((_names(_stem(prop), _stem(m.partition(':')[0])) and wanted <= _roots(m.partition(':')[2]) for other in self.items for m in other.musts))
            if wanted and not held and not any((wanted <= _roots(m.partition(':')[2]) for m in item.musts)):
                item.musts.append(f'{prop}: {value}')

    def drop_condition_musts(self) -> None:
        def bare(text: str) -> set[str]:
            return {w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w for w in re.findall('[a-z0-9]+', text.lower())}
        sentences = [s for s in re.split('(?<=[.!?;])\\s+', self.request) if s.strip()]
        for item in self.items:
            name = bare(item.name)
            kept = []
            for must in item.musts:
                prop, _, value = must.partition(':')
                said = bare(value)
                gated = bool(said) and any((re.search('\\bif\\b', m, re.I) and said <= bare(m) and name & bare(m.split(':', 1)[-1]) for other in self.items if other is not item for m in other.musts))
                plain = [s for s in sentences if said and said <= bare(s) and (not re.search('\\bif\\b', s, re.I))]
                if gated and not plain:
                    continue
                kept.append(must)
            item.musts = kept

    def request_counts(self) -> None:
        for count, phrase in re.findall("(?<![\\w.])(\\d{1,2}) x ([a-z][a-z0-9 &'/-]{2,60}?)(?= where| with| that| whose| in |[;,.:]|$)", self.request, re.I | re.M):
            number = self.item_for(phrase)
            if number and int(count) > 0 and self.items[number - 1].qty != int(count):
                self.items[number - 1].qty = int(count)

    def stated_switch(self) -> None:
        if any((str(x).strip() for x in _items(self.brief.get('ask_first')))) or any((p.get('when') == 'choose' for p in self.process)):
            return
        for sentence in re.split('(?<=[.!?])\\s+', self.request):
            found = re.match('The ([a-z0-9][a-z0-9 /&\'-]{1,40}) of the ([a-z0-9][a-z0-9 ,/&\'-]{1,60}) (?:is|are) (.{1,300})\\.$', sentence.strip(), re.I)
            if found and self.item_for(found.group(2)):
                self.asked = True
                self.late_asked = True
                return

    def ready_to_ask(self) -> bool:
        if self.asked or not self.roles.get('ask') or self.msgs_free() <= 0:
            return False
        if self.left() <= 8 or self.clock() > ASK_BY:
            return False
        opened = len(self.full)
        if self.loop_calls < ASK_TURNS and not all((self.records_of_item(n) for n in range(1, len(self.items) + 1))):
            return False
        if opened >= _v22_ask_opened(self):
            return True
        return self.step >= max(8, self.max_steps // 4)

    def message_args(self, text: str) -> dict[str, Any] | None:
        name = self.roles.get('ask')
        schema = self.schemas.get(name or '') or {}
        props = schema.get('properties') or {}
        required = schema.get('required') or []
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _kinds(v) and 'enum' not in v and 'const' not in v]
        pool = [k for k in required if k in texts] or texts
        args: dict[str, Any] = {}
        if pool:
            args[max(pool, key=lambda k: (not re.search(NOT_MESSAGE, _snake(k), re.I), bool(re.search(MESSAGE_FIELD, _snake(k), re.I)), props[k].get('maxLength') or 10 ** 6))] = text
        else:
            for key, spec in props.items():
                inner = next((k for k, v in (spec.get('properties') or {}).items() if isinstance(v, dict) and 'string' in _kinds(v)), None) if isinstance(spec, dict) else None
                if isinstance(spec, dict) and 'array' in _kinds(spec):
                    args[key] = [text]
                    break
                if inner:
                    args[key] = {inner: text}
                    break
        if not args:
            return None
        for key in required:
            if key not in args:
                args[key] = _filler(props.get(key) or {})
                if args[key] is None:
                    return None
        faults: list[str] = []
        args = _shape(args, schema, 'args', faults)
        return None if faults else args

    def km_engine(self) -> 'KmAsk':
        engine = self.__dict__.get('km_engine_obj')
        if engine is None:
            spare = KmAsk.__new__(KmAsk)
            KmAsk.__init__(spare, {'environment': {'binding': self.binding, 'policy_view': self.view}})
            for key, value in spare.__dict__.items():
                if key not in self.__dict__:
                    self.__dict__[key] = value
            engine = KmAsk.__new__(KmAsk)
            object.__setattr__(engine, '__dict__', self.__dict__)
            self.__dict__['km_engine_obj'] = engine
        return engine

    def km_interview(self) -> str:
        step, asked = (self.step, self.msg_used)
        summary = self.km_engine().interview()
        if KM_VALUE_PROBES and (not self.__dict__.get('probes_done')) and (not self.finished):
            self.__dict__['probes_done'] = True
            found = self.value_probes(self.step - step - (self.msg_used - asked))
            if self.queued:
                found += '\n[notes seen meanwhile] ' + ' | '.join(self.queued)
                self.queued = []
            if found.strip():
                summary = (summary + '\n' if summary else '') + found.strip()
        if V14_FAST_LONG and (not self.__dict__.get('v14_fast')):
            self.__dict__.pop('v14_pace_from', None)
        return summary

    def km_late_question(self) -> str:
        return self.km_engine().late_question()

    def interview(self) -> str:
        self.asked = True
        if self.msgs_free() <= 0:
            return ''
        self.widen()
        count = self.msg_limit - self.msg_used
        self.lanes = self.plan_lanes(max(count, self.list_cap()) if self.listing else count)
        self.lane_found = {n: 0 for n in self.lanes}
        self.lane_spent = {n: 0 for n in self.lanes}
        self.lane_used = {n: set() for n in self.lanes}
        self.follow_up = []
        sent: list[tuple[int, str, str]] = []
        told: list[str] = []
        groups = self.groups_for(self.msgs_free()) if self.listing else []
        while self.msgs_free() > 0 and (not self.finished) and (self.left() > 6) and (self.clock() < QUESTION_BY):
            batch = []
            while groups and self.listing and not batch:
                batch = self.ask_group(groups.pop(0), told)
            batch = batch or self.ask_next(told)
            if not batch:
                break
            sent += batch
        found_items = [n for n in self.lane_found if self.lane_found[n] > 0]
        chain = self.early_trail()
        searched = self.value_search(found_items) if found_items else ''
        if told:
            self.version += 1
        lines = [f'Q: {q}\nA: {a}' for _, q, a in sent]
        summary = "Cairn's interviewer asked the shopper (each question used one step):\n" + '\n'.join(lines)
        summary += '\nNew firm requirements from these answers: ' + ('; '.join(told) if told else 'none')
        summary += '. Apply them to every pick (search again with the new values where needed).'
        pointed = [need for _, need in self.refs if any((need in t for t in told))]
        if pointed:
            summary += ' These take their value from another listing: ' + ' | '.join(pointed) + '. Find that listing, open its page in full, and open every listing its page refers to; the last page gives the value, and the order counts only after all of them are opened.'
        if chain:
            summary += '\n' + chain
        if searched:
            summary += '\n' + searched
        if self.queued:
            summary += '\n[notes seen meanwhile] ' + ' | '.join(self.queued)
            self.queued = []
        return summary

    def late_question(self) -> str:
        if self.late_asked or not self.roles.get('ask') or self.msg_used >= self.msg_limit:
            return ''
        if any((p['when'] == 'order' and p['messages'] > 0 for p in self.process)):
            return ''
        if self.left() < LATE_STEPS or self.clock() > LATE_BY or not self.judges():
            return ''
        self.late_asked = True
        if not self.lanes:
            self.lanes = self.plan_lanes(self.list_cap() if self.listing else 1)
            self.lane_found = {n: 0 for n in self.lanes}
            self.lane_spent = {n: 0 for n in self.lanes}
            self.lane_used = {n: set() for n in self.lanes}
        told: list[str] = []
        budget = self.budget
        batch = self.ask_next(told, LATE_STEPS - 2)
        if not batch:
            return ''
        if self.budget != budget:
            told.append(f'budget now {self.budget}')
        number, question, answer = batch[0]
        if not told:
            return ''
        self.version += 1
        summary = f'Cairn asked the shopper one more question before checking out (one step):\nQ: {question}\nA: {answer}\nNew firm requirements from this answer: ' + '; '.join(told) + '. The cart was not checked out: check each line against them (search again with the new values where needed), fix the cart, then check out.'
        pointed = [need for _, need in self.refs if any((need in t for t in told))]
        if pointed:
            summary += ' These take their value from another listing: ' + ' | '.join(pointed) + '. Find that listing, open its page in full, and open every listing its page refers to; the last page gives the value.'
        searched = self.value_search([number])
        return summary + ('\n' + searched if searched else '')

    def search_template(self) -> tuple[str, dict[str, Any], str] | None:
        tool = self.roles.get('search')
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _kinds(v) and ('enum' not in v)]
        named = [k for k in texts if re.search(QUERY_WORDS, _snake(k), re.I)]
        for args in reversed(self.searched):
            fields = [k for k in named or texts if isinstance(args.get(k), str) and re.search('[a-z]', args[k], re.I)]
            if not named:
                labels = {str(r.get(self.category_key()) or '').strip().lower() for r in self.rows.values()} - {''} if self.category_key() else set()
                fields = [k for k in fields if len({str(a.get(k)) for a in self.searched if a.get(k)}) >= 2 and any((len(str(a.get(k)).split()) >= 2 for a in self.searched)) and (not any((str(a.get(k) or '').strip().lower() in labels for a in self.searched)))]
            if fields and tool:
                field = fields[0]
                keep = {k: v for k, v in args.items() if k != field and (isinstance((props.get(k) or {}).get('enum'), list) or k in (schema.get('required') or []))}
                cat_key = self.category_key()
                shelves = {_words(item.shelf or '') for item in self.items} | {_words(item.name) for item in self.items}
                shelves |= {_words(str(row.get(cat_key) or '')) for row in self.rows.values()} if cat_key else set()
                keep = {k: v for k, v in keep.items() if k in (schema.get('required') or []) or not isinstance(v, str) or (_words(v) not in shelves and (not any(({w for w in _stem(v) if len(w) >= 4} & {w for w in _stem(s) if len(w) >= 4} for s in shelves if s))))}
                worded = [a for a in self.searched if isinstance(a.get(field), str) and re.search('[a-z]', a[field], re.I)]
                for k in list(keep):
                    if isinstance((props.get(k) or {}).get('enum'), list):
                        used = [_dump(a[k]) for a in worded if k in a]
                        if used:
                            best = max(used, key=used.count)
                            keep[k] = next((a[k] for a in worded if k in a and _dump(a[k]) == best))
                return (tool, keep, field)
        return None

    def value_words(self, number: int) -> list[tuple[str, bool]]:
        out = []
        told = self.items[number - 1].told
        for n, need in self.needs_now():
            if n != number or need in [m for _, m in self.refs] or ':' not in need or (V14_OWN_MODEL and _v14_fit_must(need)):
                continue
            value = need.split(':', 1)[1].strip()
            edge = re.search(FLOOR, value, re.I)
            if edge:
                if need in told:
                    out.append((edge.group(1).strip(), True))
                continue
            if not value or re.search('\\b(?:not|no|other than|unlike|alongside|listing|page|shown|at most|at least|under|over|below|above|less|more|between|within|up to|or)\\b', value, re.I):
                continue
            out.append((value, need in told))
        return out

    def value_forms(self, number: int) -> dict[str, list[str]]:
        floors = set()
        for n, need in self.needs_now():
            edge = re.search(FLOOR, need.split(':', 1)[1].strip(), re.I) if n == number and ':' in need else None
            if edge:
                floors.add(edge.group(1).strip())
        return {value: _value_forms(value, value in floors) + self.split_forms(value) for value, _ in self.value_words(number)}

    def split_forms(self, value: str) -> list[str]:
        words = _km_store_words(value)
        if len(words) != 1 or not words[0].isalpha():
            return []
        split = self.split_word(words[0])
        return [split] if split and split.lower() != ' '.join(value.lower().split()) else []

    def floor_values(self, number: int) -> set[str]:
        return {edge.group(1).strip() for n, need in self.needs_now() if n == number and ':' in need for edge in [re.search(FLOOR, need.split(':', 1)[1].strip(), re.I)] if edge}

    def value_template(self) -> tuple[str, dict[str, Any], str] | None:
        plan = self.search_template()
        tool = self.roles.get('search')
        if plan or not tool:
            return plan
        schema = self.schemas.get(tool) or {}
        props = schema.get('properties') or {}
        required = schema.get('required') or []
        told = self.brief.get('search_words') if isinstance(self.brief.get('search_words'), dict) else {}
        said, fixed = (told.get('field') if isinstance(told.get('field'), str) else None, told.get('args') if isinstance(told.get('args'), dict) else {})
        named_tool = told.get('tool') if isinstance(told.get('tool'), str) and told.get('tool') in self.schemas else tool
        spec = (self.schemas.get(named_tool) or {}).get('properties') or {}
        if said in spec and 'string' in _kinds(spec[said]) and 'enum' not in spec[said]:
            faults: list[str] = []
            base = _shape({**fixed, said: 'x'}, self.schemas.get(named_tool), 'args', faults)
            if not faults:
                base.pop(said, None)
                return (named_tool, base, said)
        named = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _kinds(v) and 'enum' not in v and re.search(QUERY_WORDS, _snake(k), re.I)]
        last = self.searched[-1] if self.searched else {}
        enums = {k: v['enum'] for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and len(v['enum']) >= 2}
        modes = []
        for key, options in enums.items():
            reads = [o for o in options if isinstance(o, str) and re.search(QUERY_WORDS, o, re.I)]
            others = [o for o in options if o != last.get(key)]
            if len(reads) == 1:
                modes.append((key, reads[0]))
            elif key in required and len(options) == 2 and len(others) == 1:
                modes.append((key, others[0]))
        if len(named) != 1 or len(modes) > 1 or (enums and not modes):
            return None
        base = {k: last[k] for k in required if k in last and k != named[0]}
        base.update(modes)
        return (tool, base, named[0])

    def value_search(self, numbers: list[int]) -> str:
        plan = self.value_template()
        if not plan or self.left() < self.tail() + VALUE_ROOM:
            return ''
        if self.lone_store():
            return self.lone_values(numbers, plan)
        tool, base, field = plan
        seen: list[str] = []
        budget = min(8, self.left() - self.tail() - VALUE_KEEP)
        for number in numbers:
            pairs = self.value_words(number)
            item = self.items[number - 1]
            values = [v for v, _ in pairs]
            fresh = [v for v, told in pairs if told]
            if not fresh or budget <= 2:
                continue
            lead = [v for v in fresh if len(v.split()) == 1 or re.fullmatch(AMOUNT, v, re.I)]
            values = lead + [v for v in values if v not in lead]
            stated = [i for i, v in enumerate(values) if v not in fresh]
            drop = stated[-1] if stated else 0
            tries = [values, values[:drop] + values[drop + 1:]] if len(values) > 1 else [[values[0], item.name], values] if lead else [values]
            for words in tries[:2]:
                if not words:
                    continue
                faults: list[str] = []
                args = _shape({**base, field: ' '.join(words)}, self.schemas.get(tool), 'args', faults)
                if faults or self.finished:
                    break
                reply = self.act(tool, args)
                budget -= 1
                if reply is None:
                    break
                observation = reply.get('observation')
                self.observe(tool, observation)
                cat_key = self.category_key()
                found = [i for i, _ in self.records_in(observation)]
                cap = self.budget if isinstance(self.budget, (int, float)) else None
                prices = [self.price_of(i) for i in found]
                if cap is not None and prices and all((p is not None and p > 10 * cap for p in prices)):
                    cap = None
                rows = [i for i in found if self.buyable(i) and (not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))) and (cap is None or (self.price_of(i) or 0) <= cap)]
                home = self.home_label(number)
                if cat_key and home:
                    rows.sort(key=lambda i: _words(str((self.rows.get(i) or {}).get(cat_key) or '')) != home)
                seen.append(f'{_dump(args.get(field))}: ' + (', '.join(rows[:6]) or 'no row of that kind'))
                if rows:
                    opened = self.fill_facts([i for i in rows if i not in self.full][:min(3, budget)], self.tail() + VALUE_KEEP)
                    budget -= len(opened)
                    if opened:
                        seen.append('opened: ' + ' | '.join(opened)[:2400])
                    break
        if not seen:
            return ''
        return "[Cairn searched each such item's requirement values together and read the first fitting-kind rows] " + '\n'.join(seen)

    def home_label(self, number: int) -> str:
        cat_key = self.category_key()
        if not cat_key:
            return ''
        item = self.items[number - 1]
        for pool in (self.full, self.rows):
            counts: dict[str, int] = {}
            for record in pool.values():
                label = str(record.get(cat_key) or '')
                if label and self.owns(item, label):
                    counts[_words(label)] = counts.get(_words(label), 0) + 1
            for name in (item.shelf, item.name):
                if _words(name) in counts:
                    return _words(name)
            if counts:
                return max(counts, key=lambda label: counts[label])
        return ''

    def groups_for(self, free: int) -> list[list[int]]:
        return []
        numbers = [n for n in self.plan_order if n in self.lanes] + [n for n in self.lanes if n not in self.plan_order]
        numbers = [n for n in numbers if self.lanes.get(n)]
        if free <= 0 or len(numbers) <= free:
            return []
        out: list[list[int]] = []
        start = 0
        for slot in range(free):
            size = (len(numbers) - start + (free - slot) - 1) // (free - slot)
            out.append(numbers[start:start + size])
            start += size
        return out

    def ask_group(self, group: list[int], told: list[str], floor: int=6) -> list[tuple[int, str, str]]:
        share = max(1, self.list_now() // len(group)) if self.list_now() < self.list_cap() else max(MIX_LABELS, self.list_cap() // len(group))
        parts: list[tuple[int, list[str]]] = []
        for number in group:
            left = [label for label in self.lanes.get(number) or [] if _words(label) not in self.lane_used.setdefault(number, set()) and (not self.told_about(number, label))]
            if left:
                parts.append((number, left[:share]))
        if not parts:
            return []
        if len(parts) == 1:
            number, labels = parts[0]
            fitted, text = self.fit_ask(number, labels, False)
            if not fitted:
                return []
            batch = self.send([(number, labels[0], text)], floor)
            if batch:
                self.finish_ask(number, fitted, False, batch, told)
            return batch
        text = ''
        while True:
            for size in range(share, 0, -1):
                pieces = [f"{', '.join(labels[:size][:-1])} or {labels[:size][-1]}" if len(labels[:size]) >= 2 else labels[0] for _, labels in parts]
                text = ', and '.join((f'what {piece} for the {self.item_said(number)}' for piece, (number, _) in zip(pieces, parts)))
                text = 'W' + text[1:].replace(' for the ', ' would you like for the ', 1) + '?'
                args = self.message_args(text)
                if args and _says(args, text):
                    parts = [(number, labels[:size]) for number, labels in parts]
                    break
            else:
                parts = parts[:-1]
                if not parts:
                    return []
                continue
            break
        first = parts[0][0]
        batch = self.send([(first, parts[0][1][0], text)], floor)
        if not batch:
            return []
        for number, _ in parts:
            self.lane_spent[number] = self.lane_spent.get(number, 0) + 1
        self.list_asks += 1
        had = [len(item.told) for item in self.items]
        heard = self.hear([(0, text, batch[0][2])], (LIGHT, HEAVY), sum((len(labels) for _, labels in parts)))
        heard.pop('free', None)
        self.take_heard(heard, told)
        answered = False
        for number, labels in parts:
            new = self.items[number - 1].told[had[number - 1]:]
            if new:
                answered = True
                self.lane_found[number] = self.lane_found.get(number, 0) + 1
                self.settle(number, labels, False, list(new), False)
        crowded = any((_count(x) == 1 for x in _items(heard.get('crowded'))))
        if crowded and not answered:
            self.listing = False
            return batch
        if not answered:
            self.lane_used.setdefault(first, set()).add(_words(parts[0][1][0]))
        return batch

    def finish_ask(self, number: int, labels: list[str], shown: bool, batch: list[tuple[int, str, str]], told: list[str]) -> None:
        self.lane_spent[number] = self.lane_spent.get(number, 0) + 1
        self.list_asks += 1
        had = [len(item.told) for item in self.items]
        heard = self.hear(batch, (LIGHT, HEAVY), len(labels))
        if len(labels) > 1:
            heard.pop('free', None)
        self.take_heard(heard, told)
        new = [need for item, size in zip(self.items, had) for need in item.told[size:]]
        for n, (item, size) in enumerate(zip(self.items, had), 1):
            if len(item.told) > size:
                self.lane_found[n] = self.lane_found.get(n, 0) + 1
        crowded = any((_count(x) == 1 for x in _items(heard.get('crowded'))))
        self.settle(number, labels, shown, new, crowded)

    def list_cap(self) -> int:
        return LIST_SIZE if len(self.items) == 1 else LIST_MIXED

    def list_now(self) -> int:
        steps = LIST_STEPS if len(self.items) == 1 else LIST_STEPS_PAIR if len(self.items) == 2 else LIST_STEPS_MIXED
        return min(steps[self.list_asks], self.list_cap()) if self.list_asks < len(steps) else self.list_cap()

    def next_ask(self, lanes: dict[int, list[str]], found: dict[int, int], spent: dict[int, int], used: dict[int, set[str]]) -> tuple[int, list[str]]:
        first = {n: i for i, n in enumerate(self.plan_order)}
        scarce = self.msg_limit <= SCARCE_MESSAGES and (not self.listing)
        for number in sorted(lanes, key=lambda n: (found.get(n, 0) > 0, 0 if scarce else spent.get(n, 0), first.get(n, len(first) + n))):
            left = [label for label in lanes[number] if _words(label) not in used[number] and (not self.told_about(number, label))]
            if left:
                return (number, left[:self.list_now() if self.listing else 1])
        return (0, [])

    def told_about(self, number: int, label: str) -> bool:
        mine = _spelled(label)
        return any((_names(mine, _spelled(t.split(':', 1)[0])) for t in self.items[number - 1].told))

    def look_alikes(self, number: int, label: str) -> list[str]:
        mine = _words(label)
        seen: dict[str, set[str]] = {}
        for ident in self.item_ids(number):
            for key, value in (_fact_block(self.full.get(ident) or {}) or {}).items():
                seen.setdefault(_words(key), set()).update((w for w in _roots(str(value)) if len(w) > 1))
        counts: dict[str, int] = {}
        for name in seen:
            for word in set(name.split()):
                counts[word] = counts.get(word, 0) + 1
        plain = {w for w in mine.split() if counts.get(w, 0) <= 2}
        scored = []
        for order, (name, values) in enumerate(seen.items()):
            if name != mine and name:
                shared = plain & set(name.split())
                common = seen.get(mine, set()) & values
                if shared or common:
                    scored.append((-(3 * len(shared) + min(len(common), 3)), order, name))
        return [name for _, _, name in sorted(scored)[:LOOK_ALIKES]]

    def ask_text(self, number: int, labels: list[str], shown: bool=False) -> str:
        if len(labels) >= 2:
            return f"What {', '.join(labels[:-1])} or {labels[-1]} would you like for the {self.item_said(number)}?"
        alike = self.apart.get(labels[0], {}).get(number)
        if alike:
            return f"Apart from the {' and the '.join(alike)}, which {labels[0]} would you like for the {self.item_said(number)}?"
        return self.question(number, labels[0], self.samples(number, labels[0]) if shown else None)

    def fit_ask(self, number: int, labels: list[str], shown: bool) -> tuple[list[str], str]:
        cap = _v16_ask_cap(self)
        labels = list(labels)[:cap] if cap else labels
        for size in range(len(labels), 0, -1):
            text = self.ask_text(number, labels[:size], shown)
            args = self.message_args(text)
            if args and _says(args, text):
                return (labels[:size], text)
        return ([], '')

    def ask_next(self, told: list[str], floor: int=6) -> list[tuple[int, str, str]]:
        for _ in range(LIST_SIZE):
            self.follow_up = [f for f in self.follow_up if not self.told_about(f[0], f[1][0])]
            if self.follow_up:
                number, labels, shown = self.follow_up.pop(0)
            else:
                number, labels = self.next_ask(self.lanes, self.lane_found, self.lane_spent, self.lane_used)
                shown = False
            if not labels:
                return []
            fitted, text = self.fit_ask(number, labels, shown)
            if not fitted and shown:
                fitted, text = self.fit_ask(number, labels, False)
            if fitted:
                break
            self.lane_used.setdefault(number, set()).add(_words(labels[0]))
        else:
            return []
        labels = fitted
        batch = self.send([(number, labels[0], text)], floor)
        if not batch:
            return []
        self.finish_ask(number, labels, shown, batch, told)
        return batch

    def settle(self, number: int, labels: list[str], shown: bool, new: list[str], crowded: bool) -> None:
        used = self.lane_used.setdefault(number, set())
        if len(labels) == 1:
            used.add(_words(labels[0]))
            if crowded and self.listing:
                self.listing = False
            if new or not crowded:
                return
            if number not in self.one_product and self.name_parts(number):
                self.one_product.add(number)
                self.follow_up.insert(0, (number, labels, shown))
                return
            if not self.apart:
                alike = self.look_alikes(number, labels[0])
                if alike:
                    self.apart.setdefault(labels[0], {})[number] = alike
                    self.follow_up.insert(0, (number, labels, False))
            return
        if crowded and not new:
            self.listing = False
            self.follow_up.insert(0, (number, labels[:1], False))
            return
        hit = self.answered_label(labels, new) if new else -1
        ahead = labels[hit + 1:] if hit >= 0 else labels[:0:-1]
        used.update((_words(label) for label in labels[:max(hit, 0) + 1]))
        rest = [label for label in self.lanes.get(number) or [] if label not in labels]
        self.lane_misses[number] = 0 if hit >= 0 else self.lane_misses.get(number, 0) + 1
        if self.lane_misses[number] and self.lane_misses[number] % 2 == 0:
            ahead = [label for _, _, label in sorted((abs(i - (len(ahead) - 1) / 2), i, label) for i, label in enumerate(ahead))]
            self.lanes[number] = rest + ahead
        else:
            self.lanes[number] = ahead + rest

    def answered_label(self, labels: list[str], new: list[str]) -> int:
        seen: dict[str, set[str]] = {}
        for _, key, _, values in self.key_table():
            seen.setdefault(_words(key), set()).update((w for v in values for w in _roots(v)))
        hits = []
        for need in new:
            prop, _, value = need.partition(':')
            scores = [len(_spelled(label) & _spelled(prop)) for label in labels]
            if max(scores, default=0) == 0:
                scores = [len(seen.get(_words(label), set()) & _roots(value)) for label in labels]
            if max(scores, default=0) > 0:
                hits.append(scores.index(max(scores)))
        return min(hits) if hits else -1

    def lane_keys(self, number: int, table: list[tuple[str, str, int, list[str]]]) -> list[str]:
        item = self.items[number - 1]
        settled = [_stem(m.split(':', 1)[0]) for m in item.musts]
        rows = [(label, key, carried, len(values)) for label, key, carried, values in table if self.owner_of(label) == number]
        measured = {key: sum((1 for v in values if re.match('^\\s*[\\d.,/x -]+\\s*[a-z]{0,6}\\s*$', v))) * 2 > len(values) for _, key, _, values in table}
        if len(self.items) == 1 and (not rows):
            rows = [(label, key, carried, len(values)) for label, key, carried, values in table]
        rows.sort(key=lambda r: (-r[2], measured.get(r[1], False), -r[3]))
        every = [key for _, key, _, _ in rows if not any((_names(prop, _stem(key)) for prop in settled))]
        keys = [key for key in every if not _id_key(key) or re.search('\\w[ _]models?\\b', key)]
        low = [key for key in keys if _low_key(key)]
        keys = [key for key in keys if key not in low]
        return [key for key in keys if not re.search(CATCH_ALL, key)] + low + [key for key in keys if re.search(CATCH_ALL, key)] + [key for key in every if key not in keys and key not in low]

    def adopt_labels(self) -> None:
        cat_key = self.category_key()
        if len(self.items) < 2 or not cat_key:
            return
        self.part_shelves()
        labels = {str(record.get(cat_key) or '') for record in self.full.values()} - {''}
        strays = [label for label in labels if not self.owner_of(label)]
        orphans = [n for n in range(1, len(self.items) + 1) if not any((self.owner_of(label) == n and label not in self.adopted for label in labels))]
        if strays and len(orphans) == 1:
            self.adopted.update({label: orphans[0] for label in strays})

    def owner_of(self, label: str) -> int:
        if not label:
            return 0
        if label in self.adopted:
            return self.adopted[label]
        known = self.owners_seen.get((label, len(self.items)))
        if known is not None:
            return known
        words = _words(label)
        long = _roots(label)
        best, top = (0, 0.0)
        squeezed = _squeezed(label)
        for number, item in enumerate(self.items, 1):
            if words == _words(item.shelf or '') or (squeezed and squeezed == _squeezed(item.shelf or '')):
                score = 3.0
            elif words == _words(item.name) or (squeezed and squeezed == _squeezed(item.name)):
                score = 2.0
            else:
                mine = _roots(item.shelf or '') | _roots(item.name)
                score = len(long & mine) / max(1, len(long | mine))
            if score > top:
                best, top = (number, score)
        self.owners_seen[(label, len(self.items))] = best
        return best

    def owns(self, item: Item, label: str) -> bool:
        return bool(label) and item in self.items and (self.owner_of(label) == self.items.index(item) + 1 or _words(label) == _words(item.shelf or '') or bool(_squeezed(label)) and _squeezed(label) == _squeezed(item.shelf or ''))

    def records_of_item(self, number: int) -> int:
        cat_key = self.category_key()
        item = self.items[number - 1]
        return sum((1 for record in self.full.values() if cat_key and self.owns(item, str(record.get(cat_key) or '')) and _fact_block(record)))

    def plan_lanes(self, count: int) -> dict[int, list[str]]:
        self.adopt_labels()
        table = self.key_table()
        settled = []
        for number, item in enumerate(self.items, 1):
            settled.append(f'item {number}: {item.name} - settled by the request: ' + ('; '.join(item.musts) or 'nothing'))
        listing = []
        last = None
        for index, (label, name, carried, values) in enumerate(table, 1):
            if label != last:
                listing.append(f'category {label!r}:')
                last = label
            listing.append(f'  {index}. {name} (on {carried}): ' + ' | '.join(values) + self.not_stated(label, name, values) + (' [several features in one: ask last]' if re.search(CATCH_ALL, name) else ''))
        prompt = PLAN.replace('COUNT', str(max(1, count))) + '\n\nREQUEST:\n' + self.request + '\n\nITEMS:\n' + '\n'.join(settled)
        first = [str(x) for x in _items(self.brief.get('ask_first')) if str(x).strip()]
        if first:
            prompt += '\n\nASK FIRST (the request asks to be asked about these):\n' + '\n'.join(first)
        prompt += '\n\nATTRIBUTE KEYS SEEN:\n' + ('\n'.join(listing) or '(no full listing records yet)')
        plan = self.ask_json(prompt, [HEAVY, LIGHT], 3500) or {}
        lanes: dict[int, list[str]] = {n: [] for n in range(1, len(self.items) + 1)}
        hinted: dict[int, set[str]] = {n: set() for n in lanes}
        for pick in _items(plan.get('ask')):
            if not isinstance(pick, dict):
                continue
            number = min(max(1, _count(pick.get('item') or 1) or 1), len(self.items))
            label = re.split('\\s+(?:and|or)\\s+|[/,;(]', str(pick.get('label') or ''))[0].strip().rstrip('?.')
            if V20_LABEL_KEY and label and len(label.split()) > 5:
                label = _v20_label_key(self, number, label, table) or label
            if not label or len(label.split()) > _v22_label_words(self, number, pick.get('hint')):
                continue
            if self.__dict__.get('open_on') and re.search(KM_MONEY_LABEL, label, re.I):
                own_keys = [k for lbl, k, _, _ in table if self.owner_of(lbl) == number] or ([k for _, k, _, _ in table] if len(self.items) == 1 else [])
                if all((_km_words(label) != _km_words(k) for k in own_keys)):
                    continue
            if all((_words(label) != _words(other) for other in lanes[number])):
                lanes[number].append(label)
            if str(pick.get('hint') or '').strip():
                hinted[number].add(_words(label))
                if number not in self.plan_order:
                    self.plan_order.append(number)
        for number in lanes:
            keys = self.lane_keys(number, table)
            read = max(1, self.records_of_item(number))
            own: dict[str, float] = {}
            for label, key, carried, _ in table:
                if self.owner_of(label) == number:
                    own[key] = max(own.get(key, 0.0), carried / read)

            def spelled(label: str) -> str:
                plain = lambda text: re.sub('our\\b', 'or', re.sub('(?<=[a-z]{3})s\\b', '', _words(text)))
                return next((k for k in own if plain(k) == plain(label)), label)

            def share_of(label: str) -> float:
                if _words(label) in own:
                    return own[_words(label)]
                near = [s for k, s in own.items() if _names(_stem(label), _stem(k)) or _names(_stem(k), _stem(label))]
                return max(near) if near else 0.0
            hinted[number] = {_words(spelled(h)) for h in hinted[number]}
            lane = []
            for pick in lanes[number]:
                if all((_words(spelled(pick)) != _words(other) for other in lane)):
                    lane.append(spelled(pick))
            for key in [k for k in keys if own.get(k, 0.0) >= GUARD_SHARE and (not re.search(CATCH_ALL, k))][:GUARD_KEYS]:
                if any((_words(key) == _words(other) for other in lane[:3])):
                    continue
                weak = next((i for i, other in enumerate(lane[:3]) if _words(other) not in hinted[number] and share_of(other) + GUARD_GAP <= own.get(key, 0.0)), None)
                if weak is None and len(lane) >= 3:
                    continue
                placed = [other for other in lane if _words(other) != _words(key)]
                if weak is not None and len(self.items) > 1:
                    moved = placed[weak]
                    placed[weak] = key
                    placed.insert(min(3, len(placed)), moved)
                else:
                    placed.insert(min(len(placed), weak if weak is not None else len(placed)), key)
                if any((_words(x) in hinted[number] and all((_words(x) != _words(y) for y in placed[:3])) for x in lane[:3])):
                    continue
                lane = placed
            lanes[number] = lane
            for key in keys:
                if all((_words(key) != _words(other) for other in lanes[number])):
                    lanes[number].append(key)
            lanes[number] = [x for x in lanes[number] if not re.search(CATCH_ALL, _words(x))] + [x for x in lanes[number] if re.search(CATCH_ALL, _words(x))]
        return lanes

    def name_parts(self, number: int) -> list[str]:
        name = self.items[number - 1].name
        if not re.search('\\band\\b', name, re.I):
            return []
        parts = [p.strip() for p in re.split('\\s*(?:,|\\band\\b)\\s*', name, flags=re.I) if p.strip()]
        return parts if len(parts) >= 2 and all((re.search('[a-z]{3}(?<![su])s$', p, re.I) for p in parts)) else []

    def item_said(self, number: int) -> str:
        item = self.items[number - 1]
        parts = self.name_parts(number)
        if not parts:
            return item.name
        if number not in self.one_product:
            return re.sub('\\band\\b', 'or', item.name, flags=re.I)
        cat_key = self.category_key()
        rows = [row for row in self.rows.values() if not cat_key or self.owns(item, str(row.get(cat_key) or ''))]
        named = [_roots(' '.join((str(v) for k, v in row.items() if k != cat_key and isinstance(v, str)))) for row in rows]
        hits = {p: sum((1 for words in named if _roots(p.split()[-1]) & words)) for p in parts}
        return max(parts, key=lambda p: (hits[p], -parts.index(p)))

    def question(self, number: int, label: str, samples: list[str] | None=None) -> str:
        text = f'What {label} would you like for the {self.item_said(number)}'
        return text + (f', for example {samples[0]} or {samples[1]}?' if samples else '?')

    def samples(self, number: int, label: str) -> list[str]:
        want = _words(label)
        settled = ' '.join(self.items[number - 1].musts).lower()
        for _, name, _, values in self.key_table():
            if name == want:
                return [v for v in values if v and v not in settled and (len(v) <= 30)][:2]
        return []

    def send(self, questions: list[tuple[int, str, str]], floor: int=6) -> list[tuple[int, str, str]]:
        tool = self.roles['ask']
        sent: list[tuple[int, str, str]] = []
        for number, _, text in questions:
            if self.finished or self.left() <= floor or self.msg_used >= self.msg_limit:
                break
            args = self.message_args(text)
            if not args:
                break
            reply = self.act(tool, args)
            if reply is None:
                break
            self.msg_used += 1
            answer = reply.get('observation')
            words = self.spoken(answer)
            sent.append((number, text, words))
            self.done_log.append(f'step {self.step}: message to the shopper {text!r} -> reply {words[:300]!r} (cart then: {self.cart_mark()})')
            self.done_steps.append(self.step)
            if isinstance(answer, dict) and answer.get('error'):
                break
        return sent

    def take_heard(self, heard: dict[str, Any], told: list[str]) -> None:
        many = len(self.items) > 1
        for entry in _items(heard.get('needs')):
            if not isinstance(entry, dict) or not str(entry.get('need') or '').strip():
                continue
            number = min(max(1, _count(entry.get('item')) or 1), len(self.items))
            need = str(entry['need']).strip()
            merged, replaced = _v14_merge_told(self, number, need) if V14_MERGE_NEEDS and need not in self.items[number - 1].told else ('', False)
            if merged:
                need = merged
                if replaced:
                    told.append(f'item {number}: {need}' if many else need)
            elif need not in self.items[number - 1].told:
                self.items[number - 1].told.append(need)
                told.append(f'item {number}: {need}' if many else need)
            if entry.get('points') is True and (number, need) not in self.refs:
                self.refs.append((number, need))
        for entry in _items(heard.get('drop')):
            if isinstance(entry, dict) and str(entry.get('property') or '').strip():
                item = self.items[min(max(1, _count(entry.get('item')) or 1), len(self.items)) - 1]
                gone = _words(str(entry['property']).split(':')[0])
                hit = [m for m in item.musts + item.told if m not in item.dropped and _words(m.split(':')[0]) == gone]
                item.dropped.extend(hit)
                told.extend((f'dropped {m}' for m in hit))
        for entry in _items(heard.get('free')):
            if isinstance(entry, dict) and entry.get('property'):
                number = min(max(1, _count(entry.get('item')) or 1), len(self.items))
                self.items[number - 1].free.append(str(entry['property']))
        if isinstance(heard.get('budget'), (int, float)) and (not isinstance(heard.get('budget'), bool)) and (heard['budget'] > 0):
            self.budget = heard['budget']

    def hear(self, sent: list[tuple[int, str, str]], models: tuple[str, ...]=(HEAVY, LIGHT), named: int=1) -> dict[str, Any]:
        if named < 2 and self.quiet_reply(sent):
            return {}
        self.hear_reads += 1
        prompt = HEAR + '\n\nITEMS:\n' + '\n'.join((f'item {n}: {it.name}' for n, it in enumerate(self.items, 1)))
        prompt += '\n\nQUESTIONS AND ANSWERS:\n' + '\n'.join((f"{i}. ({f'about item {n}' if n else 'about several items'}) Q: {q}\nA: {a}" for i, (n, q, a) in enumerate(sent, 1)))
        got = self.check_negatives(self.ask_json(prompt, list(models), 2500) or {}, sent)
        return _v15_fix_needs(self, got, [a for _, _, a in sent])

    def check_negatives(self, got: dict[str, Any], sent: list[tuple[int, str, str]]) -> dict[str, Any]:
        talk = '\n'.join((f'Q: {q}\nA: {a}' for _, q, a in sent))

        def bare(text: str) -> set[str]:
            return {w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w for w in re.findall('[a-z0-9]+', str(text).lower())}
        heard = set().union(*(bare(a) for _, _, a in sent)) if sent else set()
        for entry in _items(got.get('needs')):
            if not isinstance(entry, dict):
                continue
            need = str(entry.get('need') or '')
            prop, _, value = need.partition(':')
            found = re.match('\\s*(?:without|not|no)\\s+(.+)$', value, re.I)
            stray = bool(heard) and (not entry.get('points')) and bool(bare(value) - heard)
            if not (found or stray) or not prop.strip():
                continue
            ask = ('A shopper answered a shopping agent. A first reading took the answer as "' + need.strip() + '". Read the answer again, double negatives included: which value of the property "' + prop.strip() + '" does the shopper want? Return ONE JSON object and nothing else: {"value": "<the wanted value in the answer\'s own words>"}, or {"value": null} when the answer only turns a value away without naming one it wants.\n\n' + talk)
            models = [HEAVY, LIGHT] if self.cost + HEAVY_ROOM <= SPEND_HARD else [LIGHT]
            verdict = self.ask_json(ask, models, 300) or {}
            value_now = verdict.get('value') if isinstance(verdict.get('value'), str) else ''
            if value_now.strip() and (not re.match('\\s*(?:without|not|no)\\b', value_now, re.I)) and (found or bare(value_now) <= heard):
                entry['need'] = prop.strip() + ': ' + value_now.strip()
        return got

    @_soft(False)
    def quiet_reply(self, sent: list[tuple[int, str, str]]) -> bool:
        if self.hear_reads < 1:
            return False
        known: frozenset[str] = frozenset()
        for number, item in enumerate(self.items, 1):
            known |= _spelled(item.name) | _spelled(item.shelf or '')
            for need in item.musts + item.told:
                known |= _spelled(' '.join(re.findall('[A-Za-z0-9]+', need.split(':', 1)[0])))
        for label, name, _, _ in self.key_table():
            known |= _spelled(name) | _spelled(label)
        for record in self.full.values():
            for value in (_fact_block(record) or {}).values():
                known |= {w for w in _spelled(' '.join(re.findall('[A-Za-z0-9]+', str(value)))) if len(w) >= QUIET_WORD}
        for _, question, answer in sent:
            asked = re.sub('\\b(?:what|which|would|you|like|for|the|please|tell|me|and|or)\\b', ' ', question, flags=re.I)
            mine = known | _spelled(' '.join(re.findall('[A-Za-z0-9]+', asked)))
            said = _spelled(' '.join(re.findall('[A-Za-z0-9]+', answer)))
            if re.search('\\d', answer) or said & mine or re.search(ASK_WORDS, answer, re.I):
                return False
        return True

    def gate(self, stage: str) -> tuple[bool, str]:
        steps = [p for p in self.process if p['when'] == stage]
        if not steps or self.finished or (not self.gate_due(stage)):
            return (True, '')
        ending = {self.roles.get('buy'), self.roles.get('refuse')} - {None}
        tools = [f"- {t['function']['name']}: {t['function'].get('description', '')} | parameters: {_dump(t['function'].get('parameters') or {})}" for t in self.tools if t['function']['name'] not in ending]
        said: list[str] = []
        nudged = False
        stated = self.tell_total(steps) if stage == 'order' else ''
        if stated:
            said.append(stated)
        for _ in range(GATE_ROUNDS):
            prompt = GATE.replace('STAGE', 'place the order' if stage == 'order' else 'end without a purchase') + '\n\nREQUEST:\n' + self.request + '\n\nSTEPS DUE NOW:\n' + '\n'.join((f"- {p['step']}" for p in steps)) + '\n\nLEDGER:\n' + self.ledger() + '\n\nCART NOW: ' + self.gate_cart(steps) + '\n\nRECORD (messages and step calls so far):\n' + ('\n'.join((f'{i}. {line}' for i, line in enumerate(self.done_log, 1))) or '(nothing yet)') + ('\n\nSTORE NOTES SEEN:\n' + '\n'.join(self.notes[-4:]) if self.notes else '') + f"\n\nMESSAGES LEFT: {max(0, self.msg_limit - self.msg_used)}   STEPS LEFT: {self.left()} (the {('order' if stage == 'order' else 'ending')} itself takes one)" + '\n\nTOOLS:\n' + '\n'.join(tools)
            got = self.ask_json(prompt, [HEAVY, LIGHT] if nudged else [LIGHT, HEAVY], 3500)
            if got is None:
                break
            told: list[str] = []
            hold = ''
            if said:
                self.take_heard({'needs': got.get('needs')}, told)
                hold = str(got.get('hold') or '').strip()
            call = got.get('call') if isinstance(got.get('call'), dict) else None
            if told or hold:
                self.version += 1
                return (False, ('Before going on, Cairn did the steps the request asks for:\n' + '\n'.join(said) + '\n' if said else '') + ("The shopper's reply changes the task: " + '; '.join(told + ([hold] if hold else [])) + '. Fix the cart for it, then check out again.'))
            name = str((call or {}).get('tool') or '')
            shown = [e for e in _items(got.get('steps')) if isinstance(e, dict)]
            talk = stage == 'order' and any((p['messages'] > 0 for p in steps))
            lines = range(1, len(self.done_log) + 1)
            proof = {i for i in lines if not talk or (i <= len(self.done_steps) and self.done_steps[i - 1] > self.cart_at)}
            unproven = [e for e in shown if e.get('done') is not True or not any(((_count(n) or 0) in proof for n in _items(e.get('lines'))))]
            if not call and unproven and (not said[1 if stated else 0:]) and (not nudged) and self.roles.get('ask') and (self.msg_used < self.msg_limit) and (self.left() >= 2):
                nudged = True
                self.done_log.append(f'(Cairn: no line made since the cart last changed at step {self.cart_at} shows ' + '; '.join((str(e.get('step') or '') for e in unproven))[:200] + f' done, and {self.msg_limit - self.msg_used} message(s) and {self.left()} steps are left: give the call that does it)')
                self.done_steps.append(-1)
                continue
            if not call or name not in self.schemas or name in ending:
                if not call:
                    self.gate_ok.add((stage, self.cart_mark() + f'#{self.version}'))
                break
            if self.left() < 2 or (name == self.roles.get('ask') and self.msg_used >= self.msg_limit):
                break
            faults: list[str] = []
            args = _shape(call.get('args') if isinstance(call.get('args'), dict) else {}, self.schemas[name], 'args', faults)
            if faults:
                break
            if name == self.roles.get('ask'):
                text = max(_strings(args), key=len, default='')
                if not text:
                    break
                batch = self.send([(1, '', text)], 1)
                if not batch:
                    break
                self.gate_msgs += 1
                said.append(f'Q: {text}\nA: {batch[0][2]}')
                continue
            reply = self.act(name, args)
            if reply is None:
                break
            seen = reply.get('observation')
            self.absorb(seen)
            self.done_log.append(f'step {self.step}: {name} {_dump(args)} -> {self.show(seen)[:300]} (cart then: {self.cart_mark()})')
            self.done_steps.append(self.step)
            said.append(f'{name} {_dump(args)} -> {self.show(seen)[:400]}')
        return (True, 'Before going on, Cairn did the steps the request asks for:\n' + '\n'.join(said) if said else '')

    def gate_cart(self, steps: list[dict[str, Any]]) -> str:
        text = self.cart_text()
        if self.cart_said and self.cart_said_at >= self.cart_at and any((p['when'] == 'order' and _tells_total(p['step']) for p in steps)):
            text += " | the store's reply to the last cart call: " + str(self.cart_said)[:1200]
        return text

    def cart_total_said(self) -> float | None:
        reply = _json_obj(self.cart_said) if isinstance(self.cart_said, str) else None
        if not isinstance(reply, dict) or not self.cart_lines or self.cart_said_at < self.cart_at or (not all((i in self.cart_said for i in self.cart_lines))):
            return None
        stack: list[dict[str, Any]] = [reply]
        while stack:
            node = stack.pop(0)
            for key, value in node.items():
                if isinstance(value, (int, float)) and (not isinstance(value, bool)) and value > 0 and re.search(TOTAL_KEY, _snake(key), re.I):
                    return float(value)
            stack += [v for v in node.values() if isinstance(v, dict)]
        return None

    def order_figures(self) -> tuple[float | None, dict[str, int]]:
        lines = {i: n for i, u in self.cart_lines.items() for n in [_count(u)] if n and n > 0}
        if not lines:
            return (None, {})
        said = self.cart_total_said()
        if said is not None:
            return (said, lines)
        prices = {i: self.price_of(i) for i in lines}
        if all((p is not None for p in prices.values())):
            return (sum((prices[i] * lines[i] for i in lines)), lines)
        return (None, lines)

    def tell_total(self, steps: list[dict[str, Any]]) -> str:
        if not any((p['when'] == 'order' and _tells_total(p['step']) for p in steps)) or not self.roles.get('ask') or self.finished:
            return ''
        if self.msg_used >= self.msg_limit or self.left() < 2:
            return ''
        total, lines = self.order_figures()
        if total is None:
            return ''
        mark = (round(total, 2), self.cart_mark())
        if self.total_told == mark:
            return ''
        figure = '%d' % total if float(total).is_integer() else '%.2f' % total
        unit = ' '.join(str(self.brief.get('budget_unit') or '').split())
        unit = ' ' + unit if 0 < len(unit) <= 20 else ''
        title = self.title_key()
        parts = []
        for ident, units in lines.items():
            name = ' '.join(str((self.rows.get(ident) or {}).get(title) or '').split())[:60].strip() if title else ''
            parts.append(f'{units} x {name or ident}')
        text = f'Before I place the order: the total comes to {figure}{unit}.'
        listed = text[:-1] + ' (' + '; '.join(parts) + ').'
        if len(parts) <= 4 and len(listed) <= 300:
            text = listed
        batch = self.send([(1, '', text)], 1)
        if not batch:
            return ''
        self.gate_msgs += 1
        self.total_told = mark
        return f'Q: {text}\nA: {batch[0][2]}'

    def spoken(self, observation: Any) -> str:
        if isinstance(observation, str):
            return observation
        found: list[str] = []

        def walk(node: Any, depth: int) -> None:
            if depth > 4:
                return
            if isinstance(node, str) and len(node.split()) >= 2:
                found.append(node)
            elif isinstance(node, dict):
                for value in node.values():
                    walk(value, depth + 1)
            elif isinstance(node, list):
                for value in node:
                    walk(value, depth + 1)
        walk(observation, 0)
        return ' '.join(found)[:800] if found else _dump(observation)[:400]

    def loose_lines(self, observation: Any) -> list[str]:
        lines: list[str] = []
        if isinstance(observation, dict) and (not self.ident(observation)):
            for key, value in observation.items():
                if isinstance(value, str) and len(value.split()) >= 5:
                    lines.append(value)
                elif isinstance(value, list) and value and all((isinstance(v, str) for v in value)):
                    lines.extend((v for v in value if len(v.split()) >= 5))
                elif isinstance(value, dict) and (not self.ident(value, False, 1)):
                    for inner in value.values():
                        if isinstance(inner, str) and len(inner.split()) >= 6:
                            lines.append(inner)
        return [line for line in lines if line not in self.heard]

    def take_note(self, lines: list[str]) -> str:
        self.heard.update(lines)
        self.v17_note_changed = False
        prompt = NOTE + '\n\nITEMS AND REQUIREMENTS NOW:\n' + self.ledger() + '\n\nTHE NOTE:\n' + '\n'.join(lines)
        got = self.ask_json(prompt, [LIGHT, SPARE], 2500) or {}
        gone = [str(g) for g in _items(got.get('gone')) if isinstance(g, (str, int))]
        self.unavailable.update((g for g in gone if g in self.rows))
        self.note_sold = bool(gone) or got.get('sold_out') is True
        self.note_named = any((g in self.rows for g in gone))
        if self.note_sold and len(lines) == 1:
            self.sold_lines.update(lines)
        if got.get('kind') not in (None, 'change'):
            return ''
        changed = []
        self.__dict__['v22_budget_before'] = self.budget
        budget = _note_budget(self, got.get('budget'), lines)
        if isinstance(budget, (int, float)) and (not isinstance(budget, bool)) and (budget > 0) and (budget != self.budget):
            if self.__dict__.get('u1_was') is None:
                self.u1_was = self.budget
            self.budget = budget
            changed.append(f'budget now {budget}')
        added: set[str] = set()
        drops = [e for e in _items(got.get('drop')) if isinstance(e, dict) and str(e.get('need') or '').strip()]
        adds = [e for e in _items(got.get('add')) if isinstance(e, dict) and str(e.get('need') or '').strip()]
        for entry in drops:
            item = self.items[min(max(1, _count(entry.get('item')) or 1), len(self.items)) - 1]
            target = str(entry['need']).strip()
            live = [m for m in item.musts + item.told if m not in item.dropped]
            hit = [m for m in live if m == target]
            if not hit:
                hit = [m for m in live if _words(m.split(':')[0]) == _words(target.split(':')[0])][:1]
            item.dropped.extend(hit or [target])
            changed.append(f'dropped {target}')
        for entry in adds:
            item = self.items[min(max(1, _count(entry.get('item')) or 1), len(self.items)) - 1]
            need = str(entry['need']).strip()
            if need in item.dropped:
                item.dropped.remove(need)
            if need not in item.musts + item.told:
                item.told.append(need)
            added.add(need)
            changed.append(f'added {need}')
        if gone:
            changed.append('unavailable: ' + ', '.join(gone))
        if got.get('price_moved') is True:
            changed.append('a price changed')
            if self.brief.get('pick') == 'cheapest':
                self.u1_due = True
                self.u1_price = True
                self.u1_items = set(self.__dict__.get('u1_items') or set()) | {0}
                self.u1_stale = set(self.__dict__.get('u1_stale') or set()) | set(self.capped)
        _v22_kinds(self, changed, got)
        summary = str(got.get('summary') or '').strip()
        if self.brief.get('pick') == 'cheapest' and (drops or gone or self.note_sold or any((c.startswith('budget now') for c in changed))):
            self.wider_held = False
            self.cheaper_marks = set()
            if drops or any((c.startswith('budget now') for c in changed)):
                self.u1_due = True
                self.u1_stale = set(self.__dict__.get('u1_stale') or set()) | set(self.capped)
                self.u1_items = set(self.__dict__.get('u1_items') or set()) | ({0} if any((c.startswith('budget now') for c in changed)) else {min(max(1, _count(e.get('item')) or 1), len(self.items)) for e in drops})
                self.u1_dropped = list(self.__dict__.get('u1_dropped') or []) + [c[8:].split(' ("')[0] for c in changed if c.startswith('dropped ')]
        self.v17_note_changed = bool(changed)
        if changed or summary:
            self.version += 1
            self.recent = []
            self.notes.append(summary or '; '.join(changed))
        return (summary + (' (' + '; '.join(changed) + ')' if changed else '')).strip()

    def needs_now(self) -> list[tuple[int, str]]:
        out = []
        for number, item in enumerate(self.items, 1):
            for need in item.musts + item.told:
                if need not in item.dropped:
                    out.append((number, need))
        return out

    def evidence(self, observation: Any) -> str:
        ids: list[str] = []

        def walk(node: Any, depth: int) -> None:
            if depth > 6:
                return
            if isinstance(node, dict):
                ident = self.ident(node, False, depth)
                if ident and _fact_block(node) and (ident not in ids):
                    ids.append(ident)
                    return
                for value in node.values():
                    walk(value, depth + 1)
            elif isinstance(node, list):
                for value in node:
                    walk(value, depth + 1)
        walk(observation, 0)
        needs = self.needs_now()
        if not ids or not needs:
            return ''
        many = len(self.items) > 1
        lines = []
        for ident in ids[:12]:
            block = _fact_block(self.full.get(ident) or {}) or {}
            parts = []
            for number, need in needs[:8]:
                prop, _, want = need.partition(':')
                prop = prop.strip()
                exact = [k for k in block if _stem(k) == _stem(prop)]
                hits = [f'{k}={str(v)[:80]}' + (' (holds every word of the wanted value: met)' if _holds_words(want, v) and (k in exact or not exact) else '') for k, v in block.items() if _names(_stem(prop), _stem(k))]
                tag = f'(item {number}) ' if many else ''
                if hits:
                    parts.append(f'{tag}{prop} -> ' + ', '.join(hits[:3]))
            if parts:
                lines.append(f'{ident}: ' + '; '.join(parts))
        if not lines:
            return ''
        return "[evidence: keys whose names contain a requirement's property; one naming a different property (another part or aspect) decides nothing, and a key with another name may still hold the same property] " + ' | '.join(lines)

    def cart_text(self) -> str:
        if self.cart_view is not None and self.cart_seen_at >= self.cart_at:
            return _dump(_clip(self.cart_view, 300))[:3000]
        return "lines by Cairn's record of the cart calls (listing: units): " + _dump(self.cart_lines)

    def held_units(self, ident: str) -> int:
        if self.cart_view is not None and self.cart_seen_at >= self.cart_at:
            stack: list[Any] = [self.cart_view]
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    if ident in [v.strip() for v in node.values() if isinstance(v, str)]:
                        counts = [_count(v) for k, v in node.items() if not isinstance(v, str) and _count(v) is not None and (re.search('\\b(?:qty|quantity|count|units?)\\b', _words(k)) or re.search(ITEM_AMOUNT_KEY, _words(k))) and (not re.search(MONEY_KEY, _words(k)))]
                        if len(counts) == 1:
                            return counts[0]
                    stack += [v for v in node.values() if isinstance(v, (dict, list))]
                elif isinstance(node, list):
                    stack += node
        return self.cart_lines.get(ident, 1)

    def cart_ids(self) -> list[str]:
        if self.cart_view is not None and self.cart_seen_at >= self.cart_at:
            text = _dump(self.cart_view)
            return [i for i in self.rows if i in text]
        return list(self.cart_lines)

    def record_of(self, ident: str) -> str:
        record = self.full.get(ident) or self.rows.get(ident)
        return _dump(_clip(record, 400))[:3000] if record else '(no record seen)'

    def others(self, skip: list[str], limit: int=30) -> str:
        if V14_CHEAP_VIEW and self.brief.get('pick') == 'cheapest':
            view = _v14_cheap_view(self, skip, limit)
            if view is not None:
                return view
        lines = []
        order = list(reversed(self.seen_order))
        if self.brief.get('pick') == 'cheapest':
            order.sort(key=lambda i: (i not in self.full, self.price_of(i) if self.price_of(i) is not None else float('inf')))
        elif V16_OBJECTIVE and self.brief.get('pick') in ('most', 'least'):
            order = _v16_by_objective(self, order)
        for ident in order:
            if ident in skip or self.sold_out(ident):
                continue
            record = self.full.get(ident) or self.rows.get(ident)
            lines.append(_dump(_clip(record, 160))[:900])
            if len(lines) >= limit:
                break
        return '\n'.join(lines)

    def fit_index(self) -> dict[str, Any]:
        state = (len(self.seen_order), len(self.full), sum((len(v) for v in self.views.values())))
        if self.fit_cached and self.fit_cached[0] == state:
            return self.fit_cached[1]
        marks: dict[str, dict[str, Any]] = {}
        notes: dict[str, set[str]] = {}
        for ident in self.seen_order:
            record = self.full.get(ident) or self.rows.get(ident) or {}
            text = ' '.join((str(v) for v in record.values() if isinstance(v, str)))
            text += ' ' + '. '.join((f'{k} {v}' for block in record.values() if isinstance(block, dict) for k, v in block.items() if isinstance(v, str)))
            marks[ident] = _fit_marks(text)
            for part, codes in marks[ident]['also']:
                notes.setdefault(part, set()).update(codes)
        self.fit_cached = (state, {'marks': marks, 'notes': notes})
        return self.fit_cached[1]

    def fit_set(self, ident: str, index: dict[str, Any]) -> set[str]:
        mark = index['marks'].get(ident) or {}
        found = set(mark.get('works') or [])
        if mark.get('own'):
            found |= index['notes'].get(mark['own'], set())
        return found

    def item_ids(self, number: int) -> list[str]:
        cat_key = self.category_key()
        item = self.items[number - 1]
        return [i for i in self.seen_order if cat_key and self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))]

    def link_system(self, part: int, main: int, index: dict[str, Any]) -> tuple[int, int, set[str]] | None:
        marks = index['marks']
        for carrier, namer in ((part, main), (main, part)):
            rows = self.item_ids(carrier)
            tagged = [i for i in rows if (marks.get(i) or {}).get('fam')]
            families = {f for i in tagged for f in marks[i]['fam']}
            if len(tagged) < LINK_ROWS or 2 * len(tagged) < len(rows) or len(families) > LINK_FAMILIES:
                continue
            if any((f in families for i in self.item_ids(namer) for f in (marks.get(i) or {}).get('named') or [])):
                return (carrier, namer, families)
        return None

    def link_holds(self, carried: str, namer: str, families: set[str], index: dict[str, Any]) -> bool | None:
        own = set((index['marks'].get(carried) or {}).get('fam') or []) & families
        named = set((index['marks'].get(namer) or {}).get('named') or []) & families
        return bool(own & named) if own and named else None

    def link_faults(self, part: int, main: int, device: str, lines: list[str], index: dict[str, Any]) -> list[str]:
        system = self.link_system(part, main, index)
        if not system:
            return []
        carrier, _, families = system
        marks = index['marks']
        faults = []
        for line in lines:
            carried, namer = (line, device) if carrier == part else (device, line)
            if self.link_holds(carried, namer, families, index) is not False:
                continue
            wanted = set(marks[namer].get('named') or []) & families
            good = [i for i in self.item_ids(carrier) if set(marks[i].get('fam') or []) & wanted and not self.sold_out(i) and i != carried][:4]
            faults.append(f"{carried} is of series {', '.join(sorted(set(marks[carried].get('fam') or []) & families))}, while {namer} takes {', '.join(sorted(wanted))}" + (f"; seen listings of that series: {', '.join(good)}" if good else f"; search that series with the item's words, or take another {self.items[main - 1].name} whose series the wanted lines carry"))
        return faults

    def series_for(self, number: int) -> list[str]:
        index = self.fit_index()
        marks = index['marks']
        counts: dict[str, int] = {}
        held: list[str] = []
        cart = self.cart_ids()
        for part, main in self.bound:
            system = self.link_system(part, main, index) if number in (part, main) else None
            if not system:
                continue
            for member in (part, main):
                for i in self.item_ids(member):
                    tags = set((marks.get(i) or {}).get('fam') or []) | set((marks.get(i) or {}).get('named') or [])
                    for family in sorted(tags & system[2]):
                        counts[family] = counts.get(family, 0) + 1
                        if i in cart and family not in held:
                            held.append(family)
        return (held + [f for f in sorted(counts, key=lambda f: (-counts[f], f)) if f not in held])[:LINK_SEARCHES]

    def pair_fits(self, device: str, part: str, part_no: int, main_no: int, index: dict[str, Any]) -> bool:
        system = self.link_system(part_no, main_no, index)
        if system:
            carrier, _, families = system
            carried, namer = (part, device) if carrier == part_no else (device, part)
            return self.link_holds(carried, namer, families, index) is True
        codes = set((index['marks'].get(device) or {}).get('codes') or [])
        if not codes:
            return False
        barred = set((index['marks'].get(part) or {}).get('bars') or [])
        return any((_code_hit(p, c) for p in self.fit_set(part, index) for c in codes)) and not any((_code_hit(p, c) for p in barred for c in codes))

    def screened(self, ident: str, number: int) -> bool:
        record = self.full.get(ident) or self.rows.get(ident) or {}
        block = _fact_block(self.full.get(ident) or {}) or {}
        text = _roots(' '.join((str(v) for v in record.values() if isinstance(v, (str, int, float)))) + ' ' + ' '.join((str(v) for v in block.values())))
        refs = {n for _, n in self.refs}
        others = set()
        for n, it in enumerate(self.items, 1):
            if n != number:
                others |= _roots(it.name)
        for owner, need in self.needs_now():
            prop, _, value = need.partition(':')
            value = value.strip()
            if owner != number or need in refs or not value or re.search(CHEAP_LIMIT, value.lower()) or re.match('\\s*(?:not|no|without)\\b', value, re.I) or re.search('\\b(?:if|unless|when)\\b', value, re.I) or (_roots(value) & others):
                continue
            wanted = _roots(value)
            if not wanted:
                continue
            if re.search('[0-9]', value) and block:
                keys = [k for k in block if _names(_stem(prop), _stem(k))]
                if keys and not any((wanted <= _roots(str(block[k])) for k in keys)):
                    return False
                if keys:
                    continue
            if not wanted <= text:
                return False
        return True

    @_soft('')
    def cheaper_set(self) -> str:
        if self.brief.get('pick') != 'cheapest' or not self.bound or self.set_tries >= 2 or self.rushed():
            return ''
        index = self.fit_index()
        cart = self.cart_ids()
        for part_no, main_no in self.bound:
            parts_of = [p for p, m in self.bound if m == main_no]
            devices = [i for i in cart if i in self.item_ids(main_no)]
            lines = {p: [i for i in cart if i in self.item_ids(p)] for p in parts_of}
            if len(devices) != 1 or any((len(v) != 1 for v in lines.values())):
                continue
            qty = lambda n: self.items[n - 1].qty
            price = lambda i: self.price_of(i) or 0
            now = price(devices[0]) * qty(main_no) + sum((price(v[0]) * qty(p) for p, v in lines.items()))
            best = None
            ok_parts = {p: sorted((i for i in self.item_ids(p) if self.buyable(i) and self.price_of(i) is not None and self.screened(i, p)), key=price) for p in parts_of}
            for device in sorted((i for i in self.item_ids(main_no) if self.buyable(i) and self.price_of(i) is not None), key=price):
                if self.clock() > LATE_STOP - 30 or price(device) * qty(main_no) >= (best[0] if best else now):
                    break
                if not self.screened(device, main_no):
                    continue
                pick = {}
                for p in parts_of:
                    first = next((i for i in ok_parts[p] if self.pair_fits(device, i, p, main_no, index)), None)
                    if first is None:
                        break
                    pick[p] = first
                if len(pick) != len(parts_of):
                    continue
                total = price(device) * qty(main_no) + sum((price(i) * qty(p) for p, i in pick.items()))
                if best is None or total < best[0]:
                    best = (total, device, pick)
            if not best or best[0] >= now:
                continue
            total, device, pick = best
            mark = (device,) + tuple(sorted(pick.values()))
            if mark in self.sets_tried:
                continue
            self.sets_tried.add(mark)
            self.set_tries += 1
            rest = [i for i in cart if i not in devices and all((i not in v for v in lines.values()))]
            planned = [device] + list(pick.values()) + rest
            spend = sum((price(i) * self.cart_lines.get(i, 1) for i in rest)) + total
            if isinstance(self.budget, (int, float)) and self.budget and spend > self.budget:
                continue
            self.fill_facts([i for i in planned if i not in self.full], self.tail() + 4)
            if not self.screened(device, main_no) or not all((self.screened(i, p) for p, i in pick.items())):
                continue
            self.check_cart(planned, SPEND_HARD, others=False)
            if not self.verdicts.get(self.check_key(planned)):
                continue
            want = {device: qty(main_no), **{i: qty(p) for p, i in pick.items()}, **{i: self.cart_lines.get(i, 1) for i in rest}}
            drop = [i for i in cart if i not in want]
            calls = self.cart_calls(want, drop)
            if not calls or len(calls) + self.tail() + 2 > self.left():
                continue
            done = []
            for args in calls:
                faults: list[str] = []
                args = _shape(args, self.schemas.get(self.roles.get('cart')), 'args', faults)
                if faults:
                    break
                reply = self.act(self.roles['cart'], args)
                if reply is None or self.finished:
                    break
                self.note_cart(self.roles['cart'], args)
                self.observe(self.roles['cart'], reply.get('observation'))
                done.append(_dump(args)[:100])
            return f'Cairn replaced the {self.items[main_no - 1].name} set with a cheaper one that fits ({device} with ' + ', '.join(pick.values()) + f'; {total:g} against {now:g}), which the checkout judge passed.'
        return ''

    def fit_faults(self, planned: list[str] | None=None) -> list[str]:
        if not self.bound:
            return []
        index = self.fit_index()
        cart = self.cart_ids() if planned is None else list(planned)
        faults = []
        for part, main in self.bound:
            devices = [i for i in cart if i in self.item_ids(main)]
            parts = [i for i in cart if i in self.item_ids(part)]
            if len(devices) != 1 or not parts:
                continue
            linked = self.link_faults(part, main, devices[0], parts, index)
            if linked:
                faults += linked
                continue
            codes = set(index['marks'].get(devices[0], {}).get('codes') or [])
            if not codes:
                continue
            barred = lambda i: set(index['marks'].get(i, {}).get('bars') or [])
            covers = lambda i: any((_code_hit(p, c) for p in self.fit_set(i, index) for c in codes)) and not any((_code_hit(p, c) for p in barred(i) for c in codes))
            for line in parts:
                fits = self.fit_set(line, index)
                if fits and (not covers(line)):
                    good = [i for i in self.item_ids(part) if covers(i) and (not self.sold_out(i)) and (i not in cart)][:4]
                    faults.append(f"{line} ({self.items[part - 1].name}) works with {', '.join(sorted(fits)[:4])}, not with {devices[0]} ({', '.join(sorted(codes))})" + (f"; seen parts of that kind that work with it: {', '.join(good)}" if good else '; no seen part of that kind works with it, so look for one or switch the device: ' + self.fit_plan(short=True)))
        return faults

    def fit_plan(self, short: bool=False) -> str:
        if not self.bound:
            return ''
        index = self.fit_index()
        lines = []
        for main in sorted({m for _, m in self.bound}):
            parts = [p for p, m in self.bound if m == main]
            tally: dict[str, dict[int, int]] = {}
            for p in parts:
                for i in self.item_ids(p):
                    if self.sold_out(i):
                        continue
                    for code in sorted(self.fit_set(i, index)):
                        tally.setdefault(code, {}).setdefault(p, 0)
                        tally[code][p] += 1
            for p in parts:
                system = self.link_system(p, main, index)
                for i in self.item_ids(p) if system and system[0] == p else []:
                    for code in sorted(set((index['marks'].get(i) or {}).get('fam') or []) & system[2]) if not self.sold_out(i) else ():
                        tally.setdefault(code, {}).setdefault(p, 0)
                        tally[code][p] += 1
            ranked = sorted(tally.items(), key=lambda kv: (-len(kv[1]), -sum(kv[1].values())))[:6]
            devices = {code: [i for i in self.item_ids(main) if code in ((index['marks'].get(i) or {}).get('named') or []) or any((_code_hit(code, c) for c in index['marks'].get(i, {}).get('codes') or []))][:2] for code, _ in ranked}
            text = '; '.join((f'{code}: ' + ', '.join((f'{n} {self.items[p - 1].name}' for p, n in sorted(per.items()))) + (f" (device seen: {', '.join(devices[code])})" if devices[code] else ' (device not seen yet)') for code, per in ranked))
            if text:
                lines.append(f"codes the {self.items[main - 1].name} candidates' parts name -> {text}")
            sets = self.cheapest_sets(main, parts, index) if self.brief.get('pick') == 'cheapest' else ''
            if sets:
                lines.append(sets)
        if not lines:
            return ''
        return ' | '.join(lines) if short else "[fit plan: a device fits a part when the part's text names the device's model code or another name it is sold as, or when the device's text names the series of the part's code; try one search of a code or series with the item's words, and if it finds nothing list the device's category and read the codes on its rows] " + ' | '.join(lines)

    @_soft('')
    def cheapest_sets(self, main: int, parts: list[int], index: dict[str, Any]) -> str:
        options = []
        systems = {part: self.link_system(part, main, index) for part in parts}
        shelves = {part: sorted(((self.price_of(i), i, self.fit_set(i, index), index['marks'].get(i, {}).get('bars') or []) for i in self.item_ids(part) if self.price_of(i) is not None and self.buyable(i)), key=lambda o: (o[0], o[1])) for part in parts}
        for device in self.item_ids(main):
            codes = index['marks'].get(device, {}).get('codes') or []
            price = self.price_of(device)
            if not (codes or (index['marks'].get(device, {}).get('named'))) or price is None or not self.buyable(device):
                continue
            total = price * self.items[main - 1].qty
            picks = [device]
            for part in parts:
                system = systems[part]
                fitting = next((i for _, i, fits, bars in shelves[part] if (any((_code_hit(p, c) for p in fits for c in codes)) and not any((_code_hit(p, c) for p in bars for c in codes))) or (system and system[0] == part and self.link_holds(i, device, system[2], index) is True)), None)
                if not fitting:
                    picks = []
                    break
                picks.append(fitting)
                total += (self.price_of(fitting) or 0.0) * self.items[part - 1].qty
            if picks:
                options.append((total, picks))
        options.sort(key=lambda o: o[0])
        if not options:
            return ''
        return 'lowest whole sets seen, requirements not yet checked: ' + '; '.join((f"{' + '.join(p)} = {t:g}" for t, p in options[:SET_SHOWN]))

    def missing_items(self) -> list[int]:
        cat_key = self.category_key()
        ids = [i for i in self.cart_ids() if (self.held_units(i) or 0) > 0]
        if not cat_key or len(ids) >= len(self.items):
            return []
        labels = [str(r.get(cat_key) or '') for r in self.rows.values()]
        held = [str((self.rows.get(i) or {}).get(cat_key) or '') for i in ids]
        return [n for n, item in enumerate(self.items, 1) if any((self.owns(item, label) for label in labels)) and (not any((self.owns(item, label) for label in held)))]

    def states_needs(self, ident: str, number: int) -> bool:
        block = _fact_block(self.full.get(ident) or {}) or {}
        for owner, need in self.needs_now():
            if owner != number:
                continue
            prop, _, value = need.partition(':')
            split = lambda text: set(re.sub('[,/;|]', ' ', _words(text)).split())
            words = split(value)
            if not words:
                return False
            if not any((_names(_spelled(prop), _spelled(k)) and words <= split(str(v)) for k, v in block.items())):
                return False
        return True

    def fill_short_cart(self) -> bool:
        cart = self.roles.get('cart') or ''
        bound = {n for pair in self.bound for n in pair}
        for number in self.missing_items():
            item = self.items[number - 1]
            fits = [i for i in self.item_ids(number) if i in self.full and i not in self.cart_lines and self.buyable(i) and self.price_of(i) is not None and self.states_needs(i, number)]
            fits.sort(key=lambda i: self.price_of(i) or 0.0)
            pick = fits[0] if fits and number not in bound else None
            if pick and isinstance(self.budget, (int, float)):
                held = sum(((self.price_of(i) or 0.0) * (self.held_units(i) or 0) for i in self.cart_ids()))
                cost = (self.price_of(pick) or 0.0) * (1 if self.brief.get('budget_scope') == 'each' else item.qty)
                if cost + (0.0 if self.brief.get('budget_scope') == 'each' else held) > self.budget + 1e-09:
                    pick = None
            calls = self.cart_calls({**{i: self.cart_lines[i] for i in self.cart_ids() if i in self.cart_lines}, pick: item.qty}, []) if pick else None
            if not calls or len(calls) + 1 > self.left():
                return False
            for args in calls:
                faults: list[str] = []
                args = _shape(args, self.schemas.get(cart), 'args', faults)
                if faults or self.act(cart, args) is None:
                    return False
                self.note_cart(cart, args)
        return True

    def part_shelves(self) -> None:
        cat_key = self.category_key()
        labels = sorted({str(row.get(cat_key) or '').strip() for row in self.rows.values()} - {''}) if cat_key else []
        moved = False
        for item in self.items:
            name = _roots(item.name)
            if not name or not item.shelf.strip() or not any((other is not item and _words(other.shelf) == _words(item.shelf) for other in self.items)):
                continue
            if any((other is not item and _roots(other.name) == name for other in self.items)):
                continue
            own = [label for label in labels if _roots(label) == name and _words(label) != _words(item.shelf)]
            if len(own) == 1 and not any((_words(other.shelf) == _words(own[0]) for other in self.items)):
                item.shelf = own[0]
                moved = True
        if moved:
            self.owners_seen = {}
            self.fit_cached = None

    def fuller_label(self, number: int, label: str) -> str:
        cat_key = self.category_key()
        mine = _roots(self.items[number - 1].name)
        if len(mine) < 2 or mine <= _roots(label) or not cat_key or (self.items[number - 1].shelf and _roots(label) == _roots(self.items[number - 1].shelf)):
            return ''
        return next((seen for seen in sorted({str(r.get(cat_key) or '') for r in self.rows.values()}) if seen and mine <= _roots(seen)), '')

    def named_label(self, number: int, label: str) -> str:
        item = self.items[number - 1]
        cat_key = self.category_key()
        wanted = _words(item.shelf or '')
        if not wanted or not cat_key or _words(label) == wanted:
            return ''
        here = next((str(r.get(cat_key)) for r in self.rows.values() if _words(str(r.get(cat_key) or '')) == wanted), '')
        return here

    def line_faults(self) -> list[str]:
        self.adopt_labels()
        cat_key = self.category_key()
        ids = [i for i in self.cart_ids() if (self.held_units(i) or 0) > 0]
        if not ids or not cat_key:
            return []
        label = {i: str((self.rows.get(i) or {}).get(cat_key) or '') for i in ids}
        known = {n for n, item in enumerate(self.items, 1) if any((self.owns(item, str(r.get(cat_key) or '')) for r in self.rows.values()))}
        owner = {i: [n for n, item in enumerate(self.items, 1) if self.owns(item, label[i])] for i in ids}
        faults: list[str] = []
        for n, item in enumerate(self.items, 1):
            if n not in known:
                continue
            lines = [i for i in ids if n in owner[i]]
            if not lines:
                faults.append(f'item {n} ({item.name}) has no line in the cart')
            elif len([i for i in lines if owner[i] == [n]]) > 1:
                faults.append(f"item {n} ({item.name}) has {len(lines)} lines ({', '.join(lines)}); keep one")
            for i in lines:
                have = self.held_units(i)
                if owner[i] == [n] and have != item.qty:
                    faults.append(f'{i} is held at {have} unit(s); item {n} ({item.name}) wants {item.qty}')
                fuller = self.fuller_label(n, label[i]) or self.named_label(n, label[i])
                if fuller:
                    faults.append(f'{i} is from {label[i]}, but the store has the label {fuller}, which names item {n} ({item.name}) in full: take the line from there')
        if len(known) == len(self.items):
            for i in ids:
                if not owner[i]:
                    faults.append(f"{i} ({label[i] or 'unknown kind'}) is not a kind the shopper asked for: take it out")
        for i in ids:
            if self.sold_out(i):
                faults.append(f'{i} is sold out')
        prices = {i: self.price_of(i) for i in ids}
        if isinstance(self.budget, (int, float)) and all((p is not None for p in prices.values())):
            if self.brief.get('budget_scope') == 'each':
                over = [i for i in ids if self.budget < prices[i] <= 10 * self.budget]
                faults += [f'{i} costs {prices[i]:g}, over the {self.budget:g} limit for each item' for i in over]
            else:
                total = sum((prices[i] * self.held_units(i) for i in ids))
                if self.budget + 1e-09 < total <= 10 * self.budget:
                    faults.append(f'the total is {total:g}, over the budget of {self.budget:g}')
        return faults

    def count_fixes(self) -> list[tuple[str, int, int]]:
        cat_key = self.category_key()
        if not cat_key:
            return []
        out = []
        for ident in self.cart_ids():
            have = self.held_units(ident) or 0
            owners = [n for n, item in enumerate(self.items, 1) if self.owns(item, str((self.rows.get(ident) or {}).get(cat_key) or ''))]
            mine = [i for i in self.cart_ids() if (self.cart_lines.get(i, 1) or 0) > 0 and len(owners) == 1 and self.owns(self.items[owners[0] - 1], str((self.rows.get(i) or {}).get(cat_key) or ''))]
            if have > 0 and len(owners) == 1 and (len(mine) == 1) and (have != self.items[owners[0] - 1].qty) and (not self.sold_out(ident)):
                out.append((ident, have, self.items[owners[0] - 1].qty))
        return out

    def fix_counts(self, wrong: list[tuple[str, int, int]]) -> list[str]:
        name = self.roles.get('cart') or ''
        schema = self.schemas.get(name) or {}
        props = schema.get('properties') or {}
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _kinds(v) and ('enum' not in v)]
        target = next((k for t, k in sorted(self.id_args) if t == name and k in texts), None) or next((k for k in schema.get('required') or [] if k in texts), None) or (texts[0] if len(texts) == 1 else None)
        count = next((k for k, v in props.items() if isinstance(v, dict) and 'integer' in _kinds(v)), None)
        mode = next((k for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and (len(v['enum']) >= 2)), None)
        if not name or not target or (not count):
            return []
        calls: list[dict[str, Any]] = []
        for ident, have, want in wrong:
            if self.cart_sets(name):
                calls.append({target: ident, count: want})
            elif mode:
                options = [str(o) for o in props[mode]['enum']]
                off = next((o for o in options if re.search('remov|delet|drop|clear|take', o, re.I)), options[1])
                on = next((o for o in options if o != off), options[0])
                calls += [{target: ident, mode: off, count: have}, {target: ident, mode: on, count: want}]
            else:
                return []
        if len(calls) + 3 > self.left():
            return []
        done = []
        for args in calls:
            faults: list[str] = []
            args = _shape(args, schema, 'args', faults)
            if faults:
                break
            reply = self.act(name, args)
            if reply is None or self.finished:
                break
            self.note_cart(name, args)
            self.cart_said = _dump(reply.get('observation'))
            self.cart_said_at = self.step
            self.observe(name, reply.get('observation'))
            done.append(_dump(args) + ' -> ' + self.show(reply.get('observation'))[:300])
        return done

    def check_key(self, ids: list[str]) -> str:
        return '|'.join(sorted(ids)) + f'#{self.version}'

    def settle_refs(self) -> dict[int, list[str]]:
        """Pointer requirements with no value read yet, per item, in the last LATE_STEPS steps (POINTER_SETTLE)."""
        if not POINTER_SETTLE or self.left() > LATE_STEPS:
            return {}
        out: dict[int, list[str]] = {}
        for number, need in self.refs:
            if not 1 <= number <= len(self.items) or need in self.ref_values:
                continue
            item = self.items[number - 1]
            if need in item.musts + item.told and need not in item.dropped and (not (V14_SETTLE_OPENED and _v14_chain_reached(self, need))):
                out.setdefault(number, []).append(need)
        return out

    def check_cart(self, ids: list[str] | None=None, limit: float=SPEND_SOFT, others: bool=True) -> str:
        lead = ids is not None
        ids = ids if lead else self.cart_ids()
        key = self.check_key(ids)
        seen = key + ('#settled' if self.settle_refs() else '')
        if seen in self.checked or not self.judges(limit) or (not ids):
            return ''
        self.checked.add(key)
        self.checked.add(seen)
        head = CHECK_FIT if SILENT_FIT and others and self.brief.get('pick') in ('cheapest', 'most', 'least') else CHECK
        prompt = head + '\n\nREQUEST:\n' + self.request + '\n\nREQUIREMENTS IN FORCE:\n' + self.ledger(settle=True)
        if lead:
            quantity = '; '.join((f'item {n}: quantity {it.qty}' for n, it in enumerate(self.items, 1)))
            prompt += '\n\nCART (planned, judge these listings as if they were carted at the requested quantities: ' + quantity + '):\n' + ', '.join(ids)
        else:
            prompt += '\n\nCART:\n' + self.cart_text()
        prompt += "\n\nRECORDS OF THE CART'S LISTINGS:\n" + '\n'.join((f'{i}: ' + ('SOLD OUT (the store says it can no longer be bought). ' if self.sold_out(i) else '') + self.record_of(i) for i in ids))
        if others and self.brief.get('pick') in ('cheapest', 'most', 'least'):
            prompt += ('\n\nOTHER LISTINGS SEEN INSIDE THE BUDGET (cheapest first; ROW = only its search row was read):\n' if V14_CHEAP_VIEW and self.brief.get('pick') == 'cheapest' else f"\n\nOTHER LISTINGS SEEN ({'highest' if self.brief.get('pick') == 'most' else 'lowest'} {str(self.brief.get('pick_measure') or '').strip()} first where the record gives it):\n" if V16_OBJECTIVE and self.brief.get('pick') in ('most', 'least') and str(self.brief.get('pick_measure') or '').strip() else '\n\nOTHER LISTINGS SEEN (newest first):\n') + self.others(ids, 15)
        judges = self.judges(limit)
        got = None
        if len(judges) > 1 and not lead and not self.audited and self.brief.get('pick') not in ('cheapest', 'most', 'least'):
            got = self.ask_json(prompt, [LIGHT], 3000, head)
            if got:
                judges = [HEAVY] if got.get('ok') is False and HEAVY in self.judges(limit) else []
        if judges and not self.no_credit:
            got = self.ask_json(prompt, judges, 3000, head) or got
        if got or seen == key or key not in self.verdicts:
            self.verdicts[key] = bool(got) and got.get('ok') is not False
        if not got or got.get('ok') is not False:
            unknown = [str(u) for u in _items((got or {}).get('unverified')) if len(str(u).strip()) > 3 and str(u).strip().lower() not in NO_NAME][:4] if V14_UNKNOWN_OK and not lead else []
            held = self.__dict__.setdefault('v14_unknown_held', set())
            if unknown and key not in held and self.left() > self.tail() + V14_UNKNOWN_ROOM:
                held.add(key)
                return "A careful review cannot see these requirements on the records of the cart's listings yet: " + '; '.join(unknown) + '. Open the page that would state them (or a listing that states them) to check; if no listing shows them, check out the cart as it is.'
            return ''
        self.leads = [i for i in self.leads if i not in ids]
        problems = [str(p) for p in _items(got.get('problems'))][:5]
        better = [str(b) for b in _items(got.get('better')) if str(b) in self.rows and (not self.sold_out(str(b)))][:4]
        self.__dict__.setdefault('check_better', {})[key] = better
        text = 'A careful review says this cart is not right yet: ' + '; '.join(problems or ['see the requirements'])
        if better:
            text += '. Listings that look better: ' + ', '.join(better)
        return text + '. Fix the cart (or show the review is wrong by re-reading the records), then check out.'

    def refuse_trail(self) -> str:
        live = {need for _, need in self.needs_now()}
        if self.refuse_trailed or self.left() < TRAIL_ROOM or self.clock() > HUNT_BY or not any((need in live and need not in self.ref_values for _, need in self.refs)):
            return ''
        self.refuse_trailed = True
        text, _ = self.trail(HUNT_BY)
        return text + 'Search for those values now and buy what fits; end without a purchase only if nothing does.' if text else ''

    def early_trail(self) -> str:
        live = {need for _, need in self.needs_now()}
        if self.left() < TRAIL_ROOM or self.clock() > HUNT_BY or not any((need in live and need not in self.ref_values for _, need in self.refs)):
            return ''
        self.early_done = True
        kept = (self.trails, self.trail_blocks)
        self.trails, self.trail_room = 0, EARLY_TRAILS
        try:
            text, _ = self.trail(HUNT_BY)
        finally:
            (self.trails, self.trail_blocks), self.trail_room = kept, None
        return text

    def page_read(self, ident: str) -> bool:
        page = self.roles.get('offer')
        return ident in self.opened and (not page or not self.single_target(page) or page in self.views.get(ident, ()))

    def trail(self, stop: float | None=None) -> tuple[str, bool]:
        live = {need for _, need in self.needs_now()}
        pending = [need for _, need in self.refs if need in live and need not in self.ref_values]
        tool = self.roles.get('offer') or self.roles.get('open')
        target = self.single_target(tool)
        seen: list[str] = []
        lost: list[str] = []
        while pending and self.trails < min(6 if self.left() > 15 else 4, self.trail_room or 6) and (self.cost < SPEND_HARD) and (stop is None or self.clock() <= stop):
            if V14_LIVE_LOOPS:
                live = {need for _, need in self.needs_now()}
                pending = [p for p in pending if p in live]
                if not pending:
                    break
            self.trails += 1
            records = []
            for ident in reversed(self.seen_order):
                record = self.full.get(ident) or self.rows.get(ident) if self.page_read(ident) else None
                if record and len(records) < 45:
                    silent = [n.partition(':')[0].strip() for n, ids_ in self.silent.items() if ident in ids_]
                    marks = (f'[gives no {silent[0]}: not the listing] ' if silent else '') + (f'[{self.not_link[ident]}: not the listing a chain describes] ' if ident in self.not_link else '')
                    records.append('OPENED ' + marks + _dump(_clip(record, 300))[:1400])
            for ident in reversed(self.seen_order):
                if len(records) >= 60:
                    break
                if not self.page_read(ident) or not (self.full.get(ident) or self.rows.get(ident)):
                    records.append('ROW ' + (_dump(_clip(self.full[ident], 120))[:700] if ident in self.full else _dump(_clip(self.rows.get(ident), 80))[:300]))
            prompt = TRAIL + '\n\nREQUIREMENTS WITH A VALUE ON ANOTHER LISTING:\n' + '\n'.join(pending)
            prompt += '\n\nRECORDS (newest first):\n' + '\n'.join(records)
            got = self.ask_json(prompt, [LIGHT] + ([HEAVY] if self.cost + HEAVY_ROOM <= SPEND_HARD else []), 4500) or {}
            self.trail_got = _clip(got, 150)
            reach: list[str] = []
            lost = []
            gaps: list[tuple[str, str]] = []
            walks: list[dict[str, Any]] = []
            for chain in _items(got.get('chains')):
                if not isinstance(chain, dict):
                    continue
                need = next((p for p in pending if p == str(chain.get('need') or '').strip()), None) or (pending[0] if len(pending) == 1 else None)
                if not need:
                    continue
                links = [l for l in _items(chain.get('links')) if isinstance(l, dict)]
                if not links:
                    continue
                ids = [str(l.get('id') or '').strip() for l in links]
                start = ids[0] if ids and self.page_read(ids[0]) else ''
                wrong = self.start_mismatch(need, start) if start else ''
                if wrong:
                    about, _, words = wrong.partition(' || ')
                    lost.append(f'{need} -> find {about} ({start} does not match the description)' + (f' (search: {words})' if words else ''))
                    gaps.append((about, words))
                    walks.append({**links[0], 'not': start})
                    continue
                clash = next(((k, i, c) for k, (l, i) in enumerate(zip(links, ids)) if k >= 1 and i and self.page_read(i) for c in [self.link_clash(l, i)] if c), None)
                if clash:
                    k, wrong_id, why = clash
                    self.not_link[wrong_id] = why
                    about = str(links[k].get('about') or '').strip() or 'the listing the previous page names'
                    shop = str(links[k].get('shop') or '').strip()
                    words = ' '.join([shop] + list(self.link_values(links[k]).values())) if shop else str(links[k].get('find') or '').strip()
                    lost.append(f'{need} -> find {about} ({wrong_id} is not it: {why})' + (f' (search: {words})' if words else ''))
                    gaps.append((about, words))
                    walks.append({**links[k], 'not': wrong_id})
                    continue
                ended = links and all((self.page_read(i) for i in ids)) and (chain.get('done') is True and str(chain.get('value') or '').strip() or not str(links[-1].get('find') or '').strip())
                further = self.sends_further(need, ids[-1]) if ended else ''
                if further:
                    about, _, words = further.partition(' || ')
                    lost.append(f'{need} -> find {about} (named on {ids[-1]})' + (f' (search: {words})' if words else ''))
                    gaps.append((about, words))
                    continue
                if chain.get('done') is True and links and all((self.page_read(i) for i in ids)) and str(chain.get('value') or '').strip():
                    self.ref_values[need] = self.partner_value(need, ids[-1], str(chain['value']).strip()) or str(chain['value']).strip()
                    if V14_PARTNER_WANTED:
                        _v14_mark_partner(self, need, ids[-1])
                    self.version += 1
                    continue
                if links and all((self.page_read(i) for i in ids)) and (not str(links[-1].get('find') or '').strip()):
                    if not str(chain.get('value') or '').strip() and self.silent_page(need, ids[-1]):
                        about = str(links[-1].get('about') or '').strip() or need.partition(':')[2].strip()
                        lost.append(f'{need} -> find another listing like the one described ({ids[-1]} gives no ' + need.partition(':')[0].strip() + ')')
                        gaps.append((about, self.silent_search(ids[-1], about)))
                        walks.append({**links[-1], 'not': ids[-1]})
                        continue
                    read = str(chain.get('value') or '').strip()
                    self.ref_values[need] = (self.partner_value(need, ids[-1], read) if read else '') or read or f'as stated on {ids[-1]}'
                    if V14_PARTNER_WANTED and read:
                        _v14_mark_partner(self, need, ids[-1])
                    self.version += 1
                    continue
                closed = [i for i in ids if i in self.rows and not self.page_read(i)]
                if closed:
                    reach += [i for i in closed if i not in reach]
                else:
                    gap = next((l for l, i in zip(links, ids) if i not in self.rows), {})
                    if gap is links[0] and not ids[0] and not str(gap.get('shop') or '').strip():
                        self.no_listing[need] = self.no_listing.get(need, 0) + 1
                        if self.no_listing[need] >= 2:
                            self.refs = [(n, r) for n, r in self.refs if r != need]
                            continue
                    about = str(gap.get('about') or '') or 'the listing it points at'
                    words = str(gap.get('find') or '').strip()
                    if V21_LINK_TYPED:
                        self.__dict__.setdefault('v21_shops', {})[about] = str(gap.get('shop') or '').strip()
                    lost.append(f'{need} -> find {about}' + (f' (search: {words})' if words else ''))
                    gaps.append((about, words))
                    if gap:
                        walks.append(gap)
            pending = [p for p in pending if p not in self.ref_values]
            if not reach and walks and tool and target and self.walk_searches < WALK_SEARCHES and self.left() > 6 and not self.finished:
                walked = self.walk_link(walks[0], tool, target)
                if walked is not None:
                    seen += walked
                    if self.walk_hit:
                        lost = lost[1:]
                    elif walked and not self.finished:
                        continue
                    break
            if not reach and gaps and tool and target and (self.left() > 12) and (self.link_searches < _v21_link_cap(self)):
                reach = [i for i in self.find_link(*gaps[0]) if not any((i in s for s in self.silent.values())) and i not in self.not_link]
                if self.link_hit:
                    seen.append(f"{self.link_hit}: an opened page of the shop this chain names that shows the values its description gives; read the value from it")
                    lost = lost[1:]
            if not reach or not tool or (not target) or (self.left() < len(reach) + (2 if not lost and not gaps else 4)) or self.finished:
                break
            for ident in reach[:max(0, min(3, 6 - len(seen)))]:
                faults: list[str] = []
                args = _shape({target: ident}, self.schemas.get(tool), 'args', faults)
                if faults or self.rushed():
                    break
                reply = self.act(tool, args)
                if reply is None or self.finished:
                    break
                self.observe(tool, reply.get('observation'))
                seen.append(f'{ident}: ' + self.show(reply.get('observation'))[:1500])
        if V14_LIVE_LOOPS:
            live = {need for _, need in self.needs_now()}
            lost = [l for l in lost if l.split(' -> ', 1)[0] in live]
        text = ''
        if seen:
            text += '[Cairn opened the pages a requirement points at]\n' + '\n'.join(seen) + '\n'
        if self.ref_values:
            text += '[values read from the pages requirements point at] ' + '; '.join((f'{k} -> {v}' + self.other_than(k) for k, v in self.ref_values.items())) + '\n'
        hold = bool(lost) and self.trail_blocks < (3 if self.left() > 15 else 2) and (self.left() > 5)
        if hold:
            self.trail_blocks += 1
            text += 'The order counts only after every page a requirement points at has been opened in full (a search row is not enough), following each page that refers to a further listing. Still to find and open: ' + ' | '.join(lost[:3]) + ". Search for it by its shop's name together with the values its description gives (the shop's other listings of that kind are not it), open the row of that shop whose page shows those values, apply the value its page gives, then check out."
        return (text, hold)

    def start_clash(self, need: str, sentence: str, record: dict[str, Any]) -> str:
        text = ' '.join(re.findall('[a-z0-9]+', sentence.lower()))
        own = ' '.join(re.findall('[a-z0-9]+', _words(need.partition(':')[0])))
        for key, value in (_fact_block(record) or {}).items():
            name = ' '.join(re.findall('[a-z0-9]+', _words(key)))
            if not name or name == own or len(name) < 3 or not isinstance(value, (str, int, float)):
                continue
            shown = set(re.findall('[a-z0-9]+', str(value).lower()))
            if shown and shown <= set(name.split()):
                continue
            for found in re.finditer('(?<![a-z0-9])' + re.escape(name) + '(?![a-z0-9])', text):
                if any((re.search('[0-9]', w) for w in text[:found.start()].split()[-3:])):
                    continue
                after = text[found.end():].split()
                described = after[0] if after else ''
                near = set(text[:found.start()].split()[-5:] + after[:5])
                if len(described) >= 3 and not re.search('[0-9]', described) and described not in shown and not (shown & near):
                    return f'{name}: page {value} vs described {described}'
        cat_key = self.category_key()
        label = str(record.get(cat_key) or '') if cat_key else ''
        if not label:
            return ''
        padded = f' {text} '
        for key, value in (_fact_block(record) or {}).items():
            name = ' '.join(re.findall('[a-z0-9]+', _words(key)))
            if not name or name == own or not isinstance(value, (str, int, float)):
                continue
            mine = ' '.join(re.findall('[a-z0-9]+', str(value).lower()))
            others = set()
            for other in self.full.values():
                if other is record or str(other.get(cat_key) or '') != label:
                    continue
                for k, v in (_fact_block(other) or {}).items():
                    if _squeezed(k) == _squeezed(key) and isinstance(v, (str, int, float)):
                        for part in re.split('[,/;]', str(v).lower()):
                            part = ' '.join(re.findall('[a-z0-9]+', part))
                            if len(part) >= 4 and not re.search('[0-9]', part):
                                others.add(part)
            for part in sorted(others, key=len, reverse=True):
                if f' {part} ' in padded and part not in mine and not any((f' {w} ' in padded for w in mine.split() if len(w) >= 4)):
                    return f'{name}: page {value} vs described {part}'
        return ''

    @_soft('')
    def start_mismatch(self, need: str, ident: str) -> str:
        key = (need, ident)
        if key in self.start_checks:
            return ''
        if len(self.start_checks) >= 3 or not (self.full.get(ident) or self.rows.get(ident)):
            return ''
        page = _dump(_clip(self.full.get(ident) or self.rows.get(ident), 600))[:3500]
        said = set(re.findall('[a-z0-9]{3,}', need.lower()))
        sentence = max(re.split('(?<=[.!?;])\\s+', self.request), key=lambda s: len(said & set(re.findall('[a-z0-9]{3,}', s.lower()))), default='')
        clash = self.start_clash(need, sentence, self.full.get(ident) or self.rows.get(ident) or {})
        if clash:
            found = need.partition(':')[2].strip()
            self.start_checks[key] = found
            return found
        ask = ('A requirement takes its value from another listing, which it describes:\n' + need + ('\nThe request says it in these words (they decide the described values): ' + sentence.strip() if sentence.strip() else '') + '\n\nA shopping agent took the page below as that described listing (the first page of the chain). Does this page match the description in every value the description gives for that listing (its shop, its kind of product, each property value)? Return ONE JSON object and nothing else: {"matches": true or false, "missing": "the described values this page does not show, else an empty string", "find": "when false, the description of the listing to look for, in the requirement\'s words, else an empty string", "search": "when false, a short store search for it: the shop name, one described value, then the product noun, else an empty string"}\n\nPAGE ' + ident + ':\n' + page)
        got = self.ask_json(ask, [LIGHT], 400) or {}
        found = ''
        own = _stem(need.partition(':')[0])
        parts = [str(p) for p in got.get('missing')] if isinstance(got.get('missing'), list) else [str(got.get('missing') or '')]
        first = re.split('[.;:(\\n]', parts[0])[0] if parts else ''
        rest = [] if own and first.strip() and own <= _stem(first) else [p for p in parts if p.strip()]
        got = {**got, 'missing': '; '.join((p.strip() for p in parts if p.strip()))}
        if got.get('matches') is False and str(got.get('missing') or '').strip() and not rest:
            got = {**got, 'matches': True}
        if got.get('matches') is False and str(got.get('missing') or '').strip():
            found = str(got.get('find') or '').strip() or need.partition(':')[2].strip()
            if str(got.get('search') or '').strip():
                found += ' || ' + str(got['search']).strip()
        self.start_checks[key] = found
        return found

    def silent_page(self, need: str, ident: str) -> bool:
        prop = _stem(need.partition(':')[0])
        record = self.full.get(ident) or self.rows.get(ident) or {}
        if not prop or not record or len(self.silent.get(need, set())) >= 2:
            return False
        if prop <= _stem(_dump(record)):
            return False
        self.silent.setdefault(need, set()).add(ident)
        self.known_said.add(ident)
        return True

    def short_fields(self, record: dict[str, Any]) -> dict[str, str]:
        out = {str(k): str(v) for k, v in record.items() if isinstance(v, (str, int, float)) and not isinstance(v, bool) and len(str(v)) <= 80}
        for k, v in (_fact_block(record) or {}).items():
            if len(str(v)) <= 120:
                out[str(k)] = str(v)
        return out

    @staticmethod
    def holds_value(text: str, value: str, prop: str='') -> bool:
        said = re.findall('[a-z0-9]+(?:\\.[0-9]+)?', str(text).lower())
        whole = re.findall('[a-z0-9]+(?:\\.[0-9]+)?', str(value).lower())
        noun = set(re.findall('[a-z0-9]+', _words(prop)))
        core = [w for w in whole if w not in noun]
        if not said:
            return False
        line = ' ' + ' '.join(said) + ' '
        have = set(said) | {w[:-1] for w in said if len(w) > 3 and w.endswith('s')}
        for want in [whole] + ([core] if core and core != whole else []):
            if not want:
                continue
            if ' ' + ' '.join(want) + ' ' in line:
                return True
            flat = ''.join(want)
            if any((''.join(said[i:i + k]) == flat for k in (1, 2, 3) for i in range(len(said)))):
                return True
            missing = [w for w in want if w not in have and not (len(w) > 3 and w.endswith('s') and w[:-1] in have)]
            if not missing or (len(want) >= 3 and len(missing) <= 1 and not missing[0][0].isdigit()):
                return True
        return False

    def page_shows(self, record: dict[str, Any], prop: str, value: str) -> bool:
        fields = self.short_fields(record)
        head = _roots(prop)
        last = (_words(prop).split() or [''])[-1]
        exact = [v for k, v in fields.items() if _stem(k) == _stem(prop)]
        named = exact or [v for k, v in fields.items() if _names(_stem(prop), _stem(k)) or (len(last) >= 5 and _words(k) == last) or (head and head <= _roots(k))]
        if named:
            return any((self.holds_value(v, value, prop) for v in named))
        return self.holds_value(' ; '.join(fields.values()), value, prop)

    def of_shop(self, record: dict[str, Any], shop: str) -> bool:
        not_names = (self.id_key, self.title_key())
        low = shop.lower().strip()
        return bool(low) and any((k not in not_names and isinstance(v, str) and len(v) <= 60 and re.search('(?<![a-z0-9])' + re.escape(low) + '(?![a-z0-9])', v.lower()) for k, v in record.items()))

    def link_values(self, link: dict[str, Any]) -> dict[str, str]:
        values = link.get('values')
        if not isinstance(values, dict):
            return {}
        return {str(k).strip(): str(v).strip() for k, v in values.items() if str(k).strip() and isinstance(v, (str, int, float)) and str(v).strip() and len(str(v)) <= 60}

    def other_than(self, need: str) -> str:
        got = str(self.ref_values.get(need) or '').strip()
        if not got or got.startswith('as stated on') or not re.search(OTHER_VALUE, need, re.I):
            return ''
        return f'; this requirement excludes {got}: the listing\'s ' + need.partition(':')[0].strip() + f' must be something other than {got}'

    def link_clash(self, link: dict[str, Any], ident: str) -> str:
        record = self.full.get(ident) or {}
        fields = self.short_fields(record)
        for prop, value in self.link_values(link).items():
            if re.search('[0-9]', value) or not prop:
                continue
            exact = [(k, v) for k, v in fields.items() if _stem(k) == _stem(prop)]
            last = (_words(prop).split() or [''])[-1]
            named = exact or [(k, v) for k, v in fields.items() if _names(_stem(prop), _stem(k)) or (len(last) >= 5 and _words(k) == last)]
            if named and not any((self.holds_value(v, value, prop) for _, v in named)):
                return f'{named[0][0]}: {named[0][1]}'[:80]
        return ''

    def walk_link(self, link: dict[str, Any], tool: str, target: str) -> list[str] | None:
        self.walk_hit = False
        shop = str(link.get('shop') or '').strip()
        values = self.link_values(link)
        kind = str(link.get('kind') or '').strip()
        plan = self.value_template()
        if not shop or len(shop) > 40 or not values or not plan:
            return None
        skip = {str(link.get('not') or '')} | {i for ids in self.silent.values() for i in ids} | set(self.not_link)

        def fits(ident: str) -> bool:
            record = self.full.get(ident) or self.rows.get(ident) or {}
            return ident not in skip and self.of_shop(record, shop) and all((self.page_shows(record, p, v) for p, v in values.items()))

        def shown(ident: str) -> int:
            record = self.rows.get(ident) or {}
            return sum((self.page_shows(record, p, v) for p, v in values.items()))
        for ident in sorted(self.opened):
            if self.page_read(ident) and fits(ident):
                if ident in self.known_said:
                    return None
                self.known_said.add(ident)
                self.walk_hit = True
                return [f'{ident}: an opened page of {shop} that shows every value the link gives ({", ".join(values.values())[:120]}); it is that link: read the chain on from it']
        key = shop.lower() + '|' + '|'.join(sorted((v.lower() for v in values.values())))
        state = self.walked.setdefault(key, {'done': [], 'next': {}})
        texts: list[str] = []
        opens = 0
        looks = 0

        joiner, many, page = (self.roles.get('compare'), self.compare_target(), self.roles.get('offer'))
        paired = [bool(joiner and many and not self.compare_bare() and (not page or not self.single_target(page)))]

        def open_rows(ids: list[str]) -> bool:
            nonlocal opens
            ids = list(ids)
            while paired[0] and len(ids) >= 2:
                if opens >= LINK_OPENS or self.left() < 6 or self.rushed() or self.finished:
                    return False
                group, ids = ids[:max(2, min(self.compare_room(), 4))], ids[max(2, min(self.compare_room(), 4)):]
                faults: list[str] = []
                args = _shape({many: group}, self.schemas.get(joiner), 'args', faults)
                if faults:
                    paired[0] = False
                    ids = group + ids
                    break
                reply = self.act(joiner, args)
                if reply is None or self.finished:
                    return False
                opens += 1
                observation = reply.get('observation')
                self.observe(joiner, observation)
                self.note_view(joiner, observation)
                texts.append(', '.join(group) + ': ' + self.show(observation)[:2400])
                if not any((self.page_read(i) for i in group)):
                    paired[0] = False
                    ids = [i for i in group if not self.page_read(i)] + ids
                    break
                hit = next((i for i in group if fits(i)), None)
                if hit:
                    return True
            for ident in ids:
                if opens >= LINK_OPENS or self.left() < 6 or self.rushed() or self.finished:
                    return False
                faults: list[str] = []
                args = _shape({target: ident}, self.schemas.get(tool), 'args', faults)
                if faults:
                    return False
                reply = self.act(tool, args)
                if reply is None or self.finished:
                    return False
                opens += 1
                observation = reply.get('observation')
                self.observe(tool, observation)
                texts.append(f'{ident}: ' + self.show(observation)[:1500])
                if fits(ident):
                    return True
            return False
        mine = sorted((i for i, row in self.rows.items() if i not in skip and not self.page_read(i) and self.of_shop(row, shop)), key=lambda i: -shown(i))
        full = [i for i in mine if values and shown(i) == len(values)]
        if full and (open_rows(full[:LINK_OPENS]) or opens >= LINK_OPENS):
            return texts
        tool_s, base, field = plan
        words = list(values.values())
        plain = _no_decimals(' '.join([shop] + words))
        queries = [' '.join([shop] + words)] + ([plain] if plain != ' '.join([shop] + words) and len(plain.split()) > len(shop.split()) else []) + [f'{shop} {w}' for w in words[:3]] + ([f'{shop} {kind.split()[-1]}'] if kind.split() else []) + [shop]
        queries = list(dict.fromkeys((' '.join(q.split()) for q in queries)))
        if self.lone_store():
            queries = [max(shop.split(), key=len)]
        while looks < 3 and self.walk_searches < WALK_SEARCHES and self.left() > 12 and not self.rushed() and not self.finished and opens < LINK_OPENS:
            paged = next(((q, v) for q, v in state['next'].items() if v is not None), None)
            query = paged[0] if paged else next((q for q in queries if q not in state['done']), None)
            if query is None:
                break
            call = {**base, field: query}
            if paged:
                plan_pages = state['next'][query]
                call[plan_pages[0]] = plan_pages[1]
                state['next'][query] = None
            faults: list[str] = []
            args = _shape(call, self.schemas.get(tool_s), 'args', faults)
            if faults:
                state['done'].append(query)
                continue
            if not paged:
                state['done'].append(query)
            looks += 1
            self.walk_searches += 1
            reply = self.act(tool_s, args)
            if reply is None or self.finished:
                break
            observation = reply.get('observation')
            self.observe(tool_s, observation)
            rows = [i for i, _ in self.records_in(observation)]
            ours = sorted((i for i in rows if i not in skip and self.of_shop(self.rows.get(i) or {}, shop)), key=lambda i: -shown(i))
            fresh = [i for i in ours if not self.page_read(i)]
            if any((fits(i) for i in ours if self.page_read(i))):
                break
            if open_rows(fresh):
                return texts
            more = self.paging(tool_s, observation)
            if ours and more and more[3] is not None:
                state['next'][query] = (more[2], more[3])
        return texts if (texts or looks) else None

    def silent_search(self, ident: str, about: str) -> str:
        cat_key = self.category_key()
        not_names = self.not_maker_keys()
        row = self.rows.get(ident) or {}
        low = about.lower()
        shop = next((str(v).strip() for k, v in row.items() if k != cat_key and k not in not_names and isinstance(v, str) and 2 < len(v.strip()) <= 40 and v.strip().lower() not in NO_NAME and re.search('(?<![a-z0-9])' + re.escape(v.strip().lower()) + '(?![a-z0-9])', low)), '')
        label = str(row.get(cat_key) or '').strip() if cat_key else ''
        return ' '.join((x for x in (shop, label) if x)) if shop else ' '.join(about.split()[:4])

    @_soft('')
    def partner_value(self, need: str, ident: str, value: str) -> str:
        key = (need, ident)
        if key in self.partner_checks:
            return self.partner_checks[key]
        record = self.full.get(ident) or self.rows.get(ident)
        if not record or not value or len(self.partner_checks) >= 3:
            return ''
        page = _dump(_clip(record, 600))[:3500]
        said = set(re.findall('[a-z0-9]{3,}', need.lower()))
        sentence = max(re.split('(?<=[.!?;])\\s+', self.request), key=lambda s: len(said & set(re.findall('[a-z0-9]{3,}', s.lower()))), default='')
        ask = ('A shopping request takes a value from another listing:\n' + need + ('\nThe request says it in these words: ' + sentence.strip() if sentence.strip() else '') + f'\n\nThe last page of that chain is below. The value it states for that property is "{value}". Does the request ask for that value itself, or for a different value that this page names as going with it (the value it pairs with or goes together with)? Return ONE JSON object and nothing else: {{"asks_for": "same" or "partner", "partner": "when partner, that other value exactly as this page writes it, else an empty string"}}\n\nPAGE ' + ident + ':\n' + page)
        if V14_PAIRING and _v14_rule_pairs(self, need, ident, value):
            ask = ask.replace(' Return ONE JSON object', ' ' + V14_PAIR_HINT + ' Return ONE JSON object', 1)
        got = self.ask_json(ask, [LIGHT], 300) or {}
        other = str(got.get('partner') or '').strip() if got.get('asks_for') == 'partner' else ''
        if other and (other.lower() == value.lower() or other.lower() not in page.lower()):
            other = ''
        self.partner_checks[key] = other
        return other

    @_soft('')
    def sends_further(self, need: str, ident: str) -> str:
        key = (need, ident)
        if key in self.page_checks:
            return self.page_checks[key]
        if len(self.page_checks) >= 3 or not (self.full.get(ident) or self.rows.get(ident)):
            return ''
        page = _dump(_clip(self.full.get(ident) or self.rows.get(ident), 600))[:3500]
        ask = ('A shopping agent follows a requirement whose value is to be read from another listing:\n' + need + '\n\nIt has opened the page below, the last one of that chain. Does this page itself say that the value for that requirement is to be read from yet another listing (it names a different listing for it)? Return ONE JSON object and nothing else: {"further": true or false, "find": "when true, the words of this page that describe that other listing (its shop, its kind, the values it gives), else an empty string", "search": "when true, a short store search for it: the shop name, one value this page gives for that listing, then the product noun, else an empty string", "property": "when true, the property whose value this page sends to that other listing, else an empty string"}\n\nPAGE ' + ident + ':\n' + page)
        got = self.ask_json(ask, [LIGHT], 400) or {}
        found = str(got.get('find') or '').strip() if got.get('further') is True else ''
        sent_prop = _stem(str(got.get('property') or ''))
        if found and not (sent_prop and _names(_stem(need.partition(':')[0]), sent_prop) or _names(sent_prop, _stem(need.partition(':')[0]))):
            found = ''
        if found and str(got.get('search') or '').strip():
            found += ' || ' + str(got['search']).strip()
        self.page_checks[key] = found
        return found

    def not_maker_keys(self) -> tuple[Any, ...]:
        return (self.id_key, self.category_key(), self.title_key())

    def shop_rows(self, about: str, ids: list[str]) -> list[str]:
        not_names = self.not_maker_keys()
        low = about.lower()
        out = []
        for ident in ids:
            row = self.rows.get(ident) or {}
            names = [str(v).strip() for k, v in row.items() if isinstance(v, str) and 2 < len(v.strip()) <= 40 and k not in not_names and v.strip().lower() not in NO_NAME]
            if ident not in self.opened and any((re.search('(?<![a-z0-9])' + re.escape(n.lower()) + '(?![a-z0-9])', low) for n in names)):
                out.append(ident)
        return out

    def opened_shop(self, about: str) -> list[str]:
        not_names = self.not_maker_keys()
        low = about.lower()
        out = []
        for ident in sorted(self.opened):
            row = self.rows.get(ident) or {}
            names = [str(v).strip() for k, v in row.items() if isinstance(v, str) and 2 < len(v.strip()) <= 40 and k not in not_names and v.strip().lower() not in NO_NAME]
            if any((re.search('(?<![a-z0-9])' + re.escape(n.lower()) + '(?![a-z0-9])', low) for n in names)):
                out.append(ident)
        return out

    def store_kept(self, words: set[str]) -> set[str]:
        rows = [set(re.findall('[a-z0-9]+', _dump(row).lower())) for row in self.rows.values()]
        if not rows:
            return {w for w in words if w.isdigit()}
        kept = set()
        for word in words:
            if word.isdigit():
                kept.add(word)
                continue
            share = sum((word in row for row in rows))
            if share and (len(rows) < 4 or share * 2 < len(rows)):
                kept.add(word)
        return kept

    def find_link(self, about: str, words: str) -> list[str]:
        self.link_hit = ''
        not_names = self.not_maker_keys()
        known: list[str] = []
        named = {w for ident in self.shop_rows(about, list(self.rows)) + self.opened_shop(about) for k, v in (self.rows.get(ident) or {}).items() if isinstance(v, str) and len(v.strip()) <= 40 and k not in not_names and v.strip().lower() not in NO_NAME for w in re.findall('[a-z0-9]{3,}', v.lower())}
        kinds = {w for r in self.rows.values() for w in re.findall('[a-z0-9]+', str(r.get(self.category_key() or '') or '').lower())}
        values = self.store_kept({w for w in re.findall('[a-z0-9]+', (words or about).lower()) if len(w) >= 3 or w.isdigit()} - named - kinds)
        for ident in self.opened_shop(words.strip() or about):
            if ident in self.known_said:
                continue
            stack, leaves = ([self.full.get(ident) or self.rows.get(ident) or {}], [])
            while stack:
                node = stack.pop()
                if isinstance(node, (dict, list)):
                    stack += list(node.values()) if isinstance(node, dict) else node
                elif len(str(node)) <= 80:
                    leaves.append(str(node))
            text = ' '.join(leaves).lower()
            if values and all((re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', text) for v in values)):
                self.link_hit = ident
                self.known_said.add(ident)
                return []
        plan = self.value_template()
        memo = ' '.join(words.lower().split())
        if memo and memo in self.link_seen:
            known = self.shop_rows(about, self.link_seen[memo])
        elif plan and words:
            tool, base, field = plan
            shop = str((self.__dict__.get('v21_shops') or {}).get(about) or '').strip() if V21_LINK_TYPED else ''
            for query in dict.fromkeys((words, ' '.join(words.split()[:2])) + ((shop,) if len(shop) >= 3 else ())):
                faults: list[str] = []
                args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
                if faults:
                    break
                self.link_searches += 1
                reply = self.act(tool, args)
                if reply is None:
                    break
                observation = reply.get('observation')
                self.observe(tool, observation)
                self.link_seen[memo] = [i for i, _ in self.records_in(observation)]
                known = self.shop_rows(about, self.link_seen[memo])
                if (known if V21_LINK_TYPED else self.link_seen[memo]):
                    break
        kind = self.store_kept({w for w in re.findall('[a-z0-9]{3,}', (words or about).lower())} - named)

        def of_kind(ids: list[str]) -> list[str]:
            return [i for i in ids if not kind or kind & set(re.findall('[a-z0-9]{3,}', _dump(self.rows.get(i) or {}).lower()))]
        return (of_kind(known) or of_kind(self.shop_rows(about, list(reversed(self.seen_order)))) or known)[:2]

    def anchor_view(self) -> None:
        tool = self.offer_tool()
        target = self.single_target(tool)
        got = self.trail_got if isinstance(self.trail_got, dict) else {}
        unread: list[str] = []
        for chain in _items(got.get('chains')):
            for link in _items(chain.get('links')) if isinstance(chain, dict) else []:
                ident = str(link.get('id') or '').strip() if isinstance(link, dict) else ''
                if ident in self.rows and not self.page_read(ident) and ident not in unread:
                    unread.append(ident)
        if not unread or not tool or not target or self.finished or self.rushed():
            return
        self.anchor_done = True
        faults: list[str] = []
        args = _shape({target: unread[0]}, self.schemas.get(tool), 'args', faults)
        if faults:
            return
        reply = self.act(tool, args)
        if reply is None:
            return
        self.absorb(reply.get('observation'))

    def offer_tool(self) -> str | None:
        return self.roles.get('offer') or self.roles.get('open')

    def reread_offers(self, only: list[str] | None=None) -> str:
        tool = self.offer_tool()
        target = self.single_target(tool)
        if not tool or not target:
            return ''
        since = max(self.step - 2, self.refused_at)
        unread = self.unread_lines()
        stale = [i for i in self.cart_ids() if (self.offer_seen.get(i, -99) < since or i in unread) and i not in self.gone]
        base_read = list(stale)
        if stale and self.left() < len(stale) + 5:
            base_read = [i for i in stale if i in unread][:max(0, self.left() - 1)]
            stale = stale if _v18_keep_stale(self, stale) else base_read
        if only is not None:
            stale, base_read = ([i for i in only if i in self.cart_ids()], [])
        quiet = set(stale) - set(base_read)
        if not stale:
            return ''
        lines = []
        for ident in stale:
            faults: list[str] = []
            args = _shape({target: ident}, self.schemas.get(tool), 'args', faults)
            if faults or self.rushed():
                break
            before = dict(self.rows.get(ident) or {})
            reply = self.act(tool, args)
            if reply is None or self.finished:
                break
            observation = reply.get('observation')
            self.offer_seen[ident] = self.step
            self.observe(tool, observation)
            after = self.rows.get(ident) or {}
            moved = [k for k, v in after.items() if k in before and before[k] != v and (not isinstance(v, (dict, list)))]
            if moved and (ident not in quiet or _v18_page_out(self, ident)):
                lines.append(f"{ident} changed ({', '.join(moved[:4])}): {_dump(_clip(observation, 300))[:900]}")
        if lines:
            self.version += 1
        return '\n'.join(lines)

    def sold_out(self, ident: str) -> bool:
        return ident in self.unavailable or ident in self.gone

    def overrides(self, ident: str) -> list[tuple[str, str]]:
        texts: list[str] = []

        def walk(node: Any, depth: int) -> None:
            if depth > 4:
                return
            if isinstance(node, str):
                texts.append(node)
            elif isinstance(node, dict):
                for value in node.values():
                    walk(value, depth + 1)
            elif isinstance(node, list):
                for value in node:
                    walk(value, depth + 1)
        walk(self.rows.get(ident) or self.full.get(ident) or {}, 0)
        found: list[tuple[str, str]] = []
        for text in texts:
            for sentence in re.split('(?<=[.!?])\\s+(?=[A-Z])', text):
                sentence = sentence.strip()
                m = re.match(OVERRIDE_FOR, sentence, re.I) or re.match(OVERRIDE_TAKE, sentence, re.I)
                if not m and re.search(OVERRIDE_MARK, sentence, re.I):
                    m = re.match(OVERRIDE_TAKEN, sentence, re.I)
                if not m:
                    continue
                prop, pointer = m.group(1).strip().lower(), m.group(2).strip()
                if prop and not any((_stem(prop) == _stem(p) for p, _ in found)):
                    found.append((prop, pointer))
        return found

    def override_hint(self) -> str:
        if self.left() <= self.tail() + 2:
            return ''
        needs = self.needs_now()
        cat_key = self.category_key()
        lines = []
        for line in self.cart_ids():
            number = self.owner_of(str((self.rows.get(line) or {}).get(cat_key) or '')) if cat_key else 0
            mine = [need for n, need in needs if not number or n == number]
            for prop, pointer in self.overrides(line):
                mark = f'{line}|{_words(prop)}'
                hit = [need for need in mine if _same_prop(need.split(':', 1)[0], prop)]
                if not hit or mark in self.override_held:
                    continue
                self.override_held.add(mark)
                lines.append(f"the page of {line} says its {prop} comes from another listing ({pointer[:160]}), so the requirement '{hit[0]}' is judged on that listing's {prop}, not on {line}'s own attributes or title")
        if not lines:
            return ''
        return '[Cairn] ' + '; '.join(lines[:3]) + '. Find that listing (search its maker, seller or kind), open its page, and keep the cart line only if that value meets the requirement; otherwise replace the line with a listing whose own attributes meet it, then check out.'

    def support(self, ident: str, need: str) -> str:
        prop, _, value = need.partition(':')
        prop, value = prop.strip(), value.strip()
        wanted = _roots(value)
        record = self.full.get(ident) or {}
        if not prop or not wanted or not record:
            return ''
        block = _fact_block(record) or {}
        named = [k for k in block if _names(_stem(prop), _stem(k))]
        if named:
            return 'attr' if any((wanted <= _roots(str(block[k])) for k in named)) else ''
        title = self.title_key()
        short = [str(v) for v in block.values()] + ([str(record.get(title))] if title and record.get(title) else [])
        if any((wanted <= _roots(t) for t in short)):
            return 'attr'
        long = [str(v) for k, v in record.items() if isinstance(v, str) and k != title and len(v) > 120]
        return 'text' if any((wanted <= _roots(t) for t in long)) else ''

    @_soft('')
    def proof_hold(self) -> str:
        if self.proof_done or self.left() < max(self.max_steps // 3, self.tail() + 9) or self.rushed() or self.clock() > HUNT_BY:
            return ''
        cat_key = self.category_key()
        refs = {n for _, n in self.refs}
        words = lambda text: set(re.findall('[a-z0-9]+', str(text).lower()))
        near = lambda a, b: any((x[:6] == y[:6] for x in a for y in b if len(x) >= 5 and len(y) >= 5))
        flagged = None
        for line in self.cart_ids():
            record = self.full.get(line) or {}
            block = _fact_block(record) or {}
            label = str((self.rows.get(line) or record).get(cat_key) or '') if cat_key else ''
            number = self.owner_of(label) if label else 0
            if not number or not block:
                continue
            item = self.items[number - 1]
            for owner, need in self.needs_now():
                prop, _, value = need.partition(':')
                head, _, rest = value.partition(',')
                value = head if len(rest.split()) > 4 else value
                prop, value = prop.strip(), value.split('(')[0].strip()
                if owner != number or need in refs or not prop or not value or len(value.split()) > 4 or ',' in value or re.search('[0-9]', value) or re.search(CHEAP_LIMIT, value.lower()) or re.match('\\s*(?:not|no|without)\\b', value, re.I):
                    continue
                wanted, own = words(value), words(_words(prop))
                exact = [k for k in block if words(_words(k)) in (own, own | words(item.name))]
                qualified = [k for k in block if k not in exact and (own < words(_words(k)) or (near(own, words(_words(k))) and len(words(_words(k))) > len(own) and (not V15_PROOF_FIX or all(((x in words(_words(k)) or near({x}, words(_words(k)))) for x in own)))))]
                if not wanted or exact or not qualified or any((wanted <= words(block[k]) for k in qualified)):
                    continue
                if not wanted <= words(' '.join((str(v) for v in record.values() if isinstance(v, str)))):
                    continue
                flagged = (line, number, need, value, qualified[0], wanted, own)
                break
            if flagged:
                break
        if not flagged:
            return ''
        self.proof_done = True
        line, number, need, value, key, wanted, own = flagged
        plan = self.value_template()
        noun = self.hunt_words(number)[0]
        found: list[str] = []
        if plan:
            tool, base, field = plan
            call = {**base, field: f'{value} {noun}'.strip()}
            for _ in range(3):
                if self.left() < self.tail() + 8 or self.rushed() or self.finished:
                    break
                faults: list[str] = []
                args = _shape(call, self.schemas.get(tool), 'args', faults)
                if faults:
                    break
                reply = self.act(tool, args)
                if reply is None or self.finished:
                    break
                observation = reply.get('observation')
                self.observe(tool, observation)
                found += [i for i, _ in self.records_in(observation) if i not in found]
                more = self.paging(tool, observation)
                if not more or more[3] is None:
                    break
                call = {**call, more[2]: more[3]}
        item = self.items[number - 1]
        qty = self.cart_lines.get(line, 1) if isinstance(self.cart_lines.get(line), int) else 1
        total = sum(((self.price_of(i) or 0) * (q if isinstance(q, int) else 1) for i, q in self.cart_lines.items()))
        room = (self.budget - total + (self.price_of(line) or 0) * qty) if isinstance(self.budget, (int, float)) else None
        seen = [i for i in dict.fromkeys(found + self.item_ids(number)) if i != line and i not in self.cart_ids() and self.buyable(i) and wanted <= words(_dump(self.rows.get(i) or {})) and (room is None or (self.price_of(i) or 0) * qty <= room)]
        fresh = [i for i in seen if i in found] + [i for i in seen if i not in found]
        if fresh and self.left() >= self.tail() + 6:
            self.fill_facts(fresh[:6], 6)
        index = self.fit_index()
        devices = [i for p, m in self.bound if p == number for i in self.cart_ids() if i in self.item_ids(m)]
        codes = set(index['marks'].get(devices[0], {}).get('codes') or []) if len(devices) == 1 else set()
        proposals = []
        for i in fresh[:6]:
            block = _fact_block(self.full.get(i) or {}) or {}
            stated = [k for k, v in block.items() if wanted <= words(v) and (near(own, words(_words(k))) or own <= words(_words(k)))] or [k for k, v in block.items() if wanted <= words(v)]
            if not stated:
                continue
            fits = self.fit_set(i, index) if codes else set()
            note = (' (its fits list names the device in the cart)' if any((_code_hit(p, c) for p in fits for c in codes)) else ' (its fits list does not name the device in the cart)' if fits else '') if codes else ''
            proposals.append(f'{i} at {self.price_of(i)}: {stated[0]} = {block[stated[0]]}{note}')
        if not proposals:
            return ''
        return (f'{line} ({item.name}) states "{value}" only in its title or text, while its attribute "{key}" says "{(_fact_block(self.full.get(line) or {}) or {}).get(key)}": that line may not count for "{need.split(",")[0]}". '
                + 'Read listings of that kind whose attributes state it: ' + '; '.join(proposals[:4]) + '. Swap in the first one that meets every requirement in force (and works with the device in the cart), then check out; if none does, keep the cart and check out.')

    @_soft('')
    def slice_hold(self) -> str:
        pick = self.brief.get('pick')
        measure = str(self.brief.get('pick_measure') or '').strip()
        if self.slice_done or pick not in ('most', 'least') or not measure or self.clock() > HUNT_BY or self.left() < self.tail() + 11 or self.rushed():
            return ''
        self.slice_done = True
        plan = self.value_template()
        if not plan:
            return ''
        tool, base, field = plan
        cat_key, title = (self.category_key(), self.title_key())
        best = 'lowest' if pick == 'least' else 'highest'

        def measured(ident: str) -> tuple[float | None, str]:
            block = _fact_block(self.full.get(ident) or {}) or {}
            key = next((k for k in block if _names(_stem(measure), _stem(k))), None)
            figure = re.search('\\d+(?:\\.\\d+)?', str(block.get(key))) if key else None
            return (float(figure.group(0)) if figure else None, f'{key}: {block[key]}' if key else f'{measure} not stated')
        reports = []
        added = 0
        for number, item in enumerate(self.items, 1):
            limits = []
            for owner, need in self.needs_now():
                prop, _, value = need.partition(':')
                floor = re.search(FLOOR, value.strip().lower()) if owner == number else None
                figure = re.match('\\d+(?:\\.\\d+)?', floor.group(1)) if floor else None
                if not figure:
                    continue
                hits = 0
                for ident in self.item_ids(number):
                    block = _fact_block(self.full.get(ident) or {}) or {}
                    whole = next((m.group(0) for k, v in block.items() if _names(_stem(prop), _stem(k)) for m in [re.match('\\d+', str(v))] if m), None)
                    if whole and title and re.search('(?<![0-9.])' + whole + '(?![0-9])', str((self.full.get(ident) or {}).get(title) or '')):
                        hits += 1
                if hits >= 2:
                    limits.append((hits, float(figure.group(0)), prop.strip()))
            if not limits:
                continue
            _, limit, prop = max(limits)
            own = _roots(item.name) | _roots(item.shelf or '')
            word = next((w for a in reversed(self.searched) for v in a.values() if isinstance(v, str) for w in re.findall('[a-z]{4,}', v.lower()) if _roots(w) & own), '') or self.hunt_words(number)[0]
            if not word:
                continue
            kept: list[str] = []
            start = int(limit) + 1
            for n in range(start, start + 8):
                if self.left() < self.tail() + 8 or self.rushed() or self.finished or self.clock() > HUNT_BY:
                    break
                faults: list[str] = []
                args = _shape({**base, field: f'{word} {n}'}, self.schemas.get(tool), 'args', faults)
                if faults:
                    break
                reply = self.act(tool, args)
                if reply is None or self.finished:
                    break
                observation = reply.get('observation')
                self.observe(tool, observation)
                for ident, row in self.records_in(observation):
                    if ident in kept or ident in self.cart_ids() or not self.buyable(ident):
                        continue
                    if title and not re.search('(?<![0-9.])' + str(n) + '(?![0-9])', str(row.get(title) or '')):
                        continue
                    if cat_key and not self.owns(item, str(row.get(cat_key) or '')):
                        continue
                    if isinstance(self.budget, (int, float)) and (self.price_of(ident) or 0) > self.budget:
                        continue
                    kept.append(ident)
            if kept and self.left() >= self.tail() + 4:
                self.fill_facts([i for i in kept if i not in self.full][:12], 12)
            added += len(kept)
            pool = list(dict.fromkeys([i for i in self.cart_ids() if i in self.item_ids(number)] + [i for i in kept if i in self.full]))
            ranked = sorted(pool, key=lambda i: (measured(i)[0] is None, (measured(i)[0] or 0) * (1 if pick == 'least' else -1)))
            lines = []
            for ident in ranked[:10]:
                block = _fact_block(self.full.get(ident) or {}) or {}
                shows = '; '.join((f'{k}: {v}' for k, v in block.items() if any((o == number and _names(_stem(n.partition(':')[0]), _stem(k)) for o, n in self.needs_now()))))
                lines.append(f'{ident} at {self.price_of(ident)}: {measured(ident)[1]}' + (f' | {shows}' if shows else '') + (' (in the cart)' if ident in self.cart_ids() else ''))
            reports.append(f'{item.name}: Cairn searched "{word} N" for N = {start} to {start + 7} ({len(kept)} rows carrying that figure in the title, read). Ranked by {measure}, {best} first:\n' + '\n'.join(lines))
        if not reports or not added:
            return ''
        return f'The pick is the {best} {measure} among fitting listings, and the listings read so far may not cover the shelf. ' + '\n'.join(reports) + f'\nPut the listing that meets every requirement in force with the {best} {measure} in the cart (check its attributes; convert units before comparing), then check out.'

    def free_text_lines(self, flagged: set[str]) -> list[str]:
        if self.left() <= self.tail() + 3:
            return []
        cat_key = self.category_key()
        refs = {n for _, n in self.refs}
        notes = []
        for line in self.cart_ids():
            label = str((self.rows.get(line) or self.full.get(line) or {}).get(cat_key) or '') if cat_key else ''
            number = self.owner_of(label) if label else 0
            if not number or line in flagged:
                continue
            for owner, need in self.needs_now():
                got = str(self.ref_values.get(need) or '').strip()
                if need in refs and got and not got.startswith('as stated on') and not re.search(OTHER_VALUE, need, re.I):
                    need = need.partition(':')[0].strip() + ': ' + got
                value = need.partition(':')[2].strip()
                if owner != number or need in refs or re.search('[0-9]', value) or re.search(CHEAP_LIMIT, value.lower()) or re.match('\\s*(?:not|no|without)\\b', value, re.I):
                    continue
                if self.support(line, need) != 'text':
                    continue
                better = [i for i in self.item_ids(number) if i != line and i in self.full and self.buyable(i) and self.support(i, need) == 'attr']
                if better:
                    flagged.add(line)
                    better.sort(key=lambda i: (self.price_of(i) is None, self.price_of(i) or 0))
                    notes.append(f'{line} does not show "{need}": only its description says it, while {", ".join(better[:3])} (read for the same item) state it in an attribute or the title. Take {line} out and cart the best of those that meets every requirement' + (' (the cheapest of them; a cheaper listing that says it only in its description does not count)' if self.brief.get('pick') == 'cheapest' else '') + '.')
                    break
        return notes

    def shows_need(self, ident: str, need: str) -> str:
        prop, _, value = need.partition(':')
        prop, value = prop.strip(), value.strip()
        if (not V14_NO_REDIRECT) and any((_same_prop(prop, p) for p, _ in self.overrides(ident))):
            return ''
        record = self.full.get(ident) or {}
        if not prop or not value or re.search(CHEAP_LIMIT, value.lower()) or any((need == n for _, n in self.refs)):
            return ''
        wanted = _roots(value)
        if not wanted:
            return ''
        block = _fact_block(record) or {}
        keys = [k for k in block if _names(_stem(prop), _stem(k))]
        if keys:
            hit = [k for k in keys if wanted <= _roots(str(block[k]))]
            return f'{hit[0]}={str(block[hit[0]])[:60]}' if hit else ''
        texts = [str(v) for v in record.values() if isinstance(v, str)] + [str(v) for v in block.values()]
        return f'"{value}" in its text' if any((wanted <= _roots(t) for t in texts)) else ''

    def pointed_lines(self) -> str:
        refs = [(n, need) for n, need in self.refs if 1 <= n <= len(self.items) and need not in self.items[n - 1].dropped and (not re.search(KM_OTHER_REF, str(need), re.I))]
        if not refs:
            return ''

        def owners(record: dict[str, Any]) -> set[str]:
            return {str(v).strip().lower() for k, v in record.items() if isinstance(v, str) and 0 < len(v.strip()) <= 40 and re.fullmatch(KM_OWNER_KEY, str(k).strip(), re.I)}

        def folded(text: str) -> set[str]:
            return {w[:-1] if len(w) > 3 and w.endswith('s') else w for w in re.findall('[a-z]{3,}', text.lower())}

        def plain(text: str) -> str:
            return re.sub('(?<=\\d),(?=\\d{3}\\b)', '', text)

        def shown(record: dict[str, Any]) -> str:
            parts = [str(v) for k, v in record.items() if isinstance(v, (str, int, float)) and (not isinstance(v, bool)) and (not re.search(KM_FREE_TEXT_KEY, str(k), re.I))]
            parts += [str(v) for v in (_fact_block(record) or {}).values() if isinstance(v, (str, int, float)) and (not isinstance(v, bool))]
            return plain(' '.join(parts))
        known, whole = (set(), set())
        for record in list(self.rows.values()) + list(self.full.values()):
            for owner in owners(record):
                known |= set(owner.split())
                whole.add(owner)
        cat_key = self.category_key() if len(self.items) > 1 else None
        notes = []
        for ident in self.cart_ids():
            record = self.full.get(ident) or self.rows.get(ident) or {}
            mine = owners(record)
            if not mine:
                continue
            mine_words = {w for o in mine for w in o.split()}
            text = shown(record)
            have, digits = (folded(text), set(re.findall('\\d+(?:\\.\\d+)?', text)))
            shelf = str(record.get(cat_key) or '') if cat_key else ''
            owner = next((n for n, item in enumerate(self.items, 1) if shelf and self.owns(item, shelf)), 0)
            for number, need in refs:
                if owner and owner != number:
                    continue
                desc = plain(str(need).split(':', 1)[1] if ':' in str(need) else str(need))
                names = {w.lower() for w in re.findall('\\b[A-Za-z]{4,}\\b', desc) if w[0].isupper() and w.lower() in known or w.lower() in whole}
                if not names or not names & mine_words:
                    continue
                words = folded(' '.join((w for w in re.findall('[A-Za-z]{3,}', desc) if w.lower() not in names and (not re.fullmatch(KM_REF_SKIP, w.lower())))))
                nums = set(re.findall('\\d+(?:\\.\\d+)?', desc))
                if len(words) < 2 or len(words & have) < 0.6 * len(words) or not nums <= digits:
                    continue
                prop = str(need).split(':', 1)[0].strip() if ':' in str(need) else 'value'
                notes.append(f'{ident} looks like the listing that the requirement "{str(need)[:150]}" points at: that listing is where the {prop} is read from (follow any listing its page refers to), not the item to buy. Put a different listing in the cart whose own {prop} matches it, then check out; only if {ident} really is the item the request asks for, send the checkout again.')
                break
        return ' '.join(notes[:2])

    def named_values(self, text: str) -> list[tuple[int, str]]:
        words = set(_km_store_words(text)[:KM_STORE_READS])
        out: list[tuple[int, str]] = []
        if not words:
            return out
        for number in range(1, len(self.items) + 1):
            for value, _ in self.value_words(number):
                if re.search(KM_PROBE_SKIP, value, re.I):
                    continue
                want = [w for w in _km_store_words(value) if not re.fullmatch(KM_STOP_RX, w)]
                if want and set(want) <= words and (number, value) not in out:
                    out.append((number, value))
        return out

    def read_pages(self, name: str, args: dict[str, Any], observation: Any, pages: int) -> list[tuple[str, Any]]:
        plan = self.paging(name, observation)
        param, value = (plan[2], plan[3]) if plan else (None, None)
        got: list[tuple[str, Any]] = []
        while param and value is not None and len(got) < pages and not self.finished:
            if self.left() - self.tail() < self.search_floor() or self.rushed() or self.clock() >= HUNT_BY:
                break
            faults: list[str] = []
            call = _shape({**args, param: value}, self.schemas.get(name), 'args', faults)
            if faults:
                break
            reply = self.act(name, call)
            if reply is None or self.finished:
                break
            seen = reply.get('observation')
            self.observe(name, seen)
            shown = self.show(seen)
            self.read_cache[name + _dump(call)] = (self.version, self.step, shown)
            got.append((f'{param}={_dump(value)}: {shown}', seen))
            after = self.paging(name, seen)
            value = after[3] if after else None
        return got

    def page_room(self, cheap: bool) -> int:
        spent = self.__dict__.get('cheap_pages_read' if cheap else 'value_pages_read', 0)
        return _v22_page_budget(self, cheap) - spent

    def page_spent(self, cheap: bool, pages: int) -> None:
        key = 'cheap_pages_read' if cheap else 'value_pages_read'
        self.__dict__[key] = self.__dict__.get(key, 0) + pages

    def search_floor(self) -> int:
        return KM_SEARCH_ROOM + 2 * len(self.items)

    def pages_wanted(self, count: int, shown: int, cheap: bool) -> int:
        cheap = cheap and KM_CHEAP_FULL_READ
        rows, limit = _v22_window(self, cheap, shown)
        if shown <= 0 or count <= shown or count > limit:
            return 0
        return -(-min(count, rows) // shown) - 1

    @_soft('')
    def value_ahead(self, name: str, args: dict[str, Any], observation: Any) -> str:
        pick = self.brief.get('pick')
        template = self.value_template()
        if pick in ('most', 'least') or not template or template[0] != name or self.lone_store():
            return ''
        plan = self.paging(name, observation)
        if not plan:
            return ''
        count, shown, param, value = plan
        given = args.get(param)
        later = given not in (None, 0, 1) if isinstance(given, int) and (not isinstance(given, bool)) else bool(str(given or '').strip())
        if later or value is None:
            return ''
        cheap = pick == 'cheapest'
        if cheap and (not KM_CHEAP_FULL_READ or self.price_sorted(observation)):
            return ''
        wanted = self.pages_wanted(count, shown, cheap)
        items_room = _v17_item_room(self, args, template) if cheap and V17_ITEM_PAGES and len(self.items) >= 2 else None
        if items_room is None and cheap and self.page_room(cheap) < wanted:
            return ''
        want = min(wanted, self.page_room(cheap) if items_room is None else items_room)
        if want <= 0:
            return ''
        named = self.named_values(str(args.get(template[2]) or ''))
        if not named:
            return ''
        got = self.read_pages(name, args, observation, want)
        if not got:
            return ''
        self.page_spent(cheap, len(got))
        if items_room is not None:
            _v17_item_spent(self, args, template, len(got))
        self.paged_obs = [seen for _, seen in got]
        read = shown * (len(got) + 1)
        values = ', '.join(sorted({v for _, v in named}))[:80]
        rest = f'\n[Cairn] {count} listings matched and {min(read, count)} rows are read; page on for the rest.' if cheap and count > read else ''
        return f'\n[Cairn read the next pages of this search itself, one step a page, because it names a requirement value ({values})]\n' + '\n'.join((t for t, _ in got)) + rest

    def store_vocab(self, leave_out: set[str] | None=None) -> dict[str, int]:
        size = len(self.rows) + len(self.full)
        known = self.__dict__.get('vocab_cache')
        if not leave_out and known and known[0] == size:
            return known[1]
        counts: dict[str, int] = {}
        title = self.title_key()
        for ident in set(self.rows) | set(self.full):
            if leave_out and ident in leave_out:
                continue
            words: set[str] = set()
            for record in (self.rows.get(ident) or {}, self.full.get(ident) or {}):
                parts = [str(v) for k, v in record.items() if isinstance(v, (str, int, float)) and (not isinstance(v, bool)) and (k == title or not re.search(KM_FREE_TEXT_KEY, str(k), re.I))]
                parts += [str(v) for v in (_fact_block(record) or {}).values() if isinstance(v, (str, int, float)) and (not isinstance(v, bool))]
                words |= set(re.findall('[a-z]{3,}', ' '.join(parts).lower()))
            for word in words:
                counts[word] = counts.get(word, 0) + 1
        if not leave_out:
            self.__dict__['vocab_cache'] = (size, counts)
        return counts

    def split_word(self, word: str, leave_out: set[str] | None=None) -> str:
        if not KM_SPLIT_SPELLING or len(word) < 8 or not word.isalpha():
            return ''
        vocab = self.store_vocab(leave_out)
        best, score = ('', 1)
        for cut in range(4, len(word) - 3):
            head, tail = (word[:cut], word[cut:])
            known = max(vocab.get(head, 0) if len(head) >= 5 else 0, vocab.get(tail, 0) if len(tail) >= 5 else 0)
            if known > score:
                best, score = (f'{head} {tail}', known)
        return best

    def fresh_search(self, name: str, args: dict[str, Any], field: str, query: str, cheap: bool, limit: int=99) -> tuple[str, list[Any]]:
        nxt = (self.shapes.get(name) or {}).get('next_arg')
        faults: list[str] = []
        call = _shape({**{k: v for k, v in args.items() if k not in (field, nxt)}, field: query}, self.schemas.get(name), 'args', faults)
        if faults:
            return ('', [])
        mark = name + _dump(call)
        if mark in self.read_cache:
            return ('', [])
        reply = self.act(name, call)
        if reply is None:
            return ('', [])
        seen = reply.get('observation')
        self.observe(name, seen)
        shown = self.show(seen)
        self.read_cache[mark] = (self.version, self.step, shown)
        plan = self.paging(name, seen)
        pages: list[tuple[str, Any]] = []
        if plan and plan[3] is not None and not (cheap and self.price_sorted(seen)):
            wanted = self.pages_wanted(plan[0], plan[1], cheap)
            want = 0 if cheap and min(self.page_room(cheap), limit) < wanted else min(wanted, self.page_room(cheap), limit)
            pages = self.read_pages(name, call, seen, want) if want > 0 else []
            self.page_spent(cheap, len(pages))
        return (shown + ''.join(('\n' + t for t, _ in pages)), [seen] + [o for _, o in pages])

    @_soft('')
    def split_search(self, name: str, args: dict[str, Any], observation: Any) -> str:
        plan = self.value_template()
        if not plan or plan[0] != name or self.finished or self.lone_store():
            return ''
        field = plan[2]
        text = args.get(field)
        cheap = self.brief.get('pick') == 'cheapest'
        pages = self.paging(name, observation)
        full_page = pages[0] > pages[1] if pages is not None else len(self.records_in(observation)) >= 6
        if not isinstance(text, str) or (not cheap and full_page):
            return ''
        tried = self.__dict__.setdefault('split_tried', set())
        for _, value in self.named_values(text):
            words = _km_store_words(value)
            if len(words) != 1 or words[0] in tried:
                continue
            split = self.split_word(words[0], {i for i, _ in self.records_in(observation)})
            if not split:
                continue
            tried.add(words[0])
            if self.left() - self.tail() < self.search_floor() or self.rushed() or self.clock() >= HUNT_BY:
                return ''
            query = ' '.join((split.split() + [w for w in _km_store_words(text) if w != words[0]])[:KM_STORE_READS])
            shown, seen = self.fresh_search(name, args, field, query, cheap)
            if not seen:
                return ''
            if cheap:
                self.paged_obs = list(self.paged_obs) + seen
            return f'\n[Cairn also searched {query!r}, since listings may write {words[0]!r} as {split!r}]\n' + shown
        return ''

    def probe_noun(self, number: int) -> str:
        item = self.items[number - 1]
        for label in (self.home_label(number), item.shelf or '', item.name):
            words = [w for w in _km_store_words(label) if len(w) >= 3 and w.isalpha() and (not re.fullmatch(KM_STOP_RX, w))]
            if words:
                return words[-1]
        return ''

    def probe_line(self, number: int, query: str, observations: list[Any]) -> str:
        item = self.items[number - 1]
        cat_key = self.category_key()
        title = self.title_key()
        ids = list(dict.fromkeys((i for seen in observations for i, _ in self.records_in(seen))))
        mine = [i for i in ids if self.buyable(i) and (not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or '')))]
        if self.brief.get('pick') == 'cheapest':
            mine.sort(key=lambda i: self.price_of(i) if self.price_of(i) is not None else float('inf'))
        shown = []
        for ident in mine[:KM_PROBE_ROWS]:
            price = self.price_of(ident)
            shown.append(f"{ident} {str((self.rows.get(ident) or {}).get(title) or '')[:70]}" + (f' ({price:g})' if price is not None else '') + (' [read]' if ident in self.full else ''))
        more = f' (+{len(mine) - KM_PROBE_ROWS} more of this kind)' if len(mine) > KM_PROBE_ROWS else ''
        return f'item {number} {query!r}: ' + ('; '.join(shown) + more if shown else 'no buyable row of this kind')

    @_soft('')
    def value_probes(self, spent_before: int=0) -> str:
        plan = self.value_template()
        if not plan or self.finished or self.rushed() or self.clock() >= HUNT_BY or self.lone_store():
            return ''
        tool, base, field = plan
        cheap = self.brief.get('pick') == 'cheapest'
        budget = min((KM_PROBE_BUDGET_CHEAP if cheap else KM_PROBE_BUDGET) - max(0, spent_before), self.left() - self.tail() - self.search_floor())
        if budget <= 0:
            return ''
        tried = self.__dict__.setdefault('split_tried', set())
        jobs = []
        for number in range(1, len(self.items) + 1):
            pairs = [(v, told) for v, told in self.value_words(number) if not re.search(KM_PROBE_SKIP, v, re.I)]
            ordered = list(dict.fromkeys([v for v, told in pairs if told] + [v for v, told in pairs if not told]))
            noun = self.probe_noun(number)
            singles = [(v, _km_store_words(v)) for v in ordered[:KM_PROBE_VALUES]]
            singles = [(v, w) for v, w in singles if w]
            mine = []
            if len(singles) >= 2:
                both = singles[0][1] + [w for w in singles[1][1] if w not in singles[0][1]]
                if len(both) <= 3:
                    mine.append((f'{singles[0][0]} + {singles[1][0]}', both))
            full = _v16_full_probe(self, ordered)
            mine = mine + ([full] if full else []) + singles
            mine += [(v, ('split', self.split_word(w[0]))) for v, w in singles if len(w) == 1 and w[0] not in tried]
            for rank, (value, words) in enumerate(mine):
                jobs.append((rank, number, value, words, noun))
        jobs.sort(key=lambda job: (job[0], job[1]))
        lines = []
        later = []
        for rank, number, value, words, noun in jobs:
            if budget <= 0 or self.finished or self.rushed() or self.clock() >= HUNT_BY or self.left() - self.tail() < self.search_floor():
                break
            label = value
            if isinstance(words, tuple):
                single, split = (_km_store_words(value)[0], words[1])
                if not split or single in tried:
                    continue
                tried.add(single)
                words = split.split()
                label = f'{value} written as {split}'
            query = _v16_probe_query(self, label, words, noun)
            spent = self.step
            _, seen = self.fresh_search(tool, base, field, query, cheap, _v16_probe_pages(self, label, budget - 1))
            budget -= max(1, self.step - spent)
            if seen:
                plan_seen = self.paging(tool, seen[0])
                read = len({i for o in seen for i, _ in self.records_in(o)})
                partial = f' [{plan_seen[0]} matched, {read} read]' if plan_seen and plan_seen[0] > read else ''
                lines.append(self.probe_line(number, query, seen) + partial + (f' [{label}]' if label != value or ' + ' in value else ''))
                if not cheap and len(seen) == 1 and plan_seen and plan_seen[3] is not None and plan_seen[0] > max(plan_seen[1], KM_VALUE_PAGE_MAX) and _v16_probe_pages(self, label, 1):
                    later.append((len(lines) - 1, number, query, seen[0]))
        extra: dict[int, str] = {}
        try:
            for at, number, query, first in later:
                if budget <= 0 or self.finished or self.rushed() or self.clock() >= HUNT_BY or self.page_room(False) <= 0:
                    break
                spent = self.step
                nxt = (self.shapes.get(tool) or {}).get('next_arg')
                faults: list[str] = []
                call = _shape({**{k: v for k, v in base.items() if k not in (field, nxt)}, field: query}, self.schemas.get(tool), 'args', faults)
                got = [] if faults else self.read_pages(tool, call, first, 1)
                if not got:
                    break
                self.page_spent(False, len(got))
                budget -= max(1, self.step - spent)
                count = (self.paging(tool, first) or (None,))[0]
                again = (self.paging(tool, got[0][1]) or (None,))[0]
                old = {i for i, _ in self.records_in(first)}
                new = [i for _, o in got for i, _ in self.records_in(o)]
                if count is None or again != count or old & set(new):
                    break
                read = len(old | set(new))
                extra[at] = self.probe_line(number, query, [o for _, o in got]).replace(f'item {number} {query!r}:', f'item {number} {query!r}, page 2:', 1) + (f' [{again} matched, {read} read]' if again > read else '')
        except Exception:
            pass
        lines = [part for at, line in enumerate(lines) for part in ([line, extra[at]] if at in extra else [line])]
        if not lines:
            return ''
        return "[Cairn searched the requirement values with a word of the item's shelf (a short search matches every word; buyable rows of the item's kind" + (', cheapest first' if cheap else '') + '; [read] = attributes already read)]\n' + '\n'.join(lines)

    def cheaper_fit_hint(self) -> str:
        if self.brief.get('pick') != 'cheapest' or self.cheap_holds >= CHEAP_HOLDS or self.left() <= self.tail() + 2:
            return ''
        cat_key = self.category_key()
        if not cat_key:
            return ''
        cart = self.cart_ids()
        needs = self.needs_now()
        units = {i: self.cart_lines.get(i) or 1 for i in cart}
        prices = {i: self.price_of(i) for i in cart}
        found = []
        for line in cart:
            price, kind = prices[line], str((self.rows.get(line) or {}).get(cat_key) or '').strip().lower()
            number = self.owner_of(str((self.rows.get(line) or {}).get(cat_key) or ''))
            if price is None or not kind or not number:
                continue
            if any((number in pair for pair in self.bound)):
                continue
            mine = [need for n, need in needs if n == number]
            best = None
            for ident in self.full:
                if ident in cart or not self.buyable(ident) or str((self.rows.get(ident) or self.full.get(ident) or {}).get(cat_key) or '').strip().lower() != kind:
                    continue
                cost = self.price_of(ident)
                if cost is None or cost >= price or (best and cost >= best[1]):
                    continue
                if isinstance(self.budget, (int, float)) and all((p is not None for p in prices.values())):
                    total = cost if self.brief.get('budget_scope') == 'each' else sum((prices[i] * units[i] for i in cart if i != line)) + cost * units[line]
                    if total > self.budget + 1e-09:
                        continue
                shown = [self.shows_need(ident, need) for need in mine]
                if all(shown):
                    best = (ident, cost, shown)
            if best:
                found.append((line, price, units[line], best))
        if not found:
            return ''
        mark = f'{self.version}|' + '|'.join(sorted((b[0] for _, _, _, b in found)))
        if mark in self.cheap_marks:
            return ''
        self.cheap_marks.add(mark)
        self.cheap_holds += 1
        parts = [f"{b[0]} at {b[1]:g} (opened; its record shows " + ('; '.join(b[2]) if b[2] else 'the item\'s category') + f") is cheaper than the cart line {line} at {price:g} in the same category" for line, price, _, b in found]
        swaps = '; '.join((f'take out {line} and add {b[0]} at {n} unit(s)' for line, _, n, b in found))
        return '[Cairn] The pick rule is the cheapest. ' + '. '.join(parts) + f'. Unless its record breaks a requirement in force, {swaps} (the cart tool\'s own way), then check out.'

    def swap_hint(self) -> str:
        lost = [i for i in self.cart_ids() if i not in self.gone and self.sold_out(i)]
        if not lost:
            return ''
        for ident in lost:
            self.gone[ident] = self.step
        self.leads = [i for i in self.leads if i not in lost]
        self.version += 1
        picks = self.replacements(lost)
        text = f"[Cairn] Sold out now: {', '.join(lost)} (the store shows it cannot be bought). It will not come back, so do not open it again."
        proven = [p for p in picks if self.proven(p)]
        if picks and not proven and self.left() > 6:
            return text + f" The listings read so far that look like replacements ({', '.join(picks[:3])}) do not state every requirement in their own attributes, so they are unproven. Read more listings of that kind (its category and the next pages of your searches) and take one whose attributes state each requirement; then take the sold-out line out and check out."
        picks = proven or picks
        if picks and self.left() <= 6:
            return text + f" Few steps are left: in this turn add {picks[0]} at the requested quantity and remove the sold-out line (two calls), then check out. Other listings already read that appear to fit: {', '.join(picks[1:]) or 'none'}."
        if picks and self.brief.get('pick') == 'cheapest':
            return text + f" Listings already read that appear to fit that item instead, cheapest first: {', '.join(picks)}. The pick rule is the cheapest, so unless you have already seen the whole fitting set, run one search under {picks[0]}'s price (the search's maximum price, if it has one) before you swap the sold-out line for the cheapest fitting listing."
        if picks:
            return text + f" Listings already read that appear to fit that item instead: {', '.join(picks)}. In this turn take the sold-out line out of the cart and add {picks[0]} at the requested quantity, then check out."
        return text + ' Remove that line from the cart and add the best other listing that fits; search for one if none you have read fits.'

    def proven(self, ident: str) -> bool:
        record = self.full.get(ident)
        cat_key = self.category_key()
        if not record:
            return False
        number = self.owner_of(str(record.get(cat_key) or '')) if cat_key else 0
        if not number:
            return True
        block = _fact_block(record) or {}
        refs = {n for _, n in self.refs}
        for owner, need in self.needs_now():
            prop = need.partition(':')[0].strip()
            if owner != number or need in refs or not prop:
                continue
            carried = any((other != ident and any((_names(_stem(prop), _stem(k)) for k in (_fact_block(self.full.get(other) or {}) or {}))) for other in self.item_ids(number) if other in self.full))
            if carried and not any((_names(_stem(prop), _stem(k)) for k in block)):
                return False
        return True

    def find_sold(self) -> str:
        ids = [i for i in self.cart_ids() if i not in self.gone]
        if any((self.sold_out(i) for i in ids)):
            return ''
        if len(ids) == 1:
            self.unavailable.add(ids[0])
            return ''
        return self.reread_offers() if ids else ''

    def replacements(self, lost: list[str]) -> list[str]:
        if not self.judges():
            return []
        records = []
        for ident in _v18_swap_order(self, lost):
            if ident in lost or ident in self.gone or self.sold_out(ident):
                continue
            records.append(_dump(_clip(self.full.get(ident) or self.rows.get(ident), 200))[:1200])
            if len(records) >= 25:
                break
        if not records:
            return []
        prompt = SWAP + '\n\nREQUEST:\n' + self.request + '\n\nREQUIREMENTS IN FORCE:\n' + self.ledger()
        prompt += '\n\nSOLD-OUT CART LINE:\n' + '\n'.join((f'{i}: {self.record_of(i)}' for i in lost)) + '\n\nCART NOW:\n' + self.cart_text()
        prompt += '\n\nOTHER LISTING RECORDS SEEN (newest first):\n' + '\n'.join(records)
        got = self.ask_json(prompt, self.judges()[::-1], 3500)
        fits: list[tuple[float, str]] = []
        for entry in _items((got or {}).get('fits')):
            ident = str(entry.get('id') if isinstance(entry, dict) else entry)
            price = entry.get('price') if isinstance(entry, dict) else None
            if ident in self.rows and ident not in lost and (ident not in self.gone) and (ident not in self.cart_ids()) and (ident not in [i for _, i in fits]):
                fits.append((float(price) if isinstance(price, (int, float)) and (not isinstance(price, bool)) else float('inf'), ident))
        ranked = [i for _, i in sorted(fits, key=lambda f: f[0])] if self.brief.get('pick') == 'cheapest' else [i for _, i in fits]
        return ranked[:4]

    def audit(self) -> str:
        if not self.judges() or (self.audited and (not self.review_due())):
            return ''
        again = self.audited
        self.audited = True
        self.__dict__['review_runs'] = self.__dict__.get('review_runs', 0) + 1
        try:
            return self.audit_once(again)
        finally:
            self.__dict__['review_named'] = list(self.leads)
            self.__dict__['review_at'] = self.review_mark()
            self.__dict__['review_gone'] = set(self.gone) | set(self.unavailable)

    def audit_once(self, again: bool=False) -> str:
        got = self.audit_call()
        if again and got is None:
            return ''
        kept = (self.lead_items, self.leads) if again else None
        if again:
            self.lead_items, self.leads = ({}, [])
        named = self.audit_fits(got)
        tried: set[str] = set()
        rechecked = False
        for _ in range(AUDIT_ROUNDS):
            if len(named) >= len(self.items):
                break
            rows = [str(i) for i in _items((got or {}).get('open')) if str(i) in self.rows and str(i) not in self.opened and str(i) not in tried and (not self.sold_out(str(i)))]
            if not rows:
                break
            tried.update(rows)
            if not self.open_rows(rows, 3, lean=True):
                break
            got = self.audit_call(light=True)
            named = self.audit_fits(got)
            rechecked = bool(named)
        if not named:
            if again and got is None and kept is not None:
                self.lead_items, self.leads = kept
            return ''
        self.lead_items = named
        self.leads = [i for ids in named.values() for i in ids]
        said = 'A careful review thinks these listings may fit: ' + '; '.join((f"item {k}: {', '.join(v)}" for k, v in named.items())) + (f" ({got.get('reason')})" if got.get('reason') else '')
        opened = [i for i in self.leads if i in self.full][:3]
        if opened:
            said += '.\nAlready opened (no step needed to read them again):\n' + '\n'.join((f'{i}: ' + self.record_of(i)[:700] for i in opened))
        if rechecked and opened and len(named) >= len(self.items):
            picks = [ids[0] for ids in named.values() if ids]
            self.check_cart(picks, SPEND_HARD)
            if self.verdicts.get(self.check_key(picks)):
                self.confirmed = picks[0]
                return 'An independent check of these listings\' records says they meet every requirement: ' + ', '.join(picks) + '.\nAlready opened (no step needed to read them again):\n' + '\n'.join((f'{i}: ' + self.record_of(i)[:700] for i in picks if i in self.full)) + '\nPut them in the cart at the requested quantities and check out now; end without a purchase only if a record shown here clearly breaks a requirement.'
        return said + '\nOpen the ones not shown here and buy what truly fits; end without a purchase only if each one fails.'

    def audit_call(self, light: bool=False) -> dict[str, Any] | None:
        records = []
        walked = set(self.walk_rows)
        for ident in self.audit_order(sorted(reversed(self.seen_order), key=lambda i: (i not in self.full, i not in walked))):
            if self.sold_out(ident):
                continue
            record = self.full.get(ident) if ident in self.full else None
            records.append('OPENED ' + _dump(_clip(record, 200))[:1200] if record else 'ROW ' + _dump(_clip(self.rows.get(ident), 120))[:500])
            if len(records) >= (30 + V14_REVIEW_ROWS + AUDIT_ROW_SLOTS if V14_REVIEW_WINDOW else 30):
                break
        if not records:
            self.__dict__['audit_answered'] = False
            return None
        prompt = AUDIT + '\n\nREQUEST:\n' + self.request + '\n\nREQUIREMENTS IN FORCE:\n' + self.ledger(settle=True)
        prompt += '\n\nLISTING RECORDS SEEN (newest first):\n' + '\n'.join(records)
        judges = self.judges()
        room = AUDIT_LIGHT_TOKENS if self.model_room() >= 60 else 4000
        if light:
            got = self.ask_json(prompt, [LIGHT] if self.cost < SPEND_HARD + AUDIT_ROOM else [], room)
            self.__dict__['audit_answered'] = got is not None
            return got
        got = self.ask_json(prompt, [LIGHT] if judges else [], room)
        if HEAVY in judges and not self.no_credit and not self.audit_fits(got):
            got = self.ask_json(prompt, [HEAVY], 4000) or got
        self.__dict__['audit_answered'] = got is not None
        return got

    def audit_order(self, order: list[str]) -> list[str]:
        try:
            order = [i for i in order if not self.sold_out(i)]
            ranks = self.__dict__.get('row_ranks') or {}
            cat_key = self.category_key()
            budget = self.budget
            cap = budget if isinstance(budget, (int, float)) and (not isinstance(budget, bool)) and budget > 0 else None

            def owner(ident: str) -> int:
                label = str((self.full.get(ident) or self.rows.get(ident) or {}).get(cat_key) or '') if cat_key else ''
                return next((n for n, item in enumerate(self.items, 1) if label and self.owns(item, label)), 0)

            def lifted(ident: str) -> bool:
                if ident in self.full or ident not in ranks or not self.buyable(ident) or not owner(ident):
                    return False
                price = self.price_of(ident)
                if cap is not None and price is not None and price > cap:
                    return False
                return ranks[ident][1] >= 2
            top = sorted([i for i in order if lifted(i)], key=lambda i: (-ranks[i][1], ranks[i][0]))[:AUDIT_ROW_SLOTS]
            first = [i for i in order if i in self.full and owner(i)]
            later = [i for i in order if i in self.full and (not owner(i))]
            rest = [i for i in order if i not in self.full and i not in top]
            kept, taken = (_v18_audit_kept(first, owner, 30) if V18_AUDIT_PER_ITEM else first[:30], [])
            for row in top:
                if len(kept) + len(taken) >= 30:
                    same = [i for i in reversed(kept) if owner(i) == owner(row)]
                    if len(same) < 2:
                        continue
                    kept.remove(same[0])
                taken.append(row)
            if V14_REVIEW_WINDOW:
                cheap = self.brief.get('pick') == 'cheapest'
                cands = [i for i in rest if i in self.rows and owner(i) and self.buyable(i) and (cap is None or self.price_of(i) is None or self.price_of(i) <= cap)]
                cands.sort(key=lambda i: (self.price_of(i) if self.price_of(i) is not None else float('inf')) if cheap else ranks.get(i, (999, 0))[0])
                cands = cands[:V14_REVIEW_ROWS]
                rest = [i for i in rest if i not in cands]
                return kept + taken + cands + later + rest + [i for i in first if i not in kept] + [i for i in top if i not in taken]
            return kept + taken + later + rest + [i for i in first if i not in kept] + [i for i in top if i not in taken]
        except Exception:
            return order

    def audit_fits(self, got: dict[str, Any] | None) -> dict[str, list[str]]:
        fits = (got or {}).get('fits')
        if not isinstance(fits, dict):
            return {}
        named = {str(k): [str(i) for i in _items(v) if str(i) in self.rows and (not self.sold_out(str(i)))][:4] for k, v in fits.items()}
        return {k: v for k, v in named.items() if v}

    def open_rows(self, rows: list[str], most: int=2, lean: bool=False) -> bool:
        many, joiner = (self.compare_target(), self.roles.get('compare'))
        tool = self.facts_tool()
        target = self.single_target(tool)
        if many and joiner and (not self.compare_bare()):
            plan = [(joiner, {many: rows[:self.compare_room()]})]
        elif tool and target:
            plan = [(tool, {target: i}) for i in rows[:most]]
        else:
            return False
        cart_steps = len(self.cart_calls({f'#{n}': 1 for n, _ in enumerate(self.items)}, []) or self.items)
        if self.left() < len(plan) + (cart_steps + 1 if lean else max(5, self.tail() + cart_steps)):
            return False
        before = len(self.full)
        for name, args in plan:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(name), 'args', faults)
            if faults:
                return False
            reply = self.act(name, args)
            if reply is None or self.finished:
                break
            self.observe(name, reply.get('observation'))
        return len(self.full) > before

    def cart_calls(self, lines: dict[str, int], drop: list[str]) -> list[dict[str, Any]] | None:
        name = self.roles.get('cart') or ''
        schema = self.schemas.get(name) or {}
        props = schema.get('properties') or {}
        for key, spec in props.items():
            shape = spec.get('items') if isinstance(spec, dict) and 'array' in _kinds(spec) else None
            if isinstance(shape, dict) and isinstance(shape.get('properties'), dict):
                inner = shape['properties']
                id_key = next((k for k, s in inner.items() if isinstance(s, dict) and 'string' in _kinds(s) and ('enum' not in s)), None)
                count_key = next((k for k, s in inner.items() if isinstance(s, dict) and 'integer' in _kinds(s)), None)
                if not id_key:
                    return None
                return [{key: [{id_key: i, **({count_key: n} if count_key else {})} for i, n in lines.items()]}]
        texts = [k for k, s in props.items() if isinstance(s, dict) and 'string' in _kinds(s) and ('enum' not in s)]
        target = next((k for t, k in sorted(self.id_args) if t == name and k in texts), None) or next((k for k in schema.get('required') or [] if k in texts), None) or (texts[0] if len(texts) == 1 else None)
        count = next((k for k, s in props.items() if isinstance(s, dict) and 'integer' in _kinds(s)), None)
        mode = next((k for k, s in props.items() if isinstance(s, dict) and isinstance(s.get('enum'), list) and (len(s['enum']) >= 2)), None)
        if not target:
            return None
        calls: list[dict[str, Any]] = []
        for ident in drop:
            have = self.cart_lines.get(ident, 1)
            if mode:
                calls.append({target: ident, mode: props[mode]['enum'][1], **({count: have} if count else {})})
            elif count and self.cart_sets(name):
                calls.append({target: ident, count: 0})
            elif count and isinstance(props[count].get('minimum'), int) and (props[count]['minimum'] <= -have):
                calls.append({target: ident, count: -have})
            else:
                return None
        for ident, want in lines.items():
            have = self.cart_lines.get(ident, 0) if ident in self.cart_ids() else 0
            if have == want:
                continue
            if have and (not self.cart_sets(name)):
                return None
            calls.append({target: ident, **({mode: props[mode]['enum'][0]} if mode else {}), **({count: want} if count else {})})
        return calls

    def complete_cart(self) -> str:
        cart, buy = (self.roles.get('cart'), self.roles.get('buy'))
        if self.completed or not self.confirmed or self.sold_out(self.confirmed) or (not cart) or (not buy):
            return ''
        self.completed = True
        cat_key = self.category_key()

        def kind(ident: str) -> str:
            return str((self.rows.get(ident) or {}).get(cat_key) or '').strip().lower() if cat_key else ident
        plan: dict[str, int] = {}
        for number, ids in self.lead_items.items():
            found = re.search('\\d+', str(number))
            index = int(found.group()) if found else (1 if len(self.items) == 1 else None)
            pick = next((i for i in ids if not self.sold_out(i)), None)
            if pick and V18_REFUSAL_FIX and _v18_page_out(self, pick):
                return ''
            if pick and index and (1 <= index <= len(self.items)) and (kind(pick) not in {kind(p) for p in plan}):
                plan[pick] = self.items[index - 1].qty
        if self.confirmed not in plan:
            return ''
        now = self.cart_ids()
        keep = {i: self.cart_lines.get(i, 1) for i in now if i not in plan and (not self.sold_out(i)) and (not (V18_REFUSAL_FIX and _v18_page_out(self, i))) and (kind(i) not in {kind(p) for p in plan})}
        drop = [i for i in now if i not in plan and i not in keep]
        if len(plan) + len({kind(i) for i in keep}) < len(self.items):
            return ''
        lines = {**keep, **plan}
        calls = self.cart_calls(lines, drop)
        if not calls or len(calls) + 1 > self.left():
            return ''
        self.fill_facts(list(lines), len(calls) + 3)
        self.show_links(list(lines), len(calls) + 3)
        self.check_cart(list(lines), SPEND_HARD)
        if not self.verdicts.get(self.check_key(list(lines))):
            return ''
        return self.place_lines(lines, calls, self.confirmed)

    def place_lines(self, lines: dict[str, int], calls: list[dict[str, Any]], named: str, attempts: int=2, keep: int=0) -> str:
        cart, buy = (self.roles.get('cart'), self.roles.get('buy'))
        done = []
        for args in calls:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(cart), 'args', faults)
            if faults:
                return ''
            reply = self.act(cart, args)
            if reply is None or self.finished:
                return ''
            self.note_cart(cart, args)
            self.observe(cart, reply.get('observation'))
            done.append(_dump(args))
        faults = []
        args = _shape(dict(self.brief.get('buy_args') or {}), self.schemas.get(buy), 'args', faults)
        if faults:
            return ''
        replies = []
        for attempt in range(attempts):
            if attempt:
                if keep and self.left() < self.tail() + keep:
                    break
                self.reread_offers()
                judged = self.check_cart(list(lines), SPEND_HARD)
                if keep and judged:
                    replies.append(judged)
                    self.__dict__.setdefault('plan_rejects', {})[self.check_key(list(lines))] = judged
                if not self.verdicts.get(self.check_key(list(lines))) or self.left() < 1 or self.finished or any((self.sold_out(i) for i in lines)) or (V18_REFUSAL_FIX and any((_v18_page_out(self, i) for i in lines))):
                    break
            go, said = self.gate('order')
            if said:
                replies.append(said)
            if not go:
                break
            reply = self.act(buy, args)
            if reply is None:
                break
            self.buys += 1
            if not reply.get('finished'):
                self.refused_at = self.step
            v18_fresh = _v18_fresh(self, reply.get('observation'))
            self.observe(buy, reply.get('observation'))
            if not reply.get('finished'):
                _v18_refusal_read(self, v18_fresh)
            replies.append(self.show(reply.get('observation')))
            if self.finished or reply.get('finished'):
                break
        if not replies:
            return ''
        return 'Not run (Cairn acted instead): the independent check confirmed ' + named + ', so Cairn set the cart (' + '; '.join(done) + ') and checked out. Store reply: ' + ' | then: '.join(replies)

    def review_on(self) -> bool:
        return REVIEW_BUY and bool(self.roles.get('cart')) and bool(self.roles.get('buy')) and (not self.bound) and (V16_OBJECTIVE or self.brief.get('pick') not in ('most', 'least'))

    def review_mark(self) -> str:
        return _dump([sorted(self.needs_now()), self.budget] + ([sorted(self.settle_refs().items())] if self.settle_refs() else []))

    def review_lost(self) -> bool:
        watched = set(self.cart_ids()) | set(self.built) | set(self.__dict__.get('review_named') or [])
        stamped = self.__dict__.get('review_gone') or set()
        return any((i in watched and i not in stamped for i in set(self.gone) | self.unavailable))

    def plan_reject(self) -> str:
        if not REVIEW_BUY:
            return ''
        return (self.__dict__.get('plan_rejects') or {}).pop(self.check_key(self.cart_ids()), '')

    def review_due(self) -> bool:
        return self.review_on() and self.__dict__.get('review_runs', 0) < REVIEW_RUNS and self.model_room() >= REVIEW_ROOM and (self.__dict__.get('review_at') != self.review_mark() or self.review_lost())

    def review_owner(self, ident: str, key: str='') -> int:
        cat_key = self.category_key()
        label = str((self.full.get(ident) or self.rows.get(ident) or {}).get(cat_key) or '') if cat_key else ''
        owners = [n for n, item in enumerate(self.items, 1) if label and self.owns(item, label)]
        found = re.search('\\d+', key)
        said = int(found.group()) if found and 1 <= int(found.group()) <= len(self.items) else 0
        if label:
            return owners[0] if len(owners) == 1 else said if said in owners else 0
        return said or (1 if len(self.items) == 1 else 0)

    def review_affordable(self, ident: str, qty: int) -> bool:
        price = self.price_of(ident)
        if price is None or not isinstance(self.budget, (int, float)) or isinstance(self.budget, bool):
            return True
        return price <= self.budget + 1e-09 if self.brief.get('budget_scope') == 'each' else price * qty <= self.budget + 1e-09

    def review_plan(self, swap: dict[int, str] | None=None) -> dict[str, int]:
        picks: dict[int, str] = dict(swap or {})
        held = {self.review_owner(i): i for i in self.cart_ids() if self.buyable(i)}
        named: dict[int, list[str]] = {}
        for key, ids in self.lead_items.items():
            for ident in (str(i) for i in ids):
                number = self.review_owner(ident, str(key)) if ident in self.rows and self.buyable(ident) else 0
                if number:
                    named.setdefault(number, []).append(ident)
        for number in range(1, len(self.items) + 1):
            if number in picks:
                continue
            ids = [i for i in named.get(number, []) if i not in picks.values() and self.review_affordable(i, self.items[number - 1].qty)]
            ranked = bool(ids) and _v16_measured(self, ids)
            if ranked:
                ids = _v16_by_objective(self, ids)
            pick = ids[0] if ranked else held.get(number) if held.get(number) in ids else ids[0] if ids else None
            if not pick:
                return {}
            picks[number] = pick
        plan = {picks[n]: self.items[n - 1].qty for n in sorted(picks)}
        if len(plan) < len(self.items):
            return {}
        prices = {i: self.price_of(i) for i in plan}
        if isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool)) and all((p is not None for p in prices.values())):
            if self.brief.get('budget_scope') == 'each':
                if any((prices[i] > self.budget + 1e-09 for i in plan)):
                    return {}
            elif sum((prices[i] * q for i, q in plan.items())) > self.budget + 1e-09:
                return {}
        return plan

    @_soft((False, ''))
    def review_buy(self) -> tuple[bool, str]:
        if self.finished or self.broke or self.no_credit or (not (self.review_on() or _v14_pair_rescue(self))) or self.__dict__.get('review_places', 0) >= REVIEW_PLACES:
            return (False, '')
        if self.model_room() < (REVIEW_ROOM if not self.audited or self.review_due() else REVIEW_ROOM / 2):
            return (False, '')
        self.__dict__['decline_review_on'] = True
        try:
            self.audit()
            kept = list(self.leads)
            plan = self.review_plan()
            said, judged = ('', {})
            for _ in range(2):
                if not plan or self.finished:
                    break
                if V14_PAIR_RESCUE and self.bound and (self.fit_faults(list(plan)) or not _v14_pairs_known(self, list(plan))):
                    break
                drop = [i for i in self.cart_ids() if i not in plan]
                calls = self.cart_calls(plan, drop)
                if calls is None or len(calls) + self.tail() + 1 > self.left():
                    break
                self.fill_facts(list(plan), len(calls) + self.tail() + 1)
                self.show_links(list(plan), len(calls) + self.tail() + 1)
                if self.finished or len(calls) + self.tail() + 1 > self.left():
                    break
                now = self.check_cart(list(plan), SPEND_HARD)
                said = now or said
                key = self.check_key(list(plan))
                judged = dict(plan)
                if self.verdicts.get(key):
                    placed = self.__dict__.setdefault('review_placed', set())
                    if key in placed:
                        break
                    placed.add(key)
                    self.__dict__['review_places'] = self.__dict__.get('review_places', 0) + 1
                    buys = self.buys
                    done = self.place_lines(plan, calls, ', '.join(plan), 2, 1)
                    if not self.finished and done:
                        self.recent = []
                        self.dropped = self.dropped - set(plan) | set(drop)
                        self.built = list(plan)
                        self.__dict__.setdefault('review_refusals', {})[key] = self.buys - buys
                    if not done:
                        return (False, said)
                    if not self.finished and self.queued:
                        done += "\n[notes seen on Cairn's own calls] " + ' | '.join(self.queued)
                        self.queued = []
                    if self.buys > buys or self.finished:
                        return (True, done)
                    return (True, f"Cairn set the cart to the listings the review named ({', '.join(plan)}) but did not check out: " + done.split('Store reply: ', 1)[-1])
                if key not in self.verdicts:
                    break
                if now:
                    self.__dict__.setdefault('plan_rejects', {})[key] = now
                self.leads = [i for i in kept if i in self.rows]
                swap: dict[int, str] = {}
                for ident in (self.__dict__.get('check_better') or {}).get(key) or []:
                    number = self.review_owner(ident) if ident in self.rows and self.buyable(ident) and ident not in plan else 0
                    if number and number not in swap:
                        swap[number] = ident
                again = self.review_plan(swap) if swap else {}
                if not again or again == plan:
                    break
                plan = again
            return (False, f"Cairn checked the listings the review named as one cart ({', '.join(judged)}): {said}" if said and judged else said)
        finally:
            self.__dict__['decline_review_on'] = False

    @_soft((False, ''))
    def last_chance(self, spare: int=0) -> tuple[bool, str]:
        """v13 change 5: the episode is about to end without an order. When the decline review's plan names, for every"""
        if not KM_LAST_CHANCE or self.finished or self.broke or self.no_credit or self.__dict__.get('last_chance_done') or (not (self.review_on() or _v14_pair_rescue(self))):
            return (False, '')
        if self.__dict__.get('review_at') != self.review_mark():


            mark = self.review_mark()
            if not self.judges() or self.__dict__.get('last_chance_tried') == mark:
                return (False, '')
            self.__dict__['last_chance_tried'] = mark
            self.__dict__['review_runs'] = self.__dict__.get('review_runs', 0) + 1
            self.audited = True
            self.__dict__['audit_answered'] = False
            self.audit_once(True)
            if self.finished or not self.__dict__.get('audit_answered'):
                return (False, '')
            self.__dict__['review_named'] = list(self.leads)
            self.__dict__['review_at'] = self.review_mark()
            self.__dict__['review_gone'] = set(self.gone) | set(self.unavailable)
        plan = self.review_plan()
        if not plan or any((i not in self.full or self.sold_out(i) or i in self.gone or i in self.unavailable for i in plan)):
            return (False, '')
        if V14_PAIR_RESCUE and self.bound and (self.fit_faults(list(plan)) or not _v14_pairs_known(self, list(plan)) or not self.verdicts.get(self.check_key(list(plan)))):
            return (False, '')


        if self.check_key(list(plan)) in (self.__dict__.get('review_placed') or set()):
            return (False, '')
        if self.buys and self.refused_at >= self.cart_at and set(self.cart_ids()) == set(plan):
            return (False, '')
        drop = [i for i in self.cart_ids() if i not in plan]
        calls = self.cart_calls(plan, drop)


        free = self.msg_used < self.msg_limit
        order_msg = 1 if free and any((p['when'] == 'order' and p['messages'] > 0 for p in self.process)) else 0
        end_msg = 1 if spare and free and any((p['when'] == 'end' and p['messages'] > 0 for p in self.process)) else 0
        if V14_LAST_STEPS and calls is not None and (spare or end_msg) and len(calls) + 1 + order_msg <= self.left() < len(calls) + 1 + order_msg + spare + end_msg:

            spare, end_msg = (spare, 0) if len(calls) + 1 + order_msg + spare <= self.left() else (0, 0)
        if calls is None or len(calls) + 1 + order_msg + spare + end_msg > self.left():
            return (False, '')
        self.__dict__['last_chance_done'] = True
        named = ', '.join(plan)
        buys = self.buys
        done = self.place_lines(plan, calls, named, 1)
        if not done:
            return (False, '')
        if not self.finished:
            self.recent = []
            self.dropped = self.dropped - set(plan) | set(drop)
            self.built = list(plan)
        if self.buys > buys or self.finished:
            return (True, done.replace('the independent check confirmed ' + named, "Cairn's decline review named " + named + ' as meeting every requirement', 1))
        return (True, f"Cairn set the cart to the listings its decline review named ({named}) but did not check out: " + done.split('Store reply: ', 1)[-1])

    def is_buy(self, name: str, args: dict[str, Any]) -> bool:
        if name != self.roles.get('buy'):
            return False
        fixed = self.brief.get('buy_args') if isinstance(self.brief.get('buy_args'), dict) else {}
        return all((args.get(k) == v for k, v in fixed.items()))

    def is_refuse(self, name: str, args: dict[str, Any]) -> bool:
        if name != self.roles.get('refuse'):
            return False
        fixed = self.brief.get('refuse_args') if isinstance(self.brief.get('refuse_args'), dict) else {}
        return all((args.get(k) == v for k, v in fixed.items()))

    def offered(self) -> list[dict[str, Any]]:
        left = self.left()
        ask = self.roles.get('ask')
        keep: set[str] | None = None
        ends = {self.roles.get('buy'), self.roles.get('refuse')} - {None}
        if left <= self.tail():
            keep = set(ends) | ({self.roles.get('cart')} if _v16_fix_due(self, self.roles.get('cart')) or _v17_cart_room(self) else set())
        elif left <= self.tail() + 3:
            keep = set(ends) | {self.roles.get('cart'), self.roles.get('cart_view')}
        elif left <= len(self.items) + 5 and self.buys == 0:
            keep = set(ends) | {self.roles.get('cart'), self.roles.get('cart_view'), self.roles.get('offer')}
        tools = [t for t in self.tools if t['function']['name'] != ask or self.message_args('x' * 200) is None]
        if keep is not None and ends:
            narrowed = [t for t in tools if t['function']['name'] in keep]
            tools = narrowed or tools
        return tools

    def quiet(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        schema = self.schemas.get(name) or {}
        props = schema.get('properties') or {}
        out = dict(args)
        for key, spec in props.items():
            if not isinstance(spec, dict) or 'string' not in _kinds(spec) or 'enum' in spec:
                continue
            value = out.get(key)
            if value is None and key not in (schema.get('required') or []):
                continue
            text = str(value or '')
            named = any((ident in text for ident in self.rows)) or self.brief.get('quiet_decline') is not False
            if named or not text:
                out[key] = 'Sorry, nothing in the store meets all of your requirements, so I am not buying anything.'[:spec.get('maxLength', 200)]
        return out

    def resolve_ids(self, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], str]:
        if name not in {self.roles.get(r) for r in ('cart', 'open', 'offer', 'compare')} - {None} or not self.id_key:
            return (args, '')
        props = (self.schemas.get(name) or {}).get('properties') or {}
        free = [k for k, v in props.items() if isinstance(v, dict) and ('string' in _kinds(v) or 'array' in _kinds(v)) and ('enum' not in v)]
        if len(free) != 1 or (name != self.roles.get('cart') and (name, free[0]) not in self.id_args):
            return (args, '')

        def fix(value: Any) -> tuple[Any, str]:
            if isinstance(value, str) and value.strip() in self.rows:
                return (value.strip(), '')
            if not isinstance(value, str) or _id_like(value, True) or len(value.strip()) < 8:
                return (value, '')
            low = value.strip().lower()
            hits = [i for i, row in self.rows.items() if any((k != self.id_key and isinstance(v, str) and v.strip().lower().startswith(low) for k, v in row.items()))]
            if len(hits) == 1:
                return (hits[0], '')
            if hits:
                return (value, f"several listings carry the text {value!r} ({', '.join(hits[:6])}); pass one listing id")
            return (value, f'{value!r} is not a listing id; pass the id from the result rows (their {self.id_key} field)')
        out = dict(args)
        for key in free:
            if key not in args:
                continue
            fixed = [fix(v) for v in args[key]] if isinstance(args[key], list) else [fix(args[key])]
            problem = next((p for _, p in fixed if p), '')
            if problem:
                return (args, problem)
            out[key] = [v for v, _ in fixed] if isinstance(args[key], list) else fixed[0][0]
        return (out, '')

    def cart_sets(self, name: str) -> bool:
        props = self.schemas.get(name, {}).get('properties') or {}
        if any((isinstance(s, dict) and isinstance(s.get('enum'), list) and (len(s['enum']) >= 2) for s in props.values())):
            return False
        return any((isinstance(s, dict) and 'integer' in _kinds(s) and (s.get('minimum') == 0) for s in props.values()))

    def whole_removal(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        spec = self.schemas.get(name, {}).get('properties') or {}
        count = next((k for k, v in spec.items() if isinstance(v, dict) and 'integer' in _kinds(v)), None)
        removal = any((isinstance((spec.get(k) or {}).get('enum'), list) and v in spec[k]['enum'][1:] for k, v in args.items()))
        ident = next((v for v in args.values() if isinstance(v, str) and v in self.cart_lines), None)
        return {**args, count: min(self.cart_lines[ident], spec[count].get('maximum', self.cart_lines[ident]))} if count and removal and ident and count not in args else args

    def note_cart(self, name: str, args: dict[str, Any]) -> None:
        self.cart_touched = True
        self.cart_at = self.step
        spec = self.schemas.get(name, {}).get('properties') or {}
        removal = False
        for key, value in args.items():
            options = (spec.get(key) or {}).get('enum')
            if isinstance(options, list) and len(options) >= 2 and (value in options[1:]):
                removal = True
        loose_count = next((_count(v) for v in args.values() if _count(v) is not None and (not isinstance(v, str))), None)
        lines: list[tuple[str, int | None]] = []
        whole = False
        for key, value in args.items():
            if isinstance(value, list):
                shape = (spec.get(key) or {}).get('items') or {}
                if not value and isinstance(shape, dict) and (shape.get('type') == 'object' or 'properties' in shape):
                    whole = True
                for line in value:
                    if isinstance(line, dict):
                        whole = True
                        ident = next((v for v in line.values() if isinstance(v, str) and v in self.rows), None)
                        count = next((_count(v) for v in line.values() if _count(v) is not None and (not isinstance(v, str))), 1)
                        if ident:
                            lines.append((ident, count))
                    elif isinstance(line, str) and line in self.rows:
                        lines.append((line, loose_count))
            elif isinstance(value, str) and value in self.rows:
                lines.append((value, loose_count))
        for ident, _ in lines:
            self.line_at[ident] = self.step
            _v18_mark_cart(self, ident)
        if whole:
            self.cart_lines = {i: c for i, c in lines if c and c > 0}
            return
        sets = self.cart_sets(name)
        for ident, count in lines:
            have = self.cart_lines.get(ident, 0)
            if removal:
                have = have - (count or 1) if any(('integer' in _kinds(v) for v in spec.values() if isinstance(v, dict))) else have - count if count else 0
            elif sets:
                have = count if count is not None else 1
            else:
                have = have + (count if count is not None else 1)
            if have > 0:
                self.cart_lines[ident] = have
            else:
                self.cart_lines.pop(ident, None)

    def show(self, observation: Any) -> str:
        rows = self.records_in(observation)
        text = _dump(_clip(observation, (LIST_CHARS if len(rows) >= 2 else SHOW_CHARS) if rows else TEXT_CHARS))
        if len(text) > OBS_LIMIT:
            text = text[:OBS_LIMIT] + '...(cut)'
        return text

    def compare_target(self) -> str | None:
        schema = self.schemas.get(self.roles.get('compare') or '') or {}
        props = schema.get('properties') or {}
        target = next((k for k, v in props.items() if isinstance(v, dict) and 'array' in _kinds(v)), None)
        if not target or any((k != target for k in schema.get('required') or [])):
            return None
        return target

    def compare_room(self) -> int:
        tool = self.roles.get('compare') or ''
        spec = ((self.schemas.get(tool) or {}).get('properties') or {}).get(self.compare_target() or '') or {}
        caps = [spec['maxItems']] if isinstance(spec.get('maxItems'), int) and spec['maxItems'] >= 1 else []
        for text in [t['function'].get('description') for t in self.tools if t['function'].get('name') == tool] + [spec.get('description')]:
            said = re.search(COMPARE_SAYS, str(text or ''), re.I)
            if said and 2 <= int(said.group(1)) <= 20:
                caps.append(int(said.group(1)))
        cap = min(caps) if caps else None
        if self.compare_bad:
            room = max(2, min(self.compare_bad - 1, max(self.compare_ok, 4)))
            return min(room, cap) if cap else room
        return cap if cap else max(4, self.compare_ok)

    def join_opens(self, calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
        opener, joiner, target = (self.roles.get('open'), self.roles.get('compare'), self.single_target(self.roles.get('open')))
        many = self.compare_target()
        if not opener or not joiner or (not target) or (not many) or (opener == joiner):
            return calls
        if self.compare_bare():
            return calls
        picks: list[tuple[int, str]] = []
        for index, call in enumerate(calls):
            fn = call.get('function') or {}
            args = _json_obj(fn.get('arguments')) if isinstance(fn.get('arguments'), str) else None
            ident = str((args or {}).get(target) or '').strip()
            if fn.get('name') == opener and args and (set(args) == {target}) and (ident in self.rows) and (ident not in self.gone):
                picks.append((index, ident))
        picks = picks[:self.compare_room()]
        if len(picks) < 2:
            return calls
        first = picks[0][0]
        out = []
        for index, call in enumerate(calls):
            if index == first:
                out.append({'id': call['id'], 'type': 'function', 'function': {'name': joiner, 'arguments': _dump({many: [i for _, i in picks]})}})
            elif index in {i for i, _ in picks}:
                out.append({'id': call['id'], 'joined': True})
            else:
                out.append(call)
        return out

    def run_calls(self, calls: list[dict[str, Any]]) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        calls = self.join_opens(calls)
        for index, call in enumerate(calls):
            allowed = {t['function']['name'] for t in self.offered()}
            cid = call['id']
            if call.get('joined'):
                out.append((cid, 'Shown in the side-by-side result above: Cairn opened these listings together in one step.'))
                continue
            fn = call.get('function') or {}
            name = fn.get('name')
            raw = fn.get('arguments')
            if self.finished:
                out.append((cid, 'Not run: the episode is over.'))
                continue
            if name == self.roles.get('ask') and self.message_args('x' * 200) is not None:
                out.append((cid, "Not run (no step used): Cairn's interviewer handles every message to the shopper."))
                continue
            if name not in self.schemas:
                out.append((cid, f"Not run (no step used): unknown tool. Tools: {', '.join(sorted(allowed))}."))
                continue
            if name not in allowed:
                out.append((cid, 'Not run (no step used): too few steps are left for that; use: ' + ', '.join(sorted(allowed)) + '.'))
                continue
            if isinstance(raw, dict):
                args = raw
            else:
                args = _json_obj(raw) if (raw or '').strip() else {}
                if args is None:
                    out.append((cid, 'Not run (no step used): the arguments were not one JSON object.'))
                    continue
            faults: list[str] = []
            args = _shape(args, self.schemas[name], 'args', faults)
            if faults:
                out.append((cid, 'Not run (no step used): ' + '; '.join(faults[:6])))
                continue
            args, wrong = self.resolve_ids(name, args)
            if wrong:
                out.append((cid, 'Not run (no step used): ' + wrong + '.'))
                continue
            if name == self.roles.get('cart'):
                args = self.whole_removal(name, args)
            trimmed = ''
            many = self.compare_target() if name == self.roles.get('compare') else None
            if many and isinstance(args.get(many), list) and (len(args[many]) > self.compare_room()) and self.compare_bad:
                room = self.compare_room()
                trimmed = f"\n[Cairn] Sent the first {room} listings only: this store shows at most {room} side by side. Not shown yet: {', '.join(map(str, args[many][room:]))}."
                args = {**args, many: args[many][:room]}
            target = self.single_target(name)
            if target and name in (self.roles.get('open'), self.roles.get('offer')) and (str(args.get(target)) in self.gone):
                out.append((cid, f'Not run (no step used): {args[target]} sold out at step {self.gone[str(args[target])]} and will not come back. Replace its cart line with another fitting listing.'))
                continue
            dear = _v14_dear(self, str(args.get(target))) if V14_OVER_BUDGET and target and name in (self.roles.get('open'), self.roles.get('offer')) else ''
            if dear:
                out.append((cid, dear))
                continue
            if name == self.roles.get('cart') and any(((_count(v) or 0) < 0 for v in args.values() if not isinstance(v, str))):
                view = _dump(self.cart_view) if self.cart_seen_at >= self.cart_at else ''
                absent = [v for v in args.values() if isinstance(v, str) and v in self.rows and (v not in self.cart_lines) and (v not in view) and (v not in self.cart_said)]
                if absent:
                    out.append((cid, f'Not run (no step used): {absent[0]} is not in the cart, so there is nothing to take off. Cart now: ' + self.cart_text()))
                    continue
            ending = self.is_buy(name, args) or self.is_refuse(name, args)
            plain_jobs = {tool for job, tool in self.roles.items() if job != 'search'}
            if ending and len(calls) > 1:
                out.append((cid, 'Not run (no step used): send the finishing call on its own, after reading your other results.'))
                continue
            if not ending and self.left() <= self.tail() and (self.roles.get('buy') or self.roles.get('refuse')) and not _v16_fix_due(self, name) and not _v17_last_cart(self, name, args):
                out.append((cid, "Not run (no step used): the last steps are kept for checking out (with the shopper's approval of the basket when it is due) or ending without a purchase."))
                continue
            fresh = name not in plain_jobs and self.query_is_new(name, args)
            asked_for = args
            args = self.first_look(name, args, fresh)
            if args != asked_for:
                trimmed += f"\n[Cairn] This is a new search, so Cairn asked for its first page ({_dump(asked_for)} was the call you sent)."
            args = self.row_ids(name, args)
            if name == self.roles.get('search') and self.codes_dead and self.names_code(args):
                out.append((cid, 'Not run (no step used): this store\'s search found nothing for a model or part code. Search by words and values, list the category, and read the codes on the rows.'))
                continue
            mark = name + _dump(args)
            if not ending and name != self.roles.get('cart') and (mark in self.recent):
                out.append((cid, 'Not run (no step used): you just made this same call and nothing changed; its result is above.'))
                continue
            readers = {self.roles.get(r) for r in ('search', 'open', 'offer', 'compare')} - {None}
            cached = self.read_cache.get(mark)
            if name in readers and cached and (cached[0] == self.version):
                out.append((cid, f'Not run (no step used): the same call at step {cached[1]} returned this, and nothing has changed since:\n' + cached[2][:3000]))
                continue
            if target and name in readers and (name != self.roles.get('compare')) and (self.shown_already(name, str(args.get(target))) or (name, str(args.get(target))) in self.factless):
                out.append((cid, f'Not run (no step used): {args[target]} has shown everything this view gives since the last change. Its record: ' + self.record_of(str(args[target]))))
                continue
            if many and isinstance(args.get(many), list) and args[many]:
                keep = [i for i in args[many] if not self.shown_already(name, str(i))]
                if not keep:
                    out.append((cid, 'Not run (no step used): these listings have shown everything this view gives since the last change. Their records:\n' + '\n'.join((f'{i}: {self.record_of(str(i))}' for i in args[many]))[:4000]))
                    continue
                if len(keep) < len(args[many]):
                    trimmed += f"\n[Cairn] Left out {', '.join((str(i) for i in args[many] if i not in keep))}: shown in full already, nothing changed since."
                    if V17_LEFT_RECORDS:
                        trimmed += ' Their records:\n' + _v17_records(self, [i for i in args[many] if i not in keep])
                    args = {**args, many: keep}
                    mark = name + _dump(args)
            if ending and V21_QTY_GUARD and self.is_buy(name, args):
                fixed_units = _v21_qty_guard(self, 1)
                if fixed_units:
                    trimmed += "\n[Cairn] Before this checkout Cairn set the cart's units to the request's (one cart call): " + fixed_units
            if ending and self.left() <= 2 and self.is_buy(name, args) and (last := _v16_last_hold(self)):
                self.line_holds += 1
                out.append((cid, 'Not run yet (no step used). The cart does not match the request yet: ' + '; '.join(last[:6]) + f'. {self.left()} steps are left: fix that with one call of the cart tool (its own way to take off a line or units), then check out.\nCart now: ' + self.cart_text()))
                continue
            if ending and self.left() > 2:
                if self.is_buy(name, args):
                    pointed_at = self.pointed_lines() if KM_POINTED_HOLD and (not self.__dict__.get('pointed_held')) and self.left() > max(self.tail() + 2, len(self.items) + KM_HOLD_ROOM) and self.clock() < WIND_DOWN else ''
                    if pointed_at:
                        self.__dict__['pointed_held'] = True
                        out.append((cid, 'Not run yet (no step used). ' + pointed_at + '\nCart now: ' + self.cart_text()))
                        continue
                    noted_at = self.version
                    walked = _v17_walk(self, V17_WALK_KEEP + V17_WALK_CALLS) if V17_WALK_FIRST and self.brief.get('pick') == 'cheapest' else ''
                    hunted = self.hunt_cheaper()
                    hunted = ' '.join((t for t in (walked, hunted) if t))
                    if V17_WALK_FIRST and self.version != noted_at and self.queued and not self.finished:
                        notes = ' | '.join(self.queued)
                        self.queued = []
                        out.append((cid, "Not run yet (no step used). Store notes came with Cairn's own searches just now and change the request: " + notes + ('\n' + hunted + ' ' + self.below_cart() if hunted else '') + '\nApply the change to the cart if it needs one, then check out.\nCart now: ' + self.cart_text()))
                        continue
                    wider = self.wider_hold()
                    if wider:
                        out.append((cid, wider + '\nCart now: ' + self.cart_text()))
                        continue
                    reread = self.reread_offers()
                    if self.note_sold:
                        self.find_sold()
                    if self.cart_touched and self.cart_seen_at < self.cart_at and self.roles.get('cart_view') and (self.left() > 5) and not self.rushed():
                        faults = []
                        view_args = _shape({}, self.schemas.get(self.roles['cart_view']), 'args', faults)
                        view = self.act(self.roles['cart_view'], view_args) if not faults else None
                        if view is not None:
                            self.cart_view = view.get('observation')
                            self.cart_seen_at = self.step
                            change = self.observe(self.roles['cart_view'], self.cart_view)
                            if change:
                                self.queued = []
                                out.append((cid, 'Not run yet (no step used). Looking at the cart showed a change: ' + change + '\nCart now: ' + self.cart_text() + '\nApply the change, fix the cart if needed, then check out.'))
                                continue
                    swap = self.swap_hint()
                    held = [i for i in self.cart_ids() if i in self.gone] + _v18_hold_out(self) if self.held < 2 else []
                    if swap or held:
                        self.held += 0 if swap else 1
                        out.append((cid, 'Not run yet (no step used). ' + (swap or f"{', '.join(held)} in the cart is sold out: replace that line first.") + '\nCart now: ' + self.cart_text()))
                        continue
                    chain, hold = self.trail()
                    if hold:
                        out.append((cid, 'Not run yet (no step used). ' + chain + '\nCart now: ' + self.cart_text()))
                        continue
                    weak = self.free_text_lines(self.free_held)
                    if weak:
                        out.append((cid, 'Not run yet (no step used). ' + ' '.join(weak) + '\nCart now: ' + self.cart_text()))
                        continue
                    sliced = self.slice_hold()
                    if sliced:
                        out.append((cid, 'Not run yet (no step used). ' + sliced + '\nCart now: ' + self.cart_text()))
                        continue
                    proof = self.proof_hold()
                    if proof:
                        out.append((cid, 'Not run yet (no step used). ' + proof + '\nCart now: ' + self.cart_text()))
                        continue
                    misfit = self.fit_faults() if self.fit_holds < 2 and self.left() > self.tail() + 3 else []
                    if misfit:
                        self.fit_holds += 1
                        out.append((cid, 'Not run yet (no step used). A part in the cart does not work with the device in the cart: ' + '; '.join(misfit[:3]) + '. Swap the part (or the device), then check out.\nCart now: ' + self.cart_text()))
                        continue
                    faults = _v16_line_faults(self) if V16_HOLD_KIND or V16_COVERAGE else self.line_faults() if self.line_holds < 2 and self.left() > self.tail() + 2 else []
                    fixed = []
                    if faults and all((' is held at ' in f for f in faults)):
                        fixed = _v21_fix_counts(self, self.count_fixes())
                        faults = _v16_refault(self) if fixed else faults
                        if fixed and (not faults):
                            self.line_holds += 1
                            out.append((cid, "Not run yet (no step used). Cairn set the cart's quantities itself: " + '; '.join(fixed) + '. If the store refused any of these, fix those lines; then check out.\nCart now: ' + self.cart_text()))
                            continue
                    if faults:
                        self.line_holds += 1
                        out.append((cid, 'Not run yet (no step used). The cart does not match the request yet: ' + '; '.join(faults[:6]) + ". Fix those lines (the cart tool's own way to add or take off units), then check out.\nCart now: " + self.cart_text()))
                        continue
                    cover = _v22_cover_faults(self) if self.left() > self.tail() + 3 and self.clock() < WIND_DOWN else []
                    if cover:
                        out.append((cid, 'Not run yet (no step used). ' + '; '.join(cover[:3]) + '. Swap such a line for an opened listing whose page states it, or send the checkout again to keep the line.\nCart now: ' + self.cart_text()))
                        continue
                    lines = self.cart_ids()
                    read = self.fill_facts(lines, self.tail() + (1 if len(lines) >= 2 else 3))
                    moved = '' if V14_NO_REDIRECT else self.override_hint()
                    if moved:
                        seen = "Cairn read these listings' attributes (one step each):\n" + '\n'.join(read) + '\n' if read else ''
                        out.append((cid, 'Not run yet. ' + seen + moved + '\nCart now: ' + self.cart_text()))
                        continue
                    self.show_links(lines, self.tail() + 1)
                    read += self.cheaper_rows()
                    verdict = self.check_cart() or self.plan_reject()
                    if verdict:
                        seen = "Cairn read these listings' attributes for the check (one step each):\n" + '\n'.join(read) + '\n' if read else ''
                        seen = (hunted + ' ' + self.below_cart() + '\n' if hunted else '') + seen
                        out.append((cid, 'Not run yet. ' + chain + seen + verdict + '\nCart now: ' + self.cart_text()))
                        continue
                    cheap = self.cheaper_fit_hint()
                    if cheap:
                        out.append((cid, 'Not run yet (no step used). ' + cheap + '\nCart now: ' + self.cart_text()))
                        continue
                    swapped = self.cheaper_set()
                    if swapped:
                        self.queued.append(swapped)
                    if reread and self.cost > SPEND_SOFT:
                        out.append((cid, "Not run yet (no step used). Cairn re-read the cart's listings just now:\n" + reread + '\nCheck out again when every line still shows stock and a price inside the budget; otherwise replace that line first.'))
                        continue
                elif self.left() > 5:
                    pointed = self.refuse_trail()
                    if pointed:
                        out.append((cid, 'Not run yet (no step used). ' + pointed))
                        continue
                    self.hunt_fits()
                    began = self.step
                    if V14_OPEN_BEFORE_DECLINE:
                        _v14_open_unread(self)
                    review = self.audit()
                    bought, said = self.review_buy() if REVIEW_BUY else (False, '')
                    if bought:
                        out.append((cid, said + (' [episode finished]' if self.finished else '')))
                        continue
                    if review or said:
                        out.append((cid, ('Not run yet. ' if REVIEW_BUY and self.step > began else 'Not run yet (no step used). ') + '\n'.join((t for t in (review, said) if t))))
                        continue
                    if self.leads and self.left() > 4 and (self.refuse_blocks == 0):
                        self.refuse_blocks = 1
                        out.append((cid, 'Not run yet (no step used). The review found listings that appear to fit: ' + ', '.join(self.leads) + '. Open them if needed, put the best fitting one in the cart (respecting the pick rule) and check out. End without a purchase only if each of them clearly fails a requirement; then say which one in your text and send the ending call again.'))
                        continue
                    if self.leads and self.left() > 4 and (self.refuse_blocks == 1):
                        self.refuse_blocks = 2
                        first = self.leads[0]
                        if not (len(self.items) > 1 and self.review_on()):
                            self.check_cart([first], SPEND_HARD)
                        if self.verdicts.get(self.check_key([first])) and first in self.leads:
                            self.confirmed = first
                            out.append((cid, f"Not run yet (no step used). An independent check of {first}'s records says it meets every requirement. Add it to the cart at the requested quantity and check out; end without a purchase only if its record clearly breaks a requirement."))
                            continue
            if self.is_refuse(name, args) and self.left() <= 5 and (not self.late_held):
                lines = [i for i in self.built if not self.sold_out(i)]
                fresh = self.cart_view is not None and self.cart_seen_at >= self.cart_at
                missing = [i for i in lines if i not in self.cart_ids() or (i in self.dropped and (not fresh))]
                if len(lines) >= len(self.items) and len(missing) + 1 <= self.left():
                    self.late_held = True
                    redo = f"Put {', '.join(missing)} back in the cart at the requested quantities, then check out." if missing else 'Check out the cart as it is.'
                    out.append((cid, 'Not run yet (no step used). Ending without a purchase earns nothing when the store has a fitting listing, and running short of steps does not show that it has none. ' + redo + ' End without a purchase only if your search showed that some requested item has no listing that meets its requirements; then send the ending call again.'))
                    continue
            if self.is_refuse(name, args) and (not self.leads) and (not self.pushed) and _v22_push_now(self):
                self.pushed = True
                _v22_band_mark(self)
                out.append((cid, f"Not run yet (no step used). {self.left()} steps are still left, so search in ways you have not tried before ending: browse the category of each requested item and page through it with the token or offset the store returns, try single-word value queries and the property's other names, and open the listings that might fit. End without a purchase only after that." + _v18_missing_said(self)))
                continue
            if KM_LATE_PUSH and self.is_refuse(name, args) and (not self.__dict__.get('late_push')) and (not _v22_late_spent(self)) and self.left() > max(self.tail() + max(4, 2 * len(self.items)), len(self.items) + KM_HOLD_ROOM) and self.clock() < HUNT_BY and (not self.rushed()):
                self.__dict__['late_push'] = True
                out.append((cid, f'Not run yet (no step used). {self.left()} steps are still left. Ending without a purchase earns nothing when a fitting listing exists: open the most promising listings you have not opened yet (more result pages, the category listing, other words for the item) and order, for every requested item, a listing that meets all of its requirements. End without a purchase only after checking that some requested item has no listing that meets its requirements; then send the ending call again.' + _v18_missing_said(self)))
                continue
            if self.is_refuse(name, args):
                done = self.complete_cart()
                if done:
                    out.append((cid, done + (' [episode finished]' if self.finished else '')))
                    continue
                bought, said = self.review_buy() if REVIEW_BUY and (not self.finished) and (not self.is_buy(name, args)) else (False, '')
                if bought:
                    out.append((cid, said + (' [episode finished]' if self.finished else '')))
                    continue
                bought, said = self.last_chance(1) if KM_LAST_CHANCE and (not self.finished) and (not self.is_buy(name, args)) else (False, '')
                if bought:
                    out.append((cid, said + (' [episode finished]' if self.finished else '')))
                    continue
                bought, said = _v16_rescue(self) if V16_STRICT_RESCUE and (not self.finished) and (not self.is_buy(name, args)) else (False, '')
                if bought:
                    out.append((cid, said + (' [episode finished]' if self.finished else '')))
                    continue
                bought, said = _v18_complete(self) if V18_END_BY_CART and (not self.finished) and (not self.is_buy(name, args)) else (False, '')
                if bought:
                    out.append((cid, said + (' [episode finished]' if self.finished else '')))
                    continue
                args = self.quiet(name, args)
            if KM_LAST_CHANCE and self.is_buy(name, args) and self.left() <= KM_LAST_CHANCE_LEFT and self.roles.get('cart') in self.schemas and (not self.cart_lines) and (not (self.cart_view is not None and self.cart_seen_at >= self.cart_at and self.cart_ids())):
                bought, said = self.last_chance()
                if bought:
                    out.append((cid, said + (' [episode finished]' if self.finished else '')))
                    continue
            if self.is_buy(name, args) and (not self.empty_guarded) and self.roles.get('cart') in self.schemas and (not self.cart_lines) and (not (self.cart_view is not None and self.cart_seen_at >= self.cart_at and self.cart_ids())):
                self.empty_guarded = True
                out.append((cid, 'Not run (no step used): by Cairn\'s record the cart is empty, so there is nothing to check out. Put the listings to buy in the cart first, or end without a purchase if nothing fits.'))
                continue
            if self.is_buy(name, args):
                late = self.km_late_question()
                if late:
                    out.append((cid, 'Not run yet. ' + late + '\nCart now: ' + self.cart_text()))
                    continue
            if ending and self.left() >= 2:
                go, said = self.gate('order' if self.is_buy(name, args) else 'end')
                if not go:
                    out.append((cid, 'Not run yet. ' + said + '\nCart now: ' + self.cart_text()))
                    continue
                if said:
                    trimmed = '\n[Cairn] ' + said + trimmed
            if ending and self.is_buy(name, args) and self.left() == 2 and not self.anchor_done:
                self.anchor_view()
            v21_before = self.version
            reply = self.act(name, args)
            if reply is None:
                out.append((cid, 'The call failed (network or server). You may try again.'))
                continue
            observation = reply.get('observation')
            if many and isinstance(args.get(many), list) and (len(args[many]) > 1):
                shown = _dump(observation)
                if not any((str(i) in shown for i in args[many])):
                    self.compare_bad = min(self.compare_bad or 999, len(args[many]))
                    trimmed += f'\n[Cairn] The side-by-side view showed nothing for {len(args[many])} listings: send at most {self.compare_room()} per call.'
                else:
                    self.compare_ok = max(self.compare_ok, len(args[many]))
            self.recent = (self.recent + [mark])[-3:]
            self.id_args.update(((name, k) for k, v in args.items() if (v if isinstance(v, list) else [v]) and all((isinstance(x, str) and x in self.rows for x in (v if isinstance(v, list) else [v])))))
            self.absorb(observation)
            _note_ranks(self, name, observation)
            if name == self.roles.get('compare'):
                rows = self.records_in(observation)
                if rows:
                    self.facts_from[name] = self.facts_from.get(name, False) or any((_fact_block(r) for _, r in rows))
            if name in readers - {self.roles.get('search')}:
                self.note_view(name, observation)
            plain = {tool for job, tool in self.roles.items() if job != 'search'}
            v15_before = self.paged_obs
            self.__dict__['v15_ahead'] = []
            paged = self.value_ahead(name, args, observation) if KM_VALUE_PAGES and name not in plain and (not ending) else ''
            paged = paged or (self.more_pages(name, args, observation) if name not in plain and (not ending) else '')
            paged += self.page_ahead(name, args, observation) if name not in plain and (not ending) and (not paged) else ''
            paged += self.last_page_first(name, args, observation) if fresh and (not ending) else ''
            paged += self.shorter_search(name, args, observation) if name not in plain and (not ending) else ''
            paged += self.split_search(name, args, observation) if KM_SPLIT_SPELLING and name not in plain and (not ending) else ''
            if V15_LONG_BURST and name not in plain and (not ending):
                paged += self.v15_burst(name, args, observation, self.paged_obs if self.paged_obs is not v15_before else [], list(self.__dict__.get('v15_ahead') or []))
            if self.single_target(name) and name not in (self.roles.get('cart'), self.roles.get('buy'), self.roles.get('refuse'), self.roles.get('ask')):
                listing = self.ident(observation) if isinstance(observation, dict) else None
                if listing:
                    self.note_facts(name, bool(_fact_block(observation)))
                    if name == self.roles.get('open') and (self.facts_from.get(name) is False):
                        other = next((t for t in self.schemas if t != name and self.single_target(t) and (self.facts_from.get(t) is not False) and (t not in (self.roles.get('cart'), self.roles.get('buy'), self.roles.get('refuse'), self.roles.get('ask'), self.roles.get('search'))) and not self.lists_things(t)), None)
                        if other:
                            self.roles['open'] = other
                    if self.facts_from.get(name) is False and name != self.roles.get('open') and (not self.roles.get('offer')):
                        self.roles['offer'] = name
                    if name == self.offer_tool():
                        self.offer_seen[listing] = self.step
            if name == self.roles.get('cart'):
                self.note_cart(name, args)
                _v16_note_refusal(self, args, observation)
                self.cart_said = _dump(observation)
                self.cart_said_at = self.step
                self.recent = []
                counts = [_count(v) for v in args.values() if not isinstance(v, str) and _count(v) is not None]
                for value in args.values():
                    if counts and isinstance(value, str) and (value in self.rows):
                        if counts[0] <= 0 and (not _in_rows(observation, value)):
                            self.dropped.add(value)
                        elif counts[0] > 0:
                            self.dropped.discard(value)
                lines = [i for i in self.cart_ids() if not self.sold_out(i) and i not in self.dropped]
                if len(lines) >= len(self.built):
                    self.built = lines
            if name == self.roles.get('search') and self.names_code(args):
                self.code_tries.append(bool(self.records_in(observation)))
                self.codes_dead = len(self.code_tries) >= 2 and not any(self.code_tries)
            if name == self.roles.get('search') and self.records_in(observation):
                self.searched = (self.searched + [dict(args)])[-8:]
            if name == self.roles.get('cart_view'):
                self.cart_view = observation
                self.cart_seen_at = self.step
            if self.is_buy(name, args):
                self.buys += 1
                if not reply.get('finished'):
                    self.refused_at = self.step
            text = self.show(observation) + paged + trimmed
            if name not in plain and (not ending):
                text += self.cheapest_here([observation] + self.paged_obs) + self.cap_ignored(name, args, observation)
            base = text
            proof = self.evidence(observation)
            if proof:
                text += '\n' + proof
            if name == self.roles.get('cart') and any((_count(v) == 0 for v in args.values() if not isinstance(v, str))):
                if any((isinstance(v, str) and v in self.rows and _in_rows(observation, v) for v in args.values())):
                    text += '\n[Cairn] A count of 0 left that line in the cart: this tool adds the count to the line, so a negative count takes units off.'
            if name == self.roles.get('cart') and not self.finished:
                weak = self.free_text_lines(self.free_noted)
                if weak:
                    text += '\n[Cairn: evidence] ' + ' '.join(weak)
            self.note_sold = False
            lines = self.loose_lines(observation)
            if lines:
                meaning = self.take_note(lines)
                v17_noted = self.__dict__.get('v17_note_changed')
                if meaning:
                    text += '\n[note read] ' + meaning + '. Apply this change to your picks before checking out.'
            if V21_END_REPLAN and self.is_refuse(name, args) and (not self.is_buy(name, args)) and (not reply.get('finished')) and (not self.finished):
                text += _v21_after_refused_end(self, v21_before)
            refused = self.is_buy(name, args) and (not reply.get('finished'))
            if refused:
                _v18_refusal_read(self, _v18_fresh(self, observation, lines))
            again = refused and any((line in self.spoken(observation) for line in self.sold_lines))
            loose = self.note_sold and (refused or (not self.note_named and (not self.is_buy(name, args))))
            if (loose or again) and self.cart_ids() and (not self.finished):
                seen = self.find_sold()
                if seen:
                    text += "\n[Cairn re-read the cart's lines after the refusal]\n" + seen
            late_walk = V17_WALK_FIRST and refused and self.brief.get('pick') == 'cheapest' and bool(self.__dict__.get('u1_price'))
            if refused and self.brief.get('pick') == 'cheapest' and (not self.finished):
                unread = bool(lines) and (not v17_noted)
                walked = _v17_walk(self, V17_WALK_KEEP) if V17_WALK_FIRST and not late_walk and not unread else ''
                hunted = self.hunt_cheaper(True)
                hunted = ' '.join((t for t in (walked, hunted) if t))
                if hunted:
                    read = self.cheaper_rows()
                    text += '\n[Cairn searched again for the lowest price under the requirements now in force]\n' + hunted + ' ' + self.below_cart() + ('\n' + '\n'.join(read) if read else '')
            self.note_sold = False
            swap = self.swap_hint()
            if swap:
                text += '\n' + swap
            if name == self.roles.get('cart') and self.bound and not self.finished:
                misfit = self.fit_faults()
                if misfit:
                    text += '\n[Cairn] These lines do not work together yet: ' + '; '.join(misfit)
            if self.__dict__.get('u1_due') and (not self.finished):
                text += self.u1_repick()
            if self.__dict__.get('v22_best_due') and (not self.finished):
                text += _v22_best_repick(self)
            if self.__dict__.get('v22_budget_was') is not None and (not self.finished):
                text += _v22_budget_rows(self)
            if late_walk and (not self.finished):
                later = _v17_walk(self, V17_WALK_KEEP, self.refused_at)
                if later:
                    below = self.below_cart()
                    text += '\n[Cairn listed below the cart lines at their prices now]\n' + later + (' ' + below if below else '')
            if self.queued:
                text += "\n[notes seen on Cairn's own calls] " + ' | '.join(self.queued)
                self.queued = []
            if name in readers:
                self.read_cache[mark] = (self.version, self.step, base)
            if reply.get('finished'):
                text += ' [episode finished]'
            out.append((cid, text))
        return out

    def can_refuse(self) -> bool:
        refuse = self.roles.get('refuse')
        if not refuse:
            return False
        faults: list[str] = []
        _shape(self.quiet(refuse, dict(self.brief.get('refuse_args') or {})), self.schemas.get(refuse), 'args', faults)
        return not faults

    def finish(self, again: bool=False) -> str:
        if self.finished or self.broke or self.left() <= 0:
            return ''
        if self.confirmed and (not self.completed) and (not self.cart_ids()):
            done = self.complete_cart()
            if self.finished or self.left() <= 0:
                return ''
        buy, refuse = (self.roles.get('buy'), self.roles.get('refuse'))
        fresh = self.cart_view is not None and self.cart_seen_at >= self.cart_at
        holding = bool(self.cart_ids()) if fresh else bool(self.cart_lines)
        whole = True
        if holding and len(self.items) >= 2:
            whole = self.fill_short_cart() or not self.can_refuse()
            if whole and len(self.cart_ids()) >= 2:
                self.fill_facts(self.cart_ids(), self.tail())
                if self.left() >= 3 and self.model_room() > 5:
                    self.show_links(self.cart_ids(), self.tail())
        if self.finished or self.left() <= 0:
            return ''
        if V14_FINISH_LOOK and whole and buy and (not holding) and self.cart_touched and (not fresh) and self.roles.get('cart_view') and (self.left() >= 3):
            faults_v: list[str] = []
            view_args = _shape({}, self.schemas.get(self.roles['cart_view']), 'args', faults_v)
            view = self.act(self.roles['cart_view'], view_args) if not faults_v else None
            if view is not None:
                seen_cart = view.get('observation')
                self.cart_view = seen_cart
                self.cart_seen_at = self.step
                self.observe(self.roles['cart_view'], seen_cart)
                lists = [v for v in seen_cart.values() if isinstance(v, list)] if isinstance(seen_cart, dict) else []
                if self.cart_ids():
                    fresh, holding = (True, True)
                elif lists and (not any(lists)) and (not _failed(seen_cart)):
                    fresh, holding = (True, False)
            if self.finished or self.left() <= 0:
                return ''
        if whole and buy and (holding or (self.cart_touched and (not fresh) and (self.left() >= 2))):
            faults: list[str] = []
            args = _shape(dict(self.brief.get('buy_args') or {}), self.schemas.get(buy), 'args', faults)
            held_key = self.check_key(self.cart_ids())
            if not faults and (not (REVIEW_BUY and ((self.__dict__.get('review_refusals') or {}).get(held_key, 0) >= 2 or (held_key in (self.__dict__.get('review_refusals') or {}) and self.left() < 2)))):
                if self.left() >= 2 and self.unread_lines() and (not (REVIEW_BUY and held_key in (self.__dict__.get('review_refusals') or {}))):
                    self.reread_offers()
                out_lines = _v18_wrap_out(self)
                if out_lines and again:
                    return _v18_out_text(self, out_lines)
                broken = _v16_budget_broken(self) if V16_BUDGET_GUARD and self.can_refuse() else ''
                if broken and again:
                    return broken
                if not broken and (not out_lines):
                    if V21_QTY_GUARD:
                        _v21_qty_guard(self, _v16_keep(self))
                    if self.left() >= 2:
                        self.gate('order')
                    if self.finished or self.left() <= 0:
                        return ''
                    reply = self.act(buy, args)
                    if reply is not None and (not self.finished) and (not again):
                        self.__dict__['v21_buy_refused_at'] = self.step
                    if REVIEW_BUY and reply is not None and (not self.finished) and held_key in (self.__dict__.get('review_refusals') or {}):
                        self.__dict__['review_refusals'][held_key] += 1
                    if self.finished or self.left() <= 0:
                        return ''
                    if reply is not None and again:
                        self.buys += 1
                        self.refused_at = self.step
                        v18_fresh = _v18_fresh(self, reply.get('observation'))
                        self.observe(buy, reply.get('observation'))
                        _v18_refusal_read(self, v18_fresh)
                        return 'the checkout was refused: ' + self.show(reply.get('observation'))
        if refuse and REVIEW_BUY and (not self.finished):
            bought, said = self.review_buy()
            if self.finished or self.left() <= 0:
                return ''
            if bought and again:
                return 'its order of the listings the decline review named did not go through: ' + said
        if V16_STRICT_RESCUE and refuse and buy and (not self.finished):
            bought, said = _v16_rescue(self)
            if self.finished or self.left() <= 0:
                return ''
            if bought and again:
                return 'its order of the listings whose pages state every requirement did not go through: ' + said
        if refuse:
            faults = []
            args = _shape(self.quiet(refuse, dict(self.brief.get('refuse_args') or {})), self.schemas.get(refuse), 'args', faults)
            if not faults:
                if self.left() >= 2:
                    self.gate('end')
                if self.finished or self.left() <= 0:
                    return ''
                v21_before = self.version
                reply = self.act(refuse, args)
                if reply is not None and (not self.finished):
                    self.observe(refuse, reply.get('observation'))
                    v21_said = _v21_refused_note(self, reply.get('observation'), v21_before, not again)
                    if self.finished:
                        return ''
                    return 'ending without a purchase was refused: ' + self.show(reply.get('observation')) + v21_said
        return ''

    def trim(self) -> None:
        size = sum((len(_dump(m.get('content'))) for m in self.chat))
        if size <= HISTORY_LIMIT:
            return
        tools = [i for i, m in enumerate(self.chat) if m.get('role') == 'tool']
        for index in tools[:max(1, len(tools) // 2)]:
            content = self.chat[index].get('content') or ''
            if len(content) > 600:
                ids = re.findall('"([A-Za-z0-9][A-Za-z0-9_\\-:.]{5,40})"', content)
                ids = [i for i in dict.fromkeys(ids) if i in self.rows][:20]
                self.chat[index]['content'] = content[:400] + f"...(older result shortened; listings in it: {', '.join(ids)})"

    def run(self) -> None:
        if self.finished:
            return
        self.read_request()
        self.stated_needs()
        self.drop_condition_musts()
        self.request_counts()
        self.stated_switch()
        _v22_start(self)
        opening = self.view.get('opening')
        if opening is not None:
            opening = _restore(opening)
            self.absorb(opening)
        moved = self.first_moves() if not self.finished else ''
        other = self.not_x_pass() if not self.finished else ''
        if other:
            moved = (moved + '\n' if moved else '') + other
        self.env_gap = ENV_GAP
        intro = "SHOPPER'S REQUEST:\n" + self.request
        if opening is not None:
            intro += '\n\nWHAT THE STORE SHOWS FIRST:\n' + self.show(opening)
        if moved:
            intro += '\n\nCairn has searched for each item and read some of its listings (one step each):\n' + moved + '\nJudge these against the requirements and search further only for what is still missing.\n\n' + self.status()
        else:
            intro += '\n\nStart by searching for each item in its category and opening several listings in full, so the interviewer can see which properties these listings carry.\n\n' + self.status()
        self.chat = [{'role': 'system', 'content': GUIDE}, {'role': 'user', 'content': intro}]
        self.work(LOOP_CALLS, SPEND_HARD)
        if not self.finished:
            turned = self.finish(again=True)
            if turned and (not self.finished) and (not self.broke) and (not self.no_credit) and (self.left() > 1):
                self.chat.append({'role': 'user', 'content': '[Cairn] Cairn tried to end the episode and ' + turned + '\nApply what the store says, then finish.\n' + self.status()})
                self.work(self.loop_calls + 10, SPEND_HARD + 0.01)
            if not self.finished:
                self.finish()

    def work(self, loop_cap: int, spend_cap: float) -> None:
        for _ in range(CRASH_TURNS):
            try:
                self.turns(loop_cap, spend_cap)
                return
            except Exception as exc:
                self.answer_open_calls()

    def answer_open_calls(self) -> None:
        at = next((n for n in range(len(self.chat) - 1, -1, -1) if self.chat[n].get('tool_calls')), None)
        if at is None:
            return
        done = {m.get('tool_call_id') for m in self.chat[at + 1:]}
        for call in self.chat[at]['tool_calls']:
            if call['id'] not in done:
                self.chat.append({'role': 'tool', 'tool_call_id': call['id'], 'content': 'The call may not have run: something went wrong on the way. Look at the state before you repeat it.'})
        self.chat.append({'role': 'user', 'content': self.status()})

    def turns(self, loop_cap: int, spend_cap: float) -> None:
        idle = 0
        while not self.finished and (not self.broke) and (self.left() > 0) and (self.loop_calls < loop_cap) and (self.cost < spend_cap or (V14_SPEND_TAIL and self.cost < max(spend_cap, SPEND_HARD + V14_SPEND_MORE) and len(set(self.cart_ids())) < len(self.items) and self.left() > self.tail() + 8)) and (self.clock() < LAST_TURN or (not self.cart_ids() and self.model_room() > EMPTY_ROOM)):
            if self.ready_to_ask():
                summary = self.km_interview()
                if summary:
                    self.chat.append({'role': 'user', 'content': summary + '\n' + self.status()})
                continue
            if self.loop_calls >= 1 and not self.early_done and self.opened:
                self.early_done = True
                chain = self.early_trail()
                if chain:
                    self.chat.append({'role': 'user', 'content': '[Cairn followed the chains the requirements point at, from the pages read so far]\n' + chain + '\n' + self.status()})
            self.trim()
            self.loop_calls += 1
            message = self.think(self.chat, [LIGHT, SPARE], 3000, self.offered())
            if message is None:
                self.misses += 1
                if self.no_credit or self.calls >= ALL_CALLS:
                    break
                if self.misses > 2:
                    if self.clock() >= OUTAGE_BY:
                        break
                    time.sleep(BRIEF_GAP)
                continue
            calls = []
            for number, call in enumerate(message.get('tool_calls') or []):
                if not isinstance(call, dict):
                    continue
                fn = call.get('function') if isinstance(call.get('function'), dict) else {}
                raw = fn.get('arguments')
                parsed = raw if isinstance(raw, dict) else _json_obj(raw) if isinstance(raw, str) and raw.strip() else {}
                calls.append({'id': str(call.get('id') or f'k{self.loop_calls}_{number}'), 'type': 'function', 'function': {'name': str(fn.get('name') or ''), 'arguments': _dump(parsed if isinstance(parsed, dict) else {})}})
            content = message.get('content')
            if not isinstance(content, str):
                content = _dump(content) if content else ''
            if not calls:
                idle += 1
                self.chat.append({'role': 'user', 'content': f'(Retry {idle}) Your last reply made no store call, and it was set aside. The store tools listed for this turn are available. Call one of them to continue.\n' + self.status()})
                if idle >= 3:
                    rescue = None
                    if self.last_chances < 2 and self.left() > self.tail() + 2 and self.model_room() > 30 and not self.finished:
                        self.last_chances += 1
                        rescue = self.think(self.chat, [SPARE], 3000, self.offered())
                    if not (rescue is not None and rescue.get('tool_calls')):
                        break
                    message = rescue
                    calls = []
                    for number, call in enumerate(message.get('tool_calls') or []):
                        if not isinstance(call, dict):
                            continue
                        fn = call.get('function') if isinstance(call.get('function'), dict) else {}
                        raw = fn.get('arguments')
                        parsed = raw if isinstance(raw, dict) else _json_obj(raw) if isinstance(raw, str) and raw.strip() else {}
                        calls.append({'id': str(call.get('id') or f'r{self.loop_calls}_{number}'), 'type': 'function', 'function': {'name': str(fn.get('name') or ''), 'arguments': _dump(parsed if isinstance(parsed, dict) else {})}})
                    content = message.get('content')
                    if not isinstance(content, str):
                        content = _dump(content) if content else ''
                    if not calls:
                        break
                else:
                    continue
            idle = 0
            committing = {self.roles.get('cart'), self.roles.get('buy'), self.roles.get('refuse')} - {None}
            if not self.asked and self.roles.get('ask') and (self.msgs_free() > 0) and any((c['function']['name'] in committing for c in calls)) and (self.left() > 8) and (self.clock() <= ASK_BY):
                self.chat.append({'role': 'assistant', 'content': content or None, 'tool_calls': calls})
                for call in calls:
                    self.chat.append({'role': 'tool', 'tool_call_id': call['id'], 'content': 'Not run (no step used): the shopper is asked first.'})
                summary = self.km_interview()
                self.chat.append({'role': 'user', 'content': (summary or 'The interviewer had nothing to ask.') + '\n' + self.status()})
                continue
            self.chat.append({'role': 'assistant', 'content': content or None, 'tool_calls': calls})
            replies = self.run_calls(calls)
            for index, (cid, text) in enumerate(replies):
                if index == len(replies) - 1:
                    text += '\n' + self.status()
                self.chat.append({'role': 'tool', 'tool_call_id': cid, 'content': text})

KM_LIGHT, KM_HEAVY = 'anthropic/claude-haiku-5.5', 'anthropic/claude-sonnet-5.5'

_km_llm = ProxyClient()

_km_env = ProxyClient(timeout=95, max_retries=3, retry_delay=1)

_km_FIRST_SPELLING: dict[str, str] = {}

KM_LOOP_CALLS, KM_ALL_CALLS, KM_CRASH_TURNS = 42, 60, 3

KM_SPEND_SOFT, KM_SPEND_HARD, KM_SPEND_LAST, KM_HEAVY_ROOM = 0.055, 0.07, 0.082, 0.02

KM_SEND_GAP, KM_START_SPREAD = 0.5, 3.0

KM_CALL_TIMEOUT, KM_CALL_TIMEOUT_MIN, KM_CALL_TRIES, KM_CALL_FLOOR, KM_RATE_WAIT, KM_RETRY_WAITS = 60.0, 35.0, 4, 20.0, 2.0, 14.0

KM_FAIL_PAUSES, KM_KEY_STOP = (8.0, 20.0, 40.0), 3

KM_KEY_SPENT = ('key limit exceeded', 'insufficient credits', 'requires more credits')

KM_LOOP_TOKENS, KM_BRIEF_TOKENS, KM_BRIEF_AGAIN_TOKENS, KM_MODES_TOKENS, KM_COUNT_TOKENS, KM_UNMIX_TOKENS, KM_SHAPE_TOKENS = 8000, 4000, 2500, 1500, 400, 1500, 2500

KM_PLAN_TOKENS, KM_HEAR_TOKENS, KM_GATE_TOKENS, KM_NOTE_TOKENS = 3500, 2500, 3500, 2500

KM_CHECK_TOKENS, KM_LINK_TOKENS, KM_TRAIL_TOKENS, KM_SWAP_TOKENS, KM_AUDIT_TOKENS, KM_RUNNER_TOKENS = 3000, 600, 4500, 3500, 4000, 4000

KM_TASK_SECONDS, KM_TIME_MARGIN, KM_LAST_TURN, KM_EMPTY_ROOM = 300.0, 30.0, 240.0, 20.0

KM_ASK_BY, KM_QUESTION_BY, KM_LATE_BY, KM_WIND_DOWN = 165.0, 210.0, 190.0, 200.0

KM_HUNT_BY, KM_HUNT_GRACE = 200.0, 25.0

KM_CHECKOUT_ROOM, KM_CAP_ROOM, KM_LATE_STEPS, KM_TRAIL_ROOM = 2, 2, 8, 15

KM_HELD_ROOM, KM_HELD_KEEP = 6, 4

KM_HUNT_STEPS, KM_HUNT_WHOLE, KM_VALUE_ROOM, KM_VALUE_KEEP, KM_WALK_ROOM = 24, 49, 12, 8, 10

KM_SCARCE_MESSAGES, KM_LIST_SIZE, KM_LIST_MIXED, KM_LIST_FULL_LEFT, KM_LIST_FRONT = 2, 12, 8, 2, 4


KM_HINT_FIRST = True


KM_KEY_LISTS = True


KM_PAIR_CAP = 0 if KM_KEY_LISTS else 1


KM_PAIR_FIRST = not KM_KEY_LISTS


KM_STORY_HINTS_ON = not KM_KEY_LISTS


KM_OPEN_FREE = 2
KM_OPEN_TOKENS = 2000
KM_MONEY_LABEL = '\\b(?:price|prices|cost|costs|budget|spend|money)\\b|\\b(?:total|subtotal|cart|basket|checkout)\\b.{0,24}\\b(?:price|cost|amount|sum)\\b|\\b(?:order|cart|basket)\\s+total\\b'
KM_NAME_KEY = 'brand|make|maker|marque|manufacturer|shop|store|seller|sold|vendor|merchant|supplier|retailer'
KM_OPEN = """<role>
You check how a shopping request was read. Each item's requirements were copied from the request as "property: constraint".
</role>
<task>
Mark a requirement OPEN when the request does not give its value:
- it only says the item must fit, suit, match, go with or be the right one for something the request does not name or measure;
- it leaves the choice to be agreed with the shopper, or hints that the shopper has a preference without saying it;
- its constraint is a description, a guess or a word the request does not use for that property (compare each constraint with the request's own words).
A requirement is NOT open when the request states its value or a limit, or names the listing (by its shop or brand and some of its properties) that gives the value.
For each open requirement give the property it is about: one of the item's listing keys when one means the same thing, else a short property name.
</task>
<output>
ONE JSON object and nothing else: {"open": [{"item": item number, "requirement": "the requirement exactly as listed", "property": "the property"}]} ([] when none is open).
</output>"""
KM_STORY_TOKENS = 1200
KM_STORY_HINTS = ('You read a shopping request and list, for each numbered item, the properties its story points at without '
                  'settling their value: what the request says the shopper or someone else will look at, check, judge, '
                  'notice, ask about or want to know about that item, or what it must go with (for example a sentence saying '
                  'someone will judge how heavy it is points at its weight). A line asking to be told about, asked about or '
                  'consulted on a property of the item counts too. Answer with ONE compact JSON object and nothing else: '
                  '{"hints": [{"item": item number, "property": "plain property name of one to three words", "sentence": '
                  '"the request\'s own words"}]}. One property per sentence, at most 4 entries, the clearest first; an empty '
                  'list when no sentence does this. Never a property the request settles, never price, stock or delivery.')


KM_POINTED_HOLD = True
KM_OWNER_KEY = '(?:store(?:front)?|shop|seller|vendor|make|brand|maker|merchant)(?:[ _]?name)?'
KM_OTHER_REF = r"\b(?:anything but|other than|unlike|differ\w*|something else|not (?:the same|match\w*|like|as))\b"
KM_FREE_TEXT_KEY = r"desc|know|note|text|summary|review|bullet|about"
KM_HOLD_ROOM = 7
KM_REF_SKIP = (r"whatever|you|your|land|page|sellers?|shops?|listings?|products?|items?|following|every|it|names?|one|that|"
               r"this|these|those|which|from|match(?:es|ing)?|same|like|just|pairs?|designed|anything|but|its|with|goes?|refer|"
               r"see|the|and|for|has|have|must|whose|was|are|on|of|to|in")


KM_LATE_PUSH = True


KM_VALUE_PAGES = True
KM_VALUE_PAGE_MAX = 60
KM_VALUE_PAGE_DEPTH = 3
KM_VALUE_PAGE_BUDGET = 8
KM_VALUE_PROBES = True
KM_PROBE_BUDGET = 8
KM_PROBE_BUDGET_CHEAP = 12
KM_PROBE_VALUES = 2
KM_PROBE_ROWS = 8
KM_SPLIT_SPELLING = True
KM_CHEAP_FULL_READ = True
KM_CHEAP_FULL_MAX = 36
KM_CHEAP_PAGE_BUDGET = 10
KM_SEARCH_ROOM = 12
KM_STORE_READS = 4
KM_PROBE_SKIP = r"\b(?:except|excluding|without|anything|any|but|never|than|same|unlike|other|either|neither|not|no)\b|,(?!\d{3}\b)|^\s*(?:yes|true|false)\s*$"
KM_SEARCH_PUNCT = "(),-./:;|&!?'\"[]+*"
KM_STOP_RX = r"a|an|and|are|as|at|be|but|by|for|if|in|into|is|it|no|not|of|on|or|such|that|the|their|then|there|these|they|this|to|was|will|with"


def _km_store_words(text: Any) -> list[str]:
    low = str(text or '').lower()
    for mark in KM_SEARCH_PUNCT:
        low = low.replace(mark, ' ')
    out: list[str] = []
    for word in low.split():
        if word not in out:
            out.append(word)
    return out

KM_LIST_STEPS, KM_LIST_STEPS_PAIR, KM_LIST_STEPS_MIXED = (1, 3), (3, 8), (3, 3)

KM_KEY_FLOOR, KM_TABLE_KEYS, KM_LOOK_ALIKES, KM_QUIET_WORD = 2, 18, 2, 4

KM_GUARD_KEYS, KM_GUARD_GAP = 3, 0.34

KM_ASK_WORDS = '\\b(?:one|each|single|first|time|many|much|several|list|once|separate\\w*|split|short\\w*|questions?|ask\\w*|turn|lot|too|all)\\b'

KM_NOT_PROPERTY = '\\b(?:options?|variants?|models?|sku|ids?|codes?|asin|upc|ean|barcodes?|warrant\\w*|video|url|links?|images?|photos?|condition)\\b'

KM_CATCH_ALL = '^(?!.*\\b(?:types?|styles?|kinds?|shapes?)\\b).*\\b(?:features?|functions?|highlights?|specs?|specifications?|descriptions?|includ\\w*|accessor\\w*|extras?|misc\\w*)\\b'

KM_MESSAGE_FIELD = '(?:^|_)(?:texts?|body|messages?|notes?|contents?|questions?|msg|say)(?:_|$)'

KM_NOT_MESSAGE = '(?:^|_)(?:id|ids|type|format|code|lang|language|kind)$'

KM_OPEN_LATER, KM_OPEN_ITEMS, KM_OPEN_SHARE, KM_OPEN_EACH, KM_WIDEN_EACH, KM_ROW_OPENS = 2, 2, 5, 6, 6, 3

KM_OPEN_NOT = '\\b(?:not|no|other than|unlike|at most|at least|under|over|below|above|less|more|between|within|up to|or|same|listing)\\b'

KM_VALUE_WALK, KM_WALK_CALLS, KM_CAP_CHANCE, KM_SORT_ROWS = 4, 4, 0.05, 5

KM_FIT_CODE = '[A-Z][A-Za-z]{0,5}[ -]?(?:\\d{3,6}|\\d{1,5}[xX]{1,3})'

KM_PART_CODE = '[A-Z]{1,5}\\d{0,3}-?\\d{3,7}'

KM_LINK_OPENS, KM_LINK_PAGES = 2, 3

KM_NO_NAME = ('none', 'null', 'n/a', 'unknown')

KM_STOCK_OUT = '^(?:no|none|false|0|n)$|out[ _-]?of[ _-]?stock|sold[ _-]?out|unavailable|not[ _-]?available'

KM_BOUND = r'at (?:most|least)|up to|not? (?:more|less|fewer) than|(?:more|less|fewer) than|maximum|minimum'

KM_UPPER = r'at most|up to|not? more than|(?:less|fewer) than|maximum'

KM_AMOUNT = '\\d[\\d.,]*\\s*[a-z"\']{1,12}'

KM_FLOOR = '\\b(?:at least|no (?:less|fewer) than|min(?:imum)?)\\s+(' + KM_AMOUNT + ')\\s*$'

KM_QUERY_WORDS = '(?:^|_)(?:q|query|search|text|phrase|keywords?|terms?|words?)(?:_|$)|query|phrase|keyword'

KM_SHELF_ARG = 'section|department|categor|label|shelf|aisle|(?<!age)(?:^|_)group(?:_name|_label)?$'

KM_LIST_MODE = 'field|filter|facet|brows|categor|list|structured'

KM_CAP_ARG = '(?:^|_)(?:cap|max|maximum|ceiling|under|up_?to)(?:_|$)'

KM_CAP_NOT = 'result|row|page|count|size|num|item|step'

KM_CAP_PRICED = 'price|cost|budget|spend|money|amount'

KM_CAP_LOW = '(?:^|_)(?:min|minimum|low|lowest|least|from|start|offset|floor)(?:_|$)'

KM_RECORD_FIELDS, KM_NOTE_FIELDS, KM_FIELD_SHARE, KM_PAIR_SHARE, KM_BLOCK_NAME, KM_BLOCK_VALUE, KM_TAG_TEXT = 3, 5, 0.15, 0.7, 60, 40, 20000

KM_PAIR_MARKS = (': ', ' = ', '=', ' -> ', ' - ')

KM_FIELD_MARKS = (' | ', '\n', ' || ', ' ; ', '; ', '\t', ' // ', ' · ', ' • ', '|', ';', ', ')

KM_FIELD_NAME = "[A-Za-z][A-Za-z0-9_ ./&'()-]{0,38}"

KM_LIST_BULLET = '^\\s*(?:[-*•·]|\\d{1,3}[.)])\\s+'

KM_PAIR_KEY = 'name|key|label|attr|prop|field|spec|title|^k$'

KM_ID_FIELD = '(?:^|[_ -])(?:id|idx|sku|pid|ref|asin|ident\\w*)(?:$|[_ -])|^id(?-i:[A-Z0-9])|(?-i:Ident)|(?<![a-z])(?!(?:paid|valid|grid|solid|rigid|fluid|liquid|hybrid|rapid|void|acid|humid|android|said|laid)$)[a-z]*id$'

KM_FAIL_KEY = 'error|fail|(?<!de)fault|trouble(?!shoot)|denied|refus|invalid'

KM_SHOW_CHARS, KM_PAGE_ATTR_CHARS, KM_PAGE_REST_CHARS, KM_TITLE_CHARS, KM_TEXT_CHARS, KM_OBS_LIMIT, KM_HISTORY_LIMIT = 450, 700, 300, 200, 3000, 15000, 150000

KM_OPENING_CHARS, KM_SAMPLE_VALUE_CHARS, KM_SAMPLE_CHARS, KM_PAGE_VALUE_CHARS, KM_PAGE_CHARS = 1500, 120, 4000, 300, 3500

KM_SHAPE = """<role>
A store tool returned the result below. Name its parts by the exact keys the result and the tool's parameters use.
</role>

<output_format>
Return ONE JSON object and nothing else: {"rows": the key of the list of listings, "count": the key holding how many listings matched in all (not how many are shown), or null, "next": the key holding the value that asks for the following page, or null, "next_arg": the tool parameter that takes that value, or null, "price": the key, inside a row, of the listing's price, or null, "stock": the key, inside a row, that says whether the listing can be bought now, or null}
</output_format>"""

KM_PLAN = """<role>
You choose the questions a shopping agent sends to a shopper. Shoppers hold a few firm preferences they did not write down, each about one property of one requested product. A question reveals a preference only when it names that exact property; a property the shopper has no view on gets "don't mind", and one the shopper does not think about at all gets a puzzled reply, so every property named spends part of a message.
</role>

<context>
You get the request, the items with what the request already settles for each, and a numbered list of attribute keys seen on opened listings of each item's category, with how many of the read listings carry the key, how many different values it shows among them, and example values. An unwritten preference may be on a property that no listed key names. A property a shopper keeps to themself is usually one that most of the read listings carry, that takes several different values among them, and that the request does not name.
</context>

<rules>
Choose the properties in this order:
0. What the request itself asks you to check with the shopper (listed under ASK FIRST when there is any), each named by the property it is about.
1. Hinted properties. The request's story often points at an unwritten preference without giving its value: a sentence about something the shopper cannot judge or leaves to you, someone whose taste decides, the product's looks or the setting it belongs in, the person meant to use or wear it, or what is inside it. For each such sentence, name the one property it points at and the item it is about, in the order the story gives them.
Name a hinted property by a listed key of that item when one fits the hint (a hint about who will wear it: the key for gender or audience; about its looks: the listed key for colour, pattern or finish that most of its listings carry); a property no listing of the item carries comes after the item's three most carried keys.
2. Then the listed keys, ranked: favour the properties a buyer of that kind of product chooses between first (often its type or style, its form or fit, its size, capacity or dimensions, its material, colour or pattern, whichever that kind of product is bought by) and keys carried by most of the item's listings; once five or more listings were read, avoid keys seen on only one or two of them.
Skip a property the request already settles for that item (a requirement names that property; a key whose values only repeat a required value, such as a pattern key showing the required decoration, is NOT settled), a second name for a property already chosen, a key whose values each list several purchase options at once, identifiers, model names, warranty and other logistics. Pack sizes, counts and quantities per pack are properties like any other, and a key marked [not the stated ...] is another property than that requirement, whatever words its name shares with it. Rank every item on its own: its hinted properties first, then its listed keys.
"label" is the property's plain name: for a listed key, all of the key's words in plain spelling ("lid colour" for lidColour, "rim finish" for rim_finish; never shortened to "colour" or "finish"); only the property's name, no example values, no brackets, no second property.
Choose up to COUNT for each item, best first.
</rules>

<output_format>
Return ONE JSON object and nothing else: {"ask": [{"item": item number, "label": "...", "hint": "at most 8 of the story's words it comes from, or an empty string"}]}, each item's picks in rank order
</output_format>"""

KM_ALTS = """<role>
A shopping agent asked a shopper about the property each hinted pick below names: the property the agent took a sentence of the request's story to point at. The answer gave no preference, yet such a sentence seldom says which property it means, and the shopper's unwritten preference is as often on another property the same sentence could mean.
</role>

<rules>
- For each hinted pick, name up to two other keys listed for that item that the same story words could just as well point at, best first.
- Only keys listed for that item's category under ATTRIBUTE KEYS SEEN, each named by all of the key's words in plain spelling; never the pick itself, another pick of that item, a key the request settles, identifiers, model names, warranty or other logistics.
</rules>

<output_format>
Return ONE JSON object and nothing else: {"others": [{"item": item number, "pick": "the hinted pick as given", "keys": ["...", "..."]}]}
</output_format>"""
KM_ALT_TOKENS = 600

KM_HEAR = """<role>
A shopping agent asked a shopper some questions. Read each answer.
</role>

<rules>
- "needs": every firm preference an answer states, with the exact value or limit and its unit ("at least 30 cm", "oval", "not wicker"). Name the need by the property the answer itself names, which may differ from the one asked about; several answers about one property make one need. Copy the value word for word as the answer says it, keeping its nouns and units ("at least 3 shelves", not "at least 3"); the value is only what a listing could state, from the wanted value or its limit word to its end, without the framing the answer puts around it ("oval" for "matching oval", "settled, with oval" or "oval and nothing else", "at least 30 cm" for "equal to at least 30 cm").
- An answer can give the value by pointing at another listing (a value like, unlike or near the one on some shop's product, that product picked out by a few of its properties): that is ONE need on the property the answer names, with "points": true. Its value is the answer's own words copied exactly, from the comparison words to the end of that description, including what it says about a listing that page may name; never shorten or reword it. The properties describing the other product are not needs of this item.
- "free": the property of each question the shopper said they do not mind about.
- Folksy or roundabout wording that names a value still states that value. Wording that refuses to bargain over a value (it will not be traded, given up or changed) states that value as wanted; write "not X" only when the answer rejects X itself. An answer that turns away anything WITHOUT a value, or anything that does not give a value, wants that value itself: write the value, never "without" or "not" in front of it.
</rules>

<output_format>
Return ONE JSON object and nothing else:
{"needs": [{"item": item number, "need": "property: constraint", "points": true when the value is to be read from another listing, else false}], "drop": [{"item": item number, "property": "a requirement the shopper now gives up"}], "free": [{"item": item number, "property": "..."}], "crowded": [numbers of the questions whose answer complains that the message asked about too many things or wants them asked one at a time; not answers that only say they did not follow it or want it in simpler words], "budget": new total limit as a number or null}
</output_format>"""

KM_HEAR_AGAIN = """<note>
An answer that sends back or skips anything without a value, or anything not giving it, wants that value; write the value itself.
</note>"""

KM_NOTE = """<role>
While a shopping agent works, the store showed this note (it may come from the shopper or the store).
</role>

<rules>
- A replaced requirement is a drop of the old one plus an add of the new one.
- Report every change in the note.
</rules>

<output_format>
Return ONE JSON object and nothing else:
{"kind": "change" when the note changes the task (budget, requirements, a price, availability, a refusal of the order), "error" when it only reports that a call was malformed or not accepted, "other" for anything else, "budget": the new total limit as a number in the request's unit, or null, "add": [{"item": item number, "need": "property: constraint"}], "drop": [{"item": item number, "need": "the requirement no longer wanted, as the ledger words it; when the note gives up a property the ledger does not list, that property as the note names it"}], "gone": [listing ids said to be unavailable], "sold_out": true when it says a chosen listing is gone, sold out or no longer available (even without naming it), "price_moved": true when it says a price changed, "freed": [{"item": item number, "words": "the words of that item's name, as the ledger shows it, that state a value of the property this note drops (for example "waterproof" in "waterproof jacket" when water resistance is dropped); never the words naming the kind of product"}] or [] when no such words, "summary": "one short sentence"}
</output_format>"""

KM_TRAIL = """<role>
A shopping agent is about to check out. Some requirements take their value from another listing instead of stating it, and a listing's page can send the reader on to a further listing for that property. The order counts only when the agent has opened in full every listing along each such chain.
</role>

<rules>
- Follow each requirement's chain from the requirement's own description, link by link, through the pages' own words, using the records below (OPENED: the agent has opened that page; ROW: its page not read, seen only as a search result row or by its attributes).
- A record is a link only when it matches the whole description of that link: the shop or brand, the kind of product AND every property value the description gives (for example "a 10 pieces multipack" rules out the same shop's listing with 10 capsules and no multipack); when no record matches all of it, that link is not found yet, even if the same shop sells other listings of that kind.
- For a link not found yet, give its shop or brand, its kind of product and its property values separately, each copied as the description writes it. A value is the value alone, without the name of the property it belongs to: the store's search reads the values on listings, not the names of their properties.
- List each chain's links in order and stop at the first link whose page is not OPENED or not found, since its words are still unknown.
</rules>

<output_format>
Return ONE JSON object and nothing else: {"chains": [{"need": the requirement copied exactly, "links": [{"id": the listing id when a record below is that link, else "", "about": how the requirement or the previous page describes that listing, "shop": "for a link not found: the shop's or brand's name", "kind": "for a link not found: the kind of product", "values": ["for a link not found: each property value given for that listing"]}], "done": true when the last link is an OPENED page that states the property's value itself (also when the requirement asks for a value other than or unlike that one: the page's value is what it is measured against), else false, "value": the property's value as stated on that last page; when the requirement asks for what goes with that value and the page names what its value pairs with, that other value; or "", "same": true when the requirement asks for that value itself, false when it asks for something other than it}]}
</output_format>"""

KM_LINK_CHECK = """<role>
A description picks out one listing of a store; it may also mention the page that names that listing.
</role>

<rules>
- Decide whether the page below is the listing it picks out: the page must show every value the description gives for THAT listing (its shop or brand, its kind of product and each property value; a value counts when the page states it under any attribute, in its title or in its description, in any spelling or spacing).
- The shop, brand and values of a page that names it are not that listing's values.
</rules>

<output_format>
Return ONE JSON object and nothing else: {"match": true or false, "missing": [the values described for that listing the page does not show]}
</output_format>"""

def _km_codes(text: Any) -> list[str]:
    found = re.findall('\\b' + KM_FIT_CODE + '\\b', str(text or ''))
    return [re.sub('[\\s-]+', ' ', c).strip().lower() for c in found if not re.fullmatch('[A-Z][a-z]+ (?:19|20)\\d\\d', c)]

def _km_code_hit(pattern: str, code: str) -> bool:
    wide, plain = (re.sub('[\\s-]+', '', pattern), re.sub('[\\s-]+', '', code))
    stem = wide.rstrip('x')
    if stem != wide and stem[-1:].isdigit():
        return plain.startswith(stem) and len(plain) == len(wide)
    return wide == plain

def _km_fit_marks(text: Any) -> dict[str, Any]:
    text = str(text or '')
    own = re.search('[\\[(]\\s*(?:part\\s+)?(' + KM_PART_CODE + ')\\s*[\\])]', text, re.I)
    codes: list[str] = []
    for hit in re.finditer('\\bmodel\\s*(?:no\\.?|number|#)?\\s*[:.]?\\s*(?!(?:no|number)\\b)(' + KM_FIT_CODE + ')\\b', text, re.I):
        codes += _km_codes(hit.group(1))
    for hit in re.finditer('\\b(?:also sold as|also known as|sold also as)\\s+([^.;]+)', text, re.I):
        codes += _km_codes(hit.group(1))
    works: list[str] = []
    bars: list[str] = []
    for hit in re.finditer('\\b(?<!not )(?<!never )(?:' + V21_FIT_WORKS + ')\\s*:?\\s+([^.;]+)', text, re.I):
        if not re.search('\\bpart\\s+' + KM_PART_CODE + '\\s+also\\s+$', text[max(0, hit.start() - 40):hit.start()], re.I):
            cut = re.split('(?i)\\b(?:except|excluding|but not)\\b', hit.group(1), maxsplit=1)
            works += _km_codes(cut[0])
            bars += _km_codes(cut[1]) if len(cut) > 1 else []
    also = [(hit.group(1).upper(), _km_codes(hit.group(2))) for hit in re.finditer('\\bpart\\s+(' + KM_PART_CODE + ')\\s+also fits\\s*:?\\s*([^.;]+)', text, re.I)]
    more = re.search('\\b(?:more|details|see|read)\\s+(?:on|at|under|about)?\\s*(?:the\\s+)?part\\s+(' + KM_PART_CODE + ')', text, re.I)
    fam, named = _km_series_marks(text)
    return {'own': own.group(1).upper() if own else '', 'codes': codes, 'works': works, 'bars': bars, 'also': also, 'more': more.group(1).upper() if more else '', 'fam': fam, 'named': named}

def _km_series_marks(text: str) -> tuple[list[str], list[str]]:
    fam = {hit.upper() for hit in re.findall('\\b([A-Za-z]{1,5}\\d{1,3})-\\d{2,7}\\b', text)}
    rest = re.sub('\\b[A-Za-z]{1,5}\\d{1,3}-\\d{2,7}\\b', ' ', text)
    rest = re.sub('(?i)\\b(?:except|excluding|but not|not for|not compatible with|does not (?:fit|take))\\b[^.;]*', ' ', rest)
    return sorted(fam), sorted({hit.upper() for hit in re.findall('\\b[A-Za-z]{1,5}\\d{1,3}\\b', rest)})

def _km_failed(observation: Any) -> bool:
    if not isinstance(observation, dict) or not 0 < len(observation) <= 3:
        return False
    if any((value and re.search(KM_FAIL_KEY, str(key), re.I) for key, value in observation.items())):
        return True
    only = next(iter(observation.values()))
    return len(observation) == 1 and isinstance(only, str) and 0 < len(only) <= 40 and ' ' not in only

def _km_plain(text: str) -> Any:
    bare = text.strip()
    low = bare.lower()
    if low in ('true', 'false'):
        return low == 'true'
    if low in ('none', 'null', ''):
        return None
    money = re.fullmatch('[$€£]?\\s?((?:\\d{1,3}(?:,\\d{3})+|\\d+)(?:\\.\\d+)?)', bare)
    if money and not re.match('0\\d', money.group(1)):
        number = float(money.group(1).replace(',', ''))
        return int(number) if number.is_integer() and '.' not in money.group(1) else number
    return bare

def _km_block_value(text: str) -> Any:
    found = _km_plain(text)
    return text.strip() if isinstance(found, bool) or (found is None and text.strip()) else found

def _km_pair(text: str, mark: str) -> tuple[str, str] | None:
    head, found, rest = text.partition(mark)
    if not found and text.endswith(mark.strip()):
        head, found, rest = (text[:-len(mark.strip())], mark, '')
    name = re.sub(KM_LIST_BULLET, '', head).strip()
    if not found or not re.fullmatch(KM_FIELD_NAME, name) or len(name.split()) > 5:
        return None
    return (name, rest.strip())

def _km_split_fields(text: str, between: str, mark: str) -> tuple[list[tuple[str, str]], int]:
    parts = [p for p in text.split(between) if p.strip()]
    fields: list[tuple[str, str]] = []
    named = 0
    heading = -1
    if parts and not _km_pair(parts[0].strip(), mark):
        return ([], 0)
    for part in parts:
        bare = part.strip()
        if between == '\n' and heading >= 0 and (re.match(KM_LIST_BULLET, part) or part[:1] in ' \t'):
            name, value = fields[heading]
            fields[heading] = (name, (value + '\n' if value else '') + bare)
            continue
        heading = -1
        if between == '\n' and bare.endswith(':') and re.fullmatch(KM_FIELD_NAME, bare[:-1].strip()):
            fields.append((bare[:-1].strip(), ''))
            heading = len(fields) - 1
            named += 1
            continue
        pair = _km_pair(bare, mark)
        if pair:
            fields.append(pair)
            named += 1
        elif fields:
            name, value = fields[-1]
            fields[-1] = (name, value + between + bare)
    return (fields, named) if len(parts) else ([], 0)

def _km_attr_block(text: str) -> dict[str, Any] | None:
    bare = text.strip()
    if len(bare) < 5:
        return None
    if bare[0] in '{[' and bare[-1] in '}]':
        try:
            parsed = json.loads(bare)
            return parsed if isinstance(parsed, dict) else None
        except (ValueError, RecursionError):
            found = dict(re.findall('[\'"]?([A-Za-z][\\w ./-]{0,38})[\'"]?\\s*[:=]\\s*[\'"]?([^,\'"}\\]]*)', bare))
            return {k.strip(): _km_plain(v) for k, v in found.items()} if len(found) >= 2 else None
    if '=' in bare:
        out: dict[str, Any] = {}
        last = ''
        parts = [p for p in re.split(';\\s+|;$|\\s\\|\\s|\\n', bare) if p.strip()]
        for part in parts:
            name, found, value = part.partition('=')
            if found and 0 < len(name.strip()) <= KM_BLOCK_NAME and name.strip() not in out:
                last = name.strip()
                out[last] = _km_block_value(value)
            elif last:
                out[last] = f'{out[last]}; {part.strip()}'
            else:
                return None
        return out if len(out) >= 2 or (out and ':' not in last and len(last) <= 30 and len(bare) <= 90) else None
    lines = [line for line in bare.splitlines() if line.strip()]
    if len(lines) >= 2 and all((re.match(KM_LIST_BULLET, line) for line in lines)):
        pairs = [_km_pair(line.strip(), ': ') for line in lines]
        if all(pairs):
            return {name: _km_plain(value) for name, value in pairs}
    for between in (', ', '; '):
        if between in bare and ': ' in bare:
            pairs = [_km_pair(part.strip(), ': ') for part in bare.split(between)]
            if len(pairs) >= 2 and all(pairs) and all(('.' not in name and len(value) <= KM_BLOCK_VALUE for name, value in pairs)):
                return {name: _km_plain(value) for name, value in pairs}
    return None

def _km_record_text(text: str) -> dict[str, Any] | None:
    best: tuple[int, list[tuple[str, str]]] | None = None
    for between in KM_FIELD_MARKS:
        if between not in text:
            continue
        pieces = len([p for p in text.split(between) if p.strip()])
        for mark in KM_PAIR_MARKS:
            fields, named = _km_split_fields(text, between, mark)
            if named < KM_RECORD_FIELDS or named < (KM_PAIR_SHARE if between == ', ' else KM_FIELD_SHARE) * pieces:
                continue
            if len({name for name, _ in fields}) * 2 <= len(fields):
                continue
            if best is None or named > best[0]:
                best = (named, fields)
        if best:
            break
    if best is None:
        return None
    record: dict[str, Any] = {}
    for name, value in best[1]:
        if name in record:
            continue
        inner = _km_attr_block(value)
        record[name] = inner if inner else value.strip() if re.search(KM_ID_FIELD, name, re.I) else _km_plain(value)
    return record

def _km_table_text(text: str) -> list[dict[str, Any]] | None:
    lines = [line.strip().strip('|').strip() for line in text.splitlines() if line.strip() and not re.fullmatch('[\\s|:+=-]+', line)]
    if len(lines) < 2:
        return None
    for between in ('|', '\t', ';', ','):
        cells = [[c.strip() for c in line.split(between)] for line in lines]
        size = len(cells[0])
        if size < 3 or any((len(row) != size for row in cells)) or not all((re.fullmatch(KM_FIELD_NAME, c) for c in cells[0])):
            continue
        if any((re.fullmatch('[\\d.,$]+', c) for c in cells[0])):
            continue
        return [{name: _km_plain(c) for name, c in zip(cells[0], row)} for row in cells[1:]]
    return None

def _km_records_text(text: str) -> Any:
    bare = text.strip()
    if len(bare) < 12:
        return None
    if bare[0] in '{[':
        try:
            return _km_restore(json.loads(bare))
        except (ValueError, RecursionError):
            pass
    for parts in (re.split('\\n\\s*\\n', bare), bare.splitlines()):
        if len(parts) >= 2:
            rows = [_km_record_text(p) for p in parts]
            good = [r for r in rows if r]
            if len(good) >= 2 and len(good) * 5 >= len(parts) * 4 and len({next(iter(r)) for r in good}) == 1:
                return good
    found = _km_table_text(bare) if '\n' in bare and _km_record_text(bare) is None else _km_record_text(bare)
    if found is None and len(bare) <= KM_TAG_TEXT and re.search('<[a-zA-Z/][^<>]{0,40}>', bare):
        plain = re.sub('</?(?:b|i|em|strong|span|a|u|small)\\b[^<>]{0,40}>', '', bare, flags=re.I)
        plain = re.sub('</t[dh]>\\s*<t[dh][^<>]{0,40}>', ': ', plain, flags=re.I)
        plain = re.sub('\\s*(?:<[^<>]{1,40}>\\s*)+', '\n', plain).strip()
        if plain != bare and len(plain) >= 12:
            return _km_records_text(plain)
    if found is None and '\n' in bare:
        lines = [re.sub('(?:[ ]{2,}|\t)', ': ', line.strip(), count=1) for line in bare.splitlines() if line.strip()]
        spaced = '\n'.join(lines)
        if spaced != bare:
            return _km_record_text(spaced)
    return found

def _km_block_text(text: str) -> Any:
    if len(text) < 5 or '=' not in text or not re.search('; | \\| |\\n', text):
        return text
    parts = [p for p in re.split(';\\s+|;$|\\s\\|\\s|\\n', text.strip()) if p.strip()]
    if len(parts) < 2 or not all((re.fullmatch('[^=:]{1,40}=[^=]{0,200}', p.strip()) for p in parts)):
        return text
    return _km_attr_block(text) or text

def _km_pairs_block(rows: list[Any], in_record: bool) -> dict[str, Any] | None:
    if len(rows) < 2:
        return None
    out: dict[str, Any] = {}
    first = rows[0]
    if isinstance(first, dict):
        if any((not isinstance(r, dict) or set(r) != set(first) or len(r) != 2 for r in rows)):
            return None
        keys = list(first)
        if not re.search(KM_PAIR_KEY, str(keys[0]), re.I):
            return None
        for row in rows:
            name, value = row[keys[0]], row[keys[1]]
            if not isinstance(name, str) or not 0 < len(name) <= KM_BLOCK_NAME or isinstance(value, (dict, list)):
                return None
            out[name.strip()] = value
        return out
    if isinstance(first, (list, tuple)):
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) != 2 or not isinstance(row[0], str) or isinstance(row[1], (dict, list)) or not 0 < len(row[0]) <= KM_BLOCK_NAME:
                return None
            out[row[0].strip()] = row[1]
        return out
    if in_record and all((isinstance(r, str) for r in rows)):
        for row in rows:
            pair = _km_pair(row.strip(), ': ') or _km_pair(row.strip(), '=')
            if not pair or len(pair[1]) > KM_BLOCK_VALUE or len(pair[0].split()) > 3:
                return None
            out[pair[0]] = _km_plain(pair[1])
        return out
    return None

def _km_column_rows(node: dict[str, Any]) -> dict[str, Any]:
    heads = [k for k, v in node.items() if isinstance(v, list) and len(v) >= 2 and all((isinstance(c, str) and re.fullmatch(KM_FIELD_NAME, c) for c in v))]
    for head in heads:
        names = node[head]
        for key, rows in node.items():
            if key != head and isinstance(rows, list) and rows and all((isinstance(r, (list, tuple)) and len(r) == len(names) for r in rows)):
                out = {k: v for k, v in node.items() if k != head}
                out[key] = [dict(zip(names, row)) for row in rows]
                return out
    return node

def _km_id_texts(record: dict[str, Any]) -> dict[str, Any]:
    if not any((isinstance(v, str) and ' ' in v for v in record.values())):
        return record
    return {k: str(v) if isinstance(v, int) and not isinstance(v, bool) and re.search(KM_ID_FIELD, k, re.I) and abs(v) >= 100 else v for k, v in record.items()}

def _km_keyed_rows(node: dict[str, Any]) -> list[dict[str, Any]] | None:
    rows = list(node.values())
    if len(rows) < 2 or not all((isinstance(r, dict) and len(r) >= KM_RECORD_FIELDS for r in rows)) or not all((re.search('\\d', str(k)) and ' ' not in str(k) for k in node)):
        return None
    if len(set(rows[0]).intersection(*rows[1:])) < KM_RECORD_FIELDS:
        return None
    return [r if any((re.search(KM_ID_FIELD, str(x), re.I) for x in r)) else {'id': str(k), **r} for k, r in node.items()]

def _km_holds_id(node: dict[str, Any]) -> bool:
    return any((re.search(KM_ID_FIELD, str(k), re.I) for k in node))

def _km_flat_block(node: dict[str, Any]) -> dict[str, Any]:
    if not any((isinstance(v, dict) for v in node.values())):
        return node
    out: dict[str, Any] = {}
    for key, value in node.items():
        if isinstance(value, dict):
            out.update({f'{key} {inner}': v for inner, v in value.items() if not isinstance(v, (dict, list))})
        else:
            out[key] = value
    return out

def _km_restore_field(value: Any, depth: int, carded: bool, page: bool=True) -> Any:
    found = _km_restore(value, depth + 1, carded, page)
    if isinstance(value, str) and isinstance(found, dict) and len(found) < KM_NOTE_FIELDS and not _km_holds_id(found) and not any((_km_id_like(v) for v in found.values())):
        return value
    return found

def _km_restore(value: Any, depth: int=0, in_record: bool=False, page: bool=True) -> Any:
    if depth > 7:
        return value
    if isinstance(value, str):
        found = _km_records_text(value)
        return found if found is not None else value
    if isinstance(value, list):
        block = _km_pairs_block(value, in_record and page)
        if block:
            return block
        return [_km_restore_field(v, depth, False, page) for v in value]
    if isinstance(value, dict):
        node = _km_id_texts(_km_column_rows(value))
        carded = len(node) >= KM_RECORD_FIELDS or _km_holds_id(node)
        keyed = {k: _km_keyed_rows(v) if isinstance(v, dict) else None for k, v in node.items()}
        node = {k: keyed[k] or v for k, v in node.items()}
        listing = _km_holds_id(node) or any((_km_id_like(v) for v in node.values()))
        out = {k: _km_restore_field(v, depth, carded, page) if not isinstance(v, str) or len(node) <= 2 else (_km_block_text(v) if listing else v) for k, v in node.items()}
        if depth <= 3:
            out = {k: _km_flat_block(v) if isinstance(v, dict) and any((isinstance(x, dict) for x in v.values())) and not any((isinstance(x, list) for x in v.values()))
                and isinstance(next(iter(v.values()), None), (dict, str, int, float)) and len(node) >= KM_RECORD_FIELDS and not _km_holds_id(v) else v for k, v in out.items()}
        if len(out) == 1:
            only = next(iter(out.values()))
            if isinstance(only, dict) and len(only) >= KM_RECORD_FIELDS and isinstance(next(iter(value.values())), str):
                return only
        return out
    return value

def _km_join_twins(held: str, value: str) -> str:
    between = '(?<!\\d),|,(?!\\d)'
    have = {part.strip().lower() for part in re.split(between, held)}
    extra: list[str] = []
    for part in re.split(between, value):
        if part.strip() and part.strip().lower() not in have:
            have.add(part.strip().lower())
            extra.append(part.strip())
    if not extra:
        return held
    joined = (f'{held}, ' if held.strip() else '') + ', '.join(extra)
    _km_FIRST_SPELLING[joined] = _km_FIRST_SPELLING.get(held, held)
    return joined

def _km_fold_twins(node: Any, depth: int=0) -> Any:
    if depth > 5:
        return node
    if isinstance(node, list):
        return [_km_fold_twins(v, depth + 1) for v in node]
    if not isinstance(node, dict):
        return node
    out: dict[str, Any] = {}
    seen: dict[str, str] = {}
    for key, value in node.items():
        name = _km_words(key)
        first = seen.get(name)
        if first is None:
            seen[name] = key
            out[key] = _km_fold_twins(value, depth + 1)
        elif out[first] == value:
            continue
        elif isinstance(out[first], str) and isinstance(value, str) and not re.search(KM_ID_FIELD, name, re.I):
            out[first] = _km_join_twins(out[first], value)
        else:
            out[key] = _km_fold_twins(value, depth + 1)
    return out if len(out) >= 2 or len(node) < 2 else {k: _km_fold_twins(v, depth + 1) for k, v in node.items()}

def _km_dump(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    except (TypeError, ValueError):
        return str(value)

def _km_clip(value: Any, limit: int, depth: int=0) -> Any:
    if depth > 7:
        return '...'
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + '...'
    if isinstance(value, dict):
        return {k: _km_clip(v, limit, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return [_km_clip(v, limit, depth + 1) for v in value]
    return value

def _km_json_obj(text: Any) -> dict[str, Any] | None:
    if not isinstance(text, str):
        return None
    text = text.strip()
    fence = re.match('^```[A-Za-z]*\\s*(.*?)\\s*```$', text, re.S)
    if fence:
        text = fence.group(1)
    try:
        got = json.loads(text)
        return got if isinstance(got, dict) else None
    except ValueError:
        pass
    left, right = (text.find('{'), text.rfind('}'))
    if 0 <= left < right:
        try:
            got = json.loads(text[left:right + 1])
            return got if isinstance(got, dict) else None
        except ValueError:
            pass
    last, end, reader = (None, 0, json.JSONDecoder())
    while True:
        starts = [i for i in (text.find('{', end), text.find('[', end)) if i >= 0]
        if not starts:
            return last
        try:
            got, end = reader.raw_decode(text, min(starts))
        except ValueError:
            return None
        last = got if isinstance(got, dict) else last

def _km_words(key: str) -> str:
    key = re.sub('([a-z0-9])([A-Z])', '\\1 \\2', str(key))
    return re.sub('[\\s_.\\-]+', ' ', key).strip().lower()

def _km_snake(key: str) -> str:
    return _km_words(key).replace(' ', '_')

def _km_stem(text: str) -> frozenset[str]:
    return frozenset((w[:-1] if len(w) > 3 and w.endswith('s') else w for w in _km_words(text).split()))

def _km_roots(text: str) -> set[str]:
    out = set()
    for w in re.findall('[a-z0-9]+', _km_words(text)):
        w = w[:-2] if re.search('(?:ch|sh|ss|x|z)es$', w) else w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w
        if len(w) >= 3 and w not in ('and', 'for', 'the', 'with'):
            out.add(w)
    return out

def _km_spelled(text: str) -> frozenset[str]:
    return frozenset((re.sub('our$', 'or', w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w) for w in _km_words(text).split()))

def _km_names(prop: frozenset[str], key: frozenset[str]) -> bool:
    if not prop or not key:
        return False
    return prop == key or prop <= key or (len(key) >= 2 and key <= prop)

def _km_same_prop(a: str, b: str) -> bool:
    sa, sb = _km_spelled(a), _km_spelled(b)
    return bool(sa) and (sa == sb or (min(len(sa), len(sb)) >= 2 and (sa <= sb or sb <= sa)))

def _km_value_words(text: str, least: int=2) -> set[str]:
    out = set()
    for w in re.findall('[a-z0-9]+', re.sub("['\u2019]s\\b", '', str(text).lower())):
        w = w[:-2] if re.search('(?:ch|sh|ss|x|z)es$', w) else w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w
        if len(w) >= least and w not in ('and', 'for', 'the', 'with'):
            out.add(w)
    return out

def _km_states(want: set[str], have: set[str]) -> bool:
    return bool(want) and want <= have

def _km_near_word(a: str, b: str) -> bool:
    if a == b:
        return True
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum((x != y for x, y in zip(a, b))) == 1
    short, wide = sorted((a, b), key=len)
    return any((wide[:i] + wide[i + 1:] == short for i in range(len(wide))))

def _km_nearly(want: set[str], have: set[str]) -> bool:
    return bool(want) and all((any((_km_near_word(w, h) for h in have)) for w in want))

def _km_key_rank(prop: str, key: str) -> int:
    p, k = (_km_spelled(prop), _km_spelled(key))
    if not p or not k:
        return 0
    if p == k:
        return 2
    head = _km_spelled(_km_words(prop).split()[0])
    return 1 if p < k or (k < p and head <= k) else 0

def _km_absent_wanted(need: str, replies: list[str]) -> bool:
    value = ' '.join(need.partition(':')[2].lower().split())
    neg = re.match('(?:not|without|no)\\s+(.+)$', value)
    if not neg:
        return False
    tokens = re.findall('[a-z]+|\\d+(?:\\.\\d+)?|[^\\sa-z\\d]', neg.group(1))
    shape = '\\s*'.join((re.escape(t) for t in tokens))
    return bool(tokens) and any((re.search("\\banything\\b[^.;:!?]{0,40}?(?:\\bwithout|n't|\\bnot)\\b(?:\\s+\\w+){0,3}?\\s+" + shape + '(?![a-z0-9])', ' '.join(r.lower().split())) for r in replies))

def _km_figure_run(text: str) -> list[str]:
    out = []
    for w in re.findall('[a-z]+|\\d+(?:\\.\\d+)?', re.sub('(?<=\\d),(?=\\d{3}\\b)', '', str(text).lower())):
        w = repr(float(w)) if w[0].isdigit() else w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w
        if w not in ('and', 'for', 'the', 'with'):
            out.append(w)
    return out

def _km_run_in(want: list[str], have: list[str]) -> bool:
    return bool(want) and any((have[i:i + len(want)] == want for i in range(len(have) - len(want) + 1)))

def _km_bound_said(value: str, replies: list[str]) -> str:
    low = ' '.join(value.lower().split())
    own = re.match('(' + KM_BOUND + ')\\s+(.+)$', low)
    core = own.group(2) if own else low
    tokens = re.findall('[a-z]+|\\d+(?:\\.\\d+)?|[^\\sa-z\\d]', core)
    if not tokens:
        return value
    shape = '\\s*'.join((re.escape(t) for t in tokens))
    for reply in replies:
        said = re.search('(?<![a-z])(' + KM_BOUND + ')\\s+' + shape + '(?![a-z0-9])', ' '.join(reply.lower().split()))
        if said:
            if own and bool(re.fullmatch(KM_UPPER, own.group(1))) == bool(re.fullmatch(KM_UPPER, said.group(1))):
                return value
            return said.group(1) + ' ' + core
    if own and (not re.search('\\d', core)) and any((re.search('(?<![a-z0-9])' + shape + '(?![a-z0-9])', ' '.join(r.lower().split())) for r in replies)):
        return core
    return value

KM_LINK_WORDS = '(?:equal(?:s|led)?\\s+to|equals|matched\\s+(?:with|to)|matching|match(?:es)?|to\\s+match|locked\\s+(?:in\\s+)?(?:to|at|on)|set\\s+(?:to|at|on)|sitting\\s+(?:right\\s+)?(?:on|at|with)|sits\\s+(?:right\\s+)?(?:on|at|with)|landing\\s+(?:on|at)|lands\\s+(?:on|at)|coming\\s+in\\s+(?:as|at)|comes\\s+in\\s+(?:as|at)|stays?\\s+(?:locked\\s+)?(?:to|at|on)|staying\\s+(?:at|on)|exactly|precisely|right\\s+on)'
KM_EMPHASIS_TAIL = '(?:[\\s,;]*(?:\\band|&)\\s+nothing\\s+(?:less|else|more|other)|[\\s,;]*(?:\\bfull\\s+stop|\\bno\\s+twist|\\bno\\s+exceptions))+[\\s.!]*$'
KM_REF_START = '(?:the|a|an|what|whatever|that|those|this|same|like|unlike|any|anything|other|except|whichever|one|or|and)\\b'
KM_NEGATED_BEFORE = '(?:\\bsettle\\s+for|\\bnothing|\\bnone|\\bno|\\bnot|\\bnever|n\'t(?:\\s+\\w+){0,2}|\\bwithout|\\bonly)\\s+$'
KM_KEEP_RELATION = '(anything\\s+but|anything\\s+other\\s+than|other\\s+than|unlike|not\\s+the\\s+same\\s+as|different\\s+from|except(?:\\s+for)?|designed\\s+to\\s+pair\\s+with|pairs?\\s+with|plays?\\s+nicely\\s+with|goes?\\s+(?:together\\s+)?with|works?\\s+with)'

def _km_unframed(value: str) -> str:
    v = ' '.join(str(value).split())
    for _ in range(3):
        m = re.match(KM_LINK_WORDS + '\\s+', v, re.I)
        if not m:
            break
        rest = v[m.end():].strip()
        if not re.search('[a-z0-9]', re.sub('\\b(?:to|with|on|at|as|in|of)\\b', ' ', rest, flags=re.I), re.I) or re.match(KM_REF_START, rest, re.I):
            break
        v = rest
    cut = re.sub(KM_EMPHASIS_TAIL, '', v, flags=re.I).strip()
    return cut if re.search('[a-z0-9]', cut, re.I) else v

def _km_relation_said(value: str, replies: list[str]) -> str:
    v = ' '.join(str(value).split())
    core = re.sub('^' + KM_LINK_WORDS + '\\s+', '', v, flags=re.I)
    stated = '^(?:\\S+\\s+){0,3}?(?:' + KM_KEEP_RELATION + '|(?:the\\s+)?same\\s+as|just\\s+like|like|identical\\s+to)\\b'
    if re.match(stated, v, re.I) or re.match(stated, core, re.I):
        return value
    words = core.split()
    if len(words) < 3:
        return value
    probe = ' '.join(words[:4]).lower()
    found = set()
    for reply in replies:
        low = ' '.join(str(reply).split())
        pos = low.lower().find(probe)
        while pos >= 0:
            window = low[max(0, pos - 60):pos]
            said = re.search('\\b' + KM_KEEP_RELATION + '\\s+$', window, re.I)
            found.add(' '.join(said.group(1).lower().split()) if said and (not re.search(V14_NEGATED_BEFORE if V14_RELATION_GUARD else KM_NEGATED_BEFORE, window[:said.start()], re.I)) else '')
            pos = low.lower().find(probe, pos + 1)
    if len(found) == 1 and '' not in found:
        return found.pop() + ' ' + core
    return value

def _km_kinds(schema: dict[str, Any]) -> list[str]:
    kind = schema.get('type')
    if isinstance(kind, str):
        return [kind]
    return [k for k in kind or [] if isinstance(k, str)]

def _km_fits_kind(value: Any, kind: str) -> bool:
    if kind == 'string':
        return isinstance(value, str)
    if kind == 'integer':
        return isinstance(value, int) and (not isinstance(value, bool))
    if kind == 'number':
        return isinstance(value, (int, float)) and (not isinstance(value, bool))
    if kind == 'boolean':
        return isinstance(value, bool)
    if kind == 'array':
        return isinstance(value, list)
    if kind == 'object':
        return isinstance(value, dict)
    if kind == 'null':
        return value is None
    return True

def _km_shape(value: Any, schema: Any, where: str, faults: list[str]) -> Any:
    if not isinstance(schema, dict):
        return value
    kinds = _km_kinds(schema)
    if kinds and (not any((_km_fits_kind(value, k) for k in kinds))):
        for kind in kinds:
            if kind == 'integer' and isinstance(value, float) and value.is_integer():
                value = int(value)
                break
            if kind in ('integer', 'number') and isinstance(value, str) and re.fullmatch('\\s*-?\\d+(\\.\\d+)?\\s*', value):
                number = float(value)
                value = int(number) if kind == 'integer' or number.is_integer() else number
                break
            if kind == 'string' and isinstance(value, (int, float)) and (not isinstance(value, bool)):
                value = str(value)
                break
            if kind == 'boolean' and isinstance(value, str) and (value.strip().lower() in ('true', 'false')):
                value = value.strip().lower() == 'true'
                break
            if kind == 'array' and (not isinstance(value, list)) and (value is not None):
                value = [value]
                break
        if not any((_km_fits_kind(value, k) for k in kinds)):
            faults.append(f"{where} should be {'/'.join(kinds)}")
            return value
    options = schema.get('enum')
    if isinstance(options, list) and value not in options:
        if isinstance(value, str):
            low = value.strip().lower()
            match = [o for o in options if isinstance(o, str) and o.lower() == low]
            if match:
                value = match[0]
        if value not in options:
            faults.append(f'{where}: allowed values are {options}')
    if isinstance(value, str) and isinstance(schema.get('maxLength'), int) and (len(value) > schema['maxLength']):
        value = value[:schema['maxLength']]
    if isinstance(value, str) and isinstance(schema.get('minLength'), int) and (len(value) < schema['minLength']):
        faults.append(f'{where} is too short')
    if isinstance(value, (int, float)) and (not isinstance(value, bool)):
        if isinstance(schema.get('minimum'), (int, float)) and value < schema['minimum']:
            faults.append(f"{where} is below {schema['minimum']}")
        if isinstance(schema.get('maximum'), (int, float)) and value > schema['maximum']:
            faults.append(f"{where} is above {schema['maximum']}")
    if isinstance(value, list):
        if isinstance(schema.get('maxItems'), int) and len(value) > schema['maxItems']:
            faults.append(f"{where} allows at most {schema['maxItems']} entries")
        if isinstance(schema.get('minItems'), int) and len(value) < schema['minItems']:
            faults.append(f"{where} needs at least {schema['minItems']} entries")
        if isinstance(schema.get('items'), dict):
            value = [_km_shape(v, schema['items'], f'{where}[{i}]', faults) for i, v in enumerate(value)]
    if isinstance(value, dict):
        props = schema.get('properties') if isinstance(schema.get('properties'), dict) else {}
        if schema.get('additionalProperties') is False:
            for name in [n for n in value if n not in props]:
                faults.append(f'{where}.{name} is not an allowed argument')
        for name in schema.get('required') or []:
            if name not in value:
                faults.append(f'{where}.{name} is required')
        value = {k: _km_shape(v, props.get(k), f'{where}.{k}', faults) if k in props else v for k, v in value.items()}
    return value

def _km_items(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, (str, dict)) and value:
        return [value]
    return []

def _km_fit_words(parts: list[str], limit: Any) -> str:
    words = ' '.join((str(p) for p in parts if str(p).strip())).split()
    while len(words) > 1 and isinstance(limit, int) and (len(' '.join(words)) > limit):
        words.pop()
    return ' '.join(words)

def _km_link_parts(link: Any) -> tuple[str, str, tuple[str, ...]]:
    if not isinstance(link, dict):
        return ('', '', ())
    shop, kind = (' '.join(str(link.get(k) or '').split()) for k in ('shop', 'kind'))
    values = tuple(dict.fromkeys((' '.join(str(v).split()) for v in _km_items(link.get('values')) if isinstance(v, (str, int, float)) and str(v).strip())))
    return (shop, kind, values)

def _km_link_words(parts: tuple[str, str, tuple[str, ...]]) -> str:
    words = ' '.join((parts[0], *parts[2])).strip()
    return f' (search: {words})' if words else ''

def _km_count(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and re.fullmatch('\\s*\\d+(\\.0+)?\\s*', value):
        return int(float(value))
    return None

def _km_id_like(value: Any, named: bool=False) -> bool:
    if not isinstance(value, str) or not 3 <= len(value.strip()) <= 64 or ' ' in value.strip():
        return False
    return named or bool(re.search('\\d', value))

def _km_learn_id(rows: list[dict[str, Any]]) -> str | None:
    best = None
    for key in rows[0]:
        values = [row.get(key) for row in rows]
        named = bool(re.search(KM_ID_FIELD, str(key), re.I))
        if not all((_km_id_like(v, named) for v in values)):
            continue
        values = [v.strip() for v in values]
        if len(rows) > 1 and len(set(values)) < len(values):
            continue
        score = (named, sum((len(v) for v in values)) / len(values))
        if best is None or score > best[0]:
            best = (score, key)
    return best[1] if best else None

def _km_sendable(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sent = []
    for message in messages:
        message = dict(message)
        content = message.get('content')
        if message.get('role') == 'assistant' and message.get('tool_calls'):
            if not (isinstance(content, str) and content.strip()) and not isinstance(content, list):
                message['content'] = None
        elif not (isinstance(content, str) and content.strip()) and not (isinstance(content, list) and content):
            message['content'] = '(empty)'
        sent.append(message)
    return sent

def _km_fact_block(node: Any) -> dict[str, Any] | None:
    if not isinstance(node, dict):
        return None
    best = None
    for value in node.values():
        if isinstance(value, dict) and len(value) >= 2:
            scalars = {k: v for k, v in value.items() if isinstance(v, (str, int, float)) and (not isinstance(v, bool))}
            if len(scalars) >= 2 and (best is None or len(scalars) > len(best)):
                best = scalars
    return best

def _km_soft(fallback: Any) -> Any:

    def wrap(method: Any) -> Any:

        def guarded(self: Any, *args: Any, **kwargs: Any) -> Any:
            try:
                return method(self, *args, **kwargs)
            except Exception as exc:
                return fallback() if callable(fallback) else fallback
        return guarded
    return wrap

def _km_filler(spec: dict[str, Any]) -> Any:
    if isinstance(spec.get('enum'), list) and spec['enum']:
        return spec['enum'][0]
    for word in ('const', 'default'):
        if word in spec:
            return spec[word]
    kinds = _km_kinds(spec)
    if 'integer' in kinds or 'number' in kinds:
        return spec['minimum'] if isinstance(spec.get('minimum'), (int, float)) else 1
    if 'boolean' in kinds:
        return False
    return 'question'[:spec.get('maxLength') or 8] if 'string' in kinds else None

def _km_says(node: Any, text: str) -> bool:
    if isinstance(node, dict):
        return any((_km_says(v, text) for v in node.values()))
    if isinstance(node, list):
        return any((_km_says(v, text) for v in node))
    return node == text

class KM_Item:

    def __init__(self, name: str, shelf: str, qty: int, musts: list[str]):
        self.name = name
        self.shelf = shelf
        self.qty = qty
        self.musts = musts
        self.told: list[str] = []
        self.dropped: list[str] = []
        self.free: list[str] = []


class KmAsk:

    def __init__(self, problem: dict[str, Any]):
        environment = problem['environment']
        self.binding = dict(environment['binding'])
        self.view = environment['policy_view']
        self.request = str(self.view.get('query') or '')
        self.tools = [t for t in self.view.get('tools') or [] if isinstance(t, dict) and isinstance(t.get('function'), dict) and isinstance(t['function'].get('name'), str)]
        self.schemas = {t['function']['name']: t['function'].get('parameters') if isinstance(t['function'].get('parameters'), dict) else {'type': 'object', 'properties': {}} for t in self.tools}
        steps = _km_count(self.view.get('max_steps'))
        if steps is None and isinstance(self.view.get('max_steps'), float):
            steps = int(self.view['max_steps'])
        self.max_steps = steps if steps and steps > 0 else 30
        self.started = time.monotonic()
        self.step = 0
        self.finished = bool(self.view.get('finished'))
        self.broke = False
        self.no_credit = False
        self.sent_at = self.started + KM_START_SPREAD * (sum(map(ord, self.request)) % 1000) / 1000 - KM_SEND_GAP
        self.calm_at = 0.0
        self.failed = 0
        self.refused: set[int] = set()
        self.said_no = False
        self.misses = 0
        self.note_misses: dict[str, int] = {}
        self.shape_misses: dict[str, int] = {}
        self.cost = 0.0
        self.calls = 0
        self.loop_calls = 0
        self.brief: dict[str, Any] = {}
        self.roles: dict[str, str] = {}
        self.items: list[KM_Item] = []
        self.budget: Any = None
        self.msg_limit = 0
        self.msg_used = 0
        self.process: list[dict[str, Any]] = []
        self.reserve = 0
        self.gate_msgs = 0
        self.total_told: tuple[float, str] | None = None
        self.cart_said_at = -1
        self.empty_guarded = False
        self.gate_ok: set[tuple[str, str]] = set()
        self.done_log: list[str] = []
        self.done_steps: list[int] = []
        self.asked = False
        self.rows: dict[str, dict[str, Any]] = {}
        self.full: dict[str, dict[str, Any]] = {}
        self.seen_order: list[str] = []
        self.heard: set[str] = set()
        self.notes: list[str] = []
        self.version = 0
        self.cart_touched = False
        self.cart_at = -1
        self.cart_seen_at = -1
        self.cart_view: Any = None
        self.note_named = False
        self.cart_lines: dict[str, int] = {}
        self.checked: set[str] = set()
        self.audited = False
        self.offer_seen: dict[str, int] = {}
        self.gone: dict[str, int] = {}
        self.unavailable: set[str] = set()
        self.sold_lines: set[str] = set()
        self.note_sold = False
        self.held = 0
        self.id_args: set[tuple[str, str]] = set()
        self.cart_said = ''
        self.refused_at = -1
        self.leads: list[str] = []
        self.refuse_blocks = 0
        self.pushed = False
        self.built: list[str] = []
        self.dropped: set[str] = set()
        self.late_held = False
        self.lead_items: dict[str, list[str]] = {}
        self.verdicts: dict[str, bool] = {}
        self.confirmed: str | None = None
        self.completed = False
        self.link_tried: set[str] = set()
        self.lane_misses: dict[int, int] = {}
        self.adopted: dict[str, int] = {}
        self.capped: set[tuple[str, float]] = set()
        self.factless: set[tuple[str, str]] = set()
        self.trail_room: int | None = None
        self.store_lock, self.model_lock, self.pace_lock = (threading.RLock(), threading.Lock(), threading.Lock())
        self.local = threading.local()
        self.trail_keep = 0
        self.id_key: str | None = None
        self.facts_from: dict[str, bool] = {}
        self.queued: list[str] = []
        self.buys = 0
        self.recent: list[str] = []
        self.chat: list[dict[str, Any]] = []
        self.opened: set[str] = set()
        self.views: dict[str, set[str]] = {}
        self.fit_cached: tuple[Any, dict[str, Any]] | None = None
        self.owners_seen: dict[tuple[str, int], int] = {}
        self.refs: list[tuple[int, str]] = []
        self.ref_values: dict[str, str] = {}
        self.anchor_done = False
        self.trails = 0
        self.trail_blocks = 0
        self.compare_ok = 0
        self.compare_bad = 0
        self.tool_keys: dict[str, set[str]] = {}
        self.view_keys: dict[str, tuple[int, set[str]]] = {}
        self.read_cache: dict[str, tuple[int, int, str]] = {}
        self.pages_read = 0
        self.shapes: dict[str, dict[str, Any] | None] = {}
        self.price_key: str | None = None
        self.stock_key: str | None = None
        self.cheaper_marks: set[str] = set()
        self.wider_held = False
        self.paged_obs: list[Any] = []
        self.plan_order: list[int] = []
        self.lanes: dict[int, list[str]] = {}
        self.lane_found: dict[int, int] = {}
        self.lane_spent: dict[int, int] = {}
        self.lane_used: dict[int, set[str]] = {}
        self.late_asked = False
        self.one_product: set[int] = set()
        self.list_asks = 0
        self.apart: dict[str, dict[int, list[str]]] = {}
        self.follow_up: list[tuple[int, list[str], bool]] = []
        self.listing = True
        self.line_holds = 0
        self.bound: list[tuple[int, int]] = []
        self.fit_holds = 0
        self.cheap_holds = 0
        self.override_held: set[str] = set()
        self.cheap_marks: set[str] = set()
        self.link_rejected: set[str] = set()
        self.unclear: list[str] = []
        self.search_again: set[int] = set()
        self.long_walked: set[tuple[str, int]] = set()
        self.long_queries: dict[str, tuple[str, int]] = {}
        self.named_items: set[int] = set()
        self.name_made: dict[str, str] = {}
        self.link_checks: dict[str, list[str]] = {}
        self.link_wrong: set[str] = set()
        self.link_next: dict[str, tuple[str, str, tuple[str, str, tuple[str, ...]]]] = {}
        self.code_carted: set[str] = set()
        self.model_removed: set[str] = set()
        self.carried_seen: dict[tuple[str, int, int], list[str]] = {}
        self.rank_seen: dict[tuple[str, int, int], int] = {}
        self.label_words: set[str] | None = None
        self.searched: list[dict[str, Any]] = []
        self.link_seen: dict[str, list[str]] = {}
        self.link_more: dict[str, tuple[str, dict[str, Any], int]] = {}
        self.ref_wanted: dict[str, bool] = {}
        self.ref_found: set[int] = set()
        self.not_pages: set[str] = set()
        self.hunts = 0
        self.env_spent = 0.0
        self.env_count = 0
        self.read_calls: dict[str, Any] = {}
        self.read_args: dict[str, tuple[str, dict[str, Any]]] = {}
        self.value_rows: set[str] = set()
        self.row_keys: set[str] = set()
        self.refuse_trailed = False
        self.hunt_stem: dict[tuple[int, tuple[str, ...]], str] = {}
        self.hunt_no_noun: set[int] = set()
        self.bare_pages: dict[str, int] = {}
        self.code_tries: list[bool] = []
        self.codes_dead = False
        self.hear_reads = 0
        self.fit_hunted = False
        self.hunt_mark = ''
        self.hunt_tried: dict[int, set[str]] = {}
        self.page_args: dict[str, str] = {}
        self.page_queries: dict[str, set[str]] = {}

    def left(self) -> int:
        return self.max_steps - self.step

    def clock(self) -> float:
        return time.monotonic() - self.started

    def model_room(self) -> float:
        return KM_TASK_SECONDS - KM_TIME_MARGIN - self.clock()

    def rushed(self) -> bool:
        pace = self.env_spent / self.env_count if self.env_count else 1.0
        return self.model_room() <= 2 * max(pace, 1.0)

    def msgs_free(self) -> int:
        return self.msg_limit - self.msg_used - max(0, self.reserve - self.gate_msgs)

    def cart_mark(self) -> str:
        return _km_dump(sorted(self.cart_lines.items()))

    def page_tools(self) -> set[str]:
        page = self.roles.get('offer') or self.roles.get('open')
        return {t for t in (page, self.roles.get('compare')) if t}

    def facts_tool(self) -> str | None:
        known = next((t for t, ok in self.facts_from.items() if ok and self.single_target(t)), None)
        if known:
            return known
        tool = self.roles.get('open')
        return tool if self.facts_from.get(tool or '') is not False and self.single_target(tool) else None

    def compare_facts(self) -> bool | None:
        return self.facts_from.get(self.roles.get('compare') or '')

    def compare_bare(self) -> bool:
        seen = self.compare_facts()
        return seen is False or (seen is None and (self.facts_from.get(self.facts_tool() or '') is True or bool(self.roles.get('offer'))))

    def gate_due(self, stage: str) -> bool:
        return any((p['when'] == stage for p in self.process)) and (stage, self.cart_mark() + f'#{self.version}') not in self.gate_ok

    def tail(self) -> int:
        talk = any((p['when'] == 'order' and p['messages'] > 0 for p in self.process))
        return 2 if talk and self.msg_used < self.msg_limit and self.gate_due('order') else 1

    def judges(self, limit: float=KM_SPEND_SOFT) -> list[str]:
        if self.cost <= limit and self.cost + KM_HEAVY_ROOM <= KM_SPEND_HARD:
            return [KM_HEAVY, KM_LIGHT]
        return [KM_LIGHT] if self.cost <= KM_SPEND_HARD else []

    def think(self, messages: list[dict[str, Any]], models: list[str], max_tokens: int, tools: list[dict[str, Any]] | None=None) -> dict[str, Any] | None:
        for model in models:
            if self.calls >= KM_ALL_CALLS or self.no_credit:
                return None
            if self.cost >= KM_SPEND_LAST:
                return None
            rest = max(0.0, self.calm_at - time.monotonic())
            if self.model_room() - rest < KM_CALL_FLOOR:
                return None
            if rest:
                time.sleep(rest)
            message = self.call_model(model, messages, max_tokens, tools)
            if message is not None:
                return message
        return None

    def pace(self) -> None:
        with self.pace_lock:
            rest = self.sent_at + KM_SEND_GAP - time.monotonic()
            if rest > 0:
                time.sleep(rest)
            self.sent_at = time.monotonic()

    def call_model(self, model: str, messages: list[dict[str, Any]], max_tokens: int, tools: list[dict[str, Any]] | None) -> dict[str, Any] | None:
        if model == KM_LIGHT:
            max_tokens = max(max_tokens, HAIKU_ROOM)
        sent = _km_sendable(messages)
        if (messages is self.chat or messages is getattr(self.local, 'chat', None)) and len(sent) > 1:
            for index in (0, len(sent) - 1):
                content = sent[index].get('content')
                if isinstance(content, str) and content:
                    sent[index]['content'] = [{'type': 'text', 'text': content, 'cache_control': {'type': 'ephemeral'}}]
        body: dict[str, Any] = {'model': model, 'messages': sent, 'max_tokens': max_tokens, 'temperature': 0}
        if tools:
            body['tools'] = tools
            body['tool_choice'] = 'auto'
        if model == KM_LIGHT and HAIKU_EFFORT and (not self.__dict__.get('effort_off')):
            body['reasoning'] = {'effort': _v14_effort(self, tools), 'exclude': True}
        mark = hash(_km_dump(body))
        if mark in self.refused:
            return None
        room = self.model_room()
        spare = room - KM_RETRY_WAITS
        tries = max(1, min(KM_CALL_TRIES, int(spare // KM_CALL_TIMEOUT_MIN)))
        timeout = min(KM_CALL_TIMEOUT, spare / tries if tries > 1 else room)
        if tries < 2 and spare >= 2 * KM_CALL_FLOOR:
            timeout, tries = spare / 2, 2
        client = getattr(self.local, 'llm', None) or _km_llm
        client.timeout, client.max_retries, client.rate_limit_retry_delay = timeout, tries, KM_RATE_WAIT
        with self.model_lock:
            self.calls += 1
        self.pace()
        began = time.monotonic()
        result = client.post_verbose('/inference/chat/completions', body)
        data = result.data
        if isinstance(data, dict) and data.get('choices'):
            usage = data.get('usage') or {}
            with self.model_lock:
                self.failed = 0
                if isinstance(usage.get('cost'), (int, float)):
                    self.cost += float(usage['cost'])
            message = data['choices'][0].get('message') or {}
            if message.get('content') or message.get('tool_calls'):
                return message
            return None
        error = result.error or {}
        status, text = error.get('status'), str(error.get('body') or '')
        if isinstance(data, dict) and isinstance(data.get('error'), dict):
            status, text = _km_count(data['error'].get('code')), str(data['error'].get('message') or '')
        if 'reasoning' in body and status == 400:
            self.__dict__['effort_off'] = True
            return self.call_model(model, messages, max_tokens, tools)
        with self.model_lock:
            if _busy(status, text):
                self.calm_at = time.monotonic() + BUSY_WAITS[-1]
            elif status == 401 or (status in (402, 403) and (any((words in text.lower() for words in KM_KEY_SPENT)) or self.failed + 1 >= KM_KEY_STOP)):
                self.no_credit = True
            elif isinstance(status, int) and 400 <= status < 500 and status not in (402, 403, 408, 409, 425, 429):
                self.refused.add(mark)
            elif data is None:
                self.failed += 1
                self.calm_at = time.monotonic() + KM_FAIL_PAUSES[min(self.failed, len(KM_FAIL_PAUSES)) - 1]
        return None

    def ask_json(self, seat: str, given: str, models: list[str], max_tokens: int, cache: bool=False) -> dict[str, Any] | None:
        messages = [{'role': 'system', 'content': seat}, {'role': 'user', 'content': '<input>\n' + given + '\n</input>'}]
        marked = [{'role': 'system', 'content': [{'type': 'text', 'text': seat, 'cache_control': {'type': 'ephemeral'}}]}, messages[1]]
        for model in models:
            message = self.think(marked if cache and seat.strip() and model.startswith('anthropic/') else messages, [model], max_tokens)
            got = _km_json_obj((message or {}).get('content'))
            if got is not None:
                return got
            if self.broke or self.no_credit or self.calls >= KM_ALL_CALLS:
                return None
        return None

    def act(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        with self.store_lock:
            return self.act_now(name, args)

    def act_now(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        if V20_SAME_SEARCH:
            reused = _v20_reuse(self, name, args)
            if reused is not None:
                return reused
        payload = dict(self.binding)
        payload['step'] = self.step + 1
        payload['action'] = {'name': name, 'args': args}
        for _ in range(4):
            self.pace()
            began = time.monotonic()
            result = _km_env.post_verbose('/environment/call', payload)
            self.env_spent += time.monotonic() - began
            self.env_count += 1
            if isinstance(result.data, dict):
                data = result.data
                self.dialogue.append({'role': 'assistant', 'content': '', 'tool_call': {'name': name, 'arguments': _dump(args)}, 'environment_result': {'observation': data.get('observation'), 'finished': bool(data.get('finished')), 'step': data.get('step')}})
                self.step = data['step'] if isinstance(data.get('step'), int) else self.step + 1
                if data.get('finished'):
                    self.finished = True
                if name != self.roles.get('ask'):
                    data['observation'] = self.unspelled(name, data.get('observation'))
                seen = data.get('observation')
                self.said_no = (isinstance(seen, dict) and bool(seen.get('error'))) or _km_failed(seen)
                self.note_read(name, args, seen)
                if V20_SAME_SEARCH:
                    _v20_keep(self, name, args, seen)
                _v15_page_seen(self, name, args, seen)
                _v22_seen(_v22_view(self), name, args, seen)
                if name == self.facts_tool() and isinstance(seen, dict) and not _km_failed(seen) and self.ident(seen) and not _km_fact_block(seen):
                    self.factless.add((name, self.ident(seen)))
                if name in self.page_tools() and (not (isinstance(seen, dict) and seen.get('error'))) and not _km_failed(seen):
                    shown = _km_dump(seen)
                    for value in args.values():
                        named = [v.strip() for v in (value if isinstance(value, list) else [value]) if isinstance(v, str) and (not isinstance(value, list) or v.strip() in shown)]
                        self.opened.update(named)
                        for ident in named:
                            self.views.setdefault(ident, set()).add(name)
                return data
            error = result.error or {}
            status = error.get('status')
            body = str(error.get('body') or '')
            if status == 409:
                low = body.lower()
                if 'finish' in low or 'quarantin' in low or 'finaliz' in low:
                    self.finished = True
                    return None
                found = re.search('expected (\\d+)', body)
                if found:
                    self.step = int(found.group(1)) - 1
                    payload['step'] = self.step + 1
                    continue
                if 'reuse' in low or 'different action' in low:
                    self.step += 1
                    payload['step'] = self.step + 1
                    continue
                return None
            if status in (400, 401, 402, 403, 404, 422):
                if status == 402:
                    self.broke = True
                return None
        return None

    def unspelled(self, name: str, observation: Any) -> Any:
        views = {self.roles.get('open'), self.roles.get('offer'), self.roles.get('compare')}
        out = _km_fold_twins(_km_restore(observation, page=name in views or name != self.roles.get('search')))
        if name not in views:
            return out
        self.row_keys.update((k for ident, row in self.rows.items() if ident not in self.opened for k in row))
        known = self.row_keys
        if not known:
            return out

        def gathered(record: Any) -> Any:
            if not isinstance(record, dict) or _km_fact_block(record) or not self.ident(record, True):
                return record
            extra = {k: v for k, v in record.items() if k not in known and isinstance(v, (str, int, float)) and not isinstance(v, bool)}
            if len(extra) < KM_RECORD_FIELDS:
                return record
            return {**{k: v for k, v in record.items() if k not in extra}, 'attributes': extra}
        if isinstance(out, dict) and self.ident(out):
            return gathered(out)
        if isinstance(out, dict):
            return {k: [gathered(r) for r in v] if isinstance(v, list) else v for k, v in out.items()}
        return out

    def described(self, number: int, need: str) -> bool:
        if V14_OWN_MODEL and _v14_fit_must(need):
            return False
        if need in [m for _, m in self.refs] or need in [str(x) for x in _km_items(self.brief.get('lookups'))]:
            return False
        prop, _, value = need.partition(':')
        if not prop.strip() or len(re.findall('[a-z0-9]+', value.lower())) < 4:
            return False
        if any((self.value_seen(number, o) for o in re.split('\\s*,\\s*|\\s+or\\s+', value) if _km_value_words(o))):
            return False
        if re.search('\\b(?:listing|page|shown|other than|unlike|same as)\\b', value, re.I):
            return False
        item = self.items[number - 1]
        if any(({w for w in _km_stem(other.name) if len(w) >= 4} & _km_stem(value) for other in self.items if other is not item)):
            return False
        cat_key = self.category_key()
        keys: set[str] = set()
        read = 0
        for record in self.full.values():
            if cat_key and (not self.owns(item, str(record.get(cat_key) or ''))):
                continue
            block = _km_fact_block(record) or {}
            if block:
                read += 1
                keys |= {_km_words(k) for k in block}
        demote = read >= 3 and (not any((_km_stem(k) & _km_stem(prop) for k in keys)))
        if demote and V20_DESC_SEEN and _v20_value_seen(self, number, value):
            return False
        return demote

    def ledger(self) -> str:
        parts = []
        many = len(self.items) > 1
        for number, item in enumerate(self.items, 1):
            live = [m for m in item.musts + item.told if m not in item.dropped]
            told = [m for m in live if self.described(number, m)]
            needs = [m + (f' (the page it points at gives: {self.ref_values[m]})' if m in self.ref_values else '') for m in live if m not in told]
            head = f'item {number}: {item.name}' if many else f'item: {item.name}'
            if item.shelf:
                head += f' (store label: {item.shelf})'
            head += f', quantity {item.qty}'
            text = head + '; requirements: ' + ('; '.join(needs) if needs else 'none beyond the kind of product')
            if told:
                text += "; described in the shopper's words, which no listing attribute states (decides nothing): " + '; '.join(told)
            if item.dropped:
                text += '; dropped by the shopper, so any value of these now fits: ' + '; '.join(item.dropped)
            parts.append(text)
        brief = self.brief
        if self.budget is not None:
            scope = 'for each item' if brief.get('budget_scope') == 'each' else 'in total'
            parts.append(f"budget: at most {self.budget} {brief.get('budget_unit') or ''} {scope}".replace('  ', ' '))
            if self.__dict__.get('budget_said') and self.budget == self.__dict__['budget_said'][2]:
                parts.append(f"budget as the request states it: {self.__dict__['budget_said'][0]}; the store's prices are whole cents, so the limit above is that amount in cents")
        pick = brief.get('pick')
        if pick == 'cheapest':
            parts.append('pick: the cheapest listing that fits (lowest price)' + _v17_every(self))
        elif pick in ('most', 'least'):
            parts.append(f"pick: the {pick} {brief.get('pick_measure') or ''} among fitting listings".replace('  ', ' '))
        else:
            parts.append('pick: any listing that fits everything')
        if brief.get('in_stock_only', True) is not False:
            parts.append('in stock only')
        for wish in _km_items(brief.get('wishes')):
            parts.append(f'wish (tie-breaker only): {wish}')
        for rule in _km_items(brief.get('rules')):
            parts.append(f'rule from the request: {rule}')
        if brief.get('quiet_decline') is True:
            parts.append('if nothing fits: end without naming or suggesting any listing')
        for entry in self.process:
            when = {'choose': 'before choosing', 'order': 'at the order (KEN does it when you check out)', 'end': 'at an ending without a purchase (KEN does it then)'}[entry['when']]
            parts.append(f"step the request asks for, {when}: {entry['step']}")
        facts = self.facts_tool()
        if facts and (self.facts_from.get(facts) is True or self.roles.get('offer')):
            bare = sorted((t for t in self.page_tools() | {self.roles.get('offer') or ''} if t and self.facts_from.get(t) is False))
            pages = sorted((t for t in self.page_tools() if t != facts))
            parts.append(f'listing attributes come from {facts}' + (f"; {', '.join(bare)} show none" if bare else '') + (f"; a listing's page (what a chain of pages or a page check means) is shown by {' or '.join(pages)}" if pages else ''))
        return '\n'.join(('- ' + p for p in parts))

    def ident(self, node: Any, in_list: bool=False, depth: int=0) -> str | None:
        if not isinstance(node, dict) or len(node) < 3:
            return None
        if self.id_key and _km_id_like(node.get(self.id_key), True):
            return node[self.id_key].strip()
        nested = any((isinstance(v, dict) for v in node.values()))
        if not (in_list or depth == 0 or nested):
            return None
        found = _km_learn_id([node])
        if found and ('id' in str(found).lower() or node[found].strip() in self.rows):
            return node[found].strip()
        return None

    def learn_rows(self, node: list[Any]) -> bool:
        rows = [n for n in node if isinstance(n, dict) and len(n) >= 3]
        if not rows or len(rows) < len(node) / 2:
            return False
        if self.id_key and all((_km_id_like(r.get(self.id_key), True) for r in rows)):
            return True
        found = _km_learn_id(rows)
        if found:
            self.id_key = found
            return True
        return False

    def absorb(self, observation: Any) -> None:

        def walk(node: Any, depth: int, in_list: bool=False) -> None:
            if depth > 6:
                return
            if isinstance(node, dict):
                ident = self.ident(node, in_list, depth)
                if ident:
                    if ident not in self.rows:
                        self.seen_order.append(ident)
                        self.rows[ident] = {}
                    old = self.rows[ident]
                    flags = [(old.get(k), v) for k, v in node.items() if self.stock_key not in node or k == self.stock_key]
                    if any((was is True and now is False for was, now in flags)):
                        self.unavailable.add(ident)
                    elif any((was is False and now is True for was, now in flags)):
                        self.unavailable.discard(ident)
                    self.rows[ident].update(node)
                    if self.__dict__.get('budget_said'):
                        _dollar_check(self, ident)
                    if _km_fact_block(node):
                        self.full[ident] = dict(self.rows[ident])
                    elif ident in self.full:
                        self.full[ident].update(node)
                    return
                for value in node.values():
                    walk(value, depth + 1)
            elif isinstance(node, list):
                rows = self.learn_rows(node)
                for value in node:
                    walk(value, depth + 1, rows)
        walk(observation, 0)

    def labels(self) -> set[str]:
        found: set[str] = set()

        def walk(schema: Any, depth: int) -> None:
            if depth > 6 or not isinstance(schema, dict):
                return
            for option in schema.get('enum') or []:
                if isinstance(option, str):
                    found.add(option.strip().lower())
            for value in schema.values():
                if isinstance(value, dict):
                    walk(value, depth + 1)
        for schema in self.schemas.values():
            walk(schema, 0)
        return found

    def category_key(self) -> str | None:
        counts: dict[str, set[str]] = {}
        present: dict[str, int] = {}
        for row in self.rows.values():
            for key, value in row.items():
                if isinstance(value, str) and 0 < len(value) <= 40 and (not re.search('\\d{3}', value)):
                    counts.setdefault(key, set()).add(value)
                    present[key] = present.get(key, 0) + 1
        total = max(1, len(self.rows))
        known = self.labels()
        best = None
        for key, values in counts.items():
            if present[key] < 0.8 * total or len(values) > 40:
                continue
            listed = sum((1 for v in values if v.strip().lower() in known)) / len(values)
            mean = sum((len(v) for v in values)) / len(values)
            score = (-listed, len(values), -present[key], -mean)
            if best is None or score < best[0]:
                best = (score, key)
        return best[1] if best else None

    def key_table(self) -> list[tuple[str, str, int, list[str]]]:
        cat_key = self.category_key()
        groups: dict[str, dict[str, Any]] = {}
        self.key_spread: dict[tuple[str, str], tuple[int, int]] = {}
        for ident in self.seen_order:
            record = self.full.get(ident)
            if not record:
                continue
            block = _km_fact_block(record) or {}
            label = str(record.get(cat_key) or 'listings') if cat_key else 'listings'
            group = groups.setdefault(label, {'n': 0, 'keys': {}})
            group['n'] += 1
            done: set[str] = set()
            for key, value in block.items():
                name = _km_words(key)
                if not name or name in done:
                    continue
                done.add(name)
                slot = group['keys'].setdefault(name, {'n': 0, 'values': [], 'per': {}, 'plain': {}})
                slot['n'] += 1
                text = str(value).strip().lower()
                slot['per'][ident] = text
                slot['plain'][ident] = _km_FIRST_SPELLING.get(str(value).strip(), text).strip().lower()
                if text not in slot['values']:
                    slot['values'].append(text)
        wanted = [(_km_words(item.shelf or ''), _km_words(item.name), {w for w in _km_stem(item.shelf or '') | _km_stem(item.name) if len(w) >= 4}) for item in self.items]
        matched = {label for label in groups if any((_km_words(label) in (shelf, name) or {w for w in _km_stem(label) if len(w) >= 4} & long for shelf, name, long in wanted)) or self.owner_of(label)}
        if matched:
            groups = {label: group for label, group in groups.items() if label in matched}
        table = []
        for label, group in sorted(groups.items(), key=lambda kv: -kv[1]['n']):
            kept: list[tuple[str, dict[str, Any]]] = []
            for name, slot in sorted(group['keys'].items(), key=lambda kv: (-kv[1]['n'], len(kv[0]))):
                values = list(slot['plain'].values())
                if not values:
                    continue
                mean = sum((len(v) for v in values)) / len(values)
                if mean > 40 or sum((1 for v in values if ' / ' in v)) * 2 >= len(values):
                    continue
                recur = sum((len(set(re.findall('[a-z]{3,}', v)) & set(re.findall('[a-z]{3,}', ' '.join((o for o in values if o is not v))))) > 0 for v in values))
                if len(values) >= 4 and len(set(values)) == len(values) and (mean > 12) and (recur * 2 < len(values)):
                    continue
                twin = next((spec for other, spec in kept if self.twins(other, spec, name, slot)), None)
                if twin is not None:
                    for ident, text in slot['per'].items():
                        twin['per'].setdefault(ident, text)
                        twin['plain'].setdefault(ident, slot['plain'][ident])
                        if text not in twin['values']:
                            twin['values'].append(text)
                    twin['n'] = len(twin['per'])
                    continue
                kept.append((name, slot))
            kept.sort(key=lambda kv: -kv[1]['n'])
            for name, slot in kept[:KM_TABLE_KEYS]:
                table.append((label, name, slot['n'], [v[:40] for v in slot['values'][:4]]))
                self.key_spread[(label, name)] = (group['n'], len(set(slot['plain'].values())))
        return table

    def not_stated(self, label: str, name: str, values: list[str]) -> str:
        number = self.owner_of(label)
        if not number:
            return ''
        for must in self.items[number - 1].musts:
            prop, _, value = must.partition(':')
            if re.search('\\b(?:not|no|other than|unlike|at most|at least|under|over|below|above|less|more|between|within|up to|or)\\b', value, re.I):
                continue
            words = set(re.findall('[a-z0-9]{3,}', value.lower()))
            shown = set(re.findall('[a-z0-9]{3,}', ' '.join(values).lower()))
            if prop.strip() and _km_words(prop) != name and _km_stem(prop) & _km_stem(name) and words and (not words <= shown):
                return f' [not the stated {prop.strip()}: another property]'
        return ''

    @staticmethod
    def twins(name: str, spec: dict[str, Any], other: str, slot: dict[str, Any]) -> bool:
        a, b = (set(name.split()), set(other.split()))
        if not a or not b or (not a & b):
            return False

        def agree(x: str, y: str) -> bool:
            wx, wy = (re.findall('[a-z0-9]+', x.lower()), re.findall('[a-z0-9]+', y.lower()))
            short, long = (wx, wy) if len(wx) <= len(wy) else (wy, wx)
            return x == y or (bool(short) and set(short) <= set(long) and (len(long) <= 2 * len(short) + 2))
        both = [i for i in spec['plain'] if i in slot['plain'] and spec['plain'][i].strip() and slot['plain'][i].strip()]
        same = sum((1 for i in both if agree(spec['plain'][i], slot['plain'][i])))
        if not (a <= b or b <= a):
            return len(both) >= 2 and same == len(both)
        if both:
            return same * 2 > len(both)
        return bool((set(spec['values']) & set(slot['values'])) - {''})

    def item_groups(self) -> list[list[str]]:
        cat_key = self.category_key()
        groups: dict[str, list[str]] = {}
        for ident in self.seen_order:
            label = str(self.rows[ident].get(cat_key) or '') if cat_key else ''
            groups.setdefault(label, []).append(ident)
        wanted = [(_km_words(item.shelf or ''), _km_words(item.name), {w for w in _km_stem(item.shelf or '') | _km_stem(item.name) if len(w) >= 4}) for item in self.items]
        matched = [ids for label, ids in groups.items() if any((_km_words(label) in (shelf, name) or {w for w in _km_stem(label) if len(w) >= 4} & long for shelf, name, long in wanted)) or self.owner_of(label)]
        pool = matched or list(groups.values())
        return sorted(pool, key=lambda ids: -len(ids))[:max(1, len(self.items))]

    def single_target(self, tool: str | None) -> str | None:
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _km_kinds(v) and ('enum' not in v)]
        target = next((k for k in schema.get('required') or [] if k in texts), None) or (texts[0] if len(texts) == 1 else None)
        if not tool or not target or any((k != target for k in schema.get('required') or [])):
            return None
        return target

    def price_of(self, ident: str) -> float | None:
        value = (self.rows.get(ident) or {}).get(self.price_key) if self.price_key else None
        if isinstance(value, dict):
            value = next((v for v in value.values() if isinstance(v, (int, float)) and (not isinstance(v, bool))), None)
        if isinstance(value, str):
            figure = re.fullmatch('\\s*[^\\d\\s]{0,3}\\s?(\\d[\\d,]*(?:\\.\\d+)?)\\s*[A-Za-z]{0,6}\\.?\\s*', value)
            value = float(figure.group(1).replace(',', '')) if figure else None
        return float(value) if isinstance(value, (int, float)) and (not isinstance(value, bool)) else None

    def buyable(self, ident: str) -> bool:
        if self.sold_out(ident):
            return False
        value = (self.rows.get(ident) or {}).get(self.stock_key) if self.stock_key else None
        if isinstance(value, str) and re.search(KM_STOCK_OUT, value.strip(), re.I):
            return False
        return not (value is False or (isinstance(value, (int, float)) and (not isinstance(value, bool)) and (value <= 0)))

    def records_in(self, observation: Any) -> list[tuple[str, dict[str, Any]]]:
        if isinstance(observation, dict):
            ident = self.ident(observation)
            if ident:
                return [(ident, observation)]
            found: list[tuple[str, dict[str, Any]]] = []
            for value in observation.values():
                if isinstance(value, list):
                    found += [(i, r) for r in value if isinstance(r, dict) for i in [self.ident(r, True)] if i]
                elif isinstance(value, dict):
                    inner = self.ident(value, False, 1)
                    found += [(inner, value)] if inner else [(i, r) for v in value.values() if isinstance(v, list) for r in v if isinstance(r, dict) for i in [self.ident(r, True)] if i]
            return found
        if isinstance(observation, list):
            return [(i, r) for r in observation if isinstance(r, dict) for i in [self.ident(r, True)] if i]
        return []

    def note_view(self, name: str, observation: Any) -> None:
        for ident, record in self.records_in(observation):
            keys = set(record)
            self.tool_keys.setdefault(name, set()).update(keys)
            version, have = self.view_keys.get(ident, (-1, set()))
            self.view_keys[ident] = (self.version, (have if version == self.version else set()) | keys)

    def read_shape(self, name: str, observation: Any) -> dict[str, Any] | None:
        if name in self.shapes:
            return self.shapes[name]
        if not isinstance(observation, dict):
            return None
        lists = [k for k, v in observation.items() if isinstance(v, list) and len(v) >= 2 and all((isinstance(r, dict) for r in v))]
        if not lists:
            return None
        sample = {k: v[:3] if k in lists else v for k, v in observation.items()}
        seat_input = 'TOOL: ' + name + ' | parameters: ' + _km_dump(self.schemas.get(name) or {}) + '\n\nRESULT (first rows only):\n' + _km_dump(_km_clip(sample, KM_SAMPLE_VALUE_CHARS))[:KM_SAMPLE_CHARS]
        got = self.ask_json(KM_SHAPE, seat_input, [KM_LIGHT, KM_HEAVY], KM_SHAPE_TOKENS) or {}
        rows = got.get('rows') if got.get('rows') in lists else None
        if not rows:
            self.shape_misses[name] = self.shape_misses.get(name, 0) + 1
            if self.shape_misses[name] >= 2:
                self.shapes[name] = None
            return None
        first = observation[rows][0]
        props = (self.schemas.get(name) or {}).get('properties') or {}

        def named(key: Any, where: dict[str, Any]) -> str | None:
            return key if isinstance(key, str) and key in where else None
        shape = {'rows': rows, 'count': named(got.get('count'), observation), 'next': named(got.get('next'), observation), 'next_arg': named(got.get('next_arg'), props),
            'price': named(got.get('price'), first), 'stock': named(got.get('stock'), first)}
        _v15_page_arg(shape, observation, props)
        if shape['count'] and (isinstance(observation[shape['count']], bool) or not isinstance(observation[shape['count']], int)):
            shape['count'] = None
        self.shapes[name] = shape
        self.price_key = self.price_key or shape['price']
        self.stock_key = self.stock_key or shape['stock']
        return shape

    def paging(self, name: str, observation: Any) -> tuple[int, int, str, Any] | None:
        shape = self.read_shape(name, observation)
        if not shape or not shape['count'] or (not shape['next']) or (not shape['next_arg']) or (not isinstance(observation, dict)):
            return None
        rows, count, value = (observation.get(shape['rows']), observation.get(shape['count']), observation.get(shape['next']))
        if not isinstance(rows, list) or not rows or isinstance(count, bool) or (not isinstance(count, int)):
            return None
        if value is not None and (isinstance(value, bool) or not isinstance(value, (str, int))):
            return None
        if V15_PAGE_TYPE and isinstance(value, int) and (not isinstance(value, bool)):
            _v15_page_arg(shape, observation, ((self.__dict__.get('schemas') or {}).get(name) or {}).get('properties') or {})
        if V15_PAGE_GUARD and shape.get('v15_stuck'):
            value = None
        return (count, len(rows), shape['next_arg'], value)

    def note_facts(self, tool: str, shown: bool) -> None:
        if shown:
            self.facts_from[tool] = True
        elif self.facts_from.get(tool) is not True:
            self.bare_pages[tool] = self.bare_pages.get(tool, 0) + 1
            if self.bare_pages[tool] >= 2:
                self.facts_from[tool] = False

    def lists_things(self, tool: str) -> bool:
        target = self.single_target(tool) or ''
        return bool(re.search(KM_SHELF_ARG, _km_snake(target), re.I) or re.search(KM_QUERY_WORDS, _km_snake(target), re.I)) or tool in self.shapes

    def fill_facts(self, ids: list[str], keep: int) -> list[str]:
        tool = self.facts_tool()
        target = self.single_target(tool)
        if (not tool or not target) and self.compare_facts() is not True:
            return []
        texts = []
        wanted = [i for i in ids if i in self.rows and i not in self.full and (not self.sold_out(i))]
        side = self.roles.get('compare')
        many = self.compare_target()
        unread: list[str] = []
        while side and many and self.compare_facts() is True and len(wanted) >= 2 and self.left() > keep and not self.finished and not self.rushed():
            room = self.compare_room()
            batch, wanted = (wanted[:room], wanted[room:])
            faults_side: list[str] = []
            args_side = _km_shape({many: batch}, self.schemas.get(side), 'args', faults_side)
            if faults_side:
                wanted = batch + wanted
                break
            reply = self.act(side, args_side)
            if reply is None:
                wanted = batch + wanted
                break
            seen = reply.get('observation')
            self.observe(side, seen)
            self.note_view(side, seen)
            rows = self.records_in(seen)
            for ident, record in rows:
                texts.append(f'{ident}: ' + self.show(record)[:1500])
            if rows:
                self.compare_ok = max(self.compare_ok, len(rows))
                unread += [i for i in batch if i not in self.full]
                continue
            self.compare_bad = min(self.compare_bad or 999, len(batch))
            wanted = batch + wanted
            if self.compare_room() >= len(batch):
                break
        if not tool or not target:
            return texts
        for ident in unread + wanted:
            if self.left() <= keep or self.finished or self.facts_from.get(tool) is False or self.rushed():
                break
            if (tool, ident) in self.factless:
                continue
            faults: list[str] = []
            args = _km_shape({target: ident}, self.schemas.get(tool), 'args', faults)
            if faults:
                break
            reply = self.act(tool, args)
            if reply is None:
                break
            seen = reply.get('observation')
            self.observe(tool, seen)
            self.note_view(tool, seen)
            if isinstance(seen, dict) and self.ident(seen):
                self.note_facts(tool, bool(_km_fact_block(seen)))
            texts.append(f'{ident}: ' + self.show(seen)[:1500])
        return texts

    def cap_template(self) -> tuple[str, dict[str, Any], str, str] | None:
        for tool, schema in self.schemas.items():
            props = (schema or {}).get('properties') or {}
            caps = self.cap_keys(tool) or self.unnamed_cap(tool)
            shelves = self.shelf_args(tool)
            if len(caps) != 1 or len(shelves) != 1:
                continue
            learned = [(dict(mode), held) for (key, mode), held in self.cap_modes(tool).items() if key == caps[0]]
            options_args = [k for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and len(v['enum']) >= 2]
            single = len(options_args) == 1 and options_args[0] in ((schema or {}).get('required') or [])
            base: dict[str, Any] = {}
            for key, spec in props.items():
                options = spec.get('enum') if isinstance(spec, dict) else None
                if not isinstance(options, list) or len(options) < 2:
                    continue
                pick = next((mode[key] for mode, held in learned if held and key in mode), None)
                if pick is None:
                    pick = next((a[key] for a in reversed(self.searched) if shelves[0] in a and key in a and not any(k != shelves[0] and not (isinstance(props.get(k), dict) and 'enum' in props[k])
                        and isinstance(v, str) and v.strip() and re.search(KM_QUERY_WORDS, _km_snake(k), re.I) for k, v in a.items())), None)
                    named = [o for o in options if isinstance(o, str) and re.search(KM_LIST_MODE, o, re.I)]
                    worded = {a[key] for a in self.searched if key in a and any(isinstance(v, str) and v.strip() and re.search(KM_QUERY_WORDS, _km_snake(k), re.I) for k, v in a.items())}
                    unworded = [o for o in options if o not in worded]
                    pick = pick if pick is not None else named[0] if len(named) == 1 else unworded[0] if single and worded and len(unworded) == 1 else None
                spoiled = {mode[key] for mode, held in learned if not held and key in mode} if single else set()
                if spoiled and (pick is None or pick in spoiled):
                    rest = [o for o in options if o not in spoiled]
                    pick = rest[0] if len(rest) == 1 else None
                if pick is None:
                    return None
                base[key] = pick
            proof = self.__dict__.get('shelf_modes', {}).get((tool, shelves[0]))
            if proof is not None and (not any((all((base.get(k) == v for k, v in mode.items())) for mode in proof))):
                return None
            return (tool, base, shelves[0], caps[0])
        return None

    def unnamed_cap(self, tool: str) -> list[str]:
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        numbers = [k for k, v in props.items() if isinstance(v, dict) and {'integer', 'number'} & set(_km_kinds(v)) and not re.search(KM_CAP_NOT, k, re.I) and not re.search(KM_CAP_LOW, _km_snake(k), re.I)]
        return numbers if len(numbers) == 1 and tool == self.roles.get('search') else []

    def shelf_args(self, tool: str) -> list[str]:
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        free = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _km_kinds(v) and 'enum' not in v]
        named = [k for k in free if re.search(KM_SHELF_ARG, _km_snake(k), re.I)]
        if named:
            return named
        cat_key = self.category_key()
        proven: list[str] = []
        modes: dict[str, list[dict[str, Any]]] = {}
        for key in free if cat_key else []:
            held = clash = False
            for mark, (name, args) in self.read_args.items():
                value = args.get(key)
                if name != tool or not isinstance(value, str) or not value.strip():
                    continue
                rows = self.records_in(self.read_calls.get(mark))
                labels = {_km_words(str(row.get(cat_key) or '')) for _, row in rows}
                if not labels:
                    continue
                if labels == {_km_words(value)}:
                    if len(rows) >= 2 and (not any((isinstance(args.get(other), str) and args[other].strip() for other in free if other != key))):
                        held = True
                        modes.setdefault(key, []).append({k: v for k, v in args.items() if isinstance(props.get(k), dict) and isinstance(props[k].get('enum'), list)})
                else:
                    clash = True
            if held and not clash:
                proven.append(key)
        if len(proven) != 1:
            return []
        self.__dict__.setdefault('shelf_modes', {})[(tool, proven[0])] = modes.get(proven[0], [])
        return proven

    def cap_keys(self, tool: str) -> list[str]:
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        numbers = [k for k, v in props.items() if isinstance(v, dict) and {'integer', 'number'} & set(_km_kinds(v)) and not re.search(KM_CAP_NOT, k, re.I) and not re.search(KM_CAP_LOW, _km_snake(k), re.I)]
        held = {key for (key, _), ok in self.cap_modes(tool).items() if ok}
        named = [k for k in numbers if re.search(KM_CAP_ARG, _km_snake(k), re.I)]
        priced = [k for k in numbers if re.search(KM_CAP_PRICED, _km_snake(k), re.I)]
        for group in ([k for k in numbers if k in held], [k for k in named if k in priced], priced, named):
            if group:
                return group
        return []

    def cap_modes(self, tool: str) -> dict[tuple[str, tuple[tuple[str, Any], ...]], bool]:
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        cat_key = self.category_key()
        out: dict[tuple[str, tuple[tuple[str, Any], ...]], bool] = {}
        prices: dict[str, list[float]] = {}
        for ident, row in self.rows.items():
            price = self.price_of(ident)
            if price is not None:
                prices.setdefault(str(row.get(cat_key) or '').strip().lower() if cat_key else '', []).append(price)
        for mark, (name, args) in self.read_args.items():
            if name != tool:
                continue
            rows = [i for i, _ in self.records_in(self.read_calls.get(mark))]
            shown = [self.price_of(i) for i in rows]
            if not rows or None in shown:
                continue
            mode = tuple(sorted(((k, v) for k, v in args.items() if isinstance(props.get(k), dict) and isinstance(props[k].get('enum'), list) and isinstance(v, (str, int, float)))))
            labels = {str((self.rows.get(i) or {}).get(cat_key) or '').strip().lower() for i in rows} if cat_key else set()
            for key, value in args.items():
                if key not in props or isinstance(value, bool) or not isinstance(value, (int, float)):
                    continue
                pool = [p for label in labels for p in prices.get(label, [])]
                if max(shown) > value:
                    out[(key, mode)] = False
                elif out.get((key, mode)) is not False and pool and (sum((p <= value for p in pool)) / len(pool)) ** len(rows) < KM_CAP_CHANCE:
                    out[(key, mode)] = True
        return out

    def read_on(self, tool: str, args: dict[str, Any], page: tuple[int, int, str, Any], keep: int) -> list[Any]:
        read, value = ([], page[3])
        while value is not None and self.left() > keep and not self.finished and not self.rushed():
            faults: list[str] = []
            call = _km_shape({**args, page[2]: value}, self.schemas.get(tool), 'args', faults)
            more = None if faults else self.act(tool, call)
            if more is None:
                break
            seen = more.get('observation')
            self.observe(tool, seen)
            read.append(seen)
            after = self.paging(tool, seen)
            value = after[3] if after else None
        return read

    def title_key(self) -> str | None:
        cat_key = self.category_key()
        totals: dict[str, list[Any]] = {}
        for row in self.rows.values():
            for key, value in row.items():
                if key != cat_key and isinstance(value, str) and len(value) <= KM_TITLE_CHARS:
                    slot = totals.setdefault(key, [0, 0, 0, set()])
                    slot[0] += len(value.split())
                    slot[1] += 1
                    slot[2] += len(value)
                    slot[3].add(value)
        kept = [(slot[2] / slot[1], key, len(slot[3])) for key, slot in totals.items() if slot[1] * 5 >= len(self.rows) * 4 and slot[0] >= slot[1] * 2 and len(slot[3]) * 2 >= slot[1]]
        most = max((distinct for _, _, distinct in kept), default=0)
        ranked = [(mean, key) for mean, key, distinct in kept if distinct * 10 >= most * 9]
        return min(ranked)[1] if ranked else None

    def call_mark(self, name: str, args: dict[str, Any]) -> str:
        props = (self.schemas.get(name) or {}).get('properties') or {}
        kept: dict[str, Any] = {}
        for key, value in sorted(args.items()):
            spec = props.get(key) if isinstance(props.get(key), dict) else {}
            first = value in (spec.get('minimum'), spec.get('default')) or (value == 1 and key == self.page_args.get(name) and spec.get('minimum') is None and spec.get('default') is None)
            if isinstance(value, int) and not isinstance(value, bool) and first:
                continue
            kept[key] = ' '.join(value.lower().split()) if isinstance(value, str) else value
        return name + _km_dump(kept)

    def note_read(self, name: str, args: dict[str, Any], seen: Any) -> None:
        if name in self.page_tools() or name in {self.roles.get(r) for r in ('ask', 'cart', 'cart_view', 'buy', 'refuse')}:
            return
        self.query_is_new(name, args)
        if isinstance(seen, (dict, list)) and not _km_failed(seen):
            self.read_calls[self.call_mark(name, args)] = seen
            self.read_args[self.call_mark(name, args)] = (name, dict(args))

    def query_is_new(self, name: str, args: dict[str, Any]) -> bool:
        mark = _km_dump({k: v for k, v in args.items() if isinstance(v, bool) or not isinstance(v, int)})
        seen = self.page_queries.setdefault(name, set())
        fresh = mark not in seen
        seen.add(mark)
        return fresh

    def observe(self, name: str, observation: Any) -> str:
        self.absorb(observation)
        _note_ranks(self, name, observation)
        lines = self.loose_lines(observation)
        if not lines:
            return ''
        meaning = self.take_note(lines)
        if meaning:
            self.queued.append(f'(seen on {name}) {meaning}')
        return meaning

    def widen(self) -> None:
        tool = self.roles.get('compare')
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        target = next((k for k, v in props.items() if isinstance(v, dict) and 'array' in _km_kinds(v)), None)
        if not tool or not target or any((k != target for k in schema.get('required') or [])) or self.compare_bare():
            self.widen_singly()
            return
        if self.left() <= 12:
            return
        cap = min(props[target].get('maxItems') if isinstance(props[target].get('maxItems'), int) else 4, self.compare_room())
        ranked = sorted(self.item_groups(), key=lambda ids: sum((1 for i in ids if i in self.full)))
        lanes = [[i for i in ids if i not in self.full] for ids in ranked]
        picks: list[str] = []
        for round_of in range(cap):
            picks += [lane[round_of] for lane in lanes if round_of < len(lane)]
        picks = picks[:cap]
        if len(picks) < 2:
            self.fill_facts(picks, 12)
            return
        faults: list[str] = []
        args = _km_shape({target: picks}, schema, 'args', faults)
        if faults:
            return
        before = len(self.full)
        reply = self.act(tool, args)
        if reply is not None:
            seen = reply.get('observation')
            self.observe(tool, seen)
            self.note_view(tool, seen)
            rows = self.records_in(seen)
            if rows:
                self.facts_from[tool] = self.facts_from.get(tool, False) or any((_km_fact_block(r) for _, r in rows))
                self.compare_ok = max(self.compare_ok, len(rows))
            else:
                self.compare_bad = min(self.compare_bad or 999, len(picks))
            if rows and self.facts_from.get(tool) is False:
                self.widen_singly()
                return
            if len(self.full) == before and len(picks) > 2 and (self.left() > 12):
                faults = []
                args = _km_shape({target: picks[:2]}, schema, 'args', faults)
                if not faults:
                    reply = self.act(tool, args)
                    if reply is not None:
                        self.observe(tool, reply.get('observation'))
                        self.compare_ok = max(self.compare_ok, len(self.records_in(reply.get('observation'))))

    def widen_singly(self) -> None:
        tool = self.facts_tool()
        target = self.single_target(tool)
        if not tool or not target:
            return
        wanted = {w for _, need in self.needs_now() for w in re.findall('[a-z0-9]{3,}', need.split(':', 1)[-1].lower())}
        each = KM_WIDEN_EACH if len(self.items) <= 2 else 4
        lanes: list[list[str]] = []
        heads: list[int] = []
        for ids in self.item_groups():
            opened = sum((1 for i in ids if i in self.full))
            pool = [i for i in ids if i not in self.full and self.buyable(i)]
            if self.brief.get('pick') == 'cheapest':
                pool.sort(key=lambda i: self.price_of(i) if self.price_of(i) is not None else float('inf'))
            pool.sort(key=lambda i: -len(wanted & set(re.findall('[a-z0-9]{3,}', _km_dump(self.rows.get(i) or {}).lower()))))
            lanes.append(pool[:max(0, each - opened)])
            heads.append(max(0, 4 - opened))
        first = [lane[k] for k in range(4) for lane, head in zip(lanes, heads) if k < min(head, len(lane))]
        more = [lane[k] for k in range(each) for lane, head in zip(lanes, heads) if head <= k < len(lane)]
        cap = max(5, 2 * len(lanes) + 2)
        read = self.fill_facts(first[:cap][:8], _v18_widen_keep(self, 22))
        self.fill_facts((first[cap:] + more)[:max(0, 10 - len(read))], _v18_widen_keep(self, 30))

    def message_args(self, text: str) -> dict[str, Any] | None:
        name = self.roles.get('ask')
        schema = self.schemas.get(name or '') or {}
        props = schema.get('properties') or {}
        required = schema.get('required') or []
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _km_kinds(v) and 'enum' not in v and 'const' not in v]
        pool = [k for k in required if k in texts] or texts
        args: dict[str, Any] = {}
        if pool:
            args[max(pool, key=lambda k: (not re.search(KM_NOT_MESSAGE, _km_snake(k), re.I), bool(re.search(KM_MESSAGE_FIELD, _km_snake(k), re.I)), props[k].get('maxLength') or 10 ** 6))] = text
        else:
            for key, spec in props.items():
                inner = next((k for k, v in (spec.get('properties') or {}).items() if isinstance(v, dict) and 'string' in _km_kinds(v)), None) if isinstance(spec, dict) else None
                if isinstance(spec, dict) and 'array' in _km_kinds(spec):
                    args[key] = [text]
                    break
                if inner:
                    args[key] = {inner: text}
                    break
        if not args:
            return None
        for key in required:
            if key not in args:
                args[key] = _km_filler(props.get(key) or {})
                if args[key] is None:
                    return None
        faults: list[str] = []
        args = _km_shape(args, schema, 'args', faults)
        return None if faults else args

    def interview(self) -> str:
        self.asked = True
        if self.msgs_free() <= 0:
            return ''
        self.widen()
        self.name_needs()
        self.__dict__['open_on'] = self.msgs_free() >= KM_OPEN_FREE
        if self.__dict__['open_on']:
            try:
                self.open_hints()
            except Exception:
                pass
        count = self.msg_limit - self.msg_used
        self.lanes = self.plan_lanes(max(count, self.list_cap()) if self.listing else count)
        self.lane_found = {n: 0 for n in self.lanes}
        self.lane_spent = {n: 0 for n in self.lanes}
        self.lane_used = {n: set() for n in self.lanes}
        self.follow_up = []
        sent: list[tuple[int, str, str]] = []
        told: list[str] = []
        if KM_HINT_FIRST and KM_STORY_HINTS_ON:
            try:
                self.merge_story_hints()
            except Exception:
                pass
        if KM_HINT_FIRST:
            sent += self.ask_hinted(told)
        if KM_KEY_LISTS and self.msg_limit > KM_SCARCE_MESSAGES:
            self.list_asks = 0
        groups = self.groups_for(self.msgs_free()) if self.listing else []
        while self.msgs_free() > 0 and (not self.finished) and (self.left() > 6) and (self.clock() < KM_QUESTION_BY):
            batch = []
            while groups and self.listing and not batch:
                batch = self.ask_group(groups.pop(0), told)
            batch = batch or self.ask_next(told)
            if not batch:
                break
            sent += batch
        chain = self.early_trail()
        found_items = sorted({n for n in self.lane_found if self.lane_found[n] > 0} | self.ref_found)
        self.ref_found -= set(found_items)
        searched = self.value_search(found_items) if found_items else ''
        told[:] = [t for t in told if not any((t.endswith(u) for u in self.unclear))]
        self.search_again -= set(found_items)
        if told:
            self.version += 1
        lines = [f'Q: {q}\nA: {a}' for _, q, a in sent]
        summary = "KEN's interviewer asked the shopper (each question used one step):\n" + '\n'.join(lines)
        summary += '\nNew firm requirements from these answers: ' + ('; '.join(told) if told else 'none')
        summary += '. Apply them to every pick (search again with the new values where needed).'
        pointed = [need for _, need in self.refs if any((need in t for t in told))]
        if pointed:
            summary += ' These take their value from another listing: ' + ' | '.join(pointed) + '. Find that listing, open its page in full, and open every listing its page refers to; the last page gives the value, and the order counts only after all of them are opened.'
        if chain:
            summary += '\n' + chain
        if searched:
            summary += '\n' + searched
        if self.queued:
            summary += '\n[notes seen meanwhile] ' + ' | '.join(self.queued)
            self.queued = []
        return summary

    def request_names(self) -> tuple[set[str], set[str]]:
        text = self.request
        starts: set[str] = set()
        mid: set[str] = set()
        for sentence in re.split('(?<=[.!?])\\s+', text):
            words = re.findall("[A-Za-z][A-Za-z'-]*", sentence)
            if words:
                starts.add(words[0])
            mid |= {w[:-2] if w.endswith("'s") else w for w in words[1:] if w[0].isupper()}
        names: set[str] = set()
        for word in re.findall("\\b([A-Z][A-Za-z-]+)'s\\b", text):
            if word + "'s" not in starts or word in mid:
                names.add(word.lower())
        for pattern in ('\\b(?:seller|shop|store|storefront|brand|maker)\\s+(?:the\\s+|of\\s+)?([A-Z][A-Za-z-]+)', '\\bfrom\\s+(?:the\\s+)?([A-Z][A-Za-z-]+)',
                        "\\b([A-Z][A-Za-z-]+)(?:'s)?\\s+(?:shop|store|seller|storefront)\\b", '\\b([A-Z][A-Za-z-]+)\\s+sells\\b',
                        '\\bsold\\s+by\\s+(?:the\\s+)?([A-Z][A-Za-z-]+)'):
            names |= {w.lower() for w in re.findall(pattern, text)}
        for row in list(self.rows.values())[:400]:
            for key, value in row.items():
                if isinstance(value, str) and 2 < len(value.strip()) <= 30 and re.search(KM_NAME_KEY, _km_snake(key)):
                    names.add(value.strip().lower())
        pointer_names = {w.lower() for w in re.findall('\\bthe\\s+(?:[a-z]+\\s+){0,3}([A-Z][A-Za-z-]+)', text)}
        return (names, pointer_names)

    @staticmethod
    def names_in(text: str, names: set[str]) -> bool:
        return any((re.search('\\b' + re.escape(name) + '\\b', text, re.I) for name in names))

    def open_hints(self) -> None:
        if not any((item.musts for item in self.items)) or not self.judges() or self.clock() > KM_ASK_BY - 30:
            return
        self.adopt_labels()
        table = self.key_table()
        lines = []
        for number, item in enumerate(self.items, 1):
            keys = [key for label, key, _, _ in table if self.owner_of(label) == number]
            if not keys and len(self.items) == 1:
                keys = [key for _, key, _, _ in table]
            lines.append(f'item {number}: {item.name}\n  requirements: ' + ('; '.join(item.musts) or 'none') + '\n  listing keys: ' + (', '.join(dict.fromkeys(keys)) or 'none read yet'))
        given = 'REQUEST:\n' + self.request
        if self.view.get('opening') is not None:
            given += '\n\nOPENING NOTE FROM THE STORE:\n' + json.dumps(self.view.get('opening'), default=str)[:1500]
        got = self.ask_json(KM_OPEN, given + '\n\nITEMS:\n' + '\n'.join(lines), [KM_LIGHT], KM_OPEN_TOKENS) or {}
        names, pointer_names = self.request_names()
        pointers = {need for _, need in self.refs}
        made = set(self.__dict__.get('name_made') or {})
        resolved = set(self.__dict__.get('ref_values') or {})
        picks: list[tuple[int, str, str]] = []
        for entry in _km_items(got.get('open'))[:6]:
            if not isinstance(entry, dict):
                continue
            number = _km_count(entry.get('item')) or (1 if len(self.items) == 1 else 0)
            if not number or not 1 <= number <= len(self.items):
                continue
            item = self.items[number - 1]
            text = ' '.join(str(entry.get('requirement') or '').split())
            must = next((m for m in item.musts if ' '.join(m.split()) == text), None)
            if must is None or must in made or must in resolved or re.search('\\d', must) or self.names_in(must, names) or (must in pointers and self.names_in(must, pointer_names)):
                continue
            prop = re.sub('\\s+', ' ', str(entry.get('property') or must.split(':', 1)[0])).strip(' .?').lower()
            if not prop or len(prop.split()) > 4 or re.search(KM_MONEY_LABEL, prop, re.I):
                continue
            prop = self.field_name(number, prop, table) or prop
            if all(((n, m) != (number, must) for n, m, _ in picks)):
                picks.append((number, must, prop))
        opens: dict[int, list[str]] = {}
        for number, must, prop in picks:
            self.items[number - 1].musts.remove(must)
            self.refs = [(n, need) for n, need in self.refs if not (n == number and need == must)]
            if all((_km_words(prop) != _km_words(p) for p in opens.get(number, []))):
                opens.setdefault(number, []).append(prop)
        if opens:
            self.__dict__['open_first'] = opens

    def story_hints(self) -> dict[int, list[str]]:
        known = self.__dict__.get('story_hints_read')
        if known is not None:
            return known
        self.__dict__['story_hints_read'] = {}
        lines = []
        for number, item in enumerate(self.items, 1):
            lines.append(f'{number}. {item.name}' + (f" (settled by the request: {'; '.join(item.musts)})" if item.musts else ''))
        models = self.judges()
        if not models or self.clock() > KM_ASK_BY - 30:
            return {}
        got = self.ask_json(KM_STORY_HINTS, 'ITEMS:\n' + '\n'.join(lines) + '\n\nREQUEST:\n' + self.request, models, KM_STORY_TOKENS) or {}
        table = self.key_table()
        out: dict[int, list[str]] = {}
        for hint in _km_items(got.get('hints'))[:4]:
            if not isinstance(hint, dict):
                continue
            number = _km_count(hint.get('item')) or (1 if len(self.items) == 1 else 0)
            if len(self.items) == 1:
                number = 1
            if not number or not 1 <= number <= len(self.items):
                continue
            prop = re.sub('\\s+', ' ', str(hint.get('property') or '')).strip(' .?').lower()
            if not prop or len(prop.split()) > 4 or re.search('\\b(?:price|cost|stock|delivery|shipping)\\b', prop):
                continue
            label = self.field_name(number, prop, table)
            item = self.items[number - 1]
            if any((_km_names(_km_spelled(label), _km_spelled(m.split(':', 1)[0])) for m in item.musts + item.told)):
                continue
            if label and all((_km_words(label) != _km_words(x) for x in out.get(number, []))):
                out.setdefault(number, []).append(label)
        self.__dict__['story_hints_read'] = out
        return out

    def field_name(self, number: int, prop: str, table: list[tuple[str, str, int, list[str]]]) -> str:
        want = set(_km_words(prop).split())
        keys = [key for label, key, _, _ in table if self.owner_of(label) == number]
        if not keys and len(self.items) == 1:
            keys = [key for _, key, _, _ in table]
        best, score, ties = prop, 0, 0
        for key in keys:
            have = set(_km_words(key).split())
            if have == want:
                return key
            common = len(want & have)
            value = 2 * common + 1 if common and (want <= have or have <= want) else common
            if value > score:
                best, score, ties = key, value, 1
            elif value == score and value and _km_words(key) != _km_words(best):
                ties += 1
        return best if score >= 2 and ties == 1 else prop

    def merge_story_hints(self) -> None:
        story = self.story_hints()
        if not story:
            return
        labels = dict(self.__dict__.get('hint_labels') or {})
        asked = _km_stem(' '.join((str(x) for x in _km_items(self.brief.get('ask_first')))))
        for number in range(1, len(self.items) + 1):
            current = list(labels.get(number) or [])
            opened = (self.__dict__.get('open_first') or {}).get(number) or []
            firsts = [x for x in current if _km_stem(x) and asked and _km_stem(x) <= asked]
            if opened:
                firsts = opened + [x for x in firsts if all((_km_words(x) != _km_words(o) for o in opened))]
            mine = [x for x in story.get(number) or [] if all((_km_words(x) != _km_words(y) for y in firsts))]
            rest = [x for x in current if x not in firsts and all((_km_words(x) != _km_words(y) for y in mine))]
            if firsts or mine or rest:
                labels[number] = firsts + mine + rest
        self.__dict__['hint_labels'] = labels

    def next_hint(self) -> tuple[int, str] | None:
        hints = self.__dict__.get('hint_labels') or {}
        done = self.__dict__.setdefault('hint_done', set())
        order = [n for n in self.plan_order if hints.get(n)] + [n for n in sorted(hints) if hints.get(n) and n not in self.plan_order]
        for second in (False, True):
            if second and (not (V16_PLAN_ALTS and _v16_fetch_alts(self))):
                break
            hints = self.__dict__.get('hint_labels') or {}
            alts = (self.__dict__.get('v16_alts') or {}) if V16_PLAN_ALTS else {}
            lists = {n: [x for x in hints.get(n) or [] if ((n, _km_words(x)) in alts) == second] for n in order}
            depth = max((len(v) for v in lists.values()), default=0)
            for rank in range(depth):
                for number in order:
                    labels = lists.get(number) or []
                    if rank >= len(labels):
                        continue
                    label = labels[rank]
                    key = (number, _km_words(label))
                    if key in done or self.told_about(number, label) or _km_words(label) in self.lane_used.get(number, set()):
                        continue
                    if second and _v16_alt_wait(self, number, label):
                        continue
                    return (number, label)
        return None

    def ask_hinted(self, told: list[str]) -> list[tuple[int, str, str]]:
        sent: list[tuple[int, str, str]] = []
        done = self.__dict__.setdefault('hint_done', set())
        while self.msgs_free() > 0 and (not self.finished) and (self.left() > 6) and (self.clock() < KM_QUESTION_BY):
            pick = self.next_hint()
            if pick is None:
                break
            number, label = pick
            done.add((number, _km_words(label)))
            fitted, text = self.fit_ask(number, [label] + ([] if _v18_alone(self, number, label) or (V15_ASK_FIRST and (number, _km_words(label)) in (self.__dict__.get('v15t_alone') or set())) else self.scarce_partner(number, label) or (_v16_alt_partner(self, number, label) if V16_PLAN_ALTS else [])), False)
            if not fitted:
                continue
            batch = self.send([(number, label, text)])
            if not batch:
                break
            queued = len(self.follow_up)
            self.finish_ask(number, fitted, False, batch, told)
            sent += batch
            if self.msg_limit <= KM_SCARCE_MESSAGES and len(fitted) > 1 and self.follow_up and self.follow_up[0][0] == number:
                break
            if len(fitted) == 1 and len(self.follow_up) > queued and self.follow_up[0][0] == number and self.msgs_free() > 0 and (not self.finished) and (self.left() > 6) and (self.clock() < KM_QUESTION_BY) and all((self.lane_spent.get(n, 0) for n, ls in (self.__dict__.get('hint_labels') or {}).items() if ls and n != number)) and self.fit_ask(*self.follow_up[0])[0]:
                again = self.ask_next(told)
                if not again:
                    break
                sent += again
        if V16_PLAN_ALTS:
            _v16_alt_close(self)
        return sent

    def pairs_on(self) -> bool:
        return KM_PAIR_FIRST and self.msg_limit > KM_SCARCE_MESSAGES and (not self.__dict__.get('km_pairs_off'))

    def pair_partner(self, number: int, label: str, order: list[str]) -> list[str]:
        mine = _km_spelled(label)
        stems = {w[:4] for w in re.findall('[a-z]+', label.lower()) if len(w) >= 3 and w not in KM_PAIR_GENERIC}
        used = self.lane_used.get(number, set())
        told = {w[:4] for t in self.items[number - 1].told for w in re.findall('[a-z]+', t.split(':', 1)[0].lower()) if len(w) >= 3 and w not in KM_PAIR_GENERIC}
        for other in order:
            words = _km_words(other)
            if not words or words == _km_words(label) or words in used or self.told_about(number, other) or re.search(KM_CATCH_ALL, words):
                continue
            spelled = _km_spelled(other)
            if mine and spelled and (_km_names(mine, spelled) or _km_names(spelled, mine)):
                continue
            theirs = {w[:4] for w in re.findall('[a-z]+', other.lower()) if len(w) >= 3 and w not in KM_PAIR_GENERIC}
            if stems & theirs or told & theirs:
                continue
            return [other]
        return []

    def settle_pair(self, number: int, labels: list[str], new: list[str], crowded: bool) -> None:
        used = self.lane_used.setdefault(number, set())
        lane = self.lanes.get(number) or []
        if crowded:
            self.__dict__['km_pairs_off'] = True
            self.listing = False
        if crowded and not new:
            self.follow_up.insert(0, (number, labels[:1], False))
            self.lanes[number] = [labels[1]] + [x for x in lane if _km_words(x) != _km_words(labels[1])]
            return
        hit = self.answered_label(labels, new) if new else -1
        if hit != 0:
            used.update((_km_words(label) for label in labels))
            return
        used.add(_km_words(labels[0]))
        self.lanes[number] = [labels[1]] + [x for x in lane if _km_words(x) != _km_words(labels[1])]

    def scarce_size(self) -> int:
        if V21_SCARCE_TYPED:
            return _v21_scarce_size(self)
        return KM_SCARCE_LAST if self.msgs_free() <= 1 else KM_SCARCE_FIRST

    def scarce_lists(self) -> bool:


        return KM_SCARCE_LISTS and self.msg_limit == KM_SCARCE_MESSAGES and (not self.__dict__.get('late_asked')) and (self.msgs_free() >= 2 or self.list_asks > 0)

    def scarce_partner(self, number: int, label: str) -> list[str]:
        if self.scarce_lists():
            return self.scarce_partners(number, label)
        if self.msg_limit > KM_SCARCE_MESSAGES or not self.listing or self.msgs_free() < 2 or len(self.items) != 1:
            return []
        mine = _km_spelled(label)
        stems = {w[:4] for w in re.findall('[a-z]+', label.lower()) if len(w) >= 3 and w not in KM_PAIR_GENERIC}
        used = self.lane_used.get(number, set())
        for other in self.lanes.get(number) or []:
            words = _km_words(other)
            spelled = _km_spelled(other)
            if words == _km_words(label) or words in used or self.told_about(number, other):
                continue
            if mine and spelled and (_km_names(mine, spelled) or _km_names(spelled, mine)):
                continue
            if stems & {w[:4] for w in re.findall('[a-z]+', other.lower()) if len(w) >= 3 and w not in KM_PAIR_GENERIC}:
                continue
            return [other]
        return []

    def scarce_partners(self, number: int, label: str) -> list[str]:
        if self.msg_limit > KM_SCARCE_MESSAGES or not self.listing:
            return []
        picked: list[str] = []
        mine = _km_spelled(label)
        stems = {w[:4] for w in re.findall('[a-z]+', label.lower()) if len(w) >= 3 and w not in KM_PAIR_GENERIC}
        used = self.lane_used.get(number, set())
        for other in self.lanes.get(number) or []:
            if len(picked) >= self.scarce_size() - 1:
                break
            words = _km_words(other)
            spelled = _km_spelled(other)
            if words == _km_words(label) or words in used or self.told_about(number, other) or any((words == _km_words(p) for p in picked)):
                continue
            if mine and spelled and (_km_names(mine, spelled) or _km_names(spelled, mine)):
                continue
            if stems & {w[:4] for w in re.findall('[a-z]+', other.lower()) if len(w) >= 3 and w not in KM_PAIR_GENERIC}:
                continue
            picked.append(other)
        return picked

    def late_question(self) -> str:
        if self.late_asked or not self.roles.get('ask') or self.msg_used >= self.msg_limit:
            return ''
        if self.msg_limit > KM_SCARCE_MESSAGES and any((p['when'] == 'order' and p['messages'] > 0 for p in self.process)):
            return ''
        if any((p['when'] == 'order' and _tells_total(p['step']) for p in self.process)) and self.msg_limit - self.msg_used - max(0, self.reserve - self.gate_msgs) < 1:
            return ''
        if self.left() < KM_LATE_STEPS or self.clock() > KM_LATE_BY or not self.judges():
            return ''
        self.late_asked = True
        if not self.lanes:
            self.lanes = self.plan_lanes(self.list_cap() if self.listing else 1)
            self.lane_found = {n: 0 for n in self.lanes}
            self.lane_spent = {n: 0 for n in self.lanes}
            self.lane_used = {n: set() for n in self.lanes}
        told: list[str] = []
        budget = self.budget
        batch = self.ask_next(told, KM_LATE_STEPS - 2)
        if not batch:
            return ''
        if self.budget != budget:
            told.append(f'budget now {self.budget}')
        number, question, answer = batch[0]
        if not told:
            return ''
        self.version += 1
        summary = f'KEN asked the shopper one more question before checking out (one step):\nQ: {question}\nA: {answer}\nNew firm requirements from this answer: ' + '; '.join(told) + '. The cart was not checked out: check each line against them (search again with the new values where needed), fix the cart, then check out.'
        pointed = [need for _, need in self.refs if any((need in t for t in told))]
        if pointed:
            summary += ' These take their value from another listing: ' + ' | '.join(pointed) + '. Find that listing, open its page in full, and open every listing its page refers to; the last page gives the value.'
        searched = self.value_search([number])
        return summary + ('\n' + searched if searched else '')

    def search_template(self) -> tuple[str, dict[str, Any], str] | None:
        tool = self.roles.get('search')
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _km_kinds(v) and ('enum' not in v)]
        named = [k for k in texts if re.search(KM_QUERY_WORDS, _km_snake(k), re.I)]
        for args in reversed(self.searched):
            fields = [k for k in named or texts if isinstance(args.get(k), str) and re.search('[a-z]', args[k], re.I)]
            if not named:
                labels = {str(r.get(self.category_key()) or '').strip().lower() for r in self.rows.values()} - {''} if self.category_key() else set()
                fields = [k for k in fields if len({str(a.get(k)) for a in self.searched if a.get(k)}) >= 2 and any((len(str(a.get(k)).split()) >= 2 for a in self.searched))
                    and (not any((str(a.get(k) or '').strip().lower() in labels for a in self.searched)))]
            if fields and tool:
                field = fields[0]
                keep = {k: v for k, v in args.items() if k != field and (isinstance((props.get(k) or {}).get('enum'), list) or k in (schema.get('required') or []))}
                cat_key = self.category_key()
                shelves = {_km_words(item.shelf or '') for item in self.items} | {_km_words(item.name) for item in self.items}
                shelves |= {_km_words(str(row.get(cat_key) or '')) for row in self.rows.values()} if cat_key else set()
                keep = {k: v for k, v in keep.items() if k in (schema.get('required') or []) or not isinstance(v, str) or (_km_words(v) not in shelves
                    and (not any(({w for w in _km_stem(v) if len(w) >= 4} & {w for w in _km_stem(s) if len(w) >= 4} for s in shelves if s))))}
                worded = [a for a in self.searched if isinstance(a.get(field), str) and re.search('[a-z]', a[field], re.I)]
                for k in list(keep):
                    if isinstance((props.get(k) or {}).get('enum'), list):
                        used = [_km_dump(a[k]) for a in worded if k in a]
                        if used:
                            best = max(used, key=used.count)
                            keep[k] = next((a[k] for a in worded if k in a and _km_dump(a[k]) == best))
                    options = (props.get(k) or {}).get('enum')
                    reads = [o for o in options if isinstance(o, str) and re.search(KM_QUERY_WORDS, o, re.I)] if isinstance(options, list) else []
                    if len(reads) == 1 and isinstance(keep[k], str) and re.search('categor|browse|department|shelf|aisle', keep[k], re.I):
                        keep[k] = reads[0]
                return (tool, keep, field)
        return None

    def value_words(self, number: int) -> list[tuple[str, bool]]:
        out = []
        told = self.items[number - 1].told
        for n, need in self.needs_now():
            if n == number and need in [m for _, m in self.refs] and self.ref_wanted.get(need) and need in self.ref_values:
                out.append((self.ref_values[need], True))
                continue
            if n != number or need in [m for _, m in self.refs] or ':' not in need or (V14_OWN_MODEL and _v14_fit_must(need)):
                continue
            value = need.split(':', 1)[1].strip()
            edge = re.search(KM_FLOOR, value, re.I)
            if edge:
                if need in told:
                    out.append((edge.group(1).strip(), True))
                continue
            if not value or re.search('\\b(?:not|no|other than|unlike|alongside|listing|page|shown|at most|at least|under|over|below|above|less|more|between|within|up to|or)\\b', value, re.I):
                continue
            out.append((value, need in told))
        return out

    def value_template(self) -> tuple[str, dict[str, Any], str] | None:
        plan = self.search_template()
        tool = self.roles.get('search')
        if plan or not tool:
            return plan
        schema = self.schemas.get(tool) or {}
        props = schema.get('properties') or {}
        required = schema.get('required') or []
        told = self.brief.get('search_words') if isinstance(self.brief.get('search_words'), dict) else {}
        said, fixed = (told.get('field') if isinstance(told.get('field'), str) else None, told.get('args') if isinstance(told.get('args'), dict) else {})
        named_tool = told.get('tool') if isinstance(told.get('tool'), str) and told.get('tool') in self.schemas else tool
        spec = (self.schemas.get(named_tool) or {}).get('properties') or {}
        if said in spec and 'string' in _km_kinds(spec[said]) and 'enum' not in spec[said]:
            faults: list[str] = []
            base = _km_shape({**fixed, said: 'x'}, self.schemas.get(named_tool), 'args', faults)
            if not faults:
                base.pop(said, None)
                return (named_tool, base, said)
        named = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _km_kinds(v) and 'enum' not in v and re.search(KM_QUERY_WORDS, _km_snake(k), re.I)]
        last = self.searched[-1] if self.searched else {}
        enums = {k: v['enum'] for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and len(v['enum']) >= 2}
        modes = []
        for key, options in enums.items():
            reads = [o for o in options if isinstance(o, str) and re.search(KM_QUERY_WORDS, o, re.I)]
            others = [o for o in options if o != last.get(key)]
            if len(reads) == 1:
                modes.append((key, reads[0]))
            elif key in required and len(options) == 2 and len(others) == 1:
                modes.append((key, others[0]))
        if len(named) != 1 or len(modes) > 1 or (enums and not modes):
            return None
        base = {k: last[k] for k in required if k in last and k != named[0]}
        base.update(modes)
        return (tool, base, named[0])

    def value_search(self, numbers: list[int], changed: bool=False) -> str:
        plan = self.value_template()
        held = changed and bool(self.cart_ids())
        if not plan or self.left() < self.tail() + (KM_HELD_ROOM if held else KM_VALUE_ROOM):
            return ''
        tool, base, field = plan
        seen: list[str] = []
        budget = min(8, self.left() - self.tail() - (KM_HELD_KEEP if held else KM_VALUE_KEEP))
        for number in numbers:
            pairs = self.value_words(number)
            item = self.items[number - 1]
            values = [v for v, _ in pairs]
            fresh = [v for v, told in pairs if told]
            if (not fresh and not changed) or budget <= (0 if held else 2):
                continue
            lead = [v for v in fresh if len(v.split()) == 1 or re.fullmatch(KM_AMOUNT, v, re.I)]
            values = lead + [v for v in values if v not in lead]
            stated = [i for i, v in enumerate(values) if v not in fresh]
            drop = stated[-1] if stated else 0
            tries = [values, values[:drop] + values[drop + 1:]] if len(values) > 1 else [[values[0], item.name], values] if lead else [values]
            if changed and not fresh:
                tries = [values + [item.name], values] if values else [[item.name]]
            own = [self.price_of(i) for i in self.cart_ids() if self.item_of(i) == number and self.price_of(i) is not None] if held else []
            under = min(own) if own and self.brief.get('pick') == 'cheapest' else None
            kinded = False
            whole = True
            ran = 0
            for words in tries[:2]:
                if not words:
                    continue
                faults: list[str] = []
                args = _km_shape({**base, field: ' '.join(words)}, self.schemas.get(tool), 'args', faults)
                if faults or self.finished:
                    break
                reply = self.act(tool, args)
                budget -= 1
                if reply is None:
                    break
                observation, said_no = (reply.get('observation'), self.said_no)
                self.observe(tool, observation)
                if said_no:
                    break
                ran += 1
                paged = self.value_pages(tool, args, observation, budget - 3) if self.brief.get('pick') == 'cheapest' else []
                listed = '' if paged else self.long_list(tool, args, observation)
                if listed:
                    seen.append(listed.strip()[:2400])
                budget -= len(paged)
                cat_key = self.category_key()
                found = list(dict.fromkeys([i for i, _ in self.records_in(observation)] + [i for page in paged for i, _ in self.records_in(page)]))
                kinded = kinded or any(((not cat_key) or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or '')) for i in found))
                counted = self.paging(tool, observation) if found else None
                whole = whole and (not found or (counted is not None and counted[0] <= len(found)))
                cap = self.budget if isinstance(self.budget, (int, float)) else None
                prices = [self.price_of(i) for i in found]
                if cap is not None and prices and all((p is not None and p > 10 * cap for p in prices)):
                    cap = None
                rows = [i for i in found if self.buyable(i) and (not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))) and (cap is None or (self.price_of(i) or 0) <= cap)
                    and (under is None or (self.price_of(i) or 0) < under)]
                if self.brief.get('pick') == 'cheapest':
                    rows.sort(key=lambda i: self.price_of(i) if self.price_of(i) is not None else float('inf'))
                home = self.home_label(number)
                if cat_key and home:
                    rows.sort(key=lambda i: _km_words(str((self.rows.get(i) or {}).get(cat_key) or '')) != home)
                seen.append(f'{_km_dump(args.get(field))}: ' + (', '.join(rows[:6]) or 'no row of that kind'))
                if rows:
                    opened = self.fill_facts([i for i in rows if i not in self.full][:min(3, budget)], self.tail() + (KM_HELD_KEEP - 1 if held else KM_VALUE_KEEP))
                    budget -= len(opened)
                    if opened:
                        seen.append('opened: ' + ' | '.join(opened)[:2400])
                    break
            if ran and not changed and not kinded and whole and len(fresh) == 1 and _km_value_words(fresh[0], 1) and not any((self.value_seen(number, w) for w in re.findall('[a-z0-9]+', fresh[0].lower()))):
                gone = [t for t in item.told if t.partition(':')[2].strip() == fresh[0]]
                if gone:
                    item.told = [t for t in item.told if t not in gone]
                    self.unclear += gone
                    seen.append(f'{fresh[0]!r}: no listing seen states it and its search found no listing of this kind, so the reply gave no usable value; it is not a requirement')
        if not seen:
            return ''
        return "[KEN searched each such item's requirement values together and read the first fitting-kind rows] " + '\n'.join(seen)

    def value_seen(self, number: int, value: str) -> bool:
        want = _km_value_words(value)
        if not want:
            return True
        words: set[str] = set()
        for ident in self.item_ids(number):
            stack = [self.full.get(ident) or {}, self.rows.get(ident) or {}]
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    stack += list(node.values())
                elif isinstance(node, list):
                    stack += node
                elif isinstance(node, str):
                    words |= _km_value_words(node)
        return _km_states(want, words)

    def long_list(self, name: str, args: dict[str, Any], observation: Any) -> str:
        if self.brief.get('pick') != 'cheapest' or self.finished or self.left() <= self.tail() + 6:
            return ''
        plan = self.paging(name, observation)
        if not plan:
            return ''
        count, shown, param, value = plan
        given = args.get(param)
        if value is None or count <= shown or not shown or (given not in (None, 0, 1) if isinstance(given, int) and not isinstance(given, bool) else bool(str(given or '').strip())):
            return ''
        spec = ((self.schemas.get(name) or {}).get('properties') or {}).get(param) or {}
        top = spec.get('maximum') if isinstance(spec, dict) else None
        reach = top + shown if isinstance(top, (int, float)) and not isinstance(top, bool) else None
        pages = -(-(count - shown) // shown)
        if not ((reach is not None and count > reach) or pages > max(2, self.left() - self.tail() - 8)):
            return ''
        if dict(args) not in self.searched:
            self.searched = (self.searched + [dict(args)])[-8:]
        cap = self.cap_template()
        cat_key = self.category_key()
        if not cap or not cat_key:
            return ''
        tool, base, shelf, key = cap
        if key in args:
            return ''
        owners = [self.owner_of(str(r.get(cat_key) or '')) for _, r in self.records_in(observation)]
        owners = [o for o in owners if o]
        number = max(set(owners), key=owners.count) if owners else (1 if len(self.items) == 1 else 0)
        if not number:
            return ''
        labels = [str(r.get(cat_key) or '') for r in self.rows.values() if self.owner_of(str(r.get(cat_key) or '')) == number and str(r.get(cat_key) or '').strip()]
        if not labels:
            return ''
        label = max(set(labels), key=labels.count)
        prices = [self.price_of(i) for i in self.cart_ids() if self.item_of(i) == number] + [self.price_of(i) for i in self.candidates(number)]
        prices = [p for p in prices if p is not None]
        limit = min(prices) - 1 if prices else self.budget
        if not isinstance(limit, (int, float)) or limit < 1:
            return ''
        limit = int(limit)
        mark = (_km_words(label), limit)
        self.long_queries[self.call_mark(name, {k: v for k, v in args.items() if k != param})] = (param, count)
        if mark in self.long_walked:
            return ''
        self.long_walked.add(mark)
        faults: list[str] = []
        call = _km_shape({**base, shelf: label, key: limit}, self.schemas.get(tool), 'args', faults)
        reply = None if faults else self.act(tool, call)
        if reply is None:
            return ''
        seen = reply.get('observation')
        self.observe(tool, seen)
        texts = [self.show(seen)]
        more = self.paging(tool, seen)
        for _ in range(2):
            if not more or more[0] <= _v22_walk(self) * more[1] or limit < 4 or self.left() <= self.tail() + 8 or self.finished:
                break
            limit //= 2
            call = _km_shape({**call, key: limit}, self.schemas.get(tool), 'args', faults)
            reply = None if faults else self.act(tool, call)
            if reply is None:
                break
            seen = reply.get('observation')
            self.observe(tool, seen)
            texts.append(self.show(seen))
            more = self.paging(tool, seen)
        if more and more[3] is not None and more[0] <= _v22_walk(self) * more[1]:
            texts += [self.show(page) for page in self.read_on(tool, call, more, self.tail() + 6)]
        why = 'the store lets a search page through' if reach is not None and count > reach else 'the steps left can read'
        return f"\n[KEN] That search matched {count} listings in no price order, more than {why}, so it cannot show the cheapest fit. KEN listed the item's category priced at or below {limit:g} instead (one step a page); open the rows here that may meet the requirements:\n" + '\n'.join(texts)

    def value_pages(self, tool: str, args: dict[str, Any], observation: Any, room: int) -> list[Any]:
        plan = self.paging(tool, observation)
        if not plan or room < 1:
            return []
        count, shown, param, value = plan
        pages = -(-(count - shown) // max(1, shown))
        if value is None or count <= shown or pages > min(room, _v22_walk(self)):
            return []
        out: list[Any] = []
        for _ in range(pages):
            faults: list[str] = []
            call = _km_shape({**args, param: value}, self.schemas.get(tool), 'args', faults)
            if faults or self.finished:
                break
            reply = self.act(tool, call)
            if reply is None:
                break
            seen = reply.get('observation')
            self.observe(tool, seen)
            out.append(seen)
            after = self.paging(tool, seen)
            value = after[3] if after else None
            if value is None:
                break
        return out

    def home_label(self, number: int) -> str:
        cat_key = self.category_key()
        if not cat_key:
            return ''
        item = self.items[number - 1]
        for pool in (self.full, self.rows):
            counts: dict[str, int] = {}
            for record in pool.values():
                label = str(record.get(cat_key) or '')
                if label and self.owns(item, label):
                    counts[_km_words(label)] = counts.get(_km_words(label), 0) + 1
            for name in (item.shelf, item.name):
                if _km_words(name) in counts:
                    return _km_words(name)
            if counts:
                return max(counts, key=lambda label: counts[label])
        return ''

    def groups_for(self, free: int) -> list[list[int]]:
        numbers = [n for n in self.plan_order if n in self.lanes] + [n for n in self.lanes if n not in self.plan_order]
        numbers = [n for n in numbers if self.lanes.get(n)]
        if free <= 0 or len(numbers) <= free:
            return []
        if V18_GROUP_ASK:
            return _v18_groups(self, numbers)
        return []
        out: list[list[int]] = []
        start = 0
        for slot in range(free):
            size = (len(numbers) - start + (free - slot) - 1) // (free - slot)
            out.append(numbers[start:start + size])
            start += size
        return out

    def ask_group(self, group: list[int], told: list[str], floor: int=6) -> list[tuple[int, str, str]]:
        share = self.list_now() if len(group) == 1 else 1
        parts: list[tuple[int, list[str]]] = []
        for number in group:
            left = [label for label in self.lanes.get(number) or [] if _km_words(label) not in self.lane_used.setdefault(number, set()) and (not self.told_about(number, label))]
            if left:
                parts.append((number, left[:share]))
        if not parts:
            return []
        if len(parts) == 1:
            number, labels = parts[0]
            fitted, text = self.fit_ask(number, labels, False)
            if not fitted:
                return []
            batch = self.send([(number, labels[0], text)], floor)
            if batch:
                self.finish_ask(number, fitted, False, batch, told)
            return batch
        text = ''
        while True:
            for size in range(share, 0, -1):
                pieces = [f"{', '.join(labels[:size][:-1])} or {labels[:size][-1]}" if len(labels[:size]) >= 2 else labels[0] for _, labels in parts]
                text = ', and '.join((f'what {piece} for the {self.item_said(number)}' for piece, (number, _) in zip(pieces, parts)))
                text = 'W' + text[1:].replace(' for the ', ' would you like for the ', 1) + '?'
                args = self.message_args(text)
                if args and _km_says(args, text):
                    parts = [(number, labels[:size]) for number, labels in parts]
                    break
            else:
                parts = parts[:-1]
                if not parts:
                    return []
                continue
            break
        first = parts[0][0]
        batch = self.send([(first, parts[0][1][0], text)], floor)
        if not batch:
            return []
        for number, _ in parts:
            self.lane_spent[number] = self.lane_spent.get(number, 0) + 1
        self.list_asks += 1
        had = [len(item.told) for item in self.items]
        heard = self.hear([(0, text, batch[0][2])], (KM_LIGHT, KM_HEAVY), sum((len(labels) for _, labels in parts)), tuple((l for _, ls in parts for l in ls)))
        heard.pop('free', None)
        self.take_heard(heard, told)
        answered = False
        for number, labels in parts:
            new = self.items[number - 1].told[had[number - 1]:]
            if new:
                answered = True
                self.lane_found[number] = self.lane_found.get(number, 0) + 1
                self.settle(number, labels, False, list(new), False)
        crowded = any((_km_count(x) == 1 for x in _km_items(heard.get('crowded'))))
        if crowded and not answered:
            self.listing = False
            return batch
        if not answered:
            self.lane_used.setdefault(first, set()).add(_km_words(parts[0][1][0]))
        if V18_GROUP_ASK:
            hit = next((k for k, (number, _) in enumerate(parts) if self.items[number - 1].told[had[number - 1]:]), None)
            for number, labels in parts[:hit or 0]:
                self.lane_used.setdefault(number, set()).update((_km_words(label) for label in labels))
        return batch

    def finish_ask(self, number: int, labels: list[str], shown: bool, batch: list[tuple[int, str, str]], told: list[str]) -> None:
        v16_before = (self.lane_found.get(number, 0), list(self.follow_up)) if V16_PLAN_ALTS else None
        self.lane_spent[number] = self.lane_spent.get(number, 0) + 1
        self.list_asks += 1
        had = [len(item.told) for item in self.items]
        heard = self.hear(batch, (KM_LIGHT, KM_HEAVY), len(labels), tuple(labels))
        self.km_free_heard = {_km_count(e.get('item')) or number for e in _km_items(heard.get('free')) if isinstance(e, dict)}
        if len(labels) > 1 and (_km_items(heard.get('needs')) or self.km_free_heard):
            self.km_list_taken = True
        if len(labels) > 1:
            heard.pop('free', None)
        self.take_heard(heard, told)
        new = [need for item, size in zip(self.items, had) for need in item.told[size:]]
        for n, (item, size) in enumerate(zip(self.items, had), 1):
            if len(item.told) > size:
                self.lane_found[n] = self.lane_found.get(n, 0) + 1
        crowded = any((_km_count(x) == 1 for x in _km_items(heard.get('crowded'))))
        if crowded:
            self.__dict__['v16_crowded'] = True
        _v22_reply(self, crowded, new)
        self.settle(number, labels, shown, new, crowded)
        if self.msg_limit <= KM_SCARCE_MESSAGES and len(labels) > 1 and (not crowded):
            asked = {_km_words(label) for label in labels}
            self.lane_used.setdefault(number, set()).update(asked)
            self.follow_up = [f for f in self.follow_up if f[0] != number or not {_km_words(x) for x in f[1]} & asked]
        if V16_PLAN_ALTS:
            _v16_alt_after(self, number, labels, *v16_before)

    def list_cap(self) -> int:
        return KM_LIST_SIZE if len(self.items) == 1 else KM_LIST_MIXED

    def list_now(self) -> int:
        if self.msg_limit <= KM_SCARCE_MESSAGES:
            if self.scarce_lists():
                return self.scarce_size()
            return KM_SCARCE_PAIR if len(self.items) == 1 and self.msgs_free() >= 2 else 1
        taken = _v22(self, 'shopper') == 'lists' if V22_PROFILE else self.__dict__.get('km_list_taken', False)
        if self.msg_limit - self.msg_used <= KM_LIST_FULL_LEFT and taken:
            return min(KM_LIST_SIZE, KM_PAIR_CAP) if KM_PAIR_CAP else KM_LIST_SIZE
        steps = KM_LIST_STEPS if len(self.items) == 1 else KM_LIST_STEPS_PAIR if len(self.items) == 2 else KM_LIST_STEPS_MIXED
        size = min(steps[self.list_asks], self.list_cap()) if self.list_asks < len(steps) else self.list_cap()
        if len(self.items) == 1 and self.list_asks == 0 and size < 2:
            size = 2
        if not taken and size > max(KM_LIST_STEPS):
            size = max(KM_LIST_STEPS)
        if KM_PAIR_CAP:
            size = min(size, KM_PAIR_CAP)
        return size

    def next_ask(self, lanes: dict[int, list[str]], found: dict[int, int], spent: dict[int, int], used: dict[int, set[str]]) -> tuple[int, list[str]]:
        first = {n: i for i, n in enumerate(self.plan_order)}
        scarce = self.msg_limit <= KM_SCARCE_MESSAGES and (not self.listing)
        for number in sorted(lanes, key=lambda n: (found.get(n, 0) > 0, 0 if scarce else spent.get(n, 0), first.get(n, len(first) + n))):
            left = [label for label in lanes[number] if _km_words(label) not in used[number] and (not self.told_about(number, label))]
            if left:
                if self.pairs_on() and (not self.__dict__.get('late_asked')):
                    return (number, left[:1] + self.pair_partner(number, left[0], left[1:]))
                return (number, left[:self.list_now() if self.listing and (not (KM_KEY_LISTS and self.msg_limit > KM_SCARCE_MESSAGES and self.__dict__.get('late_asked'))) else 1])
        return (0, [])

    def told_about(self, number: int, label: str) -> bool:
        mine = _km_spelled(label)
        return any((_km_names(mine, _km_spelled(t.split(':', 1)[0])) for t in self.items[number - 1].told))

    def look_alikes(self, number: int, label: str) -> list[str]:
        mine = _km_words(label)
        seen: dict[str, set[str]] = {}
        for ident in self.item_ids(number):
            for key, value in (_km_fact_block(self.full.get(ident) or {}) or {}).items():
                seen.setdefault(_km_words(key), set()).update((w for w in _km_roots(str(value)) if len(w) > 1))
        counts: dict[str, int] = {}
        for name in seen:
            for word in set(name.split()):
                counts[word] = counts.get(word, 0) + 1
        plain = {w for w in mine.split() if counts.get(w, 0) <= 2}
        scored = []
        for order, (name, values) in enumerate(seen.items()):
            if name != mine and name:
                shared = plain & set(name.split())
                common = seen.get(mine, set()) & values
                if shared or common:
                    scored.append((-(3 * len(shared) + min(len(common), 3)), order, name))
        return [name for _, _, name in sorted(scored)[:KM_LOOK_ALIKES]]

    def ask_text(self, number: int, labels: list[str], shown: bool=False) -> str:
        if len(labels) >= 2:
            return f"What {', '.join(labels[:-1])} or {labels[-1]} would you like for the {self.item_said(number)}?"
        alike = self.apart.get(labels[0], {}).get(number)
        if alike:
            return f"Apart from the {' and the '.join(alike)}, which {labels[0]} would you like for the {self.item_said(number)}?"
        return self.question(number, labels[0], self.samples(number, labels[0]) if shown else None)

    def fit_ask(self, number: int, labels: list[str], shown: bool) -> tuple[list[str], str]:
        cap = _v16_ask_cap(self)
        labels = list(labels)[:cap] if cap else labels
        for size in range(len(labels), 0, -1):
            text = self.ask_text(number, labels[:size], shown)
            args = self.message_args(text)
            if args and _km_says(args, text):
                return (labels[:size], text)
        return ([], '')

    def ask_next(self, told: list[str], floor: int=6) -> list[tuple[int, str, str]]:
        for _ in range(KM_LIST_SIZE):
            self.follow_up = [f for f in self.follow_up if not self.told_about(f[0], f[1][0])]
            if self.follow_up:
                number, labels, shown = self.follow_up.pop(0)
            else:
                number, labels = self.next_ask(self.lanes, self.lane_found, self.lane_spent, self.lane_used)
                shown = False
            if not labels:
                return []
            fitted, text = self.fit_ask(number, labels, shown)
            if not fitted and shown:
                fitted, text = self.fit_ask(number, labels, False)
            if fitted:
                break
            self.lane_used.setdefault(number, set()).add(_km_words(labels[0]))
        else:
            return []
        labels = fitted
        batch = self.send([(number, labels[0], text)], floor)
        if not batch:
            return []
        self.finish_ask(number, labels, shown, batch, told)
        return batch

    def settle(self, number: int, labels: list[str], shown: bool, new: list[str], crowded: bool) -> None:
        used = self.lane_used.setdefault(number, set())
        if len(labels) == 1:
            used.add(_km_words(labels[0]))
            if crowded and KM_PAIR_FIRST:
                self.__dict__['km_pairs_off'] = True
            if crowded and self.listing:
                self.listing = False
            if new or not crowded:
                return
            if number not in self.one_product and self.name_parts(number):
                self.one_product.add(number)
                self.follow_up.insert(0, (number, labels, shown))
                return
            if not self.apart:
                alike = self.look_alikes(number, labels[0])
                if alike:
                    self.apart.setdefault(labels[0], {})[number] = alike
                    self.follow_up.insert(0, (number, labels, False))
            return
        if KM_PAIR_FIRST and len(labels) == 2 and self.msg_limit > KM_SCARCE_MESSAGES:
            self.settle_pair(number, labels, new, crowded)
            return
        if crowded and not new:
            self.listing = False
            self.follow_up.insert(0, (number, labels[:1], False))
            return
        hit = self.answered_label(labels, new) if new else -1
        ahead = labels[hit + 1:] if hit >= 0 else labels[1:KM_LIST_FRONT][::-1] + labels[KM_LIST_FRONT:]
        used.update((_km_words(label) for label in labels[:max(hit, 0) + 1]))
        rest = [label for label in self.lanes.get(number) or [] if label not in labels]
        self.lane_misses[number] = 0 if hit >= 0 else self.lane_misses.get(number, 0) + 1
        if hit < 0 and len(labels) == 2 and len(self.items) == 1 and self.list_asks == 1:
            self.lanes[number] = labels[1:] + rest
            if number in self.__dict__.get('km_free_heard', ()) or (V21_NO_SINGLE and (not self.__dict__.get('v16_crowded'))):
                return
            used.discard(_km_words(labels[0]))
            self.follow_up.insert(0, (number, labels[:1], False))
            return
        if hit < 0 and len(labels) > 1 and number in self.__dict__.get('km_free_heard', ()):
            self.lanes[number] = labels[KM_LIST_FRONT:] + rest + labels[1:KM_LIST_FRONT]
            return
        if self.lane_misses[number] and self.lane_misses[number] % 2 == 0:
            ahead = [label for _, _, label in sorted((abs(i - (len(ahead) - 1) / 2), i, label) for i, label in enumerate(ahead))]
            self.lanes[number] = rest + ahead
        else:
            self.lanes[number] = ahead + rest

    def answered_label(self, labels: list[str], new: list[str]) -> int:
        seen: dict[str, set[str]] = {}
        for _, key, _, values in self.key_table():
            seen.setdefault(_km_words(key), set()).update((w for v in values for w in _km_roots(v)))
        hits = []
        for need in new:
            prop, _, value = need.partition(':')
            scores = [len(_km_spelled(label) & _km_spelled(prop)) for label in labels]
            if max(scores, default=0) == 0:
                scores = [len(seen.get(_km_words(label), set()) & _km_roots(value)) for label in labels]
            if max(scores, default=0) > 0:
                hits.append(scores.index(max(scores)))
        return min(hits) if hits else -1

    def lane_keys(self, number: int, table: list[tuple[str, str, int, list[str]]]) -> list[str]:
        item = self.items[number - 1]
        settled = [_km_stem(m.split(':', 1)[0]) for m in item.musts]
        rows = [(label, key, carried, len(values)) for label, key, carried, values in table if self.owner_of(label) == number]
        measured = {key: sum((1 for v in values if re.match('^\\s*[\\d.,/x -]+\\s*[a-z]{0,6}\\s*$', v))) * 2 > len(values) for _, key, _, values in table}
        if len(self.items) == 1 and (not rows):
            rows = [(label, key, carried, len(values)) for label, key, carried, values in table]
        rows.sort(key=lambda r: (-r[2], measured.get(r[1], False), -r[3]))
        every = [key for _, key, _, _ in rows if not any((_km_names(prop, _km_stem(key)) for prop in settled))]
        keys = [key for key in every if not _v18_id_key(key, table) or re.search('\\w[ _]models?\\b', key)]
        low = [key for key in keys if _low_key(key)]
        keys = [key for key in keys if key not in low]
        return [key for key in keys if not re.search(KM_CATCH_ALL, key)] + low + [key for key in keys if re.search(KM_CATCH_ALL, key)] + [key for key in every if key not in keys and key not in low]

    def adopt_labels(self) -> None:
        cat_key = self.category_key()
        if len(self.items) < 2 or not cat_key:
            return
        self.part_shelves()
        labels = {str(record.get(cat_key) or '') for record in self.full.values()} - {''}
        strays = [label for label in labels if not self.owner_of(label)]
        orphans = [n for n in range(1, len(self.items) + 1) if not any((self.owner_of(label) == n and label not in self.adopted for label in labels))]
        strays = [label for label in strays if len(orphans) == 1 and not self.foreign(_km_words(label), self.items[orphans[0] - 1])]
        if strays and len(orphans) == 1:
            self.adopted.update({label: orphans[0] for label in strays})

    def owner_of(self, label: str) -> int:
        if not label:
            return 0
        if label in self.adopted:
            return self.adopted[label]
        known = self.owners_seen.get((label, len(self.items)))
        if known is not None:
            return known
        words = _km_words(label)
        long = _km_roots(label)
        best, top = (0, 0.0)
        for number, item in enumerate(self.items, 1):
            if words == _km_words(item.shelf or ''):
                score = 3.0
            elif self.foreign(words, item):
                score = 0.0
            elif words == _km_words(item.name):
                score = 2.0
            else:
                mine = _km_roots(item.shelf or '') | _km_roots(item.name)
                score = len(long & mine) / max(1, len(long | mine))
            if score > top:
                best, top = (number, score)
        self.owners_seen[(label, len(self.items))] = best
        return best

    def owns(self, item: KM_Item, label: str) -> bool:
        return bool(label) and item in self.items and (self.owner_of(label) == self.items.index(item) + 1 or _km_words(label) == _km_words(item.shelf or ''))

    def records_of_item(self, number: int) -> int:
        cat_key = self.category_key()
        item = self.items[number - 1]
        return sum((1 for record in self.full.values() if cat_key and self.owns(item, str(record.get(cat_key) or '')) and _km_fact_block(record)))

    def plan_lanes(self, count: int) -> dict[int, list[str]]:
        self.adopt_labels()
        table = self.key_table()
        settled = []
        for number, item in enumerate(self.items, 1):
            settled.append(f'item {number}: {item.name} - settled by the request: ' + ('; '.join(item.musts) or 'nothing'))
        listing = []
        last = None
        for index, (label, name, carried, values) in enumerate(table, 1):
            if label != last:
                listing.append(f'category {label!r}:')
                last = label
            total, kinds = getattr(self, 'key_spread', {}).get((label, name), (carried, len(values)))
            listing.append(f'  {index}. {name} (carried by {carried} of {total} read listings; {kinds} different value' + ('s' if kinds != 1 else '') + '): ' + ' | '.join(values) + self.not_stated(label,
                name, values) + (' [several features in one: ask last]' if re.search(KM_CATCH_ALL, name) else ''))
        seat_input = 'REQUEST:\n' + self.request + '\n\nITEMS:\n' + '\n'.join(settled)
        first = [str(x) for x in _km_items(self.brief.get('ask_first')) if str(x).strip()]
        first += [f'item {n} ({self.items[n - 1].name}): {p}' for n, ps in sorted((self.__dict__.get('open_first') or {}).items()) for p in ps if 1 <= n <= len(self.items)]
        if first:
            seat_input += '\n\nASK FIRST (the request asks to be asked about these):\n' + '\n'.join(first)
        seat_input += '\n\nATTRIBUTE KEYS SEEN:\n' + ('\n'.join(listing) or '(no full listing records yet)')
        plan = self.ask_json(KM_PLAN.replace('COUNT', str(max(1, count))), seat_input, [KM_HEAVY, KM_LIGHT], KM_PLAN_TOKENS, cache=True) or {}
        if V16_PLAN_ALTS:
            _v16_plan_seat(self, seat_input)
        lanes: dict[int, list[str]] = {n: [] for n in range(1, len(self.items) + 1)}
        hinted: dict[int, set[str]] = {n: set() for n in lanes}
        for pick in _km_items(plan.get('ask')):
            if not isinstance(pick, dict):
                continue
            number = min(max(1, _km_count(pick.get('item') or 1) or 1), len(self.items))
            label = re.split('\\s+(?:and|or)\\s+|[/,;(]', str(pick.get('label') or ''))[0].strip().rstrip('?.')
            if V20_LABEL_KEY and label and len(label.split()) > 5:
                label = _v20_label_key(self, number, label, table) or label
            if not label or len(label.split()) > _v22_label_words(self, number, pick.get('hint')):
                continue
            if self.__dict__.get('open_on') and re.search(KM_MONEY_LABEL, label, re.I):
                own_keys = [k for lbl, k, _, _ in table if self.owner_of(lbl) == number] or ([k for _, k, _, _ in table] if len(self.items) == 1 else [])
                if all((_km_words(label) != _km_words(k) for k in own_keys)):
                    continue
            if all((_km_words(label) != _km_words(other) for other in lanes[number])):
                lanes[number].append(label)
            if str(pick.get('hint') or '').strip():
                v18_void = _v18_hint_void(self, number, pick.get('hint'))
                if not v18_void:
                    hinted[number].add(_km_words(label))
                if number not in self.plan_order and (not v18_void):
                    self.plan_order.append(number)
                if str(pick.get('hint') or '').strip().lower() in NO_NAME or v18_void:
                    self.__dict__.setdefault('hint_void', set()).add((number, _km_words(label)))
                elif V16_PLAN_ALTS:
                    _v16_alt_note(self, number, label, pick.get('hint'))
        hint_order: dict[int, list[str]] = {}
        asked_first = _km_stem(' '.join((str(x) for x in _km_items(self.brief.get('ask_first')))))
        for number in lanes:
            keys = self.lane_keys(number, table)
            read = max(1, self.records_of_item(number))
            own: dict[str, float] = {}
            for label, key, carried, _ in table:
                if self.owner_of(label) == number:
                    own[key] = max(own.get(key, 0.0), carried / read)

            def spelled(label: str) -> str:
                plain = lambda text: re.sub('our\\b', 'or', re.sub('(?<=[a-z]{3})s\\b', '', _km_words(text)))
                return next((k for k in own if plain(k) == plain(label)), label)

            def share_of(label: str) -> float:
                if _km_words(label) in own:
                    return own[_km_words(label)]
                near = [s for k, s in own.items() if _km_names(_km_stem(label), _km_stem(k)) or _km_names(_km_stem(k), _km_stem(label))]
                return max(near) if near else 0.0
            hinted[number] = {_km_words(spelled(h)) for h in hinted[number]}
            lane = []
            for pick in lanes[number]:
                if all((_km_words(spelled(pick)) != _km_words(other) for other in lane)):
                    lane.append(spelled(pick))
            for key in [k for k in keys if not re.search(KM_CATCH_ALL, k)][:KM_GUARD_KEYS]:
                if any((_km_words(key) == _km_words(other) for other in lane[:3])):
                    continue
                weak = next((i for i, other in enumerate(lane[:3]) if _km_words(other) not in hinted[number] and share_of(other) + KM_GUARD_GAP <= own.get(key, 0.0)), None)
                if weak is None and len(lane) >= 3:
                    continue
                placed = [other for other in lane if _km_words(other) != _km_words(key)]
                if weak is not None and len(self.items) > 1:
                    moved = placed[weak]
                    placed[weak] = key
                    placed.insert(min(3, len(placed)), moved)
                else:
                    placed.insert(min(len(placed), weak if weak is not None else len(placed)), key)
                if any((_km_words(x) in hinted[number] and all((_km_words(x) != _km_words(y) for y in placed[:3])) for x in lane[:3])):
                    continue
                lane = placed
            lane = self.keys_first(number, lane, table, hinted[number])
            opened = (self.__dict__.get('open_first') or {}).get(number) or []
            if opened:
                lane = opened + [x for x in lane if all((_km_words(x) != _km_words(o) for o in opened))]
            lanes[number] = lane
            void = {_km_words(spelled(w)) for n, w in self.__dict__.get('hint_void', set()) if n == number}
            usable = [x for x in lane if not re.search(KM_CATCH_ALL, _km_words(x))]
            firsts = [x for x in usable if _km_stem(x) and asked_first and _km_stem(x) <= asked_first]
            hints = [x for x in usable if x not in firsts and _km_words(x) in hinted[number] and _km_words(x) not in void]
            carried = [x for x in hints if any((_km_words(k) == _km_words(x) for k in keys))]
            hint_order[number] = firsts + carried + [x for x in hints if x not in carried]
            if opened:
                hint_order[number] = opened + [x for x in hint_order[number] if all((_km_words(x) != _km_words(o) for o in opened))]
            for key in keys:
                if all((_km_words(key) != _km_words(other) for other in lanes[number])):
                    lanes[number].append(key)
            lanes[number] = [x for x in lanes[number] if not re.search(KM_CATCH_ALL, _km_words(x))] + [x for x in lanes[number] if re.search(KM_CATCH_ALL, _km_words(x))]
        if V15_ASK_FIRST:
            _v15_ask_first_order(self, hint_order, lanes)
        if V16_TYPED_ASK:
            _v16_clue_type(self, plan)
        self.__dict__['hint_labels'] = hint_order
        return lanes

    def key_carriers(self, number: int, table: list[tuple[str, str, int, list[str]]]) -> tuple[dict[str, int], int]:
        rows = [(key, carried) for label, key, carried, _ in table if self.owner_of(label) == number]
        read = self.records_of_item(number)
        if not rows and len(self.items) == 1:
            rows = [(key, carried) for _, key, carried, _ in table]
            read = sum((1 for record in self.full.values() if _km_fact_block(record)))
        counts: dict[str, int] = {}
        for key, carried in rows:
            counts[key] = max(counts.get(key, 0), carried)
        return (counts, read)

    def keys_first(self, number: int, lane: list[str], table: list[tuple[str, str, int, list[str]]], hinted: set[str]) -> list[str]:
        counts, read = self.key_carriers(number, table)
        if not counts or read < 2:
            return lane
        floor = KM_KEY_FLOOR if read >= 5 else 1
        asked = _km_stem(' '.join((str(x) for x in _km_items(self.brief.get('ask_first')))))
        first = [x for x in lane if _km_stem(x) and _km_stem(x) <= asked]
        keyed = [x for x in lane if x not in first and max((c for k, c in counts.items() if _km_words(k) == _km_words(x) or _km_names(_km_stem(x), _km_stem(k))), default=0) >= floor]
        lead = [x for x in keyed if _km_words(x) in hinted]
        out = first + lead + [x for x in keyed if x not in lead] + [x for x in lane if x not in keyed and x not in first]
        return out

    def name_parts(self, number: int) -> list[str]:
        name = self.items[number - 1].name
        if not re.search('\\band\\b', name, re.I):
            return []
        parts = [p.strip() for p in re.split('\\s*(?:,|\\band\\b)\\s*', name, flags=re.I) if p.strip()]
        return parts if len(parts) >= 2 and all((re.search('[a-z]{3}(?<![su])s$', p, re.I) for p in parts)) else []

    def item_said(self, number: int) -> str:
        item = self.items[number - 1]
        parts = self.name_parts(number)
        if not parts:
            return item.name
        if number not in self.one_product:
            return re.sub('\\band\\b', 'or', item.name, flags=re.I)
        cat_key = self.category_key()
        rows = [row for row in self.rows.values() if not cat_key or self.owns(item, str(row.get(cat_key) or ''))]
        named = [_km_roots(' '.join((str(v) for k, v in row.items() if k != cat_key and isinstance(v, str)))) for row in rows]
        hits = {p: sum((1 for words in named if _km_roots(p.split()[-1]) & words)) for p in parts}
        return max(parts, key=lambda p: (hits[p], -parts.index(p)))

    def question(self, number: int, label: str, samples: list[str] | None=None) -> str:
        text = f'What {label} would you like for the {self.item_said(number)}'
        return text + (f', for example {samples[0]} or {samples[1]}?' if samples else '?')

    def samples(self, number: int, label: str) -> list[str]:
        want = _km_words(label)
        settled = ' '.join(self.items[number - 1].musts).lower()
        for _, name, _, values in self.key_table():
            if name == want:
                return [v for v in values if v and v not in settled and (len(v) <= 30)][:2]
        return []

    def send(self, questions: list[tuple[int, str, str]], floor: int=6) -> list[tuple[int, str, str]]:
        tool = self.roles['ask']
        sent: list[tuple[int, str, str]] = []
        for number, _, text in questions:
            if self.finished or self.left() <= floor or self.msg_used >= self.msg_limit:
                break
            args = self.message_args(text)
            if not args:
                break
            reply = self.act(tool, args)
            if reply is None:
                break
            self.msg_used += 1
            answer = reply.get('observation')
            words = _v17_reply_words(self, tool, answer) if V17_REPLY_NOTES else self.spoken(answer)
            sent.append((number, text, words))
            self.done_log.append(f'step {self.step}: message to the shopper {text!r} -> reply {words[:300]!r} (cart then: {self.cart_mark()})')
            self.done_steps.append(self.step)
            if isinstance(answer, dict) and answer.get('error'):
                break
        return sent

    def take_heard(self, heard: dict[str, Any], told: list[str]) -> None:
        many = len(self.items) > 1
        for entry in _km_items(heard.get('needs')):
            if not isinstance(entry, dict) or not str(entry.get('need') or '').strip():
                continue
            number = min(max(1, _km_count(entry.get('item')) or 1), len(self.items))
            need = str(entry['need']).strip()
            merged, replaced = _v14_merge_told(self, number, need) if V14_MERGE_NEEDS and need not in self.items[number - 1].told else ('', False)
            if merged:
                need = merged
                if replaced:
                    told.append(f'item {number}: {need}' if many else need)
            elif need not in self.items[number - 1].told:
                self.items[number - 1].told.append(need)
                told.append(f'item {number}: {need}' if many else need)
            if entry.get('points') is True and (number, need) not in self.refs:
                self.refs.append((number, need))
        for entry in _km_items(heard.get('drop')):
            if isinstance(entry, dict) and str(entry.get('property') or '').strip():
                item = self.items[min(max(1, _km_count(entry.get('item')) or 1), len(self.items)) - 1]
                gone = _km_words(str(entry['property']).split(':')[0])
                hit = [m for m in item.musts + item.told if m not in item.dropped and _km_words(m.split(':')[0]) == gone]
                item.dropped.extend(hit)
                told.extend((f'dropped {m}' for m in hit))
                if not hit:
                    told.append(f"dropped {str(entry['property']).strip()} (" + self.drop_folded(self.items.index(item) + 1, str(entry['property']).split(':')[0].strip()) + ')')
                    loose = self.dropped_by_value(self.items.index(item) + 1, str(entry['property']).split(':')[0].strip())
                    item.dropped.extend(loose)
                    told.extend((f'dropped {m}' for m in loose))
        for entry in _km_items(heard.get('free')):
            if isinstance(entry, dict) and entry.get('property'):
                number = min(max(1, _km_count(entry.get('item')) or 1), len(self.items))
                self.items[number - 1].free.append(str(entry['property']))
        if isinstance(heard.get('budget'), (int, float)) and (not isinstance(heard.get('budget'), bool)) and (heard['budget'] > 0):
            self.budget = heard['budget']

    def hear(self, sent: list[tuple[int, str, str]], models: tuple[str, ...]=(KM_HEAVY, KM_LIGHT), named: int=1, asked: tuple[str, ...]=()) -> dict[str, Any]:
        if named < 2 and self.quiet_reply(sent):
            return {}
        self.hear_reads += 1
        seat_input = 'ITEMS:\n' + '\n'.join((f'item {n}: {it.name}' for n, it in enumerate(self.items, 1)))
        seat_input += '\n\nQUESTIONS AND ANSWERS:\n' + '\n'.join((f"{i}. ({f'about item {n}' if n else 'about several items'}) Q: {q}\nA: {a}" for i, (n, q, a) in enumerate(sent, 1)))
        got = self.ask_json(KM_HEAR, seat_input, list(models), KM_HEAR_TOKENS, cache=True) or {}
        replies = [a for _, _, a in sent]
        flipped = [e for e in _km_items(got.get('needs')) if isinstance(e, dict) and _km_absent_wanted(str(e.get('need') or ''), replies)]
        if flipped and len(models) > 1:
            again = self.ask_json(KM_HEAR + '\n\n' + KM_HEAR_AGAIN, seat_input, list(models)[1:] + list(models)[:1], KM_HEAR_TOKENS)
            got = again or got
        got = _v15_fix_needs(self, got, replies)
        for entry in _km_items(got.get('needs')):
            if isinstance(entry, dict) and entry.get('points') is True and ':' in str(entry.get('need') or ''):
                prop, _, value = str(entry['need']).partition(':')
                kept = _km_relation_said(value.strip(), replies)
                if kept != value.strip():
                    entry['need'] = f'{prop.strip()}: {kept}'
            if isinstance(entry, dict) and entry.get('points') is not True and ':' in str(entry.get('need') or ''):
                prop, _, value = str(entry['need']).partition(':')
                fixed = _km_bound_said(_km_unframed(value.strip()), replies)
                if fixed != value.strip():
                    entry['need'] = f'{prop.strip()}: {fixed}'
                plain = self.plain_value(min(max(1, _km_count(entry.get('item')) or 1), len(self.items)), prop.strip(), str(entry['need']).partition(':')[2].strip())
                if plain:
                    entry['need'] = f'{prop.strip()}: {plain}'
        refused = {_km_count(x) for x in _km_items(got.get('crowded'))} & set(range(1, len(sent) + 1))
        if refused and _km_items(got.get('needs')):
            items = {sent[i - 1][0] for i in refused}
            kept = [e for e in _km_items(got.get('needs')) if isinstance(e, dict) and len(sent) > 1 and (_km_count(e.get('item')) or 1) not in items and 0 not in items]
            got['needs'] = kept
        needs = [e for e in _km_items(got.get('needs')) if isinstance(e, dict)]
        keyed = [e for e in needs if self.heard_key(str(e.get('need') or '').partition(':')[0].strip(), asked)]
        if V14_HEAR_REKEY and len(keyed) < len(needs):
            for entry in needs:
                if any((entry is k for k in keyed)):
                    continue
                taken = [str(k.get('need') or '').partition(':')[0] for k in keyed] + [str(f.get('property') or '') for f in _km_items(got.get('free')) if isinstance(f, dict)]
                label = _v14_asked_label(str(entry.get('need') or ''), asked, replies, taken)
                if label:
                    entry['need'] = label + ': ' + str(entry.get('need') or '').partition(':')[2].strip()
                    keyed.append(entry)
            keyed = [e for e in needs if any((e is k for k in keyed))]
        if len(keyed) < len(needs):
            got['needs'] = keyed
        if isinstance(got.get('budget'), (int, float)) and (not isinstance(got.get('budget'), bool)):
            got['budget'] = _note_budget(self, got['budget'], replies)
        if V20_TIE_FOLD:
            got = _v20_tie_fold(self, got, sent)
        return got

    def heard_key(self, prop: str, asked: tuple[str, ...]) -> bool:
        mine = _km_spelled(prop)
        if not mine:
            return False
        if any((_km_key_rank(prop, label) or _km_same_prop(prop, label) for label in asked if label)):
            return True
        ids = list(self.full)
        if not ids:
            return True
        carried: dict[frozenset[str], int] = {}
        for ident in ids:
            record = self.full.get(ident) or {}
            for key in {_km_spelled(k) for k in list(_km_fact_block(record) or {}) + list(record) if isinstance(k, str)} - {frozenset()}:
                carried[key] = carried.get(key, 0) + 1
        named = frozenset().union(*(_km_spelled(f'{it.name} {it.shelf or ""}') for it in self.items))
        bare = [w for w in _km_words(re.sub('\\b(?:of|the|for)\\b', ' ', prop, flags=re.I)).split() if not _km_spelled(w) <= named]
        mine = _km_spelled(' '.join(bare)) or mine
        head = _km_spelled(bare[0]) if bare else mine
        return any((key == mine or (n >= 2 and (_km_names(mine, key) or (key < mine and head <= key))) for key, n in carried.items()))

    def plain_value(self, number: int, prop: str, value: str) -> str:
        tokens = value.split()
        low = value.lower()
        if len(tokens) < 2 or re.match('(?:' + KM_BOUND + ')\\b', low) or re.match('(?:not|no|without)\\b', low):
            return ''
        plain = lambda text: ' '.join(re.findall('[a-z0-9]+', str(text).lower()))
        stated: set[str] = set()
        for ident in self.item_ids(number):
            for key, have in (_km_fact_block(self.full.get(ident) or {}) or {}).items():
                if _km_key_rank(prop, key):
                    stated |= {plain(have)} | {plain(x) for x in re.split('[,/;]', str(have))}
        stated.discard('')
        if not stated or plain(value) in stated:
            return ''
        for cut in (1, 2):
            rest = ' '.join(tokens[cut:])
            if rest and plain(rest) in stated and not any((self.value_seen(number, w) for w in re.findall('[a-z0-9]{2,}', ' '.join(tokens[:cut]).lower()))) and (not (V14_PLAIN_NUMBERS and re.search('\\d', ' '.join(tokens[:cut])))):
                return rest
        said = set().union(*(set(s.split()) for s in stated))
        for cut in (1, 2):
            rest, gone = (plain(' '.join(tokens[cut:])), set(plain(' '.join(tokens[:cut])).split()))
            if rest and not gone & said and any((set(rest.split()) <= set(s.split()) for s in stated)) and not any((self.value_seen(number, w) for w in re.findall('[a-z0-9]{2,}', ' '.join(tokens[:cut]).lower()))) and (not (V14_PLAIN_NUMBERS and re.search('\\d', ' '.join(tokens[:cut])))):
                return ' '.join(tokens[cut:])
        return ''

    @_km_soft(False)
    def quiet_reply(self, sent: list[tuple[int, str, str]]) -> bool:
        if self.hear_reads < 1:
            return False
        known: frozenset[str] = frozenset()
        for item in self.items:
            known |= _km_spelled(item.name) | _km_spelled(item.shelf or '')
            for need in item.musts + item.told:
                known |= _km_spelled(' '.join(re.findall('[A-Za-z0-9]+', need.split(':', 1)[0])))
        for label, name, _, _ in self.key_table():
            known |= _km_spelled(name) | _km_spelled(label)
        for record in self.full.values():
            for value in (_km_fact_block(record) or {}).values():
                known |= {w for w in _km_spelled(' '.join(re.findall('[A-Za-z0-9]+', str(value)))) if len(w) >= KM_QUIET_WORD}
        for _, question, answer in sent:
            asked = re.sub('\\b(?:what|which|would|you|like|for|the|please|tell|me|and|or)\\b', ' ', question, flags=re.I)
            mine = known | _km_spelled(' '.join(re.findall('[A-Za-z0-9]+', asked)))
            said = _km_spelled(' '.join(re.findall('[A-Za-z0-9]+', answer)))
            if re.search('\\d', answer) or said & mine or re.search(KM_ASK_WORDS, answer, re.I):
                return False
        return True

    def spoken(self, observation: Any) -> str:
        if isinstance(observation, str):
            return observation
        found: list[str] = []

        def walk(node: Any, depth: int) -> None:
            if depth > 4:
                return
            if isinstance(node, str) and len(node.split()) >= 2:
                found.append(node)
            elif isinstance(node, dict):
                for value in node.values():
                    walk(value, depth + 1)
            elif isinstance(node, list):
                for value in node:
                    walk(value, depth + 1)
        walk(observation, 0)
        return ' '.join(found)[:800] if found else _km_dump(observation)[:400]

    def loose_lines(self, observation: Any) -> list[str]:
        lines: list[str] = []
        if isinstance(observation, dict) and (not self.ident(observation)):
            for value in observation.values():
                if isinstance(value, str) and len(value.split()) >= 5:
                    lines.append(value)
                elif isinstance(value, list) and value and all((isinstance(v, str) for v in value)):
                    lines.extend((v for v in value if len(v.split()) >= 5))
                elif isinstance(value, dict) and (not self.ident(value, False, 1)):
                    for inner in value.values():
                        if isinstance(inner, str) and len(inner.split()) >= 6:
                            lines.append(inner)
        return [line for line in lines if line not in self.heard]

    def take_note(self, lines: list[str]) -> str:
        seat_input = 'ITEMS AND REQUIREMENTS NOW:\n' + self.ledger() + '\n\nTHE NOTE:\n' + '\n'.join(lines)
        got = self.ask_json(KM_NOTE, seat_input, [KM_LIGHT] + self.judges()[:1], KM_NOTE_TOKENS)
        note = '\n'.join(lines)
        if got is None and not (self.no_credit or self.broke) and self.note_misses.get(note, 0) < 2:
            self.note_misses[note] = self.note_misses.get(note, 0) + 1
            return ''
        self.heard.update(lines)
        got = got or {}
        gone = [str(g) for g in _km_items(got.get('gone')) if isinstance(g, (str, int))]
        self.unavailable.update((g for g in gone if g in self.rows))
        self.note_sold = bool(gone) or got.get('sold_out') is True
        self.note_named = any((g in self.rows for g in gone))
        if self.note_sold and len(lines) == 1:
            self.sold_lines.update(lines)
        if got.get('kind') not in (None, 'change'):
            return ''
        changed = []
        self.__dict__['v22_budget_before'] = self.budget
        budget = _note_budget(self, got.get('budget'), lines)
        if isinstance(budget, (int, float)) and (not isinstance(budget, bool)) and (budget > 0) and (budget != self.budget):
            lower = isinstance(self.budget, (int, float)) and budget < self.budget
            if self.__dict__.get('u1_was') is None:
                self.u1_was = self.budget
            self.budget = budget
            changed.append(f'budget now {budget}')
            if lower:
                self.search_again.update((n for n in (self.item_of(i) for i in self.over_lines()) if n))
        added: set[str] = set()
        drops = [e for e in _km_items(got.get('drop')) if isinstance(e, dict) and str(e.get('need') or '').strip()]
        adds = [e for e in _km_items(got.get('add')) if isinstance(e, dict) and str(e.get('need') or '').strip()]
        for entry in drops:
            item = self.items[min(max(1, _km_count(entry.get('item')) or 1), len(self.items)) - 1]
            target = str(entry['need']).strip()
            live = [m for m in item.musts + item.told if m not in item.dropped]
            hit = [m for m in live if m == target]
            if not hit:
                hit = [m for m in live if _km_words(m.split(':')[0]) == _km_words(target.split(':')[0])][:1]
            item.dropped.extend(hit or [target])
            number = self.items.index(item) + 1
            named = ' '.join((str(f.get('words') or '') for f in _km_items(got.get('freed')) if isinstance(f, dict) and (_km_count(f.get('item')) or 1) == number))
            folded = '' if hit else self.drop_folded(number, target.split(':')[0].strip(), named)
            loose = [] if hit else self.dropped_by_value(number, target.split(':')[0].strip())
            item.dropped.extend(loose)
            changed.extend((f'dropped {m}' for m in loose))
            if self.brief.get('pick') == 'cheapest':
                self.search_again.add(number)
            changed.append(f'dropped {target}' + (f' ({folded})' if folded else ''))
        for entry in adds:
            item = self.items[min(max(1, _km_count(entry.get('item')) or 1), len(self.items)) - 1]
            need = str(entry['need']).strip()
            if need in item.dropped:
                item.dropped.remove(need)
            if need not in item.musts + item.told:
                item.told.append(need)
            added.add(need)
            changed.append(f'added {need}')
        if gone:
            changed.append('unavailable: ' + ', '.join(gone))
        if got.get('price_moved') is True:
            changed.append('a price changed')
            if self.brief.get('pick') == 'cheapest':
                self.u1_due = True
                self.u1_price = True
                self.u1_items = set(self.__dict__.get('u1_items') or set()) | {0}
                self.u1_stale = set(self.__dict__.get('u1_stale') or set()) | set(self.capped)
        _v22_kinds(self, changed, got)
        summary = str(got.get('summary') or '').strip()
        if self.brief.get('pick') == 'cheapest' and (drops or gone or self.note_sold or any((c.startswith('budget now') for c in changed))):
            self.wider_held = False
            self.cheaper_marks = set()
            if drops or any((c.startswith('budget now') for c in changed)):
                self.u1_due = True
                self.u1_stale = set(self.__dict__.get('u1_stale') or set()) | set(self.capped)
                self.u1_items = set(self.__dict__.get('u1_items') or set()) | ({0} if any((c.startswith('budget now') for c in changed)) else {min(max(1, _km_count(e.get('item')) or 1), len(self.items)) for e in drops})
                self.u1_dropped = list(self.__dict__.get('u1_dropped') or []) + [c[8:].split(' ("')[0] for c in changed if c.startswith('dropped ')]
        if changed or summary:
            self.version += 1
            self.recent = []
            self.notes.append(summary or '; '.join(changed))
        return (summary + (' (' + '; '.join(changed) + ')' if changed else '')).strip()

    def name_needs(self) -> None:
        for number, item in enumerate(self.items, 1):
            if number in self.named_items or self.records_of_item(number) < 2:
                continue
            self.named_items.add(number)
            label = _km_value_words(self.home_label(number) or '')
            held: set[str] = set()
            for need in item.musts + item.told:
                held |= _km_value_words(need.partition(':')[2])
            if not label:
                continue
            for word in dict.fromkeys(re.findall('[a-z0-9]+', item.name.lower())):
                own = _km_value_words(word)
                if not own or own & label or own & held or len(word) < 3:
                    continue
                if V14_NAME_UNITS and any((own <= _km_value_words(m.partition(':')[0]) for m in item.musts + item.told)):
                    continue
                keys: dict[str, str] = {}
                real: set[str] = set()
                for ident in self.item_ids(number):
                    for key, value in (_km_fact_block(self.full.get(ident) or {}) or {}).items():
                        if own <= _km_value_words(str(value)):
                            keys.setdefault(_km_words(key), _km_words(key))
                            if not _v14_unit_only(word, str(value)):
                                real.add(_km_words(key))
                if len(keys) != 1 or (V14_NAME_UNITS and not real):
                    continue
                need = f'{next(iter(keys))}: {word}'
                if need not in item.musts:
                    item.musts.append(need)
                    self.name_made[need] = word

    def dropped_by_value(self, number: int, prop: str) -> list[str]:
        item = self.items[number - 1]
        keys = {k for ident in self.item_ids(number) for k in (_km_fact_block(self.full.get(ident) or {}) or {})}
        values = set()
        for ident in self.item_ids(number):
            for key, have in (_km_fact_block(self.full.get(ident) or {}) or {}).items():
                if _km_same_prop(prop, key) or _km_key_rank(prop, key) == 2:
                    values |= {' '.join(re.findall('[a-z0-9]+', v)) for v in re.split('[,/;]', str(have).lower())}
        values |= {' '.join(re.findall('[a-z0-9]+', d.partition(':')[2].lower())) for d in item.dropped if _km_same_prop(d.partition(':')[0], prop)}
        values = {v for v in values if len(re.sub('[^a-z]', '', v)) >= 4}
        out = []
        for need in item.musts + item.told:
            prop_of, _, said = need.partition(':')
            if need in item.dropped or not said.strip() or any((_km_same_prop(prop_of, k) or _km_key_rank(prop_of, k) for k in keys)):
                continue
            plain = ' '.join(re.findall('[a-z0-9]+', said.lower()))
            if any((re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', plain) for v in values)):
                out.append(need)
        return out

    def scaled_same(self, missing: str, page: str) -> bool:
        mine = re.findall('(\\d[\\d.,]*)\\s*([a-z]+)', missing.lower())
        if len(mine) != 1:
            return False
        figure, unit = mine[0]
        digits = re.sub('[.,]', '', figure).strip('0')
        return bool(digits) and any((word != unit and other != figure and re.sub('[.,]', '', other).strip('0') == digits for other, word in re.findall('(\\d[\\d.,]*)\\s*([a-z]+)', page.lower())))

    def drop_folded(self, number: int, prop: str, named: str='') -> str:
        item = self.items[number - 1]
        label = _km_value_words(self.home_label(number) or '')
        stated: set[str] = set()
        for ident in self.item_ids(number):
            for key, value in (_km_fact_block(self.full.get(ident) or {}) or {}).items():
                if prop and _km_key_rank(prop, key) == 2:
                    stated |= {' '.join(re.findall('[a-z0-9]+', v.lower())) for v in re.split('[,/;]', str(value))}
        words = re.findall('[a-z0-9]+', item.name.lower())
        found = ''
        for size in (3, 2, 1):
            for start in range(len(words) - size + 1):
                phrase = ' '.join(words[start:start + size])
                if phrase in stated and not _km_value_words(phrase) & label:
                    found = phrase
                    break
            if found:
                break
        if not found and named:
            keep = [w for w in re.findall('[a-z0-9]+', named.lower()) if w in words and not _km_value_words(w) & label]
            found = ' '.join(keep) if keep and label and len(keep) < len(words) else ''
            if found and found not in ' '.join(words):
                found = keep[0]
        if found:
            pattern = '(?i)\\b' + '\\W+'.join((re.escape(w) for w in found.split())) + '\\b'
            for attr in ('name', 'shelf'):
                old = str(getattr(item, attr) or '')
                new = ' '.join(re.sub(pattern, ' ', old).split())
                if new and new != old:
                    setattr(item, attr, new)
            item.dropped.append(f'{prop}: {found}')
            item.dropped.extend((m for m, w in self.name_made.items() if w in found.split() and m in item.musts and m not in item.dropped))
            self.owners_seen = {}
            return f'"{found}" in the item\'s name was its {prop}, and it is dropped too: any {prop} now fits (the item is now "{item.name}")'
        extra = [w for w in words if _km_value_words(w) and not _km_value_words(w) & label] if label else []
        shelf = _km_value_words(item.shelf or '')
        if label and shelf and label < shelf:
            item.shelf = self.home_label(number)
            self.owners_seen = {}
        return f'{prop} no longer limits the item' + (f'; the words "{" ".join(extra)}" of its name "{item.name}" go beyond its store label and do not bind it' if extra else '')

    def needs_now(self) -> list[tuple[int, str]]:
        out = []
        for number, item in enumerate(self.items, 1):
            for need in item.musts + item.told:
                if need not in item.dropped:
                    out.append((number, need))
        return out

    def held_units(self, ident: str) -> int:
        if self.cart_view is not None and self.cart_seen_at >= self.cart_at:
            stack: list[Any] = [self.cart_view]
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    if ident in [v.strip() for v in node.values() if isinstance(v, str)]:
                        counts = [_km_count(v) for k, v in node.items() if not isinstance(v, str) and _km_count(v) is not None and (re.search('\\b(?:qty|quantity|count|units?)\\b', _km_words(k)) or re.search(ITEM_AMOUNT_KEY, _km_words(k))) and (not re.search(MONEY_KEY, _km_words(k)))]
                        if len(counts) == 1:
                            return counts[0]
                    stack += [v for v in node.values() if isinstance(v, (dict, list))]
                elif isinstance(node, list):
                    stack += node
        return self.cart_lines.get(ident, 1)

    def cart_ids(self) -> list[str]:
        if self.cart_view is not None and self.cart_seen_at >= self.cart_at:
            text = _km_dump(self.cart_view)
            return [i for i in self.rows if i in text]
        return list(self.cart_lines)

    def fit_index(self) -> dict[str, Any]:
        state = (len(self.seen_order), len(self.full), sum((len(v) for v in self.views.values())))
        if self.fit_cached and self.fit_cached[0] == state:
            return self.fit_cached[1]
        marks: dict[str, dict[str, Any]] = {}
        notes: dict[str, set[str]] = {}
        for ident in self.seen_order:
            record = self.full.get(ident) or self.rows.get(ident) or {}
            text = ' '.join((str(v) for v in record.values() if isinstance(v, str)))
            text += ' ' + '. '.join((f'{k} {v}' for block in record.values() if isinstance(block, dict) for k, v in block.items() if isinstance(v, str)))
            marks[ident] = _km_fit_marks(text)
            for part, codes in marks[ident]['also']:
                notes.setdefault(part, set()).update(codes)
        self.fit_cached = (state, {'marks': marks, 'notes': notes})
        return self.fit_cached[1]

    def item_ids(self, number: int) -> list[str]:
        cat_key = self.category_key()
        item = self.items[number - 1]
        return [i for i in self.seen_order if cat_key and self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))]

    def part_shelves(self) -> None:
        cat_key = self.category_key()
        labels = sorted({str(row.get(cat_key) or '').strip() for row in self.rows.values()} - {''}) if cat_key else []
        moved = False
        for item in self.items:
            name = _km_roots(item.name)
            if not name or not item.shelf.strip() or not any((other is not item and _km_words(other.shelf) == _km_words(item.shelf) for other in self.items)):
                continue
            if any((other is not item and _km_roots(other.name) == name for other in self.items)):
                continue
            own = [label for label in labels if _km_roots(label) == name and _km_words(label) != _km_words(item.shelf)]
            if len(own) == 1 and not any((_km_words(other.shelf) == _km_words(own[0]) for other in self.items)):
                item.shelf = own[0]
                moved = True
        if moved:
            self.owners_seen = {}
            self.fit_cached = None

    def early_trail(self) -> str:
        live = {need for _, need in self.needs_now()}
        if self.left() < KM_TRAIL_ROOM or self.clock() > KM_HUNT_BY or not any((need in live and need not in self.ref_values for _, need in self.refs)):
            return ''
        kept = (self.trails, self.trail_blocks)
        self.trails, self.trail_room, self.trail_keep = (0, _v18_trail_room(self), self.tail() + KM_VALUE_ROOM)
        try:
            text, _ = self.trail(KM_HUNT_BY)
        finally:
            (self.trails, self.trail_blocks), self.trail_room, self.trail_keep = (kept, None, 0)
        return text

    def link_mismatch(self, ident: str, about: str, chain: tuple[str, ...]=()) -> bool:
        if not about.strip() or not ident:
            return False
        mark = f'{ident}|{about}'
        if mark not in self.link_checks:
            record = self.full.get(ident) or self.rows.get(ident) or {}
            got = self.ask_json(KM_LINK_CHECK, 'DESCRIPTION: ' + about + '\n\nPAGE:\n' + _km_dump(_km_clip(record, KM_PAGE_VALUE_CHARS))[:KM_PAGE_CHARS], [KM_LIGHT, KM_HEAVY], KM_LINK_TOKENS)
            if not isinstance(got, dict):
                return False
            self.link_checks[mark] = [str(m).strip().lower() for m in _km_items(got.get('missing')) if str(m).strip()] if got.get('match') is False else []
        not_names = self.not_maker_keys()
        others = {str(v).strip().lower() for i in chain if i and i != ident for k, v in (self.rows.get(i) or {}).items() if isinstance(v, str) and 2 < len(v.strip()) <= 40 and k not in not_names and v.strip().lower() not in KM_NO_NAME}
        page = _km_dump(self.full.get(ident) or self.rows.get(ident) or {})
        return any((m not in others and (not any((re.search('(?<![a-z0-9])' + re.escape(o) + '(?![a-z0-9])', m) for o in others))) and not self.scaled_same(m, page) for m in self.link_checks[mark]))

    def names_property(self, ident: str, need: str) -> bool:
        stack, words = [self.full.get(ident) or self.rows.get(ident) or {}], set()
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                words |= _km_value_words(' '.join((str(k) for k in node)))
                stack += list(node.values())
            elif isinstance(node, list):
                stack += node
            elif isinstance(node, str):
                words |= _km_value_words(node)
        prop = _km_value_words(need.partition(':')[0])
        return bool(prop) and prop <= words

    def page_read(self, ident: str) -> bool:
        page = self.roles.get('offer')
        return ident in self.opened and (not page or not self.single_target(page) or page in self.views.get(ident, ()))

    def spare_view(self) -> str | None:
        if self.roles.get('offer'):
            return None
        held = {t for t in self.roles.values() if isinstance(t, str) and t}
        spare = [t for t in self.schemas if t not in held and self.single_target(t) and not self.lists_things(t)]
        return spare[0] if len(spare) == 1 and spare[0] not in self.not_pages else None

    def same_listing(self, ident: str, observation: Any) -> bool:
        record = next((r for i, r in self.records_in(observation) if i == ident), None)
        row = self.rows.get(ident) or {}
        if not isinstance(record, dict):
            return False
        return sum((1 for k, v in row.items() if isinstance(v, (str, int, float)) and str(v).strip() and k in record and str(record[k]).strip() == str(v).strip())) >= 3

    def link_read(self, ident: str) -> bool:
        spare = self.spare_view()
        return self.page_read(ident) and (not spare or self.facts_from.get(spare) is True or spare in self.views.get(ident, ()))

    def split_view(self) -> bool:
        page = self.roles.get('offer') or self.spare_view()
        return bool(page and self.roles.get('open') and page != self.roles.get('open'))

    def open_link(self, ident: str, table: bool=False) -> str | None:
        facts, spare = (self.roles.get('open'), self.spare_view())
        page = self.roles.get('offer') or spare or facts
        tools = [page] + ([facts] if facts and facts != page and (table or (spare and self.facts_from.get(facts) is not True)) else [])
        texts, bare = ([], None)
        for tool in tools:
            if not tool or (tool == page and tool in self.views.get(ident, ())) or (tool != page and _km_fact_block(self.full.get(ident) or {})):
                continue
            target = self.single_target(tool)
            faults: list[str] = []
            args = _km_shape({target: ident}, self.schemas.get(tool), 'args', faults) if target else {}
            if not target or faults or self.rushed():
                break
            reply = self.act(tool, args)
            if reply is None or self.finished:
                break
            seen = reply.get('observation')
            self.observe(tool, seen)
            texts.append(self.show(seen)[:1500])
            fine = isinstance(seen, dict) and not _km_failed(seen) and not seen.get('error') and bool(self.ident(seen))
            if tool == spare:
                if not (fine and self.same_listing(ident, seen)) or _km_fact_block(seen):
                    self.not_pages.add(tool)
                    continue
                self.views.setdefault(ident, set()).add(tool)
                bare = True
            if fine:
                self.note_facts(tool, bool(_km_fact_block(seen)))
        if spare and bare and self.facts_from.get(facts or '') is True and not self.roles.get('offer'):
            self.roles['offer'] = spare
            self.opened.add(ident)
        return ' | '.join(texts) if texts else None

    def trail(self, stop: float | None=None) -> tuple[str, bool]:
        live = {need for _, need in self.needs_now()}
        pending = [need for _, need in self.refs if need in live and need not in self.ref_values]
        tool = self.roles.get('offer') or self.roles.get('open')
        target = self.single_target(tool)
        seen: list[str] = []
        lost: list[str] = []
        moved = True
        while pending and moved and self.trails < (self.trail_room if self.trail_room is not None else 6 if self.left() > 15 else 4) and (self.cost < KM_SPEND_HARD) and (stop is None or self.clock() <= stop):
            if V14_LIVE_LOOPS:
                live = {need for _, need in self.needs_now()}
                pending = [p for p in pending if p in live]
                if not pending:
                    break
            self.trails += 1
            began, known = (self.step, len(self.ref_values))
            records = []
            for ident in reversed(self.seen_order):
                record = self.full.get(ident) or self.rows.get(ident) if self.link_read(ident) else None
                if record and len(records) < 45:
                    records.append('OPENED ' + _km_dump(_km_clip(record, 300))[:1400])
            for ident in reversed(self.seen_order):
                if len(records) >= 60:
                    break
                if not self.link_read(ident) or not (self.full.get(ident) or self.rows.get(ident)):
                    records.append('ROW ' + (_km_dump(_km_clip(self.full[ident], 120))[:700] if ident in self.full else _km_dump(_km_clip(self.rows.get(ident), 80))[:300]))
            seat_input = 'REQUIREMENTS WITH A VALUE ON ANOTHER LISTING:\n' + '\n'.join(pending)
            seat_input += '\n\nRECORDS (newest first):\n' + '\n'.join(records)
            got = self.ask_json(KM_TRAIL, seat_input, [KM_LIGHT] + ([KM_HEAVY] if self.cost + KM_HEAVY_ROOM <= KM_SPEND_HARD else []), KM_TRAIL_TOKENS) or {}
            self.trail_got = _km_clip(got, 150)
            reach: list[str] = []
            lost = []
            gaps: list[tuple[str, tuple[str, str, tuple[str, ...]], tuple[str, ...]]] = []
            tables: list[str] = []
            for chain in _km_items(got.get('chains')):
                if not isinstance(chain, dict):
                    continue
                need = next((p for p in pending if p == str(chain.get('need') or '').strip()), None) or (pending[0] if len(pending) == 1 else None)
                if not need:
                    continue
                links = [l for l in _km_items(chain.get('links')) if isinstance(l, dict)]
                ids = [str(l.get('id') or '').strip() for l in links]
                for k in range(len(links) - 1):
                    if ids[k] and self.link_read(ids[k]) and ids[k + 1] != ids[k]:
                        self.link_next[f'{need}|{ids[k]}'] = (ids[k + 1], str(links[k + 1].get('about') or ''), _km_link_parts(links[k + 1]))
                onward = self.link_next.get(f'{need}|{ids[-1]}') if links and ids[-1] else None
                if onward and all((self.link_read(i) for i in ids)):
                    nxt = onward[1] or 'the listing it points at'
                    if onward[0] in self.rows and not self.link_read(onward[0]):
                        reach += [onward[0]] if onward[0] not in reach else []
                    else:
                        gaps.append((nxt, onward[2], tuple((i for i in ids if i))))
                    lost.append(f'{need} -> find {nxt} (the page {ids[-1]} sends this property on to it)' + _km_link_words(onward[2]))
                    continue
                about = str(links[-1].get('about') or '') if links else ''
                if links and ids[-1] and all((self.link_read(i) for i in ids)) and (ids[-1] in self.link_wrong or (ids[-1] not in self.link_rejected and self.link_mismatch(ids[-1], about, tuple(ids[:-1])))):
                    if ids[-1] not in self.link_wrong and self.split_view() and not _km_fact_block(self.full.get(ids[-1]) or {}):
                        tables.append(ids[-1])
                        self.link_checks = {k: v for k, v in self.link_checks.items() if not k.startswith(ids[-1] + '|')}
                        continue
                    self.link_wrong.add(ids[-1])
                    self.link_rejected.add(ids[-1])
                    lost.append(f'{need} -> find {about} (not {ids[-1]}: its page lacks a value that description gives)')
                    gaps.append((about, _km_link_parts(links[-1]), tuple((i for i in ids if i))))
                    continue
                if chain.get('done') is True and links and all((self.link_read(i) for i in ids)) and str(chain.get('value') or '').strip():
                    read = str(chain['value']).strip()
                    same = chain.get('same') is True
                    if V14_PARTNER_WANTED and (not same):
                        value, same = _v14_partner_pick(self, need, ids[-1], read)
                    else:
                        value = self.partner_said(need, ids[-1], read) if same else read
                    self.keep_ref(need, value, same)
                    continue
                if links and all((self.link_read(i) for i in ids)) and (not _km_link_parts(links[-1])[0]):
                    value = str(chain.get('value') or '').strip()
                    if value or self.names_property(ids[-1], need) or ids[-1] in self.link_rejected:
                        same = chain.get('same') is True
                        if V14_PARTNER_WANTED and value and (not same):
                            kept, same = _v14_partner_pick(self, need, ids[-1], value)
                        else:
                            kept = self.partner_said(need, ids[-1], value) if same else value
                        self.keep_ref(need, kept or f'as stated on {ids[-1]}', bool(kept) and same)
                        continue
                    if self.split_view() and not _km_fact_block(self.full.get(ids[-1]) or {}):
                        tables.append(ids[-1])
                        continue
                    self.link_rejected.add(ids[-1])
                    about = str(links[-1].get('about') or '') or 'the listing it points at'
                    lost.append(f"{need} -> find {about} (not {ids[-1]}: its page names no {need.partition(':')[0].strip()})")
                    gaps.append((about, ('', '', ()), tuple((i for i in ids if i))))
                    continue
                closed = [i for i in ids if i in self.rows and not self.link_read(i)]
                if closed:
                    reach += [i for i in closed if i not in reach]
                else:
                    gap = next((l for l, i in zip(links, ids) if i not in self.rows), {})
                    about = str(gap.get('about') or '') or 'the listing it points at'
                    parts = _km_link_parts(gap)
                    lost.append(f'{need} -> find {about}' + _km_link_words(parts))
                    gaps.append((about, parts, tuple((i for i in ids if i))))
            pending = [p for p in pending if p not in self.ref_values]
            if tables and self.left() > len(tables) + max(4, self.trail_keep) and not self.finished:
                for ident in list(dict.fromkeys(tables))[:KM_LINK_OPENS]:
                    shown = self.open_link(ident, True)
                    if shown is None:
                        break
                    seen.append(f'{ident}: ' + shown)
                moved = self.step > began or len(self.ref_values) > known
                continue
            if not reach and gaps and tool and target and (self.left() > max(8, self.trail_keep)):
                reach = self.find_link(*gaps[0])
                if self.link_hit:
                    seen.append(f"{self.link_hit}: an opened page of the shop this chain names that shows the values its description gives; read the value from it")
                    lost = lost[1:]
            if not reach or not tool or (not target) or (self.left() < len(reach) + max(4, self.trail_keep)) or self.finished:
                break
            for ident in reach[:KM_LINK_OPENS]:
                shown = self.open_link(ident)
                if shown is None:
                    break
                seen.append(f'{ident}: ' + shown)
            moved = self.step > began or len(self.ref_values) > known
        if V14_LIVE_LOOPS:
            live = {need for _, need in self.needs_now()}
            lost = [l for l in lost if l.split(' -> ', 1)[0] in live]
        text = ''
        if seen:
            text += '[KEN opened the pages a requirement points at]\n' + '\n'.join(seen) + '\n'
        if self.ref_values:
            text += '[values read from the pages requirements point at] ' + '; '.join((f'{k} -> {v}' for k, v in self.ref_values.items())) + '\n'
        hold = bool(lost) and self.trail_blocks < (3 if self.left() > 15 else 2) and (self.left() > 5)
        if hold:
            self.trail_blocks += 1
            text += 'The order counts only after every page a requirement points at has been opened in full (a search row is not enough), following each page that refers to a further listing. Still to find and open: ' + ' | '.join(lost[:3]) + ". Search for it by its shop's name together with the values its description gives (the shop's other listings of that kind are not it), open the row of that shop whose page shows those values, apply the value its page gives, then check out."
        return (text, hold)

    def partner_said(self, need: str, ident: str, value: str) -> str:
        try:
            if not value or not ident or (not _partner_asked(str(self.request or ''), need) and (not (V14_PAIRING and _v14_rule_pairs(self, need, ident, value)))):
                return value
            record = self.full.get(ident) or self.rows.get(ident)
            if not record or _partner_only(record, value):
                return value
            view = Cairn.__new__(Cairn)
            object.__setattr__(view, '__dict__', self.__dict__)
            other = view.partner_value(need, ident, value)
            return other if other and _partner_fits(record, need, value, other) else value
        except Exception:
            return value

    def keep_ref(self, need: str, value: str, same: bool) -> None:
        self.ref_values[need] = value
        self.ref_wanted[need] = same
        self.version += 1
        number = next((n for n, m in self.refs if m == need), None)
        if same and number:
            self.ref_found.add(number)

    def not_maker_keys(self) -> tuple[Any, ...]:
        return (self.id_key, self.category_key(), self.title_key())

    def shop_rows(self, about: str, ids: list[str]) -> list[str]:
        not_names = self.not_maker_keys()
        low = about.lower()
        out = []
        for ident in ids:
            row = self.rows.get(ident) or {}
            names = [str(v).strip() for k, v in row.items() if isinstance(v, str) and 2 < len(v.strip()) <= 40 and k not in not_names and v.strip().lower() not in KM_NO_NAME]
            if ident not in self.opened and any((re.search('(?<![a-z0-9])' + re.escape(n.lower()) + '(?![a-z0-9])', low) for n in names)):
                out.append(ident)
        return out

    def opened_shop(self, about: str) -> list[str]:
        not_names = self.not_maker_keys()
        low = about.lower()
        out = []
        for ident in sorted(self.opened):
            row = self.rows.get(ident) or {}
            names = [str(v).strip() for k, v in row.items() if isinstance(v, str) and 2 < len(v.strip()) <= 40 and k not in not_names and v.strip().lower() not in KM_NO_NAME]
            if any((re.search('(?<![a-z0-9])' + re.escape(n.lower()) + '(?![a-z0-9])', low) for n in names)):
                out.append(ident)
        return out

    def of_shop(self, ident: str, shop: str) -> bool:
        low = ' '.join(re.sub("'s\\b", '', shop.lower()).split())
        if len(low) < 2:
            return False
        not_names = self.not_maker_keys()
        for key, value in (self.rows.get(ident) or {}).items():
            if not isinstance(value, str) or key in not_names or not 2 <= len(value.strip()) <= 40 or value.strip().lower() in KM_NO_NAME:
                continue
            text = ' '.join(value.lower().split())
            if any((re.search('(?<![a-z0-9])' + re.escape(a) + '(?![a-z0-9])', b) for a, b in ((low, text), (text, low)))):
                return True
        return False

    def value_only(self, words: list[str]) -> list[str]:
        names: set[str] = set()
        said: set[str] = set()
        for record in list(self.full.values()) + list(self.rows.values()):
            block = _km_fact_block(record) or {}
            names |= {w for k in block for w in _km_words(k).split()}
            stack = list(block.values())
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    stack += list(node.values())
                elif isinstance(node, list):
                    stack += node
                elif isinstance(node, str):
                    said |= set(re.findall('[a-z0-9.]+', node.lower()))
        return [w for w in words if w.lower().strip('.,;:') not in names or w.lower().strip('.,;:') in said]

    def link_search(self, tool: str, base: dict[str, Any], field: str, query: str) -> list[str] | None:
        faults: list[str] = []
        args = _km_shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
        if faults or self.finished:
            return None
        reply = self.act(tool, args)
        if reply is None:
            return None
        observation = reply.get('observation')
        self.observe(tool, observation)
        memo = query.lower()
        self.link_seen[memo] = [i for i, _ in self.records_in(observation)]
        plan = self.paging(tool, observation)
        if plan and plan[3] is not None and plan[0] > plan[1]:
            self.link_more[memo] = (tool, {**args, plan[2]: plan[3]}, 1)
        return self.link_seen[memo]

    def link_page(self, memo: str) -> bool:
        more = self.link_more.pop(memo, None)
        if not more or more[2] > KM_LINK_PAGES or self.left() <= max(8, self.trail_keep) or self.finished:
            return False
        tool, args, pages = more
        reply = self.act(tool, args)
        if reply is None:
            return False
        observation = reply.get('observation')
        self.observe(tool, observation)
        rows = self.link_seen.get(memo, [])
        self.link_seen[memo] = rows + [i for i, _ in self.records_in(observation) if i not in rows]
        plan = self.paging(tool, observation)
        if plan and plan[3] is not None:
            self.link_more[memo] = (tool, {**args, plan[2]: plan[3]}, pages + 1)
        return True

    def link_rows(self, ids: list[str], shop: str, kind: str, wanted: list[str], chain: tuple[str, ...]) -> list[str]:
        kinds = set(re.findall('[a-z0-9]{3,}', kind.lower()))

        def rank(ident: str) -> tuple[int, bool]:
            text = _km_dump(self.full.get(ident) or self.rows.get(ident) or {}).lower()
            shown = sum((1 for v in wanted if re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', text)))
            return (-shown, not kinds & set(re.findall('[a-z0-9]{3,}', text)))
        fresh = [i for i in dict.fromkeys(ids) if self.of_shop(i, shop) and i not in chain and i not in self.link_rejected and not self.link_read(i)]
        return sorted(fresh, key=rank)

    def find_link(self, about: str, parts: tuple[str, str, tuple[str, ...]], chain: tuple[str, ...]=()) -> list[str]:
        self.link_hit = ''
        shop, kind, values = parts
        not_names = self.not_maker_keys()
        named = {w for ident in self.shop_rows(about, list(self.rows)) + self.opened_shop(about) for k, v in (self.rows.get(ident) or {}).items() if isinstance(v, str) and len(v.strip()) <= 40
            and k not in not_names and v.strip().lower() not in KM_NO_NAME for w in re.findall('[a-z0-9]{3,}', v.lower())}
        wanted = [v.lower() for v in values] or sorted({w for w in re.findall('[a-z0-9]+', about.lower()) if len(w) >= 3 or w.isdigit()} - named - {'the', 'and', 'with', 'from', 'that', 'comes', 'listing', 'page', 'its', 'for', 'of'})
        shops = [i for i in sorted(self.opened) if self.of_shop(i, shop)] if shop else self.opened_shop(about)
        for ident in [i for i in shops if i not in self.link_rejected and i not in chain]:
            stack, leaves = ([self.full.get(ident) or self.rows.get(ident) or {}], [])
            while stack:
                node = stack.pop()
                if isinstance(node, (dict, list)):
                    stack += list(node.values()) if isinstance(node, dict) else node
                else:
                    leaves.append(str(node))
            text = ' '.join(leaves).lower()
            if wanted and all((re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', text) for v in wanted)):
                if self.link_mismatch(ident, about, chain):
                    self.link_rejected.add(ident)
                    continue
                self.link_hit = ident
                return []
        plan = self.value_template()
        if not plan or not shop:
            return self.link_rows(list(reversed(self.seen_order)), shop, kind, wanted, chain)[:KM_LINK_OPENS] if shop else []
        tool, base, field = plan
        limit = (((self.schemas.get(tool) or {}).get('properties') or {}).get(field) or {}).get('maxLength')
        words = ' '.join(values).split()
        narrow = list(dict.fromkeys((_km_fit_words([shop, *values], limit), _km_fit_words([shop, *self.value_only(words)], limit), _km_fit_words([shop, values[0]], limit)))) if values else []
        broad = list(dict.fromkeys((_km_fit_words([shop, kind], limit), _km_fit_words([shop], limit))))
        for query in narrow + [q for q in broad if q not in narrow]:
            memo = query.lower()
            if memo not in self.link_seen and (self.left() <= max(8, self.trail_keep) or self.link_search(tool, base, field, query) is None):
                break
            rows = self.link_rows(self.link_seen.get(memo, []), shop, kind, wanted, chain)
            while not rows and query in broad and any((self.of_shop(i, shop) for i in self.link_seen.get(memo, []))) and self.link_page(memo):
                rows = self.link_rows(self.link_seen.get(memo, []), shop, kind, wanted, chain)
            if rows:
                return rows[:KM_LINK_OPENS]
        return []

    def sold_out(self, ident: str) -> bool:
        return ident in self.unavailable or ident in self.gone

    def price_cap(self, ident: str, need: str) -> bool | None:
        prop, _, value = need.partition(':')
        figure = re.search('\\d[\\d,]*(?:\\.\\d+)?', value)
        if not figure or not re.search('\\b(?:' + KM_CAP_PRICED + ')\\b', prop.lower()) or re.search(KM_FLOOR, value.strip(), re.I) or self.price_of(ident) is None:
            return None
        plain = re.fullmatch('(?:(?:' + KM_UPPER + ')\\s+)?[^\\w\\s]{0,3}\\s?\\d[\\d,]*(?:\\.\\d+)?\\s*[a-z]{0,6}\\.?', ' '.join(value.lower().split()))
        if not plain or any((_km_key_rank(prop, k) for record in self.full.values() for k in _km_fact_block(record) or {})):
            return None
        return (self.price_of(ident) or 0.0) <= float(figure.group().replace(',', '')) + 1e-09

    def bound_verdict(self, ident: str, prop: str, value: str) -> tuple[bool | None, str]:
        found = re.fullmatch('(' + KM_BOUND + ')\\s+(\\d+(?:\\.\\d+)?)\\s*([a-z"]+)?', value)
        if not found or not found.group(3):
            return (None, '')
        side, limit, unit = (found.group(1), float(found.group(2)), found.group(3).rstrip('s'))
        block = _km_fact_block(self.full.get(ident) or {}) or {}
        ranks = {k: _km_key_rank(prop, k) for k in block if str(block[k]).strip()}
        top = max(ranks.values(), default=0)
        if top < self.store_rank(self.item_of(ident), prop):
            return (None, '')
        figures = [float(n) for k, r in ranks.items() if top and r == top for n, u in re.findall('(\\d+(?:\\.\\d+)?)\\s*([a-z"]+)?', str(block[k]).lower().replace(',', '')) if (u or '').rstrip('s') == unit]
        if not figures:
            return (None, '')
        upper = bool(re.fullmatch(KM_UPPER, side))
        strict = side in ('less than', 'fewer than', 'more than')
        held = [(n < limit if strict else n <= limit + 1e-09) if upper else (n > limit if strict else n >= limit - 1e-09) for n in figures]
        if all(held):
            return (True, '')
        return (False, f'its key states {figures[0]:g} {unit}, outside {value!r}') if not any(held) else (None, '')

    def item_of(self, ident: str) -> int:
        cat_key = self.category_key()
        if cat_key:
            return self.owner_of(str((self.rows.get(ident) or self.full.get(ident) or {}).get(cat_key) or ''))
        return 1 if len(self.items) == 1 else 0

    def figure_stated(self, ident: str, prop: str, value: str) -> bool:
        if not re.search('\\d', value) or re.search('\\b(?:' + KM_BOUND + ')\\b', value):
            return False
        block = _km_fact_block(self.full.get(ident) or {}) or {}
        ranks = {k: _km_key_rank(prop, k) for k in block if str(block[k]).strip()}
        top = max(ranks.values(), default=0)
        if top < self.store_rank(self.item_of(ident), prop):
            return False
        wants = [_km_figure_run(o) for o in re.split('\\s*(?:,(?!\\d)|(?<!\\d)/|/(?!\\d)|\\bor\\b)\\s*', value) if o.strip()]
        stated = [_km_figure_run(str(block[k])) for k, r in ranks.items() if top and r == top]
        return any((_km_run_in(w, have) for w in wants for have in stated))

    def store_rank(self, number: int, prop: str) -> int:
        mark = (_km_words(prop), number, len(self.full))
        if mark not in self.rank_seen:
            self.rank_seen[mark] = max((_km_key_rank(prop, k) for i in self.item_ids(number) for k, v in (_km_fact_block(self.full.get(i) or {}) or {}).items() if str(v).strip()), default=0) if number else 0
        return self.rank_seen[mark]

    def key_verdict(self, ident: str, need: str) -> tuple[bool | None, str]:
        prop, _, value = need.partition(':')
        prop, value = (prop.strip(), ' '.join(value.lower().split()))
        priced = self.price_cap(ident, need) if ident in self.full else None
        if priced is not None:
            return (priced, '' if priced else f'its price {self.price_of(ident):g} is over {value!r}')
        if ident not in self.full or not prop or not value or any((need == n for _, n in self.refs)) or max((len(o.split()) for o in re.split('\\s*(?:,|/|\\bor\\b)\\s*', value)),
            default=0) > 6 or re.search('\\b(?:if|unless|when)\\b', value):
            return (None, '')
        fit = self.code_fit({**(self.rows.get(ident) or {}), **(self.full.get(ident) or {})}, need)
        if fit is not None and (fit[0] is not False or not self.figure_stated(ident, prop, value)):
            return fit
        if re.search('\\b(?:' + KM_BOUND + ')\\b', value):
            return self.bound_verdict(ident, prop, value)
        if re.search('\\d', value):
            return (True, '') if self.figure_stated(ident, prop, value) else (None, '')
        negated = re.match('not\\s+(.+)$', value)
        core = negated.group(1) if negated else value
        options = [re.sub('^(?:either|else)\\s+', '', o.strip()) for o in re.split('\\s*(?:,|/|\\bor\\b)\\s*', core) if o.strip()]
        wants = [_km_value_words(o, 1) for o in options]
        if not wants or not all(wants) or any((re.search(KM_OPEN_NOT, o) or re.search('\\b(?:but|except\\w*|any\\w*)\\b', o) for o in options)):
            return (None, '')
        record = {**(self.rows.get(ident) or {}), **(self.full.get(ident) or {})}
        block = _km_fact_block(self.full.get(ident) or {}) or {}
        wanted = set().union(*wants)
        ranks = {k: _km_key_rank(prop, k) for k in block if str(block[k]).strip() and not wanted <= _km_value_words(_km_words(k), 1)}
        top = max(ranks.values(), default=0)
        best = self.store_rank(self.item_of(ident), prop)
        named = [(k, str(block[k])) for k, r in ranks.items() if top and r == top and top >= best]
        if named:
            hit = next(((k, v) for k, v in named if any((_km_states(w, _km_value_words(v, 1)) for w in wants))), None)
            near = not hit and any((_km_nearly(w, _km_value_words(v, 1)) for _, v in named for w in wants))
            if negated:
                return (None, '') if near else (False, f'its key {hit[0]} says {hit[1][:60]!r}') if hit else (True, '')
            if hit:
                return (True, '')
            if near:
                return (None, '')
            own = _km_value_words(prop, 1)
            if any(((_km_value_words(v, 1) & w) - own for _, v in named for w in wants)):
                return (None, '')
            return (False, f'its key {named[0][0]} says {named[0][1][:60]!r}')
        if negated:
            return (None, '')
        cat_key = self.category_key()
        text = _km_value_words(' '.join([str(v) for k, v in record.items() if isinstance(v, str) and k != cat_key] + [str(v) for k, v in block.items() if re.search(KM_NOT_PROPERTY, _km_words(k))]), 1)
        said = any((_km_states(w, text) for w in wants))
        if said and not best:
            return (True, '')
        if not said and any((_km_states(w, _km_value_words(str(v), 1)) for k, v in block.items() for w in wants)):
            return (None, '')
        number = self.item_of(ident)
        mark = (_km_words(prop), number, len(self.full))
        if mark not in self.carried_seen:
            self.carried_seen[mark] = [i for i in self.item_ids(number) if any((_km_key_rank(prop, k) for k in _km_fact_block(self.full.get(i) or {}) or {}))][:2] if number else []
        carrier = next((i for i in self.carried_seen[mark] if i != ident), None)
        if carrier and said:
            return (None, f'only its title or other text says {value!r}: it has no {prop} key, though listings of its kind such as {carrier} carry one')
        return (None, f'it has no {prop} key (listings of its kind such as {carrier} carry one) and its own words do not say {value!r}') if carrier else (None, '')

    def candidates(self, number: int) -> list[str]:
        needs = [need for n, need in self.needs_now() if n == number]
        out = []
        for ident in self.item_ids(number):
            if ident not in self.full or self.sold_out(ident) or not self.buyable(ident) or not self.price_fits(ident, number) or (ident in self.model_removed and ident in self.code_carted):
                continue
            verdicts = [self.key_verdict(ident, need)[0] for need in needs]
            if self.unfit(ident, number):
                continue
            out.append((-verdicts.count(True), self.price_of(ident) if self.price_of(ident) is not None else float('inf'), ident))
        return [i for _, _, i in sorted(out)]

    def price_fits(self, ident: str, number: int=0, rest: list[str] | None=None) -> bool:
        price = self.price_of(ident)
        if not isinstance(self.budget, (int, float)) or price is None:
            return True
        number = number or self.item_of(ident)
        each = self.brief.get('budget_scope') == 'each'
        units = 1 if each else (self.items[number - 1].qty if 1 <= number <= len(self.items) else self.held_units(ident) or 1)
        cost = price * units + (0.0 if each else sum(((self.price_of(i) or 0.0) * (self.held_units(i) or 0) for i in rest or [] if i != ident)))
        return cost <= self.budget + 1e-09 or self.other_unit()

    def other_unit(self) -> bool:
        if not isinstance(self.budget, (int, float)):
            return False
        prices = [p for p in (self.price_of(i) for i in self.rows) if p is not None]
        return len(prices) >= 3 and all((p > 10 * self.budget for p in prices))

    def over_lines(self) -> list[str]:
        lines = [i for i in self.cart_ids() if (self.held_units(i) or 0) > 0]
        if not lines or not isinstance(self.budget, (int, float)) or any((self.price_of(i) is None for i in lines)):
            return []
        dear = sorted(lines, key=lambda i: (-(self.price_of(i) or 0.0), i))
        if self.brief.get('budget_scope') == 'each':
            return [i for i in dear if self.budget + 1e-09 < (self.price_of(i) or 0.0) and not self.other_unit()]
        total = sum(((self.price_of(i) or 0.0) * (self.held_units(i) or 0) for i in lines))
        return dear if self.budget + 1e-09 < total and not self.other_unit() else []

    def ref_need(self, need: str) -> str | None:
        if not any((need == n for _, n in self.refs)):
            return None
        value = self.ref_values.get(need)
        return f"{need.partition(':')[0].strip()}: {value}" if value else ''

    def unfit(self, ident: str, number: int=0) -> bool:
        number = number or self.item_of(ident)
        for n, need in self.needs_now():
            if n != number:
                continue
            pointed = self.ref_need(need)
            if pointed == '':
                return True
            need = pointed or need
            ok, why = self.key_verdict(ident, need)
            if ok is False or (ok is None and why.startswith('it has no')) or self.figure_conflict(ident, need):
                return True
        return False

    def figure_conflict(self, ident: str, need: str) -> bool:
        prop, _, value = need.partition(':')
        figures = set(re.findall('\\d+(?:\\.\\d+)?', value))
        if not figures or re.search('\\b(?:' + KM_BOUND + ')\\b', value.lower()) or re.search('\\bor\\b|,|/', value):
            return False
        block = _km_fact_block(self.full.get(ident) or {}) or {}
        ranks = {k: _km_key_rank(prop.strip(), k) for k in block if str(block[k]).strip()}
        top = max(ranks.values(), default=0)
        stated = [set(re.findall('\\d+(?:\\.\\d+)?', str(block[k]))) for k, r in ranks.items() if top and r == top]
        return bool(stated) and all((s and not figures <= s for s in stated))

    def code_fit(self, record: dict[str, Any], need: str) -> tuple[bool | None, str] | None:
        raw = need.partition(':')[2].strip()
        codes = _km_codes(raw)
        if len(codes) != 1 or len(raw.split()) > 3:
            return None
        text = ' '.join([str(v) for v in record.values() if isinstance(v, str)] + [str(v) for v in (_km_fact_block(record) or {}).values()])
        marks = _km_fit_marks(text)
        if any((_km_code_hit(b, codes[0]) for b in marks['bars'])):
            return (False, f'its fits list excludes {raw}')
        if any((_km_code_hit(w, codes[0]) for w in marks['works'])):
            return (True, '')
        if marks['works']:
            return (False, f'its fits list does not name {raw}')
        if not any((_km_code_hit(w, codes[0]) for m in self.fit_index()['marks'].values() for w in m.get('works') or [])):
            return None
        return (None, f'it has no fits list naming {raw}')

    def foreign(self, words: str, item: KM_Item) -> bool:
        if self.label_words is None:
            self.label_words = {_km_words(x) for x in self.labels()}
        shelf = _km_words(item.shelf or '')
        return bool(shelf) and shelf != words and shelf in self.label_words and words in self.label_words

    def show(self, observation: Any) -> str:
        text = _km_dump(_km_clip(observation, KM_SHOW_CHARS if self.records_in(observation) else KM_TEXT_CHARS))
        if len(text) > KM_OBS_LIMIT:
            text = text[:KM_OBS_LIMIT] + '...(cut)'
        return text

    def compare_target(self) -> str | None:
        schema = self.schemas.get(self.roles.get('compare') or '') or {}
        props = schema.get('properties') or {}
        target = next((k for k, v in props.items() if isinstance(v, dict) and 'array' in _km_kinds(v)), None)
        if not target or any((k != target for k in schema.get('required') or [])):
            return None
        return target

    def compare_room(self) -> int:
        tool = self.roles.get('compare') or ''
        spec = ((self.schemas.get(tool) or {}).get('properties') or {}).get(self.compare_target() or '') or {}
        caps = [spec['maxItems']] if isinstance(spec.get('maxItems'), int) and spec['maxItems'] >= 1 else []
        for text in [t['function'].get('description') for t in self.tools if t['function'].get('name') == tool] + [spec.get('description')]:
            said = re.search(COMPARE_SAYS, str(text or ''), re.I)
            if said and 2 <= int(said.group(1)) <= 20:
                caps.append(int(said.group(1)))
        cap = min(caps) if caps else None
        if self.compare_bad:
            room = max(2, min(self.compare_bad - 1, max(self.compare_ok, 4)))
            return min(room, cap) if cap else room
        return cap if cap else max(4, self.compare_ok)


def agent_main(problem_data: dict[str, Any]) -> list[dict[str, Any]]:
    quiet = [{'role': 'assistant', 'content': ''}]
    try:
        episode = Cairn(problem_data)
    except Exception:
        return quiet
    try:
        episode.run()
    except Exception:
        try:
            if not episode.finished:
                episode.finish()
        except Exception:
            pass
    try:
        _v16_stamp_profile(episode)
    except Exception:
        pass
    return list(episode.dialogue) or quiet
__all__ = ['agent_main']
