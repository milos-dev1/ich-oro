from __future__ import annotations
import json
import random
import re
import time
from typing import Any
from src.agent.proxy_client import ProxyClient
CHEAP_MODEL = 'anthropic/claude-haiku-5.5'
SONNET_MODEL = 'anthropic/claude-sonnet-5.5'
STRONG_MODEL = 'openai/gpt-6-luna'
LIGHT = CHEAP_MODEL
HEAVY = SONNET_MODEL
SPARE = STRONG_MODEL
LOOP_CALLS = 40
ALL_CALLS = 40
SPEND_SOFT = 0.055
SPEND_HARD = 0.078
HEAVY_ROOM = 0.02
WAITS = (4, 10, 20, 35)
WAIT_TOTAL = 45
BRIEF_BY = 120.0
BRIEF_GAP = 10.0
OUTAGE_BY = 150.0
SHOW_CHARS = 450
SCAN_STEPS = 24
ENV_GAP = 0.25
OPEN_GAP = 0.5
TABLE_KEYS = 18
CHEAPER_SHOWN = 4
OVERRIDE_MARK = '\\bnot (?:taken )?(?:from |to |by )?this\\b|\\brather than (?:to )?this\\b|\\binstead of this\\b|\\bfrom that (?:product|item|listing)\\b|\\b(?:another|a different) (?:product|listing|item)\\b'
OVERRIDE_FOR = "(?:for|as for|regarding) (?:its |the |this item's )?([a-z][a-z0-9 /\\-]{1,40}?), (?:check|see|look at|look to|refer to|consult|go by|use|take it from|get it from)\\b(.*)"
OVERRIDE_TAKE = '(?:take|get) (?:its |the )?([a-z][a-z0-9 /\\-]{1,40}?) from\\b(.*)'
OVERRIDE_TAKEN = "(?:its |the |this item's )?(?:whether it is )?([a-z][a-z0-9 /\\-]{1,40}?) (?:comes|is to be taken|should be taken|must be taken|is taken|is copied|is borrowed|is drawn) from\\b(.*)"
CHEAP_HOLDS = 2
CHEAP_LIMIT = '\\d|\\b(?:at least|at most|minimum|maximum|under|over|below|above|between|up to|no more|no less|not|unlike|except|without|other than|same as|like the|near)\\b'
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
SCAN_WHOLE = 49
SCAN_GRACE = 25.0
SCAN_VALUE_CHARS = 30
ASK_WORDS = '\\b(?:one|each|single|first|time|many|much|several|list|once|separate\\w*|split|short\\w*|questions?|ask\\w*|turn|lot|too|all)\\b'
SCAN_ROUNDS = 2
SCAN_KEEP = 10
SCAN_IDLE = 4
SCAN_PAGE_NEW = 5
SCAN_FIT_WORDS = 4
SCAN_FIT_OPENS = 4
SCAN_COMMON = 0.6
SCAN_BY = 200.0
TITLE_CHARS = 200
TEXT_CHARS = 3000
OBS_LIMIT = 15000
HISTORY_LIMIT = 150000
GATE_ROUNDS = 3
AUTO_PAGES = 6
CHEAPER_OPENS = 3
TASK_SECONDS = 300.0
TIME_MARGIN = 20.0
CALL_FLOOR = 6.0
ASK_BY = 165.0
QUESTION_BY = 210.0
WIND_DOWN = 200.0
LAST_TURN = 255.0
EMPTY_ROOM = 12.0
LATE_BY = 190.0
LATE_STEPS = 8
SCARCE_MESSAGES = 2
LIST_SIZE = 12
LIST_MIXED = 8
LIST_STEPS = (1, 3)
LIST_STEPS_PAIR = (2, 8)
LIST_STEPS_MIXED = (2, 3)
LIST_FULL_LEFT = 2
PROBE_LABELS = 3
PROBE_FRESH = 1
LAST_PRODUCTS = 3
LAST_LABELS = 3
COND_IF = "\\b(?:should|if) the ([^.;]+?)'s ([^.;,]+?) (?:turns? out to be|is|be) ([^.;]+?), (?:then )?I(?:'d| would)? need the ([^.;]+?)'s ([^.;,]+?) to be ([^.;]+?)\\s*(?:[.;]|$)"
COND_UNLESS = "\\bthe ([^.;]+?)'s ([^.;,]+?) must be ([^.;]+?), except (?:when|if) the ([^.;]+?)'s ([^.;,]+?) (?:is|are) ([^.;]+?)\\s*(?:[.;]|$)"
PAIR_BACK = 4
LIST_REACH = 8
OKAY_ASK = 'Do you approve this basket as it is now, so I can place the order?'
SEARCH_REUSE = 12
SEEN_FOR_SHORT = 8
NAME_RECHECK = 3
CART_FREEZE = 4
EVENT_ROOM = 6
SWEEP_PROBES = 3
WALK_SHARE = 2
SWEEP_OPENS = 2
KEY_FLOOR = 2
BOUND = 'at (?:most|least)|up to|not? (?:more|less|fewer) than|(?:more|less|fewer) than|maximum|minimum'
UPPER = 'at most|up to|not? more than|(?:less|fewer) than|maximum'
KEY_HOLDS = 2
CAP_ROOM = 2
CHECKOUT_ROOM = 2
LOOP_TOKENS = 8000
LINK_CHECK = 'A description picks out one listing of a store; it may also mention the page that names that listing. Decide whether the page below is the listing it picks out: the page must show every value the description gives for THAT listing (its shop or brand, its kind of product and each property value; a value counts when the page states it under any attribute, in its title or in its description, in any spelling or spacing). The shop, brand and values of a page that names it are not that listing\'s values. Return ONE JSON object and nothing else: {"match": true or false, "missing": [the values described for that listing the page does not show]}'
VALUE_WALK = 4
DECLINE_PUSHES = 3
LINK_OPENS = 4
NOUN_TRIES = 3
ROW_OPENS = 3
HIT_LOG = 24
UNREAD_HOLDS = 2
UNREAD_READS = 6
UNREAD_SHOWN = 4
ROOM_SAID = '\\b(?:up to|at most|max(?:imum)?(?: of)?)\\s+(\\d{1,2})\\s+(?:[a-z]+\\s+)?[a-z]+s\\b'
CAP_ARG = '(?:^|_)(?:cap|max|maximum|ceiling|under|up_?to)(?:_|$)'
CAP_NOT = 'result|row|page|count|size|num|item|step'
CAP_PRICED = 'price|cost|budget|spend|money|amount'
CAP_LOW = '(?:^|_)(?:min|minimum|low|lowest|least|from|start|offset|floor)(?:_|$)'
EARLY_TRAILS = 3
CAP_CHANCE = 0.05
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
GUIDE = 'You are Cairn, a meticulous buyer working for one customer in an online store. You can act only by calling the store\'s tools. The episode is graded 1 or 0: it earns 1 only when the finish is exactly right. A purchase must contain every requested item at the requested quantity, each meeting every requirement in force when you check out, inside the budget; or, when the store truly has nothing that meets everything, the episode must end with the no-purchase tool in the way the request asks.\n\nHOW THIS SHOP WORKS\n- Each tool call spends one step and the budget is limited; planning costs nothing. Tool names, argument names and result shapes are particular to this store: read each tool\'s description and schema and use the exact argument names and allowed values.\n- Find tools may be tight: a category filter, a keyword mode that may only read the first words of the query, a page size of a few rows, a token or offset for the next page. Compare the reported total with the rows you have seen and page on (with the exact token or offset the store gives) when the answer depends on seeing all of them. Keyword queries work best short and value-first (the wanted value plus the product noun); a store\'s search can read attribute values and shop names as well as titles and may want every word, so a few required values plus the noun can list nearly the whole fitting set, and a model or part code may find nothing (one try tells). A filtered search that returns no rows usually means the filter value or the filter parameter is wrong: retry with the label exactly as result rows show it, or with another filter parameter.\n- Result rows stay brief. Stores split a listing\'s record differently: one view can show its attributes (properties), another only its offer and description, and a side-by-side view may carry either. The ledger names the tool that shows attributes once Cairn knows it. Judge every requirement on a property from those attributes, so read them for each listing you may buy; one call that shows several listings saves steps when it shows what you need. Never open a listing again when nothing has changed since you read it.\n- Questions to the customer are handled for you by Cairn\'s interviewer, so you never message the customer yourself. Its answers arrive in the conversation and are added to the ledger.\n- The request can also ask for steps along the way: an approval, a message, something to check or read first. The ledger lists them. Cairn carries out the ones due just before the order or the ending itself when you call the checkout or the ending tool, so never wait for those and never end without a purchase because of them; do any others with the store\'s tools (product questions go through Cairn\'s interviewer).\n\nWHAT COUNTS AS FITTING\n- The kind of product is decided by the listing\'s category label: only the label that matches the requested item as a whole counts, never a neighbouring one.\n- A requirement on a property is met when the listing\'s attribute for that property states the value. Key spelling does not matter (spaces, underscores, camel case, prefixes), but a base or boost clock or frequency (keys such as base clock, base frequency, boost clock) does not state a processor speed or clock speed requirement, and neither does a GHz figure in the title or description of a listing whose attributes give only such a base or boost value; and one element of a comma or slash list is enough. Values match by their words: case, singular or plural and plain synonyms are fine, and a value that contains the required value\'s words counts ("deep teal" meets teal, "extra roomy fit" meets roomy). A value with different words does not count (an abbreviation or code is not the word it stands for, and "teal green" is not "sea green"). Units are converted before comparing numbers, limits include the edge value, and a range must lie wholly inside a limit.\n- An attribute whose key names the requirement\'s property (under that name or a plain synonym) decides: if it says something else, the listing fails whatever other keys or the title say. A value under a key that adds the item\'s own name to the property (an item\'s "item shape") counts even when the bare key ("shape") says something else. A key for a different property, even a related one (a handle colour is not the body\'s colour), decides nothing about the requirement. Cairn adds [evidence] lines after opened listings with the keys whose names match a requirement.\n- When the listing has no attribute for that property, the wanted value stated under another attribute (for example a list of styles or features that includes it) or in the title or description counts. A number of another kind does not (a weight is not a capacity), nor a bare figure whose text does not say what it measures.\n- When the category label itself states a requirement\'s value (a season or audience in the label), that requirement is met by the category. A listing under the requested label is that kind of product even when its title or description names something else, so judge it on the requirements, price and stock.\n- A requirement can point at another listing instead of giving a value ("the same X as the listing sold by <shop> with <property>", "within N of the X on the listing sheet for ..."). Resolve it first: find that listing (search its category, brand, shop or words), open its page in full with the single-item or side-by-side tool (a search row is not enough), and when that page refers you to a further listing for the property, find and open that one the same way; the last page gives the value; when the requirement asks for what goes with that listing\'s value (its partner, its counterpart) and the page names what its value pairs with, the requirement is that other value. The order counts only when every page of that chain was opened. The details that pick out that other listing (its shop, its kind, its own property values) only identify it: they are not requirements of the item you buy. When the wanted value is anything but that other listing\'s value, the rule excludes only listings sharing that exact value, and never end without a purchase because of it alone.\n- When a listing you are about to buy sends you to another page for more about it, look at that page before you buy.\n- When one requested item must fit another (an accessory for a device), choose the two together from the listings\' own words (a list of what it fits, a model or series code that both pages carry). When no accessory that meets its own requirements fits the device you picked, switch to another device that meets its requirements and that such an accessory fits; never end without a purchase while that switch is untried.\n- Respect exclusions and closed lists. Wishes ("ideally", "would be nice") are tie-breakers only.\n- Never purchase an item the store marks unavailable; the total (price times quantity, summed over every line) may not exceed the budget; equal is fine.\n\nPICKING LINES\n- When the request asks for the cheapest (lowest total, smallest price), the order must hold the lowest-priced listing among ALL listings that fit. Find the whole fitting set (page through it: result rows are often in no price order, and Cairn reads the next pages of a short result itself), check candidates in ascending price, and take the first that fully fits. When a search takes a maximum price, use it: list the category below the price of your current best pick, so only cheaper candidates are left to check.\n- When the request asks for the most or least of some measure, compare every fitting listing on that measure and take the extreme; a listing that does not state the measure cannot win.\n- Otherwise any listing that meets everything is right: do not waste steps searching for something better.\n- Cart each item as soon as you have opened a listing that meets every requirement for it (with a cheapest, most or least pick: once you have compared the fitting set), then move on. Stores often sell out a carted line soon after it is added, and an early cart leaves steps to replace it.\n- A request for several different items needs one cart line per item, each at its requested quantity.\n\nCHANGES DURING SHOPPING\n- The customer or the store can change things: a new budget, a requirement added or dropped, a price change, a listing sold out. They appear inside tool results, often when you try to check out (a refusal); a note counts whichever tool\'s result shows it, and the ledger lists the requirements in force. The episode goes on after a refusal: apply every change, fix the cart and check out again.\n- Price and stock can change silently: Cairn re-reads the cart\'s lines and looks at the cart when you call the checkout, so do not spend a turn on either.\n\nCLOSING THE EPISODE\n- Put exactly the chosen lines in the cart (remove anything else), then check out with a call on its own.\n- End without a purchase only after a real catalog pass finds no listing that meets everything. Running short of steps proves nothing of the kind: then check out the best cart you have. Follow the request\'s wording for that ending, and when a remark is needed, keep it short and name no listing.\n- Every reply must call at least one tool. Keep your text short: what you know, then the next move.'
BRIEF = 'You prepare a shopping task for an agent. Read the customer\'s request and the store\'s tools and return ONE JSON object (compact, no indentation, nothing else) with these keys:\n\n"items": a list with one entry per distinct product the customer wants bought, each {"name": the kind of product in the request\'s words, "shelf": the store\'s category label for it when a tool lists labels (copy it exactly), or the category the request itself names for it ("a coat in rainwear" gives "rainwear"), else "", "quantity": units of that one listing (integer, 1 when not stated; a pair or a set that is one listing counts as 1), "musts": a list of firm requirements on that product, each "property: constraint" with the exact value, limit, exclusion or closed list. Name the property with the request\'s own word for it ("meant for a lakeside occasion" gives "occasion: lakeside", "a 12-inch blade" gives "blade length: 12 inch"); do not swap it for a neighbouring property. A must whose value is read from another listing is ONE must holding the whole description of that listing ("rim colour: unlike the rim colour of the kettle Ovarno sells with a glass lid"): words that describe that other listing (its shop, its kind, "with <property> <value> and <property> <value>" after it) stay inside that one must and are never musts of this product}. Never put price, budget, stock or quantity into musts. The story around the request (the person meant to use it, where it will stand, what went wrong before, the occasion behind it) is context, not a must, unless it states a property\'s value or limit outright; and never turn words that are part of what the product is called (a season or an audience named with the product) into musts: those belong to "name". A use or occasion the request makes a property of the product itself ("blazers for business wear", "a dress made for parties", "a clutch, and it is for a wedding", "the occasion has to be party") IS a must on that property ("occasion: business"), unless the store\'s category label already names it; a particular person\'s event, a person or a setting the product is bought for ("to wear at his wedding", "for a colleague"), and how it should sit, feel or look in use, stay context. A product the request names in one phrase joined by "and" (one "I want ..." with one quantity, often the name of one store department) is ONE item; make separate items only when the request gives each product its own quantity or its own requirements.\n"budget": the most the customer will pay in total as a number in the request\'s own unit, or null.\n"budget_unit": that unit in words (for example "cents"), or null.\n"budget_scope": "total" when the limit covers the whole order, "each" when it is per item, null when there is no limit.\n"in_stock_only": true unless the request clearly accepts items that are not available.\n"pick": "cheapest" when the request asks for the smallest price or smallest total, "most" or "least" when it asks for the extreme of some measure, else "any". Remarks that money is tight are not a pick rule.\n"pick_measure": what is maximised or minimised for "most"/"least", else "".\n"messages": how many messages the customer allows the agent to send (integer), or null when not stated.\n"steps": how many steps, moves or tool calls the request allows (integer), or null.\n"lookups": a list of the musts (copied exactly) whose value must first be read from another listing the request points at, else [].\n"rules": a list of every instruction the request gives about how to work or how to end, each in at most 12 words.\n"wishes": a list of things the customer would merely like.\n"ask_first": a list of things the request explicitly says to check with the customer before choosing (empty when none).\n"process": a list of the steps the request requires the agent to take besides finding and buying the right items (getting the customer\'s approval, telling or showing the customer something, checking something with them, reading something first, using a particular tool), each {"step": what must be done, in at most 15 words, "when": "choose" (before the products are chosen), "order" (right before checking out) or "end" (just before ending without a purchase), "messages": how many messages to the customer it takes (0 when none), "okay": true only when the step is asking the customer to approve the basket or the order (their yes before checking out), false for telling or showing them something or asking anything else}; [] when the request asks for no such step. Requirements on the items, the budget, stock, the limits on messages and steps, and how to end when nothing fits are not steps.\n"quiet_decline": true when the request says not to suggest or name alternatives when nothing fits, false when it asks for them, null when it says nothing.\n"fits": a list of {"item": item number, "with": item number} for each requested item that the request says must work with, fit or suit ANOTHER requested item (the one the agent picks); [] when none.\n"roles": an object naming the exact tool for each job, or null when no tool does it: "search", "open" (shows one listing\'s attributes or properties; when two single-listing tools exist, the one whose description promises attributes, properties or specifications), "offer" (shows one listing\'s current offer, such as its price and stock, when that is a different tool from "open"), "compare" (several listings in full), "ask" (sends a message to the customer), "cart" (changes the cart), "cart_view" (shows the cart), "buy" (checks out), "refuse" (ends without a purchase).\n"search_words": {"tool": the tool that searches listings by free words (when one tool lists a category and another takes words, the one that takes words), "field": its parameter that takes the words, "args": the fixed arguments that make it search by words (for a tool with a mode argument, that mode), else {}}.\n"buy_args": the fixed arguments that make the "buy" tool check out (for a tool with a mode argument, that mode), else {}.\n"refuse_args": the fixed arguments that make the "refuse" tool end without a purchase, else {}.\n'
PLAN = 'You choose the questions a buying agent sends to a shopper. Customers hold a few firm preferences they did not write down, each about one property of one requested product. A question reveals a preference only when it names that exact property; a property the customer has no view on gets "don\'t mind", and one the customer does not think about at all gets a puzzled reply, so every property named spends part of a message.\n\nYou get the request, the items with what the request already settles for each, and a numbered list of attribute keys seen on opened listings of each item\'s category, with how many of the read listings carry the key, how many different values it shows among them, and example values. An unwritten preference may be on a property that no listed key names. A property a shopper keeps to themself is usually one that most of the read listings carry, that takes several different values among them, and that the request does not name.\n\nChoose the properties in this order:\n0. What the request itself asks you to check with the customer (listed under ASK FIRST when there is any), each named by the property it is about.\n1. Hinted properties. The request\'s story often points at an unwritten preference without giving its value: a sentence about something the customer cannot judge or leaves to you, someone whose taste decides, the product\'s looks or the setting it belongs in, the person meant to use or wear it, or what is inside it. For each such sentence, name the one property it points at and the item it is about, in the order the story gives them.\nName a hinted property by a listed key of that item when one fits the hint (a hint about who will wear it: the key for gender or audience; about its looks: the listed key for colour, pattern or finish that most of its listings carry); a property no listing of the item carries comes after the item\'s three most carried keys.\n2. Then the listed keys, ranked: favour the properties a buyer of that kind of product chooses between first (often its type or style, its form or fit, its size, capacity or dimensions, its material, colour or pattern, whichever that kind of product is bought by) and keys carried by most of the item\'s listings; once five or more listings were read, avoid keys seen on only one or two of them.\nSkip a property the request already settles for that item (a requirement names that property; a key whose values only repeat a required value, such as a pattern key showing the required decoration, is NOT settled), a second name for a property already chosen, a key whose values each list several purchase options at once, identifiers, model names, warranty and other logistics. Bundle sizes, counts and quantities per bundle are properties like any other, and a key marked [not the stated ...] is another property than that requirement, whatever words its name shares with it. Rank every item on its own: its hinted properties first, then its listed keys.\n"label" is the property\'s plain name: for a listed key, all of the key\'s words in plain spelling ("lid colour" for lidColour, "rim finish" for rim_finish; never shortened to "colour" or "finish"); only the property\'s name, no example values, no brackets, no second property.\nChoose up to COUNT for each item, best first. Return ONE JSON object and nothing else: {"ask": [{"item": item number, "label": "...", "hint": "at most 8 of the story\'s words it comes from, or an empty string"}]}, each item\'s picks in rank order'
HEAR = 'A buying agent asked a shopper some questions. Read each answer and return ONE JSON object and nothing else:\n{"needs": [{"item": item number, "need": "property: constraint", "points": true when the value is to be read from another listing, else false}], "drop": [{"item": item number, "property": "a requirement the customer now gives up"}], "free": [{"item": item number, "property": "..."}], "crowded": [numbers of the questions whose answer asks for the questions or topics to come one per turn, separately, in turn, or only the first one; never an answer that asks for fewer or simpler words, a shorter or plainer message, or says it missed the meaning, and never an answer that states a value], "budget": new total limit as a number or null}\n- "needs": every firm preference an answer states, with the exact value or limit and its unit ("at least 30 cm", "oval", "not wicker"). Name the need by the property the answer itself names, which may differ from the one asked about; several answers about one property make one need. Copy the value word for word as the answer says it, keeping its nouns and units ("at least 3 shelves", not "at least 3"); the value is only what a listing could state, from the wanted value or its limit word to its end, without the framing the answer puts around it ("oval" for "matching oval", "settled, with oval" or "oval and nothing else", "at least 30 cm" for "equal to at least 30 cm").\n- An answer can give the value by pointing at another listing (a value like, unlike or near the one on some shop\'s product, that product picked out by a few of its properties): that is ONE need on the property the answer names, with "points": true. Its value is the answer\'s own words copied exactly, from the comparison words to the end of that description, including what it says about a listing that page may name; never shorten or reword it. The properties describing the other product are not needs of this item.\n- "free": the property of each question the customer said they do not mind about.\n- Folksy or roundabout wording that names a value still states that value. Wording that refuses to bargain over a value (it will not be traded, given up or changed) states that value as wanted; write "not X" only when the answer rejects X itself. An answer that turns away anything WITHOUT a value, or anything that does not give a value, wants that value itself: write the value, never "without" or "not" in front of it.'
NOTE = 'While a buying agent works, the store showed this note (it may come from the customer or the store). Return ONE JSON object and nothing else:\n{"kind": "change" when the note changes the task (budget, requirements, a price, availability, a refusal of the order), "error" when it only reports that a call was malformed or not accepted, "other" for anything else, "budget": the new total limit as a number in the request\'s unit, or null, "add": [{"item": item number, "need": "property: constraint"}], "drop": [{"item": item number, "need": "the requirement no longer wanted, as the ledger words it; when the note gives up a property the ledger does not list, that property as the note names it"}], "gone": [listing ids said to be unavailable], "sold_out": true when it says a chosen listing is gone, sold out or no longer available (even without naming it), "price_moved": true when it says a price changed, "freed": [{"item": item number, "words": "the words of that item\'s name, as the ledger shows it, that state a value of the property this note drops (for example "waterproof" in "waterproof jacket" when water resistance is dropped); never the words naming the kind of product"}] or [] when no such words, "summary": "one short sentence"}\nA replaced requirement is a drop of the old one plus an add of the new one. Report every change in the note. A note that only gives a requirement up adds no requirement.'
CHECK = 'You are the last check before a buying agent checks out. Decide from the records shown whether this cart is exactly right.\nReading rules: a base or boost clock or frequency (keys such as base clock, base frequency, boost clock) does not state a processor speed or clock speed requirement, and neither does a GHz figure in the title or description of a listing whose attributes give only such a base or boost value; a requirement is met when the listing\'s attribute for that property states the value (any key spelling, one element of a list is enough, case, singular/plural and plain synonyms count, a value containing the required value\'s words counts, such as "deep teal" for teal, units converted, limits include the edge, a range must lie wholly inside); an attribute whose key names the same property as the requirement decides, and if it says something else the listing fails, though a value under a key that adds the item\'s own name to the property (an item\'s "item shape") counts even when the bare key ("shape") says something else; a key for a different property, even a related one (a handle colour is not the body\'s colour), decides nothing; when the listing has no attribute for that property, the wanted value stated under another attribute or in the title or description counts (a number of another kind does not: a weight is not a capacity; nor does a bare figure whose text does not say what it measures); a requirement the category label itself states is met by that category; the category label must match the requested item as a whole; a rule of being unlike another listing\'s value counts as met unless the records show that same value. Each requested item must appear as a separate cart line at the requested quantity, nothing else may be in the cart, nothing shown out of stock, and the total of price times quantity over all lines must be within the budget. The newest record of a listing wins.\nWhen the pick rule is cheapest, most or least, also look at the other listings shown: if one of them clearly fits every requirement and beats the cart\'s choice on that rule, the cart is wrong.\nReturn ONE JSON object and nothing else: {"ok": true or false, "problems": ["short, concrete problem", ...], "better": [listing ids that should replace a cart line, best first]}. Use ok=false only for a problem the records clearly show or a requirement no record addresses. When a requirement takes its value from another listing, the details that pick out that other listing (its shop, its kind, its own property values) only identify it: they are not requirements of the item in the cart.'
READING = 'a base or boost clock or frequency (keys such as base clock, base frequency, boost clock) does not state a processor speed or clock speed requirement, and neither does a GHz figure in the title or description of a listing whose attributes give only such a base or boost value; the listing\'s attribute for a property decides when its key names that same property (any key spelling, one element of a list is enough, synonyms and unit conversions count, a value containing the required value\'s words counts, such as "deep teal" for teal, limits include the edge); a value under a key that adds the item\'s own name to the property (an item\'s "item shape") counts even when the bare key ("shape") says something else; a key for a different property, even a related one (a handle colour is not the body\'s colour), decides nothing; when no attribute names that property, the wanted value stated under another attribute or in the title or description counts (a bare figure that does not say what it measures counts for nothing); a requirement the category label itself states is met by that category; the category label must match the item; a rule of being unlike another listing\'s value counts as met unless the records show that same value; out-of-stock listings and listings that break the budget do not fit.'
AUDIT = 'A buying agent wants to end without buying because it thinks nothing fits. Check the listing records shown against the requirements, with these reading rules: ' + READING + '\nRecords marked ROW were seen only as a search result row: their page (the attributes) has not been read, so they can be neither passed nor failed on a property the row does not show.\nReturn ONE JSON object and nothing else: {"fits": {"item number": [listing ids that appear to meet every requirement, cheapest first, at most 4]}, "open": [ids of ROW listings of a requested kind, inside the budget, whose page could show that they fit, most promising first, at most 6], "reason": "one sentence"}'
UNMIX = 'A shopper\'s request was read into firm requirements on a product. Some requirements take their value from another listing the request points at, and the words that pick out that other listing (its kind, its shop, the properties named after it with "with ...") are sometimes read by mistake as requirements on the product being bought. Using the request\'s wording, say which of the OTHER REQUIREMENTS below only describe that other listing. Return ONE JSON object and nothing else: {"describe_other": [those requirements copied exactly; empty when every one is a real requirement on the product]}'
TRAIL = 'A buying agent is about to check out. Some requirements take their value from another listing instead of stating it, and a listing\'s page can send the reader on to a further listing for that property. The order counts only when the agent has opened in full every listing along each such chain. Follow each requirement\'s chain from the requirement\'s own description, link by link, through the pages\' own words, using the records below (OPENED: the agent has opened that page; ROW: its page not read, seen only as a search result row or by its attributes).\nReturn ONE JSON object and nothing else: {"chains": [{"need": the requirement copied exactly, "links": [{"id": the listing id when a record below is that link, else "", "about": how the requirement or the previous page describes that listing, "find": "for a link not found: search words (its shop and the values the description gives)"}], "done": true when the last link is an OPENED page that states the property\'s value itself (also when the requirement asks for a value other than or unlike that one: the page\'s value is what it is measured against), else false, "value": the property\'s value as stated on that last page; when the requirement asks for what goes with that value and the page names what its value pairs with, that other value; or ""}]}\nA record is a link only when it matches the whole description of that link: the shop or brand, the kind of product AND every property value the description gives (for example "a 10 pieces multipack" rules out the same shop\'s listing with 10 capsules and no multipack); when no record matches all of it, that link is not found yet, even if the same shop sells other listings of that kind. Give "find" for such a link: the shop\'s name and the description\'s values, as a few search words.\nList each chain\'s links in order and stop at the first link whose page is not OPENED or not found, since its words are still unknown.'
GATE = 'A buying agent is about to STAGE. The shopper\'s request asks for the steps below along the way. Decide from the numbered RECORD of what the agent has done whether each step due before this STAGE is done for the cart as it is now. A step counts as done only when a RECORD line shows it being done and, for a step about the cart or the order, that line comes after the cart last changed and its reply grants it; questions on a product\'s properties do not do a step.\nWhen a step is still missing, give the one store call that does it next: a tool from TOOLS with its arguments. A message to the customer goes through the messaging tool: one short sentence or question about that step alone, in plain words, naming no product properties or values the step does not need. Give no call when every due step is done or when the messages or steps left cannot do the missing one.\nReturn ONE JSON object and nothing else: {"steps": [{"step": the step, "done": true or false, "lines": [the RECORD line numbers that show it done]}], "call": {"tool": "...", "args": {...}} or null, "hold": what a reply asks to change before going on, or "", "needs": [{"item": item number, "need": "property: constraint"} for each firm requirement such a reply states]}'
SWAP = "A listing in a buying agent's cart has just sold out. Find replacements for that cart line among the other listing records shown, with these reading rules: " + READING + '\nReturn ONE JSON object and nothing else: {"fits": [{"id": listing id, "price": its price as a number as the record shows it} for every listing that appears to meet every requirement of the sold-out line\'s item, at most 6], "reason": "one sentence"}'
SHAPE = 'A store tool returned the result below. Name its parts by the exact keys the result and the tool\'s parameters use. Return ONE JSON object and nothing else: {"rows": the key of the list of listings, "count": the key holding how many listings matched in all (not how many are shown), or null, "next": the key holding the value that asks for the following page, or null, "next_arg": the tool parameter that takes that value, or null, "price": the key, inside a row, of the listing\'s price, or null, "stock": the key, inside a row, that says whether the listing can be bought now, or null}'
GUARD_KEYS = 3
GUARD_SHARE = 0.0
GUARD_GAP = 0.34
NOT_PROPERTY = '\\b(?:options?|variants?|models?|sku|ids?|codes?|asin|upc|ean|barcodes?|warrant\\w*|video|url|links?|images?|photos?|condition)\\b'
CATCH_ALL = '^(?!.*\\b(?:types?|styles?|kinds?|shapes?)\\b).*\\b(?:features?|functions?|highlights?|specifications?|descriptions?|includ\\w*|accessor\\w*|extras?|misc\\w*)\\b'
WIDEN_EACH = 6
FIT_CODE = '[A-Z][A-Za-z]{0,5}[ -]?(?:\\d{3,6}|\\d{1,5}[xX]{1,3})'
PART_CODE = '[A-Z]{1,5}\\d{0,3}-?\\d{3,7}'
VALUE_ROOM = 12
VALUE_KEEP = 8
SCAN_FORMS = 2
GLUE_MAX = 3
LOOK_ALIKES = 2
LINK_SEARCHES = 3
LINK_ROWS = 3
LINK_FAMILIES = 12

def _lxcodes(text: Any) -> list[str]:
    _lx_stamp_1 = 1 | 3
    found = re.findall('\\b' + FIT_CODE + '\\b', str(text or ''))
    return [re.sub('[\\s-]+', ' ', c).strip().lower() for c in found if not re.fullmatch('[A-Z][a-z]+ (?:19|20)\\d\\d', c)]

def _lxcode_family(word: str) -> str:
    _lx_stamp_2 = 2 | 3
    hit = re.fullmatch('([a-z]{1,6})-?(?:\\d{3,6}|\\d{1,5}x{1,3})', str(word).strip(',.;:()[]\'"').lower())
    return hit.group(1) if hit else ''

def _lxcode_hit(pattern: str, code: str) -> bool:
    _lx_stamp_3 = 3 | 3
    wide, plain = (re.sub('[\\s-]+', '', pattern), re.sub('[\\s-]+', '', code))
    stem = wide.rstrip('x')
    if stem != wide and stem[-1:].isdigit():
        return plain.startswith(stem) and len(plain) == len(wide)
    return wide == plain

def _lxfit_marks(text: Any) -> dict[str, Any]:
    _lx_stamp_4 = 4 | 3
    text = str(text or '')
    own = re.search('[\\[(]\\s*(?:part\\s+)?(' + PART_CODE + ')\\s*[\\])]', text, re.I)
    codes: list[str] = []
    for hit in re.finditer('\\bmodel\\s*(?:no\\.?|number|#)?\\s*[:.]?\\s*(?!(?:no|number)\\b)(' + FIT_CODE + ')\\b', text, re.I):
        codes += _lxcodes(hit.group(1))
    for hit in re.finditer('\\b(?:also sold as|also known as|sold also as)\\s+([^.;]+)', text, re.I):
        codes += _lxcodes(hit.group(1))
    works: list[str] = []
    bars: list[str] = []
    for hit in re.finditer('\\b(?<!not )(?<!never )(?:works with|compatible with|fits)\\s*:?\\s+([^.;]+)', text, re.I):
        if not re.search('\\bpart\\s+' + PART_CODE + '\\s+also\\s+$', text[max(0, hit.start() - 40):hit.start()], re.I):
            cut = re.split('(?i)\\b(?:except|excluding|but not)\\b', hit.group(1), maxsplit=1)
            works += _lxcodes(cut[0])
            bars += _lxcodes(cut[1]) if len(cut) > 1 else []
    _lx_acc_1 = []
    for hit in re.finditer('\\bpart\\s+(' + PART_CODE + ')\\s+also fits\\s*:?\\s*([^.;]+)', text, re.I):
        _lx_acc_1.append((hit.group(1).upper(), _lxcodes(hit.group(2))))
    also = _lx_acc_1
    more = re.search('\\b(?:more|details|see|read)\\s+(?:on|at|under|about)?\\s*(?:the\\s+)?part\\s+(' + PART_CODE + ')', text, re.I)
    fam, lx_named = _lxseries_marks(text)
    return {'own': own.group(1).upper() if own else '', 'codes': codes, 'works': works, 'bars': bars, 'also': also, 'more': more.group(1).upper() if more else '', 'fam': fam, 'named': lx_named}

def _lxseries_marks(text: str) -> tuple[list[str], list[str]]:
    _lx_stamp_5 = 5 | 3
    _lx_set_2 = set()
    for hit in re.findall('\\b([A-Za-z]{1,5}\\d{1,3})-\\d{2,7}\\b', text):
        _lx_set_2.add(hit.upper())
    fam = _lx_set_2
    rest = re.sub('\\b[A-Za-z]{1,5}\\d{1,3}-\\d{2,7}\\b', ' ', text)
    rest = re.sub('(?i)\\b(?:except|excluding|but not|not for|not compatible with|does not (?:fit|take))\\b[^.;]*', ' ', rest)
    return (sorted(fam), sorted({hit.upper() for hit in re.findall('\\b[A-Za-z]{1,5}\\d{1,3}\\b', rest)}))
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

def _lxfailed(observation: Any) -> bool:
    _lx_stamp_6 = 6 | 3
    if not isinstance(observation, dict) or not 0 < len(observation) <= 3:
        return False
    if any((value and re.search(FAIL_KEY, str(key), re.I) for key, value in observation.items())):
        return True
    only = next(iter(observation.values()))
    return len(observation) == 1 and isinstance(only, str) and (0 < len(only) <= 40) and (' ' not in only)

def _lxplain(text: str) -> Any:
    _lx_stamp_7 = 7 | 3
    bare = text.strip()
    low = bare.lower()
    if low in ('true', 'false'):
        return low == 'true'
    if low in ('none', 'null', ''):
        return None
    lx_money = re.fullmatch('[$€£]?\\s?((?:\\d{1,3}(?:,\\d{3})+|\\d+)(?:\\.\\d+)?)', bare)
    if lx_money and (not re.match('0\\d', lx_money.group(1))):
        number = float(lx_money.group(1).replace(',', ''))
        return int(number) if number.is_integer() and '.' not in lx_money.group(1) else number
    return bare

def _block_value(text: str) -> Any:
    _lx_stamp_8 = 8 | 3
    found = _lxplain(text)
    return text.strip() if isinstance(found, bool) or (found is None and text.strip()) else found

def _lxpair(text: str, mark: str) -> tuple[str, str] | None:
    _lx_stamp_9 = 9 | 3
    head, found, rest = text.partition(mark)
    if not found and text.endswith(mark.strip()):
        head, found, rest = (text[:-len(mark.strip())], mark, '')
    name = re.sub(LIST_BULLET, '', head).strip()
    if not found or not re.fullmatch(FIELD_NAME, name) or len(name.split()) > 5:
        return None
    return (name, rest.strip())

def _lxsplit_fields(text: str, between: str, mark: str) -> tuple[list[tuple[str, str]], int]:
    _lx_stamp_10 = 10 | 3
    _lx_acc_3 = []
    for p in text.split(between):
        if p.strip():
            _lx_acc_3.append(p)
    parts = _lx_acc_3
    fields: list[tuple[str, str]] = []
    lx_named = 0
    heading = -1
    if parts and (not _lxpair(parts[0].strip(), mark)):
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
            lx_named += 1
            continue
        pair = _lxpair(bare, mark)
        if pair:
            fields.append(pair)
            lx_named += 1
        elif fields:
            name, value = fields[-1]
            fields[-1] = (name, value + between + bare)
    return (fields, lx_named) if len(parts) else ([], 0)

def _lxattr_block(text: str) -> dict[str, Any] | None:
    _lx_stamp_11 = 11 | 3
    bare = text.strip()
    if len(bare) < 5:
        return None
    if bare[0] in '{[' and bare[-1] in '}]':
        try:
            parsed = json.loads(bare)
            return parsed if isinstance(parsed, dict) else None
        except (ValueError, RecursionError):
            found = dict(re.findall('[\'"]?([A-Za-z][\\w ./-]{0,38})[\'"]?\\s*[:=]\\s*[\'"]?([^,\'"}\\]]*)', bare))
            return {k.strip(): _lxplain(v) for k, v in found.items()} if len(found) >= 2 else None
    if '=' in bare:
        out: dict[str, Any] = {}
        last = ''
        _lx_acc_1 = []
        for p in re.split(';\\s+|;$|\\s\\|\\s|\\n', bare):
            if p.strip():
                _lx_acc_1.append(p)
        parts = _lx_acc_1
        for part in parts:
            name, found, value = part.partition('=')
            if found and 0 < len(name.strip()) <= BLOCK_NAME and (name.strip() not in out):
                last = name.strip()
                out[last] = _block_value(value)
            elif last:
                out[last] = f'{out[last]}; {part.strip()}'
            else:
                return None
        return out if len(out) >= 2 or (out and ':' not in last and (len(last) <= 30) and (len(bare) <= 90)) else None
    _lx_acc_2 = []
    for line in bare.splitlines():
        if line.strip():
            _lx_acc_2.append(line)
    lines = _lx_acc_2
    if len(lines) >= 2 and all((re.match(LIST_BULLET, line) for line in lines)):
        _lx_acc_3 = []
        for line in lines:
            _lx_acc_3.append(_lxpair(line.strip(), ': '))
        pairs = _lx_acc_3
        if all(pairs):
            return {name: _lxplain(value) for name, value in pairs}
    for between in (', ', '; '):
        if between in bare and ': ' in bare:
            _lx_acc_4 = []
            for part in bare.split(between):
                _lx_acc_4.append(_lxpair(part.strip(), ': '))
            pairs = _lx_acc_4
            if len(pairs) >= 2 and all(pairs) and all(('.' not in name and len(value) <= BLOCK_VALUE for name, value in pairs)):
                return {name: _lxplain(value) for name, value in pairs}
    return None

def _lxrecord_text(text: str) -> dict[str, Any] | None:
    _lx_stamp_12 = 12 | 3
    best: tuple[int, list[tuple[str, str]]] | None = None
    for between in FIELD_MARKS:
        if between not in text:
            continue
        pieces = len([p for p in text.split(between) if p.strip()])
        for mark in PAIR_MARKS:
            fields, lx_named = _lxsplit_fields(text, between, mark)
            if lx_named < RECORD_FIELDS or lx_named < (PAIR_SHARE if between == ', ' else FIELD_SHARE) * pieces:
                continue
            if len({name for name, _ in fields}) * 2 <= len(fields):
                continue
            if best is None or lx_named > best[0]:
                best = (lx_named, fields)
        if best:
            break
    if best is None:
        return None
    record: dict[str, Any] = {}
    for name, value in best[1]:
        if name in record:
            continue
        inner = _lxattr_block(value)
        if inner:
            record[name] = inner
        else:
            record[name] = value.strip() if re.search(ID_FIELD, name, re.I) else _lxplain(value)
    return record

def _lxtable_text(text: str) -> list[dict[str, Any]] | None:
    _lx_stamp_13 = 13 | 3
    _lx_acc_5 = []
    for line in text.splitlines():
        if line.strip() and (not re.fullmatch('[\\s|:+=-]+', line)):
            _lx_acc_5.append(line.strip().strip('|').strip())
    lines = _lx_acc_5
    if len(lines) < 2:
        return None
    for between in ('|', '\t', ';', ','):
        _lx_acc_6 = []
        for line in lines:
            _lx_acc_6.append([c.strip() for c in line.split(between)])
        cells = _lx_acc_6
        size = len(cells[0])
        if size < 3 or any((len(row) != size for row in cells)) or (not all((re.fullmatch(FIELD_NAME, c) for c in cells[0]))):
            continue
        if any((re.fullmatch('[\\d.,$]+', c) for c in cells[0])):
            continue
        return [{name: _lxplain(c) for name, c in zip(cells[0], row)} for row in cells[1:]]
    return None

def _lxrecords_text(text: str) -> Any:
    _lx_stamp_14 = 14 | 3
    bare = text.strip()
    if len(bare) < 12:
        return None
    if bare[0] in '{[':
        try:
            return _lxrestore(json.loads(bare))
        except (ValueError, RecursionError):
            pass
    for parts in (re.split('\\n\\s*\\n', bare), bare.splitlines()):
        if len(parts) >= 2:
            _lx_acc_7 = []
            for p in parts:
                _lx_acc_7.append(_lxrecord_text(p))
            rows = _lx_acc_7
            _lx_acc_8 = []
            for r in rows:
                if r:
                    _lx_acc_8.append(r)
            good = _lx_acc_8
            if len(good) >= 2 and len(good) * 5 >= len(parts) * 4 and (len({next(iter(r)) for r in good}) == 1):
                return good
    if '\n' in bare and _lxrecord_text(bare) is None:
        found = _lxtable_text(bare)
    else:
        found = _lxrecord_text(bare)
    if found is None and len(bare) <= TAG_TEXT and re.search('<[a-zA-Z/][^<>]{0,40}>', bare):
        plain = re.sub('</?(?:b|i|em|strong|span|a|u|small)\\b[^<>]{0,40}>', '', bare, flags=re.I)
        plain = re.sub('</t[dh]>\\s*<t[dh][^<>]{0,40}>', ': ', plain, flags=re.I)
        plain = re.sub('\\s*(?:<[^<>]{1,40}>\\s*)+', '\n', plain).strip()
        if plain != bare and len(plain) >= 12:
            return _lxrecords_text(plain)
    if found is None and '\n' in bare:
        _lx_acc_9 = []
        for line in bare.splitlines():
            if line.strip():
                _lx_acc_9.append(re.sub('(?:[ ]{2,}|\t)', ': ', line.strip(), count=1))
        lines = _lx_acc_9
        spaced = '\n'.join(lines)
        if spaced != bare:
            return _lxrecord_text(spaced)
    return found

def _lxblock_text(text: str) -> Any:
    _lx_stamp_15 = 15 | 3
    if len(text) < 5 or '=' not in text or (not re.search('; | \\| |\\n', text)):
        return text
    _lx_acc_10 = []
    for p in re.split(';\\s+|;$|\\s\\|\\s|\\n', text.strip()):
        if p.strip():
            _lx_acc_10.append(p)
    parts = _lx_acc_10
    if len(parts) < 2 or not all((re.fullmatch('[^=:]{1,40}=[^=]{0,200}', p.strip()) for p in parts)):
        return text
    return _lxattr_block(text) or text

def _lxpairs_block(rows: list[Any], in_record: bool) -> dict[str, Any] | None:
    _lx_stamp_16 = 16 | 3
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
            name, value = (row[keys[0]], row[keys[1]])
            if not isinstance(name, str) or not 0 < len(name) <= BLOCK_NAME or isinstance(value, (dict, list)):
                return None
            out[name.strip()] = value
        return out
    if isinstance(first, (list, tuple)):
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) != 2 or (not isinstance(row[0], str)) or isinstance(row[1], (dict, list)) or (not 0 < len(row[0]) <= BLOCK_NAME):
                return None
            out[row[0].strip()] = row[1]
        return out
    if in_record and all((isinstance(r, str) for r in rows)):
        for row in rows:
            pair = _lxpair(row.strip(), ': ') or _lxpair(row.strip(), '=')
            if not pair or len(pair[1]) > BLOCK_VALUE or len(pair[0].split()) > 3:
                return None
            out[pair[0]] = _lxplain(pair[1])
        return out
    return None

def _lxcolumn_rows(node: dict[str, Any]) -> dict[str, Any]:
    _lx_stamp_1 = 1 | 3
    heads = [k for k, v in node.items() if isinstance(v, list) and len(v) >= 2 and all((isinstance(c, str) and re.fullmatch(FIELD_NAME, c) for c in v))]
    for head in heads:
        names = node[head]
        for key, rows in node.items():
            if key != head and isinstance(rows, list) and rows and all((isinstance(r, (list, tuple)) and len(r) == len(names) for r in rows)):
                out = {k: v for k, v in node.items() if k != head}
                out[key] = [dict(zip(names, row)) for row in rows]
                return out
    return node

def _lxid_texts(record: dict[str, Any]) -> dict[str, Any]:
    _lx_stamp_17 = 17 | 3
    if not any((isinstance(v, str) and ' ' in v for v in record.values())):
        return record
    return {k: str(v) if isinstance(v, int) and (not isinstance(v, bool)) and re.search(ID_FIELD, k, re.I) and (abs(v) >= 100) else v for k, v in record.items()}

def _lxkeyed_rows(node: dict[str, Any]) -> list[dict[str, Any]] | None:
    _lx_stamp_18 = 18 | 3
    rows = list(node.values())
    if len(rows) < 2 or not all((isinstance(r, dict) and len(r) >= RECORD_FIELDS for r in rows)) or (not all((re.search('\\d', str(k)) and ' ' not in str(k) for k in node))):
        return None
    if len(set(rows[0]).intersection(*rows[1:])) < RECORD_FIELDS:
        return None
    return [r if any((re.search(ID_FIELD, str(x), re.I) for x in r)) else {'id': str(k), **r} for k, r in node.items()]

def _lxholds_id(node: dict[str, Any]) -> bool:
    return any((re.search(ID_FIELD, str(k), re.I) for k in node))

def _lxflat_block(node: dict[str, Any]) -> dict[str, Any]:
    _lx_stamp_19 = 19 | 3
    if not any((isinstance(v, dict) for v in node.values())):
        return node
    out: dict[str, Any] = {}
    for key, value in node.items():
        if isinstance(value, dict):
            out.update({f'{key} {inner}': v for inner, v in value.items() if not isinstance(v, (dict, list))})
        else:
            out[key] = value
    return out

def _lxrestore_field(value: Any, depth: int, carded: bool, page: bool=True) -> Any:
    _lx_stamp_20 = 20 | 3
    found = _lxrestore(value, depth + 1, carded, page)
    if isinstance(value, str) and isinstance(found, dict) and (len(found) < NOTE_FIELDS) and (not _lxholds_id(found)) and (not any((_lxid_like(v) for v in found.values()))):
        return value
    return found

def _lxrestore(value: Any, depth: int=0, in_record: bool=False, page: bool=True) -> Any:
    _lx_stamp_21 = 21 | 3
    if depth > 7:
        return value
    if isinstance(value, str):
        found = _lxrecords_text(value)
        return found if found is not None else value
    if isinstance(value, list):
        block = _lxpairs_block(value, in_record and page)
        if block:
            return block
        return [_lxrestore_field(v, depth, False, page) for v in value]
    if isinstance(value, dict):
        node = _lxid_texts(_lxcolumn_rows(value))
        carded = len(node) >= RECORD_FIELDS or _lxholds_id(node)
        keyed = {k: _lxkeyed_rows(v) if isinstance(v, dict) else None for k, v in node.items()}
        node = {k: keyed[k] or v for k, v in node.items()}
        listing = _lxholds_id(node) or any((_lxid_like(v) for v in node.values()))
        out = {k: _lxrestore_field(v, depth, carded, page) if not isinstance(v, str) or len(node) <= 2 else _lxblock_text(v) if listing else v for k, v in node.items()}
        if depth <= 3:
            out = {k: _lxflat_block(v) if isinstance(v, dict) and any((isinstance(x, dict) for x in v.values())) and (not any((isinstance(x, list) for x in v.values()))) and isinstance(next(iter(v.values()), None), (dict, str, int, float)) and (len(node) >= RECORD_FIELDS) and (not _lxholds_id(v)) else v for k, v in out.items()}
        if len(out) == 1:
            only = next(iter(out.values()))
            if isinstance(only, dict) and len(only) >= RECORD_FIELDS and isinstance(next(iter(value.values())), str):
                return only
        return out
    return value
_FIRST_SPELLING: dict[str, str] = {}

def _lxjoin_twins(held: str, value: str) -> str:
    _lx_stamp_2 = 2 | 3
    between = '(?<!\\d),|,(?!\\d)'
    _lx_set_4 = set()
    for part in re.split(between, held):
        _lx_set_4.add(part.strip().lower())
    have = _lx_set_4
    extra: list[str] = []
    for part in re.split(between, value):
        if part.strip() and part.strip().lower() not in have:
            have.add(part.strip().lower())
            extra.append(part.strip())
    if extra:
        pass
    else:
        return held
    joined = (f'{held}, ' if held.strip() else '') + ', '.join(extra)
    _FIRST_SPELLING[joined] = _FIRST_SPELLING.get(held, held)
    return joined

def _lxglued(text: str) -> str:
    return re.sub('(\\d)\\s+([a-z]{1,3})(?![a-z0-9])', '\\1\\2', text.lower())

def _lxtext_words(text: str) -> set[str]:
    _lx_stamp_22 = 22 | 3
    low = text.lower()
    return set(re.findall('[a-z0-9]+', low)) | set(re.findall('[a-z0-9]+', _lxglued(low)))

def _value_tokens(value: str) -> list[str]:
    _lx_stamp_23 = 23 | 3
    low = _lxglued(value)
    return re.findall('[0-9a-z]{3,}', low) or re.findall('[0-9]+[a-z]|[0-9]*[a-z][a-z0-9]+', low) or re.findall('[0-9]+', low)

def _lxvalue_forms(value: str, floor: bool=False) -> list[str]:
    _lx_stamp_24 = 24 | 3
    low = ' '.join(value.lower().split())
    match = re.fullmatch('(\\d+) ?([a-z]+|")', low)
    if not match:
        return []
    number, unit = match.groups()
    if ' ' in low and unit.isalpha() and (len(unit) <= GLUE_MAX) and (unit != 'in'):
        out = [number + unit]
    else:
        out = []
    if floor and len(number) >= 2:
        out.append(number)
    return out

def _lxfold_twins(node: Any, depth: int=0) -> Any:
    _lx_stamp_25 = 25 | 3
    if depth > 5:
        return node
    if isinstance(node, list):
        return [_lxfold_twins(v, depth + 1) for v in node]
    if not isinstance(node, dict):
        return node
    out: dict[str, Any] = {}
    seen: dict[str, str] = {}
    for key, value in node.items():
        name = _lxwords(key)
        first = seen.get(name)
        if first is None:
            seen[name] = key
            out[key] = _lxfold_twins(value, depth + 1)
        elif out[first] == value:
            continue
        elif isinstance(out[first], str) and isinstance(value, str) and (not re.search(ID_FIELD, name, re.I)):
            out[first] = _lxjoin_twins(out[first], value)
        else:
            out[key] = _lxfold_twins(value, depth + 1)
    return out if len(out) >= 2 or len(node) < 2 else {k: _lxfold_twins(v, depth + 1) for k, v in node.items()}

def _lxdump(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    except (TypeError, ValueError):
        return str(value)

def _lxclip(value: Any, limit: int, depth: int=0) -> Any:
    _lx_stamp_26 = 26 | 3
    if depth > 7:
        return '...'
    if isinstance(value, str):
        return value if len(value) <= limit else value[:limit] + '...'
    if isinstance(value, dict):
        return {k: _lxclip(v, limit, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return [_lxclip(v, limit, depth + 1) for v in value]
    return value

def _lxjson_obj(text: Any) -> dict[str, Any] | None:
    _lx_stamp_27 = 27 | 3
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
            return None
    return None

def _lxwords(key: str) -> str:
    _lx_stamp_28 = 28 | 3
    key = re.sub('([a-z0-9])([A-Z])', '\\1 \\2', str(key))
    return re.sub('[\\s_.\\-]+', ' ', key).strip().lower()

def _lxsnake(key: str) -> str:
    return _lxwords(key).replace(' ', '_')

def _stem(text: str) -> frozenset[str]:
    return frozenset((w[:-1] if len(w) > 3 and w.endswith('s') else w for w in _lxwords(text).split()))

def _lxroots(text: str) -> set[str]:
    _lx_stamp_29 = 29 | 3
    out = set()
    for w in _lxwords(text).split():
        if re.search('(?:ch|sh|ss|x|z)es$', w):
            w = w[:-2]
        else:
            w = w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w
        if len(w) >= 3 and w not in ('and', 'for', 'the', 'with'):
            out.add(w)
    return out

def _lxspelled(text: str) -> frozenset[str]:
    return frozenset((re.sub('our$', 'or', w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w) for w in _lxwords(text).split()))

def _lxnames(prop: frozenset[str], key: frozenset[str]) -> bool:
    _lx_stamp_30 = 30 | 3
    if not prop or not key:
        return False
    return prop == key or prop <= key or (len(key) >= 2 and key <= prop)

def _same_prop(a: str, b: str) -> bool:
    _lx_stamp_31 = 31 | 3
    sa, sb = (_lxspelled(a), _lxspelled(b))
    return bool(sa) and (sa == sb or (min(len(sa), len(sb)) >= 2 and (sa <= sb or sb <= sa)))

def _lxnear_word(a: str, b: str) -> bool:
    _lx_stamp_32 = 32 | 3
    if a == b:
        return True
    if min(len(a), len(b)) < 4 or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum((x != y for x, y in zip(a, b))) == 1
    short, wide = sorted((a, b), key=len)
    return any((wide[:i] + wide[i + 1:] == short for i in range(len(wide))))

def _lxvalue_words(text: str) -> set[str]:
    _lx_stamp_33 = 33 | 3
    out = set()
    for w in re.findall('[a-z0-9]+', str(text).lower()):
        if re.search('(?:ch|sh|ss|x|z)es$', w):
            w = w[:-2]
        else:
            w = w[:-1] if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')) else w
        if len(w) >= 2 and w not in ('and', 'for', 'the', 'with'):
            out.add(w)
    return out

def _states(want: set[str], have: set[str]) -> bool:
    return bool(want) and all((any((_lxnear_word(w, h) for h in have)) for w in want))

def _lxkey_rank(prop: str, key: str) -> int:
    _lx_stamp_34 = 34 | 3
    p, k = (_lxspelled(prop), _lxspelled(key))
    if not p or not k:
        return 0
    if p == k:
        return 2
    head = _lxspelled(_lxwords(prop).split()[0])
    return 1 if p < k or (k < p and head <= k) else 0

def _lxspan(text: str) -> tuple[float, float, str, bool, bool] | None:
    _lx_stamp_35 = 35 | 3
    t = ' '.join(str(text).lower().split())
    num = '(\\d+(?:\\.\\d+)?)'
    unit = '\\s*([a-z]*)'
    found = re.fullmatch(num + '\\s*-\\s*' + num + unit, t)
    if found:
        return (float(found.group(1)), float(found.group(2)), found.group(3), True, True)
    found = re.fullmatch('(?:under|below)\\s+' + num + unit, t)
    if found:
        return (float('-inf'), float(found.group(1)), found.group(2), False, False)
    found = re.fullmatch(num + unit + '\\s*(?:&|and)\\s*(?:above|up|over)', t)
    if found:
        return (float(found.group(1)), float('inf'), found.group(2), True, False)
    found = re.fullmatch(num + unit + '\\s*(?:&|and)\\s*(?:under|below|less)', t)
    if found:
        return (float('-inf'), float(found.group(1)), found.group(2), False, True)
    found = re.fullmatch(num + unit, t)
    if found:
        return (float(found.group(1)), float(found.group(1)), found.group(2), True, True)
    return None

def _lxabsent_wanted(need: str, replies: list[str]) -> bool:
    _lx_stamp_3 = 3 | 3
    value = ' '.join(need.partition(':')[2].lower().split())
    neg = re.match('(?:not|without|no)\\s+(.+)$', value)
    if neg:
        pass
    else:
        return False
    tokens = re.findall('[a-z]+|\\d+(?:\\.\\d+)?|[^\\sa-z\\d]', neg.group(1))
    shape = '\\s*'.join((re.escape(t) for t in tokens))
    return bool(tokens) and any((re.search("\\banything\\b[^.;:!?]{0,40}?(?:\\bwithout|n't|\\bnot)\\b(?:\\s+\\w+){0,3}?\\s+" + shape + '(?![a-z0-9])', ' '.join(r.lower().split())) for r in replies))

def _lxfigure_words(text: str) -> set[str]:
    _lx_stamp_36 = 36 | 3
    out = set()
    for w in re.findall('[a-z]+|\\d+(?:\\.\\d+)?', str(text).lower()):
        if len(w) > 3 and w.endswith('s') and (not w.endswith('ss')):
            w = w[:-1]
        else:
            w = w
        if w not in ('and', 'for', 'the', 'with'):
            out.add(w)
    return out

def _lxbound_said(value: str, replies: list[str]) -> str:
    _lx_stamp_37 = 37 | 3
    low = ' '.join(value.lower().split())
    own = re.match('(' + BOUND + ')\\s+(.+)$', low)
    if own:
        core = own.group(2)
    else:
        core = low
    tokens = re.findall('[a-z]+|\\d+(?:\\.\\d+)?|[^\\sa-z\\d]', core)
    if not tokens:
        return value
    shape = '\\s*'.join((re.escape(t) for t in tokens))
    for reply in replies:
        said = re.search('(?<![a-z])(' + BOUND + ')\\s+' + shape + '(?![a-z0-9])', ' '.join(reply.lower().split()))
        if said:
            if own and bool(re.fullmatch(UPPER, own.group(1))) == bool(re.fullmatch(UPPER, said.group(1))):
                return value
            return said.group(1) + ' ' + core
    if own and (not re.search('\\d', core)) and any((re.search('(?<![a-z0-9])' + shape + '(?![a-z0-9])', ' '.join(r.lower().split())) for r in replies)):
        return core
    return value

def _lxkinds(schema: dict[str, Any]) -> list[str]:
    _lx_stamp_38 = 38 | 3
    kind = schema.get('type')
    if isinstance(kind, str):
        return [kind]
    return [k for k in kind or [] if isinstance(k, str)]

def _lxfits_kind(value: Any, kind: str) -> bool:
    _lx_stamp_39 = 39 | 3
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

def _lxword_cut(text: str, limit: int) -> str:
    _lx_stamp_4 = 4 | 3
    cut = text[:limit]
    if limit < len(text) and cut[-1:].isalnum() and text[limit].isalnum() and (' ' in cut.strip()):
        cut = cut.rstrip()
        cut = cut[:cut.rfind(' ')]
    return cut.rstrip() or text[:limit]

def _shape(value: Any, schema: Any, where: str, faults: list[str]) -> Any:
    _lx_stamp_40 = 40 | 3
    if isinstance(schema, dict):
        pass
    else:
        return value
    kinds = _lxkinds(schema)
    if kinds and (not any((_lxfits_kind(value, k) for k in kinds))):
        for kind in kinds:
            if kind == 'integer' and isinstance(value, float) and value.is_integer():
                value = int(value)
                break
            if kind in ('integer', 'number') and isinstance(value, str) and re.fullmatch('\\s*-?\\d+(\\.\\d+)?\\s*', value):
                number = float(value)
                if kind == 'integer' or number.is_integer():
                    value = int(number)
                else:
                    value = number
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
        if any((_lxfits_kind(value, k) for k in kinds)):
            pass
        else:
            faults.append(f'{where} should be {'/'.join(kinds)}')
            return value
    options = schema.get('enum')
    if isinstance(options, list) and value not in options:
        if isinstance(value, str):
            low = value.strip().lower()
            _lx_acc_14 = []
            for o in options:
                if isinstance(o, str) and o.lower() == low:
                    _lx_acc_14.append(o)
            match = _lx_acc_14
            if match:
                value = match[0]
        if value not in options:
            faults.append(f'{where}: allowed values are {options}')
    if isinstance(value, str) and isinstance(schema.get('maxLength'), int) and (len(value) > schema['maxLength']):
        value = _lxword_cut(value, schema['maxLength'])
    if isinstance(value, str) and isinstance(schema.get('minLength'), int) and (len(value) < schema['minLength']):
        faults.append(f'{where} is too short')
    if isinstance(value, (int, float)) and (not isinstance(value, bool)):
        if isinstance(schema.get('minimum'), (int, float)) and value < schema['minimum']:
            faults.append(f'{where} is below {schema['minimum']}')
        if isinstance(schema.get('maximum'), (int, float)) and value > schema['maximum']:
            faults.append(f'{where} is above {schema['maximum']}')
    if isinstance(value, list):
        if isinstance(schema.get('maxItems'), int) and len(value) > schema['maxItems']:
            faults.append(f'{where} allows at most {schema['maxItems']} entries')
        if isinstance(schema.get('minItems'), int) and len(value) < schema['minItems']:
            faults.append(f'{where} needs at least {schema['minItems']} entries')
        if isinstance(schema.get('items'), dict):
            value = [_shape(v, schema['items'], f'{where}[{i}]', faults) for i, v in enumerate(value)]
    if isinstance(value, dict):
        if isinstance(schema.get('properties'), dict):
            props = schema.get('properties')
        else:
            props = {}
        if schema.get('additionalProperties') is False:
            for name in [n for n in value if n not in props]:
                faults.append(f'{where}.{name} is not an allowed argument')
        for name in schema.get('required') or []:
            if name not in value:
                faults.append(f'{where}.{name} is required')
        value = {k: _shape(v, props.get(k), f'{where}.{k}', faults) if k in props else v for k, v in value.items()}
    return value

def _lxitems(value: Any) -> list[Any]:
    _lx_stamp_41 = 41 | 3
    if isinstance(value, list):
        return value
    if isinstance(value, (str, dict)) and value:
        return [value]
    return []

def _lxcount(value: Any) -> int | None:
    _lx_stamp_42 = 42 | 3
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and re.fullmatch('\\s*\\d+(\\.0+)?\\s*', value):
        return int(float(value))
    return None

def _lxid_like(value: Any, lx_named: bool=False) -> bool:
    _lx_stamp_43 = 43 | 3
    if not isinstance(value, str) or not 3 <= len(value.strip()) <= 64 or ' ' in value.strip():
        return False
    return lx_named or bool(re.search('\\d', value))

def _lxlearn_id(rows: list[dict[str, Any]]) -> str | None:
    _lx_stamp_44 = 44 | 3
    best = None
    for key in rows[0]:
        _lx_acc_6 = []
        for row in rows:
            _lx_acc_6.append(row.get(key))
        values = _lx_acc_6
        lx_named = bool(re.search(ID_FIELD, str(key), re.I))
        if not all((_lxid_like(v, lx_named) for v in values)):
            continue
        _lx_acc_7 = []
        for v in values:
            _lx_acc_7.append(v.strip())
        values = _lx_acc_7
        if len(rows) > 1 and len(set(values)) < len(values):
            continue
        lx_score = (lx_named, sum((len(v) for v in values)) / len(values))
        if best is None or lx_score > best[0]:
            best = (lx_score, key)
    return best[1] if best else None

def _lxin_rows(node: Any, lx_ident: str, depth: int=0) -> bool:
    _lx_stamp_45 = 45 | 3
    if depth > 5:
        return False
    if isinstance(node, list):
        return any((isinstance(v, dict) and lx_ident in [str(x).strip() for x in v.values() if isinstance(x, str)] for v in node)) or any((_lxin_rows(v, lx_ident, depth + 1) for v in node))
    if isinstance(node, dict):
        return any((_lxin_rows(v, lx_ident, depth + 1) for v in node.values()))
    return False

def _lxllm_within(seconds: float) -> ProxyClient:
    _lx_stamp_46 = 46 | 3
    if seconds >= 50:
        return _llm
    limit = max(5, int(seconds) // 5 * 5)
    if limit not in _llm_short:
        _llm_short[limit] = ProxyClient(timeout=limit, max_retries=1, retry_delay=1)
    return _llm_short[limit]

def _lxfact_block(node: Any) -> dict[str, Any] | None:
    _lx_stamp_5 = 5 | 3
    if not isinstance(node, dict):
        return None
    best = None
    for value in node.values():
        if isinstance(value, dict) and len(value) >= 2:
            scalars = {k: v for k, v in value.items() if isinstance(v, (str, int, float)) and (not isinstance(v, bool))}
            if len(scalars) >= 2 and (best is None or len(scalars) > len(best)):
                best = scalars
    return best

def _lxsoft(fallback: Any) -> Any:
    _lx_stamp_47 = 47 | 3

    def wrap(method: Any) -> Any:
        _lx_stamp_8 = 8 | 3

        def lx_guarded(self: Any, *args: Any, **kwargs: Any) -> Any:
            try:
                return method(self, *args, **kwargs)
            except Exception as exc:
                self.trace.append({'kind': 'soft_crash', 'where': method.__name__, 'error': f'{type(exc).__name__}: {exc}'[:300]})
                return fallback() if callable(fallback) else fallback
        return lx_guarded
    return wrap

class _Stamped(list):

    def __init__(self, clock: Any):
        super().__init__()
        self.clock = clock

    def append(self, entry: dict[str, Any]) -> None:
        _lx_stamp_58 = 58 | 3
        entry.setdefault('at', round(self.clock(), 1))
        super().append(entry)

def _lxfiller(spec: dict[str, Any]) -> Any:
    _lx_stamp_48 = 48 | 3
    if isinstance(spec.get('enum'), list) and spec['enum']:
        return spec['enum'][0]
    for word in ('const', 'default'):
        if word in spec:
            return spec[word]
    kinds = _lxkinds(spec)
    if 'integer' in kinds or 'number' in kinds:
        return spec['minimum'] if isinstance(spec.get('minimum'), (int, float)) else 1
    if 'boolean' in kinds:
        return False
    return 'question'[:spec.get('maxLength') or 8] if 'string' in kinds else None

def _lxstrings(node: Any) -> list[str]:
    _lx_stamp_6 = 6 | 3
    if isinstance(node, dict):
        return [s for v in node.values() for s in _lxstrings(v)]
    if isinstance(node, list):
        return [s for v in node for s in _lxstrings(v)]
    return [node] if isinstance(node, str) else []

def _lxsays(node: Any, text: str) -> bool:
    _lx_stamp_49 = 49 | 3
    if isinstance(node, dict):
        return any((_lxsays(v, text) for v in node.values()))
    if isinstance(node, list):
        return any((_lxsays(v, text) for v in node))
    return node == text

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
        steps = _lxcount(self.view.get('max_steps'))
        if steps is None and isinstance(self.view.get('max_steps'), float):
            steps = int(self.view['max_steps'])
        if steps and steps > 0:
            self.max_steps = steps
        else:
            self.max_steps = 30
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
        self.trace: list[dict[str, Any]] = _Stamped(self.clock)
        self.brief: dict[str, Any] = {}
        self.roles: dict[str, str] = {}
        self.items: list[Item] = []
        self.budget: Any = None
        self.msg_limit = 0
        self.msg_used = 0
        self.process: list[dict[str, Any]] = []
        self.reserve = 0
        self.process_gate_msgs = 0
        self.gate_ok: set[tuple[str, str]] = set()
        self.okay_mark = ''
        self.okayed: tuple[str, dict[str, int]] | None = None
        self.okay_seen: set[str] = set()
        self.okay_back = False
        self.done_log: list[str] = []
        self.done_steps: list[int] = []
        self.asked = False
        self.qa: list[tuple[str, str]] = []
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
        self.fact_homes: set[str] = set()
        self.code_seen: dict[str, bool] = {}
        self.viewing = False
        self.conds: list[dict[str, Any]] = []
        self.trail_room: int | None = None
        self.id_key: str | None = None
        self.facts_from: dict[str, bool] = {}
        self.queued: list[str] = []
        self.buys = 0
        self.refusals = 0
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
        self.heard_lists: list[tuple[int, list[str]]] = []
        self.line_holds = 0
        self.bound: list[tuple[int, int]] = []
        self.fit_holds = 0
        self.cheap_holds = 0
        self.override_held: set[str] = set()
        self.cheap_marks: set[str] = set()
        self.reorder_held = False
        self.cap_said: set[tuple[str, str]] = set()
        self.direct_tried = False
        self.pushes = 0
        self.chain_mark = 0
        self.link_rejected: set[str] = set()
        self.unclear: list[str] = []
        self.drop_research: set[int] = set()
        self.long_walked: set[tuple[str, int]] = set()
        self.long_queries: dict[str, tuple[str, int]] = {}
        self.long_held: set[str] = set()
        self.named_items: set[int] = set()
        self.named_at: dict[int, int] = {}
        self.said_cache: dict[tuple[Any, ...], bool] = {}
        self.offer_tried = False
        self.link_kinds = ''
        self.frozen_marks: set[str] = set()
        self.proof_held = False
        self.restated: list[tuple[int, str]] = []
        self.name_made: dict[str, str] = {}
        self.link_checks: dict[str, list[str]] = {}
        self.link_wrong: set[str] = set()
        self.link_next: dict[str, tuple[str, str, str]] = {}
        self.code_carted: set[str] = set()
        self.model_removed: set[str] = set()
        self.cap_seen = -1
        self.key_holds = 0
        self.key_marks: set[str] = set()
        self.cheap_swaps = 0
        self.swapped_in: set[str] = set()
        self.revert_held = False
        self.decline_holds = 0
        self.need_searched: set[tuple[int, str]] = set()
        self.noun_tries = 0
        self.noun_tried: set[str] = set()
        self.fit_searched: set[tuple[str, int]] = set()
        self.carried_seen: dict[tuple[str, int, int], list[str]] = {}
        self.label_words: set[str] | None = None
        self.searched: list[dict[str, Any]] = []
        self.link_searches = 0
        self.link_seen: dict[str, list[str]] = {}
        self.hunts = 0
        self.env_gap = ENV_GAP
        self.env_spent = 0.0
        self.env_count = 0
        self.read_calls: dict[str, Any] = {}
        self.search_kept: dict[str, tuple[int, int, dict[str, Any]]] = {}
        self.search_reused: dict[str, int] = {}
        self.world_mark = 0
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
        self.hunt_mark = ''
        self.scan_tried: dict[int, set[str]] = {}
        self.page_args: dict[str, str] = {}
        self.page_queries: dict[str, set[str]] = {}
        self.word_counts: dict[frozenset[str], int] = {}
        self.word_order: dict[frozenset[str], tuple[str, ...]] = {}
        self.hit_log: list[tuple[set[str], list[str]]] = []
        self.unread_holds = 0
        self.engine_votes = [0, 0]
        self.per_page = 0
        self.page_style = ''
        self.window: int | None = None
        self.swept: set[tuple[int, str]] = set()
        self.pair_held: dict[int, str] = {}

    def left(self) -> int:
        return self.max_steps - self.step

    def clock(self) -> float:
        return time.monotonic() - self.started

    def seconds_for_model(self) -> float:
        return TASK_SECONDS - TIME_MARGIN - self.clock()

    def rushed(self) -> bool:
        _lx_stamp_59 = 59 | 3
        if self.env_count:
            pace = self.env_spent / self.env_count
        else:
            pace = 1.0
        return self.seconds_for_model() <= 2 * max(pace, 1.0)

    def messages_remaining(self) -> int:
        return self.msg_limit - self.msg_used - max(0, self.reserve - self.process_gate_msgs)

    def lx_cart_mark(self) -> str:
        return _lxdump(sorted(self.cart_lines.items()))

    def lx_row_ids(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        _lx_stamp_60 = 60 | 3
        if name not in {self.roles.get(job) for job in ('open', 'offer', 'compare', 'cart')} or not self.rows:
            return args
        title = self.lx_title_key()
        if not title:
            return args
        props = (self.schemas.get(name) or {}).get('properties') or {}

        def lx_known(value: Any, key: str) -> Any:
            _lx_stamp_356 = 356 | 3
            if not isinstance(value, str) or value.strip() in self.rows or (not 3 <= len(value.strip()) <= 30) or (not re.search('\\d', value)) or ('enum' in (props.get(key) or {})):
                return value
            pattern = '(?<![a-z0-9])' + re.escape(value.strip().lower()) + '(?![a-z0-9])'
            hits = [i for i, row in self.rows.items() if re.search(pattern, str(row.get(title) or '').lower())]
            if len(hits) == 1:
                self.trace.append({'kind': 'row_id', 'sent': value, 'id': hits[0]})
                return hits[0]
            return value
        return {key: [lx_known(v, key) for v in value] if isinstance(value, list) else lx_known(value, key) for key, value in args.items()}

    def lx_page_tools(self) -> set[str]:
        _lx_stamp_61 = 61 | 3
        page = self.roles.get('offer') or self.roles.get('open')
        return {t for t in (page, self.roles.get('compare')) if t}

    def lx_facts_tool(self) -> str | None:
        _lx_stamp_62 = 62 | 3
        lx_known = next((t for t, ok in self.facts_from.items() if ok and self.lx_single_target(t)), None)
        if lx_known:
            return lx_known
        tool = self.roles.get('open')
        return tool if self.facts_from.get(tool or '') is not False and self.lx_single_target(tool) else None

    def lx_compare_facts(self) -> bool | None:
        return self.facts_from.get(self.roles.get('compare') or '')

    def compare_bare(self) -> bool:
        _lx_stamp_9 = 9 | 3
        seen = self.lx_compare_facts()
        return seen is False or (seen is None and (self.facts_from.get(self.lx_facts_tool() or '') is True or bool(self.roles.get('offer'))))

    def process_gate_due(self, stage: str) -> bool:
        return any((p['when'] == stage for p in self.process)) and (stage, self.lx_cart_mark() + f'#{self.version}') not in self.gate_ok

    def tail(self) -> int:
        _lx_stamp_63 = 63 | 3
        talk = any((p['when'] == 'order' and p['messages'] > 0 for p in self.process))
        return 2 if talk and self.msg_used < self.msg_limit and self.process_gate_due('order') else 1

    def judges(self, limit: float=SPEND_SOFT) -> list[str]:
        _lx_stamp_64 = 64 | 3
        if self.cost <= limit and self.cost + HEAVY_ROOM <= SPEND_HARD:
            return [HEAVY, LIGHT]
        return [LIGHT] if self.cost <= SPEND_HARD else []

    def think(self, messages: list[dict[str, Any]], models: list[str], max_tokens: int, tools: list[dict[str, Any]] | None=None) -> dict[str, Any] | None:
        _lx_stamp_65 = 65 | 3
        for model in models:
            if self.calls >= ALL_CALLS:
                return None
            if self.seconds_for_model() < CALL_FLOOR:
                self.trace.append({'kind': 'late_call_skipped', 'at': round(self.clock(), 1)})
                return None
            self.calls += 1
            tries = 0
            while True:
                message, step_banner = self.call_model(model, messages, max_tokens, tools)
                if message is not None:
                    return message
                passing = step_banner is None or step_banner in (402, 408, 425, 429) or (isinstance(step_banner, int) and step_banner >= 500)
                if not passing or tries >= (1 if step_banner in (None, 408) else len(WAITS)) or self.waited + WAITS[tries] > WAIT_TOTAL:
                    break
                if self.seconds_for_model() - WAITS[tries] * 1.2 < CALL_FLOOR:
                    break
                pause = WAITS[tries] * (0.8 + 0.4 * random.random())
                self.waited += WAITS[tries]
                tries += 1
                time.sleep(pause)
            if step_banner == 402:
                self.no_credit = True
                return None
        return None

    def call_model(self, model: str, messages: list[dict[str, Any]], max_tokens: int, tools: list[dict[str, Any]] | None) -> tuple[dict[str, Any] | None, Any]:
        _lx_stamp_66 = 66 | 3
        sent = messages
        if model.startswith('anthropic/') and len(messages) > 1:
            _lx_acc_15 = []
            for m in messages:
                _lx_acc_15.append(dict(m))
            sent = _lx_acc_15
            marks = [0] + ([len(sent) - 1] if len(sent) > 1 else [])
            for index in marks:
                content = sent[index].get('content')
                if isinstance(content, str) and content:
                    sent[index]['content'] = [{'type': 'text', 'text': content, 'cache_control': {'type': 'ephemeral'}}]
        body: dict[str, Any] = {'model': model, 'messages': sent, 'max_tokens': max_tokens, 'temperature': 0}
        if tools:
            body['tools'] = tools
            body['tool_choice'] = 'auto'
        result = _lxllm_within(self.seconds_for_model()).post_verbose('/inference/chat/completions', body)
        data = result.data
        if isinstance(data, dict) and data.get('choices'):
            usage = data.get('usage') or {}
            if isinstance(usage.get('cost'), (int, float)):
                self.cost += float(usage['cost'])
            message = data['choices'][0].get('message') or {}
            if message.get('content') or message.get('tool_calls'):
                return (message, 200)
            self.trace.append({'kind': 'llm_fail', 'model': model, 'status': 0})
            return (None, 0)
        error = result.error or {}
        step_banner = error.get('status')
        if isinstance(data, dict) and isinstance(data.get('error'), dict):
            step_banner = _lxcount(data['error'].get('code'))
            error = {'body': data['error'].get('message')}
        self.trace.append({'kind': 'llm_fail', 'model': model, 'status': step_banner, 'body': str(error.get('body') or '')[:200]})
        return (None, step_banner)

    def ask_json(self, prompt: str, models: list[str], max_tokens: int=1800) -> dict[str, Any] | None:
        _lx_stamp_67 = 67 | 3
        for model in models:
            message = self.think([{'role': 'user', 'content': prompt}], [model], max_tokens)
            got = _lxjson_obj((message or {}).get('content'))
            if got is not None:
                return got
            if self.broke or self.no_credit or self.calls >= ALL_CALLS:
                return None
        return None

    def act(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        return self._dispatch_env(name, args)

    def _dispatch_env(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        _lx_stamp_68 = 68 | 3
        args = self.strip_code_args(name, args)
        if self.lx_is_buy(name, args) and (not self.viewing):
            self.refresh_cart_view()
        again = self.reuse_same_search(name, args)
        if again is not None:
            return again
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
                if isinstance(data.get('step'), int):
                    self.step = data['step']
                else:
                    self.step = self.step + 1
                if data.get('finished'):
                    self.finished = True
                if name != self.roles.get('ask'):
                    data['observation'] = self.decode_observation(name, data.get('observation'))
                seen = data.get('observation')
                self.log_tool_read(name, args, seen)
                self.remember_engine(name, args, seen)
                self.log_result_hits(name, args, seen)
                if name == self.lx_facts_tool() and isinstance(seen, dict) and (not _lxfailed(seen)) and self.lx_ident(seen) and (not _lxfact_block(seen)):
                    self.factless.add((name, self.lx_ident(seen)))
                if name in self.lx_page_tools() and (not _lxfailed(seen)):
                    found = self.lx_records_in(seen)
                    self.fact_homes.update((k for _, r in found for k, v in r.items() if isinstance(v, dict) and _lxfact_block({k: v})))
                    for lx_ident, record in found:
                        if lx_ident not in self.full and any((isinstance(record.get(k), dict) for k in self.fact_homes)):
                            self.full[lx_ident] = dict(record)
                if name in self.lx_page_tools() and (not (isinstance(seen, dict) and seen.get('error'))) and (not _lxfailed(seen)):
                    shown = _lxdump(seen)
                    for value in args.values():
                        _lx_acc_8 = []
                        for v in value if isinstance(value, list) else [value]:
                            if isinstance(v, str) and (not isinstance(value, list) or v.strip() in shown):
                                _lx_acc_8.append(v.strip())
                        lx_named = _lx_acc_8
                        self.opened.update(lx_named)
                        for lx_ident in lx_named:
                            self.views.setdefault(lx_ident, set()).add(name)
                self.lx_keep_search(name, args, data)
                return data
            error = result.error or {}
            step_banner = error.get('status')
            body = str(error.get('body') or '')
            self.trace.append({'kind': 'env_fail', 'status': step_banner, 'body': body[:200]})
            if step_banner == 409:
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
            if step_banner in (400, 401, 402, 403, 404, 422):
                if step_banner == 402:
                    self.broke = True
                return None
        return None

    def decode_observation(self, name: str, observation: Any) -> Any:
        _lx_stamp_69 = 69 | 3
        views = {self.roles.get('open'), self.roles.get('offer'), self.roles.get('compare')}
        out = _lxfold_twins(_lxrestore(observation, page=name in views or name != self.roles.get('search')))
        if name not in views:
            return out
        self.row_keys.update((k for lx_ident, row in self.rows.items() if lx_ident not in self.opened for k in row))
        lx_known = self.row_keys
        if lx_known:
            pass
        else:
            return out

        def lx_gathered(record: Any) -> Any:
            _lx_stamp_357 = 357 | 3
            if not isinstance(record, dict) or _lxfact_block(record) or (not self.lx_ident(record, True)):
                return record
            extra = {k: v for k, v in record.items() if k not in lx_known and isinstance(v, (str, int, float)) and (not isinstance(v, bool))}
            if len(extra) < RECORD_FIELDS:
                return record
            return {**{k: v for k, v in record.items() if k not in extra}, 'attributes': extra}
        if isinstance(out, dict) and self.lx_ident(out):
            return lx_gathered(out)
        if isinstance(out, dict):
            return {k: [lx_gathered(r) for r in v] if isinstance(v, list) else v for k, v in out.items()}
        return out

    def lx_read_request(self) -> None:
        _lx_stamp_10 = 10 | 3
        lines = []
        for tool in self.tools:
            fn = tool['function']
            lines.append(f'- {fn['name']}: {fn.get('description', '')} | parameters: {_lxdump(fn.get('parameters') or {})}')
        prompt = BRIEF + '\nTOOLS:\n' + '\n'.join(lines) + '\n\nREQUEST:\n' + self.request
        if self.view.get('opening') is not None:
            prompt += '\n\nOPENING NOTE FROM THE STORE:\n' + _lxdump(_lxclip(self.view.get('opening'), 1500))
        brief = self.ask_json(prompt, [LIGHT], 4000) or {}
        if not self.no_credit and (not _lxitems(brief.get('items')) or not isinstance(brief.get('roles'), dict) or (not brief['roles'].get('buy'))):
            brief = self.ask_json(prompt, [HEAVY, LIGHT], 2500) or brief
        elif not self.no_credit and self.lx_shared_shelf(brief):
            again = self.ask_json(prompt, [HEAVY], 2500) or {}
            if _lxitems(again.get('items')) and isinstance(again.get('roles'), dict) and again['roles'].get('buy'):
                brief = again
        while not brief and (not self.no_credit) and (self.calls < ALL_CALLS) and (self.clock() < BRIEF_BY):
            time.sleep(BRIEF_GAP)
            brief = self.ask_json(prompt, [LIGHT, HEAVY], 2500) or {}
        if brief:
            self.waited = 0
        self.brief = brief
        if isinstance(brief.get('roles'), dict):
            roles = brief.get('roles')
        else:
            roles = {}
        self.roles = {k: v for k, v in roles.items() if isinstance(v, str) and v in self.schemas}
        for key in ('buy_args', 'refuse_args'):
            if isinstance(brief.get(key), dict):
                pass
            else:
                brief[key] = {}
        buy, refuse = (self.roles.get('buy'), self.roles.get('refuse'))
        if buy and buy == refuse and (not brief['buy_args'] or not brief['refuse_args'] or brief['buy_args'] == brief['refuse_args']):
            ask = f'The store tool {buy} both checks out and ends without a purchase, depending on its arguments. Its schema: ' + _lxdump(self.schemas.get(buy)) + '\nReturn ONE JSON object and nothing else: {"buy_args": the fixed arguments that check out, "refuse_args": the fixed arguments that end without a purchase} (only the arguments that choose the mode).'
            fixed = self.ask_json(ask, [LIGHT, HEAVY], 1500) or {}
            if isinstance(fixed.get('buy_args'), dict) and isinstance(fixed.get('refuse_args'), dict) and (fixed['buy_args'] != fixed['refuse_args']):
                brief['buy_args'], brief['refuse_args'] = (fixed['buy_args'], fixed['refuse_args'])
        for entry in _lxitems(brief.get('items')):
            if not isinstance(entry, dict):
                continue
            quantity = _lxcount(entry.get('quantity'))
            if quantity and quantity > 0:
                count = quantity
            else:
                count = 1
            _lx_acc_11 = []
            for m in _lxitems(entry.get('musts')):
                if m:
                    _lx_acc_11.append(str(m))
            musts = _lx_acc_11
            self.items.append(Item(str(entry.get('name') or 'the product'), str(entry.get('shelf') or ''), count, musts))
        for item in self.items:
            item.qty = self.lx_quoted_count(item)
        merged: list[Item] = []
        became: dict[int, int] = {}
        for old, item in enumerate(self.items, 1):
            twin = next((m for m in merged if item.shelf.strip() and m.qty == item.qty and (_lxwords(m.shelf) == _lxwords(item.shelf)) and (not any((_lxwords(a.split(':')[0]) == _lxwords(b.split(':')[0]) and _lxwords(a.partition(':')[2]) != _lxwords(b.partition(':')[2]) for a in m.musts for b in item.musts)))), None)
            if twin is None:
                merged.append(item)
                became[old] = len(merged)
            else:
                became[old] = merged.index(twin) + 1
                twin.musts += [m for m in item.musts if m not in twin.musts]
                self.trace.append({'kind': 'items_merged', 'into': twin.name, 'dropped': item.name})
        self.items = merged
        if not self.items:
            self.items = [Item('the requested product', '', 1, [])]
        for pair in _lxitems(brief.get('fits')):
            if isinstance(pair, dict):
                part, main = (became.get(_lxcount(pair.get('item')) or 0), became.get(_lxcount(pair.get('with')) or 0))
                if part and main and (part != main) and (1 <= part <= len(self.items)) and (1 <= main <= len(self.items)) and ((part, main) not in self.bound):
                    self.bound.append((part, main))
        for chain_need in _lxitems(brief.get('lookups')):
            text = str(chain_need).strip()
            if re.search('\\b(?:picked|chosen|you (?:pick|choose|buy|order))\\b', text, re.I):
                self.trace.append({'kind': 'own_pick_condition', 'need': text[:120]})
                continue
            if any((text in item.musts for item in self.items)):
                pass
            else:
                key = _lxwords(text.split(':')[0])
                text = next((m for item in self.items for m in item.musts if _lxwords(m.split(':')[0]) == key), text)
            number = next((n for n, item in enumerate(self.items, 1) if text in item.musts), 1)
            if text and (number, text) not in self.refs:
                self.refs.append((number, text))
        self.lx_unmix()
        self.lx_drop_described()
        self.likeness_musts()
        self.read_conditions()
        budget = brief.get('budget')
        if isinstance(budget, str) and re.fullmatch('\\s*\\d+(\\.\\d+)?\\s*', budget):
            budget = float(budget)
        if isinstance(budget, (int, float)) and (not isinstance(budget, bool)) and (budget > 0):
            self.budget = budget
        limit = _lxcount(brief.get('messages'))
        if limit is not None and limit >= 0:
            self.msg_limit = limit
        elif self.roles.get('ask'):
            self.msg_limit = 3
        steps = _lxcount(brief.get('steps'))
        if steps is not None and 10 <= steps < self.max_steps:
            self.max_steps = steps
        for entry in _lxitems(brief.get('process')):
            if isinstance(entry, dict) and str(entry.get('step') or '').strip():
                when = str(entry.get('when') or '').strip().lower()
                self.process.append({'step': str(entry['step']).strip(), 'when': when if when in ('choose', 'order', 'end') else 'order', 'messages': max(0, _lxcount(entry.get('messages')) or 0), 'okay': entry.get('okay') is True})
        if self.roles.get('ask'):
            _lx_acc_17 = []
            for p in self.process:
                if p['when'] in ('order', 'end') and p['messages']:
                    _lx_acc_17.append(p['messages'])
            talk = _lx_acc_17
            if talk and self.msg_limit > SCARCE_MESSAGES:
                self.reserve = min(max(talk), self.msg_limit)
            else:
                self.reserve = 0

    def lx_quoted_count(self, item: Item) -> int:
        _lx_stamp_70 = 70 | 3
        if item.qty <= 1:
            return item.qty
        bare = lambda text: re.sub('[^a-z0-9 ]', ' ', text.lower())
        _lx_set_18 = set()
        for w in _lxroots(bare(item.name + ' ' + (item.shelf or ''))):
            if len(w) >= 3:
                _lx_set_18.add(w)
        own = _lx_set_18
        _lx_acc_19 = []
        for o in self.items:
            if o is not item:
                _lx_acc_19.append({w for w in _lxroots(bare(o.name + ' ' + (o.shelf or ''))) if len(w) >= 3})
        names = _lx_acc_19
        names = [own] + [n for n in names if n != own]
        mine = 0
        text = ' '.join(self.request.lower().split())
        for found in re.finditer('(?<![\\d.,])(\\d+)\\s*(?:x|×)?\\s+(?=([a-z][^.;:!?]{0,80}))', text):
            seq = re.findall('[a-z]+', found.group(2))[:8]
            if seq[1:2] == ['of']:
                seq = seq[2:]
            else:
                seq = seq
            seq = [w for w in seq if w not in ('of', 'the')][:6]
            lead = _lxroots(' '.join([w for w in seq if len(w) >= 3][:1]))
            said = _lxroots(' '.join(seq))
            if not lead & names[mine] or not 1 <= int(found.group(1)) <= 99:
                continue
            whose = max(range(len(names)), key=lambda n: (len(said & names[n]) / max(1, len(names[n])), len(said & names[n])))
            if whose == mine:
                return int(found.group(1))
        self.trace.append({'kind': 'count_unwritten', 'item': item.name, 'was': item.qty})
        return 1

    @staticmethod
    def lx_shared_shelf(brief: dict[str, Any]) -> bool:
        _lx_stamp_71 = 71 | 3
        _lx_acc_20 = []
        for e in _lxitems(brief.get('items')):
            if isinstance(e, dict):
                _lx_acc_20.append(_lxwords(str(e.get('shelf') or '')))
        shelves = _lx_acc_20
        _lx_acc_21 = []
        for s in shelves:
            if s:
                _lx_acc_21.append(s)
        shelves = _lx_acc_21
        return len(shelves) != len(set(shelves))

    def lx_unmix(self) -> None:
        for number, item in enumerate(self.items, 1):
            pointers = [need for n, need in self.refs if n == number and need in item.musts]
            _lx_acc_12 = []
            for m in item.musts:
                if m not in pointers:
                    _lx_acc_12.append(m)
            rest = _lx_acc_12
            if not pointers or not rest:
                continue
            prompt = UNMIX + '\n\nREQUEST:\n' + self.request + f'\n\nPRODUCT: {item.name}\nREQUIREMENTS POINTING AT ANOTHER LISTING:\n' + '\n'.join(pointers) + '\nOTHER REQUIREMENTS:\n' + '\n'.join(rest)
            got = self.ask_json(prompt, [HEAVY, LIGHT], 1500) or {}
            _lx_acc_22 = []
            for m in rest:
                if m in [str(x).strip() for x in _lxitems(got.get('describe_other'))]:
                    _lx_acc_22.append(m)
            moved = _lx_acc_22
            if not moved:
                continue
            item.musts = [m for m in item.musts if m not in moved]
            joined = pointers[0] + ' (that listing: ' + '; '.join(moved) + ')'
            item.musts = [joined if m == pointers[0] else m for m in item.musts]
            self.refs = [(n, joined if (n, need) == (number, pointers[0]) else need) for n, need in self.refs]
            self.trace.append({'kind': 'unmix', 'item': number, 'moved': moved})

    def likeness_musts(self) -> None:
        _lx_stamp_11 = 11 | 3
        low = self.request.lower()
        spans = []
        for hit in re.finditer('\\blike\\s+(?:a|an|the|some)\\b[^.,;:!?]*', low):
            before = low[max(0, hit.start() - 30):hit.start()]
            if re.search("(?:\\b(?:i|we|you|they|he|she|would|should|could|might|do|did|does|to)|'d|n't)\\s+(?:\\w+\\s+)?$", before):
                pass
            else:
                spans.append(hit.span())
        if not spans:
            return
        pointers = {need for _, need in self.refs}

        def likeness_only(option: str) -> bool:
            _lx_stamp_61 = 61 | 3
            places = [m.start() for w in re.findall('[0-9a-z]{3,}', option.lower()) for m in re.finditer('\\b' + re.escape(w) + '\\b', low)]
            return bool(places) and all((any((a <= p < b for a, b in spans)) for p in places))
        for item in self.items:
            kept = []
            for must in item.musts:
                prop, _, value = must.partition(':')
                options = [o.strip() for o in re.split('\\s*,\\s*|\\s+or\\s+', value) if o.strip()]
                _lx_acc_13 = []
                for o in options:
                    if not likeness_only(o):
                        _lx_acc_13.append(o)
                left = _lx_acc_13
                if must in pointers or not options or len(left) == len(options):
                    kept.append(must)
                elif left:
                    kept.append(f'{prop.strip()}: ' + ', '.join(left))
                    self.trace.append({'kind': 'likeness_option', 'was': must, 'now': kept[-1]})
                else:
                    self.trace.append({'kind': 'likeness_must', 'dropped': must})
            item.musts = kept

    def lx_drop_described(self) -> None:
        for number, item in enumerate(self.items, 1):
            pointers = [need for n, need in self.refs if n == number and need in item.musts]
            _lx_acc_14 = []
            for p in pointers:
                _lx_acc_14.append(_lxvalue_words(p.partition(':')[2]))
            said = _lx_acc_14
            moved = []
            for must in item.musts:
                prop, value = (_lxvalue_words(must.partition(':')[0]), _lxvalue_words(must.partition(':')[2]))
                if must not in pointers and prop and value and any((prop | value <= s for s in said)):
                    moved.append(must)
            if moved:
                item.musts = [m for m in item.musts if m not in moved]
                self.trace.append({'kind': 'described_other', 'item': number, 'moved': moved})

    def described(self, number: int, need: str) -> bool:
        _lx_stamp_72 = 72 | 3
        if need in [m for _, m in self.refs] or need in [str(x) for x in _lxitems(self.brief.get('lookups'))]:
            return False
        prop, _, value = need.partition(':')
        short = len(re.findall('[a-z0-9]+', value.lower())) < 4
        if not prop.strip() or (short and (re.search('\\d', value) or not _lxvalue_words(value) or len(self.item_ids(number)) < SEEN_FOR_SHORT)):
            return False
        if short:
            if any((self.lx_value_seen(number, w) for w in _lxvalue_words(value))) or re.search('\\b(?:listing|page|shown|other than|unlike|same as)\\b', value, re.I):
                return False
            carriers, read = self.property_carriers(number, prop)
            return read >= 3 and carriers * 3 < read
        if any((self.lx_value_seen(number, o) for o in re.split('\\s*,\\s*|\\s+or\\s+', value) if _lxvalue_words(o))):
            return False
        if re.search('\\b(?:listing|page|shown|other than|unlike|same as)\\b', value, re.I):
            return False
        item = self.items[number - 1]
        if any(({w for w in _stem(other.name) if len(w) >= 4} & _stem(value) for other in self.items if other is not item)):
            return False
        cat_key = self.lx_category_key()
        keys: set[str] = set()
        read = 0
        for record in self.full.values():
            if cat_key and (not self.owns(item, str(record.get(cat_key) or ''))):
                continue
            block = _lxfact_block(record) or {}
            if block:
                read += 1
                keys |= {_lxwords(k) for k in block}
        return read >= 3 and (not any((_stem(k) & _stem(prop) for k in keys)))

    def task_ledger(self) -> str:
        _lx_stamp_73 = 73 | 3
        parts = []
        many = len(self.items) > 1
        for number, item in enumerate(self.items, 1):
            _lx_acc_24 = []
            for m in item.musts + item.told:
                if m not in item.dropped:
                    _lx_acc_24.append(m)
            live = _lx_acc_24
            _lx_acc_25 = []
            for m in live:
                if self.described(number, m):
                    _lx_acc_25.append(m)
            told = _lx_acc_25
            needs = [m + (f' (the page it points at gives: {self.ref_values[m]})' if m in self.ref_values else '') for m in live if m not in told]
            if many:
                head = f'item {number}: {item.name}'
            else:
                head = f'item: {item.name}'
            if item.shelf:
                head += f' (store label: {item.shelf})'
            head += f', quantity {item.qty}'
            text = head + '; requirements: ' + ('; '.join(needs) if needs else 'none beyond the kind of product')
            if told:
                text += "; described in the customer's words, which no listing attribute states (decides nothing): " + '; '.join(told)
            if item.dropped:
                text += '; dropped by the customer, so any value of these now fits: ' + '; '.join(item.dropped)
            parts.append(text)
        brief = self.brief
        if self.budget is not None:
            if brief.get('budget_scope') == 'each':
                scope = 'for each item'
            else:
                scope = 'in total'
            parts.append(f'budget: at most {self.budget} {brief.get('budget_unit') or ''} {scope}'.replace('  ', ' '))
        pick = brief.get('pick')
        if pick == 'cheapest':
            parts.append('pick: the cheapest listing that fits (lowest price)')
        elif pick in ('most', 'least'):
            parts.append(f'pick: the {pick} {brief.get('pick_measure') or ''} among fitting listings'.replace('  ', ' '))
        else:
            parts.append('pick: any listing that fits everything')
        if brief.get('in_stock_only', True) is not False:
            parts.append('in stock only')
        for wish in _lxitems(brief.get('wishes')):
            parts.append(f'wish (tie-breaker only): {wish}')
        for rule in _lxitems(brief.get('rules')):
            parts.append(f'rule from the request: {rule}')
        engine = self.lx_engine_text()
        if engine:
            parts.append(engine)
        if brief.get('quiet_decline') is True:
            parts.append('if nothing fits: end without naming or suggesting any listing')
        for entry in self.process:
            when = {'choose': 'before choosing', 'order': 'at the order (Cairn does it when you check out)', 'end': 'at an ending without a purchase (Cairn does it then)'}[entry['when']]
            parts.append(f'step the request asks for, {when}: {entry['step']}')
        facts = self.lx_facts_tool()
        if facts and (self.facts_from.get(facts) is True or self.roles.get('offer')):
            bare = sorted((t for t in self.lx_page_tools() | {self.roles.get('offer') or ''} if t and self.facts_from.get(t) is False))
            pages = sorted((t for t in self.lx_page_tools() if t != facts))
            parts.append(f'listing attributes come from {facts}' + (f'; {', '.join(bare)} show none' if bare else '') + (f"; a listing's page (what a chain of pages or a page check means) is shown by {' or '.join(pages)}" if pages else ''))
        return '\n'.join(('- ' + p for p in parts))

    def step_banner(self) -> str:
        _lx_stamp_74 = 74 | 3
        left = self.left()
        text = f'[Cairn] step {self.step} of {self.max_steps} used, {left} left.'
        if left <= self.tail() + 1:
            text += ' FINAL STEPS: check out now when the cart holds a line for each item; end without a purchase only when your search showed that an item has no fitting listing (running out of steps does not show that).'
        elif left <= 6 or (left <= len(self.items) + EVENT_ROOM and self.buys == 0):
            text += ' Few steps left: set the cart to the chosen lines and check out now.'
        elif self.buys == 0 and left <= 12:
            text += ' Steps are running low: lock in your picks, fill the cart and check out within the next few steps.'
        elif self.buys == 0 and (not self.cart_touched) and (self.step >= self.max_steps // 2):
            text += " Half the steps are used and the cart is empty: cart each item's fitting listing now (the store may still sell one out)."
        if self.clock() >= WIND_DOWN and left > self.tail() + 1:
            text += ' TIME IS NEARLY UP: set the cart to the chosen lines and check out within the next two turns; an episode that runs out of time earns nothing.'
        live = {need for _, need in self.needs_now()}
        lookups = [need for _, need in self.refs if need in live and need not in self.ref_values]
        if lookups and self.buys == 0:
            text += '\n[resolve first: open the listing each of these points at, and every listing its page refers to; the last page gives the value] ' + ' | '.join(lookups[:3])
        if self.leads:
            text += '\n[review candidates] ' + ', '.join(self.leads)
        if self.bound and self.buys == 0:
            plan = self.lx_fit_plan()
        else:
            plan = ''
        if plan:
            text += '\n' + plan
        if self.notes:
            text += '\n[changes so far] ' + ' | '.join(self.notes[-4:])
        unread = self.lx_unread_line()
        if unread:
            text += '\n' + unread
        text += '\n[ledger]\n' + self.task_ledger()
        return text

    def lx_ident(self, node: Any, in_list: bool=False, depth: int=0) -> str | None:
        _lx_stamp_75 = 75 | 3
        if not isinstance(node, dict) or len(node) < 3:
            return None
        if self.id_key and _lxid_like(node.get(self.id_key), True):
            return node[self.id_key].strip()
        nested = any((isinstance(v, dict) for v in node.values()))
        if in_list or depth == 0 or nested:
            pass
        else:
            return None
        found = _lxlearn_id([node])
        if found and ('id' in str(found).lower() or node[found].strip() in self.rows):
            return node[found].strip()
        return None

    def lx_learn_rows(self, node: list[Any]) -> bool:
        _lx_stamp_76 = 76 | 3
        _lx_acc_16 = []
        for n in node:
            if isinstance(n, dict) and len(n) >= 3:
                _lx_acc_16.append(n)
        rows = _lx_acc_16
        if not rows or len(rows) < len(node) / 2:
            return False
        if self.id_key and all((_lxid_like(r.get(self.id_key), True) for r in rows)):
            return True
        found = _lxlearn_id(rows)
        if found:
            self.id_key = found
            return True
        return False

    def ingest_opening(self, observation: Any) -> None:
        _lx_stamp_12 = 12 | 3

        def walk(node: Any, depth: int, in_list: bool=False) -> None:
            _lx_stamp_358 = 358 | 3
            if depth > 6:
                return
            if isinstance(node, dict):
                lx_ident = self.lx_ident(node, in_list, depth)
                if lx_ident:
                    if lx_ident not in self.rows:
                        self.seen_order.append(lx_ident)
                        self.rows[lx_ident] = {}
                    old = self.rows[lx_ident]
                    if any((old.get(k) is True and v is False for k, v in node.items())):
                        self.unavailable.add(lx_ident)
                    elif any((old.get(k) is False and v is True for k, v in node.items())):
                        self.unavailable.discard(lx_ident)
                    self.rows[lx_ident].update(node)
                    if _lxfact_block(node):
                        self.full[lx_ident] = dict(self.rows[lx_ident])
                    elif lx_ident in self.full:
                        self.full[lx_ident].update(node)
                    return
                for value in node.values():
                    walk(value, depth + 1)
            elif isinstance(node, list):
                rows = self.lx_learn_rows(node)
                for value in node:
                    walk(value, depth + 1, rows)
        walk(observation, 0)

    def lx_labels(self) -> set[str]:
        _lx_stamp_77 = 77 | 3
        found: set[str] = set()

        def walk(schema: Any, depth: int) -> None:
            _lx_stamp_359 = 359 | 3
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

    def lx_category_key(self) -> str | None:
        _lx_stamp_78 = 78 | 3
        counts: dict[str, set[str]] = {}
        present: dict[str, int] = {}
        for row in self.rows.values():
            for key, value in row.items():
                if isinstance(value, str) and 0 < len(value) <= 40 and (not re.search('\\d{3}', value)):
                    counts.setdefault(key, set()).add(value)
                    present[key] = present.get(key, 0) + 1
        total = max(1, len(self.rows))
        lx_known = self.lx_labels()
        best = None
        for key, values in counts.items():
            if present[key] < 0.8 * total or len(values) > 40:
                continue
            listed = sum((1 for v in values if v.strip().lower() in lx_known)) / len(values)
            mean = sum((len(v) for v in values)) / len(values)
            lx_score = (-listed, len(values), -present[key], -mean)
            if best is None or lx_score < best[0]:
                best = (lx_score, key)
        return best[1] if best else None

    def lx_key_table(self) -> list[tuple[str, str, int, list[str]]]:
        _lx_stamp_79 = 79 | 3
        cat_key = self.lx_category_key()
        groups: dict[str, dict[str, Any]] = {}
        self.key_spread: dict[tuple[str, str], tuple[int, int]] = {}
        for lx_ident in self.seen_order:
            record = self.full.get(lx_ident)
            if not record:
                continue
            block = _lxfact_block(record) or {}
            if cat_key:
                label = str(record.get(cat_key) or 'listings')
            else:
                label = 'listings'
            group = groups.setdefault(label, {'n': 0, 'keys': {}})
            group['n'] += 1
            done: set[str] = set()
            for key, value in block.items():
                name = _lxwords(key)
                if not name or name in done:
                    continue
                done.add(name)
                slot = group['keys'].setdefault(name, {'n': 0, 'values': [], 'per': {}, 'plain': {}})
                slot['n'] += 1
                text = str(value).strip().lower()
                slot['per'][lx_ident] = text
                slot['plain'][lx_ident] = _FIRST_SPELLING.get(str(value).strip(), text).strip().lower()
                if text not in slot['values']:
                    slot['values'].append(text)
        _lx_acc_26 = []
        for item in self.items:
            _lx_acc_26.append((_lxwords(item.shelf or ''), _lxwords(item.name), {w for w in _stem(item.shelf or '') | _stem(item.name) if len(w) >= 4}))
        wanted = _lx_acc_26
        _lx_set_27 = set()
        for label in groups:
            if any((_lxwords(label) in (shelf, name) or {w for w in _stem(label) if len(w) >= 4} & long for shelf, name, long in wanted)) or self.lx_owner_of(label):
                _lx_set_27.add(label)
        matched = _lx_set_27
        if matched:
            groups = {label: group for label, group in groups.items() if label in matched}
        table = []
        for label, group in sorted(groups.items(), key=lambda kv: -kv[1]['n']):
            kept: list[tuple[str, dict[str, Any]]] = []
            for name, slot in sorted(group['keys'].items(), key=lambda kv: (-kv[1]['n'], len(kv[0]))):
                values = list(slot['plain'].values())
                if values:
                    pass
                else:
                    continue
                mean = sum((len(v) for v in values)) / len(values)
                if mean > 40 or sum((1 for v in values if ' / ' in v)) * 2 >= len(values):
                    continue
                recur = sum((len(set(re.findall('[a-z]{3,}', v)) & set(re.findall('[a-z]{3,}', ' '.join((o for o in values if o is not v))))) > 0 for v in values))
                if len(values) >= 4 and len(set(values)) == len(values) and (mean > 12) and (recur * 2 < len(values)):
                    continue
                twin = next((spec for other, spec in kept if self.lx_twins(other, spec, name, slot)), None)
                if twin is not None:
                    for lx_ident, text in slot['per'].items():
                        twin['per'].setdefault(lx_ident, text)
                        twin['plain'].setdefault(lx_ident, slot['plain'][lx_ident])
                        if text not in twin['values']:
                            twin['values'].append(text)
                    twin['n'] = len(twin['per'])
                    continue
                kept.append((name, slot))
            kept.sort(key=lambda kv: -kv[1]['n'])
            for name, slot in kept[:TABLE_KEYS]:
                table.append((label, name, slot['n'], [v[:40] for v in slot['values'][:4]]))
                self.key_spread[label, name] = (group['n'], len(set(slot['plain'].values())))
        return table

    def not_stated(self, label: str, name: str, values: list[str]) -> str:
        _lx_stamp_80 = 80 | 3
        number = self.lx_owner_of(label)
        if not number:
            return ''
        for must in self.items[number - 1].musts:
            prop, _, value = must.partition(':')
            if re.search('\\b(?:not|no|other than|unlike|at most|at least|under|over|below|above|less|more|between|within|up to|or)\\b', value, re.I):
                continue
            words = set(re.findall('[0-9a-z]{3,}', value.lower()))
            shown = set(re.findall('[0-9a-z]{3,}', ' '.join(values).lower()))
            if prop.strip() and _lxwords(prop) != name and _stem(prop) & _stem(name) and words and (not words <= shown):
                return f' [not the stated {prop.strip()}: another property]'
        return ''

    @staticmethod
    def lx_twins(name: str, spec: dict[str, Any], other: str, slot: dict[str, Any]) -> bool:
        _lx_stamp_13 = 13 | 3
        a, b = (set(name.split()), set(other.split()))
        if not a or not b or (not a & b):
            return False

        def lx_agree(x: str, y: str) -> bool:
            _lx_stamp_360 = 360 | 3
            wx, wy = (re.findall('[a-z0-9]+', x.lower()), re.findall('[a-z0-9]+', y.lower()))
            short, long = (wx, wy) if len(wx) <= len(wy) else (wy, wx)
            return x == y or (bool(short) and set(short) <= set(long) and (len(long) <= 2 * len(short) + 2))
        _lx_acc_28 = []
        for i in spec['plain']:
            if i in slot['plain'] and spec['plain'][i].strip() and slot['plain'][i].strip():
                _lx_acc_28.append(i)
        both = _lx_acc_28
        same = sum((1 for i in both if lx_agree(spec['plain'][i], slot['plain'][i])))
        if a <= b or b <= a:
            pass
        else:
            return len(both) >= 2 and same == len(both)
        if both:
            return same * 2 > len(both)
        return bool((set(spec['values']) & set(slot['values'])) - {''})

    def lx_item_groups(self) -> list[list[str]]:
        _lx_stamp_81 = 81 | 3
        cat_key = self.lx_category_key()
        groups: dict[str, list[str]] = {}
        for lx_ident in self.seen_order:
            if cat_key:
                label = str(self.rows[lx_ident].get(cat_key) or '')
            else:
                label = ''
            groups.setdefault(label, []).append(lx_ident)
        _lx_acc_19 = []
        for item in self.items:
            _lx_acc_19.append((_lxwords(item.shelf or ''), _lxwords(item.name), {w for w in _stem(item.shelf or '') | _stem(item.name) if len(w) >= 4}))
        wanted = _lx_acc_19
        matched = [ids for label, ids in groups.items() if any((_lxwords(label) in (shelf, name) or {w for w in _stem(label) if len(w) >= 4} & long for shelf, name, long in wanted)) or self.lx_owner_of(label)]
        pool = matched or list(groups.values())
        return sorted(pool, key=lambda ids: -len(ids))[:max(1, len(self.items))]

    def lx_single_target(self, tool: str | None) -> str | None:
        _lx_stamp_82 = 82 | 3
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _lxkinds(v) and ('enum' not in v)]
        target = next((k for k in schema.get('required') or [] if k in texts), None) or (texts[0] if len(texts) == 1 else None)
        if not tool or not target or any((k != target for k in schema.get('required') or [])):
            return None
        return target

    def price_of(self, lx_ident: str) -> float | None:
        _lx_stamp_83 = 83 | 3
        if self.price_key:
            value = (self.rows.get(lx_ident) or {}).get(self.price_key)
        else:
            value = None
        if isinstance(value, dict):
            value = next((v for v in value.values() if isinstance(v, (int, float)) and (not isinstance(v, bool))), None)
        if isinstance(value, str):
            figure = re.fullmatch('\\s*[^\\d\\s]{0,3}\\s?(\\d[\\d,]*(?:\\.\\d+)?)\\s*[A-Za-z]{0,6}\\.?\\s*', value)
            if figure:
                value = float(figure.group(1).replace(',', ''))
            else:
                value = None
        return float(value) if isinstance(value, (int, float)) and (not isinstance(value, bool)) else None

    def buyable(self, lx_ident: str) -> bool:
        _lx_stamp_14 = 14 | 3
        if self.sold_out(lx_ident):
            return False
        if self.stock_key:
            value = (self.rows.get(lx_ident) or {}).get(self.stock_key)
        else:
            value = None
        if isinstance(value, str) and re.search(STOCK_OUT, value.strip(), re.I):
            return False
        return not (value is False or (isinstance(value, (int, float)) and (not isinstance(value, bool)) and (value <= 0)))

    def lx_records_in(self, observation: Any) -> list[tuple[str, dict[str, Any]]]:
        _lx_stamp_84 = 84 | 3
        if isinstance(observation, dict):
            lx_ident = self.lx_ident(observation)
            if lx_ident:
                return [(lx_ident, observation)]
            found: list[tuple[str, dict[str, Any]]] = []
            for value in observation.values():
                if isinstance(value, list):
                    found += [(i, r) for r in value if isinstance(r, dict) for i in [self.lx_ident(r, True)] if i]
                elif isinstance(value, dict):
                    inner = self.lx_ident(value, False, 1)
                    found += [(inner, value)] if inner else [(i, r) for v in value.values() if isinstance(v, list) for r in v if isinstance(r, dict) for i in [self.lx_ident(r, True)] if i]
            return found
        if isinstance(observation, list):
            return [(i, r) for r in observation if isinstance(r, dict) for i in [self.lx_ident(r, True)] if i]
        return []

    def lx_note_view(self, name: str, observation: Any) -> None:
        for lx_ident, record in self.lx_records_in(observation):
            keys = set(record)
            self.tool_keys.setdefault(name, set()).update(keys)
            version, have = self.view_keys.get(lx_ident, (-1, set()))
            self.view_keys[lx_ident] = (self.version, (have if version == self.version else set()) | keys)

    def lx_shown_already(self, name: str, lx_ident: str) -> bool:
        _lx_stamp_85 = 85 | 3
        version, have = self.view_keys.get(lx_ident, (-1, set()))
        keys = self.tool_keys.get(name)
        return bool(keys) and version == self.version and (keys <= have) and (lx_ident not in self.gone)

    def lx_read_shape(self, name: str, observation: Any) -> dict[str, Any] | None:
        _lx_stamp_86 = 86 | 3
        if name in self.shapes:
            return self.shapes[name]
        if not isinstance(observation, dict):
            return None
        lists = [k for k, v in observation.items() if isinstance(v, list) and len(v) >= 2 and all((isinstance(r, dict) for r in v))]
        if not lists:
            return None
        self.shapes[name] = None
        sample = {k: v[:3] if k in lists else v for k, v in observation.items()}
        prompt = SHAPE + '\n\nTOOL: ' + name + ' | parameters: ' + _lxdump(self.schemas.get(name) or {}) + '\n\nRESULT (first rows only):\n' + _lxdump(_lxclip(sample, 120))[:4000]
        got = self.ask_json(prompt, [LIGHT, HEAVY], 2500) or {}
        if got.get('rows') in lists:
            rows = got.get('rows')
        else:
            rows = None
        if rows:
            pass
        else:
            return None
        first = observation[rows][0]
        props = (self.schemas.get(name) or {}).get('properties') or {}

        def lx_named(key: Any, where: dict[str, Any]) -> str | None:
            return key if isinstance(key, str) and key in where else None
        shape = {'rows': rows, 'count': lx_named(got.get('count'), observation), 'next': lx_named(got.get('next'), observation), 'next_arg': lx_named(got.get('next_arg'), props), 'price': lx_named(got.get('price'), first), 'stock': lx_named(got.get('stock'), first)}
        if shape['count'] and (isinstance(observation[shape['count']], bool) or not isinstance(observation[shape['count']], int)):
            shape['count'] = None
        self.shapes[name] = shape
        self.price_key = self.price_key or shape['price']
        self.stock_key = self.stock_key or shape['stock']
        self.trace.append({'kind': 'shape', 'tool': name, 'shape': shape})
        return shape

    def lx_paging(self, name: str, observation: Any) -> tuple[int, int, str, Any] | None:
        _lx_stamp_87 = 87 | 3
        shape = self.lx_read_shape(name, observation)
        if not shape or not shape['count'] or (not shape['next']) or (not shape['next_arg']) or (not isinstance(observation, dict)):
            return None
        rows, count, value = (observation.get(shape['rows']), observation.get(shape['count']), observation.get(shape['next']))
        if not isinstance(rows, list) or not rows or isinstance(count, bool) or (not isinstance(count, int)):
            return None
        if value is not None and (isinstance(value, bool) or not isinstance(value, (str, int))):
            return None
        return (count, len(rows), shape['next_arg'], value)

    def lx_price_sorted(self, observation: Any) -> bool:
        _lx_stamp_88 = 88 | 3
        prices = [self.price_of(i) for i, _ in self.lx_records_in(observation)]
        return len(prices) >= 3 and None not in prices and all((a <= b for a, b in zip(prices, prices[1:])))

    @_lxsoft(None)
    def remember_engine(self, name: str, args: dict[str, Any], seen: Any) -> None:
        _lx_stamp_89 = 89 | 3
        if name == self.roles.get('search'):
            plan = self.build_value_template()
        else:
            plan = None
        if not plan or plan[0] != name or (not isinstance(seen, dict)):
            return
        field = plan[2]
        if _lxfailed(seen) or seen.get('error'):
            said = _lxdump(seen).lower()
            if re.search('maxim|exceed|above', said):
                for key, value in args.items():
                    if key != field and isinstance(value, int) and (not isinstance(value, bool)) and (value > 0):
                        if self.page_style == 'page':
                            top = (value - 1) * self.per_page
                        else:
                            top = value
                        if top > 0:
                            if self.window is None:
                                self.window = top
                            else:
                                self.window = min(self.window, top)
            return
        shape = self.lx_read_shape(name, seen)
        if shape and shape.get('count'):
            count = seen.get(shape['count'])
        else:
            count = None
        page = self.lx_paging(name, seen)
        if page:
            count, shown, param, value = page
            given = args.get(param)
            if isinstance(given, int) and (not isinstance(given, bool)):
                start = given
            else:
                start = None
            if value is not None and shown:
                self.per_page = max(self.per_page, shown)
                if isinstance(value, bool) or not isinstance(value, int):
                    self.page_style = self.page_style or 'token'
                elif value == (start or 0) + shown:
                    self.page_style = 'offset'
                elif value == (start or 1) + 1:
                    self.page_style = 'page'
            spec = ((self.schemas.get(name) or {}).get('properties') or {}).get(param)
            if isinstance(spec, dict):
                top = spec.get('maximum')
            else:
                top = None
            if isinstance(top, int) and (not isinstance(top, bool)) and self.per_page and (self.page_style in ('offset', 'page')):
                if isinstance(spec.get('minimum'), int):
                    low = spec.get('minimum')
                else:
                    low = 1
                if self.page_style == 'offset':
                    reach = top + self.per_page
                else:
                    reach = (top - low + 1) * self.per_page
                self.window = reach if self.window is None else min(self.window, reach)
            if value is None and start is not None and (self.page_style == 'offset') and (0 < start + shown < count):
                if self.window is None:
                    self.window = start + shown
                else:
                    self.window = min(self.window, start + shown)
        text = args.get(field)
        if not isinstance(text, str) or isinstance(count, bool) or (not isinstance(count, int)):
            return
        order = tuple(dict.fromkeys(re.findall('[a-z0-9]+', text.lower())))
        words = frozenset(order)
        if not words or words in self.word_counts:
            return
        for other, lx_known in list(self.word_counts.items()):
            if other < words:
                low, high, head = (lx_known, count, set(order[:3]))
            elif words < other:
                low, high, head = (count, lx_known, set(self.word_order.get(other, ())[:3]))
            else:
                continue
            if low != high and (other if other < words else words) <= head:
                self.engine_votes[0 if high > low else 1] += 1
        self.word_counts[words] = count
        self.word_order[words] = order

    def log_result_hits(self, name: str, args: dict[str, Any], seen: Any) -> None:
        _lx_stamp_90 = 90 | 3
        if name == self.roles.get('search'):
            plan = self.build_value_template()
        else:
            plan = None
        if not plan or plan[0] != name or (not isinstance(seen, (dict, list))) or _lxfailed(seen):
            return
        text = args.get(plan[2])
        ids = [lx_ident for lx_ident, _ in self.lx_records_in(seen)]
        if isinstance(text, str) and text.strip() and (not ids) and isinstance(seen, dict) and (not seen.get('error')):
            self.lx_frame_cut(text)
        if isinstance(text, str) and text.strip() and ids:
            self.hit_log = (self.hit_log + [(_lxvalue_words(text), ids)])[-HIT_LOG:]
        if isinstance(text, str) and (not (isinstance(seen, dict) and seen.get('error'))):
            for family in {_lxcode_family(w) for w in text.split()} - {''}:
                self.code_seen[family] = self.code_seen.get(family, False) or bool(ids)

    def strip_code_args(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        _lx_stamp_91 = 91 | 3
        if name == self.roles.get('search'):
            plan = self.build_value_template()
        else:
            plan = None
        if not plan or plan[0] != name or (not isinstance(args.get(plan[2]), str)) or (not self.code_seen):
            return args
        text = args[plan[2]]
        dead = lambda w: self.code_seen.get(_lxcode_family(w)) is False
        if not any((dead(w) for w in text.split())):
            return args
        _lx_acc_21 = []
        for w in text.split():
            if not dead(w) and (not self.lx_code_framed(w)):
                _lx_acc_21.append(w)
        kept = _lx_acc_21
        if not kept:
            return args
        self.trace.append({'kind': 'code_free', 'from': text[:80], 'to': ' '.join(kept)[:80]})
        return {**args, plan[2]: ' '.join(kept)}

    def lx_code_framed(self, word: str) -> bool:
        _lx_stamp_92 = 92 | 3
        mine = word.lower().strip(',.;:()')
        if not mine or mine in {w for item in self.items for w in _lxwords(item.name + ' ' + (item.shelf or '')).split()}:
            return False
        values = [m.partition(':')[2] for item in self.items for m in item.musts + item.told]
        return any((mine in {w.lower().strip(',.;:()') for w in value.split()} for value in values if any((self.code_seen.get(_lxcode_family(w)) is False for w in value.split()))))

    def unread_hits(self, number: int) -> list[str]:
        _lx_stamp_93 = 93 | 3
        if self.lx_engine_or() is True or not 1 <= number <= len(self.items):
            return []
        item = self.items[number - 1]
        own = _lxvalue_words(item.name) | _lxvalue_words(item.shelf or '')
        wants = []
        for n, need in self.needs_now():
            if n == number:
                pointed = self.resolved_ref_need(need)
            else:
                pointed = ''
            if n == number and pointed != '':
                words = _lxvalue_words((pointed or need).partition(':')[2]) - own
                if words:
                    wants.append(words)
        if wants:
            mine = set(self.item_ids(number))
        else:
            mine = set()
        out: list[str] = []
        for words, ids in reversed(self.hit_log):
            if mine and any((words & want for want in wants)):
                out += [i for i in ids if i in mine and i not in self.full and (i not in out) and self.buyable(i) and (not self.sold_out(i))]
        if out and self.brief.get('pick') == 'cheapest':
            out.sort(key=lambda i: self.price_of(i) if self.price_of(i) is not None else float('inf'))
        return out

    def lx_read_unread(self) -> str:
        _lx_stamp_94 = 94 | 3
        if self.unread_holds >= UNREAD_HOLDS or not self.lx_category_key():
            return ''
        _lx_acc_29 = []
        for n in range(1, len(self.items) + 1):
            if not self.candidates(n):
                _lx_acc_29.append(n)
        lacking = _lx_acc_29
        _lx_map_22 = {}
        for n in lacking:
            _lx_map_22[n] = self.unread_hits(n)[:UNREAD_READS]
        picks = _lx_map_22
        wanted = [i for ids in picks.values() for i in ids]
        if not lacking or not all(picks.values()) or self.left() <= self.tail() + len(wanted) // max(1, self.lx_compare_room()) + 3:
            return ''
        self.unread_holds += 1
        before = len(self.full)
        self.fill_facts(wanted, self.tail() + 2)
        found = {n: self.candidates(n) for n in lacking}
        self.trace.append({'kind': 'unread_read', 'rows': wanted, 'opened': len(self.full) - before, 'found': {str(n): ids[:3] for n, ids in found.items()}})
        if all(found.values()):
            pass
        else:
            return ''
        listed = '; '.join((f'item {n} ({self.items[n - 1].name}): ' + ', '.join(ids[:3]) for n, ids in found.items()))
        return f'[Cairn] Before ending, Cairn read {len(self.full) - before} listing(s) that your searches for the required values had shown but nobody had opened. These meet every requirement in force on their own attributes: {listed}. Put the best of each in the cart at the requested quantity (respect the pick rule) and check out; end without a purchase only if each of them clearly breaks a requirement (say which).'

    def lx_unread_line(self) -> str:
        _lx_stamp_95 = 95 | 3
        if self.buys or self.left() <= self.tail() + 2:
            return ''
        _lx_set_23 = set()
        for i in self.cart_ids():
            _lx_set_23.add(self.item_of(i))
        held = _lx_set_23
        parts = []
        for n in range(1, len(self.items) + 1):
            if n not in held:
                ids = self.unread_hits(n)[:UNREAD_SHOWN]
            else:
                ids = []
            if ids:
                parts.append(f'item {n} ({self.items[n - 1].name}): ' + ', '.join(ids))
        return '[rows your searches for the required values showed, not read yet: read these before searching again] ' + ' | '.join(parts) if parts else ''

    def lx_query_words(self, text: Any) -> frozenset[str]:
        return frozenset(re.findall('[a-z0-9]+', str(text or '').lower()))

    def lx_engine_or(self) -> bool | None:
        _lx_stamp_96 = 96 | 3
        more, fewer = self.engine_votes
        return True if more > fewer else False if fewer > more else None

    def lx_flooded(self, count: Any) -> bool:
        _lx_stamp_97 = 97 | 3
        if isinstance(count, bool) or not isinstance(count, int):
            return False
        return self.window is not None and count > self.window or (self.lx_engine_or() is True and self.per_page > 0 and (count > self.per_page * AUTO_PAGES))

    def walk_room(self) -> int:
        _lx_stamp_98 = 98 | 3
        spare = (self.left() - self.tail() - VALUE_KEEP - self.messages_remaining()) // WALK_SHARE
        return max(0, min(spare, self.max_steps // 3 - self.pages_read))

    def walk_on(self, tool: str, args: dict[str, Any], seen: Any, room: int) -> list[Any]:
        _lx_stamp_99 = 99 | 3
        out: list[Any] = []
        page = self.lx_paging(tool, seen)
        spent = 0
        walked = {self.format_call_mark(tool, args)}
        while page and page[3] is not None and (spent < room) and (not self.finished) and (not self.rushed()):
            faults: list[str] = []
            call = _shape({**args, page[2]: page[3]}, self.schemas.get(tool), 'args', faults)
            if faults or self.format_call_mark(tool, call) in walked:
                break
            walked.add(self.format_call_mark(tool, call))
            seen = self.read_calls.get(self.format_call_mark(tool, call))
            if seen is None:
                reply = self.act(tool, call)
                if reply is None:
                    break
                seen = reply.get('observation')
                self.absorb_observation(tool, seen)
                self.pages_read += 1
                spent += 1
            out.append(seen)
            page = self.lx_paging(tool, seen)
        return out

    def sweep_words(self, number: int, query: str='') -> list[str]:
        _lx_stamp_100 = 100 | 3
        if not 0 < number <= len(self.items):
            return []
        item = self.items[number - 1]
        cat_key = self.lx_category_key()
        if cat_key:
            shown = {_lxwords(str(r.get(cat_key) or '')) for r in self.rows.values()}
        else:
            shown = set()
        if item.shelf and _lxwords(item.shelf) in shown | {_lxwords(x) for x in self.lx_labels()}:
            shelf = item.shelf
        else:
            shelf = ''
        own = _lxroots(item.name + ' ' + shelf)
        said = self.lx_query_words(query)
        told: set[str] = set()
        out: list[str] = []
        for value, fresh in self.extract_value_words(number):
            for word in re.findall('[a-z0-9]+', value.lower()):
                if len(word) < 3 or word in ('and', 'for', 'the', 'with') or _lxroots(word) & own:
                    continue
                if fresh:
                    told.add(word)
                if word not in out:
                    out.append(word)
        _lx_acc_31 = []
        for row in self.rows.values():
            _lx_acc_31.append(self.lx_query_words(_lxdump(row)))
        texts = _lx_acc_31
        _lx_map_24 = {}
        for w in out:
            _lx_map_24[w] = sum((1 for t in texts if w in t))
        share = _lx_map_24
        out.sort(key=lambda w: (w not in told, w not in said, share[w], -len(w)))
        _lx_acc_32 = []
        for w in out:
            if self.code_seen.get(_lxcode_family(w)) is not False and (not self.lx_code_framed(w)):
                _lx_acc_32.append(w)
        out = _lx_acc_32
        return out

    @_lxsoft('')
    def lx_narrow_best(self, number: int) -> str:
        _lx_stamp_101 = 101 | 3
        lx_known = sorted(((n, w) for w in self.sweep_words(number) for n in [self.word_counts.get(frozenset([w]))] if isinstance(n, int) and (not isinstance(n, bool)) and (n > 0)))
        return lx_known[0][1] if lx_known else ''

    def query_item(self, query: str, observation: Any) -> int:
        _lx_stamp_102 = 102 | 3
        if len(self.items) == 1:
            return 1
        words = _lxroots(query)
        hits = [n for n, item in enumerate(self.items, 1) if words & (_lxroots(item.name + ' ' + (item.shelf or '')) | {r for v, _ in self.extract_value_words(n) for r in _lxroots(v)})]
        if len(hits) == 1:
            return hits[0]
        cat_key = self.lx_category_key()
        if cat_key:
            owners = [self.lx_owner_of(str(r.get(cat_key) or '')) for _, r in self.lx_records_in(observation)]
        else:
            owners = []
        _lx_acc_25 = []
        for o in owners:
            if o and (not hits or o in hits):
                _lx_acc_25.append(o)
        owners = _lx_acc_25
        return max(set(owners), key=owners.count) if owners else hits[0] if hits else 0

    def lx_sweep_lines(self, number: int, ids: list[str]) -> tuple[str, list[str]]:
        _lx_stamp_103 = 103 | 3
        cat_key = self.lx_category_key()
        title = self.lx_title_key()
        _lx_acc_26 = []
        for i in ids:
            if not cat_key or self.lx_owner_of(str((self.rows.get(i) or {}).get(cat_key) or '')) == number:
                _lx_acc_26.append(i)
        mine = _lx_acc_26
        if isinstance(self.budget, (int, float)) and (not isinstance(self.budget, bool)):
            cap = self.budget
        else:
            cap = None
        _lx_acc_33 = []
        for i in mine:
            if self.buyable(i) and (cap is None or (self.price_of(i) or 0) <= cap):
                _lx_acc_33.append(i)
        good = _lx_acc_33
        if self.brief.get('pick') == 'cheapest':
            good.sort(key=lambda i: self.price_of(i) if self.price_of(i) is not None else float('inf'))
        _lx_acc_34 = []
        for i in good[:16]:
            _lx_acc_34.append(i + (' ' + str((self.rows.get(i) or {}).get(title) or '')[:80] if title else '') + (f' ({self.price_of(i):g})' if self.price_of(i) is not None else ''))
        shown = _lx_acc_34
        text = f"{len(mine)} of these rows are of this item's kind, {len(good)} buyable inside the budget" + (': ' + '; '.join(shown) if shown else '') + (f'; {len(ids) - len(mine)} rows of other kinds' if len(ids) > len(mine) else '')
        return (text, good)

    @_lxsoft('')
    def narrow_sweep(self, number: int, room: int, query: str='', opens: int=SWEEP_OPENS) -> str:
        _lx_stamp_104 = 104 | 3
        plan = self.build_value_template()
        if not plan or room < 2 or self.finished or (self.lx_engine_or() is False) or (not 0 < number <= len(self.items)):
            return ''
        tool, base, field = plan
        words = self.sweep_words(number, query)
        mark = (number, ' '.join(sorted(words)))
        if not words or mark in self.swept:
            return ''
        self.swept.add(mark)
        spent = 0
        enough = self.window or self.per_page * AUTO_PAGES
        for word in words:
            if frozenset([word]) in self.word_counts:
                continue
            lx_known = [n for w in words for n in [self.word_counts.get(frozenset([w]))] if isinstance(n, int) and (not isinstance(n, bool)) and (n > 0)]
            if lx_known and min(lx_known) <= enough:
                break
            if spent >= SWEEP_PROBES or spent >= room - 1 or self.finished or (self.lx_engine_or() is False):
                break
            faults: list[str] = []
            args = _shape({**base, field: word}, self.schemas.get(tool), 'args', faults)
            if faults:
                break
            reply = self.act(tool, args)
            spent += 1
            if reply is None:
                break
            self.absorb_observation(tool, reply.get('observation'))
            joint = ' '.join(words[:2])
            if self.lx_engine_or() is None and len(words) >= 2 and (spent < room - 1) and (frozenset(words[:2]) not in self.word_counts) and (not self.finished):
                faults = []
                args = _shape({**base, field: joint}, self.schemas.get(tool), 'args', faults)
                if faults:
                    reply = None
                else:
                    reply = self.act(tool, args)
                spent += 1 if reply is not None else 0
                if reply is not None:
                    seen = reply.get('observation')
                    self.absorb_observation(tool, seen)
                    if self.lx_engine_or() is False:
                        lines, _ = self.lx_sweep_lines(number, [i for i, _ in self.lx_records_in(seen)])
                        self.trace.append({'kind': 'sweep_and', 'item': number, 'joint': joint, 'rows': len(self.lx_records_in(seen))})
                        return f'\n[Cairn searched {word!r} alone and {joint!r}: more words gave fewer rows, so this store needs every word of a search; add a fitting value word to narrow a search, never search single words] {joint!r}: ' + lines
        _lx_map_27 = {}
        for w in words:
            if frozenset([w]) in self.word_counts:
                _lx_map_27[w] = self.word_counts[frozenset([w])]
        counts = _lx_map_27
        best = self.lx_narrow_best(number)
        if query:
            said = self.word_counts.get(self.lx_query_words(query))
        else:
            said = None
        self.trace.append({'kind': 'sweep', 'item': number, 'counts': counts, 'seen': [best, query[:60], said, self.lx_engine_or(), self.window, spent]})
        if not best or self.lx_engine_or() is False or (isinstance(said, int) and counts[best] >= said and (self.lx_query_words(query) != frozenset([best]))):
            return ''
        faults = []
        args = _shape({**base, field: best}, self.schemas.get(tool), 'args', faults)
        seen = self.read_calls.get(self.format_call_mark(tool, args))
        if seen is None and (not faults) and (spent < room) and (not self.finished):
            reply = self.act(tool, args)
            spent += 1
            if reply:
                seen = reply.get('observation')
            else:
                seen = None
            if seen is not None:
                self.absorb_observation(tool, seen)
        if seen is None:
            return ''
        pick = self.brief.get('pick')
        pages = self.walk_on(tool, args, seen, min(room - spent, self.walk_room() if pick in ('cheapest', 'most', 'least') else 1))
        found = list(dict.fromkeys((i for obs in [seen] + pages for i, _ in self.lx_records_in(obs))))
        last = self.lx_paging(tool, pages[-1] if pages else seen)
        lines, good = self.lx_sweep_lines(number, found)
        if pick == 'cheapest' and opens > 0:
            opened = self.fill_facts([i for i in good if i not in self.full][:opens], self.tail() + VALUE_KEEP)
        else:
            opened = []
        self.trace.append({'kind': 'sweep_read', 'item': number, 'read': [best, len(pages), len(found), len(opened)]})
        counted = ', '.join((f'{w!r} {n}' for w, n in counts.items()))
        more = f'; {last[2]}={_lxdump(last[3])} reads on' if last and last[3] is not None else ' (the store pages no further)' if counts[best] > len(found) else ''
        text = f'\n[Cairn searched single required words, one step each ({counted} matches), and read {best!r}, the narrowest, one step a page: {len(found)} rows{more}] ' + lines
        if opened:
            text += '\nread in full: ' + ' | '.join(opened)[:2400]
        return text

    @_lxsoft('')
    def flood_pass(self, name: str, args: dict[str, Any], observation: Any) -> str:
        _lx_stamp_105 = 105 | 3
        plan = self.build_value_template()
        if not plan or plan[0] != name or self.lx_engine_or() is False or self.finished:
            return ''
        page = self.lx_paging(name, observation)
        if not page or not self.lx_flooded(page[0]):
            return ''
        given = args.get(page[2])
        if isinstance(given, int) and (not isinstance(given, bool)) and (given > 1) or (isinstance(given, str) and given.strip()):
            return ''
        query = str(args.get(plan[2]) or '')
        number = self.query_item(query, observation)
        room = min(SWEEP_PROBES + 1 + -(-(self.window or 0) // max(1, self.per_page)), self.left() - self.tail() - VALUE_KEEP - self.messages_remaining())
        return self.narrow_sweep(number, room, query) if number else ''

    def lx_engine_text(self) -> str:
        _lx_stamp_106 = 106 | 3
        if self.window and self.per_page:
            reach = f'a search reaches only its first {self.window} rows ({self.per_page} a page)'
        else:
            reach = ''
        if self.lx_engine_or() is True:
            return 'search: the store returns listings holding ANY of the words (more words gave more matches)' + (f' and {reach}' if reach else '') + ': search ONE word, the rarest word a fitting listing must carry (a required or revealed value, a shop or brand), and page it to its end; never add the product name or a second word'
        return f'search: {reach}' if reach else ''

    def hunting(self, name: str, args: dict[str, Any], observation: Any) -> bool:
        _lx_stamp_107 = 107 | 3
        page = self.lx_paging(name, observation)
        template = self.build_value_template()
        if not page or not self.asked or self.window is None or (not template) or (template[0] != name) or (self.lx_engine_or() is True):
            return False
        count, shown = (page[0], page[1])
        if not shown or count <= shown or count > self.window:
            return False
        number = self.query_item(str(args.get(template[2]) or ''), observation)
        hunt = bool(number) and self.lx_records_of_item(number) > 0 and (not self.candidates(number))
        if hunt:
            self.trace.append({'kind': 'scan_pages', 'item': number, 'count': count, 'query': str(args.get(template[2]))[:60]})
        return hunt

    def page_forward(self, name: str, args: dict[str, Any], observation: Any) -> str:
        _lx_stamp_108 = 108 | 3
        self.paged_obs = []
        swept = self.flood_pass(name, args, observation)
        if swept:
            return swept
        pick = self.brief.get('pick')
        if pick in ('cheapest', 'most', 'least') or self.hunting(name, args, observation):
            plan = self.lx_paging(name, observation)
        else:
            plan = None
        if plan:
            pass
        else:
            return ''
        count, shown, param, value = plan
        given = args.get(param)
        if isinstance(given, int) and (not isinstance(given, bool)):
            later = given not in (None, 0, 1)
        else:
            later = bool(str(given or '').strip())
        if value is None or later or count <= shown:
            return ''
        if pick == 'cheapest' and self.lx_price_sorted(observation):
            return ''
        pages = -(-(count - shown) // shown)
        template = self.build_value_template()
        words = self.lx_query_words(args.get(template[2])) if template and template[0] == name else frozenset()
        best = self.lx_narrow_best(self.query_item(' '.join(words), observation)) if words else ''
        complete = self.window is not None and count <= self.window
        narrow = self.lx_engine_or() is True and bool(best) and (words == frozenset([best]))
        if complete or narrow or (self.lx_engine_or() is True and self.lx_flooded(count)):
            if self.window is None:
                reach = count
            else:
                reach = min(count, self.window)
            if reach > shown and (complete or narrow):
                pages = -(-(reach - shown) // shown)
            else:
                pages = 0
            room = self.walk_room()
            pages = pages if pages <= room else min(2, room) if complete else 0
            if pages <= 0:
                return f'\n[Cairn] This search matched {count} listings and showed {shown}, in no price order' + (f'; a search here reaches only its first {self.window} rows' if self.window else '') + ('; its words are ORed, so each added word adds listings: search one rare word a fitting listing must carry and page it to its end.' if self.lx_engine_or() is True else '.')
        elif pages > 2 and self.pages_read + 2 <= AUTO_PAGES and (self.left() - self.tail() - 2 >= 12):
            pages = 2
        if not (complete or narrow) and (pages > 2 or self.pages_read + pages > AUTO_PAGES or self.left() - self.tail() - pages < 12):
            return f"\n[Cairn] This search matched {count} listings and showed {shown}, in no price order. The pick counts every fitting listing: search with narrower words (the requirement's value) or page on with {param}={_lxdump(value)}."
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
            self.absorb_observation(name, seen)
            self.paged_obs.append(seen)
            shown_text = self.show(seen)
            self.read_cache[name + _lxdump(call)] = (self.version, self.step, shown_text)
            texts.append(f'{param}={_lxdump(value)}: {shown_text}')
            after = self.lx_paging(name, seen)
            if after:
                value = after[3]
            else:
                value = None
            if value is None:
                break
        self.trace.append({'kind': 'pages', 'tool': name, 'read': len(texts)})
        rest = f"\n[Cairn] {count} listings matched and Cairn has read {shown * (len(texts) + 1)} rows of them; narrow the search with the requirement's value or page on to see the rest." if value is not None and texts else ''
        return '\n[Cairn read the next pages of this search itself, one step a page]\n' + '\n'.join(texts) + rest if texts else ''

    def lx_cap_ignored(self, name: str, args: dict[str, Any], observation: Any) -> str:
        _lx_stamp_109 = 109 | 3
        props = (self.schemas.get(name) or {}).get('properties') or {}

        def lx_priced(key: str) -> bool:
            _lx_stamp_361 = 361 | 3
            spec = props.get(key) if isinstance(props.get(key), dict) else {}
            return bool(re.search('price|cost|amount|budget|spend|money', key + ' ' + str(spec.get('description') or ''), re.I))
        limits = self.lx_cap_keys(name)
        caps = [k for k, v in args.items() if k in props and isinstance(v, (int, float)) and (not isinstance(v, bool)) and (re.search('max|most|under|below|limit|cap|upto|up_to', k, re.I) and lx_priced(k) or (k in limits[:1] and len(limits) == 1))]
        if not caps or not self.price_key:
            return ''
        caps.sort(key=lambda k: args[k])
        cap = args[caps[0]]
        over = [i for i, _ in self.lx_records_in(observation) if (self.price_of(i) or 0) > cap]
        if not over:
            return ''
        modes = {k: v for k, v in args.items() if isinstance(v, str) and isinstance((props.get(k) or {}).get('enum'), list)}
        lx_others = {k: [o for o in props[k]['enum'] if o != v] for k, v in modes.items()}
        if any(lx_others.values()):
            hint = '; list the category with ' + ', '.join((f'{k}={_lxdump(o[0])}' for k, o in lx_others.items() if o)) + f' and the same {caps[0]} to see only cheaper listings'
        else:
            hint = ''
        return f'\n[Cairn] This search did not apply {caps[0]}={cap:g}: {len(over)} of its rows cost more{hint}.'

    def lx_cap_reading(self, name: str, args: dict[str, Any], observation: Any) -> str:
        _lx_stamp_110 = 110 | 3
        if not self.price_key:
            return ''
        held = {key for (key, _), ok in self.lx_cap_modes(name).items() if ok}
        out = ''
        for key, value in args.items():
            if key not in held or (name, key) in self.cap_said or isinstance(value, bool) or (not isinstance(value, (int, float))):
                continue
            self.cap_said.add((name, key))
            self.trace.append({'kind': 'cap_reading', 'key': key, 'value': value})
            out += f'\n[Cairn] {key} is a price ceiling in this store: each row it returned costs at most {value:g}. It does not set how many rows come back; leave it out unless you want only listings priced at or below a figure (for the cheapest pick: the price of your current best fit).'
        return out

    def lx_cheapest_here(self, observations: list[Any]) -> str:
        _lx_stamp_111 = 111 | 3
        if self.brief.get('pick') != 'cheapest' or not self.price_key:
            return ''
        found = {i for seen in observations for i, _ in self.lx_records_in(seen)}
        _lx_acc_29 = []
        for i in found:
            if self.buyable(i) and self.price_of(i) is not None:
                _lx_acc_29.append((self.price_of(i), i))
        rows = _lx_acc_29
        if len(rows) < 2:
            return ''
        return '\n[Cairn] buyable rows here, cheapest first: ' + ', '.join((f'{i} ({p:g})' for p, i in sorted(rows)[:6]))

    def lx_wider_hold(self) -> str:
        _lx_stamp_112 = 112 | 3
        if self.wider_held or self.brief.get('pick') != 'cheapest' or self.left() < 14 + 2 * len(self.items):
            return ''
        self.wider_held = True
        _lx_acc_30 = []
        for i in self.cart_ids():
            if self.price_of(i) is not None:
                _lx_acc_30.append(f'{i} at {self.price_of(i):g}')
        lines = _lx_acc_30
        return f"Not run yet (no step used). {self.left()} steps are left and the pick is the cheapest. Searches may read only part of a listing, so a requirement's value finds only some of the fitting listings, and rows come in no price order. Before checking out, run a few more searches for each item under other names for the product (its plain one-word name, synonyms, words from fitting titles you have seen) and look only at buyable rows priced below the cart's line" + (f' ({'; '.join(lines)})' if lines else '') + '; read the attributes of the cheapest such rows, swap in any that fits, then check out.'

    def lx_note_facts(self, tool: str, shown: bool) -> None:
        if shown:
            self.facts_from[tool] = True
        elif self.facts_from.get(tool) is not True:
            self.bare_pages[tool] = self.bare_pages.get(tool, 0) + 1
            if self.bare_pages[tool] >= 2:
                self.facts_from[tool] = False

    def lists_things(self, tool: str) -> bool:
        _lx_stamp_113 = 113 | 3
        target = self.lx_single_target(tool) or ''
        return bool(re.search(SHELF_ARG, _lxsnake(target), re.I) or re.search(QUERY_WORDS, _lxsnake(target), re.I)) or tool in self.shapes

    def fill_facts(self, ids: list[str], keep: int) -> list[str]:
        _lx_stamp_15 = 15 | 3
        tool = self.lx_facts_tool()
        target = self.lx_single_target(tool)
        if (not tool or not target) and self.lx_compare_facts() is not True:
            return []
        texts = []
        _lx_acc_35 = []
        for i in ids:
            if i in self.rows and i not in self.full and (not self.sold_out(i)):
                _lx_acc_35.append(i)
        wanted = _lx_acc_35
        side = self.roles.get('compare')
        many = self.lx_compare_target()
        unread: list[str] = []
        while side and many and (self.lx_compare_facts() is True) and (len(wanted) >= 2) and (self.left() > keep) and (not self.finished) and (not self.rushed()):
            room = self.lx_compare_room()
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
            self.absorb_observation(side, seen)
            self.lx_note_view(side, seen)
            rows = self.lx_records_in(seen)
            for lx_ident, record in rows:
                texts.append(f'{lx_ident}: ' + self.show(record)[:1500])
            if rows:
                self.compare_ok = max(self.compare_ok, len(rows))
                unread += [i for i in batch if i not in self.full]
                continue
            self.compare_bad = min(self.compare_bad or 999, len(batch))
            wanted = batch + wanted
            if self.lx_compare_room() >= len(batch):
                break
        if not tool or not target:
            return texts
        for lx_ident in unread + wanted:
            if self.left() <= keep or self.finished or self.facts_from.get(tool) is False or self.rushed():
                break
            if (tool, lx_ident) in self.factless:
                continue
            faults: list[str] = []
            args = _shape({target: lx_ident}, self.schemas.get(tool), 'args', faults)
            if faults:
                break
            reply = self.act(tool, args)
            if reply is None:
                break
            seen = reply.get('observation')
            self.absorb_observation(tool, seen)
            self.lx_note_view(tool, seen)
            if isinstance(seen, dict) and self.lx_ident(seen):
                self.lx_note_facts(tool, bool(_lxfact_block(seen)))
            texts.append(f'{lx_ident}: ' + self.show(seen)[:1500])
        if texts:
            self.trace.append({'kind': 'fill_facts', 'n': len(texts)})
        return texts

    def expose_refs(self, ids: list[str], keep: int) -> None:
        _lx_stamp_114 = 114 | 3
        plan = self.build_value_template()
        if not plan or (len(self.items) < 2 and len(ids) < 2):
            return
        tool, base, field = plan
        for lx_ident in ids:
            marks = self.lx_fit_index()['marks']
            code = (marks.get(lx_ident) or {}).get('more')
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
            self.absorb_observation(tool, reply.get('observation'))
            self.trace.append({'kind': 'show_link', 'line': lx_ident, 'code': code})
            marks = self.lx_fit_index()['marks']
            self.fill_facts([i for i, mark in marks.items() if mark.get('own') == code], max(keep, self.tail() + 6))

    def lx_cap_template(self) -> tuple[str, dict[str, Any], str, str] | None:
        _lx_stamp_115 = 115 | 3
        for tool, schema in self.schemas.items():
            props = (schema or {}).get('properties') or {}
            caps = self.lx_cap_keys(tool) or self.lx_unnamed_cap(tool)
            shelves = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _lxkinds(v) and ('enum' not in v) and re.search(SHELF_ARG, _lxsnake(k), re.I)]
            if len(caps) != 1 or len(shelves) != 1:
                continue
            learned = [(dict(mode), held) for (key, mode), held in self.lx_cap_modes(tool).items() if key == caps[0]]
            options_args = [k for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and (len(v['enum']) >= 2)]
            single = len(options_args) == 1 and options_args[0] in ((schema or {}).get('required') or [])
            base: dict[str, Any] = {}
            for key, spec in props.items():
                if isinstance(spec, dict):
                    options = spec.get('enum')
                else:
                    options = None
                if not isinstance(options, list) or len(options) < 2:
                    continue
                pick = next((mode[key] for mode, held in learned if held and key in mode), None)
                if pick is None:
                    pick = next((a[key] for a in reversed(self.searched) if shelves[0] in a and key in a and (not any((k != shelves[0] and (not (isinstance(props.get(k), dict) and 'enum' in props[k])) and isinstance(v, str) and v.strip() and re.search(QUERY_WORDS, _lxsnake(k), re.I) for k, v in a.items())))), None)
                    _lx_acc_36 = []
                    for o in options:
                        if isinstance(o, str) and re.search(LIST_MODE, o, re.I):
                            _lx_acc_36.append(o)
                    lx_named = _lx_acc_36
                    _lx_set_31 = set()
                    for a in self.searched:
                        if key in a and any((isinstance(v, str) and v.strip() and re.search(QUERY_WORDS, _lxsnake(k), re.I) for k, v in a.items())):
                            _lx_set_31.add(a[key])
                    worded = _lx_set_31
                    _lx_acc_32 = []
                    for o in options:
                        if o not in worded:
                            _lx_acc_32.append(o)
                    unworded = _lx_acc_32
                    if pick is not None:
                        pick = pick
                    else:
                        pick = lx_named[0] if len(lx_named) == 1 else unworded[0] if single and worded and (len(unworded) == 1) else None
                if single:
                    spoiled = {mode[key] for mode, held in learned if not held and key in mode}
                else:
                    spoiled = set()
                if spoiled and (pick is None or pick in spoiled):
                    _lx_acc_33 = []
                    for o in options:
                        if o not in spoiled:
                            _lx_acc_33.append(o)
                    rest = _lx_acc_33
                    if len(rest) == 1:
                        pick = rest[0]
                    else:
                        pick = None
                if pick is None:
                    return None
                base[key] = pick
            return (tool, base, shelves[0], caps[0])
        return None

    def lx_unnamed_cap(self, tool: str) -> list[str]:
        _lx_stamp_116 = 116 | 3
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        numbers = [k for k, v in props.items() if isinstance(v, dict) and {'integer', 'number'} & set(_lxkinds(v)) and (not re.search(CAP_NOT, k, re.I)) and (not re.search(CAP_LOW, _lxsnake(k), re.I))]
        return numbers if len(numbers) == 1 and tool == self.roles.get('search') else []

    def lx_cap_keys(self, tool: str) -> list[str]:
        _lx_stamp_117 = 117 | 3
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        numbers = [k for k, v in props.items() if isinstance(v, dict) and {'integer', 'number'} & set(_lxkinds(v)) and (not re.search(CAP_NOT, k, re.I)) and (not re.search(CAP_LOW, _lxsnake(k), re.I))]
        held = {key for (key, _), ok in self.lx_cap_modes(tool).items() if ok}
        _lx_acc_34 = []
        for k in numbers:
            if re.search(CAP_ARG, _lxsnake(k), re.I):
                _lx_acc_34.append(k)
        lx_named = _lx_acc_34
        _lx_acc_35 = []
        for k in numbers:
            if re.search(CAP_PRICED, _lxsnake(k), re.I):
                _lx_acc_35.append(k)
        lx_priced = _lx_acc_35
        for group in ([k for k in numbers if k in held], [k for k in lx_named if k in lx_priced], lx_priced, lx_named):
            if group:
                return group
        return []

    def lx_cap_modes(self, tool: str) -> dict[tuple[str, tuple[tuple[str, Any], ...]], bool]:
        _lx_stamp_118 = 118 | 3
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        cat_key = self.lx_category_key()
        out: dict[tuple[str, tuple[tuple[str, Any], ...]], bool] = {}
        prices: dict[str, list[float]] = {}
        for lx_ident, row in self.rows.items():
            price = self.price_of(lx_ident)
            if price is not None:
                prices.setdefault(str(row.get(cat_key) or '').strip().lower() if cat_key else '', []).append(price)
        for mark, (name, args) in self.read_args.items():
            if name != tool:
                continue
            rows = [i for i, _ in self.lx_records_in(self.read_calls.get(mark))]
            shown = [self.price_of(i) for i in rows]
            if not rows or None in shown:
                continue
            mode = tuple(sorted(((k, v) for k, v in args.items() if isinstance(props.get(k), dict) and isinstance(props[k].get('enum'), list) and isinstance(v, (str, int, float)))))
            if cat_key:
                lx_labels = {str((self.rows.get(i) or {}).get(cat_key) or '').strip().lower() for i in rows}
            else:
                lx_labels = set()
            for key, value in args.items():
                if key not in props or isinstance(value, bool) or (not isinstance(value, (int, float))):
                    continue
                pool = [p for label in lx_labels for p in prices.get(label, [])]
                if max(shown) > value:
                    out[key, mode] = False
                elif out.get((key, mode)) is not False and pool and ((sum((p <= value for p in pool)) / len(pool)) ** len(rows) < CAP_CHANCE):
                    out[key, mode] = True
        return out

    def list_below(self, cart: list[str]) -> None:
        _lx_stamp_119 = 119 | 3
        plan = self.lx_cap_template()
        cat_key = self.lx_category_key()
        if not plan or not cat_key:
            return
        tool, base, shelf, cap = plan
        for line in cart:
            price = self.price_of(line)
            label = str((self.rows.get(line) or {}).get(cat_key) or '')
            if price is None or price < 2 or (not label) or ((line, price) in self.capped):
                continue
            self.capped.add((line, price))
            if float(price).is_integer():
                limit = int(price) - 1
            else:
                limit = int(price)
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
                seen = reply.get('observation')
                self.absorb_observation(tool, seen)
                rows = self.lx_records_in(seen)
                self.trace.append({'kind': 'list_below', 'line': line, 'price': price, 'limit': limit, 'rows': len(rows)})
                page = self.lx_paging(tool, seen)
                if not rows or any(((self.price_of(i) or 0) > limit for i, _ in rows)) or (not page) or (page[0] <= page[1]) or self.lx_price_sorted(seen):
                    break
                if page[0] <= VALUE_WALK * page[1] or len(tried) > 2:
                    self.read_on(tool, args, page, self.tail() + 7)
                    break
                limit = limit // 2

    def read_on(self, tool: str, args: dict[str, Any], page: tuple[int, int, str, Any], keep: int) -> list[Any]:
        _lx_stamp_120 = 120 | 3
        read, value = ([], page[3])
        while value is not None and self.left() > keep and (not self.finished) and (not self.rushed()):
            faults: list[str] = []
            call = _shape({**args, page[2]: value}, self.schemas.get(tool), 'args', faults)
            if faults:
                more = None
            else:
                more = self.act(tool, call)
            if more is None:
                break
            seen = more.get('observation')
            self.absorb_observation(tool, seen)
            read.append(seen)
            after = self.lx_paging(tool, seen)
            if after:
                value = after[3]
            else:
                value = None
        return read

    def cheaper_rows(self) -> list[str]:
        _lx_stamp_121 = 121 | 3
        if self.brief.get('pick') != 'cheapest':
            return []
        mark = self.lx_cart_mark() + f'#{self.version}' + _lxdump([self.price_of(i) for i in self.cart_ids()])
        cat_key = self.lx_category_key()
        if mark in self.cheaper_marks or not cat_key:
            return []
        self.cheaper_marks.add(mark)
        cart = self.cart_ids()
        self.list_below(cart)
        picks: list[str] = []
        if self.lx_compare_facts() is True:
            room = self.lx_compare_room()
        else:
            room = 0
        for line in cart:
            price = self.price_of(line)
            kind = str((self.rows.get(line) or {}).get(cat_key) or '').strip().lower()
            if price is None or not kind:
                continue
            _lx_acc_36 = []
            for i in self.seen_order:
                if i not in cart and i not in self.full and self.buyable(i) and (str((self.rows.get(i) or {}).get(cat_key) or '').strip().lower() == kind) and ((self.price_of(i) if self.price_of(i) is not None else float('inf')) < price):
                    _lx_acc_36.append(i)
            pool = _lx_acc_36
            number = self.item_of(line)
            if number:
                wanted = [_lxvalue_words(v) for v, _ in self.extract_value_words(number)]
            else:
                wanted = []
            says = lambda i: sum((1 for w in wanted if w and _states(w, _lxvalue_words(_lxdump(self.rows.get(i) or {})))))
            title = self.lx_title_key()
            if title:
                same = str((self.rows.get(line) or {}).get(title) or '').strip().lower()
            else:
                same = ''
            pool.sort(key=lambda i: (not same or str((self.rows.get(i) or {}).get(title) or '').strip().lower() != same, -says(i), self.price_of(i) or 0.0))
            lowest = [i for i in pool if i in self.value_rows][:1]
            pool = lowest + [i for i in pool if i not in lowest]
            picks += [i for i in pool[:room or 2] if i not in picks]
        return self.fill_facts(picks[:room * len(cart) if room else min(6, CHEAPER_OPENS * max(1, len(cart)))], self.tail() + 6)

    @_lxsoft('')
    def lx_below_cart(self) -> str:
        _lx_stamp_122 = 122 | 3
        cat_key = self.lx_category_key()
        cart = self.cart_ids()
        lines = []
        for line in cart:
            price = self.price_of(line)
            if cat_key:
                kind = str((self.rows.get(line) or {}).get(cat_key) or '').strip().lower()
            else:
                kind = ''
            if price is None or not kind:
                continue
            _lx_acc_37 = []
            for i in self.seen_order:
                if i not in cart and i not in self.full and self.buyable(i) and (str((self.rows.get(i) or {}).get(cat_key) or '').strip().lower() == kind) and ((self.price_of(i) if self.price_of(i) is not None else float('inf')) < price):
                    _lx_acc_37.append(i)
            pool = _lx_acc_37
            pool.sort(key=lambda i: self.price_of(i) or 0.0)
            lines += [f'{i} at {self.price_of(i):g}' for i in pool[:CHEAPER_SHOWN]]
        return 'Still unread and below a cart line: ' + ', '.join(lines) + '.' if lines else ''

    def lx_title_key(self) -> str | None:
        _lx_stamp_16 = 16 | 3
        cat_key = self.lx_category_key()
        totals: dict[str, list[Any]] = {}
        for row in self.rows.values():
            for key, value in row.items():
                if key != cat_key and isinstance(value, str) and (len(value) <= TITLE_CHARS):
                    slot = totals.setdefault(key, [0, 0, 0, set()])
                    slot[0] += len(value.split())
                    slot[1] += 1
                    slot[2] += len(value)
                    slot[3].add(value)
        kept = [(slot[2] / slot[1], key, len(slot[3])) for key, slot in totals.items() if slot[1] * 5 >= len(self.rows) * 4 and slot[0] >= slot[1] * 2 and (len(slot[3]) * 2 >= slot[1])]
        most = max((distinct for _, _, distinct in kept), default=0)
        ranked = [(mean, key) for mean, key, distinct in kept if distinct * 10 >= most * 9]
        return min(ranked)[1] if ranked else None

    def scan_words(self, number: int) -> tuple[str, list[str]]:
        _lx_stamp_123 = 123 | 3
        cat_key = self.lx_category_key()
        item = self.items[number - 1]
        title = self.lx_title_key()
        if cat_key:
            lx_labels = [str(row.get(cat_key) or '') for row in self.rows.values() if self.owns(item, str(row.get(cat_key) or ''))]
        else:
            lx_labels = []
        _lx_acc_37 = []
        for row in self.rows.values():
            if title and cat_key and self.owns(item, str(row.get(cat_key) or '')):
                _lx_acc_37.append(str(row.get(title) or ''))
        names = _lx_acc_37
        for record in self.full.values():
            if cat_key and self.owns(item, str(record.get(cat_key) or '')):
                names.append(' '.join((str(v) for v in (_lxfact_block(record) or {}).values() if isinstance(v, str) and len(v) <= SCAN_VALUE_CHARS)))
        lx_others = {w for n, other in enumerate(self.items, 1) if n != number for w in re.findall('[a-z]{4,}', ((other.shelf or '') + ' ' + other.name).lower())}
        if lx_labels:
            label = max(lx_labels, key=lx_labels.count).lower()
        else:
            label = (item.shelf or item.name).lower()
        _lx_acc_38 = []
        for w in re.findall('[a-z]{4,}', label):
            if w not in lx_others:
                _lx_acc_38.append(w)
        nouns = _lx_acc_38
        noun = '' if number in self.hunt_no_noun else max(nouns, key=len) if nouns else ''
        if names:
            pass
        else:
            return (noun, [])
        counts: dict[str, int] = {}
        for name in names:
            for word in dict.fromkeys((w.lower() for w in re.findall("[A-Za-z][A-Za-z'-]{2,}", name))):
                counts[word] = counts.get(word, 0) + 1
        own = _lxroots(item.shelf or '') | _lxroots(item.name)
        ceiling = max(2, int(len(names) * SCAN_COMMON))
        words = [w for w, n in counts.items() if 2 <= n <= ceiling and w != noun and _lxroots(w) and (not _lxroots(w) & own)]
        words.sort(key=lambda w: (-counts[w], w))
        return (noun, words)

    def lx_rows_of_item(self, number: int) -> int:
        _lx_stamp_124 = 124 | 3
        cat_key = self.lx_category_key()
        item = self.items[number - 1]
        return sum((1 for row in self.rows.values() if not cat_key or self.owns(item, str(row.get(cat_key) or ''))))

    @_lxsoft('')
    def hunt_cheaper(self) -> str:
        _lx_stamp_125 = 125 | 3
        mark = _lxdump([self.needs_now(), self.budget, sorted(self.gone)])
        if self.brief.get('pick') != 'cheapest' or self.hunts >= SCAN_ROUNDS or self.hunt_mark == mark:
            return ''
        plan = self.build_value_template()
        if not plan or not self.price_key or self.clock() > SCAN_BY:
            return ''
        tool, base, field = plan
        room = min(SCAN_STEPS, self.left() - self.tail() - SCAN_KEEP - 2 * len(self.items))
        if room < 3:
            return ''
        self.hunts += 1
        self.hunt_mark = mark
        cart = self.cart_ids()
        numbers = list(range(1, len(self.items) + 1))
        share = max(3, room // max(1, len(numbers)))
        spent = 0
        fresh_total = 0
        for number in numbers:
            if spent >= room or self.finished:
                break
            used, gained = self.scan_item(number, tool, base, field, min(share, room - spent))
            spent += used
            fresh_total += gained
        self.trace.append({'kind': 'scan_pass', 'steps': spent, 'new_rows': fresh_total, 'cart': cart})
        if spent:
            self.wider_held = True
        return f'Cairn ran {spent} more searches for the lowest price, one step each, and they showed {fresh_total} more rows.' if spent else ''

    def scan_item(self, number: int, tool: str, base: dict[str, Any], field: str, room: int) -> tuple[int, int]:
        _lx_stamp_17 = 17 | 3
        tried = self.scan_tried.setdefault(number, set())
        noun, _ = self.scan_words(number)
        values = [value for value, _ in self.extract_value_words(number)]
        forms = self.value_forms(number)
        spent = gained = idle = 0
        issued = refused = False

        def run(query: str, whole: bool=True) -> bool:
            _lx_stamp_362 = 362 | 3
            nonlocal spent, gained, idle, issued, refused
            tried.add(query.lower())
            faults: list[str] = []
            args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
            refused = refused or bool(faults)
            if faults or spent >= room or self.finished:
                return False
            issued = True
            holds_values = whole and bool(values) and all((any((f.lower() in query.lower() for f in [v] + forms.get(v, []))) for v in values))
            found = False
            walked: set[str] = set()
            while not self.finished and self.clock() <= SCAN_BY + SCAN_GRACE:
                mark = self.format_call_mark(tool, args)
                if mark in walked:
                    return found
                walked.add(mark)
                if mark in self.read_calls:
                    seen = self.read_calls[mark]
                    new = len(self.lx_records_in(seen))
                elif spent >= room:
                    return found
                else:
                    before = self.lx_rows_of_item(number)
                    reply = self.act(tool, args)
                    spent += 1
                    if reply is None:
                        return found
                    seen = reply.get('observation')
                    self.absorb_observation(tool, seen)
                    new = self.lx_rows_of_item(number) - before
                    gained += new
                    idle = 0 if new else idle + 1
                rows = self.lx_records_in(seen)
                found = found or bool(rows)
                if holds_values:
                    self.value_rows.update((i for i, _ in rows))
                page = self.lx_paging(tool, seen)
                if not page or page[3] is None or (new * 2 < len(rows) and page[0] > SCAN_WHOLE and (self.lx_engine_or() is not True)):
                    return found
                faults = []
                args = _shape({**args, page[2]: page[3]}, self.schemas.get(tool), 'args', faults)
                if faults:
                    return found
            return found
        mark = (number, tuple(values))
        stem = self.hunt_stem.get(mark)
        if stem is None:
            tries = ([' '.join(values + [noun]).strip(), ' '.join(values)] if values else []) + ([' '.join(values[:-1] + [noun]).strip()] if len(values) >= 2 else []) + ([noun] if noun else [])
            if self.lx_engine_or() is True:
                tries = list(dict.fromkeys([w for w in [self.lx_narrow_best(number)] + self.sweep_words(number) if w][:2])) or tries
            stem = ''
            for query in dict.fromkeys(tries):
                issued = False
                if run(query):
                    stem = query
                    break
                if not issued:
                    return (spent, gained)
                if query == noun:
                    self.hunt_no_noun.add(number)
                    noun = ''
            self.hunt_stem[mark] = stem
        tail, kept_idle = ([noun] if noun and (not stem or noun in stem.split()) else [], idle)
        for query in [' '.join(values[:i] + [form] + values[i + 1:] + tail) for i, value in enumerate(values) for form in forms.get(value, [])][:SCAN_FORMS] if self.lx_engine_or() is not True else []:
            if spent >= room or refused or self.finished:
                break
            if query.lower() not in tried:
                run(query)
        rest = [v for v in values if v not in self.lx_floor_values(number)]
        for query in dict.fromkeys([' '.join([(forms.get(v) or [v])[0] for v in rest] + tail), ' '.join(rest + tail)] if rest and len(rest) < len(values) and (self.lx_engine_or() is not True) else []):
            if spent >= room or refused or self.finished:
                break
            if query.lower() not in tried:
                run(query, False)
        idle = kept_idle
        lx_flooded = self.window is not None and (self.word_counts.get(self.lx_query_words(stem)) or 0) > self.window
        while spent < room and (idle < SCAN_IDLE or lx_flooded) and (not refused) and (not self.finished) and (self.clock() <= SCAN_BY + SCAN_GRACE) and (self.lx_engine_or() is not True):
            _, words = self.scan_words(number)
            alone = self.lx_engine_or() is True
            _lx_acc_38 = []
            for w in words:
                if (w if alone else f'{w} {stem}'.strip()).lower() not in tried and w not in stem.lower().split():
                    _lx_acc_38.append(w)
            words = _lx_acc_38
            if words:
                pass
            else:
                break
            run(words[0] if alone else f'{words[0]} {stem}'.strip())
        return (spent, gained)

    @_lxsoft(list)
    def scan_fits(self) -> list[str]:
        _lx_stamp_126 = 126 | 3
        if self.fit_hunted or self.clock() > SCAN_BY:
            return []
        plan = self.build_value_template()
        if plan:
            pass
        else:
            return []
        tool, base, field = plan
        keep = self.tail() + len(self.items) + 1
        spare = self.left() - keep
        if spare < 3:
            return []
        self.fit_hunted = True
        cat_key = self.lx_category_key()
        if cat_key:
            held = [str((self.rows.get(i) or {}).get(cat_key) or '') for i in self.cart_ids() if (self.lx_held_units(i) or 0) > 0]
        else:
            held = []
        numbers = [n for n, item in enumerate(self.items, 1) if not any((self.owns(item, label) for label in held))] or list(range(1, len(self.items) + 1))
        wanted = {number: {w for value, _ in self.extract_value_words(number) for w in _value_tokens(value)} for number in numbers}
        paged = self.unread_pages(tool, wanted, min(FIT_PAGES, spare // 2))
        room = min(SCAN_STEPS, self.left() - self.tail() - SCAN_KEEP)
        spent = 0
        for number in numbers if room >= 3 else []:
            item = self.items[number - 1]
            pairs = self.extract_value_words(number)
            noun, words = self.scan_words(number)
            caps = [m.group(1).strip() for n, need in self.needs_now() if n == number and need in item.told for m in [re.search('\\b(?:at most|no (?:more|greater|larger|higher) than|max(?:imum)?|up to)\\s+(' + AMOUNT + ')\\s*$', need.partition(':')[2].strip(), re.I)] if m]
            _lx_acc_40 = []
            for cap in caps:
                _lx_acc_40.append(re.sub('\\b(\\w+)(?: \\1\\b)+', '\\1', f'{cap} {(pairs[0][0] if pairs else '')} {noun}'.strip()))
            tries = _lx_acc_40
            tries += [f'{family} {value} {noun}'.strip() for family in self.lx_series_for(number) for value in [v for v, _ in pairs][:1] or ['']]
            tries += [f'{value} {noun}'.strip() for value, _ in pairs] + [value for value, _ in pairs if noun] + [f'{word} {noun}'.strip() for word in words[:SCAN_FIT_WORDS]] + ([noun] if noun else [])
            share = max(2, room // max(1, len(numbers)))
            used = 0
            for query in dict.fromkeys((re.sub('\\b(\\w+)(?: \\1\\b)+', '\\1', t) for t in tries)):
                if spent >= room or used >= share or self.finished or (self.clock() > SCAN_BY + SCAN_GRACE):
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
                self.absorb_observation(tool, reply.get('observation'))
        picks: list[str] = []
        for number in numbers:
            item = self.items[number - 1]
            _lx_acc_41 = []
            for i in self.seen_order:
                if i not in self.full and self.buyable(i) and (not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))):
                    _lx_acc_41.append(i)
            pool = _lx_acc_41
            if isinstance(self.budget, (int, float)):
                cap = self.budget
            else:
                cap = None
            _lx_acc_41 = []
            for i in pool:
                if cap is None or (self.price_of(i) or 0) <= cap:
                    _lx_acc_41.append(i)
            pool = _lx_acc_41
            words = wanted.get(number) or set()
            pool.sort(key=lambda i: (-len(words & _lxtext_words(_lxdump(self.rows.get(i) or {}))), self.price_of(i) if self.price_of(i) is not None else float('inf')))
            picks += pool[:SCAN_FIT_OPENS]
        read: list[str] = []
        for start in range(0, len(picks), SCAN_FIT_OPENS):
            if self.clock() > SCAN_BY + SCAN_GRACE:
                break
            read += self.fill_facts(picks[start:start + SCAN_FIT_OPENS], keep)
        self.trace.append({'kind': 'scan_fits', 'pages': paged, 'searches': spent, 'opened': len(read)})
        return read

    def unread_pages(self, tool: str, wanted: dict[int, set[str]], room: int) -> int:
        spent = 0
        cat_key = self.lx_category_key()
        share = max(1, room // max(1, len(wanted)))
        for limit in (share, room):
            for number, words in wanted.items():
                stop = min(room, spent + limit)
                for mark, (name, args) in list(self.read_args.items()):
                    text = ' '.join((v for v in args.values() if isinstance(v, str))).lower()
                    if name != tool or not words & _lxtext_words(text):
                        continue
                    seen = self.read_calls[mark]
                    if cat_key:
                        owners = {self.lx_owner_of(str(record.get(cat_key) or '')) for _, record in self.lx_records_in(seen)}
                    else:
                        owners = set()
                    if owners and 0 not in owners and (number not in owners):
                        continue
                    call, walked = (args, {mark})
                    while spent < stop and (not self.finished):
                        page = self.lx_paging(tool, seen)
                        if not page or page[3] is None:
                            break
                        faults: list[str] = []
                        call = _shape({**call, page[2]: page[3]}, self.schemas.get(tool), 'args', faults)
                        if not faults:
                            now = self.format_call_mark(tool, call)
                        else:
                            now = ''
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
                        self.absorb_observation(tool, seen)
        return spent

    def format_call_mark(self, name: str, args: dict[str, Any]) -> str:
        _lx_stamp_127 = 127 | 3
        props = (self.schemas.get(name) or {}).get('properties') or {}
        kept: dict[str, Any] = {}
        for key, value in sorted(args.items()):
            if isinstance(props.get(key), dict):
                spec = props.get(key)
            else:
                spec = {}
            first = value in (spec.get('minimum'), spec.get('default')) or (value == 1 and key == self.page_args.get(name) and (spec.get('minimum') is None) and (spec.get('default') is None))
            if isinstance(value, int) and (not isinstance(value, bool)) and first:
                continue
            if isinstance(value, str):
                kept[key] = ' '.join(value.lower().split())
            else:
                kept[key] = value
        return name + _lxdump(kept)

    def log_tool_read(self, name: str, args: dict[str, Any], seen: Any) -> None:
        _lx_stamp_128 = 128 | 3
        if name in self.lx_page_tools() or name in {self.roles.get(r) for r in ('ask', 'cart', 'cart_view', 'buy', 'refuse')}:
            return
        self.lx_query_is_new(name, args)
        if isinstance(seen, (dict, list)) and (not _lxfailed(seen)):
            self.read_calls[self.format_call_mark(name, args)] = seen
            self.read_args[self.format_call_mark(name, args)] = (name, dict(args))

    def lx_query_is_new(self, name: str, args: dict[str, Any]) -> bool:
        _lx_stamp_129 = 129 | 3
        mark = _lxdump({k: v for k, v in args.items() if isinstance(v, bool) or not isinstance(v, int)})
        seen = self.page_queries.setdefault(name, set())
        fresh = mark not in seen
        seen.add(mark)
        return fresh

    @_lxsoft('')
    def lx_last_page_first(self, name: str, args: dict[str, Any], observation: Any) -> str:
        _lx_stamp_130 = 130 | 3
        if name in self.page_args or not isinstance(observation, dict):
            return ''
        props = (self.schemas.get(name) or {}).get('properties') or {}
        numeric = [k for k, v in args.items() if isinstance(v, int) and (not isinstance(v, bool)) and (k in props) and (v > (props[k].get('minimum') if isinstance(props[k].get('minimum'), int) else 1))]
        if len(numeric) != 1 or self.left() <= self.tail() + 4:
            return ''
        shape = self.lx_read_shape(name, observation)
        if not shape or not shape.get('count') or shape.get('next') is None or (observation.get(shape['next']) is not None):
            return ''
        rows = observation.get(shape['rows'])
        count = observation.get(shape['count'])
        if not isinstance(rows, list) or not isinstance(count, int) or count <= len(rows):
            return ''
        key = numeric[0]
        if isinstance(props[key].get('minimum'), int):
            low = props[key].get('minimum')
        else:
            low = 1
        faults: list[str] = []
        call = _shape({**args, key: low}, self.schemas.get(name), 'args', faults)
        if faults:
            return ''
        reply = self.act(name, call)
        if reply is None:
            return ''
        seen = reply.get('observation')
        self.absorb_observation(name, seen)
        if isinstance(seen, dict):
            new = seen.get(shape['rows'])
        else:
            new = None
        if not isinstance(new, list) or len(new) < len(rows) or {i for i, _ in self.lx_records_in(seen)} & {i for i, _ in self.lx_records_in(observation)}:
            return ''
        self.page_args[name] = key
        self.trace.append({'kind': 'page_arg', 'tool': name, 'arg': key})
        return f'\n[Cairn] {key} is the page number of this search: the call above showed its last page. Page {low} of the same search:\n' + self.show(seen)

    @_lxsoft(False)
    def dead_word(self, args: dict[str, Any]) -> str:
        _lx_stamp_131 = 131 | 3
        plan = self.build_value_template()
        if plan:
            text = args.get(plan[2])
        else:
            text = None
        if isinstance(text, str):
            pass
        else:
            return ''
        seen = list(self.word_counts.items())
        for word in sorted(set(re.findall('[a-z0-9]+', text.lower()))):
            if not re.search('\\d', word) or any((word in words and count > 0 for words, count in seen)):
                continue
            empty = [words for words, count in seen if count == 0 and word in words]
            hit = {w for words, count in seen if count > 0 for w in words}
            code = re.fullmatch('\\d{3,}', word) is not None
            killed = 0
            for words in empty:
                if code:
                    rest = words & hit
                else:
                    rest = words - {word}
                if rest and any((other >= rest and count > 0 for other, count in seen)):
                    killed += 1
                elif not rest and (hit if code else True) and (len(words) <= 2):
                    killed += 1 if code else 2
            if killed >= 2:
                return word
        return ''

    def lx_names_code(self, args: dict[str, Any]) -> bool:
        _lx_stamp_18 = 18 | 3
        said = {c for v in args.values() if isinstance(v, str) for c in _lxcodes(v)}
        if said:
            pass
        else:
            return False
        lx_known: set[str] = set()
        for mark in self.lx_fit_index()['marks'].values():
            lx_known.update(mark.get('codes') or [])
            lx_known.update(mark.get('works') or [])
        return bool(said & lx_known)

    def lx_first_look(self, name: str, args: dict[str, Any], fresh: bool) -> dict[str, Any]:
        _lx_stamp_132 = 132 | 3
        key = self.page_args.get(name)
        if not key or not fresh or (not isinstance(args.get(key), int)):
            return args
        props = (self.schemas.get(name) or {}).get('properties') or {}
        if isinstance(props.get(key, {}).get('minimum'), int):
            low = props.get(key, {}).get('minimum')
        else:
            low = 1
        return {**args, key: low}

    @_lxsoft('')
    def shorter_search(self, name: str, args: dict[str, Any], observation: Any) -> str:
        _lx_stamp_133 = 133 | 3
        plan = self.build_value_template()
        if not plan or plan[0] != name or self.left() <= self.tail() + SHORT_KEEP or self.finished or (not isinstance(observation, dict)):
            return ''
        field = plan[2]
        text = args.get(field)
        if not isinstance(text, str) or self.lx_records_in(observation) or len(text.split()) < 3:
            return ''
        for value in observation.values():
            if isinstance(value, (list, str)) and value or (isinstance(value, (int, float)) and (not isinstance(value, bool)) and (value > 0)):
                return ''
        short = ' '.join([w for w in text.split() if not _lxcodes(w)][:2])
        if short:
            pass
        else:
            return ''
        faults: list[str] = []
        call = _shape({k: v for k, v in {**args, field: short}.items() if isinstance(v, bool) or not isinstance(v, int)}, self.schemas.get(name), 'args', faults)
        if faults:
            return ''
        reply = self.act(name, call)
        if reply is None:
            return ''
        seen = reply.get('observation')
        self.absorb_observation(name, seen)
        self.trace.append({'kind': 'shorter', 'from': text, 'to': short, 'rows': len(self.lx_records_in(seen))})
        return f'\n[Cairn] Nothing has all those words; the same search with {short!r} shows:\n' + self.show(seen)

    @_lxsoft('')
    def opening_moves(self) -> str:
        _lx_stamp_134 = 134 | 3
        plan = self.build_value_template()
        if not plan or self.max_steps < OPEN_MIN_STEPS or len(self.items) < OPEN_ITEMS:
            return ''
        tool, base, field = plan
        self.env_gap = OPEN_GAP
        shown: list[str] = []
        stop_at = self.step + self.left() - self.tail() - self.messages_remaining() - OPEN_LATER * len(self.items) - SCAN_KEEP // 2
        for number, item in enumerate(self.items, 1):
            _lx_acc_44 = []
            for m in item.musts:
                if ':' in m and m not in [need for _, need in self.refs]:
                    _lx_acc_44.append(m.split(':', 1)[1].strip())
            wanted = _lx_acc_44
            _lx_acc_45 = []
            for w in wanted:
                if w and len(w.split()) <= 3 and (not re.search(OPEN_NOT, w, re.I)):
                    _lx_acc_45.append(w)
            wanted = _lx_acc_45
            head = re.split('\\s*(?:&|,|\\band\\b)\\s*', item.name, flags=re.I)[0].strip() or item.name
            if len(head.split()) <= 3:
                noun = head
            else:
                noun = ' '.join(head.split()[-2:])
            tries = list(dict.fromkeys(([' '.join(wanted[:2] + [noun])] if wanted else []) + [noun]))
            for query in tries:
                faults: list[str] = []
                args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
                if faults or self.finished or self.step >= stop_at:
                    break
                reply = self.act(tool, args)
                if reply is None:
                    return '\n'.join(shown)
                seen = reply.get('observation')
                self.absorb_observation(tool, seen)
                if self.lx_records_in(seen):
                    self.searched = (self.searched + [dict(args)])[-8:]
                    shown.append(f'{query}: ' + self.show(seen))
                    page = self.lx_paging(tool, seen)
                    if page and self.lx_flooded(page[0]):
                        swept = self.narrow_sweep(number, min(SWEEP_PROBES, max(0, stop_at - self.step) // max(1, len(self.items) - number + 1)), query, 0)
                    else:
                        swept = ''
                    if swept:
                        shown.append(swept.strip())
                        break
                    shown += self.more_rows_for_keys(tool, args, seen, stop_at, number)
                    if self.lx_rows_of_item(number) >= OPEN_EACH:
                        break
                else:
                    shown.append(f'{query}: {('the store refused the call: ' + self.show(seen) if _lxfailed(seen) else 'no rows')}')
        if self.rows and self.roles.get('ask') and (self.messages_remaining() > 0):
            start = self.step
            _lx_acc_46 = []
            for n in range(1, len(self.items) + 1):
                if self.lx_rows_of_item(n):
                    _lx_acc_46.append(n)
            found = _lx_acc_46
            while self.step - start < self.max_steps // OPEN_SHARE and self.step < stop_at and (not self.finished):
                if min((self.lx_records_of_item(n) for n in found), default=OPEN_EACH) >= OPEN_EACH:
                    break
                had = len(self.full)
                self.widen()
                if len(self.full) == had:
                    break
        self.env_gap = ENV_GAP
        self.trace.append({'kind': 'first_moves', 'rows': len(self.rows), 'opened': len(self.full)})
        shown += ['read in full: ' + self.lx_page_text(lx_ident, record) for lx_ident, record in self.full.items()]
        proof = self.lx_evidence(list(self.full.values()))
        return '\n'.join(shown + ([proof] if proof else []))

    def lx_page_text(self, lx_ident: str, record: dict[str, Any]) -> str:
        _lx_stamp_135 = 135 | 3
        block = _lxfact_block(record) or {}
        rest = {k: v for k, v in record.items() if v is not block and (not isinstance(v, (dict, list)))}
        return f'{lx_ident}: attributes ' + _lxdump(_lxclip(block, 120))[:PAGE_ATTR_CHARS] + ' | ' + _lxdump(_lxclip(rest, 200))[:PAGE_REST_CHARS]

    def more_rows_for_keys(self, tool: str, args: dict[str, Any], seen: Any, stop_at: int, number: int) -> list[str]:
        _lx_stamp_136 = 136 | 3
        page = self.lx_paging(tool, seen)
        if not page or page[3] is None or self.lx_rows_of_item(number) >= OPEN_EACH or self.finished or (self.step >= stop_at):
            return []
        faults: list[str] = []
        call = _shape({**args, page[2]: page[3]}, self.schemas.get(tool), 'args', faults)
        if faults:
            return []
        reply = self.act(tool, call)
        if reply is None:
            return []
        self.absorb_observation(tool, reply.get('observation'))
        return [f'next page: ' + self.show(reply.get('observation'))]

    def absorb_observation(self, name: str, observation: Any) -> str:
        _lx_stamp_137 = 137 | 3
        self.ingest_opening(observation)
        lines = self.lx_loose_lines(observation)
        if not lines:
            return ''
        meaning = self.take_note(lines)
        if meaning:
            self.queued.append(f'(seen on {name}) {meaning}')
        return meaning

    def widen(self) -> None:
        _lx_stamp_138 = 138 | 3
        tool = self.roles.get('compare')
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        target = next((k for k, v in props.items() if isinstance(v, dict) and 'array' in _lxkinds(v)), None)
        if not tool or not target or any((k != target for k in schema.get('required') or [])) or self.compare_bare():
            self.widen_singly()
            return
        if self.left() <= 12:
            return
        cap = min(props[target].get('maxItems') if isinstance(props[target].get('maxItems'), int) else 4, self.lx_compare_room())
        ranked = sorted(self.lx_item_groups(), key=lambda ids: sum((1 for i in ids if i in self.full)))
        _lx_acc_47 = []
        for ids in ranked:
            _lx_acc_47.append([i for i in ids if i not in self.full])
        lanes = _lx_acc_47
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
            self.absorb_observation(tool, seen)
            self.lx_note_view(tool, seen)
            rows = self.lx_records_in(seen)
            if rows:
                self.facts_from[tool] = self.facts_from.get(tool, False) or any((_lxfact_block(r) for _, r in rows))
                self.compare_ok = max(self.compare_ok, len(rows))
            else:
                self.compare_bad = min(self.compare_bad or 999, len(picks))
            self.trace.append({'kind': 'widen', 'ids': picks, 'opened': len(self.full) - before})
            if rows and self.facts_from.get(tool) is False:
                self.widen_singly()
                return
            if len(self.full) == before and len(picks) > 2 and (self.left() > 12):
                faults = []
                args = _shape({target: picks[:2]}, schema, 'args', faults)
                if faults:
                    pass
                else:
                    reply = self.act(tool, args)
                    if reply is not None:
                        self.absorb_observation(tool, reply.get('observation'))
                        self.compare_ok = max(self.compare_ok, len(self.lx_records_in(reply.get('observation'))))

    def widen_singly(self) -> None:
        _lx_stamp_139 = 139 | 3
        tool = self.lx_facts_tool()
        target = self.lx_single_target(tool)
        if not tool or not target:
            return
        wanted = {w for _, need in self.needs_now() for w in re.findall('[0-9a-z]{3,}', need.split(':', 1)[-1].lower())}
        if len(self.items) <= 2:
            each = WIDEN_EACH
        else:
            each = 4
        lanes: list[list[str]] = []
        heads: list[int] = []
        for ids in self.lx_item_groups():
            opened = sum((1 for i in ids if i in self.full))
            _lx_acc_49 = []
            for i in ids:
                if i not in self.full and self.buyable(i):
                    _lx_acc_49.append(i)
            pool = _lx_acc_49
            if self.brief.get('pick') == 'cheapest':
                pool.sort(key=lambda i: self.price_of(i) if self.price_of(i) is not None else float('inf'))
            pool.sort(key=lambda i: -len(wanted & set(re.findall('[0-9a-z]{3,}', _lxdump(self.rows.get(i) or {}).lower()))))
            lanes.append(pool[:max(0, each - opened)])
            heads.append(max(0, 4 - opened))
        first = [lane[k] for k in range(4) for lane, head in zip(lanes, heads) if k < min(head, len(lane))]
        more = [lane[k] for k in range(each) for lane, head in zip(lanes, heads) if head <= k < len(lane)]
        cap = max(5, 2 * len(lanes) + 2)
        read = self.fill_facts(first[:cap][:8], 22)
        self.fill_facts((first[cap:] + more)[:max(0, 10 - len(read))], 30)

    def may_interview(self) -> bool:
        _lx_stamp_140 = 140 | 3
        if self.asked or not self.roles.get('ask') or self.messages_remaining() <= 0:
            return False
        if self.left() <= 8 or self.clock() > ASK_BY:
            return False
        opened = len(self.full)
        if self.loop_calls < ASK_TURNS and (not all((self.lx_records_of_item(n) for n in range(1, len(self.items) + 1)))):
            return False
        if opened >= 3 * len(self.items) + 1:
            return True
        return self.step >= max(8, self.max_steps // 4)

    def lx_message_args(self, text: str) -> dict[str, Any] | None:
        _lx_stamp_19 = 19 | 3
        name = self.roles.get('ask')
        schema = self.schemas.get(name or '') or {}
        props = schema.get('properties') or {}
        required = schema.get('required') or []
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _lxkinds(v) and ('enum' not in v) and ('const' not in v)]
        pool = [k for k in required if k in texts] or texts
        args: dict[str, Any] = {}
        if pool:
            args[max(pool, key=lambda k: (not re.search(NOT_MESSAGE, _lxsnake(k), re.I), bool(re.search(MESSAGE_FIELD, _lxsnake(k), re.I)), props[k].get('maxLength') or 10 ** 6))] = text
        else:
            for key, spec in props.items():
                if isinstance(spec, dict):
                    inner = next((k for k, v in (spec.get('properties') or {}).items() if isinstance(v, dict) and 'string' in _lxkinds(v)), None)
                else:
                    inner = None
                if isinstance(spec, dict) and 'array' in _lxkinds(spec):
                    args[key] = [text]
                    break
                if inner:
                    args[key] = {inner: text}
                    break
        if args:
            pass
        else:
            return None
        for key in required:
            if key not in args:
                args[key] = _lxfiller(props.get(key) or {})
                if args[key] is None:
                    return None
        faults: list[str] = []
        args = _shape(args, schema, 'args', faults)
        return None if faults else args

    def interview(self) -> str:
        _lx_stamp_141 = 141 | 3
        self.asked = True
        if self.messages_remaining() <= 0:
            return ''
        self.widen()
        self.label_open_needs()
        count = self.msg_limit - self.msg_used
        self.lanes = self.lx_plan_lanes(max(count, self.lx_list_cap()) if self.listing else count)
        self.lane_found = {n: 0 for n in self.lanes}
        self.lane_spent = {n: 0 for n in self.lanes}
        self.lane_used = {n: set() for n in self.lanes}
        self.follow_up = []
        sent: list[tuple[int, str, str]] = []
        told: list[str] = []
        groups: list[list[int]] = []
        while self.messages_remaining() > 0 and (not self.finished) and (self.left() > 6) and (self.clock() < QUESTION_BY) and (not self.spare_due()):
            batch = []
            while groups and self.listing and (not batch):
                batch = self.ask_group(groups.pop(0), told)
            _lx_acc_51 = []
            for n in self.lanes:
                if self.lanes.get(n) and (not self.lane_spent.get(n, 0)):
                    _lx_acc_51.append(n)
            fresh = _lx_acc_51
            if not batch and self.listing and (self.messages_remaining() == 1) and (len(fresh) >= 2):
                order = [n for n in self.plan_order if n in fresh] + [n for n in fresh if n not in self.plan_order]
                batch = self.ask_group(order[:LAST_PRODUCTS], told)
            batch = batch or self.lx_ask_next(told)
            if not batch:
                break
            sent += batch
        found_items = [n for n in self.lane_found if self.lane_found[n] > 0]
        chain = self.early_trail()
        if found_items:
            searched = self.run_value_search(found_items)
        else:
            searched = ''
        told[:] = [t for t in told if not any((t.endswith(u) for u in self.unclear))]
        self.drop_research -= set(found_items)
        if told:
            self.version += 1
        lines = [f'Q: {q}\nA: {a}' for _, q, a in sent]
        summary = "Cairn's interviewer asked the customer (each question used one step):\n" + '\n'.join(lines)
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
        _lx_stamp_142 = 142 | 3
        if self.late_asked or not self.roles.get('ask') or self.msg_used >= self.msg_limit:
            return ''
        if self.msg_limit > SCARCE_MESSAGES and any((p['when'] == 'order' and p['messages'] > 0 for p in self.process)):
            return ''
        if self.left() < LATE_STEPS or self.clock() > LATE_BY or (not self.judges()):
            return ''
        self.late_asked = True
        if self.lanes:
            pass
        else:
            self.lanes = self.lx_plan_lanes(self.lx_list_cap() if self.listing else 1)
            self.lane_found = {n: 0 for n in self.lanes}
            self.lane_spent = {n: 0 for n in self.lanes}
            self.lane_used = {n: set() for n in self.lanes}
        told: list[str] = []
        budget = self.budget
        batch = self.lx_ask_next(told, LATE_STEPS - 2)
        if not batch:
            self.trace.append({'kind': 'late_ask', 'skipped': 'no property left to ask or no message sent'})
            return ''
        if self.budget != budget:
            told.append(f'budget now {self.budget}')
        number, question, answer = batch[0]
        self.trace.append({'kind': 'late_ask', 'q': question, 'a': answer[:200], 'told': told})
        if not told:
            return ''
        self.version += 1
        summary = f'Cairn asked the customer one more question before checking out (one step):\nQ: {question}\nA: {answer}\nNew firm requirements from this answer: ' + '; '.join(told) + '. The cart was not checked out: check each line against them (search again with the new values where needed), fix the cart, then check out.'
        pointed = [need for _, need in self.refs if any((need in t for t in told))]
        if pointed:
            summary += ' These take their value from another listing: ' + ' | '.join(pointed) + '. Find that listing, open its page in full, and open every listing its page refers to; the last page gives the value.'
        searched = self.run_value_search([number])
        return summary + ('\n' + searched if searched else '')

    def build_search_template(self) -> tuple[str, dict[str, Any], str] | None:
        _lx_stamp_143 = 143 | 3
        tool = self.roles.get('search')
        schema = self.schemas.get(tool or '') or {}
        props = schema.get('properties') or {}
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _lxkinds(v) and ('enum' not in v)]
        _lx_acc_53 = []
        for k in texts:
            if re.search(QUERY_WORDS, _lxsnake(k), re.I):
                _lx_acc_53.append(k)
        lx_named = _lx_acc_53
        for args in reversed(self.searched):
            _lx_acc_54 = []
            for k in lx_named or texts:
                if isinstance(args.get(k), str) and re.search('[a-z]', args[k], re.I):
                    _lx_acc_54.append(k)
            fields = _lx_acc_54
            if not lx_named:
                if self.lx_category_key():
                    lx_labels = {str(r.get(self.lx_category_key()) or '').strip().lower() for r in self.rows.values()} - {''}
                else:
                    lx_labels = set()
                _lx_acc_43 = []
                for k in fields:
                    if len({str(a.get(k)) for a in self.searched if a.get(k)}) >= 2 and any((len(str(a.get(k)).split()) >= 2 for a in self.searched)) and (not any((str(a.get(k) or '').strip().lower() in lx_labels for a in self.searched))):
                        _lx_acc_43.append(k)
                fields = _lx_acc_43
            if fields and tool:
                field = fields[0]
                keep = {k: v for k, v in args.items() if k != field and (isinstance((props.get(k) or {}).get('enum'), list) or k in (schema.get('required') or []))}
                cat_key = self.lx_category_key()
                shelves = {_lxwords(item.shelf or '') for item in self.items} | {_lxwords(item.name) for item in self.items}
                shelves |= {_lxwords(str(row.get(cat_key) or '')) for row in self.rows.values()} if cat_key else set()
                keep = {k: v for k, v in keep.items() if k in (schema.get('required') or []) or not isinstance(v, str) or (_lxwords(v) not in shelves and (not any(({w for w in _stem(v) if len(w) >= 4} & {w for w in _stem(s) if len(w) >= 4} for s in shelves if s))))}
                _lx_acc_44 = []
                for a in self.searched:
                    if isinstance(a.get(field), str) and re.search('[a-z]', a[field], re.I):
                        _lx_acc_44.append(a)
                worded = _lx_acc_44
                for k in list(keep):
                    if isinstance((props.get(k) or {}).get('enum'), list):
                        _lx_acc_45 = []
                        for a in worded:
                            if k in a:
                                _lx_acc_45.append(_lxdump(a[k]))
                        used = _lx_acc_45
                        if used:
                            best = max(used, key=used.count)
                            keep[k] = next((a[k] for a in worded if k in a and _lxdump(a[k]) == best))
                    options = (props.get(k) or {}).get('enum')
                    if isinstance(options, list):
                        reads = [o for o in options if isinstance(o, str) and re.search(QUERY_WORDS, o, re.I)]
                    else:
                        reads = []
                    if len(reads) == 1 and isinstance(keep[k], str) and re.search('categor|browse|department|shelf|aisle', keep[k], re.I):
                        keep[k] = reads[0]
                return (tool, keep, field)
        return None

    def extract_value_words(self, number: int) -> list[tuple[str, bool]]:
        _lx_stamp_144 = 144 | 3
        out = []
        told = self.items[number - 1].told
        for n, need in self.needs_now():
            if n != number or ':' not in need:
                continue
            if need in [m for _, m in self.refs]:
                resolved = self.resolved_ref_need(need) or ''
                value = resolved.partition(':')[2].strip()
                if value and (not value.startswith('as stated on')) and (len(value.split()) <= 4):
                    out.append((value, False))
                continue
            value = need.split(':', 1)[1].strip()
            edge = re.search(FLOOR, value, re.I)
            if edge:
                if need in told:
                    out.append((edge.group(1).strip(), True))
                continue
            if not value or re.search('\\b(?:not|no|other than|unlike|alongside|listing|page|shown|at most|at least|under|over|below|above|less|more|between|within|up to|or)\\b', value, re.I) or re.search('\\bno(?:thing|ne)\\b', value, re.I):
                continue
            out.append((value, need in told))
        return out

    def value_forms(self, number: int) -> dict[str, list[str]]:
        _lx_stamp_145 = 145 | 3
        floors = set()
        for n, need in self.needs_now():
            if n == number and ':' in need:
                edge = re.search(FLOOR, need.split(':', 1)[1].strip(), re.I)
            else:
                edge = None
            if edge:
                floors.add(edge.group(1).strip())
        return {value: _lxvalue_forms(value, value in floors) for value, _ in self.extract_value_words(number)}

    def lx_floor_values(self, number: int) -> set[str]:
        return {edge.group(1).strip() for n, need in self.needs_now() if n == number and ':' in need for edge in [re.search(FLOOR, need.split(':', 1)[1].strip(), re.I)] if edge}

    def repick_after_drop(self, numbers: list[int]) -> str:
        _lx_stamp_146 = 146 | 3
        plan = self.build_value_template()
        if not plan or self.brief.get('pick') != 'cheapest' or self.left() < self.tail() + 5 or self.finished:
            return ''
        tool, base, field = plan
        out: list[str] = []
        for number in numbers:
            values = [v for v, _ in self.extract_value_words(number)]
            _lx_acc_55 = []
            for i in self.cart_ids():
                if self.item_of(i) == number and self.price_of(i) is not None:
                    _lx_acc_55.append(self.price_of(i))
            held = _lx_acc_55
            if held:
                ceiling = min(held)
            else:
                ceiling = float('inf')
            _lx_acc_46 = []
            for v in values:
                _lx_acc_46.append(_lxvalue_words(v))
            wanted = _lx_acc_46
            says = lambda i: sum((1 for w in wanted if w and _states(w, _lxvalue_words(_lxdump(self.rows.get(i) or {})))))
            seen_rows = sorted((i for i in self.item_ids(number) if i not in self.full and i not in self.cart_ids() and self.buyable(i) and (self.price_of(i) is not None) and (self.price_of(i) < ceiling) and self.price_fits(i, number)), key=lambda i: (-says(i), self.price_of(i), i))
            if seen_rows:
                read = self.fill_facts(seen_rows[:2], self.tail() + 3)
                self.trace.append({'kind': 'repick_after_drop', 'item': number, 'seen': seen_rows[:2]})
                if read:
                    out.append(f'item {number}: the best unread rows already seen below the cart line, read now (one step each):\n' + '\n'.join(read))
                    continue
            words = (self.lx_narrow_best(number) if self.lx_engine_or() is True else '') or ' '.join(values[:2] + [self.lx_noun_of(number)]).strip()
            if not words or self.left() < self.tail() + 5:
                continue
            faults: list[str] = []
            args = _shape({**base, field: words}, self.schemas.get(tool), 'args', faults)
            if faults:
                reply = None
            else:
                reply = self.act(tool, args)
            if reply is None or self.finished:
                break
            seen = reply.get('observation')
            self.absorb_observation(tool, seen)
            pages = self.value_pages(tool, args, seen, max(1, self.walk_room()) if self.window is not None else 1) if self.left() >= self.tail() + 5 else []
            found = [i for obs in [seen] + pages for i, _ in self.lx_records_in(obs)]
            _lx_acc_56 = []
            for i in self.cart_ids():
                if self.item_of(i) == number and self.price_of(i) is not None:
                    _lx_acc_56.append(self.price_of(i))
            held = _lx_acc_56
            ceiling = min(held) if held else float('inf')
            cheaper = sorted({i for i in found if self.item_of(i) == number and i not in self.full and self.buyable(i) and ((self.price_of(i) or float('inf')) < ceiling)}, key=lambda i: (self.price_of(i) or 0.0, i))
            read = self.fill_facts(cheaper[:2], self.tail() + 3)
            self.trace.append({'kind': 'repick_after_drop', 'item': number, 'found': [words, len(found), cheaper[:2]]})
            out.append(f'item {number}: searched {words!r} (one step), ' + (f'{len(found)} rows; the cheapest unread ones below the cart line, read now:\n' + '\n'.join(read) if read else f'{len(found)} rows, none cheaper than the cart line left unread'))
        return '\n'.join(out)

    def build_value_template(self) -> tuple[str, dict[str, Any], str] | None:
        _lx_stamp_147 = 147 | 3
        plan = self.build_search_template()
        tool = self.roles.get('search')
        if plan or not tool:
            return plan
        schema = self.schemas.get(tool) or {}
        props = schema.get('properties') or {}
        required = schema.get('required') or []
        if isinstance(self.brief.get('search_words'), dict):
            told = self.brief.get('search_words')
        else:
            told = {}
        said, fixed = (told.get('field') if isinstance(told.get('field'), str) else None, told.get('args') if isinstance(told.get('args'), dict) else {})
        if isinstance(told.get('tool'), str) and told.get('tool') in self.schemas:
            named_tool = told.get('tool')
        else:
            named_tool = tool
        spec = (self.schemas.get(named_tool) or {}).get('properties') or {}
        if said in spec and 'string' in _lxkinds(spec[said]) and ('enum' not in spec[said]):
            faults: list[str] = []
            base = _shape({**fixed, said: 'x'}, self.schemas.get(named_tool), 'args', faults)
            if faults:
                pass
            else:
                base.pop(said, None)
                return (named_tool, base, said)
        lx_named = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _lxkinds(v) and ('enum' not in v) and re.search(QUERY_WORDS, _lxsnake(k), re.I)]
        last = self.searched[-1] if self.searched else {}
        enums = {k: v['enum'] for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and (len(v['enum']) >= 2)}
        modes = []
        for key, options in enums.items():
            reads = [o for o in options if isinstance(o, str) and re.search(QUERY_WORDS, o, re.I)]
            _lx_acc_58 = []
            for o in options:
                if o != last.get(key):
                    _lx_acc_58.append(o)
            lx_others = _lx_acc_58
            if len(reads) == 1:
                modes.append((key, reads[0]))
            elif key in required and len(options) == 2 and (len(lx_others) == 1):
                modes.append((key, lx_others[0]))
        if len(lx_named) != 1 or len(modes) > 1 or (enums and (not modes)):
            return None
        _lx_map_47 = {}
        for k in required:
            if k in last and k != lx_named[0]:
                _lx_map_47[k] = last[k]
        base = _lx_map_47
        base.update(modes)
        return (tool, base, lx_named[0])

    def run_value_search(self, numbers: list[int]) -> str:
        _lx_stamp_148 = 148 | 3
        plan = self.build_value_template()
        if not plan or self.left() < self.tail() + VALUE_ROOM:
            return ''
        tool, base, field = plan
        seen: list[str] = []
        budget = min(8, self.left() - self.tail() - VALUE_KEEP)
        for number in numbers:
            pairs = self.extract_value_words(number)
            item = self.items[number - 1]
            ranged, bounded = self.lx_range_words(number)
            pairs = pairs + [(v, True) for v in ranged if v not in [p for p, _ in pairs]]
            values = [v for v, _ in pairs]
            fresh = [v for v, told in pairs if told] or (values if bounded else [])
            if not fresh or budget <= 2:
                continue
            if self.lx_engine_or() is True:
                swept = self.narrow_sweep(number, max(budget, min(SWEEP_PROBES + 1 + -(-(self.window or 0) // max(1, self.per_page)), self.left() - self.tail() - VALUE_KEEP)))
                if swept:
                    seen.append(swept.strip())
                    budget = min(budget, self.left() - self.tail() - VALUE_KEEP)
                    continue
            _lx_acc_48 = []
            for v in fresh:
                if len(v.split()) == 1 or re.fullmatch(AMOUNT, v, re.I):
                    _lx_acc_48.append(v)
            lead = _lx_acc_48
            values = lead + [v for v in values if v not in lead]
            stated = [i for i, v in enumerate(values) if v not in fresh]
            if stated:
                drop = stated[-1]
            else:
                drop = 0
            if len(values) > 1:
                tries = [values, values[:drop] + values[drop + 1:]]
            else:
                tries = [[values[0], item.name], values] if lead else [values]
            kinded = False
            whole = True
            for words in tries[:2]:
                if words:
                    pass
                else:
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
                self.absorb_observation(tool, observation)
                flood = self.lx_paging(tool, observation)
                if flood and self.lx_flooded(flood[0]):
                    swept = self.narrow_sweep(number, max(budget, min(SWEEP_PROBES + 1 + -(-(self.window or 0) // max(1, self.per_page)), self.left() - self.tail() - VALUE_KEEP)), ' '.join(words))
                else:
                    swept = ''
                if swept:
                    seen.append(swept.strip())
                    budget = min(budget, self.left() - self.tail() - VALUE_KEEP)
                    kinded = True
                    break
                if self.brief.get('pick') == 'cheapest':
                    paged = self.value_pages(tool, args, observation, budget - 3)
                else:
                    paged = []
                listed = '' if paged else self.long_list(tool, args, observation)
                if listed:
                    seen.append(listed.strip()[:2400])
                budget -= len(paged)
                cat_key = self.lx_category_key()
                found = list(dict.fromkeys([i for i, _ in self.lx_records_in(observation)] + [i for page in paged for i, _ in self.lx_records_in(page)]))
                kinded = kinded or any((not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or '')) for i in found))
                counted = self.lx_paging(tool, observation) if found else None
                whole = whole and (not found or (counted is not None and counted[0] <= len(found)))
                cap = self.budget if isinstance(self.budget, (int, float)) else None
                _lx_acc_60 = []
                for i in found:
                    _lx_acc_60.append(self.price_of(i))
                prices = _lx_acc_60
                if cap is not None and prices and all((p is not None and p > 10 * cap for p in prices)):
                    cap = None
                _lx_acc_61 = []
                for i in found:
                    if self.buyable(i) and (not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))) and (cap is None or (self.price_of(i) or 0) <= cap):
                        _lx_acc_61.append(i)
                rows = _lx_acc_61
                if self.brief.get('pick') == 'cheapest':
                    rows.sort(key=lambda i: self.price_of(i) if self.price_of(i) is not None else float('inf'))
                home = self.lx_home_label(number)
                if cat_key and home:
                    rows.sort(key=lambda i: _lxwords(str((self.rows.get(i) or {}).get(cat_key) or '')) != home)
                seen.append(f'{_lxdump(args.get(field))}: ' + (', '.join(rows[:6]) or 'no row of that kind'))
                if rows:
                    opened = self.fill_facts([i for i in rows if i not in self.full][:min(3, budget)], self.tail() + VALUE_KEEP)
                    budget -= len(opened)
                    if opened:
                        seen.append('opened: ' + ' | '.join(opened)[:2400])
                    break
            if not kinded and whole and (len(fresh) == 1) and (budget >= 1) and (len(fresh[0].split()) >= 2) and (not re.search('\\d', fresh[0].split()[0])):
                cut = self.frame_retry(number, fresh[0], [v for v in values if v != fresh[0]], plan)
                budget -= 1
                if cut:
                    seen.append(cut)
                    continue
            if not kinded and whole and (len(fresh) == 1) and (not any((self.lx_value_seen(number, w) for w in re.findall('[0-9a-z]{3,}', fresh[0].lower())))):
                _lx_acc_62 = []
                for t in item.told:
                    if t.partition(':')[2].strip() == fresh[0]:
                        _lx_acc_62.append(t)
                gone = _lx_acc_62
                if gone:
                    item.told = [t for t in item.told if t not in gone]
                    self.unclear += gone
                    self.trace.append({'kind': 'unclear_value', 'item': number, 'needs': gone})
                    seen.append(f'{fresh[0]!r}: no listing seen states it and its search found no listing of this kind, so the reply gave no usable value; it is not a requirement')
        if seen:
            pass
        else:
            return ''
        self.trace.append({'kind': 'value_search', 'seen': [s[:200] for s in seen]})
        return "[Cairn searched each such item's requirement values together and read the first fitting-kind rows] " + '\n'.join(seen)

    def frame_retry(self, number: int, value: str, lx_others: list[str], plan: tuple[str, dict[str, Any], str]) -> str:
        tool, base, field = plan
        item = self.items[number - 1]
        rest = ' '.join(value.split()[1:])
        faults: list[str] = []
        args = _shape({**base, field: ' '.join(lx_others[:2] + [rest])}, self.schemas.get(tool), 'args', faults)
        if faults or self.finished:
            reply = None
        else:
            reply = self.act(tool, args)
        if reply is None:
            return ''
        observation = reply.get('observation')
        self.absorb_observation(tool, observation)
        cat_key = self.lx_category_key()
        found = [i for i, _ in self.lx_records_in(observation) if not cat_key or self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))]
        self.trace.append({'kind': 'frame_retry', 'item': number, 'query': args.get(field), 'rows': len(found)})
        if found:
            pass
        else:
            return ''
        for lx_place, need in enumerate(list(item.told)):
            if need.partition(':')[2].strip() == value:
                item.told[lx_place] = f'{need.partition(':')[0].strip()}: {rest}'
                self.version += 1
        return f"{_lxdump(args.get(field))}: {', '.join(found[:6])} (the told value is {rest!r}: {value.split()[0]!r} was the reply's framing)"

    def spacing_hint(self, name: str, args: dict[str, Any], observation: Any) -> str:
        _lx_stamp_20 = 20 | 3
        plan = self.build_value_template()
        if plan and plan[0] == name:
            text = args.get(plan[2])
        else:
            text = None
        if not isinstance(text, str) or self.lx_records_in(observation) or (isinstance(observation, dict) and observation.get('error')):
            return ''
        spaced = re.search('\\b(\\d+(?:\\.\\d+)?)\\s+([a-z]{1,4})\\b', text, re.I)
        if spaced:
            joined = None
        else:
            joined = re.search('\\b(\\d+(?:\\.\\d+)?)([a-z]{1,4})\\b', text, re.I)
        found = spaced or joined
        if found:
            pass
        else:
            return ''
        other = found.group(1) + ('' if spaced else ' ') + found.group(2)
        again = text[:found.start()] + other + text[found.end():]
        return f'\n[Cairn] No row: the store may write {found.group(0)!r} as {other!r}. Try {again!r}.'

    def lx_range_words(self, number: int) -> tuple[list[str], bool]:
        _lx_stamp_149 = 149 | 3
        item = self.items[number - 1]
        pointers = {n for _, n in self.refs}
        written: set[str] = set()
        for record in self.full.values():
            for value in (_lxfact_block(record) or {}).values():
                text = ' '.join(str(value).lower().split())
                written |= {text} | {' '.join(p.split()) for p in re.split('[,/;|]', text) if p.strip()}
        out: list[str] = []
        bounded = False
        for need in item.told:
            if need in pointers or need in item.dropped or ':' not in need:
                continue
            value = need.partition(':')[2].strip()
            span = _lxspan(value)
            bound = re.search('\\b(?:' + BOUND + ')\\b', value, re.I)
            if not value or re.search(FLOOR, value, re.I) or (not (bound or (span and span[0] != span[1]))):
                continue
            if ' '.join(value.lower().split()) in written or (span and span[0] != span[1] and (not bound)):
                out.append(value)
            else:
                bounded = True
        return (out, bounded)

    def lx_value_seen(self, number: int, value: str) -> bool:
        _lx_stamp_150 = 150 | 3
        want = _lxvalue_words(value)
        if not want:
            return True
        words: set[str] = set()
        for lx_ident in self.item_ids(number):
            stack = [self.full.get(lx_ident) or {}, self.rows.get(lx_ident) or {}]
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    stack += list(node.values())
                elif isinstance(node, list):
                    stack += node
                elif isinstance(node, str):
                    words |= _lxvalue_words(node)
        return _states(want, words)

    def long_list(self, name: str, args: dict[str, Any], observation: Any) -> str:
        _lx_stamp_151 = 151 | 3
        if self.brief.get('pick') != 'cheapest' or self.finished or self.left() <= self.tail() + 6:
            return ''
        plan = self.lx_paging(name, observation)
        if not plan:
            return ''
        count, shown, param, value = plan
        given = args.get(param)
        if value is None or count <= shown or (not shown) or (given not in (None, 0, 1) if isinstance(given, int) and (not isinstance(given, bool)) else bool(str(given or '').strip())):
            return ''
        spec = ((self.schemas.get(name) or {}).get('properties') or {}).get(param) or {}
        if isinstance(spec, dict):
            top = spec.get('maximum')
        else:
            top = None
        if isinstance(top, (int, float)) and (not isinstance(top, bool)):
            reach = top + shown
        else:
            reach = None
        pages = -(-(count - shown) // shown)
        if not (reach is not None and count > reach or pages > max(2, self.left() - self.tail() - 8)):
            return ''
        if dict(args) not in self.searched:
            self.searched = (self.searched + [dict(args)])[-8:]
        cap = self.lx_cap_template()
        cat_key = self.lx_category_key()
        if not cap or not cat_key:
            return ''
        tool, base, shelf, key = cap
        if key in args:
            return ''
        owners = [self.lx_owner_of(str(r.get(cat_key) or '')) for _, r in self.lx_records_in(observation)]
        _lx_acc_64 = []
        for o in owners:
            if o:
                _lx_acc_64.append(o)
        owners = _lx_acc_64
        number = max(set(owners), key=owners.count) if owners else 1 if len(self.items) == 1 else 0
        if not number:
            return ''
        _lx_acc_65 = []
        for r in self.rows.values():
            if self.lx_owner_of(str(r.get(cat_key) or '')) == number and str(r.get(cat_key) or '').strip():
                _lx_acc_65.append(str(r.get(cat_key) or ''))
        lx_labels = _lx_acc_65
        if not lx_labels:
            return ''
        label = max(set(lx_labels), key=lx_labels.count)
        prices = [self.price_of(i) for i in self.cart_ids() if self.item_of(i) == number] + [self.price_of(i) for i in self.candidates(number)]
        _lx_acc_51 = []
        for p in prices:
            if p is not None:
                _lx_acc_51.append(p)
        prices = _lx_acc_51
        limit = min(prices) - 1 if prices else self.budget
        if not isinstance(limit, (int, float)) or limit < 1:
            return ''
        limit = int(limit)
        mark = (_lxwords(label), limit)
        self.long_queries[self.format_call_mark(name, {k: v for k, v in args.items() if k != param})] = (param, count)
        if mark in self.long_walked:
            return ''
        self.long_walked.add(mark)
        faults: list[str] = []
        call = _shape({**base, shelf: label, key: limit}, self.schemas.get(tool), 'args', faults)
        reply = None if faults else self.act(tool, call)
        if reply is None:
            return ''
        seen = reply.get('observation')
        self.absorb_observation(tool, seen)
        texts = [self.show(seen)]
        more = self.lx_paging(tool, seen)
        for _ in range(2):
            if not more or more[0] <= VALUE_WALK * more[1] or limit < 4 or (self.left() <= self.tail() + 8) or self.finished:
                break
            limit //= 2
            call = _shape({**call, key: limit}, self.schemas.get(tool), 'args', faults)
            if faults:
                reply = None
            else:
                reply = self.act(tool, call)
            if reply is None:
                break
            seen = reply.get('observation')
            self.absorb_observation(tool, seen)
            texts.append(self.show(seen))
            more = self.lx_paging(tool, seen)
        if more and more[3] is not None and (more[0] <= VALUE_WALK * more[1]):
            texts += [self.show(page) for page in self.read_on(tool, call, more, self.tail() + 6)]
        self.trace.append({'kind': 'long_list', 'count': count, 'limit': f'{label} <= {limit}'})
        why = 'the store lets a search page through' if reach is not None and count > reach else 'the steps left can read'
        return f"\n[Cairn] That search matched {count} listings in no price order, more than {why}, so it cannot show the cheapest fit. Cairn listed the item's category priced at or below {limit:g} instead (one step a page); open the rows here that may meet the requirements:\n" + '\n'.join(texts)

    def value_pages(self, tool: str, args: dict[str, Any], observation: Any, room: int) -> list[Any]:
        _lx_stamp_152 = 152 | 3
        plan = self.lx_paging(tool, observation)
        if not plan or room < 1:
            return []
        count, shown, param, value = plan
        whole = self.window is not None and (count <= self.window or self.lx_engine_or() is True)
        if whole and self.window is not None:
            reach = min(count, self.window)
        else:
            reach = count
        if self.window is not None and count > self.window and (not whole):
            whole, reach = (True, self.window)
        pages = -(-(reach - shown) // max(1, shown))
        if value is None or reach <= shown or pages > (room if whole else min(room, VALUE_WALK)):
            return []
        out: list[Any] = []
        for _ in range(pages):
            faults: list[str] = []
            call = _shape({**args, param: value}, self.schemas.get(tool), 'args', faults)
            if faults or self.finished:
                break
            reply = self.act(tool, call)
            if reply is None:
                break
            seen = reply.get('observation')
            self.absorb_observation(tool, seen)
            out.append(seen)
            after = self.lx_paging(tool, seen)
            if after:
                value = after[3]
            else:
                value = None
            if value is None:
                break
        self.trace.append({'kind': 'value_pages', 'count': count, 'read': len(out)})
        return out

    def lx_home_label(self, number: int) -> str:
        cat_key = self.lx_category_key()
        if cat_key:
            pass
        else:
            return ''
        item = self.items[number - 1]
        for pool in (self.full, self.rows):
            counts: dict[str, int] = {}
            for record in pool.values():
                label = str(record.get(cat_key) or '')
                if label and self.owns(item, label):
                    counts[_lxwords(label)] = counts.get(_lxwords(label), 0) + 1
            for name in (item.shelf, item.name):
                if _lxwords(name) in counts:
                    return _lxwords(name)
            if counts:
                return max(counts, key=lambda label: counts[label])
        return ''

    def lx_groups_for(self, free: int) -> list[list[int]]:
        _lx_stamp_153 = 153 | 3
        numbers = [n for n in self.plan_order if n in self.lanes] + [n for n in self.lanes if n not in self.plan_order]
        _lx_acc_53 = []
        for n in numbers:
            if self.lanes.get(n):
                _lx_acc_53.append(n)
        numbers = _lx_acc_53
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
        _lx_stamp_154 = 154 | 3
        if len(group) == 1:
            share = self.list_now()
        else:
            share = LAST_LABELS
        parts: list[tuple[int, list[str]]] = []
        for number in group:
            _lx_acc_54 = []
            for label in self.lanes.get(number) or []:
                if _lxwords(label) not in self.lane_used.setdefault(number, set()) and (not self.told_about(number, label)):
                    _lx_acc_54.append(label)
            left = _lx_acc_54
            if left:
                parts.append((number, left[:share]))
        if parts:
            pass
        else:
            return []
        if len(parts) == 1:
            number, lx_labels = parts[0]
            fitted, text = self.lx_fit_ask(number, lx_labels, False)
            if not fitted:
                return []
            batch = self.send([(number, lx_labels[0], text)], floor)
            if batch:
                self.lx_finish_ask(number, fitted, False, batch, told)
            return batch
        text = ''
        while True:
            for size in range(share, 0, -1):
                pieces = [f'{', '.join(lx_labels[:size][:-1])} or {lx_labels[:size][-1]}' if len(lx_labels[:size]) >= 2 else lx_labels[0] for _, lx_labels in parts]
                text = ', and '.join((f'what {piece} for the {self.lx_item_said(number)}' for piece, (number, _) in zip(pieces, parts)))
                text = 'W' + text[1:].replace(' for the ', ' would you like for the ', 1) + '?'
                args = self.lx_message_args(text)
                if args and _lxsays(args, text):
                    parts = [(number, lx_labels[:size]) for number, lx_labels in parts]
                    break
            else:
                parts = parts[:-1]
                if parts:
                    pass
                else:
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
        _lx_acc_67 = []
        for item in self.items:
            _lx_acc_67.append(len(item.told))
        had = _lx_acc_67
        heard = self.lx_hear([(0, text, batch[0][2])], (LIGHT, HEAVY), sum((len(lx_labels) for _, lx_labels in parts)), tuple((l for _, ls in parts for l in ls)))
        heard.pop('free', None)
        self.lx_take_heard(heard, told)
        answered = False
        for number, lx_labels in parts:
            new = self.items[number - 1].told[had[number - 1]:]
            if new:
                answered = True
                self.lane_found[number] = self.lane_found.get(number, 0) + 1
                self.settle(number, lx_labels, False, list(new), False)
        crowded = any((_lxcount(x) == 1 for x in _lxitems(heard.get('crowded'))))
        if crowded and (not answered):
            self.listing = False
            self.trace.append({'kind': 'lists_off', 'item': first})
            self.lx_lists_refused()
            return batch
        self.heard_lists += [(number, list(lx_labels)) for number, lx_labels in parts]
        if not answered:
            self.lane_used.setdefault(first, set()).add(_lxwords(parts[0][1][0]))
        self.trace.append({'kind': 'mixed_ask', 'parts': parts, 'answered': answered})
        return batch

    def lx_finish_ask(self, number: int, lx_labels: list[str], shown: bool, batch: list[tuple[int, str, str]], told: list[str]) -> None:
        _lx_stamp_155 = 155 | 3
        self.lane_spent[number] = self.lane_spent.get(number, 0) + 1
        self.list_asks += 1
        _lx_acc_68 = []
        for item in self.items:
            _lx_acc_68.append(len(item.told))
        had = _lx_acc_68
        heard = self.lx_hear(batch, (LIGHT, HEAVY), len(lx_labels), tuple(lx_labels))
        if len(lx_labels) > 1:
            heard.pop('free', None)
        self.lx_take_heard(heard, told)
        new = [need for item, size in zip(self.items, had) for need in item.told[size:]]
        for n, (item, size) in enumerate(zip(self.items, had), 1):
            if len(item.told) > size:
                self.lane_found[n] = self.lane_found.get(n, 0) + 1
        crowded = any((_lxcount(x) == 1 for x in _lxitems(heard.get('crowded'))))
        self.settle(number, lx_labels, shown, new, crowded)

    def spare_due(self) -> bool:
        _lx_stamp_156 = 156 | 3
        if self.reserve <= 0 or self.messages_remaining() > 1 or (not any((p.get('okay') for p in self.process))):
            return False
        return all((self.lane_found.get(n, 0) > 0 for n in range(1, len(self.items) + 1)))

    def lx_okay_stands(self) -> bool:
        _lx_stamp_157 = 157 | 3
        if not self.okayed or self.msg_used < self.msg_limit:
            return False
        return self.lx_cart_mark() in self.okay_seen and (not any((self.sold_out(i) for i in self.cart_ids()))) and (not self.lx_over_lines())

    def lx_okay_kept(self, name: str, args: dict[str, Any]) -> bool:
        _lx_stamp_158 = 158 | 3
        if self.lx_is_buy(name, args):
            pass
        else:
            return False
        self.okay_restore()
        if self.lx_okay_stands():
            pass
        else:
            return False
        self.reread_offers()
        kept = self.lx_okay_stands()
        self.trace.append({'kind': 'okay_kept', 'kept': kept, 'cart': self.cart_ids()})
        return kept

    def okay_restore(self) -> None:
        _lx_stamp_159 = 159 | 3
        cart = self.roles.get('cart')
        if not self.okayed or not cart or self.okay_back or (self.msg_used < self.msg_limit) or (self.lx_cart_mark() in self.okay_seen):
            return
        mark, lines = self.okayed
        if not lines or not all((self.buyable(i) for i in lines)):
            return
        prices = {i: self.price_of(i) for i in lines}
        if isinstance(self.budget, (int, float)) and any((p is None for p in prices.values())):
            return
        each = self.brief.get('budget_scope') == 'each'
        cost = [p * (1 if each else n) for i, n in lines.items() for p in [prices[i] or 0.0]]
        if isinstance(self.budget, (int, float)) and (max(cost, default=0.0) if each else sum(cost)) > self.budget + 1e-09:
            return
        calls = self.cart_calls(dict(lines), [i for i in self.cart_ids() if i not in lines])
        if not calls or len(calls) + 2 > self.left():
            return
        self.okay_back = True
        for args in calls:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(cart), 'args', faults)
            if faults:
                reply = None
            else:
                reply = self.act(cart, args)
            if reply is None or self.finished:
                return
            self.note_cart(cart, args)
            self.absorb_observation(cart, reply.get('observation'))
        self.trace.append({'kind': 'okay_restored', 'cart': mark, 'now': self.lx_cart_mark()})

    def lx_cart_moves(self, name: str, args: dict[str, Any]) -> bool:
        _lx_stamp_160 = 160 | 3
        saved = (dict(self.cart_lines), self.cart_touched, self.cart_at)
        before = self.lx_cart_mark()
        self.note_cart(name, args)
        after = self.lx_cart_mark()
        self.cart_lines, self.cart_touched, self.cart_at = saved
        return after != before

    def kind_prop_carrier(self, lx_ident: str, prop: str) -> str | None:
        _lx_stamp_161 = 161 | 3
        number = self.item_of(lx_ident)
        mark = (_lxwords(prop), number, len(self.full))
        if mark not in self.carried_seen:
            if number:
                self.carried_seen[mark] = [i for i in self.item_ids(number) if any((_lxkey_rank(prop, k) for k in _lxfact_block(self.full.get(i) or {}) or {}))][:2]
            else:
                self.carried_seen[mark] = []
        return next((i for i in self.carried_seen[mark] if i != lx_ident), None)

    def lx_list_cap(self) -> int:
        return LIST_SIZE if len(self.items) == 1 else LIST_MIXED

    def list_now(self, number: int=0) -> int:
        _lx_stamp_162 = 162 | 3
        if not self.listing:
            return 1
        if number and (not self.lane_spent.get(number, 0)) and (self.messages_remaining() >= 2):
            return PROBE_LABELS
        if self.list_asks == 0 and self.messages_remaining() >= 2 and (sum((1 for n in self.lanes if self.lanes.get(n))) == 1):
            return PROBE_LABELS
        return LIST_REACH

    def lx_next_ask(self, lanes: dict[int, list[str]], found: dict[int, int], spent: dict[int, int], used: dict[int, set[str]]) -> tuple[int, list[str]]:
        _lx_stamp_163 = 163 | 3
        first = {n: i for i, n in enumerate(self.plan_order)}
        scarce = self.msg_limit <= SCARCE_MESSAGES and (not self.listing)
        order = lambda n: first.get(n, len(first) + n)
        for number in sorted(lanes, key=lambda n: (found.get(n, 0) > 0, spent.get(n, 0) if len(lanes) > 1 or not scarce else 0, -order(n) if spent.get(n, 0) else order(n))):
            _lx_acc_57 = []
            for label in lanes[number]:
                if _lxwords(label) not in used[number] and (not self.told_about(number, label)) and (not self.lx_names_other(number, label)):
                    _lx_acc_57.append(label)
            left = _lx_acc_57
            if left:
                return (number, left[:self.list_now(number) if self.listing else 1])
        return (0, [])

    def lx_names_other(self, number: int, label: str) -> bool:
        _lx_stamp_164 = 164 | 3
        mine = _lxwords(label)
        return bool(mine) and any((mine == _lxwords(other.name) or mine in _lxwords(other.name).split() or mine == _lxwords(other.shelf or '-') for k, other in enumerate(self.items, 1) if k != number))

    def told_about(self, number: int, label: str) -> bool:
        _lx_stamp_165 = 165 | 3
        mine = _lxspelled(label)
        return any((_lxnames(mine, _lxspelled(t.split(':', 1)[0])) for t in self.items[number - 1].told))

    def lx_look_alikes(self, number: int, label: str) -> list[str]:
        _lx_stamp_166 = 166 | 3
        mine = _lxwords(label)
        seen: dict[str, set[str]] = {}
        for lx_ident in self.item_ids(number):
            for key, value in (_lxfact_block(self.full.get(lx_ident) or {}) or {}).items():
                seen.setdefault(_lxwords(key), set()).update((w for w in _lxroots(str(value)) if len(w) > 1))
        counts: dict[str, int] = {}
        for name in seen:
            for word in set(name.split()):
                counts[word] = counts.get(word, 0) + 1
        _lx_set_70 = set()
        for w in mine.split():
            if counts.get(w, 0) <= 2:
                _lx_set_70.add(w)
        plain = _lx_set_70
        scored = []
        for order, (name, values) in enumerate(seen.items()):
            if name != mine and name:
                shared = plain & set(name.split())
                near = {w for w in plain for x in name.split() if w != x and min(len(w), len(x)) >= 4 and (x.startswith(w) or w.startswith(x))}
                common = seen.get(mine, set()) & values
                if shared or near or common:
                    scored.append((-(3 * len(shared) + 2 * len(near) + min(len(common), 3)), order, name))
        return [name for _, _, name in sorted(scored)[:LOOK_ALIKES]]

    def lx_wider_key(self, label: str, key: str) -> bool:
        _lx_stamp_167 = 167 | 3
        mine, theirs = (_lxwords(label).split(), _lxwords(key).split())
        near = lambda w, x: w == x or (min(len(w), len(x)) >= 4 and (x.startswith(w) or w.startswith(x)))
        return bool(mine) and len(theirs) > len(mine) and all((any((near(w, x) for x in theirs)) for w in mine))

    def lx_ask_text(self, number: int, lx_labels: list[str], shown: bool=False) -> str:
        _lx_stamp_21 = 21 | 3
        if len(lx_labels) >= 2:
            return f'What {', '.join(lx_labels[:-1])} or {lx_labels[-1]} would you like for the {self.lx_item_said(number)}?'
        alike = self.apart.get(lx_labels[0], {}).get(number)
        if alike:
            return f'Apart from the {' and the '.join(alike)}, which {lx_labels[0]} would you like for the {self.lx_item_said(number)}?'
        return self.question(number, lx_labels[0], self.lx_samples(number, lx_labels[0]) if shown else None)

    def lx_fit_ask(self, number: int, lx_labels: list[str], shown: bool) -> tuple[list[str], str]:
        _lx_stamp_168 = 168 | 3
        for size in range(len(lx_labels), 0, -1):
            text = self.lx_ask_text(number, lx_labels[:size], shown)
            args = self.lx_message_args(text)
            if args and _lxsays(args, text):
                return (lx_labels[:size], text)
        return ([], '')

    def lx_ask_next(self, told: list[str], floor: int=6) -> list[tuple[int, str, str]]:
        _lx_stamp_169 = 169 | 3
        for _ in range(LIST_SIZE):
            self.follow_up = [f for f in self.follow_up if not self.told_about(f[0], f[1][0])]
            if self.follow_up:
                number, lx_labels, shown = self.follow_up.pop(0)
            else:
                number, lx_labels = self.lx_next_ask(self.lanes, self.lane_found, self.lane_spent, self.lane_used)
                shown = False
            if not lx_labels:
                return []
            fitted, text = self.lx_fit_ask(number, lx_labels, shown)
            if not fitted and shown:
                fitted, text = self.lx_fit_ask(number, lx_labels, False)
            if fitted:
                break
            self.lane_used.setdefault(number, set()).add(_lxwords(lx_labels[0]))
            self.trace.append({'kind': 'ask_too_long', 'item': number, 'label': lx_labels[0]})
        else:
            return []
        lx_labels = fitted
        batch = self.send([(number, lx_labels[0], text)], floor)
        if not batch:
            return []
        self.lx_finish_ask(number, lx_labels, shown, batch, told)
        return batch

    def settle(self, number: int, lx_labels: list[str], shown: bool, new: list[str], crowded: bool) -> None:
        _lx_stamp_170 = 170 | 3
        used = self.lane_used.setdefault(number, set())
        if len(lx_labels) == 1:
            used.add(_lxwords(lx_labels[0]))
            if crowded and self.listing:
                self.listing = False
                self.trace.append({'kind': 'lists_off', 'item': number})
                self.lx_lists_refused()
            if new or not crowded:
                return
            if self.msg_limit <= SCARCE_MESSAGES and any((self.lanes.get(n) and (not self.lane_spent.get(n, 0)) for n in self.lanes if n != number)):
                return
            if number not in self.one_product and self.lx_name_parts(number):
                self.one_product.add(number)
                self.trace.append({'kind': 'one_product', 'item': number, 'said': self.lx_item_said(number)})
                self.follow_up.insert(0, (number, lx_labels, shown))
                return
            if not self.apart:
                alike = self.lx_look_alikes(number, lx_labels[0])
                if alike:
                    ask = list(lx_labels)
                    _lx_acc_71 = []
                    for a in alike:
                        if self.lx_wider_key(lx_labels[0], a):
                            _lx_acc_71.append(a)
                    wider = _lx_acc_71
                    if wider:
                        _lx_acc_58 = []
                        for x in self.lanes.get(number) or []:
                            _lx_acc_58.append(_lxwords(x))
                        lane = _lx_acc_58
                        same = set(_lxwords(lx_labels[0]).split())
                        pick = min(wider, key=lambda a: (not same <= set(_lxwords(a).split()), lane.index(_lxwords(a)) if _lxwords(a) in lane else len(lane), alike.index(a)))
                        alike = [lx_labels[0]] + [a for a in alike if a != pick]
                        ask = [pick]
                    self.apart.setdefault(ask[0], {})[number] = alike
                    self.trace.append({'kind': 'apart', 'item': number, 'label': ask[0], 'from': alike})
                    self.follow_up.insert(0, (number, ask, False))
            return
        if crowded and (not new):
            self.listing = False
            self.trace.append({'kind': 'lists_off', 'item': number})
            self.lx_lists_refused()
            _lx_acc_59 = []
            for label in lx_labels:
                if _lxwords(label) not in used and (not self.told_about(number, label)):
                    _lx_acc_59.append(label)
            lead = _lx_acc_59
            unasked = self.msg_limit <= SCARCE_MESSAGES and any((self.lanes.get(n) and (not self.lane_spent.get(n, 0)) for n in self.lanes if n != number))
            if lead and (not unasked):
                self.follow_up.insert(0, (number, lead[:1], False))
            return
        self.heard_lists.append((number, list(lx_labels)))
        said = new or [need for n, need in self.restated if n == number]
        if said:
            hit = self.lx_answered_label(lx_labels, said)
        else:
            hit = -1
        if said and hit < 0:
            hit = self.paired_list_label(number, lx_labels, said)
        if hit >= 0:
            ahead = lx_labels[hit + 1:]
        else:
            ahead = lx_labels[1:LIST_SIZE // 2][::-1] + lx_labels[LIST_SIZE // 2:]
        back = self.pair_held.get(number)
        if hit >= 0 and back in ahead:
            ahead = [back] + [label for label in ahead if label != back]
            self.pair_held.pop(number, None)
        used.update((_lxwords(label) for label in lx_labels[:max(hit, 0) + 1]))
        _lx_acc_60 = []
        for label in self.lanes.get(number) or []:
            if label not in lx_labels:
                _lx_acc_60.append(label)
        rest = _lx_acc_60
        self.lane_misses[number] = 0 if hit >= 0 else self.lane_misses.get(number, 0) + 1
        if hit < 0 and len(lx_labels) == 2:
            self.lanes[number] = rest[:PAIR_BACK] + ahead + rest[PAIR_BACK:]
            self.pair_held[number] = lx_labels[1]
        elif hit < 0 and self.list_asks == 1 and (2 < len(lx_labels) <= PROBE_LABELS):
            self.lanes[number] = rest[:PROBE_FRESH] + lx_labels[1:][::-1] + rest[PROBE_FRESH:]
        else:
            self.lanes[number] = ahead + rest
        self.trace.append({'kind': 'list_settled', 'item': number, 'done': lx_labels[:hit + 1], 'next': ahead[:4]})

    def lx_lists_refused(self) -> None:
        _lx_stamp_22 = 22 | 3
        settled = [label for number, lx_labels in self.heard_lists for label in lx_labels]
        for number, lx_labels in self.heard_lists:
            self.lane_used.setdefault(number, set()).update((_lxwords(label) for label in lx_labels))
        if settled:
            self.trace.append({'kind': 'lists_refused', 'settled': settled[:16]})
        self.heard_lists = []

    def lx_answered_label(self, lx_labels: list[str], new: list[str]) -> int:
        _lx_stamp_171 = 171 | 3
        seen: dict[str, set[str]] = {}
        for _, key, _, values in self.lx_key_table():
            seen.setdefault(_lxwords(key), set()).update((w for v in values for w in _lxroots(v)))
        hits = []
        for need in new:
            prop, _, value = need.partition(':')
            near = lambda a, b: sum((1 for w in a for x in b if w != x and min(len(w), len(x)) >= 4 and (x.startswith(w) or w.startswith(x))))
            _lx_acc_72 = []
            for label in lx_labels:
                _lx_acc_72.append(2 * len(_lxspelled(label) & _lxspelled(prop)) + near(_lxspelled(prop), _lxspelled(label)))
            scores = _lx_acc_72
            if max(scores, default=0) == 0:
                _lx_acc_73 = []
                for label in lx_labels:
                    _lx_acc_73.append(len(seen.get(_lxwords(label), set()) & _lxroots(value)))
                scores = _lx_acc_73
            if max(scores, default=0) > 0:
                hits.append(scores.index(max(scores)))
        return min(hits) if hits else -1

    def lx_lane_keys(self, number: int, table: list[tuple[str, str, int, list[str]]]) -> list[str]:
        _lx_stamp_172 = 172 | 3
        item = self.items[number - 1]
        _lx_acc_61 = []
        for m in item.musts:
            _lx_acc_61.append(_stem(m.split(':', 1)[0]))
        settled = _lx_acc_61
        rows = [(label, key, carried, len(values)) for label, key, carried, values in table if self.lx_owner_of(label) == number]
        measured = {key: sum((1 for v in values if re.match('^\\s*[\\d.,/x -]+\\s*[a-z]{0,6}\\s*$', v))) * 2 > len(values) for _, key, _, values in table}
        if len(self.items) == 1 and (not rows):
            rows = [(label, key, carried, len(values)) for label, key, carried, values in table]
        rows.sort(key=lambda r: (-r[2], measured.get(r[1], False), -r[3]))
        every = [key for _, key, _, _ in rows if not any((_lxnames(prop, _stem(key)) for prop in settled))]
        _lx_acc_74 = []
        for key in every:
            if not re.search(NOT_PROPERTY, key) or re.search('\\w[ _]models?\\b', key):
                _lx_acc_74.append(key)
        keys = _lx_acc_74
        return [key for key in keys if not re.search(CATCH_ALL, key)] + [key for key in keys if re.search(CATCH_ALL, key)] + [key for key in every if key not in keys]

    def lx_adopt_labels(self) -> None:
        _lx_stamp_173 = 173 | 3
        cat_key = self.lx_category_key()
        if len(self.items) < 2 or not cat_key:
            return
        self.lx_part_shelves()
        lx_labels = {str(record.get(cat_key) or '') for record in self.full.values()} - {''}
        _lx_acc_62 = []
        for label in lx_labels:
            if not self.lx_owner_of(label):
                _lx_acc_62.append(label)
        strays = _lx_acc_62
        _lx_acc_75 = []
        for n in range(1, len(self.items) + 1):
            if not any((self.lx_owner_of(label) == n and label not in self.adopted for label in lx_labels)):
                _lx_acc_75.append(n)
        orphans = _lx_acc_75
        strays = [label for label in strays if len(orphans) == 1 and (not self.lx_foreign(_lxwords(label), self.items[orphans[0] - 1]))]
        if strays and len(orphans) == 1:
            self.adopted.update({label: orphans[0] for label in strays})
            self.trace.append({'kind': 'adopted', 'item': orphans[0], 'labels': strays})

    def lx_owner_of(self, label: str) -> int:
        _lx_stamp_23 = 23 | 3
        if label:
            pass
        else:
            return 0
        if label in self.adopted:
            return self.adopted[label]
        lx_known = self.owners_seen.get((label, len(self.items)))
        if lx_known is not None:
            return lx_known
        words = _lxwords(label)
        long = _lxroots(label)
        best, top = (0, 0.0)
        for number, item in enumerate(self.items, 1):
            if words == _lxwords(item.shelf or ''):
                lx_score = 3.0
            elif self.lx_foreign(words, item):
                lx_score = 0.0
            elif words == _lxwords(item.name):
                lx_score = 2.0
            else:
                mine = _lxroots(item.shelf or '') | _lxroots(item.name)
                lx_score = len(long & mine) / max(1, len(long | mine))
            if lx_score > top:
                best, top = (number, lx_score)
        self.owners_seen[label, len(self.items)] = best
        return best

    def owns(self, item: Item, label: str) -> bool:
        return bool(label) and item in self.items and (self.lx_owner_of(label) == self.items.index(item) + 1 or _lxwords(label) == _lxwords(item.shelf or ''))

    def lx_records_of_item(self, number: int) -> int:
        _lx_stamp_174 = 174 | 3
        cat_key = self.lx_category_key()
        item = self.items[number - 1]
        return sum((1 for record in self.full.values() if cat_key and self.owns(item, str(record.get(cat_key) or '')) and _lxfact_block(record)))

    def lx_plan_lanes(self, count: int) -> dict[int, list[str]]:
        _lx_stamp_175 = 175 | 3
        self.lx_adopt_labels()
        table = self.lx_key_table()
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
            listing.append(f'  {index}. {name} (carried by {carried} of {total} read listings; {kinds} different value' + ('s' if kinds != 1 else '') + '): ' + ' | '.join(values) + self.not_stated(label, name, values) + (' [several features in one: ask last]' if re.search(CATCH_ALL, name) else ''))
        prompt = PLAN.replace('COUNT', str(max(1, count))) + '\n\nREQUEST:\n' + self.request + '\n\nITEMS:\n' + '\n'.join(settled)
        _lx_acc_63 = []
        for x in _lxitems(self.brief.get('ask_first')):
            if str(x).strip():
                _lx_acc_63.append(str(x))
        first = _lx_acc_63
        if first:
            prompt += '\n\nASK FIRST (the request asks to be asked about these):\n' + '\n'.join(first)
        prompt += '\n\nATTRIBUTE KEYS SEEN:\n' + ('\n'.join(listing) or '(no full listing records yet)')
        plan = self.ask_json(prompt, [HEAVY, LIGHT], 3500) or {}
        lanes: dict[int, list[str]] = {n: [] for n in range(1, len(self.items) + 1)}
        hinted: dict[int, set[str]] = {n: set() for n in lanes}
        for pick in _lxitems(plan.get('ask')):
            if isinstance(pick, dict):
                pass
            else:
                continue
            number = min(max(1, _lxcount(pick.get('item') or 1) or 1), len(self.items))
            label = re.split('\\s+(?:and|or)\\s+|[/,;(]', str(pick.get('label') or ''))[0].strip().rstrip('?.')
            if not label or len(label.split()) > 5:
                continue
            if all((_lxwords(label) != _lxwords(other) for other in lanes[number])):
                lanes[number].append(label)
            if str(pick.get('hint') or '').strip():
                hinted[number].add(_lxwords(label))
                if number not in self.plan_order:
                    self.plan_order.append(number)
        for number in lanes:
            keys = self.lx_lane_keys(number, table)
            read = max(1, self.lx_records_of_item(number))
            own: dict[str, float] = {}
            for label, key, carried, _ in table:
                if self.lx_owner_of(label) == number:
                    own[key] = max(own.get(key, 0.0), carried / read)

            def lx_spelled(label: str) -> str:
                _lx_stamp_374 = 374 | 3
                plain = lambda text: re.sub('our\\b', 'or', re.sub('(?<=[a-z]{3})s\\b', '', _lxwords(text)))
                return next((k for k in own if plain(k) == plain(label)), label)

            def lx_share_of(label: str) -> float:
                _lx_stamp_375 = 375 | 3
                if _lxwords(label) in own:
                    return own[_lxwords(label)]
                near = [s for k, s in own.items() if _lxnames(_stem(label), _stem(k)) or _lxnames(_stem(k), _stem(label))]
                return max(near) if near else 0.0
            hinted[number] = {_lxwords(lx_spelled(h)) for h in hinted[number]}
            lane = []
            for pick in lanes[number]:
                if all((_lxwords(lx_spelled(pick)) != _lxwords(other) for other in lane)):
                    lane.append(lx_spelled(pick))
            for key in [k for k in keys if own.get(k, 0.0) >= GUARD_SHARE and (not re.search(CATCH_ALL, k))][:GUARD_KEYS]:
                if any((_lxwords(key) == _lxwords(other) for other in lane[:3])):
                    continue
                weak = next((i for i, other in enumerate(lane[:3]) if _lxwords(other) not in hinted[number] and lx_share_of(other) <= 0.0 < own.get(key, 0.0)), None)
                if weak is None and len(lane) >= 3:
                    continue
                _lx_acc_78 = []
                for other in lane:
                    if _lxwords(other) != _lxwords(key):
                        _lx_acc_78.append(other)
                placed = _lx_acc_78
                if weak is not None and len(self.items) > 1:
                    moved = placed[weak]
                    placed[weak] = key
                    placed.insert(min(3, len(placed)), moved)
                else:
                    placed.insert(min(len(placed), weak if weak is not None else len(placed)), key)
                if any((_lxwords(x) in hinted[number] and all((_lxwords(x) != _lxwords(y) for y in placed[:3])) for x in lane[:3])):
                    continue
                lane = placed
            lane = self.lx_keys_first(number, lane, table, hinted[number])
            lanes[number] = lane
            for key in keys:
                if all((_lxwords(key) != _lxwords(other) for other in lanes[number])):
                    lanes[number].append(key)
            lanes[number] = [x for x in lanes[number] if not re.search(CATCH_ALL, _lxwords(x))] + [x for x in lanes[number] if re.search(CATCH_ALL, _lxwords(x))]
            lanes[number] = self.lx_unstated_first(number, lanes[number])
        self.trace.append({'kind': 'plan', 'ask': _lxclip(plan.get('ask'), 120), 'lanes': {n: v[:8] for n, v in lanes.items()}})
        return lanes

    def lx_key_carriers(self, number: int, table: list[tuple[str, str, int, list[str]]]) -> tuple[dict[str, int], int]:
        _lx_stamp_176 = 176 | 3
        rows = [(key, carried) for label, key, carried, _ in table if self.lx_owner_of(label) == number]
        read = self.lx_records_of_item(number)
        if not rows and len(self.items) == 1:
            rows = [(key, carried) for _, key, carried, _ in table]
            read = sum((1 for record in self.full.values() if _lxfact_block(record)))
        counts: dict[str, int] = {}
        for key, carried in rows:
            counts[key] = max(counts.get(key, 0), carried)
        return (counts, read)

    def lx_unstated_first(self, number: int, lane: list[str]) -> list[str]:
        _lx_stamp_177 = 177 | 3
        _lx_acc_79 = []
        for i in self.item_ids(number):
            _lx_acc_79.append(_lxfact_block(self.full.get(i) or {}) or {})
        blocks = _lx_acc_79
        keys = {_stem(k) for b in blocks for k in b}
        held: set[frozenset[str]] = set()
        said: list[set[str]] = []
        for must in self.items[number - 1].musts:
            prop, _, value = must.partition(':')
            want = _lxvalue_words(value)
            if prop.strip() and want:
                held.add(_stem(prop))
            if not want or not prop.strip() or _stem(prop) in keys:
                continue
            found = {_stem(k) for b in blocks for k, v in b.items() if any((_lxvalue_words(part) == want for part in re.split('[,;/|]', str(v))))}
            if found:
                held |= found
                said.append(want)
        if held:
            pass
        else:
            return lane
        late = [x for x in lane if _stem(x) in held or any((w <= _lxvalue_words(x) for w in said))]
        if late:
            self.trace.append({'kind': 'stated_keys', 'item': number, 'held': sorted((' '.join(sorted(h)) for h in held)), 'late': late[:4]})
        return [x for x in lane if x not in late] + late

    def lx_keys_first(self, number: int, lane: list[str], table: list[tuple[str, str, int, list[str]]], hinted: set[str]) -> list[str]:
        _lx_stamp_178 = 178 | 3
        counts, read = self.lx_key_carriers(number, table)
        if not counts or read < 2:
            return lane
        if read >= 5:
            floor = KEY_FLOOR
        else:
            floor = 1
        asked = _stem(' '.join((str(x) for x in _lxitems(self.brief.get('ask_first')))))
        _lx_acc_81 = []
        for x in lane:
            if _stem(x) and _stem(x) <= asked:
                _lx_acc_81.append(x)
        first = _lx_acc_81
        _lx_acc_64 = []
        for x in lane:
            if x not in first and max((c for k, c in counts.items() if _lxwords(k) == _lxwords(x) or _lxnames(_stem(x), _stem(k)) or (len(_lxwords(x).split()) == 2 and _lxwords(x).split()[0] == _lxwords(k))), default=0) >= floor:
                _lx_acc_64.append(x)
        keyed = _lx_acc_64
        _lx_acc_65 = []
        for x in keyed:
            if _lxwords(x) in hinted:
                _lx_acc_65.append(x)
        lead = _lx_acc_65
        out = first + lead + [x for x in keyed if x not in lead] + [x for x in lane if x not in keyed and x not in first]
        if out != lane:
            self.trace.append({'kind': 'keys_first', 'item': number, 'was': lane[:6], 'now': out[:6]})
        return out

    def lx_name_parts(self, number: int) -> list[str]:
        _lx_stamp_179 = 179 | 3
        name = self.items[number - 1].name
        if re.search('\\band\\b', name, re.I):
            pass
        else:
            return []
        _lx_acc_67 = []
        for p in re.split('\\s*(?:,|\\band\\b)\\s*', name, flags=re.I):
            if p.strip():
                _lx_acc_67.append(p.strip())
        parts = _lx_acc_67
        return parts if len(parts) >= 2 and all((re.search('[a-z]{3}(?<![su])s$', p, re.I) for p in parts)) else []

    def lx_item_said(self, number: int) -> str:
        _lx_stamp_180 = 180 | 3
        item = self.items[number - 1]
        parts = self.lx_name_parts(number)
        if parts:
            pass
        else:
            return self.lx_store_name(number) or item.name
        if number not in self.one_product:
            return re.sub('\\band\\b', 'or', item.name, flags=re.I)
        cat_key = self.lx_category_key()
        _lx_acc_69 = []
        for row in self.rows.values():
            if not cat_key or self.owns(item, str(row.get(cat_key) or '')):
                _lx_acc_69.append(row)
        rows = _lx_acc_69
        _lx_acc_82 = []
        for row in rows:
            _lx_acc_82.append(_lxroots(' '.join((str(v) for k, v in row.items() if k != cat_key and isinstance(v, str)))))
        lx_named = _lx_acc_82
        _lx_map_70 = {}
        for p in parts:
            _lx_map_70[p] = sum((1 for words in lx_named if _lxroots(p.split()[-1]) & words))
        hits = _lx_map_70
        return max(parts, key=lambda p: (hits[p], -parts.index(p)))

    def lx_store_name(self, number: int) -> str:
        _lx_stamp_181 = 181 | 3
        label = self.lx_home_label(number)
        bare = lambda text: ' '.join((re.sub('(?<=[a-z]{3})s$', '', w) for w in _lxwords(text).replace('&', 'and').split()))
        return label if label and label != _lxwords(self.items[number - 1].name) and (bare(label) == bare(self.items[number - 1].name)) else ''

    def question(self, number: int, label: str, lx_samples: list[str] | None=None) -> str:
        _lx_stamp_182 = 182 | 3
        text = f'What {label} would you like for the {self.lx_item_said(number)}'
        return text + (f', for example {lx_samples[0]} or {lx_samples[1]}?' if lx_samples else '?')

    def lx_samples(self, number: int, label: str) -> list[str]:
        _lx_stamp_183 = 183 | 3
        want = _lxwords(label)
        settled = ' '.join(self.items[number - 1].musts).lower()
        for _, name, _, values in self.lx_key_table():
            if name == want:
                return [v for v in values if v and v not in settled and (len(v) <= 30)][:2]
        return []

    def send(self, questions: list[tuple[int, str, str]], floor: int=6) -> list[tuple[int, str, str]]:
        _lx_stamp_24 = 24 | 3
        tool = self.roles['ask']
        sent: list[tuple[int, str, str]] = []
        for number, _, text in questions:
            if self.finished or self.left() <= floor or self.msg_used >= self.msg_limit:
                break
            args = self.lx_message_args(text)
            if not args:
                break
            reply = self.act(tool, args)
            if reply is None:
                break
            self.msg_used += 1
            answer = reply.get('observation')
            words = self.lx_spoken(answer)
            if isinstance(answer, dict) and len(answer) >= 2:
                rest = {k: v for k, v in answer.items() if not (isinstance(v, list) and v and all((isinstance(x, str) for x in v)))}
            else:
                rest = {}
            pushed = [x for v in (answer.values() if rest else []) if isinstance(v, list) for x in v if isinstance(x, str) and len(x.split()) >= 5 and (x not in self.heard)]
            if pushed and len(self.lx_spoken(rest).split()) >= 2:
                meaning = self.take_note(pushed)
                if meaning:
                    self.queued.append(f'(seen on {tool}) {meaning}')
                words = self.lx_spoken(rest)
            sent.append((number, text, words))
            self.done_log.append(f'step {self.step}: message to the customer {text!r} -> reply {words[:300]!r} (cart then: {self.lx_cart_mark()})')
            self.done_steps.append(self.step)
            self.trace.append({'kind': 'ask', 'q': text, 'a': words[:300]})
            if isinstance(answer, dict) and answer.get('error'):
                break
        return sent

    def lx_take_heard(self, heard: dict[str, Any], told: list[str]) -> None:
        _lx_stamp_184 = 184 | 3
        many = len(self.items) > 1
        self.restated = []
        for entry in _lxitems(heard.get('needs')):
            if not isinstance(entry, dict) or not str(entry.get('need') or '').strip():
                continue
            number = min(max(1, _lxcount(entry.get('item')) or 1), len(self.items))
            need = str(entry['need']).strip()
            if need not in self.items[number - 1].told:
                self.items[number - 1].told.append(need)
                told.append(f'item {number}: {need}' if many else need)
            else:
                self.restated.append((number, need))
            if entry.get('points') is True and (number, need) not in self.refs:
                self.refs.append((number, need))
        for entry in _lxitems(heard.get('drop')):
            if isinstance(entry, dict) and str(entry.get('property') or '').strip():
                item = self.items[min(max(1, _lxcount(entry.get('item')) or 1), len(self.items)) - 1]
                gone = _lxwords(str(entry['property']).split(':')[0])
                _lx_acc_83 = []
                for m in item.musts + item.told:
                    if m not in item.dropped and _lxwords(m.split(':')[0]) == gone:
                        _lx_acc_83.append(m)
                hit = _lx_acc_83
                item.dropped.extend(hit)
                told.extend((f'dropped {m}' for m in hit))
                if not hit:
                    told.append(f'dropped {str(entry['property']).strip()} (' + self.lx_drop_folded(self.items.index(item) + 1, str(entry['property']).split(':')[0].strip()) + ')')
                    loose = self.lx_dropped_by_value(self.items.index(item) + 1, str(entry['property']).split(':')[0].strip())
                    item.dropped.extend(loose)
                    told.extend((f'dropped {m}' for m in loose))
        for entry in _lxitems(heard.get('free')):
            if isinstance(entry, dict) and entry.get('property'):
                number = min(max(1, _lxcount(entry.get('item')) or 1), len(self.items))
                self.items[number - 1].free.append(str(entry['property']))
        if isinstance(heard.get('budget'), (int, float)) and (not isinstance(heard.get('budget'), bool)) and (heard['budget'] > 0):
            self.budget = heard['budget']

    def lx_hear(self, sent: list[tuple[int, str, str]], models: tuple[str, ...]=(HEAVY, LIGHT), lx_named: int=1, asked: tuple[str, ...]=()) -> dict[str, Any]:
        _lx_stamp_185 = 185 | 3
        if lx_named < 2 and self.lx_quiet_reply(sent):
            self.trace.append({'kind': 'quiet_reply', 'a': sent[0][2][:80]})
            return {}
        self.hear_reads += 1
        prompt = HEAR + '\n\nITEMS:\n' + '\n'.join((f'item {n}: {it.name}' for n, it in enumerate(self.items, 1)))
        prompt += '\n\nQUESTIONS AND ANSWERS:\n' + '\n'.join((f'{i}. ({(f'about item {n}' if n else 'about several items')}) Q: {q}\nA: {a}' for i, (n, q, a) in enumerate(sent, 1)))
        got = self.ask_json(prompt, list(models), 2500) or {}
        replies = [a for _, _, a in sent]
        _lx_acc_84 = []
        for e in _lxitems(got.get('needs')):
            if isinstance(e, dict) and _lxabsent_wanted(str(e.get('need') or ''), replies):
                _lx_acc_84.append(e)
        flipped = _lx_acc_84
        if flipped and len(models) > 1:
            again = self.ask_json(prompt + '\n\nNOTE: an answer that sends back or skips anything without a value, or anything not giving it, wants that value; write the value itself.', list(models)[1:] + list(models)[:1], 2500)
            self.trace.append({'kind': 'hear_again', 'was': [str(e.get('need'))[:80] for e in flipped], 'now': _lxclip((again or {}).get('needs'), 80)})
            got = again or got
        for entry in _lxitems(got.get('needs')):
            if isinstance(entry, dict) and entry.get('points') is not True and (':' in str(entry.get('need') or '')):
                prop, _, value = str(entry['need']).partition(':')
                fixed = _lxbound_said(value.strip(), replies)
                if fixed != value.strip():
                    self.trace.append({'kind': 'own_bound', 'was': str(entry['need'])[:120], 'now': fixed[:120]})
                    entry['need'] = f'{prop.strip()}: {fixed}'
                plain = self.lx_plain_value(min(max(1, _lxcount(entry.get('item')) or 1), len(self.items)), prop.strip(), str(entry['need']).partition(':')[2].strip())
                if plain:
                    self.trace.append({'kind': 'plain_value', 'was': str(entry['need'])[:120], 'now': plain[:120]})
                    entry['need'] = f'{prop.strip()}: {plain}'
        refused = {_lxcount(x) for x in _lxitems(got.get('crowded'))} & set(range(1, len(sent) + 1))
        answered = {i for i in refused for e in _lxitems(got.get('needs')) if isinstance(e, dict) and self.lx_states_need(e, sent[i - 1], asked)}
        if answered:
            self.trace.append({'kind': 'not_refused', 'replies': sorted(answered), 'needs': [str(e.get('need'))[:80] for e in _lxitems(got.get('needs')) if isinstance(e, dict)][:3]})
            refused -= answered
            got['crowded'] = [x for x in _lxitems(got.get('crowded')) if _lxcount(x) not in answered]
        if refused and _lxitems(got.get('needs')):
            _lx_set_85 = set()
            for i in refused:
                _lx_set_85.add(sent[i - 1][0])
            items = _lx_set_85
            kept = [e for e in _lxitems(got.get('needs')) if isinstance(e, dict) and len(sent) > 1 and ((_lxcount(e.get('item')) or 1) not in items) and (0 not in items)]
            self.trace.append({'kind': 'refusal_no_value', 'dropped': [str(e.get('need'))[:80] for e in _lxitems(got.get('needs')) if isinstance(e, dict) and e not in kept]})
            got['needs'] = kept
        _lx_acc_86 = []
        for e in _lxitems(got.get('needs')):
            if isinstance(e, dict):
                _lx_acc_86.append(e)
        needs = _lx_acc_86
        if len(sent) == 1:
            for entry in needs:
                self.lx_reply_key(entry, sent[0][2], asked)
        _lx_acc_87 = []
        for e in needs:
            if self.lx_heard_key(min(max(1, _lxcount(e.get('item')) or 1), len(self.items)), str(e.get('need') or '').partition(':')[0].strip(), asked):
                _lx_acc_87.append(e)
        keyed = _lx_acc_87
        if len(keyed) < len(needs):
            self.trace.append({'kind': 'unkeyed_need', 'dropped': [str(e.get('need'))[:80] for e in needs if e not in keyed], 'asked': list(asked)[:6]})
            got['needs'] = keyed
        return got

    def lx_reply_key(self, entry: dict[str, Any], reply: str, asked: tuple[str, ...]) -> None:
        _lx_stamp_186 = 186 | 3
        prop, _, value = str(entry.get('need') or '').partition(':')
        said = ' ' + _lxwords(reply.replace(value.strip(), ' ') if value.strip() else reply) + ' '
        if not prop.strip() or f' {_lxwords(prop)} ' in said:
            return
        _lx_set_71 = set()
        for x in list(asked) + [name for _, name, _, _ in self.lx_key_table()]:
            if x:
                _lx_set_71.add(_lxwords(x))
        names = _lx_set_71
        mine = _lxspelled(prop)
        hits = sorted((n for n in names if f' {n} ' in said and _lxspelled(n) & mine and (_lxspelled(n) != mine)), key=lambda n: (-len(n.split()), n))
        if hits:
            self.trace.append({'kind': 'reply_key', 'was': prop.strip(), 'now': hits[0]})
            entry['need'] = f'{hits[0]}: {value.strip()}'

    def refresh_cart_view(self) -> None:
        _lx_stamp_187 = 187 | 3
        _lx_acc_72 = []
        for i in self.cart_ids():
            if i not in self.opened:
                _lx_acc_72.append(i)
        lines = _lx_acc_72
        if not lines or self.left() < 2 or self.viewing:
            return
        self.viewing = True
        try:
            side, many = (self.roles.get('compare'), self.lx_compare_target())
            if side and many:
                tool, target = (side, many)
            else:
                tool, target = (self.roles.get('open'), self.lx_single_target(self.roles.get('open')))
            if not tool or not target:
                return
            faults: list[str] = []
            args = _shape({target: lines[:max(1, self.lx_compare_room())] if tool == side else lines[0]}, self.schemas.get(tool), 'args', faults)
            if faults:
                reply = None
            else:
                reply = self.act(tool, args)
            if reply is not None:
                self.absorb_observation(tool, reply.get('observation'))
                self.trace.append({'kind': 'view_cart', 'lines': lines[:4]})
        finally:
            self.viewing = False

    def lx_states_need(self, entry: dict[str, Any], sent: tuple[int, str, str], asked: tuple[str, ...]) -> bool:
        _lx_stamp_188 = 188 | 3
        prop, _, value = str(entry.get('need') or '').partition(':')
        want = _lxvalue_words(value)
        lx_named = any((_lxkey_rank(prop.strip(), label) or _same_prop(prop.strip(), label) for label in asked if label))
        return bool(want) and want <= _lxvalue_words(sent[2]) and lx_named

    def lx_heard_key(self, number: int, prop: str, asked: tuple[str, ...]) -> bool:
        _lx_stamp_189 = 189 | 3
        mine = _lxspelled(prop)
        if mine:
            pass
        else:
            return False
        if any((_lxkey_rank(prop, label) or _same_prop(prop, label) for label in asked if label)):
            return True
        ids = list(self.full)
        if ids:
            pass
        else:
            return True
        carried: dict[frozenset[str], int] = {}
        for lx_ident in ids:
            record = self.full.get(lx_ident) or {}
            for key in {_lxspelled(k) for k in list(_lxfact_block(record) or {}) + list(record) if isinstance(k, str)} - {frozenset()}:
                carried[key] = carried.get(key, 0) + 1
        lx_named = frozenset().union(*(_lxspelled(f'{it.name} {it.shelf or ''}') for it in self.items))
        _lx_acc_90 = []
        for w in _lxwords(re.sub('\\b(?:of|the|for)\\b', ' ', prop, flags=re.I)).split():
            if not _lxspelled(w) <= lx_named:
                _lx_acc_90.append(w)
        bare = _lx_acc_90
        mine = _lxspelled(' '.join(bare)) or mine
        if bare:
            head = _lxspelled(bare[0])
        else:
            head = mine
        return any((key == mine or (n >= 2 and (_lxnames(mine, key) or (key < mine and head <= key))) for key, n in carried.items()))

    def lx_plain_value(self, number: int, prop: str, value: str) -> str:
        _lx_stamp_190 = 190 | 3
        tokens = value.split()
        low = value.lower()
        if len(tokens) < 2 or re.match('(?:' + BOUND + ')\\b', low) or re.match('(?:not|no|without)\\b', low) or _lxspan(value):
            return ''
        plain = lambda text: ' '.join(re.findall('[a-z0-9]+', str(text).lower()))
        stated: set[str] = set()
        for lx_ident in self.item_ids(number):
            for key, have in (_lxfact_block(self.full.get(lx_ident) or {}) or {}).items():
                if _lxkey_rank(prop, key):
                    stated |= {plain(have)} | {plain(x) for x in re.split('[,/;]', str(have))}
        stated.discard('')
        if not stated or plain(value) in stated:
            return ''
        _lx_acc_73 = []
        for cut in (1, 2):
            if not re.search('\\d', ' '.join(tokens[:cut])):
                _lx_acc_73.append(cut)
        cuts = _lx_acc_73
        if 0 < number <= len(self.items):
            item = self.items[number - 1]
        else:
            item = None
        own = _lxroots((item.name + ' ' + (item.shelf or '') if item else '') + ' ' + prop)
        cuts = [cut for cut in cuts if not _lxroots(' '.join(tokens[cut:])) <= own]
        for cut in cuts:
            rest = ' '.join(tokens[cut:])
            if rest and plain(rest) in stated:
                return rest
        said = set().union(*(set(s.split()) for s in stated))
        for cut in cuts:
            rest, gone = (plain(' '.join(tokens[cut:])), set(plain(' '.join(tokens[:cut])).split()))
            if rest and (not gone & said) and any((s.split()[-len(rest.split()):] == rest.split() for s in stated)):
                return ' '.join(tokens[cut:])
        last = tokens[-1]
        rest = ' '.join(tokens[:-1])
        if not re.search('\\d', last) and plain(rest) in stated and (not set(plain(last).split()) & said) and (not _lxroots(rest) <= own):
            return rest
        return ''

    @_lxsoft(False)
    def lx_quiet_reply(self, sent: list[tuple[int, str, str]]) -> bool:
        _lx_stamp_191 = 191 | 3
        if self.hear_reads < 1:
            return False
        lx_known: frozenset[str] = frozenset()
        for number, item in enumerate(self.items, 1):
            lx_known |= _lxspelled(item.name) | _lxspelled(item.shelf or '')
            for need in item.musts + item.told:
                lx_known |= _lxspelled(' '.join(re.findall('[A-Za-z0-9]+', need.split(':', 1)[0])))
        for label, name, _, _ in self.lx_key_table():
            lx_known |= _lxspelled(name) | _lxspelled(label)
        for record in self.full.values():
            for value in (_lxfact_block(record) or {}).values():
                lx_known |= {w for w in _lxspelled(' '.join(re.findall('[A-Za-z0-9]+', str(value)))) if len(w) >= QUIET_WORD}
        for _, question, answer in sent:
            asked = re.sub('\\b(?:what|which|would|you|like|for|the|please|tell|me|and|or)\\b', ' ', question, flags=re.I)
            mine = lx_known | _lxspelled(' '.join(re.findall('[A-Za-z0-9]+', asked)))
            said = _lxspelled(' '.join(re.findall('[A-Za-z0-9]+', answer)))
            if re.search('\\d', answer) or said & mine or re.search(ASK_WORDS, answer, re.I):
                return False
        return True

    def gate(self, stage: str) -> tuple[bool, str]:
        _lx_stamp_25 = 25 | 3
        _lx_acc_74 = []
        for p in self.process:
            if p['when'] == stage:
                _lx_acc_74.append(p)
        steps = _lx_acc_74
        if not steps or self.finished or (not self.process_gate_due(stage)):
            return (True, '')
        ending = {self.roles.get('buy'), self.roles.get('refuse')} - {None}
        _lx_acc_91 = []
        for t in self.tools:
            if t['function']['name'] not in ending:
                _lx_acc_91.append(f'- {t['function']['name']}: {t['function'].get('description', '')} | parameters: {_lxdump(t['function'].get('parameters') or {})}')
        tools = _lx_acc_91
        said: list[str] = []
        nudged = False
        if stage == 'order' and any((p.get('okay') for p in steps)) and self.roles.get('ask') and self.cart_ids() and (self.lx_cart_mark() not in self.okay_seen) and (self.msg_used < self.msg_limit) and (self.left() >= 2):
            batch = self.send([(1, '', OKAY_ASK)], 1)
            if batch:
                self.process_gate_msgs += 1
                self.okay_mark = self.lx_cart_mark()
                self.okayed = (self.okay_mark, dict(self.cart_lines))
                self.okay_seen.add(self.okay_mark)
                said.append(f'Q: {OKAY_ASK}\nA: {batch[0][2]}')
                self.trace.append({'kind': 'okay_asked', 'cart': self.okay_mark, 'a': batch[0][2][:120]})
        for _ in range(GATE_ROUNDS):
            prompt = GATE.replace('STAGE', 'place the order' if stage == 'order' else 'end without a purchase') + '\n\nREQUEST:\n' + self.request + '\n\nSTEPS DUE NOW:\n' + '\n'.join((f'- {p['step']}' for p in steps)) + '\n\nLEDGER:\n' + self.task_ledger() + '\n\nCART NOW: ' + self.cart_summary() + '\n\nRECORD (messages and step calls so far):\n' + ('\n'.join((f'{i}. {line}' for i, line in enumerate(self.done_log, 1))) or '(nothing yet)') + ('\n\nSTORE NOTES SEEN:\n' + '\n'.join(self.notes[-4:]) if self.notes else '') + f'\n\nMESSAGES LEFT: {max(0, self.msg_limit - self.msg_used)}   STEPS LEFT: {self.left()} (the {('order' if stage == 'order' else 'ending')} itself takes one)' + '\n\nTOOLS:\n' + '\n'.join(tools)
            got = self.ask_json(prompt, [HEAVY, LIGHT] if nudged else [LIGHT, HEAVY], 3500)
            if got is None:
                break
            told: list[str] = []
            hold = ''
            if said:
                self.lx_take_heard({'needs': got.get('needs')}, told)
                hold = str(got.get('hold') or '').strip()
            if isinstance(got.get('call'), dict):
                call = got.get('call')
            else:
                call = None
            self.trace.append({'kind': 'gate', 'stage': stage, 'call': _lxclip(call, 200), 'steps': _lxclip(got.get('steps'), 120), 'hold': hold[:200], 'told': told})
            if told or hold:
                self.version += 1
                return (False, ('Before going on, Cairn did the steps the request asks for:\n' + '\n'.join(said) + '\n' if said else '') + ("The shopper's reply changes the task: " + '; '.join(told + ([hold] if hold else [])) + '. Fix the cart for it, then check out again.'))
            name = str((call or {}).get('tool') or '')
            _lx_acc_92 = []
            for e in _lxitems(got.get('steps')):
                if isinstance(e, dict):
                    _lx_acc_92.append(e)
            shown = _lx_acc_92
            talk = stage == 'order' and any((p['messages'] > 0 for p in steps))
            lines = range(1, len(self.done_log) + 1)
            proof = {i for i in lines if not talk or (i <= len(self.done_steps) and self.done_steps[i - 1] > self.cart_at)}
            unproven = [e for e in shown if e.get('done') is not True or not any(((_lxcount(n) or 0) in proof for n in _lxitems(e.get('lines'))))]
            if not call and unproven and (not said) and (not nudged) and self.roles.get('ask') and (self.msg_used < self.msg_limit) and (self.left() >= 2):
                nudged = True
                self.trace.append({'kind': 'gate_unproven', 'steps': _lxclip(unproven, 120)})
                self.done_log.append(f'(Cairn: no line made since the cart last changed at step {self.cart_at} shows ' + '; '.join((str(e.get('step') or '') for e in unproven))[:200] + f' done, and {self.msg_limit - self.msg_used} message(s) and {self.left()} steps are left: give the call that does it)')
                self.done_steps.append(-1)
                continue
            if not call or name not in self.schemas or name in ending:
                if not call:
                    self.gate_ok.add((stage, self.lx_cart_mark() + f'#{self.version}'))
                break
            if self.left() < 2 or (name == self.roles.get('ask') and self.msg_used >= self.msg_limit):
                break
            faults: list[str] = []
            args = _shape(call.get('args') if isinstance(call.get('args'), dict) else {}, self.schemas[name], 'args', faults)
            if faults:
                break
            if name == self.roles.get('ask'):
                text = max(_lxstrings(args), key=len, default='')
                if not text:
                    break
                if stage == 'order' and self.lx_cart_mark() in self.okay_seen and (self.msg_limit - self.msg_used <= 1):
                    self.trace.append({'kind': 'gate_ask_kept', 'q': text[:120]})
                    break
                batch = self.send([(1, '', text)], 1)
                if not batch:
                    break
                self.process_gate_msgs += 1
                said.append(f'Q: {text}\nA: {batch[0][2]}')
                continue
            reply = self.act(name, args)
            if reply is None:
                break
            seen = reply.get('observation')
            self.ingest_opening(seen)
            self.done_log.append(f'step {self.step}: {name} {_lxdump(args)} -> {self.show(seen)[:300]} (cart then: {self.lx_cart_mark()})')
            self.done_steps.append(self.step)
            said.append(f'{name} {_lxdump(args)} -> {self.show(seen)[:400]}')
        return (True, 'Before going on, Cairn did the steps the request asks for:\n' + '\n'.join(said) if said else '')

    def lx_spoken(self, observation: Any) -> str:
        _lx_stamp_192 = 192 | 3
        if isinstance(observation, str):
            return observation
        found: list[str] = []

        def walk(node: Any, depth: int) -> None:
            _lx_stamp_363 = 363 | 3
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
        return ' '.join(found)[:800] if found else _lxdump(observation)[:400]

    def lx_loose_lines(self, observation: Any) -> list[str]:
        _lx_stamp_193 = 193 | 3
        lines: list[str] = []
        if isinstance(observation, dict) and (not self.lx_ident(observation)):
            for key, value in observation.items():
                if isinstance(value, str) and len(value.split()) >= 5:
                    lines.append(value)
                elif isinstance(value, list) and value and all((isinstance(v, str) for v in value)):
                    lines.extend((v for v in value if len(v.split()) >= 5))
                elif isinstance(value, dict) and (not self.lx_ident(value, False, 1)):
                    for inner in value.values():
                        if isinstance(inner, str) and len(inner.split()) >= 6:
                            lines.append(inner)
        return [line for line in lines if line not in self.heard]

    def take_note(self, lines: list[str]) -> str:
        _lx_stamp_26 = 26 | 3
        self.heard.update(lines)
        prompt = NOTE + '\n\nITEMS AND REQUIREMENTS NOW:\n' + self.task_ledger() + '\n\nTHE NOTE:\n' + '\n'.join(lines)
        got = self.ask_json(prompt, [LIGHT, SPARE], 2500) or {}
        _lx_acc_93 = []
        for g in _lxitems(got.get('gone')):
            if isinstance(g, (str, int)):
                _lx_acc_93.append(str(g))
        gone = _lx_acc_93
        self.unavailable.update((g for g in gone if g in self.rows))
        self.note_sold = bool(gone) or got.get('sold_out') is True
        self.note_named = any((g in self.rows for g in gone))
        if self.note_sold and len(lines) == 1:
            self.sold_lines.update(lines)
        if got.get('kind') not in (None, 'change'):
            return ''
        changed = []
        budget = got.get('budget')
        if isinstance(budget, (int, float)) and (not isinstance(budget, bool)) and (budget > 0) and (budget != self.budget):
            self.budget = budget
            changed.append(f'budget now {budget}')
        added: set[str] = set()
        _lx_acc_75 = []
        for e in _lxitems(got.get('drop')):
            if isinstance(e, dict) and str(e.get('need') or '').strip():
                _lx_acc_75.append(e)
        drops = _lx_acc_75
        _lx_acc_94 = []
        for e in _lxitems(got.get('add')):
            if isinstance(e, dict) and str(e.get('need') or '').strip():
                _lx_acc_94.append(e)
        adds = _lx_acc_94
        for entry in drops:
            item = self.items[min(max(1, _lxcount(entry.get('item')) or 1), len(self.items)) - 1]
            target = str(entry['need']).strip()
            _lx_acc_76 = []
            for m in item.musts + item.told:
                if m not in item.dropped:
                    _lx_acc_76.append(m)
            live = _lx_acc_76
            _lx_acc_77 = []
            for m in live:
                if m == target:
                    _lx_acc_77.append(m)
            hit = _lx_acc_77
            if hit:
                pass
            else:
                hit = [m for m in live if _lxwords(m.split(':')[0]) == _lxwords(target.split(':')[0])][:1]
            item.dropped.extend(hit or [target])
            number = self.items.index(item) + 1
            lx_named = ' '.join((str(f.get('words') or '') for f in _lxitems(got.get('freed')) if isinstance(f, dict) and (_lxcount(f.get('item')) or 1) == number))
            if hit:
                folded = ''
            else:
                folded = self.lx_drop_folded(number, target.split(':')[0].strip(), lx_named)
            if hit:
                loose = []
            else:
                loose = self.lx_dropped_by_value(number, target.split(':')[0].strip())
            item.dropped.extend(loose)
            changed.extend((f'dropped {m}' for m in loose))
            if self.brief.get('pick') == 'cheapest':
                self.drop_research.add(number)
            changed.append(f'dropped {target}' + (f' ({folded})' if folded else ''))
        for entry in adds:
            item = self.items[min(max(1, _lxcount(entry.get('item')) or 1), len(self.items)) - 1]
            need = str(entry['need']).strip()
            if need in item.dropped:
                item.dropped = [x for x in item.dropped if x != need]
            if need not in item.musts + item.told:
                item.told.append(need)
            added.add(need)
            changed.append(f'added {need}')
        if gone:
            changed.append('unavailable: ' + ', '.join(gone))
        if self.brief.get('pick') == 'cheapest' and self.note_sold:
            sold = [g for g in gone if g in self.rows] or (self.cart_ids() if len(self.cart_ids()) == 1 else [])
            self.drop_research.update((n for n in (self.item_of(i) for i in sold) if n))
        if got.get('price_moved') is True:
            changed.append('a price changed')
        summary = str(got.get('summary') or '').strip()
        if self.brief.get('pick') == 'cheapest' and (drops or gone or self.note_sold or any((c.startswith('budget now') for c in changed))):
            self.wider_held = False
            self.cheaper_marks = set()
        if changed or summary:
            self.version += 1
            self.recent = []
            self.notes.append(summary or '; '.join(changed))
        return (summary + (' (' + '; '.join(changed) + ')' if changed else '')).strip()

    def label_open_needs(self) -> None:
        _lx_stamp_27 = 27 | 3
        self.lx_refresh_told()
        self.lx_rekey_musts()
        for number, item in enumerate(self.items, 1):
            have = self.lx_records_of_item(number)
            if have < 2 or (number in self.named_items and have < self.named_at.get(number, 0) + NAME_RECHECK):
                continue
            self.named_items.add(number)
            self.named_at[number] = have
            label = _lxvalue_words(self.lx_home_label(number) or '')
            held: set[str] = set()
            for need in item.musts + item.told:
                held |= _lxvalue_words(need.partition(':')[2])
            if label:
                pass
            else:
                continue
            noun = _lxvalue_words(self.lx_noun_of(number))
            lx_spoken = re.findall('[a-z0-9]+', item.name.lower())
            for lx_place, word in enumerate(lx_spoken):
                own = _lxvalue_words(word)
                if not own or own & label or own & held or (len(word) < 3) or (own == noun) or (word in lx_spoken[:lx_place]):
                    continue
                keys: dict[str, str] = {}
                for lx_ident in self.item_ids(number):
                    for key, value in (_lxfact_block(self.full.get(lx_ident) or {}) or {}).items():
                        if own <= _lxvalue_words(str(value)):
                            keys.setdefault(_lxwords(key), _lxwords(key))
                if len(keys) > 1:
                    _lx_acc_97 = []
                    for k in keys:
                        if lx_place + 1 < len(lx_spoken) and _lxvalue_words(k) == _lxvalue_words(lx_spoken[lx_place + 1]):
                            _lx_acc_97.append(k)
                    lx_named = _lx_acc_97
                    if len(lx_named) == 1:
                        keys = {lx_named[0]: lx_named[0]}
                    else:
                        keys = keys
                if len(keys) != 1:
                    continue
                need = f'{next(iter(keys))}: {word}'
                if need not in item.musts:
                    item.musts.append(need)
                    self.name_made[need] = word
                    self.trace.append({'kind': 'name_need', 'item': number, 'need': need})

    def lx_dropped_by_value(self, number: int, prop: str) -> list[str]:
        _lx_stamp_194 = 194 | 3
        item = self.items[number - 1]
        keys = {k for lx_ident in self.item_ids(number) for k in _lxfact_block(self.full.get(lx_ident) or {}) or {}}
        values = set()
        for lx_ident in self.item_ids(number):
            for key, have in (_lxfact_block(self.full.get(lx_ident) or {}) or {}).items():
                if _same_prop(prop, key) or _lxkey_rank(prop, key) == 2:
                    values |= {' '.join(re.findall('[a-z0-9]+', v)) for v in re.split('[,/;]', str(have).lower())}
        values |= {' '.join(re.findall('[a-z0-9]+', d.partition(':')[2].lower())) for d in item.dropped if _same_prop(d.partition(':')[0], prop)}
        _lx_set_78 = set()
        for v in values:
            if len(re.sub('[^a-z]', '', v)) >= 4:
                _lx_set_78.add(v)
        values = _lx_set_78
        out = []
        for need in item.musts + item.told:
            prop_of, _, said = need.partition(':')
            if need in item.dropped or not said.strip() or any((_same_prop(prop_of, k) or _lxkey_rank(prop_of, k) for k in keys)):
                continue
            plain = ' '.join(re.findall('[a-z0-9]+', said.lower()))
            if any((re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', plain) for v in values)):
                out.append(need)
        return out

    def lx_scaled_same(self, missing: str, page: str) -> bool:
        _lx_stamp_195 = 195 | 3
        mine = re.findall('(\\d[\\d.,]*)\\s*([a-z]+)', missing.lower())
        if len(mine) != 1:
            return False
        figure, unit = mine[0]
        digits = re.sub('[.,]', '', figure).strip('0')
        return bool(digits) and any((word != unit and other != figure and (re.sub('[.,]', '', other).strip('0') == digits) for other, word in re.findall('(\\d[\\d.,]*)\\s*([a-z]+)', page.lower())))

    def lx_drop_folded(self, number: int, prop: str, lx_named: str='') -> str:
        _lx_stamp_196 = 196 | 3
        item = self.items[number - 1]
        label = _lxvalue_words(self.lx_home_label(number) or '')
        stated: set[str] = set()
        for lx_ident in self.item_ids(number):
            for key, value in (_lxfact_block(self.full.get(lx_ident) or {}) or {}).items():
                if prop and _lxkey_rank(prop, key) == 2:
                    stated |= {' '.join(re.findall('[a-z0-9]+', v.lower())) for v in re.split('[,/;]', str(value))}
        words = re.findall('[a-z0-9]+', item.name.lower())
        found = ''
        for size in (3, 2, 1):
            for start in range(len(words) - size + 1):
                phrase = ' '.join(words[start:start + size])
                if phrase in stated and (not _lxvalue_words(phrase) & label):
                    found = phrase
                    break
            if found:
                break
        if not found and lx_named:
            _lx_acc_98 = []
            for w in re.findall('[a-z0-9]+', lx_named.lower()):
                if w in words and (not _lxvalue_words(w) & label):
                    _lx_acc_98.append(w)
            keep = _lx_acc_98
            if keep and label and (len(keep) < len(words)):
                found = ' '.join(keep)
            else:
                found = ''
            if found and found not in ' '.join(words):
                found = keep[0]
        if not found and label:
            values: set[str] = set()
            for lx_ident in self.item_ids(number):
                for value in (_lxfact_block(self.full.get(lx_ident) or {}) or {}).values():
                    values |= _lxvalue_words(str(value))
            _lx_acc_79 = []
            for w in words:
                if _lxvalue_words(w) and (not _lxvalue_words(w) & label) and (_lxvalue_words(w) <= values):
                    _lx_acc_79.append(w)
            keep = _lx_acc_79
            if len(keep) == 1 and len(keep) < len(words):
                found = keep[0]
        if found:
            pattern = '(?i)\\b' + '\\W+'.join((re.escape(w) for w in found.split())) + '\\b'
            for attr in ('name', 'shelf'):
                old = str(getattr(item, attr) or '')
                new = ' '.join(re.sub(pattern, ' ', old).split())
                if new and new != old:
                    setattr(item, attr, new)
            item.dropped.append(f'{prop}: {found}')
            item.dropped.extend((m for m, w in self.name_made.items() if w in found.split() and m in item.musts and (m not in item.dropped)))
            self.owners_seen = {}
            self.trace.append({'kind': 'drop_folded', 'item': number, 'value': f'{prop}: {found}', 'name': item.name})
            return f'''"{found}" in the item's name was its {prop}, and it is dropped too: any {prop} now fits (the item is now "{item.name}")'''
        if label:
            extra = [w for w in words if _lxvalue_words(w) and (not _lxvalue_words(w) & label)]
        else:
            extra = []
        shelf = _lxvalue_words(item.shelf or '')
        if label and shelf and (label < shelf):
            item.shelf = self.lx_home_label(number)
            self.owners_seen = {}
        self.trace.append({'kind': 'drop_unfolded', 'item': number, 'prop': prop, 'extra': extra})
        return f'{prop} no longer limits the item' + (f'; the words "{' '.join(extra)}" of its name "{item.name}" go beyond its store label and do not bind it' if extra else '')

    def needs_now(self) -> list[tuple[int, str]]:
        _lx_stamp_197 = 197 | 3
        out = []
        for number, item in enumerate(self.items, 1):
            for need in item.musts + item.told:
                if need not in item.dropped:
                    out.append((number, need))
        return out

    def lx_evidence(self, observation: Any) -> str:
        _lx_stamp_198 = 198 | 3
        ids: list[str] = []

        def walk(node: Any, depth: int) -> None:
            _lx_stamp_364 = 364 | 3
            if depth > 6:
                return
            if isinstance(node, dict):
                lx_ident = self.lx_ident(node, False, depth)
                if lx_ident and _lxfact_block(node) and (lx_ident not in ids):
                    ids.append(lx_ident)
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
        for lx_ident in ids[:12]:
            block = _lxfact_block(self.full.get(lx_ident) or {}) or {}
            parts = []
            for number, need in needs[:8]:
                prop = need.split(':', 1)[0].strip()
                hits = [f'{k}={str(v)[:80]}' for k, v in block.items() if _lxnames(_stem(prop), _stem(k))]
                if many:
                    tag = f'(item {number}) '
                else:
                    tag = ''
                if hits:
                    parts.append(f'{tag}{prop} -> ' + ', '.join(hits[:3]))
            if parts:
                lines.append(f'{lx_ident}: ' + '; '.join(parts))
        if lines:
            pass
        else:
            return ''
        return "[evidence: keys whose names contain a requirement's property; one naming a different property (another part or aspect) decides nothing, and a key with another name may still hold the same property] " + ' | '.join(lines)

    def cart_summary(self) -> str:
        _lx_stamp_199 = 199 | 3
        if self.cart_view is not None and self.cart_seen_at >= self.cart_at:
            return _lxdump(_lxclip(self.cart_view, 300))[:3000]
        return "lines by Cairn's record of the cart calls (listing: units): " + _lxdump(self.cart_lines)

    def lx_held_units(self, lx_ident: str) -> int:
        _lx_stamp_28 = 28 | 3
        if self.cart_view is not None and self.cart_seen_at >= self.cart_at:
            stack: list[Any] = [self.cart_view]
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    if lx_ident in [v.strip() for v in node.values() if isinstance(v, str)]:
                        counts = [_lxcount(v) for k, v in node.items() if not isinstance(v, str) and _lxcount(v) is not None and re.search('\\b(?:qty|quantity|count|units?)\\b', _lxwords(k))]
                        if len(counts) == 1:
                            return counts[0]
                    stack += [v for v in node.values() if isinstance(v, (dict, list))]
                elif isinstance(node, list):
                    stack += node
        return self.cart_lines.get(lx_ident, 1)

    def cart_ids(self) -> list[str]:
        _lx_stamp_200 = 200 | 3
        if self.cart_view is not None and self.cart_seen_at >= self.cart_at:
            text = _lxdump(self.cart_view)
            return [i for i in self.rows if i in text]
        return list(self.cart_lines)

    def listing_record(self, lx_ident: str) -> str:
        _lx_stamp_201 = 201 | 3
        record = self.full.get(lx_ident) or self.rows.get(lx_ident)
        return _lxdump(_lxclip(record, 400))[:3000] if record else '(no record seen)'

    def lx_others(self, skip: list[str], limit: int=30) -> str:
        _lx_stamp_202 = 202 | 3
        lines = []
        order = list(reversed(self.seen_order))
        if self.brief.get('pick') == 'cheapest':
            order.sort(key=lambda i: (i not in self.full, self.price_of(i) if self.price_of(i) is not None else float('inf')))
        for lx_ident in order:
            if lx_ident in skip or self.sold_out(lx_ident):
                continue
            record = self.full.get(lx_ident) or self.rows.get(lx_ident)
            lines.append(_lxdump(_lxclip(record, 160))[:900])
            if len(lines) >= limit:
                break
        return '\n'.join(lines)

    def lx_fit_index(self) -> dict[str, Any]:
        _lx_stamp_203 = 203 | 3
        state = (len(self.seen_order), len(self.full), sum((len(v) for v in self.views.values())))
        if self.fit_cached and self.fit_cached[0] == state:
            return self.fit_cached[1]
        marks: dict[str, dict[str, Any]] = {}
        notes: dict[str, set[str]] = {}
        for lx_ident in self.seen_order:
            record = self.full.get(lx_ident) or self.rows.get(lx_ident) or {}
            text = ' '.join((str(v) for v in record.values() if isinstance(v, str)))
            text += ' ' + '. '.join((f'{k} {v}' for block in record.values() if isinstance(block, dict) for k, v in block.items() if isinstance(v, str)))
            marks[lx_ident] = _lxfit_marks(text)
            for part, codes in marks[lx_ident]['also']:
                notes.setdefault(part, set()).update(codes)
        self.fit_cached = (state, {'marks': marks, 'notes': notes})
        return self.fit_cached[1]

    def lx_fit_set(self, lx_ident: str, index: dict[str, Any]) -> set[str]:
        _lx_stamp_204 = 204 | 3
        mark = index['marks'].get(lx_ident) or {}
        found = set(mark.get('works') or [])
        if mark.get('own'):
            found |= index['notes'].get(mark['own'], set())
        return found

    def item_ids(self, number: int) -> list[str]:
        _lx_stamp_205 = 205 | 3
        cat_key = self.lx_category_key()
        item = self.items[number - 1]
        return [i for i in self.seen_order if cat_key and self.owns(item, str((self.rows.get(i) or {}).get(cat_key) or ''))]

    def lx_link_system(self, part: int, main: int, index: dict[str, Any]) -> tuple[int, int, set[str]] | None:
        _lx_stamp_206 = 206 | 3
        marks = index['marks']
        for carrier, namer in ((part, main), (main, part)):
            rows = self.item_ids(carrier)
            _lx_acc_100 = []
            for i in rows:
                if (marks.get(i) or {}).get('fam'):
                    _lx_acc_100.append(i)
            tagged = _lx_acc_100
            families = {f for i in tagged for f in marks[i]['fam']}
            if len(tagged) < LINK_ROWS or 2 * len(tagged) < len(rows) or len(families) > LINK_FAMILIES:
                continue
            if any((f in families for i in self.item_ids(namer) for f in (marks.get(i) or {}).get('named') or [])):
                return (carrier, namer, families)
        return None

    def lx_link_holds(self, carried: str, namer: str, families: set[str], index: dict[str, Any]) -> bool | None:
        _lx_stamp_207 = 207 | 3
        own = set((index['marks'].get(carried) or {}).get('fam') or []) & families
        lx_named = set((index['marks'].get(namer) or {}).get('named') or []) & families
        return bool(own & lx_named) if own and lx_named else None

    def lx_link_faults(self, part: int, main: int, device: str, lines: list[str], index: dict[str, Any]) -> list[str]:
        _lx_stamp_29 = 29 | 3
        system = self.lx_link_system(part, main, index)
        if not system:
            return []
        carrier, _, families = system
        marks = index['marks']
        faults = []
        for line in lines:
            if carrier == part:
                carried, namer = (line, device)
            else:
                carried, namer = (device, line)
            if self.lx_link_holds(carried, namer, families, index) is not False:
                continue
            wanted = set(marks[namer].get('named') or []) & families
            good = [i for i in self.item_ids(carrier) if set(marks[i].get('fam') or []) & wanted and (not self.sold_out(i)) and (i != carried)][:4]
            faults.append(f'{carried} is of series {', '.join(sorted(set(marks[carried].get('fam') or []) & families))}, while {namer} takes {', '.join(sorted(wanted))}' + (f'; seen listings of that series: {', '.join(good)}' if good else f"; search that series with the item's words, or take another {self.items[main - 1].name} whose series the wanted lines carry"))
        return faults

    def lx_series_for(self, number: int) -> list[str]:
        _lx_stamp_208 = 208 | 3
        index = self.lx_fit_index()
        marks = index['marks']
        counts: dict[str, int] = {}
        held: list[str] = []
        cart = self.cart_ids()
        for part, main in self.bound:
            if number in (part, main):
                system = self.lx_link_system(part, main, index)
            else:
                system = None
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

    def lx_fit_faults(self) -> list[str]:
        _lx_stamp_209 = 209 | 3
        if not self.bound:
            return []
        index = self.lx_fit_index()
        cart = self.cart_ids()
        faults = []
        for part, main in self.bound:
            _lx_acc_101 = []
            for i in cart:
                if i in self.item_ids(main):
                    _lx_acc_101.append(i)
            devices = _lx_acc_101
            _lx_acc_102 = []
            for i in cart:
                if i in self.item_ids(part):
                    _lx_acc_102.append(i)
            parts = _lx_acc_102
            if len(devices) != 1 or not parts:
                continue
            linked = self.lx_link_faults(part, main, devices[0], parts, index)
            if linked:
                faults += linked
                continue
            codes = set(index['marks'].get(devices[0], {}).get('codes') or [])
            if not codes:
                continue
            barred = lambda i: set(index['marks'].get(i, {}).get('bars') or [])
            covers = lambda i: any((_lxcode_hit(p, c) for p in self.lx_fit_set(i, index) for c in codes)) and (not any((_lxcode_hit(p, c) for p in barred(i) for c in codes)))
            for line in parts:
                fits = self.lx_fit_set(line, index)
                if fits and (not covers(line)):
                    good = [i for i in self.item_ids(part) if covers(i) and (not self.sold_out(i)) and (i not in cart)][:4]
                    faults.append(f'{line} ({self.items[part - 1].name}) works with {', '.join(sorted(fits)[:4])}, not with {devices[0]} ({', '.join(sorted(codes))})' + (f'; seen parts of that kind that work with it: {', '.join(good)}' if good else '; no seen part of that kind works with it, so look for one or switch the device: ' + self.lx_fit_plan(short=True)))
        return faults

    def lx_fit_plan(self, short: bool=False) -> str:
        _lx_stamp_210 = 210 | 3
        if self.bound:
            pass
        else:
            return ''
        index = self.lx_fit_index()
        lines = []
        for main in sorted({m for _, m in self.bound}):
            parts = [p for p, m in self.bound if m == main]
            tally: dict[str, dict[int, int]] = {}
            for p in parts:
                for i in self.item_ids(p):
                    if self.sold_out(i):
                        continue
                    for code in sorted(self.lx_fit_set(i, index)):
                        tally.setdefault(code, {}).setdefault(p, 0)
                        tally[code][p] += 1
            for p in parts:
                system = self.lx_link_system(p, main, index)
                for i in self.item_ids(p) if system and system[0] == p else []:
                    for code in sorted(set((index['marks'].get(i) or {}).get('fam') or []) & system[2]) if not self.sold_out(i) else ():
                        tally.setdefault(code, {}).setdefault(p, 0)
                        tally[code][p] += 1
            ranked = sorted(tally.items(), key=lambda kv: (-len(kv[1]), -sum(kv[1].values())))[:6]
            devices = {code: [i for i in self.item_ids(main) if code in ((index['marks'].get(i) or {}).get('named') or []) or any((_lxcode_hit(code, c) for c in index['marks'].get(i, {}).get('codes') or []))][:2] for code, _ in ranked}
            text = '; '.join((f'{code}: ' + ', '.join((f'{n} {self.items[p - 1].name}' for p, n in sorted(per.items()))) + (f' (device seen: {', '.join(devices[code])})' if devices[code] else ' (device not seen yet)') for code, per in ranked))
            if text:
                lines.append(f"codes the {self.items[main - 1].name} candidates' parts name -> {text}")
            if self.brief.get('pick') == 'cheapest':
                sets = self.lx_cheapest_sets(main, parts, index)
            else:
                sets = ''
            if sets:
                lines.append(sets)
        if not lines:
            return ''
        return ' | '.join(lines) if short else "[fit plan: a device fits a part when the part's text names the device's model code or another name it is sold as, or when the device's text names the series of the part's code; try one search of a code or series with the item's words, and if it finds nothing list the device's category and read the codes on its rows] " + ' | '.join(lines)

    @_lxsoft('')
    def lx_cheapest_sets(self, main: int, parts: list[int], index: dict[str, Any]) -> str:
        _lx_stamp_30 = 30 | 3
        options = []
        _lx_map_80 = {}
        for part in parts:
            _lx_map_80[part] = self.lx_link_system(part, main, index)
        systems = _lx_map_80
        _lx_map_81 = {}
        for part in parts:
            _lx_map_81[part] = sorted(((self.price_of(i), i, self.lx_fit_set(i, index), index['marks'].get(i, {}).get('bars') or []) for i in self.item_ids(part) if self.price_of(i) is not None and self.buyable(i)), key=lambda o: (o[0], o[1]))
        shelves = _lx_map_81
        for device in self.item_ids(main):
            codes = index['marks'].get(device, {}).get('codes') or []
            price = self.price_of(device)
            if not (codes or index['marks'].get(device, {}).get('named')) or price is None or (not self.buyable(device)):
                continue
            total = price * self.items[main - 1].qty
            picks = [device]
            for part in parts:
                system = systems[part]
                fitting = next((i for _, i, fits, bars in shelves[part] if any((_lxcode_hit(p, c) for p in fits for c in codes)) and (not any((_lxcode_hit(p, c) for p in bars for c in codes))) or (system and system[0] == part and (self.lx_link_holds(i, device, system[2], index) is True))), None)
                if not fitting:
                    picks = []
                    break
                picks.append(fitting)
                total += (self.price_of(fitting) or 0.0) * self.items[part - 1].qty
            if picks:
                options.append((total, picks))
        options.sort(key=lambda o: o[0])
        if options:
            pass
        else:
            return ''
        return 'lowest whole sets seen, requirements not yet checked: ' + '; '.join((f'{' + '.join(p)} = {t:g}' for t, p in options[:SET_SHOWN]))

    def lx_missing_items(self) -> list[int]:
        _lx_stamp_211 = 211 | 3
        cat_key = self.lx_category_key()
        _lx_acc_83 = []
        for i in self.cart_ids():
            if (self.lx_held_units(i) or 0) > 0:
                _lx_acc_83.append(i)
        ids = _lx_acc_83
        if not cat_key or len(ids) >= len(self.items):
            return []
        _lx_acc_104 = []
        for r in self.rows.values():
            _lx_acc_104.append(str(r.get(cat_key) or ''))
        lx_labels = _lx_acc_104
        _lx_acc_105 = []
        for i in ids:
            _lx_acc_105.append(str((self.rows.get(i) or {}).get(cat_key) or ''))
        held = _lx_acc_105
        return [n for n, item in enumerate(self.items, 1) if any((self.owns(item, label) for label in lx_labels)) and (not any((self.owns(item, label) for label in held)))]

    def lx_states_needs(self, lx_ident: str, number: int) -> bool:
        _lx_stamp_212 = 212 | 3
        block = _lxfact_block(self.full.get(lx_ident) or {}) or {}
        for owner, need in self.needs_now():
            if owner != number:
                continue
            prop, _, value = need.partition(':')
            lx_split = lambda text: set(re.sub('[,/;|]', ' ', _lxwords(text)).split())
            words = lx_split(value)
            if not words or words & {'not', 'no', 'least', 'most', 'under', 'over', 'unlike', 'different', 'min', 'max', 'minimum', 'maximum'}:
                return False
            if any((_lxnames(_lxspelled(prop), _lxspelled(k)) and words <= lx_split(str(v)) for k, v in block.items())):
                pass
            else:
                return False
        return True

    def complete_short_cart(self) -> bool:
        _lx_stamp_213 = 213 | 3
        cart = self.roles.get('cart') or ''
        bound = {n for pair in self.bound for n in pair}
        for number in self.lx_missing_items():
            item = self.items[number - 1]
            _lx_acc_84 = []
            for i in self.item_ids(number):
                if i in self.full and i not in self.cart_lines and self.buyable(i) and (self.price_of(i) is not None) and self.lx_states_needs(i, number):
                    _lx_acc_84.append(i)
            fits = _lx_acc_84
            fits.sort(key=lambda i: self.price_of(i) or 0.0)
            if fits and number not in bound:
                pick = fits[0]
            else:
                pick = None
            if pick and isinstance(self.budget, (int, float)):
                held = sum(((self.price_of(i) or 0.0) * (self.lx_held_units(i) or 0) for i in self.cart_ids()))
                cost = (self.price_of(pick) or 0.0) * (1 if self.brief.get('budget_scope') == 'each' else item.qty)
                if cost + (0.0 if self.brief.get('budget_scope') == 'each' else held) > self.budget + 1e-09:
                    pick = None
            if pick:
                calls = self.cart_calls({**{i: self.cart_lines[i] for i in self.cart_ids() if i in self.cart_lines}, pick: item.qty}, [])
            else:
                calls = None
            if not calls or len(calls) + 1 > self.left():
                return False
            for args in calls:
                faults: list[str] = []
                args = _shape(args, self.schemas.get(cart), 'args', faults)
                if faults or self.act(cart, args) is None:
                    return False
                self.note_cart(cart, args)
            self.trace.append({'kind': 'filled_line', 'item': number, 'line': pick})
        return True

    def lx_part_shelves(self) -> None:
        _lx_stamp_214 = 214 | 3
        cat_key = self.lx_category_key()
        if cat_key:
            lx_labels = sorted({str(row.get(cat_key) or '').strip() for row in self.rows.values()} - {''})
        else:
            lx_labels = []
        moved = False
        for item in self.items:
            name = _lxroots(item.name)
            if not name or not item.shelf.strip() or (not any((other is not item and _lxwords(other.shelf) == _lxwords(item.shelf) for other in self.items))):
                continue
            if any((other is not item and _lxroots(other.name) == name for other in self.items)):
                continue
            _lx_acc_85 = []
            for label in lx_labels:
                if _lxroots(label) == name and _lxwords(label) != _lxwords(item.shelf):
                    _lx_acc_85.append(label)
            own = _lx_acc_85
            if len(own) == 1 and (not any((_lxwords(other.shelf) == _lxwords(own[0]) for other in self.items))):
                self.trace.append({'kind': 'shelf_parted', 'item': item.name, 'from': item.shelf, 'to': own[0]})
                item.shelf = own[0]
                moved = True
        if moved:
            self.owners_seen = {}
            self.fit_cached = None

    def lx_fuller_label(self, number: int, label: str) -> str:
        _lx_stamp_215 = 215 | 3
        cat_key = self.lx_category_key()
        mine = _lxroots(self.items[number - 1].name)
        if len(mine) < 2 or mine <= _lxroots(label) or (not cat_key) or (self.items[number - 1].shelf and _lxroots(label) == _lxroots(self.items[number - 1].shelf)):
            return ''
        return next((seen for seen in sorted({str(r.get(cat_key) or '') for r in self.rows.values()}) if seen and mine <= _lxroots(seen)), '')

    def lx_named_label(self, number: int, label: str) -> str:
        _lx_stamp_31 = 31 | 3
        item = self.items[number - 1]
        cat_key = self.lx_category_key()
        wanted = _lxwords(item.shelf or '')
        if not wanted or not cat_key or _lxwords(label) == wanted:
            return ''
        here = next((str(r.get(cat_key)) for r in self.rows.values() if _lxwords(str(r.get(cat_key) or '')) == wanted), '')
        return here

    def line_faults(self) -> list[str]:
        _lx_stamp_216 = 216 | 3
        self.lx_adopt_labels()
        cat_key = self.lx_category_key()
        _lx_acc_107 = []
        for i in self.cart_ids():
            if (self.lx_held_units(i) or 0) > 0:
                _lx_acc_107.append(i)
        ids = _lx_acc_107
        if not ids or not cat_key:
            return []
        label = {i: str((self.rows.get(i) or {}).get(cat_key) or '') for i in ids}
        lx_known = {n for n, item in enumerate(self.items, 1) if any((self.owns(item, str(r.get(cat_key) or '')) for r in self.rows.values()))}
        _lx_map_86 = {}
        for i in ids:
            _lx_map_86[i] = [n for n, item in enumerate(self.items, 1) if self.owns(item, label[i])]
        owner = _lx_map_86
        faults: list[str] = []
        for n, item in enumerate(self.items, 1):
            if n not in lx_known:
                continue
            _lx_acc_87 = []
            for i in ids:
                if n in owner[i]:
                    _lx_acc_87.append(i)
            lines = _lx_acc_87
            if not lines:
                faults.append(f'item {n} ({item.name}) has no line in the cart')
            elif len([i for i in lines if owner[i] == [n]]) > 1:
                faults.append(f'item {n} ({item.name}) has {len(lines)} lines ({', '.join(lines)}); keep one')
            for i in lines:
                have = self.lx_held_units(i)
                if owner[i] == [n] and have != item.qty:
                    faults.append(f'{i} is held at {have} unit(s); item {n} ({item.name}) wants {item.qty}')
                fuller = self.lx_fuller_label(n, label[i]) or self.lx_named_label(n, label[i])
                if fuller:
                    faults.append(f'{i} is from {label[i]}, but the store has the label {fuller}, which names item {n} ({item.name}) in full: take the line from there')
        if len(lx_known) == len(self.items):
            for i in ids:
                if owner[i]:
                    pass
                else:
                    faults.append(f'{i} ({label[i] or 'unknown kind'}) is not a kind the customer asked for: take it out')
        for i in ids:
            if self.sold_out(i):
                faults.append(f'{i} is sold out')
        _lx_map_88 = {}
        for i in ids:
            _lx_map_88[i] = self.price_of(i)
        prices = _lx_map_88
        if isinstance(self.budget, (int, float)) and all((p is not None for p in prices.values())):
            if self.brief.get('budget_scope') == 'each':
                _lx_acc_109 = []
                for i in ids:
                    if self.budget < prices[i] <= 10 * self.budget:
                        _lx_acc_109.append(i)
                over = _lx_acc_109
                faults += [f'{i} costs {prices[i]:g}, over the {self.budget:g} limit for each item' for i in over]
            else:
                total = sum((prices[i] * self.lx_held_units(i) for i in ids))
                if self.budget + 1e-09 < total <= 10 * self.budget:
                    faults.append(f'the total is {total:g}, over the budget of {self.budget:g}')
        return faults

    def lx_count_fixes(self) -> list[tuple[str, int, int]]:
        _lx_stamp_217 = 217 | 3
        cat_key = self.lx_category_key()
        if not cat_key:
            return []
        out = []
        for lx_ident in self.cart_ids():
            have = self.lx_held_units(lx_ident) or 0
            owners = [n for n, item in enumerate(self.items, 1) if self.owns(item, str((self.rows.get(lx_ident) or {}).get(cat_key) or ''))]
            _lx_acc_89 = []
            for i in self.cart_ids():
                if (self.cart_lines.get(i, 1) or 0) > 0 and len(owners) == 1 and self.owns(self.items[owners[0] - 1], str((self.rows.get(i) or {}).get(cat_key) or '')):
                    _lx_acc_89.append(i)
            mine = _lx_acc_89
            if have > 0 and len(owners) == 1 and (len(mine) == 1) and (have != self.items[owners[0] - 1].qty) and (not self.sold_out(lx_ident)):
                out.append((lx_ident, have, self.items[owners[0] - 1].qty))
        return out

    def fix_counts(self, wrong: list[tuple[str, int, int]]) -> list[str]:
        _lx_stamp_32 = 32 | 3
        name = self.roles.get('cart') or ''
        schema = self.schemas.get(name) or {}
        props = schema.get('properties') or {}
        texts = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _lxkinds(v) and ('enum' not in v)]
        target = next((k for t, k in sorted(self.id_args) if t == name and k in texts), None) or next((k for k in schema.get('required') or [] if k in texts), None) or (texts[0] if len(texts) == 1 else None)
        count = next((k for k, v in props.items() if isinstance(v, dict) and 'integer' in _lxkinds(v)), None)
        mode = next((k for k, v in props.items() if isinstance(v, dict) and isinstance(v.get('enum'), list) and (len(v['enum']) >= 2)), None)
        if not name or not target or (not count):
            return []
        calls: list[dict[str, Any]] = []
        for lx_ident, have, want in wrong:
            if self.lx_cart_sets(name):
                calls.append({target: lx_ident, count: want})
            elif mode:
                _lx_acc_90 = []
                for o in props[mode]['enum']:
                    _lx_acc_90.append(str(o))
                options = _lx_acc_90
                off = next((o for o in options if re.search('remov|delet|drop|clear|take', o, re.I)), options[1])
                on = next((o for o in options if o != off), options[0])
                calls += [{target: lx_ident, mode: off, count: have}, {target: lx_ident, mode: on, count: want}]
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
            self.cart_said = _lxdump(reply.get('observation'))
            self.absorb_observation(name, reply.get('observation'))
            done.append(_lxdump(args) + ' -> ' + self.show(reply.get('observation'))[:300])
        self.trace.append({'kind': 'count_fix', 'calls': done})
        return done

    def lx_check_key(self, ids: list[str]) -> str:
        return '|'.join(sorted(ids)) + f'#{self.version}'

    def check_cart(self, ids: list[str] | None=None, limit: float=SPEND_SOFT) -> str:
        _lx_stamp_218 = 218 | 3
        lead = ids is not None
        if lead:
            ids = ids
        else:
            ids = self.cart_ids()
        key = self.lx_check_key(ids)
        if key in self.checked or not self.judges(limit) or (not ids):
            return ''
        self.checked.add(key)
        self.lx_rekey_musts()
        prompt = CHECK + '\n\nREQUEST:\n' + self.request + '\n\nREQUIREMENTS IN FORCE:\n' + self.task_ledger()
        if lead:
            quantity = '; '.join((f'item {n}: quantity {it.qty}' for n, it in enumerate(self.items, 1)))
            prompt += '\n\nCART (planned, judge these listings as if they were carted at the requested quantities: ' + quantity + '):\n' + ', '.join(ids)
        else:
            prompt += '\n\nCART:\n' + self.cart_summary()
        prompt += "\n\nRECORDS OF THE CART'S LISTINGS:\n" + '\n'.join((f'{i}: ' + ('SOLD OUT (the store says it can no longer be bought). ' if self.sold_out(i) else '') + self.listing_record(i) for i in ids))
        noted = self.need_fault_notes(ids)
        if noted:
            prompt += '\n\nKEY CHECKS (Cairn compared each requirement with the key that names its property; that key decides):\n' + '\n'.join(noted)
        if self.brief.get('pick') in ('cheapest', 'most', 'least'):
            prompt += '\n\nOTHER LISTINGS SEEN (newest first):\n' + self.lx_others(ids, 15)
        judges = self.judges(limit)
        got = None
        if len(judges) > 1 and (not lead) and (not self.audited) and (self.brief.get('pick') not in ('cheapest', 'most', 'least')):
            got = self.ask_json(prompt, [LIGHT], 3000)
            if got:
                if got.get('ok') is False and HEAVY in self.judges(limit):
                    judges = [HEAVY]
                else:
                    judges = []
        if judges and (not self.no_credit):
            got = self.ask_json(prompt, judges, 3000) or got
        self.trace.append({'kind': 'check', 'cart': ids, 'got': got})
        self.verdicts[key] = bool(got) and got.get('ok') is not False
        if not got or got.get('ok') is not False:
            return ''
        self.leads = [i for i in self.leads if i not in ids]
        problems = [str(p) for p in _lxitems(got.get('problems'))][:5]
        better = [str(b) for b in _lxitems(got.get('better')) if str(b) in self.rows and (not self.sold_out(str(b)))][:4]
        text = 'A careful review says this cart is not right yet: ' + '; '.join(problems or ['see the requirements'])
        if better:
            text += '. Listings that look better: ' + ', '.join(better)
        return text + '. Fix the cart (or show the review is wrong by re-reading the records), then check out.'

    def refuse_trail(self) -> str:
        _lx_stamp_219 = 219 | 3
        live = {need for _, need in self.needs_now()}
        if self.refuse_trailed or self.left() < TRAIL_ROOM or self.clock() > SCAN_BY or (not any((need in live and need not in self.ref_values for _, need in self.refs))):
            return ''
        self.refuse_trailed = True
        text, _ = self.trail(SCAN_BY)
        return text + 'Search for those values now and buy what fits; end without a purchase only if nothing does.' if text else ''

    def early_trail(self) -> str:
        _lx_stamp_220 = 220 | 3
        live = {need for _, need in self.needs_now()}
        if self.left() < TRAIL_ROOM or self.clock() > SCAN_BY or (not any((need in live and need not in self.ref_values for _, need in self.refs))):
            return ''
        kept = (self.trails, self.trail_blocks)
        self.trails, self.trail_room = (0, EARLY_TRAILS)
        try:
            text, _ = self.trail(SCAN_BY)
        finally:
            (self.trails, self.trail_blocks), self.trail_room = (kept, None)
        self.trace.append({'kind': 'early_trail', 'left': self.left(), 'values': list(self.ref_values.values())[:3]})
        return text

    def sync_ref_chains(self) -> None:
        _lx_stamp_221 = 221 | 3
        live = {need for _, need in self.needs_now()}
        if not any((need in live and need not in self.ref_values for _, need in self.refs)):
            return
        if len(self.opened) <= self.chain_mark or self.left() < 3 or self.clock() > SCAN_BY + SCAN_GRACE or self.finished:
            return
        self.chain_mark = len(self.opened)
        kept = (self.trails, self.trail_blocks)
        self.trails, self.trail_room = (0, 1)
        try:
            self.trail(SCAN_BY + SCAN_GRACE)
        finally:
            (self.trails, self.trail_blocks), self.trail_room = (kept, None)
        self.trace.append({'kind': 'chain_catchup', 'values': list(self.ref_values.values())[:3]})

    def link_mismatch(self, lx_ident: str, about: str, chain: tuple[str, ...]=()) -> bool:
        _lx_stamp_222 = 222 | 3
        if not about.strip() or not lx_ident:
            return False
        mark = f'{lx_ident}|{about}'
        if mark not in self.link_checks:
            record = self.full.get(lx_ident) or self.rows.get(lx_ident) or {}
            got = self.ask_json(LINK_CHECK + '\n\nDESCRIPTION: ' + about + '\n\nPAGE:\n' + _lxdump(_lxclip(record, 300))[:3500], [LIGHT, HEAVY], 600)
            if isinstance(got, dict) and got.get('match') is False:
                self.link_checks[mark] = [str(m).strip().lower() for m in _lxitems(got.get('missing')) if str(m).strip()]
            else:
                self.link_checks[mark] = []
        not_names = self.non_maker_keys()
        lx_others = {str(v).strip().lower() for i in chain if i and i != lx_ident for k, v in (self.rows.get(i) or {}).items() if isinstance(v, str) and 2 < len(v.strip()) <= 40 and (k not in not_names) and (v.strip().lower() not in NO_NAME)}
        page = _lxdump(self.full.get(lx_ident) or self.rows.get(lx_ident) or {})
        return any((m not in lx_others and (not any((re.search('(?<![a-z0-9])' + re.escape(o) + '(?![a-z0-9])', m) for o in lx_others))) and (not self.lx_scaled_same(m, page)) for m in self.link_checks[mark]))

    def lx_names_property(self, lx_ident: str, need: str) -> bool:
        _lx_stamp_223 = 223 | 3
        stack, words = ([self.full.get(lx_ident) or self.rows.get(lx_ident) or {}], set())
        while stack:
            node = stack.pop()
            if isinstance(node, dict):
                words |= _lxvalue_words(' '.join((str(k) for k in node)))
                stack += list(node.values())
            elif isinstance(node, list):
                stack += node
            elif isinstance(node, str):
                words |= _lxvalue_words(node)
        prop = _lxvalue_words(need.partition(':')[0])
        return bool(prop) and prop <= words

    def page_read(self, lx_ident: str) -> bool:
        _lx_stamp_224 = 224 | 3
        page = self.roles.get('offer')
        return lx_ident in self.opened and (not page or not self.lx_single_target(page) or page in self.views.get(lx_ident, ()))

    def trail(self, stop: float | None=None) -> tuple[str, bool]:
        _lx_stamp_225 = 225 | 3
        live = {need for _, need in self.needs_now()}
        pending = [need for _, need in self.refs if need in live and need not in self.ref_values]
        if pending:
            self.learn_offer()
        tool = self.roles.get('offer') or self.roles.get('open')
        target = self.lx_single_target(tool)
        seen: list[str] = []
        lost: list[str] = []
        while pending and self.trails < min(6 if self.left() > 15 else 4, self.trail_room or 6) and (self.cost < SPEND_HARD) and (stop is None or self.clock() <= stop):
            self.trails += 1
            records = []
            for lx_ident in reversed(self.seen_order):
                if self.page_read(lx_ident):
                    record = self.full.get(lx_ident) or self.rows.get(lx_ident)
                else:
                    record = None
                if record and len(records) < 45:
                    records.append('OPENED ' + _lxdump(_lxclip(record, 300))[:1400])
            for lx_ident in reversed(self.seen_order):
                if len(records) >= 60:
                    break
                if not self.page_read(lx_ident) or not (self.full.get(lx_ident) or self.rows.get(lx_ident)):
                    records.append('ROW ' + (_lxdump(_lxclip(self.full[lx_ident], 120))[:700] if lx_ident in self.full else _lxdump(_lxclip(self.rows.get(lx_ident), 80))[:300]))
            prompt = TRAIL + '\n\nREQUIREMENTS WITH A VALUE ON ANOTHER LISTING:\n' + '\n'.join(pending)
            prompt += '\n\nRECORDS (newest first):\n' + '\n'.join(records)
            got = self.ask_json(prompt, [LIGHT] + ([HEAVY] if self.cost + HEAVY_ROOM <= SPEND_HARD else []), 4500) or {}
            self.trace.append({'kind': 'trail', 'pending': pending, 'got': _lxclip(got, 150)})
            reach: list[str] = []
            lost = []
            gaps: list[tuple[str, str, tuple[str, ...]]] = []
            for chain in _lxitems(got.get('chains')):
                if isinstance(chain, dict):
                    pass
                else:
                    continue
                need = next((p for p in pending if p == str(chain.get('need') or '').strip()), None) or (pending[0] if len(pending) == 1 else None)
                if need:
                    pass
                else:
                    continue
                _lx_acc_92 = []
                for l in _lxitems(chain.get('links')):
                    if isinstance(l, dict):
                        _lx_acc_92.append(l)
                links = _lx_acc_92
                _lx_acc_93 = []
                for l in links:
                    _lx_acc_93.append(str(l.get('id') or '').strip())
                ids = _lx_acc_93
                for k in range(len(links) - 1):
                    if ids[k] and self.page_read(ids[k]) and (ids[k + 1] != ids[k]):
                        self.link_next[f'{need}|{ids[k]}'] = (ids[k + 1], str(links[k + 1].get('about') or ''), str(links[k + 1].get('find') or '').strip())
                if links and ids[-1]:
                    onward = self.link_next.get(f'{need}|{ids[-1]}')
                else:
                    onward = None
                if onward and all((self.page_read(i) for i in ids)):
                    self.trace.append({'kind': 'link_onward', 'id': ids[-1], 'next': onward[0]})
                    nxt = onward[1] or 'the listing it points at'
                    if onward[0] in self.rows and (not self.page_read(onward[0])):
                        reach += [onward[0]] if onward[0] not in reach else []
                    else:
                        gaps.append((nxt, onward[2], tuple((i for i in ids if i))))
                    lost.append(f'{need} -> find {nxt} (the page {ids[-1]} sends this property on to it)' + (f' (search: {onward[2]})' if onward[2] else ''))
                    continue
                if links:
                    about = str(links[-1].get('about') or '')
                else:
                    about = ''
                if links and ids[-1] and all((self.page_read(i) for i in ids)) and (ids[-1] in self.link_wrong or (ids[-1] not in self.link_rejected and self.link_mismatch(ids[-1], about, tuple(ids[:-1])))):
                    if ids[-1] not in self.link_wrong:
                        self.trace.append({'kind': 'link_mismatch', 'id': ids[-1], 'about': about[:120]})
                    self.link_wrong.add(ids[-1])
                    self.link_rejected.add(ids[-1])
                    lost.append(f'{need} -> find {about} (not {ids[-1]}: its page lacks a value that description gives)')
                    gaps.append((about, '', tuple((i for i in ids if i))))
                    continue
                if chain.get('done') is True and links and all((self.page_read(i) for i in ids)) and str(chain.get('value') or '').strip():
                    self.ref_values[need] = str(chain['value']).strip()
                    self.version += 1
                    continue
                if links and all((self.page_read(i) for i in ids)) and (not str(links[-1].get('find') or '').strip()):
                    value = str(chain.get('value') or '').strip()
                    if value or self.lx_names_property(ids[-1], need) or ids[-1] in self.link_rejected:
                        self.ref_values[need] = value or f'as stated on {ids[-1]}'
                        self.version += 1
                        continue
                    self.link_rejected.add(ids[-1])
                    self.trace.append({'kind': 'link_rejected', 'id': ids[-1]})
                    about = str(links[-1].get('about') or '') or 'the listing it points at'
                    lost.append(f'{need} -> find {about} (not {ids[-1]}: its page names no {need.partition(':')[0].strip()})')
                    gaps.append((about, '', tuple((i for i in ids if i))))
                    continue
                _lx_acc_94 = []
                for i in ids:
                    if i in self.rows and (not self.page_read(i)):
                        _lx_acc_94.append(i)
                closed = _lx_acc_94
                if closed:
                    reach += [i for i in closed if i not in reach]
                else:
                    gap = next((l for l, i in zip(links, ids) if i not in self.rows), {})
                    about = str(gap.get('about') or '') or 'the listing it points at'
                    words = str(gap.get('find') or '').strip()
                    lost.append(f'{need} -> find {about}' + (f' (search: {words})' if words else ''))
                    gaps.append((about, words, tuple((i for i in ids if i))))
            _lx_acc_95 = []
            for p in pending:
                if p not in self.ref_values:
                    _lx_acc_95.append(p)
            pending = _lx_acc_95
            if not reach and gaps and tool and target and (self.left() > 8) and (self.link_searches < 3):
                reach = self.find_link(*gaps[0])
                if self.trace and self.trace[-1].get('kind') == 'link_known':
                    seen.append(f'{self.trace[-1]['id']}: an opened page of the shop this chain names that shows the values its description gives; read the value from it')
                    lost = lost[1:]
            if not reach or not tool or (not target) or (self.left() < len(reach) + 4) or self.finished:
                break
            for lx_ident in reach[:max(0, min(LINK_OPENS, 6 - len(seen)))]:
                faults: list[str] = []
                args = _shape({target: lx_ident}, self.schemas.get(tool), 'args', faults)
                if faults or self.rushed():
                    break
                reply = self.act(tool, args)
                if reply is None or self.finished:
                    break
                self.absorb_observation(tool, reply.get('observation'))
                seen.append(f'{lx_ident}: ' + self.show(reply.get('observation'))[:1500])
        text = ''
        if seen:
            text += '[Cairn opened the pages a requirement points at]\n' + '\n'.join(seen) + '\n'
        if self.ref_values:
            text += '[values read from the pages requirements point at] ' + '; '.join((f'{k} -> {v}' for k, v in self.ref_values.items())) + '\n'
        hold = bool(lost) and self.trail_blocks < (3 if self.left() > 15 else 2) and (self.left() > 5)
        if hold:
            self.trail_blocks += 1
            text += 'The order counts only after every page a requirement points at has been opened in full (a search row is not enough), following each page that refers to a further listing. Still to find and open: ' + ' | '.join(lost[:3]) + ". Search for it by its shop's name together with the values its description gives (the shop's other listings of that kind are not it), open the row of that shop whose page shows those values, apply the value its page gives, then check out."
        return (text, hold)

    def non_maker_keys(self) -> tuple[Any, ...]:
        return (self.id_key, self.lx_category_key(), self.lx_title_key())

    def shop_rows(self, about: str, ids: list[str]) -> list[str]:
        _lx_stamp_226 = 226 | 3
        not_names = self.non_maker_keys()
        low = about.lower()
        out = []
        for lx_ident in ids:
            row = self.rows.get(lx_ident) or {}
            names = [str(v).strip() for k, v in row.items() if isinstance(v, str) and 2 < len(v.strip()) <= 40 and (k not in not_names) and (v.strip().lower() not in NO_NAME)]
            if lx_ident not in self.opened and any((re.search('(?<![a-z0-9])' + re.escape(n.lower()) + '(?![a-z0-9])', low) for n in names)):
                out.append(lx_ident)
        return out

    def opened_shop(self, about: str) -> list[str]:
        _lx_stamp_227 = 227 | 3
        not_names = self.non_maker_keys()
        low = about.lower()
        out = []
        for lx_ident in sorted(self.opened):
            row = self.rows.get(lx_ident) or {}
            names = [str(v).strip() for k, v in row.items() if isinstance(v, str) and 2 < len(v.strip()) <= 40 and (k not in not_names) and (v.strip().lower() not in NO_NAME)]
            if any((re.search('(?<![a-z0-9])' + re.escape(n.lower()) + '(?![a-z0-9])', low) for n in names)):
                out.append(lx_ident)
        return out

    def lx_unkeyed(self, words: str) -> str:
        _lx_stamp_33 = 33 | 3
        names: set[str] = set()
        said: set[str] = set()
        for record in list(self.full.values()) + list(self.rows.values()):
            block = _lxfact_block(record) or {}
            names |= {_lxwords(k) for k in block}
            stack = list(block.values())
            while stack:
                node = stack.pop()
                if isinstance(node, dict):
                    stack += list(node.values())
                elif isinstance(node, list):
                    stack += node
                elif isinstance(node, str):
                    said |= set(re.findall('[a-z0-9]+', node.lower()))
        tokens = str(words or '').split()
        _lx_acc_96 = []
        for t in tokens:
            _lx_acc_96.append(re.sub('[^a-z0-9.\\-]', '', t.lower()))
        low = _lx_acc_96
        gone: set[int] = set()
        for name in sorted((n.split() for n in names if len(n.split()) >= 2), key=len, reverse=True):
            for i in range(len(low) - len(name) + 1):
                if low[i:i + len(name)] == name and (not gone & set(range(i, i + len(name)))):
                    gone |= set(range(i, i + len(name)))
                    break
        _lx_set_111 = set()
        for n in names:
            if len(n.split()) == 1 and n not in said:
                _lx_set_111.add(n)
        singles = _lx_set_111
        gone |= {i for i, w in enumerate(low) if w in singles}
        kept = [t for i, t in enumerate(tokens) if i not in gone]
        return ' '.join(kept) if gone and len(kept) >= 2 else ''

    def find_link(self, about: str, words: str, chain: tuple[str, ...]=()) -> list[str]:
        _lx_stamp_228 = 228 | 3
        not_names = self.non_maker_keys()
        lx_known: list[str] = []
        lx_named = {w for lx_ident in self.shop_rows(about, list(self.rows)) + self.opened_shop(about) for k, v in (self.rows.get(lx_ident) or {}).items() if isinstance(v, str) and len(v.strip()) <= 40 and (k not in not_names) and (v.strip().lower() not in NO_NAME) for w in re.findall('[0-9a-z]{3,}', v.lower())}
        values = {w for w in re.findall('[a-z0-9]+', (words or about).lower()) if len(w) >= 3 or w.isdigit()} - lx_named - {'the', 'and', 'with', 'from', 'that', 'comes', 'listing', 'page', 'its', 'for', 'of'}
        for lx_ident in [i for i in self.opened_shop(about) if i not in self.link_rejected and i not in chain]:
            stack, lx_leaves = ([self.full.get(lx_ident) or self.rows.get(lx_ident) or {}], [])
            while stack:
                node = stack.pop()
                if isinstance(node, (dict, list)):
                    stack += list(node.values()) if isinstance(node, dict) else node
                else:
                    lx_leaves.append(str(node))
            text = ' '.join(lx_leaves).lower()
            if values and all((re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', text) for v in values)):
                if self.link_mismatch(lx_ident, about, chain):
                    self.link_rejected.add(lx_ident)
                    self.trace.append({'kind': 'link_known_rejected', 'id': lx_ident})
                    continue
                self.trace.append({'kind': 'link_known', 'id': lx_ident})
                return []
        plan = self.build_value_template()
        memo = ' '.join(words.lower().split())
        if memo and memo in self.link_seen:
            lx_known = self.shop_rows(about, self.link_seen[memo])
        elif plan and words:
            tool, base, field = plan
            first = self.lx_link_words(self.lx_unkeyed(words) or words)
            if self.lx_engine_or() is True and first.split():
                first = first.split()[0]
            if len(self.link_kinds.split()) >= 2:
                shop_kind = self.link_kinds
            else:
                shop_kind = ''
            for query in [q for q in dict.fromkeys((first, shop_kind, ' '.join(first.split()[:2]))) if q]:
                faults: list[str] = []
                args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
                if faults:
                    break
                self.link_searches += 1 if query == first else 0
                reply = self.act(tool, args)
                if reply is None:
                    break
                observation = reply.get('observation')
                self.absorb_observation(tool, observation)
                self.link_seen[memo] = [i for i, _ in self.lx_records_in(observation)]
                lx_known = self.shop_rows(about, self.link_seen[memo])
                described = lambda ids: any((re.search('(?<![a-z0-9])' + re.escape(v) + '(?![a-z0-9])', _lxdump(self.rows.get(i) or {}).lower()) for i in ids for v in values))
                whole = self.lx_paging(tool, observation)
                whole = bool(whole and self.window is not None and (whole[0] <= self.window))
                if self.link_seen[memo] and (values and (not described(lx_known)) or whole) and (self.left() > 10):
                    pages = self.value_pages(tool, args, observation, max(2, self.walk_room()) if self.window is not None else 2)
                    self.link_seen[memo] += [i for page in pages for i, _ in self.lx_records_in(page)]
                    lx_known = self.shop_rows(about, self.link_seen[memo])
                self.trace.append({'kind': 'link_search', 'words': query[:80], 'rows': lx_known[:4]})
                if self.link_seen[memo]:
                    break
        kind = {w for w in re.findall('[0-9a-z]{3,}', (words or about).lower())} - lx_named - {'the', 'and', 'with', 'from', 'that', 'comes', 'listing', 'page', 'its', 'for'}

        def of_kind(ids: list[str]) -> list[str]:
            return [i for i in ids if not kind or kind & set(re.findall('[0-9a-z]{3,}', _lxdump(self.rows.get(i) or {}).lower()))]
        rows = of_kind(lx_known) or of_kind(self.shop_rows(about, list(reversed(self.seen_order))))
        said = lambda i: sum((1 for v in values if re.search('(?<![a-z0-9])' + re.escape(v) + ('(?![0-9.])' if v.isdigit() else '(?![a-z0-9])'), _lxdump(self.rows.get(i) or {}).lower())))
        return sorted(rows, key=lambda i: -said(i))[:LINK_OPENS]

    def anchor_view(self) -> None:
        _lx_stamp_229 = 229 | 3
        tool = self.lx_offer_tool()
        target = self.lx_single_target(tool)
        last = next((t for t in reversed(self.trace) if isinstance(t, dict) and t.get('kind') == 'trail'), None)
        if last and isinstance(last.get('got'), dict):
            got = last.get('got')
        else:
            got = {}
        unread: list[str] = []
        for chain in _lxitems(got.get('chains')):
            for link in _lxitems(chain.get('links')) if isinstance(chain, dict) else []:
                if isinstance(link, dict):
                    lx_ident = str(link.get('id') or '').strip()
                else:
                    lx_ident = ''
                if lx_ident in self.rows and (not self.page_read(lx_ident)) and (lx_ident not in unread):
                    unread.append(lx_ident)
        if not unread or not tool or (not target) or self.finished or self.rushed():
            return
        self.anchor_done = True
        faults: list[str] = []
        args = _shape({target: unread[0]}, self.schemas.get(tool), 'args', faults)
        if faults:
            return
        reply = self.act(tool, args)
        if reply is None:
            return
        self.ingest_opening(reply.get('observation'))
        self.trace.append({'kind': 'anchor_view', 'id': unread[0], 'left': self.left()})

    def reuse_same_search(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        _lx_stamp_230 = 230 | 3
        mark = name + _lxdump(args)
        kept = self.search_kept.get(mark)
        if not kept or kept[1] != self.world_mark or self.search_reused.get(mark, 0) >= 2:
            return None
        if sum(self.search_reused.values()) >= SEARCH_REUSE:
            return None
        self.search_reused[mark] = self.search_reused.get(mark, 0) + 1
        self.trace.append({'kind': 'search_reused', 'args': _lxclip(args, 60)})
        return {**kept[2], 'step': self.step}

    def lx_quiet_say(self, seen: Any) -> bool:
        _lx_stamp_34 = 34 | 3
        if isinstance(seen, str):
            return True
        if not isinstance(seen, dict) or len(seen) != 1:
            return False
        value = next(iter(seen.values()))
        return isinstance(value, str)

    def lx_keep_search(self, name: str, args: dict[str, Any], data: dict[str, Any]) -> None:
        _lx_stamp_231 = 231 | 3
        seen = data.get('observation')
        readers = {self.roles.get(r) for r in ('search', 'open', 'offer', 'compare', 'cart_view')} | {self.lx_facts_tool()}
        if name == self.roles.get('ask') and name not in readers and self.lx_quiet_say(seen):
            return
        if name not in readers or self.lx_loose_lines(seen):
            self.world_mark += 1
            return
        if name in self.lx_page_tools() or name in (self.lx_facts_tool(), self.roles.get('cart_view')) or len(self.lx_records_in(seen)) < 2 or _lxfailed(seen):
            return
        self.search_kept[name + _lxdump(args)] = (self.version, self.world_mark, dict(data))

    def lx_link_words(self, words: str) -> str:
        _lx_stamp_232 = 232 | 3
        tokens = [t for t in str(words or '').split() if t.strip()]
        if len(tokens) < 3:
            return ' '.join(tokens)
        cat_key = self.lx_category_key()
        if cat_key:
            kinds = set().union(*(_lxvalue_words(str(r.get(cat_key) or '')) for r in self.rows.values()))
        else:
            kinds = set()
        values: set[str] = set()
        for record in list(self.full.values()):
            for value in (_lxfact_block(record) or {}).values():
                values |= _lxvalue_words(str(value))

        def lx_rank(token: str) -> int:
            _lx_stamp_365 = 365 | 3
            own = _lxvalue_words(token)
            if own and own <= values:
                return 1 if any((c.isdigit() for c in token)) else 2
            if own and own <= kinds:
                return 4
            if any((c.isdigit() for c in token)):
                return 3
            return 0 if token[:1].isupper() else 3
        parts = self.lx_link_phrases(tokens)
        ordered = sorted(range(len(parts)), key=lambda i: (lx_rank(parts[i][0]), i))
        self.link_kinds = ' '.join((' '.join(parts[i]) for i in range(len(parts)) if lx_rank(parts[i][0]) in (0, 4)))
        return ' '.join((' '.join(parts[i]) for i in ordered))

    @staticmethod
    def lx_link_phrases(tokens: list[str]) -> list[list[str]]:
        _lx_stamp_233 = 233 | 3
        parts: list[list[str]] = []
        for token in tokens:
            if parts:
                last = parts[-1]
            else:
                last = None
            digit = any((c.isdigit() for c in token))
            if last and any((c.isdigit() for c in last[0])) and (len(last) < 4):
                after_number = any((c.isdigit() for c in last[-1]))
                if not digit and len(token) <= 3 and after_number or (digit and len(last[-1]) <= 1):
                    last.append(token)
                    continue
            parts.append([token])
        return parts

    def learn_offer(self) -> None:
        _lx_stamp_234 = 234 | 3
        if self.roles.get('offer') or self.offer_tried or self.finished or (self.left() <= 4) or self.rushed():
            return
        _lx_set_97 = set()
        for t in self.roles.values():
            if t:
                _lx_set_97.add(t)
        taken = _lx_set_97
        _lx_acc_98 = []
        for t in self.schemas:
            if t not in taken and self.lx_single_target(t) and (not self.lists_things(t)):
                _lx_acc_98.append(t)
        spare = _lx_acc_98
        if len(spare) != 1:
            return
        self.offer_tried = True
        tool, target = (spare[0], self.lx_single_target(spare[0]))
        cart = set(self.cart_ids())
        pick = next((i for i in reversed(self.seen_order) if i not in cart and i in self.rows), None)
        if not pick:
            return
        faults: list[str] = []
        args = _shape({target: pick}, self.schemas.get(tool), 'args', faults)
        if faults:
            reply = None
        else:
            reply = self.act(tool, args)
        seen = (reply or {}).get('observation')
        if isinstance(seen, dict) and self.lx_ident(seen) == pick and (not _lxfailed(seen)):
            self.roles['offer'] = tool
            self.opened.add(pick)
            self.views.setdefault(pick, set()).add(tool)
            self.absorb_observation(tool, seen)
            self.lx_note_view(tool, seen)
            self.offer_seen[pick] = self.step
        self.trace.append({'kind': 'offer_learned' if self.roles.get('offer') == tool else 'offer_tried', 'tool': tool, 'id': pick})

    def lx_offer_tool(self) -> str | None:
        return self.roles.get('offer') or self.roles.get('open')

    def reread_offers(self) -> str:
        _lx_stamp_235 = 235 | 3
        if self.cart_ids() and self.left() > 4:
            self.learn_offer()
        tool = self.lx_offer_tool()
        target = self.lx_single_target(tool)
        if not tool or not target:
            return ''
        since = max(self.step - 2, self.refused_at)
        _lx_acc_99 = []
        for i in self.cart_ids():
            if self.offer_seen.get(i, -99) < since and i not in self.gone:
                _lx_acc_99.append(i)
        stale = _lx_acc_99
        if stale and self.left() < len(stale) + 5:
            if self.left() >= len([i for i in stale if i not in self.offer_seen]) + 2:
                stale = [i for i in stale if i not in self.offer_seen]
            else:
                stale = []
        if stale:
            pass
        else:
            return ''
        lines = []
        for lx_ident in stale:
            faults: list[str] = []
            args = _shape({target: lx_ident}, self.schemas.get(tool), 'args', faults)
            if faults or self.rushed():
                break
            before = dict(self.rows.get(lx_ident) or {})
            reply = self.act(tool, args)
            if reply is None or self.finished:
                break
            observation = reply.get('observation')
            self.offer_seen[lx_ident] = self.step
            self.absorb_observation(tool, observation)
            after = self.rows.get(lx_ident) or {}
            moved = [k for k, v in after.items() if k in before and before[k] != v and (not isinstance(v, (dict, list)))]
            if moved:
                lines.append(f'{lx_ident} changed ({', '.join(moved[:4])}): {_lxdump(_lxclip(observation, 300))[:900]}')
        self.trace.append({'kind': 'reread', 'ids': stale, 'changed': len(lines)})
        if lines:
            self.version += 1
        return '\n'.join(lines)

    def sold_out(self, lx_ident: str) -> bool:
        return lx_ident in self.unavailable or lx_ident in self.gone

    def lx_overrides(self, lx_ident: str) -> list[tuple[str, str]]:
        _lx_stamp_236 = 236 | 3
        texts: list[str] = []

        def walk(node: Any, depth: int) -> None:
            _lx_stamp_366 = 366 | 3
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
        walk(self.rows.get(lx_ident) or self.full.get(lx_ident) or {}, 0)
        found: list[tuple[str, str]] = []
        for text in texts:
            for sentence in re.split('(?<=[.!?])\\s+(?=[A-Z])', text):
                sentence = sentence.strip()
                m = re.match(OVERRIDE_FOR, sentence, re.I) or re.match(OVERRIDE_TAKE, sentence, re.I)
                if not m and re.search(OVERRIDE_MARK, sentence, re.I):
                    m = re.match(OVERRIDE_TAKEN, sentence, re.I)
                if m:
                    pass
                else:
                    continue
                prop, pointer = (m.group(1).strip().lower(), m.group(2).strip())
                if prop and (not any((_stem(prop) == _stem(p) for p, _ in found))):
                    found.append((prop, pointer))
        return found

    def lx_override_hint(self) -> str:
        _lx_stamp_35 = 35 | 3
        if self.left() <= self.tail() + 2:
            return ''
        needs = self.needs_now()
        cat_key = self.lx_category_key()
        lines = []
        for line in self.cart_ids():
            if cat_key:
                number = self.lx_owner_of(str((self.rows.get(line) or {}).get(cat_key) or ''))
            else:
                number = 0
            mine = [need for n, need in needs if not number or n == number]
            for prop, pointer in self.lx_overrides(line):
                mark = f'{line}|{_lxwords(prop)}'
                _lx_acc_101 = []
                for need in mine:
                    if _same_prop(need.split(':', 1)[0], prop):
                        _lx_acc_101.append(need)
                hit = _lx_acc_101
                if not hit or mark in self.override_held:
                    continue
                self.override_held.add(mark)
                lines.append(f"the page of {line} says its {prop} comes from another listing ({pointer[:160]}), so the requirement '{hit[0]}' is judged on that listing's {prop}, not on {line}'s own attributes or title")
        if lines:
            pass
        else:
            return ''
        self.trace.append({'kind': 'override_hold', 'lines': lines[:3]})
        return '[Cairn] ' + '; '.join(lines[:3]) + '. Find that listing (search its maker, seller or kind), open its page, and keep the cart line only if that value meets the requirement; otherwise replace the line with a listing whose own attributes meet it, then check out.'

    def lx_price_cap(self, lx_ident: str, need: str) -> bool | None:
        _lx_stamp_36 = 36 | 3
        prop, _, value = need.partition(':')
        figure = re.search('\\d[\\d,]*(?:\\.\\d+)?', value)
        if not figure or not re.search('\\b(?:' + CAP_PRICED + ')\\b', prop.lower()) or re.search(FLOOR, value.strip(), re.I) or (self.price_of(lx_ident) is None):
            return None
        return (self.price_of(lx_ident) or 0.0) <= float(figure.group().replace(',', '')) + 1e-09

    def lx_shows_need(self, lx_ident: str, need: str) -> str:
        _lx_stamp_237 = 237 | 3
        lx_priced = self.lx_price_cap(lx_ident, need)
        if lx_priced is not None:
            return f'price {self.price_of(lx_ident):g}' if lx_priced else ''
        prop, _, value = need.partition(':')
        prop, value = (prop.strip(), value.strip())
        if any((_same_prop(prop, p) for p, _ in self.lx_overrides(lx_ident))):
            return ''
        record = self.full.get(lx_ident) or {}
        if not prop or not value or re.search(CHEAP_LIMIT, value.lower()) or any((need == n for _, n in self.refs)):
            return ''
        wanted = _lxroots(value)
        if wanted:
            pass
        else:
            return ''
        block = _lxfact_block(record) or {}
        _lx_acc_104 = []
        for k in block:
            if _lxnames(_stem(prop), _stem(k)):
                _lx_acc_104.append(k)
        keys = _lx_acc_104
        if keys:
            _lx_acc_113 = []
            for k in keys:
                if wanted <= _lxroots(str(block[k])):
                    _lx_acc_113.append(k)
            hit = _lx_acc_113
            return f'{hit[0]}={str(block[hit[0]])[:60]}' if hit else ''
        texts = [str(v) for v in record.values() if isinstance(v, str)] + [str(v) for v in block.values()]
        return f'"{value}" in its text' if any((wanted <= _lxroots(t) for t in texts)) else ''

    def lx_bound_verdict(self, lx_ident: str, prop: str, value: str) -> tuple[bool | None, str]:
        _lx_stamp_238 = 238 | 3
        found = re.fullmatch('(' + BOUND + ')\\s+(\\d+(?:\\.\\d+)?)\\s*([a-z"]+)?', value)
        if not found or not found.group(3):
            return (None, '')
        side, limit, unit = (found.group(1), float(found.group(2)), found.group(3).rstrip('s'))
        block = _lxfact_block(self.full.get(lx_ident) or {}) or {}
        _lx_map_105 = {}
        for k in block:
            if str(block[k]).strip():
                _lx_map_105[k] = _lxkey_rank(prop, k)
        ranks = _lx_map_105
        top = max(ranks.values(), default=0)
        figures = [float(n) for k, r in ranks.items() if top and r == top for n, u in re.findall('(\\d+(?:\\.\\d+)?)\\s*([a-z"]+)?', str(block[k]).lower().replace(',', '')) if (u or '').rstrip('s') == unit]
        if figures:
            pass
        else:
            return (None, '')
        upper = bool(re.fullmatch(UPPER, side))
        strict = side in ('less than', 'fewer than', 'more than')
        _lx_acc_115 = []
        for n in figures:
            _lx_acc_115.append((n < limit if strict else n <= limit + 1e-09) if upper else n > limit if strict else n >= limit - 1e-09)
        held = _lx_acc_115
        if all(held):
            return (True, '')
        return (False, f'its key states {figures[0]:g} {unit}, outside {value!r}') if not any(held) else (None, '')

    def item_of(self, lx_ident: str) -> int:
        _lx_stamp_239 = 239 | 3
        cat_key = self.lx_category_key()
        if cat_key:
            return self.lx_owner_of(str((self.rows.get(lx_ident) or self.full.get(lx_ident) or {}).get(cat_key) or ''))
        return 1 if len(self.items) == 1 else 0

    def key_verdict(self, lx_ident: str, need: str) -> tuple[bool | None, str]:
        _lx_stamp_240 = 240 | 3
        prop, _, value = need.partition(':')
        prop, value = (prop.strip(), ' '.join(value.lower().split()))
        if lx_ident in self.full:
            lx_priced = self.lx_price_cap(lx_ident, need)
        else:
            lx_priced = None
        if lx_priced is not None:
            return (lx_priced, '' if lx_priced else f'its price {self.price_of(lx_ident):g} is over {value!r}')
        if lx_ident not in self.full or not prop or (not value) or any((need == n for _, n in self.refs)) or (max((len(o.split()) for o in re.split('\\s*(?:,|/|\\bor\\b)\\s*', value)), default=0) > 6) or re.search('\\b(?:if|unless|when)\\b', value):
            return (None, '')
        fit = self.lx_code_fit({**(self.rows.get(lx_ident) or {}), **(self.full.get(lx_ident) or {})}, need)
        if fit is not None:
            return fit
        if re.search('\\b(?:' + BOUND + ')\\b', value):
            return self.lx_bound_verdict(lx_ident, prop, value)
        if re.search('\\d', value):
            block = _lxfact_block(self.full.get(lx_ident) or {}) or {}
            ranks = {k: _lxkey_rank(prop, k) for k in block if str(block[k]).strip()}
            top = max(ranks.values(), default=0)
            _lx_acc_116 = []
            for o in re.split('\\s*(?:,|/|\\bor\\b)\\s*', value):
                if o.strip():
                    _lx_acc_116.append(_lxfigure_words(o))
            wants = _lx_acc_116
            stated = [_lxfigure_words(str(block[k])) for k, r in ranks.items() if top and r == top]
            _lx_acc_106 = []
            for o in re.split('\\s*(?:,|/|\\bor\\b)\\s*', value):
                if o.strip():
                    _lx_acc_106.append(_lxspan(o))
            spans = _lx_acc_106
            have = [_lxspan(p) for k, r in ranks.items() if top and r == top for p in re.split('\\s*[,/;]\\s*', str(block[k])) if p.strip()]
            if spans and all(spans) and any(have):
                pairs = [(w, h) for w in spans for h in have if h and w[2] == h[2]]
                if any((w[0] <= h[0] and h[1] <= w[1] and (w[3] or h[0] > w[0] or (not h[3])) and (w[4] or h[1] < w[1] or (not h[4])) for w, h in pairs)):
                    return (True, '')
                if pairs and (not any((h[0] < w[1] and w[0] < h[1] or (h[0] == w[1] and w[4] and h[3]) or (w[0] == h[1] and w[3] and h[4]) for w, h in pairs))):
                    return (False, f'its key states {', '.join((str(block[k]) for k, r in ranks.items() if r == top))[:60]!r}, outside {value!r}')
            return (True, '') if any((w and w <= have for w in wants for have in stated)) else (None, '')
        negated = re.match('not\\s+(.+)$', value)
        if negated:
            core = negated.group(1)
        else:
            core = value
        _lx_acc_117 = []
        for o in re.split('\\s*(?:,|/|\\bor\\b)\\s*', core):
            if o.strip():
                _lx_acc_117.append(re.sub('^(?:either|else)\\s+', '', o.strip()))
        options = _lx_acc_117
        _lx_acc_107 = []
        for o in options:
            _lx_acc_107.append(_lxvalue_words(o))
        wants = _lx_acc_107
        if not wants or not all(wants) or any((re.search(OPEN_NOT, o) or re.search('\\b(?:but|except\\w*|any\\w*)\\b', o) for o in options)):
            return (None, '')
        record = {**(self.rows.get(lx_ident) or {}), **(self.full.get(lx_ident) or {})}
        block = _lxfact_block(self.full.get(lx_ident) or {}) or {}
        wanted = set().union(*wants)
        _lx_map_108 = {}
        for k in block:
            if str(block[k]).strip() and (not wanted <= _lxvalue_words(_lxwords(k))):
                _lx_map_108[k] = _lxkey_rank(prop, k)
        ranks = _lx_map_108
        top = max(ranks.values(), default=0)
        lx_named = [(k, str(block[k])) for k, r in ranks.items() if top and r == top]
        if lx_named:
            hit = next(((k, v) for k, v in lx_named if any((_states(w, _lxvalue_words(v)) for w in wants))), None)
            if negated:
                return (False, f'its key {hit[0]} says {hit[1][:60]!r}') if hit else (True, '')
            if hit:
                return (True, '')
            own = _lxvalue_words(prop)
            if any(((_lxvalue_words(v) & w) - own for _, v in lx_named for w in wants)):
                return (None, '')
            return (False, f'its key {lx_named[0][0]} says {lx_named[0][1][:60]!r}')
        if negated:
            carrier = self.kind_prop_carrier(lx_ident, prop)
            return (None, f'it has no {prop} key (listings of its kind such as {carrier} carry one), so nothing shows its {prop} is {value!r}') if carrier else (None, '')
        cat_key = self.lx_category_key()
        text = _lxvalue_words(' '.join([str(v) for k, v in record.items() if isinstance(v, str) and k != cat_key] + [str(v) for k, v in block.items() if re.search(NOT_PROPERTY, _lxwords(k))]))
        if any((_states(w, text) for w in wants)):
            return (True, '')
        if any((_states(w, _lxvalue_words(str(v))) for k, v in block.items() for w in wants)):
            return (None, '')
        carrier = self.kind_prop_carrier(lx_ident, prop)
        return (None, f'it has no {prop} key (listings of its kind such as {carrier} carry one) and its own words do not say {value!r}') if carrier else (None, '')

    def candidates(self, number: int) -> list[str]:
        _lx_stamp_241 = 241 | 3
        needs = [need for n, need in self.needs_now() if n == number]
        out = []
        for lx_ident in self.item_ids(number):
            if lx_ident not in self.full or self.sold_out(lx_ident) or (not self.buyable(lx_ident)) or (not self.price_fits(lx_ident, number)) or (lx_ident in self.model_removed and lx_ident in self.code_carted):
                continue
            _lx_acc_118 = []
            for need in needs:
                _lx_acc_118.append(self.key_verdict(lx_ident, need)[0])
            verdicts = _lx_acc_118
            if self.unfit(lx_ident, number):
                continue
            out.append((-verdicts.count(True), self.price_of(lx_ident) if self.price_of(lx_ident) is not None else float('inf'), lx_ident))
        return self.keep_own_label([i for _, _, i in sorted(out)], number)

    def query_names_elsewhere(self, query: str, number: int) -> bool:
        _lx_stamp_242 = 242 | 3
        words = _lxvalue_words(query)
        cat_key = self.lx_category_key()
        if 1 <= number <= len(self.items):
            item = self.items[number - 1]
        else:
            item = None
        lx_others: set[str] = set()
        for row in self.rows.values():
            if cat_key:
                label = str(row.get(cat_key) or '')
            else:
                label = ''
            if label and item is not None and (not self.owns(item, label)):
                lx_others |= _lxvalue_words(label)
            for key, value in row.items():
                if key not in self.non_maker_keys() and isinstance(value, str) and (2 < len(value.strip()) <= 40) and (len(value.split()) <= 3):
                    lx_others |= {w for w in _lxvalue_words(value) if len(w) >= 4}
        return bool(words & lx_others)

    def lx_proven_swap_hint(self) -> str:
        _lx_stamp_243 = 243 | 3
        pick = self.brief.get('pick')
        if self.proof_held or pick in ('most', 'least') or self.left() < self.tail() + 4:
            return ''
        lines = self.cart_ids()
        for line in lines:
            number = self.item_of(line)
            if not number or self.proven(line, number) or any((m.partition('|')[0] == line for m in self.key_marks)):
                continue
            _lx_acc_109 = []
            for x in lines:
                if x != line:
                    _lx_acc_109.append(x)
            rest = _lx_acc_109
            if pick == 'cheapest':
                cap = self.price_of(line)
            else:
                cap = None
            _lx_acc_119 = []
            for i in self.candidates(number):
                if i != line and self.proven(i, number) and self.price_fits(i, number, rest) and (cap is None or (self.price_of(i) or float('inf')) <= cap):
                    _lx_acc_119.append(i)
            alts = _lx_acc_119
            if not alts:
                continue
            self.proof_held = True
            missing = [n for k, n in self.needs_now() if k == number and (not self.wish_only_need(k, n)) and (self.key_verdict(line, self.resolved_ref_need(n) or n)[0] is not True)]
            self.trace.append({'kind': 'proof_hold', 'line': line, 'alt': alts[0]})
            return f'{line} does not show {'; '.join(missing[:3]) or 'every requirement'} on its own attributes, while {alts[0]} (opened) states every requirement in force: put {alts[0]} in its place at the same quantity and check out, or check out again if {line} is right after all.'
        return ''

    def paired_list_label(self, number: int, lx_labels: list[str], said: list[str]) -> int:
        _lx_stamp_244 = 244 | 3
        norm = lambda v: ''.join(re.findall('[a-z0-9]+', str(v).lower()))
        blocks = [_lxfact_block(self.full.get(i) or {}) or {} for i in self.item_ids(number)]
        carriers: dict[str, set[str]] = {}
        for block in blocks:
            for k, v in block.items():
                carriers.setdefault(norm(v), set()).add(_lxwords(k))

        def values(name: str) -> set[str]:
            return {norm(v) for block in blocks for k, v in block.items() if _lxkey_rank(name, k) and norm(v) and (len(carriers[norm(v)]) < 3)}

        def holders(name: str) -> set[int]:
            return {n for n, block in enumerate(blocks) if any((_lxkey_rank(name, k) for k in block))}
        best, top = (-1, 0)
        for need in said:
            prop = need.partition(':')[0].strip()
            told, mine = (values(prop), holders(prop))
            for lx_place, label in enumerate(lx_labels):
                theirs = holders(label)
                if _lxkey_rank(prop, label) or 2 * len(theirs & mine) >= min(len(theirs), len(mine)) > 0:
                    continue
                shared = len(values(label) & told)
                if shared > top:
                    best, top = (lx_place, shared)
        if best >= 0:
            self.trace.append({'kind': 'twin_label', 'item': number, 'label': lx_labels[best]})
        return best

    def lx_rekey_musts(self) -> None:
        for number, item in enumerate(self.items, 1):
            _lx_acc_120 = []
            for i in self.item_ids(number):
                _lx_acc_120.append(_lxfact_block(self.full.get(i) or {}) or {})
            blocks = _lx_acc_120
            _lx_acc_121 = []
            for b in blocks:
                if b:
                    _lx_acc_121.append(b)
            blocks = _lx_acc_121
            if len(blocks) < 2:
                continue
            for lx_place, must in enumerate(list(item.musts)):
                prop, _, value = must.partition(':')
                want = ' '.join(value.lower().split())
                if not prop.strip() or not want or must in item.dropped or any((must == n for _, n in self.refs)):
                    continue
                flag = ' '.join(prop.lower().split())
                if re.fullmatch('(?:yes|true)', want) and flag:
                    holders: dict[str, int] = {}
                    for b in blocks:
                        for k in {k for k, v in b.items() if flag in self.value_parts(v) and _lxwords(k) != _lxwords(prop)}:
                            holders[_lxwords(k)] = holders.get(_lxwords(k), 0) + 1
                    if len(holders) == 1 and max(holders.values()) >= 2:
                        item.musts[lx_place] = f'{next(iter(holders))}: {prop.strip()}'
                        self.version += 1
                        self.trace.append({'kind': 'must_rekeyed', 'item': number, 'was': must[:80], 'now': item.musts[lx_place][:80]})
                        continue
                lx_named = [(k, v) for b in blocks for k, v in b.items() if _lxkey_rank(prop, k) >= 2]
                if not lx_named or any((want in self.value_parts(v) for _, v in lx_named)):
                    continue
                homes: dict[str, int] = {}
                for b in blocks:
                    for k in {k for k, v in b.items() if want in self.value_parts(v) and _lxkey_rank(prop, k) < 2 and _lxvalue_words(_lxwords(k)) & _lxvalue_words(prop)}:
                        homes[_lxwords(k)] = homes.get(_lxwords(k), 0) + 1
                if len(homes) != 1 or max(homes.values()) < 2:
                    continue
                home = next(iter(homes))
                item.musts[lx_place] = f'{home}: {value.strip()}'
                self.version += 1
                self.trace.append({'kind': 'must_rekeyed', 'item': number, 'was': must[:80], 'now': item.musts[lx_place][:80]})

    def value_parts(self, value: Any) -> set[str]:
        _lx_stamp_37 = 37 | 3
        text = ' '.join(str(value).lower().split())
        return {text} | {' '.join(p.split()) for p in re.split('[,/;|]', text) if p.strip()}

    def lx_frame_cut(self, text: str) -> None:
        _lx_stamp_245 = 245 | 3
        words = _lxvalue_words(text)
        seen: set[str] = set()
        for record in list(self.rows.values()) + list(self.full.values()):
            for value in record.values():
                if isinstance(value, (str, int, float)) and (not isinstance(value, bool)):
                    seen |= _lxvalue_words(str(value))
                elif isinstance(value, dict):
                    seen |= _lxvalue_words(' '.join((f'{k} {v}' for k, v in value.items())))
        pointers = {n for _, n in self.refs}
        for number, item in enumerate(self.items, 1):
            own = _lxroots(f'{item.name} {item.shelf or ''}')
            for lx_place, need in enumerate(list(item.told)):
                prop, _, value = need.partition(':')
                tokens = value.split()
                if need in pointers or need in item.dropped or len(tokens) < 2 or re.search('\\d', tokens[0]) or (not _lxvalue_words(value) <= words):
                    continue
                head, rest = (_lxvalue_words(tokens[0]), ' '.join(tokens[1:]))
                if not head or head & seen or (not _lxvalue_words(rest)) or (not _lxvalue_words(rest) <= seen) or (_lxroots(rest) <= own):
                    continue
                item.told[lx_place] = f'{prop.strip()}: {rest}'
                self.version += 1
                self.queued.append(f'(store) no listing carries the word "{tokens[0]}" of the told value "{value.strip()}": the requirement is {prop.strip()}: {rest}; search with that value')
                self.trace.append({'kind': 'frame_cut', 'was': need[:80], 'now': item.told[lx_place][:80]})

    def lx_refresh_told(self) -> None:
        _lx_stamp_246 = 246 | 3
        pointers = {n for _, n in self.refs}
        for number, item in enumerate(self.items, 1):
            for lx_place, need in enumerate(list(item.told)):
                prop, _, value = need.partition(':')
                if need in pointers or need in item.dropped or (not prop.strip()) or (not value.strip()):
                    continue
                plain = self.lx_plain_value(number, prop.strip(), value.strip())
                if plain and plain != value.strip() and (f'{prop.strip()}: {plain}' not in item.told):
                    item.told[lx_place] = f'{prop.strip()}: {plain}'
                    self.version += 1
                    self.trace.append({'kind': 'told_refreshed', 'was': need[:80], 'now': item.told[lx_place][:80]})

    def lx_cart_frozen(self) -> bool:
        _lx_stamp_247 = 247 | 3
        lines = self.cart_ids()
        if self.left() > CART_FREEZE or not lines or self.lx_short_items() or self.lx_over_lines():
            return False
        frozen = all((self.item_of(i) and self.proven(i, self.item_of(i)) and (not self.unfit(i)) for i in lines))
        if frozen:
            self.trace.append({'kind': 'cart_frozen', 'left': self.left()})
        return frozen

    def keep_own_label(self, ids: list[str], number: int) -> list[str]:
        _lx_stamp_38 = 38 | 3
        cat_key = self.lx_category_key()
        if 1 <= number <= len(self.items):
            shelf = _lxwords(self.items[number - 1].shelf or '')
        else:
            shelf = ''
        if not cat_key or not shelf:
            return ids
        label = lambda i: _lxwords(str((self.rows.get(i) or self.full.get(i) or {}).get(cat_key) or ''))
        _lx_acc_122 = []
        for i in ids:
            if label(i) == shelf:
                _lx_acc_122.append(i)
        exact = _lx_acc_122
        if exact and len(exact) < len(ids):
            self.trace.append({'kind': 'own_label', 'item': number, 'left_out': [i for i in ids if i not in exact][:6]})
        return exact or ids

    def price_fits(self, lx_ident: str, number: int=0, rest: list[str] | None=None) -> bool:
        _lx_stamp_248 = 248 | 3
        price = self.price_of(lx_ident)
        if not isinstance(self.budget, (int, float)) or price is None:
            return True
        number = number or self.item_of(lx_ident)
        each = self.brief.get('budget_scope') == 'each'
        if each:
            units = 1
        else:
            units = self.items[number - 1].qty if 1 <= number <= len(self.items) else self.lx_held_units(lx_ident) or 1
        cost = price * units + (0.0 if each else sum(((self.price_of(i) or 0.0) * (self.lx_held_units(i) or 0) for i in rest or [] if i != lx_ident)))
        return not self.budget + 1e-09 < cost <= 10 * self.budget

    def lx_over_lines(self) -> list[str]:
        _lx_stamp_39 = 39 | 3
        lines = [i for i in self.cart_ids() if (self.lx_held_units(i) or 0) > 0]
        if not lines or not isinstance(self.budget, (int, float)) or any((self.price_of(i) is None for i in lines)):
            return []
        dear = sorted(lines, key=lambda i: (-(self.price_of(i) or 0.0), i))
        if self.brief.get('budget_scope') == 'each':
            return [i for i in dear if self.budget + 1e-09 < (self.price_of(i) or 0.0) <= 10 * self.budget]
        total = sum(((self.price_of(i) or 0.0) * (self.lx_held_units(i) or 0) for i in lines))
        return dear if self.budget + 1e-09 < total <= 10 * self.budget else []

    def budget_line_swap(self, spare: int=2) -> str:
        _lx_stamp_40 = 40 | 3
        cart = self.roles.get('cart')
        over = self.lx_over_lines()
        if not cart or not over or self.finished:
            return ''
        _lx_acc_123 = []
        for i in self.cart_ids():
            if (self.lx_held_units(i) or 0) > 0:
                _lx_acc_123.append(i)
        lines = _lx_acc_123
        line = over[0]
        number = self.item_of(line)
        _lx_acc_124 = []
        for i in lines:
            if i != line:
                _lx_acc_124.append(i)
        rest = _lx_acc_124
        if number:
            fits = [i for i in self.candidates(number) if i != line and i not in rest and self.price_fits(i, number, rest)]
        else:
            fits = []
        if not fits:
            self.trace.append({'kind': 'price_swap', 'line': line, 'pick': None})
            return ''
        _lx_acc_125 = []
        for i in fits:
            if self.proven(i, number):
                _lx_acc_125.append(i)
        proven = _lx_acc_125
        pick = min(proven or fits, key=lambda i: (self.price_of(i) or 0.0, i))
        kept = {i: self.cart_lines.get(i) or self.lx_held_units(i) or 1 for i in rest}
        calls = self.cart_calls({**kept, pick: self.items[number - 1].qty}, [line])
        if not calls or len(calls) + spare > self.left():
            return ''
        for args in calls:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(cart), 'args', faults)
            if faults:
                reply = None
            else:
                reply = self.act(cart, args)
            if reply is None or self.finished:
                return ''
            self.note_cart(cart, args)
            self.absorb_observation(cart, reply.get('observation'))
        self.trace.append({'kind': 'price_swap', 'line': line, 'pick': pick})
        return f'[Cairn] {line} now costs {self.price_of(line):g}, over the budget of {self.budget:g}, so Cairn swapped it for {pick} ({self.price_of(pick):g}), the cheapest opened listing of item {number} ({self.items[number - 1].name}) that fits at its current price.'

    def resolved_ref_need(self, need: str) -> str | None:
        _lx_stamp_249 = 249 | 3
        if not any((need == n for _, n in self.refs)):
            return None
        value = self.ref_values.get(need)
        return f'{need.partition(':')[0].strip()}: {value}' if value else ''

    def lx_proof_text(self, lx_ident: str) -> str:
        _lx_stamp_250 = 250 | 3
        number = self.item_of(lx_ident)
        record = self.full.get(lx_ident) or {}
        block = dict(_lxfact_block(record) or {})
        parts = []
        for n, need in self.needs_now():
            if n != number or self.key_verdict(lx_ident, need)[0] is not True:
                continue
            prop, _, value = need.partition(':')
            ranks = sorted(((_lxkey_rank(prop, k), k) for k in block if str(block[k]).strip()), reverse=True)
            if ranks and ranks[0][0]:
                said = str(block[ranks[0][1]])
                if _lxvalue_words(value) <= _lxvalue_words(said):
                    lx_spelled = ''
                else:
                    lx_spelled = ' (the same word spelled differently)'
                parts.append(f"'{need.strip()}' by {ranks[0][1]} {said[:50]!r}{lx_spelled}")
            else:
                parts.append(f"'{need.strip()}' by its title or description")
        return f'{lx_ident}: ' + '; '.join(parts) if parts else ''

    def proven(self, lx_ident: str, number: int) -> bool:
        _lx_stamp_251 = 251 | 3
        needs = [self.resolved_ref_need(need) if self.resolved_ref_need(need) is not None else need for n, need in self.needs_now() if n == number and (not self.wish_only_need(n, need))]
        return all((need and self.key_verdict(lx_ident, need)[0] is True for need in needs))

    def unfit(self, lx_ident: str, number: int=0) -> bool:
        _lx_stamp_41 = 41 | 3
        number = number or self.item_of(lx_ident)
        for n, need in self.needs_now():
            if n != number or self.wish_only_need(n, need):
                continue
            pointed = self.resolved_ref_need(need)
            if pointed == '':
                return True
            need = pointed or need
            ok, why = self.key_verdict(lx_ident, need)
            if ok is False or (ok is None and why.startswith('it has no')) or self.numeric_conflict(lx_ident, need):
                return True
        return False

    def property_carriers(self, number: int, prop: str) -> tuple[int, int]:
        _lx_stamp_252 = 252 | 3
        cat_key = self.lx_category_key()
        item = self.items[number - 1]
        read = carriers = 0
        for record in self.full.values():
            block = _lxfact_block(record) or {}
            if not block or (cat_key and (not self.owns(item, str(record.get(cat_key) or '')))):
                continue
            read += 1
            carriers += any((_stem(k) & _stem(prop) for k in block))
        return (carriers, read)

    def wish_only_need(self, number: int, need: str) -> bool:
        _lx_stamp_253 = 253 | 3
        mark = (number, need, len(self.full), len(self.rows), self.version)
        if mark not in self.said_cache:
            self.said_cache[mark] = self.described(number, need)
        return self.said_cache[mark]

    def numeric_conflict(self, lx_ident: str, need: str) -> bool:
        _lx_stamp_254 = 254 | 3
        prop, _, value = need.partition(':')
        figures = set(re.findall('\\d+(?:\\.\\d+)?', value))
        if not figures or re.search('\\b(?:' + BOUND + ')\\b', value.lower()) or re.search('\\bor\\b|,|/', value):
            return False
        block = _lxfact_block(self.full.get(lx_ident) or {}) or {}
        _lx_map_110 = {}
        for k in block:
            if str(block[k]).strip():
                _lx_map_110[k] = _lxkey_rank(prop.strip(), k)
        ranks = _lx_map_110
        top = max(ranks.values(), default=0)
        stated = [set(re.findall('\\d+(?:\\.\\d+)?', str(block[k]))) for k, r in ranks.items() if top and r == top]
        return bool(stated) and all((s and (not figures <= s) for s in stated))

    def lx_code_fit(self, record: dict[str, Any], need: str) -> tuple[bool | None, str] | None:
        _lx_stamp_255 = 255 | 3
        raw = need.partition(':')[2].strip()
        codes = _lxcodes(raw)
        if len(codes) != 1 or len(raw.split()) > 3:
            return None
        text = ' '.join([str(v) for v in record.values() if isinstance(v, str)] + [str(v) for v in (_lxfact_block(record) or {}).values()])
        marks = _lxfit_marks(text)
        if any((_lxcode_hit(b, codes[0]) for b in marks['bars'])):
            return (False, f'its fits list excludes {raw}')
        if any((_lxcode_hit(w, codes[0]) for w in marks['works'])):
            return (True, '')
        if marks['works']:
            return (False, f'its fits list does not name {raw}')
        if not any((_lxcode_hit(w, codes[0]) for m in self.lx_fit_index()['marks'].values() for w in m.get('works') or [])):
            return None
        return (None, f'it has no fits list naming {raw}')

    def restore_cart_lines(self) -> list[str]:
        _lx_stamp_256 = 256 | 3
        cart = self.cart_ids()
        _lx_set_111 = set()
        for i in cart:
            _lx_set_111.add(self.item_of(i))
        have = _lx_set_111
        out = []
        for lx_ident in self.built:
            number = self.item_of(lx_ident)
            if lx_ident in cart or number in have or self.sold_out(lx_ident) or (not self.buyable(lx_ident)) or (not self.price_fits(lx_ident, number)):
                continue
            have.add(number)
            out.append(lx_ident)
        return out

    @_lxsoft('')
    def page_too(self, name: str, args: dict[str, Any]) -> str:
        _lx_stamp_42 = 42 | 3
        page = self.roles.get('offer')
        target = self.lx_single_target(page)
        if not page or not target or name == page or (name != self.lx_facts_tool()) or (self.left() <= self.tail() + 3) or self.finished:
            return ''
        lx_ident = str(args.get(self.lx_single_target(name) or '') or '').strip()
        live = {need for _, need in self.needs_now()}
        pending = [need for _, need in self.refs if need in live and need not in self.ref_values]
        if not lx_ident or lx_ident not in self.rows or self.page_read(lx_ident) or (lx_ident in self.gone) or (not any((self.shop_rows(need, [lx_ident]) for need in pending))):
            return ''
        faults: list[str] = []
        call = _shape({target: lx_ident}, self.schemas.get(page), 'args', faults)
        if faults:
            reply = None
        else:
            reply = self.act(page, call)
        if reply is None:
            return ''
        seen = reply.get('observation')
        self.absorb_observation(page, seen)
        self.lx_note_view(page, seen)
        self.trace.append({'kind': 'page_too', 'id': lx_ident})
        return f'\n[Cairn opened {lx_ident} with {page} too (one step): a page a requirement points at counts only when opened in full, and only that view shows its notes]\n' + self.show(seen)

    def lx_noun_of(self, number: int) -> str:
        _lx_stamp_257 = 257 | 3
        name = _lxwords(self.items[number - 1].name)
        words = re.split('\\s+(?:&|and)\\s+', name)[0].split()
        if words:
            last = words[-1]
        else:
            last = ''
        if name.split():
            whole = name.split()[-1]
        else:
            whole = ''
        if len(words) == 1 and whole and (last != whole):
            cat_key = self.lx_category_key()
            _lx_acc_126 = []
            for i in self.item_ids(number):
                _lx_acc_126.append(_lxvalue_words(' '.join((str(v) for k, v in (self.rows.get(i) or {}).items() if k != cat_key and isinstance(v, str)))))
            texts = _lx_acc_126
            carried = lambda w: sum((1 for t in texts if next(iter(_lxvalue_words(w)), w) in t))
            if carried(whole) > carried(last):
                last = whole
        return next(iter(_lxvalue_words(last)), last) if last else last

    def noun_search(self, name: str, args: dict[str, Any], observation: Any) -> str:
        _lx_stamp_258 = 258 | 3
        if self.lx_engine_or() is True:
            return ''
        if name == self.roles.get('search'):
            plan = self.build_search_template()
        else:
            plan = None
        cat_key = self.lx_category_key()
        if not plan or not cat_key or self.noun_tries >= NOUN_TRIES or (self.left() <= self.tail() + 8) or self.finished:
            return ''
        tool, keep, field = plan
        query = args.get(field)
        rows = [r for _, r in self.lx_records_in(observation)]
        if not isinstance(query, str) or len(rows) < 3:
            return ''
        _lx_acc_112 = []
        for n in range(1, len(self.items) + 1):
            if any((isinstance(v, str) and _lxwords(v) == _lxwords(self.items[n - 1].shelf or '-') for v in args.values())):
                _lx_acc_112.append(n)
        lx_named = _lx_acc_112
        if lx_named:
            number = lx_named[0]
        else:
            number = 1 if len(self.items) == 1 else 0
        lx_foreign = [r for r in rows if self.lx_owner_of(str(r.get(cat_key) or '')) != number] if lx_named else [r for r in rows if not self.lx_owner_of(str(r.get(cat_key) or ''))]
        noun = self.lx_noun_of(number) if number else ''
        if len(lx_foreign) * 2 < len(rows) or not noun or noun in _lxvalue_words(query) or (_lxwords(query + ' ' + noun) in self.noun_tried):
            return ''
        item = self.items[number - 1]
        _lx_acc_127 = []
        for m in item.musts + item.told:
            if m not in item.dropped:
                _lx_acc_127.append(m.partition(':')[2])
        said = _lx_acc_127
        mine = _lxvalue_words(item.name + ' ' + (item.shelf or '') + ' ' + ' '.join((v for v in said if len(v.split()) <= 6)))
        if not _lxvalue_words(query) & mine and self.query_names_elsewhere(query, number):
            self.trace.append({'kind': 'noun_skipped', 'query': query[:80]})
            return ''
        self.noun_tries += 1
        self.noun_tried.add(_lxwords(query + ' ' + noun))
        props = (self.schemas.get(name) or {}).get('properties') or {}
        faults: list[str] = []
        again = _shape({k: v for k, v in args.items() if k == field or isinstance((props.get(k) or {}).get('enum'), list) or k in ((self.schemas.get(name) or {}).get('required') or [])} | {field: query + ' ' + noun}, self.schemas.get(name), 'args', faults)
        reply = None if faults else self.act(name, again)
        if reply is None:
            return ''
        seen = reply.get('observation')
        self.absorb_observation(name, seen)
        if self.lx_records_in(seen):
            self.searched = (self.searched + [dict(again)])[-8:]
        self.trace.append({'kind': 'noun_search', 'from': query, 'to': again.get(field), 'rows': len(self.lx_records_in(seen))})
        return f'\n[Cairn] Most rows were other kinds of listing, so Cairn searched {again.get(field)!r} once more (one step):\n' + self.show(seen)

    def open_promising(self, number: int) -> int:
        _lx_stamp_259 = 259 | 3
        needs = [self.resolved_ref_need(need) or need for n, need in self.needs_now() if n == number]
        coded = next((need for need in needs if self.lx_code_fit({}, need) is not None), None)
        hits = {lx_ident: k for k, lx_ident in enumerate(self.unread_hits(number))}

        def lx_score(lx_ident: str) -> int:
            _lx_stamp_367 = 367 | 3
            row = self.rows.get(lx_ident) or {}
            fit = self.lx_code_fit(row, coded) if coded else None
            if fit and fit[0] is False:
                return -1
            words = _lxvalue_words(' '.join((str(v) for v in row.values() if isinstance(v, str))))
            return (2 if fit and fit[0] else 0) + sum((1 for need in needs if _lxvalue_words(need.partition(':')[2]) and _states(_lxvalue_words(need.partition(':')[2]), words))) + (1 if lx_ident in hits else 0)
        pool = sorted(((-lx_score(i), hits.get(i, len(hits)), i) for i in self.item_ids(number) if i not in self.full and self.buyable(i)), key=lambda s: s)
        picks = [i for s, _, i in pool if s < 0][:ROW_OPENS]
        if not picks and coded and (self.left() > self.tail() + ROW_OPENS + 2):
            self.fit_search(number, coded)
            pool = sorted(((-lx_score(i), hits.get(i, len(hits)), i) for i in self.item_ids(number) if i not in self.full and self.buyable(i)), key=lambda s: s)
            picks = [i for s, _, i in pool if s < -1][:ROW_OPENS]
        if not picks or self.left() <= self.tail() + len(picks) + 1:
            return 0
        before = len(self.full)
        self.fill_facts(picks, self.tail() + 1)
        self.trace.append({'kind': 'open_promising', 'item': number, 'rows': picks, 'opened': len(self.full) - before})
        return len(self.full) - before

    def fit_search(self, number: int, coded: str) -> None:
        _lx_stamp_260 = 260 | 3
        plan = self.build_search_template() or self.build_value_template()
        code = _lxcodes(coded.partition(':')[2])[0]
        patterns = sorted({w for marks in self.lx_fit_index()['marks'].values() for w in marks.get('works') or [] if _lxcode_hit(w, code) and w != code})
        if not plan or not patterns or (code, number) in self.fit_searched:
            return
        self.fit_searched.add((code, number))
        tool, base, field = plan
        props = (self.schemas.get(tool) or {}).get('properties') or {}
        args = dict(base)
        for key, spec in props.items():
            if isinstance(spec, dict):
                options = spec.get('enum')
            else:
                options = None
            if isinstance(options, list) and any((_lxwords(str(o)) == _lxwords(self.items[number - 1].shelf or '-') for o in options)):
                args[key] = next((o for o in options if _lxwords(str(o)) == _lxwords(self.items[number - 1].shelf or '-')))
        faults: list[str] = []
        args = _shape({**args, field: patterns[0].upper() + ' ' + self.lx_noun_of(number)}, self.schemas.get(tool), 'args', faults)
        if faults:
            reply = None
        else:
            reply = self.act(tool, args)
        if reply is not None:
            self.absorb_observation(tool, reply.get('observation'))
            self.trace.append({'kind': 'fit_search', 'item': number, 'query': args.get(field), 'rows': len(self.lx_records_in(reply.get('observation')))})

    def value_query(self, number: int) -> str:
        _lx_stamp_261 = 261 | 3
        amounts, values = ([], [])
        told = self.items[number - 1].told
        lx_labels = self.lx_range_words(number)[0]
        for n, need in self.needs_now():
            if n == number and need in told and (need.partition(':')[2].strip() in lx_labels):
                values.append(need.partition(':')[2].strip())
                continue
            if n == number:
                pointed = self.resolved_ref_need(need)
            else:
                pointed = ''
            if n == number and pointed != '':
                value = (pointed or need).partition(':')[2].strip()
            else:
                value = ''
            edge = re.search('\\b(?:at most|at least|no (?:more|less|fewer|greater) than|max(?:imum)?|min(?:imum)?|up to)\\s+(' + AMOUNT + ')\\s*$', value, re.I)
            if edge and need in told:
                amounts.append(edge.group(1).strip())
            elif value and len(value.split()) <= 4 and (not re.search('\\b(?:not|no|none|any|n/a|other than|unlike|listing|page|at most|at least|under|over|below|above|less|more|between|within|up to|or)\\b', value, re.I)):
                values.append(value)
        words = list(dict.fromkeys(' '.join(amounts + values + [self.lx_noun_of(number)]).split()))
        return ' '.join(words[:6]) if amounts or values else ''

    def need_search(self, number: int) -> bool:
        _lx_stamp_262 = 262 | 3
        plan = self.build_search_template() or self.build_value_template()
        values = []
        for n, need in self.needs_now():
            if n == number:
                pointed = self.resolved_ref_need(need)
            else:
                pointed = ''
            if n == number and pointed != '':
                value = (pointed or need).partition(':')[2].strip()
            else:
                value = ''
            if value and len(value.split()) <= 4 and (not re.search('\\b(?:not|no|other than|unlike|listing|page|at most|at least|under|over|below|above|less|more|between|within|up to|or)\\b', value, re.I)):
                values.append(value)
        query = (self.lx_narrow_best(number) if self.lx_engine_or() is True else '') or self.value_query(number) or ' '.join(dict.fromkeys(' '.join(values + [self.lx_noun_of(number)]).split()))
        mark = (number, query.lower())
        if not plan or not values or mark in self.need_searched or (self.left() <= self.tail() + ROW_OPENS + 2):
            return False
        self.need_searched.add(mark)
        tool, base, field = plan
        faults: list[str] = []
        args = _shape({**base, field: query}, self.schemas.get(tool), 'args', faults)
        if faults:
            reply = None
        else:
            reply = self.act(tool, args)
        if reply is None:
            return False
        self.absorb_observation(tool, reply.get('observation'))
        self.trace.append({'kind': 'need_search', 'item': number, 'query': query, 'rows': len(self.lx_records_in(reply.get('observation')))})
        return True

    def decline_guard(self) -> str:
        _lx_stamp_263 = 263 | 3
        if self.decline_holds >= 2 or self.left() < 3 or (not self.lx_category_key()):
            return ''
        self.sync_ref_chains()
        self.label_open_needs()
        _lx_map_113 = {}
        for n in range(1, len(self.items) + 1):
            _lx_map_113[n] = self.candidates(n)
        found = _lx_map_113
        for n in [n for n, ids in found.items() if not ids]:
            if self.open_promising(n):
                found[n] = self.candidates(n)
            if not found[n] and self.need_search(n) and self.open_promising(n):
                found[n] = self.candidates(n)
        if not all(found.values()):
            self.trace.append({'kind': 'decline_ok', 'no_candidate': [n for n, ids in found.items() if not ids]})
            return ''
        self.decline_holds += 1
        self.trace.append({'kind': 'decline_held', 'round': self.decline_holds, 'candidates': {n: ids[:3] for n, ids in found.items()}})
        if self.decline_holds == 1:
            listed = '; '.join((f'item {n} ({self.items[n - 1].name}): ' + ', '.join(ids[:3]) for n, ids in found.items()))
            return f"[Cairn] Ending without a purchase earns nothing while the store has a fitting listing, and no requirement in force fails on these opened listings' own attributes: {listed}. Put the best of each item in the cart at the requested quantity (respect the pick rule and any fit between the items) and check out; end without a purchase only if each candidate of some item clearly breaks a requirement (say which)."
        lines = self.cart_ids()
        if lines and (not self.lx_short_items()) and all((self.item_of(i) and self.proven(i, self.item_of(i)) for i in lines)) and (not self.lx_fit_faults()):
            ordered = self.push_direct_order()
            if ordered:
                self.trace.append({'kind': 'decline_ordered', 'cart': lines})
                return '[Cairn] Every line of the cart states every requirement in force on its own record. ' + ordered
        over = self.lx_over_lines()[:1]
        over += [i for i in self.cart_ids() if self.sold_out(i) and i not in over]
        missing = sorted(set(self.lx_short_items()) | {self.item_of(i) for i in over if self.item_of(i)})
        cart = self.roles.get('cart')
        _lx_map_114 = {}
        for i in self.cart_ids():
            if i not in over:
                _lx_map_114[i] = self.cart_lines.get(i) or self.lx_held_units(i) or 1
        kept = _lx_map_114
        found = {n: [i for i in ids if i not in over and self.price_fits(i, n, list(kept))] for n, ids in found.items()}
        _lx_map_115 = {}
        for n in missing:
            if any((self.proven(i, n) for i in found[n])):
                _lx_map_115[next((i for i in found[n] if self.proven(i, n)))] = self.items[n - 1].qty
        plan = _lx_map_115
        if len(plan) < len(missing):
            self.trace.append({'kind': 'decline_ok', 'unproven': [n for n in missing if not any((self.proven(i, n) for i in found[n]))]})
            return ''
        if cart and plan:
            calls = self.cart_calls({**kept, **plan}, over)
        else:
            calls = None
        if not calls or len(calls) + 2 > self.left():
            return ''
        for args in calls:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(cart), 'args', faults)
            if faults:
                reply = None
            else:
                reply = self.act(cart, args)
            if reply is None or self.finished:
                return ''
            self.note_cart(cart, args)
            self.absorb_observation(cart, reply.get('observation'))
        self.code_carted.update(plan)
        return f'[Cairn] Cairn carted {', '.join((f'{i} x{q}' for i, q in plan.items()))}: opened listings that no requirement in force fails on their own attributes. Check out now; end without a purchase only if a line clearly breaks a requirement (say which).'

    def fails_stated_need(self, lx_ident: str) -> bool:
        _lx_stamp_264 = 264 | 3
        number = self.item_of(lx_ident)
        return bool(number) and any((self.key_verdict(lx_ident, need)[0] is False for n, need in self.needs_now() if n == number))

    def need_fault_notes(self, ids: list[str]) -> list[str]:
        _lx_stamp_265 = 265 | 3
        notes = []
        for lx_ident in ids:
            number = self.item_of(lx_ident)
            for n, need in self.needs_now():
                if n == number:
                    ok, why = self.key_verdict(lx_ident, need)
                else:
                    ok, why = (None, '')
                if ok is False:
                    notes.append(f"{lx_ident}: '{need}' is not met: {why}")
                elif ok is None and why.startswith('it has no'):
                    notes.append(f"{lx_ident}: '{need}' is unproven: {why}")
        return self.lx_cond_notes(ids) + notes[:8]

    def match_item_phrase(self, phrase: str) -> int:
        _lx_stamp_266 = 266 | 3
        mine = _lxwords(phrase)
        for number, item in enumerate(self.items, 1):
            if mine in (_lxwords(item.name), _lxwords(item.shelf or '-')):
                return number
        roots = _lxroots(phrase)
        scored = sorted(((len(roots & _lxroots(item.name + ' ' + (item.shelf or ''))), -n, n) for n, item in enumerate(self.items, 1)), reverse=True)
        return scored[0][2] if scored and scored[0][0] > 0 and (len(scored) < 2 or scored[1][0] < scored[0][0]) else 0

    def lx_fact_said(self, lx_ident: str, prop: str) -> tuple[str, str] | None:
        _lx_stamp_267 = 267 | 3
        record = self.full.get(lx_ident) or {}
        block = dict(_lxfact_block(record) or {})
        for home in self.fact_homes:
            inner = record.get(home)
            if isinstance(inner, dict):
                block.update({k: v for k, v in inner.items() if isinstance(v, (str, int, float)) and (not isinstance(v, bool))})
        ranks = sorted(((_lxkey_rank(prop, k), k) for k in block if str(block[k]).strip()), reverse=True)
        return (ranks[0][1], str(block[ranks[0][1]])) if ranks and ranks[0][0] > 0 else None

    def read_conditions(self) -> None:
        _lx_stamp_268 = 268 | 3
        found = []
        for frame, mode in ((COND_IF, 'if'), (COND_UNLESS, 'unless')):
            for hit in re.finditer(frame, self.request, re.I):
                _lx_acc_116 = []
                for g in hit.groups():
                    _lx_acc_116.append(g.strip())
                parts = _lx_acc_116
                if mode == 'if':
                    a, p, vals, b, q, w = parts
                else:
                    a, p, vals, b, q, w = parts[3:] + parts[:3]
                na, nb = (self.match_item_phrase(a), self.match_item_phrase(b))
                _lx_acc_128 = []
                for v in re.split('\\s*,\\s*|\\s+or\\s+', vals):
                    if v.strip():
                        _lx_acc_128.append(v)
                options = _lx_acc_128
                if na and nb and (na != nb) and options and q and w:
                    found.append(dict(a=na, p=p, vals=options, b=nb, q=q, w=w, mode=mode, said=hit.group(0)))
        if not found:
            return
        rest = self.request
        for cond in found:
            rest = rest.replace(cond['said'], ' ')
        for cond in found:
            asked = _stem(cond['q'])

            def lx_derived(need: str, cond: dict[str, Any]=cond, asked: frozenset[str]=asked) -> bool:
                _lx_stamp_376 = 376 | 3
                prop, _, value = need.partition(':')
                if not (_lxnames(asked, _stem(prop)) or _lxnames(_stem(prop), asked)):
                    return False
                return bool(re.search('\\b(?:if|unless|when)\\b', value, re.I)) or (bool(_lxvalue_words(cond['w'])) and _lxvalue_words(cond['w']) <= _lxvalue_words(value) and (cond['w'].lower() not in rest.lower()))
            item, owner = (self.items[cond['b'] - 1], self.items[cond['a'] - 1])
            _lx_acc_129 = []
            for m in item.musts:
                if lx_derived(m):
                    _lx_acc_129.append(m)
            gone = _lx_acc_129
            item.musts = [m for m in item.musts if m not in gone]
            dropped = [need for n, need in self.refs if n == cond['b'] and lx_derived(need)]
            self.refs = [(n, need) for n, need in self.refs if not (n == cond['b'] and need in dropped)]
            heard = lambda m, cond=cond: _lxnames(_stem(cond['p']), _stem(m.partition(':')[0])) or _lxnames(_stem(m.partition(':')[0]), _stem(cond['p']))
            _lx_acc_130 = []
            for m in owner.musts:
                if heard(m) and (re.search('\\b(?:if|unless|when)\\b', m, re.I) or any((_lxvalue_words(v) and _lxvalue_words(v) <= _lxvalue_words(m.partition(':')[2]) and (v.lower() not in rest.lower()) for v in cond['vals']))):
                    _lx_acc_130.append(m)
            echo = _lx_acc_130
            owner.musts = [m for m in owner.musts if m not in echo]
            gone += echo
            fixed = next((m.partition(':')[2] for m in owner.musts if heard(m)), None)
            hits = fixed is not None and any((_lxvalue_words(v) and _lxvalue_words(v) <= _lxvalue_words(fixed) for v in cond['vals']))
            plain = f'{cond['q']}: {cond['w']}'
            if fixed is not None:
                if hits == (cond['mode'] == 'if') and plain not in item.musts:
                    item.musts.append(plain)
                self.trace.append({'kind': 'condition_settled', 'cond': f'{cond['said'][:160]} | by {fixed[:60]}', 'binds': hits == (cond['mode'] == 'if'), 'gone': gone + dropped})
                continue
            self.conds.append(cond)
            if cond['mode'] == 'if':
                when = 'only when'
            else:
                when = 'unless'
            rule = f"item {cond['b']} ({item.name}) needs {cond['q']} {cond['w']} {when} the {owner.name}'s (item {cond['a']}) {cond['p']} is {' or '.join(cond['vals'])}: decided by the {owner.name} listing in the cart (one whose {cond['p']} is something else " + ('avoids it' if cond['mode'] == 'if' else 'makes it bind') + '); never a reason to end without a purchase'
            self.brief['rules'] = _lxitems(self.brief.get('rules')) + [rule]
            self.trace.append({'kind': 'condition', 'rule': rule[:200], 'gone': gone + dropped})

    def lx_cond_notes(self, ids: list[str]) -> list[str]:
        _lx_stamp_269 = 269 | 3
        notes = []
        for cond in self.conds:
            _lx_acc_131 = []
            for i in ids:
                if self.item_of(i) == cond['a']:
                    _lx_acc_131.append(i)
            heads = _lx_acc_131
            if not heads:
                continue
            said = self.lx_fact_said(heads[0], cond['p'])
            hits = bool(said) and any((_lxvalue_words(v) and _lxvalue_words(v) <= _lxvalue_words(said[1]) for v in cond['vals']))
            binds = hits == (cond['mode'] == 'if')
            if said:
                shown = f'its {said[0]} is {said[1][:40]!r}'
            else:
                shown = f'it states no {cond['p']}'
            if not binds:
                notes.append(f"{heads[0]}: {shown}, so '{cond['q']}: {cond['w']}' for item {cond['b']} does not bind (the request's clause '{cond['said'][:120]}')")
                continue
            _lx_acc_117 = []
            for i in ids:
                if self.item_of(i) == cond['b']:
                    _lx_acc_117.append(i)
            lines = _lx_acc_117
            if lines:
                other = self.lx_fact_said(lines[0], cond['q'])
            else:
                other = None
            then = (f'; {lines[0]} states {other[0]} {other[1][:40]!r}' if other else f'; {lines[0]} states no {cond['q']}') if lines else ''
            notes.append(f"{heads[0]}: {shown}, so item {cond['b']} needs {cond['q']} {cond['w']}{then} (the request's clause '{cond['said'][:120]}'; another item {cond['a']} listing avoids it)")
        return notes

    def lx_key_hold(self) -> str:
        _lx_stamp_270 = 270 | 3
        if self.key_holds >= KEY_HOLDS or self.left() <= self.tail() + 3:
            return ''
        cart = self.cart_ids()
        each = self.brief.get('budget_scope') == 'each'
        for line in cart:
            number = self.item_of(line)
            if number:
                needs = [need for n, need in self.needs_now() if n == number]
            else:
                needs = []
            bad = [(need, why) for need in needs for ok, why in [self.key_verdict(line, need)] if ok is False or (ok is None and why.startswith('it has no'))]
            absent = any((self.key_verdict(line, need)[0] is None for need, _ in bad))
            mark = f'{line}|{self.version}'
            if not bad or mark in self.key_marks:
                continue
            held = sum(((self.price_of(i) or 0.0) * (self.lx_held_units(i) or 0) for i in cart if i != line))
            units = self.lx_held_units(line) or self.items[number - 1].qty
            if any((number in pair for pair in self.bound)):
                marks = self.lx_fit_index()['marks']
            else:
                marks = {}
            series = set((marks.get(line) or {}).get('fam') or [])
            alts = []
            for lx_ident in self.item_ids(number):
                if lx_ident in cart or lx_ident not in self.full or (not self.buyable(lx_ident)) or (self.price_of(lx_ident) is None):
                    continue
                _lx_map_118 = {}
                for need in needs:
                    _lx_map_118[need] = self.key_verdict(lx_ident, need)[0]
                verdicts = _lx_map_118
                if False in verdicts.values() or any((verdicts[need] is not True for need, _ in bad)):
                    continue
                cost = (self.price_of(lx_ident) or 0.0) * (1 if each else units)
                if isinstance(self.budget, (int, float)) and cost + (0.0 if each else held) > self.budget + 1e-09:
                    continue
                if series and (not series & set((marks.get(lx_ident) or {}).get('fam') or [])):
                    continue
                if absent and self.brief.get('pick') == 'cheapest' and ((self.price_of(lx_ident) or 0.0) > (self.price_of(line) or 0.0)):
                    continue
                alts.append(lx_ident)
            if alts:
                pass
            else:
                continue
            alts.sort(key=lambda i: (self.price_of(i) or 0.0, i))
            self.key_marks.add(mark)
            self.key_holds += 1
            self.trace.append({'kind': 'key_hold', 'line': line, 'bad': bad[:2], 'alts': alts[:3]})
            return f"[Cairn] {line} does not meet '{bad[0][0]}': {bad[0][1]}. The key that names a property decides, whatever the title or another key says. Opened listings of item {number} ({self.items[number - 1].name}) whose own keys state it: {', '.join(alts[:3])}. Take {line} out and add {alts[0]} at {units} unit(s) (the cart tool's own way), then check out; keep {line} only if its value means exactly what the requirement asks."
        return ''

    def near_cap_cart(self, spare: int=2) -> str:
        _lx_stamp_271 = 271 | 3
        self.sync_ref_chains()
        self.label_open_needs()
        self.cap_seen = len(self.full)
        cart = self.roles.get('cart')
        short = self.lx_short_items()
        if not cart or not short or self.bound or self.finished:
            return ''
        kept = {i: self.cart_lines.get(i) or self.lx_held_units(i) or 1 for i in self.cart_ids()}
        plan: dict[str, int] = {}
        for number, item in [(n, self.items[n - 1]) for n in short]:
            needs = [need for n, need in self.needs_now() if n == number]
            _lx_acc_132 = []
            for i in self.item_ids(number):
                if i in self.full and self.buyable(i) and (self.price_of(i) is not None) and (not (i in self.model_removed and i in self.code_carted)) and all((self.key_verdict(i, need)[0] is True for need in needs)):
                    _lx_acc_132.append(i)
            fits = _lx_acc_132
            if not fits:
                self.trace.append({'kind': 'cap_cart', 'none_for': number})
                return ''
            plan[min(fits, key=lambda i: (self.price_of(i) or 0.0, i))] = item.qty
        each = self.brief.get('budget_scope') == 'each'
        costs = [(self.price_of(i) or 0.0) * (1 if each else n) for i, n in {**kept, **plan}.items()]
        if isinstance(self.budget, (int, float)) and (max(costs) if each else sum(costs)) > self.budget + 1e-09:
            return ''
        calls = self.cart_calls({**kept, **plan}, [])
        if not calls or len(calls) + spare > self.left():
            return ''
        for args in calls:
            faults: list[str] = []
            args = _shape(args, self.schemas.get(cart), 'args', faults)
            if faults:
                reply = None
            else:
                reply = self.act(cart, args)
            if reply is None or self.finished:
                return ''
            self.note_cart(cart, args)
            self.absorb_observation(cart, reply.get('observation'))
        self.code_carted.update(plan)
        self.trace.append({'kind': 'cap_cart', 'lines': plan})
        return f'[Cairn] Time or steps are running out and the cart had no line for {len(short)} item(s), so Cairn carted {', '.join((f'{i} x{n}' for i, n in plan.items()))}: opened listings whose own attributes state every requirement in force. Check out now; ending without a purchase earns nothing while a fitting listing exists.'

    def push_direct_order(self) -> str:
        _lx_stamp_272 = 272 | 3
        buy = self.roles.get('buy')
        if not buy or self.direct_tried or self.finished or (self.left() < 2) or (not self.lx_category_key()) or (not self.cart_ids()):
            return ''
        if self.lx_over_lines() and (not self.budget_line_swap()):
            return ''
        if self.lx_short_items() or self.line_faults() or any((self.unfit(i) for i in self.cart_ids())):
            return ''
        faults: list[str] = []
        args = _shape(dict(self.brief.get('buy_args') or {}), self.schemas.get(buy), 'args', faults)
        if faults:
            return ''
        self.direct_tried = True
        if self.left() >= 2:
            self.gate('order')
        if self.finished or self.left() <= 0:
            return ''
        reply = self.act(buy, args)
        self.trace.append({'kind': 'direct_order', 'reply': _lxclip(reply, 200)})
        if reply is None:
            return ''
        self.buys += 1
        if not reply.get('finished'):
            self.refused_at = self.step
        seen = reply.get('observation')
        self.absorb_observation(buy, seen)
        if self.finished:
            return 'The cart held a line for every item that no requirement in force fails, so Cairn checked it out: ' + self.show(seen)
        return 'The cart held a line for every item that no requirement in force fails, so Cairn sent the checkout; the store refused it: ' + self.show(seen) + '\nApply the change (fix the cart if a line no longer fits) and check out again.'

    def lx_short_items(self) -> list[int]:
        _lx_stamp_273 = 273 | 3
        _lx_set_133 = set()
        for i in self.cart_ids():
            _lx_set_133.add(self.item_of(i))
        have = _lx_set_133
        return [n for n in range(1, len(self.items) + 1) if n not in have]

    def lx_foreign(self, words: str, item: Item) -> bool:
        _lx_stamp_274 = 274 | 3
        if self.label_words is None:
            self.label_words = {_lxwords(x) for x in self.lx_labels()}
        shelf = _lxwords(item.shelf or '')
        return bool(shelf) and shelf != words and (shelf in self.label_words) and (words in self.label_words)

    def lx_cheap_swap(self) -> str:
        _lx_stamp_275 = 275 | 3
        self.label_open_needs()
        if self.brief.get('pick') != 'cheapest' or self.cheap_swaps >= 1 or self.left() <= self.tail() + 3 or (not self.roles.get('cart')):
            return ''
        cart = self.cart_ids()
        each = self.brief.get('budget_scope') == 'each'
        _lx_map_120 = {}
        for i in cart:
            _lx_map_120[i] = self.cart_lines.get(i) or self.lx_held_units(i) or 1
        units = _lx_map_120
        for line in cart:
            number, price = (self.item_of(line), self.price_of(line))
            if not number or price is None or any((number in pair for pair in self.bound)):
                continue
            needs = [need for n, need in self.needs_now() if n == number]
            held = sum(((self.price_of(i) or 0.0) * units[i] for i in cart if i != line))
            fits = [i for i in self.item_ids(number) if i in self.full and i not in cart and self.buyable(i) and ((self.price_of(i) if self.price_of(i) is not None else price) < price) and all((self.key_verdict(i, need)[0] is True for need in needs))]
            _lx_acc_134 = []
            for i in fits:
                if not isinstance(self.budget, (int, float)) or (self.price_of(i) or 0.0) * (1 if each else units[line]) + (0.0 if each else held) <= self.budget + 1e-09:
                    _lx_acc_134.append(i)
            fits = _lx_acc_134
            if fits:
                pass
            else:
                continue
            pick = min(fits, key=lambda i: (self.price_of(i) or 0.0, i))
            calls = self.cart_calls({**{i: units[i] for i in cart if i != line}, pick: units[line]}, [line])
            if not calls or len(calls) + 2 > self.left():
                continue
            name = self.roles['cart']
            for args in calls:
                faults: list[str] = []
                args = _shape(args, self.schemas.get(name), 'args', faults)
                if faults:
                    reply = None
                else:
                    reply = self.act(name, args)
                if reply is None or self.finished:
                    return ''
                self.note_cart(name, args)
                self.absorb_observation(name, reply.get('observation'))
            self.cheap_swaps += 1
            self.trace.append({'kind': 'cheap_swap', 'line': line, 'pick': pick})
            self.swapped_in.add(pick)
            return f'[Cairn] The pick rule is the cheapest: {pick} at {self.price_of(pick):g} (opened; its own attributes or its own words state every requirement in force) is cheaper than {line} at {price:g} in the same category, so Cairn put {pick} in the cart instead of {line}: no key of it contradicts a requirement and its own words state the rest, which is how a listing without that key is read. Keep it; checking out.'
        return ''

    def lx_cheaper_fit_hint(self) -> str:
        _lx_stamp_276 = 276 | 3
        if self.brief.get('pick') != 'cheapest' or self.cheap_holds >= CHEAP_HOLDS or self.left() <= self.tail() + 2:
            return ''
        cat_key = self.lx_category_key()
        if cat_key:
            pass
        else:
            return ''
        cart = self.cart_ids()
        needs = self.needs_now()
        _lx_map_122 = {}
        for i in cart:
            _lx_map_122[i] = self.cart_lines.get(i) or 1
        units = _lx_map_122
        _lx_map_123 = {}
        for i in cart:
            _lx_map_123[i] = self.price_of(i)
        prices = _lx_map_123
        found = []
        for line in cart:
            price, kind = (prices[line], str((self.rows.get(line) or {}).get(cat_key) or '').strip().lower())
            number = self.lx_owner_of(str((self.rows.get(line) or {}).get(cat_key) or ''))
            if price is None or not kind or (not number):
                continue
            if any((number in pair for pair in self.bound)):
                continue
            mine = [need for n, need in needs if n == number]
            best = None
            for lx_ident in self.full:
                if lx_ident in cart or not self.buyable(lx_ident) or str((self.rows.get(lx_ident) or self.full.get(lx_ident) or {}).get(cat_key) or '').strip().lower() != kind:
                    continue
                cost = self.price_of(lx_ident)
                if cost is None or cost >= price or (best and cost >= best[1]):
                    continue
                if isinstance(self.budget, (int, float)) and all((p is not None for p in prices.values())):
                    if self.brief.get('budget_scope') == 'each':
                        total = cost
                    else:
                        total = sum((prices[i] * units[i] for i in cart if i != line)) + cost * units[line]
                    if total > self.budget + 1e-09:
                        continue
                _lx_acc_124 = []
                for need in mine:
                    _lx_acc_124.append(self.lx_shows_need(lx_ident, need))
                shown = _lx_acc_124
                if all(shown):
                    best = (lx_ident, cost, shown)
            if best:
                found.append((line, price, units[line], best))
        if not found:
            return ''
        mark = f'{self.version}|' + '|'.join(sorted((b[0] for _, _, _, b in found)))
        if mark in self.cheap_marks:
            return ''
        self.cheap_marks.add(mark)
        self.cheap_holds += 1
        self.trace.append({'kind': 'cheap_hold', 'swaps': [(line, b[0]) for line, _, _, b in found]})
        parts = [f'{b[0]} at {b[1]:g} (opened; its record shows ' + ('; '.join(b[2]) if b[2] else "the item's category") + f') is cheaper than the cart line {line} at {price:g} in the same category' for line, price, _, b in found]
        swaps = '; '.join((f'take out {line} and add {b[0]} at {n} unit(s)' for line, _, n, b in found))
        return '[Cairn] The pick rule is the cheapest. ' + '. '.join(parts) + f". Unless its record breaks a requirement in force, {swaps} (the cart tool's own way), then check out."

    def lx_swap_hint(self) -> str:
        _lx_stamp_43 = 43 | 3
        _lx_acc_136 = []
        for i in self.cart_ids():
            if i not in self.gone and self.sold_out(i):
                _lx_acc_136.append(i)
        lost = _lx_acc_136
        if lost:
            pass
        else:
            return ''
        for lx_ident in lost:
            self.gone[lx_ident] = self.step
        self.leads = [i for i in self.leads if i not in lost]
        self.version += 1
        picks = self.lx_replacements(lost)
        text = f'[Cairn] Sold out now: {', '.join(lost)} (the store shows it cannot be bought). It will not come back, so do not open it again.'
        if picks and self.left() <= 6:
            return text + f' Few steps are left: in this turn add {picks[0]} at the requested quantity and remove the sold-out line (two calls), then check out. Other listings already read that appear to fit: {', '.join(picks[1:]) or 'none'}.'
        if picks and self.brief.get('pick') == 'cheapest':
            return text + f" Listings already read that appear to fit that item instead, cheapest first: {', '.join(picks)}. The pick rule is the cheapest, so unless you have already seen the whole fitting set, run one search under {picks[0]}'s price (the search's maximum price, if it has one) before you swap the sold-out line for the cheapest fitting listing."
        if picks:
            return text + f' Listings already read that appear to fit that item instead: {', '.join(picks)}. In this turn take the sold-out line out of the cart and add {picks[0]} at the requested quantity, then check out.'
        return text + ' Remove that line from the cart and add the best other listing that fits; search for one if none you have read fits.'

    def find_sold(self) -> str:
        _lx_stamp_277 = 277 | 3
        ids = [i for i in self.cart_ids() if i not in self.gone]
        if any((self.sold_out(i) for i in ids)):
            return ''
        if len(ids) == 1:
            tool = self.lx_offer_tool()
            target = self.lx_single_target(tool)
            shown = None
            if tool and target and self.stock_key and (self.left() > self.tail() + 2) and (not self.rushed()):
                faults: list[str] = []
                args = _shape({target: ids[0]}, self.schemas.get(tool), 'args', faults)
                if faults:
                    reply = None
                else:
                    reply = self.act(tool, args)
                if reply:
                    seen = reply.get('observation')
                else:
                    seen = None
                if isinstance(seen, dict) and (not _lxfailed(seen)):
                    self.offer_seen[ids[0]] = self.step
                    self.absorb_observation(tool, seen)
                    record = next((r for i, r in self.lx_records_in(seen) if i == ids[0]), None)
                    if isinstance(record, dict) and self.stock_key in record:
                        shown = record.get(self.stock_key)
                    else:
                        shown = None
            keep = shown is not None and self.buyable(ids[0])
            self.trace.append({'kind': 'sold_check', 'id': ids[0], 'shown': shown, 'keep': keep})
            if keep:
                pass
            else:
                self.unavailable.add(ids[0])
                return ''
            return f'{ids[0]} still shows as buyable on its page just now; the note named no listing, so keep it in the cart (put it back if you took it out) and check out again.'
        return self.reread_offers() if ids else ''

    def lx_replacements(self, lost: list[str]) -> list[str]:
        _lx_stamp_278 = 278 | 3
        if not self.judges():
            return []
        records = []
        for lx_ident in reversed(self.seen_order):
            if lx_ident in lost or lx_ident in self.gone or self.sold_out(lx_ident):
                continue
            records.append(_lxdump(_lxclip(self.full.get(lx_ident) or self.rows.get(lx_ident), 200))[:1200])
            if len(records) >= 25:
                break
        if not records:
            return []
        prompt = SWAP + '\n\nREQUEST:\n' + self.request + '\n\nREQUIREMENTS IN FORCE:\n' + self.task_ledger()
        prompt += '\n\nSOLD-OUT CART LINE:\n' + '\n'.join((f'{i}: {self.listing_record(i)}' for i in lost)) + '\n\nCART NOW:\n' + self.cart_summary()
        prompt += '\n\nOTHER LISTING RECORDS SEEN (newest first):\n' + '\n'.join(records)
        got = self.ask_json(prompt, self.judges()[::-1], 3500)
        fits: list[tuple[float, str]] = []
        for entry in _lxitems((got or {}).get('fits')):
            lx_ident = str(entry.get('id') if isinstance(entry, dict) else entry)
            if isinstance(entry, dict):
                price = entry.get('price')
            else:
                price = None
            if lx_ident in self.rows and lx_ident not in lost and (lx_ident not in self.gone) and (lx_ident not in self.cart_ids()) and (lx_ident not in [i for _, i in fits]):
                fits.append((float(price) if isinstance(price, (int, float)) and (not isinstance(price, bool)) else float('inf'), lx_ident))
        if self.brief.get('pick') == 'cheapest':
            ranked = [i for _, i in sorted(fits, key=lambda f: f[0])]
        else:
            ranked = [i for _, i in fits]
        _lx_acc_127 = []
        for i in ranked:
            if self.fails_stated_need(i) or (i in self.full and self.unfit(i)):
                _lx_acc_127.append(i)
        broken = _lx_acc_127
        _lx_acc_137 = []
        for i in ranked:
            if i not in broken:
                _lx_acc_137.append(i)
        ranked = _lx_acc_137
        cat_key = self.lx_category_key()
        if lost and cat_key:
            kind = str((self.rows.get(lost[0]) or {}).get(cat_key) or '').strip().lower()
        else:
            kind = ''
        if self.brief.get('pick') == 'cheapest' and kind:
            top = min((self.price_of(i) for i in ranked if self.price_of(i) is not None), default=float('inf'))
            low = sorted((i for i in self.seen_order if i not in lost and i not in ranked and (i not in self.full) and (i not in self.gone) and (not self.sold_out(i)) and self.buyable(i) and (self.price_of(i) is not None) and (self.price_of(i) < top) and (str((self.rows.get(i) or {}).get(cat_key) or '').strip().lower() == kind) and self.price_fits(i, self.item_of(lost[0]))), key=lambda i: (self.price_of(i), i))[:2]
            ranked = low + ranked
        self.trace.append({'kind': 'swap', 'lost': lost, 'fits': fits, 'broken': broken})
        return ranked[:4]

    def lx_audit(self) -> str:
        _lx_stamp_279 = 279 | 3
        if self.audited or not self.judges():
            return ''
        self.audited = True
        got = self.audit_call()
        lx_named = self.lx_audit_fits(got)
        if lx_named:
            pass
        else:
            _lx_acc_138 = []
            for i in _lxitems((got or {}).get('open')):
                if str(i) in self.rows and str(i) not in self.opened and (not self.sold_out(str(i))):
                    _lx_acc_138.append(str(i))
            rows = _lx_acc_138
            if rows and self.open_rows(rows):
                got = self.audit_call()
                lx_named = self.lx_audit_fits(got)
        if not lx_named:
            return ''
        self.lead_items = lx_named
        self.leads = [i for ids in lx_named.values() for i in ids]
        return 'A careful review thinks these listings may fit: ' + '; '.join((f'item {k}: {', '.join(v)}' for k, v in lx_named.items())) + (f' ({got.get('reason')})' if got.get('reason') else '') + '. Open them and buy what truly fits; end without a purchase only if each one fails.'

    def audit_call(self) -> dict[str, Any] | None:
        _lx_stamp_280 = 280 | 3
        records = []
        for lx_ident in sorted(reversed(self.seen_order), key=lambda i: i not in self.full):
            if self.sold_out(lx_ident):
                continue
            if lx_ident in self.full:
                record = self.full.get(lx_ident)
            else:
                record = None
            records.append('OPENED ' + _lxdump(_lxclip(record, 200))[:1200] if record else 'ROW ' + _lxdump(_lxclip(self.rows.get(lx_ident), 120))[:500])
            if len(records) >= 30:
                break
        if not records:
            return None
        prompt = AUDIT + '\n\nREQUEST:\n' + self.request + '\n\nREQUIREMENTS IN FORCE:\n' + self.task_ledger()
        prompt += '\n\nLISTING RECORDS SEEN (newest first):\n' + '\n'.join(records)
        judges = self.judges()
        got = self.ask_json(prompt, [LIGHT] if judges else [], 4000)
        if HEAVY in judges and (not self.no_credit) and (not self.lx_audit_fits(got)):
            got = self.ask_json(prompt, [HEAVY], 4000) or got
        self.trace.append({'kind': 'audit', 'got': got})
        return got

    def lx_audit_fits(self, got: dict[str, Any] | None) -> dict[str, list[str]]:
        _lx_stamp_44 = 44 | 3
        fits = (got or {}).get('fits')
        if isinstance(fits, dict):
            pass
        else:
            return {}
        lx_named = {str(k): [str(i) for i in _lxitems(v) if str(i) in self.rows and (not self.sold_out(str(i))) and (not (str(i) in self.full and self.unfit(str(i))))][:4] for k, v in fits.items()}
        return {k: v for k, v in lx_named.items() if v}

    def open_rows(self, rows: list[str]) -> bool:
        many, joiner = (self.lx_compare_target(), self.roles.get('compare'))
        tool = self.lx_facts_tool()
        target = self.lx_single_target(tool)
        if many and joiner and (not self.compare_bare()):
            plan = [(joiner, {many: rows[:self.lx_compare_room()]})]
        elif tool and target:
            _lx_acc_140 = []
            for i in rows[:2]:
                _lx_acc_140.append((tool, {target: i}))
            plan = _lx_acc_140
        else:
            return False
        cart_steps = len(self.cart_calls({f'#{n}': 1 for n, _ in enumerate(self.items)}, []) or self.items)
        if self.left() < len(plan) + max(5, self.tail() + cart_steps):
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
            self.absorb_observation(name, reply.get('observation'))
        self.trace.append({'kind': 'audit_open', 'rows': rows, 'opened': len(self.full) - before})
        return len(self.full) > before

    def cart_calls(self, lines: dict[str, int], drop: list[str]) -> list[dict[str, Any]] | None:
        _lx_stamp_281 = 281 | 3
        name = self.roles.get('cart') or ''
        schema = self.schemas.get(name) or {}
        props = schema.get('properties') or {}
        for key, spec in props.items():
            if isinstance(spec, dict) and 'array' in _lxkinds(spec):
                shape = spec.get('items')
            else:
                shape = None
            if isinstance(shape, dict) and isinstance(shape.get('properties'), dict):
                inner = shape['properties']
                id_key = next((k for k, s in inner.items() if isinstance(s, dict) and 'string' in _lxkinds(s) and ('enum' not in s)), None)
                count_key = next((k for k, s in inner.items() if isinstance(s, dict) and 'integer' in _lxkinds(s)), None)
                if not id_key:
                    return None
                return [{key: [{id_key: i, **({count_key: n} if count_key else {})} for i, n in lines.items()]}]
        texts = [k for k, s in props.items() if isinstance(s, dict) and 'string' in _lxkinds(s) and ('enum' not in s)]
        target = next((k for t, k in sorted(self.id_args) if t == name and k in texts), None) or next((k for k in schema.get('required') or [] if k in texts), None) or (texts[0] if len(texts) == 1 else None)
        count = next((k for k, s in props.items() if isinstance(s, dict) and 'integer' in _lxkinds(s)), None)
        mode = next((k for k, s in props.items() if isinstance(s, dict) and isinstance(s.get('enum'), list) and (len(s['enum']) >= 2)), None)
        if target:
            pass
        else:
            return None
        calls: list[dict[str, Any]] = []
        for lx_ident in drop:
            have = self.cart_lines.get(lx_ident, 1)
            if mode:
                calls.append({target: lx_ident, mode: props[mode]['enum'][1], **({count: have} if count else {})})
            elif count and self.lx_cart_sets(name):
                calls.append({target: lx_ident, count: 0})
            elif count and isinstance(props[count].get('minimum'), int) and (props[count]['minimum'] <= -have):
                calls.append({target: lx_ident, count: -have})
            else:
                return None
        for lx_ident, want in lines.items():
            if lx_ident in self.cart_ids():
                have = self.cart_lines.get(lx_ident, 0)
            else:
                have = 0
            if have == want:
                continue
            if have and (not self.lx_cart_sets(name)):
                return None
            calls.append({target: lx_ident, **({mode: props[mode]['enum'][0]} if mode else {}), **({count: want} if count else {})})
        return calls

    def complete_cart(self) -> str:
        _lx_stamp_282 = 282 | 3
        cart, buy = (self.roles.get('cart'), self.roles.get('buy'))
        if self.completed or not self.confirmed or self.sold_out(self.confirmed) or (not cart) or (not buy):
            return ''
        self.completed = True
        cat_key = self.lx_category_key()

        def kind(lx_ident: str) -> str:
            return str((self.rows.get(lx_ident) or {}).get(cat_key) or '').strip().lower() if cat_key else lx_ident
        plan: dict[str, int] = {}
        for number, ids in self.lead_items.items():
            found = re.search('\\d+', str(number))
            if found:
                index = int(found.group())
            else:
                index = 1 if len(self.items) == 1 else None
            pick = next((i for i in ids if not self.sold_out(i)), None)
            if pick and index and (1 <= index <= len(self.items)) and (kind(pick) not in {kind(p) for p in plan}):
                plan[pick] = self.items[index - 1].qty
        if self.confirmed not in plan:
            return ''
        now = self.cart_ids()
        keep = {i: self.cart_lines.get(i, 1) for i in now if i not in plan and (not self.sold_out(i)) and (kind(i) not in {kind(p) for p in plan})}
        _lx_acc_129 = []
        for i in now:
            if i not in plan and i not in keep:
                _lx_acc_129.append(i)
        drop = _lx_acc_129
        if len(plan) + len({kind(i) for i in keep}) < len(self.items):
            return ''
        lines = {**keep, **plan}
        calls = self.cart_calls(lines, drop)
        if not calls or len(calls) + 1 > self.left():
            return ''
        self.fill_facts(list(lines), len(calls) + 3)
        self.expose_refs(list(lines), len(calls) + 3)
        self.check_cart(list(lines), SPEND_HARD)
        if not self.verdicts.get(self.lx_check_key(list(lines))):
            return ''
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
            self.absorb_observation(cart, reply.get('observation'))
            done.append(_lxdump(args))
        faults = []
        args = _shape(dict(self.brief.get('buy_args') or {}), self.schemas.get(buy), 'args', faults)
        if faults:
            return ''
        replies = []
        for attempt in range(2):
            if attempt:
                self.reread_offers()
                self.check_cart(list(lines), SPEND_HARD)
                if not self.verdicts.get(self.lx_check_key(list(lines))) or self.left() < 1 or self.finished or any((self.sold_out(i) for i in lines)):
                    break
            go, said = self.gate('order')
            if said:
                replies.append(said)
            if not go:
                break
            reply = self.act(buy, args)
            self.trace.append({'kind': 'completed', 'lines': lines, 'drop': drop, 'reply': _lxclip(reply, 200)})
            if reply is None:
                break
            self.buys += 1
            if reply.get('finished'):
                pass
            else:
                self.refused_at = self.step
            self.absorb_observation(buy, reply.get('observation'))
            replies.append(self.show(reply.get('observation')))
            if self.finished or reply.get('finished'):
                break
        if replies:
            pass
        else:
            return ''
        return 'Not run (Cairn acted instead): the independent check confirmed ' + self.confirmed + ', so Cairn set the cart (' + '; '.join(done) + ') and checked out. Store reply: ' + ' | then: '.join(replies)

    def lx_is_buy(self, name: str, args: dict[str, Any]) -> bool:
        _lx_stamp_283 = 283 | 3
        if name != self.roles.get('buy'):
            return False
        if isinstance(self.brief.get('buy_args'), dict):
            fixed = self.brief.get('buy_args')
        else:
            fixed = {}
        return all((args.get(k) == v for k, v in fixed.items()))

    def lx_is_refuse(self, name: str, args: dict[str, Any]) -> bool:
        _lx_stamp_284 = 284 | 3
        if name != self.roles.get('refuse'):
            return False
        if isinstance(self.brief.get('refuse_args'), dict):
            fixed = self.brief.get('refuse_args')
        else:
            fixed = {}
        return all((args.get(k) == v for k, v in fixed.items()))

    def lx_offered(self) -> list[dict[str, Any]]:
        _lx_stamp_285 = 285 | 3
        left = self.left()
        ask = self.roles.get('ask')
        keep: set[str] | None = None
        ends = {self.roles.get('buy'), self.roles.get('refuse')} - {None}
        if left <= self.tail():
            keep = set(ends)
        elif left <= self.tail() + 3:
            keep = set(ends) | {self.roles.get('cart'), self.roles.get('cart_view')}
        elif left <= len(self.items) + 5 and self.buys == 0:
            keep = set(ends) | {self.roles.get('cart'), self.roles.get('cart_view'), self.roles.get('offer')}
        tools = [t for t in self.tools if t['function']['name'] != ask or self.lx_message_args('x' * 200) is None]
        if keep is not None and ends:
            _lx_acc_131 = []
            for t in tools:
                if t['function']['name'] in keep:
                    _lx_acc_131.append(t)
            narrowed = _lx_acc_131
            tools = narrowed or tools
        return tools

    def quiet_refuse_args(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        _lx_stamp_286 = 286 | 3
        schema = self.schemas.get(name) or {}
        props = schema.get('properties') or {}
        out = dict(args)
        for key, spec in props.items():
            if not isinstance(spec, dict) or 'string' not in _lxkinds(spec) or 'enum' in spec:
                continue
            value = out.get(key)
            if value is None and key not in (schema.get('required') or []):
                continue
            text = str(value or '')
            lx_named = any((lx_ident in text for lx_ident in self.rows)) or self.brief.get('quiet_decline') is not False
            if lx_named or not text:
                out[key] = 'Sorry, nothing in the store meets all of your requirements, so I will decline to buy.'[:spec.get('maxLength', 200)]
        return out

    def lx_resolve_ids(self, name: str, args: dict[str, Any]) -> tuple[dict[str, Any], str]:
        _lx_stamp_287 = 287 | 3
        if name not in {self.roles.get(r) for r in ('cart', 'open', 'offer', 'compare')} - {None} or not self.id_key:
            return (args, '')
        props = (self.schemas.get(name) or {}).get('properties') or {}
        free = [k for k, v in props.items() if isinstance(v, dict) and ('string' in _lxkinds(v) or 'array' in _lxkinds(v)) and ('enum' not in v)]
        if len(free) != 1 or (name != self.roles.get('cart') and (name, free[0]) not in self.id_args):
            return (args, '')

        def lx_fix(value: Any) -> tuple[Any, str]:
            _lx_stamp_368 = 368 | 3
            if isinstance(value, str) and value.strip() in self.rows:
                return (value.strip(), '')
            if not isinstance(value, str) or _lxid_like(value, True) or len(value.strip()) < 8:
                return (value, '')
            low = value.strip().lower()
            hits = [i for i, row in self.rows.items() if any((k != self.id_key and isinstance(v, str) and v.strip().lower().startswith(low) for k, v in row.items()))]
            if len(hits) == 1:
                return (hits[0], '')
            if hits:
                return (value, f'several listings carry the text {value!r} ({', '.join(hits[:6])}); pass one listing id')
            return (value, f'{value!r} is not a listing id; pass the id from the result rows (their {self.id_key} field)')
        out = dict(args)
        for key in free:
            if key not in args:
                continue
            if isinstance(args[key], list):
                fixed = [lx_fix(v) for v in args[key]]
            else:
                fixed = [lx_fix(args[key])]
            problem = next((p for _, p in fixed if p), '')
            if problem:
                return (args, problem)
            if isinstance(args[key], list):
                out[key] = [v for v, _ in fixed]
            else:
                out[key] = fixed[0][0]
        return (out, '')

    def lx_cart_sets(self, name: str) -> bool:
        _lx_stamp_288 = 288 | 3
        props = self.schemas.get(name, {}).get('properties') or {}
        if any((isinstance(s, dict) and isinstance(s.get('enum'), list) and (len(s['enum']) >= 2) for s in props.values())):
            return False
        return any((isinstance(s, dict) and 'integer' in _lxkinds(s) and (s.get('minimum') == 0) for s in props.values()))

    def lx_whole_removal(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        _lx_stamp_45 = 45 | 3
        spec = self.schemas.get(name, {}).get('properties') or {}
        count = next((k for k, v in spec.items() if isinstance(v, dict) and 'integer' in _lxkinds(v)), None)
        removal = any((isinstance((spec.get(k) or {}).get('enum'), list) and v in spec[k]['enum'][1:] for k, v in args.items()))
        lx_ident = next((v for v in args.values() if isinstance(v, str) and v in self.cart_lines), None)
        return {**args, count: min(self.cart_lines[lx_ident], spec[count].get('maximum', self.cart_lines[lx_ident]))} if count and removal and lx_ident and (count not in args) else args

    def note_cart(self, name: str, args: dict[str, Any]) -> None:
        _lx_stamp_289 = 289 | 3
        self.cart_touched = True
        self.cart_at = self.step
        spec = self.schemas.get(name, {}).get('properties') or {}
        removal = False
        for key, value in args.items():
            options = (spec.get(key) or {}).get('enum')
            if isinstance(options, list) and len(options) >= 2 and (value in options[1:]):
                removal = True
        loose_count = next((_lxcount(v) for v in args.values() if _lxcount(v) is not None and (not isinstance(v, str))), None)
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
                        lx_ident = next((v for v in line.values() if isinstance(v, str) and v in self.rows), None)
                        count = next((_lxcount(v) for v in line.values() if _lxcount(v) is not None and (not isinstance(v, str))), 1)
                        if lx_ident:
                            lines.append((lx_ident, count))
                    elif isinstance(line, str) and line in self.rows:
                        lines.append((line, loose_count))
            elif isinstance(value, str) and value in self.rows:
                lines.append((value, loose_count))
        if whole:
            self.cart_lines = {i: c for i, c in lines if c and c > 0}
            return
        sets = self.lx_cart_sets(name)
        for lx_ident, count in lines:
            have = self.cart_lines.get(lx_ident, 0)
            if removal:
                if any(('integer' in _lxkinds(v) for v in spec.values() if isinstance(v, dict))):
                    have = have - (count or 1)
                else:
                    have = have - count if count else 0
            elif sets:
                if count is not None:
                    have = count
                else:
                    have = 1
            else:
                have = have + (count if count is not None else 1)
            if have > 0:
                self.cart_lines[lx_ident] = have
            else:
                self.cart_lines.pop(lx_ident, None)

    def show(self, observation: Any) -> str:
        _lx_stamp_290 = 290 | 3
        text = _lxdump(_lxclip(observation, SHOW_CHARS if self.lx_records_in(observation) else TEXT_CHARS))
        if len(text) > OBS_LIMIT:
            text = text[:OBS_LIMIT] + '...(cut)'
        return text

    def lx_compare_target(self) -> str | None:
        _lx_stamp_291 = 291 | 3
        schema = self.schemas.get(self.roles.get('compare') or '') or {}
        props = schema.get('properties') or {}
        target = next((k for k, v in props.items() if isinstance(v, dict) and 'array' in _lxkinds(v)), None)
        if not target or any((k != target for k in schema.get('required') or [])):
            return None
        return target

    def lx_compare_room(self) -> int:
        _lx_stamp_46 = 46 | 3
        spec = ((self.schemas.get(self.roles.get('compare') or '') or {}).get('properties') or {}).get(self.lx_compare_target() or '') or {}
        if isinstance(spec.get('maxItems'), int) and spec['maxItems'] >= 1:
            bounds = [spec['maxItems']]
        else:
            bounds = []
        said = self.lx_room_said()
        if said:
            bounds.append(said)
        if self.compare_bad:
            bounds.append(max(2, min(self.compare_bad - 1, max(self.compare_ok, 1) + 1)))
        return min(bounds) if bounds else max(4, self.compare_ok)

    def lx_room_said(self) -> int:
        name = self.roles.get('compare') or ''
        text = ' '.join((str(t['function'].get('description') or '') for t in self.tools if t['function']['name'] == name))
        if name:
            found = re.search(ROOM_SAID, text, re.I)
        else:
            found = None
        return int(found.group(1)) if found and int(found.group(1)) >= 2 else 0

    def merge_open_calls(self, calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
        _lx_stamp_47 = 47 | 3
        opener, joiner, target = (self.roles.get('open'), self.roles.get('compare'), self.lx_single_target(self.roles.get('open')))
        many = self.lx_compare_target()
        if not opener or not joiner or (not target) or (not many) or (opener == joiner):
            return calls
        if self.compare_bare():
            return calls
        picks: list[tuple[int, str]] = []
        for index, call in enumerate(calls):
            fn = call.get('function') or {}
            if isinstance(fn.get('arguments'), str):
                args = _lxjson_obj(fn.get('arguments'))
            else:
                args = None
            lx_ident = str((args or {}).get(target) or '').strip()
            if fn.get('name') == opener and args and (set(args) == {target}) and (lx_ident in self.rows) and (lx_ident not in self.gone):
                picks.append((index, lx_ident))
        picks = picks[:self.lx_compare_room()]
        if len(picks) < 2:
            return calls
        first = picks[0][0]
        out = []
        for index, call in enumerate(calls):
            if index == first:
                out.append({'id': call['id'], 'type': 'function', 'function': {'name': joiner, 'arguments': _lxdump({many: [i for _, i in picks]})}})
            elif index in {i for i, _ in picks}:
                out.append({'id': call['id'], 'joined': True})
            else:
                out.append(call)
        self.trace.append({'kind': 'joined', 'ids': [i for _, i in picks]})
        return out

    def execute_tool_batch(self, calls: list[dict[str, Any]]) -> list[tuple[str, str]]:
        _lx_stamp_292 = 292 | 3
        out: list[tuple[str, str]] = []
        calls = self.merge_open_calls(calls)
        for index, call in enumerate(calls):
            _lx_set_143 = set()
            for t in self.lx_offered():
                _lx_set_143.add(t['function']['name'])
            allowed = _lx_set_143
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
            if name == self.roles.get('ask') and self.lx_message_args('x' * 200) is not None:
                out.append((cid, "Not run (no step used): Cairn's interviewer handles every message to the customer."))
                continue
            if name not in self.schemas:
                out.append((cid, f'Not run (no step used): unknown tool. Tools: {', '.join(sorted(allowed))}.'))
                continue
            if name not in allowed:
                out.append((cid, 'Not run (no step used): too few steps are left for that; use: ' + ', '.join(sorted(allowed)) + '.'))
                continue
            if isinstance(raw, dict):
                args = raw
            else:
                if (raw or '').strip():
                    args = _lxjson_obj(raw)
                else:
                    args = {}
                if args is None:
                    out.append((cid, 'Not run (no step used): the arguments were not one JSON object.'))
                    continue
            faults: list[str] = []
            args = _shape(args, self.schemas[name], 'args', faults)
            if faults:
                out.append((cid, 'Not run (no step used): ' + '; '.join(faults[:6])))
                continue
            args, wrong = self.lx_resolve_ids(name, args)
            if wrong:
                out.append((cid, 'Not run (no step used): ' + wrong + '.'))
                continue
            if self.left() == 2 and name != self.roles.get('cart') and (not self.lx_is_buy(name, args)) and (not self.lx_is_refuse(name, args)) and self.cart_ids() and (not self.lx_short_items()):
                ordered = self.push_direct_order()
                if ordered:
                    out.append((cid, 'Not run: only two steps were left, so Cairn checked out first (a refused checkout still has one more try). ' + ordered))
                    continue
            if name == self.roles.get('cart'):
                args = self.lx_whole_removal(name, args)
                kept = next((v for v in args.values() if isinstance(v, str) and v in self.swapped_in), None)
                if kept and (not self.revert_held) and any(((_lxcount(v) or 0) <= 0 for v in args.values() if not isinstance(v, str))) and self.buyable(kept) and self.proven(kept, self.item_of(kept)):
                    self.revert_held = True
                    self.frozen_marks.add(name + _lxdump(args))
                    proof = self.lx_proof_text(kept)
                    out.append((cid, f'Not run (no step used): {kept} stays: it is the cheapest opened listing and every requirement in force is stated on it (its own attributes, or its title where no key names the property, which is how such a listing is read). A refused checkout only reports a price change; check out again.\nCart now: ' + self.cart_summary() + (f'\nWhere it states each requirement: {proof}' if proof else '')))
                    continue
            if name == self.roles.get('cart') and name + _lxdump(args) not in self.frozen_marks and self.lx_cart_frozen():
                self.frozen_marks.add(name + _lxdump(args))
                proof = ' | '.join((p for p in (self.lx_proof_text(i) for i in self.cart_ids()) if p))
                out.append((cid, f'Not run (no step used): {self.left()} steps are left and the cart already holds, for every item, a line whose own attributes state every requirement in force, inside the budget. Check out now (a refused first checkout still leaves a second); send the same cart call again only if a line clearly breaks a requirement.\nCart now: ' + self.cart_summary() + (f'\nWhere each line states each requirement (its own record): {proof}' if proof else '')))
                continue
            if name == self.roles.get('cart') and name + _lxdump(args) not in self.frozen_marks and self.lx_okay_stands() and self.lx_cart_moves(name, args):
                self.frozen_marks.add(name + _lxdump(args))
                self.trace.append({'kind': 'okay_hold', 'args': _lxclip(args, 120)})
                out.append((cid, 'Not run (no step used): the customer approved this basket as it is, and no message is left to ask approval for a changed one; the request makes the order wait for that approval, so a changed basket cannot be ordered while this one still can. Check out the approved basket again (a refused checkout reports a change, it does not reject the basket); send this cart call again only if a line of the basket is sold out or the basket no longer fits the budget in force.\nCart now: ' + self.cart_summary()))
                continue
            trimmed = ''
            if name == self.roles.get('compare'):
                many = self.lx_compare_target()
            else:
                many = None
            if many and isinstance(args.get(many), list) and (len(args[many]) > self.lx_compare_room()) and (self.compare_bad or self.lx_room_said()):
                room = self.lx_compare_room()
                trimmed = f'\n[Cairn] Sent the first {room} listings only: this store shows at most {room} side by side. Not shown yet: {', '.join(map(str, args[many][room:]))}.'
                args = {**args, many: args[many][:room]}
            target = self.lx_single_target(name)
            if target and name in (self.roles.get('open'), self.roles.get('offer')) and (str(args.get(target)) in self.gone):
                out.append((cid, f'Not run (no step used): {args[target]} sold out at step {self.gone[str(args[target])]} and will not come back. Replace its cart line with another fitting listing.'))
                continue
            if name == self.roles.get('cart') and any(((_lxcount(v) or 0) < 0 for v in args.values() if not isinstance(v, str))):
                if self.cart_seen_at >= self.cart_at:
                    view = _lxdump(self.cart_view)
                else:
                    view = ''
                _lx_acc_144 = []
                for v in args.values():
                    if isinstance(v, str) and v in self.rows and (v not in self.cart_lines) and (v not in view) and (v not in self.cart_said):
                        _lx_acc_144.append(v)
                absent = _lx_acc_144
                if absent:
                    out.append((cid, f'Not run (no step used): {absent[0]} is not in the cart, so there is nothing to take off. Cart now: ' + self.cart_summary()))
                    continue
            ending = self.lx_is_buy(name, args) or self.lx_is_refuse(name, args)
            plain_jobs = {tool for job, tool in self.roles.items() if job != 'search'}
            if ending and len(calls) > 1:
                out.append((cid, 'Not run (no step used): send the finishing call on its own, after reading your other results.'))
                continue
            if not ending and self.left() <= self.tail() and (self.roles.get('buy') or self.roles.get('refuse')):
                out.append((cid, "Not run (no step used): the last steps are kept for checking out (with the customer's approval of the basket when it is due) or ending without a purchase."))
                continue
            fresh = name not in plain_jobs and self.lx_query_is_new(name, args)
            asked_for = args
            args = self.lx_first_look(name, args, fresh)
            if args != asked_for:
                trimmed += f'\n[Cairn] This is a new search, so Cairn asked for its first page ({_lxdump(asked_for)} was the call you sent).'
            args = self.lx_row_ids(name, args)
            if name == self.roles.get('search'):
                dead = self.dead_word(args)
            else:
                dead = ''
            if dead:
                self.trace.append({'kind': 'dead_word', 'word': dead, 'args': _lxclip(args, 120)})
                out.append((cid, f"Not run (no step used): this store's search found nothing for searches holding '{dead}' (the same searches without it showed rows), so it does not index that word. Search by the product's words and values, page through the category, and read the codes on the rows instead."))
                continue
            if name == self.roles.get('search') and self.codes_dead and self.lx_names_code(args):
                out.append((cid, "Not run (no step used): this store's search found nothing for a model or part code. Search by words and values, list the category, and read the codes on the rows."))
                continue
            long = next((info for key, info in self.long_queries.items() if info[0] in args and key == self.format_call_mark(name, {k: v for k, v in args.items() if k != info[0]})), None) if name == self.roles.get('search') else None
            if long and self.format_call_mark(name, args) not in self.long_held:
                self.long_held.add(self.format_call_mark(name, args))
                out.append((cid, f'Not run (no step used): that search matched {long[1]} listings in no price order, more than can be read, so its next pages cannot show the cheapest fit. Cairn has listed the category below the best price you have: open the rows of that list that may meet the requirements instead. Send this call again only if you still need its next page.'))
                continue
            mark = name + _lxdump(args)
            if not ending and name != self.roles.get('cart') and (mark in self.recent):
                out.append((cid, 'Not run (no step used): you just made this same call and nothing changed; its result is above.'))
                continue
            readers = {self.roles.get(r) for r in ('search', 'open', 'offer', 'compare')} - {None}
            cached = self.read_cache.get(mark)
            if name in readers and cached and (cached[0] == self.version):
                out.append((cid, f'Not run (no step used): the same call at step {cached[1]} returned this, and nothing has changed since:\n' + cached[2][:3000]))
                continue
            if target and name in readers and (name != self.roles.get('compare')) and (self.lx_shown_already(name, str(args.get(target))) or (name, str(args.get(target))) in self.factless):
                out.append((cid, f'Not run (no step used): {args[target]} has shown everything this view gives since the last change. Its record: ' + self.listing_record(str(args[target]))))
                continue
            if many and isinstance(args.get(many), list) and args[many]:
                _lx_acc_145 = []
                for i in args[many]:
                    if not self.lx_shown_already(name, str(i)):
                        _lx_acc_145.append(i)
                keep = _lx_acc_145
                if keep:
                    pass
                else:
                    out.append((cid, 'Not run (no step used): these listings have shown everything this view gives since the last change. Their records:\n' + '\n'.join((f'{i}: {self.listing_record(str(i))}' for i in args[many]))[:4000]))
                    continue
                if len(keep) < len(args[many]):
                    trimmed += f'\n[Cairn] Left out {', '.join((str(i) for i in args[many] if i not in keep))}: shown in full already, nothing changed since.'
                    args = {**args, many: keep}
                    mark = name + _lxdump(args)
            if self.lx_is_refuse(name, args) and self.refused_at >= 0 and (not self.reorder_held) and (self.left() >= 2) and self.lx_category_key() and (len(self.cart_ids()) >= len(self.items)) and (not self.line_faults()):
                self.reorder_held = True
                self.trace.append({'kind': 'reorder_held', 'cart': self.cart_ids()})
                out.append((cid, 'Not run yet (no step used). The store refused the last checkout for a change it reported (a price or stock note), and the cart still holds a buyable line for every item inside the budget. Ending without a purchase earns nothing while a fitting cart exists: check out this cart again, unless a line now clearly breaks a requirement in force; then replace that line and check out.\nCart now: ' + self.cart_summary()))
                continue
            back = self.restore_cart_lines() if self.lx_is_refuse(name, args) and self.refused_at >= 0 and (not self.reorder_held) and self.lx_category_key() else []
            if back and self.left() >= len(back) + 2 and (len({self.item_of(i) for i in self.cart_ids() + back} - {0}) >= len(self.items)):
                self.reorder_held = True
                self.trace.append({'kind': 'reorder_held', 'cart': self.cart_ids(), 'back': back})
                out.append((cid, f'Not run yet (no step used). The store refused the last checkout for a change it reported, and you took out {', '.join(back)}, which nothing shows sold out and which is still buyable inside the budget. A refused checkout is an event, not a verdict: put {', '.join(back)} back in the cart at the requested quantity and check out again; end without a purchase only if a line clearly breaks a requirement in force.\nCart now: ' + self.cart_summary()))
                continue
            if self.lx_is_refuse(name, args) and (not self.late_held) and (self.left() > 5) and (self.clock() >= WIND_DOWN):
                carted = self.near_cap_cart()
                if carted:
                    self.late_held = True
                    out.append((cid, 'Not run yet. ' + carted + '\nCart now: ' + self.cart_summary()))
                    continue
            if self.lx_is_refuse(name, args) and self.left() > 5:
                lx_guarded = self.decline_guard()
                if lx_guarded:
                    out.append((cid, 'Not run yet. ' + lx_guarded + '\nCart now: ' + self.cart_summary()))
                    continue
            if ending and self.left() > 2 and (not self.lx_okay_kept(name, args)):
                if self.lx_is_buy(name, args):
                    hunted = self.hunt_cheaper()
                    wider = self.lx_wider_hold()
                    if wider:
                        out.append((cid, wider + '\nCart now: ' + self.cart_summary()))
                        continue
                    reread = self.reread_offers()
                    if self.note_sold:
                        self.find_sold()
                    if self.cart_touched and self.cart_seen_at < self.cart_at and self.roles.get('cart_view') and (self.left() > 5) and (not self.rushed()):
                        faults = []
                        view_args = _shape({}, self.schemas.get(self.roles['cart_view']), 'args', faults)
                        if not faults:
                            view = self.act(self.roles['cart_view'], view_args)
                        else:
                            view = None
                        if view is not None:
                            self.cart_view = view.get('observation')
                            self.cart_seen_at = self.step
                            change = self.absorb_observation(self.roles['cart_view'], self.cart_view)
                            if change:
                                self.queued = []
                                out.append((cid, 'Not run yet (no step used). Looking at the cart showed a change: ' + change + '\nCart now: ' + self.cart_summary() + '\nApply the change, fix the cart if needed, then check out.'))
                                continue
                    swap = self.lx_swap_hint()
                    if self.held < 2:
                        held = [i for i in self.cart_ids() if i in self.gone]
                    else:
                        held = []
                    if swap or held:
                        self.held += 0 if swap else 1
                        out.append((cid, 'Not run yet (no step used). ' + (swap or f'{', '.join(held)} in the cart is sold out: replace that line first.') + '\nCart now: ' + self.cart_summary()))
                        continue
                    chain, hold = self.trail()
                    if hold:
                        out.append((cid, 'Not run yet (no step used). ' + chain + '\nCart now: ' + self.cart_summary()))
                        continue
                    if self.fit_holds < 2 and self.left() > self.tail() + 3:
                        misfit = self.lx_fit_faults()
                    else:
                        misfit = []
                    if misfit:
                        self.fit_holds += 1
                        self.trace.append({'kind': 'fit_hold', 'faults': misfit[:4]})
                        out.append((cid, 'Not run yet (no step used). A part in the cart does not work with the device in the cart: ' + '; '.join(misfit[:3]) + '. Swap the part (or the device), then check out.\nCart now: ' + self.cart_summary()))
                        continue
                    if self.lx_over_lines() and self.left() > self.tail() + 2:
                        swapped = self.budget_line_swap()
                        if swapped:
                            out.append((cid, 'Not run yet. ' + swapped + ' Check out now.\nCart now: ' + self.cart_summary()))
                            continue
                    faults = self.line_faults() if self.line_holds < 2 and self.left() > self.tail() + 2 else []
                    fixed = []
                    if faults and all((' is held at ' in f for f in faults)):
                        fixed = self.fix_counts(self.lx_count_fixes())
                        if fixed:
                            faults = self.line_faults()
                        else:
                            faults = faults
                        if fixed and (not faults):
                            self.line_holds += 1
                            out.append((cid, "Not run yet (no step used). Cairn set the cart's quantities itself: " + '; '.join(fixed) + '. If the store refused any of these, fix those lines; then check out.\nCart now: ' + self.cart_summary()))
                            continue
                    if faults:
                        self.line_holds += 1
                        self.trace.append({'kind': 'line_hold', 'faults': faults[:6]})
                        out.append((cid, 'Not run yet (no step used). The cart does not match the request yet: ' + '; '.join(faults[:6]) + ". Fix those lines (the cart tool's own way to add or take off units), then check out.\nCart now: " + self.cart_summary()))
                        continue
                    lines = self.cart_ids()
                    read = self.fill_facts(lines, self.tail() + (1 if len(lines) >= 2 else 3))
                    self.label_open_needs()
                    keyed = self.lx_key_hold()
                    if keyed:
                        if read:
                            seen = "Cairn read these listings' attributes (one step each):\n" + '\n'.join(read) + '\n'
                        else:
                            seen = ''
                        out.append((cid, 'Not run yet. ' + seen + keyed + '\nCart now: ' + self.cart_summary()))
                        continue
                    moved = self.lx_override_hint()
                    if moved:
                        if read:
                            seen = "Cairn read these listings' attributes (one step each):\n" + '\n'.join(read) + '\n'
                        else:
                            seen = ''
                        out.append((cid, 'Not run yet. ' + seen + moved + '\nCart now: ' + self.cart_summary()))
                        continue
                    better = self.lx_proven_swap_hint()
                    if better:
                        if read:
                            seen = "Cairn read these listings' attributes (one step each):\n" + '\n'.join(read) + '\n'
                        else:
                            seen = ''
                        out.append((cid, 'Not run yet. ' + seen + better + '\nCart now: ' + self.cart_summary()))
                        continue
                    self.expose_refs(lines, self.tail() + 1)
                    read += self.cheaper_rows()
                    verdict = self.check_cart()
                    if verdict:
                        if read:
                            seen = "Cairn read these listings' attributes for the check (one step each):\n" + '\n'.join(read) + '\n'
                        else:
                            seen = ''
                        seen = (hunted + ' ' + self.lx_below_cart() + '\n' if hunted else '') + seen
                        out.append((cid, 'Not run yet. ' + chain + seen + verdict + '\nCart now: ' + self.cart_summary()))
                        continue
                    swapped = self.lx_cheap_swap()
                    if swapped:
                        trimmed = '\n[Cairn changed the cart before this checkout ran] ' + swapped + trimmed
                    cheap = '' if swapped else self.lx_cheaper_fit_hint()
                    if cheap:
                        out.append((cid, 'Not run yet (no step used). ' + cheap + '\nCart now: ' + self.cart_summary()))
                        continue
                    if reread and self.cost > SPEND_SOFT and (not swapped):
                        out.append((cid, "Not run yet (no step used). Cairn re-read the cart's listings just now:\n" + reread + '\nCheck out again when every line still shows stock and a price inside the budget; otherwise replace that line first.'))
                        continue
                elif self.left() > 5:
                    pointed = self.refuse_trail()
                    if pointed:
                        out.append((cid, 'Not run yet (no step used). ' + pointed))
                        continue
                    self.scan_fits()
                    review = self.lx_audit()
                    if review:
                        out.append((cid, 'Not run yet (no step used). ' + review))
                        continue
                    if self.leads and self.left() > 4 and (self.refuse_blocks == 0):
                        self.refuse_blocks = 1
                        self.trace.append({'kind': 'refuse_blocked', 'leads': list(self.leads)})
                        out.append((cid, 'Not run yet (no step used). The review found listings that appear to fit: ' + ', '.join(self.leads) + '. Open them if needed, put the best fitting one in the cart (respecting the pick rule) and check out. End without a purchase only if each of them clearly fails a requirement; then say which one in your text and send the ending call again.'))
                        continue
                    if self.leads and self.left() > 4 and (self.refuse_blocks == 1):
                        self.refuse_blocks = 2
                        first = self.leads[0]
                        self.check_cart([first], SPEND_HARD)
                        if self.verdicts.get(self.lx_check_key([first])) and first in self.leads:
                            self.confirmed = first
                            self.trace.append({'kind': 'refuse_blocked', 'confirmed': first})
                            out.append((cid, f"Not run yet (no step used). An independent check of {first}'s records says it meets every requirement. Add it to the cart at the requested quantity and check out; end without a purchase only if its record clearly breaks a requirement."))
                            continue
            if self.lx_is_refuse(name, args) and self.left() <= 5 and (not self.late_held):
                _lx_acc_147 = []
                for i in self.built:
                    if not self.sold_out(i) and self.price_fits(i):
                        _lx_acc_147.append(i)
                lines = _lx_acc_147
                fresh = self.cart_view is not None and self.cart_seen_at >= self.cart_at
                _lx_acc_132 = []
                for i in lines:
                    if i not in self.cart_ids() or (i in self.dropped and (not fresh)):
                        _lx_acc_132.append(i)
                missing = _lx_acc_132
                if len(lines) >= len(self.items) and len(missing) + 2 <= self.left():
                    self.late_held = True
                    self.trace.append({'kind': 'late_decline_held', 'lines': lines, 'missing': missing})
                    if missing:
                        redo = f'Put {', '.join(missing)} back in the cart at the requested quantities, then check out.'
                    else:
                        redo = 'Check out the cart as it is.'
                    out.append((cid, 'Not run yet (no step used). Ending without a purchase earns nothing when the store has a fitting listing, and running short of steps does not show that it has none. ' + redo + ' End without a purchase only if your search showed that some requested item has no listing that meets its requirements; then send the ending call again.'))
                    continue
                carted = self.near_cap_cart()
                if carted:
                    self.late_held = True
                    out.append((cid, 'Not run yet. ' + carted + '\nCart now: ' + self.cart_summary()))
                    continue
            if self.lx_is_refuse(name, args) and self.left() <= 5 and self.late_held:
                ordered = self.push_direct_order()
                if ordered:
                    out.append((cid, 'The decline was not sent. ' + ordered))
                    continue
            if self.lx_is_refuse(name, args) and self.left() > 5:
                held = self.lx_read_unread()
                if held:
                    out.append((cid, 'Not run yet. ' + held + '\nCart now: ' + self.cart_summary()))
                    continue
            if self.lx_is_refuse(name, args) and self.left() <= 5:
                lx_guarded = self.decline_guard()
                if lx_guarded:
                    out.append((cid, 'Not run yet. ' + lx_guarded + '\nCart now: ' + self.cart_summary()))
                    continue
            if self.lx_is_refuse(name, args) and (not self.leads) and (not self.pushed or (self.pushes < DECLINE_PUSHES and self.left() > self.max_steps // 2)) and (self.left() > self.max_steps // 3):
                self.pushed = True
                self.pushes += 1
                if self.lx_category_key():
                    lacking = [n for n in range(1, len(self.items) + 1) if not self.candidates(n)]
                else:
                    lacking = []
                if lacking and self.pushes > 1:
                    self.trace.append({'kind': 'decline_pushed', 'round': self.pushes, 'lacking': lacking})
                    out.append((cid, f'Not run yet (no step used). {self.left()} of {self.max_steps} steps are still left. No opened listing yet meets every requirement of ' + '; '.join((f'item {n} ({self.items[n - 1].name})' for n in lacking)) + ": search for each with other words (its values without property names, its plain one-word name, the store's category label), page through those results and open the rows that might fit. End without a purchase only when those searches show nothing more to read."))
                    continue
                out.append((cid, f"Not run yet (no step used). {self.left()} steps are still left, so search in ways you have not tried before ending: browse the category of each requested item and page across it using the token or offset the store returns, try single-word value queries and the property's other names, and open the listings that might fit. End without a purchase only after that."))
                continue
            if self.lx_is_refuse(name, args):
                done = self.complete_cart()
                if done:
                    out.append((cid, done + (' [episode finished]' if self.finished else '')))
                    continue
                args = self.quiet_refuse_args(name, args)
            if self.lx_is_buy(name, args):
                late = self.late_question()
                if late:
                    out.append((cid, 'Not run yet. ' + late + '\nCart now: ' + self.cart_summary()))
                    continue
            if ending and self.left() >= 2:
                go, said = self.gate('order' if self.lx_is_buy(name, args) else 'end')
                if not go:
                    out.append((cid, 'Not run yet. ' + said + '\nCart now: ' + self.cart_summary()))
                    continue
                if said:
                    trimmed = '\n[Cairn] ' + said + trimmed
            if ending and self.lx_is_buy(name, args) and (self.left() == 1) and self.roles.get('cart') and (not self.cart_ids()) and self.can_refuse() and (not any((isinstance(v, str) and v in self.rows for v in args.values()))):
                name = self.roles['refuse']
                args = _shape(self.quiet_refuse_args(name, dict(self.brief.get('refuse_args') or {})), self.schemas.get(name), 'args', [])
                trimmed = '\n[Cairn] The cart was empty on the last step: the task ended without a purchase.' + trimmed
                self.trace.append({'kind': 'empty_checkout_refused'})
            if ending and self.lx_is_buy(name, args) and (self.left() == 2) and (not self.anchor_done):
                self.anchor_view()
            reply = self.act(name, args)
            if reply is None:
                out.append((cid, 'The call failed (network or server). You may try again.'))
                continue
            observation = reply.get('observation')
            if many and isinstance(args.get(many), list) and (len(args[many]) > 1):
                shown = _lxdump(observation)
                if not any((str(i) in shown for i in args[many])):
                    self.compare_bad = min(self.compare_bad or 999, len(args[many]))
                    trimmed += f'\n[Cairn] The side-by-side view showed nothing for {len(args[many])} listings: send at most {self.lx_compare_room()} per call.'
                else:
                    self.compare_ok = max(self.compare_ok, len(args[many]))
            self.recent = (self.recent + [mark])[-3:]
            self.id_args.update(((name, k) for k, v in args.items() if (v if isinstance(v, list) else [v]) and all((isinstance(x, str) and x in self.rows for x in (v if isinstance(v, list) else [v])))))
            self.ingest_opening(observation)
            if name == self.roles.get('search') and (not self.price_key) and (name not in self.shapes) and self.lx_records_in(observation):
                self.lx_read_shape(name, observation)
            if name == self.roles.get('compare'):
                rows = self.lx_records_in(observation)
                if rows:
                    self.facts_from[name] = self.facts_from.get(name, False) or any((_lxfact_block(r) for _, r in rows))
            if name in readers - {self.roles.get('search')}:
                self.lx_note_view(name, observation)
            plain = {tool for job, tool in self.roles.items() if job != 'search'}
            paged = self.page_forward(name, args, observation) if name not in plain and (not ending) else ''
            paged += self.lx_last_page_first(name, args, observation) if fresh and (not ending) else ''
            paged += self.shorter_search(name, args, observation) if name not in plain and (not ending) else ''
            paged += self.noun_search(name, args, observation) if name not in plain and (not ending) else ''
            paged += self.long_list(name, args, observation) if name == self.roles.get('search') and (not ending) else ''
            paged += self.page_too(name, args) if not ending else ''
            if self.lx_single_target(name) and name not in (self.roles.get('cart'), self.roles.get('buy'), self.roles.get('refuse'), self.roles.get('ask')):
                if isinstance(observation, dict):
                    listing = self.lx_ident(observation)
                else:
                    listing = None
                if listing:
                    self.lx_note_facts(name, bool(_lxfact_block(observation)))
                    if name == self.roles.get('open') and self.facts_from.get(name) is False:
                        other = next((t for t in self.schemas if t != name and self.lx_single_target(t) and (self.facts_from.get(t) is not False) and (t not in (self.roles.get('cart'), self.roles.get('buy'), self.roles.get('refuse'), self.roles.get('ask'), self.roles.get('search'))) and (not self.lists_things(t))), None)
                        if other:
                            self.roles['open'] = other
                    if self.facts_from.get(name) is False and name != self.roles.get('open') and (not self.roles.get('offer')):
                        self.roles['offer'] = name
                    if name == self.lx_offer_tool():
                        self.offer_seen[listing] = self.step
            if name == self.roles.get('cart'):
                before = set(self.cart_ids())
                self.note_cart(name, args)
                now = set(self.cart_ids())
                self.model_removed = (self.model_removed | before - now) - now
                self.cart_said = _lxdump(observation)
                self.recent = []
                _lx_acc_133 = []
                for v in args.values():
                    if not isinstance(v, str) and _lxcount(v) is not None:
                        _lx_acc_133.append(_lxcount(v))
                counts = _lx_acc_133
                for value in args.values():
                    if counts and isinstance(value, str) and (value in self.rows):
                        if counts[0] <= 0 and (not _lxin_rows(observation, value)):
                            self.dropped.add(value)
                        elif counts[0] > 0:
                            self.dropped.discard(value)
                _lx_acc_134 = []
                for i in self.cart_ids():
                    if not self.sold_out(i) and i not in self.dropped:
                        _lx_acc_134.append(i)
                lines = _lx_acc_134
                if len(lines) >= len(self.built):
                    self.built = lines
            if name == self.roles.get('search') and self.lx_names_code(args):
                self.code_tries.append(bool(self.lx_records_in(observation)))
                self.codes_dead = len(self.code_tries) >= 2 and (not any(self.code_tries))
            if name == self.roles.get('search') and self.lx_records_in(observation):
                self.searched = (self.searched + [dict(args)])[-8:]
            if name == self.roles.get('cart_view'):
                self.cart_view = observation
                self.cart_seen_at = self.step
            if self.lx_is_buy(name, args):
                self.buys += 1
                if reply.get('finished'):
                    pass
                else:
                    self.refused_at = self.step
            elif self.lx_is_refuse(name, args) and (not reply.get('finished')):
                self.late_held = False
                self.cap_seen = -1
                self.trace.append({'kind': 'decline_refused', 'step': self.step})
            text = self.show(observation) + paged + trimmed + (self.spacing_hint(name, args, observation) if name == self.roles.get('search') else '')
            if name not in plain and (not ending):
                text += self.lx_cheapest_here([observation] + self.paged_obs) + self.lx_cap_ignored(name, args, observation) + self.lx_cap_reading(name, args, observation)
            base = text
            proof = self.lx_evidence(observation)
            if proof:
                text += '\n' + proof
            if name == self.roles.get('cart') and any((_lxcount(v) == 0 for v in args.values() if not isinstance(v, str))):
                if any((isinstance(v, str) and v in self.rows and _lxin_rows(observation, v) for v in args.values())):
                    text += '\n[Cairn] A count of 0 left that line in the cart: this tool adds the count to the line, so a negative count takes units off.'
            self.note_sold = False
            lines = self.lx_loose_lines(observation)
            if lines:
                meaning = self.take_note(lines)
                if meaning:
                    text += '\n[note read] ' + meaning + '. Apply this change to your picks before checking out.'
            if ending and (not reply.get('finished')) and (not self.finished):
                text += '\n[Cairn] The store refused this ' + ('checkout' if self.lx_is_buy(name, args) else 'ending without a purchase') + ' and reported a change: an event, not a verdict. Apply the change (a dropped requirement widens what fits, a new budget moves the limit, a price or stock note concerns the line it names), keep or put back every line that still fits under the pick rule, and check out' + (' again.' if self.lx_is_buy(name, args) else '.')
            refused = self.lx_is_buy(name, args) and (not reply.get('finished'))
            again = refused and any((line in self.lx_spoken(observation) for line in self.sold_lines))
            loose = self.note_sold and (refused or (not self.note_named and (not self.lx_is_buy(name, args))))
            if (loose or again) and self.cart_ids() and (not self.finished):
                seen = self.find_sold()
                if seen:
                    text += "\n[Cairn re-read the cart's lines after the refusal]\n" + seen
            self.note_sold = False
            swap = self.lx_swap_hint()
            if swap:
                text += '\n' + swap
            if name == self.roles.get('cart') and self.bound and (not self.finished):
                misfit = self.lx_fit_faults()
                if misfit:
                    text += '\n[Cairn] These lines do not work together yet: ' + '; '.join(misfit)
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
        _lx_stamp_293 = 293 | 3
        refuse = self.roles.get('refuse')
        if not refuse:
            return False
        faults: list[str] = []
        _shape(self.quiet_refuse_args(refuse, dict(self.brief.get('refuse_args') or {})), self.schemas.get(refuse), 'args', faults)
        return not faults

    def finish(self, again: bool=False) -> str:
        _lx_stamp_294 = 294 | 3
        if self.finished or self.broke or self.left() <= 0:
            return ''
        buy, refuse = (self.roles.get('buy'), self.roles.get('refuse'))
        fresh = self.cart_view is not None and self.cart_seen_at >= self.cart_at
        if fresh:
            holding = bool(self.cart_ids())
        else:
            holding = bool(self.cart_lines)
        if not holding and self.buys == 0 and (len(self.full) > self.cap_seen) and (self.left() >= 2) and self.near_cap_cart(1):
            fresh, holding = (False, bool(self.cart_lines))
        whole = True
        if holding and len(self.items) >= 2:
            whole = self.complete_short_cart() or not self.can_refuse()
            if whole and len(self.cart_ids()) >= 2:
                self.fill_facts(self.cart_ids(), self.tail())
                if self.left() >= 3 and self.seconds_for_model() > 5:
                    self.expose_refs(self.cart_ids(), self.tail())
            if not whole:
                self.trace.append({'kind': 'short_cart_refused', 'lines': self.cart_ids()})
        if whole and holding and self.can_refuse():
            bad = [i for i in self.cart_ids() if self.unfit(i)]
        else:
            bad = []
        if bad:
            whole = False
            self.trace.append({'kind': 'unfit_end', 'lines': bad[:4]})
        if whole and holding and self.lx_over_lines() and (not self.budget_line_swap(1) or self.lx_over_lines()):
            whole = False
            self.trace.append({'kind': 'over_budget_end', 'lines': self.cart_ids()})
        if self.finished or self.left() <= 0:
            return ''
        if whole and buy and (holding or (self.cart_touched and (not fresh) and (self.left() >= 2))):
            faults: list[str] = []
            args = _shape(dict(self.brief.get('buy_args') or {}), self.schemas.get(buy), 'args', faults)
            if not faults:
                if self.left() >= 2:
                    self.gate('order')
                if self.finished or self.left() <= 0:
                    return ''
                reply = self.act(buy, args)
                self.trace.append({'kind': 'forced_buy', 'reply': _lxclip(reply, 200)})
                if self.finished or self.left() <= 0:
                    return ''
                if reply is not None and again:
                    self.buys += 1
                    self.refused_at = self.step
                    self.absorb_observation(buy, reply.get('observation'))
                    return 'the checkout was refused: ' + self.show(reply.get('observation'))
        if refuse:
            faults = []
            args = _shape(self.quiet_refuse_args(refuse, dict(self.brief.get('refuse_args') or {})), self.schemas.get(refuse), 'args', faults)
            if not faults:
                if self.left() >= 2:
                    self.gate('end')
                if self.finished or self.left() <= 0:
                    return ''
                reply = self.act(refuse, args)
                self.trace.append({'kind': 'forced_refuse', 'reply': _lxclip(reply, 200)})
                if reply is not None and (not self.finished):
                    self.absorb_observation(refuse, reply.get('observation'))
                    return 'ending without a purchase was refused: ' + self.show(reply.get('observation'))
        return ''

    def shrink_history(self) -> None:
        _lx_stamp_295 = 295 | 3
        size = sum((len(_lxdump(m.get('content'))) for m in self.chat))
        if size <= HISTORY_LIMIT:
            return
        tools = [i for i, m in enumerate(self.chat) if m.get('role') == 'tool']
        for index in tools[:max(1, len(tools) // 2)]:
            content = self.chat[index].get('content') or ''
            if len(content) > 600:
                ids = re.findall('"([A-Za-z0-9][A-Za-z0-9_\\-:.]{5,40})"', content)
                ids = [i for i in dict.fromkeys(ids) if i in self.rows][:20]
                self.chat[index]['content'] = content[:400] + f'...(older result shortened; listings in it: {', '.join(ids)})'

    def run(self) -> list[dict[str, Any]]:
        _lx_stamp_48 = 48 | 3
        if self.finished:
            return self.trace
        self.lx_read_request()
        if getattr(self, '_boot_s40', 0) < 0:
            return self.trace
        self.trace.append({'kind': 'brief', 'brief': self.brief})
        opening = self.view.get('opening')
        if opening is not None:
            opening = _lxrestore(opening)
            self.ingest_opening(opening)
        if not self.finished:
            moved = self.opening_moves()
        else:
            moved = ''
        self.env_gap = ENV_GAP
        intro = "SHOPPER'S REQUEST:\n" + self.request
        if opening is not None:
            intro += '\n\nWHAT THE STORE SHOWS FIRST:\n' + self.show(opening)
        if moved:
            intro += '\n\nCairn has searched for each item and read some of its listings (one step each):\n' + moved + '\nJudge these against the requirements and search further only for what is still missing.\n\n' + self.step_banner()
        else:
            intro += '\n\nStart by searching for each item in its category and opening several listings in full, so the interviewer can see which properties these listings carry.\n\n' + self.step_banner()
        self.chat = [{'role': 'system', 'content': GUIDE}, {'role': 'user', 'content': intro}]
        self.work(LOOP_CALLS, SPEND_HARD)
        if not self.finished:
            turned = self.finish(again=True)
            if turned and (not self.finished) and (not self.broke) and (not self.no_credit) and (self.left() > 1):
                self.chat.append({'role': 'user', 'content': '[Cairn] Cairn tried to end the episode and ' + turned + '\nApply what the store says, then finish.\n' + self.step_banner()})
                self.work(self.loop_calls + 10, SPEND_HARD + 0.01)
            if not self.finished:
                self.finish()
        self.trace.append({'kind': 'end', 'finished': self.finished, 'steps': self.step, 'cost': round(self.cost, 5), 'calls': self.calls})
        return self.trace

    def work(self, loop_cap: int, spend_cap: float) -> None:
        for _ in range(CRASH_TURNS):
            try:
                self.turns(loop_cap, spend_cap)
                return
            except Exception as exc:
                self.trace.append({'kind': 'crash', 'error': f'{type(exc).__name__}: {exc}'[:400]})
                self.resolve_open_calls()

    def resolve_open_calls(self) -> None:
        _lx_stamp_296 = 296 | 3
        at = next((n for n in range(len(self.chat) - 1, -1, -1) if self.chat[n].get('tool_calls')), None)
        if at is None:
            return
        done = {m.get('tool_call_id') for m in self.chat[at + 1:]}
        for call in self.chat[at]['tool_calls']:
            if call['id'] not in done:
                self.chat.append({'role': 'tool', 'tool_call_id': call['id'], 'content': 'The call may not have run: something went wrong on the way. Look at the state before you repeat it.'})
        self.chat.append({'role': 'user', 'content': self.step_banner()})

    def turns(self, loop_cap: int, spend_cap: float) -> None:
        _lx_stamp_297 = 297 | 3
        idle = 0
        while not self.finished and (not self.broke) and (self.left() > 0) and (self.loop_calls < loop_cap) and (self.cost < spend_cap) and (self.clock() < LAST_TURN or (not self.cart_ids() and self.seconds_for_model() > EMPTY_ROOM)):
            if self.may_interview():
                summary = self.interview()
                if summary:
                    self.chat.append({'role': 'user', 'content': summary + '\n' + self.step_banner()})
                continue
            if self.drop_research and self.asked and (not self.finished):
                numbers, self.drop_research = (sorted(self.drop_research), set())
                again = self.run_value_search(numbers) or self.repick_after_drop(numbers)
                self.trace.append({'kind': 'drop_research', 'items': numbers, 'ran': bool(again)})
                if again:
                    self.chat.append({'role': 'user', 'content': '[Cairn searched again after the drop] ' + again + '\n' + self.step_banner()})
            if self.buys == 0 and (self.left() <= len(self.items) + self.tail() + CAP_ROOM + CHECKOUT_ROOM or self.clock() >= WIND_DOWN) and (len(self.full) > self.cap_seen) and self.lx_short_items():
                carted = self.near_cap_cart()
                if carted:
                    self.chat.append({'role': 'user', 'content': carted + '\n' + self.step_banner()})
            self.shrink_history()
            self.loop_calls += 1
            message = self.think(self.chat, [LIGHT, SPARE], LOOP_TOKENS, self.lx_offered())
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
                if isinstance(call.get('function'), dict):
                    fn = call.get('function')
                else:
                    fn = {}
                raw = fn.get('arguments')
                if isinstance(raw, dict):
                    parsed = raw
                else:
                    parsed = _lxjson_obj(raw) if isinstance(raw, str) and raw.strip() else {}
                calls.append({'id': str(call.get('id') or f'k{self.loop_calls}_{number}'), 'type': 'function', 'function': {'name': str(fn.get('name') or ''), 'arguments': _lxdump(parsed if isinstance(parsed, dict) else {})}})
            content = message.get('content')
            if not isinstance(content, str):
                if content:
                    content = _lxdump(content)
                else:
                    content = ''
            if not calls:
                idle += 1
                self.chat.append({'role': 'assistant', 'content': content or '(no call)'})
                self.chat.append({'role': 'user', 'content': 'Call one of the tools to continue.\n' + self.step_banner()})
                if idle >= 3:
                    break
                continue
            idle = 0
            committing = {self.roles.get('cart'), self.roles.get('buy'), self.roles.get('refuse')} - {None}
            if not self.asked and self.roles.get('ask') and (self.messages_remaining() > 0) and any((c['function']['name'] in committing for c in calls)) and (self.left() > 8) and (self.clock() <= ASK_BY):
                self.chat.append({'role': 'assistant', 'content': content or None, 'tool_calls': calls})
                for call in calls:
                    self.chat.append({'role': 'tool', 'tool_call_id': call['id'], 'content': 'Not run (no step used): the customer is asked first.'})
                summary = self.interview()
                self.chat.append({'role': 'user', 'content': (summary or 'The interviewer had nothing to ask.') + '\n' + self.step_banner()})
                continue
            self.chat.append({'role': 'assistant', 'content': content or None, 'tool_calls': calls})
            self.trace.append({'kind': 'turn', 'text': content[:300], 'calls': [c['function'] for c in calls]})
            replies = self.execute_tool_batch(calls)
            for index, (cid, text) in enumerate(replies):
                if index == len(replies) - 1:
                    text += '\n' + self.step_banner()
                self.chat.append({'role': 'tool', 'tool_call_id': cid, 'content': text})
M40A_LAST_PRODUCTS = 1

class M40Ask:

    def ask_group(self, group: list[int], told: list[str], floor: int=6) -> list[tuple[int, str, str]]:
        _lx_stamp_298 = 298 | 3
        try:
            if len(group) > M40A_LAST_PRODUCTS and self.listing and (self.messages_remaining() == 1):
                self.trace.append({'kind': 'm40a_last_one', 'kept': list(group[:M40A_LAST_PRODUCTS]), 'dropped': list(group[M40A_LAST_PRODUCTS:])})
                group = list(group[:M40A_LAST_PRODUCTS])
        except Exception:
            pass
        return super().ask_group(group, told, floor)
M40F_SCARCE = 2

class M40Refollow:

    def settle(self, number: int, lx_labels: list[str], shown: bool, new: list[str], crowded: bool) -> None:
        _lx_stamp_49 = 49 | 3
        super().settle(number, lx_labels, shown, new, crowded)
        try:
            if len(lx_labels) < 2 or not crowded or new or (self.msg_limit > M40F_SCARCE) or (self.messages_remaining() < 1):
                return
            used = self.lane_used.get(number, set())
            _lx_acc_148 = []
            for label in lx_labels:
                if _lxwords(label) not in used and (not self.told_about(number, label)):
                    _lx_acc_148.append(label)
            lead = _lx_acc_148
            if not lead or any((n == number and ls[:1] == lead[:1] for n, ls, _ in self.follow_up)):
                return
            self.follow_up.insert(0, (number, lead[:1], False))
            self.trace.append({'kind': 'm40f_first_after_refusal', 'item': number, 'label': lead[0]})
        except Exception:
            pass
M40V_NEG = re.compile('^\\s*(?:not\\s+ever|never|something\\s+(?:other\\s+than|different\\s+from|else\\s+than)|anything\\s+(?:but|except|other\\s+than|else\\s+than)|(?:owt|aught)\\s+(?:other|else)\\s+than|different\\s+from|other\\s+than|except|unlike)\\b', re.I)
M40V_FLOOR = re.compile('^\\s*(?:not\\s+(?:under|below|less\\s+than|lower\\s+than|fewer\\s+than|smaller\\s+than)|at\\s+least|no\\s+(?:less|fewer|lower|smaller)\\s+than|minimum\\s+of)\\b', re.I)
M40V_CEIL = re.compile('^\\s*(?:anything\\s+up\\s+to|up\\s+to|at\\s+most|not\\s+(?:over|above|more\\s+than|higher\\s+than|bigger\\s+than|larger\\s+than)|no\\s+(?:more|greater|higher|bigger|larger)\\s+than|maximum\\s+of)\\b', re.I)
M40V_TOL = re.compile('^\\s*(?:within\\s+\\d|no\\s+further\\s+than\\s+\\d|[\\d.]+\\s*\\S*\\s+either\\s+side)', re.I)
M40V_FIGURE = re.compile('\\d+(?:\\.\\d+)?\\s*[a-z"]+')

def lx_m40v_relation(need):
    """'neg' | 'floor' | 'ceil' | 'tol' for a pointer need whose wording is not "the same as", else None."""
    _lx_stamp_7 = 7 | 3
    _lx_stamp_50 = 50 | 3
    words = str(need).partition(':')[2]
    if M40V_TOL.search(words):
        return 'tol'
    if M40V_NEG.search(words):
        return 'neg'
    if M40V_FLOOR.search(words):
        return 'floor'
    if M40V_CEIL.search(words):
        return 'ceil'
    return None

class M40Events:

    def lx_m40v_checks(self, m40v_name, *m40v_args):
        _lx_stamp_50 = 50 | 3
        self.m40v_depth = self.__dict__.get('m40v_depth', 0) + 1
        try:
            return getattr(super(), m40v_name)(*m40v_args)
        finally:
            self.m40v_depth -= 1

    def proven(self, lx_ident, number):
        return self.lx_m40v_checks('proven', lx_ident, number)

    def unfit(self, lx_ident, number=0):
        return self.lx_m40v_checks('unfit', lx_ident, number)

    def lx_proven_swap_hint(self):
        return self.lx_m40v_checks('lx_proven_swap_hint')

    def lx_m40v_relate(self, m40v_kind, need, resolved):
        _lx_stamp_299 = 299 | 3
        prop = need.partition(':')[0].strip()
        value = resolved.partition(':')[2].strip()
        if not prop or not value or value.lower().startswith('as stated on') or (m40v_kind == 'tol'):
            return need
        if m40v_kind == 'neg':
            if re.search('\\d', value) or re.search(',|/|\\bor\\b', value, re.I):
                return need
            return f'{prop}: not {value}'
        if M40V_FIGURE.fullmatch(value.lower()):
            return f'{prop}: {('at least' if m40v_kind == 'floor' else 'at most')} {value}'
        return need

    def resolved_ref_need(self, need):
        _lx_stamp_300 = 300 | 3
        resolved = super().resolved_ref_need(need)
        if not resolved or not self.__dict__.get('m40v_depth'):
            return resolved
        try:
            m40v_kind = lx_m40v_relation(need)
            if not m40v_kind:
                return resolved
            new = self.lx_m40v_relate(m40v_kind, need, resolved)
            seen = self.__dict__.setdefault('m40v_traced', set())
            if new != resolved and need not in seen:
                seen.add(need)
                self.trace.append({'kind': 'm40v_relation', 'relation': m40v_kind, 'was': resolved[:80], 'now': new[:80]})
            return new
        except Exception as m40v_err:
            self.trace.append({'kind': 'm40v_error', 'error': str(m40v_err)[:200]})
            return resolved

    def numeric_conflict(self, lx_ident, need):
        _lx_stamp_301 = 301 | 3
        if self.__dict__.get('m40v_depth') and any((need == n for _, n in self.refs)):
            return False
        return super().numeric_conflict(lx_ident, need)
M40E_STATUS = 'removed|sold.?out|out of stock|unavailable|price.{0,10}chang|no longer'
M40E_PRICE_TEXT = '\\s*([^\\d\\s]{0,3})(\\s?)(\\d[\\d,]*(?:\\.\\d+)?)(\\s*)([A-Za-z]{0,6})\\.?\\s*'
M40E_MARKS = {'', '$', '€', '£', 'us$', 'usd', 'eur', 'gbp', 'cents', 'cent', 'ct', 'cts', 'dollars', 'dollar', 'euros', 'euro', 'pounds', 'pound', 'pence'}

class M40End:

    def send(self, questions: list[tuple[int, str, str]], floor: int=6) -> list[tuple[int, str, str]]:
        _lx_stamp_302 = 302 | 3
        try:
            if len(questions) == 1 and questions[0][2] == OKAY_ASK:
                lx_priced = self.lx_m40e_priced_okay()
                if lx_priced:
                    questions = [(questions[0][0], questions[0][1], lx_priced)]
        except Exception as m40e_err:
            self.trace.append({'kind': 'm40e_error', 'where': 'T1', 'error': str(m40e_err)[:200]})
        return super().send(questions, floor)

    def lx_m40e_price_form(self, lx_ident: str) -> tuple[tuple[str, str, str, str], str] | None:
        _lx_stamp_51 = 51 | 3
        if self.price_key:
            raw = (self.rows.get(lx_ident) or {}).get(self.price_key)
        else:
            raw = None
        if isinstance(raw, (int, float)) and (not isinstance(raw, bool)):
            if float(raw).is_integer():
                figure = str(int(raw))
            else:
                figure = repr(round(float(raw), 6))
            return (('', '', '', ''), figure) if re.fullmatch('\\d+(?:\\.\\d+)?', figure) else None
        if not isinstance(raw, str):
            return None
        found = re.fullmatch(M40E_PRICE_TEXT, raw)
        if not found or found.group(1).lower() not in M40E_MARKS or found.group(5).lower() not in M40E_MARKS:
            return None
        figure = found.group(3)
        if not re.fullmatch('\\d+(?:\\.\\d+)?|\\d{1,3}(?:,\\d{3})+(?:\\.\\d+)?', figure):
            return None
        marks = (found.group(1), found.group(2), found.group(4), found.group(5))
        return (marks if marks[0] or marks[3] else ('', '', '', ''), figure)

    def lx_m40e_number(self, value: Any) -> tuple[float, str, str] | None:
        _lx_stamp_303 = 303 | 3
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            return (float(value), '', '')
        if isinstance(value, str):
            found = re.fullmatch(M40E_PRICE_TEXT, value)
            if found and found.group(1).lower() in M40E_MARKS and (found.group(5).lower() in M40E_MARKS) and re.fullmatch('\\d+(?:\\.\\d+)?|\\d{1,3}(?:,\\d{3})+(?:\\.\\d+)?', found.group(3)):
                return (float(found.group(3).replace(',', '')), found.group(1).lower(), found.group(5).lower())
        return None

    def lx_m40e_fits(self, numbers: list[float], slots: list[tuple[float, bool]]) -> bool:
        _lx_stamp_304 = 304 | 3
        if len(numbers) > 10:
            return False
        taken = [False] * len(slots)

        def lx_place(k: int) -> bool:
            if k == len(numbers):
                return all((taken[j] or not slots[j][1] for j in range(len(slots))))
            for j, (value, _) in enumerate(slots):
                if not taken[j] and abs(numbers[k] - value) <= 0.005:
                    taken[j] = True
                    if lx_place(k + 1):
                        return True
                    taken[j] = False
            return False
        return lx_place(0)

    def lx_m40e_cart_agrees(self, lines: list[tuple[str, int]], total: float, marks: tuple[str, str]) -> str:
        _lx_stamp_52 = 52 | 3
        if self.cart_view is None or self.cart_seen_at < self.cart_at:
            return 'no fresh cart view'
        held = dict(lines)
        lx_known = set(self.rows) | set(held)

        def lx_ids_in(node: Any) -> list[str]:
            _lx_stamp_369 = 369 | 3
            if isinstance(node, dict):
                return [i for v in node.values() for i in lx_ids_in(v)]
            if isinstance(node, list):
                return [i for v in node for i in lx_ids_in(v)]
            if isinstance(node, str) and node.strip() in lx_known:
                return [node.strip()]
            return []
        found: dict[str, list[tuple[Any, int]]] = {}
        outside: list[Any] = []

        def lx_split(node: Any, parent: Any) -> None:
            _lx_stamp_62 = 62 | 3
            inner = lx_ids_in(node)
            flat = isinstance(node, list) and (not any((isinstance(v, (dict, list)) for v in node)))
            if len(inner) == 1 and (isinstance(node, dict) or flat):
                found.setdefault(inner[0], []).append((node, id(parent)))
            elif isinstance(node, dict):
                for v in node.values():
                    lx_split(v, node)
            elif isinstance(node, list):
                for v in node:
                    lx_split(v, node)
            else:
                outside.append(node)
        lx_split(self.cart_view, None)
        if set(found) != set(held) or any((len(v) != 1 for v in found.values())):
            return 'line set'
        if set(self.cart_ids()) != set(held):
            return 'line set'
        if len({v[0][1] for v in found.values()}) != 1:
            return 'lines in different places'

        def lx_leaves(node: Any) -> list[Any]:
            _lx_stamp_370 = 370 | 3
            if isinstance(node, dict):
                return [x for v in node.values() for x in lx_leaves(v)]
            if isinstance(node, list):
                return [x for v in node for x in lx_leaves(v)]
            return [node]
        for leaf in lx_leaves(self.cart_view):
            if isinstance(leaf, str) and re.search(M40E_STATUS, leaf, re.I):
                return 'status text'
        unit = str(self.brief.get('budget_unit') or '').strip().lower()

        def lx_numbers_of(items: list[Any], own: set[str], lx_ident: str='') -> list[float] | str:
            _lx_stamp_371 = 371 | 3
            out: list[float] = []
            for leaf in items:
                if isinstance(leaf, str) and lx_ident and (leaf.strip() == lx_ident):
                    continue
                number = self.lx_m40e_number(leaf)
                if number is not None:
                    if number[1:] != ('', '') and number[1:] != marks and (not (marks == ('', '') and number[1:] == ('', unit))):
                        return 'other currency'
                    out.append(number[0])
                elif isinstance(leaf, str) and any((i in leaf for i in lx_known)):
                    return 'id inside a text'
                elif isinstance(leaf, str) and re.search('\\d', leaf) and (leaf.strip() not in own):
                    return 'text with digits'
            return out
        whole = [(total, True)]
        for lx_ident, ((node, _),) in found.items():
            q, p = (held[lx_ident], self.price_of(lx_ident) or 0.0)
            if abs(p - 1.0) <= 1e-09:
                return 'unit price 1'
            _lx_set_136 = set()
            for x in lx_leaves(self.rows.get(lx_ident)) + lx_leaves(self.full.get(lx_ident)):
                if isinstance(x, str):
                    _lx_set_136.add(x.strip())
            own = _lx_set_136
            numbers = lx_numbers_of(lx_leaves(node), own, lx_ident)
            if isinstance(numbers, str):
                return numbers
            slots = [(float(q), True), (p, q > 1), (p * q, False)] + (whole if len(found) == 1 and node is self.cart_view else [])
            if not self.lx_m40e_fits(numbers, slots):
                return 'line numbers'
        if not (len(found) == 1 and next(iter(found.values()))[0][0] is self.cart_view):
            numbers = lx_numbers_of(outside, set())
            if isinstance(numbers, str):
                return numbers
            if self.lx_m40e_fits(numbers, whole):
                pass
            else:
                return 'view numbers'
        return ''

    def lx_m40e_priced_okay(self) -> str:
        _lx_stamp_305 = 305 | 3
        lines = [(i, q) for i, q in self.cart_lines.items() if isinstance(q, int) and (not isinstance(q, bool))]
        if not lines or len(lines) != len(self.cart_lines) or any((q <= 0 for _, q in lines)):
            return ''
        if any((self.price_of(i) is None for i, _ in lines)):
            return ''
        forms = [self.lx_m40e_price_form(i) for i, _ in lines]
        if any((f is None for f in forms)) or len({f[0] for f in forms}) != 1:
            return ''
        if any((abs(float(f[1].replace(',', '')) - (self.price_of(i) or 0.0)) > 1e-09 for (i, _), f in zip(lines, forms))):
            return ''
        total = sum(((self.price_of(i) or 0.0) * q for i, q in lines))
        before, gap1, gap2, after = forms[0][0]
        why = self.lx_m40e_cart_agrees(lines, total, (before.lower(), after.lower()))
        if why:
            self.trace.append({'kind': 'm40e_priced_okay_skipped', 'why': why, 'total': total})
            return ''
        if before or after:
            unit = ''
        else:
            unit = str(self.brief.get('budget_unit') or '').strip()
        places = max((len(f[1].split('.')[1]) if '.' in f[1] else 0 for f in forms))
        grouped = any((',' in f[1] for f in forms))

        def lx_money(figure: str) -> str:
            _lx_stamp_372 = 372 | 3
            if before or after:
                return before + gap1 + figure + gap2 + after
            return figure + (' ' + unit if unit else '')
        parts = [f'{i} x{q} at {lx_money(f[1])} each' for (i, q), f in zip(lines, forms)]
        text = 'The basket: ' + '; '.join(parts) + f'. Total {lx_money(format(total, (',' if grouped else '') + f'.{places}f'))}. ' + OKAY_ASK
        args = self.lx_message_args(text)
        if not args or _lxdump(text) not in _lxdump(args):
            self.trace.append({'kind': 'm40e_priced_okay_skipped', 'why': 'length', 'chars': len(text)})
            return ''
        self.trace.append({'kind': 'm40e_priced_okay', 'lines': lines, 'total': total})
        return text
M40P_FEW = 6
M40P_SCOPED = ('lx_cheap_swap', 'near_cap_cart', 'complete_short_cart')

class M40Pick:

    def m40p_label(self, lx_ident, cat_key=None):
        _lx_stamp_306 = 306 | 3
        cat_key = cat_key or self.lx_category_key()
        return _lxwords(str((self.rows.get(lx_ident) or self.full.get(lx_ident) or {}).get(cat_key) or '')) if cat_key else ''

    def lx_m40p_shelf(self, number):
        _lx_stamp_307 = 307 | 3
        if 1 <= number <= len(self.items):
            shelf = _lxwords(self.items[number - 1].shelf or '')
        else:
            shelf = ''
        cat_key = self.lx_category_key()
        return shelf if shelf and cat_key and any((self.m40p_label(i, cat_key) == shelf for i in {**self.rows, **self.full})) else ''

    def lx_m40p_scoped(self, name, *args):
        _lx_stamp_308 = 308 | 3
        was = getattr(self, 'm40p_scope', '')
        self.m40p_scope = name
        try:
            return getattr(super(), name)(*args)
        finally:
            self.m40p_scope = was

    def lx_cheap_swap(self):
        return self.lx_m40p_scoped('lx_cheap_swap')

    def near_cap_cart(self, spare: int=2):
        return self.lx_m40p_scoped('near_cap_cart', spare)

    def complete_short_cart(self):
        return self.lx_m40p_scoped('complete_short_cart')

    def cart_calls(self, lines, drop):
        _lx_stamp_309 = 309 | 3
        try:
            if getattr(self, 'm40p_scope', '') in M40P_SCOPED and self.lx_category_key():
                held = set(self.cart_ids())
                for lx_ident in [i for i in lines if i not in held]:
                    number, label = (self.item_of(lx_ident), self.m40p_label(lx_ident))
                    own = {self.m40p_label(i) for i in drop} | {self.lx_m40p_shelf(number)}
                    own -= {''}
                    if label and own and (label not in own):
                        self.trace.append({'kind': 'm40p_other_label', 'by': self.m40p_scope, 'id': lx_ident, 'label': label, 'own': sorted(own)})
                        return None
        except Exception:
            pass
        return super().cart_calls(lines, drop)

    def m40p_better(self, lx_ident, ids):
        _lx_stamp_310 = 310 | 3
        if self.fails_stated_need(lx_ident) or (lx_ident in self.full and self.unfit(lx_ident)):
            return False
        if self.brief.get('pick') != 'cheapest' or self.price_of(lx_ident) is None:
            return True
        number = self.item_of(lx_ident)
        _lx_acc_150 = []
        for i in ids:
            if self.item_of(i) == number and self.price_of(i) is not None and (not self.sold_out(i)) and (not self.fails_stated_need(i)) and (not (i in self.full and self.unfit(i))):
                _lx_acc_150.append(self.price_of(i))
        sound = _lx_acc_150
        return not sound or self.price_of(lx_ident) < min(sound)

    def check_cart(self, ids=None, *args, **kwargs):
        _lx_stamp_311 = 311 | 3
        text = super().check_cart(ids, *args, **kwargs)
        try:
            mark = '. Listings that look better: '
            start = text.rfind(mark)
            if start >= 0:
                end = text.find('. Fix the cart', start)
            else:
                end = -1
            if end > start:
                lx_named = text[start + len(mark):end].split(', ')
                if ids is not None:
                    looked = ids
                else:
                    looked = self.cart_ids()
                _lx_acc_151 = []
                for b in lx_named:
                    if self.m40p_better(b, looked):
                        _lx_acc_151.append(b)
                keep = _lx_acc_151
                if keep != lx_named:
                    self.trace.append({'kind': 'm40p_better_dropped', 'ids': [b for b in lx_named if b not in keep]})
                    text = text[:start] + (mark + ', '.join(keep) if keep else '') + text[end:]
        except Exception:
            pass
        return text

    def lx_replacements(self, lost):
        _lx_stamp_312 = 312 | 3
        ranked = super().lx_replacements(lost)
        try:
            if not ranked or not lost or self.left() > M40P_FEW:
                return ranked
            number = self.item_of(lost[0])
            if not number or not [need for n, need in self.needs_now() if n == number]:
                return ranked
            lx_labels = {self.m40p_label(lost[0]), self.lx_m40p_shelf(number)} - {''}
            cart = self.cart_ids()
            _lx_acc_137 = []
            for i in cart:
                if i not in lost:
                    _lx_acc_137.append(i)
            rest = _lx_acc_137
            _lx_acc_138 = []
            for i in self.full:
                if i not in lost and i not in self.gone and (i not in cart) and (not self.sold_out(i)) and self.buyable(i) and (not (i in self.model_removed and i in self.code_carted)) and (self.item_of(i) == number) and (not lx_labels or self.m40p_label(i) in lx_labels) and self.price_fits(i, number, rest) and self.proven(i, number) and (not self.unfit(i, number)):
                    _lx_acc_138.append(i)
            proven = _lx_acc_138
            if proven:
                pass
            else:
                return ranked
            price = lambda i: (self.price_of(i) if self.price_of(i) is not None else float('inf'), i)
            if self.brief.get('pick') == 'cheapest':
                proven.sort(key=price)
            else:
                proven = [i for i in ranked if i in proven] + sorted((i for i in proven if i not in ranked), key=price)
            out = (proven + [i for i in ranked if i not in proven])[:4]
            if out[:1] != ranked[:1]:
                self.trace.append({'kind': 'm40p_proven_first', 'lost': lost, 'was': ranked[:1], 'now': out[:1]})
            return out
        except Exception:
            return ranked

class M40Search:
    pass
M40S_FAULT_KEY = re.compile('issue(?!d)|problem', re.I)
M40_NO_FAULT = re.compile('^\\s*(?:none|no|nothing|n/?a|null|0|false|ok|okay|fine)\\s*\\.?\\s*$', re.I)
M40S_WORDS_MODE = re.compile('^(?:words?|phrase|search|free.?text|text|keywords?|query)$', re.I)
M40S_RESENDS = 3
M40S_ROOM = 2
M40S_PAGE_ARG = re.compile('page|token|marker|cursor|continue|next|after|bookmark|offset|start|resume', re.I)

def lx_m40s_peel(observation: Any) -> tuple[Any, bool]:
    _lx_stamp_51 = 51 | 3
    if isinstance(observation, dict) and 2 <= len(observation) <= 3:
        _lx_acc_153 = []
        for v in observation.values():
            if isinstance(v, dict):
                _lx_acc_153.append(v)
        m40s_ds = _lx_acc_153
        _lx_acc_154 = []
        for v in observation.values():
            if isinstance(v, list) and v and all((isinstance(x, str) for x in v)):
                _lx_acc_154.append(v)
        m40s_ls = _lx_acc_154
        if len(m40s_ds) == 1 and len(m40s_ds) + len(m40s_ls) == len(observation):
            return (m40s_ds[0], True)
    return (observation, False)

def lx_m40s_fault_text(observation: Any) -> str | None:
    _lx_stamp_52 = 52 | 3
    m40s_in, _m40s_w = lx_m40s_peel(observation)
    if not isinstance(m40s_in, dict) or len(m40s_in) != 1:
        return None
    m40s_k, m40s_v = next(iter(m40s_in.items()))
    if isinstance(m40s_v, str) and m40s_v.strip() and (not M40_NO_FAULT.match(m40s_v)) and (re.search(FAIL_KEY, str(m40s_k), re.I) or M40S_FAULT_KEY.search(str(m40s_k))):
        return m40s_v
    return None
_m40s_base_failed = _lxfailed

def _lxfailed(observation: Any) -> bool:
    _lx_stamp_53 = 53 | 3
    if _m40s_base_failed(observation):
        return True
    try:
        return lx_m40s_fault_text(observation) is not None
    except Exception:
        return False

class M40Surface:

    def lx_m40s_seen(self, where: str, name: str) -> None:
        _lx_stamp_313 = 313 | 3
        m40s_marks = self.__dict__.setdefault('m40s_marks', set())
        if (where, name) not in m40s_marks:
            m40s_marks.add((where, name))
            self.trace.append({'kind': 'm40s_unwrap', 'where': where, 'tool': name})

    def lx_read_shape(self, name: str, observation: Any) -> dict[str, Any] | None:
        _lx_stamp_314 = 314 | 3
        m40s_in, m40s_w = lx_m40s_peel(observation)
        if m40s_w:
            self.lx_m40s_seen('read_shape', name)
            return super().lx_read_shape(name, m40s_in)
        return super().lx_read_shape(name, observation)

    def lx_paging(self, name: str, observation: Any) -> tuple[int, int, str, Any] | None:
        _lx_stamp_53 = 53 | 3
        m40s_in, m40s_w = lx_m40s_peel(observation)
        if m40s_w:
            self.lx_m40s_seen('paging', name)
            return super().lx_paging(name, m40s_in)
        return super().lx_paging(name, observation)

    def remember_engine(self, name: str, args: dict[str, Any], seen: Any) -> None:
        _lx_stamp_315 = 315 | 3
        m40s_in, m40s_w = lx_m40s_peel(seen)
        return super().remember_engine(name, args, m40s_in if m40s_w else seen)

    def lx_last_page_first(self, name: str, args: dict[str, Any], observation: Any) -> str:
        _lx_stamp_316 = 316 | 3
        m40s_in, m40s_w = lx_m40s_peel(observation)
        return super().lx_last_page_first(name, args, m40s_in if m40s_w else observation)

    def act(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        _lx_stamp_54 = 54 | 3
        try:
            args = self.lx_m40s_switched(name, args)
        except Exception as m40s_err:
            self.trace.append({'kind': 'm40s_error', 'where': 'S1 switch', 'error': str(m40s_err)[:200]})
        reply = super().act(name, args)
        try:
            m40s_again = self.lx_m40s_words_resend(name, args, reply)
        except Exception as m40s_err:
            self.trace.append({'kind': 'm40s_error', 'where': 'S1', 'error': str(m40s_err)[:200]})
            return reply
        return m40s_again if m40s_again is not None else reply

    def m40s_listing_words(self, name: str, args: Any) -> tuple[str, str, str] | None:
        _lx_stamp_317 = 317 | 3
        if not isinstance(args, dict) or name != self.roles.get('search'):
            return None
        props = (self.schemas.get(name) or {}).get('properties') or {}
        plan = self.build_value_template()
        if plan and plan[0] == name:
            field = plan[2]
        else:
            m40s_named = [k for k, v in props.items() if isinstance(v, dict) and 'string' in _lxkinds(v) and ('enum' not in v) and re.search(QUERY_WORDS, _lxsnake(k), re.I)]
            if len(m40s_named) != 1:
                return None
            field = m40s_named[0]
        words = args.get(field)
        if not isinstance(words, str) or not words.strip():
            return None
        m40s_modes = []
        for m40s_k, m40s_v in args.items():
            spec = props.get(m40s_k)
            if isinstance(spec, dict):
                choices = spec.get('enum')
            else:
                choices = None
            if isinstance(choices, list) and isinstance(m40s_v, str) and (not M40S_WORDS_MODE.match(m40s_v)):
                _lx_acc_155 = []
                for c in choices:
                    if isinstance(c, str) and M40S_WORDS_MODE.match(c):
                        _lx_acc_155.append(c)
                m40s_words = _lx_acc_155
                if m40s_words:
                    m40s_modes.append((m40s_k, m40s_words))
        if len(m40s_modes) != 1 or len(m40s_modes[0][1]) != 1:
            return None
        m40s_mode = (m40s_modes[0][0], m40s_modes[0][1][0])
        shape = self.shapes.get(name) or {}
        if isinstance(shape, dict):
            m40s_pager = shape.get('next_arg')
        else:
            m40s_pager = None
        for k, v in args.items():
            if k in (field, m40s_mode[0]):
                continue
            if isinstance(v, (list, dict)) and v:
                return None
            if isinstance(v, str) and v.strip():
                page_token = (k == m40s_pager or M40S_PAGE_ARG.search(str(k))) and len(v.split()) == 1
                if page_token:
                    pass
                else:
                    return None
        return (m40s_mode[0], m40s_mode[1], field)

    def lx_m40s_switched(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        _lx_stamp_318 = 318 | 3
        m40s_sw = self.__dict__.get('m40s_switch') or {}
        if not m40s_sw or not isinstance(args, dict):
            return args
        found = self.m40s_listing_words(name, args)
        if not found or (name, found[0], args.get(found[0])) not in m40s_sw:
            return args
        faults: list[str] = []
        call = _shape({**args, found[0]: found[1]}, self.schemas.get(name), 'args', faults)
        if faults:
            return args
        self.trace.append({'kind': 'm40s_words_switch', 'tool': name, 'mode': (found[0], args.get(found[0]), found[1])})
        return call

    def lx_m40s_words_resend(self, name: str, args: dict[str, Any], reply: Any) -> dict[str, Any] | None:
        _lx_stamp_319 = 319 | 3
        if self.finished or not isinstance(reply, dict) or (not _lxfailed(reply.get('observation'))):
            return None
        found = self.m40s_listing_words(name, args)
        if found:
            pass
        else:
            return None
        m40s_mode = (found[0], found[1])
        words = args.get(found[2])
        m40s_done = self.__dict__.setdefault('m40s_resent', set())
        m40s_key = name + _lxdump(args)
        if m40s_key in m40s_done or len(m40s_done) >= M40S_RESENDS or self.left() - self.tail() < M40S_ROOM:
            return None
        m40s_done.add(m40s_key)
        faults: list[str] = []
        call = _shape({**args, m40s_mode[0]: m40s_mode[1]}, self.schemas.get(name), 'args', faults)
        if faults:
            return None
        again = super().act(name, call)
        m40s_refused = again is None or _lxfailed(again.get('observation'))
        self.trace.append({'kind': 'm40s_words_resend', 'tool': name, 'mode': m40s_mode, 'words': str(words)[:60], 'answered': again is not None, 'refused': m40s_refused})
        if m40s_refused:
            return None
        self.__dict__.setdefault('m40s_switch', set()).add((name, m40s_mode[0], args.get(m40s_mode[0])))
        return again
M40G_FAULT_KEY = FAIL_KEY + '|issue(?!d)|problem'
M40G_ID_MIN = 8
M40G_RESENDS = 4
M40G_ROOM = 2
M40G_NO_FAULT = re.compile('^\\s*(?:none|no|nothing|n/?a|null|0|false|ok|okay|fine)\\s*\\.?\\s*$', re.I)

def lx_m40g_fault(observation: Any) -> str | None:
    _lx_stamp_54 = 54 | 3
    m40g_in = observation
    if isinstance(observation, dict) and 2 <= len(observation) <= 3:
        _lx_acc_141 = []
        for v in observation.values():
            if isinstance(v, dict):
                _lx_acc_141.append(v)
        m40g_ds = _lx_acc_141
        _lx_acc_142 = []
        for v in observation.values():
            if isinstance(v, list) and v and all((isinstance(x, str) for x in v)):
                _lx_acc_142.append(v)
        m40g_ls = _lx_acc_142
        if len(m40g_ds) == 1 and len(m40g_ds) + len(m40g_ls) == len(observation):
            m40g_in = m40g_ds[0]
    if not isinstance(m40g_in, dict) or not 0 < len(m40g_in) <= 3 or any((isinstance(v, (list, dict)) for v in m40g_in.values())):
        return None
    return next((v for k, v in m40g_in.items() if isinstance(v, str) and v.strip() and (not M40G_NO_FAULT.match(v)) and re.search(M40G_FAULT_KEY, str(k), re.I)), None)

def lx_m40g_near(shown: str, sent: str) -> bool:
    _lx_stamp_55 = 55 | 3
    if shown == sent:
        return False
    m40g_sh, m40g_sd, m40g_sb = shown.rpartition('-')
    m40g_th, m40g_td, m40g_tb = sent.rpartition('-')
    if (m40g_sh, m40g_sd) == (m40g_th, m40g_td) and m40g_sb.lstrip('0') == m40g_tb.lstrip('0') and m40g_sb.lstrip('0'):
        return True
    if abs(len(shown) - len(sent)) != 1:
        return False
    if len(shown) < len(sent):
        m40g_short, m40g_long = (shown, sent)
    else:
        m40g_short, m40g_long = (sent, shown)
    return any((m40g_long[:i] + m40g_long[i + 1:] == m40g_short for i in range(len(m40g_long))))

class M40Guard:

    def act(self, name: str, args: dict[str, Any]) -> dict[str, Any] | None:
        _lx_stamp_320 = 320 | 3
        m40g_cart = name == self.roles.get('cart')
        if m40g_cart:
            self.m40g_refused = None
        reply = super().act(name, args)
        try:
            if m40g_cart:
                self.lx_m40g_cart_reply(name, args, reply)
                return reply
            if name == self.roles.get('search'):
                return self.lx_m40g_page_resend(name, args, reply) or reply
            m40g_again = self.lx_m40g_id_resend(name, args, reply)
        except Exception as m40g_err:
            self.trace.append({'kind': 'm40g_error', 'where': 'act', 'error': str(m40g_err)[:200]})
            return reply
        return m40g_again if m40g_again is not None else reply

    def lx_m40g_cart_reply(self, name: str, args: dict[str, Any], reply: Any) -> None:
        _lx_stamp_321 = 321 | 3
        if self.__dict__.get('m40g_sim') or not isinstance(reply, dict) or reply.get('finished'):
            return
        m40g_text = lx_m40g_fault(reply.get('observation'))
        if m40g_text is None:
            return
        self.m40g_refused = (name, _lxdump(args))
        self.trace.append({'kind': 'm40g_cart_refused', 'tool': name, 'args': _lxdump(args)[:120], 'reply': m40g_text[:80]})

    def note_cart(self, name: str, args: dict[str, Any]) -> None:
        _lx_stamp_322 = 322 | 3
        try:
            m40g_mark = self.__dict__.get('m40g_refused')
            m40g_skip = bool(m40g_mark) and (not self.__dict__.get('m40g_sim')) and (m40g_mark == (name, _lxdump(args)))
        except Exception as m40g_err:
            self.trace.append({'kind': 'm40g_error', 'where': 'note_cart', 'error': str(m40g_err)[:200]})
            m40g_skip = False
        if not m40g_skip:
            return super().note_cart(name, args)
        self.m40g_refused = None
        self.cart_touched = True
        self.cart_at = self.step
        self.trace.append({'kind': 'm40g_cart_unbooked', 'tool': name, 'lines': _lxdump(sorted(self.cart_lines.items()))[:120]})
        return None

    def lx_cart_moves(self, name: str, args: dict[str, Any]) -> bool:
        _lx_stamp_55 = 55 | 3
        self.m40g_sim = self.__dict__.get('m40g_sim', 0) + 1
        try:
            return super().lx_cart_moves(name, args)
        finally:
            self.m40g_sim -= 1

    def lx_m40g_reftools(self) -> set[str]:
        _lx_stamp_323 = 323 | 3
        _lx_set_143 = set()
        for j in ('search', 'cart', 'cart_view', 'buy', 'refuse', 'ask'):
            _lx_set_143.add(self.roles.get(j))
        m40g_busy = _lx_set_143
        m40g_tools = {self.roles.get(j) for j in ('open', 'offer', 'compare')} | {self.lx_facts_tool()}
        return {t for t in m40g_tools if t and t not in m40g_busy}

    def lx_m40g_shown_id(self, value: Any) -> str | None:
        _lx_stamp_324 = 324 | 3
        if not isinstance(value, str):
            return None
        m40g_v = value.strip()
        if len(m40g_v) < M40G_ID_MIN or ' ' in m40g_v or m40g_v in self.rows or (m40g_v in self.full):
            return None
        _lx_set_156 = set()
        for k in list(self.rows) + list(self.full):
            if isinstance(k, str) and lx_m40g_near(k, m40g_v):
                _lx_set_156.add(k)
        m40g_hits = _lx_set_156
        return next(iter(m40g_hits)) if len(m40g_hits) == 1 else None

    def lx_m40g_id_resend(self, name: str, args: dict[str, Any], reply: Any) -> dict[str, Any] | None:
        _lx_stamp_325 = 325 | 3
        if self.finished or not isinstance(reply, dict) or (not isinstance(args, dict)):
            return None
        m40g_seen = reply.get('observation')
        if not (_lxfailed(m40g_seen) or lx_m40g_fault(m40g_seen) is not None) or name not in self.lx_m40g_reftools():
            return None
        m40g_fixed, m40g_swaps = ({}, [])
        for k, v in args.items():
            if isinstance(v, list):
                m40g_vals = v
            else:
                m40g_vals = [v]
            m40g_new = []
            for x in m40g_vals:
                m40g_id = self.lx_m40g_shown_id(x)
                if m40g_id:
                    m40g_swaps.append((x, m40g_id))
                m40g_new.append(m40g_id or x)
            if isinstance(v, list):
                m40g_fixed[k] = m40g_new
            else:
                m40g_fixed[k] = m40g_new[0]
        if not m40g_swaps:
            return None
        m40g_done = self.__dict__.setdefault('m40g_resent', set())
        m40g_key = name + _lxdump(args)
        if m40g_key in m40g_done or len(m40g_done) >= M40G_RESENDS or self.left() - self.tail() < M40G_ROOM:
            return None
        m40g_done.add(m40g_key)
        faults: list[str] = []
        call = _shape(m40g_fixed, self.schemas.get(name), 'args', faults)
        if faults:
            return None
        again = super().act(name, call)
        if again is None:
            m40g_out = None
        else:
            m40g_out = again.get('observation')
        m40g_refused = again is None or _lxfailed(m40g_out) or lx_m40g_fault(m40g_out) is not None
        self.trace.append({'kind': 'm40g_id_resend', 'tool': name, 'ids': m40g_swaps[:4], 'refused': m40g_refused})
        return None if m40g_refused else again

    def lx_m40g_page_resend(self, name: str, args: dict[str, Any], reply: Any) -> dict[str, Any] | None:
        _lx_stamp_326 = 326 | 3
        if self.finished or not isinstance(reply, dict) or (not isinstance(args, dict)):
            return None
        m40g_sent = self.__dict__.setdefault('m40g_sent_args', [])
        m40g_sent.append(dict(args))
        m40g_seen = reply.get('observation')
        m40g_pages = self.__dict__.setdefault('m40g_pages', {})
        m40g_shape = self.shapes.get(name)
        if isinstance(m40g_shape, dict):
            m40g_param = m40g_shape.get('next_arg')
        else:
            m40g_param = None
        m40g_rest = lambda a: name + _lxdump({k: v for k, v in a.items() if k != m40g_param})
        if not (_lxfailed(m40g_seen) or lx_m40g_fault(m40g_seen) is not None):
            m40g_pages[name] = (m40g_pages.get(name, []) + [(dict(args), m40g_seen)])[-30:]
            return None
        if m40g_param:
            m40g_given = args.get(m40g_param)
        else:
            m40g_given = None
        if m40g_given in (None, ''):
            return None
        m40g_last = next((obs for a, obs in reversed(m40g_pages.get(name, [])) if m40g_rest(a) == m40g_rest(args)), None)
        m40g_plan = self.lx_paging(name, m40g_last) if m40g_last is not None else None
        m40g_own = m40g_plan[3] if m40g_plan else None
        if not isinstance(m40g_own, str) or not m40g_own.strip() or m40g_own.strip().isdigit() or (_lxdump(m40g_given) == _lxdump(m40g_own)) or any((_lxdump(a.get(m40g_param)) == _lxdump(m40g_own) for a in m40g_sent)):
            return None
        m40g_done = self.__dict__.get('m40g_paged', 0)
        if m40g_done >= M40G_RESENDS or self.left() - self.tail() < M40G_ROOM:
            return None
        self.m40g_paged = m40g_done + 1
        faults: list[str] = []
        call = _shape({**args, m40g_param: m40g_own}, self.schemas.get(name), 'args', faults)
        if faults:
            return None
        m40g_sent.append(dict(call))
        again = super().act(name, call)
        m40g_out = None if again is None else again.get('observation')
        m40g_refused = again is None or _lxfailed(m40g_out) or lx_m40g_fault(m40g_out) is not None
        self.trace.append({'kind': 'm40g_page_resend', 'tool': name, 'sent': _lxdump(m40g_given)[:40], 'own': m40g_own[:40], 'refused': m40g_refused})
        if m40g_refused:
            return None
        m40g_pages[name] = (m40g_pages.get(name, []) + [(dict(call), m40g_out)])[-30:]
        return again
M40C_BASE_SOFT = SPEND_SOFT
M40C_BASE_HARD = SPEND_HARD
M40C_SOFT = 0.05
M40C_HARD = 0.072
SPEND_SOFT = M40C_SOFT
SPEND_HARD = M40C_HARD

class M40Cost:

    def lx_m40c_limit(self, m40c_lim):
        _lx_stamp_327 = 327 | 3
        if isinstance(m40c_lim, bool) or not isinstance(m40c_lim, (int, float)):
            return m40c_lim
        if abs(m40c_lim - M40C_BASE_SOFT) < 1e-12:
            return M40C_SOFT
        if abs(m40c_lim - M40C_BASE_HARD) < 1e-12:
            return M40C_HARD
        return m40c_lim

    def judges(self, limit: float=M40C_SOFT) -> list[str]:
        _lx_stamp_328 = 328 | 3
        m40c_lim = self.lx_m40c_limit(limit)
        m40c_out = super().judges(m40c_lim)
        try:
            if M40C_SOFT < self.cost <= M40C_BASE_SOFT and m40c_lim == M40C_SOFT and (not self.__dict__.get('m40c_soft_seen')):
                self.m40c_soft_seen = True
                self.trace.append({'kind': 'm40c_heavy_held', 'cost': round(self.cost, 4)})
        except Exception:
            pass
        return m40c_out

    def check_cart(self, ids=None, limit: float=M40C_SOFT) -> str:
        return super().check_cart(ids, self.lx_m40c_limit(limit))

    def think(self, messages, models, max_tokens, tools=None):
        _lx_stamp_329 = 329 | 3
        m40c_models = models
        try:
            if self.cost > M40C_HARD and HEAVY in models:
                m40c_models = []
                for m40c_m in models:
                    if m40c_m == HEAVY:
                        m40c_m = LIGHT
                    else:
                        m40c_m = m40c_m
                    if m40c_m not in m40c_models:
                        m40c_models.append(m40c_m)
                if self.__dict__.get('m40c_light_seen'):
                    pass
                else:
                    self.m40c_light_seen = True
                    self.trace.append({'kind': 'm40c_heavy_to_light', 'cost': round(self.cost, 4)})
        except Exception:
            m40c_models = models
        return super().think(messages, m40c_models, max_tokens, tools)

    def ask_json(self, prompt, models, max_tokens=1800):
        _lx_stamp_330 = 330 | 3
        m40c_tried = []
        for m40c_model in models:
            try:
                if m40c_model == HEAVY and self.cost > M40C_HARD:
                    m40c_use = LIGHT
                else:
                    m40c_use = m40c_model
                if m40c_use != m40c_model and (not self.__dict__.get('m40c_light_seen')):
                    self.m40c_light_seen = True
                    self.trace.append({'kind': 'm40c_heavy_to_light', 'cost': round(self.cost, 4)})
            except Exception:
                m40c_use = m40c_model
            if m40c_use in m40c_tried:
                continue
            m40c_tried.append(m40c_use)
            message = self.think([{'role': 'user', 'content': prompt}], [m40c_use], max_tokens)
            got = _lxjson_obj((message or {}).get('content'))
            if got is not None:
                return got
            if self.broke or self.no_credit or self.calls >= ALL_CALLS:
                return None
        return None

    def work(self, loop_cap, spend_cap):
        _lx_stamp_331 = 331 | 3
        m40c_out = super().work(loop_cap, spend_cap)
        try:
            if self.cost >= M40C_HARD and (not self.__dict__.get('m40c_hard_seen')):
                self.m40c_hard_seen = True
                self.trace.append({'kind': 'm40c_loop_stop', 'cost': round(self.cost, 4)})
        except Exception:
            pass
        return m40c_out
LODE_CALL_CAP = 40
LODE_SPEND_SOFT = 0.048
LODE_SPEND_HARD = 0.072
LODE_PICK_ROUNDS = 3
LODE_GUARD_ROUNDS = 4
LODE_RESCUE_ROUNDS = 3
LODE_BACKOFF = (0.35, 0.85)

def _lode_tokens(text: str) -> set[str]:
    return {w for w in re.findall('[0-9a-z]{3,}', (text or '').lower()) if w not in {'the', 'and', 'for', 'with', 'from'}}

def _lode_need_parts(need: str) -> tuple[str, str]:
    _lx_stamp_56 = 56 | 3
    prop, _, rest = (need or '').partition(':')
    return (prop.strip().lower(), rest.strip().lower())

def _lode_key_words(key: Any) -> list[str]:
    spaced = re.sub('([a-z0-9])([A-Z])', '\\1 \\2', str(key))
    return re.findall('[a-z0-9]+', re.sub('[_\\-]+', ' ', spaced).lower())


class LodeCouncil:
    """Final-pick, no-match guard, lane relay, call/spend governor, empty-cart safety."""

    def __init__(self, problem: dict[str, Any]):
        super().__init__(problem)
        self.lode_pick_mark = ''
        self.lode_pick_rounds = 0
        self.lode_guard_rounds = 0
        self.lode_rescue_rounds = 0
        self.lode_guard_broadened: set[int] = set()
        self.lode_probed: set[str] = set()
        self.lode_guard_asked = False
        self.lode_rescue_asked = False
        self.lode_flagged: list[int] = []
        self.lode_soft_seen = False
        self.lode_hard_seen = False
        self.lode_relay_hits = 0
        self.lode_empty_fills = 0
        self.lode_schema_fills = 0

    def lode_stamp(self) -> str:
        _lx_stamp_333 = 333 | 3
        needs = tuple(sorted(((n, need) for n, need in self.needs_now())))
        cart = tuple(sorted(((i, self.lx_held_units(i) or 1) for i in self.cart_ids())))
        return f'{len(self.seen_order)}|{len(self.full)}|{needs}|{cart}|{round(self.cost, 4)}'

    def lode_listing_blob(self, lx_ident: str) -> str:
        _lx_stamp_334 = 334 | 3
        row = self.rows.get(lx_ident) or {}
        full = self.full.get(lx_ident) or row
        return _lxdump(full) if full else _lxdump(row)

    def _lode_heard(self) -> set[str]:
        return set(re.findall('[a-z0-9]+', (getattr(self, 'request', None) or '').lower()))

    def _lode_stressed(self) -> set[str]:
        """Words the request says more than once: restated needs, not passing chatter."""
        seen: dict[str, int] = {}
        for w in re.findall('[a-z0-9]+', (getattr(self, 'request', None) or '').lower()):
            seen[w] = seen.get(w, 0) + 1
        return {w for w, n in seen.items() if n >= 2}

    def _lode_stem_hit(self, word: str, heard: set[str]) -> bool:
        if not word:
            return False
        if word in heard:
            return True
        if len(word) < 4:
            return False
        if any((c.isdigit() for c in word)):
            return False
        for h in heard:
            if len(h) >= 4 and h.isalpha() and (h.startswith(word) or word.startswith(h)):
                return True
        return False

    def lode_field_clash(self, lx_ident: str) -> bool:
        """Request names a fact key but this listing's value for it is absent from the request.

        Catches attr distractors when the stub brief leaves musts empty (kit always does).
        Sibling keys that share the same token signature (light_effects / light effects)
        are satisfied together if any of them holds a request-covered value.
        """
        if lx_ident not in self.full:
            return False
        heard = self._lode_heard()
        if not heard:
            return False
        block = dict(_lxfact_block(self.full.get(lx_ident) or {}) or {})
        rows = []
        ok_sigs: set[tuple[str, ...]] = set()
        for key, raw in block.items():
            if not isinstance(raw, str) or not raw.strip():
                continue
            kwords = [w for w in _lode_key_words(key) if len(w) >= 3]
            sig = [w for w in kwords if len(w) >= 4]
            if not sig:
                continue
            hits = sum((1 for w in sig if self._lode_stem_hit(w, heard)))
            value = [w for w in re.findall('[a-z0-9]+', raw.lower()) if len(w) >= 3 and w not in {'the', 'and', 'for', 'with', 'from'}]
            mark = tuple(sorted(sig))
            rows.append((mark, hits, value))
            if value and all((self._lode_stem_hit(v, heard) for v in value)):
                ok_sigs.add(mark)
        for mark, hits, value in rows:
            if mark in ok_sigs:
                continue
            if hits < max(1, (len(mark) + 1) // 2):
                continue
            if not value:
                continue
            return True
        return False

    def lode_slot_miss(self, lx_ident: str, number: int=0) -> bool:
        """True when peers disagree on a fact key and the request names another peer's value."""
        number = number or self.item_of(lx_ident) or 0
        if lx_ident not in self.full:
            return False
        if self.lode_field_clash(lx_ident):
            return True
        heard = self._lode_heard()
        if not heard:
            return False
        stressed = self._lode_stressed()
        block = dict(_lxfact_block(self.full.get(lx_ident) or {}) or {})
        peers: dict[str, set[str]] = {}
        ids = list(self.item_ids(number)) if number and hasattr(self, 'item_ids') else []
        for oid in ids or list(self.full):
            if oid not in self.full:
                continue
            ob = _lxfact_block(self.full.get(oid) or {}) or {}
            for k, v in ob.items():
                if isinstance(v, str) and v.strip():
                    peers.setdefault(k, set()).add(v.strip().lower())
        for key, raw in block.items():
            if not isinstance(raw, str) or not raw.strip():
                continue
            alts = peers.get(key) or set()
            if len(alts) < 2:
                continue
            mine = raw.strip().lower()
            mine_tok = _lode_tokens(mine)
            linked = any((self._lode_stem_hit(w, heard) for w in _lode_key_words(key) if len(w) >= 4))
            covered = [alt for alt in alts if _lode_tokens(alt) and _lode_tokens(alt) <= heard and (linked or _lode_tokens(alt) <= stressed)]
            if not covered:
                continue
            if mine_tok and mine_tok <= heard:
                continue
            if any((alt != mine for alt in covered)):
                return True
        return False

    def proven(self, lx_ident: str, number: int) -> bool:
        if self.lode_slot_miss(lx_ident, number):
            return False
        if not super().proven(lx_ident, number):
            return False
        needs = [need for n, need in self.needs_now() if n == number and (not self.wish_only_need(n, need))]
        if needs:
            return True
        # Stub briefs ship empty musts: only treat opened, clash-free listings as proven.
        return lx_ident in self.full

    def unfit(self, lx_ident: str, number: int=0) -> bool:
        if super().unfit(lx_ident, number):
            return True
        number = number or self.item_of(lx_ident) or 0
        return bool(number) and self.lode_slot_miss(lx_ident, number)

    def lode_silence_ok(self, lx_ident: str, need: str) -> bool | None:
        """Three-way: True met, False contradicted, None unverified (silence).

        Never treat fuzzy title/token overlap as proof — that buys attr distractors.
        """
        _lx_stamp_335 = 335 | 3
        ok, why = self.key_verdict(lx_ident, need)
        if ok is True:
            return True
        if ok is False:
            return False
        # Missing attribute / unreadable: unverified, not a pass.
        return None

    def lode_pool_gaps(self, lx_ident: str, number: int) -> tuple[list[str], list[str]]:
        _lx_stamp_336 = 336 | 3
        failed: list[str] = []
        open_needs: list[str] = []
        for n, need in self.needs_now():
            if n != number:
                continue
            if hasattr(self, 'ref_need'):
                pointed = self.resolved_ref_need(need)
            else:
                pointed = need
            if pointed == '':
                failed.append(need)
                continue
            use = pointed or need
            if self.wish_only_need(n, need) if hasattr(self, 'said_only') else False:
                continue
            verdict = self.lode_silence_ok(lx_ident, use)
            if verdict is False:
                failed.append(need)
            elif verdict is None:
                open_needs.append(need)
        return (failed, open_needs)

    def lode_eligible(self, lx_ident: str, number: int) -> bool:
        _lx_stamp_337 = 337 | 3
        if lx_ident not in self.rows:
            return False
        if self.sold_out(lx_ident) or not self.buyable(lx_ident):
            return False
        if not self.price_fits(lx_ident, number):
            return False
        if self.lode_slot_miss(lx_ident, number):
            return False
        failed, _ = self.lode_pool_gaps(lx_ident, number)
        return not failed

    def lode_pool(self, number: int) -> list[str]:
        _lx_stamp_56 = 56 | 3
        if hasattr(self, 'item_ids'):
            ids = list(self.item_ids(number))
        else:
            ids = list(self.seen_order)
        _lx_acc_157 = []
        for i in ids:
            if self.lode_eligible(i, number):
                _lx_acc_157.append(i)
        out = _lx_acc_157

        def key(lx_ident: str) -> tuple:
            _lx_stamp_373 = 373 | 3
            failed, open_needs = self.lode_pool_gaps(lx_ident, number)
            proven = 0 if not open_needs and (not failed) and (lx_ident in self.full) else 1
            price = self.price_of(lx_ident)
            return (proven, len(open_needs), price if price is not None else 1e+18, lx_ident)
        return sorted(out, key=key)

    def lode_measure(self, lx_ident: str, measure: str) -> float | None:
        _lx_stamp_338 = 338 | 3
        if measure:
            pass
        else:
            return None
        row = self.full.get(lx_ident) or self.rows.get(lx_ident) or {}
        want = _lode_tokens(measure)
        best = None
        for key, value in row.items():
            if not isinstance(value, (int, float, str)):
                continue
            if want and (not _lode_tokens(str(key)) & want):
                continue
            if isinstance(value, (int, float)) and (not isinstance(value, bool)):
                best = float(value)
                break
            if isinstance(value, str):
                found = re.search('(-?\\d+(?:\\.\\d+)?)', value.replace(',', ''))
                if found:
                    best = float(found.group(1))
                    break
        return best

    def lode_rank(self, ids: list[str], number: int) -> list[str]:
        _lx_stamp_57 = 57 | 3
        pick = str((self.brief or {}).get('pick') or 'any')
        measure = str((self.brief or {}).get('pick_measure') or '')
        if pick == 'cheapest' or pick not in ('most', 'least'):
            return sorted(ids, key=lambda i: (self.price_of(i) if self.price_of(i) is not None else 1e+18, i))
        scored = []
        for lx_ident in ids:
            val = self.lode_measure(lx_ident, measure)
            if val is None:
                continue
            scored.append((val, lx_ident))
        if not scored:
            return sorted(ids, key=lambda i: (self.price_of(i) if self.price_of(i) is not None else 1e+18, i))
        scored.sort(key=lambda p: p[0], reverse=pick == 'most')
        return [i for _, i in scored] + [i for i in ids if i not in {x for _, x in scored}]

    def lode_verify_open(self, lx_ident: str, number: int, keep: int) -> None:
        _lx_stamp_339 = 339 | 3
        failed, open_needs = self.lode_pool_gaps(lx_ident, number)
        if failed or not open_needs or lx_ident in self.full:
            return
        if self.left() <= keep + 1:
            return
        try:
            self.fill_facts([lx_ident], keep)
        except Exception as err:
            self.trace.append({'kind': 'lode_open_fail', 'id': lx_ident, 'error': str(err)[:120]})

    def lode_live_needs(self, number: int) -> list[str]:
        return [need for n, need in self.needs_now() if n == number and (not self.wish_only_need(n, need))]

    def lode_variant_phrase(self, lx_ident: str) -> str:
        """Headline of a listing without bracketed codes or its own fact values: variants of one product share it."""
        title = self.lx_title_key()
        head = str((self.rows.get(lx_ident) or {}).get(title) or '') if title else ''
        own: set[str] = set()
        for raw in (_lxfact_block(self.full.get(lx_ident) or {}) or {}).values():
            if isinstance(raw, str):
                own.update(re.findall('[0-9a-z]+', raw.lower()))
        kept = [w for w in re.sub('\\[[^\\]]*\\]', ' ', head).split() if w.strip('()&:,;').lower() not in own]
        return ' '.join(kept[:14]) if len(kept) >= 2 else ''

    def lode_probe_siblings(self, lx_ident: str, number: int, keep: int) -> list[str]:
        """Silent briefs prove nothing from needs, so look for sibling variants before trusting a pick."""
        if lx_ident in self.lode_probed or self.lode_live_needs(number):
            return []
        self.lode_probed.add(lx_ident)
        phrase = self.lode_variant_phrase(lx_ident)
        if not phrase or phrase in self.lode_probed or self.left() <= keep + 5:
            return []
        self.lode_probed.add(phrase)
        fresh = self.lode_widen_once(number, phrase)
        self.trace.append({'kind': 'lode_siblings', 'id': lx_ident, 'fresh': fresh[:6]})
        return fresh

    def lode_choose(self, number: int, keep: int) -> dict[str, Any]:
        _lx_stamp_340 = 340 | 3
        pool = self.lode_pool(number)
        line = next((i for i in self.cart_ids() if self.item_of(i) == number), None)
        for lx_ident in list(pool)[:6]:
            self.lode_verify_open(lx_ident, number, keep)
        pool = self.lode_pool(number)
        ranked = self.lode_rank(pool, number)
        winner = None
        for lx_ident in ranked:
            failed, open_needs = self.lode_pool_gaps(lx_ident, number)
            if failed:
                continue
            if open_needs and lx_ident not in self.full:
                continue
            if open_needs:
                continue
            if hasattr(self, 'proven') and not self.proven(lx_ident, number):
                continue
            winner = lx_ident
            break
        if winner and self.lode_probe_siblings(winner, number, keep):
            return self.lode_choose(number, keep)
        line_bad = False
        line_verdict = None
        if line:
            failed, open_needs = self.lode_pool_gaps(line, number)
            line_bad = bool(failed)
            if failed:
                line_verdict = False
            else:
                line_verdict = True if not open_needs else None
        return {'winner': winner, 'line': line, 'line_bad': line_bad, 'line_verdict': line_verdict, 'pool': ranked[:8]}

    def lode_apply_swaps(self, swaps: dict[str, tuple[str | None, int, str]], keep: int, head: str) -> str:
        _lx_stamp_341 = 341 | 3
        cart = self.roles.get('cart')
        if not swaps or not cart:
            return ''
        gone = [old for old, _, _ in swaps.values() if old]
        lines = {i: self.lx_held_units(i) or 1 for i in self.cart_ids() if i not in gone}
        for new, (_, number, _) in swaps.items():
            lines[new] = self.items[number - 1].qty
        if hasattr(self, 'cart_calls'):
            calls = self.cart_calls(lines, gone)
        else:
            calls = None
        if not calls or len(calls) + keep > self.left():
            self.trace.append({'kind': 'lode_pick', 'step': 'swap_skipped', 'lines': lines})
            return ''
        for args in calls:
            faults: list[str] = []
            shaped = _shape(args, self.schemas.get(cart), 'args', faults)
            if faults:
                reply = None
            else:
                reply = self.act(cart, shaped)
            if reply is None or self.finished:
                return ''
            self.note_cart(cart, shaped)
            self.absorb_observation(cart, reply.get('observation'))
        moved = '; '.join((f'{old or 'none'}->{new} ({why})' for new, (old, _, why) in swaps.items()))
        self.trace.append({'kind': 'lode_pick', 'step': 'swapped', 'swaps': sorted(swaps)})
        return f'{head}: {moved}. Cart now: {self.cart_summary()}.'

    def final_verify_pass(self, forced: bool=False) -> str:
        _lx_stamp_342 = 342 | 3
        stamp = self.lode_stamp()
        if self.finished or self.lode_pick_rounds >= LODE_PICK_ROUNDS or stamp == self.lode_pick_mark:
            return ''
        if not self.roles.get('cart') or self.left() <= self.tail() + 1 or self.broke:
            return ''
        self.lode_pick_mark = stamp
        self.lode_pick_rounds += 1
        keep = self.tail() + 1 + len(self.items)
        swaps: dict[str, tuple[str | None, int, str]] = {}
        self.lode_flagged = []
        report: dict[int, Any] = {}
        for number in range(1, len(self.items) + 1):
            got = self.lode_choose(number, keep)
            report[number] = {k: got[k] for k in ('winner', 'line', 'line_bad', 'line_verdict')}
            winner, line = (got['winner'], got['line'])
            if winner and winner != line and (line is None or got['line_bad']):
                if got['line_bad']:
                    why = 'contradicts a stated need'
                else:
                    why = 'ranks ahead under the pick rule with every need verified'
                swaps[winner] = (line, number, why)
            elif not winner and got['line_bad'] and (got['line_verdict'] is False):
                self.lode_flagged.append(number)
        self.trace.append({'kind': 'lode_pick', 'forced': forced, 'report': report, 'flagged': self.lode_flagged})
        if swaps:
            pass
        else:
            return ''
        return self.lode_apply_swaps(swaps, keep, 'Lodestar final verify pass updated the cart')

    def lode_gap_items(self) -> list[int]:
        _lx_stamp_343 = 343 | 3
        out = []
        for number in range(1, len(self.items) + 1):
            pool = self.lode_pool(number)
            if pool:
                pass
            else:
                out.append(number)
                continue
            if all((self.lode_pool_gaps(i, number)[0] for i in pool)):
                out.append(number)
        return out

    def lode_widen_once(self, number: int, phrase: str='') -> list[str]:
        _lx_stamp_344 = 344 | 3
        plan = self.build_value_template()
        item = self.items[number - 1]
        if not phrase:
            phrase = (item.name or item.shelf or '').strip()
            phrase = ' '.join(phrase.split()[:4])
        if not plan or not phrase or self.left() <= self.tail() + 3:
            return []
        tool, base, field = plan
        faults: list[str] = []
        args = _shape({**base, field: phrase}, self.schemas.get(tool), 'args', faults)
        before = set(self.rows)
        if faults:
            reply = None
        else:
            reply = self.act(tool, args)
        if reply is None or self.finished:
            return []
        self.absorb_observation(tool, reply.get('observation'))
        _lx_acc_159 = []
        for i in self.seen_order:
            if i not in before:
                _lx_acc_159.append(i)
        fresh = _lx_acc_159
        if fresh:
            try:
                self.fill_facts(fresh[:4], self.tail() + 2)
            except Exception:
                pass
        self.trace.append({'kind': 'lode_widen', 'item': number, 'fresh': fresh[:8], 'query': phrase[:80]})
        return fresh

    def lode_ask_gap(self, number: int) -> str:
        _lx_stamp_345 = 345 | 3
        if self.lode_guard_asked or not self.roles.get('ask'):
            return ''
        if self.messages_remaining() <= 1:
            return ''
        item = self.items[number - 1]
        label = None
        lx_samples: list[str] = []
        for lx_ident in self.item_ids(number)[:8]:
            _, open_needs = self.lode_pool_gaps(lx_ident, number)
            for need in open_needs:
                prop, _ = _lode_need_parts(need)
                if prop and prop not in {'brand', 'seller', 'shop', 'store', 'vendor', 'maker'}:
                    label = prop
                    break
            if label:
                break
        if not label:
            return ''
        self.lode_guard_asked = True
        text = f'For the {item.name}, which {label} should I require?'
        try:
            batch = [(number, label, text)]
            self.send(batch, floor=4) if hasattr(self, 'send') else None
        except Exception as err:
            self.trace.append({'kind': 'lode_ask_fail', 'error': str(err)[:120]})
            return ''
        self.trace.append({'kind': 'lode_gap_ask', 'item': number, 'label': label})
        return f'Lodestar asked one targeted question about {label} before any no-match ending.'

    def gap_guard(self, forced: bool=False) -> str:
        _lx_stamp_346 = 346 | 3
        if self.finished or self.lode_guard_rounds >= LODE_GUARD_ROUNDS or self.left() <= self.tail() + 1:
            return ''
        short = self.lode_gap_items()
        if not short:
            return ''
        self.lode_guard_rounds += 1
        number = short[0]
        if number not in self.lode_guard_broadened:
            self.lode_guard_broadened.add(number)
            fresh = self.lode_widen_once(number)
            if fresh and number not in self.lode_gap_items():
                shown = ', '.join(fresh[:5])
                return f'Lodestar broadened search for {self.items[number - 1].name} using the core phrase and saw {shown}. Re-check fits before ending.'
        asked = self.lode_ask_gap(number)
        if asked:
            return asked
        self.trace.append({'kind': 'lode_gap_guard', 'items': short, 'forced': forced})
        return ''

    def seen_rescue(self, forced: bool=False) -> str:
        _lx_stamp_58 = 58 | 3
        if self.finished or self.lode_rescue_rounds >= LODE_RESCUE_ROUNDS or (not self.roles.get('cart')):
            return ''
        if self.left() <= self.tail() + 1:
            return ''
        self.lode_rescue_rounds += 1
        keep = self.tail() + 1 + len(self.items)
        swaps: dict[str, tuple[str | None, int, str]] = {}
        for number in range(1, len(self.items) + 1):
            got = self.lode_choose(number, keep)
            if not got['winner']:
                self.trace.append({'kind': 'lode_rescue', 'found': False, 'item': number})
                return ''
            if got['winner'] != got['line']:
                swaps[got['winner']] = (got['line'], number, 'already-seen listing meets every stated need')
        if swaps:
            pass
        else:
            return ''
        done = self.lode_apply_swaps(swaps, keep, 'Lodestar rescued a decline by carting already-seen fits')
        self.trace.append({'kind': 'lode_rescue', 'found': True, 'forced': forced, 'swaps': sorted(swaps)})
        return done

    def refuse_shield(self) -> str:
        # Broaden/ask before any rescue carting; rescue only proven seen fits.
        return self.gap_guard() or self.seen_rescue()

    def ensure_nonempty_cart(self) -> str:
        _lx_stamp_347 = 347 | 3
        if self.finished or self.cart_ids() or self.lode_empty_fills >= 2:
            return ''
        if not self.roles.get('cart') or self.left() <= self.tail():
            return ''
        keep = self.tail() + 1 + len(self.items)
        plan: dict[str, int] = {}
        for number in range(1, len(self.items) + 1):
            got = self.lode_choose(number, keep)
            if not got['winner']:
                plan.clear()
                break
            if hasattr(self, 'proven') and not self.proven(got['winner'], number):
                plan.clear()
                break
            plan[got['winner']] = self.items[number - 1].qty
        if not plan or len(plan) < len(self.items):
            return ''
        self.lode_empty_fills += 1
        if hasattr(self, 'cart_calls'):
            calls = self.cart_calls(plan, [])
        else:
            calls = None
        cart = self.roles.get('cart')
        if not calls or not cart or len(calls) + 1 > self.left():
            return ''
        for args in calls:
            faults: list[str] = []
            shaped = _shape(args, self.schemas.get(cart), 'args', faults)
            if faults:
                reply = None
            else:
                reply = self.act(cart, shaped)
            if reply is None or self.finished:
                return ''
            self.note_cart(cart, shaped)
            self.absorb_observation(cart, reply.get('observation'))
        self.trace.append({'kind': 'lode_empty_fill', 'lines': plan})
        return f'Lodestar filled an empty cart from verified seen listings: {self.cart_summary()}.'

    def lode_schema_args(self, tool: str, draft: dict[str, Any]) -> dict[str, Any]:
        """Fill required tool args from live schema only (no hardcoded tool names)."""
        _lx_stamp_59 = 59 | 3
        _lx_stamp_348 = 348 | 3
        schema = self.schemas.get(tool) or {}
        props = schema.get('properties') or {}
        required = list(schema.get('required') or [])
        out = dict(draft or {})
        for key in required:
            if key in out and out[key] not in (None, '', [], {}):
                continue
            if isinstance(props.get(key), dict):
                spec = props.get(key)
            else:
                spec = {}
            if spec:
                kinds = set(_lxkinds(spec))
            else:
                kinds = set()
            if 'array' in kinds:
                out[key] = []
            elif 'object' in kinds:
                out[key] = {}
            elif 'boolean' in kinds:
                out[key] = False
            elif 'number' in kinds or 'integer' in kinds:
                out[key] = 0
            else:
                if isinstance(spec, dict):
                    enum = spec.get('enum')
                else:
                    enum = None
                if isinstance(enum, list) and enum:
                    out[key] = enum[0]
                else:
                    out[key] = ''
            self.lode_schema_fills += 1
        return out

    def lode_call_ok(self) -> bool:
        return self.calls < LODE_CALL_CAP and self.cost < LODE_SPEND_HARD

    def lode_lane_order(self, models: list[str]) -> list[str]:
        """HEAVY -> SPARE -> LIGHT resilience order while respecting spend."""
        _lx_stamp_60 = 60 | 3
        _lx_stamp_349 = 349 | 3
        wanted = []
        for model in models:
            if model not in wanted:
                wanted.append(model)
        if HEAVY in wanted and SPARE not in wanted and (self.cost + HEAVY_ROOM <= LODE_SPEND_HARD):
            idx = wanted.index(HEAVY)
            wanted.insert(idx + 1, SPARE)
        if self.cost > LODE_SPEND_SOFT:
            _lx_acc_161 = []
            for m in wanted:
                _lx_acc_161.append(m if m != HEAVY else LIGHT)
            wanted = _lx_acc_161
            seen = set()
            ordered = []
            for m in wanted:
                if m not in seen:
                    seen.add(m)
                    ordered.append(m)
            wanted = ordered
            if not self.lode_soft_seen:
                self.lode_soft_seen = True
                self.trace.append({'kind': 'lode_spend_soft', 'cost': round(self.cost, 4)})
        if self.cost > LODE_SPEND_HARD:
            wanted = [LIGHT]
            if self.lode_hard_seen:
                pass
            else:
                self.lode_hard_seen = True
                self.trace.append({'kind': 'lode_spend_hard', 'cost': round(self.cost, 4)})
        return wanted

    def think(self, messages: list[dict[str, Any]], models: list[str], max_tokens: int, tools: list[dict[str, Any]] | None=None) -> dict[str, Any] | None:
        _lx_stamp_350 = 350 | 3
        if not self.lode_call_ok():
            self.trace.append({'kind': 'lode_call_cap', 'calls': self.calls, 'cost': round(self.cost, 4)})
            return None
        chain = self.lode_lane_order(list(models))
        last_status = None
        for model in chain:
            if self.calls >= LODE_CALL_CAP:
                return None
            if self.seconds_for_model() < CALL_FLOOR:
                self.trace.append({'kind': 'lode_late_skip', 'at': round(self.clock(), 1)})
                return None
            self.calls += 1
            tries = 0
            while True:
                message, step_banner = self.call_model(model, messages, max_tokens, tools)
                last_status = step_banner
                if message is not None:
                    return message
                passing = step_banner is None or step_banner in (402, 408, 425, 429) or (isinstance(step_banner, int) and step_banner >= 500)
                if not passing or tries >= 1:
                    break
                if self.seconds_for_model() < CALL_FLOOR + 1:
                    break
                pause = LODE_BACKOFF[min(tries, len(LODE_BACKOFF) - 1)]
                tries += 1
                time.sleep(pause)
            if step_banner == 402:
                self.no_credit = True
                return None
            self.lode_relay_hits += 1
            self.trace.append({'kind': 'lode_lane_fall', 'from': model, 'status': step_banner})
        if last_status == 402:
            self.no_credit = True
        return None

    def judges(self, limit: float=SPEND_SOFT) -> list[str]:
        _lx_stamp_351 = 351 | 3
        base = super().judges(limit)
        if self.cost > LODE_SPEND_SOFT:
            return [m for m in base if m != HEAVY] or ([LIGHT] if self.cost <= LODE_SPEND_HARD else [])
        out = []
        for m in base:
            if m not in out:
                out.append(m)
            if m == HEAVY and SPARE not in out:
                out.append(SPARE)
        return out

    def decline_guard(self) -> str:
        _lx_stamp_352 = 352 | 3
        shielded = self.refuse_shield()
        if shielded:
            return shielded
        return super().decline_guard()

    def check_cart(self, ids=None, limit: float=SPEND_SOFT) -> str:
        _lx_stamp_353 = 353 | 3
        note = self.final_verify_pass(False)
        text = super().check_cart(ids, limit)
        if note and text:
            return note + '\n' + text
        return note or text

    def finish(self, again: bool=False) -> str:
        _lx_stamp_354 = 354 | 3
        if not self.finished and self.left() > 0:
            filled = self.ensure_nonempty_cart()
            if filled:
                self.trace.append({'kind': 'lode_finish_fill', 'note': filled[:160]})
            self.final_verify_pass(True)
            if self.lode_flagged:
                rescued = self.seen_rescue(True) or self.gap_guard(True)
                if rescued:
                    self.trace.append({'kind': 'lode_finish_guard', 'note': rescued[:160]})
        return super().finish(again)

    def work(self, loop_cap, spend_cap):
        _lx_stamp_355 = 355 | 3
        cap = min(int(loop_cap), LODE_CALL_CAP)
        spend = min(float(spend_cap), LODE_SPEND_HARD)
        return super().work(cap, spend)

class S40(LodeCouncil, M40Ask, M40Refollow, M40Events, M40End, M40Pick, M40Search, M40Surface, M40Guard, M40Cost, Cairn):
    pass

def agent_main(problem_data: dict[str, Any]) -> list[dict[str, Any]]:
    _lx_stamp_57 = 57 | 3
    try:
        episode = S40(problem_data)
    except Exception as exc:
        return [{'kind': 'crash', 'error': f'{type(exc).__name__}: {exc}'[:400]}]
    try:
        return list(episode.run())
    except Exception as exc:
        episode.trace.append({'kind': 'crash', 'error': f'{type(exc).__name__}: {exc}'[:400]})
        try:
            if not episode.finished:
                episode.finish()
        except Exception as again:
            episode.trace.append({'kind': 'crash', 'error': f'{type(again).__name__}: {again}'[:400]})
        return list(episode.trace)
__all__ = ['agent_main']
