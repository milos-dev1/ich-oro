"""Shopping agent: the model fills tool arguments from each live schema, and
deterministic guards validate, repair, and finish the episode.

Roles and result fields are learned from parameter shapes and values. Names
are not a source of meaning.
"""

from __future__ import annotations

import json
import random
import re
import time
from typing import Any

from src.agent.proxy_client import ProxyClient

LIGHT_MODEL = "anthropic/claude-haiku-5.5"
HEAVY_MODEL = "anthropic/claude-sonnet-5.5"
SPARE_MODEL = "openai/gpt-6-luna"

LIGHT_CLIENT = ProxyClient(
    timeout=60, max_retries=1, retry_delay=0.4, rate_limit_retry_delay=0.8
)
HEAVY_CLIENT = ProxyClient(
    timeout=90, max_retries=2, retry_delay=0.4, rate_limit_retry_delay=0.8
)
SPARE_CLIENT = ProxyClient(
    timeout=60, max_retries=1, retry_delay=0.4, rate_limit_retry_delay=0.8
)

assert LIGHT_CLIENT.max_retries >= 1
assert HEAVY_CLIENT.max_retries >= 2
assert SPARE_CLIENT.max_retries >= 1

CLIENTS: dict[str, ProxyClient] = {
    "light": LIGHT_CLIENT,
    "heavy": HEAVY_CLIENT,
    "spare": SPARE_CLIENT,
}
MODELS = {"light": LIGHT_MODEL, "heavy": HEAVY_MODEL, "spare": SPARE_MODEL}

_LANE_ORDER = {
    "extract": ("light", "spare"),
    "brief": ("heavy", "light", "spare"),
    "roles": ("heavy", "light", "spare"),
    "judge": ("heavy", "light", "spare"),
    "switch": ("light", "spare"),
    "fill": ("light", "heavy", "spare"),
    "repair": ("light", "heavy", "spare"),
}
_ROLE_BUDGET = {
    "extract": 2,
    "brief": 2,
    "roles": 2,
    "judge": 24,
    "switch": 4,
    "fill": 48,
    "repair": 12,
}

_ID_EXACT = re.compile(r"p-[0-9a-fA-F]{6,}\Z")
_ID_FIND = re.compile(r"p-[0-9a-fA-F]{6,}")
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

_GUIDE_BRIEF = (
    "Plan one shopping episode. Reply with one JSON object and no other text. "
    "Use keys items, budget, in_stock_only, pick, message_cap, process, chains. "
    "items is a list of objects with label, musts, qty, queries. "
    "budget is null or an object with integer amount and scope total or per_item. "
    "pick is cheapest or any. message_cap is an integer. "
    "Money amounts are integers in the minor unit used by the request. "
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
    "Read the shopper request and reply with one JSON object and no other text. "
    "item is the product only, two to five words. "
    "attributes is a list of short phrases that describe that product. "
    "quantity is an integer. "
    "budget is null or an integer amount in the minor unit used by the request. "
    "Leave instructions, stock rules, and money wording out of item and attributes. "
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
        self.opened = False
        self.from_search = False
        self.anchor = False
        self.judged = False


class Line:
    def __init__(self, label: str, musts: list[str], qty: int, queries: list[str]) -> None:
        self.label = label
        self.musts = list(musts)
        self.qty = qty
        self.queries = list(queries)
        self.base_query = queries[0] if queries else label
        self.query = self.base_query
        self.pool: dict[str, Product] = {}
        self.paging_done = False
        self.exhausted = False
        self.seen_any = False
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
    return err == "invalid_arguments" or (isinstance(err, str) and "invalid" in err.lower())


def problem_text(obs: Any) -> str:
    if not isinstance(obs, dict):
        return ""
    bits = []
    for key in ("error", "issue", "detail"):
        value = obs.get(key)
        if isinstance(value, str) and value.strip():
            bits.append(value.strip())
    return " ".join(bits)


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
        note = intent.get("text") or intent.get("note")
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
        note = intent.get("note") or intent.get("text") or ""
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


def prepare_call(tool: Tool, model_args: Any, intent: dict[str, Any] | None, seen: set[str]) -> dict[str, Any] | None:
    """Merge model arguments with structural repair. Return None when the call would be invalid."""

    incoming = model_args if isinstance(model_args, dict) else {}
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
        # The plan owns identifiers, counts, and the text it already chose.
        # A model value is kept only for keys the plan does not fill.
        if key in tool.params:
            merged[key] = value
    if (intent or {}).get("op") == "search":
        for key in list(merged):
            param = tool.params.get(key)
            if param is not None and param.kind in ("text", "enum") and key not in structural:
                merged.pop(key, None)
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
        if len(low) < 2 or low.isdigit() or low in _NOISE:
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


def _sentence_parts(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"[\n.!?]+", str(text or "")) if part.strip()]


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
    return len(words) == 1 and len(words[0]) >= 4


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


def fallback_extract(query: str) -> dict[str, Any]:
    """Product phrase from an intent sentence, skipping chit-chat and process lines."""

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


def extract_reply_usable(content: str) -> bool:
    text = str(content or "").strip()
    if len(text) <= 12:
        return False
    parsed = parse_json_blob(text)
    if not isinstance(parsed, dict):
        return False
    item = parsed.get("item")
    if not isinstance(item, str):
        return False
    return phrase_ok(short_phrase(item, 5))


def parse_extract(obj: Any, query: str) -> dict[str, Any]:
    base = fallback_extract(query)
    if not isinstance(obj, dict):
        return base
    item = obj.get("item") if isinstance(obj.get("item"), str) else ""
    item = short_phrase(item, 5)
    if not phrase_ok(item):
        item = ""
    raw_attrs = obj.get("attributes") if isinstance(obj.get("attributes"), list) else []
    attrs = []
    for entry in raw_attrs:
        if not isinstance(entry, str):
            continue
        phrase = short_phrase(entry, 2)
        if phrase and phrase not in attrs and phrase_ok(phrase):
            attrs.append(phrase)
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
    if item and base.get("anchored") and base.get("item"):
        if not (set(content_words(item)) & set(content_words(str(base["item"])))):
            item = str(base["item"])
    if not item and not attrs:
        return base
    if not item:
        item = base["item"]
    if not phrase_ok(str(item)):
        return base
    return {
        "item": item,
        "attributes": attrs[:4],
        "quantity": qty,
        "budget": budget,
        "lines": [],
        "anchored": bool(base.get("anchored")),
        "from_model": True,
    }


def build_queries(item: str, attributes: list[str]) -> list[str]:
    """Short queries: the product, then the product plus one attribute."""

    base = [word for word in content_words(item) if word not in _PROCESS_WORDS][:5]
    phrase = _usable_phrase(base)
    if not phrase_ok(phrase):
        return []
    queries = [phrase]
    head = content_words(phrase)[:3]
    for attr in attributes[:2]:
        extra = [word for word in content_words(attr) if word not in _PROCESS_WORDS][:1]
        if not extra:
            continue
        built = _usable_phrase((head + extra)[:5])
        if phrase_ok(built) and built not in queries:
            queries.append(built)
    return queries


def _broader_phrase(text: str) -> str:
    """A shorter wording of the same product, for a second search."""

    parts = [word for word in content_words(text) if word not in _PROCESS_WORDS]
    if len(parts) >= 3:
        short = " ".join(parts[-2:])
        if phrase_ok(short) and short != " ".join(parts):
            return short
    if len(parts) >= 2:
        head = parts[-1]
        joined = " ".join(parts)
        if phrase_ok(head) and head != joined:
            return head
        flipped = " ".join(reversed(parts[:4]))
        if phrase_ok(flipped) and flipped != joined:
            return flipped
    return ""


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
        text = bound_phrase(str(intent.get("text") or ""), phrase)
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
    return args


def default_plan(query: str) -> dict[str, Any]:
    extracted = fallback_extract(query)
    lines = extracted["lines"] or build_queries(extracted["item"], [])
    if not lines and phrase_ok(str(extracted.get("item") or "")):
        lines = [str(extracted["item"])]
    items = []
    for phrase in lines:
        items.append(
            {
                "label": phrase[:60] or "item",
                "musts": [],
                "qty": 1,
                "queries": [phrase],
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


def parse_plan(obj: Any, query: str) -> dict[str, Any]:
    if not isinstance(obj, dict):
        return default_plan(query)
    items = []
    raw_items = obj.get("items")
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
    if budget is None:
        found = find_budget(query)
        if isinstance(found, int):
            budget = {"amount": found, "scope": "total"}
    cap = obj.get("message_cap", 3)
    if isinstance(cap, bool) or not isinstance(cap, (int, float)):
        cap = 3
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
        row[key] = _cell(value)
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
    return found[0], True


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


def clean_note(text: str) -> str:
    scrubbed = _ID_FIND.sub("", text)
    scrubbed = " ".join(scrubbed.split())
    return scrubbed or "The request could not be met with the stock that was checked."


def shorten_query(text: str, level: int) -> str:
    parts = [word for word in content_words(text) if word not in _PROCESS_WORDS]
    if len(parts) <= 2:
        phrase = " ".join(parts)
        return phrase if phrase_ok(phrase) else ""
    if level <= 1:
        return " ".join(parts[: max(2, min(4, len(parts) - 1))])
    return " ".join(parts[:-1])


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
        if self.max_steps < 1:
            self.max_steps = 1
        self.opening = policy.get("opening")
        self.step = 0
        self.finished = bool(policy.get("finished"))
        self.dialogue: list[dict[str, Any]] = []
        self.budget = RoleBudget()
        self.deadline = time.monotonic() + 240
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
        self.decline_blocked = False
        self.basket_sent = False
        self.stalls = 0
        self.added_once = False
        self.extract: dict[str, Any] = fallback_extract(self.query)
        self.attributes: list[str] = []
        self.switch_miss: set[str] = set()
        self.terminal_sent = False
        self.terminal_tried: set[str] = set()
        self._bind_pointers()

    def _bind_pointers(self) -> None:
        seal_roles(self.tools, self.roles)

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
        qualifying = [
            line
            for line in self.lines
            if line.chosen is not None and self._qualifies(line.chosen, line)
        ]
        held = any(line.held for line in self.lines)
        if qualifying and not held and self.cart_tool is not None and self.step < self.max_steps:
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
        if qualifying and held and not self._budget_impossible():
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
        for _ in range(6):
            if self.finished or self.step >= self.max_steps:
                return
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
                self.terminal_tried.add(name)
            if tool is not None and tool.params and self.roles.get(tool.name) in ("buy", "refuse", "finish"):
                self.roles[tool.name] = "unknown"
                self._bind_pointers()
                assign_closing(self.tools, self.roles)
                self._bind_pointers()
            continue

    def _mark_endgame(self) -> None:
        left = self.max_steps - self.step
        # Leave room for a contents check and checkout before the step budget ends.
        if left <= 8 or time.monotonic() > self.deadline - 25:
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
                            line.chosen = self._choose(line)

    def _complete(self, role: str, messages: list[dict[str, Any]], tools: list[Tool] | None, force: str | None) -> Any:
        if not self.budget.allow(role) or time.monotonic() > self.deadline:
            return None
        lanes = _LANE_ORDER.get(role, ("light", "spare"))
        for lane in lanes:
            client = CLIENTS[lane]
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
            data = client.post("/inference/chat/completions", json_data=body)
            self.budget.hit(role)
            if data:
                return data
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
        payload = {"task": "extract", "request": self.query}
        messages = [
            {"role": "system", "content": _GUIDE_EXTRACT},
            {"role": "user", "content": json.dumps(payload)},
        ]
        parsed = None
        attempts = 0
        for lane in ("light", "spare"):
            if attempts >= 2 or not self.budget.allow("extract") or time.monotonic() > self.deadline:
                break
            data = CLIENTS[lane].post(
                "/inference/chat/completions",
                json_data={"model": MODELS[lane], "messages": messages, "temperature": 0},
            )
            self.budget.hit("extract")
            attempts += 1
            content = (message_of(data).get("content") if data else "") or ""
            if not extract_reply_usable(content):
                continue
            parsed = parse_json_blob(content)
            break
        self.extract = parse_extract(parsed, self.query) if parsed is not None else fallback_extract(self.query)

    def _apply_extract(self) -> None:
        extracted = self.extract or fallback_extract(self.query)
        self.attributes = list(extracted.get("attributes") or [])
        queries = build_queries(extracted.get("item") or "", self.attributes)
        items = self.plan.get("items") or []
        if len(items) == 1 and queries:
            items[0]["queries"] = queries
            items[0]["label"] = (extracted.get("item") or queries[0])[:60]
            if extracted.get("from_model") and extracted.get("quantity"):
                items[0]["qty"] = max(1, min(10, int(extracted["quantity"])))
        elif items:
            for row in items:
                cleaned = [short_phrase(q, 5) for q in row.get("queries") or []]
                cleaned = [q for q in cleaned if q]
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
                {"role": "user", "content": json.dumps(payload)},
            ],
            None,
            None,
        )
        parsed = parse_json_blob((message_of(data).get("content") if data else "") or "")
        self.plan = parse_plan(parsed, self.query)

    def _build_lines(self) -> None:
        self.lines = []
        for item in self.plan["items"]:
            line = Line(item["label"], item["musts"], item["qty"], item["queries"])
            self._arm_search(line)
            self._ensure_second_phrasing(line)
            self.lines.append(line)
        self._cap_quantities()
        cap = self.plan["message_cap"]
        if self.ask_tool and cap > 0 and self.lines:
            self.ask_target = min(cap, 3, max(1, len(self.lines)))
        else:
            self.ask_target = 0
        for step in self.plan["process"]:
            if not isinstance(step, dict) or not step.get("needs_message"):
                continue
            text = step.get("text") if isinstance(step.get("text"), str) else step.get("step")
            if isinstance(text, str) and text.strip() and self.lines and phrase_ok(short_phrase(text, 5)):
                phrase = short_phrase(text, 5)
                if phrase not in self.lines[0].queries:
                    self.lines[0].queries.append(phrase)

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

    def _ensure_second_phrasing(self, line: Line) -> None:
        broader = _broader_phrase(line.base_query or line.label)
        if not broader or broader in line.queries:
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
            if line.open_at < len(line.opens) and not self.endgame:
                tool_name, pid = line.opens[line.open_at]
                return {"op": "open", "tool": tool_name, "ids": [pid], "line": line}
            if line.compares and not self.endgame:
                ids = line.compares[0]
                return {"op": "compare", "tool": self.compare_tool.name, "ids": ids, "line": line}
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
            if line.chosen is None and line.paging_done and line.open_at >= len(line.opens):
                if not self._pending_copy(line):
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
                    return {
                        "op": "add",
                        "tool": self.cart_tool.name,
                        "lines": [{"id": line.chosen.id, "qty": line.qty}],
                        "verb": verb,
                        "line": line,
                    }
        if self.cart_style == "basket" and self.cart_tool and not self.basket_sent:
            ready = [line for line in self.lines if line.chosen]
            if ready and all(line.paging_done or line.chosen for line in self.lines):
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
            mode = self._finish_value("buy") if self.finish_tool and self.buy_tool is self.finish_tool else None
            if self.finish_tool and self.buy_tool is self.finish_tool and mode is None and self._needs_finish_enum():
                return None
            note = self._sentence("buy")
            return {"op": "buy", "tool": self.buy_tool.name, "mode": mode, "note": note, "text": note}
        if self._ready_to_decline():
            return self._decline_intent()
        if self.endgame:
            for line in self.lines:
                if line.pool and line.chosen is None:
                    line.chosen = self._choose(line)
            if any(line.held for line in self.lines) and self.buy_tool and not self.buy_blocked:
                mode = self._finish_value("buy") if self.buy_tool is self.finish_tool else None
                note = self._sentence("buy")
                return {"op": "buy", "tool": self.buy_tool.name, "mode": mode, "note": note, "text": note}
            if self._all_paged() and self._may_decline():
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
            if (
                self.cart_style == "line"
                and self.cart_tool
                and line.chosen
                and self._qualifies(line.chosen, line)
                and not line.held
                and not line.add_blocked
            ):
                verb = self._next_verb(line)
                if self.cart_enum and verb is None:
                    line.add_blocked = True
                    continue
                return {
                    "op": "add",
                    "tool": self.cart_tool.name,
                    "lines": [{"id": line.chosen.id, "qty": line.qty}],
                    "verb": verb,
                    "line": line,
                }
        if self.cart_style == "basket" and self.cart_tool and not self.basket_sent:
            ready = [
                line
                for line in self.lines
                if line.chosen and self._qualifies(line.chosen, line)
            ]
            if ready:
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
        self._accept_unseen_add()
        if any(
            line.held and line.chosen and self._qualifies(line.chosen, line) for line in self.lines
        ):
            bought = self._buy_intent()
            if bought is not None:
                return bought
        if self.buy_tool is None:
            zero = self._next_zero()
            if zero is not None and zero.name not in self.terminal_tried:
                return {"op": "probe", "tool": zero.name}
        return self._decline_intent()

    def _buy_intent(self) -> dict[str, Any] | None:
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
        for tool in self.tools:
            if tally_read(tool):
                continue
            if self.roles.get(tool.name) == "zero" and not tool.params:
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

    def _swap_intent(self) -> dict[str, Any] | None:
        if not self._wants_cheap() or self.cart_tool is None:
            return None
        for line in self.lines:
            if line.swap_phase in ("done", "remove"):
                continue
            if not line.held or line.chosen is None or not line.rescanned:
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
        }

    def _group_intent(self, line: Line) -> dict[str, Any] | None:
        if line.grouped or not line.groups or not line.paging_done:
            return None
        tool = self._search_tool(line)
        if tool is None:
            return None
        _phrase, switch, _cursor, group = search_layout(tool)
        if switch is None or group is None:
            return None
        mode = self._group_mode(tool, switch)
        if mode is None:
            return None
        value = line.groups[0]
        line.grouped = True
        return {
            "op": "search",
            "tool": tool.name,
            "text": value,
            "group": value,
            "cursor": None,
            "page": line.page_start,
            "mode": mode,
            "kind": "group",
            "line": line,
        }

    def _should_ask(self, line: Line) -> bool:
        if self.ask_tool is None or self.endgame:
            return False
        if line.asked or not line.paging_done or line.open_at < len(line.opens):
            return False
        if self.asks_sent >= self.ask_target or self.asks_sent >= self.plan["message_cap"]:
            return False
        return bool(line.pool) or self.asks_sent == 0

    def _question(self, line: Line) -> str | None:
        for step in self.plan["process"]:
            if not isinstance(step, dict) or not step.get("needs_message"):
                continue
            text = step.get("text") if isinstance(step.get("text"), str) else step.get("step")
            if isinstance(text, str) and text.strip() and text not in line.verbs_tried:
                clipped = clip_text(text, self.ask_param)
                if clipped:
                    return clipped
        pairs = self._differing_pairs(line)
        limit = 1 if line.ask_style == "single" else 2
        pairs = pairs[:limit]
        line.last_keys = [key for _label, key, _left, _right in pairs]

        def clause(label: str, left: str, right: str) -> str:
            if label:
                return f"Which {label}, {left} or {right}?"
            return f"Which of these, {left} or {right}?"

        if len(pairs) == 2:
            first = clause(pairs[0][0], pairs[0][2], pairs[0][3])
            second = clause(pairs[1][0], pairs[1][2], pairs[1][3])
            second = "And " + second[0].lower() + second[1:]
            text = f"{first} {second}"
        elif len(pairs) == 1:
            text = clause(pairs[0][0], pairs[0][2], pairs[0][3])
        elif phrase_ok(line.label) and len(line.pool) >= 2:
            text = "Which detail matters?"
        else:
            return None
        clipped = clip_text(text, self.ask_param)
        if clipped:
            return clipped
        return None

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
        ranked = self._ranked(line)
        ids = [prod.id for prod in ranked[:2]]
        chosen = self._choose(line)
        if chosen and chosen.id not in ids:
            ids.append(chosen.id)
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
            fitting = [prod for prod in group if self._qualifies(prod, line)]
            return sorted(
                fitting,
                key=lambda prod: (
                    -self._match_score(prod, line),
                    prod.price is None,
                    prod.price if prod.price is not None else 10**12,
                ),
            )

        for tier in tiers:
            if not tier:
                continue
            return order(tier)
        return []

    def _need(self, line: Line) -> set[str]:
        blob = " ".join([line.label, *line.queries, *line.musts])
        return {token for token in tokens(blob) if token not in _NOISE and len(token) >= 3}

    def _match_score(self, prod: Product, line: Line) -> int:
        need = self._need(line)
        if not need:
            return 1
        title = " ".join(prod.shorts.values())
        description = " ".join(text for text in prod.texts if len(text) > 40)
        fields = " ".join(list(prod.nested.values()) + list(prod.shorts.values()))
        return (
            3 * len(need & tokens(title))
            + 2 * len(need & tokens(description))
            + len(need & tokens(fields))
        )

    def _listing_text(self, prod: Product) -> str:
        parts = list(prod.shorts.values()) + list(prod.nested.values()) + list(prod.texts)
        return " ".join(parts)

    def _contradicts(self, prod: Product, line: Line) -> bool:
        blob = self._listing_text(prod).lower()
        reqs: list[str] = []
        for must in line.musts:
            reqs.extend(word for word in content_words(must) if word not in _PROCESS_WORDS)
        for attr in self.attributes:
            reqs.extend(word for word in content_words(str(attr)) if word not in _PROCESS_WORDS)
        for word in reqs:
            if re.search(rf"\b(?:no|not|without|never)\s+{re.escape(word)}\b", blob):
                return True
        return False

    def _qualifies(self, prod: Product, line: Line) -> bool:
        if self.plan["in_stock_only"] and prod.stock is False:
            return False
        if not self._affordable(prod, line):
            return False
        blob = tokens(self._listing_text(prod))
        source = line.base_query if phrase_ok(line.base_query) else line.label
        item_words = [word for word in content_words(source) if word not in _PROCESS_WORDS][:5]
        if len(item_words) < 2:
            item_words = [word for word in content_words(line.label) if word not in _PROCESS_WORDS][:5]
        if not item_words:
            return False
        core = item_words[-1]
        if not same_word(core, blob):
            return False
        overlap = [word for word in item_words if same_word(word, blob)]
        if len(item_words) >= 2 and len(overlap) < 2 and not _title_covered(prod, item_words):
            return False
        if self._contradicts(prod, line):
            return False
        return True

    def _choose(self, line: Line) -> Product | None:
        ranked = self._ranked(line)
        if not ranked:
            return None
        return ranked[0]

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
        for line in self.lines:
            if line.chosen and not line.held:
                return False
            if line.chosen is None and line.pool and not line.add_blocked:
                return False
        if len(self.lines) > 1 and any(line.chosen is None for line in self.lines):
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
            if query and query not in line.phrasing_tried:
                return query
        broader = _broader_phrase(line.base_query or line.label)
        if broader and broader not in line.phrasing_tried and broader not in line.queries:
            return broader
        return None

    def _search_settled(self, line: Line) -> bool:
        if any(self._qualifies(prod, line) for prod in line.pool.values()):
            return True
        if len([phrase for phrase in line.phrasing_tried if phrase]) >= 2:
            return True
        if self._untried_phrasing(line):
            return False
        return bool(line.phrasing_tried) or line.exhausted

    def _may_decline(self) -> bool:
        """Decline only after two different searches found nothing that qualifies."""

        if not self.search_tools or not self.lines:
            return True
        distinct = self._distinct_phrasings()
        pending = any(self._untried_phrasing(line) for line in self.lines)
        if len(distinct) >= 2:
            return True
        if pending:
            return False
        if len(distinct) >= 1:
            return True
        return all(line.exhausted or (line.paging_done and not line.queries) for line in self.lines)

    def _pending_search(self) -> dict[str, Any] | None:
        if self.max_steps - self.step <= 2:
            return None
        for line in self.lines:
            if self._search_settled(line):
                continue
            if line.query in line.phrasing_tried and not self._advance_phrasing(line):
                continue
            if line.query in line.phrasing_tried:
                continue
            line.paging_done = False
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
        if any(line.held for line in self.lines) and not self._budget_impossible():
            return False
        if self._budget_impossible():
            return True
        if not self.lines:
            return True
        if all(self._choose(line) is None for line in self.lines):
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
        if self.step >= self.max_steps and not (force and self.step == self.max_steps):
            return False
        if self.step > self.max_steps:
            return False
        if not force and time.monotonic() > self.deadline:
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
            model_args, proposed = self._fill(tool, intent)
        resolved = outbound_call(proposed, model_args, self.tools, self.seen, intent)
        if resolved is None and not force:
            repaired = self._repair(tool, model_args, intent)
            resolved = outbound_call(intent.get("tool") if isinstance(intent.get("tool"), str) else None, repaired, self.tools, self.seen, intent)
        if resolved is None:
            return False
        sent_name, args = resolved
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
                return
            if problem_text(obs):
                self.buy_failures += 1
                self.cart_dirty = True
                for held_line in self.lines:
                    if held_line.chosen and self.cart.get(held_line.chosen.id, 0) < held_line.qty:
                        held_line.held = False
                if self.buy_failures >= 2:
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

    def _advance_phrasing(self, line: Line) -> bool:
        current = line.query
        broader = _broader_phrase(line.base_query or line.label)
        if broader and broader not in line.queries:
            if line.queries:
                line.queries.insert(1, broader)
            else:
                line.queries.append(broader)
        options = list(line.queries)
        short = shorten_query(line.base_query or current, 1)
        if phrase_ok(short) and short not in options:
            options.append(short)
        for query in options:
            if query and query not in line.phrasing_tried and query != current:
                self._adopt_phrasing(line, query)
                return True
        return False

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
        if any(self._qualifies(prod, line) for prod in line.pool.values()):
            line.paging_done = True
            return
        if len([phrase for phrase in line.phrasing_tried if phrase]) < 2 and self._advance_phrasing(line):
            return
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
        for prod in found:
            self._follow(line, prod, 0)
        tried = len([phrase for phrase in line.phrasing_tried if phrase])
        weak = (
            found
            and not line.rescan
            and not any(self._qualifies(prod, line) for prod in line.pool.values())
            and tried < 2
            and (not self._page_related(line, found) or line.pages_fetched >= 2)
        )
        if weak and self._advance_phrasing(line):
            return
        cursor, present = cursor_value(obs)
        if line.rescan:
            self._advance_rescan(line, found, cursor, present)
            return
        if not found:
            if line.seen_any:
                self._halt_search(line)
                return
            if line.mode_index + 1 < len(line.modes):
                line.mode_index += 1
                line.cursor = None
                line.page = line.page_start
                return
            if line.reformulations + 1 < len(line.queries):
                nxt = line.queries[line.reformulations + 1]
                if nxt and nxt not in line.phrasing_tried and nxt != line.query:
                    self._adopt_phrasing(line, nxt)
                    return
            if line.reformulations < len(line.queries) + 1:
                line.reformulations += 1
                short = shorten_query(line.base_query, max(line.reformulations, 1))
                if phrase_ok(short) and short != line.query and short not in line.phrasing_tried:
                    self._adopt_phrasing(line, short)
                    return
            if line.tool_index + 1 < len(self.search_tools):
                line.tool_index += 1
                line.reformulations = 0
                line.mode_index = 0
                line.query = line.base_query
                line.cursor = None
                self._arm_search(line)
                line.paging_done = False
                line.exhausted = False
                return
            self._halt_search(line, exhausted=True)
            return
        if line.pages_fetched >= 6:
            self._halt_search(line)
        elif line.paging == "cursor":
            token = cursor.strip() if isinstance(cursor, str) else ""
            if present and token and (fresh or line.pages_fetched <= 1):
                if token == line.cursor and not fresh:
                    self._halt_search(line)
                else:
                    line.cursor = token
            else:
                self._halt_search(line)
        elif line.paging == "page":
            if not fresh:
                self._halt_search(line)
            elif line.page is not None:
                line.page += 1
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
        if text not in line.musts:
            line.musts.append(text)
        if prop:
            line.settled.add(prop)
        line.chosen = None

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
        if blobs and self.budget.allow("judge"):
            judged = self._judge({"kind": "note", "text": blobs[0][:1200], "id": prod.id})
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
        if self.query.strip() and self.budget.allow("judge"):
            judged = self._judge({"kind": "request", "text": self.query[:1200]})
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
                    line.ref_query = text.strip()
                    line.ref_prop = named
                    line.chain_done = False

    def _note_reply(self, line: Line, obs: Any) -> None:
        reply = longest_string(obs)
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
        if refused and not line.reasked and self.asks_sent < self.plan["message_cap"]:
            line.reasked = True
            line.asked = False
            line.ask_style = "single"
            self.ask_target = min(self.plan["message_cap"], self.ask_target + 1)
            return
        if judged.get("dont_care") or (reply and fallback_dont_care(reply) and not judged.get("keep_ids")):
            line.settled.update(line.last_keys)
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
        if source != "cart_view" and ints:
            existing.price = max(value for _, value in ints)
        bools = top_bools(row)
        if bools:
            existing.stock = bools[0][1]
        elif existing.stock is None:
            existing.stock = True
        for key, value in row.items():
            if isinstance(value, str) and not _ID_EXACT.fullmatch(value):
                existing.texts.append(value)
                existing.tokens |= tokens(value)
                if len(value) <= 60:
                    existing.shorts.setdefault(str(key), value)
            elif isinstance(value, dict):
                for inner_key, inner in value.items():
                    if isinstance(inner, str) and not _ID_EXACT.fullmatch(inner):
                        existing.nested.setdefault(str(inner_key), inner)
                        existing.texts.append(inner)
                        existing.tokens |= tokens(inner)
        return existing

    def _skip(self, intent: dict[str, Any]) -> None:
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
