"""Shopping agent: the model fills tool arguments from each live schema, and
deterministic guards validate, repair, and finish the episode.

Roles and result fields are learned from parameter shapes and values. Names
are not a source of meaning. Every visit ends with one order or one refusal
before the wall clock.
"""

from __future__ import annotations

import json
import random
import re
import time
from typing import Any, NamedTuple

from src.agent.proxy_client import ProxyClient

# Model ids live in this block. Most calls use the cheap model, a minority
# use the mid-tier model, and the final check uses the strongest model.
CHEAP_MODEL = "anthropic/claude-haiku-5.5"
SONNET_MODEL = "anthropic/claude-sonnet-5.5"
STRONG_MODEL = "openai/gpt-6-luna"
LIGHT_MODEL = CHEAP_MODEL
HEAVY_MODEL = SONNET_MODEL
SPARE_MODEL = STRONG_MODEL

CHEAP_TIMEOUT = 40
SONNET_TIMEOUT = 32
STRONG_TIMEOUT = 32
ORDER_AT = 220.0
HARD_STOP = 268.0

LIGHT_CLIENT = ProxyClient(
    timeout=CHEAP_TIMEOUT, max_retries=1, retry_delay=0.4, rate_limit_retry_delay=0.8
)
HEAVY_CLIENT = ProxyClient(
    timeout=SONNET_TIMEOUT, max_retries=1, retry_delay=0.4, rate_limit_retry_delay=0.8
)
SPARE_CLIENT = ProxyClient(
    timeout=STRONG_TIMEOUT, max_retries=2, retry_delay=0.4, rate_limit_retry_delay=0.8
)

assert LIGHT_CLIENT.max_retries >= 1
assert HEAVY_CLIENT.max_retries >= 1
assert SPARE_CLIENT.max_retries >= 2

CLIENTS: dict[str, ProxyClient] = {
    "light": LIGHT_CLIENT,
    "heavy": HEAVY_CLIENT,
    "spare": SPARE_CLIENT,
}
MODELS = {"light": LIGHT_MODEL, "heavy": HEAVY_MODEL, "spare": SPARE_MODEL}

_LANE_ORDER = {
    "extract": ("light", "heavy", "spare"),
    "brief": ("heavy", "light", "spare"),
    "roles": ("heavy", "light", "spare"),
    "judge": ("light",),
    "final": ("spare",),
    "decide": ("heavy", "spare"),
    "switch": ("light",),
    "fill": ("light", "heavy"),
    "repair": ("light",),
    "probe_plan": ("heavy", "light", "spare"),
    "probe_hear": ("heavy", "light"),
    "review": ("light",),
    "sweep": ("light",),
}
_CALL_CAP = 40
_DETERMINISTIC_OPS = frozenset({"open", "add", "view", "probe", "buy", "decline", "ask", "compare"})
_ROLE_BUDGET = {
    "extract": 2,
    "brief": 1,
    "roles": 1,
    "judge": 1,
    "final": 2,
    "decide": 4,
    "switch": 2,
    "fill": 12,
    "repair": 3,
    "probe_plan": 1,
    "probe_hear": 3,
    "review": 4,
    "sweep": 3,
}

_ID_EXACT = re.compile(r"p-[0-9a-fA-F]{6,}\Z")
_ID_FIND = re.compile(r"p-[0-9a-fA-F]{6,}")
_CODE_NAME = re.compile(r"\b[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+\b")
_RELAX_RE = re.compile(
    r"(?i)\b(?:any is fine|either is fine|either works|any will do|does not matter|doesn't matter|"
    r"do not care|don't care|dont care|no preference|up to you)\b"
)
_WORD = re.compile(r"[A-Za-z0-9]+")
_TOKEN = re.compile(r"[a-z0-9]+")

_FUNCTION_WORDS = frozenset(
    """
    a an the of for to and or in on at by with from into over under about
    is are was were be been being it this that these those me my we you your
    do does did done have has had i just here there then than so if not no
    yes please want need get one two some any also only more most less least
    will would can could should what which who how when where why
    """.split()
)
_NO_PREFERENCE = frozenset(
    {"any", "whatever", "either", "anything", "none", "no", "preference", "whichever"}
)
_NOISE = _FUNCTION_WORDS | _NO_PREFERENCE | frozenset(
    """
    stock stocks stocked available availability backorder backordered reorder
    budget cap caps limit limits penny pennies cent cents dollar dollars
    price prices cost costs cheap cheapest expensive total under below above
    within matter matters please find show bring order orders checkout
    instruction instructions procedure procedures rule rules important remember
    following sure make makes made using use used per each via onto onto
    after before anything something everything nothing none ones out left right still
    only just also than then very really here there item product field value
    attribute attributes
    """.split()
)
_STORY_WORDS = frozenset(
    """
    monday tuesday wednesday thursday friday saturday sunday weekend weekday weekdays
    january february march april june july august september october november december
    today tonight tomorrow yesterday morning afternoon week weeks month months year years
    must shall may might ought needs wants wanted needed
    among amongst off because inside outside between during while until since through throughout across along around
    behind near upon toward towards against beyond despite except unless although though whether whereas once
    already always never ever again usually every everyone everything next maybe perhaps really quite rather
    """.split()
)
_NULL_VALUES = frozenset(
    {"none", "null", "n/a", "na", "nil", "undefined", "empty", "nan", "-", "n"}
)
_QTY_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "pair": 2}
_LEAD_VERBS = frozenset("bring show get grab pick fetch".split())
_PROCESS_WORDS = frozenset(
    """
    stock stocks stocked budget cap caps penny pennies cent cents
    step steps message messages substitute substitutes brief briefs
    instruction instructions procedure procedures available availability
    backorder backordered checkout found matter matters rule rules remember
    following sure
    """.split()
)
_TEXT_MODE_WORDS = frozenset(
    "keyword keywords text query phrase word words free full".split()
)
_GROUP_MODE_WORDS = frozenset(
    """
    category categories aisle department shelf attribute attributes
    brand filter group facet taxonomy catalog match kind
    """.split()
)
_BUY_WORDS = frozenset(
    "buy order place submit confirm checkout purchase accept pay complete commit".split()
)
_STOP_WORDS = frozenset(
    "stop decline cancel abort refuse reject halt skip pass".split()
)
_MESSAGE_WORDS = frozenset("message messages question questions".split())
_GAUGE_WORDS = frozenset(
    "left remain remaining used usage quota cap count".split()
)
_INTENT_RE = re.compile(
    r"(?i)(?:\blooking\s+for\b|\bshopping\s+for\b|\bbuying\b|"
    r"\b(?:i'm|im|i\s+am)\s+after\b|"
    r"\bafter\s+(?:a|an|the|some)\b|"
    r"\b(?:i|we)\s+(?:need|want)\b|"
    r"\b(?:need|want)\b)"
)
_PRODUCT_INTENT = re.compile(
    r"(?i)\b(?:(?:looking|searching|shopping)\s+for|in\s+the\s+market\s+for|"
    r"(?:i'm|im|i\s+am)\s+after|"
    r"(?:i'?d|we'?d|i\s+would|we\s+would)\s+(?:really\s+|just\s+)?(?:like|love)|"
    r"(?:need|needs|needed|want|wants|wanted|wanting|get|getting|grab|buy|buying|order|ordering|"
    r"purchase|purchasing|find|finding|bring|fetch|replace|replacing|pick\s+up|picking\s+up))\b"
)
_STRONG_INTENT = re.compile(r"(?i)\b(?:looking|searching|shopping)\s+for\b|\bin\s+the\s+market\s+for\b")

# Words that name a slot of a record, never the item itself.
_ATTR_SLOT_WORDS = frozenset(
    """
    voltage amperage wattage material fabric style occasion range color colour size finish brand type kind
    input output pattern length width height depth capacity speed rating feature features option
    options texture shape design level grade condition warranty season gender age resolution frequency
    version edition generation variant sort fit
    """.split()
)
# Slot names that are followed by a value, so a phrase that opens with one is a value and not an item.
_VALUE_SLOTS = frozenset(
    """
    brand color colour size material finish style type kind voltage amperage wattage pattern fabric occasion
    season gender
    """.split()
)
# Parts and settings that are fine inside a phrase but are not a thing to buy on their own.
_PART_WORDS = frozenset(
    """
    screen display toe heel sole sleeve sleeves neckline closure lining power cross formal casual
    evening night morning noon midday midnight dawn dusk daily everyday set sets piece pieces
    """.split()
)
_SETTING_WORDS = frozenset(
    """
    event events party wedding birthday anniversary holiday holidays vacation trip gift gifts
    graduation funeral dinner lunch breakfast reunion interview mom mum mother dad father wife husband sister
    brother son daughter friend boyfriend girlfriend kid kids child children baby grandma grandpa uncle aunt
    cousin niece nephew colleague boss coworker teacher team man woman men women boy girl people guy
    """.split()
)
_FILLER_WORDS = frozenset(
    """
    actually basically literally honestly totally really just like got gotten half play playing up down okay ok
    well hey hi hello anyway kinda sorta pretty gonna gotta wanna lemme gimme thanks thank thx pls plz yeah yep
    nope um umm uh uhh hmm sure maybe guess think thing things stuff something someone anyone somebody anything
    whatever whichever plainly plain answer answers reply replies tell told say said ask asked know see look
    looks looking mine yours ours own lot lots bit little kinda give make take try trying check help buy bought
    order ordered find found bring fetch grab pick replace replacing getting get need needs needed want wants
    wanted wanting purchase purchasing sorts sort ones one thought wondering wonder hoping hope please sorry
    guys guy folks anybody everybody so too quite sometimes often soon later now new used ca wo sha ain re ve ll love loved loving loves likes enjoy enjoys she he they them him hers theirs
    himself herself themselves myself yourself ourselves ourselves
    """.split()
)
_VAGUE_ADJ = frozenset(
    """
    nice good great decent best better cheap cheapest affordable quality perfect right proper lovely sweet cool
    awesome amazing solid reliable simple basic standard regular normal typical usual random certain particular
    specific other another different same similar old older oldest
    """.split()
)
_PREP_WORDS = frozenset(
    """
    for with in on at from by about around within per as into onto during after before without including
    his her their our my your its
    """.split()
)
_PHRASE_JOIN = frozenset({"of"})
_ARTICLES = frozenset({"a", "an", "the", "some"})
_CATEGORY_OF = {
    "dress": "clothing", "skirt": "clothing", "blazer": "clothing", "jacket": "clothing", "coat": "clothing",
    "shirt": "clothing", "blouse": "clothing", "sweater": "clothing", "hoodie": "clothing", "pants": "clothing",
    "trousers": "clothing", "jeans": "clothing", "shorts": "clothing", "leggings": "clothing", "suit": "clothing",
    "vest": "clothing", "cardigan": "clothing",
    "shoe": "footwear", "shoes": "footwear", "sneaker": "footwear", "sneakers": "footwear", "boot": "footwear",
    "boots": "footwear", "sandal": "footwear", "sandals": "footwear", "loafer": "footwear", "loafers": "footwear",
    "slipper": "footwear", "slippers": "footwear",
    "laptop": "computer", "desktop": "computer", "notebook": "computer", "cpu": "computer", "processor": "computer",
    "monitor": "computer", "keyboard": "computer", "mouse": "computer", "supply": "electronics",
    "charger": "electronics", "adapter": "electronics", "cable": "electronics", "speaker": "electronics",
    "headphones": "electronics", "earbuds": "electronics", "camera": "electronics", "tablet": "electronics",
    "phone": "electronics",
    "rice": "food", "pasta": "food", "flour": "food", "sugar": "food", "coffee": "beverage", "tea": "beverage",
    "mug": "kitchenware", "pan": "cookware", "pot": "cookware", "skillet": "cookware", "blender": "appliance",
    "toaster": "appliance", "kettle": "appliance", "mixer": "appliance",
    "chair": "furniture", "table": "furniture", "desk": "furniture", "sofa": "furniture", "shelf": "furniture",
    "lamp": "lighting", "drill": "hardware", "hammer": "hardware", "wrench": "hardware", "saw": "hardware",
}

_GUIDE_BRIEF = (
    "Plan one shopping episode. Reply with one JSON object and no other text. "
    "Use keys items, budget, in_stock_only, pick, message_cap, process, chains. "
    "items is a list of objects with label, musts, qty, queries. "
    "musts lists only constraints the shopper stated. "
    "Each query includes the product noun. "
    "budget is null or an object with integer amount and scope total or per_item. " 
    "pick is cheapest or any. message_cap is an integer. "
    "Money amounts are integers in the minor unit used by the request. "
    "wishes may replace items: each wish has name, quantity, and constraints. "
    "Do not invent identifiers."
)
_GUIDE_ROLES = (
    "Map each tool to a role from its schema and description. "
    "Reply with one JSON object and no other text. "
    "roles maps a tool name to one of search, open, offer, compare, ask, cart, "
    "cart_view, budget, buy, refuse, finish. "
    "enums maps a tool name to a parameter name to a value to one of "
    "buy, stop, add, remove, text, other. "
    "A role must fit the parameter shape. "
    "buy places an order. stop ends with no order. "
    "add increases a held count. remove decreases it. "
    "On a search switch, text means the string is ordinary words. "
    "other means a grouping copied from earlier rows."
)
_GUIDE_EXTRACT = (
    "Read the request and reply with one JSON object and no other text. "
    "product is the item to buy as a short noun phrase of two to four words, "
    "what you would type into a store's text box. "
    "It names the thing itself, never an attribute name such as voltage, material, style, occasion, "
    "range, color, size, finish, brand, type, input, or output. "
    "key_attrs is a list of at most two stated values that narrow the wording, never attribute names. "
    "quantity is an integer. "
    "budget is null or an integer amount in the minor unit used by the request. "
    "Leave instructions, stock rules, and money wording out of product and key_attrs. "
    "category is one broader common word for the product, or null. "
    "also is one other common word for that same product, or null. "
    "Do not invent identifiers."
)
_GUIDE_SWITCH = (
    "A tool has a switch and a string parameter. "
    "Reply with one JSON object and no other text. "
    "text is the switch value that means the string is ordinary words. "
    "group is the list of switch values that mean a grouping copied from earlier rows. "
    "Use only values from the request."
)
_GUIDE_FILL = (
    "Write the arguments for the named tool so they satisfy its schema. "
    "Use only values from the intent. "
    "A required string must be non-empty and inside its length bounds. "
    "Do not invent identifiers."
)
_GUIDE_JUDGE = (
    "Read the supplied text and reply with one JSON object. "
    "follow_id is an identifier the text points at, or null. "
    "property is the attribute name to copy from that other record, or null. "
    "constraints is a list of short strings. "
    "dont_care is true when the reply gives no preference. "
    "refused is true when the reply asks to be asked one point at a time. "
    "garbled is true when the reply cannot be used. "
    "keep_ids is a list of identifiers that still qualify."
)
_GUIDE_REPAIR = (
    "The previous arguments were rejected. Reply with one JSON object of "
    "arguments that satisfy the schema. Use only values from the intent. "
    "A required string must be non-empty."
)
_GUIDE_FINAL = (
    "Decide whether the listing shows every hard requirement. "
    "Reply with one JSON object and no other text. "
    "holds is false only when the listing contradicts a requirement. "
    "A requirement that the listing does not mention stays open. "
    "missing lists only requirements the listing contradicts. "
    "clash lists objects with need and listing_value for a direct contradiction only: "
    "need is the wording of the request, listing_value is what the listing itself shows "
    "for that same attribute. Leave clash empty when the listing does not mention it."
)
_GUIDE_DECIDE = (
    "Read the request and the rows that were seen. Reply with one JSON object and no other text. "
    "Default action is buy. "
    "action is buy, ask, or decline. "
    "listing_id is the chosen row id when buying, else null. "
    "quantity is an integer. "
    "question is a short plain question when asking, else null. "
    "reason is a short phrase. "
    "rejections is a list used only when declining: each item has listing_id, "
    "reason_kind of contradiction or nostock or over_cap, and requirement. "
    "Only needs the person named are firm. A row that is silent on a need does not clash with it. "
    "Missing detail is never a contradiction. "
    "A row whose detail is unknown is never a contradiction. "
    "Trust the in_stock and within_cap flags from the rows; do not invent stock or money claims. "
    "Spelling and unit forms of the same value count as a match. "
    "Decline only when every row has a rejection: a named need clashes, stock is gone, "
    "or the money cap is exceeded. Name that reason per row in rejections. "
    "When the request asks for cheapest, best, most or least, apply that among the rows that still fit. "
    "Prefer buying a fitting row over declining. "
    "When asking, name the item and two real values of an open trait the person would care about; "
    "never ask about a maker name, a seller name, an aisle, or an id. "
    "Do not invent identifiers."
)

ATTR_READ_CONTRACT = (
    "When a listing field names the same trait as a stated need, that field decides fit: "
    "key spellings and synonyms match; one list element is enough; units may differ in wording "
    "but not in meaning; a longer phrase may contain the needed words. "
    "A key that repeats the product kind plus the trait still counts. "
    "A field for a different trait on the same item does not decide the need "
    "(for example handle shade versus body shade). "
    "If no attribute names the trait, the title, description, or another field may carry the value; "
    "a bare number with no trait name decides nothing. "
    "A category label may imply kind constraints and must match the item kind. "
    "Rules about avoiding some other product's value are met unless this record shows that value. "
    "Sold-out rows and rows above the money cap never fit."
)

ROW_SNIFF_CONTRACT = (
    "You see search-result summaries only; full attribute pages were not opened. "
    "For one shopping line, judge each summary against its requirements using the reading rules below. "
    "A row breaks a requirement when its text shows a conflicting value or a different product kind. "
    "A row meets a requirement when its text shows a matching value. "
    "Silence on a requirement is neither met nor broken; do not judge price, stock, or budget here. "
    "Omit rows that neither break nor meet anything. "
    'Return one JSON object only: {"breaks": [ids], "met": {"<id>": <count of requirements visibly met>}}.'
)

BASKET_REVIEW_CONTRACT = (
    "You are the final reader before checkout. Decide whether the planned basket really serves the shopper. "
    "Judge every planned listing from its FULL record, at the planned quantity, against the needs in force for its item. "
    "A need that the record neither confirms nor contradicts stays open and does not fail the basket. "
    "Fail the basket only when a record states the opposite of a need, shows the wrong kind of product, "
    "or lacks a value that its own fields should carry for a need. "
    "Needs tagged as copied across products are judged against that source product's record. "
    "Stock and money flags come from code and are final. "
    "When the shopper wants the cheapest, most, or least, a listing under OTHER LISTINGS SEEN that fits every need "
    "and wins on that measure is better. A better listing may also be one that avoids a need the planned one breaks. "
    "Use ok true whenever you are unsure. "
    'Reply with one JSON object only: {"ok": true|false, "problems": ["short reason"], '
    '"bad": [ids of planned listings that fail], "better": [ids from OTHER LISTINGS SEEN, best first]}.'
)

REFUSE_SWEEP_CONTRACT = (
    "The shopper is about to be told that nothing in the store fits. Before that happens, look for a listing that does. "
    "Records marked FULL are complete pages. Records marked HIT are search rows only, so a HIT is never failed "
    "for a need its row simply does not mention. "
    "For each item still without a listing, name up to four ids under fits, cheapest first, whose records break no need in force; "
    "a need counts as broken only when the record states the opposite or shows another kind of product. "
    "Needs tagged as answered by the buyer or copied across products are firm and are never waved away. "
    "A need tagged as parsed from request text may go under set_aside only when it plainly belongs to a different item "
    "or merely repeats another need; give item, requirement (the need text as listed) and quote "
    "(the exact words of REQUEST that show this). Money, stock and price rules are never set aside. "
    "Under open, name up to six HIT ids worth a full page read when no fit is clear yet. "
    'Reply with one JSON object only: {"fits": {"<item number>": [ids]}, '
    '"set_aside": [{"item": <number>, "requirement": "...", "quote": "..."}], "open": [ids], "reason": "short"}. '
    "For a single-item request use item number 1."
)


class NeedRecord(NamedTuple):
    line_idx: int
    text: str
    origin: str


class RowSniffVerdict(NamedTuple):
    met_count: int
    breaks: bool


def provenance_tag(origin: str) -> str:
    labels = {
        "firm_request": "parsed from request text",
        "shopper_turn": "answered by the buyer",
        "cross_listing": "copied across products",
    }
    return labels.get(origin, "parsed from request text")


def line_force_pairs(line: "Line", line_idx: int = 1) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for need in list(line.hard_musts or []) + list(line.musts or []) + list(line.prefs or []):
        if need in line.dropped:
            continue
        out.append((line_idx, need))
    for need in line.told:
        if need not in line.dropped:
            out.append((line_idx, need))
    return out


def format_force_ledger(
    session: "Session",
    *,
    tags: bool = False,
    line: "Line | None" = None,
) -> str:
    plan = session.plan or {}
    parts: list[str] = []
    many = len(session.lines) > 1
    for number, item in enumerate(session.lines, 1):
        if line is not None and item is not line:
            continue
        live = [
            need
            for need in list(item.hard_musts or []) + list(item.musts or []) + list(item.prefs or []) + list(item.told)
            if need not in item.dropped
        ]
        tagged = []
        for need in live:
            suffix = f" [{provenance_tag(item.need_origin.get(need, 'firm_request'))}]" if tags else ""
            tagged.append(f"{need}{suffix}")
        head = f"item {number}: {item.label}" if many else f"item: {item.label}"
        if item.category:
            head += f" (store label: {item.category})"
        head += f", quantity {item.qty}"
        req = "; ".join(tagged) if tagged else "none beyond the product kind"
        parts.append(f"{head}; requirements: {req}")
    budget = plan.get("budget")
    if isinstance(budget, dict) and budget.get("amount") is not None:
        scope = budget.get("scope") or "total"
        parts.append(f"money cap: {budget['amount']} ({scope})")
    pick = str(plan.get("pick") or "any")
    if pick == "cheapest":
        parts.append("pick policy: lowest price among fits")
    elif pick in ("most", "least"):
        parts.append(f"pick policy: {pick} among fits")
    else:
        parts.append("pick policy: any fit")
    if plan.get("in_stock_only", True) is not False:
        parts.append("in stock only")
    return "\n".join(f"- {part}" for part in parts)


def frozen_need_key(line: "Line", line_idx: int = 1) -> tuple[str, ...]:
    return tuple(sorted({text for _idx, text in line_force_pairs(line, line_idx)}))


def parse_row_sniff_blob(content: Any) -> dict[str, RowSniffVerdict] | None:
    parsed = parse_json_blob(content) if isinstance(content, str) else content
    if not isinstance(parsed, dict):
        return None
    breaks_raw = parsed.get("breaks")
    met_raw = parsed.get("met")
    if breaks_raw is None and met_raw is None:
        return None
    out: dict[str, RowSniffVerdict] = {}
    if isinstance(met_raw, dict):
        for ident, count in met_raw.items():
            try:
                n = int(count)
            except (TypeError, ValueError):
                n = 0
            out[str(ident)] = RowSniffVerdict(max(0, n), False)
    if isinstance(breaks_raw, list):
        for ident in breaks_raw:
            out[str(ident)] = RowSniffVerdict(0, True)
    return out


def row_sniff_record(prod: "Product", *, limit: int = 480) -> dict[str, Any]:
    row = compact_row(prod, needs=None, within_cap=True, request="")
    row.pop("within_cap", None)
    blob = json.dumps(row, default=str)
    if len(blob) > limit:
        blob = blob[:limit]
    try:
        return json.loads(blob)
    except json.JSONDecodeError:
        return {"id": prod.id, "name": row.get("name"), "attrs": row.get("attrs")}


# Shopper interview contracts (fresh wording; ≤2 ask messages total).
PROBE_PLAN_CONTRACT = (
    "You select which product attributes a shopping agent should ask about. "
    "Shoppers keep a few unspoken preferences; a question only reveals one when it names "
    "that exact property. Naming a property the shopper does not care about wastes part of a message. "
    "You receive the request, each item with constraints already fixed by the request, and a "
    "numbered list of attribute keys seen on opened listing pages (how often they appear and sample values). "
    "An unspoken preference may use a property that no listed key names. "
    "Order picks as: (1) anything the request itself wants checked with the shopper, "
    "(2) properties the request's story hints at without giving a value, "
    "(3) common buyer-facing keys on that item's opened pages. "
    "Skip identifiers, options/variants, aisle/category names, brand/seller/maker fields, and keys "
    "whose values are already fixed by the request. "
    "label is the full plain property name only (no example values). "
    'Choose up to COUNT properties per item, best first. Reply with one JSON object only: '
    '{"ask": [{"item": <item number>, "label": "...", "hint": "short story words or empty"}]}.'
)

PROBE_HEAR_CONTRACT = (
    "A shopping agent asked the shopper. Read each answer and reply with one JSON object only:\n"
    '{"needs": [{"item": <item number>, "need": "property: constraint", '
    '"points": true when the value must be copied across products, else false}], '
    '"drop": [{"item": <item number>, "property": "requirement the shopper now gives up"}], '
    '"free": [{"item": <item number>, "property": "..."}], '
    '"crowded": [<question numbers whose answer objects to how many things were asked at once>]}\n'
    "needs: every firm preference an answer states, with the exact value or limit. "
    "Copy the value wording from the answer. "
    "free: properties the shopper said they do not mind about. "
    "crowded: only when the answer is about asking fewer questions at a time, not about the product."
)

# Fresh exclusion patterns for probe lane keys (not Wren regex paste).
_PROBE_SKIP_KEY = re.compile(
    r"(?i)\b(?:"
    r"options?|variants?|skus?|asins?|upcs?|eans?|barcodes?|"
    r"aisles?|names?|titles?|brands?|sellers?|makers?|vendors?|manufacturers?|"
    r"shops?|stores?|merchants?|"
    r"\bids?\b|codes?|listing[_ -]?ids?|product[_ -]?ids?|"
    r"warrant\w*|urls?|links?|images?|photos?"
    r")\b"
)
_PROBE_CATCHALL = re.compile(
    r"(?i)^(?!.*\b(?:types?|styles?|kinds?|shapes?)\b).*\b(?:"
    r"features?|functions?|highlights?|detail(?:s)?|"
    r"descriptions?|includ\w*|accessor\w*|extras?|misc\w*"
    r")\b"
)


def _probe_key_words(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[_\-]+", " ", str(name or "")).strip().lower())


def key_table_v0(session: "Session") -> list[tuple[str, str, int, list[str]]]:
    """Attribute keys from opened full pages only, grouped by line category/label."""

    groups: dict[str, dict[str, Any]] = {}
    for line in session.lines:
        label = (line.category or line.label or "listings").strip() or "listings"
        for prod in line.pool.values():
            if not prod.opened or not prod.nested:
                continue
            group = groups.setdefault(label, {"n": 0, "keys": {}})
            group["n"] += 1
            seen: set[str] = set()
            for key, value in prod.nested.items():
                name = _probe_key_words(plain_key(key) or key)
                if not name or name in seen:
                    continue
                if identity_key(key) or _PROBE_SKIP_KEY.search(name):
                    continue
                seen.add(name)
                slot = group["keys"].setdefault(name, {"n": 0, "values": []})
                slot["n"] += 1
                text = str(value).strip().lower()
                if text and text not in slot["values"] and len(text) <= 40:
                    slot["values"].append(text[:40])
    table: list[tuple[str, str, int, list[str]]] = []
    for label, group in sorted(groups.items(), key=lambda kv: -kv[1]["n"]):
        kept = 0
        for name, slot in sorted(group["keys"].items(), key=lambda kv: (-kv[1]["n"], len(kv[0]))):
            values = [v for v in slot["values"] if v][:4]
            if not values:
                continue
            mean = sum(len(v) for v in values) / max(1, len(values))
            if mean > 40:
                continue
            table.append((label, name, int(slot["n"]), values))
            kept += 1
            if kept >= 12:
                break
    return table


def _probe_owner(session: "Session", label: str) -> int:
    plain = _probe_key_words(label)
    for number, line in enumerate(session.lines, 1):
        own = _probe_key_words(line.category or line.label or "")
        if own and (own == plain or own in plain or plain in own):
            return number
    return 1 if len(session.lines) == 1 else 0


def lane_keys_v0(
    session: "Session",
    number: int,
    table: list[tuple[str, str, int, list[str]]],
) -> list[str]:
    """Deterministic probe keys for one line: open needs first, catch-alls last."""

    if number < 1 or number > len(session.lines):
        return []
    line = session.lines[number - 1]
    known = {_probe_key_words(split_constraint(m)[0] or m) for m in list(line.musts) + list(line.told)}
    known |= {_probe_key_words(m) for m in line.dropped}
    rows = [
        (name, carried, values)
        for label, name, carried, values in table
        if _probe_owner(session, label) in (0, number)
    ]
    if len(session.lines) == 1 and not rows:
        rows = [(name, carried, values) for _label, name, carried, values in table]
    every = [
        name
        for name, _carried, _values in rows
        if not any(
            known_name and (_probe_key_words(name) == known_name or known_name in _probe_key_words(name))
            for known_name in known
            if known_name
        )
    ]
    primary = [name for name in every if not _PROBE_CATCHALL.search(name)]
    catch = [name for name in every if _PROBE_CATCHALL.search(name)]
    return primary + catch


def plan_probe_lanes(session: "Session", count: int) -> dict[int, list[str]]:
    """Plan ≤count probe properties per line from opened keys + model picks."""

    table = key_table_v0(session)
    known_lines: list[str] = []
    for number, line in enumerate(session.lines, 1):
        live = [m for m in list(line.hard_musts or []) + list(line.musts or []) if m not in line.dropped]
        known_lines.append(
            f"item {number}: {line.label} — already fixed: " + ("; ".join(live) if live else "nothing")
        )
    listing: list[str] = []
    last = None
    for index, (label, name, carried, values) in enumerate(table, 1):
        if label != last:
            listing.append(f"category {label!r}:")
            last = label
        tag = " [several traits bundled — ask late]" if _PROBE_CATCHALL.search(name) else ""
        listing.append(f"  {index}. {name} (on {carried}): " + " | ".join(values) + tag)
    limit = max(1, int(count))
    prompt = (
        PROBE_PLAN_CONTRACT.replace("COUNT", str(limit))
        + "\n\nREQUEST:\n"
        + (session.query or "")
        + "\n\nITEMS:\n"
        + "\n".join(known_lines)
        + "\n\nATTRIBUTE KEYS SEEN:\n"
        + ("\n".join(listing) if listing else "(no opened attribute pages yet)")
    )
    plan: dict[str, Any] = {}
    if table and not session._capped():
        data = session._complete(
            "probe_plan",
            [
                {"role": "system", "content": "Reply with one JSON object only."},
                {"role": "user", "content": prompt},
            ],
            None,
            None,
        )
        parsed = parse_json_blob((message_of(data).get("content") if data else "") or "")
        if isinstance(parsed, dict):
            plan = parsed
    lanes: dict[int, list[str]] = {n: [] for n in range(1, len(session.lines) + 1)}
    raw_ask = plan.get("ask") if isinstance(plan.get("ask"), list) else []
    for pick in raw_ask:
        if not isinstance(pick, dict):
            continue
        try:
            number = int(pick.get("item") or 1)
        except (TypeError, ValueError):
            number = 1
        number = min(max(1, number), len(session.lines))
        label = re.split(r"\s+(?:and|or)\s+|[/,;(]", str(pick.get("label") or ""))[0].strip().rstrip("?.")
        label = _probe_key_words(label)
        if not label or len(label.split()) > 5:
            continue
        if _PROBE_SKIP_KEY.search(label):
            continue
        if all(_probe_key_words(other) != label for other in lanes[number]):
            lanes[number].append(label)
    for number in lanes:
        for key in lane_keys_v0(session, number, table):
            if all(_probe_key_words(key) != _probe_key_words(other) for other in lanes[number]):
                lanes[number].append(key)
        head = [x for x in lanes[number] if not _PROBE_CATCHALL.search(_probe_key_words(x))]
        tail = [x for x in lanes[number] if _PROBE_CATCHALL.search(_probe_key_words(x))]
        lanes[number] = (head + tail)[: max(1, limit)]
    return lanes


class ShopperProbe:
    """At most two shopper messages: plan attribute lanes, ask one property, hear answers."""

    def __init__(self, session: "Session") -> None:
        self.session = session
        self.planned = False
        self.lanes: dict[int, list[str]] = {}
        self.used: dict[int, set[str]] = {}
        self.pending: tuple[int, str, str] | None = None  # line number, property, question text
        self.crowded_retry = False

    def message_cap(self) -> int:
        try:
            cap = int((self.session.plan or {}).get("message_cap") or 0)
        except (TypeError, ValueError):
            cap = 0
        return max(0, min(2, cap, int(self.session.ask_target or 0) or 2))

    def opened_pages(self) -> int:
        return sum(
            1
            for line in self.session.lines
            for prod in line.pool.values()
            if prod.opened and prod.nested
        )

    def ready(self) -> bool:
        session = self.session
        if session.ask_tool is None or session._time_low() or session.endgame:
            return False
        if session.asks_sent >= self.message_cap():
            return False
        if not session.lines:
            return False
        opened = self.opened_pages()
        need = 3 * len(session.lines)
        if opened >= need:
            return True
        share = max(4, session.max_steps // 3)
        return session.step >= share and opened >= max(1, len(session.lines))

    def ensure_lanes(self) -> None:
        if self.planned:
            return
        self.planned = True
        remain = max(0, self.message_cap() - self.session.asks_sent)
        if remain <= 0:
            self.lanes = {}
            return
        self.lanes = plan_probe_lanes(self.session, max(1, remain))
        self.used = {n: set() for n in self.lanes}

    def _samples(self, number: int, label: str) -> list[str]:
        want = _probe_key_words(label)
        settled = " ".join(self.session.lines[number - 1].musts).lower()
        for _cat, name, _n, values in key_table_v0(self.session):
            if _probe_key_words(name) == want:
                return [v for v in values if v and v not in settled and len(v) <= 30][:2]
        return []

    def _question_text(self, number: int, label: str) -> str | None:
        line = self.session.lines[number - 1]
        product = product_phrase(line.label, self.session.query) or line.label
        if not product:
            return None
        samples = self._samples(number, label)
        if samples and len(samples) >= 2:
            text = f"What {label} would you like for the {product}, for example {samples[0]} or {samples[1]}?"
        else:
            text = f"What {label} would you like for the {product}?"
        clipped = clip_text(shopper_text(text), self.session.ask_param)
        return clipped or None

    def next_intent(self, line: "Line") -> dict[str, Any] | None:
        # GRAFT:SHOPPER_PROBE
        if not self.ready():
            return None
        if line.open_at < len(line.opens) or not line.paging_done:
            return None
        self.ensure_lanes()
        try:
            number = self.session.lines.index(line) + 1
        except ValueError:
            return None
        for label in list(self.lanes.get(number) or []):
            mark = _probe_key_words(label)
            if mark in self.used.get(number, set()):
                continue
            if any(_probe_key_words(split_constraint(t)[0] or t) == mark for t in line.told):
                self.used.setdefault(number, set()).add(mark)
                continue
            text = self._question_text(number, label)
            if not text:
                self.used.setdefault(number, set()).add(mark)
                continue
            self.used.setdefault(number, set()).add(mark)
            self.pending = (number, label, text)
            self.session.question_props[_probe_key_words(label) or "probe"] = (
                self.session.question_props.get(_probe_key_words(label) or "probe", 0) + 1
            )
            return {
                "op": "ask",
                "tool": self.session.ask_tool.name,
                "text": text,
                "line": line,
                "probe": True,
                "probe_label": label,
            }
        # Fall through: try another line's lane when this line is exhausted.
        for other_n, labels in self.lanes.items():
            if other_n == number:
                continue
            other = self.session.lines[other_n - 1]
            if other.open_at < len(other.opens) or not other.paging_done:
                continue
            for label in labels:
                mark = _probe_key_words(label)
                if mark in self.used.get(other_n, set()):
                    continue
                text = self._question_text(other_n, label)
                if not text:
                    continue
                self.used.setdefault(other_n, set()).add(mark)
                self.pending = (other_n, label, text)
                return {
                    "op": "ask",
                    "tool": self.session.ask_tool.name,
                    "text": text,
                    "line": other,
                    "probe": True,
                    "probe_label": label,
                }
        return None

    def absorb(self, line: "Line", obs: Any) -> bool:
        """Hear a probe reply into told/musts. True when this reply belonged to the probe."""

        pending = self.pending
        self.pending = None
        if pending is None:
            return False
        number, label, question = pending
        if number < 1 or number > len(self.session.lines):
            return True
        target = self.session.lines[number - 1]
        reply = longest_string(obs)
        if not reply:
            return True
        heard = self._hear([(number, question, reply)])
        self._apply_heard(heard, fallback_line=target, fallback_label=label, reply=reply)
        return True

    def _hear(self, sent: list[tuple[int, str, str]]) -> dict[str, Any]:
        session = self.session
        if session._capped() or not sent:
            return {}
        items = "\n".join(f"item {n}: {line.label}" for n, line in enumerate(session.lines, 1))
        block = "\n".join(
            f"{i}. (about item {n}) Q: {q}\nA: {a}" for i, (n, q, a) in enumerate(sent, 1)
        )
        prompt = (
            f"{PROBE_HEAR_CONTRACT}\n\nITEMS:\n{items}\n\nQUESTIONS AND ANSWERS:\n{block}"
        )
        data = session._complete(
            "probe_hear",
            [
                {"role": "system", "content": "Reply with one JSON object only."},
                {"role": "user", "content": prompt},
            ],
            None,
            None,
        )
        parsed = parse_json_blob((message_of(data).get("content") if data else "") or "")
        return parsed if isinstance(parsed, dict) else {}

    def _apply_heard(
        self,
        heard: dict[str, Any],
        *,
        fallback_line: "Line",
        fallback_label: str,
        reply: str,
    ) -> None:
        session = self.session
        grew = False
        needs = heard.get("needs") if isinstance(heard.get("needs"), list) else []
        for entry in needs:
            if not isinstance(entry, dict):
                continue
            raw_need = str(entry.get("need") or "").strip()
            if not raw_need:
                continue
            try:
                number = int(entry.get("item") or 0)
            except (TypeError, ValueError):
                number = 0
            if number < 1 or number > len(session.lines):
                line = fallback_line
            else:
                line = session.lines[number - 1]
            origin = "cross_listing" if entry.get("points") is True else "shopper_turn"
            if raw_need not in line.told:
                line.told.append(raw_need)
            line.need_origin[raw_need] = origin
            if raw_need not in line.musts and raw_need not in line.dropped:
                line.musts.append(raw_need)
            if raw_need not in line.hard_musts and origin == "shopper_turn":
                line.hard_musts.append(raw_need)
            grew = True
        for entry in heard.get("drop") if isinstance(heard.get("drop"), list) else []:
            if not isinstance(entry, dict):
                continue
            prop = str(entry.get("property") or "").strip()
            if not prop:
                continue
            try:
                number = int(entry.get("item") or 0)
            except (TypeError, ValueError):
                number = 0
            line = session.lines[number - 1] if 1 <= number <= len(session.lines) else fallback_line
            gone = prop.split(":", 1)[0].strip().lower()
            hit = [
                m
                for m in list(line.musts) + list(line.told) + list(line.hard_musts)
                if _probe_key_words(split_constraint(m)[0] or m) == _probe_key_words(gone)
            ]
            for m in hit:
                line.dropped.add(m)
            if hit:
                line.musts = [m for m in line.musts if m not in line.dropped]
                line.hard_musts = [m for m in line.hard_musts if m not in line.dropped]
                grew = True
        for entry in heard.get("free") if isinstance(heard.get("free"), list) else []:
            if not isinstance(entry, dict):
                continue
            prop = str(entry.get("property") or "").strip()
            if not prop:
                continue
            try:
                number = int(entry.get("item") or 0)
            except (TypeError, ValueError):
                number = 0
            line = session.lines[number - 1] if 1 <= number <= len(session.lines) else fallback_line
            gone = prop.split(":", 1)[0].strip().lower()
            loose = [
                m
                for m in list(line.musts)
                if m not in line.dropped and _probe_key_words(split_constraint(m)[0] or m) == _probe_key_words(gone)
            ]
            for m in loose:
                line.dropped.add(m)
            if loose:
                line.musts = [m for m in line.musts if m not in line.dropped]
                grew = True
        crowded = bool(heard.get("crowded"))
        if not needs and not crowded and reply and not reply_relaxes(reply):
            # Thin fallback when the hear model is silent but the answer is usable.
            value = reply.strip()
            if 1 <= len(value.split()) <= 8 and not fallback_dont_care(value):
                need = f"{fallback_label}: {value[:80]}"
                if need not in fallback_line.told:
                    fallback_line.told.append(need)
                fallback_line.need_origin[need] = "shopper_turn"
                if need not in fallback_line.musts:
                    fallback_line.musts.append(need)
                if need not in fallback_line.hard_musts:
                    fallback_line.hard_musts.append(need)
                grew = True
        if crowded and not self.crowded_retry and session.asks_sent < self.message_cap():
            self.crowded_retry = True
            # Allow one more single-property ask within the hard cap.
            for line in session.lines:
                line.asked = False
        if grew:
            session.plan_version = int(getattr(session, "plan_version", 0) or 0) + 1
            for line in session.lines:
                if line.told:
                    line.chosen = None
                    line.decide = None
                    line.decide_done = False
                    line.decide_fallback = False
                    line.row_sniff.clear()
                    if getattr(line, "_row_sniff_key", None) is not None:
                        line._row_sniff_key = None  # type: ignore[attr-defined]
                    # May re-search with the new shopper values.
                    if session._advance_phrasing(line):
                        line.paging_done = False
                        line.exhausted = False


_MEANINGS = frozenset({"buy", "stop", "add", "remove", "text", "other"})
_ROLE_NAMES = frozenset(
    {
        "search",
        "open",
        "offer",
        "compare",
        "ask",
        "cart",
        "cart_view",
        "budget",
        "buy",
        "refuse",
        "finish",
        "zero",
    }
)


class RoleBudget:
    """Inference cap keyed by task role, not by model name."""

    def __init__(self) -> None:
        self.used: dict[str, int] = {}

    def allow(self, role: str) -> bool:
        return self.used.get(role, 0) < _ROLE_BUDGET.get(role, 1)

    def hit(self, role: str) -> None:
        self.used[role] = self.used.get(role, 0) + 1


class Param:
    def __init__(self, name: str, schema: dict[str, Any], required: bool) -> None:
        self.name = name
        self.schema = schema if isinstance(schema, dict) else {}
        self.required = required
        self.type = self.schema.get("type")
        raw_enum = self.schema.get("enum")
        self.enum = list(raw_enum) if isinstance(raw_enum, list) else None
        self.minimum = _num(self.schema.get("minimum"))
        self.maximum = _num(self.schema.get("maximum"))
        self.min_length = _int(self.schema.get("minLength"))
        self.max_length = _int(self.schema.get("maxLength"))
        self.min_items = _int(self.schema.get("minItems"))
        self.max_items = _int(self.schema.get("maxItems"))
        items = self.schema.get("items")
        self.items = items if isinstance(items, dict) else {}

    @property
    def kind(self) -> str:
        if self.enum:
            return "enum"
        if self.type == "string":
            return "text"
        if self.type in ("integer", "number"):
            return "int"
        if self.type == "boolean":
            return "bool"
        if self.type == "array":
            item_type = self.items.get("type")
            if item_type == "object" or "properties" in self.items:
                return "obj_array"
            return "str_array"
        if self.type == "object":
            return "object"
        return "unknown"


class Tool:
    def __init__(self, name: str, description: str, schema: dict[str, Any]) -> None:
        self.name = name
        self.description = description or ""
        self.schema = schema if isinstance(schema, dict) else {"type": "object", "properties": {}}
        if self.schema.get("type") is None:
            self.schema = dict(self.schema)
            self.schema["type"] = "object"
        self.required = [r for r in (self.schema.get("required") or []) if isinstance(r, str)]
        self.additional = self.schema.get("additionalProperties")
        self.params: dict[str, Param] = {}
        props = self.schema.get("properties") or {}
        if isinstance(props, dict):
            for key, value in props.items():
                if isinstance(key, str):
                    self.params[key] = Param(key, value if isinstance(value, dict) else {}, key in self.required)


class Product:
    def __init__(self, pid: str) -> None:
        self.id = pid
        self.price: int | None = None
        self.stock: bool | None = None
        self.tokens: set[str] = set()
        self.nested: dict[str, str] = {}
        self.shorts: dict[str, str] = {}
        self.texts: list[str] = []
        self.numbers: dict[str, float] = {}
        self.opened = False
        self.from_search = False
        self.anchor = False
        self.judged = False
        self.confirmed = False
        self.has_flag = False
        self.title_key = ""
        self.name = ""
        self.aisle = ""
        self.claim_cache: dict[Any, list[tuple[str, str]]] = {}
        self.nulls: set[str] = set()


class Line:
    def __init__(self, label: str, musts: list[str], qty: int, queries: list[str]) -> None:
        self.label = label
        self.musts = list(musts)
        self.qty = qty
        self.queries = list(queries)
        self.base_query = queries[0] if queries else label
        self.hints: list[str] = []
        self.hint_tries = 0
        self.query = self.base_query
        self.pool: dict[str, Product] = {}
        self.paging_done = False
        self.exhausted = False
        self.seen_any = False
        self.tool_hits = False
        self.reformulations = 0
        self.mode_index = 0
        self.modes: list[Any] = [None]
        self.cursor: str | None = None
        self.page: int | None = None
        self.page_start = 1
        self.paging = "none"
        self.pages_fetched = 0
        self.page_ids: set[str] = set()
        self.tool_index = 0
        self.opens: list[tuple[str, str]] = []
        self.open_at = 0
        self.opens_ready = False
        self.compares: list[list[str]] = []
        self.asked = False
        self.reasked = False
        self.chosen: Product | None = None
        self.held = False
        self.verbs_tried: set[Any] = set()
        self.add_blocked = False
        self.copies: list[dict[str, Any]] = []
        self.settled: set[str] = set()
        self.ask_style = "pair"
        self.last_keys: list[str] = []
        self.rescan = False
        self.rescanned = False
        self.swap_to: Product | None = None
        self.swap_phase: str | None = None
        self.ref_query: str | None = None
        self.ref_prop: str | None = None
        self.chain_done = True
        self.groups: list[str] = []
        self.grouped = False
        self.bad_modes: set[Any] = set()
        self.phrasing_tried: list[str] = []
        self.weak_pages = 0
        self.bounds: list[Bound] = []
        self.blocked: set[str] = set()
        self.option_values: list[str] = []
        self.final_ids: set[str] = set()
        self.prefs: list[str] = []
        self.hard_musts: list[str] = []
        self.synonym = ""
        self.category = ""
        self.slot_cache: tuple[Any, dict[str, list[list[str]]]] | None = None
        self.vocab_cache: tuple[Any, set[str]] | None = None
        self.full_cache: tuple[Any, bool] | None = None
        self.extra_opens = 0
        self.decide: dict[str, Any] | None = None
        self.decide_done = False
        self.decide_fallback = False
        self.decide_exclude: set[str] = set()
        self.decide_rerun = 0
        self.told: list[str] = []
        self.dropped: set[str] = set()
        self.need_origin: dict[str, str] = {}
        self.row_sniff: dict[str, RowSniffVerdict] = {}


class RepeatGuard:
    """Block schema-rejected signatures, immediate repeats, and a third identical send."""

    def __init__(self) -> None:
        self.count: dict[tuple[str, str], int] = {}
        self.invalid: set[tuple[str, str]] = set()
        self.last: tuple[str, str] | None = None

    def allow(self, name: str, args: dict[str, Any], limit: int = 2) -> bool:
        sig = (name, canon(args))
        if sig in self.invalid:
            return False
        if self.count.get(sig, 0) >= limit:
            return False
        if sig == self.last:
            return False
        return True

    def observe(self, name: str, args: dict[str, Any], obs: Any) -> None:
        sig = (name, canon(args))
        self.count[sig] = self.count.get(sig, 0) + 1
        self.last = sig
        if invalid_arguments(obs):
            self.invalid.add(sig)


def _num(value: Any) -> int | float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value


def _int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def canon(args: dict[str, Any]) -> str:
    return json.dumps(args, sort_keys=True, separators=(",", ":"), default=str)


def tokens(text: str) -> set[str]:
    return set(_TOKEN.findall(str(text).lower()))


def words(text: str) -> list[str]:
    return _WORD.findall(str(text))


def parse_json_blob(text: Any) -> Any:
    if not isinstance(text, str):
        return None
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[A-Za-z0-9_-]*", "", raw).strip()
        if raw.endswith("```"):
            raw = raw[: raw.rfind("```")].strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    start = raw.find("{")
    end = raw.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            return None
    return None


def unwrap_tool(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    inner = raw.get("function")
    if raw.get("type") == "function" and isinstance(inner, dict):
        return inner
    return raw


def parse_tools(raw_tools: Any) -> list[Tool]:
    tools: list[Tool] = []
    if not isinstance(raw_tools, list):
        return tools
    for raw in raw_tools:
        body = unwrap_tool(raw)
        name = body.get("name")
        if not isinstance(name, str) or not name:
            continue
        schema = body.get("parameters")
        if not isinstance(schema, dict):
            schema = body.get("input_schema")
        if not isinstance(schema, dict):
            schema = {"type": "object", "properties": {}}
        description = body.get("description") if isinstance(body.get("description"), str) else ""
        tools.append(Tool(name, description, schema))
    return tools


def openai_tool(tool: Tool) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.schema,
        },
    }


def _short_text(param: Param) -> bool:
    return param.max_length is not None and param.max_length <= 80


def _long_text(param: Param) -> bool:
    return param.max_length is not None and param.max_length >= 200


def _qty_int(param: Param) -> bool:
    return param.maximum is not None and param.maximum <= 20


def _id_qty_array(param: Param) -> bool:
    props = param.items.get("properties") if isinstance(param.items, dict) else None
    if not isinstance(props, dict) or not props:
        return False
    kinds = []
    for schema in props.values():
        if not isinstance(schema, dict):
            continue
        if schema.get("enum"):
            continue
        kinds.append(schema.get("type"))
    return "string" in kinds and ("integer" in kinds or "number" in kinds)


def candidate_roles(tool: Tool) -> set[str]:
    """Roles a tool can fill from parameter shape alone."""

    params = list(tool.params.values())
    if not params:
        return {"zero"}
    texts = [p for p in params if p.kind == "text"]
    enums = [p for p in params if p.kind == "enum"]
    ints = [p for p in params if p.kind == "int"]
    str_arrays = [p for p in params if p.kind == "str_array"]
    obj_arrays = [p for p in params if p.kind == "obj_array"]
    roles: set[str] = set()
    cart = False
    if any(_id_qty_array(p) for p in obj_arrays):
        cart = True
    if (
        len(texts) == 1
        and _short_text(texts[0])
        and any(_qty_int(p) for p in ints)
        and not str_arrays
        and not obj_arrays
    ):
        cart = True
    if cart:
        roles.add("cart")
    if str_arrays and not obj_arrays:
        roles.add("compare")
    if (
        len(texts) == 1
        and not enums
        and not ints
        and not str_arrays
        and not obj_arrays
    ):
        text = texts[0]
        if text.required and _long_text(text):
            roles.add("ask")
        elif text.required and _short_text(text):
            roles.add("open")
            roles.add("search")
        elif text.required:
            roles.add("search")
            roles.add("open")
        elif not tool.required:
            roles.add("refuse")
    if (
        texts
        and not cart
        and not str_arrays
        and not obj_arrays
        and "ask" not in roles
        and "refuse" not in roles
        and not (len(texts) == 1 and "open" in roles and "search" in roles)
    ):
        roles.add("search")
    if (
        enums
        and not ints
        and not str_arrays
        and not obj_arrays
        and len(texts) <= 1
        and "cart" not in roles
    ):
        roles.add("finish")
        if texts and texts[0].required:
            roles.add("search")
    if not roles and texts and not obj_arrays:
        roles.add("search")
    return roles or {"unknown"}


def resolve_roles(tools: list[Tool]) -> tuple[dict[str, str], dict[str, set[str]]]:
    """Pick one structural role per tool. Ambiguous zeros stay unresolved."""

    cand = {tool.name: candidate_roles(tool) for tool in tools}
    roles: dict[str, str] = {}
    for tool in tools:
        choices = cand[tool.name]
        if choices == {"zero"}:
            roles[tool.name] = "zero"
        elif len(choices) == 1 and "unknown" not in choices:
            roles[tool.name] = next(iter(choices))

    def has(role: str) -> bool:
        return any(value == role for value in roles.values())

    for tool in tools:
        if tool.name in roles:
            continue
        choices = cand[tool.name]
        if "finish" in choices and "search" in choices and has("search"):
            roles[tool.name] = "finish"
        elif "finish" in choices and "search" not in choices:
            roles[tool.name] = "finish"
        elif "finish" in choices and "search" in choices:
            roles[tool.name] = "search"
        elif "open" in choices and has("search"):
            roles[tool.name] = "open"
        elif "search" in choices:
            roles[tool.name] = "search"
        elif "open" in choices:
            roles[tool.name] = "open"
        elif "cart" in choices:
            roles[tool.name] = "cart"
        elif "compare" in choices:
            roles[tool.name] = "compare"
        elif "ask" in choices:
            roles[tool.name] = "ask"
        elif "refuse" in choices:
            roles[tool.name] = "refuse"
        elif "zero" in choices:
            roles[tool.name] = "zero"
        else:
            roles[tool.name] = "unknown"
    assign_closing(tools, roles)
    seal_roles(tools, roles)
    return roles, cand


def _only_text(tool: Tool) -> Param | None:
    texts = [param for param in tool.params.values() if param.kind == "text"]
    if len(texts) != 1:
        return None
    if any(param.kind != "text" for param in tool.params.values()):
        return None
    return texts[0]


def assign_closing(tools: list[Tool], roles: dict[str, str]) -> None:
    """Give a leftover prose parameter the closing role. The tool name is not used."""

    def span(tool: Tool) -> int:
        param = _only_text(tool)
        if param is None or not param.max_length:
            return 0
        return param.max_length

    def has(names: set[str]) -> bool:
        return any(roles.get(tool.name) in names for tool in tools)

    asks = [tool for tool in tools if roles.get(tool.name) == "ask" and _only_text(tool)]
    if len(asks) > 1:
        asks.sort(key=span, reverse=True)
        for tool in asks[1:]:
            param = _only_text(tool)
            if param is None:
                continue
            if param.required and not has({"buy", "finish"}):
                roles[tool.name] = "buy"
            elif not param.required and not has({"refuse", "finish"}):
                roles[tool.name] = "refuse"

    opens = [tool for tool in tools if roles.get(tool.name) == "open" and _only_text(tool)]
    if len(opens) > 1:
        opens.sort(key=span)
        for tool in opens[1:]:
            param = _only_text(tool)
            if param is None:
                continue
            if param.max_length is not None and param.max_length <= 64:
                continue
            if param.required and not has({"buy", "finish"}):
                roles[tool.name] = "buy"
            elif not param.required and not has({"refuse", "finish"}):
                roles[tool.name] = "refuse"


def zero_intent(tool: Tool) -> str | None:
    """buy or stop, from a parameterless tool's own description."""

    if tool.params or tally_read(tool):
        return None
    text = tool.description.lower()
    if re.search(r"\bwithout\b.{0,48}\b(?:buy\w*|order\w*|pay\w*|purchase\w*)\b", text):
        return "stop"
    parts = set(_TOKEN.findall(text))
    buy = bool(parts & _BUY_WORDS)
    stop = bool(parts & _STOP_WORDS)
    if stop and not buy:
        return "stop"
    if buy and not stop:
        return "buy"
    return None


def label_zero_closers(tools: list[Tool], roles: dict[str, str]) -> None:
    """Name a parameterless purchase or a parameterless stop from its description."""

    for tool in tools:
        if roles.get(tool.name) not in (None, "zero", "unknown"):
            continue
        meaning = zero_intent(tool)
        if meaning == "buy":
            roles[tool.name] = "buy"
        elif meaning == "stop":
            roles[tool.name] = "refuse"


def tally_read(tool: Tool) -> bool:
    """A parameterless tally of how many messages are used or left."""

    if tool.params:
        return False
    parts = set(_TOKEN.findall(tool.description.lower()))
    if "summary" in parts and (parts & _MESSAGE_WORDS or parts & {"left", "remain", "remaining", "used"}):
        return True
    return bool(parts & _MESSAGE_WORDS and parts & _GAUGE_WORDS)


def _choice_param(tool: Tool) -> Param | None:
    for param in tool.params.values():
        if param.kind != "enum" or not param.enum or len(param.enum) < 2:
            continue
        if not all(isinstance(value, str) for value in param.enum):
            continue
        if any(len(str(value)) > 24 or " " in str(value) for value in param.enum):
            continue
        return param
    return None


def closer_score(tool: Tool) -> int:
    """A visit ends on a choice whose values commit or pass."""

    param = _choice_param(tool)
    if param is None:
        return 0
    buy = False
    stop = False
    for value in param.enum or []:
        meaning = finish_meaning(str(value), tool, param)
        if meaning == "buy":
            buy = True
        elif meaning == "stop":
            stop = True
    if buy and stop:
        return 4
    return 0


def seal_roles(tools: list[Tool], roles: dict[str, str]) -> None:
    """Keep a message tally out of checkout, and lock the visit-ending choice."""

    for tool in tools:
        if tally_read(tool) and roles.get(tool.name) in {"buy", "refuse", "finish", "budget"}:
            roles[tool.name] = "zero"
    best: Tool | None = None
    best_score = 0
    for tool in tools:
        score = closer_score(tool)
        if score > best_score:
            best = tool
            best_score = score
    if best is None:
        return
    roles[best.name] = "finish"
    for tool in tools:
        if tool is best:
            continue
        if not tool.params and roles.get(tool.name) in {"buy", "refuse", "finish"}:
            roles[tool.name] = "zero"


def _role_fits(role: str, choices: set[str]) -> bool:
    needs = {
        "search": {"search"},
        "open": {"open"},
        "offer": {"open"},
        "compare": {"compare"},
        "ask": {"ask"},
        "cart": {"cart"},
        "cart_view": {"zero"},
        "budget": {"zero"},
        "buy": {"zero", "finish"},
        "refuse": {"refuse", "finish", "zero"},
        "finish": {"finish"},
        "zero": {"zero"},
    }
    return bool(choices & needs.get(role, set()))


def schema_problems(tool: Tool, args: Any) -> list[str]:
    if not isinstance(args, dict):
        return ["args"]
    return _check(tool.schema, args, tool.name)


def _check(schema: dict[str, Any], value: Any, path: str) -> list[str]:
    errs: list[str] = []
    if not isinstance(schema, dict):
        schema = {}
    expected = schema.get("type")
    if expected and not _type_ok(expected, value):
        errs.append(f"{path}: type")
        return errs
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{path}: enum")
    if expected == "string" or (expected is None and isinstance(value, str) and "enum" not in schema):
        if isinstance(value, str):
            if value.strip() == "":
                errs.append(f"{path}: empty string")
            else:
                lo = schema.get("minLength")
                hi = schema.get("maxLength")
                if isinstance(lo, int) and not isinstance(lo, bool) and len(value) < lo:
                    errs.append(f"{path}: minLength")
                if isinstance(hi, int) and not isinstance(hi, bool) and len(value) > hi:
                    errs.append(f"{path}: maxLength")
    if expected in ("integer", "number") and isinstance(value, (int, float)) and not isinstance(value, bool):
        lo = schema.get("minimum")
        hi = schema.get("maximum")
        if isinstance(lo, (int, float)) and not isinstance(lo, bool) and value < lo:
            errs.append(f"{path}: minimum")
        if isinstance(hi, (int, float)) and not isinstance(hi, bool) and value > hi:
            errs.append(f"{path}: maximum")
    if expected == "array" and isinstance(value, list):
        hi = schema.get("maxItems")
        lo = schema.get("minItems")
        if isinstance(hi, int) and not isinstance(hi, bool) and len(value) > hi:
            errs.append(f"{path}: maxItems")
        if isinstance(lo, int) and not isinstance(lo, bool) and len(value) < lo:
            errs.append(f"{path}: minItems")
        if not value and path.count(".") == 1:
            errs.append(f"{path}: empty array")
        if not value:
            errs.append(f"{path}: empty array")
        item = schema.get("items") if isinstance(schema.get("items"), dict) else {}
        for index, item_value in enumerate(value):
            errs.extend(_check(item, item_value, f"{path}[{index}]"))
    if expected == "object" or "properties" in schema:
        if not isinstance(value, dict):
            errs.append(f"{path}: object")
            return errs
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        for key in schema.get("required") or []:
            if key not in value:
                errs.append(f"{path}.{key}: missing required")
        for key, item_value in value.items():
            if key not in props and schema.get("additionalProperties") is False:
                errs.append(f"{path}.{key}: unknown arg")
            elif key in props:
                errs.extend(_check(props[key], item_value, f"{path}.{key}"))
    return errs


def _type_ok(expected: str, value: Any) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "array":
        return isinstance(value, list)
    if expected == "object":
        return isinstance(value, dict)
    return True


def invalid_arguments(obs: Any) -> bool:
    if not isinstance(obs, dict):
        return False
    err = obs.get("error")
    if not isinstance(err, str):
        return False
    text = err.lower().replace("-", " ").replace("_", " ")
    return "invalid argument" in text


def problem_text(obs: Any) -> str:
    if not isinstance(obs, dict):
        return ""
    bits = []
    for key in ("error", "issue", "detail"):
        value = obs.get(key)
        if isinstance(value, str) and value.strip():
            bits.append(value.strip())
    return " ".join(bits)


def _observation_text(obs: Any) -> str:
    parts: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, str):
            parts.append(node)
        elif isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node[:12]:
                walk(value)

    walk(obs)
    return " ".join(parts)


def _named_amounts(obs: Any) -> tuple[list[int], list[int]]:
    """Integer fields whose names say cap or price."""

    caps: list[int] = []
    prices: list[int] = []

    def walk(node: Any, key: str = "") -> None:
        if isinstance(node, dict):
            for name, value in node.items():
                walk(value, str(name))
            return
        if isinstance(node, list):
            for item in node[:8]:
                walk(item, key)
            return
        if isinstance(node, bool) or not isinstance(node, (int, float)):
            return
        words = tokens(str(key).replace("_", " "))
        number = int(node)
        if words & {"budget", "cap", "limit"} and number >= 50:
            caps.append(number)
        elif words & _PRICE_WORDS and number > 0:
            prices.append(number)

    walk(obs)
    return caps, prices


def revealed_cap(obs: Any) -> int | None:
    """A spending cap the shopper states in the minor unit, including a cut-off figure."""

    found: list[int] = []
    for match in re.finditer(
        r"(\d[\d,]*)\s*(?:\.{2,})?\s*(?:pennies|cents)\b",
        _observation_text(obs),
        re.I,
    ):
        found.append(int(match.group(1).replace(",", "")))
    for match in re.finditer(
        r"(?:budget|spending limit|new limit|limit is|cap is)(?:\s+is|\s+of|\s+now|\s+to|:)?\s*(\d[\d,]*)",
        _observation_text(obs),
        re.I,
    ):
        found.append(int(match.group(1).replace(",", "")))
    for amount in _named_amounts(obs)[0]:
        found.append(amount)
    return found[-1] if found else None


def price_shifted(obs: Any) -> bool:
    blob = _observation_text(obs).lower()
    return bool(
        re.search(
            r"repric|altered|looks different|different now|amount listed|"
            r"price[_ ]chang|changed price|new price|now costs|has changed|budget[_ ]chang",
            blob,
        )
    )


def close_refused(obs: Any) -> bool:
    """A finish that did not go through. A schema error is a different case."""

    if invalid_arguments(obs) or empty_cart_note(obs):
        return False
    if isinstance(obs, dict) and obs.get("ok") is False:
        return True
    if problem_text(obs):
        return True
    if not _observation_text(obs).strip():
        return False
    return price_shifted(obs) or bool(
        re.search(
            r"exceed|insufficient|not enough|too high|over budget|budget chang|cannot complete|unable to",
            _observation_text(obs).lower(),
        )
    )


def revealed_price(obs: Any) -> int | None:
    """A replacement price named in a refused close."""

    found: list[int] = []
    for match in re.finditer(
        r"(?:price|cost|listed|costs)\D{0,24}(\d[\d,]*)",
        _observation_text(obs),
        re.I,
    ):
        found.append(int(match.group(1).replace(",", "")))
    for amount in _named_amounts(obs)[1]:
        found.append(amount)
    return found[-1] if found else None


def empty_cart_note(obs: Any) -> bool:
    blob = _observation_text(obs).lower()
    if any(mark in blob for mark in ("blank_cart", "blank cart")) or re.search(r"nothing_[a-z]+ed\b", blob):
        return True
    return len(blob) < 80 and bool(re.search(r"\bempty\b", blob))


def clip_text(text: Any, param: Param | None) -> str | None:
    raw = " ".join(str(text or "").split())
    hi = param.max_length if param and param.max_length else 400
    lo = param.min_length if param and param.min_length else 1
    if len(raw) > hi:
        cut = raw[:hi]
        if " " in cut[:-1]:
            cut = cut.rsplit(" ", 1)[0] or raw[:hi]
        raw = cut.strip()
    if len(raw) < lo or raw == "":
        return None
    return raw


def _acceptable(param: Param, value: Any, seen: set[str]) -> bool:
    if param.kind == "enum":
        return param.enum is not None and value in param.enum
    if param.kind == "text":
        if not isinstance(value, str) or value.strip() == "":
            return False
        if param.min_length is not None and len(value) < param.min_length:
            return False
        if param.max_length is not None and len(value) > param.max_length:
            return False
        if _ID_EXACT.fullmatch(value) and value not in seen:
            return False
        return True
    if param.kind == "int":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        if isinstance(value, float) and not value.is_integer():
            if param.type == "integer":
                return False
        number = int(value) if isinstance(value, float) and value.is_integer() else value
        if param.minimum is not None and number < param.minimum:
            return False
        if param.maximum is not None and number > param.maximum:
            return False
        return True
    if param.kind == "bool":
        return isinstance(value, bool)
    if param.kind in ("str_array", "obj_array"):
        if not isinstance(value, list) or not value:
            return False
        if param.max_items is not None and len(value) > param.max_items:
            return False
        if param.min_items is not None and len(value) < param.min_items:
            return False
        return _ids_known(value, seen)
    return True


def _ids_known(value: Any, seen: set[str]) -> bool:
    if isinstance(value, str):
        return not _ID_EXACT.fullmatch(value) or value in seen
    if isinstance(value, list):
        return all(_ids_known(item, seen) for item in value)
    if isinstance(value, dict):
        return all(_ids_known(item, seen) for item in value.values())
    return True


def _repair_value(param: Param, value: Any) -> Any:
    if param.kind == "int":
        number = value
        if isinstance(number, str) and re.fullmatch(r"-?\d+", number.strip()):
            number = int(number.strip())
        if isinstance(number, float) and number.is_integer():
            number = int(number)
        if isinstance(number, bool) or not isinstance(number, (int, float)):
            return None
        if param.type == "integer":
            number = int(number)
        if param.minimum is not None and number < param.minimum:
            number = param.minimum
        if param.maximum is not None and number > param.maximum:
            number = param.maximum
        return int(number) if param.type == "integer" else number
    if param.kind == "text":
        return clip_text(value, param)
    if param.kind == "enum":
        return value if param.enum and value in param.enum else None
    if param.kind == "str_array" and isinstance(value, list):
        items = []
        item_schema = param.items if isinstance(param.items, dict) else {}
        limit = param.max_items if param.max_items is not None else len(value)
        for item in value[:limit]:
            if item_schema.get("type") == "string" or not item_schema:
                text = item if isinstance(item, str) else None
                if isinstance(text, str) and text.strip():
                    hi = item_schema.get("maxLength")
                    if isinstance(hi, int) and len(text) > hi:
                        text = text[:hi]
                    lo = item_schema.get("minLength")
                    if isinstance(lo, int) and len(text) < lo:
                        continue
                    items.append(text)
        return items or None
    if param.kind == "obj_array" and isinstance(value, list):
        limit = param.max_items if param.max_items is not None else len(value)
        items = [item for item in value[:limit] if isinstance(item, dict) and item]
        return items or None
    return value


def structural_args(tool: Tool, intent: dict[str, Any], seen: set[str]) -> dict[str, Any]:
    op = intent.get("op")
    args: dict[str, Any] = {}
    params = list(tool.params.values())
    texts = [p for p in params if p.kind == "text"]
    enums = [p for p in params if p.kind == "enum"]
    ints = [p for p in params if p.kind == "int"]
    if op in ("view", "probe", "buy") and not params:
        return {}
    if op == "search":
        return fill_search(tool, intent)
    if op == "open":
        ids = [i for i in intent.get("ids") or [] if isinstance(i, str) and i in seen]
        if texts and ids:
            text = clip_text(ids[0], texts[0])
            if text:
                args[texts[0].name] = text
        return args
    if op == "compare":
        ids = [i for i in intent.get("ids") or [] if isinstance(i, str) and i in seen]
        for param in params:
            if param.kind == "str_array":
                limit = param.max_items if param.max_items is not None else len(ids)
                chunk = ids[:limit]
                lo = param.min_items or 1
                if len(chunk) >= lo:
                    args[param.name] = chunk
        return args
    if op == "ask" or op == "decline":
        note = shopper_text(str(intent.get("text") or intent.get("note") or ""))
        required_text = [p for p in texts if p.required]
        targets = required_text or texts[:1]
        for param in targets:
            text = clip_text(note or "", param)
            if text:
                args[param.name] = text
        for param in enums:
            mode = intent.get("mode")
            if mode in (param.enum or []):
                args[param.name] = mode
            elif param.required and param.enum and len(param.enum) == 1:
                args[param.name] = param.enum[0]
        return args
    if op == "buy":
        mode = intent.get("mode")
        for param in enums:
            if mode in (param.enum or []):
                args[param.name] = mode
            elif param.required and param.enum and len(param.enum) == 1:
                args[param.name] = param.enum[0]
        note = shopper_text(str(intent.get("note") or intent.get("text") or ""))
        for param in texts:
            if param.required:
                text = clip_text(note, param)
                if text:
                    args[param.name] = text
        return args
    if op in ("add", "remove"):
        lines = intent.get("lines") or []
        clean_lines = []
        for row in lines:
            if not isinstance(row, dict):
                continue
            pid = row.get("id")
            qty = row.get("qty", 1)
            if isinstance(pid, str) and pid in seen:
                clean_lines.append((pid, qty))
        for param in params:
            if param.kind == "obj_array" and clean_lines:
                built = []
                limit = param.max_items if param.max_items is not None else len(clean_lines)
                for pid, qty in clean_lines[:limit]:
                    item = _line_object(param.items, pid, qty, intent.get("verb"))
                    if item:
                        built.append(item)
                if built:
                    args[param.name] = built
        if clean_lines and not any(p.kind == "obj_array" for p in params):
            pid, qty = clean_lines[0]
            if len(texts) == 1:
                text = clip_text(pid, texts[0])
                if text:
                    args[texts[0].name] = text
            qty_params = [p for p in ints if _qty_int(p)] or ints[:1]
            if qty_params:
                repaired = _repair_value(qty_params[0], qty)
                if repaired is not None:
                    args[qty_params[0].name] = repaired
            verb = intent.get("verb")
            for param in enums:
                if verb in (param.enum or []):
                    args[param.name] = verb
                elif param.required and param.enum and len(param.enum) == 1:
                    args[param.name] = param.enum[0]
        return args
    return args


def _line_object(schema: dict[str, Any], pid: str, qty: Any, verb: Any) -> dict[str, Any] | None:
    props = schema.get("properties") if isinstance(schema, dict) else None
    if not isinstance(props, dict):
        return None
    item: dict[str, Any] = {}
    for name, raw in props.items():
        if not isinstance(raw, dict):
            continue
        param = Param(name, raw, name in (schema.get("required") or []))
        if param.kind == "text":
            text = clip_text(pid, param)
            if text:
                item[name] = text
        elif param.kind == "int":
            repaired = _repair_value(param, qty)
            if repaired is not None:
                item[name] = repaired
        elif param.kind == "enum" and param.enum:
            if verb in param.enum:
                item[name] = verb
            elif len(param.enum) == 1:
                item[name] = param.enum[0]
    required = schema.get("required") or []
    if any(key not in item for key in required):
        return None
    return item or None


def mentions_id(value: Any, seen: set[str]) -> bool:
    if isinstance(value, str):
        return value in seen
    if isinstance(value, dict):
        return any(mentions_id(item, seen) for item in value.values())
    if isinstance(value, list):
        return any(mentions_id(item, seen) for item in value)
    return False


def prepare_call(tool: Tool, model_args: Any, intent: dict[str, Any] | None, seen: set[str]) -> dict[str, Any] | None:
    """Merge model arguments with structural repair. Return None when the call would be invalid."""

    incoming = model_args if isinstance(model_args, dict) else {}
    if (intent or {}).get("op") == "add" and not mentions_id(incoming, seen):
        return None
    merged: dict[str, Any] = {}
    allow_extra = tool.additional is True
    for key, value in incoming.items():
        if key in tool.params or allow_extra:
            merged[key] = value
    structural = structural_args(tool, intent or {}, seen)
    for key, value in list(merged.items()):
        param = tool.params.get(key)
        if param is None:
            continue
        if not _acceptable(param, value, seen):
            if key in structural:
                merged[key] = structural[key]
            else:
                repaired = _repair_value(param, value)
                if repaired is None or (param is not None and not _acceptable(param, repaired, seen)):
                    merged.pop(key, None)
                else:
                    merged[key] = repaired
    for key, value in structural.items():
        # The model fills a field when it can. The plan supplies only what the model left out.
        if key not in tool.params:
            continue
        param = tool.params[key]
        current = merged.get(key)
        if current is not None and _acceptable(param, current, seen):
            continue
        merged[key] = value
    phrase, _switch, cursor, _group = search_layout(tool)
    intent_text = str((intent or {}).get("text") or "").strip()
    paging = bool((intent or {}).get("cursor"))
    if paging and phrase is not None and intent_text:
        merged[phrase.name] = " ".join(intent_text.split())
        if cursor is not None and (intent or {}).get("cursor"):
            merged[cursor.name] = (intent or {}).get("cursor")
    if (intent or {}).get("op") == "decline":
        mode = (intent or {}).get("mode")
        for param in tool.params.values():
            if param.kind == "enum" and mode in (param.enum or []):
                merged[param.name] = mode
    if (intent or {}).get("op") == "search" and phrase is not None:
        anchor = intent_text
        synonym = (intent or {}).get("synonym")
        synonym_text = synonym if isinstance(synonym, str) else ""
        current = merged.get(phrase.name)
        current_text = current.strip() if isinstance(current, str) else ""
        if anchor and (not current_text or not phrase_anchored(current_text, anchor, synonym_text)):
            fitted = bound_phrase(anchor, phrase) or " ".join(anchor.split())
            if fitted:
                merged[phrase.name] = fitted
    if (intent or {}).get("op") in ("ask", "decline", "buy"):
        for key, value in list(merged.items()):
            param = tool.params.get(key)
            if param is None or param.kind != "text" or not isinstance(value, str):
                continue
            cleaned = shopper_text(value)
            if not cleaned:
                cleaned = shopper_text(str((intent or {}).get("text") or "")) or "Which option should I use?"
            merged[key] = cleaned
    elif phrase is not None and phrase.name in incoming:
        model_text = str(incoming.get(phrase.name) or "").strip().lower()
        if model_text and intent_text and model_text != intent_text.lower():
            if cursor is not None and cursor.name not in incoming:
                merged.pop(cursor.name, None)
            for param in tool.params.values():
                if param.kind == "int" and param.name not in incoming and not _qty_int(param):
                    merged.pop(param.name, None)
    cleaned: dict[str, Any] = {}
    for key, value in merged.items():
        param = tool.params.get(key)
        if param is None:
            if allow_extra:
                cleaned[key] = value
            continue
        repaired = _repair_value(param, value)
        if repaired is None:
            continue
        if isinstance(repaired, str) and repaired.strip() == "":
            continue
        if isinstance(repaired, list) and not repaired:
            continue
        cleaned[key] = repaired
    if schema_problems(tool, cleaned):
        return None
    return cleaned


def _schema_fit(tool: Tool, args: dict[str, Any]) -> int:
    """How well a proposed object matches one listed tool's parameters."""

    if not isinstance(args, dict) or not args:
        return 0
    score = 0
    matched = 0
    for key, value in args.items():
        param = tool.params.get(key)
        if param is None:
            score -= 2
            continue
        if _acceptable(param, value, set()):
            score += 5
            matched += 1
            if param.required:
                score += 3
        else:
            score -= 1
    for param in tool.params.values():
        if param.required and param.name not in args:
            score -= 4
    if matched == 0:
        return 0
    return score


def best_listed_tool(args: Any, tools: list[Tool]) -> Tool | None:
    """Pick the listed tool whose schema best accepts args. Unknown names are not candidates."""

    incoming = args if isinstance(args, dict) else {}
    best: Tool | None = None
    best_score = 0
    for tool in tools:
        score = _schema_fit(tool, incoming)
        if score > best_score:
            best_score = score
            best = tool
    return best


def outbound_call(
    proposed_name: str | None,
    proposed_args: Any,
    tools: list[Tool],
    seen: set[str],
    intent: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]] | None:
    """Turn a model proposal into a call whose name is exactly one of `tools`.

    A name that is not in the episode list is dropped. Arguments are then
    matched to the listed tool with the closest parameter schema, or to the
    tool the planner already selected when that schema fits as well.
    """

    by_name = {tool.name: tool for tool in tools}
    incoming = proposed_args if isinstance(proposed_args, dict) else {}
    planned = None
    if intent is not None and isinstance(intent.get("tool"), str):
        planned = by_name.get(intent["tool"])
    if isinstance(proposed_name, str) and proposed_name in by_name:
        tool = by_name[proposed_name]
    else:
        matched = best_listed_tool(incoming, tools)
        planned_score = _schema_fit(planned, incoming) if planned is not None else 0
        matched_score = _schema_fit(matched, incoming) if matched is not None else 0
        if planned is not None and planned_score > 0 and planned_score >= matched_score:
            tool = planned
        elif matched is not None:
            tool = matched
        else:
            tool = planned
    if tool is None or tool.name not in by_name:
        return None
    prepared = prepare_call(tool, incoming, intent, seen)
    if prepared is None:
        return None
    if tool.name not in by_name:
        return None
    return tool.name, prepared


def content_words(text: str) -> list[str]:
    """Product words, without instructions, stock rules, or money wording."""

    found = []
    for word in _WORD.findall(str(text)):
        low = word.lower()
        if len(low) < 2 or low.isdigit() or low in _NOISE or low in _STORY_WORDS:
            continue
        found.append(low)
    return found


def short_phrase(text: str, limit: int = 5) -> str:
    return " ".join(content_words(text)[:limit])


def bound_phrase(text: str, param: Param | None) -> str:
    """A 2–5 word query kept well under the parameter's max length."""

    phrase = short_phrase(text, 5)
    if not phrase or param is None or not param.max_length:
        return phrase
    room = param.max_length
    if room > 24:
        room = min(room - 8, 36)
    if len(phrase) <= room:
        return phrase
    cut = phrase[:room].rsplit(" ", 1)[0].strip()
    return cut or phrase[:room].strip()


def find_budget(text: str) -> int | None:
    nums = []
    for raw in re.findall(r"\d+", str(text)):
        try:
            number = int(raw)
        except ValueError:
            continue
        if number >= 50:
            nums.append(number)
    return max(nums) if nums else None


def find_quantity(text: str) -> int:
    words = {word.lower() for word in _WORD.findall(str(text))}
    for word, qty in _QTY_WORDS.items():
        if word in words:
            return qty
    return 1


class Bound:
    """A numeric floor or cap. Comparison is numeric, never textual."""

    def __init__(self, kind: str, number: float, prop: str = "", strict: bool = False) -> None:
        self.kind = kind
        self.number = float(number)
        self.prop = prop
        self.strict = strict


_PRICE_WORDS = frozenset("price cost value amount fee budget spend".split())
_LIMIT_KEY = re.compile(r"\b([a-z][a-z0-9]*(?:_[a-z0-9]+)*)_(max|min)\b", re.I)
_MAX_MARK = re.compile(
    r"(?:<=|<|≤)|"
    r"\b(?:at most|no more than|up to|under|below|less than|maximum|"
    r"must not exceed|not over|not above|no higher than|nothing above)\b",
    re.I,
)
_MIN_MARK = re.compile(
    r"(?:>=|>|≥)|"
    r"\b(?:at least|no less than|no fewer than|minimum|or larger|or bigger|or more|or higher)\b",
    re.I,
)
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")
_TRAIT_RE = re.compile(
    r"\b(?:the\s+)?([A-Za-z][A-Za-z][A-Za-z ]{0,24}?)\s+"
    r"(?:has to be|must be|needs to be|equals|is)\s+"
    r"([A-Za-z0-9][^,.;\n]{0,40})",
    re.I,
)
_SKIP_PROPS = frozenset(
    """
    budget step steps message messages stock stocks instruction instructions
    procedure procedures rule rules total cap caps penny pennies cent cents
    substitute substitutes brief briefs checkout found matter matters
    """.split()
)


def first_number(text: str) -> float | None:
    match = _NUMBER_RE.search(str(text or "").replace(",", ""))
    if not match:
        return None
    try:
        number = float(match.group(0))
    except ValueError:
        return None
    return number


def bound_kind(value: str, prop: str = "") -> str | None:
    """max, min, or None. Symbols and max/min keys count."""

    text = " ".join(str(value or "").split())
    if first_number(text) is None and not _LIMIT_KEY.search(f"{prop} {text}"):
        return None
    prop_words = set(re.sub(r"[_\-]+", " ", str(prop).lower()).split())
    minimum = bool(_MIN_MARK.search(text)) or bool(prop_words & {"min", "minimum"})
    maximum = bool(_MAX_MARK.search(text)) or bool(prop_words & {"max", "maximum"})
    if maximum and not minimum:
        return "max"
    if minimum and not maximum:
        return "min"
    if maximum:
        return "max"
    return None


def _strict_max(text: str) -> bool:
    return bool(re.search(r"<(?!=)", text)) and not re.search(r"<=", text)


def _prop_bits(text: str) -> str:
    words = [
        word
        for word in content_words(text)
        if word not in _PROCESS_WORDS and word not in _SKIP_PROPS and word not in _PRICE_WORDS
    ]
    return " ".join(words[-3:])


def _process_window(text: str) -> bool:
    return bool(re.search(r"\b(?:messages?|steps?)\b", text, re.I))


_SPOKEN_KIND = {
    "at most": "max", "no more than": "max", "not more than": "max", "up to": "max", "maximum of": "max",
    "under": "max", "below": "max", "less than": "max", "or under": "max", "or less": "max",
    "or fewer": "max", "or below": "max", "or lower": "max", "or smaller": "max",
    "at least": "min", "no less than": "min", "not less than": "min", "no fewer than": "min",
    "minimum of": "min", "over": "min", "above": "min", "more than": "min", "or over": "min",
    "or more": "min", "or above": "min", "or higher": "min", "or larger": "min", "or bigger": "min",
}
_SPOKEN_STRICT = frozenset({"under", "below", "less than", "over", "above", "more than"})
_SPOKEN_BOUND_BEFORE = re.compile(
    r"\b(?P<op>at most|at least|no more than|not more than|no less than|not less than|no fewer than|up to|"
    r"maximum of|minimum of|less than|more than)\s+(?P<num>\d+(?:\.\d+)?)\b",
    re.I,
)
_SPOKEN_BOUND_AFTER = re.compile(
    r"\b(?P<num>\d+(?:\.\d+)?)\s*(?:[A-Za-z/%]{1,12}\s+)?"
    r"(?P<op>at\s+most|at\s+least|or\s+(?:under|less|fewer|below|lower|smaller|over|more|above|higher|larger|bigger))\b",
    re.I,
)
_PROP_CUT = re.compile(r"[,;]|\b(?:and|with|where|plus|that|having|has|which|whose|then|also)\b", re.I)


_MONEY_AFTER = re.compile(
    r"^\s*(?:%|percent|per\s*cent|usd|us\b|eur|gbp|cents?|pennies|penny|dollars?|pounds?|euros?|bucks|messages?|steps?|replies|turns)\b|^\s*%",
    re.I,
)
_TALK_PROPS = frozenset("whole lot total together come budget cost costing price pay spend tell see look looks like love part plain stragglers adrift gaps hold".split())


def _spoken_ok(raw: str, end: int, prop: str) -> bool:
    """A limit on a product trait, not on money, messages or steps."""

    if not prop or _MONEY_AFTER.search(raw[end : end + 24]):
        return False
    words = set(prop.lower().split())
    return not (words & _TALK_PROPS) and not (words & _PROCESS_WORDS)


def _prop_before(raw: str, start: int) -> str:
    """The property words just before a spoken limit."""

    window = raw[max(0, start - 48) : start]
    window = re.sub(r"(?:\b(?:is|are|of|to be|be|should|must|needs?|has to|the|a|an)|[:=])\s*$", " ", window.strip(), flags=re.I)
    window = _PROP_CUT.split(window)[-1]
    return window.strip()


def parse_bounds(text: str) -> list[Bound]:
    """Numeric caps and floors, including symbols, phrases, and *_max/*_min keys."""

    raw = str(text or "")
    found: list[Bound] = []
    seen: set[tuple[str, float, str, bool]] = set()

    def add(kind: str, number: float, prop: str, strict: bool = False) -> None:
        window = prop
        if _process_window(window):
            return
        price_word = bool(tokens(window) & _PRICE_WORDS) or bool(re.search(r"[$£€]", window))
        prop_clean = "" if price_word else _prop_bits(window)
        key = (kind, round(float(number), 4), prop_clean, strict)
        if key in seen:
            return
        seen.add(key)
        found.append(Bound(kind, float(number), prop_clean, strict))

    for match in _LIMIT_KEY.finditer(raw):
        tail = raw[match.end() : match.end() + 24]
        number = first_number(tail)
        if number is None:
            continue
        kind = "max" if match.group(2).lower() == "max" else "min"
        add(kind, number, match.group(1).replace("_", " "))

    for match in re.finditer(
        r"(?P<prop>[A-Za-z][A-Za-z]{0,24})?\s*(?P<op><=|>=|≤|≥|<|>)\s*(?P<num>\d+(?:\.\d+)?)",
        raw,
    ):
        number = float(match.group("num"))
        op = match.group("op")
        prop = (match.group("prop") or "").strip()
        if op in ("<", "<="):
            add("max", number, prop, strict=(op == "<"))
        else:
            add("min", number, prop, strict=(op == ">"))

    for match in re.finditer(
        r"\b(?:must not exceed|not over|not above|no higher than|nothing above)\s*[$£€]?\s*(\d+(?:\.\d+)?)",
        raw,
        re.I,
    ):
        prop = raw[max(0, match.start() - 32) : match.start()]
        add("max", float(match.group(1)), prop or "price")

    for match in re.finditer(
        r"(\d+(?:\.\d+)?)\s*(?:[A-Za-z]{1,16}\s+)?or\s+(?:larger|bigger|more|higher)\b",
        raw,
        re.I,
    ):
        add("min", float(match.group(1)), raw[max(0, match.start() - 32) : match.start()])

    for match in _SPOKEN_BOUND_BEFORE.finditer(raw):
        if not _spoken_ok(raw, match.end(), _prop_before(raw, match.start())):
            continue
        word = match.group("op").lower()
        add(_SPOKEN_KIND[word], float(match.group("num")), _prop_before(raw, match.start()), strict=word in _SPOKEN_STRICT)

    for match in _SPOKEN_BOUND_AFTER.finditer(raw):
        if not _spoken_ok(raw, match.start("num") + len(match.group("num")), _prop_before(raw, match.start())):
            continue
        word = " ".join(match.group("op").lower().split())
        add(_SPOKEN_KIND[word], float(match.group("num")), _prop_before(raw, match.start()), strict=word in _SPOKEN_STRICT)

    for match in re.finditer(
        r"(?:[$£€]\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:dollars?|pennies|cents?))\b",
        raw,
        re.I,
    ):
        number = float(match.group(1) or match.group(2))
        window = raw[max(0, match.start() - 40) : match.end() + 16]
        if re.search(r"\b(?:under|below|at most|no more than|up to|not over|must not exceed)\b", window, re.I):
            add("max", number, "price", strict=bool(re.search(r"\b(?:under|below)\b", window, re.I)) and "<=" not in window)

    return found


_CHOICE_LEAD = re.compile(
    r"\b(?:pick|choose|select|have|make|want|get|set|go\s+for)\s+(?:the\s+|a\s+|an\s+)?([A-Za-z][A-Za-z ]{2,28}?)\s+(?:from|as|to\s+be|be)\s+([^,.;\n]{3,48})",
    re.I,
)
_CHOICE_EITHER = re.compile(r"(?:^|[,;.]\s*|\band\s+|\bwith\s+|\bthe\s+)([A-Za-z][A-Za-z ]{1,28}?)\s+(?:is\s+|be\s+)?either\s+([^,.;\n]{3,48})", re.I)
_CHOICE_TAIL = re.compile(r"\s+(?:only|one\s+or|pls|please|thanks|thx|will\s+do|is\s+fine)\b.*$", re.I)


def choice_traits(text: str) -> list[str]:
    """'pick X from A or B' and 'X either A or B' as property: value pairs."""

    found: list[str] = []
    raw = str(text or "")
    for pattern in (_CHOICE_LEAD, _CHOICE_EITHER):
        for match in pattern.finditer(raw):
            prop = " ".join(match.group(1).split())
            value = _CHOICE_TAIL.sub("", " ".join(match.group(2).split()))
            if not re.search(r"\bor\b", value, re.I) and pattern is _CHOICE_EITHER:
                continue
            words = [w.lower() for w in prop.split()]
            while words and words[0] in ("it's", "its", "that", "which", "on", "of", "in", "and", "with", "then"):
                words.pop(0)
            if not words or len(words) > 4 or any(w in _SKIP_PROPS or w in _NOISE or w in _CHATTER for w in words):
                continue
            item = f"{' '.join(words)}: {value}"
            if item not in found:
                found.append(item)
    return found


def parse_traits(text: str) -> list[str]:
    """Short 'property is value' requirements. Process sentences contribute none."""

    found: list[str] = choice_traits(text)
    for prop, value in _TRAIT_RE.findall(str(text or "")):
        prop_name = " ".join(prop.split())
        prop_value = " ".join(value.split())
        if not prop_name or not prop_value or len(prop_value) > 40:
            continue
        if prop_name.lower() in _SKIP_PROPS or prop_name.lower() in _NOISE:
            continue
        if bound_kind(prop_value, prop_name):
            continue
        if first_number(prop_value) is not None and not re.search(r"[A-Za-z]", prop_value):
            continue
        item = f"{prop_name}: {prop_value}"
        if item not in found:
            found.append(item)
    return found


def split_constraint(text: str) -> tuple[str, str]:
    prop, _, value = str(text or "").partition(":")
    return prop.strip(), value.strip()


def recover_cut_json(text: str) -> dict[str, Any] | None:
    """A product phrase from a reply cut off before the object closed."""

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
    return {"item": name, "attributes": [], "quantity": 1}


def record_says_unbuyable(node: Any, depth: int = 0) -> bool:
    """True when an availability field is false, zero, or an empty marker."""

    if depth > 3 or not isinstance(node, dict):
        return False
    for key, value in node.items():
        if isinstance(value, dict):
            if record_says_unbuyable(value, depth + 1):
                return True
            continue
        if not isinstance(key, str):
            continue
        if not re.search(r"stock|avail|on_?hand|orderable|purchasable|sellable|inventory", key, re.I):
            bits = set(re.sub(r"([a-z])([A-Z])", r"\1 \2", key).replace("_", " ").lower().split())
            if bits & _FLAG_NAMES and (
                value is False or (isinstance(value, str) and value.strip().lower() in {"false", "no", "n"})
            ):
                return True
            continue
        if value is False:
            return True
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value <= 0:
            return True
        if isinstance(value, str) and value.strip().lower() in {"false", "no", "0", "none", "n"}:
            return True
    return False


def row_has_flag(node: Any, depth: int = 0) -> bool:
    """True when a record carries a field of its own that says whether it can be bought."""

    if depth > 3 or not isinstance(node, dict):
        return False
    for key, value in node.items():
        if isinstance(value, dict):
            if row_has_flag(value, depth + 1):
                return True
            continue
        if not isinstance(key, str) or isinstance(value, list):
            continue
        if isinstance(value, str) and value.strip().lower() not in {"true", "false", "yes", "no"}:
            continue
        bits = set(re.sub(r"([a-z])([A-Z])", r"\1 \2", key).replace("_", " ").lower().split())
        if re.search(r"stock|avail|on_?hand|orderable|purchasable|sellable|inventory", key, re.I) or bits & _FLAG_NAMES:
            return True
    return False


def row_title_key(row: dict[str, Any]) -> str:
    """The listing's own title, squashed, so a twin with the same title can be found."""

    best = ""
    for key, value in row.items():
        if not isinstance(key, str) or not isinstance(value, str) or len(value) < 14 or len(value) > 200:
            continue
        low = key.lower()
        if "seller" in low or "desc" in low or not re.search(r"head|title|name|line|label", low):
            continue
        if len(value) > len(best):
            best = value
    squashed = _squash(best)
    return squashed if len(squashed) >= 12 else ""


def looks_unbuyable(text: str) -> bool:
    blob = text or ""
    if re.search(r"\b(?:out of stock|sold out|unavailable|not available)\b", blob, re.I):
        return True
    return bool(
        re.search(
            r"\b(?:in[_\s-]?stock|available|orderable|purchasable|sellable)\b\W{0,12}\b(?:false|no|0|n)\b",
            blob,
            re.I,
        )
    )


def row_price(pairs: list[tuple[str, float]]) -> float | None:
    """Prefer a price-like field. A year or a tiny count is not the price."""

    if not pairs:
        return None
    named = [value for key, value in pairs if tokens(key) & _PRICE_WORDS]
    if named:
        return named[0]
    rest = [value for key, value in pairs if not (1900 <= value <= 2100)]
    if not rest:
        rest = [value for _, value in pairs]
    return max(rest) if rest else None


def bound_status(prod: "Product", bound: Bound) -> str:
    """yes, no, or unsure. Missing evidence stays unsure."""

    prop_words = {word for word in bound.prop.split() if word}
    price_like = not prop_words and bound.kind == "max"
    found: list[float] = []
    if not prop_words and bound.kind == "min":
        found = [value for key, value in prod.numbers.items() if not (tokens(key) & _PRICE_WORDS)]
        if not found:
            return "unsure"
    if price_like and prod.price is not None:
        found.append(float(prod.price))
    if prop_words:
        for key, value in prod.numbers.items():
            key_words = set(re.sub(r"[_\-]+", " ", key.lower()).split())
            if prop_words & key_words or prop_words <= key_words or key_words <= prop_words:
                found.append(value)
        if not found:
            blob = " ".join(prod.texts)
            for word in prop_words:
                for match in re.finditer(rf"\b{re.escape(word)}\b.{{0,24}}?(\d+(?:\.\d+)?)", blob, re.I):
                    found.append(float(match.group(1)))
    if not found and price_like:
        for key, value in prod.numbers.items():
            if tokens(key) & _PRICE_WORDS:
                found.append(value)
    if not found:
        return "unsure"
    if bound.kind == "min":
        return "yes" if any(item + 1e-9 >= bound.number for item in found) else "no"
    if bound.strict:
        return "yes" if any(item < bound.number - 1e-9 for item in found) else "no"
    return "yes" if any(item <= bound.number + 1e-9 for item in found) else "no"


def text_requirement_status(prod: "Product", requirement: str) -> str:
    """yes when the value is shown, no when a matching field contradicts it, else unsure."""

    prop, value = split_constraint(requirement)
    target = value if ":" in requirement else requirement
    words = [word for word in content_words(target) if word not in _PROCESS_WORDS]
    if not words:
        return "yes"
    blob = set(prod.tokens)
    prop_words = {word for word in content_words(prop) if word not in _PROCESS_WORDS} if ":" in requirement else set()
    if prop_words:
        # A field of the listing that carries this property decides it. Free text does not.
        for key, raw in list(prod.nested.items()) + list(prod.shorts.items()):
            key_words = set(content_words(re.sub(r"[_\-]+", " ", key)))
            if not key_words or not (key_words <= prop_words or prop_words <= key_words):
                continue
            if not isinstance(raw, str) or _nullish(raw):
                continue
            field_words = set(content_words(raw))
            if all(same_word(word, field_words) for word in words):
                return "yes"
            return "no"
    if all(same_word(word, blob) for word in words):
        return "yes"
    return "unsure"


_CHATTER = frozenset(
    "i we it its my our me you your there here that this these those if so am are was were be been "
    "what where who when how why will would could can may might do does did have has had".split()
)


def _plain_trait(text: str) -> str:
    """A property name and value, cut at the first punctuation. Chatter gives an empty string."""

    prop, _, value = str(text or "").partition(":")
    value = re.split(r"[?!.,;]", value)[0]
    prop_words = [word.lower() for word in _WORD.findall(prop)]
    value_words = [word.lower() for word in _WORD.findall(value)]
    prop_words = [word for word in prop_words if word not in ("where", "the", "a", "an", "and")]
    if not prop_words or not value_words:
        return ""
    if len(prop_words) > 4 or len(value_words) > 4:
        return ""
    if any(word in _CHATTER for word in prop_words) or value_words[0] in _CHATTER:
        return ""
    if bound_kind(" ".join(value_words), " ".join(prop_words)):
        return ""
    return " ".join(prop_words) + ": " + " ".join(value_words)


_FLAG_VALUES = frozenset("yes no true false none nil n/a na null".split())
_DISCLAIM = re.compile(
    r"\b(?:any|anything|whatever|whichever|either|matter|matters|care|cares|fine|flexible|"
    r"not|no|without|except|avoid|never|rather|instead|than)\b"
)


def _disclaimed(spoken: list[str], start: int, stop: int) -> bool:
    """True when the words around a mention say the shopper does not insist on it."""

    return bool(_DISCLAIM.search(" ".join(spoken[max(0, start - 4) : stop + 3])))


def _key_windows(spoken: list[str], words: list[str]) -> list[tuple[int, int]]:
    """Start and width of each place the request says a field name, allowing a few words in between."""

    span = len(words)
    exact = [(i, span) for i in range(len(spoken) - span + 1) if spoken[i : i + span] == words]
    if exact or span < 2:
        return exact
    need = span if span <= 2 else span - 1
    found: list[tuple[int, int]] = []
    last = -10
    for i, word in enumerate(spoken):
        if word not in words or i - last < span + 4:
            continue
        window = spoken[i : i + span + 4]
        present = {w for w in words if w in window}
        if len(present) >= need and len(present) >= 2:
            end = max(j for j, w in enumerate(window) if w in words)
            found.append((i, end + 1))
            last = i
    return found


def field_clash(prod: "Product", request: str) -> bool:
    """True when the request names a listing field and the listing holds another value for it."""

    if not (prod.nested or prod.shorts) or not request:
        return False
    spoken = [word.lower() for word in _WORD.findall(request)]
    heard = set(spoken)
    pairs = [(key, raw, True) for key, raw in prod.nested.items()]
    label = max((value for value in prod.shorts.values() if isinstance(value, str)), key=len, default="")
    pairs += [(key, raw, False) for key, raw in prod.shorts.items() if key not in prod.nested and raw != label]
    for key, raw, nested in pairs:
        if not isinstance(raw, str) or _nullish(raw):
            continue
        words = [word.lower() for word in _WORD.findall(re.sub(r"[_\-]+", " ", key))]
        if not words or (len(words) == 1 and (len(words[0]) < 4 or words[0] in _NOISE)):
            continue
        alias = False
        spans = _key_windows(spoken, words)
        if not spans and len(words) >= 2:
            short = "".join(w[0] for w in words)
            if 2 <= len(short) <= 4 and short not in _NOISE:
                spans = _key_windows(spoken, [short])
                if spans:
                    words = [short]
                    alias = True
        at = [i for i, _ in spans]
        if not at:
            continue
        span = max(width for _, width in spans) if spans else len(words)
        value = [word.lower() for word in _WORD.findall(raw)]
        if not value or raw.strip().lower() in _FLAG_VALUES:
            continue
        if any(char.isdigit() for char in raw):
            # A number or a numeric range held by the listing against another number spoken next to the field name.
            held = set(re.findall(r"\d+(?:\.\d+)?", raw))
            span_raw = _RANGE_VALUE.match(raw)
            if span_raw:
                low_end, high_end = sorted((float(span_raw.group(1)), float(span_raw.group(2))))
            elif len(held) == 1 and not re.search(r"[-–~]|\bto\b", raw):
                low_end = high_end = float(next(iter(held)))
            else:
                held = set()
            decided = False
            if held:
                for i in at:
                    window = " ".join(spoken[max(0, i - 5) : i + span + 5])
                    if re.search(r"\b(?:least|most|better|more|less|under|over|above|below|upto|max|min|up|plus|minimum|maximum)\b", window):
                        continue
                    said = {float(n) for n in re.findall(r"\d+(?:\.\d+)?", window)}
                    if said:
                        decided = True
                        if not any(low_end - 1e-9 <= n <= high_end + 1e-9 for n in said):
                            return True
            if decided:
                continue
            letters = [w for w in value if w.isalpha() and len(w) >= 4 and w not in _FUNCTION_WORDS]
            if alias and not letters and not decided:
                said_words = _said_beside(request, words, True)
                if said_words and not any(_disclaimed(spoken, i, i + span) for i in at):
                    if all(w.isalpha() and not same_word(w, set(value)) for w in said_words[0]):
                        return True
                continue
            if not letters or any(same_word(w, heard) for w in letters):
                continue
            said_words = _said_beside(request, words, alias)
            if said_words and not any(_disclaimed(spoken, i, i + span) for i in at):
                if not all(same_word(w, set(value)) for w in said_words[0]):
                    return True
            continue
        if nested and raw.strip().lower() not in _NULL_VALUES and any(_wants_none(spoken, i, span) for i in at):
            return True
        if any(_disclaimed(spoken, i, i + span) for i in at):
            continue
        if not nested and not any(_names_a_value(spoken, i, span) for i in at):
            continue
        if re.search(r"[,;/]", raw):
            items = [part for part in re.split(r"[,;/]", raw) if part.strip()]
            if any(
                all(same_word(w.lower(), heard) for w in _WORD.findall(part) if w.lower() not in _FUNCTION_WORDS)
                for part in items
            ):
                continue
        if not all(same_word(word, heard) for word in value if word not in _FUNCTION_WORDS):
            said_words = _said_beside(request, words, alias)
            if said_words and any(all(same_word(w, set(value)) for w in found) for found in said_words):
                continue
            return True
    return False


def _wants_none(spoken: list[str], start: int, span: int) -> bool:
    """True when the shopper says the field must be empty: no, none, nil or without right at its name."""

    before = " ".join(spoken[max(0, start - 2) : start])
    after = " ".join(spoken[start + span : start + span + 4])
    around = " ".join(spoken[max(0, start - 4) : start + span + 5])
    if re.search(r"\b(?:preference|prefer|matter|matters|care|fussed|mind|any|either|whatever|rather)\b", around):
        return False
    return bool(re.search(r"\b(?:no|without|zero)$", before) or re.search(r"^(?:\w+\s+)?(?:nil|none|zero)\b", after))


_RANGE_VALUE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*[a-z]*\s*(?:~|-|–|to)\s*(\d+(?:\.\d+)?)\s*[a-z]*\s*$", re.I)


def _said_beside(request: str, words: list[str], before: bool = False) -> list[list[str]]:
    """Content words the shopper put right after a field name, one list per place it is said."""

    found: list[list[str]] = []
    for clause in re.split(r"[,.;:!?\n()]+", str(request or "").lower()):
        bits = _WORD.findall(clause)
        if not bits:
            continue
        present = [w for w in words if same_word(w, set(bits))]
        if not present or len(present) < max(1, len(words) - 1):
            continue
        marks = [i for i, bit in enumerate(bits) if same_word(present[-1], {bit})]
        if not marks:
            continue
        for i in marks:
            after = [
                bit
                for bit in bits[i + 1 : i + 6]
                if bit not in _NOISE and bit not in _POLITE and bit not in _CHATTER and bit not in _STORY_WORDS and len(bit) > 1
            ][:3]
            if before:
                after = [
                    bit
                    for bit in bits[max(0, i - 3) : i]
                    if bit not in _NOISE and bit not in _POLITE and bit not in _CHATTER and bit not in _STORY_WORDS and len(bit) > 1
                ][-2:] + after
            if after:
                found.append(after)
    return found


def _names_a_value(spoken: list[str], start: int, span: int) -> bool:
    """True when a content word stands right next to a field name, as a value would."""

    near = spoken[max(0, start - 2) : start] + spoken[start + span : start + span + 2]
    return any(word not in _NOISE and word not in _POLITE and word not in _CHATTER and len(word) > 1 for word in near)


_GENERIC_KEY = frozenset("type kind model name value style option options info class level".split())
_SUBSTITUTE_RE = re.compile(
    r"\b(?:not|never|no|without|don'?t|dont|nor)\b[^.!?\n]{0,40}?\b(?:substitut|alternativ|replacement|suggest|propos|offer|instead|stand-?in)\w*"
)
_NOTHING_RE = re.compile(r"\b(?:nothing|none|no\s+(?:match|listing|result)\w*)\b")
_REPORT_RE = re.compile(r"\b(?:say|tell|state|report|inform|plainly)\b|let\s+me\s+know")
_FLAG_NAMES = frozenset("ready buyable live enabled purchasable active".split())


def strict_request(text: str) -> bool:
    """True when the request asks for a plain refusal, never a stand-in, if nothing fits."""

    for sentence in _sentence_parts(text):
        low = " ".join(sentence.lower().split())
        if _SUBSTITUTE_RE.search(low):
            return True
        if _NOTHING_RE.search(low) and _REPORT_RE.search(low):
            return True
    return False


def field_pairs(prod: "Product") -> list[tuple[str, str]]:
    """Short named values of a listing, long free text left out."""

    found: list[tuple[str, str]] = []
    for source in (prod.nested, prod.shorts):
        for key, raw in source.items():
            if not isinstance(raw, str) or not raw.strip() or _nullish(raw) or len(raw) > 160:
                continue
            if _ID_FIND.search(raw):
                continue
            found.append((str(key), raw))
    return found


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


_KIN_GROUPS = (
    frozenset({"cpu", "processor", "chipset"}),
    frozenset({"color", "colour", "finish", "shade"}),
)
_CONDITION_WORDS = (
    ("refurbished", re.compile(r"\b(?:refurbished|refurb|renewed|reconditioned)\b")),
    ("used", re.compile(r"\b(?:used|second\s*hand|2nd\s*hand|pre[\s-]?owned)\b")),
    ("new", re.compile(r"\b(?:new|brand\s*new|brandnew|unused|sealed)\b")),
)


def condition_bucket(text: str) -> str | None:
    low = " ".join(str(text or "").lower().split())
    for name, pattern in _CONDITION_WORDS:
        if pattern.search(low):
            return name
    return None



def _kin_words(words: set[str]) -> set[str]:
    """The spoken words plus the field names that mean the same part."""

    out = set(words)
    for group in _KIN_GROUPS:
        if any(same_word(w, group) for w in words):
            out |= group
    return out


def claim_state(prod: "Product", claim: str, noun: set[str], populated: set[str] | None = None) -> str:
    """yes, no, or unsure for one stated trait, read from the named fields of the listing.

    A field whose name is said in the trait decides it. Without such a field the
    short values of the listing must hold every other word."""

    has_prop = ":" in claim
    prop, value = split_constraint(claim)
    say = [w for w in content_words(f"{prop} {value}" if has_prop else claim) if w not in _PROCESS_WORDS]
    if not say:
        return "yes"
    sayset = _kin_words(set(say))
    either = bool(re.search(r"\bor\b", claim, re.I))
    named = False
    pairs = field_pairs(prod)
    for key, raw in pairs:
        key_words = [
            w for w in content_words(re.sub(r"[_\-]+", " ", key)) if w not in _GENERIC_KEY and w not in noun
        ]
        if not key_words or not all(same_word(w, sayset) for w in key_words):
            continue
        rest = [w for w in say if not same_word(w, set(key_words)) and w not in noun and w not in _GENERIC_KEY]
        if has_prop:
            spoken_value = [w for w in content_words(value) if w not in _PROCESS_WORDS and w not in noun and w not in _GENERIC_KEY]
            if spoken_value:
                rest = spoken_value
        if not rest:
            continue
        named = True
        have = tokens(raw)
        flat = _squash(raw)
        hits = [same_word(w, have) or _squash(w) in flat for w in rest]
        if (any(hits) if either else all(hits)):
            return "yes"
    if named:
        return "no"
    if has_prop:
        prop_set = {w for w in content_words(re.sub(r"[_\-]+", " ", prop)) if w not in noun and w not in _GENERIC_KEY}
        for key in getattr(prod, "nulls", ()):
            if populated is not None and key not in populated:
                continue
            key_words = [w for w in content_words(re.sub(r"[_\-]+", " ", key)) if w not in _GENERIC_KEY and w not in noun]
            if key_words and all(same_word(w, prop_set) for w in key_words):
                return "no"
    wanted = condition_bucket(" ".join(say)) if len(say) <= 2 else None
    if wanted:
        for key, raw in pairs:
            if re.sub(r"[_\-]+", " ", key).lower().strip() == "condition":
                have_bucket = condition_bucket(raw)
                if have_bucket:
                    return "yes" if have_bucket == wanted else "no"
    blob: set[str] = set()
    flat = ""
    for _key, raw in pairs:
        blob |= tokens(raw)
        flat += _squash(raw) + " "
    need = [w for w in say if w not in noun and w not in _GENERIC_KEY]
    if need:
        hits = [same_word(w, blob) or _squash(w) in flat for w in need]
        if (any(hits) if either else all(hits)):
            return "yes"
    return "unsure"


def claim_named(prod: "Product", claim: str, noun: set[str]) -> bool:
    """True when some named field of the listing is the one the trait speaks about."""

    sayset = _kin_words({w for w in content_words(claim.replace(":", " ")) if w not in _PROCESS_WORDS})
    for key, _raw in field_pairs(prod):
        key_words = [
            w for w in content_words(re.sub(r"[_\-]+", " ", key)) if w not in _GENERIC_KEY and w not in noun
        ]
        if key_words and all(same_word(w, sayset) for w in key_words):
            return True
    return False


def listing_fields(prod: "Product") -> list[tuple[str, str]]:
    """Short text fields of a listing as (name, value) pairs."""

    found: list[tuple[str, str]] = []
    for source in (prod.nested, prod.shorts):
        for key, raw in source.items():
            if isinstance(raw, str) and raw.strip() and len(raw) <= 60 and not _ID_FIND.search(raw):
                found.append((str(key), raw))
    return found


def _plain_value(raw: str) -> list[str]:
    """Content words of a short field value. Empty for a null, a flag or a long text."""

    low = " ".join(raw.lower().split())
    if not low or _nullish(low) or low in _FLAG_VALUES:
        return []
    bits = [bit for bit in _TOKEN.findall(low) if bit not in _FUNCTION_WORDS]
    if not bits or len(bits) > 3 or all(bit.isdigit() for bit in bits):
        return []
    return bits


def named_slots(request: str, pool: list["Product"], core: str | None) -> dict[str, list[list[str]]]:
    """Fields of the catalog that hold different values across listings, with the values the request spells out."""

    spoken = [word.lower() for word in _WORD.findall(request or "")]
    heard = set(spoken)
    if not heard:
        return {}
    seen: dict[str, dict[str, list[str]]] = {}
    for prod in pool:
        for key, raw in listing_fields(prod):
            bits = _plain_value(raw)
            if not bits:
                continue
            value = " ".join(bits)
            seen.setdefault(key, {})[value] = bits
    named: dict[str, list[list[str]]] = {}
    for key, values in seen.items():
        if len(values) < 2:
            continue
        if core and any(same_word(core, set(bits)) for bits in values.values()):
            continue
        for bits in values.values():
            if not all(same_word(bit, heard) for bit in bits):
                continue
            at = [i for i, word in enumerate(spoken) if word == bits[0] or same_word(bits[0], {word})]
            if not at or any(_disclaimed(spoken, i, i + len(bits)) for i in at):
                continue
            named.setdefault(key, []).append(bits)
    return named


def slot_clash(prod: "Product", named: dict[str, list[list[str]]], request: str) -> bool:
    """True when a field the request spells out a value for holds another value in this listing."""

    if not named:
        return False
    heard = set(word.lower() for word in _WORD.findall(request or ""))
    for key, raw in listing_fields(prod):
        wanted = named.get(key)
        if not wanted:
            continue
        bits = _plain_value(raw)
        if not bits:
            continue
        have = set(bits)
        if any(all(same_word(bit, have) for bit in want) for want in wanted):
            continue
        if any(same_word(bit, heard) for bit in bits):
            continue
        return True
    return False


_INCIDENTAL = frozenset(
    "for with fits fit compatible works work using use instead like than without not no includes include plus".split()
)


def names_the_kind(prod: "Product", core: str, exempt: set[str] | None = None) -> bool:
    """True when some text of the listing names the item as the thing itself, not as a companion."""

    for text in prod.texts:
        spoken = [word.lower() for word in _WORD.findall(text)]
        for i, word in enumerate(spoken):
            if not same_word(core, {word}):
                continue
            links = [prev for prev in spoken[max(0, i - 3) : i] if prev in _INCIDENTAL]
            if not links or all(prev in (exempt or ()) for prev in links):
                return True
    return False


_SOLD_RE = re.compile(r"\b(?:sold\s+out|out\s+of\s+stock|unavailable|no\s+longer\s+available|not\s+available)\b", re.I)
_NEGATED_RE = re.compile(r"\b(?:not|never|no\s+longer|isn't|aren't|wasn't|without)\s+(?:yet\s+|currently\s+)?$", re.I)
_NOTED_PRICE = re.compile(
    r"\b(?:now|currently|repriced|costs?|priced(?:\s+at)?|price\s+(?:is|now|of))\b\D{0,12}(\d[\d,]*(?:\.\d+)?)",
    re.I,
)


def notes_say_sold_out(prod: "Product") -> bool:
    """True when any text of the listing says it cannot be bought, unless that is negated."""

    for text in prod.texts:
        for match in _SOLD_RE.finditer(text):
            if _NEGATED_RE.search(text[max(0, match.start() - 14) : match.start()]):
                continue
            return True
    return False


def usable_must(text: str) -> bool:
    """A short product requirement. A process sentence is not one."""

    if bound_kind(text):
        return False
    words = [word for word in content_words(text) if word not in _PROCESS_WORDS and word not in _SKIP_PROPS]
    return 0 < len(words) <= 4


def requirement_grounded(text: str, request: str) -> bool:
    """True when the constraint's words were written in the shopper request."""

    _prop, value = split_constraint(text)
    target = value if ":" in str(text) else text
    words = [
        word
        for word in content_words(target)
        if word not in _PROCESS_WORDS and word not in _SKIP_PROPS
    ]
    if not words:
        return False
    blob = tokens(request)
    return all(same_word(word, blob) for word in words)


def product_noun(text: str) -> str:
    words = [word for word in content_words(text) if word not in _PROCESS_WORDS]
    return words[-1] if words else ""


def phrase_anchored(phrase: str, anchor: str, synonym: str | None = None, category: str = "") -> bool:
    """A later query keeps the product noun, unless it is the one supplied alternate or the broader category word."""

    noun = product_noun(anchor)
    if not noun:
        return bool(content_words(phrase))
    alt = " ".join(content_words(synonym or ""))
    spoken = " ".join(content_words(phrase))
    if alt and spoken == alt:
        return True
    wider = " ".join(content_words(category or "")) or category_of(noun)
    if wider and spoken == wider:
        return True
    return same_word(noun, tokens(phrase))


def enough_stock(prod: "Product", qty: int) -> bool:
    if prod.stock is False:
        return False
    for key, value in prod.numbers.items():
        if re.search(r"stock|avail|onhand", str(key), re.I) and float(value) + 1e-9 < qty:
            return False
    return True


def product_name(prod: "Product") -> str:
    """The row's own product name, never an aisle or department label."""

    if isinstance(prod.name, str) and prod.name.strip():
        return prod.name.strip()[:200]
    best = ""
    for key, value in prod.shorts.items():
        if not isinstance(value, str) or len(value) < 3:
            continue
        low = plain_key(key).lower()
        if re.search(r"aisle|categor|department|shelf|dept|group", low):
            continue
        if re.search(r"head|title|name|line|label", low) or len(value) > len(best):
            if len(value) > len(best):
                best = value
    return best[:200]


def product_aisle(prod: "Product") -> str:
    """Aisle or department text on the row, if any."""

    if isinstance(prod.aisle, str) and prod.aisle.strip():
        return prod.aisle.strip()[:80]
    for source in (prod.nested, prod.shorts):
        for key, value in source.items():
            if not isinstance(value, str) or not value.strip():
                continue
            low = plain_key(key).lower()
            if re.search(r"aisle|categor|department|shelf|dept|group", low):
                return value.strip()[:80]
    return ""


def sanitize_musts(musts: list[str], request: str, limit: int = 3) -> list[str]:
    """At most a few short need phrases taken from the request. Drop story wording."""

    heard = tokens(request or "")
    out: list[str] = []
    for raw in musts:
        if not isinstance(raw, str) or not raw.strip():
            continue
        prop, value = split_constraint(raw)
        # Prefer the value side of a named need; slot names alone are not needs.
        target = value if ":" in str(raw) and value else raw
        words = []
        for word in _WORD.findall(str(target).lower()):
            if word.isdigit():
                words.append(word)
                continue
            if (
                len(word) >= 2
                and word not in _PROCESS_WORDS
                and word not in _STORY_WORDS
                and word not in _NOISE
                and word not in _ATTR_SLOT_WORDS
            ):
                words.append(word)
            if len(words) >= 4:
                break
        if not words:
            continue
        if not any(same_word(word, heard) for word in words):
            continue
        phrase = " ".join(words)
        if len(phrase) > 40:
            continue
        if phrase not in out:
            out.append(phrase)
        if len(out) >= limit:
            break
    return out


def sane_option_value(value: str) -> bool:
    """True for a shopper-visible value: real words, not a lone letter or bare number."""

    text = str(value or "").strip()
    if len(text) < 3:
        return False
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        return False
    if re.fullmatch(r"[A-Za-z]", text):
        return False
    words = content_words(text)
    return bool(words)


def category_tokens(line: "Line", request: str = "") -> set[str]:
    """Words that name the requested aisle or category for a line."""

    parts = [str(getattr(line, "category", "") or "")]
    parts.extend(content_words(line.label)[:2])
    found = {
        word
        for word in content_words(" ".join(parts))
        if word not in _PROCESS_WORDS and word not in _NOISE and len(word) >= 3
    }
    if found:
        return found
    extras = [
        word
        for word in content_words(request or "")
        if word not in _PROCESS_WORDS and word not in _NOISE and len(word) >= 3
    ][:3]
    return set(extras)


def aisle_covers(prod: "Product", line: "Line", request: str = "") -> bool:
    """True when the row's aisle covers the request's category words."""

    aisle = product_aisle(prod)
    if not aisle:
        return False
    need = category_tokens(line, request)
    if not need:
        return False
    shown = tokens(aisle)
    return any(same_word(word, shown) for word in need)


def aisle_audience_veto(prod: "Product", request: str) -> bool:
    """True when the aisle adds an audience or age-group word the request never used."""

    aisle = product_aisle(prod)
    if not aisle:
        return False
    heard = tokens(request or "")
    for word in tokens(aisle) & _AUDIENCE_WORDS:
        if not same_word(word, heard):
            return True
    return False


def needs_positively_shown(prod: "Product", line: "Line") -> bool:
    """True when every stated need is affirmatively present on the row."""

    musts = list(line.hard_musts or line.musts or [])
    if not musts and not line.bounds:
        return True
    for must in musts:
        if bound_kind(must):
            continue
        if text_requirement_status(prod, must) != "yes":
            return False
    for bound in line.bounds:
        if bound_status(prod, bound) != "yes":
            return False
    return True


def name_overlap(prod: "Product", line: "Line") -> int:
    """How many content words of the line's label appear in the product name."""

    name = tokens(product_name(prod) or " ".join(prod.shorts.values()))
    bits = [w for w in content_words(line.label) + content_words(line.base_query or "") if w not in _PROCESS_WORDS]
    return sum(1 for word in bits if same_word(word, name))


def compact_row(
    prod: "Product",
    *,
    needs: list[str] | None = None,
    within_cap: bool = True,
    request: str = "",
) -> dict[str, Any]:
    """One seen row for the decide call: name, aisle, relevant facts, stock, and money."""

    name = product_name(prod)
    aisle = product_aisle(prod)
    need_toks: set[str] = set()
    for item in needs or []:
        need_toks |= tokens(item)
    need_toks |= tokens(request or "")
    scored: list[tuple[int, str, str]] = []
    for key, value in {**prod.shorts, **prod.nested}.items():
        if not isinstance(value, str) or _nullish(value):
            continue
        plain = plain_key(key)
        if identity_key(key) or plain == "title" or "title" in plain:
            continue
        if aisle and value.strip() == aisle:
            continue
        if name and value.strip() == name:
            continue
        score = len(tokens(value) & need_toks) * 2 + len(tokens(plain) & need_toks)
        scored.append((score, str(key)[:40], value[:40]))
    scored.sort(key=lambda item: (-item[0], item[1]))
    attrs = {key: val for _score, key, val in scored[:8]}
    desc = ""
    for text in prod.texts:
        if isinstance(text, str) and text.strip() and text != name and text != aisle:
            desc = text[:160]
            break
    in_stock = prod.stock is not False and not notes_say_sold_out(prod)
    return {
        "id": prod.id,
        "name": name,
        "aisle": aisle,
        "attrs": attrs,
        "desc": desc,
        "price": prod.price,
        "in_stock": in_stock,
        "within_cap": bool(within_cap),
        "detail": "known" if prod.opened else "unknown",
    }


_IDENTITY_KEY_WORDS = frozenset(
    """
    brand brands seller sellers maker makers vendor vendors manufacturer manufacturers
    shop shops store stores merchant merchants name names title titles id ids sku asin
    listing listings headline headlines options option aisle aisles category categories
    department departments shelf shelves dept group groups
    """.split()
)

_AUDIENCE_WORDS = frozenset(
    """
    men man mens women woman womens kids kid children child baby infant toddler
    boy boys girl girls junior juniors adult adults teen teens
    """.split()
)


def identity_key(key: str) -> bool:
    """True for maker/seller/id style field names that must not drive a question."""

    words = set(content_words(plain_key(key)))
    return bool(words & _IDENTITY_KEY_WORDS)


def looks_proper_name(value: str) -> bool:
    """Heuristic for a maker-style proper name: long Title Case with no digits."""

    parts = [part for part in str(value or "").split() if part]
    if not parts or any(ch.isdigit() for ch in value):
        return False
    if len(parts) > 2:
        return False
    for part in parts:
        if len(part) < 5 or not part.isalpha():
            return False
        if not (part[0].isupper() and part[1:].islower()):
            return False
    return True


def preference_pair(key: str, values: list[str]) -> bool:
    """True when the open field is a trait a person would plausibly prefer, not a maker name."""

    if identity_key(key):
        return False
    cleaned = [str(v).strip() for v in values if isinstance(v, str) and sane_option_value(v)]
    if len(cleaned) < 2:
        return False
    if all(looks_proper_name(v) for v in cleaned[:4]):
        return False
    return True


def parse_decide(blob: Any) -> dict[str, Any] | None:
    if not isinstance(blob, dict):
        return None
    action = str(blob.get("action") or "").strip().lower()
    if action not in ("buy", "ask", "decline"):
        return None
    out: dict[str, Any] = {"action": action, "reason": str(blob.get("reason") or "")[:120]}
    lid = blob.get("listing_id")
    out["listing_id"] = lid if isinstance(lid, str) and _ID_EXACT.fullmatch(lid) else None
    qty = blob.get("quantity")
    try:
        out["quantity"] = int(qty) if qty is not None else None
    except (TypeError, ValueError):
        out["quantity"] = None
    question = blob.get("question")
    out["question"] = question.strip()[:160] if isinstance(question, str) and question.strip() else None
    rejections: list[dict[str, Any]] = []
    raw = blob.get("rejections")
    if isinstance(raw, list):
        for item in raw[:24]:
            if not isinstance(item, dict):
                continue
            rid = item.get("listing_id")
            kind = str(item.get("reason_kind") or "").strip().lower()
            if not isinstance(rid, str) or not _ID_EXACT.fullmatch(rid):
                continue
            if kind in ("nostock", "sold_out", "soldout"):
                kind = "out_of_stock"
            if kind not in ("contradiction", "out_of_stock", "over_cap"):
                continue
            rejections.append(
                {
                    "listing_id": rid,
                    "reason_kind": kind,
                    "requirement": str(item.get("requirement") or "")[:80],
                }
            )
    out["rejections"] = rejections
    return out


def guard_decide(
    parsed: dict[str, Any] | None,
    seen: set[str],
    *,
    stocked: set[str],
    affordable: set[str],
    want_qty: int,
) -> dict[str, Any] | None:
    """Hard code guards on a decide reply. Rejects unseen, sold-out, and over-budget buys."""

    if not parsed:
        return None
    action = parsed.get("action")
    if action == "buy":
        lid = parsed.get("listing_id")
        if not isinstance(lid, str) or lid not in seen:
            return None
        if lid not in stocked:
            return None
        if lid not in affordable:
            return None
        qty = parsed.get("quantity")
        if qty is None:
            parsed = {**parsed, "quantity": want_qty}
        elif int(qty) != int(want_qty):
            parsed = {**parsed, "quantity": want_qty}
        return parsed
    if action == "ask":
        return parsed
    if action == "decline":
        return parsed
    return None


def confirmed_needs(prod: "Product", line: "Line") -> int:
    """How many stated needs the row shows. Silence does not count."""

    score = 0
    for must in line.musts:
        if bound_kind(must):
            continue
        if text_requirement_status(prod, must) == "yes":
            score += 1
    for bound in line.bounds:
        if bound_status(prod, bound) == "yes":
            score += 1
    return score


def requirement_status(prod: "Product", line: "Line") -> str:
    """yes only when every hard requirement is shown. Unsure and no both fail a cart."""

    states: list[str] = []
    for bound in line.bounds:
        states.append(bound_status(prod, bound))
    for must in line.musts:
        if bound_kind(must):
            continue
        states.append(text_requirement_status(prod, must))
    if any(state == "no" for state in states):
        return "no"
    if any(state == "unsure" for state in states):
        return "unsure"
    return "yes"


_HINT_RE = re.compile(
    r"\b(?:with|having|featuring|that\s+has|that\s+have|which\s+has|which\s+have|that'?s|that\s+is|which\s+is|in(?=\s+(?:an?\s+|the\s+)?\w+\s+(?:finish|colou?r|material))|running|powered\s+by|made\s+of|made\s+from|including|containing|equipped\s+with|fitted\s+with|comes?\s+with|finished\s+in)\s+(?:a|an|the|some)?\s*([^,.;:!?\n]{3,60})",
    re.I,
)


_POLITE = frozenset("pls please plz thanks thank ta cheers kindly".split())
_TALK = frozenset(
    "list order orders step steps message messages whole lot brief note plan sure fits fit end buying "
    "price pennies cents cap budget".split()
)


def request_hints(request: str, noun: str | None) -> list[str]:
    """Words the shopper put right after the product name, such as a trait it should carry."""

    found: list[str] = []
    if not noun:
        return found

    def take(tail: str) -> None:
        tail = re.split(r",|\b(?:and|plus|but)\b", tail)[0]
        if bound_kind(tail) or re.match(r"\s*(?:no|not|none|nil|without|zero)\b", tail, re.I):
            return
        if re.search(r"\d", tail) and re.search(r"\b(?:better|more|less|under|over|least|most|up|below|above)\b", tail, re.I):
            return
        words = [
            w
            for w in (x.lower() for x in _WORD.findall(tail))
            if (w.isdigit() or w in content_words(w)) and w not in _PROCESS_WORDS and w not in _NOISE and w not in _POLITE
        ][:5]
        if not words or (len(words) == 1 and (words[0].isdigit() or len(words[0]) < 4)):
            return
        if any(w in _CHATTER or w in _TALK for w in words):
            return
        phrase = " ".join(words)
        if phrase not in found:
            found.append(phrase)

    listed = len(re.findall(r"\b\d+\s*x\s", request)) >= 2
    for sentence in _sentence_parts(request):
        if _processish(sentence):
            continue
        for match in _HINT_RE.finditer(sentence):
            before = re.split(r"\b\d{1,2}\s+(?:x\s+)?(?=[A-Za-z])", sentence[: match.start()])[-1]
            if same_word(noun, tokens(before)):
                take(match.group(1))
        clauses = sentence.split(",")
        for index, clause in enumerate(clauses[:-1]):
            if same_word(noun, tokens(clause)) and not _HINT_RE.search(clause):
                take(clauses[index + 1])
        wanted = re.match(r"\W*(?:i\s+(?:want|need|would\s+like)|give\s+me|make\s+it|i'd\s+like)\s+(.*)", sentence, re.I)
        if wanted and not listed and not same_word(noun, tokens(wanted.group(1))):
            take(wanted.group(1))
    return found[:3]


def query_options(
    phrase: str,
    attributes: list[str] | None = None,
    synonym: str | None = None,
    category: str = "",
) -> list[str]:
    """Wordings in the order they are tried: the product with one stated value, the product,
    its head noun, one supplied alternate, then a broader category word. Every wording keeps
    an item noun, and a slot name or lone modifier is never a wording."""

    words = [word for word in content_words(phrase) if word not in _PROCESS_WORDS][:5]
    if not words:
        return []
    noun = words[-1]
    if not query_ok(noun):
        return []
    options: list[str] = []

    def add(text: str) -> None:
        text = " ".join(text.split())
        if text and text not in options and phrase_ok(text) and query_ok(text):
            options.append(text)

    values: list[str] = []
    for attr in (attributes or [])[:2]:
        if re.match(r"(?i)\s*(?:no|not|without|none)\b", str(attr)):
            continue
        picked = [
            word
            for word in content_words(attr)
            if word not in _PROCESS_WORDS and word not in words and word not in _ATTR_SLOT_WORDS and word not in _RUN_CUT
        ][:2]
        if picked:
            values = picked
            break
    explicit = " ".join(content_words(category or "")[:2])
    wider = explicit or category_of(noun)
    # Prefer an explicit category phrasing first so paging stays in that aisle.
    if explicit and explicit != " ".join(words):
        if values and len(content_words(explicit)) + len(values) <= 6:
            add(" ".join(values + content_words(explicit)[:3]))
        add(explicit)
    if values and len(words) + len(values) <= 6:
        add(" ".join(values + words))
    add(" ".join(words))
    if len(words) >= 2:
        add(noun)
    add(" ".join(content_words(synonym or "")[:3]))
    if wider and wider != explicit:
        add(wider)
    return options[:5]


def follow_up_query(
    phrase: str,
    tried: list[str],
    attributes: list[str] | None = None,
    synonym: str | None = None,
    category: str = "",
) -> str | None:
    """The next wording of the same product. The product noun stays, unless this is the supplied alternate
    or the broader category word."""

    for option in query_options(phrase, attributes, synonym, category):
        if option not in tried:
            return option
    return None


def keep_paging(confirmed: bool, token: str | None) -> bool:
    """Page the current query with its continuation token until a row is confirmed."""

    return (not confirmed) and bool(token and str(token).strip())


def page_further(fetched: int, token: str | None) -> bool:
    """Read past the first page when the tool returned a continuation token."""

    return fetched < 3 and bool(token and str(token).strip())


def model_room(elapsed: float, timeout: float, *, closing: bool) -> bool:
    """A model call must finish inside the wall. Discovery stops at the order mark."""

    if elapsed + timeout >= HARD_STOP:
        return False
    if not closing and elapsed >= ORDER_AT:
        return False
    return True


def _sentence_parts(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[\n!?]+|\.(?=\s|$)", str(text or "")) if part.strip()]


def _negated(sentence: str, start: int) -> bool:
    window = sentence[max(0, start - 10) : start].lower()
    return bool(re.search(r"\b(not|don't|dont|never)\b", window))


def _intent_end(sentence: str) -> int | None:
    for match in _INTENT_RE.finditer(sentence):
        if _negated(sentence, match.start()):
            continue
        return match.end()
    return None


def _usable_phrase(words: list[str]) -> str:
    cleaned = [word for word in words if word not in _PROCESS_WORDS]
    while cleaned and cleaned[0] in _LEAD_VERBS and len(cleaned) > 1:
        cleaned = cleaned[1:]
    if len(cleaned) >= 2:
        return " ".join(cleaned[:5])
    if len(cleaned) == 1 and len(cleaned[0]) >= 4 and cleaned[0] not in _LEAD_VERBS:
        return cleaned[0]
    return ""


def phrase_ok(phrase: str) -> bool:
    words = [word for word in content_words(phrase) if word not in _PROCESS_WORDS]
    if len(words) >= 2:
        return True
    return len(words) == 1 and len(words[0]) >= 2


def _phrase_from_tail(tail: str) -> str:
    words: list[str] = []
    for raw in _WORD.findall(tail):
        low = raw.lower()
        if low.isdigit() or low in _NOISE or low in _PROCESS_WORDS:
            if words:
                break
            continue
        words.append(low)
        if len(words) >= 5:
            break
    return _usable_phrase(words)


def _processish(sentence: str) -> bool:
    low = " ".join(sentence.lower().split())
    if "nothing found" in low:
        return True
    words = [word.lower() for word in _WORD.findall(sentence) if not word.isdigit()]
    words = [word for word in words if word not in _NOISE]
    if not words:
        return True
    marked = [word for word in words if word in _PROCESS_WORDS]
    return len(marked) * 2 >= len(words)


_LIST_ITEM = re.compile(r"(?:^|[,;.]|\b(?:then|and|plus|also|get\s+me|order|need|want|buy|add)\s)\s*(\d{1,2})\s*(x\s+)?(?=[A-Za-z])", re.I)
_LIST_CUT = re.compile(
    r"[,;:.()]|\b(?:with|where|that|that's|which|whose|in|on|from|running|having|has|for|by|at|and\s+\d|then|plus|to\s+go|if|so|but)\b",
    re.I,
)
_LIST_SKIP = frozenset("usd cents cent pennies penny dollars dollar messages message steps step replies turns kids children years minutes hours days pm am".split())


_LIST_FILL = frozenset("piece pieces item items set sets pair pairs unit units".split())
_LIST_JOIN = frozenset({"of", "and"})


def _counted_phrase(head: str) -> str:
    """Product words of a counted entry; 'piece of hardware' and 'chest of drawers' keep their nouns."""

    words = [w.lower() for w in _WORD.findall(head) if not w.isdigit()]
    while words and (words[0] in _NOISE and words[0] not in _LIST_JOIN or words[0] in _LIST_FILL and len(words) > 2 and words[1] == "of"):
        words.pop(0)
        if words and words[0] == "of":
            words.pop(0)
    while words and (words[-1] in _LIST_FILL and len(words) > 1 or words[-1] in _NOISE or words[-1] in _LIST_JOIN):
        words.pop()
    kept: list[str] = []
    for word in words:
        if word in _PROCESS_WORDS or (word in _NOISE and word not in _LIST_JOIN):
            break
        kept.append(word)
        if len(kept) >= 5:
            break
    while kept and kept[-1] in _LIST_JOIN:
        kept.pop()
    return _usable_phrase(kept) if kept else ""


def list_items(text: str) -> list[tuple[str, int]]:
    """Counted product phrases like '3 x widget with a blue finish'."""

    found: list[tuple[str, int]] = []
    raw = str(text or "")
    marked = bool(re.search(r"\b\d{1,2}\s*x\s+[A-Za-z]", raw, re.I))
    for match in _LIST_ITEM.finditer(raw):
        count = int(match.group(1))
        if count < 1:
            continue
        tail = raw[match.end() : match.end() + 90]
        head = _LIST_CUT.split(tail, maxsplit=1)[0]
        first = (_WORD.findall(head) or [""])[0].lower()
        if first in _LIST_SKIP or first in _NOISE and first not in ("one",):
            continue
        before = raw[max(0, match.start() - 14) : match.start() + 1].lower()
        if re.search(r"\b(?:over|than|under|above|below|about|around|least|most|only|just|every|past|after)\s*$", before):
            continue
        phrase = _counted_phrase(head)
        if not phrase or any(word in _LIST_SKIP or word in _PROCESS_WORDS for word in phrase.split()):
            continue
        found.append((phrase, count))
    if not found:
        return []
    if marked or len(found) >= 2:
        return found
    return found if re.search(r"\b(?:get\s+me|order|buy|add|i'?d\s+like|looking\s+for|i\s+need|i\s+want)\s+\d", raw, re.I) else []


_RUN_CUT = (
    _FUNCTION_WORDS
    | _NOISE
    | _STORY_WORDS
    | _PROCESS_WORDS
    | _MESSAGE_WORDS
    | _FILLER_WORDS
    | _PREP_WORDS
)
_EDGE_SLOTS = _ATTR_SLOT_WORDS | _SETTING_WORDS


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("es") and word[-3] in "sxz":
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def category_of(noun: str) -> str:
    """A broader common word for a head noun, or an empty string."""

    low = str(noun or "").lower()
    return _CATEGORY_OF.get(low) or _CATEGORY_OF.get(_singular(low)) or ""


def _plain_word(raw: str) -> str:
    low = raw.lower()
    return "" if len(low) < 2 or any(ch.isdigit() for ch in low) else low


def _spoken_clean(text: str) -> str:
    cleaned = re.sub(r"(?i)n't\b", " not", str(text or ""))
    return re.sub(r"(?i)'(?:s|re|ve|ll|d|m)\b", " ", cleaned)


def _trim_product(kept: list[str]) -> list[str]:
    """Drop everything up to a slot word inside the phrase. A value slot that opens the phrase is followed by a
    value, so the phrase is refused, and so is one that ends on a slot word."""

    kept = list(kept)
    while kept and kept[-1] in _PHRASE_JOIN:
        kept.pop()
    while len(kept) >= 2 and len(kept[-1]) >= 5 and kept[-1].endswith("ed"):
        kept.pop()
    for index in range(len(kept) - 2, -1, -1):
        if kept[index] in _ATTR_SLOT_WORDS:
            if index > 0:
                kept = kept[index + 1 :]
            elif kept[0] in _VALUE_SLOTS:
                kept = []
            break
    while kept and kept[0] in _PHRASE_JOIN:
        kept.pop(0)
    return kept


def product_phrase(text: Any, request: str = "", loose: bool = False) -> str:
    """A short item noun phrase from loose words, or an empty string when the words are not one."""

    if not isinstance(text, str) or not text.strip():
        return ""
    heard = tokens(request) if request else set()
    for clause in re.split(r"[,;:()\n]", _spoken_clean(text)):
        words = [word for word in (_plain_word(raw) for raw in _WORD.findall(clause)) if word]
        while words and (words[0] in _RUN_CUT or words[0] in _VAGUE_ADJ or words[0] in _QTY_WORDS or words[0].endswith("ly")):
            words.pop(0)
        kept: list[str] = []
        for word in words:
            if word in _PHRASE_JOIN:
                if kept:
                    kept.append(word)
                continue
            if word in _RUN_CUT:
                break
            kept.append(word)
        kept = _trim_product(kept)
        if not kept:
            continue
        kept = kept[-4:]
        head = kept[-1]
        if head in _EDGE_SLOTS or head in _RUN_CUT:
            continue
        if not loose and all(word in _PART_WORDS or word in _EDGE_SLOTS for word in kept):
            continue
        if heard and not any(same_word(word, heard) for word in kept):
            continue
        return " ".join(kept)
    return ""


def query_ok(text: str) -> bool:
    """False for a wording whose last word is a slot name or a setting."""

    parts = [word for word in content_words(text) if word not in _PROCESS_WORDS]
    if not parts:
        return False
    head = parts[-1]
    return head not in _EDGE_SLOTS and head not in _RUN_CUT


def _product_runs(text: str) -> list[tuple[list[str], bool, bool]]:
    """Runs of item-like words in reading order. The first flag marks a run that follows a preposition
    or possessive, the second a run that follows an article."""

    runs: list[tuple[list[str], bool, bool]] = []
    for clause in re.split(r"[,;:()!?]|\s[-\u2013\u2014]+\s|\.(?=\s|$)", _spoken_clean(text)):
        after_prep = False
        article = False
        flagged = False
        introduced = False
        current: list[str] = []
        for raw in _WORD.findall(clause):
            low = raw.lower()
            if low == "a":
                if current:
                    runs.append((current, flagged, introduced))
                    current = []
                article = True
                continue
            if len(low) < 2 or any(ch.isdigit() for ch in low) or low in _QTY_WORDS:
                continue
            if low in _PHRASE_JOIN:
                if current:
                    current.append(low)
                continue
            if low in _RUN_CUT:
                if current:
                    runs.append((current, flagged, introduced))
                    current = []
                article = low in _ARTICLES
                if low in _PREP_WORDS:
                    after_prep = True
                continue
            if not current and (low in _VAGUE_ADJ or low.endswith("ly")):
                continue
            if not current:
                flagged = after_prep
                introduced = article
                article = False
            current.append(low)
        if current:
            runs.append((current, flagged, introduced))
    return runs


def request_product(request: str) -> str:
    """The item named in a chatty request: the first item-like run that is not a slot name, setting, or filler.
    A run that follows an article is preferred, then a multi-word run, then a lone word.
    A run that follows a preposition is the last resort in each group."""

    strong: list[str] = []
    weak: list[str] = []
    rest: list[str] = []
    for sentence in _sentence_parts(request):
        if _processish(sentence):
            continue
        found = None
        for match in _PRODUCT_INTENT.finditer(sentence):
            if not _negated(sentence, match.start()):
                found = match
                break
        if found is None:
            rest.append(sentence)
            continue
        tail = sentence[found.end() :]
        if _STRONG_INTENT.search(sentence):
            strong.append(tail)
        else:
            weak.append(tail)
    spoken = strong + weak
    both = spoken + rest
    stages = [
        (spoken, True, "article"),
        (spoken, True, "pair"),
        (rest, True, "article"),
        (rest, True, "pair"),
        (both, False, "article"),
        (both, False, "pair"),
        (spoken, True, "lone"),
        (rest, True, "lone"),
        (both, False, "lone"),
    ]
    for texts, strict, mode in stages:
        for text in texts:
            for run, flagged, introduced in _product_runs(text):
                if strict and flagged:
                    continue
                if (mode == "article" and not introduced) or (mode == "pair" and len(run) < 2):
                    continue
                phrase = product_phrase(" ".join(run), request)
                if phrase:
                    return phrase
    return ""


def _stated_values(entries: Any, request: str, avoid: list[str]) -> list[str]:
    """Up to two short values that the request itself states. Slot names and negations are dropped."""

    if not isinstance(entries, list):
        return []
    heard = tokens(request)
    found: list[str] = []
    for entry in entries:
        if not isinstance(entry, str):
            continue
        text = entry.split(":", 1)[1] if ":" in entry else entry
        if re.match(r"(?i)\s*(?:no|not|without|none|never)\b", text):
            continue
        parts = [
            word
            for word in (w.lower() for w in _WORD.findall(_spoken_clean(text)))
            if word not in _RUN_CUT and word not in _ATTR_SLOT_WORDS and word not in avoid
        ][:2]
        if not parts or not all(same_word(word, heard) or any(ch.isdigit() for ch in word) for word in parts):
            continue
        value = " ".join(parts)
        if value not in found:
            found.append(value)
        if len(found) >= 2:
            break
    return found


def fallback_extract(query: str) -> dict[str, Any]:
    """Item phrase from the request, skipping chit-chat and process lines. Never a slot name or filler."""

    text = str(query or "")
    base = _fallback_extract(text)
    lines = list(base.get("lines") or [])
    counts = list(base.get("counts") or [1] * len(lines))
    valid = [(product_phrase(phrase, text), count) for phrase, count in zip(lines, counts)]
    valid = [(phrase, count) for phrase, count in valid if phrase]
    if lines and valid:
        base["lines"] = [phrase for phrase, _count in valid]
        if "counts" in base:
            base["counts"] = [count for _phrase, count in valid]
            base["quantity"] = base["counts"][0]
        product = valid[0][0]
    else:
        base["lines"] = []
        base.pop("counts", None)
        product = request_product(text) or product_phrase(base.get("item"), text)
        base["anchored"] = bool(product)
    base["item"] = product
    base["product"] = product
    base["key_attrs"] = []
    # Broader aisle words are added later as follow-up queries, not as the first search.
    base["category"] = ""
    return base


def _fallback_extract(query: str) -> dict[str, Any]:
    raw = str(query or "").strip()
    parts = [part.strip() for part in re.split(r"[\n;]+", raw) if part.strip()]
    if "\n" in raw and 2 <= len(parts) <= 5 and _intent_end(raw) is None:
        pieces = []
        split_ok = True
        for part in parts:
            if len(part.split()) > 8:
                split_ok = False
                break
            phrase = _phrase_from_tail(part)
            if not phrase:
                split_ok = False
                break
            pieces.append(phrase)
        if split_ok:
            return {
                "item": pieces[0],
                "attributes": [],
                "quantity": find_quantity(raw),
                "budget": find_budget(raw),
                "lines": pieces,
                "anchored": False,
                "from_model": False,
            }
    counted = list_items(raw)
    if counted:
        names: list[str] = []
        counts: list[int] = []
        for phrase, count in counted:
            if phrase not in names:
                names.append(phrase)
                counts.append(count)
        return {
            "item": names[0],
            "attributes": [],
            "quantity": counts[0],
            "budget": find_budget(raw),
            "lines": names,
            "counts": counts,
            "anchored": True,
            "from_model": False,
        }
    best = ""
    best_score = -1
    anchored = False
    for sentence in _sentence_parts(raw) or ([raw] if raw else []):
        end = _intent_end(sentence)
        if end is None and _processish(sentence):
            continue
        if end is not None:
            phrase = _phrase_from_tail(sentence[end:])
            score = 10 + len(phrase.split())
            marked = True
        else:
            phrase = _phrase_from_tail(sentence)
            first = (_WORD.findall(sentence) or [""])[0].lower()
            score = 4 if first in _LEAD_VERBS or len(sentence.split()) <= 6 else 1
            marked = False
        if phrase and score > best_score:
            best = phrase
            best_score = score
            anchored = marked
    return {
        "item": best,
        "attributes": [],
        "quantity": find_quantity(raw),
        "budget": find_budget(raw),
        "lines": [],
        "anchored": anchored and bool(best),
        "from_model": False,
    }


def _model_product(obj: Any, query: str) -> str:
    if not isinstance(obj, dict):
        return ""
    for key in ("product", "item"):
        value = obj.get(key)
        if isinstance(value, str):
            phrase = product_phrase(value, query)
            if phrase:
                return phrase
    return ""


def extract_reply_usable(content: str, query: str = "") -> bool:
    text = str(content or "").strip()
    if len(text) <= 12:
        return False
    parsed = parse_json_blob(text)
    if not isinstance(parsed, dict):
        return False
    return bool(_model_product(parsed, query))


def parse_extract(obj: Any, query: str) -> dict[str, Any]:
    base = fallback_extract(query)
    if not isinstance(obj, dict):
        return base
    product = _model_product(obj, query)
    key_source = obj.get("key_attrs")
    if not isinstance(key_source, list):
        key_source = obj.get("attributes")
    avoid = product.split() if product else str(base.get("product") or "").split()
    attrs = _stated_values(key_source, query, avoid)
    qty = obj.get("quantity", obj.get("qty"))
    if isinstance(qty, bool) or not isinstance(qty, (int, float)):
        qty = base["quantity"]
    else:
        qty = max(1, min(10, int(qty)))
    budget = obj.get("budget", base["budget"])
    if isinstance(budget, bool) or not isinstance(budget, (int, float)):
        budget = base["budget"] if not isinstance(budget, dict) else None
        if isinstance(obj.get("budget"), dict):
            amount = obj["budget"].get("amount")
            if isinstance(amount, (int, float)) and not isinstance(amount, bool) and int(amount) >= 50:
                budget = int(amount)
    elif budget is not None:
        budget = int(budget)
        if budget < 50:
            base_budget = base.get("budget")
            budget = base_budget if isinstance(base_budget, int) and base_budget >= 50 else None
    also = obj.get("also") if isinstance(obj.get("also"), str) else ""
    also = short_phrase(also, 3)
    if not phrase_ok(also) or not query_ok(also):
        also = ""
    category = obj.get("category") if isinstance(obj.get("category"), str) else ""
    category = " ".join(content_words(category)[:2])
    if not category or not query_ok(category) or category in (product, also):
        category = ""
    if not product:
        result = dict(base)
        result["key_attrs"] = attrs[:2] if result.get("product") else []
        result["attributes"] = list(result["key_attrs"])
        result["quantity"] = qty if not base.get("lines") else base["quantity"]
        result["budget"] = budget
        result["from_model"] = False
        result["synonym"] = also if result.get("product") else ""
        result["category"] = category or result.get("category") or ""
        return result
    return {
        "item": product,
        "product": product,
        "key_attrs": attrs[:2],
        "attributes": attrs[:2],
        "quantity": qty,
        "budget": budget,
        "lines": [],
        "anchored": True,
        "from_model": True,
        "synonym": also,
        "category": category,
    }


def build_queries(item: str, attributes: list[str], synonym: str | None = None, category: str = "") -> list[str]:
    """Product with one stated value first, then the product, its head noun, one alternate, a broader word."""

    base = [word for word in content_words(item) if word not in _PROCESS_WORDS][:5]
    phrase = " ".join(base)
    if not phrase_ok(phrase) or not query_ok(phrase):
        return []
    return query_options(phrase, attributes, synonym, category)[:5]


def _broader_phrase(text: str) -> str:
    """The next wider wording of the same item: its head noun, then a broader category word."""

    parts = [word for word in content_words(text) if word not in _PROCESS_WORDS]
    if not parts:
        return ""
    head = parts[-1]
    if len(parts) >= 2 and phrase_ok(head) and query_ok(head):
        return head
    return category_of(head)


def mode_bias(value: str) -> str:
    """text, group, or empty, from the enum value's own words."""

    parts = set(_TOKEN.findall(str(value).lower()))
    text = len(parts & _TEXT_MODE_WORDS)
    group = len(parts & _GROUP_MODE_WORDS)
    if text and not group:
        return "text"
    if group and not text:
        return "group"
    if text > group:
        return "text"
    if group > text:
        return "group"
    return ""


def _window(tool: Tool, param: Param, value: str) -> str:
    blob = f"{tool.description} {param.schema.get('description') or ''}".lower()
    needle = str(value).lower()
    if not needle:
        return ""
    idx = blob.find(needle)
    if idx < 0:
        return ""
    return blob[max(0, idx - 48) : idx + len(needle) + 48]


def _word_meaning(parts: set[str], buy: frozenset[str], stop: frozenset[str]) -> str | None:
    if parts & buy and not (parts & stop):
        return "buy"
    if parts & stop and not (parts & buy):
        return "stop"
    return None


def finish_meaning(value: str, tool: Tool | None = None, param: Param | None = None) -> str | None:
    parts = set(_TOKEN.findall(str(value).lower()))
    direct = _word_meaning(parts, _BUY_WORDS, _STOP_WORDS)
    if direct:
        return direct
    if tool is None or param is None:
        return None
    window = set(_TOKEN.findall(_window(tool, param, str(value)))) - parts
    near = _word_meaning(window, _BUY_WORDS, _STOP_WORDS)
    if near:
        return near
    return _pair_meaning(value, param)


def _pair_meaning(value: str, param: Param) -> str | None:
    """In a two-choice enum, the value opposite a plain order word means stop, and vice versa."""
    choices = [str(v) for v in (param.schema.get("enum") or [])]
    if len(choices) != 2 or str(value) not in choices:
        return None
    other = choices[1] if choices[0] == str(value) else choices[0]
    seen = _word_meaning(set(_TOKEN.findall(other.lower())), _BUY_WORDS, _STOP_WORDS)
    if seen == "buy":
        return "stop"
    if seen == "stop":
        return "buy"
    return None


def _title_covered(prod: Product, item_words: list[str]) -> bool:
    """True when the short title only repeats words from the request."""

    shorts = [value for value in prod.shorts.values() if isinstance(value, str) and value.strip()]
    if not shorts:
        return False
    title = max(shorts, key=len)
    title_bits = [word for word in content_words(title) if word not in _PROCESS_WORDS]
    if not title_bits:
        return False
    return all(same_word(word, set(item_words)) for word in title_bits)


def same_word(word: str, blob: set[str]) -> bool:
    for token in blob:
        if token == word:
            return True
        if len(token) > len(word) and token.startswith(word) and token[len(word) :] in ("s", "es"):
            return True
        if len(word) > len(token) and word.startswith(token) and word[len(token) :] in ("s", "es"):
            return True
    return False


def call_rejected(obs: Any) -> bool:
    """True when the service refused the combination and returned no rows."""

    if isinstance(obs, dict) and not shallow_rows(obs):
        if any(key in obs for key in ("error", "detail", "issue")):
            return True
    if shallow_rows(obs):
        return False
    chunks: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node[:8]:
                walk(value)
        elif isinstance(node, str):
            chunks.append(node)

    walk(obs)
    blob = " ".join(chunks).lower()
    return any(bit in blob for bit in ("unhandled", "not handled", "no handler"))


def _nullish(value: str) -> bool:
    text = " ".join(value.split()).strip().lower()
    return not text or text in _NULL_VALUES


def plain_key(key: str) -> str:
    spaced = re.sub(r"[_\-]+", " ", str(key))
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", spaced)
    words = [word.lower() for word in _WORD.findall(spaced) if word.lower() not in _NOISE and len(word) > 1]
    if not words:
        return ""
    if len(words) == 1 and words[0].isalpha():
        return words[0]
    return ""


def search_layout(tool: Tool) -> tuple[Param | None, Param | None, Param | None, Param | None]:
    """Phrase, switch, cursor, and grouping parameters, from shape only."""

    texts = [param for param in tool.params.values() if param.kind == "text"]
    switches = [
        param
        for param in tool.params.values()
        if param.kind == "enum"
        and param.enum
        and len(param.enum) <= 8
        and not (_param_words(param) & _SORT_HINTS)
        and all(isinstance(value, str) and " " not in value and len(value) <= 24 for value in param.enum)
    ]
    switch = switches[0] if switches else None
    required = [param for param in texts if param.required]
    if len(required) == 1:
        phrase = required[0]
    elif required:
        phrase = max(required, key=lambda param: param.max_length or 0)
    elif texts:
        phrase = max(texts, key=lambda param: param.max_length or 0)
    else:
        phrase = None
    page_ints = [param for param in tool.params.values() if param.kind == "int" and not _qty_int(param)]
    rest = [param for param in texts if param is not phrase]
    rest.sort(key=lambda param: (param.max_length or 0, param.name))
    cursor = None
    group = None
    if len(rest) == 1:
        if page_ints or rest[0].required:
            group = rest[0]
        else:
            cursor = rest[0]
    elif len(rest) >= 2:
        cursor = rest[0]
        group = rest[-1] if rest[-1] is not rest[0] else None
    return phrase, switch, cursor, group


_PAGE_HINTS = frozenset("page offset start skip index batch leaf row first begin marker".split())
_LIMIT_HINTS = frozenset("limit size count bound per".split())
_CEILING_HINTS = frozenset("cost price ceiling budget cap max".split())
_SORT_HINTS = frozenset("sort rank ranking".split())


def _param_words(param: Param) -> set[str]:
    raw = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", param.name).replace("_", " ")
    desc = str(param.schema.get("description") or "")
    return set(_TOKEN.findall(f"{raw} {desc}".lower()))


def _sort_choice(param: Param, cheap: bool) -> str | None:
    values = [str(value) for value in (param.enum or [])]
    if cheap:
        for value in values:
            words = set(_TOKEN.findall(value.lower()))
            if words & {"asc", "low", "cheap", "price"} and not (words & {"desc", "high"}):
                return value
    for value in values:
        words = set(_TOKEN.findall(value.lower()))
        if words & {"relevance", "match", "best"}:
            return value
    return None


def search_extras(tool: Tool, intent: dict[str, Any]) -> dict[str, Any]:
    """Sort, page size, and a numeric ceiling taken from the schema's own words."""

    phrase, switch, cursor, group = search_layout(tool)
    used = {param.name for param in (phrase, switch, cursor, group) if param is not None}
    page_slot = next((param for param in tool.params.values() if param.kind == "int" and not _qty_int(param)), None)
    if page_slot is not None:
        used.add(page_slot.name)
    args: dict[str, Any] = {}
    budget = intent.get("budget")
    cheap = bool(intent.get("cheap"))
    for param in tool.params.values():
        if param.name in used:
            continue
        words = _param_words(param)
        if param.kind == "int" and words & _PAGE_HINTS and not (words & _CEILING_HINTS):
            continue
        if (
            param.kind == "int"
            and param.maximum is not None
            and param.maximum <= 100
            and (words & _LIMIT_HINTS or not (words & _PAGE_HINTS))
        ):
            args[param.name] = int(param.maximum)
            continue
        if param.kind == "int" and words & _CEILING_HINTS and not (words & _PAGE_HINTS):
            if isinstance(budget, (int, float)) and not isinstance(budget, bool) and int(budget) > 0:
                args[param.name] = int(budget)
            continue
        if param.kind == "enum" and param.enum and words & _SORT_HINTS and param is not switch:
            chosen = _sort_choice(param, cheap)
            if chosen is not None and chosen in (param.enum or []):
                args[param.name] = chosen
    return args


def fill_search(tool: Tool, intent: dict[str, Any]) -> dict[str, Any]:
    """Place a phrase on the free-text mode, or a seen grouping on a group mode."""

    phrase, switch, cursor, group = search_layout(tool)
    args: dict[str, Any] = {}
    kind = intent.get("kind") or "text"
    if kind == "group":
        value = short_phrase(str(intent.get("group") or ""), 4)
        if group is not None and value:
            fitted = bound_phrase(value, group) or value
            if fitted:
                args[group.name] = fitted
        if phrase is not None and phrase.required:
            pasted = bound_phrase(value, phrase) if value else ""
            if pasted:
                args[phrase.name] = pasted
    elif phrase is not None:
        raw = " ".join(str(intent.get("text") or "").split())
        if intent.get("cursor") and raw:
            text = raw
            if phrase.max_length and len(text) > phrase.max_length:
                text = text[: phrase.max_length].rsplit(" ", 1)[0] or text[: phrase.max_length]
            if text:
                args[phrase.name] = text
        else:
            text = bound_phrase(raw, phrase)
            if text:
                args[phrase.name] = text
    mode = intent.get("mode")
    if kind != "group" and switch is not None and mode_bias(str(mode)) == "group":
        alt = next((value for value in switch.enum or [] if mode_bias(str(value)) == "text"), None)
        if alt is not None:
            mode = alt
    if switch is not None and mode in (switch.enum or []):
        args[switch.name] = mode
    token = intent.get("cursor")
    if isinstance(token, str) and token.strip() and cursor is not None:
        clipped = clip_text(token, cursor)
        if clipped:
            args[cursor.name] = clipped
    page = intent.get("page")
    for param in tool.params.values():
        if param.kind == "int" and not _qty_int(param) and page is not None and param.name not in args:
            repaired = _repair_value(param, page)
            if repaired is not None:
                args[param.name] = repaired
            break
    for key, value in search_extras(tool, intent).items():
        args.setdefault(key, value)
    return args


def default_plan(query: str) -> dict[str, Any]:
    extracted = fallback_extract(query)
    items = []
    counts = extracted.get("counts") or []
    if extracted["lines"]:
        for index, phrase in enumerate(extracted["lines"]):
            items.append(
                {
                    "label": phrase[:60] or "item",
                    "musts": [],
                    "qty": counts[index] if index < len(counts) else 1,
                    "queries": [phrase],
                    "product": phrase,
                }
            )
    elif extracted.get("product"):
        product = str(extracted["product"])
        category = str(extracted.get("category") or "")
        items.append(
            {
                "label": product[:60],
                "musts": [],
                "qty": 1,
                "queries": build_queries(product, [], None, category) or [product],
                "product": product,
                "category": category,
            }
        )
    if not items:
        items = [{"label": "request", "musts": [], "qty": 1, "queries": []}]
    budget = None
    if isinstance(extracted["budget"], int):
        budget = {"amount": extracted["budget"], "scope": "total"}
    return {
        "items": items,
        "budget": budget,
        "pick": "cheapest",
        "in_stock_only": True,
        "message_cap": 3,
        "process": [],
        "chains": [],
    }


def _wish_items(obj: dict[str, Any]) -> list[dict[str, Any]]:
    """Product lines from a wishes list. Names stay as given."""

    wishes = obj.get("wishes")
    if not isinstance(wishes, list):
        return []
    items = []
    for wish in wishes:
        if not isinstance(wish, dict):
            continue
        name = wish.get("name") if isinstance(wish.get("name"), str) else ""
        if not name.strip():
            name = wish.get("shelf") if isinstance(wish.get("shelf"), str) else ""
        name = " ".join(name.split())
        if len(name) < 2 or not content_words(name):
            continue
        qty = wish.get("quantity", wish.get("qty", 1))
        if isinstance(qty, bool) or not isinstance(qty, (int, float)):
            qty = 1
        qty = max(1, min(10, int(qty)))
        raw_musts = wish.get("constraints") if isinstance(wish.get("constraints"), list) else []
        musts = [item.strip() for item in raw_musts if isinstance(item, str) and item.strip()]
        items.append(
            {
                "label": name[:60],
                "musts": musts[:8],
                "qty": qty,
                "queries": [name],
            }
        )
    return items


def parse_plan(obj: Any, query: str, product: str = "", trusted: bool = False) -> dict[str, Any]:
    if not isinstance(obj, dict):
        return default_plan(query)
    from_wishes = False
    items = []
    raw_items = obj.get("items")
    if not isinstance(raw_items, list) or not raw_items:
        wished = _wish_items(obj)
        if wished:
            raw_items = wished
            from_wishes = True
    if isinstance(raw_items, list):
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            qty = raw.get("qty", raw.get("quantity", 1))
            if isinstance(qty, bool) or not isinstance(qty, (int, float)):
                qty = 1
            qty = max(1, min(10, int(qty)))
            label = raw.get("label") if isinstance(raw.get("label"), str) else ""
            queries = raw.get("queries")
            if isinstance(queries, str):
                queries = [queries]
            if not isinstance(queries, list):
                queries = []
            if from_wishes:
                queries = [" ".join(q.split()) for q in queries if isinstance(q, str) and q.strip()]
            else:
                queries = [short_phrase(q, 5) for q in queries if isinstance(q, str) and q.strip()]
            queries = [q for q in queries if q]
            if not queries and label.strip():
                label_phrase = short_phrase(label, 5)
                queries = [label_phrase or "item"]
            musts = raw.get("musts") if isinstance(raw.get("musts"), list) else []
            musts = [m.strip() for m in musts if isinstance(m, str) and m.strip()]
            if queries:
                items.append(
                    {
                        "label": (label.strip() or queries[0])[:60],
                        "musts": musts[:8],
                        "qty": qty,
                        "queries": queries[:4],
                    }
                )
    if not items:
        return default_plan(query)
    also = obj.get("also") if isinstance(obj.get("also"), str) else ""
    if not also and isinstance(obj.get("synonym"), str):
        also = obj.get("synonym") or ""
    also = " ".join(str(also).split())
    if phrase_ok(also) and len(items) == 1 and also not in items[0]["queries"]:
        items[0]["queries"].append(also)
        items[0]["synonym"] = also
    budget = None
    raw_budget = obj.get("budget")
    if isinstance(raw_budget, dict):
        amount = raw_budget.get("amount")
        if isinstance(amount, (int, float)) and not isinstance(amount, bool) and int(amount) >= 50:
            scope = raw_budget.get("scope")
            budget = {
                "amount": int(amount),
                "scope": scope if scope in ("total", "per_item") else "total",
            }
    if budget is None and isinstance(raw_budget, (int, float)) and not isinstance(raw_budget, bool):
        if int(raw_budget) >= 50:
            budget = {"amount": int(raw_budget), "scope": "total"}
    if budget is None and not from_wishes:
        found = find_budget(query)
        if isinstance(found, int):
            budget = {"amount": found, "scope": "total"}
    cap = obj.get("message_cap", obj.get("messages", 3))
    if isinstance(cap, bool) or not isinstance(cap, (int, float)):
        cap = 3
    if not from_wishes and len(items) == 1:
        anchor_label = str(items[0].get("label") or "")
        label_valid = bool(product_phrase(anchor_label, loose=True))
        if trusted or not label_valid:
            extracted_item = product or str(fallback_extract(query).get("item") or "")
        else:
            extracted_item = ""
        if product_noun(extracted_item) and not phrase_anchored(anchor_label, extracted_item, also):
            items[0]["label"] = extracted_item[:60]
            rebuilt = build_queries(extracted_item, [], also or None)
            items[0]["queries"] = rebuilt or [short_phrase(extracted_item, 5)]
            if also and also not in items[0]["queries"]:
                items[0]["queries"].append(also)
                items[0]["synonym"] = also
    for item in items:
        label = str(item.get("label") or "")
        syn = str(item.get("synonym") or "")
        raw_queries = item.get("queries") if isinstance(item.get("queries"), list) else []
        kept = [query for query in raw_queries if isinstance(query, str) and phrase_anchored(query, label, syn) and query_ok(query)]
        if not kept:
            kept = build_queries(label, [], syn or None) or [short_phrase(label, 4)]
        item["queries"] = [query for query in kept if query][:5]
        clean = product_phrase(label, query)
        if not clean:
            for candidate in raw_queries:
                clean = product_phrase(candidate, query) if isinstance(candidate, str) else ""
                if clean:
                    break
        if clean:
            item["product"] = clean
    pick = obj.get("pick")
    stock = obj.get("in_stock_only")
    return {
        "items": items,
        "budget": budget,
        "pick": pick if pick in ("cheapest", "any") else "cheapest",
        "in_stock_only": True if stock is None else bool(stock),
        "message_cap": max(0, min(4, int(cap))),
        "process": obj.get("process") if isinstance(obj.get("process"), list) else [],
        "chains": obj.get("chains") if isinstance(obj.get("chains"), list) else [],
        "from_model": True,
    }


def message_of(data: Any) -> dict[str, Any]:
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return {}
    return message if isinstance(message, dict) else {}


def tool_call_of(message: dict[str, Any]) -> tuple[str | None, dict[str, Any]]:
    calls = message.get("tool_calls") or []
    if not isinstance(calls, list) or not calls:
        return None, {}
    fn = calls[0].get("function") if isinstance(calls[0], dict) else None
    if not isinstance(fn, dict):
        return None, {}
    name = fn.get("name") if isinstance(fn.get("name"), str) else None
    raw = fn.get("arguments")
    if isinstance(raw, dict):
        args = raw
    else:
        parsed = parse_json_blob(raw)
        args = parsed if isinstance(parsed, dict) else {}
    return name, args


def _cell(text: str) -> Any:
    raw = text.strip()
    low = raw.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if re.fullmatch(r"-?\d+", raw):
        try:
            return int(raw)
        except ValueError:
            return raw
    return raw


def table_cells(text: Any) -> dict[str, str] | None:
    """Parse a 'name=value; name=value' attribute table into fields."""

    if not isinstance(text, str) or text.count("=") < 2 or ";" not in text:
        return None
    cells: dict[str, str] = {}
    for part in text.split(";"):
        piece = part.strip()
        if not piece:
            continue
        if "=" not in piece:
            return None
        key, value = piece.split("=", 1)
        key = key.strip()
        if not key or len(key) > 40:
            return None
        cells[key] = value.strip()
    return cells if len(cells) >= 2 else None


def pair_row(text: str) -> dict[str, Any] | None:
    """Parse one 'key: value | key: value' record. Return None when it has no id."""

    if not isinstance(text, str) or "|" not in text or text.count(":") < 2:
        return None
    row: dict[str, Any] = {}
    for part in text.split("|"):
        piece = part.strip()
        if ":" not in piece:
            return None
        key, value = piece.split(":", 1)
        key = key.strip()
        if not key:
            return None
        cells = table_cells(value.strip())
        row[key] = cells if cells else _cell(value)
    if row_id(row) is None:
        return None
    return row


def _pair_list(items: list[Any]) -> list[dict[str, Any]] | None:
    if not items or not all(isinstance(item, str) for item in items):
        return None
    parsed = [pair_row(item) for item in items]
    good = [row for row in parsed if isinstance(row, dict)]
    if not good:
        return None
    return good


def shallow_rows(obs: Any) -> list[dict[str, Any]]:
    lists: list[list[Any]] = []
    empty = False

    def walk(node: Any) -> None:
        nonlocal empty
        if isinstance(node, dict):
            for value in node.values():
                if isinstance(value, list):
                    if value and all(isinstance(item, dict) for item in value):
                        lists.append(value)
                    elif not value:
                        empty = True
                    else:
                        paired = _pair_list(value)
                        if paired:
                            lists.append(paired)
                        else:
                            walk(value)
                elif isinstance(value, dict):
                    walk(value)
        elif isinstance(node, list) and node and all(isinstance(item, dict) for item in node):
            lists.append(node)
        elif isinstance(node, list):
            paired = _pair_list(node)
            if paired:
                lists.append(paired)

    walk(obs)
    for rows in lists:
        if any(row_id(row) for row in rows):
            return [row for row in rows if isinstance(row, dict)]
    if lists:
        return [row for row in lists[0] if isinstance(row, dict)]
    if empty:
        return []
    if isinstance(obs, dict) and row_id(obs):
        return [obs]
    return []


def row_id(row: Any) -> str | None:
    if not isinstance(row, dict):
        return None
    for value in row.values():
        if isinstance(value, str) and _ID_EXACT.fullmatch(value):
            return value
    for value in row.values():
        if isinstance(value, dict):
            for inner in value.values():
                if isinstance(inner, str) and _ID_EXACT.fullmatch(inner):
                    return inner
    return None


def top_ints(row: dict[str, Any]) -> list[tuple[str, int]]:
    found = []
    for key, value in row.items():
        if isinstance(value, bool):
            continue
        if isinstance(value, int):
            found.append((key, value))
        elif isinstance(value, float) and value.is_integer():
            found.append((key, int(value)))
    return found


def top_bools(row: dict[str, Any]) -> list[tuple[str, bool]]:
    return [(key, value) for key, value in row.items() if isinstance(value, bool)]


def cursor_value(obs: Any) -> tuple[Any, bool]:
    if not isinstance(obs, dict):
        return None, False
    found: list[Any] = []
    for value in obs.values():
        if isinstance(value, (list, dict, bool, int, float)):
            continue
        if value is None or (isinstance(value, str) and not _ID_EXACT.fullmatch(value) and len(value) <= 200):
            found.append(value)
    if not found:
        return None, False
    tokens_only = [
        value.strip()
        for value in found
        if isinstance(value, str) and value.strip() and " " not in value.strip()
    ]
    if tokens_only:
        return tokens_only[0], True
    return found[0], True


def next_offset(obs: Any, current: int | None, count: int) -> int | None:
    """A whole number in the reply that equals the start just read plus the rows returned."""

    if not isinstance(obs, dict) or count <= 0:
        return None
    base = current if isinstance(current, int) and not isinstance(current, bool) else 0
    for key, value in obs.items():
        if re.search(r"count|total|tally|size|num|limit|per", str(key), re.I):
            continue
        if isinstance(value, int) and not isinstance(value, bool) and value == base + count and value > base:
            return value
    return None


def longest_string(obs: Any) -> str:
    best = ""

    def walk(node: Any) -> None:
        nonlocal best
        if isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node[:20]:
                walk(value)
        elif isinstance(node, str) and len(node) > len(best) and not _ID_EXACT.fullmatch(node):
            best = node

    walk(obs)
    return best


def classify_zero_observation(obs: Any, finished: bool) -> str:
    if finished:
        return "buy"
    if isinstance(obs, dict) and any(isinstance(value, list) for value in obs.values()):
        return "cart_view"
    if shallow_rows(obs):
        return "cart_view"
    if isinstance(obs, dict) and any(
        isinstance(value, (int, float)) and not isinstance(value, bool) for value in obs.values()
    ):
        return "budget"
    if problem_text(obs):
        return "buy"
    return "cart_view"


def _plain_read(obs: Any) -> str | None:
    """A number or a row list from a parameterless call. An ack is neither."""

    if not isinstance(obs, dict):
        return None
    if any(isinstance(value, (int, float)) and not isinstance(value, bool) for value in obs.values()):
        return "budget"
    if any(isinstance(value, list) for value in obs.values()) or shallow_rows(obs):
        return "cart_view"
    return None


def fallback_dont_care(reply: str) -> bool:
    content = tokens(reply) - _FUNCTION_WORDS
    return not content or content <= _NO_PREFERENCE


def reply_relaxes(reply: str) -> bool:
    """True when the shopper drops a preference instead of naming one."""

    text = str(reply or "")
    if _RELAX_RE.search(text):
        return True
    return fallback_dont_care(text)


def _option_named(opt: str, reply: str) -> bool:
    if not opt or not reply:
        return False
    if re.search(rf"\b(?:no|not|without|never)\s+{re.escape(opt)}\b", reply, re.I):
        return False
    return re.search(rf"\b{re.escape(opt)}\b", reply, re.I) is not None


def shopper_text(text: str) -> str:
    """Shopper-facing words. Identifiers and internal names are removed."""

    scrubbed = _ID_FIND.sub(" ", str(text or ""))
    scrubbed = _CODE_NAME.sub(" ", scrubbed)
    return " ".join(scrubbed.split())


def clean_note(text: str) -> str:
    scrubbed = shopper_text(text)
    return scrubbed or "The request could not be met with the stock that was checked."


def shorten_query(text: str, level: int) -> str:
    """Drop a leading word. The product noun at the end stays."""

    parts = [word for word in content_words(text) if word not in _PROCESS_WORDS]
    if len(parts) <= 1:
        phrase = " ".join(parts)
        return phrase if phrase_ok(phrase) else ""
    drop = min(max(level, 1), len(parts) - 1)
    phrase = " ".join(parts[drop:])
    return phrase if phrase_ok(phrase) else parts[-1]


_STEPS_RE = re.compile(r"\b(\d{1,3})\s+(?:more\s+)?(?:steps|actions|moves|tool\s+calls)\b", re.I)
_STEPS_CTX = re.compile(r"\b(?:you|get|got|have|has|allowed|limit|budget|most|more|within|total|altogether|only|exactly|up\s+to)\b", re.I)


def stated_steps(text: str) -> int | None:
    """The step count the shopper names as a limit, when one is named plainly."""

    found: list[int] = []
    for sentence in _sentence_parts(text or ""):
        if not _STEPS_CTX.search(sentence):
            continue
        for match in _STEPS_RE.finditer(sentence):
            count = int(match.group(1))
            if count >= 8:
                found.append(count)
    return min(found) if found else None


class Session:
    def __init__(self, problem_data: dict[str, Any]) -> None:
        env = problem_data.get("environment") if isinstance(problem_data, dict) else {}
        if not isinstance(env, dict):
            env = {}
        self.binding = dict(env.get("binding") or {})
        policy = env.get("policy_view") if isinstance(env.get("policy_view"), dict) else {}
        self.query = policy.get("query") if isinstance(policy.get("query"), str) else str(policy.get("query") or "")
        self.tools = parse_tools(policy.get("tools"))
        self.by_name = {tool.name: tool for tool in self.tools}
        try:
            self.max_steps = int(policy.get("max_steps") or 30)
        except (TypeError, ValueError):
            self.max_steps = 30
        said = stated_steps(self.query)
        if said is not None and said < self.max_steps:
            self.max_steps = said
        if self.max_steps < 1:
            self.max_steps = 1
        self.opening = policy.get("opening")
        self.step = 0
        self.finished = bool(policy.get("finished"))
        self.dialogue: list[dict[str, Any]] = []
        self.budget = RoleBudget()
        self.t0 = time.monotonic()
        self.order_by = self.t0 + ORDER_AT
        self.hard_stop = self.t0 + HARD_STOP
        self.deadline = self.hard_stop
        self.guard = RepeatGuard()
        self.seen: set[str] = set()
        self.roles, self.candidates = resolve_roles(self.tools)
        self.enum_meanings: dict[tuple[str, str, str], str] = {}
        self.plan = default_plan(self.query)
        self.lines: list[Line] = []
        self.endgame = False
        self.cart: dict[str, int] = {}
        self.cart_dirty = False
        self.pending_check: tuple[Line, Any, str, int] | None = None
        self.views_sent = 0
        self.asks_sent = 0
        self.ask_target = 0
        self.buy_failures = 0
        self.buy_blocked = False
        self.recover_ids: set[str] = set()
        self.shift_tries = 0
        self.repair_tries = 0
        self.judged: set[str] = set()
        self.clashes: set[str] = set()
        self.repair_cart = False
        self.empty_close: set[str] = set()
        self.decline_blocked = False
        self.basket_sent = False
        self.stalls = 0
        self.added_once = False
        self.extract: dict[str, Any] = fallback_extract(self.query)
        self.timed_out: set[str] = set()
        self.attributes: list[str] = []
        self.switch_miss: set[str] = set()
        self.terminal_sent = False
        self.terminal_tried: set[str] = set()
        self.title_index: dict[str, list[Product]] = {}
        self.sold_titles: set[str] = set()
        self.strict = strict_request(self.query)
        self.calls = 0
        self.rescues = 0
        self.decide_ok: set[str] = set()
        self.decline_reasons: dict[str, int] = {}
        self.lane_calls: dict[str, int] = {"light": 0, "heavy": 0, "spare": 0}
        self.ask_events = 0
        self.decline_overrides = 0
        self.question_props: dict[str, int] = {}
        self.decide_runs = 0
        self.veto_counts: dict[str, int] = {}
        self.drop_reasons: dict[str, int] = {}
        self.decide_reruns = 0
        self.open_mark: set[str] = set()
        self.row_sniffs = 0
        self.pages_primed = 0
        self.basket_reviews = 0
        self.refuse_sweeps = 0
        self.set_asides = 0
        self.better_switches = 0
        self.plan_version = 0
        self.basket_review_key = ""
        self.basket_verdicts: dict[str, bool] = {}
        self.basket_switched: set[str] = set()
        self.review_rejected: set[str] = set()
        self.review_picks: list[str] = []
        self.refuse_candidates: list[str] = []
        self.refuse_sweep_marks: set[str] = set()
        self.refuse_open_rounds = 0
        self.sweep_adopted: set[str] = set()
        self.sweep_trusted: set[str] = set()
        self._replan_depth = 0
        self.shopper_probe = ShopperProbe(self)
        self._bind_pointers()

    def _bind_pointers(self) -> None:
        seal_roles(self.tools, self.roles)
        label_zero_closers(self.tools, self.roles)

        def named(role: str) -> list[Tool]:
            return [tool for tool in self.tools if self.roles.get(tool.name) == role]

        self.search_tools = named("search")
        self.inspect = [tool for tool in self.tools if self.roles.get(tool.name) in ("open", "offer")]
        self.compare_tool = next(iter(named("compare")), None)
        self.ask_tool = next(iter(named("ask")), None)
        self.cart_tool = next(iter(named("cart")), None)
        self.view_tool = next(iter(named("cart_view")), None)
        self.budget_tool = next(iter(named("budget")), None)
        self.finish_tool = next(iter(named("finish")), None)
        self.buy_tool = next(iter(named("buy")), None) or self.finish_tool
        self.refuse_tool = next(iter(named("refuse")), None) or self.finish_tool
        self.cart_enum = None
        self.cart_style = "line"
        if self.cart_tool:
            for param in self.cart_tool.params.values():
                if param.kind == "obj_array":
                    self.cart_style = "basket"
                if param.kind == "enum":
                    self.cart_enum = param
        self.ask_param = None
        if self.ask_tool:
            texts = [p for p in self.ask_tool.params.values() if p.kind == "text"]
            self.ask_param = texts[0] if texts else None
        self.compare_max = 8
        self.compare_min = 1
        if self.compare_tool:
            for param in self.compare_tool.params.values():
                if param.kind == "str_array":
                    self.compare_max = param.max_items or 8
                    self.compare_min = param.min_items or 1

    def _real_close_sent(self) -> bool:
        if not self.finished:
            return False
        for step in self.dialogue:
            if step.get("content") not in ("buy", "decline"):
                continue
            call = (step.get("tool_call") or {}).get("function") or {}
            name = call.get("name")
            tool = self.by_name.get(name) if isinstance(name, str) else None
            if tool is None or tally_read(tool):
                continue
            return True
        return False

    def _enum_for(self, tool: Tool, meaning: str) -> Any:
        self._fill_finish_gaps()
        for param in tool.params.values():
            if param.kind != "enum" or not param.enum:
                continue
            for value in param.enum:
                if finish_meaning(str(value), tool, param) == meaning or self._meaning(tool, param, value) == meaning:
                    self._fill_meaning(tool, param, value, meaning)
                    return value
        for param in tool.params.values():
            if param.kind != "enum" or not param.enum:
                continue
            if meaning == "buy":
                return param.enum[0]
            if len(param.enum) > 1:
                return param.enum[-1]
            return param.enum[0]
        return None

    def _fallback_intent(self, meaning: str) -> dict[str, Any] | None:
        seal_roles(self.tools, self.roles)
        self._bind_pointers()
        if meaning == "buy":
            tool = self.buy_tool or self.finish_tool
        else:
            tool = self.refuse_tool or self.finish_tool or self.buy_tool
        if tool is None or tally_read(tool):
            ranked = [item for item in self.tools if closer_score(item) >= 4]
            tool = ranked[0] if ranked else None
        if tool is None or tally_read(tool):
            return None
        mode = None
        if any(param.kind == "enum" and param.enum for param in tool.params.values()):
            mode = self._enum_for(tool, "buy" if meaning == "buy" else "stop")
        op = "buy" if meaning == "buy" else "decline"
        note = self._sentence("buy" if meaning == "buy" else "stop")
        return {"op": op, "tool": tool.name, "mode": mode, "note": note, "text": note}

    def _force_close(self) -> None:
        """One checkout or decline on any exit, including a timeout."""

        if self.finished or not self.tools or self._real_close_sent():
            return
        seal_roles(self.tools, self.roles)
        self._bind_pointers()
        self._fill_finish_gaps()
        self._accept_unseen_add()
        for line in self.lines:
            line.paging_done = True
            if line.chosen is None:
                line.chosen = self._choose(line)
            if line.chosen is not None and not self._final_pass(line):
                line.blocked.add(line.chosen.id)
                line.chosen = self._choose(line)
        qualifying = [
            line
            for line in self.lines
            if line.chosen is not None
            and line.chosen.id not in line.blocked
            and line.chosen.stock is not False
            and self._qualifies(line.chosen, line)
            and requirement_status(line.chosen, line) != "no"
        ]
        whole = bool(self.lines) and len(qualifying) == len(self.lines)
        held = any(line.held for line in self.lines)
        if whole and qualifying and not held and self.cart_tool is not None and self.step < self.max_steps:
            line = qualifying[0]
            verb = self._next_verb(line)
            added = self._send(
                {
                    "op": "add",
                    "tool": self.cart_tool.name,
                    "lines": [
                        {"id": item.chosen.id, "qty": item.qty}
                        for item in qualifying
                        if item.chosen is not None
                    ],
                    "verb": verb,
                    "line": line,
                },
                force=True,
            )
            if added:
                self._accept_unseen_add()
                for item in qualifying:
                    if item.chosen is not None:
                        item.held = True
                self.pending_check = None
                self.cart_dirty = False
            held = any(item.held for item in self.lines)
        if self.finished or self._real_close_sent():
            return
        if whole and qualifying and held and not self._budget_impossible():
            intent = self._fallback_intent("buy")
        else:
            intent = self._fallback_intent("stop")
        if intent is not None:
            self._send(intent, force=True)

    def run(self) -> list[dict[str, Any]]:
        if not self.tools:
            return self.dialogue
        if not self.finished:
            try:
                self._drive()
            except Exception:
                pass
        if not self.finished:
            try:
                self._ensure_terminal()
            except Exception:
                pass
        if not self.finished and not self._real_close_sent():
            try:
                self._force_close()
            except Exception:
                pass
        # A refused checkout is answered by fixing the cart, then closing again.
        for _ in range(3):
            if self.finished or not self.repair_cart or self.buy_blocked:
                break
            if self.step >= self.max_steps - 2 or time.monotonic() >= self.hard_stop:
                break
            try:
                self._loop()
            except Exception:
                pass
            if not self.finished:
                try:
                    self._ensure_terminal()
                except Exception:
                    pass
            if not self.finished and not self._real_close_sent():
                try:
                    self._force_close()
                except Exception:
                    pass
        try:
            print(
                "episode_stats",
                {
                    "calls": self.calls,
                    "lane_calls": dict(self.lane_calls),
                    "asks": self.asks_sent,
                    "ask_events": self.ask_events,
                    "decline_reasons": dict(self.decline_reasons),
                    "decline_overrides": self.decline_overrides,
                    "question_props": dict(self.question_props),
                    "decide_runs": self.decide_runs,
                    "decide_reruns": self.decide_reruns,
                    "veto_counts": dict(self.veto_counts),
                    "drop_reasons": dict(self.drop_reasons),
                    "decide_ok": len(self.decide_ok),
                    "row_sniffs": self.row_sniffs,
                    "pages_primed": self.pages_primed,
                    "basket_reviews": self.basket_reviews,
                    "refuse_sweeps": self.refuse_sweeps,
                    "set_asides": self.set_asides,
                    "better_switches": self.better_switches,
                    "asks_sent": self.asks_sent,
                },
            )
        except Exception:
            pass
        return self.dialogue

    def _drive(self) -> None:
        self._ask_roles()
        self._bind_pointers()
        self._ask_extract()
        self._ask_brief()
        self._apply_extract()
        self._build_lines()
        self._seed_refs()
        if self.opening is not None:
            self._ingest(self.opening, "open", None)
        if self.budget_tool and not self.budget_tool.params and not tally_read(self.budget_tool):
            self._send({"op": "budget", "tool": self.budget_tool.name})
        self._loop()

    def _loop(self) -> None:
        guard_loops = 0
        hold = 1 if self.max_steps <= 3 else 2
        while (
            not self.finished
            and self.step < self.max_steps - hold
            and guard_loops < self.max_steps + 8
        ):
            guard_loops += 1
            self._mark_endgame()
            intent = self._plan()
            if intent is None:
                break
            sent = self._send(intent)
            if sent:
                self.stalls = 0
            else:
                self.stalls += 1
                self._skip(intent)
                if self.stalls >= 8:
                    self.endgame = True
                    if self.stalls >= 12:
                        break

    def _ensure_terminal(self) -> None:
        """One checkout or one decline on every exit, including a normal return."""

        if self.finished or not self.tools:
            return
        self._bind_pointers()
        assign_closing(self.tools, self.roles)
        self._bind_pointers()
        self._fill_finish_gaps()
        self._accept_unseen_add()
        self.endgame = True
        for line in self.lines:
            line.paging_done = True
            line.rescan = False
            if line.chosen is not None and not self._qualifies(line.chosen, line):
                line.chosen = None
            if line.chosen is None:
                line.chosen = self._choose(line)
        for _ in range(8):
            if self.finished or self.step >= self.max_steps:
                return
            pending = [
                line
                for line in self.lines
                if line.chosen is not None
                and not line.held
                and line.chosen.stock is not False
                and line.chosen.id in self.recover_ids
            ]
            if pending and self.cart_tool is not None and self.step < self.max_steps:
                line = pending[0]
                verb = self._next_verb(line)
                added = self._send(
                    {
                        "op": "add",
                        "tool": self.cart_tool.name,
                        "lines": [{"id": line.chosen.id, "qty": line.qty} for line in pending if line.chosen is not None],
                        "verb": verb,
                        "line": line,
                    }
                )
                if added:
                    self._accept_unseen_add()
                    for item in pending:
                        if item.chosen is not None:
                            item.held = True
                    self.pending_check = None
                    self.cart_dirty = False
                    continue
                self.recover_ids.clear()
            intent = self._close_intent()
            if intent is None:
                return
            if not self._send(intent):
                name = intent.get("tool")
                if isinstance(name, str):
                    self.terminal_tried.add(name)
                if intent.get("op") not in ("buy", "decline"):
                    self._skip(intent)
                continue
            if self.finished:
                return
            if intent.get("op") not in ("buy", "decline"):
                continue
            name = intent.get("tool")
            tool = self.by_name.get(name) if isinstance(name, str) else None
            if isinstance(name, str):
                repaired = intent.get("op") == "buy" and self.repair_cart and not self.buy_blocked
                if repaired:
                    self.terminal_tried.discard(name)
                    continue
                self.terminal_tried.add(name)
            if tool is not None and tool.params and self.roles.get(tool.name) in ("buy", "refuse", "finish"):
                self.roles[tool.name] = "unknown"
                self._bind_pointers()
                assign_closing(self.tools, self.roles)
                self._bind_pointers()
            continue

    def _elapsed(self) -> float:
        return time.monotonic() - self.t0

    def _time_low(self) -> bool:
        """Extra recovery stops at the order mark so the finish still fits."""

        return time.monotonic() >= self.order_by

    def _mark_endgame(self) -> None:
        left = self.max_steps - self.step
        # Leave room for a contents check and checkout before the step budget ends.
        if left <= 8 or time.monotonic() >= self.order_by:
            self.endgame = True
        if self.endgame:
            for line in self.lines:
                if left <= 2 or self._search_settled(line):
                    if line.pool or line.pages_fetched or left <= 2:
                        line.paging_done = True
                        if line.rescan:
                            line.rescan = False
                            line.rescanned = True
                        if line.chosen is None and line.pool:
                            self._ensure_decided(line)
                            line.chosen = self._choose(line)

    def _capped(self) -> bool:
        return self.calls >= _CALL_CAP

    def _enter_cap(self) -> None:
        """At the model-call ceiling the episode only finishes: no more asking or extra reads."""

        self.endgame = True
        self.order_by = min(self.order_by, time.monotonic())
        for line in self.lines:
            line.paging_done = True
            line.rescan = False

    def _complete(
        self,
        role: str,
        messages: list[dict[str, Any]],
        tools: list[Tool] | None,
        force: str | None,
        lanes: tuple[str, ...] | None = None,
    ) -> Any:
        if self._capped() and role != "decide":
            self._enter_cap()
            return None
        if role != "decide" and (
            not self.budget.allow(role) or time.monotonic() >= self.hard_stop or role in self.timed_out
        ):
            return None
        if role == "decide" and not self.budget.allow(role) and self.budget.used.get(role, 0) >= _ROLE_BUDGET.get(role, 2):
            return None
        lanes = lanes or _LANE_ORDER.get(role, ("light",))
        if role == "judge" and not self.budget.used.get("judge"):
            lanes = ("heavy", "light")
        closing = role in ("final", "repair", "decide")
        for lane in lanes:
            client = CLIENTS[lane]
            span = float(client.timeout)
            if role in ("final", "decide"):
                span *= max(1, int(getattr(client, "max_retries", 1) or 1))
            if not model_room(self._elapsed(), span, closing=closing or role == "fill" and self.endgame):
                continue
            body: dict[str, Any] = {
                "model": MODELS[lane],
                "messages": messages,
                "temperature": 0,
            }
            if tools:
                body["tools"] = [openai_tool(tool) for tool in tools]
                if force:
                    body["tool_choice"] = {"type": "function", "function": {"name": force}}
                else:
                    body["tool_choice"] = "auto"
            started = time.monotonic()
            data = None
            rate_hit = False
            try:
                if hasattr(client, "post_verbose"):
                    result = client.post_verbose("/inference/chat/completions", json_data=body)
                    data = result.data if result is not None else None
                    err = getattr(result, "error", None) if result is not None else None
                    if data is None and isinstance(err, dict) and err.get("status") == 429:
                        rate_hit = True
                else:
                    data = client.post("/inference/chat/completions", json_data=body)
            except Exception as exc:
                data = None
                text = str(exc)
                if "429" in text:
                    rate_hit = True
            waited = time.monotonic() - started
            self.budget.hit(role)
            self.calls += 1
            self.lane_calls[lane] = self.lane_calls.get(lane, 0) + 1
            if data:
                return data
            if rate_hit:
                delay = float(getattr(client, "rate_limit_retry_delay", 0.35) or 0.35)
                time.sleep(min(delay, 0.8) * (0.5 + random.random()))
                continue
            if lane == "light" and role == "fill":
                time.sleep(0.02 + random.random() * 0.05)
            if role in ("judge", "final") and waited >= 0.8 * float(client.timeout):
                # A slow reader is not asked again: the rule checks decide this step.
                self.timed_out.add(role)
                self.budget.used[role] = max(self.budget.used.get(role, 0), _ROLE_BUDGET.get(role, 1))
                return None
            time.sleep(random.random() * 0.05)
        return None

    def _ask_roles(self) -> None:
        payload = {
            "task": "roles",
            "tools": [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "candidates": sorted(self.candidates.get(tool.name, set())),
                    "parameters": tool.schema,
                }
                for tool in self.tools
            ],
        }
        data = self._complete(
            "roles",
            [
                {"role": "system", "content": _GUIDE_ROLES},
                {"role": "user", "content": json.dumps(payload)},
            ],
            None,
            None,
        )
        parsed = parse_json_blob((message_of(data).get("content") if data else "") or "")
        if not isinstance(parsed, dict):
            assign_closing(self.tools, self.roles)
            seal_roles(self.tools, self.roles)
            self._bind_pointers()
            return
        roles = parsed.get("roles")
        if isinstance(roles, dict):
            for name, role in roles.items():
                if not isinstance(name, str) or not isinstance(role, str):
                    continue
                if role not in _ROLE_NAMES:
                    continue
                choices = self.candidates.get(name) or set()
                if _role_fits(role, choices):
                    self.roles[name] = role
        enums = parsed.get("enums")
        if isinstance(enums, dict):
            for tool_name, params in enums.items():
                tool = self.by_name.get(tool_name)
                if tool is None or not isinstance(params, dict):
                    continue
                for param_name, mapping in params.items():
                    param = tool.params.get(param_name)
                    if param is None or not param.enum or not isinstance(mapping, dict):
                        continue
                    for value, meaning in mapping.items():
                        if value in param.enum and meaning in _MEANINGS:
                            self.enum_meanings[(tool.name, param.name, str(value))] = str(meaning)
        self._learn_local_meanings()
        assign_closing(self.tools, self.roles)
        seal_roles(self.tools, self.roles)
        self._bind_pointers()

    def _fill_meaning(self, tool: Tool, param: Param, value: Any, meaning: str | None) -> None:
        if meaning not in _MEANINGS:
            return
        key = (tool.name, param.name, str(value))
        if key not in self.enum_meanings:
            self.enum_meanings[key] = str(meaning)

    def _learn_local_meanings(self) -> None:
        for tool in self.tools:
            role = self.roles.get(tool.name)
            choices = self.candidates.get(tool.name) or set()
            for param in tool.params.values():
                if param.kind != "enum" or not param.enum:
                    continue
                if "search" in choices or role == "search":
                    for value in param.enum:
                        bias = mode_bias(str(value))
                        if bias == "text":
                            self._fill_meaning(tool, param, value, "text")
                        elif bias == "group":
                            self._fill_meaning(tool, param, value, "other")
                if role in ("finish", "buy", "refuse") or ("finish" in choices and "search" not in choices):
                    for value in param.enum:
                        self._fill_meaning(tool, param, value, finish_meaning(str(value), tool, param))

    def _fill_finish_gaps(self) -> None:
        tool = self.finish_tool or self.buy_tool or self.refuse_tool
        if tool is None:
            return
        for param in tool.params.values():
            if param.kind != "enum" or not param.enum or len(param.enum) < 2:
                continue
            for value in param.enum:
                meaning = finish_meaning(str(value), tool, param)
                if meaning in ("buy", "stop"):
                    self._fill_meaning(tool, param, value, meaning)
            have = {self._meaning(tool, param, value) for value in param.enum}
            free = [value for value in param.enum if self._meaning(tool, param, value) not in ("buy", "stop")]
            if "buy" not in have and free:
                self.enum_meanings[(tool.name, param.name, str(free.pop(0)))] = "buy"
                have.add("buy")
            if "stop" not in have and free:
                self.enum_meanings[(tool.name, param.name, str(free.pop(0)))] = "stop"

    def _ask_extract(self) -> None:
        payload: dict[str, Any] = {"task": "extract", "request": self.query}
        parsed = None
        loose = None
        attempts = 0
        for lane in ("light", "heavy"):
            if attempts >= 2 or self._capped() or not self.budget.allow("extract"):
                break
            client = CLIENTS[lane]
            if not model_room(self._elapsed(), float(client.timeout), closing=False):
                break
            messages = [
                {"role": "system", "content": _GUIDE_EXTRACT},
                {"role": "user", "content": json.dumps(payload)},
            ]
            try:
                data = client.post(
                    "/inference/chat/completions",
                    json_data={"model": MODELS[lane], "messages": messages, "temperature": 0},
                )
            except Exception:
                data = None
            self.budget.hit("extract")
            self.calls += 1
            attempts += 1
            content = (message_of(data).get("content") if data else "") or ""
            blob = parse_json_blob(content) if content.strip() else None
            if not isinstance(blob, dict):
                blob = recover_cut_json(content)
            if isinstance(blob, dict):
                loose = blob
                if _model_product(blob, self.query):
                    parsed = blob
                    break
                rejected = blob.get("product") if isinstance(blob.get("product"), str) else blob.get("item")
                payload = {
                    "task": "extract",
                    "request": self.query,
                    "rejected": rejected if isinstance(rejected, str) else "",
                    "note": "That product was not an item to buy. Reply again: product is the thing itself in two to four words, never an attribute name or a filler word.",
                }
            else:
                payload = {
                    "task": "extract",
                    "request": self.query,
                    "note": "The reply was not usable. Reply with one JSON object that has product and key_attrs.",
                }
        chosen = parsed if parsed is not None else loose
        self.extract = parse_extract(chosen, self.query) if chosen is not None else fallback_extract(self.query)

    def _apply_extract(self) -> None:
        extracted = self.extract or fallback_extract(self.query)
        self.attributes = list(extracted.get("key_attrs") or extracted.get("attributes") or [])[:1]
        product = str(extracted.get("product") or extracted.get("item") or "")
        category = str(extracted.get("category") or "")
        items = self.plan.get("items") or []
        if len(items) == 1 and product:
            row = items[0]
            label = str(row.get("label") or "")
            keep_label = not extracted.get("from_model") and bool(product_phrase(label, loose=True))
            if not keep_label:
                queries = build_queries(product, self.attributes, extracted.get("synonym"), category)
                if queries:
                    row["queries"] = queries
                    row["label"] = product[:60]
                    row["product"] = product
                    row["category"] = category
                    if extracted.get("synonym"):
                        row["synonym"] = extracted["synonym"]
                    if extracted.get("from_model") and extracted.get("quantity") and not self.plan.get("from_model"):
                        row["qty"] = max(1, min(10, int(extracted["quantity"])))
            elif category:
                row["category"] = category
        elif items and not self.plan.get("from_model"):
            for row in items:
                cleaned = [short_phrase(q, 5) for q in row.get("queries") or []]
                cleaned = [q for q in cleaned if q and query_ok(q)]
                if cleaned:
                    row["queries"] = cleaned
                    row["label"] = (row.get("label") or cleaned[0])[:60]
        if (
            self.plan.get("budget") is None
            and isinstance(extracted.get("budget"), int)
            and extracted["budget"] >= 50
        ):
            self.plan["budget"] = {"amount": extracted["budget"], "scope": "total"}

    def _classify_switch(self, tool: Tool, switch: Param) -> str | None:
        payload = {
            "task": "switch",
            "tool": tool.name,
            "parameter": switch.name,
            "values": list(switch.enum or []),
        }
        data = self._complete(
            "switch",
            [
                {"role": "system", "content": _GUIDE_SWITCH},
                {"role": "user", "content": json.dumps(payload)},
            ],
            None,
            None,
        )
        parsed = parse_json_blob((message_of(data).get("content") if data else "") or "")
        if not isinstance(parsed, dict):
            return None
        chosen = parsed.get("text")
        if isinstance(chosen, str) and chosen in (switch.enum or []):
            self.enum_meanings[(tool.name, switch.name, chosen)] = "text"
            groups = parsed.get("group")
            if isinstance(groups, list):
                for value in groups:
                    if isinstance(value, str) and value in (switch.enum or []) and value != chosen:
                        self.enum_meanings[(tool.name, switch.name, value)] = "other"
            return chosen
        return None

    def _text_mode(self, tool: Tool, switch: Param | None, avoid: set[Any] | None = None) -> Any:
        if switch is None or not switch.enum:
            return None
        blocked = avoid or set()
        values = [value for value in switch.enum if value not in blocked]
        if not values:
            return None
        labeled = [value for value in values if self._meaning(tool, switch, value) == "text"]
        if labeled:
            return labeled[0]
        plain = [
            value
            for value in values
            if self._meaning(tool, switch, value) != "other" and mode_bias(str(value)) != "group"
        ]
        if plain:
            return plain[0]
        if tool.name not in self.switch_miss:
            self.switch_miss.add(tool.name)
            learned = self._classify_switch(tool, switch)
            if learned in values and mode_bias(str(learned)) != "group":
                self._fill_meaning(tool, switch, learned, "text")
                return learned
        return None

    def _group_mode(self, tool: Tool, switch: Param | None) -> Any:
        if switch is None or not switch.enum:
            return None
        text_mode = self._text_mode(tool, switch)
        others = [value for value in switch.enum if value != text_mode]
        marked = [value for value in others if self._meaning(tool, switch, value) == "other" or mode_bias(str(value)) == "group"]
        if marked:
            return marked[0]
        unknown = [value for value in others if mode_bias(str(value)) != "text"]
        return unknown[0] if unknown else None

    def _ask_brief(self) -> None:
        payload = {"task": "brief", "request": self.query}
        data = self._complete(
            "brief",
            [
                {"role": "system", "content": _GUIDE_BRIEF},
                {"role": "user", "content": "JOB read_request\n" + json.dumps(payload)},
            ],
            None,
            None,
        )
        raw_brief = (message_of(data).get("content") if data else "") or ""
        parsed = parse_json_blob(raw_brief)
        self.plan = parse_plan(
            parsed,
            self.query,
            str(self.extract.get("product") or ""),
            bool(self.extract.get("from_model")),
        )

    def _build_lines(self) -> None:
        self.lines = []
        for item in self.plan["items"]:
            line = Line(item["label"], item["musts"], item["qty"], item["queries"])
            line.synonym = str(item.get("synonym") or "")
            line.category = str(item.get("category") or "")
            if item.get("product"):
                line.base_query = str(item["product"])
            line.hints = request_hints(self.query, self._core_word(line))
            self._ensure_second_phrasing(line)
            self._anchor_queries(line)
            self._arm_search(line)
            self.lines.append(line)
        self._cap_quantities()
        self._attach_requirements()
        cap = self.plan["message_cap"]
        if self.ask_tool and cap > 0 and self.lines:
            # GRAFT:SHOPPER_PROBE — hard cap of two shopper messages.
            self.ask_target = min(2, cap, max(1, len(self.lines)))
        else:
            self.ask_target = 0
        self.shopper_probe = ShopperProbe(self)
    def _line_text(self, line: Line) -> str:
        """The request sentences that talk about this line. A lone line takes the whole request."""

        sentences = _sentence_parts(self.query) or [self.query]
        if len(self.lines) == 1:
            return " ".join(sentences)
        noun = self._core_word(line)
        pieces: list[str] = []
        for sentence in sentences:
            for piece in re.split(r";|\bthen\b|\band\s+(?=\d)|(?<=\w)\s+(?=\d+\s*x\s)", sentence, flags=re.I):
                pieces.append(re.sub(r"\s+and\s+(?=the\s)", ", ", piece))
        picked = [s for s in pieces if noun and same_word(noun, tokens(s))]
        return ". ".join(picked)

    def _shared_traits(self) -> list[str]:
        """A brand that applies across every line, in a sentence that names no single item."""

        if len(self.lines) < 2:
            return []
        nouns = [self._core_word(line) for line in self.lines]
        found: list[str] = []
        for sentence in _sentence_parts(self.query):
            if _processish(sentence) or any(noun and same_word(noun, tokens(sentence)) for noun in nouns):
                continue
            for trait in parse_traits(sentence):
                prop, value = split_constraint(trait)
                plain = _plain_trait(trait)
                if plain and prop.lower().split()[-1:] == ["brand"] and len(prop.split()) <= 2 and plain not in found:
                    found.append(plain)
        return found

    def _attach_requirements(self) -> None:
        """Numeric caps and stated traits from the request. A raw brief is not a query."""

        shared = self._shared_traits()
        if self.plan.get("from_model"):
            for line in self.lines:
                raw_musts = list(line.musts)
                line.musts = [must for must in raw_musts if usable_must(must)]
                for must in raw_musts:
                    line.bounds.extend(parse_bounds(must))
                for bound in parse_bounds(self.query):
                    if not bound.prop or bound.prop in _PRICE_WORDS:
                        line.bounds.append(bound)
                for bound in parse_bounds(self._line_text(line)):
                    if bound.prop and bound.prop not in _PRICE_WORDS:
                        line.bounds.append(bound)
                for trait in parse_traits(self._line_text(line)):
                    plain = _plain_trait(trait)
                    if plain and plain not in line.musts:
                        line.musts.append(plain)
                for plain in shared:
                    if plain not in line.musts and not any(split_constraint(m)[0].lower() == split_constraint(plain)[0].lower() for m in line.musts):
                        line.musts.append(plain)
                line.hard_musts = list(line.musts)
            for line in self.lines:
                self._ground_line(line)
            self._stamp_need_origins()
            return
        sentences = _sentence_parts(self.query) or [self.query]
        for line in self.lines:
            raw_musts = list(line.musts)
            line.musts = [must for must in raw_musts if usable_must(must)]
            for must in raw_musts:
                line.bounds.extend(parse_bounds(must))
            noun = ""
            bits = [word for word in content_words(line.label) if word not in _PROCESS_WORDS]
            if bits:
                noun = bits[-1]
            picked = []
            for sentence in sentences:
                if len(self.lines) == 1 or (noun and noun in sentence.lower()):
                    picked.append(sentence)
            blob = " ".join(picked or sentences)
            for bound in parse_bounds(blob):
                line.bounds.append(bound)
            for trait in parse_traits(blob):
                if usable_must(trait) and trait not in line.musts:
                    line.musts.append(trait)
            for plain in shared:
                if plain not in line.musts and not any(split_constraint(m)[0].lower() == split_constraint(plain)[0].lower() for m in line.musts):
                    line.musts.append(plain)
            if len(self.lines) == 1:
                for attr in self.attributes:
                    text = str(attr).strip()
                    if usable_must(text) and text not in line.musts and text not in line.prefs:
                        line.prefs.append(text)
                    for bound in parse_bounds(text):
                        line.bounds.append(bound)
        for line in self.lines:
            line.hard_musts = list(line.musts)
        for line in self.lines:
            self._ground_line(line)
        self._stamp_need_origins()

    def _stamp_need_origins(self) -> None:
        for line in self.lines:
            for need in list(line.musts) + list(line.hard_musts):
                if need not in line.need_origin:
                    line.need_origin[need] = "firm_request"

    def _cap_quantities(self) -> None:
        caps: list[int] = []
        if self.cart_tool is None:
            return
        for param in self.cart_tool.params.values():
            if param.kind == "int" and isinstance(param.maximum, (int, float)):
                caps.append(int(param.maximum))
            if param.kind == "obj_array":
                props = param.items.get("properties") if isinstance(param.items, dict) else {}
                if isinstance(props, dict):
                    for schema in props.values():
                        if isinstance(schema, dict) and schema.get("type") in ("integer", "number"):
                            maximum = schema.get("maximum")
                            if isinstance(maximum, (int, float)) and not isinstance(maximum, bool):
                                caps.append(int(maximum))
        if not caps:
            return
        ceiling = min(caps)
        for line in self.lines:
            line.qty = max(1, min(line.qty, ceiling))

    def _is_wider(self, line: Line, text: str) -> bool:
        """True for the broad category word, which is only tried when nothing was found at all."""

        core = self._core_word(line) or ""
        wider = " ".join(content_words(line.category or "")) or category_of(core)
        return bool(wider) and " ".join(content_words(text)) == wider and wider != core

    def _ensure_second_phrasing(self, line: Line) -> None:
        broader = _broader_phrase(line.base_query or line.label)
        if not broader or broader in line.queries or self._is_wider(line, broader):
            return
        if line.queries:
            line.queries.insert(1, broader)
        else:
            line.queries.append(broader)

    def _arm_search(self, line: Line) -> None:
        tool = self._search_tool(line)
        if tool is None or not phrase_ok(line.query):
            line.paging_done = True
            line.exhausted = True
            line.query = line.query if phrase_ok(line.query) else ""
            return
        _phrase, switch, _cursor, _group = search_layout(tool)
        if switch is not None and switch.enum:
            line.modes = [self._text_mode(tool, switch)]
        else:
            line.modes = [None]
        line.mode_index = 0
        ints = [p for p in tool.params.values() if p.kind == "int" and not _qty_int(p)]
        texts = [p for p in tool.params.values() if p.kind == "text" and not p.required]
        if texts and not ints:
            line.paging = "cursor"
        elif ints:
            line.paging = "page"
            line.page_start = int(ints[0].minimum) if ints[0].minimum is not None else 1
            line.page = line.page_start
        else:
            line.paging = "none"

    def _search_tool(self, line: Line) -> Tool | None:
        if not self.search_tools:
            return None
        index = min(line.tool_index, len(self.search_tools) - 1)
        return self.search_tools[index]

    def _meaning(self, tool: Tool | None, param: Param | None, value: Any) -> str | None:
        if tool is None or param is None:
            return None
        return self.enum_meanings.get((tool.name, param.name, str(value)))

    def _ordered_verbs(self) -> list[Any]:
        if self.cart_enum is None or not self.cart_enum.enum or self.cart_tool is None:
            return []
        values = list(self.cart_enum.enum)
        adds = [value for value in values if self._meaning(self.cart_tool, self.cart_enum, value) == "add"]
        rest = [value for value in values if value not in adds]
        rest.sort(key=lambda value: self._meaning(self.cart_tool, self.cart_enum, value) == "remove")
        return adds + rest

    def _finish_value(self, meaning: str) -> Any:
        self._fill_finish_gaps()
        tool = self.finish_tool or self.buy_tool
        if tool is None:
            return None
        for param in tool.params.values():
            if param.kind != "enum" or not param.enum:
                continue
            for value in param.enum:
                if self._meaning(tool, param, value) == meaning:
                    return value
        return None

    def _plan(self) -> dict[str, Any] | None:
        # A zero-argument checkout is not called while the cart is empty.
        # Discovery of a contents tool waits until a mutation has been accepted.
        if self.added_once and self.view_tool is None and not self.finished and not self._more_adds():
            zero = self._next_zero()
            if zero is not None:
                return {"op": "probe", "tool": zero.name}
            self._accept_unseen_add()
        if self.pending_check and self.view_tool and self.views_sent < 6:
            return {"op": "view", "tool": self.view_tool.name}
        self._promote_terminal()
        repair = self._remove_repair()
        if repair is not None:
            return repair
        for line in self.lines:
            if line.ref_query and not line.chain_done and not self.endgame:
                tool = self._search_tool(line)
                if tool is not None:
                    mode = line.modes[line.mode_index] if line.modes else None
                    return {
                        "op": "search",
                        "tool": tool.name,
                        "text": line.ref_query,
                        "cursor": None,
                        "page": line.page_start,
                        "mode": mode,
                        "line": line,
                        "chain": True,
                    }
            if not line.paging_done and not (self.endgame and self._search_settled(line)):
                return self._search_intent(line)
            if not self.endgame:
                grouped = self._group_intent(line)
                if grouped is not None:
                    return grouped
            self._queue_opens(line)
            self._verify_open(line)
            if line.open_at < len(line.opens) and (not self.endgame or (line.open_at == 0 and not self._time_low())):
                tool_name, pid = line.opens[line.open_at]
                return {"op": "open", "tool": tool_name, "ids": [pid], "line": line}
            if line.compares and not self.endgame:
                ids = line.compares[0]
                return {"op": "compare", "tool": self.compare_tool.name, "ids": ids, "line": line}
            self._ensure_decided(line)
            # GRAFT:SHOPPER_PROBE — interview lanes (Part C worker)
            probe_intent = self.shopper_probe.next_intent(line)
            if probe_intent is not None:
                return probe_intent
            if (
                line.decide
                and line.decide.get("action") == "ask"
                and self.ask_tool
                and not line.asked
                and not self._time_low()
                and self.asks_sent < self.ask_target
                and self.asks_sent < 2
            ):
                question = self._decide_question(line)
                if question:
                    return {"op": "ask", "tool": self.ask_tool.name, "text": question, "line": line}
                best = self._best_soft(line)
                if best is not None:
                    line.decide = self._buy_from_prod(line, best, "ask skipped")
                    self.decide_ok.add(best.id)
            if self._should_ask(line):
                question = self._question(line)
                if question:
                    return {"op": "ask", "tool": self.ask_tool.name, "text": question, "line": line}
            if self._pending_copy(line) and not self.endgame:
                pid = self._pending_copy(line)
                if pid and self.inspect and all(existing != pid for _, existing in line.opens[line.open_at :]):
                    line.opens.append((self.inspect[0].name, pid))
                if line.open_at < len(line.opens):
                    tool_name, pid = line.opens[line.open_at]
                    return {"op": "open", "tool": tool_name, "ids": [pid], "line": line}
            if (
                line.paging_done
                and line.open_at >= len(line.opens)
                and not self._pending_copy(line)
                and not self._search_settled(line)
                and not self._time_low()
            ):
                if self._advance_phrasing(line):
                    nxt = self._search_intent(line)
                    if nxt is not None:
                        return nxt
            if line.chosen is None and line.paging_done and line.open_at >= len(line.opens):
                if not self._pending_copy(line):
                    self._ensure_decided(line)
                    line.chosen = self._choose(line)
            if (
                self.cart_style == "line"
                and self.cart_tool
                and line.chosen
                and not line.held
                and not line.add_blocked
            ):
                verb = self._next_verb(line)
                if self.cart_enum and verb is None:
                    line.add_blocked = True
                else:
                    if not self._final_pass(line):
                        line.blocked.add(line.chosen.id)
                        line.chosen = None
                        continue
                    return {
                        "op": "add",
                        "tool": self.cart_tool.name,
                        "lines": [{"id": line.chosen.id, "qty": line.qty}],
                        "verb": verb,
                        "line": line,
                    }
        if self.cart_style == "basket" and self.cart_tool and not self.basket_sent:
            ready = [line for line in self.lines if line.chosen]
            if ready and len(ready) == len(self.lines) and self._basket_pass(ready):
                return {
                    "op": "add",
                    "tool": self.cart_tool.name,
                    "lines": [{"id": line.chosen.id, "qty": line.qty} for line in ready if line.chosen],
                    "verb": self._next_verb(ready[0]) if ready else None,
                    "line": ready[0],
                }
        if self.cart_dirty and self.view_tool and self.views_sent < 6:
            return {"op": "view", "tool": self.view_tool.name}
        rescan = self._rescan_intent()
        if rescan is not None:
            return rescan
        swap = self._swap_intent()
        if swap is not None:
            return swap
        if self._ready_to_buy():
            if not self._buy_cleared():
                return self._replan()
            mode = self._finish_value("buy") if self.finish_tool and self.buy_tool is self.finish_tool else None
            if self.finish_tool and self.buy_tool is self.finish_tool and mode is None and self._needs_finish_enum():
                return None
            note = self._sentence("buy")
            return {"op": "buy", "tool": self.buy_tool.name, "mode": mode, "note": note, "text": note}
        if self._ready_to_decline():
            if self._sweep_gate():
                return self._replan()
            question = self._stop_question()
            if question is not None:
                return question
            return self._decline_intent()
        if self.endgame:
            for line in self.lines:
                if line.pool and line.chosen is None:
                    line.chosen = self._choose(line)
            if any(line.held for line in self.lines) and self.buy_tool and not self.buy_blocked:
                if not self._buy_cleared():
                    return self._replan()
                mode = self._finish_value("buy") if self.buy_tool is self.finish_tool else None
                note = self._sentence("buy")
                return {"op": "buy", "tool": self.buy_tool.name, "mode": mode, "note": note, "text": note}
            if self._all_paged() and self._may_decline():
                if self._sweep_gate():
                    return self._replan()
                question = self._stop_question()
                if question is not None:
                    return question
                return self._decline_intent()
        pending = self._pending_search()
        if pending is not None:
            return pending
        return None

    def _close_intent(self) -> dict[str, Any] | None:
        if self.pending_check and self.view_tool and self.views_sent < 3:
            return {"op": "view", "tool": self.view_tool.name}
        if self.pending_check and self.view_tool is None:
            pending_line = self.pending_check[0]
            if isinstance(pending_line, Line) and pending_line.chosen is not None:
                pending_line.held = True
            self.pending_check = None
            self.cart_dirty = False
        for line in self.lines:
            if line.chosen is None and line.pool:
                self._ensure_decided(line)
                line.chosen = self._choose(line)
        if self._basket_ready():
            for line in self.lines:
                if (
                    self.cart_style == "line"
                    and self.cart_tool
                    and line.chosen
                    and not line.held
                    and not line.add_blocked
                ):
                    verb = self._next_verb(line)
                    if self.cart_enum and verb is None:
                        line.add_blocked = True
                        continue
                    if not self._final_pass(line):
                        line.blocked.add(line.chosen.id)
                        line.chosen = self._choose(line)
                        break
                    return {
                        "op": "add",
                        "tool": self.cart_tool.name,
                        "lines": [{"id": line.chosen.id, "qty": line.qty}],
                        "verb": verb,
                        "line": line,
                    }
            if self.cart_style == "basket" and self.cart_tool and not self.basket_sent and self._basket_ready():
                ready = [line for line in self.lines if line.chosen]
                if ready and self._basket_pass(ready):
                    return {
                        "op": "add",
                        "tool": self.cart_tool.name,
                        "lines": [{"id": line.chosen.id, "qty": line.qty} for line in ready if line.chosen],
                        "verb": self._next_verb(ready[0]) if ready else None,
                        "line": ready[0],
                    }
        if (
            any(line.held for line in self.lines)
            and self.view_tool
            and self.views_sent < 1
            and self.cart_style == "line"
        ):
            return {"op": "view", "tool": self.view_tool.name}
        repair = self._remove_repair()
        if repair is not None:
            return repair
        self._accept_unseen_add()
        if self._basket_ready() and any(
            line.held and line.chosen and (line.chosen.id in self.recover_ids or self._qualifies(line.chosen, line))
            for line in self.lines
        ):
            if self._buy_cleared():
                bought = self._buy_intent()
                if bought is not None:
                    return bought
            else:
                repair = self._remove_repair()
                if repair is not None:
                    return repair
        if self.buy_tool is None:
            zero = self._next_zero()
            if zero is not None and zero.name not in self.terminal_tried:
                return {"op": "probe", "tool": zero.name}
        if self._sweep_gate():
            return self._replan(closing=True)
        question = self._stop_question()
        if question is not None:
            return question
        rescued = self._rescue_intent()
        if rescued is not None:
            return rescued
        return self._decline_intent()

    def _rescue_intent(self) -> dict[str, Any] | None:
        """Before any refusal, an acceptable listing that was seen is carted instead."""

        if self.rescues >= 6 or self._budget_impossible() or not self._acceptable_seen():
            return None
        changed = False
        for line in self.lines:
            if line.held:
                continue
            if line.chosen is None or line.chosen.id in line.blocked:
                line.chosen = self._choose(line)
                changed = line.chosen is not None or changed
        if not changed and not any(line.chosen and not line.held for line in self.lines):
            return None
        self.rescues += 1
        self.pending_check = None
        return self._close_intent()

    def _final_judge(self, line: Line, prod: Product) -> bool | None:
        requirements: list[str] = []
        for must in line.musts:
            if isinstance(must, str) and must.strip() and not bound_kind(must):
                requirements.append(must.strip())
        for bound in line.bounds:
            label = f"{bound.kind} {bound.number:g}"
            if bound.prop:
                label = f"{bound.prop} {label}"
            requirements.append(label)
        payload = {
            "task": "final",
            "product": line.label,
            "request": (self.query or "")[:600],
            "requirements": requirements[:12],
            "listing": {
                "price": prod.price,
                "fields": {**prod.shorts, **prod.nested},
                "text": " ".join(prod.texts)[:800],
            },
        }
        data = self._complete(
            "final",
            [
                {"role": "system", "content": _GUIDE_FINAL},
                {"role": "user", "content": json.dumps(payload, default=str)},
            ],
            None,
            None,
        )
        content = (message_of(data).get("content") if data else "") or ""
        parsed = parse_json_blob(content)
        if not isinstance(parsed, dict):
            return None
        if self._grounded_clash(prod, parsed.get("clash")):
            self.clashes.add(prod.id)
            return False
        missing = parsed.get("missing")
        if isinstance(missing, list) and any(str(item).strip() for item in missing):
            return False
        if parsed.get("holds") is False:
            return False
        return True

    def _grounded_clash(self, prod: Product, found: Any) -> bool:
        """A claimed contradiction counts only when both sides can be found in the request and the listing."""

        if not isinstance(found, list):
            return False
        shown = tokens(self._listing_text(prod))
        heard = tokens(self.query or "")
        for item in found[:4]:
            if not isinstance(item, dict):
                continue
            need = [word for word in content_words(str(item.get("need") or "")) if word not in _PROCESS_WORDS]
            have = [word for word in content_words(str(item.get("listing_value") or "")) if word not in _PROCESS_WORDS]
            if not need or not have:
                continue
            if not all(same_word(word, heard) for word in need):
                continue
            if not all(same_word(word, shown) for word in have):
                continue
            if all(same_word(word, shown) for word in need):
                continue
            return True
        return False

    def _final_pass(self, line: Line) -> bool:
        """Cart only when no explicit requirement is contradicted. An unseen detail stays open."""

        prod = line.chosen
        if prod is None or self._reread_blocks(prod, line):
            if prod is not None:
                line.blocked.add(prod.id)
                prod.confirmed = False
            return False
        if prod.id in self.decide_ok:
            kind = self._buy_veto_kind(prod, line)
            if kind == "contradiction" and prod.id in self.sweep_trusted:
                kind = None
            if kind or prod.id in line.blocked:
                if kind:
                    self._log_veto(kind, prod)
                line.blocked.add(prod.id)
                prod.confirmed = False
                self.decide_ok.discard(prod.id)
                line.decide_exclude.add(prod.id)
                if line.decide_rerun < 1 and not self._time_low():
                    line.decide_rerun += 1
                    self.decide_reruns += 1
                    line.decide = None
                    line.decide_done = False
                    line.decide_fallback = False
                    self._queue_extra_opens(line, 3)
                line.chosen = None
                return False
            prod.confirmed = True
            line.final_ids.add(prod.id)
            return True
        if not self._can_take(prod, line):
            line.blocked.add(prod.id)
            prod.confirmed = False
            return False
        if prod.id not in self.judged:
            # The strongest model reads the listing once. Its objection only moves the
            # pick to another acceptable listing and never ends the episode in a stop.
            try:
                verdict = self._final_judge(line, prod)
            except Exception:
                verdict = None
            if verdict is not None:
                self.judged.add(prod.id)
            if verdict is False and (self._alternative(line, prod) is not None or prod.id in self.clashes):
                line.blocked.add(prod.id)
                prod.confirmed = False
                return False
        prod.confirmed = True
        line.final_ids.add(prod.id)
        return True

    def _basket_pass(self, ready: list[Line]) -> bool:
        """Check every line. A line whose pick was set aside picks again."""

        passed = True
        for line in ready:
            if not self._final_pass(line):
                passed = False
                line.chosen = None
        return passed

    def _alternative(self, line: Line, prod: Product) -> Product | None:
        """Another stocked listing that the line would accept."""

        for other in self._ranked(line):
            if other.id == prod.id or other.id in line.blocked or other.stock is False:
                continue
            if self._can_take(other, line):
                return other
        return None

    def _listed_unbuyable(self, args: Any) -> bool:
        found: list[str] = []

        def walk(value: Any) -> None:
            if isinstance(value, str) and value in self.seen:
                found.append(value)
            elif isinstance(value, dict):
                for item in value.values():
                    walk(item)
            elif isinstance(value, list):
                for item in value:
                    walk(item)

        walk(args)
        blocked = False
        for pid in found:
            for line in self.lines:
                prod = line.pool.get(pid)
                if prod is not None and prod.stock is False:
                    line.blocked.add(pid)
                    if line.chosen is not None and line.chosen.id == pid:
                        line.chosen = None
                    blocked = True
        return blocked

    def _cart_has_items(self) -> bool:
        if any(qty > 0 for qty in self.cart.values()):
            return True
        return any(
            line.held and line.chosen is not None and line.chosen.stock is not False for line in self.lines
        )

    def _buy_intent(self) -> dict[str, Any] | None:
        if not self._cart_has_items():
            return None
        if self.buy_tool is None or self.buy_blocked or self.buy_tool.name in self.terminal_tried:
            return None
        mode = self._finish_value("buy") if self.finish_tool and self.buy_tool is self.finish_tool else None
        if self.finish_tool and self.buy_tool is self.finish_tool and mode is None and self._needs_finish_enum():
            return None
        note = self._sentence("buy")
        return {"op": "buy", "tool": self.buy_tool.name, "mode": mode, "note": note, "text": note}

    def _needs_finish_enum(self) -> bool:
        tool = self.finish_tool
        if tool is None:
            return False
        return any(param.kind == "enum" and param.enum and len(param.enum) > 1 for param in tool.params.values())

    def _next_zero(self) -> Tool | None:
        if not self._cart_has_items():
            return None
        for tool in self.tools:
            if tally_read(tool):
                continue
            if self.roles.get(tool.name) == "zero" and not tool.params and tool.name not in self.empty_close:
                return tool
        return None

    def _more_adds(self) -> bool:
        if self.pending_check:
            return False
        for line in self.lines:
            if not line.paging_done and not (self.endgame and line.pool):
                return True
            if line.chosen and not line.held and not line.add_blocked:
                return True
        return False

    def _accept_unseen_add(self) -> None:
        """A cart write with no contents tool still counts as held."""

        if self.view_tool is not None or not self.pending_check:
            return
        line, _verb, _pid, _before, *rest = self.pending_check
        kind = rest[0] if rest else "add"
        if kind == "add" and isinstance(line, Line) and line.chosen is not None:
            line.held = True
        self.pending_check = None
        self.cart_dirty = False

    def _promote_terminal(self) -> None:
        """A parameterless read stays a probe until its observation says otherwise."""

    def _sentence(self, kind: str) -> str:
        if kind == "stop":
            if self._budget_impossible():
                return clean_note("The stated budget cannot be met by any in-stock combination.")
            return clean_note("Nothing in stock fit the request after the pages were checked.")
        if self.plan.get("pick") == "cheapest":
            return clean_note("The order uses the lowest price that still matches the request.")
        return clean_note("The held lines match the request and the cart was checked.")

    def _wants_cheap(self) -> bool:
        if self.plan.get("pick") == "cheapest":
            return True
        budget = self.plan.get("budget")
        return bool(isinstance(budget, dict) and budget.get("scope") == "total")

    def _rescan_intent(self) -> dict[str, Any] | None:
        if not self._wants_cheap() or self.endgame or self.pending_check:
            return None
        for line in self.lines:
            if not line.held or line.rescanned or line.rescan or not line.paging_done:
                continue
            if line.pages_fetched >= 2:
                continue
            line.rescan = True
            line.paging_done = False
            line.cursor = None
            line.page = line.page_start
            line.pages_fetched = 0
            return self._search_intent(line)
        return None

    def _remove_verb(self) -> Any:
        if self.cart_enum is None or self.cart_tool is None:
            return None
        for value in self.cart_enum.enum or []:
            if self._meaning(self.cart_tool, self.cart_enum, value) == "remove":
                return value
        return None

    def _ground_line(self, line: Line) -> None:
        request = self.query or ""
        numbers = set(re.findall(r"\d+", request))
        hard: list[str] = []
        for must in list(line.musts):
            if requirement_grounded(must, request):
                hard.append(must)
            elif must not in line.prefs:
                line.prefs.append(must)
        kept: list[Bound] = []
        for bound in line.bounds:
            token = str(int(bound.number)) if float(bound.number).is_integer() else str(bound.number)
            if token in numbers:
                kept.append(bound)
        line.bounds = kept
        cleaned = sanitize_musts(hard, request, 3)
        line.musts = cleaned if cleaned else hard[:3]
        line.hard_musts = list(line.musts)

    def _anchor_queries(self, line: Line) -> None:
        base = line.base_query or line.label
        synonym = line.synonym or ""
        options = query_options(base, list(self.attributes)[:1], synonym or None, line.category)
        merged: list[str] = []
        for query in options + list(line.queries):
            if not query or query in merged or not query_ok(query):
                continue
            if phrase_anchored(query, base, synonym, line.category):
                merged.append(query)
        if not merged and phrase_ok(base) and query_ok(base):
            merged = [base]
        line.queries = merged[:5]
        if line.queries:
            line.query = line.queries[0]
        if base and phrase_anchored(base, base, ""):
            line.base_query = base

    def _can_take(self, prod: Product, line: Line) -> bool:
        if prod.stock is False or prod.id in line.blocked:
            return False
        if not enough_stock(prod, line.qty):
            return False
        if not self._affordable(prod, line):
            return False
        if requirement_status(prod, line) == "no":
            return False
        if not self._strict_ok(prod, line):
            return False
        return self._qualifies(prod, line)

    def _remove_repair(self) -> dict[str, Any] | None:
        if self.cart_tool is None:
            return None
        for line in self.lines:
            if line.swap_phase != "remove" or line.chosen is None:
                continue
            verb = self._remove_verb()
            if self.cart_style == "line" and verb is not None:
                return {
                    "op": "remove",
                    "tool": self.cart_tool.name,
                    "lines": [{"id": line.chosen.id, "qty": line.qty}],
                    "verb": verb,
                    "line": line,
                }
            if self.cart_style == "basket":
                line.chosen = line.swap_to
                line.held = False
                line.swap_phase = "add" if line.swap_to is not None else "done"
                self.basket_sent = False
                continue
            line.swap_phase = "done"
            line.chosen = line.swap_to
            line.held = False
        return None

    def _stop_question(self) -> dict[str, Any] | None:
        if self.ask_tool is None or self._time_low() or self.step >= self.max_steps - 2:
            return None
        for line in self.lines:
            if line.decide and line.decide.get("action") == "decline" and not line.asked:
                question = self._pre_decline_question(line)
                if question:
                    return {"op": "ask", "tool": self.ask_tool.name, "text": question, "line": line}
            if not self._should_ask(line, stopping=True):
                continue
            question = self._question(line)
            if not question:
                continue
            return {"op": "ask", "tool": self.ask_tool.name, "text": question, "line": line}
        return None

    def _replan(self, closing: bool = False) -> dict[str, Any] | None:
        if self._replan_depth >= 2:
            return None
        self._replan_depth += 1
        try:
            return self._close_intent() if closing else self._plan()
        finally:
            self._replan_depth -= 1

    @staticmethod
    def _as_list(value: Any) -> list[Any]:
        if isinstance(value, list):
            return value
        if isinstance(value, str) and value.strip():
            return [value]
        return []

    def _ask_json(self, role: str, contract: str, body: str, lanes: tuple[str, ...] | None = None) -> dict[str, Any] | None:
        data = self._complete(
            role,
            [{"role": "system", "content": contract}, {"role": "user", "content": body}],
            None,
            None,
            lanes,
        )
        content = (message_of(data).get("content") if data else "") or ""
        parsed = parse_json_blob(content)
        return parsed if isinstance(parsed, dict) else None

    def _listing_record(self, prod: Product, line: Line, limit: int = 1100) -> str:
        fields: dict[str, str] = {}
        for key, value in {**prod.shorts, **prod.nested}.items():
            if isinstance(value, str) and value.strip() and not _nullish(value):
                fields[str(key)[:40]] = value.strip()[:80]
            if len(fields) >= 28:
                break
        body: dict[str, Any] = {
            "id": prod.id,
            "price": prod.price,
            "in_stock": prod.stock is not False and not notes_say_sold_out(prod),
            "within_cap": bool(self._affordable(prod, line)),
            "fields": fields,
        }
        prose = " ".join(text for text in prod.texts if isinstance(text, str))[:240]
        if prose:
            body["text"] = prose
        return json.dumps(body, default=str)[:limit]

    def _pick_unusable(self, prod: Product, line: Line) -> bool:
        """Stock, money, and structured field clash are decided by code, never by a reader."""

        if prod.id in line.blocked or prod.id in self.review_rejected:
            return True
        return self._buy_veto_kind(prod, line) in ("out_of_stock", "over_cap", "field_clash")

    def _trust_pick(self, line: Line, prod: Product, why: str) -> None:
        line.blocked.discard(prod.id)
        line.decide_exclude.discard(prod.id)
        self.decide_ok.add(prod.id)
        self.recover_ids.add(prod.id)
        self.sweep_trusted.add(prod.id)
        line.decide = self._buy_from_prod(line, prod, why)
        line.decide_done = True
        line.decide_fallback = False

    def _install_pick(self, line: Line, prod: Product) -> None:
        old = line.chosen
        if old is not None and old.id == prod.id:
            return
        self._trust_pick(line, prod, "second reader pick")
        if old is not None and (line.held or self.cart.get(old.id, 0) > 0):
            line.swap_to = prod
            line.swap_phase = "remove"
            line.held = True
            line.chosen = old
            return
        line.chosen = prod
        line.held = False

    def _pinned_pick(self, line: Line) -> Product | None:
        for pid in list(self.review_picks) + list(self.refuse_candidates):
            prod = line.pool.get(pid)
            if prod is None or prod.id in line.blocked or prod.id in self.review_rejected:
                continue
            if self._buy_veto_kind(prod, line) in ("out_of_stock", "over_cap", "field_clash"):
                continue
            return prod
        return None

    def _cart_repairable(self) -> bool:
        if self.cart_tool is None:
            return False
        return self.cart_style == "basket" or self._remove_verb() is not None

    def _basket_prompt(self, picks: list[tuple[int, Line]]) -> str:
        planned = "\n".join(
            f"item {number}: {line.chosen.id} x{line.qty}" for number, line in picks if line.chosen is not None
        )
        records: list[str] = []
        notes: list[str] = []
        for number, line in picks:
            prod = line.chosen
            if prod is None:
                continue
            records.append(f"item {number} FULL {self._listing_record(prod, line)}")
            kind = self._buy_veto_kind(prod, line)
            if kind:
                notes.append(f"{prod.id}: code reports {kind}")
        chosen_ids = {line.chosen.id for _n, line in picks if line.chosen is not None}
        others: list[str] = []
        for number, line in picks:
            seen = 0
            for prod in list(line.pool.values())[::-1]:
                if prod.id in chosen_ids or prod.id in self.review_rejected or prod.id in line.blocked:
                    continue
                if prod.stock is False or not self._affordable(prod, line) or (prod.anchor and not prod.from_search):
                    continue
                if not prod.opened and seen >= 3:
                    continue
                others.append(f"item {number} {'FULL' if prod.opened else 'HIT'} {self._listing_record(prod, line, 520)}")
                seen += 1
                if seen >= 6:
                    break
        text = (
            f"{ATTR_READ_CONTRACT}\n\nREQUEST:\n{(self.query or '')[:1500]}\n\n"
            f"NEEDS IN FORCE (tags show the source of each need):\n{format_force_ledger(self, tags=True)}\n\n"
            f"PLANNED BASKET:\n{planned}\n\nFULL RECORDS OF THE PLANNED LISTINGS:\n" + "\n".join(records)
        )
        if notes:
            text += "\n\nCODE NOTES:\n" + "\n".join(notes)
        if others:
            text += "\n\nOTHER LISTINGS SEEN:\n" + "\n".join(others[:12])
        return text

    def _read_basket(self, picks: list[tuple[int, Line]], lanes: tuple[str, ...]) -> dict[str, Any] | None:
        parsed = self._ask_json("review", BASKET_REVIEW_CONTRACT, self._basket_prompt(picks), lanes)
        if parsed is None:
            return None
        ok = parsed.get("ok")
        if isinstance(ok, str):
            ok = {"true": True, "false": False}.get(ok.strip().lower())
        if not isinstance(ok, bool):
            return None
        return {
            "ok": ok,
            "problems": [str(item)[:160] for item in self._as_list(parsed.get("problems"))][:5],
            "bad": [str(item).strip() for item in self._as_list(parsed.get("bad"))],
            "better": [str(item).strip() for item in self._as_list(parsed.get("better"))],
        }

    def review_basket_once(self) -> bool:
        """One reader pass over the staged basket. False means do not buy yet; the picks were changed."""

        picks = [(number, line) for number, line in enumerate(self.lines, 1) if line.chosen is not None]
        if not picks or len(picks) != len(self.lines):
            return True
        cart_ids = sorted(line.chosen.id for _n, line in picks if line.chosen is not None)
        key = "|".join(cart_ids) + "#" + str(self.plan_version)
        self.basket_review_key = key
        if key in self.basket_verdicts:
            return self.basket_verdicts[key]
        self.basket_verdicts[key] = True
        if not (
            self.basket_reviews < 3
            and self.calls <= _CALL_CAP - 4
            and not self._time_low()
            and self.max_steps - self.step >= 5
            and self.budget.allow("review")
        ):
            return True
        self.basket_reviews += 1
        first = self._read_basket(picks, ("light",))
        if first is None or first["ok"]:
            return True
        if not (self.calls <= _CALL_CAP - 2 and self.budget.allow("review")):
            return True
        second = self._read_basket(picks, ("heavy",))
        if second is None or second["ok"]:
            return True
        if any(line.held for _n, line in picks) and not self._cart_repairable():
            return True
        self.basket_verdicts[key] = False
        self._apply_basket_fail(picks, key, second, first)
        return False

    def _apply_basket_fail(
        self,
        picks: list[tuple[int, Line]],
        key: str,
        verdict: dict[str, Any],
        earlier: dict[str, Any],
    ) -> None:
        in_cart = {line.chosen.id for _n, line in picks if line.chosen is not None}
        bad = {pid for pid in verdict["bad"] + earlier["bad"] if pid in in_cart} or set(in_cart)
        better = [pid for pid in verdict["better"] + earlier["better"] if pid not in in_cart]
        may_switch = key not in self.basket_switched
        for _number, line in picks:
            old = line.chosen
            if old is None or old.id not in bad:
                continue
            self.review_rejected.add(old.id)
            line.blocked.add(old.id)
            line.decide_exclude.add(old.id)
            self.decide_ok.discard(old.id)
            self.recover_ids.discard(old.id)
            old.confirmed = False
            alt: Product | None = None
            if may_switch:
                for pid in better:
                    prod = line.pool.get(pid)
                    if prod is not None and not self._pick_unusable(prod, line) and self._buy_veto_kind(prod, line) is None:
                        alt = prod
                        break
                if alt is not None:
                    self.better_switches += 1
                    self.basket_switched.add(key)
                    may_switch = False
                    if alt.id not in self.review_picks:
                        self.review_picks.append(alt.id)
            if alt is None:
                alt = self._choose(line)
                if alt is not None and (alt.id == old.id or self._pick_unusable(alt, line)):
                    alt = None
            held = line.held or self.cart.get(old.id, 0) > 0
            if alt is not None:
                self._trust_pick(line, alt, "second reader pick")
            if held:
                line.swap_to = alt
                line.swap_phase = "remove"
                line.held = True
                line.chosen = old
            else:
                line.chosen = alt
                line.held = False

    def _buy_cleared(self) -> bool:
        try:
            return self.review_basket_once()
        except Exception:
            return True

    def _need_norm(self, text: Any) -> str:
        return " ".join(_TOKEN.findall(str(text or "").lower()))

    def _aside_target(self, line: Line, said: str, quote: str) -> str | None:
        norm = self._need_norm(said)
        if not norm:
            return None
        live = [
            need
            for need in list(line.hard_musts or []) + list(line.musts or []) + list(line.prefs or []) + list(line.told)
            if isinstance(need, str) and need not in line.dropped
        ]
        hits = []
        for need in live:
            have = self._need_norm(need)
            if have and (have == norm or (len(norm) >= 6 and (norm in have or have in norm))):
                hits.append(need)
        if not hits:
            return None
        for need in hits:
            if bound_kind(need) or line.need_origin.get(need, "firm_request") != "firm_request":
                return None
        proof = self._need_norm(quote)
        if len(proof) < 4 or proof not in self._need_norm(self.query):
            return None
        shown = tokens(proof)
        if not any(same_word(word, shown) for word in content_words(hits[0])):
            return None
        return hits[0]

    def _drop_need(self, line: Line, need: str) -> None:
        line.dropped.add(need)
        line.musts = [item for item in line.musts if item not in line.dropped]
        line.hard_musts = [item for item in line.hard_musts if item not in line.dropped]
        line.prefs = [item for item in line.prefs if item not in line.dropped]
        line.slot_cache = None
        line.vocab_cache = None
        line.full_cache = None
        line.row_sniff.clear()
        line._row_sniff_key = None  # type: ignore[attr-defined]
        for prod in line.pool.values():
            prod.claim_cache = {}
        self.plan_version += 1
        self.set_asides += 1

    def apply_set_aside(self, entries: Any) -> set[int]:
        """Apply request-sourced waivers that the request text itself proves. Returns items whose fits must be discarded."""

        refused: set[int] = set()
        count = len(self.lines)
        for entry in self._as_list(entries)[:6]:
            if not isinstance(entry, dict):
                continue
            match = re.search(r"\d+", str(entry.get("item") if entry.get("item") is not None else ""))
            number = int(match.group()) if match else None
            if number is not None and not 1 <= number <= count:
                number = None
            if number is None and count == 1:
                number = 1
            numbers = [number] if number is not None else list(range(1, count + 1))
            applied = False
            for index in numbers:
                line = self.lines[index - 1]
                need = self._aside_target(line, str(entry.get("requirement") or ""), str(entry.get("quote") or ""))
                if need is None:
                    refused.add(index)
                    continue
                self._drop_need(line, need)
                applied = True
            if not applied:
                refused.update(numbers)
        return refused

    def _sweep_needy(self) -> list[tuple[int, Line]]:
        needy: list[tuple[int, Line]] = []
        for number, line in enumerate(self.lines, 1):
            if line.held and line.chosen is not None and line.chosen.id not in line.blocked:
                continue
            if self._choose(line) is None:
                needy.append((number, line))
        return needy

    def _sweep_mark(self) -> str:
        parts = []
        for line in self.lines:
            opened = sum(1 for prod in line.pool.values() if prod.opened)
            chosen = line.chosen.id if line.chosen is not None else ""
            parts.append(f"{len(line.pool)}:{opened}:{len(line.blocked)}:{len(line.dropped)}:{chosen}")
        return "|".join(parts) + "#" + str(self.plan_version)

    def _sweep_prompt(self, needy: list[tuple[int, Line]]) -> str | None:
        full: list[str] = []
        hits: list[str] = []
        used = 0
        for number, line in needy:
            usable = [
                prod
                for prod in list(line.pool.values())[::-1]
                if prod.stock is not False
                and not notes_say_sold_out(prod)
                and prod.id not in self.review_rejected
                and not (prod.anchor and not prod.from_search)
                and self._affordable(prod, line)
            ]
            shown_full = 0
            shown_hit = 0
            for prod in usable:
                if prod.opened:
                    if shown_full >= 8 or used >= 6500:
                        continue
                    record = self._listing_record(prod, line, 900)
                    used += len(record)
                    shown_full += 1
                    full.append(f"item {number} FULL {record}")
                else:
                    if shown_hit >= 14:
                        continue
                    shown_hit += 1
                    hits.append(f"item {number} HIT {json.dumps(row_sniff_record(prod, limit=320), default=str)}")
        if not full and not hits:
            return None
        names = "; ".join(f"item {number} ({line.label})" for number, line in needy)
        text = (
            f"{ATTR_READ_CONTRACT}\n\nREQUEST:\n{(self.query or '')[:1500]}\n\n"
            f"NEEDS IN FORCE (tags show the source of each need):\n{format_force_ledger(self, tags=True)}\n\n"
            f"ITEMS STILL WITHOUT A LISTING: {names}"
        )
        if full:
            text += "\n\nFULL RECORDS (newest first):\n" + "\n".join(full)
        if hits:
            text += "\n\nHIT ROWS NOT OPENED:\n" + "\n".join(hits)
        return text

    def _sweep_read(self, needy: list[tuple[int, Line]]) -> dict[str, Any] | None:
        body = self._sweep_prompt(needy)
        if body is None:
            return None
        return self._ask_json("sweep", REFUSE_SWEEP_CONTRACT, body)

    def _sweep_fits(self, got: dict[str, Any], needy: list[tuple[int, Line]]) -> dict[int, list[str]]:
        refused = self.apply_set_aside(got.get("set_aside"))
        raw = got.get("fits")
        if isinstance(raw, list) and len(self.lines) == 1:
            raw = {"1": raw}
        wanted = {number for number, _line in needy}
        found: dict[int, list[str]] = {}
        if not isinstance(raw, dict):
            return found
        for key, ids in raw.items():
            match = re.search(r"\d+", str(key))
            number = int(match.group()) if match else (1 if len(self.lines) == 1 else None)
            if number is None or number in refused or number not in wanted or not 1 <= number <= len(self.lines):
                continue
            line = self.lines[number - 1]
            valid: list[str] = []
            for pid in self._as_list(ids)[:4]:
                prod = line.pool.get(str(pid).strip())
                if prod is None or prod.id in self.sweep_adopted or prod.id in valid or prod.id in self.review_rejected:
                    continue
                if prod.stock is False or self._buy_veto_kind(prod, line) in ("out_of_stock", "over_cap", "field_clash"):
                    continue
                valid.append(prod.id)
            if valid:
                found[number] = valid
        return found

    def _sweep_open(self, targets: list[tuple[Line, str]]) -> int:
        if not self.inspect:
            return 0
        spare = self.max_steps - self.step - 5
        sent = 0
        for line, pid in targets[:6]:
            if sent >= spare or self.finished or self._time_low():
                break
            prod = line.pool.get(pid)
            if prod is None or prod.opened:
                continue
            self.open_mark.add(pid)
            line.opens = [item for at, item in enumerate(line.opens) if at < line.open_at or item[1] != pid]
            if self._send({"op": "open", "tool": self.inspect[0].name, "ids": [pid], "line": line}):
                sent += 1
        return sent

    def _sweep_wanted(self) -> bool:
        return (
            self.refuse_tool is not None
            and bool(self.lines)
            and self.refuse_sweeps < 3
            and self.calls <= _CALL_CAP - 2
            and not self._time_low()
            and self.max_steps - self.step >= 3
            and self.budget.allow("sweep")
            and any(line.pool for line in self.lines)
            and not self._budget_impossible()
        )

    def sweep_before_refuse(self) -> bool:
        """True when refusing may go ahead. False when a fit was put back in play."""

        if not self._sweep_wanted():
            return True
        mark = self._sweep_mark()
        if mark in self.refuse_sweep_marks:
            return True
        self.refuse_sweep_marks.add(mark)
        needy = self._sweep_needy()
        if not needy:
            return True
        self.refuse_sweeps += 1
        got = self._sweep_read(needy)
        if got is None:
            return True
        fits = self._sweep_fits(got, needy)
        wanted_open = [str(pid).strip() for pid in self._as_list(got.get("open"))]
        for number, ids in fits.items():
            wanted_open.extend(pid for pid in ids if not self.lines[number - 1].pool[pid].opened)
        targets: list[tuple[Line, str]] = []
        for pid in dict.fromkeys(wanted_open):
            for _number, line in needy:
                prod = line.pool.get(pid)
                if prod is not None and not prod.opened:
                    targets.append((line, pid))
                    break
        if targets and self.refuse_open_rounds < 1:
            self.refuse_open_rounds += 1
            if self._sweep_open(targets) and self._sweep_wanted():
                again = self._sweep_read(needy)
                if again is not None:
                    got = again
                    fits = self._sweep_fits(got, needy)
        if not fits or any(number not in fits for number, _line in needy):
            self.refuse_sweep_marks.add(self._sweep_mark())
            return True
        picks: list[tuple[Line, list[str]]] = []
        for number, line in needy:
            ids = list(fits[number])
            if self._wants_cheap():
                ids.sort(key=lambda pid: (line.pool[pid].price is None, line.pool[pid].price or 0))
            picks.append((line, ids))
        self.refuse_candidates = [pid for _line, ids in picks for pid in ids]
        for line, ids in picks:
            prod = line.pool[ids[0]]
            self.sweep_adopted.add(prod.id)
            self._install_pick(line, prod)
        return False

    def _sweep_gate(self) -> bool:
        try:
            return not self.sweep_before_refuse()
        except Exception:
            return False

    def _swap_intent(self) -> dict[str, Any] | None:
        if not self._wants_cheap() or self.cart_tool is None:
            return None
        for line in self.lines:
            if line.swap_phase in ("done", "remove"):
                continue
            if not line.held or line.chosen is None or not line.paging_done:
                continue
            target = self._choose(line)
            if (
                target is None
                or target.id == line.chosen.id
                or target.price is None
                or line.chosen.price is None
                or target.price >= line.chosen.price
            ):
                continue
            verb = self._remove_verb()
            if self.cart_style == "line" and verb is not None:
                line.swap_to = target
                line.swap_phase = "remove"
                return {
                    "op": "remove",
                    "tool": self.cart_tool.name,
                    "lines": [{"id": line.chosen.id, "qty": line.qty}],
                    "verb": verb,
                    "line": line,
                }
            if self.cart_style == "basket":
                line.chosen = target
                line.held = False
                line.swap_phase = "add"
                self.basket_sent = False
        return None

    def _search_intent(self, line: Line) -> dict[str, Any] | None:
        tool = self._search_tool(line)
        if tool is None:
            line.paging_done = True
            return None
        if line.query and line.query not in line.phrasing_tried:
            line.phrasing_tried.append(line.query)
        mode = line.modes[line.mode_index] if line.modes else None
        return {
            "op": "search",
            "tool": tool.name,
            "text": line.query,
            "cursor": line.cursor,
            "page": line.page,
            "mode": mode,
            "kind": "text",
            "line": line,
            "cheap": self._wants_cheap(),
            "synonym": line.synonym,
            "budget": (self.plan.get("budget") or {}).get("amount")
            if isinstance(self.plan.get("budget"), dict)
            else None,
        }

    def _group_intent(self, line: Line) -> dict[str, Any] | None:
        """Grouping mode is not used. The phrase stays on the text parameter."""

        del line
        return None

    def _vague(self, line: Line) -> bool:
        if line.musts or line.bounds or self.attributes:
            return False
        return True

    def _torn(self, line: Line) -> bool:
        if self._wants_cheap():
            return False
        fitting = [prod for prod in line.pool.values() if self._qualifies(prod, line)]
        return len(fitting) >= 2 and len(self._option_values(line)) >= 2

    def _unstated(self, line: Line) -> bool:
        if not line.prefs and not self.attributes:
            return False
        if self._choose(line) is not None and self._wants_cheap():
            return False
        return len(line.pool) >= 2 and len(self._option_values(line)) >= 2

    def _should_ask(self, line: Line, stopping: bool = False) -> bool:
        if self.ask_tool is None or self._time_low():
            return False
        if self.endgame and not stopping:
            return False
        if not product_phrase(line.label, self.query):
            return False
        if line.asked or not line.paging_done or line.open_at < len(line.opens):
            return False
        try:
            cap = int(self.plan.get("message_cap") or 0)
        except (TypeError, ValueError):
            cap = 0
        limit = min(2, max(0, cap))
        if self.asks_sent >= limit:
            return False
        # One preference question before the buy; keep a message for a last-chance note.
        if not stopping and self.asks_sent >= 1:
            return False
        if not stopping and self.asks_sent >= max(0, limit - 1):
            return False
        options = [value for value in self._option_values(line) if value not in line.last_keys]
        if len(options) < 2 or not line.pool:
            return False
        if stopping or self._vague(line) or self._torn(line) or self._unstated(line):
            return True
        return False

    def _acceptable(self, line: Line) -> list[Product]:
        return [prod for prod in line.pool.values() if prod.stock is not False and self._soft_take(prod, line)]

    def _option_pair(self, line: Line) -> tuple[str, list[str]] | None:
        """Best open trait and two concrete values among verified acceptable rows, or None."""

        acceptable = [prod for prod in self._acceptable(line) if prod.opened]
        if len(acceptable) < 2:
            acceptable = self._acceptable(line)
        if len(acceptable) < 2:
            return None
        bags: dict[str, list[str]] = {}
        use_nested = any(prod.nested for prod in acceptable)
        noun = set(content_words(line.label))
        heard = tokens(self.query)
        for prod in acceptable:
            if prod.anchor and not prod.from_search:
                continue
            source = prod.nested if use_nested and prod.nested else prod.shorts
            for key, value in source.items():
                if identity_key(key):
                    continue
                if not isinstance(value, str) or _nullish(value) or _ID_EXACT.fullmatch(value):
                    continue
                if not sane_option_value(value):
                    continue
                if _CODE_NAME.search(value) or "_" in value:
                    continue
                if len(value) > 24 or len(value.split()) > 3:
                    continue
                if set(content_words(value)) & noun and len(content_words(value)) <= 2:
                    continue
                key_words = set(content_words(plain_key(key)))
                if key_words and key_words <= heard:
                    continue
                bags.setdefault(key, [])
                if value not in bags[key]:
                    bags[key].append(value)
        best_key = ""
        best: list[str] = []
        for key, values in bags.items():
            if not preference_pair(key, values):
                continue
            sane = [value for value in values if sane_option_value(value)]
            if len(sane) < 2:
                continue
            if len(sane) > len(best):
                best_key = key
                best = sane
        if len(best) < 2:
            return None
        return best_key, best[:2]

    def _option_values(self, line: Line) -> list[str]:
        """Two concrete values from records that would each be accepted. The field name is not returned."""

        pair = self._option_pair(line)
        return list(pair[1]) if pair else []

    def _question(self, line: Line) -> str | None:
        product = product_phrase(line.label, self.query)
        if not product:
            return None
        pair = self._option_pair(line)
        if not pair:
            return None
        prop, values = pair
        options = [value for value in values if value not in line.last_keys]
        if len(options) < 2:
            return None
        line.option_values = options[:2]
        line.last_keys.extend(options[:2])
        label = plain_key(prop) or "option"
        self.question_props[label] = self.question_props.get(label, 0) + 1
        text = shopper_text(f"For the {product}, would you prefer {options[0]} or {options[1]}?")
        clipped = clip_text(text, self.ask_param)
        return clipped or None

    def _differing_pairs(self, line: Line) -> list[tuple[str, str, str, str]]:
        bags: dict[str, list[str]] = {}
        use_nested = any(prod.nested for prod in line.pool.values())
        for prod in line.pool.values():
            if prod.anchor and not prod.from_search:
                continue
            source = prod.nested if use_nested and prod.nested else prod.shorts
            for key, value in source.items():
                if key in line.settled or not isinstance(value, str) or _nullish(value):
                    continue
                if len(value) > 24 or len(value.split()) >= 2:
                    continue
                bags.setdefault(key, [])
                if value not in bags[key]:
                    bags[key].append(value)
        pairs = []
        for key, values in bags.items():
            if len(values) < 2 or not self._relevant_key(key, values):
                continue
            pairs.append((plain_key(key), key, values[0], values[1]))
        return pairs

    def _relevant_key(self, key: str, values: list[str]) -> bool:
        if not self.attributes:
            return True
        blob = set(content_words(key))
        blob.add(plain_key(key))
        for value in values:
            blob |= set(content_words(value))
        need: set[str] = set()
        for attr in self.attributes:
            need |= set(content_words(attr))
        return bool(need & blob)

    def _queue_opens(self, line: Line) -> None:
        if line.opens_ready or not line.paging_done:
            return
        line.opens_ready = True
        prior = list(line.opens)
        if not self.inspect:
            return
        want = 5 if len(self.lines) <= 1 else 2
        finalists = self._finalists(line, want)
        ids = [prod.id for prod in finalists if not prod.opened]
        if len(ids) < want:
            for prod in finalists:
                if prod.id not in ids:
                    ids.append(prod.id)
                if len(ids) >= want:
                    break
        chosen = self._choose(line)
        if chosen and chosen.id not in ids:
            ids.append(chosen.id)
        ranked = self._ranked(line)
        rank_pos = {prod.id: index for index, prod in enumerate(ranked)}
        ids = sorted(dict.fromkeys(ids), key=lambda pid: rank_pos.get(pid, 10**6))[:want]
        opens: list[tuple[str, str]] = []
        for index, pid in enumerate(ids):
            tools = self.inspect if index == 0 else self.inspect[:1]
            for tool in tools:
                opens.append((tool.name, pid))
        line.opens = opens
        for item in prior:
            if item not in line.opens:
                line.opens.append(item)
        if self.compare_tool and len(ids) >= self.compare_min:
            line.compares = [ids[: self.compare_max]]

    def _line_index(self, line: Line) -> int:
        try:
            return self.lines.index(line) + 1
        except ValueError:
            return 1

    def _row_sniff_needs(self, line: Line) -> tuple[str, ...]:
        return frozen_need_key(line, self._line_index(line))

    def _row_sniff_verdict(self, line: Line, prod_id: str) -> RowSniffVerdict | None:
        kept = line.row_sniff.get(prod_id)
        needs = getattr(line, "_row_sniff_key", None)
        if kept is None:
            return None
        if needs != self._row_sniff_needs(line):
            return None
        return kept

    def sniff_rows(self, line: Line, product_ids: list[str]) -> None:
        if not product_ids or self._capped():
            return
        needs = self._row_sniff_needs(line)
        if not needs:
            return
        if not self.budget.allow("judge") and self.budget.used.get("judge", 0) >= _ROLE_BUDGET.get("judge", 1):
            return
        todo: list[str] = []
        for pid in dict.fromkeys(product_ids):
            if pid not in line.pool:
                continue
            prod = line.pool[pid]
            if prod.opened and prod.nested:
                continue
            if self._row_sniff_verdict(line, pid) is not None:
                continue
            todo.append(pid)
            if len(todo) >= min(6, max(1, _ROLE_BUDGET.get("judge", 1) * 4)):
                break
        if not todo:
            return
        header = format_force_ledger(self, tags=False, line=line)
        rows_block = "\n".join(f"{pid}: {json.dumps(row_sniff_record(line.pool[pid]), default=str)}" for pid in todo)
        prompt = (
            f"{ROW_SNIFF_CONTRACT}\n\n{ATTR_READ_CONTRACT}\n\n"
            f"LINE AND REQUIREMENTS:\n{header}\n\nSEARCH HITS:\n{rows_block}"
        )
        data = self._complete(
            "judge",
            [
                {"role": "system", "content": "Reply with one JSON object only."},
                {"role": "user", "content": prompt},
            ],
            None,
            None,
        )
        content = (message_of(data).get("content") if data else "") or ""
        verdicts = parse_row_sniff_blob(content)
        line._row_sniff_key = needs  # type: ignore[attr-defined]
        if verdicts is None:
            return
        self.row_sniffs += 1
        for pid in todo:
            verdict = verdicts.get(pid, RowSniffVerdict(0, False))
            line.row_sniff[pid] = verdict

    def prime_product_pages(self, line: Line, ids: list[str], *, keep: int | None = None) -> list[str]:
        if not self.inspect or self._time_low():
            return []
        room = self.max_steps - self.step
        default_k = 4 if len(self.lines) <= 1 else 3
        if self.calls >= 28 or room <= 10:
            k = 2
        else:
            k = keep if keep is not None else default_k
        k = max(1, min(k, 6))
        queued = {pid for _, pid in line.opens}
        opened: list[str] = []
        batch: list[str] = []
        for pid in ids:
            if len(opened) >= k:
                break
            prod = line.pool.get(pid)
            if prod is None or prod.opened or pid in self.open_mark:
                continue
            if pid in queued:
                continue
            line.opens.append((self.inspect[0].name, pid))
            queued.add(pid)
            self.open_mark.add(pid)
            batch.append(pid)
            opened.append(pid)
            self.pages_primed += 1
        if self.compare_tool and len(batch) >= self.compare_min and room > 8:
            line.compares = [batch[: self.compare_max]]
        return opened

    def _sniff_sort_key(self, line: Line, prod: Product) -> tuple[int, int, int]:
        verdict = self._row_sniff_verdict(line, prod.id)
        if verdict is None:
            return (1, 0, 0 if prod.opened else 1)
        if verdict.breaks:
            return (2, 0, 0 if prod.opened else 1)
        return (0, -verdict.met_count, 0 if prod.opened else 1)

    def _note_drop(self, reason: str) -> None:
        self.drop_reasons[reason] = self.drop_reasons.get(reason, 0) + 1

    def _aisle_ok(self, prod: Product, line: Line) -> bool:
        if aisle_audience_veto(prod, self.query or ""):
            return False
        return True

    def _finalists(self, line: Line, limit: int | None = None) -> list[Product]:
        """Top candidates to open before deciding: right aisle, in stock, under the cap, name overlap."""

        if limit is None:
            limit = 5 if len(self.lines) <= 1 else 2
        pool = [prod for prod in line.pool.values() if prod.from_search or not prod.anchor]
        # Prefer the same order the decider will see: ranked soft takes first.
        ranked = [prod for prod in self._ranked(line) if prod in pool or prod.id in line.pool]
        picked: list[Product] = []
        for prod in ranked:
            if prod.stock is False or notes_say_sold_out(prod) or not enough_stock(prod, line.qty):
                continue
            if not self._affordable(prod, line):
                continue
            if prod not in picked:
                picked.append(prod)
            if len(picked) >= limit:
                return picked
        scored: list[tuple[tuple[Any, ...], Product]] = []
        for prod in pool:
            if prod.id in {p.id for p in picked}:
                continue
            if prod.stock is False or notes_say_sold_out(prod) or not enough_stock(prod, line.qty):
                continue
            if not self._affordable(prod, line):
                continue
            audience = 1 if aisle_audience_veto(prod, self.query or "") else 0
            aisle_hit = 0 if aisle_covers(prod, line, self.query or "") else 1
            scored.append(
                (
                    (
                        audience,
                        aisle_hit,
                        -confirmed_needs(prod, line),
                        -name_overlap(prod, line),
                        -self._match_score(prod, line),
                        prod.price is None,
                        prod.price if prod.price is not None else 10**12,
                        prod.id,
                    ),
                    prod,
                )
            )
        scored.sort(key=lambda item: item[0])
        for _key, prod in scored:
            picked.append(prod)
            if len(picked) >= limit:
                break
        return picked

    def _queue_extra_opens(self, line: Line, limit: int = 3) -> int:
        """Open a few more unread rows. Returns how many were queued."""

        if not self.inspect or self._time_low():
            return 0
        if self.max_steps - self.step <= 12:
            return 0
        if len(self.lines) > 1:
            limit = min(limit, 2)
        ranked = self._ranked(line)
        ids = [
            prod.id
            for prod in ranked
            if not prod.opened and prod.id not in line.decide_exclude
        ]
        primed = self.prime_product_pages(line, ids, keep=limit)
        if primed:
            return len(primed)
        queued = {pid for _, pid in line.opens}
        added = 0
        for prod in ranked:
            if prod.opened or prod.id in queued or prod.id in line.decide_exclude:
                continue
            line.opens.append((self.inspect[0].name, prod.id))
            queued.add(prod.id)
            added += 1
            if added >= limit:
                break
        return added

    def _verify_open(self, line: Line) -> None:
        """While no listing shows every stated requirement, read one more candidate's record."""

        if not self.inspect or self.endgame or self._time_low() or not line.opens_ready:
            return
        room = (4 if self.strict else 2) if len(self.lines) > 1 else (9 if self.strict else 5)
        if line.open_at < len(line.opens) or line.extra_opens >= room or self.max_steps - self.step <= 10:
            return
        stated = bool(line.hard_musts or line.musts or self._live_hints(line))
        if not stated:
            return
        queued = {pid for _, pid in line.opens}
        if self.strict:
            ranked = self._ranked(line)
            if any(self._strict_ok(prod, line) for prod in ranked):
                return
            for prod in ranked:
                if prod.opened or prod.id in queued:
                    continue
                line.opens.append((self.inspect[0].name, prod.id))
                line.extra_opens += 1
                return
            return
        if not (line.hard_musts or line.musts) or self._shown_listing(line):
            pick = self._choose(line)
            if pick is not None and not pick.opened and pick.id not in queued:
                line.opens.append((self.inspect[0].name, pick.id))
                line.extra_opens += 1
            return
        for prod in self._ranked(line):
            if prod.opened or prod.id in queued:
                continue
            line.opens.append((self.inspect[0].name, prod.id))
            line.extra_opens += 1
            return

    def _next_verb(self, line: Line) -> Any:
        for value in self._ordered_verbs():
            if value not in line.verbs_tried:
                if self._meaning(self.cart_tool, self.cart_enum, value) == "remove" and any(
                    self._meaning(self.cart_tool, self.cart_enum, other) == "add" for other in self._ordered_verbs()
                ):
                    continue
                return value
        return None

    def _ranked(self, line: Line) -> list[Product]:
        pool = [prod for prod in line.pool.values() if prod.from_search or not prod.anchor]

        def stock_ok(prod: Product) -> bool:
            if not self.plan["in_stock_only"]:
                return True
            return prod.stock is not False

        def must_ok(prod: Product, strict: bool) -> bool:
            if not line.musts:
                return True
            for must in line.musts:
                need = {token for token in tokens(must) if len(token) >= 3}
                if not need:
                    continue
                if strict and not need <= prod.tokens:
                    return False
                if not strict and not (need & prod.tokens):
                    return False
            return True

        tiers = [
            [prod for prod in pool if stock_ok(prod) and self._affordable(prod, line) and must_ok(prod, True)],
            [prod for prod in pool if stock_ok(prod) and self._affordable(prod, line) and must_ok(prod, False)],
            [prod for prod in pool if stock_ok(prod) and self._affordable(prod, line)],
            [prod for prod in pool if stock_ok(prod)],
        ]

        def order(group: list[Product]) -> list[Product]:
            fitting: list[Product] = []
            for prod in group:
                if self._qualifies(prod, line):
                    fitting.append(prod)
                elif aisle_covers(prod, line, self.query or "") and self._aisle_ok(prod, line):
                    # Keep a right-aisle row even when a noun filter missed.
                    fitting.append(prod)
            sniff_ids = [prod.id for prod in fitting if not (prod.opened and prod.nested)]
            if sniff_ids:
                self.sniff_rows(line, sniff_ids)

            def shown(prod: Product) -> int:
                return 0 if requirement_status(prod, line) == "yes" else 1

            core = self._core_word(line)

            def hinted(prod: Product) -> int:
                # A field the shopper named, holding some other value, ranks behind the rest.
                # Words put right after the product name rank a listing that shows them first.
                return self._unmet(prod, line)

            def titled(prod: Product) -> int:
                # The product noun in a short field means the listing is that kind of item.
                head = tokens(" ".join(prod.shorts.values()))
                return 0 if core and same_word(core, head) else 1

            def aisle_rank(prod: Product) -> int:
                if aisle_audience_veto(prod, self.query or ""):
                    return 2
                return 0 if aisle_covers(prod, line, self.query or "") else 1

            # Aisle cover first, then shown needs, then name overlap and price.
            if self._wants_cheap():
                return sorted(
                    fitting,
                    key=lambda prod: (
                        self._sniff_sort_key(line, prod),
                        aisle_rank(prod),
                        shown(prod),
                        hinted(prod),
                        -name_overlap(prod, line),
                        prod.price is None,
                        prod.price if prod.price is not None else 10**12,
                        titled(prod),
                        -self._match_score(prod, line),
                    ),
                )
            return sorted(
                fitting,
                key=lambda prod: (
                    self._sniff_sort_key(line, prod),
                    aisle_rank(prod),
                    shown(prod),
                    hinted(prod),
                    -name_overlap(prod, line),
                    -self._match_score(prod, line),
                    prod.price is None,
                    prod.price if prod.price is not None else 10**12,
                    titled(prod),
                ),
            )

        for tier in tiers:
            ranked = order(tier) if tier else []
            if ranked:
                return ranked
        return []

    def _unmet(self, prod: Product, line: Line) -> int:
        """How many spoken phrases the listing does not show, plus a field that names another value."""

        blob = set(prod.tokens)
        count = 0
        for hint in self._live_hints(line):
            if not all(same_word(word, blob) for word in content_words(hint)):
                count += 1
        if field_clash(prod, self.query):
            count += 3
        return count

    def _core_word(self, line: Line) -> str | None:
        source = line.base_query if phrase_ok(line.base_query) else line.label
        words = [word for word in content_words(source) if word not in _PROCESS_WORDS][:5]
        if not words:
            words = [word for word in content_words(line.label) if word not in _PROCESS_WORDS][:5]
        return words[-1] if words else None

    def _need(self, line: Line) -> set[str]:
        spoken = [query for query in line.queries if not self._is_wider(line, query)]
        blob = " ".join([line.label, *spoken, *line.musts])
        return {token for token in tokens(blob) if token not in _NOISE and len(token) >= 3}

    def _match_score(self, prod: Product, line: Line) -> int:
        need = self._need(line)
        prefer = {token for pref in line.prefs for token in tokens(pref) if len(token) >= 3}
        if not need and not prefer:
            return 1
        title = " ".join(prod.shorts.values())
        description = " ".join(text for text in prod.texts if len(text) > 40)
        fields = " ".join(list(prod.nested.values()) + list(prod.shorts.values()))
        return (
            3 * len(need & tokens(title))
            + 2 * len(need & tokens(description))
            + len(need & tokens(fields))
            + len(prefer & tokens(title))
            + len(prefer & tokens(fields))
        )

    def _listing_text(self, prod: Product) -> str:
        parts = list(prod.shorts.values()) + list(prod.nested.values()) + list(prod.texts)
        return " ".join(parts)

    def _other_kind(self, prod: Product, line: Line) -> bool:
        """The listing's own short fields name another wish of the request and nothing of this one."""

        if len(self.lines) < 2:
            return False
        ours = {w for w in content_words(line.label) + content_words(line.base_query or "") if len(w) >= 3}
        ours -= _PROCESS_WORDS
        if not ours:
            return False
        shown = tokens(" ".join(v for v in list(prod.shorts.values()) + list(prod.nested.values()) if isinstance(v, str) and len(v) <= 70))
        if any(same_word(word, shown) for word in ours):
            return False
        theirs: set[str] = set()
        for other in self.lines:
            if other is not line:
                theirs |= {w for w in content_words(other.label) if len(w) >= 3}
        theirs -= ours
        theirs -= _PROCESS_WORDS
        return any(same_word(word, shown) for word in theirs)

    def _field_vocab(self, line: Line) -> set[str]:
        """Words of the field names and field values the catalog shows for this line, once any listing has fields."""

        pool = [item for item in line.pool.values() if item.from_search or not item.anchor]
        signature = (len(pool), sum(len(item.nested) for item in pool))
        cached = line.vocab_cache
        if cached is None or cached[0] != signature:
            vocab: set[str] = set()
            for item in pool:
                for key, raw in item.nested.items():
                    vocab |= tokens(re.sub(r"[_\-]+", " ", str(key)))
                    if isinstance(raw, str) and len(raw) <= 60:
                        vocab |= tokens(raw)
            cached = (signature, vocab)
            line.vocab_cache = cached
        return cached[1]

    def _live_hints(self, line: Line) -> list[str]:
        """Spoken traits that name something the catalog has a field for. Story words are dropped once fields are visible."""

        vocab = self._field_vocab(line)
        if not vocab:
            return list(line.hints)
        noun = self._core_word(line)
        kept: list[str] = []
        for hint in line.hints:
            words = [w for w in content_words(hint) if w != noun and w not in _PROCESS_WORDS]
            if re.search(r"\d", hint) or condition_bucket(hint) or any(same_word(w, vocab) for w in words):
                kept.append(hint)
        return kept

    def _claims(self, line: Line) -> list[str]:
        found: list[str] = []
        for text in list(line.hard_musts) + list(line.musts) + self._live_hints(line):
            if not isinstance(text, str) or not text.strip() or text in found or bound_kind(text):
                continue
            found.append(text)
        return found

    def _noun_set(self, line: Line) -> set[str]:
        bits = content_words(line.label) + content_words(line.base_query or "")
        return {w for w in bits if w not in _PROCESS_WORDS}

    def _claim_states(self, prod: Product, line: Line) -> list[tuple[str, str]]:
        claims = self._claims(line)
        signature = (id(line), len(prod.nested), len(prod.shorts), len(prod.texts), tuple(claims), len(self.seen))
        cached = prod.claim_cache.get(signature)
        if cached is None:
            noun = self._noun_set(line)
            populated = {key for item in self.seen_products() for key in item.shorts}
            cached = [(claim, claim_state(prod, claim, noun, populated)) for claim in claims]
            prod.claim_cache = {signature: cached}
        return cached

    def seen_products(self) -> list[Product]:
        return [item for other in self.lines for item in other.pool.values()]

    def _claim_clash(self, prod: Product, line: Line) -> bool:
        return any(state == "no" for _claim, state in self._claim_states(prod, line))

    def _slot_known(self, line: Line, claim: str) -> bool:
        noun = self._noun_set(line)
        return any(claim_named(prod, claim, noun) for prod in line.pool.values() if prod.nested)

    def _text_shows(self, prod: Product, line: Line, claim: str) -> bool:
        """True when every content word of the trait appears somewhere in the listing's own text."""

        noun = self._noun_set(line)
        _prop, value = split_constraint(claim)
        words = [w for w in content_words(value or claim) if w not in _PROCESS_WORDS and w not in noun and w not in _GENERIC_KEY]
        return bool(words) and all(same_word(w, prod.tokens) for w in words)

    def _loose_open(self, prod: Product, line: Line) -> list[str]:
        """Stated traits the listing neither shows in a field nor names anywhere in its text."""

        silent = [
            claim
            for claim, state in self._claim_states(prod, line)
            if state != "yes" and not self._text_shows(prod, line, claim)
        ]
        for bound in line.bounds:
            if bound.prop and bound_status(prod, bound) != "yes":
                silent.append(f"{bound.prop}: {bound.kind} {bound.number:g}")
        return silent

    def _fully_shown(self, line: Line) -> bool:
        """True when some listing of the line is stocked, fits, and shows every stated trait."""

        key = (self.step, len(line.pool), len(line.blocked))
        cached = line.full_cache
        if cached is not None and cached[0] == key:
            return cached[1]
        found = False
        for item in line.pool.values():
            if item.stock is False or item.id in line.blocked:
                continue
            states = self._claim_states(item, line)
            if not states or any(state == "no" for _claim, state in states) or self._loose_open(item, line):
                continue
            if self._qualifies(item, line):
                found = True
                break
        line.full_cache = (key, found)
        return found

    def _strict_ok(self, prod: Product, line: Line) -> bool:
        """With a plain-refusal request, no stated trait may be contradicted by the listing's own fields.

        A trait the listing is silent on counts once the listing has been read, but only while no
        other listing of the line shows every trait."""

        if not self.strict:
            return True
        states = self._claim_states(prod, line)
        if any(bound.prop and bound_status(prod, bound) == "no" for bound in line.bounds):
            return False
        if not states and not any(bound.prop for bound in line.bounds):
            return True
        if any(state == "no" for _claim, state in states):
            return False
        if not line.hard_musts and not line.musts and not any(bound.prop for bound in line.bounds):
            return False
        silent = self._loose_open(prod, line)
        if not silent:
            return True
        if self.inspect and not prod.nested:
            return False
        if self.inspect and sum(1 for item in line.pool.values() if item.nested) < 3:
            return False
        for claim in silent:
            if self._slot_known(line, claim):
                return False
        return not self._fully_shown(line)

    def _cleared(self, prod: Product, line: Line) -> bool:
        """The last look before a listing goes into the cart."""

        if prod.stock is False or prod.id in line.blocked:
            return False
        if self._reread_blocks(prod, line):
            return False
        if not self._can_take(prod, line):
            return False
        return not self._contradicts(prod, line)

    def _contradicts(self, prod: Product, line: Line) -> bool:
        blob = self._listing_text(prod).lower()
        reqs: list[str] = []
        for must in line.hard_musts or line.musts:
            reqs.extend(word for word in content_words(must) if word not in _PROCESS_WORDS)
        for word in reqs:
            if re.search(rf"\b(?:no|not|without|never)\s+{re.escape(word)}\b", blob):
                return True
        if field_clash(prod, self.query):
            return True
        if self._claim_clash(prod, line):
            return True
        return self._slot_clash(prod, line)

    def _slot_clash(self, prod: Product, line: Line) -> bool:
        """A field the request spells a value for holds another value here, as the catalog shows it."""

        pool = [item for other in self.lines for item in other.pool.values() if item.from_search or not item.anchor]
        signature = (len(pool), sum(len(item.nested) + len(item.shorts) for item in pool), self.query)
        cached = line.slot_cache
        if cached is None or cached[0] != signature:
            cached = (signature, named_slots(self.query or "", pool, self._core_word(line)))
            line.slot_cache = cached
        return slot_clash(prod, cached[1], self.query or "")

    def _affordable_at(self, prod: Product, line: Line, price: float) -> bool:
        saved = prod.price
        prod.price = price
        try:
            return self._affordable(prod, line)
        finally:
            prod.price = saved

    def _reread_blocks(self, prod: Product, line: Line) -> bool:
        """The listing and seller notes, read once more before the cart: sold out, or a price over the cap."""

        if notes_say_sold_out(prod):
            prod.stock = False
            return True
        if prod.title_key and prod.title_key in self.sold_titles and not prod.has_flag:
            prod.stock = False
            return True
        if not self.plan["budget"]:
            return False
        for text in prod.texts:
            for match in _NOTED_PRICE.finditer(text):
                try:
                    noted = float(match.group(1).replace(",", ""))
                except ValueError:
                    continue
                if prod.price is not None and abs(noted - prod.price) < 1e-9:
                    continue
                if not self._affordable_at(prod, line, noted):
                    return True
        return False

    def _qualifies(self, prod: Product, line: Line) -> bool:
        if prod.stock is False:
            return False
        if not enough_stock(prod, line.qty):
            return False
        if not self._affordable(prod, line):
            return False
        blob = tokens(self._listing_text(prod))
        source = line.base_query if phrase_ok(line.base_query) else line.label
        item_words = [word for word in content_words(source) if word not in _PROCESS_WORDS][:5]
        if not item_words:
            item_words = [word for word in content_words(line.label) if word not in _PROCESS_WORDS][:5]
        if not item_words:
            return False
        core = item_words[-1]
        if not same_word(core, blob):
            return False
        if not names_the_kind(prod, core, tokens(line.base_query or "") | tokens(line.label)):
            return False
        if self._other_kind(prod, line):
            return False
        stated = [
            word
            for word in item_words
            if word == core or same_word(word, tokens(self.query or ""))
        ]
        if len(stated) >= 2:
            overlap = [word for word in stated if same_word(word, blob)]
            if len(overlap) < 2 and not _title_covered(prod, stated):
                return False
        if self._contradicts(prod, line):
            return False
        if requirement_status(prod, line) == "no":
            return False
        return True

    def _plausible(self, prod: Product, line: Line) -> bool:
        """A search hit that is in stock and not contradicted by an explicit requirement."""

        if prod.stock is False or prod.id in line.blocked:
            return False
        if prod.anchor and not prod.from_search:
            return False
        if not self._affordable(prod, line):
            return False
        if self._contradicts(prod, line):
            return False
        if requirement_status(prod, line) == "no":
            return False
        return True

    def _hard_veto(self, prod: Product, line: Line) -> bool:
        """Sold out, over the money cap, or an explicit structured contradiction."""

        if self._buy_veto_kind(prod, line):
            return True
        # Text-only negation without a structured field still blocks non-decide paths.
        if self._contradicts(prod, line) and prod.id not in self.decide_ok:
            return True
        return False

    def _soft_take(self, prod: Product, line: Line) -> bool:
        """Fit for decide/ask: silent fields stay open; only hard vetoes block."""

        if prod.id in line.blocked:
            return False
        if self._hard_veto(prod, line):
            return False
        if self._value_blocks_must(prod, line):
            return False
        return self._qualifies(prod, line)

    def _value_blocks_must(self, prod: Product, line: Line) -> bool:
        """A compact field holds another value while a stated need is absent from the row."""

        needs = [
            word
            for must in line.musts
            for word in content_words(must)
            if len(word) >= 3 and word not in _PROCESS_WORDS
        ]
        if not needs:
            return False
        noun = set(content_words(line.label))
        missing = [word for word in needs if not same_word(word, prod.tokens)]
        if not missing:
            return False
        for key, raw in list(prod.nested.items()) + list(prod.shorts.items()):
            if identity_key(key):
                continue
            plain = plain_key(key)
            if not plain or plain == "title" or "title" in plain:
                continue
            if not isinstance(raw, str) or _nullish(raw) or len(raw) > 24 or len(raw.split()) > 2:
                continue
            val = set(content_words(raw))
            if not val or val & noun:
                continue
            if len(val) > 2:
                continue
            if any(same_word(word, val) for word in needs):
                continue
            return True
        return False

    def _decide_rows(self, line: Line) -> list[dict[str, Any]]:
        needs = list(line.hard_musts or line.musts or [])
        request = self.query or ""
        rows: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        def add(prod: Product) -> None:
            if prod.id in seen_ids or prod.id in line.decide_exclude:
                return
            if prod.anchor and not prod.from_search and not prod.opened:
                return
            seen_ids.add(prod.id)
            rows.append(
                compact_row(
                    prod,
                    needs=needs,
                    within_cap=self._affordable(prod, line),
                    request=request,
                )
            )

        ranked = self._ranked(line)
        for prod in ranked:
            add(prod)
            if len(rows) >= 12:
                break
        # Never send only one row when more qualifying rows exist.
        if len(rows) < 2:
            for prod in self._ranked(line) + list(line.pool.values()):
                if prod.stock is False or not self._affordable(prod, line):
                    self._note_drop("stock_or_cap")
                    continue
                if not self._aisle_ok(prod, line):
                    self._note_drop("aisle_audience")
                    continue
                add(prod)
                if len(rows) >= 12:
                    break
        if not rows:
            for prod in list(line.pool.values())[:12]:
                add(prod)
        return rows

    def _shopper_replies(self) -> list[str]:
        found: list[str] = []
        for turn in self.dialogue[-8:]:
            if not isinstance(turn, dict):
                continue
            obs = turn.get("observation")
            text = ""
            if isinstance(obs, dict):
                for key in ("reply", "message", "text", "content", "said"):
                    raw = obs.get(key)
                    if isinstance(raw, str) and raw.strip():
                        text = raw.strip()
                        break
                if not text:
                    for key, raw in obs.items():
                        if isinstance(raw, str) and 2 <= len(raw) <= 240 and not raw.startswith("{"):
                            text = raw.strip()
                            break
            if text:
                found.append(text[:240])
        return found[-4:]

    def _best_soft(self, line: Line) -> Product | None:
        """Best in-stock, in-cap row with no hard contradiction. Silence ranks below confirmation."""

        cands = [prod for prod in self._ranked(line) if self._soft_take(prod, line)]
        if not cands:
            cands = [prod for prod in line.pool.values() if self._soft_take(prod, line)]
        if not cands:
            return None

        def rank(prod: Product) -> tuple[Any, ...]:
            shown = confirmed_needs(prod, line)
            aisle = 0 if aisle_covers(prod, line, self.query or "") else 1
            price = prod.price if prod.price is not None else 10**12
            if self._wants_cheap():
                return (aisle, -shown, price, prod.id)
            pick = str(self.plan.get("pick") or "")
            if pick in ("best", "most"):
                return (aisle, -shown, price, prod.id)
            if pick in ("least",):
                return (aisle, -shown, -price if prod.price is not None else 10**12, prod.id)
            return (aisle, -shown, price, prod.id)

        return sorted(cands, key=rank)[0]

    def _best_verified(
        self,
        line: Line,
        *,
        rejected: set[str] | None = None,
        require_all_shown: bool = True,
    ) -> Product | None:
        """Best row that shows every need, matches aisle, and was not rejected by the decider."""

        blocked = rejected or set()
        cands: list[Product] = []
        for prod in self._ranked(line) + list(line.pool.values()):
            if prod.id in blocked or prod.id in line.blocked or prod.id in line.decide_exclude:
                continue
            if not self._soft_take(prod, line):
                continue
            if not self._aisle_ok(prod, line):
                continue
            if product_aisle(prod) and category_tokens(line, self.query or ""):
                if not aisle_covers(prod, line, self.query or ""):
                    continue
            if require_all_shown and not needs_positively_shown(prod, line):
                continue
            if prod not in cands:
                cands.append(prod)
        if not cands:
            return None

        def rank(prod: Product) -> tuple[Any, ...]:
            shown = confirmed_needs(prod, line)
            price = prod.price if prod.price is not None else 10**12
            return (-shown, -name_overlap(prod, line), price, prod.id)

        return sorted(cands, key=rank)[0]

    def _buy_veto_kind(self, prod: Product, line: Line) -> str | None:
        """Stock, money, or structured-field clash. Soft silence is not a veto."""

        if prod.stock is False or not enough_stock(prod, line.qty) or notes_say_sold_out(prod):
            return "out_of_stock"
        if not self._affordable(prod, line):
            return "over_cap"
        if requirement_status(prod, line) == "no" or field_clash(prod, self.query):
            return "field_clash"
        if self._claim_clash(prod, line) or self._slot_clash(prod, line):
            return "contradiction"
        return None

    def _log_veto(self, kind: str, prod: Product | None = None) -> None:
        self.veto_counts[kind] = self.veto_counts.get(kind, 0) + 1
        try:
            print("veto", {"kind": kind, "id": getattr(prod, "id", None)})
        except Exception:
            pass

    def _filter_rejections(self, line: Line, guarded: dict[str, Any]) -> list[dict[str, Any]]:
        """Drop stock/money rejections that code can disprove."""

        kept: list[dict[str, Any]] = []
        for item in guarded.get("rejections") or []:
            if not isinstance(item, dict):
                continue
            pid = item.get("listing_id")
            kind = str(item.get("reason_kind") or "")
            prod = line.pool.get(pid) if isinstance(pid, str) else None
            if prod is not None:
                if kind == "over_cap" and self._affordable(prod, line):
                    continue
                if kind in ("out_of_stock", "nostock", "sold_out") and prod.stock is not False and enough_stock(
                    prod, line.qty
                ) and not notes_say_sold_out(prod):
                    continue
            kept.append(item)
        return kept

    def _closest_stocked(self, line: Line) -> Product | None:
        """Closest in-stock, in-cap row even when a stated need clashes."""

        cands = []
        for prod in line.pool.values():
            if prod.id in line.blocked:
                continue
            if prod.stock is False or not enough_stock(prod, line.qty) or notes_say_sold_out(prod):
                continue
            if not self._affordable(prod, line):
                continue
            if not self._qualifies(prod, line) and requirement_status(prod, line) == "no":
                # keep near-misses that still name the item
                if not same_word(self._core_word(line) or "", prod.tokens):
                    continue
            cands.append(prod)
        if not cands:
            return None
        return sorted(cands, key=lambda prod: (-confirmed_needs(prod, line), prod.price is None, prod.price or 10**12))[0]

    def _buy_from_prod(self, line: Line, prod: Product, reason: str) -> dict[str, Any]:
        return {
            "action": "buy",
            "listing_id": prod.id,
            "quantity": line.qty,
            "question": None,
            "reason": reason[:120],
            "rejections": [],
        }

    def _normalize_decide(self, line: Line, guarded: dict[str, Any] | None, seen: set[str]) -> dict[str, Any] | None:
        """Buy stays. Decline/ask become a buy only when every need is shown on a matching aisle row."""

        if guarded is None:
            return None
        action = guarded.get("action")
        rejected = {
            str(item.get("listing_id"))
            for item in (guarded.get("rejections") or [])
            if isinstance(item, dict) and item.get("listing_id")
        }
        if action == "buy":
            return guarded
        if action == "ask":
            question = guarded.get("question")
            pair = self._option_pair(line)
            if not pair:
                best = self._best_verified(line, rejected=rejected)
                if best is not None:
                    self.decline_overrides += 1
                    return self._buy_from_prod(line, best, "ask without open trait")
                if self._maybe_rerun_decide(line):
                    return None
                return guarded
            if isinstance(question, str) and question.strip():
                low = question.lower()
                if any(word in low for word in ("brand", "seller", "maker", "vendor", "store", "aisle", "category", "option")):
                    guarded = {**guarded, "question": None}
            return guarded
        if action == "decline":
            best = self._best_verified(line, rejected=rejected)
            if best is not None:
                self.decline_overrides += 1
                try:
                    print("decline_override", {"id": best.id, "reason": guarded.get("reason"), "seen": len(seen)})
                except Exception:
                    pass
                return self._buy_from_prod(line, best, "override decline")
            if self._maybe_rerun_decide(line):
                return None
            return guarded
        return guarded

    def _maybe_rerun_decide(self, line: Line) -> bool:
        """Open a few unread rows and allow one more decide pass."""

        if line.decide_rerun >= 1 or self._time_low():
            return False
        added = self._queue_extra_opens(line, 3)
        line.decide_rerun += 1
        self.decide_reruns += 1
        line._await_opens = True  # type: ignore[attr-defined]
        try:
            print("decide_rerun", {"added": added, "exclude": sorted(line.decide_exclude)})
        except Exception:
            pass
        return True

    def _run_decider(self, line: Line) -> dict[str, Any] | None:
        def build_sets(rows: list[dict[str, Any]]) -> tuple[set[str], set[str], set[str]]:
            seen = {row["id"] for row in rows}
            stocked = {
                prod.id
                for prod in line.pool.values()
                if prod.id in seen
                and prod.stock is not False
                and enough_stock(prod, line.qty)
                and not notes_say_sold_out(prod)
            }
            affordable = {
                prod.id
                for prod in line.pool.values()
                if prod.id in seen and self._affordable(prod, line)
            }
            return seen, stocked, affordable

        def accept(
            data: Any,
            *,
            seen: set[str],
            stocked: set[str],
            affordable: set[str],
            allow_false_reject_rerun: bool,
        ) -> dict[str, Any] | None:
            content = (message_of(data).get("content") if data else "") or ""
            parsed = parse_decide(parse_json_blob(content))
            guarded = guard_decide(parsed, seen, stocked=stocked, affordable=affordable, want_qty=line.qty)
            if guarded is None:
                return None
            filtered = self._filter_rejections(line, guarded)
            if guarded.get("action") == "decline" and not filtered and (guarded.get("rejections") or []):
                if allow_false_reject_rerun and line.decide_rerun < 1:
                    line.decide_rerun += 1
                    self.decide_reruns += 1
                    line._force_retry = True  # type: ignore[attr-defined]
                    return None
                guarded = {**guarded, "rejections": []}
            else:
                guarded = {**guarded, "rejections": filtered}
            if guarded.get("action") == "buy":
                prod = line.pool.get(str(guarded.get("listing_id")))
                if prod is None:
                    return None
                kind = self._buy_veto_kind(prod, line)
                if kind:
                    self._log_veto(kind, prod)
                    line.decide_exclude.add(prod.id)
                    if allow_false_reject_rerun and line.decide_rerun < 1:
                        line.decide_rerun += 1
                        self.decide_reruns += 1
                        line._force_retry = True  # type: ignore[attr-defined]
                    return None
            return self._normalize_decide(line, guarded, seen)

        rows = self._decide_rows(line)
        if not rows:
            return {
                "action": "decline",
                "listing_id": None,
                "quantity": line.qty,
                "question": None,
                "reason": "none seen",
                "rejections": [],
            }
        payload = {
            "task": "decide",
            "request": (self.query or "")[:900],
            "replies": self._shopper_replies(),
            "product": line.label,
            "quantity": line.qty,
            "money": self.plan.get("budget"),
            "requirements_ledger": format_force_ledger(self, tags=True, line=line),
            "reading_contract": ATTR_READ_CONTRACT,
            "rows": rows,
        }
        messages = [
            {"role": "system", "content": _GUIDE_DECIDE},
            {"role": "user", "content": json.dumps(payload, default=str)},
        ]
        seen, stocked, affordable = build_sets(rows)
        self.decide_runs += 1
        first = self._complete("decide", messages, None, None, lanes=("heavy",))
        guarded = accept(
            first,
            seen=seen,
            stocked=stocked,
            affordable=affordable,
            allow_false_reject_rerun=True,
        )
        if guarded is not None:
            return guarded
        if getattr(line, "_force_retry", False):
            line._force_retry = False  # type: ignore[attr-defined]
            rows = self._decide_rows(line)
            payload["rows"] = rows
            messages = [
                {"role": "system", "content": _GUIDE_DECIDE},
                {"role": "user", "content": json.dumps(payload, default=str)},
            ]
            seen, stocked, affordable = build_sets(rows)
            self.decide_runs += 1
            retry = self._complete("decide", messages, None, None, lanes=("heavy", "spare"))
            guarded = accept(
                retry,
                seen=seen,
                stocked=stocked,
                affordable=affordable,
                allow_false_reject_rerun=False,
            )
            if guarded is not None:
                return guarded
        second = self._complete("decide", messages, None, None, lanes=("spare",))
        return accept(
            second,
            seen=seen,
            stocked=stocked,
            affordable=affordable,
            allow_false_reject_rerun=False,
        )

    def _ensure_decided(self, line: Line) -> None:
        if line.decide_done:
            return
        if not line.paging_done or line.open_at < len(line.opens):
            return
        if self._pending_copy(line):
            return
        try:
            result = self._run_decider(line)
        except Exception:
            result = None
        if getattr(line, "_await_opens", False):
            line._await_opens = False  # type: ignore[attr-defined]
            line.decide_done = False
            line.decide = None
            line.decide_fallback = False
            return
        line.decide_done = True
        if result is None:
            line.decide_fallback = True
            line.decide = None
            return
        line.decide = result
        line.decide_fallback = False
        action = result.get("action")
        if action == "decline":
            kind = "decline"
            rejections = result.get("rejections") or []
            if rejections:
                kind = str(rejections[0].get("reason_kind") or kind)
            self.decline_reasons[kind] = self.decline_reasons.get(kind, 0) + 1
        if action == "ask":
            self.ask_events += 1
        if action == "buy" and isinstance(result.get("listing_id"), str):
            self.decide_ok.add(result["listing_id"])

    def _decide_question(self, line: Line) -> str | None:
        # Prefer a code-built trait question; model text is only a fallback when it is clean.
        built = self._question(line)
        if built:
            return built
        decided = line.decide or {}
        raw = decided.get("question") if isinstance(decided, dict) else None
        if isinstance(raw, str) and raw.strip():
            low = raw.lower()
            if any(word in low for word in ("brand", "seller", "maker", "vendor", "store", "p-")):
                return None
            text = shopper_text(raw.strip())
            clipped = clip_text(text, self.ask_param)
            if clipped:
                return clipped
        return None

    def _pre_decline_question(self, line: Line) -> str | None:
        """Last chance: ask whether the closest in-stock, in-cap row is acceptable."""

        if self.ask_tool is None or self._time_low() or line.asked:
            return None
        try:
            cap = int(self.plan.get("message_cap") or 0)
        except (TypeError, ValueError):
            cap = 0
        # Do not spend probe budget here beyond the shared ≤2 ask hard cap.
        if self.asks_sent >= max(0, min(2, cap, int(self.ask_target or 0) or 2)):
            return None
        prod = self._closest_stocked(line)
        if prod is None:
            return None
        product = product_phrase(line.label, self.query) or line.label
        title = ""
        if prod.shorts:
            title = max((str(v) for v in prod.shorts.values() if isinstance(v, str)), key=len, default="")
        detail = title[:40] if title else (prod.id[-6:] if prod.id else "this one")
        # Avoid ids in the spoken text.
        if _ID_FIND.search(detail):
            detail = "this one"
        price = f" at {int(prod.price)}" if prod.price is not None else ""
        text = shopper_text(f"Would the {product} ({detail}{price}) work for you?")
        clipped = clip_text(text, self.ask_param)
        if clipped:
            self.question_props["pre_decline"] = self.question_props.get("pre_decline", 0) + 1
        return clipped or None

    def _choose(self, line: Line) -> Product | None:
        """A stocked listing that is not contradicted. An unverified preference does not veto."""

        pinned = self._pinned_pick(line)
        if pinned is not None:
            return pinned
        if line.decide and not line.decide_fallback:
            action = line.decide.get("action")
            if action == "buy":
                pid = line.decide.get("listing_id")
                prod = line.pool.get(pid) if isinstance(pid, str) else None
                if prod is not None and prod.id not in line.blocked and prod.id not in line.decide_exclude:
                    kind = self._buy_veto_kind(prod, line)
                    if kind is None:
                        return prod
                    self._log_veto(kind, prod)
                    line.decide_exclude.add(prod.id)
                    if line.decide_rerun < 1:
                        line.decide_rerun += 1
                        self.decide_reruns += 1
                        line.decide = None
                        line.decide_done = False
                        self._queue_extra_opens(line, 3)
                    return None
            elif action == "decline":
                return None
            elif action == "ask":
                return None
        if line.decide_fallback:
            # Model never answered: walk ranked like a normal pick. Not a decline override.
            pass
        ranked = self._ranked(line)
        plain = [
            prod
            for prod in ranked
            if prod.id not in line.blocked
            and prod.id not in line.decide_exclude
            and prod.stock is not False
            and not aisle_audience_veto(prod, self.query or "")
        ]
        walk = plain if plain else ranked
        walk = sorted(walk, key=lambda prod: self._sniff_sort_key(line, prod))
        top_ids = [prod.id for prod in walk if not prod.opened][:6]
        if top_ids:
            self.prime_product_pages(line, top_ids, keep=3)
        for prod in walk:
            if prod.id in line.blocked or prod.id in line.decide_exclude or prod.stock is False:
                continue
            verdict = self._row_sniff_verdict(line, prod.id)
            if verdict is not None and verdict.breaks:
                continue
            if requirement_status(prod, line) == "no":
                continue
            if field_clash(prod, self.query):
                continue
            if not self._strict_ok(prod, line):
                continue
            if verdict is not None and verdict.met_count > 0:
                return prod
        for prod in walk:
            if prod.id in line.blocked or prod.id in line.decide_exclude or prod.stock is False:
                continue
            verdict = self._row_sniff_verdict(line, prod.id)
            if verdict is not None and verdict.breaks:
                continue
            if requirement_status(prod, line) == "no":
                continue
            if field_clash(prod, self.query):
                continue
            if not self._strict_ok(prod, line):
                continue
            return prod
        return self._best_soft(line)

    def _any_match(self, line: Line) -> Product | None:
        """A stocked listing from the line, used after a price note."""

        saved = self.plan.get("budget")
        self.plan["budget"] = None
        try:
            fitting = [
                prod
                for prod in line.pool.values()
                if prod.stock is not False and prod.id not in line.blocked and self._qualifies(prod, line)
            ]
        finally:
            self.plan["budget"] = saved
        pool = fitting
        if not pool:
            return None
        return sorted(pool, key=lambda prod: (prod.price is None, prod.price if prod.price is not None else 10**12))[0]

    def _basket_ready(self) -> bool:
        if not self.lines:
            return False
        for line in self.lines:
            if line.chosen is None or line.chosen.id in line.blocked:
                return False
            if line.chosen.stock is False:
                return False
            if line.chosen.id in self.recover_ids:
                continue
            if not self._qualifies(line.chosen, line):
                return False
            if requirement_status(line.chosen, line) == "no":
                return False
        return True

    def _affordable(self, prod: Product, line: Line) -> bool:
        budget = self.plan["budget"]
        if not budget or prod.price is None:
            return True
        if budget["scope"] == "per_item":
            return prod.price <= budget["amount"]
        others = 0
        for other in self.lines:
            if other is line:
                continue
            if other.chosen and other.chosen.price is not None:
                others += other.chosen.price * other.qty
                continue
            prices = [
                item.price
                for item in other.pool.values()
                if item.price is not None and item.stock is not False
            ]
            if prices:
                others += min(prices) * other.qty
        return prod.price * line.qty + others <= budget["amount"]

    def _budget_impossible(self) -> bool:
        budget = self.plan["budget"]
        if not budget or not self._all_paged():
            return False
        if budget["scope"] == "per_item":
            for line in self.lines:
                priced = [prod for prod in line.pool.values() if prod.price is not None and prod.stock is not False]
                if priced and not any(prod.price is not None and prod.price <= budget["amount"] for prod in priced):
                    return True
            return False
        total = 0
        for line in self.lines:
            prices = [
                prod.price
                for prod in line.pool.values()
                if prod.price is not None and prod.stock is not False
            ]
            if not prices:
                return False
            total += min(prices) * line.qty
        return total > budget["amount"]

    def _all_paged(self) -> bool:
        return all(line.paging_done for line in self.lines)

    def _ready_to_buy(self) -> bool:
        if self.buy_tool is None or self.buy_blocked:
            return False
        if self.pending_check or self.cart_dirty:
            return False
        if self.view_tool and self.views_sent < 1 and self.cart_style == "line":
            return False
        if not any(line.held for line in self.lines):
            return False
        if not self._basket_ready():
            return False
        for line in self.lines:
            if line.chosen and not line.held:
                return False
        if self._budget_impossible():
            return False
        if self.finish_tool and self.buy_tool is self.finish_tool and self._needs_finish_enum():
            if self._finish_value("buy") is None:
                return False
        return True

    def _distinct_phrasings(self) -> set[str]:
        return {phrase for line in self.lines for phrase in line.phrasing_tried if phrase}

    def _untried_phrasing(self, line: Line) -> str | None:
        for query in line.queries:
            if query and query not in line.phrasing_tried and not (self._is_wider(line, query) and line.pool):
                return query
        broader = _broader_phrase(line.base_query or line.label)
        if broader and broader not in line.phrasing_tried and broader not in line.queries:
            if not (self._is_wider(line, broader) and line.pool):
                return broader
        return None

    def _shown_listing(self, line: Line) -> bool:
        """A listing that shows every stated requirement and is not contradicted."""

        return any(
            self._plausible(prod, line) and self._qualifies(prod, line) and requirement_status(prod, line) == "yes"
            for prod in line.pool.values()
        )

    def _confirmed(self, line: Line) -> bool:
        return any(self._plausible(prod, line) and self._qualifies(prod, line) for prod in line.pool.values())

    def _paged_enough(self, line: Line) -> bool:
        """With a plain-refusal request, keep paging a few more pages until some listing shows every stated trait."""

        if not self._confirmed(line):
            return False
        if not self.strict or line.pages_fetched >= 4 or not self._claims(line):
            return True
        for item in line.pool.values():
            if item.stock is False or item.id in line.blocked or not self._qualifies(item, line):
                continue
            if all(state == "yes" or self._text_shows(item, line, claim) for claim, state in self._claim_states(item, line)):
                return True
        return False

    def _search_settled(self, line: Line) -> bool:
        if self._time_low() or self.endgame:
            return True
        if not self._confirmed(line) and self._untried_phrasing(line):
            return False
        if self._wants_cheap() and self._untried_phrasing(line):
            return False
        if self._confirmed(line):
            if line.hard_musts and self._untried_phrasing(line) and not self._shown_listing(line):
                return False
            if (
                self._wants_cheap()
                and line.paging != "none"
                and line.pages_fetched < 2
                and (line.cursor or line.paging == "page")
            ):
                return False
            return True
        return not bool(self._untried_phrasing(line))

    def _may_decline(self) -> bool:
        """A miss is real only after the shorter wordings of the same product have been tried."""

        if not self.search_tools or not self.lines:
            return True
        if self._time_low():
            # Late, a stop is only right when no acceptable listing was seen for some wish.
            return not self._acceptable_seen()
        for line in self.lines:
            if self._confirmed(line):
                continue
            if not self._search_settled(line):
                return False
        return True

    def _acceptable_seen(self) -> bool:
        """Every wish has a stocked, affordable, uncontradicted listing among all pages read."""

        if not self.lines or self._budget_impossible():
            return False
        for line in self.lines:
            if line.chosen is not None and line.chosen.id not in line.blocked and self._can_take(line.chosen, line):
                continue
            if self._choose(line) is None:
                return False
        return True

    def _pending_search(self) -> dict[str, Any] | None:
        if self.max_steps - self.step <= 2 or self._time_low():
            return None
        for line in self.lines:
            if self._search_settled(line):
                continue
            if line.open_at < len(line.opens):
                continue
            if not line.paging_done:
                continue
            if not self._advance_phrasing(line):
                continue
            intent = self._search_intent(line)
            if intent is not None:
                return intent
        return None

    def _ready_to_decline(self) -> bool:
        if self.decline_blocked or self.refuse_tool is None:
            return False
        if not self._may_decline():
            return False
        if not self._all_paged() and not self.endgame:
            return False
        if self._basket_ready() and any(line.held for line in self.lines) and not self._budget_impossible():
            return False
        if self._budget_impossible():
            return True
        if not self.lines:
            return True
        # Any wish still missing a verified listing declines the whole request.
        if any(self._choose(line) is None for line in self.lines):
            return True
        return False

    def _decline_intent(self) -> dict[str, Any] | None:
        if self.refuse_tool is None or self.refuse_tool.name in self.terminal_tried:
            return None
        note = self._sentence("stop")
        mode = None
        if self.refuse_tool is self.finish_tool:
            mode = self._finish_value("stop")
            if mode is None and self._needs_finish_enum():
                return None
        return {"op": "decline", "tool": self.refuse_tool.name, "text": note, "note": note, "mode": mode}

    def _send(self, intent: dict[str, Any], force: bool = False) -> bool:
        tool = self.by_name.get(intent.get("tool"))
        if tool is None or self.finished:
            return False
        if intent.get("op") == "buy" and not self._cart_has_items():
            return False
        if intent.get("op") == "add" and not self._guard_add(intent):
            intent["guarded"] = True
            return False
        if self.step >= self.max_steps and not (force and self.step == self.max_steps):
            return False
        if self.step > self.max_steps:
            return False
        if not force and time.monotonic() >= self.hard_stop:
            self.endgame = True
            return False
        if (
            not force
            and time.monotonic() >= self.order_by
            and intent.get("op") not in ("buy", "decline", "add", "view")
        ):
            self.endgame = True
            return False
        if intent.get("op") in ("buy", "decline") and tally_read(tool):
            self.roles[tool.name] = "zero"
            seal_roles(self.tools, self.roles)
            self._bind_pointers()
            return False
        if force:
            model_args, proposed = {}, None
        else:
            model_args, proposed = {}, None
            if not self._plan_covers(tool, intent):
                model_args, proposed = self._fill(tool, intent)
        resolved = outbound_call(proposed, model_args, self.tools, self.seen, intent)
        if resolved is None and not force and intent.get("op") != "add":
            repaired = self._repair(tool, model_args, intent)
            resolved = outbound_call(intent.get("tool") if isinstance(intent.get("tool"), str) else None, repaired, self.tools, self.seen, intent)
        if resolved is None and intent.get("op") == "add":
            # The model named no listing. The plan already holds the listings and the schema shape.
            own = structural_args(tool, intent, self.seen)
            if own and mentions_id(own, self.seen):
                resolved = outbound_call(tool.name, own, self.tools, self.seen, intent)
        if resolved is None:
            return False
        sent_name, args = resolved
        if intent.get("op") == "add" and self._listed_unbuyable(args):
            return False
        sent = self.by_name.get(sent_name)
        if sent is None or sent.name not in self.by_name:
            return False
        tool = sent
        limit = 2
        if not force and not self.guard.allow(tool.name, args, limit):
            return False
        self.step += 1
        result = CLIENTS["light"].post(
            "/environment/call",
            json_data={
                **self.binding,
                "step": self.step,
                "action": {"name": tool.name, "args": args},
            },
        )
        if not isinstance(result, dict):
            result = {"observation": {"error": "transport"}, "finished": False}
        obs = result.get("observation")
        self.finished = bool(result.get("finished"))
        self.guard.observe(tool.name, args, obs)
        self._adopt_search(intent, tool, args)
        self.dialogue.append(
            {
                "role": "assistant",
                "content": str(intent.get("op") or ""),
                "tool_call": {
                    "id": str(self.step),
                    "type": "function",
                    "function": {"name": tool.name, "arguments": json.dumps(args)},
                },
                "environment_result": result,
            }
        )
        self._after(intent, tool, args, obs, self.finished)
        return True

    def _adopt_search(self, intent: dict[str, Any], tool: Tool, args: dict[str, Any]) -> None:
        """Keep the sent wording only when it still names the same product."""

        if intent.get("op") != "search":
            return
        line = intent.get("line")
        if not isinstance(line, Line):
            return
        phrase = search_layout(tool)[0]
        if phrase is None:
            return
        sent = args.get(phrase.name)
        if not isinstance(sent, str):
            return
        sent = " ".join(sent.split())
        if len(sent) < 2:
            return
        owner = None
        for existing in self.lines:
            if phrase_anchored(sent, existing.base_query or existing.label, existing.synonym or "", existing.category):
                owner = existing
                break
        if owner is None:
            return
        intent["line"] = owner
        owner.query = sent
        if sent not in owner.queries:
            owner.queries.append(sent)

    def _plan_covers(self, tool: Tool, intent: dict[str, Any]) -> bool:
        """True when the plan alone already yields a valid call, so no model fill is needed."""

        if self._capped():
            self._enter_cap()
            return True
        if intent.get("op") not in _DETERMINISTIC_OPS:
            return False
        own = structural_args(tool, intent, self.seen)
        if intent.get("op") == "add":
            return bool(own) and mentions_id(own, self.seen) and prepare_call(tool, own, intent, self.seen) is not None
        if not own and tool.params and any(param.required for param in tool.params.values()):
            return False
        return prepare_call(tool, own, intent, self.seen) is not None

    def _fill(self, tool: Tool, intent: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
        payload = {
            "task": "fill",
            "tool": tool.name,
            "schema": tool.schema,
            "intent": {
                "op": intent.get("op"),
                "text": intent.get("text"),
                "cursor": intent.get("cursor"),
                "page": intent.get("page"),
                "mode": _jsonable(intent.get("mode")),
                "verb": _jsonable(intent.get("verb")),
                "ids": intent.get("ids") or [],
                "lines": intent.get("lines") or [],
                "note": intent.get("note"),
            },
        }
        data = self._complete(
            "fill",
            [
                {"role": "system", "content": _GUIDE_FILL},
                {"role": "user", "content": json.dumps(payload)},
            ],
            [tool],
            tool.name,
        )
        if not data:
            return {}, None
        message = message_of(data)
        name, args = tool_call_of(message)
        proposed = name if isinstance(name, str) else None
        if args:
            return args, proposed
        parsed = parse_json_blob(message.get("content") or "")
        if isinstance(parsed, dict) and parsed.get("task") is None:
            return parsed, proposed
        return {}, proposed

    def _repair(self, tool: Tool, model_args: dict[str, Any], intent: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "task": "repair",
            "tool": tool.name,
            "schema": tool.schema,
            "arguments": model_args,
            "problems": schema_problems(tool, model_args if isinstance(model_args, dict) else {}),
            "intent": {
                "op": intent.get("op"),
                "text": intent.get("text"),
                "ids": intent.get("ids") or [],
                "lines": intent.get("lines") or [],
                "mode": _jsonable(intent.get("mode")),
                "verb": _jsonable(intent.get("verb")),
            },
        }
        data = self._complete(
            "repair",
            [
                {"role": "system", "content": _GUIDE_REPAIR},
                {"role": "user", "content": json.dumps(payload)},
            ],
            [tool],
            tool.name,
        )
        if not data:
            return {}
        message = message_of(data)
        name, args = tool_call_of(message)
        if name == tool.name and args:
            return args
        parsed = parse_json_blob(message.get("content") or "")
        return parsed if isinstance(parsed, dict) else {}

    def _after(self, intent: dict[str, Any], tool: Tool, args: dict[str, Any], obs: Any, finished: bool) -> None:
        op = intent.get("op")
        line: Line | None = intent.get("line") if isinstance(intent.get("line"), Line) else None
        role = self.roles.get(tool.name)
        if op == "probe" or role == "zero":
            if not finished and self._absorb_close_note(obs):
                return
            if not finished and empty_cart_note(obs):
                self.empty_close.add(tool.name)
                return
            if tally_read(tool):
                return
            kind = classify_zero_observation(obs, finished)
            if kind in ("buy", "refuse", "finish") and not tool.params and self.finish_tool is not None:
                kind = "zero"
            self.roles[tool.name] = kind
            self._bind_pointers()
            if kind == "cart_view":
                self._note_view(obs)
            elif kind == "budget":
                self._note_budget(obs)
            else:
                self._ingest(obs, kind, line)
            return
        if op == "search" and line is not None:
            if intent.get("kind") == "group":
                for row in shallow_rows(obs):
                    prod = self._merge_row(row, "search")
                    if prod is not None:
                        line.pool[prod.id] = prod
                        self._remember_group(line, prod)
                return
            if intent.get("chain"):
                self._note_chain(line, obs)
                return
            line.pages_fetched += 1
            self._note_search(line, obs)
            return
        if op == "open" and line is not None:
            line.open_at += 1
            self._note_open(line, obs)
            return
        if op == "compare" and line is not None:
            if line.compares:
                line.compares.pop(0)
            self._ingest(obs, "compare", line)
            return
        if op == "ask" and line is not None:
            line.asked = True
            self.asks_sent += 1
            self._note_reply(line, obs)
            line.decide = None
            line.decide_done = False
            line.decide_fallback = False
            line.chosen = None
            self._ensure_decided(line)
            return
        if op == "add":
            self.basket_sent = self.cart_style == "basket"
            self.cart_dirty = True
            if line is not None and line.chosen is not None:
                before = self.cart.get(line.chosen.id, 0)
                self.pending_check = (line, intent.get("verb"), line.chosen.id, before, "add")
            self._ingest(obs, "cart", line)
            if problem_text(obs):
                if line is not None:
                    line.verbs_tried.add(intent.get("verb"))
                self.pending_check = None
            else:
                self.added_once = True
                self.empty_close.clear()
                if line is not None and line.swap_phase == "add":
                    # The removed line was already confirmed. Trust this ack so a
                    # later contents read is not a third identical call.
                    line.swap_phase = "done"
                    line.held = True
                    self.pending_check = None
                    self.cart_dirty = False
            return
        if op == "remove":
            self.cart_dirty = True
            if line is not None and line.chosen is not None:
                before = self.cart.get(line.chosen.id, 0)
                self.pending_check = (line, intent.get("verb"), line.chosen.id, before, "remove")
            if problem_text(obs) and line is not None:
                line.swap_phase = "done"
                line.swap_to = None
                self.pending_check = None
                return
            if line is not None and self.view_tool is None and line.swap_phase == "remove":
                line.chosen = line.swap_to
                line.held = False
                line.swap_phase = "add" if line.chosen is not None else "done"
                self.pending_check = None
                self.cart_dirty = False
            return
        if op == "budget" or role == "budget":
            self._note_budget(obs)
            return
        if op == "view" or role == "cart_view":
            self.views_sent += 1
            self._note_view(obs)
            return
        if op == "buy":
            if finished:
                self.terminal_sent = True
                self.repair_cart = False
                return
            if empty_cart_note(obs):
                self.cart.clear()
                for held_line in self.lines:
                    held_line.held = False
                self.buy_failures += 1
                self.guard.last = None
                if self.buy_tool is not None:
                    self.terminal_tried.discard(self.buy_tool.name)
                if self.buy_failures >= 2:
                    self.buy_blocked = True
                return
            if self._absorb_close_note(obs):
                self.guard.last = None
                return
            if problem_text(obs) or (isinstance(obs, dict) and obs.get("ok") is False):
                self.buy_failures += 1
                self.guard.last = None
                self.cart_dirty = True
                for held_line in self.lines:
                    if held_line.chosen and self.cart.get(held_line.chosen.id, 0) < held_line.qty:
                        held_line.held = False
                if self.buy_failures >= 3:
                    self.buy_blocked = True
                return
            kind = _plain_read(obs)
            if not tool.params and kind in ("budget", "cart_view"):
                self.terminal_tried.add(tool.name)
                self.roles[tool.name] = kind
                self._bind_pointers()
                assign_closing(self.tools, self.roles)
                self._bind_pointers()
            return
        if op == "decline":
            if finished:
                self.terminal_sent = True
                return
            if problem_text(obs):
                self.decline_blocked = True

    def _page_related(self, line: Line, found: list[Product]) -> bool:
        need = {word for word in content_words(line.base_query or line.query) if len(word) >= 3}
        if not need:
            return True
        for prod in found:
            if need & prod.tokens:
                return True
        return False

    def _hint_query(self, line: Line) -> str:
        """The shopper's own words about the item, ahead of the product name."""

        noun = self._core_word(line)
        spoken = [split_constraint(must)[1] or must for must in line.musts] + self._live_hints(line)
        vocab = self._field_vocab(line)
        for phrase in spoken:
            words = [w for w in content_words(phrase) if w != noun and w not in _PROCESS_WORDS]
            if vocab:
                words = [w for w in words if same_word(w, vocab) or re.search(r"\d", w) or condition_bucket(w)]
            words = words[:3]
            if words and noun:
                query = " ".join(words + [noun])
                if query not in line.phrasing_tried:
                    return query
        base = (line.base_query or line.label or "").strip()
        if noun and base and len(base.split()) <= 4:
            for phrase in spoken:
                words = [w for w in content_words(phrase) if w != noun and w not in _PROCESS_WORDS and w not in _GENERIC_KEY]
                if vocab:
                    words = [w for w in words if same_word(w, vocab) or re.search(r"\d", w) or condition_bucket(w)]
                for word in words[:2]:
                    query = f"{base} {word}"
                    if query not in line.phrasing_tried and word not in tokens(base):
                        return query
        return ""

    def _hint_gap(self, line: Line) -> bool:
        """True while no listing shows what the shopper asked for and a wording using it is untried."""

        query = self._hint_query(line)
        if not query or not line.pool or line.hint_tries >= 3:
            return False
        return not any(
            prod.stock is not False
            and requirement_status(prod, line) == "yes"
            and self._unmet(prod, line) == 0
            and self._plausible(prod, line)
            and self._named_in_fields(prod, line)
            for prod in line.pool.values()
        )

    def _named_in_fields(self, prod: Product, line: Line) -> bool:
        """The listing's own short fields carry the product word of this line."""

        noun = self._core_word(line)
        if not noun or not prod.shorts:
            return True
        return same_word(noun, tokens(" ".join(str(v) for v in prod.shorts.values())))

    def _advance_phrasing(self, line: Line) -> bool:
        current = line.query
        nxt = None
        if self._hint_gap(line):
            nxt = self._hint_query(line) or None
            line.hint_tries += 1
        if nxt is None:
            attrs = list(self.attributes)
            for must in list(line.hard_musts or line.musts) + list(line.hints):
                if must and must not in attrs:
                    attrs.append(must)
            nxt = follow_up_query(
                line.base_query or line.label,
                list(line.phrasing_tried),
                attrs[:4],
                line.synonym,
                line.category,
            )
        if not nxt:
            broader = _broader_phrase(line.base_query or line.label)
            if broader and broader not in line.phrasing_tried and broader != current:
                nxt = broader
        if not nxt or nxt == current or nxt in line.phrasing_tried:
            return False
        if not query_ok(nxt) or not phrase_anchored(nxt, line.base_query or line.label, line.synonym, line.category):
            return False
        if self._is_wider(line, nxt) and (line.pool or line.seen_any):
            return False
        if nxt not in line.queries:
            line.queries.append(nxt)
        self._adopt_phrasing(line, nxt)
        return True

    def _adopt_phrasing(self, line: Line, query: str) -> None:
        if query not in line.queries:
            line.queries.append(query)
        line.query = query
        line.reformulations += 1
        line.mode_index = 0
        line.cursor = None
        line.page = line.page_start
        line.page_ids.clear()
        line.pages_fetched = 0
        line.seen_any = False
        line.weak_pages = 0
        line.paging_done = False
        line.exhausted = False

    def _halt_search(self, line: Line, exhausted: bool = False) -> None:
        if line.rescan:
            line.paging_done = True
            line.rescan = False
            line.rescanned = True
            return
        if self._hint_gap(line) and not self._time_low() and not self.endgame and self._advance_phrasing(line):
            return
        if self._confirmed(line):
            line.paging_done = True
            return
        # This wording is paged out. A second wording waits until detail reads finish.
        line.paging_done = True
        if exhausted or not line.pool:
            line.exhausted = True

    def _note_search(self, line: Line, obs: Any) -> None:
        if line.query and line.query not in line.phrasing_tried:
            line.phrasing_tried.append(line.query)
        if call_rejected(obs):
            tool = self._search_tool(line)
            mode = line.modes[line.mode_index] if line.modes else None
            if mode is not None:
                line.bad_modes.add(mode)
            switch = search_layout(tool)[1] if tool is not None else None
            nxt = self._text_mode(tool, switch, line.bad_modes) if tool is not None else None
            if nxt is not None and nxt not in line.bad_modes:
                line.modes = [nxt]
                line.mode_index = 0
                line.cursor = None
                line.page = line.page_start
                return
            self._halt_search(line, exhausted=not line.pool)
            return
        before = set(line.page_ids)
        rows = shallow_rows(obs)
        found: list[Product] = []
        for row in rows:
            prod = self._merge_row(row, "search")
            if prod is None:
                continue
            line.pool[prod.id] = prod
            line.page_ids.add(prod.id)
            found.append(prod)
            self._remember_group(line, prod)
        fresh = [prod.id for prod in found if prod.id not in before]
        if found:
            line.seen_any = True
            line.tool_hits = True
        for prod in found:
            self._follow(line, prod, 0)
        cursor, present = cursor_value(obs)
        if line.rescan:
            self._advance_rescan(line, found, cursor, present)
            return
        if found and not any(self._plausible(prod, line) for prod in found):
            if (
                not self._page_related(line, found)
                and not self._time_low()
                and not self.endgame
                and self._advance_phrasing(line)
            ):
                return
        if self._paged_enough(line) and (line.pages_fetched >= 2 or line.paging == "none"):
            wider = self._wants_cheap() or self._hint_gap(line)
            if wider and not self._time_low() and not self.endgame and self._advance_phrasing(line):
                return
            self._halt_search(line)
            return
        if not found:
            if line.mode_index + 1 < len(line.modes):
                line.mode_index += 1
                line.cursor = None
                line.page = line.page_start
                return
            if line.tool_index + 1 < len(self.search_tools) and not line.seen_any and not line.tool_hits:
                line.tool_index += 1
                line.tool_hits = False
                line.reformulations = 0
                line.mode_index = 0
                line.query = line.base_query
                line.cursor = None
                self._arm_search(line)
                line.paging_done = False
                line.exhausted = False
                return
            if not self._time_low() and not self.endgame and self._advance_phrasing(line):
                return
            self._halt_search(line, exhausted=not line.seen_any)
            return
        token = cursor.strip() if isinstance(cursor, str) else ""
        token_or_none = token if present else None
        look_further = page_further(line.pages_fetched, token_or_none) or keep_paging(
            self._paged_enough(line), token_or_none
        )
        if line.pages_fetched >= 8:
            self._halt_search(line)
        elif line.paging == "cursor" and look_further:
            if token == line.cursor and not fresh and line.pages_fetched >= 2:
                self._halt_search(line)
            else:
                line.cursor = token
        elif line.paging == "page":
            if not fresh:
                self._halt_search(line)
            elif line.page is not None and (line.pages_fetched < 2 or not self._paged_enough(line)):
                jump = next_offset(obs, line.page, len(rows))
                line.page = jump if jump is not None else line.page + 1
            else:
                self._halt_search(line)
        else:
            self._halt_search(line)
        if self.endgame and self._search_settled(line):
            line.paging_done = True

    def _advance_rescan(self, line: Line, found: list[Product], cursor: Any, present: bool) -> None:
        if not found or line.pages_fetched >= 4:
            line.paging_done = True
            line.rescan = False
            line.rescanned = True
            return
        if line.paging == "cursor":
            token = cursor.strip() if isinstance(cursor, str) else ""
            if present and token and token != line.cursor:
                line.cursor = token
                return
        elif line.paging == "page" and line.page is not None:
            line.page += 1
            return
        line.paging_done = True
        line.rescan = False
        line.rescanned = True

    def _remember_group(self, line: Line, prod: Product) -> None:
        shorts = list(prod.shorts.items())
        title_key = max(shorts, key=lambda item: len(item[1]))[0] if shorts else None
        values = list(prod.nested.values())
        for key, value in shorts:
            if key != title_key:
                values.append(value)
        for value in values:
            if not isinstance(value, str) or _nullish(value) or _ID_EXACT.fullmatch(value):
                continue
            words = value.split()
            if not 1 <= len(words) <= 3 or len(value) > 32:
                continue
            if value not in line.groups and len(line.groups) < 6:
                line.groups.append(value)

    def _note_open(self, line: Line, obs: Any) -> None:
        rows = shallow_rows(obs)
        if not rows and isinstance(obs, dict) and row_id(obs):
            rows = [obs]
        if not rows and isinstance(obs, dict):
            rows = [row for row in (pair_row(value) for value in obs.values()) if row]
        for row in rows:
            prod = self._merge_row(row, "open")
            if prod is None:
                continue
            line.pool.setdefault(prod.id, prod)
            prod.opened = True
            self._apply_copies(line, prod)
            depth = 0
            for copy in line.copies:
                if copy.get("target") == prod.id:
                    depth = int(copy.get("depth") or 0) + 1
            self._follow(line, prod, depth)

    def _pending_copy(self, line: Line) -> str | None:
        for copy in line.copies:
            if copy.get("done"):
                continue
            pid = copy.get("target")
            if not isinstance(pid, str):
                continue
            prod = line.pool.get(pid)
            if prod is None or not prod.opened:
                return pid
        return None

    def _queue_copy(self, line: Line, pid: str, prop: str | None, depth: int, hint: str) -> None:
        if depth >= 2 or not isinstance(pid, str) or not _ID_EXACT.fullmatch(pid):
            return
        self.seen.add(pid)
        if any(copy.get("target") == pid and copy.get("prop") == prop for copy in line.copies):
            return
        line.copies.append({"target": pid, "prop": prop, "depth": depth, "done": False, "hint": hint[:500]})
        queued = {existing for _, existing in line.opens}
        if pid not in queued and self.inspect and len(line.opens) < 8:
            line.opens.append((self.inspect[0].name, pid))
        prod = line.pool.get(pid)
        if prod is not None and prod.opened:
            self._apply_copies(line, prod)

    def _attr(self, prod: Product, prop: str | None) -> str | None:
        if not prop:
            return None
        for source in (prod.nested, prod.shorts):
            if prop in source and source[prop].strip():
                return source[prop].strip()
            for key, value in source.items():
                if key.lower() == prop.lower() and value.strip():
                    return value.strip()
        return None

    def _mentioned_attr(self, hint: str, prod: Product) -> tuple[str, str] | None:
        blob = tokens(hint)
        for source in (prod.nested, prod.shorts):
            for key, value in source.items():
                key_tokens = tokens(key)
                if key_tokens and key_tokens <= blob and value.strip():
                    return key, value.strip()
        return None

    def _require(self, line: Line, value: str, prop: str | None) -> None:
        text = " ".join(value.split())
        if not text or _ID_EXACT.fullmatch(text) or len(text) > 60:
            return
        if text not in line.prefs and text not in line.musts:
            line.prefs.append(text)
        if prop:
            line.settled.add(prop)

    def _apply_copies(self, line: Line, prod: Product) -> None:
        for copy in line.copies:
            if copy.get("done") or copy.get("target") != prod.id:
                continue
            prop = copy.get("prop") if isinstance(copy.get("prop"), str) else None
            value = self._attr(prod, prop)
            if value is None:
                mentioned = self._mentioned_attr(str(copy.get("hint") or ""), prod)
                if mentioned:
                    prop, value = mentioned
            if value:
                self._require(line, value, prop)
            copy["done"] = True

    def _follow(self, line: Line, prod: Product, depth: int) -> None:
        if depth >= 2 or prod.judged:
            return
        blobs = [text for text in prod.texts if len(text) >= 40]
        if not blobs and not any(_ID_FIND.search(text) for text in prod.texts):
            return
        prod.judged = True
        judged: dict[str, Any] = {}
        if self._hard_veto(prod, line):
            return
        if blobs and self.budget.allow("judge") and prod.id not in self.judged:
            judged = self._judge({"kind": "note", "text": blobs[0][:1200], "id": prod.id})
            self.judged.add(prod.id)
        if not isinstance(judged, dict):
            judged = {}
        prop = judged.get("property") if isinstance(judged.get("property"), str) else None
        ids: list[str] = []
        follow = judged.get("follow_id")
        if isinstance(follow, str) and _ID_EXACT.fullmatch(follow):
            ids.append(follow)
        for blob in (blobs or prod.texts)[:2]:
            ids.extend(_ID_FIND.findall(blob))
        hint = blobs[0] if blobs else (prod.texts[0] if prod.texts else "")
        for pid in ids:
            if pid == prod.id:
                continue
            self._queue_copy(line, pid, prop, depth, hint)
        constraints = judged.get("constraints")
        if isinstance(constraints, list):
            for item in constraints:
                if isinstance(item, str) and item.strip():
                    self._require(line, item.strip(), None)

    def _seed_refs(self) -> None:
        judged: dict[str, Any] = {}
        # Prefer saving the cheap-lane budget for later fills; chains still enqueue below.
        if not isinstance(judged, dict):
            judged = {}
        for index, line in enumerate(self.lines):
            follow = judged.get("follow_id")
            prop = judged.get("property") if isinstance(judged.get("property"), str) else None
            if isinstance(follow, str):
                self._queue_copy(line, follow, prop, 0, self.query)
            for chain in self.plan.get("chains") or []:
                if not isinstance(chain, dict):
                    continue
                slot = chain.get("line", 0)
                if isinstance(slot, int) and slot != index:
                    continue
                text = chain.get("text") if isinstance(chain.get("text"), str) else ""
                named = chain.get("property") if isinstance(chain.get("property"), str) else None
                ids = _ID_FIND.findall(text)
                if ids:
                    for pid in ids:
                        self._queue_copy(line, pid, named, 0, text)
                elif named and text.strip():
                    line.chain_done = True

    def _relax_asked(self, line: Line) -> None:
        drop = {opt for opt in line.option_values if opt not in line.hard_musts}
        if drop:
            line.musts = [must for must in line.musts if must not in drop]
            line.prefs = [pref for pref in line.prefs if pref not in drop]
        line.settled.update(line.last_keys)
        best = self._best_verified(line, require_all_shown=False) or self._best_soft(line)
        if best is not None:
            line.decide = self._buy_from_prod(line, best, "no preference")
            line.decide_done = True
            line.decide_fallback = False
            self.decide_ok.add(best.id)
            line.chosen = best
        else:
            line.chosen = None

    def _note_reply(self, line: Line, obs: Any) -> None:
        # GRAFT:SHOPPER_PROBE — hear path for planned interview turns.
        if self.shopper_probe.pending is not None and self.shopper_probe.absorb(line, obs):
            line.asked = True
            line.chosen = None
            line.decide = None
            line.decide_done = False
            line.decide_fallback = False
            return
        reply = longest_string(obs)
        if reply and reply_relaxes(reply):
            self._relax_asked(line)
            line.asked = True
            return
        picked = [opt for opt in line.option_values if _option_named(opt, reply)]
        if picked:
            for opt in picked:
                if opt not in line.musts:
                    line.musts.append(opt)
                if opt not in line.hard_musts:
                    line.hard_musts.append(opt)
                if opt not in line.told:
                    line.told.append(opt)
                line.need_origin[opt] = "shopper_turn"
            line.chosen = None
            line.asked = True
            return
        judged = self._judge(
            {
                "kind": "reply",
                "text": reply[:800],
                "choices": [
                    {"id": prod.id, "attrs": dict(list(prod.nested.items())[:8] or list(prod.shorts.items())[:8])}
                    for prod in list(line.pool.values())[:6]
                ],
            }
        ) if reply else {}
        if not isinstance(judged, dict):
            judged = {}
        follow = judged.get("follow_id")
        prop = judged.get("property") if isinstance(judged.get("property"), str) else None
        if isinstance(follow, str):
            self._queue_copy(line, follow, prop, 0, reply)
        refused = bool(judged.get("refused") or judged.get("garbled"))
        if (
            not refused
            and reply
            and not judged.get("dont_care")
            and not judged.get("keep_ids")
            and not follow
            and self._reply_unusable(line, reply)
        ):
            refused = True
        if refused and not line.reasked and self.asks_sent < min(2, int(self.plan.get("message_cap") or 0)):
            line.reasked = True
            line.asked = False
            line.ask_style = "single"
            self.ask_target = min(2, int(self.plan.get("message_cap") or 0), self.ask_target + 1)
            return
        if judged.get("dont_care") or (reply and reply_relaxes(reply) and not judged.get("keep_ids")):
            self._relax_asked(line)
            return
        keep = judged.get("keep_ids")
        if isinstance(keep, list):
            kept = {item for item in keep if isinstance(item, str) and item in line.pool}
            if kept and len(kept) < len(line.pool):
                line.pool = {key: line.pool[key] for key in kept}
                line.chosen = None
                return
        if reply and not fallback_dont_care(reply):
            need = tokens(reply) - _FUNCTION_WORDS
            matched = {key: prod for key, prod in line.pool.items() if need & prod.tokens}
            if matched and len(matched) < len(line.pool):
                line.pool = matched
                line.chosen = None

    def _reply_unusable(self, line: Line, reply: str) -> bool:
        content = tokens(reply) - _FUNCTION_WORDS
        if len(content) < 3 or fallback_dont_care(reply):
            return False
        values: set[str] = set()
        for prod in line.pool.values():
            for source in (prod.nested, prod.shorts,):
                for value in source.values():
                    values |= tokens(value)
        return not bool(content & values)

    def _note_chain(self, line: Line, obs: Any) -> None:
        line.chain_done = True
        for row in shallow_rows(obs):
            prod = self._merge_row(row, "open")
            if prod is None:
                continue
            prod.anchor = True
            prod.from_search = False
            line.pool[prod.id] = prod
            self._queue_copy(line, prod.id, line.ref_prop, 0, line.ref_query or "")
            self._apply_copies(line, prod)
            break

    def _judge(self, payload: dict[str, Any]) -> dict[str, Any]:
        data = self._complete(
            "judge",
            [
                {"role": "system", "content": _GUIDE_JUDGE},
                {"role": "user", "content": json.dumps({"task": "judge", **payload})},
            ],
            None,
            None,
        )
        parsed = parse_json_blob((message_of(data).get("content") if data else "") or "")
        return parsed if isinstance(parsed, dict) else {}

    def _absorb_close_note(self, obs: Any) -> bool:
        """A refused close can name a new cap or say the listed price moved."""

        cap = revealed_cap(obs)
        shifted = price_shifted(obs)
        refused = close_refused(obs)
        moved = revealed_price(obs) if shifted or refused else None
        if cap is None and not shifted and not refused:
            return False
        if cap is not None:
            self.plan["budget"] = {"amount": int(cap), "scope": "total"}
        self.basket_sent = False
        self.added_once = False
        self.buy_blocked = False
        self.buy_failures = 0
        self.pending_check = None
        self.cart_dirty = False
        if not self._time_low():
            self.endgame = False
        self.repair_tries = getattr(self, "repair_tries", 0) + 1
        self.shift_tries = getattr(self, "shift_tries", 0) + (1 if shifted and cap is None else 0)
        if self.repair_tries > 3:
            self.buy_blocked = True
            return False
        self.repair_cart = True
        priced = False
        for line in self.lines:
            if (
                moved is not None
                and shifted
                and not priced
                and line.chosen is not None
                and (line.held or self.cart.get(line.chosen.id, 0) > 0)
            ):
                line.chosen.price = int(moved)
                line.chosen.numbers["price"] = float(moved)
                priced = True
            old = line.chosen
            over = old is not None and not self._affordable(old, line)
            if over and old is not None:
                line.blocked.add(old.id)
                alt = self._choose(line)
                if line.held or self.cart.get(old.id, 0) > 0:
                    line.swap_to = alt
                    line.swap_phase = "remove"
                    line.held = True
                    line.chosen = old
                else:
                    line.chosen = alt
                    line.held = False
                continue
            if shifted and old is not None and moved is None:
                self.recover_ids.add(old.id)
                if self.inspect:
                    old.price = None
                    line.opens = [(self.inspect[0].name, old.id)]
                    line.open_at = 0
                    line.opens_ready = True
                line.held = True
                continue
            if old is not None and old.stock is not False and self._affordable(old, line):
                self.recover_ids.add(old.id)
                line.held = True
                continue
            line.held = False
            if line.chosen is None:
                line.chosen = self._choose(line)
        if self.buy_tool is not None:
            self.terminal_tried.discard(self.buy_tool.name)
        if self.finish_tool is not None:
            self.terminal_tried.discard(self.finish_tool.name)
        self.guard.last = None
        return True

    def _note_budget(self, obs: Any) -> None:
        if self.plan["budget"] is not None or not isinstance(obs, dict):
            return
        numbers = [
            int(value)
            for value in obs.values()
            if isinstance(value, int) and not isinstance(value, bool) and value >= 50
        ]
        if len(numbers) == 1:
            self.plan["budget"] = {"amount": numbers[0], "scope": "total"}

    def _note_view(self, obs: Any) -> None:
        self._ingest(obs, "cart_view", None)
        expected = {line.chosen.id: line.qty for line in self.lines if line.chosen}
        found = cart_quantities(obs, expected)
        has_list = isinstance(obs, dict) and any(isinstance(value, list) for value in obs.values())
        if found or has_list:
            self.cart = found
        self.cart_dirty = False
        if self.pending_check:
            line, verb, pid, before, *rest = self.pending_check
            kind = rest[0] if rest else "add"
            self.pending_check = None
            after = self.cart.get(pid, 0)
            if kind == "remove":
                if after < before:
                    if line.swap_to is not None:
                        line.chosen = line.swap_to
                    line.held = False
                    line.swap_phase = "add"
                else:
                    line.swap_phase = "done"
                    line.swap_to = None
            elif after > before:
                line.held = after >= line.qty
                if line.held:
                    line.verbs_tried.difference_update({verb})
            else:
                line.verbs_tried.add(verb)
                line.held = False
        for line in self.lines:
            if line.chosen and self.cart.get(line.chosen.id, 0) >= line.qty:
                line.held = True

    def _ingest(self, obs: Any, source: str, line: Line | None) -> None:
        for row in shallow_rows(obs):
            prod = self._merge_row(row, source)
            if prod is not None and line is not None:
                line.pool.setdefault(prod.id, prod)

    def _merge_row(self, row: dict[str, Any], source: str) -> Product | None:
        pid = row_id(row)
        if not pid:
            return None
        self.seen.add(pid)
        prod = Product(pid)
        # Identity is the id; keep one record on the line pool via setdefault after copy-merge.
        existing = None
        for line in self.lines:
            if pid in line.pool:
                existing = line.pool[pid]
                break
        if existing is None:
            existing = prod
        if source == "search":
            existing.from_search = True
            existing.anchor = False
        elif not existing.from_search:
            existing.anchor = True
        ints = top_ints(row)
        numbered = [(key, float(value)) for key, value in ints]
        for key, value in row.items():
            if isinstance(value, float) and not isinstance(value, bool):
                numbered.append((key, float(value)))
        # A cart row carries a quantity in its integer fields, so it never sets a price.
        if source not in ("cart_view", "cart") and numbered:
            price = row_price(numbered)
            if price is not None:
                existing.price = price
            for key, value in numbered:
                existing.numbers[str(key)] = value
        if record_says_unbuyable(row) or looks_unbuyable(" ".join(str(value) for value in row.values() if isinstance(value, str))):
            existing.stock = False
        elif existing.stock is None:
            existing.stock = True
        if row_has_flag(row):
            existing.has_flag = True
        key = row_title_key(row)
        if key:
            existing.title_key = key
        for key, value in row.items():
            if value is None or (isinstance(value, str) and _nullish(value)):
                existing.nulls.add(str(key))
            if isinstance(value, str) and not _ID_EXACT.fullmatch(value):
                existing.texts.append(value)
                existing.tokens |= tokens(value)
                key_low = str(key).lower()
                if re.search(r"aisle|categor|department|shelf|dept|group", key_low):
                    if not existing.aisle or len(value) > len(existing.aisle):
                        existing.aisle = value.strip()[:80]
                elif re.search(r"head|title|name|line|label", key_low):
                    if len(value) <= 200 and len(value) > len(existing.name or ""):
                        existing.name = value.strip()[:200]
                if len(value) <= 80:
                    existing.shorts.setdefault(str(key), value)
            elif isinstance(value, dict):
                for inner_key, inner in value.items():
                    if isinstance(inner, str) and not _ID_EXACT.fullmatch(inner):
                        existing.nested.setdefault(str(inner_key), inner)
                        existing.texts.append(inner)
                        existing.tokens |= tokens(inner)
                        inner_low = str(inner_key).lower()
                        if re.search(r"aisle|categor|department|shelf|dept|group", inner_low):
                            if not existing.aisle or len(inner) > len(existing.aisle):
                                existing.aisle = inner.strip()[:80]
                        elif re.search(r"head|title|name|line|label", inner_low):
                            if len(inner) <= 200 and len(inner) > len(existing.name or ""):
                                existing.name = inner.strip()[:200]
                    elif isinstance(inner, (int, float)) and not isinstance(inner, bool):
                        existing.numbers[str(inner_key)] = float(inner)
                        if existing.price is None and tokens(str(inner_key)) & _PRICE_WORDS:
                            existing.price = float(inner)
        if not existing.name:
            existing.name = product_name(existing)
        if not existing.aisle:
            existing.aisle = product_aisle(existing)
        self._twin_sweep(existing)
        return existing

    def _twin_sweep(self, prod: Product) -> None:
        """A listing with no availability field of its own shares the verdict of a sold-out twin of the same title."""

        key = prod.title_key
        if not key:
            return
        bucket = self.title_index.setdefault(key, [])
        if all(item.id != prod.id for item in bucket):
            bucket.append(prod)
        if prod.stock is False and prod.has_flag:
            self.sold_titles.add(key)
        if key in self.sold_titles:
            for item in bucket:
                if not item.has_flag and item.stock is not False:
                    item.stock = False

    def _guard_add(self, intent: dict[str, Any]) -> bool:
        """Every listing about to enter the cart is judged once more. A failure drops it and picks again."""

        ids = {row.get("id") for row in intent.get("lines") or [] if isinstance(row, dict)}
        clean = True
        for line in self.lines:
            prod = line.chosen
            if prod is None or prod.id not in ids:
                continue
            if self._cleared(prod, line):
                continue
            clean = False
            line.blocked.add(prod.id)
            prod.confirmed = False
            line.chosen = self._choose(line)
        return clean

    def _skip(self, intent: dict[str, Any]) -> None:
        if intent.get("guarded"):
            return
        op = intent.get("op")
        line = intent.get("line") if isinstance(intent.get("line"), Line) else None
        if op == "search" and line is not None:
            text = intent.get("text")
            if isinstance(text, str) and text and text not in line.phrasing_tried:
                line.phrasing_tried.append(text)
            if intent.get("chain"):
                line.chain_done = True
                return
            if line.mode_index + 1 < len(line.modes):
                line.mode_index += 1
            elif line.reformulations + 1 < len(line.queries):
                line.reformulations += 1
                line.query = line.queries[line.reformulations]
                line.mode_index = 0
            elif line.reformulations < len(line.queries) + 1:
                line.reformulations += 1
                short = shorten_query(line.base_query, line.reformulations)
                if phrase_ok(short) and short != line.query:
                    line.query = short
                    line.mode_index = 0
                else:
                    line.paging_done = True
                    if not line.pool:
                        line.exhausted = True
            else:
                line.paging_done = True
                if not line.pool:
                    line.exhausted = True
        elif op == "open" and line is not None:
            line.open_at += 1
        elif op == "compare" and line is not None and line.compares:
            line.compares.pop(0)
        elif op == "ask" and line is not None:
            line.asked = True
        elif op == "add" and line is not None:
            line.verbs_tried.add(intent.get("verb"))
            if self._next_verb(line) is None:
                line.add_blocked = True
        elif op == "view":
            self.views_sent += 2
            self.cart_dirty = False
            self.pending_check = None
        elif op == "buy":
            self.buy_blocked = True
        elif op == "remove" and line is not None:
            line.swap_phase = "done"
            line.swap_to = None
        elif op == "decline":
            self.decline_blocked = True
        elif op == "probe":
            tool = self.by_name.get(intent.get("tool"))
            if tool is not None and self.roles.get(tool.name) == "zero":
                self.roles[tool.name] = "unknown"


def cart_quantities(obs: Any, expected: dict[str, int]) -> dict[str, int]:
    found: dict[str, int] = {}
    for row in shallow_rows(obs):
        pid = row_id(row)
        if not pid:
            continue
        ints = [value for _, value in top_ints(row)]
        want = expected.get(pid)
        qty: int | None = None
        if want is not None and want in ints:
            qty = want
        elif len(ints) == 1:
            qty = ints[0]
        elif ints:
            small = [value for value in ints if value <= 20]
            large = [value for value in ints if value > 20]
            if want is not None and want in ints:
                qty = want
            elif small and large:
                qty = small[0]
            else:
                qty = ints[0]
        else:
            qty = 1
        found[pid] = qty
    return found


def _jsonable(value: Any) -> Any:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value) if value is not None else None


def agent_main(problem_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Run one episode and return the dialogue of environment steps."""

    try:
        session = Session(problem_data)
    except Exception:
        return []
    try:
        return session.run()
    except Exception:
        if not session.finished and not session._real_close_sent():
            try:
                session._force_close()
            except Exception:
                pass
        return session.dialogue


__all__ = ["agent_main"]
