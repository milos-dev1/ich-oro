"""Quillion shopping clerk.

The episode is a sequence of shifts rather than one open-ended tool chat.
Tool jobs are read from the schemas the store offered. A short model read
names the product fields, then the first search runs from those fields.
One orient call may refine that reading. An empty model object is a miss,
not a plan. After a few misses the clerk keeps shopping from the local reading.

Decline only with catalog evidence: an empty bare search, nothing in stock,
nothing under the budget, or no listing that matches after a real search.
When every opened row conflicts, order the closest in-budget listing, or the
cheapest of that tier when none is in budget. A late clock
places an order when a listing is in hand. It is not evidence that the
catalog lacks the item.

Search queries stay short because the store ranks with BM25. The shopper's
budget and answers are applied to the final pick. Checkout sends every product
line that can be filled, after the listing has been opened and the price and
stock checked. A line that cannot be filled does not hold the others. After a
budget note, an identical order stays held until the lines are rechecked; if
those lines still fit, one submission follows that check.
"""

from __future__ import annotations

import json
import math
import re
import time
from typing import Any

from src.agent.proxy_client import ProxyClient

# Submit models. Routine calls use the cheap one; the spare replaces a model
# the proxy rejects. The strong model is not on the routine path.
CHEAP_MODEL = "anthropic/claude-haiku-5.5"
STRONG_MODEL = "anthropic/claude-sonnet-5.5"
SPARE_MODEL = "openai/gpt-6-luna"

# Keep the look short, then leave steps for the cart and checkout.
INSPECT_GOAL = 34
RESERVE_STEPS = 6
ASK_BY_STEP = 8
ASK_HARD_STEP = 8
MAX_PAGES = 4
BROAD_TOTAL = 40
OPEN_PER_PASS = 4
QUESTION_WIDTH = 2
NARROW_WIDTH = 1
PAGE_OPEN_CAP = 7
STEP_CAP = 40

# The task wall is 280s. Slow model calls blew past it, so ordering starts
# well before that and no new model call is started once little time remains.
ORDER_AT = 220.0
PANIC_AT = 245.0
STRONG_CUTOFF = 190.0
LLM_CUTOFF = 250.0
WALL = 268.0

# Episode purse. A call is charged from the proxy's usage report. A timeout
# or a body with no usage pays a prompt-size estimate, capped, and never the
# max_tokens completion cap (that cap is what emptied a $0.055 purse after
# one or two timeouts in another agent).
PURSE_LIMIT = 0.055
NO_USAGE_CHARGE = 0.0004
PROMPT_CHAR_RATE = 0.0000002
PROMPT_CHARGE_CAP = 0.002
TOKEN_RATE = 0.000002
FAILS_BEFORE_FLOOR = 3

# Reading the request takes reasoning room on some models. These two jobs get
# a wider completion cap; every other job keeps the usual one.
WIDE_CAP = 2000
WIDE_JOBS = frozenset({"extract_items", "orient"})
# The wide readings start only early in the episode, so even a chain of slow
# replies leaves time to search, cart and close before the wall.
READING_END = 90.0

# One question when no model reading names a product.
PRODUCT_QUESTION = "Which item would you like me to find for you?"

CHEAP_TIMEOUT = 40
STRONG_TIMEOUT = 32
STORE_TIMEOUT = 24

# Function words dropped from a product name so the query stays a noun.
# These are grammar, not a catalog of products.
GLUE = frozenset(
    "a an the of for with and or to in on my your some any from by at into onto".split()
)
STOP = frozenset(
    """
    about above after again against all also am an and any are as at be because been
    before being below between both but by can could did do does doing down during
    few for from further had has have having he her here hers herself him
    himself his how i if in into is it its itself just me more most my myself no
    nor not of off on once only or other our ours ourselves out over own same she
    should so some such than that the their theirs them themselves then there these
    they this those through to too under until up very was we were what when where
    which while who whom why will with would you your yours yourself yourselves
    """.split()
)
MIN_QUERY_LEN = 3

# Verbs and fillers that tell the clerk what to do. They are not product words.
_PROCEDURE = frozenset(
    """
    substitute substitutes substituting substitution
    contact contacting contacted
    cancel cancels cancelled cancelling cancellation
    checkout
    budget budgets
    message messages messaging
    offer offers offering
    instead
    unavailable
    replace replacement replacing
    refund refunds
    notify notifying notification
    confirm confirms confirming
    abort
    skip skips
    proceed
    similar
    alternative alternatives
    item items
    something anything
    please
    """.split()
)

# A second look stays on the product. Two follow-up queries, then stop.
RESEARCH_CAP = 2
_PASS_SCORE = 4
_FLOOR_SCORE = 2

# Field roles. The key is a generic word, not a catalog title.
_AREA_WORDS = frozenset(
    "category categories area areas aisle shelf department section class group family taxonomy".split()
)
_BLURB_WORDS = frozenset("description descriptions detail details summary blurb overview body".split())
_TRAIT_WORDS = frozenset(
    "brand maker feature features attribute attributes spec colour color material style finish".split()
)

# Near words for a product noun. Ordinary nouns, not listing titles.
_KIN_GROUPS = (
    frozenset("pc computer desktop".split()),
    frozenset("charger adapter".split()),
    frozenset("phone handset".split()),
    frozenset("laptop notebook".split()),
    frozenset("sofa couch".split()),
    frozenset("tv television".split()),
    frozenset("pants trousers".split()),
)

# Words that name the visit, not a product. A wish or a query built from these is dropped.
_PROCESS_NAMES = frozenset(
    "found brief count counting nothing whole step steps message messages substitute stock wrap otherwise".split()
)
_UNIT_WORDS = frozenset(
    """
    year years month months week weeks day days hour hours minute minutes second seconds
    kg g lb lbs oz hz khz mhz v volt volts w watt watts amp amps mm cm inch inches ft
    """.split()
)

_AMOUNT = r"[$£€]?\s*(\d{1,7}(?:\.\d{1,2})?)(?!\d)"
_NUMBER = r"(\d{1,7}(?:\.\d{1,2})?)(?!\d)"
# The word after a budget phrase is whatever the shopper wrote.
_BUDGET_PHRASE = re.compile(
    rf"\bbudget\b\s*(?:is|of|:|=|equals|now|to)\s*{_AMOUNT}\s*([A-Za-z]+)?",
    re.I,
)
_BUDGET_BARE = re.compile(rf"\bbudget\b\s+{_AMOUNT}\s*([A-Za-z]+)?", re.I)
_SPEND_PHRASE = re.compile(
    rf"\b(?:spend|spending|afford|pay)\b.{{0,40}}?\b(?:at most|no more than|up to|under|below)\b\s*{_AMOUNT}",
    re.I,
)
_CURRENCY_CAP = re.compile(
    r"\b(?:under|below|at most|no more than|up to)\s*[$£€]\s*(\d{1,7}(?:\.\d{1,2})?)",
    re.I,
)
# The suffix is written on the number. A word elsewhere in the sentence is not a cap.
_CENTS_CAP = re.compile(
    rf"\b(?:under|below|at most|no more than|up to)\s*{_NUMBER}\s*(cents?)\b",
    re.I,
)
_TOTAL_CAP = re.compile(
    rf"\b(?:under|below|at most|no more than|up to)\s*{_NUMBER}(?:\s+([A-Za-z]+))?\s*,?\s*\btotal\b",
    re.I,
)
_FLOOR = re.compile(r"\b(?:at least|no less|no fewer|minimum)\b", re.I)
_CAP_WORD = re.compile(r"\b(?:budget|at most|no more|up to|under|below|spend|afford)\b", re.I)
_NEGATED = re.compile(r"^(?:not|no|without|except|unlike|other than)\b\s*(.+)$", re.I)
_MIN_BOUND = re.compile(
    r"(?:>=|>|≥)|\b(?:at least|no less than|no fewer than|minimum|or larger|or bigger|or more)\b",
    re.I,
)
_MAX_BOUND = re.compile(
    r"(?:<=|<|≤)|\b(?:at most|no more than|up to|under|below|less than|maximum|must not exceed|not over|nothing above|not above|no higher than)\b",
    re.I,
)
_UNBUYABLE = re.compile(r"\b(?:out of stock|sold out|unavailable|not available)\b", re.I)
_NARROW_REPLY = re.compile(
    r"\b(?:too|so)\s+(?:many|much)\b"
    r"|\b(?:many|several|multiple)\b.{0,24}\b(?:once|together|questions?)\b"
    r"|\b(?:one|each|first)\b.{0,24}\b(?:at a time|only|then)\b"
    r"|\b(?:do not|don't|dont|cannot|can't|cant|not)\b.{0,20}\b(?:all|together|once|many)\b"
    r"|\bturn\b"
    r"|\b(?:ask|say|mean|explain)\b.{0,16}\bagain\b|\bagain\b.{0,16}\b(?:ask|say|explain)\b",
    re.I,
)


class BudgetReading:
    """A spending cap found in shopper text."""

    def __init__(self, amount: float, unit: str | None) -> None:
        self.amount = amount
        self.unit = unit


class Candidate:
    """One listing the clerk has seen, with whatever fields have been read."""

    def __init__(self, ident: str) -> None:
        self.ident = ident
        self.price: float | None = None
        self.title = ""
        self.fields: list[tuple[str, str]] = []
        self.opened = False
        self.buyable = True
        self.blocked = False


class Wish:
    """One product the shopper asked for, plus what they later revealed."""

    def __init__(self, name: str, quantity: int) -> None:
        self.name = name.strip() or "item"
        self.quantity = quantity if isinstance(quantity, int) and quantity > 0 else 1
        self.shelf = ""
        self.stated: list[str] = []
        self.revealed: list[str] = []
        self.queries: list[str] = []
        self.last_empty = False
        self.last_total: int | None = None
        self.bare_hits = 0
        self.pages_done = False
        self.page_count = 0
        self.step_mark: int | None = None
        self.next_token: Any = None
        self.candidates: list[Candidate] = []
        self.cap: float | None = None


class BasketLine:
    """A cart line tied back to the wish it serves."""

    def __init__(self, wish_index: int, ident: str, quantity: int, price: float | None) -> None:
        self.wish_index = wish_index
        self.ident = ident
        self.quantity = quantity
        self.price = price


class MonotonicClock:
    """Elapsed seconds since the episode started. Not wall-clock time of day."""

    def __init__(self) -> None:
        self._zero = time.monotonic()

    def elapsed(self) -> float:
        return time.monotonic() - self._zero


def as_amount(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        return None
    return number


def whole_number(value: Any, default: int) -> int:
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return int(value)
    if isinstance(value, str) and re.fullmatch(r"\d+", value.strip()):
        return int(value.strip())
    return default


def norm_text(text: Any) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", str(text or "").lower()))


def content_words(name: str) -> list[str]:
    words = []
    for word in re.findall(r"[A-Za-z0-9]+", name):
        if len(word) > 1 and word.lower() not in GLUE:
            words.append(word.lower())
    return words


def search_words(text: str) -> list[str]:
    """Product words only: no function words, and no fragment shorter than 3 letters."""
    words = []
    for word in re.findall(r"[A-Za-z0-9]+", str(text or "")):
        low = word.lower()
        if low in GLUE or low in STOP or low in _PROCEDURE:
            continue
        if re.fullmatch(r"\d+(?:\.\d+)?[a-z]{1,12}", low):
            continue
        if low in unit_tokens(text):
            continue
        if len(low) < MIN_QUERY_LEN and not re.search(r"\d", low):
            # Two-letter product words stay. One-letter fragments do not.
            if len(low) != 2 or not low.isalpha():
                continue
        words.append(low)
    return words


def unit_tokens(text: str) -> set[str]:
    """Letters glued to a number, or the one word after a number that a bound measures.

    '12 spans at most' and '4.2tempo' are measures. '2 bowls' is a count of a product.
    """
    raw = str(text or "")
    found: set[str] = set()
    for match in re.finditer(r"\d+(?:\.\d+)?([A-Za-z]{1,12})", raw):
        found.add(match.group(1).lower())
    # A bound after the word ('12 spans at most') marks that word. A count
    # such as '2 bowls' has no bound, so the word stays a product.
    bound = r"at\s+(?:most|least)|no\s+more|under|below|up\s+to"
    for match in re.finditer(r"\.\d+\s+([A-Za-z]{1,12})\b", raw):
        found.add(match.group(1).lower())
    for match in re.finditer(
        rf"(?<![\d.])\d{{1,4}}\s+([A-Za-z]{{1,12}})\b(?=\s+(?:{bound})\b)",
        raw,
        re.I,
    ):
        found.add(match.group(1).lower())
    return found


def _measured_noun(text: str, noun: str) -> bool:
    words = str(noun or "").split()
    return bool(words) and set(words) <= unit_tokens(text)


def clause_is_process(clause: str) -> bool:
    """A sentence about the visit, not a product to find."""
    raw = str(clause or "")
    if clause_is_instruction(raw):
        return True
    if re.search(r"\bnothing\b.{0,16}\bfound\b", raw, re.I):
        return True
    if re.search(r"\b(?:just\s+)?say\s+so\b", raw, re.I):
        return True
    if re.search(r"\bbrief\b", raw, re.I):
        return True
    if re.search(r"\bwrap\s+up\b", raw, re.I):
        return True
    if re.search(r"\bdoes\s*n.?t\s+count\b", raw, re.I):
        return True
    if re.search(r"\bsubstitut", raw, re.I):
        return True
    if re.search(r"\bstock\b", raw, re.I) and re.search(r"\b(?:if|when|out|offer)\b", raw, re.I):
        return True
    shopping = r"\b(?:need|want|buy|get|find|order|looking\s+for|shopping\s+for)\b"
    if stated_step_cap(raw) is not None and not re.search(shopping, raw, re.I):
        return True
    if stated_message_cap(raw) is not None and not re.search(shopping, raw, re.I):
        return True
    if (
        parse_budget_mention(raw) is not None
        and len(content_words(raw)) <= 6
        and not re.search(shopping, raw, re.I)
    ):
        return True
    return False


def aimed_phrase(clause: str) -> str:
    """Product words from a sentence that says what the shopper is after."""
    if clause_is_process(clause):
        return ""
    text = str(clause or "")
    inverted = re.search(
        r"\b([A-Za-z][A-Za-z0-9'-]*(?:\s+[A-Za-z][A-Za-z0-9'-]*){0,5})\s+(?:is|are)\s+what\b(?:\s+\S+){0,3}\s+after\b",
        text,
        re.I,
    )
    if inverted:
        name = product_head(inverted.group(1)) or product_noun(inverted.group(1))
        if name and norm_text(name) not in _PROCESS_NAMES:
            return name
    forward = re.search(
        r"\b(?:looking\s+for|shopping\s+for|after|need|want|buy|get|find|order)\b\s+(?:an?\s+|the\s+)?(.+)",
        text,
        re.I,
    )
    if not forward:
        return ""
    head = re.split(r"\b(?:where|with|for|and|plus|on|in)\b|[.,;]", forward.group(1), maxsplit=1)[0]
    if re.match(r"what\b", head or "", re.I):
        return ""
    name = product_head(head) or product_noun(head)
    if not name or norm_text(name) in _PROCESS_NAMES:
        return ""
    return name


def hard_requirements(text: str) -> list[str]:
    """Firm 'property has to be value' pairs. A process sentence contributes none."""
    found: list[str] = []
    chunks = re.split(r"[.!?]+", str(text or "")) or [str(text or "")]
    for chunk in chunks:
        if clause_is_process(chunk):
            continue
        for prop, value in re.findall(
            r"\b(?:and\s+)?(?:the\s+)?([A-Za-z][A-Za-z ]{1,32}?)\s+(?:has\s+to|must|needs\s+to)\s+(?:read|be|equal)\s+([^,.;]+)",
            chunk,
            re.I,
        ):
            prop_name = " ".join(prop.split())
            prop_value = " ".join(value.split())
            if not prop_name or not prop_value or len(prop_value) > 40:
                continue
            if norm_text(prop_name) in _PROCESS_NAMES:
                continue
            item = f"{prop_name}: {prop_value}"
            if item not in found and product_constraint(item):
                found.append(item)
        for item in where_constraints(chunk):
            if item not in found and product_constraint(item):
                found.append(item)
    return found


def brief_skips_substitute(text: str) -> bool:
    """The shopper said not to substitute, or said to stop when nothing fits."""
    raw = str(text or "")
    if re.search(r"\b(?:do not|don't|dont|never|no)\b.{0,30}\bsubstitut", raw, re.I):
        return True
    if re.search(r"\bnothing\b.{0,16}\bfound\b", raw, re.I):
        return True
    if re.search(r"\b(?:just\s+)?say\s+so\b", raw, re.I):
        return True
    if re.search(r"\btell\s+me\b", raw, re.I):
        return True
    if re.search(r"\bif\s+nothing\b", raw, re.I):
        return True
    return False


def clause_is_instruction(clause: str) -> bool:
    """A sentence about what to do, not a product to find."""
    raw = str(clause or "")
    if re.search(r"\b(?:if|should|when|unless|otherwise)\b", raw, re.I) and any(
        word in _PROCEDURE for word in re.findall(r"[A-Za-z0-9]+", raw.lower())
    ):
        return True
    tokens = [
        word
        for word in re.findall(r"[A-Za-z0-9]+", raw.lower())
        if word not in STOP and word not in GLUE and len(word) > 2
    ]
    if not tokens:
        return False
    hits = sum(1 for word in tokens if word in _PROCEDURE)
    return hits > 0 and hits * 2 >= len(tokens)


# A trailing container word is not the product. The noun is the word before it.
_PACKAGING = frozenset(
    "box case kit set piece unit pair bundle carton sleeve bottle jar tin tube roll pouch wrap packet".split()
)


def head_noun(name: str) -> str:
    """Product word from the name. A packaging tail is not the noun."""
    words = [word for word in search_words(name) if word not in _PACKAGING]
    if not words:
        words = search_words(name)
    return words[-1] if words else ""


def _noun_forms(word: str) -> set[str]:
    forms = {word}
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        forms.add(word[:-1])
    elif len(word) > 2 and word.isalpha():
        forms.add(word + "s")
    return forms


def _kin_forms(word: str) -> set[str]:
    """The noun, a plural, and a few near words."""
    seeds = set(_noun_forms(word))
    for group in _KIN_GROUPS:
        if word in group or any(form in group for form in seeds):
            seeds |= group
    forms = set(seeds)
    for seed in seeds:
        forms |= _noun_forms(seed)
    return forms


def _content_tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", str(text or "").lower()))


def _field_bucket(key: str) -> str:
    words = set(norm_text(key).split())
    if words & _AREA_WORDS:
        return "area"
    if words & _BLURB_WORDS:
        return "blurb"
    if words & _TRAIT_WORDS:
        return "trait"
    if words & {"title", "name"}:
        return "title"
    return "other"


def _productish(tokens: set[str]) -> bool:
    for tok in tokens:
        if tok.isdigit() or tok in STOP or tok in GLUE or tok in _PROCEDURE:
            continue
        if len(tok) >= 4:
            return True
    return False


def _part_code(token: str) -> bool:
    """A compact model code. A hyphenated listing id is not one."""
    text = str(token or "").strip()
    if not looks_like_id(text):
        return False
    return "-" not in text and "_" not in text


def _bare_code(text: str) -> bool:
    """A query that is only a part number or model code."""
    parts = str(text or "").split()
    return bool(parts) and all(_part_code(part) for part in parts)


def query_blocked(text: str) -> bool:
    """A code, a range, or a bare unit. Not a product query."""
    raw = " ".join(str(text or "").split())
    if not raw:
        return True
    if _part_code(raw) or (looks_like_id(raw) and re.search(r"\d", raw)):
        return True
    if re.fullmatch(r"(?i)\d+(?:\.\d+)?(?:\s*-\s*\d+(?:\.\d+)?)?[a-z]{0,8}", raw):
        return True
    if re.fullmatch(r"(?i)\d+(?:\.\d+)?-[a-z]{1,12}", raw):
        return True
    if re.fullmatch(r"(?i)[a-z]{1,12}-\d[\w-]*", raw):
        return True
    words = re.findall(r"[a-z0-9]+", raw.lower())
    useful = [
        word
        for word in words
        if not word.isdigit() and word not in _UNIT_WORDS and not _part_code(word) and len(word) >= 3
    ]
    if not useful and any(ch.isdigit() for ch in raw):
        return True
    return False


def item_query_options(name: str, attributes: list[str] | None = None) -> list[str]:
    """Queries from the product fields: the name, a shorter name, the noun, then one attribute."""
    words = [word for word in _product_words(name) if not _part_code(word)]
    if not words:
        return []
    options: list[str] = []

    def add(text: str) -> None:
        cleaned = " ".join(str(text or "").split())
        if cleaned and cleaned not in options and not query_blocked(cleaned) and _keeps_product(name, cleaned):
            options.append(cleaned)

    add(" ".join(words[:4]))
    if len(words) >= 2:
        add(" ".join(words[-2:]))
    head = head_noun(name) or words[-1]
    add(head)
    for raw in attributes or []:
        _prop, value = split_constraint(raw)
        extra = [word for word in search_words(value or raw) if not _part_code(word)]
        if extra and head:
            add(f"{extra[0]} {head}")
    return options


def listing_score(wish: Wish, cand: Candidate) -> int:
    """How well a listing names the product.

    The head noun, a near word, or the category may sit in the title or in
    another field. Attribute words add to the score. A part number does not.
    """
    noun = head_noun(wish.name)
    if not noun:
        return 0
    forms = _kin_forms(noun)
    buckets = {
        "title": _content_tokens(cand.title),
        "area": set(),
        "blurb": set(),
        "trait": set(),
        "other": set(),
    }
    for key, value in cand.fields:
        text = str(value or "").strip()
        if text and text == str(cand.ident or "").strip():
            continue
        buckets[_field_bucket(key)] |= _content_tokens(text)
    score = 0
    if forms & buckets["title"]:
        score += 5
    if forms & buckets["area"]:
        score += 5
    for name in ("blurb", "trait", "other"):
        if forms & buckets[name]:
            score += 2
            break
    everywhere: set[str] = set()
    for tokens in buckets.values():
        everywhere |= tokens
    for word in search_words(wish.name)[:-1]:
        if _kin_forms(word) & everywhere:
            score += 1
    attr_tokens: set[str] = set()
    for constraint in merge_constraints(wish.stated, wish.revealed):
        _prop, value = split_constraint(constraint)
        for word in search_words(value):
            if not _part_code(word):
                attr_tokens.add(word)
    if attr_tokens:
        overlap = {word for word in attr_tokens if word in everywhere or _kin_forms(word) & everywhere}
        if len(overlap) >= 2:
            score += 4
        elif overlap:
            score += 1
    return score


def row_unlabeled(cand: Candidate) -> bool:
    """A row with no product words is not evidence of a different product."""
    if _productish(_content_tokens(cand.title)):
        return False
    for key, value in cand.fields:
        if _field_bucket(key) == "area" and _productish(_content_tokens(value)):
            return False
    return True


def noun_hit(wish: Wish, cand: Candidate) -> bool:
    """The head noun or a near word appears in the title or in any field."""
    noun = head_noun(wish.name)
    if not noun:
        return False
    forms = _kin_forms(noun)
    tokens = _content_tokens(cand.title)
    for _key, value in cand.fields:
        tokens |= _content_tokens(value)
    return bool(forms & tokens)


def core_hit(wish: Wish, cand: Candidate) -> bool:
    """The product noun, singular or plural, is in the title, category, or description."""
    noun = head_noun(wish.name)
    if not noun:
        return False
    forms = _noun_forms(noun)
    tokens = _content_tokens(cand.title)
    for key, value in cand.fields:
        if _field_bucket(key) in {"title", "area", "blurb"}:
            tokens |= _content_tokens(value)
    return bool(forms & tokens)


def product_noun(name: str) -> str:
    """Short product noun: the last one or two product words of the line."""
    words = search_words(name)
    if not words:
        return ""
    if len(words) <= 2:
        return " ".join(words)
    return " ".join(words[-2:])


def clause_is_product(clause: str) -> bool:
    """A product line is short. A story sentence is not a search."""
    tokens = re.findall(r"[A-Za-z0-9]+", str(clause or ""))
    if not tokens or len(tokens) > 8:
        return False
    return bool(search_words(clause))


def product_head(text: str) -> str:
    """Up to four product words. A comma keeps the words in front of it."""
    raw = str(text or "")
    if "," in raw:
        raw = raw.split(",", 1)[0]
    words = search_words(raw)
    if not words:
        return ""
    return " ".join(words[:4])


def where_constraints(text: str) -> list[str]:
    """Each 'the <property> is <value>' in the same sentence as the where-clause."""
    found: list[str] = []
    sentence = re.split(r"[.?!]", str(text or ""), maxsplit=1)[0]
    for prop, value in re.findall(
        r"\b(?:where\s+)?the\s+([A-Za-z][A-Za-z ]{0,40}?)\s+is\s+(.+?)(?=\s+and\s+the\s+|\s+for\s+me\b|,|[.;?]|$)",
        sentence,
        re.I,
    ):
        prop_name = " ".join(prop.split())
        prop_value = " ".join(value.split())
        if prop_name and prop_value:
            found.append(f"{prop_name}: {prop_value}")
    return found


def count_x_line(segment: str) -> tuple[str, int, list[str]] | None:
    """A counted 'N x product' line is one wish, plus a where-clause when it has one."""
    match = re.search(r"\b(\d{1,2})\s*x\s+(.+)", str(segment or ""), re.I)
    if not match:
        return None
    number = int(match.group(1))
    if not 1 <= number <= 24:
        return None
    rest = match.group(2).strip()
    where_at = re.search(r"\bwhere\s+the\b", rest, re.I)
    stated: list[str] = []
    if where_at:
        head = rest[: where_at.start()]
        stated = where_constraints(rest[where_at.start() :])
    else:
        head = re.split(r",|\(|\bfor\b", rest, maxsplit=1)[0]
    name = product_head(head)
    if not name:
        return None
    return name, number, stated


def named_line(clause: str) -> tuple[str, str | None]:
    """Product noun from a shopping-verb object, plus a 'where the X is Y' property.

    A sentence that never names that object is not a product. Conversational
    leftovers are not searched.
    """
    match = re.search(
        r"\b(?:carry|need|want|buy|get|order|looking for)\b\s+(.+?)\s+where\s+the\s+([A-Za-z][A-Za-z ]{0,40}?)\s+is\s+([^.,;?]+)",
        str(clause or ""),
        re.I,
    )
    if match:
        name = product_head(match.group(1)) or product_noun(match.group(1))
        if not name:
            return "", None
        return name, f"{match.group(2).strip()}: {match.group(3).strip()}"
    frame = re.search(
        r"\b(?:carry|need|want|buy|get|find|grab|looking for)\b\s+(?:an?\s+)?(.+)",
        str(clause or ""),
        re.I,
    )
    if not frame:
        return "", None
    if re.search(r"\bto\s*$", str(clause or "")[: frame.start()], re.I):
        return "", None
    head = re.split(r"\b(?:where|with|for|and|plus|on|in)\b|[.,;]", frame.group(1), maxsplit=1)[0]
    name = product_head(head) or product_noun(head)
    if not name:
        return "", None
    return name, None


def bare_product_line(line: str) -> str:
    """A physical line that is only a product name, with no conversational words."""
    cleaned = re.sub(r"^\s*\d{1,2}[.)]\s+", "", str(line or "").strip())
    cleaned = re.split(r"\b(?:with|for|in)\b", cleaned, maxsplit=1)[0]
    if re.search(r"\b(?:steps?|messages?|cents?|pennies|budget)\b", cleaned, re.I):
        return ""
    head = cleaned.split(",", 1)[0]
    tokens = re.findall(r"[A-Za-z0-9]+", head)
    if not 1 <= len(tokens) <= 6:
        return ""
    words = search_words(head)
    if len(words) != len(tokens) or not words:
        return ""
    return " ".join(words[:4])


def _product_words(name: str) -> list[str]:
    """Search words with a packaging tail removed, so a follow-up keeps the noun."""
    words = [word for word in search_words(name) if word not in _PACKAGING]
    return words or search_words(name)


def bare_queries(name: str) -> list[str]:
    """Noun queries from longer to shorter, so an empty result can drop a word."""
    words = _product_words(name)
    if not words:
        noun = product_noun(name)
        return [noun] if noun else []
    options: list[str] = []
    if len(words) <= 4:
        options.append(" ".join(words))
    if len(words) >= 2:
        tail = " ".join(words[-2:])
        if tail not in options and not _lone_generic(tail):
            options.append(tail)
    head = head_noun(name)
    if head and not _lone_generic(head):
        options.append(head)
    if len(words) >= 2 and words[-2] not in options and not _lone_generic(words[-2]):
        options.append(words[-2])
    unique: list[str] = []
    for option in options:
        if option not in unique and _keeps_product(name, option):
            unique.append(option)
    return unique


def _lone_generic(text: str) -> bool:
    words = search_words(text)
    return len(words) == 1 and words[0] in _PACKAGING


def _keeps_product(name: str, query: str) -> bool:
    """A follow-up keeps the product noun and is not a lone packaging word."""
    if _lone_generic(query):
        return False
    noun = head_noun(name)
    words = search_words(query)
    if not words:
        return False
    if not noun:
        return True
    return any(word in _noun_forms(noun) or noun in _noun_forms(word) for word in words)


def short_query(noun: str, value: str | None = None) -> str:
    """A BM25 query: the noun plus at most one concrete value word."""
    parts = [part for part in str(noun or "").split() if part]
    if value and bound_kind(value) is None:
        extra = search_words(value)
        if extra and len(extra) <= 3:
            parts = extra[:1] + parts
    return " ".join(parts[:4])


def next_query(
    name: str,
    tried: list[str],
    *,
    last_empty: bool,
    last_total: int | None,
    value: str | None,
    mismatched: bool = False,
) -> str | None:
    """Choose the next short query.

    Start with the noun. Drop a word when that returns nothing or the rows
    are a different product. Add one value word only when the noun search
    is too broad to read.
    """
    options = bare_queries(name)
    if not options:
        return None
    if not tried:
        return options[0]
    if last_empty or mismatched:
        for option in options:
            if option not in tried:
                return option
        return None
    if last_total is not None and last_total > BROAD_TOTAL and value:
        words = content_words(name)
        one = words[-1] if words else options[-1]
        richer = short_query(one, value)
        if richer and richer not in tried:
            return richer
    return None


def bare_exhausted(name: str, tried: list[str], hits: int) -> bool:
    options = bare_queries(name)
    return bool(options) and hits <= 0 and all(opt in tried for opt in options)


def first_number(text: str) -> float | None:
    match = re.search(r"\d+(?:\.\d+)?", str(text or "").replace(",", ""))
    if not match:
        return None
    try:
        number = float(match.group(0))
    except ValueError:
        return None
    if not math.isfinite(number):
        return None
    return number


def _clean_unit(unit: str | None) -> str | None:
    if not unit:
        return None
    return unit.lower()


def _reading_from(match: re.Match[str], amount_group: int = 1, unit_group: int | None = 2) -> BudgetReading | None:
    amount = as_amount(float(match.group(amount_group)))
    if amount is None:
        return None
    unit = None
    if unit_group is not None and match.lastindex and match.lastindex >= unit_group:
        unit = _clean_unit(match.group(unit_group))
    return BudgetReading(amount, unit)


def _budget_in_chunk(chunk: str) -> BudgetReading | None:
    if _FLOOR.search(chunk) and not _CAP_WORD.search(chunk):
        return None
    for pattern, groups in (
        (_BUDGET_PHRASE, (1, 2)),
        (_BUDGET_BARE, (1, 2)),
        (_SPEND_PHRASE, (1, None)),
        (_CURRENCY_CAP, (1, None)),
        (_CENTS_CAP, (1, 2)),
        (_TOTAL_CAP, (1, 2)),
    ):
        match = pattern.search(chunk)
        if not match:
            continue
        amount_group, unit_group = groups
        return _reading_from(match, amount_group, unit_group)
    return None


def parse_budget_mention(text: str) -> BudgetReading | None:
    """Read a total spending cap. A minimum ("at least 10") is not a cap.

    The number has to be governed by a budget or spend phrase, a currency
    mark, or a cents suffix on that number. A money word elsewhere in the
    sentence does not count, and a bare quantity does not count.
    """
    if not text or not str(text).strip():
        return None
    chunks = re.split(r"[\n;]+|(?<=[.!?])\s+", str(text))
    for chunk in chunks:
        if not chunk.strip():
            continue
        reading = _budget_in_chunk(chunk)
        if reading is not None:
            return reading
    return None


def reply_is_garbled(text: str) -> bool:
    """Too few letters to be an answer. That does not narrow the next question."""
    raw = str(text or "").strip()
    if not raw:
        return True
    return len(re.findall(r"[A-Za-z]", raw)) < 2


def reply_narrows(text: str) -> bool:
    """A refusal to answer several things at once."""
    raw = str(text or "").strip()
    if reply_is_garbled(raw):
        return False
    return bool(_NARROW_REPLY.search(raw))


def cap_question_properties(labels: list[str], *, narrowed: bool) -> list[str]:
    """Keep at most two properties, or one after a refusal to answer several at once."""
    width = NARROW_WIDTH if narrowed else QUESTION_WIDTH
    kept: list[str] = []
    seen: set[str] = set()
    for label in labels:
        cleaned = " ".join(str(label or "").split())
        if not cleaned:
            continue
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        kept.append(cleaned)
        if len(kept) >= width:
            break
    return kept


def question_sentence(product: str, labels: list[str]) -> str:
    noun = product_noun(product) or "item"
    if len(labels) == 1:
        return f"What {labels[0]} do you need for the {noun}?"
    if len(labels) >= 2:
        return f"What {labels[0]} or {labels[1]} do you need for the {noun}?"
    return f"What should I match on the {noun}?"


def choice_question(product: str, options: list[str]) -> str:
    """Ask with values taken from listings. The property name stays off the message."""
    noun = product_noun(product) or "item"
    shown = [" ".join(str(option or "").split()) for option in options if str(option or "").strip()]
    shown = shown[:2]
    if len(shown) >= 2:
        return f"For the {noun}, would you rather {shown[0]} or {shown[1]}?"
    if len(shown) == 1:
        return f"For the {noun}, would {shown[0]} work?"
    return f"What is the most you want to spend on the {noun}?"


def split_constraint(text: str) -> tuple[str, str]:
    prop, _, value = str(text or "").partition(":")
    return prop.strip(), value.strip()


def merge_constraints(stated: list[str], revealed: list[str]) -> list[str]:
    """Revealed answers override a stated constraint on the same property."""
    chosen: dict[str, str] = {}
    order: list[str] = []
    for raw in list(stated) + list(revealed):
        prop, value = split_constraint(raw)
        key = norm_text(prop)
        if not key or not value:
            continue
        if key not in chosen:
            order.append(key)
        chosen[key] = f"{prop}: {value}"
    return [chosen[key] for key in order]


def peel_negation(value: str) -> tuple[bool, str]:
    match = _NEGATED.match(value.strip())
    if not match:
        return False, value.strip()
    return True, match.group(1).strip()


def _plain_value(value: str) -> str:
    """Drop a parenthetical aside so the value itself can be matched."""
    return " ".join(re.sub(r"\([^)]*\)", " ", str(value or "")).split())


def _stem_token(word: str) -> str:
    text = word.lower()
    if len(text) > 5 and text.endswith("ing"):
        text = text[:-3]
    elif len(text) > 4 and text.endswith("ed"):
        text = text[:-2]
    elif len(text) > 4 and text.endswith("es"):
        text = text[:-2]
    elif len(text) > 3 and text.endswith("s") and not text.endswith("ss"):
        text = text[:-1]
    if len(text) > 4 and text.endswith("y"):
        text = text[:-1]
    return text


def value_hit(hay: str, needle: str) -> bool:
    """Phrase match, or the same word stem (embroidery and embroidered)."""
    if contains_phrase(hay, needle):
        return True
    need = [_stem_token(word) for word in needle.split() if word]
    if not need or any(len(word) < 4 for word in need):
        return False
    stems = {_stem_token(word) for word in hay.split() if word}
    return all(word in stems for word in need)


def product_constraint(text: str) -> bool:
    """A product property. A message limit, a step limit, or a substitute note is not one."""
    prop, value = split_constraint(text)
    blob = f"{prop} {value}"
    if re.search(r"\b(?:messages?|steps?)\b", blob, re.I):
        return False
    if re.search(r"\bsubstitut", blob, re.I):
        return False
    key = norm_text(prop)
    if key in _PROCESS_NAMES or key in _PROCEDURE:
        return False
    return bool(key and value)


def bound_kind(value: str, prop: str = "") -> str | None:
    """A numeric floor or cap, including symbols and a max/min key."""
    text = _plain_value(value)
    if first_number(text) is None:
        return None
    prop_words = set(norm_text(prop).replace("_", " ").split())
    minimum = bool(_MIN_BOUND.search(text)) or bool(prop_words & {"min", "minimum"})
    maximum = bool(_MAX_BOUND.search(text)) or bool(prop_words & {"max", "maximum"})
    if maximum and not minimum:
        return "max"
    if minimum and not maximum:
        return "min"
    if maximum:
        return "max"
    return None


def looks_like_id(token: str) -> bool:
    """A listing token: no spaces, a digit, and a letter or a hyphen."""
    text = str(token or "").strip()
    if len(text) < 4 or any(ch.isspace() for ch in text):
        return False
    if not re.search(r"\d", text):
        return False
    return bool(re.search(r"[A-Za-z]", text) or "-" in text or "_" in text)


def is_note(value: str) -> bool:
    """Long prose on a listing. A short attribute value is not a note."""
    text = " ".join(str(value or "").split())
    if len(text) < 48 or len(text.split()) < 8:
        return False
    return sum(1 for ch in text if ch.isalpha()) >= 24


def has_note(cand: Candidate) -> bool:
    return any(is_note(raw) for _key, raw in cand.fields)


def id_tokens(text: str) -> list[str]:
    found: list[str] = []
    for match in re.finditer(r"\b[A-Za-z0-9][A-Za-z0-9_-]{3,}\b", str(text or "")):
        token = match.group(0)
        if looks_like_id(token) and token not in found:
            found.append(token)
    return found


def _name_token(text: str) -> bool:
    if len(text) < 4 or not text.isalpha():
        return False
    if text.isupper() or text.islower():
        return False
    return any(ch.isupper() for ch in text)


def _party_value(key: str, value: str) -> bool:
    """A short catalog name that is not an id, a price, or a page token."""
    if _hits(_wordset(key), _STRONG_ID | _PRICE_WORDS | _PAGE_WORDS | _QTY_WORDS):
        return False
    text = " ".join(str(value or "").split())
    if not text or is_note(text) or re.fullmatch(r"\d+(?:\.\d+)?", text):
        return False
    parts = text.split()
    if not 1 <= len(parts) <= 4:
        return False
    if len(parts) >= 2 and len(text) >= 6:
        return True
    return len(parts) == 1 and _name_token(text)


def _token_in(text: str, token: str) -> bool:
    if not token:
        return False
    return bool(re.search(rf"(?<![A-Za-z0-9_-]){re.escape(token)}(?![A-Za-z0-9_-])", text))


def catalog_mentions(text: str, wishes: list[Wish]) -> list[str]:
    """Id, title, or seller-like value in text that matches a listing already seen."""
    raw = str(text or "")
    norm = norm_text(raw)
    if not norm:
        return []
    padded = f" {norm} "
    names = {norm_text(wish.name) for wish in wishes if norm_text(wish.name)}
    found: list[str] = []
    seen: set[str] = set()

    def add(query: str) -> None:
        cleaned = " ".join(str(query or "").split())
        key = norm_text(cleaned) or cleaned.casefold()
        if not key or key in seen or key in names:
            return
        seen.add(key)
        found.append(cleaned)

    for wish in wishes:
        for cand in wish.candidates:
            ident = str(cand.ident or "").strip()
            if looks_like_id(ident) and _token_in(raw, ident):
                add(ident)
            title = " ".join(str(cand.title or "").split())
            title_key = norm_text(title)
            if (
                title_key
                and title_key not in names
                and len(title.split()) >= 2
                and len(title) >= 8
                and title_key in norm
            ):
                add(title)
            for key, value in cand.fields:
                token = " ".join(str(value or "").split())
                if looks_like_id(token) and _token_in(raw, token):
                    add(token)
                if not _party_value(key, value):
                    continue
                value_key = norm_text(token)
                if value_key and f" {value_key} " in padded:
                    add(token)
    return found


def note_mentions(text: str, wishes: list[Wish]) -> list[str]:
    """Listing prose is not a search. Codes and ranges stay on the page."""
    del text, wishes
    return []


def mention_query(text: str) -> str:
    raw = " ".join(str(text or "").split())
    if not raw or query_blocked(raw):
        return ""
    if looks_like_id(raw):
        return raw[:80]
    words = [word for word in search_words(raw) if not _part_code(word) and not query_blocked(word)]
    if not words:
        return ""
    cleaned = " ".join(words[:4])
    if query_blocked(cleaned):
        return ""
    return cleaned


def needs_reference(value: str, wishes: list[Wish] | None = None) -> bool:
    """True when the text names a listing or seller already present in the catalog."""
    if not wishes:
        return False
    return bool(catalog_mentions(value, wishes))


def contains_phrase(hay: str, needle: str) -> bool:
    if not needle:
        return False
    return f" {needle} " in f" {hay} "


def matching_fields(cand: Candidate, prop: str) -> list[tuple[str, str]]:
    want = [word for word in norm_text(prop).split() if len(word) > 1]
    if not want:
        return []
    exact: list[tuple[str, str]] = []
    cover: list[tuple[str, str]] = []
    for key, value in cand.fields:
        have = [word for word in norm_text(key).split() if len(word) > 1]
        if not have:
            continue
        if have == want:
            exact.append((key, value))
        elif all(word in have for word in want) or all(word in want for word in have):
            cover.append((key, value))
    return exact or cover


def constraint_status(cand: Candidate, constraint: str, wishes: list[Wish] | None = None) -> str:
    """'yes', 'no', or 'unsure'. Missing evidence stays unsure."""
    prop, value = split_constraint(constraint)
    if not prop or not value or not product_constraint(constraint):
        return "unsure"
    value = _plain_value(value)
    kind = bound_kind(value, prop)
    keys = matching_fields(cand, prop)
    # A field that states this property is compared directly. A cross-listing
    # pointer only stays open when the page never states the property.
    if wishes and needs_reference(value, wishes) and not keys:
        return "unsure"
    if kind is not None:
        number = first_number(value)
        found = [first_number(field_value) for _, field_value in keys]
        found = [item for item in found if item is not None]
        prop_words = set(norm_text(prop).replace("_", " ").split())
        if not found and cand.price is not None and prop_words & {"price", "cost", "max", "min"}:
            found = [cand.price]
        if number is None or not found:
            return "unsure"
        if kind == "min":
            return "yes" if any(item + 1e-9 >= number for item in found) else "no"
        strict = bool(re.search(r"<(?!=)", value)) and not re.search(r"<=", value)
        if strict:
            return "yes" if any(item < number - 1e-9 for item in found) else "no"
        return "yes" if any(item <= number + 1e-9 for item in found) else "no"
    negated, target = peel_negation(value)
    needle = norm_text(target if negated else value)
    if not needle:
        return "unsure"
    haystacks = [norm_text(field_value) for _, field_value in keys] if keys else [norm_text(field_value) for _, field_value in cand.fields]
    title = norm_text(cand.title)
    if keys:
        hit = any(value_hit(hay, needle) for hay in haystacks)
        if negated:
            return "no" if hit else "yes"
        return "yes" if hit else "no"
    hit = value_hit(title, needle) or any(value_hit(hay, needle) for hay in haystacks)
    if negated:
        return "no" if hit else "unsure"
    return "yes" if hit else "unsure"


def _unit_same(left: str, right: str) -> bool:
    if not left or not right:
        return left == right
    return left == right or left.startswith(right) or right.startswith(left)


def measurement_conflict(cand: Candidate, constraint: str) -> bool:
    """A stated measure in the title or description that is a different value."""
    prop, value = split_constraint(constraint)
    needle = norm_text(value).replace(" ", "")
    match = re.fullmatch(r"(\d+(?:\.\d+)?)([a-z]+)?", needle)
    if not match or not prop:
        return False
    wanted_num, unit = match.group(1), match.group(2) or ""
    prop_words = [word for word in norm_text(prop).split() if len(word) > 2 and word not in STOP and word not in GLUE]
    if not prop_words:
        return False
    head = prop_words[-1]
    chunks = [cand.title]
    chunks.extend(raw for _key, raw in cand.fields)
    tokens = norm_text(" ".join(chunks)).split()
    if head not in tokens:
        return False
    if contains_phrase(" ".join(tokens), norm_text(value)):
        return False

    def read_at(index: int) -> tuple[str, str] | None:
        token = tokens[index]
        found = re.fullmatch(r"(\d+(?:\.\d+)?)([a-z]*)", token)
        if not found:
            return None
        number, suffix = found.group(1), found.group(2)
        if suffix:
            return number, suffix
        if index + 1 < len(tokens) and tokens[index + 1] in _UNIT_WORDS:
            return number, tokens[index + 1]
        return number, ""

    for index, token in enumerate(tokens):
        if token != head:
            continue
        for follow in range(index + 1, min(index + 6, len(tokens))):
            reading = read_at(follow)
            if reading is None:
                continue
            number, suffix = reading
            if unit and suffix and not _unit_same(unit, suffix):
                continue
            if unit and not suffix:
                continue
            if number == wanted_num and _unit_same(unit, suffix):
                return False
            if _unit_same(unit, suffix):
                return True
    return False


def within_spend(price: float | None, quantity: int, budget_left: float | None) -> bool:
    if budget_left is None or price is None:
        return True
    if price < 0 or quantity <= 0:
        return False
    return price * quantity <= budget_left + 1e-6


def listing_status(
    cand: Candidate,
    constraints: list[str],
    budget_left: float | None,
    quantity: int,
    wishes: list[Wish] | None = None,
) -> str:
    if not cand.buyable or cand.blocked:
        return "no"
    if cand.price is not None and not within_spend(cand.price, quantity, budget_left):
        return "no"
    states = [constraint_status(cand, constraint, wishes) for constraint in constraints]
    if any(state == "no" for state in states):
        return "no"
    if any(state == "unsure" for state in states):
        return "unsure"
    return "yes"


def measure_number(cand: Candidate, measure: str) -> float | None:
    if not measure:
        return None
    for key, value in matching_fields(cand, measure):
        number = first_number(value)
        if number is not None:
            return number
    return None


def choose_listing(
    candidates: list[Candidate],
    constraints: list[str],
    *,
    pick: str,
    measure: str,
    budget_left: float | None,
    quantity: int,
) -> Candidate | None:
    """Pick a listing that does not contradict stated or revealed constraints."""
    ranked = rank_candidates(
        candidates,
        constraints,
        pick=pick,
        measure=measure,
        budget_left=budget_left,
        quantity=quantity,
    )
    return ranked[0] if ranked else None


def order_fingerprint(lines: list[BasketLine]) -> tuple[tuple[int, str, int], ...]:
    rows = [(line.wish_index, str(line.ident), int(line.quantity)) for line in lines]
    return tuple(sorted(rows))


def repeat_order_blocked(
    prior: tuple[tuple[int, str, int], ...] | None,
    proposed: tuple[tuple[int, str, int], ...],
    budget_note_pending: bool,
) -> bool:
    """The same lines may not be submitted again after a mid-task budget note."""
    if not budget_note_pending or prior is None:
        return False
    return prior == proposed


def basket_gaps(wishes: list[Wish], lines: list[BasketLine]) -> list[int]:
    """Wish indexes whose cart quantity is still short of the request."""
    covered = {index: 0 for index in range(len(wishes))}
    for line in lines:
        if line.wish_index in covered and line.quantity > 0:
            covered[line.wish_index] += line.quantity
    missing = []
    for index, wish in enumerate(wishes):
        if covered.get(index, 0) < wish.quantity:
            missing.append(index)
    return missing


def deadline_forces_order(
    elapsed: float,
    have_listing: bool,
    *,
    order_at: float = ORDER_AT,
    panic_at: float = PANIC_AT,
) -> bool:
    """Once time is short, an affordable listing becomes an order.

    Having nothing in hand does not invent an order; the caller may still
    look once more. The clock itself is not a reason to decline.
    """
    if not have_listing:
        return False
    return elapsed >= order_at or elapsed >= panic_at


def _closeness(cand: Candidate, constraints: list[str]) -> tuple[int, int]:
    nos = 0
    yeses = 0
    for constraint in constraints:
        state = constraint_status(cand, constraint)
        if state == "no":
            nos += 1
        elif state == "yes":
            yeses += 1
    return nos, -yeses


def best_effort_listing(
    candidates: list[Candidate],
    constraints: list[str],
    *,
    budget_left: float | None,
    quantity: int,
) -> Candidate | None:
    """Closest in-budget listing, or the cheapest of that tier when none is in budget."""
    pool = [cand for cand in candidates if cand.buyable and not cand.blocked]
    if not pool:
        return None
    in_budget = [cand for cand in pool if within_spend(cand.price, quantity, budget_left)]

    def priced(cand: Candidate) -> tuple:
        return (cand.price is None, cand.price or 0.0, cand.ident)

    if in_budget:
        in_budget.sort(key=lambda cand: (*_closeness(cand, constraints), *priced(cand)))
        return in_budget[0]
    best = min(_closeness(cand, constraints) for cand in pool)
    closest = [cand for cand in pool if _closeness(cand, constraints) == best]
    closest.sort(key=priced)
    return closest[0]


def decline_allowed(*, proof: str, clock_pressed: bool, steps_pressed: bool) -> bool:
    """Decline only on positive evidence the catalog cannot fill the request.

    ``proof`` is ``none``, ``empty_catalog``, ``out_of_stock``, ``over_budget``,
    or ``no_match``. Conflict across opened rows is not a decline. Running out
    of time or steps does not turn ``none`` into a decline. A finished bare
    search that returned no rows is evidence even if the clock is also late.
    Out of stock, nothing under the budget, and no match after a real search
    are evidence on their own.
    """
    del clock_pressed, steps_pressed
    if proof in ("empty_catalog", "out_of_stock", "over_budget", "no_match"):
        return True
    return False



def call_charge(usage: Any, prompt_chars: int, max_tokens: int = 0) -> float:
    """Dollars to add for one model call.

    Reported usage.cost wins. Token counts are priced only when the proxy
    omitted the dollar cost. No usage at all (timeout, transport error, empty
    body) pays at most a prompt-size estimate, and never more than a small
    fixed amount. max_tokens is the request cap and is not a charge.
    """
    del max_tokens
    if isinstance(usage, dict):
        cost = usage.get("cost")
        if isinstance(cost, (int, float)) and not isinstance(cost, bool) and math.isfinite(float(cost)) and float(cost) >= 0:
            return float(cost)
        counted = 0
        saw_tokens = False
        for piece in (usage.get("prompt_tokens"), usage.get("completion_tokens")):
            if isinstance(piece, bool) or not isinstance(piece, (int, float)):
                continue
            if piece < 0 or not math.isfinite(float(piece)):
                continue
            saw_tokens = True
            counted += int(piece)
        if saw_tokens:
            return min(PROMPT_CHARGE_CAP, counted * TOKEN_RATE)
    estimate = min(PROMPT_CHARGE_CAP, max(0, int(prompt_chars)) * PROMPT_CHAR_RATE)
    if estimate <= 0:
        return NO_USAGE_CHARGE
    return min(NO_USAGE_CHARGE, estimate)


def _wordset(text: Any) -> set[str]:
    raw = re.sub(r"([a-z])([A-Z])", r"\1 \2", str(text or ""))
    return {word.lower() for word in re.findall(r"[A-Za-z0-9]+", raw) if word}


def _param_specs(schema: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(schema, dict):
        return {}
    props = schema.get("properties")
    if not isinstance(props, dict):
        return {}
    return {str(key): spec if isinstance(spec, dict) else {} for key, spec in props.items()}


def _enums(spec: dict[str, Any]) -> list[str]:
    raw = spec.get("enum")
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw if isinstance(item, str)]


# Plain verbs only. A renamed tool is recognized from its parameter shape.
_SEARCH_VERBS = frozenset("search find look list".split())
_ASK_VERBS = frozenset("message ask reply".split())
_CART_VERBS = frozenset("add cart".split())
_BUY_VERBS = frozenset("buy checkout order purchase pay".split())
_STOP_VERBS = frozenset("decline refuse cancel stop".split())
_ENUM_HALT = _STOP_VERBS | frozenset("discard remove drop minus delete subtract pass".split())
_QUERY_HINTS = frozenset("query text keyword phrase word words".split())
_STRONG_ID = frozenset("id sku code ref".split())
_QTY_WORDS = frozenset("qty quantity count amount".split())
_PAGE_WORDS = frozenset("page cursor token offset".split())
_PRICE_WORDS = frozenset("price cost".split())
_MODE_PARTS = ("text", "word", "phrase", "keyword")


def _hits(words: set[str], vocab: frozenset[str]) -> int:
    return sum(1 for word in vocab if word in words)


def _spec_words(name: str, spec: dict[str, Any]) -> set[str]:
    words = _wordset(name) | _wordset(spec.get("description") or "")
    for item in _enums(spec):
        words |= _wordset(item)
    return words


def _is_array(spec: dict[str, Any]) -> bool:
    kind = spec.get("type")
    if kind == "array":
        return True
    return isinstance(kind, list) and "array" in kind


def _object_fields(spec: dict[str, Any]) -> dict[str, dict[str, Any]]:
    items = spec.get("items")
    if isinstance(items, dict):
        return _param_specs(items)
    return {}


def _is_string(spec: dict[str, Any]) -> bool:
    kind = spec.get("type")
    if kind == "string":
        return True
    return isinstance(kind, list) and "string" in kind


def _is_int(spec: dict[str, Any]) -> bool:
    kind = spec.get("type")
    if kind == "integer":
        return True
    return isinstance(kind, list) and "integer" in kind


def _max_length(spec: dict[str, Any]) -> int | None:
    cap = spec.get("maxLength")
    if isinstance(cap, bool) or not isinstance(cap, int):
        return None
    return cap


def _tool_words(tool: dict[str, Any]) -> set[str]:
    return _wordset(tool.get("name") or "") | _wordset(tool.get("description") or "")


def _string_items(spec: dict[str, Any]) -> bool:
    items = spec.get("items")
    return isinstance(items, dict) and _is_string(items) and not _is_array(items)


def _line_pair(spec: dict[str, Any]) -> tuple[str, str] | None:
    """String field and integer field on one line object. The required string is the id."""
    items = spec.get("items")
    fields = _object_fields(spec)
    if not fields:
        return None
    strings = [name for name, item in fields.items() if _is_string(item) and not _enums(item)]
    ints = [name for name, item in fields.items() if _is_int(item)]
    if not strings or not ints:
        return None
    required = items.get("required") if isinstance(items, dict) else None
    required = [str(name) for name in required] if isinstance(required, list) else []
    ident = next((name for name in strings if name in required), strings[0])
    return ident, ints[0]


def _page_param(params: dict[str, dict[str, Any]], description: str) -> str:
    bound = page_binding(description)
    if bound and bound[1] in params:
        return bound[1]
    for name, spec in params.items():
        if _hits(_spec_words(name, spec), _PAGE_WORDS):
            return name
    return ""


def _query_param(params: dict[str, dict[str, Any]], page: str) -> str:
    best = ""
    best_rank: tuple[int, int, int] | None = None
    for index, (name, spec) in enumerate(params.items()):
        if name == page or _enums(spec) or not _is_string(spec):
            continue
        hinted = 1 if _hits(_spec_words(name, spec), _QUERY_HINTS) else 0
        rank = (hinted, _max_length(spec) or 0, -index)
        if best_rank is None or rank > best_rank:
            best_rank = rank
            best = name
    return best


def _mode_choice(params: dict[str, dict[str, Any]]) -> tuple[str, str]:
    for name, spec in params.items():
        enums = _enums(spec)
        if not enums:
            continue
        picked = next((item for item in enums if any(part in item.lower() for part in _MODE_PARTS)), "")
        return name, picked or enums[0]
    return "", ""


def _is_search_mode(value: str) -> bool:
    low = str(value or "").lower()
    return any(part in low for part in _MODE_PARTS)


def _action_pair(params: dict[str, dict[str, Any]]) -> tuple[str, str, str] | None:
    """An action enum that is not a search mode: field, add value, remove value.

    The add value is the first entry that is not a decline word. The other
    entry removes. Search-mode enums are left for the search binder.
    """
    for name, spec in params.items():
        enums = _enums(spec)
        if len(enums) < 2:
            continue
        if any(_is_search_mode(item) for item in enums):
            return None
        add = ""
        remove = ""
        for value in enums:
            if _is_halt_value(value) and not remove:
                remove = value
            elif not add:
                add = value
        if not add:
            add = enums[0]
        if not remove:
            remove = next((item for item in enums if item != add), "")
        if add:
            return name, add, remove
    return None


def _enum_window(description: str, value: str, others: list[str]) -> str:
    low = str(description or "").lower()
    spot = low.find(value.lower())
    if spot < 0:
        return value.lower()
    end = min(len(low), spot + len(value) + 48)
    for other in others:
        if other.lower() == value.lower():
            continue
        later = low.find(other.lower(), spot + len(value))
        if later >= 0:
            end = min(end, later)
    return low[spot:end]


def _without_purchase(text: str) -> bool:
    return bool(re.search(r"\bwithout\b.{0,40}\b(?:buy|order|purchase|pay)", str(text or ""), re.I))


def _finish_split(tool: dict[str, Any]) -> tuple[str, str, str] | None:
    """Enum field, the value that orders, and the value that declines."""
    description = str(tool.get("description") or "")
    for name, spec in _param_specs(tool.get("parameters")).items():
        enums = _enums(spec)
        if len(enums) < 2:
            continue
        proceed = ""
        stop = ""
        for value in enums:
            window = _enum_window(description, value, enums)
            words = _wordset(window) | _wordset(value)
            buy = _hits(words, _BUY_VERBS) > 0
            halt = _hits(words, _STOP_VERBS) > 0 or _without_purchase(window)
            if halt and not buy and not stop:
                stop = value
            elif buy and not halt and not proceed:
                proceed = value
        if len(enums) == 2:
            proceed = proceed or enums[0]
            stop = stop or enums[1]
        if proceed and stop and proceed != stop:
            return name, proceed, stop
    return None


def _single_string(tool: dict[str, Any]) -> tuple[str, str] | None:
    """'ask' or 'details' when the tool takes one string, else nothing."""
    params = _param_specs(tool.get("parameters"))
    if len(params) != 1:
        return None
    name, spec = next(iter(params.items()))
    if not _is_string(spec) or _enums(spec) or _is_array(spec):
        return None
    words = _tool_words(tool) | _spec_words(name, spec)
    if _hits(words, _STOP_VERBS):
        return None
    limit = _max_length(spec)
    if _hits(words, _ASK_VERBS) or (limit is not None and limit >= 500):
        return "ask", name
    if (limit is not None and limit <= 128) or _hits(words, _STRONG_ID) or "listing" in words:
        return "details", name
    floor = spec.get("minLength")
    if isinstance(floor, int) and not isinstance(floor, bool) and floor >= 1:
        return "ask", name
    return None


def _required_names(schema: Any) -> list[str]:
    if not isinstance(schema, dict):
        return []
    raw = schema.get("required")
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw if isinstance(item, str)]


def _fallback_search_block(tool: dict[str, Any], order: int) -> dict[str, Any] | None:
    """A search shape with no enum: a required string, and at most one integer offset."""
    schema = tool.get("parameters")
    params = _param_specs(schema)
    if not params or any(_is_array(spec) or _enums(spec) for spec in params.values()):
        return None
    strings: list[tuple[str, dict[str, Any]]] = []
    ints: list[str] = []
    for name, spec in params.items():
        if _is_int(spec):
            ints.append(name)
        elif _is_string(spec):
            strings.append((name, spec))
        else:
            return None
    if len(ints) > 1 or not strings:
        return None
    required: set[str] | None = None
    if isinstance(schema, dict) and isinstance(schema.get("required"), list):
        required = {str(item) for item in schema["required"]}
    pool = [(name, spec) for name, spec in strings if required is None or name in required]
    if not pool:
        return None
    hints = frozenset("query text keyword term".split())
    best_name = ""
    best_spec: dict[str, Any] = {}
    best_rank: tuple[int, int, int] | None = None
    for index, (name, spec) in enumerate(pool):
        hinted = 1 if _hits(_spec_words(name, spec), hints) else 0
        rank = (hinted, _max_length(spec) or 0, -index)
        if best_rank is None or rank > best_rank:
            best_rank = rank
            best_name, best_spec = name, spec
    page = ints[0] if ints else ""
    if not page:
        for name, spec in strings:
            if name != best_name and _hits(_spec_words(name, spec), _PAGE_WORDS):
                page = name
                break
    return {
        "tool": tool["name"],
        "args": {best_name: "{query}"},
        "id_key": None,
        "price_key": None,
        "page_arg": page or None,
        "next_key": None,
        "total_key": None,
        "_limit": _max_length(best_spec),
        "_order": order,
        "_shape": (len(strings), len(ints)),
        "_tool": tool,
    }


def _read_args(schema: Any, proposed: dict[str, Any]) -> dict[str, Any] | None:
    """Arguments that fit a read tool: nothing required, no arrays, no enums."""
    if not isinstance(schema, dict):
        schema = {}
    if _required_names(schema):
        return None
    params = _param_specs(schema)
    if any(_is_array(spec) or _enums(spec) for spec in params.values()):
        return None
    kept: dict[str, Any] = {}
    for key, value in proposed.items():
        if params and key not in params:
            continue
        if isinstance(value, str) and value.startswith("{") and value.endswith("}"):
            continue
        if params:
            kept[key] = value
    return kept


def _take_line_reads(roles: dict[str, Any]) -> list[str]:
    raw = roles.pop("line_reads", [])
    if not isinstance(raw, list):
        return []
    return [str(name) for name in raw if isinstance(name, str) and name]


_RESULT_KEYS = ("response", "output", "returns", "result")


def _node_has_array(node: Any) -> bool:
    if isinstance(node, dict):
        if str(node.get("type") or "") == "array":
            return True
        return any(_node_has_array(value) for value in node.values())
    if isinstance(node, list):
        return any(_node_has_array(value) for value in node)
    return False


def _content_nouns(*parts: Any) -> set[str]:
    """Content words from live schema text. Grammar is dropped; names are split."""
    raw = " ".join(str(part or "") for part in parts)
    raw = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", raw)
    raw = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", raw)
    nouns: set[str] = set()
    for word in content_words(raw):
        if word in STOP or len(word) < 4:
            continue
        nouns.add(word)
        if word.endswith("s") and len(word) > 4:
            nouns.add(word[:-1])
    return nouns


def _bound_nouns(tool: dict[str, Any] | None) -> set[str]:
    """Nouns from a bound tool's name, description, and parameter names."""
    if not isinstance(tool, dict):
        return set()
    parts: list[Any] = [tool.get("name"), tool.get("description")]
    parts.extend(_param_specs(tool.get("parameters")))
    return _content_nouns(*parts)


def _result_is_array(tool: dict[str, Any]) -> bool:
    for key in _RESULT_KEYS:
        if _node_has_array(tool.get(key)):
            return True
    return False


def _tool_record(spec: dict[str, Any]) -> dict[str, Any]:
    params = spec.get("parameters") if isinstance(spec.get("parameters"), dict) else {}
    record: dict[str, Any] = {
        "name": spec["name"],
        "description": str(spec.get("description") or ""),
        "parameters": params,
    }
    for key in _RESULT_KEYS:
        if key in spec:
            record[key] = spec[key]
    return record


def _role_tool(catalog: list[dict[str, Any]], roles: dict[str, Any], job: str) -> dict[str, Any] | None:
    block = roles.get(job)
    if not isinstance(block, dict):
        return None
    wanted = str(block.get("tool") or "")
    for tool in catalog:
        if str(tool.get("name") or "") == wanted:
            return tool
    return None


def _line_read_names(catalog: list[dict[str, Any]], taken: set[str], roles: dict[str, Any]) -> list[str]:
    """Unclaimed calls with no required arguments.

    A call with no parameters is a candidate only when checkout and the
    decline are already bound. It must share a content noun with the add
    tool, or its result schema must be an array. A description that shares
    a noun with the message tool is never called. The candidate's name is
    not read.
    """
    finish_ready = "checkout" in roles and "walkaway" in roles
    add_nouns = _bound_nouns(_role_tool(catalog, roles, "cart_add"))
    ask_nouns = _bound_nouns(_role_tool(catalog, roles, "ask"))
    names: list[str] = []
    for tool in catalog:
        name = str(tool.get("name") or "")
        if not name or name in taken:
            continue
        params = _param_specs(tool.get("parameters"))
        if _required_names(tool.get("parameters") or {}):
            continue
        if any(_is_array(spec) or _enums(spec) for spec in params.values()):
            continue
        if not params and not finish_ready:
            continue
        if not params:
            desc = _content_nouns(tool.get("description"))
            if ask_nouns and desc & ask_nouns:
                continue
            if _result_is_array(tool) or (add_nouns and desc & add_nouns):
                names.append(name)
            continue
        names.append(name)
    return names


def _lists_added_lines(observation: Any, lines: list[Any]) -> bool:
    """True when every added line's id and quantity appear together in a list."""
    needed = [(str(line.ident), int(line.quantity)) for line in lines if str(getattr(line, "ident", ""))]
    if not needed:
        return False
    return all(_line_listed(observation, ident, quantity) for ident, quantity in needed)


def _line_listed(node: Any, ident: str, quantity: int) -> bool:
    found = False

    def walk(value: Any, listed: bool) -> None:
        nonlocal found
        if found or value is None:
            return
        if isinstance(value, list):
            for item in value:
                walk(item, True)
            return
        if isinstance(value, dict) and listed and _row_has_line(value, ident, quantity):
            found = True
            return
        if isinstance(value, dict):
            for child in value.values():
                walk(child, False)

    walk(node, False)
    return found


def _row_has_line(row: dict[str, Any], ident: str, quantity: int) -> bool:
    strings: list[str] = []
    numbers: list[float] = []

    def collect(value: Any) -> None:
        if isinstance(value, bool) or value is None:
            return
        if isinstance(value, str):
            text = value.strip()
            if text:
                strings.append(text)
            return
        if isinstance(value, (int, float)):
            numbers.append(float(value))
            return
        if isinstance(value, dict):
            for child in value.values():
                collect(child)
            return
        if isinstance(value, list):
            for child in value:
                collect(child)

    collect(row)
    if ident not in strings:
        return False
    return any(abs(number - float(quantity)) < 1e-6 for number in numbers)


def infer_tool_roles(tools: list[dict[str, Any]]) -> dict[str, Any]:
    """Bind clerk jobs from parameter shape, then from plain verbs in the text.

    A finish enum can serve both the order and the decline. When two tools
    share a shape, the orient reading may replace the choice.
    """
    catalog = [tool for tool in tools if isinstance(tool, dict) and tool.get("name")]
    taken: set[str] = set()
    roles: dict[str, Any] = {}

    def claim(job: str, tool: dict[str, Any], block: dict[str, Any], *, share: bool = False) -> None:
        if job in roles:
            return
        roles[job] = block
        if not share:
            taken.add(str(tool["name"]))

    def free() -> list[dict[str, Any]]:
        return [tool for tool in catalog if str(tool["name"]) not in taken]

    for tool in list(free()):
        params = _param_specs(tool.get("parameters"))
        chosen: tuple[str, str, str] | None = None
        for name, spec in params.items():
            if not _is_array(spec):
                continue
            pair = _line_pair(spec)
            if pair:
                chosen = (name, pair[0], pair[1])
                break
        if chosen is None:
            strings = [name for name, spec in params.items() if _is_string(spec) and not _enums(spec)]
            ints = [name for name, spec in params.items() if _is_int(spec)]
            required = set(_required_names(tool.get("parameters")))
            action = _action_pair(params)
            shaped = len(strings) == 1 and len(ints) == 1 and (ints[0] in required or action is not None)
            if shaped or (len(strings) == 1 and len(ints) == 1 and _hits(_tool_words(tool), _CART_VERBS)):
                args = {strings[0]: "{id}", ints[0]: "{qty}"}
                block = {
                    "tool": tool["name"],
                    "args": args,
                    "id_field": strings[0],
                    "qty_field": ints[0],
                }
                if action is not None:
                    args[action[0]] = action[1]
                    block["action_field"] = action[0]
                    block["action_add"] = action[1]
                    if action[2]:
                        block["action_remove"] = action[2]
                claim("cart_add", tool, block)
            continue
        claim(
            "cart_add",
            tool,
            {
                "tool": tool["name"],
                "args": {},
                "line_key": chosen[0],
                "id_field": chosen[1],
                "qty_field": chosen[2],
            },
        )

    best_search: tuple[tuple[int, int], dict[str, Any], dict[str, Any]] | None = None
    for index, tool in enumerate(free()):
        params = _param_specs(tool.get("parameters"))
        if any(_is_array(spec) for spec in params.values()):
            continue
        if not any(_enums(spec) for spec in params.values()):
            continue
        if _action_pair(params):
            continue
        required = set(_required_names(tool.get("parameters")))
        if any(name in required and _is_int(spec) for name, spec in params.items()):
            continue
        description = str(tool.get("description") or "")
        page = _page_param(params, description)
        query = _query_param(params, page)
        if not query:
            continue
        mode_field, mode_value = _mode_choice(params)
        args: dict[str, Any] = {}
        if mode_field and mode_value:
            args[mode_field] = mode_value
        args[query] = "{query}"
        rank = (_hits(_tool_words(tool), _SEARCH_VERBS), -index)
        block = {
            "tool": tool["name"],
            "args": args,
            "id_key": None,
            "price_key": None,
            "page_arg": page or None,
            "next_key": None,
            "total_key": None,
        }
        if best_search is None or rank > best_search[0]:
            best_search = (rank, tool, block)
    if best_search is not None:
        claim("search", best_search[1], best_search[2])

    for tool in list(free()):
        params = _param_specs(tool.get("parameters"))
        arrays = [name for name, spec in params.items() if _is_array(spec) and _string_items(spec)]
        if len(params) == 1 and len(arrays) == 1:
            claim("compare", tool, {"tool": tool["name"], "args": {arrays[0]: "{ids}"}})

    for tool in list(free()):
        found = _single_string(tool)
        if found is None:
            continue
        job, field = found
        placeholder = "{text}" if job == "ask" else "{id}"
        claim(job, tool, {"tool": tool["name"], "args": {field: placeholder}})

    if "search" not in roles:
        found_blocks: list[dict[str, Any]] = []
        for index, tool in enumerate(free()):
            block = _fallback_search_block(tool, index)
            if block is not None:
                found_blocks.append(block)
        if found_blocks:
            groups: dict[tuple[int, int], list[dict[str, Any]]] = {}
            for block in found_blocks:
                groups.setdefault(block["_shape"], []).append(block)

            def _rank(block: dict[str, Any]) -> tuple[int, int]:
                limit = block.get("_limit")
                return (limit if isinstance(limit, int) else -1, -int(block["_order"]))

            best_group = max(groups.values(), key=lambda group: _rank(max(group, key=_rank)))
            ordered = sorted(best_group, key=_rank, reverse=True)
            chosen = ordered[0]
            if len(ordered) > 1:
                chosen = dict(chosen)
                chosen["spare"] = {key: value for key, value in ordered[1].items() if not str(key).startswith("_")}
            claim(
                "search",
                chosen["_tool"],
                {key: value for key, value in chosen.items() if not str(key).startswith("_")},
            )
            if len(ordered) > 1:
                spare_tool = ordered[1].get("_tool")
                if isinstance(spare_tool, dict):
                    taken.add(str(spare_tool.get("name") or ""))

    best_buy: tuple[int, dict[str, Any] | None] = (0, None)
    best_stop: tuple[int, dict[str, Any] | None] = (0, None)
    splits: list[tuple[dict[str, Any], str, str, str]] = []
    for tool in list(free()):
        split = _finish_split(tool)
        if split is not None:
            splits.append((tool, split[0], split[1], split[2]))
            continue
        if _param_specs(tool.get("parameters")):
            continue
        description = str(tool.get("description") or "")
        words = _tool_words(tool)
        buy_score = 0 if _without_purchase(description) else _hits(words, _BUY_VERBS)
        stop_score = _hits(words, _STOP_VERBS) + (1 if _without_purchase(description) else 0)
        if stop_score and stop_score > best_stop[0]:
            best_stop = (stop_score, tool)
        elif buy_score and buy_score > best_buy[0]:
            best_buy = (buy_score, tool)
    if best_buy[1] is not None:
        roles["checkout"] = {"tool": best_buy[1]["name"], "args": {}}
        taken.add(str(best_buy[1]["name"]))
    if best_stop[1] is not None:
        roles["walkaway"] = {"tool": best_stop[1]["name"], "args": {}}
        taken.add(str(best_stop[1]["name"]))
    for tool, field, proceed, stop in splits:
        if "checkout" not in roles:
            roles["checkout"] = {"tool": tool["name"], "args": {field: proceed}}
            taken.add(str(tool["name"]))
        if "walkaway" not in roles:
            roles["walkaway"] = {"tool": tool["name"], "args": {field: stop}}
            taken.add(str(tool["name"]))
    if "walkaway" not in roles:
        for tool in list(free()):
            params = _param_specs(tool.get("parameters"))
            if len(params) != 1:
                continue
            field, spec = next(iter(params.items()))
            if not _is_string(spec) or _enums(spec) or _is_array(spec):
                continue
            if not _hits(_tool_words(tool), _STOP_VERBS):
                continue
            roles["walkaway"] = {"tool": tool["name"], "args": {field: "stop"}}
            taken.add(str(tool["name"]))
            break
    if "walkaway" not in roles and "checkout" in roles:
        idle = [tool for tool in catalog if str(tool["name"]) not in taken and not _param_specs(tool.get("parameters"))]
        if len(idle) == 1:
            roles["walkaway"] = {"tool": idle[0]["name"], "args": {}}
            taken.add(str(idle[0]["name"]))
    roles["line_reads"] = _line_read_names(catalog, taken, roles)
    return roles


def role_is_missing(roles: dict[str, Any], job: str) -> bool:
    block = roles.get(job)
    return not isinstance(block, dict) or not block.get("tool")


def local_product_name(text: str) -> str:
    """The product phrase. A process sentence is not a query."""
    aimed: list[str] = []
    for sentence in re.split(r"[.!?]+", str(text or "")):
        if clause_is_process(sentence):
            continue
        phrase = aimed_phrase(sentence)
        if phrase:
            aimed.append(phrase)
    if aimed:
        return aimed[0]
    for sentence in re.split(r"[.!?]+", str(text or "")):
        if clause_is_process(sentence):
            continue
        name, _stated = named_line(sentence)
        if name and norm_text(name) not in _PROCESS_NAMES:
            return name
    return ""


def pick_intent(text: str) -> str:
    low = str(text or "").lower()
    if re.search(r"\b(cheapest|lowest price|least expensive|lowest overall|lowest cost)\b", low):
        return "cheapest"
    if re.search(r"\b(most expensive|highest price)\b", low):
        return "most"
    return "any"


def _remember_wish(wishes: list[Wish], seen: set[str], name: str, quantity: int) -> None:
    cleaned = " ".join(str(name or "").split())
    if not cleaned or set(cleaned.split()) <= GLUE:
        return
    if re.fullmatch(r"steps?|messages?", cleaned, re.I):
        return
    key = norm_text(cleaned)
    if not key or key in seen:
        return
    seen.add(key)
    wishes.append(Wish(cleaned, quantity if 1 <= quantity <= 24 else 1))


def products_on_line(line: str) -> list[Wish]:
    """Products named on one physical line. A story sentence contributes none."""
    text = str(line or "").strip()
    if not text:
        return []
    wishes: list[Wish] = []
    seen: set[str] = set()
    for match in re.finditer(
        r"\b(\d{1,2})\s+([A-Za-z][A-Za-z0-9]+(?:\s+[A-Za-z][A-Za-z0-9]+){0,3})",
        text,
    ):
        number = int(match.group(1))
        if not 1 <= number <= 24:
            continue
        raw = re.split(r"\b(?:with|in|for|and|plus)\b", match.group(2), maxsplit=1)[0].strip()
        if re.match(r"(?:steps?|messages?)\b", raw, re.I):
            continue
        noun = product_noun(raw)
        if _measured_noun(text, noun):
            continue
        _remember_wish(wishes, seen, noun, number)
    for piece in re.split(r"(?=\b\d{1,2}\s*x\s+)", text, flags=re.I):
        parsed = count_x_line(piece)
        if parsed is None:
            continue
        name, number, stated = parsed
        before = len(wishes)
        _remember_wish(wishes, seen, name, number)
        if len(wishes) > before:
            for item in stated:
                if item not in wishes[-1].stated:
                    wishes[-1].stated.append(item)
    if wishes:
        return wishes
    if len(re.findall(r"[A-Za-z0-9]+", text)) <= 14:
        name, stated = named_line(text)
        if name and not set(name.split()) <= GLUE:
            _remember_wish(wishes, seen, name, 1)
            if wishes and stated:
                wishes[-1].stated.append(stated)
            if wishes:
                return wishes
    bare = bare_product_line(text)
    if bare:
        _remember_wish(wishes, seen, bare, 1)
    return wishes


def split_basket(request: str) -> list[Wish]:
    """One wish per counted line, then per short clause.

    A budget sentence, a step budget, or a message budget is not a product.
    Two counted products joined by 'plus' stay two wishes.
    A multi-line list is one wish per line when that finds more than the
    paragraph read.
    """
    text = str(request or "")
    pieces = [piece.strip() for piece in re.split(r"\n+", text) if piece.strip()]
    if len(pieces) >= 3:
        listed: list[Wish] = []
        listed_seen: set[str] = set()
        for piece in pieces:
            for wish in products_on_line(piece):
                key = norm_text(wish.name)
                if not key or key in listed_seen:
                    continue
                listed_seen.add(key)
                listed.append(wish)
        if len(listed) >= 3:
            return listed
    wishes: list[Wish] = []
    seen: set[str] = set()
    for match in re.finditer(
        r"\b(\d{1,2})\s+([A-Za-z][A-Za-z0-9]+(?:\s+[A-Za-z][A-Za-z0-9]+){0,3})",
        text,
    ):
        number = int(match.group(1))
        if not 1 <= number <= 24:
            continue
        raw = re.split(r"\b(?:with|in|for|and|plus)\b", match.group(2), maxsplit=1)[0].strip()
        if re.match(r"(?:steps?|messages?)\b", raw, re.I):
            continue
        noun = product_noun(raw)
        if _measured_noun(text, noun):
            continue
        _remember_wish(wishes, seen, noun, number)
    for piece in re.split(r"(?=\b\d{1,2}\s*x\s+)", text, flags=re.I):
        parsed = count_x_line(piece)
        if parsed is None:
            continue
        name, number, stated = parsed
        before = len(wishes)
        _remember_wish(wishes, seen, name, number)
        if len(wishes) > before:
            for item in stated:
                if item not in wishes[-1].stated:
                    wishes[-1].stated.append(item)
    if wishes:
        for match in re.finditer(r"\b(?:and|plus)\s+(an?\s+)?([A-Za-z][A-Za-z0-9 ]{0,40})", text):
            raw = re.split(r"\b(?:with|in|for)\b|,|\.", match.group(2), maxsplit=1)[0]
            raw_words = re.findall(r"[a-z0-9]+", raw.lower())
            if any(word in STOP or word in GLUE for word in raw_words):
                continue
            if not match.group(1) and len(search_words(raw)) < 2:
                continue
            if not clause_is_product(raw):
                continue
            _remember_wish(wishes, seen, product_noun(raw), 1)
        return wishes
    loose: list[Wish] = []
    loose_seen: set[str] = set()
    comma_wishes: list[Wish] = []
    comma_seen: set[str] = set()
    where_wishes: list[Wish] = []
    for clause in re.split(r"[\n;.!?]+", text):
        if re.search(r"\b(?:pennies|cents|budget|steps|messages)\b", clause, re.I):
            continue
        if re.search(r"\b(?:i|me|my|we|our|you|your)\b", clause, re.I):
            continue
        first = re.match(r"\s*([A-Za-z]+)", clause)
        if not first or first.group(1).lower() in STOP or first.group(1).lower() in GLUE:
            continue
        if "," not in clause or len(re.findall(r"[A-Za-z0-9]+", clause)) > 10:
            continue
        head = product_head(clause)
        if head and len(head.split()) >= 2:
            _remember_wish(comma_wishes, comma_seen, head, 1)
    for clause in re.split(r"[\n;.!?]+|\band\b", text):
        if clause_is_process(clause):
            continue
        if parse_budget_mention(clause) is not None and len(content_words(clause)) <= 4:
            continue
        if stated_step_cap(clause) is not None and len(content_words(clause)) <= 6:
            continue
        if stated_message_cap(clause) is not None and len(content_words(clause)) <= 4:
            continue
        if re.search(r"\b(?:pennies|cents|budget|steps|messages)\b", clause, re.I):
            continue
        aimed = aimed_phrase(clause)
        name, stated = (aimed, None) if aimed else named_line(clause)
        if not name or set(name.split()) <= GLUE or norm_text(name) in _PROCESS_NAMES:
            continue
        quantity = 1
        found = re.search(r"\b(\d{1,2})\b", clause)
        reading = parse_budget_mention(clause)
        if found:
            number = int(found.group(1))
            if 1 <= number <= 24 and not (reading is not None and abs(number - reading.amount) < 0.5):
                quantity = number
        before = len(loose)
        _remember_wish(loose, loose_seen, name, quantity)
        if len(loose) > before and stated:
            loose[-1].stated.append(stated)
            where_wishes.append(loose[-1])
        if loose and reading is not None and len(content_words(clause)) > 4:
            loose[-1].cap = reading.amount
        for prop, value in re.findall(r"\b([A-Za-z][A-Za-z ]{0,24}):\s*([^,.;]+)", clause):
            item = f"{prop.strip()}: {value.strip()}"
            if loose and product_constraint(item):
                loose[-1].stated.append(item)
        if len(loose) > before:
            for item in hard_requirements(clause):
                if item not in loose[-1].stated:
                    loose[-1].stated.append(item)
    if len(loose) == 1:
        for item in hard_requirements(text):
            if item not in loose[0].stated:
                loose[0].stated.append(item)
    if where_wishes:
        return where_wishes
    if comma_wishes:
        return comma_wishes
    if loose:
        return loose
    fallback = local_product_name(text)
    wish = Wish(fallback or "item", 1)
    if fallback:
        for item in hard_requirements(text):
            if item not in wish.stated:
                wish.stated.append(item)
    return [wish]


def item_spend_cap(wish: Wish, basket_budget: float | None) -> float | None:
    """The tighter of the basket budget and this wish's own cap."""
    if wish.cap is None:
        return basket_budget
    if basket_budget is None:
        return wish.cap
    return min(wish.cap, basket_budget)


def reply_is_unknown(text: str) -> bool:
    """The shopper has no answer. That is not a refusal to be asked."""
    raw = str(text or "")
    if re.search(r"\b(?:clueless|no idea|not sure|unsure)\b", raw, re.I):
        return True
    return bool(
        re.search(
            r"\b(?:do not|don't|dont|cannot|can't|cant)\b.{0,24}\b(?:know|sure|idea)\b",
            raw,
            re.I,
        )
    )


def reply_is_refusal(text: str) -> bool:
    """A refusal to answer, from dialogue shape rather than a phrase book.

    'I don't know' is uncertainty (reply_is_unknown). A turned-away reply
    declines the question: a bare no, a refusal to say, or a request to stop.
    """
    raw = str(text or "").replace("_", " ").strip()
    if reply_is_unknown(raw):
        return False
    if reply_narrows(raw):
        return True
    if norm_text(raw) in {"no", "nope", "nah"}:
        return True
    if re.search(
        r"\b(?:do not|don't|dont|cannot|can't|cant|won't|wont|not going to|rather not|refuse|refusing)\b.{0,40}\b(?:answer|say|tell|share|discuss)\b",
        raw,
        re.I,
    ):
        return True
    if re.search(r"\b(?:stop|no more|enough)\b.{0,24}\b(?:ask|question)", raw, re.I):
        return True
    if re.search(r"\bturn\w*\b.{0,16}\baway\b", raw, re.I):
        return True
    if re.search(r"\bnot\b.{0,16}\banswering\b", raw, re.I):
        return True
    return False


def classify_reply(text: str) -> str:
    """refusal, unknown, budget, answer, or empty."""
    raw = str(text or "").strip()
    if not raw:
        return "empty"
    if reply_is_unknown(raw):
        return "unknown"
    if reply_is_refusal(raw):
        return "refusal"
    if parse_budget_mention(raw) is not None:
        return "budget"
    return "answer"


def reply_facts(text: str) -> list[str]:
    """Product properties a shopper reply actually states. Procedure notes are skipped."""
    raw = str(text or "")
    if not raw.strip() or reply_is_unknown(raw) or reply_is_refusal(raw):
        return []
    found: list[str] = []

    def add(item: str) -> None:
        cleaned = " ".join(str(item or "").split())
        if not cleaned or cleaned in found or not product_constraint(cleaned):
            return
        prop, value = split_constraint(cleaned)
        if not prop or not value or len(value) > 40:
            return
        found.append(f"{prop}: {_plain_value(value)}")

    for prop, value in re.findall(r"\b([A-Za-z][A-Za-z ]{0,24}):\s*([^,.;]+)", raw):
        add(f"{prop.strip()}: {value.strip()}")
    for item in hard_requirements(raw):
        add(item)
    for item in where_constraints(raw):
        add(item)
    return found


def apply_partial_answer(text: str, asked: list[str]) -> str | None:
    """A short reply to the one property just asked becomes 'property: value'."""
    raw = " ".join(str(text or "").split())
    if not asked or not raw or len(raw) > 40 or reply_is_garbled(raw):
        return None
    if classify_reply(raw) in ("refusal", "unknown", "empty"):
        return None
    if ":" in raw:
        return None
    words = raw.split()
    if not 1 <= len(words) <= 3:
        return None
    return f"{asked[0]}: {raw}"


def latest_need_wins(stated: list[str], revealed: list[str]) -> list[str]:
    """The shopper's latest word on a property replaces the earlier one."""
    return merge_constraints(stated, revealed)


def add_late_need(wish: Wish, constraint: str) -> None:
    text = str(constraint or "").strip()
    if ":" not in text:
        return
    prop, _value = split_constraint(text)
    key = norm_text(prop)

    def keep(item: str) -> bool:
        name, _old = split_constraint(item)
        return norm_text(name) != key

    wish.revealed = [item for item in wish.revealed if keep(item)]
    wish.revealed.append(text)


def substitute_for(wish: Wish, candidates: list[Candidate], budget_left: float | None) -> Candidate | None:
    """Cheapest buyable listing under the cap when the strict match is missing."""
    pool = []
    for cand in candidates:
        if not cand.buyable or cand.blocked:
            continue
        if not within_spend(cand.price, wish.quantity, budget_left):
            continue
        pool.append(cand)
    if not pool:
        return None
    pool.sort(key=lambda cand: (cand.price is None, cand.price if cand.price is not None else 0.0, cand.ident))
    return pool[0]


def rank_candidates(
    candidates: list[Candidate],
    constraints: list[str],
    *,
    pick: str,
    measure: str,
    budget_left: float | None,
    quantity: int,
) -> list[Candidate]:
    """Listings that do not contradict the need, best first.

    Tie-break: more matched constraints, a definite yes over an unsure page,
    an opened page over a row only glimpsed, then price or measure direction,
    then the listing id so the order is stable.
    """
    viable: list[tuple[Candidate, str, int]] = []
    for cand in candidates:
        if not cand.buyable or cand.blocked:
            continue
        if not within_spend(cand.price, quantity, budget_left):
            continue
        status = listing_status(cand, constraints, budget_left, quantity)
        if status == "no":
            continue
        yeses = sum(1 for constraint in constraints if constraint_status(cand, constraint) == "yes")
        viable.append((cand, status, yeses))
    if not viable:
        return []

    def price_of(cand: Candidate) -> float:
        return cand.price if cand.price is not None else 0.0

    def sort_key(item: tuple[Candidate, str, int]) -> tuple:
        cand, status, yeses = item
        sure = 0 if status == "yes" else 1
        opened = 0 if cand.opened else 1
        missing_price = cand.price is None
        if pick in ("most", "least"):
            number = measure_number(cand, measure)
            missing = number is None
            ranked = 0.0 if number is None else (-number if pick == "most" else number)
            return (missing, ranked, -yeses, sure, opened, cand.ident)
        return (-yeses, sure, opened, missing_price, price_of(cand), cand.ident)

    viable.sort(key=sort_key)
    return [cand for cand, _status, _yeses in viable]


_STEP_CUES = (
    ("open", ("open", "read")),
    ("confirm", ("confirm", "variant", "option")),
    ("price", ("price", "budget", "cost")),
    ("stock", ("stock", "available")),
    ("cart", ("cart", "add")),
    ("checkout", ("checkout", "order", "buy")),
)


def procedure_steps(request: str) -> list[str]:
    """Checks named in the request, in the order written.

    When the request names none, the clerk still opens, confirms the need,
    checks price and stock, then carts and checks out.
    """
    found: list[str] = []
    for sentence in re.split(r"[.!?]+", str(request or "")):
        if not re.search(r"\b(before|please|must|first|then|after|check|open|confirm|verify)\b", sentence, re.I):
            continue
        low = sentence.lower()
        for step, cues in _STEP_CUES:
            if step in found:
                continue
            if any(cue in low for cue in cues):
                found.append(step)
    if not found:
        return ["open", "confirm", "price", "stock", "cart", "checkout"]
    for tail in ("cart", "checkout"):
        if tail not in found:
            found.append(tail)
    return found


def json_object(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escaped = False
    end = None
    for index, char in enumerate(text[start:], start):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                end = index
                break
    if end is None:
        return None
    try:
        loaded = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    if isinstance(loaded, dict):
        return loaded
    return None


def recover_items(text: str) -> dict[str, Any] | None:
    """A product phrase from a reply that was cut off before its object closed.

    Only a complete quoted value after the item key counts. Nothing is guessed.
    """
    found = re.search(r'"item"\s*:\s*"((?:[^"\\]|\\.){2,80})"', str(text or ""))
    if not found:
        return None
    try:
        name = json.loads('"' + found.group(1) + '"')
    except json.JSONDecodeError:
        return None
    name = " ".join(str(name).split())
    if not name:
        return None
    return {"items": [{"item": name, "attributes": [], "quantity": 1}]}


def shopper_words(observation: Any) -> str:
    """The shopper's sentence inside a message-tool result.

    The result is whatever object the store returned. The reply is the text
    in that object, not the JSON wrapper around it.
    """
    found: list[str] = []

    def walk(node: Any, depth: int) -> None:
        if depth > 4:
            return
        if isinstance(node, str):
            text = node.strip()
            if text:
                found.append(text)
            return
        if isinstance(node, dict):
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            for value in node:
                walk(value, depth + 1)

    walk(observation, 0)
    if not found:
        return ""
    found.sort(key=len, reverse=True)
    return found[0][:4000]


def offered_tool_specs(observation: Any) -> list[dict[str, Any]] | None:
    """A replacement tool list handed back inside a failed call, if one is there."""
    found: list[list[dict[str, Any]]] = []

    def one(item: Any) -> dict[str, Any] | None:
        if not isinstance(item, dict):
            return None
        body = item.get("function") if isinstance(item.get("function"), dict) else item
        if not isinstance(body, dict) or not isinstance(body.get("name"), str):
            return None
        params = body.get("parameters") if isinstance(body.get("parameters"), dict) else None
        if params is None:
            return None
        return {
            "name": body["name"],
            "description": str(body.get("description") or ""),
            "parameters": params,
        }

    def walk(node: Any, depth: int) -> None:
        if depth > 5 or found:
            return
        if isinstance(node, list) and len(node) >= 2:
            specs = [parsed for item in node if (parsed := one(item)) is not None]
            if len(specs) == len(node):
                found.append(specs)
                return
        if isinstance(node, dict):
            for value in node.values():
                walk(value, depth + 1)
        elif isinstance(node, list):
            for value in node:
                walk(value, depth + 1)

    walk(observation, 0)
    return found[0] if found else None


def as_text(value: Any, limit: int = 8000) -> str:
    if isinstance(value, str):
        raw = value
    else:
        try:
            raw = json.dumps(value, default=str)
        except TypeError:
            raw = str(value)
    if len(raw) <= limit:
        return raw
    return raw[:limit]


def looks_unbuyable(text: str) -> bool:
    return bool(_UNBUYABLE.search(text or ""))


_AVAIL_KEY = re.compile(r"(?:stock|avail|on_?hand|ready|orderable|purchasable|sellable|inventory)", re.I)
_NO_VALUES = ("false", "no", "0", "none", "n")


def record_says_unbuyable(node: Any, depth: int = 0) -> bool:
    """True when a boolean or count field about availability is false or zero."""
    if depth > 3 or not isinstance(node, dict):
        return False
    for key, value in node.items():
        if isinstance(value, dict):
            if record_says_unbuyable(value, depth + 1):
                return True
            continue
        if not isinstance(key, str) or not _AVAIL_KEY.search(key):
            continue
        if value is False:
            return True
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value <= 0:
            return True
        if isinstance(value, str) and value.strip().lower() in _NO_VALUES:
            return True
    return False


def dig(node: Any, key: str, depth: int = 0) -> Any:
    if depth > 5 or not isinstance(node, dict) or not key:
        return None
    if key in node:
        return node[key]
    for value in node.values():
        if isinstance(value, dict):
            found = dig(value, key, depth + 1)
            if found is not None:
                return found
    return None


def _pair_row(text: Any) -> dict[str, str] | None:
    """One line of key: value pairs joined by a bar, or nothing.

    An empty value is kept. A segment with no key is part of the previous value.
    """
    if not isinstance(text, str) or " | " not in text:
        return None
    row: dict[str, str] = {}
    last = ""
    for part in text.split(" | "):
        piece = part.strip()
        key = ""
        value = ""
        if ":" in piece:
            raw_key, _, raw_value = piece.partition(":")
            raw_key = raw_key.strip()
            if raw_key and raw_key not in row and re.fullmatch(r"[A-Za-z_][\w.-]{0,40}", raw_key):
                key = raw_key
                value = raw_value.strip()
        if key:
            row[key] = value
            last = key
            continue
        if not piece or not last:
            continue
        row[last] = f"{row[last]} | {piece}" if row[last] else piece
    if len(row) < 2:
        return None
    return row


def _pair_table(value: Any) -> list[dict[str, str]] | None:
    """Rows that parse. Nothing when none do, or when fewer than half do."""
    if not isinstance(value, list) or not value:
        return None
    rows: list[dict[str, str]] = []
    for item in value:
        parsed = _pair_row(item)
        if parsed is not None:
            rows.append(parsed)
    if not rows or len(rows) * 2 < len(value):
        return None
    return rows


def as_records(node: Any, id_key: str | None) -> list[dict[str, Any]]:
    found: list[list[dict[str, Any]]] = []

    def walk(value: Any, level: int) -> None:
        if level > 6:
            return
        if isinstance(value, list) and value:
            if all(isinstance(item, dict) for item in value):
                found.append([item for item in value if isinstance(item, dict)])
                return
            parsed = _pair_table(value)
            if parsed:
                found.append(parsed)
            return
        if isinstance(value, dict):
            for child in value.values():
                walk(child, level + 1)

    walk(node, 0)
    if not found:
        if isinstance(node, dict) and id_key and id_key in node:
            return [node]
        return []
    if id_key:
        keyed = [rows for rows in found if any(isinstance(row, dict) and id_key in row for row in rows)]
        if keyed:
            found = keyed
    return max(found, key=len)


def flatten_fields(node: Any, prefix: str = "", depth: int = 0) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    if depth > 4:
        return rows
    if isinstance(node, dict):
        for key, value in node.items():
            name = f"{prefix} {key}".strip()
            if isinstance(value, (dict, list)):
                rows.extend(flatten_fields(value, name, depth + 1))
            elif isinstance(value, (str, int, float)) and not isinstance(value, bool):
                rows.append((name, str(value)))
    elif isinstance(node, list):
        parts: list[str] = []
        for value in node:
            if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                parts.append(str(value))
            else:
                rows.extend(flatten_fields(value, prefix, depth + 1))
        if parts and prefix:
            rows.append((prefix, ", ".join(parts)))
    return rows


def _token_strength(text: str) -> int:
    """How much a value looks like a listing id. The field name is not used."""
    if not text or " " in text or "." in text or text.isdigit():
        return 0
    if re.fullmatch(r"[A-Za-z]{1,4}-[0-9a-fA-F]{4,}", text):
        return 3
    if "-" in text and re.search(r"\d", text):
        return 2
    if re.search(r"\d", text) or "-" in text:
        return 1
    return 0


def _is_halt_value(value: str) -> bool:
    return _hits(_wordset(value), _ENUM_HALT) > 0


def learn_id_key(rows: list[dict[str, Any]], hints: list[str] | None = None) -> str | None:
    """Column whose values are unique id-shaped tokens.

    The column name is not read. A word, a price, or a sentence is not an id.
    """
    del hints
    if not rows:
        return None
    best_key = None
    best_rank: tuple[int, int] | None = None
    sample = rows[0]
    for index, key in enumerate(sample.keys()):
        values: list[str] = []
        strength = 0
        usable = True
        for row in rows:
            value = row.get(key)
            if not isinstance(value, str):
                usable = False
                break
            text = value.strip()
            score = _token_strength(text)
            if score <= 0:
                usable = False
                break
            strength += score
            values.append(text)
        if not usable or len(set(values)) != len(rows):
            continue
        rank = (strength, -index)
        if best_rank is None or rank > best_rank:
            best_rank = rank
            best_key = str(key)
    return best_key


def call_rejected(observation: Any) -> bool:
    """A store call that did not accept the arguments."""
    if observation is None or observation == {}:
        return True
    if not isinstance(observation, dict):
        return False
    if observation.get("error"):
        return True
    if observation.get("success_flag") is False:
        return True
    if isinstance(observation.get("issue"), str) and observation.get("issue").strip():
        return True
    for key, value in observation.items():
        leaf = norm_text(key)
        if leaf in {"unmatched", "unmatched list", "missing", "trouble", "trouble text", "fault"} and value:
            return True
    return False


def _short_text(spec: dict[str, Any], value: Any) -> bool:
    """A string that is blank or outside the schema's length bounds."""
    if not _is_string(spec) or _enums(spec):
        return False
    if not isinstance(value, str) or not value.strip():
        return True
    text = value.strip()
    floor = spec.get("minLength")
    if isinstance(floor, int) and not isinstance(floor, bool) and len(text) < floor:
        return True
    cap = spec.get("maxLength")
    if isinstance(cap, int) and not isinstance(cap, bool) and len(text) > cap:
        return True
    return False


def _unsendable(spec: Any, value: Any, *, required: bool) -> bool:
    """True when this value would be rejected for length, size, or a missing required string."""
    if not isinstance(spec, dict):
        return False
    if _is_array(spec):
        if not isinstance(value, list):
            return required
        for marker, compare in (("maxItems", lambda size, limit: size > limit), ("minItems", lambda size, limit: size < limit)):
            limit = spec.get(marker)
            if isinstance(limit, int) and not isinstance(limit, bool) and compare(len(value), limit):
                return True
        item = spec.get("items") if isinstance(spec.get("items"), dict) else {}
        return any(_unsendable(item, entry, required=True) for entry in value)
    if spec.get("type") == "object" or isinstance(spec.get("properties"), dict):
        if not isinstance(value, dict):
            return required
        return _missing_required_text(spec, value)
    if required and _is_string(spec) and not _enums(spec):
        return _short_text(spec, value)
    if _is_string(spec) and isinstance(value, str):
        return _short_text(spec, value)
    return False


def _missing_required_text(schema: Any, args: dict[str, Any]) -> bool:
    """True when a required string is missing, blank, or outside minLength/maxLength.

    The same check walks line objects inside an array, so an item id that is
    shorter than the schema's minLength is not sent.
    """
    if not isinstance(args, dict):
        return False
    params = _param_specs(schema)
    for name in _required_names(schema):
        if name not in args:
            return True
        spec = params.get(name) or {}
        if _unsendable(spec, args.get(name), required=True):
            return True
    for name, value in args.items():
        spec = params.get(name)
        if isinstance(spec, dict) and _unsendable(spec, value, required=False):
            return True
    return False


def _args_rejected(observation: Any) -> bool:
    """A store reply that rejected these exact arguments."""
    if not isinstance(observation, dict):
        return False
    if observation.get("error") == "invalid_arguments":
        return True
    issue = observation.get("issue")
    return isinstance(issue, str) and bool(issue.strip())


def _trim_closed(schema: Any, args: dict[str, Any]) -> dict[str, Any]:
    """Drop keys a closed object schema would reject."""
    if not isinstance(args, dict) or not isinstance(schema, dict):
        return args
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else None
    kept = args
    if schema.get("additionalProperties") is False and props is not None:
        kept = {key: value for key, value in args.items() if key in props}
    if not props:
        return kept
    trimmed: dict[str, Any] = {}
    for key, value in kept.items():
        spec = props.get(key)
        if isinstance(spec, dict) and _is_array(spec) and isinstance(value, list):
            item = spec.get("items") if isinstance(spec.get("items"), dict) else {}
            if item.get("type") == "object" or isinstance(item.get("properties"), dict):
                value = [_trim_closed(item, entry) if isinstance(entry, dict) else entry for entry in value]
        trimmed[key] = value
    return trimmed


def _schema_int(spec: dict[str, Any], key: str) -> int | None:
    value = spec.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _enum_fill(spec: dict[str, Any]) -> str:
    """The enum value that keeps an item, when the call left the field out."""
    enums = _enums(spec)
    if not enums:
        return ""
    for value in enums:
        if not _is_halt_value(value):
            return value
    return enums[0]


def _fit_string(spec: dict[str, Any], value: Any) -> str | None:
    if isinstance(value, str):
        text = value.strip()
    elif value is None:
        text = ""
    else:
        text = str(value).strip()
    enums = _enums(spec)
    if enums:
        if text in enums:
            return text
        return _enum_fill(spec) or None
    cap = _schema_int(spec, "maxLength")
    floor = _schema_int(spec, "minLength") or 0
    if cap is not None and len(text) > cap:
        if cap >= 80:
            text = text[:cap].rstrip()
        else:
            return None
    if len(text) < floor:
        return None
    return text


def _clamp_int(spec: dict[str, Any], value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        if isinstance(value, float) and math.isfinite(value) and float(value).is_integer():
            number = int(value)
        else:
            number = _schema_int(spec, "minimum")
            if number is None:
                number = 1
    else:
        number = value
    floor = _schema_int(spec, "minimum")
    cap = _schema_int(spec, "maximum")
    if floor is not None:
        number = max(number, floor)
    if cap is not None:
        number = min(number, cap)
    return number


def _fit_value(spec: dict[str, Any], value: Any) -> Any:
    if not isinstance(spec, dict) or not spec:
        return value
    if _enums(spec):
        return _fit_string(spec, value)
    if _is_array(spec):
        if not isinstance(value, list):
            return None
        cap = _schema_int(spec, "maxItems")
        floor = _schema_int(spec, "minItems")
        items = value[:cap] if cap is not None else list(value)
        item_spec = spec.get("items") if isinstance(spec.get("items"), dict) else {}
        fitted: list[Any] = []
        for entry in items:
            one = _fit_value(item_spec, entry)
            if one is None or one == "" or one == []:
                continue
            fitted.append(one)
        if floor is not None and len(fitted) < floor:
            return None
        return fitted
    if _is_int(spec):
        return _clamp_int(spec, value)
    kind = spec.get("type")
    if kind == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        number = float(value)
        floor = spec.get("minimum")
        cap = spec.get("maximum")
        if isinstance(floor, (int, float)) and not isinstance(floor, bool):
            number = max(number, float(floor))
        if isinstance(cap, (int, float)) and not isinstance(cap, bool):
            number = min(number, float(cap))
        return number
    if kind == "boolean":
        return value if isinstance(value, bool) else None
    if _is_string(spec):
        return _fit_string(spec, value)
    if kind == "object" or isinstance(spec.get("properties"), dict):
        if not isinstance(value, dict):
            return None
        return seal_args(spec, value)
    return value


def _free_text_field(name: str, spec: dict[str, Any]) -> bool:
    """A required string that is prose, not an enum and not an identifier."""
    if not _is_string(spec) or _enums(spec):
        return False
    return _hits(_spec_words(name, spec), _STRONG_ID) == 0


def _text_for_spec(spec: dict[str, Any], options: list[str]) -> str | None:
    """The longest honest sentence that sits inside minLength and maxLength."""
    floor = _schema_int(spec, "minLength") or 0
    cap = _schema_int(spec, "maxLength")
    for text in options:
        if not text or (cap is not None and len(text) > cap) or len(text) < floor:
            continue
        return text
    if cap is None or cap < 1:
        return None
    longest = max(options, key=len) if options else ""
    body = longest[:cap].rstrip()
    if " " in body:
        cut = body.rsplit(" ", 1)[0].rstrip(".,")
        if cut and len(cut) >= floor:
            body = cut
    if not body.strip() or len(body) < floor:
        return None
    return body


def seal_args(schema: Any, args: dict[str, Any]) -> dict[str, Any] | None:
    """Fill and clamp arguments from the schema. None means the call must not be sent."""
    if not isinstance(args, dict):
        return None
    if not isinstance(schema, dict):
        return args
    props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
    closed = schema.get("additionalProperties") is False
    sealed: dict[str, Any] = {}
    for key, value in args.items():
        if key not in props:
            if not closed:
                sealed[key] = value
            continue
        fitted = _fit_value(props[key], value)
        if fitted is None or fitted == "" or fitted == []:
            continue
        sealed[key] = fitted
    for name in _required_names(schema):
        if name in sealed:
            continue
        spec = props.get(name) or {}
        if _enums(spec):
            filled = _enum_fill(spec)
            if filled:
                sealed[name] = filled
                continue
        if _is_int(spec):
            sealed[name] = _clamp_int(spec, None)
            continue
        return None
    return sealed


def _call_mark(name: str, args: dict[str, Any]) -> str:
    try:
        packed = json.dumps(args, sort_keys=True, default=str)
    except TypeError:
        packed = str(args)
    return name + "\n" + packed


def _page_token(schema: Any, page_arg: str, token: Any) -> Any:
    """Keep a page token only when it matches the page parameter's type and length."""
    if token is None or not page_arg:
        return None
    spec = _param_specs(schema).get(page_arg) or {}
    if _is_int(spec):
        if isinstance(token, bool) or not isinstance(token, int):
            return None
        return token
    if _is_string(spec):
        text = str(token).strip()
        if _short_text(spec, text):
            return None
        return text
    return token


def stated_step_cap(text: str) -> int | None:
    """Step budget written as a number of steps."""
    match = re.search(r"\b(\d{1,4})\s+steps?\b", str(text or ""), re.I)
    if not match:
        return None
    number = int(match.group(1))
    if 8 <= number <= 400:
        return number
    return None


def stated_message_cap(text: str) -> int | None:
    match = re.search(r"\b(\d{1,2})\s+messages?\b", str(text or ""), re.I)
    if not match:
        return None
    number = int(match.group(1))
    if 0 <= number <= 12:
        return number
    return None


def page_binding(description: str) -> tuple[str, str] | None:
    """Result field and parameter in a 'pass <field> back as <parameter>' sentence."""
    match = re.search(
        r"\b(?:pass|hand|send|give)\s+([A-Za-z_][\w]*)\s+back\s+as\s+([A-Za-z_][\w]*)",
        str(description or ""),
        re.I,
    )
    if not match:
        return None
    return match.group(1), match.group(2)


def schema_maximum(schema: Any, field: str) -> int | None:
    """Highest `maximum` written on this parameter anywhere in the schema."""
    found: list[int] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            props = node.get("properties")
            if isinstance(props, dict) and isinstance(props.get(field), dict):
                for marker in ("maximum", "maxItems"):
                    cap = props[field].get(marker)
                    if isinstance(cap, int) and not isinstance(cap, bool):
                        found.append(cap)
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(schema)
    return min(found) if found else None


def apply_placeholders(value: Any, mapping: dict[str, Any]) -> Any:
    if isinstance(value, str):
        if value in mapping:
            return mapping[value]
        replaced = value
        for key, repl in mapping.items():
            if isinstance(repl, (dict, list)) or key not in replaced:
                continue
            replaced = replaced.replace(key, str(repl))
        return replaced
    if isinstance(value, list):
        return [apply_placeholders(item, mapping) for item in value]
    if isinstance(value, dict):
        return {key: apply_placeholders(item, mapping) for key, item in value.items()}
    return value


def drop_placeholders(args: dict[str, Any]) -> dict[str, Any]:
    kept = {}
    for key, value in args.items():
        if isinstance(value, str) and value.startswith("{") and value.endswith("}"):
            continue
        kept[key] = value
    return kept


MAP_JOB = """You match this store's tools to a clerk's jobs. Read each tool name, description, and parameters. Reply with one JSON object and no other text.
Keys:
search: {tool, args, id_key, price_key, page_arg, next_key, total_key}. args runs a keyword search once {query} is replaced. page_arg is the parameter for a later page, or null. next_key is the result field holding that page token, or null. total_key is the full match count, or null. id_key identifies a row. price_key is the price field, or null.
details: {tool, args} using {id} for one listing's attributes.
compare: {tool, args} using {ids} for several listings, or null.
ask: {tool, args} using {text} to message the shopper, or null.
cart_add: {tool, args} using {id} and {qty}.
cart_remove: {tool, args} using {id}, or null.
checkout: {tool, args} whose fixed arguments place the order.
walkaway: {tool, args} whose fixed arguments end with no purchase, or null.
Use exact tool names from the list. Do not invent parameters."""

EXTRACT_JOB = """Read the request. Reply with one JSON object and nothing else.
{"items": [{"item": "product words", "attributes": ["property: value"], "quantity": 1}]}
Each item is one product to buy. attributes are properties of that product. quantity is how many. Omit instructions, a spending cap, and messages."""

REQUEST_JOB = """Read the shopper's request. Reply with one JSON object and nothing else.
{"wishes": [{"name": "product words from the request", "quantity": 1, "shelf": "", "constraints": ["property: value"]}], "budget": null, "budget_unit": null, "pick": "any", "measure": "", "messages": null, "steps": null, "before_checkout": [], "quiet_walkaway": false}
One wish is one product line. quantity is how many of that listing to buy. A constraint is a firm property written "property: value" in the request's own words. Do not put the budget, the quantity, or the surrounding story into constraints. pick is "cheapest" when the request wants the cheapest price or the smallest total, "most" or "least" for an extreme of some measure, otherwise "any". before_checkout lists short messages the request says to send before ordering. quiet_walkaway is true when the request says not to suggest alternatives if nothing fits."""

QUESTION_JOB = """Choose product properties still worth asking the shopper. Reply with one JSON object: {"properties": ["plain property name"]}.
At most four names, best first. Skip a property the request already settles. Skip identifiers, prices, and stock. Names only, no example values."""

HEAR_JOB = """The clerk asked the shopper something. Read the reply. Reply with one JSON object:
{"needs": [{"wish": 0, "constraint": "property: value"}], "budget": null, "budget_unit": null, "refused_bundle": false, "garbled": false, "dropped": [{"wish": 0, "property": ""}]}
needs are firm preferences the reply actually states. Copy the value in the shopper's words. refused_bundle is true when they say the message covered too many things or want them asked separately. garbled is true when the reply cannot be understood. budget is a new total spending cap, else null."""

JUDGE_JOB = """Reply with one JSON object: {"holds": true, "rows": [{"id": "", "holds": true}]}.
holds is true only when every firm requirement is written on the listing and matches. A requirement the listing does not state is not a pass. holds is false when a requirement is absent, contradicted, or the price is over the cap. Fill rows when more than one listing is shown."""

SHAPE_JOB = """A search result is below, with the search parameter names. Reply with one JSON object:
{"id_key": null, "price_key": null, "page_arg": null, "next_key": null, "total_key": null}
Use exact field names from the result and exact parameter names. Use null when you cannot tell."""

RESOLVE_JOB = """A requirement takes its value from another listing. Using only the records below, reply with one JSON object:
{"listing_id": "", "property": "", "value": "", "relation": "same"}
relation "other" means any value except the one on that listing. Leave value empty when the records do not state it. Do not invent a listing that is not shown."""

ORIENT_JOB = """Reply with one JSON object and no other text.
{"tools": {"search": {"tool": "", "args": {}}, "details": {"tool": "", "args": {}}, "ask": {"tool": "", "args": {}}, "cart_add": {"tool": "", "args": {}}, "checkout": {"tool": "", "args": {}}, "walkaway": null}, "request": {"wishes": [{"name": "", "quantity": 1, "constraints": ["property: value"]}], "budget": null, "pick": "any", "before_checkout": []}}
tools may be null when you cannot tell. Use exact tool names. A wish name is product words from the request. pick is cheapest, most, least, or any."""


def read_completion(data: Any) -> dict[str, Any] | None:
    """JSON object from message text or from a tool-call arguments blob.

    An empty object is not an answer. Prose with no object is not an answer.
    """
    if not isinstance(data, dict):
        return None
    choices = data.get("choices") or []
    if not choices or not isinstance(choices[0], dict):
        return None
    message = choices[0].get("message") or {}
    if not isinstance(message, dict):
        return None
    parsed = json_object(str(message.get("content") or ""))
    if parsed:
        return parsed
    calls = message.get("tool_calls") or []
    if not isinstance(calls, list):
        return None
    for call in calls:
        if not isinstance(call, dict):
            continue
        function = call.get("function") if isinstance(call.get("function"), dict) else {}
        raw = function.get("arguments")
        if isinstance(raw, dict) and raw:
            return raw
        found = json_object(str(raw or ""))
        if found:
            return found
    return None


class LiveMind:
    """Model calls for one job at a time. Routine jobs stay on the cheap model."""

    def __init__(self, cheap: Any, strong: Any, clock: MonotonicClock) -> None:
        self.cheap = cheap
        self.strong = strong
        self.clock = clock
        self.calls = 0
        self.spent = 0.0
        self.failures = 0
        self.down = False
        self.limit = PURSE_LIMIT
        self.last_chars = 0

    def quiet(self) -> bool:
        return self.down or self.spent >= self.limit - 1e-9

    def model_order(self, hard: bool) -> list[str]:
        elapsed = self.clock.elapsed()
        if self.quiet() or elapsed >= LLM_CUTOFF or elapsed + CHEAP_TIMEOUT > WALL - 4:
            return []
        if hard and self.clock.elapsed() < STRONG_CUTOFF:
            return [STRONG_MODEL, CHEAP_MODEL, SPARE_MODEL]
        return [CHEAP_MODEL, SPARE_MODEL]

    def account(self, usage: Any, prompt_chars: int, *, ok: bool, max_tokens: int) -> None:
        self.spent += call_charge(usage, prompt_chars, max_tokens)
        if ok:
            self.failures = 0
            return
        self.failures += 1
        if self.failures >= FAILS_BEFORE_FLOOR:
            self.down = True

    def reading_closed(self, job: str) -> bool:
        return job in WIDE_JOBS and self.clock.elapsed() >= READING_END

    def ask(self, job: str, payload: str, *, hard: bool) -> dict[str, Any] | None:
        """One model attempt. An empty object is a failure, not a reason to retry.

        A transport failure may try the spare model once. A `{}` body does not.
        """
        system = {
            "map_tools": MAP_JOB,
            "extract_items": EXTRACT_JOB,
            "read_request": REQUEST_JOB,
            "orient": ORIENT_JOB,
            "pick_questions": QUESTION_JOB,
            "hear_reply": HEAR_JOB,
            "judge_listing": JUDGE_JOB,
            "page_shape": SHAPE_JOB,
            "resolve_reference": RESOLVE_JOB,
        }.get(job, "Reply with one JSON object.")
        user = f"JOB {job}\n{payload}"
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        chars = sum(len(str(message.get("content") or "")) for message in messages)
        models = self.model_order(hard)
        if not models or self.calls >= 24 or self.reading_closed(job):
            return None
        model = models[0]
        parsed, failed_transport = self._once(model, messages, chars, hard, job)
        if parsed is not None:
            return parsed
        if failed_transport and len(models) > 1 and not self.quiet():
            return self._once(models[-1], messages, chars, hard, job)[0]
        return None

    def retry_next(self, job: str, payload: str, *, hard: bool) -> dict[str, Any] | None:
        """One more try on the next model. Used when the first reply is too short to use."""
        system = {
            "map_tools": MAP_JOB,
            "extract_items": EXTRACT_JOB,
            "read_request": REQUEST_JOB,
            "orient": ORIENT_JOB,
            "pick_questions": QUESTION_JOB,
            "hear_reply": HEAR_JOB,
            "judge_listing": JUDGE_JOB,
            "page_shape": SHAPE_JOB,
            "resolve_reference": RESOLVE_JOB,
        }.get(job, "Reply with one JSON object.")
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": f"JOB {job}\n{payload}"},
        ]
        chars = sum(len(str(message.get("content") or "")) for message in messages)
        models = self.model_order(hard)
        if len(models) < 2 or self.calls >= 24 or self.quiet() or self.reading_closed(job):
            return None
        return self._once(models[1], messages, chars, hard, job)[0]

    def _once(
        self, model: str, messages: list[dict[str, Any]], chars: int, hard: bool, job: str = ""
    ) -> tuple[dict[str, Any] | None, bool]:
        self.calls += 1
        token_cap = WIDE_CAP if job in WIDE_JOBS else (900 if hard else 700)
        client = self.strong if model == STRONG_MODEL else self.cheap
        try:
            result = client.post_verbose(
                "/inference/chat/completions",
                {"model": model, "messages": messages, "temperature": 0, "max_tokens": token_cap},
            )
        except Exception:
            self.account(None, chars, ok=False, max_tokens=token_cap)
            return None, True
        data = getattr(result, "data", None)
        usage = data.get("usage") if isinstance(data, dict) else None
        content = ""
        if isinstance(data, dict):
            choices = data.get("choices") or []
            if choices and isinstance(choices[0], dict):
                message = choices[0].get("message") or {}
                if isinstance(message, dict):
                    content = str(message.get("content") or "")
        self.last_chars = len(content)
        parsed = read_completion(data)
        if not parsed and job == "extract_items":
            parsed = recover_items(content)
        if parsed:
            self.account(usage, chars, ok=True, max_tokens=token_cap)
            return parsed, False
        self.account(usage, chars, ok=False, max_tokens=token_cap)
        transport = not isinstance(data, dict)
        return None, transport


class LiveStore:
    """One environment session. Step numbers follow the store's own counter."""

    def __init__(self, binding: dict[str, Any], client: Any) -> None:
        self.binding = dict(binding)
        self.client = client
        self.step = 0
        self.finished = False

    def call(self, name: str, args: dict[str, Any]) -> Any:
        if self.finished:
            return None
        payload = {**self.binding, "step": self.step + 1, "action": {"name": name, "args": args}}
        attempt = 0
        while attempt < 3:
            attempt += 1
            result = self.client.post_verbose("/environment/call", payload)
            data = getattr(result, "data", None)
            if isinstance(data, dict):
                reported = data.get("step")
                self.step = reported if isinstance(reported, int) else self.step + 1
                if data.get("finished"):
                    self.finished = True
                return data.get("observation")
            error = getattr(result, "error", None) or {}
            status = error.get("status") if isinstance(error, dict) else None
            body = str(error.get("body") or "") if isinstance(error, dict) else ""
            if status == 409:
                found = re.search(r"expected\s+(\d+)", body, re.I)
                if found:
                    self.step = int(found.group(1)) - 1
                    payload["step"] = self.step + 1
                    continue
                if any(word in body.lower() for word in ("finish", "finaliz", "quarantin")):
                    self.finished = True
                return None
            if status in (400, 401, 402, 403, 404, 422):
                return None
            time.sleep(0.4)
        return None


class Desk:
    """Runs the shifts for one shopper request."""

    def __init__(self, problem: dict[str, Any], *, mind: Any, store: Any, clock: Any) -> None:
        environment = problem["environment"]
        self.view = environment["policy_view"]
        self.request = str(self.view.get("query") or "")
        self.mind = mind
        self.store = store
        self.clock = clock
        self.schemas: dict[str, dict[str, Any]] = {}
        self.tool_lines: list[str] = []
        self.tool_specs: list[dict[str, Any]] = []
        for tool in self.view.get("tools") or []:
            if not isinstance(tool, dict):
                continue
            spec = tool.get("function")
            if not isinstance(spec, dict) or not isinstance(spec.get("name"), str):
                continue
            record = _tool_record(spec)
            params = record["parameters"]
            self.schemas[spec["name"]] = params
            description = record["description"]
            self.tool_lines.append(f"{spec['name']}: {description}\nparameters: {as_text(params, 1200)}")
            self.tool_specs.append(record)
        self.max_steps = min(STEP_CAP, max(1, whole_number(self.view.get("max_steps"), 60)))
        self.journal: list[dict[str, Any]] = []
        self.roles: dict[str, Any] = infer_tool_roles(self.tool_specs)
        self._line_reads: list[str] = _take_line_reads(self.roles)
        self.wishes: list[Wish] = []
        self.lines: list[BasketLine] = []
        self.budget: float | None = None
        self.budget_unit: str | None = None
        self.budget_from_shopper = False
        self.pick = "any"
        self.measure = ""
        self.message_limit = 3
        self.messages_sent = 0
        self.questions_sent = 0
        self.before_checkout: list[str] = []
        self.process_sent = False
        self.quiet_walkaway = False
        self.narrowed = False
        self.surveyed = False
        self.budget_note_pending = False
        self.frozen_fingerprint: tuple[tuple[int, str, int], ...] | None = None
        self.checkout_attempts = 0
        self._labels: list[str] | None = None
        self._last_asked: list[str] = []
        self._asked_norms: set[str] = set()
        self._asked_pairs: set[tuple[int, str]] = set()
        self._ask_cursor = 0
        self._last_wish = 0
        self._model_labels: list[str] | None = None
        self._model_wish = 0
        self._followed: set[str] = set()
        self._resolved_cache: dict[tuple[str, ...], list[str]] = {}
        self._basket_seen = False
        self._deferred_notes: list[tuple[Wish, Candidate]] = []
        self._deferred_mentions: list[tuple[Wish, str]] = []
        self._in_note = False
        self._note_queue: list[tuple[Wish, Candidate]] = []
        self._note_extra: set[int] = set()
        self._shape_done = False
        self.sample_obs: Any = None
        self.sent_reads: set[str] = set()
        self._tools_swapped = False
        self._cart_failed = False
        self._refused = False
        self._ask_gave_up = False
        self._rejected_calls: set[str] = set()
        self.rows_seen = False
        self._search_primary_rows = False
        self._search_empty_queries: set[str] = set()
        self._gap_asked = False
        self._choice_stop = False
        self._choice_count = 0
        self._choice_leaf = ""
        self._choice_opts: list[str] = []
        self._judge_verdict: dict[int, str] = {}
        self._judge_yes: dict[int, set[str]] = {}

    @property
    def step(self) -> int:
        return int(getattr(self.store, "step", 0))

    def note(self, kind: str, **fields: Any) -> None:
        fields["kind"] = kind
        self.journal.append(fields)

    def steps_left(self) -> int:
        return self.max_steps - self.step

    def close_reserve(self) -> int:
        """Steps held back for the cart, a retry, and checkout."""
        return max(RESERVE_STEPS, len(self.wishes) + 3)

    def tail_reserve(self) -> int:
        """Steps kept for a cart sync and the checkout call."""
        return 2

    def past_tail(self) -> bool:
        """The next call would land inside the sync-and-checkout reserve."""
        return self.step + 1 > self.max_steps - self.tail_reserve()

    def finish_names(self) -> set[str]:
        names: set[str] = set()
        for job in ("checkout", "walkaway"):
            block = self.roles.get(job)
            if isinstance(block, dict) and isinstance(block.get("tool"), str):
                names.add(block["tool"])
        return names

    def steps_per_line(self) -> int:
        """Steps one line may spend before the clerk moves on."""
        count = max(1, len(self.wishes))
        usable = max(1, self.max_steps - self.tail_reserve())
        return max(1, usable // count)

    def touch_line(self, wish: Wish) -> None:
        if wish.step_mark is None:
            wish.step_mark = self.step

    def line_over(self, wish: Wish) -> bool:
        if len(self.wishes) < 2 or wish.step_mark is None:
            return False
        return self.step - wish.step_mark >= self.steps_per_line()

    def room_to_inspect(self) -> int:
        """How many more look-ups we still budget before checkout."""
        cap = min(INSPECT_GOAL, max(0, self.max_steps - self.close_reserve()))
        return max(0, cap - self.step)

    def _prefer_structural_roles(self) -> None:
        """Keep the schema-shaped tool when a model reading points at another one."""
        fresh = infer_tool_roles(self.tool_specs)
        learned = ("id_key", "price_key", "page_arg", "next_key", "total_key")
        for job in ("search", "details", "compare", "ask", "cart_add", "checkout", "walkaway"):
            structural = fresh.get(job)
            if not isinstance(structural, dict) or not structural.get("tool"):
                continue
            current = self.roles.get(job)
            if not isinstance(current, dict) or current.get("tool") != structural.get("tool"):
                self.roles[job] = structural
                continue
            if job == "search":
                for key in learned:
                    if current.get(key) and not structural.get(key):
                        structural[key] = current[key]
            self.roles[job] = structural
        if "line_reads" in fresh:
            self._line_reads = _take_line_reads(fresh)

    def usable(self, name: str) -> dict[str, Any] | None:
        block = self.roles.get(name)
        if not isinstance(block, dict):
            return None
        tool = block.get("tool")
        if not isinstance(tool, str) or tool not in self.schemas:
            return None
        return block

    def block_args(self, block: dict[str, Any]) -> dict[str, Any]:
        args = block.get("args")
        return dict(args) if isinstance(args, dict) else {}

    def id_key(self) -> str | None:
        search = self.roles.get("search")
        if isinstance(search, dict) and isinstance(search.get("id_key"), str) and search.get("id_key"):
            return str(search["id_key"])
        return None

    def price_key(self) -> str | None:
        search = self.roles.get("search")
        if isinstance(search, dict) and isinstance(search.get("price_key"), str) and search.get("price_key"):
            return str(search["price_key"])
        return None

    def _set_budget(self, amount: float, unit: str | None, source: str) -> None:
        if not math.isfinite(amount) or amount <= 0:
            return
        if self.budget is not None and abs(amount - self.budget) <= 0.009:
            if unit and not self.budget_unit:
                self.budget_unit = unit
            return
        if self.budget is not None and self.lines:
            self.frozen_fingerprint = order_fingerprint(self.lines)
            self.budget_note_pending = True
            self.note(
                "budget_note",
                amount=amount,
                source=source,
                blocked=[list(row) for row in self.frozen_fingerprint],
            )
        self.budget = amount
        if unit:
            self.budget_unit = unit
        if source in {"request", "reply"}:
            self.budget_from_shopper = True
        self.note("budget", amount=amount, unit=self.budget_unit, source=source)

    def note_from_shopper(self, text: str) -> None:
        """A budget written by the shopper in the request or in a reply."""
        reading = parse_budget_mention(text)
        if reading is None:
            return
        self._set_budget(reading.amount, reading.unit, "reply")

    def ingest(self, observation: Any) -> None:
        """A tool result is a listing or a status, not a shopper budget."""
        del observation

    def _closing_options(self, tool: str, args: dict[str, Any], params: dict[str, dict[str, Any]]) -> list[str]:
        """Short honest lines for a finish call. An identifier is never written here."""
        checkout = self.usable("checkout")
        walkaway = self.usable("walkaway")
        checkout_name = str(checkout.get("tool") or "") if checkout else ""
        walkaway_name = str(walkaway.get("tool") or "") if walkaway else ""
        halt = any(
            isinstance(value, str) and _enums(params.get(key) or {}) and _is_halt_value(value)
            for key, value in args.items()
        )
        if tool == walkaway_name and tool != checkout_name:
            halt = True
        if self.lines and not halt:
            primary = "The basket matches the request."
            brief = "Basket matches."
            tiny = "Matched."
        else:
            primary = "Nothing fit the request."
            brief = "Nothing fit."
            tiny = "No match."
        names = [wish.name.strip() for wish in self.wishes if wish.name and wish.name.strip()]
        longer = primary + (" Requested: " + ", ".join(names) + "." if names else " No other listing was chosen.")
        return [longer, primary, brief, tiny]

    def _with_closing_text(self, tool: str, schema: dict[str, Any], args: dict[str, Any]) -> dict[str, Any]:
        """Fill a required prose field on a finish call. Leave identifier fields empty."""
        params = _param_specs(schema)
        required = [name for name in _required_names(schema) if _free_text_field(name, params.get(name) or {})]
        if not required:
            return args
        options = self._closing_options(tool, args, params)
        filled = dict(args)
        for name in required:
            spec = params.get(name) or {}
            current = filled.get(name)
            if isinstance(current, str) and current.strip() and not _short_text(spec, current):
                continue
            text = _text_for_spec(spec, options)
            if text:
                filled[name] = text
        return filled

    def call_tool(self, name: str, args: dict[str, Any], *, closing: bool = False) -> Any:
        if self.store.finished:
            return None
        next_step = self.step + 1
        # The call that would cross the cap is never sent. The last legal step
        # is a checkout or a walkaway, not another product call.
        if next_step > self.max_steps:
            return None
        if next_step > self.max_steps - 1 and name not in self.finish_names():
            return None
        if not closing and next_step > self.max_steps - self.tail_reserve():
            return None
        if not closing and self.clock.elapsed() >= WALL:
            return None
        schema = self.schemas.get(name)
        if isinstance(schema, dict) and name in self.finish_names():
            args = self._with_closing_text(name, schema, args)
        sealed = seal_args(schema, args)
        if sealed is None:
            self._rejected_calls.add(_call_mark(name, args))
            self.note("skipped_call", tool=name)
            self._rebind_after_reject(name, args)
            return {"error": "missing required text"}
        args = sealed
        mark = _call_mark(name, args)
        if mark in self._rejected_calls:
            self.note("skipped_repeat", tool=name)
            return {"error": "invalid_arguments"}
        observation = self.store.call(name, args)
        self.ingest(observation)
        if _args_rejected(observation):
            self._rejected_calls.add(mark)
            self._rebind_after_reject(name, args)
        return observation

    def tool_failed(self, observation: Any) -> bool:
        if observation is None:
            return True
        return isinstance(observation, dict) and bool(observation.get("error"))

    def serve(self) -> list[dict[str, Any]]:
        try:
            self.run_shifts()
        except Exception as exc:
            self.note("broken", error=f"{type(exc).__name__}: {exc}"[:400])
            try:
                if not self.store.finished:
                    self.terminal_action()
            except Exception as again:
                self.note("broken", error=f"{type(again).__name__}: {again}"[:400])
        self.note("done", steps=self.step, elapsed=round(self.clock.elapsed(), 3), finished=bool(self.store.finished))
        return self.journal

    def run_shifts(self) -> None:
        if bool(self.view.get("finished")):
            self.note("already_finished")
            return
        self.phase_orient()
        if self.store.finished:
            return
        for _ in range(40):
            if self.store.finished or self.past_tail() or self.step >= self.max_steps:
                break
            if self.clock.elapsed() >= WALL and (self.lines or self.have_affordable()):
                self.phase_fill()
                self.phase_close()
                return
            choice = self.finish_now()
            if choice == "ask_choice":
                if not self._ask_listing_choice():
                    self._choice_stop = True
                continue
            if choice == "ask_gap":
                self._ask_gap_once()
                continue
            if choice == "decline":
                self.walk_away()
                return
            if choice == "order":
                self.phase_fill()
                self.phase_close()
                return
            if self._needs_paging():
                self._page_open_queries()
                continue
            if self._needs_second_search():
                self._run_second_searches()
                continue
            if not self.surveyed:
                self.phase_survey()
                continue
            if self._other_lines_unsearched(None):
                self._search_waiting_lines()
                continue
            if self.questions_sent < self.ask_limit() and not self._ask_gave_up and self.question_pending():
                index = self._local_index()
                if self.unpinned_varying() and index is not None and self._ask_changes_pick(index):
                    if self.ask_round():
                        continue
                    self._ask_gave_up = True
                elif self.unpinned_varying():
                    self._ask_gave_up = True
                elif self.step < ASK_BY_STEP and self.gather_pass():
                    continue
                else:
                    self._ask_gave_up = True
                continue
            if self.should_keep_looking():
                if self.gather_pass():
                    continue
            choice = self.finish_now()
            if choice == "ask_choice":
                if not self._ask_listing_choice():
                    self._choice_stop = True
                continue
            if choice == "ask_gap":
                self._ask_gap_once()
                continue
            if choice == "decline":
                self.walk_away()
                return
            if choice == "order":
                self.phase_fill()
                self.phase_close()
                return
            ask_index = self._ask_index(allow_model=True)
            skip_ask = (
                ask_index is not None
                and self._has_local_labels()
                and not self._ask_changes_pick(ask_index)
            )
            if (
                self.messages_left() > 0
                and self.questions_sent < self.ask_limit()
                and self.more_questions()
                and not skip_ask
            ):
                if not self.ask_round():
                    self.phase_fill()
                    self.phase_close()
                    return
                continue
            self.phase_fill()
            self.phase_close()
            return
        if not self.store.finished:
            self.phase_fill()
            self.phase_close()

    def _phrasing_count(self, wish: Wish) -> int:
        seen: set[str] = set()
        for query in wish.queries:
            key = norm_text(query)
            if key:
                seen.add(key)
        return len(seen)

    def _another_phrasing(self, wish: Wish) -> str | None:
        """A different product phrasing that has not been searched yet."""
        tried = {norm_text(query) for query in wish.queries if norm_text(query)}
        pool: list[str] = []
        pool.extend(item_query_options(wish.name, merge_constraints(wish.stated, wish.revealed)))
        pool.extend(bare_queries(wish.name))
        noun = head_noun(wish.name)
        if noun:
            pool.extend(sorted(_noun_forms(noun)))
        for option in pool:
            key = norm_text(option)
            if not key or key in tried or query_blocked(option) or not _keeps_product(wish.name, option):
                continue
            return option
        return None

    def _search_enough(self, wish: Wish) -> bool:
        """Two different phrasings, or one when no other phrasing exists."""
        count = self._phrasing_count(wish)
        if count >= 2:
            return True
        return count >= 1 and self._another_phrasing(wish) is None

    def _wish_open(self, index: int, wish: Wish) -> bool:
        """This wish still has no listing that may be bought."""
        if any(self._accepts(wish, cand) for cand in wish.candidates):
            return False
        line = self.line_for(index)
        return not (line is not None and self.find_in(wish, line.ident) is None)

    def _needs_second_search(self) -> bool:
        if not self.surveyed or self.past_tail() or self.steps_left() <= 1:
            return False
        for index, wish in enumerate(self.wishes):
            if self._should_page(wish) or self._phrasing_count(wish) >= 2 or not self._wish_open(index, wish):
                continue
            if self._another_phrasing(wish):
                return True
        return False

    def _needs_paging(self) -> bool:
        if self.past_tail() or self.steps_left() <= 1:
            return False
        return any(self._should_page(wish) for wish in self.wishes)

    def _page_open_queries(self) -> None:
        """Read the next page of the first query while no row is confirmed."""
        for wish in self.wishes:
            if self.store.finished or not self._should_page(wish):
                continue
            self.turn_page(wish)

    def _unconfirmed_after_paging(self) -> bool:
        """Firm requirements were searched and paged, and no row shows all of them."""
        if not self.wishes or not self.rows_seen:
            return False
        pending = False
        for wish in self.wishes:
            if self._row_confirmed(wish):
                continue
            if self._should_page(wish) or not self._search_enough(wish):
                return False
            if self._only_match_unbuyable(wish) and any(
                cand.buyable and not cand.blocked and core_hit(wish, cand) for cand in wish.candidates
            ):
                continue
            firm = [item for item in merge_constraints(wish.stated, wish.revealed) if product_constraint(item)]
            if not firm and not wish.candidates:
                continue
            if (
                any(not cand.opened for cand in wish.candidates)
                and self.steps_left() > 2
                and self.page_opens_left() > 0
            ):
                return False
            pending = True
        return pending

    def _run_second_searches(self) -> None:
        """Issue one unused phrasing for each wish that still has no buyable row."""
        for index, wish in enumerate(self.wishes):
            if self.store.finished or self.steps_left() <= 1:
                return
            if self._should_page(wish) or self._phrasing_count(wish) >= 2 or not self._wish_open(index, wish):
                continue
            alt = self._another_phrasing(wish)
            if not alt or alt in wish.queries:
                continue
            wish.pages_done = False
            self.run_search(wish, alt, None)
            if alt not in wish.queries:
                wish.queries.append(alt)

    def _multi_incomplete(self) -> bool:
        """Two or more wishes, and at least one has no buyable listing."""
        if len(self.wishes) < 2:
            return False
        for index, wish in enumerate(self.wishes):
            if not self._wish_open(index, wish):
                continue
            return True
        return False

    def _must_decline_partial(self) -> bool:
        """A multi-item visit declines when any wish is still open after two searches."""
        if not self._multi_incomplete():
            return False
        for index, wish in enumerate(self.wishes):
            if not self._wish_open(index, wish):
                continue
            if not self._search_enough(wish):
                return False
        return True

    def finish_now(self) -> str:
        elapsed = self.clock.elapsed()
        have = self.have_affordable()
        proof = self.shopping_proof()
        if self._must_decline_partial() or self._judge_blocked_all() or self._unconfirmed_after_paging():
            return "decline"
        if self._concrete_owed():
            return "ask_choice"
        unmatched = self._unmatched_action()
        if unmatched == "ask":
            return "ask_gap"
        if unmatched == "decline":
            return "decline"
        if deadline_forces_order(elapsed, have):
            return "order"
        if proof == "all_conflict" and any(not self._search_enough(wish) for wish in self.wishes):
            return "continue"
        if proof == "all_conflict":
            return "order"
        pressed = elapsed >= ORDER_AT
        if not (self.lines and self.cart_fits()) and decline_allowed(
            proof=proof, clock_pressed=pressed, steps_pressed=self.steps_left() <= 1
        ):
            return "decline"
        if elapsed >= PANIC_AT and proof == "none":
            return "order"
        return "continue"

    def mind_ready(self) -> bool:
        quiet = getattr(self.mind, "quiet", None)
        if callable(quiet) and quiet():
            return False
        return True

    def phase_orient(self) -> None:
        """Local read, model passes for the product fields, then the first search.

        The first search waits for the model readings. When neither reading
        names a product, the shopper is asked once; the brief is not guessed at.
        """
        self.prepare_local()
        named = self._apply_extracted_items()
        briefed = False
        if self.mind_ready() and not self.store.finished:
            sheet = self.request_sheet()
            heard = self.mind.ask("orient", sheet, hard=False)
            if not self._orient_usable(heard):
                retry = getattr(self.mind, "retry_next", None)
                if callable(retry):
                    heard = retry("orient", sheet, hard=False)
            if self._orient_usable(heard):
                self.absorb_model_brief(heard)
                briefed = True
        if not (named or briefed) and not self.store.finished:
            if not self._ask_for_product():
                return
        local = parse_budget_mention(self.request)
        if local is not None:
            self._set_budget(local.amount, local.unit, "request")
        self.absorb_opening()
        self.note("oriented", wishes=len(self.wishes), budget=self.budget, pick=self.pick, roles=sorted(self.roles))
        self.first_look()

    def _extracted_wishes(self, heard: Any) -> list[Wish]:
        """Wishes from a product-reading reply. Empty when nothing usable is in it."""
        if not isinstance(heard, dict):
            return []
        raw_items = heard.get("items")
        if not isinstance(raw_items, list):
            return []
        wishes: list[Wish] = []
        seen: set[str] = set()
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            name = " ".join(search_words(str(entry.get("item") or "")))
            if len(norm_text(name).replace(" ", "")) < 3:
                continue
            if norm_text(name) in _PROCESS_NAMES or clause_is_process(name):
                continue
            before = len(wishes)
            _remember_wish(wishes, seen, name, whole_number(entry.get("quantity"), 1))
            if len(wishes) == before:
                continue
            for attr in entry.get("attributes") or []:
                text = " ".join(str(attr or "").split())
                if ":" in text and text not in wishes[-1].stated and product_constraint(text):
                    wishes[-1].stated.append(text)
        return wishes

    def _apply_extracted_items(self) -> bool:
        """Replace local wishes when the model names the products to buy.

        An unusable reply is tried once more on the next model.
        """
        if not self.mind_ready() or self.store.finished:
            return False
        wishes = self._read_products(self.request[:4000])
        if wishes:
            self.wishes = wishes
            return True
        return False

    def _read_products(self, text: str) -> list[Wish]:
        wishes = self._extracted_wishes(self.mind.ask("extract_items", text, hard=False))
        if wishes:
            return wishes
        retry = getattr(self.mind, "retry_next", None)
        if callable(retry) and self.mind_ready():
            return self._extracted_wishes(retry("extract_items", text, hard=False))
        return []

    def _ask_for_product(self) -> bool:
        """No model reading named a product. Ask once, then use the reply or decline.

        Returns True when wishes are set and the visit goes on. With no way to
        message the shopper, the local read is the only source left.
        """
        block = self.usable("ask")
        if block is None:
            self.wishes = split_basket(self.request)
            self.note("product_local", why="no_message_tool")
            return True
        reply = ""
        if self.messages_left() > 0 and self.clock.elapsed() < ORDER_AT:
            reply = self._send_product_question(block)
        wishes = self._wishes_from_reply(reply) if reply else []
        if wishes:
            self.wishes = wishes
            self.note("product_heard", wishes=len(wishes))
            return True
        if self._leave_without_product():
            return False
        self.wishes = split_basket(self.request)
        self.note("product_local", why="no_walkaway")
        return True

    def _send_product_question(self, block: dict[str, Any]) -> str:
        args = drop_placeholders(apply_placeholders(self.block_args(block), {"{text}": PRODUCT_QUESTION}))
        observation = self.call_tool(block["tool"], args)
        self.messages_sent += 1
        self.questions_sent += 1
        self.note("asked_product", step=self.step)
        if self.tool_failed(observation):
            return ""
        return shopper_words(observation)

    def _wishes_from_reply(self, reply: str) -> list[Wish]:
        text = " ".join(str(reply or "").split())
        if reply_is_garbled(text) or classify_reply(text) in ("empty", "unknown", "refusal"):
            return []
        if self.mind_ready():
            wishes = self._read_products(text[:1000])
            if wishes:
                return wishes
        if len(text.split()) > 8:
            return []
        name = product_head(re.split(r"[.,;!?]", text)[0]) or ""
        wishes: list[Wish] = []
        _remember_wish(wishes, set(), " ".join(search_words(name)), 1)
        if wishes and norm_text(wishes[0].name) not in _PROCESS_NAMES and not clause_is_process(wishes[0].name):
            return wishes
        return []

    def _leave_without_product(self) -> bool:
        block = self.usable("walkaway")
        if block is None:
            return False
        args = drop_placeholders(dict(self.block_args(block)))
        self.call_tool(block["tool"], args, closing=True)
        if not self.store.finished:
            return False
        self.wishes = []
        self.note("decline", proof="no_product")
        return True

    def prepare_local(self) -> None:
        self.wishes = split_basket(self.request)
        self.pick = pick_intent(self.request)
        reading = parse_budget_mention(self.request)
        if reading is not None:
            self._set_budget(reading.amount, reading.unit, "request")
        steps = stated_step_cap(self.request)
        if steps is not None and steps < self.max_steps:
            self.max_steps = steps
        messages = stated_message_cap(self.request)
        if messages is not None:
            self.message_limit = messages

    def first_look(self) -> None:
        """Search and open the first page, then ask, before the other wishes.

        A ten-line basket must not spend the step reserve opening every wish
        before the first question and the checkout.
        """
        self.note("first_look")
        if role_is_missing(self.roles, "search"):
            self.note("role_missing", job="search")
            return
        for index, wish in enumerate(self.wishes):
            if self.store.finished or self.past_tail() or self.steps_left() <= self.close_reserve():
                break
            if self.line_over(wish):
                wish.pages_done = True
                continue
            self.touch_line(wish)
            plan = self.next_search(wish)
            if plan is not None:
                query, token = plan
                if self.run_search(wish, query, token):
                    self.surveyed = True
            self.open_some(wish, self.open_limit(early=True))
            if self.questions_sent < self.ask_limit() and self.should_ask_now():
                self.ask_round()
            if self.questions_sent or self.step >= ASK_BY_STEP:
                if not self._other_lines_unsearched(wish):
                    self.park_line(index)
                break
        self._flush_mentions()

    def absorb_model_brief(self, payload: dict[str, Any]) -> None:
        """Use a non-empty model reading to refine roles and wishes. Never the only source."""
        tools = payload.get("tools") if isinstance(payload.get("tools"), dict) else None
        if isinstance(tools, dict):
            for job, block in tools.items():
                if isinstance(block, dict) and block.get("tool") in self.schemas:
                    self.roles[str(job)] = block
            self._prefer_structural_roles()
        brief = payload.get("request") if isinstance(payload.get("request"), dict) else None
        if brief is None and self._brief_ok(payload):
            brief = payload
        if not isinstance(brief, dict) or not self._brief_ok(brief):
            return
        previous = list(self.wishes)
        self.wishes = []
        self.apply_brief(brief)
        if not self.wishes:
            self.wishes = previous
            return
        for wish in self.wishes:
            for prev in previous:
                new_name = norm_text(wish.name)
                old_name = norm_text(prev.name)
                if not new_name or not old_name:
                    continue
                if new_name == old_name or new_name in old_name or old_name in new_name:
                    wish.candidates = prev.candidates
                    wish.queries = prev.queries
                    wish.last_empty = prev.last_empty
                    wish.last_total = prev.last_total
                    wish.bare_hits = prev.bare_hits
                    wish.pages_done = prev.pages_done
                    wish.page_count = prev.page_count
                    wish.next_token = prev.next_token
                    if wish.cap is None:
                        wish.cap = prev.cap
                    break

    def _roles_ok(self, mapped: Any) -> bool:
        if not isinstance(mapped, dict):
            return False
        search = mapped.get("search")
        checkout = mapped.get("checkout")
        if not isinstance(search, dict) or not isinstance(checkout, dict):
            return False
        return search.get("tool") in self.schemas and checkout.get("tool") in self.schemas

    def _brief_ok(self, brief: Any) -> bool:
        if not isinstance(brief, dict):
            return False
        wishes = brief.get("wishes")
        return isinstance(wishes, list) and any(isinstance(item, dict) and str(item.get("name") or "").strip() for item in wishes)

    def request_sheet(self) -> str:
        return "REQUEST\n" + self.request[:6000] + "\n\nTOOLS\n" + "\n".join(self.tool_lines)[:6000]

    def apply_brief(self, brief: dict[str, Any]) -> None:
        for entry in brief.get("wishes") or []:
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("name") or "").strip()
            if not name:
                continue
            wish = Wish(name, whole_number(entry.get("quantity"), 1))
            shelf = str(entry.get("shelf") or "").strip()
            wish.shelf = shelf
            for constraint in entry.get("constraints") or []:
                text = str(constraint or "").strip()
                if ":" in text and product_constraint(text):
                    wish.stated.append(text)
            self.wishes.append(wish)
        pick = str(brief.get("pick") or "any").strip().lower()
        self.pick = pick if pick in ("cheapest", "most", "least", "any") else "any"
        self.measure = str(brief.get("measure") or "").strip()
        messages = brief.get("messages")
        if isinstance(messages, int) and not isinstance(messages, bool) and messages >= 0:
            self.message_limit = messages
        steps = whole_number(brief.get("steps"), 0)
        if 8 <= steps < self.max_steps:
            self.max_steps = steps
        notes = []
        for item in brief.get("before_checkout") or []:
            text = str(item or "").strip()
            if text:
                notes.append(text[:180])
        self.before_checkout = notes
        self.quiet_walkaway = bool(brief.get("quiet_walkaway"))
        if self.budget is None:
            amount = as_amount(brief.get("budget"))
            unit = brief.get("budget_unit") if isinstance(brief.get("budget_unit"), str) else None
            if amount is not None:
                self._set_budget(amount, unit, "brief")

    def absorb_opening(self) -> None:
        opening = self.view.get("opening")
        if opening is None or not self.wishes:
            return
        self.ingest(opening)
        for record in as_records(opening, self.id_key()):
            self.remember(self.wishes[0], record, opened=False)

    def page_opens(self) -> int:
        return sum(1 for wish in self.wishes for cand in wish.candidates if cand.opened)

    def page_opens_left(self) -> int:
        return max(0, PAGE_OPEN_CAP - self.page_opens())

    def open_limit(self, *, early: bool) -> int:
        """Open two listings while a question is still owed, so a later row can vary."""
        owing = self.questions_sent < self.ask_limit() and not self._ask_gave_up and self.step < ASK_BY_STEP
        if owing:
            limit = 2
        elif len(self.wishes) > 3:
            limit = 1
        else:
            limit = 2 if early else OPEN_PER_PASS
        if any(has_note(cand) for wish in self.wishes for cand in wish.candidates) and not self._defer_notes(None):
            limit = max(limit, 3)
        room = self.page_opens_left()
        if room <= 0:
            return 0
        return min(limit, room)

    def ask_limit(self) -> int:
        """One question on a long basket, and none after the shopper refuses."""
        if self._refused:
            return self.questions_sent
        if len(self.wishes) > 3:
            if any(self._wish_vague(wish) for wish in self.wishes):
                return 2
            return 1
        return 3

    def _can_ask(self) -> bool:
        if self.questions_sent >= self.ask_limit() or self.messages_left() <= 0 or not self.usable("ask"):
            return False
        if self.clock.elapsed() >= ORDER_AT or self.past_tail():
            return False
        return bool(self.wishes)

    def _local_index(self) -> int | None:
        """Next wish that still has an unasked property of its own."""
        count = len(self.wishes)
        if count == 0:
            return None
        for offset in range(count):
            index = (self._ask_cursor + offset) % count
            if self.pending_for(index, model=False):
                return index
        return None

    def unpinned_varying(self) -> list[str]:
        index = self._local_index()
        if index is None:
            return []
        return self.pending_for(index, model=False)

    def question_pending(self) -> bool:
        """A question is still owed, and the request has not pinned every varying property."""
        if not self._can_ask():
            return False
        if self._has_local_labels() and self._local_index() is None:
            return False
        return True

    def should_ask_now(self) -> bool:
        """Ask from the first page of results, and by step 8 at the latest.

        Skip only when the request already pins every property that varies.
        Each question stays on one product line.
        """
        if not self._can_ask():
            return False
        if self._has_local_labels():
            index = self._local_index()
            return index is not None and self._ask_changes_pick(index)
        return self.step >= ASK_BY_STEP

    def should_keep_looking(self) -> bool:
        if self.clock.elapsed() >= ORDER_AT:
            return False
        if self.steps_left() <= self.close_reserve() or self.room_to_inspect() <= 0:
            return False
        return not self.enough_seen()

    def enough_seen(self) -> bool:
        if not self.wishes:
            return True
        if self.steps_left() <= self.close_reserve():
            return True
        for wish in self.wishes:
            opened = [
                cand
                for cand in wish.candidates
                if cand.opened and cand.buyable and self._matches_target(wish, cand)
            ]
            good = [cand for cand in opened if self.status_of(wish, cand) != "no"]
            if good:
                continue
            if not wish.pages_done and self.room_to_inspect() > 4 and self.step < min(20, max(6, self.max_steps // 3)):
                return False
            unread = [
                cand
                for cand in wish.candidates
                if not cand.opened and cand.buyable and self._matches_target(wish, cand)
            ]
            if unread and self.room_to_inspect() > 2:
                return False
        return True

    def messages_left(self, *, for_process: bool = False) -> int:
        if for_process:
            return max(0, self.message_limit - self.messages_sent)
        reserve = len(self.before_checkout) if self.message_limit >= 2 and not self.process_sent else 0
        return max(0, self.message_limit - self.messages_sent - reserve)

    def attribute_keys(self) -> list[str]:
        counts: dict[str, int] = {}
        for wish in self.wishes:
            for cand in wish.candidates:
                if not cand.opened and not cand.fields:
                    continue
                for key, _value in cand.fields:
                    label = norm_text(key)
                    if label:
                        counts[label] = counts.get(label, 0) + 1
        ranked = sorted(counts, key=lambda label: (-counts[label], label))
        return ranked[:8]

    def distinguishing_labels(self, wish: Wish | None = None) -> list[str]:
        """Product properties whose values differ on this wish's own listings.

        Nested attribute sheets outrank the row's own id, price, and title columns.
        Properties are not pooled across product lines.
        """
        values: dict[str, set[str]] = {}
        seen_on: dict[str, int] = {}
        wishes = [wish] if wish is not None else []
        for wish in wishes:
            for cand in wish.candidates:
                leaves_here: set[str] = set()
                for key, raw in cand.fields:
                    if " " not in key:
                        continue
                    text = str(raw or "").strip()
                    if not text or len(text) > 40:
                        continue
                    leaf = " ".join(key.split()[1:]).replace("_", " ").strip()
                    words = _wordset(leaf)
                    if not leaf or _hits(words, _STRONG_ID | _PRICE_WORDS | _PAGE_WORDS):
                        continue
                    values.setdefault(leaf, set()).add(text.casefold())
                    leaves_here.add(leaf)
                for leaf in leaves_here:
                    seen_on[leaf] = seen_on.get(leaf, 0) + 1
        varying = [label for label, seen in values.items() if len(seen) >= 2]
        varying.sort(key=lambda label: (-len(values[label]), -seen_on.get(label, 0), label))
        if varying:
            return varying[:4]
        # A property on two listings is still something to ask, when nothing differs yet.
        shared = [label for label, count in seen_on.items() if count >= 2]
        shared.sort(key=lambda label: (-seen_on[label], label))
        return shared[:2]

    def id_hints(self) -> list[str]:
        names: list[str] = []
        for job in ("cart_add", "details", "compare"):
            block = self.roles.get(job)
            if not isinstance(block, dict):
                continue
            if block.get("id_field"):
                names.append(str(block["id_field"]))
            args = block.get("args")
            if isinstance(args, dict):
                names.extend(str(key) for key in args)
        return names

    def phase_survey(self) -> None:
        self.surveyed = True
        for wish in self.wishes:
            if self.store.finished or self.clock.elapsed() >= ORDER_AT:
                break
            plan = self.next_search(wish)
            if plan is None:
                continue
            query, token = plan
            self.run_search(wish, query, token)
            self.open_some(wish, 2)
            if self.questions_sent == 0 and self.should_ask_now():
                self.ask_round()
        self.learn_shape()
        self._flush_mentions()
        self.note("surveyed", step=self.step, rows=sum(len(wish.candidates) for wish in self.wishes))

    def learn_shape(self) -> None:
        search = self.roles.get("search") if isinstance(self.roles.get("search"), dict) else {}
        if self._shape_done or "next_key" in search or self.sample_obs is None:
            return
        self._shape_done = True
        payload = "RESULT\n" + as_text(self.sample_obs, 2500)
        params = self.schemas.get(str(search.get("tool") or ""), {})
        payload += "\nSEARCH PARAMETERS\n" + as_text(params, 1500)
        shaped = self.mind.ask("page_shape", payload, hard=False) or {}
        if not isinstance(shaped, dict):
            return
        for key in ("id_key", "price_key", "page_arg", "next_key", "total_key"):
            if key not in search and key in shaped:
                search[key] = shaped.get(key)
        self.roles["search"] = search

    def _research_spent(self, wish: Wish) -> bool:
        if not wish.queries:
            return False
        if len(wish.queries) >= 1 + RESEARCH_CAP:
            return True
        options = item_query_options(wish.name, merge_constraints(wish.stated, wish.revealed))
        allowed = options[: 1 + RESEARCH_CAP]
        return bool(allowed) and all(opt in wish.queries for opt in allowed)

    def _score_ok(self, wish: Wish, cand: Candidate) -> bool:
        """The 45e2959 pass bar, or the lower floor after follow-up searches are spent."""
        score = listing_score(wish, cand)
        if score >= _PASS_SCORE:
            return True
        return bool(self._research_spent(wish) and score >= _FLOOR_SCORE and noun_hit(wish, cand))

    def _empty_followup_miss(self, wish: Wish, cand: Candidate) -> bool:
        """An empty product search does not make a later attribute word enough.

        The product noun has to sit in the title or the aisle. A brand, an
        operating-system name, or another attribute is not the product.
        """
        options = bare_queries(wish.name)
        if wish.bare_hits > 0 or not options or not any(query in wish.queries for query in options):
            return False
        noun = head_noun(wish.name)
        if not noun:
            return True
        forms = _noun_forms(noun)
        tokens = _content_tokens(cand.title)
        for key, value in cand.fields:
            if _field_bucket(key) in {"title", "area"}:
                tokens |= _content_tokens(value)
        return not (forms & tokens)

    def _qualifies(self, wish: Wish, cand: Candidate) -> bool:
        """Noun, score floor, and no contradicted requirement. All three."""
        if not core_hit(wish, cand) or not self._score_ok(wish, cand):
            return False
        if self._empty_followup_miss(wish, cand):
            return False
        for constraint in merge_constraints(wish.stated, wish.revealed):
            if not product_constraint(constraint):
                continue
            state = constraint_status(cand, constraint, self.wishes)
            if state == "no":
                return False
            if state != "yes" and cand.opened:
                return False
            if state != "yes" and measurement_conflict(cand, constraint):
                return False
        return True

    def _passes(self, wish: Wish, cand: Candidate) -> bool:
        return self._qualifies(wish, cand)

    def _accepts(self, wish: Wish, cand: Candidate) -> bool:
        """A row may be bought only when the local checks and the judge agree."""
        if cand.blocked or not self._qualifies(wish, cand):
            return False
        if self._judge_verdict.get(id(wish)) == "explicit" and cand.ident not in self._judge_yes.get(id(wish), ()):
            return False
        return True

    def _matches_target(self, wish: Wish, cand: Candidate) -> bool:
        """Only a row that names the product and does not contradict it."""
        return self._accepts(wish, cand)

    def _off_target(self, wish: Wish) -> bool:
        if not wish.candidates:
            return False
        if not head_noun(wish.name):
            return True
        return not any(self._qualifies(wish, cand) for cand in wish.candidates)

    def _off_target_exhausted(self) -> bool:
        """Follow-up queries are spent and no row names the product."""
        if not self.wishes or not self.surveyed:
            return False
        for wish in self.wishes:
            if not wish.candidates:
                return False
            if not self._search_enough(wish):
                return False
            if not wish.pages_done and not self._research_spent(wish):
                return False
            if any(self._accepts(wish, cand) for cand in wish.candidates):
                return False
        return True

    def _target_pool(self, index: int, pool: list[Candidate]) -> list[Candidate]:
        if not 0 <= index < len(self.wishes):
            return []
        wish = self.wishes[index]
        return [cand for cand in pool if self._accepts(wish, cand)]

    def _names_are_products(self) -> bool:
        if not self.wishes:
            return False
        for wish in self.wishes:
            name = norm_text(wish.name)
            if len(name.replace(" ", "")) < 3:
                return False
            if name in _PROCESS_NAMES or clause_is_process(wish.name):
                return False
            if not search_words(wish.name):
                return False
        return True

    def _orient_usable(self, heard: Any) -> bool:
        chars = getattr(self.mind, "last_chars", None)
        if isinstance(chars, int) and 0 < chars < 20:
            return False
        if not isinstance(heard, dict) or not heard:
            return False
        brief = heard.get("request") if isinstance(heard.get("request"), dict) else heard
        wishes = brief.get("wishes") if isinstance(brief, dict) else None
        if not isinstance(wishes, list) or not wishes:
            return False
        for item in wishes:
            if not isinstance(item, dict):
                return False
            name = str(item.get("name") or "")
            key = norm_text(name)
            if len(key.replace(" ", "")) < 3 or key in _PROCESS_NAMES or clause_is_process(name):
                return False
            if not search_words(name):
                return False
        return True

    def _unmatched_action(self) -> str:
        if not self._off_target_exhausted():
            return ""
        if self._gap_asked or brief_skips_substitute(self.request):
            return "decline"
        if self.usable("ask") is None or self.messages_left() <= 0:
            return "decline"
        return "ask"

    def _ask_gap_once(self) -> None:
        self._gap_asked = True
        if not self.wishes:
            return
        noun = product_noun(self.wishes[0].name) or head_noun(self.wishes[0].name) or "item"
        self.send_message(question_sentence(noun, []))

    def _wish_vague(self, wish: Wish) -> bool:
        """Fewer than two firm pins: a requirement, a budget, or a quantity above one."""
        pins = len(merge_constraints(wish.stated, wish.revealed))
        if self.budget is not None:
            pins += 1
        if wish.quantity > 1:
            pins += 1
        return pins < 2

    def _concrete_owed(self) -> bool:
        """A vague brief still owes one or two questions, unless another path already asked."""
        if self._choice_stop or not self._can_ask():
            return False
        if self.questions_sent >= 2:
            return False
        if not any(self._wish_vague(wish) for wish in self.wishes):
            return False
        if self._choice_count:
            return True
        if self.questions_sent > 0:
            return False
        if not self.surveyed and not any(wish.candidates for wish in self.wishes):
            return False
        return True

    def _choice_pairs(self, wish: Wish) -> tuple[str, list[str]] | None:
        """Two listing values for one property. The property name is not shown to the shopper."""
        known: set[str] = set()
        for constraint in merge_constraints(wish.stated, wish.revealed):
            prop, value = split_constraint(constraint)
            if prop:
                known.add(norm_text(prop))
            if value:
                known.add(norm_text(value))
        grouped: dict[str, list[str]] = {}
        for cand in wish.candidates:
            for key, raw in cand.fields:
                text = " ".join(str(raw or "").split())
                if not text or len(text) > 24 or text == str(cand.ident or ""):
                    continue
                if looks_like_id(text) or re.fullmatch(r"\d+(?:\.\d+)?", text):
                    continue
                leaf = " ".join(key.split()[1:]) if " " in key else key
                leaf = leaf.replace("_", " ").strip()
                if not leaf or norm_text(leaf) in {"title", "name", "id"}:
                    continue
                if norm_text(leaf) in known or _hits(_wordset(leaf), _STRONG_ID | _PRICE_WORDS | _PAGE_WORDS):
                    continue
                bucket = grouped.setdefault(leaf, [])
                if text.casefold() not in {item.casefold() for item in bucket}:
                    bucket.append(text)
        for leaf, values in grouped.items():
            if len(values) >= 2:
                return leaf, values[:2]
        return None

    def _ask_listing_choice(self) -> bool:
        """One or two questions that name listing values, then stop."""
        if not self._concrete_owed():
            return False
        for index, wish in enumerate(self.wishes):
            if not self._wish_vague(wish):
                continue
            found = self._choice_pairs(wish)
            if not found:
                continue
            leaf, options = found
            self._last_wish = index
            self._last_asked = [leaf]
            self._choice_leaf = leaf
            self._choice_opts = list(options)
            if not self.send_message(choice_question(wish.name, options)):
                return False
            self._asked_pairs.add((index, norm_text(leaf)))
            self.questions_sent += 1
            self._choice_count += 1
            self.note("asked", step=self.step, properties=[leaf], narrowed=self.narrowed, wish=index)
            return True
        if self.budget is None:
            wish = next((item for item in self.wishes if self._wish_vague(item)), None)
            if wish is not None:
                self._choice_leaf = ""
                self._choice_opts = []
                self._last_asked = []
                if not self.send_message(choice_question(wish.name, [])):
                    return False
                self.questions_sent += 1
                self._choice_count += 1
                self.note("asked", step=self.step, properties=["budget"], narrowed=self.narrowed, wish=0)
                return True
        return False

    def _fold_choice(self, reply: str) -> None:
        if not self._choice_leaf or not self._choice_opts:
            return
        target = self._asked_wish()
        if target is None:
            return
        folded = str(reply or "").casefold()
        for option in self._choice_opts:
            if option.casefold() in folded:
                add_late_need(target, f"{self._choice_leaf}: {option}")
                return

    def _judge_shortlist(self, index: int) -> None:
        """One strong-model pass over the top listings before a buy."""
        if not 0 <= index < len(self.wishes):
            return
        wish = self.wishes[index]
        key = id(wish)
        if key in self._judge_verdict or not self.mind_ready():
            return
        elapsed = self.clock.elapsed()
        if elapsed >= STRONG_CUTOFF or elapsed + STRONG_TIMEOUT > WALL - 4:
            return
        pool = [
            cand
            for cand in self._free_candidates(index)
            if cand.buyable and not cand.blocked and self._qualifies(wish, cand)
        ]
        if not pool:
            return
        pool.sort(key=lambda cand: (-listing_score(wish, cand), cand.price is None, cand.price or 0.0, cand.ident))
        short = pool[:5]
        lines = [
            f"WISH {wish.name} x{wish.quantity}",
            "REQUIREMENTS",
            "\n".join(self.active_constraints(wish)) or "none",
            f"BUDGET {self.budget}",
        ]
        for cand in short:
            lines.append(f"LISTING {cand.ident} price {cand.price} title {cand.title}")
            lines.append(as_text(cand.fields, 800))
        judged = self.mind.ask("judge_listing", "\n".join(lines), hard=True) or {}
        self._judge_verdict[key] = "silent"
        if isinstance(judged, dict) and judged:
            self._apply_judge(wish, short, judged)

    def _apply_judge(self, wish: Wish, pool: list[Candidate], heard: dict[str, Any]) -> None:
        rows = heard.get("rows")
        yes: set[str] = set()
        explicit = False
        if isinstance(rows, list) and rows:
            for row in rows:
                if not isinstance(row, dict) or "holds" not in row:
                    continue
                explicit = True
                ident = str(row.get("id") or "")
                if row.get("holds") is True:
                    yes.add(ident)
                elif row.get("holds") is False:
                    for cand in pool:
                        if cand.ident == ident:
                            cand.blocked = True
        elif len(pool) == 1 and "holds" in heard:
            explicit = True
            if heard.get("holds") is True:
                yes.add(pool[0].ident)
            elif heard.get("holds") is False:
                pool[0].blocked = True
        elif heard.get("holds") is False:
            explicit = True
            for cand in pool:
                cand.blocked = True
        if not explicit:
            return
        self._judge_verdict[id(wish)] = "explicit"
        self._judge_yes[id(wish)] = yes

    def _usable_rows(self, wish: Wish) -> bool:
        """The first search already returned a buyable in-budget row of this product."""
        if not wish.candidates:
            return False
        index = self.wishes.index(wish) if wish in self.wishes else None
        cap = item_spend_cap(wish, self.budget_left(except_index=index))
        return any(
            cand.buyable
            and not cand.blocked
            and within_spend(cand.price, wish.quantity, cap)
            and self._matches_target(wish, cand)
            for cand in wish.candidates
        )

    def _varying_labels(self, wish: Wish) -> list[str]:
        values: dict[str, set[str]] = {}
        for cand in wish.candidates:
            for key, raw in cand.fields:
                if " " not in key:
                    continue
                text = str(raw or "").strip()
                if not text or len(text) > 40:
                    continue
                leaf = " ".join(key.split()[1:]).replace("_", " ").strip()
                if not leaf or _hits(_wordset(leaf), _STRONG_ID | _PRICE_WORDS | _PAGE_WORDS):
                    continue
                values.setdefault(leaf, set()).add(text.casefold())
        return [label for label, seen in values.items() if len(seen) >= 2]

    def _ask_changes_pick(self, index: int) -> bool:
        """Ask only when two in-budget rows differ on a property that is still open."""
        if not 0 <= index < len(self.wishes):
            return False
        wish = self.wishes[index]
        pending = self.pending_for(index, model=False)
        if not pending:
            return False
        varying = set(self._varying_labels(wish))
        if not any(label in varying for label in pending):
            return False
        cap = item_spend_cap(wish, self.budget_left(except_index=index))
        affordable = [
            cand
            for cand in wish.candidates
            if cand.buyable and not cand.blocked and within_spend(cand.price, wish.quantity, cap)
        ]
        if len(affordable) < 2:
            return False
        return not self._top_is_clear(index, affordable)

    def _top_is_clear(self, index: int, pool: list[Candidate]) -> bool:
        """The leading in-budget row is already ahead of the next one."""
        wish = self.wishes[index]
        constraints = self.active_constraints(wish)
        cap = item_spend_cap(wish, self.budget_left(except_index=index))

        def head(cand: Candidate) -> tuple[int, int, int]:
            status = listing_status(cand, constraints, cap, wish.quantity, self.wishes)
            yeses = sum(1 for item in constraints if constraint_status(cand, item, self.wishes) == "yes")
            nos = sum(1 for item in constraints if constraint_status(cand, item, self.wishes) == "no")
            sure = 0 if status == "yes" else 1
            return nos, -yeses, sure

        ranked = sorted(pool, key=head)
        return head(ranked[0]) < head(ranked[1])

    def _row_tokens(self, cand: Candidate) -> set[str]:
        chunks = [cand.title]
        for _key, value in cand.fields:
            chunks.append(str(value))
        return set(re.findall(r"[a-z0-9]+", " ".join(chunks).lower()))

    def _covers_wish(self, wish: Wish, cand: Candidate) -> bool:
        needed = search_words(wish.name)
        if not needed:
            return False
        return all(word in self._row_tokens(cand) for word in needed)

    def _focused(self, wish: Wish) -> bool:
        """True when a buyable row already contains this line's own words."""
        if not search_words(wish.name):
            return True
        return any(cand.buyable and not cand.blocked and self._covers_wish(wish, cand) for cand in wish.candidates)

    def _longer_query(self, wish: Wish) -> str | None:
        if not wish.queries:
            return None
        longest = max(len(item) for item in wish.queries)
        for option in bare_queries(wish.name):
            if option in wish.queries:
                continue
            if len(option) > longest:
                return option
        return None

    def _copy_row(self, wish: Wish, cand: Candidate) -> None:
        twin = self.find_in(wish, cand.ident)
        if twin is None:
            twin = Candidate(cand.ident)
            wish.candidates.append(twin)
        if cand.price is not None:
            twin.price = cand.price
        if cand.title:
            twin.title = cand.title
        if cand.fields:
            twin.fields = list(cand.fields)
        twin.buyable = cand.buyable
        twin.blocked = cand.blocked

    def _share_found_rows(self, source: Wish) -> None:
        """Give a later line rows an earlier search already returned for it."""
        query = source.queries[-1] if source.queries else ""
        for other in self.wishes:
            if other is source or other.pages_done:
                continue
            index = self.wishes.index(other)
            cap = item_spend_cap(other, self.budget_left(except_index=index))
            copied = False
            for cand in source.candidates:
                if not cand.buyable or cand.blocked:
                    continue
                if not within_spend(cand.price, other.quantity, cap):
                    continue
                if not self._covers_wish(other, cand):
                    continue
                self._copy_row(other, cand)
                copied = True
            if not copied:
                continue
            if query and query not in other.queries:
                other.queries.append(query)
            other.pages_done = True
            other.next_token = None

    def _common_query(self, group: list[Wish]) -> str | None:
        parsed = [search_words(wish.name) for wish in group]
        if not parsed or any(not words for words in parsed):
            return None
        common = set(parsed[0])
        for words in parsed[1:]:
            common &= set(words)
        if not common or any(words[-1] not in common for words in parsed):
            return None
        ordered = [word for word in parsed[0] if word in common]
        return " ".join(ordered) if ordered else None

    def _search_shared_groups(self) -> None:
        """One search when several lines share a product word."""
        by_head: dict[str, list[Wish]] = {}
        for wish in self.wishes:
            if wish.queries or wish.pages_done:
                continue
            words = search_words(wish.name)
            if not words:
                continue
            by_head.setdefault(words[-1], []).append(wish)
        for group in by_head.values():
            if len(group) < 2:
                continue
            if self.store.finished or self.past_tail() or self.steps_left() <= 1:
                return
            query = self._common_query(group)
            if not query:
                continue
            self.run_search(group[0], query, None)

    def _row_confirmed(self, wish: Wish) -> bool:
        """A row whose product and every firm requirement are already shown."""
        firm = [item for item in merge_constraints(wish.stated, wish.revealed) if product_constraint(item)]
        for cand in wish.candidates:
            if not cand.buyable or not self._accepts(wish, cand):
                continue
            if any(constraint_status(cand, item, self.wishes) != "yes" for item in firm):
                continue
            return True
        return False

    def _only_match_unbuyable(self, wish: Wish) -> bool:
        """Every row that shows the requirements is unavailable, so a substitute may be bought."""
        firm = [item for item in merge_constraints(wish.stated, wish.revealed) if product_constraint(item)]
        matched = []
        for cand in wish.candidates:
            if not self._qualifies(wish, cand):
                continue
            if any(constraint_status(cand, item, self.wishes) != "yes" for item in firm):
                continue
            matched.append(cand)
        return bool(matched) and all(not cand.buyable for cand in matched)

    def _should_page(self, wish: Wish) -> bool:
        """Keep reading the first query while no row is confirmed."""
        if wish.next_token in (None, "") or not wish.queries:
            return False
        if wish.page_count >= MAX_PAGES or self._row_confirmed(wish):
            return False
        return self.steps_left() > self.close_reserve() + 2

    def next_search(self, wish: Wish) -> tuple[str, Any] | None:
        if self._should_page(wish):
            return wish.queries[0], wish.next_token
        longer = self._longer_query(wish) if self._usable_rows(wish) and not self._focused(wish) else None
        if longer:
            return longer, None
        if wish.queries and self._usable_rows(wish):
            wish.next_token = None
            wish.pages_done = True
            return None
        off = self._off_target(wish)
        if off:
            wish.next_token = None
            if self._research_spent(wish):
                return self._rephrase_or_stop(wish)
            attrs = [item for item in merge_constraints(wish.stated, wish.revealed) if product_constraint(item)]
            for option in item_query_options(wish.name, attrs):
                if option in wish.queries:
                    continue
                if len(wish.queries) >= 1 + RESEARCH_CAP:
                    break
                return option, None
            return self._rephrase_or_stop(wish)
        query = next_query(
            wish.name,
            wish.queries,
            last_empty=wish.last_empty,
            last_total=wish.last_total,
            value=self.concrete_value(wish),
            mismatched=False,
        )
        if query is None or query_blocked(query) or not _keeps_product(wish.name, query):
            return self._rephrase_or_stop(wish)
        return query, None

    def _rephrase_or_stop(self, wish: Wish) -> tuple[str, Any] | None:
        if self._phrasing_count(wish) < 2:
            alt = self._another_phrasing(wish)
            if alt:
                wish.pages_done = False
                return alt, None
        wish.pages_done = True
        wish.next_token = None
        return None

    def concrete_value(self, wish: Wish) -> str | None:
        for constraint in merge_constraints(wish.stated, wish.revealed):
            _prop, value = split_constraint(constraint)
            if needs_reference(value, self.wishes) or peel_negation(value)[0] or bound_kind(value, _prop):
                continue
            words = search_words(value)
            if 1 <= len(words) <= 2:
                return words[0]
        return None

    def run_search(
        self,
        wish: Wish,
        query: str,
        token: Any,
        *,
        block: dict[str, Any] | None = None,
    ) -> bool:
        self.touch_line(wish)
        if self.past_tail() or self.line_over(wish):
            wish.pages_done = True
            return False
        if block is None:
            block = self.usable("search")
        if block is None:
            wish.pages_done = True
            return False
        if not str(query or "").strip() or query_blocked(query):
            return False
        mapping: dict[str, Any] = {"{query}": query}
        if token is not None:
            mapping["{page}"] = token
        args = drop_placeholders(apply_placeholders(self.block_args(block), mapping))
        page_arg = block.get("page_arg")
        if token is not None and isinstance(page_arg, str) and page_arg:
            fitted = _page_token(self.schemas.get(str(block.get("tool") or ""), {}), page_arg, token)
            if fitted is not None:
                args[page_arg] = fitted
        mark = block["tool"] + ":" + json.dumps(args, sort_keys=True, default=str)
        if mark in self.sent_reads:
            wish.next_token = None
            if next_query(wish.name, wish.queries, last_empty=False, last_total=wish.last_total, value=self.concrete_value(wish)) is None:
                wish.pages_done = True
            return False
        self.sent_reads.add(mark)
        observation = self.call_tool(block["tool"], args)
        if self.sample_obs is None:
            self.sample_obs = observation
        if token is None and query not in wish.queries:
            wish.queries.append(query)
        if self.tool_failed(observation):
            previous = block["tool"]
            self.note_tool_error(previous, observation)
            search = self.roles.get("search")
            renamed = isinstance(search, dict) and search.get("tool") not in (None, previous)
            if renamed and self.steps_left() > 1:
                return self.run_search(wish, query, token)
            return True
        wish.page_count += 1
        self.bind_page(block)
        rows = as_records(observation, self.id_key())
        if rows and not self.id_key():
            learned = learn_id_key(rows, self.id_hints())
            search = self.roles.get("search")
            if learned and isinstance(search, dict):
                search["id_key"] = learned
                rows = as_records(observation, learned)
        spare = block.get("spare")
        on_primary = isinstance(spare, dict) and bool(spare.get("tool"))
        if on_primary and rows:
            self._search_primary_rows = True
        if on_primary and token is None and not rows and not self._search_primary_rows:
            self._search_empty_queries.add(query)
            if len(self._search_empty_queries) >= 2:
                self.roles["search"] = {key: value for key, value in spare.items() if key != "spare"}
                return self.run_search(wish, query, None)
        self._note_result_fields(observation)
        total = self.read_total(observation, len(rows))
        new_token = self.read_token(observation)
        page_sized = total == len(rows) and new_token not in (None, "", token)
        if token is None:
            wish.last_empty = len(rows) == 0
            wish.last_total = None if page_sized else total
            self.mark_bare(wish, query, len(rows))
            if len(rows) == 0:
                self.note_empty_result(wish, query)
        if rows:
            self.rows_seen = True
        self._bind_item_to_ids([self.record_id(record) for record in rows])
        for record in rows:
            self.remember(wish, record, opened=False)
        if rows:
            self._share_found_rows(wish)
        if new_token in (None, "", token):
            wish.next_token = None
        else:
            wish.next_token = new_token
        if wish.page_count >= MAX_PAGES:
            wish.next_token = None
            wish.pages_done = True
        self.note("search", query=query, rows=len(rows), total=None if page_sized else total, item=wish.name)
        return True

    def mark_bare(self, wish: Wish, query: str, row_count: int) -> None:
        options = bare_queries(wish.name)
        if query not in options:
            return
        if row_count > 0:
            wish.bare_hits += 1
        if bare_exhausted(wish.name, wish.queries if query in wish.queries else wish.queries + [query], wish.bare_hits):
            wish.pages_done = True

    def read_total(self, observation: Any, fallback: int) -> int:
        search = self.roles.get("search") if isinstance(self.roles.get("search"), dict) else {}
        key = search.get("total_key") if isinstance(search, dict) else None
        if isinstance(key, str) and key:
            found = dig(observation, key) if isinstance(observation, dict) else None
            if isinstance(found, int) and not isinstance(found, bool):
                return found
        return fallback

    def _note_result_fields(self, observation: Any) -> None:
        """Read a page token and a count from the head of a search result."""
        search = self.roles.get("search")
        if not isinstance(search, dict) or not isinstance(observation, dict):
            return
        if isinstance(observation.get("issue"), str) and observation.get("issue").strip():
            return
        if not any(isinstance(value, list) for value in observation.values()):
            return
        if not search.get("next_key"):
            strings = [key for key, value in observation.items() if isinstance(value, str) and value.strip()]
            if len(strings) == 1:
                search["next_key"] = strings[0]
        if not search.get("total_key"):
            numbers = [
                key
                for key, value in observation.items()
                if isinstance(value, int) and not isinstance(value, bool)
            ]
            list_len = 0
            for value in observation.values():
                if isinstance(value, list):
                    list_len = len(value)
                    break
            if len(numbers) == 1:
                key = numbers[0]
                count = observation.get(key)
                token_present = any(isinstance(value, str) and value.strip() for value in observation.values())
                if isinstance(count, int) and count == list_len and token_present:
                    pass
                else:
                    search["total_key"] = key

    def read_token(self, observation: Any) -> Any:
        search = self.roles.get("search") if isinstance(self.roles.get("search"), dict) else {}
        key = search.get("next_key") if isinstance(search, dict) else None
        if not isinstance(key, str) or not key or not isinstance(observation, dict):
            return None
        return dig(observation, key)

    def remember(self, wish: Wish, record: dict[str, Any], *, opened: bool) -> Candidate | None:
        ident = self.record_id(record)
        if not ident:
            return None
        cand = self.find_in(wish, ident)
        if cand is None:
            cand = Candidate(ident)
            wish.candidates.append(cand)
        fields = flatten_fields(record)
        if fields:
            merged = {key: value for key, value in cand.fields}
            for key, value in fields:
                merged[key] = value
            cand.fields = list(merged.items())
        title = self.record_title(record, ident)
        if title:
            cand.title = title
        price = self.record_price(record, cand.fields)
        if price is not None:
            cand.price = price
        if looks_unbuyable(as_text(record, 1500)) or record_says_unbuyable(record):
            cand.buyable = False
        if opened:
            cand.opened = True
            if has_note(cand):
                self.pursue_note(wish, cand)
        return cand

    def bind_page(self, block: dict[str, Any]) -> None:
        """Read the page token field from the search tool's own description."""
        search = self.roles.get("search")
        if not isinstance(search, dict) or search.get("next_key"):
            return
        tool = self.tool_by_name(str(block.get("tool") or ""))
        description = str(tool.get("description") or "") if isinstance(tool, dict) else ""
        bound = page_binding(description)
        if bound is None:
            return
        result_field, param = bound
        search["next_key"] = result_field
        if not search.get("page_arg"):
            search["page_arg"] = param

    def tool_by_name(self, name: str) -> dict[str, Any] | None:
        for spec in self.tool_specs:
            if spec.get("name") == name:
                return spec
        return None

    def record_id(self, record: dict[str, Any]) -> str:
        key = self.id_key()
        if key and key in record and isinstance(record.get(key), (str, int)) and not isinstance(record.get(key), bool):
            return str(record[key])
        learned = learn_id_key([record], self.id_hints())
        if learned and isinstance(record.get(learned), (str, int)) and not isinstance(record.get(learned), bool):
            return str(record[learned])
        return ""

    def record_title(self, record: dict[str, Any], ident: str) -> str:
        for key, value in record.items():
            if isinstance(value, str) and norm_text(key) in ("title", "name") and value.strip() and value.strip() != ident:
                return value.strip()[:160]
        best = ""
        for value in record.values():
            if isinstance(value, str) and ident not in value and len(value) > len(best) and len(value) <= 120:
                best = value
        return best[:160]

    def record_price(self, record: dict[str, Any], fields: list[tuple[str, str]]) -> float | None:
        key = self.price_key()
        if key and key in record:
            if isinstance(record[key], (int, float)) and not isinstance(record[key], bool):
                return float(record[key])
            if isinstance(record[key], str):
                return first_number(record[key])
        if key:
            for field, value in fields:
                if norm_text(field) == norm_text(key):
                    return first_number(value)
        numbers = []
        id_key = self.id_key()
        for field, value in record.items():
            if field == id_key or isinstance(value, bool):
                continue
            if isinstance(value, (int, float)):
                numbers.append(float(value))
            elif isinstance(value, str) and re.fullmatch(r"\d+(?:\.\d+)?", value.strip()):
                numbers.append(float(value))
        if len(numbers) == 1:
            return numbers[0]
        return None

    def find_in(self, wish: Wish, ident: str) -> Candidate | None:
        for cand in wish.candidates:
            if cand.ident == ident:
                return cand
        return None

    def find_any(self, ident: str) -> Candidate | None:
        for wish in self.wishes:
            found = self.find_in(wish, ident)
            if found is not None:
                return found
        return None

    def open_some(self, wish: Wish, limit: int) -> int:
        if self.past_tail() or self.line_over(wish):
            return 0
        pending = [cand for cand in self.ranked_unopened(wish) if not cand.opened]
        if not pending or limit <= 0:
            return 0
        limit = min(limit, self.page_opens_left())
        if limit <= 0:
            return 0
        compare = self.usable("compare")
        if compare and len(pending) >= 2 and self.steps_left() > self.close_reserve() and self.page_opens_left() >= 2:
            field = next(iter(self.block_args(compare)), "")
            width = schema_maximum(self.schemas.get(str(compare.get("tool") or ""), {}), str(field))
            cap = width if isinstance(width, int) and width >= 1 else 4
            batch = pending[: min(cap, limit, self.page_opens_left())]
            args = drop_placeholders(apply_placeholders(self.block_args(compare), {"{ids}": [cand.ident for cand in batch]}))
            observation = self.call_tool(compare["tool"], args)
            if (self.tool_failed(observation) or call_rejected(observation)) and len(batch) > 1:
                batch = batch[: max(1, len(batch) // 2)]
                args = drop_placeholders(
                    apply_placeholders(self.block_args(compare), {"{ids}": [cand.ident for cand in batch]})
                )
                observation = self.call_tool(compare["tool"], args)
            records = as_records(observation, self.id_key()) if not self.tool_failed(observation) and not call_rejected(observation) else []
            if records:
                opened = 0
                for record in records:
                    cand = self.remember(wish, record, opened=True)
                    if cand is not None:
                        opened += 1
                if opened:
                    return opened
        opened = 0
        for cand in pending[:limit]:
            if self.past_tail() or self.line_over(wish) or self.steps_left() <= 1 or self.clock.elapsed() >= PANIC_AT:
                break
            if self.open_one(wish, cand):
                opened += 1
        return opened

    def open_one(self, wish: Wish, cand: Candidate) -> bool:
        if cand.opened:
            return False
        if self.page_opens() >= PAGE_OPEN_CAP:
            return False
        if any(item.opened for item in wish.candidates) and self._pages_for_other_lines(wish) > 0:
            return False
        block = self.usable("details")
        if block is None:
            cand.opened = True
            return False
        args = drop_placeholders(apply_placeholders(self.block_args(block), {"{id}": cand.ident}))
        observation = self.call_tool(block["tool"], args)
        if self.tool_failed(observation) or call_rejected(observation):
            self.note_tool_error(block["tool"], observation)
            alt = self.better_id(cand)
            if alt and alt != cand.ident and self.steps_left() > 1:
                cand.ident = alt
                return self.open_one(wish, cand)
            cand.opened = True
            return False
        records = as_records(observation, self.id_key())
        if not records and isinstance(observation, dict):
            records = [observation]
        for record in records:
            if self.record_id(record) in ("", cand.ident):
                self.remember(wish, record, opened=True)
        if not cand.opened:
            cand.opened = True
        return True

    def ranked_unopened(self, wish: Wish) -> list[Candidate]:
        pool = [cand for cand in wish.candidates if not cand.opened and cand.buyable]
        if self.pick == "cheapest":
            pool.sort(key=lambda cand: (not has_note(cand), cand.price is None, cand.price or 0.0))
        else:
            pool.sort(key=lambda cand: (not has_note(cand),))
        return pool

    def gather_pass(self) -> bool:
        """Open more of the queue, and page or shorten the query when that still helps.

        Listings are ordered by price when the shopper wants the cheapest, otherwise
        by the order the store returned them. There is no side index of "leading" searches.
        """
        if self.room_to_inspect() <= 0 or self.clock.elapsed() >= ORDER_AT or self.past_tail():
            return False
        moved = False
        for index, wish in enumerate(self.wishes):
            if self.room_to_inspect() <= 0 or self.clock.elapsed() >= ORDER_AT or self.store.finished or self.past_tail():
                break
            if self.line_over(wish):
                wish.pages_done = True
                self.park_line(index)
                continue
            self.touch_line(wish)
            plan = self.next_search(wish)
            searched = False
            if plan is not None:
                query, token = plan
                if token is not None:
                    searched = self.turn_page(wish)
                else:
                    searched = self.run_search(wish, query, token)
            opened = self.open_some(wish, self.open_limit(early=False))
            if searched or opened:
                moved = True
            if self.questions_sent < self.ask_limit() and self.should_ask_now():
                self.ask_round()
            self.park_line(index)
        return moved

    def more_questions(self) -> bool:
        return self._ask_index(allow_model=True) is not None

    def pending_labels(self) -> list[str]:
        index = self._ask_index(allow_model=True)
        if index is None:
            return []
        return self.pending_for(index, model=True)

    def _has_local_labels(self) -> bool:
        return any(self.distinguishing_labels(wish) for wish in self.wishes)

    def pending_for(self, index: int, *, model: bool) -> list[str]:
        if not 0 <= index < len(self.wishes):
            return []
        wish = self.wishes[index]
        labels = self.distinguishing_labels(wish)
        if not labels and model and self._model_labels and self._model_wish == index:
            labels = list(self._model_labels)
        pending = []
        for label in labels:
            if (index, norm_text(label)) in self._asked_pairs:
                continue
            if self.property_known(label, wish):
                continue
            pending.append(label)
        return cap_question_properties(pending, narrowed=self.narrowed)

    def question_payload(self) -> str:
        lines = [f"REQUEST\n{self.request[:2000]}"]
        for index, wish in enumerate(self.wishes):
            known = "; ".join(merge_constraints(wish.stated, wish.revealed)) or "none"
            lines.append(f"wish {index} {wish.name}; already known: {known}")
        keys = ", ".join(self.attribute_keys()) or "none yet"
        lines.append("attribute keys seen: " + keys)
        return "\n".join(lines)

    def property_known(self, label: str, wish: Wish | None = None) -> bool:
        key = norm_text(label)
        if not key:
            return True
        wishes = [wish] if wish is not None else self.wishes
        for item in wishes:
            for constraint in item.stated + item.revealed:
                prop, _value = split_constraint(constraint)
                if norm_text(prop) == key:
                    return True
        return False

    def _ensure_model_labels(self, index: int) -> None:
        if self._model_labels is not None or not self.wishes:
            return
        if not self.mind_ready() or self.clock.elapsed() >= 15 or self.steps_left() <= self.close_reserve():
            self._model_labels = []
            self._model_wish = index
            return
        heard = self.mind.ask("pick_questions", self.question_payload(), hard=False) or {}
        raw = heard.get("properties") if isinstance(heard, dict) else None
        picked = [str(item).strip() for item in raw if str(item).strip()] if isinstance(raw, list) else []
        self._model_labels = picked
        self._model_wish = index

    def _ask_index(self, *, allow_model: bool) -> int | None:
        if not self.wishes:
            return None
        local = self._local_index()
        if local is not None:
            return local
        if self._has_local_labels() or not allow_model:
            return None
        index = self._ask_cursor % len(self.wishes)
        self._ensure_model_labels(index)
        if self.pending_for(index, model=True):
            return index
        return None

    def ask_round(self) -> bool:
        if self.messages_left() <= 0 or not self.usable("ask"):
            return False
        if self.clock.elapsed() >= ORDER_AT:
            return False
        index = self._ask_index(allow_model=True)
        if index is None:
            return False
        labels = self.pending_for(index, model=True)
        if not labels:
            return False
        text = question_sentence(self.wishes[index].name, labels)
        self._last_asked = list(labels)
        self._last_wish = index
        if not self.send_message(text):
            self._last_asked = []
            return False
        for label in labels:
            self._asked_pairs.add((index, norm_text(label)))
            self._asked_norms.add(norm_text(label))
        self._ask_cursor = (index + 1) % len(self.wishes)
        self.questions_sent += 1
        self.note("asked", step=self.step, properties=labels, narrowed=self.narrowed, wish=index)
        return True

    def send_message(self, text: str) -> bool:
        block = self.usable("ask")
        if block is None:
            return False
        args = drop_placeholders(apply_placeholders(self.block_args(block), {"{text}": text}))
        observation = self.call_tool(block["tool"], args)
        self.messages_sent += 1
        if self.tool_failed(observation):
            return False
        words = shopper_words(observation) or as_text(observation, 4000)
        self.hear(words, observation)
        return True

    def hear(self, reply: str, observation: Any) -> None:
        del observation
        kind = classify_reply(reply)
        target = self._asked_wish()
        if target is not None:
            self.follow_mentions(catalog_mentions(reply, self.wishes), target)
        garbled = reply_is_garbled(reply) or kind == "unknown"
        if kind == "refusal" and not reply_narrows(reply):
            self._refused = True
        if reply_narrows(reply):
            self.narrowed = True
        if garbled:
            self.note("unknown_reply")
            self._labels = None
            return
        heard: dict[str, Any] = {}
        if kind not in ("refusal", "unknown", "empty"):
            self._fold_choice(reply)
        if kind in ("answer", "budget") and self.mind_ready() and self.clock.elapsed() < ORDER_AT:
            got = self.mind.ask("hear_reply", self.hear_payload(reply), hard=False)
            if isinstance(got, dict) and got:
                heard = got
        if heard.get("garbled"):
            self.note("unknown_reply")
            self._labels = None
            return
        if heard.get("refused_bundle") or reply_narrows(reply):
            self.narrowed = True
        if heard.get("refused_bundle") or (kind == "refusal" and not reply_narrows(reply)):
            self._refused = True
        if kind == "answer" and not heard.get("needs"):
            partial = apply_partial_answer(reply, self._last_asked)
            if partial and target is not None:
                add_late_need(target, partial)
        if target is not None and kind in ("answer", "budget"):
            for fact in reply_facts(reply):
                add_late_need(target, fact)
        self.apply_heard(heard, reply)
        self._labels = None

    def hear_payload(self, reply: str) -> str:
        lines = [f"REPLY\n{reply[:3000]}", f"QUESTION COUNT {self.questions_sent}"]
        for index, wish in enumerate(self.wishes):
            lines.append(f"wish {index}: {wish.name}")
        return "\n".join(lines)

    def apply_heard(self, heard: dict[str, Any], reply: str) -> None:
        for need in heard.get("needs") or []:
            if not isinstance(need, dict):
                continue
            index = need.get("wish")
            if not isinstance(index, int) or isinstance(index, bool) or not (0 <= index < len(self.wishes)):
                index = self._last_wish if 0 <= self._last_wish < len(self.wishes) else 0
            if not self.wishes:
                continue
            constraint = str(need.get("constraint") or "").strip()
            if ":" not in constraint:
                continue
            wish = self.wishes[index]
            if constraint not in wish.revealed:
                wish.revealed.append(constraint)
        for dropped in heard.get("dropped") or []:
            if not isinstance(dropped, dict):
                continue
            index = dropped.get("wish")
            if not isinstance(index, int) or isinstance(index, bool) or not (0 <= index < len(self.wishes)):
                continue
            self.drop_property(index, str(dropped.get("property") or ""))
        reading = parse_budget_mention(reply)
        if reading is not None:
            self._set_budget(reading.amount, reading.unit, "reply")
        else:
            amount = as_amount(heard.get("budget"))
            unit = heard.get("budget_unit") if isinstance(heard.get("budget_unit"), str) else None
            if amount is not None:
                self._set_budget(amount, unit, "model")
        self.note("heard", revealed=sum(len(wish.revealed) for wish in self.wishes), narrowed=self.narrowed)

    def drop_property(self, index: int, prop: str) -> None:
        key = norm_text(prop)
        if not key:
            return
        wish = self.wishes[index]

        def keep(constraint: str) -> bool:
            name, _value = split_constraint(constraint)
            return norm_text(name) != key

        wish.stated = [constraint for constraint in wish.stated if keep(constraint)]
        wish.revealed = [constraint for constraint in wish.revealed if keep(constraint)]

    def active_constraints(self, wish: Wish) -> list[str]:
        merged = [item for item in merge_constraints(wish.stated, wish.revealed) if product_constraint(item)]
        resolved = self.resolve_references(wish, merged)
        return [item for item in resolved if product_constraint(item)]

    def _asked_wish(self) -> Wish | None:
        if not self.wishes:
            return None
        if 0 <= self._last_wish < len(self.wishes):
            return self.wishes[self._last_wish]
        return self.wishes[0]

    def wish_owning(self, cand: Candidate) -> Wish | None:
        for wish in self.wishes:
            if any(item.ident == cand.ident for item in wish.candidates):
                return wish
        return None

    def find_mentioned(self, text: str) -> Candidate | None:
        key = norm_text(text)
        raw = str(text or "").strip()
        for wish in self.wishes:
            for cand in wish.candidates:
                if cand.ident == raw or (key and norm_text(cand.title) == key):
                    return cand
                for _field, value in cand.fields:
                    if norm_text(value) == key or str(value).strip() == raw:
                        return cand
        return self.find_any(raw)

    def follow_mentions(self, mentions: list[str], wish: Wish) -> None:
        """Search for a catalog id, title, or seller the shopper pointed at, then open it."""
        if self._other_lines_unsearched(wish):
            for mention in mentions:
                key = norm_text(mention) or str(mention).casefold()
                if not key or any(norm_text(saved) == key for _owner, saved in self._deferred_mentions):
                    continue
                self._deferred_mentions.append((wish, mention))
            return
        acted = 0
        for mention in mentions:
            if acted >= 2 or self.past_tail():
                break
            key = norm_text(mention) or mention.casefold()
            if not key or key in self._followed:
                continue
            self._followed.add(key)
            cand = self.find_mentioned(mention)
            if cand is not None and not cand.opened and self.page_opens_left() > 0:
                owner = self.wish_owning(cand) or wish
                self.open_one(owner, cand)
            if cand is not None and str(mention).strip() == cand.ident:
                acted += 1
                continue
            query = mention_query(mention)
            noun = head_noun(wish.name)
            if query and noun and not looks_like_id(query) and not (_noun_forms(noun) & set(query.split())):
                query = f"{query} {noun}"
            if query and query_blocked(query):
                query = ""
            if query and not self.past_tail() and self.usable("search") is not None:
                self.run_search(wish, query, None)
                if self.page_opens_left() > 0:
                    self.open_some(wish, 1)
            acted += 1

    def pursue_note(self, wish: Wish, cand: Candidate) -> None:
        """A long listing note may point at a better page. Open a few more before choosing."""
        if not has_note(cand):
            return
        if self._defer_notes(wish):
            if not any(owner is wish and item.ident == cand.ident for owner, item in self._deferred_notes):
                self._deferred_notes.append((wish, cand))
            return
        if self._in_note:
            self._note_queue.append((wish, cand))
            return
        self._in_note = True
        try:
            self._drain_note(wish, cand)
            while self._note_queue and self.page_opens_left() > 0:
                next_wish, next_cand = self._note_queue.pop(0)
                self._drain_note(next_wish, next_cand)
        finally:
            self._in_note = False

    def _drain_note(self, wish: Wish, cand: Candidate) -> None:
        mentions: list[str] = []
        for _key, value in cand.fields:
            if not is_note(value):
                continue
            for item in note_mentions(value, self.wishes):
                if item == cand.ident or item in mentions:
                    continue
                mentions.append(item)
        if mentions:
            self.follow_mentions(mentions[:2], wish)
        if id(wish) in self._note_extra:
            return
        self._note_extra.add(id(wish))
        extra = min(2, self.page_opens_left())
        if extra > 0:
            self.open_some(wish, extra)

    def resolve_references(self, wish: Wish, constraints: list[str]) -> list[str]:
        mentions = catalog_mentions("\n".join(constraints), self.wishes)
        if mentions:
            self.follow_mentions(mentions, wish)
        key = tuple(constraints)
        cached = self._resolved_cache.get(key)
        if cached is not None:
            return cached
        if not mentions or self.clock.elapsed() >= STRONG_CUTOFF or not self.mind_ready():
            return constraints
        records = []
        for cand in wish.candidates:
            if not cand.opened and not cand.fields:
                continue
            records.append({"id": cand.ident, "title": cand.title, "fields": cand.fields[:12], "price": cand.price})
        payload = "CONSTRAINTS\n" + "\n".join(constraints) + "\nRECORDS\n" + as_text(records, 3500)
        judged = self.mind.ask("resolve_reference", payload, hard=True) or {}
        if not isinstance(judged, dict):
            self._resolved_cache[key] = list(constraints)
            return constraints
        value = str(judged.get("value") or "").strip()
        prop = str(judged.get("property") or "").strip()
        if not value or not prop:
            self._resolved_cache[key] = list(constraints)
            return constraints
        relation = str(judged.get("relation") or "same")
        replacement = f"{prop}: not {value}" if relation == "other" else f"{prop}: {value}"
        rewritten = []
        replaced = False
        for constraint in constraints:
            _name, raw_value = split_constraint(constraint)
            if not replaced and needs_reference(raw_value, self.wishes):
                rewritten.append(replacement)
                replaced = True
            else:
                rewritten.append(constraint)
        ident = str(judged.get("listing_id") or "").strip()
        if ident:
            cand = self.find_in(wish, ident)
            if cand is not None and not cand.opened and self.page_opens_left() > 0:
                self.open_one(wish, cand)
        self._resolved_cache[key] = rewritten
        return rewritten

    def budget_left(self, except_index: int | None = None) -> float | None:
        if self.budget is None:
            return None
        spent = 0.0
        for line in self.lines:
            if except_index is not None and line.wish_index == except_index:
                continue
            if line.price is None:
                continue
            spent += line.price * line.quantity
        return self.budget - spent

    def status_of(self, wish: Wish, cand: Candidate) -> str:
        return listing_status(cand, self.active_constraints(wish), self.budget_left(), wish.quantity, self.wishes)

    def have_affordable(self) -> bool:
        for wish in self.wishes:
            for cand in wish.candidates:
                if not cand.buyable:
                    continue
                if not within_spend(cand.price, wish.quantity, self.budget_left()):
                    continue
                if self.status_of(wish, cand) != "no":
                    return True
        for line in self.lines:
            if self.line_fits(line):
                return True
        return False

    def note_tool_error(self, tool: str, observation: Any) -> None:
        self.note("tool_error", tool=tool, detail=as_text(observation, 240))
        specs = offered_tool_specs(observation)
        if specs and not self._tools_swapped:
            self._tools_swapped = True
            self.adopt_tools(specs)

    def adopt_tools(self, specs: list[dict[str, Any]]) -> None:
        """Install a tool list the store just handed over, and read its roles again."""
        self.schemas = {}
        self.tool_lines = []
        self.tool_specs = []
        for spec in specs:
            if not isinstance(spec, dict) or not isinstance(spec.get("name"), str):
                continue
            record = _tool_record(spec)
            params = record["parameters"]
            self.schemas[spec["name"]] = params
            description = record["description"]
            self.tool_lines.append(f"{spec['name']}: {description}\nparameters: {as_text(params, 1200)}")
            self.tool_specs.append(record)
        if not self.tool_specs:
            return
        self.roles = infer_tool_roles(self.tool_specs)
        self._line_reads = _take_line_reads(self.roles)
        self.note("tools_swapped", tools=sorted(self.schemas))

    def note_empty_result(self, wish: Wish, query: str) -> None:
        self.note("empty_result", query=query, item=wish.name)

    def turn_page(self, wish: Wish) -> bool:
        """Ask the store for the next page when the search tool offered one."""
        if wish.next_token is None or not wish.queries:
            return False
        return self.run_search(wish, wish.queries[0], wish.next_token)

    def rescue_search(self) -> None:
        """One more short search when the exit has nothing in hand."""
        if role_is_missing(self.roles, "search") or self.steps_left() <= 1:
            return
        for wish in self.wishes:
            if self.store.finished or self.steps_left() <= 1:
                break
            if wish.candidates and any(cand.buyable for cand in wish.candidates):
                continue
            query = next_query(wish.name, wish.queries, last_empty=True, last_total=wish.last_total, value=None)
            if query is None:
                query = product_noun(wish.name)
            if not query or query in wish.queries or query_blocked(query):
                continue
            self.run_search(wish, query, None)
            self.open_some(wish, 1)

    def _judge_blocked_all(self) -> bool:
        """The strong model looked at the shortlist and kept nothing."""
        if not self.wishes:
            return False
        for wish in self.wishes:
            if self._judge_verdict.get(id(wish)) != "explicit":
                return False
            if any(self._accepts(wish, cand) for cand in wish.candidates):
                return False
        return True

    def shopping_proof(self) -> str:
        """Why a decline is allowed, or none when the catalog check is unfinished."""
        if (
            self._judge_blocked_all()
            or self._must_decline_partial()
            or self._off_target_exhausted()
            or self._unconfirmed_after_paging()
        ):
            return "no_match"
        base = self.catalog_proof()
        if self.rows_seen and base == "empty_catalog":
            base = "none"
        if base == "empty_catalog" or not self.wishes or not self.surveyed:
            return base
        out_of_stock = 0
        over_budget = 0
        unmatched = 0
        for wish in self.wishes:
            if not wish.pages_done:
                return base
            opened = [cand for cand in wish.candidates if cand.opened]
            if not opened:
                return base
            if all(not cand.buyable for cand in opened):
                out_of_stock += 1
                continue
            cap = item_spend_cap(wish, self.budget_left())
            affordable = [
                cand
                for cand in opened
                if cand.buyable and within_spend(cand.price, wish.quantity, cap)
            ]
            if not affordable:
                over_budget += 1
                continue
            constraints = self.active_constraints(wish)
            field_miss = bool(constraints) and all(
                any(constraint_status(cand, item, self.wishes) == "no" for item in constraints) for cand in affordable
            )
            if len(wish.queries) >= 2 and field_miss:
                unmatched += 1
        count = len(self.wishes)
        if out_of_stock == count:
            return "out_of_stock"
        if over_budget == count and self.budget_from_shopper:
            return "over_budget"
        if unmatched == count and not self.rows_seen:
            return "no_match"
        return base

    def catalog_proof(self) -> str:
        if not self.wishes or not self.surveyed:
            return "none"
        empty = 0
        conflicts = 0
        for wish in self.wishes:
            if not wish.pages_done:
                return "none"
            options = bare_queries(wish.name)
            tried_bare = options and all(option in wish.queries for option in options)
            if tried_bare and wish.bare_hits <= 0 and not wish.candidates:
                if not self._search_enough(wish):
                    return "none"
                empty += 1
                continue
            if not wish.candidates:
                return "none"
            if any(not cand.opened for cand in wish.candidates):
                return "none"
            if any(self.status_of(wish, cand) != "no" for cand in wish.candidates):
                continue
            conflicts += 1
        if empty == len(self.wishes) or (empty > 0 and conflicts + empty == len(self.wishes)):
            if self.rows_seen:
                return "none"
            return "empty_catalog"
        if conflicts == len(self.wishes):
            return "all_conflict"
        return "none"

    def line_for(self, index: int) -> BasketLine | None:
        for line in self.lines:
            if line.wish_index == index:
                return line
        return None

    def line_fits(self, line: BasketLine) -> bool:
        if not (0 <= line.wish_index < len(self.wishes)):
            return False
        wish = self.wishes[line.wish_index]
        if line.quantity < wish.quantity:
            return False
        return within_spend(line.price, line.quantity, self.budget_left(except_index=line.wish_index))

    def cart_fits(self) -> bool:
        if self.budget is None:
            return True
        spent = 0.0
        for line in self.lines:
            if line.price is None:
                continue
            spent += line.price * line.quantity
        return spent <= self.budget + 1e-6

    def pick_for(self, index: int, *, allow_unsure: bool) -> Candidate | None:
        wish = self.wishes[index]
        if len(self.wishes) > 3:
            if not any(cand.opened for cand in wish.candidates):
                self.open_some(wish, 1)
        elif self.pick == "cheapest":
            self.open_some(wish, 3)
        else:
            self.open_some(wish, 2)
        self._judge_shortlist(index)
        constraints = self.active_constraints(wish)
        cap = item_spend_cap(wish, self.budget_left(except_index=index))
        visible = self._target_pool(index, self._free_candidates(index))
        chosen = choose_listing(
            visible,
            constraints,
            pick=self.pick,
            measure=self.measure,
            budget_left=cap,
            quantity=wish.quantity,
        )
        if chosen is None:
            constraints = self.active_constraints(wish)

            def fits_need(cand: Candidate) -> bool:
                return all(constraint_status(cand, item, self.wishes) != "no" for item in constraints)

            gone = [cand for cand in visible if not cand.buyable and fits_need(cand)]
            if gone:
                wider = [
                    cand
                    for cand in wish.candidates
                    if cand.buyable and not cand.blocked and core_hit(wish, cand)
                ]
                alt = substitute_for(wish, wider, cap)
                if alt is not None and fits_need(alt):
                    chosen = alt
        if chosen is not None:
            unmet = [cand for cand in visible if not cand.buyable]
            if unmet and self.status_of(wish, chosen) != "yes":
                self.note("substitute", ident=chosen.ident, wish=index)
            return chosen
        if not allow_unsure:
            return chosen
        pool = []
        for cand in visible:
            if not cand.buyable or not cand.opened:
                continue
            if self.status_of(wish, cand) == "no":
                continue
            if not within_spend(cand.price, wish.quantity, self.budget_left(except_index=index)):
                continue
            pool.append(cand)
        if not pool:
            return None
        pool.sort(key=lambda cand: (cand.price is None, cand.price or 0.0))
        return pool[0]

    def confirm_hard(self, wish: Wish, cand: Candidate) -> bool:
        """Ask the strong model only when the local read is still unsure."""
        status = self.status_of(wish, cand)
        if status == "no":
            return False
        if self._judge_verdict.get(id(wish)) == "explicit":
            return cand.ident in self._judge_yes.get(id(wish), ())
        firm = bool(self.active_constraints(wish))
        if firm and self._only_match_unbuyable(wish) and cand.buyable:
            return True
        if self._judge_verdict.get(id(wish)) == "silent":
            return status == "yes" or not firm
        if status == "yes":
            return True
        if firm:
            return False
        if self.clock.elapsed() >= min(STRONG_CUTOFF, 25):
            return True
        payload = "\n".join(
            [
                f"WISH {wish.name} x{wish.quantity}",
                "CONSTRAINTS",
                "\n".join(self.active_constraints(wish)) or "none",
                f"BUDGET {self.budget}",
                f"LISTING {cand.ident} price {cand.price} title {cand.title}",
                as_text(cand.fields, 2000),
            ]
        )
        judged = self.mind.ask("judge_listing", payload, hard=True) or {}
        if isinstance(judged, dict) and judged.get("holds") is False:
            cand.blocked = True
            self.note("judge_reject", ident=cand.ident, because=str(judged.get("because") or "")[:160])
            return False
        return True

    def _free_candidates(self, index: int) -> list[Candidate]:
        """Rows not already taken by another product line."""
        held = {line.ident for line in self.lines if line.wish_index != index}
        return [cand for cand in self.wishes[index].candidates if cand.ident not in held]

    def _plausible_candidate(self, index: int) -> Candidate | None:
        """Top in-budget row for a line that was searched but not confirmed."""
        self._judge_shortlist(index)
        if not 0 <= index < len(self.wishes):
            return None
        wish = self.wishes[index]
        cap = item_spend_cap(wish, self.budget_left(except_index=index))
        pool = [
            cand
            for cand in self._target_pool(index, self._free_candidates(index))
            if cand.buyable and not cand.blocked and within_spend(cand.price, wish.quantity, cap)
        ]
        if not pool:
            return None
        return best_effort_listing(
            pool,
            self.active_constraints(wish),
            budget_left=cap,
            quantity=wish.quantity,
        )

    def _add_plausible(self, index: int) -> None:
        current = self.line_for(index)
        if current is not None and self.line_fits(current):
            return
        chosen = self._plausible_candidate(index)
        if chosen is None or self.past_tail():
            return
        self.put_in_cart(index, chosen)

    def phase_fill(self) -> None:
        allow_unsure = self.clock.elapsed() >= ORDER_AT or not self.mind_ready()
        for index, wish in enumerate(self.wishes):
            if self.store.finished or self.past_tail():
                return
            if self.line_over(wish) and not any(cand.buyable for cand in wish.candidates):
                wish.pages_done = True
                continue
            self.touch_line(wish)
            self.fill_index(index, allow_unsure=allow_unsure)

    def fill_index(self, index: int, *, allow_unsure: bool) -> None:
        if self.store.finished or self.past_tail():
            return
        wish = self.wishes[index]
        if self.line_over(wish):
            if any(cand.buyable for cand in wish.candidates):
                self._add_plausible(index)
            else:
                wish.pages_done = True
            return
        current = self.line_for(index)
        if current is not None and self.line_fits(current):
            cand = self.find_in(wish, current.ident)
            if cand is None or self.status_of(wish, cand) != "no":
                return
        chosen = self.pick_for(index, allow_unsure=allow_unsure)
        if chosen is None:
            return
        if not self.confirm_hard(wish, chosen):
            chosen = self.pick_for(index, allow_unsure=allow_unsure)
            if chosen is None or not self.confirm_hard(wish, chosen):
                return
        if not self.line_ready(index, chosen):
            return
        self.put_in_cart(index, chosen)

    def park_line(self, index: int) -> None:
        """Cart this line as soon as it is found, unless an early question is still owed."""
        if self.store.finished or self.past_tail():
            return
        if (
            self.questions_sent < self.ask_limit()
            and not self._ask_gave_up
            and self.step < ASK_BY_STEP
            and self.question_pending()
        ):
            return
        self.fill_index(index, allow_unsure=True)

    def _cart_allowed(self, index: int, cand: Candidate) -> bool:
        """A line with firm requirements needs a judge pass, and every requirement shown."""
        if not 0 <= index < len(self.wishes):
            return False
        wish = self.wishes[index]
        firm = self.active_constraints(wish)
        if not firm:
            return True
        if any(constraint_status(cand, item, self.wishes) != "yes" for item in firm):
            if not (cand.buyable and self._only_match_unbuyable(wish) and core_hit(wish, cand)):
                return False
        self._judge_shortlist(index)
        verdict = self._judge_verdict.get(id(wish))
        if verdict == "explicit":
            return cand.ident in self._judge_yes.get(id(wish), ())
        return True

    def put_in_cart(self, index: int, cand: Candidate) -> None:
        wish = self.wishes[index]
        existing = self.line_for(index)
        if existing is not None and existing.ident == cand.ident and existing.quantity == wish.quantity:
            return
        if any(line.ident == cand.ident and line.wish_index != index for line in self.lines):
            return
        if self.past_tail():
            return
        substitute = cand.buyable and self._only_match_unbuyable(wish) and core_hit(wish, cand)
        if (not substitute and not self._matches_target(wish, cand)) or not self._cart_allowed(index, cand):
            self.note("mismatch", ident=cand.ident, wish=index)
            return
        previous = list(self.lines)
        if existing is not None and existing.ident != cand.ident:
            self.remove_from_cart(existing.ident)
        self.lines = [line for line in self.lines if line.wish_index != index]
        self.lines.append(BasketLine(index, cand.ident, wish.quantity, cand.price))
        block = self.usable("cart_add")
        if block is not None and block.get("line_key") and len(self.lines) >= 2:
            if not self.sync_basket(closing=False):
                self.lines = previous
                return
            self.note("cart", ident=cand.ident, wish=index, quantity=wish.quantity)
            return
        if not self.add_to_cart(cand.ident, wish.quantity):
            self.lines = previous
            return
        self.note("cart", ident=cand.ident, wish=index, quantity=wish.quantity)

    def qty_limit(self, block: dict[str, Any]) -> int | None:
        field = str(block.get("qty_field") or "")
        if not field:
            return None
        return schema_maximum(self.schemas.get(str(block.get("tool") or "")), field)

    def better_id(self, cand: Candidate) -> str | None:
        """Another value on this listing that looks like an id token."""
        best = ""
        best_score = 0
        for _key, raw in cand.fields:
            text = str(raw or "").strip()
            if not text or text == cand.ident:
                continue
            score = _token_strength(text)
            if score > best_score:
                best_score = score
                best = text
        return best or None

    def _item_string_specs(self, block: dict[str, Any]) -> dict[str, dict[str, Any]]:
        """Non-enum string params that can carry a listing id."""
        schema = self.schemas.get(str(block.get("tool") or ""), {})
        params = _param_specs(schema)
        line_key = str(block.get("line_key") or "")
        if line_key and isinstance(params.get(line_key), dict):
            params = _object_fields(params[line_key])
        return {name: spec for name, spec in params.items() if _is_string(spec) and not _enums(spec)}

    def _point_item_field(self, block: dict[str, Any], field: str) -> None:
        previous = str(block.get("id_field") or "")
        block["id_field"] = field
        if block.get("line_key"):
            return
        args = block.setdefault("args", {})
        if not isinstance(args, dict):
            return
        if previous and previous in args and previous != field:
            args.pop(previous, None)
        args[field] = "{id}"

    def _bind_item_to_ids(self, idents: list[str]) -> None:
        """Point the item param at the string those row ids actually fit."""
        block = self.roles.get("cart_add")
        if not isinstance(block, dict):
            return
        samples = [str(ident).strip() for ident in idents if str(ident or "").strip()]
        if not samples:
            return
        specs = self._item_string_specs(block)
        current = str(block.get("id_field") or "")
        current_spec = specs.get(current)
        if current_spec and all(not _short_text(current_spec, ident) for ident in samples):
            return
        for field, spec in specs.items():
            if field == current:
                continue
            if all(not _short_text(spec, ident) for ident in samples):
                self._point_item_field(block, field)
                return

    def _item_text(self, block: dict[str, Any], ident: str) -> str | None:
        """The row id, when it satisfies the item param's length bounds."""
        text = str(ident or "").strip()
        if not text:
            return None
        spec = self._item_string_specs(block).get(str(block.get("id_field") or ""))
        if spec and _short_text(spec, text):
            return None
        return text

    def _rebind_after_reject(self, name: str, args: dict[str, Any]) -> None:
        """Move the id onto another fitting param, or onto another tool of that job."""
        del args
        block = self.roles.get("cart_add")
        if isinstance(block, dict) and block.get("tool") == name:
            specs = self._item_string_specs(block)
            current = str(block.get("id_field") or "")
            samples = [cand.ident for wish in self.wishes for cand in wish.candidates if cand.ident]
            for field, spec in specs.items():
                if field == current:
                    continue
                if samples and all(not _short_text(spec, ident) for ident in samples):
                    self._point_item_field(block, field)
                    return
        fresh = infer_tool_roles([spec for spec in self.tool_specs if spec.get("name") != name])
        for job in ("cart_add", "search", "ask", "details", "compare", "checkout"):
            current = self.roles.get(job)
            if not isinstance(current, dict) or current.get("tool") != name:
                continue
            alt = fresh.get(job)
            if isinstance(alt, dict) and alt.get("tool") and alt.get("tool") != name:
                self.roles[job] = alt
                return

    def cart_args(self, block: dict[str, Any], ident: str, quantity: int) -> dict[str, Any]:
        cap = self.qty_limit(block)
        if cap is not None:
            quantity = max(1, min(quantity, cap))
        if block.get("line_key") and block.get("id_field") and block.get("qty_field"):
            return {str(block["line_key"]): [{str(block["id_field"]): ident, str(block["qty_field"]): quantity}]}
        return drop_placeholders(apply_placeholders(self.block_args(block), {"{id}": ident, "{qty}": quantity}))

    def add_to_cart(self, ident: str, quantity: int) -> bool:
        block = self.usable("cart_add")
        if block is None:
            return True
        cand = self.find_any(ident)
        sent = self._item_text(block, ident)
        if sent is None:
            return False
        observation = self.call_tool(block["tool"], self.cart_args(block, sent, quantity), closing=False)
        if not self.tool_failed(observation) and not call_rejected(observation):
            return True
        self._cart_failed = True
        self.note_tool_error(str(block.get("tool") or ""), observation)
        if cand is None or self.steps_left() <= 1:
            return False
        alt = self.better_id(cand) or sent
        detail = as_text(observation, 300).lower()
        retry_qty = 1 if "maximum" in detail else quantity
        if alt != sent:
            cand.ident = alt
        observation = self.call_tool(block["tool"], self.cart_args(block, cand.ident, retry_qty), closing=False)
        if self.tool_failed(observation) or call_rejected(observation):
            self.note_tool_error(str(block.get("tool") or ""), observation)
            return False
        return True

    def sync_basket(self, *, closing: bool = False) -> bool:
        """One cart call with every line, because a set-basket tool replaces its contents."""
        block = self.usable("cart_add")
        if block is None or len(self.lines) < 2:
            return True
        if not (block.get("line_key") and block.get("id_field") and block.get("qty_field")):
            return True
        cap = self.qty_limit(block)
        rows = []
        for line in self.lines:
            quantity = line.quantity
            if cap is not None:
                quantity = max(1, min(quantity, cap))
            rows.append({str(block["id_field"]): line.ident, str(block["qty_field"]): quantity})
        schema = self.schemas.get(str(block.get("tool") or ""), {})
        width = schema_maximum(schema, str(block.get("line_key") or ""))
        if width is not None and width >= 1:
            rows = rows[:width]
        observation = self._send_cart_rows(block, rows, closing=closing)
        if not self.tool_failed(observation) and not call_rejected(observation):
            return True
        self._cart_failed = True
        self.note_tool_error(str(block.get("tool") or ""), observation)
        if len(rows) <= 1:
            return False
        shorter = rows[: max(1, len(rows) // 2)]
        observation = self._send_cart_rows(block, shorter, closing=closing)
        if self.tool_failed(observation) or call_rejected(observation):
            self.note_tool_error(str(block.get("tool") or ""), observation)
            return False
        return True

    def _send_cart_rows(self, block: dict[str, Any], rows: list[dict[str, Any]], *, closing: bool) -> Any:
        args = {str(block["line_key"]): rows}
        return self.call_tool(block["tool"], args, closing=closing)

    def remove_from_cart(self, ident: str) -> None:
        block = self.usable("cart_remove")
        if block is None:
            add = self.usable("cart_add")
            if isinstance(add, dict) and add.get("action_remove") and add.get("action_field"):
                args = dict(self.cart_args(add, ident, 1))
                args[str(add["action_field"])] = add["action_remove"]
                self.call_tool(str(add.get("tool") or ""), args, closing=True)
            return
        args = drop_placeholders(apply_placeholders(self.block_args(block), {"{id}": ident}))
        self.call_tool(block["tool"], args, closing=True)

    def send_process(self) -> None:
        if self.process_sent or not self.before_checkout:
            return
        for text in self.before_checkout:
            if self.messages_left(for_process=True) <= 0 or self.store.finished:
                break
            self.send_message(text[:180])
        self.process_sent = True

    def checkout_permitted(self, *, allow_partial: bool) -> bool:
        if not self.lines:
            return False
        if self._multi_incomplete():
            return False
        gaps = basket_gaps(self.wishes, self.lines)
        if gaps and not allow_partial:
            return False
        if not self.cart_fits() and not allow_partial:
            return False
        proposed = order_fingerprint(self.lines)
        if repeat_order_blocked(self.frozen_fingerprint, proposed, self.budget_note_pending):
            return False
        return True

    def attempt_checkout(self, *, allow_partial: bool) -> bool:
        if self.store.finished:
            return False
        if not self.checkout_permitted(allow_partial=allow_partial):
            self.note(
                "checkout_held",
                gaps=basket_gaps(self.wishes, self.lines),
                repeat=repeat_order_blocked(self.frozen_fingerprint, order_fingerprint(self.lines), self.budget_note_pending),
            )
            return False
        self.view_basket()
        block = self.usable("checkout")
        if block is None or self.checkout_attempts >= 3:
            return False
        self.sync_basket(closing=True)
        if self.store.finished:
            return True
        self.checkout_attempts += 1
        sent = order_fingerprint(self.lines)
        args = drop_placeholders(dict(self.block_args(block)))
        observation = self.call_tool(block["tool"], args, closing=True)
        self.note("checkout", fingerprint=[list(row) for row in sent], finished=bool(self.store.finished))
        if self.budget_note_pending:
            self.frozen_fingerprint = sent
        if self.tool_failed(observation) or call_rejected(observation):
            self.note_tool_error(str(block.get("tool") or ""), observation)
            return False
        if isinstance(observation, dict) or isinstance(observation, str):
            if looks_unbuyable(as_text(observation, 2000)):
                self.mark_cart_unbuyable()
        return True

    def mark_cart_unbuyable(self) -> None:
        for line in list(self.lines):
            cand = self.find_any(line.ident)
            if cand is not None:
                cand.buyable = False
        self.lines = []
        self.budget_note_pending = False

    def retarget_after_budget(self) -> bool:
        """Swap or drop lines the new budget rejects. Returns whether the order changed."""
        before = order_fingerprint(self.lines)
        for index, wish in enumerate(self.wishes):
            line = self.line_for(index)
            if line is not None and self.line_fits(line):
                cand = self.find_in(wish, line.ident)
                if cand is None or self.status_of(wish, cand) != "no":
                    continue
            if line is not None:
                self.remove_from_cart(line.ident)
                self.lines = [item for item in self.lines if item.wish_index != index]
            chosen = self.pick_for(index, allow_unsure=True)
            if chosen is None:
                continue
            self.put_in_cart(index, chosen)
        after = order_fingerprint(self.lines)
        changed = after != before and not repeat_order_blocked(self.frozen_fingerprint, after, True)
        still_legal = (
            not changed
            and after == before
            and bool(self.lines)
            and self.cart_fits()
            and not basket_gaps(self.wishes, self.lines)
        )
        # A blind retry stays blocked. The hold lifts only after this check
        # either swaps the lines or finds that the same lines still fit.
        if changed or still_legal:
            self.budget_note_pending = False
        self.note("retarget", changed=changed, kept=still_legal, lines=[list(row) for row in after])
        return changed

    def view_basket(self) -> None:
        """One contents read before checkout, when that call returns a collection."""
        if self._basket_seen or not self.lines or not self._line_reads:
            return
        self._basket_seen = True
        for name in list(self._line_reads):
            if self.store.finished or self.past_tail():
                return
            schema = self.schemas.get(name, {})
            args = _read_args(schema, {})
            if args is None:
                continue
            observation = self.call_tool(name, args, closing=True)
            if _lists_added_lines(observation, self.lines):
                self.roles["cart_view"] = {"tool": name, "args": {}}
            return

    def fill_conflicts(self) -> None:
        """Order the closest in-budget listing when every opened row conflicts."""
        if self.catalog_proof() != "all_conflict":
            return
        for index, wish in enumerate(self.wishes):
            if self.store.finished or self.past_tail():
                return
            current = self.line_for(index)
            if current is not None and self.line_fits(current):
                held = self.find_in(wish, current.ident)
                if held is None or self.status_of(wish, held) != "no":
                    continue
            chosen = best_effort_listing(
                self._target_pool(index, self._free_candidates(index)),
                self.active_constraints(wish),
                budget_left=item_spend_cap(wish, self.budget_left(except_index=index)),
                quantity=wish.quantity,
            )
            if chosen is None:
                continue
            if not self.line_ready(index, chosen, best_effort=True):
                continue
            self.put_in_cart(index, chosen)

    def _other_lines_unsearched(self, wish: Wish | None) -> bool:
        for other in self.wishes:
            if wish is not None and other is wish:
                continue
            if not other.queries and not other.pages_done:
                return True
        return False

    def _defer_notes(self, wish: Wish | None) -> bool:
        """Listing prose waits until every other product line has been searched and filled."""
        if self._other_lines_unsearched(wish):
            return True
        if len(self.wishes) < 2:
            return False
        for index, other in enumerate(self.wishes):
            if wish is not None and other is wish:
                continue
            if self.line_for(index) is None:
                return True
        return False

    def _pages_for_other_lines(self, wish: Wish) -> int:
        held = 0
        for other in self.wishes:
            if other is wish:
                continue
            if any(cand.opened for cand in other.candidates):
                continue
            if not other.candidates and other.pages_done:
                continue
            held += 1
        return held

    def _search_waiting_lines(self) -> None:
        """One search for each product line that has not been queried yet."""
        self._search_shared_groups()
        stopped = self.store.finished or self.past_tail() or self.steps_left() <= 1
        for wish in self.wishes:
            if wish.pages_done:
                continue
            if wish.queries and self._focused(wish) and self._usable_rows(wish):
                continue
            if stopped:
                wish.pages_done = True
                continue
            plan = self.next_search(wish)
            if plan is None:
                continue
            query, token = plan
            self.run_search(wish, query, token)
            if not wish.queries and not wish.pages_done:
                wish.pages_done = True
        self._flush_mentions()
        for index, _wish in enumerate(self.wishes):
            if self.store.finished or self.past_tail():
                return
            self.park_line(index)

    def _flush_mentions(self) -> None:
        if self._other_lines_unsearched(None) or not self._deferred_mentions:
            return
        pending = self._deferred_mentions
        self._deferred_mentions = []
        grouped: list[tuple[Wish, list[str]]] = []
        for wish, mention in pending:
            if grouped and grouped[-1][0] is wish:
                grouped[-1][1].append(mention)
            else:
                grouped.append((wish, [mention]))
        for wish, mentions in grouped:
            self.follow_mentions(mentions, wish)

    def _flush_notes(self) -> None:
        if not self._deferred_notes or self._defer_notes(None):
            return
        # Listing prose runs after every product line is in hand, and only while the episode is still short.
        if self.step > 11 or self.page_opens_left() <= 0 or self.steps_left() <= self.close_reserve():
            return
        wish, cand = self._deferred_notes[0]
        self._deferred_notes = []
        self.pursue_note(wish, cand)

    def cover_missing_lines(self) -> None:
        """Search a product line that never ran, so close can still fill it."""
        missing = set(basket_gaps(self.wishes, self.lines))
        for index, wish in enumerate(self.wishes):
            if index not in missing or wish.queries or wish.pages_done:
                continue
            if self.store.finished or self.past_tail() or self.steps_left() <= 1:
                return
            plan = self.next_search(wish)
            if plan is None:
                continue
            query, token = plan
            self.run_search(wish, query, token)
            if self.page_opens_left() > self._pages_for_other_lines(wish):
                self.open_some(wish, 1)

    def _decline_incomplete(self) -> bool:
        """End a multi-item visit that is still missing a wish. No checkout."""
        if not self._must_decline_partial():
            return False
        self.walk_away()
        if self.store.finished:
            return True
        block = self.usable("walkaway")
        if block is None:
            return True
        args = drop_placeholders(dict(self.block_args(block)))
        self.call_tool(str(block.get("tool") or ""), args, closing=True)
        return True

    def phase_close(self) -> None:
        if self.store.finished:
            return
        if self._multi_incomplete() and self._needs_second_search():
            self._run_second_searches()
        if self._decline_incomplete():
            return
        if self.steps_left() <= 0:
            if self.lines:
                self.attempt_checkout(allow_partial=True)
            if not self.store.finished:
                self.ensure_terminal()
            return
        if (
            self.clock.elapsed() < WALL
            and self.catalog_proof() == "none"
            and not self.have_affordable()
            and self.steps_left() > 2
        ):
            self.gather_pass()
        self.cover_missing_lines()
        if self.budget_note_pending:
            self.retarget_after_budget()
        self.phase_fill()
        if self._judge_blocked_all() or self._unconfirmed_after_paging():
            self.walk_away()
            return
        for index in basket_gaps(self.wishes, self.lines):
            self._add_plausible(index)
        pending_notes = bool(self._deferred_notes)
        self._flush_notes()
        if pending_notes and not self._deferred_notes:
            self.phase_fill()
        self.fill_conflicts()
        self.verify_before_order()
        self.send_process()
        gaps = basket_gaps(self.wishes, self.lines)
        allow_partial = (
            self.clock.elapsed() >= ORDER_AT
            or self.steps_left() <= self.close_reserve()
            or self._cart_failed
            or bool(self.lines and gaps)
        )
        self.attempt_checkout(allow_partial=allow_partial)
        if self.store.finished:
            return
        # A checkout reply can carry the budget note. Re-check, then submit
        # once if the lines were swapped or the same lines still fit. An
        # unchanged cart that breaks the new cap stays held.
        if self.budget_note_pending:
            self.retarget_after_budget()
            if not self.budget_note_pending and self.lines:
                self.attempt_checkout(allow_partial=True)
            return
        if self.lines and not self.store.finished and self.checkout_attempts == 0:
            self.attempt_checkout(allow_partial=allow_partial)
        if self.store.finished:
            return
        if not (self.lines and self.cart_fits()) and decline_allowed(
            proof=self.shopping_proof(),
            clock_pressed=self.clock.elapsed() >= ORDER_AT,
            steps_pressed=self.steps_left() <= 1,
        ):
            self.walk_away()
        if self.store.finished:
            return
        # Still unfinished: one more look, then buy the best listing in hand.
        if not self.lines and self.steps_left() > 1 and self.clock.elapsed() < WALL:
            self.rescue_search()
            self.phase_fill()
            self.attempt_checkout(allow_partial=True)
        if self.store.finished:
            return
        if self.lines and self.checkout_attempts < 3:
            self.attempt_checkout(allow_partial=True)
        if not self.store.finished:
            self.ensure_terminal()

    def force_checkout(self) -> None:
        """Put the best real listing in the cart and place the order."""
        if self.store.finished or self._multi_incomplete():
            return
        if self.steps_left() <= 0 and not self.lines:
            return
        if not self.lines:
            for index, wish in enumerate(self.wishes):
                if self.store.finished or self.steps_left() <= 1:
                    break
                visible = self._target_pool(index, self._free_candidates(index))
                chosen = choose_listing(
                    visible,
                    self.active_constraints(wish),
                    pick=self.pick,
                    measure=self.measure,
                    budget_left=item_spend_cap(wish, self.budget_left(except_index=index)),
                    quantity=wish.quantity,
                )
                if chosen is None:
                    chosen = best_effort_listing(
                        visible,
                        self.active_constraints(wish),
                        budget_left=item_spend_cap(wish, self.budget_left(except_index=index)),
                        quantity=wish.quantity,
                    )
                if chosen is not None:
                    self.put_in_cart(index, chosen)
        if self.lines and not self.store.finished:
            self.attempt_checkout(allow_partial=True)

    def ensure_terminal(self) -> None:
        """Order when a listing is in hand. Decline only when the catalog check allows it."""
        if self.store.finished:
            return
        if self._multi_incomplete() and self._needs_second_search():
            self._run_second_searches()
        if self._decline_incomplete():
            return
        if self._judge_blocked_all() or self._unconfirmed_after_paging():
            self.walk_away()
            return
        if self._multi_incomplete():
            block = self.usable("walkaway")
            if block is not None:
                args = drop_placeholders(dict(self.block_args(block)))
                self.call_tool(str(block.get("tool") or ""), args, closing=True)
            return
        if self.lines:
            self.attempt_checkout(allow_partial=True)
            if self.store.finished:
                return
        elif decline_allowed(
            proof=self.shopping_proof(),
            clock_pressed=self.clock.elapsed() >= ORDER_AT,
            steps_pressed=self.steps_left() <= 1,
        ):
            self.walk_away()
            if self.store.finished:
                return
        self.force_checkout()
        if self.store.finished:
            return
        # The visit has to end on a store call. A blocked decline is not that call.
        block = self.usable("checkout") or self.usable("walkaway")
        if self.lines and self.usable("checkout") is not None:
            block = self.usable("checkout")
        if block is None:
            self.note("decline_blocked", proof=self.shopping_proof(), elapsed=round(self.clock.elapsed(), 3))
            return
        args = drop_placeholders(dict(self.block_args(block)))
        self.call_tool(str(block.get("tool") or ""), args, closing=True)
        self.note("terminal_sent", tool=block.get("tool"))
        if self.store.finished:
            return
        other = self.usable("walkaway")
        if other is None or other.get("tool") == block.get("tool") and other.get("args") == block.get("args"):
            return
        self.call_tool(str(other.get("tool") or ""), drop_placeholders(dict(self.block_args(other))), closing=True)

    def line_ready(self, index: int, cand: Candidate, *, best_effort: bool = False) -> bool:
        """Open this listing and confirm the need, the price, and the stock."""
        wish = self.wishes[index]
        steps = procedure_steps(self.request)
        self.note("procedure", steps=steps, ident=cand.ident)
        if ("open" in steps or "confirm" in steps) and not cand.opened:
            self.open_one(wish, cand)
        if "confirm" in steps and self.status_of(wish, cand) == "no" and not best_effort:
            return False
        cap = item_spend_cap(wish, self.budget_left(except_index=index))
        if "price" in steps and not within_spend(cand.price, wish.quantity, cap) and not best_effort:
            return False
        if "stock" in steps and not cand.buyable:
            return False
        return True

    def verify_before_order(self) -> bool:
        """Run the procedure on lines already in the cart."""
        ready = True
        for index, wish in enumerate(self.wishes):
            line = self.line_for(index)
            cand = self.find_in(wish, line.ident) if line is not None else None
            if cand is None:
                continue
            if not self.line_ready(index, cand):
                ready = False
        return ready

    def terminal_action(self) -> None:
        """Checkout the best listing in hand, or refuse only with catalog evidence."""
        if self.store.finished:
            return
        self.note("terminal")
        if not self.wishes:
            self.prepare_local()
        self.phase_close()

    def walk_away(self) -> None:
        proof = self.shopping_proof()
        allowed = decline_allowed(
            proof=proof,
            clock_pressed=self.clock.elapsed() >= ORDER_AT,
            steps_pressed=self.steps_left() <= 1,
        )
        if not allowed:
            self.note("decline_blocked", proof=proof, elapsed=round(self.clock.elapsed(), 3))
            return
        block = self.usable("walkaway")
        if block is None:
            self.note("decline_unsent", proof=proof)
            return
        args = drop_placeholders(dict(self.block_args(block)))
        if not self.quiet_walkaway:
            text_keys = [key for key, value in args.items() if isinstance(value, str)]
            if not text_keys:
                pass
        self.call_tool(block["tool"], args, closing=True)
        self.note("decline", proof=proof)

    def constraints_for_report(self) -> list[list[str]]:
        return [self.active_constraints(wish) for wish in self.wishes]


def open_clients() -> tuple[Any, Any, Any]:
    """Cheap, strong, and store clients.

    The vendored proxy sends one request per entry of range(max_retries), so a
    count of zero never leaves the process. Strong retries twice; the others
    send at least once.
    """
    cheap = ProxyClient(timeout=CHEAP_TIMEOUT, max_retries=1, retry_delay=0.4)
    strong = ProxyClient(timeout=STRONG_TIMEOUT, max_retries=2, retry_delay=0.4)
    store_client = ProxyClient(timeout=STORE_TIMEOUT, max_retries=2, retry_delay=0.5)
    return cheap, strong, store_client


def agent_main(problem_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Shop for one request. Returns the clerk's journal."""
    try:
        clock = MonotonicClock()
        cheap, strong, store_client = open_clients()
        environment = problem_data["environment"]
        mind = LiveMind(cheap, strong, clock)
        store = LiveStore(environment["binding"], store_client)
        desk = Desk(problem_data, mind=mind, store=store, clock=clock)
    except Exception as exc:
        return [{"kind": "setup_error", "error": f"{type(exc).__name__}: {exc}"[:400]}]
    try:
        return desk.serve()
    except Exception as exc:
        desk.note("broken", error=f"{type(exc).__name__}: {exc}"[:400])
        try:
            if not desk.store.finished:
                desk.terminal_action()
        except Exception as again:
            desk.note("broken", error=f"{type(again).__name__}: {again}"[:400])
        return desk.journal


__all__ = ["agent_main"]
